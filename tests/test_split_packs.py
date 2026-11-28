"""Check the release Packs: one per namespace, disjoint, and together the whole catalog."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('split', ROOT / 'scripts/split_packs.py')
split = importlib.util.module_from_spec(spec)
spec.loader.exec_module(split)


def tool_ids(names):
    """Tool ids from paths alone: the directory holding each tool.yaml."""
    return {name[: -len('/tool.yaml')].replace('/', '.') for name in names if name.endswith('/tool.yaml')}


class SplitPacks(unittest.TestCase):
    def test_catalog_is_exactly_the_two_namespaces(self):
        expected = set((ROOT / 'tests/catalog-tools.txt').read_text().split())
        self.assertEqual(tool_ids(p.relative_to(ROOT / 'pack').as_posix() for p in (ROOT / 'pack').rglob('tool.yaml')), expected)
        for tool in expected:
            self.assertTrue(tool.startswith(('io.tapis.', 'edu.utexas.tacc.deployment.vllm.')), tool)

    def test_archives_are_disjoint_and_cover_the_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            outputs = split.build(ROOT / 'pack', Path(directory), 'a' * 40)
            self.assertEqual({archive.stem for archive in outputs}, {'tapis-pack', 'vllm-pack'})
            merged = {}
            for archive in outputs:
                with zipfile.ZipFile(archive) as packed:
                    data = {name: packed.read(name) for name in packed.namelist()}
                inventory = data.pop('checksums.sha256').decode().splitlines()
                self.assertEqual(len(inventory), len(data))
                for line in inventory:
                    digest, filename = line.split('  ', 1)
                    self.assertEqual(hashlib.sha256(data[filename]).hexdigest(), digest)
                prefix = {'tapis-pack': 'io/tapis/', 'vllm-pack': 'edu/utexas/tacc/deployment/vllm/'}[archive.stem]
                self.assertTrue(all(name.startswith(prefix) for name in data), archive.stem)
                for name, content in data.items():
                    if name.endswith(('/tool.yaml', '/toolset.yaml')):
                        self.assertEqual(yaml.safe_load(content)['apiVersion'], 'fcs.flexserv.tacc/v1', name)
                self.assertFalse(set(merged) & set(data))
                merged.update(data)
            original = {p.relative_to(ROOT / 'pack').as_posix(): p.read_bytes()
                        for p in (ROOT / 'pack').rglob('*') if p.is_file() and p.name != 'checksums.sha256'}
            self.assertEqual(merged, original)
            source = json.loads((Path(directory) / 'pack-source.json').read_text())
            self.assertEqual(source['commit'], 'a' * 40)
            self.assertEqual(set(source['packs']), {archive.stem for archive in outputs})

    def test_scanner_calls_the_tapis_native(self):
        scanner = yaml.safe_load((ROOT / 'pack/io/tapis/access/credentials/scan_to_secret/tool.yaml').read_text())
        self.assertEqual(scanner['steps'][0]['tool'], 'io.tapis.ops.scan_to_secret@1')

    def test_model_download_runs_on_every_rank(self):
        download = yaml.safe_load((ROOT / 'pack/edu/utexas/tacc/deployment/vllm/models/download/tool.yaml').read_text())
        self.assertEqual(download['runtime']['fanout'], 'per_rank')
        self.assertEqual(download['runtime']['execution'], 'long_running')
        callees = [step['tool'] for step in download['steps']]
        self.assertTrue(all(callee.startswith('edu.utexas.tacc.deployment.vllm.ops.') for callee in callees), callees)

    def test_stale_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'pack'
            (root / 'io/tapis/x').mkdir(parents=True)
            (root / 'io/tapis/x/toolset.yaml').write_text('apiVersion: fcs.flexserv.tacc/v1\n')
            (root / 'checksums.sha256').write_text('')
            with self.assertRaisesRegex(ValueError, 'stale'):
                split.build(root, Path(directory) / 'out', 'a' * 40)

    def test_files_outside_both_namespaces_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'pack'
            (root / 'io/flexserv/demo').mkdir(parents=True)
            (root / 'io/flexserv/demo/toolset.yaml').write_text('apiVersion: fcs.flexserv.tacc/v1\n')
            (root / 'checksums.sha256').write_text(split.checksums(root))
            with self.assertRaisesRegex(ValueError, 'outside every release Pack'):
                split.build(root, Path(directory) / 'out', 'a' * 40)


if __name__ == '__main__':
    unittest.main()
