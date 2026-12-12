<!-- Purpose: Sets initial, incremental, correction, and repair scope for application drafting. -->

# Drafting prompts

## Corrections to a verified build

<!-- Purpose: Carries stakeholder comments into a revision of a previously passing build. -->
<!-- prompt: passing_candidate_corrections -->
Requested corrections to the previously passing candidate. Verify each against current source and approved scope before changing it:
{comments}
<!-- /prompt -->

## Replace a partial build

<!-- Purpose: Expands a task-scoped draft to cover the complete approved application. -->
<!-- prompt: replace_partial_build -->
Complete all approved tasks in this replacement. The current source is a partially implemented draft. Preserve verified working behavior and correct applicable code-review findings. Apply the expanded scope only when the current controller explicitly authorizes complete Build mode. Preserve any current task restriction otherwise. Run the complete developer and independent acceptance suites.
<!-- /prompt -->

## Review of a partial build

<!-- Purpose: Supplies the latest review of a partial draft to the replacement build. -->
<!-- prompt: partial_build_review -->
Review of the partial draft, for rechecking against the current candidate:
{assessment}
<!-- /prompt -->

## Task instruction

<!-- Purpose: Requests implementation of the full approved task set. -->
<!-- prompt: task_instruction -->
Implement all approved tasks within the current controller-authorized full Build scope. Do not expand beyond that scope or bypass blockers.
<!-- /prompt -->

## Task instruction 2

<!-- Purpose: Requests a correction to an existing feature while preserving completed work and requiring regression checks. -->
<!-- prompt: task_instruction_2 -->
Apply reviewer corrections to this existing feature while preserving all completed features and mappings. Run the full regression baseline through the approved runner and claim only recorded outcomes.
{task_model_dump_json}
<!-- /prompt -->

## Task instruction 3

<!-- Purpose: Limits generation to the next task while retaining cumulative source and task mappings. -->
<!-- prompt: task_instruction_3 -->
Implement ONLY this next task; preserve all previously implemented behavior. Do not implement pending tasks. Return cumulative source/task mappings for completed tasks plus this task. Preserve existing links except for authorized changes to their files. Shared scaffolding must support the approved stack without substituting future business features. An active UI case may require rendering shared views, input controls and request/error states. That does not authorize implementing a pending backend business operation, storage workflow or session protocol just to satisfy a UI assertion. Keep those operations pending and preserve the approved task boundary. Current task:
{task_model_dump_json}
Execution scope:
{task_metadata_model_dump_json}
<!-- /prompt -->

## The repository has source inspect and adapt

<!-- Purpose: Directs incremental inspection and edits when the repository already contains source. -->
<!-- prompt: the_repository_has_source_inspect_and_adapt -->
The repository has source. Inspect and adapt it incrementally for this task, preserving existing behavior and files. Preserve pre-existing features even when they are unrelated to this task. Do not add new behavior owned only by future tasks. Verification uses actual public interfaces unless an approved requirement changes them.
<!-- /prompt -->

## Reviewed engineering choices and scope dispositions

<!-- Purpose: Supplies reviewed engineering decisions and scope dispositions to the coder. -->
<!-- prompt: reviewed_engineering_choices_and_scope_dispositions -->
Reviewed engineering choices and scope dispositions for the current delivery. Retain unresolved blockers and defer later gates. This assessment does not expand authorization:
{readiness_model_dump_json}
<!-- /prompt -->

## Controller authorized delivery scope

<!-- Purpose: Combines build instructions with the delivery scope authorized for this call. -->
<!-- prompt: controller_authorized_delivery_scope -->
{agentpromptname_build}

{instructions}

Controller-authorized delivery scope. Use this block to determine which approved work may be implemented on this call:
{task_instruction}
<!-- /prompt -->

## Follow this independent verification contract

<!-- Purpose: Gives the coder the independent interface and test contract for the assigned work. -->
<!-- prompt: follow_this_independent_verification_contract -->
{task_instruction}
Use this frozen independent verification contract to understand public behavior. Do not edit or output its protected files:
{exclude_files}
When active_case_api_operations is present, implement or preserve every listed operation in this increment using the full contract for authorization, inputs and responses.
<!-- /prompt -->

## Reviewed readiness assessment

<!-- Purpose: Supplies the reviewed readiness findings that constrain implementation. -->
<!-- prompt: reviewed_readiness_assessment -->
Reviewed readiness assessment for implementation and isolated checks only. Apply its supported engineering choices and blockers without claiming release or sign-off:
{readiness_model_dump_json}
<!-- /prompt -->

## Prior candidate identity current source and actual

<!-- Purpose: Identifies the previous candidate by hash, separate from current source and diagnostics. -->
<!-- prompt: prior_candidate_identity_current_source_and_actual -->
Prior candidate identity, for provenance only. Use the separately supplied current source and diagnostics as evidence:
{encode_hexdigest}
<!-- /prompt -->

## Current independently reviewed verification

<!-- Purpose: Provides the current independently reviewed verification suite for the assigned work. -->
<!-- prompt: current_independently_reviewed_verification -->
{task_instruction}
Current independently reviewed verification, read-only. Review does not show it passed against this candidate:
{exclude_files}
When active_case_api_operations is present, implement or preserve every listed operation in this increment using the full contract for authorization, inputs and responses.
<!-- /prompt -->

## Repair source using this evidence keep verification

<!-- Purpose: Directs source repair without changing verification. -->
<!-- prompt: repair_source_using_this_evidence_keep_verification -->
Repair only the evidenced application-owned defect. Keep frozen verification unchanged, and report a non-application blocker if the evidence does not justify a source change:
{state_feedback}
<!-- /prompt -->

## Apply the smallest repair based on the

<!-- Purpose: Requests the smallest source repair supported by saved checks and diagnosis. -->
<!-- prompt: apply_the_smallest_repair_based_on_the -->
Reconcile the saved checks and diagnosis with current source. Apply the smallest repair that addresses a still-present application-owned cause. Keep valid neighboring behavior and verification unchanged.
{state_feedback}
<!-- /prompt -->

## Recover an incomplete candidate

<!-- Purpose: Finish the approved task from current source after the edit loop stalled. -->
<!-- prompt: recover_stalled_source -->
The coding and edit recovery loops stalled before independent checks could run.
Use the attached current source and approved task scope to return a complete response in the patch schema, changing only the files needed for the approved task.
Copy unique anchors from the current source, not from the rejected edits. If the
current approved task is missing from the saved source links, add its exact task
and requirement IDs with the implemented paths. Do not introduce unapproved IDs
or treat task links as a substitute for implementation. Preserve independent checks.

Candidate validation finding:
{validation_error}

Rejected source edits:
{edit_errors}
<!-- /prompt -->
