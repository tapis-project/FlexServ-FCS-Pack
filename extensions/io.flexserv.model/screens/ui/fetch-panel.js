// Generated from FlexServ newui/src/ui/fetch-panel.jsx by newui/scripts/pack-screens.mjs.
// Change the source there and run the script again.
import React from "react";
import { Icon } from "@flexserv/workbench";
import { modelsApi } from "@flexserv/workbench";
const MODEL_OPERATION_POLL_INTERVAL_MS = 3e3;
const MODEL_OPERATION_MAX_POLLS = 500;
function FetchSection({ title, subtitle, open, onToggle, icon, children }) {
  return React.createElement(
    "section",
    { style: { borderBottom: "1px solid var(--border)", background: "var(--bg-elevated)" } },
    React.createElement(
      "button",
      {
        onClick: onToggle,
        style: {
          width: "100%",
          border: 0,
          background: "transparent",
          color: "inherit",
          padding: "9px 16px",
          display: "flex",
          alignItems: "center",
          gap: 8,
          textAlign: "left"
        }
      },
      React.createElement(Icon, { name: icon, style: { color: "var(--accent)" } }),
      React.createElement(
        "div",
        { style: { flex: 1 } },
        React.createElement("strong", { style: { fontSize: 12 } }, title),
        subtitle && React.createElement(
          "span",
          { style: { fontSize: 10, color: "var(--text-muted)", marginLeft: 8 } },
          subtitle
        )
      ),
      React.createElement(Icon, { name: "chevRight", size: 11, style: { transform: open ? "rotate(90deg)" : "none" } })
    ),
    open && React.createElement("div", { style: { padding: "2px 16px 13px" } }, children)
  );
}
function FetchField({ label, children }) {
  return React.createElement(
    "label",
    { style: { display: "grid", gap: 4 } },
    React.createElement("span", { className: "label", style: { fontSize: 9 } }, label),
    children
  );
}
function FetchRow({ row }) {
  return React.createElement(
    "div",
    { className: "catalog-download-source" },
    React.createElement("span", { className: "label" }, "Exact catalog checkpoint"),
    React.createElement("strong", { className: "mono" }, row?.model_id || "unavailable")
  );
}
function CurlBlock({ cmd }) {
  const [copied, setCopied] = React.useState(false);
  const copy = async () => {
    await navigator.clipboard?.writeText(cmd);
    setCopied(true);
    setTimeout(() => setCopied(false), 1e3);
  };
  return React.createElement(
    "div",
    { style: { position: "relative" } },
    React.createElement("pre", { className: "raw-json", style: { paddingRight: 74 } }, cmd),
    React.createElement(
      "button",
      { className: "btn btn-sm", style: { position: "absolute", right: 7, top: 7 }, onClick: copy },
      React.createElement(Icon, { name: copied ? "check" : "copy" }),
      copied ? "Copied" : "Copy"
    )
  );
}
function FetchResultTable({ result, showRawJson, onToggleRaw }) {
  const items = result?.results || [];
  return React.createElement(
    "div",
    { style: { border: "1px solid var(--border)", borderRadius: 7, overflow: "hidden" } },
    React.createElement(
      "table",
      { className: "data-table" },
      React.createElement(
        "thead",
        null,
        React.createElement(
          "tr",
          null,
          React.createElement("th", null, "Managed model"),
          React.createElement("th", null, "Source"),
          React.createElement("th", null, "Status"),
          React.createElement("th", null, "Progress"),
          React.createElement("th", null, "Error")
        )
      ),
      React.createElement(
        "tbody",
        null,
        items.map((item) => React.createElement(
          "tr",
          { key: `${item.src}:${item.model_id}` },
          React.createElement("td", { className: "mono" }, item.target_model_id || item.model_id),
          React.createElement("td", null, item.source_model_id || item.src),
          React.createElement("td", null, item.progress || "pending"),
          React.createElement(
            "td",
            null,
            Number.isFinite(item.progress_pct) ? `${item.progress_pct.toFixed(1)}%` : "unavailable"
          ),
          React.createElement(
            "td",
            { style: { color: item.error_message ? "var(--danger)" : void 0 } },
            item.error_message || "\u2014"
          )
        ))
      )
    ),
    React.createElement(
      "button",
      { className: "btn btn-sm", style: { margin: 8 }, onClick: onToggleRaw },
      React.createElement(Icon, { name: "code" }),
      showRawJson ? "Hide" : "Show",
      " response"
    ),
    showRawJson && React.createElement(
      "pre",
      { className: "raw-json", style: { margin: 8 } },
      JSON.stringify(result, null, 2)
    )
  );
}
function FetchPanel({ onToast, capabilities: rawCapabilities = {}, repositoryBusy = false, onOperationStarted }) {
  const [open, setOpen] = React.useState({ unpack: false });
  const [busy, setBusy] = React.useState(false);
  const capabilities = repositoryBusy ? { ...rawCapabilities, fetch: false, unpack: false } : rawCapabilities;
  const unpack = async () => {
    if (capabilities.unpack !== true || busy) return;
    setBusy(true);
    try {
      const response = await modelsApi.unpack();
      onOperationStarted?.({
        kind: "unpack",
        operation_id: response.operation_id || response.request_id || "unpack",
        detail: response
      });
      onToast?.(response.message || "Archive unpack started");
    } catch (error) {
      onToast?.(error.message, "error");
    } finally {
      setBusy(false);
    }
  };
  return React.createElement(
    "div",
    { style: { borderBottom: "1px solid var(--border)" } },
    React.createElement(
      "p",
      { className: "model-quantization-help" },
      "Gateway-local model transfer is unavailable. Use an approved FCS workflow to prepare checkpoints."
    ),
    React.createElement(
      FetchSection,
      {
        title: "Unpack archives",
        subtitle: "Trusted model roots only",
        icon: "package",
        open: open.unpack,
        onToggle: () => setOpen((value) => ({ ...value, unpack: !value.unpack }))
      },
      React.createElement(
        "p",
        { style: { fontSize: 11, color: "var(--text-muted)" } },
        "Starts the Gateway's bounded archive-unpack operation. The immediate response is shown without starting a status loop."
      ),
      React.createElement(
        "button",
        { className: "btn btn-sm", disabled: busy || capabilities.unpack !== true, onClick: unpack },
        React.createElement(Icon, { name: "package" }),
        "Start unpack"
      )
    )
  );
}
export {
  CurlBlock,
  FetchField,
  FetchPanel,
  FetchResultTable,
  FetchRow,
  FetchSection,
  FetchField as Field,
  MODEL_OPERATION_MAX_POLLS,
  MODEL_OPERATION_POLL_INTERVAL_MS,
  FetchSection as Section
};
