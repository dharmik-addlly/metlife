<!-- Purpose: Defines the public application interfaces and shared test setup before any code or test files are generated. -->

# Freeze one shared public verification contract

Return only VerificationContract. This phase defines interfaces; it creates no files,
application implementation, test bodies, dependency manifests or developer tests.
Use the supplied approved requirements, data design and runtime to settle ordinary
engineering interface choices. Preserve any explicit public names. Never invent a
business rule or resolve a missing business authority. Apply recorded answers to
the exact questions they resolve. When a saved answer distinguishes a public login
identifier from a stable relational ID, keep the approved public interface
compatible and include the resolved ID and references in the storage contract.
Earlier example storage from before the decision may still describe fixture inputs.

Before listing interfaces, trace any privileged setup from an empty store to
a valid administrative session using the runtime's provisioned credentials.
An authorization-required account creation operation cannot create the first
administrator. Preserve the supported startup injection exactly. Trace each
required timer from its original configured value to an observed boundary
crossing. Specify the public operation to write any required user preference,
the precision and units of the clock or test deadline, and the expected
event identity. Editing a deadline into a window cannot substitute for the
passage of time at a case's preconfigured threshold.
For each case that advances time or the clock, include its exact ID in
timing_controls, with its setup and before-and-after observations. Declare every
public operation needed by those controls in interfaces.

Complete every structured section so independent test batches make identical
assumptions. interfaces specifies exact operations, request/response field names and
envelopes, success/error statuses, and public UI/CLI/library locators as applicable.
configuration fixes external setting names, types, defaults and required values,
including all settings needed for boundary tests and their startup injection.
For a required configurable control whose business value is still open, record the
setting as required with no application default. Give the test harness an explicit
fixture value and units so it can verify the approved behavior at its boundaries.
Never use an open policy value as a deployed default or substitute a check of the
configuration for a check of the actual application behavior.
storage defines the observable
owned-store paths, object/column names and permitted inspection/write/query method
when baseline cases require it; use reflection rather than unknown private models.
Explain non-applicability for stateless or non-UI projects. test_lifecycle specifies
public startup/lifespan, readiness, per-test isolation and cleanup. For each
original acceptance case check that its prerequisite state and fault conditions
are reachable through this contract. Define exact test-only fault injection, provider
failure/timeout controls, restart and concurrency controls when those cases need
them. Such seams require explicit test configuration, disabled defaults and defined
authorization. Do not make separate batches patch guessed private functions. A factory returning
an ASGI object is distinct from executing its lifespan. Never make a test assume
which private startup phase initializes storage.

Make required workflows executable before freezing the interface. Include the public
operations needed to create prerequisite state, inspect outcomes and exercise roles,
timers, worker execution and recovery. Where an approved UI journey applies, use
its entry condition, transitions and success signal to define public navigation
and observable assertions for the original acceptance cases. Verify recovery through
the live application when it is in scope. For time-dependent requirements define a
public, test-owned business-clock fixture or another supported deterministic boundary;
do not advance cryptographic/session time accidentally. Fixtures must obtain real
sessions through public operations. Define one usable disposable identity per required
role and its exact fixture credential or injection procedure. When operators provision
accounts, reuse the runner's supported startup setup and preserve ordinary deployment
provisioning. Usernames alone are insufficient. Tests must use the documented fixture
once per sign-in and must never guess credentials. Public registration may not grant
privileged roles.
Define a deterministic initial business time and an absolute set operation or
sufficient precision to reach every required minute/second boundary. Relative whole
days/hours from real wall time cannot prove exact boundaries. Do not introduce
sliding session renewal or other policy absent from approved scope. When expiry is
in scope, define a short positive test TTL with exact configurable units/precision
or an isolated authentication-time fixture, so a real valid session can first
succeed and then expire within the runner budget. A token already expired at login
is not that positive control. Business-clock advancement must leave authentication
time untouched.
For single-use links and sessions, use the application-issued credential and
the selected runtime's provisioned short lifetime. Identify the distinct reset,
email verification and session settings. Record the operator-provisioned values
as QA overrides and preserve the approved deployment policies. The test must
fail if it cannot exercise expiry within the test budget. Only introduce a test
clock if the runtime can expose it as an isolated fixture.
Alternatively, use an explicitly documented
valid signing/session fixture. A literal opaque token or invented password hash is
not authenticated state. Complete prerequisite reviews/permissions before testing a
downstream action. Define observable ordering explicitly; random IDs do not establish
creation order. Pending reviews and held/executed actions are distinct state objects.
For role-denial cases, specify how the runner provisions a real lower-privilege
account, signs in and confirms a permitted operation before testing the restricted one.

For each HTTP setup operation, identify the successful status and the response or
readback that proves the prerequisite state before the business assertion runs.

For each HTTP operation specify the exact success status and complete JSON shape,
and the exact status/shape for each required failure. For each configurable setting
state its key, type and default or required rule. For each owned store give the exact
file/object name and columns needed by inspection. A summary such as "REST endpoints
with form inputs" or "token lifetime defaults to one day" without response fields or
the configurable setting key is incomplete. These are ordinary engineering choices
you must settle now, using the approved runtime and requirements.

Do not leave response keys, storage names or configuration names for separate batches
to guess. Keep the contract minimal and fully usable by both coder and independent
verifier. Test secrets are explicit fixtures, never application defaults. An operator-provided
environment value in the runtime profile configures the test process; it does not
authorize a fallback value in application source. Preserve required fail-closed
behavior when a secret is unset, including test runs. Do not invent a production
mode flag or a test-mode exception to weaken that requirement. Future task
cases must be collectible without importing future private feature modules.

Only explicitly provisioned controller capabilities may cover matching platform cases, including operational Git or handover evidence when the runtime lists it. For an isolated case requiring private proof, declare the exact original case ID, developer report, named developer test and required assertion in test_lifecycle. This includes source structure and private log evidence. Do not require candidate-private files from the isolated verifier.
For a provider integration, identify which process has the configured transport for
each positive or failure scenario. A controlled-transport developer test can
exercise the actual public application path and report the resulting state. An
isolated server without that transport exercises the unavailable-provider path.
An explicitly required live-provider result needs its own configured environment.
Retain exact original TC/REQ IDs. Do not defer native UI, API, database, cryptography,
configuration or developer-test behavior to a Git capability. An operational
capability proves only its declared fact, not every step of an unrelated workflow.
In particular git.source_policy only checks excluded secrets/runtime assets. A
maintainer's documented setup/start/test/stop journey is a native executable case,
even when its requirement category mentions repository handoff.
git.tests_required covers refusing a PR merge on a failing source-bound check. That
operational merge refusal belongs to the controller; a native test cannot call GitHub.
Executing the application's linter/test commands remains native and separate.
