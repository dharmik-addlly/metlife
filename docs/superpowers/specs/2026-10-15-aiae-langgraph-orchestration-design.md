# AIAE Context LangGraph Orchestration Design

## Purpose

Replace direct API-to-service sequencing for the AIAE Context stage with a
durable LangGraph workflow. The workflow must read uploaded evidence, ask all
required clarification questions, wait for human answers, generate the
Understanding and Context Package, and wait for the Data Owner to approve or
request changes.

The existing FastAPI contracts, governed database records, source validation,
Gemini provider, artifact storage, version locking, and audit trail remain the
authoritative implementation. LangGraph coordinates them; it does not duplicate
their business rules.

## Current Position

- Source upload and extraction are implemented.
- Clarification, grounded side chat, Understanding, Context Package, and Data
  Owner decision services are implemented and tested.
- Gemini is accessed through the provider-neutral `AIProvider` boundary and
  Vertex AI application-default credentials.
- The current APIs invoke each service directly. They do not yet share a durable
  workflow state or resume through a graph.
- The lead-nurturing backend contains a working LangGraph reference with
  PostgreSQL checkpoints and `interrupt()` / `Command(resume=...)`.

## Selected Approach

Use one thin, typed LangGraph orchestration layer around the existing services.
The graph has a Context lifecycle route and a Context chat route selected from
the requested operation.

This is preferred over moving business logic into graph nodes because the
current services already protect exact system versions, validate evidence,
avoid stale writes, record executions, and preserve atomic database changes.
It is also preferred over a display-only graph because the AIAE workflow needs
real pause, resume, and restart recovery.

The implementation will reuse the useful lead-nurturing patterns but will not
copy its large single graph or `StateGraph(dict)` design.

## Context Workflow

```text
Start
  -> Clarification Agent reads selected sources and conversation evidence
  -> Save one complete question batch
  -> Pause for human answers
  -> Human submits all required answers
  -> Understanding Agent creates the reviewed understanding
  -> Context Package Agent creates the package
  -> Pause for Data Owner decision
       -> Approve: record approval and move the system to Requirements
       -> Request changes: record comment and open revision discussion
  -> Update Context Package: create new Understanding and Package revisions
  -> Pause for Data Owner decision on the new exact revision
```

Clarification, Understanding, and Context Package are Gemini-backed agent
steps. Human answers and the Data Owner decision are human steps. Gemini never
approves work or changes the lifecycle stage.

For the current pilot, the same authenticated person completes the
clarification answers and the Data Owner decision. A resumed lifecycle must
therefore match the checkpoint's actor, workspace, system, version, and
conversation before it can continue. A future multi-reviewer model can replace
this rule with explicit task assignment.

If changes are requested, the graph does not invent a correction. It records
the review comment, reopens Context, and ends the current approval run in a
`revision_discussion` phase. The side chat opens with that comment as governed
evidence. Users can discuss the change, answer follow-up questions, or attach
new files without silently changing the package shown on the main screen.

An explicit **Update Context Package** action starts the revision route. It uses
the latest selected documents, clarification answers, chat messages, and review
comment to create a new Understanding and Context Package revision. The main
screen then shows the newest draft, while prior revisions remain available for
history. The new package receives its own pending approval and the lifecycle
cannot advance until a Data Owner approves that exact revision.

## Side Conversation Route

The side chat uses a separate route in the same graph:

```text
Validate latest user message
  -> Load current governed evidence
  -> Clarification Agent answers with citations
  -> Save the response and execution record
  -> End
```

This route can explain documents, identify missing answers, and explain a
conflict. It cannot answer formal clarification questions on behalf of the
user, approve a package, advance the lifecycle, or mutate a Context Package.
Chat becomes revision evidence only when the user invokes **Update Context
Package**.

## Components

### Typed State

`ContextWorkflowState` is a `TypedDict`. It stores identifiers and workflow
results only:

- workspace, system, system-version, conversation, and actor IDs
- selected artifact IDs
- correlation ID
- current phase
- question batch ID
- Understanding and Context Package artifact IDs
- approval decision and review comment
- last execution ID and safe error code

It does not store uploaded file contents, prompts, credentials, access tokens,
or full generated documents. Those remain in governed application storage.

Each invocation also receives a request-local result sink through runtime
context. Nodes place their strict Pydantic API result in that sink so existing
routes can return it without adding generated content to checkpoint state. The
sink, database session, principal, provider, and storage client are never
checkpointed.

### Graph Nodes

Each Gemini agent has one file and delegates to an existing domain service:

- `clarification_agent`
- `understanding_agent`
- `context_package_agent`
- `context_chat_agent`

Human-answer and Data Owner decision gates are small internal graph functions.
They call `interrupt()` and route the resumed value, but they are not agents and
do not need separate files. Agent functions return partial typed-state updates.
Routing contains only graph decisions, not database or Gemini logic.

### Runtime and Checkpoints

The application owns one async LangGraph PostgreSQL checkpointer for its
lifetime. Startup initializes the standard LangGraph checkpoint tables with
`AsyncPostgresSaver.setup()`; shutdown closes the connection cleanly.

The lifecycle checkpoint thread key is derived from the Context conversation
UUID. Chat uses a different key derived from the same conversation UUID. This
prevents chat from resuming a lifecycle graph that is waiting for answers or a
decision.

Application tables remain the source of truth. Checkpoints make execution
resumable but never replace `executions`, `messages`, `artifacts`, `approvals`,
or audit records.

### API Integration

Existing endpoint paths and response models remain compatible.

- Generate clarifications starts or continues the Context graph until the
  answer interrupt.
- Save answers validates and persists the complete batch, then resumes the
  graph through Understanding and Context Package until the decision interrupt.
- The explicit Understanding and Context Package endpoints remain available
  for retry and operational recovery, routed through the same graph nodes.
- The decision endpoint validates the Data Owner and package before resuming
  with `approve` or `request_changes`.
- The response endpoint invokes the chat route of the same graph.
- A revision endpoint backs **Update Context Package** and runs Understanding
  followed by Context Package generation against the latest governed evidence.
- A Context stream endpoint emits safe graph progress events for the frontend.

No new public workflow-control API is required.

## Dependency Injection

Graph nodes receive request-scoped dependencies through LangGraph runtime
context: SQLAlchemy session, current principal, AI provider, artifact storage,
and correlation ID. These objects are not checkpointed.

Gemini remains configured in `metiq_config.py`. The graph does not create a
second Gemini client. The current request-scoped provider is used by all agent
nodes and closed by the existing dependency.

## Transactions, Retries, and Idempotency

- Gemini and object-storage network calls do not run inside long database
  transactions.
- Existing exact-version locks and input fingerprints continue to reject stale
  evidence.
- Durable IDs in graph state allow a resumed node to locate an existing result
  instead of creating duplicates.
- A repeated answer submission, decision, or graph resume returns the existing
  governed result or a clear conflict; it does not duplicate records.
- Transient provider failures may be retried at the graph node boundary.
  Validation, authorization, stale evidence, and safety failures are not
  retried automatically.
- Unexpected failures remain visible, while the execution record stores a safe
  error code rather than credentials or provider response content.

## Security

- Google credentials are loaded only through application-default credentials.
- No service-account JSON or private key is committed, logged, checkpointed, or
  accepted in an API request.
- The private key pasted in chat is considered compromised and must be revoked
  before any live Gemini verification.
- Existing role checks, Data Owner approval checks, artifact scan rules, and
  workspace/system scoping continue to apply inside the delegated services.

## Scope Boundary

This change implements the real LangGraph workflow for the currently built
Context stage. On approval it hands off to the existing Requirements stage.
It does not create placeholder agents for Requirements, Data, Design, Plan,
Build, Test, User Testing, Handover, or Monitor. Those stages can be added later
as tested subgraphs when their domain services exist.

## File Structure

```text
core/v1/services/agents/
  __init__.py
  state.py                     typed LangGraph state
  graph.py                     topology, gates, routing, checkpoints and runtime
  nodes/
    __init__.py
    clarification_agent.py     generate governed question batches
    understanding_agent.py     create understanding from sources and answers
    context_package_agent.py   create the review package
    context_chat_agent.py      answer from governed Context evidence

core/v1/api/context/
  agent_stream_api.py          stream safe graph progress events
```

Existing Context API modules receive the graph runtime dependency and preserve
their current response envelopes.

The stream emits only stable event names and safe identifiers:

- `clarification_started`
- `clarification_completed`
- `waiting_for_answers`
- `understanding_started`
- `understanding_completed`
- `context_package_completed`
- `waiting_for_approval`
- `revision_discussion`
- `revision_started`
- `revision_completed`
- `workflow_completed`
- `workflow_failed`

## Verification

Tests must cover:

- graph topology and typed state updates
- pause after question generation and resume after complete answers
- automatic Understanding and Context Package generation after answer resume
- pause for Data Owner decision
- approve transition to Requirements
- request changes ends the approval run in revision discussion without changing
  existing artifacts
- chat messages alone do not mutate Understanding or Context Package artifacts
- Update Context Package creates new immutable Understanding, Package, and
  pending-approval revisions while retaining the prior versions
- restart recovery using a persistent checkpointer
- duplicate and stale resume protection
- cross-system and cross-version isolation
- Gemini timeout, invalid response, and authentication failure behavior
- side chat remaining advisory only
- chat cannot resume a lifecycle interrupt
- stream event ordering and secret-safe event payloads
- unchanged API response contracts
- no secrets or full source contents in checkpoint state

The full backend test suite, Ruff checks, Alembic application migration check,
and a local PostgreSQL workflow smoke test must pass. A live Gemini smoke test
is performed only after a replacement credential is provisioned safely.
