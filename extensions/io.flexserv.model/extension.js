// FlexServ Models: a web extension. The model catalog is drawn by the FlexServ application
// in the view this extension declares. This file adds the view's refresh button.
'use strict';
const vscode = require('vscode');

function activate(context) {
	const core = vscode.extensions.getExtension('flexserv.core').exports;
	context.subscriptions.push(
		vscode.commands.registerCommand('flexserv.models.refresh', () => core.toApplication({ command: 'models.refresh' })),
	);
}

function deactivate() { }

module.exports = { activate, deactivate };
