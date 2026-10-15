# AIAE LangGraph Orchestration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the complete AIAE Context workflow and governed side chat through one typed, restart-safe LangGraph while preserving the existing FastAPI contracts and domain services.

**Architecture:** One `StateGraph[ContextAgentState]` routes lifecycle, revision, direct-recovery, and chat operations. Four agent-node files delegate to existing Context services; two internal graph gates use `interrupt()` for clarification answers and the Data Owner decision. PostgreSQL checkpoints preserve control state, while AIAE application tables remain authoritative.

**Tech Stack:** Python 3.14, FastAPI, LangGraph 1.1.x, LangGraph PostgreSQL checkpointer 3.x, SQLAlchemy asyncio, PostgreSQL, Pydantic, Google Gemini through the existing `AIProvider`.

**Spec:** `docs/superpowers/specs/2026-10-15-aiae-langgraph-orchestration-design.md`

## Global Constraints

- Keep orchestration in `aiae_development/backend/core/v1/services/agents/`.
- Keep each Gemini agent in its own file under `nodes/`.
- Define human interrupt gates inside `graph.py`; they are not agent files.
- Keep streaming transport in `core/v1/api/context/agent_stream_api.py`.
- Preserve all existing endpoint paths, response models, authorization, version locks, input fingerprints, and audit records.
- Do not checkpoint source contents, prompts, generated documents, credentials, access tokens, SQLAlchemy sessions, providers, or storage clients.
- Application tables are authoritative; LangGraph checkpoints only coordinate pause and resume.
- Use application-default credentials only. Never store or use the service-account key pasted in chat.
- Keep API modules below 200 lines and use complete type hints.
- Follow TDD: observe each new test fail before writing production code.

## Review Focus

- A side-chat invocation during a pending lifecycle interrupt must not resume or alter the lifecycle thread.
- Repeated answer or decision resumes must not duplicate messages, artifacts, approvals, or executions.
- Chat and file changes after a change request must not mutate the displayed package until the explicit revision action runs.
- A resumed graph must reject an actor, workspace, system, version, or conversation mismatch before touching governed records; delegated services still enforce role permissions for each human action.
- Provider timeout, cancellation, malformed output, and authorization errors must leave a terminal execution record and a resumable checkpoint.
- Stream payloads must never expose document bodies, prompts, credentials, database URLs, or raw provider errors.

---

### Task 1: LangGraph Dependencies and Typed State

**Files:**
- Modify: `aiae_development/backend/pyproject.toml`
- Modify: `aiae_development/backend/uv.lock`
- Create: `aiae_development/backend/core/v1/services/agents/__init__.py`
- Create: `aiae_development/backend/core/v1/services/agents/state.py`
- Test: `aiae_development/backend/tests/test_agent_state.py`

**Interfaces:**
- Produces: `AgentOperation`, `AgentPhase`, `ContextAgentState`, `AgentResultSink`, `AgentRuntimeContext`, `lifecycle_thread_id(UUID) -> str`, and `chat_thread_id(UUID) -> str`.
- `AgentRuntimeContext` carries request-scoped `AsyncSession`, `CurrentPrincipal`, `AIProvider`, `ArtifactStorage`, `correlation_id`, and an `AgentResultSink`; runtime context and sink values are never checkpointed.

- [ ] **Step 1: Write failing state tests**

  Test typed initial state creation, UUID-to-string normalization, separate lifecycle/chat thread IDs, and a serialization assertion proving that state contains IDs/statuses but no source body, prompt, credential, session, provider, or storage object.

- [ ] **Step 2: Run the tests and verify the expected import failure**

  Run: `uv run python -m unittest tests.test_agent_state -v`

- [ ] **Step 3: Add compatible LangGraph dependencies**

  Add `langgraph>=1.1.6,<2` and `langgraph-checkpoint-postgres>=3.0.5,<4`, then refresh `uv.lock` with `uv lock`.

- [ ] **Step 4: Implement the typed state and runtime context**

  Use `TypedDict(total=False)` for checkpoint state, string identifiers for durable serialization, a mutable request-local result sink for strict Pydantic responses, and a frozen/slotted dataclass for non-checkpointed runtime dependencies.

- [ ] **Step 5: Run state tests and static checks**

  Run: `uv run python -m unittest tests.test_agent_state -v`

  Run: `uv run ruff check core/v1/services/agents/state.py tests/test_agent_state.py`

- [ ] **Step 6: Commit**

  Commit: `feat: add typed AIAE agent state`

### Task 2: Service-Delegating Agent Nodes

**Files:**
- Create: `aiae_development/backend/core/v1/services/agents/nodes/__init__.py`
- Create: `aiae_development/backend/core/v1/services/agents/nodes/clarification_agent.py`
- Create: `aiae_development/backend/core/v1/services/agents/nodes/understanding_agent.py`
- Create: `aiae_development/backend/core/v1/services/agents/nodes/context_package_agent.py`
- Create: `aiae_development/backend/core/v1/services/agents/nodes/context_chat_agent.py`
- Test: `aiae_development/backend/tests/test_agent_nodes.py`

**Interfaces:**
- Produces four async LangGraph node functions with signature `(state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]) -> dict[str, object]`.
- Each node constructs the existing strict Pydantic request from state IDs, invokes exactly one existing service, writes the strict Pydantic response to the request-local result sink, and returns only safe IDs and phase to checkpoint state.

- [ ] **Step 1: Write failing tests for each agent node**

  Assert service delegation, exact system/conversation/artifact selection, request-local response capture, safe state updates, provider error propagation, and absence of document or prompt content in returned state.

- [ ] **Step 2: Run the node tests and verify failure**

  Run: `uv run python -m unittest tests.test_agent_nodes -v`

- [ ] **Step 3: Implement `clarification_agent`**

  Delegate to `ClarificationService.generate`; capture the response in the result sink and return `question_batch_id` plus phase `waiting_for_answers`.

- [ ] **Step 4: Implement `understanding_agent`**

  Delegate to `UnderstandingService.generate`; capture the response in the result sink and return the message/artifact identifiers plus phase `understanding_completed`.

- [ ] **Step 5: Implement `context_package_agent`**

  Delegate to `ContextPackageService.generate`; capture the response in the result sink and return package/approval identifiers plus phase `waiting_for_approval`.

- [ ] **Step 6: Implement `context_chat_agent`**

  Delegate to `ContextChatService.respond`; capture the response in the result sink and return the governed response identifier plus phase `chat_completed` without changing lifecycle fields.

- [ ] **Step 7: Run node tests and lint**

  Run: `uv run python -m unittest tests.test_agent_nodes -v`

  Run: `uv run ruff check core/v1/services/agents/nodes tests/test_agent_nodes.py`

- [ ] **Step 8: Commit**

  Commit: `feat: add AIAE context agent nodes`

### Task 3: Durable Graph, Human Gates, and Resume Safety

**Files:**
- Create: `aiae_development/backend/core/v1/services/agents/graph.py`
- Modify: `aiae_development/backend/config/v1/database_config.py`
- Modify: `aiae_development/backend/fastapi_application.py`
- Test: `aiae_development/backend/tests/test_agent_graph.py`
- Test: `aiae_development/backend/tests/test_application.py`

**Interfaces:**
- Produces: `AgentGraphManager.connect()`, `AgentGraphManager.disconnect()`, `AgentGraphManager.invoke(...)`, `AgentGraphManager.resume_answers(...)`, `AgentGraphManager.resume_decision(...)`, `AgentGraphManager.stream(...)`, and singleton `agent_graph`.
- The graph routes `lifecycle`, `revision`, `chat`, `understanding`, and `context_package` operations.
- Internal answer gate calls `ClarificationService.save_answers` only after `interrupt()` resumes, captures its response in the request-local result sink, and checkpoints only its batch/message IDs.
- Internal decision gate calls `ContextApprovalService.decide` only after `interrupt()` resumes, captures its response in the request-local result sink, and checkpoints only decision/status IDs.

- [ ] **Step 1: Write failing graph tests with an in-memory checkpointer**

  Cover lifecycle topology, question interrupt, answer resume, automatic Understanding and Package generation, decision interrupt, approve-to-end, request-changes-to-revision-discussion, explicit revision generation, direct recovery operations, advisory chat, duplicate resume, and actor/workspace/system/version/conversation mismatch rejection.

- [ ] **Step 2: Run graph tests and verify failure**

  Run: `uv run python -m unittest tests.test_agent_graph -v`

- [ ] **Step 3: Implement graph topology and internal gates**

  Build `StateGraph(ContextAgentState, context_schema=AgentRuntimeContext)`. Use `interrupt()` and `Command(resume=...)`; never patch a whole state dictionary or call agent nodes manually outside graph execution.

- [ ] **Step 4: Implement thread isolation and idempotent resume checks**

  Validate checkpoint identity against runtime actor, workspace, system, version, and conversation before resuming. Keep delegated service authorization checks and use distinct lifecycle and chat thread IDs.

- [ ] **Step 5: Implement PostgreSQL checkpointer lifecycle**

  Add a safe psycopg connection-string builder to `DatabaseConfig`. `connect()` opens one `AsyncPostgresSaver`, calls `setup()`, compiles the graph once, and stores no plain-text DSN. `disconnect()` closes it.

- [ ] **Step 6: Wire graph startup and shutdown into FastAPI lifespan**

  Start the graph after the application database check and stop it before database disposal. On graph startup failure, clean up both resources and fail startup.

- [ ] **Step 7: Add restart and lifecycle cleanup tests**

  Test compile-once behavior, setup failure cleanup, shutdown cleanup, and resume using a fresh manager over the same checkpointer.

- [ ] **Step 8: Run graph/application tests and lint**

  Run: `uv run python -m unittest tests.test_agent_graph tests.test_application -v`

  Run: `uv run ruff check core/v1/services/agents/graph.py config/v1/database_config.py fastapi_application.py tests/test_agent_graph.py`

- [ ] **Step 9: Commit**

  Commit: `feat: add durable AIAE context graph`

### Task 4: Route Existing Context APIs Through LangGraph

**Files:**
- Modify: `aiae_development/backend/core/v1/api/context/clarification_api.py`
- Modify: `aiae_development/backend/core/v1/api/context/context_document_api.py`
- Modify: `aiae_development/backend/core/v1/api/context/context_chat_api.py`
- Modify: `aiae_development/backend/tests/test_clarification_api.py`
- Modify: `aiae_development/backend/tests/test_understanding_api.py`
- Modify: `aiae_development/backend/tests/test_context_package_api.py`
- Modify: `aiae_development/backend/tests/test_context_chat_api.py`

**Interfaces:**
- Existing route paths and `APIResponse[T]` models remain unchanged.
- Clarification generation invokes the lifecycle graph to the answer interrupt.
- Answer submission resumes the answer gate and runs to the Data Owner interrupt.
- Decision submission resumes the decision gate.
- Request changes records the review comment and returns phase `revision_discussion`; it does not generate or overwrite artifacts.
- `POST /{system_id}/conversations/{conversation_id}/context-package/revision` runs Understanding and Context Package generation from the latest governed evidence and creates a fresh pending approval.
- Understanding and Context Package endpoints invoke their recovery operation and stop after that agent.
- Context response invokes the chat operation with its isolated thread key.

- [ ] **Step 1: Add failing API compatibility tests**

  Assert unchanged response bodies/statuses, full answer-to-package continuation, approval/request-changes routing, no artifact mutation from chat alone, explicit revision creation with prior versions retained, provider/storage availability on resume, advisory-only chat, duplicate request behavior, and all review-focus mismatch cases.

- [ ] **Step 2: Run focused API tests and verify failure**

  Run: `uv run python -m unittest tests.test_clarification_api tests.test_understanding_api tests.test_context_package_api tests.test_context_chat_api -v`

- [ ] **Step 3: Replace direct service orchestration with graph calls**

  Preserve FastAPI dependency injection and response envelopes. Add a strict `ContextRevisionRequest` and return the existing `ContextPackageResponse` from the revision route. Read each route's Pydantic response from the request-local result sink. Add provider and storage dependencies to answer/decision routes because resumed downstream agents may call Gemini and artifact storage.

- [ ] **Step 4: Verify route modules remain focused and typed**

  Keep each API file below 200 lines. Move no business rules into API handlers.

- [ ] **Step 5: Run focused API tests and lint**

  Run: `uv run python -m unittest tests.test_clarification_api tests.test_understanding_api tests.test_context_package_api tests.test_context_chat_api -v`

  Run: `uv run ruff check core/v1/api/context tests/test_clarification_api.py tests/test_understanding_api.py tests/test_context_package_api.py tests/test_context_chat_api.py`

- [ ] **Step 6: Commit**

  Commit: `refactor: run context APIs through LangGraph`

### Task 5: Context Graph Event Stream

**Files:**
- Create: `aiae_development/backend/core/v1/api/context/agent_stream_api.py`
- Modify: `aiae_development/backend/core/fastapi_blueprint.py`
- Modify: `aiae_development/backend/model/api/v1/context.py`
- Create: `aiae_development/backend/tests/test_agent_stream_api.py`
- Modify: `aiae_development/backend/tests/test_application.py`

**Interfaces:**
- Produces an authenticated Context stream endpoint under the existing `/systems/{system_id}/conversations/{conversation_id}` scope.
- Request model selects a supported graph operation and supplies only the operation-specific IDs/payload.
- Response uses `text/event-stream` and emits stable event names from the approved specification.

- [ ] **Step 1: Write failing stream contract tests**

  Test event order including `revision_discussion`, `revision_started`, and `revision_completed`; interrupt events; completion/error events; disconnect cancellation; authorization; system/conversation isolation; unknown operation rejection; and payload redaction for documents, prompts, credentials, database URLs, and raw exceptions.

- [ ] **Step 2: Run stream tests and verify failure**

  Run: `uv run python -m unittest tests.test_agent_stream_api -v`

- [ ] **Step 3: Add strict stream request contracts**

  Add only the discriminated operation and fields needed by the existing graph operations. Reject extra fields using the existing strict request base.

- [ ] **Step 4: Implement the streaming route**

  Use `StreamingResponse`, consume `agent_graph.stream(...)`, map graph updates/interrupts to approved event names, encode JSON safely, and stop work when the client disconnects.

- [ ] **Step 5: Register the router and update the route inventory test**

  Import the router explicitly in `core/fastapi_blueprint.py`; do not register routes from package `__init__.py` files.

- [ ] **Step 6: Run stream/application tests and lint**

  Run: `uv run python -m unittest tests.test_agent_stream_api tests.test_application -v`

  Run: `uv run ruff check core/v1/api/context/agent_stream_api.py model/api/v1/context.py tests/test_agent_stream_api.py`

- [ ] **Step 7: Commit**

  Commit: `feat: stream AIAE context graph progress`

### Task 6: Full Regression and PostgreSQL Workflow Verification

**Files:**
- Modify if needed: `aiae_development/backend/.env.example`
- Modify if needed: `aiae_development/backend/README.md`
- Test: all backend tests

**Interfaces:**
- Produces a documented local run path using ADC and a restart-safe PostgreSQL workflow.
- Does not add or expose a service-account JSON key.

- [ ] **Step 1: Run the complete backend suite**

  Run: `uv run python -m unittest discover -s tests -v`

- [ ] **Step 2: Run full Ruff checks**

  Run: `uv run ruff check .`

- [ ] **Step 3: Verify the application migration remains application-only**

  Run: `uv run alembic upgrade head`

  Confirm LangGraph checkpoint tables are created only by `AsyncPostgresSaver.setup()` and are not added to the AIAE Alembic revision.

- [ ] **Step 4: Run a local PostgreSQL workflow smoke test**

  Start clarification, inspect the interrupt, restart the backend, submit all answers, verify Understanding and Context Package creation, restart again, approve, and confirm the system advances to Requirements without duplicate records.

- [ ] **Step 5: Verify chat isolation during an interrupt**

  While a second lifecycle thread waits for approval, call the Context chat route and confirm the lifecycle checkpoint remains at the decision gate.

- [ ] **Step 6: Verify the governed revision loop**

  Request changes, add chat evidence, confirm the current package remains unchanged, invoke Update Context Package, verify new immutable Understanding/Package/approval records, and approve the new exact revision.

- [ ] **Step 7: Document safe Gemini setup**

  Document `GEMINI_ENABLED`, project/location/model settings, and ADC provisioning without embedding credentials. Mark live Gemini verification blocked until the exposed key is revoked and replaced.

- [ ] **Step 8: Review the final diff for scope and secrets**

  Run: `git diff --check`

  Run: `git grep -n -E 'BEGIN PRIVATE KEY|private_key_id|client_email.*gserviceaccount' -- . ':!uv.lock'`

- [ ] **Step 9: Commit**

  Commit: `test: verify AIAE LangGraph workflow`
