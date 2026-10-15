# AIAE Agent API and Prompt Structure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the agent-specific Context routes and generic AI package with one governed workflow stream API, one advisory chat API, and one editable Markdown prompt per Gemini-backed agent.

**Architecture:** Keep LangGraph as the orchestration boundary and keep the existing services, immutable artifacts, approvals and checkpoints authoritative. Move provider-neutral contracts beside the agent graph, move Gemini-specific code into an integration package, and put scope resolution, graph dispatch and safe event conversion behind one workflow service so API modules remain thin.

**Tech Stack:** Python 3.14.7, FastAPI, Pydantic v2, SQLAlchemy asyncio, LangGraph, Google Gen AI SDK, pytest, Ruff

**Spec:** `docs/superpowers/specs/2026-10-15-aiae-agent-api-prompt-structure-design.md`

## Global Constraints

- Work directly on the existing `master` branch; do not create a worktree or feature branch.
- Do not modify or stage the existing dirty `lead_nurturing` submodule entry.
- Keep each API module below the repository's 200-line limit.
- Keep every request model strict so unknown fields are rejected.
- Preserve authenticated workspace, system, exact-version, conversation and actor checks.
- Preserve separate lifecycle and advisory-chat checkpoint thread IDs.
- Never place document bodies, generated content, prompts, credentials or database URLs in LangGraph checkpoint state or SSE events.
- Keep Gemini credentials in application-default configuration; never accept credentials or prompt paths from API input.
- Keep the current `prompt_version` execution metadata and use Git history for Markdown prompt changes.
- Do not add compatibility aliases for the removed routes.
- Do not add database models or Alembic migrations; this is a transport and ownership refactor.

## Review Focus

- A request containing an unknown `action` or fields belonging to another action must return `422` before graph work starts; covered in Task 4 API contract tests.
- A second user, workspace or mismatched system version must not resume another lifecycle checkpoint; covered in Task 3 workflow-service tests.
- An unknown, traversal-style, missing or empty prompt name/file must fail closed without reading outside the prompt directory; covered in Task 1 prompt-loader tests.
- A client disconnect must close the graph iterator, while a failure after headers are sent must expose only `workflow_failed`; covered in Task 4 SSE tests.
- Advisory chat must use the chat thread and must never answer a lifecycle interrupt or advance the Context stage; covered in Task 5 chat isolation tests.

---

### Task 1: Agent-Owned Markdown Prompts

**Files:**
- Create: `aiae_development/backend/core/v1/services/agents/prompt_loader.py`
- Create: `aiae_development/backend/core/v1/services/agents/prompts/clarification_agent.md`
- Create: `aiae_development/backend/core/v1/services/agents/prompts/understanding_agent.md`
- Create: `aiae_development/backend/core/v1/services/agents/prompts/context_package_agent.md`
- Create: `aiae_development/backend/core/v1/services/agents/prompts/context_chat_agent.md`
- Modify: `aiae_development/backend/core/v1/services/context/clarification_service.py`
- Modify: `aiae_development/backend/core/v1/services/context/understanding_service.py`
- Modify: `aiae_development/backend/core/v1/services/context/context_package_service.py`
- Modify: `aiae_development/backend/core/v1/services/context/context_chat_service.py`
- Create: `aiae_development/backend/tests/test_agent_prompts.py`
- Modify: `aiae_development/backend/tests/test_clarification_api.py`
- Modify: `aiae_development/backend/tests/test_understanding_api.py`
- Modify: `aiae_development/backend/tests/test_context_package_api.py`
- Modify: `aiae_development/backend/tests/test_context_chat_api.py`

**Interfaces:**
- Consumes: Existing complete prompt text and `prompt_version` values from `core.v1.ai.prompts` and the four Context services.
- Produces: `AgentPromptName(StrEnum)` and `load_agent_prompt(name: AgentPromptName | str) -> str` for all Gemini-backed agent services.

- [ ] **Step 1: Write failing prompt-loader tests**

  Add tests proving all four enum values load non-empty Markdown containing their agent-specific role, evidence boundary and output rules; repeated loads return cached content; unknown names and `../` traversal strings raise `ValueError`; and temporary missing/empty files raise a configuration error without fallback text.

- [ ] **Step 2: Run the focused tests and confirm failure**

  Run: `uv run pytest tests/test_agent_prompts.py -q`

  Expected: FAIL because `prompt_loader.py` and Markdown prompt files do not exist.

- [ ] **Step 3: Add the fixed-name prompt loader and four complete prompts**

  Implement `AgentPromptName` with values `clarification_agent`, `understanding_agent`, `context_package_agent` and `context_chat_agent`. Resolve only `Path(__file__).with_name("prompts") / f"{validated_name}.md"`, reject unknown values before path construction, reject missing/blank UTF-8 content, and cache successful reads with `functools.cache`.

- [ ] **Step 4: Write failing service prompt-selection assertions**

  Update the four existing service tests to assert the provider receives the matching Markdown prompt and the unchanged configured `prompt_version` for that agent.

- [ ] **Step 5: Replace Python prompt builders in the four services**

  Each service calls `load_agent_prompt()` with its own enum value. Put all instructions formerly assembled in Python into that agent's single Markdown file; do not share hidden prompt fragments.

- [ ] **Step 6: Run prompt and service tests**

  Run: `uv run pytest tests/test_agent_prompts.py tests/test_clarification_api.py tests/test_understanding_api.py tests/test_context_package_api.py tests/test_context_chat_api.py -q`

  Expected: PASS.

- [ ] **Step 7: Commit the prompt boundary**

  ```bash
  git add aiae_development/backend/core/v1/services/agents/prompt_loader.py aiae_development/backend/core/v1/services/agents/prompts aiae_development/backend/core/v1/services/context aiae_development/backend/tests
  git commit -m "refactor: give each AIAE agent a markdown prompt"
  ```

### Task 2: Provider and Schema Ownership

**Files:**
- Create: `aiae_development/backend/core/v1/services/agents/provider_contracts.py`
- Create: `aiae_development/backend/core/v1/services/agents/schemas.py`
- Create: `aiae_development/backend/core/v1/integrations/__init__.py`
- Create: `aiae_development/backend/core/v1/integrations/gemini/__init__.py`
- Create: `aiae_development/backend/core/v1/integrations/gemini/provider.py`
- Create: `aiae_development/backend/core/v1/integrations/gemini/dependency.py`
- Modify: all imports under `aiae_development/backend/core/v1/services/agents/`, `aiae_development/backend/core/v1/services/context/`, and `aiae_development/backend/tests/ai_fakes.py`
- Modify: `aiae_development/backend/tests/test_gemini_provider.py`
- Delete: `aiae_development/backend/core/v1/ai/__init__.py`
- Delete: `aiae_development/backend/core/v1/ai/contracts.py`
- Delete: `aiae_development/backend/core/v1/ai/dependencies.py`
- Delete: `aiae_development/backend/core/v1/ai/gemini_provider.py`
- Delete: `aiae_development/backend/core/v1/ai/prompts.py`
- Delete: `aiae_development/backend/core/v1/ai/schemas.py`

**Interfaces:**
- Consumes: Existing `AIProvider`, `AIRequest`, `AIResult`, structured-output schemas, Gemini provider and `get_ai_provider` behavior.
- Produces: The same provider-neutral names from `core.v1.services.agents.provider_contracts` and `core.v1.services.agents.schemas`; `GeminiAIProvider` and `get_ai_provider` from `core.v1.integrations.gemini`.

- [ ] **Step 1: Update provider tests to import the target ownership paths**

  Keep all existing Gemini structured-output, retry, redaction and configuration assertions, but import the provider from `core.v1.integrations.gemini.provider` and contracts/schemas from `core.v1.services.agents`.

- [ ] **Step 2: Run the provider tests and confirm import failure**

  Run: `uv run pytest tests/test_gemini_provider.py -q`

  Expected: FAIL because the target packages do not exist.

- [ ] **Step 3: Move provider-neutral contracts and schemas beside the graph**

  Preserve public class names, fields and typing. Update node, service, state and fake-provider imports without changing behavior.

- [ ] **Step 4: Move Gemini implementation and dependency into the integration package**

  Preserve application-default credential handling and `metiq_config` use. Export only `GeminiAIProvider` and `get_ai_provider` from the Gemini package.

- [ ] **Step 5: Delete `core/v1/ai` and prove no stale imports remain**

  Run: `rg "core\.v1\.ai|core/v1/ai" aiae_development/backend`

  Expected: no matches.

- [ ] **Step 6: Run provider, node and service tests**

  Run: `uv run pytest tests/test_gemini_provider.py tests/test_agent_nodes.py tests/test_agent_state.py tests/test_clarification_api.py tests/test_understanding_api.py tests/test_context_package_api.py tests/test_context_chat_api.py -q`

  Expected: PASS.

- [ ] **Step 7: Commit the ownership cleanup**

  ```bash
  git add aiae_development/backend/core/v1 aiae_development/backend/tests
  git commit -m "refactor: separate agent contracts from Gemini integration"
  ```

### Task 3: One Governed Workflow Service

**Files:**
- Create: `aiae_development/backend/core/v1/services/agents/workflow_service.py`
- Modify: `aiae_development/backend/core/v1/services/agents/graph.py`
- Modify: `aiae_development/backend/core/v1/services/agents/state.py`
- Modify: `aiae_development/backend/model/api/v1/context.py`
- Create: `aiae_development/backend/tests/test_agent_workflow_service.py`
- Modify: `aiae_development/backend/tests/test_agent_graph.py`
- Modify: `aiae_development/backend/tests/test_agent_state.py`
- Delete: `aiae_development/backend/core/v1/services/agents/invocation.py`

**Interfaces:**
- Consumes: `AgentGraphManager`, `ConversationScopeService.load_visible`, `AgentRuntimeContext`, storage/provider dependencies and the current lifecycle/chat thread helpers.
- Produces: Strict action models `StartContextAction`, `SubmitAnswersAction`, `DecideContextPackageAction`, `ReviseContextPackageAction`, `RetryCurrentStepAction`; discriminated union `AgentStreamRequest`; `AgentStreamEvent(name: str, data: Mapping[str, object])`; and `AgentWorkflowService.prepare_stream(...) -> PreparedAgentStream`, `AgentWorkflowService.chat(...) -> MessageResponse`.

- [ ] **Step 1: Write failing strict action-contract tests**

  Prove `action` discriminates the five formal commands, each model accepts only its own required fields, extra fields fail, request-changes requires a comment, and artifact IDs remain optional only for start/revision actions.

- [ ] **Step 2: Write failing workflow scope and dispatch tests**

  Test each action maps to the correct graph start/resume operation; scope is loaded once; current version and actor are used in state; a mismatched actor/workspace/version or stale batch/package ID raises `ConflictError`; and `retry_current_step` is selected from checkpoint phase rather than a client-supplied node name.

- [ ] **Step 3: Run focused tests and confirm failure**

  Run: `uv run pytest tests/test_agent_workflow_service.py tests/test_agent_graph.py tests/test_agent_state.py -q`

  Expected: FAIL because the new contracts and service do not exist.

- [ ] **Step 4: Add strict action contracts in `model/api/v1/context.py`**

  Replace the `operation` stream union with an `action` union using exact literals: `start_context`, `submit_answers`, `decide_context_package`, `revise_context_package`, `retry_current_step`. Do not expose graph operation or node names in request models.

- [ ] **Step 5: Add graph preflight and retry support**

  Add an async checkpoint inspection/preflight interface to `AgentGraphManager` so phase, scope and exact IDs are validated before `StreamingResponse` begins. `retry_current_step` may resume only when the same lifecycle checkpoint contains a pending LangGraph task with an error; derive the node server-side from that task. Human interrupts, healthy pending work and completed workflows return `ConflictError`.

- [ ] **Step 6: Implement `AgentWorkflowService` and remove `invocation.py`**

  The service resolves exact conversation scope, creates checkpoint-safe state/runtime, dispatches actions, validates action-specific results and converts graph updates to the existing safe event vocabulary. Its event data allowlist is limited to system/conversation IDs plus `question_batch_id`, `understanding_artifact_id`, `context_package_artifact_id`, `approval_id` and safe `error_code`.

- [ ] **Step 7: Run workflow and graph tests**

  Run: `uv run pytest tests/test_agent_workflow_service.py tests/test_agent_graph.py tests/test_agent_state.py -q`

  Expected: PASS.

- [ ] **Step 8: Commit the workflow boundary**

  ```bash
  git add aiae_development/backend/core/v1/services/agents aiae_development/backend/model/api/v1/context.py aiae_development/backend/tests
  git commit -m "refactor: centralize AIAE workflow dispatch"
  ```

### Task 4: Single Formal Workflow Stream API

**Files:**
- Create: `aiae_development/backend/core/v1/api/agents/__init__.py`
- Create: `aiae_development/backend/core/v1/api/agents/agent_stream_api.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Rewrite: `aiae_development/backend/tests/test_agent_stream_api.py`
- Modify: `aiae_development/backend/tests/test_application.py`
- Delete: `aiae_development/backend/core/v1/api/context/agent_stream_api.py`
- Delete: `aiae_development/backend/core/v1/api/context/clarification_api.py`
- Delete: `aiae_development/backend/core/v1/api/context/context_document_api.py`

**Interfaces:**
- Consumes: `AgentStreamRequest` and `AgentWorkflowService.prepare_stream(...)` from Task 3.
- Produces: `POST /api/v1/systems/{system_id}/conversations/{conversation_id}/agent-stream` with `text/event-stream` output.

- [ ] **Step 1: Replace stream API tests with the final route contract**

  Test all five action payloads, `422` for unknown/cross-action fields, authentication and domain errors before stream start, event order for start/answers/decision/revision/retry, the safe event allowlist, generic `workflow_failed` after stream start, and iterator closure on disconnect.

- [ ] **Step 2: Add failing OpenAPI and removed-route assertions**

  Assert `/agent-stream` exists and the old `/agent-events`, `/clarifications`, `/understanding`, `/context-package`, decision and revision agent routes do not exist.

- [ ] **Step 3: Run API tests and confirm failure**

  Run: `uv run pytest tests/test_agent_stream_api.py tests/test_application.py -q`

  Expected: FAIL because the new route is not registered and old routes remain.

- [ ] **Step 4: Implement the thin stream adapter**

  Validate HTTP input, call `prepare_stream` before constructing `StreamingResponse`, encode service events as SSE, preserve `Cache-Control: no-cache` and `X-Accel-Buffering: no`, and close the prepared iterator in `finally`. Keep event selection and graph dispatch out of this API file.

- [ ] **Step 5: Register only the formal agent stream router and delete old formal routes**

  Import `router as agent_stream` from `core.v1.api.agents.agent_stream_api` in `fastapi_blueprint.py`; leave system, conversation, message, source and access resource routers unchanged.

- [ ] **Step 6: Run stream and application tests**

  Run: `uv run pytest tests/test_agent_stream_api.py tests/test_application.py -q`

  Expected: PASS.

- [ ] **Step 7: Commit the single workflow endpoint**

  ```bash
  git add aiae_development/backend/core/fastapi_blueprint.py aiae_development/backend/core/v1/api aiae_development/backend/tests
  git commit -m "refactor: expose one AIAE workflow stream API"
  ```

### Task 5: Single Advisory Chat API

**Files:**
- Create: `aiae_development/backend/core/v1/api/agents/agent_chat_api.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Rewrite: `aiae_development/backend/tests/test_context_chat_api.py`
- Modify: `aiae_development/backend/tests/test_application.py`
- Delete: `aiae_development/backend/core/v1/api/context/context_chat_api.py`
- Delete: `aiae_development/backend/core/v1/api/context/__init__.py`

**Interfaces:**
- Consumes: `ContextResponseGenerateRequest` and `AgentWorkflowService.chat(...)` from Task 3.
- Produces: `POST /api/v1/systems/{system_id}/conversations/{conversation_id}/agent-chat`, returning `APIResponse[MessageResponse]`.

- [ ] **Step 1: Rewrite chat tests for the final route**

  Assert the route saves and returns the agent message, uses optional selected artifact IDs, runs under the isolated `context-chat:{conversation_id}` thread, cannot resume lifecycle answers/decisions, cannot change lifecycle stage or approvals, and enforces exact authenticated scope.

- [ ] **Step 2: Add failing OpenAPI assertions**

  Assert `/agent-chat` exists and the old `/responses` route does not exist; together with Task 4, exactly two agent-operation routes must remain.

- [ ] **Step 3: Run chat/application tests and confirm failure**

  Run: `uv run pytest tests/test_context_chat_api.py tests/test_application.py -q`

  Expected: FAIL because the new chat route is not registered.

- [ ] **Step 4: Implement and register the thin chat adapter**

  The API obtains normal FastAPI dependencies, delegates to `AgentWorkflowService.chat(...)`, and returns the standard `201` response envelope. It must not construct graph state or know checkpoint/node names.

- [ ] **Step 5: Delete the old Context API package after confirming it is empty**

  Run: `rg "core\.v1\.api\.context|/responses" aiae_development/backend`

  Expected: no production-code matches.

- [ ] **Step 6: Run chat and application tests**

  Run: `uv run pytest tests/test_context_chat_api.py tests/test_application.py -q`

  Expected: PASS.

- [ ] **Step 7: Commit the advisory endpoint**

  ```bash
  git add aiae_development/backend/core/fastapi_blueprint.py aiae_development/backend/core/v1/api aiae_development/backend/tests
  git commit -m "refactor: expose one AIAE advisory chat API"
  ```

### Task 6: Regression, Security and Final Cleanup

**Files:**
- Modify: stale tests/imports discovered by the checks below only
- Modify: `aiae_development/backend/README.md` only if it documents removed agent routes

**Interfaces:**
- Consumes: Final prompt, provider, workflow and API boundaries from Tasks 1-5.
- Produces: A clean two-endpoint agent surface with no stale package references and a passing backend suite.

- [ ] **Step 1: Add one complete lifecycle regression test**

  In `tests/test_agent_stream_api.py`, run `start_context` -> submit the full answer batch -> request changes -> add a governed chat message -> `revise_context_package` -> approve. Assert immutable artifact IDs change on revision, exact approval targets are enforced, and the final lifecycle stage advances only after approval.

- [ ] **Step 2: Run the complete backend test suite**

  Run: `uv run pytest -q`

  Expected: all tests pass.

- [ ] **Step 3: Run formatting and static checks**

  Run: `uv run ruff check .`

  Expected: `All checks passed!`

- [ ] **Step 4: Verify architecture and route cleanup**

  Run: `test ! -d core/v1/ai && test ! -d core/v1/api/context && test ! -f core/v1/services/agents/invocation.py`

  Run: `rg "core\.v1\.ai|core\.v1\.api\.context|create_agent_invocation|agent-events|/clarifications|/responses" core model tests`

  Expected: the first command exits `0`; the second has no stale production references, with only intentional removed-route assertions allowed in tests.

- [ ] **Step 5: Check API size and secret hygiene**

  Run: `wc -l core/v1/api/agents/*.py`

  Expected: each file is at most 200 lines.

  Run: `rg "BEGIN PRIVATE KEY|private_key_id|client_email.*iam\.gserviceaccount" . --glob '!uv.lock'`

  Expected: no credential material is committed.

- [ ] **Step 6: Review the final diff without touching unrelated changes**

  Run: `git status --short && git diff --check && git diff --stat origin/master...HEAD`

  Expected: no whitespace errors; the pre-existing `lead_nurturing` submodule remains unstaged and unchanged by this work.

- [ ] **Step 7: Commit any final cleanup and push `master`**

  ```bash
  git add aiae_development/backend docs/superpowers
  git commit -m "test: verify simplified AIAE agent boundary"
  git push origin master
  ```
