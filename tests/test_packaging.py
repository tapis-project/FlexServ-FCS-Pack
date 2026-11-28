"""Exercise the public archive, complete checksum, and rejection contracts."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_pack', ROOT / 'scripts/package_pack.py')
packager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packager)


def v1_pack(root):
    (root / 'io/tapis/demo').mkdir(parents=True)
    (root / 'io/tapis/demo/toolset.yaml').write_text('apiVersion: fcs.flexserv.tacc/v1\nkind: Toolset\n')
    (root / 'checksums.sha256').write_text(packager.checksums(root))


class Packaging(unittest.TestCase):
    def test_portable_deterministic_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b = Path(directory) / 'a.zip', Path(directory) / 'b.zip'
            packager.package(ROOT / 'pack', a)
            packager.package(ROOT / 'pack', b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with zipfile.ZipFile(a) as archive:
                names = archive.namelist()
                self.assertNotIn('manifest.json', names)
                self.assertEqual(len(names) - 1, len(archive.read('checksums.sha256').splitlines()))
                for name in names:
                    if not name.endswith('/tool.yaml'):
                        continue
                    document = yaml.safe_load(archive.read(name))
                    self.assertEqual(document['apiVersion'], 'fcs.flexserv.tacc/v1', name)
                    self.assertNotIn('name', document['metadata'], name)
                    for step in document.get('steps', []):
                        if step['kind'] == 'call':
                            self.assertRegex(step['tool'], r'^\.?[a-z0-9_.]+@[0-9]+$', name)

    def test_changed_asset_requires_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'pack'
            v1_pack(root)
            (root / 'io/tapis/demo/script.sh').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'stale'):
                packager.package(root, Path(directory) / 'out.zip')

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'link').symlink_to('/etc/passwd')
            with self.assertRaisesRegex(ValueError, 'links'):
                packager.checksums(root)

    def test_superseded_formats_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'pack'
            v1_pack(root)
            (root / 'manifest.json').write_text('{"schema_version":"flexserv.fcs-pack.v1alpha3"}')
            (root / 'checksums.sha256').write_text(packager.checksums(root))
            with self.assertRaisesRegex(ValueError, 'v1alpha3'):
                packager.package(root, Path(directory) / 'out.zip')
            (root / 'manifest.json').unlink()
            (root / 'io/tapis/demo/toolset.yaml').write_text('schema_version: flexserv.toolset.v1alpha3\n')
            (root / 'checksums.sha256').write_text(packager.checksums(root))
            with self.assertRaisesRegex(ValueError, 'is not fcs.flexserv.tacc/v1'):
                packager.package(root, Path(directory) / 'out.zip')


if __name__ == '__main__':
    unittest.main()
