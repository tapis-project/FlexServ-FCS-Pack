# Tutorial: a network view of the cluster

You build one pack, `edu.example.network`, from nothing to a second release. It has tools
that run on every FCS rank and a workbench screen that draws every node and every network
joining them as a 3D scene. Along the way you use every step a pack goes through: scaffold,
tools, screens, the edit-and-see loop, packaging, signing, the security scan, release,
download, install through the Gateway, and a hot upgrade.

This pack is not shipped: you build it. It was built once, exactly as written here, on a
three-rank local stack (`FlexServ/run-local-with-fcs.sh` in hot pack mode), and checked by
`FlexServ/newui/scripts/workbench-tutorial.mjs`.

What you need:

- A clone of this repository; run the commands from its root.
- A cluster with pack installation on. For the local stack:
  `XDG_STATE_HOME=<dir> FLEXSERV_LOCAL_PACK_DIR=<watched dir> ./run-local-with-fcs.sh` in
  FlexServ. Its site trusts the publisher `developer` (the local demo key,
  `<XDG_STATE_HOME>/flexserv/local-demo/publisher.ed25519`) for `edu.example.*` with the
  ceiling `host: read`, does not require a scan for screens, and grants the local user
  `edu.example.*`.
- On a real cluster, ask the site to do the same for your key: a `trusted_publishers` entry
  with `namespaces` and `ceiling` in its `packs.yaml` (FCS `docs/user_guide/PACKS.md`).

Words used below: a **view** is a slot in the VS Code frame, declared in the extension's
`package.json`; a **webview** is the frame VS Code puts in it, which FlexServ owns; a
**screen** is the React component your pack supplies, drawn into that webview. The manifest,
commands, menus and settings are ordinary VS Code extension work; the screen replaces the
webview HTML an ordinary extension writes.

## 1. Create the pack; try it on the cluster

```bash
python3 scripts/new_pack.py edu.example.network --title Network --publisher developer
python3 scripts/dev_pack.py packs/network --key <publisher key> --into <watched dir> --watch
```

The scaffold writes `packs/network/` (the pack: one toolset `main` with a tool `hello`) and
`extensions/edu.example.network/` (the extension: a **Network** container in the activity
bar, one view, one screen). `dev_pack.py --watch` packages a new release of your working
tree every time a file changes and drops it into the Gateway's watched directory; the
Gateway checks it with FCS's own checks, every rank loads it, and the workbench redraws.
Each push is a newer version (`1.0.<seconds>`), so it is always taken as an upgrade.

Open the workbench, choose **Network** in the activity bar, and press **Say hello**: one line
per rank. If nothing appears, open **Packs** (administrators): the pack's bar says why.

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

A toolset's `requires` is the most any of its tools may require; the site's ceiling for
your publisher must cover it. Every file of a pack is listed in its `pack.yaml`; the
development command refreshes that list in its copy, and for your own tree:

```bash
python3 scripts/package_pack.py packs/network --refresh
```

Call `edu.example.network.nodes.interfaces` from the **Tool Playground** on one rank and
read its result.

## 3. The view lists every node's networks

The screen calls the tool on every rank through its handle: `useWorkbench().callTool(name,
args)` answers one row per rank, `{ rank, node, status, output, error }`. A screen may
call its own pack's tools, and other tools only if its manifest lists them under
`flexserv.tools`.

Interfaces are grouped into networks by subnet: the /24 of each IPv4 address, leaving out
loopback and link-local addresses. Several ranks may share one host, so a node is a rank.
Add `extensions/edu.example.network/screens/networks.js`:

```js
// Turning each node's interfaces into networks: interfaces on the same IPv4 /24 are one network.
// Loopback and link-local addresses are left out: they join no two nodes.

const usable = address => /^\d+\.\d+\.\d+\.\d+$/.test(address) && !address.startsWith("127.") && !address.startsWith("169.254.");

/**
 * The networks among `nodes` (`[{ hostname, rank, interfaces, rdma_interface }]`), sorted by
 * subnet: `[{ subnet, members: [{ node, name, address, type, rdma, speed }] }]`.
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
          type: item.interface_type || "unknown", rdma: node.rdma_interface === item.name, speed: item.link_speed_mbps ?? null,
        });
      }
    }
  }
  return [...bySubnet].sort(([left], [right]) => left.localeCompare(right)).map(([subnet, members]) => ({ subnet, members }));
}
```

## 4. Nodes in four columns; one network as a web

The scene needs no 3D library: a point is turned, tilted and divided by its distance. Add
`screens/projection.js`:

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

## 5 to 7. Layers, dragging, selection and style

`screens/index.js` puts it together. The side view (`Summary`) lists the networks and opens
the scene in an editor tab (`workbench.openTab` with a tab kind of your pack); the tab
(`Network`) draws each network as a layer above the last, a web between the ranks on it.
Dragging the background turns the scene; clicking a node or a link shows its addresses,
fabric and RDMA. Links are drawn first and nodes over them, far things before near ones.
For the first release, leave out the lines marked `Release 2`.

```js
// The Network view: every node FCS manages and every network that joins them, as a 3D scene.
// Nodes stand in four columns; each network is a layer above the last, drawn as a web between
// the nodes that have an interface on it. Drag to turn the scene; select a node or a link.
import React from "react";
import { defineScreens, useWorkbench } from "@flexserv/workbench";
import { nodePosition, project } from "./projection.js";
import { networks } from "./networks.js";

const h = React.createElement;
const LAYER_GAP = 1.6;

function Scene({ nodes, layers, selected, onSelect, speeds }) {
  const [view, setView] = React.useState({ yaw: 0.6, pitch: 0.45 });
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
    // One mark per rank on this network, holding every interface it has there.
    const byRank = new Map();
    for (const member of layer.members) byRank.set(member.rank, [...(byRank.get(member.rank) || []), member]);
    const stations = [...byRank.values()];
    for (let a = 0; a < stations.length; a += 1) {
      for (let b = a + 1; b < stations.length; b += 1) {
        const from = at(stations[a][0].rank, index), to = at(stations[b][0].rank, index);
        const key = `${layer.subnet}:${stations[a][0].rank}-${stations[b][0].rank}`;
        // Release 2: the tested network's links show their speed.
        const speed = speeds?.subnet === layer.subnet
          ? Math.min(speeds.of(stations[a]), speeds.of(stations[b])) : null;
        if (speed != null) {
          shapes.push({ depth: (from.depth + to.depth) / 2, element: h("text", {
            key: `${key}:speed`, x: (from.x + to.x) / 2 + 4, y: (from.y + to.y) / 2, className: "net-speed",
          }, Number.isFinite(speed) ? `${speed} Mb/s` : "unknown") });
        }
        shapes.push({ depth: (from.depth + to.depth) / 2, element: h("line", {
          key, x1: from.x, y1: from.y, x2: to.x, y2: to.y, className: selected?.key === key ? "net-link net-selected" : "net-link",
          "data-layer": index, onClick: () => onSelect({ key, kind: "link", layer, members: [...stations[a], ...stations[b]] }),
        }) });
      }
    }
    for (const members of stations) {
      const point = at(members[0].rank, index);
      const key = `${layer.subnet}:${members[0].rank}`;
      shapes.push({ depth: point.depth, element: h("circle", {
        key, cx: point.x, cy: point.y, r: 7,
        className: `net-node${members.some(member => member.rdma) ? " net-rdma" : ""}${selected?.key === key ? " net-selected" : ""}`,
        "data-layer": index, role: "button", "aria-label": `${members[0].node} on ${layer.subnet}`,
        onClick: () => onSelect({ key, kind: "node", layer, members }),
      }) });
    }
  });
  // Links first, then nodes, so a node is never hidden under a link; within each, far things
  // first, so near things are drawn over them.
  shapes.sort((left, right) => (left.element.type === "circle") - (right.element.type === "circle") || right.depth - left.depth);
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
      setView({ yaw: start.yaw + (event.clientX - x) / 150, pitch: Math.max(-1.4, Math.min(1.4, start.pitch + (event.clientY - y) / 150)) });
    },
    onPointerUp: () => { drag.current = null; },
  }, shapes.map(shape => shape.element));
}

function Details({ selected }) {
  if (!selected) return h("p", { className: "net-hint" }, "Select a node or a link to see its addresses, fabric and RDMA.");
  const row = member => h("li", { key: member.address }, `${member.node} · ${member.name} · ${member.address} · ${member.type} · RDMA ${member.rdma ? "yes" : "no"}`);
  return h("div", { className: "net-details", "aria-label": "Selection" },
    h("strong", null, selected.layer.subnet),
    h("ul", null, selected.members.map(row)));
}

// Reads every rank's interfaces once; both screens use it.
function useNodes() {
  const workbench = useWorkbench();
  const [state, setState] = React.useState({ nodes: null, error: null });
  React.useEffect(() => {
    workbench.callTool("edu.example.network.nodes.interfaces", {})
      .then(rows => setState({ nodes: rows.filter(row => row.status === "succeeded").map(row => ({ ...row.output, rank: row.rank })), error: null }))
      .catch(reason => setState({ nodes: null, error: String(reason.message || reason) }));
  }, []);
  return state;
}

// The side view: what was found, and the way into the scene.
function Summary() {
  const workbench = useWorkbench();
  const { nodes, error } = useNodes();
  if (error) return h("p", { role: "alert" }, error);
  if (!nodes) return h("p", null, "Reading the nodes' interfaces…");
  const layers = networks(nodes);
  return h("section", { className: "net-view", "aria-label": "Network summary" },
    h("p", { className: "net-hint" }, `${nodes.length} nodes · ${layers.length} networks`),
    h("ul", { className: "net-list" }, layers.map(layer => h("li", { key: layer.subnet },
      `${layer.subnet}: ${new Set(layer.members.map(member => member.rank)).size} nodes`))),
    h("button", { type: "button", className: "btn", onClick: () => workbench.openTab({
      id: "edu.example.network.scene", label: "Network", kind: "edu.example.network.scene", icon: "globe",
    }) }, "Open the network scene"));
}

// The editor tab: the scene, the selection, and the link speed test of one network.
function Network() {
  const workbench = useWorkbench();
  const { nodes, error } = useNodes();
  const [selected, setSelected] = React.useState(null);
  const [speeds, setSpeeds] = React.useState(null); // Release 2
  if (error) return h("p", { role: "alert" }, error);
  if (!nodes) return h("p", null, "Reading the nodes' interfaces…");
  const layers = networks(nodes);
  const layer = selected?.layer || layers[0];
  // Release 2: read every interface's negotiated speed and keep the tested network's.
  const test = async () => {
    const rows = await workbench.callTool("edu.example.network.nodes.link_speed", {});
    // The speed of a rank's interface with an address on the tested network.
    const byAddress = new Map();
    for (const row of rows.filter(row => row.status === "succeeded")) {
      for (const item of row.output.interfaces || []) {
        for (const address of item.ip_addresses || []) byAddress.set(`${row.rank}:${address}`, item.link_speed_mbps ?? NaN);
      }
    }
    setSpeeds({ subnet: layer.subnet, of: members => Math.max(...members.map(member => byAddress.get(`${member.rank}:${member.address}`) ?? NaN)) });
  };
  return h("section", { className: "net-view", "aria-label": "Network" },
    h("p", { className: "net-hint" }, `${nodes.length} nodes · ${layers.length} networks · drag to turn`),
    // Release 2: the test button.
    layer && h("button", { type: "button", className: "btn", onClick: test }, `Test link speed of ${layer.subnet}`),
    h(Scene, { nodes, layers, selected, onSelect: setSelected, speeds }),
    // Release 2: each interface's speed on the tested network.
    speeds && h("ul", { className: "net-list", "aria-label": "Link speeds" },
      layers.find(item => item.subnet === speeds.subnet).members.map(member => h("li", { key: `${member.rank}:${member.address}` },
        `${member.node} · ${member.address} · ${Number.isFinite(speeds.of([member])) ? `${speeds.of([member])} Mb/s` : "unknown"}`))),
    h(Details, { selected }));
}

export default defineScreens({
  contract: 1,
  screens: { "edu.example.network.main": Summary },
  tabs: { "edu.example.network.scene": Network },
});
```

The style sheet loads into your pack's surfaces only and follows the workbench theme
through its colour variables. `screens/style.css`:

```css
/* The Network view follows the workbench theme through its colour variables. */
.net-view { display: flex; flex-direction: column; gap: 8px; padding: 8px; }
.net-scene { width: 100%; height: auto; cursor: grab; touch-action: none; user-select: none; }
.net-link { stroke: var(--accent); stroke-width: 1.5; opacity: 0.7; cursor: pointer; }
.net-node { fill: var(--surface, #fff); stroke: var(--text, #222); stroke-width: 1.5; cursor: pointer; }
.net-rdma { fill: var(--accent); }
.net-selected { stroke: var(--danger, #c0392b); stroke-width: 3; opacity: 1; }
.net-hint { margin: 0; color: var(--text-muted); font-size: 12px; }
.net-details ul { margin: 4px 0 0; padding-left: 18px; font-size: 12px; }
.net-scene { max-height: 70vh; }
.net-list { margin: 0; padding-left: 18px; font-size: 12px; }
.net-speed { fill: var(--text-muted); font-size: 11px; pointer-events: none; }
```

The screen names its tab kind under `tabs` in `defineScreens`, every name starting with the
pack id. Pack screens import only `react`, `@flexserv/workbench` and their own files, and
ship as readable source (`docs/developer/EXTENSION_SECURITY.md`); the fixed checks run on
every push.

## 8. Package, sign, scan and release

A release is a signed `.vsix` with the scan record inside. Scan with a model review
(`ANTHROPIC_API_KEY`, or `ant auth login`), then package and sign with your publisher key
(an Ed25519 PKCS#8 PEM):

```bash
python3 scripts/scan_extension.py --source packs --output scan-reports
python3 scripts/release_packs.py --source packs --output dist \
    --signing-key <publisher key.pem> --scan-reports scan-reports
```

`release_packs.py` signs a pack with screens only if its report passed for exactly those
files under today's rules; it writes the report into the extension as `scan.json`, lists it
in the signed inventory, and writes `dist/network-pack.vsix`, the report beside it, and `dist/release-assets.sha256`, the
checksums of every asset. In this repository the release workflow does
these steps on a `pack-v*` tag (`docs/developer/RELEASES.md`). Publish the files of `dist/`
as release assets.

## 9. Download and verify

```bash
gh release download <tag> --pattern 'network-pack*' --pattern 'release-assets.sha256'
shasum -a 256 -c release-assets.sha256 --ignore-missing
```

## 10. Install it through the Gateway

As an administrator, open **Packs** in the workbench and drop `network-pack.vsix` into the
pool (or `POST /admin/packs?filename=network-pack.vsix` with the admin credential). The
Gateway checks it against the site and the packs in use, every rank fetches it and loads it,
and its bar turns **Active** with "3 of 3 ranks". The Gateway publishes the screens only if
the scan record passed under rules the site accepts.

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

Put back the lines marked `Release 2` in `screens/index.js`: a **Test link speed** button
for the selected network, and the speed on each link of that layer. Raise the version in
`pack.yaml` and `package.json`:

```bash
python3 scripts/package_pack.py packs/network --refresh --version 1.1.0
```

and set `"version": "1.1.0"` in `extensions/edu.example.network/package.json`.

## 12. Install the new release: the hot upgrade

Release and install as in chapters 8 to 10. Calls running on 1.0 finish on it; new calls use
1.1. Because the manifest changed (its version), the workbench reloads the page, keeping open
tabs and credentials; a release that changes only screens is swapped in place. **Reload** on
the pack's bar loads it anew on every rank and redraws its screens without a page reload.

Interface details come from Linux system files. On a Mac (the local stack) the fabric type is
what macOS reports and the link speed is "unknown".
