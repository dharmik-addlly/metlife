<!-- Purpose: Assembles evidence and focus instructions for build and verification reviews. -->

# Model generation prompts

## Optional detail when

<!-- Purpose: Limits application review scope to authorized cumulative tasks and flags behavior owned by pending tasks. -->
<!-- prompt: optional_detail_when -->


Controller-authorized cumulative task scope:
{str_task_scope}
Use the outcome catalog below to judge the current task and already delivered behavior. For every finding, identify the catalog outcome, an active requirement, a demonstrated regression, or a safety boundary it violates. Treat prototype screens and approved architecture work assigned only to pending tasks as limitations until their task runs. For example, do not block a review-routing task because the later operator dashboard or persistence integration is unfinished. An unsafe action, a concrete fault affecting active behavior, or a regression in previously delivered work still blocks. When the controller explicitly requests whole-application review without a task scope, review the complete approved application and all requested architecture and UI.

Reject new business features owned only by pending tasks, even if mapped to current files. Shared UI rendering or contracts required by active cases do not authorize future operations. A pinned repository may already contain other features. Compare its actual behavior before alleging an unauthorized addition, and always check regressions.
<!-- /prompt -->

<!-- Purpose: Lets the reviewer cite exact native assertions through host-owned identifiers. -->
<!-- prompt: native_case_references -->

For each native case with source references below, select the reference whose code
supports your verdict and put its exact ID in candidate_reference. The host fills
candidate_quote and candidate_location from that source. Leave candidate_quote null
when selecting a reference. Judge the full test and
its setup against the original case before selecting a reference. A reference's
existence alone does not establish coverage. Inspect shared assertion helpers when
the referenced statement calls one. Use missing or conflict for inadequate tests.
For cases with no applicable reference, supply a short exact candidate_quote from
their own test body. Source reference values contain the file path and statement.
{references}
<!-- /prompt -->

## Instruction

<!-- Purpose: Combines application review rules with the selected runtime and any task-specific scope. -->
<!-- prompt: instruction -->
{agentpromptname_build_review}

{runtime_instruction_profile}

{optional_detail}
<!-- /prompt -->

## Real checks

<!-- Purpose: Supplies current application source, actual check results, and verification evidence to the reviewer. -->
<!-- prompt: real_checks -->
{prompt_project_project}
Recorded check results. Attribute them only to the candidate indicated by the evidence:
{review_feedback_result}
Verification:
{exclude_files}
<!-- /prompt -->

## Audit every correction against current source cite

<!-- Purpose: Requires each correction to be checked against concrete current source. -->
<!-- prompt: audit_every_correction_against_current_source_cite -->
Audit every correction against current source. Cite file paths and short source evidence in the summary. Report unclosed corrections as findings. State whether each is contradicted by the observed source or remains open for missing evidence. Folder names, prior reviews, developer assertions and finite passing test counts cannot prove closure.
<!-- /prompt -->

## Current source and task mappings seek counterexamples

<!-- Purpose: Supplies current source and task mappings for counterexample-based review. -->
<!-- prompt: current_source_and_task_mappings_seek_counterexamples -->
Current source and task mappings. Seek source-backed counterexamples to approved outcomes and requested corrections within the active review scope:
{prompt_project_project}
<!-- /prompt -->

## Independently extracted correction catalog

<!-- Purpose: Supplies the independently extracted list of corrections to assess. -->
<!-- prompt: independently_extracted_correction_catalog -->
Independently extracted correction catalog. Use it as an index and verify it against the original feedback:
{criteria_model_dump_json}
<!-- /prompt -->

## Focus when

<!-- Purpose: Checks shared setup, fixtures, and interfaces after independently reviewed test partitions are assembled. -->
<!-- prompt: focus_when -->
The independent partition reviews already checked each native test against its original case. Review the assembled suite for cross-partition problems in the shared setup, routes, fixture contract, and test isolation. Report each material defect once with the affected test ID and file path.

For this assembly review, the general coverage instructions apply only to the cross-partition contract and any individual cases explicitly requested below. Use one assembly coverage entry. For a covered verdict, cite a short exact quote from the shared contract (`/contract`) or a test file that demonstrates the point. Include specific remaining defects in findings. Leave already reviewed cases out of coverage unless requested.
<!-- /prompt -->

## Focus otherwise

<!-- Purpose: Restricts verification review to the selected original cases in the current partition. -->
<!-- prompt: focus_otherwise -->
Review only these selected original cases: {sorted_cases}. Other original cases belong to other partitions. Review shared setup only to the extent it affects a selected case.

{agentpromptname_build_verification_review}
Earlier findings are a checklist, not proof of current failure. Recheck every prior finding against the current test bodies; retain unfixed clauses even when a different clause has been repaired.

Check setup inputs that depend on the application's current date. A fixture that needs an ordinary valid future date should derive it from the same current clock as the application. A case that depends on an exact time boundary should set the documented test clock before creating its dependent records. Flag calendar literals that can silently become past or future dates and change the intended setup.
<!-- /prompt -->

## Also audit complete coverage for the current

<!-- Purpose: Checks every expected result in the current task's original cases for test coverage. -->
<!-- prompt: also_audit_complete_coverage_for_the_current -->

Also audit complete coverage for the current task's original cases: {sorted_review_case_ids}. Recheck every expected result against its native test or its explicitly provisioned controller mapping, as applicable.
<!-- /prompt -->

## The isolated http verifier can call the

<!-- Purpose: Defines what an isolated HTTP verifier can observe and flags checks that depend on unavailable files. -->
<!-- prompt: the_isolated_http_verifier_can_call_the -->

The isolated HTTP verifier can call the app and read runner-produced developer results. The app's source, database, and log files are outside its filesystem. Flag any required step that reads those files directly or expects AIAE_DATA_DIR in the verifier. For a baseline that requires private storage or logging checks, look for the required assertions in executed developer-test evidence. If absent, report missing proof rather than simulating a result or reading inaccessible files. The verifier must check their exact executed result entries and exercise the relevant public behavior. An endpoint status alone is insufficient evidence for a private assertion.

The trusted pytest runner resets the app process and clears its disposable datastore before each native acceptance test function, across every partition. Within one function, a test-triggered restart preserves its records. Evaluate whether each function creates the records it needs. Reusing a sample email across separate functions does not share account state or carry over a lockout. Pytest imports readable test modules and discovers their test functions. A file's `executable` flag controls its filesystem execute permission and does not determine collection or execution by pytest.
<!-- /prompt -->

## For each platform case review exactly one

<!-- Purpose: Reviews deferred controller mappings against platform cases without claiming they ran. -->
<!-- prompt: for_each_platform_case_review_exactly_one -->

For each platform case, review exactly one deferred controller mapping against the original case. Evidence of execution comes from the controller later. Do not require or quote native test code for a valid deferred case. The host binds the capability to the review. Reject a mapping that cannot prove the exact expected result. Only native cases require executable quotations.
<!-- /prompt -->

## Review Build outcomes

<!-- Purpose: Requests exact source evidence for each active implementation outcome. -->
<!-- prompt: review_build_outcomes -->
Report one outcome_checks entry per listed ID. For supported, give an allowed path and the smallest inclusive line_start and line_end range (up to 12 lines) proving the behavior. Use the line numbers printed before the pipe in the source and omit quote when using line numbers. If a single line is too long to cite in full, use a short exact quote without the number or pipe. Names, comments, or tests alone do not prove implementation. For missing or unsupported, explain the gap without citing unrelated lines. A ready review requires every outcome to be supported. Report other material findings separately.
Build outcome catalog: {outcome_catalog}

Trace all material callers and effects before selecting evidence. Use the shortest decisive source range, and explain the other links in the assessment rather than claiming the range proves facts it does not show.
<!-- /prompt -->

## Quote each native case

<!-- Purpose: Binds each native acceptance verdict to its own executable test body. -->
<!-- prompt: quote_each_native_case -->
For each listed native case, return exactly one coverage entry starting with its TC ID followed by a space. Use its exact file path as candidate_location. A covered verdict must quote the executable assertions from that test's own body, not another case, a fixture, or metadata. Native case paths: {case_paths}

If a check uses a shared assertion helper, cite the case-body call and verify the helper actually asserts the expected result. Do not count the call name alone as proof.
<!-- /prompt -->
