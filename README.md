# FlexServ Capability Pack

This repository holds the one release catalog for `flexserv-capability-server`
(FCS), in the v1 pack format. It has two namespaces and nothing else:

| Namespace | Release | Tools |
| --- | --- | --- |
| `io.tapis.*` | `tapis-pack.zip` | Tapis REST callers and the provisioning workflows built on them, with their SSH and path helpers. |
| `edu.utexas.tacc.deployment.vllm.*` | `vllm-pack.zip` | Reviewed vLLM deployment (inspect, recipe, prepare, plan, execute, monitor, cancel) and shared model download. |

Loading a pack registers definitions. It does not install a key, submit a job,
download a model or start inference.

Start with the [documentation index](docs/README.md), the
[user guide](docs/user_guide/README.md) or the [developer guide](docs/developer/README.md).

## Check the catalog

`pack/` is the combined source. From this repository root:

```sh
FCS="$PWD/../FlexServ-FCS/target/debug/flexserv-capability-server"
"$FCS" --pack pack --allow-unsigned-demo --check-pack
python3 -m unittest discover -s tests -p '*.py'
```

`scripts/split_packs.py` cuts `pack/` into the two release archives, one per
namespace. See [maintenance](docs/developer/MAINTENANCE.md) and
[release publication](docs/developer/RELEASES.md).

The native tools these definitions call (`io.tapis.ops.*`,
`edu.utexas.tacc.deployment.vllm.ops.*`, `task.*`) ship in the FCS binary; see
[FlexServ-FCS](../FlexServ-FCS/docs/README.md). Packaging success does not establish
real GPU, model, Tapis or HPC-site readiness.
