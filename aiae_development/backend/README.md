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
uv run python -m scripts.seed_source_categories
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
name. Startup fails if this check fails. During graceful Uvicorn shutdown, the
handler disposes the pool and closes all of its connections.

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
- controlled source-category reference data; and
- governed source upload, listing, detail, and streamed download.

The API intentionally has no workspace creation, registration, password,
login, token, refresh-token, or logout endpoint. Agent execution, lead journeys,
timers, and dormant-lead workers remain outside this foundation slice.

## Source Intake

Synchronize the source categories before using source APIs:

```bash
uv run python -m scripts.seed_source_categories
```

The command is idempotent. It creates or updates these controlled categories:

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
