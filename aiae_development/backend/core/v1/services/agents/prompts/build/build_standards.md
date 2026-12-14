<!-- Purpose: Supplies common implementation and verification rules for source edits. -->

# Project development standards

The approved evidence defines behavior and the runtime profile defines the stack,
provisioned tools and commands. Existing repositories keep their conventions and
public contracts. For new code, use cohesive modules, thin entry points and typed
boundaries. Follow the profile's layout and keep UI, application logic, configuration
and persistence in their appropriate layers. Use the selected package manager,
declare dependencies and retain reproducible lockfiles when the selected runtime requires or supports them. Do not add a lockfile where the profile forbids one. Install only in the
disposable workspace under the profile's network policy.

Implement evidenced operations through their real callers. Preserve required
automation, roles, durable state, recovery and configurable integrations. Missing
external prerequisites require an honest unavailable state or capability gap. Use
only evidenced fallbacks. When the project requires scheduled work, run it
independently of read requests and make its effects safe to replay. Connect
approved user controls to the state and behavior they govern.
For hosted model integrations, read the deployed model ID from configuration.
Document the setting and exercise its absence and a provider outage. Return the
approved unavailable or pending outcome when generation cannot run.
Reuse existing patterns and maintained libraries. Keep
shared code small and avoid scaffolding unrelated to delivery.

Maintain the root README alongside the code that changes its instructions. Start
with the operator workflow. Give copyable commands from a fresh checkout for
installing dependencies, configuring local secrets, starting each entry point,
checking a real response and running tests against disposable data. Explain the
frontend API connection, initial data and storage when applicable. Identify which
integrations were simulated and which deployment tasks belong to the receiving
team. Use actual paths and scripts from this repository.

Validate real receiving boundaries with the same units across languages, including
Unicode when length matters. Use safe queries, transactions, narrow exception
handling and appropriate output escaping. Avoid handwritten auth or cryptography
where provisioned libraries cover the requirement. Keep secrets and personal data
out of errors, logs and source. For required signing keys, use validated operator
configuration and fail startup when it is absent. Developer tests supply their own
isolated values. When revocable sessions are required, validate the
corresponding active session. A protected decision requires a verified identity
and an allowed role. Validate the requested action against the current gate and
item state before recording a decision. Show only applicable actions in the UI.
Configure and close shared resources at the owning lifecycle boundary.
For FastAPI, use a single backend package import root throughout application and
developer tests. Add package markers for imported project directories and use
qualified imports from that root. Annotate helper return types at strict type-check boundaries.
For a route returning multiple concrete Starlette response classes directly,
declare `response_model=None` or annotate the common `Response` base class. Verify
the application factory can start before treating a candidate as complete.
Serve compiled browser assets through the framework's bounded static-file handler.
Any custom file response must resolve its path inside the designated public
directory before opening it. Keep application code, configuration and data
outside that directory.

For browser work, follow the approved layout and visual system. Use addressable
navigation where supported, accessible forms, visible focus and feedback that reflects
actual pending, error and success states. Preserve valid draft inputs on invalid
submission. Check narrow and wide views, long content and isolated scrolling for
wide tables. Keep motion brief and honor reduced motion.
Use the approved shared shell on every applicable route, including signed-out
screens. Compare the signed-out and signed-in views separately to the prototype.
In TypeScript, decode JSON as unknown and narrow it before use. Use the selected
React runtime's event types and void event callbacks with explicit error handling
for asynchronous work. Keep loading state out of synchronous effects. Use only
test matchers provisioned by the installed runner and its configured setup.
In a browser app with approved routes, initialize navigation from the current URL
and exercise direct entry and refresh through the same session and role checks.
Apply the required access-denied feedback at the requested route.

For a new React application, keep the root responsible for shell, session and
navigation. Give each independently changing screen or workflow a feature module.
Keep form state with its owner, move HTTP and response decoding to a shared client
and feature endpoints, and reuse controls when screens share behavior. Use focused
components with typed props. Extract hooks for shared stateful behavior when real
callers need them. Follow the established structure in an existing repository.

For FastAPI, compose feature routers centrally and use injected, request-scoped
sessions and role guards. Bind shared resources to the application lifecycle.
Put workflow rules, transactions and expected domain failures in capability
services. Translate domain errors at the HTTP boundary using the existing public
error contract. Reuse helpers with real callers, including identity lookup and
shared validation. Avoid pass-through layers that add no responsibility.

For durable relational profiles, deliver versioned
schema migrations and enforce evidenced references and business uniqueness in the
database. Exercise migration on an existing database and replay a duplicate write
through the normal API. When adding a unique column, verify the constraint on
both upgraded and fresh stores. Serialize schema checks and changes in the same
transaction when the database supports transactional DDL. Report any verification gap.
When the approved entity model separates an immutable record ID from a mutable or
login identifier, implement the approved ID as the primary key and store it in
relationships. Normalize and enforce uniqueness for the public login identifier
at its actual receiving boundary. Translate public email fields at the API edge
when required by the frozen contract. Where deletion must preserve audit evidence,
retain the approved stable identifiers and event metadata independently.
When local verification uses SQLite and the deployment design specifies PostgreSQL,
identify the database used for each reported check. Supply the configured connection
path and migration entry point for the target, and record PostgreSQL parity as
unverified until the same behavior has been exercised against that engine.
For a deployment task that owns an approved Kubernetes target, include versioned
manifests using the actual image entry point, service port, migration command,
readiness path, and secret references. Supply a staging smoke command for the
deployed application and state which infrastructure the receiving team provides.

For an approved isolated HTTP fixture, enable it only in the disposable acceptance
runtime with the explicit `AIAE_ISOLATED_ACCEPTANCE=1` flag and loopback requests.
Limit effects to its disposable datastore. Verify fixture routes are unavailable
during ordinary startup. The flag leaves authorization and secret validation intact.

Keep independent acceptance tests and runtime metadata frozen. Run the declared
checks against the real files and execute real developer tests for the changed
behavior. Preserve exact acceptance names and emit runner-produced JUnit reports
when required. Report executed results, failures, omissions and limitations
accurately. A successful command or AI review supports only the checks it covers.
Create developer test identities and records explicitly in disposable storage.
Derive ordinary future or overdue fixture dates from the test clock, retaining
calendar literals only when a scenario depends on the exact historical date.
