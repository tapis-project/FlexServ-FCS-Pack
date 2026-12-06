# FlexServ-FCS-Pack documentation

This repository owns the release catalog loaded by `fcs serve`.
Definitions live under `packs/model`, `packs/vllm`, `packs/sglang` and `packs/tapis` in the pack format (`apiVersion: fcs.flexserv.tacc/v1`);
loading them does not run their workflows or grant host authority.

- [User guide](user_guide/README.md): select, verify and load the packs; use the
  Tapis, model inventory and download, engine recipe browsing and vLLM deployment tools.
- [Developer guide](developer/README.md): change definitions, refresh inventories
  and publish release assets.

## Design reference

The [complete v2 design](FCS-DESIGN-V2.md) preserves all 26 sections, including the examples and open questions. Use §§3–10 to author and compose tools, §§14–16 to release and validate a pack, §§17–20 for signed admission and execution, and §§21–22 for model workflows. §§23–25 define the implementation, migration and acceptance criteria. The public YAML API identifier remains `fcs.flexserv.tacc/v1`.

Start with [loading and trust](user_guide/LOADING.md). Runtime implementation and
host configuration are documented by [FlexServ-FCS](../../FlexServ-FCS/docs/README.md).
