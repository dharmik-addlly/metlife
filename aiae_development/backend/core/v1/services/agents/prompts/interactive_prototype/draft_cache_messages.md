<!-- Purpose: Selects whether to repair a saved prototype draft or request a full replacement. -->

# Draft cache prompts

## Guidance

<!-- Purpose: Adds the latest failure and relevant earlier findings to a targeted repair of current HTML. -->
<!-- prompt: guidance -->
Make targeted edits to the current HTML for the latest failed check. Reinspect earlier findings against this draft and fix only those still present.
For a broken generated click, bind its real listener after render or delegate within the application script scope. Do not use inline event handlers that reference private variables. Open the record linked to the selected item, never the first record as a fallback.
For a same-screen action, apply the planned change and show a visible result or meaningful validation feedback. Rerendering alone is not a result. Keep role checks and required inputs in place.
Latest check:
{feedback}
Earlier findings:
{fromkeys_feedback}
<!-- /prompt -->

## Guidance when

<!-- Purpose: Continues repairing the saved rejected draft when it can still be used. -->
<!-- prompt: guidance_when -->
Continue repairing the supplied rejected draft. Fix only findings that still apply
and preserve the rest.
<!-- /prompt -->

## Guidance otherwise

<!-- Purpose: Requests a corrected full replacement when targeted repair is not the selected path. -->
<!-- prompt: guidance_otherwise -->
Return a corrected complete replacement in the supplied response schema. Preserve
reviewed behavior not affected by the findings.
<!-- /prompt -->

## Preserve valid structure and behavior verify all

<!-- Purpose: Combines the selected retry guidance with previous findings and preserves valid behavior. -->
<!-- prompt: preserve_valid_structure_and_behavior_verify_all -->
{guidance} Preserve valid structure and behavior. Recheck these findings against the candidate and fix only issues that remain:
{fromkeys_feedback}
<!-- /prompt -->

## Replace the application document

<!-- Purpose: Recovers when the candidate is incomplete or an exact HTML patch cannot be applied. -->
<!-- prompt: replace_application_document -->
Return one complete HTML document in the required response schema. Do not return
patches or continue a partial document. Use the reviewed screen plan and source
inputs. If a complete prior document is supplied, keep its unrelated screens and
behavior intact. Use shared styles and interaction helpers to keep the document
compact. Close the HTML document and the structured response.
<!-- /prompt -->

## Regenerate a rejected draft

<!-- Purpose: Changes the repair strategy when the same candidate fails for the same reason. -->
<!-- prompt: regenerate_rejected_draft -->
The last repair reproduced the same validation findings. Produce a fresh complete
candidate from the approved evidence and original output contract. Preserve the
approved scope and any unaffected behavior in the supplied revision base. Resolve
these findings before returning the candidate.

{findings}
<!-- /prompt -->
