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
Inspect every qualified table and API request. Provide dedicated fields for
independent business values even when they share a parent. Include transient
request contracts for inputs consumed without persistence. Separate account
identity, credential verification and token revocation. Check the model can
represent every in-scope field before returning. Other calls will produce the
field bindings and feasibility assessments using this exact design.
<!-- /prompt -->

<!-- Purpose: Bind one exact subset to the shared target fields. -->
<!-- prompt: fields -->
Map only the fields in the supplied data source catalog slice. Use the exact
source IDs, qualified field names and citations in this slice. Return every
binding needed for these fields, including fields written by the application
and API inputs. Use local mapping IDs starting at MAP-001. Use only the target
IDs and field names in the shared plan below. For a genuine exclusion give a
concrete reason grounded in approved scope. An entity managing a value requires
a mapping. Do not repurpose an unrelated field to force a match.
Shared target plan
{plan}
<!-- /prompt -->

<!-- Purpose: Preserve valid destinations during a field-specific review retry. -->
<!-- prompt: reviewed_fields -->
Correct the previous bindings for the supplied input fields using the review
findings and approved evidence. Keep every valid destination when an input
feeds more than one field. The host retains all other inputs and assigns the
final mapping IDs after merging your corrections.
Previous bindings
{prior}
<!-- /prompt -->

<!-- Purpose: Assess requirements using globally assigned mapping IDs. -->
<!-- prompt: assessment -->
Assess each listed requirement once using the attached source catalog and
the final mapping index below. Return only feasibility and unresolved questions.
Cite only final mapping IDs that list the same requirement ID. Check each
required dependency including limitations on external sources and samples.
Never claim full feasibility by citing only the available subset.
Approved requirement IDs
{required_ids}
Shared target plan
{plan}
Excluded fields and reasons
{excluded}
Final mapping index
{mappings}
<!-- /prompt -->

<!-- Purpose: Correct a single rejected phase without replacing successful groups. -->
<!-- prompt: repair -->
Correct this part only. Keep the supplied scope and return the complete response
for this part. Resolve the following validation issue
{issue}
<!-- /prompt -->
