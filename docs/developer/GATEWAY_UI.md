# Contribute a gateway view

The Gateway's own page discovers workbench descriptions in the same signed packs that publish tools and skills. The VS Code based workbench shows them as editor tabs; a pack's own workbench UI is a VS Code extension ([writing a pack's UI](WRITING_A_PACK_UI.md)). A pack supplies labels, placement and interactions. The gateway supplies the panel chrome, theme, keyboard navigation and renderers.

## Add the two resource files

Under the directory containing your namespace's `pack.yaml`, create `.skills/gateway-ui/SKILL.md` and `.skills/gateway-ui/workbench.json`. The skill filename and frontmatter name are significant. A minimal skill looks like this.

```markdown
---
name: gateway-ui
description: Open the addition tutorial in the gateway workspace.
---

See the [workbench description](workbench.json).
```

This description adds an activity to the left rail. Its button opens a calculation in the central editor. The two numeric inputs start at 10 and 20. The tool runs when the user submits **Run four additions**.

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
        {
          "type": "tool",
          "label": "Run four additions",
          "tool": "io.flexserv.tutorial.sum.sum_all",
          "fields": [
            { "name": "a", "label": "First operand", "type": "number", "required": true, "default": 10 },
            { "name": "b", "label": "Second operand", "type": "number", "required": true, "default": 20 }
          ]
        }
      ]
    }
  ]
}
```

Use a distinct lowercase local ID for each view. The gateway scopes document IDs to the owning namespace. An `open` action addresses a local ID in that manifest. Use the exact published tool name, in your pack's namespace, for a `tool` action. Each field name becomes a top-level tool input. The gateway supports string, number and boolean fields. Use `arguments` for fixed inputs and distinct `fields` names for editable inputs. Existing MCP authorization and execution policy apply. Keep credentials in the gateway or site bindings.

Set `region` to `left`, `center`, `right` or `bottom`. For editor navigation, `reuse` focuses an existing instance, `new` opens another instance and `replace` requests replacement. An action may override its target's default `open` policy. The complete four-additions example includes all four regions, a new-instance button and navigation back to the calculation. [Runnable example manifest](../../examples/arithmetic/four-additions/io/flexserv/tutorial/.skills/gateway-ui/workbench.json)

For a new pack, use the gateway's `document` renderer and its text, navigation and tool-action blocks. The model, vLLM, arithmetic and Tapis upload packs also bind specific reviewed host widgets to their owning namespaces. Those widgets retain the gateway's existing specialized forms, topology-aware interactions and result views. [Model views](../../packs/model/io/flexserv/model/.skills/gateway-ui/workbench.json) · [vLLM views](../../packs/vllm/io/flexserv/backend/vllm/.skills/gateway-ui/workbench.json)

## Install the workspace features independently

| Release archive | Gateway views | Read-only catalog tool |
| --- | --- | --- |
| `workbench-cluster-pack.zip` | Cluster, Metrics, Terminal | `io.flexserv.ui.cluster.catalog.views` |
| `workbench-inference-pack.zip` | Backends, Chat, API Console, Benchmark | `io.flexserv.ui.inference.catalog.views` |
| `workbench-tools-pack.zip` | Tool Playground, Messages | `io.flexserv.ui.tools.catalog.views` |

Each archive has its own namespace, signature and site approval. Select the desired archives during FCS job bootstrap and grant the caller visibility of each selected namespace’s `catalog.views` tool. With an empty JSON input, that tool returns the labels declared by the pack. It reads a signed local JSON asset captured by the loader. Each of these three namespaces uses an empty primitive-permission ceiling. Individual widgets still need the relevant gateway capabilities, site grants and credentials for their actions.

## Validate in your editor

Open this repository in VS Code and add the following association to your workspace settings. It applies completion and validation to pack workbench files while keeping the signed document in its required two-field format. [Version 1 JSON Schema](../schemas/gateway-ui-v1.schema.json)

```json
{
  "json.schemas": [
    {
      "fileMatch": ["**/.skills/gateway-ui/workbench.json"],
      "url": "./docs/schemas/gateway-ui-v1.schema.json"
    }
  ]
}
```

The schema checks required fields, icons, regions, action shapes and supported widget names. The gateway also checks uniqueness of view IDs, local navigation targets, uniqueness of input names across fields and fixed arguments, the pack namespace of tool actions, and each specialized widget’s owner, ID and region. Its string limits count UTF-16 code units, and tool arguments have an additional 8192-unit limit after JSON serialization. The MCP server applies the caller’s grants when the user runs a tool.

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
