# AIAE backend setup and frontend integration guide

Verified against the checked-in FastAPI application, Pydantic contracts and workflow code on **29 November 2026**.

Audience: frontend developers integrating the AIAE delivery platform. This guide concerns AIAE APIs and AI workflows. Japan Lead Management is an application developed through that platform; its customer/advisor runtime is a separate application.

## Contents

1. [Integration boundaries](#1-integration-boundaries)
2. [Local backend and worker setup](#2-local-backend-and-worker-setup)
3. [Authentication, requests and errors](#3-authentication-requests-and-errors)
4. [Projects, people, versions and uploads](#4-projects-people-versions-and-uploads)
5. [Durable commands, events and reconnect](#5-durable-commands-events-and-reconnect)
6. [Lifecycle integration, screen by screen](#6-lifecycle-integration-screen-by-screen)
7. [Approvals, request changes and chat](#7-approvals-request-changes-and-chat)
8. [Build tasks, code browser and delivery](#8-build-tasks-code-browser-and-delivery)
9. [Final tests, handover and preview](#9-final-tests-handover-and-preview)
10. [GitHub connection](#10-github-connection)
11. [Telemetry](#11-telemetry)
12. [Optional existing-repository code-change pilot](#12-optional-existing-repository-code-change-pilot)
13. [Frontend structure and implementation sequence](#13-frontend-structure-and-implementation-sequence)
14. [Integration acceptance checklist](#14-integration-acceptance-checklist)
15. [Known gaps and troubleshooting](#15-known-gaps-and-troubleshooting)
16. [Complete HTTP contract inventory](#16-complete-http-contract-inventory)
17. [Complete workflow command field reference](#17-complete-workflow-command-field-reference)
18. [Complete event reference](#18-complete-event-reference)

## 1. Integration boundaries

### Use the actual API, not demo state

- Backend: `aiae_development/backend`.
- React frontend: `aiae_development/frontend`.
- Static demonstration: `metlife-lead-nurture-aiae`; its slugs, localStorage approvals, simulated build state and demo accounts are not backend records.
- API base URL: `http://127.0.0.1:8000/api/v1` in local development.
- Interactive schema: `http://127.0.0.1:8000/docs`; machine schema: `/openapi.json` at the server root.
- Every backend `system_id`, `conversation_id`, `artifact_id`, `version_id` and durable `run_id` is a UUID. A demo slug such as `lead-management-system-2` cannot be passed as `system_id`.
- Requirement IDs, task IDs, screen IDs and test IDs are identifiers inside generated artifacts. They are not artifact UUIDs.
- Use server records for approvals, test results, versions and current lifecycle stage. Browser storage may retain non-sensitive navigation pointers and run cursors; it must not establish authority or completion.

### Current lifecycle

```mermaid
flowchart LR
  C[Context] --> R[Requirements] --> D[Data Design]
  D --> A[Solution Design] --> T[Test Cases]
  T --> P[Interactive Prototype] --> S[Synthetic Test Data]
  S --> I[Implementation Plan] --> B[Build]
  B --> H[Application Testing & Handover]
```

| UI label | Backend stage value |
| --- | --- |
| New project / intake | `intake` |
| Context | `context` |
| Requirements | `requirements` |
| Data Design | `data_design` |
| Solution Design | `solution_design` |
| Test Cases | `test_cases` |
| Interactive Prototype | `interactive_prototype` |
| Synthetic Test Data | `synthetic_data` |
| Implementation Plan | `planning` |
| Build | `build` |
| Application Testing & Handover | `test` |

Other stage enums exist for future UAT/release/live/monitoring records. Their existence does not establish a complete deployment or monitoring API.

### Important contract differences

1. Lifecycle generation, approval, revision and AI chat are **commands** submitted to `POST /systems/{system_id}/agent-runs`.
2. The server returns `202` with a run ID. A separately running worker performs the command.
3. Some commands continue into another stage automatically; others only advance the stage and finish. See section 6 before implementing automatic navigation.
4. Foundation APIs return an `APIResponse` envelope. Agent-run and typed deliverable APIs return raw objects/arrays. Do not globally assume `response.data.data`.
5. The backend enforces role-based, exact-version approval. The static prototype's “anyone can approve” behavior is not the backend authorization policy.
6. Older README paragraphs describe a previous Planning/Prototype order. Current command models, graph code and this guide take precedence for integration.

## 2. Local backend and worker setup

### 2.1 Prerequisites

- Python **3.14.7**, managed by the repository's `uv` environment.
- `uv` and PostgreSQL. The default database is `AIAE` on `127.0.0.1:5432`.
- Google Cloud application-default credentials and access to the configured Gemini model for AI generation.
- Docker for generated application builds and final regression; native Git for Git-backed delivery.
- Approved package/image access. `uv` dependency resolution and Docker image provisioning occur outside the frontend.

The current provider implementation is Gemini. The filename `config/v1/metiq_config.py` does **not** mean an enterprise MetIQ endpoint is already integrated. The frontend must not call the provider directly or hold its credentials.

### 2.2 Install and configure

Run commands from the backend directory:

```sh
cd aiae_development/backend
cp .env.sample .env
uv sync --locked
```

Create the database using your PostgreSQL administrator tools if it does not exist. Edit `.env` locally; never commit it. Required settings for a working local environment:

```dotenv
POSTGRES_DB_NAME=AIAE
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=<local-database-password>

AUTH_MODE=password
AUTH_JWT_SECRET=<random-secret-of-at-least-32-bytes>
AUTH_JWT_TTL_SECONDS=900
APP_ENVIRONMENT=development
BACKEND_CORS_ORIGINS=http://127.0.0.1:5175

# Choose the workspace identity before first seeding.
AIAE_WORKSPACE_KEY=japan
AIAE_REGION_CODE=JP
AIAE_WORKSPACE_ENVIRONMENT=development
DEV_IDENTITY_TENANT_ID=local-development
DEV_IDENTITY_OBJECT_ID=local-admin
DEV_IDENTITY_EMAIL=aiae-admin@dev.metlife.com

ARTIFACT_STORAGE_PROVIDER=filesystem
ARTIFACT_STORAGE_ROOT=.data/artifacts

GEMINI_ENABLED=true
GOOGLE_CLOUD_PROJECT=<approved-google-cloud-project>
GOOGLE_CLOUD_LOCATION=global
GEMINI_MODEL=<available-approved-model>
```

Placeholders must be replaced; they are not runnable credentials. `.env.sample` currently defaults to the India workspace and port 5174. For an existing database, preserve its configured workspace identity unless intentionally provisioning another workspace; changing the key does not rename existing projects.

Use ADC in the local shell:

```sh
gcloud auth application-default login
```

Do not embed service-account contents, provider tokens, passwords or GitHub PATs in frontend variables, source artifacts or request logs. The frontend only needs `VITE_API_BASE_URL`.

### 2.3 Migrate, seed and provision a login

```sh
uv run alembic -c alembic.ini upgrade head
uv run python -m scripts.seed_foundation
uv run python -m scripts.seed_source_categories
uv run python -m scripts.set_password --email aiae-admin@dev.metlife.com --username aiae-admin
```

The password command prompts interactively. Seeding creates an authorized identity and administrator assignment, not a default password. For existing deployments, stop API/worker processes before migrations and restart both together afterward.

### 2.4 Start both processes

Terminal A:

```sh
uv run uvicorn fastapi_application:application --env-file .env --reload --host 127.0.0.1 --port 8000
```

Terminal B, from the same backend directory with the same configuration:

```sh
uv run python -m scripts.run_agent_worker
```

Both processes need the same database, artifact storage and provider configuration. The worker also needs build images, Git and persistent build storage when those features are enabled.

```sh
curl http://127.0.0.1:8000/health-check
```

Expected liveness response:

```json
{"status":"ok","service":"MetLife Agentic AI Backend V1"}
```

This is a liveness endpoint, not proof that the worker, AI provider, Docker or GitHub is ready. A queued run that never starts usually needs worker/log inspection.

### 2.5 Enable Build deliberately

Build is disabled by default and requires an operator-provisioned runtime profile. Choose profiles that match the actual application and provision their images/dependencies first.

```dotenv
AIAE_BUILD_ENABLED=true
AIAE_BUILD_PROFILES_FILE=/absolute/path/to/backend/docs/runtime-profiles/profiles.json
AIAE_BUILD_TIMEOUT_SECONDS=300
AIAE_BUILD_PARALLEL_TASKS=3
AIAE_BUILD_TASK_EXECUTION_ENABLED=true
AIAE_BUILD_TASK_DELIVERY_REQUIRED=true
AIAE_BUILD_AGENT_ENABLED=true
```

The catalogue offers several toolchains; listing a profile does not install its dependencies. Use [build-runtime-profiles.md](build-runtime-profiles.md), [runtime-profiles/react-fastapi.json](runtime-profiles/react-fastapi.json) and the trusted recipes under `../dockerfiles/` to choose and provision the environment. The React/FastAPI profile is a separate file; use it when appropriate rather than assuming every catalogue profile supports that stack.

For the mixed Python/Node image, an existing manual provisioning command is:

```sh
docker build -t aiae-toolchains:build -f dockerfiles/Dockerfile dockerfiles
```

Enterprise installations must supply approved registry/package access. This guide does not establish reachability or authentication to JFrog.

Two execution policies:

| Policy | Configuration and behavior |
| --- | --- |
| Git-backed delivery | Keep `AIAE_BUILD_TASK_DELIVERY_REQUIRED=true`; connect GitHub and configure delivery. Passing task candidates require the prescribed delivery evidence. |
| Explicit local evaluation | An operator may set `AIAE_BUILD_TASK_DELIVERY_REQUIRED=false` for a local exercise. This is backend configuration, not a UI permission bypass, and produces no claim of remote delivery. |

For automatic Git delivery after Build approval, configure GitHub and `GITHUB_AUTO_DELIVERY=true`. Without it, the frontend may need the explicit delivery action before starting final regression. Never change environment policy from browser state.

### 2.6 Start the React frontend

From `aiae_development/frontend`, set:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

Use the repository lockfile/package-manager convention to install dependencies, then:

```sh
npm run dev -- --host 127.0.0.1 --port 5175
```

Use `127.0.0.1` consistently for frontend and API. Alternatively use `localhost` consistently and add that exact frontend origin to backend CORS. Host-only cookies and SameSite restrictions mean mixing hostnames can break session restoration.

Existing frontend integration files to update/reuse:

- `../../frontend/src/app/api/axiosClient.js`: already uses `withCredentials: true`; its fallback `/api` needs the correct environment URL/proxy.
- `../../frontend/src/app/api/baseApi.js`: existing RTK Query foundation.
- `../../frontend/src/features/plan/planApi.js`: explicitly contains example endpoints such as `/build-plan/generate`; these are **not current backend endpoints**.

## 3. Authentication, requests and errors

### 3.1 Session flow

| User operation | Request | Frontend behavior |
| --- | --- | --- |
| Sign in | `POST /auth/login` | Send either `username` or `email`, plus `password`; exactly one identifier. |
| Restore session | `GET /auth/me` | Call on application start and after login. Use returned principal and access information. |
| Sign out | `POST /auth/logout` | Clear in-memory user/project caches, close streams and return to login. |
| Session expired | Protected request returns `401` | Stop protected work, retain non-sensitive navigation/drafts as appropriate, and require sign-in. No refresh endpoint exists. |

```json
{"username":"aiae-admin","password":"<entered-password>"}
```

Login returns an envelope containing `access_token`, `token_type`, `expires_in` and `principal`. The browser receives an HttpOnly session cookie. Use credentialed requests and do not persist the returned JWT in localStorage/sessionStorage or a URL. Bearer headers are available for API clients; ordinary browser integration should use the cookie.

There is no public registration, OTP, Microsoft sign-in, password-recovery or refresh-token API. Workspace administration provisions authorized identities; password provisioning currently uses the backend command. A generated application's signup requirements are unrelated to AIAE's platform login.

Cookie-authenticated writes require an allowed `Origin`; normal browser fetch supplies it. Same-site reverse proxy deployment is preferable to weakening cookie policy. Logout clears the browser cookie; a separately copied Bearer token remains valid until expiry unless account/credential authority changes.

### 3.2 Response shapes

Foundation success:

```json
{
  "success": true,
  "message": "Systems loaded.",
  "data": {"items": [], "total": 0, "limit": 50, "offset": 0},
  "status_code": 200
}
```

Durable submission returns a **raw** `AgentRunSubmissionResponse`, including `id`, `status`, `action`, `conversation_id`, `event_sequence`, `attempt_count`, timestamps and `reused`. Its ID is named `id`, not `run_id`.

Architecture, dataset, planning, prototype, build and final-test readers return raw bundles; their list endpoints return raw arrays. Downloads return bytes. SSE returns framed text. Appendix 16 identifies each endpoint's shape.

Foundation pagination uses `limit` 1–100, default 50, and `offset` >= 0. Fetch all pages when reconstructing artifacts/conversations; the first page is not the entire project.

### 3.3 Minimal request helper

This example keeps raw/enveloped contracts explicit at the call site:

```js
const API = (import.meta.env.VITE_API_BASE_URL ||
  'http://127.0.0.1:8000/api/v1').replace(/\/$/, '');

async function apiJson(path, { body, headers, ...options } = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    credentials: 'include',
    headers: {
      Accept: 'application/json',
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...headers,
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload?.detail;
    const message = payload?.message ||
      (typeof detail === 'string' ? detail :
        Array.isArray(detail) ? detail.map(x => x.msg).join('; ') :
          `Request failed (${response.status})`);
    throw Object.assign(new Error(message), {
      status: response.status,
      detail,
      requestId: response.headers.get('X-Request-ID'),
    });
  }
  return payload;
}

const systemsPage = (await apiJson('/systems')).data; // envelope
// const run = await apiJson(`/systems/${systemId}/agent-runs/${runId}`); // raw
```

Use a separate FormData helper for uploads and a Blob helper for downloads. Do not set multipart `Content-Type` manually: the browser supplies its boundary. Existing Axios/RTK Query can implement the same behavior without another network library.

### 3.4 Errors and support IDs

| HTTP/status | Meaning and UI treatment |
| --- | --- |
| `400` | Invalid domain request, such as malformed idempotency key; show actionable message. |
| `401` | Missing/expired/invalid AIAE session; restore sign-in. |
| `403` | Authenticated but insufficient authority, or rejected browser origin; do not retry as another role. |
| `404` | Missing or non-visible record; return to an accessible project/version. |
| `409` | Wrong stage, stale artifact, incomplete approvals, source mismatch, unavailable runtime or conflicting request; refetch state and show the actual reason. |
| `413` | Request/body too large where enforced; show the relevant size limit. |
| `422` | Pydantic field validation. Body has `detail: [{loc, type, msg}]`; map paths to fields. |
| `503` | AI provider unavailable/not configured; show a recoverable failure and inspect run/provider configuration. |
| Other `5xx` | Unexpected server failure; retain identifiers and show retry/support action. |
| SSE `workflow_failed` | Stream/run failure after an HTTP `200`; inspect the durable run and its `error_code`. HTTP success alone is not workflow success. |

Domain errors use `{success:false,message,data:null,status_code}`. Validation and framework errors may use `detail` instead. Do not expect every error to match the envelope.

The server emits `X-Request-ID` and durable events contain `correlation_id`. Current CORS middleware does not explicitly expose custom response headers; cross-origin JavaScript may not read `X-Request-ID`. Use event correlation IDs or same-origin proxying; backend CORS exposure is needed if the frontend must read that header cross-origin.

## 4. Projects, people, versions and uploads

### 4.1 Bootstrapping

After `/auth/me`, load `/workspace`, `/systems`, and the selected `/systems/{system_id}`. Load workspace members for an authorized people picker and system members for project assignments.

Create a project with the exact current contract:

```json
{
  "system_key": "japan-lead-management-system",
  "market_code": "JP",
  "lifecycle_template_key": "aiae-standard",
  "owners": [
    {"user_id":"<existing-user-uuid>","role_key":"business_owner","is_primary":true},
    {"user_id":"<existing-user-uuid>","role_key":"data_owner","is_primary":true},
    {"user_id":"<existing-user-uuid>","role_key":"qa_lead","is_primary":true}
  ]
}
```

`POST /systems` returns the real project UUID and first working version. The creator receives the configured default project role (`technical_owner`). An authorized user can hold multiple distinct roles, but duplicate `(user_id, role_key)` entries are rejected. Seeded workspace-admin status alone is not an automatic substitute for every artifact reviewer role.

**Current metadata limitation:** creation accepts `system_key`, `market_code`, `lifecycle_template_key`, `owners`; it has no display `name` or `description`. Project PATCH only accepts `status` and `current_stage`. Persisting a separate editable display name/description needs a backend contract extension; do not submit those fields or promise that a browser-only rename is saved server-side.

`system_key` is a lowercase slug, 2–80 characters. A new system begins at `intake`; the Context workflow handles entering Context. Do not PATCH stages to simulate approvals. Stage PATCH remains subject to backend transition rules.

### 4.2 Roles and versions

Role values: `workspace_admin`, `business_owner`, `data_owner`, `technical_owner`, `qa_lead`, `reviewer`, `operations_owner`.

- Workspace membership APIs manage workspace identities/assignments; system membership APIs assign existing users to project roles.
- There is no current system-member DELETE/PATCH route. Do not invent one for the UI.
- Create a version with `POST /systems/{system_id}/versions`, body `{}` or `{"based_on_id":"<version-uuid>"}`.
- Activate a version using `POST /systems/{system_id}/versions/{version_id}/activate`.
- Cache keys must include user scope, system UUID and working version UUID. Clear stage caches and stale run associations on activation or project switching.

### 4.3 Source upload

1. Fetch `GET /source-categories`; render active categories and their returned extensions/descriptions. Supporting documents provide the generic “Other” category where configured; do not invent category keys.
2. Upload one file per request to `POST /systems/{system_id}/artifacts` with FormData:

| Form field | Required | Meaning |
| --- | --- | --- |
| `file` | Yes | File bytes. |
| `source_category_key` | Yes | Key returned by `/source-categories`. |
| `system_version_id` | No | Explicit version; otherwise current permitted version. |
| `origin_message_id` | No | Existing message UUID for an attachment association. |
| `classification` | No | `internal` (default), `confidential`, `restricted`. |

```js
const form = new FormData();
form.append('file', file);
form.append('source_category_key', categoryKey);
const response = await fetch(`${API}/systems/${systemId}/artifacts`, {
  method: 'POST', credentials: 'include', body: form,
});
// Check response.ok, then read the APIResponse envelope.
```

Default upload maximum: **25 MiB** (`26,214,400` bytes), subject to backend configuration and category extension checks. A successful upload is scanned/stored; extraction may remain `pending` until Context reads it. Distinguish upload, scan, extraction and workflow-generation states.

`GET /artifacts` returns both uploaded and generated artifact metadata. Identify them using `kind`, `ingestion_method`, `introduced_in_version_id`, revision and content metadata. To download/read bytes use `/artifacts/{artifact_id}/content`, not a local filesystem/blob path.

### 4.4 Source selection for Context

Context/chat commands support `artifact_ids`. `null`/omitted lets the backend apply its source selection; an explicit array supplies selected UUIDs. Preserve `sources_used` and `sources_skipped` explanations where supplied. Do not manufacture “permitted” status in frontend state.

## 5. Durable commands, events and reconnect

### 5.1 One mutation path for lifecycle work

```js
async function submitCommand(systemId, command, idempotencyKey) {
  return apiJson(`/systems/${systemId}/agent-runs`, {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: command,
  });
}

// Generate this once per user intention; retain it for transport retries.
const key = crypto.randomUUID();
const run = await submitCommand(systemId, {
  action: 'start_context', artifact_ids: selectedArtifactIds, view_key: 'context',
}, key);
// Persist {systemId, workingVersionId, runId: run.id, key, lastSequence: 0}
// as a navigation/recovery pointer, never as an approval record.
```

An idempotency key is optional but should be supplied by the frontend. It is 1–200 characters after trimming and scoped to the project/requester. Reuse the same key and identical payload after an ambiguous transport error. A changed payload with the same key returns `409`. An intentional new attempt/revision uses a new key; replaying a failed run's old key returns that existing failed run.

Commands reject unknown JSON fields. Appendix 17 lists every current action and field.

### 5.2 Command state machine

```text
queued → running → waiting_human | completed | failed | cancelled
```

- `waiting_human` is terminal for that submitted command. Close its stream and show the required answer/review controls. Submit a new command to continue the conversation.
- `completed` means the command finished, not that every lifecycle stage or test passed.
- `attempt_count` counts worker claims/recoveries; it is not model-request count or provider retry count.
- `current_stage`, `current_step` and `current_message` are progress projections, not authoritative replacement for project/artifact reads.
- Do not use elapsed time to invent a completion percentage. Render document/chunk counts when available and an indeterminate progress state otherwise.

### 5.3 Observe and replay

| API | Purpose |
| --- | --- |
| `GET /systems/{system_id}/agent-runs/{run_id}` | Raw current run state. |
| `GET .../{run_id}/events?after=N` | Up to **200** events with sequence > N, ordered. Page until caught up. |
| `GET .../{run_id}/events/stream?after=N` | Replay and follow SSE. `Last-Event-ID` is also supported; server uses the greater cursor. |
| `POST .../{run_id}/cancel` | Cancel queued work or request cooperative cancellation of running work. |

SSE wire format:

```text
id: 12
event: requirements_completed
data: {"sequence":12,"event_type":"requirements_completed","payload":{"system_id":"<uuid>","conversation_id":"<uuid>","requirement_baseline_artifact_id":"<uuid>"},"correlation_id":"<uuid>","created_at":"<ISO timestamp>"}

```

The durable stream's `data` is an **AgentRunEventResponse envelope**. Read business fields from `event.payload`; `sequence`, `event_type`, `correlation_id` and `created_at` are outside it.

Use a single stream per active run. Subscribe to named events with `addEventListener`; `onmessage` alone will miss named SSE events. Appendix 18 gives the event-name list. A reusable React hook should:

1. Open `new EventSource(url, {withCredentials:true})` with the saved cursor.
2. Register the named-event listeners.
3. Parse JSON; ignore sequences already applied for that run.
4. Advance the cursor only after successfully applying the event.
5. Capture `conversation_id` and emitted artifact UUIDs; invalidate the relevant query caches.
6. On `agent_run_waiting`, `agent_run_completed`, `agent_run_cancelled` or `workflow_failed`, close the stream and fetch final run/project/artifact state.
7. On transport error, verify session/run state; reconnect from the last applied sequence. Native EventSource reconnects automatically, including after normal EOF, so terminal handlers must close it.
8. Clean up on logout, project/version changes, component unmount and run replacement.

Example subscription skeleton (provide `eventNames` from appendix 18):

```js
function followRun(systemId, runId, after, eventNames, apply, onTransportError) {
  const url = `${API}/systems/${systemId}/agent-runs/${runId}/events/stream?after=${after}`;
  const source = new EventSource(url, { withCredentials: true });
  let cursor = after;
  const terminal = new Set([
    'agent_run_waiting', 'agent_run_completed', 'agent_run_cancelled', 'workflow_failed',
  ]);
  for (const name of new Set(eventNames)) {
    source.addEventListener(name, message => {
      try {
        const event = JSON.parse(message.data);
        if (event.sequence <= cursor) return;
        apply(event); // Synchronous state dispatch; persist its cursor with the state.
        cursor = event.sequence;
        if (terminal.has(event.event_type)) source.close();
      } catch (error) {
        source.close();
        onTransportError(error, cursor); // Recover with replay; do not skip the event.
      }
    });
  }
  source.onerror = error => onTransportError(error, cursor);
  return () => source.close();
}
```

Do not pass Bearer tokens in SSE query strings. Native EventSource cannot set arbitrary Authorization headers; use cookie authentication, or a fetch-stream implementation if a deployment requires headers.

### 5.4 Recovery and cancellation

On reload: restore session → load project/working version → read saved run → replay missing events → fetch referenced artifacts/conversation → reconnect only for queued/running work. If the browser lost its run pointer, `/workflow-metrics` includes visible current-version run IDs; there is no dedicated `GET /agent-runs` listing route.

The worker's renewable lease recovers abandoned work. The default lease is 120 seconds; it is not a total workflow timeout. A disconnected browser does not cancel a durable run. Cancellation may take time while the current operation stops; show “Cancellation requested” until the server reports `cancelled`.

### 5.5 Legacy synchronous transport

`POST /systems/{system_id}/agent-stream` accepts the lifecycle command union plus the separate code-change actions. It returns SSE directly and cannot be opened with native EventSource because submission is POST. Use a proper incremental SSE parser with fetch; read the response status before parsing.

Its frames contain raw event data (`{system_id, conversation_id, ...}`), **not** the durable event envelope, and have no durable SSE IDs. Prefer durable `agent-runs` for new lifecycle integration. Keep this transport for the existing code-change pilot or a deliberate synchronous client; do not submit the same operation through both transports.

## 6. Lifecycle integration, screen by screen

### 6.1 Read model and artifact recovery

Context, Requirements, Test Cases and Data Design do not expose dedicated REST collection/detail endpoints in the current router. Use:

- Conversations: `GET /systems/{system_id}/conversations`, then `/{conversation_id}`.
- Artifacts: `GET /systems/{system_id}/artifacts`, then `/{artifact_id}` and `/content`.
- Emitted artifact UUIDs and conversation UUIDs from the run event log.

Conversation detail paginates messages through `message_limit`/`message_offset`. Messages carry `sequence_no`, `message_kind`, question fields, batch IDs and `artifact_ids`. Suggested answers/source-reference fields ending `_text` are serialized strings; parse defensively according to their stored JSON representation and preserve the original if malformed.

For dedicated typed readers (architecture/prototype/dataset/planning/build/final tests), list rows include artifact UUID, revision, conversation UUID, creation time, current stage and approvals `{role,status,comment}`. Current-version lists should be preferred to arbitrary history guesses. An artifact's `artifact_revision` is not the system's version number.

### 6.2 Stage contract table

| Screen | Start command | Artifact kind / typed reader | Review/revision |
| --- | --- | --- | --- |
| Clarification questions | `start_context` | Question messages, `question_batch_id` | `submit_answers` |
| Understanding | Produced after answers | `understanding`, generic artifact/message reads | `decide_understanding`, `revise_understanding` |
| Context Package | Produced after Understanding approval | `context_package`, generic reads | `decide_context_package`, `revise_context_package` |
| Requirements | Automatic after Context approval, or `start_requirements` when appropriate | `requirement_baseline`, generic reads | `decide_requirements`, `revise_requirements` |
| Data sources | Automatic after Requirements approval, or `start_data_design` | `data_source_catalog`, generic reads | Source intake/readiness; **no separate source-approval command** |
| Field mapping | Follows source generation | `data_mapping_feasibility`, generic reads | `decide_data_design` / `revise_data_design`, `step:"mapping"` |
| Data flow | Follows complete mapping approval | `data_flow_design`, generic reads | Same commands, `step:"flow"` |
| ER diagram | Follows complete flow approval | `entity_relationship_design`, generic reads | Same commands, `step:"model"` |
| Architecture | Automatic after ER approval, or `start_architecture` | `architecture_design`; `/architectures` | `decide_architecture`, `revise_architecture` |
| Test Cases | `start_test_cases` | `test_case_baseline`, generic reads | `decide_test_cases`, `revise_test_cases` |
| Interactive Prototype | `start_prototype` | `html_prototype`; `/prototypes` | `decide_prototype`, `revise_prototype` |
| Synthetic Test Data | `start_synthetic_data` or import | `synthetic_dataset`; `/synthetic-data` | `decide_synthetic_data`, `revise_synthetic_data` |
| Implementation Plan | `start_planning` | `implementation_plan`; `/implementation-plans` | `decide_planning`, `revise_planning` |
| Build | `start_build` | `build_candidate`; `/builds`, `/build-tasks` | `decide_build`, `revise_build` |
| Application Testing | Automatic after eligible Build delivery, or `start_final_tests` | `final_test_report`; `/final-tests` | `decide_final_tests`; run another `start_final_tests` for another regression |
| Handover | Read/export after required final approval | `/builds/{build_artifact_id}/handover-preview`, `/handover.zip` | No separate `approve_handover` command |

### 6.3 Clarification and Understanding

`start_context` can create the conversation. Store its returned/event-bound UUID rather than creating an unrelated thread. On `clarification_completed`, refresh the conversation and reconstruct the complete current batch. Render the actual `answer_mode`, reason, evidence references and required flag; the backend currently has no fixed six-question guarantee.

Submit a complete batch using exactly one mechanism per answer:

```json
{
  "action":"submit_answers",
  "conversation_id":"<context-conversation-uuid>",
  "question_batch_id":"<batch-uuid>",
  "answers":[
    {"question_id":"<question-uuid>","custom_answer":"The confirmed business rule."},
    {"question_id":"<another-question-uuid>","not_sure":true}
  ]
}
```

Other mechanisms: `selected_answers:["<one of the supplied choices>"]` or `artifact_ids:["<uploaded-evidence-uuid>"]`. Do not combine text, choices, `not_sure` or attachment IDs in one answer. The UI's Skip/Not sure action is `not_sure:true`; the literal string `"skip"` is ordinary answer text and must not be sent as a placeholder.

After answers, the workflow generates Understanding and pauses. Approve with `decide_understanding`, `artifact_id` and the Context conversation. The same command then generates the Context Package and pauses at its review. Context Package decisions uniquely use **`package_artifact_id`**, not `artifact_id`.

### 6.4 Automatic continuation versus explicit next-stage commands

The frontend must distinguish “next stage unlocked” from “next stage already running.”

| Completed approval | What current graph does |
| --- | --- |
| Understanding | Generates Context Package in the same command. |
| Context Package | Generates Requirements in the same command. |
| Requirements, all roles | Checks sources, generates source inventory and mapping, then pauses; missing sources produce `waiting_for_data_sources`. |
| Mapping, all roles | Generates data flow, then pauses. |
| Flow, all roles | Generates ER model, then pauses. |
| ER model, all roles | Generates architecture, then pauses. |
| Architecture, all roles | Advances to Test Cases and ends; submit `start_test_cases` once. |
| Test Cases, all roles | Advances to Interactive Prototype and ends; submit `start_prototype` once. |
| Prototype, all roles | Advances to Synthetic Data and ends; generate or import data. |
| Synthetic Data, all roles | Advances to Planning and ends; submit `start_planning` once. |
| Planning, all roles | Advances to Build and ends; submit `start_build` once. |
| Build, all roles | Attempts configured delivery; automatically runs final tests only when delivery/local policy makes it eligible. |
| Passing final report, QA approval | Unlocks handover; no additional generation is required. |

If the desired UI navigates automatically, its coordinator should wait for the old command to terminate, refetch the project/current deliverables, verify the next deliverable is absent and no matching active run exists, then submit once with a retained idempotency key. Cross-tab coordination and `409` recovery must prevent duplicate work. Navigation alone must not initiate another mutation on every render.

### 6.5 Requirements and Test Cases rendering

The current public requirement/test artifacts are rendered documents, not dedicated story CRUD endpoints. Use safe Markdown rendering, preserve requirement/test IDs and source links, and use a detail modal/drawer for longer material. Do not split business content using fragile filename guesses. If structured editable cards are required, agree a backend structured-read/edit contract rather than claiming local edits changed an immutable approved baseline.

The UI can present requirement cards derived from the stored document, but approval remains on the entire exact baseline artifact. Keep implementation task execution on the Planning/Build screens.

### 6.6 Data Design and architecture diagrams

Data Design content is retrieved through its artifacts. Architecture has a typed bundle with exactly two `views`: `infrastructure` and `ai`. Each view has nodes, edges, controls and assumptions. Render real node IDs and edge endpoints; use `label`, `responsibility`, `technology`, evidence and connection `protocol` in inspection details. The installed React Flow dependency can support diagram rendering; do not invent another API or add nodes unsupported by the artifact.

The current sources step does not expose the static demo's “checkbox select and approve individual sources” mutation. Source documents and source-readiness generation drive this step. Keep that UI behavior labeled as a backend gap until a selection contract exists.

Backend AI architecture describes the generated project's scope. Do not add AIAE engineering agents to the Japan product diagram. Japan's no-RAG requirement must be present in approved inputs/enforced generation; hiding a node in the frontend does not change the architecture artifact.

### 6.7 Prototype preview

Load list/bundle with `/prototypes` and `/prototypes/{artifact_id}`. The bundle includes inventory `plan`, optional connected `application.html`, legacy `screens` and exact `inputs`.

Use the protected `/prototypes/{artifact_id}/preview` HTML response in a sandboxed iframe:

```jsx
<iframe
  title="Generated application prototype"
  src={`${API}/systems/${systemId}/prototypes/${artifactId}/preview`}
  sandbox="allow-scripts allow-forms"
  referrerPolicy="no-referrer"
/>
```

Do not grant `allow-same-origin`, top navigation or platform credentials to generated HTML. The preview's CSP blocks model-generated network requests/native form navigation. It is an interactive simulation, not proof of deployed authentication or live enterprise integrations. Fullscreen/maximize is host UI state and should preserve iframe state where possible.

### 6.8 Synthetic Data: generate or upload/use existing

Generated: submit `start_synthetic_data`, follow its run, read `/synthetic-data/{artifact_id}`. Tables contain `entity_id`, ordered `columns`, positional `rows` and `record_count_rationale`. Display cells as text and calculate row count from `rows.length`.

Existing data: `POST /systems/{system_id}/synthetic-data/import`, multipart:

| Field | Meaning |
| --- | --- |
| `conversation_id` | Required UUID in the synthetic-data stage's valid project/version scope. A `chat` command with `stage_key:"synthetic_data"` can establish a thread when none exists. |
| `file` | One Excel, CSV or JSON file. |
| `files` | Repeated parts for up to 30 ER-table CSV files. |
| `entity_id` | Optional; identifies the table for a single CSV. |
| `save` | `false` by default: validate/preview only. Use `true` only after explicit user adoption. |

Combined limit: **20,000,000 bytes**. Expanded Excel validation also has bounds. Excel sheets must match approved ER entity IDs/names; JSON may contain an ER-table map or complete dataset contract. Multi-table CSV filenames identify the exact ER tables. Current formats are `.xlsx`, `.csv`, `.json`; do not advertise legacy `.xls` for this endpoint.

Preview returns raw `{dataset, validation, saved:false, origin:"uploaded", latency_ms}`. Render `validation.ok`, checks and row/field errors. Do not silently generate missing tables or repair values. Invalid saves return `409`.

A valid `save:true` returns `artifact_id`, `approval_ids`, `saved:true` and a **`run_id`**. Follow that run to adopt the uploaded dataset into its review gate; do not submit a competing generation command. Adoption is not model generation. Uploaded data still requires its prescribed review.

### 6.9 Implementation Plan

`/implementation-plans/{artifact_id}` returns `plan.title`, `summary`, `tasks`, `coverage`, `open_decisions`, plus inputs/obligations. Each task includes description, acceptance criteria, requirements, dependencies, tests, data references, UI intent, readiness/blockers and source criteria.

Render the detailed description and implementation guidance from the saved task; do not substitute generic task text. Task execution comes later. Planning is immutable through this API; changes use feedback and `revise_planning`, not local PATCHes.

## 7. Approvals, request changes and chat

### 7.1 Required reviewer roles

| Deliverable | Required roles |
| --- | --- |
| Understanding | `data_owner` |
| Context Package | `data_owner` |
| Requirements | `business_owner`, `technical_owner` |
| Mapping | `data_owner`, `business_owner` |
| Data flow / ER | `data_owner`, `technical_owner` |
| Architecture | `technical_owner`, `business_owner` |
| Test Cases | `qa_lead`, `business_owner` |
| Prototype / Implementation Plan | `business_owner`, `technical_owner` |
| Synthetic Dataset | `data_owner`, `qa_lead` |
| Build | `technical_owner`, `qa_lead` |
| Final regression | `qa_lead` |

Each decision applies to the current exact artifact and its source hashes. One person's click may satisfy one pending role; follow `remaining_roles` and refetched approvals. Do not infer aggregate approval from a single `approval_recorded` event. There is no browser-controlled `approved_by` field.

Example:

```json
{
  "action":"decide_requirements",
  "conversation_id":"<owning-conversation-uuid>",
  "artifact_id":"<current-baseline-uuid>",
  "decision":"approve"
}
```

### 7.2 Contextual request changes

One consistent review footer should offer Request changes and Approve. Opening Request changes should open a conversation panel with a visible context card: project, stage, artifact revision, section/task/test ID when relevant, and a link back.

For the actual mutation, send the stage's `decide_*` command with `decision:"request_changes"` and a nonempty `comment`. Include precise section/test references in the comment; arbitrary `target_id` fields are not supported.

```json
{
  "action":"decide_data_design",
  "conversation_id":"<owning-conversation-uuid>",
  "artifact_id":"<mapping-artifact-uuid>",
  "step":"mapping",
  "decision":"request_changes",
  "comment":"Mapping / Consent: retain the source opt-in timestamp and show the withdrawal precedence rule."
}
```

Wait for that command to finish, then submit `revise_data_design` with the same conversation and `step:"mapping"`. Other stages have matching `revise_*` actions. Revisions produce new immutable artifacts and fresh review state. Requesting changes does not itself regenerate an artifact or approve it.

For Context Package only, send `package_artifact_id`. For Data Design, send the correct `step`. Do not send the case artifact UUID to `decide_requirements`: Test Cases use `decide_test_cases`, even though their recorded event names overlap.

### 7.3 Advisory AI conversation

```json
{
  "action":"chat",
  "conversation_id":"<optional-thread-uuid>",
  "stage_key":"requirements",
  "view_key":"review",
  "message":"Explain the duplicate-lead acceptance criteria in REQ-001.",
  "artifact_ids":["<optional-selected-evidence-uuid>"]
}
```

Chat can establish a conversation if its ID is omitted. Its answer is advisory; it does not submit a formal approval, request changes or change the lifecycle. Rehydrate the actual owning generation conversation before a formal decision. Generic conversation creation/message-writing REST models exist in code, but current public routes expose conversation **reads**; use `chat` for AI interaction and `decide_*` for formal review.

### 7.4 Already-approved artifact found incorrect during QA

Two explicit routes exist:

- `POST /prototypes/{artifact_id}/reopen`
- `POST /builds/{artifact_id}/reopen`

Body: `{"comment":"<10–4000 characters of concrete QA feedback>"}`. These require Technical Owner/admin authority, the newest approved artifact and an allowed subsequent stage. Use the response's conversation/stage context to continue; do not invent reopen endpoints for other deliverables. Historical approvals remain evidence, not current authorization for the replacement artifact.

## 8. Build tasks, code browser and delivery

Revision-list routes for architectures, synthetic data, implementation plans,
prototypes, task builds, builds and final tests return the newest **50** items by
default. Pass `limit=1..100` to change the page size. To read older items, pass
`before=<artifact_id>` using the last item on the preceding page; an unknown or
out-of-scope cursor returns 404. Stop when the response contains fewer than `limit`
items. Artifact detail URLs remain valid for older revisions.

### 8.1 Build execution and task state

Submit `start_build` only after the approved plan/current inputs are ready. The worker coordinates task dependencies and bounded independent generation. The frontend must not schedule separate agent commands for every task.

Read `/build-tasks` for partial task candidates and `/builds` for full application candidates. Both return version/review metadata; inspect the typed bundle for actual results.

Useful `BuildBundle` fields:

| Field | UI use |
| --- | --- |
| `status` | `checks_passed` or `checks_failed` for this exact candidate. |
| `project.files[]` | Monaco file tree/content (`path`, `content`, `executable`). |
| `project.tasks[]` | Task-to-requirement/file linkage. |
| `checks[]` | Attempts, logs, exit status, timeouts, native test counts/reports, executed IDs. |
| `reviews[]`, `blocking_reason`, `diagnoses` | Review findings and actual blockers. |
| `task_execution` | Current task ID, active test IDs, completed tasks, pending future cases and prior artifact. |
| `task_results[]` | Completed task artifact/source hashes and delivery receipts (`merged` or local `not_requested`). |
| `coding_observations`, `generation_feedback`, `model_requests` | Optional detailed work/repair history. |
| `latency_ms`, `stage_timings_ms`, `invocation_latency_ms`, `resumed` | Measured progress/time and recovery context. |

Suggested display states:

- **Not started:** plan task has no active/evidenced execution.
- **In progress:** observed active task/run, or tests/delivery still running.
- **Completed:** that task's required acceptance and cumulative regression/reviews have passed, and delivery is satisfied under server policy.
- **Failed / blocked / cancelled:** preserve the reason; three positive task columns must not hide unsuccessful work.

Do not mark a task completed because files appeared, the model said “done,” `tests_run` is nonzero, or another task passed. Pending future cases are not failures but are not passes. A merged receipt and an executing task are separate states.

### 8.2 Monaco

Build the tree from actual `bundle.project.files[].path`; do not pretend to have folders/files absent from the bundle. Display `backend/`, `frontend/`, test/config/docs folders when generated. Keep source read-only unless a distinct supported editing workflow is used—there is no `PATCH /builds/.../file` API.

Use a stable model URI scoped by system/version/artifact/path, restore tabs/cursor where appropriate, and dispose old Monaco models on artifact/user change. Show the exact artifact revision/source hash in the host. Render source/log text inertly; never execute downloaded code in the AIAE page. Do not expose worker filesystem paths.

Downloads:

- `/builds/{artifact_id}/source.zip`: saved source plus build summary.
- `/builds/{artifact_id}/qa.zip`: frozen verification and diagnostics.
- `/builds/{artifact_id}/handover.zip`: governed complete pack after final approval.

These are bytes with Content-Disposition, not JSON. Use credentialed requests and show HTTP errors before treating a response as a ZIP. Browser downloads can use a same-site link; a fetch/Blob implementation works cross-origin with credentialed CORS. Revoke object URLs after use.

### 8.3 Delivery

- `GET /builds/{artifact_id}/delivery`: saved receipt.
- `POST /builds/{artifact_id}/delivery`: publish/reconcile the eligible candidate.
- `POST /build-tasks/{artifact_id}/delivery`: retry an eligible task's existing delivery.

The backend controls branches, tests, source hashes and merge eligibility. UI actions must not force pushes, bypass protections or treat a successful GitHub check event as approval. On blocked delivery, display the receipt/PR link and offer retry when appropriate; do not regenerate application code just because GitHub delivery is blocked.

## 9. Final tests, handover and preview

### 9.1 Final regression

After eligible Build approval/delivery the graph can start final regression automatically. Otherwise use `start_final_tests` after verifying the current source/delivery prerequisites. This runs the frozen acceptance baseline in a fresh execution environment; it is not another coding/repair command.

Read `/final-tests` and `/final-tests/{artifact_id}`. Render:

- `passed`, `passed_cases`, `failed_cases`, `skipped_cases`, `not_run_cases`.
- Individual `cases[]` with actual status and diagnostic detail, using the exact case IDs.
- `source_sha256`, `source_kind`, `merge_sha`, `build_artifact_id` and `latency_ms`.
- `check` evidence including native reports, execution identity and failures.
- `automated_pass_rate` separately from `business_accuracy`.

Use Passed, Failed, Skipped and Not run as separate filters/counts. Timeout/setup/infrastructure failures must remain visible even if no test assertion ran. `null` accuracy means **Not measured**. A failed final report remains readable and has no approval requests. Another final regression uses `start_final_tests`; there is no `revise_final_tests` action.

### 9.2 Handover

QA approves the **final-test artifact** with `decide_final_tests`. Handover URLs use the **build artifact** UUID. These are different IDs.

Manifest:

```text
GET /systems/{system_id}/builds/{build_artifact_id}/handover-preview
```

```json
{"files":[{"path":"<actual-archive-entry>","bytes":1234}]}
```

Entry:

```text
GET /systems/{system_id}/builds/{build_artifact_id}/handover-preview?path=<URL-encoded-exact-manifest-path>
```

UTF-8 result: `{path, encoding:"utf-8", content}`. Binary result: `{path, encoding:"base64", media_type, content}`. Entries over **2,000,000 bytes** require archive download. Use `URLSearchParams`; arbitrary filesystem paths are unsupported.

Render code/Markdown/text inertly or with sanitization; HTML previews need an isolated sandbox, never direct injection into the platform DOM. ZIP export uses the same approval boundary as preview.

The pack includes source, tests/evidence, available lifecycle documents, prototype, metrics and the business UAT sheet. Original source documents/Understanding depend on valid Context lineage. List the actual manifest rather than hardcoding expected filenames. Business UAT remains unexecuted until a human records results; no current public endpoint records completed business UAT results or deploys the package.

## 10. GitHub connection

All project GitHub APIs return the standard envelope. Choose the operator-enabled mode from `GET /systems/{system_id}/github` (`pat_enabled`, `app_enabled`, `enabled`, connection metadata). These are server flags, not editable local UI toggles.

### 10.1 PAT flow

Requires server `GITHUB_PAT_ENABLED=true` and a separate `GITHUB_TOKEN_ENCRYPTION_KEY` supplied through secret configuration.

```json
{
  "repository_full_name":"organisation/repository",
  "token":"<entered-pat>",
  "base_branch":"development"
}
```

Submit to `POST /systems/{system_id}/github/pat`. Send the PAT only to that endpoint over the authenticated connection. Clear its form field afterward; never retain it in browser storage, analytics, messages or logs. The backend stores an encrypted reference and returns metadata, not the PAT.

### 10.2 GitHub App flow

1. `POST /github/connect`: retain `flow_id`; navigate to `authorization_url` in the initiating browser.
2. GitHub installation/authorization redirects through the backend's `/integrations/github/setup` and `/callback`.
3. With `GITHUB_FRONTEND_RETURN_URL`, the backend redirects with `?github_flow=<opaque-uuid>`; recover the project/flow association retained before leaving AIAE.
4. Check `GET /github/flows/{flow_id}`. Stages include `install`, `authorize`, `verified`, `complete`, `expired`.
5. Submit `POST /github/complete` with `{flow_id}` as the original AIAE user/browser. Polling alone does not complete authorization.
6. Load `GET /github/repositories`; bind an allowed repository via `PUT /github/repository` with `{repository_id,base_branch:"development"}`.
7. Reload connection status. `DELETE /github` disconnects this project, not the shared App installation.

GitHub App setup requires an operator-created App, callback URL, private-key reference, client credentials and webhook secret; see [github-integration.md](github-integration.md). The connection-time repository bind requires an existing `development` branch. Delivery contains separate branch-reconciliation behavior; do not promise that the connection picker creates branches.

Expired/cancelled flows need a new Connect operation. Original initiating cookies/current user are required. A `verification_required` connection needs revalidation; repository grants must not expand silently.

### 10.3 Webhooks are server-to-server

`POST /integrations/github/webhook` receives GitHub's raw payload with `X-Hub-Signature-256`, `X-GitHub-Delivery`, `X-GitHub-Event`. The frontend does not generate signatures, submit fake receipts or require the webhook secret. There is no public webhook-receipt listing endpoint.

## 11. Telemetry

`GET /systems/{system_id}/workflow-metrics` returns a raw object:

| Field | Meaning |
| --- | --- |
| `system_id`, `system_version_id` | Exact project/version scope. |
| `stages` | Per-stage request/failure counts, model/step latency, revisions, request changes, review coverage and accuracy metadata. |
| `observations` | Individual stage/step logical requests with status, timing, prompt/model and available token/review measurements. |
| `reviews` | Artifact, stage, required role, decision status and decision time. |
| `executions` | Execution IDs, run types, agent/step, status, timing and output artifact. |
| `runs` | Durable run IDs, actions, status, worker attempts and wall-clock duration. |
| `quality_note` | Explanation of measurement limits. |

Display stage latency, attempts, model requests and human request changes as distinct quantities. Summed model-call latency can overlap during parallel work; it is not total elapsed time. Logical requests are not provider-internal transport retries. `accuracy:null` with `accuracy_basis:"not_measured"` must remain Not measured; review coverage or test pass rate must not be relabeled accuracy.

Metrics are not an authorization shortcut or a global cross-project dashboard endpoint. Use modest polling while visible/running and stop on terminal state/logout; query-cache invalidation on workflow observations is preferable to refetching large artifacts for every progress tick.

## 12. Optional existing-repository code-change pilot

This is separate from new-application `start_build`. Enable only if the operator configures `AIAE_CODE_PILOT_ENABLED`, repository/worktree roots and per-system repository allowlists; checks additionally require `AIAE_CODE_CHECKS_ENABLED` and a pre-provisioned `AIAE_CODE_CHECK_IMAGE`. The image must contain Python 3.14+ for the trusted controller plus the selected project's test tools. Checks run inside a disposable, networkless Docker container under the non-root worker UID, with an immutable image ID; unavailable Docker or image provisioning fails closed. The project is copied into disposable container storage, so check commands cannot modify the host worktree. Provision dependencies in the image before enabling checks.

Commands use **POST `agent-stream`**, not durable `agent-runs`:

| Action | Essential fields |
| --- | --- |
| `start_code` | `system_version_id`, `context_package_id`, `repository`, `intent`, `allowed_paths`; optional argv-array `check_commands`. |
| `decide_code_plan` | `run_id`, exact `plan_hash`, `decision` (`approve`, `request_changes`, `reject`), optional comment. |
| `build_code` | `run_id`. |
| `decide_code_review` | `run_id`, exact `diff_sha256`, decision, optional comment. |
| `pause_code`, `resume_code`, `cancel_code` | `run_id`. |

Read `/code-runs/{run_id}`, `/code-runs/{run_id}/review` and `/code-runs/{run_id}/events/stream?after=N`. The code-event stream polls for 30 seconds and supports replay cursors; normal EOF requires reconnect while the run is active. Code-run state is a separate enum/string contract from durable `AgentRunResponse.status`.

The review response exposes diff, changed paths, checks, assessments and limits. Use Monaco diff mode if desired. There is no unrestricted host filesystem editor/terminal API. Never turn a path supplied by a user into host execution or remove the backend's allowed-path and exact-hash checks.

## 13. Frontend structure and implementation sequence

Reuse the existing RTK Query, Axios, React Flow and Monaco dependencies. Suggested integration boundaries, not required new frameworks:

```text
src/app/api/                 shared credentialed transport and error mapping
src/features/auth/           login, /me restore, session expiry/logout
src/features/systems/        projects, versions, member assignments
src/features/sources/        categories, uploads, artifact content
src/features/workflows/      command submission, run state, events, reconnect
src/features/context/        questions, Understanding, package
src/features/requirements/   immutable baseline and review presentation
src/features/dataDesign/     mapping, flow, ER artifacts
src/features/design/         architecture + sandboxed prototype
src/features/syntheticData/  generation/import/validation/review
src/features/planning/       tasks and dependency presentation
src/features/build/          tasks, source browser, execution/delivery evidence
src/features/testing/        final case outcomes and diagnostics
src/features/handover/       manifest, preview, downloads
src/features/github/         PAT/App connection and delivery receipts
```

Recommended order:

1. Correct base URL/proxy, credentialed transport, envelopes/errors and session restore.
2. Project UUID routing, members/roles, versions and uploads.
3. Shared durable command runner and event handling before wiring individual stages.
4. Context through Requirements; prove approval and request-change/revision paths.
5. Data Design and architecture, including automatic continuations.
6. Test Cases, sandboxed Prototype, synthetic data and planning.
7. Real Build task state, Monaco and GitHub delivery.
8. Final regression, evidence filters, preview/export and telemetry.
9. Cross-tab/reload recovery, mobile/modal accessibility and integration acceptance checks.

Preserve entered feedback on transport failures. Put focus on the feedback field when requesting changes and return focus to its trigger on modal close. Use concise action state (“Approving…”, “Generating mapping…”, “Waiting for QA”) driven by actual commands. A loader must have a completion, review, cancellation or failure exit; avoid permanent optimistic spinners.

## 14. Integration acceptance checklist

These are tests for the real frontend/backend integration, not a claim that they have already passed.

- [ ] Login, reload restore, expiry and logout work without browser-stored JWTs.
- [ ] Anonymous and unauthorized users cannot read projects, artifacts, previews or streams.
- [ ] Project/version switching cannot leak cached data or apply an old run's event.
- [ ] Supported uploads use real categories and preserve server errors; rejected files are not shown as accepted.
- [ ] Context starts with real selected source UUIDs; all current question answers are submitted with valid mechanisms.
- [ ] Skip sends `not_sure:true`; the word “skip” does not contaminate generated business content.
- [ ] Understanding approval precedes Context Package generation.
- [ ] Every role-specific approval uses the owning conversation and exact newest artifact.
- [ ] Request changes shows its target and records formal feedback, then revision creates a new artifact.
- [ ] Automatic transitions do not cause duplicate start commands.
- [ ] Same-key retry reuses a command; changed-body same-key conflict is handled.
- [ ] Browser reload/network loss resumes through event replay without rerunning completed work.
- [ ] Waiting/completed/failed/cancelled runs stop their loaders and streams.
- [ ] Cancelling running work shows pending cancellation until server confirmation.
- [ ] Data flow, ER and architecture show actual saved diagrams, not copied demo diagrams.
- [ ] Prototype HTML cannot read parent cookies/storage or call enterprise APIs.
- [ ] Synthetic Excel/CSV/JSON preview exposes exact schema/row errors; save follows returned review run.
- [ ] Task completion reflects acceptance/regression/review/delivery evidence; failed and pending cases stay distinct.
- [ ] Monaco displays exact saved source; its local editor state cannot masquerade as persisted edits.
- [ ] GitHub redirects and PAT forms never retain/expose credentials.
- [ ] Failed final reports remain readable and cannot be approved as passing.
- [ ] Final evidence separates passed/failed/skipped/not-run and identifies source/build hashes.
- [ ] Handover uses build artifact ID, respects final approval and safely previews the actual manifest.
- [ ] Metrics show attempts, requests and latency separately; unknown accuracy remains unknown.

Backend verification commands (use a separate disposable test database for integration work):

```sh
uv run python -m unittest discover -s tests -v
AIAE_RUN_CONTAINER_TESTS=1 uv run python -m unittest tests.test_build_runner tests.test_native_build_runner tests.test_coding_workspace tests.test_build_image_provisioning -v
AIAE_TEST_MIGRATIONS=1 uv run python -m unittest tests.test_schema_consolidation -v
```

The web compiler checks additionally require `AIAE_WEB_SMOKE_IMAGE` and `AIAE_WEB_SMOKE_FIXTURE`; see `tests/test_web_runtime_profiles.py` and the runtime-profile provisioning guide. Do not label skipped integration tests as passes.

## 15. Known gaps and troubleshooting

| Symptom / requested feature | Current explanation / required action |
| --- | --- |
| Run stays queued | Worker not running, misconfigured, busy or unable to claim; health alone cannot diagnose it. Inspect worker and run state. |
| “Preparing tasks” forever | Read run status/error and handle terminal/waiting states; verify Build enabled, approved inputs, runtime profile, Docker and delivery policy. |
| Login works but requests/iframe fail | Check exact hostname, CORS origin, credentials flag, cookie expiry and role assignment. |
| Approve rejected | Backend requires exact current evidence and reviewer authority. Refetch; do not force-enable the button as an authorization workaround. |
| Anyone can approve like static demo | Not the backend policy. Requires an explicit backend policy decision/change, not just frontend styling. |
| Project name/description editing | No persistence fields/routes in current System request models. Backend extension needed. |
| Fixed 5–6 selected-BRD questions | Not guaranteed by the current clarification prompt/API. Requires backend generation policy alignment. |
| Individual source checkbox approval | No matching standalone mutation; current source-readiness workflow differs from static demo. |
| Requirement/task manual CRUD | Not exposed as editable entity endpoints here. Generated artifacts are revised through workflows. |
| Global Approvals inbox | No global approvals listing route. Per-deliverable lists expose reviews; generic stages need conversation/events/metrics. A scalable inbox needs backend support. |
| Separate structured requirement/data diagram JSON endpoint | Not registered for those stages. Use stored artifact content, or add an agreed typed read API. |
| Edit code and save from Monaco | No generated-build file edit endpoint; optional code-change pilot is a separate governed workflow. |
| Business UAT completion/deployment/production monitoring | Pack contains UAT material, but corresponding complete public workflows are not established by the present routes. |
| Provider “MetIQ” label | Current implementation uses Gemini; do not represent an unconnected endpoint as live. |
| Missing next stage despite approval | Some approvals only advance lifecycle; submit its explicit `start_*` once after confirming previous run ended. |
| Fresh final regression blocked after Build | Check remote delivery receipt/current source pin, or explicit local operator policy; not a frontend stage toggle. |

Primary code references: `../core/v1/api/`, `../model/api/v1/`, `../core/v1/services/agents/workflow/events.py`, `../core/v1/services/agents/workflow/types.py`, `../core/v1/services/requirements/evidence_queries.py`, `../core/v1/services/agents/graph/`.

The remaining appendices inventory the actual registered HTTP operations, action fields and workflow event names. They describe current contracts; arbitrary application-specific fields are not implied.


## 16. Complete HTTP contract inventory

This inventory covers **71 registered HTTP operations** in the inspected application, including health and GitHub provider callbacks. Paths below are complete; do not prepend `/api/v1` twice. Swagger/OpenAPI UI routes are framework routes and are not part of this operation count.

All business routes require the AIAE session. Public exceptions: login/logout, health and the separately verified GitHub setup/callback/webhook ingress. No arbitrary DELETE or PATCH methods are implied.

| Method | Path | Request schema / format | Success response |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/login` | LoginRequest; application/json | 200 APIResponse_LoginResponse_ |
| POST | `/api/v1/auth/logout` | No body | 200 APIResponse_NoneType_ |
| GET | `/api/v1/auth/me` | No body | 200 APIResponse_CurrentUserResponse_ |
| GET | `/api/v1/workspace` | No body | 200 APIResponse_WorkspaceResponse_ |
| GET | `/api/v1/workspace/members` | No body | 200 APIResponse_Page_WorkspaceMemberResponse__ |
| POST | `/api/v1/workspace/members` | WorkspaceMemberCreateRequest; application/json | 201 APIResponse_WorkspaceMemberResponse_ |
| PATCH | `/api/v1/workspace/members/{assignment_id}` | WorkspaceMemberUpdateRequest; application/json | 200 APIResponse_WorkspaceMemberResponse_ |
| POST | `/api/v1/workspace/members/{assignment_id}/revoke` | No body | 200 APIResponse_WorkspaceMemberResponse_ |
| GET | `/api/v1/systems` | No body | 200 APIResponse_Page_SystemSummaryResponse__ |
| POST | `/api/v1/systems` | SystemCreateRequest; application/json | 201 APIResponse_SystemDetailResponse_ |
| GET | `/api/v1/systems/{system_id}` | No body | 200 APIResponse_SystemDetailResponse_ |
| PATCH | `/api/v1/systems/{system_id}` | SystemUpdateRequest; application/json | 200 APIResponse_SystemDetailResponse_ |
| GET | `/api/v1/systems/{system_id}/members` | No body | 200 APIResponse_list_SystemMemberResponse__ |
| POST | `/api/v1/systems/{system_id}/members` | SystemMemberCreateRequest; application/json | 201 APIResponse_SystemMemberResponse_ |
| GET | `/api/v1/systems/{system_id}/versions` | No body | 200 APIResponse_list_SystemVersionResponse__ |
| POST | `/api/v1/systems/{system_id}/versions` | SystemVersionCreateRequest; application/json | 201 APIResponse_SystemVersionResponse_ |
| POST | `/api/v1/systems/{system_id}/versions/{version_id}/activate` | No body | 200 APIResponse_SystemVersionResponse_ |
| GET | `/api/v1/systems/{system_id}/conversations` | No body | 200 APIResponse_Page_ConversationResponse__ |
| GET | `/api/v1/systems/{system_id}/conversations/{conversation_id}` | No body | 200 APIResponse_ConversationDetailResponse_ |
| POST | `/api/v1/systems/{system_id}/agent-stream` | discriminated command union (appendix 17); application/json | SSE `text/event-stream` (actual wire format) |
| POST | `/api/v1/systems/{system_id}/agent-runs` | discriminated command union (appendix 17); application/json | 202 AgentRunSubmissionResponse |
| GET | `/api/v1/systems/{system_id}/agent-runs/{run_id}` | No body | 200 AgentRunResponse |
| POST | `/api/v1/systems/{system_id}/agent-runs/{run_id}/cancel` | No body | 200 AgentRunResponse |
| GET | `/api/v1/systems/{system_id}/agent-runs/{run_id}/events` | No body | `200 array<AgentRunEventResponse>` |
| GET | `/api/v1/systems/{system_id}/agent-runs/{run_id}/events/stream` | No body | SSE `text/event-stream` (actual wire format) |
| GET | `/api/v1/systems/{system_id}/code-runs/{run_id}` | No body | 200 CodeRunResponse |
| GET | `/api/v1/systems/{system_id}/code-runs/{run_id}/review` | No body | 200 CodeReviewResponse |
| GET | `/api/v1/systems/{system_id}/code-runs/{run_id}/events/stream` | No body | SSE `text/event-stream` (actual wire format) |
| GET | `/api/v1/systems/{system_id}/workflow-metrics` | No body | 200 object |
| GET | `/api/v1/systems/{system_id}/architectures` | No body | `200 array<object>` |
| GET | `/api/v1/systems/{system_id}/architectures/{artifact_id}` | No body | 200 ArchitectureDesign |
| GET | `/api/v1/systems/{system_id}/synthetic-data` | No body | `200 array<object>` |
| GET | `/api/v1/systems/{system_id}/synthetic-data/{artifact_id}` | No body | 200 SyntheticDataset |
| POST | `/api/v1/systems/{system_id}/synthetic-data/import` | Body_upload_dataset_api_v1_systems__system_id__synthetic_data_import_post; multipart/form-data | 200 object |
| POST | `/api/v1/systems/{system_id}/builds/{artifact_id}/reopen` | ArtifactQAReopenRequest; application/json | 200 object |
| GET | `/api/v1/systems/{system_id}/final-tests` | No body | `200 array<object>` |
| GET | `/api/v1/systems/{system_id}/final-tests/{artifact_id}` | No body | 200 FinalTestReport |
| GET | `/api/v1/systems/{system_id}/builds/{artifact_id}/handover-preview` | No body | 200 object |
| GET | `/api/v1/systems/{system_id}/build-tasks` | No body | `200 array<object>` |
| GET | `/api/v1/systems/{system_id}/build-tasks/{artifact_id}` | No body | 200 BuildBundle |
| POST | `/api/v1/systems/{system_id}/build-tasks/{artifact_id}/delivery` | No body | 200 object |
| GET | `/api/v1/systems/{system_id}/builds/{artifact_id}/handover.zip` | No body | ZIP bytes `application/zip` |
| POST | `/api/v1/systems/{system_id}/builds/{artifact_id}/delivery` | No body | 200 object |
| GET | `/api/v1/systems/{system_id}/builds/{artifact_id}/delivery` | No body | 200 object |
| GET | `/api/v1/systems/{system_id}/builds` | No body | `200 array<object>` |
| GET | `/api/v1/systems/{system_id}/builds/{artifact_id}` | No body | 200 BuildBundle |
| GET | `/api/v1/systems/{system_id}/builds/{artifact_id}/source.zip` | No body | ZIP bytes `application/zip` |
| GET | `/api/v1/systems/{system_id}/builds/{artifact_id}/qa.zip` | No body | ZIP bytes `application/zip` |
| POST | `/api/v1/systems/{system_id}/prototypes/{artifact_id}/reopen` | ArtifactQAReopenRequest; application/json | 200 object |
| GET | `/api/v1/systems/{system_id}/prototypes` | No body | `200 array<object>` |
| GET | `/api/v1/systems/{system_id}/prototypes/{artifact_id}` | No body | 200 PrototypeBundle |
| GET | `/api/v1/systems/{system_id}/prototypes/{artifact_id}/preview` | No body | Sandboxed preview `text/html` |
| GET | `/api/v1/systems/{system_id}/implementation-plans` | No body | `200 array<object>` |
| GET | `/api/v1/systems/{system_id}/implementation-plans/{artifact_id}` | No body | 200 PlanningBundle |
| GET | `/api/v1/source-categories` | No body | 200 APIResponse_list_SourceCategoryResponse__ |
| GET | `/api/v1/systems/{system_id}/artifacts` | No body | 200 APIResponse_Page_ArtifactResponse__ |
| POST | `/api/v1/systems/{system_id}/artifacts` | Body_upload_artifact_api_v1_systems__system_id__artifacts_post; multipart/form-data | 201 APIResponse_ArtifactResponse_ |
| GET | `/api/v1/systems/{system_id}/artifacts/{artifact_id}/content` | No body | Streamed artifact bytes; stored media type |
| GET | `/api/v1/systems/{system_id}/artifacts/{artifact_id}` | No body | 200 APIResponse_ArtifactResponse_ |
| GET | `/api/v1/systems/{system_id}/github` | No body | 200 APIResponse_GitHubConnectionResponse_ |
| DELETE | `/api/v1/systems/{system_id}/github` | No body | 200 APIResponse_GitHubConnectionResponse_ |
| POST | `/api/v1/systems/{system_id}/github/connect` | No body | 200 APIResponse_GitHubConnectResponse_ |
| GET | `/api/v1/systems/{system_id}/github/flows/{flow_id}` | No body | 200 APIResponse_GitHubFlowResponse_ |
| POST | `/api/v1/systems/{system_id}/github/complete` | GitHubCompleteRequest; application/json | 200 APIResponse_GitHubConnectionResponse_ |
| GET | `/api/v1/systems/{system_id}/github/repositories` | No body | 200 APIResponse_list_GitHubRepositoryResponse__ |
| PUT | `/api/v1/systems/{system_id}/github/repository` | GitHubBindRequest; application/json | 200 APIResponse_GitHubConnectionResponse_ |
| POST | `/api/v1/systems/{system_id}/github/pat` | GitHubPATRequest; application/json | 200 APIResponse_GitHubConnectionResponse_ |
| GET | `/api/v1/integrations/github/setup` | No body | 303 redirect |
| GET | `/api/v1/integrations/github/callback` | No body | 303 redirect or JSON confirmation |
| POST | `/api/v1/integrations/github/webhook` | No body | 202 object |
| GET | `/health-check` | No body | `200 map<string, string>` |

### 16.1 Query/header parameters

Path UUIDs and other path fields appear in the URL inventory. The following are the actual non-path OpenAPI parameters. Multipart fields are in 16.2.

| Operation | Parameter | Location | Required | Type / constraints |
| --- | --- | --- | --- | --- |
| GET `/api/v1/workspace/members` | `limit` | query | No | integer; default 50; min 1; max 100 |
| GET `/api/v1/workspace/members` | `offset` | query | No | integer; default 0; min 0 |
| GET `/api/v1/systems` | `limit` | query | No | integer; default 50; min 1; max 100 |
| GET `/api/v1/systems` | `offset` | query | No | integer; default 0; min 0 |
| GET `/api/v1/systems/{system_id}/conversations` | `limit` | query | No | integer; default 50; min 1; max 100 |
| GET `/api/v1/systems/{system_id}/conversations` | `offset` | query | No | integer; default 0; min 0 |
| GET `/api/v1/systems/{system_id}/conversations/{conversation_id}` | `message_limit` | query | No | integer; default 50; min 1; max 100 |
| GET `/api/v1/systems/{system_id}/conversations/{conversation_id}` | `message_offset` | query | No | integer; default 0; min 0 |
| POST `/api/v1/systems/{system_id}/agent-runs` | `Idempotency-Key` | header | No | string / null; — |
| GET `/api/v1/systems/{system_id}/agent-runs/{run_id}/events` | `after` | query | No | integer; default 0; min 0 |
| GET `/api/v1/systems/{system_id}/agent-runs/{run_id}/events/stream` | `after` | query | No | integer; default 0; min 0 |
| GET `/api/v1/systems/{system_id}/code-runs/{run_id}/events/stream` | `after` | query | No | integer; default 0; min 0 |
| GET `/api/v1/systems/{system_id}/builds/{artifact_id}/handover-preview` | `path` | query | No | string / null; — |
| GET `/api/v1/systems/{system_id}/artifacts` | `limit` | query | No | integer; default 50; min 1; max 100 |
| GET `/api/v1/systems/{system_id}/artifacts` | `offset` | query | No | integer; default 0; min 0 |
| GET `/api/v1/integrations/github/setup` | `state` | query | Yes | string; min length 100; max length 256 |
| GET `/api/v1/integrations/github/setup` | `installation_id` | query | Yes | integer; greater than 0; less than 9223372036854775808 |
| GET `/api/v1/integrations/github/callback` | `state` | query | Yes | string; min length 100; max length 256 |
| GET `/api/v1/integrations/github/callback` | `code` | query | Yes | string; min length 1; max length 512 |
| POST `/api/v1/integrations/github/webhook` | `X-Hub-Signature-256` | header | No | string; default ""; max length 80 |
| POST `/api/v1/integrations/github/webhook` | `X-GitHub-Delivery` | header | No | uuid / null; — |
| POST `/api/v1/integrations/github/webhook` | `X-GitHub-Event` | header | No | string; default ""; min length 1; max length 50 |

The SSE `Last-Event-ID` request header is handled from `Request` and may not appear in the generated parameter list. Content-Type/Origin/cookie behavior is described in sections 3 and 5.

### 16.2 Non-command request bodies

These field tables are extracted from the actual request schemas. Cross-field/business validation still applies; empty PATCH bodies, invalid transitions and mixed login identifiers can be rejected even where every field is individually optional.

#### ArtifactQAReopenRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `comment` | Yes | string | min length 10; max length 4000 |

#### Body_upload_artifact_api_v1_systems__system_id__artifacts_post

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `file` | Yes | string | — |
| `source_category_key` | Yes | string | — |
| `system_version_id` | No | uuid / null | — |
| `origin_message_id` | No | uuid / null | — |
| `classification` | No | ArtifactClassification | default "internal" |

#### Body_upload_dataset_api_v1_systems__system_id__synthetic_data_import_post

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `conversation_id` | Yes | uuid | — |
| `file` | No | string / null | — |
| `files` | No | `array<string> / null` | — |
| `entity_id` | No | string / null | — |
| `save` | No | boolean | default false |

#### GitHubBindRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `repository_id` | Yes | integer | greater than 0.0; less than 9.223372036854776e+18 |
| `base_branch` | No | "development" | default "development" |

#### GitHubCompleteRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `flow_id` | Yes | uuid | — |

#### GitHubPATRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `token` | Yes | password | min length 20; max length 512; write-only |
| `repository_full_name` | Yes | string | max length 255; pattern ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ |
| `base_branch` | No | "development" | default "development" |

#### LoginRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `email` | No | email / null | max length 254 |
| `username` | No | string / null | min length 3; max length 64; pattern ^[A-Za-z0-9][A-Za-z0-9._-]*$ |
| `password` | Yes | password | min length 1; max length 128; write-only |

#### SystemCreateRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `system_key` | Yes | string | min length 2; max length 80; pattern ^[a-z0-9][a-z0-9-]*$ |
| `market_code` | Yes | string | min length 2; max length 16 |
| `lifecycle_template_key` | Yes | string | min length 1; max length 60 |
| `owners` | No | `array<SystemOwnerInput>` | max items 20 |

#### SystemMemberCreateRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `user_id` | Yes | uuid | — |
| `role_key` | Yes | RoleKey | — |
| `is_primary` | No | boolean | default false |

#### SystemUpdateRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `status` | No | SystemStatus / null | — |
| `current_stage` | No | LifecycleStage / null | — |

#### SystemVersionCreateRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `based_on_id` | No | uuid / null | — |

#### WorkspaceMemberCreateRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `tenant_id` | Yes | string | min length 1; max length 64 |
| `object_id` | Yes | string | min length 1; max length 64 |
| `email` | Yes | email | — |
| `role_key` | Yes | RoleKey | — |
| `is_primary` | No | boolean | default false |

#### WorkspaceMemberUpdateRequest

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `role_key` | No | RoleKey / null | — |
| `is_primary` | No | boolean / null | — |
| `status` | No | AssignmentStatus / null | — |

#### SystemOwnerInput

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `user_id` | Yes | uuid | — |
| `role_key` | Yes | RoleKey | — |
| `is_primary` | No | boolean | default false |

## 17. Complete workflow command field reference

Commands use discriminator `action`. Fields are case-sensitive snake_case; extra keys are forbidden. A field can be required but nullable; `uuid / null` differs from omitting a required field. Server-side stage, evidence and authorization rules are additional to these schemas.

### 17.1 Durable lifecycle commands

#### `start_architecture` — StartArchitectureAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_architecture" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | — |

#### `revise_architecture` — ReviseArchitectureAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_architecture" | — |
| `conversation_id` | Yes | uuid | — |

#### `decide_architecture` — DecideArchitectureAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_architecture" | — |
| `conversation_id` | Yes | uuid | — |

#### `start_synthetic_data` — StartSyntheticDataAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_synthetic_data" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | — |

#### `revise_synthetic_data` — ReviseSyntheticDataAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_synthetic_data" | — |
| `conversation_id` | Yes | uuid | — |

#### `decide_synthetic_data` — DecideSyntheticDataAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_synthetic_data" | — |
| `conversation_id` | Yes | uuid | — |

#### `start_final_tests` — StartFinalTestsAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_final_tests" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | — |

#### `decide_final_tests` — DecideFinalTestsAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_final_tests" | — |
| `conversation_id` | Yes | uuid | — |

#### `decide_understanding` — DecideUnderstandingAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_understanding" | — |
| `conversation_id` | Yes | uuid | — |

#### `revise_understanding` — ReviseUnderstandingAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_understanding" | — |
| `conversation_id` | Yes | uuid | — |

#### `start_context` — StartContextAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_ids` | No | `array<uuid> / null` | — |
| `action` | Yes | "start_context" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | min length 1; max length 40 |

#### `submit_answers` — SubmitAnswersAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `question_batch_id` | Yes | uuid | — |
| `answers` | Yes | `array<ClarificationAnswerItem>` | — |
| `action` | Yes | "submit_answers" | — |
| `conversation_id` | Yes | uuid | — |

#### `decide_context_package` — DecideContextPackageAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `package_artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_context_package" | — |
| `conversation_id` | Yes | uuid | — |

#### `revise_context_package` — ReviseContextPackageAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_ids` | No | `array<uuid> / null` | — |
| `action` | Yes | "revise_context_package" | — |
| `conversation_id` | Yes | uuid | — |

#### `retry_current_step` — RetryCurrentStepAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "retry_current_step" | — |
| `conversation_id` | Yes | uuid | — |

#### `chat` — ChatAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_ids` | No | `array<uuid> / null` | — |
| `action` | Yes | "chat" | — |
| `conversation_id` | No | uuid / null | — |
| `stage_key` | No | LifecycleStage / null | — |
| `view_key` | No | string / null | min length 1; max length 40 |
| `message` | Yes | string | min length 1; max length 10000 |

#### `start_test_cases` — StartTestCasesAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_test_cases" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | — |

#### `start_requirements` — StartRequirementsAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_requirements" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | min length 1; max length 40 |

#### `decide_requirements` — DecideRequirementsAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_requirements" | — |
| `conversation_id` | Yes | uuid | — |

#### `decide_test_cases` — DecideTestCasesAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_test_cases" | — |
| `conversation_id` | Yes | uuid | — |

#### `revise_requirements` — ReviseRequirementsAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_requirements" | — |
| `conversation_id` | Yes | uuid | — |

#### `revise_test_cases` — ReviseTestCasesAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_test_cases" | — |
| `conversation_id` | Yes | uuid | — |

#### `start_data_design` — StartDataDesignAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_data_design" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | min length 1; max length 40 |

#### `decide_data_design` — DecideDataDesignAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `step` | Yes | DataDesignStep | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_data_design" | — |
| `conversation_id` | Yes | uuid | — |

#### `revise_data_design` — ReviseDataDesignAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_data_design" | — |
| `conversation_id` | Yes | uuid | — |
| `step` | Yes | DataDesignStep | — |

#### `start_build` — StartBuildAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_build" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string | default "build"; min length 1; max length 80 |
| `comment` | No | string / null | min length 1; max length 10000 |

#### `decide_build` — DecideBuildAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_build" | — |
| `conversation_id` | Yes | uuid | — |

#### `revise_build` — ReviseBuildAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_build" | — |
| `conversation_id` | Yes | uuid | — |
| `comment` | No | string / null | min length 1; max length 10000 |

#### `start_planning` — StartPlanningAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_planning" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | default "planning"; min length 1; max length 40 |

#### `decide_planning` — DecidePlanningAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_planning" | — |
| `conversation_id` | Yes | uuid | — |

#### `revise_planning` — RevisePlanningAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_planning" | — |
| `conversation_id` | Yes | uuid | — |

#### `start_prototype` — StartPrototypeAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "start_prototype" | — |
| `conversation_id` | No | uuid / null | — |
| `view_key` | No | string / null | default "prototype"; min length 1; max length 40 |

#### `decide_prototype` — DecidePrototypeAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `artifact_id` | Yes | uuid | — |
| `decision` | Yes | ContextDecision | — |
| `comment` | No | string / null | min length 1; max length 10000 |
| `action` | Yes | "decide_prototype" | — |
| `conversation_id` | Yes | uuid | — |

#### `revise_prototype` — RevisePrototypeAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "revise_prototype" | — |
| `conversation_id` | Yes | uuid | — |

#### Nested ClarificationAnswerItem

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `question_id` | Yes | uuid | — |
| `selected_answers` | No | `array<string>` | max items 7 |
| `custom_answer` | No | string / null | min length 1; max length 10000 |
| `not_sure` | No | boolean | default false |
| `artifact_ids` | No | `array<uuid>` | — |

### 17.2 Additional synchronous code-pilot commands

Only these extra actions are restricted to `agent-stream`; they are excluded from the durable submission union.

#### `start_code` — StartCodeAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `system_version_id` | Yes | uuid | — |
| `context_package_id` | Yes | uuid | — |
| `repository` | Yes | string | min length 1; max length 300 |
| `intent` | Yes | string | min length 10; max length 8000 |
| `allowed_paths` | Yes | `array<string>` | min items 1; max items 30 |
| `check_commands` | No | `array<array<string>>` | max items 8 |
| `action` | Yes | "start_code" | — |

#### `build_code` — BuildCodeAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "build_code" | — |
| `run_id` | Yes | uuid | — |

#### `decide_code_plan` — DecideCodePlanAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `decision` | Yes | "approve", "request_changes", "reject" | — |
| `plan_hash` | Yes | string | pattern ^[0-9a-f]{64}$ |
| `comment` | No | string / null | max length 2000 |
| `action` | Yes | "decide_code_plan" | — |
| `run_id` | Yes | uuid | — |

#### `decide_code_review` — DecideCodeReviewAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `decision` | Yes | "approve", "request_changes", "reject" | — |
| `diff_sha256` | Yes | string | pattern ^[0-9a-f]{64}$ |
| `comment` | No | string / null | max length 2000 |
| `action` | Yes | "decide_code_review" | — |
| `run_id` | Yes | uuid | — |

#### `pause_code, resume_code, cancel_code` — CodeRunControlAction

| Field | Required | Type / allowed value | Constraints |
| --- | --- | --- | --- |
| `action` | Yes | "pause_code", "resume_code", "cancel_code" | — |
| `run_id` | Yes | uuid | — |

## 18. Complete event reference

There are three distinct event transports. Keep their response shapes separate:

| Transport | `data` shape | Cursor |
| --- | --- | --- |
| Durable agent-run SSE / JSON event page | `{sequence,event_type,payload,correlation_id,created_at}` | `sequence` and SSE `id` |
| POST `agent-stream` lifecycle/code command | Raw safe event fields | No durable frame ID |
| Code-run GET SSE | `CodeEventResponse` with sequence/type/payload | Code-run sequence and SSE `id` |

### 18.1 Lifecycle and durable-run names

Finite event names below are derived from the checked-in formatter mappings and queue/worker event names. Some names can appear on both transports; `agent_run_*` names are durable-worker events. Not every run emits every name.

```js

const WORKFLOW_EVENT_NAMES = [
  "agent_run_cancellation_requested",
  "agent_run_cancelled",
  "agent_run_completed",
  "agent_run_queued",
  "agent_run_recovered",
  "agent_run_started",
  "agent_run_waiting",
  "architecture_approval_recorded",
  "architecture_completed",
  "architecture_revision_requested",
  "architecture_revision_started",
  "architecture_started",
  "build_approval_recorded",
  "build_checks_failed",
  "build_completed",
  "build_revision_requested",
  "build_revision_started",
  "build_started",
  "chat_completed",
  "clarification_completed",
  "clarification_started",
  "code_plan_decided",
  "code_plan_proposed",
  "code_review_decided",
  "code_run_cancelled",
  "code_run_paused",
  "code_run_progress",
  "code_run_resumed",
  "code_run_started",
  "context_approval_recorded",
  "context_package_completed",
  "conversation_started",
  "data_design_approval_recorded",
  "data_design_revision_requested",
  "data_design_revision_started",
  "data_flow_completed",
  "data_mapping_completed",
  "data_model_completed",
  "data_sources_completed",
  "data_sources_started",
  "final_tests_approval_recorded",
  "final_tests_completed",
  "final_tests_revision_requested",
  "final_tests_started",
  "github_delivery_updated",
  "message_accepted",
  "planning_approval_recorded",
  "planning_completed",
  "planning_revision_requested",
  "planning_revision_started",
  "planning_started",
  "prototype_approval_recorded",
  "prototype_completed",
  "prototype_revision_requested",
  "prototype_revision_started",
  "prototype_started",
  "requirements_approval_recorded",
  "requirements_completed",
  "requirements_revision_requested",
  "requirements_revision_started",
  "requirements_started",
  "revision_completed",
  "revision_discussion",
  "revision_started",
  "synthetic_data_approval_recorded",
  "synthetic_data_completed",
  "synthetic_data_revision_requested",
  "synthetic_data_revision_started",
  "synthetic_data_started",
  "test_cases_completed",
  "test_cases_revision_started",
  "test_cases_started",
  "understanding_approval_recorded",
  "understanding_completed",
  "understanding_revision_requested",
  "understanding_revision_started",
  "understanding_started",
  "waiting_for_answers",
  "waiting_for_approval",
  "waiting_for_architecture_approval",
  "waiting_for_build_approval",
  "waiting_for_data_flow_approval",
  "waiting_for_data_mapping_approval",
  "waiting_for_data_model_approval",
  "waiting_for_data_sources",
  "waiting_for_final_tests_approval",
  "waiting_for_planning_approval",
  "waiting_for_prototype_approval",
  "waiting_for_requirements_approval",
  "waiting_for_synthetic_data_approval",
  "waiting_for_test_case_approval",
  "waiting_for_understanding_approval",
  "workflow_completed",
  "workflow_failed",
  "workflow_observation",
  "workflow_progress"
];

```

### 18.2 How to handle event families

| Event / family | Payload and action |
| --- | --- |
| `agent_run_queued`, `agent_run_started`, `agent_run_recovered` | Run/system IDs, status and message. Keep pending state; recovery is not new user work. |
| `agent_run_cancellation_requested` | Keep running state with cancellation requested until confirmed. |
| `agent_run_waiting`, `agent_run_completed`, `agent_run_cancelled` | Close the durable stream; fetch final run and relevant project/artifact state. |
| `workflow_failed` | Error code and identifiers. A transport failure may have fewer fields. Close/reconcile; preserve last good artifact. |
| `conversation_started`, `message_accepted` | Bind conversation/message UUIDs; refresh the appropriate conversation. |
| `workflow_progress` | `stage`, `step`, `status`, `message`; optional `current_document`, `documents_completed`, `documents_total`, `chunks_completed`, `chunks_total`. |
| `workflow_observation` | `observation` record plus available progress scope. Refresh telemetry, not every large artifact. |
| `*_started`, `*_revision_started` | Show the actual current generation/revision label. No synthetic percentage or pass status. |
| `clarification_completed` | `question_batch_id`; reload question messages. |
| `understanding_completed` | `understanding_artifact_id`; read document and await review. |
| `context_package_completed`, `revision_completed` | `context_package_artifact_id`, approval IDs where provided; read package. |
| `requirements_completed` | `requirement_baseline_artifact_id`; read baseline. |
| `test_cases_completed` | `test_case_baseline_artifact_id`; read cases. |
| `data_sources_completed`, `data_mapping_completed`, `data_flow_completed`, `data_model_completed` | `data_design_artifact_id`, `data_design_step`, approval IDs where present; reload stage artifact. |
| `architecture_completed`, `synthetic_data_completed`, `final_tests_completed` | Corresponding `architecture_artifact_id`, `synthetic_data_artifact_id`, `final_tests_artifact_id`; read typed bundle. |
| `planning_completed`, `prototype_completed`, `build_completed` | Corresponding `implementation_plan_artifact_id`, `prototype_artifact_id`, `build_artifact_id`. Completion is not approval/passing evidence. |
| `build_checks_failed` | Read candidate checks/blocking reason. Never mark Build complete. |
| `*_approval_recorded` | Approval ID and optional remaining roles; refetch authority and current project stage. |
| `*_revision_requested`, `revision_discussion` | Preserve the target and feedback; offer appropriate revise action. |
| `waiting_for_*` | Stop generation loader and show human-input/review state; durable worker subsequently records `agent_run_waiting`. |
| `github_delivery_updated` | `github_delivery_status`; fetch delivery receipt, including blocked states. |
| `workflow_completed` | Graph branch finished. This is not proof all stages finished and does not replace the durable terminal event. |
| `chat_completed` | Refresh returned message/conversation. It is not an approval. |

The test-case decision gate currently emits `requirements_approval_recorded` / `requirements_revision_requested` as shared names. Resolve its stage using the active command/conversation/artifact, not that event label alone.

### 18.3 Safe lifecycle payload fields

Formatter updates may include the following identifiers; fields are optional and event-specific, so never assume every event contains a full document:

```text
system_id, conversation_id
question_batch_id, understanding_artifact_id, context_package_artifact_id
requirement_baseline_artifact_id, test_case_baseline_artifact_id
data_design_artifact_id, data_design_step
architecture_artifact_id, synthetic_data_artifact_id
implementation_plan_artifact_id, prototype_artifact_id
build_artifact_id, final_tests_artifact_id, github_delivery_status
approval_id, approval_ids, remaining_roles
chat_message_id, message_id, error_code
```

Generated text/source code is read through artifacts/messages/bundles, not assembled from these identifier events.

### 18.4 Separate persisted code-run events

```js

const CODE_RUN_EVENT_NAMES = [
  "ApprovalRecorded",
  "BuildAssessed",
  "CheckFinished",
  "CodeReviewAssessed",
  "EditDeferred",
  "PatchApplied",
  "PlanProposed",
  "RepairRequired",
  "ReviewDecisionRecorded",
  "ReviewPackageReady",
  "RunCancelled",
  "RunPaused",
  "RunResumed",
  "RunStuck",
  "ScopeViolation",
  "WorkspaceReady"
];

```

These PascalCase persisted events differ from POST-stream wrappers such as `code_plan_proposed`, `code_plan_decided`, `code_run_started`, `code_run_progress`, `code_review_decided`, `code_run_paused`, `code_run_resumed`, `code_run_cancelled`. Re-read the code run/review on a transition; preserve exact plan/diff hashes for decisions.

## Contract maintenance

Regenerate or inspect `/openapi.json` whenever backend contracts change; compare its operation inventory and action discriminator mappings with these appendices. Event names are defined in formatter/worker code, not fully represented by OpenAPI. Verify those mappings when changing stream consumers. Examples use placeholders deliberately and do not contain live credentials.
