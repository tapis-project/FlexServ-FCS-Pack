---
name: iterate
description: Feed expression results through a bounded while loop
---

# Iterate

Call `io.flexserv.example.composite.arithmetic.workflows.iterate` with numbers `a`, `b`, `c`, `d`, nonzero `e` and an integer `iterations` from 0 through 8. Each iteration feeds the previous result into `a`. Read `value` for the final number and `results` for the individual results. Zero iterations returns the initial `a` and an empty array.

At the public MCP entry point this long-running tool returns an acceptance handle. Retain the complete handle on the executing rank. The completed execution report contains the calculation under `report.output`.
