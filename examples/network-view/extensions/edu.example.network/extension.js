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
