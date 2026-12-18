<!-- Purpose: Sets the scope of verification planning, contract creation, and partitioned test generation. -->

# Verification generation prompts

## This is execution scope planning not executable

<!-- Purpose: Classifies platform-case execution scope without asking for executable tests. -->
<!-- prompt: this_is_execution_scope_planning_not_executable -->
This is review of execution scope and the public interface contract. Do not require or write executable files in this pass.

**Assign proof to the right executor.** Review each platform_cases mapping against its original TC ID and full expected result. Defer an operation only when an explicitly provisioned controller capability covers that exact operation:
- git.source_policy checks excluded secrets and runtime assets. It does not prove maintainer instructions, setup, startup, developer tests or shutdown.
- git.tests_required checks the source-bound delivery gate, including refusal to merge a PR when required checks fail. Running the application's linter or developer tests remains native.
- delivery.handover checks actual delivery evidence: source and QA pack, exact frozen case-to-requirement traceability, a business-only unexecuted UAT sheet and completed Git delivery. A native application test, endpoint inspection or Git success alone does not prove the pack's traceability. Do not ask application code to create the controller's pack.
UI, API, storage, cryptography and developer-test proof remain native. Original cases not validly deferred receive executable tests in the next pass.

**Make one unambiguous public contract.** Require exact public operations, request and response fields, success and error status values, entrypoints, configuration keys and test setup. Endpoint names or alternatives that separate batches would have to resolve are insufficient.

**Check each original native case's reachability.** Verify that complete setup, fault and recovery conditions can be exercised through the documented contract without guessed private helpers. Required exception, provider failure, lease race, restart and timeout checks need provisioned, observable controls. Any necessary test-only seam must have explicit test configuration, disabled defaults and defined authorization.

**Check configured boundaries.** Trace each required role from its exact disposable fixture or injection procedure through successful login. Flag missing credentials, password guessing, and an unauthorized provisioning path. Every case requiring private proof must identify its exact developer report, test name and assertion in the shared contract. Keep business and authentication time independent. Session expiry needs an active-session positive control and a supported short TTL or isolated time fixture. Preserve approved thresholds, decisions and fail-closed secret handling.
<!-- /prompt -->

## Define only the shared public application interface

<!-- Purpose: Defines shared public interfaces and setup for the whole test baseline without writing files. -->
<!-- prompt: define_only_the_shared_public_application_interface -->
Define only the shared public application interface and test setup contract for this entire baseline. Do not write files or application code. Preserve specified paths, inputs, outputs and error rules exactly. All later test batches will use this contract without changing it. Specify stable public UI locators, external configuration, startup/readiness/cleanup commands and response schemas. Where persistence inspection is required, specify only the inspection boundary the selected runtime actually provides. Do not require private helpers or direct private-store access from an isolated HTTP verifier. Include a real test secret configuration for test processes, not a default secret in application source. Preserve original TC IDs in platform_cases; never invent TC-PLAT or a new namespace. Allowed IDs: {sorted_cases}. Provisioned controller capabilities: {profile_else}. git.source_policy checks secrets/runtime-asset exclusion; git.development_only checks that real Git writes preserve other branches. git.tests_required attests the source-bound passed-test gate enforced before publishing or merging; failed candidates cannot enter Git delivery. delivery.handover checks the actual QA pack, its exact frozen test-to-requirement matrix against the approved baseline, the business UAT sheet, and the Git receipt. Use this capability for operational handover or test traceability evidence. They run after application QA, never inside the application or its offline container. Assign only cases that expect those operations.
<!-- /prompt -->

## Protected file paths are relative to the

<!-- Purpose: Constrains generated verification paths to the verification directory and its allowed patterns. -->
<!-- prompt: protected_file_paths_are_relative_to_the -->
{request_system_instruction}
Protected file paths are relative to the verification directory, NOT the application directory. Allowed exact glob patterns: {test__py}. Emit at most TWO self-contained test files.<!-- aiae:space -->
For this partition, every original TC means only the IDs in the current partition assignment. Retry feedback does not change membership. Do not include other cases. The host combines and reviews all partitions against the full baseline.
<!-- /prompt -->

## This response is one part of a

<!-- Purpose: Generates tests only for the original case IDs assigned to this partition. -->
<!-- prompt: this_response_is_one_part_of_a -->
This response is ONE PART of a larger suite. Cover ONLY these original TC IDs: {sorted_selected}. Do not include other cases; the host combines every partition. Write complete real tests for this part, never placeholders. Use at most two self-contained test files; do not import support from another part. The runner recursively discovers partition folders. Shared immutable public contract:
{shared_contract}

Use the supplied contract without changing its paths, response shapes or settings. Return `"contract": "Shared contract"` and an empty `platform_cases` list. The host attaches the approved contract and platform cases. Keep helpers inside this partition.
<!-- /prompt -->
## Isolated HTTP verification

<!-- Purpose: Supplies the HTTP verifier boundary only for provisioned isolated HTTP profiles. -->
<!-- prompt: isolated_http_verification -->
Call the running application through AIAE_ACCEPTANCE_URL for public behavior. Read frozen tests from AIAE_VERIFICATION_DIR. The verifier has no application checkout or AIAE_PROJECT_DIR. Do not import candidate source, read its private store, or launch another app. For expiry cases use the worker's provisioned AIAE_ACCEPTANCE_RESET_TOKEN_TTL_SECONDS, AIAE_ACCEPTANCE_VERIFICATION_TOKEN_TTL_SECONDS or AIAE_ACCEPTANCE_SESSION_TTL_SECONDS as applicable.

Assert the expected status and required state for each HTTP setup step before testing the business outcome. For successful setup requests in isolated pytest, use the provisioned fixture `assert_http_setup(request, expected_status, step="Short setup label", expected_fields={{"status": "active"}})` with a real urllib Request and contract-defined values. Pass `expected_fields={{}}` to capture a JSON object for a follow-up check, or omit it only for a status-only prerequisite. When a later action needs a record, verify its required state and use the resulting ID. Use the ordinary test client for the business action or an expected rejection. Setup failure reports expose status and unmet field names without request details or response values.

For internal outcomes such as source structure or private log emission, check the runner-produced developer result through its documented report channel. For a source-only case, bind the exact case ID to a developer test that asserts that structure. A public status does not establish that private outcome.
<!-- /prompt -->

## Browser verification

<!-- Purpose: Supplies browser-specific assertion guidance when approved screens are in scope. -->
<!-- prompt: approved_browser_verification -->
Use stable accessible locators, real event or response barriers, and the approved viewports. Assert relevant keyboard navigation, focus order and visible focus, required empty/loading/error states, primary controls, and overflow when in scope. Use geometry or computed state for layout. For pending requests, hold the real request with a nonblocking browser routing barrier, assert the pending state and request count, then release or fail it and verify recovery. Never make a required assertion conditional on visibility or file existence.
<!-- /prompt -->
