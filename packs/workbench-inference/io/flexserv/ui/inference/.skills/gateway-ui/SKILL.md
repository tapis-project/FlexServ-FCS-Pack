---
name: gateway-ui
description: Place the inference views in the gateway workspace.
---

The gateway reads the [view declarations](workbench.json) from this signed namespace.

Use the selected backend toolset's `recipes_list` and `recipe_get` to browse
launch settings. Follow its deployment workflow to review and start the
model. Use the handle returned by `start` for `status` and `stop`.
