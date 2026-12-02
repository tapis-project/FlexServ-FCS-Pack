#!/usr/bin/env python3
"""Inventory, check and package one v1 pack root (design doc, Sections 4 and 14).

A pack root holds one namespace directory, for example `edu/utexas/tacc/deployment/vllm/`,
whose `pack.yaml` lists the SHA-256 of every other file under it. Toolsets sit exactly one
directory below the namespace directory, and tools one directory below a toolset.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

import yaml

API_VERSION = "fcs.flexserv.tacc/v1"
PACK_FILE = "pack.yaml"
SIGNATURE_FILE = "pack.sig"


def namespace_dir(root):
    """Find the namespace by its inventory, including skill- and overlay-only packs."""
    root = Path(root)
    inventories = list(root.rglob(PACK_FILE))
    if inventories:
        if len(inventories) != 1 or inventories[0].parent == root:
            raise ValueError(f"{root} must hold exactly one namespace inventory")
        return inventories[0].parent.relative_to(root)
    found = {path.parent.parent.relative_to(root) for path in root.rglob("toolset.yaml")}
    if len(found) != 1 or Path(".") in found:
        raise ValueError(f"{root} must hold exactly one namespace; found {sorted(map(str, found))}")
    return found.pop()


def inventory_text(directory, pack_id, version, publisher):
    """The canonical `pack.yaml` for `directory`, byte for byte what FCS writes and reads."""
    rows = []
    for path in sorted(Path(directory).rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Pack links are forbidden: {path}")
        if path.is_dir():
            continue
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"Non-regular or linked Pack entry: {path}")
        name = path.relative_to(directory).as_posix()
        if name not in (PACK_FILE, SIGNATURE_FILE):
            rows.append((name, hashlib.sha256(path.read_bytes()).hexdigest()))
    lines = [f"apiVersion: {API_VERSION}", "kind: Pack", f"id: {pack_id}",
             f"version: {version}", f"publisher: {publisher}", "files:"]
    lines += [f"  {json.dumps(name)}: {digest}" for name, digest in sorted(rows)]
    return "\n".join(lines) + "\n"


def identity(root):
    """`(namespace directory, pack.yaml document)` of the pack at `root`."""
    namespace = namespace_dir(root)
    path = Path(root) / namespace / PACK_FILE
    if not path.is_file():
        raise ValueError(f"{path} is missing; refresh the inventory explicitly")
    return namespace, yaml.safe_load(path.read_text())


def refresh(root, version=None, publisher=None):
    """Rewrite the pack's `pack.yaml`, keeping its version and publisher unless given."""
    root = Path(root)
    namespace = namespace_dir(root)
    path = root / namespace / PACK_FILE
    current = yaml.safe_load(path.read_text()) if path.is_file() else {}
    text = inventory_text(
        root / namespace,
        ".".join(namespace.parts),
        version or current.get("version", "1.0.0"),
        publisher or current.get("publisher", "TACC"),
    )
    path.write_text(text)
    return hashlib.sha256(text.encode()).hexdigest()


def check(root):
    """Refuse a pack FCS would refuse: stale inventory, stray files, nesting, v1alpha3."""
    root = Path(root)
    for stale in ("manifest.json", "fcs_tools", "checksums.sha256"):
        if (root / stale).exists():
            raise ValueError(f"{stale} belongs to a superseded format; v1 packs have pack.yaml")
    namespace, document = identity(root)
    stray = [path for path in root.rglob("*")
             if (path.is_symlink() or not path.is_dir()) and namespace not in path.relative_to(root).parents]
    if stray:
        raise ValueError(f"files outside the namespace directory: {sorted(map(str, stray))}")
    for path in sorted(root.rglob("toolset.yaml")):
        if path.parent.parent != root / namespace:
            raise ValueError(f"{path.relative_to(root)}: toolsets sit one directory below the namespace")
    for path in sorted(root.rglob("tool.yaml")):
        if path.parent.parent.parent != root / namespace and not path.is_relative_to(root / namespace / "templates"):
            raise ValueError(f"{path.relative_to(root)}: tools sit one directory below a toolset")
    for path in sorted(root.rglob("tool.yaml")) + sorted(root.rglob("toolset.yaml")):
        if yaml.safe_load(path.read_text()).get("apiVersion") != API_VERSION:
            raise ValueError(f"{path.relative_to(root)} is not {API_VERSION}")
    expected = inventory_text(root / namespace, document["id"], document["version"], document["publisher"])
    if (root / namespace / PACK_FILE).read_bytes() != expected.encode():
        raise ValueError("pack.yaml is stale; refresh it explicitly")
    if document["id"] != ".".join(namespace.parts):
        raise ValueError(f"pack.yaml names {document['id']}, but its directory is {namespace}")
    return document


def package(root, output, signing_key=None):
    """Write one deterministic ZIP of a checked pack root, and its `.sha256` sidecar."""
    root, output = Path(root).resolve(), Path(output).resolve()
    if root == output or root in output.parents:
        raise ValueError("Output archive must be outside the Pack")
    document = check(root)
    namespace = namespace_dir(root)
    inventory = (root / namespace / PACK_FILE).read_bytes()
    if yaml.safe_load(inventory) != document:
        raise ValueError("pack.yaml changed during packaging")
    entries = sorted([PACK_FILE, *document["files"]])
    signature_path = root / namespace / SIGNATURE_FILE
    signature = signature_path.read_bytes() if signature_path.exists() else None
    if signing_key is not None:
        signed = signing_key.sign(inventory)
        if signature is not None and signature != signed:
            raise ValueError("Existing pack.sig disagrees with the signing key and inventory")
        signature = signed
    if signature is not None:
        if len(signature) != 64:
            raise ValueError("pack.sig must hold a raw 64-byte Ed25519 signature")
        entries = sorted([*entries, SIGNATURE_FILE])
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with zipfile.ZipFile(temporary_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in entries:
                if name == PACK_FILE:
                    data = inventory
                elif name == SIGNATURE_FILE:
                    data = signature
                else:
                    data = (root / namespace / name).read_bytes()
                    if hashlib.sha256(data).hexdigest() != document["files"][name]:
                        raise ValueError(f"Pack file changed during packaging: {name}")
                entry = zipfile.ZipInfo((namespace / name).as_posix(), (1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                parts = Path(name).parts
                executable = len(parts) >= 4 and parts[2] == "bin"
                entry.external_attr = (0o100755 if executable else 0o100644) << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(entry, data)
        os.replace(temporary_path, output)
    finally:
        temporary_path.unlink(missing_ok=True)
    output.with_name(output.name + ".sha256").write_text(
        f"{hashlib.sha256(output.read_bytes()).hexdigest()}  {output.name}\n"
    )
    return output


def main():
    """Refresh a pack's inventory explicitly, check it, or package it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--refresh", action="store_true", help="rewrite pack.yaml")
    parser.add_argument("--version", help="the pack version to record when refreshing")
    args = parser.parse_args()
    if args.refresh:
        print(refresh(args.root, args.version))
    elif args.output:
        print(package(args.root, args.output))
    else:
        check(args.root)
        print("ok")


if __name__ == "__main__":
    main()
