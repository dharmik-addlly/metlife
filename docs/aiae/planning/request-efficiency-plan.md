# AIAE model request and evidence plan

30 December 2026 · Engineering proposal · From clarification through handover

## 1. Decision and scope

Reduce the time and model usage needed to reach a verified result. Start with Code build, where repeated requests account for most measured usage. In parallel with that design work, prepare a large-document benchmark. Keep the same evidence and approval rules for small and large projects.

The central change is to select evidence **before each model call**, measure the complete request, and record exactly what the result depends on. Use a focused request when the required evidence is known. For a complete review, account for the entire source inventory. When scope is uncertain, retrieve more evidence or block the affected decision.

This plan covers request construction, ingestion, evidence selection, caching, scheduling, review, repairs, and measurement. It proposes changes to the current AIAE pipeline. The targets below are hypotheses to test before rollout.

### What stays mandatory

- Check project access, source eligibility, version, and approval state before using saved evidence.
- Keep original bytes, exact citations, and approval records. Prompt projections are temporary views of those inputs.
- Preserve open questions, permissions, exclusions, exceptions, negative outcomes, and unresolved conflicts.
- Keep independent semantic review for critical decisions. A matching ID proves a link, but the reviewer still has to verify its meaning.
- Keep the final regression against the approved build. Record automated results separately from business acceptance.

## 2. Baseline and targets

A read-only local analysis covered 19 project versions with all 14 processing steps completed through the first final regression in the preceding 30 days. The figures include retries. They exclude user approval waits, ordinary chat, and later ZIP assembly.

| Measure | Observed baseline | Initial target | Stretch target |
|---|---:|---:|---:|
| Median processing time per project | 2h 27m | 1h 57m | 1h 27m |
| Median reported model tokens per project | 35.9M | 31.3M | 25.5M |
| Model calls for an exact title-only rename | 0 on the tested path | 0 | 0 |
| Downstream jobs for an exact title-only rename | 0 on the tested path | 0 | 0 |

The time scenarios assume 10% or 20% less routine processing and 25% or 50% less time spent on failed Build attempts. The token scenarios assume 20% or 40% fewer coding-turn tokens, 10% or 25% fewer other Code build tokens, and 10% or 20% fewer tokens elsewhere. These are separate projections. A faster run can use more tokens if calls overlap.

| Section | Recorded input and output tokens across 19 project versions | Share |
|---|---:|---:|
| Requirements | 4.3M | 0.6% |
| Design | 19.1M | 2.4% |
| Validation | 38.1M | 4.8% |
| Build, including Implementation plan | 724.8M | 92.2% |
| Final regression | 0 | 0% |

Coding turns alone accounted for about 458M tokens. Of 8,737 model calls, 75 had incomplete counts. Approximately 228M input tokens were reported as cached, with incomplete cache reporting. Count cached input within total input once. Report uncached input, cached input, and output separately for cost analysis. Do not assume that an unreported cache count is zero.

**Evidence that both metrics matter.** The [paired REQ-002 trial](../req-002-coverage-trial.md) reduced combined writer and reviewer input by 22.6% while taking 8.03 seconds longer. It was a single comparison. Use repeated paired trials and independent correctness checks before making a change the default.

## 3. Current request path and proposed changes

Paths in the implementation tables are relative to `aiae_development/backend/`.

| Area | Current behavior | Proposed change |
|---|---|---|
| Source intake | `SourceContextBuilder` selects eligible objects and verifies their identities. `LargeSourceEvidence` prepares full text or a reduced evidence set. | Retain a searchable, versioned inventory of the complete evidence. Generate a separate selection for each task. |
| Request construction | `AIRequest` carries instructions, sources, messages, schema, model, and recovery information. Stage-specific code compacts inputs. | Use a shared request preparation policy with stage-specific evidence rules. Measure the entire request after projections. |
| Provider | Gemini sends stable evidence ahead of changing messages. It supports compact response schemas and cached prefixes. | Preserve the cacheable prefix. Remove duplicate instructions and unchanged material from the dynamic portion. |
| Coding turns | The agent reads files on demand and bounds recent history. A large fixed prefix can still exceed its working target. | Bound the full request. Reduce task mappings, scope tests and fixtures, and page in affected files before trimming recent diagnostics. |
| Review and repair | Local validators, model reviewers, checkpoints, and targeted patches already exist. | Reuse verified results by dependency. Repair only the affected item and revalidate the merged result. |
| Scheduling | The runtime supports concurrent calls, speculative work, retries, and provider routing. | Admit independent jobs using measured capacity. Track discarded work and retry costs. Stop repeated repairs that make no progress. |

## 4. Request preparation policy

### 4.1 Decide what the user is asking for

| Task | Required evidence | Execution path |
|---|---|---|
| Exact display-only edit | Current target, old value, requested value, edit authority, and version | Apply in code. Record the audit event. Avoid model calls and downstream jobs. |
| Narrow question | Relevant source passages, linked decisions, and necessary exceptions | Retrieve by ID and meaning. Answer with source locations or report the unresolved gap. |
| Complete requirements review | All selected sources, their sections and tables, decisions, and obligation inventory | Account for every source section. Split the work when needed, then reconcile the results. |
| Draft a deliverable | Approved input versions, assigned rules, shared constraints, and expected outputs | Give each writer the smallest complete assignment. Check the assembled result independently. |
| Revise or repair | Prior verified result, exact change, affected dependencies, and relevant findings | Apply a scoped change. Retain verified work outside the affected scope. |
| Retry after interruption | Current authorized inputs, checkpoint identity, and outstanding work | Resume matching checkpoints. Reopen only work whose inputs or checks changed. |

Scope is determined by the requested action and evidence, even for a one-page document. A narrow question about a large project can use one passage. A short document containing conflicting permissions may need a full comparison.

### 4.2 Select and verify evidence

1. Resolve the current project version, selected files, prior approvals, and rule identities. Reject stale or inaccessible inputs.
2. Identify the target by exact requirement, scenario, field, screen, task, or test ID where available. For free text, match names and headings, then use semantic retrieval for additional candidates.
3. Follow links to applicable exceptions, definitions, permissions, shared decisions, and dependencies. Keep table headers and row relationships with the selected facts.
4. Compare the selection with the required inventory. Mark each required item as included, deliberately excluded with a reason, unresolved, or unreadable.
5. Widen the selection when a dependency is unknown, references disagree, or the evidence cannot support the requested conclusion. Stop only the affected work if a material decision remains unresolved.
6. Record the evidence identities used for generation and review. The reviewer must be able to retrieve facts omitted by the writer.

### 4.3 Assemble the request

Use the existing `AIRequest` contract. A stage supplies the task and its specific checks. A shared policy provides consistent sizing, evidence identity, and fallback handling.

| Block | Content | Reuse rule |
|---|---|---|
| Instructions | Role, evidence handling, acceptance rules, and response contract | Stable for the same task type and prompt version |
| Shared evidence | Applicable project rules and decisions common to related calls | Cache only within the authorized project scope and exact evidence version |
| Local evidence | Relevant passages, fields, code, scenarios, or test results | Select per target. Keep source IDs and locators. |
| Current state | Prior candidate or relevant excerpt, changed values, latest failed check | Keep dynamic. Include only facts needed to interpret the change. |
| Task | One requested operation and explicit success criteria | Always current. Avoid repeating the evidence. |
| Output schema | Required result fields, source references, and unresolved gaps | Use a compact typed schema. Validate the full domain result after assembly. |

**Example of a local repair request**

```text
Task          Correct the denial path for the selected review action.
Target        FLOW-04, branch B2
Evidence      REQ-002, approved permission rule and exception
Current       Branch B2 writes the record before checking authorization.
Expected      Deny the action before the write. Preserve the existing record.
Return        Changed steps and links, exact evidence IDs, unresolved questions.
Verify        Recheck every scenario using B2 and the shared authorization guard.
```

This is a proposed request shape, not a production prompt. The host supplies the actual evidence and validates the returned changes.

### 4.4 Measure the entire request

Reuse `request_payload_bytes` and `input_allowance` in `core/v1/services/agents/runtime/budget.py`. Record the estimated size of instructions, evidence, messages, schema, and output reserve. Compare it with the actual provider usage. Bytes are useful for preflight checks, but they are not token counts.

| Request type | Trial input range |
|---|---:|
| Routing, classification, narrow question | 2,000–4,000 tokens |
| Requirement, mapping group, or case group | 6,000–12,000 tokens |
| Workflow, architecture, or shared review | 12,000–24,000 tokens |
| Coding turn | 16,000–32,000 tokens |
| Local repair | 4,000–8,000 tokens |

These ranges are experiment settings. Reserve output space separately. When a request is too large, remove duplicates and irrelevant history first, then select evidence by dependency, then partition independent work. If a shared rule remains necessary, retain it and explicitly permit a wider request. Never silently truncate a required section.

Gemini's provider adapter can compact schemas and test walkthroughs after the stage builds its request. Record the size before and after those transformations. Distinguish logical prompt size, bytes sent over the network, and provider-reported tokens, including cached input.

## 5. Inputs from one paragraph to 100 documents

### 5.1 Format-specific handling

| Input | Preserve | Reduce or automate |
|---|---|---|
| Short text and chat | Exact action, target, relevant decision, and edit authority | Exclude unrelated history. Use deterministic actions for exact renames. |
| BRD, DOCX, searchable PDF | Heading, paragraph, page, table, version, and exact quotation | Extract once. Keep the full text when it fits and is relevant. |
| Scanned PDF and images | Page order, original page, extracted text, and uncertain readings | Use searchable text first. OCR only missing pages. Cache page results and retry unreadable pages independently. |
| CSV and workbooks | Sheet, row, column, type, unit, exact identifier, and formula or value where applicable | Profile complete columns in code. Use samples to explain format. Verify uniqueness and counts against all relevant rows. |
| Decision tables | Headers, row order, conditions, exceptions, defaults, and priority | Keep each decision group intact. Do not sample away an exception. |
| API contracts and JSON | Schema paths, required fields, references, error responses, and constraints | Parse and resolve references in code. Retrieve only the endpoints used by the task. |
| Flow and ER diagrams | Stable nodes, edges, entities, keys, and record operations | Traverse the graph for impacted paths. Reuse shared steps. |
| Source code | File identity, symbols, imports, interfaces, tests, and relevant code | Use the repository index and exact-version reads. Retrieve full shared code when impact is uncertain. |
| Logs and reports | First actionable failure, expected and actual outcome, cause, and repetition count | Collapse duplicate messages. Keep the full log accessible for investigation. |

### 5.2 Large-corpus capacity

The current defaults in `config/v1/metiq_config.py` are 20 sources for ordinary selection, 150,000 prepared source bytes, 45,000 bytes per evidence chunk, and 200 OCR pages per PDF. Clarification and Context Package use the large-corpus path, which bypasses the ordinary document-count limit. The active deployment settings must be checked before testing.

At 100 documents the current initial allowance for a reduced document is about 1,350 bytes. The underlying extraction already preserves a fact ledger and can reuse matching results. The problem is trying to fit the evidence needed for a complete project into one prepared view. A dense corpus can exceed that allowance or require lossy reduction.

| Searchable workload | 100 × 100 pages | 100 × 200 pages |
|---|---:|---:|
| Illustrative extracted text at 2,000 UTF-8 bytes per page | 20 MB | 40 MB |
| Approximate 45,000-byte extraction calls | 500 | 900 |
| Approximate 90,000-byte extraction calls | 300 | 500 |
| Modeled reduction in extraction calls | 40% | 44% |
| Fully scanned equivalent, before evidence extraction | 10,000 OCR calls | 20,000 OCR calls |

The estimates round chunks per document and exclude boundary overlap, repeated content, retries, reduction, and review. The larger chunk is a trial only. A larger input can slow each request or produce an incomplete answer. Reprocessing one of 100 equally sized documents avoids about 99% of a full rescan, but existing document caching already provides some of that benefit.

### 5.3 Process the corpus as resumable work

1. Create a manifest with selected document IDs, versions, checksums, permissions, page counts, and extraction status. Keep one project snapshot across all batches.
2. Extract and index documents incrementally. Preserve stable locators for headings, pages, table rows, and original source spans. Do not hold all uncompressed content in memory.
3. Divide work by logical sections and complete decision groups. Carry headers, exceptions, and cross-references with the corresponding rules. Retain source positions when identical content occurs more than once.
4. Persist each verified extraction group. Key reuse by project scope, extractor version, source content, and relevant surrounding context. A changed table heading can invalidate otherwise identical rows.
5. Reconcile the complete source inventory. Group evidence by business topic, preserve conflicting claims, and verify original quotes. Do not treat an unreadable document as empty or automatically resolved.
6. Generate focused prompts from the index. Keep the full inventory available to the reviewer. If a necessary group exceeds the budget, split it and run a shared consistency check.
7. Resume after an interruption using verified checkpoints. Recheck the manifest before publishing. If a source version changed, rebuild the affected groups and their dependencies.
8. Report progress by documents, pages, and verified groups. Show unresolved evidence, failed sources, and the reason a complete review cannot be approved.

**Capacity decision.** Run searchable and scanned workloads separately. The 100-document target is proven only when the full inventory is accounted for, the system stays within its configured worker and provider limits, and interruption recovery succeeds. A response that summarizes a subset does not establish capacity.

## 6. Implementation sequence

### Phase 0. Establish the baseline

**Owner:** Runtime and evaluation engineers.

- Freeze a comparison set with exact inputs, model routes, prompt versions, thinking levels, worker capacity, runtime images, and cache state.
- Measure request assembly, queue time, provider time, validation, repairs, and critical-path duration. Count physical sends separately from logical requests, cache hits, and reused results.
- Instrument the existing `ObservedProvider` and `WorkflowObservations` in `core/v1/services/telemetry/observations.py`. Reuse the reporting paths in `core/v1/services/telemetry/metrics.py`.
- Record stage, operation, input-size band, evidence count, token usage, cache status, fallback reason, validation outcome, and time to verified result. Keep source text, credentials, and personal data out of the telemetry.
- Keep separate counters for attempts with missing usage, background work, and discarded speculative calls. Do not add nested task time to the parent Build execution.

**Exit check:** Reconcile a sample of complete project runs with the model-call records. Confirm that a retry is counted once and that incomplete usage is visible. Measure ZIP preparation separately from final regression.

### Phase 1. Bound Code build requests

**Owner:** Build and model-runtime engineers. This is the first production experiment.

1. Instrument `_coding_request`, `_pack_coding_plan`, `history_budget`, and `_turn_message` in `core/v1/services/build/coding_agent.py`. Compare the configured context target with the full request size and reported tokens. Check the effective configuration before changing defaults.
2. Extend `coding_context`, `verification_context`, and `repair_context` in `core/v1/services/build/prompt_context.py`. Reduce the request to the active task, relevant interfaces, approved constraints, affected cases, and required fixtures.
3. Reuse the existing file inventory and evidence-read tools. Keep exact current-source identities and the most recent diagnostic. Load unrelated code only when a dependency requires it.
4. Keep the complete approved stylesheet available for visual work, including responsive rules. Use the reviewed screen plan and only the screen details needed for the task.
5. Preserve the exact accepted tests. A repair to an application must not weaken its assertions or change the expected behavior.
6. Reuse developer checks only for matching source and check inputs. Use the existing task handoff, journal, and checkpoint mechanisms after transport interruption. If the same failure recurs, compare evidence and diagnose the cause before another edit.

**Exit check:** A localized edit completes with fewer input tokens and no lost requirements. Required tests still run on the exact final source. An interrupted task resumes without regenerating completed work. Review separately the number of turns, time per turn, and time to a verified build.

### Phase 2. Make evidence selection reusable

**Owner:** Context and lifecycle engineers.

- Extend the existing `EvidenceIndex` and `ProjectReferences` in `core/v1/services/lifecycle/evidence_index.py`. Start with exact IDs, headings, and reference edges. Use semantic retrieval only to find additional candidates.
- Reuse `SourceContextBuilder`, `PreparedSource`, `core/v1/services/context/source_inventory.py`, and `core/v1/services/context/package_passages.py` for source identity, original passages, and obligation checks.
- Keep two separate records. The first is the complete project inventory. The second lists the source passages, decisions, and obligations included in the current request. Store the reason for any exclusion or wider fallback.
- Bind reusable results to project and version, source identity and content, task scope, linked decisions, prompt and schema versions, model configuration, and review policy. Recheck authority on every reuse.
- Keep the existing immutable approval model. Use dependency links to narrow work within a revision. Changing which approvals may carry forward requires a separate lifecycle decision and regression coverage.
- For an exact title-only rename, use `core/v1/services/requirements/title_edits.py` and the existing chat or manual edit path. Preserve the original signed document and record the new display title in audit history.

**Exit check:** An authorized rename generates no model call or downstream job. A changed permission reaches every dependent story, workflow, screen, and test. Missing or contradictory links cause a wider review. A cached result from a different project version cannot satisfy the request.

### Phase 3. Support the 100-document workload

**Owner:** Ingestion and runtime engineers.

1. Extend `LargeSourceEvidence.prepare`, `_cached_digest`, `_chunks`, and `_load_or_extract_chunk` in `core/v1/services/context/large_source_evidence.py`. Keep the existing manifest and source-level caches. Add stable section identities for incremental extraction after a file changes.
2. Build the complete inventory before reducing it into model inputs. Bind each extracted fact to its exact passage and source position. Preserve duplicate locations and conflicting claims.
3. Compare the current 45,000-byte chunks with 90,000-byte chunks and a section-aware variant. Measure call count, latency, output completeness, quote accuracy, and retry frequency. Use the larger variant only for formats that pass the comparison.
4. Use `core/v1/services/context/pdf_evidence.py` for searchable pages and OCR recovery. Benchmark an optional local OCR path for scanned pages. Route uncertain text and complex layouts to the existing model path. Verify exact numbers, identifiers, table alignment, and exceptions before accepting the OCR result.
5. Use bounded concurrency across the project. Avoid launching one full worker pool per file. Reuse `ModelWork` and the existing worker limits. Checkpoint each completed group and leave failed groups explicitly pending.
6. Treat an edit during extraction as a new source snapshot. Reconcile unchanged sections, reprocess changed and dependent sections, and recheck the complete manifest before publication.

**Exit check:** Both searchable workloads complete with every source accounted for and no silently omitted rules. Scanned input is reported separately. Resume a stopped run without repeating eligible completed groups. Verify the cost and latency of one document change and one shared rule change.

### Phase 4. Extend the policy across stages

| Stage | Implementation focus | Required verification |
|---|---|---|
| Clarification | Reuse indexed evidence. Send only the answer and linked rules for follow-ups. | Keep the independent check when a first pass finds no questions. |
| Context Package | Reuse verified passages. Review changed sections with their linked scope and permissions. | Check coverage against the source inventory and preserve exceptions and unresolved decisions. |
| Business requirements | Assign rule IDs to stories. Start independent writers when their inputs are settled. | Verify the complete baseline and scenario consistency. Keep the plan review where ownership is uncertain. |
| Data sources | Share file profiles and field identities across stages. | Distinguish observed, missing, and authorized generated inputs. |
| Field mapping | Scope by source and target field. Reuse verified mappings and transformations. | Check joins, units, shared keys, missing values, and affected requirements. |
| Data flow | Use the shared graph and relevant mappings. Generate presentation views from verified paths. | Verify conditions, approvals, record writes, recovery, and shared paths. |
| ER diagram | Build known fields from mappings. Add the record operations and relevant relationship rules. | Check required writes, constraints, relationships, and deletion behavior. |
| Architecture | Use requirements, system boundaries, security decisions, and a compact storage summary. | Retrieve exact ER constraints when they affect a decision. Verify access and deployment boundaries. |
| Test cases | Use the owning requirement, scenarios, and applicable field constraints. | Check complete scenario coverage, permissions, denial paths, and expected effects. |
| Interactive prototype | Use the reviewed screen plan and relevant journeys. Repair only affected screens or shared controls. | Run affected browser checks and verify cross-screen behavior. |
| Synthetic test data | Generate predictable fixtures in code. Supply only relevant constraints and setup rules. | Verify complete schema, case links, shared records, totals, and isolation. Apply coverage checks to uploads too. |
| Implementation plan | Reuse approved outcomes and test prerequisites. Supply task-specific design details. | Check task ownership, dependencies, and when each case can actually run. |
| Code build | Use the focused request path from Phase 1. | Run required source, integration, and acceptance checks on the current build. |
| Application testing | Use the pinned approved source, executable suite, fixtures, and runtime. | Complete the final regression. No model-generated pass or fail judgments. |
| Handover | Reuse verified exports and serve a file manifest before ZIP preparation. | Preserve exact source and test identities. Keep final regression and business UAT results separate. |

Implementation anchors include `requirements/story_generation.py`, `requirements/case_design.py`, `data_design/evidence.py`, `data_design/flow_review.py`, `prototype/drafting.py`, `prototype/patch_review.py`, `delivery_stages/fixture_review.py`, `planning/drafting.py`, and `build/final_testing.py` under `core/v1/services/`.

### Phase 5. Improve retries and review reuse

**Owner:** Model runtime and stage owners.

| Failure | Required response |
|---|---|
| Invalid schema or missing ID | Check the actual field and expected schema. Request a correction only for the invalid part if the rest is verified. |
| Citation has an extra prefix | Reuse the requirements citation repair in `core/v1/services/agents/runtime/quality_review.py`. Require a unique quote, agreeing path, correct owner, and eligible field. |
| Review of 53 rows rejects one citation | Retain the 52 valid verdicts only while their evidence and candidate fields match. Correct or retry the rejected row and validate the merged set. |
| Closed Context gains new owner questions in a story repair | Use the existing closed-context patch guard. Preserve the supported correction and run full independent review. If the patch makes no useful change, reject it. |
| Repeated failed response | Compare the defect and source state with the prior attempt. Stop identical retries. Select a new repair, widen evidence, or surface the exact blocker. |
| Provider timeout or interruption | Resume verified work and retry only unfinished requests under the existing runtime budget. |
| Permission or business conflict | Keep the disputed behavior unresolved. Ask the owner one question if the approved evidence cannot settle it. |

Use `core/v1/services/agents/runtime/quality_review.py` for coverage, citations, and retry patches. Use `core/v1/services/agents/runtime/model_work.py`, `core/v1/services/agents/runtime/model_routes.py`, and `core/v1/services/telemetry/observations.py` for request sharing, route selection, and retry accounting. Keep raw output and original evidence available to the authorized validator.

## 7. Benchmark and release criteria

### Workload matrix

| Workload | What must be proved |
|---|---|
| One short brief with no open decisions | Complete evidence and no unnecessary splitting |
| One-page permission policy with a hidden exception | Correct denial behavior despite the short input |
| Several overlapping and conflicting documents | Source precedence, linked exceptions, and unresolved conflicts |
| Workbook with rare errors and leading-zero IDs | Whole-column uniqueness, exact field identity, and correct exception handling |
| Mixed searchable and scanned PDFs | Page-level evidence, unreadable-page handling, and OCR recovery |
| 100 searchable documents of 100 pages each | Complete inventory, bounded memory, and recoverable progress |
| 100 searchable documents of 200 pages each | Same checks at 20,000 pages, including cross-document obligations |
| Equivalent scanned workload | Separate OCR latency and token usage, accurate tables, and exact references |
| Single-document edit and shared-rule edit | Reuse only work with verified unchanged dependencies |
| Build with repeated errors and interrupted execution | Fewer repeated calls, safe recovery, and final source verification |

Create controlled fixtures with known outcomes and deliberately seeded omissions, conflicts, and cross-document references. Include an exception in the final section, a rule split across pages, a row whose meaning depends on a header, and a changed permission that affects multiple workflows. Use synthetic or explicitly authorized examples for live comparison.

### Measurement method

- Run old and proposed paths against the same inputs, model settings, and capacity. Alternate run order. Measure cold and warm caches separately.
- Start with three paired runs per representative fixture to find defects. Expand the release sample across independent projects and report uncertainty. Treat a small-sample 95th percentile as exploratory.
- Compare time to verified output, including retries and failures. Report median and 95th percentile by workload. Track throughput and peak memory separately for large corpora.
- Count physical provider calls, reported input and output, cached input, unconfirmed usage, model repairs, reused results, and speculative work discarded.
- Have an independent reviewer compare both outputs with the known source obligations. Check semantic errors as well as ID coverage. Do not use agreement between two model reviews as the sole accuracy measure.
- Measure regression and handover assembly independently. Keep manual approval and UAT waiting time outside automated processing metrics.

### Release gates

| Gate | Required outcome |
|---|---|
| Evidence integrity | No stale, cross-project, or unauthorized evidence reuse. Every selected source is accounted for. |
| Critical behavior | No missed critical permissions, exclusions, or mandatory outcomes in the evaluation set. No increase in false approvals or material omissions. |
| Revisions | Title-only rename creates zero downstream jobs. A material edit rechecks all affected consumers. |
| Large inputs | Both 100-document sizes complete on the approved test environment or produce an explicit, recoverable capacity error. Only successful, complete runs qualify for a capacity claim. |
| Latency | Lower median time to verified output and no material increase in the slowest runs. Investigate regressions by workload before enabling that path. |
| Token usage | Lower total reported tokens per verified output. Report uncached and cached inputs separately. |
| Build quality | Required checks pass on the exact source, test suite, fixtures, and runtime. Recovery does not weaken the tests. |

### Regression suites

Run the existing suites for each changed area and add focused regressions for uncovered cases. From `aiae_development/backend`, use the project's configured virtual environment and isolated test database.

```bash
.venv/bin/python -m unittest tests.test_workflow_observations tests.test_lifecycle_budget tests.test_gemini_prompt_cache tests.test_coding_agent
.venv/bin/python -m unittest tests.test_large_source_evidence tests.test_source_context_builder tests.test_tabular_evidence tests.test_evidence_index tests.test_evidence_scope
.venv/bin/python -m unittest tests.test_chat_changes tests.test_requirements_revision tests.test_story_generation tests.test_artifact_quality_review
.venv/bin/python -m unittest tests.test_planning_test_dependencies tests.test_task_source_handoff tests.test_final_testing_lifecycle tests.test_handover_validation
```

Add separate capacity and live-model comparisons. Unit tests establish routing and validation behavior but cannot establish provider latency or semantic accuracy across projects.

## 8. Rollout and recovery

1. **Observe first.** Calculate proposed request sizes and evidence selections without changing the live request. Compare selected IDs and identify uncovered obligations.
2. **Enable targeted Build requests first.** Use a per-project switch and monitor recovery, repeated turns, test coverage, and rejected edits.
3. **Enable evidence reuse by stage.** Start with exact matches. Expand to verified dependency-based reuse after the revision tests pass.
4. **Pilot large-corpus processing.** Run the 100-document workloads with agreed model budgets. Use the approved provider and data handling settings for the project.
5. **Expand only after the release gates pass.** Keep separate controls for prompt sizing, evidence reuse, chunk sizing, and review changes. Roll back the affected option if performance or coverage regresses.

On rollback, retain verified source indexes and historical evidence. Never reuse a result produced under an incompatible policy. Resume from the most recent valid checkpoint or rebuild the affected group. Do not change signed decisions or rebuild a live project merely to collect comparison data.

## 9. First engineering tickets

| Order | Ticket | Definition of done |
|---|---|---|
| 1 | Record complete request size and usage by call | A single trace connects task, model send, tokens, cache usage, validation, and outcome. |
| 2 | Bound the Code build request | Oversized fixed evidence triggers scoped retrieval or an explicit wider request. Required diagnostics survive compaction. |
| 3 | Add dependency records to verified results | Reuse decisions explain which evidence matched and why a wider review was required. |
| 4 | Add resumable section indexing | Replacing a single section reuses independently verified unchanged sections and preserves exact citations. |
| 5 | Run the 100-document comparisons | Publish completeness, requests, tokens, latency, peak memory, and interruption recovery for each workload. |
| 6 | Roll out stage-specific selection and repair | Each enabled path meets its quality and latency gates. |
| 7 | Publish the go/no-go report | Report achieved savings, failed cases, capacity limits, and the next measured bottleneck. |

### Related project evidence

- [Lifecycle context and verification](../lifecycle-context-verification.md)
- [Clarification and Context Package performance](../context-efficiency-2026-12-28.md)
- [REQ-002 evidence coverage trial](../req-002-coverage-trial.md)
