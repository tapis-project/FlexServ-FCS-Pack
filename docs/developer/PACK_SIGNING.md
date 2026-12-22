# Pack signing and verification

**The publisher signs a manifest. The site decides which publisher and permissions to trust. FCS checks both before admitting the pack.** This guide follows an official TACC pack through the Deployer installation and the site's digest-based approval policy.

## Who supplies the keys?

TACC, the official pack publisher, generates an Ed25519 key pair once on a trusted machine. The publisher supplies the public key to site administrators through a trusted channel. Each administrator verifies that key independently before recording it in the site's `packs.yaml`. A key supplied by a downloaded pack cannot establish trust.

```text
                         TACC publisher
                     Ed25519 key generation
                               |
              +----------------+----------------+
              |                                 |
         Private key                       Public key
              |                                 |
              v                        +--------+--------+
    FlexServ-FCS-Pack                  |                 |
    protected GitHub environment       v                 v
    fcs-pack-signing             Release checks     Site administrator
              |                        |                 |
      Reviewer approval                |            packs.yaml
              |                        |            trusted_publishers
              v                        |                 |
       Sign pack.yaml                  |                 |
              |                        |                 |
              +--> Signed ZIP -------->+                 |
                                       |                 |
                                GitHub Release           |
                                       |                 |
                                       v                 v
                                  Deployer verifies packs
                                  and records approved digests
                                              |
                                              v
                                  FCS verifies at load time
```

| Location | Key or setting | Purpose |
| --- | --- | --- |
| GitHub environment secret | `FCS_PACK_SIGNING_KEY` | Private key in PKCS#8 PEM format, available to the approved signing step |
| GitHub environment variable | `FCS_PACK_PUBLISHER_KEY` | Matching public key for release verification |
| Site policy | `trusted_publishers.TACC.ed25519` | Public key that Deployer and FCS use to verify TACC signatures |

Both public key settings use the same 32 raw bytes encoded as unpadded base64url. The installer, Gateway, FCS and compute nodes never need the private key. Keep it out of Git, logs and release artifacts.

Each additional publisher generates its own pair. A site can trust multiple publishers by configuring each one's public key and granting only the pack IDs and permissions it approves.

## What does the publisher sign?

For example, the release job stages the model pack, validates the inventory against its files and signs the exact bytes of the staged `pack.yaml`. Each pack gets its own signature.

```text
  Tools, scripts, resources       Optional extension files
              |                              |
       SHA-256 per file               SHA-256 per file
              |                              |
              v                              v
       +------------------------------------------------+
       | pack.yaml                                      |
       | id, version, publisher, files, optional ui      |
       +------------------------------------------------+
              |                              |
              | exact bytes                  | SHA-256
              v                              v
  Ed25519.Sign(private key, bytes)     Manifest digest
              |                        used for site approval
              v
      pack.sig (64 raw bytes)
              |
              v
  model-pack.zip
  +-- extension/fcs/io/flexserv/model/pack.yaml
  +-- extension/fcs/io/flexserv/model/pack.sig
  +-- extension/fcs/io/flexserv/model/... payload files
  +-- extension/... UI files and scan report
              |
              +--> SHA-256 of ZIP --> model-pack.zip.sha256
```

The release job verifies the detached signature with the public key before publication. Even a whitespace edit to `pack.yaml` changes the signed bytes. Always verify the original bytes directly, without parsing and reserializing the YAML first.

Three SHA-256 checks serve different purposes.

| Bytes hashed | Where the expected digest lives | What it checks |
| --- | --- | --- |
| Whole ZIP | Release checksum sidecar | The downloaded archive matches the published bytes |
| Exact `pack.yaml` | Approved pack entry in `packs.yaml` | The site selected this precise inventory |
| Each payload or UI file | Signed `files` or `ui` mapping in `pack.yaml` | File contents match the publisher's inventory |

For a ZIP with an extension, the pack namespace sits under `extension/fcs/`. The signed `ui` mapping covers the extension files, including the scan report. The ZIP checksum alone cannot authenticate the publisher.

## How does FCS verify the pack?

Deployer checks the publisher, signature, inventory and requested permissions against the site's policy. For an approved update within the existing permission limits, the installer records the new manifest digest in the installed build's `site/packs.yaml`. The launcher stages that policy for the job and invokes `fcs pack prepare` with the job's site directory.

```text
  ZIP + site packs.yaml
           |
           v
  Read the original pack.yaml bytes and pack.sig
           |
           v
  Match ID, version, publisher and manifest digest
           |
           v
  Look up the approved publisher's public key in site policy
           |
           v
  Ed25519.Verify(public key, pack.yaml bytes, pack.sig)
           |
           v
  Check inventory completeness and recompute file digests
           |
           v
  Enforce the site's permission ceiling during admission
           |
           v
  Admit the approved pack

  Failure at any required check ----> Reject the pack
```

The diagram shows the checks for an official installation. FCS also supports a separately configured publisher namespace policy. An existing matching ID and version with a different publisher or digest fails even under that policy.

For example, release `v2.0.0-alpha2` uses `2.0.0` in the pack manifest. Release metadata records the full prerelease version. The manifest digest identifies the exact approved inventory even when multiple releases use the same numeric version.

## Check a downloaded pack

Use the same FCS binary and approved site directory as the job. Run these commands from the directory containing the ZIP and its checksum sidecar.

```bash
sha256sum --check model-pack.zip.sha256
fcs pack lint model-pack.zip --site "${FCS_SITE:?Set FCS_SITE to the approved site directory}"
```

| Change | Expected outcome |
| --- | --- |
| Edit a tool without updating its manifest | File digest mismatch |
| Rewrite the manifest to hide a tool edit | Approved digest mismatch and the original signature no longer verifies |
| Replace only `pack.sig` | Signature verification fails |
| Supply a new key inside the archive | The site's trusted key remains authoritative |
| Add an unlisted payload file or remove a listed file | Inventory validation fails |
| Sign a tool that requests broader permissions | The site must approve the additional permissions before installation |

## Implementation references

- [Release workflow and reviewer gates](../../.github/workflows/release.yml)
- [Release staging](../../scripts/official_release.py) and [Ed25519 signer](../../scripts/package_pack.py)
- [Publisher key setup and release procedure](RELEASES.md)
- [Site approval and loading](../user_guide/LOADING.md)
