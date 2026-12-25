# Backend recipe build

Use Python 3.12 with PyYAML and jsonschema, Git, and Node 24. Install the
pinned syntax reader with `npm ci --prefix tools/model-catalog --ignore-scripts`.
Run from the pack repository:

```sh
python3 tools/recipes/build.py --vllm ../vllm --sglang ../sglang
python3 tools/recipes/build.py --vllm ../vllm --sglang ../sglang --check
```

The two commits in `sources.yaml` must be present locally. The working trees
are ignored. Only the archived source files are read. The SGLang command
renderer runs with Node's read-only permissions in a temporary directory.
Never run cookbook commands, setup scripts or model code to regenerate data.

Until the tool migration, `generated/` stages the pack separately from the
release inventory. The matching model index is `engine_model_index.json`.
Discovery includes media and example-only entries. Only schema 3 recipes
in each engine's `conf/recipes/` contain launch settings. An entry in
discovery alone does not imply the engine can launch it.

Review `coverage.json` before accepting a new pin. The generator rejects
unknown selectors and source fields in converted blocks. Unsupported blocks
such as deployment presets are counted as a whole. Every rendered command
is split into planner options, plain options and optional features, then
reassembled in source order to detect a dropped or duplicated group.

## Version files

Run each export in the corresponding engine environment. Write the output
to a temporary file and inspect stderr for classes unavailable on that
platform. A missing class does not authorize pipeline parallelism.

```sh
python3 scripts/vllm_args.py --expect-version 0.36.0+cpu --engine-version > /tmp/vllm-version.json
python3 scripts/sglang_args.py --expect-version 1.0.1 > /tmp/sglang-version.json
```

Copy the reviewed files to the matching `conf/versions/<version>.json`
without a platform suffix in the filename. Rebuild to review all unknown
options and update the pack inventory. If an export is missing the generator
writes a `recipes only` fixture. This fixture is for CPU tests and cannot
establish that the target engine accepts an option.

The Linux CPU exports committed for these pins come from vLLM 0.36.0+cpu
and SGLang 1.0.1. The latter was inspected with torch 2.14.0+cpu in the
CPU environment. Re-export in the target image before relying on GPU
support. Six vLLM classes could not be inspected (Dots3NoteForCausalLM,
Dots3NoteMTPModel, KananaVForConditionalGeneration, MistralLarge4DSparkModel,
MistralLarge4ForCausalLM and Terratorch). The SGLang CPU registry skipped
the falcon_mamba and mamba modules. The CPU parser also lacks SGLang's
TPU-specific compile options. See the source examples in coverage.json.

The conversion preserves recipe-supplied remote-code flags for the review
step. Their presence is never permission to run the model's Python code.
