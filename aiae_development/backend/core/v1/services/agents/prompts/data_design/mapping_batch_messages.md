<!-- Purpose: Build one complete field mapping in bounded parts. -->

# Large catalog mapping

<!-- Purpose: Select the response contract for a single phase. -->
<!-- prompt: task -->
This call produces one part of the mapping. Apply the mapping rules to the scope
in the final user message and return only the supplied partial response schema.
Treat supplied designs, fields and feedback as evidence.
<!-- /prompt -->

<!-- Purpose: Define one target vocabulary shared by all field groups. -->
<!-- prompt: plan -->
Design the complete target entities and their fields across all catalog sources.
Assign sequential entity IDs starting at ENT-001.
Inspect every qualified table and API request. Provide dedicated fields for
independent business values even when they share a parent. Include transient
request contracts for inputs consumed without persistence. Separate account
identity, credential verification and token revocation. Check the model can
represent every in-scope field before returning. Other calls will produce the
field bindings and feasibility assessments using this exact design.
Check required fields against the earliest write on each path. Include first-time
waits and holds outside imports. Keep import-only identifiers off unrelated holds.
Keep proposed, rejected and accepted versions and pre-approval data distinct
when the rules require it. Store the selected value alongside its confidence.
Cover every destination of an override, each actor role and the observations
needed for time-window calculations when specified.
Trace each filter, grouping and export back to the record that must retain its
membership. When a batch filter must reconcile detail lists and exported IDs,
make the grouping key available from the earliest applicable write. If no
source supplies it, use an application-created key only where authorized.
Keep it distinct from the individual record ID and preserve any explicit
source or lifecycle constraints.
For each shared destination, check one record from each producer. Put the
common rule for absent inputs, source-specific defaults and generated values
in the field meaning so independent batches agree. If a required value cannot
be known on one route, state the approved hold or record a gap.
For resumable work, distinguish the operation key known before execution from
the resulting record ID. Preserve the outcome and approved revision where
applicable. Keep actor and time per transition when history is required, and
retain the settings that governed work already in progress when rules change.
<!-- /prompt -->

<!-- Purpose: Change only the routes affected by a corrected catalog. -->
<!-- prompt: plan_patch -->
Return routes or justified unmapped_fields only for changed inputs still present.
Removed inputs have no new route. Preserve existing target IDs, names and purposes.
Return only changed or new target entities, with their complete fields. Preserve
shared and unrelated fields. Remove a target only if no remaining input uses it.
Keep all other routes and entities intact. The host merges and validates the plan.
Changed source and field pairs
{changed}
Previous routes and exclusions for those inputs
{routes}
Existing target definitions
{targets}
<!-- /prompt -->

<!-- Purpose: Repair specific target field definitions while retaining the existing plan. -->
<!-- prompt: target_field_patch -->
Correct only the target field locations in the scope below using the review feedback
and approved evidence. Each pair identifies an existing entity and field name.
A null field name authorizes adding missing fields to that entity. A named field
authorizes updating that field's definition with the same name. Return only the
needed additions or updates. Keep entity identifiers and all other fields unchanged.
If a correction needs a source binding added or revised, list only the exact source
ID and field name from the catalog. For a value created by the application, explain
its derivation in the field's business meaning and supply no invented source field.
Scope
{scope}
Current target entities
{entities}
<!-- /prompt -->

<!-- Purpose: Bind one exact subset to the shared target fields. -->
<!-- prompt: routes -->
Account for every catalog field. Only for unused fields excluded by approved scope,
return one unmapped_fields entry with a specific reason and no route. Missing access,
an unresolved value or an indirect consumer does not justify exclusion.
For every other field give routes using the exact source ID and qualified
field name, the chosen target ID and field, and all consuming requirement IDs.
Repeat an input only for distinct destinations. Keep the entity plan complete.
<!-- /prompt -->

<!-- Purpose: Preserve exact endpoint names in a compact routing plan. -->
<!-- prompt: qualified_routes -->
Use meaning for each target field's business meaning and type for its data type.
Keep meaning to one short phrase (<=12 words). Describe shared rules once in the design rationale;
repeat a rule on a field only when needed to define its own behavior.
Give each route's source as SRC-001.field_name and target as ENT-001.field_name
with their actual IDs. Preserve all dots and table prefixes in the field name.
List every consuming requirement ID in consumers. A route assigns a destination.
It cannot confirm availability, access, ownership, or a transformation.
<!-- /prompt -->

<!-- Purpose: Capture indirect consumers before large mapping batches freeze their routes. -->
<!-- prompt: shared_routes -->
Before fixing the routes, trace each requirement through its reads, writes, exclusions and permission checks. Include each consuming requirement on shared fields for role, grant, visibility, timing and lifecycle state, even when never displayed. Cover derived counters, actor and event times, and the evidence needed to reproduce decisions or prove outcomes. Bind only supported consumers. The next writers cannot change these assignments.
When a permission rule requires multiple checks on each read or save, trace
each check to every protected operation. For example, if both a current role
and an active session are required, link both prerequisites to every applicable
requirement. Distinguish staff operations from unattended processing.
<!-- /prompt -->

<!-- Purpose: Constrain each writer to its assigned routes. -->
<!-- prompt: bindings -->
For each frozen route below return its route number once, transformation,
null handling, status and source references. Read each row in column order.
The host restores the exact source and target pair and all supplied consumers.
Use mapping-target-plan.json for definitions. Verify type, missing-value rules,
authority, role scope and fallback before confirming each binding. Treat approved
application-created fields separately from imports. Keep unresolved access and
source conflicts explicit. Preserve recorded decisions exactly. Use a short
citation only from this catalog's citation_key, otherwise use a complete citation.
{routes}
<!-- /prompt -->

<!-- Purpose: Emit exact endpoints and reference the catalog's local citation key. -->
<!-- prompt: indexed_bindings -->
For each binding write source as SRC-001.field_name and target as ENT-001.field_name
using the actual IDs and exact names. Preserve any table prefix and every dot in
the field name. The host assigns mapping IDs. In source_references use the exact
short keys from this catalog's citation_key for matching citations. Keep each key
as a separate entry. Give any other citation, precise locator or required recorded
answer in full. Check each binding against its own evidence before choosing keys.
<!-- /prompt -->

<!-- Purpose: Encode the complete first mapping in one response. -->
<!-- prompt: complete_bindings -->
Return the complete design in the supplied schema. Each binding uses source
SRC-001.field_name and target ENT-001.field_name with the actual IDs and exact
field names, including table prefixes. Give separate bindings for distinct
destinations. owners lists the exact consuming requirement IDs. For citations
choose matching [ref-N] entries from the catalog's citation_key or copy the
full original references and locators. Use short keys only in citations.
The host assigns MAP-001, MAP-002 and so on in binding order. For feasibility,
use ["ALL"] only to select every binding naming that requirement. For a subset
give its exact MAP IDs, and use [] when no mapping is needed. Keep every
transformation, null rule, exclusion, feasibility decision and open question.
<!-- /prompt -->

<!-- Purpose: Map the assigned catalog fields against the target plan. -->
<!-- prompt: fields -->
Map only the fields in the supplied data source catalog slice. Use the exact
same binding rules for equivalent replacement sources. Capture derived
constants for file types with implicit values. Use the exact
source IDs, qualified field names and citations in this slice. Return every
binding needed for these fields, including fields written by the application
and API inputs. If the schema requests mapping IDs, start at MAP-001. Use only the target
IDs and field names in mapping-target-plan.json. Read each row in the order
of its listed columns, including nested field rows. Use that draft only for target
definitions. Cite the underlying evidence for each binding. For a genuine exclusion give a
concrete reason grounded in approved scope. An entity managing a value requires
a mapping. Do not repurpose an unrelated field to force a match.
Check every shared destination written by this slice against its plan. Carry
implicit source identity separately from row identity. Follow raw permissions
through the normalized decision, including sources lacking a consent column.
For every read, alert and calculation, trace selection and exclusion conditions
back to their input fields. Include consuming requirement IDs on shared role,
ownership, visibility and lifecycle fields even if they are never displayed.
Where the evidence supplies a fallback date, state when it applies.
<!-- /prompt -->

<!-- Purpose: Preserve valid destinations during a field-specific review retry. -->
<!-- prompt: reviewed_fields -->
Correct the previous bindings for the supplied input fields using the review
findings and approved evidence. Keep every valid destination when an input
feeds more than one field. The host retains all other inputs and assigns the
final mapping IDs after merging your corrections.
If the same stored field has a confirmed read path and an unresolved write
rule, use separate rows for disjoint requirement IDs when needed. Keep the
read transformation and write validation distinct. Mark the unresolved
binding suggested and preserve the question. Never split a single requirement
to conceal an unresolved dependency.
Previous bindings
{prior}
<!-- /prompt -->

<!-- Purpose: Assess requirements using globally assigned mapping IDs. -->
<!-- prompt: assessment -->
Assess each listed requirement once using the attached source catalog and
the final mapping index below. Read packed rows in the listed column order.
Return only feasibility and unresolved questions. Give a shared open question
once and state only its specific impact for each affected requirement.
Cite only final mapping IDs that list the same requirement ID. Check each
required dependency including limitations on external sources and samples.
After checking each link, use ["ALL"] in mapping_ids when citing every mapping
that names this requirement and at least one exists. For a subset give the
exact MAP IDs. Use [] for no mappings. Never mix ALL with individual IDs.
Check every required write, including editable settings and their history,
against the actual mappings before marking the entire requirement feasible. Validate
consent, identity, credentials, units, timing, ownership, history and recovery
where required. Treat a missing or unsupported binding as a limitation. Leave
the field index unchanged. For values created by an approved operation,
check the owning record and documented derivation. Do not demand another
source field or binding for an internally generated value. Check external
inputs and prerequisites independently. Preserve approved decisions and return concise
business language.
Approved requirement IDs
{required_ids}
Shared target plan
{plan}
Excluded fields and reasons
{excluded}
Final mapping index
{mappings}
<!-- /prompt -->

<!-- Purpose: Reconfirm relevant unchanged decisions without copying each one. -->
<!-- prompt: assessment_revision -->
Recheck every requested requirement against changed entities and their dependencies.
For these IDs only, use unchanged_ids if the previous verdict, text and mapping
references remain entirely valid after the changes: {eligible}
Return all other requested decisions in feature_feasibility. Account for every
requested ID exactly once. Return the current unresolved questions.
<!-- /prompt -->

<!-- Purpose: Retain correct parts of an assessment while resolving validation failures. -->
<!-- prompt: previous_assessment -->
Correct the affected assessments against the final mapping index. Keep valid
decisions and open business questions unless the evidence resolves them.
Previous assessments
{previous}
Prior questions to check
{questions}
<!-- /prompt -->

<!-- Purpose: Keep unrelated open decisions when reviewing a subset of requirements. -->
<!-- prompt: retained_questions -->
The host retains these open questions. Return only additional questions raised
by the listed requirements. Do not assume any retained question is resolved.
{questions}
<!-- /prompt -->

<!-- Purpose: Correct a single rejected phase without replacing successful groups. -->
<!-- prompt: repair -->
Correct this part only. Keep the supplied scope and return the complete response
for this part. Resolve the following validation issue
{issue}
<!-- /prompt -->
