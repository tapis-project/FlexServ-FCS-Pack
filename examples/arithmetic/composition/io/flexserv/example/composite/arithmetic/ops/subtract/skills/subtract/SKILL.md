---
name: subtract
description: Subtract using BashKit's in-process bc builtin
---

# Subtract

Call `io.flexserv.example.composite.arithmetic.ops.subtract` with `{"a":10,"b":4}` to return `{"value":6}`. The BashKit step evaluates the difference with its in-process `bc`. Arithmetic operands and results must be finite and within ±10¹².
