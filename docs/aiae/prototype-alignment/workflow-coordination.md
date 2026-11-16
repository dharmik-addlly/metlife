# Prototype alignment - parallel coordination

## User authorization - 16 November 2026

The user asked to deploy simultaneous agents on pages to reduce time, **only if quality is not compromised**. This supersedes the earlier one-page-at-a-time analysis restriction for bounded parallel work. It does not approve implementation of a pending page plan.

GPT-6 Astra owns authoritative plans, coordination and independent final verification. GPT-6 Sol performs delegated evidence audits and approved implementation. Worker evidence is input to Astra's review, not delegated signoff.

## Current queue - developer handover, 16 November 2026

| Screen / work | Status | Ownership and dependency |
|---|---|---|
| Pages 01-10 | Complete within their approved scopes | Audits and independent evidence retained; later Master changes need final reconciliation. |
| Pages 11-12 Cases and Data Sources | Complete and integrated | 19 functional groups, clean runtime/network, focused Context3/3, syntax/static/diff passes. |
| Page13 Field mapping | Reviewed; plan pending approval; no implementation | Confirmed source/approval defects documented in page-13-field-mapping-review.md. |
| Later pages and full delivery | Pending audit/implementation/acceptance | See MASTER_SIGN_OFF_CHECKLIST.md; route existence is not completion. |
| Developer handover | Current user priority | No further prototype changes; root owns file summary, Astra owns Master checklist and independent accuracy review. |

The current user request prioritizes handover documents. Earlier scheduling sections below are retained as chronological history, not active instructions. The prototype target remains metlife-lead-nurture-aiae; no React-tree work was authorized.

## Working rules

- Every page still requires explicit approval of its concrete plan before implementation. Read-only audits and isolated evidence artifacts may proceed in parallel.
- One implementation owner per shared source file. Cases and Requirements cannot be edited concurrently in `pages/requirements.js`, `data/requirements.js` or shared model/helpers. Astra schedules their shared changes serially after approval.
- A separate page may be implemented concurrently only after approval and only when its write set and dependencies are established. Shared helper changes belong to one owner; other workers consume a stable interface.
- Workers write separate audit/evidence directories and use isolated browser profiles/storage. Reuse recorded valid fixtures and existing Edge/CDP helpers; do not repeat full setup or passing suites unnecessarily.
- Integrate changes serially. Astra independently inspects source and rendered behavior for each approved page, resolves corrections, and checks affected cross-page paths before marking completion.
- After shared dependencies change, rerun only affected provisional evidence and acceptance checks. Preserve prior passing evidence when its source and behavior are unchanged.
- Final whole-app verification remains required after all pages complete. Parallel drafting does not replace per-page or combined verification.
- Each completion handoff includes a concrete tested route/click path and distinguishes editable saved projects from read-only previews.

## Initial assignments

- `/root/astra_coordinator/page01_implementation`: Page11 Test cases evidence only; artifacts under `evidence/page-11-cases-parallel/`.
- `/root/astra_coordinator/data_sources_audit`: Page12 Data sources evidence only; artifacts under `evidence/page-12-data-sources-parallel/`.

Maximum active tree: root communicator + Astra coordinator/verifier + two Sol workers. The initial parallel-audit assignment itself authorized no prototype writes. Page10 was subsequently approved as recorded below; Page11 and Page12 remain read-only.

## Scheduling update - Page10 approval

The user approved Page10 after parallel audits began. The existing Sol worker switches from the bounded Cases audit to Page10 implementation. Data-sources evidence continues read-only in parallel. Cases implementation is still unapproved; Astra will reconcile its provisional findings with completed Page10 changes before presenting its final plan.

## Approved Page10 parallel implementation ownership

The small existing requirements-model helper contract permits two disjoint implementation tasks without a new framework:

| Worker | Exclusive source ownership |
|---|---|
| Existing Sol implementation worker | `assets/js/data/requirements.js`, `assets/js/model.js`, `dev/check.js` |
| Second Sol worker (after persisting Data Sources audit) | Review-only portions of `assets/js/pages/requirements.js`, `assets/css/pages/requirements.css`, T28-T30 in `assets/js/data/tour-steps.js`, review-only metadata in `core.js`/`shell.js` if needed |

The contract uses project-local requirements versions/input snapshots, actual owner/source references, actor-bound reviews and existing model approval helpers. Writers coordinate exact data shapes directly; no source file has two writers. The Cases renderer, Data Sources bodies and general drawer remain protected. Astra verifies the integrated behavior independently and reconciles provisional future-page findings only after the final Page10 baseline is stable.


## Page10 integration complete - 16 November 2026

Both disjoint Sol writers finished; Astra independently verified 15 functional browser groups, current/historical summaries and desktop/mobile screenshots. Three focused Context regressions and syntax/static/diff checks passed. Page10 is complete; its audit includes the tested browser route.

Cases and Data Sources evidence were collected concurrently, then Astra inspected their current source and reconciled the unchanged bodies with Page10's completed version/approval contract. Separate authoritative plans are saved in `page-11-test-cases-review.md` and `page-12-data-sources-review.md`; **both await explicit approval**. No source code for these unapproved pages was changed. If both are approved, disjoint Cases/Data work can proceed concurrently, with one writer for shared files, an agreed case-readiness predicate, serial integration and Astra's independent per-page plus combined verification.


## Pages11 and12 approved parallel implementation - 16 November 2026

The user approved both current page plans with "approved". Both implementation tasks started concurrently; no further approval is needed inside their stated scope.

| Owner | Exclusive write set |
|---|---|
| Sol `/root/astra_coordinator/page01_implementation` | Cases portions of `pages/requirements.js`, `data/requirements.js`, Requirements CSS; sole shared writer for `model.js`, `core.js`, `shell.js`, `data/tour-steps.js`, `dev/check.js` when required |
| Sol `/root/astra_coordinator/data_sources_audit` | Sources portions of `pages/data.js`, `data/data-design.js`, Data CSS; shared edits requested through the first owner |
| Astra | Approval audits, source snapshots, independent browser/source verification and integration decisions |

The minimal shared contract is `requirementsModel.currentRequirementsApproval(sys)` and `currentCasesApproval(sys)`: exact current approved output/basis and safe current inputs. Data UI/intake proceeds independently; guarded Data continuation consumes the stable Cases predicate. This is an existing-model extension, not a generic framework. Source snapshots before both implementations are in `evidence/pages-11-12/source-before`.

Mapping/flow/ER, Design and other future page bodies remain outside approval. Passing checks are retained; only affected corrections are rerun. Astra alone signs off per-page completion and the Cases-to-Sources integration.


## Pages 11-12 completion and handover priority

Both approved pages passed independent Astra source/render verification on 16 November. Explicit browser routes and local-only limitations are recorded in their audits. No Field mapping implementation occurred; its plan is pending approval. The user then requested a file-by-file developer handover and a ticked Master coverage Markdown. Work shifted to documentation, with read-only worker inventories supporting Astra/root review. The current Master revision must be reconciled against earlier completed page scopes before claiming whole-document compliance.
