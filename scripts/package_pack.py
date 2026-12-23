#!/usr/bin/env python3
"""Inventory, check and package one v2 pack root (design doc, Sections 4 and 14).

A pack root holds one namespace directory, for example `io/flexserv/backend/vllm/`,
whose `pack.yaml` lists the SHA-256 of every other file under it. Toolsets sit exactly one
directory below the namespace directory, and tools one directory below a toolset.

A pack may come with a VS Code extension: its UI for the FlexServ workbench. The
extension is a folder of its own, by convention `extensions/<pack id>/` of the repository.
`pack.yaml` then also lists the extension's files under `ui`, and the pack is packaged as a
`.vsix` that holds both (docs/developer/FORMAT.md).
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


def default_extension(root, pack_id):
    """The pack's extension folder by convention, `extensions/<pack id>/` two levels above the
    pack root, or None when the repository has none for it."""
    directory = Path(root).resolve().parent.parent / "extensions" / pack_id
    return directory if directory.is_dir() else None


def archive_name(root):
    """The release file name of the pack at `root`: a `.vsix` when it has an extension, else a ZIP."""
    root = Path(root)
    extension = default_extension(root, ".".join(namespace_dir(root).parts))
    return root.name + "-pack" + (".vsix" if extension else ".zip")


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
            extras.append((group, root, pack_id + (".vsix" if default_extension(root, pack_id) else ".zip")))
    return extras


def released_roots(repository):
    """Every pack root a release publishes, as `(group, root, file name)`: the official packs
    under `packs/`, then the examples and tutorials."""
    packs = sorted(path for path in (Path(repository) / "packs").iterdir() if path.is_dir())
    return [("packs", root, archive_name(root)) for root in packs] + released_extras(repository)


def inventory_text(directory, pack_id, version, publisher, extension=None):
    """The canonical `pack.yaml` for `directory`, byte for byte what FCS writes and reads.
    With `extension`, it also lists that folder's files under `ui`."""
    lines = [f"apiVersion: {API_VERSION}", "kind: Pack", f"id: {pack_id}",
             f"version: {version}", f"publisher: {publisher}", "files:"]
    lines += [f"  {json.dumps(name)}: {digest}" for name, digest in digests(directory, (PACK_FILE, SIGNATURE_FILE))]
    if extension is not None:
        lines.append("ui:")
        lines += [f"  {json.dumps(name)}: {digest}" for name, digest in digests(extension)]
    return "\n".join(lines) + "\n"


def identity(root):
    """`(namespace directory, pack.yaml document)` of the pack at `root`."""
    namespace = namespace_dir(root)
    path = Path(root) / namespace / PACK_FILE
    if not path.is_file():
        raise ValueError(f"{path} is missing; refresh the inventory explicitly")
    return namespace, yaml.safe_load(path.read_text())


def refresh(root, version=None, publisher=None, extension=None):
    """Rewrite the pack's `pack.yaml`, keeping its version and publisher unless given. The
    pack's extension, given or found by convention, is listed under `ui`."""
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
        extension or default_extension(root, pack_id),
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
    if any(other != path for other in namespace.rglob("settings.yaml")):
        raise ValueError("settings.yaml belongs beside pack.yaml")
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


def check(root, extension=None):
    """Refuse a pack FCS would refuse: stale inventory, stray files, nesting, another apiVersion.
    The inventory is compared with the pack's extension too, given or found by convention."""
    root = Path(root)
    namespace, document = identity(root)
    check_settings(Path(root) / namespace)
    extension = extension or default_extension(root, document["id"])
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
    expected = inventory_text(root / namespace, document["id"], document["version"], document["publisher"], extension)
    if (root / namespace / PACK_FILE).read_bytes() != expected.encode():
        raise ValueError("pack.yaml is stale; refresh it explicitly")
    if document["id"] != ".".join(namespace.parts):
        raise ValueError(f"pack.yaml names {document['id']}, but its directory is {namespace}")
    return document


CONTENT_TYPES = {
    ".json": "application/json", ".js": "application/javascript", ".vsixmanifest": "text/xml",
    ".svg": "image/svg+xml", ".png": "image/png", ".css": "text/css", ".html": "text/html",
    ".md": "text/markdown", ".txt": "text/plain", ".yaml": "text/yaml", ".sig": "application/octet-stream",
}


def vsix_metadata(manifest, names):
    """The two packaging files of a `.vsix`: `extension.vsixmanifest` and `[Content_Types].xml`."""
    from xml.sax.saxutils import quoteattr, escape
    identity = (f'<Identity Language="en-US" Id={quoteattr(manifest["name"])} Version={quoteattr(manifest["version"])} '
                f'Publisher={quoteattr(manifest["publisher"])}/>')
    package = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">\n'
        f'  <Metadata>\n    {identity}\n'
        f'    <DisplayName>{escape(manifest.get("displayName", manifest["name"]))}</DisplayName>\n'
        f'    <Description xml:space="preserve">{escape(manifest.get("description", ""))}</Description>\n'
        '  </Metadata>\n'
        '  <Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>\n'
        '  <Dependencies/>\n'
        '  <Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets>\n'
        '</PackageManifest>\n')
    suffixes = sorted({Path(name).suffix.lower() for name in names if Path(name).suffix})
    types = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        + "".join(f'  <Default Extension={quoteattr(suffix)} ContentType={quoteattr(CONTENT_TYPES.get(suffix, "application/octet-stream"))}/>\n'
                  for suffix in suffixes)
        + '</Types>\n')
    return package.encode(), types.encode()


def package(root, output, signing_key=None, extension=None):
    """Write one deterministic archive of a checked pack root, and its `.sha256` sidecar.

    Without an extension it is a ZIP of the namespace directory. With the pack's extension,
    given or found by convention, it is a `.vsix`: the extension under `extension/` and the
    pack under `extension/fcs/`.
    """
    root, output = Path(root).resolve(), Path(output).resolve()
    if root == output or root in output.parents:
        raise ValueError("Output archive must be outside the Pack")
    namespace = namespace_dir(root)
    extension = extension or default_extension(root, ".".join(namespace.parts))
    document = check(root, extension)
    manifest = None
    if extension is not None:
        extension = Path(extension)
        manifest = json.loads((extension / "package.json").read_text())
        if str(manifest.get("version")) != str(document["version"]):
            raise ValueError(f"The extension's version {manifest.get('version')} differs from the pack's version {document['version']}")
        if not all(isinstance(manifest.get(field), str) and manifest[field] for field in ("name", "publisher")):
            raise ValueError("The extension's package.json needs a name and a publisher")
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
    # In a .vsix the pack sits under extension/fcs/, beside the extension's own files.
    prefix = Path("extension/fcs") if extension is not None else Path()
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
        members.append(((prefix / namespace / name).as_posix(), data, len(parts) >= 4 and parts[2] == "bin"))
    if extension is not None:
        for name, digest in sorted(document["ui"].items()):
            data = (extension / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Extension file changed during packaging: {name}")
            members.append((f"extension/{name}", data, False))
        package_manifest, content_types = vsix_metadata(manifest, [member[0] for member in members] + ["extension.vsixmanifest"])
        members += [("extension.vsixmanifest", package_manifest, False), ("[Content_Types].xml", content_types, False)]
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
    parser.add_argument("--extension", type=Path,
                        help="the pack's VS Code extension folder; default extensions/<pack id>/ of the repository")
    args = parser.parse_args()
    if args.refresh:
        print(refresh(args.root, args.version, extension=args.extension))
    elif args.output:
        print(package(args.root, args.output, extension=args.extension))
    else:
        check(args.root, args.extension)
        print("ok")


if __name__ == "__main__":
    main()
