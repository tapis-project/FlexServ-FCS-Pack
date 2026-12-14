---
name: fcs-pack-workbench
description: Create or change a Gateway Workbench view supplied by an FCS pack, select reusable components, or integrate a custom host renderer.
---

For the VS Code based workbench, a pack's UI is a plain VS Code web extension: start it with `scripts/new_pack.py` and follow [Writing a pack's UI](../../../docs/developer/WRITING_A_PACK_UI.md). The steps below are for the declarative documents, which still work on the Gateway's own page and as editor tabs in the workbench.

1. Identify the owning namespace, intended UI region, interaction, published tool and input contract. Pick the implementation using the [component catalog and renderer chapter](../../../docs/developer/WORKBENCH_LANGUAGE.md). A new pack can render text, open a local view and invoke its own tools through `document`.
2. Add the namespace's `.skills/gateway-ui/SKILL.md` and `workbench.json`. Use stable local IDs and a complete published name for tool actions. Keep fixed arguments separate from editable fields. Start from the [two-view lab](../../../docs/developer/GREETING_WORKBENCH.md).
3. Validate with the [Workbench schema](../../../docs/schemas/gateway-ui-v1.schema.json) and run the resolver check in the lab with the owning namespace. Check navigation, returned values and validation errors. A syntactically valid document may still have a missing target, an unowned action, or an unauthorized renderer.
4. If the interaction needs new React code, use the host renderer chapter to update the Gateway and the pack contract together. Identify the tuple of owner, view ID, renderer and region. Exercise the component through the corresponding shell region, including pack withdrawal.
5. Refresh and sign the pack. Test with an authorized caller that can see a visible tool in the namespace. Inspect Settings discovery and the signed resource, open the view, perform its action, then withdraw it in a managed test job. Record whether you checked the resolver, the browser, and a real FCS call.
