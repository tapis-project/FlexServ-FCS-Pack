# Deploy vLLM

The `vllm-pack.zip` release publishes the `deploy-vllm` workflow skill. In
FAE, run `download-model` from the model pack
for the selected revision, then pass its verified commit directory and the
allocated ranks to `deploy-vllm`. [Download workflow](../../packs/model/io/flexserv/model/.skills/download-model/workflow.yaml) · [Deployment workflow](../../packs/vllm/io/flexserv/backend/vllm/.skills/deploy-vllm/workflow.yaml)

The namespace wrappers `deploy.observe_rank`, `deploy.start_rank` and `deploy.wait_ready` call the core host and process tools. `deploy.observe_rank` and `deploy.start_rank` declare `distribute: all`: the Gateway sends the same call to every rank of the run, each rank runs its own branch, and the result holds one row per rank in `members`, ordered by rank. Do not select ranks for them. `deploy.wait_ready` runs on rank zero. In the deployment workflow, `recipe` and `plan` resolve inside `io.flexserv.backend.vllm`. These native toolsets ship in FCS and remain subject to site policy. The workflow passes the observed `members` and the allocations to `plan.resources@2` to assemble the input to strategy selection.
FAE supplies one allocation for each observed rank, in rank order. For
example, the following `allocations` value describes two ranks. Each has two
allocated GPU ordinals and 64 GiB of remaining cgroup memory.

```json
[
  {"gpu_ids": ["0", "1"], "free_host_memory_bytes": 68719476736},
  {"gpu_ids": ["2", "3"], "free_host_memory_bytes": 68719476736}
]
```

GPU IDs are local to each rank. Use the observed ID, UUID or ordinal string for
each allocated device. FCS compares them with the inventory on that rank. A
deployment reads the verified model’s local Transformers config and pinned recipe.
Guided mode confirms a feasible strategy even when only one fits. Automated mode
uses the first feasible entry of `strategy_prefs` with `features: []`. If none
matches, FAE reports the feasible choices and stops.

Install the matching release `vllm-args.json` as `program-specs/vllm.json` beside the site's `<Site>_site.yaml` file. FCS reads the parser snapshot at startup and includes it in the registered manifest through the policy fingerprint. The planner uses those immutable version and option definitions, so an agent can compose a launch even when host observation and program execution are denied. Starting the resulting launch requires its own execution grant.

In the selected v6 site YAML, declare the `hf` and `recipes` GET endpoints
under `site.connections.connections`. Define the shared `model_store` and
the `programs` set containing the approved `vllm` executable under
`site.resources.sets`. Configure launch grants in `site.policies` and
check the assigned service port range. The HF endpoint
must serve repository metadata with blob sizes and file digests and honor byte ranges.
Sites using a Hugging Face CDN on another origin need a site-approved same-origin mirror
or relay for downloads. Full deployment tests require the target allocation, runtime image and FAE workflow engine.

Review the proposed commands, their option sources and any optional tuning in
guided mode. The workflow then calls `deploy.start_rank@2` once with
the plan’s `targets`, a list of `{ranks, input}` where `input` is a launch
specification. The tool declares `world: fixed`. Each rank the plan names takes
its own launch and starts it; a rank the plan does not name is `skipped`. A
multi-rank launch names one master port in `world_ports.master`, the same for
every rank: rank zero binds it and the other ranks connect to it. If a rank fails,
the Gateway cancels the others and the call fails. Each rank’s row
in `members` holds its process handle in `output.handle`. Save the handles for
status, logs and stop.
`deploy.wait_ready` takes rank zero’s process handle and returns a task handle.
The workflow’s `ready_timeout` defaults to 300 seconds. The effective execution
budget can expire sooner than the requested probe timeout.
FAE waits for its final report before announcing readiness. On readiness failure,
FAE collects a bounded log tail from every started rank using the process handles.
The top-level process controls require separate authorization outside the namespace
skill. [Guided and automated procedure (§21)](../FCS-DESIGN-V2.md)

## Site runtime prerequisites

Site administrators provision the runtime before jobs use it. Follow
[site setup](../../../FlexServ-Site-Configs/README.md) to select the v6 site
file, system and partition. From this repository root, set the exact reviewed
package version and invoke the installer.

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
installer selects the partition's environment under the shared root at
`software/vllm/systems/<system>/<partition>/current/venv`,
checks it and activates it for later jobs. Read the
[backend installation procedure](../../../FlexServ-Site-Configs/spec/backend_install_spec.md)
for wheel selection. The pack uses the installed environment. FCS host profiles approve
the interpreter, model paths, devices, ports and filesystem roots independently.

## Reviewed deployment tools

Callers that already use the site's `local_vllm` profile can continue to use
the reviewed deployment protocol during the site migration. The eight tools
below call the hidden `ops` toolset. Each ID begins with
`io.flexserv.backend.vllm.deploy.`.

| Tool | Purpose |
| --- | --- |
| `environment_inspect` | Inspect the host, accelerators and the approved runtime. |
| `recipe_index` | List every generated recipe, or one model's variants and hardware profiles, from the read-only index in its `conf/` directory, with the recipes the catalog can launch. |
| `recipe_resolve` | Resolve the pinned recipe for the requested model from the read-only catalog in its `conf/` directory. |
| `prepare` | Validate the request, ensure the environment and resolve the model files. |
| `plan` | Reserve devices and ports and seal the exact commands shown for review. |
| `execute` | Submit the owner’s `plan_id`, `revision`, `digest` and `idempotency_key`. Reuse the same key for a retry of that launch. |
| `monitor` | Poll by deployment and generation. Use `stream: true` to create an owner-bound event subscription, then call `monitor` over MCP with its `subscription_id` and the preceding page’s `next_cursor` as `after`. |
| `cancel` | Cancel a pending start or stop a ready deployment. |

`prepare` runs in the background. Pass its returned `handle` or local `workflow_id` to the built-in `io.flexserv.base.task.status`, `io.flexserv.base.task.result` or `io.flexserv.base.task.cancel`. The reviewed executor supports single-node tensor and pipeline parallelism. Each of its seven tool-level prose skills is scoped to its owning `deploy.<tool>`. For a workflow across multiple tools and ranks, use the namespace-level `deploy-vllm` skill. [Prepare model files](MODELS.md)

Public deployment arguments cannot choose the execution directory, catalog path,
an arbitrary executable or a backend secret. Keep the owner-bound references that
`environment_inspect` and `prepare` return, and pass the exact plan revision and
digest to `execute`.

Follow the [reviewed deployment procedure](../../../FlexServ-FCS/docs/user_guide/DEPLOYMENT_FRAMEWORK.md)
for the inspect, prepare, plan and execute sequence. Cancel and stop keep the exact
owner, member and generation bindings: a retained PID or report is diagnostic
data, not authority to signal another process. Real models, GPUs, interconnects
and site acceptance must be verified in the real environment.
