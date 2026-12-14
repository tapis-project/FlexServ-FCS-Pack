// Generated from FlexServ newui/src/packs/io.flexserv.model.jsx by newui/scripts/pack-webview.mjs.
// Change the source there and run the script again.
import React from "react";
import { mount, useFlexServ } from "@flexserv/ui";
import { connect } from "@flexserv/webview";
import { ModelManagement, modelRepo, useModelDownload } from "./ui/model-mgmt.js";
import { ModelDetail, ModelNavigator, QuantizationView } from "./ui/model-catalog.js";
const CATALOG = "io.flexserv.model.catalog", DOWNLOADED = "io.flexserv.model.downloaded";
const modelName = (model) => model.repository_id || model.model_id || model.id;
const extension = connect();
const openTab = (id, label, icon, state = null) => extension.post({ type: "open", tab: { id, label, icon, state } });
function useModels() {
  const flexserv = useFlexServ();
  const downloads = useModelDownload({
    enabled: flexserv.capabilities.model_download === true,
    onRefresh: flexserv.refresh
  });
  const startDownload = downloads.start && ((model) => {
    void downloads.start(model);
    openTab(DOWNLOADED, "Downloaded Models", "layers");
  });
  const openModel = (model, family, variant) => openTab(
    `model:${modelName(model)}`,
    modelName(model),
    "layers",
    { kind: "detail", selection: { model, family, variant } }
  );
  const openVariants = (model, family, backends) => openTab(
    "variants",
    `Variants \xB7 ${modelName(model)}`,
    "package",
    { kind: "variants", selection: { model, family, backends } }
  );
  return { flexserv, downloads, startDownload, openModel, openVariants };
}
function Catalog() {
  const { flexserv, downloads, startDownload, openModel, openVariants } = useModels();
  const [refreshes, setRefreshes] = React.useState(0);
  React.useEffect(() => extension.onMessage((message) => {
    if (message?.type === "refresh") setRefreshes((count) => count + 1);
  }), []);
  return React.createElement(
    ModelNavigator,
    {
      capabilities: flexserv.capabilities,
      rankKey: flexserv.rankKey,
      downloadedCount: flexserv.models.filter((model) => modelRepo(model) != null).length,
      onOpenModel: openModel,
      onDownload: startDownload,
      onQuantizations: openVariants,
      onOpenDownloaded: () => openTab(DOWNLOADED, "Downloaded Models", "layers"),
      downloadRevision: downloads.revision,
      refreshRevision: refreshes
    }
  );
}
function Downloaded() {
  const { flexserv, downloads } = useModels();
  return React.createElement(
    ModelManagement,
    {
      models: flexserv.models,
      backends: flexserv.backends,
      onDeployModel: (model) => extension.post({ type: "deploy", model }),
      onRefresh: flexserv.refresh,
      notify: flexserv.notify,
      capabilities: flexserv.capabilities,
      downloads
    }
  );
}
function Detail({ selection }) {
  const { flexserv, startDownload, openVariants } = useModels();
  return React.createElement(
    ModelDetail,
    {
      selection,
      capabilities: flexserv.capabilities,
      onDownload: startDownload,
      onQuantizations: openVariants,
      onRecipe: (engine, model) => extension.post({ type: "recipe", engine, model })
    }
  );
}
function Variants({ selection }) {
  const { startDownload } = useModels();
  return React.createElement(QuantizationView, { selection, onDownload: startDownload });
}
mount(({ surface, state }) => {
  if (surface === `view:${CATALOG}`) return React.createElement(Catalog, null);
  if (surface === `tab:${DOWNLOADED}`) return React.createElement(Downloaded, null);
  if (state?.kind === "detail") return React.createElement(Detail, { selection: state.selection });
  if (state?.kind === "variants") return React.createElement(Variants, { selection: state.selection });
  return null;
});
