---
name: batch
description: Run complete expressions in a bounded sequential for loop
---

# Batch

Call `io.flexserv.example.composite.arithmetic.workflows.batch` with an `items` array of up to 16 expression inputs, each with numbers `a`, `b`, `c`, `d` and nonzero `e`. The workflow evaluates them sequentially and returns each `{"value":...}` in the input order under `results`.

At the public MCP entry point this long-running tool returns an acceptance handle. Retain the complete handle on the executing rank. The completed execution report contains the calculation under `report.output`.
