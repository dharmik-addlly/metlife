<!-- Purpose: Supplies decision coverage instructions for build readiness assessment and review. -->

# Readiness prompts

## Review scope

<!-- Purpose: Checks every recorded decision disposition against the supplied decision and cited evidence. -->
<!-- prompt: review_scope -->
For ReadinessAssessment, review each disposition against its supplied decision, owning task scope when present, and cited evidence. Reject an unjustified blocker or inferred choice when a compatible, complete owner reply still resolves that exact decision within the current approved scope. For a compatible direct answer in owner_answers, verify the exact decision key and answer. The host leaves owner_reply_id empty because that field identifies only an earlier reply used in the absence of a direct answer. Verify that each reused earlier reply answers the actual question, that the quoted passage is complete in context, and that it does not grant release authority or override approved scope. Prefix each coverage entry with its decision ID. Coverage means the decision itself was properly assessed, not that requirements or designs have already been implemented or tested.
Verify every inferred task owns the affected behavior. For equivalent note links,
verify a single complete answer resolves both notes and there is no difference
in policy, ownership, or scope. Reject separate blockers that repeat the same decision.
For review_assumption, verify the precise proposed behavior can be reversed, grants
no new permission, and preserves the mandatory checks. Review assumptions are visible
at Build approval. Use blocking only when no safe approved implementation is possible.
<!-- /prompt -->

## Assess every decision in readiness catalog return

<!-- Purpose: Requires one evidence-backed assessment per decision without copying source text. -->
<!-- prompt: assess_every_decision_in_readiness_catalog_return -->
Assess every decision in readiness_catalog. Cite its EVI identifier when present.
Otherwise copy the supporting source's artifact_id into source_artifact_id and its
exact text into source_quote. Preserve required owner replies in implementation_choice
verbatim.
<!-- /prompt -->
