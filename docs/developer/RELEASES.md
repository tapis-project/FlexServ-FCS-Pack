# Publish independent Pack releases

The order of the three releases (FCS, then the packs, then the Gateway), step by step, and what is still missing before they run: `FlexServ/docs/RELEASE_FLOW.md`.

The [v2 release contract (§§14–15)](../FCS-DESIGN-V2.md) assigns separate roles to the publisher, the approving site and the job bootstrap. A tag signs the inventory, the site approves its exact identity and primitive ceiling, and FAE pins the approved pack for each participating rank.

The Pack workflow qualifies the release pack roots against the FCS commit identified by the
repository variable `FCS_QUALIFICATION_REV`. FCS acceptance uses the reciprocal variable
`FCS_PACK_QUALIFICATION_REV`. Set these to full reviewed commit SHAs once both revisions
are available in their repositories. To qualify uncommitted paired checkouts locally, build FCS
twice in the FCS checkout, plain (`cargo build --bins`) and with the tutorial natives
(`cargo build --bins --features arithmetic-tutorials --target-dir target/tutorials`), then run
`python3 scripts/qualify_packs.py --fcs ../FlexServ-FCS/target/debug/fcs --tutorial-fcs ../FlexServ-FCS/target/tutorials/debug/fcs`.
The official packs are qualified on the plain build, as a site runs FCS; the examples and
tutorials on the second, because the arithmetic tutorials call its tutorial natives.
Configure `FCS_QUALIFICATION_READ_TOKEN` with read-only Contents access for the private
FCS checkout in the Pack workflow.

Branch and pull-request builds run the tests and produce unsigned development ZIPs. On a
`pack-v*` tag the `fcs-pack-signing` GitHub environment gates signing. Configure that
environment with required maintainer reviewers and a tag deployment rule. Its secret
`FCS_PACK_SIGNING_KEY` holds the Ed25519 private key in PKCS#8 PEM format. Its
`FCS_PACK_PUBLISHER_KEY` variable holds the approved raw 32-byte public key encoded as
unpadded base64url. Sites maintain their own copy of the public key.

The signer covers the exact bytes of each checked-in `pack.yaml`. Each release ZIP
contains the 64-byte detached signature as `pack.sig` next to the inventory. The
inventory lists each other payload file and its SHA-256. ZIP file modes are 0755 for
a tool's `bin/` entries and 0644 for data. Each archive has a whole-file SHA-256 sidecar.
`release-assets.sha256` covers the published assets.

A release publishes three groups, listed in `pack-source.json` with the source commit and, per
asset file name, the pack id, version and publisher:

| Group | Source | Asset name | Publisher |
| --- | --- | --- | --- |
| `packs`, the official packs | each root under `packs/` | `<root>-pack.zip`, or `.vsix` with an extension | `TACC` |
| `examples` | `examples/tapis-upload/pack` | `<pack id>.zip` | `FlexServ tutorial` |
| `tutorials` | `examples/arithmetic/four-additions`, `examples/arithmetic/composition`, `examples/network-view/packs/network` | `<pack id>.zip`, or `.vsix` (`edu.example.network.vsix`) | `FlexServ tutorial` |

The list of examples and tutorials is `RELEASED_EXAMPLES` and `RELEASED_TUTORIALS` in
`scripts/package_pack.py`. The same key signs all three groups. A site that runs an example or
tutorial trusts the `FlexServ tutorial` publisher with the release's public key and approves
the pack with the ceiling its example site shows (`examples/*/site/packs.yaml`). Qualification
loads each example and tutorial beside the official packs, from its source and from its signed
archive, at a site that approves it that way, and the tag's extension scan covers the
tutorial's extension too.

Pull-request jobs in both repositories sign the test archives with a new temporary key and verify the same site policy, namespace ceilings and effective connection fingerprints.

Both jobs and the protected tag job load each approved ZIP individually and execute its own tool with the standalone `fcs call` command. This runs the authenticated MCP router in-process. Live job calls use FAE over signed MCP and per-run mTLS. Qualification checks Tapis artifact receipts, vLLM host observations, model catalog lookups, paginated engine recipe browsing and the view labels returned by each workbench pack. A private test site supplies a temporary identity, the archive approvals and an empty outbound connection catalog. The fixture verifies rejected identities, a substituted publisher key and a modified model index.

FCS acceptance on Linux x86-64 and arm64 also builds a static fixture executable, signs its ZIP and deletes the pack source. The two pinned Bubblewrap jobs require an authenticated call to that executable. The probe checks its inode against `/fcs/tool/bin/probe`, reads a random value from its signed data file, and verifies that the tool directory is mounted read-only and rejects file creation. The verifier also substitutes a publisher key and alters the executable inside the archive. Both calls must fail verification. [Bundled program qualification](../../scripts/qualify_bundled_program.py)

The signing job verifies all release archives against the configured public key and test-site
ceilings with `fcs pack lint`. The publication helper checks the tag's commit, the exact
set of uploaded assets, sizes and digests before publishing the draft. On a repeat run it
compares the existing release to the current assets. [Release workflow](../../.github/workflows/build.yml)
and [publication helper](../../scripts/publish_component_release.sh).

The protected signing environment also provides `FCS_VLLM_INFRA_IMAGE`, the immutable
container reference ending in `@sha256:<digest>` for the infrastructure's vLLM 0.28.0
installation. CI runs the image's own `serve` parser with network access disabled and
publishes its canonical aliases and option kinds in `vllm-args.json`. Upgrading the
infrastructure requires changing the expected version and reviewing the regenerated spec.
Run the Pack workflow manually on the reviewed revision to generate the initial baseline or update it after an image upgrade. The protected `measure-parser` job extracts the installed parser and uploads `measured-vllm-parser/vllm-args.json`. Review those bytes and commit them as `specs/vllm/0.28.0.json`. Each tag measures the image again and compares its bytes with the committed baseline before signing. The publication job installs the same measurement into its local FCS fixture and exercises model transfer, recipe verification and launch planning.

Local qualification used vLLM `0.28.0+cpu` from the installed macOS arm64 CPython 3.12 wheel (`cp312-cp312-macosx_11_0_arm64`). Its `serve` parser exported 362 canonical options and 25 aliases with `python scripts/vllm_args.py --expect-version 0.28.0+cpu`. The reference file's SHA-256 is `4ce566416dd318b1c52beddbd78d7a0d92736ea6ba21ee1a109d52916a979016`. [macOS arm64 CPU parser snapshot](../../specs/vllm/0.28.0+cpu-macos-arm64.json)

The extractor also asks the installed `SpeculativeConfig` for its complete validation JSON Schema. The CPU build's quantization validator cannot export one, so that snapshot records `--speculative-config` as a JSON option and omits `schemas.speculative_config`. A policy referencing `vllm-args#/speculative_config` requires a verified program snapshot containing that schema. Run the same extraction in the protected image to check its installed model.

Offline checks install that reference into their fixture site. The authenticated FCS fixture resumed a partial model download, verified its digest, rejected a stale task handle, fetched the pinned recipe and composed a launch. Production ZIP inventories contain only their own pack payload files. The GPU release baseline still requires the protected infrastructure image.

The release job exports `tool-contracts.json` from site-approved signed ZIPs. It verifies
the preceding contract release's asset digests against GitHub, runs `fcs schema diff`,
and compares the parser output on an unchanged vLLM version. `contract-diff.json`
records the preceding release. A null predecessor identifies the first release carrying
these contracts.

The [combined registry reference](../../../FlexServ-FCS/docs/developer/TOOL_REFERENCE.md)
is generated from the native registry and the release pack roots. Update the reference
with changes to tool declarations or schemas and qualify the paired revisions together.

The recipe source lock records both Git blob contents and RFC 8785 digests of the parsed YAML documents. The planner verifies recipe, taxonomy and strategy values against that lock when a caller supplies them. Update it from a reviewed checkout with `uv run scripts/lock_recipe_sources.py <checkout> <commit> <FCS recipe sources.json>`. Both component CI jobs compare every pinned Git blob and its parsed value using the Rust implementation.

## Packs with an extension

A pack whose repository has `extensions/<pack id>/` is released as a `.vsix`
instead of a `.zip`: one file with the pack for FCS and its extension for the
FlexServ workbench. `pack.yaml` of such a pack lists the extension's files under
`ui`, so refreshing the inventory after changing the extension is required, and
the extension's `package.json` must carry the pack's version.
[Package layout](FORMAT.md#a-pack-as-a-vs-code-extension-package)

An extension is checked against the [security rules](EXTENSION_SECURITY.md) in
two places:

- Every build, signed or not, runs the fixed checks and refuses to package an
  extension that breaks one. Run them yourself with
  `python3 scripts/scan_extension.py --no-review`.
- On a `pack-v*` tag the `scan-extensions` job also has a Claude model review
  each extension and writes one report per pack. The signing job signs a pack
  with an extension only if its report passed and records exactly the files and
  rules being signed. The report is published in the release as
  `<root>-pack-scan.json`, and it also ships inside the package as
  `extension/scan.json`, listed under `ui` in the signed `pack.yaml`. A
  Gateway publishes a pack's extension only with a passing record under scan
  rules its site accepts (the `scan` section of the site's `packs.yaml`).

Before a tag, or for a pack you sign yourself, run the review without an API key: the
`fcs-extension-review` skill (`.agents/skills/`, also found by Claude Code through
`.claude/skills`) has `scan_extension.py --prompt` write the review as
`<pack id>.prompt.md`, has a reviewer that did not write the extension answer it, and turns the
saved answer into the report with `scan_extension.py --reviews`. `release_packs.py` accepts
that report as it does the job's.

The scan job runs in the `fcs-extension-scan` GitHub environment, which holds
the secret `ANTHROPIC_API_KEY`. It has no access to the signing key, and the
signing job does not install the API client.

A failed scan stops the release. Read the findings in the job's log or in the
`extension-scan-reports` artifact, change the extension, refresh the inventory,
and tag again. A finding you believe is wrong is settled by changing the rules
file in a reviewed commit, not by signing around the scan.

The qualification of signed archives and the publication helper treat a `.vsix`
as they treat a ZIP.
