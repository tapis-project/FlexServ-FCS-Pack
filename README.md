# FlexServ Capability Pack

This repository publishes signed packs for the FlexServ Capability Server (`fcs`). A site can pin fundamental packs at startup and hot-load approved optional packs into a running job.

**New pack authors:** follow [The FCS Pack Author's Handbook](docs/developer/PACK_AUTHORING.md) from an empty directory to a signed tool, agent workflow and clickable [NativeShell tab](docs/developer/WRITING_A_PACK_UI.md). It includes the YAML field reference, the Workbench component catalog, a [network tutorial](docs/developer/TUTORIAL_NETWORK_VIEW.md) and five [coding-agent skills](.agents/skills).

| Pack root | Namespace | Release | Capabilities |
| --- | --- | --- | --- |
| `packs/model` | `io.flexserv.model` | `model-pack.zip` | Model catalog, engine coverage and shared model management. |
| `packs/vllm` | `io.flexserv.backend.vllm` | `vllm-pack.zip` | Parsed vLLM recipes, deployment, and rank observation, launch and readiness. |
| `packs/sglang` | `io.flexserv.backend.sglang` | `sglang-pack.zip` | Read-only browsing of parsed SGLang cookbook recipes. |
| `packs/tapis` | `io.tapis` | `tapis-pack.zip` | Tenant-scoped REST calls, SSH credential setup, generic Tapis provisioning and FlexServ job submission. |
| `packs/workbench-cluster` | `io.flexserv.ui.cluster` | `workbench-cluster-pack.zip` | Cluster navigation, rank metrics and terminal sessions. |
| `packs/workbench-inference` | `io.flexserv.ui.inference` | `workbench-inference-pack.zip` | Backend management, chat, API Console and benchmark results. |
| `packs/workbench-tools` | `io.flexserv.ui.tools` | `workbench-tools-pack.zip` | Tool Playground and tool-call messages. |

The model pack publishes the `download-model` workflow skill. The vLLM pack publishes `deploy-vllm`. FAE reads each workflow resource and calls the tools in its owning namespace. Loading a pack registers its definitions. Execution requires the corresponding site grants.

The v2 architecture uses `apiVersion: fcs.flexserv.tacc/v2` for pack definitions. FCS dispatches the verified definitions directly. The complete design, including examples, protocol contracts, migration and acceptance criteria, is available in this repository. [FCS v2 design](docs/FCS-DESIGN-V2.md)

Start with the [documentation index](docs/README.md), the
[user guide](docs/user_guide/README.md) or the [developer guide](docs/developer/README.md).

Use the [arithmetic tutorial](examples/arithmetic/README.md) to build and run a
complete pack with ordered calls, parallel work, a skill workflow, and site and
job policy examples.
Use the [Tapis upload tutorial](examples/tapis-upload/README.md) to follow a
rank-local Markdown generator, a BashKit search over two filtered mounts,
embedded Python formatting, native filesystem calls, and a multipart upload
with a vault token.

## Check the catalog

From this repository root:

```sh
FCS_BIN="$PWD/../FlexServ-FCS/target/debug"
python3 scripts/qualify_packs.py --fcs "$FCS_BIN/fcs"
python3 -m unittest discover -s tests -p '*.py'
```

`scripts/release_packs.py` packages each root into its release ZIP. See
[maintenance](docs/developer/MAINTENANCE.md) and
[release publication](docs/developer/RELEASES.md).

Native implementations for Tapis helpers, the reviewed deployment engine, HF and recipe access, planning, host observation, processes and task controls ship in FCS. Check the available tools and their contracts against the installed binary and site policy. [FCS documentation](../FlexServ-FCS/docs/README.md)
