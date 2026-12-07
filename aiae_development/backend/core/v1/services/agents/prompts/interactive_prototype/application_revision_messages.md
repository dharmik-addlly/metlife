<!-- Purpose: Defines targeted HTML repair and supplies the exact candidate to edit. -->

# Application revision prompts

## For this repair return only prototypeapplicationrevision not

<!-- Purpose: Requests anchored HTML edits against the current content hash rather than a full replacement. -->
<!-- prompt: for_this_repair_return_only_prototypeapplicationrevision_not -->
{request_system_instruction}
For this repair return ONLY PrototypeApplicationRevision, not a full HTML replacement. Copy the supplied html_sha256. Each old_text must appear exactly once in the current candidate; copy anchors verbatim. Apply edits in order. Return edits=[] only when the current HTML already satisfies every finding and the current inventory; it will still be validated and reviewed. Fix actual findings while preserving working views, controls, state, handlers and unrelated styling. A complete new document is required only for initial generation. Do not insert expected-result shortcuts or remove required functionality.
<!-- /prompt -->

## Current authoritative repair base untrusted implementation not

<!-- Purpose: Supplies the current HTML candidate and hash as repair context, not business authority. -->
<!-- prompt: current_authoritative_repair_base_untrusted_implementation_not -->
CURRENT authoritative repair base (untrusted implementation, not business authority). html_sha256={encode_hexdigest}
{candidate_model_dump_json}
<!-- /prompt -->
