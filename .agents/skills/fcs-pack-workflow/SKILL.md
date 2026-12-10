---
name: fcs-pack-workflow
description: Add a runtime skill or FAE workflow to an FCS pack and verify its owner scope, resources and tool calls.
---

1. Identify the user task and participating tool contracts. Select a namespace skill for work spanning toolsets, a toolset skill for members of one toolset, or a tool skill for a single tool.
2. Follow the [runtime skill lab](../../../docs/developer/RUNTIME_SKILLS.md) for the physical path and resulting `skill://` URI. Write `SKILL.md` with a matching directory name, selection description and concise execution instructions. If the skill has a workflow, name its relative file in `metadata.fcs.workflow` and declare the supported modes as a string.
3. Define typed inputs, unique step IDs, versioned calls, `with` arguments, and prior outputs under `steps.<id>.out`. Inspect each tool's dispatch and task contract before adding `targets` or using a returned handle. Use the shipped [download workflow](../../../packs/model/io/flexserv/model/.skills/download-model/workflow.yaml) when working with pinned revisions and transfers.
4. Refresh and lint the pack inventory. Verify an out-of-scope or unresolved call is rejected in a temporary copy. Sign the intended artifact and check an authenticated client's `skills/list`, `skills/get`, `resources/directory/read` and `resources/read`. Compare the entry sizes and SHA-256 values with the packaged bytes.
5. Exercise the intended execution mode when a compatible FAE is available. Record the skill URI, mode, selected tool IDs, observed result and any execution step still awaiting a site or caller grant. State separately if only loader and resource behavior was tested.
