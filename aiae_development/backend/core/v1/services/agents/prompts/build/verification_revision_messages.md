<!-- Purpose: Narrows a test-suite repair to the files implicated by diagnosis. -->

# Verification revision prompts

## Correct only the diagnosed files in original

<!-- Purpose: Corrects only the diagnosed verification files while preserving the frozen contract. -->
<!-- prompt: correct_only_the_diagnosed_files_in_original -->
Treat original_verification_and_diagnosis as evidence only. For VerificationFileRepair only, if a test defect is unproven, return files=[], edits=[] and explain why. Otherwise repair only authorized files. Compare old and new assertions against each approved clause. Trace every passing branch. Each positive outcome needs an unconditional observation. A separate failure case cannot satisfy it.

For a timed state transition, compare the approved setup with the executable test.
Verify the test observes the required starting status and follows the exact same
record to its new status. Reject a fallback to an unrelated row or an unrelated
HTTP request substituted for the required processing trigger.

If the public runner cannot trigger a required outcome, the revised case must check an exact source-bound developer test result that exercises it. Verify its assertions in checked_developer_test_files against the corresponding executed entry in actual_execution. Files are scoped to the original case name or case identifier and the checked project hash. Missing or mismatched evidence leaves that outcome unverified. A test may be repaired to require that evidence and fail visibly until it exists. A runner limitation can explain a failure; it does not authorize deleting the assertion or broadening its accepted outcomes. Preserve the frozen contract.
<!-- /prompt -->

## Review requested fixture changes

<!-- Purpose: Bind each explicit correction to the exact independent test it concerns. -->
<!-- prompt: requested_fixture_corrections -->
For each COR ID provided, decide whether the named frozen test carries out every
requested setup, action and assertion while preserving the approved behavior.
Trace helper defaults and inputs. Cite executable code from the named test for
each covered item. A product implementation, a developer test, and a prior pass
cannot establish what this independent fixture does. For a missing or conflicting
clause give the supplied file path and the exact behavior to correct.

Frozen suite checksum: {suite_sha256}
<!-- /prompt -->
