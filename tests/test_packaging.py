"""Exercise the pack inventory, archive and rejection contracts of `package_pack.py`."""
import hashlib
import importlib.util
import json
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
TOOLSET = 'apiVersion: fcs.flexserv.tacc/v2\nkind: Toolset\n'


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
                # A pack with an extension packages as a .vsix: its files move under extension/fcs/.
                prefix = 'extension/fcs/' if document.get('ui') else ''
                with zipfile.ZipFile(a) as archive:
                    names = [name for name in archive.namelist() if name.startswith(prefix + namespace.as_posix() + '/')]
                    self.assertEqual(len(names) - 1, len(document['files']), root.name)
                    self.assertEqual(len(archive.namelist()) - len(names), len(document.get('ui', {})) + (2 if prefix else 0), root.name)
                    for name in names:
                        if not name.endswith('/tool.yaml'):
                            continue
                        tool = yaml.safe_load(archive.read(name))
                        self.assertEqual(tool['apiVersion'], 'fcs.flexserv.tacc/v2', name)
                        for step in tool.get('steps', []):
                            if step['kind'] == 'call':
                                self.assertRegex(step['tool'], r'^\.?[a-z0-9_.]+@[1-9][0-9]*$', name)

    def test_a_pack_with_an_extension_packages_as_a_signed_vsix_that_covers_the_extension(self):
        with tempfile.TemporaryDirectory() as directory:
            root, extension = Path(directory) / 'pack', Path(directory) / 'extension'
            v1_pack(root)
            (extension / 'media').mkdir(parents=True)
            manifest = {'name': 'demo', 'publisher': 'tests', 'displayName': 'Demo', 'version': '1.0.0',
                        'engines': {'vscode': '^1.150.0'}, 'browser': './extension.js'}
            (extension / 'package.json').write_text(json.dumps(manifest))
            (extension / 'extension.js').write_text('exports.activate = () => {};\n')
            (extension / 'media/icon.svg').write_text('<svg/>')
            packager.refresh(root, extension=extension)
            inventory = (root / 'io/tapis/pack.yaml').read_bytes()
            document = yaml.safe_load(inventory)
            self.assertEqual(document['ui'], {
                name: hashlib.sha256((extension / name).read_bytes()).hexdigest()
                for name in ('extension.js', 'media/icon.svg', 'package.json')})
            # The inventory now depends on the extension, so checking it needs the extension too.
            with self.assertRaisesRegex(ValueError, 'stale'):
                packager.check(root)

            key = Ed25519PrivateKey.generate()
            a = packager.package(root, Path(directory) / 'tests.demo-1.0.0.vsix', key, extension=extension)
            b = packager.package(root, Path(directory) / 'again.vsix', key, extension=extension)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with zipfile.ZipFile(a) as archive:
                self.assertEqual(sorted(archive.namelist()), sorted([
                    'extension.vsixmanifest', '[Content_Types].xml',
                    'extension/package.json', 'extension/extension.js', 'extension/media/icon.svg',
                    'extension/fcs/io/tapis/pack.yaml', 'extension/fcs/io/tapis/pack.sig',
                    'extension/fcs/io/tapis/demo/toolset.yaml']))
                self.assertEqual(archive.read('extension/fcs/io/tapis/pack.yaml'), inventory)
                key.public_key().verify(archive.read('extension/fcs/io/tapis/pack.sig'), inventory)
                self.assertIn('Id="demo"', archive.read('extension.vsixmanifest').decode())
                self.assertIn('Publisher="tests"', archive.read('extension.vsixmanifest').decode())

            (extension / 'extension.js').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'stale'):
                packager.package(root, Path(directory) / 'out.vsix', extension=extension)
            packager.refresh(root, extension=extension)
            manifest['version'] = '2.0.0'
            (extension / 'package.json').write_text(json.dumps(manifest))
            packager.refresh(root, extension=extension)
            with self.assertRaisesRegex(ValueError, 'version'):
                packager.package(root, Path(directory) / 'out.vsix', extension=extension)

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

    def test_other_api_versions_nesting_and_stray_files_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'pack'
            v1_pack(root)
            (root / 'io/tapis/demo/nested').mkdir()
            (root / 'io/tapis/demo/nested/toolset.yaml').write_text(TOOLSET)
            with self.assertRaisesRegex(ValueError, 'one directory below'):
                packager.check(root)
            (root / 'io/tapis/demo/nested/toolset.yaml').unlink()
            (root / 'README').write_text('stray')
            with self.assertRaisesRegex(ValueError, 'outside the namespace'):
                packager.check(root)
            (root / 'README').unlink()
            (root / 'io/tapis/demo/toolset.yaml').write_text('apiVersion: example.org/v0\nkind: Toolset\n')
            packager.refresh(root)
            with self.assertRaisesRegex(ValueError, 'is not fcs.flexserv.tacc/v2'):
                packager.check(root)


class PackSettings(unittest.TestCase):
    def test_optional_settings_and_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            v1_pack(root)
            packager.check(root)
            settings = root / "io/tapis/settings.yaml"
            settings.write_text("variables: {workers: 4}\n")
            packager.refresh(root)
            inventory = packager.check(root)
            self.assertEqual(inventory["files"]["settings.yaml"],
                             hashlib.sha256(settings.read_bytes()).hexdigest())
            settings.write_text("variables: {workers: 5}\n")
            with self.assertRaisesRegex(ValueError, "stale"):
                packager.check(root)

    def test_settings_reject_unknown_or_ambiguous_sections(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            v1_pack(root)
            settings = root / "io/tapis/settings.yaml"
            for value in ["tools: {}", "resources: 1", "[]", "variables: {x: 1, x: 2}", "policies: {1: true}"]:
                with self.subTest(value):
                    settings.write_text(value)
                    packager.refresh(root)
                    with self.assertRaisesRegex(ValueError, "settings.yaml"):
                        packager.check(root)
            settings.rename(root / "io/tapis/demo/settings.yaml")
            packager.refresh(root)
            with self.assertRaisesRegex(ValueError, "settings.yaml"):
                packager.check(root)


if __name__ == '__main__':
    unittest.main()
