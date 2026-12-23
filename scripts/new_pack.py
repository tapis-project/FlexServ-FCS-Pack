#!/usr/bin/env python3
"""Create a pack with a visible tool and a declarative Native Shell view.

    python3 scripts/new_pack.py edu.example.greeting --title Greeting --publisher developer

The pack's signed namespace includes the gateway-ui skill and workbench.json.
The greeting tool requests host read access for the local hostname.
"""

import argparse
import json
from pathlib import Path
import re
import sys

from package_pack import refresh

ROOT = Path(__file__).resolve().parents[1]
PACK_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")

TOOLSET = """apiVersion: fcs.flexserv.tacc/v2
kind: Toolset
metadata: {{ version: 1.0.0, description: {description} }}
spec:
  uses_sets: {{}}
runtime:
  visible: true
  requires: {{ host: read }}   # the most any tool here may require
"""

TOOL = """apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata: {{ version: 1.0.0, description: "Say hello from each rank, with its node's name." }}
spec:
  input: {{ type: object, additionalProperties: false }}
  output:
    type: object
    required: [message]
    properties:
      message: {{ type: string }}
runtime:
  visible: true
  idempotency: idempotent
  requires: {{ host: read }}
steps:
  - {{ id: info, kind: call, tool: io.flexserv.base.host.info@2, input: {{}} }}
result:
  message: "Hello from ${{{{steps.info.hostname}}}}"
"""

def scaffold(pack_id, title, publisher, root=ROOT):
    """Create a new pack and return its root."""
    if not PACK_ID.fullmatch(pack_id):
        raise ValueError(f"{pack_id} is not a pack id such as edu.example.network")
    if pack_id == "io.flexserv.base" or pack_id.startswith("io.flexserv.base."):
        raise ValueError("io.flexserv.base is protected: no pack may use it")
    if not title.strip() or len(title) > 100 or not title.isprintable():
        raise ValueError("Use a nonempty single-line title of at most 100 characters")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]*", publisher):
        raise ValueError("Use a publisher name with letters, numbers, spaces, dots, underscores or hyphens")
    pack_root = Path(root) / "packs" / pack_id.rsplit(".", 1)[1]
    if pack_root.exists():
        raise ValueError(f"{pack_root} exists already")
    namespace = pack_root.joinpath(*pack_id.split("."))
    ui = namespace / ".skills/gateway-ui"
    manifest = {
        "version": 1,
        "views": [{
            "id": "greeting", "label": title, "icon": "globe",
            "component": "document", "region": "center",
            "body": [{"type": "tool", "label": "Say hello", "tool": f"{pack_id}.main.hello"}],
        }],
    }
    files = {
        namespace / "main/toolset.yaml": TOOLSET.format(description=json.dumps(f"{title} greeting tools.")),
        namespace / "main/hello/tool.yaml": TOOL.format(),
        ui / "SKILL.md": (
            "---\nname: gateway-ui\ndescription: Open the greeting tool in the workbench.\n---\n\n"
            "Choose **Say hello** in the [workbench view](workbench.json) to read the rank hostname.\n"
        ),
        ui / "workbench.json": json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    refresh(pack_root, version="1.0.0", publisher=publisher)
    return pack_root


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack_id")
    parser.add_argument("--title", required=True, help="the view's name in the workbench")
    parser.add_argument("--publisher", required=True, help="the publisher the site trusts for this namespace")
    parser.add_argument("--root", type=Path, default=ROOT, help="the repository to write into")
    args = parser.parse_args()
    try:
        pack_root = scaffold(args.pack_id, args.title, args.publisher, args.root)
    except ValueError as error:
        sys.exit(str(error))
    print(f"Pack: {pack_root}")


if __name__ == "__main__":
    main()
