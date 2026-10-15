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
Gemini produces the complete relevant clarification set together. The user
answers every required question or selects `Not sure`, then submits all answers
and continues to a source-linked Understanding. The final Context Package is
approved by a person before the Requirements stage unlocks.

A grounded side chat remains available throughout Context. It helps the user
understand uploaded files, missing information, conflicts, questions, and
approval ownership. It is advisory only: formal clarification answers still
come from the main form, and only the human approval flow can advance the
lifecycle.

## Prototype Alignment

The implementation follows the deployed flow at
`https://staging.addlly.ai/metlife-lead-nurture-aiae/systems.html`, reviewed on
2026-10-15:

1. A person creates a system and provides initial documents. The prototype
   groups them as Requirements and notes, Workflows and messages, Data and
   rules, and Other.
2. The initial documents become sources for the exact first system version.
3. AIAE analyses those inputs and generates all relevant clarification
   questions together.
4. Each clarification can be answered in words, answered from suggested
   choices, marked `Not sure`, or supported by another uploaded document.
5. The user submits the complete answer set and continues to Understanding.
6. The Understanding combines the source documents and recorded answers. It
   separates supported facts, assumptions, conflicts, and gaps, and keeps a
   visible reference to the supporting source.
7. The user can request changes or create the Context Package.
8. The Data Owner chooses `Approve` or `Request changes` for the exact Context
   Package version. Approval unlocks Requirements; a change request returns to
   the conversation and keeps Requirements locked.

At any Context substep, the side chat can answer questions such as what was
found in the files, which answers are still missing, why sources conflict, and
who must approve. It uses only the exact-version documents, recorded answers,
and current Understanding. A user may attach another document through chat;
that new evidence requires the current clarification set or Understanding to
be reviewed before the journey continues.

The prototype provides a useful topic checklist, not nine questions that must
always be asked. Gemini considers source priority, lead sources and fields,
channels, journeys or segments, products, handoff, goals and measures,
document status, and spreadsheet-field interpretation. It returns every
question still needed for this system in one ordered batch and omits topics
already answered clearly by the supplied evidence.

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
explicit Gemini-generation endpoints return a safe `503` when the provider is
unavailable. There is no fabricated or rule-based AI fallback.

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
| `GEMINI_MAX_OUTPUT_TOKENS` | `4096` | Response limit for a complete question set or governed document. |
| `GEMINI_THINKING_LEVEL` | `low` | Reasoning level. |
| `GEMINI_CLARIFICATION_PROMPT_VERSION` | `clarification-v1` | Persisted clarification prompt contract. |
| `GEMINI_CONTEXT_CHAT_PROMPT_VERSION` | `context-chat-v1` | Persisted grounded side-chat prompt contract. |
| `GEMINI_UNDERSTANDING_PROMPT_VERSION` | `understanding-v1` | Persisted Understanding prompt contract. |
| `GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION` | `context-package-v1` | Persisted Context Package prompt contract. |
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
- `AIRequest`: system instruction, ordered messages, ordered sources, response
  schema, model, prompt version, output limit, and thinking level;
- `AIResult`: validated structured output, provider/model identity, token
  counts, latency, and response hash; and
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
| `POST` | `/systems/{system_id}/conversations/{conversation_id}/responses` | Generate and persist one grounded side-chat response. |
| `POST` | `/systems/{system_id}/conversations/{conversation_id}/clarifications` | Generate and persist the complete clarification set. |
| `PUT` | `/systems/{system_id}/conversations/{conversation_id}/clarifications/answers` | Validate and save all clarification answers together. |
| `POST` | `/systems/{system_id}/conversations/{conversation_id}/understanding` | Generate and persist the current source-linked Understanding. |
| `POST` | `/systems/{system_id}/conversations/{conversation_id}/context-package` | Generate an immutable Context Package from the reviewed Understanding. |
| `POST` | `/systems/{system_id}/conversations/{conversation_id}/context-package/decision` | Approve the package or request changes. |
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
- Gemini-authored messages carry a nullable `generated_by_execution_id`
  foreign key. Human-authored messages leave it empty. This links each
  generated response to its input fingerprint without adding another table.
- Supported message kinds are `comment`, `clarification_question`,
  `clarification_answer`, `agent_response`, and `understanding`.
- New messages are accepted only while the conversation is open.
- Sequence numbers are allocated while the conversation row is locked so two
  writers cannot create the same sequence.
- A clarification answer identifies the clarification question it answers
  through a nullable `reply_to_message_id` self-reference on `messages`.
- Clarification question messages add nullable `question_batch_id`,
  `question_topic`, `question_reason`, `question_answer_mode`,
  `question_source_references_text`, `suggested_answers_text`, and `is_required`
  fields. The answer mode is one of `single_choice`, `multiple_choice`, or
  `free_text`. Source references and suggested answers are newline-delimited
  display values; they are not queried as document data and do not require
  another table or JSONB.
- Every generated set receives a new UUID `question_batch_id`, shared by all
  questions in that set. The generation response returns this ID so the page
  can display and submit one coherent set.
- The batch answer request identifies the latest `question_batch_id` and
  contains one record per current question. Every required question must
  contain a valid choice, free-text answer, linked document, or
  `not_sure=true`. The answer must match the question's answer mode. The
  complete batch is committed atomically.
- The Alembic migration adds the message self-reference and clarification
  columns as nullable fields so existing conversation history remains valid.
- Before using a question batch, Understanding, or Context Package, the
  service compares the producing execution's `input_hash` with a fresh
  fingerprint of the current exact-version inputs. A mismatch means the
  generated record is stale and must be refreshed.
- The latest answer to a question is authoritative; earlier answers remain in
  sequence history. `Not sure` is stored as an explicit answer, not as missing
  data.
- Optional `artifact_ids` must refer to visible artifacts from the same system
  and exact system version. An artifact already linked as another message's
  origin cannot be reassigned.

### Side-chat rules

- A side-chat response requires the latest unanswered message to be a
  human-authored `comment` in the same open Context conversation.
- It uses the exact-version sources, conversation attachments, formal answers,
  and current Understanding. It never reads another system or version.
- It answers in simple language and includes `[filename | artifact_id]`
  references for document-supported claims. When evidence is absent, it says
  that the information is not available instead of inventing an answer.
- It may explain a clarification question or suggest how to answer it, but it
  cannot create or update a formal clarification answer. The main form remains
  the only source of formal answers.
- It may explain the approval role and current status, but it cannot approve,
  request changes, close a conversation, or advance the lifecycle.
- Each call appends one `agent_response` message. The same input fingerprint
  and stale-write checks used by clarification generation apply.
- A document attached through chat becomes exact-version evidence. Any current
  question batch, Understanding, or unapproved Context Package derived without
  that document is marked stale and must be refreshed before continuation.

### Source attachment rules

- The existing source upload endpoint accepts an optional
  `origin_message_id`. The message must be human-authored, open, and belong to
  the same system and exact version as the artifact.
- A human message can also link already uploaded artifacts by passing
  `artifact_ids`; the service sets those artifacts' `origin_message_id` in the
  same transaction as the message.
- The clarification, Understanding, and Context Package requests accept optional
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
2. Load the exact-version initial sources and any Context conversation
   attachments.
3. Load at most `GEMINI_HISTORY_MESSAGE_LIMIT` recent messages in one query,
   then restore chronological order.
4. Prepare the selected files through `SourceContextBuilder`.
5. Ask Gemini for a schema-constrained `questions` list. Every item contains a
   stable topic key, one clear question, why it matters, whether it is
   required, source references, answer mode, and up to seven short suggested
   answers. The list may be empty when the sources are already complete.
6. The fixed instruction requires simple language, treats documents as
   evidence rather than instructions, distinguishes facts from assumptions,
   avoids duplicate or already-answered questions, and never invents market
   rules or claims an action was performed.
7. Hash the ordered source identities, current object hashes, and input message
   identities into `executions.input_hash`. Create the running execution record
   and commit it before the network call.
8. Call Gemini without holding a database row lock or transaction open.
9. On success, lock the conversation, confirm its latest sequence has not
   changed, and rebuild the input hash. If it still matches, create a new
   question batch UUID, append all `clarification_question` messages with that
   UUID in their returned order, complete the execution, and add one audit
   event in one transaction.
10. If the conversation changed during generation, mark the execution failed
    and return `409`; do not save stale output.
11. On provider failure, mark the execution failed and return a safe `503`.

Suggested answers help a first-time user but never replace free text. The API
returns the complete ordered set for one-page rendering. Answers save together
only when the full required set is valid. After a successful save, the next
action is `Continue to Understanding`. When Gemini returns no questions, the
API records an empty completed batch and enables that action immediately.

## Grounded Side-chat Flow

Side chat is separate from the governed form actions so assistance never
silently changes project records.

1. Save the human `comment` and any valid same-version attachments.
2. Load the bounded message history, exact-version evidence, latest formal
   answers, and current Understanding in deterministic order.
3. Create and commit a running execution with an input fingerprint.
4. Ask Gemini for one concise grounded response without holding a database
   transaction open.
5. Recheck the conversation sequence and input fingerprint, then append one
   `agent_response` message and complete the execution atomically.
6. If evidence is missing, state what is missing. If input changed while the
   model was running, reject the stale response with `409`.

## Understanding Flow

The Understanding is generated after the complete clarification answer set is
saved. An authorized user can refresh it after correcting answers or supplying
more input.

1. Load the same exact-version sources, conversation attachments, and latest
   clarification answers.
2. Generate a concise synthesis grouped into business goal and measures,
   journeys, lead sources and fields, channels and contact rules, handoff, and
   open items. Empty groups are omitted.
3. Classify each statement as `supported`, `assumption`, `conflict`, or `gap`.
4. Cite supporting artifacts with `[filename | artifact_id]`; conflicts cite
   both sources. Clarification answers are cited as conversation evidence.
5. Persist one `understanding` agent message and one immutable generated
   Understanding artifact. Mark it as current while preserving earlier
   versions in sequence history and artifact storage.
6. If the user requests changes or adds a document, generate a replacement
   clarification batch only for newly missing or changed topics, then create a
   new Understanding version after those answers are submitted.

Raw prompts, document content, and model responses are not written to logs or
execution summaries.

## Context Package and Approval

After the user reviews the Understanding, AIAE generates a concise Context
Package as a versioned Markdown artifact. It contains the agreed goal, scope,
journeys, sources and fields, channels, rules, handoff, measures, assumptions,
open items, and source register. The package is built only from the reviewed
Understanding, recorded answers, and exact-version evidence.

- Package generation creates a new immutable `artifact` and `artifact_object`;
  it never overwrites an earlier package.
- Generated Understanding and Context Package artifacts inherit the most
  restrictive classification among their inputs. They are stored as generated,
  clean, fully extracted Markdown because their bytes originate inside AIAE.
- One pending `context` approval is created for the exact system version and
  package artifact, with required role `data_owner`.
- Only an active Data Owner assignment for that system can decide the Context
  approval. Workspace administration by itself does not grant approval power.
- `Approve` records the named human approver, closes the Context conversation,
  and changes `systems.current_stage` from `context` to `requirements` in the
  same transaction.
- `Request changes` requires a comment, records the decision, keeps the stage
  at `context`, reopens the conversation, and preserves the rejected package.
- Gemini cannot approve, request changes, or advance the lifecycle.
- Only the newest Context Package for the working version can be decided.

## Authorization

- Workspace administrators and active system members can create, list, read,
  and contribute messages to conversations they can see.
- Workspace administrators and active system members with business owner,
  data owner, or technical owner roles can resolve or reopen conversations.
- Context Package decisions require an active Data Owner assignment for the
  same system and exact version.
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

Clarification calls use `run_type=context_clarification` and
`agent_key=clarification_agent`. Understanding calls use
`run_type=context_understanding` and `agent_key=understanding_agent`. Context
Package calls use `run_type=context_package` and `agent_key=discovery_agent`.
Side-chat calls use `run_type=context_chat` and `agent_key=clarification_agent`.
All use `thread_id=<conversation_id>` and the request correlation ID.
`result_summary` contains only a safe operational summary, not the prompt,
source content, or model response. It may include source counts and safe
skip-reason codes. A new Alembic migration adds these nullable columns and
model-parity tests cover them.

Audit events record conversation creation, human message creation, agent
question-batch creation, answer-batch submission, Understanding creation,
Context Package creation, Context approval decisions, resolution, and
reopening. Audit rows contain identifiers and event types only.

## Error Behavior

| Condition | Response |
| --- | --- |
| Invalid body, stage, kind, or transition | `400` |
| Explicit source is cross-version, unreadable, unsupported, unsafe, or any source set exceeds configured limits | `400` |
| Caller cannot see the scoped resource | `404` |
| Closed conversation receives a message | `409` |
| Side-chat response has no new unanswered human comment | `409` |
| Conversation messages or source evidence changed during generation | `409` |
| Answer request targets an older or unknown question batch | `409` |
| Answer batch omits a required question | `400` |
| Understanding requested before the current answer batch is complete | `409` |
| Package decision targets an older artifact or the wrong version | `409` |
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
  complete-batch generation, batch identity, answer-mode validation, atomic
  answer validation, question/answer linkage, repeated-question avoidance,
  Context attachment re-analysis, stale-generation and stale-answer-batch
  rejection, successful evidence, and failed evidence.
- Side-chat tests cover exact-version grounding, source references, missing
  evidence, attachment invalidation, no-form-mutation, no-approval authority,
  and stale-response rejection.
- Understanding tests cover source-linked facts, explicit assumptions,
  two-source conflicts, open gaps, generation after the complete answer set,
  and refresh history after corrected answers or attachments.
- Context Package tests cover immutable artifacts, exact-version approval,
  Data Owner authorization, request changes, and atomic stage advancement.
- Route tests cover all twelve routes and the standard response envelopes.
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
  APIs beyond the Context approval defined here; or
- a frontend conversation interface.

## External References

- Gemini 3.5 Flash-Lite model: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash-lite
- Gemini authentication quickstart: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/start/quickstart
- Service-account key guidance: https://docs.cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys
