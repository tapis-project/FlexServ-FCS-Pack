# Developer guide

See [Pack signing and verification](PACK_SIGNING.md) for diagrams of key ownership, manifest signing and FCS admission.

Start with [The FCS Pack Author's Handbook](PACK_AUTHORING.md) for the complete course. Build and qualify a pack from scratch, look up [toolset and tool fields](YAML_REFERENCE.md), or [write a pack's UI](WRITING_A_PACK_UI.md) for the workbench.

The [complete design](../FCS-DESIGN-V2.md) specifies authoring (§§4–10), native implementations (§13), release and validation (§§14–15), policy and transport (§§16–20), and migration and acceptance (§§23–25). Its examples use the same YAML API identifier as the shipped packs.

Commands run from the FlexServ-FCS-Pack repository root unless stated otherwise.

| Guide | Purpose |
| --- | --- |
| [Declarative gateway views](GATEWAY_UI.md) | Publish a signed four-tab workbench description with navigation and tool actions. |
| [Catalog format](FORMAT.md) | Layout, path-derived IDs, shipped namespaces and their native dependencies. |
| [Arithmetic tutorial](../../examples/arithmetic/README.md) | Build example packs with ordered and parallel calls, templates, skills and narrowing policy. |
| [Tapis upload tutorial](../../examples/tapis-upload/README.md) | Pass structured output between BashKit, native filesystem tools and an existing Tapis upload tool. |
| [Maintenance and validation](MAINTENANCE.md) | Change definitions, refresh inventories and check assets. |
| [Release publication](RELEASES.md) | Build and verify the versioned release assets. |
| [Writing a pack's UI](WRITING_A_PACK_UI.md) | Build, validate and test a NativeShell document and migrate an old extension. |
| [Tutorial: a network view of the cluster](TUTORIAL_NETWORK_VIEW.md) | Package the existing network tools with two NativeShell actions and verify the ZIP. |
| [Security rules for a pack's extension](EXTENSION_SECURITY.md) | Legacy VSIX releases only. What an extension may do, and the scan that checks it before signing. |
| [Recipe browser projection](../../tools/io.flexserv.backend.vllm.recipes/PLANNING.md) | Build and verify the vLLM model and hardware indexes. |

The [user guide](../user_guide/README.md) covers loading and operation. Tool
implementation details are in the [FCS developer guide](https://github.com/tapis-project/FlexServ-FCS/blob/feature/vscode_ui/docs/developer/README.md).
