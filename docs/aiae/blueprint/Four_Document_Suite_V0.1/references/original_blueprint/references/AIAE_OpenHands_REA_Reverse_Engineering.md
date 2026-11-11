# AIAE Pattern Extraction

Date: 2026-10-12

Purpose: keep only the external patterns that help build AIAE's own FastAPI code-change agent.

## Build Decision

Use this split:

```text
AIAE FastAPI backend
+ AIAE-owned agent runtime
+ AIAE-owned isolated workspaces
+ AIAE-owned event stream
+ REA-style evidence records
+ reverse-skill-style playbooks
```

Do not use OpenHands SDK, OpenHands server, OpenHands packages, or OpenHands runtime code in AIAE. Treat OpenHands only as an architecture reference.

Do not build a full OpenHands clone. AIAE should be a focused blueprint/prototype-to-code-change system implemented in its own FastAPI backend.

## Patterns To Implement Ourselves

| Reference | Pattern to implement inside AIAE | Do not use |
| --- | --- | --- |
| OpenHands observed backend design | Agent run state, event log, tool execution, workspace isolation, confirmation policy | OpenHands SDK/server/runtime packages |
| OpenHands observed API design | REST route shape, run event stream, cancellation semantics | Complete API clone |
| OpenHands observed tool design | File edit, shell, git, test execution concepts | OpenHands tool implementations |
| OpenHands observed UI design | UI state fed by backend/session events | Agent Canvas, Electron, desktop packaging |
| REA | Evidence IDs, structured observations, limitations, integrity checks | Reverse-engineering domain tools not needed by AIAE |

## REA Evidence Kept

REA was executed against OpenHands JavaScript/TypeScript surfaces only to understand useful client/UI boundaries. This does not mean AIAE should import or depend on OpenHands code.

```bash
npx -y rea-agents@latest analyze-javascript-application \
  /tmp/aiae-openhands-analysis-1791778132/software-agent-sdk/clients/typescript \
  --format json \
  --full-output \
  > /tmp/aiae-rea-openhands-evidence/software-agent-sdk-typescript-client.json

npx -y rea-agents@latest analyze-javascript-application \
  /tmp/aiae-openhands-analysis-1791778132/OpenHands \
  --format json \
  --full-output \
  > /tmp/aiae-rea-openhands-evidence/openhands-agent-canvas.json
```

| Target | Evidence ID | AIAE use |
| --- | --- | --- |
| TypeScript client | `ev_31fea93ee2f94f9b92fc5bc57c9670655549015443b5b28121ca2f8368d02282` | Later, implement AIAE's own typed client around backend events, files, health, and downloads |
| Agent Canvas UI | `ev_ac63adce1ddabb3d46292bfea0bf6880816272e8fa2ae6dafe07822731df8da0` | Implement AIAE's own UI state model fed by backend/session events |

Both REA outputs had zero integrity contradictions.

Important: REA did not analyze Python runtime behavior. Any Python-side observations are reference-only patterns, not code or dependencies to reuse.

## AIAE Runtime Model

Use AIAE's own term: "agent run".

```text
Project
  -> Blueprint
  -> AgentRun
  -> RunWorkspace
  -> EventLog
  -> ToolInvocation
  -> EvidenceRecord
  -> ChangeSet
  -> ApprovalGate
```

Required run states:

```text
created
indexing_context
understanding_blueprint
planning
awaiting_plan_approval
editing_code
running_checks
awaiting_build_approval
completed
paused
blocked
failed
cancelled
stuck
```

## Agent Loop To Implement

```text
1. Create agent_run.
2. Create isolated git worktree.
3. Append SystemPromptEvent.
4. Parse blueprint into requirements.
5. Index repository context.
6. Generate implementation plan.
7. Stop for plan approval.
8. Execute approved file edits through patch tool.
9. Run checks with timeout and output limits.
10. Record evidence for each action.
11. Produce diff/change_set.
12. Stop for build/review approval.
```

This is the core AIAE flow. Everything else is secondary.

## Event Log

Keep `agent_events` as the source of truth.

```text
agent_events
  id
  run_id
  parent_id
  sequence
  event_type
  source
  payload_json
  created_at
```

Minimum event types:

| Event | Purpose |
| --- | --- |
| `SystemPromptEvent` | Active agent instructions and playbook |
| `UserMessageEvent` | Human request, answer, or approval note |
| `BlueprintParsedEvent` | Extracted goals, requirements, screens, APIs, entities |
| `RequirementEvent` | Requirement created, updated, or linked |
| `PlanEvent` | Proposed implementation plan |
| `ApprovalEvent` | Human approval or change request |
| `ActionEvent` | Proposed or executed tool call |
| `ObservationEvent` | Tool result |
| `CodePatchEvent` | File diff or patch result |
| `TestResultEvent` | Lint/test/build result |
| `SecurityEvent` | Risk classification or blocked action |
| `StateUpdateEvent` | Run status transition |
| `ErrorEvent` | Recoverable or fatal failure |

## Tools To Build First

| Tool | Why AIAE needs it |
| --- | --- |
| `inspect_repository` | Detect stack, routes, tests, build commands |
| `search_code` | Find candidate files before editing |
| `read_file` | Give model exact source context |
| `apply_patch` | Make controlled code edits |
| `run_shell` | Execute allowlisted commands |
| `run_tests` | Run project checks with captured evidence |
| `git_diff` | Generate reviewable diff |
| `parse_blueprint` | Convert prototype/docs into structured requirements |
| `record_evidence` | Persist proof for decisions and outputs |
| `request_approval` | Stop at human gates |

Do not give broad shell access first. Prefer narrow tools, explicit inputs, timeouts, and evidence output.

## Workspace Rule

Every AIAE run must use its own worktree.

```text
run_workspaces
  id
  run_id
  source_repo_path
  worktree_path
  base_ref
  branch_name
  status
  created_at
  cleaned_at
```

Rules:

- Never edit the original workspace directly.
- Record base ref and generated branch name.
- Keep cleanup explicit.
- Store file hashes before and after edits where possible.

## Risk And Approval

AIAE should implement its own confirmation model with product approval gates.

| Action | Default AIAE policy |
| --- | --- |
| Read files inside worktree | Allow |
| Search code inside worktree | Allow |
| Edit files after plan approval | Allow |
| Delete files | Require human confirmation |
| Install dependencies | Require human confirmation |
| Network access | Require human confirmation |
| Secrets access | Block unless explicitly scoped |
| Deploy/release | Block in MVP |

Product gates:

```text
context_approval
plan_approval
build_approval
test_approval
release_approval
```

## FastAPI Routes To Start With

```text
POST /api/v1/projects
POST /api/v1/projects/{project_id}/blueprints
POST /api/v1/projects/{project_id}/runs
GET  /api/v1/runs/{run_id}
GET  /api/v1/runs/{run_id}/events
GET  /api/v1/runs/{run_id}/events/stream
GET  /api/v1/runs/{run_id}/diff
GET  /api/v1/runs/{run_id}/evidence
POST /api/v1/runs/{run_id}/pause
POST /api/v1/runs/{run_id}/resume
POST /api/v1/runs/{run_id}/cancel
POST /api/v1/runs/{run_id}/approvals/{gate}/approve
POST /api/v1/runs/{run_id}/approvals/{gate}/request-changes
```

Use Server-Sent Events first. Add WebSocket later only when bidirectional UI control is needed.

## Backend Modules

```text
aiae_development/backend/app/
  agents/
    runtime.py
    router.py
    roles.py
    skills/
  domain/
    runs.py
    events.py
    tools.py
    workspaces.py
    approvals.py
  services/
    agent_orchestrator.py
    event_log.py
    workspace_service.py
    tool_executor.py
    security_policy.py
    approval_service.py
    evidence_service.py
    repo_indexer.py
    blueprint_parser.py
  tools/
    filesystem.py
    git.py
    shell.py
    tests.py
    blueprint.py
  api/v1/routes/
    runs.py
    events.py
    approvals.py
    evidence.py
    workspaces.py
```

## MVP Implementation Order

1. Database tables: `agent_runs`, `agent_events`, `run_workspaces`, `tool_invocations`, `evidence_records`, `approval_gates`, `change_sets`, `file_changes`.
2. Worktree creation service.
3. Event log append/read APIs.
4. Blueprint parser.
5. Repo indexer.
6. Plan generator with approval gate.
7. Patch tool with diff evidence.
8. Test runner with captured logs.
9. Run event stream.
10. Review package endpoint.

## Final AIAE Rule

Keep external repos as references only. Build AIAE's own FastAPI runtime, tools, event log, workspaces, approvals, and evidence system.
