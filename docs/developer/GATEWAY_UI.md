# Contribute a gateway view

The experimental `modular_ui` gateway discovers workbench descriptions in the same signed packs that publish tools and skills. A pack supplies labels, placement and interactions. The gateway supplies the panel chrome, theme, keyboard navigation and renderers.

## Add the two resource files

Under the directory containing your namespace's `pack.yaml`, create `.skills/gateway-ui/SKILL.md` and `.skills/gateway-ui/workbench.json`. The skill filename and frontmatter name are significant. A minimal skill looks like this.

```markdown
---
name: gateway-ui
description: Open the addition tutorial in the gateway workspace.
---

See the [workbench description](workbench.json).
```

This description adds an activity to the left rail. Its button opens a calculation in the central editor. The tool action runs only when the user selects **Add 10 and 20**.

```json
{
  "version": 1,
  "views": [
    {
      "id": "tutorial",
      "label": "Four additions",
      "icon": "layers",
      "region": "left",
      "component": "document",
      "body": [
        { "type": "open", "label": "Open calculation", "target": "calculation" }
      ]
    },
    {
      "id": "calculation",
      "label": "Addition",
      "icon": "code",
      "region": "center",
      "component": "document",
      "open": "reuse",
      "body": [
        { "type": "text", "text": "Compute the same addition four ways." },
        { "type": "tool", "label": "Add 10 and 20", "tool": "io.flexserv.tutorial.sum.sum_all", "arguments": { "a": 10, "b": 20 } }
      ]
    }
  ]
}
```

Use a distinct lowercase local ID for each view. The gateway scopes document IDs to the owning namespace. An `open` action addresses a local ID in that manifest. Use the exact published tool name, in your pack's namespace, for a `tool` action. Existing MCP authorization and execution policy apply. Keep credentials in the gateway or site bindings.

Set `region` to `left`, `center`, `right` or `bottom`. For editor navigation, `reuse` focuses an existing instance, `new` opens another instance and `replace` requests replacement. An action may override its target's default `open` policy. The complete four-additions example includes all four regions, a new-instance button and navigation back to the calculation. [Runnable example manifest](../../examples/arithmetic/four-additions/io/flexserv/tutorial/.skills/gateway-ui/workbench.json)

For a new pack, use the gateway's `document` renderer and its text, navigation and tool-action blocks. The model, vLLM, arithmetic and Tapis upload packs also bind specific reviewed host widgets to their owning namespaces. Those widgets retain the gateway's existing specialized forms, topology-aware interactions and result views. [Model views](../../packs/model/io/flexserv/model/.skills/gateway-ui/workbench.json) · [vLLM views](../../packs/vllm/io/flexserv/backend/vllm/.skills/gateway-ui/workbench.json)

## Package and check discovery

After editing the resources, refresh the inventory, verify it, and build the archive. For the example, run these commands in the pack repository.

```sh
root=examples/arithmetic/four-additions
output=$(mktemp -d)
python3 scripts/package_pack.py "$root" --refresh
python3 scripts/package_pack.py "$root"
python3 scripts/package_pack.py "$root" "$output/four-additions.zip"
```

Use the normal signing and site-approval flow for the updated digest. The arithmetic tutorial checker packages, signs and approves the example locally with its own temporary test identity. [Tutorial setup](../../examples/arithmetic/README.md) · [Release publication](RELEASES.md)

In a gateway connected to a rank with the approved pack, supply a caller credential authorized to read its MCP resources. Check `resources/list` for a namespace-owned `gateway-ui/workbench.json` under the pack's own identity. Pass that entry's URI to `resources/read`. The returned text should match the inventoried file. Open the new activity, select the action and check its result. The four-additions calculation requires the arithmetic site's tool grants and local providers.
