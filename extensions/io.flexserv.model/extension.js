// FlexServ Models: a web extension. The model catalog and the downloaded model pools.
// Its screens are still those of the previous UI, hosted by FlexServ Core.
'use strict';
const vscode = require('vscode');

function activate(context) {
	const gateway = vscode.extensions.getExtension('flexserv.core').exports;
	context.subscriptions.push(
		gateway.registerSidebarView("flexserv.models.catalog", "model-navigator"),
		gateway.registerPage({ id: "models", title: "Downloaded Models", icon: "database" }),
	);
}

function deactivate() { }

module.exports = { activate, deactivate };
