#!/usr/bin/env python3
"""Publish a development release to a watched directory.

For NativeShell tabs, follow docs/developer/WRITING_A_PACK_UI.md.
The connected workbench reads .skills/gateway-ui/workbench.json.

    python3 scripts/dev_pack.py "$root" --key "$DEV_KEY" \\
        --into "$inbox" [--watch]

Each push signs a working copy with a distinct patch version and stages it under a
temporary name before renaming it into place. Even with --watch, staging a
new version cannot replace an active ID. In FlexServ-UI, withdraw the previous
job-added pack and wait for all ranks before staging the next version.
The site must authorize the signing key and namespace under
site.pack_trust.trusted_publishers. For the local Gateway, use publisher
developer and an edu.example.* ID in your lab copy. See the Network tutorial
for the local DEV_KEY and root paths. The working tree stays unchanged.
"""

import argparse
from pathlib import Path
import shutil
import sys
import tempfile
import time

import yaml

from package_pack import identity, package, refresh


def load_key(path):
    """A raw 32-byte Ed25519 private key, as the local demo keeps it."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    data = Path(path).read_bytes()
    if len(data) != 32:
        raise ValueError(f"{path} is not a raw 32-byte Ed25519 key")
    return Ed25519PrivateKey.from_private_bytes(data)


def development_version(version, now=None):
    """`major.minor.<seconds>`: newer than every earlier push of the same major.minor."""
    major, minor = str(version).split(".")[:2]
    return f"{major}.{minor}.{int(now if now is not None else time.time())}"


def push(pack_root, key, into, now=None):
    """Package one development release of the pack at `pack_root` into `into`; returns its path."""
    pack_root = Path(pack_root).resolve()
    _, document = identity(pack_root)
    version = development_version(document["version"], now)
    with tempfile.TemporaryDirectory() as staging:
        staging = Path(staging)
        stage_root = staging / "packs" / pack_root.name
        shutil.copytree(pack_root, stage_root, symlinks=True)
        refresh(stage_root, version=version)
        name = f"{document['id']}.zip"
        built = package(stage_root, staging / name, signing_key=key)
        into = Path(into)
        temporary = into / f".{name}.part"
        shutil.copyfile(built, temporary)
        temporary.rename(into / name)
    return into / name, version


def files_stamp(*folders):
    """The modification times of every file under `folders`."""
    return sorted((str(path), path.stat().st_mtime_ns) for folder in folders if folder
                  for path in Path(folder).rglob("*") if path.is_file())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack_root", type=Path)
    parser.add_argument("--key", type=Path, required=True, help="raw 32-byte Ed25519 private key of the publisher")
    parser.add_argument("--into", type=Path, required=True, help="the Gateway's watched pack directory")
    parser.add_argument("--watch", action="store_true", help="push again whenever a file changes")
    args = parser.parse_args()
    try:
        key = load_key(args.key)
        last = None
        while True:
            stamp = files_stamp(args.pack_root)
            if stamp != last:
                path, version = push(args.pack_root, key, args.into)
                print(f"Pushed {path.name} {version}", flush=True)
                last = files_stamp(args.pack_root)
            if not args.watch:
                return
            time.sleep(1)
    except (ValueError, OSError, yaml.YAMLError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
