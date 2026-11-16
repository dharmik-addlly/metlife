# Page 09 - Repository baseline review

Status: **complete - implemented and independently verified**. Approval recorded 16 November 2026: the user said **"proceed"** for P09-01-P09-07 and the explicit scoped shared dependencies. Reviewed 16 November 2026 by GPT-6 Astra after Page08 completed independent verification. GPT-6 Sol implements; GPT-6 Astra independently verifies.

## Screen and boundary

This is the **repository-baseline side sheet**, not a new HTML page. Open an approved Context package, choose **Review repository baseline**, then **Review and verify** on the compact baseline card. Parent route: `context.html?sys=<saved-project-id>&view=package`; the card anchor is `#p-context-baseline`. Scope covers the sheet, its compact entry/status, local baseline evidence and its verification/continuation action. The shared sheet also opens from the project overview; that caller receives the same sheet behavior, without an overview-body rewrite.

Requirements content, its separate legacy baseline renderer, later generation/review pages, global roles and the lifecycle sequence are not being reviewed here. The narrow repository-baseline approval guard described below must protect all callers; an older caller cannot silently bypass current evidence. Its UI body will be reviewed at its own gate.

The platform remains market-agnostic **AIAE Lead Management**. Japan is a normal depicted project, without "example" branding. Local connection/evidence actions remain truthful about the prototype's behavior.

## Master evidence and interpretation

Source: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.

- **TDD-NEW, page 106, line 8395:** the Code service manages the repository baseline, permitted files and change plan. The API checks current project/version access; workflow uses correct source versions and pauses when information is missing.
- **TDD-CODE-CONTRACT, page 132, line 8411:** each plan/review identifies the exact repository baseline and POC build. The preparation step records the approved request, repository, **base commit**, permitted files and required checks; selected review considers the exact saved plan; changed inputs require a current decision. Actual results and unresolved findings remain visible, and resume rechecks versions and permissions.
- **SAD-METLIFE-SETUP, page 90, line 8344:** repository owners grant access and working repository/tool checks are development dependencies. This does not say a browser-only connection flag proves access.

These requirements support a factual identified baseline, recorded evidence and current named decisions. They do **not** mandate this prototype's exact four-row checklist or a universal two-person gate before Requirements. We preserve that existing project workflow, including both configured reviewer roles, and make its behavior truthful. Detailed permitted-file change planning remains later work; this review does not add a code-planning screen or execute Git/network commands.

## What already matches

- The approved Context package exposes a compact baseline card and a reusable side sheet.
- Repository identity, main/working branch, configured review roles and a connection path already exist.
- The shared gate records individual signoffs and keeps its status awaiting when another required role has not signed.
- Request review/changes, a verified record, and a Requirements continuation already exist as intended controls.
- Desktop 1440 x 900 and mobile 390 x 844 render without horizontal document overflow. Preserve the side-sheet design, keyboard close, scrolling and existing saved repository settings.

## Confirmed gaps

1. **Configuration is shown as verified evidence.** `baselineChecks` treats `repo.status === connected` as confirmed read access. The connection button only changes local fields, yet shows "Read access recorded". Missing `mainProtected` passes because the expression is `!== false`. A working-branch string is configuration, not a completed remote check.
2. **The owner row describes the wrong evidence.** "Component owners listed" is a concatenation of project role assignments; no component/path ownership record is inspected. Reviewer labels can fall back to workspace defaults even when a project selection is missing.
3. **The baseline lacks an exact reference and evidence record.** The saved record contains branch, protection boolean and working revision, but no base commit/reference, per-check evidence, current input snapshot or full signoff record. Unknown metadata is not distinguished from verified state.
4. **A partial signoff falsely completes the screen.** Browser-confirmed: Aiko's first signoff leaves `repoBaseline.status = awaiting` with only `prReviewer` signed. Nevertheless the callback writes `repo.baseline.verifiedAt`, sets `verifiedBy: null`, displays completion and navigates to `requirements.html?...&view=review`. The Technical Lead has not signed.
5. **No local exact-baseline stale check.** The sheet does not bind its approval to a saved repository/evidence snapshot and current Context approval. The statement that repository changes reopen verification is not implemented by this drawer's stored record.

Source locations: `assets/js/components.js:1734`-`:1799` (reviewers/checks/body/callback), `:1805`-`:1837` (status/sheet/connect), `:1607`-`:1637` (shared approval callback runs after partial signoff); `assets/js/pages/context.js:124`-`:140` (compact card); `assets/js/core.js:199` (existing `prReviewer` and `techLead` gate roles); `assets/js/data/tour-steps.js:193` (T22C). Line references describe the reviewed baseline.

## Proposed changes for approval

| ID | Concrete change | Preserve / scope |
|---|---|---|
| P09-01 | Use **Repository baseline** with subtitle **Record the repository reference, check evidence and required reviews.** Replace the legacy "01c" badge with **Repository review**. Separate connection configuration from verification; label the existing local connection action **Use sample connection** and explain concisely that it records local state, without claiming a remote access test. | Preserve connected/disconnected paths and existing repository values. No real Git/network integration or credential collection. |
| P09-02 | Add a small **Baseline details** editor with Save/Cancel for the repository identity, main branch, working branch and exact base commit/reference. Prefill only recorded values. Unknown values show **Not recorded**. An explicitly recorded **New repository - no commit yet** baseline is supported; it must not masquerade as an existing commit. Save a project-local version and actual actor/time. | The exact repository/reference is required before verification. No invented hash, no automatic filename/version inference, and no file-tree or change-plan editor. Existing repository configuration is preserved; intended edits update its corresponding fields through the normal local store. |
| P09-03 | Turn the checklist into recorded review evidence: **Read access**, **Working branch**, **Main-branch protection**, and **Configured reviewers**. Show **Pending / Passed / Failed** with the recorded evidence/reference or note, reviewer and time. Missing protection/access is Pending. Let the user record/update local evidence; Passed requires supporting text, and failed/pending checks prevent final verification. Rename the misleading component-owner row instead of inventing a component registry. | Clearly distinguish a human-recorded local review from an executed tool check. Reviewer rows use actual project assignments; missing/unknown people stay unassigned. Retain existing role IDs and settings. |
| P09-04 | Record each configured `prReviewer` and `techLead` signoff only from its actual selected actor, against the exact current baseline version and approved Context input. First signoff shows **Waiting for [remaining reviewer]**. Request review is not approval. Reject missing/unauthorized actors, stale versions, failed checks and duplicate submissions in the handler, not just the UI. | Preserve the existing two required role slots; one person may fill both if explicitly configured, with each role decision recorded. No persona shortcut or inferred workspace assignment. No new global role. |
| P09-05 | Keep immutable verified baseline snapshots and their evidence/signoffs. Editing details/evidence or detecting a changed repository/Context basis creates a pending current version and requires current review, while older verified records remain readable. Legacy records show only what was actually stored and do not invent historical evidence. | Recheck current state at save/signoff/resume. Preserve Page08 package versions and approvals. No automatic changes to package content or downstream generation. |
| P09-06 | Only after **both** current valid signoffs mark the baseline verified. Replace unconditional partial-signoff navigation with an explicit **Continue to Requirements** action available after final verification. Preserve Request changes and the existing destination. Never create `verifiedBy: null` completion records or start Requirements generation from this sheet. | Fix the repository-baseline callback/action locally; do not change generic approval completion for unrelated gates or implement Requirements content. |
| P09-07 | Provide truthful pending/disconnected/failed/verified and nonmutating simulated loading/error/empty states with Retry/Return. Update **T22C only** to Japan and the actual evidence/named-review flow. Preserve phone-width layout, keyboard focus/close, source/record links and scrolling. | No other tour rewrite, global shell redesign or unrelated page changes. |

## Explicit shared implementation boundary

Likely files: the repository-baseline block/actions in `assets/js/components.js`, its existing scoped styles, the compact baseline block in `assets/js/pages/context.js`, T22C in `assets/js/data/tour-steps.js`, and focused checker/test expectations. Baseline details, versions, evidence and signoff snapshots can live under the existing project's `repo` data without a generic framework.

A **repoBaseline-only** current-evidence/version/actor guard in the shared approval/model path is authorized by this proposal if needed to prevent direct or older callers bypassing the same checks. It must preserve other gates, roles and default version semantics. The sheet's completion callback must inspect the actual final result; shared generic callbacks are not globally rewritten. Existing callers of the shared baseline sheet inherit this behavior. The separate Requirements renderer and project-overview body remain outside implementation; no claim is made that their full UI has been reviewed.

The compact Context continuation must use a current verified baseline, not a stale status string. Any minimal shared predicate needed to ensure stale baseline evidence cannot unlock its existing next-step action is part of this boundary. Do not rewrite the global lifecycle or later stage bodies.

## Rendered baseline evidence

[Independent Edge/CDP runner](evidence/page-09/review-baseline.cjs), [result](evidence/page-09/baseline/results.json), [captured checks/partial decision](evidence/page-09/baseline/captures.json), [desktop sheet](evidence/page-09/baseline/desktop.png), [mobile sheet](evidence/page-09/baseline/mobile.png).

One bounded grouped review in isolated browser storage inspected desktop/mobile, missing protection, the actual local connection action and first named signoff. It confirmed `awaiting` plus one signoff, an incorrectly written verified record with null reviewer, and onward URL navigation. The Requirements body was not inspected. No runtime errors or external requests were observed. The harness restores a previously recorded valid Page08 approval for this baseline fixture; it does not modify the user's project data.

## Approval gate and required verification

- User approval: **received**, 16 November 2026, for P09-01-P09-07 and the explicitly scoped shared dependencies.
- Implementation: **complete** by GPT-6 Sol; independent source/browser verification **passed** by GPT-6 Astra on 16 November 2026.
- Verification: **passed**. Check actual metadata/evidence Save/Cancel/reload and validation; unknown versus failed checks; exact base identity and explicit new-repository case; two named signoffs/partial waiting/final continuation; unauthorized/missing/stale/double-click rejection; historical records and project isolation; direct/shared entry guards; simulated-state retry without mutation; desktop/mobile/keyboard; Page08 package history and unrelated gates preserved.
- Completion handoff will include a concrete tested parent browser route and the exact click path to the sheet. There is no separate baseline HTML route.
- Next page may be reviewed only after this screen passes. Page09 implementation is authorized; downstream implementation requires its own approval.


## Completion - 16 November 2026

P09-01-P09-07 are implemented. Six prototype files changed from the captured Page08 baseline: `assets/js/components.js`, `assets/js/model.js`, `assets/js/pages/context.js`, `assets/js/data/tour-steps.js`, `assets/css/components.css`, and `dev/check.js`.

The sheet now records exact baseline details, explicit new-repository/no-commit state, human-recorded evidence and actual named decisions. Connection configuration never automatically passes evidence. The first role signoff remains waiting; only both current decisions verify the baseline and enable explicit continuation. A person assigned both roles must make two distinct role decisions. Stale save/signoff/continuation paths reject current mismatches, while verified history and the Context package remain intact. Historical baseline views are read-only and legacy records show only recorded fields.

Independent Edge/CDP acceptance: **15 functional groups passed**, plus no runtime errors or external requests (16 entries in [results](evidence/page-09/verified/results.json)). The [reusable runner](evidence/page-09/verify-baseline.cjs) uses isolated browser storage and retains passing groups when checking localized corrections. It verifies initial/sample state; details Cancel/validation/Save/reload; evidence Pending/Failed/Passed and actor/time; review request/unauthorized/missing reviewers; two named signoffs/double click/no partial completion; stale details and changed Context; explicit new repository/same-person roles/project isolation; concurrent evidence saves; loading/error/empty Retry; mobile keyboard/native sheet; shared old callback failure/partial protection; other-gate default version behavior; stale Context footer; protected source boundaries; exact preview route; and no-op Save preserving an already verified new repository.

Source review and acceptance corrected stale edit capture, baseline-only waiting-list/callback behavior, and the Context package footer's raw-status continuation check. The old shared callback now cannot run completion on a failed or partial repository-baseline result. Unrelated gate callbacks and default version semantics remain unchanged. Current baseline checks are local records, not executed Git or remote-access tests.

Protected Page06/07/08 data and Context content compare unchanged outside the approved compact baseline block and its continuation predicate. Shared conversation code, role definitions, workspace data, wizard, Requirements body and project-overview body are unchanged. Only T22C changed in the tour. No React frontend files were edited.

Desktop **1440 x 900** and mobile **390 x 844** have no horizontal document overflow. Evidence: [initial sheet](evidence/page-09/verified/initial-desktop.png), [failed evidence](evidence/page-09/verified/failed-evidence.png), [partial signoff](evidence/page-09/verified/partial-signoff.png), [verified record](evidence/page-09/verified/verified-baseline.png), [stored exact record](evidence/page-09/verified/verified-record.json), [historical record](evidence/page-09/verified/historical-baseline.png), [mobile sheet](evidence/page-09/verified/mobile-sheet.png), [mobile editor](evidence/page-09/verified/mobile-editor.png).

The existing focused questionnaire suite passed **3/3** using the documented invocation-only Edge workaround: [test evidence](evidence/page-09/focused-test-edge.md). Changed JavaScript syntax checks passed; static checker **0 errors / 0 warnings**; `git diff --check` passed.

### Browser route and click path

Tested read-only preview under the prototype base:

`metlife-lead-nurture-aiae/context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=package&at=context.approved&u=1`

Choose **Review repository baseline**, then **Review and verify**. This opens the baseline side sheet; there is no separate baseline HTML page. [Route evidence](evidence/page-09/verified/browser-route.json), [sheet screenshot](evidence/page-09/verified/browser-route-sheet.png).

The checkpoint preview does not create editable user data or grant a current baseline verification. For editing, open an approved Context package in normal saved-project storage, without `at`, and use the same click path. The tested editable fixture was `context.html?sys=newsletter-subscriber-nurture-with-consultation-handoff&view=package`; that isolated acceptance project is not injected into the user's browser.

Scope limits: local human-entered evidence does not prove a remote Git/access check. The shared baseline guard protects older callers, but their separate UI bodies remain pending review. In particular the Requirements body was not implemented here; only the explicit continuation destination was checked. The next approval review is the Requirements entry page.
