# AIAE Gemini Conversations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the governed Context-stage backend in which Gemini asks all relevant clarification questions together, users save the complete answer set, side chat explains the evidence, Understanding and Context Package artifacts are generated, and a Data Owner decision controls advancement to Requirements.

**Architecture:** Extend the existing FastAPI, async SQLAlchemy, PostgreSQL, and artifact-storage patterns. Keep transport, orchestration, source preparation, Gemini translation, persistence, and approval logic in focused modules; all model calls occur outside database transactions and every generated result is protected by an exact-version input fingerprint. Formal answers and approvals remain separate from advisory side chat.

**Tech Stack:** Python 3.14.7, FastAPI, Pydantic v2, SQLAlchemy asyncio, PostgreSQL, Alembic, Google Gen AI SDK with Vertex AI and ADC, local artifact storage, `python-docx`, `openpyxl`, `xlrd`, `python-pptx`, `defusedxml`, Ruff, and `unittest`.

**Spec:** `docs/superpowers/specs/2026-10-15-aiae-gemini-conversations-design.md`

## Global Constraints

- Use `gemini-3.5-flash-lite`, Vertex AI, stable API `v1`, location `global`, thinking level `LOW`, and a 30-second timeout.
- Authentication is ADC only. Never commit, log, persist, prompt, or return credentials, private keys, access tokens, or credential-file contents.
- Keep every route module under 200 lines and import its router explicitly in `core/fastapi_blueprint.py`; package `__init__.py` files must not compose routers.
- All public functions and methods require complete type hints; API bodies use strict Pydantic models and existing `APIResponse` or `Page` envelopes.
- Scope every read and write to the principal's fixed workspace, route system, and exact system version; hidden and unauthorized resources use the existing non-disclosing `404` behavior.
- Use async database and provider operations. Prevent N+1 queries with joined or batched reads and prove list query counts in tests.
- Do not hold database transactions or row locks during Gemini calls or file parsing.
- Do not use JSONB for clarification data. Reuse `conversations`, `messages`, `executions`, `artifacts`, `artifact_objects`, `approvals`, and `audit_events`.
- Keep human form answers authoritative. Side chat may explain or suggest but must never mutate formal answers, approve work, or advance a lifecycle stage.
- Generate all currently relevant clarification questions in one batch. Save the submitted answer set atomically and require each required answer or explicit `Not sure`.
- A Data Owner decision on the newest exact-version Context Package is the only action in this slice that advances `systems.current_stage` from `context` to `requirements`.
- Automated tests use a deterministic fake provider. A real Gemini call is optional and must never run in the default suite.

## Review Focus

- Cross-system or cross-version artifact IDs must not leak existence or enter a prompt; Task 4 adds isolation tests for automatic and explicitly selected sources.
- A message, answer, or attachment arriving during generation must make the output stale; Tasks 5-8 add input-fingerprint mismatch tests that expect `409` and no persisted output.
- Missing, duplicate, stale-batch, or answer-mode-invalid clarification answers must roll back the whole submission; Task 5 adds atomicity tests.
- A generated object saved before a database failure must be deleted from storage; Tasks 7 and 8 add orphan-cleanup tests.
- Concurrent or repeated Context decisions must produce one final decision and one stage transition; Task 8 adds locked-row and repeated-decision tests.

---

### Task 1: Persistence, Enums, and API Contracts

**Files:**
- Create: `aiae_development/backend/alembic/versions/20261015_01_add_context_conversation_fields.py`
- Create: `aiae_development/backend/model/api/v1/conversation.py`
- Create: `aiae_development/backend/model/api/v1/context.py`
- Modify: `aiae_development/backend/model/database/v1/message.py`
- Modify: `aiae_development/backend/model/database/v1/execution.py`
- Modify: `aiae_development/backend/utils/v1/enum.py`
- Modify: `aiae_development/backend/utils/v1/constant.py`
- Modify: `aiae_development/backend/tests/test_database_models.py`
- Modify: `aiae_development/backend/tests/test_alembic_schema.py`
- Create: `aiae_development/backend/tests/test_conversation_contracts.py`

**Interfaces:**
- Produces enums `ConversationStatus`, `MessageSenderType`, `MessageKind`, `QuestionAnswerMode`, `ApprovalStatus`, and `ContextDecision`.
- Produces strict request/response models for all twelve routes, including `ConversationCreateRequest`, `MessageCreateRequest`, `ClarificationGenerateRequest`, `ClarificationAnswersRequest`, `UnderstandingGenerateRequest`, `ContextPackageGenerateRequest`, and `ContextPackageDecisionRequest`.
- Extends `Message` with `reply_to_message_id`, `generated_by_execution_id`, `question_batch_id`, `question_topic`, `question_reason`, `question_answer_mode`, `question_source_references_text`, `suggested_answers_text`, and `is_required`.
- Extends `Execution` with `provider_key`, `model_name`, `prompt_version`, `input_token_count`, `output_token_count`, `latency_ms`, and `error_code`.

**Required test names:** `test_message_context_columns_and_indexes`, `test_execution_provider_metadata_columns`, `test_context_contracts_forbid_unknown_fields`, `test_answer_contract_enforces_length_and_choice_limits`, and `test_request_changes_requires_comment`.

- [ ] **Step 1: Write failing schema and contract tests**

Add tests asserting exact new columns, foreign keys, indexes for conversation/reply/batch/execution lookup, nullable migration behavior, enum values, strict extra-field rejection, body length limits, at most seven suggested answers, and decision-comment validation.

- [ ] **Step 2: Run the focused tests and confirm they fail**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_database_models tests.test_alembic_schema tests.test_conversation_contracts -v`

Expected: FAIL because the new columns, enums, migration, and contracts do not exist.

- [ ] **Step 3: Implement the migration and model fields**

Use nullable columns for backward compatibility. Add named foreign keys to `messages.id` and `executions.id`, plus indexes `ix_messages_reply_to_message_id`, `ix_messages_generated_by_execution_id`, and `ix_messages_conversation_question_batch`.

- [ ] **Step 4: Implement strict Pydantic contracts and constants**

Define an answer item with `question_id: UUID`, `selected_answers: list[str]`, `custom_answer: str | None`, `not_sure: bool`, and `artifact_ids: list[UUID]`. Require exactly one valid answer mechanism after answer-mode-aware service validation. Keep imports explicit from concrete model modules instead of expanding `model/api/v1/__init__.py` into a routing or domain registry.

- [ ] **Step 5: Run focused tests and migration checks**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_database_models tests.test_alembic_schema tests.test_conversation_contracts -v && uv run alembic upgrade head && uv run alembic check`

Expected: all tests pass; migration reaches head; Alembic reports no new upgrade operations.

- [ ] **Step 6: Commit**

```bash
git add aiae_development/backend/alembic aiae_development/backend/model aiae_development/backend/utils aiae_development/backend/tests
git commit -m "feat: add context conversation contracts"
```

### Task 2: Gemini Configuration and Provider Boundary

**Files:**
- Create: `aiae_development/backend/core/v1/ai/__init__.py`
- Create: `aiae_development/backend/core/v1/ai/contracts.py`
- Create: `aiae_development/backend/core/v1/ai/schemas.py`
- Create: `aiae_development/backend/core/v1/ai/gemini_provider.py`
- Create: `aiae_development/backend/core/v1/ai/dependencies.py`
- Create: `aiae_development/backend/core/v1/ai/prompts.py`
- Modify: `aiae_development/backend/config/v1/metiq_config.py`
- Modify: `aiae_development/backend/utils/v1/errors.py`
- Modify: `aiae_development/backend/pyproject.toml`
- Modify: `aiae_development/backend/uv.lock`
- Modify: `aiae_development/backend/.env.sample`
- Create: `aiae_development/backend/tests/ai_fakes.py`
- Create: `aiae_development/backend/tests/test_metiq_config.py`
- Create: `aiae_development/backend/tests/test_gemini_provider.py`

**Interfaces:**
- Produces `AIMessage`, `AISource`, `AIRequest`, `AIResult`, and protocol `AIProvider.generate(request: AIRequest) -> AIResult` plus `aclose() -> None`.
- Produces Pydantic model-output schemas `ClarificationQuestionOutput`, `ClarificationBatchOutput`, `GroundedChatOutput`, `UnderstandingOutput`, and `ContextPackageOutput`.
- Produces `GeminiConfig` with every exact default from the spec and request-scoped FastAPI dependency `get_ai_provider() -> AsyncIterator[AIProvider]`.
- Produces fixed prompt builders `build_clarification_instruction()`, `build_context_chat_instruction()`, `build_understanding_instruction()`, and `build_context_package_instruction()`.

**Required test names:** `test_gemini_config_has_safe_defaults`, `test_unscanned_override_is_development_only`, `test_import_does_not_require_credentials`, `test_provider_uses_vertex_v1_and_structured_output`, `test_provider_maps_timeout_without_logging_content`, and `test_provider_rejects_empty_or_malformed_output`.

- [ ] **Step 1: Write failing configuration tests**

Assert disabled-by-default behavior, exact defaults, production rejection of the unscanned-source override, no credential requirement at import time, and no API-key setting.

- [ ] **Step 2: Write failing provider tests**

Using a fake SDK client, assert `vertexai=True`, project/location wiring, `HttpOptions(api_version="v1")`, async `generate_content`, Pydantic response schema use, byte-part translation, token/latency extraction, timeout handling, malformed/empty output rejection, safe errors, and absence of prompt text in logs.

- [ ] **Step 3: Run tests and confirm failure**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_metiq_config tests.test_gemini_provider -v`

Expected: FAIL because the provider boundary and Gemini settings do not exist.

- [ ] **Step 4: Add runtime dependencies**

Add `google-genai>=1.50,<2`, `python-docx>=1.1,<2`, `openpyxl>=3.1,<4`, `xlrd>=2,<3`, `python-pptx>=1,<2`, and `defusedxml>=0.7,<1`; run `uv lock`.

- [ ] **Step 5: Implement typed settings and provider contracts**

Replace the unused Azure fallback-oriented MetIQ config with Gemini settings only. Provider construction must remain lazy so application import and startup succeed while disabled or unconfigured. The request-scoped yield dependency closes the async client in `finally`.

- [ ] **Step 6: Implement `GeminiProvider` and prompts**

Translate neutral contracts to `google.genai` types, select stable `v1`, use ADC, wrap the async call in the configured timeout, validate `response.parsed`, and map authentication, quota, timeout, safety, and malformed-output failures to one safe `ProviderUnavailableError` carrying an internal code.

- [ ] **Step 7: Run focused tests and lint**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_metiq_config tests.test_gemini_provider -v && uv run ruff check config/v1/metiq_config.py core/v1/ai tests/test_metiq_config.py tests/test_gemini_provider.py`

Expected: PASS with no network calls.

- [ ] **Step 8: Commit**

```bash
git add aiae_development/backend/config aiae_development/backend/core/v1/ai aiae_development/backend/pyproject.toml aiae_development/backend/uv.lock aiae_development/backend/.env.sample aiae_development/backend/tests
git commit -m "feat: add Gemini provider boundary"
```

### Task 3: Conversation and Message Foundation APIs

**Files:**
- Create: `aiae_development/backend/core/v1/api/conversation/__init__.py`
- Create: `aiae_development/backend/core/v1/api/conversation/conversation_api.py`
- Create: `aiae_development/backend/core/v1/api/conversation/message_api.py`
- Create: `aiae_development/backend/core/v1/services/conversation/__init__.py`
- Create: `aiae_development/backend/core/v1/services/conversation/conversation_service.py`
- Create: `aiae_development/backend/core/v1/services/conversation/message_service.py`
- Create: `aiae_development/backend/core/v1/services/conversation/scope_service.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Create: `aiae_development/backend/tests/test_conversation_api.py`

**Interfaces:**
- `ConversationScopeService.load_visible(session, principal, system_id, version_id=None, conversation_id=None, *, for_update=False) -> ConversationScope` centralizes workspace/system/version/member checks.
- `ConversationService.create/list_visible/get_visible/change_status` implements the four conversation routes.
- `MessageService.create/list_visible` implements ordered human messages, artifact linking, sequence allocation, and pagination.
- Produces six registered routes: conversation create/list/get/status and message create/list.

**Required test names:** `test_create_context_conversation_for_exact_version`, `test_hidden_conversation_returns_not_found`, `test_resolve_and_reopen_conversation`, `test_concurrent_messages_receive_unique_sequences`, and `test_conversation_lists_use_fixed_query_counts`.

- [ ] **Step 1: Write failing service and route tests**

Cover exact-version ownership, Context-stage creation, open/resolved transitions, required resolution summary, reopen clearing, newest-first conversations, oldest-first messages, body limits, hidden-resource `404`, role permissions, unique sequence allocation, pagination, and fixed list query counts.

- [ ] **Step 2: Run tests and confirm failure**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_conversation_api -v`

Expected: FAIL because services and routes do not exist.

- [ ] **Step 3: Implement scoped services**

Use joined/batched reads, lock the conversation only while allocating a sequence or changing status, add audit rows in the same transaction, and return API response models rather than ORM objects.

- [ ] **Step 4: Implement route modules and explicit blueprint imports**

Keep both API modules under 200 lines. Import `router as conversations` and `router as conversation_messages` directly in `core/fastapi_blueprint.py` with prefix `/systems` and tag `Context`.

- [ ] **Step 5: Run tests, route-size guard, and lint**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_conversation_api tests.test_application -v && uv run ruff check core/v1/api/conversation core/v1/services/conversation tests/test_conversation_api.py`

Expected: PASS; six routes appear once; route files remain below 200 lines.

- [ ] **Step 6: Commit**

```bash
git add aiae_development/backend/core aiae_development/backend/tests/test_conversation_api.py
git commit -m "feat: add governed conversation APIs"
```

### Task 4: Source Attachments, Extraction, and Input Fingerprints

**Files:**
- Create: `aiae_development/backend/core/v1/services/context/__init__.py`
- Create: `aiae_development/backend/core/v1/services/context/source_extractors.py`
- Create: `aiae_development/backend/core/v1/services/context/source_context_builder.py`
- Create: `aiae_development/backend/core/v1/services/context/input_fingerprint.py`
- Modify: `aiae_development/backend/core/v1/api/source/artifact_api.py`
- Modify: `aiae_development/backend/core/v1/services/source/artifact_service.py`
- Create: `aiae_development/backend/core/v1/storage/bytes_reader.py`
- Modify: `aiae_development/backend/tests/test_artifact_api.py`
- Create: `aiae_development/backend/tests/test_source_context_builder.py`

**Interfaces:**
- Extends source upload with optional multipart `origin_message_id: UUID | None`.
- `SourceContextBuilder.build(session, principal, system_id, version_id, storage, artifact_ids=None) -> SourceContext` returns ordered `AISource` items, used/skipped summaries, most-restrictive classification, and source object identities.
- `InputFingerprint.build(source_context, messages) -> str` returns a deterministic SHA-256 over exact artifact/object checksums and ordered message IDs/content hashes.
- `BytesAsyncReader(data: bytes).read(size: int) -> bytes` supports generated artifact storage.

**Required test names:** `test_upload_links_same_version_human_message`, `test_cross_version_attachment_is_hidden`, `test_builder_extracts_supported_source_formats`, `test_builder_rejects_invalid_explicit_source`, `test_builder_skips_invalid_automatic_source`, and `test_fingerprint_changes_for_new_object_or_message`.

- [ ] **Step 1: Write failing attachment tests**

Assert that an attachment message is human-authored, open, same-system, and exact-version; upload and message linkage commit together; reassignment is rejected; hidden cross-system IDs do not leak.

- [ ] **Step 2: Write failing source-preparation tests**

Cover TXT/Markdown/VTT/SRT, CSV, JSON, DOCX paragraphs and tables, visible XLS/XLSX cells, PPTX slide/table text, VSDX text-only extraction, original PDF bytes, deterministic ordering, latest artifact objects, scan rules, automatic skip reasons, explicit-source `400`, count/size limits, prompt-injection labeling, most-restrictive classification, and cross-version exclusion.

- [ ] **Step 3: Run tests and confirm failure**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_artifact_api tests.test_source_context_builder -v`

Expected: FAIL because attachment validation and source preparation do not exist.

- [ ] **Step 4: Implement attachment-aware upload and byte reader**

Preserve existing cleanup behavior if storage succeeds and the database transaction fails. Do not add another upload route.

- [ ] **Step 5: Implement extractors and `SourceContextBuilder`**

Parse files outside an open database transaction. Load metadata and latest objects in one query, stream bytes from `ArtifactStorage`, and report VSDX geometry as unsupported rather than implying visual interpretation.

- [ ] **Step 6: Implement deterministic fingerprinting**

Hash length-prefixed values to avoid concatenation ambiguity. Include the exact system version, selected artifact IDs, latest object IDs/checksums, and ordered relevant messages; never include credentials.

- [ ] **Step 7: Run focused tests and lint**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_artifact_api tests.test_source_context_builder -v && uv run ruff check core/v1/services/context core/v1/storage core/v1/api/source/artifact_api.py core/v1/services/source/artifact_service.py tests/test_source_context_builder.py`

Expected: PASS with deterministic hashes and no N+1 source reads.

- [ ] **Step 8: Commit**

```bash
git add aiae_development/backend/core aiae_development/backend/tests
git commit -m "feat: prepare exact-version context sources"
```

### Task 5: Clarification Question Batch and Atomic Answers

**Files:**
- Create: `aiae_development/backend/core/v1/api/context/__init__.py`
- Create: `aiae_development/backend/core/v1/api/context/clarification_api.py`
- Create: `aiae_development/backend/core/v1/services/context/execution_service.py`
- Create: `aiae_development/backend/core/v1/services/context/clarification_service.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Create: `aiae_development/backend/tests/test_clarification_api.py`

**Interfaces:**
- `ExecutionService.start(...) -> ExecutionHandle`, `complete(...) -> None`, and `fail(...) -> None` persist provider metadata without prompt or response content.
- `ClarificationService.generate(session, principal, system_id, conversation_id, request, provider, storage, correlation_id) -> ClarificationBatchResponse`.
- `ClarificationService.save_answers(session, principal, system_id, conversation_id, request, correlation_id) -> ClarificationAnswerBatchResponse`.
- Produces clarification-generation and batch-answer routes.

**Required test names:** `test_generate_persists_one_ordered_question_batch`, `test_generate_empty_batch_allows_understanding`, `test_generation_rejects_stale_inputs`, `test_answers_save_atomically`, `test_answers_reject_stale_batch`, and `test_answers_validate_question_mode`.

- [ ] **Step 1: Write failing generation tests**

Assert all relevant model questions persist in one UUID batch and order, answer modes and up to seven labels survive round-trip, already answered topics are omitted, empty output creates a completed empty batch, provider failure records failed execution and returns `503`, and model calls occur without a live transaction.

- [ ] **Step 2: Write failing atomic-answer tests**

Assert latest-batch identity, one record per current question, required-answer or `Not sure`, single/multiple/free-text mode validation, suggested and custom values, reply linkage, attachment ownership, duplicate question rejection, full rollback on one invalid answer, and previous-answer history preservation.

- [ ] **Step 3: Add stale-generation tests from Review Focus**

Change a message and separately add an artifact object while the fake provider is waiting. Both calls must return `409`, mark execution failed with a safe stale-input code, and persist no question messages.

- [ ] **Step 4: Run tests and confirm failure**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_clarification_api -v`

Expected: FAIL because clarification services and routes do not exist.

- [ ] **Step 5: Implement execution lifecycle and clarification generation**

Commit the running execution before the external call. After the call, lock the conversation, rebuild the input fingerprint, append all question messages with `generated_by_execution_id`, and complete execution plus audit in one transaction.

- [ ] **Step 6: Implement atomic answer submission**

Lock the conversation and load all current batch questions and supplied answer attachments in bounded queries. Store selected values as newline-delimited labels in message body; store explicit `Not sure` as the answer body and link every answer to its question.

- [ ] **Step 7: Implement the route module and blueprint entry**

Import `router as clarifications` directly with prefix `/systems` and tag `Context`; keep the route file under 200 lines.

- [ ] **Step 8: Run focused tests and lint**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_clarification_api tests.test_application -v && uv run ruff check core/v1/api/context/clarification_api.py core/v1/services/context tests/test_clarification_api.py`

Expected: PASS, including stale and rollback tests.

- [ ] **Step 9: Commit**

```bash
git add aiae_development/backend/core aiae_development/backend/tests/test_clarification_api.py
git commit -m "feat: add clarification question batches"
```

### Task 6: Grounded Context Side Chat

**Files:**
- Create: `aiae_development/backend/core/v1/api/context/context_chat_api.py`
- Create: `aiae_development/backend/core/v1/services/context/context_chat_service.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Create: `aiae_development/backend/tests/test_context_chat_api.py`

**Interfaces:**
- `ContextChatService.respond(session, principal, system_id, conversation_id, request, provider, storage, correlation_id) -> MessageResponse`.
- Produces `POST /systems/{system_id}/conversations/{conversation_id}/responses`.

**Required test names:** `test_side_chat_grounds_response_in_exact_version`, `test_side_chat_states_when_evidence_is_missing`, `test_side_chat_cannot_change_form_or_stage`, `test_chat_attachment_invalidates_prior_generation`, and `test_side_chat_rejects_stale_response`.

- [ ] **Step 1: Write failing side-chat tests**

Cover a latest unanswered human comment, bounded chronological history, exact-version sources, formal answers, current Understanding, source references, explicit missing-evidence wording, one persisted `agent_response`, execution evidence, and no-new-human-turn `409`.

- [ ] **Step 2: Add authority and invalidation tests**

Assert chat cannot mutate clarification answers, create approval rows, close the conversation, or advance `current_stage`. Attach a new document and prove the prior question/Understanding fingerprint no longer satisfies continuation checks.

- [ ] **Step 3: Add stale-response test from Review Focus**

Change evidence while the fake provider waits and assert `409`, failed execution evidence, and no agent response.

- [ ] **Step 4: Run tests and confirm failure**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_context_chat_api -v`

Expected: FAIL because the side-chat service and route do not exist.

- [ ] **Step 5: Implement grounded response orchestration**

Use `context-chat-v1`, cap history at 40 messages, require simple language and citations, and instruct the model to state absence rather than infer unsupported facts. Reuse `ExecutionService`, `SourceContextBuilder`, and `InputFingerprint`.

- [ ] **Step 6: Implement route and blueprint entry**

Import `router as context_chat` directly with prefix `/systems` and tag `Context`; keep it below 200 lines.

- [ ] **Step 7: Run focused tests and lint**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_context_chat_api tests.test_application -v && uv run ruff check core/v1/api/context/context_chat_api.py core/v1/services/context/context_chat_service.py tests/test_context_chat_api.py`

Expected: PASS with no formal-state mutation.

- [ ] **Step 8: Commit**

```bash
git add aiae_development/backend/core aiae_development/backend/tests/test_context_chat_api.py
git commit -m "feat: add grounded context side chat"
```

### Task 7: Source-linked Understanding

**Files:**
- Create: `aiae_development/backend/core/v1/api/context/context_document_api.py`
- Create: `aiae_development/backend/core/v1/services/context/generated_artifact_service.py`
- Create: `aiae_development/backend/core/v1/services/context/understanding_service.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Create: `aiae_development/backend/tests/test_understanding_api.py`

**Interfaces:**
- `GeneratedArtifactService.stage_markdown(storage, markdown, content_type) -> StagedGeneratedArtifact` writes bytes without touching the database.
- `GeneratedArtifactService.add_models(session, staged, metadata) -> Artifact` adds uncommitted artifact/object rows for the caller's transaction.
- `GeneratedArtifactService.discard(storage, staged) -> None` removes staged bytes after any transaction failure.
- `UnderstandingService.generate(session, principal, system_id, conversation_id, request, provider, storage, correlation_id) -> GeneratedDocumentResponse`.
- Initially exposes only the Understanding route from `context_document_api.py`; Task 8 adds package routes to the same module while retaining the 200-line limit.

**Required test names:** `test_understanding_requires_complete_current_batch`, `test_understanding_preserves_fact_assumption_conflict_and_gap`, `test_understanding_creates_immutable_artifact_and_message`, `test_understanding_rejects_stale_inputs`, and `test_understanding_deletes_orphaned_object_after_database_failure`.

- [ ] **Step 1: Write failing Understanding tests**

Assert it requires the latest complete answer batch, rejects stale questions, groups only populated sections, distinguishes supported facts/assumptions/conflicts/gaps, preserves source labels, cites both sides of conflicts, and records conversation answers as evidence.

- [ ] **Step 2: Write failing artifact and history tests**

Assert one immutable Markdown artifact/object and one `understanding` message per successful generation, restrictive classification inheritance, generated/clean/complete statuses, output artifact linkage from execution, previous versions preserved, and newest current selection.

- [ ] **Step 3: Add stale and orphan-cleanup tests from Review Focus**

Change an answer while Gemini waits and expect `409` with no output. Force database commit failure after object storage and assert the generated object is deleted.

- [ ] **Step 4: Run tests and confirm failure**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_understanding_api -v`

Expected: FAIL because generated-artifact and Understanding services do not exist.

- [ ] **Step 5: Implement generated artifact persistence**

Use `BytesAsyncReader`, SHA-256-backed storage metadata, highest input classification, `kind="understanding"`, and `ingestion_method="generated"`. The orchestration service owns the database commit and calls `discard` after any failure so the message, artifact, execution, and audit event remain atomic.

- [ ] **Step 6: Implement Understanding orchestration**

Use `understanding-v1`; persist the agent message, artifact, execution completion, and audit event atomically after fingerprint revalidation.

- [ ] **Step 7: Add the route and blueprint entry**

Import `router as context_documents` directly with prefix `/systems` and tag `Context`.

- [ ] **Step 8: Run focused tests and lint**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_understanding_api tests.test_application -v && uv run ruff check core/v1/api/context/context_document_api.py core/v1/services/context tests/test_understanding_api.py`

Expected: PASS, including cleanup and history behavior.

- [ ] **Step 9: Commit**

```bash
git add aiae_development/backend/core aiae_development/backend/tests/test_understanding_api.py
git commit -m "feat: generate governed context understanding"
```

### Task 8: Context Package and Data Owner Decision

**Files:**
- Modify: `aiae_development/backend/core/v1/api/context/context_document_api.py`
- Create: `aiae_development/backend/core/v1/services/context/context_package_service.py`
- Create: `aiae_development/backend/core/v1/services/context/context_approval_service.py`
- Create: `aiae_development/backend/tests/test_context_package_api.py`

**Interfaces:**
- `ContextPackageService.generate(session, principal, system_id, conversation_id, request, provider, storage, correlation_id) -> ContextPackageResponse`.
- `ContextApprovalService.decide(session, principal, system_id, conversation_id, request, correlation_id) -> ContextDecisionResponse`.
- Adds package-generation and package-decision routes to `context_document_api.py` for twelve total conversation/context routes.

**Required test names:** `test_package_creates_pending_data_owner_approval`, `test_workspace_admin_cannot_approve_without_data_owner_role`, `test_approve_advances_stage_atomically`, `test_request_changes_reopens_context`, `test_old_or_stale_package_cannot_be_decided`, and `test_concurrent_decisions_allow_exactly_one_success`.

- [ ] **Step 1: Write failing package-generation tests**

Require the latest non-stale Understanding, create immutable classified Markdown, include goal/scope/journeys/sources/fields/channels/rules/handoff/measures/assumptions/open items/source register, create one pending exact-version approval, preserve old packages, and reject generation while a newer package is pending.

- [ ] **Step 2: Write failing approval tests**

Assert only an active same-system Data Owner may decide; workspace admin alone is insufficient. `Approve` records approver/time, closes the conversation, and advances `context -> requirements` atomically. `Request changes` requires a comment, keeps Context, reopens conversation, and preserves the rejected package.

- [ ] **Step 3: Add concurrency, stale, and cleanup tests from Review Focus**

Cover old-package decision `409`, changed inputs before decision `409`, two decisions against one pending approval with exactly one success, repeated decision `409`, and generated-object cleanup after a database failure.

- [ ] **Step 4: Run tests and confirm failure**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_context_package_api -v`

Expected: FAIL because package and approval services do not exist.

- [ ] **Step 5: Implement package generation**

Use `context-package-v1`. Revalidate the producing Understanding fingerprint, save the artifact, create the pending `Approval` with `gate_key="context"`, `subject_type="context_package"`, `required_role_key="data_owner"`, and link package evidence.

- [ ] **Step 6: Implement locked human decision**

Lock the approval and system rows, verify latest working version and current stage, enforce Data Owner assignment, write approval/audit fields, and perform the stage/conversation changes in the same transaction.

- [ ] **Step 7: Add routes and keep the module below 200 lines**

Return standard envelopes and plain messages suitable for the prototype's `Approve` and `Request changes` actions.

- [ ] **Step 8: Run focused tests and lint**

Run: `cd aiae_development/backend && uv run python -m unittest tests.test_context_package_api tests.test_application -v && uv run ruff check core/v1/api/context/context_document_api.py core/v1/services/context tests/test_context_package_api.py`

Expected: PASS with exactly one valid decision under concurrency.

- [ ] **Step 9: Commit**

```bash
git add aiae_development/backend/core aiae_development/backend/tests/test_context_package_api.py
git commit -m "feat: add context package approval gate"
```

### Task 9: Full Integration, Documentation, and Verification

**Files:**
- Modify: `aiae_development/backend/tests/test_application.py`
- Modify: `aiae_development/backend/README.md`
- Modify: `aiae_development/backend/.env.sample`
- Modify as needed: files changed in Tasks 1-8 solely for integration fixes found by the full checks

**Interfaces:**
- Final OpenAPI exposes exactly twelve new unique routes under `/api/v1/systems`.
- README documents local ADC, disabled-provider behavior, exact model/settings, supported source types, all-at-once answers, grounded side chat, Context approval, and an opt-in smoke command.

**Required test names:** `test_openapi_contains_exact_unique_context_routes` and `test_context_journey_end_to_end_with_fake_provider`.

- [ ] **Step 1: Update the OpenAPI integration test**

Assert every route/method pair exactly once, existing routes unchanged, and all route modules under 200 lines.

- [ ] **Step 2: Add one end-to-end API test**

With fake storage and provider, exercise: create Context conversation, upload/link initial documents, generate all questions, save all answers, ask side chat, generate Understanding, generate Context Package, assign Data Owner, approve, and observe `current_stage="requirements"`.

- [ ] **Step 3: Update README and sample environment**

Document ADC commands without credentials, source limits, development-only unscanned override, request sequence, supported formats and VSDX text-only boundary, no-autonomous-approval rule, and optional smoke invocation guarded by `GEMINI_ENABLED=true`.

- [ ] **Step 4: Run the complete backend suite**

Run: `cd aiae_development/backend && uv run python -m unittest discover -s tests -v`

Expected: all tests pass; no real Gemini calls.

- [ ] **Step 5: Run static and migration verification**

Run: `cd aiae_development/backend && uv run ruff check . && uv run alembic upgrade head && uv run alembic current && uv run alembic check`

Expected: Ruff clean; database at the new head; no pending schema operations.

- [ ] **Step 6: Inspect security-sensitive output**

Run: `rg -n "PRIVATE KEY|client_email|access_token|GOOGLE_APPLICATION_CREDENTIALS=.*\\{" aiae_development/backend --glob '!uv.lock'`

Expected: no credential material. A sample variable name without a value is acceptable.

- [ ] **Step 7: Review the final diff and commit**

```bash
git diff --check
git status --short
git add aiae_development/backend
git commit -m "docs: document governed Gemini context flow"
```

- [ ] **Step 8: Optional real-provider smoke test**

Run only after a replacement, safely provisioned ADC identity is available and the exposed service-account key has been revoked. Use a synthetic document, verify one clarification batch, and remove the synthetic system afterward. Never print provider payloads or credentials.
