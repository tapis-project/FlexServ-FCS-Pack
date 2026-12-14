# Tutorial: a network view of the cluster

You build one pack, `edu.example.network`, from nothing to a second release. It has tools that
run on every FCS rank, and a workbench extension with a tree view of every node's network
interfaces and a 3D scene of every node and every network joining them. Along the way you use
every step a pack goes through: scaffold, tools, the extension, the edit-and-see loop,
packaging, signing, the security scan, release, download, install through the Gateway, and a hot
upgrade. The finished pack, as at the end of the second release, is in
[examples/network-view](../../examples/network-view/README.md); each release of this repository
also publishes it, signed, as `edu.example.network.vsix`.

The extension is a plain VS Code web extension: if you know how to write the UI part of one,
you know most of this. FlexServ adds the `flexserv.core` dependency. Its API calls the ranks'
tools with the operator's rights and shows pages drawn with FlexServ's own look
([Writing a pack's UI](WRITING_A_PACK_UI.md)).

This pack is not shipped: you build it. It was built once, exactly as written here, on a
three-rank local stack (`FlexServ/run-local-with-fcs.sh` in hot pack mode), and checked by
`FlexServ/newui/scripts/workbench-tutorial.mjs`, the hot upgrade included.

What you need:

- A clone of this repository; run the commands from its root.
- A cluster with pack installation on. For the local stack:
  `XDG_STATE_HOME=<dir> FLEXSERV_LOCAL_PACK_DIR=<watched dir> ./run-local-with-fcs.sh` in
  FlexServ. Its site trusts the publisher `developer` (the local demo key,
  `<XDG_STATE_HOME>/flexserv/local-demo/publisher.ed25519`) for `edu.example.*` with the
  ceiling `host: read`, does not require a scan for extensions, and grants the local user
  `edu.example.*`.
- On a real cluster, ask the site to do the same for your key: a `trusted_publishers` entry
  with `namespaces` and `ceiling` in its `packs.yaml` (FCS `docs/user_guide/PACKS.md`).

## 1. Create the pack; try it on the cluster

```bash
python3 scripts/new_pack.py edu.example.network --title Network --publisher developer
python3 scripts/dev_pack.py packs/network --key <publisher key> --into <watched dir> --watch
```

The scaffold writes two folders:

- `packs/network/`: the pack, with one toolset `main` and a tool `hello`;
- `extensions/edu.example.network/`: the extension, with a **Network** container in the
  activity bar, a tree view, two commands and an editor tab.

`dev_pack.py --watch` packages a new release of your working tree every time a file changes
and drops it into the Gateway's watched directory. The Gateway checks it with FCS's own
checks, every rank loads it, and the workbench replaces the extension in place, without a page
reload. Each push is a newer version (`1.0.<seconds>`), so it is always taken as an upgrade.

Open the workbench and choose **Network** in the activity bar: one row per rank with its
answer. Click a row and a tab shows the same rows, drawn with FlexServ's look. If nothing
appears, open **Packs** (administrators): the pack's row in Activated Packs, and its ranks below it, say why.

## 2. A tool that reads the node's interfaces

FCS already observes each node: `io.flexserv.base.host.info` reports, among the rest, every
network interface with its addresses, fabric type and negotiated link speed, and which
interface carries RDMA. Your tool calls it and keeps the network part. Add
`packs/network/edu/example/network/nodes/toolset.yaml`:

```yaml
apiVersion: fcs.flexserv.tacc/v1
kind: Toolset
metadata: { version: 1.0.0, description: "The networks of the cluster's nodes." }
spec:
  uses_sets: {}
runtime:
  visible: true
  requires: { host: read }   # the most any tool here may require
```

and `nodes/interfaces/tool.yaml`:

```yaml
apiVersion: fcs.flexserv.tacc/v1
kind: Tool
metadata: { version: 1.0.0, description: "Each network interface of this rank's node: name, addresses, fabric type and whether it carries RDMA." }
spec:
  input: { type: object, additionalProperties: false }
  output:
    type: object
    required: [hostname, interfaces]
    properties:
      hostname: { type: string }
      interfaces:
        type: array
        items: { type: object }
      rdma_interface: { type: [string, "null"] }
runtime:
  visible: true
  idempotency: idempotent
  requires: { host: read }
steps:
  # The node's facts come from FCS's own host observation; this tool only picks the network.
  - { id: info, kind: call, tool: io.flexserv.base.host.info@1, input: {} }
result:
  hostname: "${{steps.info.hostname}}"
  interfaces: "${{steps.info.network.data}}"
  rdma_interface: "${{steps.info.network.shortcuts.rdma_interface}}"
```

A toolset's `requires` is the most any of its tools may require; the site's ceiling for your
publisher must cover it. Every file of a pack is listed in its `pack.yaml`. The development
command refreshes that list in its copy; for your own tree:

```bash
python3 scripts/package_pack.py packs/network --refresh
```

Call `edu.example.network.nodes.interfaces` from the **Tool Playground** on one rank and read
its result.

## 3. The manifest: a tree view, commands, a menu and a setting

The extension's `package.json` declares what VS Code shows. Replace the scaffold's with:

```json
{
  "name": "edu-example-network",
  "publisher": "developer",
  "displayName": "Network",
  "description": "Every node of the cluster and every network that joins them: a tree view and a 3D scene.",
  "version": "1.0.0",
  "engines": {
    "vscode": "^1.150.0"
  },
  "categories": [
    "Other"
  ],
  "extensionDependencies": [
    "flexserv.core"
  ],
  "browser": "./extension.js",
  "activationEvents": [
    "onStartupFinished"
  ],
  "contributes": {
    "viewsContainers": {
      "activitybar": [
        { "id": "edu-example-network-box", "title": "Network", "icon": "media/icon.svg" }
      ]
    },
    "views": {
      "edu-example-network-box": [
        { "id": "edu.example.network.nodes", "name": "Network" }
      ]
    },
    "commands": [
      { "command": "edu.example.network.refresh", "title": "Refresh", "category": "Network", "icon": "$(refresh)" },
      { "command": "edu.example.network.openScene", "title": "Open the Network Scene", "category": "Network", "icon": "$(globe)" }
    ],
    "menus": {
      "view/title": [
        { "command": "edu.example.network.refresh", "when": "view == edu.example.network.nodes", "group": "navigation" },
        { "command": "edu.example.network.openScene", "when": "view == edu.example.network.nodes", "group": "navigation" }
      ],
      "view/item/context": [
        { "command": "edu.example.network.openScene", "when": "view == edu.example.network.nodes && viewItem == node", "group": "inline" }
      ]
    },
    "configuration": {
      "title": "Network",
      "properties": {
        "edu.example.network.defaultLayer": {
          "type": "string",
          "default": "",
          "description": "The network the scene shows first, as an IPv4 /24 such as 10.0.0.0/24. Empty: the first network."
        }
      }
    }
  },
  "flexserv": {
    "pack": "edu.example.network"
  }
}
```

- `views` puts the tree view `edu.example.network.nodes` in the Network container.
- `commands` and `menus` give the view a Refresh and an Open button. `view/item/context` with
  `"group": "inline"` also puts Open on each rank's row: `viewItem == node` matches the rows
  the script marks with `contextValue = 'node'`.
- `configuration` adds the setting of chapter 7.
- Every id starts with the pack id (the view container takes the hyphenated id), and `flexserv`
  holds only `pack`. The Gateway refuses an extension that breaks these rules.

## 4. The script: the tree view lists every node's interfaces

`extension.js` reads every rank's interfaces with `tools.call` of the FlexServ API, which
answers one row per rank, `{ instance_id, rank, node, status, output, error }`. The tree shows
one item per rank and, under it, each usable address of its interfaces. The Open command shows
the scene (chapter 5) with the rank selected. Replace the scaffold's script with:

```js
// edu.example.network: the Network view lists the node of every rank and, under each, its network
// interfaces; the scene tab (webview/main.js) draws every node and every network joining them in
// 3D. Everything reaches the ranks through the FlexServ API of flexserv.core.
'use strict';
const vscode = require('vscode');

const TOOL = 'edu.example.network.nodes.interfaces';
const SCENE = 'edu.example.network.scene';
// Loopback and link-local addresses join no two nodes.
const usable = address => /^\d+\.\d+\.\d+\.\d+$/.test(address) && !address.startsWith('127.') && !address.startsWith('169.254.');

function activate(context) {
	const flexserv = vscode.extensions.getExtension('flexserv.core').exports;
	const file = path => vscode.Uri.joinPath(context.extensionUri, 'webview', path);
	const changed = new vscode.EventEmitter();
	let nodes = [];   // [{ rank, hostname, interfaces, rdma_interface }], one per rank
	let failure = null;
	let scene = null; // the open scene tab: { panel }

	/** Read every rank's interfaces; the tree and the scene show them. */
	async function refresh() {
		try {
			const rows = await flexserv.tools.call(TOOL, {});
			nodes = rows.filter(row => row.status === 'succeeded').map(row => ({ ...row.output, rank: row.rank }));
			failure = null;
		} catch (error) {
			nodes = [];
			failure = error.message;
		}
		changed.fire();
		if (scene) void scene.panel.webview.postMessage({ type: 'nodes', nodes });
	}

	const tree = vscode.window.createTreeView('edu.example.network.nodes', {
		treeDataProvider: {
			onDidChangeTreeData: changed.event,
			getChildren: entry => {
				if (!entry) return failure ? [{ failure }] : nodes;
				return (entry.interfaces || []).flatMap(item => (item.ip_addresses || []).filter(usable)
					.map(address => ({ node: entry, item, address })));
			},
			getParent: entry => entry.node,
			getTreeItem: entry => {
				if (entry.failure) return new vscode.TreeItem(`The interfaces could not be read: ${entry.failure}`);
				if (entry.item) {
					const item = new vscode.TreeItem(`${entry.item.name} · ${entry.address}`);
					item.description = (entry.item.interface_type || 'unknown') + (entry.node.rdma_interface === entry.item.name ? ' · RDMA' : '');
					item.iconPath = new vscode.ThemeIcon('plug');
					return item;
				}
				const item = new vscode.TreeItem(`rank ${entry.rank}`, vscode.TreeItemCollapsibleState.Collapsed);
				item.id = `rank:${entry.rank}`;
				item.description = entry.hostname;
				item.iconPath = new vscode.ThemeIcon('server');
				item.contextValue = 'node'; // the inline Open button (package.json, view/item/context)
				return item;
			},
		},
	});

	/** Show the scene page in `panel` with `state`, and answer its messages. */
	function show(panel, state) {
		const connection = flexserv.showWebview(panel.webview, {
			script: file('main.js'), styles: [file('style.css')], surface: `tab:${SCENE}`, state,
		});
		const messages = panel.webview.onDidReceiveMessage(message => {
			// A node selected in the scene is selected in the tree too.
			if (message?.type === 'select') {
				const node = nodes.find(item => item.rank === message.rank);
				if (node) void tree.reveal(node, { select: true, focus: false });
			}
			if (message?.type === 'refresh') void refresh();
		});
		scene = { panel };
		panel.onDidDispose(() => { connection.dispose(); messages.dispose(); scene = null; });
	}

	const defaultLayer = () => vscode.workspace.getConfiguration('edu.example.network').get('defaultLayer') || null;

	/** Open the scene, or show it, with `node` (from the tree) selected. */
	function openScene(node) {
		const focus = node?.rank ?? null;
		if (scene) {
			scene.panel.reveal();
			void scene.panel.webview.postMessage({ type: 'focus', rank: focus });
			return;
		}
		const panel = vscode.window.createWebviewPanel(SCENE, 'Network', vscode.ViewColumn.One, { retainContextWhenHidden: true });
		panel.iconPath = new vscode.ThemeIcon('globe');
		show(panel, { nodes, layer: defaultLayer(), focus });
		firstRead();
	}

	// The interfaces are read when the tree or the scene is first shown, and on Refresh.
	let asked = false;
	function firstRead() { if (!asked) { asked = true; void refresh(); } }
	context.subscriptions.push(
		tree,
		tree.onDidChangeVisibility(() => { if (tree.visible) firstRead(); }),
		vscode.commands.registerCommand('edu.example.network.refresh', refresh),
		vscode.commands.registerCommand('edu.example.network.openScene', openScene),
		// The scene comes back after a new release with the state it saved (savePageState).
		vscode.window.registerWebviewPanelSerializer(SCENE, {
			async deserializeWebviewPanel(panel, saved) {
				show(panel, saved?.state ?? { nodes, layer: defaultLayer(), focus: null });
				firstRead();
			},
		}),
		vscode.workspace.onDidChangeConfiguration(event => {
			if (scene && event.affectsConfiguration('edu.example.network.defaultLayer')) {
				void scene.panel.webview.postMessage({ type: 'layer', layer: defaultLayer() });
			}
		}),
	);
	if (tree.visible) firstRead();
}

function deactivate() { }

module.exports = { activate, deactivate };
```

This is ordinary VS Code extension code: a tree data provider, commands, a webview panel
with a serializer, a configuration listener. Two things are FlexServ's:

- `flexserv.tools.call` reaches the ranks with the operator's MCP credential;
- `flexserv.showWebview` shows the page, with its content security policy, FlexServ's style
  sheet and theme.

The serializer is what brings the scene back, as it was, when a new release replaces the
extension (chapter 12).

## 5. The scene page

The page is the extension's own module, `webview/main.js`. It runs in a sandbox with no
network access of its own, and imports three modules:

- `react`;
- `@flexserv/ui`: `mount`, which draws the page as FlexServ's own tabs are drawn, and
  `savePageState`;
- `@flexserv/webview`: `connect`, for messages to and from its extension and for the bridge.

It is shown with the `state` the script passed: the nodes, the default network, and the
rank to select. It talks with its extension in plain messages:

- `nodes`, `focus` and `layer` arrive from the extension;
- `select` and `refresh` go to it.

Interfaces are grouped into networks by subnet: the /24 of each IPv4 address, leaving out
loopback and link-local addresses. Several ranks may share one host, so a node is a rank.
`webview/networks.js`:

```js
// Turning each node's interfaces into networks: interfaces on the same IPv4 /24 are one network.
// Loopback and link-local addresses are left out: they join no two nodes.

const usable = address => /^\d+\.\d+\.\d+\.\d+$/.test(address) && !address.startsWith("127.") && !address.startsWith("169.254.");

/**
 * The networks among `nodes` (`[{ hostname, rank, interfaces, rdma_interface }]`), sorted by
 * subnet: `[{ subnet, members: [{ node, name, address, type, rdma }] }]`.
 */
export function networks(nodes) {
  const bySubnet = new Map();
  for (const node of nodes) {
    for (const item of node.interfaces || []) {
      for (const address of item.ip_addresses || []) {
        if (!usable(address)) continue;
        const subnet = address.split(".").slice(0, 3).join(".") + ".0/24";
        if (!bySubnet.has(subnet)) bySubnet.set(subnet, []);
        bySubnet.get(subnet).push({
          node: `rank ${node.rank} (${node.hostname})`, rank: node.rank, name: item.name, address,
          type: item.interface_type || "unknown", rdma: node.rdma_interface === item.name,
        });
      }
    }
  }
  return [...bySubnet].sort(([left], [right]) => left.localeCompare(right)).map(([subnet, members]) => ({ subnet, members }));
}
```

The scene needs no 3D library: a point is turned, tilted and divided by its distance.
`webview/projection.js`:

```js
// A small 3D projection, enough to draw the network layers without a 3D library.
// A point is [x, y, z]; y points up. The view turns by `yaw` around y, then tilts by `pitch`
// around x, then a perspective divide makes far things smaller.

/** Turn and tilt the point, then project it onto the screen: `{ x, y, depth }`. */
export function project([x, y, z], { yaw, pitch, scale, distance, width, height }) {
  const cosYaw = Math.cos(yaw), sinYaw = Math.sin(yaw);
  const x1 = x * cosYaw - z * sinYaw;
  const z1 = x * sinYaw + z * cosYaw;
  const cosPitch = Math.cos(pitch), sinPitch = Math.sin(pitch);
  const y2 = y * cosPitch - z1 * sinPitch;
  const z2 = y * sinPitch + z1 * cosPitch;
  const perspective = distance / (distance + z2);
  return { x: width / 2 + x1 * scale * perspective, y: height / 2 - y2 * scale * perspective, depth: z2 };
}

/** Where node `index` of `count` stands: four columns, centred on the origin. */
export function nodePosition(index, count, spacing = 2) {
  const columns = 4, rows = Math.ceil(count / columns);
  const column = index % columns, row = Math.floor(index / columns);
  return [(column - (Math.min(count, columns) - 1) / 2) * spacing, 0, (row - (rows - 1) / 2) * spacing];
}
```

## 6. Layers, dragging, selection and style

`webview/main.js` puts it together. Each network is a layer above the last, drawn as a web
between the ranks on it. The network chosen in the page's list is drawn strongly, the others
faintly. Dragging the background turns the scene. Clicking a node or a link shows its
addresses, fabric and RDMA, and selecting a node selects its rank in the tree. The view angle
and the chosen network are kept with `savePageState`: the serializer gets them back.

For the first release, leave out the lines marked `Release 2` and the `speeds` the scene is
given.

```js
// The Network scene: every node FCS manages and every network that joins them, in 3D. Nodes stand
// in four columns; each network is a layer above the last, drawn as a web between the nodes that
// have an interface on it. The chosen layer is drawn strongly, the others faintly. Drag to turn
// the scene; select a node or a link to see its addresses. The extension sends the nodes; the
// page tells it which node is selected.
import React from "react";
import { mount, savePageState } from "@flexserv/ui";
import { connect } from "@flexserv/webview";
import { nodePosition, project } from "./projection.js";
import { networks } from "./networks.js";

const h = React.createElement;
const extension = connect();
const LAYER_GAP = 1.6;

function Scene({ nodes, layers, chosen, selected, onSelect, view, onTurn, speeds }) {
  const drag = React.useRef(null);
  const size = { width: 640, height: 420 };
  const camera = { ...view, scale: 70, distance: 12, ...size };
  // A node is a rank: several ranks may share one host.
  const ranks = nodes.map(node => node.rank);
  const at = (rank, layer) => {
    const [x, , z] = nodePosition(ranks.indexOf(rank), ranks.length);
    return project([x, (layer - (layers.length - 1) / 2) * LAYER_GAP, z], camera);
  };
  const shapes = [];
  layers.forEach((layer, index) => {
    const dim = layer.subnet === chosen ? "" : " net-dim";
    // One mark per rank on this network, holding every interface it has there.
    const byRank = new Map();
    for (const member of layer.members) byRank.set(member.rank, [...(byRank.get(member.rank) || []), member]);
    const stations = [...byRank.values()];
    for (let a = 0; a < stations.length; a += 1) {
      for (let b = a + 1; b < stations.length; b += 1) {
        const from = at(stations[a][0].rank, index), to = at(stations[b][0].rank, index);
        const key = `${layer.subnet}:${stations[a][0].rank}-${stations[b][0].rank}`;
        // Release 2: the tested network's links show their speed, the slower end's.
        const speed = speeds?.subnet === layer.subnet ? Math.min(speeds.of(stations[a]), speeds.of(stations[b])) : null;
        if (speed != null) {
          shapes.push({ depth: (from.depth + to.depth) / 2, element: h("text", {
            key: `${key}:speed`, x: (from.x + to.x) / 2 + 4, y: (from.y + to.y) / 2, className: "net-speed",
          }, Number.isFinite(speed) ? `${speed} Mb/s` : "unknown") });
        }
        shapes.push({ depth: (from.depth + to.depth) / 2, element: h("line", {
          key, x1: from.x, y1: from.y, x2: to.x, y2: to.y, className: `net-link${dim}${selected?.key === key ? " net-selected" : ""}`,
          onClick: () => onSelect({ key, layer, members: [...stations[a], ...stations[b]] }),
        }) });
      }
    }
    for (const members of stations) {
      const point = at(members[0].rank, index);
      const key = `${layer.subnet}:${members[0].rank}`;
      shapes.push({ depth: point.depth, element: h("circle", {
        key, cx: point.x, cy: point.y, r: 7,
        className: `net-node${dim}${members.some(member => member.rdma) ? " net-rdma" : ""}${selected?.key === key ? " net-selected" : ""}`,
        role: "button", "aria-label": `${members[0].node} on ${layer.subnet}`,
        onClick: () => onSelect({ key, layer, members, rank: members[0].rank }),
      }) });
    }
  });
  // Links first, then nodes, so a node is never hidden under a link; within each, far things
  // first, so near things are drawn over them.
  const order = shape => ({ line: 0, text: 1, circle: 2 })[shape.element.type];
  shapes.sort((left, right) => order(left) - order(right) || right.depth - left.depth);
  return h("svg", {
    className: "net-scene", viewBox: `0 0 ${size.width} ${size.height}`, role: "img", "aria-label": "Network layers",
    // Dragging the background turns the scene; a click on a node or a link selects it.
    onPointerDown: event => {
      if (event.target !== event.currentTarget) return;
      drag.current = { x: event.clientX, y: event.clientY, view };
      event.currentTarget.setPointerCapture(event.pointerId);
    },
    onPointerMove: event => {
      if (!drag.current) return;
      const { x, y, view: start } = drag.current;
      onTurn({ yaw: start.yaw + (event.clientX - x) / 150, pitch: Math.max(-1.4, Math.min(1.4, start.pitch + (event.clientY - y) / 150)) });
    },
    onPointerUp: () => { drag.current = null; },
  }, shapes.map(shape => shape.element));
}

function Details({ selected }) {
  if (!selected) return h("p", { className: "net-hint" }, "Select a node or a link to see its addresses, fabric and RDMA.");
  const row = member => h("li", { key: `${member.rank}:${member.address}` },
    `${member.node} · ${member.name} · ${member.address} · ${member.type} · RDMA ${member.rdma ? "yes" : "no"}`);
  return h("div", { className: "net-details", "aria-label": "Selection" },
    h("strong", null, selected.layer.subnet),
    h("ul", null, selected.members.map(row)));
}

function Network({ initial }) {
  const [nodes, setNodes] = React.useState(initial?.nodes || []);
  // What the page changes itself is saved, so that the scene comes back as it was after a new release.
  const [view, setView] = React.useState(initial?.view || { yaw: 0.6, pitch: 0.45 });
  const [chosen, setChosen] = React.useState(initial?.chosen ?? initial?.layer ?? null);
  const [selected, setSelected] = React.useState(null);
  const [focus, setFocus] = React.useState(initial?.focus ?? null);
  const [speeds, setSpeeds] = React.useState(null); // Release 2
  const [failure, setFailure] = React.useState(null); // Release 2
  React.useEffect(() => { savePageState({ view, chosen }); }, [view, chosen]);
  React.useEffect(() => extension.onMessage(message => {
    if (message?.type === "nodes") setNodes(message.nodes);
    if (message?.type === "focus") setFocus(message.rank);
    if (message?.type === "layer" && message.layer) setChosen(message.layer);
  }), []);
  const layers = networks(nodes);
  const layer = layers.find(item => item.subnet === chosen) || layers[0];
  // A node chosen in the tree is selected on the chosen network.
  React.useEffect(() => {
    if (focus == null || !layer) return;
    const members = layer.members.filter(member => member.rank === focus);
    if (members.length) setSelected({ key: `${layer.subnet}:${focus}`, layer, members, rank: focus });
  }, [focus, layer?.subnet, nodes]);
  // Release 2: read every interface's negotiated speed on every rank, through the bridge, and
  // keep the chosen network's.
  const test = async () => {
    let rows;
    try {
      rows = await extension.call("tools.call", { name: "edu.example.network.nodes.link_speed", args: {} });
      setFailure(null);
    } catch (error) {
      // The Gateway's answer, such as a tool this caller may not use, is shown in place of the table.
      setFailure(error.message);
      return;
    }
    const byAddress = new Map();
    for (const row of rows.filter(item => item.status === "succeeded")) {
      for (const item of row.output.interfaces || []) {
        for (const address of item.ip_addresses || []) byAddress.set(`${row.rank}:${address}`, item.link_speed_mbps ?? NaN);
      }
    }
    setSpeeds({ subnet: layer.subnet, of: members => Math.max(...members.map(member => byAddress.get(`${member.rank}:${member.address}`) ?? NaN)) });
  };
  const select = item => {
    setSelected(item);
    if (item.rank != null) extension.post({ type: "select", rank: item.rank });
  };
  if (!nodes.length) {
    return h("section", { className: "net-view", "aria-label": "Network" },
      h("p", { className: "net-hint" }, "No node has reported its interfaces yet."),
      h("button", { type: "button", className: "btn", onClick: () => extension.post({ type: "refresh" }) }, "Read again"));
  }
  return h("section", { className: "net-view", "aria-label": "Network" },
    h("p", { className: "net-hint" }, `${nodes.length} nodes · ${layers.length} networks · drag to turn`),
    h("div", { className: "net-bar" },
      h("label", null, "Network ",
        h("select", { value: layer?.subnet || "", onChange: event => setChosen(event.target.value) },
          layers.map(item => h("option", { key: item.subnet, value: item.subnet }, item.subnet)))),
      h("button", { type: "button", className: "btn btn-sm", onClick: () => extension.post({ type: "refresh" }) }, "Read again"),
      // Release 2: the test button.
      layer && h("button", { type: "button", className: "btn btn-sm", onClick: test }, `Test link speed of ${layer.subnet}`)),
    h(Scene, { nodes, layers, chosen: layer?.subnet, selected, onSelect: select, view, onTurn: setView, speeds }),
    // Release 2: a failed test, and each interface's speed on the tested network.
    failure && h("p", { role: "alert" }, failure),
    // A refresh can take the tested network away; its list then goes with it.
    speeds && layers.some(item => item.subnet === speeds.subnet) && h("ul", { className: "net-list", "aria-label": "Link speeds" },
      layers.find(item => item.subnet === speeds.subnet).members.map(member => h("li", { key: `${member.rank}:${member.address}` },
        `${member.node} · ${member.address} · ${Number.isFinite(speeds.of([member])) ? `${speeds.of([member])} Mb/s` : "unknown"}`))),
    h(Details, { selected }));
}

mount(({ state }) => h(Network, { initial: state }));
```

The style sheet is the extension's own, passed to `showWebview` as `styles`, and follows the
workbench theme through FlexServ's colour variables. `webview/style.css`:

```css
/* The Network scene follows the workbench theme through FlexServ's colour variables. */
.net-view { display: flex; flex-direction: column; gap: 8px; padding: 16px; }
.net-bar { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.net-scene { width: 100%; height: auto; max-height: 70vh; cursor: grab; touch-action: none; user-select: none; }
.net-layer { fill: none; stroke: var(--border); stroke-dasharray: 3 3; }
.net-link { stroke: var(--accent); stroke-width: 1.5; opacity: 0.7; cursor: pointer; }
.net-dim { opacity: 0.2; }
.net-node { fill: var(--bg-elevated); stroke: var(--text); stroke-width: 1.5; cursor: pointer; }
.net-rdma { fill: var(--accent); }
.net-selected { stroke: var(--danger); stroke-width: 3; opacity: 1; }
.net-hint { margin: 0; color: var(--text-muted); font-size: 12px; }
.net-details ul, .net-list { margin: 4px 0 0; padding-left: 18px; font-size: 12px; }
.net-speed { fill: var(--text-muted); font-size: 11px; pointer-events: none; }
```

A page imports only `react`, `@flexserv/ui`, `@flexserv/webview` and its own files, is shown
only through `showWebview`, and ships as readable source ([security rules](EXTENSION_SECURITY.md)).
The fixed checks run on every push.

## 7. A setting for the default network

`edu.example.network.defaultLayer` in `package.json` (chapter 3) is an ordinary VS Code
setting: it appears in the settings editor (**Preferences: Open User Settings**, then search for
`edu.example.network`). The script passes it to the scene when the scene opens, and sends it
again when it changes (`onDidChangeConfiguration`). Set it to one of your networks, such as
`192.168.1.0/24`, and open the scene: that network is the chosen one.

## 8. Package, sign, scan and release

A release is a signed `.vsix` with the scan record inside. `--pack packs/network` keeps each
step to your pack; without it the scripts work on this repository's own release. The scan has two parts: fixed checks,
which `scripts/scan_extension.py` runs on its own, and a review of every file against
[the security rules](EXTENSION_SECURITY.md) by a model. You run the review in your own Claude
Code session, with no API key: the `fcs-extension-review` skill of this repository
(`.agents/skills/fcs-extension-review/SKILL.md`, which Claude Code finds through
`.claude/skills`) does it. Ask Claude Code to review the extension of `packs/network`, or follow
the skill by hand:

```bash
# 1. The fixed checks, then the review as a prompt: scan-reports/edu.example.network.prompt.md
python3 scripts/scan_extension.py --pack packs/network --output scan-reports --prompt
# 2. A reviewer that has not seen the extension being written answers the prompt with the JSON
#    it asks for; save the answer, unchanged, as scan-reports/edu.example.network.review.json.
# 3. The answer becomes the report, scan-reports/edu.example.network.json, with its verdict.
python3 scripts/scan_extension.py --pack packs/network --output scan-reports --reviews scan-reports
```

The prompt holds the instructions, the rules, every file between markers no file can predict,
and the form of the answer; any reviewer can answer it. The answer names its reviewer and lists
every file it read; one that skipped a file, or does not have the asked form, fails. The
verdict is `pass` with no fixed finding and no `block` finding. Notes do not fail a scan, but
read them: when this tutorial's pack was reviewed, a note found that the link speed list broke
the page when a refresh took the tested network away (chapter 11 has the fix).

Then package and sign with your publisher key (an Ed25519 PKCS#8 PEM):

```bash
python3 scripts/release_packs.py --pack packs/network --output dist \
    --signing-key <publisher key.pem> --scan-reports scan-reports
```

`release_packs.py` signs a pack with an extension only if its report passed for exactly those
files under today's rules. It writes the report into the extension as `scan.json` and lists it
in the signed inventory. It then writes `dist/network-pack.vsix`, the report beside it
(`dist/network-pack-scan.json`), a `.sha256` beside each archive, and
`dist/release-assets.sha256` with the checksums of every asset. Publish the files of `dist/` as
the assets of a release of your repository, for example with
`gh release create <tag> dist/*`.

This repository releases the finished pack itself: its release workflow, on a `pack-v*` tag,
publishes it as `edu.example.network.vsix`, signed by the `FlexServ tutorial` publisher
(`docs/developer/RELEASES.md`).

## 9. Download and verify

```bash
mkdir download && cd download
gh release download <tag> --repo <your repository> --pattern 'network-pack*' --pattern 'release-assets.sha256'
shasum -a 256 -c release-assets.sha256 --ignore-missing
```

`shasum` prints `OK` for each file it finds and checked. The signature inside the `.vsix` is
checked again where it counts: by the Gateway and by every rank, against the key the site
trusts, when you install it.

## 10. Install it through the Gateway

As an administrator, open **Packs** in the workbench and drop `network-pack.vsix` onto
**Activated Packs**, or choose it with **Install Packs…** in the view's title (the file picker
opens in Chromium-based browsers; elsewhere, drop the file), or
`POST /admin/packs?filename=network-pack.vsix` with the admin credential. The Gateway checks it
against the site and the packs in use, every rank fetches it and loads it, and its row reads
**Active** with "3 of 3 ranks". The Gateway publishes the extension only if
the scan record passed under rules the site accepts, and the workbench adds it in place.

## 11. Second release: link speed

Add `nodes/link_speed/tool.yaml`, which reads the speed each interface negotiated (it does
not run a transfer between nodes):

```yaml
apiVersion: fcs.flexserv.tacc/v1
kind: Tool
metadata: { version: 1.0.0, description: "The negotiated link speed of each network interface of this rank's node, in Mb/s (null when the system does not say)." }
spec:
  input: { type: object, additionalProperties: false }
  output:
    type: object
    required: [interfaces]
    properties:
      interfaces:
        type: array
        items: { type: object }
runtime:
  visible: true
  idempotency: idempotent
  requires: { host: read }
steps:
  # FCS reads the speed the interface negotiated; it runs no transfer between nodes.
  - { id: info, kind: call, tool: io.flexserv.base.host.info@1, input: {} }
result:
  interfaces: "${{steps.info.network.data}}"
```

Put back the lines marked `Release 2` in `webview/main.js`. They add a **Test link speed**
button for the chosen network, the speed on each link of that layer, and a list of each
interface's speed. The page calls the new tool itself, through the bridge:
`connect().call("tools.call", { name, args })` answers the same rows as the script's
`tools.call`.

Raise the version in `pack.yaml` and `package.json`:

```bash
python3 scripts/package_pack.py packs/network --refresh --version 1.1.0
```

and, in `extensions/edu.example.network/package.json`, set `"version": "1.1.0"` and say what the
page now does, so the description matches what the extension does (rule H1):

```json
  "description": "Every node of the cluster and every network that joins them: a tree view, a 3D scene and a link speed test.",
```

## 12. Install the new release: the hot upgrade

Release and install as in chapters 8 to 10. Calls running on 1.0 finish on it; new calls use
1.1. The workbench replaces the extension in place, without a page reload:

- the Network view draws again;
- the scene tab stays open and comes back on the new release, with its view angle and chosen
  network (the serializer and `savePageState`), now with the **Test link speed** button.

A new tool is callable as soon as the release is shown active: the Gateway reads each rank's
tool catalog again the moment the rank has loaded the new release.
**Reload**, on the pack's row in **Packs** (it shows when you point at the row), loads it anew on every rank in the same way.

Interface details come from Linux system files. On a Mac (the local stack) the fabric type is
what macOS reports and the link speed is "unknown".
