"""Build signed official ZIPs in isolated staging, preserving reviewed UI bytes."""

import hashlib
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
        for name in ["packs", "extensions"]:
            shutil.copytree(name, stage / name)
        for root in (stage / "packs").iterdir():
            doc = package_pack.check(root)
            extension = package_pack.default_extension(root, doc["id"])
            if extension:
                manifest = extension / "package.json"
                info = json.loads(manifest.read_text())
                if info["version"] != numeric:
                    info["version"] = numeric
                    manifest.write_text(json.dumps(info, indent=2) + "\n")
            # Signing still requires an exact scan report for the staged extension.
            package_pack.refresh(root, numeric)
        tmp = stage / "signed"
        release_packs.build(
            stage / "packs", tmp, commit, signing_key=key, scan_reports="scan-reports"
        )
        meta = json.loads((tmp / "pack-source.json").read_text())
        meta["version"] = version
        output.mkdir(exist_ok=True)
        for name, item in list(meta["packs"].items()):
            target = Path(name).stem + ".zip"
            del meta["packs"][name]
            meta["packs"][target] = item
            shutil.copyfile(tmp / name, output / target)
            sha = hashlib.sha256((output / target).read_bytes()).hexdigest()
            (output / (target + ".sha256")).write_text(f"{sha}  {target}\n")
        (output / "pack-source.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    build(
        os.environ["RELEASE_VERSION"],
        load_pem_private_key(
            os.environ["FCS_PACK_SIGNING_KEY"].encode(), password=None
        ),
        Path("dist"),
    )
