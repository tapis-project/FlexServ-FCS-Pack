"""The release's own checks: the tag version and the publisher key, without FCS."""
import base64
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_release_version as check  # noqa: E402
import package_pack  # noqa: E402


def encoded(key):
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.urlsafe_b64encode(raw).decode().rstrip('=')


class ReleaseVersion(unittest.TestCase):
    def test_every_released_pack_records_one_version(self):
        versions = {str(package_pack.identity(root)[1]['version']) for root in check.released_roots()}
        self.assertEqual(len(versions), 1, versions)
        self.assertEqual(check.version_problems(versions.pop()), [])

    def test_another_version_names_each_pack(self):
        problems = check.version_problems('0.0.1')
        self.assertIn('io.tapis is 2.0.0', problems)
        self.assertIn('io.flexserv.model is 2.0.0', problems)
        self.assertEqual(len(problems), len(list(check.released_roots())))


class PublisherKey(unittest.TestCase):
    def package(self, directory, key):
        return package_pack.package(ROOT / 'packs/tapis', Path(directory) / 'tapis-pack.zip', signing_key=key)

    def test_the_matching_key_passes(self):
        key = Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as directory:
            self.package(directory, key)
            self.assertEqual(check.signature_problems(directory, check.publisher_key(encoded(key))), [])

    def test_another_key_and_no_signature_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            self.package(directory, Ed25519PrivateKey.generate())
            other = check.publisher_key(encoded(Ed25519PrivateKey.generate()))
            self.assertEqual(check.signature_problems(directory, other),
                             ['tapis-pack.zip is not signed by the publisher key'])
        with tempfile.TemporaryDirectory() as directory:
            self.package(directory, None)
            self.assertEqual(check.signature_problems(directory, other), ['tapis-pack.zip is not signed'])

    def test_missing_native_shell_document_fails_official_release(self):
        key = Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'model'
            shutil.copytree(ROOT / 'packs/model', root)
            (root / 'io/flexserv/model/.skills/gateway-ui/workbench.json').unlink()
            package_pack.refresh(root)
            package_pack.package(root, Path(directory) / 'model-pack.zip', signing_key=key)
            self.assertEqual(check.signature_problems(directory, key.public_key()),
                             ['model-pack.zip lacks a signed .skills/gateway-ui/workbench.json'])

    def test_a_short_key_is_refused(self):
        with self.assertRaises(ValueError):
            check.publisher_key('AAAA')


if __name__ == '__main__':
    unittest.main()
