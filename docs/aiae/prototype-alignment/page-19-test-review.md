# Page 19 — Test review

Status: **client-demo presentation implemented and verified locally; execution acceptance remains deferred — 17 November 2026**.

This document records the bounded review of `test.html` (Task tests · Final system testing · Evidence report) after Page 18. It is a prototype-presentation scope. Nothing here runs tests, connects a service or proves a working generated application.

## Scope confirmation

Page 19 is the **Test** stage. The numbering follows [Page 17 (Plan)](page-17-plan-review.md) and [Page 18 (Build)](page-18-build-review.md); the Master checklist item that names it is: *"Review `test.html` for actual unit/integration/security/invalid-input/denied-access/failure checks against exact candidate, source versions and approved fixtures. Separate passed, failed, blocked and untested; AI review is not execution evidence."* The Build handoff already links to `test.html` (tour step T53). The next stage is **Hand over** (`go-live.html`, tour step T60).

Authoritative source: [Master Sign-Off](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html) — TDD “How checks decide pass or fail” (statuses `passed / failed / blocked / not_run`; blocked and not-run map to *untested* with a reason; missing, blocked and unrun checks do not pass; prior results are kept and a new candidate produces a new result set; an owner may accept a minor difference but the original result stays recorded), the Japan edge cases (missing/withdrawn consent, duplicate events, timing boundaries), and “Final regression, transfer and readiness”.

Binding scope (from the receiving developer, see [Page 18 scope correction](page-18-build-review.md)): **no backend, execution or integration work**, even where the Master describes it. Sample outcomes belong only to the read-only reference experience.

## Findings before the change

| ID | Finding | Treatment |
| --- | --- | --- |
| P19-01 | The reference Task tests view showed “Testing is in progress · 0 of 24 scenarios done” with every one of 168 cases “In progress”. No passed, failed, blocked or unrun state was ever visible. | Replaced, in reference mode only, with a populated run result: counts, status bar, filters, a needs-attention list and coverage by requirement. |
| P19-02 | The tour narration said “sample India leads” for the Japan project. | Narration is market-neutral; the content itself uses each project's own dataset, leads, times and reviewer. |
| P19-03 | Build's consent failure and Candidate 02 never continued into Test; the legacy story was a different opt-in format defect run by a “Testing agent”. | One continuous story: Candidate 02 (reviewed in Build) is tested; an independent run finds a consent case failing; Candidate 03 corrects it; run 2 retests eligible cases while blocked and not-run cases remain untested. |
| P19-04 | Legacy views implied success from checkpoints (all-passed evidence, “Run the final system tests”, “Approve & Release”). | Reference mode shows labelled sample results with blocked and not-run cases kept visible and never counted as passed. Reference mode exposes no approval control. |
| P19-05 | Sidebar showed replay-derived progress (0 % / 60 % / “Needs you”) that contradicted the sample story. | In reference mode the Test stage shows view-based sample progress and never asks a person for a decision. |
| P19-06 | The saved-work locked state gave no honest explanation. | It now says testing needs a reviewed candidate and real execution results, that no runner is connected, and links to the sample walkthrough. |

## What was built

Reference mode (`AIAE.preview`) only. Saved projects keep the guarded legacy renderers.

- **Task tests.** Header card with approved-case, passed, failed, blocked and not-run counts (same layout as Build); walkthrough band; run switch (Run 1 · Candidate 02 / Run 2 · Candidate 03); run panel with verdict, segmented bar and filters; the failed case shown with its **inputs, fixed approved expected result, observed sample result and reason**; blocked and not-run cases grouped by shared reason; coverage by requirement with every approved case as a clickable, state-coded pill; case drawer with steps, both runs, inputs and the approved expected result (link back to the approved cases).
- **Final system testing.** Run 1 vs Run 2 comparison, a six-event correction-and-retest timeline, “What changed in Candidate 03” (before/after, preserved-items list, illustrative diff), then the six final checks with distinct states.
- **Evidence report.** Sample independent review, separate **Hand over** band, requirement coverage table, open items and known limitations (reason · owner · next action) and a sample execution record stating that nothing ran.
- **Tour.** Still 3 Test steps, still **64 steps**: T53 (failed case and states), T56A (correction, retest and final checks), T56 (review and handover). Targets: `scenario-progress`, `retest-history`, `test-review`.
- **Hand over.** “Continue to Hand over” resolves through the tour's stage preview, keeping the selected project, `preview=1`, and landing on T60.

Sample numbers are derived from the approved Plan/Requirements case records (IDs, steps and expected results are copied, never edited). Japan: 24 scenarios · 168 cases · run 1: 160 passed · 1 failed · 3 blocked · 4 not run; run 2: 161 · 0 · 3 · 4. India: 30 scenarios · 210 cases · run 1: 204 · 1 · 3 · 2; run 2: 205 · 0 · 3 · 2. Blocked and not-run reasons are market-specific (Salesforce advisor-queue sandbox / REQ-08 deployed-POC outputs for Japan; sales and call-centre stubs / template review for India).

### Files

- `assets/js/data/test-reference.js` (new): read-only sample model, registered in `assets/js/load.js`.
- `assets/js/pages/test.js`: reference renderers and actions (`test-case-open`, `test-run-select`, `test-status-filter`, `test-req-select`, `test-retry-view`); reference `test-download`; improved saved-work locked state.
- `assets/css/pages/test.css`: `t19-*` styles using the Build visual language.
- `assets/js/data/tour-steps.js`: T53, T56A, T56 content and targets.
- `assets/js/model.js`, `assets/js/shell.js`: sample-only sidebar progress for Test.
- `dev/check.js`: allowed Test tour keys. `dev/test-experience.test.js` (new): regression coverage.

## Prototype-only limits and deferred requirements

- No test runner, CI, scanner, database or deployed application exists. Every outcome is written sample content, labelled **sample** in the UI. Nothing is saved as evidence, no gate changes and no approval can be recorded from the reference view.
- The independent reviewer decision and the Candidate 03 review are illustrations, not signatures.
- Deferred (Master items, not authorised here): executing the approved cases against the exact candidate with hashes, tool versions and logs; connected/mocked/untested integration separation; real defect records; clean receiving-team setup.
- Not changed: the Hand over, UAT and acceptance pages. Their content was not reviewed for consistency with this story (Page 20+).
- Saved-work Test remains guarded and, with Build code release held, stays locked.

## Verification

### Results (17 November 2026)

- Static checker: **0 errors / 0 warnings**; `git diff --check` clean.
- `dev/test-experience.test.js` (new): **7/7** — three Test tour steps (64 total) visible below the sticky headers for Japan and India; sample model keeps every approved expected result and step list byte-identical and separates the four states; failed-case inspection, filters, run switch and case drawer open/close with the saved state unchanged; evidence review exposes no approval control and hands over to `go-live.html` with the same project, `preview=1` and T60; no horizontal overflow at 1440, 768 and 390 for all views in both markets; error state and retry; Next advances exactly one step and Back returns, keeping the project.
- Existing suites run and passing: tour-onboarding 1/1 (64 steps), tour-project 11/11, build-experience 4/4, build-candidate 9/9, prebuild-workflow 1/1, storage-recovery 1/1, prototype-interactions 3/3, plan-experience 3/3, plan-contracts 5/5, clutter-cleanup 2/2, conversation-attachments 3/3, design-tour-visibility 4/4.
- `dev/final-lifecycle-simplification.test.js`: four assertions that described the retired simulated-runner workspace (`[data-test-scenario]`, “Start testing” button, legacy states) were rewritten to the new reference contract with the same intent. After that change the file has **10 passing / 8 failing**, the same eight tests (UAT, handover, monitoring) that fail on an export of the staged index taken before this work.
- **Pre-existing failures, unchanged by this work** (compared against an export of the staged index): `lifecycle-phase3` 4/7 (3 failing), `lifecycle-substeps` 1/3, `inline-artifact-approval` 0/3, `lifecycle-phase2` 0/8, `requirements-experience` 1/9. They assert older lifecycle shapes (code-gate self-approval, persona approvals, merged artifact tabs). The repository suite is **not** fully green and no whole-suite claim is made.
- Browser checks used headless Chrome through `dev/smoke.js`. Visual review by the author only, at desktop 1440, tablet 768 and mobile 390, against the Build page's look; not an independent or cross-provider evaluation.
- Staged-index digest before and after: `d276b4808c85e7e3fee62804108d7a2f2851ac3d87590eb150aaa86d84e19ab0` (identical). Nothing was staged, committed, reset or stashed. Screenshots, logs and the baseline export lived in a private temporary folder and were removed.


### Page19 review corrections — 17 November 2026

Fixed the two issues found in the receiving developer's verification:

- Run 2 result filters now include only their selected status. The passed retest appears under All attention, while Failed (0) shows its empty state with a link back to the original Run 1 failure. Blocked and Not run exclude passed retests.
- Timeline, summary, final-regression description and tour now distinguish the full case set from attempted/retested cases. Japan: 161 of 168 attempted/retested; seven remain untested. India: 205 of 210; five remain untested. Earlier blanket “every case ran again” claims were corrected without changing any case, expected result or sample outcome.

Added browser regressions for every Run 2 filter, original failure history, unchanged saved state, and attempted/total timeline counts in both markets. Prototype-only scope remains complete for these reviewed corrections; runtime execution and Page20 Hand over remain outside this scope. No backend or saved approval changes.

Correction verification: Page19 browser regressions **9/9**, full 64-step tour **1/1**, candidate/project navigation regressions **20/20**. Static checker **0 errors / 0 warnings**; whitespace check clean. The staged-index digest remains `d276b4808c85e7e3fee62804108d7a2f2851ac3d87590eb150aaa86d84e19ab0`, identical to correction-task entry. All correction edits remain unstaged. Historical baseline failures were not rerun; no whole-suite green claim.
