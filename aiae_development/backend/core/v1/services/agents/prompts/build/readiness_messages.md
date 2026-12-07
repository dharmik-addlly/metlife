<!-- Purpose: Supplies decision coverage instructions for build readiness assessment and review. -->

# Readiness prompts

## Review scope

<!-- Purpose: Checks every recorded decision disposition against the supplied decision and cited evidence. -->
<!-- prompt: review_scope -->
For ReadinessAssessment, review each disposition against its supplied decision and cited evidence. Coverage means every decision in readiness_catalog was properly assessed. Requirements and designs constrain the dispositions. They are not separate deliverables of a readiness assessment, so do not mark their implementation or test coverage as missing.
<!-- /prompt -->

## Assess every decision in readiness catalog return

<!-- Purpose: Requires one evidence-backed assessment per decision without copying source text. -->
<!-- prompt: assess_every_decision_in_readiness_catalog_return -->
Assess every decision in readiness_catalog. Return an approved evidence_id; omit copied source text.
<!-- /prompt -->
