# AIAE model requests and evidence · engineering trial

30 December 2026 · [Proposal](planning/request-efficiency-plan.md) · [Paired checks](request-trial-checks.json)

## Decision

**Keep the new request and indexing pilots opt-in.** The focused coding request needed fewer reads and tokens in all three live pairs. Local time through native verification was slightly higher even after a repeat without the other benchmarks. Warm section retrieval was much faster. Several cold workloads and the live conflict comparison regressed. Keep the existing production sizes and independent reviews.

The trial left live approvals, signed inputs, project stages and deployments unchanged. It does not establish either project-wide target of 117 minutes or 31.3 million tokens. Three pairs show the direction and spread on these fixtures. They cannot establish population p95, accuracy, or rare failure rates. The nearest-rank p95 below is the slowest run in each three-run arm.

## Scope and release decision

The [lifecycle implementation map](lifecycle-specification-implementation.md) covers all 15 stages. The shared request policy observes the full assembled request. Individual stages still select their evidence. The measurements below separate work that can be verified locally from behavior that needs a larger deployment trial.

| Area | Decision | Reason |
|---|---|---|
| Request accounting and safe recovery | Ready for local use | Recorded token columns reconcile with the historical sample. New traces separate attempts, physical sends, unknown usage and discarded work. |
| Focused coding requests | Pilot only | The first correct edit was faster. The whole interrupted build through final QA took longer on both local comparisons. |
| Narrow questions | Pilot only | The denial and conflict outcomes were correct. Median time for conflicting evidence increased by 862 ms. |
| Dependency-based reuse | Pilot only | Exact matches remain the default. A selected batch must bind to its approved parent, exact visible bytes, setup dependencies and governing contract. Ambiguous references retain the whole baseline as a dependency. |
| Section index and local OCR | Pilot only | Verified warm loads improved. Cold indexing regressed on several inputs. The large scan fixture used an oracle, so it cannot establish OCR accuracy. |
| Wider deployment | Hold | Repeat on independent projects with known obligations and independently labeled outcomes. Compare full processing time, p95, missed critical rules, incorrect approvals and complete token usage under the same capacity. |

## Historical accounting

[Read-only reconciliation](request-baseline-reconciliation.json) used the 30 days ending 30 December 2026 at 14:00 UTC. It selected 19 versions with all 14 successful root stages through the first final regression. The union of root intervals includes failed attempts and counts overlapping work once. Human approval waits, ordinary chat and later ZIP assembly are excluded. The median active duration was 8,848.60 seconds (2h 27m 29s). Median reported input plus output was 35,857,427 tokens.

* All 8,737 stored model observations had distinct identities and matched their execution token columns. Of these, 339 indicated recovery and 75 lacked complete usage. There were 181 failed root executions across the cohort.
* Of 769,956,581 reported input tokens, 227,565,837 were confirmed cached and 99,803,765 confirmed uncached. The remaining 442,586,979 have an unknown split. Output was 16,370,070. The cache component is already included in input.
* Only 1,505 historical attempts supplied send counts, totaling 1,506 generation sends. The other 7,232 are unknown. No historical background flag was available. These records cannot reconstruct historical speculation cost.

## Live paired measurements

These are controlled synthetic tasks on the configured Gemini route (`gemini-4-hydrogen`, low effort). Each comparison alternated control and pilot order, used one client per batch, sequential requests and fresh journals. The policy pairs rebuilt both indexes and only the pilot retrieved a subset. Provider-managed cache state was uncontrolled. Host assertions compared the decision, permitted effect and exact decisive quote, whole scan transcription, or exact expected Python syntax tree. Generated code was never executed.

| Workload | Median ms, control → pilot | p95 ms | Physical sends | Total reported tokens | Verified |
|---|---:|---:|---:|---:|---:|
| Short brief | 2,905 → 2,434 | 3,713 → 3,483 | 3 → 3 | 1,835 → 1,764 | 6/6 |
| Hidden leave exception | 2,730 → 2,669 | 9,230 → 3,060 | 3 → 3 | 2,542 → 1,806 | 6/6 |
| Conflicting policies | 3,004 → 3,866 | 3,378 → 4,291 | 3 → 3 | 3,081 → 2,216 | 6/6 |
| One clean scanned sentence | 2,545 → 514 | 2,860 → 713 | 3 → 0 | 3,298 → 0 | 6/6 |
| First correct proposed edit | 6,960 → 5,104 | 8,814 → 6,535 | 6 → 3 | 80,765 → 33,139 | 6/6 |

Totals include provider-reported reasoning where available. In the coding sample, input fell from 78,969 to 31,458 and output from 923 to 533. Confirmed cached input was 32,599 → 16,858, confirmed uncached was 6,155 → 4,114 and unclassified input was 40,215 → 10,486. Three of six control calls and one of three pilot calls lacked cache counts. All policy and remote scan calls lacked cache counts. The short brief kept the same 1,248 input tokens per arm.

The [original batch](request-live-pairs.json) retains all attempts. Its coding harness stopped on a read-only journal update and its control queries computed an unused retrieval. Both arms of those workloads were excluded and replaced in full by the [corrected coding](request-coding-live-pairs.json) and [corrected query](request-query-live-pairs.json) batches. Only the original scan pairs were retained. Total experiment spend across the three batches was 54 generation sends and 215,540 reported tokens including 24 excluded sends. All included calls reported usage. No model repair or speculative work was needed in these small live tasks. An offline replay after the final retrieval changes reproduced the first request hash for both arms of all four coding and policy fixtures. The code check stopped at the proposed edit. The separate native trial below exercises the final regression.

The [earlier project-specific REQ-002 trial](req-002-coverage-trial.md) measured a different task with full independent review. It covered all ten assigned scenarios in both arms, used 22.6% less combined input and took 8.03 seconds longer. Its result is separate from this sample.

## Interrupted Build and exact final verification

[Concurrent host run](build-request-trial.json) · [Repeat after the other benchmarks](build-request-isolated.json)

A deterministic coding adapter began from the same two real assertion failures, read current source when necessary, encountered one injected interruption and resumed from its journal. Every run made one final native regression on the same pinned image, frozen suite and final source digest. Both mandatory cases passed, including denial. Zero accepted edits were regenerated. Initial shared failing preflight time is reported separately. These timings include native checks and exclude remote model delay.

| Three pairs per run | Serialised input, median bytes | Logical requests | Completed turns | Median elapsed ms | p95 ms | Median final QA ms |
|---|---:|---:|---:|---:|---:|---:|
| Concurrent host | 223,941 → 128,183 | 4 → 3 | 3 → 2 | 11,381 → 12,808 | 11,902 → 14,065 | 5,773 → 7,722 |
| Isolated repeat | 223,943 → 128,183 | 4 → 3 | 3 → 2 | 10,586 → 10,786 | 10,819 → 11,638 | 5,575 → 5,546 |

In the isolated repeat, total median time increased by 200 ms. Native checks still occupied roughly half the elapsed time. Investigate startup and developer-check overhead using an exact image and fixture identity. Keep the final independent regression.

## Source preparation

[Corpus results](corpus-request-trial.json) · [Workbook and mixed PDF](request-input-edges.json)

Each corpus had 100 generated PDFs with repeated background, a split rule, a table heading, a denial, a final exclusion and conflicting cross-document rules. The tests used the actual PDF reader and local deterministic extraction responses. For scanned documents, a lookup by exact raster bytes supplied page transcriptions. This tests splitting, routing, checkpointing and extraction integrity. It does not measure large-scale OCR accuracy, provider time or provider tokens.

Settings were 150,000 prepared bytes, 45,000 or 90,000 map bytes, 200 OCR pages per document and four active requests per project. Local extraction calls include map work. Scanned cold runs additionally made one local OCR callback per page. Warm runs made no extraction or OCR calls.

| Input | Strategy | Cold median / p95 s | Warm median / p95 s | Cold maps | Cold pages/s | Peak MiB |
|---|---|---:|---:|---:|---:|---:|
| 10k searchable | 45k | 26.624 / 36.537 | 24.467 / 26.548 | 500 | 376 | 138.62 |
| 10k searchable | 90k | 23.867 / 28.669 | 22.431 / 24.182 | 300 | 419 | 137.95 |
| 10k searchable | Sections | 25.255 / 25.860 | 0.653 / 0.692 | 500 | 396 | 138.39 |
| 20k searchable | 45k | 45.118 / 64.632 | 44.169 / 48.995 | 1,000 | 443 | 146.05 |
| 20k searchable | 90k | 46.002 / 49.545 | 44.174 / 45.553 | 500 | 435 | 140.75 |
| 20k searchable | Sections | 49.542 / 52.725 | 1.334 / 1.388 | 1,000 | 404 | 141.75 |
| 10k scanned | 45k | 16.711 / 18.785 | 2.801 / 3.478 | 500 | 598 | 150.97 |
| 10k scanned | Sections | 20.044 / 32.231 | 0.518 / 0.540 | 500 | 499 | 149.45 |
| 20k scanned | 45k | 33.886 / 36.456 | 5.574 / 6.021 | 1,000 | 590 | 151.11 |
| 20k scanned | Sections | 43.658 / 57.607 | 1.287 / 1.447 | 1,000 | 458 | 150.52 |

All completed matrix runs met 602/602 seeded assertions. All checked section positions matched original text. The timer includes material assertions, with fixture creation and independent reconstruction recorded separately. The high-water memory mark includes fixture creation. Repeated background shares PDF streams and several workloads shared one machine. Absolute timings will vary with source density.

* An interruption on map five preserved four verified groups. Restart completed 496 remaining groups, with zero repeated successful groups.
* A local edit remapped one group, reused 499/500 or 999/1,000, and changed one document binding. A shared permission edit remapped one group and changed all 100 dependent bindings. These measure evidence invalidation, not 100 downstream approvals.
* A conservative final safeguard retains untagged lines missed by extraction. Its additional 20k searchable replay took 55.579s cold, 1.265s warm, 1.757s for a local edit and 1.413s for a shared edit. For each, all 267,302 quote positions matched. The main table includes measurements collected before this safeguard.
* A 10,000-row workbook retained leading zeros, the rare duplicate and the blank. Median profile time fell from 770.63 to 403.53 ms. A four-page mixed PDF kept searchable pages and sent one of the two scanned pages to fallback after local Vision. The control oracle took 13.97 ms cold and local Vision plus fallback took 1,407.23 ms. Warm medians were 7.23 and 7.90 ms with no OCR calls. The live one-sentence timing above is the actual provider comparison.

## Release gates and operational controls

* **Evidence and revision safety.** The [stage checks and rename replay](lifecycle-context-verification.md) cover a REQ-002 display rename with zero new jobs or executions. Tests exercise shared permissions, changed mapping semantics, reused unaffected cases, foreign versions, missing approvals, changed locators, altered parents, candidate citations and an isolated repair among 53 verdicts. A saved review still passes through the review gate. Prior approvals remain tied to their original bytes.
* **Latency and tokens.** Hold wider deployment. A multi-project paired sample with complete review, cold and warm behavior, equivalent concurrency and measured manual error labels is still required. Historical totals alone are insufficient. The 90k setting halved map count on the 20k fixture and still took longer than 45k on the median cold run.
* **Capacity.** The measured local fixtures passed. Large live-model capacity remains unproven. When mandatory evidence still exceeds the configured budget, AIAE retains the index, blocks the affected review and reports the reason. A new authorized selection or adequate budget can resume it. Dense coupled evidence must never be silently clipped.
* **Handover.** [Separate local measurements](lifecycle-local-measurements.json) cover manifest and archive assembly. Across 20 component pairs, median manifest-first access was 16.615 ms, initial ZIP creation 43.33 ms and cached ZIP access 1.255 ms. Automated final regression and business UAT remain separate. No project acceptance was granted by this trial.

Observe calls in `GET /api/v1/systems/{system_id}/workflow-metrics` and measured usage in `GET /api/v1/systems/{system_id}/model-usage`. A logical request may have several attempts and HTTP sends. Preflight byte bands use three bytes per token as a heuristic, with a separate output allowance. Provider prompt bytes, HTTP body bytes and actual usage are separate measures. Unknown cache counts stay unknown. The schema result on a call does not imply semantic correctness or human approval.

Apply the same configuration to the API and workers. No deployment configuration was edited. Roll back one pilot by removing its opt-in entry or restoring its documented default, then reload the API and workers. Keep verified source receipts and historical decisions. An incompatible receipt requires fresh validation.

The dependency pilot accepts a version UUID and a set of prompt family names. For example, enabling `data-model` matches `data-model-v23` without enabling `data-mapping-v23`. The exact-only override wins for the same version. The narrow chat pilot uses the user-visible version number instead.

| Control | Pilot or recovery action |
|---|---|
| `AIAE_BUILD_TARGETED_REQUEST_SYSTEM_IDS` | Opt individual system UUIDs into focused turns. Empty keeps observation mode. The working target stays at 32,000 tokens. |
| `GEMINI_SCOPED_RETRIEVAL` | Allow listed `system-uuid:version-number:context_chat` entries. Empty restores the standard chat path. |
| `GEMINI_DEPENDENCY_REUSE` | Default empty. Opt in each version UUID with an array of prompt families after revision checks. Other versions and families only use exact checkpoints. |
| `GEMINI_EXACT_REUSE_ONLY` | Takes precedence over the opt-in list. Set a version UUID to an array of prompt families or `["*"]` to disable portable equivalence there. Exact reads still check current evidence. |
| `GEMINI_SECTION_CORPUS_INDEX`, `GEMINI_EVIDENCE_CHUNK_BYTES` | Default off and 45,000. Revert independently. Keep original receipts for compatible restores. |
| `GEMINI_LOCAL_OCR`, `GEMINI_LOCAL_OCR_HELPER` | Default off. Optional macOS helper reads one PDF page from stdin. Missing, uncertain, sensitive or complex pages fall back to the configured route. |
| `GEMINI_CONSOLIDATE_PROVEN_REVIEWS` | Leave off. Keep the independent review where the evidence has gaps. |

## Regression verification

The initial trial passed all 3,748 distinct backend tests across the runs. Four discovery groups covered 3,738 tests. The 3,642 default checks passed and all 96 opt-in checks passed in dedicated Docker, Chromium, web runtime and disposable PostgreSQL runs. Ten tests added after discovery passed in the focused runs. The additional 1,266-check acceptance run overlapped discovery and is excluded from the distinct total.

The initial trial passed 146 frontend unit tests, 38 browser tests, backend Ruff, frontend ESLint, the production build and `git diff --check`. The initial build warned about large editor chunks.

The [batch tests](../../aiae_development/backend/tests/test_build_verification_batches.py) reproduced unnecessary regeneration of TC-001 after a TC-002 edit. The corrected replay generated TC-001 once, TC-002 twice, and independently checked the combined suite on both revisions. Transitive setup changes invalidate the affected batch. Unknown references, shared preconditions, implicit predecessors and edited projections retain the full parent dependency.

The [retrieval tests](../../aiae_development/backend/tests/test_project_evidence_selection.py) cover multiple requested IDs, negative outcomes, setup dependencies and nested records. The [offline trial checks](../../aiae_development/backend/tests/test_request_trials.py) reject incomplete comparisons. The [capacity checks](../../aiae_development/backend/tests/test_corpus_capacity_matrix.py) require the complete trial matrix, interruption recovery, both edit sizes and the four final safeguard runs. All 66 matrix records and four additional runs passed these checks.

## Follow-up checks after cleanup

The final focused run passed 98 backend tests covering upload recovery, saved build snapshots, source indexing and benchmark validation. All 149 frontend unit tests and 40 browser tests passed. The local production build matched the browser-tested files byte for byte.

The [capacity runner](../../aiae_development/backend/scripts/run_corpus_capacity_matrix.py) now isolates each run and checks the expected workload and repetition counts. A new local replay used 100 searchable PDFs of eight pages each. All six passes verified 602 assertions and 602 quote positions each, with zero mismatches. The cold pass took 2.339 s for 100 section extractions. The local edit and shared edit took 0.224 s and 0.222 s, each extracting one section. One dependency changed for the local edit and 100 changed for the shared edit. Warm passes after initial indexing and both edits took 0.229 s, 0.212 s and 0.212 s, with zero extractions. These are single-run measurements with a local oracle. No Gemini requests were sent.

The [Build browser regression](../../aiae_development/frontend/tests/buildDecisions.browser.mjs) exercises two snapshots with matching paths and different contents, an unmapped task and a revision to an earlier task. A local Chromium comparison recorded the distinct JavaScript assets requested at each step. Sizes below sum the minified files on disk before compression. The TypeScript step follows the Python step with the viewer already open.

| Step | Earlier requests | Updated requests | Earlier bytes | Updated bytes |
|---|---:|---:|---:|---:|
| Open the task list | 37 | 36 | 995,946 | 994,378 |
| Open Python review | 5 | 12 | 3,978,298 | 2,912,568 |
| Switch to TypeScript | 3 | 1 | 5,974,435 | 5,071 |

Read-only review loads Monaco and the chosen syntax grammar on demand. Opening the editor now requests more, smaller files. The largest JavaScript chunk was 452.19 kB with the default warning threshold. TypeScript review uses syntax highlighting without loading the compiler worker. The production build completed without a size warning.

## Reproduce

From `aiae_development/backend` use the configured virtual environment. The offline trial checker only reads recorded results. The corpus and input benchmarks are local. The Build benchmark uses the installed Docker image. The live script requires explicit `--live` and sends synthetic inputs through the configured provider. Keep new observations separate from the published samples.

```bash
P=.venv/bin/python
D=../../docs/aiae
"$P" -m unittest tests.test_request_policy tests.test_request_trials tests.test_corpus_capacity_matrix tests.test_project_evidence_selection tests.test_lifecycle_rule_change tests.test_build_verification_batches
"$P" -m scripts.check_request_trials --live-results "$D"/request-live-pairs.json "$D"/request-coding-live-pairs.json "$D"/request-query-live-pairs.json --native-results "$D"/build-request-trial.json "$D"/build-request-isolated.json
"$P" -m scripts.reconcile_request_baseline --asof 2026-12-30T14:00:00+00:00 --output /tmp/aiae-history.json
"$P" -m scripts.benchmark_corpus_requests --pages 8 --format searchable --variant section --runs cold warm local warm shared warm --output /tmp/aiae-corpus-smoke.json
"$P" -m scripts.run_corpus_capacity_matrix --results "$(mktemp -d)" --repeats 3 --output /tmp/aiae-capacity.json
"$P" -m scripts.benchmark_build_requests --output /tmp/aiae-native.json
swiftc -O scripts/vision_ocr.swift -o /tmp/aiae-vision-ocr
"$P" -m scripts.benchmark_request_edges --helper /tmp/aiae-vision-ocr --output /tmp/aiae-edges.json
"$P" -m scripts.trial_request_efficiency --live --helper /tmp/aiae-vision-ocr --output /tmp/aiae-live.json
```
