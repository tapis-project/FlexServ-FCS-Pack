---
name: deployment-monitor
description: Read an owned deployment’s status and bounded lifecycle events.
---

# edu.utexas.tacc.deployment.vllm.deploy.monitor

Supply `deployment_id` and `generation` for the target. Set `stream: true` to obtain an owner-bound `subscription_id`. To resume that subscription, call this tool with the subscription ID and the preceding page’s `next_cursor` as `after`. The deployment continues when the observer disconnects.
