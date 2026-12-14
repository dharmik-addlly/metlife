# AIAE stage and token audit

14 December 2026 · Appointment Register QA evidence and a review of the active code through Handover

**Token efficiency for the measured run is 4/10.** The synthetic Appointment Register needed 145 model calls and 6.33 million reported input tokens to reach pending Build approval. Build accounted for 85% of input tokens. The biggest opportunity is shrinking the evidence attached to each coding turn while keeping the same approved scope and independent acceptance tests. The score reflects this workload and its observed repetition. The comparison products were reviewed through their published documentation. [Planning QA](AIAE-backend-QA-planning-rerun.xlsx) · [Build QA](AIAE-backend-QA-build-rerun.xlsx)

The changes in this review give the coding agent on-demand access to large approved design and fixture artifacts and to the full scoped plan. The current task, requirements, active acceptance cases, runtime contract, and corrections stay directly available. Architecture and Handover now preserve project-specific deployment choices and expose Azure resources only when the recorded design includes them. These changes were validated locally using regression tests and a replay of saved evidence projection. The measured token run predates them.

## What belongs in code and what belongs in prompts

| Decision | Owner | Reason |
| --- | --- | --- |
| Interpret the BRD, identify material ambiguities, map business scenarios, and propose tools or architecture | Evidence-grounded prompts and independent review | The right answer depends on the project. Use the simplest adequate runtime. Durable parallel work, pauses, timers, or replay requirements can justify LangGraph or another durable engine. Model integration is a separate choice. |
| Select the next relevant artifact, file, command, edit, or diagnostic | Coding agent within the available tools | The agent can retrieve only the evidence needed for the current decision. Repository text and project artifacts supply context, while the controller grants access and checks edit scope. |
| Check source identities, schema, references, input provenance, permission, approval, run ownership, and idempotency | Application code | The service must be able to prove which approved inputs were used and prevent concurrent or stale work from taking effect. |
| Decide if a test actually ran, passed, was skipped, or covered an operational case | Runner and receipts | A model can assess whether the test proves the business behavior. Actual execution, immutable source binding, and truthful reporting come from observable results. |
| Classify a material failure and select a repair | Prompts using scoped diagnostics | Distinguish application, test, provider, and environment failures from actual evidence. Exact repeated outcomes and unchanged source can be recognized and reused locally. |
| Assemble and authorize a release candidate and Handover | Application code against saved decisions and evidence | A model can prepare a business UAT projection or suggest a deployment plan. A review or model verdict cannot create user sign-off or certify that deployment occurred. |

## Stage review

| Stage | What to preserve | What to improve |
| --- | --- | --- |
| Intake and clarification | Scoped source access, source integrity, and a structured, authorized answer tied to a real question. | Keep question generation semantic and evidence-grounded. Reuse complete owner answers and ask only genuinely blocking questions. Exact question identity and duplicate-answer protection are useful host checks. |
| Context Package | Clear separation of binding facts, assumptions, and open inputs, with exact citations and review. | Preserve references to the full source and attach the relevant sections for revisions. Avoid replaying entire uploads when only one approved rule changes. |
| Business requirements | Stable requirement and scenario IDs and explicit coverage of boundary and negative outcomes. | Keep capability decomposition and impact analysis prompt-based. Reuse stable story inventory and send affected scope plus any changed dependencies to revision review. The measured requirements stage was relatively small at 57,288 input tokens. |
| Data Sources | A reviewed source inventory, provenance, file roles, and schema. | Interpret business intent and mapping gaps through prompts. Keep file facts and observed source metadata deterministic. Read source sections or selected rows on demand when the artifacts grow. |
| Mapping and feasibility | Separate observed compatibility from unknown integrations or production conditions. | Recheck changed mappings and affected consumers. Retain unapproved prerequisites as open or deferred. Prior Handover QA showed that feasibility can be overstated when it overlooks a required preference. |
| Data Flow | Application-wide reads, writes, guards, error paths, and dependency edges. | Start from business journeys and lifecycle events. The prompt should decide which flows, schedulers, and guards are needed. Host validation should ensure references and transitions are valid. |
| Entity Relationships | Exact entities, relationship targets, data ownership, and declared keys. | Derive persisted state, checkpoints, and audit history only when a requirement needs them. A simple request/response system should avoid an orchestration schema it cannot justify. |
| Architecture | Traceable decisions and the separation of the provisioned Build runtime from proposed production infrastructure. | The prompt selects the deployment approach and whether orchestration or runtime AI is appropriate. The controller still validates provisioned packages. This change removes automatic AKS and registry insertion and keeps the approved or proposed bindings unchanged. |
| Acceptance baseline | Exact requirements and scenarios, observable steps, and separate business and post-deployment evidence. | Use the reviewer to identify overlapping checks, unsupported fixture assumptions, and missing browser or persistence actions. Keep structural linkage and report attribution deterministic. Workload-specific static hints remain a supplement to semantic review. |
| Prototype | Approved screens, isolated previews, real interaction checks, and reusable reviewed draft snapshots. | This was the largest pre-Build stage at 223,998 input tokens. Use targeted revisions and only the visual references needed for the current screen. Keep executable interactions and route-level checks. |
| Synthetic data | Schema-valid synthetic records, consistent relationships, and direct coverage links to the original test IDs. | Use prompts to decide which scenarios need data. Reuse shared setup and derive dates relative to the test clock when the scenario is relative. This stage used 24,747 input tokens across two calls, so it was not a primary cost driver in this run. |
| Implementation Plan | A dependency-complete task graph, a clear scope per task, and test assignment when all prerequisites exist. | Separate capability planning from exact dependency validation. Model-authored task summaries can point to original evidence. Avoid repeatedly attaching complete cumulative plans and coverage statements to coding turns. |
| Build readiness and runtime | Actual operator capabilities, approved task scope, and exact owner decisions. | Resolve implementation choices and group equivalent questions semantically. Keep approval and provision checks in code. A system designed for general applications still needs a suitable provisioned runtime for each stack. |
| Build implementation and review | Scoped edits, isolated developer checks, and independent acceptance on exact candidate bytes. | Pull design context through artifact reads. Keep the developer loop dynamic. The next token opportunity is smaller, trusted diagnostic packets and source excerpts for code review. Carry unresolved failures and immutable references in the task journal. |
| Final Tests | Execute the approved or merged source and frozen verification suite, with reliable receipts and separate held cases. | The stage itself runs tests without a generation model. Preserve this gate. Reuse a receipt only if source, verification, runtime, executor, and approval policy establish that it is valid for the current decision. |
| Handover and business UAT | Package only approved source and its matching Final Tests, trace original requirements, and keep business UAT pending until recorded. | Compose the package deterministically. A legacy UAT projection may need a one-time, reviewable model call. Include operational references only for the project’s recorded target. |

The Appointment Register reached Build approval. A separate historical Test 234 run exercised Final Tests and Handover, with all 31 executable acceptance cases passing on the checked source and 33 business UAT cases awaiting execution. That run used an earlier platform revision. The token totals cover the Appointment Register only. [Test 234 validation](test234-clean-validation.md)

The workflow definition binds project stages to saved decisions. The Build, Final Tests, and Handover modules provide separate generation, execution, and packaging boundaries. [Workflow graph](../aiae_development/backend/core/v1/services/agents/graph/definition.py) · [Build](../aiae_development/backend/core/v1/services/build/drafting.py) · [Final Tests](../aiae_development/backend/core/v1/services/build/final_testing.py) · [Handover](../aiae_development/backend/core/v1/services/build/handover.py)

## Token measurements

| Scope | Model calls | Reported input | Cached input | Reported output |
| --- | ---: | ---: | ---: | ---: |
| Intake through approved-plan preparation | 49 | 948,645 | 221,434 | 126,651 |
| Build through pending approval | 96 | 5,383,903 | 2,112,961 | 114,436 |
| Total | 145 | 6,332,548 | 2,334,395 | 241,087 |

Cached input amounted to **36.9%** of reported input. The difference was **3,998,153 input tokens**. These are provider request observations. They exclude a separate measurement of provider billing, cache creation and retention charges, or hidden reasoning tokens where telemetry does not expose them.

| Largest Build request families | Calls | Reported input |
| --- | ---: | ---: |
| Coding turns | 42 | 2,883,181 |
| Artifact quality review | 18 | 723,868 |
| Code review | 8 | 546,711 |
| Diagnosis and diagnosed repair | 8 | 573,590 |

Coding accounted for **53.6% of Build input**. A representative first-pass later task made ten coding calls and reported 781,584 input tokens without changing application source. Historical Build elapsed time was 37 minutes 31 seconds, including the readiness pause. Cache reuse reduced repeated-input work at the provider, but did not remove it from model context.

### Offline projection replay

On the four saved passing task artifacts, the new coding request reduces the initial **project evidence bytes** by the amounts below. The replay used the old projection behavior and the current projection on the same scoped test IDs and approved artifacts. It covers the project evidence payload only. A provider run is required to measure the resulting token usage.

| Task | Before | After | Change |
| --- | ---: | ---: | ---: |
| TASK-001 | 131,690 bytes | 54,736 bytes | 58.4% smaller |
| TASK-002 | 152,735 bytes | 61,956 bytes | 59.4% smaller |
| TASK-003 | 164,288 bytes | 64,910 bytes | 60.5% smaller |
| TASK-004 | 185,746 bytes | 72,539 bytes | 60.9% smaller |

The full artifacts are available by exact approved artifact ID, section, and offset. Short evidence can stay inline to avoid an extra request. The journal records tool reads, and the resume identity includes hashes of the approved evidence. Paging applies to the evidence tool.

## Comparison with developer agents

| Tool | Relevant published design | What to carry into AIAE |
| --- | --- | --- |
| OpenCode | Older conversation can be compacted into a summary while retaining recent turns. It can use provider-native compaction when supported. [OpenCode compaction](https://opencode.ai/docs/compaction) | Keep a small task memory with exact artifact, file, and unresolved error references. Reuse it across a resumed coding session. |
| OpenHands | Its SDK has a condenser that compresses long event histories into an agent-ready view. [OpenHands condenser](https://docs.openhands.dev/sdk/arch/condenser) | Preserve complete execution events for audit and use a compact working view for the model. |
| Codex | The managed harness provides durable sessions, compaction, and recovery, with execution through a controlled environment. [OpenAI Codex harness](https://developers.openai.com/api/docs/guides/agents-api/overview) | Resume from the last verified source and task state, keep approved evidence exact, and make each tool outcome inspectable. |
| Cursor | Its dynamic context discovery lets the agent retrieve relevant context and page through large tool results as needed. [Cursor dynamic context discovery](https://cursor.com/blog/dynamic-context-discovery) | Extend task-level evidence retrieval to independent review and diagnosis, so those calls can inspect relevant source without routinely receiving the full project. |

A valid token comparison would give each tool the same approved implementation task, starter source, model where supported, acceptance gate, and allowed time to finish. Measure uncached input, cached input, output, model calls, wall time, and checks passed per accepted completion. Compare the coding portion separately from AIAE’s intake, review, and Handover work.

## Verification of the changes

The evidence-reader regressions exercise retrieval of only the requested section, preservation of exact approved values, rejection of an artifact outside the coding request, and progress accounting for newly read pages. The architecture browser check verified desktop, tablet, and mobile presentation of the recorded deployment description. An offline Handover smoke test assembled packages from saved QA evidence using the Azure design and an isolated non-Azure variant. Both archives preserved the architecture document, Final Tests evidence, and UAT sheet. The Azure reference appeared only in the Azure package.

The final local regression run passed 1,451 backend tests with 50 skipped and all 74 frontend unit tests. Frontend compilation and lint checks passed.

## Remaining priorities

1. **Apply evidence discovery to diagnosis and review.** Coding has on-demand artifacts now. Diagnosis and code review are still substantial request families. Give them a compact failure identity, exact failing assertions, relevant file excerpts, and a way to retrieve more while preserving independent findings.
2. **Reduce repeated inputs before Build.** The prototype, data design, and plan dominate pre-Build input. Review shared evidence once per exact version, use stage-specific excerpts, and audit coverage when the approved inputs change. Clarification and Synthetic Data are lower priorities in this sample.
3. **Make operational test boundaries explicit in new case schemas.** Carry a structured distinction between executable Build checks, post-deployment checks, and business UAT. Continue reading older approved baselines. Keep genuine acceptance requirements intact when fixtures or infrastructure are unavailable.
4. **Measure across workloads.** Repeat the same small CRUD fixture, a durable workflow with restart and human review, and a multi-integration project against the same acceptance standard. This is also the test for regressions from moving approved details behind read tools.
