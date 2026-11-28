# Select, verify and load Packs

This catalog targets the current `flexserv-capability-server` and the v1 pack
format. Compatibility depends on the actual schemas and native contracts,
not just a matching version number. Validate with the exact installed binary.
Host polling approvals also bind that binary and the selected dependencies.

## Select a payload

| Release ZIP | Namespace | Use it for |
| --- | --- | --- |
| `tapis-pack.zip` | `io.tapis` | Tapis REST callers and provisioning workflows, with their SSH and path helpers. |
| `vllm-pack.zip` | `edu.utexas.tacc.deployment.vllm` | Reviewed vLLM deployment and shared Hugging Face model download. |

The two archives have disjoint namespaces and can be selected independently or
together. `pack/` is the combined source payload. Do not load it alongside split
copies of the same definitions. FCS accepts one to sixteen Pack paths and rejects
namespace, version or ownership conflicts.

From this repository root, inspect the combined source locally:

```sh
FCS="$PWD/../FlexServ-FCS/target/debug/flexserv-capability-server"
"$FCS" --pack pack --allow-unsigned-demo --check-pack
```

This deliberately selects local demo trust. The check verifies inventory,
schemas, dependencies and registry construction without executing tool steps.
It does not contact Tapis, install SSH keys, download models or start inference.

## Approve the exact bytes

Each payload's `checksums.sha256` covers every regular payload file except itself.
For approved deployment, the host supplies the SHA-256 of that inventory file via
`--approved-checksums`. A ZIP's `.sha256` sidecar hashes the complete ZIP bytes;
use that approved value with `--approved-zip-sha256` as well.

```sh
: "${PACK_ZIP:?Set the approved release ZIP path}"
: "${INVENTORY_SHA256:?Set the reviewed inventory SHA-256}"
: "${ZIP_SHA256:?Set the reviewed whole-archive SHA-256}"
"$FCS" --pack "$PACK_ZIP" --approved-checksums "$INVENTORY_SHA256" \
    --approved-zip-sha256 "$ZIP_SHA256" --check-pack
```

The inventory digest hashes the internal inventory bytes, not its listed files
individually or the outer ZIP. Use repeated `--pack`/inventory pins in matching
order, and ZIP pins in ZIP-path order. Do not combine approved pins with demo
mode. A directory payload needs an approved inventory pin or explicit demo mode.

`pack-source.json` records source commits and Pack versions;
`release-assets.sha256` covers the published asset set. Checksums detect changed
bytes and bind a selection. An archive and checksum hosted by the same publisher
do not independently establish publisher identity. Keep the reviewed release and
its approved digests with the deployment record.

## Configure and run

Loading a verified Pack supplies definitions. Execution additionally needs the
actual principal/tool grants, host filesystem/program/network policies and any
SSH, vault or deployment profiles required by the selected workflow. Regenerate
host approvals after changing Packs or binaries; copied observation pins may be
stale even when public input schemas are unchanged.

Use [FCS configuration](../../../FlexServ-FCS/docs/user_guide/CONFIGURATION.md)
for Tapis resource/policy generation and the current scanner identity,
`io.tapis.access.credentials.scan_to_secret`. That wrapper calls native
`io.tapis.ops.scan_to_secret`; it does not expose captured credentials as ordinary
workflow results.

For managed jobs, `--prepare-packs REQUEST.json` stages selected release assets
or local ZIPs and returns their paths/digests. See
[FCS Pack preparation](../../../FlexServ-FCS/docs/user_guide/PACKS.md#prepare-job-scoped-releases)
and [distributed startup](../../../FlexServ-FCS/docs/user_guide/DISTRIBUTED_MCP.md).
Successful validation does not certify tenant credentials, site scheduling,
real-model inference or accelerator readiness.
