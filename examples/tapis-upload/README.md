# Tapis upload tutorial

`io.flexserv.example.tapis_upload.reports.upload_via_tapis` generates a Markdown
file, searches it and the caller's Markdown, adds report line numbers, saves the
report, and uploads it to a Tapis system.
Load the [example pack](pack) and the [Tapis pack](../../packs/tapis) together.
The tutorial is a separate pack with its own inventory.

## Follow the workflow

| Step | Inputs and result |
| --- | --- |
| Generate Markdown | Create a `hostname.md` in a new directory under the selected rank's job storage. Each line starts with the FCS rank's hostname and contains a digit from 1 through 5 repeated exactly 15 times. |
| BashKit grep | Search the existing, immediate `*.md` files in the caller-selected directory, then the generated file. Both mounts are read-only. Grep treats the keyword as literal text and appends the generated matches to the existing matches. |
| BashKit Python | Receive the matched text as JSON. Return it with a 1-based number and one tab before each line. |
| `io.flexserv.base.fs.write_text@2` | Create a new UTF-8 file at the caller's output path. Its parent directory must already exist. |
| `io.flexserv.base.fs.read_bytes@2` | Read the exact saved bytes into an owner-bound artifact and return its size and SHA-256. |
| `io.tapis.files.stage@2` | Upload the artifact as the multipart `file` to the remote directory with the requested filename. |

In `io.flexserv.base.fs.write_text@2`, the `@2` selects major version 2 of `io.flexserv.base.fs.write_text`.
When FCS loads the pack, it resolves the reference to the exact registered
version, such as `1.0.0`, and records it in the manifest.
See the [FCS Pack Format guide](../../../FlexServ-FCS/docs/developer/PACK_FORMAT.md#ids).

The tool stops before saving the report when no Markdown line matches. A keyword
of `333` matches a generated line such as `node-a: 333333333333333` and includes
any other lines containing `333` in the approved source directory. The receipt
includes the remote path, byte count, SHA-256, HTTP outcome, and Tapis status
when present. Check both statuses before treating the upload as successful.
If Tapis rejects the upload, the report is still available at `output_file`.
The generated input remains in job storage until that storage is cleaned up.
See the [toolset YAML](pack/io/flexserv/example/tapis_upload/reports/toolset.yaml)
and [tool YAML](pack/io/flexserv/example/tapis_upload/reports/upload_via_tapis/tool.yaml).

## Configure a site

Copy `site_config.yaml`, `policy.yaml` and `connections.yaml` from the
[site samples](site) into a site configuration directory. Set the
`@upload_source` roots in [site_config.yaml](site/site_config.yaml), bind
the authenticated principal to the example's operator profile, and run
FCS with a dedicated `--job-dir` for the output.

[The site policy](site/policy.yaml) grants host read access for the rank's
hostname, source reads, and job-directory writes. It permits the workflow and
vault provisioning. Its BashKit rules expose only `*.md` from the caller's
`/source` mount and the workflow's `/generated` mount. Choose a symlink-free
host source directory. Policy keeps both BashKit steps offline. The Python step
receives the text in a new interpreter without a host mount.

[The Tapis connection](site/connections.yaml) allows a POST only to the approved
TACC Tapis system and directory subtree. Change the system and directory in both
the destination and credential-scope rules if your deployment uses other
approved locations. Call `io.flexserv.base.fcs.vault.put` as the same principal with key
`tapis.access_token` and your Tapis access token as the value. The identity must
have vault write access to provision its token. With
`delegation.allow-passthrough: false`, the connection uses the vault token to
derive the tenant and authenticate the upload. An inbound token cannot supply it.

In standalone mode, point FCS at both namespace roots. Add `--allow-unsigned`
when developing from source directories. In job mode, use signed packs and
supply approvals for both archives under the site's `packs.yaml`. The
[approval template](site/packs.yaml) shows the tutorial's entry.
See [loading packs](../../docs/user_guide/LOADING.md).

```sh
fcs serve --site /path/to/site --identities /path/to/identities.json \
  --job-dir /path/to/output --pack examples/tapis-upload/pack --pack packs/tapis \
  --allow-unsigned
```

Call the example with the following arguments. There is no tenant URL argument:
the `tapis` connection derives its origin from the `iss` claim of the vault
credential, and `io.tapis.context.base_url` reports that base URL.

```json
{
  "keyword": "333",
  "source_dir": "/srv/fcs/markdown/release-notes",
  "mount_at": "/source",
  "output_file": "/path/to/output/matches.txt",
  "system_id": "demo-system",
  "tapis_path": "tutorial-uploads/matches.txt"
}
```

## Verify locally

Build FCS and run the checker from the Pack repository with PyYAML and
cryptography installed. It lints the source and a test-signed ZIP, then uses
a loopback Tapis fixture and generated credentials. The checked-in connection
is for the live TACC tenant. The checker substitutes a test-only loopback
connection. The checker verifies all six recorded workflow steps, the five
generated lines, matching lines from both sources in the report, and equality
of the saved bytes, receipt digest, and received multipart bytes.

```sh
cargo build --manifest-path ../FlexServ-FCS/Cargo.toml --locked --bin fcs
python3 examples/tapis-upload/check.py --fcs ../FlexServ-FCS/target/debug/fcs
```

After changing inventoried files, refresh their digests with
`python3 scripts/package_pack.py --refresh examples/tapis-upload/pack`.
