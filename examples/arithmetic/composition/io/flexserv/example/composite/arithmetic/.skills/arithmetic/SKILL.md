---
name: arithmetic
description: Compare the result of the serial and mixed arithmetic workflows.
metadata:
  fcs.version: "1.0.0"
  fcs.modes: "automated"
  fcs.workflow: "workflow.yaml"
---

Supply five finite numbers with a nonzero divisor. The ordered workflow calls
the serial and mixed tools with the same inputs. The mixed tool runs its
addition and subtraction in parallel. Its response includes a task handle.
The caller can wait for completion through separate authorization for the task
controls, then compare the result with the serial result.
