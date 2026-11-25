# Freeze one shared public verification contract

Return only VerificationContract. This phase defines interfaces; it creates no files,
application implementation, test bodies, dependency manifests or developer tests.
Use the supplied approved requirements, data design and runtime to settle ordinary
engineering interface choices. Preserve any explicit public names. Never invent a
business rule or resolve a missing business authority.

Complete all four structured sections so independent test batches make identical
assumptions. interfaces specifies exact operations, request/response field names and
envelopes, success/error statuses, and public UI/CLI/library locators as applicable.
configuration fixes external setting names, types, defaults and required values,
including every setting needed for a boundary test. storage defines the observable
owned-store paths, object/column names and permitted inspection/write/query method
when baseline cases require it; use reflection rather than unknown private models.
Explain non-applicability for stateless or non-UI projects. test_lifecycle specifies
public startup/lifespan, readiness, per-test isolation and cleanup. A factory returning
an ASGI object is distinct from executing its lifespan. Never make a test assume
which private startup phase initializes storage.

For each HTTP operation specify the exact success status and complete JSON shape,
and the exact status/shape for each required failure. For each configurable setting
state its key, type and default or required rule. For each owned store give the exact
file/object name and columns needed by inspection. A summary such as "REST endpoints
with form inputs" or "token lifetime defaults to one day" without response fields or
the configurable setting key is incomplete. These are ordinary engineering choices
you must settle now, using the approved runtime and requirements.

Do not leave response keys, storage names or configuration names for separate batches
to guess. Keep the contract minimal and fully usable by both coder and independent
verifier. Test secrets are explicit fixtures, never application defaults. Future task
cases must be collectible without importing future private feature modules.

Only explicitly provisioned Git controller capabilities may cover platform cases.
Retain exact original TC/REQ IDs. Do not defer native UI, API, database, cryptography,
configuration or developer-test behavior to a Git capability. An operational
capability proves only its declared fact, not every step of an unrelated workflow.
In particular git.source_policy only checks excluded secrets/runtime assets. A
maintainer's documented setup/start/test/stop journey is a native executable case,
even when its requirement category mentions repository handoff.
git.tests_required covers refusing a PR merge on a failing source-bound check. That
operational merge refusal belongs to the controller; a native test cannot call GitHub.
Executing the application's linter/test commands remains native and separate.
