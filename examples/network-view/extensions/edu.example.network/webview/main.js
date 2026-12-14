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
