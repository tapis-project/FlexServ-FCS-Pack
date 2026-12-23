# Catalog format and ownership

Each root holds its namespace directory.

| Pack root | Namespace directory | Pack id |
| --- | --- | --- |
| `packs/model` | `io/flexserv/model/` | `io.flexserv.model` |
| `packs/tapis` | `io/tapis/` | `io.tapis` |
| `packs/vllm` | `io/flexserv/backend/vllm/` | `io.flexserv.backend.vllm` |
| `packs/sglang` | `io/flexserv/backend/sglang/` | `io.flexserv.backend.sglang` |
| `packs/workbench-cluster` | `io/flexserv/ui/cluster/` | `io.flexserv.ui.cluster` |
| `packs/workbench-inference` | `io/flexserv/ui/inference/` | `io.flexserv.ui.inference` |
| `packs/workbench-tools` | `io/flexserv/ui/tools/` | `io.flexserv.ui.tools` |

Every `tool.yaml` and `toolset.yaml` uses `apiVersion: fcs.flexserv.tacc/v2`.
The tree is the index: ids come from paths alone.

## Layout

Toolsets sit exactly one directory below the namespace directory. Tools sit
exactly one directory below a toolset. There is no deeper nesting.

| Thing | Id formed from | Example |
| --- | --- | --- |
| Toolset | The directory holding `toolset.yaml` | `packs/tapis/io/tapis/jobs_outputs/` is `io.tapis.jobs_outputs` |
| Tool | The directory holding `tool.yaml` | `packs/tapis/io/tapis/jobs_outputs/list/` is `io.tapis.jobs_outputs.list` |

Segments are lowercase `[a-z0-9_]`. A `name` field in a definition is rejected.
Tool skills live at `<toolset>/<tool>/skills/<name>/SKILL.md`. Namespace and toolset skills use `.skills/<name>/SKILL.md` under their respective owner. Give the skill the same frontmatter name as its directory. To publish a workflow, put `workflow.yaml` next to the prose, name it in `metadata["fcs.workflow"]` and declare its supported modes in `metadata["fcs.modes"]`. The [FCS workflow schema](../../../FlexServ-FCS/schemas/fcs-workflow.v2.schema.json) describes call and choice steps. Skill calls are limited to their owner’s scope. For example, the skill at `deploy/execute/skills/deployment-execute/SKILL.md` describes `io.flexserv.backend.vllm.deploy.execute` alone. Put a workflow that spans toolsets in a namespace skill. The vLLM namespace uses visible namespace wrappers to reach top-level host and process tools. Read-only data a tool reads lives in its `conf/` directory. The full
syntax is the [FCS pack format](../../../FlexServ-FCS/docs/developer/PACK_FORMAT.md),
[tool definitions](../../../FlexServ-FCS/docs/developer/TOOL_DEFINITION.md) and
[toolset definitions](../../../FlexServ-FCS/docs/developer/TOOLSET_DEFINITION.md).

## Definition rules

- Each tool versions its own contract. Calls select the tool's major version, for
  example `io.tapis.responses.require_success@2` or `io.flexserv.backend.vllm.deploy.start_rank@2`.
- Tools that create or submit set `idempotency: at_most_once`.
- Tapis prefix readers declare `@tapis: read`. The mutating GETs `pods.start` and `pods.stop` declare `@tapis: write` and `at_most_once`. Classify each operation by its effect.
- Each toolset declares `uses_sets` and a `runtime.requires` ceiling. The ceiling
  is `{}` when its tools need nothing.
- A secret enters a request body through `auth`, not the plain body.
  `io.tapis.systems_credentials.register` sets `auth.body` to
  `{/privateKey: ${{secret.private_key}}}`, with
  `runtime.requires.secrets.private_key: ${{params.private_key_ref}}`. The
  `private_key_ref` input is the runtime secret handle that key-pair generation
  returns.

A pack may define a composite (`steps`), a confined program, an instance of a namespace template, or a narrowing overlay on a native tool. Optional toolset and tool policy fragments only narrow inherited policy. Represent process arguments and JSON options as structured values. Place bundled executables in `bin/`, architecture-specific libraries in `lib/`, scripts in `scripts/` and read-only data in `conf/`. The process sees the verified tool directory at `/fcs/tool`. [Definitions, templates and composition (§§4–9)](../FCS-DESIGN-V2.md)

For BashKit steps, the agreed defaults are 64 MiB total filesystem storage, 16 MiB per file, 10,000 files and 64 MiB memory. Policy may lower those limits. BashKit HTTP uses the admitted HTTP capability. For long-running work and cancellation, call the published MCP controls and preserve `{rank, epoch, id}` handles. Signed terminal WebSocket, log-stream and service-relay transport remain available for their respective streams. [Skills, admission and sandboxing (§§10, 17–20)](../FCS-DESIGN-V2.md)

For workflow inputs, publish the types and required fields of the consuming
tool. The deployment workflow’s `allocations` array feeds `plan.resources`,
which pairs its records in rank order with the `members` of the
`deploy.observe_rank` result. `deploy.observe_rank` and `deploy.start_rank`
declare `distribute: all`: the Gateway sends the same call to every rank and returns
`{call_id, status, summary, members}`, with one row per rank holding
`{rank, node, role, status}` and the member’s `output` or `error`. No rank
coordinates the others.
`runtime.completion` says when the call across ranks has succeeded: `all`
(default, any rank that does not succeed fails the call), `best_effort` (the
call is `partial` when some ranks succeed and fails when none does) or
`{quorum: k}` (`partial` when at least `k` succeed). Ranks that match no role
are `skipped` and not counted. Declare it only when it is not `all`.
`deploy.start_rank` takes `targets`, a list of `{ranks, input}`, and each rank
reads its own part with `io.flexserv.base.data.for_rank@2`. Each member’s `output` reuses the
published output schema of `io.flexserv.base.proc.start`. Its process handle identifies the
process on that rank. Passing rank zero’s handle,
`members[0].output.handle`, to `deploy.wait_ready` starts a separate task. FAE waits for the terminal task
report before using the readiness output. Log collection through top-level
`io.flexserv.base.proc.logs` needs a separately authorized FAE call outside this skill’s scope.
[Workflow and call examples](../user_guide/VLLM.md)

## Release namespaces

The catalog test compares the release trees against [`tests/catalog-tools.txt`](../../tests/catalog-tools.txt).

| Namespace | Toolsets | Release |
| --- | --- | --- |
| `io.flexserv.model` | `catalog`, `hf_hub`, `models`, `pools` | `model-pack.vsix` |
| `io.tapis` | `access`, `access_credentials`, `apps`, `artifacts`, `context`, `files`, `flexserv`, `jobs`, `jobs_outputs`, `paths`, `pods`, `responses`, `ssh_authorized_keys`, `ssh_keypair`, `ssh_target`, `systems`, `systems_credentials`, `workflows` | `tapis-pack.zip` |
| `io.flexserv.backend.vllm` | `deploy`, `recipes` | `vllm-pack.zip` |
| `io.flexserv.backend.sglang` | `recipes` | `sglang-pack.zip` |

The model catalog serves engine references from its own pack. Each engine pack
supplies the corresponding recipe detail in its own namespace.

Read-only data:

- The model pack's catalog config and generated discovery index live under
  `packs/model/io/flexserv/model/catalog/conf/`.
- Parsed vLLM and SGLang records live under their respective engine
  namespace's `recipes/conf/recipes.json`. Both files have one format, described
  under [Recipe file format](#recipe-file-format).
- The vLLM recipe catalog: `packs/vllm/io/flexserv/backend/vllm/deploy/recipe_resolve/conf/`
  (`catalog.json`, `recipe.schema.json`).
- The generated vLLM recipe index: `packs/vllm/io/flexserv/backend/vllm/deploy/recipe_index/conf/`
  (`hardware.json`, `vllm/index.json`, `vllm/models/<org>/<model>.json`).
- The Tapis FlexServ app and job templates: `packs/tapis/io/tapis/flexserv/prepare/conf/`.

## Native dependencies

Composite tools call native tools from the FCS binary. Native tools are not
duplicated as pack scripts.

| Native | Used by |
| --- | --- |
| `io.tapis.ops.*` (invisible) | Credential scanning, pack JSON reads, SSH key and target handling, workspaces, relative paths, upload artifacts (`io.tapis.artifacts.*`), the tenant base URL (`io.tapis.context.base_url`) |
| `io.flexserv.model.assets.query` (invisible) | Catalog and engine recipe reads bound to the immediate caller's verified pack |
| `io.flexserv.model.hf_ops.*`, `io.flexserv.model.pool_ops.*` (invisible) | Scoped artifact download, verification and pool copies |
| `io.flexserv.backend.vllm.ops.*` (invisible) | Reviewed deployment tools and the profile-based model transfer |
| `io.flexserv.base.host.info`, `io.flexserv.base.host.metrics`, `io.flexserv.base.proc.start`, `io.flexserv.base.proc.wait_ready` | The vLLM namespace wrappers for rank observation, launch and readiness |

The Tapis credential wrapper is the hidden
`io.tapis.access_credentials.scan_to_secret`, backed by `io.tapis.ops.scan_to_secret`.

## Integrity

Each namespace directory holds `pack.yaml`. This excerpt shows one entry from the [Tapis inventory](../../packs/tapis/io/tapis/pack.yaml). The release includes every payload entry.

```yaml
apiVersion: fcs.flexserv.tacc/v2
kind: Pack
id: io.tapis
version: 1.0.0
publisher: TACC
files:
  "access/check/tool.yaml": 187621bb46356f796fe50daed233189bcf9275861e8f60b2c6664931c79fd923
```

`id` is the dotted path of the namespace directory. `files` lists the SHA-256 of
every payload file except `pack.yaml` and `pack.sig`. The pack digest is the SHA-256
of the `pack.yaml` bytes and appears in the site's approval record.

The packager rejects links, non-regular entries, files outside the namespace
directory, nested toolsets, a stale `pack.yaml` and tool or toolset definitions with another
`apiVersion`. It writes deterministic ZIP bytes with a whole-archive `.sha256`
sidecar. Tag releases also include a raw 64-byte Ed25519 signature over the inventory.

See [maintenance](MAINTENANCE.md) for changes and
[loading and trust](../user_guide/LOADING.md) for approved deployment pins.

## Recipe file format

`recipes/conf/recipes.json` of the vLLM and the SGLang pack share one format
(`schema_version` 2), so one reader handles both. A field an upstream does not
state is left out; no value is invented to fill it.

```json
{
  "schema_version": 2,
  "engine": "vllm",
  "source": { "commit": "<40 hex>" },
  "models": { "<owner/model>": { "recipes": [ { "...": "a recipe" } ] } }
}
```

`source` always has `commit`. Its other fields describe how that engine's
upstream was read and differ between the two.

A recipe:

| Field | Always | Meaning |
| --- | --- | --- |
| `source` | yes | File in the upstream repository that defines the recipe |
| `pages` | yes | Documentation pages that present it; empty when there are none |
| `variants` | yes | The model repositories the recipe serves |
| `auxiliary` | no | Models the recipe needs besides a variant: `{ "model_id", "role" }` with role `draft_model` (speculative decoding) or `lora_adapter`. Collected from the options |
| `options` | yes | The reviewed launch flags it states |
| `label` | no | Display name |
| `tasks` | no | Task names the upstream assigns |
| `default_model_id` | no | The repository the recipe serves when no variant is chosen |
| `supplementary` | no | `true` when the source only adds to another recipe |

A variant:

| Field | Always | Meaning |
| --- | --- | --- |
| `model_id` | yes | Hugging Face repository |
| `id` | no | The key or selector value the upstream uses for this variant |
| `label` | no | Display name |
| `precision` | no | Weight precision such as `fp8` |
| `supported_hardware` | no | Hardware the upstream limits it to |
| `min_engine_version` | no | Oldest engine release that runs it |
| `evidence` | no | Where the upstream names it: `source`, `line`, `derived`, `reviewed_template` |

An option:

| Field | Always | Meaning |
| --- | --- | --- |
| `features` | yes | Flags by kind: `tool_calling`, `reasoning`, `speculative_decoding`, `lora`. Each entry is `{ "flag", "values" }` |
| `conditions` | no | When it applies: `variants`, `hardware` and similar upstream fields, or `expression` for a condition the upstream writes as code |
| `evidence` | no | Where the upstream states it: `field` (a path inside `source`), or `lines` with an optional `source` file |
| `effect` | no | `remove` when the flags are taken away rather than added |
| `draft_model_ids` | no | Draft model repositories the flags name |
| `lora_adapters` | no | Adapter repositories the flags name |

## NativeShell workbench files

For a [NativeShell tab](WRITING_A_PACK_UI.md), put `.skills/gateway-ui/SKILL.md` and `.skills/gateway-ui/workbench.json` beside the toolsets under the namespace. Refresh the ordinary `files` inventory. Ship the signed pack ZIP. The connected Web app draws these documents and does not execute extension scripts.

## A pack as a VS Code extension package

This section documents the legacy archive format for maintainers. It also applies to existing release ZIPs with the VSIX layout. Keep required signature and scan checks in place.

A pack may be shipped as a `.vsix`, the package format of VS Code extensions,
so that one file carries the pack's tools for FCS and its UI for the legacy
VS Code workbench.
A `.vsix` is a ZIP archive.

```
<publisher>.<name>-<version>.vsix
├── extension.vsixmanifest            packaging metadata
├── [Content_Types].xml               packaging metadata
└── extension/
    ├── package.json                  the extension manifest the workbench reads
    ├── extension.js                  the extension's script
    ├── webview/                      its pages, as ES modules (optional)
    │   └── main.js ...
    ├── ...                           icons and other files the extension shows
    └── fcs/                          the pack, exactly as described above
        └── io/flexserv/model/
            ├── pack.yaml
            ├── pack.sig
            └── <toolset>/toolset.yaml ...
```

Rules:

- Everything under `extension/fcs/` is the pack. Its layout, `pack.yaml` and
  `pack.sig` are unchanged, and FCS loads it as it loads any pack.
- Every other file under `extension/` belongs to the extension. `pack.yaml`
  lists each of them under `ui`, keyed by its path relative to `extension/`,
  with its SHA-256. A file that is not listed, a listed file that is missing,
  or a digest that differs makes the package invalid. The publisher's
  signature over `pack.yaml` therefore covers the extension as well as the tools.
- `extension.vsixmanifest` and `[Content_Types].xml` are the only files allowed
  outside `extension/`. They are packaging metadata: nothing serves or runs
  them, and they are not listed.
- The extension id is `<publisher>.<name>` and allows only letters, digits and
  hyphens, so it cannot be the reverse-domain namespace. The namespace stays
  the directory path under `fcs/` and the `id` in `pack.yaml`.
- `ui` is checked when the pack is read from a `.vsix`. A pack read from a
  directory or a plain ZIP has no extension files to check it against.

The extension is named after the pack: its `name` is the pack id with each `.`
replaced by `-` (`io-flexserv-model`). Every view, command and other id it
contributes starts with the pack id and a dot (`io.flexserv.model.catalog`),
except a view container, whose id VS Code allows no dots in: it starts with the
hyphenated id and a `-` (`edu-example-network-box`). Its script is a `browser`
entry, it lists `flexserv.core` under `extensionDependencies`, and it names its
pack under `flexserv`, with nothing else there:

```json
"flexserv": { "pack": "io.flexserv.model" }
```

The Gateway refuses to publish an extension that breaks one of these rules.

The model pack's page files (`webview/`) are written from their source in the
FlexServ repository by `newui/scripts/pack-webview.mjs` there, because the
Gateway's own page shows the same components; each file says so in its first
line.

```yaml
apiVersion: fcs.flexserv.tacc/v2
kind: Pack
id: io.flexserv.model
version: 1.2.0
publisher: TACC
files:
  "catalog/toolset.yaml": 9f2c...
ui:
  "package.json": 41ab...
  "extension.js": c07d...
  "webview/main.js": 7be0...
```

`scripts/package_pack.py` builds such a package when the pack has an extension
folder: `extensions/<pack id>/` by default, or the folder `--extension` names.


## Portable pack settings

Define defaults once in an optional `settings.yaml` next to `pack.yaml`. Its top-level sections are `variables`, `resources`, `connections` and `policies`. Use any subset. Refer to a site value such as `${site.variables.flexserv_user_resource_dir}/models` in a setting. Keep site paths and credentials out of the pack.

The model pack exposes `policies.downloads.max_calls`. Its download tool uses `${settings.policies.downloads.max_calls}` for the runtime limit. The entire reference keeps the integer type. Overrides require the full pack ID, path and original value type. Direct edits to tool definitions through site overrides have no effect.

After changing a setting, run `python3 scripts/package_pack.py packs/model --refresh` and then `python3 scripts/package_pack.py packs/model`. Review the inventory change and sign through the release workflow. The signature covers the file through its inventory hash. Changing a site override needs no pack rebuild. See [Loading](../user_guide/LOADING.md).
