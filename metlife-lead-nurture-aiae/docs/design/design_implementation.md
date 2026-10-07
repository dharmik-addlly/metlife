# AIAE Lead Nurturing v2: implementation architecture plan

This plan is based on these sources:
- Every per-screen record (proposal, components, copy) and the domain extraction in the audit JSON.
- The old file's JourneyModel (lines 2226-2356), runAgents (4993-5006), GUIDANCE (745-759), INTAKE_STEPS (1253-1270) and storage code (682-685, 3879, 3916).
- The existing `projects/metlife/.claude/launch.json`, which already serves folders with python http.server.

---

## 0. Changes to the draft IA before building

1. **Workspaces are region instances, so the portfolio is scoped to one workspace.** The domain says Japan and India data and approvals never cross. `systems.html` should show only the systems in the current workspace. The workspace switcher acts as an instance switch: "Switching to India · Digital Marketing". The tour switches workspace when it shows India systems. Only the Approvals inbox lists other-workspace items, grouped by workspace, each with a "Switch" link.
2. **The wizard should have 7 steps.** The domain `createWizard` has a "Starting rules" step: consent model, contact hours, maximum follow-ups, handoff score, do-not-contact list. Proposed steps: 1 Market and workspace (plus new / change / build for another region) · 2 System type, journeys, products, goal, name · 3 Lead sources, channels, languages, handoff · 4 Starting rules (prefilled from market defaults, "Not sure, AI will ask") · 5 Starting documents (checklist) · 6 Approvers · 7 Connect repository.
3. **Repository provider is Azure Repos only.** That is what the blueprint specifies. Show GitHub Enterprise disabled with "Not enabled for this instance", or leave it out.
4. **Japan channels:** email through Adobe Campaign is the only active channel. LINE and SMS are "Future tier" chips that cannot be selected. Several audit proposals assume LINE nurture in Japan; do not port that.
5. **Japan cannot "go live".** It is a POC. Drive the wording from market config, not code branches:
   - Japan: `goLiveMode:'poc'` gives "Release to Japan POC environment". Operations shows "POC environment · sample traffic".
   - India: `goLiveMode:'pilot'` gives "Go live (pilot)", noted "after the pilot decision, 11–12 Feb 2027".
6. **Add an input-use gate.** The Data Owner approves the context package at the end of the context stage. This gate is missing from the draft.
7. **Add 2 small pages.**
   - `settings.html` covers system settings: general, approvers, repository with the approval-reset dialog, and guardrail defaults. The product owner (PO) said the repo screen is OK, but existing systems need it outside the wizard.
   - `workspace.html` covers members, roles, approver lists and SSO groups. This answers "login management" in the meeting notes.
   - `operations.html` without `?sys` becomes the Monitoring portfolio, which is the left-nav target.
8. **No real-looking names.** People are role personas such as "Data Owner · Japan". The demo user is "You (demo user)" and holds Requester, Business Owner and Design Reviewer. Gates that need other roles are approved by a simulated approver (section 5).
9. **Never say "project" in the UI.** Everything is a "lead nurturing system". One route-title map drives the h1, document.title, breadcrumb and tour labels. This fixes the 3-4 names per screen in the old file (2229, 4851, 4876).

---

## 1. Folder and file tree

`projects/metlife/aiae_prototype_v2/`

| Path | Responsibility |
|---|---|
| `index.html` | Sign-in (idle / redirecting / error / not provisioned / expired), workspace picker, 4-card welcome [1] |
| `systems.html` | Portfolio home: KPIs, filters, cards, empty state with templates, "Continue where you left off" [2] |
| `new-system.html` | 7-step wizard including repository [3,4] |
| `settings.html` | System settings: General, Approvers, Repository, Guardrail defaults [4 settings mode] |
| `workspace.html` | Members and roles, approver lists, SSO groups, repo connections (new) |
| `context.html` | Views `build` [5], `conversation` [6], `package` [7] |
| `requirements.html` | Views `review` and `confirmed`, with a questions panel and request-changes sheet [8] |
| `data.html` | Views `sources`, `mapping`, `flow`, `model` [9,10] |
| `design.html` | Views `launch` [11], `architecture` [12], `prototype` [13], `review` [14] |
| `plan.html` | Views `generate` [15], `plan` [16], `scenarios` [17] |
| `build.html` | Views `sandbox` (plus section `guardrails`) [18,19], `build` [20], `review` (tabs summary and code) [21] |
| `test.html` | Views `run` [22], `results` [23], `issue` [24], `evidence` [25] |
| `uat.html` | Views `release` (4-step stepper) [26], `workspace` (tabs app / scenarios / issues) [27] |
| `go-live.html` | Readiness checklist, handover, connections, compliance, confirm, success (new) |
| `operations.html` | No sys: Monitoring portfolio. With sys: tabs overview [28], health [29], campaign [30], recommendations, releases |
| `change.html` | Change workspace with steps scope, build, check, release (new) |
| `approvals.html` | Cross-system approvals inbox (new) |
| `README.md` | How to open (double-click), tour keys, reset, file map. Short. |
| `assets/css/tokens.css` | Colours (MetLife blue, navy, green, neutrals, tones), type scale (minimum 12px), 4px spacing, radii, shadows, z-index scale (nav 10, sticky 20, drawer 40, modal 60, coach 75, toast 70, tour 80) |
| `assets/css/base.css` | Reset, system font stack (no web fonts, no CDN), focus-visible, `.sr-only`, skip link |
| `assets/css/components.css` | All `c-*` components: buttons, tags, chips, cards, KPI tiles, tables, tabs, stepper, banners, gate bar, agent card, timeline, empty, skeleton, form controls, dropzone, chat, question card, modal, sheet, toast, coach |
| `assets/css/shell.css` | `s-*`: app bar, left nav, system header, lifecycle rail, view steps, drawers, demo badge, tour panel and spotlight |
| `assets/css/widgets.css` | svg, charts, flow lanes, doc viewer, mapping canvas, ERD, architecture, prototype device frame, diff |
| `assets/css/pages/<page>.css` | One per page, scoped under `body[data-page="x"]`, prefix `p-x-` |
| `assets/js/load.js` | The only script tag in each HTML file. Holds the manifest of common and per-page files and injects `<script>` with `async=false`, so order is kept and it works on file://. Calls `AIAE.boot()` after the last one loads. |
| `assets/js/core.js` | `window.AIAE` namespace: `util` (esc, html tag, raw, uid, clone, fmt time in JST/IST, relative time, debounce), event bus, `store` (persistence chain), `nav`, `actions` (delegation registry plus `data-bind`), `PAGES` route-title map, `boot`, `selftest` |
| `assets/js/model.js` | `lifecycle` (stages, gates, milestones, %, nextStep, canApprove, approve, requestChanges, impactOf, invalidate, revisions), `scenarios` (checkpoint list, fastForward), selectors (pendingApprovals, systemsInWorkspace, content resolver) |
| `assets/js/jobs.js` | Simulated agent runner: define, start, cancel, resume, speed, freeze, fail-sim, signature check |
| `assets/js/components.js` | `AIAE.ui` primitives, overlays (modal, confirm, sheet, toast, coach), `gateBar`, `requestChangesSheet`, `editGuard`, form controls |
| `assets/js/chat.js` | Chat engine: thread render, composer with attach, quick replies, one-at-a-time question card, reply engine. Used by context view B, change scope and the shell drawer. |
| `assets/js/shell.js` | Builds the frame into `#app`: app bar, left nav, system header, lifecycle rail, view-steps row, explorer drawer, Ask AIAE drawer, help menu, demo badge. Mounts the page module. |
| `assets/js/tour.js` | Demo tour engine: floating toggle, panel, spotlight, keyboard, scenario application |
| `assets/js/widgets/svg.js` | Icon set (port ICON_PATHS 733-736, 3868, architectureSvg shapes 4056-4059), bezier, arrow markers, pan and zoom container |
| `assets/js/widgets/charts.js` | sparkline, line with threshold and shaded window, bars, funnel, progress ring. Hand-rolled SVG. |
| `assets/js/widgets/flow-lanes.js` | Generic swimlane (lanes × stages, node cards, connectors). Used by data `flow`, architecture `journey` and the ops pipeline map. |
| `assets/js/widgets/doc-viewer.js` | Document viewer with section nav, inline citations and excerpt highlight (port formatDocContent 495-518, getDocInsights 520-540, excerpt ranking 4047-4050) |
| `assets/js/widgets/mapping-canvas.js` | Visual mapping canvas (WP5) |
| `assets/js/widgets/erd.js` | ERD (WP5) |
| `assets/js/widgets/architecture.js` | Architecture views and inspector (WP6) |
| `assets/js/widgets/prototype-player.js` | Device frame, screen rail, walkthrough, comment pins (WP6) |
| `assets/js/widgets/diff-viewer.js` | Split/unified diff, file list, viewed state, comments (WP8) |
| `assets/js/data/markets.js` | JP and IN config (section 2) |
| `assets/js/data/people.js` | Demo user plus role personas |
| `assets/js/data/workspaces.js` | 2 workspaces |
| `assets/js/data/agents.js` | Blueprint agent names per stage (domain `workflowStages`) |
| `assets/js/data/glossary.js` | Domain `glossaryPlainLanguage`, used for tooltips |
| `assets/js/data/coach.js` | Per page/view coach marks, rewritten from GUIDANCE 745-759 |
| `assets/js/data/systems.js` | System spines (5 seeded) plus default checkpoint per system |
| `assets/js/data/templates.js` | Wizard templates and contentRef |
| `assets/js/data/documents.js` | Sample source document library, rewritten and localised |
| `assets/js/data/context.js` … `changes.js` | Stage content libraries, one file per package: context, requirements, data-design, design, prototype-screens, plan, build, test, uat, golive, ops, changes |
| `assets/js/data/assistant.js` | Per-stage chat intents and replies, quick-reply chips |
| `assets/js/data/tour-steps.js` | Tour steps (WP12) |
| `assets/js/pages/<page>.js` | One module per HTML page |
| `dev/kitchen-sink.html` | Every component in every variant and state, for the design-system acceptance check |
| `dev/tests.html` | Assertions for store, nav, lifecycle, scenarios, jobs. Pass/fail list. |
| `dev/check.js` | Node static checker, read-only (section 8) |

Every HTML page is a thin skeleton of about 15 lines:

```html
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE Lead Nurturing</title>
<link rel="stylesheet" href="assets/css/tokens.css"> <!-- base, components, shell, widgets, pages/context.css -->
</head><body data-page="context"><a class="skip-link" href="#main">Skip to content</a>
<div id="app"></div><div id="overlays"></div>
<script src="assets/js/load.js"></script></body></html>
```

Every page loads all seed data files. Seeding can happen on whichever page is opened first by deep link or double-click, so the state must not depend on the entry page. Total JS is roughly 400–600 KB, which is fine.

---

## 2. State, data model and seed strategy

### 2.1 Content versus state

- **Content library** (`AIAE.seed.content[contentRef][stage]`) is immutable: document bodies, diff files, prototype screens, chart series, architecture graphs. It is never persisted.
- **State** (`AIAE.state`) is persisted. It holds the mutable working copy: gates, jobs, answers, requirement edits, mappings, guardrails, comments, issues, threads and audit.
- **Content resolution:** `AIAE.content(sys, 'design.architecture')` looks up `sys.id`, then `sys.contentRef`, then the market library (`jp-newsletter` for JP, `in-common` for IN).
- **Why this split:** state stays under about 300 KB, so the window.name fallback works. Systems created in the wizard work end to end because a template sets `contentRef`.
- **Depth required:** 2 deep libraries (JP hero, IN shared) plus per-system overrides for spine, flow and requirements.

### 2.2 Top-level shapes

The shapes below are written as JS for readability.

```js
AIAE.state = {
  schema: 2, seedVersion: '2026-10-05a',
  session: {
    signedIn: false, userId: 'u-demo', workspaceId: 'ws-jp-digital-sales',
    firstRun: { welcome: true, coach: { 'context.build': true /* key → not yet seen */ } },
    lastVisited: { sysId, page, view, at },            // "Continue where you left off"
    prefs: { navCollapsed: false },
    tour: { active: false, index: 0, track: 'full' }
  },
  systems: { [id]: System },
  notifications: [{ id, at, sysId, text, href, read }]
};

User      = { id, name, initials, title, persona: true|false, roles: { [workspaceId]: ['requester','businessOwner','dataOwner','designReviewer','securityOwner','prReviewer','uatTech','uatBiz','deploymentOwner','opsOwner','platformOwner'] } };
Workspace = { id:'ws-jp-digital-sales', name:'Japan · Digital Sales', market:'JP', instance:'Japan AIAE instance (MetLife Asia)', members:[{userId, roles}], ssoGroups:[...] };
Market    = { code:'JP'|'IN', name, phase:'POC'|'Pilot', tz:'Asia/Tokyo'|'Asia/Kolkata', tzLabel:'JST'|'IST',
              languages, channels:{ email:{provider:'Adobe Campaign', tier:'active'}, line:{tier:'future'}, sms, whatsapp:{tier, note:'template messages only'} },
              regs:['APPI','Act on Specified Electronic Mail'] | ['DPDP Act 2023','TRAI TCCCPR / DND'],
              defaults:{ quietHours:{from:'21:00', to:'08:00', status:'proposed'}, maxFollowUps:3, handoffScore:80, dormancyDays:180 },
              goLiveMode:'poc'|'pilot', uatCases:['J-01','J-02','J-03','J-04'], keyDates:{...}, phonePrefix:'+81'|'+91', journeys:[...] };
```

### 2.3 System

```js
System = {
  id:'jp-newsletter', workspaceId, market:'JP', contentRef:'jp-newsletter', templateId,
  name:'Newsletter Subscriber Nurture → Consultation Handoff', description, goal, kind:'new'|'change'|'replicate',
  type:'subscriber-nurture', journeys:[], products:[], segments:[], leadSources:[], languages:['ja'],
  channels:[{ id:'email', provider:'Adobe Campaign', tier:'active' }],
  handoff:{ destination:'Salesforce (not connected back)', requiredFields:[] },
  startingRules:{ consentModel:'single-email-opt-in', quietHours:{...}, maxFollowUps:3, handoffScore:80, dnc:false, assumed:true },
  flow:[{ id:'capture', label:'Newsletter / quote registration' }, { id:'consent', label:'Consent check' }, ...],  // drives the flow chip, swimlanes, change cards
  approvers:{ businessOwner:'u-demo', dataOwner:'p-jp-data-owner', designReviewers:['u-demo','p-jp-arch'], securityOwner, prReviewer, uatTech, uatBiz, deploymentOwner, opsOwner },
  repo:{ provider:'azure-repos', org, project, name, defaultBranch:'main', workBranch:'aiae/jp-newsletter', status:'not-connected'|'checking'|'connected'|'error', permissions:[...], connectedAt },
  revision:{ working:1, live:null, build:0, minor:0 },             // label helper → 'Working v1.1', 'Live v1'
  gates:{ [GateKey]: Gate }, jobs:{ [JobKey]: Job },
  context, requirements, data, design, plan, sandbox, build, test, uat, goLive, ops, changes:[ChangeRequest],
  threads:{ [stageKey]:[Message] },   // empty until the user types; never seeded with lifecycle history
  audit:[AuditEvent], metrics: SystemMetrics                         // one numbers object reused by test, UAT, ops
};

GateKey = 'context'|'requirements'|'data'|'design'|'plan'|'code'|'uatRelease'|'uat'|'golive';
Gate    = { status:'locked'|'not-ready'|'ready'|'awaiting'|'approved'|'changes-requested'|'invalidated',
            revision, approvedBy, role, approvedAt, comment, history:[{status, by, at, revision, note}] };
Job     = { status:'idle'|'running'|'done'|'failed'|'cancelled', stepIndex, progress, startedAt, stepStartedAt, signature, epoch, error, steps:[{id, label, agent, status, detail}] };
AuditEvent = { id, at, actor:{ type:'human'|'agent'|'system', id, role }, action, gate, revision, detail };
Message = { id, at, role:'assistant'|'user'|'event', text, cards?:[{ type:'analysis'|'question'|'status'|'diff', ref }], chips?:[] };
```

### 2.4 Stage slices

```js
context = {
  checklist:[{ id, item, category, level:'required'|'recommended'|'optional', why, examples,
               status:'missing'|'uploading'|'reading'|'covered'|'described'|'na', sourceIds:[], description, aiHint }],   // from domain contextChecklist
  sources:[{ id, docId, name, kind, bytes, owner, version, date, permission, region, status:'queued'|'reading'|'read'|'unreadable', factsFound, coveredItems:[] }],
  analysis:{ status, facts:[{ id, panelKey:'leadSources'|'fields'|'channels'|'consent'|'scoring'|'handoff'|..., text, value, confidence, cite:{ docId, loc, excerpt } }], conflicts:[{ id, a:cite, b:cite, question }] },
  questions:[{ id, text, why, answerType:'confirm'|'single'|'multi'|'timeRange+number'|'number'|'field-picker'|'upload-or-skip', options, cites, affects:[panelKey], status:'pending'|'answered'|'skipped', answer }],
  coverage:{ pct, missing:[] },
  package:[{ id:'context-summary'|'source-register'|'requirements-draft'|'data-dictionary'|'journey-map'|'assumptions-log', name, purpose, status:'generating'|'draft'|'needs-input'|'reviewed', builtFrom:[sourceId], docRef }]
};
requirements = {
  version, outline:[{ id, title, status }],
  items:[{ id:'REQ-01', title, statement, acceptance, markets:['JP'], flowStage:'consent', cites:[], status:'drafted'|'reviewed'|'changed', revisedFrom? }],
  openQuestions:[Question], changeRequests:[{ id, targets:[reqId], problem, outcome, status }]
};
data = {
  sources:[{ id, name, kind:'table'|'form'|'platform'|'crm'|'channel'|'reference', system:'Oracle'|'Adobe Campaign'|..., market, direction:'in'|'out'|'both', owner,
             status:'schema-from-file'|'sample-uploaded'|'described'|'not-connected', cite,
             fields:[{ id, name, label, type, required, pii, sample, note }] }],
  transforms:[{ id, label, kind:'normalise'|'dedupe'|'consent-gate'|'map-code'|'derive'|'priority', rule, marketRules:{ JP, IN } }],
  entities:[{ id:'lead', label:'Lead', fields:[{ id, name, label, type, pk, fk:{ entity, field }, pii, required }] }],
  mappings:[{ id, from:{ sourceId, fieldId }, via:[transformId], to:{ entityId, fieldId }, status:'suggested'|'confirmed'|'conflict', confidence, issue, cite, sampleBefore, sampleAfter }],
  protection:{ JP:[{ id, text, confirmed }], IN:[...] }, modelReviewed:false
};
design = {
  architecture:{ views:{ journey, systemMap, integrations, privacy, environments }:{ nodes:[{ id, label, kind, lane, reqs, controls, entities, questions }], edges:[{ from, to, label }] }, decisions:[], viewed:{ [tab]:true } },
  prototype:{ screens:[{ id, group:'customer'|'advisor'|'manager', title, stage, market }], visited:[], device:'desktop', market:'JP' },
  comments:[{ id, target:'architecture'|'prototype', ref, text, include:true }],
  coverage:[{ reqId, component, screen, ok }]
};
plan = {
  capabilities:[{ id, flowStage, title, body, reqs, phase, scenarioIds }], phases:[{ id, label, days, gate }],
  tasks:[{ id, phaseId, title, owner:{ type:'agent'|'human', id }, reqs, scenarios, estimate, deps }],
  needsFromYou:[{ id, text, owner, status }],
  scenarios:[{ id:'SC-01', reqId, type:'happy'|'compliance'|'negative'|'edge', market, channel, given, when, then, data, comments:[] }]
};
sandbox = { env:{ market, dataset:'500 synthetic profiles', facts:[...] }, guardrails:[{ id, label, desc, reqId, control:'locked'|'stepper'|'timeRange'|'toggles', value, policyBound, override }], provisioning:[steps], changelog:[] };
build = { runs:[{ id:'#3', revision, started, finished, filesChanged }], changes:[{ id, flowStage, text, reqId, files, risk }], files:[fileRef], reviewChecklist:[{ text, ok }], viewed:{ [file]:true }, comments:[] };
test = { runs:[{ id, revision, scenarios:[{ id, question, reqId, status, counters, expected, observed, evidenceRef }], dataset }],
         issues:[{ id:'ISSUE-01', severity, reqId, source, what, why, fix, diffRef, impact, retestPlan, timeline:[...], status:'open'|'fix-approved'|'retesting'|'resolved'|'risk-accepted', reason }],
         evidence:{ revision, generated, coverage:[...], signoff:[...], limitations:[...] } };
uat = { release:{ step:1-4 }, deployment:{ status, link, expiry }, testers:[userId],
        scenarios:[{ id:'UAT-01', reqId, owner, status, steps }], issues:[{ id, severity, reqId, screen, reporter, status:'open'|'fixing'|'ready-to-retest'|'closed' }], signoffs:{ uatTech, uatBiz } };
goLive = { checklist:[{ id, label, owner, status, required }], handover:{ knowledge, install, runbook, escalation, rollback },
           connections:[{ market, system, status:'connected'|'needs-credentials', secretRef }], compliance:{ JP|IN:{ reviewer, status } }, window, status:'not-started'|'in-progress'|'ready'|'releasing'|'live' };
ops = { envLabel:'Japan POC environment · sample traffic', range:'7d', health:{ status, uptime, pipeline:[nodes], series },
        campaign:{ funnel:[{ stage, count }], breakdowns:{ channel, product, source }, stuck:[...] },
        recommendations:[{ id:'REC-01', kind:'technical'|'business', title, severity, impact, evidence, cause, sample, uncertainty, proposal, reqsAffected, approvers, compliance:boolean, status:'pending'|'approved'|'rejected'|'revised'|'in-change' }],
        releases:[{ id, version, at, notes }] };
ChangeRequest = { id:'CHG-01', origin:{ type:'recommendation', recId }, baseRevision, workingRevision,
                  status:'scoping'|'building'|'testing'|'user-check'|'ready'|'released'|'rolled-back'|'cancelled',
                  questions:[], reqDiff:[{ reqId, change:'added'|'updated'|'removed', before, after }], affectedFlow:['nurture'],
                  gates:{ scope, release }, results, userCheck, release:{ notes, rollout:[{ market, when }], comparison:[{ kpi, live, next }] } };
```

ID scheme, used everywhere: REQ-nn, SC-nn (replaces the mixed TC/T01 names), ISSUE-nn, UAT-nn, REC-nn, CHG-nn, REL-nn. Version labels come from one helper.

### 2.5 Seeded systems

| id | Workspace | Default checkpoint (free mode) | Content |
|---|---|---|---|
| `jp-newsletter` (hero) | JP | `context.questions` | Full JP library, all stages |
| `jp-brochure-seminar` (Brochure Requester & Seminar Applicant Follow-up, illustrative) | JP | `data.mapping` | Overrides + JP library |
| `in-yp-lifeevent` | IN | `requirements.review` | IN library + override requirements (Email + SMS) |
| `in-web2call` | IN | `test.issue` | IN library |
| `in-senior-dormant` | IN | `operate.live` + REC pending | IN library + ops and change content (Hindi example) |

Timestamps are stored as offsets (`atOffsetMin:-120`) and resolved at seed time, so "Updated 2h ago" never goes stale.

### 2.6 Port list (old line numbers; rewrite, do not copy markup)

- **JourneyModel semantics** (2253-2320) become `model.js`:
  - approve checks (2295-2299);
  - invalidate cascade with connected-versus-working revision bump (2255-2263);
  - run preconditions (2300-2318);
  - `reviewedSample()` replay idea (2348-2352), which becomes fastForward.
- **Requirements REQ-01..05** (2230-2236) become the IN library baseline. JP gets rewritten REQs: capture and dedupe on MAIL_ID; OPT_IN consent gate; survey + age routing (ANS3/4/5, POWN_DOB); cadence with quiet hours 21:00–08:00 JST proposed; engagement priority (rule-based) with handoff at 80; consultation handoff summary; dormancy at 180 days; audit trail; comparison with the deployed POC (J-01..J-04).
- **Test and evidence content:**
  - `report()` examples (2325-2331), sign-off rows (2344) and limitations become `test.js`.
  - Old screen 22-24 copy (case code 4240-4247, 4278-4282, 4303-4329) becomes scenario counters and the ISSUE-01 narrative.
  - evidenceReport layout and CSS (4118-4125, 2419-2459) become `test.html?view=evidence`.
- **Agent runner:** runAgents epoch and signature pattern (4993-5006) becomes `jobs.js`. parallelCards/agents (4070-4071) become `ui.agentCard`.
- **Context stage content:**
  - GUIDANCE (745-759) becomes `coach.js`.
  - INTAKE_STEPS (1253-1270), QUESTIONS (825-831) and the review grid (832) become context questions and the "Context so far" panel sections.
  - CATEGORIES (320-325) are secondary; the domain `contextChecklist` is primary.
  - SAMPLE_DOCUMENTS (327-397) are rewritten for India (BRD, transcript and the payload CSV 381-395, which already matches India web-lead fields). They are loaded only through "Use sample" or the template, never auto-injected.
  - Of GENUINE_LIFECYCLE_MESSAGES, only the content of messages 1-2 is used, as the analysis card. The Data Architect schema (421) becomes the ERD baseline.
- **Diagrams:** diagram() tables (4066) become copy for architecture inspector, lead-flow and environments. architectureSvg primitives (4055-4063) become `svg.js`. artifactTabs (4072) become `ui.tabs`.
- **Prototype:** previewScreens and previewThumbnail (4096-4097), prototype behaviour (4106-4113, 5078-5079, 5120-5122) and device CSS (2767-2779).
- **Build diffs:** diffsMap (4522) and FILE_META (4666-4675) become `build.js`, scrubbed: no TCPA, US DNC or 555-0100, consistent branch `aiae/jp-newsletter` and versions, stats computed from hunks. Also port the split-diff renderer (4751-4764), highlighter (3899) and CSS (3412-3427).
- **Handover:** handoverDocuments, handover() and download('handoff') (4520, 4521, 5008).
- **Monitoring:**
  - Content: 4366-4373, 4380-4385, 4404-4411, 4418-4423, 4455-4465, 4495-4505.
  - Legacy logic, proposal versioning and decide approve/reject/revise: 856-932.
  - Legacy empty states and guardrail banner: 933-1000.
  - Step 37 live-update copy: 4345.
- **Shell and helpers:** brand SVG (735), KPI pattern (792-797), upload validation (5106), repo URL validation (5113), unsaved-edit guard (3917, 3941-3942).
- **Accessibility patterns:** focus restore (4910-4913), skip link (273, 4841), aria-invalid (5097-5098), focus trap and Esc (5099-5103), `<dialog>` showModal (4905).
- **Deep links:** `window.Journey` and `?sandbox=` (5128, 3894-3895) become `AIAE.tour.goto` and the UAT share link.

### 2.7 Do not port

- Auto-reseeding: `model.current()` (2243-2252) and journey init (3885-3892).
- Seeded lifecycle chat (399-473) and the scripted "You · Stage Review" turns (4015-4024).
- Presentation nav (4842-4853), the three title maps (2229, 4851, 4876) and the retiredSteps redirect (3872).
- Forced code-open (3896, 4916).
- US rules: TCPA, DNC, 555-0100 (1741, 4030, 4522, 4781).
- Made-up people: Rachel Vance and David Chen (362-371), `alex.morgan` (774, 2096, 2242, 4143).
- "algorithmic propensity score" (369, 394, 1886, 4061). Use "rule-based priority score".
- Claude, XGBoost and LightGBM mentions from the JP docs.
- "Local simulation / scripted" disclaimers (3451, 4038, 4053).
- "Reviewed Lead Nurturing Pilot" (2348).
- Emoji and glyph UI (4029-4030, 4224-4332, 4360-4398).
- Inline styles in the old screen 22-24 markup, `!important` stacks (3653-3675) and repeated `.j-workbench` rules.
- The GitHub PR clone page (4776-4822).
- The Delivery and Activity prototype screens.

---

## 3. Navigation and state passing

### 3.1 URL contract

Query parameters carry everything between pages.

| Param | Meaning |
|---|---|
| `sys` | System id |
| `view` | Page view |
| `tab` / `section` / `step` | Sub-view |
| `item` (or `doc`, `req`, `node`, `screen`, `file`, `issue`, `rec`, `change`) | Selected object |
| `panel` / `sheet` | Open overlay |
| `at` | Scenario checkpoint (fastForward) |
| `sim` | `loading`, `empty`, `error`, `fail:<job>` or a page-specific state such as `redirecting` or `not-provisioned` |
| `speed` | `normal`, `fast` (0.25x) or `instant` |
| `freeze` | `1` holds jobs at their current step, for screenshots |
| `ws` | Workspace |
| `tour` | Step index |
| `demo` | `1` opens the tour panel |
| `firstrun` / `returning` | `1` forces the first-time or returning experience |
| `reset` | `1` resets the demo |
| `nostore` | `1` forces the window.name backend; `2` forces memory only |

### 3.2 nav API

```js
AIAE.nav = {
  params(),                               // merged: query, then hash (hash wins)
  href(page, params),                     // 'context.html?sys=jp-newsletter&view=conversation'; carries ws/at when backend is memory
  go(page, params),
  setView(view, extra),                   // try history.replaceState; on failure (file:// origin "null") write location.hash. Then rerender.
  stageHref(sys, stageKey)                // stage → page + best view for current status
};
```

### 3.3 Persistence

Persistence is a chain inside `store.load()`:

1. `localStorage['aiae.v2.state']`, after a probe write/read wrapped in try/catch.
2. `window.name = 'AIAE2:' + JSON`. This survives same-tab navigation on file:// in every browser.
3. Memory, rebuilt from seed + `ws` + `at` (+ `u=1` for signed in). The shell appends these to every internal link.

Schema and seed handling:

- Seed only when no state exists, on explicit reset, or when `schema`/`seedVersion` changes. In the last case show a toast: "Demo data updated".
- Never inject seed into an existing system.
- The `storage` event triggers a rerender for 2-tab presenting.

```js
AIAE.store = {
  backend,
  get(), sys(id),
  commit(label, mutatorFn),   // mutate → persist → emit('change') → rAF rerender
  reset(opts),
  on(evt, fn)
};
```

**Reset demo** lives in the Help menu and the tour panel. It opens a confirm dialog, clears storage and window.name, and goes to `index.html`. Any URL with `reset=1` does the same.

### 3.4 Views inside a page

- The page module declares `views`. The shell renders a view-steps row under the lifecycle rail, so merged old screens stay visible and clickable. For context the row reads: 1 Add sources · 2 AI conversation · 3 Context package. Each step shows done / current / locked with a tooltip reason.
- Default view = `defaultView(ctx)`, derived from model state. An explicit `view` param wins.
- A locked view opened by deep link renders a full locked state ("Unlocks after …" plus a link). It never redirects.
- On system pages a missing `sys` falls back to `session.lastVisited.sys`; if there is none, go to systems.html with a toast.
- Every page load updates `session.lastVisited`.

Section 6 gives the deep link for every old screen.

---

## 4. Shell, components and page contract

### 4.1 Page module

This is the only thing a page author writes, apart from page CSS and the seed slice.

```js
AIAE.page('context', {
  stage: 'context', requiresSystem: true,
  title: (ctx) => 'Build your system\'s context',
  views: {
    build:        { label: 'Add sources',     render: (ctx) => html`…`, mount: (ctx, el) => {}, status: (ctx) => 'done' },
    conversation: { label: 'AI conversation', render, mount, status },
    package:      { label: 'Context package', render, status }
  },
  defaultView: (ctx) => ctx.sys.context.analysis.status === 'done' ? 'conversation' : 'build',
  actions: { 'answer-question': (ctx, el, ev) => { /* ctx.store.commit(...) */ } },
  coach: { build: 'context.build' }
});
// ctx = { state, sys, ws, user, market, params, view, sim, content(path), store, nav, ui, lifecycle, jobs, rerender }
```

- **Rendering:** `#main.innerHTML = view.render(ctx)`, then `mount` for DOM-measured widgets. Widget pan/zoom state is kept per widget id so it survives a rerender.
- **Focus and scroll** are restored after each rerender (port 4910-4913).
- **Events** are delegated: `[data-action]`, `[data-form]` on submit, and `[data-bind="sys.startingRules.maxFollowUps"]` (with `data-type`) for two-way form binding. Handlers are looked up in page actions, then shell actions, then global actions. No inline handlers.

### 4.2 `AIAE.ui` API

All helpers return HTML strings; the `html` tag escapes interpolated values.

- **Basics:** `html`, `raw`, `esc`, `icon(name, {label, size})`.
- **Actions and labels:**
  - `button({ label, variant:'primary'|'secondary'|'tertiary'|'danger'|'ghost', icon, action, href, args, disabled, disabledReason })`. disabledReason appears as a tooltip and as visually hidden text.
  - `tag({ label, kind:'market'|'channel'|'product'|'journey'|'flow'|'status', tone, tier:'future' })`, `marketTag`, `reqChip`, `sourceChip(cite)`, `statusChip(status)`, `avatar`, `personChip(userId, role)`.
- **Layout and data:**
  - `card({ eyebrow, title, subtitle, body, footer, actions, href, tone })`, `kpiTile({ label, value, delta, spark, href })`.
  - `progressBar(pct, {label})`, `progressRing(pct)`.
  - `stepper({ steps:[{ key, label, status, pct, href }], variant:'rail'|'wizard'|'mini' })`, `tabs({ items, active, action })` (segmented, with a "More" overflow).
  - `table({ caption, columns, rows, empty })`, `timeline(items)`, `checklist(items)`, `flowStrip(flow, {current, size})`.
- **States:** `emptyState`, `skeleton({ kind:'card'|'table'|'tiles', count })`, `errorState({ title, body, retry })`, `banner({ tone, title, body, actions })`, `lockedState({ reason, href })`.
- **AI and agents:** `agentCard(job, {title, agent, cancelAction})`, `questionCard(q, {index, total})`, `citation(cite)`.
- **Form controls:** `input`, `select`, `textarea`, `chipSelect` (multi), `segmented`, `toggle`, `timeRange` (with tz label), `numberStepper` (bounds and policy warning), `dropzone` (port validation 5106 plus drag-and-drop and keyboard), `peoplePicker` (personas).
- **Overlays:**
  - `modal.open({ title, body, primary, secondary, size })` returns a Promise.
  - `confirm({ title, body, impact, confirmLabel, tone })` returns a Promise.
  - `sheet.open({ side:'right', title, body, width })`.
  - `toast({ tone, text, action })` (aria-live).
  - `coach.show(key)` shows step-by-step tooltips from `coach.js`, once per key.
  - All overlays use `<dialog>` or an aside with a focus trap and Esc.
- **Gate helpers:**
  - `gateBar(ctx, gate, { summary, readiness:[{ label, ok, href }], primaryLabel, secondaryLabel, approveConfirm:{ locks, startsNext } })` is one sticky decision bar for every gate. It handles disabled reasons from `lifecycle.canApprove`, the role check ("You are approving as Business Owner"), "Send for approval" for other roles, the confirm modal, approve, audit, toast and banner.
  - `requestChangesSheet(ctx, gate, { targets, prefill })` collects structured items, calls `lifecycle.requestChanges`, which starts a revision job; the result shows a "Revised: compare" badge.
  - `editGuard(ctx, gate)` returns a Promise. It shows the impact dialog when downstream approvals exist.

### 4.3 Shell

`shell.js` renders the frame from `PAGES[key]`:

- **App bar:**
  - Left: MetLife logo (735) and "AIAE Lead Nurturing", then the workspace switcher.
  - Centre: search. A client-side index over systems, tags and AI documents, with a results popover.
  - Right: Approvals bell with a count from `pendingApprovals`; Help (Start welcome tour, Show tips again, Glossary, Reset demo); avatar menu (role, sign out → `index.html?view=signin&sim=signedout`); a single "Demo environment" badge.
- **Left nav:** Systems, Approvals, Monitoring, with Workspace settings at the bottom. It collapses to icons and auto-collapses inside a system and at widths of 1279px or less.
- **System header**, on pages with `sys`: name; tags (market, journeys, channels, with "+n"); flow chip; environment chip (Working v1 · Live v1); "Overall 38% · Design 50%"; Files button (explorer); Ask AIAE button.
- **Lifecycle rail:** Context · Requirements · Data · Design · Plan · Build · Test · User testing · Go live · Operate. Each stage shows its % and a locked or invalidated state, and links via `stageHref`. Below it sits the view-steps row.
- **Explorer drawer:** left overlay, collapsed by default. Tabs: Sources, AI documents, and Code. Code exists only once `build.runs` is non-empty, and opens `build.html?view=review&tab=code&file=`.
- **Ask AIAE drawer:** right side, scoped to the stage. It opens with one greeting derived from state (not stored), and quick-reply chips come from `assistant.js`. The chat never approves anything. A request to change a rule offers "Create change request", which opens `requestChangesSheet`.
- **Responsive:** at 1024px the drawers overlay, the rail scrolls with the current stage centred, and side panels (Context so far, inspector) become toggles.

### 4.4 Widget contracts

The foundation creates every widget as a stub with its final signature; the owner package replaces the implementation.

- `AIAE.widgets.mapping.render(el, data, { filter, selected, onSelect, onConnect })`
- `erd.render(el, entities, { view:'business'|'technical' })`
- `architecture.render(el, view, { onNode })`
- `prototype.render(el, screens, { device, market, walkthrough, comments })`
- `diff.render(files, { mode:'split'|'unified', file })`
- `flowLanes.render(spec)`, `charts.*`, `docViewer.open(docRef, { section, cite })`

---

## 5. Simulated agents, gating and invalidation

### 5.1 jobs.js

```js
AIAE.jobs.define('design.architecture', {
  agent: 'Architecture',
  steps: (sys) => [{ id:'read', label:'Reading 7 approved requirements', ms:900 }, ...],
  signature: (sys) => [sys.gates.data.revision, sys.revision.working].join('|'),
  onStep: (sys, step, i) => {},            // e.g. mark a file 'reading', stream facts
  complete: (sys) => {}                    // apply results, e.g. sys.design.architecture.ready = true
});
const h = AIAE.jobs.start(sysId, 'design.architecture');   // persists sys.jobs[key]; returns { cancel() }
AIAE.jobs.startGroup(sysId, ['design.architecture', 'design.prototype']);   // parallel cards; group done when all are done
```

- **Ticking:** one setTimeout per step, `ms × speed`. The UI rerenders per step only; a CSS transition animates the bar between steps.
- **Epoch and signature:** if the signature changes mid-run, the job aborts with "The system changed during this run". Cancel leaves results unapplied (port 5001).
- **Resume:** on page load, a `running` job resumes. Steps whose elapsed time has passed (from `stepStartedAt`) complete immediately; the rest continue. Leaving the page pauses the timers, not the state.
- **Demo controls:** `freeze=1` stops ticking; `sim=fail:<key>` fails at step 2 to show the error state with Retry; `speed=instant` completes synchronously.
- **Job keys:**
  - Context and requirements: context.analysis, context.package, requirements.revise.
  - Data and design: data.match, data.revise, design.architecture, design.prototype, design.revise.
  - Plan: plan.planning, plan.testdesign.
  - Build and test: sandbox.provision, build.run, build.revise, test.run, test.fix, test.evidence.
  - Release: uat.deploy, uat.fix, golive.release.
  - Approvals and change: approval.<gate> (simulated approver, 3-5 s), change.build, change.test, change.release.

### 5.2 Lifecycle

```js
AIAE.lifecycle = {
  STAGES,   // [{ key:'context', page:'context.html', gates:['context'],
            //    milestones:[{ id, label, done:(sys)=>bool, href:(sys)=>... }] }, ...]
  GATES,    // order: ['context','requirements','data','design','plan','code','uatRelease','uat','golive'] + roles + labels
  stage(sys, key)          → { status:'locked'|'available'|'current'|'done'|'invalidated', pct, blockers:[] },
  progress(sys)            → { overallPct, current, stages },   // milestone counts; operate shows health, not %
  nextStep(sys, user)      → { label:'Answer 3 questions', href },   // first unmet milestone of the current stage
  canApprove(sys, gate, user) → { ok, reasons:[], roleOk, needsRole },
  approve(sys, gate, { by, role, comment }), requestApproval(sys, gate),
  requestChanges(sys, gate, items),
  impactOf(sys, fromGate)  → { gates:[{ key, label, approvedBy, at }], artifacts:['Architecture v1', 'Build #3', ...], revisionBump:boolean },
  invalidate(sys, fromGate, reason),
  pendingApprovals(state, user)
};
```

Milestones per stage:

| Stage | Milestones |
|---|---|
| context | required items covered or described · analysis done · questions resolved · package reviewed · gate `context` |
| requirements | drafted · all reviewed · questions resolved or deferred · gate |
| data | sources ≥ 1 per flow input · no conflicts and required targets mapped · model reviewed · protection confirmed · gate |
| design | jobs done · architecture viewed · ≥ 6 screens visited · gate |
| plan | jobs done · plan viewed · scenarios reviewed · gate |
| build | sandbox ready · build done · gate `code` |
| test | run done · issues resolved or risk accepted · evidence generated · gate `uatRelease` |
| uat | deployed · scenarios passed · issues closed · both sign-offs (gate `uat`) |
| golive | handover · ops owner · connections · compliance · gate `golive` · released |

Gate roles:

| Gate | Approver role(s) |
|---|---|
| context | dataOwner |
| requirements | businessOwner |
| data | businessOwner + dataOwner |
| design, plan | designReviewer (securityOwner check on design) |
| code | prReviewer (demo user also allowed) |
| uatRelease | businessOwner + uatTech |
| uat | uatTech + uatBiz |
| golive | deploymentOwner |
| Recommendation and change scope | businessOwner (+ compliance when consent or outreach changes) |

Invalidation semantics, porting 2255-2263 with the old over-clearing bug fixed:

- `impactOf` lists approved gates at index ≥ the edited gate, plus artifacts produced by stages at or after it.
- On confirm:
  - those gates become `invalidated` (history kept) and their artifacts are marked `stale` or cleared;
  - upstream gates and unaffected artifacts are untouched. A guardrail edit clears from `code` onward only.
- If `revision.live === revision.working`, bump `working`, keep `live`, carry unaffected approvals forward, and add an audit entry "Started working v3; live v2 retained".
- Every edit to an approved artifact goes through `ui.editGuard`. The dialog reads, for example: "2 later approvals will be cleared: Design v1 (You, 5 Oct), Plan v1 (Design Reviewer · Japan). Continue?"
- "Reopen" on a confirmed gate goes through the same dialog.
- Request changes always produces a revised draft through a job, never only a cleared approval.

### 5.3 Scenarios (fastForward)

The ordered checkpoint vocabulary in `model.js`:

- **Setup and context:** setup.created · context.analysing · context.ready · context.found · context.questions · context.package
- **Requirements and data:** requirements.review · requirements.confirmed · data.sources · data.mapping · data.approved
- **Design and plan:** design.ready · design.running · design.done · design.approved · plan.ready · plan.running · plan.review · plan.approved
- **Build and test:** build.provisioning · build.sandboxReady · build.running · build.review · build.approved · test.running · test.issue · test.fixed · test.evidence
- **User testing and go-live:** uat.release · uat.deploying · uat.testing · uat.ready · uat.signedoff · golive.readiness · golive.confirm
- **Operate and change:** operate.live · change.scope · change.building · change.ready · change.released

How it works:

- `fastForward(sys, at)` rebuilds the system from its seed baseline, then applies each checkpoint's idempotent `apply(sys)` in order up to `at`. Going backwards therefore works.
- Approvals in the replay use the correct role personas and relative timestamps.
- "running" checkpoints start the job at a set step.
- The result is persisted, so free clicking continues from there.

---

## 6. Demo tour

### 6.1 Step data

```js
AIAE.tour.steps = [{
  id:'T18', chapter:'Build context', track:['full','short'], oldScreens:[6],
  page:'context.html', params:{ sys:'jp-newsletter', view:'conversation' }, at:'context.questions', speed:'fast',
  highlight:'[data-tour="question-card"]', placement:'left',
  title:'One question at a time',
  narration:'AIAE asks only about gaps it found, citing the source…',
  notes:['PO feedback: follow-up questions one by one'], feedback:['po-qs-one-by-one'],
  actions:[{ label:'Answer with "3 follow-ups"', run:'answer-question', args:{ value:3 } },
           { label:'Simulate Data Owner approval', run:'approve-as', args:{ gate:'context', role:'dataOwner' } }]
}];
```

### 6.2 Engine behaviour

- **Toggle:** a small floating "Demo tour" pill, bottom-right, always present. The panel is hidden until clicked or `demo=1`.
- **Panel contents:**
  - a chapter list (jump);
  - a track switch: Full (all screens) or Short (about 20 steps, 10 minutes);
  - the current step's title, narration and presenter notes;
  - Prev, Next, Restart, "Reset demo data" and "Hide spotlight".
- **Spotlight:** a box-shadow cutout around the highlight. It scrolls into view and retries for 2 s through a MutationObserver, for elements that appear after a job. If the target never appears, the narration still shows and `selftest` logs a warning.
- **Step application:** `goto(i)` builds the URL with `tour=i` and navigates. On load, `tour.js` applies `at`, `speed` and `freeze` before the page renders. Tour state lives in `session.tour` and the `tour` param, so it works without storage.
- **Keyboard** (only when the panel is open and focus is not in a field):

| Key | Action |
|---|---|
| PageDown / → | Next (presenter clickers send PageDown) |
| PageUp / ← | Previous |
| Home | Restart |
| Esc | Close panel |
| Alt+Shift+T | Toggle panel |
| Alt+Shift+R | Reset (confirms) |
| ? | Shortcut sheet |

### 6.3 Steps and old-screen coverage

All steps use `sys=jp-newsletter` unless stated. **S** marks the short track.

| Step | Deep link (page?params &at) | Highlight `data-tour` | Old screen |
|---|---|---|---|
| T01 S | index.html?view=signin&firstrun=1 | sso-button | 1 |
| T02 | index.html?view=signin&sim=redirecting | sso-button | 1 (state) |
| T03 | index.html?view=workspace | workspace-cards | 1 |
| T04 S | index.html?view=welcome | welcome-cards | 1 (first-time) |
| T05 | systems.html?ws=ws-jp-digital-sales&sim=empty&firstrun=1 | templates | 2 (empty) |
| T06 S | systems.html?ws=ws-in-digital-marketing | system-card | 2 |
| T07 | systems.html?ws=ws-jp-digital-sales&returning=1 | continue-row | 2 (returning) |
| T08 S | new-system.html?step=1&template=jp-newsletter | market-select | 3 |
| T09 | new-system.html?step=2 | flow-preview | 3 |
| T10 | new-system.html?step=3 | channel-chips (LINE future tier) | 3 |
| T11 | new-system.html?step=4 | starting-rules | 3 |
| T12 S | new-system.html?step=5 | upload-checklist | 3 |
| T13 | new-system.html?step=6 | approvers | 3 |
| T14 S | new-system.html?step=7 | repo-card | 4 |
| T15 S | context.html?view=build&at=context.analysing | analysis-timeline | 5 |
| T16 | context.html?view=build&at=context.ready | coverage-meter | 5 |
| T17 S | context.html?view=conversation&at=context.found | what-i-found | 6 |
| T18 S | context.html?view=conversation&at=context.questions | question-card | 6 |
| T19 S | context.html?view=package&at=context.package | ai-docs | 7 |
| T20 | context.html?view=package&doc=context-summary | doc-viewer | 7 |
| T21 S | requirements.html?at=requirements.review&req=REQ-02 | req-card | 8 |
| T22 | requirements.html?panel=questions | open-questions | 8 |
| T23 | requirements.html?sheet=request-changes | request-sheet | 8 |
| T24 | requirements.html?at=requirements.confirmed | confirmed-banner | 8 |
| T25 | data.html?view=sources&at=data.sources | source-grid | 9 |
| T26 S | data.html?view=mapping&at=data.mapping | mapping-canvas | 9 |
| T27 | data.html?view=mapping&item=MAP-GENDER | mapping-inspector | 9 |
| T28 | data.html?view=flow | lead-flow | 9 |
| T29 S | data.html?view=model | erd, protection | 10 |
| T30 | design.html?view=launch&at=design.ready | design-inputs | 11 |
| T31 S | design.html?view=launch&at=design.running | agent-cards | 11 |
| T32 S | design.html?view=architecture&tab=journey&at=design.done | arch-tabs | 12 |
| T33 | design.html?view=architecture&tab=journey&node=consent | node-inspector | 12 |
| T34 S | design.html?view=prototype&screen=advisor-queue | prototype-rail | 13 |
| T35 | design.html?view=review | coverage-matrix | 14 |
| T36 | plan.html?view=generate&at=plan.running | agent-cards | 15 |
| T37 S | plan.html?view=plan&tab=capabilities&at=plan.review | capabilities | 16 |
| T38 | plan.html?view=plan&tab=timeline | timeline | 16 |
| T39 | plan.html?view=scenarios | decision-panel | 17 |
| T40 | build.html?view=sandbox&at=build.provisioning | provisioning | 18 |
| T41 | build.html?view=sandbox&section=guardrails&at=build.sandboxReady | guardrails | 19 |
| T42 | build.html?view=build&at=build.running | task-timeline | 20 |
| T43 S | build.html?view=review&tab=summary&at=build.review | change-cards | 21 |
| T44 | build.html?view=review&tab=code&file=consent_gate.py | diff | 21 |
| T45 | test.html?view=run&at=test.running | scenario-progress | 22 |
| T46 S | test.html?view=results&at=test.issue | verdict | 23 |
| T47 | test.html?view=issue&issue=ISSUE-01 | issue-decision | 24 |
| T48 | test.html?view=evidence&at=test.evidence | evidence-toc | 25 |
| T49 | uat.html?view=release&at=uat.release | release-stepper | 26 |
| T50 S | uat.html?view=workspace&tab=app&at=uat.testing | test-app | 27 |
| T51 | uat.html?view=workspace&tab=issues | uat-issues | 27 |
| T52 | uat.html?view=workspace&tab=scenarios&at=uat.ready | signoff-panel | 27 |
| T53 S | go-live.html?at=golive.readiness | readiness-ring | new |
| T54 | go-live.html?at=golive.confirm | golive-dialog | new |
| T55 S | operations.html?tab=overview&at=operate.live | funnel | 28 |
| T56 | operations.html?tab=health | pipeline-map | 29 |
| T57 | operations.html?tab=campaign | campaign-funnel | 30 |
| T58 S | operations.html?tab=recommendations&rec=REC-01 | rec-drawer | 28-30 |
| T59 S | change.html?change=CHG-01&step=scope&at=change.scope | change-chat | new |
| T60 | change.html?change=CHG-01&step=release&at=change.ready | release-panel | new |
| T61 | approvals.html | approvals-list | new |
| T62 | operations.html?ws=ws-in-digital-marketing (no sys) | monitoring-list | new |
| T63 | workspace.html?tab=members | members | meeting notes |
| T64 | settings.html?sys=jp-newsletter&tab=repository | repo-settings | 4 (settings) |

**Content for the T55–T60 operate and change steps.**

| | Technical (health tab) | Business (campaign tab) |
|---|---|---|
| Recommendation | Adobe Campaign delivery events arrive late at 12:00–13:00 JST; add retry with backoff | Leads who click the consultation link twice but do not book: hand them off sooner, trialling threshold 70 for that group only (BP 1.4 Mode 2) |

CHG-01 is built from the business recommendation.

---

## 7. Build order and work packages

### Rules for every package

- **File ownership:**
  - Only the foundation edits `core.js`, `model.js`, `jobs.js`, `components.js`, `chat.js`, `shell.js`, `tour.js`, `load.js`, the shared CSS, `systems.js`, `markets.js`, `people.js` and `workspaces.js`.
  - Page packages edit only their own `pages/*.js`, `pages/*.css`, `data/<stage>.js` and their owned widgets.
- **Missing components:** a page that needs a new component builds it locally with prefix `p-x-` and lists it under "Promotion requests" in its final report. The integrator promotes it.
- **Pre-created files:** the foundation creates every file in the tree, every HTML skeleton and the full `load.js` manifest. Each page starts as a placeholder module that renders a `lockedState`, so the app is navigable from day one and no package ever edits a shared manifest.
- **Copy source:** each brief tells the agent to read its old screens' `proposedCopy`, `redesignProposal` and `keyComponents` from the audit JSON, using the python json one-liner (`PYTHONIOENCODING=utf-8`), plus the relevant `domain.*` keys. Where they conflict, the domain wins (LINE, repo provider, regulations).

**Universal acceptance criteria** (every package):

- No console errors at 1440×900 or 1024×768.
- Every view and state reachable by URL, including `sim=loading|empty|error`.
- Every control has an action or href, or is disabled with a reason.
- No inline `style` except `--custom-props`. No `!important`. No emoji or glyph UI.
- Japan and India only.
- State changes survive a reload.
- Every listed `data-tour` key is rendered.
- Coach marks are defined.
- Copy follows the audit `proposedCopy`, in plain language.

### Phase A: foundation (blocks everything else)

**A1 · Runtime and model (1 agent).**
- Files: `core.js`, `model.js`, `jobs.js`, `load.js`; `markets.js`, `people.js`, `workspaces.js`, `agents.js`, `glossary.js`, `systems.js` (5 spines, default checkpoints, metrics objects); `dev/tests.html`.
- Acceptance:
  - tests pass for: store chain (local, `nostore=1`, `nostore=2`); reset; schema bump; `nav.href/params/setView` including the hash fallback;
  - approve, canApprove and role checks; impactOf/invalidate (revision bump when live, carry-forward, no over-clearing);
  - progress, nextStep and fastForward for every checkpoint (idempotent, backwards works);
  - jobs start, cancel, resume after reload, freeze, speed and fail-sim.
- Publishes the JSDoc typedefs of section 2 at the top of `model.js`.

**A2 · Design system (1 agent, parallel with A1).** It writes against the agreed `AIAE.util.html/esc/icon` signatures.
- Files: `tokens.css`, `base.css`, `components.css`, `widgets.css` (base), `components.js`, `chat.js`, `widgets/svg.js`, `charts.js`, `flow-lanes.js`, `doc-viewer.js`, `dev/kitchen-sink.html`.
- Acceptance: the kitchen sink shows every helper in all variants and states (including `gateBar` blocked / ready / awaiting / approved / changes-requested, the `editGuard` dialog and the question card); keyboard and Esc on overlays; focus trap; contrast AA.

**A3 · Shell, tour engine and stubs (1 agent, after A1 and A2).**
- Files: `shell.js`, `shell.css`, `tour.js` with a 3-step sample, all 17 HTML skeletons, all placeholder page modules and widget stubs with final signatures, `coach.js` skeleton, `assistant.js` skeleton, `README.md`.
- Acceptance: every page opens from file:// and through the server; app bar menus, workspace switch, left nav collapse, system header, rail with locked states, view-steps row, both drawers, demo badge and Reset all work; the sample tour crosses pages with spotlight and keys.

### Phase B: pages in parallel (11 packages; can be grouped into 6 agents as B1+B2, B3+B4, B5, B6+B7, B8+B9, B10+B11)

| WP | Files | Must deliver | Required `data-tour` keys |
|---|---|---|---|
| B1 Entry | pages/signin, systems, approvals, workspace, settings (+css); data/templates.js | Sign-in states; workspace picker; welcome cards; portfolio (KPIs, filters, grid/table, mini flow, stage %, next step, empty with templates, skeleton, returning row); approvals inbox (mine / all / decided, cross-workspace group); workspace members and roles; settings tabs with repo-change approval-reset dialog | sso-button, workspace-cards, welcome-cards, templates, system-card, continue-row, approvals-list, members, repo-settings |
| B2 Create | pages/new-system | 7 steps; sticky summary rail with context-readiness meter and "What happens next"; chip selects with Japan future-tier rules; live flow preview; per-row upload, describe or skip; approver pickers; repo connect states (idle, checking, connected, error); autosave; "Create" makes a new system from the template, or the hero under the tour | market-select, flow-preview, channel-chips, starting-rules, upload-checklist, approvers, repo-card |
| B3 Context | pages/context; data/context.js, documents.js | View A: checklist plus live per-file analysis timeline (job), coverage meter, unreadable-file error. View B: chat-first, inputs strip, "What I found" with citations through docViewer, conflict card, question queue one at a time with quick replies, upload-instead and skip, collapsed answered questions, Context-so-far panel flashing on update. View C: 6 AI documents (generating skeleton, status, built-from, viewer, Mark reviewed) plus gate `context` (Data Owner, simulated) | analysis-timeline, coverage-meter, what-i-found, question-card, ai-docs, doc-viewer |
| B4 Requirements | pages/requirements; data/requirements.js | Outline with status dots; requirement cards (market, flow stage, citations, Looks right, Suggest change with diff); open-questions panel; request-changes sheet with revision job and "Revised: compare"; gateBar with readiness; confirmed banner and Reopen via editGuard | req-card, open-questions, request-sheet, confirmed-banner |
| B5 Data | pages/data; widgets/mapping-canvas.js, erd.js; data/data-design.js | Sources grid and add-source sheet (upload, catalogue, describe); canvas with source, transform and entity columns, bezier lines (suggested dashed, confirmed solid, conflict red), drag to connect, inspector, unmapped tray, filters, "Accept all ≥90%", accessible list toggle; lead-flow lanes; ERD (business/technical), per-market protection; gate `data`. JP examples: OPT_IN consent gate, GENDER M/F vs POWN_SEX 0/1 conflict, EMAIL_ADDRESS missing for web-to-call, SESSION_ID identity gap | source-grid, mapping-canvas, mapping-inspector, lead-flow, erd, protection |
| B6 Design | pages/design; widgets/architecture.js, prototype-player.js; data/design.js, prototype-screens.js | Launch (inputs, prerequisites, two parallel agent cards, results, regenerate with impact); architecture with 5 working segmented tabs plus "More", zoom/fit, legend, region badge, node inspector, comments; prototype (screen rail by journey stage, desktop/mobile, JP/IN, walkthrough, comment pins, visited count); review gate (coverage matrix, risks, collected comments, gateBar) | design-inputs, agent-cards, arch-tabs, node-inspector, prototype-rail, coverage-matrix |
| B7 Plan | pages/plan; data/plan.js | Generate (inputs chips, "What you'll get", parallel agents); plan with 3 segments: capability cards in lead-journey order with REQ and scenario links, phase roadmap with gate markers and agent/human owners, tasks with side sheet, "Needs from you"; scenarios (Given/When/Then, filters, coverage meter, decision panel with consequences, gate `plan`) | capabilities, timeline, decision-panel |
| B8 Build | pages/build; widgets/diff-viewer.js; data/build.js | Sandbox (safety facts, provisioning job, access card, technical-details accordion); guardrails (locked toggles with override modal, bounded stepper, quiet hours in market tz, simulated channels, impact bar, changelog, separate "Try a failure"); build run (task timeline, log drawer, cancel, error); review (summary change cards by flow stage, checklist rail, code tab with split/unified, viewed, comments; gate `code`) | provisioning, guardrails, task-timeline, change-cards, diff |
| B9 Test | pages/test; data/test.js | Run (progress, scenario rows in journey order, dataset chip, auto-move to results with toast); results (one verdict banner, business KPIs, filterable table, evidence drawer, issues panel, conditional CTA); issue detail (sections, collapsed diff, timeline, approve fix and re-test job, accept risk with reason); evidence document (TOC, coverage, sign-off, approval rail, gate `uatRelease`) | scenario-progress, verdict, issue-decision, evidence-toc |
| B10 Release | pages/uat, go-live; data/uat.js, golive.js | Release stepper (evidence, approve, deploy job, share); UAT workspace (test app reusing prototype-player, scenarios with Mark result, issues pipeline with "Ask AI to fix", sign-off panel with gate `uat`); go-live (readiness ring, owner cards, handover tabs and download, per-market connections with secret refs, compliance, window, confirm dialog with rollback, release job, POC/pilot wording from market config) | release-stepper, test-app, uat-issues, signoff-panel, readiness-ring, golive-dialog |
| B11 Operate and Change | pages/operations, change; data/ops.js, changes.js | Monitoring portfolio (no sys); overview, health, campaign, recommendations and releases tabs (funnel, KPIs with sparklines, pipeline map, threshold charts in JST/IST, guardrail panel, stuck leads, shared recommendation drawer: approve opens change.html, never code); change workspace (chat-first scope with questions, requirement diff, highlighted flow, compact build/test, user check, release with rollout and rollback, release history) | funnel, pipeline-map, campaign-funnel, rec-drawer, monitoring-list, change-chat, release-panel |

### Phase C: integration (1 agent)

- Write `tour-steps.js` with all 64 steps and narration from `proposedCopy` and PO feedback tags. Fill `coach.js` and `assistant.js`.
- Promote requested components.
- Wire `nextStep` hrefs and every primary CTA to the next stage.
- Reconcile numbers through `sys.metrics`: the same 240 / 186 / 42 figures across test, UAT and ops.
- Grep pass for terminology ("project", "Local simulation").
- Acceptance: the free-mode primary-CTA walk from sign-in to Operate completes without the tour; every tour step resolves its highlight.

### Phase D: verification (1 agent; section 8)

---

## 8. Verification

1. **Static checks (`node dev/check.js`, read-only):**
   - every manifest file and CSS link exists; every `*.html` href target exists;
   - JS has no `import`, `export`, `type="module"`, `fetch(` or `XMLHttpRequest`; no CDN URLs;
   - CSS has no `!important` outside `.sr-only`; templates have no `style="` except `style="--`;
   - emoji regex `[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]` and ✓ ⚠ ⟳ glyphs are banned;
   - content denylist: `TCPA`, `555-01`, `Rachel`, `David Chen`, `propensity`, `XGBoost`, `LightGBM`, `Claude`, `Singapore`, `Hong Kong`, `Korea`, `United States`, `Local simulation`, and `\bProjects?\b` in UI strings;
   - page modules are evaluated in a Node `vm` sandbox with a stub `AIAE.page`, to check that every tour step's `view`/`tab` exists and every `data-tour` key appears in its page source.
2. **Server:** add this to the `.claude/launch.json` that `preview_start` resolves. Today the only one is `projects/metlife/.claude/launch.json`. The session cwd is the review package, so create `.claude/launch.json` there if needed. The absolute path keeps cwd from mattering.
   ```json
   { "name": "aiae-v2", "runtimeExecutable": "python",
     "runtimeArgs": ["-m","http.server","8793","--directory","D:/iCloudDrive/Desktop/For Addlly/Projects/addlly_Stage/projects/metlife/aiae_prototype_v2"],
     "port": 8793 }
   ```
3. **Runtime self-test:** `AIAE.selftest()` returns:
   - `errors` (from the window.onerror collector);
   - `deadControls`: `[data-action]` with no handler, and buttons with no action, href or submit that are not disabled;
   - `badLinks`;
   - `missingTourTarget`;
   - `overflowX` (scrollWidth > innerWidth);
   - `externalRequests` (performance entries not on localhost or file).
4. **Browser pass:** `preview_start aiae-v2`, then:
   - `resize_window` 1440×900. For each of the 64 steps: `navigate(url)` → `javascript_tool("AIAE.selftest()")` → `read_console_messages(onlyErrors)` → screenshot at scale 0.5 for the S-track steps.
   - Repeat at 1024×768, then reset to the desktop preset.
   - Run `dev/tests.html` and `dev/kitchen-sink.html` with zero failures.
   - `read_network_requests` shows only local assets.
5. **Flow checks:**
   - A free walk using only primary CTAs.
   - Blocked approve shows its reasons.
   - Approve through plan, edit REQ-02, and confirm the dialog lists Design v1 and Plan v1; after confirm the rail shows them invalidated and upstream gates stay approved.
   - Edit a guardrail after test: only code and later gates clear.
   - On a live system, a recommendation starts a change: working v(n+1) with live vn retained.
   - Cancel a running job: nothing is applied. Reload mid-job: it resumes.
   - Reset demo.
   - `?nostore=1` and `?nostore=2` cross-page walks keep state and checkpoint.
   - First-run versus returning experience.
6. **file:// check:** try `navigate("file:///D:/iCloudDrive/Desktop/For Addlly/Projects/addlly_Stage/projects/metlife/aiae_prototype_v2/index.html")` in the Browser pane. If file URLs are blocked there, rely on the static guarantees (no fetch, no modules, script injection only) plus the `nostore` checks, and ask the user to double-click `index.html` once in Edge to confirm.
7. **Accessibility spot-check:** tab order through the shell; visible focus; Esc closes overlays; toasts are announced; `aria-invalid` on wizard errors; 12px minimum text at Fit on canvases.

### Critical Files for Implementation
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\model.js
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\core.js
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\components.js
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\shell.js
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\data\systems.js