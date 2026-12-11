// FlexServ Models: a web extension. Its screens are the modules under screens/, which the
// workbench page loads and the FlexServ application draws. This file adds the catalog
// view's refresh button.
'use strict';
const vscode = require('vscode');

function activate(context) {
	const core = vscode.extensions.getExtension('flexserv.core').exports;
	context.subscriptions.push(
		vscode.commands.registerCommand('flexserv.models.refresh', () => core.toApplication({ command: 'view.refresh', view: 'model-navigator' })),
	);
}

function deactivate() { }

module.exports = { activate, deactivate };
