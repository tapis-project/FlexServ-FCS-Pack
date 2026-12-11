// Generated from FlexServ newui/src/packs/io.flexserv.model.jsx by newui/scripts/pack-screens.mjs.
// Change the source there and run the script again.
import React from "react";
import { registerScreens, useWorkbench } from "@flexserv/workbench";
import { ModelManagement, modelRepo, useModelDownload } from "./ui/model-mgmt.js";
import { ModelDetail, ModelNavigator, QuantizationView } from "./ui/model-catalog.js";
const Shared = React.createContext(null);
const modelName = (model) => model.repository_id || model.model_id || model.id;
function Provider({ children }) {
  const workbench = useWorkbench();
  const downloads = useModelDownload({ enabled: workbench.downloadsEnabled, onRefresh: workbench.refresh });
  const startDownload = downloads.start && ((model) => {
    void downloads.start(model);
    workbench.selectTab("models");
  });
  const openModel = (model, family, variant) => workbench.openTab({
    id: `model:${modelName(model)}`,
    label: modelName(model),
    kind: "model",
    viewId: "model-navigator",
    icon: "layers",
    selection: { model, family, variant }
  });
  const openVariants = (model, family, backends) => workbench.openTab({
    id: "variants",
    label: `Variants \xB7 ${modelName(model)}`,
    kind: "quantizations",
    viewId: "model-navigator",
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
      onOpenDownloaded: () => workbench.selectTab("models"),
      downloadRevision: downloads.revision,
      refreshRevision: workbench.viewRefresh("model-navigator")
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
registerScreens({
  owner: "io.flexserv.model",
  Provider,
  views: { "model-navigator": Catalog, models: Downloaded },
  tabs: { model: Detail, quantizations: Variants }
});
