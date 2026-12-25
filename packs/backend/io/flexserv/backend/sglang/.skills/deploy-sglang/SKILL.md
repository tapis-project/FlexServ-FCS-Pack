---
name: deploy-sglang
description: Plan and start a verified local model with sglang on the allocated GPUs.
metadata:
  fcs.version: "2.0.0"
  fcs.modes: "guided automated"
  fcs.workflow: "workflow.yaml"
---

Use the commit-specific model directory returned by download verification.
Select a layout that fits every GPU. Review the command lines, option origins
and hardware notices. If a recipe requires model code, review the warning and
obtain approval for this exact model commit before confirming the start.

An unattended run must use an allowed layout and a saved decision whenever
approval is required. Stop if a choice cannot be resolved. After confirmation
reserve the ports, measure free memory again and check the review digest.

Keep each process handle from the start result. A rank without a target is
skipped. Publish the route only after rank zero reports ready. On failure
collect the log tails and stop every started process. Release unused leases.
