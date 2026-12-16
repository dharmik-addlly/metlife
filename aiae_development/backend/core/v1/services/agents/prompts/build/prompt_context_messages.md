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
assertion, freeze the mapped developer test's name, report and expected behavior
in the shared contract. The verifier reads results.json under
AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR and requires an exact executed entry with
the agreed report, name and passed=true. Configured developer reports: {developer_reports}.
In isolated pytest cases, request the runner fixture assert_developer_result. Pass the agreed report filename and the exact JUnit testcase name, such as `test_saved_receipt`. Leave the module path, classname and `::` selector out of the name. The fixture fails on a missing file, missing or ambiguous entry, or unsuccessful result. Review the actual developer assertions when application source is available.
An entry alone establishes execution. Exercise the observable public behavior
under the available configuration.
<!-- /prompt -->

<!-- Purpose: Supplies the browser capabilities of the provisioned isolated runner. -->
<!-- prompt: isolated_browser_acceptance -->
The selected offline QA image already provisions `playwright.sync_api` and
headless Chromium. Use them against `AIAE_ACCEPTANCE_URL` when a case requires
browser behavior. Keep a real browser reload and a post-reload UI assertion
when the approved case requires them. HTTP requests can set up test data.
Use this runtime contract to assess dependency availability, including when an
earlier finding claimed that Playwright was unavailable.
<!-- /prompt -->

<!-- Purpose: Distinguishes candidate integration evidence in the isolated runner from live service verification. -->
<!-- prompt: external_service_evidence -->
Native checks run without outbound network access or the host's live service credentials.
A dependency installation network applies only during setup. For an external service,
declare the real adapter entrypoint, runtime settings and expected evidence. Exercise
the real adapter with a controlled transport at its external boundary, assert the
outbound configuration and request, then trace a distinctive fixture response through
the application. Use that same boundary for error and invalid-response fixtures.
A test running in a separate process cannot patch the running application's client.
Use only documented runner controls. Never add a public fault-injection switch or
require ordinary success from a service the runner cannot reach.

For credential isolation, exercise runtime credential resolution with a disposable
fixture and inspect the surfaces named by the requirement. An unrelated success
response or absence of a few key names cannot establish credential handling.
If the baseline requires an actual remote transaction, live integration remains unverified
until authorized execution supplies a service receipt. Retain that requirement and
report the missing evidence. An offline fixture cannot earn that verdict.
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
