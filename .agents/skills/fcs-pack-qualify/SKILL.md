---
name: fcs-pack-qualify
description: Qualify an FCS pack source and signed ZIP, diagnose admission or restart issues, and prepare a pack for release.
---

1. Record the source revision, pack root, namespace, version, publisher and target FCS build. Establish whether this is a scratch pack, an independently published release, or an official catalog addition.
2. Run the inventory checker, package the root, and compare the source and ZIP manifest hashes with the same binary. Inspect tool visibility and effective requirements. Follow the [qualification lab](../../../docs/developer/QUALIFY_A_PACK.md) for commands and a local trust fixture.
3. Select the v6 site file, system and partition, and any site override file. Use `fcs site explain --site FILE ARCHIVE` to check the signed artifact against the site's existing digest or publisher grants and ceiling. Compare the reported settings with the pack's defaults. Use an authenticated caller to invoke a representative tool and compare the full output to the contract. On a disposable copy, change an inventoried byte and confirm verification fails.
4. For a runtime skill or UI, read the authenticated MCP resources and verify bytes and metadata. In a disposable managed job, pin the base pack and add a signed new ID under the startup trust rules. Verify that Gateway waits for every target rank's confirmation before publishing. Reload the stored ZIP, then withdraw the addition. Verify its tools and tabs disappear. Wait for rank confirmation before installing a replacement allowed by the job's frozen approvals. Record the expected UI action and the result returned by FCS.
5. For an official catalog change use the [release procedure](../../../docs/developer/RELEASES.md), catalog tests and release qualifier. Identify remaining site, hardware or dependency prerequisites. Report the commands, digests, results and any unexercised checks. Publication follows the requested release scope.
