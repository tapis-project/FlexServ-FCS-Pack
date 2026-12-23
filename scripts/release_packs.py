#!/usr/bin/env python3
"""Package every released pack into a release archive, with source provenance.

Each pack ZIP starts at its namespace. The signed inventory covers both tool definitions
and NativeShell resources. Local builds can include examples and tutorials.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from package_pack import archive_name, check, package, released_extras


def build(source, output, commit, signing_key=None, extras=(), roots=None):
    """Build the selected namespaces and record their source in pack-source.json."""
    output = Path(output)
    if roots is None:
        source = Path(source)
        stray = [path for path in source.iterdir() if path.is_file()]
        if stray:
            raise ValueError(f"files outside every pack root: {sorted(map(str, stray))}")
        roots = sorted(path for path in source.iterdir() if path.is_dir())
    output.mkdir(parents=True, exist_ok=True)
    archives, groups = [], {"packs": {}, "examples": {}, "tutorials": {}}
    for group, root, filename in [("packs", root, archive_name(root)) for root in roots] + list(extras):
        document = check(root)
        archives.append(package(root, output / filename, signing_key=signing_key))
        groups[group][filename] = {"id": document["id"], "version": str(document["version"]),
                                   "publisher": document["publisher"]}
    (output / "pack-source.json").write_text(
        json.dumps(dict(repository="tapis-project/FlexServ-FCS-Pack", commit=commit, **groups), indent=2) + "\n"
    )
    return archives


def main():
    """Package without modifying any definition."""
    parser = argparse.ArgumentParser(description=__doc__)
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--source", type=Path,
                       help="release the pack roots in this directory; default: this repository's release, "
                            "packs/ with the examples and tutorials")
    which.add_argument("--pack", type=Path, action="append", help="release only this pack root; repeatable")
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
    repository = args.source is None and args.pack is None
    build(args.source or Path("packs"), args.output, commit, signing_key=signing_key,
          extras=released_extras(Path(__file__).resolve().parents[1]) if repository else (), roots=args.pack)
    inventory = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(args.output.iterdir())
        if p.is_file() and p.name != "release-assets.sha256"
    )
    (args.output / "release-assets.sha256").write_text(inventory)


if __name__ == "__main__":
    main()
