# Prepare model files for a workflow

The model pack publishes the `download-model` skill for FAE. It takes a Hugging Face `repo_id`, a revision and the shared `model_store`. The `io.flexserv.model.hf_hub` tools resolve the revision to a commit, check storage, download each rank’s assigned files and verify their digests before publishing the completion marker. An authenticated repository can use the workflow’s `hf_token` secret input. [Workflow definition](../../packs/model/io/flexserv/model/.skills/download-model/workflow.yaml)

## Browse the catalog and engine recipes

Gateway reads the catalog when an FCS rank is ready. Call
`io.flexserv.model.catalog.search` for paginated IDs and engine references. Use
`io.flexserv.model.catalog.get` for one model. Browse parsed recipe details by
calling `io.flexserv.backend.vllm.recipes.get` or
`io.flexserv.backend.sglang.recipes.get` with the referenced model ID. Each
engine exposes `recipes.list` for paginated browsing. The response identifies
the signed pack version and digest used for that query. The catalog is
available with the model pack alone. Load the relevant engine pack on the rank
for recipe detail. The SGLang release exposes browsing tools.

## Copy between model pools

Call `io.flexserv.model.pools.promote` with a private model ID to publish a
verified public copy and preserve the private original. Use `copy_to_private`
with a public model ID for the reverse copy. The site's `private_models` and
`public_models` path sets identify the corresponding storage roots. The
admitted principal needs read access to the source and write access to the
target. Follow the signed operation's status until the copy finishes.

`hf_hub.download_shard` declares `distribute: all`. The Gateway sends it to every
rank of the run, and each rank transfers its share of the files. Use `assign: modulo`
(default) or `assign: size_balanced`. Each rank can resume partial transfers.
Each rank's row in the result's `members` holds its task handle in `output`.
FAE waits for the final successful task report from each rank before
verifying all files on rank zero. A mid-run disable takes effect at the next file
boundary. [Download contract (§21)](../FCS-DESIGN-V2.md)

The space check returns the commit directory in `steps.capacity.out.target_dir`.
Verification returns `ok`, `missing` and `mismatched`. A successful tool call can
still report `ok: false`. Inspect those paths and repeat the transfer or verification
as needed. Pass the saved directory as the deployment’s `model_dir` only after
`ok: true`, when verification has written `.flexserv-complete`.

## Reviewed model download tool

`model-pack.zip` also publishes `io.flexserv.model.models.download`. Pass its returned rank-qualified `handle` to `io.flexserv.base.task.status`, `io.flexserv.base.task.result` or `io.flexserv.base.task.cancel`. This background tool declares `distribute: all` with `world: fixed` and uses the host deployment profile. Its
members inspect the approved HF runtime, resolve one immutable manifest,
preflight shared storage, transfer assigned files and verify the selected checkpoint.
It does not start inference or install the Hugging Face SDK.

The [pack default](../../packs/model/io/flexserv/model/settings.yaml) for
`policies.downloads.max_calls` is 64. A site administrator can supply an
integer in [the site's override file](LOADING.md#customize-the-model-download-limit)
for the exact ID `io.flexserv.model`. This affects the tool's call budget
in new jobs. Existing site permissions still apply.

## Identity and repository selection for the reviewed tool

Use the implemented canonical identity grammar:

```text
<SOURCE>:<author>/<model>[@<revision>][::<artifact-selector>]
```

Sources are `HF`, `FLEX:PRI` and `FLEX:PUB`. Preserve case, requested revision and
artifact selection. A selector can identify a file, recursive directory or glob;
it cannot contain traversal or an absolute path. Examples of the parser's shape:

```text
HF:organization/model
HF:organization/model@main
FLEX:PRI:organization/model@main::weights/model.safetensors
FLEX:PUB:organization/model::weights/**
```

The artifact separator is `::`. These illustrate identity syntax, not a guarantee
that an arbitrary artifact alone satisfies checkpoint verification. In particular,
the selected HF download must include configuration, tokenizer and weights needed
by the installed verifier. Follow the actual tool's discovered parameter schema.

The [FCS parser](../../../FlexServ-FCS/src/tools/commons/deployment/provisioning/identity.rs)
defines runtime grammar. Model IDs are separate from caller-supplied filesystem
paths. The selected site resolves public models under the shared resource root's
`models/` and private models under the job user's resource root's `models/`.
Public/private describe local ownership, independently of upstream visibility.
Ordinary downloads write to approved private storage; they do not publish into
the administrator's public repository.

Host interfaces map those same roots as follows:

| Interface | Public | Private |
| --- | --- | --- |
| Site-derived paths | `public_model_repo_path` | `private_model_repo_path` |
| FCS profile | `public_repo` | `private_repo` |
| Site root in `site.variables` | `flexserv_shared_resource_dir` | `flexserv_user_resource_dir` |
| Job environment | `PUB_MODEL_REPO` | `PRI_MODEL_REPO` |

Resolve them from approved site/user configuration. An identical path string on
two nodes does not prove shared storage. Repository selection, symlink protection
and actual file-byte verification remain runtime checks. See
[site configuration](../../../FlexServ-FCS/docs/user_guide/SITE_SYSTEM_CONFIGURATION.md).

## Prepare and submit the reviewed collective

Every FCS of the run needs the reviewed `shared_hf` deployment profile, an approved
interpreter with `huggingface_hub==1.3.1`, shared private model storage, a separate
private shared coordination root, explicit download authority and sufficient disk
space. Configure credentials in each member's approved vault/process binding;
tokens, interpreter paths, ranks and destination directories are not model inputs.

An authorized Gateway call is a standard MCP `tools/call` whose `arguments` are
the tool's own input:

```json
{"model_id": "HF:organization/model"}
```

Do not select ranks: the Gateway sends the call to every member of the run and
returns one row per member in `members`. Not built yet: the tool's collective
download steps do not run under this call path, so this call does not complete
a download.

Membership and physical
ranks come from the run. Use the returned Gateway operation ID
with `gateway.operations.status`, `gateway.operations.result` or
`gateway.operations.cancel`. Observer disconnect does not cancel a transfer.

Follow the complete [collective preparation procedure](../../../FlexServ-FCS/docs/user_guide/HF_COLLECTIVE.md)
for host request fields, free-space admission, retry, physical leases, verification,
READY publication and cleanup. Preserve the immutable manifest and exact result
identity when handing model files to deployment. Download completion establishes
the checked files, not backend compatibility, GPU fit or performance.
