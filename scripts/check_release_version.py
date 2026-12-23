#!/usr/bin/env python3
"""Release checks that need no FCS: the tag's version and the publisher key.

`check_release_version.py 2.0.0` fails unless every released pack (the official packs, the
examples and the tutorials) records version 2.0.0.

`check_release_version.py --signatures dist --publisher-key KEY` fails unless every archive
in `dist` holds a `pack.sig` that verifies its `pack.yaml` against KEY, the publisher's raw
32-byte Ed25519 public key in unpadded base64url. A signing key that does not belong to the
published public key is caught here, before any site sees the release.
"""

import argparse
import base64
import hashlib
from pathlib import Path
import sys
import zipfile

import yaml

from package_pack import PACK_FILE, SIGNATURE_FILE, identity, released_extras

ROOT = Path(__file__).resolve().parents[1]


def released_roots(repository=ROOT):
    """Every root a release packages: each directory under packs/, then the examples and tutorials."""
    packs = sorted(path for path in (Path(repository) / "packs").iterdir() if path.is_dir())
    return packs + [root for _, root, _ in released_extras(repository)]


def version_problems(version, repository=ROOT):
    """Name each released pack whose version is not `version`."""
    problems = []
    for root in released_roots(repository):
        document = identity(root)[1]
        if str(document["version"]) != version:
            problems.append(f"{document['id']} is {document['version']}")
    return problems


def publisher_key(text):
    """Decode an unpadded base64url Ed25519 public key."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if len(raw) != 32:
        raise ValueError("The publisher key must be 32 bytes")
    return Ed25519PublicKey.from_public_bytes(raw)


def signature_problems(directory, key):
    """Name each archive in `directory` whose inventory is unsigned or signed by another key."""
    from cryptography.exceptions import InvalidSignature

    archives = sorted(path for path in Path(directory).iterdir() if path.suffix == ".zip")
    if not archives:
        return [f"there are no archives in {directory}"]
    problems = []
    for archive in archives:
        with zipfile.ZipFile(archive) as bundle:
            names = bundle.namelist()
            inventories = [name for name in names if name.rsplit("/", 1)[-1] == PACK_FILE]
            if len(inventories) != 1:
                problems.append(f"{archive.name} holds {len(inventories)} inventories")
                continue
            signature = inventories[0][: -len(PACK_FILE)] + SIGNATURE_FILE
            if signature not in names:
                problems.append(f"{archive.name} is not signed")
                continue
            try:
                key.verify(bundle.read(signature), bundle.read(inventories[0]))
            except InvalidSignature:
                problems.append(f"{archive.name} is not signed by the publisher key")
                continue
            manifest = yaml.safe_load(bundle.read(inventories[0]))
            prefix = manifest["id"].replace(".", "/") + "/"
            files = manifest["files"]
            if any(name.startswith(".skills/gateway-ui/") for name in files):
                for leaf in ("SKILL.md", "workbench.json"):
                    path = f".skills/gateway-ui/{leaf}"
                    if path not in files:
                        problems.append(f"{archive.name} lacks a signed {path}")
            expected = [prefix + name for name in (PACK_FILE, SIGNATURE_FILE, *files)]
            if sorted(names) != sorted(expected):
                problems.append(f"{archive.name} does not contain exactly the inventoried namespace")
                continue
            for name, digest in files.items():
                if hashlib.sha256(bundle.read(prefix + name)).hexdigest() != digest:
                    problems.append(f"{archive.name} has a digest mismatch for {name}")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("version", nargs="?", help="the version every released pack must record")
    parser.add_argument("--signatures", type=Path, help="directory of signed release archives")
    parser.add_argument("--publisher-key", help="unpadded base64url Ed25519 public key")
    args = parser.parse_args()
    if bool(args.signatures) != bool(args.publisher_key) or bool(args.version) == bool(args.signatures):
        parser.error("give a version, or --signatures with --publisher-key")
    if args.version:
        problems = version_problems(args.version)
    else:
        problems = signature_problems(args.signatures, publisher_key(args.publisher_key))
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        sys.exit(1)
    print("ok")


if __name__ == "__main__":
    main()
