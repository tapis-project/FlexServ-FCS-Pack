# Writing a pack's UI

A pack's UI in the FlexServ workbench is an ordinary VS Code web extension. If you know how to
write the UI part of a VS Code extension, you know almost everything here: views, tree views,
webview views and panels, commands, menus, settings. FlexServ adds one dependency,
`flexserv.core`, whose API reaches the cluster with the operator's own rights and shows pages
that look like FlexServ's own views.

VS Code's own guides apply as they are:
[Extension anatomy](https://code.visualstudio.com/api/get-started/extension-anatomy),
[Web extensions](https://code.visualstudio.com/api/extension-guides/web-extensions),
[Tree view](https://code.visualstudio.com/api/extension-guides/tree-view),
[Webview](https://code.visualstudio.com/api/extension-guides/webview),
[Contribution points](https://code.visualstudio.com/api/references/contribution-points).

## Start from a working pack

```bash
python3 scripts/new_pack.py edu.example.network --title Network --publisher developer
```

This writes a pack with one tool and its extension:

- a view container in the activity bar;
- a tree view listing what the tool answers on each rank;
- Refresh and Open commands on the view;
- an editor tab with a page drawn with FlexServ's components.

Try it on a running local cluster, and keep trying it as you edit:

```bash
python3 scripts/dev_pack.py packs/network --key <publisher key> --into <watched pack directory> --watch
```

Each push is a newer signed release. The Gateway checks it, every rank loads it, and the
workbench replaces the extension in place within seconds, without a page reload. See the
[tutorial](TUTORIAL_NETWORK_VIEW.md) for the whole path to a release.

## The manifest

`extensions/<pack id>/package.json` is a VS Code extension manifest with these rules, which the
Gateway checks before it publishes the extension:

- `name` is the pack id with `-` for `.` (`edu-example-network`); `publisher` is yours.
- The script is a `browser` entry (a web extension), never `main`.
- `extensionDependencies` lists `flexserv.core`.
- Every view, command and setting it contributes starts with the pack id and a dot
  (`edu.example.network.ranks`). A view container, whose id VS Code allows no dots in, starts
  with the hyphenated id and a `-` (`edu-example-network-box`). Commands run from menus and key
  bindings are the pack's own.
- `"flexserv": { "pack": "<pack id>" }`, and nothing else under `flexserv`.

A view may also go in one of FlexServ's own view containers: `flexserv-cluster`,
`flexserv-models`, `flexserv-tools`, `flexserv-vault`, `flexserv-packs`, `flexserv-settings`
in the activity bar, `flexserv-metrics` in the secondary side bar, and `flexserv-messages`
and `flexserv-benchmark` in the panel.

## The script

The script runs in the workbench's extension host, a web worker. It gets the FlexServ API:

```js
const vscode = require('vscode');

function activate(context) {
	const flexserv = vscode.extensions.getExtension('flexserv.core').exports;
	// ...
}
```

| Member | What it does |
| --- | --- |
| `tools.call(name, args, target)` | Call a tool on the ranks with the operator's MCP credential. `target` selects ranks as the Gateway's MCP target does (`{ all: true }`, `{ instance_id }`, `{ ranks: [...] }`); without it the Gateway's default applies. Settles with one row per rank: `{ instance_id, rank, node, status, output, error }`. |
| `tools.list()` | The tools the operator may call. |
| `gateway.request(path, init)` | A request to the Gateway, relative to its address, with the operator's credential (never the administrator's). Settles with `{ status, headers, text, json }`. |
| `showWebview(webview, { script, surface, state, styles })` | Show a FlexServ page in a webview view or panel of the extension (below). Returns a disposable. |
| `connectWebview(webview)` | Only the bridge, for a webview with a page entirely of its own. |

Two commands of FlexServ's open its own dialogs for a pack: `flexserv.deploy` with a model
opens the Deploy dialog, and `flexserv.openRecipe` with an engine and a model opens the Recipe
Browser.

What a call may do is decided by the Gateway from the operator's grants. The API is a
convenience, not a security boundary: the pack's signature, the site's approval and the
security scan are.

## Pages

A webview of the extension shows a page with `showWebview`. The page is a module of the
extension; it is loaded with three modules to import:

- `react`;
- `@flexserv/ui`: the Gateway page's components and FlexServ's data;
- `@flexserv/webview`: the bridge, and messages to and from the page's own extension.

The page also gets FlexServ's style sheet, its light or dark theme, and the operator's
credentials as placeholders that FlexServ Core fills in on the way out.

```js
// extension.js: a tab with a serializer, so that it comes back after a new release.
const page = vscode.Uri.joinPath(context.extensionUri, 'webview', 'main.js');
function show(panel, state) {
	const connection = flexserv.showWebview(panel.webview, { script: page, surface: 'tab:edu.example.network.scene', state });
	const messages = panel.webview.onDidReceiveMessage(message => { /* the page asked for something */ });
	panel.onDidDispose(() => { connection.dispose(); messages.dispose(); });
}
vscode.window.registerWebviewPanelSerializer('edu.example.network.scene', {
	async deserializeWebviewPanel(panel, saved) { show(panel, saved?.state ?? null); },
});
```

```js
// webview/main.js
import React from "react";
import { mount, useFlexServ } from "@flexserv/ui";
import { connect } from "@flexserv/webview";

const extension = connect();

function Scene({ state }) {
  const flexserv = useFlexServ();
  return React.createElement("button", { className: "btn", onClick: () => extension.post({ type: "refresh" }) },
    `${flexserv.models.length} models known`);
}

mount(({ state }) => React.createElement(Scene, { state }));
```

What a page has:

| Name | What it is |
| --- | --- |
| `mount(render)` | Draws the page. `render({ surface, state })` returns what to show; `surface` and `state` are what the extension passed to `showWebview`. A surface named `tab:...` is drawn as FlexServ's editor tabs are, any other as its side views. |
| `useFlexServ()` | `{ models, backends, capabilities, rankKey, refresh(), notify(message, tone) }`, kept current by FlexServ. A page starts no polling of its own. |
| `savePageState(values)` | Keeps what the page itself changed (a view angle, a selection) in its `state`: the extension's serializer gets it back after a new release and shows the page with it. |
| `packPreferences(owner)` | `get(name)` and `set(name, value)` for display preferences under the pack's name. |
| `confirmAction(message)`, `askText(message, value)` | VS Code's own modal question and input box. |
| `Icon`, `Modal`, `PipelineTag`, `modelsApi`, ... | The Gateway page's components and API clients (`newui/src/runtime/api.js` in FlexServ lists them). |
| `connect().post(message)`, `connect().onMessage(listener)` | Messages to and from the page's own extension, as `acquireVsCodeApi().postMessage` and `webview.postMessage` (a message has no `kind` field; FlexServ's own use it). |
| `connect().call('tools.call', { name, args, target })` | The same tool call as the script's, from the page. |

A page runs in a sandbox with an opaque origin. It cannot reach the workbench's page or its
storage, and its content security policy allows no network access: `fetch` reaches only the
Gateway, through FlexServ Core. A page loads its own files only: style sheets through
`styles`, modules by relative import. It sets no `webview.html` of its own.

Use FlexServ's classes (`btn`, `btn-sm`, `card` and the like: the page's style sheet is the
Gateway page's, `newui/dist/workbench/surface.css` in FlexServ) and its components, and VS Code's theme icons in the manifest, so that a pack looks
like the rest of the workbench.

## When a new release arrives

A new release of a pack replaces its extension in place. An extension that has started cannot
be unloaded, so the workbench restarts the extension host without a page reload, which
restarts every extension. Write the extension to come back by itself:

- a webview panel has a serializer (`registerWebviewPanelSerializer`), and its page keeps what
  it needs in the `state` it was shown with and, for what it changes itself, `savePageState`;
- a tree view provides its data again on activation;
- a setting is read again on activation.

Open tabs come back with their state, the side bar's view stays, and nothing reloads the page.

## Security

The [security rules](EXTENSION_SECURITY.md) say what an extension may do, and
`scripts/scan_extension.py` checks them before a release is signed. In short:

- shipped files are readable source;
- the network only through FlexServ;
- no credential handling and no browser storage;
- a page only through `showWebview`;
- no replaced globals.

## Debugging

Use the browser's developer tools:

- The extension host is a web worker: its console messages and errors appear in the page's
  console under the worker.
- Each webview is an iframe with an opaque origin: choose it in the console's context menu to
  inspect the page.
- FlexServ Core reports its own errors with the prefix `FlexServ Core:`.

## Packaging and release

`scripts/package_pack.py` packages the pack and its extension (`extensions/<pack id>/`, or
the folder `--extension` names) as one `.vsix`. The
pack's signed `pack.yaml` lists every file of the extension under `ui`, so one signature covers
both ([package layout](FORMAT.md#a-pack-as-a-vs-code-extension-package)). A release is
scanned, signed with the scan record inside, and published ([releases](RELEASES.md)).
