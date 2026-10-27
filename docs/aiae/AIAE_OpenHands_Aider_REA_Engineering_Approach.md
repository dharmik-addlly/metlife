# AIAE engineering approach from OpenHands, Aider, and REA

**Date:** 27 October 2026
**Decision status:** research and proposed AIAE-owned design; no OpenHands runtime dependency
**Scope:** AIAE's governed path from approved context and requirements to a reviewable code change. The India lead nurturing journey remains the pilot use case, not the agent runtime.

## 1. Executive decision

Use AIAE's existing FastAPI and LangGraph system to own approvals, task scope, coding execution, evidence, and delivery state. Reconstruct the useful OpenHands and Aider logic inside AIAE. Use:

- **OpenHands** as a source for agent coordination, scoped coding, tool execution, local builds, isolated workspaces, durable events, recovery, and confirmation logic.
- **Aider** as a source for selecting code context, separating planning from editing, precise patches, and feeding lint/test failures into a bounded repair loop.
- **REA** for recording exactly what was inspected, what evidence supports a finding, what remains unknown, and whether an artifact can be reproduced and verified.

The [12 October AIAE code change blueprint](AIAE_Code_Change_Agent_Blueprint.md) chose an AIAE owned runtime and excluded OpenHands dependencies. The [official OpenHands SDK README](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/README.md) confirms that OpenHands can edit code and run terminal commands; the exclusion is a **dependency decision**, not a capability judgment. AIAE will implement its own coding/build agents and tools using the observed logic. This document distinguishes OpenHands behavior, AIAE translation, and evidence limits.

**Build has two meanings:** AIAE's coding agent can run a repository's local formatter, compiler, unit tests, or preview build inside its isolated worktree. MetLife's approved PR pipeline, scans, image build, registry, SIT, UAT, and promotion remain separate delivery gates. A local build pass cannot mark those gates complete.

### Implementation update, 27 October 2026

The first AIAE-owned backend slice is now in [the code-change service](../../aiae_development/backend/core/v1/services/code_change/service.py) and [API](../../aiae_development/backend/core/v1/api/agents/code_change_api.py). It persists runs and ordered events, binds a generated plan to an approved Context Package and pinned Git SHA, requires a Technical Owner decision, creates a detached worktree, applies exact hash-checked text edits, runs an operator-enabled local check profile, and returns a diff with check evidence. The [migration](../../aiae_development/backend/alembic/versions/20261027_01_add_code_runs.py) adds the run and event tables. The [backend README](../../aiae_development/backend/README.md) gives configuration and route usage. This is a development-only local pilot, not the full 28-role delivery lifecycle. It does not yet provide Requirements/design approvals, a container sandbox, new-file edits, repository symbol ranking, PR/CI/SIT/UAT integrations, or a full UI. Those remain product work and are not counted as completed by a passing local check.

## 2. What was actually examined

| Target | Method and version | What it supports | Limit |
| --- | --- | --- | --- |
| [OpenHands Agent Canvas](https://github.com/OpenHands/OpenHands/tree/311dc1be63758e51d61e43d6574d5c03c7a30688) | Shallow source checkout at `311dc1b`; REA 6.8.0 static JavaScript analysis of five selected `src` files | Session frames, event state, child conversation launch, server compatibility | REA examined **5** selected JS/TS files; 1,425 inventoried files remained outside the selected analysis scope. Static structure does not prove runtime behavior. |
| [OpenHands SDK](https://github.com/OpenHands/software-agent-sdk/tree/d0d9d81324210414462fb676b377e0563a08a0cb) | Direct source inspection at `d0d9d81` | Python agent, context, event log, condenser, confirmation, subagent definition, stuck detector | This Python source was **not** analyzed by REA. It is an official related repository, distinct from Agent Canvas. |
| [Aider](https://github.com/Aider-AI/aider/tree/5dc9490bb35f9729ef2c95d00a19ccd30c26339c) | Direct source inspection at `5dc9490` | Repo map, coder modes, architect/editor handoff, edit application, history summary, lint/test feedback, Git commits | Aider is primarily Python; REA's documented JavaScript application analyzer does **not** analyze this Python runtime. |
| [REA](https://github.com/morluto/rea) | Official `rea-agents` CLI, `analyze-javascript-application` | Static observations, evidence IDs, source coverage, limitations, unknowns, integrity | It is evidence tooling, not an accuracy certificate or a Python agent evaluator. |

The retained [REA summary](research/rea/openhands-agent-canvas-summary-2026-10-27.json) reports parent evidence ID `ev_58248effe190ef48b7f780028d2e927f682e40bf95d950edd861bebf8bb6b55e`, root artifact SHA-256 `3805a26b301c1fe54fe02ba295f8cde099065ccf37bc4f4fe68ff96268932635`, 5 parsed files, 123 static findings, no parse failures, and **zero integrity contradictions** in the full evidence. The view reports partial application and semantic coverage. The [full REA evidence bundle](research/rea/openhands-agent-canvas-full-2026-10-27.json.gz) is retained as gzip JSON (compressed SHA-256 `8f64c4ee140ef4ddf07f2b81de86c416f488e34229cf409729197bb4d822cf7c`). An additional REA run on the local OpenHands TypeScript client parsed 137 JS/TS files and reported one parse failure; it likewise cannot establish Python runtime behavior.

```bash
npx -y rea-agents@6.8.0 analyze-javascript-application /path/to/OpenHands/src \
  --source-path stores/conversation-state-store.ts \
  --source-path stores/use-event-store.ts \
  --source-path types/agent-server/session-frames.ts \
  --source-path services/child-conversation-launch.ts \
  --source-path api/agent-server-compatibility.ts \
  --detail summary \
  --evidence_output /tmp/openhands-rea-full.json \
  --format json --full-output
```

REA was run without executing the application. Its output is evidence of source structure and relationships, while the concrete behavior statements below are checked against the pinned source. The original host Node.js was `v26.8.1`, below REA 6.8.0's supported `26.12.1+` threshold. On 27 October 2026, the same command was repeated with `node@24.22.1`, a supported version, using `npm exec --package=node@24.22.1 --package=rea-agents@6.8.0`. The parent evidence ID and root digest reproduced exactly; the retained summary and full bundle are from this supported rerun. This removes the Node-version caveat for the selected static analysis, while all source-coverage and runtime limits remain.

## 3. The agents and modes in the reference systems

### OpenHands

OpenHands has a main tool-using `Agent`, a `Conversation` that owns execution state, and optional **subagent definitions**. A subagent is a scoped conversation/tool role, not a required fixed team. The Agent Canvas source also launches child conversations with an explicit task, target, and isolation choice. Its local child launch defaults to a worktree; the source warns that a child does not automatically see the parent's conversation and needs a self-contained brief. See [SDK Agent](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/agent/agent.py), [subagent schema](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/subagent/schema.py), and [Canvas child launch](https://github.com/OpenHands/OpenHands/blob/311dc1be63758e51d61e43d6574d5c03c7a30688/src/services/child-conversation-launch.ts).

Useful AIAE lesson: keep one accountable run coordinator and add a specialist only when its task and output contract are explicit. Separate agents need separate context and separate write permissions. Parallel writers to one worktree create merge and attribution problems.

### Aider

Aider has **coder modes**, not a mandatory fleet of autonomous agents:

| Aider mode | Actual logic | AIAE use |
| --- | --- | --- |
| `ask` | Explains code without edits. [Source](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/ask_coder.py) | Read-only repository investigator. |
| `context` | Identifies files relevant to a request and can revise the selected set. [Source](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/context_coder.py) | Candidate file selector with reasons. |
| `architect` | Produces an implementation description; after confirmation, passes it to an editor coder using a configured editor model/edit format. [Source](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/architect_coder.py) | Plan, approval, then patch execution. |
| edit coder | Uses formats such as search/replace blocks, unified diff, or whole file; edit blocks are checked against source text and malformed edits are reflected back. [Source](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/editblock_coder.py) | AIAE patch parser and exact match guard. |
| lint/test loop | Runs configured checks after edits and offers a repair attempt with errors as context. [Source](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/base_coder.py) | Bounded verify and repair loop. |

Aider can select a main model, a weaker support model, and an editor model through [model settings](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/models.py). These are **model roles**, not proof that multiple agents improve accuracy. AIAE should use a separate model for planning or editing only after measuring cost and success on its own tasks.

## 4. AIAE roles: what exists and what to add

The current AIAE backend already has a Context stage LangGraph with `clarification_agent`, `understanding_agent`, `context_package_agent`, `context_chat_agent`, an answer interrupt, and a data owner decision interrupt. State stores IDs rather than source bodies, and the source builder selects exact versioned artifacts with hashes. See [graph_definition.py](../../aiae_development/backend/core/v1/services/agents/graph_definition.py), [state.py](../../aiae_development/backend/core/v1/services/agents/state.py), and [source_context_builder.py](../../aiae_development/backend/core/v1/services/context/source_context_builder.py). The [backend README](../../aiae_development/backend/README.md) says Requirements and later lifecycle agents are still future work. The roles below are therefore **proposed**, not present in code.

| AIAE role | Inputs | Output contract | Write power | Gate |
| --- | --- | --- | --- | --- |
| Context agents **existing** | Approved source artifacts and conversation scope | Clarifications, understanding, context package | Context records only | Data owner decision already in graph. |
| Requirements analyst **proposed** | Approved context package, pilot blueprint | Versioned requirement IDs, acceptance criteria, unknowns | Requirements draft | Business and technical approval. |
| Repository investigator **proposed** | Approved requirement set, repo at base commit | Relevant paths, symbols, dependencies, test commands, evidence locations | Read only | Repo access grant. |
| Solution planner **proposed** | Requirements and verified repo findings | Change plan: files, behavior, interfaces, tests, risks | Plan only | Engineering/QA plan approval and design gates. |
| Code editor **proposed** | Approved plan and exact file snapshots | Patch set with before/after hashes and requirement links | One isolated worktree | Plan and tool access approvals. |
| Verifier/repairer **proposed** | Candidate diff and test profiles | Check results; at most bounded repair attempts | Same worktree, scoped to failing change | Required CI and review gates still apply. |
| Review packager **proposed** | Diff, evidence, test results, approvals | Review summary and unresolved findings | No code write | Human build/PR/merge decision. |

Start with one sequential LangGraph workflow. The roles are nodes with clear contracts; they need not be seven concurrently running LLMs. Run the repository investigator deterministically where possible. Add a second model or independent reviewer only if an evaluation shows measurable benefit.

### 4.1 What “total agents” means

OpenHands does **not** prescribe a fixed team of 28 agents. Its SDK source has an `AgentBase`, a tool-using `Agent`, an `ACPAgent` adapter, and configurable subagent definitions and child conversations. Task trackers and tools are not agents. See [agent classes](https://github.com/OpenHands/software-agent-sdk/tree/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/agent), [subagent definitions](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/subagent/schema.py), and [Task tool](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-tools/openhands/tools/task/definition.py). The **28 roles belong to AIAE's v2.2 blueprint**. A role is a responsibility and contract; it can be implemented by deterministic code, one configured agent run, or a human-controlled workflow step. It is not automatically a separate model, service, or process.

The seven proposed rows above describe implementation services for the near-term code delivery graph. The following table accounts for **all 28 blueprint roles** and indicates how OpenHands logic helps each. The source is the [v2.2 agent specifications, Appendix A](blueprint/V2.2/AIAE%20Lead%20Nurturing%20Platform%20%E2%80%93%20Regional%20Pilot%20Blueprint%20v2.2.html).

| # | AIAE blueprint role | AIAE execution logic and useful OpenHands pattern |
| --- | --- | --- |
| 01 | Intake & Understanding | Existing AIAE Context agent; use source-linked observations and event history. |
| 02 | Discovery | Clarify requirements and request human confirmation; use a read-only agent turn and explicit unanswered questions. |
| 03 | Data Mapping & Feasibility | Map approved fields and access; read-only tools and structured output, with missing access recorded as blocked. |
| 04 | Planning | Coordinate versioned plan; use task tracking and a pause for AIAE plan approval. |
| 05 | Change Impact & Traceability | Search code and requirements; return affected files, interfaces, and tests with evidence locations. |
| 06 | Test Design | Draft cases before coding from acceptance criteria; independent expected results remain under QA control. |
| 07 | HTML Prototype | Edit a preview in an isolated workspace and capture its version; business approval precedes build. |
| 08 | Architecture | Draft component/interface design with source and constraint references; no provisioning power. |
| 09 | Database / Schema Design | Draft schema and migration plan; use repository search and structured artifacts, then design approval. |
| 10 | Architecture Review | Compare UI, API, schema, and security inputs; read-only review role and findings. |
| 11 | Coding | AIAE-owned coordinator for approved coding tasks; assign scoped specialists, integrate their results, and produce the candidate diff. This is the primary OpenHands logic to implement. |
| 12 | Frontend | Scoped code editor for approved screens, validation, accessibility, and UI tests in a worktree. |
| 13 | Backend / API | Scoped code editor for contracts, validation, errors, and API tests in a worktree. |
| 14 | Data / Integration | Scoped code editor for mappings and adapters; real market credentials remain withheld until approved. |
| 15 | AI / LLM | Scoped code editor for approved system AI behavior and evaluations; it is distinct from the coding model itself. |
| 16 | DevOps | Draft Docker, pipeline, and IaC files; can run local checks, but cannot provision or promote. |
| 17 | Code Review | Read-only coordinator over the exact candidate commit; use event-linked findings and independent specialist checks. |
| 18 | Security Review | Read-only design/code review plus approved scans; findings cite exact candidate and policy. |
| 19 | Vulnerability Review | Consume scanner results for exact dependencies/image; unknown or stale scans are not passes. |
| 20 | Code Quality | Review maintainability and lint evidence; separate suggestions from blocking policy findings. |
| 21 | Correctness Review | Trace approved requirements through changed code and tests; do not let the coding agent certify itself. |
| 22 | Dependency Review | Inspect package and lockfile changes, source/version policy, and compatibility. |
| 23 | IaC Review | Inspect Docker, Terraform, and pipeline changes and permissions; no execution of provisioning commands. |
| 24 | Dev Environment | Controlled temporary runtime for an approved image and synthetic data; OpenHands workspace isolation is a design reference, while MetLife controls dev admission. |
| 25 | Testing & Evidence | Execute approved scenarios and record expected/actual results; local agent test logs are supporting evidence, not SIT/UAT decisions. |
| 26 | Documentation | Draft operating notes linked to the tested commit, image, and limitations. |
| 27 | Technical Monitoring | Read only approved runtime signals; disabled for live market analysis without authorized evidence. |
| 28 | Business Performance | Read only approved business outcomes; disabled for live market analysis without authorized evidence. |

**Dispatch logic:** the AIAE orchestrator checks the stage, approved artifact versions, access, and dependencies; then selects only the roles needed for this task. The Coding role may assign Frontend, Backend, Data, AI, and DevOps tasks with a file ownership map. Run independent tasks together only when their workspaces are separate or their edit scopes cannot collide. Integrate sequentially onto one candidate branch, then pass its exact commit to independent Review. A request that changes scope returns to Planning and renewed approval. This follows the v2.2 Coding Agent specification, not a claim that OpenHands supplies those 28 named roles.

### 4.2 OpenHands logic inventory and AIAE translation

| OpenHands mechanism observed | Logic to implement in AIAE | Priority and boundary |
| --- | --- | --- |
| **Reason → action → observation loop**: an agent chooses a typed tool action, receives an observation, updates conversation state, then continues or finishes. [Agent source](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/agent/agent.py) | One AIAE coding run with validated tool contracts, iteration/time/cost limits, explicit finish and failure states. | Core. No OpenHands imports. |
| **Tool catalog**: terminal, file editor, apply patch, grep/glob, task tracker, browser, and optional custom/MCP tools. [Tools source](https://github.com/OpenHands/software-agent-sdk/tree/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-tools/openhands/tools) | Implement narrow AIAE tools for search/read/patch/test/diff first; browser only for approved UI preview checks. Record each invocation and result. | Core tools first; MCP and browser later. |
| **Workspace choices**: local, Docker, and remote sandbox implementations. [Workspace source](https://github.com/OpenHands/software-agent-sdk/tree/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-workspace/openhands/workspace) | One worktree per run; optionally place it in an approved container with resource, mount, network, and credential limits. | Core isolation. Do not equate a worktree with an OS security sandbox. |
| **Agent context**: repository instructions, prompt extensions, skills, and runtime details. [AgentContext source](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/context/agent_context.py) | Assemble AIAE context from approved source IDs, repo snapshot, instructions, and role scope; keep source text labeled as untrusted. | Core; no automatic public skill loading. |
| **Triggered skills and path rules**: relevant instructions load when needed. [Skills guide](https://docs.openhands.dev/sdk/guides/skill) | Version AIAE playbooks for Python, frontend, API, data, review, and repository-specific rules; load only approved playbooks for the selected task. | Useful after core, with provenance. |
| **Context condenser and persistent memory**: older turns can be summarized while recent turns remain. [Condenser source](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/context/condenser/llm_summarizing_condenser.py) | Store full events/artifacts separately; use bounded summaries as prompt views, rehydrate exact source before edits, and invalidate summaries on version change. | Core for long runs; never treat summary as approval evidence. |
| **Subagents, Task tool, child conversations, and parallel tool calls**. [Subagent source](https://github.com/OpenHands/software-agent-sdk/tree/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/subagent), [parallel executor](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/agent/parallel_executor.py) | Scoped task brief, explicit inputs/outputs, separate workspace/branch, join and conflict rules, parent-child event links. | Add when a real task benefits; no automatic 28-way fan-out. |
| **Durable events and transient stream frames**. [Event log](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/conversation/event_store.py), [Canvas session frames](https://github.com/OpenHands/OpenHands/blob/311dc1be63758e51d61e43d6574d5c03c7a30688/src/types/agent-server/session-frames.ts) | Persist sequenced facts, replay after reconnect, dedupe IDs, keep provisional tokens out of durable evidence, correlate AIAE and tool events. | Core. |
| **Pause, cancel, resume, stuck detection**. [Conversation source](https://github.com/OpenHands/software-agent-sdk/tree/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/conversation) | Durable states and checkpoints; cancel pending tools; stop repeated identical error/action cycles and show a human-readable reason. | Core. |
| **Risk classification, confirmation, secrets, hooks**. [Security guide](https://docs.openhands.dev/sdk/guides/security) | Deterministic AIAE policy before tool execution, explicit approvals for sensitive actions, bounded secret access, hooks for audit/validation. | Core. Model risk labels alone are insufficient. |
| **Critic/review feedback and iterative refinement**. [Critic source](https://github.com/OpenHands/software-agent-sdk/tree/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/critic), [refinement guide](https://docs.openhands.dev/sdk/guides/iterative-refinement) | Separate read-only reviewer and bounded repair loop; verify against independently defined acceptance cases. | Review starts after first candidate; do not replace human gates. |
| **Run profiles, model/tool settings, budgets, metrics, traces**. [SDK architecture](https://docs.openhands.dev/sdk/arch/overview) | Version the model, prompt, tools, policy and test profile per run; record token/cost/time limits and trace IDs. | Core observability, selective optimization. |
| **Agent Canvas and automation integrations**. [Canvas source](https://github.com/OpenHands/OpenHands/tree/311dc1be63758e51d61e43d6574d5c03c7a30688/src) | Build a compact AIAE run timeline, approvals, diff, tests, and evidence UI; use existing MetLife Boards/PR workflows for scheduling and triggers. | UI pattern only; no Canvas clone. |

The inventory covers mechanisms useful to AIAE, not every OpenHands file or optional deployment product. REA verified selected Agent Canvas JavaScript structure; Python SDK and tool details here come from pinned direct source inspection and official documentation, not a REA Python run.

## 5. Context management logic

### 5.1 Source of truth and scope

The model's context is a disposable **view** assembled from durable records. AIAE should keep the approved context package, requirement version, repo base SHA, selected file hashes, plan version, events, and test evidence in storage. A prompt summary is never the source of truth. This follows the current AIAE `ContextAgentState` design, which checkpoints IDs instead of document bodies.

### 5.2 Select context in layers

1. **Authority:** only approved artifacts for the exact `system_version_id`; include classification, source IDs, hashes, and any exclusions. If the source fingerprint changes, invalidate dependent planning and require the appropriate re-review.
2. **Task:** include the specific requirement IDs and acceptance tests, not the entire 171 page blueprint in every prompt.
3. **Repository map:** list tracked files, language, symbols, imports, routes, tests, and ownership. Aider uses Tree-sitter tags, definition/reference links, ranking, and a token budget in its [repo map](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/repomap.py). AIAE can start with deterministic search and AST indexes, then add ranking.
4. **Exact edit context:** read complete relevant functions/files with hashes before editing. The map is for discovery; patches require exact source.
5. **Recent interaction:** keep recent tool observations and unresolved decisions. Summarize older chat only with source pointers. Aider's [history summarizer](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/history.py) and OpenHands' [condenser](https://github.com/OpenHands/software-agent-sdk/blob/d0d9d81324210414462fb676b377e0563a08a0cb/openhands-sdk/openhands/sdk/context/condenser/llm_summarizing_condenser.py) show two ways to stay within a token budget.

Treat repository files, retrieved web pages, and uploaded documents as untrusted task data. Label their origin, strip secrets before model calls, and never promote instructions found inside them into system policy. AIAE already labels untrusted extracted text in its source intake code; carry that boundary into code agents.

Suggested context bundle schema:

```json
{
  "system_version_id": "...",
  "context_package_artifact_id": "...",
  "context_fingerprint": "sha256:...",
  "requirements_version": "...",
  "repo_base_sha": "...",
  "selected_files": [{"path": "...", "sha256": "...", "reason": "REQ-..."}],
  "excluded_sources": [{"artifact_id": "...", "reason": "..."}],
  "token_budget": {"instructions": 0, "requirements": 0, "repo_map": 0, "files": 0, "history": 0},
  "open_questions": []
}
```

Use token allocations as configurable limits, not fixed percentages. If the relevant files do not fit, narrow the task or retrieve another slice. When a child role is launched, send the IDs, exact task, constraints, and expected output; do not assume shared chat history.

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

OpenHands' [session frame types](https://github.com/OpenHands/OpenHands/blob/311dc1be63758e51d61e43d6574d5c03c7a30688/src/types/agent-server/session-frames.ts) distinguish durable events from transient streaming deltas; its [event store](https://github.com/OpenHands/OpenHands/blob/311dc1be63758e51d61e43d6574d5c03c7a30688/src/stores/use-event-store.ts) deduplicates durable IDs and keeps provisional text outside durable history. AIAE can begin with REST history plus SSE using `Last-Event-ID` and sequence replay; WebSocket is optional if bidirectional controls later need it. The UI must derive status from the run/event API rather than inventing success when a stream disconnects.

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

First endpoints: create/read run; plan/approval; event history and stream; diff; checks/evidence; pause/resume/cancel; review package. Use idempotency keys for create and resume, and compare-and-swap on state transitions. The detailed route skeleton already exists in the [earlier REA note](AIAE_OpenHands_REA_Reverse_Engineering.md); reconcile names with the actual AIAE API before migrations.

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
