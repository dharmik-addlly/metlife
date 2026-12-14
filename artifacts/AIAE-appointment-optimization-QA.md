# Appointment Register optimization QA

14 December 2026 at 15:56 IST

[QA Appointment Register Optimization Rerun](http://localhost:5184/systems/d11c7c0f-0035-4ccc-a48f-3c1ccab15b5b)

The rerun used the same synthetic BRD and 45-day business decision as the earlier Appointment Register QA. It uses a fresh database and local Docker for Build. GitHub delivery is disabled. The Azure and AKS deployment preference and network and monitoring scope arrived after initial architecture approval and were processed as requirement revisions. The Key Vault mapping was checked during architecture review. Timing and token differences therefore include the added deployment scope and revision work.

[Verified AKS infrastructure map](AIAE-Appointment-AKS-map.png) · [Live Build task page](http://localhost:5184/systems/d11c7c0f-0035-4ccc-a48f-3c1ccab15b5b/build/tasks)

## Lifecycle and validation

| Stage or artifact | QA result | Evidence |
| --- | --- | --- |
| Context package | Pass | Revision 1, 1 review |
| Requirement baseline | Pass | Revision 3, 1 review |
| Data source catalog | Pass | Revision 3, 0 reviews |
| Data mapping feasibility | Pass | Revision 3, 1 review |
| Data flow design | Pass | Revision 3, 1 review |
| Entity relationship design | Pass | Revision 3, 1 review |
| Architecture design | Pass | Revision 4, 1 review |
| Azure deployment map | Pass | The map includes AKS, network and ingress, Azure Monitor, and Key Vault. |
| Test case baseline | Pass | Revision 3, 1 review |
| Html prototype | Pass | Revision 2, 1 review |
| Synthetic dataset | Pass | Revision 2, 2 reviews |
| Implementation plan | Pass | Revision 1, 2 reviews |
| Build candidate | Pass | Candidate revision 1 passed checks and is awaiting approval. The Build page returned HTTP 200 and displayed “Build complete” with no unexpected API or browser errors. |

All **5 implementation tasks** reached `checks_passed`. The final baseline passed **25 tests in total**, including **18 independent acceptance cases** and all **15 required cases**. The final review verdict was `ready`. The two remaining approved cases, `TC-019` and `TC-020`, were optional and had no executable evidence in the final baseline.

The retry restored four accepted tasks and finished the deployment task. Final Build run `11f2a925-f973-44c0-b226-93f9d5b8bf39`.

The deployment task documents HTTPS ingress, the Azure Virtual Network and private database connectivity, Azure Monitor and Container Insights, and Key Vault access through AKS workload identity. The generated candidate includes deployment guidance in its README. This QA used local Docker. Azure provisioning, deployable Kubernetes manifests, and a cloud smoke test remain outside the exercised scope.

## Dependency follow-up

The read-only candidate included `langgraph`, `langgraph-checkpoint-sqlite`, and `openpyxl` in its managed Python requirements. No application or test code used them. AIAE copied the shared toolchain inventory into the project manifest. The approved Appointment Register architecture selected none of these packages.

The Build manifest now includes opt-in packages only when the approved architecture selects them for a backend component. The QA image caches their wheels for offline use, and the project installs into its own Python environment. The cleaned copy changed only `backend/requirements.txt` and passed all 25 tests, including the 18 frozen acceptance cases, on the updated Docker image with zero model calls. A separate offline smoke test confirmed the base image excludes all four opt-in packages and the cached LangGraph and SQLite checkpointer packages install and import when selected. The historical candidate in the browser retains its original source and review evidence.

## Live timing and model usage

| Metric | Earlier run | Rerun | Change |
| --- | ---: | ---: | ---: |
| Build elapsed | 37m 32s | 35m 23s | -5.7% |
| Build decision pause | 1m 23s | 0m 0s | -100.0% |
| Clarification to Build approval gate | 65m 39s | 89m 44s | +36.7% |
| Workflow model calls | 145 | 201 | +38.6% |
| Workflow input tokens | 6,332,548 | 6,852,675 | +8.2% |
| Workflow reported cached input tokens | 2,334,395 | 2,542,040 | +8.9% |
| Workflow output tokens | 241,087 | 379,869 | +57.6% |
| Failed provider responses | 0 | 3 | — |
| Build model calls | 96 | 110 | +14.6% |
| Build input tokens | 5,383,903 | 4,807,324 | -10.7% |
| Coding input tokens | 2,883,181 | 1,658,683 | -42.5% |
| Coding median input tokens per call | 70,647 | 41,577 | -41.1% |
| Code review input tokens | 546,711 | 1,632,350 | +198.6% |
| Code review median input tokens per call | 68,060 | 59,034 | -13.3% |
| Diagnosis and repair input tokens | 573,590 | 251,982 | -56.1% |

Provider observations include actual follow-up requests made during the flow. Reported input includes cached input when the provider reports it. The model can choose a different task breakdown and repair path on each run, so measured differences describe this pair of runs.

## Issues and recoveries

| Stage or action | Classification | Observation |
| --- | --- | --- |
| Prototype superseded | Expected cancellation | Cancellation requested for the old synthetic prototype. The revised project remains active. |
| Worker cancellation cleanup | Investigate | The superseded prototype reached cancelled. The worker logged asyncpg transaction and rollback errors during cancellation. After the isolated worker reload, the AKS revision proceeded normally. |
| Superseded acceptance approval | Expected cancellation | Cancelled the automation's old-baseline action (cancelled). |
| Infrastructure map rendering | Investigate | AKS, ACR, Azure PostgreSQL and the local SQLite store are visible in the signed-in browser. Several technologies appear both as explicit nodes and as deployment cards. |
| Infrastructure map rendering | Resolved | The current browser map shows one AKS card and dedicated Azure Virtual Network, ingress, Azure Monitor, and Key Vault resources. The AI browser fixture verifies METIQ adapter and LangSmith observability labels. |
| start_synthetic_data | Investigate | {"system_id": "d11c7c0f-0035-4ccc-a48f-3c1ccab15b5b", "run_id": "44dcd6c3-beab-4be4-916c-8aaac435aa59", "error_code": "workflow_failed", "message": "Review the saved deliverable or request changes before generating another version."} |
| Invalidated approval recovery | Resolved | The fresh Synthetic Data run passed the generation gate without reusing the invalidated review. |
| Plan access | Expected rejection | HTTP 404 |
| Deployment-only sensitivity loop | Resolved | The deployment task had an empty executable case mapping. The probe gate now leaves cumulative local checks and independent review in force without repeatedly generating an impossible fault test. |
| TASK-001 | Investigate | Artifact outcome checks_failed; 3 checks; last check passed=False. |
| build_retry_scheduled | Recovered | {"stage": "build", "step": "build_retry_scheduled", "status": "queued", "message": "AIAE is retrying the build.", "error_code": "provider_invalid_response"} |
| build_retry_scheduled | Recovered | {"stage": "build", "step": "build_retry_scheduled", "status": "queued", "message": "AIAE is retrying the build.", "error_code": "provider_invalid_response"} |
| build_retry_scheduled | Recovered | {"stage": "build", "step": "build_retry_scheduled", "status": "queued", "message": "AIAE is retrying the build.", "error_code": "provider_invalid_response"} |
| workflow_failed | Investigate | {"system_id": "d11c7c0f-0035-4ccc-a48f-3c1ccab15b5b", "run_id": "e528de9f-2a9d-48e1-98a2-604e2340f720", "error_code": "provider_invalid_response", "message": "The generated output did not pass validation in this attempt."} |

## QA priorities

1. Reduce review and repair repetition by reusing verified results when the source, check scope, and reviewer inputs are identical. Compare the next two runs against the same approved scope. Review input per call improved, while total review input rose from 0.55M to 1.63M.
2. Verify that selected packages match the implementation. The saved architecture lists Alembic migrations and multipart form parsing. The candidate initializes tables through SQLAlchemy `create_all` and handles sign-in and appointment requests through JSON. The audit found no migration files or multipart paths. Validate the production migration flow and remove the multipart pin if those endpoints remain JSON-only.
3. Diagnose the transaction cleanup errors recorded when a prototype run was cancelled during a requirement revision. Verify a normal cancellation releases the worker and permits the next run without a reload.
4. Exercise the Azure deployment path separately with deployable manifests and a cloud smoke test. Local QA established application behavior and deployment documentation.

## QA fixes and verification

| Finding | Change and verification |
| --- | --- |
| Repeated code reviews | AIAE reuses a validated passing outcome review only when the source, test evidence, review scope, model configuration and instructions match. The replay regression made one provider invocation across two equivalent reviews and required a fresh review for changed source or executed cases. The previous live timing and token measurements remain the baseline. |
| Worker cancellation | Stream cleanup now drains the running graph before rolling back or storing observation rows. A PostgreSQL regression cancelled an in-flight query and successfully ran the next query through the same session. The durable worker, Build recovery, and lifecycle stream suites passed. |
| Dependency and migration mismatch | Multipart became an opt-in dependency. The appointment production image removes the unused pin, honors the configured PostgreSQL connection, and supplies a versioned Alembic migration with a database-backed readiness check. Local smoke verified migration, replay, authenticated appointment creation and retrieval, and preservation of data when adopting the matching legacy schema. The corrected source also passed all 25 tests, including the 18 frozen acceptance cases, in the isolated SQLite environment. |
| AKS deployment evidence | The revised package contains the workload, internal service, ingress policy, migration job, Key Vault workload identities and staging smoke command. Eight resources rendered successfully through Kustomize. Azure CLI listed no AKS clusters in the configured subscription, and no Kubernetes context was present. Live deployment and the Azure smoke test remain pending an authorized staging target. |

[Corrected Appointment Register AKS package](AIAE-appointment-aks-candidate.zip)

## Same-scope review token benchmark

The replay used the saved, synthetic Appointment Register Build source, approved evidence, frozen verification suite and actual check results. Both control and optimized reviews used `gemini-3.6-flash` with high review thinking. For the paired comparison, Tasks 3 and 4 used the same accepted predecessor evidence and retained their original UI screenshots. Both review paths accepted all 90 outcomes across those two gates. The optimized path carried 65 validated outcome rows and asked the model to assess the remaining 25. The replay ran code review only. Source generation and native checks were outside the measured interval.

| Metric | Full-review control | Scoped cold review | Exact warm replay |
| --- | ---: | ---: | ---: |
| Provider calls | 7 | 5 | 0 |
| Input tokens | 447,397 | 274,793 | 0 |
| Output tokens | 10,924 | 3,228 | 0 |
| Total reported tokens | 458,321 | 278,021 | 0 |
| Elapsed review time | 97.04 s | 66.59 s | 0.03 s |

The paired cold reviews used **39.3% fewer total tokens** and took **31.4% less time**. Exact warm replay revalidated the stored assessments against current source and citations without a model call. Changes to application source, governing evidence, or visual captures force a full review. Separate regressions verified that changed source, a newly reported blocker, incomplete outcome citations, and changed diagnostics still require fresh work. The latest focused suite completed 135 tests with 2 skipped.

In a broader exploratory replay of all five gates, the control cleared five, the optimized cold run cleared three, and the warm run cleared four. The different verdicts prevent a like-for-like cost-per-accepted-Build comparison. One scoped review surfaced missing creation audit events in Task 2 and kept that gate open. The 25% end-to-end cost target remains unverified. These measurements support the review optimization and do not quantify a full Build run or a billing reduction.

## AIAE-style implementation and same-requirement QA

The generated React root went from 526 to 31 lines. Sign-in, appointment capture, the register, and supervisor decisions each own their state in feature modules. The shell, labelled fields, and error feedback serve multiple screens. Requests and response handling use one typed client. This follows the division AIAE uses between its root, feature APIs and shared controls. [Thinking in React](https://react.dev/learn/thinking-in-react)

The FastAPI candidate now has central router composition, injected sessions and role guards, and a shared HTTP error adapter. Services own validation and transactions. The app lifecycle owns startup, isolated fixture setup, and database connection cleanup. The decision write checks that the record is still submitted when updating it. AIAE's generation and review prompts now direct new projects toward these boundaries while preserving the approved contracts and existing repository conventions. [FastAPI application structure](https://fastapi.tiangolo.com/tutorial/bigger-applications/)

The creation audit gap is closed. The application records submitted and rejected creation outcomes with an Asia/Kolkata timestamp and the generated request ID when available. The regression test exercises both outcomes and confirms that the audit messages omit customer alias and purpose.

The approved input and frozen verification hashes matched the prior baseline. AIAE ran its pinned lint, type checks, frontend build, six backend developer tests, two frontend developer tests and 18 independent acceptance cases. All **26 tests passed**. The earlier figure of 25 was a total including acceptance. The new audit regression accounts for the additional test. The local PostgreSQL smoke also passed migration, replay, readiness, authenticated appointment creation and retrieval, and preservation of existing data. This was local verification. An Azure staging smoke test still requires a live AKS target.

This QA rerun used **zero provider calls and zero model tokens**. Based on the live benchmark above, token efficiency is rated **8/10 for the overall workflow** and **9/10 for the review path**. The observed **39.3% reduction** applies to the matched review gates. The 25% savings target for a full accepted Build remains unverified.

[Refactored Appointment Register candidate](AIAE-appointment-standard-candidate.zip)

## Fresh project regression

[QA Appointment Register Standards Validation](http://localhost:5186/systems/6828a2cf-b7c0-4f36-97e4-5eedfe81eef6) uses a new local database and the same synthetic Appointment Register scope. The BRD carries forward the approved 45-day window, privacy-safe creation logs, and AKS deployment preferences so the new project can evaluate them from intake. GitHub delivery is disabled for this local QA run.

- A repeat Build check of the frozen candidate passed all 26 tests, including all 18 independent acceptance cases. The PostgreSQL smoke test passed. The repeat check made zero model calls.
- The live Context Package reached approval without reopening the recorded 45-day decision. The admission API reused identical submissions and rejected changed content under the same idempotency key with HTTP 409.
- The live Requirements stage recovered automatically and saved the baseline. Its reviewer returned correct quotes with JSON Pointer fragment paths. The validator rejected the paths because of their `#` prefixes. Two formatting retries consumed 32,089 reported tokens and 119.3 seconds of model-request time. The subsequent recovery review consumed 14,239 tokens.
- AIAE now normalizes these fragment paths before checking the exact citation. A regression verifies that text from a different field is still rejected. All 84 focused review, Requirements, and data-design tests passed, including PostgreSQL integration tests.
- Field Mapping rejected the first candidate during feasibility validation. The source catalog classified the app’s operator-provisioned local accounts as existing. The generator guidance now distinguishes the ownership of the account store from how operators provision it, and allows other approved evidence to supply field details. Field Mapping passed on regeneration. The catalog still classified the accounts as existing, so this run does not establish that the source classification itself has been corrected.
- Data Flow and the ER model passed. The first architecture map omitted the VNet as a visible component. A revision added the VNet and private database path, with AKS, ingress, Key Vault workload identity and Azure Monitor connected in the map.
- Test Cases returned the wrong requirement group during scoped repair. That caused the baseline to regenerate and brought back the same finding about testing ID uniqueness independently from ID formatting. The repair now validates ownership within the original scoped retry and gives the model the exact requirement ID. The regression confirmed that cases outside the repaired group remain unchanged.
- The Test Cases retry reached approval. Its ID-uniqueness case now creates two valid records and checks that their IDs differ, independent of the formatting decision. The focused backend suite ran 140 tests with two skipped.
- The generated baseline had three live Azure checks and three app-log checks tied to Azure. Scoped edits preserved all six case IDs, marked the real Azure checks post-deployment, and kept application log emission and redaction testable locally. The next Prototype uses the corrected baseline. Future test generation now identifies staging-only infrastructure and telemetry checks explicitly.
- The first Build admission stopped in preflight because the deployment task lost its ownership links when Planning deferred its staging checks. The prerequisite guidance now keeps those links while Build defers execution. Plan revision 3 passed all nine approved input checksum checks, covered all seven requirements, and had five tasks with no dependency cycle or blocked task. The replacement Build run is `8494c58c-e720-40a9-bb65-c872da655165`.
- During the replacement Build, the coding agent alternated source reads and static-check batches on unchanged source. The emitted mypy failures stayed the same. The worker now transfers repeated lint or type-check failures to the saved-source repair path earlier. The focused coding and Build-efficiency suites passed all 70 tests. The already-running worker reached recovery through its existing stall handling.
- The replacement Build was cancelled before a candidate passed review. It recorded 184 model requests, 6,402,014 input tokens and 410,833 output tokens across the workflow, including 2,251,969 reported cached input tokens. Build alone recorded 93 calls. The frozen fixture attempted source-tree inspection inside the isolated verifier, then tried to delegate to a developer test containing only `assert True`. Those defects made this run unsuitable for an accepted-Build efficiency comparison.
- The verified fixes reject isolated fixtures that access `AIAE_PROJECT_DIR` and reject unconditional passes in delegated developer tests. Staging-only tasks retain the cumulative local acceptance suite, and Build uses the fixed runtime already approved in Architecture without another model call. The latest focused suite ran 170 tests with two skipped.

## Clean regression after the Build fixes

[QA Appointment Register Clean Regression](http://localhost:5187/systems/926d32ba-2361-4538-b468-db43558fa0ba) started in a new local database with the same synthetic business scope and the decisions already recorded for date, account provisioning, sessions, request IDs, and staging ownership. It uses a new Build workspace. The prior run, its artifacts, and its token measurements remain available.

The fresh admission returned HTTP 202. An identical submission returned the same run ID, and a changed submission under the same key returned HTTP 409. Context run `965677a7-74e0-4094-8f69-0dd94a070720` reached approval on its first attempt without reopening the recorded decisions. Local Build run `7a6b3b7a-2fa2-4945-94e2-5ca784bce6d3` started from the approved plan. GitHub delivery is disabled.

- Requirements, Field Mapping, Data Flow, and ER all reached approval. The source catalog correctly identifies the local account store, appointment store, and log stream as application-created. Field Mapping found all seven requirements feasible with no open questions.
- Architecture revision 2 adds the VNet as a visible map component. Test Cases passed without a manual edit. The baseline has 26 cases, with 24 mandatory for local Build and TC-024 held for real Azure staging. Application logging, local operation without Azure credentials, and code structure remain in scope for local QA.
- Prototype initially failed after 23 recorded model calls. A further retry used five calls and failed. An offline replay located a missing JavaScript statement separator at the exact script line and column. The next retry preserved the saved draft and used a syntax-only request with the HTML and parser diagnostic. That call used 11,781 input and 136 output tokens. Other corrections and independent review remained in scope. The seven-call retry reached approval and saved Prototype revision 1.
- Story planning also spent one review retry on requirement-ID JSONPath selectors whose quotes were present. AIAE now resolves the supported selector to exactly one story or requirement before verifying the quote at the cited field. The regression keeps cross-story quotes invalid. This change was verified locally after the clean run's Requirements step.
- Synthetic Data and Planning passed. The plan assigns all 26 cases to six tasks, covers all seven requirements, and verified the checksums for all nine approved inputs. Build reused the approved React and FastAPI runtime profile and started without reopening recorded decisions.
- The first Build stopped before saving a task artifact. The assembled suite reviewer incorrectly claimed Playwright was unavailable and asked the generator to replace browser steps with HTTP. The resulting change conflicted with TC-016's approved browser-reload step. The code check rejected that change, and automatic retries repeated the conflict. The pinned React and FastAPI image passed an offline Playwright import, Chromium launch and page reload. The shared generation and review instructions now state the provisioned browser capability. All 47 focused tests passed. Build resumed through the normal retry action on the same project as run `6fd75f47-73f3-41f4-bf3f-2f3e4b5a3ff9`.

### Mid-run token comparison

| QA run | Model calls | Input tokens | Output tokens | Total reported tokens | Outcome at measurement |
| --- | ---: | ---: | ---: | ---: | --- |
| Earlier completed QA | 201 | 6,852,675 | 379,869 | 7,232,544 | Reached Build review |
| Previous cancelled QA | 184 | 6,402,014 | 410,833 | 6,812,847 | Cancelled during Build |
| Clean regression through Planning | 86 | 2,795,676 | 241,982 | 3,037,658 | Plan approved and Build started |
| Clean regression through first Build attempt | 140 | 4,820,676 | 343,974 | 5,164,650 | Build stopped during verification |
| Clean regression through cancellation | 201 | 6,927,651 | 467,202 | 7,394,853 | Cancellation during code repair |

Prototype accounts for 1,810,925 reported tokens. The provisional workflow rating is 6/10 based on measured pre-Build use and the recorded recovery calls. Adding the earlier Build's measured spend of 4,931,952 tokens puts the benchmark near 8 million total tokens. The current Build's scope and generated tests differ from the earlier baseline. Reported usage includes cached input and cannot establish a billing reduction.

### Why the workflow cost rose

- Through Planning, reported usage rose from 2,300,592 to 3,037,658 tokens. Prototype alone rose from 875,768 to 1,810,925 tokens. The revision count rose from 8 to 24, and median revision input rose from 36,713 to 50,876 tokens. Savings in other early stages partially offset this. The precise syntax repair reduced one request to 11,917 tokens. Later behavioral corrections still used broader evidence.
- At the 7,248,568-token snapshot, Build had used 4,210,910 tokens across its two runs. Suite generation, independent artifact review and shared contract generation accounted for 2,832,434 tokens across 79 calls. The initial run's false dependency finding caused generation to alternate between browser coverage and HTTP-only coverage. The resumed run cleared the suite review after the browser contract fix and reached application checks.
- The resumed code candidate's first check failed before acceptance execution. ESLint and TypeScript rejected unsafe input handling and event wiring, and mypy found conflicting Python module paths. These are candidate source defects. Repair and real rechecks are required before those checks can pass.
- The 39.3% reduction and zero-call replay came from matched code-review measurements earlier in this report. The clean run exercised the other workflow stages and includes failed drafts, broader reviews and both Build attempts.

The cancellation left the resumed Build without a candidate at approval. The run took 64 minutes 43 seconds from intake through cancellation, with 25 minutes 34 seconds from the first Build admission. Build accounted for 4,357,195 reported tokens across both attempts. The 7,394,853 workflow total is 2.2% above the earlier run that reached approval. The cancelled run cannot establish savings for a completed Build. The project was deleted through the application at 19:09 IST and its evidence snapshots were retained. The QA worker had no queued or running project work at the final check.

### Corrections verified after cancellation

- A browser-journey repair now receives the reviewed screen plan and saved HTML. Full evidence still governs independent review. For the saved Appointment Register inputs, this removes 123,770 bytes of approved artifacts from each qualifying repair request. The shared verification contract now appears once in each partition review. The redundant copy for this run was 6,345 bytes per review. These are input-size measurements from saved artifacts. Actual provider-token savings require a live comparison.
- The Build worker now uses the saved draft and exact validation finding to identify repeat failures. A changed candidate still receives another automatic repair opportunity. Repeated provider format guidance is sent once per distinct message.
- Verification guidance now requires exact disposable account setup and named developer assertions before partitioning. The shared contract tells every partition how to use the same fixture without guessing. The generated-code standards address the package layout and strict React and TypeScript findings from the saved candidate.
- The backend lint sweep found a missing import in the staging-only Build task path. That path can now parse the original task assignment and retain the cumulative local suite while deferring staging evidence. The remaining Ruff findings were corrected without suppressions.
- The focused suites passed, including 31 PostgreSQL-backed worker and failure tests. The 49 repair and verification tests also passed in 20 randomized orders. The offline Chromium smoke test verified import, launch and reload in the pinned Build image.
- The first full backend regression found five failures. The fixed-runtime test still expected an unnecessary provider call. The pending-Prototype test accessed an expired ORM object after a rejected request rolled back its savepoint. The remaining failures were prompt and code-documentation consistency checks. The full rerun passed **1,476 tests**, with **51 skipped**. Ruff and the Git diff check passed.

### Follow-up audit

The saved-draft repeat guard originally covered structural validation failures. An identical quality-review rejection could still reach the generic Build retry path without a stable fingerprint. The follow-up fix retains the original review findings and attaches the same candidate and rejection fingerprints after a restart. The mocked replay, 89 focused tests, two PostgreSQL worker tests and 13 offline Chromium and native quality-gate tests passed. The remaining release evidence is a completed, same-scope live Build with measured provider usage. Azure staging and repository delivery are separate checks and were outside the cancelled run.

### Backend and frontend debt audit

- Shared verification contracts and small acceptance suites now resume from saved candidates and findings. A cached contract still has to satisfy the original case ownership, timing and runtime requirements. An unreadable or invalid snapshot is regenerated.
- The assembled-suite review stops repairing the exact same candidate for the exact same finding. In the three-case fixture, two affected partitions receive one repair before the unchanged rejection is recognized. The regression verifies that a changed suite or new scoped finding can still proceed.
- Removed the unused Plan API scaffold, unused UI exports and four frontend source lint suppressions. Clarification refresh reads current state at project entry. The retained Plan simulation computes its fixed case steps once. Protected dashboard routes load on demand. The compressed entry JavaScript chunk fell from 217.53 KB to 122.04 KB. The editor and project layout still contain larger on-demand chunks.
- Full backend regression passed 1,478 tests with 51 skipped. All 36 targeted tests passed in each of 20 shuffled runs. Frontend lint, production compilation, 76 unit tests and 12 mocked browser tests passed. Two browser timeouts during an overlapping backend run passed in isolation and in the complete browser suite after the backend run finished.
- Local checks used mocked model responses. The latest measured end-to-end workflow remains 7,394,853 reported tokens, with a provisional efficiency rating of 6/10. A fresh live run must reach Build review before the new optimizations can be rated end to end.

### Automatic recovery after a repeated failure

- When an eligible verification or source draft repeats the same rejection, AIAE can regenerate within its existing attempt allowance. The new request retains the original approved inputs, output schema and validation findings and omits the rejected response. The chosen recovery mode is saved with the checkpoint. The assembled-suite path applies this alternative only to partitions identified by the review.
- A repeated or truncated source patch can give way to focused edits on files cited in the diagnosis or the current code review. The saved check must match the current source. The edit remains subject to task ownership, protected paths, the frozen tests and independent review.
- The focused regression replayed a rejected verification contract across worker attempts, regenerated affected acceptance partitions and recovered repeated source patches after both failed native checks and adverse code review. No live model or deployment action was used. Project approval rules continue to govern the passing candidate.
- The full backend suite passed 1,480 tests with 51 skipped. A separate offline Docker test repaired a failing candidate and passed the frozen acceptance tests with the same runtime and test hashes.

## Live automatic recovery QA

[QA Appointment Register Recovery](http://localhost:5188/systems/9805818f-264d-49ba-8b6c-c46cdc48a277) uses a fresh database, workspace and candidate source. The same synthetic business requirements and recorded decisions serve as the QA baseline. The run uses the normal application gates through Build review. GitHub delivery is disabled.

| Check | Expected result | Observed result | Status |
| --- | --- | --- | --- |
| Intake and source upload | Create the QA project and attach its BRD | HTTP 201 for both operations | Pass |
| Duplicate project key | Reject an existing active key | HTTP 409 | Pass |
| Worker admission | Start Context and reuse an identical submission | HTTP 202 and the same run ID on replay | Pass |
| Changed submission with the same key | Reject changed command contents | HTTP 409 | Pass |
| Context through Build review | Preserve scope and pass all mandatory native cases | Context generation started | In progress |

Context run `66ee4b84-b580-41a9-b19d-12ec3a277203`. Evidence includes stage events, artifact IDs and checksums, retry classifications, Build check receipts and reported provider usage. Approvals in this exercise are performed as the synthetic QA reviewer. A technical recovery requiring a manual retry will be recorded separately from those approvals.
