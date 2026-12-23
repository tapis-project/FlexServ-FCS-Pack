# Arithmetic tutorial

Run a small FlexServ Capability Pack locally and follow its calls across five
executors. The walkthrough covers the two arithmetic namespaces from sections 3
and 9 of the [v2 design](../../docs/FCS-DESIGN-V2.md). Each namespace has one
independent pack root and ZIP. The tutorial is CPU-only and uses loopback REST
and MCP services.

## Read the examples

| Pattern | Files to start with |
| --- | --- |
| Add 10 and 20 four ways | [Toolset](four-additions/io/flexserv/tutorial/sum/toolset.yaml), [REST tool](four-additions/io/flexserv/tutorial/sum/add_mathjs/tool.yaml), [MCP tool](four-additions/io/flexserv/tutorial/sum/add_remote/tool.yaml), and [linked native tools](../../../FlexServ-FCS/src/tools/io/flexserv/tutorial/sum/mod.rs) |
| Sum the four answers | [Ordered calls](four-additions/io/flexserv/tutorial/sum/sum_all/tool.yaml) and [native parallel calls](../../../FlexServ-FCS/src/tools/io/flexserv/tutorial/sum/sum_parallel.rs) |
| Compute `(((a+b)*(c-d))/e)^2` | [Ordered YAML calls](composition/io/flexserv/example/composite/arithmetic/workflows/expression_steps/tool.yaml), [BashKit composition](composition/io/flexserv/example/composite/arithmetic/workflows/expression/scripts/run.sh), and [typed Rust composition](../../../FlexServ-FCS/src/tools/io/flexserv/example/composite/arithmetic/rust/expression_native.rs) |
| Join a parallel group in ordered YAML | [Mixed tool](composition/io/flexserv/example/composite/arithmetic/workflows/expression_mixed/tool.yaml) and its [parallel child](composition/io/flexserv/example/composite/arithmetic/workflows/add_and_subtract/tool.yaml) |
| Reuse a composite | [Sequential batch](composition/io/flexserv/example/composite/arithmetic/workflows/batch/tool.yaml), [bounded parallel map](composition/io/flexserv/example/composite/arithmetic/workflows/parallel_batch/tool.yaml), and [bounded iteration](composition/io/flexserv/example/composite/arithmetic/workflows/iterate/tool.yaml) |
| Publish an agent workflow | [Scoped skill](composition/io/flexserv/example/composite/arithmetic/.skills/arithmetic/SKILL.md) and [declarative workflow](composition/io/flexserv/example/composite/arithmetic/.skills/arithmetic/workflow.yaml) |

The mixed tool hands addition and subtraction to a parallel child. After it
joins both results, the YAML tool multiplies, divides and squares in order.
BashKit and Rust have their own parallel group APIs. The declarative skill
workflow lists calls that FAE makes in order. FCS runs the parallel work inside
each called tool.

## See what belongs in the pack

- The pack author provides the `pack.yaml` inventory, toolsets, tools, scripts,
  [shared schemas](composition/io/flexserv/example/composite/arithmetic/workflows/schemas),
  [native overlay](composition/io/flexserv/example/composite/arithmetic/native/multiply/tool.yaml),
  [tool template](composition/io/flexserv/example/composite/arithmetic/templates/square.yaml) and
  [instance](composition/io/flexserv/example/composite/arithmetic/ops/square_template/tool.yaml).
  Toolset and tool policy fragments may narrow the authority supplied by the
  site. See the [toolset limit](composition/io/flexserv/example/composite/arithmetic/workflows/policy.yaml)
  and [tool policy](composition/io/flexserv/example/composite/arithmetic/workflows/expression_mixed/policy.yaml).
- The site operator provides a single [Local_site.yaml](site/Local_site.yaml).
  It defines program paths in `site.resources.sets`, permitted loopback services
  in `site.connections.connections`, policy bindings and sandbox rules in
  `site.policies`, and exact publisher approvals in `site.pack_trust`.
  The checker selects `Local`, `Linux` or `MacOS`, and partition `local`.
  It substitutes the local `bc` path, ephemeral ports and test signing material
  in a temporary copy and passes its path with `--site`.
- The job owner supplies a separate [job policy](job-policy.yaml) via
  `fcs serve --policy` for the signed run. The example narrows one tool's call
  budget and refuses one otherwise available tool. Credentials are generated
  for each run.

## Run the walkthrough

Install Python with PyYAML and cryptography, host `bc`, and a Linux Bubblewrap
installation that supports unprivileged sandboxing. Build FCS from a sibling
checkout with its tutorial natives enabled.

```sh
cargo build --manifest-path ../FlexServ-FCS/Cargo.toml --locked \
  --features arithmetic-tutorials --bin fcs
python3 examples/arithmetic/check.py \
  --fcs ../FlexServ-FCS/target/debug/fcs --isolation bwrap
```

On macOS use `--isolation basic` for the demo program's base confinement. The
checker lints both roots and signed ZIPs, then calls the tools through the
authenticated public MCP endpoint. It verifies four results of 30, two sums of
120, and each composition's result of 225. It checks trace overlap and join
ordering, nested work and task handles, skill file digests, and policy denial.
The report distinguishes the source and the archive runs.

The expression tools take `{"a":2,"b":3,"c":10,"d":4,"e":2}`. The serial
`workflows.expression_steps` and native `rust.expression_native` calls return
`{"value":225}`. The BashKit `workflows.expression` and YAML
`workflows.expression_mixed` calls return an accepted task with a `handle`.
Pass that handle in `{"handle": ...}` to `io.flexserv.base.task.status`, `io.flexserv.base.task.result` or
`io.flexserv.base.task.cancel`. The checker exercises cancellation while the task is waiting on
the loopback provider. Each arithmetic tool ID starts with
`io.flexserv.example.composite.arithmetic.`.

After editing a pack file, refresh its inventory with
`python3 scripts/package_pack.py --refresh examples/arithmetic/composition` or
`python3 scripts/package_pack.py --refresh examples/arithmetic/four-additions`.
The checker uses a fresh test signing key and approves the resulting archives
for its temporary site. See [pack releases](../../docs/developer/RELEASES.md)
for protecting publisher signing keys and pinning release artifacts.
