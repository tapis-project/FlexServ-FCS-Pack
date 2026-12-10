#!/usr/bin/env python3
"""Package every pack root under `packs/` into a release ZIP, with source provenance.

Each signed release covers the exact checked-in inventory. Development builds can package the
same source trees without a publisher key.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from package_pack import check, default_extension, package


def build(source, output, commit, signing_key=None):
    """Check and package each pack root; write `pack-source.json`. Return the archives."""
    source, output = Path(source), Path(output)
    roots = sorted(path for path in source.iterdir() if path.is_dir())
    stray = [path for path in source.iterdir() if path.is_file()]
    if stray:
        raise ValueError(f"files outside every pack root: {sorted(map(str, stray))}")
    output.mkdir(parents=True, exist_ok=True)
    archives, versions = [], {}
    for root in roots:
        document = check(root)
        name = root.name + "-pack"
        # A pack with an extension is released as a VS Code extension package that holds both.
        suffix = ".vsix" if default_extension(root, document["id"]) else ".zip"
        archives.append(package(root, output / (name + suffix), signing_key=signing_key))
        versions[name] = {"id": document["id"], "version": str(document["version"])}
    (output / "pack-source.json").write_text(
        json.dumps(
            dict(repository="tapis-project/FlexServ-FCS-Pack", commit=commit,
                 packs=versions),
            indent=2,
        )
        + "\n"
    )
    return archives


def main():
    """Package without modifying any definition or inventory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("packs"))
    parser.add_argument("--output", type=Path, default=Path("dist"))
    key = parser.add_mutually_exclusive_group()
    key.add_argument("--signing-key", type=Path, help="path to the publisher's Ed25519 PKCS#8 PEM")
    key.add_argument("--signing-key-env", help="environment variable holding the publisher's Ed25519 PKCS#8 PEM")
    args = parser.parse_args()
    signing_key = None
    if args.signing_key or args.signing_key_env:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        pem = args.signing_key.read_bytes() if args.signing_key else os.environ[args.signing_key_env].encode()
        signing_key = serialization.load_pem_private_key(pem, password=None)
        if not isinstance(signing_key, Ed25519PrivateKey):
            parser.error("the publisher key must be Ed25519")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    build(args.source, args.output, commit, signing_key=signing_key)
    inventory = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(args.output.iterdir())
        if p.is_file() and p.name != "release-assets.sha256"
    )
    (args.output / "release-assets.sha256").write_text(inventory)


if __name__ == "__main__":
    main()
