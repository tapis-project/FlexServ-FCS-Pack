# Maintain and validate the catalog

Use Python with PyYAML, jsonschema and cryptography installed. The adjacent FCS repository's
`tests/requirements.txt` holds reviewed versions. Validation also needs the FCS
binary that will load the packs.

## Change a definition

Edit each pack's tool definitions in its namespace directory. The catalog test fixture enumerates the expected tool IDs. A new tool is a new directory with a `tool.yaml`,
exactly one level below its toolset. A new toolset is a new directory with a
`toolset.yaml`, exactly one level below the namespace directory. When you add or
remove a tool, update [`tests/catalog-tools.txt`](../../tests/catalog-tools.txt).

After any change, rewrite the changed root's `pack.yaml`:

```sh
python3 scripts/package_pack.py packs/tapis --refresh
python3 scripts/package_pack.py packs/model --refresh
python3 scripts/package_pack.py packs/vllm --refresh
python3 scripts/package_pack.py packs/sglang --refresh
```

Each command prints the new pack digest, the SHA-256 of `pack.yaml`. Check a root
without changing it:

```sh
python3 scripts/package_pack.py packs/tapis
```

Review the definition, dependency and privilege changes before approving the refreshed digest. Follow the [site's approval mode](PACK_SIGNING.md#approve-a-release), lint
the signed archive against the selected site YAML and inspect the resolved
dependencies. For a pack added during a job, [withdraw it](QUALIFY_A_PACK.md#check-a-running-gateway) before installing another approved ZIP. The
launcher prepares pins for the next job. See the
[FCS host configuration guide](../../../FlexServ-FCS/docs/user_guide/CONFIGURATION.md).

## Regenerate the model and engine indexes

Use Node 22 or later, npm, and Python with PyYAML 6.0.3. Check out the pinned
vLLM recipes and SGLang Git revisions. Their defaults are the adjacent
`vllm-recipes` and `sglang` checkouts. Override either location with CLI options.

```sh
npm ci --prefix tools/model-catalog --ignore-scripts
python3 -m pip install -r tools/model-catalog/requirements.txt
python3 scripts/build_model_engine_index.py
python3 scripts/build_model_engine_index.py --check
python3 -m unittest discover -s tests -p 'test_model_engine_index.py'
```

The Python generator and locked JSX parser read pinned Git blobs. Generated
engine data keeps source paths, parsed recipe options, variants, and conditional
flag evidence. The model pack's index lists canonical Hugging Face IDs and
stable per-engine recipe IDs. Edit `model_catalog_config.json` to review task
categories or trusted publishers. The generated publisher candidates inform
that review. Update the source checkout refs in the release workflow when a
reviewed upstream pin changes. Refresh the inventories of all changed packs
after generation.

## Update the vLLM launch recipe catalog

`recipe_resolve` reads the pinned offline recipe catalog at
`packs/vllm/io/flexserv/backend/vllm/deploy/recipe_resolve/conf/catalog.json`.
It is a serving projection of a full catalog built from immutable model and
renderer Git revisions plus the renderer's generated JSON schema:

```sh
: "${MODEL_REPOSITORY:?Set the local model-recipe repository}"
: "${MODEL_REVISION:?Set its full reviewed 40-character commit}"
: "${RENDERER_REPOSITORY:?Set the local renderer repository}"
: "${RENDERER_REVISION:?Set its full reviewed 40-character commit}"
: "${RECIPE_SCHEMA:?Set the matching generated JSON schema path}"
: "${RECIPE_SCHEMA_SHA256:?Set its reviewed SHA-256}"
: "${FULL_RECIPE_CATALOG:?Set the output JSON path outside packs}"
python3 scripts/vllm_recipe_catalog.py build \
    --model-repo "$MODEL_REPOSITORY" --model-revision "$MODEL_REVISION" \
    --renderer-repo "$RENDERER_REPOSITORY" --renderer-revision "$RENDERER_REVISION" \
    --schema "$RECIPE_SCHEMA" --schema-sha256 "$RECIPE_SCHEMA_SHA256" \
    --output "$FULL_RECIPE_CATALOG"
python3 scripts/vllm_recipe_catalog.py project --catalog "$FULL_RECIPE_CATALOG"
python3 scripts/package_pack.py packs/vllm --refresh
```

The builder reads pinned Git blobs, rejects ambiguous or invalid inputs and validates
the schema. It never runs recipe installation commands. `project` keeps only the
fields `recipe_resolve` serves, with source revisions and recipe hashes, and writes
the shipped `catalog.json`. Check a model's recipe identity with
`python3 scripts/vllm_recipe_catalog.py lookup --catalog "$FULL_RECIPE_CATALOG" --model HF:organization/model`.

## Build and test release payloads

Use a fresh output directory so unrelated files cannot enter the release inventory:

```sh
FCS="$PWD/../FlexServ-FCS/target/debug/fcs"                          # cargo build --bins
TUTORIAL_FCS="$PWD/../FlexServ-FCS/target/tutorials/debug/fcs"        # cargo build --bins --features arithmetic-tutorials --target-dir target/tutorials
PACK_BUILD_DIR=$(mktemp -d "${TMPDIR:-/tmp}/fcs-pack-build.XXXXXX")
python3 scripts/release_packs.py --source packs --output "$PACK_BUILD_DIR"
python3 scripts/qualify_packs.py --fcs "$FCS" --tutorial-fcs "$TUTORIAL_FCS"
python3 -m unittest discover -s tests -p '*.py'
```

To package one root by hand, name an output ZIP:
`python3 scripts/package_pack.py packs/vllm out.zip`.

The qualification script uses [Test_site.yaml](../../tests/fixtures/qualification-site/Test_site.yaml)
with the `Test` site, `CPU` system and `local` partition. It injects test signing
material and [fixture ceilings](../../tests/fixtures/qualification-site/pack-ceilings.yaml)
into a disposable copy. The ceiling table is test input only. For standalone
example templates see [arithmetic](../../examples/arithmetic/site/Local_site.yaml)
and [Tapis upload](../../examples/tapis-upload/site/Local_site.yaml).

The qualification script loads packs individually and as a bundle. It compares the
manifest from the directories to the manifest from the ZIPs and checks the catalog
ids against the definitions in the source tree. For signed release qualification
supply `--signed-archives` and the reviewed `--publisher-key`.
[Signed release qualification](RELEASES.md).

Tests cover the exact catalog and its namespaces, deterministic packaging,
refusal of a stale `pack.yaml`, links, nesting, stray files and superseded formats,
archives that carry each root unchanged, the recipe catalog builder, and publication against a mocked GitHub command (needs `bash`,
`jq`, `sha256sum`, `cmp` and `sort`; no GitHub writes).

Use the same binary for the loopback MCP fixture. The recipe checkout must contain
the pinned commit. The fixture reads each shipped skill through `skills/list`,
`skills/get`, `resources/directory/read` and `resources/read`. It compares the
published frontmatter, file sizes and digests with the pack payload, then exercises
model transfer, verification and launch planning.

```sh
python3 scripts/qualify_runtime.py --fcs "$FCS" --recipes ../vllm-recipes
```

Record the binary, site, commands and results when reporting validation. The
protected release and target-site Linux, GPU and Slurm gates qualify the deployment
itself. [Release procedure](RELEASES.md) · [Acceptance plan (§25)](../FCS-DESIGN-V2.md)
