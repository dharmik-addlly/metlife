<!-- Purpose: Selects whether to repair a saved prototype draft or request a full replacement. -->

# Draft cache prompts

## Guidance

<!-- Purpose: Adds the latest failure and relevant earlier findings to a targeted repair of current HTML. -->
<!-- prompt: guidance -->
Fix the latest failed check with targeted edits to the current HTML. Only reopen earlier issues that still apply.
Latest check:
{feedback}
Earlier findings to recheck:
{fromkeys_feedback}
<!-- /prompt -->

## Guidance when

<!-- Purpose: Continues repairing the saved rejected draft when it can still be used. -->
<!-- prompt: guidance_when -->
Continue repairing this rejected draft.
<!-- /prompt -->

## Guidance otherwise

<!-- Purpose: Requests a corrected full replacement when targeted repair is not the selected path. -->
<!-- prompt: guidance_otherwise -->
Return a corrected complete replacement.
<!-- /prompt -->

## Preserve valid structure and behavior verify all

<!-- Purpose: Combines the selected retry guidance with previous findings and preserves valid behavior. -->
<!-- prompt: preserve_valid_structure_and_behavior_verify_all -->
{guidance} Preserve valid structure and behavior. Verify all prior findings:
{fromkeys_feedback}
<!-- /prompt -->
