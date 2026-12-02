"""Exercise the pack inventory, archive and rejection contracts of `package_pack.py`."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

import yaml
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_pack', ROOT / 'scripts/package_pack.py')
packager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packager)
TOOLSET = 'apiVersion: fcs.flexserv.tacc/v1\nkind: Toolset\n'


def v1_pack(root):
    """A one-toolset pack root in namespace `io.tapis`, with a fresh inventory."""
    (root / 'io/tapis/demo').mkdir(parents=True)
    (root / 'io/tapis/demo/toolset.yaml').write_text(TOOLSET)
    packager.refresh(root, '1.0.0', 'tests')


class Packaging(unittest.TestCase):
    def test_shipped_packs_package_deterministically(self):
        with tempfile.TemporaryDirectory() as directory:
            for root in sorted((ROOT / 'packs').iterdir()):
                a, b = Path(directory) / 'a.zip', Path(directory) / 'b.zip'
                packager.package(root, a)
                packager.package(root, b)
                self.assertEqual(a.read_bytes(), b.read_bytes(), root.name)
                namespace, document = packager.identity(root)
                with zipfile.ZipFile(a) as archive:
                    names = archive.namelist()
                    self.assertEqual(len(names) - 1, len(document['files']), root.name)
                    for name in names:
                        self.assertTrue(name.startswith(namespace.as_posix() + '/'), name)
                        if not name.endswith('/tool.yaml'):
                            continue
                        tool = yaml.safe_load(archive.read(name))
                        self.assertEqual(tool['apiVersion'], 'fcs.flexserv.tacc/v1', name)
                        self.assertNotIn('name', tool['metadata'], name)
                        self.assertNotIn('legacy_permissions', tool.get('runtime', {}), name)
                        for step in tool.get('steps', []):
                            self.assertNotIn('legacy', step, name)
                            if step['kind'] == 'call':
                                self.assertRegex(step['tool'], r'^\.?[a-z0-9_.]+@[1-9][0-9]*$', name)

    def test_changed_file_requires_a_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'pack'
            v1_pack(root)
            (root / 'io/tapis/demo/script.sh').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'stale'):
                packager.package(root, Path(directory) / 'out.zip')
            packager.refresh(root)
            packager.package(root, Path(directory) / 'out.zip')

    def test_signed_inventory_and_program_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'pack'
            v1_pack(root)
            binary = root / 'io/tapis/demo/add/bin/add'
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b'fixture')
            packager.refresh(root)
            key = Ed25519PrivateKey.generate()
            archive = Path(directory) / 'pack.zip'
            packager.package(root, archive, signing_key=key)
            with zipfile.ZipFile(archive) as payload:
                inventory = payload.read('io/tapis/pack.yaml')
                signature = payload.read('io/tapis/pack.sig')
                self.assertEqual(len(signature), 64)
                key.public_key().verify(signature, inventory)
                with self.assertRaises(InvalidSignature):
                    key.public_key().verify(signature, inventory + b' ')
                self.assertNotIn('pack.sig', yaml.safe_load(inventory)['files'])
                self.assertEqual(payload.getinfo('io/tapis/demo/add/bin/add').external_attr >> 16, 0o100755)
                self.assertEqual(payload.getinfo('io/tapis/pack.yaml').external_attr >> 16, 0o100644)
            first = archive.read_bytes()
            packager.package(root, archive, signing_key=key)
            self.assertEqual(first, archive.read_bytes())
            self.assertFalse((root / 'io/tapis/pack.sig').exists())
            (root / 'io/tapis/pack.sig').write_bytes(signature)
            self.assertEqual(packager.refresh(root), hashlib.sha256(inventory).hexdigest())
            with self.assertRaisesRegex(ValueError, 'disagrees'):
                packager.package(root, archive, signing_key=Ed25519PrivateKey.generate())

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'link').symlink_to('/etc/passwd')
            with self.assertRaisesRegex(ValueError, 'links'):
                packager.inventory_text(root, 'x', '1.0.0', 'tests')

    def test_superseded_formats_nesting_and_stray_files_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'pack'
            v1_pack(root)
            (root / 'checksums.sha256').write_text('')
            with self.assertRaisesRegex(ValueError, 'superseded'):
                packager.check(root)
            (root / 'checksums.sha256').unlink()
            (root / 'io/tapis/demo/nested').mkdir()
            (root / 'io/tapis/demo/nested/toolset.yaml').write_text(TOOLSET)
            with self.assertRaisesRegex(ValueError, 'one directory below'):
                packager.check(root)
            (root / 'io/tapis/demo/nested/toolset.yaml').unlink()
            (root / 'README').write_text('stray')
            with self.assertRaisesRegex(ValueError, 'outside the namespace'):
                packager.check(root)
            (root / 'README').unlink()
            (root / 'io/tapis/demo/toolset.yaml').write_text('schema_version: flexserv.toolset.v1alpha3\n')
            packager.refresh(root)
            with self.assertRaisesRegex(ValueError, 'is not fcs.flexserv.tacc/v1'):
                packager.check(root)


if __name__ == '__main__':
    unittest.main()
