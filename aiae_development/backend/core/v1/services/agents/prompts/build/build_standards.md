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
qualified imports, package markers where needed and explicit parameter and return
type annotations on every function, helper, and route handler so strict `mypy`
(`no-untyped-def` / `no-untyped-call`) passes on the first check. Include a unique
`jti` (`uuid4().hex`) in issued JWTs so concurrent or same-second logins never
collide on unique session-token columns.
Use the configured formatter, linter and type checker. Keep tests isolated.
Serve compiled browser assets through the framework's bounded static-file handler.
Any custom file response must resolve its path inside the designated public
directory before opening it. Keep application code, configuration and data
outside that directory.

For browser work, use semantic controls, accessible labels, visible focus,
reduced motion and accurate pending, success and error feedback. Keep drafts on
failure, align submit validation with aria-invalid, link each field error via
`id` + `aria-describedby`, and mount `role="alert"` / `role="status"` live
regions only when a message exists. Avoid duplicate `data-*` attributes on
parent and child elements and avoid inline `style` attributes. Confirm
destructive actions (such as delete) before executing them. Test long content
and narrow and wide layouts. Apply the approved design to signed-in and
signed-out screens according to their purpose. Never bake hardcoded demo/pilot
credentials or one-click fill-account buttons into production sign-in UI unless
gated behind an explicit isolated demo flag. For approved routes, exercise direct
entry and refresh with the same session, role and access-denied behavior. Do not
redirect signed-in users to sign-in on transient 5xx or network failures.
Bind each row to that record's actual data. Derive elapsed time from its own
timestamp. Preserve sub-minute precision (`YYYY-MM-DDTHH:mm:ss`) when populating
`datetime-local step="1"` inputs and send only changed fields on edit. Show each
required report measure and breakdown in the approved view, preserving the
difference between zero and unavailable.

For React, mirror AIAE's modular, reusable structure scaled proportionally to
the app (no empty placeholder folders and no unnecessary state-management
libraries when local state/hooks suffice):
- `src/app/` or `src/api/client.ts`: one shared typed HTTP client that parses
  responses, maps API errors, and narrows `unknown` JSON at runtime (never
  duplicate `fetch`/error parsing per endpoint and never use bare `as T` casts
  on network JSON).
- `src/components/ui/`: reusable UI primitives (`Button`, `TextField`,
  `AlertBanner`, `Toast`/`Feedback`, `EmptyState`, `StatusBadge`, `FilterBar`,
  `Dialog`/`ConfirmDialog`, `Loader`, `ErrorBoundary`).
- `src/components/layout/`: shared shell primitives (`AppLayout`, `Header`,
  `PageHeader`, `AuthLayout`).
- `src/features/<domain>/`: cohesive feature modules (each domain owns its API
  functions, types, hooks, focused components, and co-located styles—for
  example `features/auth/` with `authApi`, `AuthForm`, `RequireAuth` and
  `features/tasks/` with `tasksApi`, `TaskForm`, `TaskList`, `TaskRow`,
  `useTasks`).
- `src/hooks/` and `src/config/`: shared cross-feature hooks and app constants,
  plus design tokens in `src/assets/css/theme.css`.
Keep `App.tsx` limited to thin routing, auth-session guard, lazy screen
composition, feedback provider, and top-level error boundary—no inline screen
bodies, copy-pasted auth/CRUD forms, or monolithic global stylesheets.
Keep state near its owner, derive values during render and use stable identity
keys. Call Hooks unconditionally at component or custom Hook top level. Keep
rendering pure. Handle user actions in events. Use Effects to synchronize
external systems, with complete dependencies, cleanup, `AbortController`,
monotonic request/filter sequence guards against stale responses, and pausing
when `document.hidden`. Clear previous feedback on submit. Render the saved
record from the response or await its refresh before announcing success.
Preserve refresh and polling failures visibly instead of silently swallowing
non-401 errors. Keep loading, failure and confirmed zero distinct (never flash
an empty state while loading or render a hardcoded empty panel when counts are
nonzero). Test delayed responses and verify that required list containers stay
visible when empty. Use supported React event types and void handlers that
handle async errors. In TypeScript, narrow unknown JSON at the API boundary.
Share transport, controls and hooks where behavior repeats. Choose modules by
responsibility. Avoid redundant type assertions. In fetch mocks, match method
and URL and return a fresh Response per request. For session changes, clear
private state on sign-out and isolate it by account. Test account switches and
failed logout. Handle logout failures according to the contract before reporting
success. Use keyed components, event handlers, or an inner async function with cleanup
to avoid synchronous state updates inside Effects (`react-hooks/set-state-in-effect`).
Pair every `<label htmlFor="...">` with a matching `id="..."` on its form control
(`<input>`, `<select>`, `<textarea>`) so Testing Library `getByLabelText` and
assistive technology resolve it. Import `@testing-library/jest-dom/vitest` in
React test setup/files before using DOM matchers like `toBeInTheDocument`. Test
user interactions with available matchers.

For FastAPI, mirror AIAE's layered backend structure without useless
pass-through wrappers:
- `config/v1/`: typed `pydantic-settings` modules grouped by concern (not
  scattered raw `os.environ.get`). Read environment-specific settings (ports,
  hosts, CORS origins, API base URL, cookie `Secure` flag, database URL, and
  optional feature flags) from typed environment variables with documented safe
  non-secret fallbacks; never hardcode them. For multi-component apps, provide
  separate `frontend/.env.example` and `backend/.env.example` files listing
  each component's read variables with safe defaults or placeholders.
- `utils/v1/errors.py`: a typed `DomainError` base class carrying an HTTP
  status code plus concrete subclasses (`BadRequestError`,
  `AuthenticationError`, `AuthorizationError`, `NotFoundError`,
  `ConflictError`, field validation errors), mapped once via
  `@app.exception_handler(DomainError)` in `fastapi_application.py` (never
  repeat `try/except ... return JSONResponse` or `Model | JSONResponse` unions
  per route).
- `model/api/v1/` and `model/database/v1/`: separate constrained Pydantic DTOs
  from SQLAlchemy `DeclarativeBase`/`Mapped` models and session/engine helpers.
- `core/v1/api/`: thin `APIRouter` handlers composed centrally in
  `fastapi_application.py`, injecting request-scoped sessions and auth
  dependencies (zero SQL, zero business rules, delete obsolete stub routers
  immediately).
- `core/v1/services/<domain>/`: cohesive capability services owning business
  logic and transaction boundaries.
Register each approved method and path on the mounted router and verify the
combined prefix. Enforce minimum/maximum length bounds and domain validators on
Pydantic request DTOs (never unbounded strings). Define public response models
that exclude private fields (do not echo bearer tokens in JSON alongside
`HttpOnly` cookies unless an approved API contract requires it). For mixed direct Starlette responses use `response_model=None`
or the common `Response` type. Add security response headers
(`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: strict-origin-when-cross-origin`) and `Origin`/`Sec-Fetch-Site`
checks on cookie-authenticated mutations. Require minimum password length and
an upper bound against hashing DoS, use timing-safe sign-in (verify a dummy hash
when the account is missing), set cookie max age and config-driven `secure`,
and reject weak/short `JWT_SECRET` values (`< 32` chars) outside isolated tests.
Use async handlers with awaitable I/O and keep blocking work off the event loop.
Avoid `# type: ignore` by typing `app.state` and helper boundaries cleanly. Own
transactions in the operation that changes state, roll back failures and
translate domain errors to the agreed HTTP status and safe body. Register mapped
models for migrations. Add structured logging with request IDs and a safe
unhandled-exception handler. Test startup, valid requests, rejected inputs,
permissions and failure paths as applicable. Avoid layers that only forward
calls.

For durable relational profiles, deliver versioned schema migrations and enforce
evidenced references and business uniqueness in the database. Use native
`DateTime(timezone=True)` (not raw strings) for timestamps, add indexes on
foreign keys and hot filter/sort columns, include created and updated timestamp audit columns where appropriate, and filter/paginate in SQL (`WHERE`, `LIMIT`,
`OFFSET`) instead of filtering unbounded rows in Python. On SQLite, enable
`PRAGMA journal_mode=WAL` and `PRAGMA busy_timeout` alongside foreign keys.
Include `.gitignore`, separate `frontend/.env.example` and `backend/.env.example` (matching each component's read variables with safe defaults/placeholders), and tool config (`pyproject.toml`) when compatible with managed files. Exercise migration on an existing database and
replay a duplicate write through the normal API. When adding a unique column, verify the constraint on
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
