<!-- Purpose: Supplies the assigned requirement and approved scenario IDs for one draft. -->

# Assigned test cases

<!-- Purpose: Sets the exact scope for one requirement's draft. -->
<!-- prompt: draft_assigned_cases -->
Generate cases ONLY for {requirement_id}. Use only these assigned scenario IDs:
{scenario_ids}. Other requirements are dependency context, not additional scope.
<!-- /prompt -->

<!-- Purpose: Checks the proof in a complete candidate test baseline. -->
<!-- prompt: review_independent_behavior -->
Check the actual setup, actions, and assertions against the binding outcomes in the
approved stories. When sign-in is required, require standalone mandatory proof of
establishing a usable session and of denying protected access without a valid
session, with no disclosure or protected effect. A downstream role comparison that
starts signed in proves neither. An unresolved provisioning policy cannot block a
case using an authorized test identity. Verify each independent proof can run before
unrelated features exist. If the evidenced denial can be observed only through a
downstream feature, check that the denial case names the prerequisite. For an explicit
identifier uniqueness rule, require a case that obtains identifiers from multiple
successful creates in the same uniqueness
scope and compares them. A single populated identifier or a conditional format check
cannot prove uniqueness. Apply these checks only where evidenced. For missing proof,
use the owning REQ ID as item_key, cite the approved rule and scenario, and specify
the minimum additional setup, actions, or assertions. Preserve approved scenario
linkage and other valid cases.

Independently compare the candidate to the original material where supplied. Check
that an evidenced end-to-end journey proves ordered prerequisites, routing, creation
of reviewer work and the final outcome using the same record. A single node call
cannot prove that path. Check the negative branch that fails a prerequisite before
the protected action. For correction, restart or repeated decision, require the
asserted saved position, the expected final state and counts of affected records or
actions. Match the retry numbering to the approved limit and check the stop condition.
When uploads and exports are in scope, inspect actual input fixtures, observable
document outcomes, and the asserted exported records and columns. A case that only
asserts a download or tests the wrong record set is incomplete. Report unresolved
source conflicts as gaps in the dependent proof, and accept a properly scoped blocked
case that cites the discrepancy without asserting a guessed outcome.
<!-- /prompt -->
