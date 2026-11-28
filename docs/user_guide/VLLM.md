# Deploy vLLM

`vllm-pack.zip` holds the one vLLM tool set, `edu.utexas.tacc.deployment.vllm`.
Its tools wrap the reviewed deployment engine, the invisible native toolset
`edu.utexas.tacc.deployment.vllm.ops`, under the site's `local_vllm` deployment
profile.

| Tool | Purpose |
| --- | --- |
| `environment_inspect` | Inspect the host, accelerators and the approved runtime. |
| `recipe_resolve` | Resolve the pinned recipe for the requested model. |
| `prepare` | Validate the request, ensure the environment and resolve the model files. |
| `plan` | Reserve devices and ports and seal the exact commands shown for review. |
| `execute` | Run only the owner-bound plan revision and digest that was reviewed. |
| `monitor` | Poll a deployment, or subscribe to its events. |
| `cancel` | Cancel a pending start or stop a ready deployment. |

`prepare` and the model download run in the background: follow them with
`edu.utexas.tacc.deployment.vllm.tasks.{status, result, cancel}`, passing the returned
`workflow_id`. The executor currently supports single-node TP/PP. Download model files first
with the [model tools](MODELS.md).

Public deployment arguments cannot choose the execution directory, catalog path,
an arbitrary executable or a backend secret. Keep the owner-bound references that
`environment_inspect` and `prepare` return, and pass the exact plan revision and
digest to `execute`.

## Site runtime prerequisites

Site administrators provision the runtime before jobs use it. From this repository
root, the following command shape invokes the site's vLLM installer; set the target
system and partition and the exact reviewed package version first:

```sh
: "${FLEXSERV_SHARED_RESOURCE_DIR:?Set the approved site shared root}"
: "${FLEXSERV_SYSTEM_ID:?Set the exact site system ID}"
: "${SLURM_JOB_PARTITION:?Run on the intended compute partition}"
: "${FCS_VLLM_VERSION:?Set the exact reviewed vLLM package version}"
(
    cd ../FlexServ-Site-Configs
    sh scripts/site_init/backend_install.sh vllm "$FCS_VLLM_VERSION"
)
```

The site uv-managed Python and `flexserv-env.sh` must already be provisioned. The
installer selects the partition's environment at `virt_envs/vllm-<system>-<partition>`,
checks it and activates it for later jobs. Read the
[backend installation procedure](../../../FlexServ-Site-Configs/spec/backend_install_spec.md)
for wheel selection; loading the pack installs nothing. FCS host profiles approve
the interpreter, model paths, devices, ports and filesystem roots independently.

## Run

Follow the [reviewed deployment procedure](../../../FlexServ-FCS/docs/user_guide/DEPLOYMENT_FRAMEWORK.md)
for the inspect, prepare, plan and execute sequence. Cancel and stop keep the exact
owner, member and generation bindings: a retained PID or report is diagnostic
data, not authority to signal another process. Real models, GPUs, interconnects
and site acceptance must be verified in the real environment.
