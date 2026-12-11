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

<!-- Purpose: Establishes real privileged setup without shipping default accounts. -->
<!-- prompt: isolated_privileged_account -->
## Privileged setup on disposable storage
For approved cases that need privileged setup, the trusted runner injects
AIAE_ACCEPTANCE_ADMIN_EMAIL and a fresh AIAE_ACCEPTANCE_ADMIN_PASSWORD into
the isolated application and verifier only. The application provisions the
initial approved administrator role at startup on empty acceptance storage,
only when AIAE_ISOLATED_ACCEPTANCE is 1 and both values are supplied. Hash the
password and make startup idempotent across restarts. The test reads both
environment values and signs in through the real public login operation.
After each reset, use that session to create further prerequisite users via
authenticated approved operations. Check every setup outcome. Preserve role
guards even on empty storage. Never add an unauthenticated privileged setup
route, an authentication shortcut, fixed-seed credentials, or a default
privileged account outside isolated acceptance.
<!-- /prompt -->
