<!-- Purpose: Carries validation corrections into retries of incomplete or malformed build responses. -->

# Structured generation prompts

## Controller validation corrections all still apply

<!-- Purpose: Appends all outstanding controller corrections to the original instructions before resuming. -->
<!-- prompt: controller_validation_corrections_all_still_apply -->
{request_system_instruction}
Controller validation corrections (all still apply):
{join_corrections}
<!-- /prompt -->

## Resume the unfinished draft return a complete

<!-- Purpose: Requests a complete resumed draft that satisfies all accrued corrections. -->
<!-- prompt: resume_the_unfinished_draft_return_a_complete -->
Resume the unfinished draft. Return a complete corrected response satisfying every controller correction above.
<!-- /prompt -->

## The provider response did not match the

<!-- Purpose: Requests a schema-valid replacement while preserving earlier corrections. -->
<!-- prompt: the_provider_response_did_not_match_the -->
The provider response did not match the required schema. Return a complete structured response that preserves all previous corrections. {error_message}
<!-- /prompt -->

## Controller validation corrections all still apply 2

<!-- Purpose: Reattaches all controller corrections to the original instructions on a replacement retry. -->
<!-- prompt: controller_validation_corrections_all_still_apply_2 -->
{request_system_instruction}

Controller validation corrections (all still apply):
{join_corrections}
<!-- /prompt -->

## Return a complete corrected response for the

<!-- Purpose: Requires a full corrected response that retains already-valid incremental edits. -->
<!-- prompt: return_a_complete_corrected_response_for_the -->
Return a complete corrected response for the original inputs. Keep valid prior corrections; for incremental edits include their edits again, not only the latest fix. Correct the response contract: {str_error}
<!-- /prompt -->
