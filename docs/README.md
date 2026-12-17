# FlexServ-FCS-Pack documentation

This repository owns the release catalog loaded by `fcs serve`.
Each release has its own source root under [packs](../packs) and uses the pack format `fcs.flexserv.tacc/v2`. Loading registers definitions. Tool execution uses the caller's grants.

For developers and coding agents, [The FCS Pack Author's Handbook](developer/PACK_AUTHORING.md) walks through authoring a tool, publishing a runtime skill, building a [NativeShell UI](developer/WRITING_A_PACK_UI.md) and qualifying the signed ZIP.

- [User guide](user_guide/README.md): select, verify and load the packs; use the
  Tapis, model inventory and download, engine recipe browsing and vLLM deployment tools.
- [Developer guide](developer/README.md): change definitions, refresh inventories
  and publish release assets.

## Design reference

The [complete v2 design](FCS-DESIGN-V2.md) preserves all 26 sections, including the examples and open questions. Use §§3–10 to author and compose tools, §§14–16 to release and validate a pack, §§17–20 for signed admission and execution, and §§21–22 for model workflows. §§23–25 define the implementation, migration and acceptance criteria. The public YAML API identifier remains `fcs.flexserv.tacc/v2`.

Start with [loading and trust](user_guide/LOADING.md). Runtime implementation and
host configuration are documented by [FlexServ-FCS](../../FlexServ-FCS/docs/README.md).
