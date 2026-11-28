# vLLM recipe indexes and the deployment planning workflow

This note covers three things: where the recipes live, how the two indexes are built, and the steps the planner follows from "deploy model X" to per-role process start requests. It extends [DESIGN.md](DESIGN.md) (index format, override composition) and the planner in `FlexServ_harness/spec/fcs_target_design_2026-11-22.md` §9 B–C.

## 1. Where the recipe YAMLs are

| Path in `vllm-recipes/` | Contents |
| --- | --- |
| `models/<hf_org>/<hf_repo>.yaml` | **One recipe per model: 215 files in 45 provider directories.** The path mirrors the Hugging Face ID. The directory case can differ from `model.model_id` (`Google/` holds `google/gemma-4-*`). |
| `taxonomy.yaml` → `hardware_profiles` | 36 hardware profiles (`h200`, `mi355x`, `arc_pro_b70`, …), each with brand, generation, `compute_arch`, GPUs per node and node VRAM |
| `strategies/*.yaml` | The 10 deployment layouts (`single_node_{tp,tep,dep,dpa_tp}`, `multi_node_{tp,tep,dep,tp_pp,tp_dp}`, `pd_cluster`) |
| `kv_store/*.yaml` | Mooncake KV-store companion deployments |
| `SCHEMA.md` | Authoritative field reference |
| `src/lib/command-synthesis.js` | The renderer: the ground truth for how all of the above combine |

The top-level `DeepSeek/`, `Qwen/`, … directories are the legacy MkDocs Markdown. Ignore them. Upstream, recipes are moving to `vllm-project/vllm/recipes`, `vllm-omni` and `vllm-ascend` overlays (see `sources.yaml`). `models/` still holds copies today. To index the published channel instead, run `node scripts/assemble-content.mjs` and point the builder at `.content/latest`.

## 2. Building the indexes

```bash
python3 build_recipe_index.py --recipes ../../../vllm-recipes --out generated
```

| Input | Role |
| --- | --- |
| `taxonomy.yaml` | Authoritative for recipe profile IDs and `compute_arch` |
| [`arch-map.yaml`](arch-map.yaml) (curated) | Architecture family, detection command, recipe generation key and concrete SKUs that no profile names (GH200, A100, Max 1550, …). Also maps profiles that have no `compute_arch` (Intel, TPU, NPU, PPU, CPU). |
| `models/*/*.yaml`, `strategies/*.yaml` | Model, variant and strategy eligibility |

| Output | Contents |
| --- | --- |
| `generated/hardware.json` | vendor → architecture (`sm90`, `gfx942`/`cdna3`, `xe2_hpg`, …) → recipe profiles, other SKUs, selector keys (exact / `arch:` / generation / brand), how many recipes reference each key and in which fields. A `coverage` block lists unmapped profiles, unknown hardware keys and model-ID/path differences. |
| `generated/vllm/index.json` (388 KiB) | DESIGN.md format: `providers.<org>[]` → `id`, `recipe` (YAML path), `variants` (deduplicated checkpoints), `variant_keys`, `strategies`, and `hardware.<vendor>.<arch>.strategies[{id, profiles}]` with `verified`/`unsupported` lists. Also holds `checkpoint_index` (lower-cased checkpoint → every `{recipe, variant}` match). |
| `generated/vllm/models/<org>/<repo>.json` | Per-model detail: each variant's checkpoint, precision, VRAM floor and `supported_hardware`, plus per-profile status, eligible variants, single-node fit and strategies |

Current run: 215 recipes, 510 variants and 497 checkpoints, the same counts as SOURCE-SURVEY.md. Two checkpoints are ambiguous: the `microsoft/Phi-4-multimodal-instruct` and `Phi-4-reasoning` checkpoints are also variants of `Phi-4-mini-instruct`. No profiles or hardware keys are unmapped. Output is byte-identical across two runs.

**How eligibility is computed.** The builder is a static Python port of the renderer's predicates, named in the script header. It is not a renderer, so it says what a recipe *declares*, not the argv. VRAM is listed as `single_node_fit` but does not gate scalable hardware, matching the website: DeepSeek-V3.2 lists `single_node_tp` on H100 even though it needs two nodes there. The planner decides fit from measured VRAM.

**Release workflow.**
1. Bump the recipe pin.
2. Run the builder.
3. Fail the release on any `coverage.unmapped_profiles` or `unknown_hardware_keys`. A new profile or GPU needs an `arch-map.yaml` entry.
4. Diff `index.json` against the previous release, reviewing checkpoints, hardware gates and strategy grants.
5. Run the parity check (§4).

Pack limits: `index.json` is under the 1 MiB file cap but over the 256 KiB per-value cap, so a `pack.read_json` lookup must read it in shards (by provider) or read the per-model files.

## 3. Hardware index: architecture → GPUs

| Vendor | Index key (detected) | Recipe profiles | Other SKUs (generation/brand settings only) | Recipe generation key |
| --- | --- | --- | --- | --- |
| NVIDIA | `sm80`, `sm86` | — | A100, A30, A10, A40, RTX 3090 | none (only `nvidia`) |
| | `sm89` | `l40s`, `rtx_4090_2x` | L40, L4, RTX 6000 Ada | `ada` |
| | `sm90` | `h100`, `h200` | H20, H800, **GH200** | `hopper` |
| | `sm100` | `b200`, `gb200` | | `blackwell` |
| | `sm103` | `b300`, `gb300`, `dgx_station_gb300` | | `blackwell` |
| | `sm107` | `vr200` (preview, restricted) | | `rubin` |
| | `sm120` | `rtx_pro_6000{,_2x,_4x,_8x}`, `rtx_pro_5000{,_4x}`, `rtx_5090{,_2x}` | | `blackwell` |
| | `sm121` | `dgx_spark_gb10` | | `blackwell` |
| AMD | `cdna3` (`gfx942`) | `mi300x`, `mi325x` | MI300A | `amd` |
| | `cdna4` (`gfx950`) | `mi350x`, `mi355x` | | `amd` |
| | `cdna1`/`cdna2`/`rdna3`/`rdna4` | — | MI100, MI210/MI250(X), RX 7900 XTX, R9700 | `amd` |
| Intel | `xe2_hpg` (Battlemage) | `arc_pro_b60`, `arc_pro_b70` | Arc B580/B570, Arc Pro B50 | `xpu` |
| | `xe_hpc` (PVC), `xe_hpg` (Alchemist/Flex), `xe2_lpg`, `xe3_lpg` | — | Max 1550/1100, Arc A770, Flex 170 | `xpu` |
| Scopes | `tpu`, `npu`, `ppu`, `cpu` | `trillium`/`ironwood`, `ascend_*`, `810e`/`m890`, `xeon5`/`xeon6` | | same as key |

Three facts the planner must respect:
- **One generation key spans several ISAs.** Recipe `amd:` blocks (74 recipes) apply to every AMD GPU. Recipe `blackwell:` blocks reach SM100 data-center parts and SM120 workstation parts alike. Only exact IDs and `arch:` selectors separate them.
- **Intel has no ISA selector.** vLLM's XPU platform returns `None` from `get_device_capability()` and branches only on device-name substrings (`"data center gpu"`, `"a770"`) in `vllm/platforms/xpu.py`. The taxonomy gives B60/B70 no `compute_arch`. All Intel settings come from `xpu:` blocks (20 recipes) plus the two exact IDs, and nothing in the recipes separates Xe2 from Xe-HPC. Detect the family from the device name (PCI device-ID ranges are a TODO in `arch-map.yaml`).
- **The renderer reads recipe-level `hardware_overrides` by generation, falling back to the brand key only for NVIDIA.** Exact-GPU settings live only in `variants.<v>.hardware_overrides.<id>`, `strategy_overrides.<s>.hardware_overrides.<id>`, `tp` maps, `strategy_hardware` and `strategy_min_gpus`.

## 4. Planning steps

Inputs: the requested model (or checkpoint), optional variant, optional strategy or ordered preference list, optional features, and guided or automated mode.

1. **Resolve the recipe.** Look up `checkpoint_index[lower(model)]`.
   - Zero matches: `not_found`.
   - More than one recipe: `ambiguous` with the candidates (Phi-4 case). Never pick one silently.
   - A checkpoint that matches a variant's `model_id` preselects that variant.

   Fetch `recipe` from the pinned commit, plus `taxonomy.yaml` and `strategies/`.
2. **Observe hardware.** `sys.info` per rank gives vendor, raw target, name, GPUs per node, free VRAM per GPU and interconnect. Normalize with `hardware.json`: `sm_90`/`9.0` → `sm90`, `gfx942:sramecc+` → `gfx942`/`cdna3`, Intel name → `xe2_hpg`.
   - An architecture missing from the map is `unknown_architecture`.
   - Mixed architectures across ranks are `inconsistent_layout`.
3. **Bind a hardware profile.**
   - **Exact:** the observed SKU equals a recipe profile (H200 → `h200`), so all of that profile's exact-ID settings apply.
   - **Synthetic:** the SKU is in the architecture but not a profile (GH200 on Vista, A100 on Lonestar6). Build a synthetic profile `{id: "<sku>", brand, generation, compute_arch, gpu_count: observed, vram_gb: observed}`. Exact-ID lookups miss on their own, while generation, brand and `arch:` settings still apply. Another SKU's exact-ID overrides never apply automatically. They may be offered as optional tuning with their source, as the target design says. Mark the plan `unverified`.
   - A100 gets brand-level `nvidia` settings only, because no recipe has an `ampere` block.
4. **Choose the variant.** List `variant_keys` that pass precision (NVFP4/FP4 need Blackwell or Rubin unless `precision_hardware` overrides it), `supported_hardware` (exact ID or `arch:`), `meta.hardware ≠ unsupported` and the restricted-profile gate (from the detail file, or by evaluating the predicates on a synthetic profile).
   - Guided mode: the user picks, defaulting to `meta.default_variant` for this hardware, else `default`.
   - Automated mode: the requested variant, else the default if it fits. Otherwise return the fitting alternatives rather than substituting a different checkpoint.
5. **Find feasible strategies.** Take `strategies` filtered by `strategy_hardware` for the profile. Then apply measured constraints:
   - node count (`single_node_*` = 1 node, `multi_node_*` ≥ 2);
   - `strategy_min_gpus`;
   - weights fit, using `vram_minimum_gb` (or the per-GPU override) ≤ GPUs used × free VRAM per GPU;
   - `min_vllm_version`;
   - `pd_cluster` excluded in v1.

   Each result carries its layout (TP/PP/DP/EP, nodes, GPUs used) and headroom.
6. **Choose the strategy.**
   - Guided mode: the user picks from the feasible list, preselected with the renderer's `recommendStrategy`: the recipe's `default_strategy` (its `multi_node_` sibling at >1 node), else `multi_node_tp` / `multi_node_dep` / `multi_node_tep` at >1 node, else `single_node_tp`.
   - Automated mode: the first entry of the preference list that is feasible. If none is, stop and return the feasible list.
   - The node count is an explicit choice: the default is the smallest that fits, and the user may raise it.
7. **Compose the role-neutral template.** Layer in the renderer's order (`resolveCommand` in `command-synthesis.js`), last flag wins:
   1. `model.base_args`
   2. variant `extra_args`
   3. strategy flags and the computed parallel sizes
   4. `strategy_overrides.<s>` args (per role for PD)
   5. hardware overrides: `strategy_overrides.<s>.hardware_overrides.<gen|nvidia>` **replaces** recipe + variant generation blocks; otherwise recipe `hardware_overrides.<gen|nvidia>`, then variant `hardware_overrides.<gen|nvidia>`
   6. exact-GPU strategy and role overrides
   7. advanced args
   8. enabled features (per-hardware feature args replace the defaults)
   9. KV-offload transfer config

   Take env from the renderer's `buildEnv` rather than restating it. Mark each value's source layer. Group optional features separately and leave them off by default.
8. **Apply the simplest layout arguments.** Bind the strategy's parallel sizes for the chosen node count and keep only the topology flags the strategy itself needs. Placeholders (`$HEAD_IP`, `$IFACE_NAME`, `$<ROLE>_NODE_n`, ports) stay symbolic in the template.
9. **Specialize per role and emit start requests.** One request per externally started process:

   | Strategy | Head (rank 0) | Each worker r = 1…N−1 |
   | --- | --- | --- |
   | `single_node_*` | full command | none (`single_node_dep` adds a router process) |
   | `multi_node_tp`, `_tep`, `_tp_pp` | `--nnodes N --node-rank 0 --master-addr <head>` | `--node-rank r --headless` |
   | `multi_node_dep` | `--data-parallel-size D --data-parallel-size-local L --data-parallel-address <head> --data-parallel-rpc-port <p>` | `--headless --data-parallel-start-rank r·L` |
   | `multi_node_tp_dp` | TP = GPUs/node, `--data-parallel-size N --data-parallel-size-local 1` | worker = DP rank r |
   | `pd_cluster` | per pool, as above, plus router and connector config | |

   Then bind placeholders to observed values:
   - `NCCL_SOCKET_IFNAME`/`GLOO_SOCKET_IFNAME` from the detected fabric;
   - `CUDA_VISIBLE_DEVICES`, or `ZE_AFFINITY_MASK` on Intel and `HIP_VISIBLE_DEVICES` on AMD;
   - `VLLM_HOST_IP`;
   - the local model path;
   - offline HF flags.

   Hand the requests to the process manager: head first, workers once the rendezvous is reachable, readiness on the head's `/health`.

**Parity check, and a discrepancy to fix.** The target design (§9 Step 4) applies recipe hardware overrides *before* variant and strategy args. The renderer applies them *after* `strategy_overrides`, and arguments are last-wins, so a flag set in both places resolves differently: the renderer lets the hardware override win. Align the design with the renderer. Before advertising a model, add parity fixtures that compare the planner's argv/env with `renderCommand` from `recipe-render.js` for the same recipe, variant, profile, strategy and nodes, starting with the DeepSeek-V3.2 H200 TP+PP case in SOURCE-SURVEY.md. Running that renderer needs `pnpm install` in `vllm-recipes`, which has no `node_modules` yet.
