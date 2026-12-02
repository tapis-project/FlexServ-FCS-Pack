---
name: deployment-prepare
description: Prepare the reviewed runtime and model files and retain the resulting receipt.
---

# edu.utexas.tacc.deployment.vllm.deploy.prepare

Supply `model_id` and `hardware_env` for the approved deployment profile. Use `hf_token_ref` when the selected repository needs an authorized credential. Preparation runs in the background. Retain the returned task reference. Its successful final result includes `preparation_ref`, `model_id` and `checkpoint`.
