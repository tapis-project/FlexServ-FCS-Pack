# vLLM recipe indexes and the deployment planning workflow

This note covers three things: where the recipes live, how the two indexes are built, and the steps the planner follows from "deploy model X" to per-role process start requests. The published planning contract is in [FCS v2 §§21–22](../../docs/FCS-DESIGN-V2.md). Source counts below describe the indexed checkout.

## 1. Where the recipe YAMLs are

| Path in `vllm-recipes/` | Contents |
| --- | --- |
| `models/<hf_org>/<hf_repo>.yaml` | **One recipe per model: 215 files in 45 provider directories.** The path mirrors the Hugging Face ID. The directory case can differ from `model.model_id` (`Google/` holds `google/gemma-4-*`). |
| `taxonomy.yaml` → `hardware_profiles` | 36 hardware profiles (`h200`, `mi355x`, `arc_pro_b70`, …), each with brand, generation, `compute_arch`, GPUs per node and node VRAM |
| `strategies/*.yaml` | The 10 deployment layouts (`single_node_{tp,tep,dep,dpa_tp}`, `multi_node_{tp,tep,dep,tp_pp,tp_dp}`, `pd_cluster`) |
| `kv_store/*.yaml` | Mooncake KV-store companion deployments |
| `SCHEMA.md` | Authoritative field reference |
| `src/lib/command-synthesis.js` | Upstream renderer used for source comparisons |

The top-level `DeepSeek/`, `Qwen/`, … directories are the legacy MkDocs Markdown. Ignore them. Upstream, recipes are moving to `vllm-project/vllm/recipes`, `vllm-omni` and `vllm-ascend` overlays (see `sources.yaml`). `models/` still holds copies today. To index the published channel instead, run `node scripts/assemble-content.mjs` and point the builder at `.content/latest`.

## 2. Building the indexes

```bash
python3 build_recipe_index.py --recipes ../../../vllm-recipes --out ../../packs/vllm/io/flexserv/backend/vllm/deploy/recipe_index/conf
```

| Input | Role |
| --- | --- |
| `taxonomy.yaml` | Authoritative for recipe profile IDs and `compute_arch` |
| [`arch-map.yaml`](arch-map.yaml) (curated) | Architecture family, detection command, recipe generation key and concrete SKUs that no profile names (GH200, A100, Max 1550, …). Also maps profiles that have no `compute_arch` (Intel, TPU, NPU, PPU, CPU). |
| `models/*/*.yaml`, `strategies/*.yaml` | Model, variant and strategy eligibility |

| Output | Contents |
| --- | --- |
| `deploy/recipe_index/conf/hardware.json` | vendor → architecture (`sm90`, `gfx942`/`cdna3`, `xe2_hpg`, …) → recipe profiles, other SKUs, selector keys (exact / `arch:` / generation / brand), how many recipes reference each key and in which fields. A `coverage` block lists unmapped profiles, unknown hardware keys and model-ID/path differences. |
| `deploy/recipe_index/conf/vllm/index.json` (388 KiB) | `providers.<org>[]` → `id`, `recipe` (YAML path), `variants` (deduplicated checkpoints), `variant_keys`, `strategies`, and `hardware.<vendor>.<arch>.strategies[{id, profiles}]` with `verified`/`unsupported` lists. Also holds `checkpoint_index` (lower-cased checkpoint → every `{recipe, variant}` match). |
| `deploy/recipe_index/conf/vllm/models/<org>/<repo>.json` | Per-model detail: each variant's checkpoint, precision, VRAM floor and `supported_hardware`, plus per-profile status, eligible variants, single-node fit and strategies |

Current run: 215 recipes, 510 variants and 497 checkpoints. Two checkpoints are ambiguous: the `microsoft/Phi-4-multimodal-instruct` and `Phi-4-reasoning` checkpoints are also variants of `Phi-4-mini-instruct`. No profiles or hardware keys are unmapped. Each index records the input Git commit and the architecture map’s SHA-256. Regenerating from that revision in a different checkout yields the same bytes.

**How eligibility is computed.** The builder is a static Python port of the renderer's predicates, named in the script header. It is not a renderer, so it says what a recipe *declares*, not the argv. VRAM is listed as `single_node_fit` but does not gate scalable hardware, matching the website: DeepSeek-V3.2 lists `single_node_tp` on H100 even though it needs two nodes there. The planner decides fit from measured VRAM.

**Release workflow.**
1. Bump the recipe pin.
2. Run the builder.
3. Fail the release on any `coverage.unmapped_profiles` or `unknown_hardware_keys`. A new profile or GPU needs an `arch-map.yaml` entry.
4. Diff `index.json` against the previous release, reviewing checkpoints, hardware gates and strategy grants.
5. Check the reviewed recipe projections, source lock and parser baseline against the release inputs. [Release workflow](../../docs/developer/RELEASES.md)

The read-only `deploy.recipe_index` projection serves summaries and single-model details for the browser. Callers can request the model detail they need.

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

Three facts to retain when interpreting the upstream index:
- **One generation key spans several ISAs.** Recipe `amd:` blocks (74 recipes) apply to every AMD GPU. Recipe `blackwell:` blocks reach SM100 data-center parts and SM120 workstation parts alike. Only exact IDs and `arch:` selectors separate them.
- **Intel has no ISA selector.** vLLM's XPU platform returns `None` from `get_device_capability()` and branches only on device-name substrings (`"data center gpu"`, `"a770"`) in `vllm/platforms/xpu.py`. The taxonomy gives B60/B70 no `compute_arch`. All Intel settings come from `xpu:` blocks (20 recipes) plus the two exact IDs, and nothing in the recipes separates Xe2 from Xe-HPC. Detect the family from the device name (PCI device-ID ranges are a TODO in `arch-map.yaml`).
- **Upstream renderer behavior.** The surveyed revision reads recipe-level `hardware_overrides` by generation, falling back to the brand key only for NVIDIA. FCS composition applies the brand layer followed by the generation layer under §21. When inspecting the upstream source, find exact-GPU settings in `variants.<v>.hardware_overrides.<id>`, `strategy_overrides.<s>.hardware_overrides.<id>`, `tp` maps, `strategy_hardware` and `strategy_min_gpus`.

## 4. Plan from a verified model

1. Observe `io.flexserv.base.host.info` and `io.flexserv.base.host.metrics` on the selected ranks through the namespace wrapper. Combine the observations with the scheduler allocation. Unknown architectures fail resolution. Settings for another model of the same architecture are optional tuning.
2. Fetch the pinned recipe, strategies and taxonomy. Read the verified local model configuration and retain `source_sha`. The browser index can list several recipe families for one checkpoint. Pass the chosen recipe’s canonical ID to `recipe.fetch`; its pinned lookup also accepts unambiguous checkpoint aliases. An unknown or ambiguous alias returns `NotFound`.
3. Filter strategies by recipe support, node count, GPU floor, free VRAM, host memory for offload and installed engine version. The v2 workflow excludes `pd_cluster`. Guided mode asks the user to confirm. Automated mode selects the first feasible preference and stops if none matches.
4. Compose arguments and environment in §21 order. Apply model base, recipe hardware overrides (brand then generation), variant values and variant hardware overrides (generation then exact GPU), strategy defaults, strategy overrides, then enabled features. Apply RFC 7396 merge patch to JSON options. Use the installed parser snapshot and per-strategy role definitions. Record flag provenance and distinguish required options from optional tuning.
5. Launch rank zero first. Supply its allocated rendezvous port to workers in the signed group. Check rank-zero readiness and collect per-rank logs on failure. Keep the rank-qualified handles for status and stop.

The upstream renderer can resolve override collisions differently. When comparing, record the conflicting inputs, expected v2 value and upstream result. The shipped planner follows the v2 precedence. [Full worked example](../../docs/FCS-DESIGN-V2.md) · [Workflow inputs and wrappers](../../docs/user_guide/VLLM.md)
