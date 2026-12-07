---
name: deploy-vllm
description: Plan and start a verified local vLLM model on one or more allocated GPU ranks.
metadata:
  fcs.version: "1.0.0"
  fcs.modes: "guided automated"
  fcs.workflow: "workflow.yaml"
---

Supply the recipe's `model_id` and the commit-specific `model_dir` from a successful
download verification. The Gateway sends `deploy.observe_rank` to every rank, and the result holds
one hardware observation per rank in `members`. `plan.resources` pairs each with its scheduler
allocation in rank order. Each allocation lists `gpu_ids` as strings in launch
order and `free_host_memory_bytes` as remaining cgroup bytes. FCS uses the site’s
installed vLLM parser snapshot for the version and option types.

In guided mode, confirm a feasible strategy even when only one fits. Review the
commands and option sources for each rank, including any unverified hardware and
optional features. In automated mode, leave `features` empty and supply
`strategy_prefs` in preference order. If none matches, report the feasible list
and stop. Both modes honor policy approval before launching.

The Gateway sends `deploy.start_rank@2` to every rank with the plan’s `targets`. Do not
select ranks for it. Each rank the plan names takes its own launch, and a rank the
plan does not name is skipped. A multi-rank launch names one master port in
`world_ports.master`, the same for every rank; rank zero binds it and the other ranks
connect to it. If a rank fails, the Gateway cancels the others and the call
fails. Retain the process `handle` from each row of the result’s `members`,
under `output`. FAE sends rank zero’s process handle to `deploy.wait_ready@1` and awaits its background task.
Report the service ready only when the final report succeeds with `ready: true`.
On failure, FAE can use the saved process handles to collect log tails from
every started rank. Those process-control calls require separate authorization
outside the namespace skill.
