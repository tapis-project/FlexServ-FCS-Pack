# Qualify a pack for distribution

A useful release check answers three questions. Does the signed ZIP contain the bytes the site approved? Can an authorized caller execute a representative tool from that ZIP? Does withdrawing the pack also withdraw its Gateway resources?

## Sign the tutorial with a disposable publisher

Continue in the shell from [Build your first FCS pack](FIRST_PACK.md), with `lab`, `root`, `ns` and `FCS` set. Python needs `cryptography` and PyYAML. The following block uses the same packager and temporary key generator as CI. Everything it writes goes into the tutorial directory. The test publisher key exists in memory only.

```sh
site="$lab/site"
signed="$lab/greeting-signed.zip"
mkdir -p "$site"
PYTHONPATH=scripts python3 - "$root" "$signed" "$site" <<'PY'
import hashlib, sys
from pathlib import Path
import yaml
from package_pack import identity, package
from qualify_packs import test_signer

root, archive, site = map(Path, sys.argv[1:])
namespace, manifest = identity(root)
inventory = (root / namespace / "pack.yaml").read_bytes()
key, public = test_signer()
package(root, archive, signing_key=key)
entry = {k: manifest[k] for k in ("id", "version", "publisher")}
entry.update(sha256=hashlib.sha256(inventory).hexdigest(), ceiling={})
approvals = {"trusted_publishers": {entry["publisher"]: {"ed25519": public}}, "packs": [entry]}
(site / "packs.yaml").write_text(yaml.safe_dump(approvals, sort_keys=False))
PY
"$FCS" pack lint "$signed" --site "$site" --format json
```

The `packs` entry should report `org.example.greeting` and `trust: site-approved-signature`. The site's `sha256` covers the exact `pack.yaml` bytes. The `.zip.sha256` sidecar covers the entire archive for transport. In a real deployment the site operator obtains the public key independently and reviews the requested ceiling before approving the inventory digest. [Release process](RELEASES.md)

## Execute a signed call

The following subshell creates a private identity and grants it the local `operator` profile. It runs the standalone MCP handler without starting a network listener. The temporary bearer expires from the shell environment when the block finishes.

```sh
(
  set -eu
  umask 077
  export GREETING_TEST_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
  export FCS_BEARER_TOKEN="$GREETING_TEST_TOKEN"
  printf '%s\n' '[{"principal":"greeting-author","token_env":"GREETING_TEST_TOKEN"}]' > "$lab/identities.json"
  printf '%s\n' '{"apiVersion":"fcs.flexserv.tacc/v2","kind":"Policy","bindings":{"greeting-author":"operator"}}' > "$lab/policy.json"
  TMPDIR="$lab" SCRATCH="$lab" OUTPUT_LOG_ROOT="$lab/logs" \
    "$FCS" call org.example.greeting.catalog.greet '{}' --format json \
      --pack "$signed" --site "$site" --identities "$lab/identities.json" \
      --policy "$lab/policy.json" --network-state "$lab/network" > "$lab/result.json"
  python3 - "$lab/result.json" <<'PY'
import json, sys
from pathlib import Path
reply = json.loads(Path(sys.argv[1]).read_text())
assert reply == {"message": "Hello from FCS"}, reply
print(reply["message"])
PY
)
```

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
| Move the finished source under `packs/<slug>` and refresh that root's inventory. | `scripts/release_packs.py` emits `<slug>-pack.zip`, or `<slug>-pack.vsix` when it has an extension. Compare source and archive manifests with the same FCS binary. |
| Register the namespace in `NAMESPACES` and maintain the exact tool list. | [Release catalog test](../../tests/test_release_packs.py) · [Expected tool IDs](../../tests/catalog-tools.txt) |
| Include the root in `PACK_ROOTS`, add its reviewed primitive ceiling, and exercise a representative signed call from its own archive. | [Qualifier and signed call cases](../../scripts/qualify_packs.py) · [Fixture ceilings](../../tests/fixtures/qualification-site/pack-ceilings.yaml) |
| Run pack tests and the release qualifier against a compatible FCS revision. | From the Pack checkout run `python3 -m unittest discover -s tests -p '*.py'` and `python3 scripts/qualify_packs.py --fcs "$FCS" --tutorial-fcs "$TUTORIAL_FCS"`, with `$FCS` a plain FCS build and `$TUTORIAL_FCS` one built with `--features arithmetic-tutorials` ([Maintenance](MAINTENANCE.md)). Record the tested revisions, digests, and observed result. |

The production publisher uses the protected tag workflow. A tutorial signature establishes trust only in its temporary site. [Release procedure](RELEASES.md) · [CI workflow](../../.github/workflows/ci.yml)

## Check a running Gateway

Use Gateway and FCS builds with hot pack support. The site approves the signed release in its `packs.yaml`, by its trusted publisher or by its exact digest, and the Gateway caller has grants for its tool names. Start each rank with the shared `--pack-dir` and its fundamental packs pinned with `--pack`.

1. With the [connected NativeShell workbench](WRITING_A_PACK_UI.md#4-try-the-connected-workbench) open as the authorized caller, record the base tools and resources. Copy the approved archive to a temporary name in the watched directory, then rename it to end in `.zip` (or `.vsix`) on that same filesystem.
2. After the rank scan and Gateway discovery, inspect `tools/list`. For a pack contributing UI, read `skill://<namespace>/gateway-ui/workbench.json` and run its advertised action. Check the actual tool result on the intended ranks.
3. Move the ZIP out of the watched directory. Check that the base feature still works, the optional view disappears, and a fresh call or resource read for the removed pack is rejected. To test replacement, approve the new digest if the site approves by digest, and atomically replace the old ZIP at the same path.
4. The default scan interval is five seconds. `SIGHUP` requests a scan on each watching rank. **Refresh discovery** in Gateway Settings rereads the Gateway catalog. An invalid replacement can leave the last approved release in service. Check rank logs and observed catalog generations when diagnosing a delay.

For a separate browser check, run the [NativeShell live test](https://github.com/tapis-project/FlexServ-UI/blob/main/docs/connected-workbench.md) against its disposable three-worker demo. It exercises Four additions in the browser and intercepts pack writes.

For a repeatable two-rank test of Cluster → Model → Four additions → withdrawal, use the sibling Gateway checkout's `python3 tests/test_hot_packs_e2e.py` after building its UI, Gateway and arithmetic-enabled FCS. The fixture provisions those specific optional namespaces. A different pack needs its own site approval. [Gateway test runner](https://github.com/tapis-project/FlexServ/blob/feature/vscode_ui/tests/test_hot_packs_e2e.py) · [FCS loading semantics](https://github.com/tapis-project/FlexServ-FCS/blob/feature/vscode_ui/docs/user_guide/PACKS.md)
