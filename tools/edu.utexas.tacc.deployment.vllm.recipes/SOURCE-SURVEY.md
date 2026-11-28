# Recipe source survey

This survey covers the local `vllm-recipes/models/`, `vllm-recipes/strategies/` and `sglang/docs/src/snippets/` trees. The results apply to vLLM recipes revision `cdaa86076eb4bd4638d5d3b43952fe1b0c263a9c` and SGLang revision `297e54fd105e974cdf401e5b4d20253a22c16f90`. The generator proposal uses these snapshots as acceptance cases. [Generator contract](DESIGN.md) · [Pinned vLLM recipes](https://github.com/tapis-project/vllm-recipes/tree/cdaa86076eb4bd4638d5d3b43952fe1b0c263a9c) · [Pinned SGLang snippets](https://github.com/sgl-project/sglang/tree/297e54fd105e974cdf401e5b4d20253a22c16f90/docs/src/snippets)

## vLLM

The 215 YAMLs in 45 provider directories contain 510 variant entries. Resolving each entry's `model_id` with the base-model fallback yields 497 distinct checkpoint strings. Model identity, placement and features are separate decisions. For example, Qwen-Image uses one checkpoint with different precision settings, and Qwen3.5-9B's FP8 variant uses a checkpoint published by RedHatAI. [Qwen-Image](../../../vllm-recipes/models/Qwen/Qwen-Image.yaml) · [Qwen3.5-9B](../../../vllm-recipes/models/Qwen/Qwen3.5-9B.yaml)

The following table summarizes the ten strategy files. TP, PP, DP and EP mean tensor, pipeline, data and expert parallelism. Entries describe the reference layout before recipe-specific overrides. Multi-node strategies carry interface bindings in their YAML. The renderer supplies rank-dependent rendezvous flags and sizes. [Strategy files](../../../vllm-recipes/strategies/) · [Command synthesis](../../../vllm-recipes/src/lib/command-synthesis.js)

| Strategy | Effect on the process plan |
| --- | --- |
| `single_node_tp` | One serving launcher. Select TP from the variant, hardware and capacity rules. A model that fits can use TP1. |
| `single_node_tep` | TP over local GPUs with `--enable-expert-parallel`. |
| `single_node_dep` | Local DP with EP. The engine defaults to port 8100 and a distinct router starts after it. |
| `single_node_dpa_tp` | DP attention, TP size 1 in the rendered CLI, EP removed. The router's local DP size and upstream URL follow the engine. |
| `multi_node_tp` | TP across the cluster. Emit one launcher per node with the node count, unique rank and master address. Followers are headless. |
| `multi_node_tep` | The same cross-node TP/rank shape with EP enabled. |
| `multi_node_dep` | DP and local-DP sizes, EP and hybrid load balancing. Worker start ranks depend on the effective local DP size. |
| `multi_node_tp_dp` | TP within a node, one DP replica per node. Set global/local DP, DP address and worker start rank. |
| `multi_node_tp_pp` | TP equals GPUs per node, PP equals node count. Emit the master address, node count, rank and headless followers. |
| `pd_cluster` | Separate prefill and decode pools, per-role flags/env, connector settings and a router. Enumerate each pool's selected launch ranks. |

**TP+PP render check.** Calling the unmodified `renderCommand` on `deepseek-ai/DeepSeek-V3.2`, default variant, `h200`, two eight-GPU nodes, and no requested features produced the following values. These are command-generation results. [Strategy declaration](../../../vllm-recipes/strategies/multi_node_tp_pp.yaml) · [Renderer](../../../vllm-recipes/src/lib/recipe-render.js) · [Model](../../../vllm-recipes/models/deepseek-ai/DeepSeek-V3.2.yaml)

| | Head | Follower |
| --- | --- | --- |
| `--tensor-parallel-size`, `--pipeline-parallel-size` | 8, 2 | 8, 2 |
| `--nnodes`, `--node-rank` | 2, 0 | 2, 1 |
| `--master-addr` | `$HEAD_IP` | `$HEAD_IP` |
| `--headless` | absent | present |

Both received `GLOO_SOCKET_IFNAME=$IFACE_NAME`, `NCCL_SOCKET_IFNAME=$IFACE_NAME` and `VLLM_USE_RUST_FRONTEND=1`. The strategy YAML encodes the instruction as `parallelism: tp_pp`. Copying its empty `vllm_args` would lose the layout.

Three other details affect what the index can advertise.

- The strategy loader reads every YAML by name. All ten names appear in model compatibility lists. `single_node_dpa_tp` exists even though the taxonomy's strategy list omits it. Two optional KV-store definitions load from a sibling directory and can add processes independently of the serving strategy. [Loader](../../../vllm-recipes/src/lib/strategies.js) · [Taxonomy](../../../vllm-recipes/taxonomy.yaml) · [KV-store definitions](../../../vllm-recipes/kv_store/)
- Eligibility depends on the selected variant, compatible strategies plus per-hardware grants/exclusions, precision, capacity, topology floors, restricted profiles, and presets. Kimi-K3 grants `multi_node_tp_dp` on H200. H100 shares SM90 and lacks the grant. A union of the strategies at SM90 would lose which cards can use them. [Kimi-K3 gates](../../../vllm-recipes/models/moonshotai/Kimi-K3.yaml)
- Twenty-nine models take the task-driven Omni rendering path. Some still list serving strategies. Index their supported tasks and selected task-specific commands. Some Omni, router and sidecar results carry shell text. The current FlexServ hardware survey already exercises the renderer and parses literal Omni commands for its narrower scope. The website's assembled channel can also include other repositories and overlays. Record the local source-root mode when comparing counts. [Render paths](../../../vllm-recipes/src/lib/recipe-render.js) · [FlexServ survey](../../../FlexServ/scripts/survey_recipe_hardware.mjs) · [Channel configuration](../../../vllm-recipes/sources.yaml)

## SGLang

| Location | Files | Contents and treatment |
| --- | ---: | --- |
| `configs/` | 120 | 82 model config modules in 46 source-provider directories, 37 benchmark files, one popular-models helper. Import model modules with the upstream checker's method. |
| `autoregressive/` | 66 | Older JSX components with component-local defaults and `generateCommand`. Use the cookbook page's import and the component's own model/quant selectors to identify recipes. |
| `agentx/` | 8 | Data modules with templates, measurements and patches. The renderer expands process blocks, including workers, routers and optional storage services. |
| `diffusion/` | 3 | Catalog, model tags and ComfyUI support information. The diffusion deployment builders themselves are in `configs/`. |
| `specbundle/` | 1 | A speculative-decoding benchmark launcher. Classify its workload separately from a serving process. |
| Snippet root | 6 | Shared deployment, playground and AgentX engines, popular-model UI, and two Mamba ratio calculators. Calculator outputs can feed a serving flag. |

Across the 82 config modules, 38 use the original four selection dimensions, 11 define custom cell dimensions and 33 use command builders. The loaded configs contain 953 declared cells, including four redirects. Forty-seven configs declare overlays, 44 declare playground features and four supply `resolveRecipe`. These counts overlap across properties. Node loaded the 82 model configs and eight AgentX datasets. The upstream `node docs/scripts/check_cookbook_configs.mjs` check passed. [Config checker](../../../sglang/docs/scripts/check_cookbook_configs.mjs) · [Cookbook sources](../../../sglang/docs/src/snippets/)

- **Deployment selection.** Match a real cell on hardware and its declared axes, or invoke the selected builder. Handle dynamic predicates, disabled or unverified choices, redirects, role overrides and node counts. The shared engine looks up the HF checkpoint using `hw|variant|quant`, then `variant|quant`, `hw|quant`, `quant`, `hw` and finally `default`. A builder may supply the effective checkpoint itself. Retain that binding and its registry. [Deployment engine](../../../sglang/docs/src/snippets/_deployment.jsx) · [Diffusion builder](../../../sglang/docs/src/snippets/configs/Qwen/qwen-image.jsx)
- **Original models and checkpoint variants.** DeepSeek-V4 Flash and Pro get separate entries. Flash's FP4 and FP8 keys can share an HF ID. H200 FP8 resolves to `sgl-project/DeepSeek-V4-Flash-FP8`, while NVFP4 has its own NVIDIA checkpoint. The labels low-latency, balanced and high-throughput are tuning presets. Node and role selections determine the deployment layout. [DeepSeek-V4 config](../../../sglang/docs/src/snippets/configs/deepseek-ai/deepseek-v4.jsx)
- **Shared playground logic.** Extract baseline derivation, overlay flag-family replacement/removal, env composition, exclusions and ordered per-role application. The nine handlers cover attention/parallelism, MoE, parsers, speculative decoding, P/D disaggregation, HiSparse, HiCache, UMBP and configurable flag selectors. Each model opts in. For example, turning off a parser can remove a flag already present in a MiniCPM cell. The shared checker's mirror test compares the deployment and playground overlay rules. [Playground](../../../sglang/docs/src/snippets/_playground.jsx) · [MiniCPM5-2B](../../../sglang/docs/src/snippets/configs/openbmb/minicpm5-2b.jsx)
- **Other process shapes.** Legacy components may build formatted shell commands inside React functions. AgentX already has structured `cmd`, `args`, env references and point patches. Some points involve multiple workers and an nginx configuration or a shell preamble. Track measured versus derived configurations, required files and the number of externally launched processes. [Legacy Qwen component](../../../sglang/docs/src/snippets/autoregressive/qwen35-deployment.jsx) · [AgentX engine](../../../sglang/docs/src/snippets/_agentx.jsx)

## Hardware normalization

Start with vLLM's `hardware_profiles[*].compute_arch` and the existing FlexServ `devices` map. Resolve SGLang IDs against its shared catalog **plus the model-local labels and hardware definitions**. Keep the upstream selector and the exact target when an architecture has several targets. Normalize NVIDIA `sm_90` to `sm90`. Resolve AMD target suffixes against the base `gfx` target while retaining the original value. A new alias or a conflict gets an entry in the release coverage report. [vLLM taxonomy](../../../vllm-recipes/taxonomy.yaml) · [FlexServ hardware map](../../../FlexServ/contracts/recipe-architectures.json) · [FCS hardware observation](../../../FlexServ-FCS/src/tools/commons/observation/node_info/gpu_architecture.rs)

| Vendor | Example source profiles | Index key |
| --- | --- | --- |
| NVIDIA | A100 / RTX 4090 / H100 and H200 | `sm80` / `sm89` / `sm90` |
| NVIDIA | B200 and GB200 / B300 and GB300 | `sm100` / `sm103` |
| NVIDIA | RTX PRO 6000 Blackwell and RTX 5090 / GB10 DGX Spark | `sm120` / `sm121` |
| AMD | MI300X and MI325X (`gfx942`) / MI350X and MI355X (`gfx950`) | `cdna3` / `cdna4` |
| AMD | Radeon RX 7900 XTX (`gfx1100`) / RX 9070 XT (`gfx1201`) | `rdna3` / `rdna4` |

The table gives vendor mappings. Model eligibility still comes from a recipe. Keep fractional RDNA generations where applicable. Preserve the provenance of a source-only mapping, such as the vLLM taxonomy's preview `vr200` entry. Its taxonomy includes 19 NVIDIA profiles, four AMD profiles and 13 profiles from other vendors. Generic ROCm, CPU, TPU and NPU selections need their own scope. [NVIDIA compute capabilities](https://developer.nvidia.com/cuda/gpus) · [AMD GPU specifications](https://rocm.docs.amd.com/en/latest/reference/gpu-specs.html)

The two requested vLLM trees total 1,849,252 bytes of source files. The SGLang snippets total 4,062,059 bytes. One AgentX module alone is 337,481 bytes. These measurements explain why the Pack can preserve the sources while returning only a selected process plan to the caller. [FCS Pack limits](../../../FlexServ-FCS/src/framework/fcs_pack/checksum.rs) · [Per-value limit](../../../FlexServ-FCS/src/framework/invocation.rs)
