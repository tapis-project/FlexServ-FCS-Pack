---
name: deployment-cancel
description: Cancel startup or stop a ready deployment owned by the caller.
---

# edu.utexas.tacc.deployment.vllm.deploy.cancel

Supply the exact `deployment_id` and `generation` returned for this target. An optional `reason` records why the owner stopped it. Read the returned observation for the final state or pending cleanup. Repeating the same cancellation is idempotent.
