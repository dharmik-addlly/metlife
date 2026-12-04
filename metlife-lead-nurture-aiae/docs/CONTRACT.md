# AIAE Lead Management v2 — Build Contract (binding for every build agent)

Demo tour first shows four choices with their descriptions inside the existing floating tour panel; choosing Full, Business, Technical or QA starts that itinerary at its first step. The walkthrough has no audience dropdown. Opening index.html without a tourId or tour position clears any saved active tour selection and presents Demo Tour; explicit tour links still resume. Saved projects are preserved. Hiding and reopening resumes the current demo; Choose another demo in Tour options starts a new choice, and Finish returns the next launch to the chooser. Audience tours scope the browsing experience as well as Next/Back. Explicit Team handoff steps open a popup listing all skipped stages with their owning teams and AIAE. The approval bar stays highlighted at signoff steps. The tour control remains Next; clicking it counts as demo approval and starts the corresponding handoff. Clicking the page Approve button follows the same path. Required signoffs: Business design follows Requirements, Business delivery follows Interactive Prototype, Technical review follows Solution Design, QA architecture follows the ER model, and QA implementation follows Synthetic Test Data. Business proceeds from exploring the prototype to approval. Handoff backdrops show the approved sample; stale pre-approval links return to the relevant review. Setup and clarification handoffs occur before artifact reviews and have no signoff prerequisite. Progress bars fill sequentially from 0% to 100%, then the tour automatically continues to the next owned stage. Closing or pausing the popup stops the animation and navigation; reopening restarts that handoff. These are illustrative demo updates and do not expose the other teams' screens or change saved execution evidence. Business, Technical and QA use their existing itineraries to select lifecycle stages, tabs and application screens; Projects and sign-in remain shared entry points. Project links open an owned stage, and out-of-scope direct links return to an owned screen. The audience stays selected when the guide closes and carries into embedded/new-tab previews. Handover previews follow the reference ownership in `tour-steps.js`; Full demo retains all screens and artifacts. This changes navigation and visibility only, preserving the existing visual design and saved project data. Regression check: `node --test dev/audience-navigation.test.js`.

Read this whole file before writing code. Reference material (read the parts you need):
- `docs/HERO_SPEC.md` — canonical hero content (REQ/SC/ISSUE/files/versions/numbers). Use exactly.
- `docs/design/FEEDBACK_ROUND2.md` — round-2 product-owner feedback (binding).
- `docs/design/APPROVED_PLAN.md` — the approved plan (screen inventory S01–S47, rules). **Wins over everything below if in conflict.** The one exception is the lifecycle (stage list, order, gates, who approves what): §4.5 and the PM's *AIAE Complete Delivery Lifecycle Flow v2.1* supersede the plan there.
- `docs/design/design_journey_messaging.md` — screen copy, tour narration, context journey, questions, progress model, messaging rules.
- `docs/design/design_implementation.md` — state shapes, APIs, tour, work packages (NOTE overrides in §0 below).
- `docs/design/design_visual_system.md` — tokens, layout, component specs, canvases, charts, a11y.
- `docs/design/audit_and_domain.json` — per-old-screen audit (`result.screenResults[].screens[]`: whatItShowsToday, uiGaps, brokenOrBuggy, redesignProposal, keyComponents, proposedCopy) and Blueprint domain (`result.domain`). Read with:
  `PYTHONIOENCODING=utf-8 python -c "import json;d=json.load(open('docs/design/audit_and_domain.json',encoding='utf-8'))['result'];print(...)"`
- Old prototype (reference only, never copy markup/CSS): `C:\Users\Admin\Downloads\METLIFE_AIAE_UI_PROTOTYPE (3).html`.

## 0. Canonical decisions (override the design docs where they differ)
1. Pages (23): `index, systems, new-system, system, workspace, approvals, admin, boards, context, requirements, data, design, plan, budget, build, test, go-live, enterprise, uat, acceptance, operations, change, prototype` (list = `AIAE.PAGE_KEYS`). `budget`, `enterprise` and `acceptance` are the stage pages added by the delivery lifecycle v2.1 (see §4.5). `prototype.html` is the standalone generated-prototype viewer (no app shell, opened in a new tab). There is NO `settings.html` — system settings are `system.html?view=settings`.
2. Wizard = 4 steps: `start · setup · people · repository` (`new-system.html?step=…`) — see docs/design/FEEDBACK_ROUND2.md §B. Step 1 = basics card (type, market, name) + starting documents checklist; step 2 = questionnaire-based lead management setup (data sources, channels, scenarios, products, handoff, goal) with per-question document upload. No "Starting rules" step. Market is a segmented control preselected from the workspace; the other market is disabled with a "Switch to the India workspace" link.
3. A workspace = one region instance. The market dropdown filters the portfolio, monitoring list, search and approvals. All shows available projects across workspaces. Each project keeps its own workspace.
4. New-project repository provider: GitHub using a personal access token (PAT), replacing the SSO setup action. This static prototype accepts only `demo-github-pat`, makes no GitHub request and never stores the token. Only provider, authentication method, owner, repository, branch and simulated connection status are saved. Existing Azure Repos fixtures remain readable.
5. Japan channels: Email (Adobe Campaign) active; LINE and SMS shown as disabled "Future" chips. India: Email, SMS, WhatsApp (template messages only). Never offer chatbots, cross-sell, bancassurance, ULIP, ML/propensity models.
6. Japan = POC: rail stage label "Hand over", monitoring chip "POC · sample traffic", never "live customers". India = Pilot: "Go live (pilot)", gated by pilot decision.
7. Sidebar has two modes (workspace mode / system mode with vertical lifecycle rail). See §6.
8. People are fictional sample personas with role labels (see §4.4). Demo user = Aiko Tanaka.
9. Hero numbers (use `sys.metrics`, never hard-code elsewhere): 6 files, 38 facts, 1 conflict, 12 questions (9 required, 3 optional); 8 requirements; 24 scenarios (incl. J-01..J-04); 12 files changed; 500 sample leads; first run 23/24 passed → ISSUE-01 fix → 24/24; funnel 1,240 captured → 930 opted in → 860 in lead management → 112 at priority 80+ → 96 handed to advisors.
10. Japan and India have configured workspaces. Bangladesh and Korea appear in the market dropdown and have empty project views. No US rules (TCPA/DNC), no 555 numbers, no Rachel/David/Alex Morgan, no Singapore/APAC/US/global/Azure region names.

**Round-2 product-owner feedback (binding — read docs/design/FEEDBACK_ROUND2.md):**
11. systems.html puts existing projects first: compact workspace header, summary metrics, search and filters, card/table view, and a continue action for returning users. The empty workspace offers one create action. "How AIAE works" (six illustrated stages) and "Prepare before you start" live in collapsed native details below the portfolio; demo-tour URLs expand them so the existing spotlights remain visible. First-visit tips point at saved work and optional guidance. New systems have no preset scenarios; workflow scope comes from user inputs and context review.
12. context.html `analysis` view = "Here's what I understood from your documents": verified facts by topic + secondary "What I still need" checklist + "I've finished uploading — start the conversation". Only then the chat (`questions`) opens centre stage.
13. NO code anywhere before the first build exists — not in the explorer, not as a locked tab, not as a link.
14. Explorer = Your inputs · Created by AIAE (artifacts appear one by one; upcoming greyed) · Conversations. A Code section appears only after the first build.
15. system.html `overview` = card-based System home (landing page when opening a system): story timeline, Your inputs cards, Context package card, "Designed by AIAE" artifact cards, HTML prototype card with "View prototype ↗" (new tab → prototype.html), Conversations list, Build & release section (collapsed until plan approved).
16. Interactive Prototype makes the shared Lead Management template available for review after Solution Design and Test Cases are approved. Reviewers can launch the admin portal or lead generation form in a new tab. Request changes in either preview opens the prototype conversation for the originating project. Next records approval and continues to Synthetic Test Data.
17. `sys.sessions` (chat sessions) and `sys.artifacts` (things AIAE created) are first-class — see §4.3. Pages/jobs/checkpoint hooks must push/update them.
18. Pre-coding stages (context → requirements → data → design → prototype → plan) get the most design attention.

## 1. Files, ownership, load order

Application testing displays individual checks as they finish. Once all checks pass, Export evidence downloads the execution record as JSON from the results card and the sticky Approve action continues to Handover.

Each visible Handover artifact opens a content preview and downloads individually. Source code and the runnable prototype export as ZIP files, project documents, data and evidence as JSON, and business UAT as CSV. The document preview also downloads the selected file in its original format. Tour card downloads are labeled as samples.

Current script revision: `20261203-148`. All HTML loader links use this revision. Loader links and injected scripts use the shared script revision; stylesheet versions are independent. Bump the loader and every HTML entry point together when releasing script changes so existing browsers fetch the updated experience. Heavy rendering widgets load only on their owning pages; domain models remain shared for cross-stage approval checks. The code viewer loads a text-only reference catalog; archive-only prototype assets and binary files load when exporting the ZIP. Generated requirements include a standalone email/password authentication requirement with acceptance criteria and explicit user-scope provenance. Existing saved projects missing it receive one new draft; signed snapshots and IDs remain unchanged. Planning decomposes that requirement into registration, sign-in, sign-out and password-reset tasks. Requirements open as a table. Each editable row and its detail popup provide Edit. View details opens a centered, maximizable detail dialog with a shareable req URL, browser Back support, and focus restoration. Editing and linked source forms remain functional in the dialog. The requirement page omits the decision and supporting-information accordions. Data sources use a table with row checkboxes, Select all and a View details dialog for field definitions. Approval saves the selected source IDs; only those sources feed the mapping. Excluded records remain available for later selection. Field mapping opens in Diagram by default. Diagram and Excel view share a rectangular selector with a white background on the selected option. Both provide clickable mapping details. Both views share the mapping version and approval footer. Data flow has its own diagram and approval footer. Data flow presents the complete application journey in 16 connected steps across four sections: sign-in and intake, lead preparation, management and qualification, and consultation/reporting/sign-out. The overview uses standard process rectangles, start/end terminators and four decision diamonds, with continuous SVG arrows, labeled Yes/No branches and explicit retry/follow-up return loops. The shared diagram geometry draws connections from actual node positions and updates them on resize; a text connection list supports screen readers. Each step opens a centered detail modal with the actor, inputs, actions, output and alternative path. The diagram includes actual selected sources, failed sign-in, missing-data/consent holds, the continued-follow-up path, and explicit advisor outcome confirmation without assuming an external return integration. This is a proposed business journey; it does not change the saved technical flow, rules or execution state. The layout becomes a vertical sequence on narrow screens. Data flow and ER approval use the same open prototype review policy: known signed-in users can approve the exact current saved version with unresolved details. Each decision preserves a snapshot and its unresolved items, without fabricating contract or execution evidence. ER approval also signs off Data Design in the same action. Data flow renders saved proposal mappings, holds and exclusions with missing contract details as unresolved; rendering never changes their snapshots or review history. Prototype mapping approval records an exact snapshot and unresolved items without marking suggested connections confirmed; unresolved outputs remain held in the generated flow. Unknown source owners and other contract metadata do not block prototype source review, and approval leaves those values unchanged. Review footers use **Request changes** and **Approve**. `requestChangesSheet` opens the shared Conversation drawer with the reviewed item, stage, version and return link pinned above the composer. Drafts are isolated by item/version; submitted requests retain their linked target in the stage conversation and history. Context approval acknowledges the whole current package in one decision. A successful final approval saves its record and opens the next stage automatically, without a Continue confirmation; failed or partial decisions stay on the review page. The prototype permits any signed-in user to approve. Display terminology formatting preserves JSON action options and input bases byte for byte, so it cannot make an unchanged approval stale. Manual Solution Design, case and Plan review omit per-item contract/reviewer completion requirements under the open prototype policy; saved content, upstream approvals, current versions and actual execution/data validation remain intact. Unanswered requirement questions do not block prototype approval and remain unanswered in the approved snapshot; version, upstream and execution-evidence checks still apply.

```
index.html … change.html, prototype.html   18 thin skeletons (orchestrator, done)
assets/css/tokens.css base.css components.css diagram.css shell.css   (A2: tokens/base/components/diagram; A3: shell)
assets/css/pages/<page>.css         (page owner)
assets/js/load.js                   (orchestrator — DO NOT EDIT) injects the manifest below, async=false
assets/js/core.js                   (orchestrator wrote §2–3 base; A1 completes store/nav/actions/boot/selftest)
assets/js/a11y.js                   (A2) focus trap, roving tabindex, announce()
assets/js/widgets/icons.js          (A2) inline SVG sprite injection + AIAE.ui.icon names
assets/js/data/markets.js people.js workspaces.js agents.js glossary.js systems.js   (A1)
assets/js/data/templates.js documents.js context.js   (B2)   requirements.js data-design.js (B3)
assets/js/data/design.js prototype-screens.js (B4)   plan.js build.js (B5)   test.js uat.js (B6)
assets/js/data/golive.js ops.js changes.js (B7)               coach.js assistant.js (A3 done; C refines)
assets/js/data/tour-steps.js        (A3 skeleton with 3 steps, C writes all)
assets/js/model.js jobs.js          (A1)
assets/js/components.js chat.js     (A2)
assets/js/widgets/charts.js diagram.js doc-viewer.js flow-lanes.js   (A2)
assets/js/widgets/mapping-canvas.js erd.js (B3)  architecture.js prototype-player.js (B4)  diff-viewer.js (B5)
Page owners: B1 index systems approvals workspace system · B2 new-system context · B3 requirements data · B4 design prototype · B5 plan build · B6 test uat · B7 go-live operations change
assets/js/shell.js tour.js          (A3)
assets/js/pages/<page>.js           (page owner)
assets/js/boot.js                   (orchestrator) calls AIAE.boot()
dev/smoke.js                        headless file:// tester (orchestrator). Use it.
dev/styleguide.html (A2) dev/tests.html (A1) dev/check.js (A3)
```
Load order (load.js): core → a11y → icons → data/* (markets, people, workspaces, agents, glossary, coach, templates, documents, systems, context, requirements, data-design, design, prototype-screens, plan, build, test, uat, golive, ops, changes, assistant, tour-steps) → model → jobs → components → chat → widgets (charts, diagram, doc-viewer, flow-lanes, mapping-canvas, erd, architecture, prototype-player, diff-viewer) → shell → tour → pages/<page>.js → boot.
Every file already exists as a stub (incl. prototype.html, pages/prototype.js, css/pages/prototype.css — owner B4). **Only edit files you own.** Need a shared change? Build it locally with your page prefix and list it as a "promotion request" in your final report.

All JS: classic scripts, `'use strict'` inside an IIFE, attach to `window.AIAE`. **No** `import/export`, `type=module`, `fetch`, `XMLHttpRequest`, CDN URLs, web fonts. Must work from `file://` (double-click). Data files may only call registration helpers (§3); they must not touch the DOM.

## 2. Namespace & util (implemented in core.js — use, don't redefine)
```js
AIAE.util.esc(v)                       // HTML-escape (null/undefined → '')
AIAE.util.html`…${x}…`                 // returns SafeHTML. Interpolation: SafeHTML → as-is; Array → each item processed & joined '';
                                       // null/undefined/false/true → ''; number → String; anything else → escaped string
AIAE.util.raw(str)                     // mark trusted HTML → SafeHTML
AIAE.util.isSafe(x)
String(safe) / safe.toString()         // → html string
AIAE.util.uid(prefix) clone(o) clamp(n,a,b) pct(done,total) plural(n,'file') debounce(fn,ms)
AIAE.util.fmtDate(ts) → '5 Oct 2026'   fmtTime(ts, marketCode) → '14:20 JST'   fmtDateTime(ts, m) → '5 Oct 2026 · 14:20 JST'
AIAE.util.relTime(ts) → 'just now' | '12 min ago' | '2h ago' | 'yesterday' | '5 Oct'
AIAE.util.now()                        // Date.now(); demo clock anchor is real time
AIAE.util.qs(sel, root) qsa(sel, root) // qsa returns Array
AIAE.bus.on(evt, fn) off(evt, fn) emit(evt, payload)
```
Every `AIAE.ui.*` helper returns SafeHTML. Page `render()` may return SafeHTML or a trusted string.

## 3. Registries (core.js) — how data files and pages plug in
```js
AIAE.defineMarket(code, obj)                       // markets.js
AIAE.definePeople(arr) AIAE.defineWorkspaces(arr) AIAE.defineAgents(obj) AIAE.defineGlossary(arr)
AIAE.defineSystemSeed(spine)                       // systems.js — spine = System without stage slices
AIAE.defineTemplate(tpl)                           // templates.js (wizard templates)
AIAE.defineDocuments(arr)                          // documents.js — sample source docs {id, name, kind, bytes, market, sections:[{id,title,body}], text}
AIAE.defineContent(ref, stageKey, obj)             // stage content library; ref = 'jp-newsletter' | 'in-common' | a system id (override)
AIAE.content(sys, stageKey)                        // merged: market base lib ('jp-newsletter' for JP, 'in-common' for IN) ← sys.contentRef ← sys.id
AIAE.defineStageInit(stageKey, (sys, content, market) => slice)   // initial sys[stageKey] slice (called on seed & fastForward baseline)
AIAE.onCheckpoint(checkpointId, (sys, content, market) => void)   // stage-specific mutations applied by fastForward
AIAE.defineJob(key, {agent, title, steps:(sys,content)=>[{id,label,ms,detail}], signature?(sys), onStep?(sys,step,i,content), complete(sys,content), fail?(sys)})  // simulated agent jobs; run via AIAE.jobs.start(sysId,key)
AIAE.defineTourSteps(arr) AIAE.defineCoach(obj) AIAE.defineAssistant(obj)
AIAE.page(key, def)                                // page module (§5)
AIAE.stages / AIAE.PAGES / AIAE.routeTitle(pageKey, viewKey, sys)   // §4.1
```

## 4. Domain model
### 4.1 Stage & route registry (core.js `AIAE.stages`) — single source for rail labels, sub-steps, H1, document.title, breadcrumb, tour
| key | rail label | page | views (key: label) | gate |
|---|---|---|---|---|
| context | Context | context.html | conversation: Clarification questions · analysis: Understanding · package: Context package | context |
| requirements | Requirements | requirements.html | review: Review & approve | requirements |
| data | Data | data.html | sources: Sources · mapping: Field mapping · flow: Data flow · model: ER Diagram · cases: Test cases (flow stage 6, gate `testCases`, after the ER diagram) | data, then testCases |
| design | Design | design.html | architecture: Architecture · prototype: Prototype & versions | design |
| plan | Plan | plan.html | plan: Build plan · tests: Test scenarios | plan |
| budget | Time & budget | budget.html | budget: Time and budget | budget |
| build | Build | build.html | build: Tasks (Not started / In progress / Completed), read-only Monaco file explorer | code (automatic, local prototype checks only) |
| test | Application Testing & Handover | test.html | final: Application testing · handover: Handover pack & UAT sheet | uatRelease, golive |
| golive | Handover | go-live.html | readiness: Handover | golive |
| enterprise | MetLife delivery | enterprise.html | delivery: MetLife delivery | enterprise |
| uat | User testing | uat.html | testing: User testing | uat |
| acceptance | Acceptance | acceptance.html | decision: Acceptance | acceptance |
| monitor | Monitor | operations.html | connections: Connections · overview: Overview · health: System health · campaigns: Campaign performance | — |
Non-stage pages (`AIAE.PAGES`): index (Sign in), systems (Lead management systems), new-system (New lead management system; steps start/people/repository), system (overview: Overview · settings: Settings), workspace (Workspace settings), approvals (Approvals), admin (Conversations), boards (Azure Boards: board · work items), change (scope · build-test · user-check · release), prototype (standalone prototype viewer `prototype.html?sys=&v=&screen=&lang=`; shell:false).
`document.title` = `"<view or page title> · <system short name if any> · AIAE Lead Management"`.

### 4.2 Checkpoints (model.js; canonical order — fastForward replays up to `at`)
```
setup.created
context.analysing context.ready context.questions context.answered context.documents context.approved
requirements.review requirements.approved
data.sources data.mapping data.model data.approved
design.ready design.running design.done design.approved
plan.ready plan.running plan.review plan.approved
budget.review budget.approved
build.provisioning build.sandboxReady build.running build.review build.approved build.sandboxBuilt build.sampleDataReady
test.running test.issue test.fixed test.evidence test.approved
golive.readiness golive.confirm golive.done
enterprise.review enterprise.deployed
uat.release uat.deploying uat.testing uat.ready uat.signedoff
acceptance.review acceptance.approved
change.scope change.building change.ready change.released
```
Generic effects (model.js): `*.approved`/`enterprise.deployed`/`uat.signedoff`/`golive.done` approve that gate with the correct persona & relative time (the automatic `code` gate passes by itself once its milestones are complete, so `build.review` and `build.approved` both leave it approved); `*.running`/`*.analysing`/`*.provisioning`/`*.deploying`/`*.building` leave the stage's job `running` at step 1 (frozen if `freeze=1`); `acceptance.approved` sets `revision.live = revision.working`, `sys.status='in-use'` (monitoring opens only after acceptance; `golive.done` is the handover); `change.scope` creates CHG-01 with working = live+1. Stage owners register `AIAE.onCheckpoint(id, fn)` for slice mutations (e.g. answers filled, mappings confirmed, results recorded). Hooks must be idempotent.

### 4.3 System (state) — core fields (A1). Stage slices `sys[stageKey]` are owned by the stage's page package and created by `defineStageInit`.
```js
System = { id, workspaceId, market:'JP'|'IN', contentRef, templateId, status:'building'|'in-use',
  name, shortName, description, goal, type, journeys:[], products:[], leadSources:[], languages:[], channels:[{id,label,provider,tier:'active'|'future'}],
  handoff:{destination, fields:[]}, flow:[{id,label}], tags:{…derived}, approvers:{businessOwner,budgetOwner,dataOwner,designReviewers:[],securityOwner,prReviewer,uatTech,uatBiz,deploymentOwner,opsOwner},
  repo:{provider:'azure-repos', org, project, name, defaultBranch:'main', workBranch, status:'not-connected'|'checking'|'connected'|'error', connectedAt},
  revision:{working:1, live:null},
  gates:{ [gateKey]: {status:'locked'|'not-ready'|'ready'|'awaiting'|'approved'|'changes-requested'|'invalidated', version, approvedBy, role, approvedAt, comment, history:[]} },
  jobs:{ [jobKey]: {status:'idle'|'running'|'done'|'failed'|'cancelled', stepIndex, progress, startedAt, stepStartedAt, signature, epoch, error, steps:[{id,label,agent,status,detail}]} },
  milestones:{ [stageKey]: { [milestoneId]: number 0..1 } },   // pages update these; model computes %
  checkpoint, threads:{ [stageKey]:[Message] }, audit:[{id,at,actor:{type:'human'|'agent'|'system',id,role},action,gate,version,detail}],
  metrics:{…hero numbers §0.9}, createdAt, updatedAt,
  sessions:[{id, title, stage, view, startedAt, endedAt, messageCount, outcome, artifactIds:[]}],     // chat sessions (round 2)
  artifacts:[{id, kind, title, stage, version, status:'drafting'|'draft'|'approved'|'needs-input'|'stale', createdAt, approvedBy, href, builtFrom:[]}],  // things AIAE created (round 2)
  context, requirements, data, design, plan, build,
  build.code = { files:{[path]:{old,base,current,status,lang,byUser,byAiae}}, findings:[{id,path,line,severity,req,scenarios,title,detail,question,state,decision}], decisions:[], checks:{total,pass,failing,accepted}, analysis:{status,at,open}, override:{reason,by,at} },
  test:{caseResults:{[testCaseId]:{status:'not-started'|'in-progress'|'passed'|'failed',actual,resolvedAt}}},
  uat:{caseRecords:{[testCaseId]:{actual,comment,result:'pass'|'fail',tester,recordedAt}},drafts:{}},
  golive:{documents:[{id,name,owner,file,reviewed,reviewedAt}],released}, monitor, changes:[] }
Message = { id, at, role:'assistant'|'user'|'event', text, card?:{type, ref} }
```
Gate keys & approver roles: `context` dataOwner · `repoBaseline` prReviewer+techLead (v2.2 01c: substage marker on context — the Repository Owner and Technical Lead verify read access, the development branch, main protection and component owners on the Context package after 01b; repository verification is optional in the current prototype, without blocking business requirement drafting or Build) · `requirements` businessOwner · `testCases` qaLead+businessOwner (v2.2 02a: substage of requirements — the QA Lead approves the Positive/Negative/Boundary/Edge cases and expected results, the Business Owner confirms the outcomes; approval locks the cases (`sys.requirements.cases`, lock derived from the gate) and creates the versioned draft UAT sheet `art-uat-sheet-draft`, labelled “Draft — not executed UAT”; cases are drafted by `requirements.testdesign` once the requirements draft is ready; Data stays locked until it is approved; Plan only links to the locked set) · `data` businessOwner+dataOwner · `design` designReviewers · `arb` governanceOwner (v2.2 04c: substage that **holds the Design stage open** (`closesStage`) and blocks Plan — registration decisions EAI/DPC, RUBI, RUAI/PRA, the versioned SAD and the ARB approval record `sys.design.governance.arb` {id, conditions, scope, approver, date}; view `governance`) · `plan` designReviewers · `budget` businessOwner+budgetOwner · `preview` businessOwner (v2.2 06b/06c: substage after budget — the deployed prototype preview built by job `design.previewbuild` from verified preview grants, stored in `sys.design.preview` {version, url, digest, protoVersion, requirementsVersion, feedback}; a UI fix runs `design.previewrebuild` and bumps the version; view `preview`; blocks coding) · `code` **automatic, no approver** · `uatRelease` businessOwner+uatTech (the final test evidence) · `golive` deploymentOwner+uatTech (handover accepted) · `enterprise` deploymentOwner+securityOwner (MetLife UAT deployment) · `uat` uatTech+uatBiz · `acceptance` businessOwner+uatBiz. Gate order: context, repoBaseline, requirements, testCases, data, design, arb, plan, budget, preview, code, uatRelease, golive, enterprise, uat, acceptance. Monitoring suggestions & change scope: businessOwner (+ Compliance persona when consent/outreach changes).
Milestones (id:weight, gate always last 10 and computed from the gate):
context requiredCovered:30 analysisDone:10 questionsResolved:30 documentsChecked:20 · requirements reviewed:60 questionsResolved:30 · data sourcesConfirmed:10 fieldsMapped:15 conflictsResolved:10 protectionChecked:10 mappingApproved:15 flowApproved:15 erApproved:15 · design architectureReady:10 prototypeReady:10 commentsResolved:10 coverage:15 prototypeApproved:15 systemApproved:15 aiApproved:15 · plan planCreated:45 testsCreated:45 · budget estimateReviewed:90 · build sandboxReady:20 built:40 checksPassed:30 · test scenariosRun:30 scenariosPassed:20 issuesResolved:10 finalChecks:30 · golive readiness:90 · enterprise enterprisePr:30 enterpriseCi:30 uatDeployed:30 · uat appSetUp:20 scenariosAccepted:50 issuesClosed:20 · acceptance evidenceReviewed:90.
Stage weights for overall %: context 10, requirements 7, data 10, design 10, plan 7, budget 4, build 14, test 10, golive 6, enterprise 6, uat 10, acceptance 6. Monitor shows health, not %.

### 4.4 Seed (A1 `systems.js`, `people.js`, `workspaces.js`, `markets.js`)
Workspaces: `ws-jp-digital-sales` "Japan · Digital Sales" (market JP, instance "Japan AIAE instance") · `ws-in-digital-marketing` "India · Lead Management" (market IN, "India AIAE instance (PNB MetLife)").
Demo user `u-aiko` Aiko Tanaka — JP: requester, businessOwner, designReviewer, prReviewer; IN: viewer. Personas (sample): JP — Kenji Sato (Data Owner), Yuki Mori (Design Reviewer · Architecture), Haruto Ito (Security Owner), Daichi Suzuki (Technical UAT approver), Mei Kobayashi (Business UAT approver), Ren Takahashi (Deployment Owner), Sora Watanabe (Operations Owner), Emi Nakamura (Compliance). IN — Priya Sharma (Business Owner), Arjun Mehta (Data Owner), Neha Iyer (Design Reviewer), Rohan Gupta (Technical UAT), Kavya Reddy (Business UAT), Vikram Singh (Deployment Owner), Ananya Das (Operations Owner), Sanjay Kulkarni (Compliance).
Systems:
- `jp-newsletter` HERO — NOT in state on first run; created by the wizard (template `jp-newsletter`) or by any `?at=` fastForward. Name and short name "Lead Management". Flow: capture "Newsletter / quote sign-up" → consent "Consent check (OPT_IN)" → routing "Journey routing" → lead management "Email lead management" → priority "Priority score" → handoff "Advisor handoff".
- `jp-seminar` "Japan Brochure & Seminar Applicant Follow-up" (checkpoint data.mapping) · `jp-consult` "Japan Consultation Request Fast-Track" (checkpoint acceptance.approved; POC monitoring).
- `in-yp-lifeevent` "India Young Professional & Life Event Lead Management" (requirements.review) · `in-web2call` "India Web-to-Call & Face-to-Face Fast-Track" (test.issue) · `in-senior-dormant` "India Senior Customer & Dormant Lead Revival" (golive.done + a pending Hindi-language suggestion).
Session: `{signedIn, userId, workspaceId, rememberWorkspace, firstRun:{welcome:true, coach:{}}, lastVisited:{sysId,page,view,at}, prefs:{sidebarCollapsed}, tour:{active,index,track}}`.

### 4.5 Delivery lifecycle v2.1 (aligned with *AIAE Complete Delivery Lifecycle Flow v2.1*)
The flow has 17 stages; the prototype shows them as 12 gated stages plus Monitor and the improvement loop. Where they differ:

| Flow stages | Prototype |
|---|---|
| 01–05 context, requirements, data, design, plan | Same stages. **Data** is three designs (field mapping, data-flow diagram, ER diagram) and **Design** is three approvals (prototype, system and infrastructure architecture, AI architecture). Each is its own artifact status; its sign-off milestone (`SIGNOFF_MILESTONES`) is cleared when the stage is reopened. The stage gate opens only when all three are approved. |
| 06 time and budget | `budget` stage, `AIAE.budgetLib` (data/budget.js): typical time from the plan estimates, cautious time = typical × 1.4 (stated as an assumption), dev-container hours, five cost lines (container compute, MetIQ tokens, security tooling, registry and other services, paused storage after handover) **priced by AIAE** from the plan and its sample rate card, each a low-to-high range with its basis. **Nobody types a rate in**; the Business Owner and Budget Owner approve or request changes. Estimates, not a promise (no guaranteed completion date). |
| 07–09 code, PR checks, CI | One pipeline per coding task (`AIAE.buildPipeline`, data/build.js; job `build.pipeline`): branch, PR checks, automatic merge, CI image. A blocking finding fails the task; fixing it re-runs the pipeline. |
| 10–11 dev environment, task tests | Dev environment and sample data views; each task shows its tests from `sys.test.results`; Azure Boards moves its ticket. |
| 12 final system testing | `test` view `final` (job `test.final`): regression, complete journeys, integrations, accessibility, security, recovery, and a requirement traceability table. Gate milestone `finalChecks`. |
| 13 handover | `golive` stage. Nine release documents (delivery record with PR links, image digest and dev cleanup; UAT sheet and deployment guide; known limitations and required access; plus the runbooks). Accepted by the Deployment Owner and the QA and UAT lead. |
| 14 MetLife delivery | `enterprise` stage (`AIAE.delivery`, data/delivery.js). MetLife confirms its PR checks, CI build and UAT deployment one at a time; AIAE records who and when. The image digest is derived from the system and its version. |
| 15 UAT | `uat` stage, after the MetLife deployment. Cases are Pass, Fail or Blocked (Fail and Blocked need a comment; Blocked stops sign-off). A non-pass creates a linked Azure Boards bug for the same requirement. |
| 16 acceptance | `acceptance` stage. Accept, or defer or reject with a required reason; remaining defects and tickets in Review are shown. **Only a person closes tickets**: accepting closes the ones in Review. Monitoring opens (`revision.live`, `status='in-use'`) only here. |
| 17 improvement | Monitoring suggestions carry a signal (journey issue, drift, performance opportunity), their supporting evidence and the **read-only** sources they came from. Approving one adds a new requirement linked to the suggestion (`change.requirement`, numbered after every existing requirement), returns to Requirements and starts a change on a new version. The change has no human code review either. |

**Automatic gate.** `AIAE.GATES[k].auto === true` means no approver: `refreshGates` approves the gate when its milestones are complete (`g.auto`, `approvedBy: null`). Only `code` is automatic. A person can't sign it, and reopening it clears `checksPassed` so the checks run again.

**Azure Boards** states are To Do, In Progress, Review, Closed (derived from the lifecycle). Per-task tickets exist from plan approval; UAT bugs are created from non-passing cases.

**Copy rules:** the user-requested dataset stage is named "Synthetic Test Data". Use "sample data" for walkthrough fixtures, and "monitoring and outcome data" instead of "telemetry".

## 5. Page module contract
```js
AIAE.page('context', {
  stage: 'context',              // omit for non-stage pages
  requiresSystem: true,          // uses ?sys= (falls back to session.lastVisited.sysId; else go systems.html with toast)
  views: { analysis: { render(ctx){ return html`…` }, mount(ctx, el){}, status(ctx){ return 'done'|'current'|'available'|'locked' }, locked(ctx){ return null | 'Unlocks when …' } }, … },
  defaultView(ctx) { return 'analysis' },   // explicit ?view= wins
  actions: { 'answer-question'(ctx, el, ev) { ctx.store.commit('Answer', s => {…}) } },
  forms:   { 'add-source'(ctx, formEl, data, ev) {} },
  onLeave(ctx) {}
});
ctx = { state, session, sys, ws, user, market, params, view, sim, content, store, nav, ui, lifecycle, jobs, chat, rerender() }
```
- Shell renders the frame and calls the view's `render` into `<main id="main">`, then `mount`. `ctx.rerender()` re-renders shell regions + view, restoring focus & scroll (store.commit schedules this automatically).
- Locked views (by deep link) render `ui.lockedState({reason, href})` — never redirect.
- `sim` param: `loading` → page shows skeletons; `empty` → empty state; `error` → error state with Retry. Every view must honour these.
- Events: delegated. `data-action="name"` (+ `data-*` attrs, read via `el.dataset`), `data-form="name"` on `<form>` (submit → `forms[name](ctx, form, Object.fromEntries(new FormData(form)), ev)`). Lookup: page actions → shell actions → `AIAE.actions` (global: nav, toggle-drawer, open-sheet, close-overlay, tour-*, reset-demo, sign-out…). No inline handlers. Links between pages are real `<a href="${ctx.nav.href(…)}">`.
- Every control has an action/href/submit or is disabled with a reason (`disabledReason`).
- Add `data-tour="<key>"` to the elements listed in §8 for your page.

## 5b. Work tracking retired — 17 November 2026

The receiving developer confirmed the senior's decision to remove Azure Boards. No board navigation, ticket controls, access request or coach/tour steps remain. `boards.html` is a read-only retirement notice for old bookmarks. Historical `sys.boards` records and dormant compatibility helpers are preserved; they are not part of the active UI or an integration.

The active AIAE journey has ten stages, Context through Application Testing & Handover. The current catalog provides Full demo, Business, Technical and QA tracks, with market-specific application steps and a shared T56H finish. MetLife handles production delivery, business UAT, acceptance and deployment externally. Legacy external routes remain outside the active navigation and tour. Historical screens 1–25 are in scope; 26–30 are not tour-coverage obligations. Stage percentages and the delivery playbook use the ten active stages.

## 5c. Administrator and Conversations (data/admin.js, pages/admin.js)
Sign-in requires an email address and password. Public sample accounts are Aiko Tanaka (`aiko.tanaka@example.com`, `u-aiko`) and Ishaan Verma (`ishaan.verma@example.com`, `p-admin`, `person.admin === true`, workspace role `admin`), both with password `Demo123!`. Demo accounts lists the credentials without bypassing the form. Email matching is case-insensitive; invalid credentials do not change the session. Only the selected identity is stored in `session.userId`; passwords are never stored. Validation is local sample behavior, not production authentication. The administrator lands on `admin.html` ("Conversations"), which only administrators can read; everyone else sees an explanation. The page is read-only: it merges `AIAE.adminConversations` (sample chats by named people, `{ id, sys, stage, person, task?, messages:[{role,text,ago}] }`, shown even before the system exists in saved work) with live chats from `sys.threads`, grouped per person, system and stage. `chat.send` stamps `by: ctx.user.id` on every user message so live chats are attributed. Filters use `?who=&sysf=&stagef=&q=` (not `sys` or `stage`, which navigation owns); `?c=` selects a conversation. Admin sees an extra "Conversations" item in the workspace sidebar.

## 6. Shell (A3) — regions and behaviour
App bar 48px · sidebar (248 / 56 rail ≤1279) · system header 56px (system pages) · page tabs/view steps 44px (sub-views of current stage, rendered by shell from page views) · main · optional sticky decision bar (rendered by page via `ui.gateBar`) · right drawer (Ask AIAE 400 | inspector) · left explorer drawer 300 (collapsed by default; sections Your inputs · Created by AIAE · Conversations; a Code section appears ONLY once sys.build.runs has entries — never shown or locked before) · Demo tour pill (bottom-right) · `#overlays`.
Workspace-mode sidebar: Systems, Approvals (count), Monitoring, Workspace settings. System-mode sidebar: "← All systems", mini system card (name, market chip, overall % bar), lifecycle rail (13 stages, ring icon + label + % / "Needs you" / lock; current stage expands its views as sub-steps), footer: Files, Settings.
App bar: sidebar toggle · MetLife mark + "AIAE Lead Management" · workspace switcher · search (systems, AI documents, requirements in current workspace) · "Demo environment" badge (popover: "Sample data only. Nothing connects to MetLife systems or customers.") · Approvals bell · Help menu (Getting started checklist, Show tips again, Glossary, Keyboard shortcuts, Reset demo) · avatar menu (name, role in workspace, Sign out).
Index page (sign-in, workspace picker) has NO app shell.

## 7. Components (A2 `AIAE.ui`) — signatures
`icon(name,{size,label})` · `button({label,variant:'primary'|'secondary'|'tertiary'|'ghost'|'danger',size:'sm'|'md'|'lg',icon,iconRight,action,href,data:{},type,disabled,disabledReason,tour})` · `tag({label,kind:'market'|'channel'|'product'|'journey'|'flow'|'status'|'req'|'ai'|'neutral',tone,tier:'future',icon,title})` · `marketTag(market)` · `reqChip(id)` · `sourceChip(cite)` · `statusChip(status)` · `factChip(kind:'document'|'confirmed'|'assumption'|'open', cite)` · `avatar(person,{size})` · `personChip(personId, role)` · `card({eyebrow,title,subtitle,body,footer,actions,href,tone,tour,className})` · `kpiTile({label,value,delta,deltaTone,spark,href,hint})` · `progressBar(pct,{label,tone})` · `progressRing(pct,{size,tone,label})` · `stepper({steps:[{key,label,status,pct,href}],variant:'wizard'|'mini'|'vertical'})` · `tabs({items:[{key,label,href|action,count,description}],active,label})` (overflow → "More ▾"; never horizontal scroll) · `segmented({name,items,active,action})` · `table({caption,columns:[{key,label,align,width}],rows,empty})` · `timeline(items:[{label,status,detail,time,agent}])` · `checklist(items:[{label,ok,detail,href}])` · `flowStrip(flow,{current,size:'sm'|'md',interactive})` · `emptyState({icon,title,body,actions})` · `skeleton({kind:'card'|'table'|'tiles'|'text'|'canvas',count})` · `errorState({title,body,retryAction})` · `banner({tone:'info'|'success'|'warning'|'danger'|'ai',title,body,actions,dismissAction})` · `lockedState({reason,href,hrefLabel})` · `agentCard({job,title,agent,description,cancelAction,result})` · `questionCard({q,index,total,answerAction,skipAction})` · `citation(cite)` · `whatToCheck(items)` · `input/select/textarea/toggle/checkbox/radioGroup/chipSelect/timeRange/numberStepper({name,label,value,options,help,error,required,disabled,…})` · `dropzone({id,accept,multiple,label,help,action})` · `fileRow({file,status:'missing'|'uploading'|'checking'|'ready'|'unreadable'|'described'|'skipped',actions})` · `peoplePicker({name,value,role,people})` · `gateBar(ctx,gateKey,{summary,readiness:[{label,ok,href}],primaryLabel,secondaryLabel,approveConfirm:{body,startsNext}})` · `requestChangesSheet(ctx,gateKey,{targets,prefill})` · `editGuard(ctx,gateKey,{what})`→Promise<boolean> · overlays: `modal.open({title,body,primary,secondary,size})`→Promise · `confirm({title,body,impact,confirmLabel,tone})`→Promise<boolean> · `sheet.open({title,body,width,side})` / `sheet.close()` · `toast({tone,text,action})` · `coach.show(key)` · `popover(anchorEl, html)`.
Chat (`AIAE.chat`): `thread(ctx,{stageKey, messages, emptyTitle})`, `composer({placeholder, action, attach})`, `analysisCard(…)`, `quickReplies(chips, action)`, `reply(ctx, stageKey, text)` (rule-based reply from assistant.js, never approves).
Widgets (`AIAE.widgets`): `charts.sparkline/line/bars/funnel/ring`, `diagram` (pan/zoom/fit container, ports, bezier & orthogonal routing, min-text guard), `docViewer.open(docRef,{section,cite})`, `flowLanes.render(el,spec)`, `mapping.render(el,data,opts)`, `erd.render(el,entities,opts)`, `architecture.render(el,view,opts)`, `prototype.render(el,screens,opts)`, `diff.render(el,files,opts)`.

Approval behavior: `gateBar` records the decision directly and may run `afterApprove`; it never opens a confirmation modal. `withApprovalLock(ctx,gateKey,action)` prevents duplicate in-flight decisions. Context Package, Data, Architecture, Prototype, Code changes, Evidence, User testing, and Go Live use the same direct behavior.

## 8. Required `data-tour` keys (render these exactly)
The tour renders the shared `team-handoff` target when a walkthrough passes to another team.
The Design IT request walkthrough also requires `it-ticket-content` on the copyable prepared text and `it-approval` on the human approval form.
index: index-page-intro, login-form, workspace-cards · systems: systems-page-intro, how-it-works, prepare-checklist, welcome-cards, system-card, continue-row, kpis · new-system: setup-page-intro, start-checklist, setup-questions, flow-preview, channel-chips, approvers, repo-card · system: system-page-intro, next-step, story-timeline, inputs-cards, context-card, artifacts-cards, prototype-card, sessions-list, repo-settings · prototype: prototype-app, prototype-banner · approvals: approvals-list · admin: admin-list, admin-transcript · workspace: members · context: context-page-intro, context-contents, pending-inputs, clarification-form, analysis-timeline, context-package, still-need, what-i-found, question-card, context-panel, inputs-strip, ai-docs, doc-viewer, context-gate, intake-trust, intake-quarantine, context-approval-record, repo-baseline · requirements: requirements-page-intro, req-from-monitoring, req-card, open-questions, request-sheet, decision-bar, cases-list, cases-decision, cases-lock, uat-draft · data: decision-bar, mapping-list, data-flow-contracts, data-page-intro, data-source-readiness, mapping-buildability, source-grid, discovery-panel, mapping-canvas, mapping-inspector, unmapped-tray, lead-flow, erd, protection · design: preview-page-intro, design-page-intro, design-preparation, design-history-control, design-review-summary, design-inputs, agent-cards, arch-tabs, arch-canvas, node-inspector, prototype-versions, prototype-chat, open-prototype, coverage-matrix, design-gate, access-register, it-requests, arb-registration, sad-prep, arb-record, arb-decision, preview-build, preview-approval · plan: plan-page-intro, plan-dependencies, plan-risks, plan-review-preview, agent-cards, requirement-plan, scenarios, decision-bar · build: build-runtime-steps, build-page-intro, safety-facts, provisioning, guardrails, platform-guardrails, task-timeline, change-cards, diff, build-sandbox, sample-data-generator, code-editor, ai-review, ai-finding, ai-checks · test: handover-package, handover-decision, test-page-intro, scenario-progress, verdict, results-table, issue-decision, evidence-toc · uat: release-stepper, test-app, uat-scenarios, uat-issues, signoff-panel · go-live: handover-package, golive-decision, golive-activation · operations: monitoring-list, monitoring-handover, monitoring-connections, live-environment, live-setup, health-banner, funnel, pipeline-map, campaign-funnel, suggestions, rec-drawer · change: change-chat, change-design, change-uat-tech, change-uat-biz, what-changes, change-results, release-panel · shell: lifecycle-rail, region-indicator, approvals-bell, ask-aiae, explorer, demo-badge.

## 9. Visual rules (A2 defines, everyone follows)
CSS `@layer tokens, base, components, diagram, shell, pages, theme, utilities;` declared first in tokens.css; each file wraps in its layer. Class prefixes: `c-` components (A2), `d-` diagram/widgets, `s-` shell (A3), `p-<page>-` pages. Use tokens only (`var(--…)` from design_visual_system.md §1). **No `!important`. No inline `style=""` except CSS custom properties (`style="--pct:42%"`). No emoji or glyph icons (✓ ⚠ ⟳ ○ 📎 …) — use `ui.icon`.** Min text 12px. Colour rule: AI proposes = violet (`--ai-*`), people decide = blue (`--primary`), approved = green (`--success-*`). Focus-visible ring everywhere. Respect `prefers-reduced-motion`.

## 10. Messaging rules (everyone)
"AIAE Lead Management" product name; "lead management system" never "project"; "Version 1" never "working v1/revision"; "Synthetic Test Data" for the dataset stage; "sample data" for illustrative fixtures; "user testing" (UAT once in parentheses); "priority score (rule-based)" never intent/propensity; "monitoring" never telemetry; "Ask AIAE to redo" never regenerate. AIAE speaks as "I" in chat, single persona, no fake user turns, chat starts empty per stage. Times carry JST/IST; dates "5 Oct 2026". Laws never stated as fact ("Japan privacy rules — confirm with Compliance"). Unconfirmed rules "(proposed)". Every primary button = verb + object; subtitle says what happens next. Errors: what happened → why → one action. Avoid gendered pronouns for personas (use names/roles).

## 11. Definition of done (every package)
- `node dev/smoke.js --port <yours> <every view/state URL you own>` → all `ok: true` at 1440×900 and `--width 1024 --height 768` (no console errors, no exceptions, no horizontal overflow, no external requests, selftest clean).
- Every view reachable by URL incl. `sim=loading|empty|error` and relevant checkpoints `at=`.
- No dead controls; no inline styles; no `!important`; no emoji; Japan/India only; messaging rules.
- Look at your screenshots (`--shots dev/shots/<pkg>`) and fix anything that looks broken, cramped, misaligned or unprofessional.
- Final report: files written, URLs verified, known gaps, promotion requests.


## Project setup: stage approvers and GitHub PAT — 25 November 2026

Approvers can be assigned individually to Context, Requirements, Data, Design, Plan, Development checks and Handover, with the same person reused across any stages, or one approver assigned to all seven. `sys.stageApprovers` records the effective stage-to-person map separately from role/contact defaults. Automated Build/CI checks remain automatic. Assignments choose who can decide; they never approve work or remove evidence requirements. Existing systems without stage assignments retain their role-based behavior. Changing a stage assignment from system settings reopens affected approvals.

The GitHub setup uses owner, repository, default branch and a masked PAT field. Tokens stay in the submitted form only and are cleared before any state commit; neither token values nor live GitHub verification are recorded. Fine-grained permission guidance follows [GitHub's PAT documentation](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens).

Understanding (2026-11-25): the page is a detailed reading document with a table of contents and final Request changes / Approve actions. Its summary and sections derive from saved clarification answers. Reference statements require a supplied source; uploaded text appears as a labelled excerpt, and skipped questions remain open. Understanding approval records the assigned Context reviewer's decision for the exact current inputs and document; later edits make that decision stale. It does not approve the Context Package or release another stage. Change requests and prior approvals remain in local history. Source metadata and follow-up editors remain available under Context Package input review.


## November 2026 lifecycle update

The active sidebar and progress calculation use this order: Context → Requirements → Data Design → Solution Design → Test Cases → Interactive Prototype → Synthetic Test Data → Implementation Plan → Build → Application Testing & Handover. The project lifecycle ends at Handover. Older enterprise delivery and operations records remain available as reference routes.

Architecture sign-off requires the current approved Requirements and Data Design, requirement coverage, system/infrastructure review and AI review. It does not require test cases or prototype approval. Test Cases are a separate stage and bind their versions to approved architecture. Prototype approval binds the current screens, cases, architecture, reviewer and outstanding change state.

Synthetic Test Data reads included columns, types, required/nullable decisions, primary/unique keys and relationships from the current ER model. Business tables default to 50 rows (minimum 40); smaller authentication/reference tables default to 4 (minimum 1). These table classifications and counts are editable. No auth table is invented if it is absent from the ER diagram. JSON table datasets and per-table CSV/JSON arrays create versions; uploads retain other current tables. Both paths require explicit validation. The validator checks tables, columns, required values, types, PK/unique constraints and foreign keys. Successful validation and the actual assigned reviewer's decision are required before planning. Dataset content, configuration, ER, prototype or reviewer changes invalidate approval. Earlier versions and approval history are retained.

The 9 human-reviewed stages accept the same reviewer for all stages or different reviewers per stage. Build keeps its automatic evidence gate. Saved wizard and project assignments gain the three new reviewer entries without resetting existing work. The seed fingerprint remains compatible with the preceding version.

The Handover tab within Application Testing & Handover exports a JSON pack and a CSV Business UAT sheet when candidate-bound execution and final evidence are available. Expected outcomes are retained and actual business results remain blank. This static prototype has no execution adapter, so it does not claim actual builds, CI, task PRs, merges into `development` or regression runs. Demo tours are read-only illustrations.

New page tour keys: `cases`: data-page-intro, cases-list, cases-decision; `interactive-prototype`: prototype-workspace, prototype-decision; `synthetic-data`: synthetic-preview. Test Cases reuse the shared generation and approval model with a dedicated responsive review layout.


### Overall understanding and Context Package approval basis

Understanding is a continuous project brief with a TOC: intended application, objective, people, release boundaries, end-to-end behaviour, source fields, integrations, contact rules, handoff, product content and acceptance. It uses eligible supplied documents and saved clarification answers. Missing or unclear responses generate explicit working assumptions; clear answers do not. Document conflicts remain open decisions rather than silently selected policy. Held sources are excluded. The document has only Request changes and Approve at its end.

An Understanding approval stores its immutable detailed document, input basis, reviewer and version number. The Context Package job requires that current approval and drafts its overall summary, workflows, controls, integrations, implementation scope and assumptions from that exact snapshot. Drafting may preserve open decisions; package release still requires its separate review and approval. Input or answer changes make the Understanding and dependent package stale. An older package remains in history and cannot be silently rebound to a later approval.


Application Testing & Handover is one final lifecycle stage (`test`), with regression, final regression, evidence and handover tabs. The evidence gate (`uatRelease`) and candidate-bound handover decision (`golive`) remain separate decisions; the latter holds this stage open until approved. The combined stage uses its assigned `test` reviewer for both decisions. Existing handover records and legacy assignments remain in history; saved `go-live.html` links redirect to `test.html?view=handover` with their project parameters retained.


Temporary prototype approval policy: `AIAE.prototypeApprovalsOpen` is enabled in core. Any known signed-in user can record the current pending sign-off, including a user who is not assigned to that stage. Assignments remain in place and in review bases; historical records validate the actual signer under the active policy. Version, review-completeness, upstream approval, validation and candidate-evidence checks still apply. Read-only tour decisions remain separate from saved work. Set the flag to false to restore assignment restrictions.


Context shows Clarification questions and Review. Core clarifications carry an asterisk and need a response. Optional blanks and unknown responses remain unresolved. Review links to the Context Package and exports its current snapshot as JSON. Direct package links remain valid. The Review and Context Package decision bars stay at the bottom while scrolling. Open input questions, missing-input responsibility forms and policy decisions are answered in Clarification questions. Context review requests create recorded follow-up questions there; their answers feed Understanding, and changed decisions require renewed Understanding approval before a new package is generated. Existing package versions remain immutable. Repository baseline verification is optional in this prototype; Requirements starts automatically from the current approved Context Package. The terminology release uses Lead Management while retaining existing route IDs and saved records from seed `2026-10-05-india1.55hwaj`.

Requirements use a capability list and a single story detail panel. Each record retains its ID, description, acceptance criteria (one testable outcome per line), dependencies, ownership and approved source links. Implementation tasks are displayed only from an actual Plan version and linked through `task.reqs`; no tasks are shown as generated before that version exists. New requirements versions preserve earlier snapshots and edits. Prototype approval reviews the complete version without requiring a separate acknowledgement for each story; unresolved decisions and changed context still block approval.

Requirements source eligibility follows Context approval policy: in the prototype, absent source metadata that matches the approved snapshot remains eligible without modifying that snapshot. Changed permissions, versions, missing sources and unreadable or held inputs remain blocked. Outside the prototype policy, recorded permitted use remains required.

Temporary prototype setting: `AIAE.repositoryBaselineRequired = false`. Repository verification does not block Build, appear as required board work, or contribute to pending approval queues. Existing repository evidence and approval records remain intact; the interface labels an unverified record Optional. Exact source snapshots for patches and execution-evidence checks retain their existing behavior.

Shared stage loading: approval clicks show a non-interactive busy state before the decision runs; successful stage navigation retains that loader until the destination renders. Every page has an initial loading card, followed by its existing preparation progress when needed. Loading does not add approvals or manufacture execution results.

The prototype ER view contains the connected entity diagram and a single Request changes / Approve footer. PK/FK badges, field types and personal-data markers are visible on the cards; field selection opens read-only details without changing the saved schema. Approval records the exact current proposal and advances to Solution Design.

Data Design tabs follow the lifecycle registry: Sources, Field mapping, Data flow and ER Diagram & approval. Test Cases is a separate lifecycle stage; legacy direct cases links remain compatible. Approved Data Design opens its ER diagram by default.

Opening Solution Design starts its architecture preparation job automatically when current Requirements and Data Design are approved and no prepared architecture exists. Saved drafts are reused; failed or cancelled runs expose an explicit retry instead of an idle loading screen. Generation does not approve the draft.

Solution Design has two connected architecture diagrams: Infrastructure and AI. Infrastructure is the default, including old System-view links. Layered component cards use labeled arrows and share one Request changes / Approve footer for the current Design version. Application access uses email and password. Infrastructure services remain proposals; the AI diagram describes engineering-artifact generation with grounded evidence, validation and human review. Component details and full-screen viewing do not modify saved Design snapshots. Change requests link to the selected architecture kind and version.

The AI architecture explicitly shows the LangGraph orchestrator dispatching six specialist agent groups across discovery, data/schema, architecture/prototyping, planning, coding, and review/testing. Group details use the existing agent registry to list each agent and its responsibility. Agents share approved evidence and model access; human approval remains separate from agent execution.

The architecture screen always uses the diagram presentation, independently of the approval policy. Legacy architecture prose, AI-limit forms, access notices, coverage lists, review instructions, comment forms and duplicate sign-off panels are not rendered on this screen. The selected Infrastructure or AI diagram retains its single Request changes / Approve footer; saved model settings, feedback, coverage records and approval snapshots are preserved.

Test Cases use searchable accordion rows with requirement and type filters. Expand all and Collapse all apply to all matching cases on one page. Edit opens the case popup with editable fields. Saving an edit or confirming a deletion creates a new case-set version. Demo changes stay within the walkthrough. Historical versions display the exact signed snapshot and remain read-only. The prototype allows a signed-in user to approve the current case set while mandatory/applicability decisions remain unresolved; approval preserves those pending fields without marking them complete. Strict review mode retains those checks.

Shared detail dialogs use a centered layout with Maximize / Restore and Close controls. Resizing preserves input values; the header and review actions remain visible while the body scrolls. Native dialog focus trapping, Escape dismissal, validation and the existing modal/sheet APIs remain intact. Small confirmation prompts omit the resize control.

The shared Lead Management template opens with `experience=template` for every project and uses the Japan sample scenarios. The older Japan link also works: `prototype.html?sys=…&experience=japan` opens the Japan workspace using the supplied `lead_nurturing/metlife-frontend` as its local visual and scenario reference; the reference project is unchanged. The prototype reuses its brand, login and sidebar imagery and includes S1–S7, Japan A1/A2/A3/A4/A5/A6/A8/A9/A10/A11 responsibilities, all G1–G5 human reviews, and all 14 lead management capabilities from the supplied gap analysis. Scope and agent pages distinguish Japan agents, human gates and added lead management responsibilities. Standard connected arrows show the main path and revision, cadence, no-sale and S4 revival return paths. G5 can promote a borderline supplied score to handoff or hold for nurturing without altering that value. G4 records an accepted handoff; a separate application with checks and a policy reference records a sale. S7 consultation requests without captured email use evidenced callback permission and skip the email path.

The interactive review stage automatically prepares one version per current architecture/case basis. Embedded product frames do not persist the project store on boot; this prevents child/parent storage reload loops and preserves approval state. Sample business actions use a separate per-project/per-prototype session-storage sandbox. They simulate contact, AI agents and outcomes locally; no production auth, model, email or CRM APIs are called. The step selector covers sign-in, dashboard, capture, leads, identity, consent, campaigns, reviews, agents, advisor allocation, applications, revival, customer journeys, reporting, activity and regional controls. Legacy explicit screen links remain compatible.

Japan lead detail follows the local frontend reference: a left column for lead summary, survey / signals and source / consent / ownership; a right column for current status, quick details, agent progress, activity and communication history. Read-only email details and agent/gate details open in the shared centered modal. Gate explanations are collapsed on the Agents screen; the full scope reference is available as a secondary route and is omitted from primary product navigation and the step selector.

Japan product reviews contain the original G1–G5 decisions. Missing supplied scores are source-data holds, not an INPUT review or manual score-entry form. Existing saved Score review states migrate to Awaiting score; supplied values remain unchanged.

Synthetic Test Data offers ER-based generation or uploading existing JSON/CSV records. On entry, a ready project without a dataset receives the default generated dataset (50 business / 4 auth or reference rows). Existing versions are preserved. Generation and upload automatically run the shared ER validator; preview and one Request changes / Approve footer replace editable generation setup and manual validation. Single-table uploads preserve other current tables.

Synthetic Test Data options are **AIAE generated** and **Upload and use existing**. Upload supports Excel `.xlsx` / `.xls`, CSV and JSON through the same validator and version history. Excel uses local SheetJS CE 0.20.3 (`assets/vendor/sheetjs`, Apache-2.0; source: https://cdn.sheetjs.com/xlsx-0.20.3/package/dist/xlsx.full.min.js) loaded only on this page, with no runtime network request. Multi-sheet workbooks match ER table IDs or labels; one unnamed sheet uses the selected table. First-row headers must be unique; malformed files, unknown sheets, oversized files and sheets above 1,000 data rows are rejected before persistence.

Implementation Planning shows only the plan: phase-filtered task cards with estimates and linked requirement IDs. Selecting a task opens its details in the project sidebar. Request changes opens a conversation in the same sidebar for that task and plan version. Reviewers can return to task details while writing a request. Test scenarios, case coverage, contract-entry panels and secondary risk/dependency tabs are omitted. Existing saved task contracts, cases, version snapshots and exact-version approval checks remain unchanged. The legacy `view=tests` route renders the same plan. One Request changes / Approve footer uses the linked conversation and automatically advances to Build after successful approval.

Synthetic Test Data registers only the Dataset view. The retired `view=review` URL falls back to Dataset instead of appearing as a duplicate navigation tab.

Plan tasks carry versioned `implementation` briefs: scope, ordered implementation steps, named libraries with purposes/source, proposed code areas, integration boundaries, expected outputs, task acceptance and linked requirement context. Briefs reuse the supplied Japan React/FastAPI/LangGraph stack; proposed additional tools are explicitly identified and package versions remain bound to target lockfiles. Data loading uses the approved Synthetic Test Data snapshot instead of assuming 500 records. Older plans gain a new enriched draft once when opened with ready inputs; prior task snapshots and prior approval records are preserved. The task sidebar renders the persisted brief, including auth registration/sign-in/sign-out/reset tasks. No case/scenario panels are added to Planning.

### Local Build and artifact delivery (2026-11-25)

Build starts automatically after the current Plan, prototype and dataset approvals. The dependency scheduler runs up to three independent browser workers; a dependent task waits until all prerequisites have passed. Task status is driven by actual mapped assertions, never elapsed time. Unknown tasks and failed checks do not complete. Stop pauses the run; Build all tasks resumes. A source/input change requires fresh results. Earlier runs are retained.

`data/delivery-runtime.js` contains the executable browser-prototype domain and checks; `data/delivery-build.js` records SHA-256 source-bound results and final regression. These checks do **not** execute the supplied React/Python reference application, production CI, external services, security scans or Business UAT. Exported evidence explicitly records those scopes as not run.

`widgets/delivery-code.js` lazily loads local Monaco 0.58.0 (MIT) with a standard expandable `frontend/`, `backend/` and `prototype-runtime/` explorer. `data/delivery-artifacts.js` uses local JSZip 3.10.2 (MIT/GPLv3 dual license) for the handover ZIP. Licenses are retained under `assets/vendor/`. No CDN is used. Regenerate `assets/bundles/delivery-sources.js` with `python3 dev/package-delivery-sources.py` after source changes. The bundle includes the available Japan reference sources plus the interactive prototype, excludes credentials/runtime data/dependencies, and is only loaded for code browsing or ZIP export. Original uploaded source-document bytes are not available in localStorage; the source register records that limit. Business UAT actual results and sign-off remain blank.

Verification: `node --test dev/delivery-experience.test.js` (requires the local server on port 5175) and `node dev/check.js --quiet`. The browser checks cover dependency ordering/parallelism, a real failing assertion, stale evidence, automatic progression, Monaco folder navigation at desktop/mobile widths, final regression approval, and ZIP contents.


### UI modernization (25 November 2026)

Shared semantic colors, control heights, typography and radius values live in tokens.css; theme.css applies the common visual hierarchy. Stage guidance scrolls with the page; only the project header and tabs remain sticky. Project creation uses the workspace shell without an existing project's progress. Source selection is a separate labeled checkbox beside the native disclosure. Diagrams provide persistent Fit/Zoom/Reset/Fullscreen controls with keyboard panning and focus inspection. Understanding has a native, collapsed mobile table of contents. Synthetic previews paginate all rows and validation messages link to affected records. Japan mobile navigation includes a visible More disclosure; KPI summaries are compact and dark-theme surfaces use semantic foregrounds. These presentation changes do not alter authentication, APIs, approval policy, saved snapshots, or local test execution.


### Four stakeholder tours (26 November 2026)

The tour catalog supports exactly `full`, `business`, `technical` and `qa`. Each itinerary selects stops from a shared catalog. The 26-step Full demo offers an interactive preview in the Interactive Prototype stage and continues to prototype approval. All four itineraries let users explore the application independently of guided stops. Full, Business and QA offer separate portal and lead form launch buttons at Interactive Prototype. Technical offers the preview at Handover. Earlier guided application links resolve to Interactive Prototype for Full, Business and QA and to Synthetic Test Data for Technical. `tourId` remains the stable step identifier, `tour` carries the catalog index and `track` is carried through every navigation. Next, Back, chapters, restart, counters and preview lifecycle progress use the filtered track. Switching audiences preserves the selected project and uses the current step when available, otherwise the next relevant step.

Delivery tour snapshots use an isolated, explicitly labelled sample runtime and dataset. They illustrate running, failed, passed, evidence and handover states, without writing saved Build runs, approvals or execution evidence. Export and approval mutations stay disabled in preview. Preview modes must not replace normal Build or testing guards. The Japan application is routed with `experience=japan` and `jpScreen`; its G1–G5 decisions and operational pages are available in the interactive preview.

Tour keys added: prototype `jp-gate-G1` through `jp-gate-G5`, `jp-account`; cases `cases-page-intro`; synthetic-data `synthetic-upload`; build `build-code-browser`; test `handover-code`, `handover-documents`, `handover-data`, `handover-evidence`, `handover-prototype`, `handover-uat`. Explore actions open existing read-only details and previews; closing them returns to the guide.

Tour restart and the legacy `tour-reset` action restart the selected read-only walkthrough without clearing saved browser projects. First-time viewing also opens an isolated preview. Tour options do not offer a destructive data reset.

Japan clarification questions include the original six and six additional process questions (twelve total). Existing answers and prior revisions are preserved when the questionnaire is upgraded. New answers feed the relevant Understanding sections; skipped answers remain explicit unknowns.

### Log-backed improvements (2 December 2026)

`improvements.html?sys=…` is a non-lifecycle project page with **Technical logs** and **Business logs** tabs. The project sidebar exposes one **Logs & recommendations** link in the **Improvements** section after Lifecycle for every audience. Each tab asks only for a file; **Upload and analyze** saves it under its filename and produces recommendations on the same page. Upload history is collapsed. Existing unclassified logs and reports appear under Technical logs; old report links still resolve to the appropriate tab. Reports and uploads are filtered by type. Technical analysis covers service and validation issues; business analysis also covers overdue follow-ups and journey drop-offs. Shared identity, consent and advisor signals remain available. Previous imports without a report can still be analyzed from upload history. `data/improvements.js` loads only on that page. Imports accept text, CSV, JSON and JSONL (250 KB / 2,000 records each, 1 MB per system) and retain source text in browser storage. Analysis uses explicit local signal rules, never a remote model or a claim of verified root cause. Reports preserve source references, excerpt record numbers, review focus, proposals and verification criteria; a no-match report does not imply a healthy system. Each analysis creates a separate artifact under Files and supports text download.

An explicit **Build on this recommendation** request creates one linked requirement per recommendation, saves a new requirements version and uses lifecycle invalidation to reopen downstream reviews. Prior requirement snapshots, approvals and the live revision remain recorded. The requirement links back to its artifact; subsequent design, test, prototype, build and handover use the existing lifecycle. No deployment or change to the external Lead Management system occurs here. Preview mode is read-only. Explicit `tourId:null` navigation suppresses automatic tour entry so a saved draft link does not become a sample checkpoint. Browser regression: `node --test dev/improvements.test.js`.

Improvement requests can be saved before Context approval or initial requirements preparation. The action creates a linked draft without approving any stage; when Context is pending, the artifact offers Continue in Context at the current saved lifecycle view. Read-only and sample-preview restrictions still apply.

Shared input, textarea and required-field labels provide placeholder guidance and a visible required asterisk (with accessible required text). Recommendation requests start empty and use the proposed change as placeholder guidance; placeholders are not submitted values. Log import marks the file-or-pasted-text group as required, not both individual alternatives. Existing user-entered and configured values remain editable.

Prepare before you start leads with minimum deployment prerequisites for the end-to-end Lead Management system: approved hosting and owner, repository/release access, database/storage, connectivity/user access, system MetIQ access, lead intake/advisor handoff, and enabled messaging services. The checklist combines familiar terms such as deployment, database and integrations with plain-language explanations of what marketing teams should arrange with IT. The existing starting-input lists follow. The checklist export shares the same content.

Form placeholders use relevant example values or sample responses. Instructions remain in labels and helper text. The shared field renderer does not invent instructional placeholders; examples belong to the field definition. Clarification examples are presentation-only and never populate or submit an answer. Saved values, required markers and validation remain unchanged.
