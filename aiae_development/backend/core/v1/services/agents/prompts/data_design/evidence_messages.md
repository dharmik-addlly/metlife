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
