<!-- Purpose: Requests governed Requirements deliverables and passes application or reviewer findings into retries. -->

# Generation service prompts

## Generate the governed

<!-- Purpose: Starts generation of the requested deliverable using only supplied evidence. -->
<!-- prompt: generate_the_governed -->
Generate the governed {replace}. Use only the supplied evidence.
<!-- /prompt -->

<!-- Purpose: Defines which saved cases to carry forward, replace or retire during revision. -->
<!-- prompt: case_revision_delta -->
For this revision, send only new cases and saved cases with intentionally edited
fields in `cases`. The app will carry forward omitted cases unchanged. Do not
regenerate the entire baseline. If an outcome or coverage link changes, give the
replacement a new ID and record the old ID and replacement in `retirements`.
For a deletion without replacement, return an empty `cases` list if needed and
retire the ID only if its approved scenarios remain covered.
Every case has one owning requirement. When a requested merge spans two owners,
keep both proofs and their original links. Include the new case in `cases` for
each replacement ID referenced in `retirements`.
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
Preserve the expected result text and requirement and scenario links for retained IDs.
For a changed outcome or changed scenario links, replace the case with a new ID
above {largest_id} and record the old ID, the new ID, and the reason in retirements.
When several old cases are replaced by a single proof, list one retirement per old
case, each pointing to that same new case. Keep all approved scenario links covered.
<!-- /prompt -->
