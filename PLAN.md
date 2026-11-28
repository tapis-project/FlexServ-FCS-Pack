# Pack v1 and the two namespaces (2026-11-27)

Goal (user): the catalog follows the FCS v2 design's v1 pack format; one set of
vLLM tools, under `edu.utexas.tacc.deployment.vllm`; Tapis REST tools under
`io.tapis.*`; every other tool removed. The FCS side of the same change is in
[FlexServ-FCS PLAN.md](../FlexServ-FCS/PLAN.md), "Catalog consolidation".

1. Back up the repository, including uncommitted work, outside it. Done:
   `fcs-pack-before-goal2.tgz` in the session scratchpad.
2. Convert `pack/` from v1alpha3 to v1 with the phase-1 converter: ids from paths,
   `${{ }}` templates, calls by major version, `extends` as a `$ref` plus one
   passthrough step. Renamed: `edu.utexas.tacc.flexserv.deployment.vllm` to
   `edu.utexas.tacc.deployment.vllm`, `io.flexserv.models` to
   `edu.utexas.tacc.deployment.vllm.models`, `io.flexserv.{ssh,paths}` to
   `io.tapis.{ssh,paths}`. Removed: `io.flexserv.vllm`, `io.flexserv.deployments`,
   the arithmetic example and the generators of the removed sets
   (`build_vllm_v2_pack.py`, `build_deployment_framework_pack.py`,
   `build_arithmetic_pack.py`, `vllm_recipe_catalog.py` and its test).
   Proof: the Tapis output equals FCS's load-tested v1 copy except for the renamed
   ids; `tests/catalog-tools.txt` lists the 69 tools, all in the two namespaces.
3. Packaging and split for v1: two release packs, `tapis-pack.zip` and
   `vllm-pack.zip`, one per namespace. Proof: the 16 Pack tests pass.
4. Load with FCS once its natives carry the new ids. Proof: `--check-pack` on
   `pack/` and on each split ZIP alone. Done: 69, 58 and 11 tools (72 and 61 after the
   `io.tapis.artifacts.{put,read,delete}` wrappers: a Tapis upload's file can come from
   inline bytes again, proved by FCS's auth_rust_http). FCS's
   `tapis_workflow_http` and `deployment_framework_http_smoke` suites pass against
   `pack/`. Two changes came out of running them: the recipe catalog that `recipe_resolve`
   reads lived in the removed v2 toolset, so it moved to
   `edu/utexas/tacc/deployment/vllm/catalog/` and `vllm_recipe_catalog.py` (restored, with
   its test) gained `project`, which reproduces the shipped bytes; and `prepare` had no
   result tool of its own, so `models.{status,result,cancel}` became
   `edu.utexas.tacc.deployment.vllm.tasks.*`, serving both long-running tools.
5. Docs. Proof: no removed id or format in the docs, and links resolve.

`tools/edu.utexas.tacc.deployment.vllm.recipes/` (renamed from
`tools/io.flexserv.recipes/`) is the recipe-index proposal; it holds no tool yet.
