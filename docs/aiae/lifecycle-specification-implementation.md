# Lifecycle implementation and verification

The five specifications cover 15 stages. Intake supplies their shared index. The table describes the production paths and the changes that cause AIAE to expand a review. An inherited verification record identifies previously checked work. A human approval remains bound to the artifact and project version that received it.

| Stage | How AIAE selects and checks the work |
| --- | --- |
| Input index | Bind each selected source to its project, version and checksum. Reuse verified extraction and tabular profiles. Keep superseded files available in the history. |
| Clarification | Link questions and answers to the governing passages. Reuse settled answers. Check an apparently empty first scan independently. A replacement source can reopen decisions that depend on its changed rules. |
| Context Package | Keep rule evidence, formal decisions and open items together. Check references in code and review meaning against source evidence. Apply a correction to its cited section. Complex grants, exceptions and denials retain an independent access review. |
| Business requirements | Assign rules to stories and send writers their assigned evidence and shared constraints. Writers with clear assignments can proceed together. Independently review the assembled baseline and its observable scenarios. A uniquely attributable citation can be corrected locally. |
| Data sources | Profile selected files once and reuse exact headers, formats, units and sample evidence in Field mapping. Distinguish an observed sample from production access or an approved generated value. |
| Field mapping | Check field bindings, compatible types for direct copies, join consumers, missing-value handling and requirement feasibility. A changed field can invalidate its group. Ambiguous dependencies expand the review. |
| Data flow | Build views from the shared graph. Check edges, outcomes, writes, coverage and external verification activities. Follow explicit references between scenarios. A caption-only change uses the display and audit paths. |
| ER diagram | Populate known fields from approved mapping evidence. Review keys, relationships, mandatory writes and recovery operations. Reuse an entity check only when its projected evidence and candidate match. |
| Architecture | Draft from the system boundaries and a compact storage summary when the summary preserves the governing constraints. Keep interfaces, permission boundaries, deployment decisions and failure paths available for independent review. A change to a shared control expands the affected checks. |
| Test cases | Give a writer its requirement, scenarios, data constraints and relevant access rules. Check case-to-scenario coverage and the assertions. Preserve an ID for wording edits. Record a replacement and retire the old case when the tested behavior changes. Optional deferrals are visible. |
| Interactive prototype | Use the reviewed screen plan, role actions, record bindings and expected results. Exercise the generated UI in a browser. When persistence is required, change state, reload the document and check the result. A shared control change reopens its dependent journeys. |
| Synthetic test data | Generate recognized predictable setups in code. Review complex eligibility or cross-record conditions. Validate uploaded and generated datasets against the approved cases and ER constraints, including counts, parent rows and isolated negative inputs. |
| Implementation plan | Read the structured stories back from the approved Requirements rendering. Reuse settled outcomes, exclusions and dependencies. The first writer can use the fixture index and share repeated mapping, flow and Architecture definitions. ER overrides stay explicit. The independent review receives the original fixture rows. Check ownership and feasibility before assigning the work. Keep original documents available for gaps. Unassigned decisions or an unfamiliar rendering retain the extraction path. |
| Code build | Give each task its criteria, owned cases, files and connected interfaces. Independent tasks can proceed when another needs a decision. Verify the working files and frozen tests before reusing a checkpoint. Recheck merged work. Count avoided model dispatches and test executions separately. |
| Application testing | Resolve the approved build and frozen suite by fingerprint. Run a complete independent regression with clean state in the pinned runtime, with zero model calls. Balance independent groups using measured durations and keep ordered or shared-state tests together. Missing, failed or unexpected cases remain visible to QA. |
| Handover package | Recheck access, approval and lineage on each request. Serve the verified file list and selected previews before a ZIP is requested. Download uses a checksum-verified archive. The summary and automated-results CSV use the final regression. Build checks are labeled separately. The business tester supplies UAT results and sign-off. |

### Where to inspect the behavior

| Phase | Representative checks in the repository |
| --- | --- |
| Requirements | [Clarification follow-up](../../aiae_development/backend/tests/test_clarification_follow_up.py) · [Section-level Context repairs](../../aiae_development/backend/tests/test_context_package_revision.py) · [Persisted requirements and decisions](../../aiae_development/backend/tests/test_requirements_lifecycle.py) |
| Design | [Shared file profiles](../../aiae_development/backend/tests/test_source_profile_reuse.py) · [Mapping groups](../../aiae_development/backend/tests/test_mapping_batches.py) · [Flow views and scope](../../aiae_development/backend/tests/test_flow_views.py) · [ER decisions](../../aiae_development/backend/tests/test_er_decisions.py) · [Architecture writer](../../aiae_development/backend/tests/test_architecture_draft.py) |
| Validation | [Test evidence selection](../../aiae_development/backend/tests/test_case_scope.py) · [Browser actions and reload](../../aiae_development/backend/tests/test_prototype_navigation.py) · [Fixture counts and isolation](../../aiae_development/backend/tests/test_fixture_counts.py) |
| Build | [Planning from approved scenarios](../../aiae_development/backend/tests/test_planning_drafting.py) · [Shared design definitions and fallback](../../aiae_development/backend/tests/test_planning_design_contract.py) · [Workers, dependencies and independent delivery](../../aiae_development/backend/tests/test_task_build_lifecycle.py) |
| Handover | [Final regression, QA approval and preview](../../aiae_development/backend/tests/test_final_testing_lifecycle.py) · [Archive and UAT integrity](../../aiae_development/backend/tests/test_handover_validation.py) |

### Verification results

All 3,692 distinct backend tests passed across the verification runs. The four discovery groups contained 3,689 tests. Their 3,594 default checks passed, and all 95 opt-in checks passed separately. Two additional Planning cases and one new Python container case passed in focused runs. The frontend passed 144 unit tests and 37 Playwright tests. Backend lint, frontend lint and the production frontend build passed. Vite warned about large editor bundles.

The 96 opt-in checks now cover 48 browser cases, 35 Build and verification cases, five isolated web runtime cases and eight PostgreSQL migration and restart cases. The web tests used the pinned offline npm fixture. Concurrent first-use provisioning used a temporary scratch image. The runtime tests used installed images.

### Change and recovery checks

- Renaming REQ-002 produced zero downstream jobs in a rollback-isolated replay. A browser and database replay of a Data Flow caption edit also preserved the graph and its approval. [REQ-002 replay](req-002-coverage-trial.md)
- Changing a uniqueness rule rechecked its owner. Changing an entity field or its type invalidated the affected Design evidence. Under **Version → View verification details**, the reviewer can inspect which Design groups were checked again and which inherited verification. [Change replays](lifecycle-context-verification.md)
- The Build scheduler delivered an independent sibling while another task awaited an owner decision. A changed file on disk forced a fresh check. A shared file or directory prevents conflicting parallel edits. [Build recovery tests](../../aiae_development/backend/tests/test_build_checkpoint_recovery.py)
- The final regression and Handover tests exercise an actual QA decision, rejection after an approval changes, previews before ZIP creation, archive corruption, and different native results in the Build and final reports. [Final regression and approval tests](../../aiae_development/backend/tests/test_final_testing_lifecycle.py) · [Handover integrity tests](../../aiae_development/backend/tests/test_handover_validation.py)
- A missing or corrupt generated file triggers one rebuild after approval and source checks. A damaged cached workbook is regenerated from the approved data. A revoked approval or unavailable input stops delivery. QA checks the Build input inventory and compares the saved native test names against the frozen suite, including reports saved before unexpected tests were listed. On merged builds, Git checks need matching evidence and the delivery receipt must identify the tested commit. Archive-specific checks wait for packaging and deferred optional cases remain visible.
- The older Python standard-library runner records per-method JUnit evidence from execution. Developer and acceptance tests have separate reports. An unstarted acceptance method cannot pass because a developer test used the same name. Historical aggregate-only results need a new execution before they can support a case-level verdict. [Container evidence tests](../../aiae_development/backend/tests/test_build_runner.py)

### Paired measurements

| Measurement | Baseline | Changed path | What it establishes |
| --- | --- | --- | --- |
| Gemini Context and Requirements reviews, four matched synthetic cases | 8 sends, 23,885 input tokens | 7 sends, 20,709 input tokens | Both caught all four seeded defects with zero incorrect verdicts in this sample. Median time was 17.36 s and 16.85 s respectively. Nearest-rank p95 was 18.64 s and 22.36 s. |
| Gemini simple permission confirmation, one additional matched case | 2 sends, 5,612 input tokens, 9.19 s | 1 send, 3,313 input tokens, 13.52 s | Both arms returned the expected verdict. The baseline reviewers can run concurrently. |
| Gemini replication, four synthetic cases in reverse order with the arms reversed | 8 sends, 23,885 input tokens, median 15.79 s, p95 22.33 s | 6 sends, 17,479 input tokens, median 13.13 s, p95 17.06 s | Both paths caught all four seeded defects. Neither produced an incorrect approval or rejection on these four cases. This measured independent reviews of fixed candidates. |
| Data sources and Architecture writer Context, file-only replay on the same approved project | 40,097 bytes each | 38,141 bytes each | Each packet retained all 156 original rule texts. The project included 73 workflow steps, 123 transitions and 124 scenarios. |
| Architecture route evidence on that project | 130,208 bytes | 110,964 bytes | All 124 scenario routes round-tripped. The ER evidence remained 25,648 bytes because this project needed the full constraints. These are input sizes. |
| Data Flow scope selection, 21 local pairs with 11 requirement groups and 126 scenarios | Per group, median 57.11 ms, p95 71.55 ms | Batched, median 9.02 ms, p95 10.41 ms | Both strategies returned identical scope membership. |
| Earlier REQ-002 test-case draft and independent review, same project | 312,833 input tokens, 61.14 s | 242,121 input tokens, 69.17 s | The focused arm used 22.6% fewer input tokens and took 8.03 s longer. |
| Implementation plan, local replay of approved Design evidence with a synthetic fixture index | 455,090 source bytes | 416,002 source bytes | Shared definitions reduced the first packet by 8.6%. The planner still receives shared interfaces and security controls across the whole graph before individual task ownership is known. This measured a prepared packet only. |
| Build from scratch versus recovery before independent source review, three matched pairs | 5.51 s median, five local provider dispatches and one Docker run per pair | 0.064 s median, one local provider dispatch and zero repeat Docker runs | All three pairs retained the same checked source and native test evidence, including two passing tests. Both reuse counters appeared in every resumed run. The provider was a local fixture. |
| Handover file list and first preview, 20 matched local pairs | 28.55 ms median, 30.15 ms p95 | 16.62 ms median, 22.68 ms p95 | Each pair used 49 files and 1,572,898 bytes. An additional first ZIP download took 43.33 ms median. Reopening and verifying the cached ZIP took 1.26 ms median. |
| First README via the full ZIP versus direct preview, 20 cold pairs through the local HTTP app | 114.31 ms median, 146.17 ms p95 | 87.05 ms median, 168.32 ms p95 | Both routes returned identical README bytes for the same QA-approved synthetic build. This measured PostgreSQL and application access checks with in-memory source storage. The direct route improved median time. Its p95 was higher in this run. |

### Design evidence replay

The replay used seven approved artifacts and three selected sources. Both paths accepted the saved result and rejected a seeded invalid reference at each stage. Each measurement compares all available source bytes with the bytes supplied to the first writer. The full envelope is a reference size. Token counts and model response time were outside this replay.

| Section | Full evidence bytes | First writer bytes | Reduction |
| --- | ---: | ---: | ---: |
| Data sources | 236,558 | 223,709 | 5.4% |
| Field mapping | 266,872 | 239,828 | 10.1% |
| Data flow | 343,661 | 274,341 | 20.2% |
| ER diagram | 617,995 | 385,305 | 37.7% |
| Architecture | 636,108 | 394,834 | 37.9% |

[Design measurements](design-evidence-measurements.json) · [Replay script and required manifest fields](../../aiae_development/backend/scripts/benchmark_design_evidence.py)

### Review rollout

The original two Gemini experiments used 18 provider sends and synthetic evidence. The follow-up replication used another 14 sends on synthetic inputs. Review consolidation stays opt-in through `GEMINI_CONSOLIDATE_PROVEN_REVIEWS`. The initial p95 regressed and the repeat improved. With four cases the nearest-rank p95 is the slowest observation. Both arms sent identical requests for the ambiguous Requirements example, yet its timing reversed on repeat. The clean Context example still took 1.67 s longer with consolidation because the two original checks could overlap. The smaller prompt applies only to one source, one section, one supported grant and an empty inventory. Extra statements, exceptions, denials or missing proof trigger the separate access audit. [Four-case results](../early-review-paired-trial.json) · [Permission confirmation](../early-review-grant-confirmation.json) · [Reversed-order replication](../early-review-paired-replication.json)

### Build and Handover measurements

For a signed-in project, `GET /api/v1/systems/{id}/workflow-metrics` returns `model_dispatches_avoided` and `test_executions_avoided` per stage. The field `build_reliability.time_to_first_verified_build_ms` measures wall time from the first Build command in the project version to the earliest qualifying verified candidate event. It includes queueing, failed commands, backoff, decision waits and retries. It is null until a verified candidate exists. Parallel tasks do not inflate this interval. The local comparison includes source, verifier and image identities for the reproduced builds. [Recorded Build and Handover measurements](lifecycle-local-measurements.json)

The latest HTTP measurement ran 50 pairs before and 50 after consolidating evidence reads. Each request checks visibility, the active project version, both approvals and each approval’s own input fingerprint. Both paths returned identical README bytes in every pair. The repeat used the first direct preview’s cache.

| Request | Median before → after | p95 before → after | Median SQL statements before → after |
| --- | ---: | ---: | ---: |
| First preview | 58.50 → 40.63 ms | 109.71 → 55.05 ms | 47 → 31 |
| Repeat preview | 27.63 → 13.23 ms | 44.84 → 17.85 ms | 34 → 18 |
| First ZIP and README extraction | 66.07 → 48.76 ms | 112.99 → 56.27 ms | 47 → 31 |

The 50-pair runs disabled asyncio debug instrumentation. The earlier 20-pair HTTP numbers used the default test loop. Machine load varied between runs, so the query counts are a more reliable measure of avoided work.

The Handover component measurement excludes database access. The HTTP replay includes database access and runs the application in-process. Neither includes browser rendering or an external network transfer. Run `python -m scripts.benchmark_handover_preview` from the backend for the component comparison, or add `--api` for the rollback-isolated HTTP replay. [Reproducible Handover benchmark](../../aiae_development/backend/scripts/benchmark_handover_preview.py)

End-to-end median and p95 across the lifecycle, including failed attempts and retries, still require matched deployments and representative project runs. The pinned runtime is reused on a host where Build has already prepared it. The current measurements do not cover cold runners on a different host or the accuracy of unseeded business judgments.
