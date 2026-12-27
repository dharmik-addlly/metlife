<!-- Purpose: Supplies common implementation and verification rules for source edits. -->

# Project development standards

Follow the approved behavior, runtime tools and repository conventions.
Preserve public contracts. Keep modules cohesive, entry points thin and
boundaries typed. Reuse maintained libraries. Declare dependencies and use
the selected package manager. Keep reproducible lockfiles where supported
and omit them where prohibited. Install only inside the
disposable workspace under its network policy.

Connect UI and API actions to real behavior, roles, durable state, recovery and
integrations as required. Run scheduled work independently of reads and make
it safe to replay. Resume only from durable state. Advance once an effect is
verified. Keep unresolved human decisions pending across retries and restarts.
Use only approved fallbacks for missing prerequisites.
For hosted models configure and document the deployed ID. Exercise missing
configuration and provider outages against the required unavailable or pending state.

Keep the root README current. Give copyable commands from a fresh checkout
through setup, secrets configuration, startup, a real response and disposable
tests. Use consistent paths and environments. Cover frontend API wiring,
initial data, storage, simulations and remaining deployment work where relevant.

Validate real receiving boundaries with the same units across languages, including
Unicode when length matters. Use parameterized queries, transactions,
specific exceptions and appropriate output escaping. Avoid handwritten auth or cryptography
where provisioned libraries cover the requirement. Keep secrets and personal data
out of errors, logs and source. For required signing keys, use validated operator
configuration and fail startup when it is absent. Developer tests supply their own
isolated values. When revocable sessions are required, validate the
corresponding active session. A protected decision requires a verified identity
and an allowed role. Validate the requested action against the current gate and
item state before recording a decision. Show only applicable actions in the UI.
Apply the same authorization to a privileged field on every write path.
For example, permission to create a record may exclude assigning it to another
user. Check the actor before resolving the recipient. Test a direct request
from a restricted role and verify that denial leaves no partial write.
Configure and close shared resources at the owning lifecycle boundary.
For Python, follow PEP 8 and project conventions. Use a consistent package root,
qualified imports, package markers where needed and explicit boundary types.
Use the configured formatter, linter and type checker. Keep tests isolated.
Serve compiled browser assets through the framework's bounded static-file handler.
Any custom file response must resolve its path inside the designated public
directory before opening it. Keep application code, configuration and data
outside that directory.

For browser work, use semantic controls, accessible labels, visible focus,
reduced motion and accurate pending, success and error feedback. Keep drafts on
failure and align submit validation with aria-invalid. Test long content and
narrow and wide layouts. Apply the approved design to signed-in and signed-out
screens according to their purpose. For approved routes, exercise direct entry
and refresh with the same session, role and access-denied behavior.
Bind each row to that record's actual data. Derive elapsed time from its own
timestamp. Show each required report measure and breakdown in the approved
view, preserving the difference between zero and unavailable.

For React, compose focused components with typed props. Keep state near its
owner, derive values during render and use stable identity keys. Call Hooks
unconditionally at component or custom Hook top level. Keep rendering pure.
Handle user actions in events. Use Effects to synchronize external systems,
with complete dependencies, cleanup and protection against stale responses.
Clear previous feedback on submit. Render the saved record from the response
or await its refresh before announcing success. Preserve refresh failures.
Keep loading, failure and confirmed zero distinct. Test delayed responses and
verify that required list containers stay visible when empty.
Use supported React event types and void handlers that handle async errors.
In TypeScript, narrow unknown JSON at the API boundary. Share transport,
controls and hooks where behavior repeats. Choose modules by responsibility.
Avoid redundant type assertions. In fetch mocks, match method and URL and
return a fresh Response per request. For session changes, clear private state
on sign-out and isolate it by account. Test account switches and failed logout.
Handle logout failures according to the contract before reporting success.
Use keyed components or event handlers for resets to avoid synchronous state
updates in Effects. Test user interactions with available matchers.

For FastAPI, keep handlers thin. Register each approved method and path on the
mounted router and verify the combined prefix. Inject request-scoped sessions
and authorization dependencies, and own shared resources in lifespan. Validate
inputs with typed Pydantic models where appropriate. Define public response
models that exclude private fields. For mixed direct Starlette responses use
`response_model=None` or the common `Response` type. Use async handlers with
awaitable I/O and keep blocking work off the event loop. Own transactions in
the operation that changes state, roll back failures and translate domain
errors to the agreed HTTP status and safe body. Register mapped models for
migrations. Test startup, valid requests, rejected inputs, permissions and
failure paths as applicable. Avoid layers that only forward calls.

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
For a contracted AIAE_ACCEPTANCE_HISTORY in isolated React/FastAPI only,
map each allowed name to fixed approved prior records on fresh startup. Reject
unknown names. Keep this loading separate from domain logic. Never interpolate
names into paths or SQL, alter permissions, seed outcomes or expose a route.
Prove that normal startup ignores the selector and restart preserves changes.

Keep independent acceptance tests and runtime metadata frozen. Run the
declared checks and real developer tests. Preserve exact acceptance names
and runner-produced JUnit reports where required. Report outcomes and gaps
accurately. Create isolated test records and identities. Derive relative dates
from the test clock unless a scenario requires a historical date.
