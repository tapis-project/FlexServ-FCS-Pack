#!/usr/bin/env python3
"""Derive the release Packs from the single source catalog, one per namespace."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from package_pack import checksums, package

# Release name -> the namespace directory it carries. The two never call each other.
PACKS = {
    "tapis-pack": Path("io/tapis"),
    "vllm-pack": Path("edu/utexas/tacc/deployment/vllm"),
}
PACK_VERSION = "2.0.0"


def build(source, output, commit):
    """Copy each namespace subtree into its own Pack and rebuild its inventory."""
    source, output = Path(source), Path(output)
    if (source / "checksums.sha256").read_text() != checksums(source):
        raise ValueError("Source inventory is stale; refresh it explicitly")
    covered = {path.relative_to(source) for path in source.rglob("*") if path.is_file()}
    covered.discard(Path("checksums.sha256"))
    for subtree in PACKS.values():
        covered = {path for path in covered if subtree not in path.parents}
    if covered:
        raise ValueError(f"files outside every release Pack: {sorted(map(str, covered))}")
    output.mkdir(parents=True, exist_ok=True)
    archives = []
    for name, subtree in PACKS.items():
        with tempfile.TemporaryDirectory(prefix="split-pack-") as temporary:
            root = Path(temporary)
            shutil.copytree(source / subtree, root / subtree)
            (root / "checksums.sha256").write_text(checksums(root))
            archives.append(package(root, output / (name + ".zip")))
    (output / "pack-source.json").write_text(
        json.dumps(
            dict(
                repository="tapis-project/FlexServ-FCS-Pack",
                commit=commit,
                schema_version=1,
                packs={name: PACK_VERSION for name in PACKS},
            ),
            indent=2,
        )
        + "\n"
    )
    return archives


def main():
    """Package without modifying canonical definitions or refreshing source checksums."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("pack"))
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    build(args.source, args.output, commit)
    inventory = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(args.output.iterdir())
        if p.is_file() and p.name != "release-assets.sha256"
    )
    (args.output / "release-assets.sha256").write_text(inventory)


if __name__ == "__main__":
    main()
