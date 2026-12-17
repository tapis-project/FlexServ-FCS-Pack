#!/usr/bin/env python3
"""Generate a pack with a legacy VS Code web extension.

For NativeShell tabs, follow docs/developer/WRITING_A_PACK_UI.md.
The connected workbench reads .skills/gateway-ui/workbench.json.
The extension instructions below apply only to the legacy VS Code host.

    python3 scripts/new_pack.py edu.example.network --title Network --publisher developer

writes, under the repository (or --root):

    packs/<last part of the id>/<id as a path>/pack.yaml     the inventory
    packs/<...>/<id as a path>/main/toolset.yaml            one toolset
    packs/<...>/<id as a path>/main/hello/tool.yaml         one tool: <id>.main.hello, which
                                                            needs `host: read` in the site's ceiling
    extensions/<id>/package.json                            the workbench extension: a view
                                                            container, a tree view, commands
    extensions/<id>/extension.js                            its script: the tree view lists the
                                                            tool's answer per rank; a command
                                                            opens the tab
    extensions/<id>/media/icon.svg                          its activity bar icon
    extensions/<id>/webview/main.js                         the tab's page, drawn with FlexServ's
                                                            components (@flexserv/ui)
    extensions/<id>/webview/style.css                       the page's style sheet

The extension is a plain VS Code web extension that uses the FlexServ API of flexserv.core. Every name it contributes starts with the pack id, and
the inventory lists every file (docs/developer/FORMAT.md). Run scripts/dev_pack.py to try it
on a running cluster.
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
metadata: {{ version: 1.0.0, description: "{title}: the pack's first tools." }}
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

ICON = """<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 16 16" fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="5.5"></circle><path d="M5.5 8 L7.5 10 L10.5 6"></path></svg>
"""

EXTENSION = """// {id}: the extension's script. The tree view lists what the tool {id}.main.hello
// answers on each rank; a rank's item, or the view's Open button, opens the tab, whose page is
// webview/main.js. Everything reaches the ranks through the FlexServ API of flexserv.core.
'use strict';
const vscode = require('vscode');

const TOOL = '{id}.main.hello';
const TAB = '{id}.hello';

function activate(context) {{
	const flexserv = vscode.extensions.getExtension('flexserv.core').exports;
	const file = path => vscode.Uri.joinPath(context.extensionUri, 'webview', path);
	let rows = [];
	let tab = null;
	const changed = new vscode.EventEmitter();

	// One row per rank: {{ instance_id, rank, node, status, output, error }}.
	async function refresh() {{
		try {{
			rows = await flexserv.tools.call(TOOL, {{}});
		}} catch (error) {{
			rows = [];
			void vscode.window.showErrorMessage(`${{TOOL}}: ${{error.message}}`);
		}}
		changed.fire();
		if (tab) void tab.panel.webview.postMessage({{ type: 'rows', rows }});
	}}

	/** Show the page in `panel` and answer its messages. */
	function adopt(panel, selected) {{
		const connection = flexserv.showWebview(panel.webview, {{
			script: file('main.js'), styles: [file('style.css')], surface: `tab:${{TAB}}`, state: {{ rows, selected }},
		}});
		const messages = panel.webview.onDidReceiveMessage(message => {{
			if (message?.type === 'refresh') void refresh();
		}});
		tab = {{ panel }};
		panel.onDidDispose(() => {{ connection.dispose(); messages.dispose(); tab = null; }});
	}}

	function open(row) {{
		const selected = row?.rank ?? null;
		if (tab) {{
			tab.panel.reveal();
			void tab.panel.webview.postMessage({{ type: 'rows', rows, selected }});
			return;
		}}
		const panel = vscode.window.createWebviewPanel(TAB, '{title}', vscode.ViewColumn.One, {{ retainContextWhenHidden: true }});
		panel.iconPath = new vscode.ThemeIcon('globe');
		adopt(panel, selected);
	}}

	const view = vscode.window.createTreeView('{id}.ranks', {{
		treeDataProvider: {{
			onDidChangeTreeData: changed.event,
			getChildren: () => rows,
			getTreeItem: row => {{
				const item = new vscode.TreeItem(`rank ${{row.rank}}`);
				item.description = row.status === 'succeeded' ? row.output?.message : row.error;
				item.iconPath = new vscode.ThemeIcon(row.status === 'succeeded' ? 'pass' : 'error');
				item.command = {{ command: '{id}.open', title: 'Open', arguments: [row] }};
				return item;
			}},
		}},
	}});
	// The tool is called once the view is first shown, and on Refresh.
	let asked = false;
	context.subscriptions.push(
		view,
		view.onDidChangeVisibility(() => {{ if (view.visible && !asked) {{ asked = true; void refresh(); }} }}),
		vscode.commands.registerCommand('{id}.refresh', refresh),
		vscode.commands.registerCommand('{id}.open', open),
		// The tab comes back with its rows after the extension is replaced (a new release).
		vscode.window.registerWebviewPanelSerializer(TAB, {{
			async deserializeWebviewPanel(panel, saved) {{
				rows = Array.isArray(saved?.state?.rows) ? saved.state.rows : rows;
				adopt(panel, saved?.state?.selected ?? null);
			}},
		}}),
	);
	if (view.visible) {{ asked = true; void refresh(); }}
}}

function deactivate() {{ }}

module.exports = {{ activate, deactivate }};
"""

PAGE = """// The page of {id}'s tab. It imports only react, @flexserv/ui, @flexserv/webview and its own
// files. It draws the rows its extension sends, and asks the extension to call the tool again.
import React from "react";
import {{ mount }} from "@flexserv/ui";
import {{ connect }} from "@flexserv/webview";

const extension = connect();

function Hello({{ initial }}) {{
  const [rows, setRows] = React.useState(initial?.rows || []);
  const [selected, setSelected] = React.useState(initial?.selected ?? null);
  React.useEffect(() => extension.onMessage(message => {{
    if (message?.type !== "rows") return;
    setRows(message.rows);
    if ("selected" in message) setSelected(message.selected);
  }}), []);
  return React.createElement("section", {{ className: "{css}", "aria-label": "{title}" }},
    React.createElement("h2", null, "{title}"),
    React.createElement("button", {{ type: "button", className: "btn", onClick: () => extension.post({{ type: "refresh" }}) }}, "Say hello again"),
    React.createElement("ul", null, rows.map(row => React.createElement("li", {{ key: row.rank, className: row.rank === selected ? "selected" : undefined }},
      `rank ${{row.rank}}: ${{row.status === "succeeded" ? row.output?.message : row.error}}`))));
}}

mount(({{ state }}) => React.createElement(Hello, {{ initial: state }}));
"""

STYLE = """.{css} {{ display: flex; flex-direction: column; gap: 8px; padding: 16px; }}
.{css} .selected {{ font-weight: 600; }}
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
        extension / "extension.js": EXTENSION.format(id=pack_id, title=title),
        extension / "media/icon.svg": ICON,
        extension / "webview/main.js": PAGE.format(id=pack_id, title=title, css=css),
        extension / "webview/style.css": STYLE.format(css=css),
        extension / "package.json": json.dumps({
            "name": pack_id.replace(".", "-"),
            "publisher": re.sub(r"[^A-Za-z0-9-]", "-", publisher).lower(),
            "displayName": title,
            "description": f"The workbench views of the {pack_id} pack.",
            "version": "1.0.0",
            "engines": {"vscode": "^1.150.0"},
            "categories": ["Other"],
            "extensionDependencies": ["flexserv.core"],
            "browser": "./extension.js",
            "activationEvents": ["onStartupFinished"],
            "contributes": {
                # VS Code allows no dots in a view container's id: it takes the hyphenated id.
                "viewsContainers": {"activitybar": [{"id": f"{css}-box", "title": title, "icon": "media/icon.svg"}]},
                "views": {f"{css}-box": [{"id": f"{pack_id}.ranks", "name": title}]},
                "commands": [
                    {"command": f"{pack_id}.refresh", "title": "Refresh", "category": title, "icon": "$(refresh)"},
                    {"command": f"{pack_id}.open", "title": f"Open {title}", "category": title, "icon": "$(open-preview)"},
                ],
                "menus": {"view/title": [
                    {"command": f"{pack_id}.refresh", "when": f"view == {pack_id}.ranks", "group": "navigation"},
                    {"command": f"{pack_id}.open", "when": f"view == {pack_id}.ranks", "group": "navigation"},
                ]},
            },
            "flexserv": {"pack": pack_id},
        }, indent=2) + "\n",
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (namespace / "pack.yaml").write_text(
        f"apiVersion: fcs.flexserv.tacc/v2\nkind: Pack\nid: {pack_id}\nversion: 1.0.0\npublisher: {publisher}\nfiles: {{}}\n")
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
