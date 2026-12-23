# FlexServ Capability Pack

This repository publishes signed packs for the FlexServ Capability Server (`fcs`). Each release works across sites. An administrator configures the site in
`<Site>_site.yaml` and can adjust declared defaults for any number of packs in
one optional `<Site>_override.yaml`. Keep both files outside the release.

Gateway and FCS keep the configuration they loaded at startup. A running job
can add a signed pack with a new ID under its existing approval rules. Use **Packs** in
FlexServ-UI to [reload or withdraw a pack added during the job](docs/user_guide/LOADING.md).
Startup pins stay fixed. See [site approval](docs/developer/PACK_SIGNING.md#approve-a-release)
and [pack settings](docs/developer/FORMAT.md#portable-pack-settings).

**New pack authors:** follow [The FCS Pack Author's Handbook](docs/developer/PACK_AUTHORING.md) from an empty directory to a signed tool, agent workflow and clickable [NativeShell tab](docs/developer/WRITING_A_PACK_UI.md). It includes the YAML field reference, the Workbench component catalog, a [network tutorial](docs/developer/TUTORIAL_NETWORK_VIEW.md) and four [coding-agent skills](.agents/skills).

| Pack root | Namespace | Release | Capabilities |
| --- | --- | --- | --- |
| `packs/model` | `io.flexserv.model` | `model-pack.zip` | Model catalog, engine coverage and shared model management. |
| `packs/vllm` | `io.flexserv.backend.vllm` | `vllm-pack.zip` | Parsed vLLM recipes, deployment, and rank observation, launch and readiness. |
| `packs/sglang` | `io.flexserv.backend.sglang` | `sglang-pack.zip` | Read-only browsing of parsed SGLang cookbook recipes. |
| `packs/tapis` | `io.tapis` | `tapis-pack.zip` | Tenant-scoped REST calls, SSH credential setup, generic Tapis provisioning and FlexServ job submission. |
| `packs/workbench-cluster` | `io.flexserv.ui.cluster` | `workbench-cluster-pack.zip` | Cluster navigation, rank metrics and terminal sessions. |
| `packs/workbench-inference` | `io.flexserv.ui.inference` | `workbench-inference-pack.zip` | Backend management, chat, API Console and benchmark results. |
| `packs/workbench-tools` | `io.flexserv.ui.tools` | `workbench-tools-pack.zip` | Tool Playground and tool-call messages. |

Every official release ZIP contains the pack namespace at its root. A pack can include a NativeShell document in `.skills/gateway-ui/`. The signed inventory covers the document and its skill. Once the Gateway confirms installation, use **Refresh discovery** in FlexServ-UI to open the available tabs. See [loading and verification](docs/user_guide/LOADING.md).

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

Run the unit tests from this checkout. For release qualification supply
a plain FCS binary and a separate binary built with `--features arithmetic-tutorials`.

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
python3 scripts/qualify_packs.py --fcs "$FCS" --tutorial-fcs "$TUTORIAL_FCS"
```

`scripts/release_packs.py` packages each root into its release ZIP. See
[maintenance](docs/developer/MAINTENANCE.md) and
[release publication](docs/developer/RELEASES.md).

Native implementations for Tapis helpers, the reviewed deployment engine, HF and recipe access, planning, host observation, processes and task controls ship in FCS. Check the available tools and their contracts against the installed binary and site policy. [FCS documentation](../FlexServ-FCS/docs/README.md)
