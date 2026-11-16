# Page 10 - Requirements review

Status: **complete - implemented and independently verified**. Approval recorded 16 November 2026: the user said **"approved"** for P10-01-P10-08 and the explicit shared dependencies. Reviewed 16 November 2026 by GPT-6 Astra after Page09 passed 15 independent functional browser groups and 3 focused regression tests. GPT-6 Sol implements; GPT-6 Astra independently verifies.

## Route and scope

**`requirements.html?sys=<saved-project-id>&view=review`**: the Requirements landing/document screen, generation/loading states, requirement cards, local edits and comparisons, ambiguity decisions, source/owner traceability, version review and its immediate approval/next-step action.

The separate **`view=cases`** screen, test-case/expected-result editors and QA approval, Data/Design/Plan bodies, general conversation drawer, role definitions and global lifecycle sequence remain deferred. Existing links to cases remain functional; a current-version readiness marker may be maintained by the explicitly scoped dependency below, without implementing that screen.

AIAE Lead Management remains market-agnostic. Japan is the depicted project, without "example" branding. Reference fixtures, human decisions and local simulated processing must be distinguished accurately.

## Master evidence

Source: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.

- **PRD-01, page 29, line 8258:** retain each answer's source, owner and unknowns; each requirement links to its source and owner. Reviewed gaps link to a resulting requirement or recorded hold. Context reconfiguration rejects invalid/stale input without overwriting prior versions or another project. Projects retain saved versions independently.
- **TDD-AGENT-MAP, page 107, line 8395:** Requirements takes confirmed Context and produces **versioned requirements, business rules, expected cases and selected POC capabilities**. Required confirmations must be recorded and each required behaviour has a clear expected result. Business answers resolve missing rules; agents cannot invent approval. Required named reviewers approve the exact output version.
- **TDD-NEW, page 106, line 8395:** check current project/version access, use correct input versions, display actual results and pause affected work for missing information.
- **TDD-CODE-CONTRACT, page 132, line 8411:** identify the repository baseline, retain human edits, and require a current decision after input changes. This supports the inherited current-baseline dependency; it does not prescribe a new universal Requirements-stage approval sequence.
- **MASTER-responsibility-overview, page 5, line 7684:** improvement uses uploaded non-production outcome/test evidence and approved recommendations, not production monitoring. Preserve compatible change-request links and label their recorded origin truthfully.

The existing Requirements gate uses **Business Owner + Technical Lead** (`core.js:201`). Preserve both configured role slots; do not simplify it to one Business Owner or invent a different role. The separate cases gate is not part of this approval.

## What already matches

- Eight current Japan reference requirements have readable IDs, business rules, expected acceptance checks, priority/type, exclusions, source chips, dependencies and ambiguity prompts.
- Individual review, Undo, Suggest a change, Save/Cancel, before/after comparison, Duplicate, Remove/Undo, rewrite preview and correction/scope-change routes are useful working interactions.
- Supporting non-functional requirements, measures and assumptions, source document previews, and draft test-coverage links already exist.
- A two-role gate and immediate test-case destination exist. Preserve them while correcting actor/version enforcement.
- Desktop 1440 x 900 and mobile 390 x 844 have no horizontal document overflow. Keep the document/card design and responsive single-column reading flow.

## Confirmed findings

1. **Duplicate obsolete baseline verifier.** This page retains its own old connection/verification panel and trusts `repoBaseline.status`. It repeats false access/protection defaults and the callback replaced on Page09. Reuse the corrected shared sheet/predicate instead of implementing another verifier.
2. **Stale baseline is not surfaced at release.** Browser-confirmed: after changing the repository reference, `ui.baselineVerified(sys)` is false but all eight cards still appear without an explicit stale-input hold. Reading or editing an old draft is not itself a defect; generation and approval must not present it as current.
3. **Generation lacks a saved input basis.** The generation job calls `ensure`, which builds from the regional content library. It records no actual approved Context Package version, baseline version or per-requirement source ownership. Static references must not imply the current edited Context was read or all source inputs support every requirement.
4. **No immutable requirements history.** A saved requirement edit persists, but `requirements.version` remains 1 and the slice has only `version, items, questions, revision, nextId`. A single `revisedFrom` comparison is not independently reopenable version history. The toast explicitly says Version 1.
5. **Review and required-answer provenance is incomplete.** Individual review stores status without actor/time; questions can be marked skipped and are counted resolved. Required ambiguities need an actual recorded answer or a visible blocking hold, not an inferred/default decision. Per-requirement owner is absent.
6. **Wrong actor can sign a required role.** Browser-confirmed after normal local draft dependencies completed: selected Data Owner Kenji (`p-kenji`) recorded the Business Owner signoff even though Aiko (`u-aiko`) is assigned. The repository basis was also stale. The gate remained awaiting Technical Lead, but the first role decision was already false.
7. **Copy and origin labels are stale.** The page says Stage 2 of 12; T28-T30 use India/Priya, fixed counts and an immediate architecture story. Scope/source/linked-change claims must reflect current project records and actual local template behavior.

Source: `assets/js/pages/requirements.js:25`-`:42` (access/generation), `:230`-`:299` (cards/editor), `:399`-`:459` (old baseline), `:463`-`:489` (gate), `:492`-`:528` (traceability/linked changes), `:531`-`:646` (render/mount), `:686` onward (review/edit actions), `:830` onward (save); `assets/js/data/requirements.js:413`-`:444` (counts/build), `:453`-`:509` (answers/skip), `:685`-`:752` (generation/revision); `assets/js/model.js` existing generic demo-actor allowance; `assets/js/data/tour-steps.js:263`-`:284` (T28-T30). References describe the reviewed baseline.

## Proposed changes for approval

| ID | Concrete change | Preserve / boundary |
|---|---|---|
| P10-01 | Keep **Review requirements**; use caption **Requirements - Review and approval** and subtitle **Review the business rules, expected results, source evidence and required decisions.** Show actual draft/current/stale/approved version status. Derive scope/goal/channel/handoff summary from recorded approved Context inputs where available; missing or reference-only information is explicitly marked. Rename the linked section **Requirements from approved change requests**, with origin/status taken from its records and no live-monitoring implication. | Preserve market-neutral platform naming, other-market content, card layout and change links. Do not equate the Japan reference library with every project's confirmed rules. |
| P10-02 | Replace the duplicate baseline panel/connect/verify actions with a compact prerequisite explanation and **Review repository baseline** opening Page09's shared sheet. Use current Context approval and `baselineVerified` for generation, retry/completion and release checks. Show existing stale drafts with a clear hold; allow useful local review/correction without claiming their basis is current. Add an explicit **Refresh from current inputs** flow with a change preview and a new draft version when upstream inputs change. | No second verifier or silent overwrite. Current safe source inputs and existing held-source distinctions remain authoritative. A mid-job hold/change cannot create a releasable current draft. Keep previous versions readable. |
| P10-03 | Record a requirements input snapshot: actual approved Context Package version, current baseline version, source metadata and relevant questionnaire/correction/gap references. Retain source links per requirement and add an editable **Requirement owner** plus factual source/reference selection from those inputs. Unknown owner/source stays Not recorded and requires an explicit resolution/hold before release. Carry actual recorded rule/answer mappings where defined; reference-template proposals remain clearly draft until confirmed. | No invented extraction, source version, owner or claim that every input supports every requirement. No external AI integration required. Preserve existing requirement IDs, acceptance checks, dependencies and compatible reference content. |
| P10-04 | Add saved **Requirements version** selection and immutable content snapshots with actor/time/basis. Save, Duplicate, Remove/Undo, accepted answers and local revision results create the appropriate current content version; review/signoff records bind that version. Older/approved snapshots remain read-only; editing creates a fresh draft. Preserve compare/Cancel and reject concurrent/wrong-project saves without overwriting current work. | Keep the existing editor and rewrite preview; no generic document framework or new export feature. Do not erase human corrections when regenerating. Historical unknown provenance remains explicit. |
| P10-05 | Record each review/answer's actual actor and time. Required ambiguities need an explicit valid answer and clear expected result; Skip/Decide later leaves the affected requirement pending with owner/action, not approval-ready. Keep optional deferred information visible where supported. Review counts, dependency state and coverage labels derive from current saved records. | Preserve individual Looks right/Undo, correction and scope-change flows. Do not auto-answer missing business rules or mark all requirements reviewed during approval. Do not claim draft/generated test counts are executed results or coverage of the full supplied UAT pack. |
| P10-06 | Enforce the actual configured **Business Owner and Technical Lead** against the exact current requirements version and current input basis. Request review records a request. First signoff waits for the other role; double clicks cannot sign another role. Missing/unknown/unauthorized actors, stale versions, unresolved required decisions and held inputs reject in the action/model path. Only final current approval enables **Continue to test cases**. | Keep the two existing slots, including one person explicitly assigned both with separate decisions. Preserve historical approvals. Use a Requirements-only guard/adapter; no global demo-role or other-gate redesign. |
| P10-07 | Keep the test-case teaser/traceability and destination, but show factual draft/current/out-of-date metadata tied to the requirements version. A changed requirement must not advertise old case evidence as current. Only expose the next-stage continuation after valid current approval; no premature Design/Data transition. | The `view=cases` body, QA signoff, expected-result editor and later stage jobs are deferred. Limit any case-job change here to input-version/readiness metadata required by this screen; preserve existing actual cases and protected expected results. |
| P10-08 | Make loading/error/empty/retry, generation/revision progress and blocked reasons truthful and nonmutating when simulated. Preserve keyboard/mobile navigation, source previews, comparison dialogs and deep-linked requirement IDs. Update **T28-T30 only** to Japan, actual current counts and the named-review/test-case-next flow. | Scope copy-only title/caption dependencies to this review view. No general drawer rewrite, other tour chapters or cases-screen redesign. |

## Explicit shared dependencies

Likely files: review-only portions/actions of `assets/js/pages/requirements.js`, its scoped CSS, requirement content/version/input-basis helpers and generation/revision transitions in `assets/js/data/requirements.js`, review-only core/shell caption/title metadata if needed, T28-T30 and focused checks.

Reuse Page09's baseline sheet, readiness predicate and guards unchanged unless a concrete integration correction is necessary. A narrowly scoped **requirements-only** current-version/input/actor guard in the shared approval path is part of this proposal, so direct and older callers cannot bypass the same checks. Preserve repoBaseline/Context behavior and unrelated gates/default version semantics.

Requirement mutations may update the existing case-draft current-version marker or mark affected case evidence out of date; they must not edit locked expected results or implement cases renderers/approval. General conversation code remains unchanged. If a shared drawer dispatch calls a requirement mutation, validate at that requirement-specific mutation boundary rather than rewriting the drawer.

## Browser evidence

[Independent Edge/CDP runner](evidence/page-10/review-requirements.cjs), [grouped result](evidence/page-10/baseline/results.json), [captured source/state/decisions](evidence/page-10/baseline/captures.json), [desktop](evidence/page-10/baseline/desktop.png), [mobile](evidence/page-10/baseline/mobile.png), [stale baseline display](evidence/page-10/baseline/stale-baseline.png).

One bounded review group used the previously verified Page09 baseline in isolated browser storage, completed existing local draft dependencies, saved/reloaded an actual edit, changed the repository reference and invoked the current decision path as an unassigned actor. It confirmed the unchanged version number and false Business Owner signoff. No external requests or runtime errors were observed. The separate cases body was not inspected.

## Approval gate

- User approval: **received**, 16 November 2026, for P10-01-P10-08 and the stated shared dependencies.
- Implementation: **complete**, 16 November 2026.
- Required verification after approval: current/held/direct/retry generation; actual input/owner/source metadata; Save/Cancel/compare/duplicate/remove/Undo and immutable history; stale/conflicting/project-isolated saves; explicit required decisions and actor-bound reviews; both named signoffs/unauthorized/missing/stale/double click; final cases link and case-version metadata only; states/mobile/keyboard/source links; protected Page08/09 and separate cases renderer boundaries.
- Completion must include a concrete tested review route, with editable versus read-only preview status explained.
- Bounded parallel read-only audits of Test cases and Data Sources were authorized by the user. Their authoritative plans are reconciled with this completed baseline. Neither screen is approved for implementation yet.

## Completion - 16 November 2026

GPT-6 Sol implemented in two disjoint file ownership sets; GPT-6 Astra independently reviewed the integrated source, rendered desktop/mobile UI, actual handlers and stored records. **P10-01-P10-08 are complete.**

Changed prototype files (7): `assets/js/pages/requirements.js`, `assets/js/data/requirements.js`, `assets/js/model.js`, `assets/js/shell.js`, `assets/js/data/tour-steps.js`, `assets/css/pages/requirements.css`, and the focused static-copy allowance in `dev/check.js`. Core roles, shared components, Context source/page, general conversation, Data bodies and Cases renderer remain unchanged. The only Cases-related changes are the approved review-screen teaser and current-input marker. Shell changes only the Requirements review eyebrow.

### Verified behavior and evidence

**15 functional browser groups passed**, plus no runtime errors or external requests, in [independent reusable runner](evidence/page-10/verify-requirements.cjs) and [results](evidence/page-10/verified/results.json). Passing groups were retained while only affected failed groups were rerun.

- Unsafe inputs block mount, direct enqueue and completion. Actual approved Context/baseline snapshots are recorded; missing owners and source links remain unknown. Changed current Context metadata/permission requires renewed upstream review.
- Cancel/Save/reload/Compare, Duplicate/Remove/Undo, required answers, conversation answers and revisions retain immutable earlier content. Actual actors/times are recorded. Concurrent edits and stale evidence forms reject overwrites. Explicit refresh after a newly verified baseline preserves human corrections and old bases; it cannot bind unapproved Context.
- Invalid owners/sources reject at the evidence handler. Deferred required decisions retain a known owner/action and block release. Source holds survive direct conversation/job calls.
- Kenji cannot impersonate Business Owner. Aiko's first signoff waits for Yuki; duplicate clicks do not sign a second role. Both explicit slots also work when assigned to one person. Exact current version and basis are enforced; stale continuation disappears. Editing approved content creates a new draft and preserves the approval snapshot. No automatic Data or Design start occurs.
- Desktop 1440 x 900 and mobile 390 x 844, keyboard editor access, comparison dialog/Escape, simulated states/retry, semantic approved summary answers, historical summary basis, project isolation and other-gate capability comparison passed. [Desktop preview](evidence/page-10/verified/browser-route.png), [mobile viewport](evidence/page-10/verified/mobile-viewport.png), [source boundaries](evidence/page-10/verified/source-boundary.json).

The existing test-design job remains an approval prerequisite. Verification completed its actual local job in isolated storage; it did not bypass that prerequisite or approve the separate Cases gate. The summary now distinguishes actual lead-source answers from approved source-document filenames, and human corrections are not attributed to AIAE.

**Focused Context regression: 3/3 passed.** Changed-JavaScript syntax checks, `node dev/check.js` (**0 errors, 0 warnings**) and `git diff --check` passed. [Invocation and outcomes](evidence/page-10/verified/checks-log.txt). Astra reran syntax/static/diff after the final summary-only correction.

### Browser route

`metlife-lead-nurture-aiae/requirements.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=review&at=requirements.review&u=1`

This tested link opens a **read-only legacy tour preview**. It truthfully shows missing historical input provenance and the current-baseline review hold; it does not grant current approval. For editable work, open a saved project, approve its current Context Package, verify its repository baseline, then select **Requirements > Review & approve**. The exact editable isolated verification route was `requirements.html?sys=newsletter-subscriber-nurture-with-consultation-handoff&view=review`; that project record exists in the disposable QA fixture, not necessarily the user's browser storage. [Route evidence](evidence/page-10/verified/browser-route.json).

No real document extraction, external AI generation, repository access or executed UAT result is claimed. Requirements begin as reference proposals until a person records their source/owner and decisions. Test-case content and named QA review remain Page11 work.
