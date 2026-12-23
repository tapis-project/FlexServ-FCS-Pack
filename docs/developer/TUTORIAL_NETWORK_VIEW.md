# Tutorial — move the network tools to NativeShell

Build a **Network** tab with two buttons. **Read interfaces** returns the host name and interfaces. **Read link speeds** returns interface data, including speeds when the host reports them. The tools read existing observations. They do not run a traffic test.

The [complete example](../../examples/network-view) includes the tool definitions and a [Workbench document](../../examples/network-view/packs/network/edu/example/network/.skills/gateway-ui/workbench.json). This lab builds the view in a separate directory. A graphical map or a selector for individual ranks would need [host support](WORKBENCH_LANGUAGE.md#add-a-custom-nativeshell-view).

## 1. Make an isolated copy

Run each block in one shell from FlexServ-FCS-Pack on `feature/site-v6-vista`. Use Python 3 with PyYAML, jsonschema and cryptography, Node.js 24, FlexServ-UI at the revision pinned in `FlexServ/scripts/ui-revision` beside this repository and a matching FCS binary. Set `FCS` to its absolute path if necessary.

```sh
FCS=${FCS:-"$PWD/../FlexServ-FCS/target/debug/fcs"}
lab=$(mktemp -d)
root="$lab/packs/network"
ns="$root/edu/example/network"
ui="$ns/.skills/gateway-ui"
mkdir -p "$ui"
cp -R examples/network-view/packs/network/edu/example/network/nodes "$ns/"
cat > "$ns/pack.yaml" <<'YAML'
apiVersion: fcs.flexserv.tacc/v2
kind: Pack
id: edu.example.network
version: 2.0.0
publisher: developer
files: {}
YAML
```

This lab uses an isolated test publisher and a fresh inventory. Never install it alongside another release of `edu.example.network`. For a real pack, use your own namespace, publisher and version, and change the directory path and tool names together. Copy only `nodes/` into the lab so that you can author the UI files and generate a fresh inventory.

## 2. Connect the two tools

Both [interfaces](../../examples/network-view/packs/network/edu/example/network/nodes/interfaces/tool.yaml) and [link_speed](../../examples/network-view/packs/network/edu/example/network/nodes/link_speed/tool.yaml) accept an empty object. Their internal dependency is `io.flexserv.base.host.info@2`. The UI calls the pack's own public names. The site must permit host reads.

```sh
cat > "$ui/SKILL.md" <<'MD'
---
name: gateway-ui
description: Show network interfaces and link speeds on the authorized host.
---

Open the [Network tab](workbench.json).
MD
cat > "$ui/workbench.json" <<'JSON'
{
  "version": 1,
  "views": [{
    "id": "network", "label": "Network", "icon": "cluster",
    "region": "center", "component": "document",
    "body": [
      {"type": "text", "text": "Inspect the network reported by FCS."},
      {"type": "tool", "label": "Read interfaces", "tool": "edu.example.network.nodes.interfaces"},
      {"type": "tool", "label": "Read link speeds", "tool": "edu.example.network.nodes.link_speed"}
    ]
  }]
}
JSON
python3 scripts/package_pack.py "$root" --refresh
python3 scripts/package_pack.py "$root"
python3 scripts/package_pack.py "$root" "$lab/network.zip"
"$FCS" pack lint "$lab/network.zip" --allow-unsigned
```

## 3. Check the actual ZIP

Verify that the shipped file matches the [schema](../schemas/gateway-ui-v1.schema.json) and the UI accepts the two actions. The first command checks the archive. The second uses the same resolver as the connected app.

```sh
python3 - "$lab/network.zip" "$lab/view.json" <<'PY'
import json, sys, zipfile
from pathlib import Path
from jsonschema import Draft202012Validator
with zipfile.ZipFile(sys.argv[1]) as archive:
    data = archive.read("edu/example/network/.skills/gateway-ui/workbench.json")
schema = json.loads(Path("docs/schemas/gateway-ui-v1.schema.json").read_text())
Draft202012Validator(schema).validate(json.loads(data))
Path(sys.argv[2]).write_bytes(data)
PY
node --input-type=module - "$lab/view.json" <<'JS'
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {resolveWorkbench} from "../FlexServ-UI/web/gateway/domain/workbench.js";
const owner = "edu.example.network";
const manifest = JSON.parse(readFileSync(process.argv[2], "utf8"));
const {views, errors} = resolveWorkbench([{owner, manifest}], []);
assert.deepEqual(errors, []);
assert.equal(views[0].id, owner + ":network");
assert.deepEqual(views[0].body.slice(1).map(b => b.tool),
  ["edu.example.network.nodes.interfaces", "edu.example.network.nodes.link_speed"]);
console.log("Network tab and both actions resolved");
JS
```

## 4. Sign and try it

Choose one signing setup. The local Gateway creates its own demo key. A separate test site can approve a disposable key by digest. Keep the two sets of keys and approvals separate.

### Local Gateway demo

Build the [connected workbench](https://github.com/tapis-project/FlexServ/blob/feature/site-v6-vista/docs/UI.md#start-a-local-job) and the tutorial-enabled FCS first. In a second shell, start the Gateway from the FlexServ checkout. Use a private, empty directory to watch for ZIPs.

```bash
export FLEXSERV_LOCAL_PACK_DIR=$(mktemp -d)
echo "$FLEXSERV_LOCAL_PACK_DIR"
FLEXSERV_LOCAL_FCS_COUNT=2 ./run-local-with-fcs.sh
```

Back in the lab shell, set `inbox` to the directory printed above. Use the same `XDG_STATE_HOME` as the launcher. The demo approves the publisher `developer` for `edu.example.*` with host read access. Keep that publisher in the isolated `pack.yaml` from step 1. The shipped example uses a different publisher.

```bash
inbox=/path/printed/by/the/launcher
DEV_KEY="${XDG_STATE_HOME:-$HOME/.local/state}/flexserv/local-demo/publisher.ed25519"
python3 scripts/dev_pack.py "$root" --key "$DEV_KEY" --into "$inbox"
```

The helper signs a copy and stages it atomically. Gateway picks up the new ZIP. To try an update, follow step 5, edit the label in `$ui/workbench.json` and run the helper again after withdrawal. It assigns a new patch version to the copy.

### Standalone signing lab

Use the [disposable signing block](QUALIFY_A_PACK.md#sign-the-tutorial-with-a-disposable-publisher) with this lab's `root`, `lab` and `FCS`. Change the output filename to `network-signed.zip`. Before confirming the preview, verify that the ID is `edu.example.network` and the requested ceiling grants only host read access. Keep this approval confined to the lab. The [standalone site template](../../examples/network-view/site/Local_site.yaml) shows where to set the verified key and inventory digest for your own release. For deployment use your site's trusted signing and approval process.

### Check the tab

With the signed pack [loaded in a disposable job](QUALIFY_A_PACK.md#check-a-running-gateway), open the [connected app](WRITING_A_PACK_UI.md#4-try-the-connected-workbench). Verify that the caller sees both tools and the resource `skill://edu.example.network/gateway-ui/workbench.json`. Open **Network**, run each button and compare the result with a direct call to the same tool using `{}`. An unavailable speed can be null. Host information is sensitive, so keep results within the approved job.

## 5. Reload, withdraw and update the Network view

For this exercise start with Network absent from the startup pins. Use an administrator account in FlexServ-UI.

1. Choose **Packs → Install Packs…** and select your approved signed ZIP if you have not already added it. The local demo already installed it from the watched directory. Wait for all ranks to confirm the installation.
2. Expand `edu.example.network` and choose **Reload**. Verify the generation advances and the signed digest stays the same in `GET /api/packs/status`. Run both actions again. Each should still appear once.
3. Choose **Withdraw** and confirm. Wait for every rank to report the new generation without `edu.example.network`. Check that the Network tab, both tools and its workbench resource disappear. Verify that another pack still works.
4. Change the label, advance the pack version, refresh the inventory, validate and sign again. If the original trust rules permit the new release, install the new ZIP. For a new exact approval, launch a fresh job after review. Confirm the new label appears once.

Stop the disposable job when finished.
