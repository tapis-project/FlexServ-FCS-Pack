# Recipe generation for vLLM and SGLang

**Proposed decision.** Keep both upstream catalogs as the recipe sources. Build a searchable index for each backend when releasing the Pack. At request time, load one model and its shared backend rules, resolve the selection, and return one JSON object per process the caller would start. A new model using an existing source format should require only a source-pin update and a regenerated index.

The [source survey](SOURCE-SURVEY.md) records the inspected revisions, all ten vLLM layouts, SGLang snippet families, hardware mappings, and examples that affect this contract.

## Source ownership and Pack layout

The original conversion design would generate `recipes/{vllm,sglang}/index.json`, one converted file per provider/model, and reusable strategy patches. That is a convenient offline interchange format. Maintaining the converted recipes independently would give every upstream format change two places to fix. Use provider/model files as original sources or **generated references** and retain the upstream logic that computes commands. JSON exports can be regenerated from the same adapters.

The authoring directory holds this proposal. The proposed release layout follows the Pack's ToolSet and member-tool convention. The `data/<backend>/` directory is the packaged equivalent of `recipes/<backend>/`.

```text
pack/edu/utexas/tacc/deployment/vllm/recipes/
  toolset.yaml                         # edu.utexas.tacc.deployment.vllm.recipes
  generate/                            # edu.utexas.tacc.deployment.vllm.recipes.generate
    tool.yaml
    schemas/{input,output}.json
    scripts/                           # verified entry point and bundled headless adapters
    skills/recipes/SKILL.md
    data/
      sources.lock.json                # repositories, roots, revisions, adapter and schema pins
      hardware.json                    # generated shared SKU/architecture evidence
      vllm/
        index.json
        models/<provider>/<model>.yaml # original files, source case preserved
        strategies/<strategy>.yaml     # original layout descriptions
        strategies/index.json          # layout IDs, source paths and adapter capabilities
        taxonomy.yaml
        kv_store/                      # companion data for supported KV options
      sglang/
        index.json
        models/<provider>/<model>.json # locator, variant selector and quantization bindings
        sources/snippets/              # original tree, copied once including shared engines
```

For vLLM, generate a strategy descriptor for each discovered layout, including its source ID, deployment type, required topology inputs, renderer selector, and supported process roles. Read literal args, env and removals from its YAML. Return calculated values through the same renderer used for process generation. This keeps the TP/PP formula in one place.

For SGLang, several original models can point to the same config with different selectors. For vLLM, the source path identifies the recipe family and the YAML identifies its serving checkpoint. Keep a per-source path and digest, including shared renderers and relevant cookbook-page imports. Package the applicable licenses with the copied bytes. The new toolset belongs to `vllm-pack.zip`, beside the other `edu.utexas.tacc.deployment.vllm` toolsets; the directory tree is the index, so no manifest entry is needed. [Pack format](../../docs/developer/FORMAT.md) · [Current splitter](../../scripts/split_packs.py)

## Index and selection

Each backend owns an `index.json`. Within its versioned `providers` object, a provider key maps to an array of models. A model exposes its stable ID, display name, source locator, deduplicated Hugging Face checkpoint IDs in `variants`, and a `hardware` object keyed by vendor and architecture. Each architecture lists the deployment strategies and the concrete profiles on which each applies. The model file or locator keeps the detailed bindings for checkpoint, quantization, profile, node/GPU count, memory, preset, features, evidence and source cell. Store shared rules once. Index entries can refer to the same rule from several profiles.

This excerpt shows the H200 branch for one SGLang model. Clef and Clef Flash have separate entries. The source calls `balanced` a strategy, but it selects a tuning preset. The deployment shape follows the matched cell's single-node selection. [Clef config](../../../sglang/docs/src/snippets/configs/Cloudflare/clef.jsx)

```json
{
  "schema_version": 1,
  "backend": "sglang",
  "providers": {
    "Cloudflare": [{
      "id": "Cloudflare/clef-flash",
      "display_name": "Clef Flash",
      "recipe": "models/Cloudflare/clef-flash.json",
      "variants": ["Cloudflare/clef-flash"],
      "hardware": {
        "nvidia": {
          "sm90": {
            "strategies": [
              {"id": "single_node", "profiles": ["h200"], "presets": ["balanced"]}
            ]
          }
        }
      }
    }]
  }
}
```

- **vLLM identity.** Use the source directory for the provider key and retain the upstream display provider. For each variant resolve `variant.model_id` or inherit `model.model_id`. Retain variant keys and their settings even when several keys use the same checkpoint. A checkpoint lookup can match multiple families. Return the candidates when the remaining selectors cannot distinguish them.
- **SGLang identity.** Promote each cookbook model variant to an original model under its source provider. Quantization choices bind to the effective serving checkpoint, including hardware-specific overrides. Preserve both choices when FP4 and FP8 share one HF ID. A draft model, auxiliary encoder or router checkpoint belongs to its feature or role. A config without a variant dimension has one original model unless its checkpoint selector explicitly exposes multiple originals. Use the upstream selector as a stable disambiguator if two originals share an HF ID. Keep explicitly non-HF weights and source-only identities with their registry or locator.
- **Eligibility.** Compute legal selections with the same adapter used for generation. Store the source's evidence scope, such as model/profile verified, cell verified, in progress, assumed compatible, or explicitly unsupported. Track whether the adapter can produce a complete process plan separately. Keep unsupported shapes discoverable with a reason. Label modified configurations as customized and retain the evidence for the base selection.
- **Architecture deduplication.** An architecture key groups profiles for discovery. An architecture-only request can resolve if the source covers the target and all applicable profiles yield the same supported plan under the supplied constraints. Where support, checkpoint, placement, argv, or env differs, require the distinguishing profile or hardware facts and return the candidate profiles. A single H200 reference is insufficient evidence for an arbitrary SM90 card. Preserve requestable non-SM targets under their own vendor/platform keys and explicit generic scopes such as CUDA or ROCm.

## Runtime contract

The input identifies `backend`, original `model`, optional `checkpoint` and source variant or quantization selector, `hardware` (vendor, architecture, optional profile and allocation facts), and `strategy`. A topology can specify nodes, devices per node, or separate prefill/decode pools. The input can also carry a source tuning `preset`, backend feature selections, typed endpoint bindings, and ordered additional argument/env operations scoped to process roles. Fill omitted choices from compatible upstream defaults. Reject an explicit selection that the website would silently substitute.

Start with native serving processes. Keep source runtime prerequisites, image and minimum engine version, where declared, in the selection metadata. When a source only offers a container for the selected hardware, report that requirement. A later container mode must honor the source's permitted run modes and its outer Docker arguments, mounts and device flags. The engine process and its Docker wrapper are alternative representations of a launch. [SGLang run modes](../../../sglang/docs/src/snippets/_deployment.jsx) · [vLLM runtime selection](../../../vllm-recipes/src/lib/command-synthesis.js)

For example, an H200 request can select Clef Flash, change its serving port and clear an inherited environment variable. The operations and output below are the proposed API. The base cell, checkpoint, host and original port were checked against the source.

```json
{
  "backend": "sglang",
  "model": "Cloudflare/clef-flash",
  "quantization": "bf16",
  "hardware": {"vendor": "nvidia", "arch": "sm90", "profile": "h200"},
  "strategy": "single_node",
  "preset": "balanced",
  "additional": [
    {"role": "serve", "op": "set_arg", "name": "--port", "values": ["31000"]},
    {"role": "serve", "op": "unset_env", "name": "CUDA_LAUNCH_BLOCKING"}
  ]
}
```

```json
[
  {
    "id": "serve-0",
    "role": "serve",
    "placement": {"node": 0},
    "command": "sglang",
    "args": ["serve", "--model-path", "Cloudflare/clef-flash", "--host", "0.0.0.0", "--port", "31000"],
    "env": {"set": {}, "unset": ["CUDA_LAUNCH_BLOCKING"]},
    "depends_on": []
  }
]
```

The successful tool value is the array. FCS carries it in the normal execution report's `output` field. `command` names the executable. Each item in `args` is one literal argv element. `env.set` values are strings, including the empty string. `env.unset` removes names from the inherited environment. Each ID identifies one externally started process. An engine that spawns its own tensor workers gets one entry per launcher. A multi-node layout gets each node's launch entry with its own rank. Routers, cache services, and other required companions have their own entries. Use explicit dependency events, e.g. `{"id":"serve-0","event":"started"}`, where the source requires ordering. Rendezvous peers may need to start concurrently. [FCS tool output contract](../../../FlexServ-FCS/docs/developer/TOOL_DEFINITION.md)

### How overrides compose

1. **Model baseline.** Select the checkpoint, variant, hardware-specific defaults, and the applicable source cell or preset. Keep the role, positionals, flag groups and env for each process. SGLang frequently authors the baseline and topology together in a cell. Resolve that cell as a unit.
2. **Deployment strategy.** Expand the layout into roles and ranks. Apply strategy args, env, removals, and the model's overrides for that strategy and hardware. Place model-specific topology refinements in this layer. Literal YAML fields cover only part of a vLLM layout. Its renderer supplies the calculated flags.
3. **Features.** Apply the selected backend features, modes, opt-outs, and per-role exclusions in upstream order. Support operations that remove a baseline flag or unset an env variable. Honor dependencies and mutually exclusive choices. Keep client/request-only knobs out of server argv.
4. **Additional overrides.** Apply caller operations last. Replace the whole value group for a singleton flag. Offer explicit `append_arg` for a repeatable flag, `remove_arg`, `set_env` and `unset_env`. Normalize aliases such as vLLM `-tp` and `--tensor-parallel-size` within that backend's flag vocabulary. Keep ordered multi-value groups, repeated options, JSON values and positionals intact. A later environment operation supersedes an earlier operation on the same name. Require an explicit value group for extra flags of unknown arity.
5. **Bind and validate.** Resolve declared placeholders as literal data in argv/env, including addresses and interfaces. Recompute derived values such as a router's worker port from the effective engine settings. If the caller explicitly sets both ends inconsistently, return the conflicting values. Check pool size, rank placement, distinct listening ports per address, matching rendezvous peers and required artifact bindings. Return a specific error such as `needs_profile`, `missing_binding`, `inconsistent_layout`, or `unsupported_source_shape` when a complete plan cannot be formed. Include the source locator and choices that can resolve the error. A shell fragment with an unrepresented preamble or config-file prerequisite cannot yield a partial success.

Use the upstream argv where available. Where an upstream helper only returns display text, capture its arguments before shell formatting or parse a bounded literal command grammar. Joined shell strings lose quoting, flag arity, process boundaries and environment scope. In particular, vLLM's `advancedArgs` run before some feature and preset changes. Apply the FCS caller layer after backend synthesis. Where upstream defaults conflict with an explicitly selected strategy or feature, record its owned operations at their composition points and reapply them in the order above. Test such collisions separately from upstream-default parity. [vLLM synthesis](../../../vllm-recipes/src/lib/command-synthesis.js) · [SGLang playground](../../../sglang/docs/src/snippets/_playground.jsx)

## Implementing the two paths

| Phase | vLLM adapter | SGLang adapter |
| --- | --- | --- |
| Release | Read pinned model/strategy/taxonomy blobs. Reuse the existing Pack validator and matching renderer schema with a configurable model root. Generate the model index and bundle the pure renderer dependency closure. YAML may be compiled to JSON as a build cache. | Copy snippets with their original paths. Follow cookbook imports to owning pages. Generate one descriptor per original model with a pointer to its shared source and the variant selector. Bundle the model-config logic and shared command functions as plain JS. |
| Request | Resolve exact variant/profile eligibility and task or layout. Use upstream selection and synthesis for basic, per-node, P/D and companion outputs. Visit every selected rank in each pool, bind endpoints, and emit each shared service once. | Resolve exact match dimensions, optional builder or `resolveRecipe`, checkpoint, and overlays. Apply only the model's enabled playground handlers. Decode AgentX process templates and point patches where supported. For older components, extract the command/state functions and their dependencies at build time. |
| Format drift | A new YAML following the schema enters automatically. A new parallelism mode or process-return shape gets a coverage entry and a parity fixture. | Use a syntax-aware build adapter for supported component shapes. Keep callbacks such as `flags(selection)` executable in the bundle. Serializing the JS object as JSON drops them. If extraction finds a new UI dependency, identify the source in the coverage report. |

**FCS integration is the implementation dependency.** FCS 0.13 pins Bashkit 0.19 with jq, realfs and terminal enabled. A verified Bashkit step receives JSON input and may mount a separately authorized workspace. The loader binds `pack.read_json` to literal tool-relative paths. A script needs an explicit bridge to reach the copied `data/` assets. The adjacent Bashkit checkout's opt-in `node` alias runs a JS/TS subset. The release bundle must run without JSX, React, npm or Node module loading. [FCS dependency pin](../../../FlexServ-FCS/Cargo.toml) · [Step runtime](../../../FlexServ-FCS/src/framework/bashkit_runtime.rs) · [Asset binding](../../../FlexServ-FCS/src/framework/fcs_pack/loader.rs) · [Bashkit VM contract](../../../bashkit/knowledge/runtimes/zapcode-runtime.md)

For full coverage, build and test the adapter CLI under release-time Node first. Then exercise the same plain-JS bundle inside the chosen FCS VM with only the indexed model assets and shared rules from the verified Pack snapshot available read-only. This requires FCS changes for interpreter registration and verified asset access. Compare actual VM results with release-time Node before choosing the interpreter. Reusing the source JS avoids a Python port of either renderer.

A Pack-only first release can cover a bounded subset if FCS changes are deferred. Use the same build adapters to emit compact JSON process templates for explicitly enumerated source selections. Route a shard key through generated static `call.select` cases to hidden loaders, each owning its shard under its own tool directory with a literal `pack.read_json` path. All dispatch targets must expose the same resolved input/output schemas. A verified Bashkit/jq step binds ranks/endpoints and applies the final overrides. Report coverage for exactly those selections. Avoid materializing a product of every topology, numeric knob and playground setting. The current limits are 32 cases per selector, 256 KiB per JSON value, 1 MiB per file, 16 MiB expanded per Pack and 2,048 files. Keep the logical per-backend index intact for distribution and partition its lookup data for this runtime as needed. Measure the generated indexes, bundled code, shards, and worst-case output before publishing. [Dispatch contracts](../../../FlexServ-FCS/src/framework/tool_registry.rs) · [Selection limits](../../../FlexServ-FCS/src/framework/fcs_pack/model.rs) · [Value budget](../../../FlexServ-FCS/src/framework/invocation.rs) · [Pack limits](../../../FlexServ-FCS/src/framework/fcs_pack/checksum.rs)

## Release and acceptance

1. Fetch the two locked revisions in the release job, or accept local checkouts at those revisions. Record model roots, renderer/schema revisions, hardware-map digest and source file hashes. Scan both roots and classify every file. Duplicate model identities, unresolved source references and changes to previously supported shapes appear in the release diff. Reuse the Pack's pinned Git reads and duplicate-key checks. [Existing catalog builder](../../scripts/vllm_recipe_catalog.py)
2. Generate both indexes and provider/model paths deterministically. Record the counts of supported, reference-only, redirected and unhandled cases, with reasons. Assert that every advertised combination resolves through the same matching code. A new upstream model can use the existing adapter without a handwritten case. Show a small diff of changed checkpoints, hardware gates and role/flag changes when updating pins.
3. Start parity fixtures with a vLLM single engine and TP+PP head/worker, a vLLM router companion, the H100/H200 strategy split, SGLang Clef Flash, hardware-specific quantization and a playground flag removal. Add multi-node P/D, a legacy command component, an AgentX multiprocess point and a diffusion builder before advertising those families. Compare complete argv, set/unset env, placement and role count. Exercise override collisions, quoted JSON, alias and repeated flags, missing bindings and unsupported cases.
4. Run the upstream cookbook checker and compare each enabled source shape with its pinned renderer. Run the same fixtures against the packaged FCS tool, including disambiguation and error results. Rebuild twice and compare digests, refresh the inventory, split the release and run the actual FCS binary's Pack check. Command parity establishes that the generator reproduced the source. GPU qualification remains the evidence recorded for the specific upstream selection.
