# Simplified Test, UAT, and Go Live Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the cluttered final lifecycle with one automated Testing workspace, one Evidence Report approval, one manual UAT workspace, and one six-document Go Live readiness screen with direct approval transitions.

**Architecture:** Keep the existing browser-only AIAE stage registry, lifecycle model, job engine, and page modules. Extend the current `AIAE.testLib`, `AIAE.uatLib`, and `AIAE.golive` state helpers so each screen renders from persistent per-system data; remove obsolete views at the registry and route-resolution layers so old links resolve to the surviving view. Use the shared gate bar for named human approvals, add one in-flight guard to its approval path, and let each approving page start its next existing or new job before navigating.

**Tech Stack:** Vanilla JavaScript, HTML template helpers, CSS, browser `localStorage`, Node.js `node:test`, and the repository's Playwright-based `dev/smoke.js` harness.

**Spec:** `docs/superpowers/specs/2026-10-09-simplified-test-uat-golive-design.md`

## Global Constraints

- Keep existing scenario and test-case IDs stable; test cases remain Positive, Negative, Boundary, and Edge.
- Automated Test results and manual UAT records are separate and never overwrite one another.
- AIAE never approves a stage; approvals always record the named human and version.
- Approval is immediate, has no confirmation or optional-comment modal, prevents duplicate submission, shows the next-process loader, and auto-continues.
- Request changes and approval history remain available on the artifact they govern.
- Preview and demo-tour modes stay read-only and never write approvals or test records.
- Status must use visible text as well as color; accordions and controls must be keyboard accessible.
- Desktop and mobile pages must not scroll horizontally.
- Preserve unrelated work already present in the dirty worktree.
- Before every commit, inspect `git diff --cached` and exclude pre-existing unrelated hunks.

## Review Focus

- A failed UAT case without feedback must remain incomplete and must keep UAT approval disabled.
- Partially entered UAT actual results and comments must survive rerendering and navigation without being replaced by seeded or AI text.
- Legacy `view=results`, `view=issue`, and `view=release` links must resolve to valid surviving views instead of showing a blank page.
- Repeated approval clicks must create one approval history entry and start one next-stage job.
- A missing or unreviewed Go Live document must block approval, while an uploaded document remains scoped to the selected system.

---

### Task 1: Final-Lifecycle Routes and Persistent State Contracts

**Files:**
- Create: `dev/final-lifecycle-simplification.test.js`
- Modify: `assets/js/core.js:145-190,266-280`
- Modify: `assets/js/model.js:145-215`
- Modify: `assets/js/data/test.js:180-460`
- Modify: `assets/js/data/uat.js:55-210`
- Modify: `assets/js/data/golive.js:250-405`
- Modify: `dev/lifecycle-substeps.test.js:10-120`

**Interfaces:**
- Consumes: Existing `AIAE.testLib.scenarios(sys)`, `AIAE.testLib.casesForScenario(source)`, lifecycle gates, jobs, checkpoints, and per-system store commits.
- Produces: `AIAE.testLib.scenarioStatus(sys, scenario) -> 'not-started'|'in-progress'|'done'`.
- Produces: `AIAE.testLib.caseResult(sys, scenario, testCase) -> { status, outcome, actual, resolution }`, where `outcome` is `null|'passed'|'failed'`.
- Produces: `AIAE.testLib.resolveCase(sys, caseId, note, actorId, at) -> { ok, resolution }` for an inline failed-case resolution and re-test record.
- Produces: `AIAE.uatLib.caseList(sys) -> Array<{ scenarioId, scenarioTitle, id, caseType, req, steps, expected, record }>`.
- Produces: `AIAE.uatLib.saveCaseDraft(sys, caseId, patch) -> record`, where `patch` is `{ actual?: string, comment?: string }` and the returned incomplete record has no tester or completion time.
- Produces: `AIAE.uatLib.recordCase(sys, caseId, patch, actorId, at) -> { ok, error?, record? }`, where `patch` is `{ actual: string, comment: string, outcome: 'passed'|'failed' }` and the persisted record adds `{ tester, completedAt }`.
- Produces: `AIAE.uatLib.counts(sys) -> { total, completed, passed, failed, ready }`.
- Produces: `AIAE.golive.requiredDocuments(sys) -> Array<{ id, name, owner, file, reviewed }>` and `AIAE.golive.documentReadiness(sys) -> { total, present, reviewed, ready }`.

- [ ] **Step 1: Write failing registry, compatibility, and state-contract tests**

  Add tests named `final lifecycle exposes only surviving views`, `legacy final lifecycle links resolve to surviving views`, `test outcomes and manual UAT records stay separate`, and `go live readiness is based on six documents`. Assert Test views are `running,evidence`, UAT views are `testing`, old links resolve to those keys, stable case IDs remain unchanged, failed UAT validation returns `ok:false` without a comment, and document readiness is false until all six files are present and reviewed.

- [ ] **Step 2: Run the focused test to verify RED**

  Run: `node --test dev/final-lifecycle-simplification.test.js`

  Expected: FAIL because the old Results/Release routes and old UAT/Go Live state contracts still exist.

- [ ] **Step 3: Update route registries and compatibility resolution**

  Change Test to `running` and `evidence`, UAT to `testing`, and update `STAGE_VIEW_AT`, milestone view mappings, next-step labels, and stage view resolvers. Map removed Test results/issues checkpoints to `running`, and removed UAT release routes/checkpoints to `testing`; retain checkpoint names needed by saved fixtures so existing demo URLs can replay safely.

- [ ] **Step 4: Implement the persistent helper contracts**

  Extend `sys.test` with case-level actual outcomes and inline resolutions while migrating the existing single issue into the failing case. Extend `sys.uat` with a `cases` map; preserve partial text through `saveCaseDraft`, then validate `actual`, `outcome`, and failed-case comments in `recordCase`; never copy automated actual results into it. Replace Go Live item readiness with exactly six per-system document records and expose the helper methods above. Seed `test.issue` as one completed failed case, `test.fixed` as that case resolved, `uat.testing` as partially completed manual cases, `uat.ready` as all valid cases complete, `golive.readiness` as prepared documents still needing review, and legacy `golive.confirm` as all six documents present and reviewed.

- [ ] **Step 5: Run focused state and lifecycle tests to verify GREEN**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/lifecycle-substeps.test.js dev/lifecycle-regression.test.js`

  Expected: PASS, including the legacy-link, failed-comment, state-separation, and six-document tests.

- [ ] **Step 6: Commit**

  ```bash
  git add assets/js/core.js assets/js/model.js assets/js/data/test.js assets/js/data/uat.js assets/js/data/golive.js dev/final-lifecycle-simplification.test.js dev/lifecycle-substeps.test.js
  git commit -m "refactor: simplify final lifecycle state"
  ```

### Task 2: One Automated Testing Workspace

**Files:**
- Modify: `assets/js/pages/test.js:1-1110`
- Modify: `assets/css/pages/test.css`
- Modify: `dev/final-lifecycle-simplification.test.js`
- Modify: `dev/clutter-cleanup.test.js`

**Interfaces:**
- Consumes: `AIAE.testLib.scenarios`, `scenarioStatus`, `caseResult`, `versionLabel`, `lastRun`, and jobs `test.run`, `test.fix`, `test.evidence` from Task 1.
- Produces: One `running` view containing `[data-test-scenario]` accordions and `[data-test-case]` rows; the Evidence Report remains a separate `evidence` view.

- [ ] **Step 1: Write failing Testing-view tests**

  Add `testing shows every scenario and four case types in requirement order`, `testing shows not started in progress and done states`, `completed cases keep expected actual and outcome together`, and `testing removes legacy result clutter`. Assert no KPI strip, agent card, filters, flow-group rows, evidence column, technical metadata, separate issue panel, or Results navigation is rendered.

- [ ] **Step 2: Run the focused test to verify RED**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/clutter-cleanup.test.js`

  Expected: FAIL on the current separate Results UI and duplicate summary elements.

- [ ] **Step 3: Replace Test rendering with the compact scenario hierarchy**

  Render one compact overall progress row, then requirement-ordered scenario accordions. Each scenario shows its ID, title, requirement tag, and textual status; each case shows case ID/type, steps, expected result, and, when complete, actual result plus Passed/Failed. Put failed-case resolution and re-test actions inside that case, and keep only Start testing or Re-run at page level.

- [ ] **Step 4: Remove obsolete Test actions and CSS**

  Delete handlers and styles that only support Results filters, issue decision modals, KPI/verdict cards, flow grouping, and result/evidence side columns. Preserve request-changes chat and the Evidence Report rendering path.

- [ ] **Step 5: Run focused UI tests to verify GREEN**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/clutter-cleanup.test.js dev/conversation-attachments.test.js`

  Expected: PASS with all scenarios visible, exactly four case types per scenario, no horizontal overflow at 390px, and inline failures retained after re-render.

- [ ] **Step 6: Commit**

  ```bash
  git add assets/js/pages/test.js assets/css/pages/test.css dev/final-lifecycle-simplification.test.js dev/clutter-cleanup.test.js dev/conversation-attachments.test.js
  git commit -m "feat: unify automated testing workspace"
  ```

### Task 3: Evidence Approval and UAT Preparation Transition

**Files:**
- Modify: `assets/js/pages/test.js:690-1030`
- Modify: `assets/js/data/uat.js:175-215`
- Modify: `assets/css/pages/test.css`
- Modify: `dev/inline-artifact-approval.test.js`
- Modify: `dev/final-lifecycle-simplification.test.js`

**Interfaces:**
- Consumes: Shared `ui.gateBar(ctx, 'uatRelease', opts)`, `ui.approveGate`, Test case results, and `uat.deploy`.
- Produces: Evidence Report sections for tested version, aggregate outcome, requirement coverage, resolved failures, and evidence links.
- Produces: Evidence approval `afterApprove(ctx)` that starts `uat.deploy`, leaves the Evidence page in a compact preparation state, and navigates to `uat.html?view=testing`.

- [ ] **Step 1: Write failing Evidence Report transition tests**

  Assert the report has the five required sections, exactly one inline approval decision, Request changes, no confirmation modal, and no approval control on Testing. Simulate two rapid approve clicks and assert one `uatRelease` history record plus one `uat.deploy` job.

- [ ] **Step 2: Run the focused test to verify RED**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js`

  Expected: FAIL because the existing page has duplicate approval handlers and navigates without the required preparation state.

- [ ] **Step 3: Simplify the Evidence Report and its actions**

  Render only the required report content and one shared gate bar. Remove page-level duplicate `gate-approve` paths; keep `test-request-changes`. On successful approval, start `uat.deploy`, render an `aria-live` compact loader, disable the decision action, and continue to UAT when the job is ready.

- [ ] **Step 4: Run approval transition tests to verify GREEN**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js`

  Expected: PASS with one approval record, one deploy job, no modal, and no writable behavior in preview mode.

- [ ] **Step 5: Commit**

  ```bash
  git add assets/js/pages/test.js assets/js/data/uat.js assets/css/pages/test.css dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js
  git commit -m "feat: streamline evidence approval"
  ```

### Task 4: One Manual UAT Workspace

**Files:**
- Modify: `assets/js/pages/uat.js:1-610`
- Modify: `assets/css/pages/uat.css`
- Modify: `assets/js/data/uat.js:55-215`
- Modify: `dev/final-lifecycle-simplification.test.js`
- Modify: `dev/inline-artifact-approval.test.js`

**Interfaces:**
- Consumes: `AIAE.uatLib.caseList`, `recordCase`, `counts`, `uat.deploy`, the approved prototype URL, shared conversation, and gate `uat`.
- Produces: `data-action="uat-save-case"` forms keyed by `data-case-id`; each writes only that manual case record.
- Produces: UAT approval `afterApprove(ctx)` that starts `golive.prepare` and navigates to `go-live.html?view=readiness` after preparation.

- [ ] **Step 1: Write failing UAT rendering, validation, and persistence tests**

  Assert one UAT URL and one Open test system action; scenario accordions contain case ID/type, requirement tag, steps, expected result, labeled Actual result and Comment fields, and explicit Pass/Fail controls. Add browser tests for partial text surviving rerender/navigation, failed submission requiring a comment, successful case records storing tester/time, all cases enabling approval, and no release stepper, setup cards, invitations, KPI tiles, app gallery, Issues tab, or sign-off rail.

- [ ] **Step 2: Run the focused test to verify RED**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js`

  Expected: FAIL because current UAT persists scenario summaries, generated observations, and issue workflow rather than manual case records.

- [ ] **Step 3: Rebuild UAT around manual case forms**

  Render the deployed UAT URL first and one accordion per scenario. Save field drafts on input/change through `saveCaseDraft` and commit a completed record only through `recordCase`; keep Actual result blank until the tester enters it, require feedback only for Fail, and show the persisted tester and completion time after save.

- [ ] **Step 4: Add Go Live preparation and direct UAT approval**

  Define `golive.prepare` in `assets/js/data/golive.js` to create/populate the six readiness-document records without reviewing them. Configure the single UAT gate bar to start this job after approval, replace the form with an `aria-live` preparation loader, and auto-open Go Live; remove `uat.fix`, issue actions, and duplicate sign-off handlers when no longer referenced.

- [ ] **Step 5: Run UAT behavior tests to verify GREEN**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js dev/lifecycle-regression.test.js`

  Expected: PASS, including unsaved draft retention, failed-comment validation, direct approval, preview read-only behavior, and no horizontal overflow at 390px.

- [ ] **Step 6: Commit**

  ```bash
  git add assets/js/pages/uat.js assets/css/pages/uat.css assets/js/data/uat.js assets/js/data/golive.js dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js dev/lifecycle-regression.test.js
  git commit -m "feat: rebuild manual user testing"
  ```

### Task 5: Six-Document Go Live Readiness

**Files:**
- Modify: `assets/js/pages/go-live.js:1-530`
- Modify: `assets/css/pages/go-live.css`
- Modify: `assets/js/data/golive.js:250-470`
- Modify: `dev/final-lifecycle-simplification.test.js`
- Modify: `dev/inline-artifact-approval.test.js`
- Modify: `dev/lifecycle-regression.test.js`

**Interfaces:**
- Consumes: `AIAE.golive.requiredDocuments`, `documentReadiness`, job `golive.prepare`, job `golive.release`, shared file/open/download helpers, and gate `golive`.
- Produces: `AIAE.golive.setDocument(sys, documentId, file, actorId, at) -> document`, where `file` is `{ name, url }`, and `AIAE.golive.setDocumentReviewed(sys, documentId, reviewed, actorId, at) -> document`; both persist only on the selected system and refresh readiness.
- Produces: One Readiness page with exactly the six specified document rows and one inline Go Live approval.

- [ ] **Step 1: Write failing readiness and release tests**

  Assert the six exact document names, owner, open/download or upload action, and Reviewed checkbox. Verify upload remains on one system only; one missing file or unchecked document blocks approval; all six reviewed enable it; direct approval opens no modal, records once, starts `golive.release`, shows a loader, and ends on Monitoring.

- [ ] **Step 2: Run the focused test to verify RED**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js dev/lifecycle-regression.test.js`

  Expected: FAIL on the old readiness ring, nested checklist, confirmation modal, and non-document readiness model.

- [ ] **Step 3: Replace Go Live state mutations and rendering**

  Add `setDocument` and `setDocumentReviewed`, audit their changes, and derive the sole Go Live milestone from `documentReadiness`. Render a flat list containing exactly Handover document; Knowledge-transfer guide and session record; Operations runbook; Monitoring and alert guide; Deployment and rollback guide; and Support contacts and escalation path. Remove comparison, pilot, owner, separate confirmation, nested accordions, connection readiness, and the `openConfirm`/custom `gate-approve` modal path.

- [ ] **Step 4: Implement direct release transition**

  Configure the shared gate bar's `afterApprove` to start `golive.release`; replace readiness content with the compact release loader while it runs, disable repeated approval, and navigate to `operations.html?view=connections` when complete so monitoring setup is the first live-system action.

- [ ] **Step 5: Run Go Live behavior tests to verify GREEN**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js dev/lifecycle-regression.test.js`

  Expected: PASS with no modal, no removed cards, six readable rows, per-system persistence, and no horizontal overflow at 390px.

- [ ] **Step 6: Commit**

  ```bash
  git add assets/js/pages/go-live.js assets/css/pages/go-live.css assets/js/data/golive.js dev/final-lifecycle-simplification.test.js dev/inline-artifact-approval.test.js dev/lifecycle-regression.test.js
  git commit -m "feat: simplify go live readiness"
  ```

### Task 6: Shared Approval Guard, Demo Tour, Documentation, and Full QA

**Files:**
- Modify: `assets/js/components.js:1500-1620`
- Modify: `assets/js/pages/context.js`
- Modify: `assets/js/pages/requirements.js`
- Modify: `assets/js/pages/data.js`
- Modify: `assets/js/pages/design.js`
- Modify: `assets/js/pages/plan.js`
- Modify: `assets/js/pages/build.js`
- Modify: `assets/js/pages/test.js`
- Modify: `assets/js/pages/uat.js`
- Modify: `assets/js/pages/go-live.js`
- Modify: `assets/js/data/tour-steps.js:390-480`
- Modify: `assets/js/data/coach.js:100-135`
- Modify: `docs/CONTRACT.md:100-210`
- Modify: `assets/js/load.js`
- Modify: root `*.html` cache revision references
- Modify: `dev/final-lifecycle-simplification.test.js`
- Modify: affected existing `dev/*.test.js`

**Interfaces:**
- Consumes: Existing `ui.gateBar`, `ui.approveGate`, page `afterApprove` hooks, lifecycle audit/history, and all stage jobs.
- Produces: `ui.withApprovalLock(ctx, gateKey, action) -> Promise`, keyed by `sys.id + ':' + gateKey`; repeated calls return the same promise and cannot write a second decision. Both `ui.approveGate` and custom artifact approval actions use it.
- Produces: Updated full demo route sequence containing only Testing, Evidence Report, User testing, Go Live readiness, and Monitoring for the final lifecycle.

- [ ] **Step 1: Write failing cross-stage direct-approval tests**

  Add a table-driven browser test covering Context Package → `requirements.generate`, Requirements → `data.prepare`, Data → `design.architecture` + `design.prototype`, Design → `plan.planning` + `plan.testdesign`, Plan → Coding, Code changes → `test.run`, Evidence → `uat.deploy`, UAT → `golive.prepare`, and Go Live → `golive.release`. For each writable stage, assert no dialog, one audit/history entry after a double click, a busy/disabled action or loader, and the expected next job or page; after revisiting the approved artifact, assert View approval record is available. Assert Request changes remains available before approval, and the same decision controls are disabled with state unchanged in preview mode.

- [ ] **Step 2: Run focused approval and tour tests to verify RED**

  Run: `node --test dev/final-lifecycle-simplification.test.js dev/demo-review.test.js dev/inline-artifact-approval.test.js`

  Expected: FAIL where page-local approval handlers bypass the shared guard or old tour steps reference removed views.

- [ ] **Step 3: Add the shared in-flight guard and normalize page transitions**

  Add `ui.withApprovalLock`, call it from `approveFlow(ctx, key)`, expose busy state through gate-bar markup, and clear the guard only after success/failure settles. Wrap the Context, Data, Design, Plan, Code, Test, UAT, and Go Live custom approval actions with the same helper; remove duplicate page-level `gate-approve` overrides where the gate bar callback suffices and keep only stage-specific job starts and navigation.

- [ ] **Step 4: Update the demo tour, coach content, route contract, and cache revision**

  Remove tour/coach references to Test Results, Test Issues, UAT Release, UAT Issues, and the Go Live confirmation dialog. Update `docs/CONTRACT.md` with surviving views, new case/document state, and direct transitions. Bump the single cache revision in `assets/js/load.js` and every root HTML entry so a hard refresh loads the new UI consistently.

- [ ] **Step 5: Run static checks and the entire regression suite to verify GREEN**

  Run: `node dev/check.js`

  Expected: `0 error(s), 0 warning(s)`.

  Run: `node --test dev/*.test.js`

  Expected: all tests PASS with no browser console errors.

- [ ] **Step 6: Perform visual QA at desktop and mobile widths**

  Use `dev/smoke.js` screenshots for Test running/completed, Evidence Report, UAT partially completed/ready, Go Live partially ready/ready/releasing, and Monitoring connections at 1440px and 390px. Confirm no overlap, clipped text, horizontal scrolling, blank legacy route, modal, or duplicated decision control.

- [ ] **Step 7: Commit**

  ```bash
  git add assets/js/components.js assets/js/pages/context.js assets/js/pages/requirements.js assets/js/pages/data.js assets/js/pages/design.js assets/js/pages/plan.js assets/js/pages/build.js assets/js/pages/test.js assets/js/pages/uat.js assets/js/pages/go-live.js assets/js/data/tour-steps.js assets/js/data/coach.js assets/js/load.js docs/CONTRACT.md dev/final-lifecycle-simplification.test.js dev/demo-review.test.js dev/inline-artifact-approval.test.js dev/lifecycle-regression.test.js dev/lifecycle-substeps.test.js approvals.html build.html change.html context.html data.html design.html go-live.html index.html new-system.html operations.html plan.html prototype.html requirements.html system.html systems.html test.html uat.html workspace.html
  git commit -m "chore: align final lifecycle demo"
  ```
