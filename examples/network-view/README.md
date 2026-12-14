# Network view tutorial

The finished pack of [the network view tutorial](../../docs/developer/TUTORIAL_NETWORK_VIEW.md):
its tools under `packs/network/` and its workbench extension under
`extensions/edu.example.network/`. Each release publishes it as `edu.example.network.vsix`,
signed by the `FlexServ tutorial` publisher. `site/packs.yaml` shows what a site approves to
run it: the publisher's key, the inventory digest and the ceiling `host: read`.
