---
name: deployment-plan
description: Reserve resources and return an expiring plan for review.
---

# edu.utexas.tacc.deployment.vllm.deploy.plan

Supply the owner’s `snapshot_ref`, `preparation_ref` and typed `intent`. Include `recipe_ref` when a recipe was selected. Inspect the reserved devices, ports and commands in `plan`. Keep the returned `plan_id`, `revision`, `digest` and `expires_unix_ms` together.
