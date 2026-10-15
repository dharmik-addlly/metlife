# AIAE Gemini Conversations Design

Date: 2026-10-15
Status: Proposed for implementation

## Purpose

Add the first governed conversational capability to the AIAE backend. An
authorized person can open a conversation against an exact system version,
record messages, ask AIAE for a clarification response, and resolve or reopen
the discussion. AIAE uses Google Gemini through an environment-authenticated
provider and preserves enough execution evidence to diagnose cost, latency,
and failures without storing credentials.

This slice is text-only. Uploaded files remain available through the source
APIs but are not sent to Gemini until malware scanning and extraction are
implemented.

## Current Foundation

The backend already provides:

- a fixed regional workspace and development identity;
- workspace and system role assignments;
- systems and exact system-version lineage;
- source category and governed artifact APIs;
- `conversations`, `messages`, `executions`, and `audit_events` tables; and
- shared API envelopes, domain errors, correlation IDs, and async database
  sessions.

The implementation extends these patterns rather than creating a second API
or authorization style.

## Model and Authentication

- Provider: Google Gemini through the official `google-genai` Python SDK.
- Model: `gemini-3.5-flash-lite`.
- API: stable `v1` GenerateContent API.
- Location: `global` by default.
- Thinking level: `LOW` by default for focused clarification work.
- Authentication: Google Application Default Credentials (ADC). Local
  development may use `gcloud auth application-default login` or a path in
  `GOOGLE_APPLICATION_CREDENTIALS` that points to a credential file outside
  the repository.
- Credentials, private keys, access tokens, and credential file contents must
  never be stored in Git, PostgreSQL, application logs, audit rows, prompts,
  or API responses.

The application starts when Gemini is disabled or unconfigured. Only the
explicit response-generation endpoint returns a safe `503` when the provider
is unavailable. There is no fabricated or rule-based AI fallback.

## Configuration

Add typed environment settings with these defaults:

| Setting | Default | Purpose |
| --- | --- | --- |
| `GEMINI_ENABLED` | `false` | Explicitly enables external model calls. |
| `GOOGLE_CLOUD_PROJECT` | none | Google Cloud project used by the provider. |
| `GOOGLE_CLOUD_LOCATION` | `global` | Gemini processing location. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model identifier. |
| `GEMINI_TIMEOUT_SECONDS` | `30` | End-to-end provider timeout. |
| `GEMINI_MAX_OUTPUT_TOKENS` | `1024` | Response limit. |
| `GEMINI_THINKING_LEVEL` | `low` | Reasoning level. |
| `GEMINI_PROMPT_VERSION` | `clarification-v1` | Persisted prompt contract version. |
| `GEMINI_HISTORY_MESSAGE_LIMIT` | `40` | Maximum ordered messages sent per call. |

`GEMINI_ENABLED=true` requires a project and valid ADC at call time. The
sample environment file contains names and non-secret defaults only.

## Provider Boundary

Create a small async provider contract independent of FastAPI and SQLAlchemy:

- `AIMessage`: role and text;
- `AIRequest`: system instruction, ordered messages, model, prompt version,
  output limit, and thinking level;
- `AIResult`: response text, provider/model identity, token counts, latency,
  and response hash; and
- `AIProvider.generate(request) -> AIResult`.

`GeminiProvider` owns SDK translation, timeout handling, response validation,
and safe exception mapping. Services depend on the provider contract. Tests
use a deterministic fake provider and never call Google.

The provider must reject an empty response. It must not log prompt or response
text. Authentication failures, quota failures, timeouts, and malformed model
responses map to one safe provider-unavailable domain error while preserving
an internal error code in execution evidence.

## Conversation API

All routes use the existing `/api/v1` prefix and standard `APIResponse` and
`Page` envelopes.

| Method | Route | Purpose |
| --- | --- | --- |
| `POST` | `/systems/{system_id}/versions/{version_id}/conversations` | Open a conversation for one lifecycle stage. |
| `GET` | `/systems/{system_id}/versions/{version_id}/conversations` | List visible conversations with pagination. |
| `GET` | `/systems/{system_id}/conversations/{conversation_id}` | Read one conversation. |
| `POST` | `/systems/{system_id}/conversations/{conversation_id}/messages` | Save a human message and optional source links. |
| `GET` | `/systems/{system_id}/conversations/{conversation_id}/messages` | List messages in sequence order. |
| `POST` | `/systems/{system_id}/conversations/{conversation_id}/agent-response` | Generate and persist one Gemini response. |
| `PATCH` | `/systems/{system_id}/conversations/{conversation_id}/status` | Resolve or reopen the conversation. |

### Conversation rules

- A conversation belongs to one system and one exact version from that
  system.
- `stage_key` uses the existing `LifecycleStage` values.
- `view_key` is optional and limited to 40 characters.
- New conversations start as `open`.
- Allowed status transitions are `open -> resolved` and
  `resolved -> open`.
- Resolving requires a non-empty resolution summary. Reopening clears the
  previous summary and resolution timestamp.
- Lists are newest first. Messages are oldest first by `sequence_no`.

### Message rules

- Human message bodies contain 1 to 10,000 non-whitespace characters.
- Human messages use sender type `user`; Gemini messages use sender type
  `agent` and have no `sender_id`.
- Supported message kinds are `comment`, `clarification_question`,
  `clarification_answer`, and `agent_response`.
- New messages are accepted only while the conversation is open.
- Sequence numbers are allocated while the conversation row is locked so two
  writers cannot create the same sequence.
- Optional `artifact_ids` must refer to visible artifacts from the same system
  and exact system version. An artifact already linked as another message's
  origin cannot be reassigned.

## Gemini Clarification Flow

The generation endpoint is deliberately separate from human message creation:
a user message remains saved even if Gemini is unavailable.

1. Authorize the caller and load the open conversation.
2. Require the latest message to be a human message. This prevents duplicate
   model turns and satisfies Gemini's conversation rule.
3. Load at most `GEMINI_HISTORY_MESSAGE_LIMIT` recent messages in one query,
   then restore chronological order.
4. Build a fixed system instruction that tells AIAE to use simple language,
   distinguish facts from assumptions, ask focused clarification questions,
   avoid invented requirements, and never claim that an action was performed.
5. Create a running execution record and commit it before the network call.
6. Call Gemini without holding a database row lock or transaction open.
7. On success, lock the conversation, confirm the latest message has not
   changed, append one agent message, complete the execution, and add an audit
   event in one transaction.
8. If the conversation changed during generation, mark the execution failed
   and return `409`; do not save a stale agent answer.
9. On provider failure, mark the execution failed and return a safe `503`.

No uploaded document bytes or extracted document text are included in this
flow. The prompt contains only the stage, the conversation's ordered text
messages, and a stable instruction. Raw prompt and response content are not
written to logs or execution summaries.

## Authorization

- Workspace administrators and active system members can create, list, read,
  and contribute messages to conversations they can see.
- Workspace administrators and active system members with business owner,
  data owner, or technical owner roles can resolve or reopen conversations.
- Reviewer and operations owner roles are read/contribute only for status
  management.
- Hidden and missing systems, versions, conversations, and artifacts return
  the same `404` behavior to avoid existence disclosure.
- Every query is scoped to the principal's fixed workspace and the route's
  system.

## Execution Evidence

Extend the nullable execution metadata rather than add another invocation
table:

- `provider_key`;
- `model_name`;
- `prompt_version`;
- `input_token_count`;
- `output_token_count`;
- `latency_ms`; and
- `error_code`.

Conversation calls use `run_type=conversation_response`,
`agent_key=clarification_agent`, `thread_id=<conversation_id>`, and the request
correlation ID. `result_summary` contains only a safe operational summary, not
the prompt or model response. A new Alembic migration adds these nullable
columns and model-parity tests cover them.

Audit events record conversation creation, human message creation, agent
response creation, resolution, and reopening. Audit rows contain identifiers
and event types only.

## Error Behavior

| Condition | Response |
| --- | --- |
| Invalid body, stage, kind, or transition | `400` |
| Caller cannot see the scoped resource | `404` |
| Closed conversation receives a message | `409` |
| No new human turn or conversation changed during generation | `409` |
| Gemini disabled, unconfigured, timed out, rejected, or malformed | `503` |

Database failures roll back their transaction. Provider failures never remove
previously saved human messages. API errors use the existing response envelope
and request correlation ID.

## Testing

- Configuration tests prove defaults, validation, and that no credential value
  is required at import time.
- Provider tests use a fake SDK boundary to prove request translation, timeout,
  empty-response rejection, usage extraction, and safe errors.
- Contract tests cover strict request fields and enum values.
- Service tests cover workspace isolation, role permissions, exact-version
  checks, ordered sequence allocation, artifact linking, status transitions,
  stale-generation rejection, successful evidence, and failed evidence.
- Route tests cover all seven routes and the standard response envelopes.
- Query-count tests prevent N+1 behavior for conversation and message lists.
- The complete backend suite, Ruff, Alembic current/check, and the existing
  route-file 200-line limit run before integration.

A real Gemini smoke call is optional and runs only when safe ADC is present.
It is never part of automated tests.

## Documentation

Update the backend README with:

- the conversation endpoints;
- secure local ADC setup;
- the selected model and non-secret settings;
- the fact that file content is not yet sent to Gemini; and
- a short smoke-test command that reads credentials only from the environment.

## Non-Goals

This slice does not add:

- credential files or private keys;
- Microsoft Entra authentication;
- malware scanning or document extraction;
- document content in prompts;
- embeddings, vector search, RAG, grounding, tools, or code execution;
- autonomous actions or approval decisions;
- background queues, streaming responses, or WebSockets;
- requirements, data mapping, approval, build, test, release, or monitoring
  APIs; or
- a frontend conversation interface.

## External References

- Gemini 3.5 Flash-Lite model: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash-lite
- Gemini authentication quickstart: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/start/quickstart
- Service-account key guidance: https://docs.cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys
