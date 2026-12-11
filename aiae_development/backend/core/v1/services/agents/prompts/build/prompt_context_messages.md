<!-- Purpose: Turns the selected runtime profile into instructions for application and verification generation. -->

# Prompt context prompts

## Runtime instruction

<!-- Purpose: Supplies the runtime ID, check commands, and actual JUnit output requirements. -->
<!-- prompt: runtime_instruction -->
## Selected runtime contract
{model_dump_json_indent}
Use runtime_id={profile_id}. Native checks must write runner-produced JUnit XML
to their configured report paths. Commands substitute ${{PROJECT}}, ${{WORK}},
${{VERIFICATION}}, ${{DEVELOPER_REPORT}} and ${{ACCEPTANCE_REPORT}} where the
selected runner provides them. PROJECT is not an environment variable. The
controller's Python is infrastructure, not an application language requirement.
<!-- /prompt -->

<!-- Purpose: Defines source visibility and report paths for in-process verification only. -->
<!-- prompt: in_process_acceptance -->
## In-process acceptance
Resolve available candidate files from AIAE_PROJECT_DIR and frozen verification
files from AIAE_VERIFICATION_DIR. Do not infer the candidate root from the test
file or use a filesystem-root alias. Use the provisioned AIAE_DEVELOPER_REPORT
and AIAE_ACCEPTANCE_REPORT paths for their respective native results.
<!-- /prompt -->

<!-- Purpose: Defines the public test and native report channels without assuming access to candidate files. -->
<!-- prompt: isolated_http_acceptance -->
## Isolated HTTP acceptance
Use AIAE_ACCEPTANCE_URL for the running application and AIAE_VERIFICATION_DIR
for frozen verification files. The verifier cannot read candidate source,
private logs or datastores. Where the approved case also requires a private
assertion, use runner-produced developer evidence from
AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR. A public HTTP response cannot prove an
internal outcome. Let the configured runner supply the acceptance report path.
<!-- /prompt -->
