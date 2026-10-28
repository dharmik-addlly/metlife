# AIAE Prototype — v2.2 Section-by-Section Playbook

**Flow spec:** `AIAE Complete Delivery Lifecycle Flow v2.2.html` (45 stages: 00–17a)
**Prototype:** `metlife-lead-nurture-aiae/` (currently aligned to v2.1's 17-stage lifecycle)
**How to use this doc:** Work section by section, in the order below. Each section is **self-contained** — copy the section's "Brief" block to an AI model when working on that section. Every work item has an ID (`C1`, `R2`, `D3`…) so you can track progress.

---

## Master index

| # | Section | v2.2 stages | Status | Priority | Work IDs |
|---|---------|-------------|--------|----------|----------|
| 1 | Sign-in & Workspace | 00 | ✅ Done (S1.1 + copy) | P2 | S1 |
| 2 | Create system (wizard) | 01, 01c entry | 🟡 Mostly proper | P0 | W1 |
| 3 | Context | 01, 01a, 01b (+01c handoff) | 🟡 Mostly proper | P0 | C1–C3 |
| 4 | Requirements | 02, 02a | ✅ 02a built (not yet run — verify in browser) | **P0** | R1–R4 |
| 5 | Data | 03, 03a, 03b | ✅ Proper | P2 | D1 (verify only) |
| 6 | Design & Prototype | 04, 04a, 04b, 04c + 06b, 06c | ✅ Built (P1–P7; verified in the browser) | **P0** | P1–P7 |
| 7 | Plan | 05 | ✅ Proper (after R2 moves tests) | P1 | PL1 |
| 8 | Time & Budget | 06 | ✅ Proper | P2 | B1 (verify only) |
| 9 | Access & IT requests | 06a, 06d | ❌ Missing | **P0** | A1–A3 |
| 10 | Build | 07, 07a, 07b, 07c, 08, 09, 10, 10a, 10b | 🟡 Partial | P1 | BD1–BD6 |
| 11 | Test | 11, 11a, 12 | 🟡 Missing 11a | P1 | T1–T3 |
| 12 | Handover | 13, 13a, 13b | 🟡 Missing 13a/13b; wrong "cleanup" copy | P1 | H1–H2 |
| 13 | MetLife delivery (Enterprise) | 14, 14a | 🟡 Missing Route B, readiness items | P1 | E1–E2 |
| 14 | SIT | 14b | ❌ Missing entirely — **new section** | P1 | ST1 |
| 15 | User testing (UAT) | 15, 15a | 🟡 Missing 15a triage | P1 | U1–U2 |
| 16 | Acceptance | 16 | ✅ Proper | P2 | AC1 (verify only) |
| 17 | Monitoring & evidence | 17 | ✅ Proper | P2 | M1 (verify only) |
| 18 | Change / next version | 17a → 02, 15b | 🟡 Partial candidate-ID story | P2 | CH1 |

**Suggested working order:** 2 → 3 → 4 → 6 → 9 → 7 → 8 → 10 → 11 → 12 → 13 → 14 → 15 → 16 → 17 → 18 (sections 1 anytime; 5 anywhere after 4; tour/docs pass at the end).

---

## Global rules (apply to every section)

From `docs/CONTRACT.md` — never violate these while editing:
1. **Only the sticky decision bar approves.** Chat/Ask AIAE never approves; it links to the decision bar.
2. One gate per human decision; artifacts are **versioned**; Boards states are **derived**, never hand-set.
3. AIAE **never closes** a ticket; only a person does.
4. Sample data only; **region boundary never violated** (India data stays in India).
5. AI = violet, people = blue, approved = green. Never "project" — always "system".
6. Every new visible concept gets a `data-tour` key; new first-visit UI gets a coach tip (`data/coach.js`).
7. After each section: run `node dev/check.js`, `node --test dev/*.test.js`, `node dev/smoke.js`.
8. Seeded fast-forward checkpoints (`data/systems.js`) must learn any new gate you add, or old demo URLs strand.

---

# SECTION 1 — Sign-in & Workspace

### Brief
> **Goal:** Stage 00 "Workspace access" — AIAE sign-in, assigned workspace/region role, India boundary. **Pages:** `index.html` (`pages/index.js`), `workspace.html` (`pages/workspace.js`). **Verdict:** Proper. Only minor honesty polish needed. **Do not** rebuild.

### Related files
- **Page shell:** `index.html`, `workspace.html`
- **Page logic:** `assets/js/pages/index.js`, `assets/js/pages/workspace.js`
- **Data & content:** `assets/js/data/workspaces.js`, `assets/js/data/people.js`, `assets/js/data/markets.js`
- **Shared core:** `assets/js/core.js` (auth/session only — avoid unless S1.1 needs a gate card)
- **Styles:** `assets/css/pages/index.css`, `assets/css/pages/workspace.css`

### v2.2 stages
- **00 Workspace access** — auto gate "Access valid?" owned by AIAE permission checks; missing permission → AIAE Administrator; never bypass.

### Current state ✅
- Microsoft SSO demo sign-in with account picker (incl. Ishaan Verma · Administrator) and request-access path.
- Workspace settings: People & access, Approvers & substitutes (AIAE-…-Owners/Approvers/Testers/Viewers/Security/Release/Operations/Finance/Compliance with grants text), Repositories, About region.
- Header tag "India workspace · region locked"; market switch interstitial; region-scoped search.

### What v2.2 needs here
- [x] **S1.1** Sign-in page: small auto-gate card after SSO — "Workspace access valid" (workspace + project role checked) or "Waiting for the missing permission — AIAE Administrator" (never bypass). One line of copy, no new page.

### Unnecessary / keep
- Keep everything. Nothing to remove.
- Watch: "Approvals … approve context, data and design **and code**" grant text on India Approvers group slightly conflicts with v2.2 "no person approves code" — soften to "approve context, data and design".
  - Done: India approvers grant text softened; sign-in shows a one-line access check while signing in ("Workspace access valid … If a permission is missing, AIAE waits for the AIAE Administrator and never skips the check") and the not-provisioned banner says the same; the sample-account note no longer says Priya approves code.

### Done when
Demo shows: signed in → workspace is region-locked → if you pick an account without access, the missing-permission state appears and nothing else unlocks.

---

# SECTION 2 — Create system (wizard)

### Brief
> **Goal:** Start of stages 01 + 01c — inputs, people, repository connect. **Pages:** `new-system.html` (`pages/new-system.js`), touches `data/systems.js`, `data/workspaces.js`. **Verdict:** Mostly proper. One structural change: repository connect must lead into the new **baseline verification gate** (Section 3 / work W1). **Do not** add ARB or tool access here.

### Related files
- **Page shell:** `new-system.html`
- **Page logic:** `assets/js/pages/new-system.js` (wizard; repo step ~L425–465, `finish()` ~L473), `assets/js/pages/system.js` (overview spine marker W1.1 — repository card), `assets/js/pages/requirements.js` (minimal verify panel / locked state W1.1)
- **Data & content:** `assets/js/data/systems.js` (hero templates + seeds + repo defaults), `assets/js/data/workspaces.js` (`repoDefaults`, `approverDefaults`), `assets/js/data/templates.js`, `assets/js/data/context.js` (wizard question lib), `assets/js/data/documents.js` (sample docs), `assets/js/data/boards.js` (add baseline ticket to PLAN)
- **Shared core (edit carefully):** `assets/js/core.js` (`AIAE.GATES` L195, `AIAE.GATE_ORDER` L211, `AIAE.CHECKPOINTS` L212 — add `repoBaseline`), `assets/js/model.js` (`createSystem`/`build`/`baseline` L1255–1292, `applyCheckpoint` L1370 — auto-verify on fast-forward, `refreshGates` L440, `canApprove` L535, `stageInfo` L733, `progress` L777 — currentStage formula if gate inserted)
- **Styles:** `assets/css/pages/new-system.css`, `assets/css/pages/system.css`, `assets/css/pages/requirements.css`

### v2.2 stages
- **01** entry (uploads begin here or in Context).
- **01c entry** — repository connect / "connect later" already lives here; the *verification gate* belongs after connect, before requirements.

### Current state 🟡
- Wizard steps: Inputs (5 system-type cards, name/goal/KPIs) → Lead flow (channels, scenarios, products, handoff) → People & approvals (advanced roles, proposed permissions) → Repository connect or "Connect later" → What happens next.
- Repository access modal correctly says AIAE does not grant membership (managed in Azure DevOps).

### What v2.2 needs here
- [x] **W1.1** After repository connect (or explicit "connect later"), surface a **pending baseline-verification marker** on the system spine: "Repository baseline not yet verified — required before requirements." Locks requirements until the 01c gate passes (gate itself is implemented in Section 3's context stage or as first row of Requirements — recommend: new sub-view on `context` or first decision bar on `requirements`).
  - Done: new `repoBaseline` gate (`substage` of context, owner Repository Owner / Code Reviewer) in `core.js` `GATES` + `GATE_ORDER`; requirements `mount()` holds generation until the gate is approved; `requirements.js` opens with a **Verify repository baseline** panel (`data-tour="repo-baseline"`); system overview governance row shows "Repository baseline · Pending verification · Verify"; boards PLAN ticket "Verify the repository baseline"; approvals inbox item unlocks Requirements; `GATE_BY_CHECKPOINT['requirements.review']` fast-forwards seeded/fixture systems with `sample: true` ("Sample decision state").
  - Wording used: "Repository baseline must be verified (Repository Owner) before requirements begin." (rather than "not yet verified").
- [x] **W1.2** "Connect later" must be honest per v2.2: allowed, but dependent work that needs baseline (requirements linking to components, planning, coding) stays blocked with the named owner (Repository Owner) on the blocker list.
  - Done: wizard "Connect later" creates the system honestly (`repo.status = 'not-connected'`, audit "skipped sample repository", flash says requirements stay locked); connected ≠ verified (`repo.status = 'connected'` still keeps the baseline gate locked until approved); requirements locked state names Repository Owner; `nextStep` = "Verify the repository baseline"; currentStage = Requirements.

### Unnecessary / keep
- Keep all five system-type cards and lead-flow step — they feed Context facts.
- No change to approver roles list (already rich).

### Done when
A system created with "Connect later" still walks Context, but Requirements shows a locked state: "Repository baseline must be verified (Repository Owner)."

---

# SECTION 3 — Context

### Brief
> **Goal:** Stages 01 (source intake), 01a (clarification), 01b (context package approval), and the 01c baseline gate handoff. **Pages:** `context.html` (`pages/context.js`), `data/context.js`, `data/documents.js`. **Verdict:** Core 01a/01b are proper. Add intake honesty (quarantine) + early baseline gate entry. **Do not** move requirements or test cases into Context.

### Related files
- **Page shell:** `context.html`
- **Page logic:** `assets/js/pages/context.js` (views: `conversation` L861, `analysis` L869, `package` L870; approve action ~L1059)
- **Data & content:** `assets/js/data/context.js` (questions, facts, package content), `assets/js/data/documents.js` (source register), `assets/js/data/india.js` (India context library), `assets/js/data/assistant.js` (Ask AIAE replies), `assets/js/data/coach.js` (first-visit tips), `assets/js/data/boards.js` (context PLAN tickets), `assets/js/data/tour-steps.js` (chapter "Build the context" — extend in X1)
- **Shared core (edit carefully):** `assets/js/core.js` (`GATES.context` L196, checkpoints `context.*` L214), `assets/js/model.js` (gate approve machinery, `stageInfo`, artifacts)
- **Widgets:** `assets/js/widgets/doc-viewer.js`
- **Styles:** `assets/css/pages/context.css`

### v2.2 stages
| Stage | Owner | Gate |
|---|---|---|
| 01 Source intake | AIAE intake checks (auto) | Sources readable & permitted? Unsafe → quarantine; embedded instructions = untrusted data, never executed |
| 01a Conversational clarification | AIAE + Business Product Owner | Critical questions resolved? |
| 01b Approve context package | **Business Product Owner** | Context approved? Versioned baseline (hashes, scope, approver) |
| 01c Verify repository baseline | **Technical Lead + Repository Owner** | Read access + baseline verified? (human gate) |

### Current state 🟡
Views: `conversation` (clarification Q&A + still-need), `analysis` (understanding timeline, fact confirm/correct), `package` (Context Package doc + approve gate). Source register table with owner/version/permission/status. Citations everywhere. Good.

### What v2.2 needs here
- [x] **C1.1 — Intake honesty (01):** upload/source states add `quarantined` (unsafe/unreadable → quarantine banner, source/Security owner resolves). Chip on upload surface: **"Embedded instructions in files are treated as untrusted source data — AIAE never executes them."** Files: `pages/context.js`, `data/context.js`.
  - Done: `quarantined` source status + `AIAE.contextKit.quarantineReason()` pattern check on wizard and extra uploads (`data/context.js`); red quarantine banner on Understanding (`data-tour="intake-quarantine"`) listing the detected text with **Review with Security Owner** (sheet: clear as untrusted data with 0 facts, or remove the file); the intake chip appears only on the Clarification questions inputs strip (`data-tour="intake-trust"`); it was removed from the wizard, Understanding and the Context Package; quarantined files block the Context Package gate ("Quarantined files cleared or removed"); Source details gains a Status column. Quarantined sources are never read into facts and keep the system from approving context until cleared/removed.
- [x] **C1.2 — Package version binding (01b):** on approve, record package version + source list snapshot + approver on the approved banner (may already partially exist via artifacts — verify `AIAE.lifecycle.artifact` `art-context` shows version + approver; strengthen if not).
  - Done: `ctx-pkg-approve` writes `sys.context.approval = {version, by, at, sources:[{id,name,version,status}]}`; the approved banner (`data-tour="context-approval-record"`) shows version, approver, date, source count and an expandable frozen source list with read/cleared/quarantined status. Gate/version + approver remain recorded on `gate.history` and `art-context` via `lifecycle.approve`.
- [x] **C3.1 — Baseline gate entry (01c):** add a fourth view or a decision-bar block on Context package page (after 01b approve): **"Verify repository baseline"** — checks: repo reachable, development branch named, main protected (read-only claim), component owners listed, Repository Owner + Tech Lead approve. Fail → blocker list, requirements stay locked. New gate key `repoBaseline`. Files: `pages/context.js` (or small `pages/baseline.js`), lifecycle gate registration in `core.js`/`delivery` data, `data/boards.js` ticket.
  - Done: `repoBaseline` gate now `roles:['prReviewer','techLead']` and links to the Context package (`GATE_VIEW=package`); new `techLead` role ("Technical Lead") seeded in both workspaces and system approvers. The approved package shows a compact **01c Verify the repository baseline** card (`data-tour="repo-baseline"`) whose button opens the shared **baseline drawer** (`ui.baselineSheet` in `components.js`; the system overview's "Repository baseline · Verify" opens the same drawer instead of navigating). The drawer holds: checklist (read access / development branch / main protected read-only claim / component owners), Repository + branch details, approver chips, and the shared decision bar; connect-later systems get **Connect the repository** in place (context and requirements). Requesting changes keeps requirements locked; approving records `sys.repo.baseline` (approver, version, branch, main-protection claim) and unlocks requirements. The Requirements page keeps its baseline panel and now also requires the connection before approval.

### Unnecessary / keep
- Keep: conversation, analysis, package views — they map cleanly to 01a/01b.
- **Do not add:** requirements list, test cases, data mapping (those belong later).
- The "conversation history" section on system overview stays; no duplication needed here.

### Done when
Upload a hostile file → quarantine state. Answer clarifications → approve package (versioned). Then baseline gate appears; only after it passes does the rail unlock Requirements. Tour gets ~4 new steps here.
  - Status: implementation complete (T22A–T22C added); browser verification and the full suite are run by the user.

---

# SECTION 4 — Requirements

### Brief
> **Goal:** Stage 02 (approve requirements) + **new Stage 02a (approve test & UAT cases early, locked expected results)**. **Pages:** `requirements.html` (`pages/requirements.js`), `data/requirements.js`, `plan.js`/`data/plan.js` (move), `data/uat.js` (draft sheet). **Verdict:** 02 is proper; **02a is the single biggest structural gap in the front half of the lifecycle.** This is your first heavy section.

### Related files
- **Page shell:** `requirements.html`, `plan.html` (R4 only)
- **Page logic:** `assets/js/pages/requirements.js` (single view `review` L757 — add `cases` view R1), `assets/js/pages/plan.js` (views L199: `plan` + `tests` — slim `tests` per R4; JOBS `plan.planning`/`plan.testdesign` L63–64)
- **Data & content:** `assets/js/data/requirements.js` (REQ-01…08 model), `assets/js/data/plan.js` (scenario/case generator + Positive/Negative/Boundary/Edge taxonomy — R1 moves this), `assets/js/data/uat.js` (draft UAT sheet R3), `assets/js/data/boards.js` (PLAN tickets for 02a), `assets/js/data/assistant.js`, `assets/js/data/coach.js`, `assets/js/data/tour-steps.js` (chapters Requirements + Plan — extend in X1)
- **Shared core (edit carefully):** `assets/js/core.js` (`MILESTONES.requirements` L181 — add test-case milestone if needed), `assets/js/model.js` (`MILESTONE_VIEW`/`NEXT_LABEL`/`MILESTONE_OWNER`/`MILESTONE_ROLES` L182–235 for any new milestone), `assets/js/jobs.js` (move `plan.testdesign` → requirements stage)
- **Styles:** `assets/css/pages/requirements.css`, `assets/css/pages/plan.css`

### v2.2 stages
| Stage | Owner | Gate |
|---|---|---|
| 02 Approve requirements | Business Owner + Technical Lead | Requirements approved? Stable REQ IDs; acceptance, exclusions, quality needs; changed inputs invalidate only affected approvals |
| 02a Approve test and UAT cases | **QA Lead** (Business Owner confirms outcomes) | Cases + expected results approved? Positive, negative, boundary, failure; consent/permission/recovery; **code agents cannot weaken acceptance tests**; output = approved scenarios + **draft UAT sheet**. *"A generated UAT sheet is not executed UAT."* |

### Current state 🟡
- `requirements.html` single view `review`: REQ-01…08 with readable statements, citations, scope, "New requirements from monitoring" (good — that's the 17a return path; keep).
- Test scenarios today are **generated at Plan** (`plan.html` view `tests`, job `plan.testdesign`, Positive/Negative/Boundary/Edge) — wrong stage per v2.2.

### What v2.2 needs here
- [x] **R1 — Add "Test cases" sub-view on Requirements** (second view, e.g. `cases`): shows scenarios per requirement (move content from `plan.html` view `tests`). Generation job runs after requirements draft is ready, not at Plan.
  - Done: second view `cases` ("Test cases") on `requirements.html`: per-requirement tiles (scenarios · cases · four case types) that open the case sheet, a coverage strip (positive / negative / boundary and edge / consent and permission / failure and recovery), the lock banner, the draft-UAT card and the 02a decision bar. Job `requirements.testdesign` (`data/requirements.js`) starts from the Requirements page once the draft is ready; the review view carries a teaser card that links to the cases. **Deviation:** the static scenario library stays in the *plan content* (`content('plan').scenarios`, `data/plan.js` / `data/india.js`) so Test, Design coverage and UAT keep resolving it; what moved is ownership, generation, state (`sys.requirements.cases`), artifact (`art-test-scenarios`, now stage `requirements`) and UI. Role `qaLead` added (workspaces, seeded approvers, role labels, wizard/settings lists; personas Daichi / Rohan already hold QA Lead titles).
- [x] **R2 — QA Lead gate 02a:** new gate `testCases` after requirements approve: QA Lead approves cases + expected results; on approve set `testsLocked: true` on scenarios. Banner: **"Expected results are locked. A coding agent cannot change them to pass; a changed test needs QA approval and renewed evidence."** Decision bar role = QA Lead; Business Owner confirms outcomes (secondary confirm chip or second gate — recommend one gate, two named approvers in the role text to keep UI simple).
  - Done: gate `testCases` (`roles: ['qaLead','businessOwner']`, `substage`, page `requirements`, view `cases`) sits after `requirements` in `GATE_ORDER`; `GATES.testCases.ready` blocks approval until the cases are drafted; a `AIAE.onGateApproved` hook (new, in `core.js` / `model.js approve`) locks the cases. The lock is **derived** (`requirementsModel.casesLocked` = gate approved + flag), so reopening or invalidating the gate unlocks them. QA change requests run `requirements.casesrevise` (new `GATES.*.reviseJob` override) so they revise cases, never requirement wording. Seeded / fast-forward systems: `GATE_BY_CHECKPOINT['data.sources'] = 'testCases'` plus a `data.sources` hook, so Data is unlocked on every `?at=` URL past requirements. Next-step, inbox "unlocks" label, stage blocker text and Boards ticket learn the new gate.
- [x] **R3 — Draft UAT sheet artifact:** on 02a approve, generate `art-uat-sheet-draft` (versioned) visible in Files explorer; explicitly labelled "Draft — not executed UAT". `data/uat.js` owns the sheet structure; Section 15 reuses it.
  - Done: `AIAE.uatLib.draftSheet(sys)` (`data/uat.js`) builds the sheet from the UAT scenarios plus the locked-case count per requirement; `lockCases` creates `art-uat-sheet-draft` ("Draft UAT sheet (not executed)", versioned with the requirements version) in Files and the overview artifact list; the Cases view shows the card and a sheet with the "Draft — not executed UAT" banner.
- [x] **R4 — Plan decoupling:** `plan.html` `tests` view becomes a **link/summary** of the approved cases ("Approved test cases (locked) — view on Requirements"), not a generator. `data/plan.js` test-design agent job moves to requirements stage; plan keeps only task generation + traceability to approved cases. Update `pages/plan.js` JOBS and subtitles.
  - Done: `plan.testdesign` removed (`data/plan.js`, jobSteps in `data/india.js`, design/prototype start only `plan.planning`); `testsCreated` milestone removed (plan stage is now `planCreated` = 90; `MILESTONES_AT`, `NEXT_LABEL`, `STAGE_ACTIVITIES` updated); Plan `tests` view is a read-only "Approved test cases (locked)" summary linking to Requirements; `plan.revise` no longer touches cases; gate label is now "Build plan"; Build prerequisites list the locked cases.

### Unnecessary / keep / move
| Item | Action |
|---|---|
| REQ list + citations + scope | **Keep** |
| "New requirements from monitoring" | **Keep** (17a return) |
| Plan's `tests` view (scenarios + 4 case types) | **Move** to Requirements (`R1`) |
| Plan's `plan.testdesign` job | **Move** to requirements generation phase (`R4`) |
| Positive/Negative/Boundary/Edge taxonomy | **Keep** — exactly v2.2's case-type ask |
| Anything about execution/results | **Stays in Test section** — never on Requirements |

### Done when
Flow is: approve context → baseline verified → draft requirements → approve requirements → draft test cases → **QA Lead approves & locks** → Data unlocks. Plan later only links to locked cases. Tour: ~4 new steps; rework T28 + T47.
  - Status: code complete (T30A–T30D added, T28/T30/T44/T47 reworked, `dev/check.js` + CONTRACT tour keys updated). **Not run**: browser pass, `node dev/check.js`, `node --test dev/*.test.js`. Existing tests that assume `plan.testdesign`, `testsCreated`, the plan "Test scenarios" view/label or `Approve build plan and test scenarios` (e.g. `dev/plan-auto-generation.test.js`, `dev/plan-requirement-tiles.test.js`, `dev/lifecycle-regression.test.js`, `dev/lifecycle-substeps.test.js`) will need updating.

---

# SECTION 5 — Data

### Brief
> **Goal:** Stages 03 (mapping), 03a (ER), 03b (data flow) — three separate approvals. **Pages:** `data.html` (`pages/data.js`), `data/data-design.js`. **Verdict: Proper.** This section is the model the others should copy. Only verify; no new gates.

### Related files
- **Page shell:** `data.html`
- **Page logic:** `assets/js/pages/data.js` (views L1021: `sources`/`mapping`/`flow`/`model`)
- **Data & content:** `assets/js/data/data-design.js`
- **Widgets:** `assets/js/widgets/mapping-canvas.js`, `assets/js/widgets/erd.js`, `assets/js/widgets/flow-lanes.js`, `assets/js/widgets/diagram.js`
- **Styles:** `assets/css/pages/data.css`

### v2.2 stages
03 mapping (Solution Architect) → 03a ER (Solution Architect) → 03b data-flow (Solution Architect). Synthetic examples/schemas only; no live DB access.

### Current state ✅
Views: `sources` (discovered systems + data protection) → `mapping` (canvas, conflicts, missing-source targets) → `flow` (pipeline stages, lead-flow lanes) → `model` (ERD). Approvals one-by-one. Source confirmation before mapping.

### What v2.2 needs here
- [ ] **D1.1 (verify only)** Each of the three gates is separately approvable and owner shows **Solution Architect** in decision-bar role text. Fix role text if it currently says someone else.
- [ ] **D1.2 (verify only)** Copy check: data design states "approved schemas or synthetic examples; no live customer data" — add one line if missing.

### Unnecessary / keep
- Nothing to remove. Do **not** merge the three approvals into one.

### Done when
Role labels match v2.2; synthetic-only line present; no code change expected beyond copy/roles.

---

# SECTION 6 — Design & Prototype

### Brief
> **Goal:** Stage 04 (prototype design), 04a (system architecture + **access register**), 04b (AI architecture + **limits**), **04c (registration & ARB — new)**, plus **06b preview container** and **06c deployed-prototype approval (new)**. **Pages:** `design.html` (`pages/design.js`), `data/design.js`, `widgets/architecture.js`; new `data/access.js` + `widgets/access-register.js`; preview reuse of build pipeline widgets. **Verdict:** 04/04a/04b core is proper; 04c + 06b/06c are missing; 04a/04b need panels. **This is the highest-value P0 section with Section 4.**

### Related files
- **Page shell:** `design.html`, `prototype.html` (full-screen generated app — preview link target only)
- **Page logic:** `assets/js/pages/design.js` (views L800: `architecture` + `prototype`; arch tabs, separate approvals L394–395), `assets/js/pages/prototype.js` (generated app — do not change for 04c)
- **Data & content:** `assets/js/data/design.js` (components incl. `ai-metiq`, `az-keyvault`), `assets/js/data/prototype-screens.js`, `assets/js/data/glossary.js` (ARB, SAD terms), `assets/js/data/boards.js` (new PLAN tickets), `assets/js/data/access.js` (**NEW** — access register seed, P1)
- **Shared core (edit carefully):** `assets/js/core.js` (`MILESTONES.design` L184–185 — add arb milestone if gating design-complete on 04c; stages `design` views L143), `assets/js/model.js` (`SIGNOFF_MILESTONES.design` L210, milestone tables L184–235 for new milestones like `arbApproved`)
- **Widgets:** `assets/js/widgets/architecture.js`, `assets/js/widgets/prototype-player.js`, `assets/js/widgets/doc-viewer.js` (SAD attach), `assets/js/widgets/access-register.js` (**NEW**, P1)
- **Styles:** `assets/css/pages/design.css`, `assets/css/pages/prototype.css`

### v2.2 stages
| Stage | Owner | Gate | Output |
|---|---|---|---|
| 04 Approve prototype design | Business Product Owner | Prototype approved? (no deployment implied) | Approved screens/journeys |
| 04a Approve system architecture | Solution Architect + Platform/Security | System architecture approved? | SAD-ready design + **access register** + review conditions |
| 04b Approve AI architecture | Solution Architect + AI Technical Lead | AI architecture approved? | Agents/prompts/model routes + **token, cost, timeout, retry, failure limits** + system MetIQ need (≥7-day lead time) |
| 04c Approve registration & ARB | MetLife governance owners + **ARB** | Registration + ARB valid? | EAI/DPC, RUBI/RUAI/PRA decisions; versioned SAD; ARB approval ID + conditions |
| 06b Prepare prototype container | AIAE + DevSecOps (auto) | Preview build + target checks under approved grants? | Preview image + URL + digest (GitHub→Pipelines→tests/scans→Docker/BuildKit→CSA→ACR→AKS/ACA dev) |
| 06c Approve deployed prototype | Business Product Owner | Deployed prototype accepted? | Approved preview version + recorded feedback tied to requirement+screen versions |

### Current state 🟡
- Views: `architecture` (system / infrastructure / AI tabs, inspect-a-part, separate approvals for system+infra vs AI) + `prototype` (versions, chat version pick, review & approve).
- AI arch already mentions MetIQ, LangGraph, RAG, prompt-injection screening, evaluation-approach copy.
- Prototype = **click-through HTML only** (`prototype.html` full-screen app). No deployed container preview.
- **No ARB/EAI/DPC/RUBI anywhere in code** (grep-confirmed).

### What v2.2 needs here
- [x] **P1 — Access register (04a):** new panel/tab inside system architecture: table of required access items × owner × due gate × status (`not-requested` / `requested` / **`verified-grant`** / `blocked`): repo, Boards, pipeline, SonarQube, Veracode, container-scan, JFrog, ACR, cloud/CAF, network/DNS, certificate, Entra SSO, DB, AI/MetIQ. Approving system architecture includes "register accepted"; items feed Section 9 (IT requests). New `data/access.js` seed + `widgets/access-register.js`. Tour anchor `access-register`.
  - Done: `data/access.js` (16 items by owner and first-needed gate; statuses not-requested / requested / verified-grant / blocked; a grant is verified only after it was requested and records scope + 90-day expiry; items flagged "needed for the preview") and `widgets/access-register.js`, shown under the System and Infrastructure canvases with the banner "A ticket or setup claim is not a verified grant". Approving the system architecture accepts the register (`acceptRegister`). Items feed Section 9 (IT requests) later; for now the rows have record-only buttons.
- [x] **P2 — AI limits panel (04b):** approvable block: token/day, cost ceiling, timeout, retry count, failure-mode policy + line "System MetIQ consumer needed — allow ≥7 days; separate certificate + Key Vault credential". Files: `design.js` AI tab, `data/design.js`.
  - Done: editable AI limits form under the AI architecture (tokens/day, cost ceiling in INR or JPY, timeout, retries, failure policy) with the system MetIQ consumer note; AI approval is refused until the limits are valid. State in `sys.design.aiLimits` (`AIAE.accessKit.limits`).
- [x] **P3 — Registration & ARB (04c):** new view (suggest `views.governance` on design page, unlocked after 04b): cards for EAI/DPC, RUBI/RUAI/PRA (mark "as applicable" for POC), SAD version attach (reuse doc-viewer), ARB decision record (approval ID, conditions, scope, approver, date). Human gate `arb` — blocks Plan. Glossary entries. Seed one demo ARB record + one "pending" path.
  - Done: view `governance` ("Registration & ARB") with EAI/DPC, RUBI and RUAI/PRA decision rows (recorded with a reference, or not applicable with a reason), the SAD card, the ARB decision record (ID, decision, scope, SAD version, approver, date, validity, conditions with Mark met) and the `arb` decision bar (Governance Owner). New role `governanceOwner` (personas Emi / Sanjay). Approval blocks Plan; `plan.ready` seeds an approved record, a live system shows the pending path. Glossary: SAD, ARB, EAI / DPC, RUBI, RUAI / PRA, access register, verified grant, MetIQ consumer, deployed preview. **Deviation:** the registration items are labelled exactly as in the v2.2 flow (EAI/DPC, RUBI, RUAI/PRA); their expansions are not invented — confirm wording with MetLife governance.
- [x] **P4 — Preview container build (06b):** after Plan + Budget + access grants (Section 9), auto job renders the v2.2 preview flow steps (reuse task-pipeline stepper UI from build): checkout → tests/scans → Docker/BuildKit → CSA → ACR → AKS/ACA dev → **preview URL + digest**. Store on `sys.design.preview = { url, digest, builtAt }`.
  - Done: job `design.previewbuild` (grants check → checkout → tests and scans → Docker/BuildKit → CSA → ACR → AKS/ACA dev → record) runs once Plan and Budget are approved **and** the seven preview grants in the register are verified; it stores version, URL (sample host), digest, prototype and requirements versions, build evidence and reviewers in `sys.design.preview`. **Deviation:** the pipeline stepper is a compact list in `design.js`, not the build page stepper.
- [x] **P5 — Deployed prototype approval (06c):** new gate `preview` on prototype view (separate from design approval): BPO reviews at preview URL (show URL + "authorized reviewer access" note), records feedback tied to requirement+screen versions; approve locks preview version; fail → UI fix loops to 06b, changed requirement → invalidate 02. This is **two approvals on prototype** (design at 04, deployed at 06c) — make the distinction obvious in copy.
  - Done: gate `preview` (Business Owner) after `budget`, on a new Design view `preview` ("Deployed preview"), not inside the prototype view; reviewer feedback is stored with the preview, requirement and prototype versions; **Request a UI fix** runs `design.previewrebuild` (new preview version, feedback marked addressed); accepting locks the version; a changed requirement invalidates the later approvals through the normal gate order. The prototype view and the preview view both carry the "Two approvals on the prototype" copy. Coding stays locked until the preview is accepted.
- [x] **P6 — SAD/ARB material prep note (04a):** one helper card "Prepare SAD for ARB" listing what the architect attaches (links to architecture versions + access register + AI limits). Can be static copy inside P3.
  - Done: the "Prepare the SAD for ARB" card lists what the architect attaches (system/infra and AI architecture versions, access register, AI limits) and submits SAD v{n}.
- [x] **P7 — Lifecycle rail:** design stage gains sub-rows: Prototype · System architecture · AI architecture · Registration & ARB · (later) Preview build · Preview approval. Update stage progress calc so Design "done" includes 04c.
  - Done: Design views are Architecture · Prototype & versions · Registration & ARB · Deployed preview. New `closesStage` flag: the Design stage stays "current" (90%) until `arb` is approved, and `nextStep` sends the person to it. Plan's lock text names the ARB; Build's names the preview. Stage view resolver opens Registration & ARB or Deployed preview when that is the open work.
  - Status: code complete; flows verified live (access grants → build → feedback → accept → UI-fix rebuild, ARB record). Wiring decisions: `GATE_BY_CHECKPOINT['plan.ready'] = 'arb'` and `['build.provisioning'] = 'preview'` so seeded and `?at=` systems are unlocked; the Plan job still starts at design approval (the plan is drafted, but locked until ARB).

### Unnecessary / keep / move
| Item | Action |
|---|---|
| Architecture tabs + separate approvals | **Keep** — matches 04a/04b split |
| Prototype versions + chat version pick | **Keep** — 04 |
| "Design approval does not grant data access or deploy infrastructure" idea | **Add** explicit copy line if missing (v2.2 appendix rule) |
| Any impulse to deploy the click-through prototype at 04 | **Resist** — deployment is 06b/06c only |

### Done when
Approve prototype (click-through) → system arch (with access register) → AI arch (with limits) → ARB → Plan unlocks. Later, after budget+grants: preview builds, BPO approves deployed preview. Tour: ~8 new steps.

---

# SECTION 7 — Plan

### Brief
> **Goal:** Stage 05 — approve delivery & test plan (tasks linked to requirements + **approved** test cases; Boards sync). **Pages:** `plan.html` (`pages/plan.js`), `data/plan.js`. **Verdict: Proper**, with one decoupling change owned by Section 4 (R4).

### Related files
- **Page shell:** `plan.html`
- **Page logic:** `assets/js/pages/plan.js` (views `plan` + `tests` L199)
- **Data & content:** `assets/js/data/plan.js` (tasks, boards tickets, testdesign — R4 moves testdesign out)
- **Styles:** `assets/css/pages/plan.css`
- **Depends on:** Section 4 work items R1–R4 (test cases live on Requirements by then)

### v2.2 stage
05 Approve delivery and test plan — Engineering Technical Lead + QA Lead. Link requirements and tasks; one Boards ticket per task; dependencies, owners, priority, test coverage; sync Boards when access verified.

### Current state ✅
Build plan by requirement (capabilities → deliverables → phases → tasks), Description/Details, per-task Boards ticket, test scenarios view (to be slimmed by R4).

### What v2.2 needs here
- [ ] **PL1.1** After R4: subtitle/copy change — "Tasks link to the **approved, locked** test cases from Requirements." Verify coverage columns still resolve once scenarios live on requirements data.
- [ ] **PL1.2** Add line in plan approval summary: "Azure Boards sync starts when engineering tool access is verified" (ties to Section 9) — copy only.

### Unnecessary / keep
- `tests` generator view → **remove/slim** (owned by R4).
- Keep task granularity and Boards ticket model.

### Done when
Plan approves with Tech Lead + QA Lead roles; every task shows linked REQ + locked case count; no test *authoring* remains on this page.

---

# SECTION 8 — Time & Budget

### Brief
> **Goal:** Stage 06 — approve time and budget. **Pages:** `budget.html` (`pages/budget.js`), `data/budget.js`. **Verdict: Proper.** Model section — verify only.

### Related files
- **Page shell:** `budget.html`
- **Page logic:** `assets/js/pages/budget.js`
- **Data & content:** `assets/js/data/budget.js` (cost lines, MetIQ token line L41)
- **Styles:** `assets/css/pages/budget.css`

### v2.2 stage
06 — Business Product Owner + Budget Owner. Estimate tasks, prototype, reviews, retries, access waits; dev hours vs paused storage/retention; separate model/compute/pipeline/security-tool costs; **no guaranteed completion date**.

### Current state ✅
Typical vs cautious (×1.4), dev-container hours, MetIQ token line priced separately. **Changed by product decision:** AIAE prices every line itself and a person only approves or requests changes (the earlier "no total until the Budget Owner enters every rate" mechanic was removed).

### What v2.2 needs here
- [ ] **B1.1 (verify)** Role text = "Business Product Owner + Budget Owner".
- [x] **B1.2 (copy, small)** Add two cost lines if absent: "Security tooling (scans)" and "Paused storage after handover" (prepares Section 12's pause-and-retain). Note "No guaranteed completion date" if not already present.

### Unnecessary / keep
- Task estimates, typical vs cautious, dev-container hours, forecast and actuals. The rate-entry form was **removed on purpose** (product decision): AIAE prices the lines from its sample rate card and the estimate is a range with its basis, not a promise.

### Done when
Copy lines added; nothing else changes.

---

# SECTION 9 — Access & IT Requests

### Brief
> **Goal:** Stages **06a** (manual requests in parallel) and **06d** (engineering tool access) — the "controls" story. **Pages:** extend `approvals.html` or new `requests.html` + `pages/requests.js`; `data/requests.js`; consumes register from P1. **Verdict: Missing — build new.** Cross-cutting: unlocks Plan→Build and Build→first-task.

### Related files
- **Page shell:** `approvals.html` (extend with IT-requests tab) **or** `requests.html` (**NEW** if separate page)
- **Page logic:** `assets/js/pages/approvals.js` (iterates `GATE_ORDER` L24 — add request-pack section) **or** `pages/requests.js` (**NEW**)
- **Data & content:** `assets/js/data/requests.js` (**NEW** — request-pack state machine), `assets/js/data/access.js` (from S6 P1 — source items), `assets/js/data/boards.js` (optional ticket derivation)
- **Shared core (edit carefully):** `assets/js/model.js` (`requestApproval` L580, `canApprove` — only if wiring gates; request packs can be plain state), `assets/js/core.js` (only if new gate `toolAccess` is registered)
- **Styles:** `assets/css/pages/approvals.css` (+ `assets/css/pages/requests.css` **NEW** if separate page)

### v2.2 stages
| Stage | Owner | Gate |
|---|---|---|
| 06a Manual requests in parallel | Repository + DevSecOps + Cloud/Network service owners | Preview tool & environment grants approved? Track MetIQ/DB, CAF/Terraform, network/DNS, certificates, Entra, Prisma by due gate. **"A ticket or setup claim is not a verified grant."** |
| 06d Approve engineering tool access | Repository + Azure DevOps + DevSecOps/tool owners | Required tool access approved **and verified**? Scoped GitHub/Boards/Pipelines/runner + SonarQube, Veracode, container-scan, JFrog, ACR profiles; allowed vs denied operations proven; grant/identity/scope/expiry recorded; **no main write, no production deploy** |

### Current state 🟡
- Approvals inbox (For you / Waiting for others / Completed) exists — good host for request items.
- Repo access modal exists; workspace roles list tool-ish names; but **no request-pack lifecycle, no verified-grant states, no expiry**.

### What v2.2 needs here
- [ ] **A1 — IT requests registry:** `data/requests.js` — each request: id, title (e.g. "MetIQ system consumer", "CAF/Terraform apply", "Network/DNS", "Certificate", "Entra SSO scope", "Prisma profile", per-tool access), pack prepared by AIAE, submitted-by (MetLife owner), decision, **verification** (identity, scope, expiry), state machine: `draft → submitted → approved → verified-grant` | `blocked`. Banner rule on the page: **"A ticket ID is not completion evidence. AIAE verifies the grant before the dependent action."** Surface as new tab in approvals or sidebar entry "IT requests".
- [ ] **A2 — Engineering tool access gate (06d):** gate `toolAccess` before first code task: checklist of the seven tool grants with verified chips; fail → blockers name the tool owner. Feeds build preflight (BD1).
- [ ] **A3 — Wiring:** access register (P1) items with `needsHuman:true` auto-create request packs (A1); preview build (P4) and first task (BD1) list unverified grants as blockers.

### Unnecessary / keep
- Keep existing approvals inbox semantics (business gates). **Do not** overload it with IT requests without the verified-grant distinction — either a clearly separated tab or a new page.
- Do not simulate real ticket systems (Jira/ServiceNow) — record-only.

### Done when
Demo beat: architect approves access register → request packs appear → MetLife owner "submits" → AIAE shows "submitted ≠ granted" → grant verified (scope+expiry) → toolAccess gate passes → coding can start. Tour: ~4 steps.

---

# SECTION 10 — Build

### Brief
> **Goal:** Stages 07 (preflight), 07a (isolated runner), 07b (code one task), 07c (**independent** review), 08 (PR checks + merge), 09 (CI image), 10 (dev env), 10a (**mock-vs-real system route**), 10b (deploy & smoke). **Pages:** `build.html` (`pages/build.js`), `data/build.js`, `assets/js/widgets/code-editor.js`, `jobs.js`. **Verdict:** 07b/08/09 core is strong; 07/07a/07c/10a need work; 09 needs two checks. P1 priority but very demo-visible.

### Related files
- **Page shell:** `build.html`
- **Page logic:** `assets/js/pages/build.js` (views L545: `build`/`changes`/`pipeline`/`sandbox-build`/`sample-data`; task-pipeline stepper; editor actions)
- **Data & content:** `assets/js/data/build.js` (`PR_CHECKS` L657, `CI_CHECKS` L658 — BD4 edits; platform guardrails G01–G19), `assets/js/data/agents.js` (BD3 — add independent reviewer agent), `assets/js/data/assistant.js` (build replies)
- **Shared core (edit carefully):** `assets/js/jobs.js` (job step defs for preflight/runner BD1–BD2), `assets/js/model.js` (gate `code` auto-approve; `systemRoute` gate wiring for BD6 if made a gate — likely `core.js` GATES + GATE_ORDER insert between `budget` and `code`, or a milestone on build — decide at implementation)
- **Widgets:** `assets/js/widgets/code-editor.js`
- **Styles:** `assets/css/pages/build.css`

### v2.2 stages (engineering, auto unless noted)
| Stage | Need |
|---|---|
| 07 Recheck baseline per task | Re-verify grants + fetch development; confirm requirement/task ownership; **no empty PR**; change-needed → 07a else → 11b |
| 07a Isolated runner | Ephemeral approved runner, scoped repo access, pinned dependencies, no broad secrets/egress |
| 07b Code one task | Feature branch from development; Boards → In Progress; unit tests; **never write to main** |
| 07c Independent code review | **Separate reviewer** from coding agent; **cannot edit protected expected results**; changed tests need QA approval |
| 08 PR checks + merge | Add **Policy checks** to the existing list; auto-merge on green |
| 09 CI + image | Add **Sign + SBOM**; immutable digest evidence |
| 10 Dev environment | New cloud capacity waits for ARB + Cloud/IT approval |
| 10a Test data & system model access (HUMAN) | Synthetic fixtures; **mock-only vs verified real route** decision; real AI = separate consumer + certificate + Key Vault credential; workload identity/scope/expiry; **never paste secrets into AIAE**; ≥7-day MetIQ lead time |
| 10b Deploy & smoke | Passed digest only; health + isolation checks |

### Current state 🟡
- Views: `build` (coding agent progress), `changes` (diff, change cards, editor with AIAE code review, demo failing change), task pipeline (branch → PR checks → auto-merge → CI image → dev env → task tests → Boards), sandbox/sample-data generator.
- `PR_CHECKS = Checkout, Secret scan, Dependency scan, Test, Build, SonarQube, Veracode SAST, Auto-merge` — missing Policy checks.
- `CI_CHECKS = JFrog deps, Test, Build, SonarQube, Veracode Sandbox, Docker/BuildKit, CSA, ACR` — missing Sign + SBOM.
- Code review exists but is **the same AIAE**, not an independent reviewer.

### What v2.2 needs here
- [ ] **BD1 — Preflight chip per task (07):** job step "Baseline recheck: grants valid · development fetched · requirement linked · no empty PR" before coding starts; uses toolAccess (A2) state.
- [ ] **BD2 — Runner step (07a):** job step "Ephemeral runner · pinned dependencies · scoped access only".
- [ ] **BD3 — Independent review (07c):** split UI: "Coding agent" produced commit → **"Independent reviewer"** findings panel (separate agent name in `data/agents.js`, e.g. `reviewer`). Rule chip: "The coding agent cannot change approved expected results." If a demo change touches a locked test file → block with "QA approval required" path. Rework editor's "AIAE code review" copy accordingly.
- [ ] **BD4 — Check lists (08/09):** `data/build.js`: PR_CHECKS += `Policy checks`; CI_CHECKS += `Sign + SBOM`. Evidence card groups checks as "PR evidence" / "Image evidence (digest)".
- [ ] **BD5 — Cloud-approval dependency (10):** dev-env step shows "New capacity waits for ARB (04c) and Cloud/IT approval" when no approved capacity exists; reusing approved capacity skips it.
- [ ] **BD6 — Mock-vs-real gate (10a):** human gate `systemRoute` after dev env, before task tests on deployed candidate: choice **Mock-only (explicitly approved)** or **Verified real route** (requires verified request pack: system MetIQ consumer, certificate, Key Vault credential, workload identity, scope, expiry — from Section 9). Banner: "Mocks do not prove the real route. Never paste secrets into AIAE." Both routes unlock 10b; real route shows proof chips.

### Unnecessary / keep / move
| Item | Action |
|---|---|
| Task pipeline stepper | **Keep** — extend steps, don't replace |
| Editor + demo failing change | **Keep** — relabel reviewer as independent (BD3) |
| Sandbox / sample-data generator | **Keep** — it supports 10a fixtures |
| "No person approves code" | **Keep** — still true; 07c is an *agent* reviewer under Technical Lead policy, not a human gate |
| Auto-merge on green | **Keep** (v2.2 still auto-merges on checks) |

### Done when
A demo task visibly runs: preflight → runner → code → independent review → PR (+policy) → merge → CI (+sign/SBOM) → dev env (ARB-aware) → mock-vs-real gate → smoke → task tests → Boards Review. Tour: ~6 steps (some rework of T48–T52F).

---

# SECTION 11 — Test

### Brief
> **Goal:** Stages 11 (task tests — mostly owned by Build flow), **11a AI behavior evaluation (new view)**, 12 (full-system evidence, human approval). **Pages:** `test.html` (`pages/test.js`), new `data/ai-eval.js`. **Verdict:** 11/12 proper; **11a missing**.

### Related files
- **Page shell:** `test.html`
- **Page logic:** `assets/js/pages/test.js` (views L1423: `running`/`final`/`evidence` — insert `ai-eval` view between running and final)
- **Data & content:** `assets/js/data/test.js` (scenarios, evidence report), `assets/js/data/ai-eval.js` (**NEW** — V3 rubric cases, thresholds from 04b), `assets/js/data/uat.js` (draft sheet reference T3)
- **Shared core (edit carefully):** `assets/js/core.js` (`MILESTONES.test` L189 — add `aiEvalPassed` milestone + weight), `assets/js/model.js` (milestone tables L182–235 for the new milestone; `SIGNOFF_MILESTONES` if needed)
- **Styles:** `assets/css/pages/test.css`

### v2.2 stages
| Stage | Owner | Need |
|---|---|---|
| 11 Execute task tests | AIAE test runner | Unit/API/contract/data + consent/permission/boundary/failure on deployed candidate; save expected/actual + versions |
| **11a AI behavior evaluation** | Independent evaluator; criteria owned by QA + AI Technical Lead | Grounded answers, **abstention**, unsafe tool requests, **prompt injection**, denied access, **regional isolation**; record model/prompt/tool/policy/dataset versions; apply approved thresholds (from 04b); output **"V3 evaluation results"** bound to candidate + locked rubric; fail → approved fix at 07 |
| 12 Full-system evidence (HUMAN) | Engineering Technical Lead + QA Lead | Complete journeys, cross-task regression, security/recovery, performance/accessibility thresholds; **verify V3 acceptance criteria + V4 recovery results**; final evidence report + MetLife UAT sheet |

### Current state 🟡
Views: `running` (task tests on sample leads, expected vs actual, evidence drawer), `final` (final system testing, sandbox log, failed scenarios, re-test plan), `evidence` (coverage, evidence links, impact/safety, sign-off). Solid 11/12.

### What v2.2 needs here
- [ ] **T1 — New view `ai-eval` on test page** (between running and final): runs rubric cases (groundedness, abstention, prompt injection, denied tool, regional isolation); each case shows dataset/rubric version + threshold from 04b limits; results chip **"V3 evaluation"**; overall gate owned by QA + AI Technical Lead (can be auto-pass in happy seed, with a seeded fail path for demo). Fail → "Return for approved fix" → Build.
- [ ] **T2 — Evidence report addendum (12):** coverage table gains row kind "AI evaluation (V3)"; final view copy: "V3 acceptance criteria and V4 recovery results verified." (Keep "V4 recovery" as the final-testing security/recovery block label — rename existing section if needed.)
- [ ] **T3 — UAT sheet handoff clarity:** evidence view states the sheet is the **executed-by-AIAE** test evidence; MetLife executes its own UAT sheet in Section 15 (draft came from 02a / R3).

### Unnecessary / keep
- Keep sample-lead task testing and final testing flows.
- Do not move human UAT here.

### Done when
Rail: Build → Task tests → **AI evaluation** → Final testing → Evidence approve. Tour: +3 steps.

---

# SECTION 12 — Handover

### Brief
> **Goal:** Stages 13 (handover & KT), **13a pause-and-retain (new)**, **13b human-approved deletion (new)**. **Pages:** `go-live.html` (`pages/go-live.js`), `data/golive.js`, `data/assistant.js` (handover reply). **Verdict:** 13 proper; **13a/13b missing**; one actively wrong message ("cleanup").

### Related files
- **Page shell:** `go-live.html`
- **Page logic:** `assets/js/pages/go-live.js` (view `readiness` L228)
- **Data & content:** `assets/js/data/golive.js` (six-document package templates — H1 replaces "cleanup" wording ~L61–62, 124, 272–283, 305), `assets/js/data/assistant.js` (**L335 handover reply says "dev environment cleanup" — H1 must fix**), `assets/js/data/delivery.js` (digest used in docs)
- **Styles:** `assets/css/pages/go-live.css`

### v2.2 stages
| Stage | Owner | Need |
|---|---|---|
| 13 Handover and KT | MetLife Eng TL + QA/UAT Lead | GitHub links, digest, SBOM, templates, setup guide, evidence, UAT sheet, known defects; receiving owner accepts package |
| **13a Pause and retain** | MetLife Platform Owner + Project Owner | Save code/digest/fixtures/config/evidence; paused state, **remaining cost**, owner, **review date**; human chooses **keep paused / resume (→07) / approve deletion**; no auto-delete; "zero cost" needs evidence |
| **13b Delete only with approval** | Platform Owner + Project Owner | Confirm exact resources + evidence backup + retention holds; explicit dual approval; delete dedicated resources only; **deletion receipt** |

### Current state 🟡
- Six-document package, decision owners, release window, comparison with deployed Japan POC, rollback docs. Assistant.js:335 and handover docs mention **"dev environment cleanup"** — contradicts v2.2.

### What v2.2 needs here
- [ ] **H1 — Replace cleanup with pause/retain (13a):** handover doc "Delivery record" section: dev environment **paused and retained** (not deleted); paused cost line + review date + owner. New small panel or decision block after handover accept: three buttons (Keep paused / Resume for approved task / Propose deletion). Resume → Build unlocked for a named task. Update `golive.js` doc templates + `assistant.js` handover reply.
- [ ] **H2 — Deletion flow (13b):** "Propose deletion" opens sheet → creates request requiring **Project Owner + Platform Owner** approvals (reuse decision bar / approvals inbox) → on approve shows **Deletion receipt** (resource list, time, confirmed-by) or "Retained: named owner" record. Banner: "Automatic deletion is never allowed."

### Unnecessary / keep
| Item | Action |
|---|---|
| Six-document package | **Keep** (adjust cleanup wording inside) |
| "dev environment cleanup" phrasing | **Remove/replace** (H1) |
| Rollback guidance | **Keep** |

### Done when
Handover accept → resources paused with cost+review date → demo shows resume path and approved-deletion receipt path. Tour: +2–3 steps; fix T59 narration ("cleanup").

---

# SECTION 13 — MetLife delivery (Enterprise)

### Brief
> **Goal:** Stage 14 (test readiness) + 14a (dual-route enterprise CI/CD). **Pages:** `enterprise.html` (`pages/enterprise.js`), `data/delivery.js`, `go-live.js` readiness. **Verdict:** Route A is done and good; readiness needs items; Route B missing.

### Related files
- **Page shell:** `enterprise.html`
- **Page logic:** `assets/js/pages/enterprise.js` (single view `delivery` L127; milestone flows L11–16 — add Route B branch E2)
- **Data & content:** `assets/js/data/delivery.js` (`CONFIRM_STEPS`, `digest()` L18, prRefs), `assets/js/data/golive.js` (readiness items E1 may merge here), `assets/js/data/assistant.js` (enterprise replies L360–364)
- **Styles:** `assets/css/pages/enterprise.css`

### v2.2 stages
| Stage | Owner | Need |
|---|---|---|
| 14 MetLife test readiness | MetLife Environment + Security + Engineering owners | Candidate, test owners, SIT/UAT entry criteria; service-owner approvals; network, DNS, certificates, **Entra SSO**; **Prisma** profile/coverage; **JV route** own artifact if applicable |
| 14a Enterprise CI/CD | MetLife Eng + Security + Environment approver | **Route A:** promote tested image (verify digest, SBOM/signature, policy+scan evidence, approve target, deploy same digest). **Route B:** MetLife rebuild (approved commit → enterprise build/scans → **new digest** → rerun affected tests → new approval → deploy). Before SIT: config+credentials, DAST/runtime, identity+interfaces. **Never inherit stale acceptance** |

### Current state 🟡
- `enterprise.html` single view: MetLife PR checks → CI build → controlled UAT deployment of **exact approved digest** (= Route A). "Who decides" honesty panels. Digest helper in `data/delivery.js`.

### What v2.2 needs here
- [ ] **E1 — Readiness checklist upgrade:** add rows: Entra SSO verification proof, Prisma profile & coverage, JV route (N/A chip for this POC), SIT entry-criteria owner list (MetLife QA Lead + Tech Lead). Merge into go-live readiness or top of enterprise page (recommend: enterprise page header checklist, since it's MetLife-led).
- [ ] **E2 — Route B (rebuild):** segmented choice on enterprise page: "Route A · promote tested image (default)" / "Route B · MetLife rebuild". Route B: steps (approved commit → enterprise scans → new digest → rerun affected tests → new approval → deploy) + banner **"New digest = new candidate. Do not inherit stale acceptance."** Store `sys.enterprise.route`, `sys.enterprise.digest` (Route A = handed digest; Route B = new seeded digest).

### Unnecessary / keep
- Route A flow, "AIAE only records" honesty — **keep**.
- Do not let AIAE run enterprise checks (automation boundary).

### Done when
Demo can show Route A (existing) and toggle to Route B with new digest + re-approval. Tour: +2 steps (rework T84).

---

# SECTION 14 — SIT (NEW)

### Brief
> **Goal:** Stage **14b MetLife-led SIT** — currently absent; UAT must not start until SIT exits. **Pages:** new `sit.html` + `pages/sit.js` + `data/sit.js`; rail insert between enterprise and uat. **Verdict: Missing — build new.** Highest structural addition in the back half.

### Related files
- **Page shell:** `sit.html` (**NEW** — copy the thin-shell pattern from `uat.html`: `<body data-page="sit">` + load.js script tag)
- **Page logic:** `assets/js/pages/sit.js` (**NEW** — copy page-module pattern from `pages/enterprise.js` or `pages/uat.js`)
- **Data & content:** `assets/js/data/sit.js` (**NEW** — integration cases, entry/exit criteria, mock-vs-real proofs, seeded fail case), `assets/js/data/boards.js` (defect tickets reuse UAT bug model), `assets/js/data/tour-steps.js` (X1)
- **Shared core (edit carefully — this is the invasive part):**
  - `assets/js/load.js` — add `'sit'` to `PAGE_KEYS` L24–25
  - `assets/js/core.js` — `AIAE.stages` L136 insert sit stage between `enterprise` and `uat`; `AIAE.GATES` L195 add `sit` gate; `AIAE.GATE_ORDER` L211 insert `'sit'` between `'enterprise'` and `'uat'`; `AIAE.PAGE_KEYS` L176; `AIAE.CHECKPOINTS` L212 add `sit.*` checkpoints; `AIAE.MILESTONES` add sit milestones; `STAGE_WEIGHTS` L178
  - `assets/js/model.js` — `GATE_BY_CHECKPOINT` L129 (`'sit.exited': 'sit'`), `GATE_VIEW`/`APPROVE_LABEL`/`SEND_LABEL` L313–325, milestone tables L182–235, `MILESTONES_AT`/`RUNNING_JOBS` if jobs used
  - `assets/js/data/systems.js` — seed checkpoints must skip/approve sit for existing fast-forwards (or applyCheckpoint auto-approves sit when enterprise.deployed applied for old seeds)
  - `assets/js/pages/uat.js` — UAT locks until `gates.sit.approved`
- **Styles:** `assets/css/pages/sit.css` (**NEW** — copy structure from `assets/css/pages/enterprise.css`)

### v2.2 stage
14b — MetLife QA Lead + Technical Lead. Test identity, APIs, data contracts, failure recovery; record exact candidate; satisfy approved **SIT entry/exit criteria** before UAT; distinguish passed **mocks** from verified **real connections**; link defects to requirement + task; approve fixes. Gate: SIT entry/exit satisfied? Fail → fix through 07–12, redeploy via 14a, retest affected SIT. **Hold: business UAT on an unready integration baseline.**

### Current state ❌
Rail goes enterprise → UAT directly. No SIT data model, page, or gate.

### What v2.2 needs here
- [ ] **ST1 — Build the SIT stage:**
  - `data/sit.js`: integration cases (identity/SSO, API contracts, data contracts, failure recovery, mock-vs-real connection proof per dependency), entry criteria (enterprise deploy confirmed, candidate digest recorded), exit criteria (all entry cases passed or waived with owner+reason), results with evidence, defects linked to REQ + task.
  - `pages/sit.js`: views `readiness` (entry criteria + candidate) and `execution` (run cases, Pass/Fail/Blocked, defect link), decision bar gate `sit` owned by MetLife QA Lead + Technical Lead.
  - Rail: insert "MetLife SIT" between `enterprise` (MetLife delivery) and `uat`; UAT `locked` until `sit` approved. Copy: "Blocked is not passed." / "Mocks passed ≠ real connections verified."
  - Seed: mostly-passing happy path + one failed API-contract case for demo (fail → linked bug → fix loop → retest).
- Boards: SIT defects = linked bugs (same model as UAT bugs).

### Unnecessary / keep
- Do not merge SIT into UAT (v2.2 explicitly separates).
- Do not duplicate full business journey cases (that's UAT); SIT = integration/technical.

### Done when
Enterprise deploy → SIT readiness → run integration cases → exit gate → UAT unlocks. Tour: +3 steps.

---

# SECTION 15 — User testing (UAT)

### Brief
> **Goal:** Stage 15 (execute UAT) + **15a feedback triage (new)**. **Pages:** `uat.html` (`pages/uat.js`), `data/uat.js`, touch `change.js`, `boards.js`. **Verdict:** 15 proper; **15a missing** — currently Fail auto-creates a bug and flows to change; v2.2 requires human triage **before** any linked fix.

### Related files
- **Page shell:** `uat.html`
- **Page logic:** `assets/js/pages/uat.js` (view `testing` L787; fail→linked-bug action; sign-off — U1 inserts triage here), `assets/js/pages/change.js` (15b entry — only after triage approves a fix)
- **Data & content:** `assets/js/data/uat.js` (cases, results, bugs), `assets/js/data/changes.js` (next-version creation U2/CH1), `assets/js/data/boards.js` (bug tickets)
- **Styles:** `assets/css/pages/uat.css`, `assets/css/pages/change.css` (only if triage UI leaks into change)

### v2.2 stages
| Stage | Owner | Need |
|---|---|---|
| 15 MetLife-led business UAT | Business Product Owner + QA/UAT Lead | Execute approved UAT cases on the **exact candidate**; Pass/Fail/Blocked + evidence; role, result, feedback, affected requirement; AIAE syncs linked defects to Boards. "Blocked is not passed" |
| **15a Review and approve feedback** | BPO + Technical Lead + QA Lead | Classify **defect / enhancement / environment**; decide **approve / reject / defer** with owner + reason; approve scope + expected result + affected tests **before** implementation. Routes: approved fix → **15b**; approved scope change → **02**; approved environment correction → **14**; reject/defer → **END** |

### Current state 🟡
Single view `testing`: MetLife testers run generated cases on MetLife UAT env, Pass/Fail/Blocked, failed case → linked bug, dual sign-off (uatTech + uatBiz). Strong base.

### What v2.2 needs here
- [ ] **U1 — Triage flow (15a):** on any Fail/Blocked, instead of instant bug→change, open **triage card** (modal or inline drawer): classification radio (defect/enhancement/environment), decision (approve fix / approve scope change / approve environment fix / reject / defer), owner + reason fields, affected REQ + expected result + affected tests. Approve fix → creates linked bug **and** unlocks 15b ("Prepare next test version"); scope change → invalidates affected requirements (route to 02); environment → routes to enterprise/readiness (14); reject/defer → recorded, no build. Update loop-rail copy everywhere to: **"UAT feedback needs human approval before a linked fix."**
- [ ] **U2 — Candidate pinning:** UAT header shows candidate ID/digest; cases execute against that candidate only; sign-off binds to candidate (feeds CH1).

### Unnecessary / keep
| Item | Action |
|---|---|
| Pass/Fail/Blocked + evidence | **Keep** |
| Dual sign-off | **Keep** |
| Auto-create bug on Fail **without triage** | **Change** → gate behind 15a (U1) |
| Screens-by-journey-stage section | **Keep** ( testers' aid) |

### Done when
Failing a case opens triage → approve fix → only then "Prepare next version" appears; scope-change path returns to Requirements; environment path to Enterprise. Tour: +3 steps (rework T58).

---

# SECTION 16 — Acceptance

### Brief
> **Goal:** Stage 16 — accept POC and close tickets. **Pages:** `acceptance.html` (`pages/acceptance.js`). **Verdict: Proper.** Verify only.

### Related files
- **Page shell:** `acceptance.html`
- **Page logic:** `assets/js/pages/acceptance.js` (view `decision` L160)
- **Data & content:** `assets/js/data/delivery.js` (evidence refs); limitations list may come from `data/uat.js`
- **Styles:** `assets/css/pages/acceptance.css`

### v2.2 stage
16 — Business Product Owner + QA/UAT Lead. Review candidate + executed tests + accepted limitations; accept/defer/reject with reasons and conditions; authorized humans close reviewed Boards items; **any production release needs separate MetLife governance**; optional route to 17.

### Current state ✅
"A person decides": accept / defer / reject with reason; accepting closes tickets in Review; limitation list.

### What v2.2 needs here
- [ ] **AC1.1 (copy)** On accept screen add: **"Acceptance is not a production release. Any production release requires separate MetLife governance."** If missing, also confirm optional link "Check outcome evidence" → Monitoring (17).

### Unnecessary / keep
- Everything.

### Done when
Copy line present; accept still closes only Review-state tickets (human-closed).

---

# SECTION 17 — Monitoring & Evidence

### Brief
> **Goal:** Stage 17 — check outcome evidence (optional market access; explicit no-evidence status). **Pages:** `operations.html` (`pages/operations.js`), `data/ops.js`. **Verdict: Proper — among the strongest sections.** Verify only.

### Related files
- **Page shell:** `operations.html`
- **Page logic:** `assets/js/pages/operations.js` (views L633: `connections`/`overview`/`health`/`campaigns`; health states L27–33 incl. unknown/stale)
- **Data & content:** `assets/js/data/ops.js` (KPIs, guardrails, suggestions REC-nn)
- **Styles:** `assets/css/pages/operations.css`

### v2.2 stage
17 (auto, AIAE) — Record no feed / approved report / restricted feed; verify purpose, fields, regional route, owner, freshness; **no evidence → no live monitoring or learning claim**; stale source → unknown, pause affected analysis. Gate: permitted evidence sufficient?

### Current state ✅
Connections wizard (live env vs sample sources), monitoring boundaries (read-only, approved fields, region, retention), health states incl. unknown/stale, KPIs, workflow performance, stuck leads, AIAE suggestions with expected impact + evidence + "Who decides".

### What v2.2 needs here
- [ ] **M1.1 (verify)** "No permitted evidence" path shows explicit **"No evidence — no monitoring claim"** state (may already exist as `not-configured`; align copy).
- [ ] **M1.2 (verify)** Stale (>24h) already pauses decisions — keep; ensure suggestions hide when evidence stale (check `ops` gate logic).

### Unnecessary / keep
- Everything. Do not add autonomous "learning" claims.

### Done when
Copy alignment only.

---

# SECTION 18 — Change / Next Version

### Brief
> **Goal:** Loop 17a → 02 plus stage 15b (new test version / **candidate ID**). **Pages:** `change.html` (`pages/change.js`), `data/changes.js`, `requirements.js` (return path). **Verdict:** Mostly proper; add candidate-ID honesty.

### Related files
- **Page shell:** `change.html`
- **Page logic:** `assets/js/pages/change.js` (views L224: `scope`/`build-test`/`user-check`/`release`), `assets/js/pages/requirements.js` ("New requirements from monitoring" — return path, keep)
- **Data & content:** `assets/js/data/changes.js` (CHG model, gates scope/release), `assets/js/data/requirements.js` (new REQ creation), `assets/js/data/delivery.js` (digest/candidate helper CH1)
- **Styles:** `assets/css/pages/change.css`

### v2.2 stages
- **17a Approve an improvement** (BPO + Data Owner): finding + evidence + uncertainty; approved → **new requirement at 02** + full affected gates; no autonomous platform self-change.
- **15b Prepare the next test version** (Eng TL + QA Lead): resume retained setup; new **candidate ID**; old evidence stays on old version; **no reusing earlier acceptance for changed code**.

### Current state 🟡
Operations suggestion → new requirement + ticket; change stage: scope conversation, what-changes/stays-same, version diff, new scenarios, design & plan review, build & test, tech UAT, business UAT, release notes, release v2 while v1 keeps running.

### What v2.2 needs here
- [ ] **CH1 — Candidate ID concept:** every releasable version shows `candidateId` (reuse digest helper); change/release views display "New candidate — previous evidence stays with Version N"; acceptance/UAT records reference candidate (from U2/E2). Banner on change scope: "Approved scope change re-opens affected gates (requirements → … → evidence)."

### Unnecessary / keep
- Scope conversation and version diff — keep (maps to 15a-approved scope change + 17a).
- Do not allow suggestion → instant build without requirements approval (already gated — verify).

### Done when
Improvement demo: suggestion → new REQ (02) → … → new candidate → UAT → acceptance; old evidence still viewable on v1.

---

## Cross-section work (do last)

### Related files
- **Tour:** `assets/js/data/tour-steps.js` (steps + chapters + `included` allowlist), `assets/js/tour.js` (spotlight keys, chapter menu)
- **Docs:** `docs/AIAE_PROTOTYPE_DEMO_GUIDE.md` (+ `.html`), `docs/CONTRACT.md` (stage list §, gate rules), `docs/HERO_SPEC.md`, `README.md` (tour step count, lifecycle order)
- **Glossary/seeds:** `assets/js/data/glossary.js`, `assets/js/data/systems.js` (checkpoints + seedState learn new gates)
- **Loader (only if new scripts):** `assets/js/load.js` (manifest L10–27 + PAGE_KEYS L24)
- **QA:** `dev/check.js`, `dev/smoke.js`, `dev/*.test.js` (run; do not edit unless a check rule must learn a new data-tour key)

| ID | Task |
|---|---|
| X1 | **Tour v2.2 pass** — `data/tour-steps.js` + `tour.js`: add ~25–30 steps across new chapters (Baseline · Early test cases · Access register · ARB · IT requests · Preview · Tool access · Preflight/runner · Independent review · Mock-vs-real · AI evaluation · Pause/retain · Delete receipt · Readiness · Route B · SIT · Triage · Candidate ID). Update `included` allowlist; fix README step count. |
| X2 | **Demo guide rewrite** — `docs/AIAE_PROTOTYPE_DEMO_GUIDE.md` stage walkthrough → v2.2; new deep dives. |
| X3 | **Binding docs** — `docs/CONTRACT.md` stage list, `docs/HERO_SPEC.md` if needed; glossary entries (ARB, EAI/DPC, RUBI/RUAI/PRA, SAD, SIT, SBOM, candidate, Prisma, access register, MetIQ consumer). |
| X4 | **Seed/checkpoint sync** — `data/systems.js` fast-forward seeds learn new gates: `repoBaseline`, `testCases`, `arb`, `preview`, `toolAccess`, `systemRoute`, `sit`, triage state. |
| X5 | **Full QA** — `node dev/check.js`, `node --test dev/*.test.js`, `node dev/smoke.js`; full tour walk; chat-never-approves audit; region-lock audit. |

---

## Priority summary

| Wave | Sections | Est. |
|---|---|---|
| **Wave 1 (P0) — front-half governance** | 2 (W1), 3 (C1–C3), 4 (R1–R4), 6 (P1–P7), 9 (A1–A3), 7 (PL1), 8 (B1) | ~6–8 days |
| **Wave 2 (P1) — engineering & enterprise** | 10 (BD1–BD6), 11 (T1–T3), 12 (H1–H2), 13 (E1–E2), 14 (ST1), 15 (U1–U2) | ~6–8 days |
| **Wave 3 (P1/P2) — loop + polish** | 16–18 verify/copy, 1 (S1), 5 (D1), X1–X5 | ~3–4 days |

A manager-demo-credible state = **Wave 1 + minimal SIT stub + tour beats** ≈ 8–10 days.

---

## How to drive an AI model with this doc

### Option A — inside this repo (opencode)
Example prompt when starting a section:

> "Read `docs/AIAE_V2.2_GAP_ANALYSIS_AND_PLAN.md` — work only on **SECTION 4 — Requirements**. Follow its Brief, do work items R1–R4, obey the Global rules section, touch only the files listed, then run `node dev/check.js` and the smoke test. Do not start other sections."

### Option B — drag-and-drop to an external chat (e.g. ChatGPT)
When rate limits hit here, hand a section to an external model:
1. **Paste:** the section's `### Brief` + `### Related files` + its work-item list + the `## Global rules` block.
2. **Attach:** every file listed in that section's **Related files** (paths are repo-relative; `NEW` = file to create, do not attach).
3. **Ask:** "Implement only the listed work items for this section. Keep the code style of the existing files. Return the full updated file contents / a unified diff."
4. Paste the result back here for review + QA (`node dev/check.js`, smoke, tour check).

Each section's Related files uses this shape:
- **Page shell** — the thin `*.html` (`<body data-page>` + load.js)
- **Page logic** — `assets/js/pages/<page>.js`
- **Data & content** — `assets/js/data/*.js`
- **Shared core (edit carefully)** — `core.js` / `model.js` / `jobs.js` / `shell.js` — shared by every page; mention when a work item touches them
- **Widgets** — `assets/js/widgets/*.js`
- **Styles** — `assets/css/pages/<page>.css`
- **Tour & docs** — only when the section's work items say so

Rules for the model:
1. One section per session/task; re-read the section block at session start.
2. Never edit another section's files without saying so explicitly.
3. Use the work IDs in commit messages / progress updates ("R2 done").
4. Update the Master index status column when a section's items are complete.

---

*Section playbooks generated 2026-10-27 from flow v2.2 extraction + full prototype audit. Update Master index as sections complete.*
