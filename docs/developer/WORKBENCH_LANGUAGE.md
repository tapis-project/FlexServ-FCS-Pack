# The Workbench language and the Gateway component model

> For the VS Code based workbench, write a pack's UI as a plain VS Code extension instead:
> [Writing a pack's UI](WRITING_A_PACK_UI.md). The declarative documents described here still
> work, on the Gateway's own page and as editor tabs in the workbench, until the Gateway's own
> page is retired.

A pack can give an operator a place to start, a form to fill out, a button that invokes an FCS tool, and a view of the result. This chapter follows a greeting from its signed pack to a running Gateway. The document language works with the Gateway on `feature/vscode_ui`. The final exercise extends the Gateway itself with a React component.

## From signed pack to mounted view

For a working first view, use the greeting lab. It creates the namespace-level skill and manifest, opens the reader from the activity rail and invokes the pack's tool. This chapter uses the same namespace and tool for its custom editor. [Build your first pack](FIRST_PACK.md) · [Give the greeting pack a Gateway view](GREETING_WORKBENCH.md)

1. FCS publishes the namespace skill resources from the approved pack payload. Through its Gateway MCP connection the browser lists resources visible to the current caller. It selects the namespace-owned skill file at `skill://org.example.greeting/gateway-ui/workbench.json`.
2. The browser checks the descriptor's URI, owner, media type (`text/plain`), pack content digest, file SHA-256 and byte count. It reads exactly one matching text resource, UTF-8 encodes the returned text and hashes it before parsing the JSON. Use HTTPS or localhost for Web Crypto. A discovery pass accepts at most 32 pages with 64 resources per page, 64 distinct Workbench resources and 65,536 bytes per document.
3. The resolver validates every view and action, then binds the contribution to its owner. A malformed view causes the entire manifest to be rejected. Other valid packs can still render. Duplicate identities are rejected.
4. The UI re-lists on first connection, on a fresh rank/catalog change, on **Refresh discovery** and approximately 30 seconds after the last discovery pass finishes. It caches verified content per caller session and rechecks resource visibility on each pass. A replacement at the same URI is read again when the digest changes. Removing or losing access to a pack removes its contributions after the updated inventory reaches the UI. The filesystem change, FCS scan, rank report, Gateway discovery and React update are separate events. The Settings button requests browser discovery of the catalog FCS is currently reporting.
5. A view grants placement. Executing a tool additionally requires a published tool, an authorized caller and a supported operation at the chosen site. A visible model manager, for example, can coexist with an FCS tool error during download. Inspect the requested tool and its result separately from the list of UI packs.

[Gateway resource reader](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/api/workbench.js) · [Discovery lifecycle](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/state/workbench.jsx) · [Gateway view resolver](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/domain/workbench.js)

## Manifest and view fields

Use JSON with exact, case-sensitive field names. Each object in the language admits only its listed properties, except for the user-supplied JSON values inside `arguments`. The JSON Schema handles structural checks. The Gateway also enforces identity, references, budgets, and ownership in the context of the installed pack. Browser length limits in this chapter count UTF-16 code units unless the limit explicitly says bytes. [Editor schema](../schemas/gateway-ui-v1.schema.json)

| Field | Required | Value and effect |
| --- | --- | --- |
| `version` | Yes | The JSON number `1` selects this grammar. It is independent of the pack release version. |
| `views` | Yes | Array of 0–64 view objects. Each view needs a distinct local ID. Forward references are allowed. |
| `views[].id` | Yes | 1–64 ASCII characters matching `^[a-z][a-z0-9_-]{0,63}$`. Used as the local navigation target. A document resolves to `<pack namespace>:<local ID>`. A granted host widget retains its registered ID. |
| `label` | Yes | Display name of the rail item, tab or panel. All view, action and input labels allow 1–100 units, require some non-whitespace content and reject ASCII control characters U+0000–001F and U+007F. |
| `icon` | Yes | One of the case-sensitive Gateway names below. The host supplies the graphic and theme. |
| `region` | Yes | `left` for an activity in the rail, `center` for an editor, `right` for an inspector, `bottom` for a dock item. A document can use any region. A host widget must use its granted region. |
| `component` | Yes | `document` composes the generic block types. A specialized widget uses the registered component in the table below. |
| `order` | No | Integer from 0 to 9999. Lower numbers appear earlier within a region. Default 1000 for documents. Widgets inherit their grant's order, falling back to 1000. Give related views distinct order values if relative position matters. |
| `open` | No | Default opening policy for actions targeting this view. Choices are `reuse` (default), `new`, `replace`. See editor behavior below. |
| `body` | No | Array of 0–64 ordered blocks for a `document`. Omission yields an empty document. Omit this property on a host widget, even if the array would be empty. |

The complete icon vocabulary is `cluster`, `server`, `cpu`, `gpu`, `layers`, `play`, `plus`, `search`, `settings`, `monitor`, `panel`, `panelBottom`, `panelRight`, `refresh`, `upload`, `download`, `spark`, `info`, `link`, `ai`, `message`, `flash`, `globe`, `package`, `code`, `tools`, `terminal`, `lock` and `key`.

### Navigation and editor lifetime

A `left`, `right` or `bottom` target selects and reveals that panel. For ordinary center targets, `reuse` selects the registered editor, `new` creates a separately closable tab with its own instance, and `replace` replaces the active same-owner contribution tab or same-owner document slot when available. Otherwise the Gateway selects the target's own editor. An action can override the policy for a single navigation. Contextual arithmetic and Tapis result views use the Tool Playground's editor routing. A hidden visited tab can retain its component state. Withdrawal of the contribution removes its editors and their mounted components.

## Document blocks and inputs

| Block | Fields | Behavior |
| --- | --- | --- |
| Text | Required `type: "text"`, `text` | Render a paragraph of plain text, up to 8192 units. HTML, Markdown and expressions in the string are displayed as text. |
| Open | Required `type: "open"`, `label`, `target`. Optional `open`. | Render a navigation button. `target` is a local ID declared anywhere in the same manifest. `open` accepts the view policies above and defaults to the target view's policy. |
| Tool | Required `type: "tool"`, `label`, `tool`. Optional `arguments`, `fields`. | Render a labeled submit button and any input controls. `tool` is the full published MCP name, at most 128 units, matching `^[a-z0-9_-]+(\.[a-z0-9_-]+)+$` and beginning with the actual pack namespace followed by a dot. |
| Tool `arguments` | JSON object, default `{}` | Fixed top-level arguments copied into every call. Values can recursively contain strings, numbers, booleans, null, arrays and objects. Serialized JSON is limited to 8192 units. The keys `__proto__`, `prototype` and `constructor` are reserved at every depth. |
| Tool `fields` | Array of 0–16 field objects, default `[]` | Editable top-level arguments in display order. Each field name must be distinct from every other field name and every top-level fixed argument key. |

| Field property | Required | Value and effect |
| --- | --- | --- |
| `name` | Yes | MCP input key. Match `^[A-Za-z_][A-Za-z0-9_]{0,63}$`. The three reserved keys above also apply. Use the input property in the tool's actual schema. |
| `label` | Yes | Visible, accessible label for the control. Uses the common label rules. |
| `type` | Yes | `string` gives a text input with a 2048-unit limit, `number` accepts finite numbers including fractions, `boolean` supplies an empty/True/False selector. |
| `required` | No | Boolean, default `false`. A blank or whitespace-only input is omitted, or reported as missing when required. A supplied `0` or `false` is a value. |
| `default` | No | The initial input value. Use a JSON value of the declared type, a finite number or a string up to 2048 units as applicable. Omitting it starts the control empty. |

For a live typed form, the Four additions pack calls `io.flexserv.tutorial.sum.sum_all` with two numbers. This block prefills one fixed input and lets the operator set the other. Submitting the initial form sends `{"a":10,"b":20}`. The FCS input schema remains authoritative for the call.

```json
{
  "type": "tool",
  "tool": "io.flexserv.tutorial.sum.sum_all",
  "label": "Run four additions",
  "arguments": { "a": 10 },
  "fields": [
    { "name": "b", "label": "Second operand", "type": "number", "required": true, "default": 20 }
  ]
}
```

The Gateway issues the call on explicit submission. It lists the current caller's MCP tools and checks that the matching tool's `_meta["flexserv.dev/aggregate-contract"].pack.name` equals the contributing owner. It sends the merged arguments through Gateway MCP. For an immediate response it displays `structuredContent` or `content`. For a successful admission with `done: false` and an `operation_id`, it follows `gateway.operations.status` and reads `gateway.operations.result` on completion. A failed status read offers **Resume operation status**. Removing the component or changing credentials aborts its browser requests and polling. The remote operation has its own lifecycle. [Tool form and operation follower](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/ui/contributed-view.jsx)

The v1 grammar exposes these three blocks. Put validation, branching, data transformations and multi-step calls in the pack tool. Bring the resulting structured output back through the action. Use a reviewed Gateway component when the interaction needs live charts, streaming output, a custom table, nested editable objects or client-side state shared across controls. CSS, scripts, JSX, URLs as navigation targets and arbitrary component props have no fields in the v1 grammar.

## Available components and their owners

Every pack can use `document` with any valid local ID and region, and `screen` for a view its own screens module draws on the Gateway's own page (`newui/src/state/screens.jsx` in FlexServ; today only the model pack has one): the view's name is the pack namespace, a dot and its local ID. Each specialized renderer below has one reviewed placement. In the shipped grants the `component` value and required local `id` are identical. Use the exact pack namespace and region as well. The owning pack can change its label, supported icon, order and navigation policy in its signed manifest. Changing the renderer's behavior requires a Gateway build.

| Component and required local ID | Owner | Region | What the operator sees |
| --- | --- | --- | --- |
| `cluster` | `io.flexserv.ui.cluster` | left | Rank and node inventory, links to topology and node detail. |
| `metrics` | `io.flexserv.ui.cluster` | right | Metrics inspector for selected ranks. |
| `terminal` | `io.flexserv.ui.cluster` | bottom | Terminal sessions for available nodes. |
| `recipes` | `io.flexserv.backend.vllm` | center | Recipe Browser. |
| `launcher` | `io.flexserv.backend.vllm` | center | vLLM configuration and launch controls. |
| `backends` | `io.flexserv.ui.inference` | center | Backend inventory, instance details and routing. |
| `chat` | `io.flexserv.ui.inference` | center | Chat playground for the configured inference route. |
| `api` | `io.flexserv.ui.inference` | center | API Console and API documentation links. |
| `benchmark` | `io.flexserv.ui.inference` | bottom | Benchmark panel while a test is active. |
| `playground` | `io.flexserv.ui.tools` | left | Tool Playground, discovery, skills and dispatch. |
| `messages` | `io.flexserv.ui.tools` | bottom | Message history for tool calls. |
| `arithmetic-result` | `io.flexserv.example.composite.arithmetic` | center | Contextual result from the Playground's guided arithmetic workflow. |
| `tapis-result` | `io.flexserv.example.tapis_upload` | center | Contextual result from the Playground's guided upload workflow. |

The **Four additions** tutorial uses ordinary documents and a tool block. It is a different namespace from the composite arithmetic pack that owns `arithmetic-result`. **Settings** and **Secret Vault** belong to the Gateway shell. A document may choose the local ID `settings` because its resolved identity includes its namespace.

[Trusted grant definitions](https://github.com/tapis-project/FlexServ/tree/feature/vscode_ui/newui/src/registry/workbench) · [Gateway owner assignments](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/registry/builtin-workbench.js) · [Pack examples](../../examples/arithmetic/README.md)

### Components available to Gateway developers

The Gateway also has a production React component ledger. Each entry records a source identity, module, export and tests. Gateway developers can look up these modules to compose a reviewed widget. A ledger entry is separate from a Workbench placement grant. Putting a React export name in `workbench.json` requires a corresponding Workbench renderer and grant.

| Need in a React widget | Examples in `FlexServ/newui/src/ui` |
| --- | --- |
| A theme-compatible glyph or layout | `Icon` in `icons.jsx`, `HSplit` and `VSplit` in `shell.jsx`. |
| Code, copy controls, charts or media | `CodeBlock`, `CopyButton`, `MiniBarChart`, `AudioPlayer` in `api-utils.jsx`. |
| A result, form or metric | `FetchResultTable` in `fetch-panel.jsx`, `ApiField` in `api-panels.jsx`, `MetricSparkline` in `metrics.jsx`. |
| Existing tool behavior | `ContributedView` in `contributed-view.jsx` renders a resolved document and implements the caller checks and operation lifecycle described above. |

Read the export's real props and tests before importing it. The source-qualified ledger maps components inherited from the earlier UI to their current implementations. A newly authored widget can be imported directly into a region renderer. It does not need an invented legacy source identity. [Complete component ledger](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/registry/component-manifest.json) · [Production export registry](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/registry/components.js)

## Add a custom React editor

Suppose the greeting pack needs an editor with a toggle for inspecting the tool request. The toggle is local UI state. Reading the greeting still uses the signed pack tool and the authenticated MCP form. This exercise changes two repositories. It is an example extension, separate from the components shipped in the table above.

### 1. Declare a placement on both sides

In the Gateway checkout create `newui/src/registry/workbench/greeting.json` with the following descriptor. For this lab use the same content as the pack's `.skills/gateway-ui/workbench.json`, replacing the greeting lab's two-document example. To keep both designs, append the new view to the pack's existing `views` array instead. The unique widget ID shares the Gateway's global widget ID space.

```json
{
  "version": 1,
  "views": [
    {
      "id": "greeting-inspector",
      "label": "Greeting inspector",
      "icon": "message",
      "region": "center",
      "component": "greeting-inspector",
      "order": 70
    }
  ]
}
```

In the pack checkout append `"greeting-inspector"` to `$defs.view.properties.component.enum` in `docs/schemas/gateway-ui-v1.schema.json`. An older Gateway rejects the new renderer. Roll out the supporting Gateway build before publishing a pack that depends on it.

In the Gateway checkout import the descriptor in `newui/src/registry/builtin-workbench.js` and append the following entry to the exported `builtinViews` array.

```js
import greeting from "./workbench/greeting.json";
```

```js
...greeting.views.map(view => ({
  ...view, owner: "org.example.greeting", standalone: false,
})),
```

The existing Gateway can surface its original built-in contributions when started without an MCP token or when discovery reports transport unavailability. This lab's `standalone` flag is a new private property of the host grant. In `newui/src/ui/app.jsx`, replace the existing `if (!useStandaloneViews && view.owner && !view.packView) continue;` inside the layout loop with this check. The private flag belongs only in Gateway source. Pack manifests are validated against the closed list of view fields.

```js
if (view.owner && !view.packView && (!useStandaloneViews || view.standalone === false)) continue;
```

A granted, validated contribution has `packView: true`. A dormant host grant has `packView: false`. With this change the new widget requires the active resource even in standalone fallback. Existing widgets retain their configured fallback behavior.

### 2. Implement the widget and route it

Create `newui/src/ui/greeting-inspector.jsx`. The document passed to the shared renderer is a trusted object constructed in Gateway code. Supply normalized `arguments` and `fields` because this object goes directly to the renderer. The signed pack chooses whether to expose this widget. The host fixes the owner and tool that the widget can call.

```jsx
import React from "react";
import { Icon } from "./icons.jsx";
import { ContributedView } from "./contributed-view.jsx";

const owner = "org.example.greeting";
const tool = owner + ".catalog.greet";
const action = {
  owner,
  label: "Read the installed greeting",
  body: [{ type: "tool", label: "Read greeting", tool, arguments: {}, fields: [] }],
};

export function GreetingInspector({ token }) {
  const [showRequest, setShowRequest] = React.useState(false);
  return <section aria-label="Greeting inspector controls">
    <button type="button" className="btn btn-sm" aria-pressed={showRequest}
      onClick={() => setShowRequest(value => !value)}>
      <Icon name="code" aria-hidden="true" /> Show request
    </button>
    {showRequest && <pre aria-label="MCP request" className="raw-json">
      {JSON.stringify({ name: tool, arguments: {} }, null, 2)}
    </pre>}
    <ContributedView view={action} token={token} />
  </section>;
}
```

In `newui/src/ui/app.jsx` add the import, then the entry in the local `fixed` map used to render center views. Keeping the element in this lookup lets the workspace mount and retire it with its authorized tab. Keying it by the current token resets local state when the principal changes.

```jsx
import { GreetingInspector } from "./greeting-inspector.jsx";
```

```jsx
"greeting-inspector": <GreetingInspector key={mcpToken} token={mcpToken} />,
```

Choose the integration point corresponding to the granted region. The current app uses `leftWidgets` for the rail, `fixed` and `renderEditor` for editors, a selected-view branch for the right inspector, and `TerminalDock` in `workspace.jsx` for the bottom panel. Contextual result views additionally require their trigger and editor routing. Rendering a widget globally would give it a lifetime independent of the pack. If writing custom fetch, subscription or polling code, key it to the caller and current view, abort or unsubscribe on unmount, and check current tool ownership before dispatch. The example reuses the Gateway implementation of those behaviors. [Workspace routing](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/ui/app.jsx) · [Dock renderer](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/src/ui/workspace.jsx)

### 3. Test the authorization and mounting boundary

Append the following test to the Gateway's `newui/tests/workbench-lifecycle.test.jsx`. It uses the file's existing React, Testing Library, App and `useWorkbenchPacks` imports and mocked Gateway store. Add the descriptor import alongside the existing imports.

```jsx
import greeting from "../src/registry/workbench/greeting.json";
```

```jsx
it("mounts the greeting widget only for its active owner and drops local state on withdrawal", () => {
  const owner = "org.example.greeting";
  const pack = { owner, manifest: greeting };
  const catalog = (packs, unavailable = false) =>
    useWorkbenchPacks.mockReturnValue({ packs, errors: [], ready: true, unavailable });
  const app = () => <App credentials={{ mcpToken: "fixture" }} />;
  const tab = () => screen.queryByRole("tab", { name: "Greeting inspector" });
  const toggle = () => screen.getByRole("button", { name: "Show request" });

  catalog([]);
  const session = render(app());
  expect(tab()).toBeNull();
  catalog([{ ...pack, owner: "org.example.other" }]);
  session.rerender(app());
  expect(tab()).toBeNull();

  catalog([pack]);
  session.rerender(app());
  fireEvent.click(tab());
  fireEvent.click(toggle());
  expect(screen.getByLabelText("MCP request")).toHaveTextContent(owner + ".catalog.greet");
  expect(screen.getByRole("button", { name: "Read greeting" })).toBeEnabled();

  catalog([]);
  session.rerender(app());
  expect(tab()).toBeNull();
  expect(screen.queryByLabelText("Greeting inspector controls")).toBeNull();
  catalog([], true);
  session.rerender(app());
  expect(tab()).toBeNull();

  catalog([pack]);
  session.rerender(app());
  fireEvent.click(tab());
  expect(toggle()).toHaveAttribute("aria-pressed", "false");
});
```

The resolver unit tests also cover mismatched component grants and local references. The shared form has separate tests for submitting values, verifying tool ownership, rendering errors and following operations. Run from `FlexServ/newui` after installing the locked dependencies.

```sh
npm ci
node --test tests/workbench.test.mjs
npm run test:components -- tests/workbench-lifecycle.test.jsx tests/contributed-view.test.jsx
npm run build
```

For a Gateway deployed from embedded assets, rebuild the Gateway with the generated `newui/dist` bundle and deploy that build. Refresh, sign, approve and install the updated pack separately. In a connected session open **Greeting inspector**, toggle **Show request**, then submit **Read greeting** and verify its message. Remove the pack and wait for catalog convergence. The tab should disappear while views belonging to other active packs remain. Reinstall the pack and verify that the tab reappears with its request toggle reset. [Gateway build contract](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/README.md) · [Discovery and lifecycle tests](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/tests/workbench-lifecycle.test.jsx)

### Extending the document grammar

A new reusable block type becomes a Gateway language feature. For example, adding an output table with selectable columns would require a schema for its explicit fields and limits, parsing in `readBlock`, a renderer in `ContributedView`, and tests covering valid and invalid manifests, accessibility and update/removal. If it invokes a tool, retain the current caller and ownership checks. Establish the grammar version and rollout order before publishing a pack that uses it. A custom widget with a single owner can evolve internally while preserving its placement contract.

## Diagnose an empty or stale workspace

| Observation | First check |
| --- | --- |
| Settings shows zero UI packs or discovery issues | Expand the pack count. Verify the MCP credential, resource URI, namespace owner, approved digest and namespace-level skill placement. Confirm that the caller can list and read the resource. |
| Discovery shows “resource changed during discovery” | Retry discovery after the rank finishes installing. Compare the UTF-8 bytes with the resource descriptor's SHA-256 and size. |
| “Host widget unavailable for this pack, id, or region” | Compare the owner, local ID, component and region to the grant in the deployed Gateway. A syntax-valid file can still fail the owner check. |
| Other packs work, but all views from one pack disappeared after an edit | Check the first error for that namespace. An unknown field, unsupported icon, duplicate ID, foreign tool or missing local target invalidates its manifest as a unit. |
| A button says its tool is unavailable | List tools as the current caller. Verify the exact published name and aggregate contract's pack name. Check the FCS site grant for that tool. |
| A button runs but returns an internal tool error | The view rendered and the call reached the tool path. Inspect the MCP result, operation status and rank logs for the failing tool and its provider or data dependencies. |
| A returned view or model list looks stale | Check the active rank's pack digest and catalog generation, then use **Refresh discovery**. For model catalogs or transfers also inspect the separate model API/tool response and FCS transfer state. |

[Workbench manifest validation tests](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/tests/workbench.test.mjs) · [Discovery tests](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/newui/tests/workbench-discovery.test.jsx)
