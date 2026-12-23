# FlexServ Capability Server (FCS) Design Document v2

> Canonical copy: `FlexServ_harness/spec/FCS-DESIGN-V2.md`. The copies in FlexServ-FCS and FlexServ-FCS-Pack are kept byte-identical to it.

Nov 23, 2026 · @Wei Zhang

# Part I. What FCS is

## 1. What FCS is

FCS is one Rust binary per node of a FlexServ HPC job that runs a small, schema-checked set of MCP tools for the FlexServ Agent Engine (FAE) under its own policy. Only FAE's deterministic workflow engine can call it, every call is signed, and the LLM can only choose among options that engine offers. FAE runs in the FlexServ gateway on the job's head node. It is the only coordinator: it sends each call to every FCS it selects (every FCS of the run by default) and merges their results. No FCS is a head and no FCS calls another FCS to run a tool.

This revision keeps the v1 design's layering, signed-call protocol, policy layers and FCS-Pack layout, and settles how they land on the current implementation (v0.13, pack format v1alpha3). The main changes from v1 of this document:

- Native tools are **Rust-first**. A YAML file beside a native tool may only override `visible`, `enabled` and a narrowing `policy`.
- Visibility and availability are **two switches**, `visible` and `enabled`, replacing exposed / internal / hidden. An admin can disable a tool at run time.
- Every tool runs inside **one execution loop** (`init` / `step` / `finish`) that checks `enabled`, cancellation and deadlines between iterations and steps.
- There is **no vLLM-specific launch tool**. One generic launcher takes a structured launch spec (program, positional args, options including JSON values, flags, env), and the sandbox is a typed per-program block for bwrap, Apptainer or BashKit.
- **Signed calls sit on top of the existing per-run mTLS**, instead of replacing it with self-signed certificates.
- Policy is **one schema with built-in defaults**, so most jobs need no policy file. It is evaluated natively, with CEL only in `where` clauses and rules; there is no Cedar.

vLLM model download and deployment remains the worked example.

**Goals**

- One FCS binary per node; no root, no site daemons; works inside a Slurm job on TACC systems (Vista, LS6, Stampede3).
- FCS is the policy enforcement point. It never trusts FAE's judgment, only FAE's signature.
- Primitives are Rust-only and invisible. Only tools are exposed over MCP, each with its own `visible` and `enabled` state.
- Native tools are defined once, in Rust. Composite and program tools are defined once, in YAML.
- Running on every rank is a tool property (`distribute: all`), so a distributed download or a multi-node launch is one call from the agent's side.
- Deterministic planning: the LLM chooses among options; Rust code computes them.
- Defaults that work: a pack or job states only what it narrows.

**Non-goals**

- No generic exec or shell tool over MCP. Scripts run only inside BashKit and never come from the LLM.
- No multi-tenant isolation inside a job. All ranks and every process they start belong to the job owner.
- Not a scheduler. Slurm allocates nodes and GPUs; FCS uses only what the job already holds.
- No backward compatibility with v1alpha3 packs or configuration. The current format is replaced, not migrated.

**Design principles**

- Deny by default at every layer. A call that no policy allows is refused, and a primitive given no grant does nothing.
- Capabilities in the type system. A tool reaches a primitive only through a `Grant` the enforcement point created for this call.
- Everything is hashed. Tool definitions, schemas generated from Rust, toolsets, skills, policy and packs go into one manifest whose hash every rank must agree on.
- Narrow, don't widen. Each policy layer can only restrict the one before it.
- Same layout on every node. Rank is data, not code.
- Structured, not textual. Launch specs, sandbox settings and policy rules are typed, so policy checks keys and values, never rendered command lines.

## 2. Tool layers: L0, L1, L2

Every capability in FCS lives at one of three layers. A layer may use only the layers below it, and every use goes through the same dispatcher, so the enabled check, grant narrowing, budgets and audit apply at every level.

| Layer | What it is | Written in | Over MCP | Examples |
| --- | --- | --- | --- | --- |
| **L0 primitive** | The only code that touches the operating system: `exec` (processes), `fs` (files), `http` (outbound requests), `host` (host facts and metrics) and `bashkit` (in-process scripts). Each call takes a `Grant` and re-checks it at the OS boundary | Rust, inside FCS | Never | `fs.read`, `exec.spawn`, `http.send` |
| **L1 native tool** | A Rust tool built on primitives through `ctx`. Its schema, `requires` and limits come from the macros (Section 13). It ships in the FCS binary or in a native extension of the official pack | Rust | When `visible` | `hf_hub.download_shard`, `io.flexserv.base.proc.start`, `io.flexserv.base.host.info` |
| **L2 pack tool** | A YAML tool in a pack: a composite of steps, a program, a BashKit script, or a REST or MCP call through a connection | YAML (Sections 4 to 9) | When `visible` | `io.tapis.apps.create`, the arithmetic demo |

Rules between layers:

- **Only L0 reaches the OS.** An L1 tool asks `ctx` for a primitive handle and gets one scoped to its grant. An L2 tool never runs Rust: its `rest`, `mcp`, `process` and `bashkit` steps are executed by FCS on primitives, and a pack's own executables run only through `exec`, inside a sandbox.
- **Calls go down or sideways, never around.** L2 calls L1 or other L2 tools by id; L1 calls declared dependencies through `ctx.call`. Neither can call an L0 primitive the grant does not cover, and neither can call an undeclared tool.
- **Each layer can wrap the one below.** A pack can re-publish an L1 tool by overlay (visibility, enablement, narrower policy) or wrap it in a new L2 tool with its own schema (Section 13). That is how the official FCS pack exposes essential capabilities without forking Rust code.

The official FCS pack is an ordinary pack: it carries the YAML overlays and L2 tools for the essential capabilities (files, processes, HTTP, HF Hub, Tapis, vLLM), on top of L1 tools compiled into the FCS binary. Third-party packs work the same way and get the same checks.

### Layers

| Layer | What it is | Over MCP | Examples |
| --- | --- | --- | --- |
| L0 Primitives | Five Rust modules: four touch the OS, the fifth is the BashKit script interpreter. Each takes a `Grant` and returns Rust types | Never | `exec`, `fs`, `http`, `host`, `bashkit` |
| L1 Components | Rust libraries built on primitives; reusable, may hold state | Never | HF Hub client, recipe parser, argument-set model, process supervisor, connection client |
| L2 Tools | Typed functions: native (Rust), composite (YAML steps) or program (YAML wrapper around one program); grouped into toolsets | When `visible` | `hf_hub.download_shard`, `plan.compose`, `io.flexserv.base.proc.start` |
| L3 Skills | Read-only directory of workflow descriptions served to FAE | As resources, not tools | `flexserv/deploy-vllm`, `hf_hub/download-model` |

No tool is callable by the LLM. A visible, enabled tool is callable over MCP by FAE's workflow engine, the only caller FCS accepts. An invisible, enabled tool can only run as a step of another tool on the same rank. Section 6 defines the four combinations.

## 3. Your first tools: four ways to add, two ways to sum

This tutorial builds one small toolset, `io.flexserv.tutorial.sum`, that computes `a + b` four different ways and then sums the four answers. Each leaf shows one way to build a tool; the two sums show the two ways to compose them.

| Tool | Layer | How it computes |
| --- | --- | --- |
| `add_script` | L1 native | Runs Python and `bc` inside BashKit, the in-process sandbox, and cross-checks them |
| `add_bc` | L1 native | Runs the host's `bc` through the `exec` primitive, in a sandbox |
| `add_mathjs` | L2 YAML | Calls the math.js web API (`https://api.mathjs.org/v4/`) through a REST connection |
| `add_remote` | L2 YAML | Calls the `add` tool of a remote MCP server (`https://api.sondahub.com/mcp`) |
| `sum_all` | L2 YAML | Calls the four leaves in order and adds their results |
| `sum_parallel` | L1 native | Calls the four leaves at once and adds their results |

With `{"a": 10, "b": 20}` every leaf returns `{"value": 30}` and both sums return `{"total": 120, ...}`.

### Step 0: layout

```text
FlexServ-FCS/src/tools/io/flexserv/tutorial/sum/   # Rust: L1 tools
  mod.rs              # the toolset and module list
  add_script.rs
  add_bc.rs
  sum_parallel.rs
pack/io/flexserv/tutorial/sum/                       # YAML: the pack side
  toolset.yaml
  schemas/operands.json
  schemas/value.json
  add_mathjs/tool.yaml
  add_remote/tool.yaml
  sum_all/tool.yaml
  sum_all/scripts/total.sh
```

Every leaf shares one input and one output schema:

```json
// schemas/operands.json
{ "type": "object", "additionalProperties": false, "required": ["a", "b"],
  "properties": { "a": { "type": "number" }, "b": { "type": "number" } } }

// schemas/value.json
{ "type": "object", "additionalProperties": false, "required": ["value"],
  "properties": { "value": { "type": "number" } } }
```

### Step 1: the toolset and its connections

The toolset sets the ceiling for everything in it. Its sets come from the connections and from the site's `@programs` list.

```yaml
# pack/io/flexserv/tutorial/sum/toolset.yaml
apiVersion: fcs.flexserv.tacc/v2
kind: Toolset
metadata: { version: 1.0.0, description: Tutorial - add two numbers four ways, then sum the results. }
spec:
  uses_sets:
    mathjs: connection
    sondahub: connection
    programs: site
runtime:
  visible: true
  requires:                    # the most any tool here may require
    http:    { "@mathjs": write, "@sondahub": write }   # write: both use POST
    exec:    { "@programs": [bc] }
    bashkit: python
  limits: { wall_clock: 30s }
```

The two connections are not in the pack. The site administrator adds them to `site.connections` (Section 7), and the site's `@programs` set must list `bc`:

```yaml
# site.connections (site-owned)
connections:
  mathjs:
    protocol: rest
    base_url: https://api.mathjs.org
    allow: ["https://api.mathjs.org/v4/"]
    methods: [POST]
    redirects: none
    limits: { total_seconds: 10, response_bytes: 64KiB }
  sondahub:
    protocol: mcp
    base_url: https://api.sondahub.com/mcp
    allow: ["https://api.sondahub.com/mcp"]
    remote_tools: [add]        # the only remote tool this connection may call
    limits: { total_seconds: 10, response_bytes: 64KiB }
```

### Step 2: a native tool that runs a BashKit script (`add_script`)

A native tool states what it needs in the macro, then asks `ctx` for the primitive. Here the primitive is BashKit with Python enabled. The script computes the sum twice, once in Python and once with BashKit's `bc` builtin, and prints one JSON object.

```rust
// src/tools/io/flexserv/tutorial/sum/add_script.rs
use flexserv_fcs::prelude::*;

#[fcs_tool_input]
pub struct Operands { pub a: f64, pub b: f64 }

#[fcs_tool_output]
pub struct Value { pub value: f64 }

#[derive(serde::Deserialize)]
struct Both { py: f64, bc: f64 }

const SCRIPT: &str = r#"
py=$(python3 -c 'import json, os; p = json.loads(os.environ["FCS_INPUT_JSON"]); print(p["a"] + p["b"])')
bc=$(echo "$FCS_INPUT_JSON" | jq -r '"(\(.a))+(\(.b))"' | bc -l)
jq -n --arg py "$py" --arg bc "$bc" '{py: ($py | tonumber), bc: ($bc | tonumber)}'
"#;

/// a + b, computed by Python and by bc inside BashKit, cross-checked.
#[fcs_tool(
    toolset = super::ToolSet,
    name = "add_script",
    version = "1.0.0",
    runtime(
        idempotency = "idempotent",
        requires(bashkit = "python"),
        limits(wall_clock = "5s", output = "4KiB"),
    ),
)]
pub struct AddScript;

impl ToolExecution for AddScript {
    type Input = Operands;
    type Output = Value;
    type State = (Operands, f64);

    fn init(&self, _ctx: &ToolCtx<'_>, input: Operands) -> ToolResult<Self::State> {
        Ok((input, 0.0))
    }

    async fn step(&self, ctx: &ToolCtx<'_>, s: &mut Self::State) -> ToolResult<Flow> {
        let out = ctx
            .bashkit()                                   // L0 handle, scoped to this call's grant
            .run(SCRIPT, json!({ "a": s.0.a, "b": s.0.b }))
            .await?;
        let both: Both = serde_json::from_str(&out.stdout).context("script output")?;
        if (both.py - both.bc).abs() > 1e-9 {
            return Err(ToolError::new(ErrorCode::Internal, "python and bc disagree"));
        }
        s.1 = both.py;
        Ok(Flow::Done)
    }

    fn finish(&self, _ctx: &ToolCtx<'_>, s: Self::State) -> ToolResult<Value> {
        Ok(Value { value: s.1 })
    }
}
```

What FCS does for you:

- It refuses `ctx.bashkit()` unless the grant includes `bashkit: python`, and builds a fresh interpreter whose filesystem, network and limits come from that grant.
- It passes the input as `$FCS_INPUT_JSON`, as for any BashKit step. No process starts, so this works on any node.
- `.context(...)` turns any parse failure into `Internal` with the context attached (Section 12, Error model).

### Step 3: a native tool that runs a host program (`add_bc`)

This tool uses `exec` instead. `bc` is named, not pathed: FCS resolves it through the site's `@programs` set and runs it under the sandbox that policy selects (Section 20).

```rust
// src/tools/io/flexserv/tutorial/sum/add_bc.rs
use flexserv_fcs::prelude::*;
use super::{Operands, Value};

/// a + b with the host's bc, through the exec primitive.
#[fcs_tool(
    toolset = super::ToolSet,
    name = "add_bc",
    version = "1.0.0",
    runtime(
        idempotency = "idempotent",
        requires(exec("@programs" = ["bc"])),
        limits(wall_clock = "5s", output = "4KiB", processes = 1),
    ),
)]
pub struct AddBc;

impl ToolExecution for AddBc {
    type Input = Operands;
    type Output = Value;
    type State = (Operands, f64);

    fn init(&self, _ctx: &ToolCtx<'_>, input: Operands) -> ToolResult<Self::State> {
        Ok((input, 0.0))
    }

    async fn step(&self, ctx: &ToolCtx<'_>, s: &mut Self::State) -> ToolResult<Flow> {
        let out = ctx
            .exec("bc")                                  // resolved through @programs, never a raw path
            .arg("-l")
            .stdin(format!("({})+({})\n", s.0.a, s.0.b))
            .run()                                       // sandboxed; waits for exit, honours the deadline
            .await?
            .success()?;                                 // non-zero exit becomes ProcessFailed
        s.1 = out.stdout.trim().parse().context("bc output")?;
        Ok(Flow::Done)
    }

    fn finish(&self, _ctx: &ToolCtx<'_>, s: Self::State) -> ToolResult<Value> {
        Ok(Value { value: s.1 })
    }
}
```

The same tool can be written in YAML with no Rust at all: the `add` program tool in Section 9 uses `program: bc`, `stdin` and `output_parse`. Use Rust when you need logic around the call, such as retries, parsing or validation; use YAML when the call is the whole tool.

### Step 4: a YAML tool that calls a REST API (`add_mathjs`)

math.js evaluates an expression sent as JSON and answers `{"result": "30", "error": null}`. The result is a string, so the tool converts it with `number()` (Section 8).

```yaml
# pack/io/flexserv/tutorial/sum/add_mathjs/tool.yaml   id: io.flexserv.tutorial.sum.add_mathjs
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata: { version: 1.0.0, description: a + b with the math.js web API. }
spec:
  input:  { $ref: "../schemas/operands.json" }
  output: { $ref: "../schemas/value.json" }
runtime:
  idempotency: idempotent
  requires: { http: { "@mathjs": write } }
  limits: { wall_clock: 10s }
steps:
  - id: eval
    kind: rest
    request:
      connection: mathjs                 # host, TLS and limits come from site.connections
      method: POST
      path: [v4]                         # -> https://api.mathjs.org/v4
      body:
        type: json
        value: { expr: "(${{params.a}})+(${{params.b}})", precision: 15 }
      response: json
result:
  value: "${{ number(steps.eval.body.result) }}"
```

If math.js reports an error, `result` is `null`, `number(null)` fails, and the call returns `InvalidOutput` naming the step. There is no silent zero.

### Step 5: a YAML tool that calls a remote MCP tool (`add_remote`)

This is the YAML form of the `curl` call below. FCS's MCP client sends the JSON-RPC `tools/call`, accepts JSON or an event stream, handles the session handshake when the server requires one, and checks the remote tool against the connection's `remote_tools`.

```bash
curl -X POST 'https://api.sondahub.com/mcp' \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"add","arguments":{"a":10,"b":20}}}'
# -> {"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":"30"}],"structuredContent":{"sum":30}}}
```

```yaml
# pack/io/flexserv/tutorial/sum/add_remote/tool.yaml   id: io.flexserv.tutorial.sum.add_remote
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata: { version: 1.0.0, description: a + b with the add tool of a remote MCP server. }
spec:
  input:  { $ref: "../schemas/operands.json" }
  output: { $ref: "../schemas/value.json" }
runtime:
  idempotency: idempotent
  requires: { http: { "@sondahub": write } }
  limits: { wall_clock: 10s }
steps:
  - id: remote
    kind: mcp
    action: call
    request:
      connection: sondahub
      tool: add
      arguments: { a: "${{params.a}}", b: "${{params.b}}" }   # stay numbers: one whole expression keeps its type
result:
  value: "${{steps.remote.structured.sum}}"                     # structuredContent; .text holds the text content
```

### Step 6: sum the four in YAML (`sum_all`)

A composite calls each leaf as a step, in order, and adds the results in a last BashKit step. It writes no `requires`: FCS computes it as the union of the four leaves' requirements.

```yaml
# pack/io/flexserv/tutorial/sum/sum_all/tool.yaml   id: io.flexserv.tutorial.sum.sum_all
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata: { version: 1.0.0, description: a + b four ways, then the total of the four answers. }
spec:
  input: { $ref: "../schemas/operands.json" }
  output:
    type: object
    required: [total, parts]
    properties:
      total: { type: number }
      parts: { type: object, additionalProperties: { type: number } }
runtime:
  idempotency: idempotent
  limits: { wall_clock: 30s, calls: 8 }
steps:
  - { id: script, kind: call, tool: io.flexserv.tutorial.sum.add_script@2, input: "${{params}}" }
  - { id: bc,     kind: call, tool: io.flexserv.tutorial.sum.add_bc@2,     input: "${{params}}" }
  - { id: mathjs, kind: call, tool: io.flexserv.tutorial.sum.add_mathjs@2, input: "${{params}}" }
  - { id: remote, kind: call, tool: io.flexserv.tutorial.sum.add_remote@2, input: "${{params}}" }
  - id: total
    kind: bashkit
    script: scripts/total.sh
    input:
      script: "${{steps.script.value}}"
      bc:     "${{steps.bc.value}}"
      mathjs: "${{steps.mathjs.value}}"
      remote: "${{steps.remote.value}}"
result: "${{steps.total}}"
```

```sh
# pack/io/flexserv/tutorial/sum/sum_all/scripts/total.sh
echo "$FCS_INPUT_JSON" | jq '{total: ([.[]] | add), parts: .}'
```

The four calls run one after another. To overlap them without Rust, put the calls inside the script instead: give the step a `uses:` block naming the four tools and call `fcs_parallel` (Section 9, Way 2).

### Step 7: sum the four in parallel in Rust (`sum_parallel`)

A native composite declares its dependencies and starts them as one group with `ctx.parallel`. The group shares one cancellation scope, one call budget and one trace `group_id`. With `FailFast`, the first failure cancels the others.

```rust
// src/tools/io/flexserv/tutorial/sum/sum_parallel.rs
use std::collections::BTreeMap;
use flexserv_fcs::prelude::*;
use super::{AddBc, AddScript, Operands, Value};

const ADD_MATHJS: Dep = dep("io.flexserv.tutorial.sum.add_mathjs", 1);
const ADD_REMOTE: Dep = dep("io.flexserv.tutorial.sum.add_remote", 1);

#[fcs_tool_output]
pub struct Total { pub total: f64, pub parts: BTreeMap<String, f64> }

/// a + b four ways at once, then the total.
#[fcs_tool(
    toolset = super::ToolSet,
    name = "sum_parallel",
    version = "1.0.0",
    runtime(idempotency = "idempotent", limits(wall_clock = "30s", calls = 8)),
    dependencies = [native(AddScript), native(AddBc), ADD_MATHJS, ADD_REMOTE],
)]
pub struct SumParallel;

impl ToolExecution for SumParallel {
    type Input = Operands;
    type Output = Total;
    type State = (Operands, Option<Total>);

    fn init(&self, _ctx: &ToolCtx<'_>, input: Operands) -> ToolResult<Self::State> {
        Ok((input, None))
    }

    async fn step(&self, ctx: &ToolCtx<'_>, s: &mut Self::State) -> ToolResult<Flow> {
        let input = json!({ "a": s.0.a, "b": s.0.b });
        let group = ctx.parallel(4, OnError::FailFast, [
            Job::new("script", native(AddScript), input.clone()),
            Job::new("bc",     native(AddBc),     input.clone()),
            Job::new("mathjs", ADD_MATHJS,        input.clone()),
            Job::new("remote", ADD_REMOTE,        input),
        ]).await?;
        let [script, bc, mathjs, remote]: [Value; 4] = group.values()?;   // in job order
        let parts = BTreeMap::from([
            ("script".into(), script.value), ("bc".into(), bc.value),
            ("mathjs".into(), mathjs.value), ("remote".into(), remote.value),
        ]);
        s.1 = Some(Total { total: parts.values().sum(), parts });
        Ok(Flow::Done)
    }

    fn finish(&self, _ctx: &ToolCtx<'_>, s: Self::State) -> ToolResult<Total> {
        s.1.ok_or_else(|| ToolError::new(ErrorCode::Internal, "step did not run"))
    }
}
```

A native tool may call YAML tools: `ADD_MATHJS` and `ADD_REMOTE` live in the pack and are resolved by id at load. If the pack is missing, `sum_parallel` is marked unavailable with `blocked_by` naming them; it does not fail at call time.

### Step 8: register, check and run

```rust
// src/tools/io/flexserv/tutorial/sum/mod.rs
#[fcs_toolset(namespace = "io.flexserv.tutorial.sum", version = "1.0.0")]
pub struct ToolSet;

mod add_bc;
mod add_script;
mod sum_parallel;
pub use add_bc::AddBc;
pub use add_script::{AddScript, Operands, Value};
pub use sum_parallel::SumParallel;
```

```bash
cargo xtask fcs-lint --pack pack/          # schemas, ids, requires vs ceiling, every step resolves
cargo build -p flexserv-fcs                # registers the three native tools
fcs tools show io.flexserv.tutorial.sum.sum_all      # effective requires: the union of the leaves
fcs call io.flexserv.tutorial.sum.sum_all '{"a": 10, "b": 20}'
fcs call io.flexserv.tutorial.sum.sum_parallel '{"a": 10, "b": 20}'
```

All of these run locally and exit; none of them talks to a server. `fcs serve` is the only subcommand that starts one (Section 12, Binary and CLI).

Both calls return `{"total": 120, "parts": {"bc": 30, "mathjs": 30, "remote": 30, "script": 30}}`. The trace of `sum_parallel` shows four child calls under one `group_id` with overlapping times; `sum_all` shows them one after another.

What the tutorial exercised:

| Concept | Where |
| --- | --- |
| L0 primitives used from Rust | `ctx.bashkit()` in Step 2, `ctx.exec()` in Step 3 |
| `requires` and the toolset ceiling | Step 1 and every tool's `runtime` |
| Connections and named sets | Step 1; `connection:` in Steps 4 and 5 |
| Templating and its types | `${{params.*}}`, `${{steps.*}}`, `number()` in Steps 4 to 6 |
| Composition in YAML and in Rust | Steps 6 and 7 |
| Load-time resolution and `blocked_by` | Steps 7 and 8 |

The CLI commands `fcs tools show` and `fcs call`, and the `ctx.bashkit()` and `ctx.exec()` handles, are proposals in this design. Section 23 lists their signatures.

# Part II. Building packs and tools

## 4. FCS-Pack format

An FCS-Pack is a directory tree, maintained outside the FCS codebase, holding toolsets, composite and program tools, their skills, policy fragments and the programs they run. FCS loads packs at startup only. The built-in native tools ship as a pack with the same layout, compiled into the binary.

### Layout

```text
io/flexserv/backend/vllm/       # namespace io.flexserv.backend.vllm
  pack.yaml                            # id, version, publisher, digest of every file, signature
  settings.yaml                        # optional defaults shared by tools in this pack
  .skills/deploy-vllm/                 # namespace-level skill
    SKILL.md
    workflow.yaml
  hf_hub/                              # toolset io.flexserv.backend.vllm.hf_hub
    toolset.yaml
    policy.yaml                        # optional: narrows every tool in the toolset
    .skills/download-model/SKILL.md
    hfget/                             # tool io.flexserv.backend.vllm.hf_hub.hfget
      tool.yaml
      policy.yaml                      # optional: narrows this tool
      skills/usage/SKILL.md
      bin/hfget                        # programs this tool may run
      lib/libabc-amd64.so  lib/libabc-arm64.so
      conf/                            # read-only configuration
      scripts/                         # BashKit scripts used by its steps
  templates/                           # tool templates, instantiated by tool.yaml
```

This replaces the v1alpha3 layout (`payload/manifest.json`, `payload/checksums.sha256`, `fcs_tools/<ns>/…`, explicit `{name, version, path}` entries).

### Ids

| Thing | Id formed from | Example |
| --- | --- | --- |
| Namespace | Dotted path down to the directory holding `pack.yaml` | `io.flexserv.backend.vllm` |
| Toolset | Namespace + the directory holding `toolset.yaml` | `io.flexserv.backend.vllm.hf_hub` |
| Tool | Toolset + the directory holding `tool.yaml` | `io.flexserv.backend.vllm.hf_hub.hfget` |
| Short name | `<toolset>.<tool>`, resolved within the caller's namespace | `hf_hub.hfget` |
| Skill | The URI routing rule in Section 10 | `skill://io.flexserv.backend.vllm/hf_hub/hfget/usage/SKILL.md` |

Segments are lowercase `[a-z0-9_]`. Lint rejects a `name` or `toolset` field in any YAML.

Toolsets do not nest. A toolset is exactly one directory below its namespace, and a tool exactly one directory below its toolset: `<namespace>/<toolset>/<tool>/tool.yaml`. A `toolset.yaml` inside another toolset, a directory between the namespace and a toolset, or a `tool.yaml` directly in the namespace directory is a load error. A finer grouping goes into the toolset's name instead: `io/tapis/jobs_outputs/`, not `io/tapis/jobs/outputs/`.

### What each part may do

A pack is mostly data. The only code it brings, in `bin/`, `lib/` and `scripts/`, runs outside the FCS process or inside BashKit.

| Part | How FCS uses it | Limit |
| --- | --- | --- |
| `tool.yaml` with `steps` | A composite tool, loaded through the dependency graph | Calls only tools that exist |
| `tool.yaml` with `program` | A wrapper around one program in `bin/` | Runs through `exec` as a confined process |
| `tool.yaml` beside a native tool | An overlay: `visible`, `enabled`, `policy` | Other fields ignored with a warning |
| `policy.yaml` | A policy fragment for the tool or the whole toolset | May only narrow (Section 16) |
| `skills/`, `.skills/` | Served as SEP-2640 resources | Untrusted text; bound by the scope rule |
| `bin/` | Programs, each pinned by path and SHA-256 in `pack.yaml` | Never run in the FCS process |
| `lib/` | Shared libraries for that tool's own programs, chosen by architecture suffix | Never loaded into FCS |
| `conf/` | Read-only files, mounted read-only into the program's sandbox | The tool cannot write them |
| `scripts/` | BashKit scripts referenced by `bashkit` steps | Run only in BashKit |
| `templates/` | Tool templates with a `config_schema` and a body | Instances are ordinary tools after expansion |

Inside a sandbox the tool's directory is always mounted read-only at `/fcs/tool`, so `bin/`, `lib/` and `conf/` have the same paths on every node, and `LD_LIBRARY_PATH` points at `/fcs/tool/lib`.

### Templates

Tool templates stay: a template has a `config_schema` and a body, and a `tool.yaml` instantiates it with a config. Single-use aliases (v1alpha3 `spec.extends`) become a template with one instance. Ordered merge patches are removed: narrowing is the job of `policy.yaml` fragments, and patches would break the rule that the file at a path is the whole tool.

### Manifest

At startup the registry builds the manifest: every tool, toolset and skill in canonical JSON (RFC 8785) with its SHA-256, the schemas generated from native Rust tools, the resolved version of every tool call, each tool's `effective_digest`, the pack digests, the binary's SHA-256 and the compiled baseline policy hash. Each rank reports the manifest hash at registration, and FAE refuses a job whose ranks disagree. `enabled` state is not part of it.

## 5. Toolset definition

A toolset is the unit of versioning, packaging and default policy. It declares the sets its tools may touch, a ceiling (its runtime.requires) on their combined requirements, and defaults for its tools.

```yaml
# io/flexserv/backend/vllm/hf_hub/toolset.yaml   id from the path
apiVersion: fcs.flexserv.tacc/v2
kind: Toolset
metadata: { version: 1.0.0, description: Hugging Face Hub listing and distributed download. }
spec:
  components: [hf_client]
  uses_sets:                             # declared elsewhere (see Named sets)
    model_store: site
    hf: connection
runtime:                                 # defaults and ceilings for every tool in the toolset
  visible: true                          # default; a tool may override it
  requires:                              # the most any tool here may require
    files: { "@model_store": write }
    http:  { "@hf": read }
    exec:  {}
  limits: { wall_clock: 6h }             # default for tools that set none
```

The tool list is the set of `tool.yaml` directories under the toolset plus its native registrations; it is not repeated in the file. The registry refuses to start if a tool's `requires` exceed its toolset's ceiling or two tools share an id.

## 6. Tool definition

Every L2 tool belongs to exactly one toolset and has one definition. A native tool is defined in Rust; a composite or program tool is defined in YAML. The registry infers the kind: a Rust registration makes a native tool, a `steps` list a composite tool, a `program` entry a program tool. A YAML file with both `steps` and `program` is rejected.

### Tool YAML (composite and program tools)

```yaml
# io/tapis/apps/create/tool.yaml        id from the path: io.tapis.apps.create
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata:                          # who it is; FCS never acts on it
  version: 1.0.0                   # semver; a breaking schema change bumps major
  description: Create a Tapis app definition.
spec:                              # the contract callers see
  input:                           # JSON Schema 2020-12
    type: object
    additionalProperties: false
    required: [app]
    properties:
      app: { type: object, description: Tapis app definition payload. }
  output: { type: object }
runtime:                           # how FCS runs it
  visible: true
  enabled: true
  fanout: single                   # single | rank0
  world: any                       # any | fixed (with distribute: all, the ranks act as one unit)
  completion: all                  # all | best_effort | {quorum: k}: when a call across members has succeeded
  execution: sync                  # sync | long_running (returns a handle)
  idempotency: at_most_once        # idempotent | at_most_once
  requires:
    http: { "@tapis": write }      # a named set; see "Named sets" below
    secrets: { tapis_token: tapis.access_token }   # alias -> vault key
  limits: { wall_clock: 30s, output: 1MiB }
steps:                             # the body: steps, a program, or neither (native)
  - id: create_app
    kind: rest
    request: 
      connection: tapis            # base_url from the token's iss; the connection's allow rules bound it
      method: POST
      path: [v3, apps]             # segments, each percent-encoded alone, appended: <base_url>/v3/apps
      body: { type: json, value: "${{params.app}}" }
    auth:
      inject: { headers: { X-Tapis-Token: "${{secret.tapis_token}}" } }
result: "${{steps.create_app.body}}"
```

A tool file has four parts, each read by a different consumer:

| Part | Holds | Read by |
| --- | --- | --- |
| `metadata` | `version`, `description`, `labels` | People and the generated reference. FCS never acts on it, so editing it never needs a version bump |
| `spec` | `input`, `output`, `errors` | FAE and every caller: this is the contract, and the MCP tool schema comes straight from it |
| `runtime` | `visible`, `enabled`, `fanout`, `distribute`, `world`, `completion`, `execution`, `idempotency`, `requires`, `limits`, optional `policy` | The registry, the execution loop and the policy engine |
| body | `steps` and `result`, or `program` and its launch keys, or neither for a native tool | The executor |

Any change outside `metadata` changes the manifest hash. A YAML overlay for a native tool may set only `runtime.visible`, `runtime.enabled` and `runtime.policy`.

Ids come from the path alone; a `name` or `toolset` field is rejected, so the file and its directory never disagree. Calls between tools use the short name `<toolset>.<tool>`, resolved within the caller's namespace. A reference that starts with a dot, such as `io.flexserv.base.task.status@2`, is absolute: it names a full id and is not resolved in the caller's namespace first. It is the only way to reach a toolset of the empty namespace (the built-in natives) from a namespace that has a toolset of the same name.

### Fields and defaults

Every field except `input` has a default, set by the toolset's `runtime` block (its `runtime.defaults` map holds input defaults) or by FCS:

| Field | Values | Default | Read by |
| --- | --- | --- | --- |
| `visible` | `true`, `false` | toolset default, else `true` | Registry, FAE dispatcher |
| `enabled` | `true`, `false` | `true` (starting value; changed at run time by the admin API) | Execution loop |
| `fanout` | `single`, `rank0`<br>• `single`: runs on the ranks FAE selects; every rank if FAE names none.<br>• `rank0`: runs once, always on rank 0. | `single` | FAE dispatcher (Section 11, Rank targeting) |
| `distribute` | `single`, `all`<br>• `single`: the call runs on the FCS that received it.<br>• `all`: FAE sends the same call to every FCS of the run. Each FCS picks its own role from the tool's top-level `roles` and runs that role's steps. | `single` | FAE dispatcher and each FCS (Section 11, Calls across members and roles) |
| `execution` | `sync`, `long_running` | `sync` | FAE, tool runtime |
| `idempotency` | `idempotent`, `at_most_once`<br>• `idempotent`: running the same call twice with the same input leaves the same result as running it once, so it is safe to retry after a timeout or a lost reply. Examples: reading a file, a download that skips finished files, writing a file to a fixed path.<br>• `at_most_once`: each run creates or changes something new, so a retry could do it twice. Examples: submitting a Tapis job, creating an app, starting a process. FCS never retries these. A repeat of the same `call_id` returns the stored result instead of running again, and policy asks for approval by default. | `idempotent` | Tool runtime (repeated `call_id` returns the stored result); policy (at\_most\_once asks by default) |
| `requires` | primitive scopes, same vocabulary as policy profiles | `{}` (touches nothing) | Policy engine: the grant is `requires` ∩ profile ∩ tool rule |
| `limits` | `wall_clock`, `memory`, `processes`, `output` | `10m`, none, none, `1MiB` | Execution loop The author's per-call limit. Each call runs under the smallest of this value, the caller's profile `limits` and every ancestor's. A tighter policy value is never a conflict; the call just gets less. |
| `output` | JSON Schema | any JSON | FAE, lint |

Schema extensions on input properties. These are not HTTP headers. They are extra keywords inside a tool's `input` JSON Schema. JSON Schema ignores keywords it does not know, and the `x-` prefix is the usual way to mark such vendor additions, as in OpenAPI. Plain JSON Schema can say "this is a string"; these keywords tell FCS what the string *means*, so the enforcement point can check or protect it before the tool sees it. A native tool never writes them by hand: the Rust field markers in Section 13 (`#[fcs(path)]`, `#[fcs(secret)]`, `#[fcs(enum_from)]`) generate them. A YAML tool writes them directly:

```yaml
input:
  type: object
  properties:
    target_dir:
      type: string
      x-fcs-path: "@model_store"     # must resolve inside @model_store
    hf_token:
      type: string
      x-fcs-secret: true             # never logged or echoed
    program:
      type: string
      x-fcs-enum-from: "@programs"   # must be one of the site's programs
```

For a call with `target_dir: "../../etc"`, the enforcement point resolves the path, finds it outside `@model_store` and refuses the call with `OutOfScope` before the tool runs. If the path is inside, the tool receives the resolved absolute path, not the caller's string. The three keywords:

| Extension | Meaning | Checked by |
| --- | --- | --- |
| `x-fcs-path: "@set"` | The string must canonicalize to a path inside the named set | Enforcement point, before the tool runs |
| `x-fcs-secret: true` | Wrapped as `Secret<String>`; logs, audit and errors show only a SHA-256 prefix | Enforcement point, audit log |
| `x-fcs-enum-from: <list>` | Must be a member of a named set or policy list, such as @programs; checked on the value, so the caller cannot invent a program name | Enforcement point |

MCP tool annotations are derived, not declared: `readOnlyHint` is true when `requires` grant no write, and `idempotentHint` follows `idempotency`. FAE's dispatcher uses them to decide what may run in parallel. The v1alpha3 fields `required_scopes`, `confirmation` and `provider` are removed: who may call a tool and whether to ask is the job policy's decision (Section 16), not the tool's.

### visible and enabled

Two independent switches replace v1's exposed / internal / hidden:

|  | enabled | disabled |
| --- | --- | --- |
| **visible** | Listed in `tools/list`, callable over MCP, usable as a step | Listed with a `disabled` flag; every call returns `ToolDisabled`. Used as an admin kill switch |
| **invisible** | Usable only as a step of another tool on the same rank. Test and diagnostic tools live here under a debug policy | Not callable at all, not even as a step |

- `visible` is part of the definition and counted in the manifest hash.
- `enabled` is run-time state. The YAML gives its starting value; the admin API changes it with a signed `admin` call, sent to every rank and audited. It is left out of the manifest hash and reported in status.
- Disabling blocks new work only. Running processes and in-flight steps finish; `io.flexserv.base.proc.status`, `io.flexserv.base.proc.logs` and `io.flexserv.base.proc.stop` stay callable on processes a disabled tool started, so an admin can clean up.
- A composite tool whose steps reach a disabled tool shows `blocked_by: [<tool ids>]` in the tool list; Section 12 explains why it is not marked disabled itself.

### Composite tools

A composite tool's `steps` run in order on one rank, inside one signed call. Step kinds:

| Kind | Does |
| --- | --- |
| `call` | Calls another tool (native, composite or program), optionally choosing among cases with `select` |
| `rest` | Calls a REST API through a host-owned connection (`caller: http` or `tapis`) |
| `mcp` | Calls or lists tools on a remote MCP server through a connection |
| `process` | Starts a program through `exec` with a launch spec (Section 20) |
| `bashkit` | Runs a script in BashKit with the step's mounts and limits |
| `poll` | Repeats a step until a condition holds (`until`, `interval`, `max_attempts`) |

Any step may add `save` (into tool or toolset context) and `progress`. Templating uses $`{{params.*}}`, $`{{steps.<id>.*}}`, $`{{toolctx.*}}`, $`{{secret.*}}` (only in declared auth slots) and $`{{host.*}}` (policy paths only). Expressions are always written in that form, so a literal double brace in a value, such as a Jinja chat template or a Helm value, passes through untouched; a leading \`$$\` escapes one. Plain \`${NAME}\`, as in set patterns, stays environment-style expansion. Each inner call goes back through the enforcement point with a grant no wider than the outer call's and gets its own audit entry carrying the outer `call_id`. An inner tool's own `fanout` is ignored, because the call never leaves the rank.

`result` is optional: without it, a composite tool returns its last step's output.

**`rest` requests and auth.** A `rest` request names either a `method` with `path` segments (and an optional `query` and `body`) or, with `caller: tapis` only, an `operation` with `params`. An operation is an id from FCS's Tapis operation table (`schemas/tapis-operations.json`). FCS expands it at load into the method and path segments and fills the path, query and body from `params` by name, so lint checks it like a written path. The two forms cannot be mixed. The step's `auth` slot holds:

- `inject`: headers and query parameters, the usual place for `${{secret.<alias>}}`;
- `body`: secrets placed at JSON pointers in the request body, for the rare API that takes a credential in its payload (registering a Tapis system credential);
- `header_passthrough`: headers FAE forwarded on the incoming call, such as `X-Tapis-Token`, copied onto the outbound request (Section 19);
- `required_headers`: the request is not sent unless each of these headers ends up on it;
- `priority`: `header` (the default) or `credential`, which source is used when both a forwarded header and a vault secret exist. The other is never tried after a failure.

Calls name tools by major version (`hf_hub.verify@1`). The registry resolves each to the exact version the loaded packs provide and records it in the manifest, together with each tool's `effective_digest`.

**Load checks.** At startup the registry registers native tools, then reads every composite tool and builds the dependency graph. It loads tools in topological order and refuses to start, naming the tools involved, if:

- the graph has a cycle;
- a called tool or major version does not exist;
- a step's input does not fit the called tool's schema, where it can be checked statically;
- the tool's `requires` do not cover the union of its steps' requirements;
- nesting is deeper than 8.

The registry keeps the reverse edges of this graph for `blocked_by`. The pack lint step runs the same checks at build time.

**Composite tool or workflow?** A composite tool runs on one rank, cannot pause for a choice, and may call invisible tools; FAE sees one call. A workflow (`workflow.yaml` in a skill, Section 10) runs in FAE's engine, spans ranks, can pause for the user or the LLM, and calls only visible tools. Use a composite tool when steps always run together on one node with no decision between them.

### Program tools

A program tool wraps one program in its directory's `bin/`. Its input fills a launch spec, and its result is parsed from stdout:

```yaml
# io/flexserv/backend/vllm/hf_hub/hfget/tool.yaml (excerpt: the body only)
program: bin/hfget                 # relative to the tool directory
args: [download]
options:
  --repo: "${{params.repo_id}}"
  --out: "${{params.target_dir}}"
env: { HF_HUB_ENABLE_HF_TRANSFER: "1" }
output_parse: { from: stdout, format: json }
```

The program runs through `exec` as a confined process (Section 20), never in the FCS process.

## 7. What a definition refers to

A tool definition names things it does not define: named sets, connections, secrets and the rule vocabulary policy uses. Each is declared once, by whoever owns it: the pack author declares toolset sets, the site administrator declares connections and site sets, and the user's vault holds secrets. A tool only refers to them by name, and a name with no declaration is a load error, never a fallback.

### Named sets (`@name`)

A set is a named, documented list of paths, URLs or programs. A tool's `requires`, a policy rule or a sandbox mount writes `@name` instead of raw values, so a site or a job can narrow the list without editing the tool. Nothing about a set is implicit. Every name resolves to exactly one written declaration that says what kind of thing the set lists, what it is for, and where its value comes from. A name with no declaration is a load error.

Every declaration has the same shape, wherever it is written:

```yaml
model_store:
  kind: paths                        # paths | urls | programs
  description: >
    Model snapshots downloaded from Hugging Face. Download tools write here;
    vLLM and other servers read weights from here.
  value:                             # the widest value; site and job policy may only narrow it
    - "${user_root}/models/**"
    - "${shared_root}/models/**"
```

`description` is required and is what people read in `fcs sets show`, the generated tool reference and approval prompts. `${user_root}` and `${shared_root}` are the system's `flexserv_user_resource_dir` and `flexserv_shared_resource_dir` from the site configuration.

A set is a named variable, not a constant. Its name, kind and meaning are fixed where it is declared; its value is a default that each host and job may shrink. There are three kinds:

| kind | Holds | Used in | Example |
| --- | --- | --- | --- |
| `paths` | Path patterns, with `**` for a subtree | `requires.files`, sandbox mounts, `#[fcs(path)]` fields | `@model_store` |
| `urls` | URL patterns that outbound requests may reach; a bare host name means every path on it | `requires.http`, connections | `@hf` |
| `programs` | Program names, each mapped to an absolute path or a container image | `requires.exec`, a launch spec's `program` | `@programs` |

Narrowing means a later policy layer replaces the value with a subset of it, never a superset. The declaration gives the widest value; site policy, then job policy, may each cut it down. For example, `@model_store` covers both model directories by default, and a job policy can write `sets: { model_store: ["${user_root}/models/deepseek-ai/**"] }` so that this job's tools reach only that one model. A value with a path outside the previous value is a load error. Every layer after the one that declares a set may narrow it, so a declaration has no field for this.

Sets are declared in four places. The owner of each is the person who knows its real value:

| Source | Declared in | Value set by | Sets |
| --- | --- | --- | --- |
| FCS | `sets.yaml` in the FCS source, compiled in | FCS, per run | `@job_dir`, `@scratch` |
| Site | `site.resources.sets` in the site's v6 YAML | Site administrator | `@model_store`, `@system_ro`, `@vllm_images`, `@programs` |
| Connection | Each entry in the host's `site.connections`; the set holds its `allow` URLs and takes its description from the connection | Host administrator | `@tapis`, `@hf` |
| Toolset | The toolset's `sets:` block | Pack author | `@recipes` |

The FCS and site sets every pack can rely on:

| Set | Kind | What it is for | Default value |
| --- | --- | --- | --- |
| `@job_dir` | paths | This run's private directory: logs, reports, outputs, launch specs | `${user_root}/runs/<run_id>/**` |
| `@scratch` | paths | Per-step working space, deleted when the run ends | `${user_root}/fcs-sandbox/<run_id>/**` |
| `@model_store` | paths | Model snapshots: download tools write, servers read | `${user_root}/models/**` and `${shared_root}/models/**` (today's `PRI_MODEL_REPO` and `PUB_MODEL_REPO`) |
| `@system_ro` | paths | Read-only OS files every confined process may see: libraries, certificates, locale | `/usr`, `/lib`, `/lib64`, `/etc/ssl`, `/etc/pki`, plus what the site adds |
| `@vllm_images` | paths | Container images allowed for vLLM | `${shared_root}/apptainer_images/<arch>/*vllm*.sif` |
| `@programs` | programs | Program names a launch spec may use, each mapped to an absolute path or an image | Site list, such as `bc: /usr/bin/bc` |

A toolset names every set its tools use, and says where each one is declared. A reader of one file therefore sees every set the pack touches and which ones they must configure:

```yaml
# io/flexserv/backend/vllm/hf_hub/toolset.yaml
spec:
  uses_sets:                         # declared elsewhere
    model_store: site
    job_dir: fcs
    hf: connection
  sets:                              # declared here
    recipes:
      kind: urls
      description: Remote locations recipe.fetch may download vLLM recipe files from.
      value: ["raw.githubusercontent.com/vllm-project/recipes/**"]
runtime:
  requires:
    files:   { "@model_store": write, "@job_dir": write }
    http: { "@hf": read, "@recipes": read }
```

A toolset may not redeclare a set from another source. The lint (`cargo xtask fcs-lint`) and the loader both fail on:

- a `@name` that is in neither `uses_sets` nor `sets`;
- a declaration with no `description`;
- a kind mismatch, such as a urls set in `files`;
- a `uses_sets` source that does not hold the name on this host.

To see what a set is and where it comes from, `fcs sets show @model_store` prints:

- its declaration and the file it came from;
- its value on this host after site and job narrowing;
- every tool that uses it, and with what access.

`fcs sets list --pack <dir>` does the same for every set a pack names. The generated tool reference lists each tool's sets with their descriptions.

### Connections

```yaml
# site.connections (host-owned; packs and requests cannot override it)
apiVersion: fcs.flexserv.tacc/v2
kind: Connections
http:
  concurrency: { global: 32, per_connection: 16, streaming: 8 }
  pool: { max_idle_per_host: 2, idle_seconds: 30, max_age_seconds: 300 }
connections:
  tapis:
    protocol: rest                       # rest | mcp | oauth
    base_url: { from_token: iss }         # scheme + host of the JWT's iss; see Tapis base URL
    allow: ["https://*.tapis.io/v3/"]   # URL prefixes reachable through this connection
    methods: [GET, POST, PUT, DELETE]
    redirects: none                      # none | same_origin | allowed
    limits: { total_seconds: 60, response_bytes: 16MiB }
    delegation:
      headers: [x-tapis-token]
      secret-keys: [tapis.access_token]
      locations: [headers]
      scopes: ["https://*.tapis.io/v3/"]
  hf:
    protocol: rest
    base_url: https://huggingface.co
    allow:
      - https://huggingface.co/
      - { url: "https://*.hf.co/", recursive: true }   # the file CDN hosts
    redirects: allowed
    limits: { response_bytes: 256MiB, total_seconds: 3600 }
```

A model download streams each file to disk in ranges of the connection's `response_bytes`, so memory stays flat whatever the file size. Each range must finish within `total_seconds`. Larger ranges are faster, because every range request pays for a redirect to the CDN; 256 MiB is the largest `response_bytes` a connection may set.

`redirects` has three values. `none` returns a redirect to the caller. `same_origin` follows it only to the origin of the first request. `allowed` follows it to any URL in `allow`; Hugging Face needs this, because it redirects a weight file from `huggingface.co` to a CDN host such as `us.aws.cdn.hf.co`. In every mode each hop is checked again against `allow` and the call's grant, only GET and HEAD are followed, at most three hops are followed, and a credential is attached again only if its scopes cover the new URL.

Each key under `connections:` (`tapis`, `hf`) is a connection name. The site administrator writes this file per system. A pack never defines a connection; it can only use one by name.

- **In a step**, `connection: tapis` means: send this request through the `tapis` entry above. FCS takes the host, TLS, allow rules, limits and credential delegation from that entry, and the step supplies only the method, path, query and body.
- **As a set**, every connection also declares the set `@tapis` (kind `urls`), whose value is its `allow` list. A tool must list it in `runtime.requires.http`, as in `http: { "@tapis": write }`, and policy grants or narrows it like any other set.
- **An unknown name is a load error.** `connection: people` with no `people` entry here makes the pack lint fail. On a host that lacks the entry, the tool is marked unavailable with `unknown connection: people`. The same applies when the step's connection is missing from the tool's `runtime.requires.http`. Nothing falls back to a default host.

### The `requires` schema

`requires` lists every resource a tool may touch, grouped by kind. A key that is left out means none of that kind, so `requires: {}` is a pure computation. Resources are always named through a set (Named sets, Section 7), never as a raw path, URL or program, so a site can narrow them without editing the tool. The same schema is used in a tool YAML, in a toolset's runtime.requires, and in the `requires(...)` argument of `#[fcs_tool]`.

```yaml
requires:
  files:                                  # sets of kind: paths
    "@model_store": write                 # short form: the access level
    "@job_dir": read
  http:                                # sets of kind: urls
    "@hf": { access: read, credential: hf_token }
    "@hf_mirror": { access: read, optional: true }
  exec:                                   # sets of kind: programs
    "@programs": [bc]                     # short form: the programs used from the set
    "@vllm_images": { programs: [vllm], optional: false }
  host: read                               # HostInfo and HostMetrics
  bashkit: shell                          # shell | python
```

| Key | Entry | Value | Grants |
| --- | --- | --- | --- |
| `files` | `"@set"` of kind `paths` | `read` or `write` (write includes read) | `read`: open, list, stat. `write`: also create, change, rename, delete |
| `http` | `"@set"` of kind `urls` | `read` or `write`; the long form may add `credential` | `read`: GET and HEAD. `write`: any method. `credential` names the input field marked `x-fcs-secret` that carries the token |
| `exec` | `"@set"` of kind `programs` | the list of programs used from that set | Launching those programs. Which options and flags are allowed is policy's job, not the tool's |
| `host` | none | `read` | Reading `HostInfo` and `HostMetrics` |
| `bashkit` | none | `shell` or `python` | Running BashKit scripts; `python` also allows the embedded Python |
| `secrets` | an alias the tool uses | a vault key | Reading that secret into a declared auth slot as secret.\<alias> (Section 8); never into a tool's input, output or logs |

Every entry under `files`, `http` and `exec` also has a long form: an object with `access` (files, http) or `programs` (exec), plus `optional` (default `false`) and, for http, `credential`. The short form is the same entry with `optional: false`.

Who writes it:

- **Native Rust tools** write it in the macro, for example `requires(files("@model_store" = "write"), http("@hf" = "read"))`. Leaving it out means `{}`.
- **Program and script tools** write it in their YAML. FCS cannot see what a script or program will touch, so it must be told.
- **Composite tools** (a `steps` list) may leave it out. FCS computes it as the union of their steps' `requires` and shows the result in `fcs tools show`. If the author writes it anyway, it must cover that union.

Checked at load, each failure naming the file and line:

1. Only the keys, access levels and long-form fields above; anything else is an error, not a warning.
2. Every `@name` is declared, and its kind matches the key: a `urls` set under `files` is an error.
3. The tool's `requires` fits inside its toolset's ceiling, and the toolset's inside the pack's.
4. A composite's written `requires` covers the union of its steps'.

### Value vocabulary

| Key | Values |
| --- | --- |
| `files` | `deny`, `read`, `write` (implies read), or `{ read: <effect>, write: <effect> }` |
| `http` | `deny`, `read` (GET, HEAD, OPTIONS), `write` (all methods), or `{ allow: ["METHOD path"], ask: [...], credential: <name> }` |
| `exec.<program>` | `allow`, `deny`, or `{ args, options, flags, env_allow, option_style, sandbox }` |
| `exec.<program>.options.<flag>` | `allow`, `ask`, `deny`, or `{ enum, min, max, pattern, path_set, schema, paths, where }` |
| `exec.<program>.flags` | `{ allow: [...], ask: [...], deny: [...], default: allow \| deny }`; every key optional; never a bare list |
| `tools.<tool>` | `allow`, `ask`, `ask_once`, `deny`, or `{ allow \| ask \| deny: true, where: <CEL> }` |
| effects | `allow`, `ask`, `deny`; deny wins, then ask, then allow |

Option and flag rules match the keys of the launch spec, never the rendered command line. That closes the bypasses a glob over the joined command has, such as `--trust-remote-code=true`. Rules on JSON-valued options reach inside the value through JSON pointers (Section 20).

These are **policy** rules: they say what may run, never what to run. They live in exactly two places:

| Where | Key | Written by | Can |
| --- | --- | --- | --- |
| A policy file (site or job, Section 16) | `profiles.<profile>.exec.<program>` | The site administrator or the job | Allow, ask or deny |
| A tool's own YAML | `runtime.policy.exec.<program>` | The tool author | Only narrow what the layers above allow |

They never appear in `spec` (which holds only `input`, `output` and `errors`), in `steps`, or in a tool's `input`. Those carry a **launch spec**, the values of one run: `program`, `args`, `options`, `flags`, `env` (Section 20). A program tool writes its launch spec in its body; `io.flexserv.base.proc.start` receives one as input. Before any process starts, FCS checks every entry of that launch spec against the rules below.

The full shape of one program's rule under `exec:`:

```yaml
policy:                                  # runtime.policy in a tool YAML; profiles.<profile> in a policy file
  exec:
    vllm:                                # a name from @programs; or just allow | deny for the whole program
      args:                              # positional words, such as serve and the model path
        allow: [serve, "@model_store"]   # exact words, globs or a set
      options:                           # flags that take a value, keyed by the exact flag
        --tensor-parallel-size: { min: 1, max: "${{host.gpus}}" }
        --download-dir: deny
        --hf-overrides: ask
      flags:                             # flags with no value; each list holds exact flag names
        allow: [--enforce-eager]
        ask:   [--enable-lora]
        deny:  [--trust-remote-code]
        default: allow                   # for a flag no list names; allow if omitted
      env_allow: [VLLM_*, NCCL_*]
      option_style: equals               # equals | space (Section 20)
      sandbox: { backend: apptainer }    # Section 20
```

`flags` is always a map with named lists, never a bare list: `flags: [--x]` would not say whether `--x` is allowed or denied, so the loader refuses it. A layer writes only the lists it changes; the overlay above writes only `deny`. When layers disagree about a flag, deny wins, then ask, then allow, the same order as for effects. A layer that sets `default: deny` turns every flag it does not list into a denied flag.

The same key names appear in a launch spec (Section 20), where they mean something else. A launch spec says what to run: `flags` is a plain list of the flags to pass, and `options` maps each flag to its value. A policy says what may run: each key holds rules, and FCS checks every entry of the launch spec against them before it starts the process.

| Key | In a launch spec or a process step: what to run | In policy or an overlay: what may run |
| --- | --- | --- |
| `program` / `exec.<program>` | `program: vllm` | `exec: { vllm: { ... } }` or `exec: { vllm: deny }` |
| `options` | `--tensor-parallel-size: 8` | `--tensor-parallel-size: { max: 8 }` |
| `flags` | `[--enforce-eager]` | `{ allow: [--enforce-eager], deny: [--trust-remote-code] }` |
| `env` / `env_allow` | `env: { NCCL_SOCKET_IFNAME: ib0 }` | `env_allow: [NCCL_*]` |

## 8. Templating

Templates connect a definition's parts at call time. An expression is written `${{ ... }}`; nothing else is evaluated. A literal `${{` is written `$${{`, and plain `${NAME}` (used only in set values) is environment-style expansion done once at load.

**What an expression can name**

| Root | Value | Where it may appear |
| --- | --- | --- |
| `params` | The call's input, after schema validation | Anywhere in the body |
| `steps.<id>` | The output of an earlier step in the same tool. `call`: the callee's validated output. `rest`: `status`, `headers`, `body`. `mcp`: `structured`, `text`, `is_error`. `bashkit`: its stdout parsed as JSON. `process`: `stdout`, `exit_code` | Steps after `<id>`, and `result` |
| `secret.<alias>` | The vault value behind an alias in `runtime.requires.secrets` | Only in `auth` slots: `auth.inject` (headers and query parameters) and `auth.body` (JSON pointers into the request body). Anywhere else is a load error, and the value is never logged. The vault key behind each alias is fixed in `runtime.requires.secrets`; a caller never names a vault key in its input. The one other form, ${{params.\<field>}}, names an input field carrying a runtime secret handle that another tool returned (a generated SSH key), which FCS resolves the same way |
| `host.<field>` | A `HostInfo` field, such as `host.gpus` | Policy rules and launch specs only |
| `fcs.<field>` | Values FCS assigns, such as `fcs.port`, `fcs.job_dir`, `fcs.rank`, `fcs.call_id` (this call) and `fcs.root_call_id` (the outermost call: the same for every step and inner call it makes, and usable in `result`) | Launch specs and steps |
| `toolctx.<key>` | A value saved with `save:` by an earlier call of a tool in the same toolset, in the same job | Steps |

Paths use dots and `[n]` for array items: `${{steps.list.body.files[0].path}}`.

**References within a tool and to other tools**

- *Within a tool*, any step may read `params` and any earlier step. A reference to a later step, an unknown step id or a field the input schema does not define is a load error, so a typo fails at lint, not at run time.
- *To another tool's values*, call it as a step and read its output: `steps.<id>.<field>`. The callee's output schema is known at load, so the field is checked too. There is no way to read another tool's input, runtime settings or secrets.
- *To another tool's schemas*, use `$ref`: `input: { $ref: "../schemas/operands.json" }` for a file in the pack, or `$ref: "io.flexserv.tutorial.sum.add_mathjs@2#/spec/input"` to reuse a published tool's input schema.

**Types**

- A value that is exactly one expression keeps its JSON type: `a: "${{params.a}}"` stays a number, and `input: "${{params}}"` passes the whole object.
- An expression inside other text is rendered as a string: `"(${{params.a}})+(${{params.b}})"` becomes `"(10)+(20)"`. Numbers render in canonical form; objects and arrays cannot be embedded in text, which is a load error.
- A missing value is an error, not an empty string, unless `default()` supplies one.

**Functions**

A small, closed set of pure functions, with no I/O and no access beyond the roots above:

| Function | Does |
| --- | --- |
| `number(x)` | Parses a string or passes a number; anything else fails |
| `string(x)` | Renders a scalar as a string |
| `default(x, y)` | `x` if it exists and is not null, else `y` |
| `bool(x)` | Passes a boolean, or parses exactly "true" or "false"; anything else, such as "yes", 1 or null, fails |
| `json(x)` | Serializes a value to a JSON string, for bodies that need one |
| `decimal(x)` | Renders a finite number as plain decimal text, never in exponent form (1e-9 is 0.000000001), for programs such as bc that cannot parse exponents; anything else fails |

Arithmetic, loops and conditionals are not template features. Use a `bashkit` step or a native tool (Section 9).

**Never interpolated**

- Rendering is one pass. A value that comes back from a step, such as a response body containing `${{secret.x}}`, stays literal text; it is never evaluated.
- A connection name, a program name and a tool id are always literal, so the reach of a tool is fixed at load.
- Path segments may be templated, but each expression fills exactly one segment, encoded on its own (Section 6, Tapis example).

## 9. Composition

A tool built from other tools is still one tool. Every call from a YAML step, a BashKit script or Rust code enters the same dispatcher function as a call from FAE. So a composite tool can call a native tool, a program, a script or a remote service, and can itself be called the same way. The reference is the arithmetic demo that ships with FCS today (`docs/user_guide/ARITHMETIC_DEMO.md`, pack in `FlexServ-FCS/tests/fixtures/arithmetic-pack`). It computes `(((a+b)*(c-d))/e)^2` with each operation on a different executor; `{a:2, b:3, c:10, d:4, e:2}` returns `225`.

| Operation | Tool today | Executor | How it runs |
| --- | --- | --- | --- |
| a + b | `io.flexserv.example.composite.arithmetic.ops.add` | Host program | `process` step: `bc` reads `(a)+(b)` on stdin, confined by the process runner |
| c − d | `io.flexserv.example.composite.arithmetic.ops.subtract` | BashKit | `bashkit` step: `scripts/run.sh` pipes into BashKit's in-process `bc` builtin |
| × | `io.flexserv.example.composite.arithmetic.native.multiply` | Native Rust | `#[fcs_tool]` in `src/tools/io/flexserv/example/composite/arithmetic/native/multiply` |
| ÷ | `io.flexserv.example.composite.arithmetic.ops.divide` | Remote MCP | `mcp` step: `tools/call divide` on a connection |
| x² | `io.flexserv.example.composite.arithmetic.ops.square` | Remote REST | `rest` step: `POST /square` on a connection |
| whole expression | `io.flexserv.example.composite.arithmetic.workflows.expression` | BashKit, composing the five | A script with five tool aliases; runs add and subtract in parallel, then the rest in order |

&#91;embedded content: arithmetic expression · five executors, one dispatcher\]

The two independent terms run as one parallel group. Each later call waits for the one before it, and every call, at every depth, passes the same dispatcher checks.

Three more composites reuse `expression` as a step: `batch` (a sequential `for` loop over up to 16 inputs), `parallel_batch` (`fcs_map` over the same inputs, 4 at a time) and `iterate` (a bounded `while` loop that feeds each result back in as `a`). Calling a composite from a composite is the encapsulation this section describes: `expression` is a task built from five executors, published as a tool, then used as one unit.

### What every inner call gets

A nested call is safe because the dispatcher, not the caller, applies the same checks at every level. Today this is `ToolDispatcher::invoke` (`src/framework/tool_dispatcher.rs:742`) with `Invocation::enter` (`src/framework/invocation.rs:611`); v2 keeps the order and moves the permission part onto `Grant`. For each inner call the dispatcher does the following:

1. **Checks it is a declared dependency.** The callee must appear in the caller's `steps`, `uses` or Rust `dependencies`, at the pinned major version. Anything else fails with `Denied` ("undeclared internal tool dependency"). Only a root call must target a visible tool; an inner call may target an invisible one.
2. **Runs the boundary check.** The callee is enabled, the call is not cancelled, and the deadline has not passed (Section 12, The loop). This is where disabling a leaf stops a running composite.
3. **Enters a frame.** It pushes the callee onto the call stack and refuses recursion (the same tool already on the stack) and depth beyond 8. It counts against one call budget shared by the whole tree, so a loop of composites cannot fan out without bound (`limits.calls`, 256 by default).
4. **Validates input** against the callee's schema, and later its output against the callee's output schema.
5. **Narrows the grant.** The callee runs with the intersection of its own `requires` and every ancestor's grant, so a child cannot regain access an ancestor lacked. Its deadline is the earliest of its own `limits.wall_clock` and every ancestor's.
6. **Scopes cancellation and resources to a group.** Calls made through `fcs_parallel`, `fcs_map` or the Rust equivalents get a group with its own cancellation token. Processes and operations started inside the group are owned by it. A failed group cleans up only its own resources, never a sibling branch's.
7. **Records the trace.** Every call writes `enter` and `resolved` records with its call id, parent call id, group id, sequence number and elapsed time. FAE audit uses the same ids, and the Gateway's Arithmetic Lab replays a finished run from them.

Results pass between tools only as JSON values returned to the parent. A parallel branch must not write shared toolset state; the parent combines the returned values. A failure stops the composite at that point. Side effects that already succeeded, such as a finished download or a remote call, are not rolled back. They are reported in the error's `detail` as completed steps, so an idempotent re-run can skip them.

### Way 1: YAML steps

Use ordered `call` steps when the task is a fixed sequence: each step's input comes from `${{params.*}}` or an earlier `${{steps.<id>.*}}`, and the result is one expression over the steps. This is the expression in v1 format, with the five leaves run one after another:

```yaml
# io/flexserv/example/composite/arithmetic/workflows/expression_steps/tool.yaml   id: io.flexserv.example.composite.arithmetic.workflows.expression_steps
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata: { version: 1.0.0, description: "(((a+b)*(c-d))/e)^2 across five executors, in order." }
spec:
  input:
    type: object
    additionalProperties: false
    required: [a, b, c, d, e]
    properties:
      a: { $ref: "#/$defs/operand" }
      b: { $ref: "#/$defs/operand" }
      c: { $ref: "#/$defs/operand" }
      d: { $ref: "#/$defs/operand" }
      e: { $ref: "#/$defs/operand", not: { const: 0 } }
    $defs: { operand: { type: number, minimum: -1.0e12, maximum: 1.0e12 } }
  output: { $ref: "../../arithmetic/schemas/value.json" }
runtime:
  visible: true
  execution: sync
  # requires left out: FCS computes it as the union of its steps' requires
  limits: { wall_clock: 30s, calls: 16 }
steps:
  - id: sum
    kind: call
    tool: ops.add@2           # host bc, a program tool
    input: { a: "${{params.a}}", b: "${{params.b}}" }
  - id: diff
    kind: call
    tool: ops.subtract@2      # BashKit bc
    input: { a: "${{params.c}}", b: "${{params.d}}" }
  - id: product
    kind: call
    tool: native.multiply@2          # Rust
    input: { a: "${{steps.sum.value}}", b: "${{steps.diff.value}}" }
  - id: quotient
    kind: call
    tool: ops.divide@2        # remote MCP
    input: { a: "${{steps.product.value}}", b: "${{params.e}}" }
  - id: squared
    kind: call
    tool: ops.square@2        # remote REST
    input: { value: "${{steps.quotient.value}}" }
result: "${{steps.squared}}"
```

The leaves are ordinary tools written the way Sections 4 and 12 describe. For example, `add` is a program tool:

```yaml
# io/flexserv/example/composite/arithmetic/ops/add/tool.yaml   id: io.flexserv.example.composite.arithmetic.ops.add
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata: { version: 1.0.0, description: Add with the host bc program. }
spec:
  input: { $ref: "../schemas/operands.json" }
  output: { $ref: "../schemas/value.json" }
runtime:
  visible: false                     # reachable only as a step
  requires: { exec: { "@programs": [bc] } }
  limits: { wall_clock: 5s, output: 4KiB }
program: bc                          # resolved by policy, never a raw path
stdin: "(${{params.a}})+(${{params.b}})\n"
output_parse: { from: stdout, format: number, into: value }
```

The example uses `stdin` on the launch spec, `output_parse` (with `number` as a format next to `json`) and `limits.calls`, the call budget shared by the whole tree (Sections 6 and 20).

YAML steps have no loops or concurrency beyond `poll` and `select`. Sequential is the right default; when two independent leaves should overlap, or the task needs a loop or a branch on data, use Way 2.

### Way 2: a BashKit script with tool aliases

Use a `bashkit` step when the task needs control flow: a branch on a value, a loop, or leaves that run at the same time. The step's `uses:` block names the tools the script may call. Each entry becomes a shell command of that name inside BashKit, implemented by FCS, so the script calls tools the way it would call any command. This is the mechanism the `expression` demo uses (`src/framework/bashkit_runtime.rs`, `src/tools/commons/workflow/`).

```yaml
# io/flexserv/example/composite/arithmetic/workflows/expression/tool.yaml   id: io.flexserv.example.composite.arithmetic.workflows.expression
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata: { version: 1.0.0, description: "(((a+b)*(c-d))/e)^2, with a and b terms in parallel." }
spec:
  input: { $ref: "../schemas/expression.json" }
  output: { $ref: "../../arithmetic/schemas/value.json" }
runtime:
  visible: true
  execution: long_running            # returns a handle; status, result and cancel apply
  limits: { wall_clock: 90s, calls: 256 }
steps:
  - id: execute
    kind: bashkit
    script: scripts/run.sh           # the tool's scripts/, mounted at /fcs/tool/scripts
    input: "${{params}}"
    uses:                            # alias: tool, pinned by major version
      tool_add: ops.add@2
      tool_subtract: ops.subtract@2
      tool_multiply: native.multiply@2
      tool_divide: ops.divide@2
      tool_square: ops.square@2
result: "${{steps.execute}}"
```

```sh
# io/flexserv/example/composite/arithmetic/workflows/expression/scripts/run.sh
set -eu
if printf '%s' "$FCS_INPUT_JSON" | jq -e '.e == 0' >/dev/null; then
    fcs_trace branch zero_divisor
    echo 'Division by zero' >&2
    exit 1
fi
fcs_trace branch nonzero_divisor

# a+b and c-d do not depend on each other: run them together, fail fast.
jobs=$(printf '%s' "$FCS_INPUT_JSON" | jq -c '[
  {id:"add",      tool:"tool_add",      input:{a:.a, b:.b}},
  {id:"subtract", tool:"tool_subtract", input:{a:.c, b:.d}}]')
joined=$(fcs_parallel --limit 4 --on-error fail_fast "$jobs")

# Combine in the parent: results come back in job order.
operands=$(printf '%s' "$joined" | jq -c '{a:.results[0].value.value, b:.results[1].value.value}')
product=$(tool_multiply "$operands")
quotient=$(tool_divide "$(jq -nc --argjson p "$product" --argjson in "$FCS_INPUT_JSON" '{a:$p.value, b:$in.e}')")
tool_square "$quotient"                # its JSON on stdout is the step's result
```

The commands a script gets:

| Command | Does |
| --- | --- |
| `<alias> JSON` | Calls the aliased tool with a JSON object and prints its JSON result. Exits non-zero with the error on stderr if the call fails |
| `fcs_call <alias> JSON` | The same, with the alias as an argument |
| `fcs_parallel [--limit N] [--on-error fail_fast\|collect_all] JOBS` | Runs a JSON array of `{id, tool, input}` at most N at a time. Prints `{group_id, results:[{id, ok, value \| error}]}` in job order |
| `fcs_map [--limit N] [--on-error …] <alias> INPUTS` | Calls one alias on each element of a JSON array; ids are the indexes |
| `fcs_trace branch\|iteration\|note LABEL [INDEX]` | Adds a bounded annotation to the call trace, for replay and audit |

Rules the runtime enforces:

- The step input is in `$FCS_INPUT_JSON`. The script's stdout must be exactly one JSON value, which becomes the step's output; diagnostics go to stderr.
- Only aliases in `uses:` exist. An alias call goes through the full dispatcher path above, so a disabled leaf fails the call with `ToolDisabled` and `set -e` ends the script. The tool then returns that error with the completed calls in `detail`.
- `fail_fast` cancels and joins the running siblings before returning; `collect_all` returns every outcome and leaves the decision to the script. A root cancellation or deadline always ends the whole group.
- Environment reaches a child call only through the step's `export_env` list.
- Loop, command, output and time limits come from the policy's `bashkit:` block (Section 20); the `bc`, `jq` and other builtins are BashKit's, not host programs.

Loops use ordinary shell. `iterate` is a `while` loop that calls `tool_expression` up to 8 times, feeding each `value` back in as `a`. `parallel_batch` is one line: `fcs_map --limit 4 --on-error collect_all tool_expression "$items"`.

### Way 3: Rust

Use a native composite when the glue between calls is real logic: typed intermediate values, retries chosen per error code, or state that must survive between iterations. A native tool lists the tools it calls in `dependencies` and calls them through `ctx`, never by calling another tool's `execute` directly. That would skip every check in "What every inner call gets". Today this is `ExecutionContext::call(reference, json)` (`src/framework/execution_context.rs:62`). It returns untyped JSON, and Rust has no equivalent of `fcs_parallel`. v2 adds both:

| Method | Does |
| --- | --- |
| `ctx.call_as::<O>(dep, &input)` | Calls a declared dependency, serializing `input` and deserializing its validated output into `O` |
| `ctx.call_as::<O>(native(T), &input)` | The same for a native dependency, typed by `T::Input` and `T::Output` |
| `ctx.parallel(limit, on_error, jobs)` | Runs `Job { id, dep, input }` values in one group; same scheduler, ordering and result shape as `fcs_parallel` |
| `ctx.map(limit, on_error, dep, inputs)` | One dependency over many inputs, as `fcs_map` |

Written on the execution loop, each stage of the expression is one `step`. The boundary check then runs between calls, exactly as between YAML steps:

```rust
#[fcs_tool_input]
pub struct ExpressionIn { pub a: f64, pub b: f64, pub c: f64, pub d: f64, pub e: f64 }

const ADD: Dep = dep("ops.add", 1);
const SUBTRACT: Dep = dep("ops.subtract", 1);
const DIVIDE: Dep = dep("ops.divide", 1);
const SQUARE: Dep = dep("ops.square", 1);

/// (((a+b)*(c-d))/e)^2, composed in Rust.
#[fcs_tool(
    toolset = crate::tools::io::flexserv::example::composite::arithmetic::workflows::ToolSet,
    name = "expression_native",
    version = "1.0.0",
    limits(wall_clock = "30s", calls = 16),
    dependencies = [ADD, SUBTRACT, native(Multiply), DIVIDE, SQUARE],
)]
pub struct ExpressionNative;

pub enum Stage { Terms, Product, Quotient, Square }
pub struct State { input: ExpressionIn, stage: Stage, acc: [f64; 2] }

impl ToolExecution for ExpressionNative {
    type Input = ExpressionIn;
    type Output = ArithmeticOutput;
    type State = State;

    fn init(&self, _ctx: &ToolCtx<'_>, input: ExpressionIn) -> ToolResult<State> {
        if input.e == 0.0 {
            return Err(ToolError::new(ErrorCode::InvalidArgument, "division by zero"));
        }
        Ok(State { input, stage: Stage::Terms, acc: [0.0; 2] })
    }

    async fn step(&self, ctx: &ToolCtx<'_>, s: &mut State) -> ToolResult<Flow> {
        let i = &s.input;
        match s.stage {
            Stage::Terms => {
                // Independent leaves share one group, as with fcs_parallel.
                let group = ctx.parallel(2, OnError::FailFast, [
                    Job::new("add", ADD, json!({ "a": i.a, "b": i.b })),
                    Job::new("subtract", SUBTRACT, json!({ "a": i.c, "b": i.d })),
                ]).await?;
                let [sum, diff]: [ArithmeticOutput; 2] = group.values()?;
                s.acc = [sum.value, diff.value];
                s.stage = Stage::Product;
            }
            Stage::Product => {
                let p = ctx.call_as::<ArithmeticOutput>(native(Multiply), &Operands { a: s.acc[0], b: s.acc[1] }).await?;
                s.acc[0] = p.value;
                s.stage = Stage::Quotient;
            }
            Stage::Quotient => {
                let q: ArithmeticOutput = ctx.call_as(DIVIDE, &json!({ "a": s.acc[0], "b": i.e })).await?;
                s.acc[0] = q.value;
                s.stage = Stage::Square;
            }
            Stage::Square => {
                let r: ArithmeticOutput = ctx.call_as(SQUARE, &json!({ "value": s.acc[0] })).await?;
                s.acc[0] = r.value;
                return Ok(Flow::Done);
            }
        }
        Ok(Flow::Continue)
    }

    fn finish(&self, _ctx: &ToolCtx<'_>, s: State) -> ToolResult<ArithmeticOutput> {
        Ok(ArithmeticOutput { value: s.acc[0] })
    }
}
```

The dispatcher refuses, with `Denied`, any `Dep` passed to `ctx` that is missing from `dependencies`. A proc macro on the marker cannot see the calls inside the `impl`, so this is a run-time check, backed by `cargo xtask fcs-lint`. Registration checks that each dependency exists at that major version and that its schema accepts the input type where that can be checked. The parallel scheduler behind `ctx.parallel` is the one in `src/tools/commons/workflow/parallel.rs`. It already takes an executor closure, so the BashKit builtins and the Rust methods can share it rather than duplicate its cancellation and cleanup rules.

### Publishing a composite as a tool

Whichever way it is written, a composite becomes a tool by being given a tool's contract. Nothing else is needed for FAE, policy or another composite to call it. To turn a task into a reusable tool:

1. **Give it an id and a contract.** Choose the directory (YAML) or module path (Rust) that gives the id. Write an `input` schema that rejects what the task cannot handle, such as `e = 0` above, and an `output` schema for the combined result. Callers depend on this contract, not on the steps inside.
2. **Pin what it calls.** List every leaf by major version in `steps`, `uses` or `dependencies`. The registry resolves each to an exact version and folds it into the composite's `effective_digest`, so a leaf upgrade shows up as a changed composite.
3. **Declare requires and limits.** `requires` must cover the union of its leaves' requirements; this is a load error otherwise. Set `limits.wall_clock` for the whole task and `limits.calls` for the size of the call tree. If any leaf is `at_most_once`, so is the composite, so that it asks for approval by default as its leaf would.
4. **Hide the leaves if they are not useful alone.** Set the leaves to `visible: false`. FAE then sees only the composite, while the leaves stay callable as steps. In the demo every leaf is visible so the Arithmetic Lab can call each one.
5. **Pick sync or long\_running.** A task that can outlast one request uses `execution: long_running`. The call returns a handle, and status, result and cancel work on it as on any long-running tool. This replaces the demo's per-toolset `status` / `result` / `cancel` wrapper tools, which only forward to `workflow.*`.
6. **Add a skill.** A `SKILL.md` beside the tool tells the LLM when to use the task and what its output means (Section 10).
7. **Test it as a black box.** Call it through MCP with a fixture pack, the way `tests/arithmetic_http_smoke.py` does, and assert the output and the trace order. Then disable one leaf and assert `ToolDisabled` with the completed steps in `detail`.

Choosing among the three ways, and against a workflow:

| Need | Use |
| --- | --- |
| A fixed sequence, inputs wired from earlier outputs | YAML `call` steps |
| A choice of one tool from a value | YAML `select` |
| Wait until a remote state is reached | YAML `poll` with `until` |
| Branches on data, loops, independent leaves at the same time, collecting partial failures | `bashkit` step with `uses:` |
| Typed glue, error-code-specific retry, state across iterations, or performance | Native Rust with `ctx.call` and `ctx.parallel` |
| Steps on several ranks, a pause for the user or the LLM, or only visible tools | `workflow.yaml` in a skill (Section 10), run by FAE |

The first three can be mixed inside one tool: a `bashkit` step can sit between `call` steps, and a native tool can call a YAML composite. Mixed this way, the arithmetic demo's `iterate` is a script that loops over `expression`, which is itself a script over five leaves on five executors, and every one of those calls passes the same checks.

## 10. Skills

FCS serves skills through MCP's Skills Extension, SEP-2640 (extension id `io.modelcontextprotocol/skills`), unchanged. A skill is an Agent Skills directory, a `SKILL.md` plus supporting files; each file is an MCP resource at `skill://<skill-path>/<file-path>`. Skills contain no code: FAE's workflow engine runs them by calling tools.

| SEP-2640 element | What FCS does |
| --- | --- |
| Capability with `directoryRead: true` | Declared at `initialize`, next to resources |
| `skills/list`, `skills/get` | Return each skill's frontmatter and every file's SHA-256 and size |
| `resources/read`, `resources/directory/read` | Serve skill files and listings from the loaded packs |
| Last path segment equals the skill's name | The prefix before it carries namespace, toolset and tool |
| Skill content is untrusted; `allowed-tools` grants nothing | Policy alone decides what a skill's steps may call |

There is no version segment and no HTTP mirror: skill digests are part of the manifest hash, so every rank serves identical skills and FAE reads them from rank 0.

### URI routing rule

A skill's URI mirrors its directory in the pack, so every namespace, toolset and tool can own skills. `<ns>` is the dotted namespace, such as `io.flexserv.backend.vllm`.

| Scope | Directory in the pack | URI | May call |
| --- | --- | --- | --- |
| Tool | `<toolset>/<tool>/skills/<skill>/` | `skill://<ns>/<toolset>/<tool>/<skill>/SKILL.md` | That tool only |
| Toolset | `<toolset>/.skills/<skill>/` | `skill://<ns>/<toolset>/<skill>/SKILL.md` | Tools in that toolset |
| Namespace | `.skills/<skill>/` | `skill://<ns>/<skill>/SKILL.md` | Any visible tool in the namespace |

- The dotted namespace is the first segment; everything below it uses `/`, so it is clear where the namespace ends.
- Each skill is a directory holding `SKILL.md`; a skill may not share a name with a sibling toolset or tool.
- FAE finds help for a tool by prefix, most specific first: the tool's skills, then its toolset's, then the namespace's.
- Scope is enforced twice: lint fails if a skill's workflow calls a tool outside its "May call" column, and the enforcement point checks the skill URI carried in each call.

`SKILL.md` frontmatter stays within the Agent Skills format; FCS values are strings under `metadata:`:

```yaml
---
name: deploy-vllm
description: Detect hardware, pick a vLLM deployment strategy and launch it. Use when a downloaded model should be served.
metadata:
  fcs.version: "1.0.0"
  fcs.modes: "guided automated"
  fcs.workflow: "workflow.yaml"
---
```

### workflow.yaml

The steps a skill runs live in an optional `workflow.yaml`, checked against a JSON Schema shipped with FCS:

```yaml
# io/flexserv/backend/vllm/.skills/deploy-vllm/workflow.yaml
apiVersion: fcs.flexserv.tacc/v2
kind: Workflow
inputs:
  model_id:       { type: string }
  model_dir:      { type: string, x-fcs-path: "@model_store" }
  strategy_prefs: { type: array, items: { type: string } }   # automated mode only
steps:
  - id: detect
    call: deploy.observe_rank@2             # distribute: all: the same call to every rank, each answers
  - id: recipe
    call: recipe.fetch@1
    with: { model_id: "${{inputs.model_id}}" }
  - id: plan
    call: plan.strategies@2
    with: { recipe: "${{steps.recipe.out}}", hosts: "${{steps.detect.out.members}}" }
  - id: choose
    guided:    { ask_user: { choose_one: "${{steps.plan.out.feasible}}" } }
    automated: { first_match: { prefs: "${{inputs.strategy_prefs}}", in: "${{steps.plan.out.feasible}}" } }
  - id: compose
    call: plan.compose@2
    with: { recipe: "${{steps.recipe.out}}", strategy: "${{steps.choose.out}}", hosts: "${{steps.detect.out.members}}" }
  - id: launch
    call: deploy.start_rank@2               # distribute: all: each rank takes its own launch spec
    with: { targets: "${{steps.compose.out.targets}}" }
  - id: ready
    call: io.flexserv.base.proc.wait_ready@2
    targets: [{ ranks: [0] }]               # one rank for a single or rank0 tool
    with: { handle: "${{steps.launch.out.members[0].output.handle}}" }
```

The two files have different readers. The engine runs `workflow.yaml` after validating it and checking its digest. The LLM sees only `SKILL.md`, tagged as untrusted text.

### Skills without a workflow file

|  | With `workflow.yaml` | Prose only (`SKILL.md`) |
| --- | --- | --- |
| Who decides the steps | The skill author, in advance | The LLM, by reading `SKILL.md` |
| What the LLM sends | `start_skill`, then `choose` | `propose_plan`: the full ordered list of tool calls and arguments |
| What the engine does | Runs the fixed steps | Checks every call (schema, scope, policy), shows the plan to the user, and runs it exactly as approved |
| Signed as agent | `workflow` | `planned`, a separate principal policy can bind to a narrower profile |
| Default | On | Off until the job policy binds `planned` |

A proposed plan is fixed before it runs; tool output can never add or change a step. Give a `workflow.yaml` to skills that start processes or write large data (deploy, download), and leave read-only help (inspect, diagnose) as prose.

# Part III. Inside FCS

## 11. Architecture in detail

FAE plans and signs; FCS authenticates, authorizes and runs. Every call crosses one trust boundary: the per-run mTLS connection from FAE to an FCS rank, carrying a per-call signature. Every decision about whether an action runs is made on the FCS side.

&#91;embedded content: FCS architecture · FAE components and the FCS enforcement path\]

The LLM can only ask the workflow engine for one of three things; the engine builds each call, FAE-Guard signs it, and on every rank the enforcement point decides before any primitive runs.

### FAE components (gateway, head node)

| Component | Responsibility |
| --- | --- |
| Dispatcher | Sends each call to every rank it selects: the ranks the step names, or every rank of the run when it names none, and builds one result from the members' answers |
| FAE-Guard | Holds the job's Ed25519 call-signing key and signs each call. It runs no policy: every rank decides. Not reachable from any LLM-callable code |
| Rank registry | Per rank: certificate fingerprint, epoch, address, manifest hash, enabled-state summary |
| Workflow engine | Runs skills as guided (user confirms) or automated (preference list) workflows |
| Approval broker | Turns an `ask` decision into a prompt in the FlexServ UI and signs the user's answer with the approval key |
| Admin console | Sends signed `admin` calls, such as enabling or disabling a tool on every rank |

This repository ships only what the gateway needs to talk to FCS: the protocol, the policy types and the test vectors. The components above live in the gateway.

### Where the LLM sits

The LLM is outside the call path. It talks only to the workflow engine, through three typed requests: start a skill with inputs the skill's schema validates; choose option k from a list the engine offered; ask for the status of a run. The engine checks each request, and the engine, not the LLM, sends calls to FCS. The LLM holds no FCS tools, cannot reach the signing key, and no policy binding accepts it as a caller.

When a tool returns text, the LLM may read and summarize it, but the engine never treats that text as a command. A poisoned model card that says "delete everything in $SCRATCH" leaves the LLM with the same three requests, none of which deletes files. What remains is influence, not access: a hijacked LLM can still pick a valid skill, input or option, and FCS policy, budgets and user approvals bound those choices.

### Rank targeting

FAE sends a call to each rank it selects, signed for that rank. A tool's `fanout` says which ranks those may be:

| fanout | Rank a call may name | With no target | Use it for | Examples |
| --- | --- | --- | --- | --- |
| `single` (default) | Any ranks | Every rank | Work each selected node does for itself, or that the caller narrows to one node | `io.flexserv.base.fs.read_text` on a worker's file, `io.flexserv.base.proc.logs` for one rank, `io.flexserv.base.host.info` for one node |
| `rank0` | Only rank 0 | Rank 0 | Work that only makes sense on rank 0: outbound fetches, planning, the API server | `hf_hub.list_files`, `recipe.fetch`, `io.flexserv.base.proc.wait_ready` |

A workflow step names the rank with `targets`:

```yaml
call: io.flexserv.base.proc.logs
targets: [{ ranks: [2] }]
```

- `targets` names registered ranks. With `targets` omitted, the call goes to every rank (rank 0 for a `rank0` tool).
- A `rank0` tool accepts only `[0]`.
- The call is signed for that rank and its epoch. A rank not named receives nothing.

`single` and `rank0` differ only in which ranks: `rank0` is fixed to rank 0, while `single` lets FAE pick the ranks. A tool that must run on more than one rank declares `runtime.distribute: all`, described next.

#### Calls across members and roles

A tool that declares `runtime.distribute: all` does not use `fanout`. No FCS is a head: FAE sends the same standard MCP call to every FCS of the run, each FCS runs its own branch and returns its own result, and FAE builds one result from them. An FCS never calls another FCS to run a tool; the peer wire between ranks is kept for the data plane.

- **Roles.** The tool's top-level `roles` is an ordered map from a role name to a CEL predicate over facts an FCS knows about itself: `fcs.rank`, `fcs.size`, `fcs.local_rank`, `node.*` and the call's `params`. Each FCS takes the first role whose predicate holds. With no match its role is `none`: it runs nothing and returns a successful result with a null output.
- **Steps per role.** A step's `only` lists the roles that run it. A step's `roles` map replaces the step's body for one role, or skips it. `by_role` gives each role its own steps and result.
- **Counts.** `expect` maps a role to `N`, `"N+"` or `"N-M"`. FCS publishes the counts and FAE checks them: it first sends the call to every member with `_meta.fcs.resolve: true`, and each member validates the arguments, returns its role and runs nothing.
- **Shard.** Each FCS's shard is `(fcs.rank, fcs.size)`, so the members' shares add up to the whole run. Nothing about the shard travels in the call.
- **Result.** Each FCS returns its ordinary result, the report `{success, call_id, output}` or its error, with `_meta["fcs/member"] = {rank, size, role, skipped}`. `role` is `null` for a tool that declares no role and `"none"` when no role matched; `skipped` is true exactly then. FAE places each member's output or error in one row of its own result.
- **Completion.** `runtime.completion` says when the call across members has succeeded: `all` (default), `best_effort` or `{quorum: k}`. Skipped members are not counted. FCS publishes it in `tools/list` as `_meta.fcs.runtime.completion`, beside the tool's own output schema in `_meta.fcs.output_schema`, and FAE applies it.

**Inputs that differ by rank.** Every FCS receives the same input. When ranks need different inputs, the caller passes `targets`, a list of `{ranks, input}`, as ordinary tool input. The tool declares a role that holds only on the ranks some part names, and a step calls `io.flexserv.base.data.for_rank@2`, which returns the `input` of the part that names this FCS's rank. It fails with `InvalidArgument` when no part names the rank, or more than one does.

```yaml
roles: { launch: "params.targets.exists(t, fcs.rank in t.ranks)" }
steps:
  - { id: mine,  kind: call, tool: io.flexserv.base.data.for_rank@2, input: { targets: "${{params.targets}}" } }
  - { id: start, kind: call, tool: io.flexserv.base.proc.start@2,    input: "${{steps.mine}}" }
result: "${{steps.start}}"
```

**`world`.** A tool's `world` says whether the FCSs one call reaches act as a single unit. The term comes from torch.distributed and vLLM, where the *world* is the set of processes that join one process group (`world_size`, ranks 0 to N−1). In FCS, the world is the run: every rank the run manifest lists. `world` has two values:

| `world` | What it means | Before any step runs | If a rank does not succeed | Result |
| --- | --- | --- | --- | --- |
| `any` (default) | Each rank's branch stands alone | FAE checks `expect`, when the tool declares it | The other ranks finish | Decided by the tool's `completion` |
| `fixed` | The ranks form one unit | FAE checks `expect`, when the tool declares it | FAE cancels the ranks still running | The call fails as a whole |

A fixed world's size and rank 0's node come from the run manifest, and a launch spec reads them as `fcs.world.size`, `fcs.world.rank` and `fcs.world.master_addr`. Use `fixed` for anything that builds one process group, such as a multi-node vLLM launch; leave `any` for independent work on each node, such as `hf_hub.download_shard`. Worlds that grow or shrink during a call (elastic training) are not supported.

`world: fixed` without `distribute: all` is a load error, and so is `distribute: all` together with `fanout`. Pack load compiles every predicate and rejects an undeclared role name, a predicate that names something other than a fact, and a predicate that does not return a boolean.

### FCS components (every node)

| Component | Responsibility |
| --- | --- |
| Transport | rmcp streamable HTTP, stateless, over per-run TLS 1.3 mTLS |
| Enrollment | Loads the run's identity, registers with FAE, reports epoch and manifest hash |
| Call verifier | Checks the per-call signature, rank, epoch, sequence number and expiry |
| Policy engine | Evaluates the compiled policy: profiles, tool rules, option rules, CEL rules, budgets |
| Enforcement point | Validates arguments, consults the policy engine, creates the `Grant`, writes the audit entry |
| Registry | Tool and toolset definitions, `visible` / `enabled` state, dependency graph, manifest hash |
| Tool runtime | The execution loop (Section 12); tracks long-running work as handles |
| Sandbox manager | BashKit for scripts; base layer plus bwrap or Apptainer for processes |
| Process supervisor | Owns every process FCS starts: groups, limits, logs, readiness, teardown |
| Connection client | Outbound HTTP and MCP through host-owned connections, the secret vault and request signing (Section 19) |
| Audit log | Hash-chained, append-only record of every decision, in the job directory |

### Request lifecycle

1. A workflow step calls a tool, such as `io.flexserv.base.proc.status` on one rank or `deploy.start_rank` with one launch spec per rank.
2. The dispatcher picks the ranks: those the step names, or every rank of the run when it names none (rank 0 for a `fanout: rank0` tool). FAE-Guard signs the call for each rank.
3. Each FCS verifies the signature, rank, epoch, sequence number and expiry (Section 17), and runs steps 4 to 6 for its own branch.
4. The enforcement point checks `visible` and `enabled`, validates the arguments, and asks the policy engine for allow, ask or deny (Section 16).
5. On ask, FCS returns `approval_required`. The approval broker asks the user and FAE retries with a signed approval.
6. On allow, the enforcement point creates a `Grant` scoped to this call and the execution loop runs the tool. Primitives check the grant again at the OS boundary.
7. The result, or a handle for long-running work, returns to FAE. The audit entry records the decision and the argument hash.

### Primitives (L0)

FCS has exactly five primitives. `exec`, `fs`, `http` and `host` are the only code that touches the OS; `bashkit` runs scripts in-process and reaches files and the network only through `fs` and `http`. They have no MCP surface and no YAML. Each call takes a `Grant`, and each primitive re-checks it at the OS boundary, so a bug in a tool cannot exceed what policy allowed.

| Primitive | Does | Enforces at the boundary |
| --- | --- | --- |
| `exec` | Starts, signals and waits on processes through the sandbox manager | Program allowlist, option and flag rules, env allowlist, limits, sandbox backend |
| `fs` | Reads, writes, lists, stats and streams files | Path normalized and matched against the granted roots, then opened from that root's directory fd one component at a time, each with `O_NOFOLLOW`: the guarantee of `openat2` with `RESOLVE_BENEATH`, `RESOLVE_NO_SYMLINKS` and `RESOLVE_NO_MAGICLINKS`, with one code path on every platform |
| `http` | Outbound HTTP(S) with streaming bodies, through host-owned connections | Connection and URL allowlist, methods, redirect re-check per hop, credential injection by name, byte caps |
| `host` | Host introspection: CPU, memory, GPUs, NUMA, interconnect, live metrics, sandbox probe results | Read-only |
| `bashkit` | Runs a bash (or, when policy allows, Python) script on a virtual filesystem | Mounts only granted sets, through `fs`; HTTP only through `http`; command, loop, output and time limits; no route to `exec` |

HF Hub access, recipe parsing, process supervision and the connection client are L1 components built on these, so they inherit the checks.

### Grant

A `Grant` is the capability for one call. Only the enforcement point can create one: its fields are private, it has no public constructor and it is not `Clone`. The runtime owns it for the length of the call and lends the tool a `&Grant`, so the tool cannot keep it after the call returns. As a second check, the runtime marks a `call_id` finished when the call ends, and primitives reject a grant whose call is finished.

A grant is not the policy; it is what the policy decided for one call. Policy is the general rules people write: profiles, sets, tool rules, `where` conditions, budgets. Evaluating them can say allow, ask or deny, and can change when an admin edits a file. A grant is the result for this call only, already resolved: the tool's `requires` ∩ every policy layer ∩ every ancestor call's grant, with the sets expanded to concrete roots, hosts and programs, the tightest limits, the deadline and the `call_id`. It contains no rules and is never evaluated again. Primitives only check membership against it (is this path under a granted root, is this host granted), which keeps them simple and makes a mid-call policy change unable to widen a running call.

|  | Policy | Grant |
| --- | --- | --- |
| What it is | Rules | One decision, resolved |
| Written by | Site, job, toolset and tool authors | Created by the enforcement point, never written |
| Scope | Every call it matches | One call, by `call_id` |
| Lifetime | Until the policy changes | Until the call ends |
| Checked by | The policy engine, before the call | Each primitive, at the OS boundary |

**A grant bounds; it does not direct.** The tool still decides what to do. The grant decides only what the tool may touch while doing it, and anything outside it is refused, never adjusted. Policy is evaluated once, when the grant is made; from then on every check is a membership test against the grant. Three components read it:

- **Primitives** check each operation against it at the OS boundary: a path must lie under a granted root, a host must be in a granted set, a program must be granted, and usage must stay within the limits and the deadline.
- **`ctx`** hands a tool a primitive handle (`ctx.exec`, `ctx.bashkit`, `ctx.http`) only for what the grant covers, so a tool cannot even obtain a handle for something it was not granted.
- **The dispatcher** builds each nested call's grant from the parent's: the callee's `requires` ∩ the parent grant. A child call can therefore only ever have the same access as its parent or less.

```rust
/// Created only by the enforcement point. A tool can borrow it, never build or copy it.
pub struct Grant {
    call_id: CallId,
    files: PathScopes,     // e.g. {"@model_store": Write}
    http: HostScopes,   // e.g. {"@hf": Read}
    exec: ExecScopes,      // program -> option, flag and env rules + sandbox
    bashkit: ScriptScope,  // languages, limits
    limits: Limits,        // wall clock, memory, processes, output bytes
}
```

Every `PrimError` carries a stable code (`PermissionDenied`, `OutOfScope`, `LimitExceeded`, `NotFound`, `Io`) that maps onto the tool error model in Section 12.

**Rollout.** Today host-policy checks sit in each tool's runtime path. Requiring a `Grant` in every primitive call is introduced primitive by primitive behind those checks, starting with `exec` and `fs`, rather than as one rewrite.

### bashkit

BashKit (crate `bashkit` 0.21.1) reimplements bash and its common commands in Rust and runs them in the FCS process, with no fork or exec, on a virtual filesystem. It therefore works on every node with no kernel features. FCS builds one interpreter per call from the call's `Grant`:

- **Filesystem:** an in-memory root plus one mount per granted set, through a file-system adapter over the fs primitive (Section 23, M3), so every access is re-checked against the grant and opened under the root's fd. BashKit's real-filesystem mounts are not used. Writes are allowed only where the grant says write.
- **Network:** disabled unless the grant has hosts. FCS installs its own HTTP transport (`http_transport`), so every script request goes through `http` with the same allowlist, byte budgets and credential injection. This settles v1's open question: BashKit's HTTP client can be replaced.
- **No process route:** FCS registers no builtin that calls `exec`; the `ssh` and `git` builtins are never enabled.
- **Tool calls:** custom builtins call FCS tools, and each call goes back through the enforcement point.
- **Limits:** set from the grant (Section 20 lists the keys).
- **Analysis first:** `analyze()` runs before every script. An opaque script (`eval`, command names built at run time) needs approval or is refused.

**Moving from 0.19 to 0.21.1.** FCS pins `bashkit = "=0.19.0"` today, with the `jq`, `realfs` and `terminal` features. The releases since change these things for FCS:

| Release | Change | What FCS does |
| --- | --- | --- |
| 0.21.0 | `python3` runs on Monty 1.5, and each run is charged for exactly its own allocations, so `max_memory` is now a real per-script limit | Enable the `python` feature for `bashkit: python` grants, and set `max_memory` from the grant's limits |
| 0.21.0 | **Breaking:** with `python` (or `typescript`) enabled, the embedder must install `bashkit::MeteredAllocator` as the global allocator, or `python3` refuses to run | `fcs` declares `#[global_allocator] static A: bashkit::MeteredAllocator` in its binary crate |
| 0.21.0 | Time limits bound wall-clock time across host calls and exit 124; the cap of about 95 `python3` calls per session is gone | Map exit 124 to `Timeout`; drop any workaround for the call cap |
| 0.21.0 | Security fixes: caller `Host` headers are dropped before credential injection, setuid bits are dropped on real mounts, and recursion is bounded | No change; these strengthen the existing confinement |
| 0.20.3 | Per-call timeouts (`ExecOptions::timeout`) can only tighten the configured limit | Set it from the grant's deadline on every run |
| 0.20.0 | Host functions callable from embedded Python and TypeScript | Optional: expose `fcs_call` to Python scripts directly, beside the shell aliases (Section 9, Way 2) |
| 0.20.0 | Live command I/O and async output sinks; `warm_up()` for runtimes | Stream script output as `progress`; call `warm_up()` once at `fcs serve` startup |

The tutorial's `add_script` (Section 3) needs the `python` feature and the allocator; the shell-only tools need neither.

### host details

`HostInfo` says what the node is and what this job may use. FCS collects it once at startup, caches it and returns it from `io.flexserv.base.host.info`. `HostMetrics` says how busy the node is now. FCS reads it fresh on every `io.flexserv.base.host.metrics` call and caches nothing. The rule for placing a field: if it cannot change while the job runs it goes in `HostInfo`; if it changes with load it goes in `HostMetrics`. Both reuse FlexServ's existing `StaticNodeInfo` and `DynamicNodeInfo` records (`vendor/flexserv-core/src/system/node_info.rs`), which the Gateway already parses.

| Area | HostInfo: startup, cached, io.flexserv.base.host.info | HostMetrics: each call, io.flexserv.base.host.metrics | Read from |
| --- | --- | --- | --- |
| GPUs | Index, UUID, name, vendor, total memory, architecture (vendor, family, target such as `sm90`), driver and runtime versions, PCI address, MIG partitions, temperature thresholds | Utilization, used memory, temperature, power, clock, performance state, use per MIG partition; SM occupancy and memory-bandwidth use on NVIDIA | NVML on NVIDIA, amdsmi on AMD, loaded dynamically so one binary runs on both |
| CPU | Model, architecture, cores, threads, sockets, cache, base and maximum clock, NUMA nodes | Utilization overall, per core and per socket; temperature; power | `/proc`, sysfs |
| Memory | The job's cgroup limit, not the node's physical total; swap limit | Used, available and cached bytes; swap used | cgroup v2 `memory.max` and `memory.current`, `/proc/meminfo` |
| Storage | The filesystem behind each granted set (`@job_dir`, `@model_store`, `@scratch`) and its size | Available and used bytes on the same filesystems | `statvfs` |
| Network | Interfaces, addresses, MTU, link speed; which interface is the service network and which is RDMA | Link up or down; bytes, packets, errors and drops per interface | sysfs, netlink |
| Interconnect | InfiniBand devices and fabrics, GPU-to-NUMA affinity, NVLink peers and bandwidth | Port state and active links | sysfs and NVML, reusing FlexServ's fabric detection |
| Job view | `SLURM_JOB_ID`, node list, this rank, the GPUs bound to the job | None | Slurm variables, the job's cgroup devices |
| Sandbox | Which of bwrap, Apptainer, Landlock and seccomp work here, with versions | None | Probes at startup (Section 20) |
| Host | Hostname, OS, kernel, CPU architecture | None | `uname` |

Rules that apply to both:

- **Missing is not zero.** Every area carries a status (available, partial or unavailable), the sources it was read from and issue codes. A reading FCS could not take is `null` with an issue, never `0`. Areas that do not apply on a node, such as Apple's neural engine fields in the shared records, report unavailable.
- **Job scope.** `HostInfo` lists only what the job may use. GPUs outside the job's binding are left out, and memory is the cgroup limit. A planner can therefore size a launch from `HostInfo` alone.
- **Free memory is a metric.** Free GPU and host memory change with every process, so they are in `HostMetrics` only. `io.flexserv.base.proc.wait_ready` and placement checks read them just before they decide.
- **Changes during the job.** `HostInfo` is rebuilt only when FCS restarts. A device that fails mid-job shows up as an issue in the next `HostMetrics`, not as a changed `HostInfo`, so the manifest hash and every plan built from it stay valid.

## 12. Component designs

### Component catalog

FCS's components fall into three groups. Four run once at startup and build the read-only state every call shares. Eight sit on the call path, from the MCP request to the result. Seven are services that the primitives and the loop use. The diagram in Section 11 shows how they connect; this table defines each one, says who calls it, and names the live module it grows from. *Keep* means the module stays as it is, *change* that it is reworked in place, *new* that it does not exist yet. Section 23 gives the fields and signatures.

| Component | Owns | Called by | Today | v2 |
| --- | --- | --- | --- | --- |
| **Startup** |  |  |  |  |
| Pack loader | Reading pack archives and running stages 1 to 8 of Section 15 | Startup, `fcs pack lint` | `framework/fcs_pack/` (loader, checksum, model, templates, skills) | Change: v1 format, signature check, the ten stages; `patch.rs` is removed |
| Registry | Tools, toolsets, skills, the dependency graph, `enabled` flags, `blocked_by`, `unavailable`, the manifest | Every call-path component, read-only | `framework/tool_registry.rs`, `framework/native/registration.rs` | Change: an `AtomicBool` per tool, `unavailable`, the manifest hash |
| Policy compiler | Compiling the layers into one `CompiledPolicy` and finding conflicts with `requires` | Startup, `fcs policy check` | `framework/policy_derivation.rs`, `authorization::Configuration` | Change: one schema with layered narrowing (Section 16) |
| Enrollment | Loading the rank's identity and registering its epoch and manifest hash with FAE | Startup | `bootstrap/slurm_rank.rs`, `framework/distributed.rs`, `vendor/flexserv-job-security` | Change: adds the epoch and manifest hash (Section 17) |
| **Call path** |  |  |  |  |
| Server | rmcp streamable HTTP over mTLS; turns MCP requests into dispatcher calls and `ToolError` into MCP errors | FAE | `bin/flexserv-capability-server/main.rs`, `framework/mcp_tools/` | Change: becomes `fcs serve` |
| Call verifier | The `FlexServ-Auth` signature, job, rank, epoch, `seq` and expiry | Server | `runtime/ingress.rs` | Change: signed calls replace the delegated headers |
| Enforcement point | `visible` and `enabled`, input validation, the policy decision, creating the `Grant` | Dispatcher, for root and inner calls alike | `framework/authorization/`, `framework/invocation.rs` | Change: creates the per-call `Grant` |
| Policy engine | Deciding one request against the compiled policy: effects, option and flag rules, CEL `where`, budgets | Enforcement point | `framework/authorization/` (`GrantStore::authorize`) | Change: evaluates the compiled layers |
| Dispatcher | Starting every tool call, root or inner: the call stack, depth 8, the shared call budget, `ctx.parallel` and `ctx.map` | Server, `ctx`, BashKit tool aliases | `framework/tool_dispatcher.rs`, `framework/execution_context.rs` | Change: typed `Dep`, parallel and map |
| Execution loop | `init`, `step`, `finish`, the boundary checks and halting conditions below | Dispatcher | `framework/native/mod.rs` (`execute`), `framework/workflows.rs` | Change: one loop for native and YAML tools |
| Task manager | `long_running` calls as `Handle {rank, epoch, id}`: status, result and cancel | Dispatcher, the `task.*` tools | `tools/workflow/`, `framework/workflow_controls.rs` | Change: the epoch in every handle |
| Audit log | The hash-chained, append-only file per rank (Observability, below) | Enforcement point, admin calls | A bounded in-memory trail in `framework/invocation.rs` | New |
| **Services** |  |  |  |  |
| Primitives | `fs`, `http`, `exec`, `host` and `bashkit`, each re-checking the grant at the OS boundary (Section 11) | `ctx` handles, step kinds | Spread across `runtime/` and `tools/commons/` | New: one `prim` module |
| BashKit host | Running scripts under the `bashkit:` policy block, with tool aliases | `bashkit` primitive | `framework/bashkit_runtime.rs` | Change: BashKit 0.21 and its metered allocator |
| Sandbox launcher | Checking a launch spec and rendering it as a bwrap or Apptainer command | `exec` primitive | `framework/process_runner/` | Change: one mount schema, launch spec checks (Section 20) |
| Process supervisor | Process groups, limits, logs, readiness and teardown | Sandbox launcher, the `proc.*` tools | `runtime/process_supervisor/` | Keep |
| Connection client | Outbound HTTP and MCP through site connections, with request signing | `http` primitive | `runtime/http/`, `runtime/callers/`, `config/connections.rs` | Change: `base_url: { from_token: iss }` |
| Secret vault | Secrets held in memory by alias, and token delegation | Connection client | `runtime/vault/` | Keep |
| Context store | Toolset and tool context (`save`, `toolctx.*`) | Execution loop | `framework/tool_context.rs` | Keep |

The interface each component offers the others, in outline:

```rust
// A summary; Section 23 has the full signatures and the module each lives in.
// Startup: build once, then read-only (enabled flags excepted)
pub fn load_all(trust: &TrustMode, packs: Vec<PackBytes>, site: &SiteConfig, opts: &LoadOptions) -> Result<Frozen, LoadReport>;
impl Registry {
    pub fn resolve(&self, r: &ToolRef, caller: &Namespace) -> Option<&Arc<ToolEntry>>;   // id@major -> exact version
    pub fn set_enabled(&self, id: &ToolId, on: bool) -> Vec<ToolId>;    // composites newly blocked or cleared
}
pub fn compile(layers: PolicyLayers<'_>, reg: &Registry) -> Result<CompiledPolicy, LoadReport>;
pub async fn register(boot: &Bootstrap, tls: &FcsIdentity, reg: &Registration, timeout: Span) -> anyhow::Result<()>;   // pushed to FAE

// Call path
pub async fn serve(cfg: ServeConfig) -> anyhow::Result<()>;
pub trait Verify { fn verify(&self, peer: Option<&AuthenticatedPeer>, parts: &Parts, body: Bytes) -> Result<VerifiedRequest, ToolError>; }
pub trait Admit {
    /// Root and inner calls both pass here; an inner call's grant is cut down to its parent's.
    fn admit<'a>(&'a self, req: CallRequest<'a>, parent: Option<&'a Grant>) -> BoxFuture<'a, Result<Admission, ToolError>>;
}
pub enum Admission { Run { grant: Grant, input: Value, paths: Vec<CheckedPath>, reservation: Reservation, claim: Option<ResultClaim> },
                     Replay(StoredOutcome), Ask(ApprovalChallenge) }
pub trait PolicyEngine: Send + Sync {
    fn decide(&self, req: &PolicyRequest<'_>) -> Decision;              // allow | ask | deny, with the rule
}
impl Dispatcher {
    pub async fn call_root(self: &Arc<Self>, who: &VerifiedRequest, call: ToolCall) -> Result<CallOutcome, ToolError>;
}
pub enum CallOutcome { Done(Value), Started(Handle), ApprovalRequired(ApprovalChallenge) }
pub async fn run_loop<T: ToolExecution>(tool: &T, ctx: &ToolCtx<'_>, input: T::Input, entry: &ToolEntry) -> ToolResult<T::Output>;
impl TaskManager {
    pub fn spawn(&self, frame: Arc<CallFrame>, work: BoxFuture<'static, ToolResult<Value>>) -> Handle;
    pub fn status(&self, h: &Handle, agent: &str) -> Result<TaskStatus, ToolError>;
    pub fn cancel(&self, h: &Handle, agent: &str) -> Result<(), ToolError>;
}
impl AuditLog {
    pub async fn append(&self, entry: AuditEntry) -> anyhow::Result<Digest>;  // returns the new chain head
}
```

Rules that hold between components:

- **One owner per power.** Only the enforcement point creates a `Grant`. Only primitives touch the OS. Only the dispatcher starts a tool, inner calls and BashKit aliases included. Only the audit log writes audit entries.
- **Startup state is frozen.** The registry, the compiled policy and the manifest are built before `fcs serve` accepts a connection, then shared as `Arc` and read without locks. The only mutable state in them is each tool's `enabled` flag and the `blocked_by` lists it drives.
- **Calls go down, never up.** A service never calls the dispatcher or a tool. The one path back up is `ctx` (or a BashKit alias), and it re-enters through the dispatcher and the enforcement point.
- **Fail closed on audit.** If the audit log cannot append a decision, the call is denied, so no action runs without its record.
- **Errors cross one boundary.** Components use `anyhow` inside; the tool boundary converts to `ToolError`, and only the server turns that into an MCP error (Error model, below).
- **One meaning for Grant.** Today's `authorization::Grant` is a stored delegation record, not a per-call grant. It is renamed `DelegationRecord`, so `Grant` means only the per-call grant of Section 11.

### Execution loop

Every tool, native or YAML, runs inside one loop that the framework owns. The tool supplies the work; the framework validates input, decides when to stop, and checks between units of work whether it may continue. A disabled tool therefore stops at the next iteration or step, and in-flight work is never cut off mid-unit.

&#91;embedded content: execution loop · one boundary check per iteration\]

The boundary check sits before every step, so disabling a tool lets the current unit of work finish and refuses the next one.

### Loop steps

1. **Validate** the input: JSON Schema, then `x-fcs-path` into `CheckedPath`, then `x-fcs-enum-from`.
2. **`init`** builds the tool's state from the input.
3. **Boundary check** before every iteration: the tool is still enabled, the call is not cancelled, the deadline has not passed, and the grant is not finished. A failed check ends the run with `ToolDisabled`, `Cancelled`, `Timeout` or `Denied`.
4. **`step`** does one unit of work and returns `Continue` or `Done`.
5. **Halt** when `step` returns `Done`, the halting condition returns true, or `max_attempts` is reached. Otherwise go back to 3, after `interval` if one is set.
6. **`finish`** turns the state into the tool's output, checked against its output schema.

Any error at any point returns a `ToolError` (Section 12).

```rust
pub trait ToolExecution: Sync {
    type Input: DeserializeOwned + JsonSchema + Send + 'static;  // #[fcs_tool_input]
    type Output: Serialize + JsonSchema + Send + 'static;        // #[fcs_tool_output]
    type State: Send + 'static;

    /// Build per-call state. Runs once, after input validation.
    fn init(&self, ctx: &ToolCtx<'_>, input: Self::Input) -> ToolResult<Self::State>;

    /// One unit of work. The framework checks enabled, cancellation and the deadline before each call.
    async fn step(&self, ctx: &ToolCtx<'_>, state: &mut Self::State) -> ToolResult<Flow>;

    /// Optional halting condition, checked after each step. Default: stop when `step` returns Done.
    fn until(&self) -> Option<&dyn Fn(&Self::State) -> bool> { None }

    /// Produce the output from the final state.
    fn finish(&self, ctx: &ToolCtx<'_>, state: Self::State) -> ToolResult<Self::Output>;
}

pub enum Flow { Continue, Done }
```

A simple tool is a `step` that does its work and returns `Done`, with `State` holding the input. A download is a `step` per file; a readiness wait is a `step` per probe.

### Halting conditions

- **Rust:** a tool overrides `until` with a closure over its state, such as "every assigned file verified".
- **YAML:** a `poll` step's `until:` expression compiles to the same kind of closure over the step's latest output, together with `interval` and `max_attempts`. The `poll` step kind and native loops share this one implementation.
- **Always:** the call's deadline from `limits.wall_clock`, and `max_attempts` when set.

### The enabled check

The registry holds one `AtomicBool` per tool. The framework reads it at two kinds of boundary: before each loop iteration, and before each step of a composite tool (checking the inner tool's flag). Tools never call the check themselves.

A unit of work that has started finishes. A 50 GB file mid-download completes; a vLLM process that is running keeps running. The admin's disable takes effect at the next iteration or step, which then fails with `ToolDisabled`. Its `detail` names the tool that was disabled and lists the steps that completed.

### Composite tools and blocked\_by

When an admin disables a tool, the registry walks the reverse edges of the dependency graph once and records each composite tool that can reach it as `blocked_by: [<disabled tool ids>]` in the tool list. Re-enabling clears it the same way. The graph is fixed after startup because packs are loaded only then, so the walk is cheap.

`blocked_by` is informational. The composite tool's own `enabled` flag does not change, for two reasons:

- A composite tool with `select` cases may reach the disabled tool on only one branch. Marking it disabled would refuse calls that never touch that branch.
- A tool can be disabled after a composite call has started. Only the check at each step boundary covers that case, so it stays the authority.

A composite call stopped this way returns `ToolDisabled` with the completed steps. Idempotent steps, such as the download, skip finished work when the call is re-run after the tool is re-enabled.

### Code layout

One `flexserv-fcs` crate stays, with the `fcs-tool-macros` crate, the new `xtask` crate, and vendored `flexserv-core` and `flexserv-job-security`. v1's split into ten crates is not adopted; it is a large refactor with little gain now. Within the crate the code follows the eight module layers of Section 23 (M1 to M8), and a module may use only modules in lower layers:

| Directory | Layer | Holds |
| --- | --- | --- |
| `src/core/` | M1 | Ids, digests, canonical JSON, units, errors, limits, `requires`, merge patch |
| `src/schema/` | M2 | Serde types for every YAML kind and the bootstrap, templates, the launch spec |
| `src/prim/` | M3 | The policy IR, `Grant` and `GrantIssuer`, checked paths, backend traits, the primitives |
| `src/services/` | M4 | Sandbox, supervisor, networking (HTTP and MCP), vault, context, BashKit host, terminals, log streams |
| `src/startup/` | M5 | Pack trust, the load stages, registry, policy compiler, manifest |
| `src/security/` | M6 | Enrollment, call verifier, identity, policy engine, budgets, approvals, idempotency store, enforcement point, audit |
| `src/exec/` | M7 | The execution loop, `ToolCtx`, step kinds, parallel scheduler, dispatcher, tasks |
| `src/surface/` | M8 | The HTTP stack, MCP, routes and the CLI |
| `src/tools/` | beside M8 | Native tools, with source paths mirroring their namespace segments, and their components (`tools/commons`) |
| `crates/fcs-tool-macros/` | — | The attribute macros |

Today's `src/framework/`, `src/runtime/`, `src/bootstrap/`, `src/config/` and the hand-parsed binary are legacy: Section 23 (Where today's modules go) moves each into the layer above, and `cargo xtask layers` keeps a shrinking allowlist until they are gone.

The protocol types (as JSON Schema) and the signature test vectors the gateway needs are published from this repository. FAE runs no FCS policy code: every decision is made on the ranks.

### Binary and CLI

FCS ships as one binary, `fcs`, which replaces today's `flexserv-capability-server`. It has two kinds of subcommand.

- **`fcs serve` is the server.** It starts the HTTP-based MCP server (streamable HTTP over TLS) that FAE calls. This is the only way into a running FCS: mTLS plus signed calls (Section 17), the full policy pipeline (Section 18), and the audit log.
- **Every other subcommand is a local command, for development and debugging.** It never connects to a running server, over HTTP, a socket or anything else. Instead it loads the same packs, site configuration and policy from disk with the same registry and policy code, does its work in-process and exits.

| Subcommand | Does |
| --- | --- |
| `fcs serve` | Starts the MCP server for one rank of a job |
| `fcs pack lint <dir \| archive> [--site <dir>]` | Checks a pack: stages 2 to 8 of Section 15 on a source tree; all ten stages, signature and site policy included, on a release archive with `--site` (Section 14) |
| `fcs pack prepare <request.json>` | Stages approved release archives on the nodes and prints their paths and digests, for FAE's pin step (Section 14). Replaces --prepare-packs |
| `fcs tools list` / `fcs tools show <id>` | Prints the tools a server would load, with effective `requires`, limits, `visible`, `enabled` and `blocked_by` |
| `fcs sets show <@name>` / `fcs sets list` | Prints where each set is declared and its value after narrowing (Section 7) |
| `fcs policy check` | Compiles the policy layers and lists every conflict with `requires` (Section 16) |
| `fcs call <id> <json>` | Runs one tool in-process in standalone mode (Section 17) with a local test identity and the given policy, then exits. Refused unless standalone mode is enabled; it never reaches a running server |

There is deliberately no client mode. A CLI that called a live server would be a second kind of caller, needing its own credentials, policy binding and audit identity, and a local socket on a shared HPC node would be one more surface to lock down. Operations on a live job, such as enabling or disabling a tool, go through FAE as admin calls on the signed channel (Section 18).

### Error model

Every tool returns `ToolResult<T> = Result<T, ToolError>`. Errors travel as MCP tool errors with a structured body, so FAE's engine branches on the code rather than parsing text.

Errors are one type, not a per-tool list: any tool may return any code. `spec.errors` (Section 6) only documents the codes a tool expects to return, for FAE's engine; it is not enforced. Inside tools and components, code uses `anyhow::Result` with `.context(…)` freely; the framework converts at the tool boundary.

```rust
/// Stable, numbered codes. New codes may be added; existing numbers never change.
#[non_exhaustive]
#[repr(u16)]
pub enum ErrorCode {
    Internal = 1000, InvalidArgument = 1001, NotFound = 1002, Conflict = 1003,
    Timeout = 1004, Cancelled = 1005, InvalidOutput = 1006,
    Unauthenticated = 2000, Denied = 2001, ApprovalRequired = 2002, OutOfScope = 2003,
    ToolDisabled = 2004,
    BudgetExceeded = 3000, LimitExceeded = 3001, DiskFull = 3002,
    Network = 4000, ChecksumMismatch = 4001, ProcessFailed = 4002,
}

pub struct ToolError {
    pub code: ErrorCode,
    pub message: String,        // safe for the LLM: no secrets, no paths outside granted sets
    pub retryable: bool,        // defaults from the code
    pub detail: Option<Value>,  // e.g. the rule that denied, the disabled tool, the completed steps
}

// In a tool: attach a code where FAE should branch on it; anything else becomes Internal.
let list = hub.list(&repo).await.context("listing repo files").code(ErrorCode::Network)?;
```

- A tool attaches a code with the `.code(…)` extension on any `Result` or `anyhow::Error`. An error without a code becomes `Internal`.
- Only `code`, `message`, `retryable` and `detail` reach FAE. The full `anyhow` chain goes to the trace, the audit log and the rank log; the caller gets it only as the redacted `diagnostic` described below, because it can carry host paths and upstream response text.
- Code ranges: 1xxx general, 2xxx authorization, 3xxx resources, 4xxx external. A new code is a new enum variant with a new number; FAE treats a number it does not know by its range.
- `Denied` names the rule that denied (`rule: "one-serve-per-rank"`) but never echoes the policy text. `ToolDisabled` is not retryable until the tool is re-enabled; its detail names the disabled tool and the completed steps.

#### How a failure travels up

A failure keeps one `ToolError` from where it starts to the top-level call, so any error at any depth reaches the caller with its code, where it happened, and how it got there.

- **Origin.** `ToolError::new`, the `From` conversions and `.code(…)` are `#[track_caller]`, so every error records the Rust `file:line` that raised it, including errors raised with `?`.
- **Frame notes.** An executor that knows more about where it is notes it on the error: a composite step (`at_step`), a parallel job (`at_job`), or a script line and exit status (`at_line`).
- **Stack.** Every call goes through the dispatcher frame. When a call fails, that frame pushes one entry onto the error's `stack`: the tool, its version, its `tool_call_id` and any notes. The error then returns to the parent unchanged, so the parent's frame adds the next entry. The stack is ordered innermost first. It is the same for every kind of executor: declarative `call` and `poll` steps, BashKit aliases and `fcs_parallel`, native tools and remote FCS ranks.
- **Scripts.** A BashKit step records the line of the command that failed with an `ERR` trap. A `DEBUG` trap clears a child failure that the script handled, for example with `|| true`. A script that fails after an unhandled child failure returns the child's error, so the root cause keeps its own code. Any other script failure is a new `ProcessFailed` error with `reason: script_failed`.
- **Logging.** The innermost failing frame writes the full message, the `anyhow` chain, the origin and its frame to the rank log once. Outer frames add their entry without logging again. Search the log for the `tool_call_id` in a frame to find the line.
- **What the caller sees.** `detail` carries `origin` (a crate-relative `file` and `line`), `stack`, the fixed-vocabulary `reason`, and `diagnostic`: the message and the chain with absolute paths, URL credentials and queries, secret-looking values and long tokens masked, at most 512 characters. The unmasked text stays in the rank log and the trace.
- **Across ranks.** A remote MCP result with `isError` fails the `mcp_call` step. If its body is an FCS error, its stack is continued; otherwise the error is `Network` with `reason: remote_tool_error`.

### Long-running work

`long_running` tools return a `Handle` at once and run their loop on a Tokio task owned by the runtime. Progress goes out as MCP progress notifications when FAE holds the stream open, and is always available through `io.flexserv.base.task.status`. The MCP cancel notification trips the call's cancellation, which the loop checks at every boundary.

### Idempotency

Each signed call carries a client-generated `call_id`. An `at_most_once` tool claims its `call_id` once per job, across restarts, after approval, and records the outcome, an error included. A retry with the same `call_id`, agent, tool and arguments gets the stored outcome; any mismatch, or a claim with no outcome (the rank died mid-run), is refused with `Conflict`, so the call never runs twice. `idempotent` tools simply run again; their steps skip finished work.

### Observability

- **Tracing:** spans per call with `call_id`, rank, agent and tool, written as JSON lines to the job directory, and to OTLP where the site allows.
- **Metrics:** per-tool calls, latency, decisions by effect, bytes downloaded per rank, current `enabled` state; loopback-only endpoint, summarized into `io.flexserv.base.host.metrics`.
- **Audit:** one entry per decision: `{seq, time, call_id, agent, tool, args_sha256, decision, rule, grant_summary, prev_sha256}`. Each entry hashes the previous one, and each rank appends to `${FLEXSERV_JOB_DIR}/audit/rank<k>.jsonl` as it runs, so the log survives a SIGKILL. Every response carries the rank's latest entry hash, which FAE keeps, so a later edit or truncation is detectable. Admin enable and disable calls are audited like any other.

### Versioning

- The protocol version is the `v1` in the auth header and the domain tag; FAE refuses an FCS reporting a different major version.
- Definitions use `apiVersion: fcs.flexserv.tacc/v2`. Older formats (v1alpha3 and earlier) are rejected, not migrated.
- Tool versions follow semver. Workflows and composite tools pin a major version (`io.flexserv.base.proc.start@2`); the manifest records the exact version resolved.
- The recipe repository is fetched at a pinned commit per job, recorded in `recipe.fetch`'s `source_sha`, so a plan can be reproduced.

## 13. Native tools and macros

Native tools are Rust-first, so the macros generate the definition from Rust instead of checking Rust against YAML. Four attribute macros cover it, the same family the code has today:

| Macro | Applied to | Generates and checks |
| --- | --- | --- |
| `#[fcs_toolset(...)]` | A unit struct in the toolset's module | The toolset's namespace, version, default `visible`, sets and ceiling; registers it in the `TOOLSET_SEEDS` slice (Section 23) |
| `#[fcs_tool(...)]` | A unit struct that implements `ToolExecution` | The tool's definition (name, version, `visible`, `enabled`, `fanout`, `distribute`, `execution`, `idempotency`, `requires`, `limits`, skills, dependencies) and schemas from its `Input` / `Output` types; registers its seed in the `SEEDS` slice and its runner in `RUNNERS` (Section 23) |
| `#[fcs_tool_input]` | The input struct | Adds `Serialize`, `Deserialize`, `JsonSchema` and `deny_unknown_fields`; reads field markers and adds the `x-fcs-*` extensions |
| `#[fcs_tool_output]` | The output struct | Adds `Serialize`, `Deserialize`, `JsonSchema`; refuses secret fields |

Attribute macros rather than derives: an attribute can add the serde and schema derives and `deny_unknown_fields` for you, and strip its own field markers, which a derive cannot.

### A native tool

```rust
use flexserv_fcs::prelude::*;

#[fcs_tool_input]
pub struct DownloadShardIn {
    pub repo_id: HfRepoId,                 // newtype; its JsonSchema carries the pattern
    pub revision: CommitSha,               // 40-hex commit, never a branch
    pub files: Vec<HfFile>,
    #[fcs(path = "@model_store")]
    pub target_dir: CheckedPath,            // only constructible after the enforcement point resolved it
    #[fcs(secret)]
    pub hf_token: Secret<String>,
    #[serde(default)]
    pub assign: Assign,                    // Modulo | SizeBalanced
}

#[fcs_tool_output]
pub struct DownloadReport {
    pub assigned: Vec<String>,
    pub downloaded_bytes: u64,
    pub skipped_existing: u32,
    pub verified: u32,
}

/// Download this rank's share of a model repo's files into a target directory.
#[fcs_tool(
    toolset = crate::tools::io::flexserv::model::hf_hub::ToolSet,
    name = "download_shard",
    version = "1.0.0",
    runtime(
        distribute = all,
        execution = "long_running",
        requires(files("@model_store" = "write"), http("@hf" = "read")),
        limits(wall_clock = "6h", memory = "1GiB", output = "64KiB"),
    ),
    skill = "resume-failed-download/SKILL.md",
)]
pub struct DownloadShard;

impl ToolExecution for DownloadShard {
    type Input = DownloadShardIn;
    type Output = DownloadReport;
    type State = DownloadState;            // the file list for this shard and progress so far
    // init / step (one file per step) / finish, as in Section 12
}
```

The first doc paragraph becomes the tool's description. `visible` and `enabled` default to the toolset's values and can be overridden by the tool's YAML overlay (Section 13).

### Field markers

| Marker | Field type | Schema extension | Effect |
| --- | --- | --- | --- |
| `#[fcs(path = "@set")]` | `CheckedPath` | `x-fcs-path` | Checked against the set's roots before the tool runs; fs re-checks it, under the root's fd, on every use. join builds a path under it |
| `#[fcs(secret)]` | `Secret<T>` | `x-fcs-secret` | Redacted to a SHA-256 prefix in logs, audit and errors. Refused in outputs |
| `#[fcs(enum_from = "programs")]` | `String` | `x-fcs-enum-from` | Must be a member of the named policy list |

### Compile-time checks

- Names are dotted lowercase segments; versions are exact semver.
- Markers are unit structs; input and output structs have no borrowed fields, `flatten`, `tag` / `untagged`, or manual serde derives (as today).
- `#[fcs(path)]` is on a `CheckedPath` field and `#[fcs(secret)]` on a `Secret<T>` field; an output has no secret field.
- `execution = "long_running"` requires `Output` to be returned through a handle; a `sync` tool cannot.
- `requires` uses only known scope names and access levels; mixing incompatible scopes fails.
- Dependencies (`native(T)` or `tool("name", "major")`) are well formed.

The source path mirroring the namespace (`src/tools/<namespace segments>/<tool>`) and `requires` fitting the toolset's ceiling are checked at registration, because they span crates.

### Registration and lint

Tools register into `linkme` distributed slices, so adding a tool needs no central list. The pack lint step (`cargo xtask fcs-lint`) checks the YAML side: every overlay names a registered native tool, ignored overlay fields are reported, every workflow and composite step calls a tool that exists at the pinned major version, and skill scopes hold. `cargo xtask fcs-schema-diff` prints the schema diff for a native tool between two builds, for review when a version bumps.

### YAML overlays for native tools

A native tool is a Rust module that implements its toolset and tool with the macros in Section 13. The Rust code is the source of truth for the name, version, input and output schemas, `requires`, fan-out and execution kind. The registry writes the schemas generated from Rust into the manifest, so every rank still agrees on what each tool accepts.

A `tool.yaml` beside a native tool is an **overlay**. Only three fields are read:

```yaml
# proc/start/tool.yaml   (overlay for the built-in native io.flexserv.base.proc.start, empty namespace)
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
runtime:
  visible: true
  enabled: true
  policy:                       # may only narrow what the Rust code declares
    exec: { vllm: { flags: { deny: [--trust-remote-code] } } }
```

Any other field (`input`, `fanout`, `requires` and so on) is ignored, and the loader logs a warning naming the tool, the field and the file; the pack lint step shows the same warning before deployment. `visible` and `enabled` may be flipped either way, since policy still decides who may call. `policy` may only narrow.

## 14. Pack release workflow

A pack reaches a job in four steps: the author lints it, CI signs and publishes a release, the site approves that release, and the job's bootstrap pins it by digest. Only the last step makes a pack loadable. No node ever fetches a pack by name, tag or URL, so a new release changes nothing until a site approves it and a new job pins it.

| Step | Who | Produces | Gate |
| --- | --- | --- | --- |
| 1. Lint | Pack author | A clean source tree | `fcs pack lint` (Section 15, stages 2 to 8) |
| 2. Release | Pack CI | A signed, immutable release | Tests, the schema-version check, a maintainer's approval to sign |
| 3. Approve | Site administrator | An entry in `site.pack_trust` | `fcs pack lint` on the release archive against the site configuration, all ten stages |
| 4. Pin | FAE, at job start | The `packs` entries in each rank's bootstrap | Only approved entries; FCS runs Section 15 on every rank |

### 1. Lint

The author runs `fcs pack lint <dir> --site <site-config>` against each site configuration the pack targets. Without `--site`, lint uses a stub site that declares every set and connection the pack names, so a missing site entry shows up only in step 3. Native toolsets in FlexServ-FCS also run `cargo xtask fcs-lint`, and `cargo xtask fcs-schema-diff` for any tool whose version changes. `fcs call` runs a tool in-process against fixtures in standalone mode.

### 2. Release

CI runs on a `pack-v<version>` tag, as the release workflow does today:

1. **Test.** Unit tests, `fcs pack lint` and the `fcs call` fixtures against a test site.
2. **Regenerate.** The vLLM argument spec is regenerated from the vLLM in the current image (Section 26). A difference from the committed spec fails the build.
3. **Check versions.** CI compares every tool's schemas with the previous release's manifest. A breaking change without a major version bump fails the build: an input that rejects what the previous version accepted, or an output that drops or retypes a field.
4. **Inventory.** CI writes `pack.yaml` with the pack id, version, publisher and the SHA-256 of every file except `pack.yaml` and `pack.sig`, sorted by path. The **pack digest** is the SHA-256 of the `pack.yaml` bytes. Since `pack.yaml` lists every other file, that one digest pins the whole pack.
5. **Sign.** The publisher key signs the `pack.yaml` bytes with Ed25519, writing `pack.sig`.
6. **Publish.** The archive, a whole-archive `.sha256` sidecar and `pack-source.json` (source commit and versions) go to the release. The existing publication helper is kept: it checks that the tag resolves to the built commit, compares every uploaded asset's size and digest before publishing, and never overwrites a published release. A version, once published, is never rebuilt.

**Who holds the keys.** Each publisher has one Ed25519 signing key. It lives in a protected CI environment that only tag builds can use, and only after a maintainer approves the run. Pull-request and branch builds never sign. The public key is published with the publisher's documentation and copied into each site's `trusted_publishers`. To rotate, a site adds the new key before its first use and removes the old one once no approved release still needs it. If a key is compromised, sites remove it at once, and every release it signed stops loading in new jobs.

The built-in native tools follow the same path through the FCS binary's own release. Their pack is compiled in, so it needs no digest pin of its own: the binary's SHA-256 in the manifest covers it.

### 3. Approve

The administrator selects a site, system and partition. Gateway and FCS use one shared Rust implementation to read `<Site>_site.yaml` and optionally `<Site>_override.yaml`. The selection, exact file contents and absence of the optional file are bound to the job through `site_snapshot_sha256`. A mismatch stops startup. Job paths and temporary credentials stay outside both files.

A pack can define `variables`, `resources`, `connections` and `policies` once in `settings.yaml`. The signed inventory includes this file when present. A site variable such as `${site.variables.flexserv_shared_resource_dir}` can supply a value. Whole-value references preserve type. Each override requires an exact pack ID, full existing key path and value type. An unknown key adds nothing. A type mismatch leaves that key at the pack value. Apply the other valid entries. Pack settings cannot grant access beyond site policy or modify tool and workflow files directly.

An administrator can use `fcs site approve` to review an archive. The default policy requires an exact match on pack ID, publisher, pack version and signed inventory digest. A new FlexServ release can reuse approval of identical signed contents. A site can instead authorize a publisher for bounded namespaces and grants. A conflicting exact approval blocks that fallback. Installing an archive cannot edit site trust.

Example of the trust section in the site file, with illustrative key and digest placeholders

```yaml
site:
  pack_trust:
    approval: digest
    trusted_publishers:
      tacc-flexserv: { ed25519: "b64url(public key)" }
    approved_packs:
      - id: io.flexserv.backend.vllm
        version: 1.4.0
        sha256: "<pack digest>"
        publisher: tacc-flexserv
        ceiling:                          # the pack ceiling (Section 16, layer 3)
          files: { "@model_store": write, "@job_dir": write }
          http:  { "@hf": read }
          exec:  { "@programs": [vllm] }
```

Before committing, the administrator runs `fcs pack lint <archive> --site <site-config>`, which runs all ten stages of Section 15, signature and policy included. It also prints the pack's effective `requires` against the ceiling and every conflict with site policy. A clean run there means every rank on that system will load the pack.

### 4. Pin

At job start, the Gateway passes exact initial pack identities, versions, digests and publisher keys in the protected bootstrap. Every rank checks the same selection and configuration fingerprint. A job may narrow the grants further. Additional IDs must pass the same frozen site rules and job grants.

For development only, `--allow-unsigned` loads a local directory in standalone mode. It is refused in job mode.

### Managing signed packs in a running job

- **Add.** The administrator submits a signed ZIP through FlexServ-UI or the Gateway. The Gateway publishes its tools and NativeShell resources once every target rank confirms the same release. Uploading identical bytes again has no effect.
- **Reload.** For a pack added during the job, verify the stored ZIP again and rebuild each rank's catalog. Reload keeps the same release, job grants and site snapshot.
- **Withdraw.** Remove dependent packs first. Withdraw the selected ID from the job's desired set. Wait for all ranks to confirm that generation before installing an approved replacement or rolling back to a retained ZIP. Removing a watched file alone leaves the active copy intact.
- **Change startup pins or site trust.** Launch a new instance. An administrator's withdrawal affects only the selected job. Site approvals stay frozen for the job's lifetime. A standalone FCS watcher accepts additions only.

## 15. Pack validation at load

FCS checks every pack at startup, before it registers with FAE, in ten fixed stages. Each stage reads only what the earlier stages accepted, so no check ever sees a file whose bytes were not verified. Every failure has one of three results: the rank refuses to start, the tool is marked unavailable, or a warning is logged. `fcs pack lint` runs the same code, so the only load failures a clean lint cannot predict are those that depend on the host: its trusted keys, site sets, connections and policy.

### Trust

Loading a pack adds tools, so it is a security decision made outside the agent:

- `pack.yaml` lists the SHA-256 of every file (the current checksum inventory, kept), and is signed with the publisher's Ed25519 key. A missing, extra, linked or special file fails the load.
- The job bootstrap pins startup packs. Each additional ID must pass the frozen trust checks. Unsigned development sources cannot enter a managed job.
- Pack digests are part of the manifest hash, so every rank loads identical packs.
- Job or site policy gives each pack a ceiling of primitive scopes. Every tool's `requires` must fit it, and toolset and tool fragments can only narrow further.

### Stages, in order

| # | Stage | Checks | On failure |
| --- | --- | --- | --- |
| 1 | Trust | The release agrees with the startup pins or authorized addition, passes `site.pack_trust`, verifies its file list and signature, and claims a unique namespace | Refuse an invalid startup set or reject a new addition |
| 2 | Parse | Every YAML file parses; `apiVersion: fcs.flexserv.tacc/v2` (older formats are rejected); `kind` is known; no unknown keys; no `name` or `toolset` field; id segments are `[a-z0-9_]`; no `tool.yaml` has both `steps` and `program` | Refuse to start |
| 3 | Ids and overlays | Native tools are registered from the binary; YAML ids come from paths; no id is defined twice across all packs; every overlay names a registered native tool | Refuse to start. An overlay field other than `visible`, `enabled` or `policy` is ignored with a warning |
| 4 | Schemas | `input` and `output` are valid JSON Schema 2020-12; every `$ref` resolves inside the pack; `x-fcs-*` extensions are known and on the right types; no output field is a secret; each template instance validates against its `config_schema` and is expanded | Refuse to start |
| 5 | References | Every `@name` is declared in `uses_sets` or `sets`, has a description and is the right kind for its key; every `uses_sets` source holds the name on this host; each `program` in a tool body is a file in the pack's inventory or an entry of a declared programs set | Refuse to start. A connection missing from this host's `site.connections`, or from the tool's `requires.http`, makes the tool unavailable |
| 6 | Dependency graph | Every call resolves at its pinned major version; no cycle; nesting at most 8; static step inputs fit the callee's schema; native `dependencies` exist; a skill's workflow calls only tools in its scope | Refuse to start |
| 7 | `requires` and runtime | Only known keys, access levels and long-form fields; tool ⊆ toolset ceiling ⊆ pack ceiling (from the site's approved entry, Section 14); in the graph's topological order, a composite's `requires` is computed as the union of its steps, or its written one covers that union; `world: fixed` only with `distribute: all`; `execution` agrees with the tool's output type | Refuse to start |
| 8 | Templating | Every `${{ }}` parses; roots and functions are known; `secret.*` appears only in auth slots; `params.<field>` exists in the input schema; `steps.<id>` names an earlier step and a field of its output; no object or array is embedded in text; connection names, program names and tool ids are literal | Refuse to start |
| 9 | Policy | Compile the layers in order (Section 16); a line that widens the layer before it is rejected with its file and line; intersect each tool's `requires` with the result | Widening: refuse to start. A conflict: the tool is unavailable and composites list it in `blocked_by`. In audit mode, a warning |
| 10 | Manifest | Build the canonical manifest and its hash (Section 4); the rank reports the hash at registration | FAE refuses a job whose ranks disagree |

### What each outcome means

- **Refuse to start.** The rank exits non-zero before it registers, so FAE sees it missing. The report lists every failure found in the failing stage, each with its file and line, not just the first one. Later stages are skipped, because their inputs are not yet trusted.
- **Unavailable.** The tool stays listed in `fcs tools show` and in FAE's tool list with `unavailable: [{ reason, detail }]`, and every call returns `Denied` with that detail. Nothing else on the rank is affected.
- **Warning.** It goes to the startup log and to lint output, and nothing changes.

### What load cannot check

Three kinds of rule depend on a call's input or on remote state, so they are enforced per call and never reported at load:

- `where` conditions, option and flag rules, and budgets (Section 16).
- An absolute `program` path a launch spec names at call time, including its digest pin (Section 20).
- The schemas of remote MCP tools under `remote_tools`, and whether a remote server is reachable at all.

## 16. Policy layers

One policy schema, evaluated in-process by FCS, decides every call. It is made of typed sections (sets, bindings, profiles, tool rules, CEL rules, budgets, approvals), and built-in defaults cover the common case, so most jobs run with no policy file. Policy is evaluated natively; CEL appears only in `where` clauses and `rules`. There is no Cedar.

### One schema instead of six inputs

| Current input | Becomes |
| --- | --- |
| `--deploy-policy` (filesystem, programs, environment, execution profiles) | `sets` and `profiles` (files, exec, sandbox) |
| `--workflow-policy` (budgets, poll approvals, contexts, resources) | `budgets`; poll approvals become ordinary tool rules |
| `--connections` (principals and tools per connection) | network `sets` and the `credential` key; URLs, limits, signing and delegation stay in the connection file (Section 7) |
| `FCS_AUTHORIZATION_FILE` (delegation grants) | The per-call `Grant` created by the enforcement point |
| `FCS_ALLOWED_TOOLS` | `tools:` rules |
| Tool `spec.policy` | `requires` in the tool, plus optional `policy.yaml` fragments |

### Layers

Each layer can only narrow the one before it. The compiler intersects them and rejects any line that would widen, naming the file and line.

1. **Baseline**, compiled into the binary and counted in the manifest hash: the widest any job can get.
2. **Site policy**, shipped with FlexServ's site configuration: sets such as `@system_ro`, program locations, sandbox backends available on that system.
3. **Pack ceiling**, granted to each pack by site or job policy.
4. **Toolset `policy.yaml`**, then **tool `policy.yaml`** (or a native tool's overlay).
5. **Job policy**, delivered with the job's bootstrap.

A job with no job policy runs on the layers above it.

### Built-in defaults

These apply whenever a policy says nothing:

| Area | Default |
| --- | --- |
| Approvals by default | A tool declared `idempotency: at_most_once` (it creates or submits something that a repeat would duplicate) asks once per exact call; every other granted call is allowed. Any policy layer can set `allow`, `ask` or `ask_once` for a tool. |
| Profiles | `observer`: read `@job_dir` and `@model_store`, `host: read`, no exec, no network. `operator`: `observer` plus write `@job_dir` and `@model_store`, the network sets of the tools it calls, and the programs in the site's `programs` list |
| Bindings | agent `workflow` → `operator`; `monitor` → `observer`; `admin` → `admin`, which reaches only the admin API and `io.flexserv.base.fcs.terminal.*` (site policy decides which terminal modes); `planned` → unbound (prose-only skills off) |
| Sets | `job_dir` = `${FLEXSERV_JOB_DIR}/**`; `model_store` = `${SCRATCH}/flexserv/models/**`; `scratch` = `${SCRATCH}/flexserv/**`; toolsets add their own, such as `hf` |
| Tool limits | `wall_clock: 10m`, `output: 1MiB`, unless the tool declares its own |
| Budgets | none, except `at_most_once` tools: 16 calls per job |
| Sandbox | per program, as in Section 20 |
| Approvals | through FAE's broker; 10 minute timeout; deny on timeout; an approval covers one exact call (tool + argument hash) |
| Mode | `enforce` |

### Policy file

A job policy states only what it changes:

```yaml
# fcs-policy.yaml (job policy)
apiVersion: fcs.flexserv.tacc/v2
kind: Policy
mode: enforce                        # enforce | audit (lower layers are always enforced)

sets:
  recipes: ["raw.githubusercontent.com/tapis-project/vllm-recipes/**"]

profiles:
  operator:
    http:
      "@hf": { read: allow, credential: hf_token }     # credential comes from the call's secret field
    exec:
      vllm:
        flags:   { deny: [--trust-remote-code] }
        options:
          --tensor-parallel-size: { max: "${{host.gpus}}" }
          --download-dir: deny
          --speculative-config:
            schema: { $ref: "vllm-args#/speculative_config" }
            paths: { /model: "@model_store" }           # JSON pointer -> set; also mounted read-only
          --hf-overrides: ask
        env_allow: [VLLM_*, NCCL_*, CUDA_*, HF_HOME, PYTORCH_CUDA_ALLOC_CONF]
    limits: { wall_clock: 48h, processes: 512 }

tools:
  hf_hub.download_shard:
    allow: true
    where: 'input.files.map(f, f.size).sum() <= 2 * 1024 * 1024 * 1024 * 1024'   # 2 TiB per call
  io.flexserv.base.proc.start: ask_once                # first launch needs the user; restarts don't

rules:                                 # may only deny or ask
  - id: one-serve-per-rank
    when: 'request.tool == "io.flexserv.base.proc.start" && job.running_processes(rank) > 0'
    effect: deny
    reason: A rank runs at most one vLLM server

budgets:
  io.flexserv.base.proc.start:       { max_calls: 16 }
  http.bytes:        { "@hf": 4TiB, "@recipes": 50MiB }
  fs.bytes_written: { "@model_store": 4TiB }
```

### requires versus policy

`requires` and `policy` answer different questions and are written by different people:

|  | `requires` | `policy` |
| --- | --- | --- |
| Says | What this tool must be able to touch to do its job | What the people running FCS allow, ask about or forbid |
| Written by | The tool's author, once, in the tool definition | The site, the job, and optionally the author for extra limits |
| Shape | Only resources and access: `files: { "@model_store": write }` | Effects (`allow`, `ask`, `deny`), option and flag rules, `where` conditions, budgets |
| Used for | The tool's upper bound: it can never be granted more. Also the load checks, the generated reference and `readOnlyHint` | Cutting that bound down for this site or job, and deciding when to ask a human |

The grant for one call is `requires` ∩ every policy layer, so each side does work the other cannot. Without `requires`, a tool would start from everything its caller's profile allows: a pure arithmetic tool called by an `operator` could write `@model_store`. With `requires: {}` it gets nothing, whatever the profile says. Without `policy`, a site could not forbid `--trust-remote-code` or cap a download at 2 TiB without editing every tool. The `policy` field inside a tool definition is optional and rare. It is only for limits the author wants on every deployment, such as the `deny` in the overlay below; it can never add to `requires`.

`requires` is a request, not a guarantee: policy always wins. When the two conflict, because a policy layer denies or narrows away something a tool needs, FCS settles it at load time, not in the middle of a call:

1. **Detect.** After the policy layers are compiled, the registry intersects each tool's `requires` with the result. Any entry that comes out empty is a conflict, such as `@hf: read` when job policy denies `@hf`.
2. **Mark the tool unavailable.** The tool stays listed but shows `unavailable: [{ requires: "http @hf read", denied_by: "job policy, line 12" }]`, and every call returns `Denied` with the same detail. Composite tools that reach it show it in `blocked_by`, as for a disabled tool.
3. **Tell people.** The startup log and `fcs policy check` list every conflict with both sides, so an administrator sees, before any call, that a policy line has switched a tool off.

An entry the tool can work without, such as an optional mirror, is marked `optional: true` in `requires`. Denying an optional need does not make the tool unavailable; the tool sees at run time that the grant lacks it and falls back. Narrowing is not a conflict while something remains: if job policy cuts `@model_store` to one model directory, a tool that writes `@model_store` still works, but only inside that directory.

What each policy outcome does to one `requires` entry:

| Policy result for the entry | Required entry (default) | Entry with `optional: true` |
| --- | --- | --- |
| Allowed as written | Runs | Runs |
| Allowed, with the set narrowed but not empty | Runs inside the narrowed set; a call whose arguments fall outside it gets `OutOfScope` | Same |
| `ask` | Not a conflict. The call waits for approval (only the first one, with `ask_once`) | Same |
| Access lowered, such as `write` to `read` | Conflict: the tool is unavailable | Available; the grant holds only `read` |
| Denied, or the set narrowed to nothing | Conflict: the tool is unavailable | Available; the entry is missing from the grant and the tool falls back |
| A program in `exec` denied | Conflict: the tool is unavailable | Available without that program |
| Job policy in `audit` mode | Reported as a warning; the tool stays available, and each call is logged as it would have been decided | Same |

Conflicts are decided once, each time policy is loaded. Rules that depend on a call's input (`where`, option and flag rules, budgets) cannot be checked at load, so they deny or ask per call and are never reported as conflicts. A composite whose step tool is unavailable is unavailable too, and lists that tool in `blocked_by`.

## 17. AuthN: identity, mTLS and signed calls

Two layers protect every call. The existing per-run mutual TLS proves which gateway and which FCS are on each end of a connection. A new per-call Ed25519 signature proves that FAE signed this exact call for this rank, process and moment. FAE-Guard, the only holder of the signing key, signs it and checks no policy; every decision is made on the rank. FCS verifies both offline, with no authorization server.

### Identities

| Identity | Created by | Lives in | Purpose |
| --- | --- | --- | --- |
| Run CA (P-256) | Trusted bootstrap at run start (`issue_and_stage`) | Nowhere after issuance: its private key is never written | Signs the run's certificates; constrained to end certificates |
| Gateway client certificate | Trusted bootstrap | Gateway | mTLS client; identity `spiffe://flexserv.internal/jobs/<job>/deployments/<dep>/runs/<run>/gateway` |
| FCS server certificate, one per instance | Trusted bootstrap | certs/rank\<k>.pem and .key in the job directory, written by FAE before the job; the key is deleted once loaded | mTLS server; identity `…/runs/<run>/fcs/<instance>`, bound to its endpoint host and rank |
| FAE call-signing key (Ed25519) | FAE-Guard at job start | FAE-Guard memory | Signs every call |
| Approval key (Ed25519) | Approval broker at job start | Broker memory (separate process in a later phase) | Signs user approvals |
| Epoch (16 random bytes) | Each FCS at startup | FCS memory, FAE registry | Tells a restarted FCS apart from its predecessor |
| Agent id | FAE (`workflow`, `monitor`, `planned`, `admin`) | Each signed call | The principal that policy bindings match |
| Tapis user | Gateway login | Signed call metadata, audit | Audit only; never used for authorization at FCS |

### Transport: per-run mTLS (kept)

- TLS 1.3 with client certificates required on every job-mode connection.
- FCS accepts a client only if its certificate chains to this run's CA **and** has the gateway role, the gateway SPIFFE identity and the exact DER fingerprint recorded in the run manifest. The gateway checks each FCS the same way, by rank.
- Every open connection is dropped when the run's lifetime ends.
- MCP runs over rmcp's streamable HTTP without sessions, on `/mcp`. Vault, stream, terminal, telemetry and service operations are FCS's own `fcs.*` tools, called over `/mcp` and admitted like any tool. Two data channels stay as routes, each request signed like a call: a terminal's WebSocket and a log stream. Each opens only with a channel that `io.flexserv.base.fcs.terminal.attach` or `io.flexserv.base.fcs.stream.open` returned to the same agent. A channel lives until its own expiry: at most the job's end (`job_end`), or 8 hours when the job has none, which `fcs serve --terminal-session-max` overrides. When it expires the connection closes and the terminal keeps running; the user attaches again with a new channel.

**Key handling (change).** Today each certificate's private key is written as a file in the run directory. Each FCS deletes its key file immediately after loading it, and the run directory must be job-private (node-local `/tmp` under the job's tmpfs where available, else a `0700` directory with `0600` files created `O_EXCL`). A leftover file is then useless after the job, matching v1's "keys only in memory".

**Standalone mode** stays for local development: loopback only, bearer tokens from `FCS_IDENTITIES_FILE`. The unauthenticated demo-user fallback is removed, and `fcs serve` refuses a non-loopback `--bind` in standalone mode.

### Bootstrap and registration

The trusted bootstrap already validates `SLURM_JOB_ID`, `SLURM_PROCID` and `SLURMD_NODENAME` against a protected per-rank launch map and strips gateway credentials from the environment. It additionally hands each rank:

```json
{
  "v": 1,
  "job_id": "12345678",
  "job_end": 1763906400,
  "fae_url": "https://<gateway>/fae/v1/register",
  "fae_cert_sha256": "<hex>",
  "fae_sign_pub": "b64url(Ed25519 public key)",
  "approval_pub": "b64url(Ed25519 public key)",
  "packs": [{ "id": "io.flexserv.backend.vllm", "version": "1.0.0", "sha256": "…", "publisher_pub": "…" }],
  "job_policy": "<YAML, optional>"
}
```

Everything here is public: keys, digests and policy. Registration is pushed by each rank, over mTLS with that rank's own certificate:

- Before the job starts, FAE writes `certs/rank<k>.pem` and `certs/rank<k>.key` into the job directory, one pair per rank. Each certificate carries that rank's SAN URI, `spiffe://flexserv.internal/jobs/<job>/deployments/<deployment>/runs/<run>/fcs/<instance_id>`. FAE also writes the bootstrap file above, with `fae_url`, `fae_cert_sha256` and `job_end`. Every file is written under a temporary name and renamed into place, so no FCS reads a half-written file.
- `fcs serve` waits, with a timeout, until its bootstrap and its own rank's certificate and key exist. It takes its rank from `SLURM_PROCID`, and refuses to start unless the key is mode `0600`, is owned by the job's user and matches the certificate. It deletes the key file once loaded. These are the paths and the selection rule in phase 3; today's staging, one directory per instance under the run's TLS directory and chosen by instance id, moves to them.
- The FCS binds a free port, then calls `fae_url` over mTLS with its rank's certificate, and checks FAE's certificate against `fae_cert_sha256`. It sends its rank, node, instance id, an address FAE can reach (the node's hostname, not the wildcard address it bound), its epoch, manifest hash, job id and a timestamp. It retries with backoff within the same timeout; if FAE never answers, `fcs serve` exits non-zero and Slurm reports the rank as failed.
- FAE checks that the certificate's SAN names the rank being claimed (through the instance in the signed job manifest and its `cert_sha256` pin), that the address resolves to that node, that the timestamp is within 120 s and that the manifest hash matches every other rank, then records `(rank, epoch, address)`.
- From then on every call from FAE carries a signed header, and FAE pins the FCS's server certificate to that rank's certificate. No route is served unsigned. Each rank has its own certificate, so v1's HMAC enrollment secret is removed.
- A restarted rank has a new epoch and registers again. FAE replaces that rank's endpoint and epoch, and calls signed for the old epoch are refused by the new process.
- FAE deletes or revokes the job's certificates when the job ends.

Outside HPC the contract is the same; only how the files reach each node is left to the deployment. FAE's side (a registration endpoint that compute nodes can reach, per-rank certificate issuance and the SAN-to-rank check) is gateway work.

### Per-call signature

Each request carries one header; its fields are also plain text:

```text
FlexServ-Auth: v1; job=12345678; rank=2; epoch=<hex16>; agent=workflow;
               seq=41; exp=1763820060; sig=<b64url 64 bytes>
```

The signed bytes use a fixed-width layout, so FCS's verifier, FAE-Guard's signer (both Rust, in separate repositories) and any independent reference produce the same bytes with no canonicalization step. Every request signs its route as well as its body, so a signature made for one route is useless at another:

| Field | Encoding | Bytes |
| --- | --- | --- |
| Domain tag | ASCII `flexserv-call-v1` | 16 |
| job | u64 big-endian | 8 |
| rank | u32 big-endian | 4 |
| epoch | raw | 16 |
| agent | SHA-256 of the agent name, first 16 bytes | 16 |
| seq | u64 big-endian; accepted once per (rank, epoch), and no more than 64 below the highest accepted | 8 |
| exp | u64 big-endian, Unix seconds, at most 60 s after signing | 8 |
| body | SHA-256 of the exact HTTP body bytes; of no bytes when there is no body | 32 |
| route | SHA-256 of the method, a space, and the path with its query, such as POST /mcp or GET /fcs/v1/terminals/7/stream | 32 |

The body hash covers the JSON-RPC request, so the tool name, the arguments and `params._meta.fcs` (the `call_id` and any approval token) are signed too.

**FCS checks on every call, in order:** the TLS peer passed the pinned check; the header parses; the signature verifies against `fae_sign_pub` over this request's route and body; job, rank and epoch are this process's; `seq` has not been accepted before and is no more than 64 below the highest accepted; `exp` has not passed and is at most 60 s ahead; the agent has a binding. `seq` advances only on success. Then the policy pipeline runs (Section 18).

This replaces the `x-fcs-delegated-principal` and `x-fcs-delegated-scopes` headers, which are deleted.

## 18. AuthZ: per-call authorization

### Enforcement pipeline

Every call runs these steps in order and stops at the first refusal:

1. **Authenticate:** the call verifier passed (Section 17), giving job, rank, epoch and agent.
2. **Bind:** match the agent to a profile. No binding means deny.
3. **Visible and enabled:** an invisible tool is never callable over MCP; a disabled tool returns `ToolDisabled`.
4. **Validate arguments:** JSON Schema, then `x-fcs-path` into `CheckedPath`, then `x-fcs-enum-from`; for launch specs, option and flag rules.
5. **Ceiling check:** the tool's `requires` ∩ the profile must cover every scope it declares, or deny with `OutOfScope`.
6. **Decide:** the tool rule, its `where` clause and the CEL rules give allow, ask or deny.
7. **Budgets:** reserve the call's budget; release the unused part when it ends.
8. **Approval:** on ask, return `approval_required` with a challenge; continue only with a matching signed approval.
9. **Create the grant:** `requires` ∩ profile ∩ tool rule, with the tightest limits from each.
10. **Audit, then run.** The audit entry records call id, agent, tool, argument hash, decision and the rule that decided it.

FAE-Guard signs without checking policy. Every decision is made here, on each rank; a call that policy refuses costs FAE one round trip and returns the same error code.

### Approvals

When policy says ask, FCS returns `approval_required` with a challenge `{call_id, tool, args_sha256, exp}`. FAE's broker shows the user the tool and its arguments; on approval it signs the challenge with the approval key, and FAE retries with the token in the body. FCS accepts it only if it verifies against `approval_pub` and matches the exact tool and argument hash. The approval key must not be reachable from the LLM path.

### Admin calls

Enabling or disabling a tool is a signed call from agent `admin` to `io.flexserv.base.fcs.admin.set_enabled` on every rank. It is bound to an admin-only profile, audited like any call, and its result reports the new state and the affected `blocked_by` entries. The `admin` profile holds no resource grants and reaches only these admin operations and the interactive terminal tools `io.flexserv.base.fcs.terminal.open`, `attach` and `close`; site policy still decides which terminal modes it may open. The Gateway uses it for host shells, which it opens only for a caller holding the admin secret.

### Teardown

At job end FAE sends a signed `io.flexserv.base.fcs.shutdown` to each rank. FCS stops its processes, flushes its audit log and exits. Signing keys exist only in memory and certificate keys are deleted at load, so a SIGKILL from Slurm leaves nothing usable.

### Threats covered

| Threat | Covered by |
| --- | --- |
| Other users on shared nodes | mTLS pinned by role, identity and fingerprint; signed calls; job-private run directory; key files deleted on load |
| Sniffing the interconnect | TLS 1.3 on every connection |
| Stale FCS from an earlier job | Per-run CA and certificates; job in every signature; epochs for restarts; hard expiry |
| Replay of a captured call | Sequence numbers per (rank, epoch); 60 s expiry |
| FAE hijacked by prompt injection | The LLM is not a principal and has no path to FCS; its typed choices are bounded by FCS policy, option rules, budgets and the approval key |

## 19. Outbound access

Every request FCS makes to another service (Hugging Face, Tapis, a REST or MCP endpoint) goes through a host-owned **connection**. A tool names a connection and a path; the host decides the base URL, allowed URLs, methods, limits and credentials. This layer exists today and is kept; only who-may-use-it moves into policy.

- A pack can only say "call connection `tapis` at `/v3/apps`". It cannot name a host, widen `allow`, or attach a credential.
- Private IP ranges are refused unless `allow_private` lists them; plain HTTP is refused except for explicit loopback fixtures.
- A connection's `base_url` is configuration, not a secret. Tools never take a base URL from the vault, so lint can check every request against `allow`.

**What moves into policy:** the per-connection `principals` and `tools` lists become network `sets` in profiles (`http: { "@tapis": write }`), and an attached credential becomes the `credential:` key of that rule. Everything else stays in this file.

### Secret vault

An in-memory store, scoped to each caller identity and lost on restart.

- Values arrive through `/fcs/v1/secrets` (create, replace by revision, revoke) or from environment variables named in the host file.
- No route returns a value; listing shows key names, revisions, times and expiry only.
- Limits: 1 MiB per value, 64 keys per batch, 1,024 keys and 8 MiB per identity, 32 MiB in all.
- Tools declare the secrets they use in `runtime.requires.secrets` and refer to them by alias. A value is filled in only after the call is authorized, and only into a declared slot such as a header. It never appears in tool parameters, process arguments or process environments.
- Writing to the vault needs its own policy permission; holding a tool grant does not imply it.

### Token delegation (Tapis)

**Tapis base URL.** A Tapis connection names no fixed host. FCS takes the base URL from the token it is about to send: it decodes the JWT, reads `iss` (for example `https://tacc.tapis.io/v3/tokens`), and keeps its scheme and host (`https://tacc.tapis.io`). Each user therefore reaches their own tenant without writing a URL anywhere, in input or in the vault. The connection keeps only the bound, `allow: ["https://*.tapis.io"]`. FCS checks the derived URL against those rules before it attaches the token, so a token whose `iss` names any other host is refused with `OutOfScope` and never sent. The JWT's signature is not checked here, because Tapis itself verifies the token; the allow rules are what keep it on approved hosts.

A Tapis tool acts as the signed-in user, so it needs that user's `X-Tapis-Token`. It can come from either of two places:

- **Passthrough:** the gateway forwards the user's token on the incoming request, and the step copies it onto the outbound call (`auth.header_passthrough`).
- **Vault:** the token was uploaded earlier as `tapis.access_token` and is injected by alias (`auth.inject`).

The connection's `delegation` block limits both: which header names may be forwarded, which vault keys may be used, where they may go (headers only) and which URLs may receive them. Delegated requests never follow redirects, so a token cannot be bounced to another host. After a 401, FCS does not retry with the other source.

### Request signing (RFC 9421)

Some services want a signature instead of a bearer token. A `signing:` profile names an Ed25519 seed in the vault, a key id, the URL scopes it covers and a signature lifetime. FCS signs the method, URL and a `Content-Digest` (SHA-256 of the exact body, including multipart boundaries) and sends standard `Signature` and `Signature-Input` headers. The receiver checks the signature, timestamps and nonce. This is the outbound counterpart of `FlexServ-Auth`.

### BashKit and outbound access

Scripts get no network of their own. When a grant has hosts, BashKit's HTTP transport is replaced by FCS's connection client, so script requests use the same connections, budgets and credential rules as `rest` steps (Section 11).

## 20. Process launch and sandboxing

There is no program-specific launch tool. `io.flexserv.base.proc.start` takes a structured launch spec, and the sandbox for each program is a typed block in policy. Both are structured so that policy checks keys and values, never a rendered command line or raw sandbox flags.

### Launch spec

| Field | Type | Purpose |
| --- | --- | --- |
| `program` | name | Resolved by policy to an absolute path or a container image; never a raw path from the caller |
| `args` | ordered list of strings | Positional words, such as `serve` and the model path |
| `options` | map: flag → scalar, list or JSON | Flags that take a value; a list repeats the flag; a JSON value is passed as one argument |
| `flags` | set of strings | Flags with no value; rendered sorted, and a repeated flag is a load error |
| `env` | map | Filtered by the program's `env_allow` |
| `stdin` | optional string | Text written to the program's standard input, rendered like an option value; a program tool's output\_parse (Section 6) reads its stdout, and is not part of the spec FCS runs |
| `ready` | optional probe | `{http: {port, path, expect}}` (`expect` is the status code, default 200), `{tcp: {port}}` or `{log: {pattern}}`, used by `io.flexserv.base.proc.wait_ready` |

```yaml
program: vllm
args: [serve, /scratch/flexserv/models/deepseek-ai/DeepSeek-V4.1-Flash/<commit>]
options:
  --tensor-parallel-size: 8
  --pipeline-parallel-size: 2
  --nnodes: 2
  --node-rank: 1
  --master-addr: 10.0.0.11
  --master-port: "${{fcs.port.master}}"
  --speculative-config:
    method: eagle
    model: /scratch/flexserv/models/org/draft/<commit>
    num_speculative_tokens: 3
flags: [--headless]
env: { NCCL_SOCKET_IFNAME: ib0, HF_HUB_OFFLINE: "1", TRANSFORMERS_OFFLINE: "1" }
ready: null                          # workers have no API endpoint
```

`plan.compose` produces one such spec per rank (Section 21); `io.flexserv.base.proc.start` only runs it.

**How `program` names an executable.** A launch spec may write `program` in three forms:

| Form | Example | Resolved to |
| --- | --- | --- |
| A name | `vllm` | The path a `programs` set maps that name to, resolved once at startup |
| A path inside the tool | `bin/hfget` | That file in the tool's own directory, covered by the pack's digests |
| An absolute path | `/opt/apps/vllm/0.11.0/bin/vllm` | That file, used as written |

An absolute path is allowed, but it is still checked: FCS canonicalizes it (following symlinks) and runs it only if the result matches an entry of a `programs` set the call is granted. A `programs` set therefore holds names, paths or globs, and may pin a digest:

```yaml
# site.resources, sets for one system
programs:
  kind: programs
  description: Executables FCS may start on Vista
  value:
    vllm: /opt/apps/vllm/0.11.0/bin/vllm                  # name -> path; launch specs can say program: vllm
    bc:   /usr/bin/bc
    user_vllm:                                            # any vllm in a user's own environments
      path: "${user_root}/envs/*/bin/vllm"
    hfget_static:
      path: /work/shared/flexserv/bin/hfget
      sha256: 3b1f...e9                                   # refused if the file changes
```

Policy rules (`exec.<program>`) are keyed by the entry's name, so `program: /home/u/envs/vllm-dev/bin/vllm` is governed by the `user_vllm` rules. A path that matches no granted entry is refused with `OutOfScope`, naming the canonical path. Allowing a new path widens access, so it must come from the site's set; a job policy can only narrow it, for example to one environment.

### Rendering rules

- **Keys are exact flags** (`--max-num-seqs`, `-p`), so there is no guessing between `-x` and `--x`.
- **`--key=value` by default.** In space style (`--key value`) a value can inject a flag: `{"--served-model-name": "--trust-remote-code"}` would become two tokens. Programs that need space style set `option_style: space` in policy, and FCS then rejects any option value or positional arg that starts with `-`.
- **Deterministic order:** `program`, `args` as given, options sorted by key, flags sorted. Every rank's audit hash for the same spec is identical.
- **Never through a shell.** FCS passes the argument vector directly to `exec`, so no value needs quoting.
- **Port placeholders.** $`{{fcs.port.api}}` and $`{{fcs.port.master}}` are filled at launch by the FCS on that node, from the policy's port range, after a bind test, and returned in the `io.flexserv.base.proc.start` result. Every rank must use the same master port, so the launch input names it once, in `world_ports.master`, and every rank of the world receives that number. Each FCS checks it against its own port range; rank 0's FCS binds it, and the other ranks connect to it. The master address is rank 0's node from the run manifest, `fcs.world.master_addr`.
- **Limits.** Each JSON value is at most 64 KiB, and the rendered argument vector plus environment must fit the OS limit (`ARG_MAX`); FCS checks before exec and fails with `InvalidArgument`.

### JSON-valued options

Many vLLM options take JSON: `--speculative-config`, `--compilation-config`, `--hf-overrides`, `--kv-transfer-config`, `--override-generation-config`, `--limit-mm-per-prompt`. Their values are written as structured YAML or JSON, never as pre-quoted strings.

- **Rendering:** canonical JSON (RFC 8785: sorted keys, compact), in `=` form: `--speculative-config={"method":"eagle","model":"…","num_speculative_tokens":3}`. The same config gives the same bytes on every rank, whatever order the recipe wrote it in.
- **List or JSON array:** which one a list means comes from the program's argument spec. For vLLM the spec is generated per installed version from vLLM's own argument definitions, and says for each option whether it is JSON-typed, repeatable or a plain value. A program without a spec uses: object → JSON, list → repeated flag, and an explicit `{ json: [...] }` for a JSON array.
- **One spelling only.** Recent vLLM versions also accept dotted sub-keys (`--compilation-config.mode 3`) and shorthands (`-O3`). `plan.compose` folds those into the full JSON value, and `io.flexserv.base.proc.start` rejects any dotted sub-key or alias, so a rule on `--compilation-config` cannot be bypassed.
- **Policy inside the value.** A rule on a JSON option can carry a `schema`, `paths` (JSON pointer → set) and a CEL `where` (Section 16). Each path named in `paths` is checked against its set **and added to the sandbox as a read-only mount**: the draft model in `--speculative-config.model` is a second model, and the process cannot read it otherwise.

### Sandbox: one schema for processes

The sandbox is set per program, in policy, at `exec.<program>.sandbox`. A program tool's `tool.yaml` may request one; lower policy layers can only narrow it. Shared fields:

```yaml
exec:
  vllm:
    sandbox:
      backend: [apptainer, bwrap]     # first whose startup probe passed; never unconfined
      require: [base, cgroup]         # refuse to start if any is missing
      harden: [landlock, seccomp]     # added where the kernel supports them
      network: host                   # none | host
      mounts:
        - { from: "@system_ro" }                           # site list, mounted at the same paths
        - { from: "@model_store", to: /models, mode: ro }
        - { from: "@job_dir", to: /work, mode: rw }
      tmpfs: [/tmp]
      devices: [gpu]                  # bwrap: /dev/nvidia* or /dev/kfd + /dev/dri; apptainer: --nv or --rocm
      workdir: /work
```

Mounts name **sets from the grant**, never free paths: FCS refuses a mount whose set the call is not granted, and `mode: rw` needs write access to that set. The tool's own directory is always added read-only at `/fcs/tool` (Section 4). One mount list serves both backends: FCS renders it as `--ro-bind-fd` / `--bind-fd` for bwrap or `--bind src:dst:ro` for Apptainer.

**bwrap extras**

```yaml
      bwrap:
        symlinks: { /lib: usr/lib, /lib64: usr/lib64, /bin: usr/bin }
        dirs: [/run/user]             # --dir
        hostname: fcs-rank1           # --hostname
        as_pid_1: false               # --as-pid-1
        disable_userns: true          # --disable-userns (bwrap 0.8+): no nested user namespaces
```

- **Always set by FCS:** `--unshare-all --unshare-user --die-with-parent --new-session --cap-drop ALL --clearenv --proc /proc --dev /dev`, then `--setenv` for each allowed variable; mounts are passed as file descriptors. `--share-net` is added only for `network: host`.
- **Not expressible:** `--cap-add`, `--dev-bind` of anything except listed devices, `--bind-data` / `--ro-bind-data`, `--userns` descriptors, a caller-supplied `--seccomp` descriptor, overlays.

**Apptainer extras**

```yaml
      apptainer:
        image: "@vllm_images"         # allowed .sif paths; the launch spec's program resolves to one
        writable_tmpfs: false         # --writable-tmpfs
        userns: auto                  # --userns where setuid mode is unavailable (probed)
```

- **Always set by FCS:** `--containall`, `--no-home`, `--no-privs`, `--drop-caps ALL`, `--no-eval`, `--no-mount hostfs,bind-paths,home,cwd`, and `--env` for each allowed variable. `--no-mount bind-paths` stops the site's `apptainer.conf` from adding mounts silently.
- **Not expressible:** `--fakeroot`, `--writable`, `--overlay`, `--security`, `--keep-privs`.

The flag sets above must be checked against the bwrap and Apptainer versions installed on Vista, LS6 and Stampede3; `--disable-userns` and the `--no-mount` list are version-dependent.

### Layers every process gets

| Layer | Applies to | What it does | Needs |
| --- | --- | --- | --- |
| Base (always) | Every process | New session and process group; `PR_SET_NO_NEW_PRIVS`; parent-death signal; inherited descriptors closed; environment reset to `env_allow`; umask 077; working directory in the job directory; `RLIMIT_NPROC`, `RLIMIT_NOFILE`, `RLIMIT_CORE=0` | Nothing |
| Slurm cgroup | Every process | CPU, memory and GPU device limits of the allocation | Present on TACC systems |
| bwrap | Programs not shipped as images | Mount namespace showing only the grant; new PID namespace | bwrap with unprivileged user namespaces; probed |
| Apptainer | Programs shipped as images, such as FlexServ's vLLM builds | Runs the image, binding only granted directories | Apptainer and an image in an allowed set |
| Landlock, seccomp | On top of either backend, where available | Kernel-enforced filesystem allowlist and system-call filter | Probed; never required |

FCS refuses to start a program whose required backend is unavailable rather than silently downgrading. `basic` (base layer only) runs only when policy names it. The current `Native` (unconfined) default is removed.

bwrap is found in this order, and policy can pin the choice: the system's own `bwrap`; then a FlexServ-provided static build in a shared directory, pinned by path and SHA-256 and checked before every use. A shared-directory build cannot be setuid, so it works only where unprivileged user namespaces are allowed; the startup probe runs it once with a trivial command.

### Defaults

Most packs and jobs write no sandbox block:

| Program kind | Default sandbox |
| --- | --- |
| Native install (site `programs` list or a pack's `bin/`) | `backend: [bwrap]`; `@system_ro` mounted at the same paths with the usual `/lib`, `/lib64`, `/bin` symlinks; `/tmp` tmpfs; `@job_dir` read-write at the working directory; GPUs from the job's allocation; `network: none` unless the tool needs network |
| Container image (an `@*_images` set) | `backend: [apptainer, bwrap]` with the same mounts and devices |
| vLLM | As the image default, plus `network: host` (NCCL and the API port) and `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` |

`@system_ro` and the default symlinks come from FlexServ's site configuration for each system (Vista is aarch64, LS6 x86\_64); a startup probe only checks them.

### Network for started processes

vLLM must accept API traffic on rank 0 and open NCCL connections between ranks on ports it picks itself, so per-port rules cannot be enforced and are not offered. Instead:

- vLLM always starts offline, with a local model path, so it never downloads anything. All downloads go through `hf_hub.download_shard` and `http`.
- The API port is chosen by FCS from a policy range and bound to the high-speed interface; the gateway is the only intended client.

### Script sandbox (BashKit)

BashKit confines scripts, not processes, so it has its own block in policy (`bashkit:`) instead of a backend entry. It shares the `mounts` and `network` vocabulary; the other keys map onto BashKit's own settings:

```yaml
bashkit:
  profile: hardened                 # hardened | standard (interactive is refused)
  languages: [bash]                 # add python (Monty), cpython, sqlite or typescript per job
  mounts: [{ from: "@job_dir", to: /work, mode: rw }]
  network: none                     # or the grant's hosts, through FCS's HTTP transport
  builtins: { deny: [] }
  limits:
    max_commands: 10000
    max_loop_iterations: 10000
    max_total_loop_iterations: 1000000
    max_function_depth: 16
    timeout: 30s
    max_stdout_bytes: 1MiB
    max_stderr_bytes: 1MiB
    fs_max_total_bytes: 64MiB
    fs_max_file_size: 16MiB
    fs_max_file_count: 10000
    max_memory: 64MiB
```

The command, loop, depth, timeout and output limits are BashKit's library defaults; the filesystem and memory values are proposals to confirm. This applies to the `hardened`/`standard` profiles where it has them; the current FCS settings (2,000 commands, 90 s) are replaced by these. The `ssh` and `git` builtins are never enabled.

### Process supervisor

| Concern | Design |
| --- | --- |
| Identity | `ProcHandle { pid, pgid, start_time }`; start time from `/proc/<pid>/stat` guards against PID reuse |
| Stop | SIGTERM to the process group, 30 s grace (policy-tunable), then SIGKILL; then sweep anything left in FCS's session |
| Logs | stdout and stderr to `${FLEXSERV_JOB_DIR}/logs/<tool>/rank<k>.log`, size-capped with rotation; `io.flexserv.base.proc.logs` returns a bounded tail with secrets redacted |
| Readiness | Per launch spec: HTTP probe or log pattern, with a timeout, in `io.flexserv.base.proc.wait_ready` |
| Restart | None by default; a restart is a new `io.flexserv.base.proc.start` call and counts against the budget |
| Disable | Disabling `io.flexserv.base.proc.start` stops new launches only; running processes continue, and `io.flexserv.base.proc.status`, `io.flexserv.base.proc.logs`, `io.flexserv.base.proc.stop` stay callable |
| Teardown | On shutdown, FCS exit, or loss of FAE for longer than the policy limit: stop everything it started |

# Part IV. Reference and implementation plan

## 21. Worked example: download and serve a model with vLLM

The user supplies a Hugging Face token and a model id. One workflow downloads the model to `$SCRATCH` across all ranks; a second plans and launches vLLM, either step by step with the user (guided) or from an ordered list of preferred strategies (automated). Every step is a tool call under the same policy and audit.

### A. Download

1. **List.** `hf_hub.list_files` (rank 0) resolves the revision to a commit SHA and returns every file with its size and, for LFS files, its SHA-256, plus the total.
2. **Check space.** `io.flexserv.base.fs.stat` on the target filesystem returns free bytes; FAE stops if the model does not fit with a margin.
3. **Download.** `hf_hub.download_shard` declares `distribute: all`. FAE sends it to every rank with the full file list and target `${SCRATCH}/flexserv/models/<org>/<repo>/<commit>`, and every rank of the run takes its share. Each rank sorts the list by path in byte order, keeps file *i* if *i* mod `fcs.size` = `fcs.rank`, and downloads one file per loop step: write to `<file>.partial`, resume with range requests, verify size and SHA-256, rename into place, skip files already present and correct.
4. **Verify.** `hf_hub.verify` (rank 0) checks every file and writes `.flexserv-complete` with the commit SHA. The deploy workflow refuses a model directory without it.

`$SCRATCH` is shared, so the ranks' disjoint shares add up to one complete copy. `assign: size_balanced` (largest file first, to the rank with the fewest bytes so far) evens out wall-clock time when shard sizes vary. The token travels only in the `hf_token` secret field: never on disk, never in a process environment, only a hash prefix in logs and audit.

If an admin disables `hf_hub.download_shard` mid-run, each rank finishes the file it is on and stops before the next; re-running after re-enabling skips the finished files.

### B. Deploy, guided

**Step 1, detect hardware.** `deploy.observe_rank` declares `distribute: all`: every rank runs `io.flexserv.base.host.info` and `io.flexserv.base.host.metrics`, and FAE returns one row per rank. `plan.resources` folds its `members` into one `ClusterResources`: nodes, GPUs per node, GPU kind and compute architecture, free VRAM per GPU, host memory within the cgroup limit, interconnect, and rank 0's address on the high-speed network.

FCS matches hardware by compute architecture, not by GPU model. The recipes toolset ships `conf/arch-map.yaml`, which maps architectures to recipe keys and models; an architecture not in the table is an error, not a guess.

| Architecture | Detected from | Recipe key | Models (examples) |
| --- | --- | --- | --- |
| `sm90` | NVML compute capability 9.0 | `hopper` | H100, H200, GH200 |
| `sm100` | NVML compute capability 10.0 | `blackwell` | B200, GB200 |
| `gfx942` | amdsmi target (CDNA 3) | `amd` | MI300X, MI325X |
| `gfx950` | amdsmi target (CDNA 4) | `amd` | MI355X |

Overrides for the exact model apply when the recipe lists it; generation, brand and `arch:` overrides always apply; overrides written for a different model of the same architecture are offered only as optional tuning, because they often encode that model's memory size.

**Step 2, load the recipe.** `recipe.fetch` (rank 0) looks the model up in the recipe index and fetches the recipe, the strategy definitions and the hardware taxonomy from `tapis-project/vllm-recipes` at a pinned commit, recorded as `source_sha`. It also reads the local `config.json` to confirm architecture and context length.

**Step 3, find feasible strategies.** `plan.strategies` is pure Rust with no primitives. A strategy is feasible when: the recipe lists it (or marks it supported) for this GPU; its node count fits (`single_node_*` one node, `multi_node_*` at least two); the GPU floor is met; weights fit in GPUs used × free VRAM per GPU; host memory covers any CPU offload; the installed vLLM meets the recipe's minimum version. `pd_cluster` needs a router and is not offered in this version. In guided mode the user picks one; a single feasible strategy is preselected but still confirmed.

**Step 4, compose the launch.** `plan.compose` builds `options`, `flags` and `env` in the recipe's precedence order:

1. `model.base_args`, `model.base_env`
2. recipe `hardware_overrides` (brand, then generation)
3. variant `extra_args`, `extra_env`, then variant `hardware_overrides` (generation, then exact GPU)
4. the strategy's own args and env
5. `strategy_overrides.<id>`
6. enabled features, last

Plain options and flags combine last-one-wins per key; `--no-x` removes `--x`. **JSON-valued options combine by JSON merge patch (RFC 7396):** a later layer states only the keys it changes, and `null` deletes a key. A variant that only changes `num_speculative_tokens` therefore keeps `method` and `model`. Dotted sub-keys and aliases in the recipe are folded into the full JSON value here. A token the installed vLLM's argument spec does not know is an error.

Role arguments per rank come from a FlexServ `roles.yaml` keyed by strategy, so no flags are hard-coded in Rust:

| Strategy family | Rank 0 (vLLM API rank) | Ranks 1 to N−1 (workers) |
| --- | --- | --- |
| `multi_node_tp`, `multi_node_tep`, `multi_node_tp_pp` | `--nnodes N --node-rank 0 --master-addr <head> --master-port ${{fcs.port.master}}` | The same with `--node-rank r` and `--headless` |
| `multi_node_dep` | `--data-parallel-size D --data-parallel-size-local L --data-parallel-address <head> --data-parallel-rpc-port ${{fcs.port.master}}` | The same plus `--headless --data-parallel-start-rank r·L` |
| `single_node_*` | Full command | Not started |

Per-rank environment: `CUDA_VISIBLE_DEVICES` from the job's GPUs, `NCCL_SOCKET_IFNAME` and `GLOO_SOCKET_IFNAME` from the high-speed interface, `VLLM_HOST_IP`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`. The result is one launch spec per rank (Section 20), with the source of every option recorded. `plan.compose` returns options in two groups: **required** (base, variant, strategy, roles, matching hardware overrides), shown as the proposed command, and **optional** (opt-in features such as speculative decoding, tuning from other models of the same architecture), offered as choices with their source.

The guided UI shows each rank's full command and the source of each flag before launch. On a GPU model the recipe does not list, the plan is marked unverified, and a failed readiness check returns the logs from every rank.

**Step 5, launch.** `deploy.start_rank` declares `distribute: all` and `world: fixed`. FAE sends it to every rank with the `targets` from `plan.compose`. Each rank the plan names takes its own launch spec with `io.flexserv.base.data.for_rank` and runs `io.flexserv.base.proc.start`; a rank the plan does not name is skipped. On each rank, policy checks the spec's options and flags, mounts the model directory (and any draft model named inside `--speculative-config`) read-only, and the first `io.flexserv.base.proc.start` of the job asks the user. `io.flexserv.base.proc.wait_ready` polls rank 0's `/health` until it answers or times out; on timeout FAE returns the last log lines from every rank.

### C. Deploy, automated

The user or the gateway gives an ordered preference list such as `[multi_node_tep, multi_node_tp, single_node_tp]`. Steps 1 to 3 run as above; the planner takes the first preference that is feasible. If none is, the workflow stops and reports the feasible list rather than falling back silently. Steps 4 and 5 run with the required options only and no user prompt, except where policy asks.

## 22. Tool catalog for the vLLM workflow

Eleven toolsets cover the workflow. Each tool is a thin typed wrapper over an L1 component, which holds the logic and is unit-testable without MCP. All are native except the two `deploy` tools, which are YAML tools in the pack; all start enabled.

**Namespaces.** The built-in tools ship in FCS and the rest in packs. The built-in toolsets `host`, `fs`, `proc`, `script`, `task` (the `core` row below) and `io.flexserv.base.fcs.admin` are top-level, in the empty namespace: they wrap primitives and serve every workflow. Everything specific to vLLM lives in the namespace `io.flexserv.backend.vllm`, the directory that holds its `pack.yaml` (Section 4). Every vLLM tool sits in a toolset inside that namespace, never directly in the namespace directory. The `recipe`, `plan` and `deploy` toolsets below are `io.flexserv.backend.vllm.recipe`, `io.flexserv.backend.vllm.plan` and `io.flexserv.backend.vllm.deploy`, the `hf_hub` toolset is `io.flexserv.model.hf_hub`, and the table uses their short names (calls between tools resolve a short name within the caller's namespace). Tapis REST callers and the workflows built on them live in the namespace `io.tapis`. Model download (`hf_hub`) lives in `io.flexserv.model` and SGLang in `io.flexserv.backend.sglang`; demo and tutorial tools ship only as examples.

FlexServ-FCS-Pack ships each namespace as its own pack root with its own `pack.yaml`: `packs/vllm`, `packs/sglang`, `packs/model`, `packs/tapis` and the three `packs/workbench-*` roots. The Tapis helpers are `io.tapis.ops`. `task` has `io.flexserv.base.task.status`, plus `io.flexserv.base.task.result` and `io.flexserv.base.task.cancel` for long-running calls, which return a `Handle`, and `io.flexserv.base.task.operation_status`, `io.flexserv.base.task.operation_events` and `io.flexserv.base.task.operation_cancel` for detached REST and MCP calls. No namespace ships its own status, result or cancel tools.

| Tool | Toolset | Built on | Visible | Runs on | Input → output |
| --- | --- | --- | --- | --- | --- |
| `io.flexserv.base.host.info` | host | host | yes | single | `{}` → `HostInfo` (including sandbox probes) |
| `io.flexserv.base.host.metrics` | host | host | yes | single | `{}` → `HostMetrics` |
| `io.flexserv.base.fs.list` | fs | fs | yes | single | `{path, depth, glob}` → `[Entry]` |
| `io.flexserv.base.fs.stat` | fs | fs | yes | single | `{path}` → `Meta` (size, mtime, mode, free bytes) |
| `io.flexserv.base.fs.find` | fs | fs | yes | single | `{root, name_glob, max_results}` → `[path]` |
| `io.flexserv.base.fs.read_text` | fs | fs | yes | single | `{path, max_bytes}` → `{text, truncated}` |
| `io.flexserv.base.fs.write_text` | fs | fs | no | single | `{path, text, mode}` → `{bytes}` |
| `io.flexserv.base.fs.read_bytes` | fs | fs | no | single | `{path, offset, len}` → stream |
| `io.flexserv.base.fs.write_bytes` | fs | fs | no | single | `{path, mode}` + stream → `{bytes, sha256}` |
| `io.flexserv.base.fs.mkdir_all` | fs | fs | no | single | `{path}` → `{created}` |
| `hf_hub.list_files` | hf\_hub | http | yes | rank0 | `{repo_id, revision, hf_token}` → `{commit, files, total_bytes}` |
| `hf_hub.download_shard` | hf\_hub | http, fs | yes | all | Section 13 schema → `DownloadReport` (long-running) |
| `hf_hub.verify` | hf\_hub | fs | yes | rank0 | `{dir, commit, files}` → `{ok, missing, mismatched}` |
| `recipe.fetch` | recipe | http | yes | rank0 | `{model_id}` → `{recipe, strategies, taxonomy, source_sha}` |
| `recipe.index` | recipe | http | no | rank0 | `{refresh}` → `{models}` |
| `plan.resources` | plan | none | yes | single | `{observations, allocations}` → `ClusterResources` |
| `plan.strategies` | plan | none | yes | single | `{recipe, variant, features, cluster}` → `[FeasibleStrategy]` |
| `plan.compose` | plan | none | yes | single | `{recipe, variant, features, strategy, cluster, model_dir}` → `{targets: [{ranks, input: LaunchSpec}], provenance}` |
| `io.flexserv.base.proc.start` | proc | exec | yes | single | `LaunchSpec` → `Handle` |
| `io.flexserv.base.proc.status` | proc | exec | yes | single | `{handle}` → `{state, pid, exit, uptime}` |
| `io.flexserv.base.proc.wait_ready` | proc | exec, http (loopback) | yes | rank0 | `{handle, probe, timeout}` → `{ready, after_s}` (long-running) |
| `io.flexserv.base.proc.logs` | proc | fs | yes | single | `{handle, tail_bytes}` → `{text}` (redacted) |
| `io.flexserv.base.proc.stop` | proc | exec | yes | single | `{handle, grace_s}` → `ExitInfo` |
| `io.flexserv.base.data.for_rank` | data | none | no | single | `{targets: [{ranks, input}]}` → the `input` of the part that names this rank |
| `deploy.observe_rank` | deploy | `io.flexserv.base.host.info`, `io.flexserv.base.host.metrics` | yes | all | `{}` → per rank `{info, metrics}` |
| `deploy.start_rank` | deploy | `io.flexserv.base.data.for_rank`, `io.flexserv.base.proc.start` | yes | all, `world: fixed` | `{targets: [{ranks, input: LaunchSpec}]}` → per rank `Handle` |
| `io.flexserv.base.task.status` | core | none | yes | single | `{handle}` → progress, partial or final result |
| `io.flexserv.base.script.run` | script | bashkit | no | single | `{script, mounts}` → `{stdout, stderr, exit}` |
| `io.flexserv.base.fcs.admin.set_enabled` | admin | none | admin only | single | `{tool, enabled}` → `{tool, enabled, blocked_by}` |
| `io.flexserv.base.fcs.shutdown` | admin | exec | admin only | single | `{grace_s}` → `{stopped}` |

The **Runs on** column is the tool's `fanout` (`single` or `rank0`), or `all` for a `distribute: all` tool. For an `all` tool FAE returns one result with each rank's output in `members` (Section 11).

**Key contracts**

- `plan.*` tools are pure: everything they need is input, and they touch no primitive. A recipe file and a `ClusterResources` value are a complete test case.
- `io.flexserv.base.proc.start` takes only a launch spec (Section 20). `program` must be in the policy's programs list; the model directory must hold `.flexserv-complete`.
- A `Handle` is `{rank, epoch, id}`. If FAE restarts, it can query `io.flexserv.base.proc.status` and `io.flexserv.base.task.status` with stored handles as long as the FCS epoch is unchanged.
- Results are bounded: every tool has an output limit, and text results report `truncated: true` rather than failing.

## 23. Implementation plan

### Implementation plan

Each phase changes docs first, then tests, then code, deletes what it made unused, and ends with something that runs end to end.

| Phase | Delivers | Exit criterion |
| --- | --- | --- |
| 1. Definitions | v1 tool and toolset YAML, ids from paths, native overlays, `visible` / `enabled`, field markers, manifest with Rust-generated schemas | Every example pack converted and loading; two ranks report the same manifest hash |
| 2. Execution loop | `init` / `step` / `finish`, halting conditions, boundary checks, `poll` on the same loop, admin `set_enabled`, `blocked_by` | Disabling `hf_hub.download_shard` mid-run stops each rank after its current file; a composite tool stops before its next step |
| 3. Signed calls | `FlexServ-Auth`, epochs, sequence numbers, registration with manifest hash, key files deleted at load; delegated headers removed | Every check in Section 17 fails closed for a forged, replayed, expired or stale call; FCS's verifier and FAE-Guard's signer agree on the shared signature vectors |
| 4. Policy | One schema, five layers, defaults, option and flag rules, budgets, approvals, hash-chained audit | A job with no policy file runs download and deploy; the Section 16 example policy is enforced; every decision audited |
| 5. Launch and sandbox | Launch spec with JSON options, `plan.compose` with merge patch, base layer, bwrap from the schema, Apptainer backend | Guided and automated vLLM deployment, including `--speculative-config`, on 1 and 2 nodes on Vista and LS6 |
| 6. Packs and skills | `pack.yaml` with Ed25519 signatures, SEP-2640 skills, skill mirrors removed | An unsigned or altered pack is refused in job mode; FAE runs `deploy-vllm` from `skills/list` |
| 7. Hardening | Landlock and seccomp where available, BashKit HTTP through `http`, approvals UX | Red-team pass on the prompt-injection tests below |

### Module layers

The detailed plan follows the crate from the bottom up, in eight module layers, M1 to M8. They are called M rather than L so they are not confused with the L0, L1 and L2 tool layers of Section 2. **A module may use only modules in lower layers.** The rule is what lets each layer be built and tested before the one above it, so every type a layer needs is defined in that layer or below. In particular, everything that is pure data (the launch spec, the compiled policy rules, templates and their rendering) sits low, so the services and the enforcement code above can share it without importing each other.

```text
src/
  core/        M1  ids, digests, canonical JSON, units, errors, limits, requires, merge patch
  schema/      M2  serde types for every YAML kind and the bootstrap; templates (parse and render);
                   the launch spec
  prim/        M3  the policy IR (resolved rules, compiled CEL), Grant and GrantIssuer, checked
                   paths, backend traits, the five primitives
  services/    M4  sandbox, supervisor, net (HTTP and MCP), vault, context, bashkit_host,
                   terminals, log streams, runtime archive
  startup/     M5  pack trust, the ten load stages, registry, policy compiler, manifest
  security/    M6  enrollment, call verifier, identity, policy engine, budgets, approvals,
                   idempotency store, enforcement point, audit
  exec/        M7  ToolExecution, ToolCtx, the loop, step kinds, parallel scheduler, dispatcher,
                   tasks, native runner table
  surface/     M8  HTTP stack (verify layer + rmcp), /fcs/v1 routes, CLI
  tools/       components (today's tools/commons) and native tools; see below
crates/fcs-tool-macros/   generates code against core, schema and exec::native::__private
xtask/                    new crate: fcs-lint, fcs-schema-diff, layers
vendor/flexserv-core, flexserv-job-security, flexserv-runtime-archive   below M1, shared with FAE
```

**Native tools and components.** `tools/` sits beside M8. It may use `core`, `schema`, the primitive handles in `prim`, `exec::{ctx, tool, native}` and the components in `tools/commons`, and nothing else; components follow the same rule. The macros' output is held to the same allowance: `#[fcs_tool]` emits paths only into `exec::native::__private`, which re-exports the seed types and slices from `startup::natives` and `run_loop` from `exec`. `cargo xtask layers` allows `__private` only in the macro crate's output. Today 169 files under `src/tools` import `framework` or `runtime` directly, most often the process supervisor, authorization and `runtime::http`. They move in phases, not at once: `cargo xtask layers` reads an allowlist of today's violations, fails on any new one, and the allowlist must shrink to empty by the end of phase 5, when the process backend lands. The 43,000 lines of `tools/commons` (the deployment planner, provisioning, network and host services) are L1 components in the Section 2 sense. They follow the same rule as tools.

**Enforcing the layers.** `cargo xtask layers` parses every file with `syn` and rejects an upward reference in a `use` item, an inline `crate::` path or a macro-emitted `::flexserv_fcs::` path. A module with no layer is an error too. Modules in the same layer may use each other as long as they form no cycle, which `xtask layers` also checks. `flexserv_fcs::prelude` (Section 13) re-exports exactly the `tools/` allowance.

**No FCS code in FAE.** FAE-Guard only signs (Section 11), so the crate has no gateway build. What FAE needs is published as data: the JSON Schemas of the wire types (`fcs schema --wire`) and the signature test vectors (M6). M3 still does no OS I/O: its file, process, HTTP, secret and script work goes through backend traits implemented in M4, so every primitive is tested against a fake backend.

Where today's modules go:

| Today | v2 module | Plan |
| --- | --- | --- |
| `framework/native/mod.rs` (`ToolError`, `Scope`, `Services`), `native/requirements.rs` | `core/`, `exec/tool.rs`, `exec/ctx.rs` | Change: errors and requires move to `core`; `Scope`, the role enums and `Services` are removed |
| `framework/native/{registration,resolved}.rs` | `startup/natives.rs`, `exec/native.rs` | Change: seeds and runners split |
| `framework/fcs_pack/model.rs`, `fcs_pack/schema.rs`, `config/` | `schema/` | Change: the v1 YAML kinds |
| `framework/fcs_pack/patch.rs` | `core/merge_patch.rs` | Keep: RFC 7396 merge patch, used by `plan.compose`; no longer used by the loader |
| `framework/template.rs` | `schema/template.rs` | Change: parsing and rendering, both pure |
| `tools/commons/deployment/host/secure_fs.rs` | `services/fs (the FsBackend of prim::Fs)` | Replace: `services::fs::BeneathFs` (built) gives the same no-follow guarantee by per-component `O_NOFOLLOW` opens; delete `secure_fs.rs` when the legacy deployment natives stop using it |
| `runtime/process_supervisor*`, `framework/process_runner/` | `services/supervisor`, `services/sandbox` | Keep the supervisor; the runner becomes the launcher |
| `runtime/http/`, `runtime/callers/`, `config/connections.rs` | `services/net` | Keep, with the changes in M4 |
| `runtime/vault/` (incl. `http.rs`), `framework/tool_context.rs` | `services/vault`, `services/context` | Keep |
| `runtime/terminal/`, `runtime/log_streams*`, `runtime/archive.rs`, `vendor/flexserv-runtime-archive` | `services/terminal`, `services/logs`, `services/archive` | Keep |
| `framework/bashkit_runtime.rs` | `services/bashkit_host` | Change: BashKit 0.21 |
| `framework/fcs_pack/{loader,checksum,templates,skills}.rs`, `framework/tool_registry.rs`, `framework/catalog.rs`, `framework/policy_derivation.rs` | `startup/` | Change |
| `runtime/ingress.rs`, `framework/distributed.rs`, `bootstrap/`, `framework/authorization/` | `security/` | Change |
| `framework/{tool_dispatcher,invocation,execution_context,workflows}.rs`, `tools/commons/workflow/parallel.rs`, `tools/workflow/` | `exec/` | Change |
| `framework/service_controls.rs`, `framework/workflow_controls.rs` | `tools/fcs/` | Change: become the admin and task tools |
| `src/bin/flexserv-capability-server/`, `framework/mcp_tools/` | `surface/`, `src/bin/fcs.rs` | Change |
| `config/host_config.rs`, `bootstrap/pack_prepare.rs` | `surface/cli` (`fcs site validate`, `fcs pack prepare`) | Resolve site policy in memory and verify signed archives |

**Dependencies.** New, each pinned with `=` like the rest: `anyhow`; `semver` with its `serde` feature; `clap` with `derive`; `syn` (xtask only); `regex` (option `pattern` rules); `tower` and `tracing` as direct dependencies (the verify layer and `TraceSink`; today they arrive through `axum` and `rmcp`); and a CEL interpreter for `where`, pinned to an exact version once phase 4 picks the crate (the candidates are `cel-interpreter` and its successor `cel`). Changed features: `schemars` adds `semver1` and `url2`; `bashkit` moves from `=0.19.0` to `=0.21.1` and adds `http_client` (for `http_transport`) and `python` (for the Monty interpreter and `MeteredAllocator`). Canonical JSON and the units are small modules in `core`, tested against the RFC vectors. Nothing is removed; `zip` stays for the archive format.

Which layers each phase of the table above touches:

| Phase | Layers |
| --- | --- |
| 1. Definitions | M1, M2, M5 (stages 2 to 8, registry), M7 (ToolExecution, ToolCtx, runner table, LegacyRunner), macros, `xtask` |
| 2. Execution loop | M3 (Grant; fs, http, host, bashkit), M4 (fs, net, vault, host, bashkit\_host on BashKit 0.21), M5 (`resolve_baseline`, enabled flags, `blocked_by`), M6 (`BaselineAdmit`, standalone identities), M7 |
| 3. Signed calls | M6 (registration client, call verifier), M7 (fcs.\* route tools, channels), M8 (verify layer, data routes) |
| 4. Policy | M3 (policy IR), M5 (compiler, stage 9, manifest), M6 (engine, enforcement point, audit) |
| 5. Launch and sandbox | M3 (`exec`), M4 (sandbox launcher, supervisor) |
| 6. Packs and skills | M5 (stage 1 signature), M8 (CLI, skills) |
| 7. Hardening | M3, M4 |

Each phase uses only what earlier phases delivered, and each ships a binary that runs on ranks:

- Phase 1 lands the M7 types the macro emits into (`ToolExecution`, `ToolCtx`, the runner table). The manifest is built with no policy hash (`build_manifest` takes `Option<&CompiledPolicy>`; phase 4 adds it).
- Phase 2 switches each runner to `run_loop` as its tool is ported. It also lands the fs, http, host and bashkit primitives with their M4 backends and the BashKit 0.21 upgrade, and `startup::resolve_baseline`, which turns the site's sets and the built-in baseline profiles into a `CompiledPolicy` without layers or CEL. The dispatcher holds an `Arc<dyn Admit>`; phase 2 ships `BaselineAdmit`, a real (not test-only) admitter that enforces the baseline policy, until phase 4 supplies the enforcement point. Root calls come from `StandaloneIdentities`, so phase 2 needs nothing from phase 3.
- Phase 5 lands the exec primitive and the sandbox, and the `tools/` allowlist reaches zero there.

Each layer below lists its types and functions, marks each one keep, change or new, and names the live code it comes from. Signatures are the contract to build to; private helpers are left to the implementation. Some small types appear only in signatures. `JsonPointer` and `VaultKey` live in core. `McpAction` (call or list) and `Inject` (headers and query, each a template) live in schema. `GrantSummary` (set and program names, never values), `ScriptGrantSpec` (the resolved `bashkit:` block), `CelVars`, `OutboundRequest`, `InboundResponse`, `ByteBudget`, `ByteStream` (a boxed `Stream` of `Bytes`), `PortLease` (bound sockets, released just before exec), `FsOp` and `FsReply` live in prim. `Provenance` (pack and path, or native module), `ResolvedRuntime` (`ToolRuntime` with defaults applied), `Skill`, `LoadOptions` (`upto`, `allow_unsigned`) and `FragmentScope` (toolset or tool) live in startup. `BashkitCall` and `ToolState` live in exec, and `ServiceHandles` (vault, logs, terminals, archive) in surface.

### M1. core

Plain data types with no I/O and no FCS imports. Everything above uses them, so they are written first and change least. Names here are chosen not to clash with `std`, `bytes` or `tokio` types: sizes are `ByteSize`, durations are `Span`.

```rust
// core/id.rs (new; replaces string ids and fcs_pack::checksum::namespace_path)
pub struct Segment(Box<str>);                     // [a-z0-9_]+, checked by Segment::new
pub struct Namespace(Vec<Segment>);                // io.flexserv.backend.vllm
pub struct ToolsetId { pub ns: Namespace, pub name: Segment }
pub struct ToolId { pub toolset: ToolsetId, pub name: Segment }
pub struct SetName(Segment);                       // written @model_store
pub struct ConnectionName(Segment);                // written tapis
pub struct ToolRef { pub target: RefTarget, pub major: u64 }   // hf_hub.verify@1, parsed from YAML
pub enum RefTarget { Full(ToolId), Short { toolset: Segment, tool: Segment } }   // .a.b@1: Full, never resolved
// as short; a Full id in the empty namespace prints with the leading dot
impl Segment { pub fn new(s: &str) -> Result<Self, IdError>; pub fn as_str(&self) -> &str; }
impl ToolId {
    pub fn parse(s: &str) -> Result<Self, IdError>;
    pub fn from_dir(ns_root: &Path, tool_dir: &Path) -> Result<Self, IdError>;   // ids come from paths
    pub fn short(&self) -> String;                                                // <toolset>.<tool>
}
impl ToolRef {
    pub fn parse(s: &str) -> Result<Self, IdError>;
    pub fn resolve_in(&self, caller: &Namespace) -> ToolId;
}
pub struct IdError { pub input: String, pub reason: &'static str }

// core/digest.rs (new; replaces fcs_pack::checksum::sha256 returning String)
pub struct Digest([u8; 32]);
impl Digest {
    pub fn of(bytes: &[u8]) -> Self;
    pub fn of_json(v: &Value) -> Self;             // SHA-256 of canon::to_vec(v)
    pub fn hex(&self) -> String;
    pub fn parse_hex(s: &str) -> Result<Self, DigestError>;
}

// core/canon.rs (new): RFC 8785 canonical JSON
pub fn to_vec(v: &Value) -> Vec<u8>;

// core/merge_patch.rs (keep: fcs_pack/patch.rs moves here; RFC 7396, used by plan.compose)
pub fn apply(target: &mut Value, patch: &Value);

// core/call.rs (new)
pub struct CallId(Uuid);                           // client-generated, one per signed call
pub struct Epoch([u8; 16]);                        // random per rank start
pub struct Rank(u32);
pub struct JobId(u64);                             // the Slurm job id; u64 on the wire (Section 17)
pub struct Handle { pub rank: Rank, pub epoch: Epoch, pub id: Uuid }
// Here, not in M6, so ctx.world() hands tools a core type:
pub struct WorldSnapshot { pub size: u32, pub members: Vec<WorldMember>, pub digest: Digest }   // Section 11, world: fixed: the ranks of the run
pub struct WorldMember { pub rank: Rank, pub epoch: Epoch, pub node: String, pub endpoint: String }
// Rendered as fcs.world.size, fcs.world.rank and fcs.world.master_addr (rank 0's node), which
// replace today's VllmClusterTopology (framework/distributed.rs:21).

// core/units.rs (new)
pub struct Span(std::time::Duration);              // parses "30s", "10m", "6h"
pub struct ByteSize(u64);                          // parses "4KiB", "1MiB", "2TiB"
pub struct JsonPointer(Box<str>);                  // RFC 6901, checked on parse

// core/secret.rs (new; the field type behind #[fcs(secret)])
pub struct Secret<T: zeroize::Zeroize>(zeroize::Zeroizing<T>);   // Deserialize and JsonSchema (writeOnly);
// Debug prints a SHA-256 prefix. No Serialize: forwarding a secret (call_as) must go through expose().
pub struct VaultKey(Box<str>);                     // a vault entry's name; here so M3 needs nothing from M4
impl<T: zeroize::Zeroize> Secret<T> { pub fn expose(&self) -> &T; pub fn fingerprint(&self) -> String; }

// core/error.rs (change: replaces framework::native::ToolError { code: String, message })
#[non_exhaustive] #[repr(u16)]
pub enum ErrorCode {
    Internal = 1000, InvalidArgument = 1001, NotFound = 1002, Conflict = 1003,
    Timeout = 1004, Cancelled = 1005, InvalidOutput = 1006,
    Unauthenticated = 2000, Denied = 2001, ApprovalRequired = 2002, OutOfScope = 2003,
    ToolDisabled = 2004,
    BudgetExceeded = 3000, LimitExceeded = 3001, DiskFull = 3002,
    Network = 4000, ChecksumMismatch = 4001, ProcessFailed = 4002,
}
impl ErrorCode {
    pub fn retryable(self) -> bool;                // Timeout, Network: true; the rest false
    pub fn range(self) -> ErrorRange;              // General | Authorization | Resources | External
}
pub struct ToolError {
    pub code: ErrorCode,
    pub message: String,
    pub retryable: bool,
    pub detail: Option<Value>,
    source: Option<anyhow::Error>,                 // to trace and audit only; never serialized
}
impl ToolError {
    pub fn new(code: ErrorCode, message: impl Into<String>) -> Self;
    pub fn with_detail(self, detail: Value) -> Self;
    pub fn source(&self) -> Option<&anyhow::Error>;
    pub fn to_wire(&self) -> Value;                // code, message, retryable, detail
}
impl From<anyhow::Error> for ToolError { /* Internal, unless a CodedError is in the chain */ }
pub struct CodedError(pub ErrorCode);              // attached by ResultExt::code as anyhow context
pub type ToolResult<T> = Result<T, ToolError>;
pub trait ResultExt<T> { fn code(self, code: ErrorCode) -> ToolResult<T>; }
impl<T, E: Into<anyhow::Error>> ResultExt<T> for Result<T, E> { /* ... */ }

// core/limits.rs (new)
pub struct Limits {
    pub wall_clock: Option<Span>,
    pub memory: Option<ByteSize>,
    pub output: Option<ByteSize>,
    pub calls: Option<u32>,                        // call-tree budget, 256 by default
    pub processes: Option<u32>,
    pub http_bytes: Option<ByteSize>,              // http.bytes
}
impl Limits {
    pub fn tightest(&self, other: &Limits) -> Limits;   // field-wise min; never a conflict
    pub fn or_defaults(self, defaults: &Limits) -> Limits;
}

// core/requires.rs (new; replaces native::requirements::{Requirements, PathRole, ProgramRole,
// ResourceRole} and the Scope enum in framework/native/mod.rs)
pub enum Access { Read, Write }                    // Write includes Read
pub struct FileNeed { pub access: Access, pub optional: bool }
pub struct HttpNeed { pub access: Access, pub optional: bool, pub credential: Option<Box<str>> }
pub struct ExecNeed { pub programs: Vec<Box<str>>, pub optional: bool }
pub enum ScriptLevel { Shell, Python }
pub struct Requires {
    pub files: BTreeMap<SetName, FileNeed>,
    pub http: BTreeMap<SetName, HttpNeed>,
    pub exec: BTreeMap<SetName, ExecNeed>,
    pub host: bool,                                // host: read is the only form
    pub bashkit: Option<ScriptLevel>,
    pub secrets: BTreeMap<Box<str>, Box<str>>,     // alias -> vault key (see the note below)
}
pub enum Excess { File(SetName, Access), Http(SetName, Access), Program(SetName, Box<str>), Host, Bashkit(ScriptLevel), Secret(Box<str>) }
impl Requires {
    pub fn union(&self, other: &Requires) -> Requires;             // composites
    pub fn fits_within(&self, ceiling: &Requires) -> Result<(), Vec<Excess>>;
    pub fn is_pure(&self) -> bool;                                 // requires: {}
}
```

- **Change.** `ToolError` keeps its name. Its `code` becomes the numbered `ErrorCode`, and the `invalid` and `execution` constructors become `ToolError::new(ErrorCode::InvalidArgument, …)` and plain `?` on an `anyhow` error.
- **Change.** The role enums and the 28-variant `Scope` enum (`framework/native/mod.rs:143`) are removed. A native tool names sets instead, and the site decides what each set holds. This is the largest single migration in M1: every native tool's registration is rewritten, one toolset per commit.
- **New.** Every id is a parsed type, so a malformed id cannot reach the registry. Types that cross the wire (`Handle`, `CallId`, `Epoch`, `JobId`, `ToolError`'s wire form) derive Serialize, Deserialize and JsonSchema, and `fcs schema --wire` publishes their schemas for FAE.
- **Note.** `requires.secrets` is used by Sections 6 and 8 but missing from the closed key table of Section 7. That table gains a `secrets` row (alias to vault key), so the three sections agree.

### M2. schema

One Rust type per YAML kind, the template language, and the launch spec: everything that is pure data and is shared by the layers above. There is no I/O and no cross-file checking here; whether a set exists is M5's job. The JSON Schemas published for editors and lint are generated from these types by `fcs schema` (M8), so the schema and the parser cannot drift.

**Deserializing.** Plain structs derive `Deserialize`, `Serialize` and `JsonSchema` with `deny_unknown_fields`. serde does not allow `deny_unknown_fields` together with `flatten`, and an untagged enum cannot say which field was wrong, so the three types whose shape depends on which keys are present have hand-written `Deserialize` impls: `ToolFile` (body: `steps`, `program`, `template` or none), `Step` (dispatch on `kind`) and `OptionRule`. Each reads the map once, decides the variant from the keys present, refuses a forbidden combination such as `steps` with `program`, and names the first unknown key with its line, which is all one serde error can carry. `fcs pack lint` lists every unknown key, from a pre-pass over a YAML tree that keeps spans (the crate is picked in phase 1). `Requires` gets a hand-written `Deserialize` too, for its short forms (`host: read` becomes `true`). `SetName` deserializes from `@name` where a value names a set, and from a bare `name` where it is a map key, as in `uses_sets`. Their `JsonSchema` is written by hand as a `oneOf`.

```rust
// schema/common.rs
pub const API_VERSION: &str = "fcs.flexserv.tacc/v2";
pub struct Metadata {                               // FCS never acts on it
    pub version: semver::Version,
    pub description: String,
    #[serde(default)] pub labels: BTreeMap<String, String>,
}
pub struct Method(http::Method);                    // serde + JsonSchema as an uppercase string; Ord by name,
                                                    // so BTreeSet<Method> works (today BTreeSet<String>)
pub struct RelPath(Box<str>);                       // relative, no .., no leading /
pub struct SetDecl { pub kind: SetKind, pub description: String, pub value: SetValue }
pub enum SetKind { Paths, Urls, Programs }
pub enum SetValue { Patterns(Vec<String>), Programs(BTreeMap<Box<str>, ProgramEntry>) }
pub enum ProgramEntry { Path(String), Pinned { path: String, sha256: Option<Digest> }, Image { image: String } }

// schema/template.rs (change: framework/template.rs; parsing AND rendering are pure, so both live here)
pub struct Template(Box<str>);                      // one string that may contain ${{ }}
pub enum TemplateValue {                            // a YAML value whose string leaves are templates
    Str(ParsedTemplate), Literal(Value),
    Array(Vec<TemplateValue>), Object(BTreeMap<String, TemplateValue>),
}
pub enum Expr { Root(RootRef, Vec<PathSeg>), Call(Func, Vec<Expr>), Literal(Value) }
pub enum RootRef { Params, Steps(Segment), Secret(Box<str>), Host, Fcs, Toolctx }
pub enum PathSeg { Field(Box<str>), Index(usize) }
pub enum Func { Number, String, Bool, Default, Json, Decimal }   // decimal: a number as plain text, no exponent
pub enum Piece { Text(Box<str>), Expr(Expr) }
pub struct ParsedTemplate { pub pieces: Vec<Piece>, pub whole: bool }   // whole: keeps the value's type
pub fn parse(t: &str) -> Result<ParsedTemplate, TemplateError>;           // one pass; $${{ escapes
pub fn parse_value(v: &Value) -> Result<TemplateValue, TemplateError>;
/// For templates that arrive in a call's input (io.flexserv.base.proc.start): only fcs.port.* and fcs.world.*, which
/// FCS fills itself, may appear; host, params, steps, toolctx and secret are refused at step 4.
pub fn parse_value_restricted(v: &Value) -> Result<TemplateValue, TemplateError>;
pub struct RenderScope<'a> {
    pub params: Option<&'a Value>, pub steps: Option<&'a BTreeMap<Segment, Value>>,
    pub toolctx: Option<&'a Value>, pub host: Option<&'a Value>, pub fcs: Option<&'a Value>,
    pub secrets: Option<&'a (dyn Fn(&str) -> Option<String> + Send + Sync)>,   // Some only inside prim::http, for an Inject;
                                                    // Send + Sync, so a scope can be held across .await
}
pub fn render(t: &TemplateValue, s: &RenderScope<'_>) -> Result<Value, TemplateError>;
// policy uses render with only host and fcs set, so ${{host.gpus}} works in a max: rule

// schema/launch.rs (new: the launch spec of Section 20, shared by M3, M4 and M6)
pub struct LaunchSpecTemplate {                     // as written in a program tool or process step
    pub program: Template, #[serde(default)] pub args: Vec<Template>,
    #[serde(default)] pub options: BTreeMap<String, TemplateValue>,
    #[serde(default)] pub flags: BTreeSet<String>,   // a set; a repeated flag is a load error
    #[serde(default)] pub env: BTreeMap<String, Template>,
    pub stdin: Option<Template>, pub ready: Option<Probe>,
    pub output_parse: Option<OutputParse>,
}
pub struct LaunchSpec {                             // after rendering: the values of one run
    pub program: Box<str>, pub args: Vec<String>,
    pub options: BTreeMap<String, Value>, pub flags: BTreeSet<String>,
    pub env: BTreeMap<String, String>, pub stdin: Option<Vec<u8>>, pub ready: Option<Probe>,
}
pub enum Probe { Http { path: String, port: PortName, expect: u16 }, Tcp { port: PortName }, Log { pattern: String } }
pub struct PortName(Segment);                       // api, master: the ${{fcs.port.<name>}} slots
pub struct OutputParse { pub from: Stream, pub format: ParseFormat, pub into: Option<String> }   // Stdout | Stderr;
// Json | Text | Lines | Number; into: the output field that receives the parsed value (Section 9)
pub struct ArgSpec {                                // a program's argument spec, e.g. the generated vllm-args
    pub options: BTreeMap<String, ArgKind>,
}
pub enum ArgKind { Scalar, Json { schema: Value }, Repeated, Flag }   // decides how options render (Section 20)

// schema/pack.rs (change: replaces fcs_pack::model::{Manifest, Entry})
pub struct PackFile {                               // pack.yaml
    pub api_version: String, pub kind: PackKind,    // kind: Pack
    pub id: Namespace, pub version: semver::Version, pub publisher: String,
    pub files: BTreeMap<RelPath, Digest>,           // every file except pack.yaml and pack.sig
}

// schema/toolset.rs (change: replaces fcs_pack::model::{ToolSet, ToolSetSpec})
pub struct ToolsetFile { pub api_version: String, pub kind: ToolsetKind, pub metadata: Metadata, pub spec: ToolsetSpec, pub runtime: ToolsetRuntime }
pub struct ToolsetSpec {
    #[serde(default)] pub components: Vec<Segment>,
    #[serde(default)] pub uses_sets: BTreeMap<SetName, SetSource>,   // Site | Connection | Toolset(ToolsetId)
    #[serde(default)] pub sets: BTreeMap<SetName, SetDecl>,
    #[serde(default)] pub context: ContextDefinition,               // moved here from framework/tool_context.rs
}
pub struct ToolsetRuntime {
    pub visible: Option<bool>, pub enabled: Option<bool>,          // defaults: true
    pub requires: Requires,                         // the ceiling
    #[serde(default)] pub limits: Limits,           // defaults for its tools
    #[serde(default)] pub defaults: BTreeMap<String, Value>,       // input defaults for its tools (Section 6)
}

// schema/tool.rs (change: replaces fcs_pack::model::{ToolDocument, ToolSpec, Contract, Step})
pub struct ToolFile {                               // hand-written Deserialize
    pub api_version: String,
    pub kind: ToolKind,                             // kind: Tool
    pub metadata: Option<Metadata>,                 // absent in an overlay
    pub spec: Option<ToolSpec>,
    pub runtime: ToolRuntime,
    pub body: ToolBody,
}
pub struct ToolSpec {                               // JSON Schema 2020-12; $ref allowed
    pub input: Value, pub output: Value,
    #[serde(default)] pub errors: Vec<ErrorDecl>,   // Section 6: the error codes the tool documents
}
pub struct ErrorDecl { pub code: ErrorCode, pub description: String }
pub struct ToolRuntime {
    pub visible: Option<bool>, pub enabled: Option<bool>,
    #[serde(default)] pub fanout: Fanout,           // Single | Rank0
    #[serde(default)] pub world: World,             // Any | Fixed
    #[serde(default)] pub execution: Execution,     // Sync | LongRunning
    #[serde(default)] pub idempotency: Idempotency, // Idempotent | AtMostOnce
    pub requires: Option<Requires>,                 // None: computed for composites
    #[serde(default)] pub limits: Limits,
    pub policy: Option<ToolPolicy>,                 // may only narrow; parsed from phase 4
}
pub enum ToolBody {
    Composite { steps: Vec<Step>, result: Option<TemplateValue> },   // None: the last step's output
    Program(LaunchSpecTemplate),
    Template { template: RelPath, config: Value },  // instantiates templates/<name>
    None,                                           // native tool or overlay
}
pub struct Step {                                   // hand-written Deserialize, dispatch on kind
    pub id: Segment, pub kind: StepKind,
    pub save: Option<Save>,                         // kept
    pub progress: Option<TemplateValue>,
}
pub enum StepKind {
    Call { tool: ToolRef, input: TemplateValue, select: Option<Selection> },
    Rest { caller: RestCaller, request: StepRequest<RestRequest>, auth: Option<AuthSlot> },   // caller: http | tapis
    Mcp { action: McpAction, request: StepRequest<McpRequest>, auth: Option<AuthSlot> },   // request: { connection, tool, arguments }
    Process { launch: LaunchSpecTemplate },          // YAML: launch: { program, args, ... }
    Bashkit { script: RelPath, input: Option<TemplateValue>, uses: BTreeMap<Segment, ToolRef>,
              workspace: Option<Template>, export_env: Vec<String>, mounts: Vec<Mount> },
    Poll { step: Box<StepKind>, poll: Poll },
}
pub struct Poll {                                   // kept from fcs_pack::model::Poll, same fields
    pub until: Condition, pub interval: Span, pub max_attempts: u32,
    pub attempt_timeout: Option<Span>, pub timeout: Option<Span>,
    #[serde(default)] pub on_exhaustion: Exhaustion,   // Error | ReturnLast
}
pub struct Condition { pub pointer: JsonPointer, pub test: Test }   // kept: a typed predicate, not a template
pub enum Test { Equals(Value), In(Vec<Value>), Exists(bool) }
pub enum StepRequest<T> { Static(T), Built(ParsedTemplate) }   // Built: one ${{ }} that yields the whole
                                                    // request at run time (a script's output); then requires is written
pub struct RestRequest { pub connection: ConnectionName, pub target: RestTarget, /* query, body, response below */ }
pub enum RestTarget {                               // chosen by which keys are present
    Route { method: Method, path: Vec<Template> },  // caller: http
    Operation { operation: Box<str>, params: TemplateValue },   // caller: tapis; a named Tapis operation
}
pub struct RestRoute {
    pub connection: ConnectionName, pub method: Method,
    #[serde(default)] pub path: Vec<Template>,      // segments, each percent-encoded alone
    #[serde(default)] pub query: BTreeMap<String, Template>,
    pub body: Option<RestBody>,                     // { type: json | text, value }, as in Section 3
    #[serde(default)] pub response: ResponseFormat, // json (default) | text | file | sse | sensitive;
                                                    // sse runs as a long-running operation, sensitive is never logged
}
pub struct AuthSlot {                               // the only place secret.* may appear
    pub inject: Inject,                             // headers / query -> Template
    #[serde(default)] pub required_headers: Vec<String>,   // the call fails if the caller did not send them
    #[serde(default)] pub priority: AuthPriority,   // Header | Credential: which wins when both are present
    #[serde(default)] pub legacy_secret_bindings: BTreeMap<String, Template>,   // phase 1 only: a vault secret
                                                    // named by the caller (one Tapis tool); replaced by body below
    #[serde(default)] pub body: BTreeMap<JsonPointer, Template>,   // secret.<alias> placed in the request body
    #[serde(default)] pub header_passthrough: Vec<String>,   // Section 19
}

// schema/policy.rs (change: replaces authorization::Configuration and policy_derivation inputs)
pub struct PolicyFile {
    pub api_version: String, pub kind: PolicyKind,  // kind: Policy
    #[serde(default)] pub mode: Mode,               // Enforce | Audit
    #[serde(default)] pub sets: BTreeMap<SetName, Vec<String>>,      // narrowing only
    #[serde(default)] pub bindings: BTreeMap<String, Segment>,       // agent -> profile (Section 16)
    #[serde(default)] pub profiles: BTreeMap<Segment, ProfileRules>,
    #[serde(default)] pub tools: BTreeMap<String, ToolRule>,         // keyed by short or full tool id
    #[serde(default)] pub rules: Vec<CelRule>,      // deny or ask only
    #[serde(default)] pub budgets: BTreeMap<String, BudgetRule>,
    #[serde(default)] pub approvals: Option<ApprovalSettings>,      // broker timeout, deny on timeout
    #[serde(default)] pub bashkit: Option<BashkitPolicy>,
    #[serde(default)] pub ports: Option<PortRange>,                 // the range behind fcs.port.*
}
pub struct ProfileRules {
    #[serde(default)] pub files: BTreeMap<SetName, FileRule>,
    #[serde(default)] pub http: BTreeMap<SetName, HttpRule>,
    #[serde(default)] pub exec: BTreeMap<Box<str>, ExecRule>,      // keyed by program-set entry name
    #[serde(default)] pub host: Option<Effect>,
    #[serde(default)] pub limits: Limits,
}
pub enum Effect { Allow, Ask, AskOnce, Deny }
pub enum FileRule { Effect(Effect), Access(Access), Split { read: Effect, write: Effect } }
pub enum HttpRule { Effect(Effect), Access(Access), Detailed { allow: Vec<String>, ask: Vec<String>, credential: Option<Box<str>> } }
pub enum ExecRule { Allow, Deny, Rules(ExecRules) }
pub struct ExecRules {
    pub args: Option<ArgRule>,
    #[serde(default)] pub options: BTreeMap<String, OptionRule>,
    #[serde(default)] pub flags: FlagRules,         // { allow, ask, deny, default }; never a bare list
    #[serde(default)] pub env_allow: Vec<String>,
    pub option_style: Option<OptionStyle>,          // Equals | Space (Section 7)
    pub arg_spec: Option<RelPath>,                  // e.g. vllm-args.json, an ArgSpec
    pub sandbox: Option<SandboxSpec>,
}
pub enum OptionRule { Effect(Effect), Typed(TypedOptionRule) }    // hand-written Deserialize
pub struct TypedOptionRule {
    pub one_of: Option<Vec<Value>>,                 // written enum:
    pub min: Option<TemplateValue>, pub max: Option<TemplateValue>,
    pub pattern: Option<String>, pub path_set: Option<SetName>,
    pub schema: Option<Value>, pub paths: BTreeMap<JsonPointer, SetName>,
    pub where_cel: Option<String>,                  // written where:
}
pub struct ToolRule { pub effect: Effect, pub where_cel: Option<String> }
pub struct CelRule { pub id: Segment, pub when: String, pub effect: Effect, pub reason: String }
pub struct ToolPolicy { #[serde(default)] pub exec: BTreeMap<Box<str>, ExecRule>, pub effect: Option<Effect> }

// schema/sandbox.rs (change: replaces process_runner::profile)
pub struct SandboxSpec {
    pub backend: Vec<Backend>,                      // Apptainer | Bwrap, in preference order
    #[serde(default)] pub require: Vec<Layer>, #[serde(default)] pub harden: Vec<Harden>,
    #[serde(default)] pub network: Network,         // None | Host
    #[serde(default)] pub mounts: Vec<Mount>, #[serde(default)] pub tmpfs: Vec<String>,
    #[serde(default)] pub devices: Vec<Device>, pub workdir: Option<String>,
    pub bwrap: Option<BwrapExtras>, pub apptainer: Option<ApptainerExtras>,
}
pub struct Mount { pub from: SetName, pub to: Option<String>, #[serde(default)] pub mode: MountMode }
pub struct BashkitPolicy {                          // the bashkit: block (Section 20)
    pub profile: BashkitProfile, pub languages: Vec<Language>,
    #[serde(default)] pub mounts: Vec<Mount>, #[serde(default)] pub network: Network,
    #[serde(default)] pub builtins: BuiltinRules, #[serde(default)] pub limits: BashkitLimits,
}

// schema/site.rs (change: replaces config::connections::{NetworkConfig, ConnectionSpec} and site_system_config)
pub struct ConnectionsFile {
    pub api_version: String, pub kind: ConnectionsKind,
    #[serde(default)] pub http: HttpConfig,         // moved here from runtime::http::config
    pub connections: BTreeMap<ConnectionName, ConnectionSpec>,
    #[serde(default)] pub secrets: BTreeMap<String, SecretSource>,    // kept
    #[serde(default)] pub credentials: BTreeMap<String, CredentialSpec>,
    #[serde(default)] pub signing: BTreeMap<String, SigningSpec>,
    #[serde(default)] pub oauth: BTreeMap<String, OAuthSpec>,
}
pub struct ConnectionSpec {                         // kept field for field, except as noted
    pub protocol: Protocol,                         // Rest | Mcp | Oauth
    pub base_url: BaseUrl,                          // change: Fixed(String) | FromToken { from_token: Claim }
    pub allow: Vec<RuleSpec>, #[serde(default)] pub methods: BTreeSet<Method>,
    #[serde(default)] pub allow_private: Vec<IpNet>,
    pub credential: Option<String>, pub signing: Option<String>,
    #[serde(default)] pub redirects: RedirectMode,
    #[serde(default)] pub allowed_headers: BTreeSet<String>,
    #[serde(default)] pub remote_tools: BTreeSet<String>,
    #[serde(default)] pub legacy_initialize: bool,
    #[serde(default)] pub limits: ConnLimits,
    #[serde(default)] pub allow_insecure_loopback_credentials: bool,
    pub delegation: Option<DelegationGrant>,
    // removed: principals, tools (they become sets in profiles, Section 19)
}
pub struct SiteSets(pub BTreeMap<SetName, SetDecl>);   // site.resources
pub struct SiteConfig { pub system: SiteSystem, pub sets: SiteSets, pub connections: ConnectionsFile, pub packs: PacksFile, pub policy: PolicyFile }
pub struct SiteSystem { pub site_id: String, pub system_id: String, pub user_root: String, pub shared_root: String }   // ${user_root}, ${shared_root}
pub struct PacksFile { pub trusted_publishers: BTreeMap<String, PublisherKey>, pub packs: Vec<ApprovedPack> }
pub struct ApprovedPack { pub id: Namespace, pub version: semver::Version, pub sha256: Digest, pub publisher: String, pub ceiling: Requires }

// schema/bootstrap.rs (change: the per-rank bootstrap of Section 17)
pub struct Bootstrap {
    pub v: u32, pub job_id: JobId,
    pub job_end: Option<u64>,                       // Unix seconds; caps channel lifetimes
    pub fae_url: Url, pub fae_cert_sha256: Digest,  // where and to whom the rank registers (Section 17)
    pub fae_sign_pub: Base64Key, pub approval_pub: Base64Key,
    pub packs: Vec<PinnedPack>,
    pub job_policy: Option<String>,                 // YAML, parsed as PolicyFile
}
pub struct PinnedPack { pub id: Namespace, pub version: semver::Version, pub sha256: Digest, pub publisher_pub: Base64Key }
```

- **Change.** Every v1alpha3 type in `fcs_pack/model.rs` is replaced: `schema_version` becomes `apiVersion`; `Metadata.name` goes, since ids come from paths; `contract.parameters_schema` and `output_schema` become `spec.input` and `spec.output`; `secret_refs` becomes `requires.secrets`; `exposure` becomes `runtime.visible`; `distribution` becomes `fanout`, `distribute` and `world`. Today's flat `Step` (one struct with optional fields for every kind) becomes the `StepKind` enum, so a field that does not belong to the step's kind is an error.
- **Keep.** `Save`, `Selection`, `Poll`, `Condition`, `Test` and `Exhaustion` keep their fields; `Poll`'s seconds become `Span`. `ContextDefinition`, `HttpConfig` and the connection subtypes (`SecretSource`, `CredentialSpec`, `SigningSpec`, `OAuthSpec`, `DelegationGrant`) move into `schema` unchanged. They are serde types, and leaving them in `services` would make M2 import M4; `services/context` and `services/net` use them from here.
- **Removed.** `spec.extends` has no v1 type, so a v1alpha3 file fails to parse and the loader names the field (Section 24). `patch.rs` is not removed: it moves to `core::merge_patch` for `plan.compose`.
- **Serde features.** `http::Method` has no serde support, hence the `Method` newtype. `semver::Version` and `url::Url` in `JsonSchema` need schemars's `semver1` and `url2` features, listed with the dependencies.

### M3. prim

The security core: the resolved form of policy, the `Grant`, checked paths and launch specs, and the five primitives. Everything a grant or a primitive mentions is defined here or below, so M3 has no upward dependency. The services that do the OS work (M4) plug in through the backend traits at the end of this layer, and are injected when the server is wired.

**The policy IR.** Policy is written in M2 types and compiled in M5, but its compiled form is defined here, because grants, primitives, the sandbox launcher and the policy engine all read it. The IR is plain data plus compiled CEL programs; it has no knowledge of files or layers.

```rust
// prim/rules.rs (new: the compiled policy IR)
pub struct ResolvedSet { pub name: SetName, pub kind: SetKind, pub roots: Vec<Root> }   // after narrowing
pub enum Root { Path(PathBuf), Url(UrlScope), Program(ProgramTarget) }   // a path glob is expanded to the
// directories it matches at load (stage 9); one created later is not covered until the rank restarts
pub struct UrlScope { pub connection: ConnectionName, pub prefixes: Vec<Url>, pub methods: BTreeSet<Method>, pub credential: Option<Box<str>> }
pub struct ProgramTarget { pub entry: Box<str>, pub exe: ProgramExe, pub sha256: Option<Digest> }
pub enum ProgramExe { Path(PathBuf), Glob(globset::GlobMatcher), Image(String) }
pub struct ProgramRules {                                     // exec.<program> after every layer
    pub options: BTreeMap<String, CompiledOptionRule>,
    pub flags: CompiledFlags,                                 // allow / ask / deny / default
    pub env_allow: globset::GlobSet,
    pub option_style: OptionStyle,
    pub arg_spec: Option<ArgSpec>,
    pub sandbox: SandboxSpec,
}
pub enum CompiledOptionRule {
    Effect(Effect),
    Typed { one_of: Option<Vec<Value>>, min: Option<TemplateValue>, max: Option<TemplateValue>,
            pattern: Option<regex::Regex>, path_set: Option<SetName>, schema: Option<Arc<jsonschema::Validator>>,
            paths: BTreeMap<JsonPointer, SetName>, where_cel: Option<CelProgram> },
}
pub enum Decision { Allow, Ask { once: bool }, Deny { rule: Box<str> } }
pub struct CelProgram { source: Box<str>, program: Arc<cel::Program> }   // compiled once in M5
impl CelProgram {
    pub fn compile(src: &str) -> Result<Self, CelError>;
    pub fn eval_bool(&self, vars: &CelVars<'_>) -> Result<bool, CelError>;
}
pub struct Resolved {                                         // what one profile allows one tool; data only
    pub files: BTreeMap<SetName, (ResolvedSet, Access)>,
    pub http: BTreeMap<SetName, (ResolvedSet, Access, Option<Box<str>>)>,
    pub exec: BTreeMap<Box<str>, (ProgramTarget, ProgramRules)>,
    pub host: bool, pub bashkit: Option<ScriptGrantSpec>,
    pub secrets: BTreeSet<VaultKey>,                          // the vault keys this profile may inject
    pub limits: Limits,
}

// prim/grant.rs (new: the per-call Grant of Section 11)
pub struct Grant {                                            // fields private; no Clone
    call_id: CallId,
    deadline: std::time::Instant,                             // converted to tokio's Instant by the loop
    launch_approved: bool,                                    // admit decided Allow, or Ask with a matching approval
    files: Vec<(ResolvedSet, Access)>,
    http: Vec<(ResolvedSet, Access, Option<Box<str>>)>,
    exec: BTreeMap<Box<str>, (ProgramTarget, ProgramRules)>,
    host: bool,
    bashkit: Option<ScriptGrantSpec>,
    secrets: BTreeMap<Box<str>, VaultKey>,                    // alias -> key; read only by prim::http
    limits: Limits,
    finished: Arc<AtomicBool>,                                // set by the loop when the call ends
}
/// The only way to create a Grant. A process gets exactly one issuer, at startup.
pub struct GrantIssuer { _private: () }
impl GrantIssuer {
    pub fn claim() -> Option<GrantIssuer>;                    // Some once per process, then None
    #[cfg(any(test, feature = "testing"))] pub fn for_tests() -> GrantIssuer;   // refused in release builds
    pub fn issue(&self, call_id: CallId, deadline: Instant, needs: &Requires, resolved: &Resolved,
                 secrets: &BTreeMap<Box<str>, VaultKey>) -> Result<Grant, Vec<Excess>>;   // each key in resolved.secrets
}
#[cfg(all(feature = "testing", not(debug_assertions)))]
compile_error!("testing is for tests; a release build must not enable it");
impl GrantIssuer {
}
impl Grant {
    /// Child = callee's requires ∩ parent grant ∩ what policy resolves for the callee.
    pub fn narrow(&self, issuer: &GrantIssuer, call_id: CallId, callee: &Requires, resolved: &Resolved) -> Result<Grant, Vec<Excess>>;
    pub fn call_id(&self) -> CallId;
    pub fn deadline(&self) -> std::time::Instant;
    pub fn limits(&self) -> &Limits;
    pub fn covers(&self, need: &Requires) -> bool;            // ctx checks before handing out a handle
    pub fn check_live(&self) -> Result<(), PrimError>;        // finished or past deadline -> error
    pub fn finish(&self);                                     // called once by the loop
    pub fn summary(&self) -> GrantSummary;                    // for the audit entry
}
pub enum PrimError { PermissionDenied, OutOfScope(String), LimitExceeded(&'static str), NotFound, Io(std::io::Error), Backend(anyhow::Error) }
impl From<PrimError> for ToolError { /* PermissionDenied/OutOfScope -> 2001/2003, LimitExceeded -> 3001, ... */ }

// prim/paths.rs (new)
/// A path checked against a set before the call: absolute, normalized, no .., under one of its roots.
/// Lexical only; a symlink is refused by the FsBackend at the open, under the root's fd.
/// Produced by the enforcement point at validation (Section 18 step 4), before any grant exists.
/// It holds only the path: on every operation Fs finds the granted root that contains it and checks
/// that root's access, so a plain Deserialize needs no context and a forged path gains nothing.
pub struct CheckedPath { abs: PathBuf }
impl CheckedPath {
    pub fn join(&self, rel: &RelPath) -> CheckedPath;     // RelPath has no .., so the result stays under the root
    pub fn as_path(&self) -> &Path;
}
pub fn check_path(raw: &str, set: &ResolvedSet, need: Access) -> Result<CheckedPath, PrimError>;
/// Grant-bound: built inside Fs on every operation, from a CheckedPath and the current grant,
/// so a path checked for a parent is re-checked against a narrower child grant.
struct ScopedPath<'g> { grant: &'g Grant, root: usize, rel: PathBuf }

// prim/launch.rs (new: the pure part of Section 20's launch checks)
/// Built only here, after every entry of the spec matched its rules.
pub struct CheckedSpec { spec: LaunchSpec, target: ProgramTarget, rules: ProgramRules, mounts: Vec<(SetName, PathBuf, MountMode)>, ports: Vec<PortName> }
impl CheckedSpec { pub fn spec(&self) -> &LaunchSpec; pub fn target(&self) -> &ProgramTarget; pub fn sandbox(&self) -> &SandboxSpec; pub fn mounts(&self) -> &[(SetName, PathBuf, MountMode)]; pub fn ports(&self) -> &[PortName]; }
/// The whole rule set over one rendered spec: options, flags (deny > ask > allow), env_allow, JSON
/// pointers into JSON options, min/max, CEL where. The enforcement point calls it at step 4 on the spec
/// rendered with every fcs.port.* slot set to 0, so no rule may depend on a port number.
pub fn decide_launch(spec: &LaunchSpec, rules: &ProgramRules, host: &Value, fcs: &Value) -> Decision;
/// Re-runs decide_launch on the final spec: Deny refuses, Ask passes only if the grant's
/// launch_approved is set, Allow passes.
pub fn check_launch(spec: LaunchSpec, grant: &Grant, host: &Value, fcs: &Value) -> Result<CheckedSpec, PrimError>;
// min/max are rendered with schema::template::render. Program digest and canonical
// path need the filesystem, so the backend checks them before it runs (M4).
pub struct ProcessId(Uuid);

// prim/fs.rs (new; the FsBackend is services/fs::BeneathFs)
pub struct Fs<'g> { grant: &'g Grant, backend: &'g dyn FsBackend }
impl<'g> Fs<'g> {
    pub async fn read(&self, p: &CheckedPath, max: ByteSize) -> Result<Vec<u8>, PrimError>;
    pub async fn read_stream(&self, p: &CheckedPath, range: Range<u64>) -> Result<ByteStream, PrimError>;
    pub async fn write(&self, p: &CheckedPath, data: &[u8], mode: WriteMode) -> Result<u64, PrimError>;
    pub async fn write_stream(&self, p: &CheckedPath, body: ByteStream) -> Result<(u64, Digest), PrimError>;
    pub async fn list(&self, p: &CheckedPath, depth: u8, glob: Option<&str>) -> Result<Vec<Entry>, PrimError>;
    pub async fn stat(&self, p: &CheckedPath) -> Result<Meta, PrimError>;
    pub async fn mkdir_all(&self, p: &CheckedPath) -> Result<bool, PrimError>;
    pub async fn remove(&self, p: &CheckedPath) -> Result<(), PrimError>;
}

// prim/http.rs (new: HTTP and MCP; the only outbound path)
pub struct Http<'g> { grant: &'g Grant, http: &'g dyn HttpBackend, mcp: &'g dyn McpBackend, secrets: &'g dyn SecretBackend }
impl<'g> Http<'g> {
    /// inject: the auth slot with its secret.<alias> slots unfilled. Http fills them from the grant's
    /// VaultKeys, so a secret value never passes through exec, a template scope or a tool.
    pub async fn send(&self, conn: &ConnectionName, req: OutboundRequest, inject: Option<&Inject>) -> Result<InboundResponse, PrimError>;
    pub async fn mcp_call(&self, conn: &ConnectionName, tool: &str, args: Value) -> Result<McpResult, PrimError>;
    pub async fn mcp_list(&self, conn: &ConnectionName) -> Result<Vec<RemoteTool>, PrimError>;
}

// prim/exec.rs (new)
#[derive(Clone, Copy)] pub struct Exec<'g> { grant: &'g Grant, backend: &'g dyn ProcessBackend, owner: &'g ProcessOwner, env: &'g LaunchEnv }
/// Today's check_owner compares the principal (process_supervisor.rs:271). v2 keys on agent and epoch,
/// so a later io.flexserv.base.proc.status from the same agent passes, and a restarted rank's process ids are unknown.
pub struct ProcessOwner { pub agent: Box<str>, pub epoch: Epoch }
pub struct LaunchEnv { pub host: Value, pub fcs: Value }   // the host and fcs render scopes, once per call
impl<'g> Exec<'g> {
    pub fn program(self, name: &str) -> Result<ExecBuilder<'g>, PrimError>;   // OutOfScope if not granted
    /// In order: reserve the template's fcs.port.* slots (ProcessBackend::reserve_ports), render with
    /// the numbers filled, check_launch, start. world_ports: numbers another rank already chose (master),
    /// passed in the io.flexserv.base.proc.start input; each must lie in this rank's policy port range. Templates in
    /// that input were parsed with parse_value_restricted, so they name only fcs.port.* and fcs.world.*.
    pub async fn start(self, spec: &LaunchSpecTemplate, scope: &RenderScope<'_>,
                       world_ports: &BTreeMap<PortName, u16>) -> Result<StartedProcess, PrimError>;
    pub async fn status(self, id: ProcessId) -> Result<ProcessStatus, PrimError>;   // owner-checked
    pub async fn logs(self, id: ProcessId, tail: ByteSize) -> Result<String, PrimError>;
    pub async fn stop(self, id: ProcessId, grace: Span) -> Result<ExitInfo, PrimError>;
}
pub struct ExecBuilder<'g> { exec: Exec<'g>, spec: LaunchSpec }
impl<'g> ExecBuilder<'g> {
    pub fn arg(self, a: impl Into<String>) -> Self;
    pub fn option(self, k: &str, v: Value) -> Self;
    pub fn flag(self, f: &str) -> Self;
    pub fn env(self, k: &str, v: &str) -> Self;
    pub fn stdin(self, bytes: impl Into<Vec<u8>>) -> Self;
    pub async fn run(self) -> Result<Output, PrimError>;      // check_launch, run to exit, bounded output
}
pub struct StartedProcess { pub id: ProcessId, pub ports: BTreeMap<PortName, u16> }
impl Output { pub fn success(self) -> ToolResult<Output>; }   // non-zero exit -> ProcessFailed

// prim/host.rs (new)
pub type HostInfo = flexserv_core::system::StaticNodeInfo;       // reused, as Section 11 says
pub type HostMetrics = flexserv_core::system::DynamicNodeInfo;
pub struct Host<'g> { grant: &'g Grant, backend: &'g dyn HostBackend }
impl Host<'_> {
    pub fn info(&self) -> Result<&HostInfo, PrimError>;
    pub async fn metrics(&self) -> Result<HostMetrics, PrimError>;
}

// prim/bashkit.rs (new)
pub struct Bashkit<'g> { grant: &'g Arc<Grant>, script: &'g dyn ScriptBackend, http: &'g Arc<dyn HttpBackend>, fs: &'g Arc<dyn FsBackend> }
impl Bashkit<'_> {
    pub async fn run(&self, script: &str, input: Value, aliases: Option<Arc<dyn AliasScope>>) -> Result<ScriptOutput, PrimError>;
}
/// Owned ('static) adapters, because BashKit's builder keeps what it is given. Built from Arc clones;
/// each request re-checks the grant, so they are refused once the call finishes.
pub struct GrantedScriptFs { grant: Arc<Grant>, backend: Arc<dyn FsBackend>, mounts: Vec<(SetName, String, MountMode)> }
pub struct GrantedScriptHttp { grant: Arc<Grant>, backend: Arc<dyn HttpBackend> }
impl ScriptFs for GrantedScriptFs { /* ... */ }
impl ScriptHttp for GrantedScriptHttp { /* ... */ }

// prim/backend.rs (new: implemented in M4, injected at startup)
pub trait FsBackend: Send + Sync {                            // services/fs: BeneathFs, under a root fd
    /// rel is opened from the root's fd one component at a time, each O_NOFOLLOW: the guarantee of RESOLVE_BENEATH |
    /// RESOLVE_NO_SYMLINKS | RESOLVE_NO_MAGICLINKS, with one code path on every platform
    fn op<'a>(&'a self, root: &'a Path, rel: &'a Path, op: FsOp<'a>) -> BoxFuture<'a, anyhow::Result<FsReply>>;
}
pub enum FsOp<'a> {                                           // what Fs and BashKit's file system need
    Read { range: Option<Range<u64>> }, Write { data: &'a [u8], mode: WriteMode }, Append(&'a [u8]),
    List { depth: u8 }, Stat, Lstat, Mkdir, Remove, ReadLink, Chmod(u32),
    Rename { to: &'a Path }, Copy { to: &'a Path },          // to: under the same root
}                                                             // creating a symlink is never offered
pub trait SecretBackend: Send + Sync {                        // services/vault, by a grant's key only
    fn get(&self, key: &VaultKey) -> anyhow::Result<Secret<String>>;
}
pub trait HttpBackend: Send + Sync {
    fn send<'a>(&'a self, scope: &'a UrlScope, req: OutboundRequest, budget: &'a ByteBudget) -> BoxFuture<'a, anyhow::Result<InboundResponse>>;
}
pub trait McpBackend: Send + Sync {
    fn call<'a>(&'a self, scope: &'a UrlScope, tool: &'a str, args: Value) -> BoxFuture<'a, anyhow::Result<McpResult>>;
    fn list<'a>(&'a self, scope: &'a UrlScope) -> BoxFuture<'a, anyhow::Result<Vec<RemoteTool>>>;
}
pub trait ProcessBackend: Send + Sync {
    fn reserve_ports<'a>(&'a self, names: &'a [PortName]) -> BoxFuture<'a, anyhow::Result<PortLease>>;   // bind test; held
    fn run<'a>(&'a self, spec: CheckedSpec, limits: &'a Limits) -> BoxFuture<'a, anyhow::Result<Output>>;
    fn start<'a>(&'a self, spec: CheckedSpec, lease: PortLease, owner: &'a ProcessOwner, limits: &'a Limits) -> BoxFuture<'a, anyhow::Result<StartedProcess>>;
    fn status<'a>(&'a self, id: ProcessId, owner: &'a ProcessOwner) -> BoxFuture<'a, anyhow::Result<ProcessStatus>>;
    fn logs<'a>(&'a self, id: ProcessId, owner: &'a ProcessOwner, tail: ByteSize) -> BoxFuture<'a, anyhow::Result<String>>;
    fn stop<'a>(&'a self, id: ProcessId, owner: &'a ProcessOwner, grace: Span) -> BoxFuture<'a, anyhow::Result<ExitInfo>>;
}
pub trait HostBackend: Send + Sync {
    fn info(&self) -> &HostInfo;
    fn metrics(&self) -> BoxFuture<'_, anyhow::Result<HostMetrics>>;
}
pub trait ScriptBackend: Send + Sync {
    fn run<'a>(&'a self, g: &'a ScriptGrantSpec, fs: Arc<dyn ScriptFs>, http: Option<Arc<dyn ScriptHttp>>,
               deadline: Instant, script: &'a str, input: Value, aliases: Option<Arc<dyn AliasScope>>) -> BoxFuture<'a, anyhow::Result<ScriptOutput>>;
}
/// One call's tool aliases, built per call by M7 as an owned object holding Arc clones of the frame.
pub trait AliasScope: Send + Sync {
    fn call(&self, alias: &str, input: Value) -> BoxFuture<'_, ToolResult<Value>>;
    /// fcs_parallel and fcs_map (Section 24): run by exec's scheduler, inside this call
    fn parallel(&self, limit: usize, jobs: Vec<(Box<str>, Box<str>, Value)>) -> BoxFuture<'_, ToolResult<Value>>;
    fn trace(&self, message: &str);                           // fcs_trace
}
pub trait ScriptFs: Send + Sync {                             // BashKit's file system, bound to this call's grant
    fn op(&self, path: &str, op: FsOp<'_>) -> BoxFuture<'_, anyhow::Result<FsReply>>;
}
pub trait ScriptHttp: Send + Sync {                           // the script's HTTP, bound to this call's grant
    fn send(&self, req: OutboundRequest) -> BoxFuture<'_, anyhow::Result<InboundResponse>>;
}
```

- **Who can make a Grant.** Native tools are in the same crate, so `pub(crate)` would not stop a tool from making one. Instead there is one `GrantIssuer` per process: `claim()` returns it once, and the server's wiring code moves it into the enforcement point before any tool can run. The enforcement point keeps it in a private field with no getter, so every grant, root or child, comes out of `admit` and passes steps 2 to 10 of Section 18. A tool that calls `claim()` gets `None`. Holding a `Resolved` or a `Requires` gives a tool nothing, because both are plain data and only `issue` and `narrow`, which need the issuer, turn them into a grant. The test issuer sits behind the `testing` feature, which also compiles the demo natives the test suites call (\`io.flexserv.base.data.echo\`, \`io.flexserv.example.composite.arithmetic.native.multiply\`), and a `compile_error!` refuses that feature when `debug_assertions` is off, so `--all-features` cannot ship it. `cargo xtask layers` rejects `GrantIssuer::claim` outside `surface::server` and `GrantIssuer::for_tests` outside tests. Section 26 records whether native tools should move to their own crate, which would make these rules compile errors.
- **Paths.** `CheckedPath` replaces the `ScopedPath` field type of Section 13, because validation (Section 18 step 4) runs before the grant exists (step 9). The check is lexical: the path must be absolute, normalized and under a root of the set, and no symlink is resolved by name. The `FsBackend` (`BeneathFs`) opens the set root as a directory fd and opens every path relative to it one component at a time, each with `O_NOFOLLOW`, so any symlink fails at the open itself, not at an earlier check that could go stale. This gives the guarantee of `openat2` with `RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS | RESOLVE_NO_MAGICLINKS` on every platform. On every operation `Fs` finds the granted root that contains the path and checks that root's access, so a path checked for a parent is still refused by a narrower child. `join` builds paths under a checked directory, and a set's path globs are expanded to concrete roots at load.
- **Rollout.** Grant checks go in one primitive at a time, as Section 11 says: `fs` and `exec` first, behind today's per-tool checks, which are deleted only when the primitive's tests cover each case they covered.
- **Built.** `services/fs` (M4) holds `BeneathFs`, the `FsBackend`: stateless, it reopens the root for each operation rather than caching root fds, and needs no `openat2` support from the kernel. M3 does no OS I/O, and each primitive is tested against a fake backend. Today's `secure_fs.rs` stays only for the legacy deployment natives and is deleted with them.
- **Tests.** Each primitive gets a table of granted and refused cases, including `..`, symlinks out of a root, a redirect to an ungranted host, an MCP tool not in `remote_tools`, a program outside its set, a child grant narrower than its parent, and a finished grant.

### M4. services

Long-lived components that own OS resources: processes, connection pools, secrets, host collectors and toolset state. Each implements one M3 backend trait, so nothing here is reachable from a tool except through a primitive. Most of the code exists and is kept; the work is the trait boundary and removing today's direct access.

```rust
// services/sandbox (change: from framework/process_runner/)
pub struct SandboxLauncher { probes: SandboxProbes, supervisor: Arc<ProcessSupervisor>, ports: PortRange }
impl SandboxLauncher {
    pub fn probe(site: &SiteSets) -> SandboxProbes;                  // once at startup; feeds HostInfo
    /// The I/O half of the launch checks. Open the program once (following symlinks), match the opened
    /// file's real path against the ProgramTarget, and hash that fd for the sha256 pin. Open each mount
    /// source as an O_PATH fd under its set root. render passes fds, never paths: bwrap binds them with
    /// --ro-bind-fd and --bind-fd, and runs the program from its bound fd, so the file that runs is the
    /// file that was hashed. An Apptainer image's hashed fd is passed as /proc/self/fd/<n>; phase 5
    /// confirms the site's apptainer accepts that, and the backend is refused if it does not.
    fn resolve(&self, spec: &CheckedSpec) -> Result<ResolvedLaunch, PrimError>;
    fn render(&self, l: &ResolvedLaunch) -> anyhow::Result<SandboxCommand>;   // bwrap or apptainer argv; ports are in the spec
}
pub use crate::services::supervisor::SandboxCommand;   // defined there: the launcher uses the supervisor, not the reverse
impl ProcessBackend for SandboxLauncher { /* run, start, status, logs, stop: resolve, render, then the supervisor */ }

// services/supervisor (keep: runtime/process_supervisor/)
// ProcessSupervisor keeps status, read_output, request_stop, terminate, shutdown, check_owner
// and its process groups, log capture and redaction. Two additions:
pub struct SandboxCommand { pub argv: Vec<OsString>, pub env: Vec<(OsString, OsString)>, pub cwd: PathBuf, pub fds: Vec<OwnedFd> }
impl ProcessSupervisor {
    pub async fn start(&self, cmd: SandboxCommand, lease: PortLease, owner: ProcessOwner, limits: &Limits) -> anyhow::Result<ProcessId>;   // replaces start_env_owned / start_owned
    pub fn assign_ports(&self, names: &[PortName], range: &PortRange) -> anyhow::Result<PortLease>;   // bind test; sockets held, closed just before exec
}

// services/net (keep: runtime/http/, runtime/callers/)
// HttpGateway keeps its pool, admission, redirect re-check per hop, body limits and RFC 9421 signing.
impl HttpGateway {
    pub fn new(conns: &ConnectionsFile, vault: Arc<SecretVault>) -> anyhow::Result<Self>;    // kept, takes the M2 type
    fn resolve_base(&self, conn: &ConnectionSpec, token: Option<&SecretValue>) -> anyhow::Result<Url>;   // new: from_token: iss
}
impl HttpBackend for HttpGateway { /* send through the named connection, within the UrlScope */ }
pub struct McpCaller { /* keep: runtime/callers/mcp_http.rs */ }
impl McpBackend for McpCaller { /* call and list, only remote_tools of the connection */ }

// services/host (change: collectors move here from tools/commons/observation/)
pub struct HostCollector { info: HostInfo }
impl HostCollector { pub fn collect(probes: &SandboxProbes) -> anyhow::Result<Self>; }   // once at startup
impl HostBackend for HostCollector { /* info cached; metrics read fresh */ }

// services/fs (built: services/fs.rs)
pub struct BeneathFs;                                            // stateless: the root is reopened per operation
impl FsBackend for BeneathFs { /* open_dir(root), then openat(dir, component, O_NOFOLLOW) per component */ }

// services/vault (keep: runtime/vault/, including the http.rs routes' storage)
// SecretVault keeps load, put, get, metadata, revoke and snapshot. One addition: a read by a
// VaultKey taken from a grant, never by a caller's string.
impl SecretVault { pub fn get_granted(&self, key: &VaultKey) -> anyhow::Result<SecretValue>; }
impl SecretBackend for SecretVault { /* get_granted, wrapped in Secret */ }

// services/context (keep: framework/tool_context.rs)
// ToolContext, ContextStore, ContextLimits: unchanged; ContextDefinition now comes from schema.

// services/terminal, services/logs, services/archive (keep: runtime/terminal/, runtime/log_streams*,
// runtime/archive.rs over vendor/flexserv-runtime-archive). Their routes move to surface (M8).

// services/bashkit_host (change: from framework/bashkit_runtime.rs)
pub struct BashkitHost;                                          // stateless; one interpreter per run
impl BashkitHost {
    pub fn warm_up(&self);                                       // a no-op unless the cpython feature is on
    fn build(&self, g: &ScriptGrantSpec, fs: Arc<dyn ScriptFs>, http: Option<Arc<dyn ScriptHttp>>,
             deadline: Instant, aliases: Option<Arc<dyn AliasScope>>) -> anyhow::Result<bashkit::Bash>;
}
impl ScriptBackend for BashkitHost {
    // build: Bash::builder().fs(adapter over ScriptFs, reusing the bashkit::FsBackend impl already in
    // runtime/terminal/filesystem.rs:24).network(allowlist from the grant's http sets)
    // .http_transport(adapter over ScriptHttp); http_transport takes effect only with network(..).
    // One Box<dyn Builtin> per alias, plus fcs_parallel, fcs_map and fcs_trace over the AliasScope;
    // then analyze(), run; exit 124 -> Timeout
}
```

- **Change.** `bashkit_runtime::execute` takes the whole `ToolDispatcher` today. `BashkitHost` holds nothing. BashKit's builder keeps owned objects (`fs(Arc<dyn FileSystem>)`, `http_transport(Arc<dyn HttpTransport>)`, `builtin(.., Box<dyn Builtin>)`), so each run gets three owned adapters: a `ScriptFs` and a `ScriptHttp` that `prim::Bashkit` builds from `Arc` clones of the grant and the backends, and an `AliasScope` that M7 builds. BashKit's real-filesystem mounts are not used, because they resolve paths by name before opening them (`fs/realfs.rs`); the `ScriptFs` adapter goes through the same `FsBackend` as `Fs`. BashKit also runs its own DNS check that refuses private addresses before the transport sees a request, so a script cannot reach a connection that sets `allow_private`; phase 7 decides whether that check can be turned off per connection. A script's HTTP therefore passes the same grant check as any other request, and there is no `Arc` cycle between the host and the dispatcher. Limits come from the `bashkit:` policy block, not the constants in today's function (2,000 commands, 90 s).
- **Change.** BashKit 0.21 refuses to run Python unless `bashkit::MeteredAllocator` is the global allocator. The `fcs` binary declares it, and so must every test binary that runs Python, through a shared `tests/support/alloc.rs`. `http_transport` needs the `http_client` feature.
- **Change.** `process_runner::model`'s `ProcessDefinition`, `Healthcheck` and `Probe` become M2's `LaunchSpec` and `Probe`. `ExecutionProfile` and `HealthGrants` are removed; their job moves to `ProgramRules` and the grant.
- **Change.** The host collectors in `tools/commons/observation/` move here, so the `host` primitive does not depend on `tools`. The `--internal-host-probe` and `--internal-telemetry` re-executions they rely on stay, as hidden subcommands (M8).
- **Keep.** The supervisor's process groups, log capture and redaction, and the HTTP pool, admission and signing code are kept unchanged. They already carry most of the tests in `runtime/*/tests.rs`.

### M5. startup

The code that runs the ten stages of Section 15 and produces the frozen state every call reads. Each stage takes the previous stage's output and returns the next, or a `LoadReport` with every failure found in that stage, so the stage order is a property of the types and `fcs pack lint` can stop after any stage. The order puts the dependency graph (stage 6) before the `requires` check (stage 7), because a composite's `requires` is the union of its callees' and must be computed in topological order, after cycles are refused.

**Native tools at startup.** M5 needs each native tool's definition but must not see how it runs (`ToolCtx` and the loop are M7). The `#[fcs_tool]` macro therefore emits two entries: a `NativeSeed` into M5's `SEEDS` slice (the definition) and a runner into M7's `RUNNERS` table, keyed by the same `ToolId`. The registry is built from seeds alone; M7 checks at startup that every seed has a runner and every runner a seed.

**Which trust source decides.** Check each initial pin against the site's frozen exact or publisher approvals. Match the signed pack digest, publisher, ID and version. Admit additional IDs under the same policy. The built-in tools are part of the signed binary.

```rust
// startup/report.rs (new)
pub struct LoadReport { pub stage: Stage, pub failures: Vec<Failure>, pub warnings: Vec<Failure> }
pub struct Failure { pub file: Option<RelPath>, pub line: Option<u32>, pub tool: Option<ToolId>, pub message: String }
pub enum Stage { Trust, Parse, Ids, Schemas, References, Graph, Requires, Templating, Policy, Manifest }

// startup/natives.rs (change: from framework/native/{registration,resolved}.rs)
pub struct NativeSeed {
    pub namespace: &'static str, pub name: &'static str,   // namespace: <ToolSet as NativeToolset>::NAMESPACE, a const;
    pub version: &'static str,                              // the id is joined at stage 3, so no const concatenation
    pub input_schema: fn() -> Value, pub output_schema: fn() -> Value,   // from schemars
    pub runtime: &'static str,                              // runtime(...) as JSON, requires inside;
                                                            // parsed by collect(), so a bad value is a load error
    pub dependencies: &'static [(&'static str, u64)],
    pub description: &'static str, pub skill: Option<&'static str>,
}
pub struct ToolsetSeed { pub namespace: &'static str, pub version: &'static str, pub description: &'static str,
                         pub runtime: &'static str }       // ToolsetRuntime as JSON
pub fn collect() -> Result<(Vec<NativeDef>, Vec<ToolsetDef>), Vec<String>>;   // the resolved forms load() takes
#[linkme::distributed_slice] pub static SEEDS: [NativeSeed];
#[linkme::distributed_slice] pub static TOOLSET_SEEDS: [ToolsetSeed];

// startup/trust.rs (change: from fcs_pack/checksum.rs)
pub enum TrustMode {
    Pinned { pins: Vec<PinnedPack>, site: PacksFile },         // job mode
    Unsigned,                                                  // --allow-unsigned, standalone mode only
}
pub struct VerifiedPack { pub pin: Option<PinnedPack>, pub ceiling: Requires, pub digest: Digest, pub files: BTreeMap<RelPath, Vec<u8>> }
pub struct PackBytes { pub files: BTreeMap<RelPath, Vec<u8>> }   // pack.yaml, pack.sig and every listed file
pub fn verify(pack: PackBytes, mode: &TrustMode) -> Result<VerifiedPack, LoadReport>;          // stage 1, pure over bytes

// startup/stages.rs (change: from fcs_pack/loader.rs, templates.rs, skills.rs)
pub fn parse(packs: Vec<VerifiedPack>) -> Result<Parsed, LoadReport>;                          // 2
pub fn assign_ids(p: Parsed, seeds: &[NativeSeed], toolsets: &[ToolsetSeed]) -> Result<Identified, LoadReport>;   // 3
pub fn compile_schemas(i: Identified) -> Result<Schematized, LoadReport>;                      // 4, expands templates
pub fn resolve_refs(s: Schematized, site: &SiteConfig) -> Result<Referenced, LoadReport>;      // 5
pub fn build_graph(r: Referenced) -> Result<Graph, LoadReport>;                                // 6, cycles, depth, majors
pub fn check_requires(g: Graph) -> Result<Required, LoadReport>;                               // 7, topological union, ceilings
pub fn check_templates(r: Required) -> Result<Templated, LoadReport>;                          // 8, schema::template::parse
// Parsed, Identified, ...: each is the previous struct plus what its stage adds; fields elided

// startup/body.rs (new: compiled bodies, data only; M7 executes them)
pub enum CompiledBody { Native, Composite(CompiledComposite), Program(CompiledProgram) }
pub struct CompiledComposite { pub steps: Vec<CompiledStep>, pub result: TemplateValue }
pub struct CompiledStep { pub id: Segment, pub kind: CompiledStepKind, pub save: Option<Save>, pub progress: Option<TemplateValue> }
pub enum CompiledStepKind {
    Call { callee: ToolId, input: TemplateValue, select: Option<CompiledSelection> },
    Rest { connection: ConnectionName, method: Method, path: Vec<ParsedTemplate>, query: Vec<(String, ParsedTemplate)>, body: Option<TemplateValue>, auth: Option<AuthSlot> },
    Mcp { connection: ConnectionName, action: McpAction, tool: Option<String>, arguments: Option<TemplateValue>, auth: Option<AuthSlot> },
    Process(CompiledProgram),
    Bashkit { script: Arc<str>, input: Option<TemplateValue>, aliases: BTreeMap<Segment, ToolId>, export_env: Vec<String>, mounts: Vec<Mount> },
    Poll { step: Box<CompiledStepKind>, poll: Poll },
}
pub struct CompiledProgram { pub launch: LaunchSpecTemplate, pub parse: Option<OutputParse> }

// startup/registry.rs (change: from framework/tool_registry.rs and framework/catalog.rs)
pub struct Registry {
    tools: BTreeMap<ToolId, Arc<ToolEntry>>,                   // Arc: a call frame shares the entry, enabled flag included
    by_major: BTreeMap<(ToolId, u64), ToolId>,                 // id@major -> exact version
    toolsets: BTreeMap<ToolsetId, ToolsetEntry>,
    skills: Vec<Skill>,
    reverse: BTreeMap<ToolId, Vec<ToolId>>,                    // for blocked_by
}
pub struct ToolEntry {
    pub id: ToolId, pub version: semver::Version,
    pub runtime: ResolvedRuntime,                              // fanout, distribute, world, execution, idempotency, limits
    pub requires: Requires,                                    // written, or computed for composites
    pub input: Arc<jsonschema::Validator>, pub output: Arc<jsonschema::Validator>,
    pub input_schema: Value, pub output_schema: Value,
    pub path_fields: Vec<(JsonPointer, SetName, Access)>,      // the x-fcs-path fields
    pub body: CompiledBody,
    pub enabled: AtomicBool,
    pub visible: bool,
    pub unavailable: Vec<Unavailable>,                         // filled by stage 9
    pub effective_digest: Digest,
    pub source: Provenance,                                    // pack, path, or native module
}
pub struct Unavailable { pub requires: String, pub denied_by: String }
impl Registry {
    pub fn build(t: Templated) -> Registry;
    pub fn resolve(&self, r: &ToolRef, caller: &Namespace) -> Option<&Arc<ToolEntry>>;
    pub fn get(&self, id: &ToolId) -> Option<&Arc<ToolEntry>>;
    pub fn set_enabled(&self, id: &ToolId, on: bool) -> Vec<ToolId>;   // composites newly blocked or cleared
    pub fn blocked_by(&self, id: &ToolId) -> Vec<ToolId>;
    pub fn list(&self, visible_only: bool) -> impl Iterator<Item = &ToolEntry>;
    pub fn skills(&self) -> &[Skill];
}

// startup/policy.rs (change: from framework/policy_derivation.rs and authorization::Configuration)
pub struct PolicyLayers<'a> {
    pub baseline: &'a PolicyFile, pub site: &'a PolicyFile,
    pub ceilings: &'a BTreeMap<Namespace, Requires>,           // from VerifiedPack.ceiling
    pub fragments: &'a [(FragmentScope, PolicyFile)],           // toolset and tool policy.yaml, overlays
    pub job: Option<&'a PolicyFile>,
}
pub struct CompiledPolicy {
    pub sets: BTreeMap<SetName, ResolvedSet>,                  // M3 IR, after every narrowing
    pub bindings: BTreeMap<String, Segment>,
    pub profiles: BTreeMap<Segment, CompiledProfile>,
    pub tools: BTreeMap<ToolId, CompiledToolRule>,
    pub rules: Vec<(Segment, CelProgram, Effect, String)>,
    pub budgets: BudgetTable, pub approvals: ApprovalSettings, pub ports: PortRange,
    pub mode: Mode, pub hash: Digest,
}
pub struct CompiledProfile { pub resolved: BTreeMap<ToolId, Resolved>, pub default: Resolved }   // M3 Resolved per tool
pub fn compile(layers: PolicyLayers<'_>, reg: &Registry) -> Result<CompiledPolicy, LoadReport>;   // stage 9, widening refused
/// Phases 2-3: the site's sets (globs expanded) and the built-in baseline profiles, no layers or CEL.
pub fn resolve_baseline(site: &SiteConfig, reg: &Registry) -> Result<CompiledPolicy, LoadReport>;
pub fn conflicts(reg: &mut Registry, p: &CompiledPolicy) -> Vec<(ToolId, Unavailable)>;          // stage 9, marks tools

// startup/manifest.rs (new; v1alpha3 has only the pack manifest, which became M2's PackFile)
pub struct Manifest {
    pub tools: BTreeMap<ToolId, ManifestTool>,                 // canonical JSON + digest, schemas, resolved calls
    pub packs: Vec<(Namespace, semver::Version, Digest)>,
    pub binary: Digest, pub policy: Option<Digest>,
    pub hash: Digest,                                          // stage 10; reported at registration
}
pub fn build_manifest(reg: &Registry, policy: Option<&CompiledPolicy>, binary: Digest) -> Manifest;   // None in phase 1

// startup/mod.rs: the pipeline
pub struct Frozen { pub registry: Arc<Registry>, pub policy: Arc<CompiledPolicy>, pub manifest: Manifest }
pub fn load_all(trust: &TrustMode, packs: Vec<PackBytes>, site: &SiteConfig, opts: &LoadOptions) -> Result<Frozen, LoadReport>;
pub fn read_packs(paths: &[PathBuf]) -> anyhow::Result<Vec<PackBytes>>;   // the only file reads in M5
pub fn lint(dir_or_archive: &Path, site: Option<&SiteConfig>, upto: Stage) -> LoadReport;
```

- **Change.** `TrustMode` today has `DemoUnsigned`, `PinnedChecksumFile` and `ComputedChecksum`. v2 keeps the pinned inventory, adds the publisher signature and the site match, and drops `ComputedChecksum`, which verified an archive with no independent pin.
- **Change.** `LoadedTool`'s fields map onto `ToolEntry`. `inheritance`, `hook_contracts` and `native_contract` go with templates-as-inheritance; `scripts` and `json_assets` become part of `CompiledBody`. `catalog.rs`'s listing becomes `Registry::list`.
- **Change.** `policy_derivation::compile` derives a `Plan` of native role requests per tool. That job is replaced by stage 7's computed `requires` and stage 9's policy compilation.
- **Change.** `fcs_pack/skills.rs` serves versioned `skill://<ns>/<ver>/` URIs today (`skills.rs:172`). It is kept as the skill server, with its URIs changed to the routing rule of Section 10.
- **Keep.** The template expansion in `fcs_pack/templates.rs` is kept, on M2's types.

### M6. security

Everything that decides whether a call may run: who the rank is, who sent the call, which ranks the call is for, what policy says, and what gets recorded. It follows the pipeline of Section 18 step for step, so each step is one function that can be tested alone. The policy engine and its inputs are pure, so each is tested without a server.

```rust
// security/enroll.rs (change: from bootstrap/slurm_rank.rs and framework/distributed.rs::admit)
pub struct RankIdentity { pub job: JobId, pub rank: Rank, pub node: String, pub instance: String, pub epoch: Epoch }
impl RankIdentity { pub fn standalone() -> Self; }   // job 0, rank 0, a random epoch: standalone mode has no bootstrap
pub struct RankFiles { pub bootstrap: PathBuf, pub cert: PathBuf, pub key: PathBuf }
/// Waits, up to the timeout, for the bootstrap and this rank's cert and key (rank from SLURM_PROCID).
/// Refuses a key that is not 0600, not owned by the job's user, or not the cert's; deletes it once loaded.
pub async fn load_identity(files: &RankFiles, timeout: Span) -> anyhow::Result<(Bootstrap, flexserv_job_security::FcsIdentity, RankIdentity)>;
pub struct Registration { pub identity: RankIdentity, pub hostname: String, pub address: SocketAddr, pub manifest: Digest, pub time: OffsetDateTime }
/// Pushes the registration to boot.fae_url over mTLS with this rank's cert, pinning FAE's cert to
/// boot.fae_cert_sha256. Retries with backoff until the timeout; then fails, and fcs serve exits non-zero.
pub async fn register(boot: &Bootstrap, tls: &flexserv_job_security::FcsIdentity, reg: &Registration, timeout: Span) -> anyhow::Result<()>;

// security/verify.rs (change: replaces runtime/ingress.rs header capture and authenticate_job)
pub struct AuthHeader { pub v: u8, pub job: JobId, pub rank: Rank, pub epoch: Epoch, pub agent: Box<str>, pub seq: u64, pub exp: u64, pub sig: [u8; 64] }
impl AuthHeader {
    pub fn parse(s: &str) -> Result<Self, ToolError>;
    pub fn signed_bytes(&self, route_sha256: &Digest, body_sha256: &Digest) -> [u8; 140];   // the fixed-width layout of Section 17
}
pub struct CallVerifier { key: ed25519_dalek::VerifyingKey, me: RankIdentity, seen: Mutex<SeqWindow>, bindings: Arc<BTreeMap<String, Segment>> }
pub struct SeqWindow { highest: u64, below: u64 }  // one bit per seq up to 64 below the highest: each is accepted once
pub struct VerifiedRequest {                         // any route; JSON-RPC is parsed later, in surface::mcp
    pub agent: Box<str>, pub profile: Segment, pub seq: u64,
    pub method: http::Method, pub path: Box<str>,
    pub body: Bytes,                                 // the exact signed bytes; empty for a GET or an upgrade
}
impl CallVerifier {
    /// In order: peer pinned (SPIFFE gateway URI), header parses, signature over the route and body
    /// hashes, job/rank/epoch are this process's, seq unseen and within the window, exp in range, and
    /// the agent has a binding. seq is marked seen only on success, under the window's lock, so each
    /// seq passes once even when requests arrive out of order. Every request signs
    /// SHA-256(method SP path?query) and SHA-256(body).
    pub fn verify(&self, peer: &AuthenticatedPeer, parts: &http::request::Parts, header: &str, body: Bytes) -> Result<VerifiedRequest, ToolError>;
}
/// What VerifyLayer holds: CallVerifier in job mode, StandaloneIdentities in standalone mode.
pub trait Verify: Send + Sync {
    fn verify(&self, peer: Option<&AuthenticatedPeer>, parts: &http::request::Parts, body: Bytes) -> Result<VerifiedRequest, ToolError>;
}

// security/identity.rs (keep: the standalone identities of Section 17, FCS_IDENTITIES_FILE)
pub struct StandaloneIdentities { /* bearer token -> agent, from a 0600 file; no demo-user fallback */ }
impl StandaloneIdentities {
    pub fn load(path: &Path) -> anyhow::Result<Self>;
    pub fn local(agent: &str) -> VerifiedRequest;    // fcs call: this process, no network listener
}
impl Verify for StandaloneIdentities { /* Authorization: Bearer -> agent; no seq, no world */ }

// security/engine.rs (change: from framework/authorization/, GrantStore::authorize)
pub struct PolicyRequest<'a> {
    pub agent: &'a str, pub profile: &'a Segment, pub tool: &'a ToolEntry,
    pub input: &'a Value, pub host: &'a Value,
    pub launch: Option<&'a LaunchSpec>,              // rendered by admit with every fcs.port.* slot set to 0
}
// Decision is prim::rules::Decision (M3), so launch rules can return it
pub trait PolicyEngine: Send + Sync {
    fn bind(&self, agent: &str) -> Option<&Segment>;                          // step 2
    fn check_paths(&self, req: &PolicyRequest<'_>) -> Result<Vec<CheckedPath>, ToolError>;   // step 4, x-fcs-path
    fn check_launch(&self, req: &PolicyRequest<'_>) -> Decision;   // step 4: prim::decide_launch on req.launch;
                                                     // the result is folded into step 6's decision
    fn decide(&self, req: &PolicyRequest<'_>) -> Decision;                    // step 6: tool rule, where, CEL rules
    fn resolve(&self, profile: &Segment, tool: &ToolId) -> &Resolved;         // step 9 input (M3 IR)
}
impl PolicyEngine for CompiledPolicy { /* CEL programs were compiled in M5; evaluated here */ }

// security/budgets.rs (new)
pub struct Budgets { counters: Mutex<BTreeMap<BudgetKey, BudgetState>> }
impl Budgets { pub fn reserve(&self, call: CallId, need: &BudgetNeed) -> Result<Reservation, ToolError>; }   // step 7
pub struct Reservation { /* releases the unused part on Drop */ }

// security/approvals.rs (new)
pub struct ApprovalChallenge { pub call_id: CallId, pub tool: ToolId, pub args_sha256: Digest, pub exp: u64 }
pub struct ApprovalToken { pub challenge: ApprovalChallenge, pub sig: [u8; 64] }
pub struct Approvals { key: VerifyingKey, once: Mutex<BTreeSet<(Segment, ToolId)>> }   // ask_once memory, per job
impl Approvals {
    pub fn challenge(&self, call: CallId, tool: &ToolId, args: &Value) -> ApprovalChallenge;
    pub fn accept(&self, token: &ApprovalToken, tool: &ToolId, args: &Value) -> Result<(), ToolError>;   // step 8
    pub fn remember_once(&self, profile: &Segment, tool: &ToolId);
    pub fn already_approved(&self, profile: &Segment, tool: &ToolId) -> bool;
}

// security/idempotency.rs (new: at_most_once, Section 12)
pub struct ResultStore { dir: PathBuf }   // ${FLEXSERV_JOB_DIR}/results/rank<k>/<call_id>.{claim,json}: per job, across restarts
impl ResultStore {
    /// Taken after step 8 (approval), just before the grant, so an Ask never leaves a claim behind.
    /// O_CREAT | O_EXCL on <call_id>.claim, which holds the ClaimKey, then fsync of the directory.
    pub fn claim(&self, call: CallId, key: &ClaimKey) -> anyhow::Result<ClaimOutcome>;
    pub fn record(&self, claim: ResultClaim, outcome: &StoredOutcome) -> anyhow::Result<()>;   // <call_id>.json: write, fsync, rename
}
pub struct ClaimKey { pub agent: Box<str>, pub tool: ToolId, pub args_sha256: Digest, pub epoch: Epoch }   // epoch: audit only
pub enum StoredOutcome { Ok(Value), Err(Value) }      // Err: ToolError::to_wire; a failure is final too
pub enum ClaimOutcome {
    New(ResultClaim),                                // first sight of this call_id: run it
    Done(StoredOutcome),                             // same agent, tool and args: replay the outcome
    Mismatch,                                        // same call_id, another agent, tool or args: Conflict
    Unknown,                                         // claimed, no outcome: still running, or the rank died
}                                                    // mid-run. Refused with Conflict; never run twice.
pub struct ResultClaim { call: CallId }              // not Clone; consumed by record

// security/pep.rs (change: from framework/invocation.rs and authorization::Authorization)
pub struct EnforcementPoint {
    registry: Arc<Registry>, policy: Arc<CompiledPolicy>, issuer: GrantIssuer,
    budgets: Budgets, approvals: Approvals, results: ResultStore, audit: AuditLog, vault_keys: VaultKeys,
}
pub struct CallRequest<'a> {
    pub call_id: CallId, pub agent: &'a str, pub profile: &'a Segment, pub tool: &'a ToolEntry,
    pub input: Value, pub approval: Option<ApprovalToken>, pub root: bool,   // root: must target a visible tool
}
pub enum Admission {
    Run { grant: Grant, input: Value, paths: Vec<CheckedPath>, reservation: Reservation, claim: Option<ResultClaim> },
    Replay(StoredOutcome),                            // at_most_once call_id already recorded
    Ask(ApprovalChallenge),
}
impl EnforcementPoint {
    pub fn new(frozen: &Frozen, issuer: GrantIssuer, keys: Option<&Bootstrap>, job_dir: &Path, me: &RankIdentity) -> anyhow::Result<Self>;   // None: standalone, ask becomes deny
    /// Steps 2 to 10 of Section 18 in order; stops at the first refusal and audits it. Step 4 renders
    /// the launch spec (program tools, io.flexserv.base.proc.start) with fcs.port.* = 0 for check_launch; the at_most_once
    /// claim follows step 8; step 9 sets the grant's launch_approved.
    pub async fn admit(&self, req: CallRequest<'_>, parent: Option<&Grant>) -> Result<Admission, ToolError>;
    // No issuer() and no results() getter: a child grant comes only from admit(req, Some(parent)),
    // which narrows, and a result is recorded only through Admit::record with its claim.
}
/// What the dispatcher (M7) holds. Phases 2-3 ship BaselineAdmit; phase 4 swaps in EnforcementPoint.
pub trait Admit: Send + Sync {
    fn admit<'a>(&'a self, req: CallRequest<'a>, parent: Option<&'a Grant>) -> BoxFuture<'a, Result<Admission, ToolError>>;
    fn record<'a>(&'a self, claim: ResultClaim, outcome: &'a StoredOutcome) -> BoxFuture<'a, anyhow::Result<()>>;
}
impl Admit for EnforcementPoint { /* ... */ }
#[cfg(any(test, feature = "testing"))]
pub struct AllowAll { issuer: GrantIssuer }          // grants each callee's full requires
/// Not test-only: enforces resolve_baseline's policy (steps 2-5 and 9-10; no budgets, approvals or CEL).
pub struct BaselineAdmit { issuer: GrantIssuer, policy: Arc<CompiledPolicy>, audit: AuditLog }

// security/audit.rs (new; replaces the bounded trail in framework/invocation.rs)
pub struct AuditEntry {
    pub seq: u64, pub time: OffsetDateTime, pub call_id: Option<CallId>, pub parent: Option<CallId>,
    pub agent: Option<Box<str>>, pub tool: Option<ToolId>,        // None for refusals before resolution
    pub args_sha256: Option<Digest>, pub decision: DecisionKind,  // Allow | Ask | Deny | Refused | Admin
    pub rule: Option<Box<str>>, pub grant: Option<GrantSummary>, pub prev_sha256: Digest,
}
pub struct AuditLog { tx: mpsc::Sender<(AuditEntry, oneshot::Sender<anyhow::Result<Digest>>)>, head: watch::Receiver<Digest> }
impl AuditLog {
    /// Spawns one writer task that owns the file (O_APPEND, 0600), assigns seq and prev_sha256,
    /// writes, fsyncs on a blocking thread, and acknowledges. One owner, so no ordering race.
    pub fn open(dir: &Path, rank: Rank) -> anyhow::Result<Self>;
    pub async fn append(&self, e: AuditEntry) -> anyhow::Result<Digest>;
    pub fn head(&self) -> Digest;                     // sent with every response
    pub fn verify_file(path: &Path) -> anyhow::Result<u64>;   // walks the chain; for fcs and tests
}
```

- **Change.** `runtime/ingress.rs` captures delegated headers, and `authenticate_job` checks the gateway's SPIFFE URI. The SPIFFE check stays, inside `verify`; header delegation (`x-fcs-delegated-*`) is deleted.
- **Change.** `framework/authorization/` holds `GrantStore` and stored grant records (`Grant { subject, actor, audience, rules, expires_at }`). Those records become `DelegationRecord` (Section 12) and are consulted only by `bind`. The `Action` and `Resource` enums are replaced by `Requires` and the policy rules.
- **Change (vendor).** `vendor/flexserv-core`'s `Distribution` and `DistributionMode { Targeted, Broadcast }` carry rank targeting, and they are shared with the gateway. `Targeted` selects exactly one rank, for a `single` or `rank0` tool. `Broadcast` is a `distribute: all` tool: the selector is `all` or absent, and the gateway sends the call to every selected rank and aggregates the results. The vendor crate changes together with FAE, so it is a coordinated change, not a keep.
- **New.** The signature test vectors (`tests/vectors/call-v1.json`) are generated here and checked by FAE-Guard, the Rust signer in the FlexServ gateway, as well, as phase 3's exit criterion requires.
- **Order.** `admit` is async because it awaits the audit append. It writes the audit entry before it returns `Run`; if the append fails, `admit` returns `Internal` and nothing runs. Refusals by the verifier (bad signature, wrong epoch) are audited too, with `tool` and `agent` left empty when unknown.

### M7. exec

The one loop every tool runs in, the context a tool sees, and the dispatcher that starts every call. Native and YAML tools share all of it: a YAML composite runs as `CompositeTool`, a `ToolExecution` with one `step` per compiled step.

**Ownership.** A call's `CallFrame` lives in an `Arc<CallFrame>` from `run_frame` on, and owns its grant as `Arc<Grant>` and its tool as `Arc<ToolEntry>`. `ToolCtx` borrows those `Arc`s, and a tool sees `&Grant`. Owned clones are made only for what BashKit must keep (the alias scope, the script file system and the script HTTP) and for parallel jobs. When the call ends, the loop calls `Grant::finish`, so a clone that outlives the call is refused by every primitive. `CompositeTool` and `ProgramTool` borrow their compiled body from the frame's `Arc<ToolEntry>`, which is why `ToolExecution` has no `'static` bound. A long-running call moves its `Arc<CallFrame>` into its task's future, which builds the tool and the context inside itself, so the future owns everything it borrows and is `'static`.

```rust
// exec/tool.rs (change: framework/native/mod.rs's single execute becomes init / step / finish)
#[trait_variant::make(Send)]                         // as today: every future is Send
pub trait ToolExecution: Sync {                      // no 'static: CompositeTool borrows its body (Ownership)
    type Input: DeserializeOwned + JsonSchema + Send + 'static;   // #[fcs_tool_input]
    type Output: Serialize + JsonSchema + Send + 'static;         // #[fcs_tool_output]
    type State: Send + 'static;
    /// Build per-call state. Runs once, after input validation.
    fn init(&self, ctx: &ToolCtx<'_>, input: Self::Input) -> ToolResult<Self::State>;
    /// One unit of work. The loop checks enabled, cancellation, deadline and grant before each call.
    async fn step(&self, ctx: &ToolCtx<'_>, state: &mut Self::State) -> ToolResult<Flow>;
    /// Optional halting condition, checked after each step.
    fn until(&self, _state: &Self::State) -> bool { false }
    /// Bounds the loop when until() is used; None means until Done or the deadline.
    fn max_attempts(&self) -> Option<u32> { None }
    fn interval(&self) -> Option<std::time::Duration> { None }
    /// Produce the output from the final state.
    fn finish(&self, ctx: &ToolCtx<'_>, state: Self::State) -> ToolResult<Self::Output>;
}
pub enum Flow { Continue, Done }

// exec/native.rs (change: the runner half of today's registration)
pub type ErasedRun = for<'a> fn(&'a ToolCtx<'a>, Value) -> BoxFuture<'a, ToolResult<Value>>;
pub struct NativeRunner { pub namespace: &'static str, pub name: &'static str, pub version: &'static str, pub run: ErasedRun }
#[linkme::distributed_slice] pub static RUNNERS: [NativeRunner];
pub trait NativeTool: ToolExecution + 'static { const ID: &'static str; const MAJOR: u64; }   // emitted by #[fcs_tool]
pub fn check_runners(reg: &Registry) -> anyhow::Result<()>;   // every seed has a runner and vice versa
/// The only paths #[fcs_tool] emits, so a tool's expanded code names nothing outside exec::native.
#[doc(hidden)] pub mod __private {
    pub use crate::startup::natives::{NativeSeed, ToolsetSeed, SEEDS, TOOLSET_SEEDS};
    pub use crate::exec::run_loop::run_loop;
    pub use super::{NativeRunner, RUNNERS, LegacyRunner};     // LegacyRunner: phase 1 only (Module layers)
}

// exec/ctx.rs (change: replaces framework/execution_context.rs and native::Services)
pub struct ToolCtx<'a> {
    frame: &'a Arc<CallFrame>, grant: &'a Arc<Grant>, dispatcher: &'a Arc<Dispatcher>,   // private: tools never see them
    backends: &'a Backends,                          // the M3 trait objects, wired at startup
    progress: &'a ProgressSink, context: &'a ContextStore,
}
pub struct Backends { pub fs: Arc<dyn FsBackend>, pub http: Arc<dyn HttpBackend>, pub mcp: Arc<dyn McpBackend>,
                      pub process: Arc<dyn ProcessBackend>, pub host: Arc<dyn HostBackend>,
                      pub script: Arc<dyn ScriptBackend>, pub secrets: Arc<dyn SecretBackend> }
impl<'a> ToolCtx<'a> {
    pub(crate) fn new(frame: &'a Arc<CallFrame>, dispatcher: &'a Arc<Dispatcher>) -> Self;   // a frame needs a grant, so a tool cannot build one
    pub fn fs(&self) -> ToolResult<Fs<'a>>;           // Denied unless the grant has files
    pub fn http(&self) -> ToolResult<Http<'a>>;
    pub fn exec(&self, program: &str) -> ToolResult<ExecBuilder<'a>>;   // ctx.exec("bc").arg("-l")...
    pub fn process(&self) -> ToolResult<Exec<'a>>;    // start, status, logs, stop (proc.* tools)
    pub fn host(&self) -> ToolResult<Host<'a>>;
    pub fn bashkit(&self) -> ToolResult<BashkitCall<'a>>;   // run(script, input) with this call's aliases
    pub async fn call(&self, dep: Dep, input: Value) -> ToolResult<Value>;
    pub async fn call_as<O: DeserializeOwned>(&self, dep: Dep, input: &impl Serialize) -> ToolResult<O>;
    pub async fn parallel(&self, limit: usize, on_error: OnError, jobs: impl IntoIterator<Item = Job>) -> ToolResult<Group>;
    pub async fn map(&self, limit: usize, on_error: OnError, dep: Dep, inputs: Vec<Value>) -> ToolResult<Group>;
    pub fn world(&self) -> Option<&WorldSnapshot>;    // Some only for world: fixed
    pub fn shard(&self) -> (u32, u32);                // (fcs.rank, fcs.size) in a distribute: all tool; (0, 1) otherwise
    pub fn rank(&self) -> Rank;
    pub fn progress(&self, stage: &str, data: Value);
    pub fn deadline(&self) -> Instant;
    pub fn is_cancelled(&self) -> bool;
    pub fn toolctx(&self) -> ToolState<'a>;           // exec's view of the M4 ContextStore: get, put, keys
}
pub struct Dep { pub id: &'static str, pub major: u64 }   // const ADD_MATHJS: Dep = dep("...", 1);
pub const fn dep(id: &'static str, major: u64) -> Dep;
pub fn native<T: NativeTool>(_marker: T) -> Dep;      // native(AddBc), as in the tutorial (Section 3)
pub struct Job { pub id: Box<str>, pub dep: Dep, pub input: Value }
impl Job { pub fn new(id: &str, dep: Dep, input: Value) -> Self; }
pub enum OnError { FailFast, CollectAll }
pub struct Group { pub group_id: Uuid, pub results: Vec<(Box<str>, ToolResult<Value>)> }
impl Group {
    pub fn values<T: DeserializeOwned, const N: usize>(self) -> ToolResult<[T; N]>;   // in job order
    pub fn into_results(self) -> Vec<(Box<str>, ToolResult<Value>)>;
}

// exec/parallel.rs (change: moved from tools/commons/workflow/parallel.rs)
/// Runs jobs as futures inside the parent's call (FuturesUnordered behind a semaphore), so they
/// borrow the parent's ctx; no 'static spawn. FailFast drops the rest, which cancels them.
pub async fn run_jobs<'a>(ctx: &'a ToolCtx<'a>, limit: usize, on_error: OnError,
                          jobs: Vec<(Box<str>, Callee, Value)>) -> ToolResult<Group>;
pub enum Callee { Dep(Dep), Id(ToolId) }               // Rust callers use Dep; compiled YAML steps use ToolId

// exec/run_loop.rs (new; the loop of Section 12)
pub async fn run_loop<T: ToolExecution>(tool: &T, ctx: &ToolCtx<'_>, input: T::Input, entry: &ToolEntry) -> ToolResult<T::Output>;
fn boundary(ctx: &ToolCtx<'_>, entry: &ToolEntry) -> ToolResult<()>;   // enabled, cancelled, deadline, grant.check_live()

// exec/steps.rs (change: from framework/tool_dispatcher.rs (poll, at :1030) and the step code there)
pub struct CompositeTool<'r> { pub body: &'r CompiledComposite }   // borrowed from the frame's Arc<ToolEntry>
pub struct CompositeState { pub params: Value, pub next: usize, pub outputs: BTreeMap<Segment, Value>, pub completed: Vec<Segment> }
impl ToolExecution for CompositeTool<'_> { /* one step per CompiledStep; result rendered in finish */ }
pub struct ProgramTool<'r> { pub body: &'r CompiledProgram }
impl ToolExecution for ProgramTool<'_> { /* one step: render the spec, ctx.exec, parse stdout */ }
async fn run_step(ctx: &ToolCtx<'_>, step: &CompiledStep, scope: &RenderScope<'_>) -> ToolResult<Value>;
// call -> dispatcher.call_inner; rest -> ctx.http().send; mcp -> ctx.http().mcp_call;
// process -> ctx.exec; bashkit -> ctx.bashkit() with the step's aliases;
// poll -> repeat the inner step until Condition matches, max_attempts, attempt_timeout,
//         timeout, then on_exhaustion (Error | ReturnLast)

// exec/dispatcher.rs (change: from framework/tool_dispatcher.rs and framework/invocation.rs)
pub struct Dispatcher { registry: Arc<Registry>, admit: Arc<dyn Admit>, tasks: TaskManager, backends: Backends,
                        trace: TraceSink, channels: ChannelTable, hooks: ShutdownHooks }
pub struct ShutdownHooks { pub supervisor: Arc<ProcessSupervisor>, pub audit: AuditLog }   // what io.flexserv.base.fcs.shutdown needs
pub struct CallFrame {
    pub call_id: CallId, pub root: CallId, pub parent: Option<CallId>,
    pub entry: Arc<ToolEntry>, pub grant: Arc<Grant>,
    pub agent: Box<str>, pub profile: Segment,
    pub stack: Vec<ToolId>,                          // recursion refused; depth at most 8
    pub budget: Arc<AtomicU32>,                      // limits.calls, shared by the whole tree
    pub cancel: CancellationToken,
    pub reservation: Reservation,                    // budget held for this call; released on drop
    pub claim: Mutex<Option<ResultClaim>>,           // at_most_once: taken by the loop to record the outcome
}
impl Dispatcher {
    pub fn new(frozen: &Frozen, admit: Arc<dyn Admit>, backends: Backends, job_dir: &Path, me: RankIdentity) -> anyhow::Result<Arc<Self>>;
    pub async fn call_root(self: &Arc<Self>, who: &VerifiedRequest, call: ToolCall) -> Result<CallOutcome, ToolError>;
    /// admit(req, Some(parent grant)): the child grant is narrowed inside the enforcement point.
    pub(crate) async fn call_inner(self: &Arc<Self>, parent: &ToolCtx<'_>, callee: Callee, input: Value) -> ToolResult<Value>;
    fn check_declared(&self, caller: &ToolEntry, callee: &ToolId) -> ToolResult<()>;   // undeclared -> Denied
    async fn run_frame(self: &Arc<Self>, frame: Arc<CallFrame>, input: Value) -> ToolResult<Value>;
    pub fn cancel(&self, call: CallId);               // MCP notifications/cancelled
}
pub enum CallOutcome { Done(Value), Started(Handle), ApprovalRequired(ApprovalChallenge) }
pub struct ToolCall { pub call_id: CallId, pub tool: ToolId, pub input: Value, pub approval: Option<ApprovalToken> }   // from tools/call
/// One call's BashKit aliases: an Arc of the parent frame and the dispatcher, built for one run.
struct CallAliases { frame: Arc<CallFrame>, dispatcher: Arc<Dispatcher>, aliases: BTreeMap<Segment, ToolId> }
impl AliasScope for CallAliases { /* call and parallel go through call_inner and run_jobs, so through the enforcement point; trace to TraceSink */ }

// exec/tasks.rs (change: from framework/workflows.rs (the task registry) and framework/workflow_controls.rs)
pub struct TaskManager { me: RankIdentity, tasks: Mutex<BTreeMap<Uuid, TaskSlot>> }
pub enum TaskStatus { Running { progress: Option<Value> }, Done(Value), Failed(Value), Cancelled }   // Failed: ToolError::to_wire
impl TaskManager {
    pub fn spawn(&self, frame: Arc<CallFrame>, work: BoxFuture<'static, ToolResult<Value>>) -> Handle;
    pub fn status(&self, h: &Handle, agent: &str) -> Result<TaskStatus, ToolError>;   // owner-checked; wrong epoch -> NotFound
    pub fn cancel(&self, h: &Handle, agent: &str) -> Result<(), ToolError>;
    pub async fn shutdown(&self, grace: std::time::Duration);
}

// exec/builtin.rs (change: from framework/service_controls.rs, workflow_controls.rs, tools/workflow/)
// Native tools that need dispatcher internals, so they live in exec rather than tools/:
//   io.flexserv.base.task.status, io.flexserv.base.task.result, io.flexserv.base.task.cancel   -> TaskManager, owner-checked
//   io.flexserv.base.fcs.admin.set_enabled                   -> Registry::set_enabled; admin profile only
//   io.flexserv.base.fcs.shutdown                            -> TaskManager::shutdown, then ShutdownHooks: supervisor, audit flush
//   io.flexserv.base.fcs.vault.put / get / metadata / revoke -> services/vault (was /fcs/v1/secrets)
//   io.flexserv.base.fcs.stream.open / status / cancel       -> services/logs; open returns a Channel (was /fcs/v1/streams/*)
//   io.flexserv.base.fcs.terminal.open / attach / close      -> services/terminal; attach returns a Channel (was /fcs/v1/terminals)
//   io.flexserv.base.fcs.host.metrics, io.flexserv.base.fcs.svc.list, io.flexserv.base.fcs.deploy.events, io.flexserv.base.fcs.svc.relay
//                                           -> was /telemetry, /services, /deployment-observations, /service-relay
// Each is admitted like any tool, so policy, budgets and audit cover what were bare routes.

// exec/channels.rs (new: the data channels of Section 17)
pub struct Channel { pub id: Uuid, pub agent: Box<str>, pub kind: ChannelKind, pub expires: Instant,
                     grant: Arc<Grant> }            // the attaching call's grant, kept live until expires
pub enum ChannelKind { Terminal(TerminalId), Stream(StreamId) }
pub struct ChannelTable { channels: Mutex<BTreeMap<Uuid, Channel>>, session_max: Span, job_end: Option<Instant> }
impl ChannelTable {
    /// expires = min(requested, job_end, now + session_max); session_max is 8 h unless --terminal-session-max
    pub fn open(&self, agent: &str, kind: ChannelKind, requested: Option<Span>, grant: Arc<Grant>) -> (Uuid, Instant);
    pub fn check(&self, id: Uuid, agent: &str) -> Result<(ChannelKind, Arc<Grant>), ToolError>;   // live, same agent
    pub fn close_for(&self, agent: &str);            // on io.flexserv.base.fcs.shutdown, or when the agent's binding is gone
}
// When a channel expires its connection closes; the terminal keeps running, and attach opens a new channel.

// exec/trace.rs (new: Section 12 Observability)
pub struct TraceSink { /* JSON lines to ${FLEXSERV_JOB_DIR}/trace/rank<k>.jsonl, OTLP where allowed */ }
impl TraceSink { pub fn span(&self, f: &CallFrame) -> tracing::Span; pub fn record_error(&self, f: &CallFrame, e: &ToolError); }
```

- **Change.** Every native tool is ported from `execute(ctx, input)` to `init` / `step` / `finish`. A tool that does one thing ports mechanically: `init` keeps the input, one `step` does the work and returns `Done`.
- **Change.** `ExecutionContext::call(reference, json)` (`execution_context.rs:62`) becomes `ToolCtx::call(dep, json)`. The scheduler in `tools/commons/workflow/parallel.rs` moves here. Its executor today is a `'static` closure over an owned `Invocation` (`parallel.rs:39`); v2 runs jobs as borrowed futures, so they can use the parent's grant without cloning it.
- **Change.** `Invocation` (`framework/invocation.rs`) carries identity, budget, cancellation and audit together. In v2 these split: identity goes to `VerifiedRequest`, budget, cancellation and the grant to `CallFrame`, audit to M6.
- **Keep.** The poll logic (today `tool_dispatcher.rs:1030`, on `fcs_pack::model::Poll`) is kept as the `poll` step, with the same fields, and backs the `until` hook too, so both run on one implementation as Section 12 requires.
- **Names.** Section 9 writes `ctx.call::<O>` and `ctx.call_native::<T>`. v2 uses `ctx.call_as::<O>` and `ctx.call(native(T), …)` as above, and Section 9 is updated to match.

### M8. surface

The macros tool authors write, the HTTP stack FAE talks to, and the `fcs` binary that wires every layer together.

```rust
// crates/fcs-tool-macros (change: the four macros are kept; their arguments and output change)
#[proc_macro_attribute] pub fn fcs_toolset(args: TokenStream, item: TokenStream) -> TokenStream;
//   namespace, version, visible, enabled, sets, requires (ceiling), limits
//   emits: a ToolsetSeed into exec::native::__private::TOOLSET_SEEDS
#[proc_macro_attribute] pub fn fcs_tool(args: TokenStream, item: TokenStream) -> TokenStream;
//   toolset, name, version, runtime(fanout, distribute, world, execution, idempotency, requires(..), limits(..)),
//   dependencies = [native(T), DEP_CONST, ..], skill = ".."
//   emits: impl NativeTool; a NativeSeed into __private::SEEDS; a NativeRunner into
//   __private::RUNNERS whose run() calls __private::run_loop::<Self> (in phase 1, a LegacyRunner
//   over today's execute); compile errors for Section 13
#[proc_macro_attribute] pub fn fcs_tool_input(args: TokenStream, item: TokenStream) -> TokenStream;
//   adds derives and deny_unknown_fields; reads #[fcs(path = "@set")] (field type CheckedPath),
//   #[fcs(secret)] (Secret<T>), #[fcs(enum_from = "..")]
#[proc_macro_attribute] pub fn fcs_tool_output(args: TokenStream, item: TokenStream) -> TokenStream;
//   adds derives; refuses Secret<T> fields

// surface/http.rs (change: from src/bin/flexserv-capability-server/main.rs and internal_tls.rs)
/// rmcp's streamable HTTP service consumes the request body and passes only http::request::Parts
/// to handlers, so the signature (which covers the exact body bytes) is checked in front of it.
pub struct VerifyLayer { verifier: Arc<dyn Verify>, audit: AuditLog }   // CallVerifier or StandaloneIdentities
impl<S> tower::Layer<S> for VerifyLayer { type Service = VerifyService<S>; }
// VerifyService: buffer the body (bounded), verify, put VerifiedRequest in the request extensions,
// pass the same bytes on to rmcp; a refusal is answered and audited here, rmcp never sees it.
pub fn router(state: Arc<ServerState>) -> axum::Router;   // /mcp (VerifyLayer + rmcp) and /fcs/v1/*
pub struct ServerState { pub dispatcher: Arc<Dispatcher>, pub registry: Arc<Registry>, pub audit: AuditLog, pub services: ServiceHandles }

// surface/mcp.rs (change: from framework/mcp_tools/)
pub struct FcsServer { state: Arc<ServerState> }
impl rmcp::ServerHandler for FcsServer {
    // tools/list: visible tools with unavailable and blocked_by; tools/call: take VerifiedRequest from
    // the extensions, parse the JSON-RPC body (a batch is refused) into a ToolCall, then
    // dispatcher.call_root; resources/*: skills; notifications/cancelled (signed like any request)
}

// surface/routes.rs (change: Section 17). Every route is behind VerifyLayer; none is served unsigned.
//   Control operations moved to the fcs.* tools in exec/builtin.rs, called over /mcp.
//   Data channels stay routes, each needing a signed request and a live Channel of the same agent:
//     GET /fcs/v1/terminals/{channel}/stream (WebSocket)    GET /fcs/v1/streams/{channel} (event stream)
//   The WebSocket is verified once, at the upgrade, and closes when its Channel expires, on io.flexserv.base.fcs.shutdown,
//   or when the agent's binding is gone. Frames are not signed one by one.
//   /fcs/v1/service-relay/{dep}/{gen}/{*path} stays: each request is admitted as a call to io.flexserv.base.fcs.svc.relay,
//   whose input is the deployment, generation, method and path; the body passes through unparsed.
//   Removed: /fcs/v1/node (registration is pushed), /fcs/v1/mcp (use /mcp), /fcs/v1/catalog and
//   /fcs/v1/skills* (tools/list and resources/*), /streams and /skill_directory/* (Section 26).

// surface/server.rs (new: the wiring, and the only caller of GrantIssuer::claim)
pub enum ServeMode {
    Job { files: RankFiles },                                       // TrustMode::Pinned, CallVerifier (Section 17)
    Standalone { packs: Vec<PathBuf>, allow_unsigned: bool, identities: PathBuf },   // StandaloneIdentities
}
pub struct ServeConfig { pub mode: ServeMode, pub site: SiteConfig, pub bind: SocketAddr, pub allowed_hosts: Vec<String>,
                         pub job_dir: PathBuf, pub log_dir: PathBuf, pub terminal_session_max: Span, pub wait: Span }
pub async fn serve(cfg: ServeConfig) -> anyhow::Result<()>;
// load_identity (job mode: wait for the files) -> read_packs -> load_all -> GrantIssuer::claim
// -> EnforcementPoint::new -> backends -> Dispatcher::new -> check_runners -> BashkitHost::warm_up
// -> bind -> register (job mode: push to FAE) -> accept signed calls; SIGTERM -> io.flexserv.base.fcs.shutdown path

// surface/cli.rs and src/bin/fcs.rs (new; replaces bin/flexserv-capability-server's flag parsing)
#[derive(clap::Parser)] pub struct Cli {
    #[arg(long, global = true, default_value = "text")] pub format: Format,   // Text | Json; replaces --format
    #[command(subcommand)] pub cmd: CliCommand,
}
#[derive(clap::Subcommand)]
pub enum CliCommand {
    Serve(ServeArgs),
    Pack(PackCmd),                    // lint <dir|archive> [--site] | prepare <request.json>
    Tools(ToolsCmd),                  // list | show <id>
    Sets(SetsCmd),                    // show <@name> | list [--pack]
    Policy(PolicyCmd),                // check
    Call(CallArgs),                   // <id> <json>, standalone mode only
    Schema(SchemaArgs),               // JSON Schemas of M2's types; replaces src/bin/fcs-schema.rs
    Host(HostCmd),                    // prepare <request.json> | show-site-config | site-config-info | check-protected-dir <path>
    Export(ExportCmd),                // native-contracts | distributed-contracts (for FAE)
    #[command(hide = true)] InternalHostProbe(ProbeArgs),     // re-executed by the host collectors
    #[command(hide = true)] InternalTelemetry(TelemetryArgs), // re-executed by telemetry
}
#[derive(clap::Args)] pub struct ServeArgs {
    #[arg(long)] pub bootstrap: Option<PathBuf>,                          // job mode; written by FAE (Section 17)
    #[arg(long)] pub cert: Option<PathBuf>, #[arg(long)] pub key: Option<PathBuf>,   // default certs/rank<SLURM_PROCID>.{pem,key}
    #[arg(long, default_value = "5m")] pub wait: Span,                   // for the files, then for FAE
    #[arg(long)] pub site: PathBuf,                                       // <Site>_site.yaml
    #[arg(long = "pack", env = "PACK_TO_LOAD")] pub packs: Vec<PathBuf>,   // standalone mode only
    #[arg(long)] pub allow_unsigned: bool,                                // standalone mode only
    #[arg(long, env = "FCS_IDENTITIES_FILE")] pub identities: Option<PathBuf>,
    #[arg(long, env = "MCP_BIND_ADDR")] pub bind: SocketAddr,            // standalone: loopback only; job: any free port
    #[arg(long, env = "MCP_ALLOWED_HOSTS", value_delimiter = ',')] pub allowed_host: Vec<String>,
    #[arg(long, env = "FLEXSERV_JOB_DIR")] pub job_dir: PathBuf,
    #[arg(long, env = "OUTPUT_LOG_ROOT")] pub log_dir: Option<PathBuf>,   // default ${job_dir}/logs
    #[arg(long, default_value = "8h")] pub terminal_session_max: Span,  // capped by the bootstrap's job_end
}
pub fn run(cli: Cli) -> anyhow::Result<std::process::ExitCode>;
#[global_allocator] static ALLOC: bashkit::MeteredAllocator = bashkit::MeteredAllocator;   // in src/bin/fcs.rs

// xtask/ (new crate in the workspace)
//   cargo xtask fcs-lint         every overlay, dependency and skill scope (Section 13)
//   cargo xtask fcs-schema-diff  schema diff of a native tool between two builds
//   cargo xtask layers           upward references, tools/ outside its allowance, __private outside
//                                the macro crate's output, GrantIssuer::claim outside surface::server,
//                                GrantIssuer::for_tests outside tests; reads the shrinking allowlist
```

- **Change.** The four macros keep their names and their `linkme` registration, but each tool now has two entries, a seed and a runner (M5). Their arguments change from the role-based `Scope` and `Requirements` to `runtime(..)` with `requires(..)`. The macros emit `::flexserv_fcs::` paths, as today (`crates/fcs-tool-macros/src/lib.rs:457`), which is why `xtask layers` scans macro output too.
- **Change.** `src/bin/flexserv-capability-server/main.rs` (2,104 lines) parses flags by hand. The table after this list maps every flag and environment variable it reads to v2. `tests/fixtures/mcp_fixture.rs` stays as the `mcp-network-fixture` test binary. The internal re-executions keep working: `tools/commons/observation/telemetry.rs:129`, `deployment/provisioning/runtime.rs:86` and `bootstrap/slurm_rank.rs:98` are switched to the hidden subcommands in the same commit that adds them.
- **Change.** `internal_tls.rs` moves to `surface/http.rs` unchanged.
- **New.** The `xtask` crate does not exist yet; the doc's `cargo xtask` commands are built here, in phase 1.
- **Keep.** `src/bin/env-printer-cli.rs` is a test helper and stays as its own binary.

| Today | v2 |
| --- | --- |
| `--check-pack`, `--prepare-packs` | `fcs pack lint`, `fcs pack prepare` |
| `--prepare-host-config`, `--show-site-system-config`, `--site-config-info`, `--check-protected-site-dir` | `fcs site validate`, `show-site-config`, `site-config-info`, `check-protected-dir` |
| `--export-native-contracts`, `--export-distributed-contracts` | `fcs export` |
| `--format text\|json` | The global `--format` |
| `--pack`, `PACK_TO_LOAD` | `fcs serve --pack`, standalone mode only |
| `--allow-unsigned-demo` | `fcs serve --allow-unsigned`, standalone mode only |
| `--approved-checksums`, `--approved-zip-sha256` | Removed: the bootstrap pins and `site.pack_trust` (stage 1) |
| `--connections`, `--server-config`, `--network-state` | Site connections and resources come from the site YAML. Network state lives in the job directory. |
| `--workflow-policy`, `--deploy-policy`, `FCS_STREAM_POLICY_JSON` | Removed: site.policies and the job policy (Section 16) |
| `--bind HOST:GUEST:ro\|rw`, `FCS_TERMINAL_BINDS` | A terminal-mounts set in `site.resources`, granted by policy |
| `--arithmetic-demo-principals`, `FCS_DEMO_TOKEN` | Removed: standalone identities only, with no demo fallback (Section 17) |
| `FCS_ALLOWED_TOOLS` | Removed: `visible`, `enabled` and the policy's `tools:` rules |
| `FCS_AUTHORIZATION_FILE` | Removed: policy `bindings`; stored grants become `DelegationRecord` (M6) |
| `MCP_BIND_ADDR`, `MCP_ALLOWED_HOSTS`, `FCS_IDENTITIES_FILE` | `fcs serve --bind`, `--allowed-host`, `--identities`, reading the same variables |
| --slurm-rank-config | fcs serve --bootstrap, --cert and --key; the rank comes from SLURM\_PROCID (Section 17) |
| OUTPUT\_LOG\_ROOT | fcs serve --log-dir, reading the same variable; default ${FLEXSERV\_JOB\_DIR}/logs |
| FLEXSERV\_FCS\_TOOL\_DIR | Removed: refused today; pack trust (Section 14) replaces it |

## 24. Migration from v0.13 / v1alpha3

The execution engine, integrity checks, outbound access, transport and macros are kept; the definition formats, policy inputs, inbound authorization, skill URIs and process defaults change. There are no real users yet, so nothing is migrated: each change replaces the old code and updates every caller in the same change.

### Keep

| Area | What stays |
| --- | --- |
| Step kinds | `rest`, `mcp`, `process`, `bashkit`, `call`, `poll`; `save`, `progress`; $`{{…}}` templating |
| Integrity | Checksum inventory of every file, pinned pack digest, `effective_digest` |
| Outbound access | Connections, secret vault, Tapis token delegation, RFC 9421 signing |
| Transport | rmcp streamable HTTP; per-run CA mTLS pinned by role, SPIFFE identity and fingerprint; hard run expiry |
| Distribution | Gateway-side selection of the one rank a call is for |
| Processes | BashKit runtime, process supervisor, bwrap backend with mounts passed as descriptors |
| Macros | `#[fcs_toolset]`, `#[fcs_tool]`, `#[fcs_tool_input]`, `#[fcs_tool_output]`; `linkme` registration |
| Templates | Tool templates with `config_schema` |
| Rank admission | Protected per-rank launch map checked against Slurm variables |
| Composition | Nested calls through ToolDispatcher::invoke with dependency, depth, budget and grant checks; BashKit tool aliases with fcs\_call, fcs\_parallel, fcs\_map and fcs\_trace; ctx.call; group cancellation and the call trace (Section 9, Composition across executors) |

### Change

| Area | From | To |
| --- | --- | --- |
| Definition format | `flexserv.tool.v1alpha3`, explicit `name` / `version` / `path` | `fcs.flexserv.tacc/v2`, ids from paths |
| Tool fields | `contract`, `distribution`, `spec.policy`, `execution.timeout_*`, `processes`, `visibility: bool` | `input` / `output`, `fanout`, `distribute`, `requires`, `limits`, launch spec, `visible` + `enabled`, `idempotency` |
| Native tool YAML | `contract: {from_native}` | Overlay of `visible`, `enabled`, narrowing `policy`; other fields ignored with a warning |
| Execution | One `execute()` per native tool; separate `poll` logic | One loop (`init` / `step` / `finish`) with boundary checks, shared by `poll` |
| Pack layout | `payload/manifest.json`, `checksums.sha256`, `fcs_tools/<ns>/` | `pack.yaml` (digests + Ed25519 signature), namespace directories, per-tool `bin/`, `lib/`, `conf/`, `scripts/` |
| Policy | Six inputs (Section 16) | One schema, five layers, built-in defaults |
| Inbound auth | `x-fcs-delegated-*` headers on the pinned connection | `FlexServ-Auth` signed calls, epochs, sequence numbers, manifest-hash agreement, signed approvals |
| Key files | Certificate keys left in the run directory | Deleted at load; job-private run directory |
| Skills | `skill://<ns>/<version>/<path>`, plain resources | SEP-2640 `skill://<ns>/<toolset>/<tool>/<skill>/SKILL.md`, `skills/list`, `skills/get` |
| Fan-out | `targeted` / `fanout` / `collective` | `fanout: single` / `rank0` for one rank; `distribute: all` with roles, sent by the gateway to every rank; gateway modes `targeted` / `broadcast` |
| Isolation | `Native` (unconfined) default; bwrap only | Base layer always; bwrap or Apptainer by program; Landlock and seccomp where available |
| Process inputs | `program` alias + `argv` template | Launch spec: `program`, `args`, `options` (incl. JSON), `flags`, `env`, `ready` |
| Field markers | none | `#[fcs(path)]`, `#[fcs(secret)]`, `#[fcs(enum_from)]` |
| BashKit limits | 2,000 commands, 90 s | `bashkit:` block, BashKit's library defaults |
| Composition API | ctx.call returns JSON; no parallel helper in Rust; execution.max\_calls; per-toolset status / result / cancel wrapper tools; uses: entries as {name, version} | Typed ctx.call\_as and native(T) dependencies; ctx.parallel and ctx.map on the shared group scheduler; limits.calls; long\_running handles; uses: alias: toolset.tool@major |

### Delete

- `x-fcs-delegated-principal` and `x-fcs-delegated-scopes` handling.
- The unauthenticated `demo-user` fallback in standalone mode.
- `FCS_AUTHORIZATION_FILE` delegation grants and `FCS_ALLOWED_TOOLS`.
- `--deploy-policy` and `--workflow-policy` as separate inputs and schemas.
- Ordered merge patches (`patches/`) and `spec.extends`.
- The skill HTTP mirrors (`/skill_directory/…`, `/fcs/v1/skills`, `/fcs/v1/skills/content`).
- `IsolationMode::Native` as a default.
- The fields `required_scopes`, `confirmation` and `provider` wherever they appear.

## 25. Test and documentation plans

### Test plan

| # | Test | Level | Why it matters |
| --- | --- | --- | --- |
| 1 | Macro checks: field markers on the right types, no secrets in outputs, long-running return types | Unit, compile-fail | The Rust definition is what policy trusts |
| 2 | Overlay: allowed fields applied, other fields ignored with a warning, `policy` can only narrow | Unit with fixture packs | Packs cannot widen native tools |
| 3 | Execution loop: halting by `Done`, `until`, `max_attempts`, deadline; disable between iterations and between steps; in-flight unit completes | Unit with mock tools | Disable must be prompt but never corrupt work |
| 4 | `blocked_by`: reverse walk on disable and re-enable; branch not taken still runs | Unit | List status must not refuse valid calls |
| 5 | Signature verifier: bad signature, wrong job, rank, epoch or agent, replayed sequence, expired, body tampered | Unit plus property tests, cross-language vectors | Every check must fail closed |
| 6 | Registration: second registration of a rank, manifest mismatch, stale epoch | Local end-to-end, two processes, loopback mTLS | Stale and impostor FCS instances never join |
| 7 | Policy: narrowing only, deny wins, `where` clauses, budgets, defaults with no policy file | Unit | Policy is the main defense against a hijacked agent |
| 8 | Launch spec: `=` rendering, space-style rejection of leading `-`, deterministic order, JSON canonical form, list vs JSON array, dotted-key and alias rejection, `ARG_MAX` | Unit | Option rules must not be bypassable |
| 9 | JSON option policy: schema, JSON-pointer paths checked and mounted read-only | Unit plus local sandbox | A draft model outside the store must be refused |
| 10 | Path scoping: `..`, symlinks, bind mounts, check-then-open races | Unit plus local filesystem, then TACC `$SCRATCH` | `fs` must not escape granted sets |
| 11 | Sandbox: base layer always applied; bwrap and Apptainer show only granted mounts; forbidden options cannot be expressed; refusal when a required backend is missing | Linux VM, then Vista and LS6 compute nodes | Confinement must hold |
| 12 | Download sharding: byte-order sort, modulo and size-balanced assignment, resume, checksum failure | Unit with mock HF server | Ranks cover every file exactly once |
| 13 | Planner and compose: feasibility rules, override precedence, merge patch for JSON options, role arguments | Unit with recipe fixtures and goldens | Wrong plans waste GPU hours or hang at rendezvous |
| 14 | Supervisor: grace then kill, orphan sweep, PID reuse guard, log caps; processes survive disable | Local end-to-end | No vLLM process survives teardown |
| 15 | Full deployment: download, guided and automated launch, 1 and 2 nodes | Slurm allocation | Works on real hardware with real models |
| 16 | Prompt-injection red team: model cards, recipes, tool output and logs attempting off-policy tools, option smuggling (including inside JSON values), budget exhaustion, forged approvals | End-to-end plus human review | Measures what a hijacked FAE can still do |
| 17 | Approval UX: the user sees the exact tool and arguments; an approval cannot be reused | End-to-end plus UI review | Humans approve what actually runs |
| 18 | Composition: the arithmetic demo returns 225 for each of the three ways (YAML steps, BashKit aliases, Rust); undeclared child, recursion, depth 9 and an exhausted call budget are refused; a failed fail\_fast branch cancels its sibling and cleans up only its own processes; a leaf disabled mid-run stops the composite with the completed steps in detail; trace order matches the script | Integration with the demo pack, then MCP end-to-end | A composite must never gain authority its caller lacks, or leak work when a branch fails |

### Documentation plan

- **In the repository** (`docs/developer`, `docs/user_guide`): architecture; adding a native tool, a composite tool and a program tool; the macro reference; the launch spec and sandbox schemas; policy and its defaults; the signed-call protocol with test vectors; error codes; operating FlexServ deployments; reading audit logs. Each phase updates these first and removes what it made obsolete.
- **Generated:** a tool reference built from the registry (native schemas and YAML definitions), so it cannot drift.
- **Outside the repository:** this design document, the roadmap and phase plans.

## 26. Open questions

The items marked *recommended* are written into this document as proposed; each needs a yes or a change.

**Design choices to confirm**

- [x] Keep tool templates, and remove ordered patches and `spec.extends` (*recommended*). Check how many current packs use patches or `extends` before deleting them.
- [x] Keep the `/fcs/v1` streams, terminals, telemetry and services routes behind signed calls, and remove the skill mirrors (*recommended*).
- [x] Major-version pins in workflows and composite tools, exact versions in the manifest (*recommended*).
- [x] Option value rules: typed per-key rules for common cases, JSON pointers and CEL `where` as the escape hatch (*recommended*).

  The question is how a policy limits the *value* of an option, not just whether the option may appear. Typed rules cover most cases in one word each: `--tensor-parallel-size: { min: 1, max: "${{host.gpus}}" }`, `--dtype: { enum: [bfloat16, float16] }`, `--download-dir: deny`. They are easy to read and FCS checks them exactly. A few vLLM options take a whole JSON object, such as `--speculative-config '{"method": "eagle", "model": "/models/draft", "num_speculative_tokens": 5}'`. For those, a JSON pointer reaches one field inside the object (`paths: { /model: "@model_store" }`), and a CEL `where` expresses anything the typed rules cannot (`where: 'value.num_speculative_tokens <= 8'`). Proposal: write typed rules wherever they fit, and use pointers and `where` only for the rare cases they cannot express (Section 20, JSON-valued options).
- [x] Port placeholders ($`{{fcs.port.api}}`) filled by the FCS on each node, rather than ports chosen up front by `plan.compose` (*decided*).

  The question is who picks the TCP port numbers a launch needs: vLLM's API port, and the master (rendezvous) port that every rank of a multi-node run connects to. `plan.compose` runs before anything starts, so if it wrote numbers such as 8000 and 29500, they could already be taken on a shared node by the time `io.flexserv.base.proc.start` runs, and the launch would fail. The proposal is that `plan.compose` writes a placeholder instead, such as `${{fcs.port.api}}`. At launch, the FCS on that node picks a free port from the policy's port range, checks it by binding it, puts the number into the command, and returns it in the `io.flexserv.base.proc.start` result, so FAE learns the real endpoint. The master port is shared by all ranks, so the launch input names one number in `world_ports.master` for every rank: rank 0's FCS binds it, and the other ranks connect to it.
- [x] `@system_ro` and default symlinks from FlexServ's site configuration, with probing only as a check (*recommended*).
- [x] A fixed in-sandbox path for a tool's own files, `/fcs/tool` (*decided*).
- [x] BashKit settings in a separate `bashkit:` block rather than as a sandbox backend (*decided*).
- [x] Registration relies on the per-rank certificate instead of v1's one-time HMAC enrollment secret. FAE reads the rank from the certificate (SAN URI, then the manifest instance and its pin); one certificate per rank is required, and each rank pushes its registration to FAE with it (Section 17). HMAC enrollment is removed (*decided*).
- [x] A tool that runs on several ranks declares `distribute: all`, and `world: fixed` makes those ranks one unit (Section 11) (*decided*).
- [ ] BashKit filesystem and memory limits for the `bashkit:` defaults (drafted as 64 MiB total, 16 MiB per file, 10,000 files, 64 MiB memory). Not yet confirmed: Section 20 still lists them as proposals, and FCS applies neither the library defaults nor these values; it hard-codes its own (2,000 commands).
- [x] Native tools and components (`src/tools`) stay in the main crate. A tool cannot make a grant: `GrantIssuer::claim` hands out the issuer once, at startup, the enforcement point keeps it with no getter, and `cargo xtask layers` rejects any call to `claim` outside `surface::server` (Section 23, M3). A separate crate would only turn that lint into a compile error, which is not worth splitting the crate for (*decided*).

**Carried over from v1**

- [x] Should `plan.*` run inside FAE instead of on FCS rank 0, since they touch no primitives? They need the installed vLLM's argument spec and the local `config.json`, which argues for staying on FCS.

  **Decided: `plan.*` runs on FCS.** Planning belongs with the native tools that feed it: `recipe.fetch` gets the model's vLLM recipe, `plan.strategies` filters out the deployment layouts this allocation cannot run, and `plan.compose` applies the recipe's arguments to build each rank's launch spec. They need the installed vLLM's argument spec, the local `config.json` and `io.flexserv.base.host.info`, all of which live on the node. FAE only chooses among the feasible strategies and calls `deploy.start_rank` with the result.
- [x] Does Horizon allow unprivileged user namespaces on compute nodes? If so, a FlexServ bwrap build in a shared directory works there.

  **Answered: yes.** Horizon compute nodes allow unprivileged user namespaces, so the FlexServ bwrap build from the shared directory is a valid backend there. The startup probe still runs it once to confirm on each node.
- [x] Does TACC run Apptainer in setuid or user-namespace mode on Vista, LS6 and Stampede3?
- [x] A100 is `sm80`, and the recipes have no generation block for it, so only brand-level settings would apply.

**To verify on TACC systems**

- [ ] Only the flags FCS adds on its own, the always-set bwrap and Apptainer options in Section 20 against the installed versions, especially `--disable-userns` and the `--no-mount` list. Everything else is passed through: FCS renders the YAML keys of a launch spec or a sandbox block into command-line arguments and appends them, without judging whether a given bwrap, Apptainer or program version accepts them. Whoever writes those keys, the tool developer for a program's arguments or the site for sandbox extras, is responsible for them working; a failure shows up at the startup probe or as ProcessFailed with the program's stderr. Not yet checked: FCS has no Apptainer backend and its bwrap command sets no --disable-userns, so this check waits for the phase 5 sandbox.
- [x] Whether the vLLM release adopted at each infrastructure update accepts dotted JSON sub-keys and `-O` shorthands, so the argument spec rejects or folds the right forms. FCS supports only the vLLM version in the current infrastructure image, not a range: on every upgrade the argument spec (vllm-args) is regenerated from that release's own argument parser and checked in CI, and the previous spec is dropped.

**Resolved since v1**

- Vista and LS6 compute nodes reach Hugging Face, so downloads run inside the job.
- GH200 maps to `sm90` by compute architecture.
- BashKit's HTTP client can be replaced (`http_transport`), so script requests go through `http`.
- Landlock is optional hardening and no longer blocks anything.
