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
uv run uvicorn fastapi_application:application --env-file .env --reload --host 127.0.0.1 --port 8000
```

Run Uvicorn from the backend directory because the current imports are relative
to that directory. Stop the server with `Ctrl+C`.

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

Apply the schema and seed the fixed regional workspace before starting the API:

```bash
uv run alembic -c alembic.ini upgrade head
uv run python -m scripts.seed_foundation
uv run python -m scripts.seed_source_categories
```

The current schema has 37 application tables, plus the four LangGraph-managed
checkpoint tables. Revision `20261111_17` consolidates tool invocations into
`execution_operations`, per-execution budgets into `executions`, and each code
run's single workspace into `code_runs`. It preserves workspace IDs, tool-call
history, accounting totals, cleanup state, and timestamps. Stop API and worker
processes before upgrading an existing installation, then restart them together.
Conflicting workspace baselines or revised legacy approval decisions stop the
migration for reconciliation rather than discarding evidence.

`last_login_at` remains on `users`. Source categories no longer expose the unused
`extraction_strategy` field, and immutable approval records no longer have a
`decision_revision` counter. Code-check output lives in `code_check_results`;
new progress events carry the result ID and a short status. Historical events
remain unchanged. Review packages stay separate from delivery candidates because
a candidate may have multiple review snapshots. Release, testing, retention,
resource-governance, and future monitoring records remain available for the
blueprint's remaining flow.

Run the seeded upgrade/rollback checks in disposable databases with a PostgreSQL
role that can create databases:

```bash
AIAE_TEST_MIGRATIONS=1 uv run python -m unittest tests.test_schema_consolidation -v
```

The seed is idempotent. It creates the configured India workspace, one local
development identity, and its active `workspace_admin` assignment. It stores
identity references only; it does not create a password, token, or login flow.

Development identity mode is allowed only when `APP_ENVIRONMENT=development`.
Microsoft Entra validation can replace this dependency later without changing
the workspace and system authorization services.

## Current API Scope

The `/api/v1` foundation includes:

- current development identity details at `/auth/me`;
- fixed-workspace details and workspace membership administration;
- least-privilege system creation, listing, detail, and lifecycle updates;
- system membership administration; and
- governed system-version lineage and working-version activation;
- controlled source-category reference data;
- governed source upload, listing, detail, and streamed download; and
- governed Context clarification, side conversation, Understanding, Context
  Package, approval, revision, and safe progress-event endpoints; and
- durable asynchronous Context and Requirements commands with persisted status,
  replayable progress, idempotent submission, and crash recovery; and
- a local code-change pilot with version-bound planning, Technical Owner plan
  approval, isolated Git worktrees, hash-checked edits, local checks, events,
  and diff review through `agent-stream` and code-run read endpoints.

The API intentionally has no workspace creation, registration, password,
login, token, refresh-token, or logout endpoint. The governed lifecycle currently
continues from approved test cases through data-source selection, mapping and
feasibility, data flow, and entity relationship design. Lead journeys, timers,
dormant-lead workers, deployment, and production monitoring remain outside the
current implementation.

## Local Code Change Pilot

See [local code-change pilot](docs/local-code-change-pilot.md) for setup, workflow, and limits.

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

Use the durable run API for Context and Requirements work that must survive a lost
browser connection or API restart. Submission returns `202 Accepted` immediately:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/systems/SYSTEM_ID/agent-runs \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: start-context-001' \
  -d '{"action":"start_context"}'
```

Run the worker in a separate process from the API:

```bash
uv run python -m scripts.run_agent_worker
```

Read current status at `GET /api/v1/systems/{system_id}/agent-runs/{run_id}`.
Replay progress at `GET .../{run_id}/events`, or follow it over SSE at
`GET .../{run_id}/events/stream`. The SSE event ID is a durable sequence cursor;
clients can reconnect with `Last-Event-ID`. The renewable worker lease only detects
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
Clarification, Understanding, and Context Package requests reuse the prepared
evidence. The approved Context Package remains the input to requirement generation.
Searchable PDFs are extracted with page labels. Image-only PDFs are transcribed page
by page through the multimodal provider and the OCR text is cached by source checksum.
Each Context stage builds its own bounded evidence view from the complete document
ledger; chat retrieval also focuses on the current user question. The workflow
preserves the original source identities. Source evidence preparation can run through
a durable worker, so a large corpus does not require the original browser connection
to remain open. Persisted progress can be replayed after reconnecting, and retries
reuse completed cached batches. Long conversations retain the
current Understanding as their durable summary, preserve formal clarification answers,
and include only recent casual turns in model requests.
Local derived evidence cache files expire after `EVIDENCE_CACHE_RETENTION_DAYS`;
authoritative uploaded artifacts are outside that cleanup path.
The large-corpus workflow has no application deadline, document-count ceiling, or
aggregate character ceiling. Per-upload safety checks and per-request chunk sizes
remain because stored artifacts and model calls still have finite technical bounds.

Alembic manages only the AIAE application tables. The LangGraph checkpointer
creates and upgrades its own `checkpoint_migrations`, `checkpoints`,
`checkpoint_blobs`, and `checkpoint_writes` tables during application startup.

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

The optional Azure configuration helper is present but unused by the API. Its
dependency can be installed with `uv sync --extra azure`; Azure credentials are
not required to run this scaffold.
