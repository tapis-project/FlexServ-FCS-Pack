# Release official packs

See [Pack signing and verification](PACK_SIGNING.md) for diagrams of key ownership, manifest signing and FCS admission.

Run [Release official FCS packs](../../.github/workflows/release.yml) on
`v2/release-2.0.0` with the same version as Gateway and FCS. For example,
`2.0.0-alpha2` produces the immutable tag `v2.0.0-alpha2` when published.
Build-only runs produce the signed Actions artifact `candidate`. Check
`publish_release` to publish a fresh build or supply the ID of a successful
build-only run at the same commit. Use a new version for corrections.

One workflow publishes the same signed archives for all sites. Site files,
operator overrides and test fixtures stay out of the packages. Only directories
under `packs/` ship. Each produces one `<root>-pack.zip` plus
a checksum sidecar for remote FCS clients. The signed inventory uses the numeric
base version. `pack-source.json` and `release.json` record the full version.
CI checks the Python tooling and unit tests without cloning FCS.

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
job reads the new settings. To [manage packs added to a running job](../user_guide/LOADING.md),
use **Reload** for the same ZIP or **Withdraw** before installing another
approved release. Start a new job to change startup packs or trust.

## Verify the shipped UI

A [NativeShell document](WRITING_A_PACK_UI.md) is optional. Tool-only packs
such as Tapis and the backend pack need no UI files. When a pack declares a
`gateway-ui` skill, the signed inventory must cover both files.
For example, `model-pack.zip` contains
`io/flexserv/model/.skills/gateway-ui/SKILL.md` and the adjacent
`workbench.json`. Check both files in the staged inventory, validate the
JSON with the [schema](../schemas/gateway-ui-v1.schema.json), and exercise the
actions with an authorized caller in FlexServ-UI. Changing either file
changes the signed inventory. Apply the site's approval mode before loading
the updated pack. If the new inventory needs a new approval, launch a fresh job.
