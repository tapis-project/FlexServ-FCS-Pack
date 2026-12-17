# NativeShell workbench language and components

For a clickable first example, use the [two-tab greeting lab](GREETING_WORKBENCH.md). For a migration checklist, see [Writing a pack UI](WRITING_A_PACK_UI.md). The connected Web application in FlexServ-UI owns the controls. Pack authors supply signed data.

## From signed pack to mounted view

1. FCS publishes the namespace skill resources from the approved pack payload. Through its Gateway MCP connection the browser lists resources visible to the current caller. It selects the namespace-owned skill file at `skill://org.example.greeting/gateway-ui/workbench.json`.
2. Keep the UTF-8 file within 64 KiB. The browser checks the descriptor's URI, owner, media type (`text/plain`), pack content digest, file SHA-256 and byte count. It reads exactly one matching text resource, UTF-8 encodes the returned text and hashes it before parsing the JSON. Use HTTPS or localhost for Web Crypto. A discovery pass accepts at most 32 pages with 64 resources per page and 64 distinct workbench resources.
3. The FlexServ-UI resolver validates every view and action, then binds the contribution to its owner. A malformed view causes the entire manifest to be rejected. Other valid packs can still render. Duplicate identities are rejected.
4. The UI re-lists on first connection, on a fresh rank/catalog change, on **Refresh discovery** and approximately 30 seconds after the last discovery pass finishes. It caches verified content per caller session and rechecks resource visibility on each pass. A replacement at the same URI is read again when the digest changes. Removing or losing access to a pack removes its contributions after the updated inventory reaches the UI. The filesystem change, FCS scan, rank report, Gateway discovery and NativeShell update are separate events. The Settings button requests browser discovery of the catalog FCS is currently reporting.
5. A view grants placement. Executing a tool additionally requires a published tool, an authorized caller and a supported operation at the chosen site. A visible model manager, for example, can coexist with an FCS tool error during download. Inspect the requested tool and its result separately from the list of UI packs.

[Gateway resource reader](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/api/workbench.js) · [Discovery lifecycle](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/state/workbench.jsx) · [Gateway view resolver](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/domain/workbench.js)

## Manifest and view fields

Use JSON with exact, case-sensitive field names. Each object in the language admits only its listed properties, except for the user-supplied JSON values inside `arguments`. The JSON Schema handles structural checks. The connected client also enforces identity, references, budgets, and ownership in the context of the installed pack. Browser length limits in this chapter count UTF-16 code units unless the limit explicitly says bytes. [Editor schema](../schemas/gateway-ui-v1.schema.json)

| Field | Required | Value and effect |
| --- | --- | --- |
| `version` | Yes | The JSON number `1` selects this grammar. It is independent of the pack release version. |
| `views` | Yes | Array of 0–64 view objects. Each view needs a distinct local ID. Forward references are allowed. |
| `views[].id` | Yes | 1–64 ASCII characters matching `^[a-z][a-z0-9_-]{0,63}$`. Used as the local navigation target. A document resolves to `<pack namespace>:<local ID>`. A granted host widget retains its registered ID. |
| `label` | Yes | Display name of the rail item, tab or panel. All view, action and input labels allow 1–100 units, require some non-whitespace content and reject ASCII control characters U+0000–001F and U+007F. |
| `icon` | Yes | One of the case-sensitive Gateway names below. The host supplies the graphic and theme. |
| `region` | Yes | Use `center` for documents. The parser accepts `left`, `right` and `bottom` too, but NativeShell displays those documents as editor tabs. A host widget must use its granted region. |
| `component` | Yes | `document` composes the generic block types. A specialized widget uses the registered component in the table below. |
| `order` | No | Integer from 0 to 9999. Lower numbers appear earlier within a region. Default 1000 for documents. Widgets inherit their grant's order, falling back to 1000. Give related views distinct order values if relative position matters. |
| `open` | No | Default opening policy for actions targeting this view. Choices are `reuse` (default), `new`, `replace`. See editor behavior below. |
| `body` | No | Array of 0–64 ordered blocks for a `document`. Omission yields an empty document. Omit this property on a host widget, even if the array would be empty. |

The complete icon vocabulary is `cluster`, `server`, `cpu`, `gpu`, `layers`, `play`, `plus`, `search`, `settings`, `monitor`, `panel`, `panelBottom`, `panelRight`, `refresh`, `upload`, `download`, `spark`, `info`, `link`, `ai`, `message`, `flash`, `globe`, `package`, `code`, `tools`, `terminal`, `lock` and `key`.

### Navigation and editor lifetime

The [connected host](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/ui/app.jsx) places every document in the center editor. For documents, `reuse` selects the registered editor, `new` creates a separately closable tab with its own instance, and `replace` replaces the active same-owner contribution tab or same-owner document slot when available. Otherwise the workbench selects the target's own editor. An action can override the policy for a single navigation. Contextual arithmetic and Tapis result views use the Tool Playground's editor routing. A hidden visited tab can retain its component state. Withdrawal of the contribution removes its editors and their mounted components.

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

The connected client issues the call on explicit submission. It lists the current caller's MCP tools and checks that the matching tool's `_meta["flexserv.dev/aggregate-contract"].pack.name` equals the contributing owner. It sends the merged arguments through Gateway MCP. For an immediate response it displays `structuredContent` or `content`. For a successful admission with `done: false` and an `operation_id`, it follows `gateway.operations.status` and reads `gateway.operations.result` on completion. A failed status read offers **Resume operation status**. Removing the component or changing credentials aborts its browser requests and polling. The remote operation has its own lifecycle. [Tool form and operation follower](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/ui/contributed-view.jsx)

The v1 grammar exposes these three blocks. Put validation, branching, data transformations and multi-step calls in the pack tool. Bring the resulting structured output back through the action. Use a reviewed NativeShell component when the interaction needs live charts, streaming output, a custom table, nested editable objects or client-side state shared across controls. CSS, scripts, JSX, URLs as navigation targets and arbitrary component props have no fields in the v1 grammar.

## Available components and their owners

Use `document` for a new pack. The table lists specialized views already built into FlexServ-UI. Copying their IDs does not grant them to another namespace. The model pack uses `screen` for its catalog and downloaded models. The connected app already includes those implementations. A custom `screen` declaration cannot load code from a pack.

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

[Trusted grant definitions](https://github.com/tapis-project/FlexServ-UI/tree/main/web/gateway/registry/workbench) · [Gateway owner assignments](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/registry/builtin-workbench.js) · [Pack examples](../../examples/arithmetic/README.md)

## Add a custom NativeShell view

A pack author can ship a new document independently. A new kind of widget requires a reviewed FlexServ-UI release. For example, a live plot needs a host component, a data source and a rule for when it may appear.

1. Agree on the owner, local ID, component name and region. For a dedicated widget, add the exact tuple to the host [registry](https://github.com/tapis-project/FlexServ-UI/tree/main/web/gateway/registry/workbench) and assign the owner in [builtin-workbench.js](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/registry/builtin-workbench.js). Update the [schema](../schemas/gateway-ui-v1.schema.json) when adding a component name. A registry entry alone draws nothing.
2. Implement the view in FlexServ-UI using [NativeShell gallery examples](https://github.com/longbridge/nsh/tree/main/examples/gallery) and the [FlexServ theme and controls](https://github.com/tapis-project/FlexServ-UI/blob/main/gallery.tsx). Trace a similar feature in the [component map](https://github.com/tapis-project/FlexServ-UI/blob/main/docs/connected-workbench.md#what-renders-each-part). For example, follow `recipes` from the registry through `web/gateway/ui/app.jsx`, `web/gateway/components.jsx`, `gateway.tsx` and `App.tsx` to `live-recipes.tsx`. Keep credentials and requests in the Gateway client.
3. Add the matching view to the pack without a `body`. Test the host and pack together with the [connected build and browser tests](https://github.com/tapis-project/FlexServ-UI/blob/main/docs/connected-workbench.md). Check an unauthorized caller, an incorrect owner, tab changes, a failed request and withdrawal during a request. Deploy support before releasing a manifest that requires it. An unknown widget can invalidate every view in that manifest.

For a reusable **document block**, extend the schema and `readBlock` in the [resolver](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/domain/workbench.js), update the [controller](https://github.com/tapis-project/FlexServ-UI/blob/main/web/gateway/ui/contributed-view.jsx) and [NativeShell renderer](https://github.com/tapis-project/FlexServ-UI/blob/main/documents.tsx), and test allowed and rejected inputs. Keep the grammar data-only.

## Diagnose an empty or stale workspace

| Observation | First check |
| --- | --- |
| Settings shows zero UI packs or discovery issues | Expand the pack count. Verify the MCP credential, resource URI, namespace owner, approved digest and namespace-level skill placement. Confirm that the caller can list and read the resource. |
| Discovery shows “resource changed during discovery” | Retry discovery after the rank finishes installing. Compare the UTF-8 bytes with the resource descriptor's SHA-256 and size. |
| “Host widget unavailable for this pack, id, or region” | Compare the owner, local ID, component and region to the grant in the deployed FlexServ-UI build. A syntax-valid file can still fail the owner check. |
| Other packs work, but all views from one pack disappeared after an edit | Check the first error for that namespace. An unknown field, unsupported icon, duplicate ID, foreign tool or missing local target invalidates its manifest as a unit. |
| A button says its tool is unavailable | List tools as the current caller. Verify the exact published name and aggregate contract's pack name. Check the FCS site grant for that tool. |
| A button runs but returns an internal tool error | The view rendered and the call reached the tool path. Inspect the MCP result, operation status and rank logs for the failing tool and its provider or data dependencies. |
| A returned view or model list looks stale | Check the active rank's pack digest and catalog generation, then use **Refresh discovery**. For model catalogs or transfers also inspect the separate model API/tool response and FCS transfer state. |
