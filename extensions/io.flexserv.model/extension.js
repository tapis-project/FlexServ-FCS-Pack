// FlexServ Models: a web extension. Its screens are the modules under screens/, which the
// workbench page loads and the FlexServ application draws. This file adds the catalog
// view's refresh button.
'use strict';
const vscode = require('vscode');

function activate(context) {
	const core = vscode.extensions.getExtension('flexserv.core').exports;
	context.subscriptions.push(
		vscode.commands.registerCommand('io.flexserv.model.refresh', () => core.toApplication({ command: 'view.refresh', view: 'io.flexserv.model.catalog' })),
	);
}

function deactivate() { }

module.exports = { activate, deactivate };
