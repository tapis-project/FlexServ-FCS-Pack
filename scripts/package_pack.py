#!/usr/bin/env python3
"""Inventory, check and package one v2 pack root (design doc, Sections 4 and 14).

A pack root holds one namespace directory, for example `io/flexserv/backend/vllm/`,
whose `pack.yaml` lists the SHA-256 of every other file under it. Toolsets sit exactly one
directory below the namespace directory, and tools one directory below a toolset.

The connected workbench reads the namespace's signed .skills/gateway-ui/workbench.json.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

import yaml

API_VERSION = "fcs.flexserv.tacc/v2"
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


def digests(directory, skip=()):
    """`(relative path, sha256)` of every regular file under `directory`, sorted by path."""
    rows = []
    for path in sorted(Path(directory).rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Pack links are forbidden: {path}")
        if path.is_dir():
            continue
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"Non-regular or linked Pack entry: {path}")
        name = path.relative_to(directory).as_posix()
        if name not in skip:
            rows.append((name, hashlib.sha256(path.read_bytes()).hexdigest()))
    return sorted(rows)


def archive_name(root):
    """Official pack ZIP name for a source root."""
    return Path(root).name + "-pack.zip"


# What a release of this repository publishes besides the official packs under `packs/`, by
# group. They are released under their pack id, so their file names never collide with the
# official packs' or each other's.
RELEASED_EXAMPLES = ("examples/tapis-upload/pack",)
RELEASED_TUTORIALS = (
    "examples/arithmetic/four-additions",
    "examples/arithmetic/composition",
    "examples/network-view/packs/network",
)


def released_extras(repository):
    """The examples and tutorials a release publishes, as `(group, root, file name)`."""
    extras = []
    for group, paths in (("examples", RELEASED_EXAMPLES), ("tutorials", RELEASED_TUTORIALS)):
        for path in paths:
            root = Path(repository) / path
            pack_id = identity(root)[1]["id"]
            extras.append((group, root, pack_id + ".zip"))
    return extras


def released_roots(repository):
    """Every pack root a release publishes, as `(group, root, file name)`: the official packs
    under `packs/`, then the examples and tutorials."""
    packs = sorted(path for path in (Path(repository) / "packs").iterdir() if path.is_dir())
    return [("packs", root, archive_name(root)) for root in packs] + released_extras(repository)


def inventory_text(directory, pack_id, version, publisher):
    """Canonical inventory of the namespace, including skill and workbench assets."""
    lines = [f"apiVersion: {API_VERSION}", "kind: Pack", f"id: {pack_id}",
             f"version: {version}", f"publisher: {publisher}", "files:"]
    lines += [f"  {json.dumps(name)}: {digest}" for name, digest in digests(directory, (PACK_FILE, SIGNATURE_FILE))]
    return "\n".join(lines) + "\n"


def identity(root):
    """`(namespace directory, pack.yaml document)` of the pack at `root`."""
    namespace = namespace_dir(root)
    path = Path(root) / namespace / PACK_FILE
    if not path.is_file():
        raise ValueError(f"{path} is missing; refresh the inventory explicitly")
    return namespace, yaml.safe_load(path.read_text())


def refresh(root, version=None, publisher=None):
    """Rewrite the pack inventory, preserving version and publisher unless given."""
    root = Path(root)
    namespace = namespace_dir(root)
    path = root / namespace / PACK_FILE
    current = yaml.safe_load(path.read_text()) if path.is_file() else {}
    pack_id = ".".join(namespace.parts)
    text = inventory_text(
        root / namespace,
        pack_id,
        version or current.get("version", "1.0.0"),
        publisher or current.get("publisher", "TACC"),
    )
    path.write_text(text)
    return hashlib.sha256(text.encode()).hexdigest()


class _SettingsLoader(yaml.SafeLoader):
    """Do not silently discard nested duplicate keys during packaging."""

    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or not key or key in result:
                raise ValueError("settings.yaml requires unique, nonempty string keys")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def check_settings(namespace):
    """Check pack-owned defaults only. Resolution needs a selected site at runtime."""
    path = namespace / "settings.yaml"
    for other in namespace.rglob("settings.yaml"):
        if other == path:
            continue
        # A namespace's signed panel metadata is distinct from pack defaults.
        parts = other.relative_to(namespace).parts
        if (namespace.parts[-3:] != ("io", "flexserv", "backend") or len(parts) != 3
                or parts[1] != "conf" or not other.with_name("engine.yaml").is_file()):
            raise ValueError("settings.yaml belongs beside pack.yaml")
        if other.is_symlink() or not other.is_file() or other.stat().st_size > 1024 * 1024:
            raise ValueError("Panel settings.yaml must be a regular file of at most 1 MiB.")
        entries = yaml.load(other.read_bytes(), Loader=_SettingsLoader)
        fields = ("group", "flag", "label", "help")
        if not isinstance(entries, list) or any(
            not isinstance(entry, dict) or not all(isinstance(entry.get(key), str)
            and entry[key] for key in fields) for entry in entries
        ):
            raise ValueError("Each panel field in settings.yaml needs a group, flag, label and help.")
    if not path.exists():
        return
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("settings.yaml must be a regular file of at most 1 MiB")
    try:
        settings = yaml.load(path.read_bytes(), Loader=_SettingsLoader)
    except yaml.YAMLError as error:
        raise ValueError("Cannot parse settings.yaml") from error
    allowed = {"variables", "resources", "connections", "policies"}
    if not isinstance(settings, dict) or any(
        key not in allowed or not isinstance(section, dict)
        for key, section in settings.items()
    ):
        raise ValueError("settings.yaml accepts only variables, resources, connections and policies mappings")


def check(root):
    """Check the namespace, inventory, settings and tool layout before packaging."""
    root = Path(root)
    namespace, document = identity(root)
    check_settings(Path(root) / namespace)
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
    """Write one deterministic namespace ZIP and its SHA-256 sidecar."""
    root, output = Path(root).resolve(), Path(output).resolve()
    if output.suffix != ".zip":
        raise ValueError("Output filename must end in .zip")
    if root == output or root in output.parents:
        raise ValueError("Output archive must be outside the Pack")
    namespace = namespace_dir(root)
    document = check(root)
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
    members = []
    for name in entries:
        if name == PACK_FILE:
            data = inventory
        elif name == SIGNATURE_FILE:
            data = signature
        else:
            data = (root / namespace / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != document["files"][name]:
                raise ValueError(f"Pack file changed during packaging: {name}")
        parts = Path(name).parts
        members.append(((namespace / name).as_posix(), data, len(parts) >= 4 and parts[2] == "bin"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with zipfile.ZipFile(temporary_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data, executable in sorted(members):
                entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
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
