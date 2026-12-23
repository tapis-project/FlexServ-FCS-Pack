"""The scaffold writes a pack that passes its own checks, and the development command
packages it as a newer signed release each time, without touching the working tree."""
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dev_pack  # noqa: E402
import new_pack  # noqa: E402
import package_pack  # noqa: E402
from jsonschema import Draft202012Validator


class Scaffold(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.pack = new_pack.scaffold("edu.example.network", "Network", "developer", self.root)

    def test_the_new_pack_passes_its_checks_and_names_only_its_own_things(self):
        inventory = package_pack.check(self.pack)
        self.assertEqual((inventory["id"], inventory["publisher"]), ("edu.example.network", "developer"))
        ui = self.pack / "edu/example/network/.skills/gateway-ui"
        manifest = json.loads((ui / "workbench.json").read_text())
        schema = Path(__file__).resolve().parents[1] / "docs/schemas/gateway-ui-v1.schema.json"
        Draft202012Validator(json.loads(schema.read_text())).validate(manifest)
        self.assertEqual(manifest["views"][0]["label"], "Network")
        self.assertEqual(manifest["views"][0]["body"][0]["tool"], "edu.example.network.main.hello")
        self.assertEqual({f for f in inventory["files"] if f.startswith(".skills/")}, {
            ".skills/gateway-ui/SKILL.md", ".skills/gateway-ui/workbench.json"})

    def test_fcs_loads_the_new_pack(self):
        fcs = Path(os.environ.get("FCS_BIN", Path(__file__).resolve().parents[2] / "FlexServ-FCS/target/debug/fcs"))
        if not fcs.is_file():
            self.skipTest(f"no FCS binary at {fcs}; set FCS_BIN")
        result = subprocess.run([str(fcs), "pack", "lint", "--allow-unsigned", str(self.pack)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_a_bad_or_protected_id_or_an_existing_pack_is_refused(self):
        for pack_id in ("network", "Edu.example", "io.flexserv.base.tools"):
            with self.assertRaises(ValueError):
                new_pack.scaffold(pack_id, "x", "developer", self.root)
        with self.assertRaisesRegex(ValueError, "exists"):
            new_pack.scaffold("edu.example.network", "Network", "developer", self.root)

    def test_each_push_is_a_newer_signed_release_and_the_tree_is_unchanged(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.generate()
        into = self.root / "watched"
        into.mkdir()
        before = dev_pack.files_stamp(self.pack)
        first, version = dev_pack.push(self.pack, key, into, now=1000)
        second, newer = dev_pack.push(self.pack, key, into, now=1001)
        self.assertEqual((version, newer), ("1.0.1000", "1.0.1001"))
        self.assertEqual(first, second)
        self.assertEqual([path.name for path in into.iterdir()], ["edu.example.network.zip"])
        with zipfile.ZipFile(second) as package:
            prefix = "edu/example/network/"
            inventory = package.read(prefix + "pack.yaml")
            key.public_key().verify(package.read(prefix + "pack.sig"), inventory)
            self.assertIn(prefix + ".skills/gateway-ui/workbench.json", package.namelist())
        self.assertIn(b"version: 1.0.1001", inventory)
        self.assertEqual(dev_pack.files_stamp(self.pack), before)


if __name__ == "__main__":
    unittest.main()
