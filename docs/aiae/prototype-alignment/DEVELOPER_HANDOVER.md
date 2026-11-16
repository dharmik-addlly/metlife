# AIAE prototype alignment — developer handover

Prepared: **16 November 2026**. Target: **`metlife-lead-nurture-aiae/`**, the existing static prototype.

**Twelve review units are implemented and independently verified within their approved scopes. Field mapping is reviewed but not approved or implemented. The whole prototype is not yet aligned with the entire Master Sign-Off.** A review unit can be a view or side sheet rather than a separate HTML file.

Use this document for the implemented change summary, [MASTER_SIGN_OFF_CHECKLIST.md](MASTER_SIGN_OFF_CHECKLIST.md) for completed/pending Master coverage, and [CHANGED_FILES_INVENTORY.md](CHANGED_FILES_INVENTORY.md) for the exhaustive scoped file inventory. Individual `page-*.md` audits remain the detailed approval and verification records.

## 1. Authority, scope and repository state

| Item | Handover state |
|---|---|
| Authoritative document | [AIAE_Master_Sign_Off.html](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html) |
| Current Master commit | `a68c8f2` — 16 November 2026 |
| Current Master SHA-256 | `4C1DB1CAC627B674A54292AA90051B24A0264C321FE68B31EC665FEC28E28AD7` |
| Initial alignment baseline | `575b35e0bd75159568935abf373c2a1dc54d122a` |
| Repository HEAD / branch at handover | `a68c8f2` / `master` |
| Change comparison | Initial baseline **to the current working tree**, not just `git diff HEAD` |
| Prototype diff in that range | 30 modified files: **29 attributable alignment files**, plus one separately identified merged test-file change |
| Pending source changes at handover | 16 prototype files are modified relative to HEAD; later audits, runners and evidence also include untracked files |
| Separate application | `aiae_development/frontend/` and its React components were **not** updated by this task |

Earlier page changes were committed during the conversation, including `0d03520`; later changes remain in the working tree. A fresh clone of HEAD alone does **not** contain this entire handover. Transfer/review the current source and the audit/evidence files together. No commit, push or deployment was performed as part of creating this handover.

The Master changed during the engagement (`575b35e`, `9b71190`, then `a68c8f2`; net +986/-111 lines since the initial baseline). Historical audits retain the page numbers used when reviewed. Prefer their section IDs and the current checklist's references. The completion ticks certify the approved local prototype work and recorded tests; a final reconciliation against all later Master additions remains pending.

### Binding user clarifications

- **AIAE Lead Management is market-agnostic.** Japan is the initial POC context and the project depicted in this prototype, not the platform's exclusive purpose.
- Present **Japan lead-management POC** as a project, without user-facing “example application” labels. Preserve compatible India records and explicit links.
- Retain truthful local sample-data/authentication disclosures. Do not imply real identity validation, external connection, file extraction or execution that does not occur.
- Preserve working functionality unless it conflicts with the Master and an approved change plan.
- Each new implementation scope requires explicit approval. Bounded parallel work is authorized, with one writer per shared file, coordinated integration and independent Astra verification.
- Include a tested browser route and editable/read-only distinction in every completion handoff.

## 2. Completed work by page/view

All completion entries below have an approval record and independent source/rendered verification. They are not a claim that adjacent views or the full lifecycle have been certified.

| Unit | Implemented behavior | Audit |
|---|---|---|
| 01 — Sign-in | Market-neutral platform copy; Japan/Aiko default without overwriting India sessions/deep links; honest simulated identity states; missing-access guard; actual desktop layout fit without hiding/clipping scrollable content. | [Entry](page-01-entry-review.md) |
| 02 — Projects | Project terminology, six-stage introduction through handover, preparation guidance, truthful outcome/trend labels, corrected continuation and shared branding/search labels. Filters, cards/table and records preserved. | [Projects](page-02-projects-review.md) |
| 03 — New project: Inputs | Project/owner terminology, permitted/partial-input guidance, local-file limitations, scoped simulated states and Japan tour. Existing uploads, previews, one-document prerequisite and autosave retained. | [Inputs](page-03-project-inputs-review.md) |
| 04 — Reviewers and contacts | Budget/ARB assignment controls removed; retained roles grouped by responsibility; formal MetLife QA/UAT separated from development review; truthful unassigned states; reset preserves hidden legacy values. | [Reviewers](page-04-approvers-review.md) |
| 05 — Repository setup | Current naming/reviewer summary, truthful local authorization, state recovery and accurate project-created messages. Both connection paths and creation behavior preserved. | [Repository](page-05-repository-review.md) |
| 06 — Context clarification | Custom/secondary answers survive editing; exclusive Not sure with owner/action; immutable questionnaire versions; explicit source/actor provenance; unavailable sources remain held through submission/jobs. | [Clarification](page-06-context-conversation-review.md) |
| 07 — Understanding | Safe callout rendering; evidence states instead of unsupported confidence; held facts excluded from usable synthesis; pending inputs/gap editing; actual source metadata and stale confirmations; attributed corrections; scoped package-readiness guard. | [Understanding](page-07-understanding-review.md) |
| 08 — Context package | Actual editable content and six-area solution outline; immutable package versions; JSON export/read-only reopen; validated imports; exact named approval; direct/job readiness guards; premature Requirements generation removed. | [Package](page-08-context-package-review.md) |
| 09 — Repository baseline sheet | Exact reference/new-repository record; human-recorded evidence; versioned history; two real role decisions; stale/concurrent rejection; partial signoff stays pending; explicit final continuation. | [Baseline](page-09-repository-baseline-review.md) |
| 10 — Requirements review | Current input snapshots; owner/source controls; immutable versions across content mutations; explicit refresh preserving human edits; actor-bound answers/reviews; Business Owner + Technical Lead decisions; stale release protection. | [Requirements](page-10-requirements-review.md) |
| 11 — Test and UAT cases | Immutable case/expected-result sets tied to Requirements; controlled editor/history; truthful generated versus supplied-pack coverage; actual QA Lead + Business Owner decisions; no auto redirect; locked results protected from jobs/rewrites. | [Cases](page-11-test-cases-review.md) |
| 12 — Data sources and systems | Project-local source/field records; actual CSV/JSON preview/acceptance; unparsed workbook/manual-field workflow; accurate counts; individual actor/version confirmation; no bulk auto-confirm; guarded, version-bound mapping preparation. | [Sources](page-12-data-sources-review.md) |

**Next:** [Page 13 — Field mapping](page-13-field-mapping-review.md) has findings and a proposed plan only. Its confirmed static-field mismatch and approval bypass remain unfixed. Handover documentation did not authorize that implementation.

## 3. File-by-file implementation summary

Paths in this table are relative to `metlife-lead-nurture-aiae/`. These are all 29 prototype files attributable to the approved alignment changes. A shared file's modification does not mean every view/function in that file has been reviewed.

### HTML entry files

| File | Changes |
|---|---|
| `index.html` | Current AIAE Lead Management entry title and no-JavaScript wording. |
| `systems.html` | Projects/platform title and fallback branding. |
| `new-system.html` | Current platform branding in static title/no-JavaScript fallback; view-specific titles supplied at runtime. |
| `context.html` | Current Context/platform fallback branding; detailed conversation/Understanding/package titles are scoped at runtime. |

### Page controllers

| File | Changes |
|---|---|
| `assets/js/pages/index.js` | Market-neutral onboarding; Japan project/Aiko entry; truthful demo SSO/account/access states; missing-access handling and guidance. |
| `assets/js/pages/systems.js` | Six-stage introduction, project terminology, preparation guidance, accurate business-outcome presentation, preserved filtering/layout, corrected project/Continue targets. |
| `assets/js/pages/new-system.js` | Inputs guidance; grouped retained reviewers and local unassigned handling; removed Budget/ARB controls while preserving data; scoped Repository states/retry; honest creation messages. |
| `assets/js/pages/context.js` | Questionnaire editing/history/provenance; Understanding evidence, gaps and metadata; package editor/version/export/import/review; readiness checks; current repository-baseline entry/continuation. Other legacy Context views remain outside completion. |
| `assets/js/pages/requirements.js` | Review/history/owner/source controls and captured-version actions; shared baseline-sheet integration; required answers and actual review roles; Cases editor/history/expected-result review and explicit continuation. |
| `assets/js/pages/data.js` | Sources-only cards, metadata/field editor and actual file reading/preview/acceptance; truthful workbook path; individual confirmation and guarded mapping link. Mapping/flow/model renderers were preserved and are pending review. |

### State, model and shared UI

| File | Changes |
|---|---|
| `assets/js/core.js` | Japan home/default persona fallback, valid saved-workspace preservation, explicit deep-link precedence, scoped route/document titles. No storage reset or broad lifecycle replacement. |
| `assets/js/shell.js` | Current platform and Projects/search/workspace labels, corrected workspace explanation and scoped completed-view captions. Later-stage navigation is not fully aligned yet. |
| `assets/js/components.js` | Versioned repository-baseline side sheet, details/evidence/history, named role actions, current verification predicate and baseline-only protection of legacy completion callbacks. |
| `assets/js/model.js` | Scoped Context package-version recording and exact current baseline/Requirements/Cases actor/version/readiness guards. Real partial/final decisions replace demo-role shortcuts only in the approved areas; other gates are not globally certified. |
| `assets/js/data/people.js` | Aiko becomes default Japan persona; administrator sample context aligned; India personas and compatible roles preserved. |
| `assets/js/data/context.js` | Current eligible clarification source choices; held-source job guards; actual package snapshots/content/version helpers and readiness-aware package jobs. |
| `assets/js/data/requirements.js` | Requirements input basis, immutable versions, mutations, actual actor reviews and current-approval predicates; versioned case sets, draft/lock separation, exact expected-result snapshots, explicit refresh and guarded jobs. |
| `assets/js/data/data-design.js` | Sources-only local records, version/history, evidence validation, accurate field counts, current confirmation/readiness and captured-input preparation/mapping-start guards. Later mapping/flow/ER content is not redesigned. |
| `assets/js/data/tour-steps.js` | Narration, targets and Japan context for completed views, consistent with real local behavior. Existing inactive tour definitions remain inactive; later chapters still require alignment. |

### Styles

| File | Changes |
|---|---|
| `assets/css/pages/index.css` | Short-desktop vertical spacing correction. Verified desktop content fits without scrolling at 1440x900, 1366x768 and 1280x650; genuine mobile scrolling retained. The superseded scrollbar-hiding fix is not the final implementation. |
| `assets/css/pages/systems.css` | Six-stage introduction, visible trend captions and responsive review badges. |
| `assets/css/pages/context.css` | Questionnaire/source/version/pending controls, package editor/history and phone-width document stacking. |
| `assets/css/components.css` | Repository-baseline sheet forms, evidence/history and responsive layout. |
| `assets/css/pages/requirements.css` | Review/version/evidence controls, requirement and case editor/history/status layouts and responsive behavior. |
| `assets/css/pages/data.css` | Sources-only metadata/field/upload-preview controls and responsive dialogs. |

### Existing developer checks adjusted

| File | Changes |
|---|---|
| `dev/check.js` | Narrow approved vocabulary/tour allowances for project and revised review terminology. Unrelated checker rules retained. |
| `dev/workspace-lock.test.js` | Japan default plus preservation of saved workspaces/systems and explicit India/Japan links. |
| `dev/blueprint-alignment.test.js` | Replace the obsolete sign-in-locked tooltip assertion with selected-workspace wording. |
| `dev/context-clarifications.test.js` | Updated T77 Japan target and Edit latest answers wording. Existing behavioral regressions remain. |

### Separate merged change — not an alignment implementation

`dev/plan-requirement-tiles.test.js` is the 30th file in the baseline-to-working-tree diff. It contains a duplicated 13-line Plan test from the merged branch history, is unchanged relative to current HEAD, and is not listed in the page implementation audits. It is included in the inventory for completeness, not attributed to this task. Do not treat Plan as completed because this test file appears in the diff.

## 4. Audit and evidence files

- `page-01-*.md` through `page-12-*.md`: findings, authoritative references, user-approved boundaries, implementation and independent verification. Later completion/correction sections supersede earlier pending or baseline descriptions in those historical records.
- `page-13-field-mapping-review.md`: reviewed but **unapproved/unimplemented** proposal.
- `workflow-coordination.md`: user authorization and chronology for parallel work, ownership and verification. The latest status takes precedence over older scheduling entries.
- `evidence/page-01/` through `evidence/page-10/`: review/acceptance scripts, screenshots, results, source-boundary hashes and isolated fixtures.
- `evidence/page-11-cases-parallel/` and `evidence/page-12-data-sources-parallel/`: initial read-only audit evidence, not final acceptance by themselves.
- Some provisional Page12 browser captures were overwritten during implementation and have been renamed `post-change-*`. They are not preimplementation baseline images. The Page12 audit discloses this; preserved source snapshots and independent final acceptance remain the verification evidence.
- `evidence/pages-11-12/`: shared final acceptance runner, native input fixtures, snapshots, results and screenshots for the two integrated pages.
- `evidence/page-13/`: Field mapping baseline findings only. Failed product behavior recorded here is pending work, not an implemented fix.
- `page-02-*-baseline.json` and `page-02-interactions.json`: retained early baseline records.
- This handover, the Master checklist and the exhaustive file inventory are new documentation only; no prototype changes were made to prepare them.

The inventory lists every current alignment artifact individually so screenshots, scripts and checkpoints are not omitted from the transfer. Stored browser fixtures are isolated sample state; they are not automatically installed into the developer's browser.

## 5. Architecture and data contracts to preserve

The prototype is buildless HTML/CSS/classic JavaScript. `assets/js/load.js` loads shared modules and each page controller; `core.js` owns navigation/store, `model.js` owns lifecycle/approval, stage data modules own local transformations/jobs, and page controllers own view-specific UI. No framework/dependency installation is needed to view it.

State is browser-local: the main store key is **`aiae.v3in.state`**, with existing `window.name`/memory fallbacks. This is not a backend database. Do not rename the store key, bump seed versions or reset existing projects merely to make new defaults appear.

Important records/helpers:

| Area | Current contract |
|---|---|
| Questionnaire | `sys.context.clarificationVersions`; immutable saved answers and source/actor details; legacy unknown provenance stays unknown. |
| Context package | `sys.context.packageVersions` and recorded package approval; exported copies reopen read-only and cannot become live approval. |
| Repository baseline | `sys.repo.baselineVersions`, evidence/signoffs and current verified snapshot; use `AIAE.ui.baselineVerified(sys)` rather than raw gate status. |
| Requirements | Requirements slice versions/input basis/reviews/approvals in `assets/js/data/requirements.js`; use `AIAE.requirementsModel.currentRequirementsApproval(sys)`. |
| Cases | `sys.requirements.cases.versions` and exact version-bound decisions; use `AIAE.requirementsModel.currentCasesApproval(sys)`. Draft preparation and final approval have different prerequisites. |
| Data Sources | `sys.data.sourceRecords`, their version/history/review and source readiness in `data/data-design.js`; a local upload is not a confirmation or permission grant. |

Keep checks at both UI and mutation/job boundaries. A disabled button alone is insufficient. Never infer current readiness from a stale `gate.status === 'approved'`, cached `confirmed` flag, connection configuration or prior snapshot. Old approved versions remain readable when a new current draft is held. Mutating one project must not mutate shared regional fixtures or another project.

Only the approved Context, repository-baseline, Requirements and Cases decision paths received the scoped named-actor corrections. Legacy approval helpers elsewhere still require review. Do not propagate a global role/default change without evaluating those callers.

## 6. Run and inspect

Open `metlife-lead-nurture-aiae/index.html` in Edge/Chrome, or run the existing local server from the prototype directory:

```powershell
python dev/serve.py --port 5175
```

Then open `http://127.0.0.1:5175/`. This is a reproducible command, not a claim that a server is currently running. Browser storage differs between local-file and HTTP origins.

Editable path: sign in as a sample user, create/open a saved project, and follow its current approvals. Use the configured actual role-holder for signoffs. `sys=<project-id>` must refer to a record in that browser's store.

### Routes for completed views

Routes below are relative to the prototype base. Placeholder routes identify saved-project views; they do not create data.

| Unit | Editable route / path |
|---|---|
| 01 | `index.html` |
| 02 | `systems.html` |
| 03 | `new-system.html?step=start` |
| 04 | `new-system.html?step=people` |
| 05 | `new-system.html?step=repository` |
| 06 | `context.html?sys=<project-id>&view=conversation` |
| 07 | `context.html?sys=<project-id>&view=analysis` |
| 08 | `context.html?sys=<project-id>&view=package` |
| 09 | Same package route, then **Review repository baseline > Review and verify** |
| 10 | `requirements.html?sys=<project-id>&view=review` |
| 11 | `requirements.html?sys=<project-id>&view=cases` |
| 12 | `data.html?sys=<project-id>&view=sources` |

### Concrete tested read-only previews

These deliberately use legacy/reference tour data. They do not demonstrate current saved approvals or provide editable histories. Current readiness/unknown-provenance notices are expected; use a saved project for functional testing.

| View | Tested relative URL |
|---|---|
| Understanding | `context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=analysis&at=context.ready&u=1` |
| Context package | `context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=package&at=context.documents&u=1` |
| Baseline parent | `context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=package&at=context.approved&u=1`, then **Review repository baseline > Review and verify** |
| Requirements | `requirements.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=review&at=requirements.review&u=1` |
| Cases | `requirements.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=cases&at=requirements.approved&u=1` |
| Data Sources | `data.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=sources&at=data.sources&u=1` |

Remove `at` for normal saved-project work; do not assume the tour project ID exists as an editable project in another browser. Avoid `reset=1` or demo-reset commands on a browser containing work that must be preserved.

## 7. Verification evidence and reproduction

| Scope | Recorded acceptance result |
|---|---|
| 01 | 11 initial groups; later six-group viewport/copy checks supersede the scrollbar-only attempt. |
| 02 | 11 groups. |
| 03 | 11 groups. |
| 04 | 10 groups plus targeted empty-state recovery. |
| 05 | 9 groups. |
| 06 | 11 groups; focused Context regressions 3/3. |
| 07 | 14 groups; focused regressions 3/3. |
| 08 | 14 functional groups; focused regressions 3/3. |
| 09 | 15 functional groups; focused regressions 3/3. |
| 10 | 15 functional groups; focused regressions 3/3. |
| 11 + 12 | **19 combined functional groups**, plus clean runtime/external-request checks: seven Cases-specific, nine Sources-specific, three shared. Focused regressions 3/3. |

Do not add these counts into a unique test total: later runs repeat selected regressions, and some earlier group counts include runtime checks. Latest pair also passed changed-JavaScript syntax, static checker **0 errors / 0 warnings**, and diff checks. Desktop/mobile evidence and limitations are in each audit. This is not a claim that the entire legacy `dev/*.test.js` suite or the whole lifecycle has passed against the new Master.

From the prototype directory:

```powershell
node dev/check.js
node --test dev/context-clarifications.test.js
```

From the repository root, the latest independent acceptance runner is:

```powershell
node docs/aiae/prototype-alignment/evidence/pages-11-12/verify-cases-sources.cjs
```

The independent runners use Node 22+, isolated temporary profiles and installed Edge/CDP. The latest runner locates the repository relative to itself but currently uses the Windows Edge executable path. Inspect its environment assumptions before running on another machine. It also depends on retained earlier evidence/fixtures; transfer the evidence tree, not only the script.

The existing smoke launcher needed a disposable Edge selection/headless invocation and longer settling on this machine; see [reproducible focused test instructions](evidence/page-09/focused-test-edge.md). Run that recipe in a disposable shell so its temporary `NODE_OPTIONS` does not leak into other work. No shared launcher source was modified as a workaround. Runners using `--remaining` retain passed checkpoint results; use a fresh full run when assessing materially changed source, rather than carrying old acceptance into new code.

## 8. Known limitations and remaining risks

- **Field mapping is not complete.** Its baseline still uses static fields and can approve with conflicts/unmapped required targets. Read Page13's pending plan before changing it.
- Later Data Flow/ER/review, Design/prototype, Plan, Build, development checks, handover, uploaded outcomes/change cycles and auxiliary routes have not completed this approval/verification process.
- Budget/ARB controls were removed from the initial assignment view, but legacy values, later routes, sidebar entries and other approval shortcuts remain for explicit reconciliation. Do not treat those legacy flows as Master-compliant.
- Actual SSO, Git/Azure access, external permissions, AI generation, production data access, backend persistence and executed UAT are not provided by this static prototype.
- Binary business documents are not extracted by the Inputs form. Sources parses supported CSV/JSON locally; workbook fields require manual/documented review. Nothing executes workbook macros or external links.
- Generated case counts do not prove coverage or execution of the original 58-case Japan UAT pack. Supplied references remain distinct; missing original IDs/coverage are not fabricated.
- Creation retains a pre-existing quirk: after clearing the completed wizard, rerender initializes a new blank draft before navigation. Verified to contain no previous files/description and to create no duplicate project; it was deliberately not changed under the approved scope.
- The old README/demo guides still describe monitoring, budget and obsolete approvals. Treat them as historical until reconciled. The Master plus user clarifications and current audits control this work.
- Historical metadata is not retroactively invented. Legacy approvals or records may be readable but cannot be assumed to satisfy new exact-version/current-evidence checks.
- Complete reconciliation against the current Master revision, remaining route coverage and final end-to-end verification are still pending. The checklist records both prototype tasks and separate live-platform/delivery obligations.

## 9. Suggested developer continuation

1. Review the current working tree, inventory and untracked evidence before committing/transferring; preserve unrelated work. The handover does not commit or publish anything.
2. Read the Master checklist and current Page13 plan. Obtain approval for its concrete scope before implementation; no pending checkbox is implicit implementation authorization.
3. Reuse current source/readiness predicates and recorded versions. Do not reintroduce bulk confirmation, filename-derived evidence or persona approval shortcuts.
4. Keep one writer per shared file. Parallelize independent page work; integrate shared guards in a controlled order and test affected transitions.
5. Update the page audit and checklist only after source/rendered verification passes. Include the tested route and remaining limitations.
6. After all scoped views and removal items are covered, run the final multi-page regression and reconcile the entire current Master. Keep MetLife-owned formal QA/UAT/acceptance distinct from AIAE development checks and handover.

