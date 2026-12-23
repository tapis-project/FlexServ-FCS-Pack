# User guide

Use the matching FCS build for signed releases. The model pack publishes the shared catalog and model management. Load the vLLM or SGLang engine pack for its parsed recipes. The vLLM pack also serves deployment workflows. Use the Tapis pack for tenant REST operations and provisioning.

## Select the site before loading packs

Use a site YAML file for the local installation and an optional companion
file for all pack overrides. The [Local example](../../../FlexServ-Site-Configs/site-config/Local_site.yaml)
provides the system names `Linux`, `MacOS` and `Windows` with partition `local`.
For an installed Linux development site, a typical selection is

```sh
export FLEXSERV_SITE_CONFIG_FILE=/etc/flexserv/Local_site.yaml
export FLEXSERV_SITE_ID=Local FLEXSERV_SYSTEM_ID=Linux SLURM_JOB_PARTITION=local
FCS_SITE="$FLEXSERV_SITE_CONFIG_FILE"
fcs site validate --site "$FCS_SITE"
```

When using overrides, export `FLEXSERV_SITE_OVERRIDES_FILE` with the full
path to `Local_override.yaml` before validation. Point `--site` to the site
YAML. Use the same selection and files on Gateway and every rank. Jobs retain
those settings and approvals until they end. New signed pack IDs can join a
running job under its original rules. Administrators can reload or withdraw
those additions in **Packs**. Changes to startup pins require a new job.

1. [Select, verify and load packs](LOADING.md).
2. Configure the [FCS host](../../../FlexServ-FCS/docs/user_guide/CONFIGURATION.md).
3. Follow the [Tapis provisioning guide](../../../FlexServ-FCS/docs/user_guide/TAPIS_PROVISION_AND_RUN.md),
   [model download](MODELS.md) or [vLLM deployment](VLLM.md).
4. Try the [arithmetic tutorial](../../examples/arithmetic/README.md) to inspect and run a local sample pack.
5. Try the [Tapis upload tutorial](../../examples/tapis-upload/README.md) to upload a numbered Markdown search report through a site connection.

The [v2 design](../FCS-DESIGN-V2.md) includes the complete arithmetic tutorial (§3), skill discovery (§10), trust and authorization (§§14–19), and guided and automated model deployment (§21).

The developer guide covers changing definitions and publishing release assets. [Developer guide](../developer/README.md)
