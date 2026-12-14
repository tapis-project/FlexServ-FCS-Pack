// FlexServ Models: the model catalog in its own side bar view, and Downloaded Models, a model's
// detail and its Variants as editor tabs. Each is a webview showing this extension's page
// (webview/main.js) through FlexServ's `showWebview`, which gives the page FlexServ's components,
// look and data. The page asks for tabs and actions with plain messages; this file answers them.
'use strict';
const vscode = require('vscode');

const CATALOG = 'io.flexserv.model.catalog';
const DOWNLOADED = 'io.flexserv.model.downloaded';
const TAB = 'io.flexserv.model.tab';

function activate(context) {
	const flexserv = vscode.extensions.getExtension('flexserv.core').exports;
	const script = vscode.Uri.joinPath(context.extensionUri, 'webview', 'main.js');
	const catalogs = new Set();
	const tabs = new Map();

	/** Show the page in `webview`, drawing `surface` with `state`, and answer its messages. */
	function show(webview, surface, state) {
		const connection = flexserv.showWebview(webview, { script, surface, state });
		const messages = webview.onDidReceiveMessage(message => answer(message));
		return vscode.Disposable.from(connection, messages);
	}

	function answer(message) {
		if (message?.type === 'open' && message.tab && typeof message.tab.id === 'string') {
			void openTab(message.tab);
		} else if (message?.type === 'deploy') {
			void vscode.commands.executeCommand('flexserv.deploy', message.model);
		} else if (message?.type === 'recipe') {
			void vscode.commands.executeCommand('flexserv.openRecipe', message.engine, message.model);
		}
	}

	/** Keep `panel` as the tab `id`: its page, its place in `tabs`, and what a revival needs. */
	function adopt(panel, id, state) {
		const entry = { panel, state, connection: show(panel.webview, `tab:${id}`, state) };
		tabs.set(id, entry);
		panel.onDidDispose(() => {
			entry.connection.dispose();
			if (tabs.get(id) === entry) tabs.delete(id);
		});
	}

	/** Open tab `id`, or show it; an open tab asked for with other state is drawn anew. */
	async function openTab({ id, label, icon, state }, { background = false } = {}) {
		const shown = { ...(state || {}), label };
		const entry = tabs.get(id);
		if (entry) {
			if (JSON.stringify(entry.state) !== JSON.stringify(shown)) {
				entry.connection.dispose();
				entry.state = shown;
				entry.connection = show(entry.panel.webview, `tab:${id}`, shown);
			}
			entry.panel.title = label;
			if (!background) entry.panel.reveal(undefined, false);
			return;
		}
		const panel = vscode.window.createWebviewPanel(TAB, label, { viewColumn: vscode.ViewColumn.One, preserveFocus: background },
			{ enableScripts: true, retainContextWhenHidden: true });
		panel.iconPath = new vscode.ThemeIcon(icon === 'package' ? 'package' : 'layers');
		adopt(panel, id, shown);
		// Downloaded Models is a fixed tab, pinned as FlexServ's own: the new panel is the active editor here.
		if (id === DOWNLOADED) await vscode.commands.executeCommand('workbench.action.pinEditor');
	}

	context.subscriptions.push(
		vscode.window.registerWebviewViewProvider(CATALOG, {
			resolveWebviewView(view) {
				catalogs.add(view.webview);
				const connection = show(view.webview, `view:${CATALOG}`, null);
				view.onDidDispose(() => { catalogs.delete(view.webview); connection.dispose(); });
			},
		}, { webviewOptions: { retainContextWhenHidden: true } }),
		// Tabs open when the extension host restarted (this pack replaced) come back as they were.
		vscode.window.registerWebviewPanelSerializer(TAB, {
			async deserializeWebviewPanel(panel, saved) {
				const surface = typeof saved?.surface === 'string' ? saved.surface : '';
				if (!surface.startsWith('tab:') || tabs.has(surface.slice(4))) { panel.dispose(); return; }
				adopt(panel, surface.slice(4), saved.state ?? null);
			},
		}),
		vscode.commands.registerCommand('io.flexserv.model.refresh', () => {
			for (const webview of catalogs) void webview.postMessage({ type: 'refresh' });
		}),
		vscode.commands.registerCommand('io.flexserv.model.showDownloaded', () => openTab({ id: DOWNLOADED, label: 'Downloaded Models', icon: 'layers' })),
		{ dispose: () => { for (const entry of tabs.values()) entry.connection.dispose(); } },
	);
	// As on the Gateway's page, Downloaded Models is a tab from the start, unless VS Code holds one
	// to revive (after a restart of the extension host, or from the last visit).
	const waiting = vscode.window.tabGroups.all.flatMap(group => group.tabs).some(tab =>
		tab.input instanceof vscode.TabInputWebview && tab.input.viewType.endsWith(TAB) && tab.label === 'Downloaded Models');
	if (!waiting && !tabs.has(DOWNLOADED)) void openTab({ id: DOWNLOADED, label: 'Downloaded Models', icon: 'layers' }, { background: true });
}

function deactivate() { }

module.exports = { activate, deactivate };
