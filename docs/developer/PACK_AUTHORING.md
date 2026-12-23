# The FCS Pack Author's Handbook

An FCS pack can ship a callable tool, the instructions an agent needs to use it, and the Gateway view through which a person runs it. This book builds all three around one small example, `org.example.greeting`. By the last lab you will have a signed ZIP, a tool that returns a known value, a discoverable workflow, and a two-panel UI. The same packaging and discovery mechanisms serve Cluster, Model, and Four additions.

## Start here

| If you want to… | Start with |
| --- | --- |
| Produce your first pack from an empty directory | [1. Build your first pack](FIRST_PACK.md) |
| Look up a YAML field, its default, or which body accepts it | [Pack inventory](FIRST_PACK.md#read-the-inventory) · [2. Toolset and tool YAML](YAML_REFERENCE.md) |
| Write custom logic, compose tools, run a script, or introduce a native operation | [3. Implement custom logic](CUSTOM_LOGIC.md) |
| Teach an agent a multi-tool procedure and publish its resources | [4. Runtime skills and workflows](RUNTIME_SKILLS.md) |
| Give a pack its first clickable Gateway UI | [5. Build the greeting Workbench](GREETING_WORKBENCH.md) |
| Look up UI syntax, check view ownership or plan a NativeShell component | [6. Workbench language and component catalog](WORKBENCH_LANGUAGE.md) |
| Sign a release, exercise a real call, or test a live addition and a restart | [7. Qualify and install a pack](QUALIFY_A_PACK.md) |

For a hands-on first pass, run chapters **1 → 4 → 5 → 7** in one shell from the FlexServ-FCS-Pack repository root. Chapters 2, 3 and 6 are references and extension exercises. Start with Python 3, PyYAML and a matching `fcs` binary. The signing lab uses Python `cryptography`. The UI lab's two offline checks use Python `jsonschema`, Node.js 24 and an adjacent FlexServ-UI checkout on `main`. A managed, authorized job is needed for the final Gateway installation exercise. The greeting itself needs no GPU, external service or production signing key.

## Follow one button click

Suppose a reader clicks **Read greeting**. The pack describes the button in a file at `.skills/gateway-ui/workbench.json`. The connected NativeShell app reads that file as a verified MCP resource and resolves the button's tool name against the contributing namespace. When the reader clicks, the app submits a tool call through the Gateway with that reader's authorization. FCS validates the input, dispatches the pack tool on the selected rank and returns the structured result. The document renderer displays it. Editing the button's label is a UI manifest change. Changing what the tool computes belongs in its implementation. Expanding the caller's access belongs to the site or job owner.

| Artifact or term | Owner and responsibility |
| --- | --- |
| Namespace and toolset | A publisher owns a dotted namespace. The directory tree identifies the toolset and tool. `org/example/greeting/catalog/greet/tool.yaml` produces `org.example.greeting.catalog.greet`. Treat published IDs as part of the API. |
| Tool and native contract | A tool declares the input a caller sends, the result it can expect, and the operations needed to produce it. A native implementation is compiled into FCS. Inspect the contracts of the binary that will run the ZIP. |
| Inventory and signed archive | `pack.yaml` inventories payload files. The packaging tool refreshes their digests. The signature, site approval and exact inventory digest connect a release to a trusted publisher. |
| Rank, job and catalog | A rank is a running FCS member. Each rank compiles its verified packs and dependencies into an effective catalog. The job identifies its pinned and optional namespaces. Grants determine which tools and resources a caller can discover and use. |
| Runtime skill and workflow | A published `SKILL.md` guides a client. A `workflow.yaml` can describe executable steps, inputs and choices. A skill's physical owner limits which tools the workflow can call. |
| Workbench and renderer | A signed namespace resource declares views and actions. The host renders ordinary `document` views for any admitted namespace. Specialized renderers have explicit placement and ownership contracts. |

The name of one capability changes form at a few interfaces. In this book the pack ID is `org.example.greeting`, the workflow call is `catalog.greet@1`, the public UI tool action is `org.example.greeting.catalog.greet`, the skill directory URI is `skill://org.example.greeting/read-greeting` and the resolved editor ID is `org.example.greeting:reader`. Keeping these identifiers straight prevents a valid definition from vanishing at the next layer.

## Decide what to extend

| Requirement | Extension point | Working example |
| --- | --- | --- |
| Ship read-only records with a tool | Inventory a data file and call a bundled native reader from the tool. | [Cluster view catalog](../../packs/workbench-cluster/io/flexserv/ui/cluster/catalog/views) |
| Validate inputs, call several tools and transform their results | Define a YAML composite with pinned callees and an explicit result. For parallel work inspect each branch and its join. | [Arithmetic compositions](../../examples/arithmetic/README.md) |
| Contact a service or perform a site-specific operation | Use a supported request or runner and declare the required dependencies and grants. If the binary lacks the primitive, extend and qualify FCS alongside the pack. | [Tapis toolsets](../../packs/tapis/io/tapis) · [Tapis upload walkthrough](../../examples/tapis-upload/README.md) |
| Guide a multi-rank download | Put the procedure in a namespace skill and review the dispatch, result shape and verification step for each tool. | [Model download workflow](../../packs/model/io/flexserv/model/.skills/download-model/workflow.yaml) |
| Add navigation, a typed form, or a tool result | Compose a `document` from text, local links and tool actions. | [Four additions](../../examples/arithmetic/four-additions) |
| Present a custom interactive widget | Add a NativeShell renderer in FlexServ-UI, register its owner and placement, and publish the view declaration in the pack. Qualify both releases together. | [Workbench component chapter](WORKBENCH_LANGUAGE.md) |

## Configure portable defaults

Define the values an operator can change in the pack's optional
[`settings.yaml`](FORMAT.md#portable-pack-settings). Keep machine paths,
trusted keys and host grants in the site's v6 catalog. The site administrator
can change an existing typed value for one exact pack ID through the single
site override file. Test the same signed archive with and without that file.
See the [model download example](../user_guide/LOADING.md#customize-the-model-download-limit).

## Debug a pack from the outside in

| Symptom | First check | What distinguishes the cause |
| --- | --- | --- |
| The source lints, the archive fails | Compare the source and archive with the same binary and inspect the first verification error. | A stale inventory, a changed archive member, a publisher mismatch and an unapproved inventory digest require different fixes. |
| The tool is absent or unavailable | Inspect `fcs tools show` using the target pack and site, then the authenticated `tools/list` on the target rank. | Check native dependency versions, connections, runtime visibility and effective caller grants. Check the job's pinned or optional pack IDs. |
| The tool works but the skill is missing | Inspect `skills/list` and `skills/get` using the same caller. | Confirm a visible tool in scope, the physical owner, frontmatter, and that both the prose and workflow are in the inventory. |
| Settings reports zero UI packs or discovery issues | Expand Settings discovery. Check the current caller's resource listing and read the namespace's `gateway-ui/workbench.json` resource. | Direct FCS discovery tests the serving rank. Gateway resolver errors identify wrong ownership, shape, renderer grants or missing navigation targets. A visible built-in panel alone cannot establish pack discovery. |
| A form opens but the action fails | Compare the submitted public tool name and typed arguments to `fcs tools show`. Invoke the same input through authenticated MCP. | A returned tool error puts the failure downstream of view discovery. For a failed model transfer, check the first failing tool and its site dependency before looking for bytes on disk. |
| A change seems to have no effect | Check the approved digest, ZIP filename, each rank's catalog generation and the Gateway's discovery status. | A new ID appears after all ranks confirm it. Changing an existing ID or the site YAML requires a restart. See [Gateway qualification](QUALIFY_A_PACK.md#check-a-running-gateway). |

## Use the handbook with a coding agent

This repository includes five checkout-local skills. Example requests below work as implementation briefs as well as agent prompts.

| Skill | Example brief | Evidence to ask for |
| --- | --- | --- |
| [`fcs-pack-author`](../../.agents/skills/fcs-pack-author/SKILL.md) | “Build a read-only greeting pack from scratch and show its tool contract.” | Published name, example call, source/ZIP comparison and returned value. |
| [`fcs-pack-workflow`](../../.agents/skills/fcs-pack-workflow/SKILL.md) | “Add a namespace workflow that calls the greeting tool, and show what an authorized client reads.” | Skill URI, resolved call, metadata, resource bytes and digests. |
| [`fcs-pack-workbench`](../../.agents/skills/fcs-pack-workbench/SKILL.md) | “Add a tab that opens a greeting reader. Reuse an existing renderer.” | Validated manifest, resolved target, tool arguments and observed action result. |
| [`fcs-pack-qualify`](../../.agents/skills/fcs-pack-qualify/SKILL.md) | “Qualify this archive, add it to a test job and verify a fresh run without it.” | Approved digest, authenticated result, initial and final catalogs, behavior of the base pack and the removed action. |
| [`fcs-extension-review`](../../.agents/skills/fcs-extension-review/SKILL.md) | “Review the extension of this pack against the security rules before I sign it.” | Every finding by rule, file and line, the verdict, and the report under `scan-reports/`. |

## Capstone

Build a pack for a second read-only dataset. Give it a tool with an input parameter and a documented validation failure, a workflow that uses the value, and a two-view UI with an editable field. Hand another developer the ZIP, the expected input/output, its public verification material and a list of its dependencies. They should be able to approve it in a test site, add its ID while Cluster stays active, verify its absence after a restart without it, and identify which layer rejected a deliberately invalid sample. Use the [release guide](RELEASES.md) when that tested pack is ready to publish.
