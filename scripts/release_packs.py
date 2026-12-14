#!/usr/bin/env python3
"""Package every released pack into a release archive, with source provenance.

A release publishes the official packs (each root under `packs/`, as `<root>-pack.zip` or
`.vsix`), the examples and the tutorials (as `<pack id>.zip` or `.vsix`); `pack-source.json`
lists them by group.

Each signed release covers the exact checked-in inventory. Development builds can package the
same source trees without a publisher key.

A pack with an extension is packaged only if the extension passes the fixed security checks,
and is signed only with a passing scan report for exactly its files (scan_extension.py).
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import package_pack
from package_pack import archive_name, check, default_extension, package, refresh, released_extras
import scan_extension


def build(source, output, commit, signing_key=None, scan_reports=None, extras=(), roots=None):
    """Check and package each pack root under `source` (or the pack roots `roots`), and `extras`
    (`(group, root, file name)`, the examples and tutorials); write `pack-source.json`. Return
    the archives.

    `scan_reports` is the directory of `<pack id>.json` reports. Signing a pack that has an
    extension requires its report; the report is published beside the package.
    """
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
        extension = default_extension(root, document["id"])
        report = None
        if extension:
            broken = scan_extension.static_findings(scan_extension.read_extension(extension))
            if broken:
                raise ValueError(f"The extension of {document['id']} breaks the security rules: " + "; ".join(
                    f"{item['rule']} {item['file']}:{item['line']} {item['explanation']}" for item in broken))
            if signing_key is not None:
                path = Path(scan_reports or "") / f"{document['id']}.json"
                if scan_reports is None or not path.is_file():
                    raise ValueError(f"There is no scan report for the extension of {document['id']}; it cannot be signed")
                report = path.read_bytes()
                scan_extension.require_pass(json.loads(report), extension)
                # The record ships in the extension, listed in the inventory, so the signature
                # covers it and the Gateway can check it before it publishes the extension.
                (Path(extension) / scan_extension.SCAN_RECORD).write_bytes(report)
                refresh(root, extension=extension)
                document = check(root)
        archives.append(package(root, output / filename, signing_key=signing_key))
        name = filename.rsplit(".", 1)[0]
        if report is not None:
            (output / (name + "-scan.json")).write_bytes(report)
        groups[group][filename] = {"id": document["id"], "version": str(document["version"]),
                                   "publisher": document["publisher"]}
    (output / "pack-source.json").write_text(
        json.dumps(dict(repository="tapis-project/FlexServ-FCS-Pack", commit=commit, **groups), indent=2) + "\n"
    )
    return archives


def main():
    """Package without modifying any definition; signing adds each scan record to its inventory."""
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
    parser.add_argument("--scan-reports", type=Path, help="directory of extension scan reports; needed to sign a pack with an extension")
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
    build(args.source or Path("packs"), args.output, commit, signing_key=signing_key, scan_reports=args.scan_reports,
          extras=released_extras(Path(__file__).resolve().parents[1]) if repository else (), roots=args.pack)
    inventory = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(args.output.iterdir())
        if p.is_file() and p.name != "release-assets.sha256"
    )
    (args.output / "release-assets.sha256").write_text(inventory)


if __name__ == "__main__":
    main()
