---
name: fcs-pack-qualify
description: Qualify an FCS pack source and signed ZIP, diagnose installation or withdrawal, and prepare a pack for release.
---

1. Record the source revision, pack root, namespace, version, publisher and target FCS build. Establish whether this is a scratch pack, an independently published release, or an official catalog addition.
2. Run the inventory checker, package the root, and compare the source and ZIP manifest hashes with the same binary. Inspect tool visibility and effective requirements. Follow the [qualification lab](../../../docs/developer/QUALIFY_A_PACK.md) for commands and a local trust fixture.
3. Check the signed artifact with the intended test site's trusted publisher, approved inventory digest and ceiling. Use an authenticated caller to invoke a representative tool and compare the full output to the contract. On a disposable copy, change an inventoried byte and confirm verification fails.
4. For a runtime skill or UI, read the authenticated MCP resources and verify bytes and metadata. For an optional managed pack, test install, replacement and withdrawal while keeping a fundamental pack pinned. Observe rank catalog and Gateway discovery separately. Record the expected UI action and the result returned by FCS.
5. For an official catalog change use the [release procedure](../../../docs/developer/RELEASES.md), catalog tests and release qualifier. Identify remaining site, hardware or dependency prerequisites. Report the commands, digests, results and any unexercised checks. Publication follows the requested release scope.
