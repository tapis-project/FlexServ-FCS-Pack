# Maintain the mistral.rs CLI reference catalog

The [versioned JSON catalog](catalogs/mistralrs-0.9.5.json) is developer reference
data checked by this repository's tests. The release Pack currently publishes
Tapis, vLLM and HF workflows; it does not publish a mistral.rs deployment ToolSet.
The reference metadata does not implement a Gateway wizard or an FCS launcher.

## Source pin and coverage

The catalog targets upstream `0.9.5`, commit
`465191d0b0a7e2432d327b0de06204ab3f94d3a2`, for the flat `mistralrs serve` command.
It records 85 serve-specific and four inherited global configuration options,
plus two informational flags. Nine configuration options require the upstream
`code-execution` feature. Aliases count with their canonical option, once.

Each flag retains syntax/aliases, labels, descriptions, value types/bounds,
upstream CLI defaults, omission behavior, prerequisites/conflicts, model/build
applicability, UI metadata and paths into the pinned upstream source. `null`
defaults do not imply a disabled runtime feature. Preserve the distinction
between unset, explicitly supplied and policy-selected values.

## Separate metadata from execution authority

`launch_policy` records single-node scope, `MISTRALRS_NO_NCCL=1`, prohibited
`RING_CONFIG`/`MISTRALRS_MN_*` variables and scheduler-bound GPU visibility.
Those are catalog policy values, not evidence that a runtime currently enforces
them. Compiler/accelerator, model, memory and credential checks require an actual
reviewed execution integration.

Keep upstream defaults separate from proposed application policy. Argument
encoding is an argv array plus a separate environment map. Omit unset options
instead of materializing displayed defaults; booleans emit switches only when
true, repeated options retain their values, and JSON stays one argument.
Treat sampling parameters as inference request data rather than copying unrelated
interactive command flags into serving metadata.

The catalog's quality/balanced/speedy presets remain distinct from upstream
tuning. Tuning estimates, quantization choice and device-memory sums do not
prove fit or throughput. Preserve requested checkpoint identity and record any
selected artifact explicitly. This reference is not permission to run a tune,
download, installation or serving command.

## Validate and update

```sh
python3 -m unittest discover -s tests -p 'test_mistralrs_catalog.py'
```

Tests check option uniqueness/counts, relationships, feature gates, defaults and
policy metadata. When an adjacent `mistral.rs` source checkout exists, additional
checks require its HEAD to match the pin and compare its generated serve/global
references and Rust definitions. A changed upstream checkout requires a reviewed
catalog update; do not remove the parity check to conceal a version mismatch.

Review source paths, default/omission semantics, build features and conflicts
before changing the versioned catalog. Validate an execution integration and
real-model/device behavior separately before documenting it as available.

Site image provisioning is maintained independently by
[FlexServ-Site-Configs](../../../FlexServ-Site-Configs/spec/backend_install_spec.md).
Its current mistral.rs installer pulls a versioned Apptainer image; the CLI
catalog does not select or install that image.
