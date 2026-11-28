# Publish independent Pack releases

The [release workflow](../../.github/workflows/build.yml) tests the source
catalog and runs `scripts/split_packs.py`. Pack assets are architecture-independent;
no Rust packaging executable is required. The release contains:

- Two ZIPs, one per namespace: `tapis-pack.zip` (`io.tapis`) and `vllm-pack.zip`
  (`edu.utexas.tacc.deployment.vllm`).
- A whole-archive `.sha256` sidecar for each ZIP.
- `pack-source.json`, recording the source repository, commit and Pack versions.
- `release-assets.sha256`, covering all other release assets.

The embedded `checksums.sha256` in each ZIP covers its entire payload. These
inventories serve different purposes; see [loading and trust](../user_guide/LOADING.md).

## Trigger and verification boundary

Branch pushes and pull requests build/test artifacts. A `pack-v*` tag push
publishes for that tag. A manual run publishes only when `publish_release` is
true and `release_tag` names an existing tag at the selected workflow commit.
Create and review the tag before requesting publication; the helper does not
create or move tags. Choose the tag push or the manual publication route once.

The [publication helper](../../scripts/publish_component_release.sh) verifies the
tag resolves to `GITHUB_SHA`, creates a draft when needed, and compares the exact
uploaded asset set, sizes and GitHub-reported SHA-256 digests before publishing.
A mismatched asset leaves the draft unpublished. An existing published release
must contain exactly the current bytes; reruns do not overwrite it.

Use a clean, flat build directory containing only the intended regular assets.
Keep release selection and approved digests with the deployment record. A tag,
publisher-hosted sidecar and archive consistency do not independently prove
publisher identity or host authorization. Refresh the installation's approved
pins and runtime-generated policies when selecting changed Pack or native bytes.

Run the [maintenance checks](MAINTENANCE.md) before requesting publication.
The local publication test mocks GitHub; it does not establish that an actual
Actions run or release upload succeeded.
