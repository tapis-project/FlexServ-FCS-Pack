# Toolset and tool YAML reference

A toolset declares what a family of tools can use. A tool describes one callable contract and how FCS fulfills it. For example, the Cluster pack's `catalog` toolset needs no host resources. Its `views` tool calls a native reader to return an inventoried JSON file. Changing a JSON projection in that tool and allowing an external network call are different edits. The latter also needs a matching toolset ceiling and site connection. [Build your first pack](FIRST_PACK.md) · [Cluster catalog definition](../../packs/workbench-cluster/io/flexserv/ui/cluster/catalog/toolset.yaml) · [Views implementation](../../packs/workbench-cluster/io/flexserv/ui/cluster/catalog/views/tool.yaml)

This chapter covers `apiVersion: fcs.flexserv.tacc/v2`. Keys are case sensitive. Tables say which fields are required and what omission means. Empty lists and maps below are per-field defaults. Conditional requirements come from the FCS compiler as well as the JSON Schemas. For example, the step schema permits omitting `id` because a poll's inner step must omit it, yet a top-level step must supply it. Use `fcs pack lint` to check the assembled definition. [Tool schema](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/schemas/fcs-tool.v2.schema.json) · [Toolset schema](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/schemas/fcs-toolset.v2.schema.json) · [Rust parser](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/schema/tool.rs)

## File location and common fields

`org/example/greeting/catalog/toolset.yaml` below the source root defines `org.example.greeting.catalog`. Its `greet/tool.yaml` defines `org.example.greeting.catalog.greet`. Put the namespace's `pack.yaml` in `org/example/greeting/`. The directory determines the ID. Toolsets are siblings under the namespace. Name segments use lowercase ASCII letters, digits and underscores.

| Field | Presence and type | Meaning |
| --- | --- | --- |
| `apiVersion` | Required string | Exactly `fcs.flexserv.tacc/v2` in both files. |
| `kind` | Required string | `Toolset` in the family definition, `Tool` in each callable definition and native overlay. |
| `metadata` | Required object for a toolset or a full tool | Describes and versions the contract. Omit it from native overlays. |
| `metadata.version` | Required semantic version string | Use a full version, e.g. `1.0.0`. Each tool versions its own contract. A toolset sharing an ID with a linked native toolset must match that toolset's version. |
| `metadata.description` | Required string | Explain the operation and what the caller receives. This text is published to clients. |
| `metadata.labels` | Optional map, default `{}` | String keys and string values for descriptive metadata. Quote values such as `"true"` that YAML might coerce. |

For example, vLLM ships version 2 of `start_rank` inside version 2 of its `deploy` toolset. A caller pins the **tool's** major version. [Tool](../../packs/vllm/io/flexserv/backend/vllm/deploy/start_rank/tool.yaml) · [Toolset](../../packs/vllm/io/flexserv/backend/vllm/deploy/toolset.yaml)

## Optional `settings.yaml`

One `settings.yaml` beside `pack.yaml` can declare portable defaults under
`variables`, `resources`, `connections` and `policies`. Include any subset in
the signed inventory. A setting may reference a site variable such as
`"${site.variables.flexserv_shared_resource_dir}/models"`. Site variables
are shared values. They need no environment export.

The [model defaults](../../packs/model/io/flexserv/model/settings.yaml) and
[download tool](../../packs/model/io/flexserv/model/models/download/tool.yaml)
demonstrate the two sides of a typed setting.

```yaml
# settings.yaml
policies:
  downloads:
    max_calls: 64
```

```yaml
# tool.yaml excerpt
runtime:
  limits:
    calls: "${settings.policies.downloads.max_calls}"
```

Use a whole value for a `${settings.…}` reference. FCS inserts the resolved
value into the tool before checking the tool schema. The quoted expression
above yields an integer. A call-time expression such as `${{params.name}}`
instead reads a caller's input during execution.

The administrator can supply one [override file](../user_guide/LOADING.md#customize-the-model-download-limit)
for all packs. FCS checks overrides when it loads the corresponding ID.
Only an exact ID, existing key path and matching value type replace a
default. An unknown key or a string in place of an integer leaves the
original value intact. Without a settings file a pack exposes no overridable
keys. Site grants and signed ceilings still constrain execution.

## `toolset.yaml`

Both `spec` and `runtime` are optional objects. The defaults below apply independently to each omitted member.

| Field | Presence and default | Meaning |
| --- | --- | --- |
| `spec.components` | Optional list, `[]` | Names of shared FCS runtime components the toolset uses. Each name is a segment. The target binary provides the implementation. |
| `spec.uses_sets` | Optional map, `{}` | Imports existing named resource sets. Map a set name to `fcs` (built in), `site` (site-configured), `connection` (allowable URLs from a named connection), or the dotted ID of a toolset that declares it. |
| `spec.sets` | Optional map, `{}` | Declares named resource sets owned by this toolset. Each entry requires the three fields in the next table. |
| `spec.context` | Optional object | Describes state shared among this toolset's calls in the applicable execution/principal scope. |
| `spec.context.schema` | Optional JSON Schema, default `{type: object}` | Contract for shared state. Declare the properties your steps write through `save.toolset`. |
| `spec.context.initial` | Optional JSON object, `{}` | Initial contents, which must satisfy the context schema. Read with `${{toolctx.toolsetctx.key}}`. |
| `runtime.visible` | Optional boolean, `true` | Default public discoverability of member tools. A tool can override it. |
| `runtime.enabled` | Optional boolean, `true` | Default initial administrative enablement of member tools. |
| `runtime.requires` | Optional object, `{}` | Resource ceiling. Every member's effective requirements must fit. Use the resource shapes below. |
| `runtime.limits` | Optional object, `{}` | Per-field defaults for tool limits. Explicit member limits and enclosing call limits participate in effective enforcement. |
| `runtime.defaults` | Optional map, `{}` | Input property name to JSON default. Applied before validation and policy to tools declaring that property. An explicit caller value takes precedence, including schema-valid `null`. Keep credentials in the credential mechanism. |

| Within `spec.sets.<name>` | Presence | Meaning |
| --- | --- | --- |
| `kind` | Required | `paths` for filesystem patterns, `urls` for outbound destinations, `programs` for executable aliases. Each requirement must reference a set of the matching kind. |
| `description` | Required string | Document what belongs in the set and why the toolset needs it. |
| `value` | Required list or map | For `paths` or `urls`, list allowed pattern strings. For `programs`, map each program alias to one entry below. The value is the widest scope available to narrower policies. |
| `value.<alias>` | One entry per program | Absolute executable path string, `{path: /absolute/path, sha256: …}`, or `{image: /path/to/image.sif}`. The path form requires `path`, the image form requires `image`. Optional `sha256` pins executable bytes with 64 lowercase hexadecimal digits. |

Use a quoted `'@name'` in resource references. A path pattern such as `'${user_root}/models/**'` expands a configured root at load time. A declared set needs a distinct name. Importing a set also gives FCS a source against which to check it. The site owns connections, their destinations and their credentials. [Set and path grammar](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/schema/common.rs) · [Toolset parser](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/schema/toolset.rs)

## `tool.yaml` and its callable contract

| Field | Presence and default | Meaning |
| --- | --- | --- |
| `spec` | Required object on a full definition | Caller-facing contract. |
| `spec.input` | Required JSON Schema | Describe an object using Draft 2020-12. For zero arguments use `{type: object, additionalProperties: false}`. Use `required` for mandatory properties, `items` to type array elements and `additionalProperties: false` to catch misspellings. |
| `spec.output` | Optional JSON Schema, default any JSON | FCS validates returned data. Describe fields later steps or UI bindings read. |
| `spec.errors` | Optional list, `[]` | Document expected error cases. Each entry requires `code` (a framework error name below) and `description` (when this tool returns it). This list documents the contract. Other framework failures can occur. |
| `runtime` | Optional object | Scheduling, resource grants, limits and local policy, detailed below. |
| `roles`, `expect` | Optional maps, both empty | Assign roles to members and request counts. See [Member roles](#member-roles). |
| `steps` | Composite body alternative | Nonempty ordered list. Each entry uses one of the six step kinds below. |
| `result` | Optional for `steps` or within a role branch | JSON value/template projecting the result. Defaults to the last executed step's output. |
| `by_role` | Composite body alternative | Map of declared role name to `{steps: [...], result: …}`. Each branch requires nonempty `steps`. Put its optional `result` in the branch. |
| `program` | Program body alternative | A single executable. Put `args`, `options`, `flags`, `env`, `stdin`, `ready` and `output_parse` alongside it as needed. See [Program launch](#program-launch). |
| `template` | Template-instance body alternative | Relative path inside the namespace's `templates/` directory, optionally prefixed by `templates/`. The compiler expands the instance before resolving its dependencies. |
| `config` | Only with `template`, default `null` | JSON data validated against the template's `config_schema`. Supply it when required by that schema. |

A full definition selects exactly one of `steps`, `by_role`, `program` or `template`. A native overlay occupies the directory of a tool registered in Rust. Supply the common header and the subset of `runtime.visible`, `runtime.enabled` and `runtime.policy` you intend to change. Other overlay fields generate warnings and have no effect. Editing native behavior requires a change to the native implementation.

A template file has two required keys, `config_schema` and `body`. In the body use a whole object such as `{$config: /asset}` to insert the validated config value at that JSON Pointer as literal data. The compiler admits body keys `steps`, `result`, `program`, `spec` and `runtime`, and rejects conflicts with keys already supplied by the instance. The expanded definition goes through the normal load checks. [Template expansion](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/startup/load.rs)

A schema can use a pack-local `$ref` or reference a published tool schema with a major version and pointer, such as `io.flexserv.tutorial.sum.add_mathjs@2#/spec/input`. On string schema nodes, `x-fcs-path: '@set'` checks granted path membership, `x-fcs-enum-from: '@set'` restricts the value to a named set and `x-fcs-secret: true` marks a sensitive input for protected handling. Output schemas cannot mark a field secret. Resource annotations are checked against actual values during admission. [Schema extensions](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/schema/fields.rs)

| `spec.errors[].code` | When to document it |
| --- | --- |
| `InvalidArgument`, `InvalidOutput` | Input violates the contract or tool rules, or output fails the declared schema, respectively. |
| `NotFound`, `Conflict` | A named resource is missing, or the request conflicts with current state. |
| `Timeout`, `Cancelled` | A deadline expires, or cancellation interrupts execution. |
| `Unauthenticated`, `Denied`, `ApprovalRequired` | Identity verification fails, a policy refuses the action, or an approval is needed. |
| `OutOfScope`, `ToolDisabled` | A required resource exceeds the grant, or the administrative switch prevents execution. |
| `BudgetExceeded`, `LimitExceeded`, `DiskFull` | A budget is consumed, an enforced limit is reached, or storage is exhausted. |
| `Network`, `ChecksumMismatch`, `ProcessFailed`, `Internal` | An external communication fails, bytes fail verification, a process fails, or FCS encounters an unexpected failure. |

## Runtime, requirements and limits

| Within `tool.yaml` → `runtime` | Presence and default | Meaning |
| --- | --- | --- |
| `visible` | Optional boolean, toolset value then `true` | Publish the tool to external callers when visible and otherwise eligible. Hidden tools can serve as internal dependencies. |
| `enabled` | Optional boolean, toolset value then `true` | Initial administrative switch. A disabled tool also blocks dependent calls to it. |
| `fanout` | Optional, `single` | Placement hint. `single` permits ordinary member selection, `rank0` requires rank zero. Omit an explicit `fanout` when using `distribute: all`. |
| `distribute` | Optional, `single` | `single` executes on a receiving member. `all` asks the gateway to dispatch to all members of the run, each evaluating its own role. |
| `world` | Optional, `any` | `any` treats ranks independently. `fixed` treats the snapshotted set of ranks as one unit and requires `distribute: all`. |
| `completion` | Optional, `all` | Gateway aggregation rule for members that matched a role. `all` requires all successes, `best_effort` requires at least one, and `{quorum: k}` requires a positive integer number of successes. A threshold met with mixed outcomes is partial. |
| `execution` | Optional, `sync` | `sync` returns the result. `long_running` returns a handle for status, result and cancellation. |
| `idempotency` | Optional, normally `idempotent` | `idempotent` permits safe retries. `at_most_once` identifies work that can have new effects per run. A dependency's effective `at_most_once` propagates to its callers. |
| `requires` | Inferred when possible, required for built network requests and secret bindings | The compiler combines a body's own needs with its callees' needs. A literal program contributes an alias under `@programs`. Declare additional resources such as host file access explicitly. A written declaration must cover the computed needs and fit the toolset ceiling. |
| `limits` | Optional object, `{}` | Per-call budgets, with toolset and FCS defaults. |
| `policy` | Optional object | Adds tool-specific restrictions. See [Tool and program policy](#tool-and-program-policy). |

Both YAML files use the following `requires` fields. All are optional. The long forms below require their `access` or `programs` key. `optional` defaults to `false`. Mark a resource optional only when the tool works without it.

| Field | Accepted value and meaning |
| --- | --- |
| `files` | Path-set map, e.g. `{'@job_dir': write}`. Value `read` permits reads, `write` includes writes. Long form `{access: read, optional: true}`. |
| `http` | URL-set map. Use `read` for reads or `write` for mutating calls. Long form `{access: read, credential: token, optional: true}`. Optional `credential` names an input property marked `x-fcs-secret: true`. |
| `exec` | Program-set map, e.g. `{'@programs': [wc]}`. Long form `{programs: [wc], optional: false}`. List the exact executable aliases the tool may launch. |
| `host` | `read` permits access to host information and metrics. |
| `bashkit` | `shell` permits BashKit scripts. `python` includes shell plus the embedded Python capability when available. |
| `secrets` | Map local aliases to vault keys. For example, `{tapis_token: tapis.access_token}` introduces `${{secret.tapis_token}}` for auth slots. Store the key name here. |

| Within `limits` | Type and framework default | Meaning |
| --- | --- | --- |
| `wall_clock` | Duration, `10m` | Maximum time for the call. Use a whole number and `s`, `m`, `h` or `d`. |
| `memory` | Byte size, unset | Memory for processes and scripts. Sizes use whole numbers with `B`, `KiB`, `MiB`, `GiB` or `TiB`. |
| `processes` | Nonnegative integer, unset | Maximum concurrent processes in scope. |
| `output` | Byte size, `1MiB` | Largest returned result. |
| `http_bytes` | Byte size, unset | Outbound HTTP byte budget counting transmitted and received bytes. Transport and connection limits may also apply. |
| `calls` | Nonnegative integer, effective default `256` | Shared call budget across the whole tree, including repeated calls made by polls. |

Each omitted limit field takes the toolset default and then the framework default. Enclosing calls and submitted call limits can further tighten each field. [Requirements](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/core/requires.rs) · [Limit combination](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/core/limits.rs)

## Member roles

Roles let a single published tool coordinate different work on different members. The following body fragment requires one frontend and assigns the remaining eligible members to a worker role. The gateway resolves counts before dispatch when the tool declares `expect`.

```yaml
runtime: {distribute: all, world: fixed}
roles:
  frontend: {when: "fcs.rank == 0", description: Handles client requests}
  worker: "node.gpu.count >= 1"
expect: {frontend: 1, worker: "1+"}
```

| Location | Shape and behavior |
| --- | --- |
| `roles.<role>` | A CEL predicate string, or an object with required `when` (predicate string) and optional `description`. The first matching entry in written order wins. A member matching none receives reserved role `none`, returns skipped and runs no steps. |
| `expect.<role>` | Exact nonnegative count `N`, at least `"N+"`, or inclusive range `"N-M"`. Requires a declared role and `runtime.distribute: all`. |
| `steps[].only` | Optional list of declared roles that run this step. Default is every participating role. |
| `steps[].roles.<role>` | `skip` skips this step. On a call step, an object can replace any of `tool`, `input`, `save`, `progress` for that role. Omitted keys retain the step value. The replacement shares the step ID. |
| `by_role.<role>.steps`, `by_role.<role>.result` | Each role gets its own sequence and optional result. Inside such a branch all steps already belong to that role, so omit `only` and step-level `roles`. |

Use `fcs.rank` and `fcs.size` for global rank and member count, `fcs.local_rank` for rank within a node, and `node.id`, `node.index`, `node.count`, `node.hostname` for node identity and placement. Hardware facts are `node.cpu.cores`, `node.cpu.model`, `node.gpu.count`, `node.gpu.model`, `node.gpu.vram_bytes` and `node.memory.bytes`. `node.ingress.<purpose>` is a site-defined eligibility fact (`unknown`, `ineligible`, `eligible`, `verified`, `unreachable`). Predicates can also read validated `params` and binary size constants `KiB`, `MiB`, `GiB`, `TiB`. Unknown facts are null. Design later steps to tolerate a skipped predecessor's null output when their roles overlap only partially. [Role parser and evaluator](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/schema/roles.rs)

## Data expressions

Use `${{params.name}}` to read validated input, `${{steps.read.rows[0].name}}` to read an earlier result, `${{toolctx.vars.key}}` to read a value saved for this invocation, and `${{toolctx.toolsetctx.key}}` to read shared context. FCS exposes call metadata under `fcs`, including `rank`, `size`, `role`, `call_id` and `root_call_id`. The call site determines the available roots. Policy can evaluate numeric bounds using host facts. Secret references are available only in designated auth slots.

A whole expression keeps its JSON type. Thus `input: "${{params}}"` passes an object. In `"read ${{params.name}}"` the replacement has to render as text. Use `json(x)` for serialization, `default(x, y)` for a missing value, and `number(x)`, `decimal(x)`, `bool(x)` or `string(x)` for conversions. Write `$${{` to produce a literal `${{`. Substituted data is evaluated once. Launch arguments, call inputs and step results are data templates. The `when` and policy `where` fields take CEL. Use a BashKit step or a registered native tool for general computation. [Expression grammar](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/schema/template.rs)

## Composite steps

Top-level and branch steps require `id`. Use a segment name such as `fetch_metadata`. References point only to earlier steps in the same execution order. `kind` defaults to `call`. It selects the fields accepted by that step. A REST step with a call's `input`, for example, fails parsing.

| Shared field | Presence and meaning |
| --- | --- |
| `id` | Required on each ordinary step. Use distinct IDs within a role's sequence. `steps.<id>` exposes its output. |
| `kind` | Optional. One of `call`, `rest`, `mcp`, `process`, `bashkit`, `poll`. |
| `progress` | Optional JSON value/template. Its rendered value accompanies the progress event when the step starts. |
| `save` | Optional object. Optional maps `tool` and `toolset` default to `{}`. Each map assigns a context key a rendered JSON value after the step succeeds. The current step's output is then available. |
| `only`, `roles` | Optional execution guards and call overrides described under member roles. |

### Call another FCS tool

| Field | Presence and meaning |
| --- | --- |
| `tool` | Required literal `toolset.tool@major` within the caller namespace, full `namespace.toolset.tool@major`, or `.toolset.tool@major` for an absolute top-level toolset. The compiler resolves this dependency at load. |
| `input` | Optional JSON value/template, default `{}`. Must render to arguments accepted by the selected tool. |
| `select` | Optional object for runtime choice among a fixed set. Requires `value`, a template evaluating to a string, and `cases`, a nonempty map of nonempty string keys to pinned tool references. Every case is resolved at load. `tool` remains required. An unmatched key fails the call. |

Use this kind when an installed tool already implements the operation. Each child executes under the enclosing call's resource scope and budgets. [Working call projection](../../packs/workbench-cluster/io/flexserv/ui/cluster/catalog/views/tool.yaml)

### Call a REST endpoint

`caller` is optional and defaults to `http`, the generic HTTP client. Choose `tapis` for the Tapis adapter. `request` is required. An inline object can use either an explicit route or a named Tapis operation. Both forms support the optional step-level `auth` below.

| Within `request` | Presence and meaning |
| --- | --- |
| `connection` | Required literal site connection name. It supplies the base URL, TLS and site authorization. Declare the corresponding URL set in the grant. |
| `method` | Required for a route. Uppercase HTTP method permitted by the connection and adapter, e.g. `GET` or `POST`. |
| `path` | Route only, optional list of text templates, default `[]`. Each item becomes one separately encoded path segment. |
| `query` | Route only, optional map of query parameter names to text templates, default `{}`. |
| `body` | Route only, optional object requiring `type` and `value`. `type` is `json` or `text`, and `value` is the JSON value or text template to send. |
| `operation` | Required for a Tapis operation, with `caller: tapis`. Names an operation in the FCS Tapis operation catalog. |
| `params` | Operation only, optional JSON/template, default `{}`. Supplies the named parameters of that operation. |
| `response` | Optional, default `json`. `json` parses JSON, `text` returns text, `file` stores an artifact, `sse` requests event streaming, and `sensitive` requests protected capture. Streaming and sensitive capture require runtime support. Sensitive HTTP capture also requires a host capture profile. |

Typical responses expose `status`, `headers` and `body`. For a concrete example, the Tapis create tool posts a JSON definition and passes the response to a checker. [Tapis app creation](../../packs/tapis/io/tapis/apps/create/tool.yaml) · [Tapis operation catalog](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/schemas/tapis-operations.json)

### Call or list tools on another MCP server

| Field | Presence and meaning |
| --- | --- |
| `action` | Required. `list` performs `tools/list`, `call` performs `tools/call`. |
| `request` | Required. For the inline form, supply the fields below. |
| `request.connection` | Required string naming the site-approved MCP connection. |
| `request.tool` | Required for `action: call`. The literal remote MCP tool name. For `list`, supply just the connection. |
| `request.arguments` | Optional call input object/template. Use `{}` for a remote tool that takes no arguments. |
| `auth` | Optional auth slot, subject to the connection's delegation settings. |

Read structured remote call results through `${{steps.remote.response.structuredContent}}` if the step ID is `remote`. For both `rest` and `mcp`, `request` can alternatively be **one whole expression**, such as `"${{steps.prepare}}"`. Its value must be a valid request for the chosen adapter. Declare `runtime.requires` explicitly for built requests. FCS cannot infer their destinations from the YAML. The runtime validates the rendered request and the effective grant. Use an inline request when the route is known at authoring time. [Network request compiler](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/framework/fcs_pack/compile.rs)

### Attach credentials to a network step

| Within `auth` | Presence and meaning |
| --- | --- |
| `inject` | Required object in a supplied auth slot. Use `{}` for header passthrough alone. |
| `inject.headers` | Optional map, `{}`. Named request headers to populate using the declared credential, e.g. `X-Tapis-Token: "${{secret.tapis_token}}"`. |
| `inject.query` | Optional map, `{}`. Adds named query parameters to a static request. Use where the service specifically requires query credentials. |
| `header_passthrough` | Optional list, `[]`. Incoming request headers eligible for delegation. |
| `required_headers` | Optional list, `[]`. Required header names after auth preparation. A missing one fails the call. |
| `priority` | Optional, `header`. `header` chooses a passed-through identity first, `credential` prefers the vault identity. A failed request is not retried under the other identity. |
| `body` | Optional map, `{}`. Each key is a JSON Pointer into a static JSON request body, each value a declared secret expression. The pointer's parent object must exist. |

The `requires.secrets` binding may also name a runtime secret handle input using `${{params.<field>}}`. The tool refers to its local alias in `auth`. A host connection and policy must permit the delegation. [Working secret-handle example](../../packs/tapis/io/tapis/systems_credentials/register/tool.yaml) · [Auth contract](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/docs/developer/AUTH_SCHEMA.md)

### Run a pack script

| Within a `bashkit` step | Presence and meaning |
| --- | --- |
| `script` | Required path below the tool's own `scripts/` directory, e.g. `scripts/run.sh`. Include the UTF-8 source file in the pack inventory. Paths cannot be absolute or contain `.`, `..` or empty components. |
| `input` | Optional JSON/template, default `{}`. The script reads `$FCS_INPUT_JSON` and emits one JSON value on stdout as the step result. |
| `uses` | Optional map, `{}`. Bind literal shell command aliases to major-pinned FCS tools. These become load-time dependencies and calls are checked like other child tool calls. |
| `export_env` | Optional list of environment variable names, `[]`. Names eligible for forwarding from the script to its child tool calls. The current host compiler permits only the fixture variable `TEST_BASHKIT_ENV`. Pass application data through `input`. |
| `workspace` | Optional template yielding an invocation-owned workspace reference (for example from a preceding workspace operation). Mounts that workspace for this script. Omit explicit mounts when supplying a workspace. |
| `mounts` | Optional list, `[]`. Each mount requires `from` (granted path set). Optional `path` selects a directory inside it, defaulting to the set roots. Supply `to` when selecting a `path`. Otherwise `to` defaults to the source path. Both accept text templates. Guest destinations require site approval and must be disjoint. `mode` defaults to `ro`, or use `rw` with a write grant. |

This is the extension point for custom data transformations, conditional sequences and bounded loops. Declare `requires.bashkit`, keep resource access in declared mounts or tool calls, and validate the JSON your script prints against `spec.output`. [Script calling example](../../packs/tapis/io/tapis/apps/create/tool.yaml) · [Script runtime](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/framework/bashkit_runtime.rs)

### Run a process or poll for a condition

A `process` step takes one kind-specific field, required `launch`, containing the [program launch fields](#program-launch). It runs to exit. To start a service and return a handle use the native `io.flexserv.base.proc.start` contract.

| Within a `poll` step | Presence and meaning |
| --- | --- |
| `step` | Required inner step. It can use any kind except another `poll`. Omit inner `id`, `save`, `progress`, `only`, and `roles`. The outer step owns those. Poll an idempotent, host-permitted operation. |
| `until` | Required object with `pointer` (JSON Pointer into each attempt's output) and exactly one test. `equals` checks JSON equality, including explicit null. `in` checks membership in a list. `exists` checks presence (`true`) or absence (`false`). The empty pointer addresses the whole result. |
| `interval` | Required duration between attempts, e.g. `2s`. |
| `max_attempts` | Required nonnegative integer attempt budget. Use a positive value to permit work. Each nested call also consumes the shared call budget. |
| `attempt_timeout` | Optional duration capping one attempt. |
| `timeout` | Optional duration capping the entire loop within the enclosing call's deadline. |
| `on_exhaustion` | Optional, `error`. Exhausting attempts yields a failure. `return_last` yields the last observation if there is one. |

```yaml
# Body fragment. catalog.status@1 must be a declared, available dependency.
steps:
  - id: wait
    kind: poll
    step: {tool: catalog.status@1, input: {id: "${{params.id}}"}}
    until: {pointer: /state, equals: ready}
    interval: 2s
    max_attempts: 5
    on_exhaustion: return_last
result: "${{steps.wait}}"
```

## Program launch

Use the same launch object under `steps[].launch` for `kind: process`, or at the root of a program tool. Give programs structured arguments and constrain them under `runtime.policy.exec`. A scalar option, a valueless flag and a positional argument are interpreted differently by the encoder.

| Launch field | Presence and meaning |
| --- | --- |
| `program` | Required literal program alias in the declared program set, or a verified bundled executable such as `bin/hfget` relative to the tool. A host program must exist and be approved on the execution member. |
| `args` | Optional ordered list of positional text templates, `[]`. One item becomes one positional argument. |
| `options` | Optional map, `{}`. Exact option tokens map to JSON values/templates. For example, `{'--count': '${{params.count}}'}`. An array repeats an option. Wrap an array as `{json: [...]}` to pass it as a single JSON argument when the option spec accepts JSON. |
| `flags` | Optional list, `[]`. Valueless switch names such as `[-c]`. The encoder emits positional arguments, then sorted options, then sorted flags. |
| `env` | Optional map, `{}`. Environment name to text template. The effective program policy can restrict permitted names. |
| `stdin` | Optional text template supplying the bytes written to the child's standard input. |
| `ready` | Optional readiness probe object in the launch schema. Program tools and composite process steps run to exit, and the pack compiler rejects a supplied probe on these forms. Supply it in a native service launch that supports readiness, such as `io.flexserv.base.proc.start`. |
| `output_parse` | Optional object. Omit it to receive the process result, including captured output and exit status. Include it to extract a typed value from one stream. |
| `output_parse.from` | Optional, `stdout`. Choose `stdout` or `stderr` as the stream to parse. |
| `output_parse.format` | Required in `output_parse`. `json` expects one JSON value, `text` returns the whole stream, `lines` returns a list of lines, `number` parses a trimmed number. |
| `output_parse.into` | Optional string. Wrap the parsed value under this property name, e.g. `{format: number, into: bytes}` returns `{"bytes":42}` for output `42`. |

This program body passes input to a declared site executable and gives downstream tools an integer they can consume directly.

```yaml
# Body fragment for a program tool with an approved wc executable.
program: wc
flags: [-c]
stdin: "${{params.text}}"
output_parse: {from: stdout, format: number, into: bytes}
```

For service launches, select exactly one readiness probe form. Each `port` names a port slot assigned to the service. `{http: {port: api, path: /health, expect: 200}}` sends an HTTP GET and matches a status. `port` and `path` are required, `expect` defaults to 200. `{tcp: {port: api}}` requires a successful TCP connection. `{log: {pattern: 'ready'}}` requires a matching log line using the given regular expression. [Structured launch](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/schema/launch.rs) · [Run-to-exit check](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/framework/fcs_pack/compile.rs) · [Process handles and readiness](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/docs/developer/PROCESS_RUNNER.md)

## Tool and program policy

A policy inside a tool narrows what its execution may do. The effective site, profile, ancestor and tool restrictions still apply. Two controls have similar names. `runtime.requires.exec` identifies programs the tool needs from a named set. `runtime.policy.exec` adds rules for launching an individual program alias.

| Within `runtime.policy` | Presence and meaning |
| --- | --- |
| `effect` | Optional tool-level effect. `allow` permits a call under other applicable checks. `ask_once` requires approval reusable within the policy/profile/tool approval scope. `ask` requires approval for the call. `deny` refuses it. Omitting the field leaves the prior effect in force. |
| `exec` | Optional map, `{}`. Each program alias maps to a launch effect (`allow`, `ask` or `deny`) or the rules object below. |

| Within `exec.<program>` rules | Presence and meaning |
| --- | --- |
| `args` | Optional object. When present, requires `allow`, a list of patterns. Each positional argument must match an allowed glob or an approved path selected by `@set`. An empty allow list admits no positional arguments. |
| `options` | Optional map, `{}`. Each exact option name maps to a launch effect or an option value rule described below. Other layers can still constrain an option omitted here. |
| `flags` | Optional object. Optional lists `allow`, `ask` and `deny` name valueless switches (each defaults to `[]`). Optional `default` (`allow`, `ask`, `deny`, default `allow`) handles unlisted flags in this layer. The runner checks deny first, then ask, then allow. |
| `env_allow` | Optional list of variable-name globs. With a list present, each launch environment key must match one. An explicit empty list allows no names. |
| `option_style` | Optional, effective default `equals`. `equals` encodes `--name=value` as one argument, `space` encodes `--name value` as two. Applicable layers must agree. |
| `sandbox` | Optional object. Constrains process placement and isolation as described below. |

| Within `options.<option>` value rule | Meaning (all optional) |
| --- | --- |
| `enum` | Allow only the listed JSON values. |
| `min`, `max` | Inclusive numeric bounds. Use a numeric literal or a template resolving to a number from the permitted host facts. |
| `pattern` | Require a string matching a JSON Schema regular expression. Anchor the expression when the whole string must match. |
| `path_set` | Bind a path-valued option to a named granted path set. |
| `schema` | JSON Schema to validate the whole option value, useful for structured arguments. |
| `paths` | Map JSON Pointers within the option value to granted path sets, e.g. `{'/directory': '@model_store'}`. The empty pointer selects the entire value. |
| `where` | CEL predicate over `value` and available `host` facts. It must return true. Use it for a condition the static value rules cannot express. |

```yaml
# Fragment of a program tool's runtime block, after declaring its program set.
policy:
  exec:
    wc:
      args: {allow: []}
      flags: {default: deny, allow: [-c]}
      env_allow: []
```

### Sandbox fields

| Within `sandbox` | Presence and meaning |
| --- | --- |
| `backend` | Optional single name or ordered nonempty list of `basic`, `bwrap`, `apptainer`. The runner selects an available compatible backend permitted by all layers. Ordinary site executables default to Bubblewrap, SIF images to Apptainer. `basic` must be approved for workloads requiring only base process controls. |
| `require` | Optional list, `[]`. Required host capabilities chosen from `base`, `cgroup`, `bwrap`, `apptainer`. A missing requirement blocks the launch. |
| `harden` | Optional list, `[]`. Recognized hardening names are `seccomp` and `landlock`. Actual support depends on the probed host and backend. The present site reporting marks Landlock unavailable. |
| `network` | Optional `none` (isolated) or `host` (site-approved host networking). Inheritance can require isolation. |
| `mounts` | Optional list. Each entry requires `from` (a resource set). Optional `to` sets the guest destination, defaulting to the source path. Optional `mode` is `ro` (default) or `rw`, with a corresponding grant. Explicit lists intersect across layers. An empty list admits no set mounts. |
| `tmpfs` | Optional list, `[]`. Guest paths for temporary in-memory filesystems. The backend validates destinations. |
| `devices` | Optional list. Names approved devices, such as `gpu` or individual granted device nodes. Effective lists intersect. GPU access also requires an applicable allocation. |
| `workdir` | Optional path. Constrains the process working directory. Applicable layer settings must be compatible. |
| `bwrap` | Optional backend-specific object. See the following fields. |
| `apptainer` | Optional backend-specific object. See the following fields. |

| Backend-specific field | Presence and meaning |
| --- | --- |
| `bwrap.dirs` | Optional list, `[]`. Additional guest directories to create. |
| `bwrap.symlinks` | Optional map, `{}`. Guest link path to target. Relative targets resolve against the link's parent. |
| `bwrap.hostname` | Optional private hostname. The runner accepts 1–63 ASCII alphanumeric or hyphen characters. |
| `bwrap.as_pid_1` | Optional boolean, `false`. Request running the child as PID 1 in its PID namespace. |
| `bwrap.disable_userns` | Optional boolean in the YAML schema. The current process runner sets the isolation spec to disable further user namespaces and provides no tool-level override of that setting. |
| `apptainer.image` | Optional named set. Requires the selected image path to be covered by the grant. |
| `apptainer.writable_tmpfs` | Optional boolean, `false`. Request a temporary writable overlay for the container. |
| `apptainer.userns` | Optional string, accepted values `auto` and `required`. The current launcher uses a user namespace. The runtime validates the supplied mode. |

For a bundled executable, the release inventory pins the file. An isolating backend presents verified program assets under `/fcs/tool`. Grant and exercise the program under the same site policy the deployment will use. For more substantial examples compare the shipped arithmetic program tool, template instance and script-backed workflows. [Program rules](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/schema/launch/policy.rs) · [Runner enforcement](https://github.com/tapis-project/FlexServ-FCS/blob/b1d426f/src/framework/process_runner/mod.rs) · [Arithmetic examples](../../examples/arithmetic) · [Qualify a pack](QUALIFY_A_PACK.md)
