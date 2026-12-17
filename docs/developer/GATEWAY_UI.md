# Four additions in NativeShell

Use this example to turn a tool with two numeric inputs into a form. For a complete first pack, see [Writing a pack UI](WRITING_A_PACK_UI.md). The [shipped tutorial](../../examples/arithmetic/four-additions) includes the tool definitions and all four documents.

## Add the two resource files

Under the directory containing your namespace's `pack.yaml`, create `.skills/gateway-ui/SKILL.md` and `.skills/gateway-ui/workbench.json`. The skill filename and frontmatter name are significant. A minimal skill looks like this.

```markdown
---
name: gateway-ui
description: Open the addition tutorial in the gateway workspace.
---

See the [workbench description](workbench.json).
```

This description adds a **Four additions** tab. Its button opens a calculation in the central editor. The two numeric inputs start at 10 and 20. The tool runs when the user submits **Run four additions**.

```json
{
  "version": 1,
  "views": [
    {
      "id": "tutorial",
      "label": "Four additions",
      "icon": "layers",
      "region": "center",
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

Use a distinct lowercase local ID for each view. The connected app scopes document IDs to the owning namespace. An `open` action addresses a local ID in that manifest. Use the exact published tool name, in your pack's namespace, for a `tool` action. Each field name becomes a top-level tool input. The gateway supports string, number and boolean fields. Use `arguments` for fixed inputs and distinct `fields` names for editable inputs. Existing MCP authorization and execution policy apply. Keep credentials in the gateway or site bindings.

Choose `center` for documents. The [shipped manifest](../../examples/arithmetic/four-additions/io/flexserv/tutorial/.skills/gateway-ui/workbench.json) exercises all four region names. The connected app presents all four as editor tabs. **Open calculation** reuses the registered tab. **Open another calculation** opens an independent copy. **Return to calculation** in **Operands** replaces the same pack’s current tab. See [navigation](WORKBENCH_LANGUAGE.md#navigation-and-editor-lifetime).

Try **10** and **20**. Four implementations each return 30, giving a total of **120**. With **4** and **3**, look for **28**. Switch tabs and return to the same calculation to check the draft. Clear a required field and run again to check validation. The **Expected result** tab contains static instructions. The live response appears under the tool button.

## Install the workspace features independently

| Release archive | Gateway views | Read-only catalog tool |
| --- | --- | --- |
| `workbench-cluster-pack.zip` | Cluster, Metrics, Terminal | `io.flexserv.ui.cluster.catalog.views` |
| `workbench-inference-pack.zip` | Backends, Chat, API Console, Benchmark | `io.flexserv.ui.inference.catalog.views` |
| `workbench-tools-pack.zip` | Tool Playground, Messages | `io.flexserv.ui.tools.catalog.views` |

Each archive has its own namespace, signature and site approval. Select the desired archives during FCS job bootstrap and grant the caller visibility of each selected namespace’s `catalog.views` tool. With an empty JSON input, that tool returns the labels declared by the pack. It reads a signed local JSON asset captured by the loader. Each of these three namespaces uses an empty primitive-permission ceiling. Individual widgets still need the relevant gateway capabilities, site grants and credentials for their actions.

## Validate the example

Run `python3 -m unittest discover -s tests -p test_gateway_ui_schema.py` from the repository root with jsonschema installed. For a new manifest use the [schema and resolver checks](GREETING_WORKBENCH.md#check-the-manifest-with-flexserv-ui), substituting your own namespace, IDs and expected actions.

The schema checks required fields, icons, regions, action shapes and supported widget names. The connected app also checks uniqueness of view IDs, local navigation targets, uniqueness of input names across fields and fixed arguments, the pack namespace of tool actions, and each specialized widget’s owner, ID and region. Its string limits count UTF-16 code units, and tool arguments have an additional 8192-unit limit after JSON serialization. The MCP server applies the caller’s grants when the user runs a tool.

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

In a gateway connected to a rank with the approved pack, supply a caller credential authorized to read its MCP resources. Check `resources/list` for a namespace-owned `gateway-ui/workbench.json` under the pack's own identity. Pass that entry's URI to `resources/read`. The returned text should match the inventoried file. Open the Four additions tab, select the action and check its result. The four-additions calculation requires the arithmetic site's tool grants and local providers.
