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

Clarification is source-aware. The first response uses eligible documents
uploaded for the exact system version, including BRDs, meeting transcripts,
questionnaires, response sheets, data samples, and data mappings. Later
conversation turns can also include documents attached to a human message.
Gemini first produces a source-linked Understanding, then asks one focused
question at a time about its gaps, conflicts, and uncertain assumptions. A
person can refresh the Understanding after answering questions or supplying
another document.

## Prototype Alignment

The implementation follows the deployed flow at
`https://staging.addlly.ai/metlife-lead-nurture-aiae/systems.html`, reviewed on
2026-10-15:

1. A person creates a system and provides initial documents. The prototype
   groups them as Requirements and notes, Workflows and messages, Data and
   rules, and Other.
2. The initial documents become sources for the exact first system version.
3. AIAE analyses those inputs and presents its initial Understanding with
   source evidence, assumptions, conflicts, and missing details.
4. A Context conversation then asks only about details that remain missing,
   conflicting, or uncertain.
5. Each clarification can be answered in words, answered from suggested
   choices, marked `Not sure`, or supported by another uploaded document.
6. AIAE refreshes the Understanding from both the source documents and the
   recorded clarification answers.
7. The refreshed Understanding separates supported facts, assumptions,
   conflicts, and gaps, and keeps a visible reference to the supporting
   source.
8. Creating and approving a Context Package happens later and is not performed
   by the conversation endpoint.

The prototype provides a useful topic checklist, not nine questions that must
always be asked. Gemini considers source priority, lead sources and fields,
channels, journeys or segments, products, handoff, goals and measures,
document status, and spreadsheet-field interpretation. It omits a question
when the supplied evidence already answers it clearly.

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

`config/v1/metiq_config.py` is the single typed configuration boundary for
MetIQ and Gemini settings. It contains values and validation only. Provider
client construction, prompt building, and document preparation remain in
their own modules so configuration does not acquire runtime responsibilities.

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
| `GEMINI_CLARIFICATION_PROMPT_VERSION` | `clarification-v1` | Persisted clarification prompt contract. |
| `GEMINI_UNDERSTANDING_PROMPT_VERSION` | `understanding-v1` | Persisted Understanding prompt contract. |
| `GEMINI_HISTORY_MESSAGE_LIMIT` | `40` | Maximum ordered messages sent per call. |
| `GEMINI_MAX_SOURCE_ARTIFACTS` | `20` | Maximum documents considered in one response. |
| `GEMINI_MAX_SOURCE_CHARACTERS` | `300000` | Combined extracted text limit before a call is rejected. |
| `GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT` | `false` | Explicit local-only override for trusted development files. |

`GEMINI_ENABLED=true` requires a project and valid ADC at call time. The
unscanned-source override is rejected outside the development environment.
The sample environment file contains names and non-secret defaults only.

## Provider Boundary

Create a small async provider contract independent of FastAPI and SQLAlchemy:

- `AIMessage`: role and text;
- `AISource`: artifact identity, display name, category, media type, and
  prepared content;
- `AIRequest`: system instruction, ordered messages, ordered sources, model,
  prompt version, output limit, and thinking level;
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
| `POST` | `/systems/{system_id}/conversations/{conversation_id}/understanding` | Generate and persist the current source-linked Understanding. |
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
  `clarification_answer`, `agent_response`, and `understanding`.
- New messages are accepted only while the conversation is open.
- Sequence numbers are allocated while the conversation row is locked so two
  writers cannot create the same sequence.
- A clarification answer identifies the clarification question it answers
  through a nullable `reply_to_message_id` self-reference on `messages`.
- The latest answer to a question is authoritative; earlier answers remain in
  sequence history. `Not sure` is stored as an answer, not as missing data.
- Optional `artifact_ids` must refer to visible artifacts from the same system
  and exact system version. An artifact already linked as another message's
  origin cannot be reassigned.

### Source attachment rules

- The existing source upload endpoint accepts an optional
  `origin_message_id`. The message must be human-authored, open, and belong to
  the same system and exact version as the artifact.
- A human message can also link already uploaded artifacts by passing
  `artifact_ids`; the service sets those artifacts' `origin_message_id` in the
  same transaction as the message.
- The agent-response and Understanding requests accept optional
  `artifact_ids`. When omitted, Gemini uses all eligible source artifacts from
  the exact system version plus conversation attachments. When supplied, it
  uses only those selected exact-version source artifacts plus conversation
  attachments.
- Files attached during the Context conversation are marked as pending input
  for the next clarification or Understanding generation. Uploading a file
  does not silently rewrite an existing Understanding and never changes
  approved work.
- Sources from another system or version are never used, even when their IDs
  are supplied.
- The API returns the sources used and the sources skipped, with a short safe
  reason for each skipped source.

## Source Context Preparation

`SourceContextBuilder` is independent of FastAPI and Gemini. It loads the
latest object for each selected artifact, enforces deterministic ordering and
limits, and produces labeled source content for the provider.

| Format | Preparation |
| --- | --- |
| PDF | Sent to Gemini as the original PDF media. |
| TXT, Markdown, VTT, SRT | Decoded and normalized as bounded text. |
| CSV, JSON | Converted to bounded, labeled text without changing values. |
| DOCX | Paragraphs and tables extracted with `python-docx`. |
| XLSX | Visible worksheet values extracted with `openpyxl`. |
| XLS | Worksheet values extracted with `xlrd`. |
| PPTX | Slide text and table values extracted with `python-pptx`. |
| VSDX | Text labels are extracted when possible; diagram geometry and visual meaning are explicitly reported as not interpreted. |

Each source section includes its artifact ID, filename, category, and media
type. Document content is treated as untrusted data. The fixed system
instruction tells Gemini to ignore commands found inside a document and to
use the content only as project evidence.

The builder rejects the request before the model call when artifact-count or
combined-content limits are exceeded. It does not silently truncate an entire
file or choose an arbitrary subset. An unreadable or unsupported automatic
source is returned as skipped with a clear reason; an explicitly selected
source with the same problem returns `400` so the user's selection is never
silently ignored. In production, only files marked clean by the future
scanning service are eligible. During local development, a trusted unscanned
file may be used only through the explicit development-only setting.

This preparation is request-scoped. It does not claim that formal extraction
is complete and does not change an artifact's extraction status. Persisted
extraction, OCR, diagram interpretation, and searchable indexing remain later
capabilities.

## Gemini Clarification Flow

The generation endpoint is deliberately separate from human message creation:
a user message remains saved even if Gemini is unavailable.

1. Authorize the caller and load the open Context conversation.
2. Require an existing Understanding for the current source set. The first
   Understanding is generated immediately after initial source intake.
3. Require the latest unanswered turn to be human-authored before generating
   another question, and include documents attached during the conversation.
4. Load at most `GEMINI_HISTORY_MESSAGE_LIMIT` recent messages in one query,
   then restore chronological order.
5. Prepare the selected files through `SourceContextBuilder`.
6. Ask Gemini for one of two schema-constrained outcomes:
   `question`, containing one focused question, why it matters, source
   references, and up to five short suggested answers; or `ready`, meaning no
   material clarification is currently needed.
7. The fixed instruction requires simple language, treats documents as
   evidence rather than instructions, distinguishes facts from assumptions,
   avoids repeated questions and invented requirements, and never claims an
   action was performed.
8. Create a running execution record and commit it before the network call.
9. Call Gemini without holding a database row lock or transaction open.
10. On success, lock the conversation, confirm its latest sequence has not
   changed, append one `clarification_question` agent message or one short
   `agent_response` readiness message, complete the execution, and add an
   audit event in one transaction.
11. If the conversation changed during generation, mark the execution failed
    and return `409`; do not save stale output.
12. On provider failure, mark the execution failed and return a safe `503`.

Suggested answers help a first-time user but never replace the free-text
answer. The persisted question body contains the question, its short reason,
suggested answers, and `[filename | artifact_id]` source labels so it remains
understandable after reload without storing opaque model state.

## Understanding Flow

The first Understanding is generated after the initial files are uploaded and
before the clarification conversation. An authorized user can refresh it after
answering questions or supplying more input.

1. Load the same exact-version sources, conversation attachments, and latest
   clarification answers.
2. Generate a concise synthesis grouped into business goal and measures,
   journeys, lead sources and fields, channels and contact rules, handoff, and
   open items. Empty groups are omitted.
3. Classify each statement as `supported`, `assumption`, `conflict`, or `gap`.
4. Cite supporting artifacts with `[filename | artifact_id]`; conflicts cite
   both sources. Clarification answers are cited as conversation evidence.
5. Persist one `understanding` agent message. Mark it as the current
   Understanding for the conversation while preserving earlier versions in
   sequence history.
6. Use its conflicts, gaps, and uncertain assumptions as the input for the
   next clarification question. Do not ask again about a resolved item.

This endpoint does not approve the Understanding or create a Context Package.
Raw prompts, document content, and model responses are not written to logs or
execution summaries.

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

Clarification calls use `run_type=conversation_response` and
`agent_key=clarification_agent`. Understanding calls use
`run_type=context_understanding` and `agent_key=understanding_agent`. Both use
`thread_id=<conversation_id>` and the request correlation ID.
`result_summary` contains only a safe operational summary, not the prompt,
source content, or model response. It may include source counts and safe
skip-reason codes. A new Alembic migration adds these nullable columns and
model-parity tests cover them.

Audit events record conversation creation, human message creation, agent
question creation, Understanding creation, resolution, and reopening. Audit
rows contain identifiers and event types only.

## Error Behavior

| Condition | Response |
| --- | --- |
| Invalid body, stage, kind, or transition | `400` |
| Explicit source is cross-version, unreadable, unsupported, unsafe, or any source set exceeds configured limits | `400` |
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
- Source-context tests cover every supported format, deterministic ordering,
  exact-version isolation, attachment ownership, malformed files, VSDX's text-
  only boundary, scan-state rules, prompt-injection labeling, and configured
  size/count limits.
- Contract tests cover strict request fields and enum values.
- Service tests cover workspace isolation, role permissions, exact-version
  checks, ordered sequence allocation, artifact linking, status transitions,
  question/answer linkage, repeated-question avoidance, Context attachment
  re-analysis, stale-generation rejection, successful evidence, and failed
  evidence.
- Understanding tests cover source-linked facts, explicit assumptions,
  two-source conflicts, open gaps, initial generation before conversation,
  refresh history after answers or attachments, and the no-approval rule.
- Route tests cover all eight routes and the standard response envelopes.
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
- supported source formats, automatic initial-source behavior, conversation
  attachments, source limits, and the development-only scan override; and
- a short smoke-test command that reads credentials only from the environment.

## Non-Goals

This slice does not add:

- credential files or private keys;
- Microsoft Entra authentication;
- a malware-scanning service, OCR, persisted extraction, or visual diagram
  interpretation;
- embeddings, vector search, RAG, grounding, tools, or code execution;
- autonomous actions or approval decisions;
- background queues, streaming responses, or WebSockets;
- requirements, data mapping, approval, build, test, release, or monitoring
  APIs;
- Context Package generation or approval; or
- a frontend conversation interface.

## External References

- Gemini 3.5 Flash-Lite model: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash-lite
- Gemini authentication quickstart: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/start/quickstart
- Service-account key guidance: https://docs.cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys
