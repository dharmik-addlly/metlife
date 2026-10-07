# Screen audit — old AIAE prototype (30 screens)

Source: the single-file prototype `METLIFE_AIAE_UI_PROTOTYPE (3).html` (660KB). It was audited read-only on 5 Oct 2026 by 7 screen auditors and a Blueprint domain extractor. The full structured findings, with line references and redesign proposals, are in `design/audit_and_domain.json`.

Each section says what the screen showed, what was wrong, and where it now lives in the rebuilt prototype (`aiae_prototype_v2`). Screen IDs S01–S47 refer to the screen inventory in `design/APPROVED_PLAN.md`.

## Problems that affected every screen

1. A presenter bar (Previous / Next / "N / 30" / a screen picker) was the main navigation. It sat above the brand header and let anyone skip sign-in and every approval.
2. Opening a project went straight to a code file (`LeadForm.tsx`) instead of the project itself.
3. Every new project was silently filled with 3 sample documents and a 17-message chat about the whole lifecycle (user testing, handover, live monitoring). As a result, empty states and "new conversation" never worked.
4. The AI chat was congested: documents listed three times, 7+ agent personas, scripted fake "You" messages, Approve buttons inside the chat, missing timestamps, and 9–11px text.
5. The project explorer could not be collapsed on desktop. It showed Code before Records and listed documents that did not exist yet.
6. Retired-step redirects broke routes. The Upload screen's main button looped back to itself. User-testing sign-off, handover, connect-live and change release were unreachable, so nothing could ever go live.
7. Approve buttons were enabled before their prerequisites were met. Regenerating or saving silently wiped later approvals and bumped versions.
8. Hard-coded screens contradicted the real state. Tests always showed 5/5. Consent was 78% on one screen and 77.5% on another. Versions v1/v2/v3 disagreed. US rules (TCPA) and US phone numbers appeared in a Japan/India product.
9. Each screen had up to four different names (tab title, screen picker, page heading, breadcrumb). "Project" was used everywhere instead of "lead nurturing system", with generic names like "Reviewed Lead Nurturing Pilot".
10. The architecture tabs used 10px text and were clipped. The sticky chat slid under the sticky bar.
11. "Local simulation" disclaimers were scattered through the copy. Emoji were used as icons. The file mixed inline styles, three fonts and five blues, with 212 `!important` rules across five layered style blocks.

## Old screen 1 — Sign In

**Verdict:** redesign · **Redesigned as:** S01 Sign in (SSO); S02 Choose a workspace; S03 Welcome (first-time)

**What it showed**

From top to bottom: (1) the legacy body .auth-stripe, a 4px blue/green gradient (line 274, CSS line 9). (2) A sticky presentation nav bar, prepended above the header (4843). It has a disabled 'Previous' button, a primary 'Next', the count '1 / 30', the phase text 'Project setup', a <select> of all 30 internal screen names ('1. Sign In' ... '30. Business Campaign Monitoring & Approval'), and a 4px segmented progress bar. (3) A white header with a 3px blue top border (2484) and the brand: a two-leaf SVG, 'Lead Nurturing AIAE', then a divider and 'MetLife'. The chat and sign-out buttons are hidden by CSS on this view (2390). (4) The body is a centred 440px column on grey: h1 'Sign in' (34px); an inline-styled paragraph 'Welcome to MetLife AIAE Guided Journey. Build, review, and govern autonomous lead-nurturing systems.'; a field labelled 'MetLife work email' prefilled with alex.morgan@metlife.com; and a full-width primary button 'Continue to AIAE' with an arrow icon. There is no sidebar, footer or chat. The browser tab reads 'AIAE | Sign In'.

**UI gaps**

- No SSO entry point. It is an email text field with no IdP button (Entra ID or Okta), no password and no MFA cue.
- No workspace or department selection after sign-in, even though the meeting notes ask for department workspaces and login management.
- No product value proposition or visual hero. A first-time user cannot tell what the product does or why to sign in.
- No language switch (EN / 日本語), although Japan is the POC market.
- No access-request or help link, and no 'not provisioned' error state.
- No loading or redirect state and no SSO failure or session-expired states.
- Presentation controls (Previous/Next, 1/30, screen dropdown, progress bar) are shown on a login page, so any visitor can jump to any later screen.
- The brand sits in a generic header rather than on an auth card, so the page reads like a form inside an app shell.
- …and 1 more (see design/audit_and_domain.json)

**Messaging problems**

- 'Welcome to MetLife AIAE Guided Journey' frames the product as a demo or presentation, not an app.
- 'Build, review, and govern autonomous lead-nurturing systems' is jargon-heavy, and 'autonomous' clashes with the human-approval message.
- 'Continue to AIAE' leaves the acronym unexplained. AIAE is expanded elsewhere as 'Autonomous AI Engine for Lead Nurturing' (legacy line 771), not 'AI-first Adaptive Engineering'.
- 'MetLife work email' tells the user the login is email-based, which contradicts the SSO requirement.
- The nav phase label reads 'Project setup' on the sign-in page.
- The product name differs across the page: brand 'Lead Nurturing AIAE', copy 'MetLife AIAE', <title> 'AIAE | Guided Lead Nurturing' (line 6), legacy 'Sign in to MetLife AIAE' / 'Enter AIAE Workbench' (770-775).

**Broken or buggy**

- The email field is not required (field() at 3912 never sets required). An empty submit still runs state.email='' and move(1) (5111), so the user lands in Projects with no identity.
- Sign-out (5012) clears the email, but the field re-prefills 'alex.morgan@metlife.com' (4143). Every user effectively signs in as Alex.
- Projects are not scoped per user. state.projects is global, unlike the legacy per-email accounts (2096-2100).
- The 'Next' button and the screen <select> bypass authentication entirely. You can go from step 0 straight to Monitoring.
- The nav is moved above the brand header with root.prepend (4843). The stripe, the nav and the header's 3px border stack as three accent bars at the top.
- The intro paragraph uses an inline style (style="font-size:14px;color:#214368") instead of design tokens.
- A second, different sign-in screen exists in the legacy app (767-785, 'Enter AIAE Workbench' with a 'Launch Step-by-Step Guided Journey' link). It is never reachable because the journey UI auto-starts (3875 active=true, 5129 draw()).

**Product-owner feedback that applies**

- Sign-in must clearly be MetLife enterprise SSO, not an email form.
- It should look like a modern, professional app; it is currently hard to understand from an onboarding perspective.
- Meeting notes: login management, workspace creation and department workspaces, a tutorial for first-time users, different content for first-time vs repeat users.

**New title and main button:** "Sign in to MetLife AIAE" → **Sign in with MetLife SSO**

## Old screen 2 — Your Projects

**Verdict:** redesign · **Redesigned as:** S04 Lead nurturing systems

**What it showed**

Shell: the stripe, then the sticky nav ('2 / 30', phase 'Project setup', screen select, progress), then the header. The header shows the brand, an 'AIAE Chat' pill button with a green pulsing dot and an 'ACTIVE' badge, and a sign-out icon. A 210px left sidebar has two text buttons: 'Projects' (aria-current) and 'Monitor'. Main area on light grey: h1 'Projects'; subtitle 'Your projects and connected versions.'; a secondary button '+ Create project'; then a vertical list of full-width bordered cards. Each card shows the name (h2), the objective, a 'Next:' line, a status pill and an 'Open project' button. Default data: (1) 'Reviewed Lead Nurturing Pilot' / 'Qualify consented leads and send high-intent leads to advisors.' / 'Connected v1 · Next: Review monitoring proposal' / pill 'Connected v1' (green). (2) 'MetLife Lead Nurturing Pilot' / the identical objective / 'Next: Connect repository provider' / pill 'Draft'. Projects created later are appended at the bottom.

**UI gaps**

- Cards have no tags: no market (Japan/India), products, channels, segments or features.
- No flow summary per system (capture → consent → score → nurture → advisor handoff).
- No progress indicator (% complete or lifecycle stage), which the meeting notes ask for.
- No owner, team, department, created or last-updated metadata.
- No search, filter (market, status, channel) or sort, and no grid/table toggle.
- No portfolio KPIs (live systems, in build, awaiting my approval, leads handed off).
- No 'awaiting my approval' inbox or badge.
- No empty state or template gallery for first-time users, and no tutorial entry.
- …and 3 more (see design/audit_and_domain.json)

**Messaging problems**

- 'Projects' should be 'Lead nurturing systems'. The platform builds only lead nurturing systems.
- Subtitle 'Your projects and connected versions.': 'connected versions' is internal jargon.
- Names 'Reviewed Lead Nurturing Pilot' and 'MetLife Lead Nurturing Pilot' say nothing about market, product, channel or flow.
- Both cards carry the same objective, 'Qualify consented leads and send high-intent leads to advisors.', so they cannot be told apart.
- 'Next: Connect repository provider' and 'Next: Review monitoring proposal' use engineering wording, not business actions.
- Status pills 'Draft', 'In review', 'Sandbox built', 'User testing approved', 'Connected v1' and 'Updating v2' (3946) are inconsistent and technical.
- …and 1 more (see design/audit_and_domain.json)

**Broken or buggy**

- The header 'AIAE Chat' pill shows 'ACTIVE' with a pulsing dot because chatOpen defaults to true (3876, 4842), yet no chat panel is rendered for step<5. Its aria-label reads 'Close AIAE Chat'.
- Clicking that chat pill on steps 1-3 does not toggle chat. It navigates to step 6, the conversation of whichever project is currently selected (5028-5030). By default that is the sample project, not one the user chose.
- The sidebar 'Monitor' button jumps to step 38 for the currently selected project, even if that project is a fresh draft that was never built or connected (4833, 5010).
- 'Open project' lands on screen 5, which auto-opens the code editor on src/frontend/LeadForm.tsx (4916, 3896, 4141). Code is the first thing the user sees.
- A project created with a blank Business outcome renders an empty <p> on its card. 5112 passes '' to model.project(), so the default objective is skipped.
- A name hack strips '(Sample)' at load (3880), but the breadcrumb re-adds ' (Sample)' on step 25 only (4860). Sample labelling is inconsistent.
- The phase eyebrow is computed (4846) but hidden by CSS (.j-main .j-eyebrow{display:none}, 2376). Dead code.

**Product-owner feedback that applies**

- 'Projects' should instead be 'Lead Nurturing Systems'; the platform only creates lead nurturing systems.
- The list should describe each system: replace names like 'Reviewed Lead Nurturing Pilot' with descriptive names plus TAGS for market (Japan/India), features and an overall flow summary.
- Opening a project must never show code first (the 'Open project' destination).
- Modern, professional app look; onboarding clarity.
- Meeting notes: workspace creation and multiple projects, department workspaces, progress tracking with % complete, first-time vs repeat user segmentation, avoid screens busy with delivery information.

**New title and main button:** "Lead nurturing systems" → **New lead nurturing system**

## Old screen 3 — Create a Project

**Verdict:** redesign · **Redesigned as:** S05–S08 New lead nurturing system wizard (basics, leads & channels, starting documents checklist, people)

**What it showed**

Same setup shell: stripe, sticky nav ('3 / 30', 'Project setup'), header with the 'AIAE Chat ACTIVE' pill and sign-out, and a sidebar with Projects/Monitor. Main: h1 'Create project' with no subtitle. The form is up to 760px wide: a text input 'Project name' (empty, no placeholder or help); a 90px textarea 'Business outcome'; a 90px textarea 'Starting context'; a primary button '+ Create project'; and a secondary 'Cancel' that carries a forward arrow icon. Nothing else: no upload, no market or channel fields, no steps, no explanation of what happens next.

**UI gaps**

- No system-type choice (new lead capture and nurture, dormant-lead revival, policyholder cross-sell, event/seminar follow-up, partner or bancassurance referral).
- No market selector (Japan/India), which should drive language, regulation (APPI vs DPDP Act) and default channels (LINE vs WhatsApp).
- No products, customer segments, lead sources, nurture channels, advisor handoff target, CRM or KPI inputs.
- No artifact upload during creation. The upload input is not even in the DOM at this step (4883).
- No guided checklist of what to upload, with Required/Recommended/Optional markers.
- No templates or 'start from an existing system'.
- No stepper or progress, and no preview of the flow being defined.
- No auto-suggested descriptive name.
- …and 3 more (see design/audit_and_domain.json)

**Messaging problems**

- 'Create project' is generic. It should say 'New lead nurturing system'.
- 'Business outcome' and 'Starting context' are vague labels with no helper text, examples or placeholders.
- 'Cancel' paired with a forward arrow icon reads as 'continue'.
- There is no subtitle telling the user why these inputs matter.
- The nav phase reads 'Project setup', and the select label reads 'Create a Project'.

**Broken or buggy**

- No field is required. A blank submit creates 'MetLife Regional Lead Nurturing Pilot' with an empty objective (5112); the model default is skipped because '' is passed.
- Every new project silently inherits 3 sample documents and the whole seeded lifecycle conversation through monitoring telemetry (2238-2240, GENUINE_LIFECYCLE_MESSAGES 399-473). It also gets provider 'Git', repository 'lead-nurturing' and branch 'main' preselected (2240), plus the fixed REQ-01..05 (5112). Nothing the user types shapes requirements, and the new project looks 'done' before any context exists.
- model.current() re-seeds sample documents and messages whenever either list is empty (2245-2250). A new system can therefore never reach a true empty state.
- Typed values persist as step-keyed drafts in localStorage (5097, restored at 4902). Abandoning the form and returning later pre-fills the old values with no notice.
- The nav 'Next' skips the form and opens Project settings for the previously selected project (by default the sample), not a new one.
- After submit it jumps to Project settings (move(3)) with no confirmation that the system was created.

**Product-owner feedback that applies**

- The create form (name / business outcome / starting context) is generic and poor. It must be lead-nurturing specific: what kind of system, which market, channels, products, segments.
- Artifacts should be uploadable right here, during creation.
- Before chat starts, provide a guided checklist of what to upload for a basic lead nurturing context, with not every item mandatory.
- Meeting notes: data discovery checklist before proceeding, step-by-step guidance screens, workspace creation, tutorial for first-time users, % progress.

**New title and main button:** "New lead nurturing system" → **Continue**

## Old screen 4 — Project settings – Git connection

**Verdict:** keep-polish · **Redesigned as:** S09 Connect your code repository; S46 System settings → Repository

**What it showed**

Same setup shell (nav '4 / 30', 'Project setup'; header with the 'AIAE Chat ACTIVE' pill; sidebar with Projects/Monitor). Main: h1 'Project settings', with no subtitle and no indication of which project is being configured. Form: a Provider select (Git | Azure DevOps); 'Organization or repository URL', prefilled https://github.metlife.com/digital-sales/aiae-lead-nurturing; a Repository select (lead-nurturing, advisor-workbench, campaign-services); a Branch select (main, develop, pilot/lead-nurturing); the muted text 'Local simulation · no credentials or remote access.'; and a primary 'Connect repository' (or 'Save project settings' once connected). After submit, a blue notice reads 'Project settings saved. lead-nurturing / main connected in local simulation.' Below the form a note reads 'Git · lead-nurturing · main connected in simulation.', followed by a primary '→ Open project' button.

**UI gaps**

- No system name, market tag or wizard stepper. The user loses track of what they are configuring.
- No explanation of why a repository is needed or what AIAE will do in it (branches, PRs, never pushing to main).
- No authorization flow (SSO/OAuth or GitHub App install) and no display of permission scopes.
- No connection test or status chip (checking → connected → error).
- The repository list is hard-coded and not derived from the URL or org.
- No 'Create a new repository for me' or 'Connect later' option.
- No branch or PR policy settings (working branch naming, required reviewers).
- No 'What happens next' preview. The user should see that context building starts next.
- …and 1 more (see design/audit_and_domain.json)

**Messaging problems**

- The title 'Project settings' is generic. The same screen is called 'Project settings - Git connection' in the select and 'Connect Git or Azure DevOps' in the browser tab: three names for one screen.
- 'Provider: Git': Git is not a provider. The choices should be GitHub Enterprise, Azure Repos or GitLab.
- 'Organization or repository URL' is ambiguous next to a separate Repository dropdown.
- 'Local simulation · no credentials or remote access.' and 'connected in simulation' are demo disclaimers inside product UI.
- 'Open project' is a vague CTA for what should be 'Start building context'.
- The project-list nextTask copy reads 'Connect repository provider'.

**Broken or buggy**

- The error text says 'Enter a valid HTTPS repository…', but http: URLs are accepted (5113).
- The repository select is independent of the URL: the URL says 'aiae-lead-nurturing' while the options say 'lead-nurturing'.
- New projects already carry provider 'Git', repository 'lead-nurturing' and branch 'main' (2240). The form looks completed before the user acts, and nextTask only gates on providerConnected.
- After a successful connect the page stays put. The user has to find 'Open project' or the nav 'Next'.
- 'Open project' goes to step 5, which auto-opens src/frontend/LeadForm.tsx in the code view (3896, 4916, 4141). That violates 'code never first' and skips any context-building view.
- Changing settings on a connected project silently runs model.invalidate() and clears approvals (5113). The only feedback is an appended notice sentence.
- Reached through the nav from step 2 without creating anything, the page edits the default sample project and never says which project it is.
- Dead code: case 4 (4147) and the 'select-repository' handler (5114).

**Product-owner feedback that applies**

- Project settings (org / repository) is OK, so keep it and polish.
- After connecting the repo, the next screen should show that context is being built and how, not an overview.
- Code must never be the first thing shown after opening a project.
- Meeting notes: connect the code repository during project setup; step-by-step guidance; progress tracking.

**New title and main button:** "Connect your code repository" → **Connect and start building context**

## Old screen 5 — Open Your Project (Project overview)

**Verdict:** redesign · **Redesigned as:** S10 AIAE is building your system's context; S14 System overview (reopening a system)

**What it showed**

With the default 'Reviewed Lead Nurturing Pilot' project selected (reviewedSample 2348-2352) on a desktop wider than 1100px. (1) A sticky presentation bar sits above the brand header (prepended at 4843). It holds Previous, Next, the count '5 / 30', the phase 'Project setup', a screen dropdown showing '5. Open Your Project', and a 30-segment progress bar. (2) The header has the 'Lead Nurturing AIAE / MetLife' brand, an 'AIAE Chat' button with a pulsing dot and an 'Open' pill, and Sign out. (3) Breadcrumb: Projects > Reviewed Lead Nurturing Pilot > src/frontend/LeadForm.tsx. (4) A 44px activity rail with Explorer, Source control and Monitor icons. (5) The 246px explorer is always visible. Its heading is 'Project explorer'. The 'Code' tab is active and comes first; 'Project records' is second. The code tree root 'lead-nurturing' has New file / New folder / Refresh icons and the line 'Illustrative repository · local preview'. Folders: src/frontend (LeadForm.tsx, LeadIntake.tsx), src/backend (lead_repository.py, survey_rules.py, follow_up.py, consent.py), tests, docs, README.md. (6) The main area looks like an IDE editor tab: 'TS LeadForm.tsx ×' with Edit, Local preview and Open AIAE Chat buttons. Below it is the path 'src/frontend/LeadForm.tsx', a 47-line React/MUI LeadForm with line numbers and syntax colouring, and the footnote 'Illustrative source. Edits are saved only in this browser…'. (7) The chat is hidden (chatOpen=false) and the workbench is a single column. The real case-5 overview only appears after the user clicks the small ×. It shows h1 'Project overview'; a stats row (Working version v1 · Repository lead-nurturing · Status Connected v1); the objective 'Qualify consented leads and send high-intent leads to advisors.'; a 'Next task' panel reading 'Review monitoring proposal' with a Continue button that jumps to step 38; and the buttons 'Open conversation' and 'View code'.

**UI gaps**

- Code is the first thing shown on every route into the project: opening from the list, the breadcrumb link, the Explorer rail, or approving a monitoring plan.
- No sign that context building has started. There is no lifecycle or progress view (e.g. Context 0% → Requirements → Data → Design…) and no first-time onboarding or tutorial.
- The overview, once reached, is a generic stats row (version, repository name, status). There are no system tags (market, channels, products, flow) and no summary of what the system does.
- The explorer stays open on desktop even though explorerOpen=false. The collapse CSS only applies at max-width 900px (2667-2679), and .j-explorer-toggle is display:none on desktop (2636).
- The explorer lists every future artifact (Delivery evidence report, Operations runbook…) and a full code tree before any context exists. Nothing shows as locked or empty.
- Four columns of chrome (rail, explorer, editor, chat) plus a presentation bar. It reads like an IDE demo, not a business app.
- 'Next task' for the default project points to monitoring (step 38) from a screen that is meant to start the project.
- No way to see uploaded files or the creation brief here, even though the meeting notes ask for 'source documents/inputs at left'.

**Messaging problems**

- The h1 is the file name 'LeadForm.tsx' instead of a task-oriented title.
- 'Illustrative repository · local preview' and 'Illustrative source. Edits are saved only in this browser; they do not execute or change the application preview, approvals or remote repository.' are prototype disclaimers in product copy.
- 'Working version v1', 'Status: Connected v1' and 'Repository: lead-nurturing' are engineering jargon with no business meaning for a SalesOps user.
- The 'Local preview' button gives no hint that it jumps ten screens ahead to the prototype (step 16).
- 'Next task: Review monitoring proposal' on an 'Open your project' screen contradicts the flow.
- The phase label 'Project setup' says 'project' while the product owner wants 'Lead Nurturing System'.

**Broken or buggy**

- Auto-open code at line 3896 and in move() at 4916 means the screen's own content (case 5) is never shown by default. content() short-circuits at 4141.
- draw() adds a 'Back to screen' button (4842), but line 4884 removes it straight away via body.querySelector(':scope>.j-actions')?.remove(). The only way back is the small × tab-close or switching the explorer to 'Project records'.
- 'View code' in the overview opens src/frontend/LeadIntake.tsx. That file is not in SAMPLE_REPOSITORY, so sourceText (4128) shows an 8-line placeholder that doesn't match the auto-opened LeadForm.tsx.
- The 'Local preview' button (4884) calls jump(16) and skips past the requirements, data and design approval screens.
- The explorer file list is built twice: a flat 3-file list at 4867, then overwritten by journeyCodeTree() at 4891.
- The explorer tabs are reordered so 'Code' comes before 'Project records' (4865: tabs.append(codeTab, recordTab)).
- explorerOpen=false has no effect on desktop, so the state variable and the CSS disagree.
- The LeadForm phone field only accepts 10 digits (1562-1593). Japanese numbers can be 10-11 digits, so the sample code doesn't fit the Japan POC.

**Product-owner feedback that applies**

- 'Opening a project (screen 5) shows CODE first — code must never be the first thing.'
- 'After connecting the repo, the next screen should show that I'm now BUILDING CONTEXT and HOW the context is being built — not an overview.'
- 'Project explorer should be COLLAPSED by default.'
- 'It should look like a modern, professional app… hard to understand from an onboarding perspective.'
- Meeting notes: progress tracking with % complete; tutorial for first-time users; source documents/inputs at left; avoid screens busy with delivery information.

**New title and main button:** "Build your system's context" → **Start AI analysis**

## Old screen 6 — Start a Conversation (Project conversation)

**Verdict:** redesign · **Redesigned as:** S11 Fill the gaps with AIAE (one question at a time)

**What it showed**

Same shell as screen 5, but the count reads '6 / 30', the phase reads 'Requirements and data' and the dropdown shows '6. Start a Conversation'. The breadcrumb again ends in src/frontend/LeadForm.tsx. The explorer is open with the Code tab active and LeadForm.tsx highlighted. The MAIN area shows the same LeadForm.tsx React code (this is the 'lead form' the product owner mentions). The CHAT PANEL is open as a 380px right column (3599). Its heading is 'AIAE Chat' with four icon tools: New conversation, Conversation history, Expand, Close. A context bar reads '📎 Grounded:' followed by three chips cut to 16 characters: 'MetLife_AIAE_Lea…', 'Transcript_Sales…', 'Salesforce_Lead_…'. The message list contains about 17 bubbles: (1) a blue user bubble, 'Attached these source documents for the project requirements review.', with 3 file cards that each have view and remove icons; (2-11) ten seeded messages covering the whole lifecycle (described below), none of them timestamped; (12-17) six scripted 'Stage Review' turns. The three blue 'You · Stage Review' questions are 'What have we understood from the project brief, and what needs confirmation?', 'Which sources are available to support that?' and 'What should I do next, and what needs my approval?'. The three 'AIAE Stage Orchestrator' answers end with a 'Project brief' status card: '3 source documents attached', status 'Sources attached', a 'Confirmed requirements — 5 requirements' link, and the buttons 'Source documents' and 'Review requirements'. On render the panel auto-scrolls to the first scripted Stage Review question (4907). The composer has a textarea ('Message AIAE...'), an 'Attach Docs' button, small text 'No customer data or secrets', a send arrow, and a 9px line 'Local scripted conversation · files and messages stay in this browser.' Seeded conversation summary: the SalesOps Lead announces the Regional pilot (capture life/health leads, score intent, route to advisors within 5 minutes) and says three docs were uploaded. The 'Intake Specialist' lists the 3 files with emoji bullets and extracts the consent, 3-follow-up and >80 score rules. A DB question follows, and the 'Data Architect' replies with a 3-table schema in raw backticks. 'Generate architecture and prototype' gets a 'Solutions Architect' layer list. 'Build sandbox and run scenarios' gets 'QA & Compliance Guardian' with T01-T05 all passed. 'UAT approved, assemble handover' gets 'Release Manager' with the handover package and 'Approved version connected in live simulation'. 'Check live telemetry' gets 'Monitoring Watchdog' with 240 leads, a 78% consent rate, 99.98% SLA and a proposed v2 change plan. The case-6 content only appears after closing the file: h1 'Project conversation', then h2 project name, the objective, and 'Upload documents' / 'Review requirements'.

**UI gaps**

- Chat is pushed to a 380px side column while the centre shows irrelevant code. It should be the centre of the screen.
- The explorer is open on desktop with the code tree, which is useless while context is being created.
- No 'what I analyzed' summary that is grounded per file. Facts are not shown with citations to sources, and there's no confidence or coverage view.
- Questions are not asked one at a time. The scripted block asks and answers three questions at once, and the seeded history jumps across all 44 steps.
- No visible 'Context so far' model (market, lead sources, channels, products, segments, consent, scoring, handoff) that fills in as answers arrive.
- No suggested answers or quick replies. There's no 'skip' or 'upload instead' per question and no progress such as 'Question 2 of 5'.
- Documents appear three times in one panel (context bar chips, attachment bubble, Intake Specialist list) and a fourth time on screen 7.
- Conversation history and new conversation are icon-only, with no labels or thread list in view.
- …and 1 more (see design/audit_and_domain.json)

**Messaging problems**

- '📎 Grounded:' is jargon, uses an emoji, and the truncated file names can't be read.
- 'Attached these source documents for the project requirements review.' is shown as if the user wrote it.
- 'You · SalesOps Lead' and 'You · Stage Review' are two different 'you' personas. Seven agent names appear (Intake Specialist, Data Architect, Solutions Architect, QA & Compliance Guardian, Release Manager, Monitoring Watchdog, Stage Orchestrator), which is noisy and confusing at this stage.
- Seeded messages on a 'Start a conversation' screen say 'UAT review is approved…', 'Approved version connected in live simulation' and 'Awaiting your approval in Monitoring', which contradicts where the user is.
- The Stage Orchestrator text: 'Confirm the lead source, consent rules and advisor handoff owner before reviewing requirements.' asks three things at once.
- The default project's next-step line, 'Next outstanding step: Review monitoring proposal… this conversation does not approve or deploy anything.', mixes stages and adds a legal-style disclaimer.
- …and 3 more (see design/audit_and_domain.json)

**Broken or buggy**

- Auto-open code (3896/4916) hides case 6. The h1 shows 'LeadForm.tsx' instead of 'Project conversation'.
- Timestamp bug: seeded messages use a 'time' field (404, 410, …) but chat() passes message.at (4031), so chatTime returns '' and 10 of 17 messages have no time. Only the attachment bubble is timestamped.
- 'New conversation' (5040) sets messages=[], but model.current() (2248-2250) re-seeds GENUINE_LIFECYCLE_MESSAGES on the next draw, so you can never get an empty chat. Each click also archives another copy of the same thread.
- The empty states can't be reached. uploadPrompt (4030, 'No Requirements Documents Uploaded Yet') never shows because current() re-seeds SAMPLE_DOCUMENTS (2245-2246), and emptyChat() (3991) is never called.
- Dead code and state: chatContext(), taskList(), emptyChat() and files() are never called. chatMode is set (4965, 5017, 5024, 5034) but never read. const empty=false at 4028 is constant.
- The scripted 'Stage Review' user turns (4024) carry data-example='true', but no CSS styles that attribute, so they look exactly like messages the user typed.
- The context bar (159) is display:flex with no flex-wrap or overflow handling. Three chips plus the label (about 440px) won't fit in the roughly 350px panel, so the bar likely overflows or clips. This needs visual confirmation.
- Auto-scroll (4907) jumps to the first scripted Stage Review question, so the 11 earlier bubbles sit above the fold with no cue.
- …and 3 more (see design/audit_and_domain.json)

**Product-owner feedback that applies**

- 'Screen 6 opens a lead form + project explorer — useless while still creating context. Project explorer should be COLLAPSED by default; the CHAT should take centre stage plus the input files uploaded.'
- 'The UI should show, intuitively, the system analyzing files and creating context: first what the AI analyzed, then follow-up questions ONE BY ONE (not everything at once). The current AI chat is cluttered and congested.'
- 'After uploading, the user chats with AI; the AI shows the context it built and asks for more questions/docs.'
- 'Clean the messaging everywhere, proper professional UI.'
- Meeting notes: step-by-step guidance screens with system check questions; avoid screens too busy with delivery information.

**New title and main button:** "Here's what AIAE understood" → **Generate context package**

## Old screen 7 — Upload Documents (Upload Documents & Transcripts / Source documents)

**Verdict:** merge · **Redesigned as:** S12 Documents AIAE drafted (+ Data Owner approval)

**What it showed**

Shell: count '7 / 30', phase 'Requirements and data', dropdown '7. Upload Documents', breadcrumb Projects > Reviewed Lead Nurturing Pilot > Requirements and data. The explorer is open with tabs 'Code' (first) and 'Project records' (active). The project name appears as an h3, followed by record groups: Requirements (Source documents is highlighted; Confirmed requirements), Design (Delivery plan, Architecture design, Database design, Data mapping, HTML prototype), Testing (Test scenarios), Reports (Delivery evidence report), Handover (Knowledge transfer, Installation guide, Operations runbook). The MAIN area has h1 'Upload Documents & Transcripts', then a hero h2 'Document Ingestion & AI Grounding Hub' and 'Upload your Business Requirements Document (BRD), stakeholder discovery transcripts, call notes, or API specs to ground AIAE agents before requirement review.' Next is a dashed dropzone with a folder icon, 'Drop requirement files or meeting transcripts here', 'Supports .docx, .pdf, .txt, .md, .csv, .json (Max 5MB each)', and the buttons 'Browse Files' (primary) and 'Load Sample BRD & Transcript'. Three static cards follow: 'BRD & PRD / Business Requirements', 'Transcripts / Meeting Notes & MOM', 'Schemas / API & Data Contracts (Salesforce CRM payload…)'. The 'Grounded Project Documents (3)' panel carries a green 'AIAE Grounded' pill and three rows: the BRD .docx tagged BRD, the Transcript .txt tagged Transcript, and the Salesforce .csv tagged Data Spec. Each row shows size · extension · 'Attached <date>', a green 'Indexed ✓', 'View' and ×. Then comes '🤖 AIAE Grounding Analysis' with 3 cards: Consent Enforcement, Contact Attempt Limit and Advisor Handoff Approval, each 'Extracted from BRD §… & Discovery Call'. At the bottom are 'Continue to Goals & Requirements' (primary) and 'Discuss in AIAE Chat'. The CHAT PANEL on the right is open and shows exactly the same 17-bubble conversation as screen 6, including the same 3 attachments again.

**UI gaps**

- There is no guided checklist and no required-versus-optional distinction. The three category cards are static decoration and don't show coverage.
- The intake isn't specific to lead nurturing (lead sources, consent policy, channels, products, segments, scoring, advisor routing) or to the market (Japan or India).
- Upload happens after the 'conversation' screen. The product owner wants the checklist and upload before the chat starts, and uploads possible at creation time.
- The document list is shown in three places at once (main inventory, chat context bar, chat attachment bubble).
- The 'Grounding Analysis' shows constant text rather than what was actually extracted. There's no per-file analysis status (queued, reading, extracted, unreadable).
- No 'describe instead' path for users who have no document, and no 'not applicable' option.
- No step after upload that shows the documents the AI drafts on its own (requirements, data dictionary, journey flow). The next visible screen is 'Approve Requirements or Request Changes'.
- The explorer is open with every future record listed, and the chat repeats screen 6, so the page is congested.
- …and 1 more (see design/audit_and_domain.json)

**Messaging problems**

- Two competing headings: 'Upload Documents & Transcripts' and 'Document Ingestion & AI Grounding Hub'. 'Ingestion' and 'Grounding' are jargon.
- '…to ground AIAE agents before requirement review' doesn't say why it matters to the user.
- 'Indexed ✓' and 'AIAE Grounded' are claimed for every file.
- 'Extracted from BRD §2 & Discovery Call: …' is presented as analysis but is hard-coded.
- 'Why are no documents uploaded yet? Enterprise insurance AI systems require verified source material rather than generative guesswork. Starting ungrounded allows you to upload authentic MetLife artifacts…' is defensive, long and unreachable.
- The chat upload prompt cites 'TCPA consent' (US law) for a Japan/India product. It should reference APPI or the DPDP Act and local quiet hours.
- …and 2 more (see design/audit_and_domain.json)

**Broken or buggy**

- The primary CTA is dead. jump('Continue to Goals & Requirements', 8) calls move(8), and retiredSteps maps 8 to 7 (3872), so the same screen re-renders.
- 'Discuss in AIAE Chat' (chat-open) does nothing useful because chatOpen is already true on step 7 (move 4916). It only refocuses the textarea.
- The drag-and-drop promise is false: there are no dragover or drop listeners anywhere in the file. The dropzone div (role=button, tabindex=0) has no Enter/Space handler, because the keydown listener at 5099 only handles the expanded chat.
- The copy says '.json' is supported, but the file input accepts only '.txt,.md,.csv,.pdf,.docx' (4883).
- The upload handler reads text only for .txt/.md/.csv (5106). PDF and DOCX files are stored with empty text but still shown as 'Indexed ✓'.
- View on a user-uploaded file is wrong. openDocModal → findDoc (480-493) looks in the legacy project.sources and SAMPLE_DOCUMENTS, then falls back to a made-up document ('Document attached and indexed in project context…', 14200 bytes) with 'AIAE Grounded ✓'. The insights come from filename keywords (520-541), so the user's real text is never shown.
- The tag heuristic (4189) labels any file that isn't a BRD or transcript as 'Data Spec'.
- Removing the last document makes all 3 sample docs reappear, because model.current() re-seeds them (2245-2246). The empty state (4191) can't be reached.
- …and 3 more (see design/audit_and_domain.json)

**Product-owner feedback that applies**

- 'Before the chat even starts: a GUIDED CHECKLIST of what the user needs to upload for a basic lead nurturing system's context; not all items are mandatory.'
- 'Then a stage that shows what documents the AI has created on its own (e.g. requirements, data dictionary...). "Confirm requirements" is understood but must be clearer.'
- 'Artifacts should be uploadable right here in creation.'
- 'Clean the messaging everywhere.'
- Meeting notes: data discovery checklist before proceeding; source documents/inputs at left; confirm business requirements.

**New title and main button:** "Review what AIAE drafted" → **Review & confirm requirements**

## Old screen 8 — Approve Requirements or Request Changes (h1 shows 'Confirmed requirements')

**Verdict:** split · **Redesigned as:** S15 Check and approve your requirements

**What it showed**

Shell: top nav bar (Previous / Next, '8 / 30', phase label 'Requirements and data', screen <select> showing '8. Approve Requirements or Request Changes', thin segmented progress strip), header with brand, an 'AIAE Chat · Active' toggle and sign-out. Breadcrumb 'Projects > Reviewed Lead Nurturing Pilot > Requirements and data'. Left: 48px VS Code-style activity bar (Explorer / Source control / Monitor icons) and a 250px Project explorer that is always expanded on desktop, with 'Code' and 'Project records' tabs (Code first) and record groups Requirements / Design / Testing / Reports / Handover. Centre: editor-style tab heading 'Confirmed requirements'. Under it, inside a <form>, a toolbar with a pill ('Approved' for the default sample project, otherwise 'Ready for review') and the text 'Editing working v1'. Then 12 numbered accordion sections (Executive Summary, Business Goals, Scope & Objectives, User Personas, Functional Requirements, Non-Functional Requirements, User Journeys, Data Requirements, Integrations, Success Metrics, Assumptions & Dependencies, Open Questions). Only #5 Functional Requirements is open. It shows 5 cards (REQ-01 Capture leads ... REQ-05 Record every decision), each with a title, an ID pill, an always-editable textarea labelled 'REQ-0n requirement', and the line 'Acceptance check: ...'. The other 11 sections are fixed hard-coded paragraphs. Below them: a 'Save requirements' submit button, then a blue note ('Approved for working v1.' or 'Awaiting your decision for working v1.') and the decision row. If not approved, the row shows a primary 'Approve requirements' plus 'Request changes'. If approved, the primary button shows the next task's label, which for the default sample project is 'Review monitoring proposal' and goes to step 38. 'Request changes' adds an inline 'Request changes' form with a 'Requested changes' textarea, 'Submit changes' and 'Cancel'. Right: a 360px AIAE Chat panel, open by default. It shows a 'Grounded:' chip bar with 📎 and 3 doc chips, then 12 seeded lifecycle messages covering intake, schema, architecture, build/tests, UAT handover and live telemetry. After those come 3 scripted Q&A pairs with fake user turns labelled 'You · Stage Review', ending in a 'Requirements' status card with a self-link plus 'Review document' / 'Request changes' / 'Approve' buttons. At the bottom: a composer with 'Attach Docs', 'No customer data or secrets' and Send, and the disclaimer 'Local scripted conversation...'.

**UI gaps**

- No read mode: the screen is permanently an edit form (requirements(true)). Reviewing and editing are mixed, so the decision feels like filling in a form rather than approving a document.
- There is no overview of what the AI produced: no gallery of AI-drafted documents (requirements, data dictionary, consent policy, journey map) as the PO requested.
- Requirements have no source citations. Nothing links REQ-02 to 'BRD v2.4 §2' or 'Discovery call 00:22:10', even though getDocInsights (L520-540) already holds that data.
- Requirements can't be added or removed, and title and acceptance check can't be edited. Only the 'detail' text can change (updateRecord L2279).
- 'Open Questions' is a static paragraph (L3964). There is no way to answer, assign or defer questions, and nothing asks them one at a time as the PO asked.
- There is no per-requirement review state (accepted / needs change), so the user can't tell what they have and haven't checked.
- There is no % complete or 'what's left before you can confirm' summary (meeting note: progress tracking).
- No market (Japan/India), channel or lead-flow-stage tags on requirements. 'Japan' and 'India' appear nowhere in the file.
- …and 5 more (see design/audit_and_domain.json)

**Messaging problems**

- The h1 'Confirmed requirements' appears before anything is confirmed. It contradicts the select label 'Approve Requirements or Request Changes' and the pill 'Ready for review'.
- 'Editing working v1' / 'Read only · Working v1' (L3966) is version jargon that means nothing to a business owner.
- 'Awaiting your decision for working v1.' / 'Approved for working v1.' (L3968): terse, and it says nothing about what approval unlocks.
- Section copy is generic and contradicts the uploaded docs. 'Which CRM is authoritative?' (L3964) appears while a Salesforce spec is attached. 'Targets remain to be agreed' (L3962) appears while the BRD sets >85% confidence and a 5-minute SLA. 'Proposed CRM and approved contact channels need endpoint and ownership confirmation' (L3961).
- 'Production integrations are reviewed separately from this local prototype.' (L3955) and 'CRM access and channel credentials are provided outside this demonstration' (L3963) are demo disclaimers placed inside the business document.
- Chat: 'Approval and change requests must be recorded explicitly; this conversation does not approve or deploy anything.' (L4023) sits directly above an Approve button in the same chat card.
- …and 4 more (see design/audit_and_domain.json)

**Broken or buggy**

- The default selected project is the fully approved, connected sample (state() L2242, reviewedSample L2348-2351). On this approval screen the user therefore sees 'Approved' and a primary CTA 'Review monitoring proposal' that jumps to step 38 (review() L3968 + nextTask L3938). The Approve button is never shown in the default demo.
- The toolbar relocation rule at L4888 lists step 10, but requirements(true) is wrapped in <form>, so body.querySelector(':scope>.j-artifact-toolbar') returns null. The rule is dead and the toolbar stays inline. '.j-requirements-toolbar' has no CSS.
- Screen 7's primary CTA 'Continue to Goals & Requirements' is jump(...,8) (L4195). Step 8 redirects to 7 (retiredSteps L3872), so the button reloads screen 7 and only the top-nav Next reaches this screen.
- In edit mode the 'Edit requirements' button is suppressed (L3966), and elsewhere it targets retired step 9 (redirects to 10). Leftover routing.
- Two approval surfaces: review() in the content and the reviewCard in chat (L3999, L4020). decisionCard/chatContext/nextCard/taskList (L3971-3987) are dead code that is never called, and the 'focus-decision' handler (L5019) has no emitter.
- Seeded chat messages use a 'time' key but chatMessage reads message.at (L4031), so no timestamps render. Raw markdown backticks and bullets show as literal text (pre-wrap escape).
- The chat artifact button 'Confirmed requirements' links to step 10 itself (L4017).
- The chat auto-scroll (L4907) jumps to the first scripted 'Stage Review' turn. The 12 lifecycle messages above it are about later stages (build, UAT, live telemetry) and contradict the current stage.
- …and 2 more (see design/audit_and_domain.json)

**Product-owner feedback that applies**

- Then a stage that shows what documents the AI has created on its own (requirements, data dictionary...)
- 'Confirm requirements' is understood but must be clearer
- Follow-up questions ONE BY ONE (Open Questions section is static)
- The current AI chat is cluttered and congested
- Project explorer should be COLLAPSED by default; chat/content centre stage
- Clean the messaging everywhere; proper professional UI
- …and 1 more (see design/audit_and_domain.json)

**New title and main button:** "Confirm your business requirements" → **Confirm requirements**

## Old screen 9 — Review Data Mapping (h1 'Data mapping')

**Verdict:** redesign · **Redesigned as:** S16 Where your lead data comes from; S17 How each field reaches the new system (visual mapping); S18 Your lead flow, end to end

**What it showed**

Same shell as screen 8: nav '9 / 30', phase 'Requirements and data', select '9. Review Data Mapping', activity bar, always-expanded Project explorer (record group 'Design' lists 'Database design' before 'Data mapping'), right 360px chat panel open. Centre: tab heading 'Data mapping', then a bordered table captioned 'Source to application mapping' with columns 'Source field | Target field | Rule'. It has exactly 4 rows, and every cell is a text input with its own visible label ('Source 1', 'Target 1', 'Rule 1'...): contact_id → lead.id → 'Unique identifier'; mobile → lead.phone → 'Normalize and deduplicate'; consent_status → consent.active → 'Block contact when false'; source → lead.source → 'Preserve campaign attribution'. Below: 'Save mapping' and 'Review database design' (goes to step 12). There is no approval control in the content. Chat: same 12 seeded lifecycle messages plus scripted Q&A ('Is the data design ready for review and approval?' / 'Which version and records are we reviewing?' → 'Data design: Ready for review. 4 mapping rows · Revision 1. These are local project records, not a production verification.'), ending in a 'Data design' card whose 'Data mapping — Source fields and consent rules' link goes to step 12, plus 'Review document', 'Request changes' and 'Approve' buttons.

**UI gaps**

- There's no concept of a data source: one implicit source, no system name, type, owner, market or connection status. The BRD itself lists multiple sources (Campaign landing pages, Web-to-Call forms, Partner portals, L337; Salesforce plus a regional customer database in the transcript, L360-370).
- It's a fixed 4-row grid. Rows can't be added or removed (updateRecord iterates existing item.mapping, L2284), and nothing handles one-to-many or many-to-one mappings.
- Not visual: no canvas, no connectors, no flow view showing where in the lead journey each field is used, all of which the PO explicitly asked for.
- No unmapped-field tray. 6 of the 10 fields in the uploaded Salesforce spec (full_name, email, consent_timestamp, channel_pref, product_interest, survey_life_event, intent_score_raw...) are silently ignored.
- Targets are free text and aren't validated against the schema on the next screen. consent.channel and lead.intent_score have no source, and nothing flags it.
- No data types, sample values (synthetic), required flag, PII flag, validation rule or AI confidence per mapping.
- No per-market rules: Japan (+81, APPI consent, LINE) vs India (+91, DPDP consent, WhatsApp) normalisation and consent differences.
- No conflict handling: two sources supplying the same target (e.g. consent from form and from CRM) or precedence rules (legacy INTAKE_STEPS 'conflict' L1266 covers this but is unused).
- …and 3 more (see design/audit_and_domain.json)

**Messaging problems**

- Caption 'Source to application mapping' and headers 'Source field / Target field / Rule' don't explain why mapping matters or what the user should check.
- 'Rule' values mix validation, behaviour and intent ('Unique identifier', 'Preserve campaign attribution'). They aren't rules a user can act on.
- Each cell repeats a label ('Source 1', 'Target 1', 'Rule 1') under the column headers, which is noise.
- Notice after save: 'Record saved. Updated details need review.' / 'No changes to save. Your approved work is preserved.' (L5117) is record jargon.
- Chat: 'These are local project records, not a production verification.' and 'Data design: Ready for review. 4 mapping rows · Revision 1.' (L4022) are dev/demo framing.
- Developer-style target names ('lead.phone', 'consent.active') with no business labels.

**Broken or buggy**

- The mapping data is disconnected from the inputs. Default source fields contact_id / mobile / consent_status / source (L2240) don't exist in the uploaded Salesforce_Lead_Intake_Payload_Spec.csv, whose fields are lead_id, full_name, email, phone_e164, consent_active, consent_timestamp, channel_pref, product_interest, survey_life_event, intent_score_raw (L384-394).
- The chat artifact 'Data mapping — Source fields and consent rules' navigates to step 12 (Database design), not 11 (L4017).
- The chat card offers 'Approve' for Data design on the mapping screen (reviewStage L4003), while the content has no approve and says to review the database design next. This is inconsistent.
- The explorer orders 'Database design' (12) above 'Data mapping' (11) and files both under 'Design' (L4832), while the phase label says 'Requirements and data'.
- The default sample project is already approved. Editing any cell and saving invalidates the connected version and bumps to working v2 with no warning (invalidate L2258-2263).
- The table forces td min-width:95px with inputs and labels inside. In the ~780px content column (L2394 layout 48+250, L2397 chat 360) rows wrap awkwardly. No list/card view exists for narrow widths.

**Product-owner feedback that applies**

- Data mapping is not proper: there can be multiple data sources and multiple mappings
- It should be a VISUAL interface where the user first defines data sources, connects them, sees mappings and the overall flow of the system
- Project explorer should be collapsed by default
- Clean the messaging; modern professional app
- Meeting: data discovery checklist before proceeding; source documents/inputs at left; step-by-step guidance; progress %

**New title and main button:** "Map your lead data" → **Continue to data model**

## Old screen 10 — Review Database Design (h1 'Database design') — the Data design approval gate

**Verdict:** merge · **Redesigned as:** S19 Check and approve the data design

**What it showed**

Same shell (nav '10 / 30', select '10. Review Database Design', explorer expanded, chat open). Centre: tab heading 'Database design'. An inline toolbar reads 'Entity relationship design · Working v1' with a 'Download SQL' button. Then three plain bordered boxes titled lead, consent and interaction (db icon), each listing monospace-ish column strings: lead = 'id UUID · primary key', 'phone TEXT · unique', 'source TEXT', 'intent_score INTEGER'; consent = id, lead_id FK, 'channel TEXT', 'active BOOLEAN'; interaction = id, lead_id FK, 'decision TEXT', 'created_at TIMESTAMP'. At 1000-1600px wide they stack in one column. A pale box holds two text spans: 'lead.id 1 → many consent.lead_id' and 'lead.id 1 → many interaction.lead_id'. A muted line follows: 'Each lead can have multiple consent and interaction records. Consent is recorded separately for each channel.' Then the note 'Approved for working v1.' (sample) or 'Awaiting your decision for working v1.' and the decision row: 'Approve data design' (or the next-task label, e.g. 'Review monitoring proposal') plus 'Request changes'. The chat repeats the Data design status card with its own Approve button.

**UI gaps**

- Not a visual ERD: boxes with no connectors, cardinality notation or keys highlighted. Relationships are prose spans.
- The schema is far thinner than the inputs: no email, full_name, product_interest, channel_pref, consent_timestamp, survey_life_event, advisor, handoff, campaign or nurture-sequence entities, and no market/country field.
- No link back to mapping: you can't see which source field feeds each column or which columns have no source.
- The data-protection decisions from retired step 13 ('Protection: Separate consent by channel; mask contact details in reports', L4205) are no longer shown. The approval gate has no privacy, retention or residency panel (Japan APPI / India DPDP data residency).
- No plain-English view for business approvers. The only export is SQL, aimed at developers.
- No readiness checklist before approval (requirements confirmed, mapping complete, no conflicts, protection reviewed).
- No change diff when a revision is requested, and no indication of what approval unlocks next.
- Responsive grid is inverted: 1 column at 1000-1600px (L2381), 2 columns below 1000px (L2665), 3 at ≥1600px (L2382).

**Messaging problems**

- 'Entity relationship design · Working v1' is a technical, versioned label that doesn't explain what to check.
- Column strings like 'id UUID · primary key', 'phone TEXT · unique' are database jargon with no business labels ('Lead ID', 'Mobile number (unique)').
- 'lead.id 1 → many consent.lead_id' expects the user to read cardinality notation.
- 'Awaiting your decision for working v1.' doesn't say approval will start architecture and prototype generation.
- The page title 'Database design' differs from the gate name used everywhere else ('Data design', 'Approve data design', nextTask 'Review data design').
- Chat: 'Is the data design ready for review and approval?' is a scripted fake user turn.

**Broken or buggy**

- Schema contradicts the seeded chat and docs. The Data Architect message (L421) promises consent.recorded_at, channel ENUM, interaction.advisor_id and phone E.164; schema() and the SQL export (L4069, L5008) have channel TEXT, no recorded_at and no advisor_id.
- The content Approve button is enabled even when requirements aren't approved, because review() only disables for 'uat' (L3968). Clicking throws 'Approve the requirements first.' The chat card's Approve is disabled for the same state, which is inconsistent.
- For the default sample project the gate shows 'Approved for working v1.' and a primary 'Review monitoring proposal' (nextTask L3938) that jumps to monitoring.
- The toolbar is not moved to the heading (L4888 includes 10/14/16/32 and 15/17/18 but not 12), so it renders as a loose line above the entities.
- '.j-schema-links code' is styled (L2569) but the markup uses <b>, so the styling never applies.
- Retired step 13 redirect drops its review table, so nextTask's 'Review data design' (L3923 → 13 → 12) lands on a screen titled 'Database design'.
- Requesting changes runs invalidate(item,'data') and clears design, plan and build, but no revised schema is ever produced. The reply says nothing was rewritten (L4931).

**Product-owner feedback that applies**

- It should look like a modern, professional app
- Clean the messaging everywhere
- Data mapping should show the overall flow of the system (ERD must connect to mapping)
- Avoid screens too busy / give clear step-by-step guidance (Meeting notes)
- Confirm requirements must be clearer → same clarity applies to the data design gate

**New title and main button:** "Review and approve your data model" → **Approve data design**

## Old screen 11 — Create Architecture and Prototype Together

**Verdict:** redesign · **Redesigned as:** S20 Design your system

**What it showed**

Shell, top to bottom: (1) A sticky presentation bar sits ABOVE the app header (moved there by root.prepend at line 4843): Previous, Next, '11 / 30', phase label 'Design and planning', a screen <select> showing '11. Create Architecture and Prototype Together', and a thin segmented progress bar. (2) App header: MetLife logo with 'Lead Nurturing AIAE / MetLife', an 'AIAE Chat' button with a green pulsing dot and an 'ACTIVE' pill, and a sign-out icon. (3) Activity rail with Explorer, Source control and Monitor icons. (4) A 268px Project explorer that is always expanded above 900px wide. It has 'Code | Project records' tabs (Code first), the project name 'Reviewed Lead Nurturing Pilot', and five record groups, all open: Requirements, Design (Delivery plan, Architecture design, Database design, Data mapping, HTML prototype), Testing, Reports, Handover. Nothing is highlighted because step 14 has no record. (5) Main column: h1 'Confirmed requirements' (it does not match the screen name). The subtitle is empty and the eyebrow is hidden by CSS line 2376. The heading's right side holds a pill ('Approved' for the default sample), 'Read only · Working v1' and an 'Edit requirements' button. Below that are 12 numbered accordions: Executive Summary (open), Business Goals, Scope & Objectives, User Personas, Functional Requirements (REQ-01..05), Non-Functional, User Journeys, Data Requirements (with a 'Review data mapping' jump), Integrations, Success Metrics, Assumptions & Dependencies, Open Questions. At the very bottom is one primary button: 'Regenerate design drafts' (default sample, design already approved) or 'Generate architecture and prototype' (new project). (6) 380px AIAE Chat panel, open, containing: a 📎 'Grounded:' bar of document chips; a user message listing the attached documents with inspect and remove buttons; 12 seeded lifecycle messages (intake, data architect, solutions architect, QA, release manager, monitoring watchdog); then 6 scripted Q&A bubbles ('You · Stage Review' / 'AIAE Stage Orchestrator'), ending in an 'Architecture & prototype' card with status, two artifact links (Architecture design → 15, Application prototype → 16) and up to 5 buttons.

**UI gaps**

- The screen never shows the two agents working in parallel. A ready-made two-card UI with progress bars exists (parallelCards, line 4070) but is not used. The main area just repeats the 12-section requirements document already approved on screen 8.
- There is no input summary: approved requirements count, data sources and entities, market (Japan or India), channels, products and segments are not shown as the basis for design.
- No loading state in the main area. While a run is going, the only progress appears inside a chat bubble (line 4013 text plus a progress element in the review card). The run takes about 1 second (3 × 320ms, line 5001), so 'generation' is not believable.
- No prerequisite checklist. When requirements or data design are not approved the button stays enabled and just fails with an error notice.
- The primary CTA sits under 12 accordions, below the fold on a 768px-tall laptop.
- No result state. After the run the user stays on the requirements document and only a status notice changes. There are no thumbnails or 'Open architecture' / 'Open prototype' cards in the main area.
- No stage-level progress (for example 'Design · 0 of 3 complete'), which the meeting notes ask for.
- The explorer is permanently expanded and lists records that do not exist yet (Delivery plan, Test scenarios, Handover), which adds noise.
- …and 1 more (see design/audit_and_domain.json)

**Messaging problems**

- The h1 says 'Confirmed requirements' while the nav and select say 'Create Architecture and Prototype Together'. The user cannot tell which screen they are on.
- The CTA 'Regenerate design drafts' uses developer wording and does not warn that it creates a new version and clears approvals.
- 'Read only · Working v1' and 'Edit requirements' are versioning jargon. 'Edit requirements' sends the user back to the requirements gate (retired step 9 redirects to step 10).
- Chat: 'Architecture and prototype drafts have not been generated for this revision. Approved requirements and data design are needed before generation.' This is passive and full of words like 'revision'.
- Chat during a run: 'Local architecture and prototype run is in progress (58%). Completion and results will be recorded here.' Calling it 'Local … run' confuses business users.
- Scripted fake user question: 'Where are we with the architecture and prototype? What should I review?' It is labelled 'You · Stage Review' even though the user never typed it.
- …and 2 more (see design/audit_and_domain.json)

**Broken or buggy**

- Title mismatch: draw() line 4876 hard-codes artifactTitles[14]='Confirmed requirements'.
- Dead code: chatContext (3973-3986), agents (4071) and parallelCards (4070) are never called. The parallel-agents concept that defines this screen is never rendered.
- Destructive action with no confirmation. On the default selected project ('Reviewed Lead Nurturing Pilot', fully approved and connected), the primary 'Regenerate design drafts' calls run('design') → invalidate(item,'design') (2255-2266). That deletes the design, plan, deploy and UAT approvals, evidence, the UAT deployment and the handoff, and moves the project to working v2.
- The generate button is only disabled while busy (line 4206), not when prerequisites are missing. Clicking it throws 'Approve data design first.' (2303) as an error notice.
- 'Edit requirements' targets retired step 9, and move() redirects to step 10 (3872/4916), so the user leaves the design stage.
- Chat shows seeded future events (UAT approved, handover package, live telemetry; lines 448-471) while the project is supposedly at design. The timeline is inconsistent.
- Seeded messages have no timestamps: they store `time` but chatMessage is passed `message.at` (line 4031).
- The toolbar moved into the heading (4888) also tries to remove '.j-working-version', which does not exist (only dead CSS at 3607-3608, 3842-3843).

**Product-owner feedback that applies**

- Look like a modern, professional app and be understandable for onboarding
- Show intuitively what the AI is doing, step by step
- The AI chat is cluttered and congested; follow-ups should come one at a time
- Project explorer should be collapsed by default
- Clean the messaging everywhere
- Meeting: progress tracking with % complete; step-by-step guidance; avoid screens overloaded with delivery information

**New title and main button:** "Design your lead nurturing system" → **Start design agents**

## Old screen 12 — View the Architecture Diagram

**Verdict:** redesign · **Redesigned as:** S21 System architecture

**What it showed**

Shell is the same as screen 11: sticky presentation bar ('12 / 30', select '12. View the Architecture Diagram'), app header with the AIAE Chat ACTIVE pill, activity rail, expanded Project explorer with 'Architecture design' highlighted, and the AIAE Chat panel open (same clutter as screen 11). Main column: h1 'Architecture design' with an empty subtitle. Next is a control row (.j-artifact-controls) holding 6 tabs at 10px text with transparent background and borders: 'System architecture | Components | Data flow | Integrations | Infra & security | Deployment'. Beside or below it is a toolbar with a pill ('Ready for review', or 'Reference design' when not generated), 'Download' and 'Fullscreen'. Then a bordered figure with an SVG diagram in 4 layers: 'User Interface (Client Layer)' (Web App React + Vite, AIAE Chat LLM assistant, Admin Portal Project & agent management, Stakeholders Sales, marketing); 'API & Orchestration Layer' (FastAPI, Planning Agent, Agent Orchestrator, Background Workers); three groups (AI/ML Services: Azure OpenAI, Embeddings, Scoring Model; Data Layer: PostgreSQL, pgvector, Redis; External Integrations: Salesforce, SendGrid, Other APIs); 'Infrastructure (Azure)' with 6 tiles. Footer text: 'Channel consent · human approval · project isolation · versioned decision history'. Caption: 'Proposed design · Working v1. Integration choices remain subject to project approval.' The other tabs replace the SVG with plain tables (Component responsibilities, Lead data flow 1-5, Proposed integrations, Infrastructure and security, Deployment path). Bottom: a secondary (non-primary) 'Try prototype' button.

**UI gaps**

- The tabs do not look like tabs. In .j-artifact-controls they shrink to 10px text with 7px 8px padding (3635), transparent background and border (2746), #3a567b text, inside a pale #f6f9fe strip with a #dce7f4 border. The active state (#e2eeff fill) is barely different from the strip, so the row reads as faint small text.
- The tabs get clipped with no cue. The 6 buttons are flex:1 0 auto with white-space:nowrap inside an overflow-x:auto nav (2745-2746), and the wrapper gives them flex:1 1 360px; min-width:0 (3633). Content width is roughly viewport − rail/explorer (324px) − chat (380px) − 48px padding: about 528px at 1280 and about 476px at 1100. Six tabs need about 525px, so 'Infra & security' and 'Deployment' slide behind a thin hidden scrollbar (scrollbar-width:thin) with no chevrons or fade.
- The tabs and toolbar are not sticky. The sticky presentation bar (2374, z-index 30, about 64-72px) covers them as soon as the user scrolls into the 370-600px-tall diagram, so switching views means scrolling back up. Three stacked top bars (presentation bar, app header, 96px editor heading) push the tabs about 240px down to begin with.
- The diagram is illegible at normal widths. The 940-unit viewBox scales to about 500-660px (factor 0.53-0.70), so 10-11px SVG labels render at about 5-8px. There is no zoom, pan or fit control.
- No node interaction: clicking a component shows no details, no trace to requirements (REQ-01..05), and no way to comment on a node.
- The diagram does not show the lead journey (capture → consent → score → nurture → advisor handoff) as its backbone. It is a generic layered cloud diagram.
- No market or channel specificity: no Japan or India region, no data-residency notes (APPI / DPDP), no LINE or WhatsApp. Only SendGrid email and 'Other APIs'.
- No empty state: when the design has not been generated, the full diagram still renders, labelled 'Reference design'.
- …and 2 more (see design/audit_and_domain.json)

**Messaging problems**

- Tab names mix engineering jargon with unclear scope: 'Infra & security', 'Components', 'Deployment'.
- The pill says 'Reference design' when the design is not generated. It is unclear whether the user is looking at the AI's output or a template.
- Caption 'Proposed design · Working v1. Integration choices remain subject to project approval.' is legalistic and repeats version jargon.
- The diagram mixes the AIAE delivery platform into the product architecture: 'AIAE Chat – LLM assistant', 'Admin Portal – Project & agent management', 'Planning Agent – Architecture & prototype', 'Agent Orchestrator – Task execution & routing'. The reviewer cannot tell whether this is the lead nurturing app or the AIAE platform.
- 'Stakeholders – Sales, marketing' is drawn as a client application node.
- Components table: 'Agent orchestrator – Coordinate approved workflow tasks – Human approval before each delivery gate'. This describes AIAE delivery, not the product.
- …and 3 more (see design/audit_and_domain.json)

**Broken or buggy**

- Why the tabs 'are not visible': (a) shrunk to 10px, low-affordance styling in .j-artifact-controls (3635 overriding 2746); (b) horizontal clipping of nowrap tabs below about 1200px viewport width with the chat open (2745/3633, layout widths 3579/3599/3805/3806); (c) not sticky, so they scroll under the sticky .j-nav (2374); (d) the controls are re-parented by DOM surgery in draw() (4889) after render, so their position depends on the toolbar being a direct child, which is fragile.
- The chat panel is sticky at top:0 (2594) with height calc(100dvh − 78px) (3648) but no offset for the sticky presentation bar. On scroll the 'AIAE Chat' heading and its New/History/Expand/Close tools slide under the bar.
- Download and Fullscreen always use architectureSvg(), whatever tab is selected (download: 5008; dialog: 4905). On 'Components', Fullscreen still shows the system diagram.
- architectureTab (3876) is shared by steps 15, 17 and 18. If the user leaves it on 'Deployment', the approval screen (17) and the plan screen (18) open on the deployment table instead of the diagram.
- SVG text likely overflows: 'Async jobs, ETL, notifications' at 11px starts at x+58 inside a 213-unit card (4060) and runs about 10 units past the card edge.
- .j-workbench>.j-content has overflow:hidden (2535), so any focus ring or shadow on the tabs is clipped at the column edge.
- The subtitle element is emptied (4885) and the eyebrow hidden (2376), so the heading area is 96px of mostly empty space.

**Product-owner feedback that applies**

- Architecture diagram screen is broken: tabs on top are not visible and the screen is unclear; needs cleanup
- Look like a modern, professional app
- Clean the messaging everywhere
- Project explorer collapsed by default; chat decluttered
- Platform only builds lead nurturing systems, so show market (Japan/India), channels and flow
- Meeting: avoid screens too busy with delivery information

**New title and main button:** "System architecture" → **Continue to prototype**

## Old screen 13 — Try the Interactive Prototype

**Verdict:** redesign · **Redesigned as:** S22 Clickable prototype

**What it showed**

Shell is the same as screen 11 ('13 / 30', select '13. Try the Interactive Prototype'), with the explorer expanded ('HTML prototype' highlighted) and the AIAE Chat open with the same seeded and scripted messages. Main column: h1 'Prototype design'. On the right of the heading (moved there by draw()) are the pill 'Design preview', a toggle button reading 'Desktop view' (eye icon) and 'Fullscreen'. Below that is a category tab strip 'All screens (12) | Authentication (2) | Dashboard (2) | Lead management (4) | Agent workspace (2) | Reports (2)'. Then a horizontally scrolling strip of 12 thumbnails (116px each, generic SVG miniatures) labelled '1 · Landing page', '2 · Login / Sign in', '3 · Dashboard overview', '4 · Lead management', '5 · Lead details', '6 · AI agent chat', '7 · Lead intake', '8 · Intent review', '9 · Advisor handoff', '10 · Analytics', '11 · Delivery report', '12 · Activity report'. Then the prototype frame: a header with the project name 'Reviewed Lead Nurturing Pilot' and pill 'Local preview', the screen body, and a footer 'Previous screen | 1 / 12 | Next screen'. The default 'Landing page' screen is a SaaS-style marketing hero: MetLife brand; nav Product / Solutions / Resources; 'Sign in' and 'Get started'; pill 'AI-Powered Lead Nurturing'; 'Turn Leads into Lifetime Customers'; 'Watch demo'; a hero card 'Qualified leads 542 ↑ 24%'; three leads (Priya Sharma – Term insurance, Rahul Mehta – Health insurance, Ananya Singh – Investment plans); an 'AI Agents' card (Capture, Nurture, Engage, Convert); four benefit chips. Other screens: an email sign-in ('Work email', 'Continue to workspace'); a dashboard with 240 / 186 / 42 stats; a leads table with 'Synthetic lead A/B/C'; a lead intake form (Name, Phone, Interest Protection/Savings/Retirement, one consent checkbox); intent review (score 82/100); advisor handoff with 'Approve handoff' / 'Keep in nurture'; analytics bars; a 'Delivery report' of AIAE records; an 'Activity report' of the project audit log.

**UI gaps**

- Four overlapping navigation systems compete: category tabs, the thumbnail strip, Previous/Next pagination, and buttons inside the prototype. The actual prototype frame starts about 400px down the page (presentation bar + header + 96px heading + tabs + about 110px thumbnails).
- The controls are split. The device toggle and Fullscreen sit in the page heading (4888) while the category tabs and gallery stay in the body. There is no single prototype toolbar.
- No guided walkthrough or 'play the journey' mode that shows capture → consent → score → nurture → advisor handoff end to end.
- The core nurture step is missing: no nurture sequence or cadence screen, no channel selection, no quiet hours, no per-channel consent preferences (LINE, email, SMS / WhatsApp).
- No market switch (Japan vs India), no Japanese localisation, no currency or phone-format variation.
- No comment or feedback pins on screens to feed the design approval.
- No persona grouping (customer-facing vs advisor vs manager screens). The categories are technical (Authentication, Reports).
- No empty or generating state. The prototype renders even when the design has not been generated.
- …and 2 more (see design/audit_and_domain.json)

**Messaging problems**

- Landing hero 'Turn Leads into Lifetime Customers' / 'AI-powered lead nurturing platform to acquire, engage and convert potential customers at scale.' and nav 'Product / Solutions / Resources', 'Watch demo' are generic SaaS marketing. That is wrong for a MetLife consumer campaign page or an advisor tool.
- Sign-in 'Welcome back' / 'Sign in to the synthetic lead workspace.' / 'Work email' / 'Continue to workspace' is an email form, which conflicts with the MetLife SSO requirement.
- 'Synthetic lead A', 'Synthetic lead B', 'Synthetic lead C', 'Synthetic campaign · Today': the word 'synthetic' everywhere breaks realism.
- 'Delivery report – Current working version · v1' and 'Activity report – Project decisions and delivery history.' are AIAE delivery records placed inside the product prototype.
- Header pill 'Local preview' and toolbar pill 'Design preview' are two labels for the same thing.
- The h1 'Prototype design' differs from the nav title 'Try the Interactive Prototype'.
- …and 3 more (see design/audit_and_domain.json)

**Broken or buggy**

- preview-next / preview-prev reset previewCategory to 'all' (5067). Filtering to 'Lead management' and pressing Next silently jumps back to All screens.
- Pagination always walks all 12 screens, ignoring the active category filter.
- The device toggle uses aria-pressed=mobile but its label reads 'Desktop view' when on desktop (4115), so the state and the action are ambiguous.
- Fullscreen clones root.querySelector('.j-preview').outerHTML into a dialog (4905). It is a static clone, so the gallery and categories are lost.
- The phone regex /^\d{10}$/ (5120) rejects valid Japanese numbers (11 digits such as 090-xxxx-xxxx), even though Japan is the POC market.
- 'Download evidence' is shown disabled inside the prototype's Delivery report (4108). It is a platform action that does not belong in the product demo.
- The prototype header shows the platform project name ('Reviewed Lead Nurturing Pilot'), not the product name a user would see.
- The consent model is a single checkbox 'Consent to follow-up contact' (4111). REQ-02 requires consent per channel.

**Product-owner feedback that applies**

- Look like a modern, professional app
- Sign-in must clearly be MetLife enterprise SSO (applies to the generated app's advisor sign-in too)
- Platform only creates lead nurturing systems: show market (Japan/India), channels, products, segments and the flow capture → consent → score → nurture → advisor handoff
- Clean the messaging everywhere
- Meeting: sandbox prototyping workflow (access & modify sandbox → finalize); avoid screens too busy

**New title and main button:** "Clickable prototype" → **Continue to design review**

## Old screen 14 — Approve Both or Request Changes

**Verdict:** redesign · **Redesigned as:** S23 Review and approve the design

**What it showed**

Shell is the same as screen 11 ('14 / 30', select '14. Approve Both or Request Changes'), with the explorer expanded and nothing highlighted. Main column: h1 'Architecture design' (identical to screen 12) with an empty subtitle. Then the same architecture tab row and toolbar ('System architecture | Components | …', pill, Download, Fullscreen) and the same SVG diagram and caption as screen 12. Then a secondary 'Preview prototype' button. Then a note: 'Awaiting your decision for working v1.' (or 'Approved for working v1.'). Then the decision row: primary 'Approve architecture and prototype' and secondary 'Request changes'. For the default sample (already approved), the primary button becomes a jump labelled with the next outstanding task, 'Review monitoring proposal'. 'Request changes' adds a form below: h2 'Request changes', textarea 'Requested changes', 'Submit changes' and 'Cancel'. The chat panel repeats the decision. Its stage card says 'The architecture and prototype record is ready for your review. Check the document, then approve it or describe the changes you need.' and offers 'Review architecture', 'Try prototype', 'Review document', 'Request changes' and 'Approve'.

**UI gaps**

- It is not a review summary; it re-renders the full architecture viewer. The prototype, half of 'Approve Both', is only a link.
- No requirements coverage view (REQ-01..05 × architecture component × prototype screen).
- No summary of key decisions, risks or open questions, and no list of comments collected on screens 12-13.
- No approver identity or role (business owner / engineering reviewer / compliance), no approval comment, no record of who approved and when.
- Two stacked action rows ('Preview prototype', then Approve / Request changes) plus a duplicate decision card in the chat give two places to approve.
- The change request is a single free-text box: no target (architecture / prototype / both), no priority, and pinned comments are not attached.
- No downstream-impact explanation before approving or requesting changes (what gets unlocked or cleared).
- No visible approved state beyond a one-line grey note; no success banner or timeline.
- …and 1 more (see design/audit_and_domain.json)

**Messaging problems**

- The h1 'Architecture design' contradicts the screen name 'Approve Both or Request Changes'.
- 'Awaiting your decision for working v1.' / 'Approved for working v1.' is version jargon with no human name or date.
- After approval the primary CTA reads 'Review monitoring proposal', which has nothing to do with design approval and confuses the flow.
- 'Approve architecture and prototype' is long, and it is unclear that it unlocks the implementation plan.
- Chat: 'The architecture and prototype review is approved for revision 1. You can review the record or request a revision.' ('record', 'revision').
- Post-request reply: 'Your change request is recorded. The affected approvals and downstream evidence are cleared. … No document or source code was rewritten by this request.' This is defensive, system-centric wording.
- …and 1 more (see design/audit_and_domain.json)

**Broken or buggy**

- review() only disables Approve for the 'uat' key (3968). For 'design' the button is enabled even when designReady is false or data is unapproved, and clicking throws the error from model.approve (2296).
- For the default 'Reviewed Lead Nurturing Pilot' (approved and live with a pending proposal), the primary CTA on the design gate becomes jump('Review monitoring proposal', 38) via nextTask (3938), which teleports the user to monitoring.
- architectureTab is shared with step 15 (3876). The gate can open on a table view such as 'Deployment' instead of the diagram.
- The same tab clipping, 10px tab text, sticky-bar overlap and chat sticky-offset bugs as screen 12 (2745-2746, 3633-3635, 2374, 2594).
- Download and Fullscreen act on the SVG only, even on the approval screen (4905, 5008).
- The duplicate approve paths (main content and chat stage card, 3999) can diverge visually: one shows Approve while the other shows the next-task jump.

**Product-owner feedback that applies**

- Look like a modern, professional app
- Confirmation and approval steps must be clearer (same concern raised for confirm requirements)
- Clean the messaging everywhere
- AI chat cluttered: remove duplicate decision controls
- Meeting: step-by-step guidance with progress %; avoid busy delivery screens

**New title and main button:** "Review and approve the design" → **Approve design v1**

## Old screen 15 — Create Implementation Plan and Test Scenarios (h1 shows 'Architecture design')

**Verdict:** merge · **Redesigned as:** S24 Create the build plan

**What it showed**

Shell: header (brand 'Lead Nurturing AIAE / MetLife', 'AIAE Chat' toggle with pulse dot and 'Active' pill, sign-out); nav strip (Previous, '15 / 30', phase 'Design and planning', screen <select> showing '15. Create Implementation Plan and Test Scenarios Together', Next, thin step-position progress stripe); VS Code-style activity rail (Explorer / Source control / Monitor icons); collapsed project explorer (Projects, Monitor, explorer toggle, Code tab placed BEFORE Project records tab per 4865); breadcrumb 'Projects > [project] > Design and planning'. Main column: h1 'Architecture design' with no subtitle; a cramped 10px control row with 6 architecture tabs (System architecture, Components, Data flow, Integrations, Infra & security, Deployment) plus a pill ('Ready for review'/'Reference design') and Download / Fullscreen buttons; then the full 940x698 architecture SVG (Azure OpenAI, PostgreSQL, Salesforce, SendGrid, Azure infra) with caption 'Proposed design · Working v1. Integration choices remain subject to project approval.'; the only plan-related element is a single primary button BELOW the diagram: 'Generate plan and scenarios' (or 'Regenerate plan and scenarios' when planReady). Right: ~380px chat panel with 'Grounded:' document chips (📎 emoji), 10 seeded full-lifecycle messages (BRD ingest, schema, architecture, sandbox tests passed, UAT approved, handover, live telemetry), then 6 scripted turns ('You · Stage Review' asking 'Can I review and approve the implementation plan and test scenarios?' etc.) ending in a status card 'Implementation plan & tests' with links to step 19 and 20 and either Generate or Approve/Request changes buttons. While running, the only progress UI is in the chat card (24% -> 58% -> 86%); after completion the user stays on the architecture diagram with a notice 'Local planning run completed. Check the implementation plan against the test scenarios, then approve or request changes.' and no link to the plan.

**UI gaps**

- Main canvas re-renders the architecture diagram (already shown on screens 11, 12, 14) instead of anything about planning; the screen's purpose is invisible.
- Primary CTA sits below a ~700px-tall SVG - below the fold on most laptops.
- No summary of the inputs the agents will use (approved requirements v#, data mapping, architecture, prototype) or of what will be produced.
- No in-canvas generation/progress state; parallelCards('plan') (4070) - two agent cards with progress bars - exists but is never called (dead code, also agents() 4071).
- No done state / auto-navigation: after generation the user is left on the diagram and must find 'Next'.
- Destructive 'Regenerate plan and scenarios' is the primary button for an already-approved project; model.run 'plan' calls invalidate(item,'plan') (2255-2268) clearing build, test results, evidence, UAT and handoff (and bumping to v2 when live) with no confirmation or impact warning.
- Chat panel holds the real status and a second Generate/Approve button - action split across two regions.
- 6 architecture tabs at 10px (3635) compete with the toolbar in one flex row; on narrow widths they scroll horizontally (overflow-x:auto 2745) so most tabs are hidden - the same 'tabs not visible' problem the product owner flagged for the architecture screen.

**Messaging problems**

- h1 'Architecture design' contradicts the screen name 'Create Implementation Plan and Test Scenarios Together' in the selector.
- 'Generate plan and scenarios' - 'plan' and 'scenarios' are undefined for a business user; no explanation of what a test scenario is or why it matters (proving consent/contact rules).
- Chat: 'The implementation plan and test scenarios have not been generated. Once the design is approved, I can prepare both for review.' - passive, repeats status without telling the user what they'll get.
- Chat busy text 'Local plan and scenario run is in progress (24%). Completion and results will be recorded here.' - 'Local ... run' is demo jargon.
- Caption 'Proposed design · Working v1. Integration choices remain subject to project approval.' - irrelevant at this step.
- Scripted fake user turns labelled 'You · Stage Review' put words in the user's mouth.

**Broken or buggy**

- Title mismatch: artifactTitles[18]='Architecture design' (4876) vs select/document.title 'Create Implementation Plan and Test Scenarios Together'.
- Chat status card links 'Test scenarios' to step 20, which is retired and silently redirects to step 21 (retiredSteps 3872).
- Seeded chat messages (399-472) describe UAT approval, handover and live telemetry - future events - while the user is still planning; inconsistent state.
- Seeded messages use a `time` field but chatMessage()/chat() read `message.at` (4031) so no timestamps render.
- Seeded chat claims tests T01-T05 'Contact Permission ... Access Boundary' (445) which do not match the scenarios the plan will generate (REQ-01..05 'Lead capture and duplicate check' etc., 2231-2235).
- Regenerate on the default 'Reviewed Lead Nurturing Pilot' sample wipes all downstream approvals with one click (no confirm).

**Product-owner feedback that applies**

- 'Should look like a modern, professional app' - currently a diagram dump with an orphan button.
- 'Architecture diagram screen is broken - tabs on top not visible' - same diagram()/tabs reused here.
- 'Core features & deliverables (plan) messaging unclear' - this is the entry to the plan and it never explains the plan.
- 'AI chat cluttered and congested' - 10 seeded + 6 scripted messages here.
- Meeting: 'progress tracking with % complete' and 'step-by-step guidance screens'.

**New title and main button:** "Generate your build plan" → **Generate build plan & tests**

## Old screen 16 — Review the Implementation Plan

**Verdict:** redesign · **Redesigned as:** S25 Build plan

**What it showed**

Same shell as screen 15 (header, nav '16 / 30', phase 'Design and planning', collapsed explorer, breadcrumb, chat panel open ~380px). Main: h1 'Implementation plan', then a 6-button tab strip: Overview | Phases (5) | Work Breakdown | Dependencies | Team & Owners | Deliverables. Default 'Overview' tab stacks THREE sections: (1) 'Phase Overview - High-level plan for implementation with key objectives and deliverables.' with 5 equal cards in a 5-column grid (Setup & Infra; Core Features; AI/ML Integration; Testing & UAT; Deployment), each with 3 bullets prefixed by green CHECK icons (e.g. 'Environment setup', 'Repository & CI/CD', 'Core infrastructure'; 'Intent scoring', 'AI service contracts', 'Personalization logic') and a status pill 'Not started'/'In progress'/'Completed'; (2) a 2:1 grid with 'Detailed Tasks - Implementation work traced to the approved requirements.' table (# 2.1-2.5, Task = requirement title + REQ id, Description = requirement text verbatim, Owner Frontend/Backend/AI/ML/Backend/Platform, Status) and 'Key Deliverables - Major outputs for this delivery.' list (API Documentation, Database Scripts, UI Screens, Integration Code, Unit Test Cases, Deployment Guide, User Manual, UAT Test Scripts, each with a status pill). Fonts are 9-11px. Other tabs: Phases = section 1 only; Work Breakdown = table only; Dependencies = gate table ('Approved requirements and data -> Architecture and prototype -> Business owner' ...); Team & Owners = requirement/team/responsibility table; Deliverables = list + 'Delivery records' table with Open links to steps 15, 16, 20, 29, 36. Footer actions: primary 'Approve plan & test scenarios' (actually a navigation jump to step 21) and 'Download plan'. Chat repeats status ('The implementation plan and test scenarios record is ready for your review...') with its own Approve button.

**UI gaps**

- Overview tab duplicates the Phases, Work Breakdown and Deliverables tabs - 6 tabs where 3 views would do; heavy, 'too busy with delivery information' (meeting note).
- The plan doubles as a live lifecycle tracker: phase/task/deliverable pills derive from built/uatDeployed/live (4074-4087), so a fresh project shows everything 'Not started' and the default sample shows everything 'Completed' - neither is a plan.
- Every phase bullet carries a green check icon regardless of state (4082) - reads as 'done'.
- Tasks = requirements 1:1 (4084): no real breakdown, no estimate, no sequencing, no dependency between tasks, uniform status for all rows; all numbered '2.x' even AI/ML and Platform work.
- Key Deliverables are generic SDLC artefacts, not lead-nurturing outcomes (no consent rules engine, scoring config, nurture cadence templates, advisor handoff queue, campaign dashboard).
- No timeline/duration, no human-vs-agent ownership, no 'what we need from you' (CRM sandbox access, SMS/LINE/WhatsApp gateway, consent registry owner).
- Test scenarios are not visible on this screen at all, yet the CTA says 'Approve plan & test scenarios'.
- No market (Japan/India), channel or product context anywhere in the plan.
- …and 2 more (see design/audit_and_domain.json)

**Messaging problems**

- 'Phase Overview' / 'High-level plan for implementation with key objectives and deliverables.' - no objectives are actually shown.
- 'Detailed Tasks' / 'Implementation work traced to the approved requirements.' - the 'tasks' are just the requirements restated (e.g. 'Capture the lead source and contact details; reject duplicate phone numbers.').
- 'Key Deliverables' / 'Major outputs for this delivery.' - generic; 'User Manual', 'Deployment Guide' feel out of place pre-build.
- Phase names 'Setup & Infra', 'Core Features', 'AI/ML Integration' are engineering jargon; 'Personalization logic' is not in any requirement.
- Tab labels 'Work Breakdown', 'Team & Owners', 'Phases (5)' - jargon/duplicated.
- Primary CTA 'Approve plan & test scenarios' only navigates to step 21 - mislabelled.
- …and 2 more (see design/audit_and_domain.json)

**Broken or buggy**

- Deliverables tab 'Operations handover' -> jump('Open',36) (4091); step 36 is retired -> redirects to step 38 Monitoring (3872). 'Test case scenarios' -> step 20 -> silently lands on 21.
- Plan status pills reflect downstream lifecycle state, so the sample project's 'plan' shows Testing & UAT and Deployment 'Completed' (4079-4080).
- 'Download plan' (5008) exports only a 5-row JSON of requirement/task/test - not the plan shown.
- Explorer records list files 'Delivery plan' under the 'Design' group (4832); no 'Planning' group.
- Scripted user turns in chat ('You · Stage Review') and future-dated seeded messages (399-472) contradict the current stage.

**Product-owner feedback that applies**

- 'Same for core features & deliverables (plan) - messaging is unclear and confusing' (primary).
- 'Modern, professional app' / 'clean the messaging everywhere'.
- Meeting: 'avoid screens too busy with delivery information', 'progress tracking with % complete', 'segment content for first-time vs repeat users'.
- 'Platform only creates lead nurturing systems' - plan should be in lead-nurturing terms (capture -> consent -> score -> nurture -> advisor handoff) with market tags.

**New title and main button:** "Build plan" → **Review test scenarios**

## Old screen 17 — Approve the Plan and Test Scenarios

**Verdict:** redesign · **Redesigned as:** S26 Approve the plan and tests

**What it showed**

Same shell (nav '17 / 30', 'Design and planning', chat open). Main: h1 'Plan & scenario review'; the ENTIRE plan() again with its 6 tabs and Overview content (5 phase cards, tasks table, deliverables list); then a table captioned 'Requirement coverage' with columns Requirement | Scenario | Expected result (5 rows, e.g. 'REQ-01 | Lead capture and duplicate check | Capture the lead source and contact details; reject duplicate phone numbers.'); then a note 'Awaiting your decision for working v1.' (or 'Approved for working v1.'); then primary 'Approve plan and test scenarios' + 'Request changes'; when approved the primary turns into a jump to the next task (e.g. 'Set up sandbox'). Clicking Request changes reveals an inline form at the very bottom ('Request changes', textarea 'Requested changes', 'Submit changes' / 'Cancel'). Chat panel repeats status and offers its own 'Review document' / 'Request changes' / 'Approve' buttons.

**UI gaps**

- Re-renders the full plan (identical to screen 16) - the decision buttons end up far below the fold; no sticky decision bar.
- Test scenarios get a 3-column table only; screen 20 'Review Test Scenarios Against Requirements' is retired, so scenarios never get a proper review surface.
- Only one scenario per requirement (5 total); no negative/edge cases, no test data, no steps, no type (functional/compliance), no market or channel tags.
- No coverage indicator (requirements x scenarios), no filter, no per-scenario comment.
- No 'what you are approving / what happens next' summary; no approver identity, role or sign-off checklist.
- Request-changes form appears at the bottom of a long page, detached from the item being questioned; no per-scenario or per-task comments.
- Approval available in two places (content + chat card) with different wording.
- No approved/locked visual state beyond a one-line note.

**Messaging problems**

- h1 'Plan & scenario review' vs selector 'Approve the Plan and Test Scenarios'.
- Table caption 'Requirement coverage' with column 'Expected result' that just repeats the requirement text (scenarios() 4094 maps entry.detail) - not an expected outcome.
- 'Awaiting your decision for working v1.' - 'working v1' is internal versioning jargon.
- Approve button label 'Approve plan and test scenarios' gives no consequence (sandbox gets prepared, build can start).
- Error on premature approval: 'Approve both designs and generate the plan first.' (2296) - 'both designs' unclear.
- Chat: 'The implementation plan and test scenarios record is ready for your review. Check the document, then approve it or describe the changes you need.' - 'record'/'document' vague.

**Broken or buggy**

- scenarios() 'Expected result' column shows the requirement description, not an expected result (4094); the richer steps/expected text in model.report() examples (2325-2331) is unused here.
- Same broken plan links as screen 16 (Deliverables tab 'Operations handover' -> step 36 -> redirects to Monitoring 38; 'Test case scenarios' -> 20 -> back to 21).
- Seeded chat claims scenarios T01-T05 'Contact Permission, Verified Intent, Human Approval, Integration Resilience, Access Boundary' (445) - different names and coverage from the table on this screen.
- Seeded chat (409) states intent threshold >80% and 5-minute advisor routing; neither appears in plan, requirements or scenarios.
- Plan pills on this approval screen can already say 'Completed' (sample project) - approving a 'plan' that's already delivered.

**Product-owner feedback that applies**

- 'Plan messaging unclear and confusing' / 'confirm requirements must be clearer' (same approval-gate pattern).
- 'Modern, professional app', 'clean the messaging everywhere'.
- Meeting: 'confirm business requirements', 'avoid screens too busy', 'step-by-step guidance with system check questions'.
- 'AI agents do discovery, design, build, test; humans approve at gates' - this gate needs to look and feel like a gate.

**New title and main button:** "Test scenarios & approval" → **Approve plan & prepare sandbox**

## Old screen 18 — Set Up the Sandbox

**Verdict:** redesign · **Redesigned as:** S27 Prepare the test sandbox

**What it showed**

Shell: nav '18 / 30', phase label 'Build and test', breadcrumb '... > Build and test', chat open. Main: h1 'Set up sandbox'; a stats row with large 20px values: Environment 'Isolated sandbox' · Data 'Synthetic only' · Remote writes 'Disabled' · Repository 'lead-nurturing' · Branch 'main'; h2 'Sandbox Environment Configuration'; three file-tab buttons 'sandbox.config.yaml', 'docker-compose.yml', 'env.variables'; a code block styled as a green git DIFF with '+' prefixes and inline-styled line numbers: '+ environment: sandbox-isolated', '+ data_source: synthetic_leads_v1', '+ crm_writes: disabled', '+ consent_guard: true', '+ followup_limit: 3', '+ audit_level: verbose', '+ network: internal-only', then (at the bottom) '# MetLife Lead Nurturing Sandbox', '# Working v1 · main'. Actions: primary 'Set up sandbox' (becomes disabled 'Sandbox ready' after setup) and 'Review settings'. Chat card is titled 'Application build' asking 'What is the build progress, and what do I need to check next?' with text 'The sandbox has not been prepared. An approved delivery plan is required before setup and build.' and links 'Source changes - Build required' / 'Sandbox settings'.

**UI gaps**

- Raw YAML/config is the main content for a business audience - contradicts 'code must never be the first thing'.
- File tabs docker-compose.yml / env.variables do nothing (dead tabs).
- No provisioning flow: setup is instant via execute() (not runAgents) - no checklist, progress or health check, no 'what is happening' state.
- No explanation of what a sandbox is or why it is safe; guardrails buried in YAML keys.
- No market context: synthetic data locale (JP/IN), time zone for quiet hours, channels simulated (LINE/Email for Japan, WhatsApp/SMS for India).
- No sandbox access info (URL, who can access, expiry) - meeting notes ask for 'access & modify sandbox'.
- Prerequisite (plan approval) not surfaced; clicking before approval just raises an error notice.
- Chat card talks about 'Application build' and 'build progress' on the sandbox setup screen - wrong context.
- …and 1 more (see design/audit_and_domain.json)

**Messaging problems**

- 'Sandbox Environment Configuration' - technical heading.
- 'Remote writes: Disabled' - jargon; should say 'Nothing is written to Salesforce'.
- YAML keys 'crm_writes', 'audit_level: verbose', 'network: internal-only', 'data_source: synthetic_leads_v1' exposed without plain-language meaning.
- Button 'Set up sandbox' with a 'code' icon; post-state 'Sandbox ready' is a disabled button rather than a status.
- Success toast 'The local sandbox is prepared. Review its settings before building.' - 'local' is demo jargon.
- Chat question 'What is the build progress, and what do I need to check next?' does not match the screen.

**Broken or buggy**

- sandboxTab is updated by 'sbx-cfg' (5061) but the <pre> in case 22 is hard-coded YAML - clicking docker-compose.yml or env.variables changes only the pressed state, not the content.
- Config rendered as a diff ('+' prefixes, green .j-added rows) although nothing is being changed; header comments appear at the bottom (lines 8-9).
- Rows are block-level .j-added spans separated by literal '\n' text inside a white-space:pre block (2370) - likely renders blank lines between rows (double-spaced).
- Double escaping: case 22 passes esc(item.repository)/esc(item.branch) into stats(), which escapes again (3947) - any '&' in names shows as '&amp;'.
- Inline style attributes for line numbers repeated 9x (4214) instead of CSS.
- Phase label switches to 'Build and test' while the chat card is titled 'Application build' and links to step 25 'Source changes' that cannot exist yet.

**Product-owner feedback that applies**

- 'Code must never be the first thing' (applies equally here: YAML first).
- 'Modern, professional app' / 'clean the messaging'.
- Meeting: 'sandbox prototyping workflow: access & modify sandbox -> finalize -> handoff -> connect live', 'step-by-step guidance with system check questions', 'progress % complete'.

**New title and main button:** "Prepare your test sandbox" → **Create sandbox**

## Old screen 19 — Review Sandbox Settings

**Verdict:** merge · **Redesigned as:** S28 Safety rules

**What it showed**

Shell as screen 18 (nav '19 / 30', 'Build and test', chat open with the 'Application build' card). Main: h1 'Sandbox settings' with no subtitle or intro; a bare form: checkbox 'Enforce consent before contact'; number field 'Maximum follow-ups' (1-5, default 3); muted line 'Approved contact policy: no more than three follow-ups.'; full-width primary 'Save settings'. Nothing else - no explanation, no link back to requirements, no current sandbox status. After saving: notice 'Sandbox settings saved. Changed settings require fresh build and test evidence.' If the sandbox was not set up yet, save fails with 'Set up the sandbox first.' Unsaved edits trigger an 'Unsaved edits - Review and save these before continuing.' banner on every screen.

**UI gaps**

- Compliance-critical control (consent guard) is a casual unchecked-able checkbox with no lock, warning, reason capture or approver - turning it off silently sets up a failing REQ-02 test later (2308).
- Follow-up limit allows 4-5 despite the stated approved policy of 3 - no inline validation; REQ-04 will fail later (2308).
- Only 2 settings; missing quiet hours (REQ-04 mentions them), per-channel enablement, market/time zone, synthetic data set, DND/opt-out registry check, advisor-approval requirement.
- No link from each setting to the requirement it implements, no 'approved value' vs 'current value' comparison.
- Impact of saving (resets build, tests, evidence; may bump version via invalidate 2255-2268) is only revealed after the fact.
- Form renders even when sandbox is not set up; failure only on submit.
- Isolated screen with almost no content - better as a section of screen 18 or a settings drawer.
- Full-width submit button and 650-800px form floating in a wide canvas - looks unfinished.

**Messaging problems**

- 'Enforce consent before contact' - which channels? which consent record? Not explained.
- 'Maximum follow-ups' - per lead? per channel? over what period?
- 'Approved contact policy: no more than three follow-ups.' - contradicts a field that allows 5.
- 'Save settings' - no indication it invalidates build/test evidence.
- Post-save 'Changed settings require fresh build and test evidence.' - 'evidence' jargon.
- Chat card for this step still titled 'Application build' with 'What is the build progress...'.
- …and 1 more (see design/audit_and_domain.json)

**Broken or buggy**

- Form accepts values that violate the approved policy (limit 4-5, consent off) with no warning; tests then fail on screen 23/24 (2308) - an undocumented demo 'trap' that looks like a bug to reviewers.
- Save before sandbox setup throws 'Set up the sandbox first.' (2306) although the form is fully interactive.
- Saving on the default sample (connected v1) bumps to working v2 and clears deploy/UAT approvals (invalidate 2258-2266) without confirmation.
- No heading/intro structure: h1 then raw inputs; label.check checkbox and number input have no helper text or aria-describedby linking to the policy note.

**Product-owner feedback that applies**

- 'Modern, professional app' / 'clean the messaging'.
- 'Everything discussed must come through' - consent, quiet hours, contact limits and market rules discussed in chat/BRD are not represented.
- Meeting: 'sandbox prototyping workflow: access & modify sandbox', 'step-by-step guidance with system check questions'.
- Japan/India market context (time zones, channels, local consent regimes).

**New title and main button:** "Sandbox guardrails" → **Save guardrails**

## Old screen 20 — Build the Application

**Verdict:** redesign · **Redesigned as:** S29 Build your system

**What it showed**

Shell: top nav (Previous/Next, '20 / 30', phase 'Build and test', screen select '20. Build the Application', segmented progress bar). Header has the brand, an 'AIAE Chat' toggle and sign-out. Left activity rail (Explorer active, Source control, Monitor). Breadcrumb 'Projects > Reviewed Lead Nurturing Pilot > Build and test'. The project explorer is always expanded on desktop, because the collapse CSS only applies at 900px and below (2667-2679); it shows Projects, Monitor, 'Project explorer', Code/Project records tabs and record groups. Main area: eyebrow 'Build and test', h1 'Application build', then one pill: 'Build completed' on the seeded sample, which is already built (reviewedSample 2350), or 'Not built' on a new project. Below that, a 4-row j-checks list ('Validate approved plan', 'Prepare application and workflow files', 'Apply sandbox configuration', 'Create versioned build record'), each with a Done/In progress/Waiting pill, then the buttons 'Build application' (primary) and 'Review code changes'. The canvas is otherwise empty. Right side: the 380px AIAE Chat is open. It shows the '📎 Grounded:' doc chips, an attachments message, all 12 seeded lifecycle messages (BRD intake through live telemetry on connected v1), then 3 scripted 'You · Stage Review' Q&A pairs. The last pair ends in an 'Application build' status card with Review settings / Review code changes / Run sandbox tests. The build progress % (24/58/86) appears only inside that chat card (4013, 4020), never in the main content.

**UI gaps**

- Main canvas is nearly empty: a pill, 4 static rows and 2 buttons. It does not say WHAT is being built (capture, consent, scoring, nurture cadence, advisor handoff, audit), for which market or channels, or which requirements are covered
- No progress %, ETA or per-agent activity in the main content. The run progress is only visible in the chat card
- All 4 checklist rows switch state together (Done / In progress / Waiting from one flag), so there is no step-by-step progress
- No prerequisites panel. The build button is enabled even when the plan isn't approved or the sandbox isn't ready, and you only get an error after clicking
- No build result summary (files changed, duration, build ID, requirements implemented) and no link to the approved plan or sandbox settings
- The button stays 'Build application' (primary) after the build is done. There is no 'Rebuild' label and no confirmation
- The chat takes 380px and the explorer is always expanded, so 4 regions compete for one simple task
- recordGroups (4832) has no entries for Build, Source changes or Test results, so the explorer can't navigate to this phase's artifacts

**Messaging problems**

- Four names for one screen: h1 'Application build', select 'Build the Application', document.title 'AIAE | Build the Application', breadcrumb 'Build and test'
- Checklist copy is process jargon with no lead-nurturing terms: 'Prepare application and workflow files', 'Create versioned build record', 'Apply sandbox configuration'
- Pill 'Not built' has no guidance on what to do next
- Chat copy is defensive: 'The local build is complete... A completed build is not test evidence.' and 'An approved delivery plan is required before setup and build.'
- Scripted fake user questions labelled 'You · Stage Review' ('What is the build progress, and what do I need to check next?') read as if the user typed them
- Footer disclaimer 'Local scripted conversation · files and messages stay in this browser.'

**Broken or buggy**

- The 'Build application' button (4216) is only disabled while busy. On the pre-built, connected sample, clicking it runs model.run('build'), which calls invalidate(item,'deploy') (2307). Because live.revision===revision, it silently moves to Working v2 and wipes results, evidence, UAT deployment and handover (2258-2266) with no warning
- On a new project the same button fails after the click with 'Approve the plan and set up the sandbox first.' and no inline disabled reason
- 'Review code changes' is always enabled, and step 25 shows a static sample diff even when nothing is built
- While the sample is rebuilding, the pill reads 'Build in progress' in the 'good' (green) tone, because the tone comes from item.built
- The chat history shows future events (UAT approved, handover package, live telemetry on v1) while the user is at the build step
- Seeded message timestamps never render: the seeds use a `time` field (399-470) but chat() passes message.at to chatTime (4031)

**Product-owner feedback that applies**

- It should look like a modern, professional app
- AI chat is cluttered and congested
- Project explorer should be collapsed by default
- Clean the messaging everywhere
- Meeting: progress tracking with % complete
- Meeting: avoid screens too busy with delivery information; step-by-step guidance

**New title and main button:** "Build your lead nurturing system" → **Start build**

## Old screen 21 — Source Code Changes (code review)

**Verdict:** redesign · **Redesigned as:** S30 Review what changed

**What it showed**

A special 3-column grid plus chat. Activity rail (Source control active). Breadcrumb 'Projects > Reviewed Lead Nurturing Pilot (Sample) > Source Code Changes'. The project explorer is replaced by a GitHub/VS Code-style 'SOURCE CHANGES 5' sidebar containing: a branch button 'feat/lead-scoring-v3' with '···'; a 'Search files (⌘K)' box and filter icon; a tree with src/frontend (LeadForm.tsx M, SurveyPage.tsx A), an empty 'components' folder, backend (lead_repository.py M, survey_rules.py M, follow_up.py A), tests (test_lead_journeys.py M) and docs (requirements.md M, README.md A). The page heading and h1 are removed (4873, CSS 2889-2892). Main area: tabs 'Changes 5 / History / Pull request'. The Changes tab shows a file header box (TS badge, filename, path, green 'Tests passing', 'Open file', '···', 'Changed by AIAE Agent · 2 hours ago · +28 -12'), a toolbar ('Side-by-side view', 'Ignore whitespace', collapse) and a side-by-side diff 'Before (main) / After (feat/lead-scoring-v3)' with line numbers, +/- gutters and a 14px minimap. History tab: 3 commits, e.g. 'feat(leads): enforce TCPA consent guard & quiet hours follow-up' c48f21a. Pull request tab: 'Open' badge, 'PR #128: Implement Lead Nurturing Qualification & Consent Guard (v3)', 'AIAE Agent wants to merge 4 commits into main from feat/lead-scoring-v3', 'All 24 automated sandbox checks passed · Reviewer: Aarav Mehta'. Actions: 'Run Sandbox Tests' (primary, only navigates to 26) and 'View Architecture' (goes to 15). The 380px chat stays open on the right, leaving about 700px for diff rows that have min-width 680px (3413).

**UI gaps**

- The screen leads with code for a business approver: there is no plain-language summary of what changed per requirement or capability
- There is no review decision. No Approve / Request changes, only a navigation button, so this 'human gate' gates nothing
- No per-file 'viewed' state, inline comments or requirement trace. REQ IDs only appear inside code comments
- The 'Side-by-side view', 'Ignore whitespace' and collapse controls do nothing; there is no unified view
- Nested scroll containers (.gh-diff-scroll max-height 540px wrapping .vscode-code-grid max-height 520px; 3395-3412) give double scrollbars. The minimap uses idx*2px rows and isn't proportional
- The left panel's job changes on this screen only (file tree instead of project nav), and the shell becomes 4 columns plus chat
- No empty state. The same static diff appears for a project that has never been built
- No h1 or page title. The tabs use role=tab but have no aria-selected and no tabpanel

**Messaging problems**

- Git jargon throughout: 'SOURCE CHANGES', 'feat/lead-scoring-v3', 'wants to merge 4 commits into main', 'PR #128 ... (v3)', 'All 24 automated sandbox checks passed'
- US regulations in a Japan/India product: README diff says 'Ensures strict TCPA/DNC regulatory compliance' and a commit says 'enforce TCPA consent guard'. These should be APPI and the Act on Specified Electronic Mail (Japan), and the DPDP Act 2023 plus TRAI TCCCPR/DND (India)
- README heading 'MetLife Autonomous AI Engine (AIAE)' contradicts the product name 'AI-first Adaptive Engineering'
- 'Tests passing' badge shown before any test has run
- 'Search files (⌘K)' is a Mac shortcut in a Windows enterprise app
- ' (Sample)' is appended to the project name in the breadcrumb on this step only
- …and 2 more (see design/audit_and_domain.json)

**Broken or buggy**

- 'Open file' (4713) uses data-j-action='open-file', which has no handler. It falls through to execute() (5094), posting 'Submit open-file decision.' to chat and the notice 'Decision recorded.' (4927, 4933, 4983)
- The tab badge and sidebar badge say '5', but 8 files are listed (FILE_META 4666-4675)
- LeadForm.tsx header says '+28 -12' but its diffsMap rows contain about 16 added / 6 removed lines. Other files are also slightly off
- PR text says '4 commits'; the History tab lists 3
- README.md is badged 'A' (added) but its diff modifies an existing line 1
- Versions disagree: the seeded project is Working v1 / Connected v1, the diffsMap headers say 'Working v2', the branch and PR say v3, and the project branch is item.branch='main' while the diff says feat/lead-scoring-v3
- 'Tests passing' and 'All 24 automated sandbox checks passed' appear before step 26 runs any tests; the PR copy also contradicts the 5-scenario model
- consent.py, the file patched on screen 24, isn't in the change list
- …and 5 more (see design/audit_and_domain.json)

**Product-owner feedback that applies**

- Code must never be the first thing
- It should look like a modern, professional app
- Clean the messaging everywhere
- Project explorer collapsed by default / chat cluttered
- Meeting: avoid screens too busy with delivery information
- Meeting: segment content for first-time vs repeat users (business vs engineer view)
- …and 1 more (see design/audit_and_domain.json)

**New title and main button:** "Review what changed" → **Approve changes & start testing**

## Old screen 22 — Sandbox Testing in Progress

**Verdict:** merge · **Redesigned as:** S31 Testing in the sandbox

**What it showed**

h1 'Sandbox Testing in Progress', then a duplicate inline-styled h2 with the same text next to a 12px blue dot (style 'animation:pulse 1.5s infinite') and the pill 'Tests Running (3/5 complete)'. Muted copy: 'Simulating automated test execution in isolated sandbox environment (Docker container #aiae-sbx-901). Validating 240 synthetic lead profiles.' A static 60% shimmer bar with 'Progress: 3 of 5 Scenarios Executed' and 'Elapsed: 00:02:14 · Memory: 142 MB'. A dark terminal block: '$ pytest tests/test_lead_journeys.py -v --tb=short', provisioning lines (container id c89f2a01), 'Initializing MetLife Consent Guard Policy Engine (strict_mode=True, quiet_hours=21:00-08:00)', two '✓ PASSED', one '⟳ RUNNING' and two '○ QUEUED' tests. A 'Test Execution Queue' table repeats the same 5 scenarios with inline-coloured status spans. Buttons: 'Complete Test Execution & View Results' (primary, check icon) and 'Back to Code Review'. Explorer on the left, chat open on the right.

**UI gaps**

- Fully static. It isn't bound to model.run('test'), runAgents progress or item.results, so the 60% and '3/5' never change
- The same 5 scenarios appear twice (terminal and table)
- A developer terminal is the main visual, with no plain-language description of what each scenario checks
- No ETA, no cancel, no drill-down per scenario, no auto-advance when finished
- Doesn't say which build or version is being tested, or the market split of the synthetic data (Japan / India)
- No 'not built yet' state

**Messaging problems**

- 'Simulating automated test execution' undermines credibility
- Jargon: 'Docker container #aiae-sbx-901', 'pytest ... -v --tb=short', 'Memory: 142 MB', 'strict_mode=True'
- 'Complete Test Execution & View Results': the user can't 'complete' a test run
- Duplicate h1 and h2, both 'Sandbox Testing in Progress'; document.title says 'Run Sandbox Tests'
- Scenario names differ from screen 23, the REQ titles and the seeded chat: 'Consent Withdrawal Suppression' vs 'Consent Withdrawal Enforcement' vs 'Respect consent' vs 'T01 Contact Permission'

**Broken or buggy**

- 'animation:pulse' (4221) refers to keyframes that don't exist. The file only defines enter, aiaePulse, typing, toastSlide, modalEnter, j and shimmer-bar, so the 'live' dot never animates
- Container IDs disagree: '#aiae-sbx-901' vs 'c89f2a01'
- The primary CTA is btn('go',27): it only navigates and never runs the 'test' command. On a new project item.results stays empty, yet screen 23 claims 5/5 passed
- Contradicts the chat on the same screen: for the sample, chat says 'All 5 sandbox scenarios passed. The delivery evidence is available for review.'; for a new project, 'No sandbox tests have run for this revision.' (4007)
- Status uses glyphs '✓ ⟳ ○' instead of icons
- About 40 lines of inline styles (4219-4258)

**Product-owner feedback that applies**

- It should look like a modern, professional app
- Clean the messaging everywhere
- Chat cluttered / explorer collapsed
- Meeting: progress tracking with % complete
- Meeting: avoid screens too busy with delivery information
- Meeting: first-time vs repeat users (technical log only for engineers)

**New title and main button:** "Testing in your sandbox" → **View results**

## Old screen 23 — Sandbox Test Results

**Verdict:** redesign · **Redesigned as:** S32 Test results

**What it showed**

h1 'Sandbox Test Results', then a duplicate inline-styled h2 'Sandbox Test Results' with 'All automated test suites executed against isolated sandbox environment.' and the pill '✓ All 5 Scenarios Passed'. Stats: Pass Rate 100% (5/5), Execution Time 6.5s, Code Coverage 94.2%, Outreach Violations 0. An inline-styled green banner '✓ 100% Requirement Verification Passed: All 5 core requirements verified across 240 synthetic lead profiles. Zero consent violations. Zero duplicate records accepted.' A 'Detailed Test Results Matrix' table (Test Scenario, Req ID, Assertion Detail, Duration, Result '✓ PASSED'). CTAs: 'Analyze Edge Case Issues' (primary, goes to 28) and 'View Evidence Report' (goes to 29). Explorer and chat as on the other screens.

**UI gaps**

- Hard-coded. There's no failure or partial state, and the model-driven results() table (4095) is defined but never used
- Success is said three times over (pill, banner, Pass Rate stat)
- No expected vs observed, no evidence link per scenario, no filter
- No re-run or download
- The edge case on screen 24 isn't mentioned here, yet it's the primary CTA

**Messaging problems**

- Engineering terms for business approvers: 'Detailed Test Results Matrix', 'Assertion Detail', 'Code Coverage 94.2%', 'Outreach Violations'
- 'All automated test suites executed against isolated sandbox environment' is generic
- 'Zero consent violations' is directly contradicted on screen 24 ('4 valid consented records incorrectly held in review')
- Primary 'Analyze Edge Case Issues' when everything passed is confusing
- Scenario names differ from screen 22: 'High-Intent Advisor Routing' vs 'Intent Qualification & Handoff', and 'Audit Trail Immutability' vs 'Immutable Audit Trail Logging'

**Broken or buggy**

- Ignores item.results. If the user turns the consent guard off or sets follow-ups above 3 on screen 19 (step 23), model.run('test') fails REQ-02/REQ-04 (2308) and the evidence report shows failures, but this screen still says 5/5 passed and 'Zero consent violations'
- A new project that has never been tested still shows 100%
- Inline styles 4262-4287; '✓' glyphs in the pill, banner and every result cell
- Duplicate h1/h2; document.title says 'Review Test Results'

**Product-owner feedback that applies**

- Clean the messaging everywhere
- It should look like a modern, professional app
- Meeting: avoid screens too busy with delivery information
- Meeting: confirm/clear business outcomes; progress tracking

**New title and main button:** "Test results" → **Review edge case**

## Old screen 24 — Issue Analysis & Scenario Re-Testing

**Verdict:** merge · **Redesigned as:** S33 Issue detail

**What it showed**

h1 'Issue Analysis & Scenario Re-Testing', then inline-styled h2 'Issue Analysis & Edge Case Re-Testing' with 'Deep inspection of scenario edge cases, defect isolation, and targeted sandbox rerun.' and pill '⚠ Issue Identified' (or '✓ Edge Case Resolved'). A yellow (or green) inline-styled alert: 'Edge Case Identified: Scenario REQ-02 Legacy CRM String-Typed Consent', explaining that legacy CRM consent flags are strings ('true','1','yes') and a strict boolean check held 4 valid consented records. 'Code Fix Diff (src/backend/consent.py)' shows two columns, 'Before · Defective Strict Check' and 'After · Normalized Type-Safe Coercion'. Table 'Targeted Edge Case Re-Run Results' (Edge Case Scenario, Input Payload, Expected Decision, Re-Run Result) with red 'FAILED (Blocked)' or '✓ PASSED'. Buttons: 'Run Sandbox Again on Issue Scenario' (primary; becomes '✓ Sandbox Re-Run Succeeded') and 'Proceed to Evidence Report'.

**UI gaps**

- No human approval of the AI's code fix: one click applies the patch AND re-runs, which skips the gate
- No structured root cause / impact / severity / affected-leads layout
- Only 4 payloads are re-tested. There's no full 5-scenario regression after a code change
- No issue timeline or status (Detected > Proposed > Approved > Re-tested > Resolved)
- The fix never appears in Source changes (screen 21) or in the evidence report's findings
- No 'no issues found' state. The screen always shows an issue

**Messaging problems**

- 'Deep inspection of scenario edge cases, defect isolation, and targeted sandbox rerun' is jargon
- 'Defective Strict Check', 'Normalized Type-Safe Coercion', 'Input Payload', 'consent_active: "1"' are developer terms
- h1 'Scenario Re-Testing' vs h2 'Edge Case Re-Testing' mismatch; document.title 'Fix Issues and Run Tests Again'
- 'Run Sandbox Again on Issue Scenario' doesn't say it applies a code change
- 'Legacy MetLife CRM' gives no market or system, so it's unclear whether this affects Japan or India leads

**Broken or buggy**

- Contradicts screen 23 ('All 5 passed', 'Zero consent violations')
- The fix-issue handler (5080) sets item.edgeCaseFixed=true without bumping the revision, invalidating evidence or re-running the suite, so the evidence report (findings come only from failed model results, 2339) never lists this issue
- edgeCaseFixed is never reset by invalidate() (2255-2268), so it stays 'resolved' across new revisions
- After resolution the primary button stays enabled. Each click appends another audit entry and notice ('Edge case patch applied to consent.py...')
- consent.py isn't in the screen-21 change list
- Two unrelated 'fix' mechanisms: this button vs the chat card 'Apply fixes and rerun', which runs model 'fix' and just resets consentGuard/followupLimit (2309, 4007)
- Glyphs '⚠' and '✓' in the pill, alert icon and button label; inline styles 4292-4334

**Product-owner feedback that applies**

- Clean the messaging everywhere
- It should look like a modern, professional app
- AI agents do the work; humans approve at gates
- Meeting: step-by-step guidance screens with system check questions

**New title and main button:** "Consent stored as text in legacy CRM records" → **Approve fix & re-test**

## Old screen 25 — Review the Evidence Report

**Verdict:** keep-polish · **Redesigned as:** S34 Evidence report

**What it showed**

h1 'Delivery evidence report'. A tab strip 'Illustrative report / Project report' (aria-label 'Report data source'); illustrative is the default when there is no evidence and no results. A cover card: kicker 'DELIVERY-v1 · PROJECT RECORD', h2 'Delivery readiness & test evidence', summary 'Recorded local simulation results are available for review.' and a state pill (Ready for review / Approved / Action required / Evidence pending / Illustrative evidence). On sample data, a banner: 'Illustrative report for the walkthrough...' with 'View project status'. Stats: Scenarios, Passed, Failed, Open findings. A meta grid: Project, 'Version & environment: Working v1 · Local development sandbox', Evidence captured, 'Repository: lead-nurturing · main'. 'Requirement coverage' table (TC-01..TC-05, requirement and acceptance check, result pill, evidence 'TEST-v1-REQ-01'). 'Execution evidence' accordions (first one open) with Scenario / Expected outcome / Recorded outcome / Evidence reference. Two columns: 'Findings & resolutions' and 'Review & sign-off' (Build, Sandbox scenarios, Evidence package, UAT deployment approval). A collapsed 'Environment, controls & audit history' (consent enforcement, follow-up limit, limitations, audit trail table). Actions: 'Download report' (primary), 'Generate evidence report' (also primary), 'Review sandbox tests' (goes to 26). Explorer and chat as on the other screens.

**UI gaps**

- No executive summary or go/no-go recommendation at the top
- No way to share or route the report for approval; the next decision lives on a separate screen
- Two primary buttons in one action row
- Download is raw JSON (download() 5008 JSON.stringify), not a PDF or document
- No market or regulatory context (Japan APPI / Specified Electronic Mail Act; India DPDP Act / TRAI DND) and no named approvers
- The findings/sign-off two-column grid uses a viewport media query (1180px, line 2458), so with explorer and chat open at 1366-1536px it's cramped
- No in-report navigation for a long document

**Messaging problems**

- 'Illustrative report / Project report' toggle with the label 'Report data source' is confusing for users
- Kickers 'ILLUSTRATIVE EXAMPLE' / 'PROJECT RECORD'
- Hedging copy: 'Recorded local simulation results are available for review.', 'The local simulation recorded a passing result.', 'No production environment, external integration or live customer data was tested.'
- IDs don't line up across screens: TC-01 here vs REQ-01 (screens 22/23) vs T01 (seeded chat), and scenario titles are a third naming set
- h1 'Delivery evidence report' vs select 'Review the Evidence Report' vs cover h2 'Delivery readiness & test evidence'

**Broken or buggy**

- Both 'Download report' and 'Generate evidence report' are primary (4124)
- 'Generate evidence report' is always enabled, even when evidence exists for this revision or tests failed. It then errors with 'All sandbox tests must pass first.'
- 'Review sandbox tests' links to step 26 (the static in-progress screen) instead of results
- The report is model-driven, so it can contradict hard-coded screen 23 (e.g. consent guard off gives 4/5 here vs 5/5 there)
- The screen-24 edge-case fix never appears under Findings (2339)
- No mojibake: the source is UTF-8 with meta charset (line 4); '·' and '’' render correctly

**Product-owner feedback that applies**

- Clean the messaging everywhere
- It should look like a modern, professional app
- Tabs/messaging unclear (same artifactTabs component as the architecture screen)
- Meeting: avoid screens too busy with delivery information
- Meeting: step-by-step guidance and clear approvals

**New title and main button:** "Evidence report for v1" → **Send for UAT approval**

## Old screen 26 — Approve Deployment for User Testing (H1 shows 'Approve UAT deployment')

**Verdict:** merge · **Redesigned as:** S35 Release to user testing

**What it showed**

Shell: a top bar that looks like a slideshow ('Previous' / '26 / 30' / 'User testing and handover' / a screen <select> '26. Approve Deployment for User Testing' / 'Next', plus a 30-segment progress strip, 4842-4853). Header: brand 'Lead Nurturing AIAE MetLife', an 'AIAE Chat' pill showing 'Active', and sign-out. Left side: a 56px activity rail (Explorer / Source control / Monitor, 4872) and a 268px Project explorer that is always expanded on desktop. It has 'Projects' and 'Monitor' buttons, Code/Project records tabs, the project name, and record groups Requirements / Design / Testing / Reports / Handover (4832-4833). Centre: eyebrow 'User testing and handover', H1 'Approve UAT deployment' and an empty subtitle (cleared at 4885). Under that: a stats strip 'Target: User testing sandbox', 'Version: v1', 'Evidence: Available | Not generated'; one line 'This approval deploys synthetic data to the local user-testing simulation only.'; a note 'Awaiting your decision for working vN.' or 'Approved for working vN.'; and the buttons 'Approve UAT deployment' (primary) and 'Request changes'. When already approved, the primary button becomes the nextTask label, e.g. 'Review monitoring proposal'. Right side: a 380px AIAE Chat with a 'Grounded:' doc-chip bar, a user message 'Attached these source documents for the project requirements review.' with 3 files, about 10 seeded lifecycle messages (GENUINE_LIFECYCLE_MESSAGES, ~398-472) that already claim UAT is approved, a handover package exists and live telemetry was checked, then 3 scripted 'You · Stage Review' / 'AIAE Stage Orchestrator' Q&A pairs ('Is the evidence sufficient to approve UAT deployment?') and a 'UAT deployment review' card with Review document / Request changes / Approve buttons. Most of the centre pane is empty while the chat is crowded.

**UI gaps**

- The evidence is not shown inline. There is only the word 'Available': no pass count (e.g. 5/5), no list of scenarios, no open findings, no guardrail status (consent guard, 3-follow-up limit, quiet hours).
- The main pane has no link to the evidence report. The only path is the chat card's 'Delivery evidence' link (4017), which goes to step 29.
- Nothing says what will be released: which features, channels (LINE / email / SMS / WhatsApp / call centre), market (Japan / India), products, or which version is replacing which.
- No approver identity or roles (SalesOps lead, Compliance, Engineering), no multi-approver support, no comment field, and no SSO name or timestamp on the decision.
- The readiness checklist (build, tests, evidence, approval) is on the next screen (step 31 table at 4339) instead of here, at the point of decision.
- The decision appears twice: once in the main pane and again in the chat card (4020), with different layouts.
- No visual stepper for 'Approve -> Deploy -> Share -> Test -> Sign off' and no % progress, although the meeting asked for % complete.
- Large empty centre pane; the context sits in the chat panel instead.

**Messaging problems**

- 'Approve UAT deployment' (H1 and button) uses the jargon 'UAT', while the nav says 'Approve Deployment for User Testing'. The same screen has two names.
- 'This approval deploys synthetic data to the local user-testing simulation only.' This is inaccurate: approving does not deploy anything. Deployment is a separate action on step 31.
- 'Target: User testing sandbox' / 'Awaiting your decision for working v1.' The phrase 'working v' is internal jargon.
- Chat card: 'UAT deployment review: Approved. Revision 1. These are local project records, not a production verification.' This reads as robotic, and the disclaimer is repeated on every screen.
- In the approved state the primary CTA is taken from nextTask, e.g. 'Review monitoring proposal'. It sends the user to monitoring from a deployment-approval screen with no explanation.
- Seeded chat messages: 'UAT review is approved by SalesOps and Compliance. Finalize delivery and assemble the operational handover package.' and 'Assembled production-ready Handover Package' contradict the gate the user is looking at, and 'production-ready' contradicts the 'local simulation' disclaimers.

**Broken or buggy**

- The 'Approve UAT deployment' button is enabled even when there is no evidence. review() only gates key 'uat' (3968: ready = key!=='uat' || ...). Clicking it with missing evidence throws 'Generate passing test evidence first.' (2296) into the notice bar.
- The 'Evidence' stat shows 'Available' whenever item.evidence exists, without checking evidence.revision === item.revision (4338).
- 'Request changes' on this gate calls revise -> invalidate(item,'deploy'). invalidate() always sets built=false, results=[], evidence=null, uatDeployed=false and handoff=null (2266), so a comment on the deployment approval silently discards the build and all test evidence. The UI does not warn about this.
- A stale reviewRequest from another screen (e.g. key 'technical' set on screen 29, line 5083) renders here as a 'Request changes' form and blocks approval with 'Submit or cancel your change request before approving.' (4986).
- Seeded chat messages use the property 'time', but chatMessage is passed message.at (4031), so the seeded messages show no timestamps.
- The breadcrumb is built (4860) but hidden by CSS for artifact views (3601). The subtitle is filled with version pills (4858) and then emptied (4885).
- document.title is 'AIAE | Approve Deployment for User Testing' (4908), but the H1 says 'Approve UAT deployment'.

**Product-owner feedback that applies**

- 'It should look like a modern, professional app': today this is a near-empty form inside a slideshow shell.
- Onboarding and understandability: the user is not told what is being approved or why.
- Clean the messaging everywhere: UAT, 'working v' and simulation disclaimers.
- Meeting: progress tracking with % complete.
- Meeting: avoid screens too busy with delivery information. Put the decision up front and details in drawers.
- Meeting: segment content for first-time vs repeat users. First-time users get an explainer of what a test release is.
- …and 1 more (see design/audit_and_domain.json)

**New title and main button:** "Release to user testing" → **Approve test release**

## Old screen 27 — Deploy to the User Testing Sandbox (H1 shows 'UAT deployment')

**Verdict:** split · **Redesigned as:** S35 Release to user testing (set-up and invite); S36 User testing

**What it showed**

Same shell as screen 26: slideshow nav '27 / 30', expanded explorer and the chat open on the right. Centre, top to bottom: a status pill ('Awaiting deployment' / 'Deploying' / 'Deployed locally'); the paragraph 'Deploy revision N into the isolated user-testing simulation. Validate consent, lead capture and advisor handoff with synthetic data before requesting UAT approval.'; a 'Deployment readiness' table (Current build / Sandbox scenarios / Delivery evidence / Deployment approval); buttons 'Deploy UAT sandbox' (disabled once deployed or unapproved; reads 'Sandbox deployed') and 'Review deployment approval'; a 'Sandbox access' section. Before deployment that section says 'No sandbox URL is active for this revision. Complete deployment first. A hosted HTTPS endpoint has not been provisioned.' After deployment it shows a read-only 'Local sandbox URL' input, a disclaimer and the link 'Open local sandbox in a new tab'. After deployment the page also shows: a collapsed <details> 'Sandbox application' containing the whole 12-screen prototype (category tabs 'All screens (12) / Authentication (2) / ...', thumbnail gallery, Desktop/Mobile toggle, Fullscreen, a landing page 'Turn Leads into Lifetime Customers' with sample leads Priya Sharma / Rahul Mehta / Ananya Singh, and Previous/Next screen pagination); an H2 'Acceptance testing' with stats Scenarios / Open feedback; a 'User feedback' textarea with 'Record feedback'; feedback cards ('Feedback 1 · Keep consent visible in the advisor view.' with an 'Addressed' pill or a 'Mark addressed' button); and the buttons 'Run user acceptance scenarios' and 'Review UAT decision'. Before deployment the page ends with 'Application access and acceptance testing become available after deployment. No external infrastructure is provisioned.' The chat adds the scripted Q&A 'Is the UAT sandbox deployed and ready for review?' and a 'UAT deployment' card linking to 'User acceptance'.

**UI gaps**

- Three separate jobs share one long scroll: deploy, access/share, and test with feedback. The original steps 32, 33 and 34 were folded in without any structure.
- The application under test is hidden in a collapsed <details> ('Sandbox application'), even though it is the main thing the user came to test.
- No tester management: no way to invite testers by SSO or role, see who has tested, or track progress per tester or per market.
- No UAT scenario checklist for humans. Testing is a single automated 'Run user acceptance scenarios' button that reports 'passed'.
- Feedback has no severity, screen reference, requirement link, screenshot, reporter name, assignee or status workflow (Open -> In fix -> Ready to re-test -> Closed).
- There is no fix loop. 'Mark addressed' is a manual toggle with no linked change, rebuild or re-test. The retired step 34 'Review Fixes and Repeat User Testing' is lost.
- No UAT sign-off on this screen, and the retired sign-off step 35 is unreachable (see broken items).
- No deploy progress timeline, only a pill.
- …and 2 more (see design/audit_and_domain.json)

**Messaging problems**

- 'UAT deployment', 'Deploy UAT sandbox', 'Review UAT decision', 'requesting UAT approval': jargon throughout.
- 'Deployed locally' / 'isolated user-testing simulation' / 'Local sandbox URL'.
- 'This URL opens the deployed simulation for X in this browser profile. It is not a hosted service or a shareable production endpoint. Use synthetic data only.' Together with 'A hosted HTTPS endpoint has not been provisioned.' and 'No external infrastructure is provisioned.', that is the same disclaimer three times on one screen.
- 'Run user acceptance scenarios' implies acceptance is automated. User acceptance is a human business judgement.
- 'Mark addressed' does not say who addressed it or how.
- Preview content 'Turn Leads into Lifetime Customers' / 'AI-powered lead nurturing platform to acquire, engage and convert potential customers at scale.' is generic marketing copy, not the actual lead nurturing system under test. The sample leads have Indian names only, even for the Japan POC.
- …and 1 more (see design/audit_and_domain.json)

**Broken or buggy**

- 'Review UAT decision' (4339) and the chat card link 'User acceptance' (4017) both go to step 35, which retiredSteps maps to 38 (3872). They land on Monitoring. As a result the UAT approval gate review('uat',...) at 4343 is never shown.
- Because UAT approval can't be reached, approvals.uat is never set for new projects. model.run('handoff') then fails ('Approve user testing first.', 2315), and 'connect' fails too (2316). New projects can never go live.
- nextTask() (3918-3939) has no 'Approve user testing' entry. After UAT it points 'Connect approved version' to step 38 (3937), which has no connect control. Dead end.
- The CSS classes .j-sandbox-access (3908/3910) and .j-uat-application (4339) have no style rules anywhere in the file, so these sections render unstyled.
- feedback() renders each item as an <h2> ('Feedback 1', 4126) under the H2 'Acceptance testing', which breaks the heading hierarchy.
- 'Run user acceptance scenarios' is disabled while any feedback is open, but 'Mark addressed' clears it with no fix required, so testers can rubber-stamp it.
- The Fullscreen dialog for the preview copies static outerHTML from root.querySelector('.j-preview') (4905), duplicating the DOM.
- The sandbox deep link only works in the same browser profile because state lives in localStorage (3879, 3895). If a tester opens it elsewhere they get 'This sandbox project is not available in this browser.'

**Product-owner feedback that applies**

- Modern professional app: today this is one long form-and-table scroll.
- Onboarding and understandability: the user can't tell what to do first.
- Clean the messaging: UAT jargon and repeated disclaimers.
- Meeting: 'sandbox prototyping workflow: access & modify sandbox -> finalize -> handoff'. Access is partial here, 'modify' is missing, and 'finalize' is unreachable.
- Meeting: progress tracking with % complete.
- Meeting: avoid screens too busy with delivery information.
- …and 1 more (see design/audit_and_domain.json)

**New title and main button:** "User acceptance testing" → **Sign off user testing**

## Old screen 28 — System & Campaign Monitoring (overview)

**Verdict:** redesign · **Redesigned as:** S38 Monitoring overview; S41 Suggestion drawer

**What it showed**

Same shell ('28 / 30', phase eyebrow 'Monitoring and change'), explorer expanded, chat open. Centre: H1 'System & Campaign Monitoring'; a stats strip 'Monitored Project: <name>', 'Connected Live: v1', 'Technical Health: Healthy (99.98% SLA)', 'Operations Owner: Pilot Operations'; buttons 'Run Telemetry Review' and 'Open AIAE Chat'. Below are two side-by-side tiles. Business tile (blue top border): '[chart emoji] Business Monitoring & Campaign Telemetry' with pill 'Optimal'; metric boxes ACTIVE LEADS 240 / 186 Consented, CONSENT RATE 78% / Guarded, HANDOFFS 42 / 34% of active, AVG QUAL. 2.3d / down 15% cycle; '[bulb emoji] Live AI Observation · Campaign Review Queue: Advisor queue audit reveals 22% delay verifying intent sources. 54 inbound leads held in review lack clear intent attribution.'; then 'Proposed Business Plan · Target v2 — Show Intent Evidence & Source Attribution in Advisor Queue' with 4 numbered steps and buttons 'Approve Business Plan & Start Working' / 'Reject Plan' / 'Review Business Table'. Technical tile (green top border): '[gear emoji] Technical Health & Integration Telemetry' with pill 'Healthy'; p95 LATENCY 184ms, ERROR RATE 0.3%, RETRIES TODAY 2, CONSENT GUARD 100%; 'Live AI Observation · Integration Watchdog: CRM sync timeouts during peak campaign sync (12:00-14:00 UTC)...'; 'Proposed Technical Plan · Target v2 — Bound Integration Retries & Expose Failed Deliveries with Dead-Letter Queue' with 4 steps and Approve / Reject / 'Review Technical Table'. Chat: seeded lifecycle messages only, with no monitoring-specific stage card. Explorer: Project records with 'Knowledge transfer' highlighted as the current page.

**UI gaps**

- No empty state. If nothing has been connected, the page still shows 'Connected Live v1' and healthy metrics.
- No switcher between lead nurturing systems or markets (Japan / India), although the meeting asks for multiple projects and department workspaces.
- No time-range control, trends or sparklines. Every number is a static snapshot.
- No funnel of the actual system flow (Captured -> Consented -> Scored -> Nurturing -> Handed to advisor -> Appointment), which is the natural primary visual for this product.
- No channel breakdown (web form, LINE, email, SMS, WhatsApp, call centre) and no product or segment breakdown.
- No alerts or incidents feed, no on-call or owner contact, no 'last updated' time.
- No live-vs-working version strip, although status() (3946) can already produce 'Connected v1' / 'Updating v2'.
- No release history or rollback control.
- …and 3 more (see design/audit_and_domain.json)

**Messaging problems**

- 'Run Telemetry Review': the button actually tries to create a change proposal (model 'propose').
- 'Live AI Observation' / 'Integration Watchdog': the data is static and simulated, which contradicts the copy elsewhere ('Monitoring uses illustrative observations, not live telemetry', 4345).
- 'Optimal', 'Telemetry', 'advisor qualification velocity', 'Avg Qual.', 'down 15% cycle': jargon and abbreviations.
- 'Target v2' / 'Approve Business Plan & Start Working': unclear that this starts a new version while live v1 keeps running.
- 'Review Business Table' / 'Review Technical Table': these lead to screens 29/30, but the label doesn't say so.
- 'Healthy (99.98% SLA)': no SLA is defined anywhere.
- …and 2 more (see design/audit_and_domain.json)

**Broken or buggy**

- 'Run Telemetry Review' always fails. The sample project already has a pending proposal (2351), so model.run('propose') throws 'Review the existing proposal first.' (2317). New projects have no live version, so it throws 'Connect an approved version first.'
- Fabricated connection state: 'Connected Live' shows 'v'+(item.live?.revision || 1) (4347), and 'Operations Owner' defaults to 'Pilot Operations' (4348) for systems that were never deployed or connected.
- 'Approve Business/Technical Plan & Start Working' skips the model's proposal rules (4937-4968). It increments the revision even when nothing is live, invalidates all approvals, then calls move(6). Step 6 auto-opens src/frontend/LeadForm.tsx in code view (4916), so approving a plan from monitoring lands the user on a code file.
- The tiles keep showing Approve/Reject after a decision because there is no proposal-status rendering. After approval, the 'Target v' label moves to v3.
- The hard-coded plan text differs from the model's proposal text ('Adjust advisor handoff rules for the new campaign.' / 'Add retry handling for CRM timeouts.', 2317).
- The Explorer icon in the activity rail calls move(5) when step>=38 (5016). It leaves monitoring and opens a code file.
- Explorer 'Handover' records (Knowledge transfer / Installation guide / Operations runbook) all route to step 38 (4832). Handover docs are unreachable, and 'Knowledge transfer' is marked aria-current on the monitoring page because handoverTab defaults to 'knowledge'.
- stats() escapes values (3947), but case 38 passes values that are already escaped (esc(item.name), esc(owner), 4348/4350). Names containing & or ' render as literal '&amp;' or '&#39;'.
- …and 3 more (see design/audit_and_domain.json)

**Product-owner feedback that applies**

- Modern professional app: the overview needs a real dashboard pattern.
- Clean the messaging everywhere: telemetry jargon, fake 'live' claims, UTC.
- Lead Nurturing Systems with tags: monitoring should be per system with market, feature and flow tags.
- Meeting: 'source & monitoring controls'; 'connect live system for monitoring -> manage live updates'.
- Meeting: workspace creation and multiple projects, department workspaces (system switcher).
- Meeting: avoid screens too busy with delivery information (move plans out of the overview).
- …and 1 more (see design/audit_and_domain.json)

**New title and main button:** "Live operations" → **Review 2 recommendations**

## Old screen 29 — Technical Health Monitoring & Approval

**Verdict:** merge · **Redesigned as:** S39 System health

**What it showed**

Shell with explorer expanded and the chat panel hidden, so the centre column is full width. H1 'Technical Health Monitoring & Approval'. Directly below is a second, inline-styled H2: '[gear emoji] Technical Health Monitoring & Engineering Approval' with the muted text 'API Latency SLAs, adapter error rates, retry backoff policies, and consent telemetry.', plus a pill 'Awaiting Technical Sign-Off' or '[check] Engineering Approved'. Then: a stats strip p95 Latency '184ms (<250ms SLA)', Error Rate '0.3% (0 critical)', Adapter Retries '2 (Resolved)', Consent Guard '100% Enforced'; an inline-styled blue callout '[bulb emoji] Live AI Watchdog Observation: Peak Sync Adapter Timeout — During peak regional sync (12:00-14:00 UTC), CRM adapter experienced 2 timeout retries...'; an H2 'Technical Observations and SLA Telemetry' with a 3-row table (Application API / CRM Delivery Adapter / Consent Enforcement Guard: observation and recommendation); an H2 'Proposed Technical Action Plan · Target v2' with a table (Priority / Action Description / Engineering Owner / Verification Evidence: bounded retries, circuit breaker to DLQ, audit hash chain). Buttons: '[shield emoji] Approve Technical Plan & Start Working on v2', 'Request Technical Changes', 'Monitoring Overview'. Footnote: 'Approval records formal Engineering sign-off, tags branch fix/bounded-crm-retries, and launches AIAE Chat to begin implementation on v2.'

**UI gaps**

- No charts: no latency or error trends, retries per hour, or peak-window visualisation.
- No component health map for the system pipeline (Lead capture API, Consent service, Intent scoring, Nurture scheduler, Channel gateways such as LINE / SMS / WhatsApp, CRM sync, Advisor queue).
- No incident or alert timeline, no thresholds or SLOs defined, no link to logs or the audit trail.
- No per-market split (Japan vs India infrastructure and channel providers).
- The action plan is a static table: no scope, impact on live, risk, rollback, effort, or link to the requirements it will change.
- Approver roles ('Integration Lead', 'QA Architect', 'SecOps Owner') are hard-coded, with no SSO people or multi-approver status.
- It is a separate screen from the overview instead of a tab, so the user loses context.
- No visible chat entry point, even though approving claims to launch the chat.

**Messaging problems**

- 'Technical Health Monitoring & Engineering Approval' / 'Awaiting Technical Sign-Off' / 'Engineering Approved': heavy, and repeated in the H1 and H2.
- 'API Latency SLAs, adapter error rates, retry backoff policies, and consent telemetry.'
- 'Implement bounded exponential backoff with jitter and duplicate fingerprinting.' / 'circuit breaker tripping to Dead-Letter Queue (DLQ)' / 'cryptographic audit hashing': unexplained engineering jargon.
- 'Live AI Watchdog Observation': the data is not live.
- 'tags branch fix/bounded-crm-retries, and launches AIAE Chat': describes things that never happen.
- '12:00-14:00 UTC': should be local market time.
- …and 1 more (see design/audit_and_domain.json)

**Broken or buggy**

- 'Approve Technical Plan & Start Working on v2' (approve-technical, 5081) sets approvals.technical and proposal.status='approved', but it does not create the v2 working revision, does not invalidate or start work, posts no chat message and does not navigate. The notice 'Technical plan approved! Opening AIAE Chat to begin working on v2' is false.
- Approval logic disagrees with screen 28: there, approving the same plan increments the revision and jumps to step 6 (4946-4967); here nothing happens.
- The approve button stays enabled after approval (label changes to '[check] Technical Health Plan Approved'), so repeated clicks add duplicate audit entries.
- 'Request Technical Changes' (5083) sets reviewRequest={key:'technical', text:'Please revise retry ceiling from 3 to 5 attempts with jitter.'}, but #j-request is emptied for step>=39 (4881). Nothing appears, so it is a dead button. The hidden request then leaks to screens 26-28 as a pre-filled 'Request changes' form, blocks other approvals (4986), and on submit wipes the build and UAT state (2302, 2255-2266).
- Duplicate heading: the H1 and an inline H2 with nearly identical text.
- Inline styles (4437-4453) bypass the design system and the shared .j-obs-box styles used on screen 28.
- The chat is forced closed on entry (4916) and the floating reopen button is suppressed (4879), but approval sets chatOpen=true and only re-renders the stale seeded chat.
- document.title 'AIAE | Review Technical Health' doesn't match the H1.
- …and 1 more (see design/audit_and_domain.json)

**Product-owner feedback that applies**

- Modern professional app: needs real dashboard visuals, not tables with emoji headings.
- Clean the messaging everywhere: engineering jargon, false 'live' and 'launches chat' claims.
- Meeting: 'connect live system for monitoring -> manage live updates'.
- Meeting: avoid screens too busy with delivery information.
- Meeting: source & monitoring controls.

**New title and main button:** "System health" → **Review fix proposal**

## Old screen 30 — Business Campaign Monitoring & Approval

**Verdict:** merge · **Redesigned as:** S40 Campaign performance

**What it showed**

Full-width centre with the chat hidden. H1 'Business Campaign Monitoring & Approval', then a duplicate inline H2 '[chart emoji] Business Campaign Monitoring & SalesOps Approval' with the muted text 'Lead progression velocity, consent attainment, advisor qualification rates, and campaign ROI.', plus a pill 'Awaiting Business Sign-Off' or '[check] SalesOps Approved'. Then: a stats strip Active Leads '240 (186 Consented)', Consent Rate '77.5% (Guarded)', Advisor Handoffs '42 (34% of active)', Avg Qual Cycle '2.3d (down 15% cycle)'; an inline-styled callout '[bulb emoji] Live AI Campaign Observation: Inbound Intent Attribution Delay — Advisor queue audit reveals 22% delay validating intent sources. 54 inbound leads held in review queue lack clear campaign source attribution...'; an H2 'Campaign Performance & Intent Telemetry' with a table (Lead Intake Volume / Advisor Qualification Handoff / Campaign Attribution 68% web, 22% partner, 10% direct, each with a SalesOps Recommendation); an H2 'Proposed Business Campaign Plan · Target v2' with a table (Priority / Action / Business Owner / Completion Evidence: intent score breakdown in advisor cards; 'one-click consent re-confirmation outreach for the 54 held leads'; weekly velocity review). Buttons '[chart emoji] Approve Business Plan & Start Working on v2', 'Request Business Changes', 'Monitoring Overview'. Footnote: 'Approval records formal SalesOps sign-off, tags branch feature/advisor-intent-cards, and launches AIAE Chat...'

**UI gaps**

- No funnel visualisation of capture -> consent -> score -> nurture -> advisor handoff -> appointment or policy.
- No breakdown by market (Japan / India), channel, product (term life, medical, savings), segment or campaign. Attribution is a single sentence in a table cell.
- No trend over time and no comparison with the previous version or a target.
- 'Campaign ROI' is promised in the subtitle, but no ROI, cost-per-lead or conversion value is shown.
- No advisor-side metrics: time to first advisor contact, acceptance rate, appointments booked.
- The plan is a static table: no expected impact estimate, no compliance review gate, no affected requirements.
- Approver roles are hard-coded ('SalesOps Lead', 'Campaign Manager', 'Business Owner') with no SSO identities.
- It is a separate screen from the overview, and there is no visible chat entry point.

**Messaging problems**

- 'Business Campaign Monitoring & SalesOps Approval' / 'Awaiting Business Sign-Off': heavy, and duplicated in the H1 and H2.
- 'Lead progression velocity, consent attainment, advisor qualification rates, and campaign ROI.'
- 'Avg Qual Cycle 2.3d (down 15% cycle)', 'Intent Telemetry', 'multi-touch intent scoring breakdown', 'Inbound Intent Attribution Delay': jargon.
- 'Live AI Campaign Observation': not live.
- 'Implement one-click consent re-confirmation outreach for the 54 held leads': compliance-sensitive. Contacting leads who lack valid consent in order to ask for consent needs a lawful basis under Japan's APPI and India's DPDP Act, but it is presented as a routine one-click action with no compliance gate.
- 'tags branch feature/advisor-intent-cards, and launches AIAE Chat': does not happen.
- …and 1 more (see design/audit_and_domain.json)

**Broken or buggy**

- 'Approve Business Plan & Start Working on v2' (approve-business, 5082) records an approval but creates no working revision, starts no work, posts no chat event and does not navigate. The notice 'Opening AIAE Chat to begin working on v2' is false. The button stays enabled, so repeat clicks add duplicate audit entries.
- This disagrees with the screen-28 approve path, which increments the revision and jumps to step 6 (code view).
- 'Request Business Changes' (5084) sets a hidden reviewRequest with the canned text 'Please include broker partner source attribution in the advisor queue.'. It never renders here because #j-request is blanked at step>=39 (4881). It then leaks to screens 26-28 and blocks approvals (4986).
- Numbers disagree with screen 28: consent rate 77.5% here (4484) vs 78% there (4367).
- Duplicate H1/H2; inline styles (4477-4493) instead of the shared components.
- The chat is forced closed and the reopen button is suppressed (4879, 4916).
- document.title 'AIAE | Review Business Results and Plan Changes' doesn't match the H1.

**Product-owner feedback that applies**

- Lead Nurturing Systems described by market, features and flow: performance should be broken down along the same tags.
- Modern professional app: needs a funnel and breakdown charts.
- Clean the messaging everywhere.
- Meeting: 'connect live system for monitoring -> manage live updates'.
- Meeting: avoid screens too busy with delivery information.
- Japan POC / India pilot context: market split is missing.

**New title and main button:** "Campaign performance" → **Review recommendation**

## New screens with no old equivalent

- **S13 Approvals inbox.** Decisions waiting for you, and for others, across the workspace.
- **S37 Hand over (Japan POC) / Go live (India pilot).** Restores the retired user-testing sign-off, handover and connect steps.
- **S42–S45 Change workspace.** Restores the retired change and live-update steps: scope by chat, build and test, user check, then release or roll back.
- **S47 Workspace settings.** People, roles, approvers and SSO groups (the login management discussed in the 2 Oct meeting).
