# Page 11 - Test and UAT cases

Status: **complete - independently verified**. User approval recorded 16 November 2026 (Asia/Calcutta): **"approved"** for both Page11 and Page12 plans and their shared dependencies. Reviewed 16 November 2026. GPT-6 Sol gathered isolated read-only evidence in parallel; GPT-6 Astra inspected the source, master requirements and evidence, and reconciled this plan with completed Page10. Page11 implementation is authorized.

## Route and boundary

`requirements.html?sys=<saved-project-id>&view=cases`: requirement tiles, case detail, draft UAT sheet, draft/review/history states, named approval and immediate **Continue to Data sources**. Requirements review, Data mapping/flow/ER, Design and execution/UAT result screens are outside this page.

The existing approved Requirements gate remains Business Owner + Technical Lead. The separate Cases gate remains its existing **QA Lead + Business Owner**. Preserve both; do not infer QA approval from a Requirements decision.

## Authoritative evidence

Master: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.

- BRD Japan reference, **page 14, line 7721**: retain original IDs, expected outcomes and approved fixtures for all 58 original Japan UAT cases, with applicability and reasons for exclusions. This is the Japan project's supplied comparison pack, not a universal platform case count.
- TDD-AGENT-MAP, **page 107, line 8395**: versioned Requirements/expected cases and named review of exact saved outputs.
- TDD input/output contract, **page 109, line 8395**: expected cases retain case ID, requirement IDs, test-data version, preconditions, inputs, expected result and mandatory flag; expected results are controlled independently of repair. Changed content/permission invalidates dependent material.
- TDD coding flow, **page 133, line 8411**, and agent authority **page 206**: a repair cannot change expected results to make code pass; missing/failed required checks stop affected work.

## Confirmed baseline and retained behavior

Readable requirement tiles, case-type labels, detail steps/results, a draft UAT sheet, source/navigation links and responsive layouts already work. Keep them. The sheet correctly says it has not executed UAT.

The isolated desktop/mobile audit displayed **8 requirements / 24 reference scenarios / 168 generated cases**; those numbers arise from expanding each scenario into seven generic types. They do not establish coverage of the original 58-case pack. The selected Aiko user was incorrectly allowed the configured Daichi QA Lead role by the generic demo-actor allowance. No QA signoff was submitted in that read-only audit.

Current source confirms:

- `assets/js/data/requirements.js:683` stores case flags and the new Page10 current-input marker, but `:690` still derives lock from gate status plus a boolean. `:714` resolves case groups from mutable reference content; no immutable expected-result set exists.
- `assets/js/pages/requirements.js:949`-`:980` derives readiness and four green checks from draft/status flags, uses the generic gate bar and redirects automatically after final approval. `:981` renders the separate Cases screen. Case details lack a controlled draft expected-result edit/version workflow.
- Page10 changed only the review teaser/input marker. Astra's [source comparison](evidence/page-10/verified/source-boundary.json) proves the Cases renderer and mount remain unchanged, and differential capability checks prove the testCases gate did not inherit the Requirements-only actor fix.

Evidence: [parallel audit](evidence/page-11-cases-parallel/findings.md), [captured state](evidence/page-11-cases-parallel/captures.json), [desktop](evidence/page-11-cases-parallel/desktop.png), [mobile](evidence/page-11-cases-parallel/mobile.png), [detail](evidence/page-11-cases-parallel/case-detail.png). Captures precede Page10; unchanged body/guard evidence was independently reconciled afterward. No repeated full audit was needed.

## Proposed changes

| ID | Exact change | Preserve / limit |
|---|---|---|
| P11-01 | Use **Test and UAT cases** with **Review case inputs and expected results before the named reviewers approve this version.** Distinguish generated draft cases, actual supplied UAT references and execution evidence. Replace blanket green checks with actual current readiness. | Keep tiles, case types, counts and draft-not-executed disclosure. Do not label Japan as an example or claim all 58 supplied cases were read. |
| P11-02 | Save project-local immutable case-set versions, bound to exact Requirements content/approval/input basis. Retain each case's ID, requirement links, preconditions, inputs, expected result, mandatory/applicability status, actual test-data/source reference and unknowns. Keep reference proposals explicit until reviewed. | Use completed Page10 snapshots. No invented fixtures, source versions, original UAT IDs or pass results. Preserve existing IDs and reference content. |
| P11-03 | Add a compact draft case editor and Save/Cancel/Compare, plus version selection. Human corrections create a new draft with actor/time; older and approved sets are read-only. Missing required expected input/result or applicability reasoning creates a visible hold with owner/action. Reject stale/wrong-project saves. | Changes affect only cases, never rewrite approved Requirements. Controlled revision is explicit; agents/repair cannot edit a locked expected-result snapshot. |
| P11-04 | Record per-case review and actual links to supplied UAT references where known. Show unmapped/unavailable supplied-pack coverage honestly; original IDs/exclusion reasons remain recorded where provided. Draft-sheet rows resolve the selected case snapshot, not later mutable library values. | No execution or new file-parser/export framework. A generated draft sheet remains unexecuted. Do not manufacture 58 records merely to satisfy the count. |
| P11-05 | Enforce configured **QA Lead + Business Owner** against the exact current case-set/Requirements basis. Request review is not approval. First signoff waits; same-person dual assignment requires separate decisions. Reject unknown/unauthorized/missing/stale/double submissions in the model/action path. Only final approval locks the exact set. | A testCases-only guard and snapshot record; preserve other gates, roles and their defaults. No forced persona or automatic all-reviewed shortcut. |
| P11-06 | Guard mount/retry/job completion and final continuation against changed Requirements, unsafe inputs and stale versions. Preserve older drafts/locks for reading; refresh explicitly into a new draft without overwriting human edits. Replace automatic redirect with **Continue to Data sources** after valid final approval. | Keep permissible draft preparation before Requirements approval, but no case lock or downstream release until current Requirements approval. Data-page bodies are deferred. |
| P11-07 | Verify nonmutating simulated states/retry, failed/stale preparation, keyboard/mobile detail/editor/version views, deep links and draft-sheet history. Update only this screen's tour steps and copy metadata where actually referenced. | No redesign of the general drawer, Requirements review or later workflow pages. |

## Shared dependency and scheduling

Likely files: cases-only portions of `pages/requirements.js` and its CSS, case helpers/jobs in `data/requirements.js`, a **testCases-only** model guard, referenced Cases tour steps. The immediate Data entry may consume a small shared current-case-approval predicate so a direct URL cannot bypass a stale lock; **no Data body changes** belong to Page11.

One worker owns `pages/requirements.js`/`data/requirements.js`; one designated writer owns `model.js` and shared predicates. Page12 has also been approved and can be developed in disjoint Data files against that agreed predicate, but final Data release verification waits for Page11's stable contract. Shared integration and Astra's final per-page/combined verification remain serial.

## Approval and verification gate

User approval: **received**, 16 November 2026. Implementation: **complete**. Final acceptance: **passed independent Astra verification**.

After approval: validate edit/cancel/reload/version history and stale saves; original IDs/actual references/unknowns; exact expected-result lock and separate draft; real QA/Business actors, partial/final/same-person/missing/unauthorized/double; direct/job/next-step stale guards; project isolation, states/mobile/keyboard and protected Requirements/Context/baseline behavior. Completion will provide an exact tested route and its editable/read-only status.


## Completed implementation and independent acceptance - 16 November 2026

Implemented P11-01 through P11-07. Case sets now retain immutable content/input snapshots, controlled expected-result edits and history, separate individual review records, and exact QA Lead/Business Owner decisions. Explicit refresh retains human expected results; current upstream changes hold release while older approvals remain readable. Legacy tour proposals are explicitly read-only and do not count as current approval.

Seven Cases-specific functional groups passed: safe preapproval draft preparation and held inputs; real job/snapshot preservation; named model decisions; UI Save/Cancel/reload/Compare/history/concurrent edits; actual individual and named UI reviews; locked expected-result/job protection and same-person separate roles; actual renewed Requirements approval plus explicit refresh/Cancel preserving corrections. Three shared groups cover mobile/keyboard/states, exact routes, and source/shared-gate boundaries.

Tested browser route: `metlife-lead-nurture-aiae/requirements.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=cases&at=requirements.approved&u=1`. This is a read-only tour of reference proposals with unknown legacy basis. For editable functionality, open a saved project with current approved Requirements, then **Requirements > Test cases**. The isolated verified editable project used `requirements.html?sys=newsletter-subscriber-nurture-with-consultation-handoff&view=cases`; that QA project is not installed into user storage.

Limits: original 58-case UAT pack has not been ingested or executed; generated proposals and local UAT references are labeled honestly. All passing results here are prototype interaction checks, not business UAT execution.

Combined acceptance: **19 functional browser groups passed**, plus no runtime errors or external requests. Desktop 1440 x 900 and mobile 390 x 844 checked; dialogs retain keyboard focus and Escape, with no horizontal document overflow. The real native file picker was driven through Edge CDP using a trusted user gesture. Earlier passing groups were retained across targeted corrections; the runner checkpoints the isolated fixture. **3/3 focused Context clarification regressions passed** using the documented disposable Edge launcher override. JavaScript syntax checks and `git diff --check` passed; static checker: **0 errors, 0 warnings**.

Nine implementation files changed across both pages: Cases page/data/CSS, Sources page/data/CSS, testCases-only `model.js`, T30 tour steps and the static checker vocabulary. Core, shell, general drawer/components and Context sources are unchanged from this pair's baseline. Requirements review data/render spans and Data mapping/flow/model renderers match pre-change source. Differential checks preserve unrelated gates' approval capabilities.

Evidence: [independent runner](evidence/pages-11-12/verify-cases-sources.cjs), [accepted checks](evidence/pages-11-12/verified/results.json), [source boundaries](evidence/pages-11-12/verified/source-boundary.json), [exact route captures](evidence/pages-11-12/verified/tested-routes.json). Field mapping remains a separate unapproved page review.


## Cases tour targets and review presentation correction — 16 November 2026

The user reported the missing spotlight on the expected-results step and the raw review panel in the same read-only preview. The legacy reference branch rendered proposal tiles and generic current-case prerequisites, but omitted `cases-lock` and `uat-draft`. A focused browser regression reproduced both missing targets before the fix.

Cases-only presentation now provides meaningful reference sections for expected-result protection (`cases-lock`), the QA Lead/Business Owner review (`cases-decision`), and UAT planning (`uat-draft`). The preview retains no saved case version, approval or locked result. Tour copy explains the saved-work behavior rather than asserting the reference preview is approved. Step IDs, routes, highlight keys and order remain intact.

Actual saved review panels now use styled reviewer cards, clear statuses and collapsed review-item details rather than raw bullets. Named reviewers, sign-off conditions and action handlers are unchanged. A single visible lock-target wrapper covers all saved lock messages, including invalidated and changes-requested banners. Reference tiles have compact requirement labels. Reference-only mobile spacing keeps the review introduction and both role cards clear of the tour panel; no global tour-engine changes were required.

Verification:

- New retained `dev/cases-tour.test.js` passes for **T30A, T30B, T30C and T30D**: the exact target exists, spotlight is visible, no missing-target notice appears, and no case version/approval/approved-lock state is fabricated.
- Eight isolated saved-case checks passed: real unapproved draft, collapsed review reasons, two reviewer cards, one visible lock target and no fake approved lock in both invalidated/changes-requested states, plus clean runtime/external-request checks. The fixture began with a real recorded Version5 approval and opened a controlled Version6 draft using the existing action.
- Desktop1440×900 and mobile390×844 have no horizontal document overflow or runtime errors. A separate visual review passed; the mobile tour/review-heading overlap was resolved with a reference-only spacing adjustment.
- Three existing Context browser regressions, JavaScript syntax, static checking (zero errors/warnings), and whitespace checks passed.
- Mutation/action/form code and the requirements/case model were preserved. The pre-existing staging area was unchanged; all new code, regression-test and progress-note edits remain unstaged for user review.

Run the focused regression from the prototype directory with `node --test dev/cases-tour.test.js` (existing supported Chrome/Edge launcher required). Reproduce the reported step with `requirements.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=cases&at=data.sources&tourId=T30C&demo=1&u=1&coach=0`. The named-review step uses `tourId=T30B&at=requirements.approved`; UAT planning uses `tourId=T30D&at=data.sources`.

No screenshots, browser fixtures, verification scripts/results or logs are retained in the repository. Temporary browser material was cleaned up; only the focused regression test and this summary remain. This UI/tour correction does not certify executed UAT or formal MetLife acceptance.
