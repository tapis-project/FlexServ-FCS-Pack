# Teach an agent to use a pack

A tool publishes a callable contract. A runtime skill tells a client when and how to use one or more tools. A skill can contain prose, a machine-readable workflow, and supporting files. FCS validates and serves these resources. The FAE workflow contract describes how a compatible client interprets a selected workflow and submits calls. This lab demonstrates FCS validation and publication. Executing the workflow requires a client that implements its declared mode.

## Pick the owner

| Place the skill under the namespace at | Skill URI, before the resource filename | Calls allowed by that owner |
| --- | --- | --- |
| `.skills/<skill>/` | `skill://<namespace>/<skill>` | Visible tools in that namespace, across toolsets |
| `<set>/.skills/<skill>/` | `skill://<namespace>/<set>/<skill>` | Tools in the owning toolset |
| `<set>/<tool>/skills/<skill>/` | `skill://<namespace>/<set>/<tool>/<skill>` | The owning tool |

Choose the narrowest owner that can describe the task. Make the frontmatter name match its directory, and keep skill names distinct from sibling tools or toolsets. For calls that need a native primitive outside the namespace, expose an appropriately scoped pack tool and call that tool from the workflow. A workflow must also satisfy the caller's grants. [FCS scope and admission rules](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/docs/developer/PACK_FORMAT.md#skills-and-workflow-scope)

## Lab: publish a greeting workflow

Continue in the shell from [Build your first pack](FIRST_PACK.md). Add a namespace-owned skill with one deterministic step.

```sh
guide="$ns/.skills/read-greeting"
mkdir -p "$guide"
cat > "$guide/SKILL.md" <<'MD'
---
name: read-greeting
description: Read the greeting shipped in the installed release.
metadata:
  fcs.version: "1.0.0"
  fcs.modes: "automated"
  fcs.workflow: "workflow.yaml"
---

Run the workflow with empty inputs. Return the message from
`steps.greeting.out.message` to the caller.
MD
cat > "$guide/workflow.yaml" <<'YAML'
apiVersion: fcs.flexserv.tacc/v2
kind: Workflow
inputs: {}
steps:
  - id: greeting
    call: catalog.greet@1
    with: {}
YAML
python3 scripts/package_pack.py "$root" --refresh
"$FCS" pack lint "$root" --allow-unsigned
```

The step ID names the result. `catalog.greet@1` resolves relative to the namespace owner and pins the tool major. The empty `with` matches the tool's input contract. Expected value at `steps.greeting.out.message` is `Hello from FCS`. Lint resolves the call and checks the workflow. Execute the tool and verify its returned value in the [signed-call lab](QUALIFY_A_PACK.md). For a separate test of FAE decision-making, the shipped vLLM workflow has both guided and automated paths. [vLLM workflow](../../packs/vllm/io/flexserv/backend/vllm/.skills/deploy-vllm/workflow.yaml)

## Read and extend a workflow

| Field | What the client or loader uses it for |
| --- | --- |
| `name` and `description` in `SKILL.md` | The name is 1–64 lowercase ASCII letters, digits or hyphens. The description is 1–1024 UTF-8 bytes. Start the file with LF-delimited `---` frontmatter and keep the header payload within 8192 bytes. Keep operational instructions in the Markdown body. |
| `license`, `compatibility`, `allowed-tools` | Optional strings published with the descriptor. Use them for licensing, runtime prerequisites and tool guidance. Scoped resolution and admission enforce actual tool access. |
| `metadata` | A string-to-string map. `fcs.workflow` selects a relative file, `fcs.modes` is a space-separated list such as `guided automated`, and `fcs.version` records the skill version. Quote strings such as version numbers. The descriptor publishes the supported frontmatter. |
| `apiVersion`, `kind` | Use `fcs.flexserv.tacc/v2` and `Workflow`. |
| `inputs` | A map from each workflow input name to its JSON Schema. Describe defaults, allowed values and path or secret handling here. Use `${{inputs.name}}` to refer to a value. |
| `steps`, `id` | An ordered, nonempty sequence. Give each step a unique identifier made of lowercase letters, digits and underscores. Refer to a completed workflow step as `${{steps.<id>.out}}` or select a field below `out`. In a tool's own composite steps the child result is under `steps.<id>`. |
| `call`, `with` | Select a tool reference with `@<major>` and supply its input object. For example, the Model workflow passes the previous listing's pinned commit into the capacity and transfer steps. |
| `targets` | Optional routing on a call step. A literal list contains groups with nonempty `ranks` and optionally per-group `input`. An expression can provide groups from an earlier result. Choose only targets the tool and job admit. Consult the tool's dispatch contract before supplying a selection. |
| `guided.ask_user.choose_one`, `automated.first_match` | The choice form supplies both policies in one step. Guided mode presents the options. Automated mode matches `prefs` against `in`. Later steps can use the selected value. Copy the strategy-selection step of `deploy-vllm` for a working example. |

For the exact accepted structure inspect the [generated workflow schema](https://github.com/tapis-project/FlexServ-FCS/blob/feature/site-v6-vista/schemas/fcs-workflow.v2.schema.json). For task handles, rank aggregation, path inputs and secrets, trace the inputs and outputs across the [Model download skill](../../packs/model/io/flexserv/model/.skills/download-model/SKILL.md) and its [workflow](../../packs/model/io/flexserv/model/.skills/download-model/workflow.yaml).

## Verify the published bytes

Use an authenticated MCP client against a rank serving the signed archive. Negotiate the `io.modelcontextprotocol/skills` extension with directory-read support at initialization. In the following table `base` stands for `skill://org.example.greeting/read-greeting`.

| MCP method | Parameters | Check |
| --- | --- | --- |
| `skills/list` | `{}` | The skill descriptor's `uri` equals `base`. |
| `skills/get` | `{"uri":"<base>"}` | Name, description, workflow metadata and file inventory match the installed release. |
| `resources/directory/read` | `{"uri":"<base>"}` | Its `entries` agree with `files` in the descriptor. |
| `resources/read` | `{"uri":"<base>/workflow.yaml"}` and `{"uri":"<base>/SKILL.md"}` | File contents, byte length and SHA-256 agree with the signed inventory. |

The [runtime qualifier](../../scripts/qualify_runtime.py) implements these checks for shipped skills. As a negative exercise, temporarily point `call` at an unknown tool, refresh the inventory and lint again. Restore the valid call and refresh before signing. If a workflow is visible but a call fails, inspect the owner scope, skill URI, job membership and caller grants as well as the tool's input.

When a local rank is serving your signed greeting ZIP, you can run the same byte-for-byte checks against it. Set `RANK_MCP_ADDRESS` to its loopback host and port (for example `127.0.0.1:8181`) and `FCS_BEARER_TOKEN` to the authorized caller's token. From the Pack checkout, run:

```bash
PYTHONPATH=scripts python3 - "$lab/source" <<'PY'
import os, sys
from pathlib import Path
from qualify_runtime import check_shipped_skills
check_shipped_skills(os.environ["RANK_MCP_ADDRESS"], os.environ["FCS_BEARER_TOKEN"], Path(sys.argv[1]))
PY
```

With both the workflow and the [Gateway UI lab](GREETING_WORKBENCH.md) installed, the checker should report two skills. It compares descriptor metadata, resource URIs, sizes, hashes and contents with the source files. This checks what authenticated clients actually receive from FCS.

The repository also ships coding-agent skills for people *making* packs. They live in [the repository agent directory](../../.agents/skills) and run in a development checkout. Files in the pack's own skill tree are part of the signed release.
