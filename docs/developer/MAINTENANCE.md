# Maintain and validate the catalog

Use Python with PyYAML installed; the adjacent FCS repository's
`tests/requirements.txt` holds reviewed versions. Validation also needs the FCS
binary that will load the pack.

## Change a definition

Edit the definitions under `pack/` directly; there is no generator and no index
to keep in sync. A new tool is a new directory with a `tool.yaml` under its
toolset. Keep every tool inside `io/tapis/` or `edu/utexas/tacc/deployment/vllm/`.
When you add or remove a tool, update [`tests/catalog-tools.txt`](../../tests/catalog-tools.txt).

After any change, refresh the inventory explicitly:

```sh
python3 scripts/package_pack.py pack --refresh-checksums
```

A refresh records bytes; it does not approve their behavior. Rebuild host
approvals against the selected pack and binary after a change; see the
[FCS host configuration guide](../../../FlexServ-FCS/docs/user_guide/CONFIGURATION.md).

## Update the vLLM recipe catalog

`recipe_resolve` reads the pinned offline recipe catalog at
`pack/edu/utexas/tacc/deployment/vllm/catalog/catalog.json`, a serving projection of a
full catalog built from immutable model and renderer Git revisions plus the renderer's
generated JSON schema:

```sh
: "${MODEL_REPOSITORY:?Set the local model-recipe repository}"
: "${MODEL_REVISION:?Set its full reviewed 40-character commit}"
: "${RENDERER_REPOSITORY:?Set the local renderer repository}"
: "${RENDERER_REVISION:?Set its full reviewed 40-character commit}"
: "${RECIPE_SCHEMA:?Set the matching generated JSON schema path}"
: "${RECIPE_SCHEMA_SHA256:?Set its reviewed SHA-256}"
: "${FULL_RECIPE_CATALOG:?Set the output JSON path outside pack}"
python3 scripts/vllm_recipe_catalog.py build \
    --model-repo "$MODEL_REPOSITORY" --model-revision "$MODEL_REVISION" \
    --renderer-repo "$RENDERER_REPOSITORY" --renderer-revision "$RENDERER_REVISION" \
    --schema "$RECIPE_SCHEMA" --schema-sha256 "$RECIPE_SCHEMA_SHA256" \
    --output "$FULL_RECIPE_CATALOG"
python3 scripts/vllm_recipe_catalog.py project --catalog "$FULL_RECIPE_CATALOG"
python3 scripts/package_pack.py pack --refresh-checksums
```

The builder reads pinned Git blobs, rejects ambiguous or invalid inputs and validates
the schema; it never runs recipe installation commands. `project` drops prose fields to
stay within the pack asset-size limit while keeping source revisions and recipe hashes.
Check a model's recipe identity with
`python3 scripts/vllm_recipe_catalog.py lookup --catalog "$FULL_RECIPE_CATALOG" --model HF:organization/model`.

## Build and test release payloads

Use a fresh output directory so unrelated files cannot enter the release inventory:

```sh
FCS="$PWD/../FlexServ-FCS/target/debug/flexserv-capability-server"
PACK_BUILD_DIR=$(mktemp -d "${TMPDIR:-/tmp}/fcs-pack-build.XXXXXX")
python3 scripts/split_packs.py --source pack --output "$PACK_BUILD_DIR"
"$FCS" --pack "$PACK_BUILD_DIR/tapis-pack.zip" --allow-unsigned-demo --check-pack
"$FCS" --pack "$PACK_BUILD_DIR/vllm-pack.zip" --allow-unsigned-demo --check-pack
"$FCS" --pack pack --allow-unsigned-demo --check-pack
python3 -m unittest discover -s tests -p '*.py'
```

The demo option is an explicit local inspection choice; deployment uses reviewed
[trust pins](../user_guide/LOADING.md). Check each split pack alone: success of
the combined pack does not prove that each one's dependencies close.
`--check-pack` validates definitions without running effects.

Tests cover the exact catalog and its two namespaces, deterministic packaging,
disjoint split packs that add up to the source, rejection of v1alpha3 files, the
pinned mistral.rs metadata, and publication against a mocked GitHub command
(needs `bash`, `jq`, `sha256sum`, `cmp` and `sort`; no GitHub writes).

Record the binary, commands and results when reporting validation. Packaging
success does not establish Tapis, model, GPU, Slurm or site readiness.
