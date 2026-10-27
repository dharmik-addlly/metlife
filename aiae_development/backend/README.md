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
uv run uvicorn fastapi_application:application --reload --host 127.0.0.1 --port 8000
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
- a local code-change pilot with version-bound planning, Technical Owner plan
  approval, isolated Git worktrees, hash-checked edits, local checks, events,
  and diff review at `/systems/{system_id}/code-runs`.

The API intentionally has no workspace creation, registration, password,
login, token, refresh-token, or logout endpoint. Agents for Requirements and
later lifecycle stages, lead journeys, timers, and dormant-lead workers remain
outside the current implementation.

## Local Code Change Pilot

Apply `uv run alembic -c alembic.ini upgrade head` before using the new routes.
The route requires Gemini, the **latest approved Context Package** for the
current working version, a Technical Owner or workspace administrator, and an
explicit repository grant. Configure absolute `AIAE_CODE_REPO_ROOT` and
`AIAE_CODE_WORKTREE_ROOT` paths outside one another. Set
`AIAE_CODE_REPOSITORIES` to JSON such as
`{"<system-uuid>":["pilot-repository"]}`. The repository name is relative to
`AIAE_CODE_REPO_ROOT`; it must identify a Git root. Worktrees are retained for
review until an operator cleans them up manually. Enable the route only in
development with `AIAE_CODE_PILOT_ENABLED=true`; Requirements and design gates
are not yet implemented in this backend, so the pilot must not be used as a
production delivery gate.

Create a run with `system_version_id`, `context_package_id`, `repository`,
`intent`, `allowed_paths`, and optional `check_commands`. Selected files must
be tracked UTF-8 files at the pinned commit, each at most 100 KB. The planner
returns a plan and hash. A Technical Owner approves the exact hash through
`/plan-decision`; approval creates a detached worktree. `/edit` asks the AIAE
editor for exact old/new text and verifies the file hash, match count, and
approved path before writing. `/check` runs the fixed local command profile.
Failed checks allow up to two repair edits. `/review` returns the diff and
bounded check evidence; `/events?after=N` replays durable events and
`/events/stream` sends them over SSE. Pause,
resume, and cancel routes are available.

Allowed command profiles are `git diff --check`, `python -m compileall -q .`,
`uv run python -m unittest discover -s tests`, and `npm run build --offline`.
Local check execution is disabled until the operator sets
`AIAE_CODE_LOCAL_CHECKS_ENABLED=true`. Enable it only for repositories trusted
to execute their local test/build scripts; a Git worktree separates files but
does not sandbox process privileges or network access. The pilot supports
tracked text-file edits only. It does not create files, create PRs, merge,
deploy, or satisfy CI/SIT/UAT gates. The provider call is real when Gemini is
enabled; no OpenHands SDK or runtime is installed.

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

Uploaded files are recorded truthfully with scan status `not_scanned` and
extraction status `pending`. Malware scanning and document extraction are not
marked successful because those services are not provisioned yet.

The optional Azure configuration helper is present but unused by the API. Its
dependency can be installed with `uv sync --extra azure`; Azure credentials are
not required to run this scaffold.
