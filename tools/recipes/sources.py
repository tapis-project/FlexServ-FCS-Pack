"""Read regular files from immutable Git archives, never from checkout paths."""

import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile


def read_tree(repo: Path, commit: str, folder: str) -> dict[str, bytes]:
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("A source must name an exact commit.")
    data = subprocess.check_output(
        ["git", "--no-replace-objects", "-C", repo, "archive", commit, "--", folder]
    )
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        return {item.name: archive.extractfile(item).read() for item in archive if item.isfile()}


def cells(repo: Path, commit: str) -> list[dict]:
    script = Path(__file__).with_name("export_sglang_cells.mjs").resolve()
    with tempfile.TemporaryDirectory() as root:
        for folder in ("docs/cookbook", "docs/src/snippets"):
            for name, data in read_tree(repo, commit, folder).items():
                path = Path(root) / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(data)
        result = json.loads(
            subprocess.check_output(
                [
                    "node",
                    "--permission",
                    f"--allow-fs-read={root}",
                    f"--allow-fs-read={script}",
                    script,
                    root,
                ]
            )
        )
    if result["failed"] or any("error" in cell for cell in result["rows"]):
        raise ValueError("The cookbook could not render every cell.")
    return result["rows"]
