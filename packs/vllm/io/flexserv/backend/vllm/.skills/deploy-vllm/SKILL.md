---
name: deploy-vllm
description: Plan and start a verified local vLLM model on one or more allocated GPU ranks.
metadata:
  fcs.version: "1.0.0"
  fcs.modes: "guided automated"
  fcs.workflow: "workflow.yaml"
---

Supply the recipe's `model_id` and the commit-specific `model_dir` from a successful
download verification. FAE pairs each rank’s hardware observation with its scheduler
allocation in signed world order. Each allocation lists `gpu_ids` as strings in launch
order and `free_host_memory_bytes` as remaining cgroup bytes. FCS uses the site’s
installed vLLM parser snapshot for the version and option types.

In guided mode, confirm a feasible strategy even when only one fits. Review the
commands and option sources for each rank, including any unverified hardware and
optional features. In automated mode, leave `features` empty and supply
`strategy_prefs` in preference order. If none matches, report the feasible list
and stop. Both modes honor policy approval before launching.

FAE starts rank zero first. For a multi-rank launch, it copies the head result’s
`ports.master` into each worker’s `world_ports.master` and dispatches the workers
in the same signed world. Retain the process `handle` from each launch. FAE sends
the head’s process handle to `deploy.wait_ready@1` and awaits its background task.
Report the service ready only when the final report succeeds with `ready: true`.
On failure, FAE can use the saved process handles to collect log tails from
every started rank. Those process-control calls require separate authorization
outside the namespace skill.
