# Give an FCS pack a NativeShell UI

Start with one question. What should happen when someone presses the button? Make that operation a visible FCS tool and test its input and result first. The pack describes the form in JSON. The connected FlexServ-UI app draws it with NativeShell and calls the tool through the Gateway using the current user's permissions.

**First time building a pack?** Run [Build your first pack](FIRST_PACK.md), [Give the greeting pack two tabs](GREETING_WORKBENCH.md) and [Sign and test the ZIP](QUALIFY_A_PACK.md) in one shell. If you already have a tool, follow the steps below.

## 1. Put the files beside the toolset

For a pack called `org.example.greeting`, the pack root is the directory **above** `org/`. The namespace is the dotted pack ID written as directories. Put the UI under the directory containing `pack.yaml`. Include the leading dot in `.skills`.

```text
greeting/
└── org/example/greeting/
    ├── pack.yaml
    ├── catalog/
    │   ├── toolset.yaml
    │   └── greet/
    │       ├── tool.yaml
    │       └── greeting.json
    └── .skills/gateway-ui/
        ├── SKILL.md
        └── workbench.json
```

Use this exact skill name in `SKILL.md`. A skill inside a tool or toolset has a different owner and will be skipped during UI discovery.

```markdown
---
name: gateway-ui
description: Read the installed greeting.
---

Open the [greeting reader](workbench.json).
```

## 2. Describe the tab

Save this as `workbench.json`. It adds one editor tab. The [two-tab version](GREETING_WORKBENCH.md) adds a navigation button.

```json
{
  "version": 1,
  "views": [{
    "id": "reader",
    "label": "Greeting reader",
    "icon": "message",
    "region": "center",
    "component": "document",
    "body": [
      {"type": "text", "text": "Read the greeting in this release."},
      {"type": "tool", "label": "Read greeting", "tool": "org.example.greeting.catalog.greet"}
    ]
  }]
}
```

Clicking **Read greeting** submits `{}`. The expected result includes `"message": "Hello from FCS"`. For your own tool, copy its exact name from the Gateway's `tools/list` response. The tool must belong to your pack. Keep the `@major` suffix used for internal workflow calls out of UI actions.

| What you want | What to declare | What the user gets |
| --- | --- | --- |
| Instructions | `text` block | Plain text |
| A button that opens another tab | `open` block with a local `target` | Reuse a tab, open a copy or replace a tab in this pack |
| A tool with editable inputs | `tool` block with `fields` | Text or number inputs, a True/False selector, a submit button, status and result |
| Constant inputs | `arguments` on a tool block | Visible values submitted with the fields |

See [Four additions](GATEWAY_UI.md) for editable numbers and [the field reference](WORKBENCH_LANGUAGE.md) for limits and navigation. Give each input the exact property name and type expected by the tool. Keep secrets in site bindings or the Vault. Anyone who can read the resource can read fixed arguments and defaults.

## 3. Validate and package

Run commands from FlexServ-FCS-Pack on `feature/site-v6-vista`. Use the matching FlexServ-FCS binary and an adjacent [FlexServ-UI checkout](https://github.com/tapis-project/FlexServ-UI) at the revision pinned in `FlexServ/scripts/ui-revision`. See the [greeting lab](GREETING_WORKBENCH.md#check-the-manifest-with-flexserv-ui) for copyable checks against the JSON schema and the actual workbench resolver. The resolver checks references and ownership that a JSON syntax check cannot catch.

Set `root` to the pack root, `FCS` to your binary and `lab` to a scratch directory outside the pack. After every change run

```sh
python3 scripts/package_pack.py "$root" --refresh
python3 scripts/package_pack.py "$root"
python3 scripts/package_pack.py "$root" "$lab/preview.zip"
"$FCS" pack lint "$lab/preview.zip" --allow-unsigned
```

Inspect `pack.yaml`. Both UI files belong under `files`. The preview ZIP only checks local packaging. [Sign the final ZIP and obtain site approval](QUALIFY_A_PACK.md) for the exact inventory. The site must load it on the intended workers and authorize the caller to use the tool. A valid signature alone grants no access.

## 4. Try the connected workbench

1. Ask the operator for the connected workbench URL. For a [local Gateway](https://github.com/tapis-project/FlexServ/blob/main/docs/UI.md), open the Gateway root (`/`). Use HTTPS or localhost for the browser's integrity checks. The standalone gallery in FlexServ-UI uses a separate demo catalog.
2. In **Settings**, set the **MCP token** for the test caller and press Enter. MCP is the protocol the workbench uses to find resources and call tools. Expand the UI pack count and choose **Refresh discovery**. Look for your namespace and any error.
3. Open **Greeting reader** and press **Read greeting**. Compare with the same call outside the UI. Try a missing required input on a form, switch tabs and return, then test with a caller who lacks access.
4. If you [added the pack during the job](QUALIFY_A_PACK.md#check-a-running-gateway), expand its ID in **Packs**, choose **Reload** and run the same action again. Choose **Withdraw** and confirm. Check that both the tab and tool disappear before trying another approved release.

If the tab is missing, use the same caller to check `resources/list` and `resources/read` for `skill://org.example.greeting/gateway-ui/workbench.json`. If it opens but the button fails, check the exact tool, owner and inputs in `tools/list`. See [troubleshooting](WORKBENCH_LANGUAGE.md#diagnose-an-empty-or-stale-workspace).

## Scaffold a new document

From this checkout, create a separate working tree for a small tool and a NativeShell tab. The generated tool reads the local hostname and requires host read access.

```bash
lab=$(mktemp -d)
python3 scripts/new_pack.py edu.example.greeting --title Greeting --publisher developer --root "$lab"
root="$lab/packs/greeting"
python3 scripts/package_pack.py "$root" "$lab/greeting.zip"
"$FCS" pack lint "$lab/greeting.zip" --allow-unsigned
```

Edit `edu/example/greeting/.skills/gateway-ui/workbench.json` inside the new pack. Refresh the inventory before signing. To stage the pack under a disposable publisher in a test environment, set `DEV_KEY` to the path of a raw 32-byte Ed25519 private key, and `GATEWAY_PACK_WATCH_DIR` to the Gateway's configured watch directory.

```bash
python3 scripts/dev_pack.py "$root" --key "$DEV_KEY" --into "$GATEWAY_PACK_WATCH_DIR"
```

The [local Network example](TUTORIAL_NETWORK_VIEW.md#local-gateway-demo) shows how to use the demo publisher. The helper increments the patch version on a copy, signs it and stages the ZIP atomically. The site's startup policy must allow the new ID and signature. For digest approval, [sign and approve the exact release](QUALIFY_A_PACK.md) before starting the job. For a later version under the same publisher approval, withdraw the job addition, wait for all ranks, then stage the new ZIP.

A tree, chart, terminal or custom layout needs a [reviewed change in FlexServ-UI](WORKBENCH_LANGUAGE.md#add-a-custom-nativeshell-view). A pack cannot load a gallery component by putting its name in JSON. For ordinary documents, authors need no NativeShell installation or frontend build.
