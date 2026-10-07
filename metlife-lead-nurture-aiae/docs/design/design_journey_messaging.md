## AIAE Lead Nurturing v2: user journey, onboarding and messaging plan

Sources used (read-only): the audit JSON (`screenResults` for all 30 screens, plus `domain`) and the old prototype's `model.titles` list (line 2229), which I checked against the audit's 30 screens.

### 0. Six problems in the draft IA (fix these first)
1. **Market can't be a free choice in the wizard.** A workspace already sits inside one region instance. Inside "Japan · Digital Sales" the market is fixed to Japan and shown read-only, with a "Switch workspace" link. This enforces the rule that regions never mix (G04).
2. **The Japan system can't "go live".** Japan is a POC with no live customers, and AIAE never touches Japan's existing system. So the go-live page and the rail label depend on the market: Japan says "Hand over" and then "POC monitoring" on sample traffic; India says "Go live (pilot)", gated by the pilot decision and the Deployment Owner. The blueprint still has Japan show the full cycle (first build, an approved change, a monitoring-led improvement), so the hero tour can run end to end.
3. **No Japan/India switch inside a system.** Drop it from the prototype player, the UAT grouping and the test data (the audit had "Japan 120 · India 120"). Each workspace's portfolio shows only that region's systems. In the prototype player, replace the market switch with a language switch (日本語 | English).
4. **"Login management" has no screen.** Add `workspace.html`.
5. **Opening an existing system has no defined landing.** Add `system.html` with an Overview tab and a Settings tab.
6. **The context stage never closes.** Add the Data Owner's input-use approval at the end of the context package.

Content corrections (some of the audit's ideas break the domain data):
- Japan channels are Email through Adobe Campaign only. LINE and SMS show as disabled "Future" options.
- Scoring is a "priority score" and rule-based. Never use "intent score", "propensity" or ML wording.
- Remove US rules (TCPA/DNC, 555 numbers), "Alex Morgan", "Rachel Vance" and "David Chen".
- Remove offerings with no source in the domain data or that are out of scope: cross-sell, bancassurance, ULIP, chatbots.
- No region words in copy other than Japan and India: no Asia, APAC, US, global, or Azure region names.
- Azure Repos is the only repository provider.

---

### 1. Final screen inventory (table order = demo tour order)
Every row is its own URL (`page.html#view`), so each old screen opens directly. States marked * are full-fidelity states of that row. Hero system: **"Japan Newsletter Subscriber Nurture with Consultation Handoff"**. Persona: Aiko Tanaka, Business Owner (all names are sample data).

| ID | Page#view | Old | Purpose | Title / Subtitle / Primary CTA | States* | Tour narration |
|---|---|---|---|---|---|---|
| S01 | index.html#sign-in | 1 | SSO sign-in | **Sign in to AIAE Lead Nurturing** / Create, change and monitor MetLife lead nurturing systems for Japan and India. AI agents do the groundwork; named MetLife people approve every step. / **Sign in with MetLife SSO** | idle, signing in ("Signing you in with MetLife SSO…"), no access ("You don't have access yet" → Request access), session expired ("Sign in again") | "Sign-in is MetLife single sign-on only, so there are no passwords or email forms." |
| S02 | index.html#workspace | 1 | Choose a department/region workspace | **Choose a workspace** / Each workspace belongs to one department in one region. Japan and India data, rules and approvers are kept separate. / **Open workspace** | cards "Japan · Digital Sales: Business Owner · 2 systems" and "India · Digital Marketing: Viewer · 3 systems"; "Remember my choice"; skipped when you only have one workspace or chose to be remembered | "Workspaces are per department and per region, and your role in each one is shown before you go in." |
| S03 | systems.html#welcome | 1 (after login) | First-time welcome | **Welcome to AIAE Lead Nurturing** / Four things to know before you start. / **Create a lead nurturing system** (secondary: Look around first) | 4 cards: What a lead nurturing system does · How AIAE builds it · Where you decide · How you keep improving it | "A first-time user gets a 30-second introduction, and returning users never see it again." |
| S04 | systems.html | 2 | Portfolio | **Lead nurturing systems** / Every system this workspace is building or running, how far along it is, and what's needed from you next. / **New lead nurturing system** | loading, populated, first-time empty with 4 templates, filtered-empty, returning "Continue where you left off" row | "Projects are now lead nurturing systems, each with a descriptive name, market, channel and feature tags, its lead flow and a % complete." |
| S05 | new-system.html#basics | 3 | Wizard 1/5 | **New lead nurturing system** · 1 of 5 The basics / Tell AIAE what kind of system you need. Your choices shape the questions, documents and approvers that follow. / **Continue** | market read-only ("Japan · Proof of concept, no live customers"); system type; journeys or prospect types; products; goal; suggested name | "The create form asks lead nurturing questions (type, journeys, products, goal) and suggests a descriptive name." |
| S06 | new-system.html#leads | 3 | Wizard 2/5 | 2 of 5 Leads, channels and handoff / Where leads come from, how we reach them, and where ready leads go. The preview on the right draws your lead flow. / **Continue** | live lead-flow preview; LINE and SMS shown as "Future" for Japan | "Channels follow each market's rules: the Japan POC is email only, with LINE shown as a future option." |
| S07 | new-system.html#documents | 3 (+ old 7's upload) | Wizard 3/5: guided checklist | 3 of 5 Starting documents / Add what you already have. Only Required items are needed to start; anything else can be described in words or skipped, and AIAE will ask later. / **Continue** | per row: Missing · Uploading · Checking · Ready · Couldn't read · Described · Skipped; summary rail "6 of 7 required"; chip "AIAE has started reading your files" | "The guided checklist comes before any chat. It explains why each item matters, and AIAE starts reading as soon as a file arrives." |
| S08 | new-system.html#people | 3 | Wizard 4/5: approvers | 4 of 5 People and approvals / These named people approve each step. We've filled them in from your workspace list; change them only if this system needs different people. / **Continue** | pre-filled; changed-from-default marker | "Every decision has a named owner, pre-filled from the workspace, so an AI never approves anything." |
| S09 | new-system.html#repository | 4 | Wizard 5/5: Azure Repos | 5 of 5 Connect your code repository / AIAE keeps this system's code here, works on its own branch and sends every change to your team for review. Next, it builds your system's context. / **Connect and start building context** (tertiary: Connect later) | Not connected → Checking access… → Connected (protected main) → No access (Request access); "What happens next" rail | "Connecting the repository finishes setup, and the button says what happens next: AIAE starts building the context." |
| S10 | context.html#analysis | 5 | Context being built, and how | **AIAE is building your system's context** / It reads each file, picks out what a lead nurturing system needs, and checks it against the checklist. Every fact links back to where it came from. / **Answer AIAE's questions (12)** | reading (per-file timeline), file couldn't be read (Describe instead), ready | "Right after setup you see the context being built and how: each file read, facts taken out with their sources, and gaps and conflicts found." |
| S11 | context.html#conversation | 6 | Chat-first questions, one at a time | **Fill the gaps with AIAE** / AIAE found 38 facts in your 6 files. It has 12 questions to finish the context (9 needed, 3 optional) and will ask them one at a time. / (after the last answer) **See what AIAE drafted** | analysis card, current question, answered questions collapsed, free-text "Proposed update", all answered; explorer collapsed; inputs strip on top; "Context so far" panel | "The chat is centre stage with your files on top. AIAE shows what it found, then asks one question at a time with quick answers." |
| S12 | context.html#package | 7 | Documents the AI wrote itself + context gate | **Documents AIAE drafted** / Written by AIAE from your 6 files and 12 answers. Open each one, ask for changes if something is off, then send the context to Kenji Sato (Data Owner) for approval. / **Send for data approval** → after approval **Continue to requirements** | drafting (skeleton cards), ready, needs your input, updated (diff badge), waiting for Kenji, approved | "This stage shows the work the AI did itself: six documents, each citing its sources and showing who approves it." |
| S13 | approvals.html | new | Approvals inbox | **Approvals** / Decisions waiting for you, and decisions you're waiting on, across this workspace. / row CTA **Review** | tabs: Waiting for you · Waiting for others · Done; empty state | "The approvals inbox shows the context waiting for Kenji and what his approval will unlock." |
| S14 | system.html#overview | 5 (reopening) | System home, never code | **Japan Newsletter Subscriber Nurture with Consultation Handoff** / Routes newsletter and quote sign-ups into email journeys, emails only people who opted in, and hands engaged leads to advisors. Proof of concept on sample data. / **Continue: check requirements** (changes with state) | first-time explainer; returning "Since your last visit"; in use → banner linking to Monitoring | "When Aiko comes back the next day, opening the system shows what changed and one next step, never code." |
| S15 | requirements.html | 8 | Confirm business requirements | **Check and approve your requirements** / AIAE turned your context into 8 requirements, each with a check that proves it works. Approving them unlocks data design. / **Approve requirements** | reviewing; open questions (one at a time); request-changes sheet ("Tell AIAE what to change" → Send to AIAE); AIAE revising; approved ("Approved by Aiko Tanaka · Version 1 · 5 Oct 2026" → Continue to data design) | "Requirements read like rules a business owner can check, each tagged with its flow step and source, and the button says what approving unlocks." |
| S16 | data.html#sources | 9 | Multiple sources + data discovery checklist | **Where your lead data comes from** / AIAE found 7 sources in your documents. Confirm each one and check what data really exists before mapping. / **Continue to field mapping** | empty, suggested, add-source sheet (upload sample · pick a known system · describe it) | "Data starts with sources and a discovery checklist that shows honestly what exists. For example, Adobe Analytics isn't linked to lead IDs yet." |
| S17 | data.html#mapping | 9 | Visual mapping canvas | **How each field reaches the new system** / Follow the lines from each source field to the new system. Dashed lines are AIAE's suggestions, solid lines are confirmed; click a line to check it. / **Continue to lead flow** | inspector open; tray "Not mapped yet (3)"; conflict (GENDER coded M/F vs 0/1); list view | "Mapping is visual: several sources flow through conversion steps into the new system, and anything unmatched waits in a tray." |
| S18 | data.html#flow | 9 | Whole lead flow | **Your lead flow, end to end** / Follow one lead from sign-up to advisor handoff and see which data each step uses. / **Continue to data model** | per-step data panel | "The flow view joins it all up, so anyone can follow one lead from sign-up to an advisor." |
| S19 | data.html#model | 10 | Data model + protection + gate | **Check and approve the data design** / How lead, consent, email and handoff records are stored and protected in the Japan instance. Approving unlocks design. / **Approve data design** | Business view / Technical view; blocked (with reasons); changes requested (field diff); approved | "One gate approves the mappings and how data is protected, and the Data Owner signs off the protection items." |
| S20 | design.html#start | 11 | Launch two design agents | **Design your system** / Two AI agents draft the architecture and a clickable prototype at the same time from your approved requirements and data design. Takes about 2 minutes. / **Start design** | ready, running (two agent cards), done, error | "Design runs two agents side by side and shows the step each one is on." |
| S21 | design.html#architecture | 12 | Architecture, tabs fixed | **System architecture** / How the parts of your system handle a lead from sign-up to advisor handoff. Choose a view; click any part to see what it does and which requirements it meets. / **Continue to prototype** | tabs, each with a one-line description: Lead journey · System parts · Connections · Data & privacy · Where it runs; inspector; comment pins | "The architecture tabs now work and say what each view is for, starting with the lead journey instead of servers." |
| S22 | design.html#prototype | 13 | Prototype player | **Clickable prototype** / Try the system as a customer, an advisor and a campaign manager. Leave a comment wherever something should change. / **Continue to design review** | screens grouped by journey stage; Desktop/Mobile; 日本語/English; comment mode; "Sample data" watermark | "The prototype is organised by journey stage and role, in Japanese or English, with comment pins that carry into the review." |
| S23 | design.html#review | 14 | Design gate | **Review and approve the design** / Check that every requirement appears in both the architecture and the prototype. Approving unlocks the build plan. / **Approve design** | coverage grid; gap blocks approval; changes requested; approved | "The coverage grid shows every requirement is designed for before reviewers approve." |
| S24 | plan.html#generate | 15 | Plan and test agents | **Create the build plan** / AIAE turns your approved design into a step-by-step plan and the test scenarios that will prove each requirement. You approve both before anything is built. / **Create plan and tests** | inputs checklist (unapproved input blocks), running, ready | "Planning and test design start only from the approved inputs listed on screen." |
| S25 | plan.html#plan | 16 | Plan with clearer wording | **Build plan** / What the system will do, what you'll receive, and when. Every item traces back to an approved requirement. / **Review test scenarios** | views: What the system will do · What you'll receive · Timeline · Tasks; rail "Needs from you"; "Changed since you last looked" | "'Core features and deliverables' became two plain questions: what will the system do, and what will you receive?" |
| S26 | plan.html#tests | 17 | Tests + plan gate | **Approve the plan and tests** / 24 test scenarios prove your 8 requirements, including the Japan POC acceptance cases J-01 to J-04. Approving prepares the sandbox and starts the build. / **Approve plan and tests** | blocked, ready, changes requested, approved | "Each test reads as a situation and an expected result, and the grid shows every requirement is covered." |
| S27 | build.html#sandbox | 18 | Prepare sandbox | **Prepare the test sandbox** / A private, temporary copy of your system that uses sample data only. No customers are contacted and nothing is sent to Salesforce. / **Create sandbox** → **Start building** | blocked, setting up (checklist), ready, failed (Retry); technical details collapsed | "The sandbox is described in plain facts: sample data only, no real emails, nothing written to Salesforce." |
| S28 | build.html#guardrails | 19 | Sandbox safety rules | **Safety rules** / These rules come from your approved requirements. The sandbox applies them to every test email, and the tests check them. / **Save rules** | locked rules; change bar ("2 tests must run again"); read-only before the sandbox exists | "Safety rules are locked to what was approved, and changing one tells you exactly which tests must run again." |
| S29 | build.html#build | 20 | Agent build timeline | **Build your system** / AI agents build the approved plan in your sandbox, one capability at a time. Nothing is released until you review the changes. / **Start build** → **Review changes** | ready, running, done, error | "The build follows the lead flow (capture, consent, journeys, emails, priority, handoff), with the technical log hidden for engineers." |
| S30 | build.html#changes | 21 | Review changes, summary first | **Review what changed** / AIAE changed 12 files to deliver your 8 requirements. Read the summary, open the code only if you need it, then approve to start testing. / **Approve changes and start testing** | Summary (default) / Code; changes requested; approved | "Code review starts with a plain summary by flow step. The code is one tab away, never the first thing you see." |
| S31 | test.html#running | 22 | Tests running | **Testing in the sandbox** / Running 24 scenarios on 500 sample Japan leads. No customer data is used and no emails are sent. / (when done, moves on itself) **See results** | not built, running, finished toast | "Tests run as plain questions, like 'Is any email sent without opt-in?', with live counts." |
| S32 | test.html#results | 23 | Results | **Test results** / 23 of 24 scenarios passed. One issue needs your decision before the evidence report. / **Review the issue** | all passed → "Create evidence report"; failures | "Results lead with one verdict, business numbers like consent and quiet-hour breaches, and one next action." |
| S33 | test.html#issue | 24 | Issue + fix + re-test | **4 opted-in leads were held back** / Some older sample records store opt-in as 'Y' instead of 1, so these leads got no emails. AIAE has a fix ready and will re-run all 24 scenarios once you approve. / **Approve fix and re-test** | re-testing, resolved, "Accept and continue" (reason required) | "When a test fails, AIAE explains what happened, why, and the fix, and a person decides." |
| S34 | test.html#evidence | 25 | Evidence report | **Evidence report · Version 1** / Everything approvers need before user testing: requirement coverage, results, issues and how they were fixed, for the exact version tested. / **Send for user testing approval** | not ready (what's missing), ready, approved | "The evidence report links every requirement to its tests and results for the exact version tested." |
| S35 | uat.html#release | 26 (+ setup/invite half of 27) | Release to user testing | **Release to user testing** / Approve a test release and AIAE sets up a test app with sample data for your testers. Customers are never contacted. / **Approve test release** → **Invite testers** | stepper: Review evidence · Approve · Set up · Invite; blocked | "Releasing to user testing is four clear steps: review the evidence, approve, set up, invite testers." |
| S36 | uat.html#testing | 27 | User testing workspace | **User testing** / Testers try the full journey and report anything that's wrong. You can sign off when every scenario passes and no issues are open. / **Sign off user testing** | tabs: Test app · Scenarios · Issues; sign-off panel; landing page for invited testers; signed off → "Prepare hand-over" | "Business testers work through scenarios and report issues on the exact screen, and sign-off waits until everything passes." |
| S37 | go-live.html | new (restores retired 35–37) | Readiness and hand-over | JP: **Hand over the Japan POC** / Final checks before hand-over: sign-offs, hand-over notes, comparison with the deployed Japan POC and a named operations owner. The POC never connects to live customers. / **Approve hand-over and start monitoring**. IN: **Go live (pilot)** / Live use starts only after the pilot decision and the Deployment Owner's approval. / **Release to pilot** | not started, in progress, ready, releasing, done | "Hand-over is a readiness checklist (sign-offs, notes, an operations owner, release approval) with roll-back explained before anyone commits." |
| S38 | operations.html#overview | 28 | Monitoring overview | **Monitoring** (chip "POC · sample traffic" or "Pilot") / How the system is running and how leads are moving. AIAE suggests improvements; nothing changes until the Business Owner approves. / **Review 2 suggestions** | not in use yet (checklist), loading, healthy, needs attention, change in progress | "Once running, one page shows health, the lead funnel and AIAE's suggestions, in plain words." |
| S39 | operations.html#health | 29 | System health | **System health** / Is the system running reliably? Sends, delays and safety rules for version 1, in Japan time (JST). / **Review suggested fix** | healthy, needs attention, fix in progress | "Health shows each step of the lead flow as a coloured node, with a suggested fix described plainly first and technically second." |
| S40 | operations.html#campaigns | 30 | Campaign performance | **Campaign performance** / Where leads move forward and where they stall, from sign-up to advisor handoff. / **Review suggestion** | no data in range, normal | "Campaign performance shows where leads stall, and every suggestion states its evidence, sample size and confidence." |
| S41 | operations.html#suggestion (drawer) | 28–30 | One suggestion and the decision | **Suggestion: hand off consultation-page visitors at a score of 70** / In 30 days, 41 leads scored 70–79 and visited the consultation page; 22% later asked for a consultation themselves, versus 6% of others. Small sample, medium confidence. / **Start a change** (secondary: Decline · Ask AIAE) | technical variant: "Morning emails all send at 08:00 JST when quiet hours end; spread them over 30 minutes" | "Accepting a suggestion starts a change. It never opens code, and only the Business Owner can say yes." |
| S42 | change.html#scope | new (retired 41–43) | Change scope, chat first | **Change: hand off consultation-page visitors at 70** / Version 1 keeps running while AIAE builds and tests version 2. You'll see the results and choose when to release. / **Approve scope** | AIAE asks one question at a time; "What changes" panel (REQ-06 updated, flow step highlighted) | "A change starts with a short conversation and a 'what changes' panel showing the affected requirement and flow step." |
| S43 | change.html#build-test | new | Compact build and test | **Build and test the change** / AIAE re-runs all 24 scenarios plus 3 new ones and compares version 2 with version 1. / **Continue to user check** | running, results, "View code changes" link only | "Build and test show only results, with the current-versus-proposed comparison up front." |
| S44 | change.html#user-check | new | Light UAT | **Quick user check** / Your testers try the changed step only. Sign off when it works as agreed. / **Sign off change** | — | "User testing for a change is lighter: only the changed step is checked." |
| S45 | change.html#release | new | Release / roll back | **Release version 2** / Compare versions, then release. You can return to version 1 at any time. / **Release version 2** (secondary: Keep version 1); afterwards **Roll back to version 1** | released → back to Monitoring with a banner | "Release shows current and new results side by side, and roll-back is always one click away." |
| S46 | system.html#settings | 4 (2nd state) | Repository/details/people later on | **System settings** / Details, people and the code repository for this system. / **Save changes** | dialog "Changing the repository resets 3 approvals" | "The repository settings from setup stay available here, with a warning when a change would reset approvals." |
| S47 | workspace.html | new | Login and role management | **Workspace settings · Japan · Digital Sales** / Who can sign in, their roles, and the approvers for each decision. Access comes from MetLife SSO groups. / **Invite people** | tabs: People & access · Approvers & substitutes · Repositories · About this region | "Admins manage sign-in access, roles and approver lists for the department here." |

**Old-screen coverage:** 1→S01/S02/S03 · 2→S04 · 3→S05–S08 · 4→S09+S46 · 5→S10 (+S14) · 6→S11 · 7→S12 · 8→S15 · 9→S16/S17/S18 · 10→S19 · 11→S20 · 12→S21 · 13→S22 · 14→S23 · 15→S24 · 16→S25 · 17→S26 · 18→S27 · 19→S28 · 20→S29 · 21→S30 · 22→S31 · 23→S32 · 24→S33 · 25→S34 · 26→S35 · 27→S36 (+S35) · 28→S38 · 29→S39 · 30→S40. All 30 are covered.

**Hero numbers, kept the same on every screen:**
- Setup: 6 files, 38 facts, 1 conflict, 10 gaps, 12 questions.
- Requirements and tests: 8 requirements (REQ-01 to REQ-08) and 24 scenarios, including J-01 to J-04.
- Build and test: 12 files changed, 500 sample leads, 23 of 24 passed before the fix, then 24 of 24.
- Monitoring funnel: 1,240 captured → 930 opted in → 860 in nurture → 112 at score 80+ → 96 handed to advisors.

---

### 2. Traceability: feedback and meeting notes → screens

| # | Feedback / note | Satisfied by | Status |
|---|---|---|---|
| P1 | Modern app, not slides | Shell on every page; presenter controls only behind the "Demo tour" toggle; one "Demo environment" badge | Covered |
| P2 | SSO sign-in | S01 (states), S02 | Covered |
| P3 | "Projects" → "Lead nurturing systems" with descriptive names + market/feature/flow tags | S04 cards, S05 suggested name, S14 header | Covered. Rule: the lead-flow strip uses neutral arrow chips; the build progress is a % bar. Never show both as stepper dots. |
| P4 | Opening a system never shows code first | S14 is the landing; Code tab in the explorer stays locked until Build; S30 opens on Summary; S41→S42 never opens code | Draft gap (no landing defined) → fixed by S14 |
| P5 | Lead-nurturing-specific create form | S05, S06 | Covered. Market is now read-only; "Starting rules" step cut |
| P6 | Upload artifacts during creation | S07 | Covered |
| P7 | Repo settings screen is OK | S09 (layout kept), S46 | Covered |
| P8 | After repo connect, show context being built and how | S09 CTA → S10 | Covered |
| P9 | Explorer collapsed by default, chat centre stage with input files | S11 (inputs strip, explorer collapsed) | Covered |
| P10 | Show AI analysing files, then questions one by one | S10 → S11 | Covered |
| P11 | Guided upload checklist before chat, not all mandatory | S07 (Required/Recommended/Optional; Describe instead; Skip), S10 coverage panel | Covered |
| P12 | A stage showing documents the AI created itself | S12 (+ explorer "AIAE documents") | Covered. Data Owner gate added |
| P13 | Clearer "confirm requirements" | S15 | Covered. One verb (Approve) and the unlock consequence in the subtitle |
| P14 | Visual data mapping: several sources, connect, see mappings and overall flow | S16, S17, S18 (+S19) | Covered |
| P15 | Architecture tabs broken/unclear | S21 | Covered. Tabs renamed, each with a description line; AIAE platform parts removed from the diagram |
| P16 | Plan "core features & deliverables" unclear | S25 ("What the system will do" / "What you'll receive") | Covered |
| P17 | Clean messaging everywhere | Section 6; single route-title map; one Demo badge | Covered |
| M1 | Workspaces per department | S02, app-bar switcher, S47 | Covered |
| M2 | Multiple systems | S04 | Covered |
| M3 | Login management | S47 (+ S01 no-access → Request access) | Gap in draft → S47 added |
| M4 | Connect code repo during setup | S09 | Covered |
| M5 | First-time user journey/tutorial | S03, coach marks per stage, Help panel "Getting started" checklist, "How this stage works" links, tester landing in S36 | Draft only had a welcome tour → expanded |
| M6 | Data discovery checklist | S07 (documents) + S16 data discovery panel (exists? access? sample? consent field? linked to lead ID?) | Gap → added to S16 |
| M7 | Step-by-step guidance with system-check questions | S11 one-by-one questions + a standard "What to check" block on S15, S19, S21, S22, S23, S25, S26, S30, S34, S36, S37 | Gap (no "What to check") → added |
| M8 | Progress tracking with % complete | Rail (stage %), S04 cards and S14/header (overall %), S10 coverage counts | Covered (Section 5) |
| M9 | Don't overload screens with delivery info | Chat has no seeded history; plan opens on "What the system will do"; technical logs collapsed; Releases tab and Templates nav cut | Covered |
| M10 | First-time vs repeat users differ | Section 4 | Covered |
| M11 | Sandbox → finalize → handoff → connect live → monitor → live updates | S27 → S36 → S37 → S38–S41 → S42–S45 | Covered, depending on market (Japan = hand-over plus POC monitoring) |
| M12 | Split into multiple connected HTML files | 17 pages, hash views, shared assets | Covered |

---

### 3. How the context gets built (hero = Japan; India differences listed)

**3a. Guided checklist** (S07; coverage repeated in S10). Each row has Upload, Describe instead and Skip ("AIAE will ask later").

| # | Item | Japan | India | Hero file / result |
|---|---|---|---|---|
| 1 | BRD or written request | Required | Required | JP_System_Data_Requirements_v1.2.docx |
| 2 | Customer journeys & segments | Required (prospect types, survey routing) | Required (7 proposed journeys) | JP_Nurture_Journeys_Survey_Routing.pptx |
| 3 | Consent & contact rules | Required (OPT_IN, quiet hours) | Required (per-channel consent, opt-out, do-not-contact, contact window, language) | JP_Consent_Contact_Rules.pdf |
| 4 | Lead data field list | Required (T_YEC_QUOTE_MST, T_CONSULT_REQ, T_SEMINAR_CONSULT_REQ) | Required (lead intake fields) | JP_Lead_Tables_Schema.xlsx |
| 5 | Lead sources & systems | Required | Required | Covered by #1 |
| 6 | Handoff rules & sales destination | Required | Required | Partly covered (#1) → Q8 |
| 7 | Existing test cases & expected results | **Required** (J-01–J-04 must pass) | Recommended | JP_POC_UAT_Cases_J01-J04.xlsx |
| 8 | Approved message templates | Recommended (Japanese email) | Recommended (Email/SMS/WhatsApp in English/Hindi/Tamil) | Missing → Q10 |
| 9 | Permitted sample records | Recommended (existing Japan dataset) | Recommended | Not given → AIAE generates sample data |
| 10 | Meeting notes / workshop transcripts | Optional | Recommended | Discovery_Workshop_Notes_2026-09.docx |
| 11 | KPIs, targets, baseline | Optional (compare with deployed Japan POC) | Recommended (pilot baseline) | → Q12 |
| 12 | Product details & eligibility | Optional | Recommended | Skipped |
| 13 | Process & data-flow diagrams | Recommended | Optional | Skipped |
| 14 | Campaign code master | Recommended (1,325+ banner-to-form mappings) | Optional | Skipped |
| 15 | Approved architecture standards | Optional | Optional | Skipped |

Totals: Japan has 7 Required, 4 Recommended, 4 Optional. India has 6 Required, 6 Recommended, 3 Optional. The S07 button unlocks once there is at least one file or a written description. Required items show what's missing but don't block.

**3b. Analysis steps** (S10 timeline; each file goes Queued → Checking → Reading → "N facts found" → Done / Couldn't read):
1. **Check files.** Type and size; secrets and restricted data removed (G03); macros not run; recordings need a transcript.
2. **Read** text, tables and slides; images go through text recognition.
3. **Extract facts** into 10 categories: Goal & measures · Prospect types & journeys · Lead sources · Lead fields · Consent & contact rules · Channels & messages · Priority score · Handoff · Test cases · Constraints.
4. **Cite** each fact to its passage (e.g. "Requirements §2.3").
5. **Check coverage** against the checklist and the lead nurturing blueprint.
6. **Find conflicts** (shown side by side) and gaps.
7. **Prepare questions**, blocking ones first.

Safety row: "1 line in the workshop notes looked like an instruction and was treated as information" (G01).

Per-file results:
- Requirements doc: 14 facts (goal, sources, Salesforce destination, 180-day dormancy).
- Schema: 3 tables, 25 fields, 2 facts: GENDER is coded M/F in one table and 0/1 in another, and T_CONSULT_REQ has no opt-in field.
- Consent rules: 6 facts (OPT_IN gates every send; quiet hours 21:00–08:00 JST proposed; LINE and SMS future).
- Journeys deck: 7 facts (routing by ANS3/ANS4/ANS5 plus age; score from opens and clicks; handoff at 80).
- UAT cases: 4 cases.
- Workshop notes: 5 facts, 1 conflict.
- Total: 38 facts. Coverage: 6 of 7 Required covered, 1 partly.

Every fact carries one of four status chips, used app-wide: **From document** (with citation) · **Confirmed by you** · **Assumption (not approved)** · **Open question**.

The "Context so far" panel in S11 has these sections: Market & language · Prospect types & journeys · Lead sources · Lead fields · Consent & contact rules · Channels & messages · Priority score · Handoff · Test cases · Success measures.

**3c. Questions asked one at a time** (S11; "Question 3 of 12"). Every card has a "Why this matters" line, quick replies, Type your own, Upload instead and Skip. A skipped question becomes an Open question.

| # | Question (AIAE speaks as "I") | Quick replies | Required |
|---|---|---|---|
| 1 | "I read your 6 files. I understand the goal as: route newsletter and quote sign-ups into the right email journey, only email people who opted in, and hand engaged leads to advisors with a summary. Is that right, and what result would tell you it's working?" | Yes, that's right · Edit the goal; then pick measures: More consultation requests · Faster advisor handoff · Better email engagement · Match the deployed Japan POC | Yes |
| 2 | "Your consent rules say no emails 21:00–08:00 JST, but the workshop notes say 'nothing after 20:00'. Which applies?" (both sources quoted side by side) | 21:00–08:00 JST (rules document) · 20:00–08:00 JST (workshop notes) · Ask Compliance, keep as open question | Yes |
| 3 | "Data exists for 4 of 8 prospect types. Which should the first version cover?" | All 4 with data (Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant) · Newsletter subscribers only · Choose… | Yes |
| 4 | "OPT_IN in T_YEC_QUOTE_MST holds email consent. What happens when it's missing or withdrawn?" | Block all emails (recommended) · Send to a review queue | Yes |
| 5 | "T_CONSULT_REQ has no consent field, and email can be empty for web-to-call requests. Where does consent for consultation requests come from?" | Match to the same person's OPT_IN by email · Advisor confirms on the call · Upload a document · Not sure, log it | Yes |
| 6 | "How many follow-up emails before we stop, and when should the first one go out? If the survey is already complete, should we skip the reminder?" | 3 emails, first after 1 day · 3 emails, first after 3 days · Other…; Skip reminder if survey complete · Send anyway | Yes |
| 7 | "Your journey deck hands leads off at a priority score of 80, based on opens and clicks. Keep 80?" | Keep 80 · Use 70 · Set a different rule… | Yes |
| 8 | "Ready leads go to Salesforce with an advisor summary. Which fields must it include?" | Use these 8 (QUOTE_NO, name, email, phone, survey answers, last email clicked, consultation notes, face-to-face flag) · Edit fields | Yes |
| 9 | "How should we spot the same person across the three tables?" | Email · Email or phone · Email and date of birth | Yes |
| 10 | "I couldn't find approved Japanese email templates. Upload them, or continue with placeholder wording marked 'Not approved'?" | Upload templates · Use placeholders (not approved) | Optional |
| 11 | "Leads with no activity for 180 days count as dormant. Stop emailing them, or move them to a slower revival cadence?" | Stop · Monthly revival email · Decide later | Optional |
| 12 | "Which measures should this system report, and what are today's values?" | Consultation requests/week · Time to advisor · Open rate · Click rate · Unsubscribe rate · Use the deployed Japan POC as the baseline | Optional |

Closing card: "Context is complete: 38 facts, 12 answers, 0 blocking questions. I've drafted 6 documents for you to check." → **See what AIAE drafted**.

India (Young Professional & Life Event system) uses the same order with these swaps:
- Q2 conflict: the spreadsheet says the survey reminder goes only to incomplete surveys; the meeting note says all leads.
- Q3: pick from the 7 journeys.
- Q4 and Q5: a consent field per channel, plus "Check the do-not-contact list?"
- Q6: contact window in IST.
- Q9: phone_e164 or email.
- Q10: which languages and channels (English/Hindi/Tamil × Email/SMS/WhatsApp templates) have approved wording.
- WhatsApp is described as template messages only; chatbots are never offered.

**3d. AI-drafted documents in S12** (more appear in the explorer later):

| Document | Contents | Built from | Approver |
|---|---|---|---|
| Context summary | What AIAE understood, with a citation per fact, conflicts and how they were settled | 6 files + 12 answers | Aiko reviews; **Kenji Sato (Data Owner)** approves the context for use |
| Source register | Each file's region, owner, version, date, permission, status | Upload details | **Data Owner** (input-use approval; this is the context gate) |
| Lead journey map | Sign-up → Consent check → Journey routing → Email nurture → Priority → Advisor handoff, with the rule at each step | Journeys deck, Q3–Q7 | Confirmed with requirements by **Business Owner** |
| Requirements draft (with checks) | REQ-01 to REQ-08 | All | **Business Owner**, at S15 |
| Data mapping & feasibility draft | Source fields, gaps (consent for consultation requests, GENDER coding, no Analytics link to lead ID) | Schema, Q5, Q9 | **Business Owner + Data Owner**, at S19 |
| Assumptions & open questions log | Every unsupported item | Skips, placeholders | **Business Owner** resolves |

Later documents and their approvers, from the domain data:
- Prototype, architecture, database design, test scenarios and plan: Design Reviewers (Security Owner checks security).
- Code review findings: automatic checks.
- Evidence pack: feeds the UAT approvers.
- UAT checklist: Technical and Business UAT Approvers.
- Hand-over notes: receiving team and Deployment Owner.
- Pull request: PR Reviewer.
- Release record: Deployment Owner.
- Monitoring suggestions: Business Owner (app) or Operations Owner (health).

---

### 4. First-time vs returning users
How it's detected: a localStorage flag `aiae.user.seen`, wrapped in try/catch, with `?user=new|returning` as the fallback. The Demo tour panel has "View as first-time user".

| Page | First-time | Returning |
|---|---|---|
| index | SSO → workspace picker always shown | SSO → last workspace directly if remembered |
| systems | S03 welcome; empty state with templates; coach mark on "New lead nurturing system"; Help "Getting started" checklist (5 items) | "Continue where you left off" row (system + exact step); "Waiting for you" tile |
| new-system | "Why we ask" rail open; example placeholders; "Use sample documents" per row | Rail collapsed; "Copy details from an existing system" |
| system overview | Collapsible "How a system moves through AIAE" (9 stages) | "Since your last visit" (up to 3 items) + next step |
| context#analysis | Coach marks on fact chips and citations | Skipped once analysis is done; goes to the next question |
| context#conversation | Tip: "Pick a quick reply, type your own, or skip; skipped questions become open items" | "Welcome back, 4 questions left"; answered ones collapsed |
| context#package | "AIAE wrote these. Open each to check" | "Changed since you last looked" badges |
| requirements | Chip legend + "What approving means" | Filter "Changed / Needs review" |
| data | 3-hint canvas overlay (drag, click a line, dashed vs solid) | Opens on the last tab, filtered to "Needs review" |
| design | "How design works" (3 slides) | Opens the view with new comments |
| plan | 3 coach marks (what · when · needs from you) | Diff banner "2 tasks added since you last viewed" |
| build | Inline "What is a sandbox?" | "Build finished while you were away" |
| test | Explainer for verdict and business numbers | Lands on results with new issues |
| uat | Invited-tester landing (3 steps, my scenarios) | "My scenarios" filter |
| go-live | Readiness and roll-back explainer | Checklist picks up where it was |
| operations | "How to read this page" coach marks | "Since your last visit" (new suggestions or incidents) |
| change | "Version 1 keeps running" explainer | Picks up at the current step |
| approvals | "What is an approval?" note | Sorted by due date |

---

### 5. Progress % model
- **Stage %** = Σ(weight × done/total) over that stage's checkpoints. The gate is always the last 10%, so a stage reads at most 90% until a named person approves.
- **Overall %** = Σ(stage weight × stage %) / 100.
- **Where each shows:** the rail shows stage %. System cards, the S14 header and the overview show overall %. Hovering explains it, e.g. "Context 62%: 7/7 required documents · 5/9 questions · 0/6 documents checked · approval pending".
- **Monitor** has no %. It shows "In use · Healthy · 2 suggestions".

| Stage (weight) | Checkpoints (share of the stage) |
|---|---|
| Context (12) | Required checklist items covered 30 · analysis done 10 · required questions answered or logged 30 · drafted documents checked 20 · Data Owner approval 10 |
| Requirements (8) | Requirements marked "Looks right" or edited 60 · open questions resolved 30 · approval 10 |
| Data (12) | Sources confirmed 25 · required target fields mapped 35 · conflicts resolved 15 · protection items checked 15 · approval 10 |
| Design (12) | Architecture ready 20 · prototype ready 20 · comments resolved 20 · requirement coverage 100% 30 · approval 10 |
| Plan (8) | Plan created 30 · tests created 30 · "Needs from you" items resolved 30 · approval 10 |
| Build (16) | Sandbox ready 20 · capabilities built 50 · review checklist 20 · changes approved 10 |
| Test (12) | Scenarios run 50 · scenarios passed 30 · issues resolved 10 · evidence sent 10 |
| User testing (12) | Test release approved 15 · test app set up 10 · scenarios accepted 50 · issues closed 15 · sign-off 10 |
| Hand over / Go live (8) | 6 readiness items 90 · release approval 10 |

**Other rules:**
- Locked stage = 0%.
- Requesting changes on an approved gate drops that stage back to its value before approval. Stages that depend on it go to 0% and are marked "Needs redo", and a banner explains: "Overall progress went from 54% to 41% because the design changed."
- The checklist and context coverage show counts ("6 of 7 required"), never a second %.
- A change has its own %: Scope 25 · Build & test 35 · User check 25 · Release 15. The system stays "In use".

---

### 6. Naming and messaging rules
1. **Product:** "AIAE Lead Nurturing" in the app bar and titles. "AIAE (AI-first Adaptive Engineering)" is spelled out once, in the sign-in footer and Help. Never "Autonomous", "Workbench" or "Guided Journey".
2. **Objects:** lead nurturing system (never project or app), workspace, stage, approval, version, sample data, test sandbox, suggestion (monitoring). AIAE documents vs Sources (what the user uploaded).
3. **Stage names come from one route-title map** used by the rail, headers, breadcrumbs, document.title and the tour: Context · Requirements · Data · Design · Plan · Build · Test · User testing · Hand over (JP) / Go live (IN) · Monitor. Group labels: Discover · Design & plan · Build & test · Release · Monitor.
4. **Verbs:**
   - "Approve [thing]" means a named person signs off a gate. "Request changes" is its counterpart.
   - "Confirm" is only for agreeing with an AI summary in chat.
   - Every primary button is verb + object. The subtitle or helper text states what happens next ("Approving unlocks the build plan").
5. **Versions:** "Version 1" / "Version 2". Never "working v1", "revision", "build #3" or "v3 replaces live v2".
6. **Statuses:** Not started · In progress · Waiting for [name] · Approved by [name] · [date] · Changes requested · Needs redo · Locked ("Unlocks when requirements are approved").
7. **Banned word → replacement:**
   - telemetry → monitoring
   - local simulation / synthetic → sample data
   - deploy (UAT) → set up / release
   - UAT → user testing ("UAT" only once, in parentheses)
   - PR / commit / merge → code review, in the Code tab only
   - intent/propensity score → priority score
   - orchestrator / agent names in chat → AIAE
   - regenerate → ask AIAE to redo
   - record (noun) → document or decision
   - "Illustrative" and inline disclaimers → the single **Demo environment** badge ("Sample data only. Nothing connects to MetLife systems or customers.")
8. **AI voice:** in chat AIAE says "I", and there is one persona. Page copy says "AIAE". Agent names appear only on progress cards ("Design agent"). No emoji. No fake user turns. Chat starts empty for each stage.
9. **Markets:**
   - Only Japan and India; no other region names anywhere.
   - Times always carry JST or IST. Dates look like "5 Oct 2026".
   - Japan: email only (LINE/SMS "Future"). India: WhatsApp means template messages only.
   - Don't state laws as facts. Write "Japan privacy rules: confirm with Compliance".
   - Unconfirmed rules carry "(proposed)" until a person confirms them.
10. **People:** sample Japanese names in Japan, sample Indian names in India, each with a role ("Kenji Sato · Data Owner").
11. **Errors and empty states:** what happened → why → one action. Example: "This file couldn't be read. It may be a scanned image. Upload a text version, or describe it instead."
12. **Two different tours, two names:** "Welcome" / "Getting started" is the in-product onboarding. "Demo tour" is the presenter control.

---

### 7. Cut, merge, add

**Add**
- **A1 `system.html` (Overview + Settings).** Fixes "never code first", gives returning users and approvers a landing, holds the repository settings for existing systems, and is a second entry to change.html ("Request a change"), for business-requested changes.
- **A2 `workspace.html`.** Login and role management through SSO groups, approver substitutes, repositories.
- **A3 Data Owner input-use gate on S12.** The blueprint's stage-1 gate; without it the context stage never ends.
- **A4 A standard "What to check" block on every review page.** This is the meeting's "system check questions". Example: "Is any email sent without OPT_IN = 1?"
- **A5 Help panel** with a "Getting started" checklist, coach marks per stage and "How this stage works" links.
- **A6 Data discovery panel on S16.** Japan: data confirmed for 4 of 8 prospect types; Adobe Analytics not linked to lead IDs; Salesforce not connected back.
- **A7 Invited-tester landing in S36.**
- **A8 Demo-only controls inside the Demo tour panel:** Fast-forward with demo answers · Mark approved (demo) for gates owned by others · View as first-time user · Reset demo · chapter list.

**Cut**
- **C1 Wizard market choice and "What are you doing?".** Market comes from the workspace. Changes start inside a system. Building for the other region isn't offered, because it implies reuse, which the domain rules out.
- **C2 Wizard "Starting rules" step.** AIAE asks these with document evidence (Q4–Q7). Asking twice is the overload the PO complained about.
- **C3 Japan/India switch in the prototype, mixed-market test data, and India systems inside the Japan portfolio.**
- **C4 GitHub Enterprise.** The blueprint names Azure Repos only.
- **C5 A separate cross-system Monitoring page.** The left-nav "Monitoring" opens operations.html with a switcher listing only systems in use.
- **C6 "Templates" nav item and the operations "Releases" tab.** Templates live in the empty state; release history goes to S14 "Decisions" and the explorer.
- **C7 Wrong content:** LINE as selectable for Japan, ML or intent wording, US regulations, "live" wording for Japan.

**Merge or change**
- **M1** Approvers become wizard step 4, pre-filled. The wizard is 5 steps: Basics · Leads & channels · Documents · People · Repository.
- **M2** The S03 welcome lives on systems.html, so index stays sign-in only.
- **M3** Rail label "Go live" depends on market; "Operate" becomes "Monitor"; the page title is "Monitoring" with a POC or Pilot chip.
- **M4** S35 takes over the setup and invite half of old 27.
- **M5** Explorer tabs: Sources · AIAE documents · Decisions (approval log with version) · Code. Code appears from Build onwards and shows a lock icon before that.
- **M6 Portfolio seed.**
  - Japan workspace: the hero, plus "Japan Seminar Applicant Follow-up" (Context · 20%, illustrative).
  - India workspace: Young Professional & Life Event (Requirements), Web-to-Call & Face-to-Face Fast-Track (Build & test), Senior & Dormant Revival (Monitor, a Hindi change pending). Reached by switching workspace, as an optional tour branch.

### Critical files for implementation
- C:\Users\Admin\AppData\Local\Temp\claude\D--iCloudDrive-Desktop-For-Addlly-Projects-addlly-Stage-projects-metlife\0eb21dab-fd93-4501-94b7-33f9b1771608\tasks\w0hx0stpu.output (domain seed source: checklist, questions, documents, sources, glossary)
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\data\ (planned seed files: systems.js, questions.js, documents.js, checklist.js, progress weights)
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\shell.js (planned: route-title map, market-aware rail, explorer/chat drawers, Demo badge)
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\tour.js (planned: 47-step narration, demo-only controls)
- C:\Users\Admin\Downloads\METLIFE_AIAE_UI_PROTOTYPE (3).html (reference only: `model.titles` line 2229, labels line 4851)