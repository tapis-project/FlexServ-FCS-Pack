# Pack v2 conformance

The December 1 qualification uses the public `fcs` executable for both pack roots and ZIPs. It compares resolved manifest hashes, inventories and tool IDs, verifies publisher approval and exercises a tool from each signed archive. The runtime fixture checks two authenticated artifact owners and completes the model download, pinned recipe and launch-planning workflow against a local provider. [Archive qualification](scripts/qualify_packs.py) · [Runtime qualification](scripts/qualify_runtime.py)

Live MCP discovery matched the frontmatter and all eleven files of the nine
shipped skills. The regression reproduced the prior binary’s omission of the
`deploy-vllm` and `download-model` workflow metadata from `skills/list` and `skills/get`.

The active Pack suite passes 29 tests. Five checks for the retired mistral.rs reference catalog passed before archival. The portable recipe-index regression caught an absolute checkout path in both published indexes. Regenerating all 217 files from two locations now gives identical bytes. The pinned source lock also reproduces from its 226 Git blobs, and the measured macOS CPU parser matches the committed snapshot.

The release catalog contains 59 Tapis and 14 vLLM tools. The protected GPU parser measurement, publisher signing and target-site Linux/GPU deployment use the corresponding release and site environments. [Release qualification](docs/developer/RELEASES.md)
