# FlexServ-FCS-Pack documentation

This repository owns the release catalog loaded by `flexserv-capability-server`.
Definitions live in `pack/` in the v1 pack format (`apiVersion: fcs.flexserv.tacc/v1`);
loading them does not run their workflows or grant host authority.

- [User guide](user_guide/README.md): select, verify and load the packs; use the
  Tapis, model download and vLLM deployment tools.
- [Developer guide](developer/README.md): change definitions, refresh inventories
  and publish release assets.

Start with [loading and trust](user_guide/LOADING.md). Runtime implementation and
host configuration are documented by [FlexServ-FCS](../../FlexServ-FCS/docs/README.md).
