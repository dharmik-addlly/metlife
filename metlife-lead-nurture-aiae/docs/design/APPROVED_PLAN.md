# MetLife AIAE Lead Management — Prototype Clean Rebuild

> **Note (v2.1):** this is a historical design record. The stage list, order, gates and approvals have since changed to follow *AIAE Complete Delivery Lifecycle Flow v2.1*. For the current lifecycle see `docs/CONTRACT.md` §4.5.


## Context
The current prototype (`C:\Users\Admin\Downloads\METLIFE_AIAE_UI_PROTOTYPE (3).html`, 660KB, ~5,130 lines) is a 30-screen "guided journey" (44 steps, 14 retired) layered on a legacy v1 app, with 5 style blocks (~1,450 lines of override CSS, 212 `!important`). The product owner's review and the Oct 2 2026 meeting found it does not read as a modern app or explain onboarding. A read-only audit of all 30 screens (8 agents) plus 3 independent design reviews (journey/messaging, implementation, visual system) produced the plan below. Outcome: a clean, modern, multi-page prototype that tells the AIAE story clearly — create a lead management system → build context (checklist → AI analysis → one-by-one questions → AI-drafted documents) → requirements → visual data mapping → design → plan → build/test → user testing → hand over / go live → monitor → change — with every old screen redesigned at full fidelity.

## Decisions (confirmed with user)
- Clean rebuild (port content, not code) · Multi-page static prototype, shared CSS/JS, no build, opens by double-click (file://)
- All 30 old screens redesigned at equal depth (merged screens become full-fidelity, deep-linkable views/states)
- Presenter navigation hidden behind a floating **Demo tour** toggle
- Markets: **Japan and India only** — no other region anywhere

## Audit — systemic problems the rebuild must eliminate
1. Presenter bar is the primary nav, sits above the brand header, bypasses sign-in and every gate.
2. Code opens first (steps 5–6 force `LeadForm.tsx`, line 3896/4916).
3. Every new system is auto-seeded with 3 docs + a 17-message full-lifecycle chat; empty states are unreachable.
4. Chat is congested: docs listed 3×, 7+ personas, fake scripted user turns, Approve buttons inside chat, no timestamps (`time` vs `at`), 9–11px text.
5. Explorer can't collapse on desktop; Code tab before Records; lists artifacts that don't exist yet.
6. Retired-step redirects broke routes (screen 7 CTA loops to itself; UAT sign-off, handover, connect-live, change-release unreachable → nothing can go live).
7. Approve enabled without prerequisites; regenerate/save silently wipes downstream approvals.
8. Hard-coded screens contradict state (tests always 5/5, consent 78% vs 77.5%, v1/v2/v3 mismatch, TCPA/US numbers).
9. Four names per screen; "Project" everywhere; generic "Reviewed Lead Management Pilot".
10. Architecture tabs at 10px, clipped `nowrap`, sticky overlap; tab state leaks into other screens.
11. Scattered "local simulation" disclaimers, emoji UI, inline styles, 3 fonts, 5 blues.

## Round-2 product-owner feedback (5 Oct 2026) — binding changes
Full spec: `docs/design/FEEDBACK_ROUND2.md`. Summary of what changed in the inventory:
- **S03/S04 first-time & empty systems page** → visual "Start here": hero + illustrated 7-step "How it works" journey (upload → AIAE confirms understanding → chat fills gaps → context package → AIAE designs data mapping, database, architecture, plan → clickable prototype with versions → build, test, release) + "Prepare before you start" checklist (download) + templates.
- **S05–S08 wizard → 4 steps:** Start ("What do you have?" basics + starting-documents checklist: brief, BRD, meeting notes/transcripts/chat exports, journeys/scenarios & workflow, data sources & field lists, consent rules, extras) · Setup (questionnaire-based: data sources, channels, scenarios, products, handoff, goal — each with optional document upload, live flow preview) · People · Repository.
- **S10 context#analysis** → "Here's what I understood from your documents": verified facts by topic + secondary "What I still need" checklist + **"I've finished uploading — start the conversation"**; only then **S11** chat opens centre stage.
- **Explorer** = Your inputs · Created by AIAE (artifacts appear one by one) · Conversations. **No code anywhere before the first build.**
- **S14 system#overview** → card-based **System home** (landing page): story timeline, Your inputs cards, Context package card, "Designed by AIAE" artifact cards, **HTML prototype card → "View prototype ↗" (new tab)**, Conversations list, Build & release (collapsed until plan approved).
- **S22 design#prototype** → "Prototype & versions": version rail (v1, v2, v3), change-request chat that creates new versions, preview + "Open in new tab ↗", compare versions.
- **New page `prototype.html`** (18th page, standalone, no shell): the generated lead management app prototype for `?sys=&v=` (customer, advisor, manager screens; 日本語/English for Japan).
- **Chat sessions (`sys.sessions`) and AI artifacts (`sys.artifacts`)** are first-class and visible in the explorer and System home.
- Pre-coding stages get the most design attention; the post-build flow is broadly accepted as planned.

## Target experience

### Shell (every signed-in page)
- **App bar (48px):** MetLife mark + "AIAE Lead Management" · workspace switcher (`Japan · Digital Sales` / `India · Digital Marketing`; a workspace = one region instance) · search · single **Demo environment** badge (the only disclaimer) · Approvals bell · Help (welcome tour, tips, glossary, reset demo) · avatar.
- **Sidebar, two modes:** workspace mode = Systems · Approvals · Monitoring · Workspace settings. System mode = "← All systems", mini system card with overall %, then the **vertical lifecycle rail**: Context · Requirements · Data · Design · Plan · Build · Test · User testing · Hand over (JP) / Go live (IN) · Monitor — each with % / "Needs you" / lock reason; current stage expands its sub-steps (the merged old screens). Collapses to a 56px icon rail ≤1279px.
- **System header (56px):** descriptive name, market chip, channel/product chips, flow chip (popover with the full lead flow), stage % ring, Files (explorer) and Ask AIAE toggles.
- **Explorer drawer** (Sources · AIAE documents · Decisions · Code) — collapsed by default; Code locked until Build. **Ask AIAE drawer** — stage-scoped, starts empty, never contains Approve. Max 3 regions visible.
- **Sticky decision bar** on gate views only: readiness ring "3 of 4 checks passed", "What's blocking?", Request changes, primary "Approve …". Approve exists nowhere else.
- First-time users: welcome cards + per-stage coach marks + Help "Getting started" checklist. Returning users: "Continue where you left off", "Since your last visit". Standard "What to check" block on every review page (meeting's "system check questions").

### Screen inventory (canonical; tour order; every row deep-linkable)
Hero system: **Japan Newsletter Subscriber Lead Management with Consultation Handoff** (workspace Japan · Digital Sales; sample persona Aiko Tanaka, Business Owner). Portfolio also seeds Japan Brochure & Seminar Follow-up, and India workspace systems: Young Professional & Life Event (Requirements), Web-to-Call & Face-to-Face Fast-Track (Build & test), Senior & Dormant Revival (Monitor, Hindi change pending).

| ID | Page / view | Old | Title → primary CTA |
|---|---|---|---|
| S01 | index.html#sign-in (+ redirecting, no access, session expired) | 1 | Sign in to AIAE Lead Management → **Sign in with MetLife SSO** |
| S02 | index.html#workspace | 1 | Choose a workspace → Open workspace |
| S03 | systems.html#welcome (first-time) | 1 | Welcome to AIAE Lead Management (4 cards) → Create a lead management system |
| S04 | systems.html | 2 | Lead management systems — cards: descriptive name, market/journey/channel tags, mini flow strip, stage + %, next step; KPIs; filters; empty-with-templates; returning row → New lead management system |
| S05–S08 | new-system.html#basics · #leads · #documents · #people | 3 | 5-step wizard: Basics (market shown from workspace, other market disabled with "switch workspace"; system type, journeys/prospect types, products, goal, auto-suggested name) · Leads, channels & handoff (live lead-flow preview; Japan LINE/SMS shown "Future") · **Starting documents guided checklist** (Required/Recommended/Optional, per-row Upload / Describe instead / Skip, "AIAE has started reading") · People & approvals (pre-filled) |
| S09 | new-system.html#repository | 4 | Connect your code repository (Azure Repos; states idle/checking/connected/no access) → **Connect and start building context** |
| S10 | context.html#analysis | 5 | AIAE is building your system's context — live per-file timeline (check → read → extract facts → cite → coverage → conflicts → questions) + checklist coverage → Answer AIAE's questions (12) |
| S11 | context.html#questions | 6 | Fill the gaps with AIAE — chat centre stage, inputs strip on top, "What I found" card with citations, **one question at a time** (quick replies, type own, upload instead, skip), answered collapse, "Context so far" panel; explorer collapsed → See what AIAE drafted |
| S12 | context.html#documents | 7 | Documents AIAE drafted — 6 cards (Context summary, Source register, Lead journey map, Requirements draft, Data mapping draft, Assumptions & open questions) with built-from citations + approver; Data Owner input-use gate → Send for data approval |
| S13 | approvals.html | new | Approvals (Waiting for you · Waiting for others · Done) |
| S14 | system.html#overview | 5 (reopen) | System home: what changed, one next step, never code |
| S15 | requirements.html (+ questions panel, request-changes sheet, approved) | 8 | Check and approve your requirements (REQ-01…08 cards with flow-stage tag, citations, "Looks right" / Suggest change) → Approve requirements |
| S16 | data.html#sources | 9 | Where your lead data comes from — multiple source cards + add-source sheet + data discovery panel → Continue to field mapping |
| S17 | data.html#mapping | 9 | How each field reaches the new system — **visual SVG canvas**: source nodes → transforms → target entities; dashed = AI-suggested, solid = confirmed, red = conflict (e.g. GENDER M/F vs 0/1); inspector; "Not mapped yet" tray; list-view fallback |
| S18 | data.html#flow | 9 | Your lead flow, end to end — swimlane, data used per step |
| S19 | data.html#model | 10 | Check and approve the data design — ERD (business/technical view) + Japan data-protection checklist → Approve data design |
| S20 | design.html#start | 11 | Design your system — two parallel agent cards → Start design |
| S21 | design.html#architecture | 12 | System architecture — **visible 14px segmented tabs with "More ▾" overflow** (Lead journey · System parts · Connections · Data & privacy · Where it runs), each with a one-line purpose; inspector; download/fullscreen act on the active tab |
| S22 | design.html#prototype | 13 | Clickable prototype — screen rail by journey stage & role, Desktop/Mobile, 日本語/English, comment pins |
| S23 | design.html#review | 14 | Review and approve the design — requirement coverage matrix → Approve design |
| S24 | plan.html#generate | 15 | Create the build plan — approved-inputs checklist, parallel planning/test agents |
| S25 | plan.html#plan | 16 | Build plan — "core features & deliverables" becomes **What the system will do** · **What you'll receive** · Timeline · Tasks; "Needs from you" rail |
| S26 | plan.html#tests | 17 | Approve the plan and tests (24 Given/When/Then scenarios incl. J-01–J-04) |
| S27–S28 | build.html#sandbox · #guardrails | 18–19 | Prepare the test sandbox (plain safety facts, provisioning checklist) · Safety rules (locked to approved policy; impact bar) |
| S29–S30 | build.html#build · #changes | 20–21 | Build your system (agent task timeline) · Review what changed (Summary by flow stage first, Code tab second) → Approve changes and start testing |
| S31–S34 | test.html#running · #results · #issue · #evidence | 22–25 | Testing in the sandbox · Test results (one verdict, bound to state) · Issue detail (approve fix & re-test) · Evidence report → Send for user testing approval |
| S35–S36 | uat.html#release · #testing | 26–27 | Release to user testing (evidence → approve → set up → invite) · User testing (Test app · Scenarios · Issues + sign-off panel) |
| S37 | go-live.html | new (retired 35–37) | JP: Hand over the Japan POC · IN: Go live (pilot) — readiness ring, handover package, ops owner, connections, compliance, roll-back |
| S38–S41 | operations.html#overview · #health · #campaigns · suggestion drawer | 28–30 | Monitoring (chip "POC · sample traffic"/"Pilot") · System health (pipeline node map) · Campaign performance (funnel) · Suggestion → **Start a change** (never opens code) |
| S42–S45 | change.html#scope · #build-test · #user-check · #release | new (retired 41–43) | Change workspace: chat-first scope + "What changes" panel → compact build/test → quick user check → release / roll back |
| S46 | system.html#settings | 4 (settings) | System settings incl. repository, approval-reset dialog |
| S47 | workspace.html | new | Workspace settings: people & access via SSO groups, approvers & substitutes (login management) |

### Context-building content (Japan hero; India variants in seed)
- **Checklist (15 items):** BRD · journeys & segments · consent & contact rules · lead data field list (T_YEC_QUOTE_MST, T_CONSULT_REQ, T_SEMINAR_CONSULT_REQ) · lead sources · handoff rules · existing test cases (Required for JP: J-01–J-04) · approved templates · sample records · meeting notes · KPIs/baseline · product rules · data-flow diagrams · campaign code master · architecture standards. JP 7 Required / 4 Recommended / 4 Optional; Required items show gaps but never block.
- **12 one-by-one questions:** goal confirmation → quiet-hours conflict (21:00 vs 20:00 JST, both sources quoted) → prospect types in v1 → missing/withdrawn OPT_IN → consent for consultation requests → follow-up count & timing → handoff score 80 → Salesforce handoff fields → identity matching → templates (optional) → 180-day dormancy (optional) → measures & baseline (optional).
- **Fact status chips app-wide:** From document (citation) · Confirmed by you · Assumption (not approved) · Open question.
- **Hero numbers (one `metrics` object, consistent everywhere):** 6 files, 38 facts, 1 conflict, 12 questions; 8 requirements, 24 scenarios; 12 files changed; 500 sample leads; 23/24 → fix → 24/24; funnel 1,240 → 930 opted in → 860 in lead management → 112 at score 80+ → 96 handed to advisors.

### Progress model
Stage % = weighted checkpoints, gate = last 10% (a stage shows ≤90% until a named person approves). Overall % = Σ stage weight × stage % (Context 12, Requirements 8, Data 12, Design 12, Plan 8, Build 16, Test 12, User testing 12, Hand over/Go live 8). Monitor shows health, not %. Request-changes drops dependent stages to "Needs redo" with an explaining banner.

### Messaging rules
Product "AIAE Lead Management" (expanded once: AI-first Adaptive Engineering). Objects: lead management system (never project), workspace, stage, approval, version ("Version 1"), sample data, test sandbox, suggestion. Banned → replacement: telemetry → monitoring; local simulation/synthetic → sample data; UAT → user testing; intent/propensity → priority score (rule-based); regenerate → ask AIAE to redo; revision/working v1 → Version 1. AI speaks as "I", single persona, no emoji, no fake user turns. Times carry JST/IST; laws never stated as fact ("confirm with Compliance"); unconfirmed rules marked "(proposed)". Japan = email via Adobe Campaign only (LINE/SMS "Future"); India WhatsApp = template messages only. No TCPA, US numbers, cross-sell/bancassurance/ULIP/chatbots, ML wording.

### Visual system
Colour rule: **AI proposes (violet) · People decide (blue) · Approved (green)**. Interactive primary `#0061A0`; MetLife `#0090DA`/`#A4CE4E` as accents only; navy-tinted neutrals; semantic tones; validated flow-stage ramp and chart series. System font stack (Segoe UI Variable → system-ui, plus Japanese/Devanagari/Tamil fallbacks; no network). Type 12–48px, minimum 12px, weights 400/500/600. 4px spacing, radii 4–16, 5 elevation levels, z-index scale, reduced-motion support. CSS `@layer tokens, base, components, diagram, shell, pages, utilities`; no `!important`, no inline styles (except custom properties), inline-SVG icon sprite injected by JS, no emoji. Widths: reading 760, forms 720+320 aside, dashboards 1280, canvases full-bleed. Breakpoints 1440/1280/1024/768.

## Technical architecture
- **Location:** `D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\`
- **Pages (17):** index, systems, new-system, system, workspace, approvals, context, requirements, data, design, plan, build, test, uat, go-live, operations, change (`.html`), each a ~15-line skeleton with `<body data-page>` and one `<script src="assets/js/load.js">` that injects the ordered manifest (`async=false`; classic scripts only — no ES modules, no fetch, works on file://).
- **assets/css:** tokens, base, components, shell, diagram, pages/<page>.css (scoped `body[data-page]`).
- **assets/js:** `core.js` (window.AIAE namespace, util/esc/html tag, event bus, store, nav, action delegation, one **stage/route-title registry** driving rail, H1, document.title, breadcrumb and tour) · `model.js` (lifecycle: stages, gates, roles, progress, nextStep, canApprove, approve, requestChanges, impactOf, invalidate with confirm; fastForward checkpoints) · `jobs.js` (simulated agents: steps, cancel, resume after reload, speed/freeze/fail-sim) · `components.js` (buttons, tags, chips, cards, KPI tiles, stepper, tabs w/ overflow, tables, banners, empty/skeleton/error/locked states, agent card, question card, citations, form controls, dropzone, people picker, modal/confirm/sheet/toast/coach, gateBar, requestChangesSheet, editGuard) · `chat.js` · `shell.js` · `tour.js` · `a11y.js` · `widgets/` (svg/icons, charts, diagram engine shared by mapping canvas / lead-flow / architecture / ERD, doc-viewer, prototype-player, diff-viewer) · `data/` (markets, people, workspaces, agents, glossary, coach, systems, templates, documents, one content file per stage, assistant, tour-steps) · `pages/<page>.js` (one `AIAE.page(key, {views, defaultView, actions, coach})` module each).
- **State:** content library (immutable, per contentRef) vs persisted state (gates, jobs, answers, edits, mappings, comments, issues, threads, audit). Persistence chain: localStorage (probe, try/catch) → `window.name` → memory rebuilt from seed + URL. Seed only on first run/reset/schema bump; never inject into an existing system. Timestamps stored as offsets.
- **URLs:** `?sys=&view=&tab=&item=&at=<checkpoint>&sim=loading|empty|error&ws=&tour=&demo=1&firstrun=1&reset=1`. Locked views render a locked state with reason, never redirect.
- **Gating:** gate roles from the blueprint (context: Data Owner; requirements: Business Owner; data: Business + Data Owner; design/plan: Design Reviewers; code: PR Reviewer; user-testing release & sign-off: UAT approvers; go-live: Deployment Owner; suggestions/change scope: Business Owner). Other-role approvals are simulated (3–5 s) or via the tour's "Mark approved (demo)". Edits to approved work show an impact dialog listing exactly which later approvals clear; request-changes always produces a revised draft.
- **Demo tour:** floating pill bottom-right; panel with chapters, Full (~60 steps covering S01–S47 + key states) and Short (~20 steps) tracks, narration + presenter notes + PO-feedback tags, spotlight on `data-tour` targets, Prev/Next (PageUp/PageDown, arrows), Reset demo, View as first-time user, Fast-forward.
- **Ported content (rewritten, scrubbed):** JourneyModel approve/invalidate/run semantics (2253–2320), REQ structure (2230–2236), report() scenario examples (2325–2331), runAgents epoch pattern (4993–5006), GUIDANCE (745–759) → coach marks, INTAKE_STEPS/QUESTIONS (1253–1270, 825–831), SAMPLE_DOCUMENTS (327–397) rewritten, Data Architect schema (421) → ERD, diagram tables (4066), previewScreens (4096–4113), diffsMap/FILE_META (4522, 4666) scrubbed, handoverDocuments (4520), monitoring content (4366–4505) and legacy proposal logic (856–1000), brand SVG (735), a11y patterns (4905–4913, 5097–5103).
- **Not ported:** auto-reseeding, seeded lifecycle chat, scripted user turns, presenter nav, retiredSteps, forced code-open, TCPA/US data, made-up US names, propensity/ML wording, disclaimers, emoji, inline styles, GitHub PR clone, prototype Delivery/Activity screens.

## Execution (Ultracode — run as sequential workflows, I review between phases)
0. **Setup (me):** create folder; copy the audit JSON + 3 design reviews into `aiae_prototype_v2/docs/design/` as build-agent references; add `aiae-v2` (python http.server 8793, `--directory` the new folder) to `projects/metlife/.claude/launch.json` (switch session dir back to `projects/metlife` if preview_start needs it).
1. **Workflow A — Foundation (3 agents):** A1 runtime + model + jobs + core seed data + `dev/tests.html`; A2 design system (tokens/base/components CSS, components.js, chat.js, icons, charts, diagram engine, doc viewer, `dev/styleguide.html`) in parallel; then A3 shell + tour engine + all 17 HTML skeletons + placeholder page modules + widget stubs with final signatures. Shared files frozen after this.
2. **Workflow B — Pages in parallel (6 agents, each owns only its pages/css/data/widgets):** B1 entry (index, systems, approvals, workspace, system) · B2 new-system + context · B3 requirements + data (mapping canvas, ERD, lead flow) · B4 design + plan (architecture viewer, prototype player) · B5 build + test (diff viewer, evidence) · B6 uat + go-live + operations + change. Missing shared components are built locally and listed as promotion requests.
3. **Workflow C — Integration (1–2 agents):** full tour-steps.js with narration, coach marks, assistant replies, promote components, wire every primary CTA to the next stage, reconcile metrics, terminology grep.
4. **Workflow D — Verification + adversarial review:** browser pass (below) + 3 reviewers (PO-feedback traceability, visual/a11y quality, state/flow correctness) → fix loop until clean.
5. **Deliverables:** the prototype, `README.md` (how to open, tour keys, reset), `docs/SCREEN_AUDIT.md` (each old screen: problems found → new screen(s)), traceability table (feedback/meeting notes → screens).

## Verification
- `node dev/check.js` (static): all manifest/CSS/href targets exist; no `import/export/type=module/fetch`/CDN; no `!important`, no `style="` except custom props; emoji/glyph ban; denylist (TCPA, 555-01, propensity, XGBoost, Korea, Singapore, "Local simulation", "Project" in UI strings); every tour step's view and `data-tour` target exists.
- `preview_start aiae-v2` → for every tour step at 1440×900 and 1024×768: navigate → `AIAE.selftest()` (JS errors, dead controls, bad links, missing tour targets, horizontal overflow, external requests) → console errors → screenshot (Short-track steps); `dev/tests.html` and `dev/styleguide.html` with zero failures; network shows only local assets.
- Flow checks: free walk sign-in → monitoring using only primary CTAs; blocked approve shows reasons; edit an approved requirement → dialog lists Design/Plan approvals, rail shows "Needs redo", upstream untouched; suggestion → change keeps Version 1 running; cancel/reload a running job; Reset demo; `?nostore=1|2` walks keep state; first-time vs returning.
- PO checklist (each must visibly pass): SSO sign-in · "Lead management systems" with tags & flow · no code on opening a system · lead-management-specific create with uploads · context being built after repo connect · explorer collapsed, chat centre · questions one by one · checklist before chat · AI-drafted documents stage · clear requirements approval · visual multi-source mapping · architecture tabs visible and working · plain plan messaging · % progress · first-time vs returning.
- file://: try opening `index.html` via file URL in the browser pane; if blocked, rely on static guarantees and ask the user to double-click `index.html` once to confirm.

## Out of scope
Real SSO/backends/file parsing (reading is simulated; text files preview), full Japanese/Hindi UI translation (only prototype-player customer screens get 日本語), dark mode, layouts below 768px beyond basic stacking. The old prototype file is left untouched.
