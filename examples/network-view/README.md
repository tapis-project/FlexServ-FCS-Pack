# Network view tutorial

For NativeShell, follow the [two-button network lab](../../docs/developer/TUTORIAL_NETWORK_VIEW.md). It uses a copy of the tools and builds a standalone ZIP. The files here preserve the legacy example.

The [archived extension walkthrough](https://github.com/tapis-project/FlexServ-FCS-Pack/blob/c9ac9309a6515f2649f096d12f50493c4577000b/docs/developer/TUTORIAL_NETWORK_VIEW.md) explains the original tree and 3D page for maintainers. The old example pairs `packs/network/` with `extensions/edu.example.network/`. Its site approval belongs to that release. The lab uses a new inventory and needs separate approval.

The [standalone site template](site/Local_site.yaml) shows the host read
ceiling for this example. Replace the public key and `pack.yaml` digest in
`site.pack_trust` with verified values for that release. Select site `Local`,
system `Linux` or `MacOS`, and partition `local`, then pass the file path
with `--site`. Keep this configuration outside the signed archive.
