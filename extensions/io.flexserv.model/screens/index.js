// Generated from FlexServ newui/src/packs/io.flexserv.model.jsx by newui/scripts/pack-screens.mjs.
// Change the source there and run the script again.
import React from "react";
import { defineScreens, useWorkbench } from "@flexserv/workbench";
import { ModelManagement, modelRepo, useModelDownload } from "./ui/model-mgmt.js";
import { ModelDetail, ModelNavigator, QuantizationView } from "./ui/model-catalog.js";
const Shared = React.createContext(null);
const CATALOG = "io.flexserv.model.catalog", DOWNLOADED = "io.flexserv.model.downloaded";
const modelName = (model) => model.repository_id || model.model_id || model.id;
function Provider({ children }) {
  const workbench = useWorkbench();
  const downloads = useModelDownload({
    enabled: workbench.hasView(DOWNLOADED) && workbench.capabilities.model_download === true,
    onRefresh: workbench.refresh
  });
  const startDownload = downloads.start && ((model) => {
    void downloads.start(model);
    workbench.selectTab(DOWNLOADED);
  });
  const openModel = (model, family, variant) => workbench.openTab({
    id: `model:${modelName(model)}`,
    label: modelName(model),
    kind: "io.flexserv.model.detail",
    viewId: CATALOG,
    icon: "layers",
    selection: { model, family, variant }
  });
  const openVariants = (model, family, backends) => workbench.openTab({
    id: "variants",
    label: `Variants \xB7 ${modelName(model)}`,
    kind: "io.flexserv.model.variants",
    viewId: CATALOG,
    icon: "package",
    selection: { model, family, backends }
  }, { replace: true });
  return React.createElement(
    Shared.Provider,
    { value: { downloads, startDownload, openModel, openVariants } },
    children
  );
}
function Catalog() {
  const workbench = useWorkbench();
  const { downloads, startDownload, openModel, openVariants } = React.useContext(Shared);
  return React.createElement(
    ModelNavigator,
    {
      capabilities: workbench.capabilities,
      rankKey: workbench.rankKey,
      downloadedCount: workbench.models.filter((model) => modelRepo(model) != null).length,
      onOpenModel: openModel,
      onDownload: startDownload,
      onQuantizations: openVariants,
      onOpenDownloaded: () => workbench.selectTab(DOWNLOADED),
      downloadRevision: downloads.revision,
      refreshRevision: workbench.viewRefresh(CATALOG)
    }
  );
}
function Downloaded() {
  const workbench = useWorkbench();
  const { downloads } = React.useContext(Shared);
  return React.createElement(
    ModelManagement,
    {
      models: workbench.models,
      backends: workbench.backends,
      onDeployModel: workbench.deployModel,
      onRefresh: workbench.refresh,
      notify: workbench.notify,
      capabilities: workbench.capabilities,
      downloads
    }
  );
}
function Detail({ tab }) {
  const workbench = useWorkbench();
  const { startDownload, openVariants } = React.useContext(Shared);
  return React.createElement(
    ModelDetail,
    {
      selection: tab.selection,
      capabilities: workbench.capabilities,
      onDownload: startDownload,
      onQuantizations: openVariants,
      onRecipe: workbench.hasView("recipes") ? workbench.openRecipe : void 0
    }
  );
}
function Variants({ tab }) {
  const { startDownload } = React.useContext(Shared);
  return React.createElement(QuantizationView, { selection: tab.selection, onDownload: startDownload });
}
export default defineScreens({
  contract: 1,
  Provider,
  screens: { [CATALOG]: Catalog, [DOWNLOADED]: Downloaded },
  tabs: { "io.flexserv.model.detail": Detail, "io.flexserv.model.variants": Variants }
});
