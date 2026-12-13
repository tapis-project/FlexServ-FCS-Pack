#!/usr/bin/env python3
"""Write a new pack that works as it stands: one tool, one view, one screen.

    python3 scripts/new_pack.py edu.example.network --title Network --publisher developer

writes, under the repository (or --root):

    packs/<last part of the id>/<id as a path>/pack.yaml     the inventory
    packs/<...>/<id as a path>/main/toolset.yaml            one toolset
    packs/<...>/<id as a path>/main/hello/tool.yaml         one tool: <id>.main.hello, which
                                                            needs `host: read` in the site's ceiling
    extensions/<id>/package.json                            the workbench extension
    extensions/<id>/extension.js                            its (empty) web extension entry
    extensions/<id>/media/icon.svg                          its activity bar icon
    extensions/<id>/screens/index.js                        its screen, which calls the tool
    extensions/<id>/screens/style.css                       its style sheet

Every name the extension contributes starts with the pack id, its screens are written
against @flexserv/workbench contract 1, and the inventory lists every file
(docs/developer/FORMAT.md). Run scripts/dev_pack.py to try it on a running cluster.
"""

import argparse
import json
from pathlib import Path
import re
import sys

from package_pack import refresh

ROOT = Path(__file__).resolve().parents[1]
PACK_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")

TOOLSET = """apiVersion: fcs.flexserv.tacc/v1
kind: Toolset
metadata: {{ version: 1.0.0, description: "{title}: the pack's first tools." }}
spec:
  uses_sets: {{}}
runtime:
  visible: true
  requires: {{ host: read }}   # the most any tool here may require
"""

TOOL = """apiVersion: fcs.flexserv.tacc/v1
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
  - {{ id: info, kind: call, tool: io.flexserv.base.host.info@1, input: {{}} }}
result:
  message: "Hello from ${{{{steps.info.hostname}}}}"
"""

ICON = """<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 16 16" fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="5.5"></circle><path d="M5.5 8 L7.5 10 L10.5 6"></path></svg>
"""

SCREEN = """// The screens of {id}. They import only react, @flexserv/workbench and their own files.
import React from "react";
import {{ defineScreens, useWorkbench }} from "@flexserv/workbench";

function Main() {{
  const workbench = useWorkbench();
  const [rows, setRows] = React.useState([]);
  const [error, setError] = React.useState(null);
  const hello = async () => {{
    setError(null);
    try {{ setRows(await workbench.callTool("{id}.main.hello", {{}})); }}
    catch (reason) {{ setError(String(reason.message || reason)); }}
  }};
  return React.createElement("section", {{ className: "{css}", "aria-label": "{title}" }},
    React.createElement("button", {{ type: "button", className: "btn", onClick: hello }}, "Say hello"),
    error && React.createElement("p", {{ role: "alert" }}, error),
    React.createElement("ul", null, rows.map(row => React.createElement("li", {{ key: row.rank }},
      `rank ${{row.rank}}: ${{row.status === "succeeded" ? row.output.message : row.error}}`))));
}}

export default defineScreens({{
  contract: 1,
  screens: {{ "{id}.main": Main }},
}});
"""

EXTENSION = """// {id}: a web extension. Its screens are the modules under screens/, which the workbench
// page loads and the FlexServ application draws; commands of its own would be added here.
'use strict';

function activate() {{ }}

function deactivate() {{ }}

module.exports = {{ activate, deactivate }};
"""

STYLE = """.{css} {{ display: flex; flex-direction: column; gap: 8px; padding: 8px; }}
"""


def scaffold(pack_id, title, publisher, root=ROOT):
    """Write the new pack under `root`; returns the pack root and the extension folder."""
    if not PACK_ID.match(pack_id):
        raise ValueError(f"{pack_id} is not a pack id such as edu.example.network")
    if pack_id == "io.flexserv.base" or pack_id.startswith("io.flexserv.base."):
        raise ValueError("io.flexserv.base is protected: no pack may use it")
    pack_root = Path(root) / "packs" / pack_id.rsplit(".", 1)[1]
    extension = Path(root) / "extensions" / pack_id
    for path in (pack_root, extension):
        if path.exists():
            raise ValueError(f"{path} exists already")
    namespace = pack_root.joinpath(*pack_id.split("."))
    css = pack_id.replace(".", "-")
    files = {
        namespace / "main/toolset.yaml": TOOLSET.format(title=title),
        namespace / "main/hello/tool.yaml": TOOL.format(id=pack_id),
        extension / "extension.js": EXTENSION.format(id=pack_id),
        extension / "media/icon.svg": ICON,
        extension / "screens/index.js": SCREEN.format(id=pack_id, title=title, css=css),
        extension / "screens/style.css": STYLE.format(css=css),
        extension / "package.json": json.dumps({
            "name": pack_id.replace(".", "-"),
            "publisher": re.sub(r"[^A-Za-z0-9-]", "-", publisher).lower(),
            "displayName": title,
            "description": f"The workbench screens of the {pack_id} pack.",
            "version": "1.0.0",
            "engines": {"vscode": "^1.150.0"},
            "categories": ["Other"],
            "extensionDependencies": ["flexserv.core"],
            "browser": "./extension.js",
            "contributes": {
                # VS Code allows no dots in a view container's id: it takes the hyphenated id.
                "viewsContainers": {"activitybar": [{"id": f"{css}-box", "title": title, "icon": "media/icon.svg"}]},
                "views": {f"{css}-box": [{"type": "webview", "id": f"{pack_id}.main", "name": title,
                                               "when": f"!flexserv.hide.{pack_id}.main"}]},
            },
            "flexserv": {
                "contract": 1,
                "pack": pack_id,
                "surfaces": {f"{pack_id}.main": f"{pack_id}.main"},
                "screens": "./screens/index.js",
                "styles": ["./screens/style.css"],
                "tools": [],
            },
        }, indent=2) + "\n",
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (namespace / "pack.yaml").write_text(
        f"apiVersion: fcs.flexserv.tacc/v1\nkind: Pack\nid: {pack_id}\nversion: 1.0.0\npublisher: {publisher}\nfiles: {{}}\n")
    refresh(pack_root, extension=extension)
    return pack_root, extension


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack_id")
    parser.add_argument("--title", required=True, help="the view's name in the workbench")
    parser.add_argument("--publisher", required=True, help="the publisher the site trusts for this namespace")
    parser.add_argument("--root", type=Path, default=ROOT, help="the repository to write into")
    args = parser.parse_args()
    try:
        pack_root, extension = scaffold(args.pack_id, args.title, args.publisher, args.root)
    except ValueError as error:
        sys.exit(str(error))
    print(f"Pack: {pack_root}\nExtension: {extension}")


if __name__ == "__main__":
    main()
