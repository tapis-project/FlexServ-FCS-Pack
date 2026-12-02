---
name: deployment-execute
description: Start the exact reviewed and authorized deployment plan.
---

# edu.utexas.tacc.deployment.vllm.deploy.execute

Submit the owner’s `plan_id`, `revision` and `digest` with an `idempotency_key`. Keep the same key when retrying that launch. Retain the returned `deployment_id`, `generation` and status. Readiness is reported separately during the deployment lifecycle.
