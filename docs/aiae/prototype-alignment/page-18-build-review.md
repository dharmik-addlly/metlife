# Page 18 — Build review

Status: **bounded local candidate workspace implemented and verified; execution acceptance remains pending — 17 November 2026**.

This document starts the bounded review of `build.html` after removal of the Time & budget workflow. It is not a claim that the existing sample code, jobs, CI results or deployments constitute a working generated application.

## Authorization and requirements

The receiving developer confirmed with their senior that Time & budget must be removed and requested a clear Plan → Build flow, followed by creation of this review document.

Authoritative source: [Master Sign-Off](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html).

- PRD pp55/58 explicitly remove budget/time management. MetLife owns budgets, cost approvals, schedules and time records. Agreed engineering measurement remains permitted. The removal is a recorded product decision; this implementation does not invent the separate business-closure record required by the Master.
- PRD p32 and TDD p134 require planned tasks/files/interfaces/checks, permitted changes, preserved human edits, controlled corrections and review of the exact build.
- TDD p212 protects reviewed expected results and requires honest impact/regression coverage; unknown dependencies remain open.
- TDD p214 requires scoped task assignment, serialized shared-file changes, patch/file-hash validation and an identifiable build manifest before independent review.
- TDD pp215–216 require approved API/data/runtime contracts, predictable failures, actual selected checks and separate connected/mock/untested results. Templates do not authorize enterprise provisioning or database changes.

Also read [Page 17](page-17-plan-review.md), [pre–Page 18 verification](pre-page-18-verification.md), the handover and Master checklist.

## Entry-flow correction already implemented

The budget-removal task changes only the lifecycle entry boundary, not the rest of Page 18:

1. The configured reviewer approves the exact current Plan task contracts.
2. **Continue to Build** opens **Build readiness** directly.
3. Existing required deployed-preview/access checks are explained explicitly. Their review remains separate; the existing preview review route is retained for now.
4. The current approved Plan permits local candidate preparation. Actual execution remains held by preview/access requirements and the absence of an isolated executor. Plan approval alone does not run or apply code.
5. No budget gate, budget reviewer, cost approval or time-management step participates in this path.

Budget records in older saved systems remain stored as history. The retired gate rejects approval and approval-request attempts, including replay. Old `budget.html` bookmarks show a retirement notice with Plan/Build links and no financial or approval controls. Board ID slots are reserved so retiring budget work items does not shift later item IDs.

The active lifecycle now has 11 stages, and the walkthrough has 64 steps. Historical documents describing the earlier 12-stage / 65-step version are not current navigation specifications.

## Initial findings to resolve in the Build implementation

| ID | Finding | Required treatment |
| --- | --- | --- |
| P18-01 | Build task selection still reads reference Plan-library tasks in parts of `assets/js/data/build.js`; Plan now has reviewed current task versions. | Consume the exact approved Plan snapshot, owner, dependencies, case IDs, file boundaries, interface references and selected checks. Missing or unsupported tasks remain held. |
| P18-02 | Much of the existing Build result is deterministic sample content and simulated jobs. | Label reference behavior honestly. Separate candidate preparation, actual execution, failed/unrun checks and recorded human review. Do not generate success evidence merely by advancing a checkpoint. |
| P18-03 | The entry job now checks current Plan/preview/access and binds its signature to Plan/preview identity, but complete repository/patch enforcement is not implemented by that guard. | Bind repository baseline/commit and file hashes; enforce allowed files/operations, reject path escapes and stale writes, serialize shared files, and preserve unrelated human changes. Audit revise/retry/direct-callback paths as well as initial start. |
| P18-04 | Reference code and diffs include a priority-score recalculation example. | Preserve approved supplied legacy scores unchanged. Do not train, recompute scores or invent ranking rules. Verify unaffected behavior with protected cases. |
| P18-05 | Diagram/migration contracts and sample output do not prove an executable generated database. | Verify generated migrations, fresh/upgrade equivalence, constraints, restart durability and approved reset/recovery using the application's approved isolated database. Keep platform records separate. |
| P18-06 | Existing CI/review/task pipeline screens need an exact candidate identity and real result audit. | Record changed-file manifest, actual command/tool versions, exit status, meaningful result artifacts and independent review of that candidate. Keep failed, blocked and unrun checks visible. |
| P18-07 | Existing deployed-preview approval is still a separate legacy gate reached from Build readiness. | Review its precise role against the Master before redesigning/merging that experience. Budget removal does not waive required POC reviews or establish that the current preview administration is compliant. |
| P18-08 | Two older lifecycle/Requirements test files have 15 baseline-matched failures. | Migrate relevant fixtures/assertions to current contracts without restoring persona approvals, fake history or removed workflows. Do not claim a repository-wide green suite. |

## Proposed bounded implementation sequence

1. Map each Build view, action, job and callback to the exact Plan/candidate identity and permitted effects.
2. Define candidate/run records, file baseline and allowed operations, protected case references, prerequisites and failure states before wiring UI actions.
3. Implement safe candidate preparation and bounded local execution only where the environment can actually provide evidence. Otherwise expose a truthful blocked/untested state.
4. Align Coding, What changed, Task pipeline, Dev environment and Sample data views with those records; use current UI components and explicit reviewer actions.
5. Verify stale/unauthorized/duplicate/cross-project requests, shared-file serialization, human edits, failure/retry/recovery and exact-candidate review.
6. Verify desktop/mobile states, keyboard access and the tour, then update this review and the handover with actual results and remaining limits.

This sequence is a review proposal. No generated-code execution, deployment or remaining Page18 implementation is claimed by the budget-removal changes.

## Verification of the removal boundary

- Static checker reports zero errors/warnings; walkthrough coverage remains 30/30 historical screens with 64 current steps.
- Updated tour regression passes with the removed budget step absent.
- Saved-workflow regression verifies the Plan → Build link, readiness presentation, no coding before remaining prerequisites, rejected retired budget approval, and preserved historical budget values/signers after reload.
- Reference Design/Plan/prototype functionality and current reviewer protections are checked separately; none of these checks constitute actual Build execution evidence.

All new changes remain unstaged. Previously staged changes are preserved.

## Implemented continuation — 17 November 2026

The receiving developer approved this continuation with “do it.” Build now provides a local **candidate proposal and review workspace**, not a working application generator or execution service.

- Saved candidates consume the exact approved Plan, repository baseline identity, task files, dependencies, requirement/case references and configured Code Reviewer. Current input changes invalidate the candidate review.
- Explicit UTF-8 source snapshots and proposed add/modify/delete content carry real SHA-256 hashes. Only approved relative paths are permitted. Stale, unauthorized, cross-project and concurrent writes are rejected; refreshed human source clears the affected proposal while immutable earlier versions remain available.
- A changed-file manifest includes all affected task/case references, including shared files. No proposal is applied to the repository. Independent review records the exact complete candidate; proposal authors cannot sign their own candidate.
- Legacy timed Build jobs and editor helpers cannot fabricate saved code, passing checks, databases or release approvals. Direct/replay Code approval remains held. The active reference inspector shows task-specific proposal outlines, without recomputing supplied scores.
- Build candidate, What changed, Task pipeline, Dev environment and Sample data communicate their purpose and distinguish proposals, review and unrun execution. The tour targets the visible rendered sections; mobile manifests stack into readable labelled rows.
- The header identifies local, tab-only or memory storage. Candidate export downloads an inspectable JSON snapshot, review and unrun status. Reload chooses the newer valid window fallback after localStorage quota failure, and a successful local save clears the application's old fallback.

### Verification and limits

Regression coverage includes model guards/hashes/history, all Build tour targets, responsive reference rendering, safe text rendering, actual source/proposal sheets, and the production Requirements → Data → Design → Plan workflow. The saved-workflow check proposes all 14 approved files, records independent review, reloads the complete candidate and rejects execution/replay approval. Fixtures supply Context/baseline evidence; downstream approval predicates are not bypassed. Separate visual evaluation passed on desktop/mobile after three rounds, using the available same-provider evaluator; this is not Astra or cross-provider certification. Its final saved-header visual inspection used UI-only readiness stubs; the saved functional chain is tested separately.

No isolated executor, repository writer, actual command results, CI/scans, database migrations, deployed application or runtime reset/recovery is connected. Checks remain **unrun**, and Code release stays held. P18-05 and execution portions of P18-02/03/06 remain pending. The separate deployed-preview administration review (P18-07) and older baseline-matched test failures (P18-08) remain open. No whole-suite green claim is made.

Tab-only fallback survives reload in the same window; it is not server durability or unlimited storage. Export provides a manual backup artifact, not automatic restore. Text snapshots are bounded to 256 KiB each; this scope does not implement binary patching or real multi-worker execution/locking.

No generated source was applied, no protected expected results changed, and no new changes were staged. Temporary visual artifacts are not retained in the repository.

Final checks: static checker **0 errors / 0 warnings**; candidate domain tests **9/9**, saved-workflow/export and storage-recovery tests **2/2**, full walkthrough **1/1 (64 steps)**. Build browser tests **3/3** passed in focused rerun; a concurrent run exposed a fixed-time spotlight inspection race, so the test now waits boundedly for readiness without changing UI behavior. Whitespace check passed. The staged-index SHA-256 remains `4b67c05530837e074729978c9eb4c9d2a4363f21c05045b55e9cc667b32c3d93`, identical to task entry.


## Binding scope correction — client demo only, 17 November 2026

The receiving developer explicitly clarified: **do not implement backend, execution or integrations even where the Master describes them**. Subsequent “do it quickly” authorizes the client-facing prototype journey only. Backend code was inspected during planning, but no backend file, service setting, database, integration or deployment was changed or enabled. Earlier execution recommendations are deferred requirements, not the next authorized implementation.

Current presentation scope: populated sample Plan → Build candidate → failed consent check → correction → independent review → Test handoff, with matching tour states. Sample results belong exclusively to the read-only reference experience; they must never create saved check evidence, change approved expected results or release the actual Code gate. Saved local candidates retain their existing guarded source/proposal/review behavior and unrun execution state.

Backend execution, generated database verification, live CI/scans and deployment remain deferred outside this prototype scope. Those open Master items do not prevent completion of the bounded demo presentation, and demo completion does not certify runtime delivery.


### Build demo presentation completed — 17 November 2026

Reference Build now shows a five-part journey, sample consent failure, correction preserving the expected result, independent review and Test handoff. Failure/correction/review have distinct `demoStage` URL states and matching tour targets. Sample fixture cards explain missing consent, duplicate sign-ups and preservation of supplied scores. Sample outcomes are explicitly labelled and never saved as real evidence; actual local candidates retain unrun checks and guarded reviews. Test handoff preserves the selected Japan/India application and read-only preview.

Verification: candidate model and project/tour regressions 20/20; Build reference/mobile/retry, saved 14-file workflow/reload and full 64-step tour 5/5; separate six-page Japan/India sample-state/handoff regression 1/1. Static checker 0 errors/0 warnings; whitespace check clean. No backend changes, live execution or integration. New edits remain unstaged; existing staged-index digest at task entry and completion is `d085758ca0dcc49e068a5f82e37faeb68610a747c0fff771640ec994460b9813`.

Visual evaluation: **PASS** at desktop 1440, tablet 768 and mobile 390/375 across Japan/India sample states; readable cards and no document overflow. Same-provider review only. Handoff route parameters are verified by functional tests; no live execution is claimed. Temporary evaluation/browser artifacts removed.


### Build tour progress correction — 17 November 2026

Fixed the reported 0% Build progress after completing its demo steps. Previously the preview branch displayed 0% for every step inside the Build chapter and only completed after leaving it. Build now advances by its current reference-tour step and reaches **100% on the final Build step**, remaining complete when the tour enters Test or the panel is closed. The completion is presentation-only (`sampleOnly`); it creates no saved candidate, command result or gate approval. Saved-work execution rules remain unchanged. Earlier checks expecting 0% throughout the reference chapter are superseded by this corrected presentation requirement.

Added Japan/India browser regression coverage for the final Build step, Test continuation, closing the panel and unchanged saved project data. Existing Build target checks now assert progressive tour completion. Active journey remains eight AIAE stages and 57 tour steps ending at Hand over.

Progress-fix verification: Build browser regressions **5/5**, candidate safeguards **9/9**, full **57-step tour 1/1** — all 15 passed. Static checker 0 errors/0 warnings; whitespace check clean. No staging/unstaging commands were issued by this agent. The observed index changed during this task: entry `e01efdb7d835a7cba4703546b22ae0f4cd1d6d3a75c2cd18eb30afab4091e3c4`, final check `6a7b9e1519654ae8f2532f0e80f8104ad48e12c282d3704f01b70f17645d1561`. The current user-managed index was left untouched.


### Code diff restored in the reference Build — 18 November 2026

The Page 18 documents asked for honesty about sample code (P18-02) and removal of the priority-score recalculation example (P18-04). They did not ask for the code editor or diff view to be removed. The plain two-pane “File inspector” that replaced them fell short of the Master's “Compare the change: added, changed and deleted files and lines, linked to requirements and actual test results” and of the checklist's file/line diff item.

The reference Build now shows illustrative code as a real diff: six files (modified, **added** and **deleted**), line numbers, additions in green and deletions in red, syntax colour, Unified/Split layout and a read-only Full file view, each file tied to its task, requirements and sample check. The sample code restores the consent guard and only **reads** the supplied priority score against the approved threshold; it never recomputes or retrains it. Everything is labelled illustrative, read only and not applied to any repository. Saved candidates keep the guarded source/proposal inspector, now rendered with the same diff view.

Verification: `dev/build-code-view.test.js` **6/6** (diff rows, all six files in diff/split/full-file modes, toggles without state change, no score recalculation, tour step visible in both markets, tablet and mobile fit); build-experience 5/5, build-candidate 9/9, prebuild-workflow 1/1, tour-project 11/11, tour-onboarding 1/1, test-experience 9/9, handover-experience 10/10, storage-recovery 1/1, plan-experience 3/3. Static checker 0 errors/0 warnings; whitespace clean. No backend, execution or repository change. Not applied or staged by this agent.


Code editor added (same day): the reference Build now also opens the old code editor in a **read-only** mode (**Open in code editor** on the code view). It shows the same six files in an explorer with Added / Modified / Deleted badges, line numbers with green markers for added lines and red for a file proposed for deletion, and a **Sample review** rail (sample check result, what the file changes, linked task and requirements). The editor cannot edit, save, check or apply anything: the text area is read only, Save and Revert are hidden, the AIAE analysis, findings and “Fix / Keep” rail are not shown, and the label states it is illustrative. The old editable editor still refuses to open in saved work (`widgets/code-editor.js` gained a `readOnly` mode fed by supplied files; saved candidates can open their recorded files read-only the same way). The editor styles removed in the Page 18 rewrite were restored. Narrow screens stack the explorer, code and review. Verification: `dev/build-code-view.test.js` **8/8** (adds editor open/close by button and Escape, read-only and no-save checks, switching files, saved state unchanged, tablet/mobile fit, legacy editable editor still blocked in saved work); build-experience 5/5, build-candidate 9/9, prebuild-workflow 1/1, tour-project 11/11, tour-onboarding 1/1, test-experience 9/9, handover-experience 10/10, storage-recovery 1/1; static checker 0 errors/0 warnings; whitespace clean.
