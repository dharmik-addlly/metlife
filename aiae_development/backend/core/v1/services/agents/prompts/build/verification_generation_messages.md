<!-- Purpose: Sets the scope of verification planning, contract creation, and partitioned test generation. -->

# Verification generation prompts

## This is execution scope planning not executable

<!-- Purpose: Classifies platform-case execution scope without asking for executable tests. -->
<!-- prompt: this_is_execution_scope_planning_not_executable -->
This is execution-scope planning, not executable tests. Review platform_cases against their exact baseline cases. Only Git delivery/file-exclusion operations may use the declared Git capabilities. UI, API, storage, cryptography and developer tests must remain native application tests; never defer them. Unassigned cases receive executable tests next. Also require an unambiguous public interface: exact operations, request/response fields and statuses, entrypoints, external configuration and test setup. Reject unresolved alternatives for interfaces that separate test batches must share. Require explicit success/error HTTP status values, response JSON keys and setting names for every configurable boundary. A list of endpoint names alone is incomplete. git.source_policy proves only excluded secrets/runtime assets; it cannot prove maintainer documentation, dependency setup, startup, developer tests or shutdown. Those must remain native. git.tests_required DOES prove an operational PR merge is refused when the source-bound checks are failing; that case belongs to the controller because native application tests cannot call GitHub. Distinguish that merge refusal from actually executing a linter or developer tests, which remains native. delivery.handover covers the controller-produced source/QA pack, exact case-to-requirement traceability of its frozen evidence, business-only unexecuted UAT sheet and completed Git delivery. A case about auditing the pack's test-to-requirement matrix uses delivery.handover; endpoint discovery and git.source_policy do not prove traceability. It is proved after delivery, never by a native application test and never by Git success alone. Preserve its original TC ID; do not ask application code to manufacture its own QA pack. For EVERY original TC, verify that its complete setup and fault conditions can be reached using this contract, not guessed private helpers. Required exception, provider failure, lease race, restart and timeout tests need explicit injection/control interfaces and observable results. Declare any test-only fault seam precisely, guarded by explicit test configuration, with defaults disabled and defined authorization. Where authenticated roles are required, name exact seeded credentials or an explicit credential-injection procedure and a valid login/session path. A list of usernames without usable passwords is incomplete. For time-bound cases, define a deterministic initial business time and operations precise enough to reach every required boundary; relative whole-day/hour increments from the real current time cannot prove exact minute/second boundaries. Keep session time independent. For session-expiry cases, define a short positive configurable TTL with exact units/precision or a separate authentication-time fixture, including a successful active-session positive control before expiry. When the selected runtime provisions short reset, email verification or session lifetimes, document each as a QA override. Reject treating a provisioned test value as a deployment default. Preserve exact approved policy thresholds and distinguish any open decisions. Reject undocumented private fixture alternatives and new business policy such as sliding session renewal unless authorized by sources. Runtime environment fixture secrets must never become application fallback defaults. Preserve fail-closed missing-secret behavior in all modes; an invented production/test mode must not weaken the contract. Do not demand executable files at this step.
<!-- /prompt -->

## Define only the shared public application interface

<!-- Purpose: Defines shared public interfaces and setup for the whole test baseline without writing files. -->
<!-- prompt: define_only_the_shared_public_application_interface -->
Define only the shared public application interface and test setup contract for this entire baseline. Do not write files or application code. Preserve specified paths, inputs, outputs and error rules exactly. All later test batches will use this contract without changing it. Specify stable public UI locators, external configuration, startup/readiness/cleanup commands and response schemas. Where persistence inspection is required, declare its observable storage contract; never require private helpers. Include a real test secret configuration for test processes, not a default secret in application source. Preserve original TC IDs in platform_cases; never invent TC-PLAT or a new namespace. Allowed IDs: {sorted_cases}. Provisioned controller capabilities: {profile_else}. git.source_policy checks secrets/runtime-asset exclusion; git.development_only checks that real Git writes preserve other branches. git.tests_required attests the source-bound passed-test gate enforced before publishing or merging; failed candidates cannot enter Git delivery. delivery.handover checks the actual QA pack, its exact frozen test-to-requirement matrix against the approved baseline, the business UAT sheet, and the Git receipt. Use this capability for operational handover or test traceability evidence. They run after application QA, never inside the application or its offline container. Assign only cases that expect those operations.
<!-- /prompt -->

## Protected file paths are relative to the

<!-- Purpose: Constrains generated verification paths to the verification directory and its allowed patterns. -->
<!-- prompt: protected_file_paths_are_relative_to_the -->
{request_system_instruction}
Protected file paths are relative to the verification directory, NOT the application directory. Allowed exact glob patterns: {test__py}. Emit at most TWO self-contained test files.<!-- aiae:space -->
For this partition, every original TC means only the selected IDs in the latest message. Do not include other cases. The host combines and reviews all partitions against the full baseline.
<!-- /prompt -->

## This response is one part of a

<!-- Purpose: Generates tests only for the original case IDs assigned to this partition. -->
<!-- prompt: this_response_is_one_part_of_a -->
This response is ONE PART of a larger suite. Cover ONLY these original TC IDs: {sorted_selected}. Do not include other cases; the host combines every partition. Write complete real tests for this part, never placeholders. Use at most two self-contained test files; do not import support from another part. The runner recursively discovers partition folders. Shared immutable public contract:
{shared_contract}
<!-- /prompt -->
## Isolated HTTP verification

<!-- Purpose: Supplies the HTTP verifier boundary only for provisioned isolated HTTP profiles. -->
<!-- prompt: isolated_http_verification -->
Call the running application through AIAE_ACCEPTANCE_URL. Read frozen tests from AIAE_VERIFICATION_DIR. Do not import candidate source, read its private store, or launch another app. For expiry cases use the worker's provisioned AIAE_ACCEPTANCE_RESET_TOKEN_TTL_SECONDS, AIAE_ACCEPTANCE_VERIFICATION_TOKEN_TTL_SECONDS or AIAE_ACCEPTANCE_SESSION_TTL_SECONDS as applicable. Always exercise the actual outcome through the public interface.
<!-- /prompt -->

## Browser verification

<!-- Purpose: Supplies browser-specific assertion guidance when approved screens are in scope. -->
<!-- prompt: approved_browser_verification -->
Use stable accessible locators, real event or response barriers, and the approved viewports. Assert keyboard directions, visible focus, required empty/loading/error states, primary controls, and overflow when in scope. Use geometry or computed state for layout. For pending requests, hold the real request with a nonblocking browser routing barrier, assert the pending state and request count, then release or fail it and verify recovery. Never make a required assertion conditional on visibility or file existence.
<!-- /prompt -->
