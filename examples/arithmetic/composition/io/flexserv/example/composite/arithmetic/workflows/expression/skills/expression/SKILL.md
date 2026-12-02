---
name: expression
description: Combine all five executors with conditional and concurrent execution
---

# Expression

Call `io.flexserv.example.composite.arithmetic.workflows.expression` with `{"a":2,"b":3,"c":10,"d":4,"e":2}` for a completed output of `{"value":225}`. The BashKit workflow adds `a+b` and subtracts `c-d` concurrently, multiplies those results, divides by nonzero `e` and squares the quotient.

At the public MCP entry point this long-running tool returns an acceptance handle. Retain the complete handle on the executing rank. The completed execution report contains the calculation under `report.output`.
