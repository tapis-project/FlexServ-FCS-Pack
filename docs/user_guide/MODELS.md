# Prepare model files for a workflow

The vLLM namespace publishes the `download-model` skill for FAE. It takes a Hugging Face `repo_id`, a revision and the shared `model_store`. The native `hf_hub` tools resolve the revision to a commit, check storage, download each rank’s assigned files and verify their digests before publishing the completion marker. An authenticated repository can use the workflow’s `hf_token` secret input. [Workflow definition](../../packs/vllm/edu/utexas/tacc/deployment/vllm/.skills/download-model/workflow.yaml)

The signed target group determines which ranks transfer files. Use `assign: modulo`
(default) or `assign: size_balanced`. Each rank can resume partial transfers.
FAE waits for the final successful task report from each selected rank before
verifying all files on rank zero. A mid-run disable takes effect at the next file
boundary. [Download contract (§21)](../FCS-DESIGN-V2.md)

The space check returns the commit directory in `steps.capacity.out.target_dir`.
Verification returns `ok`, `missing` and `mismatched`. A successful tool call can
still report `ok: false`. Inspect those paths and repeat the transfer or verification
as needed. Pass the saved directory as the deployment’s `model_dir` only after
`ok: true`, when verification has written `.flexserv-complete`.

## Reviewed model download tool

`vllm-pack.zip` also publishes `edu.utexas.tacc.deployment.vllm.models.download`. Pass its returned `handle` or local `workflow_id` to the namespace’s `tasks.status`, `tasks.result` or `tasks.cancel`. This background collective uses the host deployment profile. Its
selected workers inspect the approved HF runtime, resolve one immutable manifest,
preflight shared storage, transfer assigned files and verify the selected checkpoint.
It does not start inference or install the Hugging Face SDK.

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
| Tapis preparation | `public_model_dir` | `private_model_dir` |
| Job environment | `PUB_MODEL_HOST` | `PRI_MODEL_HOST` |

Resolve them from approved site/user configuration. An identical path string on
two nodes does not prove shared storage. Repository selection, symlink protection
and actual file-byte verification remain runtime checks. See
[site configuration](../../../FlexServ-FCS/docs/user_guide/SITE_SYSTEM_CONFIGURATION.md).

## Prepare and submit the reviewed collective

Every selected FCS needs the reviewed `shared_hf` deployment profile, an approved
interpreter with `huggingface_hub==1.3.1`, shared private model storage, a separate
private shared coordination root, explicit download authority and sufficient disk
space. Configure credentials in each member's approved vault/process binding;
tokens, interpreter paths, ranks and destination directories are not model inputs.

An authorized Gateway call uses the ordinary routing envelope:

```json
{
  "target": {"selector": {"role": "worker"}},
  "arguments": {"model_id": "HF:organization/model"}
}
```

Direct FCS calls supply only the inner business arguments. Membership and physical
ranks come from authenticated dispatch. Use the returned Gateway operation ID
with `gateway.operations.status`, `gateway.operations.result` or
`gateway.operations.cancel`. Observer disconnect does not cancel a transfer.

Follow the complete [collective preparation procedure](../../../FlexServ-FCS/docs/user_guide/HF_COLLECTIVE.md)
for host request fields, free-space admission, retry, physical leases, verification,
READY publication and cleanup. Preserve the immutable manifest and exact result
identity when handing model files to deployment. Download completion establishes
the checked files, not backend compatibility, GPU fit or performance.
