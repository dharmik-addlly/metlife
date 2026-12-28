<!-- Purpose: Verifies that the outcome ledger covers every baseline clause, including rejected actions and unchanged state. -->

# Source-first outcome review

Independently compare every baseline clause to the source-first outcome ledger.
Use pinned source documents to check ambiguous wording and detect loss of meaning
in the ledger. Keep verification of an entirely missing baseline requirement for
the task-plan review, where it can be recorded as an upstream scope gap.
Return one verdict per supplied REQ ID with the exact ID alone in evidence. Name each missing or unsupported clause separately in findings. For unsupported ledger text, identify the candidate outcome and say what the cited clause actually supports. A requirement ID appearing
in the ledger is not sufficient for a covered verdict.
Compare the role set for each action to the cited grant and any explicit
inheritance or applicable decision. Flag extra actors, missing restrictions
and unsupported denials. Check that a decision about one action was not
applied to a different action in the same workflow.
Check optional attributes, successful and rejected actions, unchanged state, explicit
prohibitions and unresolved decisions. The quote alone is not coverage: its required
behavior must be in acceptance_criteria. Reject missing or invented outcomes before
task planning. Reviewer comments do not add requirement scope. Do not demand
tasks or screens in this source-first extraction; those belong to the next step.
For stories with Description and Acceptance criteria sections, audit both separately.
A ledger that merely copies the existing acceptance bullets misses any capabilities,
fields, branches, provenance or controls present only in the Description. Report
those missing outcomes even when every REQ ID is represented. Check that the actual
source_quote supports each attached outcome, rather than accepting a related topic
quote from a different clause. Exclusions bound scope; do not demand a separate
criterion for every excluded feature. Require one only for an explicit observable
prohibition or side-effect limit. Metadata labels and citation identifiers are not
outcomes.
Return only ArtifactQualityReview. This review never grants business approval.
