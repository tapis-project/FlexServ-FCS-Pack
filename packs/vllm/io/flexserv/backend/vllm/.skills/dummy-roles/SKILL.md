---
name: dummy-roles
description: Rehearse a distributed launch on CPU. Use it to check that one call reaches every rank of a run and that each rank takes the role you expect, before a real deployment.
metadata:
  fcs.version: "1.0.0"
  fcs.modes: "guided automated"
  fcs.workflow: "workflow.yaml"
---

# Rehearse a distributed launch

`deploy.dummy_roles` starts nothing. It is a `distribute: all` tool with two roles:

| Role | Which rank | What it reports |
| --- | --- | --- |
| `api` | Rank 0 | Its node, its CPU architecture, and the launch plan it would serve the vLLM API from |
| `worker` | Every other rank | Its node, its CPU architecture, and that it would run as a headless vLLM worker |

## Steps

1. Call `deploy.observe_rank` with `{}`. The Gateway sends the call to every rank. The result's `members` holds one row per rank, ordered by rank, each with `info` and `metrics` under `output`.
2. Call `deploy.dummy_roles` with a `label`. Read `members[].role` and `members[].output.action`.

## Reading the result

- `status` is `succeeded` when every rank succeeded, and `failed` when any did not. `summary` holds the counts.
- A member's `status` is `succeeded`, `skipped`, `failed`, `cancelled`, `unreachable`, `timeout` or `unknown`.
- Each row holds `rank`, `node` and `role`, then `output` on success or `error` otherwise.

Do not select ranks for these tools. With no selection the Gateway sends the call to every rank of the run, and each rank decides its own role.
