// Generated from FlexServ newui/src/ui/model-catalog.jsx by newui/scripts/pack-screens.mjs.
// Change the source there and run the script again.
import React from "react";
import { Icon } from "@flexserv/workbench";
import { modelsApi } from "@flexserv/workbench";
import { AUXILIARY_ROLES } from "@flexserv/workbench";
import {
  catalogErrorDetail,
  catalogRequest,
  catalogStateFromLocation,
  normalizeCatalogPage,
  normalizeCatalogTaxonomy,
  reconcileCatalogState,
  writeCatalogLocation
} from "../domain/model-catalog.js";
function list(value) {
  return Array.isArray(value) ? value : [];
}
function first(...values) {
  return values.find((value) => value != null && value !== "") ?? null;
}
function label(value) {
  return String(value || "unavailable").replaceAll("_", " ");
}
function formatCount(value) {
  const count = Number(value);
  if (!Number.isFinite(count)) return "unavailable";
  return new Intl.NumberFormat(
    void 0,
    { notation: count >= 1e4 ? "compact" : "standard", maximumFractionDigits: 1 }
  ).format(count);
}
function formatBytes(value) {
  const bytes = Number(value);
  if (!Number.isFinite(bytes) || bytes <= 0) return "unavailable";
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KiB`;
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(1)} MiB`;
  return `${(bytes / 1024 ** 3).toFixed(2)} GiB`;
}
function backendId(entry) {
  return String(typeof entry === "string" ? entry : entry?.backend_type || entry?.id || entry?.backend || "").toLowerCase();
}
function backendName(entry) {
  const id = backendId(entry);
  if (id === "native") return "Native Backend";
  if (id === "vllm") return "vLLM";
  if (id === "sglang") return "SGLang";
  if (id === "transformers") return "Transformers";
  return typeof entry === "string" ? entry : entry?.label || entry?.backend_type || entry?.id || "unavailable";
}
function capabilityLabel(entry, value) {
  const status = typeof entry === "object" ? String(entry?.status || "").toLowerCase() : "";
  return status && status !== "supported" && status !== "verified" ? `${value} \xB7 ${label(status)}` : value;
}
function supportedBackends(model, variant) {
  const rows = list(model.backend_capabilities ?? model.supported_backends ?? model.backend_support ?? variant?.backend_candidates);
  return rows.filter((entry) => typeof entry === "string" || entry?.supported !== false && entry?.compatible !== false && ![
    "unsupported",
    "incompatible",
    "unavailable"
  ].includes(String(entry?.status || "").toLowerCase()));
}
function supportedApis(model, variant) {
  return list(model.supported_apis ?? model.api_capabilities ?? variant?.api_capabilities).filter((entry) => typeof entry === "string" || ![
    "unsupported",
    "incompatible",
    "unavailable"
  ].includes(String(entry?.status || "").toLowerCase())).map((entry) => ({
    path: typeof entry === "string" ? entry : entry.path,
    source: entry
  })).filter((entry) => Boolean(entry.path));
}
function CatalogError({ error, onDismiss }) {
  if (!error) return null;
  const prefix = error.backend_type === "Model Catalog" ? "Model Catalog" :
    `${backendName(error.backend_type)}: model is incompatible`;
  return React.createElement(
    "div",
    { className: "catalog-error", role: "alert" },
    React.createElement(
      "div",
      null,
      React.createElement("strong", null, prefix, ": ", error.reason),
      error.suggested_action && React.createElement("p", null, error.suggested_action),
      React.createElement(
        "div",
        { className: "catalog-error-context" },
        [error.runtime, error.repository_id, error.artifact].filter(Boolean).join(" \xB7 ")
      ),
      React.createElement(
        "details",
        null,
        React.createElement("summary", null, "View details"),
        React.createElement("pre", { className: "raw-json" }, JSON.stringify(error.details || {}, null, 2))
      )
    ),
    onDismiss && React.createElement(
      "button",
      { className: "icon-btn", "aria-label": "Dismiss catalog error", onClick: onDismiss },
      React.createElement(Icon, { name: "x" })
    )
  );
}
function CatalogCheckpointRow({ model, family, variant, capabilities, onDownload, onQuantizations, onRecipe }) {
  const repositoryId = model.repository_id || model.model_id || model.id;
  const backends = supportedBackends(model, variant);
  const apis = supportedApis(model, variant);
  const evidence = list(model.official_evidence ?? model.officialEvidence);
  const downloadState = String(model.download_state?.status || model.download_state || "not_downloaded").toLowerCase();
  const downloadable = Boolean(onDownload && repositoryId && model.downloadable !== false && downloadState !== "ready");
  const recipes = Object.entries(model.engine_recipes || {}).filter(([
    engine,
    id
  ]) => ["vllm", "sglang"].includes(engine) && id);
  const downloadTitle = model.downloadable === false ? model.download_unavailable_reason ||
    "This checkpoint cannot be downloaded." : downloadable ? "Download this checkpoint through FCS." :
      "Use an approved FCS workflow for model transfer.";
  return React.createElement(
    "article",
    { className: "catalog-checkpoint-row", "data-task-type": model.task_type },
    React.createElement(
      "div",
      { className: "catalog-checkpoint-identity" },
      React.createElement("strong", { className: "mono" }, repositoryId),
      React.createElement(
        "div",
        { className: "catalog-checkpoint-badges" },
        React.createElement(
          "span",
          { className: "chip chip-success", title: evidence.join(", ") },
          React.createElement(Icon, { name: "check", size: 11 }),
          "Official"
        ),
        React.createElement("span", { className: "chip" }, label(model.relationship || "checkpoint")),
        model.gated && React.createElement("span", { className: "chip catalog-chip-warn" }, "gated")
      ),
      React.createElement(
        "p",
        null,
        model.publisher || family.publisher || "publisher unavailable",
        " \xB7 ",
        family.label,
        " \xB7 ",
        label(model.task_type),
        " / ",
        label(model.task_variant)
      ),
      React.createElement(
        "p",
        null,
        model.license || "license unavailable",
        " \xB7 updated ",
        first(model.last_updated, model.last_update) || "unavailable"
      ),
      onRecipe && recipes.length > 0 && React.createElement(
        "div",
        { className: "catalog-checkpoint-badges", "aria-label": "Engine recipes" },
        recipes.map(([engine, id]) => React.createElement(
          "button",
          { className: "btn btn-sm", key: engine, onClick: () => onRecipe(engine, id) },
          backendName(engine),
          " recipe"
        ))
      ),
      React.createElement(
        "details",
        { className: "catalog-capability-details" },
        React.createElement("summary", null, "Compatibility and APIs"),
        React.createElement(
          "div",
          { className: "catalog-capability-row" },
          React.createElement("span", { className: "label" }, "Backends"),
          backends.length ? backends.map((backend) => React.createElement(
            "span",
            { className: "chip", key: backendId(backend) },
            capabilityLabel(backend, backendName(backend))
          )) : React.createElement("span", { className: "catalog-muted" }, "No validated backend")
        ),
        React.createElement(
          "div",
          { className: "catalog-capability-row" },
          React.createElement("span", { className: "label" }, "APIs"),
          apis.length ? apis.map((api) => React.createElement(
            "span",
            { className: "chip mono", key: api.path },
            capabilityLabel(api.source, api.path)
          )) : React.createElement("span", { className: "catalog-muted" }, "No validated API")
        )
      )
    ),
    React.createElement(
      "dl",
      { className: "catalog-checkpoint-traffic" },
      React.createElement(
        "div",
        null,
        React.createElement("dt", null, "Downloads"),
        React.createElement("dd", null, React.createElement(Icon, { name: "download" }), formatCount(model.downloads))
      ),
      React.createElement(
        "div",
        null,
        React.createElement("dt", null, "Likes"),
        React.createElement("dd", null, "\u2606 ", formatCount(model.likes))
      )
    ),
    React.createElement(
      "dl",
      { className: "catalog-checkpoint-specs" },
      React.createElement(
        "div",
        null,
        React.createElement("dt", null, "Parameters"),
        React.createElement(
          "dd",
          null,
          first(
            model.parameter_count_label,
            model.parameters
          ) || (Number.isFinite(Number(model.parameter_count)) ? formatCount(model.parameter_count) : "unavailable")
        )
      ),
      React.createElement(
        "div",
        null,
        React.createElement("dt", null, "Total size"),
        React.createElement(
          "dd",
          null,
          formatBytes(first(
            model.total_size_bytes,
            model.totalSizeBytes,
            model.used_storage,
            model.usedStorage,
            model.size_bytes,
            model.sizeBytes
          ))
        )
      ),
      React.createElement(
        "div",
        null,
        React.createElement("dt", null, "Architecture"),
        React.createElement("dd", null, first(model.architecture, model.model_architecture) || "unavailable")
      ),
      React.createElement(
        "div",
        null,
        React.createElement("dt", null, "Modalities"),
        React.createElement("dd", null, list(model.modalities).join(" \xB7 ") || "unavailable")
      )
    ),
    React.createElement(
      "div",
      { className: "catalog-checkpoint-actions" },
      React.createElement(
        "span",
        { className: `chip ${downloadState === "ready" ? "chip-success" : ""}` },
        label(downloadState)
      ),
      React.createElement(
        "button",
        {
          className: "btn btn-primary",
          disabled: !downloadable,
          title: downloadTitle,
          onClick: () => onDownload?.(model)
        },
        React.createElement(Icon, { name: "download" }),
        downloadState === "ready" ? "Downloaded" : "Download"
      ),
      React.createElement(
        "button",
        { className: "btn", disabled: !backends.length, onClick: () => onQuantizations(model, family, backends) },
        React.createElement(Icon, { name: "package" }),
        "Variants"
      )
    )
  );
}
const VARIANT_ENGINES = [
  {
    engine: "vllm",
    title: "vLLM recipe variants",
    auxiliary: "vLLM recipe auxiliary models",
    none: "The vLLM pack has no recipe for this model.",
    empty: "The vLLM recipe names no quantized variant of this model."
  },
  {
    engine: "sglang",
    title: "SGLang cookbook variants",
    auxiliary: "SGLang cookbook auxiliary models",
    none: "The SGLang cookbook has no entry for this model.",
    empty: "The SGLang cookbook names no quantized variant of this model."
  }
];
function recipeVariants(detail, baseId) {
  const seen = /* @__PURE__ */ new Set([String(baseId || "").toLowerCase()]);
  return list(detail?.model?.recipes).flatMap((recipe) => list(recipe.variants)).filter((variant) => {
    const id = String(variant?.model_id || "").toLowerCase();
    if (!id || seen.has(id)) return false;
    seen.add(id);
    return true;
  });
}
function recipeAuxiliary(detail) {
  const seen = /* @__PURE__ */ new Set();
  return list(detail?.model?.recipes).flatMap((recipe) => list(recipe.auxiliary)).filter((model) => {
    const key = `${model?.role}:${String(model?.model_id || "").toLowerCase()}`;
    if (!model?.model_id || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
function VariantList({ entry, state, onDownload }) {
  return React.createElement(
    "section",
    { className: "catalog-quant-step", "aria-label": entry.title },
    React.createElement(
      "header",
      null,
      React.createElement("strong", null, entry.title),
      state.variants?.length > 0 && React.createElement("span", { className: "chip" }, state.variants.length)
    ),
    state.loading && React.createElement(
      "div",
      { className: "catalog-loading" },
      React.createElement("span", { className: "spin" }),
      "Reading the engine pack\u2026"
    ),
    state.error && React.createElement("div", { className: "catalog-empty", role: "alert" }, state.error),
    state.missing && React.createElement("div", { className: "catalog-empty" }, entry.none),
    state.variants && !state.variants.length && React.createElement("div", { className: "catalog-empty" }, entry.empty),
    state.variants?.length > 0 && React.createElement(
      "div",
      { className: "catalog-quant-variants" },
      state.variants.map((variant) => React.createElement(
        "article",
        { key: variant.model_id },
        React.createElement(
          "div",
          null,
          React.createElement("strong", { className: "mono" }, variant.model_id),
          React.createElement(
            "span",
            { className: "catalog-checkpoint-badges" },
            variant.label && React.createElement("span", { className: "chip" }, variant.label),
            variant.precision && React.createElement("span", { className: "chip chip-success" }, variant.precision),
            list(variant.supported_hardware).map((hardware) => React.createElement(
              "span",
              { className: "chip", key: hardware },
              hardware
            )),
            variant.min_engine_version && React.createElement(
              "span",
              { className: "chip" },
              backendName(entry.engine),
              " \u2265 ",
              variant.min_engine_version
            )
          )
        ),
        React.createElement(
          "button",
          {
            className: "btn btn-sm btn-primary",
            "aria-label": `Download ${variant.model_id}`,
            disabled: !onDownload,
            title: onDownload ? "Download this repository through FCS." :
              "Downloads are unavailable or one is running.",
            onClick: () => onDownload({ repository_id: variant.model_id })
          },
          React.createElement(Icon, { name: "download" }),
          "Download"
        )
      ))
    ),
    state.auxiliary?.length > 0 && React.createElement(
      "section",
      { className: "catalog-quant-auxiliary", "aria-label": entry.auxiliary },
      React.createElement(
        "header",
        null,
        React.createElement("strong", null, "Auxiliary models"),
        React.createElement("span", { className: "chip" }, state.auxiliary.length),
        React.createElement("small", null, "Needed besides the model for speculative decoding or LoRA.")
      ),
      React.createElement(
        "div",
        { className: "catalog-quant-variants" },
        state.auxiliary.map((model) => React.createElement(
          "article",
          { key: `${model.role}:${model.model_id}` },
          React.createElement(
            "div",
            null,
            React.createElement("strong", { className: "mono" }, model.model_id),
            React.createElement(
              "span",
              { className: "catalog-checkpoint-badges" },
              React.createElement(
                "span",
                { className: "chip catalog-chip-engine" },
                AUXILIARY_ROLES[model.role] || model.role
              )
            )
          ),
          React.createElement(
            "button",
            {
              className: "btn btn-sm btn-primary",
              "aria-label": `Download ${model.model_id}`,
              disabled: !onDownload,
              title: onDownload ? "Download this repository through FCS." :
                "Downloads are unavailable or one is running.",
              onClick: () => onDownload({ repository_id: model.model_id, role: model.role })
            },
            React.createElement(Icon, { name: "download" }),
            "Download"
          )
        ))
      )
    )
  );
}
function QuantizationView({ selection, onDownload }) {
  const source = selection?.model;
  const sourceId = String(source?.repository_id || source?.model_id || source?.id || "").replace(/^HF:/, "");
  const recipeIds = source?.engine_recipes;
  const [lists, setLists] = React.useState({});
  React.useEffect(() => {
    if (!sourceId) return void 0;
    const controller = new AbortController();
    setLists(Object.fromEntries(VARIANT_ENGINES.map(({ engine }) => [engine, { loading: true }])));
    for (const { engine } of VARIANT_ENGINES) {
      modelsApi.engineRecipe(engine, { model: recipeIds?.[engine] || sourceId }, controller.signal).then((detail) => ({
        variants: recipeVariants(detail, sourceId),
        auxiliary: recipeAuxiliary(detail)
      })).catch((error) => error.status === 404 ? { missing: true } : { error: error.message }).then((state) => {
        if (!controller.signal.aborted) setLists((current) => ({ ...current, [engine]: state }));
      });
    }
    return () => controller.abort();
  }, [sourceId, recipeIds?.vllm, recipeIds?.sglang]);
  return React.createElement(
    "section",
    { className: "sky-bg catalog-quant-view", "aria-label": `Quantized variants of ${sourceId || "model"}` },
    React.createElement(
      "header",
      { className: "catalog-quant-heading" },
      React.createElement(
        "div",
        null,
        React.createElement("h2", null, "Quantized variants of ", sourceId || "model"),
        React.createElement(
          "p",
          null,
          "The variant and auxiliary repositories the vLLM recipe and the SGLang cookbook name for this model. Each downloads whole."
        )
      )
    ),
    React.createElement(
      "div",
      { className: "catalog-quant-dialog" },
      React.createElement(
        "section",
        { className: "catalog-quant-source" },
        React.createElement(
          "span",
          { className: "catalog-family-mark" },
          String(selection?.family?.label || "M").slice(0, 2).toUpperCase()
        ),
        React.createElement(
          "div",
          null,
          React.createElement("strong", { className: "mono" }, sourceId),
          React.createElement(
            "span",
            null,
            React.createElement("span", { className: "chip" }, label(source?.relationship)),
            React.createElement(
              "span",
              { className: "chip" },
              label(source?.task_type),
              " / ",
              label(source?.task_variant)
            )
          )
        )
      ),
      VARIANT_ENGINES.map((entry) => React.createElement(
        VariantList,
        { key: entry.engine, entry, state: lists[entry.engine] || {}, onDownload }
      ))
    )
  );
}
function CatalogFilters({ state, available, variant, onChange }) {
  const backendOptions = list(available.backends ?? variant?.backend_candidates);
  const publishers = list(available.publishers);
  const licenses = list(available.licenses);
  const sizes = list(available.sizes ?? available.model_sizes);
  const sizeOptions = sizes.length ? sizes : ["small", "medium", "large", "xlarge"];
  return React.createElement(
    "div",
    { className: "catalog-filters", "aria-label": "Model catalog filters" },
    React.createElement(
      "label",
      null,
      React.createElement("span", null, "Sort"),
      React.createElement(
        "select",
        { className: "fp-input", value: state.sort, onChange: (event) => onChange("sort", event.target.value) },
        React.createElement("option", { value: "most_downloaded" }, "Most Downloaded"),
        React.createElement("option", { value: "most_liked" }, "Most Liked"),
        React.createElement("option", { value: "recently_updated" }, "Recently Updated")
      )
    ),
    React.createElement(
      "label",
      null,
      React.createElement("span", null, "Size"),
      React.createElement(
        "select",
        { className: "fp-input", value: state.size, onChange: (event) => onChange("size", event.target.value) },
        React.createElement("option", { value: "" }, "Any size"),
        sizeOptions.map((value) => React.createElement(
          "option",
          { key: String(value), value: typeof value === "string" ? value : value.id },
          typeof value === "string" ? label(value) : value.label
        ))
      )
    ),
    React.createElement(
      "label",
      null,
      React.createElement("span", null, "License"),
      licenses.length ? React.createElement(
        "select",
        { className: "fp-input", value: state.license, onChange: (event) => onChange("license", event.target.value) },
        React.createElement("option", { value: "" }, "Any license"),
        licenses.map((value) => React.createElement("option", { key: String(value) }, String(value)))
      ) : React.createElement(
        "input",
        {
          className: "fp-input",
          "aria-label": "License filter",
          value: state.license,
          onChange: (event) => onChange("license", event.target.value),
          placeholder: "Any license"
        }
      )
    ),
    React.createElement(
      "label",
      null,
      React.createElement("span", null, "Gating"),
      React.createElement(
        "select",
        { className: "fp-input", value: state.gated, onChange: (event) => onChange("gated", event.target.value) },
        React.createElement("option", { value: "" }, "Any"),
        React.createElement("option", { value: "false" }, "Not gated"),
        React.createElement("option", { value: "true" }, "Gated")
      )
    ),
    React.createElement(
      "label",
      null,
      React.createElement("span", null, "Backend"),
      React.createElement(
        "select",
        {
          className: "fp-input",
          value: state.backendType,
          onChange: (event) => onChange("backendType", event.target.value)
        },
        React.createElement("option", { value: "" }, "Any validated backend"),
        backendOptions.map((value) => React.createElement(
          "option",
          { key: backendId(value), value: backendId(value) },
          backendName(value)
        ))
      )
    ),
    React.createElement(
      "label",
      null,
      React.createElement("span", null, "Publisher"),
      publishers.length ? React.createElement(
        "select",
        {
          className: "fp-input",
          value: state.publisher,
          onChange: (event) => onChange("publisher", event.target.value)
        },
        React.createElement("option", { value: "" }, "Any trusted publisher"),
        publishers.map((value) => React.createElement("option", { key: String(value) }, String(value)))
      ) : React.createElement(
        "input",
        {
          className: "fp-input",
          "aria-label": "Publisher filter",
          value: state.publisher,
          onChange: (event) => onChange("publisher", event.target.value),
          placeholder: "Trusted publisher"
        }
      )
    ),
    React.createElement(
      "label",
      {
        className: "catalog-official-toggle",
        title: "The primary catalog contains only evidence-backed official repositories."
      },
      React.createElement("input", { type: "checkbox", checked: true, disabled: true }),
      "Official only"
    )
  );
}
const waitingForRank = (error) => ["fcs_rank_unavailable", "fcs_pack_read_unavailable"].includes(error?.code);
const EMPTY_TAXONOMY = [];
function useModelCatalog({ capabilities, rankKey, downloadRevision, refreshRevision }) {
  const [catalog, setCatalog] = React.useState(null);
  const [catalogReload, setCatalogReload] = React.useState(0);
  const taxonomy = catalog?.taxonomy ?? EMPTY_TAXONOMY;
  const [state, setState] = React.useState(() => catalogStateFromLocation());
  const [page, setPage] = React.useState(() => normalizeCatalogPage({}));
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState(null);
  const [waiting, setWaiting] = React.useState(false);
  const [familyInput, setFamilyInput] = React.useState(() => state.familyPrefix || "");
  React.useEffect(() => {
    if (capabilities.catalog_taxonomy !== true) return void 0;
    const controller = new AbortController();
    let timer;
    setCatalog(null);
    setPage(normalizeCatalogPage({}));
    setError(null);
    setLoading(false);
    const fetchTaxonomy = () => modelsApi.catalogTaxonomy(controller.signal).then((payload) => {
      if (controller.signal.aborted) return;
      const next = normalizeCatalogTaxonomy(payload);
      setWaiting(false);
      setCatalog({ taxonomy: next, digest: payload?.pack_digest, rankKey });
      setState((current) => reconcileCatalogState(next, current));
    }).catch((next) => {
      if (controller.signal.aborted) return;
      if (waitingForRank(next)) {
        setWaiting(true);
        timer = setTimeout(fetchTaxonomy, 3e3);
      } else {
        setWaiting(false);
        setError(catalogErrorDetail(next));
      }
    });
    fetchTaxonomy();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [capabilities.catalog_taxonomy, catalogReload, rankKey, refreshRevision]);
  React.useEffect(() => {
    const restore = () => setState((current) => reconcileCatalogState(
      taxonomy,
      { ...current, ...catalogStateFromLocation() }
    ));
    globalThis.addEventListener?.("popstate", restore);
    return () => globalThis.removeEventListener?.("popstate", restore);
  }, [taxonomy]);
  React.useEffect(() => {
    if (state.taskType && state.taskVariant) writeCatalogLocation(state);
  }, [state]);
  React.useEffect(() => {
    setFamilyInput(state.familyPrefix || "");
  }, [state.familyPrefix]);
  React.useEffect(() => {
    const next = familyInput.trim();
    if (next === (state.familyPrefix || "")) return void 0;
    const timer = setTimeout(
      () => setState((current) => current.familyPrefix === next ? current : {
        ...current,
        familyPrefix: next,
        page: 1
      }),
      400
    );
    return () => clearTimeout(timer);
  }, [familyInput, state.familyPrefix]);
  const requestKey = JSON.stringify({ ...catalogRequest(state), pack_digest: catalog?.digest });
  React.useEffect(() => {
    if (!catalog || catalog.rankKey !== rankKey || !state.taskType || !state.taskVariant || capabilities.catalog_models !== true) return void 0;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    let retry;
    modelsApi.catalogModels(JSON.parse(requestKey), controller.signal).then((payload) => {
      if (!controller.signal.aborted) setPage(normalizeCatalogPage(payload));
    }).catch((next) => {
      if (controller.signal.aborted) return;
      if (waitingForRank(next)) {
        setPage(normalizeCatalogPage({}));
        retry = setTimeout(() => setCatalogReload((current) => current + 1), 3e3);
      } else if (next.code === "fcs_pack_changed") setCatalogReload((current) => current + 1);
      else setError(catalogErrorDetail(next));
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => {
      controller.abort();
      clearTimeout(retry);
    };
  }, [requestKey, capabilities.catalog_models, catalog, rankKey, state.taskType, state.taskVariant, downloadRevision]);
  return {
    taxonomy,
    state,
    page,
    loading,
    error,
    waiting,
    familyInput,
    setFamilyInput,
    dismissError: () => setError(null),
    selectTask: (next) => setState((current) => {
      const selectedTask = taxonomy.find((item) => item.id === next);
      return {
        ...current,
        taskType: next,
        taskVariant: selectedTask?.variants[0]?.id || "",
        subVariant: "",
        familyPrefix: "",
        page: 1
      };
    }),
    selectVariant: (next) => setState((current) => ({ ...current, taskVariant: next, subVariant: "", page: 1 })),
    changeFilter: (key, value) => setState((current) => ({ ...current, [key]: value, page: 1 })),
    turnPage: (delta) => setState((current) => ({ ...current, page: current.page + delta }))
  };
}
const ENGINE_FILTERS = [{ engine: "vllm", name: "vLLM recipes" }, { engine: "sglang", name: "SGLang cookbook" }];
function modelSize(model) {
  return first(
    model.total_size_bytes,
    model.totalSizeBytes,
    model.used_storage,
    model.usedStorage,
    model.size_bytes,
    model.sizeBytes
  );
}
function ModelNavRow({ model, family, variant, onOpen, onDownload, onQuantizations }) {
  const repositoryId = model.repository_id || model.model_id || model.id;
  const backends = supportedBackends(model, variant);
  const downloadState = String(model.download_state?.status || model.download_state || "not_downloaded").toLowerCase();
  const downloadable = Boolean(onDownload && repositoryId && model.downloadable !== false && downloadState !== "ready");
  const downloadTitle = model.downloadable === false ? model.download_unavailable_reason ||
    "This checkpoint cannot be downloaded." : downloadable ? "Download this checkpoint through FCS." :
      "Use an approved FCS workflow for model transfer.";
  const size = modelSize(model);
  const engines = ["vllm", "sglang"].filter((engine) => model.engine_recipes?.[engine]);
  return React.createElement(
    "article",
    { className: "model-nav-row", "data-task-type": model.task_type },
    React.createElement(
      "button",
      {
        type: "button",
        className: "model-nav-open mono",
        title: `Open ${repositoryId}`,
        onClick: () => onOpen(model, family, variant)
      },
      repositoryId
    ),
    React.createElement(
      "div",
      { className: "catalog-checkpoint-badges" },
      Number(size) > 0 && React.createElement("span", { className: "chip" }, formatBytes(size)),
      model.license && React.createElement("span", { className: "chip" }, model.license),
      model.gated && React.createElement("span", { className: "chip catalog-chip-warn" }, "gated"),
      downloadState === "ready" && React.createElement("span", { className: "chip chip-success" }, "downloaded"),
      engines.length > 0 && React.createElement(
        "span",
        { className: "catalog-engine-badges", "aria-label": "Engine packs naming this model" },
        engines.map((engine) => React.createElement(
          "span",
          {
            className: "chip catalog-chip-engine",
            key: engine,
            title: engine === "vllm" ? "Named in the vLLM recipes" : "Named in the SGLang cookbook"
          },
          backendName(engine)
        ))
      )
    ),
    React.createElement(
      "div",
      { className: "model-nav-actions" },
      React.createElement(
        "button",
        {
          className: "btn btn-sm btn-primary",
          disabled: !downloadable,
          title: downloadTitle,
          onClick: () => onDownload?.(model)
        },
        React.createElement(Icon, { name: "download" }),
        downloadState === "ready" ? "Downloaded" : "Download"
      ),
      React.createElement(
        "button",
        {
          className: "btn btn-sm",
          disabled: !backends.length,
          onClick: () => onQuantizations(model, family, backends)
        },
        React.createElement(Icon, { name: "package" }),
        "Variants"
      )
    )
  );
}
function ModelNavigator({
  capabilities = {},
  rankKey,
  downloadedCount = 0,
  onOpenModel,
  onDownload,
  onQuantizations,
  onOpenDownloaded,
  downloadRevision,
  refreshRevision = 0
}) {
  const catalog = useModelCatalog({ capabilities, rankKey, downloadRevision, refreshRevision });
  const { taxonomy, state, page, loading, error, waiting, familyInput, setFamilyInput } = catalog;
  const [filtersOpen, setFiltersOpen] = React.useState(false);
  const task = taxonomy.find((item) => item.id === state.taskType);
  const variant = task?.variants.find((item) => item.id === state.taskVariant);
  const models = page.families.flatMap((family) => family.models.map((model) => ({ model, family })));
  const chosenEngines = String(state.engines || "").split(",").filter(Boolean);
  const activeFilters = [
    "size",
    "license",
    "gated",
    "backendType",
    "publisher"
  ].filter((key) => state[key]).length + (state.sort !== "most_downloaded" ? 1 : 0);
  return React.createElement("section", { className: "model-nav", "aria-label": "Model Catalog" }, React.createElement(
    "div",
    { className: "model-nav-search" },
    React.createElement(
      "label",
      { className: "catalog-family-search" },
      React.createElement(Icon, { name: "search" }),
      React.createElement(
        "input",
        {
          className: "fp-input",
          "aria-label": "Search by model family or publisher",
          value: familyInput,
          maxLength: 80,
          disabled: !variant,
          onChange: (event) => setFamilyInput(event.target.value),
          placeholder: variant ? `Search ${variant.label}` : "Search models"
        }
      ),
      familyInput && React.createElement(
        "button",
        { className: "icon-btn", "aria-label": "Clear family or publisher", onClick: () => setFamilyInput("") },
        React.createElement(Icon, { name: "x" })
      )
    ),
    React.createElement(
      "button",
      {
        type: "button",
        className: "btn btn-sm",
        "aria-expanded": filtersOpen,
        disabled: !variant,
        onClick: () => setFiltersOpen((open) => !open)
      },
      React.createElement(Icon, { name: "filter" }),
      "Filters",
      activeFilters > 0 && React.createElement("span", { className: "chip" }, activeFilters)
    )
  ), React.createElement("div", {
    className: "model-nav-engines",
    role: "group",
    "aria-label": "Engine pack filter"
  }, ENGINE_FILTERS.map(({
    engine,
    name
  }) => {
    const pressed = chosenEngines.includes(engine);
    return React.createElement(
      "button",
      {
        type: "button",
        key: engine,
        className: `btn btn-sm${pressed ? " is-pressed" : ""}`,
        "aria-pressed": pressed,
        "aria-label": `Only models in the ${name}`,
        title: `Only models in the ${name}`,
        disabled: !variant || state.taskType === "yolo",
        onClick: () => catalog.changeFilter(
          "engines",
          ENGINE_FILTERS.map((item) => item.engine).filter((item) => item === engine ? !pressed : chosenEngines.includes(item)).join(",")
        )
      },
      backendName(engine)
    );
  })), filtersOpen && variant && React.createElement(
    CatalogFilters,
    { state, available: page.filters, variant, onChange: catalog.changeFilter }
  ), !taxonomy.length && capabilities.catalog_taxonomy === true && !error && React.createElement(
    "div",
    { className: "catalog-loading", role: "status" },
    React.createElement("span", { className: "spin" }),
    waiting ? "Waiting for a ready FCS rank\u2026" : "Loading the verified model catalog\u2026"
  ), capabilities.catalog_taxonomy !== true && React.createElement(
    "div",
    { className: "catalog-empty" },
    "The Model Catalog taxonomy endpoint is not advertised by this Gateway."
  ), React.createElement(
    CatalogError,
    { error, onDismiss: catalog.dismissError }
  ), React.createElement("div", { className: "model-nav-tree" }, taxonomy.map((item) => {
    const open = item.id === state.taskType;
    return React.createElement("section", {
      key: item.id,
      className: "model-nav-task",
      "data-open": open
    }, React.createElement(
      "button",
      {
        type: "button",
        className: "model-nav-task-toggle",
        "aria-expanded": open,
        onClick: () => !open && catalog.selectTask(item.id)
      },
      React.createElement(Icon, { name: open ? "chevDown" : "chevRight", "aria-hidden": "true" }),
      item.label
    ), open && item.variants.map((entry) => {
      const chosen = entry.id === state.taskVariant;
      return React.createElement(
        "section",
        { key: entry.id, className: "model-nav-variant", "data-open": chosen },
        React.createElement(
          "button",
          {
            type: "button",
            className: "model-nav-variant-toggle",
            "aria-expanded": chosen,
            onClick: () => !chosen && catalog.selectVariant(entry.id)
          },
          React.createElement(Icon, { name: chosen ? "chevDown" : "chevRight", "aria-hidden": "true" }),
          entry.label
        ),
        chosen && React.createElement(
          "div",
          { className: "model-nav-models", "aria-busy": loading },
          entry.sub_variants.length > 0 && React.createElement(
            "select",
            {
              className: "fp-input",
              "aria-label": "Task sub-variant",
              value: state.subVariant,
              onChange: (event) => catalog.changeFilter("subVariant", event.target.value)
            },
            React.createElement("option", { value: "" }, "All sub-variants"),
            entry.sub_variants.map((sub) => React.createElement("option", { key: sub.id, value: sub.id }, sub.label))
          ),
          loading && React.createElement(
            "div",
            { className: "catalog-loading" },
            React.createElement("span", { className: "spin" }),
            "Discovering official, deployable checkpoints\u2026"
          ),
          !loading && models.map(({ model, family }) => React.createElement(
            ModelNavRow,
            {
              key: model.repository_id || model.model_id || model.id,
              model,
              family,
              variant: entry,
              onOpen: onOpenModel,
              onDownload,
              onQuantizations
            }
          )),
          !loading && !models.length && !error && React.createElement(
            "div",
            { className: "catalog-empty" },
            "No official deployable checkpoints match this subcategory, search and filter set."
          ),
          React.createElement(
            "footer",
            { className: "catalog-pagination" },
            React.createElement("span", null, page.pagination.total_items, " models"),
            React.createElement(
              "button",
              { className: "btn btn-sm", disabled: loading || state.page <= 1, onClick: () => catalog.turnPage(-1) },
              React.createElement(Icon, { name: "chevLeft" }),
              "Previous"
            ),
            React.createElement(
              "span",
              { className: "chip mono" },
              "Page ",
              page.pagination.page,
              " / ",
              page.pagination.total_pages
            ),
            React.createElement(
              "button",
              {
                className: "btn btn-sm",
                disabled: loading || state.page >= page.pagination.total_pages,
                onClick: () => catalog.turnPage(1)
              },
              "Next",
              React.createElement(Icon, { name: "chevRight" })
            )
          )
        )
      );
    }));
  })), React.createElement(
    "button",
    { type: "button", className: "model-nav-downloaded", onClick: onOpenDownloaded },
    React.createElement(Icon, { name: "layers" }),
    React.createElement("span", null, "Downloaded models"),
    React.createElement("span", { className: "chip" }, downloadedCount)
  ));
}
function ModelDetail({ selection, capabilities = {}, onDownload, onQuantizations, onRecipe }) {
  const { model, family, variant } = selection;
  return React.createElement(
    "section",
    { className: "sky-bg model-detail", "aria-label": `Model ${model.repository_id || model.model_id || model.id}` },
    React.createElement(
      "header",
      { className: "catalog-quant-heading" },
      React.createElement(
        "div",
        null,
        React.createElement("h2", null, family?.label || "Model"),
        React.createElement(
          "p",
          null,
          "Official family \xB7 ",
          family?.publisher || model.publisher || "trusted publisher"
        )
      )
    ),
    React.createElement(
      "div",
      { className: "catalog-family" },
      React.createElement(
        CatalogCheckpointRow,
        { model, family: family || {}, variant, capabilities, onDownload, onQuantizations, onRecipe }
      )
    )
  );
}
export {
  CatalogCheckpointRow,
  CatalogError,
  ModelDetail,
  ModelNavigator,
  QuantizationView,
  recipeAuxiliary,
  recipeVariants
};
