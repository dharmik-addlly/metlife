<!-- Purpose: Supplies decision coverage instructions for build readiness assessment and review. -->

# Readiness prompts

## Review scope

<!-- Purpose: Checks every recorded decision disposition against the supplied decision and cited evidence. -->
<!-- prompt: review_scope -->
For ReadinessAssessment, review each disposition against its supplied decision, owning task scope when present, and cited evidence. Reject a blocking or inferred choice where a compatible recorded owner reply already answers that decision. Verify that each reused reply answers the actual question, that the quoted passage is complete in context, and that it does not grant release authority or override approved scope. Prefix each coverage entry with its decision ID. Coverage means the decision itself was properly assessed, not that requirements or designs have already been implemented or tested.
<!-- /prompt -->

## Assess every decision in readiness catalog return

<!-- Purpose: Requires one evidence-backed assessment per decision without copying source text. -->
<!-- prompt: assess_every_decision_in_readiness_catalog_return -->
Assess every decision in readiness_catalog. Return an approved evidence_id; omit copied source text.
<!-- /prompt -->
