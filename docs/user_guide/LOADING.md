# Select, verify and load Packs

Use the public `fcs` executable. The v2 design specifies the YAML identifier `fcs.flexserv.tacc/v2`. Validate the pack with the actual schemas and native contracts from the build that will serve it.
At startup the registry resolves each declared polling dependency to its exact version and effective digest.

## Manage packs in FlexServ-UI

Sign in at the Gateway root with administrator access. The operator must enable pack installation for this job. Use a signed FCS ZIP for both tools and their optional NativeShell views.

1. Choose **Packs → Install Packs…** and select the approved ZIP. Alternatively, use the authenticated Gateway upload endpoint or stage the ZIP in its watched directory. Wait for every target rank to confirm installation.
2. Expand the pack ID in **Packs**. Choose **Reload** to verify that same ZIP again and rebuild the catalogs. Use **Refresh discovery** in **Settings** when you only want to refresh the browser's view.
3. To remove the pack, withdraw its dependents first. Choose **Withdraw**, confirm the prompt and check that its tools and tabs disappear. Wait for all ranks to report the new generation in `GET /api/packs/status`.
4. To upgrade or roll back, install the replacement ZIP after withdrawal. The original job approvals and caller grants still apply. A changed inventory under exact approval requires a new approval and a new job.

Deleting a watched file leaves the verified pack active. Startup pins and site settings stay fixed. A standalone `fcs serve --pack-dir` watcher can add new IDs. Restart the standalone server to change or remove a release. See the [installation exercise](../developer/QUALIFY_A_PACK.md#check-a-running-gateway).

For [NativeShell documents](../developer/WRITING_A_PACK_UI.md), the signed ZIP includes the UI files. Once the ranks load the approved pack, sign in to the connected app with an authorized MCP token and choose **Refresh discovery** in Settings. Each document appears as a tab.

## Select a payload

| Release file | Source root | Namespace | Use it for |
| --- | --- | --- | --- |
| `tapis-pack.zip` | `packs/tapis` | `io.tapis` | 59 tools for Tapis REST calls, SSH credentials and provisioning. |
| `model-pack.zip` | `packs/model` | `io.flexserv.model` | Catalog discovery, engine coverage, and model management. |
| `vllm-pack.zip` | `packs/vllm` | `io.flexserv.backend.vllm` | vLLM recipe browsing, reviewed deployment and rank launch. |
| `sglang-pack.zip` | `packs/sglang` | `io.flexserv.backend.sglang` | Read-only SGLang cookbook browsing. |

The [three workbench packs](../developer/GATEWAY_UI.md#install-the-workspace-features-independently) add Cluster, inference and tool controls independently.

The model pack can serve catalog reads on its own. Load the engine pack for the recipe details you want to browse. Select either a source root or its release ZIP for each namespace. Job pack preparation accepts one to sixteen selections and the loader checks namespace, version, and ownership conflicts.

From this repository root, lint the unsigned development sources with the matching `fcs` binary.

```sh
FCS="$PWD/../FlexServ-FCS/target/debug/fcs"
"$FCS" pack lint packs/tapis
"$FCS" pack lint packs/model
"$FCS" pack lint packs/vllm
"$FCS" pack lint packs/sglang
```

Supply `--site "$FCS_SITE"` for the host-specific result. A malformed definition or broken trust chain fails the load. A valid tool can be unavailable when the site lacks a required set or denies an effect. Inspect its availability and its dependents’ `blocked_by` before starting a workflow. `runtime.visible` controls discovery and `enabled` controls execution, including calls from another tool. [Load outcomes and policy (§§15–16)](../FCS-DESIGN-V2.md)

## Approve the exact bytes

See [Pack signing and verification](../developer/PACK_SIGNING.md) for diagrams of key ownership, manifest signing and FCS admission.

The release publisher signs each namespace's `pack.yaml` with Ed25519 and includes
the detached signature in `pack.sig`. Calculate the pack digest as the SHA-256 of
the inventory bytes. Each file listed in the inventory has its own content digest.
Use the ZIP sidecar to check the transport bytes.

Approve the publisher's public key out of band and store it under `site.pack_trust.trusted_publishers`
in your site's `<Site>_site.yaml`. Add each approved pack's id, exact version, inventory
digest, publisher and primitive ceiling. Use the site's real sets and connections for
admission. Then validate each approved archive with the same FCS build the job uses.

```sh
fcs pack lint tapis-pack.zip --site "$FCS_SITE"
fcs pack lint model-pack.zip --site "$FCS_SITE"
fcs pack lint vllm-pack.zip --site "$FCS_SITE"
fcs pack lint sglang-pack.zip --site "$FCS_SITE"
```

FAE pins the site-approved entries into the job bootstrap. In exact mode, approve new signed contents once. Identical signed packs retain approval across FlexServ upgrades. Publisher mode permits updates within previously approved limits. To revoke a publisher for new jobs, remove its key. Keep the source
commit, pack versions and digests from `pack-source.json` and the inventories with
your site approval record. [Publisher's release process](../developer/RELEASES.md).

## Customize the model download limit

Set `FCS_SITE` to the site YAML and `FLEXSERV_SITE_OVERRIDES_FILE` to the optional overrides file. An example for the Local site follows.

```yaml
schema_version: 6
site_id: Local
packs:
  io.flexserv.model:
    policies:
      downloads:
        max_calls: 32
```

The pack's default is 64. An integer 32 changes the download tool's call limit. Text `"32"` leaves it at 64. Unknown keys do not add settings. The change applies only to this pack in jobs that start with this file. Access to files and services still depends on site policy.

## Configure and run

Loading a verified Pack supplies definitions. Execution additionally needs the
effective policy for the admitted agent, named path, program and connection sets, and any
SSH, vault or deployment profiles required by the selected workflow. When a release changes, review its dependency and policy changes, approve the new inventory digest and update the job bootstrap pins. Use the same FCS binary on every rank so their manifests agree.

For managed jobs, `fcs pack prepare REQUEST.json --site "$FCS_SITE"` stages the signed archives from the request in its private output directory. Each returned `packs[].pin` supplies the pack ID, exact version, inventory digest and publisher public key for bootstrap. [FCS pack preparation](../../../FlexServ-FCS/docs/user_guide/PACKS.md) · [Distributed startup](../../../FlexServ-FCS/docs/user_guide/DISTRIBUTED_MCP.md)

## Discover workflow skills

Read the skill catalog from rank zero over authenticated MCP. `skills/list` and `skills/get` return the skill frontmatter and advertise the files, sizes and SHA-256 digests. Read the workflow filename and supported modes from the descriptor’s `metadata` map. Read the returned URIs with `resources/read` or list files with `resources/directory/read`. A tool skill such as `skill://io.flexserv.backend.vllm/deploy/execute/deployment-execute/SKILL.md` describes only its owning tool. For deployment, the namespace resource is `skill://io.flexserv.backend.vllm/deploy-vllm/workflow.yaml`. FAE verifies the digest and executes the steps in the selected mode. Every call still needs admission. Job registration binds the manifest, including skill digests, across ranks. [Skill routing and scope (§10)](../FCS-DESIGN-V2.md)

## Tapis provision and run

`io.tapis.workflows.provision_and_run` provisions and submits a generic Tapis job. `io.tapis.flexserv.provision_and_run` applies the FlexServ-specific preparation. Both use the SSH provider selected for the target. The `rust` provider generates the key in FCS. The `cli` provider invokes the site's approved `ssh_keygen` alias directly as a structured process in a private scratch workspace, imports the Ed25519 key pair and cleans up the staged files. Configure the CLI alias to point to `ssh-keygen` and use space-separated options. [Tapis provisioning guide](../../../FlexServ-FCS/docs/user_guide/TAPIS_PROVISION_AND_RUN.md)

Use the authenticated `io.flexserv.base.fcs.vault.*` MCP tools for vault operations. `io.tapis.access_credentials.scan_to_secret` stores captured credentials through `io.tapis.ops.scan_to_secret` and returns the authorized reference. [Host configuration](../../../FlexServ-FCS/docs/user_guide/CONFIGURATION.md)

For Tapis, configure `base_url: {from_token: iss}` on the host connection. FCS selects the forwarded header or the admitted agent’s vault entry according to the tool’s auth priority, then restricts its issuing origin to the host and delegation allowlists. The packaged tools pass paths under `/v3/`; no tool input takes a base URL. Each agent can use its own tenant through the same installed pack. `io.tapis.context.base_url` returns `{base_url, issuer}` for the caller's stored token: `base_url` is `scheme://host/`, the issuer with `v3/tokens` removed.
