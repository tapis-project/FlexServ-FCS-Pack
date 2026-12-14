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
import scan_extension  # noqa: E402


class Scaffold(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.pack, self.extension = new_pack.scaffold("edu.example.network", "Network", "developer", self.root)

    def test_the_new_pack_passes_its_checks_and_names_only_its_own_things(self):
        package_pack.check(self.pack)
        self.assertEqual(scan_extension.static_findings(scan_extension.read_extension(self.extension)), [])
        manifest = json.loads((self.extension / "package.json").read_text())
        self.assertEqual((manifest["name"], manifest["publisher"]), ("edu-example-network", "developer"))
        self.assertEqual(manifest["flexserv"], {"pack": "edu.example.network"})
        self.assertIn("flexserv.core", manifest["extensionDependencies"])
        self.assertTrue(all(command["command"].startswith("edu.example.network.") for command in manifest["contributes"]["commands"]))
        self.assertEqual(list(manifest["contributes"]["viewsContainers"]["activitybar"][0].values())[0], "edu-example-network-box")
        self.assertTrue(all(view["id"].startswith("edu.example.network.")
                            for views in manifest["contributes"]["views"].values() for view in views))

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
        before = dev_pack.files_stamp(self.pack, self.extension)
        first, version = dev_pack.push(self.pack, key, into, now=1000)
        second, newer = dev_pack.push(self.pack, key, into, now=1001)
        self.assertEqual((version, newer), ("1.0.1000", "1.0.1001"))
        self.assertEqual(first, second)
        self.assertEqual([path.name for path in into.iterdir()], ["edu.example.network.vsix"])
        with zipfile.ZipFile(second) as package:
            inventory = package.read("extension/fcs/edu/example/network/pack.yaml").decode()
            record = json.loads(package.read("extension/scan.json"))
            self.assertIn("extension/fcs/edu/example/network/pack.sig", package.namelist())
        self.assertIn("version: 1.0.1001", inventory)
        self.assertIn('"scan.json"', inventory)
        self.assertEqual(record["verdict"], "unreviewed")
        self.assertEqual(dev_pack.files_stamp(self.pack, self.extension), before)


if __name__ == "__main__":
    unittest.main()
