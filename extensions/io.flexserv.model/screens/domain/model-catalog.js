// Generated from FlexServ newui/src/domain/model-catalog.js by newui/scripts/pack-screens.mjs.
// Change the source there and run the script again.
const ROUTE_KEYS = Object.freeze({
  taskType: "catalog_task",
  taskVariant: "catalog_variant",
  subVariant: "catalog_sub_variant",
  page: "catalog_page",
  sort: "catalog_sort",
  officialOnly: "catalog_official",
  size: "catalog_size",
  license: "catalog_license",
  gated: "catalog_gated",
  backendType: "catalog_backend",
  publisher: "catalog_publisher",
  familyPrefix: "catalog_family",
  engines: "catalog_engines"
});
const DEFAULT_CATALOG_STATE = Object.freeze({
  taskType: "",
  taskVariant: "",
  subVariant: "",
  page: 1,
  pageSize: 10,
  sort: "most_downloaded",
  officialOnly: true,
  size: "",
  license: "",
  gated: "",
  backendType: "",
  publisher: "",
  familyPrefix: "",
  // "", "vllm", "sglang" or "vllm,sglang": list only models those engine packs name.
  engines: ""
});
function list(value) {
  return Array.isArray(value) ? value : [];
}
function field(value, snake, camel = snake) {
  return value?.[snake] ?? value?.[camel];
}
function normalizeCatalogTaxonomy(payload) {
  const source = list(payload?.task_types ?? payload?.taskTypes ?? payload?.data?.task_types);
  return source.map((task) => ({
    ...task,
    id: String(task.id || task.task_type || "").toLowerCase(),
    label: task.label || task.id || task.task_type,
    variants: list(task.variants).map((variant) => ({
      ...variant,
      id: String(variant.id || variant.task_variant || "").toLowerCase(),
      label: variant.label || variant.id || variant.task_variant,
      sub_variants: list(field(variant, "sub_variants", "subVariants")).map((item) => typeof item === "string" ? {
        id: item.toLowerCase(),
        label: item.replaceAll("_", " ")
      } : { ...item, id: String(item.id || "").toLowerCase(), label: item.label || item.id }),
      hugging_face_pipeline_tags: list(field(variant, "hugging_face_pipeline_tags", "huggingFacePipelineTags")),
      api_capabilities: list(field(variant, "api_capabilities", "apiCapabilities")),
      backend_candidates: list(field(variant, "backend_candidates", "backendCandidates"))
    })).filter((variant) => variant.id)
  })).filter((task) => task.id && task.variants.length);
}
function catalogStateFromLocation(locationLike = globalThis.location) {
  const params = new URLSearchParams(String(locationLike?.href || "").split("#")[0].split("?")[1] || "");
  const page = Number(params.get(ROUTE_KEYS.page));
  return {
    ...DEFAULT_CATALOG_STATE,
    taskType: params.get(ROUTE_KEYS.taskType) || "",
    taskVariant: params.get(ROUTE_KEYS.taskVariant) || "",
    subVariant: params.get(ROUTE_KEYS.subVariant) || "",
    page: Number.isInteger(page) && page > 0 ? page : 1,
    sort: params.get(ROUTE_KEYS.sort) || DEFAULT_CATALOG_STATE.sort,
    officialOnly: params.get(ROUTE_KEYS.officialOnly) !== "false",
    size: params.get(ROUTE_KEYS.size) || "",
    license: params.get(ROUTE_KEYS.license) || "",
    gated: params.get(ROUTE_KEYS.gated) || "",
    backendType: params.get(ROUTE_KEYS.backendType) || "",
    publisher: params.get(ROUTE_KEYS.publisher) || "",
    familyPrefix: params.get(ROUTE_KEYS.familyPrefix) || "",
    engines: params.get(ROUTE_KEYS.engines) || ""
  };
}
function reconcileCatalogState(taxonomy, state = DEFAULT_CATALOG_STATE) {
  const requestedTask = String(state.taskType || "").toLowerCase();
  const task = taxonomy.find((item) => item.id === requestedTask) || taxonomy[0];
  if (!task) return { ...DEFAULT_CATALOG_STATE, ...state, taskType: "", taskVariant: "", subVariant: "", page: 1 };
  const requestedVariant = String(state.taskVariant || "").toLowerCase();
  const variant = task.variants.find((item) => item.id === requestedVariant) || task.variants[0];
  const requestedSub = String(state.subVariant || "").toLowerCase();
  const subVariant = variant.sub_variants.some((item) => item.id === requestedSub) ? requestedSub : "";
  return {
    ...DEFAULT_CATALOG_STATE,
    ...state,
    taskType: task.id,
    taskVariant: variant.id,
    subVariant,
    officialOnly: true
  };
}
function catalogRequest(state) {
  return {
    task_type: state.taskType,
    task_variant: state.taskVariant,
    sub_variant: state.subVariant,
    page: state.page,
    page_size: state.pageSize,
    sort: state.sort,
    official_only: state.officialOnly,
    size: state.size,
    license: state.license,
    gated: state.gated,
    backend: state.backendType,
    publisher: state.publisher,
    family_prefix: state.familyPrefix,
    engine: state.engines
  };
}
function writeCatalogLocation(state, locationLike = globalThis.location, historyLike = globalThis.history) {
  if (!locationLike?.href || typeof historyLike?.replaceState !== "function") return;
  const url = new URL(locationLike.href);
  for (const key of Object.values(ROUTE_KEYS)) url.searchParams.delete(key);
  const values = {
    [ROUTE_KEYS.taskType]: state.taskType,
    [ROUTE_KEYS.taskVariant]: state.taskVariant,
    [ROUTE_KEYS.subVariant]: state.subVariant,
    [ROUTE_KEYS.page]: state.page > 1 ? state.page : "",
    [ROUTE_KEYS.sort]: state.sort !== DEFAULT_CATALOG_STATE.sort ? state.sort : "",
    [ROUTE_KEYS.officialOnly]: state.officialOnly ? "" : "false",
    [ROUTE_KEYS.size]: state.size,
    [ROUTE_KEYS.license]: state.license,
    [ROUTE_KEYS.gated]: state.gated,
    [ROUTE_KEYS.backendType]: state.backendType,
    [ROUTE_KEYS.publisher]: state.publisher,
    [ROUTE_KEYS.familyPrefix]: state.familyPrefix,
    [ROUTE_KEYS.engines]: state.engines
  };
  for (const [key, value] of Object.entries(values)) if (value !== "" && value != null) url.searchParams.set(
    key,
    String(value)
  );
  historyLike.replaceState(historyLike.state, "", `${url.pathname}${url.search}${url.hash}`);
}
function normalizeCatalogPage(payload) {
  const families = list(payload?.groups ?? payload?.families ?? payload?.data?.groups ?? payload?.data?.families).map((family) => ({
    ...family,
    id: family.id || family.family_id || family.name || family.label,
    label: family.label || family.family_label || family.name || family.family || family.family_id,
    publisher: family.publisher || family.official_publisher || null,
    models: list(family.models ?? family.checkpoints ?? family.items)
  }));
  const pagination = payload?.pagination || payload?.page_info || {};
  const currentPage = Number(pagination.page ?? payload?.page ?? 1) || 1;
  const hasMore = Boolean(pagination.has_more ?? payload?.has_more);
  return {
    families,
    pagination: {
      page: currentPage,
      page_size: Number(pagination.page_size ?? payload?.page_size ?? 25) || 25,
      total_pages: Number(pagination.total_pages ?? payload?.total_pages) || (hasMore ? currentPage + 1 : currentPage),
      total_items: Number(pagination.total_items ?? payload?.total_items ?? payload?.visible_count ?? families.reduce(
        (sum, family) => sum + family.models.length,
        0
      )) || 0,
      has_more: hasMore,
      next_page: pagination.next_page ?? payload?.next_page ?? null
    },
    filters: payload?.filters || {}
  };
}
function catalogErrorDetail(error, fallback = {}) {
  const wire = error?.payload?.error || error?.payload || {};
  const details = wire.details && typeof wire.details === "object" ? wire.details : {};
  return {
    backend_type: details.backend_type || details.backend || wire.backend_type || wire.backend ||
      fallback.backend_type || "Model Catalog",
    runtime: details.runtime_core || details.runtime || details.core || wire.runtime_core || wire.runtime ||
      fallback.runtime || null,
    repository_id: details.repository_id || details.model_id || details.repo || wire.repository_id || wire.repo ||
      fallback.repository_id || null,
    artifact: details.artifact || details.filename || wire.artifact || fallback.artifact || null,
    reason: details.reason || wire.message || error?.message || "Catalog request failed.",
    suggested_action: details.suggested_action || details.action || wire.suggested_action || null,
    details
  };
}
export {
  DEFAULT_CATALOG_STATE,
  catalogErrorDetail,
  catalogRequest,
  catalogStateFromLocation,
  normalizeCatalogPage,
  normalizeCatalogTaxonomy,
  reconcileCatalogState,
  writeCatalogLocation
};
