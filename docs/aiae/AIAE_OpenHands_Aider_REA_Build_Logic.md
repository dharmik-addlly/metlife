# AIAE code-change and build logic

Continued from the [engineering approach](AIAE_OpenHands_Aider_REA_Engineering_Approach.md).

## 6. Code change and accuracy logic

### 6.1 One governed run

```text
approved context + requirements + design + tool access
  -> snapshot base commit and source hashes
  -> investigate repo and produce evidence-backed file candidates
  -> produce plan with requirement-to-file-to-test mapping
  -> human plan decision
  -> create isolated worktree and apply scoped patches
  -> validate syntax, type checks, lint, unit/contract tests, security scans
  -> bounded repair on the same worktree
  -> diff and evidence pack
  -> human PR/build decision -> required CI/SIT/UAT route
```

The [v2.2 blueprint](blueprint/V2.2/AIAE%20Lead%20Nurturing%20Platform%20%E2%80%93%20Regional%20Pilot%20Blueprint%20v2.2.html) requires approved context, design, plan, scoped repo/DevOps access, PR/CI checks, and human SIT/UAT/acceptance decisions. AIAE may draft manual IT requests but must not represent those requests as API completed. Real MetIQ/system calls need their own access and approval; synthetic tests do not prove real connectivity.

### 6.2 Patch transaction

For each proposed file change:

1. Check the path is inside the run worktree and allowlist; reject symlink escapes, generated secrets, unapproved dependency/lockfile changes, and files outside plan scope.
2. Compare current file SHA-256 with the hash used to construct the edit prompt. A mismatch means **re-read and re-plan**, not blind application.
3. Parse a structured patch; require exact context matches and reject ambiguous matches. Aider's edit-block implementation is useful here, but AIAE should not silently search another file when a match fails. Return a typed `PATCH_CONTEXT_MISMATCH` observation.
4. Apply atomically to the worktree; record pre/post hashes, patch, tool version, model/prompt version, requirement IDs, and actor/run IDs.
5. Recompute diff and assert only approved paths changed. Preserve a rollback point.

```text
apply_patch(plan_id, base_sha, path, expected_file_hash, patch)
  -> validate scope and hash
  -> parse and exact-match
  -> write atomically
  -> record PatchApplied or PatchRejected event
```

### 6.3 Verification and repair

Use a fixed check profile per repository: formatter/syntax, static types, lint, affected unit tests, contract tests, full CI as required, secret scan, dependency and policy scan. Build key acceptance and contract tests from approved requirements before seeing the generated patch, so a test does not simply mirror the implementation. Capture command, exit code, bounded logs, duration, tool version, environment, and affected requirement IDs. Tests on a worktree prove only that checked behavior passed in that environment.

Feed the **relevant failing output** and exact changed code back to the editor for at most two automatic repair attempts initially. Stop on repeated identical failure, no diff progress, new failures outside scope, or context exhaustion. OpenHands has a [stuck detector](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/conversation/stuck_detector.py); Aider's [base coder](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/base_coder.py) reflects lint/test errors into the next turn. The two-attempt ceiling is an **AIAE proposal**, not a claim about their defaults.

Accuracy is a release decision supported by multiple checks, not a single model confidence number:

| Failure mode | AIAE control | Evidence to retain |
| --- | --- | --- |
| Wrong requirement | Exact approved requirement version and human plan review | Requirement ID, approval, plan version. |
| Wrong file/context | Repo index plus full file read and hash match | Base SHA, path, symbol, file hash. |
| Invalid or unintended edit | Structured patch, exact match, path allowlist, diff scope | Patch outcome, changed paths, before/after hashes. |
| Broken behavior | Tests and contract checks tied to acceptance criteria | Test command, result, log artifact, environment. |
| Regressions | Affected tests plus required full CI; human review | CI run, comparison, review decision. |
| Hallucinated completion | Require evidence link for every claimed acceptance result | Claim-to-evidence matrix; unknown stays unknown. |
| Unsafe action | Policy before tool execution and human gate for sensitive steps | Policy decision, actor, permission scope. |

No tool can guarantee correctness. The acceptance report must distinguish `passed`, `failed`, `not_run`, and `blocked`, with a reason and evidence link for each requirement. Do not label `not_run` as passed.

### 6.4 Concrete AIAE coding-agent loop

This is the OpenHands reasoning/action pattern translated into an AIAE-owned state machine. The model proposes actions; the AIAE runtime decides what can execute. The model never directly owns a shell or the approval record.

```text
create run from approved system_version + requirement_set + plan_version
assert approvals are valid for these exact versions and scope
assert repository/tool grants are valid
create worktree from pinned base_sha; snapshot tracked files and hashes
load role profile + approved context + selected repo facts

for approved task in plan dependency order:
    select specialist role and its allowed files/tools/check profile
    while iterations < limit and budget remains:
        prompt = current task + bounded context + recent observations
        response = model(prompt)
        if response is final: require result/evidence contract; break
        action = validate_typed_action(response)
        decision = policy(action, approvals, workspace, role, task)
        if denied: append denial observation; block or replan
        if confirmation required: checkpoint and wait for authorized human
        observation = execute_with_timeout(action)
        persist action, observation, hashes, costs, and correlation IDs
        if repeated error or no progress: mark stuck and stop
    require task output: changed files, checks, unresolved issues

integrate specialist branches in an approved order
assert diff paths, base_sha, and requirement coverage match plan
run independent local build/test profile and bounded repair
freeze candidate commit; hand it to separate review roles
produce review package; wait for required PR/CI/SIT/UAT decisions
```

The Coding role may call a Frontend or Backend specialist as a child task, but each child receives a complete brief: requirement IDs, approved design, base SHA, allowed paths, tool profile, expected checks, and output format. Parent/child IDs link their events. A review agent receives the **frozen candidate**, never the editor's mutable prompt state. When tests fail, the repair role receives only the failure, relevant code, and approved scope; it cannot weaken acceptance tests or expand scope on its own.

**Suggested run states:** `created`, `context_ready`, `planning`, `awaiting_plan_approval`, `workspace_ready`, `coding`, `integrating`, `local_build`, `repairing`, `reviewing`, `awaiting_pr_ci`, `ready_for_sit`, `blocked`, `paused`, `stuck`, `failed`, `cancelled`, `completed`. A state change is durable and has a cause event. `completed` means the specific AIAE phase met its documented gate; it does not imply later MetLife acceptance.

## 7. Runtime and event design

The proposed run owns `run_id`, `system_version_id`, `requirement_set_id`, `base_sha`, worktree, state, retry budget, and event cursor. Keep the existing Context graph separate from a code delivery graph, connected by approved artifact IDs. Reuse the current checkpoint pattern and application auth/permission layer.

Minimum events: `RunCreated`, `SourceSnapshot`, `RepoIndexed`, `PlanProposed`, `ApprovalRecorded`, `PatchProposed`, `PatchApplied`, `PatchRejected`, `ToolStarted`, `ToolFinished`, `TestResult`, `EvidenceLinked`, `RunPaused`, `RunCancelled`, `RunFailed`, `ReviewPackageReady`. Each event needs a monotonically increasing per-run sequence and correlation ID. Persist the event before publishing it to the UI.

OpenHands' [session frame types](https://github.com/OpenHands/OpenHands/blob/311dc1be63758e51d61e43d6574d5c03c7a30688/src/types/agent-server/session-frames.ts) distinguish durable events from transient streaming deltas; its [event store](https://github.com/OpenHands/OpenHands/blob/311dc1be63758e51d61e43d6574d5c03c7a30688/src/stores/use-event-store.ts) deduplicates durable IDs and keeps provisional text outside durable history. AIAE uses `agent-stream` for commands and progress, and code event SSE with `Last-Event-ID` for durable sequence replay. The UI must derive status from the run and event records when a stream disconnects.

Policy applies before every tool call, independent of the LLM's risk label. Read scoped repository files and run allowlisted checks after access is valid. File deletion, dependency installation, network calls, credential use, PR creation, and deployment require their own approved scopes. The v2.2 MetLife gate rules take precedence over a generic OpenHands or Aider confirmation default. See OpenHands [confirmation logic](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/agent/agent.py).

## 8. Data objects and API increments

Do not duplicate current `Approval`, `EvidenceLink`, `TestRun`, `TestResult`, `ToolInvocation`, artifact, and Context checkpoint records. Extend the schema around them. The existing `tool_invocations` table requires an `execution_id` and `integration_id`, so internal code tools need a compatible execution/integration record or a carefully migrated link; do not assume the proposed run ID can be inserted directly. Existing `test_results` are scenario-based, so command-level check evidence may need a separate child record linked to `test_runs`.

| Object | Required fields |
| --- | --- |
| `agent_runs` | IDs, operation, state, base SHA, plan version, context fingerprint, created/updated, actor. |
| `run_workspaces` | Run, source repo, worktree path, branch, base SHA, cleanup state. |
| `agent_events` | Run, sequence, event type, payload reference, actor, correlation ID, timestamp. |
| Existing `tool_invocations` extension | Link to code run through execution; tool, validated args digest, policy decision, started/ended, result reference. |
| `file_changes` | Run, path, expected hash, before/after hashes, patch artifact, requirement links. |
| Command check records | Link to existing `test_runs`; check profile, command/version, exit code, bounded log artifact, requirement links. |
| `review_packages` | Run, diff artifact, claim/evidence matrix, approvals, unresolved items. |

The current pilot sends create, approval, build, and run control commands through `agent-stream`; it exposes read-only run and diff views plus durable event SSE. Future lifecycle stages may add more evidence views. Use idempotency keys for create and resume, and compare-and-swap on state transitions. The detailed route skeleton in the [earlier REA note](AIAE_OpenHands_REA_Reverse_Engineering.md) is historical research; the current AIAE routes govern implementation.

## 9. Build order and measurable acceptance

1. **Requirements handoff:** approved Context Package becomes a versioned requirement set with explicit unknowns. Acceptance: a changed source fingerprint prevents stale planning.
2. **Repository understanding:** index tracked files and test commands; return selected paths with source locations and reasons. Acceptance: relevant file recall is measured on a small AIAE issue set, and unsupported files are reported.
3. **Plan and approval:** produce a requirement-to-file-to-test plan; graph pauses and resumes under the same run. Acceptance: no patch occurs before approval and stale plan versions are rejected.
4. **Isolated edits:** create one worktree per run, apply hash-checked patches, and record diff/evidence. Acceptance: a wrong hash or out-of-scope path produces no write.
5. **Verification:** run configured checks and bounded repair. Acceptance: failures remain visible, repair stops at budget, and `not_run` remains distinct.
6. **Review:** package changed files, risks, test results, and approval history for PR/CI/SIT/UAT. Acceptance: every completion claim resolves to an evidence record; human gates remain effective.

For evaluation, record task completion rate, patch application rate, requirement coverage, introduced regressions, human rework, cost, elapsed time, and false pass claims. Compare the sequential baseline against any added planner/editor model or independent reviewer before adopting extra agents. Include pilot tasks drawn from approved AIAE/lead nurturing requirements, plus deliberately stale files, ambiguous patches, failing tests, forbidden paths, and missing access.

## 10. Adoption boundaries

- **Implement in AIAE:** OpenHands-style coding and local build loop, specialist dispatch, bounded tools, isolation, durable events, confirmation and recovery; Aider-style repo context and precise edit checks; REA-style evidence and coverage labels.
- **Defer:** autonomous multi-agent swarms, arbitrary shell/network access, auto-merge/deploy, full Agent Canvas UI, and cloning OpenHands or Aider internals. Their value has not been established for the current AIAE stage.
- **Dependency rule:** do not import or deploy OpenHands SDK, Agent Server, OpenHands tools, or Agent Canvas in AIAE. Do not copy their code. Implement the selected behavior behind AIAE-owned contracts and tests.
- **Do not infer:** REA's zero integrity contradictions do not mean the analyzed product is correct; a passed unit suite does not mean SIT/UAT passed; a repository map does not prove a file is safe to edit; a model's confidence does not replace MetLife approvals.

## Primary source index

- [OpenHands Agent Canvas source, pinned](https://github.com/OpenHands/OpenHands/tree/311dc1be63758e51d61e43d6574d5c03c7a30688/src); [OpenHands SDK source, pinned](https://github.com/OpenHands/software-agent-sdk/tree/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk); [official SDK architecture guide](https://docs.openhands.dev/sdk/arch/overview). These are research sources, not AIAE dependencies.
- [Aider source, pinned](https://github.com/Aider-AI/aider/tree/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider); [REA README and supported targets](https://github.com/morluto/rea#what-you-can-analyze).
- Local AIAE baseline: [code change blueprint](AIAE_Code_Change_Agent_Blueprint.md), [existing REA note](AIAE_OpenHands_REA_Reverse_Engineering.md), [current backend README](../../aiae_development/backend/README.md), and [v2.2 blueprint](blueprint/V2.2/AIAE%20Lead%20Nurturing%20Platform%20%E2%80%93%20Regional%20Pilot%20Blueprint%20v2.2.html).
