---
name: parallel-batch
description: Map complete expressions concurrently with ordered collected results
---

# Parallel Batch

Call `io.flexserv.example.composite.arithmetic.workflows.parallel_batch` with an `items` array of up to 16 expression inputs, each with numbers `a`, `b`, `c`, `d` and `e`. The workflow requests a concurrency limit of four. It collects successes and errors in input order, so inspect each item in `results`.

At the public MCP entry point this long-running tool returns an acceptance handle. Retain the complete handle on the executing rank. The completed execution report contains the calculation under `report.output`.
