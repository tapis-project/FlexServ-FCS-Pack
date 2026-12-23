---
name: fcs-pack-author
description: Create or extend an FCS pack namespace, toolset, or tool, including contracts, custom steps, dependencies and pack inventories.
---

## Inputs

Identify the target FCS build, pack source root, namespace, intended callers, input example, expected output and any effects on files, networks or processes. For a new author start with the [first-pack lab](../../../docs/developer/FIRST_PACK.md). Run commands from the Pack repository root.

## Procedure

1. Locate `pack.yaml` and derive the published tool name from its namespace and directories. For a new pack create `<root>/<namespace path>/<set>/<tool>/` and its three definitions. Give a new public contract meaningful input and output schemas. Match the tool's user-facing description to its behavior.
2. Compare the required behavior with the target binary's `fcs export native-contracts` and the [field reference](../../../docs/developer/YAML_REFERENCE.md). Choose an existing implementation or a sequence of typed calls. If a script or host change is needed, identify its effects and implementation owner. Use the [custom logic examples](../../../docs/developer/CUSTOM_LOGIC.md).
3. Declare dependencies, bindings and requirements at their proper scopes. Put portable, configurable defaults in an optional [`settings.yaml`](../../../docs/developer/FORMAT.md#portable-pack-settings) beside `pack.yaml`. Keep the site YAML and overrides outside the signed root. Test a matching override and a type mismatch. Inspect the inputs and outputs at each step. Supply a representative successful call and a case that should fail, such as an invalid input or unavailable dependency.
4. Run `python3 scripts/package_pack.py ROOT --refresh` and then `python3 scripts/package_pack.py ROOT`. Lint the source and its archive with the target FCS. `--allow-unsigned` is available for local development. Use the [signed-call lab](../../../docs/developer/QUALIFY_A_PACK.md) for authenticated behavior.

## Completion evidence

Report the published name, exact example input and observed output, the FCS build used, any native or site prerequisites and which checks actually ran. For new agent guidance or Gateway panels, continue with `fcs-pack-workflow` or `fcs-pack-workbench`.
