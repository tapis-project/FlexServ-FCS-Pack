# Release official packs

See [Pack signing and verification](PACK_SIGNING.md) for diagrams of key ownership, manifest signing and FCS admission.

Run [Release official FCS packs](../../.github/workflows/release.yml) on
`feature/vscode_ui` with the same version as Gateway and FCS. For example,
`2.0.0-alpha2` produces the immutable tag `v2.0.0-alpha2` when published.
Build-only runs produce the signed Actions artifact `candidate`. Check
`publish_release` to publish a fresh build or supply the ID of a successful
build-only run at the same commit. Use a new version for corrections.

One workflow publishes the same signed archives for all sites. Site files,
operator overrides and test fixtures stay out of the packages. Only directories
under `packs/` ship. Each produces one `<root>-pack.zip` plus
a checksum sidecar for remote FCS clients. The signed pack inventory and the
extension manifest use the numeric base. `pack-source.json` and `release.json`
record the full version. Review the staged extension again when its numeric
version changes. CI checks the Python tooling and unit tests without cloning FCS.

The `fcs-pack-signing` GitHub environment gates signing. Configure it with required
maintainer reviewers and the exact allowed release branch. Its secret `FCS_PACK_SIGNING_KEY` holds the
Ed25519 private key in PKCS#8 PEM format. Its variable `FCS_PACK_PUBLISHER_KEY` holds the
matching raw 32-byte public key encoded as unpadded base64url. Sites maintain their own copy
of the public key.

Make the key pair once, on a trusted machine, and keep the private key out of the repository:

```bash
openssl genpkey -algorithm ed25519 -out tacc-pack-signing.pem
openssl pkey -in tacc-pack-signing.pem -pubout -outform DER | tail -c 32 | openssl base64 -A | tr '+/' '-_' | tr -d '='
```

The first file goes into `FCS_PACK_SIGNING_KEY`; the printed line is `FCS_PACK_PUBLISHER_KEY`
and the key each site independently verifies before configuring
`site.pack_trust.trusted_publishers.TACC.ed25519` in `<Site>_site.yaml`.

The signer covers the exact bytes of each staged `pack.yaml`. Each release ZIP
contains the 64-byte detached signature as `pack.sig` next to the inventory. The
inventory lists each other payload file and its SHA-256. ZIP file modes are 0755 for
a tool's `bin/` entries and 0644 for data. Each archive has a whole-file SHA-256 sidecar.
`release-assets.sha256` covers the published assets.

## Site adoption

Follow the site's [approval mode](PACK_SIGNING.md#approve-a-release). The
installer verifies the selection without writing approvals. An unchanged
signed inventory can retain its exact approval across releases. A new
inventory requires an exact approval when its ID is pinned or the site
uses digest mode. Otherwise the publisher's namespace and ceiling apply.

Keep a pack's optional `settings.yaml` in its signed inventory. Operators can
adjust declared settings in one `<Site>_override.yaml` per site. The next
job reads the new settings. A running job accepts only additional pack IDs
allowed by its original trust rules. Stop the job or standalone process
before changing an installed ID, removing a pack or updating trust.

## Packs with an extension

The following review applies to archives containing extension code, including the model release. A [NativeShell document](WRITING_A_PACK_UI.md) consists of skill files covered by the ordinary signed inventory. Adding a document to an existing extension package leaves its review requirements in force.

The model pack ZIP retains the VSIX layout. The signature covers the hashes
of all UI files and the embedded security report.

An extension is checked against the [security rules](EXTENSION_SECURITY.md) in
two places:

- Every build, signed or not, runs the fixed checks and refuses to package an
  extension that breaks one. Run them yourself with
  `python3 scripts/scan_extension.py --no-review`.
- Before signing, a developer has each extension reviewed and commits one
  report per pack under `scan-reports/` (below). The release signs a pack with an
  extension only if its committed report passed and records exactly the files being
  signed. The report ships inside the package as `extension/scan.json`, listed under `ui` in the
  signed `pack.yaml`. A Gateway publishes a pack's extension only with a passing
  record under scan rules its site accepts (`site.pack_trust.scan` in the site's YAML).

The release runs no model review itself. Before a tag, run the review on your machine, with
an API key (`python3 scripts/scan_extension.py --pack packs/model`) or without one: the
`fcs-extension-review` skill (`.agents/skills/`, also found by Claude Code through
`.claude/skills`) has `scan_extension.py --prompt` write the review as
`<pack id>.prompt.md`, has a reviewer that did not write the extension answer it, and turns the
saved answer into the report with `scan_extension.py --reviews`. Commit the reports in
`scan-reports/`.

A missing, failed or stale report stops the release. Read the findings in the report, change
the extension, refresh the inventory, review it again, and tag again. A finding you believe is wrong is settled by changing the rules
file in a reviewed commit, not by signing around the scan.

The signature check and the publication helper treat a `.vsix` as they treat a ZIP.
