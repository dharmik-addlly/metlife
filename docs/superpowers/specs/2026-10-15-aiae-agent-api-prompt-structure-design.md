# AIAE Agent API and Prompt Structure

## Purpose

Simplify the AIAE agent boundary so adding lifecycle agents does not require
adding API modules. Keep all formal workflow commands behind one streaming API,
keep advisory conversation behind one chat API, and store each agent prompt in
an editable Markdown file.

This refactor changes transport and file organization only. Existing governed
records, authorization, exact-version checks, LangGraph checkpoints, human
interrupts, Gemini structured outputs, artifact storage and audit behavior
remain authoritative.

## Approved Principles

- APIs represent user-facing workflows, not individual agents.
- Formal agent work uses one streaming endpoint.
- Advisory side conversation uses one separate endpoint and graph thread.
- Future lifecycle stages add graph nodes and workflow actions, not API files.
- Every Gemini-backed agent owns one complete Markdown prompt.
- Prompt folders do not repeat `context` or `v1`.
- Resource APIs for systems, conversations, messages, files and access remain
  separate because they are not agent operations.

## Target Structure

```text
core/v1/api/agents/
  agent_stream_api.py
  agent_chat_api.py

core/v1/services/agents/
  graph.py
  state.py
  workflow_service.py
  provider_contracts.py
  schemas.py
  prompt_loader.py
  prompts/
    clarification_agent.md
    understanding_agent.md
    context_package_agent.md
    context_chat_agent.md
  nodes/
    clarification_agent.py
    understanding_agent.py
    context_package_agent.py
    context_chat_agent.py

core/v1/integrations/gemini/
  provider.py
  dependency.py
```

The current `core/v1/ai` package is removed after its provider boundary,
schemas and Gemini implementation move to these clearer ownership locations.

## Prompt Files

Each Markdown file contains the complete system instruction for exactly one
agent, including its purpose, evidence boundary, allowed behavior, prohibited
behavior and output requirements. Prompts do not rely on hidden fragments from
another file.

`prompt_loader.py` reads only known prompt names from the fixed prompts
directory, rejects missing or empty files and caches validated content. API
requests cannot supply prompt paths or prompt text.

The existing configured `prompt_version` values continue to be stored on
executions for audit reporting. Git history records the exact Markdown change.
No directory-level prompt version is required.

## Formal Workflow API

```http
POST /api/v1/systems/{system_id}/conversations/{conversation_id}/agent-stream
Accept: text/event-stream
Content-Type: application/json
```

The request is a strict discriminated union using `action`. Context supports:

- `start_context`: generate the complete clarification batch and wait for
  answers.
- `submit_answers`: save the complete answer batch, generate Understanding and
  Context Package, then wait for a decision.
- `decide_context_package`: approve the exact package or request changes.
- `revise_context_package`: generate new immutable Understanding and Context
  Package revisions from the latest governed evidence.
- `retry_current_step`: retry the server-determined current agent step without
  letting the client select an arbitrary graph node.

Each action accepts only its required identifiers and payload. Unknown and
extra fields are rejected. The workflow service resolves the authenticated
workspace, system, exact system version and conversation before invoking or
resuming the graph.

The endpoint emits the existing safe event vocabulary and identifiers. It
never emits document bodies, prompts, credentials, database URLs or raw
exceptions. The UI refreshes governed messages and artifacts after completion
instead of receiving generated document content through the event stream.

## Advisory Chat API

```http
POST /api/v1/systems/{system_id}/conversations/{conversation_id}/agent-chat
Content-Type: application/json
```

The chat API invokes the isolated Context chat graph thread and returns the
saved agent message in the standard API response envelope. It may explain
evidence, missing answers and conflicts. It cannot submit formal answers,
approve work, alter a Context Package or advance the lifecycle.

Chat messages become revision evidence only when the user explicitly invokes
`revise_context_package` through the formal workflow endpoint.

## Workflow Service

`workflow_service.py` replaces `invocation.py`. It owns:

- exact-scope conversation loading;
- checkpoint-safe state creation;
- request-scoped runtime dependency creation;
- action-to-graph invoke or resume dispatch;
- action-specific result validation; and
- safe event mapping for streaming transport.

The API layer validates HTTP input and delegates to the workflow service. The
formal endpoint streams events and the chat endpoint returns JSON. Neither API
constructs LangGraph state or knows node names.

## Removed Agent Routes

These modules and their routes are removed:

```text
core/v1/api/context/clarification_api.py
core/v1/api/context/context_document_api.py
core/v1/api/context/context_chat_api.py
core/v1/api/context/agent_stream_api.py
core/v1/services/agents/invocation.py
```

The static prototype is not connected to these backend routes, so the refactor
does not require a compatibility period. Existing backend tests are migrated
to the two approved agent endpoints. No aliases or deprecated duplicate routes
remain.

## Security and Failure Handling

- The same authenticated pilot user must match the lifecycle checkpoint when
  submitting answers and deciding a package.
- Role checks remain inside governed domain services.
- Chat and lifecycle checkpoint thread IDs remain separate.
- Disconnecting the event stream closes iteration and stops further work where
  cancellation is possible.
- Domain errors occurring before streaming retain their HTTP status.
- Failures after streaming starts emit only `workflow_failed` with a safe code.
- Gemini continues to use application-default credentials; credentials are not
  accepted through prompts, requests or graph state.

## Verification

Tests must prove:

- every agent loads its own non-empty Markdown prompt;
- prompt traversal and unknown prompt names are rejected;
- Gemini requests receive the correct agent prompt and prompt version;
- only the two agent endpoints appear in OpenAPI;
- every formal action routes to the correct graph invoke or resume operation;
- strict action payloads reject unrelated fields;
- SSE event order, redaction and disconnect cancellation remain correct;
- chat remains isolated and cannot resume lifecycle interrupts;
- request changes and explicit revision preserve immutable artifacts;
- no imports or files remain under `core/v1/ai`; and
- the complete backend suite and Ruff checks pass.
