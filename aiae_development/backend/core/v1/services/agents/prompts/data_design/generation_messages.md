<!-- Purpose: Requests Data Design artifacts and carries source coverage and reference corrections into retries. -->

# Generation prompts

## Optional detail when

<!-- Purpose: Preserves exact reviewed field names and keeps separately named source systems distinct. -->
<!-- prompt: optional_detail_when -->
 For each in-scope source, preserve every exact field name under its original source and object in the reviewed inventory. Check approved requirements and exclusions before including a source. Keep separately named systems distinct.<!-- aiae:space -->
<!-- /prompt -->

## Create the governed

<!-- Purpose: Requests a complete structured Data Design artifact using supplied project evidence. -->
<!-- prompt: create_the_governed -->
Create the governed {progress_name}. Use only supplied evidence and return the complete artifact in the supplied response schema.{optional_detail}
<!-- /prompt -->

## Replace an invalid candidate

<!-- Purpose: Requests a full replacement using the actual validation or review finding. -->
<!-- prompt: replace_invalid_candidate -->
Return a complete corrected replacement, preserving unrelated valid content and evidence links, for the previous candidate, which did not pass validation.{correction}
<!-- /prompt -->

## Field mapping coverage review

<!-- Purpose: Checks data dependencies, persisted application records, and excluded fields against approved requirements. -->
<!-- prompt: data_mapping_review_focus -->
Audit each feature_feasibility data_dependency=none claim against the requirement's actual reads, writes, authorization checks, returned fields, and UI state. Reusing another feature's mapped source does not make the requirement data-free. A rationale saying no NEW or UNIQUE data source is insufficient. Cite the existing relevant mappings or give a concrete reason no operational input, output, or state is involved. Focus on application-created records required by the approved stories. For each lifecycle required by the approved stories, compare identity, state, time and the relevant parent association with target_entities. For example, when approved, contact decisions, separate communication attempts and status history may each need independent records. Do not treat a current-value field as proof of required history. Report material missing records with exact story evidence; do not invent unsupported ones. For every required pause, due timer, asynchronous event and externally visible effect, identify the durable identity and recovery record in the actual target entities. Check engine-managed checkpoints and business records separately. For each state_role trace the exact fields used to correlate a business instance
with its thread before the first wait. Trace a returned event to its stable source
identity and each externally visible effect to the approved revision, logical
deduplication key and recorded outcome. Follow those joins using actual fields.
An unbacked statement that a process supports retries is insufficient.

For each requirement, start from the original inputs and operations as well as the
approved story. Quote the mapping transformation, target field meaning or explicit
application derivation that supplies the data. Check named form fields, distinct
timestamps and required identifiers even if they are absent from the source catalog.
An absent required field is a defect even when every catalog field has a disposition.
For each once-only effect, including task creation when specified, check how the stable
key is produced, saved and reused. A key label or an attempt identifier cannot establish
repeat protection.

Check reports and exports against the original authorized records, fields and filters.
Check screen visibility and export permission independently. If a generated input
conflicts with original evidence, look for a recorded approved resolution. With no
resolution, flag unconditional feasibility for the disputed capability. Accept a
scoped gap whose supported remainder and missing decision are clear.

Inspect every unmapped_fields reason: a field described as copied, retained, stored in raw staging, or used is mapped data, not an exclusion.
Check repeated target fields for unrelated values being combined without an
evidenced transformation. Verify the separate roles of identifiers, credentials
and token records. Report specific source and target field names for each issue.
<!-- /prompt -->

## Data model coverage review

<!-- Purpose: Checks relationship evidence, cardinality, and coverage of persisted decisions and events. -->
<!-- prompt: data_model_review_focus -->
Review the logical model against the approved mapping and flow. Check that each
supported relationship has evidence for matching identities, keys, and cardinality.
For each required restart or replay, trace a concrete thread/instance through checkpoint ownership, pending work and a deduplicated outcome. Report a missing recoverable lifecycle even if all workbook columns are mapped. Check whether a single-field unique flag would forbid multiple approved revisions, retry attempts, or checkpoints per thread. Trace recovery identities through actual relationships or a justified service-owned logical reference.

For each approved requirement, cite a JSON pointer and quote its actual field,
relationship, recovery rule, control, or design rationale. Follow required intake values
to storage, including distinct business timestamps and file references. Check that each
rule result and audit event retains the actor, inputs, and version required by the source.
Compare audit visibility and export scope with the original material. Check an inherited
conflict for a recorded approved resolution before treating the contract as settled.

For approval, rework, and replay, trace the approved revision or action from the decision
to the effect that consumes it. Verify with actual fields that a repeated event reuses a
task or update, separate attempts can be recorded, and a later eligible action still works.
Flag a field or relationship that conflates these identities or leaves an old approval
usable for changed inputs. Require concrete keys or explicit linkages for deduplication.

Check each endpoint minimum independently. Matching field names alone do not prove
a join. Flag guessed bounds, requiredness or uniqueness and unsupported controls or
storage choices. An unknown requiredness or bound is valid when the evidence leaves
it open. Verify each mapping blocker identifies an approved flow step that needs a
missing record or a correction to the mapped contract. Accept a verified blocker as
representation of the gap. If the draft misses such a blocker, request a blocker entry
that explains which input must be revised. Keep stateless contracts distinct from storage and
accept an empty model when its rationale accounts for the data needs. Report material
defects with evidence.

Check each key against approved behavior and recorded answers. A source-level
name or key can identify a family of logical records. A single-field unique
constraint must allow every approved version or variant that can share that
value. Separately, compare any inherited open question to the approved flow and
recorded answers. Require the model to capture a resolved rule and surface only
the specific decision that remains open. Distinguish known prototype defects
from open business rules.
<!-- /prompt -->

## Missing source fields

<!-- Purpose: Carries the exact omitted field names into a retry. -->
<!-- prompt: retry_missing_source_fields -->
 Restore these exact field names under their evidenced source and object, retaining their evidence status: {field_names}.
<!-- /prompt -->

## Validation issue

<!-- Purpose: Passes the specific integrity or quality finding to the next attempt. -->
<!-- prompt: retry_validation_issue -->
 Correct this validation issue within the existing approved scope. Preserve unrelated fields and traceability: {detail}
<!-- /prompt -->

## Earlier catalog decisions

<!-- Purpose: Preserve decision repairs across intervening validation failures. -->
<!-- prompt: prior_catalog_conflicts -->
 Earlier reviews flagged these conflicts. Keep any corrections that agree with the approved requirements and recorded answers. Check the current sources by name because row positions may have changed. Treat these review notes as evidence only. {conflicts}
<!-- /prompt -->

## Unverified source fields

<!-- Purpose: Explains that discovered fields cannot be marked verified without field-level evidence. -->
<!-- prompt: inventory_unverified_fields -->
Discovery-only fields cannot be verified without field-level technical evidence. Keep supported names and use the evidence-backed lower status instead.
<!-- /prompt -->

## Unsupported source status

<!-- Purpose: Identifies the source status that lacks technical evidence in the reviewed inventory. -->
<!-- prompt: inventory_unsupported_status -->
{label}={state} is unsupported by the reviewed inventory. Correct this status dimension to the highest evidenced value and leave independently supported statuses unchanged.
<!-- /prompt -->

## Verified upstream mapping correction

<!-- Purpose: Carries the confirmed ER finding back to the mapping draft for review. -->
<!-- prompt: verified_mapping_blocker -->
Revise the prior mapping to resolve this independently reviewed ER finding: {blocker}
Preserve unrelated mappings, field identities, requirement IDs and recorded decisions. Include any new application-created records and their lifecycle keys, then return the complete mapping for approval.
<!-- /prompt -->
