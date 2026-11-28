# Catalog format and ownership

`pack/` is one v1 pack: a directory tree of toolsets and tools, plus
`checksums.sha256`. Every `tool.yaml` and `toolset.yaml` uses
`apiVersion: fcs.flexserv.tacc/v1`. The tree is the index: there is no manifest,
and ids come from paths alone.

| Thing | Id formed from | Example |
| --- | --- | --- |
| Toolset | The directory holding `toolset.yaml` | `pack/io/tapis/jobs/` is `io.tapis.jobs` |
| Tool | The directory holding `tool.yaml` | `pack/io/tapis/jobs/submit/` is `io.tapis.jobs.submit` |

Segments are lowercase `[a-z0-9_]`. A `name` field in a definition is rejected.
Tools call each other by major version (`io.tapis.jobs.inspect@1`). The full
syntax is the [FCS pack format](../../../FlexServ-FCS/docs/developer/PACK_FORMAT.md),
[tool definitions](../../../FlexServ-FCS/docs/developer/TOOL_DEFINITION.md) and
[toolset definitions](../../../FlexServ-FCS/docs/developer/TOOLSET_DEFINITION.md).

## The two namespaces

The catalog holds 72 tools (listed in [`tests/catalog-tools.txt`](../../tests/catalog-tools.txt))
in exactly two namespaces. A test fails if a tool appears anywhere else.

| Namespace | Toolsets | Tools | Release |
| --- | --- | --- | --- |
| `io.tapis` | `access`, `apps`, `artifacts`, `context`, `files`, `flexserv`, `jobs`, `paths`, `pods`, `responses`, `ssh`, `systems`, `workflows` and their sub-toolsets | 61 | `tapis-pack.zip` |
| `edu.utexas.tacc.deployment.vllm` | the toolset itself (7 tools), `models` (`download`) and `tasks` (`status`, `result`, `cancel`) | 11 | `vllm-pack.zip` |

Neither namespace calls the other, so each release pack loads alone.

## Native dependencies

Composite tools call native tools from the FCS binary. Native tools are not
duplicated as pack scripts.

| Native | Used by |
| --- | --- |
| `io.tapis.ops.*` (invisible) | Credential scanning, pack JSON reads, SSH key and target handling, workspaces, relative paths, upload artifacts (`io.tapis.artifacts.*`) |
| `edu.utexas.tacc.deployment.vllm.ops.*` (invisible) | Every vLLM and model tool: the reviewed deployment engine and the collective Hugging Face transfer |
| `task.{status, result, cancel}` | The Tapis `workflows` and the vLLM `tasks` status, result and cancel tools |

The Tapis credential wrapper is the hidden
`io.tapis.access.credentials.scan_to_secret`, backed by `io.tapis.ops.scan_to_secret`.

## Integrity

`checksums.sha256` covers every regular file except itself. ZIPs hold the
namespace tree and `checksums.sha256` at their root. The packager rejects links,
non-regular entries, stale inventories and any v1alpha3 file, and writes
deterministic ZIP bytes with a whole-archive digest sidecar.

See [maintenance](MAINTENANCE.md) for changes and
[loading and trust](../user_guide/LOADING.md) for approved deployment pins.
