# AIAE Code Change Agent Blueprint

Date: 2026-10-12

Purpose: define the minimum useful backend architecture for AIAE, a FastAPI-based agent that turns blueprints, prototypes, and product requests into safe, reviewable code changes.

## Core Decision

AIAE should use:

```text
FastAPI backend
+ AIAE-owned agent runs and workspaces
+ REA-style evidence/tool contracts
+ reverse-skill-style playbooks
+ human approval gates
```

AIAE should not use OpenHands SDK, OpenHands server, OpenHands packages, Codex app internals, or any external agent runtime as a dependency. OpenHands is only a reference for patterns we implement ourselves.

AIAE should not clone OpenHands, REA, Codex, or any UI-heavy agent product. It should keep only what helps convert product intent into code changes.

## Product Flow

```text
User provides blueprint/prototype/request
  -> AIAE parses structured requirements
  -> AIAE indexes the target repo
  -> AIAE creates an implementation plan
  -> human approves the plan
  -> AIAE creates an isolated worktree
  -> AIAE edits code through controlled tools
  -> AIAE runs checks
  -> AIAE records evidence
  -> AIAE presents a reviewable change set
  -> human approves, requests changes, or rejects
```

The rule: AI prepares; humans approve.

## MVP Scope

Build only this first:

- Project and repository registration.
- Blueprint/prototype upload or text input.
- Requirement extraction.
- Repository indexing.
- Agent run creation.
- Event log.
- Isolated git worktree per run.
- Implementation plan generation.
- Plan approval gate.
- Controlled file patching.
- Test/lint command execution.
- Evidence records.
- Diff/change-set review endpoint.
- Run status and event streaming.

Skip for MVP:

- Full desktop app.
- Marketplace.
- Multi-agent orchestration.
- Cloud sandbox.
- Deployment.
- Autonomous merging.
- Browser automation.
- Broad network access.

## Backend Layout

Target structure:

```text
aiae_development/backend/app/
  main.py
  api/v1/routes/
    health.py
    projects.py
    blueprints.py
    runs.py
    events.py
    approvals.py
    changes.py
    evidence.py
    workspaces.py
  core/
    settings.py
    logging.py
    security.py
  db/
    session.py
    migrations/
  domain/
    projects.py
    blueprints.py
    requirements.py
    runs.py
    events.py
    workspaces.py
    tools.py
    approvals.py
    changes.py
    evidence.py
  services/
    blueprint_parser.py
    repo_indexer.py
    agent_orchestrator.py
    planning_service.py
    workspace_service.py
    tool_executor.py
    code_edit_service.py
    test_runner.py
    evidence_service.py
    approval_service.py
    security_policy.py
  agents/
    runtime.py
    router.py
    prompts/
    skills/
      feature_build.md
      prototype_change.md
      api_change.md
      data_model_change.md
      debug_fix.md
      code_review.md
  tools/
    filesystem.py
    search.py
    git.py
    shell.py
    tests.py
    blueprint.py
```

## Data Model

### `projects`

```text
id
name
description
repo_path
default_branch
created_at
updated_at
```

### `blueprints`

```text
id
project_id
source_type
title
content_text
source_path
parsed_json
created_at
```

### `requirements`

```text
id
project_id
blueprint_id
requirement_type
title
description
acceptance_criteria_json
priority
status
created_at
updated_at
```

### `agent_runs`

```text
id
project_id
blueprint_id
status
intent
active_skill
model_name
state_json
created_at
updated_at
completed_at
```

Recommended statuses:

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

### `agent_events`

This is the source of truth.

```text
id
run_id
parent_id
sequence
event_type
source
payload_json
created_at
```

### `run_workspaces`

```text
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

### `tool_invocations`

```text
id
run_id
event_id
tool_name
input_json
risk_level
status
started_at
finished_at
```

### `evidence_records`

```text
id
run_id
tool_invocation_id
evidence_type
title
summary
artifact_path
payload_json
created_at
```

### `change_sets`

```text
id
run_id
title
summary
diff_text
status
created_at
updated_at
```

### `file_changes`

```text
id
change_set_id
file_path
change_type
before_hash
after_hash
diff_hunk
requirement_id
created_at
```

### `approval_gates`

```text
id
run_id
gate_type
status
requested_by
approved_by
comment
created_at
resolved_at
```

Gate types:

```text
context_approval
plan_approval
build_approval
test_approval
release_approval
```

## API Routes

### Projects

```text
POST /api/v1/projects
GET  /api/v1/projects
GET  /api/v1/projects/{project_id}
```

### Blueprints

```text
POST /api/v1/projects/{project_id}/blueprints
GET  /api/v1/blueprints/{blueprint_id}
GET  /api/v1/blueprints/{blueprint_id}/requirements
```

### Runs

```text
POST /api/v1/projects/{project_id}/runs
GET  /api/v1/runs/{run_id}
POST /api/v1/runs/{run_id}/pause
POST /api/v1/runs/{run_id}/resume
POST /api/v1/runs/{run_id}/cancel
```

### Events

```text
GET /api/v1/runs/{run_id}/events
GET /api/v1/runs/{run_id}/events/stream
```

Use SSE first. Add WebSocket later only if the UI needs bidirectional live controls.

### Changes And Evidence

```text
GET /api/v1/runs/{run_id}/diff
GET /api/v1/runs/{run_id}/changes
GET /api/v1/runs/{run_id}/evidence
```

### Approvals

```text
POST /api/v1/runs/{run_id}/approvals/{gate}/approve
POST /api/v1/runs/{run_id}/approvals/{gate}/request-changes
POST /api/v1/runs/{run_id}/approvals/{gate}/reject
```

## Agent Run Loop

```text
1. Load project, blueprint, repo config, and run state.
2. Append system event if missing.
3. Parse blueprint into requirements.
4. Index repository context.
5. Select skill/playbook.
6. Generate plan.
7. Create plan approval gate and stop.
8. On approval, create or reuse run worktree.
9. Execute tool calls with risk classification.
10. Append observations and evidence.
11. Run checks.
12. Build change set and diff.
13. Create build approval gate and stop.
```

Stop conditions:

- Human approval required.
- Run completed.
- Run cancelled.
- Tool risk blocked.
- Repeated loop detected.
- Test/build failure needs human decision.
- Context or repo state is insufficient.

## Tool Contracts

Every tool returns:

```text
status
summary
data
evidence
limitations
errors
```

Minimum tools:

| Tool | Input | Output |
| --- | --- | --- |
| `inspect_repository` | repo path | stack, commands, routes, tests, config |
| `search_code` | query, paths | matching files/snippets |
| `read_file` | path | content, hash |
| `apply_patch` | path, patch | updated file, diff, before/after hashes |
| `run_shell` | command | stdout/stderr, exit code, duration |
| `run_tests` | command/profile | pass/fail, logs, failing tests |
| `git_diff` | worktree path | diff text, changed files |
| `parse_blueprint` | source content/path | requirements, screens, APIs, entities |
| `request_approval` | gate, message | approval gate record |

## Security Rules

Default policy:

| Action | Policy |
| --- | --- |
| Read inside run worktree | Allow |
| Search inside run worktree | Allow |
| Patch files after plan approval | Allow |
| Run known test/lint commands | Allow |
| Delete files | Confirm |
| Install packages | Confirm |
| Network access | Confirm |
| Read secrets | Block unless explicitly scoped |
| Deploy or merge | Block in MVP |

Every shell command must have:

- Timeout.
- Working directory.
- Output limit.
- Allowlist or explicit approval.
- Captured evidence record.

## Evidence Rules

Each final change should link:

- Requirement ID.
- Files changed.
- Patch or diff.
- Tool invocation.
- Test/check result.
- Known limitations.
- Human approval gate.

Evidence is not optional. It is what makes AIAE reviewable.

## Skill Playbooks

Initial skills:

| Skill | Use |
| --- | --- |
| `feature_build` | Build new feature from blueprint |
| `prototype_change` | Change UI or flow from prototype |
| `api_change` | Add or modify backend endpoints |
| `data_model_change` | Add tables/models/migrations |
| `debug_fix` | Fix failing tests or runtime issues |
| `code_review` | Review AIAE-generated diff before approval |

Each skill must define:

- Trigger.
- Required inputs.
- Allowed tools.
- Approval gates.
- Evidence required.
- Done criteria.

## Implementation Milestones

### 1. Foundation

- Create tables.
- Add project/blueprint/run APIs.
- Add event log service.
- Add SSE event stream.

### 2. Workspace Isolation

- Create git worktree per run.
- Record branch/base ref.
- Add cleanup status.

### 3. Blueprint Parsing

- Parse markdown, HTML prototype, and text requirements.
- Store requirements and acceptance criteria.

### 4. Repository Indexing

- Detect stack.
- Detect routes/components/tests.
- Detect commands from package files and config.

### 5. Planning

- Select skill.
- Generate implementation plan.
- Create approval gate.

### 6. Code Changes

- Apply patches only through tool executor.
- Capture before/after hashes.
- Store file changes.

### 7. Verification

- Run allowlisted checks.
- Store logs and summaries.
- Mark failures as evidence, not hidden errors.

### 8. Review Package

- Return diff, changed files, requirement trace, evidence, and approval status.

## Recommended Python Dependencies

```text
fastapi
uvicorn
sqlalchemy
alembic
pydantic
pydantic-settings
httpx
python-multipart
gitpython
aiofiles
redis
celery or arq
pytest
ruff
```

Use Postgres for persistent data. Use Redis or the database for run queues depending on how simple the first version should be.

## First Build Target

Build this endpoint path first:

```text
POST /api/v1/projects
POST /api/v1/projects/{project_id}/blueprints
POST /api/v1/projects/{project_id}/runs
GET  /api/v1/runs/{run_id}/events
GET  /api/v1/runs/{run_id}/diff
POST /api/v1/runs/{run_id}/approvals/plan_approval/approve
```

The first successful demo should:

1. Accept a blueprint.
2. Extract requirements.
3. Inspect a repo.
4. Generate a plan.
5. Wait for plan approval.
6. Create a worktree.
7. Apply one safe patch.
8. Run one check.
9. Show diff and evidence.

## Final Rule

Only build features that help AIAE safely move from blueprint/prototype input to reviewable code changes. Everything else waits.
