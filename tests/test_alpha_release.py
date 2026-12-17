"""Official release tests use an ephemeral key, never the publisher credential."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import official_release


class Release(unittest.TestCase):
    def test_all_official_assets_are_zip_files(self):
        with tempfile.TemporaryDirectory() as work:
            dest = Path(work)
            official_release.build("2.0.0-alpha2", Ed25519PrivateKey.generate(), dest)
            metadata = json.loads((dest / "pack-source.json").read_text())
            self.assertEqual(metadata["version"], "2.0.0-alpha2")
            self.assertEqual(
                set(metadata["packs"]), {p.name for p in dest.glob("*.zip")}
            )
            self.assertEqual(len(metadata["packs"]), 7)
