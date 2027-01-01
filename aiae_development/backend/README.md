# AIAE Backend

FastAPI backend scaffold using PostgreSQL, SQLAlchemy's async engine, and the
`asyncpg` driver. Dependencies are managed with `uv`; `uv.lock` records the
resolved versions.

## Run Locally

Prerequisites:

- Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
- Use Python 3.14.7; `uv sync` installs it when needed.
- Run PostgreSQL on `127.0.0.1:5432`.
- Create the `AIAE` database and a PostgreSQL user with access to it.

From the repository root:

```bash
cd aiae_development/backend
cp .env.sample .env
# Set POSTGRES_PASSWORD in .env to your local PostgreSQL password.
uv sync --locked
uv run python -m alembic upgrade head
uv run uvicorn fastapi_application:application --env-file .env --reload --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
```

Run Uvicorn from the backend directory because the current imports are relative
to that directory. Stop the server with `Ctrl+C`.

Keep `--timeout-graceful-shutdown 5` when using your own launch command. Open
notification and build event streams can otherwise keep the old server waiting
indefinitely during a reload. The reloader stops accepting requests while it
waits, so status requests queue and eventually time out. The five-second bound
lets the old streams close so a replacement server can start; browser event
streams reconnect and replay saved build progress. Durable builds continue in
the separate agent worker. Apply this setting once by restarting the API with
the command above; the worker does not need to be restarted.

### Run the agent worker

Uvicorn starts the API only. To process queued AI jobs, start the worker in a
separate terminal from the repository root:

```bash
cd aiae_development/backend
uv run python -m scripts.run_agent_worker
```

For local development, keep the worker running while you want jobs processed.
Stop it with `Ctrl+C` when you are done. The app can still open without the worker,
but submitted jobs stay **Queued** in PostgreSQL until a worker picks them up.
If you restart the API, make sure the worker is still running or start it again.
The API health check does not test whether a worker is running.
One worker process picks up chat and lifecycle jobs independently. A long generation
job does not hold up an advisory chat on a separate conversation. Jobs still run one
at a time within each lane, and commands for the same conversation cannot overlap.

Recoverable generation failures can retry from saved work up to three times.
Completing a new Build task restores that allowance for the next task. An
identical checked candidate and diagnosis pauses after its first unsuccessful
retry. A busy Build conversation uses short delays before retrying its lock.
The worker releases a cancelled request and keeps its saved artifacts and
review history.

The worker can spend one of those retries on an actionable review finding
in Context, Requirements, Test Cases, Data Sources, Mapping or the ER model.
It checks the failed task, candidate identity, current permissions and
checkpoint before resuming. Stale checkpoints and explicit stops end recovery.

Data Flow attempts up to three independent review passes per generation.
When a fix changes shared steps, affected paths are checked again. If a global
check failed, the worker can check permissions and record updates in parallel
with workflow selection. A repeated finding can end corrections earlier.
If review still fails, the app shows the most recent structurally valid diagram
with outstanding findings. **Fix and recheck** sends these findings to the
editor. **Recheck draft** resumes an interrupted review without redrafting.
Both manual and automatic approval require a passing independent review.
Malformed diagrams, changed inputs and cancelled work cannot be published
through this path.

Routine chat and intent routing use Medium reasoning. Clarification, Context,
data sources, mapping, ER diagrams, test cases, prototypes, synthetic data,
implementation plans, and AI test reviews use Medium by default.
Data Flow and Architecture use High for drafting and review. If the provider
times out before sending the first response to a Data Flow outline, section or review,
the automatic retry uses Medium for that request. Retry and Recheck draft
also use Medium for identical requests whose last attempt timed out before
the first response. A large flow
edit or a retry after a truncated graph can use Medium to leave room for
the response. Test execution and handover run without a model.

Requirements and code generation start at Medium. Requirements use High
when the approved Context exceeds the bounded drafting scope or has unresolved
decisions outside the settled review path. Code generation uses High for
multiple tasks, multiple requirements or prerequisites, shared writes, and
screens with data dependencies. The active scope determines the level for each
build. Verification uses its own Medium budget.

Set `GEMINI_ROUTING_THINKING_LEVEL` for chat and intent routing,
`GEMINI_THINKING_LEVEL` for routine generation, `GEMINI_DESIGN_THINKING_LEVEL`
for design work, `GEMINI_COMPLEX_THINKING_LEVEL` for complex requirements and
implementation, and `GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL` for flow and
architecture. Other independent reviews use `GEMINI_REVIEW_THINKING_LEVEL`.

The worker learns first-response and idle allowances from recent calls in the
same project version. It compares the route, model, reasoning effort, workflow
step, prompt version and input size. A timeout establishes a lower bound for
the affected timer. A subsequent comparable call can use more of its remaining
budget until fresh measurements replace the estimate. A model or effort with
no matching history starts with the configured allowances. The request,
stage and project limits still apply across retries.

For a Build task that passes its tests but needs code review changes, the
worker can patch the checked source directly. The findings must match the
saved source and verification suite. Projects with more than 200,000 source
characters, excluding host-managed locks and the prototype, use paged tools
for the initial repair. Changes still go through checks and independent review.

`AIAE_BUILD_AGENT_REPAIR_TURNS` defaults to 12 tool turns per repair attempt
on an already checked task. When the worker reaches this limit, it checks
valid saved edits or tries a focused patch. The initial implementation has
its own stall detection. This setting is neither a time limit nor a cap on
all model calls for a task.

### Check the API

- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI schema: http://127.0.0.1:8000/openapi.json
- Health endpoint: http://127.0.0.1:8000/health-check

Check the running server:

```bash
curl http://127.0.0.1:8000/health-check
```

Expected response:

```json
{"status":"ok","service":"MetLife Agentic AI Backend V1"}
```

`/health-check` is a process liveness probe. Every HTTP response includes an
`X-Request-ID` UUID that is also available to handlers through
`request.state.request_id` and included in request lifecycle logs.

## Production images

Run these commands from `aiae_development/backend` to build the images.

```sh
docker build --target api -t aiae-api .
docker build --target worker -t aiae-worker .
docker build --target operations -t aiae-operations .
```

Supply deployment settings and credentials at run time, including
`AUTH_MODE=password`. Set `BACKEND_CORS_ORIGINS` to the deployed frontend origins
for the API. The API starts on port
8000. The worker runs `scripts.run_agent_worker`. Both use UID/GID 10001. Provide
shared writable artifact storage for the API and worker. Keep the worker deployed
as a separate background service so it stays available while the API restarts.
Docker-backed Build also needs a Docker endpoint and Build storage accessible at
the same absolute paths to AIAE and the Docker daemon. To use the bundled
React/FastAPI profile, set
`AIAE_BUILD_PROFILES_FILE=/app/core/v1/services/build/runtime_profiles/react-fastapi.json`
and enable Build.

For multiple operator-provisioned stacks, replace the single file setting with
`AIAE_BUILD_PROFILE_FILES=["core/v1/services/build/runtime_profiles/profiles.json","core/v1/services/build/runtime_profiles/react-fastapi.json"]`.
Use the same files for the API and workers. Each file contains a JSON array
of profiles with unique IDs. Planning sees the available alternatives. Build
selects a compatible profile and verifies the project in its container.
Adding a language requires a provisioned image, tool policy and native checks.


Run migrations with the operations image before starting the API and worker.
Give the API and worker a database role that enforces row-level security. The
database must contain one active workspace matching `AIAE_WORKSPACE_KEY`.
The operations image defaults to `alembic upgrade head`. Override it with
`python -m scripts.setup_checkpointer` to prepare the checkpoint schema and
`python -m scripts.seed_source_categories` to provision source categories.
`python -m scripts.set_password` is available for an authorized administrator
to provision an existing account.

## Configuration

Configuration is loaded from `.env`; use `.env.sample` as the template. The
defaults target database `AIAE`, PostgreSQL user `postgres`, host `127.0.0.1`,
and port `5432`. `POSTGRES_PASSWORD` is required. The `.env` file is ignored by
Git so local credentials are not committed.

At application startup, the lifespan handler creates the async connection pool
and runs `SELECT current_database()` to verify both connectivity and the database
name. It also initializes the LangGraph PostgreSQL checkpointer. Startup fails
if either check fails. During graceful Uvicorn shutdown, the handler closes the
checkpointer and disposes the database pool.

The pool defaults to 5 persistent connections with up to 10 overflow
connections. These values and the pool, connection, command, and recycling
timeouts are configurable through the `POSTGRES_*` settings in `.env.sample`.
`POSTGRES_APPLICATION_NAME` identifies backend connections in
`pg_stat_activity`. Lifecycle operations are concurrency-safe, failed startup
cleans up partial resources, and failed request sessions are rolled back and
closed automatically.

`BACKEND_CORS_ORIGINS` accepts a comma-separated list of frontend origins.

Run the backend tests with:

```bash
uv run python -m unittest discover -s tests -v
```

## Prepare the Foundation

Apply the schema and provision source categories before starting the API.

```bash
uv run alembic -c alembic.ini upgrade head
uv run python -m scripts.seed_source_categories
```

For a fresh local database, use the existing foundation service to create the
configured workspace and development administrator.

```bash
uv run python - <<'PY'
import asyncio

from config.v1.foundation_config import foundation_config
from core.v1.services.foundation import FoundationSeedService
from utils.v1.connections import database


async def seed():
    await database.connect()
    try:
        async with database.session() as session:
            await FoundationSeedService.seed(session, foundation_config)
    finally:
        await database.disconnect()


asyncio.run(seed())
PY
```

The schema has 37 application tables plus the four LangGraph-managed
checkpoint tables. It retains execution and model telemetry, code checks and
their bounded output, artifact lineage, retention policies, and deletion
approval evidence.

Revision `20261130_01` is the baseline for an empty database. It creates the
application tables, constraints, triggers, and workspace isolation policies.
Databases on the previous revision chain need that chain for an in-place
upgrade. Keep a verified backup before resetting any database.

Run the baseline upgrade, rollback, and workspace-isolation checks in disposable
databases with a PostgreSQL role that can create databases.

```bash
AIAE_TEST_MIGRATIONS=1 uv run python -m unittest tests.test_schema_baseline -v
```

The seed is idempotent. It creates the configured India workspace, one local
development identity, and its active `workspace_admin` assignment. It stores
identity references only; it does not create a default password. Provision one with
`uv run python -m scripts.set_password --email <existing-account-email>`.

HTTP login uses username-or-email/password and a short-lived JWT. Every request
revalidates workspace access. See [`.env.sample`](.env.sample) for signing settings.

## Current API Scope

The `/api/v1` foundation includes:

- username-or-email/password login, current JWT identity and logout at `/auth/login`,
  `/auth/me` and `/auth/logout`;
- fixed-workspace details and workspace membership administration;
- least-privilege system creation, listing, detail, and lifecycle updates;
- system membership administration; and
- governed system-version lineage and working-version activation;
- controlled source-category reference data;
- governed source upload, listing, detail, and streamed download; and
- governed Context clarification, side conversation, Context
  Package, approval, revision, and safe progress-event endpoints; and
- durable asynchronous Context and Requirements commands with persisted status,
  replayable progress, idempotent submission, and crash recovery; and
- prompt-generated implementation tasks with requirement links, prerequisites and exact-version reviews; and
- prompt-generated HTML prototypes with complete requirement accounting, detailed
  screens, isolated previews, saved revisions and exact-version role reviews; and
- a local code-change pilot with version-bound planning, Technical Owner plan
  approval, isolated Git worktrees, hash-checked edits, local checks, events,
  and diff review through `agent-stream` and code-run read endpoints.

The API has no public workspace creation, registration, OTP or refresh-token endpoint.
GitHub PAT connection is available under each system's `/github/pat` route. The
governed lifecycle currently
includes data-source selection, mapping and feasibility, data flow, entity relationship
design, solution architecture, detailed test cases, Interactive Prototype,
Synthetic Test Data, Implementation Planning, Build and final testing.
Lead journeys, timers,
dormant-lead workers, deployment, and production monitoring remain outside the
current implementation.

## Field mapping retries

For catalogs with more than 64 fields, the worker generates one target design
and maps groups of up to 64 fields in parallel. When all blocking findings
identify specific mapping rows or exclusions, the worker can retry just those
inputs. It retains the other bindings, recalculates feasibility and sends the
complete design through validation and quality review. A feasibility-only
correction reuses the existing bindings. Ambiguous findings, changes to the
target design and a failed partial correction trigger full generation on the
next available attempt.

This optimization defaults to enabled in development and disabled elsewhere.
To restore full regeneration after review, set
`AIAE_MAPPING_SCOPED_REPAIR_ENABLED=false` and restart the worker. The flag
does not change approval requirements or previously saved artifacts.

## Implementation Planning

Synthetic data approval queues `start_planning`. Planning requires the approved
prototype and dataset alongside the upstream baselines. `planning_obligations.md` first extracts a
source-first outcome ledger, reviewed against the baseline using
`planning_obligations_review.md`.
`implementation_plan_agent.md` then derives tasks,
acceptance criteria, prerequisites, test/data references and UI intent from evidence.
A requirement can have several tasks and shared tasks can implement several requirements.
Counts and task content are model-derived; structural validation rejects missing coverage,
unknown IDs and cyclic dependencies. Existing work items persist requirement/task links.
Each new task links every acceptance criterion to a verbatim requirement-source quote
(line wrapping may differ). Quotes are checked within their requirement section.
`readiness` and `blockers` describe execution readiness separately from `ui_impact`.
The exact model-derived ledger is preserved in the plan bundle's `obligations` and
every ledger quote/outcome must survive in implementing tasks. A separate
`implementation_plan_review.md` checks semantic omissions, unsupported outcomes,
actual test/data relationships and readiness before bounded repair or acceptance.
Python checks citation and graph integrity; Markdown prompts own business judgments,
task counts, grouping and readiness decisions. Safe disabled controls/guards can be
implemented while the external effect stays unavailable. Ledger extraction and review
add model calls and latency; completed reviewed steps use the existing evidence-bound
cache. Legacy bundles without an outcome ledger remain readable.

The run pauses at `waiting_for_planning_approval`. Business Owner and Technical Owner
approve the exact plan with `decide_planning`; request changes with feedback before
`revise_planning`. Approved plans advance to `build`. Read history at
`GET /api/v1/systems/{system_id}/implementation-plans` and an immutable bundle at
`.../{artifact_id}`. Open `/systems/SYSTEM_UUID/planning` in the frontend.

## Parallel draft preparation

After test case approval, the prototype worker can prepare two independent
drafts while generating the first prototype. They share the worker's provider
limit and write only to the draft cache. Each progress event reports elapsed
time for its own branch, so simultaneous durations can overlap.

- `prepare_synthetic_data` uses approved requirements, the ER model, test cases,
  recorded decisions and the original documents.
- `prepare_planning_outcomes` extracts and reviews the observable outcomes
  supported by requirements, recorded decisions and original documents.
  With a spare provider slot, it can start early for more than 16 cases or
  more than five requirements. It waits for fixture checks when they can
  affect the review budget.
  For eligible projects with fewer than 64 cases, a reviewed screen plan,
  validated generated fixtures and reviewed outcomes allow task drafting and
  prerequisite analysis during HTML generation. Planning checks the approved
  inputs again, including the screen plan, fixture hash and decisions. It
  validates placement and reviews the final plan against the approved evidence.

For fresh flows with independent review groups and spare capacity, the worker
can draft the ER model during flow review. The ER stage rechecks the exact
approved inputs and runs its normal validation and review.

For an installed, pinned build runtime, planning can prepare the shared
acceptance contract. Build can resume an interrupted review or reuse a checked
contract when the inputs match. Executable test batches require the approved
plan. Set `AIAE_PREPARE_BUILD_CONTRACT=false` to disable this preparation.

Build can draft React and FastAPI feature patches in parallel on a tested
application with a frozen API contract and at least two available model
slots. Each writer owns one directory. The worker checks the combined source
and falls back to a single patch for incompatible edits. Set
`AIAE_BUILD_PARALLEL_FEATURES=false` to use a single writer and limit repeated
prompt input.

Prototype completion or failure stops outstanding prototype preparation. A later attempt
can resume from a frozen catalog, completed case groups or a reviewed draft.
Only prototype approval queues the actual synthetic data stage. That stage
reloads all required approvals, checks the current generation inputs and review
contract, validates the rows and coverage again, and saves the dataset for
its own review. A changed input, decision or review comment changes the draft key.
An upload takes the existing validation path.

For a sequential comparison set both `AIAE_PREPARE_SYNTHETIC_DATA=false` and
`AIAE_PREPARE_PLANNING_OUTCOMES=false`. The switches also work independently.
Prototype revisions, review comments, unanswered requirement questions, explicit
test holds, a single provider slot, configured token limits and small-budget
projects use sequential generation. The worker checks recorded answers against
the question text in the approved baseline.

## HTML Prototype

`prototype_agent.md` owns the dynamic screen and HTML generation instructions. The
HTML-specific contract is in `prototype_application.md`; the shared prompt includes
actual CSS excerpts rather than implying the model can see an unsupplied reference.
Backend-only briefs may return zero screens, with an explicit review notice instead
of an invented product interface.
The backend requires the current approved Context Package, requirement baseline, mapping,
data flow, ER design, architecture and test cases. It generates an inventory first, then one
connected HTML application with shared navigation, design and in-memory drafts.
The Markdown prompt derives the layout and views for each domain; CRM components
are not defaults. Completed reviewed drafts are cached by exact
prompt/model/evidence/feedback identity; fresh authority is checked again when saving.
For a screen-specific revision, the backend checks unrelated screen markup.
When a change to shared code could reach those screens, the worker compares the
previous and revised previews in Chromium at mobile and desktop widths. This
uses Docker and the existing `aiae-python-browser:build` image under the configured
image provisioning policy. A failed comparison keeps the previous version available.

The primary visual reference is `docs/aiae/india_prototype/MetLife-India-Lead-Nurturing.html`:
a self-contained application with a shared blue/white shell, task-based navigation,
compact controls and working local interactions. The lead-nurturing React UI is a
secondary reference. Sample business rules and fixtures are not scope authority.
Project design evidence takes priority. Screen inventory, fields and behavior still
come from the project's evidence. Requirements and screens map many-to-many, with
the minimum useful task views and secondary detail behind dialogs or expandable areas.
Older saved bundles containing separate screen documents remain readable.

Submit `start_prototype` through `agent-runs` (with the separate worker running) or
`agent-stream`. The run pauses at `waiting_for_prototype_approval`. Read versions at
`GET /api/v1/systems/{system_id}/prototypes`, a bundle at `.../{artifact_id}` and the
standalone preview at `.../{artifact_id}/preview`. The frontend's Prototype view uses
these saved records; its demonstration projects need a real backend system UUID.
Open `/systems/SYSTEM_UUID/prototype` in the frontend to use a backend project directly.
`VITE_API_BASE_URL` defaults to `http://127.0.0.1:8000/api/v1`.

`decide_prototype` takes `conversation_id`, `artifact_id`, `decision` and optional
`comment`. Business Owner and Technical Owner decisions apply to the exact artifact
and inputs. `request_changes` requires feedback; `revise_prototype` creates another
immutable version using that feedback and the prior preview. Only complete approvals
advance to Synthetic Test Data. A retry after persistence reuses the saved artifact instead of
creating another version. Generated screens run in a sandbox without platform
credentials, network calls or persistent browser storage.
The preview iframe allows local form events (including nested legacy previews).
The generated document's CSP
still sets `form-action 'none'` and `connect-src 'none'`, so native form submissions
and network calls stay blocked. Same-origin privileges remain disabled.

Run browser checks on a
connected export with `node ../../scripts/check_connected_prototype.cjs OUTPUT_DIR`
using an existing Playwright installation (`PLAYWRIGHT_MODULE` may point to it) and
Google Chrome. This checks view navigation, seven review states, draft preservation,
390px layout and runtime errors. Inspection probes are implemented by the trusted
preview host, preserve the draft and report when a probe is not applicable to the
view. They are separate from the model-derived product states. Form-submit navigation
gates need requirement-specific fixture checks in addition to the generic audit.
Review controls are hidden during normal use;
Alt+Shift+P exposes them for inspection. The older `check_prototype_browser.cjs`
checks legacy bundles. `check_prototype_forms.cjs OUTPUT_DIR/index.html` verifies
local form handlers and CSP containment inside the production sandbox.

## Gemini and Context Workflow

Gemini is disabled by default. For local development, authenticate with Google
Cloud application-default credentials and then set the non-secret values in
`.env`:

```bash
gcloud auth application-default login

GEMINI_ENABLED=true
GOOGLE_CLOUD_PROJECT=your-google-cloud-project
GOOGLE_CLOUD_LOCATION=global
GEMINI_MODEL=gemini-3.5-flash-lite
```

The application uses ADC at runtime. Do not put service-account JSON, private
keys, access tokens, or credentials in `.env`, source code, API requests,
checkpoints, or logs. Revoke and replace any credential exposed in chat, email,
source control, or a ticket before live verification.

The Context graph uses PostgreSQL checkpoints to resume after restarts. One
authenticated person starts clarification, submits the complete answer batch,
and approves or requests changes for the exact Context Package during the
current pilot. Side conversation is advisory and cannot approve or advance the
lifecycle. A request for changes must be followed by the explicit Context
Package revision action before the revised package can be approved.

### Durable agent runs

See the [execution and recovery guide](core/v1/services/agents/README.md)
for the stage order, parallel work, retry boundaries and timing measurements.

New threads default to the native Python controller. The thread router keeps
existing checkpoints on their original executor. Apply `alembic upgrade head`
before starting the API and worker. The small-project budget
is opt-in through `AIAE_SMALL_BUDGET_VERSION_IDS`. Keep
`AIAE_AGENT_NATIVE_ONLY=false` while legacy conversations or writers remain.
See [the environment settings](.env.sample) for engine and Gemini configuration.
The controller limits each invocation to 64 steps and 86,400 seconds by default.

Use the durable run API for Context and Requirements work that must survive a lost
browser connection or API restart. Submission returns `202 Accepted` immediately:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/systems/SYSTEM_ID/agent-runs \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: start-context-001' \
  -d '{"action":"start_context"}'
```

Start the worker separately from the API as shown in [Run the agent worker](#run-the-agent-worker).

Read current status at `GET /api/v1/systems/{system_id}/agent-runs/{run_id}`.
Replay progress at `GET .../{run_id}/events`, or follow it over SSE at
`GET .../{run_id}/events/stream`. The SSE event ID is a durable sequence cursor;
clients can reconnect with `Last-Event-ID`. The `X-AIAE-Event-Sequence` response
header gives the connection-time sequence. The renewable worker lease only detects
abandoned work and imposes no overall generation deadline. The existing
`agent-stream` endpoint remains available for synchronous clients.
The requester or a workspace admin can cancel a queued or running command with
`POST .../{run_id}/cancel`. Queued work stops immediately; running work reports a
cancellation request and becomes `cancelled` after its active transaction has stopped.
The final event is replayable. A second command for the
same conversation is rejected while its graph is running, so concurrent requests
cannot write the same checkpoint.
`workflow_progress` events include the current stage and step plus document totals,
completed-document counts, and page or evidence-section counts when source preparation
is active.

For oversized Context sources, the workflow catalogs metadata first, materializes one
document at a time, processes it in bounded parallel UTF-8 byte batches, validates
exact source quotes in structured
evidence, and caches completed batches, a resumable progress manifest, and the
document evidence ledger by source checksum. `GEMINI_EVIDENCE_MAX_CONCURRENCY`
limits simultaneous provider requests for one document.
Clarification and Context Package requests reuse the prepared evidence. The AI
reviewer checks the Context Package before its single Data Owner approval. The
approved package is the input to requirement generation.
Permission claims must be supported by evidence for the role, action, and scope
together. During Context review, missing scope triggers a required question.
An uncertain answer leaves the claim open. A later refresh of approved Context
uses evidence-based repair because the clarification stage has closed.
Review references are accepted only when they identify fields in the
current candidate artifact. If a review cites the wrong labelled requirement,
the reviewer rechecks each affected row against its own supported statement.
A matching ID alone is not proof. Ambiguous matches and details that need more
context go back to the full evidence. Retries retain valid rows and findings.
Searchable PDFs are extracted with page labels. Image-only PDFs are transcribed page
by page through the multimodal provider and the OCR text is cached by source checksum.
Each Context stage builds its own bounded evidence view from the complete document
ledger; chat retrieval also focuses on the current user question. The workflow
preserves the original source identities. Source evidence preparation can run through
a durable worker, so a large corpus does not require the original browser connection
to remain open. Persisted progress can be replayed after reconnecting, and retries
reuse completed cached batches. Long conversations preserve formal clarification
answers and include only recent casual turns in model requests. Previously saved
Understanding artifacts remain available as read-only evidence.
Local derived evidence cache files expire after `EVIDENCE_CACHE_RETENTION_DAYS`;
authoritative uploaded artifacts are outside that cleanup path.
The large-corpus workflow has no aggregate document-count or character ceiling.
The native controller applies the configured execution deadline. Per-upload safety checks and per-request chunk sizes
remain because stored artifacts and model calls still have finite technical bounds.

Alembic manages the AIAE application tables including `agent_heads`. Development
startup initializes the legacy checkpoint tables. In production run
`uv run python -m scripts.setup_checkpointer` before starting either process.

## Source Intake

The source-category seed in the foundation setup is idempotent. It creates or
updates these controlled categories:

- business requirements;
- questionnaires and response sheets;
- data samples and data mappings;
- meeting transcripts;
- architecture documents; and
- general supporting documents.

Uploads accept only the extensions configured for the selected category and
are limited to 25 MiB by default. The local development provider streams bytes
to `.data/artifacts`, calculates a SHA-256 checksum, and keeps file bytes out of
PostgreSQL. `.data/artifacts` is development storage only; it is not a production
blob-storage design.

Every upload passes through the document guardrail before storage. The guardrail
rejects known unsafe test signatures, disguised executables, active
PDF content, unsafe Office archives, macros, encrypted archives, path traversal,
archive bombs, and files over the configured limits. Accepted files are recorded
with scan status `clean`; rejected files are not stored. Extraction remains
`pending` until the Context workflow reads the source.

## AI prompts

Authored model instructions, review guidance, and retry text live in
[Markdown folders organized by lifecycle stage](core/v1/services/agents/prompts/README.md).
Python selects prompts and supplies runtime evidence. It also owns approval and
validation logic.

## Application Build

Build uses the shared `build_*.md` prompts in
[`core/v1/services/agents/prompts/build/`](core/v1/services/agents/prompts/build/) and the
`AIAE_BUILD_*` worker settings in [`.env.sample`](.env.sample). It requires an
explicitly configured runtime profile.

The coding agent can split an approved task into inspection, edit and check
steps and revise them during the same run. Checked build bundles carry short
task handoffs forward. Each coding turn receives up to five relevant handoffs
whose files and task mappings still match. Set `AIAE_BUILD_AGENT_CONTEXT_TOKENS`
(default 32,000) to adjust the estimated prompt budget for recent tool results.
Required evidence and the latest check status can exceed this target.

When targeted requests are enabled, the coder sends the active task once if
the approved plan and task message agree. During repairs, oversized design
references can be retrieved through evidence reads. The verification contract,
active requirements, assigned cases and reviewer instructions stay available.
The worker groups compiler and test locations by current file and keeps the
full command journal outside the prompt. Explicit prompt caching depends on
provider support. The same reductions apply without caching.

During repairs the built-in React/FastAPI profile can defer repeating unchanged
component lint checks. Finishing still requires exact-source checks. Acceptance
runs prioritize new and affected cases and retain the full cumulative suite.

The worker indexes source lines and file hashes for one coding session. It
starts the idle Docker controller during generation and can format a saved
patch while the model prepares its next action. A changed snapshot invalidates
the pending result. Setup and developer commands still require an authorized
tool call. Each task owns its container and cleans it up on exit.

The bundled React/FastAPI formatter uses a separate offline container per
build. It reuses unchanged Python files when the module layout is stable and
retains frontend lint diagnostics across Python-only edits. A frontend change
requires fresh formatting and linting. Final independent checks still run.

With targeted requests, the coding agent and parallel features enabled, a
fresh first task can draft shared files while the independent test writers
work from the same reviewed public contract. This requires spare provider
capacity. The worker waits for the task's reviewed tests before applying the
draft and discards it if the contract changes or a saved candidate takes priority.
Set `AIAE_BUILD_PARALLEL_FEATURES=false` to disable this overlap.

With spare model capacity, independent tasks that unlock longer dependency
chains get priority after the first ready task. Shared writes remain serialized.
Set `AIAE_BUILD_PARALLEL_TASKS=1` to run tasks sequentially.

Set `GEMINI_BUILD_THINKING_LEVEL=adaptive` to let Build use measured input
density and output size when budgeting optional tool history. The coding agent
can flag its next step as routine or complex. Failed checks and stalled work
take precedence over a suggestion to reduce effort. Explicit high effort
stays high. An optional
`GEMINI_BUILD_ROUTINE_MODEL` permits a separate model for isolated anchor and
formatter corrections. Leave it unset to keep the Build model. When both
choices have sufficient comparable history, the worker favors shorter time
per schema-valid response at equal or better validation rates. It compares
token cost when rates and usage are known. A rejected optional route can be
bypassed on subsequent matching requests.

The provider receives field limits as guidance even when its grammar cannot
express them. If only a coding plan, memory or handoff exceeds its bounds,
one existing retry can condense those fields. The worker retains the original
actions and validates the entire assembled response before executing any tool.
Stream updates show response length, beginning with the
first text frame and continuing at most once every five seconds per call.

Run `uv run python -m scripts.benchmark_build_generation --live` from the
backend directory to time a synthetic correction through the configured
provider. This consumes model quota and requires the installed Python
pytest image. The command reports the first progress event, complete model
response and Docker verification times. It never starts a project workflow.

## Dockerfiles

Build toolchain recipes live in [`dockerfiles/`](dockerfiles/). The matching
runtime profiles are in
[`core/v1/services/build/runtime_profiles/`](core/v1/services/build/runtime_profiles/).

## GitHub connection

The optional GitHub App connection verifies
installation/user access, lists granted repositories, binds `development`, and
receives signed webhooks. It is disabled by default.
