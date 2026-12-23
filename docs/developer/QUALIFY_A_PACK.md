# Qualify a pack for distribution

A useful release check answers three questions. Does the signed ZIP contain the bytes the site approved? Can an authorized caller execute a representative tool from that ZIP? Does Gateway wait for every target rank to confirm the new release before publishing it?

## Sign the tutorial with a disposable publisher

Continue in the shell from [Build your first FCS pack](FIRST_PACK.md), with `lab`, `root`, `ns` and `FCS` set. Python needs `cryptography` and PyYAML. Use a fresh shell without inherited job configuration or digest pins. The following block creates a temporary schema v6 site for a local CPU test. Only the public key goes in the site YAML. The private key exists in memory for this signing operation.

```sh
site="$lab/Test_site.yaml"
signed="$lab/greeting-signed.zip"
export FLEXSERV_SITE_ID=Test FLEXSERV_SYSTEM_ID=CPU SLURM_JOB_PARTITION=local
PYTHONPATH=scripts python3 - "$root" "$signed" "$site" <<'PY'
import sys
from pathlib import Path
import yaml
from package_pack import identity, package
from qualify_packs import test_signer

root, archive, site = map(Path, sys.argv[1:])
_, manifest = identity(root)
key, public = test_signer()
package(root, archive, signing_key=key)
base = site.parent.resolve()
document = {
    "schema_version": 6,
    "site": {
        "id": "Test",
        "systems": {"CPU": {"partitions": {"local": {}}}},
        "variables": {
            "flexserv_shared_resource_dir": str(base / "shared"),
            "flexserv_user_resource_dir": str(base / "private"),
        },
        "resources": {"sets": {}},
        "connections": {},
        "policies": {"bindings": {"greeting-author": "operator"}},
        "pack_trust": {
            "approval": "digest",
            "trusted_publishers": {manifest["publisher"]: {"ed25519": public}},
            "approved_packs": [],
        },
    },
}
site.write_text(yaml.safe_dump(document, sort_keys=False))
PY
"$FCS" site approve --site "$site" "$signed" --format json
```

Check the proposed ID, version, publisher, manifest digest and permission ceiling. The greeting requests no primitive permissions. The preview leaves the file unchanged. After reviewing the proposal, record the exact approval, lint the ZIP and inspect the resulting trust decision.

```sh
"$FCS" site approve --site "$site" "$signed" --yes
"$FCS" pack lint "$signed" --site "$site" --format json
"$FCS" site explain --site "$site" "$signed" --format json
```

The `pack lint` report's `packs` entry should show `org.example.greeting` and `trust: site-approved-signature`. The site's `sha256` covers the exact `pack.yaml` bytes. The `.zip.sha256` sidecar covers the entire archive for transport. In a real deployment the site operator obtains the public key independently and reviews the requested ceiling before approving the inventory digest. [Release process](RELEASES.md)

## Execute a signed call

The following subshell creates a private identity. The binding in `site.policies` selects its local `operator` profile. It runs the standalone MCP handler without starting a network listener. The temporary bearer expires from the shell environment when the block finishes.

```sh
(
  set -eu
  umask 077
  export GREETING_TEST_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
  export FCS_BEARER_TOKEN="$GREETING_TEST_TOKEN"
  printf '%s\n' '[{"principal":"greeting-author","token_env":"GREETING_TEST_TOKEN"}]' > "$lab/identities.json"
  TMPDIR="$lab" SCRATCH="$lab" OUTPUT_LOG_ROOT="$lab/logs" \
    "$FCS" call org.example.greeting.catalog.greet '{}' --format json \
      --pack "$signed" --site "$site" --identities "$lab/identities.json" \
      --network-state "$lab/network" > "$lab/result.json"
  python3 - "$lab/result.json" <<'PY'
import json, sys
from pathlib import Path
reply = json.loads(Path(sys.argv[1]).read_text())
assert reply == {"message": "Hello from FCS"}, reply
print(reply["message"])
PY
  cat > "$lab/deny.yaml" <<'YAML'
apiVersion: fcs.flexserv.tacc/v2
kind: Policy
tools:
  org.example.greeting.catalog.greet: deny
YAML
  if TMPDIR="$lab" SCRATCH="$lab" OUTPUT_LOG_ROOT="$lab/logs" \
    "$FCS" call org.example.greeting.catalog.greet '{}' --format json \
      --pack "$signed" --site "$site" --identities "$lab/identities.json" \
      --policy "$lab/deny.yaml" --network-state "$lab/network" > "$lab/denial.log" 2>&1
  then
    echo "Unexpected success under the deny policy" >&2
    exit 1
  fi
  grep '2001' "$lab/denial.log"
)
```

The second call supplies an optional standalone restriction with `--policy`.
The same caller and archive now receive a permission denial (2001). Keep site
bindings and grants in the single site file. Managed jobs take job restrictions
from their bootstrap.

## Prove that changing a payload breaks verification

Give FCS a second ZIP with a changed `greeting.json` and the original signed inventory. Keep the good ZIP for comparison.

```sh
python3 - "$signed" "$lab/altered.zip" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as good, zipfile.ZipFile(sys.argv[2], "w") as altered:
    for item in good.infolist():
        data = good.read(item)
        if item.filename.endswith("/greeting.json"):
            data = b'{"message":"changed"}\n'
        altered.writestr(item, data)
PY
if "$FCS" pack lint "$lab/altered.zip" --site "$site" > "$lab/rejection.log" 2>&1; then
  echo "Unexpected success verifying the altered ZIP" >&2
  false
else
  grep -i 'digest mismatch' "$lab/rejection.log"
fi
```

## Add an official release root

The greeting ZIP is an independently signed tutorial archive. Its private test site approves the `Example` publisher. The official catalog qualifier expects the `TACC` publisher and the catalog test checks the exact set of supported roots. Keep third-party packs in their own repository or workspace and use their publisher's site approval. Follow the steps below when intentionally adding a supported official release.

| Contributor action | Evidence to review |
| --- | --- |
| Move the finished source under `packs/<slug>` and refresh that root's inventory. | `scripts/release_packs.py` emits `<slug>-pack.zip`. Compare source and archive manifests with the same FCS binary. |
| Register the namespace in `NAMESPACES` and maintain the exact tool list. | [Release catalog test](../../tests/test_release_packs.py) · [Expected tool IDs](../../tests/catalog-tools.txt) |
| Include the root in `PACK_ROOTS`, add its reviewed primitive ceiling, and exercise a representative signed call from its own archive. | [Qualifier and signed call cases](../../scripts/qualify_packs.py) · [Fixture ceilings](../../tests/fixtures/qualification-site/pack-ceilings.yaml) |
| Run pack tests and the release qualifier against a compatible FCS revision. | From the Pack checkout run `python3 -m unittest discover -s tests -p '*.py'` and `python3 scripts/qualify_packs.py --fcs "$FCS" --tutorial-fcs "$TUTORIAL_FCS"`, with `$FCS` a plain FCS build and `$TUTORIAL_FCS` one built with `--features arithmetic-tutorials` ([Maintenance](MAINTENANCE.md)). Record the tested revisions, digests, and observed result. |

The production publisher uses the protected release workflow. A tutorial signature establishes trust only in its temporary site. [Release procedure](RELEASES.md) · [CI workflow](../../.github/workflows/ci.yml)

## Check a running Gateway

Start a disposable job with a pinned base pack and a second, signed pack ID
that is absent from the starting set. Before launching, check that
`site.pack_trust` permits both releases, and that the caller has grants for the
optional tools. When using an override, set `FLEXSERV_SITE_OVERRIDES_FILE`
to the same `<Site>_override.yaml` on Gateway and every rank. A job keeps the
site, selected system and partition, override bytes and approvals it started with.

For a Gateway-managed test configure the Gateway store (`GATEWAY_PACK_DIR`),
matching checker (`GATEWAY_PACK_FCS`), startup archives (`GATEWAY_PACK_PINNED`)
and a private `fcs serve --pack-dir` for each rank. Use a fresh store for
each test job. The Gateway can also monitor its own `GATEWAY_PACK_WATCH_DIR`.

1. Record the initial tools and resources using the test caller in the [connected NativeShell workbench](WRITING_A_PACK_UI.md#4-try-the-connected-workbench).
2. Submit the signed archive to the Gateway's authenticated `POST /admin/packs?filename=greeting.zip` endpoint as the raw body, or atomically rename a completed ZIP into the Gateway watch directory. Use the Gateway as the entry point for managed jobs.
3. Check `GET /api/packs/status` with an authorized credential. Look for the requested generation and matching installed digest on every target rank. Until all ranks confirm, the new tools and workbench views must remain hidden. The base pack should remain usable.
4. Check `tools/list`, read the signed `skill://<namespace>/gateway-ui/workbench.json` resource if present, and run an advertised action. **Refresh discovery** in Settings refreshes the visible catalog. It does not reload configuration.
5. Expand the new ID in **Packs** and choose **Reload** (`POST /admin/packs/{id}/reload`). Check that the generation advances on every rank, the digest stays the same and the original action still works. Try uploading a different release with the same ID and verify that Gateway refuses it.
6. Remove dependent packs first. Choose **Withdraw** and confirm (`DELETE /admin/packs/{id}`). Both operations return HTTP 202 when accepted. Wait for every rank to report the withdrawal generation without that ID. Check that the view and tool disappear and the base tool still works. Removing a source file alone cannot unload a pack.
7. Install a different ZIP with that ID only if the original job approvals allow it. Verify the new digest and action. Launch a fresh job for new site approvals or changes to startup pins.

A standalone FCS can watch its own `--pack-dir` for new signed IDs. Restart
that server to change or remove a release. See [loading and trust](../user_guide/LOADING.md) and
[FCS pack operations](../../../FlexServ-FCS/docs/user_guide/PACKS.md).
