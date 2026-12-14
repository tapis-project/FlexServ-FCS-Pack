"""Check the release packs: one per pack root, each its namespace and nothing else."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / 'packs'
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('release', ROOT / 'scripts/release_packs.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
NAMESPACES = {
    'model': 'io/flexserv/model',
    'tapis': 'io/tapis',
    'sglang': 'io/flexserv/backend/sglang',
    'vllm': 'io/flexserv/backend/vllm',
    'workbench-cluster': 'io/flexserv/ui/cluster',
    'workbench-inference': 'io/flexserv/ui/inference',
    'workbench-tools': 'io/flexserv/ui/tools',
}


def tool_ids(root):
    """Tool ids from paths alone: the directory holding each tool.yaml, under its pack root."""
    return {'.'.join(path.parent.relative_to(root).parts) for path in root.rglob('tool.yaml')}


class ReleasePacks(unittest.TestCase):
    def test_recipe_index_provenance_is_portable(self):
        index = PACKS / 'vllm' / NAMESPACES['vllm'] / 'deploy/recipe_index/conf'
        arch_map = ROOT / 'tools/io.flexserv.backend.vllm.recipes/arch-map.yaml'
        hardware = json.loads((index / 'hardware.json').read_bytes())['source']
        models = json.loads((index / 'vllm/index.json').read_bytes())['source']
        self.assertEqual(hardware, models)
        self.assertNotIn('repository_root', hardware)
        self.assertRegex(hardware['commit'], '^[0-9a-f]{40}$')
        self.assertEqual(hardware['arch_map_sha256'], hashlib.sha256(arch_map.read_bytes()).hexdigest())

    def test_catalog_is_exactly_the_release_namespaces(self):
        expected = set((ROOT / 'tests/catalog-tools.txt').read_text().split())
        found = set()
        for name, namespace in NAMESPACES.items():
            ids = tool_ids(PACKS / name)
            prefix = namespace.replace('/', '.') + '.'
            self.assertTrue(all(tool.startswith(prefix) for tool in ids), name)
            found |= ids
        self.assertEqual(found, expected)
        self.assertEqual({path.name for path in PACKS.iterdir()}, set(NAMESPACES))

    def test_archives_carry_each_root_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            outputs = release.build(PACKS, Path(directory), 'a' * 40)
            self.assertEqual({archive.stem for archive in outputs}, {f'{root}-pack' for root in NAMESPACES})
            for archive in outputs:
                root = PACKS / archive.stem.removesuffix('-pack')
                with zipfile.ZipFile(archive) as packed:
                    data = {name: packed.read(name) for name in packed.namelist()}
                original = {path.relative_to(root).as_posix(): path.read_bytes()
                            for path in root.rglob('*') if path.is_file()}
                extension = ROOT / 'extensions' / NAMESPACES[root.name].replace('/', '.')
                if extension.is_dir():
                    # Released as a .vsix: the pack under extension/fcs/, the extension beside it.
                    self.assertEqual(archive.suffix, '.vsix', archive.stem)
                    original = {f'extension/fcs/{name}': content for name, content in original.items()}
                    original |= {f'extension/{path.relative_to(extension).as_posix()}': path.read_bytes()
                                 for path in extension.rglob('*') if path.is_file()}
                    for metadata in ('extension.vsixmanifest', '[Content_Types].xml'):
                        self.assertIn(metadata, data, archive.stem)
                        del data[metadata]
                else:
                    self.assertEqual(archive.suffix, '.zip', archive.stem)
                self.assertEqual(data, original, archive.stem)
            source = json.loads((Path(directory) / 'pack-source.json').read_text())
            self.assertEqual(source['commit'], 'a' * 40)
            self.assertEqual(
                {pack.rsplit('.', 1)[0]: value['id'] for pack, value in source['packs'].items()},
                {f'{root}-pack': namespace.replace('/', '.') for root, namespace in NAMESPACES.items()},
            )
            self.assertEqual((source['examples'], source['tutorials']), ({}, {}))

    def test_a_release_also_publishes_the_examples_and_tutorials_under_their_pack_ids(self):
        extras = release.released_extras(ROOT)
        with tempfile.TemporaryDirectory() as directory:
            outputs = release.build(PACKS, Path(directory), 'a' * 40, extras=extras)
            source = json.loads((Path(directory) / 'pack-source.json').read_text())
        self.assertEqual({group: {name: value['id'] for name, value in source[group].items()}
                          for group in ('examples', 'tutorials')}, {
            'examples': {'io.flexserv.example.tapis_upload.zip': 'io.flexserv.example.tapis_upload'},
            'tutorials': {
                'io.flexserv.tutorial.zip': 'io.flexserv.tutorial',
                'io.flexserv.example.composite.arithmetic.zip': 'io.flexserv.example.composite.arithmetic',
                'edu.example.network.vsix': 'edu.example.network',
            },
        })
        self.assertEqual(len(outputs), len(NAMESPACES) + len(extras))

    def test_a_release_of_named_roots_packages_only_those(self):
        with tempfile.TemporaryDirectory() as directory:
            outputs = release.build(None, Path(directory), 'a' * 40, roots=[PACKS / 'tapis'])
            source = json.loads((Path(directory) / 'pack-source.json').read_text())
        self.assertEqual([archive.name for archive in outputs], ['tapis-pack.zip'])
        self.assertEqual(list(source['packs']), ['tapis-pack.zip'])

    def test_signing_an_extension_needs_a_passing_scan_of_the_same_files(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        import scan_extension
        key = Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as directory:
            # Signing writes the scan record into the extension, so work on a copy.
            repository = Path(directory) / 'repository'
            shutil.copytree(PACKS / 'model', repository / 'packs/model')
            shutil.copytree(ROOT / 'extensions/io.flexserv.model', repository / 'extensions/io.flexserv.model')
            packs, folder = repository / 'packs', repository / 'extensions/io.flexserv.model'
            report = scan_extension.scan(folder, review=False)
            self.assertEqual(report['verdict'], 'unreviewed')
            reports, out = Path(directory) / 'reports', Path(directory) / 'out'
            reports.mkdir()
            with self.assertRaisesRegex(ValueError, 'no scan report'):
                release.build(packs, out, 'a' * 40, signing_key=key, scan_reports=reports)
            (reports / 'io.flexserv.model.json').write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, 'did not pass'):
                release.build(packs, out, 'a' * 40, signing_key=key, scan_reports=reports)
            (reports / 'io.flexserv.model.json').write_text(json.dumps({**report, 'verdict': 'pass', 'ui': {}}))
            with self.assertRaisesRegex(ValueError, 'different files'):
                release.build(packs, out, 'a' * 40, signing_key=key, scan_reports=reports)
            passed = json.dumps({**report, 'verdict': 'pass'})
            (reports / 'io.flexserv.model.json').write_text(passed)
            outputs = release.build(packs, out, 'a' * 40, signing_key=key, scan_reports=reports)
            self.assertIn('model-pack.vsix', {archive.name for archive in outputs})
            # The report is published beside the package it covers, and ships inside it,
            # listed in the signed inventory.
            self.assertEqual((out / 'model-pack-scan.json').read_text(), passed)
            with zipfile.ZipFile(out / 'model-pack.vsix') as package:
                self.assertEqual(package.read('extension/scan.json').decode(), passed)
                inventory = package.read('extension/fcs/io/flexserv/model/pack.yaml').decode()
            self.assertIn('"scan.json"', inventory)

    def test_an_extension_that_breaks_a_fixed_rule_is_not_packaged_at_all(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory) / 'repository'
            shutil.copytree(PACKS / 'model', repository / 'packs/model')
            shutil.copytree(ROOT / 'extensions/io.flexserv.model', repository / 'extensions/io.flexserv.model')
            with open(repository / 'extensions/io.flexserv.model/extension.js', 'a') as script:
                script.write("\nfetch('/v1/flexserv/models');\n")
            release.package_pack.refresh(repository / 'packs/model')
            with self.assertRaisesRegex(ValueError, 'N1 extension.js'):
                release.build(repository / 'packs', Path(directory) / 'out', 'a' * 40)

    def test_scanner_calls_the_tapis_native(self):
        scanner = yaml.safe_load(
            (PACKS / 'tapis/io/tapis/access_credentials/scan_to_secret/tool.yaml').read_text())
        self.assertEqual(scanner['steps'][0]['tool'], 'io.tapis.ops.scan_to_secret@1')

    def test_model_download_runs_on_every_rank(self):
        download = yaml.safe_load(
            (PACKS / 'model/io/flexserv/model/models/download/tool.yaml').read_text())
        self.assertEqual(download['runtime']['distribute'], 'all')
        self.assertEqual(download['runtime']['world'], 'fixed')
        self.assertNotIn('fanout', download['runtime'])
        self.assertEqual(download['runtime']['execution'], 'long_running')
        callees = [step['tool'] for step in download['steps']]
        self.assertTrue(all(callee.startswith('io.flexserv.backend.vllm.ops.') for callee in callees),
                        callees)

    def test_no_tool_uses_a_removed_fanout_and_every_rank_tools_are_known(self):
        every_rank = set()
        for path in PACKS.rglob('tool.yaml'):
            runtime = yaml.safe_load(path.read_text()).get('runtime') or {}
            self.assertNotIn(runtime.get('fanout'), ('per_rank', 'ranks'), path)
            if runtime.get('distribute') == 'all':
                every_rank.add(path.parent.name)
        self.assertEqual(every_rank, {'observe_rank', 'start_rank', 'dummy_roles',
                                     'download_shard', 'download'})

    def test_start_rank_gives_each_named_rank_its_own_launch(self):
        tool = yaml.safe_load(
            (PACKS / 'vllm' / NAMESPACES['vllm'] / 'deploy/start_rank/tool.yaml').read_text())
        self.assertEqual(tool['runtime']['world'], 'fixed')
        self.assertEqual(tool['roles'], {'launch': 'params.targets.exists(t, fcs.rank in t.ranks)'})
        self.assertEqual([step['tool'] for step in tool['steps']],
                         ['io.flexserv.base.data.for_rank@1', 'io.flexserv.base.proc.start@1'])
        launch = tool['spec']['input']['properties']['targets']['items']['properties']['input']
        self.assertEqual(launch['properties']['program'], {'const': 'vllm'})

    def test_cpu_dummy_tool_has_two_roles_and_a_workflow(self):
        directory = PACKS / 'vllm' / NAMESPACES['vllm']
        tool = yaml.safe_load((directory / 'deploy/dummy_roles/tool.yaml').read_text())
        self.assertEqual(tool['runtime']['distribute'], 'all')
        self.assertEqual(list(tool['roles']), ['api', 'worker'])
        self.assertEqual(set(tool['by_role']), {'api', 'worker'})
        workflow = yaml.safe_load((directory / '.skills/dummy-roles/workflow.yaml').read_text())
        self.assertEqual([step['call'] for step in workflow['steps']],
                         ['deploy.observe_rank@1', 'deploy.dummy_roles@1'])

    def test_deployment_workflow_allocation_example_and_invalid_inputs(self):
        workflow = PACKS / 'vllm' / NAMESPACES['vllm'] / '.skills/deploy-vllm/workflow.yaml'
        schema = yaml.safe_load(workflow.read_text())['inputs']['allocations']
        validator = Draft202012Validator(schema)
        guide = (ROOT / 'docs/user_guide/VLLM.md').read_text()
        examples = [json.loads(block) for block in re.findall(r'```json\n(.*?)\n```', guide, re.S)]
        allocations = next(value for value in examples if isinstance(value, list) and
                           any(isinstance(rank, dict) and 'gpu_ids' in rank for rank in value))
        validator.validate(allocations)
        rank = allocations[0]
        for invalid in ([], [{}], [dict(rank, gpu_ids=[])], [dict(rank, gpu_ids=[0])],
                        [dict(rank, gpu_ids=['0', '0'])], [dict(rank, free_host_memory_bytes=-1)],
                        [dict(rank, free_host_memory_bytes=2**64)], [dict(rank, unexpected=True)]):
            with self.subTest(allocations=invalid):
                self.assertFalse(validator.is_valid(invalid))

    def test_job_submission_is_at_most_once(self):
        for path in ('jobs/submit', 'jobs/submit_checked', 'apps/create', 'systems/create',
                     'workflows/provision_and_run', 'pods/start', 'pods/stop', 'pods/restart'):
            tool = yaml.safe_load((PACKS / 'tapis/io/tapis' / path / 'tool.yaml').read_text())
            self.assertEqual(tool['runtime'].get('idempotency'), 'at_most_once', path)

    def test_built_requests_declare_the_tapis_read_grant(self):
        for name in ('read_prefix', 'capture_prefix'):
            tool = yaml.safe_load((PACKS / 'tapis/io/tapis/files' / name / 'tool.yaml').read_text())
            self.assertEqual(tool['runtime']['requires']['http'], {'@tapis': 'read'}, name)

    def test_ssh_keygen_runs_the_named_program(self):
        keypair = PACKS / 'tapis/io/tapis/ssh_keypair'
        tool = yaml.safe_load((keypair / 'generate_cli/tool.yaml').read_text())
        processes = [step['launch'] for step in tool['steps'] if step['kind'] == 'process']
        self.assertEqual([p['program'] for p in processes], ['ssh_keygen'])
        self.assertEqual(tool['runtime']['requires']['exec'], {'@programs': ['ssh_keygen']})
        self.assertFalse(any(step['kind'] == 'bashkit' for step in tool['steps']))
        executable = shutil.which('ssh-keygen')
        if executable is None:
            self.skipTest('OpenSSH keygen is unavailable on this host')
        with tempfile.TemporaryDirectory() as directory:
            launch = processes[0]
            self.assertFalse(launch.get('args'))
            args = []
            for key, value in sorted(launch['options'].items()):
                args.extend([key, value.replace('${{steps.disk.path}}', directory)])
            subprocess.run([executable, *args, *launch['flags']], check=True, stdin=subprocess.DEVNULL)
            public_key = (Path(directory) / 'generated_key.pub').read_text()
            self.assertEqual(public_key.split()[0], 'ssh-ed25519')

    def test_files_outside_every_root_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'packs'
            source.mkdir()
            (source / 'stray.txt').write_text('x')
            with self.assertRaisesRegex(ValueError, 'outside every pack root'):
                release.build(source, Path(directory) / 'out', 'a' * 40)


if __name__ == '__main__':
    unittest.main()
