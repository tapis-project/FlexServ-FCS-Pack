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
    'backend': 'io/flexserv/backend',
    'workbench-cluster': 'io/flexserv/ui/cluster',
    'workbench-inference': 'io/flexserv/ui/inference',
    'workbench-tools': 'io/flexserv/ui/tools',
}


def tool_ids(root):
    """Tool ids from paths alone: the directory holding each tool.yaml, under its pack root."""
    return {'.'.join(path.parent.relative_to(root).parts) for path in root.rglob('tool.yaml')}


class ReleasePacks(unittest.TestCase):
    def test_recipe_index_provenance_is_portable(self):
        root = PACKS / 'backend' / NAMESPACES['backend']
        sources = yaml.safe_load((ROOT / 'tools/recipes/sources.yaml').read_bytes())
        vocabulary = yaml.safe_load((ROOT / 'tools/recipes/vocabulary.yaml').read_bytes())
        self.assertEqual(json.loads((root / 'conf/hardware.json').read_bytes()), vocabulary['hardware'])
        for engine, pin in sources.items():
            source = json.loads((root / engine / 'conf/index.json').read_bytes())['source']
            self.assertNotIn('repository_root', source)
            self.assertRegex(source['commit'], '^[0-9a-f]{40}$')
            self.assertEqual(source['commit'], pin['commit'])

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
                'edu.example.network.zip': 'edu.example.network',
            },
        })
        self.assertEqual(len(outputs), len(NAMESPACES) + len(extras))

    def test_a_release_of_named_roots_packages_only_those(self):
        with tempfile.TemporaryDirectory() as directory:
            outputs = release.build(None, Path(directory), 'a' * 40, roots=[PACKS / 'tapis'])
            source = json.loads((Path(directory) / 'pack-source.json').read_text())
        self.assertEqual([archive.name for archive in outputs], ['tapis-pack.zip'])
        self.assertEqual(list(source['packs']), ['tapis-pack.zip'])

    def test_signed_packs_and_examples_ship_only_their_inventoried_namespace(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        import check_release_version
        key = Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            outputs = release.build(PACKS, out, 'a' * 40, signing_key=key, extras=release.released_extras(ROOT))
            self.assertEqual(check_release_version.signature_problems(out, key.public_key()), [])
            for archive in outputs:
                with self.subTest(pack=archive.name), zipfile.ZipFile(archive) as bundle:
                    self.assertEqual(archive.suffix, '.zip')
                    inventory, = [name for name in bundle.namelist() if name.endswith('/pack.yaml')]
                    manifest = yaml.safe_load(bundle.read(inventory))
                    prefix = manifest['id'].replace('.', '/') + '/'
                    self.assertEqual(inventory, prefix + 'pack.yaml')
                    self.assertCountEqual(bundle.namelist(), [prefix + name for name in
                                                              ['pack.yaml', 'pack.sig', *manifest['files']]])
                    self.assertNotIn('ui', manifest)
                    if manifest['id'] in ('io.tapis', 'io.flexserv.backend'):
                        self.assertFalse(any(name.startswith('.skills/gateway-ui/') for name in manifest['files']))
                        continue
                    for leaf in ('SKILL.md', 'workbench.json'):
                        path = '.skills/gateway-ui/' + leaf
                        self.assertEqual(manifest['files'][path],
                                         hashlib.sha256(bundle.read(prefix + path)).hexdigest())

    def test_release_check_rejects_changed_workbench_payload(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        import check_release_version
        key = Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            archive, = release.build(None, out, 'a' * 40, signing_key=key, roots=[PACKS / 'workbench-tools'])
            with zipfile.ZipFile(archive) as bundle:
                data = {name: bundle.read(name) for name in bundle.namelist()}
            data['io/flexserv/ui/tools/.skills/gateway-ui/workbench.json'] = b'{}'
            with zipfile.ZipFile(archive, 'w') as changed:
                for name, body in data.items():
                    changed.writestr(name, body)
            self.assertTrue(check_release_version.signature_problems(out, key.public_key()))

    def test_scanner_calls_the_tapis_native(self):
        scanner = yaml.safe_load(
            (PACKS / 'tapis/io/tapis/access_credentials/scan_to_secret/tool.yaml').read_text())
        self.assertEqual(scanner['steps'][0]['tool'], 'io.tapis.ops.scan_to_secret@2')

    def test_model_download_runs_on_every_rank(self):
        download = yaml.safe_load(
            (PACKS / 'model/io/flexserv/model/models/download/tool.yaml').read_text())
        self.assertEqual(download['runtime']['distribute'], 'all')
        self.assertEqual(download['runtime']['world'], 'fixed')
        self.assertNotIn('fanout', download['runtime'])
        self.assertEqual(download['runtime']['execution'], 'long_running')
        callees = [step['tool'] for step in download['steps']]
        expected = ('hf_runtime_inspect', 'model_resolve', 'hf_collective_preflight',
                    'hf_collective_transfer', 'hf_collective_finalize')
        self.assertEqual(callees, [f'io.flexserv.model.hf_ops.{name}@2' for name in expected])
        for step in download['steps']:
            self.assertEqual(step['input']['profile'], 'shared_hf')
        for step in download['steps'][-2:]:
            self.assertEqual(step['input']['input']['collective']['collective_ref'],
                             '${{steps.preflight.collective_ref}}')

    def test_no_tool_uses_a_removed_fanout_and_every_rank_tools_are_known(self):
        every_rank = set()
        for path in PACKS.rglob('tool.yaml'):
            runtime = yaml.safe_load(path.read_text()).get('runtime') or {}
            self.assertNotIn(runtime.get('fanout'), ('per_rank', 'ranks'), path)
            if runtime.get('distribute') == 'all':
                every_rank.add(path.parent.name)
        self.assertEqual(every_rank, {'observe', 'start',
                                     'download_shard', 'download'})

    def test_start_rank_gives_each_named_rank_its_own_launch(self):
        tool = yaml.safe_load(
            (PACKS / 'backend' / NAMESPACES['backend'] / 'vllm/start/tool.yaml').read_text())
        self.assertEqual(tool['runtime']['world'], 'fixed')
        self.assertEqual(tool['roles'], {'launch': 'params.targets.exists(t, fcs.rank in t.ranks)'})
        self.assertEqual([step['tool'] for step in tool['steps']],
                         ['io.flexserv.base.data.for_rank@2', 'io.flexserv.base.proc.start@2'])
        launch = tool['spec']['input']['properties']['targets']['items']['properties']['input']
        self.assertEqual(launch['properties']['program'], {'const': 'vllm'})

    def test_each_workflow_launches_with_the_reviewed_targets(self):
        root = PACKS / 'backend' / NAMESPACES['backend']
        for engine in ('vllm','sglang'):
            workflow = root / engine / '.skills' / ('deploy-'+engine) / 'workflow.yaml'
            steps = yaml.safe_load(workflow.read_text())['steps']
            self.assertEqual(steps[-2]['call'], engine+'.start@2')
            self.assertEqual(steps[-2]['with'], {'targets':'${{steps.plan.out.targets}}'})
            self.assertEqual(steps[-1]['call'], engine+'.wait_ready@2')
            self.assertEqual(steps[-1]['targets'], [{'ranks':[0]}])

    def test_deployment_workflow_allocation_example_and_invalid_inputs(self):
        workflow = PACKS / 'backend' / NAMESPACES['backend'] / 'vllm/.skills/deploy-vllm/workflow.yaml'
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
