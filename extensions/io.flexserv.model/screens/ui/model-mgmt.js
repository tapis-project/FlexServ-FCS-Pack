// Generated from FlexServ newui/src/ui/model-mgmt.jsx by newui/scripts/pack-screens.mjs.
// Change the source there and run the script again.
import React from "react";
import { page } from "@flexserv/workbench";
import { Icon } from "@flexserv/workbench";
import { PipelineTag } from "@flexserv/workbench";
import { FetchPanel, MODEL_OPERATION_MAX_POLLS, MODEL_OPERATION_POLL_INTERVAL_MS } from "./fetch-panel.js";
import { Modal } from "@flexserv/workbench";
import { confirmAction } from "@flexserv/workbench";
import { useShared } from "@flexserv/workbench";
import { modelsApi } from "@flexserv/workbench";
import { modelView } from "@flexserv/workbench";
import { useWorkbench } from "@flexserv/workbench";
const PRIVATE_REPO = "PRI_MODEL_REPO";
const PUBLIC_REPO = "PUB_MODEL_REPO";
const PIPELINES = [
  "text-generation",
  "image-text-to-text",
  "any-to-any",
  "feature-extraction",
  "image-feature-extraction",
  "text-classification",
  "text-ranking",
  "automatic-speech-recognition",
  "text-to-audio",
  "text-to-speech"
];
const MODEL_TRANSFER_TYPE = "application/vnd.flexserv.model+json";
function modelTransferPayload(model) {
  const repo = modelRepo(model);
  if (!repo || !model?.id) return null;
  return { schema_version: 1, model_id: String(model.id), source_repo: repo };
}
function readModelTransfer(dataTransfer) {
  try {
    const raw = dataTransfer?.getData(MODEL_TRANSFER_TYPE);
    const value = JSON.parse(raw || "null");
    if (value?.schema_version !== 1 || !value.model_id || ![
      PRIVATE_REPO,
      PUBLIC_REPO
    ].includes(value.source_repo)) return null;
    return value;
  } catch {
    return null;
  }
}
function taskForPipeline(value) {
  const key = String(value || "").trim().toLowerCase();
  if (key === "text-generation") return { task_type: "llm_vlm", task_variant: "text_generation" };
  if (key === "image-text-to-text") return { task_type: "llm_vlm", task_variant: "image_text_to_text" };
  if (key === "any-to-any") return { task_type: "llm_vlm", task_variant: "any_to_any" };
  if (["feature-extraction", "image-feature-extraction"].includes(key)) return {
    task_type: "pooling",
    task_variant: "embeddings"
  };
  if (key === "text-classification") return { task_type: "pooling", task_variant: "classification" };
  if (key === "text-ranking") return { task_type: "pooling", task_variant: "ranking" };
  if (key === "automatic-speech-recognition") return { task_type: "audio_recognition", task_variant: "asr" };
  if (key === "text-to-audio") return { task_type: "audio_generation", task_variant: "text_to_audio" };
  if (key === "text-to-speech") return { task_type: "audio_generation", task_variant: "text_to_speech" };
  return null;
}
function modelRepo(model) {
  const tier = String(model?.storage_tier || "").toUpperCase();
  if (tier === "PRIVATE" || tier === PRIVATE_REPO || model?.source === "FLEX:PRI") return PRIVATE_REPO;
  if (tier === "PUBLIC" || tier === PUBLIC_REPO || model?.source === "FLEX:PUB") return PUBLIC_REPO;
  return null;
}
function targetModelId(id, targetRepo) {
  return String(id).replace(/^FLEX:(?:PRI|PUB):/, targetRepo === PRIVATE_REPO ? "FLEX:PRI:" : "FLEX:PUB:");
}
function hasExactPlacement(models, id, repo) {
  const expected = targetModelId(id, repo);
  return models.some((model) => modelRepo(model) === repo && (model.id === expected || (model.artifacts || []).some((artifact) => artifact.id === expected)));
}
function artifactModel(repository, artifact) {
  return {
    ...repository,
    ...artifact,
    id: artifact.id,
    parent_model_id: repository.id,
    repository_id: repository.repository_id,
    artifact_selector: artifact.path,
    selector_kind: artifact.kind,
    deploy_model_id: artifact.id,
    is_parent: false
  };
}
function ArtifactRow({
  repository,
  artifact,
  busy,
  dragging,
  capabilities,
  onDeploy,
  onDelete,
  onDragStart,
  onDragEnd
}) {
  const model = artifactModel(repository, artifact);
  const live = Boolean(artifact.live_backends?.length);
  return React.createElement(
    "article",
    {
      draggable: !busy && capabilities.copy === true,
      onDragStart: (event) => onDragStart?.(event, model),
      onDragEnd,
      style: {
        marginLeft: 38,
        display: "flex",
        alignItems: "center",
        gap: 9,
        padding: "8px 10px",
        border: `1px solid ${live ? "var(--success)" : "var(--border)"}`,
        borderRadius: 7,
        background: "var(--bg-subtle)",
        opacity: dragging ? 0.55 : 1
      }
    },
    React.createElement("span", { "aria-hidden": "true", style: { color: "var(--text-subtle)" } }, "\u21B3"),
    React.createElement(
      "div",
      { style: { flex: 1, minWidth: 0 } },
      React.createElement("strong", { className: "mono", style: { fontSize: 11 } }, artifact.path),
      React.createElement(
        "div",
        { style: { color: "var(--text-subtle)", fontSize: 9, marginTop: 3 } },
        artifact.kind,
        " \xB7 ",
        artifact.file_count ?? 0,
        " file(s) \xB7 ",
        Number.isFinite(artifact.size_bytes) ? `${(artifact.size_bytes / 1024 ** 2).toFixed(1)} MiB` :
          "size unavailable"
      ),
      artifact.validation_error && React.createElement(
        "div",
        { style: { color: "var(--danger)", fontSize: 9 } },
        artifact.validation_error
      )
    ),
    live && React.createElement(
      "span",
      { className: "chip chip-success" },
      React.createElement("span", { className: "dot dot-pulse" }),
      "live"
    ),
    busy && React.createElement("span", { className: "spin" }),
    React.createElement(
      "button",
      {
        className: "icon-btn",
        "aria-label": `Delete artifact ${artifact.path}`,
        disabled: busy || live || capabilities.delete !== true,
        onClick: () => onDelete?.(model)
      },
      React.createElement(Icon, { name: "trash" })
    ),
    React.createElement(
      "button",
      {
        className: "btn btn-sm",
        disabled: busy || artifact.deployable === false || capabilities.deploy !== true,
        onClick: () => onDeploy?.(model)
      },
      React.createElement(Icon, { name: "play" }),
      "Deploy"
    )
  );
}
function cachedModel(model) {
  return !modelRepo(model) && String(model?.storage_tier || "").toLowerCase() === "hf_cache";
}
function ModelRow({
  model,
  isDeployed,
  draggingId,
  onDragStart,
  onDragEnd,
  onDeploy,
  onInfo,
  onDelete,
  onCancelDownload,
  onRetryDownload,
  busy,
  deletion,
  capabilities = {}
}) {
  const [expanded, setExpanded] = React.useState(false);
  const view = modelView(model);
  const taskBadge = String(view.taskType || view.pipelineTag || "model").slice(0, 2).toUpperCase();
  const deployId = model.deploy_model_id;
  const managed = Boolean(modelRepo(model));
  const deletable = managed ? capabilities.delete === true : cachedModel(model) && capabilities.cache_delete === true;
  const download = model._download;
  const downloadActive = download?.active === true;
  const downloadFailed = download?.failed === true;
  const privateModel = modelRepo(model) === PRIVATE_REPO;
  const progress = Math.min(100, Math.max(0, Number(download?.progressPct) || 0));
  return React.createElement(
    "div",
    { style: { display: "grid", gap: 5 } },
    React.createElement(
      "article",
      {
        className: `model-pool-row${downloadActive ? " is-downloading" : ""}${downloadFailed ? " is-download-failed" : ""}${deletion ? ` is-deleting${deletion.done ? " is-deleted" : ""}` : ""}`,
        draggable: managed && !busy && !downloadActive && !downloadFailed && capabilities.copy === true,
        onDragStart: (event) => onDragStart?.(event, model),
        onDragEnd,
        style: {
          "--model-download-progress": `${progress}%`,
          "--model-delete-progress": deletion ? `${deletion.done ? 100 : 75}%` : void 0,
          borderColor: isDeployed ? "var(--success)" : void 0,
          borderLeftWidth: isDeployed ? 3 : 1,
          opacity: draggingId === model.id ? 0.55 : 1
        }
      },
      download && React.createElement("span", { className: "model-download-fill", "aria-hidden": "true" }),
      deletion && React.createElement("span", { className: "model-delete-fill", "aria-hidden": "true" }),
      React.createElement(
        "div",
        { style: {
          width: 29,
          height: 29,
          borderRadius: 6,
          display: "grid",
          placeItems: "center",
          background: "var(--bg-muted)",
          color: "var(--text-muted)",
          font: "600 10px var(--font-mono)"
        } },
        taskBadge
      ),
      React.createElement(
        "div",
        { style: { flex: 1, minWidth: 0 } },
        React.createElement(
          "div",
          { style: { display: "flex", gap: 6, alignItems: "center" } },
          React.createElement(
            "strong",
            {
              className: "mono",
              style: { fontSize: 11, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }
            },
            model.model_id || model.repository_id || model.id
          ),
          React.createElement(PipelineTag, { tag: view.pipelineTag }),
          isDeployed && React.createElement(
            "span",
            { className: "chip chip-success" },
            React.createElement("span", { className: "dot dot-pulse" }),
            "live"
          )
        ),
        React.createElement(
          "div",
          { className: "mono", style: { color: "var(--text-subtle)", fontSize: 9, marginTop: 3 } },
          download ?
            `${download.status} \xB7 ${progress.toFixed(1)}% \xB7 ${formatBytes(download.downloadedBytes)} / ${formatBytes(download.totalBytes)}` :
              `${view.sizeGB == null ? "size unavailable" : `${view.sizeGB.toFixed(2)} GB`} \xB7 ${model.artifact_children_count || 0} artifact(s)`
        )
      ),
      busy && React.createElement("span", { className: "spin", title: "Model operation in progress" }),
      React.createElement(
        "button",
        {
          className: `icon-btn model-info-state${downloadActive ? " is-active" : ""}${downloadFailed ? " is-failed" : privateModel ? " is-complete" : ""}`,
          "aria-label": `${downloadFailed ? "Download failed details" : downloadActive ? "Download details" : "Details"} for ${model.id}`,
          onClick: () => onInfo?.(model)
        },
        React.createElement(Icon, { name: privateModel && !downloadActive && !downloadFailed ? "infoSolid" : "info" })
      ),
      React.createElement(
        "button",
        {
          className: "icon-btn",
          "aria-label": `Delete ${model.id}`,
          disabled: !deletable || busy || downloadActive || downloadFailed || isDeployed,
          onClick: () => onDelete?.(model)
        },
        React.createElement(Icon, { name: "trash" })
      ),
      downloadActive ? React.createElement(
        "button",
        { className: "btn btn-sm", disabled: capabilities.fetch_cancel !== true, onClick: onCancelDownload },
        React.createElement(Icon, { name: "x" }),
        "Cancel"
      ) : downloadFailed ? React.createElement(
        "button",
        { className: "btn btn-sm", disabled: capabilities.fetch_retry !== true, onClick: onRetryDownload },
        React.createElement(Icon, { name: "refresh" }),
        "Retry"
      ) : model.is_parent ? React.createElement(
        "button",
        {
          className: "icon-btn",
          "aria-label": `${expanded ? "Collapse" : "Expand"} artifacts for ${model.id}`,
          "aria-expanded": expanded,
          "aria-controls": `artifacts-${encodeURIComponent(model.id)}`,
          onClick: () => setExpanded((value) => !value)
        },
        React.createElement(Icon, { name: "chevron-down", style: { transform: expanded ? "rotate(180deg)" : void 0 } })
      ) : React.createElement(
        "button",
        {
          className: "btn btn-sm",
          disabled: !deployId || model.deployable === false || capabilities.deploy !== true,
          onClick: () => onDeploy?.({ ...model, id: deployId })
        },
        React.createElement(Icon, { name: "play" }),
        "Deploy"
      )
    ),
    model.is_parent && expanded && React.createElement(
      "div",
      { id: `artifacts-${encodeURIComponent(model.id)}`, style: { display: "grid", gap: 5 } },
      (model.artifacts || []).map((artifact) => React.createElement(
        ArtifactRow,
        {
          key: artifact.id,
          repository: model,
          artifact,
          busy,
          dragging: draggingId === artifact.id,
          capabilities,
          onDeploy,
          onDelete,
          onDragStart,
          onDragEnd
        }
      ))
    )
  );
}
function Pool({
  kind,
  models,
  title,
  subtitle,
  icon,
  search,
  leading = null,
  onDeploy,
  onInfo,
  onDelete,
  onCancelDownload,
  onRetryDownload,
  busyModelId,
  deletion = null,
  capabilities = {},
  dragging,
  onDragStart,
  onDragEnd,
  onDrop
}) {
  const [dropState, setDropState] = React.useState(null);
  const targetRepo = kind === "private" ? PRIVATE_REPO : PUBLIC_REPO;
  const rows = models.filter((model) => {
    const query = search.trim().toLowerCase();
    return !query || JSON.stringify([model.id, model.repository_id, model.artifacts]).toLowerCase().includes(query);
  });
  const sourceRepo = (transfer) => dragging?.repo || transfer?.source_repo || null;
  const canAccept = (source) => Boolean(source && source !== targetRepo && capabilities.copy === true && !(source === PRIVATE_REPO && targetRepo === PUBLIC_REPO && capabilities.promote !== true));
  return React.createElement("section", { "aria-label": title, onDragOver: (event) => {
    const transfer = readModelTransfer(event.dataTransfer);
    const source = sourceRepo(transfer);
    if (source && source !== targetRepo) {
      event.preventDefault();
      const valid = canAccept(source);
      event.dataTransfer.dropEffect = valid ? "copy" : "none";
      setDropState(valid ? "valid" : "invalid");
    }
  }, onDragLeave: (event) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setDropState(null);
  }, onDrop: (event) => {
    event.preventDefault();
    setDropState(null);
    const transfer = readModelTransfer(event.dataTransfer);
    const source = sourceRepo(transfer);
    if (source && source !== targetRepo) onDrop?.(targetRepo, transfer);
  }, style: {
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    display: "flex",
    flexDirection: "column",
    background: "var(--bg-elevated)",
    border: `1px solid ${dropState === "valid" ? "var(--accent)" : dropState === "invalid" ? "var(--danger)" : "var(--border)"}`,
    borderRadius: "var(--radius)",
    overflow: "hidden",
    boxShadow: dropState === "valid" ? "0 0 0 2px var(--accent-soft)" : dropState === "invalid" ?
      "0 0 0 2px color-mix(in srgb, var(--danger) 20%, transparent)" : void 0
  } }, React.createElement(
    "header",
    { style: {
      padding: "10px 14px",
      display: "flex",
      alignItems: "center",
      gap: 10,
      borderBottom: "1px solid var(--border)",
      background: kind === "private" ? "var(--accent-soft)" : "var(--bg-subtle)"
    } },
    React.createElement(Icon, { name: icon }),
    React.createElement(
      "div",
      { style: { flex: 1 } },
      React.createElement("strong", null, title),
      React.createElement("div", { style: { fontSize: 11, color: "var(--text-muted)" } }, subtitle)
    ),
    React.createElement("span", { className: "chip" }, rows.length, " repositories")
  ), dropState && React.createElement(
    "div",
    {
      role: "status",
      style: {
        padding: "7px 12px",
        color: dropState === "valid" ? "var(--accent)" : "var(--danger)",
        borderBottom: "1px solid var(--border)"
      }
    },
    dropState === "valid" ? "Release to copy this model." : "This copy is not permitted with the current credential."
  ), React.createElement(
    "div",
    { style: { flex: 1, overflow: "auto", padding: 8, display: "grid", alignContent: "start", gap: 6 } },
    leading,
    rows.length ? rows.map((model) => React.createElement(
      ModelRow,
      {
        key: model.id,
        model,
        isDeployed: Boolean(model.live_backends?.length),
        busy: busyModelId === model.id || busyModelId === dragging?.model?.id,
        deletion: deletion?.id === model.id ? deletion : null,
        draggingId: dragging?.model?.id,
        onDeploy,
        onInfo,
        onDelete,
        onCancelDownload,
        onRetryDownload,
        onDragStart,
        onDragEnd,
        capabilities
      }
    )) : !leading && React.createElement(
      "div",
      { style: { margin: "auto", color: "var(--text-subtle)", padding: 24 } },
      "No matching repositories."
    )
  ));
}
function InfoCell({ label, value }) {
  return React.createElement(
    "div",
    { style: { background: "var(--bg-subtle)", border: "1px solid var(--border)", borderRadius: 8, padding: 10 } },
    React.createElement("div", { className: "label", style: { fontSize: 9 } }, label),
    React.createElement(
      "div",
      { className: "mono", style: { marginTop: 3, overflowWrap: "anywhere" } },
      value ?? "unavailable"
    )
  );
}
function downloadStatus(value) {
  return String(value || "queued").trim().toLowerCase();
}
function downloadRepositoryId(item) {
  let target = String(item?.target_model_id || "").trim();
  if (!target) {
    const source = String(item?.model_id || item?.source_model_id || "").replace(/^HF:/, "").replace(/^FLEX:PRI:/, "");
    target = `FLEX:PRI:${source}`;
  }
  return target.split("::")[0];
}
function downloadRecord(session, item) {
  const status = downloadStatus(item?.progress || item?.status);
  const completed = ["ready", "completed"].includes(status);
  const failed = ["failed", "cancelled", "canceled"].includes(status) || Boolean(session?.error);
  const downloadedBytes = Number(item?.downloaded_bytes);
  const totalBytes = Number(item?.total_bytes);
  const reported = Number(item?.progress_pct);
  const calculated = Number.isFinite(downloadedBytes) && Number.isFinite(totalBytes) && totalBytes > 0 ?
    downloadedBytes / totalBytes * 100 : 0;
  return {
    requestId: session?.requestId,
    status: session?.timedOut && !completed && !failed ? "status timeout" : status,
    active: !completed && !failed,
    completed,
    failed,
    progressPct: completed ? 100 : Math.min(100, Math.max(0, Number.isFinite(reported) ? reported : calculated)),
    downloadedBytes: Number.isFinite(downloadedBytes) ? downloadedBytes : null,
    totalBytes: Number.isFinite(totalBytes) ? totalBytes : null,
    source: item?.source_model_id || item?.src || "unavailable",
    targetModelId: item?.target_model_id || downloadRepositoryId(item),
    errorMessage: item?.error_message || session?.error ||
      (session?.timedOut ? "Browser polling reached its limit before a terminal download state was observed." : null),
    item
  };
}
function modelContainsDownload(model, repositoryId, targetModelId2) {
  return model?.id === repositoryId || model?.id === targetModelId2 || targetModelId2.startsWith(`${model?.id}::`) ||
    (model?.artifacts || []).some((artifact) => artifact.id === targetModelId2);
}
function privatePoolModelsWithDownloads(models = [], session = null) {
  const records = (session?.detail?.results || []).map((item) => ({
    repositoryId: downloadRepositoryId(item),
    ...downloadRecord(session, item)
  }));
  const unmatched = new Set(records.map((_, index) => index));
  const rows = models.map((model) => {
    const index = records.findIndex((record, recordIndex) => unmatched.has(recordIndex) && modelContainsDownload(
      model,
      record.repositoryId,
      record.targetModelId
    ));
    if (index < 0) return model;
    unmatched.delete(index);
    return records[index].completed ? model : { ...model, _download: records[index] };
  });
  for (const index of unmatched) {
    const record = records[index];
    const repositoryId = record.repositoryId;
    const repository = repositoryId.replace(/^FLEX:PRI:/, "");
    rows.push({
      id: repositoryId,
      model_id: repository,
      repository_id: repository,
      source: record.source === "unavailable" ? "HF" : String(record.source).split(":")[0],
      storage_tier: "private",
      is_parent: false,
      deployable: false,
      artifact_children_count: 0,
      ...record.completed ? {} : { _download: record }
    });
  }
  return rows;
}
function ModelInfoModal({ open, model, onClose, onDelete, onMetadata, busy, capabilities = {}, pipelineCatalog = [] }) {
  const options = pipelineCatalog.length ? pipelineCatalog.map((item) => item.pipeline_tag) : PIPELINES;
  const [pipelineTag, setPipelineTag] = React.useState("");
  React.useEffect(() => setPipelineTag(model?.pipeline_tag || ""), [model?.id, model?.pipeline_tag]);
  if (!model) return null;
  const repo = modelRepo(model);
  const privateModel = repo === PRIVATE_REPO;
  const selectedTask = pipelineCatalog.find((item) => item.pipeline_tag === pipelineTag) ||
    taskForPipeline(pipelineTag);
  const download = model._download;
  const metadata = { ...model };
  delete metadata._download;
  return React.createElement(
    Modal,
    { open, onClose, title: model.repository_id || model.id, subtitle: model.id, width: 760, closeDisabled: busy },
    React.createElement(
      "div",
      { style: { padding: 18, display: "grid", gap: 12 } },
      download && !download.completed && React.createElement(
        "section",
        {
          className: `model-download-detail${download.failed ? " is-failed" : ""}`,
          "aria-label": "Download information"
        },
        React.createElement(
          "header",
          null,
          React.createElement(
            "div",
            null,
            React.createElement("strong", null, download.failed ? "Download failed" : "Download in progress"),
            React.createElement("span", { className: "chip mono" }, download.requestId)
          ),
          React.createElement("strong", null, download.progressPct.toFixed(1), "%")
        ),
        React.createElement(
          "div",
          { className: "model-download-detail-track" },
          React.createElement("span", { style: { width: `${download.progressPct}%` } })
        ),
        React.createElement(
          "div",
          { className: "model-download-detail-grid" },
          React.createElement(InfoCell, { label: "Status", value: download.status }),
          React.createElement(InfoCell, { label: "Source", value: download.source }),
          React.createElement(InfoCell, { label: "Downloaded", value: formatBytes(download.downloadedBytes) }),
          React.createElement(InfoCell, { label: "Total", value: formatBytes(download.totalBytes) })
        ),
        download.failed && React.createElement(
          "div",
          { className: "model-download-error" },
          React.createElement(Icon, { name: "alert" }),
          React.createElement(
            "div",
            null,
            React.createElement(
              "strong",
              null,
              download.errorMessage || download.item?.compatibility_error?.reason || "The download did not complete."
            ),
            download.item?.compatibility_error && React.createElement(CompatibilityFailure, { item: download.item })
          )
        )
      ),
      React.createElement(
        "div",
        { style: { display: "grid", gridTemplateColumns: "repeat(2,1fr)", gap: 8 } },
        React.createElement(InfoCell, { label: "Source", value: model.source }),
        React.createElement(InfoCell, { label: "Storage tier", value: model.storage_tier }),
        React.createElement(
          InfoCell,
          { label: "Pipeline tag (direct)", value: model.pipeline_tag || "not declared by child repository" }
        ),
        React.createElement(InfoCell, { label: "Task type", value: model.task_type || "unresolved" }),
        React.createElement(InfoCell, { label: "Task variant", value: model.task_variant || "unresolved" }),
        React.createElement(InfoCell, { label: "Task source", value: model.task_source || "unresolved" }),
        React.createElement(InfoCell, { label: "Resolved revision", value: model.resolved_revision }),
        React.createElement(InfoCell, { label: "Deploy target", value: model.deploy_model_id }),
        React.createElement(InfoCell, { label: "Artifacts", value: model.artifact_children_count }),
        React.createElement(
          InfoCell,
          {
            label: "Local size",
            value: Number.isFinite(model.size_bytes) ? `${(model.size_bytes / 1024 ** 3).toFixed(2)} GiB` : null
          }
        )
      ),
      React.createElement(
        "div",
        { className: "card", style: { padding: 10 } },
        React.createElement("strong", null, "Resolution evidence"),
        React.createElement(
          "div",
          { style: { marginTop: 5, color: "var(--text-muted)" } },
          model.task_resolution_reason || "Task is unresolved."
        ),
        model.base_model_evidence?.length > 0 && React.createElement(
          "pre",
          { className: "raw-json", style: { marginTop: 8 } },
          JSON.stringify(model.base_model_evidence, null, 2)
        )
      ),
      privateModel && !download && React.createElement(
        "section",
        { className: "card", style: { padding: 12, display: "grid", gap: 8 } },
        React.createElement("strong", null, "Managed metadata override"),
        React.createElement(
          "div",
          { style: { color: "var(--text-muted)", fontSize: 11 } },
          "Choose a tag only when the repository metadata cannot be resolved. This creates a managed override; it does not rewrite the child repository's direct Hugging Face tag."
        ),
        React.createElement(
          "label",
          { className: "label" },
          "Pipeline tag",
          React.createElement(
            "select",
            { className: "fp-input", value: pipelineTag, onChange: (event) => setPipelineTag(event.target.value) },
            React.createElement("option", { value: "", disabled: true }, "Select a pipeline tag\u2026"),
            options.map((pipeline) => React.createElement("option", { key: pipeline }, pipeline))
          )
        ),
        React.createElement(
          "div",
          { style: { display: "grid", gridTemplateColumns: "repeat(2,1fr)", gap: 7 } },
          React.createElement(InfoCell, { label: "Derived task type", value: selectedTask?.task_type }),
          React.createElement(InfoCell, { label: "Derived task variant", value: selectedTask?.task_variant })
        ),
        React.createElement(
          "div",
          { style: { display: "flex", gap: 7, flexWrap: "wrap" } },
          React.createElement(
            "button",
            {
              className: "btn btn-sm",
              disabled: busy || capabilities.metadata_update !== true || !selectedTask,
              onClick: () => onMetadata?.("update", model, { pipeline_tag: pipelineTag })
            },
            "Save override"
          ),
          React.createElement(
            "button",
            {
              className: "btn btn-sm",
              disabled: busy || capabilities.metadata_refresh !== true,
              onClick: () => onMetadata?.("refresh", model)
            },
            "Refresh disk metadata"
          ),
          React.createElement(
            "button",
            {
              className: "btn btn-sm",
              disabled: busy || capabilities.metadata_fix !== true || model.provenance_source !== "HF",
              onClick: () => onMetadata?.("fix", model)
            },
            "Repair from Hugging Face"
          )
        )
      ),
      !repo && React.createElement(
        "div",
        { style: { color: "var(--text-muted)" } },
        "This cache/backend record is read-only."
      ),
      React.createElement(
        "div",
        null,
        React.createElement(
          "button",
          {
            className: "btn btn-sm",
            disabled: !repo || busy || Boolean(download) || Boolean(model.live_backends?.length) ||
              capabilities.delete !== true,
            onClick: () => onDelete?.(model)
          },
          React.createElement(Icon, { name: "trash" }),
          "Delete managed repository"
        )
      ),
      React.createElement("pre", { className: "raw-json" }, JSON.stringify(metadata, null, 2))
    )
  );
}
function formatBytes(value) {
  if (value == null || value === "" || !Number.isFinite(Number(value))) return "\u2014";
  const bytes = Number(value);
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KiB`;
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(1)} MiB`;
  return `${(bytes / 1024 ** 3).toFixed(2)} GiB`;
}
function transferTerminal(detail) {
  const terminal = ["ready", "completed", "completed_with_warning", "failed", "cancelled", "canceled", "interrupted"];
  const status = String(detail?.status || "").toLowerCase();
  if (terminal.includes(status)) return true;
  return Array.isArray(detail?.results) && detail.results.length > 0 &&
    detail.results.every((item) => terminal.includes(String(item.progress || item.status || "").toLowerCase()));
}
function fetchPhaseSignature(detail) {
  return JSON.stringify((detail?.results || []).map((item) => [
    item.model_id,
    item.progress || item.status,
    item.error_message,
    item.compatibility_error
  ]));
}
function transferFailed(detail) {
  const statuses = [
    detail?.status,
    ...(detail?.results || []).map((item) => item.progress || item.status)
  ].map((value) => String(value || "").toLowerCase());
  return statuses.some((status) => ["failed", "cancelled", "canceled", "interrupted"].includes(status));
}
function CompatibilityFailure({ item }) {
  const detail = item.compatibility_error;
  if (!detail) return React.createElement(
    "span",
    { style: { color: item.error_message ? "var(--danger)" : void 0 } },
    item.error_message || "\u2014"
  );
  const backend = detail.backend_type === "native" ? "Native Backend" : detail.backend_type || item.backend_type ||
    "Backend";
  return React.createElement(
    "div",
    { className: "transfer-compatibility-error" },
    React.createElement("strong", null, backend, ": model is incompatible: ", detail.reason),
    React.createElement(
      "span",
      null,
      [detail.runtime_core, detail.repository_id, detail.artifact].filter(Boolean).join(" \xB7 ")
    ),
    detail.suggested_action && React.createElement("span", null, "Next: ", detail.suggested_action),
    React.createElement(
      "details",
      null,
      React.createElement("summary", null, "View details"),
      React.createElement("pre", { className: "raw-json" }, JSON.stringify(detail.details || {}, null, 2))
    )
  );
}
function TransferStatusCard({ kind, session, capabilities = {}, onCancel, onRetry }) {
  if (!session) return null;
  const copy = kind === "copy";
  const canRetry = !copy && capabilities.fetch_retry === true &&
    (session.error || session.timedOut || transferFailed(session.detail));
  return React.createElement(
    "section",
    { className: "model-operations-console", "aria-label": `${copy ? "Copy" : "Download"} progress` },
    React.createElement(
      "header",
      null,
      React.createElement(
        "div",
        null,
        React.createElement("strong", null, copy ? "Model copy progress" : "Model download progress"),
        React.createElement("span", { className: "chip mono" }, session.requestId)
      ),
      React.createElement(
        "div",
        { className: "model-operation-toolbar" },
        React.createElement(
          "span",
          { className: "chip" },
          session.polling ? "polling" : transferTerminal(session.detail) ? "complete" : session.timedOut ?
            "poll limit reached" : "stopped"
        ),
        React.createElement(
          "span",
          { className: "chip mono" },
          session.attempts || 0,
          " / ",
          MODEL_OPERATION_MAX_POLLS
        ),
        !copy && session.polling && capabilities.fetch_cancel === true && React.createElement(
          "button",
          { className: "btn btn-sm", onClick: onCancel },
          "Cancel"
        ),
        canRetry && React.createElement("button", { className: "btn btn-sm", onClick: onRetry }, "Retry")
      )
    ),
    (session.error || session.actionMessage) && React.createElement(
      "div",
      { className: "model-operation-limit" },
      session.error || session.actionMessage
    ),
    React.createElement(
      "div",
      { className: "model-operations-scroll" },
      React.createElement(
        "table",
        { className: "data-table model-operation-history" },
        React.createElement(
          "thead",
          null,
          React.createElement(
            "tr",
            null,
            copy ? React.createElement(
              React.Fragment,
              null,
              React.createElement("th", null, "Model"),
              React.createElement("th", null, "Status"),
              React.createElement("th", null, "Copied"),
              React.createElement("th", null, "Target overwritten"),
              React.createElement("th", null, "Copied bytes"),
              React.createElement("th", null, "Total bytes"),
              React.createElement("th", null, "Percentage"),
              React.createElement("th", null, "Error")
            ) : React.createElement(
              React.Fragment,
              null,
              React.createElement("th", null, "Model"),
              React.createElement("th", null, "Source"),
              React.createElement("th", null, "Backend"),
              React.createElement("th", null, "Status"),
              React.createElement("th", null, "Duplicate"),
              React.createElement("th", null, "Downloaded bytes"),
              React.createElement("th", null, "Total bytes"),
              React.createElement("th", null, "Percentage"),
              React.createElement("th", null, "Error")
            )
          )
        ),
        React.createElement(
          "tbody",
          null,
          (session.detail?.results || []).map((item, index) => React.createElement(
            "tr",
            { key: `${item.model_id || "model"}-${index}` },
            copy ? React.createElement(
              React.Fragment,
              null,
              React.createElement("td", { className: "mono" }, item.target_model_id || item.model_id),
              React.createElement("td", null, item.progress || item.status || "pending"),
              React.createElement("td", null, item.copied ? "yes" : "no"),
              React.createElement("td", null, item.overwritten_target ? "yes" : "no"),
              React.createElement("td", null, formatBytes(item.copied_bytes)),
              React.createElement("td", null, formatBytes(item.total_bytes)),
              React.createElement(
                "td",
                null,
                Number.isFinite(Number(item.progress_pct)) ? `${Number(item.progress_pct).toFixed(1)}%` : "\u2014"
              ),
              React.createElement(
                "td",
                { style: { color: item.error_message ? "var(--danger)" : void 0 } },
                item.error_message || "\u2014"
              )
            ) : React.createElement(
              React.Fragment,
              null,
              React.createElement("td", { className: "mono" }, item.target_model_id || item.model_id),
              React.createElement("td", null, item.source_model_id || item.src),
              React.createElement("td", null, item.backend_type || "\u2014"),
              React.createElement("td", null, item.progress || item.status || "queued"),
              React.createElement("td", null, item.duplicate ? "yes" : "no"),
              React.createElement("td", null, formatBytes(item.downloaded_bytes)),
              React.createElement("td", null, formatBytes(item.total_bytes)),
              React.createElement(
                "td",
                null,
                Number.isFinite(Number(item.progress_pct)) ? `${Number(item.progress_pct).toFixed(1)}%` : "\u2014"
              ),
              React.createElement("td", null, React.createElement(CompatibilityFailure, { item }))
            )
          ))
        )
      )
    )
  );
}
const DOWNLOAD_PHASES = {
  queued: "Queued",
  resolve: "Resolving the Hugging Face revision",
  check_space: "Checking model storage",
  transfer: "Downloading and verifying assigned files",
  verify: "Verifying the complete checkpoint",
  tag: "Recording the pipeline tag and task",
  published: "Published to the private pool"
};
function ModelPackDownload({ session, onRetry, onDismiss }) {
  if (!session) return null;
  const { detail, modelId, error } = session;
  const ranks = detail?.ranks || [];
  const progress = ranks.length ?
    `${detail.shards_completed} of ${ranks.length} ranks completed (ranks ${ranks.join(", ")})` : null;
  return React.createElement(
    "section",
    { className: "model-operations-console model-pack-download", "aria-label": "Model download" },
    React.createElement(
      "header",
      null,
      React.createElement(
        "div",
        null,
        React.createElement("strong", null, "Model download"),
        React.createElement("span", { className: "mono" }, detail?.target_model_id || modelId)
      ),
      (detail?.done || error && !detail) && React.createElement(
        "button",
        { className: "icon-btn", "aria-label": "Dismiss download", onClick: onDismiss },
        React.createElement(Icon, { name: "x" })
      )
    ),
    React.createElement(
      "div",
      { className: "model-pack-download-detail", role: detail?.status === "failed" || error ? "alert" : "status" },
      !detail?.done && !error && React.createElement("span", { className: "spin" }),
      React.createElement(
        "span",
        null,
        error || detail?.message ||
          (detail?.status === "paused" ? "Model download is paused." : detail?.status === "pausing" ? "Pausing the model download." : detail?.done && detail.status !== "succeeded" ? "Model download was interrupted." : DOWNLOAD_PHASES[detail?.phase || "queued"])
      ),
      progress && React.createElement("span", null, progress),
      error && detail && !detail.done && React.createElement(
        "button",
        { className: "btn btn-sm", onClick: onRetry },
        "Retry status"
      )
    )
  );
}
const percent = (done, total) => total > 0 ? Math.min(100, Math.max(0, done / total * 100)) : 0;
function packDownloadView(session) {
  const detail = session?.detail;
  if (!detail || detail.done && detail.status === "succeeded") return null;
  const [repository, revision] = String(detail.model_id || session.modelId || "").replace(/^HF:/, "").split("@");
  const ranks = detail.rank_progress || [];
  const done = ranks.reduce((sum, rank) => sum + (Number(rank.bytes_done) || 0), 0);
  const total = Number(detail.total_bytes) || ranks.reduce((sum, rank) => sum + (Number(rank.bytes_total) || 0), 0);
  const paused = detail.status === "paused";
  const phase = detail.phase || "queued";
  return {
    id: detail.target_model_id || `FLEX:PRI:${repository}${revision && revision !== "main" ? `@${revision}` : ""}`,
    requestId: detail.request_id,
    phase,
    paused,
    pausing: detail.status === "pausing",
    stopped: Boolean(detail.done),
    failed: Boolean(detail.done) && !paused,
    pausable: !["verify", "tag", "published"].includes(phase),
    message: detail.message,
    ranks,
    done,
    total,
    pct: ["verify", "tag"].includes(phase) ? 100 : percent(done, total)
  };
}
function downloadLabel(view) {
  if (view.paused) return "Paused";
  if (view.failed) return "Download interrupted";
  return view.pausing ? "Pausing" : DOWNLOAD_PHASES[view.phase];
}
function DownloadingRow({ view, selected, removing, canResume, onToggle, onPause, onResume, onDiscard }) {
  const state = removing ? ` is-deleting${removing.done ? " is-deleted" : ""}` : view.failed ? " is-download-failed" :
    view.stopped ? " is-download-paused" : " is-downloading";
  return React.createElement(
    "div",
    {
      className: `model-pool-row model-pack-row${state}${selected ? " is-selected" : ""}`,
      style: {
        "--model-download-progress": `${view.pct}%`,
        "--model-delete-progress": removing ? `${removing.done ? 100 : 75}%` : void 0
      }
    },
    React.createElement("span", { className: "model-download-fill", "aria-hidden": "true" }),
    removing && React.createElement("span", { className: "model-delete-fill", "aria-hidden": "true" }),
    React.createElement(
      "button",
      {
        type: "button",
        className: "model-pack-toggle",
        "aria-pressed": selected,
        "aria-label": `Download progress for ${view.id}`,
        onClick: onToggle
      },
      React.createElement(Icon, { name: view.stopped ? "pause" : "download" }),
      React.createElement(
        "span",
        { className: "model-pack-row-text" },
        React.createElement("strong", { className: "mono" }, view.id.replace(/^FLEX:PRI:/, "")),
        React.createElement(
          "span",
          { className: "mono" },
          downloadLabel(view),
          " \xB7 ",
          view.pct.toFixed(1),
          "% \xB7 ",
          formatBytes(view.done),
          " / ",
          formatBytes(view.total)
        )
      ),
      React.createElement(Icon, { name: "chevron-down", style: { transform: selected ? "rotate(180deg)" : void 0 } })
    ),
    view.stopped ? React.createElement(
      React.Fragment,
      null,
      React.createElement(
        "button",
        {
          type: "button",
          className: "btn btn-sm",
          "aria-label": `Resume download of ${view.id}`,
          disabled: !canResume || Boolean(removing),
          onClick: onResume
        },
        React.createElement(Icon, { name: "play" }),
        "Resume"
      ),
      React.createElement(
        "button",
        {
          type: "button",
          className: "icon-btn",
          "aria-label": `Delete unfinished download ${view.id}`,
          disabled: Boolean(removing),
          onClick: onDiscard
        },
        React.createElement(Icon, { name: "trash" })
      )
    ) : React.createElement(
      "button",
      {
        type: "button",
        className: "btn btn-sm",
        "aria-label": `Pause download of ${view.id}`,
        disabled: view.pausing || !view.pausable || !view.requestId,
        onClick: onPause
      },
      React.createElement(Icon, { name: "pause" }),
      view.pausing ? "Pausing" : "Pause"
    )
  );
}
function rankFileLabel(rank) {
  if (rank.file) return rank.file;
  return rank.done ? "No file needed downloading" : "Waiting for the first report";
}
function DownloadRanks({ view }) {
  return React.createElement("section", {
    className: "model-download-ranks",
    "aria-label": "FCS download progress"
  }, React.createElement(
    "header",
    null,
    React.createElement("strong", null, "Download progress by FCS"),
    React.createElement("span", { className: "mono" }, view.id),
    React.createElement("span", null, view.failed && view.message || downloadLabel(view))
  ), view.ranks.length === 0 ? React.createElement(
    "div",
    { className: "model-download-rank-empty" },
    "No FCS has started downloading yet."
  ) : view.ranks.map((rank) => {
    const filePct = percent(Number(rank.file_bytes) || 0, Number(rank.file_size) || 0);
    const label = `FCS rank ${rank.rank}`;
    return React.createElement(
      "div",
      { key: rank.rank, className: "model-download-rank", role: "group", "aria-label": label },
      React.createElement("strong", null, label),
      React.createElement(
        "span",
        { className: "mono model-download-rank-file", title: rank.file || void 0 },
        rankFileLabel(rank)
      ),
      React.createElement(
        "div",
        {
          className: "model-download-detail-track",
          role: "progressbar",
          "aria-label": `${label} current file`,
          "aria-valuemin": 0,
          "aria-valuemax": 100,
          "aria-valuenow": Math.round(filePct)
        },
        React.createElement("span", { style: { width: `${filePct}%` } })
      ),
      React.createElement(
        "span",
        { className: "mono" },
        filePct.toFixed(1),
        "% \xB7 ",
        formatBytes(rank.file_bytes),
        " / ",
        formatBytes(rank.file_size)
      ),
      React.createElement(
        "span",
        { className: "mono" },
        rank.files_done,
        " / ",
        rank.files_total,
        " files \xB7 ",
        formatBytes(rank.bytes_done),
        " / ",
        formatBytes(rank.bytes_total)
      ),
      rank.done ? React.createElement("span", { className: "chip chip-success" }, "Done") : React.createElement(
        "span",
        { className: "chip" },
        view.stopped ? "Stopped" : "Downloading"
      )
    );
  }));
}
const DELETE_DONE_HOLD_MS = 600;
function deleteFinished(detail) {
  const results = detail?.results || [];
  return Boolean(detail?.error_message) || results.length > 0 && Number(detail.deleted_count || 0) +
    Number(detail.failed_count || 0) >= results.length;
}
const IDLE_DOWNLOADS = Object.freeze({ session: null, items: [], active: false, removing: null, retry() {
}, dismiss() {
} });
const liveDownload = (detail) => Boolean(detail) && !detail.done;
function useModelDownload({ enabled, onRefresh }) {
  const [download, setDownload] = useShared("io.flexserv.model.download", null);
  const [stored, setStored] = useShared("io.flexserv.model.stored", []);
  const [removing, setRemoving] = useShared("io.flexserv.model.removing", null);
  const starting = React.useRef(false);
  const downloadId = enabled && !download?.detail?.done && !download?.error ? download?.detail?.request_id : null;
  const refreshRef = React.useRef(onRefresh);
  React.useEffect(() => {
    refreshRef.current = onRefresh;
  }, [onRefresh]);
  React.useEffect(() => {
    if (!downloadId) return void 0;
    const controller = new AbortController();
    let timer;
    const poll = async () => {
      try {
        const detail = await modelsApi.downloadStatus(downloadId, controller.signal);
        if (controller.signal.aborted) return;
        setDownload((current) => current?.detail?.request_id === downloadId ? { ...current, detail } : current);
        if (!detail.done) timer = setTimeout(poll, MODEL_OPERATION_POLL_INTERVAL_MS);
        else if (detail.status === "succeeded") void Promise.resolve(refreshRef.current?.()).catch(() => {
        });
      } catch (error) {
        if (!controller.signal.aborted) setDownload((current) => current?.detail?.request_id === downloadId ? {
          ...current,
          error: error.message
        } : current);
      }
    };
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [downloadId]);
  const sessionStopped = Boolean(download?.detail?.done);
  const [reloads, setReloads] = React.useState(0);
  React.useEffect(() => {
    if (!enabled) return void 0;
    const controller = new AbortController();
    modelsApi.downloads(controller.signal).then((list) => {
      if (controller.signal.aborted) return;
      const found = list?.downloads || [];
      setStored(found);
      const running = found.find(liveDownload);
      if (running) setDownload((current) => current ? current : {
        modelId: running.model_id,
        detail: running,
        error: null
      });
    }).catch(() => {
    });
    return () => controller.abort();
  }, [enabled, sessionStopped, reloads]);
  const active = Boolean(download && !download.detail?.done && (!download.error || download.detail));
  const start = async (model) => {
    if (active || starting.current) return;
    const id = model.repository_id || model.model_id;
    if (!id) return;
    const modelId = id.startsWith("HF:") ? id : `HF:${id}`;
    starting.current = true;
    setDownload({ modelId, detail: null, error: null });
    try {
      const detail = await modelsApi.startDownload(modelId, model.role);
      setDownload({ modelId, detail, error: null });
    } catch (error) {
      setDownload({ modelId, detail: null, error: error.message });
    } finally {
      starting.current = false;
    }
  };
  const adopt = (detail) => setDownload({ modelId: detail.model_id, detail, error: null });
  const sessionId = download?.detail?.request_id;
  const items = [
    ...download?.detail && download.detail.status !== "succeeded" ? [download] : [],
    ...stored.filter((detail) => detail.request_id !== sessionId && detail.model_id !== download?.detail?.model_id && !liveDownload(detail)).map((detail) => ({
      modelId: detail.model_id,
      detail,
      error: null
    }))
  ];
  return {
    session: download,
    items,
    active,
    removing,
    start: enabled && !active ? start : void 0,
    revision: download?.detail?.status === "succeeded" ? download.detail.request_id : void 0,
    retry: () => setDownload((current) => current ? { ...current, error: null } : current),
    dismiss: () => setDownload(null),
    /** Read the Gateway's unfinished downloads again. */
    reload: () => setReloads((count) => count + 1),
    /** Stop the running download's transfers; its files stay for a later resume. */
    pause: async (id) => {
      const detail = await modelsApi.pauseDownload(id);
      setDownload((current) => current?.detail?.request_id === id ? { ...current, detail } : current);
    },
    /** Continue a stopped download; it becomes the running one. */
    resume: async (id) => {
      if (!active) adopt(await modelsApi.resumeDownload(id));
    },
    /** Delete a stopped download and its partial files. */
    discard: async (id) => {
      setRemoving({ id, done: false });
      try {
        await modelsApi.discardDownload(id);
        setRemoving({ id, done: true });
        await new Promise((resolve) => {
          setTimeout(resolve, DELETE_DONE_HOLD_MS);
        });
        setStored((current) => current.filter((detail) => detail.request_id !== id));
        setDownload((current) => current?.detail?.request_id === id ? null : current);
      } finally {
        setRemoving(null);
      }
    }
  };
}
function ModelManagement({
  models = [],
  onDeployModel,
  onRefresh,
  notify,
  capabilities: advertisedCapabilities = {},
  downloads = IDLE_DOWNLOADS
}) {
  const { preferences } = useWorkbench();
  const rawCapabilities = {
    ...advertisedCapabilities,
    fetch: false,
    fetch_status: false,
    fetch_cancel: false,
    fetch_retry: false
  };
  const [search, setSearch] = React.useState("");
  const [infoModel, setInfoModel] = React.useState(null);
  const [busyModelId, setBusyModelId] = React.useState(null);
  const [dragging, setDragging] = React.useState(null);
  const [pipelineCatalog, setPipelineCatalog] = React.useState([]);
  const [fetchSession, setFetchSession] = React.useState(null);
  const [copySession, setCopySession] = React.useState(null);
  const [deletion, setDeletion] = React.useState(null);
  const [removedIds, setRemovedIds] = React.useState(() => /* @__PURE__ */ new Set());
  React.useEffect(() => {
    setRemovedIds((current) => current.size ? /* @__PURE__ */ new Set() : current);
  }, [models]);
  const [poolHeight, setPoolHeight] = React.useState(() => Math.min(
    900,
    Math.max(260, Number(preferences.get("poolHeight")) || 420)
  ));
  React.useEffect(() => {
    if (rawCapabilities.model_pipelines !== true) return void 0;
    const controller = new AbortController();
    modelsApi.pipelines(controller.signal).then((value) => setPipelineCatalog(value?.pipelines || [])).catch(() => {
    });
    return () => controller.abort();
  }, [rawCapabilities.model_pipelines]);
  React.useEffect(() => {
    if (!fetchSession?.polling || rawCapabilities.fetch_status !== true) return void 0;
    const controller = new AbortController();
    let active = true;
    let timer;
    let attempts = 0;
    let signature = fetchPhaseSignature(fetchSession.detail);
    const poll = async () => {
      try {
        const detail = await modelsApi.fetchStatus(fetchSession.requestId, controller.signal);
        if (!active) return;
        attempts += 1;
        const nextSignature = fetchPhaseSignature(detail);
        if (nextSignature !== signature) {
          signature = nextSignature;
          await onRefresh?.();
        }
        const terminal = transferTerminal(detail);
        const timedOut = attempts >= MODEL_OPERATION_MAX_POLLS;
        setFetchSession((current) => current?.requestId === fetchSession.requestId ? {
          ...current,
          detail,
          attempts,
          polling: !terminal && !timedOut,
          timedOut,
          actionMessage: terminal ? null : current.actionMessage
        } : current);
        if (!terminal && !timedOut) timer = setTimeout(poll, MODEL_OPERATION_POLL_INTERVAL_MS);
      } catch (error) {
        if (active && error.name !== "AbortError") {
          setFetchSession((current) => current?.requestId === fetchSession.requestId ? {
            ...current,
            polling: false,
            error: error.message
          } : current);
          await onRefresh?.();
        }
      }
    };
    timer = setTimeout(poll, MODEL_OPERATION_POLL_INTERVAL_MS);
    return () => {
      active = false;
      clearTimeout(timer);
      controller.abort();
    };
  }, [fetchSession?.requestId, rawCapabilities.fetch_status]);
  React.useEffect(() => {
    if (!copySession?.polling || rawCapabilities.copy_status !== true) return void 0;
    const controller = new AbortController();
    let active = true;
    let timer;
    let attempts = 0;
    const poll = async () => {
      try {
        const detail = await modelsApi.copyStatus(copySession.requestId, controller.signal);
        if (!active) return;
        attempts += 1;
        const terminal = transferTerminal(detail);
        const timedOut = attempts >= MODEL_OPERATION_MAX_POLLS;
        setCopySession((current) => current?.requestId === copySession.requestId ? {
          ...current,
          detail,
          attempts,
          polling: !terminal && !timedOut,
          timedOut
        } : current);
        if (terminal) {
          setBusyModelId(null);
          await onRefresh?.();
        } else if (timedOut) setBusyModelId(null);
        else if (!timedOut) timer = setTimeout(poll, MODEL_OPERATION_POLL_INTERVAL_MS);
      } catch (error) {
        if (active && error.name !== "AbortError") {
          setBusyModelId(null);
          setCopySession((current) => current?.requestId === copySession.requestId ? {
            ...current,
            polling: false,
            error: error.message
          } : current);
        }
      }
    };
    timer = setTimeout(poll, MODEL_OPERATION_POLL_INTERVAL_MS);
    return () => {
      active = false;
      clearTimeout(timer);
      controller.abort();
    };
  }, [copySession?.requestId, rawCapabilities.copy_status]);
  const repositoryBusy = Boolean(busyModelId || fetchSession?.polling || copySession?.polling || downloads.active);
  const packDownloads = (downloads.items || (downloads.session ? [downloads.session] : [])).map(packDownloadView).filter(Boolean);
  const sessionDownloadId = downloads.session?.detail?.request_id;
  const [openDownload, setOpenDownload] = React.useState(sessionDownloadId);
  React.useEffect(() => {
    if (sessionDownloadId) setOpenDownload(sessionDownloadId);
  }, [sessionDownloadId]);
  const openDownloadView = packDownloads.find((view) => view.requestId === openDownload);
  const downloadAction = async (action, view) => {
    if (action === "discard" && !await confirmAction(`Delete the unfinished download of ${view.id}? Its partial files are removed.`)) return;
    void Promise.resolve(downloads[action]?.(view.requestId)).catch((error) => notify?.(error.message, "error"));
  };
  const downloadRows = packDownloads.length > 0 && packDownloads.map((view) => React.createElement(
    DownloadingRow,
    {
      key: view.requestId || view.id,
      view,
      selected: view.requestId === openDownload,
      removing: downloads.removing?.id === view.requestId ? downloads.removing : null,
      canResume: !repositoryBusy,
      onToggle: () => setOpenDownload((open) => open === view.requestId ? null : view.requestId),
      onPause: () => downloadAction("pause", view),
      onResume: () => downloadAction("resume", view),
      onDiscard: () => downloadAction("discard", view)
    }
  ));
  const capabilities = repositoryBusy ? {
    ...rawCapabilities,
    copy: false,
    delete: false,
    cache_delete: false,
    rebuild: false,
    metadata_update: false,
    metadata_fix: false,
    metadata_refresh: false
  } : rawCapabilities;
  const publicModels = models.filter((model) => modelRepo(model) === PUBLIC_REPO && !removedIds.has(model.id));
  const privateModels = models.filter((model) => modelRepo(model) === PRIVATE_REPO && !removedIds.has(model.id));
  const privatePoolModels = privatePoolModelsWithDownloads(privateModels, fetchSession);
  const cacheModels = models.filter((model) => modelRepo(model) == null && !removedIds.has(model.id));
  React.useEffect(() => {
    setInfoModel((current) => {
      if (!current) return current;
      return [
        ...publicModels,
        ...privatePoolModels,
        ...cacheModels
      ].find((model) => model.id === current.id) || current;
    });
  }, [models, fetchSession?.detail, fetchSession?.error, fetchSession?.timedOut]);
  const [refreshing, setRefreshing] = React.useState(false);
  const refreshPools = async (event) => {
    event.preventDefault();
    setRefreshing(true);
    downloads.reload?.();
    try {
      await onRefresh?.();
    } catch (error) {
      notify?.(error.message, "error");
    } finally {
      setRefreshing(false);
    }
  };
  const rebuild = async () => {
    if (capabilities.rebuild !== true) return;
    try {
      await modelsApi.rebuild();
      notify?.("Model indexes rebuilt");
      await onRefresh?.();
    } catch (error) {
      notify?.(error.message, "error");
    }
  };
  const startCopy = async (targetRepo, transferred = null) => {
    const source = dragging || (transferred ? {
      repo: transferred.source_repo,
      model: models.find((model) => model.id === transferred.model_id) || { id: transferred.model_id }
    } : null);
    if (!source || source.repo === targetRepo) return;
    if (busyModelId) {
      notify?.("A model repository operation is already active.", "error");
      return;
    }
    if (capabilities.copy !== true) {
      notify?.(
        "Model copy is unavailable for the current credential or while another repository operation is active.",
        "error"
      );
      return;
    }
    if (source.repo === PRIVATE_REPO && targetRepo === PUBLIC_REPO && capabilities.promote !== true) {
      notify?.("Private-to-public promotion requires administrator permission.", "error");
      return;
    }
    if (hasExactPlacement(models, source.model.id, targetRepo)) {
      notify?.("That exact repository or artifact already exists in the target pool.", "error");
      setDragging(null);
      return;
    }
    if (!await confirmAction(`Copy ${source.model.id} to ${targetRepo === PRIVATE_REPO ? "private" : "public"} storage?`)) {
      setDragging(null);
      return;
    }
    setBusyModelId(source.model.id);
    try {
      const payload = await modelsApi.copy({
        source_repo: source.repo,
        target_repo: targetRepo,
        model_ids: [source.model.id],
        overwrite: false
      });
      if (!payload?.request_id) throw new Error("Copy request was accepted without a request ID.");
      setCopySession({
        requestId: payload.request_id,
        detail: payload,
        attempts: 0,
        polling: rawCapabilities.copy_status === true,
        timedOut: false,
        error: null
      });
      if (rawCapabilities.copy_status !== true) setBusyModelId(null);
      notify?.(`Copy started \xB7 ${payload.request_id}`);
    } catch (error) {
      setBusyModelId(null);
      notify?.(error.message, "error");
    } finally {
      setDragging(null);
    }
  };
  const deleteModel = async (model) => {
    const repo = modelRepo(model);
    const cached = cachedModel(model);
    if (model.live_backends?.length || (repo ? capabilities.delete !== true : !cached || capabilities.cache_delete !== true)) return;
    const question = cached ?
      `Delete ${model.id} from the Hugging Face cache? Every cached revision of it is removed. This cannot be undone.` :
        `Delete ${model.id}? This cannot be undone.`;
    if (!await confirmAction(question)) return;
    setBusyModelId(model.id);
    setDeletion({ id: model.id, done: false });
    try {
      if (cached) await modelsApi.removeCached(model.id);
      else {
        let detail = await modelsApi.remove({ repo, model_ids: [model.id] });
        for (let polls = 0; !deleteFinished(detail) && detail?.request_id && polls < MODEL_OPERATION_MAX_POLLS; polls += 1) {
          detail = await modelsApi.removeStatus(detail.request_id);
          if (!deleteFinished(detail)) await new Promise((resolve) => setTimeout(
            resolve,
            MODEL_OPERATION_POLL_INTERVAL_MS
          ));
        }
        const failure = detail?.error_message ||
          (detail?.results || []).map((item) => item.error_message).find(Boolean);
        if (failure || Number(detail?.failed_count) > 0 || !deleteFinished(detail)) throw new Error(failure || "The model was not deleted.");
      }
      setDeletion({ id: model.id, done: true });
      await new Promise((resolve) => setTimeout(resolve, DELETE_DONE_HOLD_MS));
      setRemovedIds((current) => new Set(current).add(model.id));
      await onRefresh?.();
      notify?.(`Deleted ${model.id}`);
    } catch (error) {
      notify?.(error.message, "error");
    } finally {
      setDeletion(null);
      setBusyModelId(null);
    }
  };
  const mutateMetadata = async (kind, model, fields = {}) => {
    if (modelRepo(model) !== PRIVATE_REPO || capabilities[`metadata_${kind}`] !== true) return;
    setBusyModelId(model.id);
    try {
      const payload = { repo: PRIVATE_REPO, model_id: model.id, ...fields };
      const result = kind === "update" ? await modelsApi.updateMetadata(payload) : kind === "fix" ?
        await modelsApi.fixMetadata(payload) : await modelsApi.refreshMetadata(payload);
      setInfoModel((current) => current?.id === model.id ? {
        ...current,
        pipeline_tag: result.pipeline_tag ?? null,
        task_type: result.task_type ?? null,
        task_variant: result.task_variant ?? null,
        task_source: result.task_source ?? null,
        task_resolution_reason: result.task_resolution_reason || current.task_resolution_reason
      } : current);
      notify?.(result.message || `Metadata ${kind} complete`);
      await onRefresh?.();
    } catch (error) {
      notify?.(error.message, "error");
    } finally {
      setBusyModelId(null);
    }
  };
  const dragStart = (event, model) => {
    const repo = modelRepo(model);
    const payload = modelTransferPayload(model);
    if (busyModelId || !repo || !payload || capabilities.copy !== true) {
      event.preventDefault();
      return;
    }
    event.dataTransfer.effectAllowed = "copy";
    event.dataTransfer.setData(MODEL_TRANSFER_TYPE, JSON.stringify(payload));
    event.dataTransfer.setData("text/plain", model.id);
    setDragging({ model, repo });
  };
  const operationStarted = ({ kind, operation_id: requestId, detail }) => {
    if (kind === "fetch" && requestId) {
      setFetchSession({
        requestId,
        detail,
        attempts: 0,
        polling: rawCapabilities.fetch_status === true,
        timedOut: false,
        error: null
      });
      return;
    }
    notify?.(`${kind} accepted${detail?.request_id ? ` \xB7 ${detail.request_id}` : ""}`);
  };
  const cancelFetch = async () => {
    if (!fetchSession?.requestId || rawCapabilities.fetch_cancel !== true) return;
    try {
      const action = await modelsApi.cancelFetch(fetchSession.requestId);
      setFetchSession((current) => current ? {
        ...current,
        polling: true,
        error: null,
        actionMessage: action?.message || "Cancellation requested."
      } : current);
    } catch (error) {
      notify?.(error.message, "error");
    }
  };
  const retryFetch = async () => {
    if (!fetchSession?.requestId || rawCapabilities.fetch_retry !== true) return;
    try {
      const detail = await modelsApi.retryFetch(fetchSession.requestId);
      const requestId = detail?.request_id || fetchSession.requestId;
      setFetchSession({
        requestId,
        detail,
        attempts: 0,
        polling: rawCapabilities.fetch_status === true,
        timedOut: false,
        error: null
      });
    } catch (error) {
      notify?.(error.message, "error");
    }
  };
  const beginResize = (event) => {
    if (globalThis.matchMedia?.("(max-width: 760px)").matches) return;
    const startY = event.clientY;
    const start = poolHeight;
    const move = (next) => setPoolHeight(Math.min(
      Math.max(260, start + next.clientY - startY),
      Math.max(260, page.innerHeight - 360)
    ));
    const up = () => {
      page.removeEventListener("pointermove", move);
      page.removeEventListener("pointerup", up);
    };
    page.addEventListener("pointermove", move);
    page.addEventListener("pointerup", up);
  };
  React.useEffect(() => {
    preferences.set("poolHeight", poolHeight);
  }, [poolHeight]);
  return React.createElement(
    "div",
    { className: "sky-bg model-workspace" },
    React.createElement(
      ModelPackDownload,
      { session: downloads.session, onRetry: downloads.retry, onDismiss: downloads.dismiss }
    ),
    copySession && React.createElement(
      "div",
      { className: "model-transfer-region" },
      React.createElement(TransferStatusCard, { kind: "copy", session: copySession, capabilities: rawCapabilities })
    ),
    React.createElement(
      "details",
      { className: "downloaded-models", open: true },
      React.createElement(
        "summary",
        null,
        React.createElement(
          "div",
          null,
          React.createElement("strong", null, "Downloaded models"),
          React.createElement("span", null, "Public/private pools, copy, metadata, and local artifact tools")
        ),
        React.createElement(
          "button",
          {
            type: "button",
            className: "icon-btn",
            "aria-label": "Refresh downloaded models",
            title: "Refresh downloaded models",
            disabled: refreshing,
            onClick: refreshPools
          },
          refreshing ? React.createElement("span", { className: "spin" }) : React.createElement(
            Icon,
            { name: "refresh" }
          )
        ),
        React.createElement("span", { className: "chip" }, publicModels.length + privateModels.length, " repositories")
      ),
      React.createElement(
        "div",
        { className: "downloaded-model-toolbar" },
        React.createElement(
          "div",
          { style: { position: "relative", flex: 1, maxWidth: 420 } },
          React.createElement(Icon, { name: "search", size: 13, style: { position: "absolute", left: 9, top: 8 } }),
          React.createElement(
            "input",
            {
              className: "fp-input",
              style: { paddingLeft: 29 },
              placeholder: "Search downloaded repositories and artifacts\u2026",
              value: search,
              onChange: (event) => setSearch(event.target.value)
            }
          )
        ),
        React.createElement(
          "button",
          { className: "btn btn-sm", disabled: capabilities.rebuild !== true, onClick: rebuild },
          React.createElement(Icon, { name: "refresh" }),
          "Rescan indexes"
        )
      ),
      React.createElement(
        "div",
        { className: "model-controls-scroll" },
        React.createElement(
          FetchPanel,
          { onToast: notify, capabilities, repositoryBusy, onOperationStarted: operationStarted }
        )
      ),
      React.createElement(
        "section",
        { className: "model-pools-region", style: { height: poolHeight } },
        React.createElement(
          "div",
          { className: "model-pools-grid" },
          React.createElement(
            Pool,
            {
              kind: "public",
              models: publicModels,
              title: "Public pool",
              subtitle: "Shared managed repositories",
              icon: "globe",
              search,
              onDeploy: onDeployModel,
              onInfo: setInfoModel,
              onDelete: deleteModel,
              busyModelId,
              deletion,
              capabilities,
              dragging,
              onDragStart: dragStart,
              onDragEnd: () => setDragging(null),
              onDrop: startCopy
            }
          ),
          React.createElement(
            Pool,
            {
              kind: "private",
              models: privatePoolModels,
              title: "Private pool",
              subtitle: "Private managed repositories",
              icon: "zap",
              search,
              leading: downloadRows || null,
              onDeploy: onDeployModel,
              onInfo: setInfoModel,
              onDelete: deleteModel,
              onCancelDownload: cancelFetch,
              onRetryDownload: retryFetch,
              busyModelId,
              deletion,
              capabilities,
              dragging,
              onDragStart: dragStart,
              onDragEnd: () => setDragging(null),
              onDrop: startCopy
            }
          )
        ),
        cacheModels.length > 0 && React.createElement(
          "section",
          { className: "model-cache-pool" },
          React.createElement("strong", null, "Hugging Face cache and backend-only records"),
          React.createElement(
            "div",
            null,
            "Deployable when resolvable. Deleting a cache row removes that repository from the Hugging Face cache."
          ),
          React.createElement(
            "div",
            null,
            cacheModels.map((model) => React.createElement(
              ModelRow,
              {
                key: model.id,
                model,
                isDeployed: Boolean(model.live_backends?.length),
                busy: busyModelId === model.id,
                deletion: deletion?.id === model.id ? deletion : null,
                onDeploy: onDeployModel,
                onInfo: setInfoModel,
                onDelete: deleteModel,
                capabilities
              }
            ))
          )
        ),
        openDownloadView && React.createElement(DownloadRanks, { view: openDownloadView })
      ),
      React.createElement(
        "div",
        {
          className: "model-workspace-divider",
          role: "separator",
          "aria-orientation": "horizontal",
          "aria-label": "Resize model pools",
          onPointerDown: beginResize
        }
      )
    ),
    React.createElement(
      ModelInfoModal,
      {
        open: Boolean(infoModel),
        model: infoModel,
        busy: busyModelId === infoModel?.id,
        onDelete: deleteModel,
        onMetadata: mutateMetadata,
        capabilities,
        pipelineCatalog,
        onClose: () => setInfoModel(null)
      }
    )
  );
}
function makePools(models = []) {
  return {
    public: models.filter((model) => modelRepo(model) === PUBLIC_REPO).map((model) => model.id),
    private: models.filter((model) => modelRepo(model) === PRIVATE_REPO).map((model) => model.id),
    cache: models.filter((model) => modelRepo(model) == null).map((model) => model.id)
  };
}
export {
  InfoCell,
  MODEL_TRANSFER_TYPE,
  ModelInfoModal,
  ModelManagement,
  ModelRow,
  PRIVATE_REPO,
  PUBLIC_REPO,
  Pool,
  TransferStatusCard,
  makePools,
  modelRepo,
  modelTransferPayload,
  packDownloadView,
  privatePoolModelsWithDownloads,
  readModelTransfer,
  taskForPipeline,
  useModelDownload
};
