# Write custom tool logic

In [Build your first FCS pack](FIRST_PACK.md), `org.example.greeting.catalog.greet` returns a file bundled with its release. Here you will add `catalog.personalize`. A caller supplies a name and a style. The new tool calls `greet`, formats its answer and returns an object that the CLI, an agent or a Gateway view can consume. Its two dependencies are a pinned tool and a script in the pack. The exercise needs only the BashKit shell capability.

## Add a callable tool

Continue in the shell from the first chapter, in the FlexServ-FCS-Pack checkout. You will need its `root`, `lab` and `FCS` variables. The commands copy the original greeting into a separate scratch directory. In the copy, the toolset acquires a ceiling of `bashkit: shell` and the new tool requests that grant. You can continue with the signing chapter using the original `root`.

```sh
logic_root="$lab/logic-source"
mkdir -p "$logic_root"
cp -R "$root/." "$logic_root/"
logic_ns="$logic_root/org/example/greeting"
personalize="$logic_ns/catalog/personalize"
mkdir -p "$personalize/scripts"

python3 - "$logic_ns/catalog/toolset.yaml" <<'PY'
import sys
from pathlib import Path
import yaml
path = Path(sys.argv[1])
toolset = yaml.safe_load(path.read_text())
toolset["runtime"]["requires"]["bashkit"] = "shell"
path.write_text(yaml.safe_dump(toolset, sort_keys=False))
PY

cat > "$personalize/tool.yaml" <<'YAML'
apiVersion: fcs.flexserv.tacc/v2
kind: Tool
metadata:
  version: 1.0.0
  description: Address the bundled greeting to a named person.
spec:
  input:
    type: object
    required: [name, style]
    additionalProperties: false
    properties:
      name: {type: string, minLength: 1, maxLength: 80}
      style: {type: string, enum: [plain, excited]}
  output:
    type: object
    required: [message]
    additionalProperties: false
    properties:
      message: {type: string}
runtime:
  visible: true
  requires: {bashkit: shell}
  idempotency: idempotent
  limits: {wall_clock: 5s, calls: 4}
steps:
  - id: base
    kind: call
    tool: org.example.greeting.catalog.greet@1
    input: {}
  - id: format
    kind: bashkit
    script: scripts/format.sh
    input:
      line: "${{steps.base.message}}, ${{params.name}}"
      style: "${{params.style}}"
result: "${{steps.format}}"
YAML

cat > "$personalize/scripts/format.sh" <<'SH'
set -eu
printf '%s\n' "$FCS_INPUT_JSON" | jq -c '
  {message: (.line + (if .style == "excited" then "!" else "." end))}
'
SH

python3 scripts/package_pack.py "$logic_root" --refresh
"$FCS" pack lint "$logic_root" --allow-unsigned --format json > "$lab/personalize-lint.json"
"$FCS" tools show org.example.greeting.catalog.personalize --pack "$logic_root" --allow-unsigned
```

Follow one call with `{"name":"Ada","style":"excited"}`. FCS validates the input object, resolves `greet@1` to major version 1 and passes it an empty object. `base` receives `{"message":"Hello from FCS"}`. FCS constructs a new object containing `line` and `style` for the formatter. BashKit exposes that object as JSON in `FCS_INPUT_JSON`. The script prints one JSON object on stdout. FCS uses that value for `steps.format`, renders `result` and checks the declared output schema. This makes the output usable as the input of another tool.

## Exercise both branches and a rejected input

Run the block in the same shell. It creates a temporary CLI identity, binds it to the local operator role, and runs the modified unsigned source in development mode. BashKit supplies `jq` and the exercise makes no network requests. When qualifying this extended pack as a signed release, set the site approval's `ceiling` to `{bashkit: shell}` and pin the new inventory digest. The empty ceiling in the first-pack qualification is specific to the original, read-only greeting. [Testing signed releases](QUALIFY_A_PACK.md)

```sh
(
  set -eu
  umask 077
  export GREETING_LOGIC_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
  export FCS_BEARER_TOKEN="$GREETING_LOGIC_TOKEN"
  printf '%s\n' '[{"principal":"logic-author","token_env":"GREETING_LOGIC_TOKEN"}]' > "$lab/logic-identities.json"
  printf '%s\n' '{"apiVersion":"fcs.flexserv.tacc/v2","kind":"Policy","bindings":{"logic-author":"operator"}}' > "$lab/logic-policy.json"
  call_personalize() {
    TMPDIR="$lab" SCRATCH="$lab" OUTPUT_LOG_ROOT="$lab/logs" \
      "$FCS" call org.example.greeting.catalog.personalize "$1" \
      --format json --pack "$logic_root" --allow-unsigned \
      --identities "$lab/logic-identities.json" --policy "$lab/logic-policy.json" \
      --network-state "$lab/logic-network"
  }
  call_personalize '{"name":"Ada","style":"excited"}' > "$lab/excited.json"
  call_personalize '{"name":"Ada","style":"plain"}' > "$lab/plain.json"
  python3 - "$lab/excited.json" "$lab/plain.json" <<'PY'
import json, sys
from pathlib import Path
excited, plain = (json.loads(Path(p).read_text()) for p in sys.argv[1:])
assert excited == {"message": "Hello from FCS, Ada!"}, excited
assert plain == {"message": "Hello from FCS, Ada."}, plain
print(excited["message"], plain["message"], sep="\n")
PY
  if call_personalize '{"name":"Ada","style":"loud"}' > "$lab/invalid.log" 2>&1; then
    echo 'Expected the style enum to reject loud' >&2
    exit 1
  fi
  grep -F 'Tool input schema mismatch' "$lab/invalid.log"
)
```

Expect two printed greetings and a validation error for `loud`. If lint reports an inventory mismatch after editing the script, refresh the inventory again. A bad `greet` reference fails during pack loading. A missing or malformed script result fails in the formatter. An otherwise valid JSON value with a missing `message` fails the output contract.

## Decide how much logic to write

| What the tool must do | Body or step to use | Example to read |
| --- | --- | --- |
| Rename fields, concatenate scalars or pass validated JSON through | A sequence of `call` steps and a `result` mapping | [Four Additions composition](../../examples/arithmetic/four-additions/io/flexserv/tutorial/sum/sum_all/tool.yaml) |
| Branch on values, reshape a collection or perform bounded iteration | A `bashkit` step with a pack-owned script and declared callees | [Bounded iteration](../../examples/arithmetic/composition/io/flexserv/example/composite/arithmetic/workflows/iterate/tool.yaml) |
| Wrap an installed CLI or bundled executable | A `program` tool, or a `process` step inside a larger workflow | [Addition via bc](../../examples/arithmetic/composition/io/flexserv/example/composite/arithmetic/ops/add/tool.yaml) |
| Use an existing HTTP API or MCP server | A `rest` or `mcp` step using a named site connection | [REST addition](../../examples/arithmetic/four-additions/io/flexserv/tutorial/sum/add_mathjs/tool.yaml) · [MCP addition](../../examples/arithmetic/four-additions/io/flexserv/tutorial/sum/add_remote/tool.yaml) |
| Check asynchronous state until it becomes usable | A `poll` step around a bounded observation | [Tapis job states](../../packs/tapis/io/tapis/jobs/wait_state/tool.yaml) |
| Publish several instances with the same implementation | A load-time template and an instance with `config` | [Square instance](../../examples/arithmetic/composition/io/flexserv/example/composite/arithmetic/ops/square_template/tool.yaml) |

### Expressions and static composition

To publish a simpler personalized greeting, keep `base`, remove the `format` step, and change `result` to the mapping below. Remove `style` from the input properties and required list. The tool will take just `{"name":"Ada"}` and return `{"message":"Hello from FCS, Ada!"}`. A change to required inputs is an API change for callers of an existing release.

```yaml
result:
  message: "${{steps.base.message}}, ${{params.name}}!"
```

An entire expression such as `"${{steps.base}}"` preserves its JSON type, even inside YAML quotes. Within literal text a scalar renders as a string. Use `json(x)` to serialize an object or array into text, `default(params.name, "friend")` for an optional input, or the conversion functions `number`, `decimal`, `string` and `bool` where the interface requires a different representation. Declare even optional inputs in `spec.input.properties`. Use dots and indices to select nested values, such as `steps.list.body.files[0].path`. A leading `$${{` escapes a literal expression introducer. Substituted user data is rendered once.

A composite executes steps in order on one FCS member. Each `id` names an earlier result that later steps can read. Omitting `result` returns the last step's output. Write `input: "${{params}}"` only when the callee accepts the whole input object. Explicit field mappings let you deliberately expose fewer inputs and adapt a third-party output. Use a fixed `toolset.tool@major` in the caller’s namespace or the fully qualified ID. FCS resolves the graph, checks pins and cycles, and checks statically inferable schema and capability requirements when it loads the pack.

For a call-time choice among known implementations, keep the required pinned `tool` and add `select.value` plus a `select.cases` map. The map values are literal pinned tool references. Each possible callee enters the dependency graph. Make the selector a string enum and provide a case for every value. An unmatched value fails the call. Choose callees whose input and output contracts agree on the fields the workflow uses. [Tool field reference](YAML_REFERENCE.md#call-another-fcs-tool) · [Template expressions](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/docs/developer/TOOL_DEFINITION.md#templating)

### BashKit and child calls

Pack the script under the owning tool’s `scripts/` directory, point `script` at its relative path, and inventory its bytes. Treat `input` as an explicit interface to the script. The exercise passes two fields and encodes caller text as JSON throughout. Print the resulting value on stdout, once. The shipped Four Additions formatter uses `jq` to transform the entire input object into both a numeric sum and a breakdown. It works inside BashKit’s supported shell environment. Host executables that need installation or OS access belong in a governed program launch. [Four Additions script](../../examples/arithmetic/four-additions/io/flexserv/tutorial/sum/sum_all/scripts/total.sh)

Declare each script-callable tool in the BashKit step's `uses` map, for example `uses: {add: ops.add@1, subtract: ops.subtract@1}`. A script can call an alias directly or construct work for `fcs_parallel` and `fcs_map` using those aliases. The arithmetic batch example builds two JSON argument objects, passes them to `fcs_parallel --limit 2 --on-error fail_fast`, and reads the two results. Put upper bounds on array sizes, iteration counts, parallelism, `runtime.limits.calls` and wall time. If a task needs shared values or progress, use FCS step `save` and `progress` with the context contract. Pack-local script variables last for the step. [Parallel script](../../examples/arithmetic/composition/io/flexserv/example/composite/arithmetic/workflows/add_and_subtract/scripts/run.sh) · [Contexts](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/docs/developer/CONTEXTS.md)

The greeting needs no host files. A script that needs host input must declare its named file set in `runtime.requires.files` and request a `mounts` entry, for example `{from: '@upload_source', path: '${{params.source_dir}}', to: /source, mode: ro}`. Site policy approves the guest destination and access mode. Use `export_env` for explicit environment passed to a child call. BashKit scripts acquire these resources through the effective toolset and site grants. [BashKit mounts](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/docs/developer/TOOL_DEFINITION.md#bashkit)

### A program, a process step or a service

Here is the execution portion of the arithmetic `ops.add` tool. The executor resolves `bc` through the approved program set. `stdin` formats two validated numbers for `bc`. `output_parse` converts stdout into a number under `value`, giving `{"value":5}` for inputs `2` and `3`.

```yaml
runtime:
  requires: {exec: {'@programs': [bc]}}
  limits: {wall_clock: 5s}
program: bc
stdin: |
  (${{ decimal(params.a) }})+(${{ decimal(params.b) }})
output_parse: {from: stdout, format: number, into: value}
```

A top-level `program` is convenient when the whole job is one executable. A `kind: process` step takes a `launch` block and exposes parsed output to later steps. Keep the executable identifier fixed. Pass each argument as an argv element, choose `stdin` when the protocol accepts data, and declare the parser format and executable/file permissions. You can also ship an executable under the owning tool's `bin/` directory. FCS binds those bytes to the release inventory, and the site must provide its required sandbox and grants. A run-to-exit process waits for completion. For a long-lived service, follow the service workflow with `io.flexserv.base.proc.start` and `io.flexserv.base.proc.wait_ready` and retain its handle. [Process fixture](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/tests/fixtures/process-runner-pack/demo/runner/command/tool.yaml) · [Bundled-program qualification](../../scripts/qualify_bundled_program.py) · [Process runner and service lifecycle](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/docs/developer/PROCESS_RUNNER.md)

### REST, MCP and polling

For REST, put the literal connection name and request under `request`. The site binds that name to the destination, allowed operations, TLS and limits. The Four Additions REST tool declares `http: {"@mathjs": write}`, uses `method: POST` and `path: [v4]`, builds a JSON body with `{type: json, value: ...}`, requests `response: json` and converts `steps.eval.body.result` back to a number. Path segments are individually encoded. Tapis tools can instead use an approved operation ID, `caller: tapis` and `request.params`. For a credentialed operation, declare its secret alias in `runtime.requires.secrets` and reference it in the step’s `auth`. [Math.js REST example](../../examples/arithmetic/four-additions/io/flexserv/tutorial/sum/add_mathjs/tool.yaml) · [Tapis job inspection](../../packs/tapis/io/tapis/jobs/inspect/tool.yaml)

For MCP, use `kind: mcp` and `action: call`, then supply `request.connection`, `request.tool` and `request.arguments`. `action: list` discovers the remote catalog permitted by the connection. The arithmetic example selects `steps.remote.response.structuredContent.sum` for the remote tool’s structured numeric answer. Check the provider’s actual response contract before choosing this path. Model each external dependency and exercise its failure cases using an approved development connection. The arithmetic tutorial includes a local provider. [MCP addition](../../examples/arithmetic/four-additions/io/flexserv/tutorial/sum/add_remote/tool.yaml) · [Arithmetic provider and checks](../../examples/arithmetic/README.md)

When a remote operation returns a job ID, submit it once, then poll a read operation using that ID. Below is the polling body from the Tapis pack. `pointer` selects a field of each observation using JSON Pointer. The first matching observation ends the wait. With `return_last` the caller must inspect the last status, including failed and cancelled jobs and still-pending states. Choose `error` if reaching the limit must fail the workflow. Size the outer call's time and call budgets for the retry interval, per-attempt timeout and maximum attempts. Running a non-idempotent submission inside the loop can launch multiple jobs. [Complete wait tool](../../packs/tapis/io/tapis/jobs/wait_state/tool.yaml)

```yaml
- id: observe
  kind: poll
  step:
    kind: call
    tool: io.tapis.jobs.inspect_checked@2
    input: ${{params}}
  until:
    pointer: /status
    in: [RUNNING, FINISHED, CANCELLED, FAILED]
  interval: 5s
  max_attempts: 300
  attempt_timeout: 10s
  timeout: 1550s
  on_exhaustion: return_last
```

### Reuse at load time and across ranks

**Templates.** Put a template under the pack namespace’s `templates/` directory. It contains a `config_schema` and `body`. An instance at the tool’s real path declares its metadata, schemas, `template: square.yaml` and `config`. For example, the square template restricts `target` to `ops.square@1` with a JSON Schema `const` and inserts the instance’s value with `tool: {$config: /target}`. FCS resolves `$config` while loading the instance. The expanded tool then receives ordinary dependency, permission and schema checks. Call-time expressions such as `${{params}}` are evaluated when the published instance runs. [Template](../../examples/arithmetic/composition/io/flexserv/example/composite/arithmetic/templates/square.yaml) · [Instance](../../examples/arithmetic/composition/io/flexserv/example/composite/arithmetic/ops/square_template/tool.yaml)

**Native tools.** A built-in such as `io.tapis.ops.read_json` has its implementation in FCS. At the registered path a native overlay can set `runtime.visible`, `runtime.enabled` and narrowing `runtime.policy`. To adapt native behavior in a pack, give the wrapper its own name, call the native tool and transform its result as the greeting does. A new native handler or a schema change to a native tool requires an FCS implementation and a matching binary. [Native overlay loader rules](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/docs/developer/TOOL_DEFINITION.md#overlays-on-native-tools)

**Multiple FCS members.** The Gateway routes a tool with `runtime.distribute: all` to every member of the run. Define `roles` in priority order and write a predicate against call/member facts, such as `api: fcs.rank == 0`. An unmatched member skips execution. For a shared sequence use `only` or step-level `roles` overrides. For distinct procedures use a `by_role` map whose entries each carry `steps` and `result`. An optional `expect` declares cardinalities the Gateway checks before execution. Give every role a result compatible with the published output schema. The CPU-only rehearsal assigns rank zero to `api` and the remaining ranks to `worker`. It reports a plan and starts no service. [Distributed rehearsal](../../packs/vllm/io/flexserv/backend/vllm/deploy/dummy_roles/tool.yaml) · [Role facts and syntax](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/docs/developer/TOOL_DEFINITION.md#roles)

## Check a change at the boundary where it runs

A CLI schema error on the greeting occurs before its first step. A missing pinned callee during lint means the selected pack set cannot supply the graph. An HTTP denial at execution directs you to the connection, declared requirement and site grants. A blank UI after a successful tool call directs you to the published catalog, the view’s tool/field binding and discovery. Reproduce the tool call with its exact JSON input first, then verify the Gateway binding against its actual response. Finish by refreshing and signing the inventory, testing the approved ZIP and checking discovery with a normal caller. [Qualification](QUALIFY_A_PACK.md) · [Gateway UI](GATEWAY_UI.md)
