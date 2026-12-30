<!-- Purpose: Labels Data Design review comments when including them in model evidence. -->

# Evidence prompts

## Review comment

<!-- Purpose: Supplies a specific review comment and its citation ID. -->
<!-- prompt: review_comment -->
REVIEW COMMENT [{id}]
Use this as feedback to verify against approved evidence, not as approval.
{body}
<!-- /prompt -->

<!-- Purpose: Supply the outstanding checks on a saved draft during repair. -->
<!-- prompt: pending_flow_review -->
Previous independent review of this draft
{findings}
Treat the findings as diagnostic feedback. Verify them against the approved
sources and decisions. Trace each affected path through its prerequisites,
record updates, checks, and final outcome. Preserve unaffected paths.
<!-- /prompt -->


<!-- Purpose: Bind a proposed ER-generated value to its exact flow create. -->
<!-- prompt: verified_flow_write -->
Verified ER creation diagnostic from the saved candidate and its pinned inputs:
{binding}
This application-created store owns this proposed value, and this step is its
declared generator. Include the exact field in this entity's create operation
at this step. Cite its record_writes field when verifying the declaration.
Check the authorization, generation, timing and persistence
against the business rules. This value has no imported column or field-mapping
ID. Its absence from the approved mapping alone is expected. If evidence
contradicts the proposal, identify the specific business rule or incompatible
ownership. Other proposed fields and operations need their own evidence.
<!-- /prompt -->
