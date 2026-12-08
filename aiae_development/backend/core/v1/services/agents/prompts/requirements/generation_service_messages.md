<!-- Purpose: Requests governed Requirements deliverables and passes application or reviewer findings into retries. -->

# Generation service prompts

## Generate the governed

<!-- Purpose: Starts generation of the requested deliverable using only supplied evidence. -->
<!-- prompt: generate_the_governed -->
Generate the governed {replace}. Use only the supplied evidence.
<!-- /prompt -->

## The previous candidate failed application validation return

<!-- Purpose: Requests a complete replacement after application validation rejects the candidate. -->
<!-- prompt: the_previous_candidate_failed_application_validation_return -->
The previous candidate failed application validation. Return a complete replacement that satisfies every format, atomicity, traceability, and category rule in the system instruction. {exc_detail}
<!-- /prompt -->

## Verify these prior findings against the current

<!-- Purpose: Verifies earlier review findings against the current candidate without assuming they are still present. -->
<!-- prompt: verify_these_prior_findings_against_the_current -->
Verify these prior findings against the current candidate. Retain unresolved clauses; do not assume a previous failure still exists after a repair:
{exc_detail}
<!-- /prompt -->

<!-- Purpose: Provides the allocation boundary for a revised test baseline. -->
<!-- prompt: case_revision_floor -->
Allocate new case IDs above the stored high-water mark {largest_id} and every case
in the prior baseline. Use the supplied prior baseline to account for removed cases.
<!-- /prompt -->
