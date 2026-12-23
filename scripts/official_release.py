"""Build signed official ZIPs in isolated staging, preserving reviewed UI bytes."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from cryptography.hazmat.primitives.serialization import load_pem_private_key

import package_pack
import release_packs


def build(version, key, output):
    numeric = version.split("-")[0]
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work)
        packs = stage / "packs"
        shutil.copytree("packs", packs, symlinks=True)
        for root in packs.iterdir():
            package_pack.check(root)
            package_pack.refresh(root, numeric)
        release_packs.build(packs, output, commit, signing_key=key)
        meta = json.loads((output / "pack-source.json").read_text())
        meta["version"] = version
        (output / "pack-source.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    build(
        os.environ["RELEASE_VERSION"],
        load_pem_private_key(
            os.environ["FCS_PACK_SIGNING_KEY"].encode(), password=None
        ),
        Path("dist"),
    )
