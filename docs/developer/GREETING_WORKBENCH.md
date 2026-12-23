# Give the greeting pack two NativeShell tabs

Add a **Greetings** tab and a **Greeting reader** editor to the pack from [Build your first pack](FIRST_PACK.md). The button opens the editor. The editor calls `org.example.greeting.catalog.greet` and displays the returned value. NativeShell draws both views from the `document` declarations. An existing connected workbench needs no rebuild.

## Write the two views

From the FlexServ-FCS-Pack checkout on `feature/site-v6-vista`, continue in the same shell with `ns`, `root` and `FCS` set.

```sh
ui="$ns/.skills/gateway-ui"
mkdir -p "$ui"
cat > "$ui/SKILL.md" <<'MD'
---
name: gateway-ui
description: Open the greeting reader and run the greeting tool.
---

The connected app reads the view definitions from [workbench.json](workbench.json).
MD
cat > "$ui/workbench.json" <<'JSON'
{
  "version": 1,
  "views": [
    {
      "id": "greetings", "label": "Greetings", "icon": "message",
      "region": "center", "component": "document", "order": 10,
      "body": [
        {"type": "open", "label": "Open greeting reader", "target": "reader"}
      ]
    },
    {
      "id": "reader", "label": "Greeting reader", "icon": "code",
      "region": "center", "component": "document", "order": 20,
      "body": [
        {"type": "text", "text": "Read the greeting in the installed release."},
        {"type": "tool", "label": "Read greeting", "tool": "org.example.greeting.catalog.greet",
         "arguments": {}}
      ]
    }
  ]
}
JSON
python3 scripts/package_pack.py "$root" --refresh
"$FCS" pack lint "$root" --allow-unsigned
```

The tool name in a UI action is the published name without a major suffix. A workflow call to this same tool uses `catalog.greet@1`. The `open` block uses the local view ID `reader`. The connected app qualifies it with the contributing namespace when it resolves the manifest.

## Check the manifest with FlexServ-UI

Use Python with `jsonschema` and Node.js 24 with an adjacent FlexServ-UI checkout at the revision pinned in `FlexServ/scripts/ui-revision`. Validate the file format first. Then exercise the same owner, action, and view resolution that the browser uses.

```sh
python3 - "$ui/workbench.json" <<'PY'
import json, sys
from pathlib import Path
from jsonschema import Draft202012Validator
schema = json.loads(Path("docs/schemas/gateway-ui-v1.schema.json").read_text())
manifest = json.loads(Path(sys.argv[1]).read_text())
Draft202012Validator(schema).validate(manifest)
print([v["label"] for v in manifest["views"]])
PY
node --input-type=module - "$ui/workbench.json" <<'JS'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolveWorkbench } from "../FlexServ-UI/web/gateway/domain/workbench.js";
const owner = "org.example.greeting";
const manifest = JSON.parse(readFileSync(process.argv[2], "utf8"));
const { views, errors } = resolveWorkbench([{ owner, manifest }], []);
assert.deepEqual(errors, []);
const panel = views.find(view => view.id === owner + ":greetings");
const reader = views.find(view => view.id === panel.body[0].target);
assert.equal(reader.id, owner + ":reader");
assert.equal(reader.body[1].tool, owner + ".catalog.greet");
assert.deepEqual(reader.body[1].arguments, {});
console.log(panel.label, "opens", reader.label, "and calls", reader.body[1].tool);
JS
```

Expected result is `Greetings opens Greeting reader and calls org.example.greeting.catalog.greet`. For a failing example, change the `target` to `missing` temporarily. Schema validation accepts a syntactically valid ID, while the resolver reports that the target must exist in the same pack. Restore the original file and refresh its inventory.

## Exercise the signed UI

Sign the updated source in the [qualification lab](QUALIFY_A_PACK.md). Prepare the site's approval before starting a managed test job. Pin the archive at startup or [add its new ID through Gateway](QUALIFY_A_PACK.md#check-a-running-gateway). Give the Gateway caller access to the visible `org.example.greeting.catalog.greet` tool. Skill visibility follows the caller's access to the owner. For example, the shipping Cluster pack has a visible `catalog.views` tool. [Cluster example](../../packs/workbench-cluster/io/flexserv/ui/cluster/catalog/views/tool.yaml)

1. Confirm that every target rank reports the expected pack digest. In the [connected NativeShell app](WRITING_A_PACK_UI.md#4-try-the-connected-workbench), enter the MCP token in Settings, expand the UI pack count and select **Refresh discovery**. Verify the pack's namespace and the absence of a discovery error for its resource.
2. Open **Greetings → Open greeting reader → Read greeting**. The action should return an object containing `"message": "Hello from FCS"`. The signed-call lab checks the backend result independently.
3. If you added the ZIP through Gateway, expand `org.example.greeting` in **Packs**, choose **Reload** and run the action again. Choose **Withdraw** and confirm. If you pinned the greeting pack at startup, launch a fresh job with only the base pack instead. Verify that the base pack still works and the greeting view and tool are absent.

To add an editable field, start from a tool whose input schema accepts that named property and match its type in a `fields` entry. The [Workbench language and component catalog](WORKBENCH_LANGUAGE.md) covers field types, tab behavior, existing panels and adding a reviewed NativeShell view to FlexServ-UI. The [shipped arithmetic view](../../examples/arithmetic/four-additions) shows editable operands and a response panel.
