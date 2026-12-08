<!-- Purpose: Requests Data Design artifacts and carries source coverage and reference corrections into retries. -->

# Generation prompts

## Optional detail when

<!-- Purpose: Preserves exact reviewed field names and keeps separately named source systems distinct. -->
<!-- prompt: optional_detail_when -->
 Preserve every exact field name in the reviewed inventory. Recheck approved context and requirements for separately named systems and keep them distinct.<!-- aiae:space -->
<!-- /prompt -->

## Create the governed

<!-- Purpose: Requests a complete structured Data Design artifact using supplied project evidence. -->
<!-- prompt: create_the_governed -->
Create the governed {progress_name}. Use only supplied evidence and return the complete response schema.{optional_detail}
<!-- /prompt -->

## Replace an invalid candidate

<!-- Purpose: Requests a full replacement using the actual validation or review finding. -->
<!-- prompt: replace_invalid_candidate -->
Return a complete replacement for the previous candidate, which did not pass validation.{correction}
<!-- /prompt -->

## Field mapping coverage review

<!-- Purpose: Checks data dependencies, persisted application records, and excluded fields against approved requirements. -->
<!-- prompt: data_mapping_review_focus -->
Audit each feature_feasibility data_dependency=none claim against the requirement's actual reads, writes, authorization checks, returned fields, and UI state. Reusing another feature's mapped source does not make the requirement data-free. A rationale saying no NEW or UNIQUE data source is insufficient. Cite the existing relevant mappings or give a concrete reason no operational input, output, or state is involved. Focus on application-created records required by the approved stories. For EACH distinct contact decision, content review, communication attempt, hold and resume, handoff decision, and status history lifecycle, compare identity, state, time, and lead association with target_entities. A single Lead or MessageDraft text field is not a complete history. Report material missing records with exact story evidence; do not invent unsupported ones. Inspect every unmapped_fields reason: a field described as copied, retained, stored in raw staging, or used is mapped data, not an exclusion.
<!-- /prompt -->

## Data model coverage review

<!-- Purpose: Checks relationship evidence, cardinality, and coverage of persisted decisions and events. -->
<!-- prompt: data_model_review_focus -->
Review the logical model against the approved mapping and flow. Check that each
supported relationship has evidence for matching identities, keys, and cardinality.
Check each endpoint minimum independently. Matching field names alone do not prove
a join. Flag guessed bounds, requiredness or uniqueness and unsupported controls or
storage choices. An unknown requiredness or bound is valid when the evidence leaves
it open. Verify each mapping blocker identifies an approved flow step that needs a
separate record absent from approved mapping. Accept a verified blocker as the
correct representation of that gap. If the draft misses such a blocker, request a
blocker entry, not a new entity. Keep stateless contracts distinct from storage and
accept an empty model when its rationale accounts for the data needs. Report material
defects with evidence.
<!-- /prompt -->

## Missing source fields

<!-- Purpose: Carries the exact omitted field names into a retry. -->
<!-- prompt: retry_missing_source_fields -->
 Preserve these exact source field names: {field_names}.
<!-- /prompt -->

## Validation issue

<!-- Purpose: Passes the specific integrity or quality finding to the next attempt. -->
<!-- prompt: retry_validation_issue -->
 Fix this validation issue: {detail}
<!-- /prompt -->

## Unverified source fields

<!-- Purpose: Explains that discovered fields cannot be marked verified without field-level evidence. -->
<!-- prompt: inventory_unverified_fields -->
Discovery-only fields were marked verified without a verified field record.
<!-- /prompt -->

## Unsupported source status

<!-- Purpose: Identifies the source status that lacks technical evidence in the reviewed inventory. -->
<!-- prompt: inventory_unsupported_status -->
{label}={state} lacks technical evidence in the reviewed inventory.
<!-- /prompt -->
