<!-- Purpose: Limits acceptance test generation and repair to the scenarios of one assigned requirement. -->

# Acceptance test case prompts

## Assigned requirement scope

<!-- Purpose: Sets the active requirement scope while allowing others only as dependency context. -->
<!-- prompt: assigned_requirement_scope -->
{request_system_instruction}

This call covers ONE assigned requirement. Apply all coverage rules to that requirement only. Other requirements are context for dependencies; do not create cases for their IDs. Cover the assigned story's exact acceptance scenario IDs.
<!-- /prompt -->

## Draft assigned cases

<!-- Purpose: Drafts cases for each scenario and applicable failure or recovery path in the assigned story. -->
<!-- prompt: draft_assigned_cases -->
Generate cases ONLY for {requirement_id}. Cover every distinct acceptance scenario for this story. Include the mandatory categories and applicable failure/recovery cases. Use only this requirement ID in requirement_ids. Use TC-001 onward locally; the application assigns final stable IDs across the complete baseline.
<!-- /prompt -->

## Repair assigned cases

<!-- Purpose: Repairs cases for the assigned story without attaching unrelated requirement IDs. -->
<!-- prompt: repair_assigned_cases -->

This call repairs tests for only the assigned story. Every case must reference only its requirement ID.
<!-- /prompt -->
