#!/usr/bin/env python3
"""Publish a development release to a watched directory.

For NativeShell tabs, follow docs/developer/WRITING_A_PACK_UI.md.
The connected workbench reads .skills/gateway-ui/workbench.json.
The extension instructions below apply only to the legacy VS Code host.

    python3 scripts/dev_pack.py packs/network --key ~/.local/state/flexserv/local-demo/publisher.ed25519 \\
        --into <the Gateway's watched pack directory> [--watch]

Each push packages the working pack (and its extension) as a new release: a copy whose
version has a patch number from the clock, so every push is newer than the last and the
Gateway takes it as an upgrade. The copy is scanned with the fixed checks (its record says
"unreviewed", so the site must not require a passing scan, as a development site does not),
signed with your key and put into the watched directory under a temporary name, then
renamed into place. The Gateway checks it, every rank loads it, and the workbench replaces
the extension in place, without a page reload: its views draw again and its open tabs come
back through their serializers. With --watch it pushes again whenever a file of the pack or
extension changes.

The working tree is never changed. The site must trust the key's publisher for the pack's
namespace (`trusted_publishers` in its packs.yaml).
"""

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

import yaml

from package_pack import default_extension, identity, package, refresh
import scan_extension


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
    namespace, document = identity(pack_root)
    extension = default_extension(pack_root, document["id"])
    version = development_version(document["version"], now)
    with tempfile.TemporaryDirectory() as staging:
        staging = Path(staging)
        stage_root = staging / "packs" / pack_root.name
        shutil.copytree(pack_root, stage_root)
        stage_extension = None
        if extension:
            stage_extension = staging / "extensions" / document["id"]
            shutil.copytree(extension, stage_extension)
            (stage_extension / scan_extension.SCAN_RECORD).unlink(missing_ok=True)
            manifest = json.loads((stage_extension / "package.json").read_text())
            manifest["version"] = version
            (stage_extension / "package.json").write_text(json.dumps(manifest, indent=2) + "\n")
            report = scan_extension.scan(stage_extension, review=False)
            if report["verdict"] == "fail":
                raise ValueError("The extension breaks the security rules: " + "; ".join(
                    f"{item['rule']} {item['file']}:{item['line']} {item['explanation']}" for item in report["fixed"]))
            (stage_extension / scan_extension.SCAN_RECORD).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        refresh(stage_root, version=version, extension=stage_extension)
        name = f"{document['id']}.{'vsix' if extension else 'zip'}"
        built = package(stage_root, staging / name, signing_key=key, extension=stage_extension)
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
        extension = default_extension(args.pack_root.resolve(), identity(args.pack_root)[1]["id"])
        last = None
        while True:
            stamp = files_stamp(args.pack_root, extension)
            if stamp != last:
                path, version = push(args.pack_root, key, args.into)
                print(f"Pushed {path.name} {version}", flush=True)
                last = files_stamp(args.pack_root, extension)
            if not args.watch:
                return
            time.sleep(1)
    except (ValueError, OSError, yaml.YAMLError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
