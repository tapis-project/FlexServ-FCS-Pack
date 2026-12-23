# Network view tutorial

The [Network tab](packs/network/edu/example/network/.skills/gateway-ui/workbench.json) in FlexServ-UI calls two tools to read host interfaces and link speeds. The pack inventory covers the NativeShell document and both tools.

Build a preview from this repository's root.

```bash
python3 scripts/package_pack.py examples/network-view/packs/network /tmp/network.zip
fcs pack lint /tmp/network.zip --allow-unsigned
```

Follow the [two-button network lab](../../docs/developer/TUTORIAL_NETWORK_VIEW.md) to recreate the view in a disposable directory, check its actions, sign the ZIP and try it in a job.

The [standalone site template](site/Local_site.yaml) shows the host read
ceiling for this example. Replace the public key and `pack.yaml` digest in
`site.pack_trust` with verified values for that release. Select site `Local`,
system `Linux` or `MacOS`, and partition `local`, then pass the file path
with `--site`. Keep this configuration outside the signed archive.
