# Product-owner feedback — round 2 (5 Oct 2026) and the resulting design changes

**Binding.** This overrides APPROVED_PLAN.md and the design docs wherever they differ. CONTRACT.md §0 items 11–18 summarise it.

## What the product owner said (translated and condensed)
1. **First screen when I have no systems.** It must be visually appealing and show, as a picture, what happens when you create your first system: you upload these things → the system chats with you to ask for what's missing → it analyses everything and builds a context package → then everything else happens. A first-time user should see this and know what to prepare.
2. **First screen of "create".** A checklist of what to provide for a lead management system (never "project"): the brief, chat documents, transcripts, BRDs, data sources, the lead management workflow. The user may provide all of it or only some.
3. **Before repository settings.** The wizard should also ask, following the discovery questionnaire: your data sources, your channels, your scenarios. If there are specific documents for any of these, upload them there.
4. **After creation, never code.** Show a screen where AIAE confirms its understanding of the uploaded documents: "You gave me these. After reading them, this is what I understood, and I've verified these points. To build the whole system I also need this additional information." That screen has a **secondary checklist** of what to upload next. When the user says "I've finished uploading everything", the **chat** opens, centre stage, and asks the questionnaire one question at a time.
5. **Explorer.** No code while we're still building context. It has two parts: what you have given us (inputs), and what AIAE has designed so far. Artifacts appear one by one as AIAE creates them.
6. **Show the story stage by stage.** First the user added these, then this happened, then these were created. Context comes first. Then the artifacts: build plan, architecture diagram, database design, data mapping. Then finally the HTML prototype, which the user actually opens. The prototype is not shown inside the app. The user clicks "HTML prototype is ready — view the prototype", and it opens in another tab from a local hosted link.
7. **System home is card-based.** It has a card for the requirements you gave, a card for the context package AIAE created, and a section for what AIAE designed (architecture diagram, database design and the rest). The prototype gets its own "View prototype" card.
8. **Chat sessions must be visible and intuitive inside the system.** Show which chat sessions happened, what each one was about, and what came out of it. Today they are hidden behind a history icon.
9. **Focus.** Context design and artifact design come first. Code comes at the very end.
10. **Prototype iterations by chat.** Once the prototype exists, show how the user asks for changes in chat and how that produces new prototype versions (v1, v2, v3).
11. The application build after prototyping (sandbox set-up and so on) is mostly fine. **The part before coding needs the most design work.**

## Design changes

### A. systems.html: first-time / empty workspace ("Start here")
The page has three blocks, top to bottom.

**1. Hero.** Title "Create your first lead management system". Subtitle: "AIAE turns what you already have (briefs, BRDs, transcripts, data sources, your lead management workflow) into a tested system, and you approve every step." Primary button **Create a lead management system**; secondary **Take the 2-minute tour**.

**2. "How it works" visual journey** (`data-tour="how-it-works"`). A horizontal, illustrated flow of 7 steps. Each step has an icon or mini-illustration, a number, a title and one line of description. The steps are grouped under three bands, **Discover · Design · Build & release**, with a "You approve" marker at each gate:
1. **Upload what you have.** Brief, BRD, meeting notes and transcripts, data sources, your lead management workflow.
2. **AIAE confirms what it understood.** It shows what it found in your documents and lists what's still missing.
3. **Chat to fill the gaps.** AIAE asks one question at a time.
4. **Context package.** AIAE writes the context summary and requirements; the Data Owner approves.
5. **AIAE designs the system.** Data mapping, database design, architecture diagram, build plan.
6. **Clickable HTML prototype.** Open it in a new tab, ask for changes in chat, and each change becomes a new version.
7. **Build, test and release.** Sandbox build, tests, user testing, hand over, then monitoring.

At ≥1280 it is horizontal with connectors. At ≤1024 it becomes a 2-column grid with numbered connectors. Subtle motion: steps fade in one by one, and reduced-motion is respected.

**3. Two cards side by side.**
- **"Prepare before you start"** (`data-tour="prepare-checklist"`). A checklist with Must have / Helpful groups.
  - Must have: project brief or BRD; lead management workflow (journeys or scenarios); data sources and field lists; consent and contact rules.
  - Helpful: meeting notes, call transcripts and chat exports; approved message templates; KPIs and baseline; existing test cases.
  - Actions: **Download checklist** (a Blob .txt download) and **Use sample documents**.
- **"Start from a template"**: 3 template cards for the current market.

Returning users don't see this hero. They get the portfolio, with a slim "How AIAE works" link that reopens it as a sheet.

### B. new-system.html: 4 steps (replaces the 5-step wizard)
Steps: `start · setup · people · repository`.

**1. Start: "What do you have?"** (`data-tour="start-checklist"`)
- A compact top card holds the basics: system type (5 compact cards), market (segmented control preselected from the workspace; the other market disabled with a switch-workspace link), and system name (auto-suggested, editable).
- Below it, the **starting documents checklist**, grouped:
  - **Brief & requirements**: project brief; BRD or written request.
  - **Conversations**: meeting notes; call or workshop transcripts; chat exports and emails.
  - **Lead management workflow**: journeys and scenarios; workflow or process diagram.
  - **Data**: list of data sources; field lists or data dictionary; sample records (sample data only).
  - **Rules**: consent and contact rules.
  - **Extras** (optional): approved message templates; KPIs and baseline; existing test cases (Required for the Japan POC: J-01–J-04).
- Each row shows: icon, title, a one-line "why AIAE needs this", a Required / Recommended / Optional badge, and the actions **Upload** / **Describe instead** / **Skip**. File status runs uploading → checking → ready, or couldn't read.
- Right rail: "What AIAE will do with these" (read → confirm understanding → ask about gaps), a readiness count ("5 of 7 must-haves"), and "You can add more later".
- Continue needs at least one file or description.

**2. Setup: "Your lead management setup"** (`data-tour="setup-questions"`). Quick answers that follow the discovery questionnaire (Business · Data · Channels · Scenarios · Handoff · Rules). Each question has chips, a "Not sure — AIAE will ask" option, and an optional **"Add a document for this"** upload.
- Data sources (JP: Newsletter / quote registration (T_YEC_QUOTE_MST), Consultation requests (T_CONSULT_REQ), Seminar inquiries (T_SEMINAR_CONSULT_REQ), Adobe Campaign, Adobe Analytics, Salesforce, Other). Each selected source offers "Upload field list".
- Channels (JP Email active; LINE and SMS shown as "Future"; IN Email, SMS, WhatsApp templates).
- Scenarios and journeys (JP prospect types; IN 7 journeys), with "Upload scenario document".
- Products.
- Where ready leads go.
- Main goal and KPIs.
- A live lead-flow preview on the right updates as the user answers.

**3. People & approvals.** Pre-filled from the workspace.

**4. Code repository (system settings).** Kept as is. Primary button: **Connect and let AIAE read your documents**.

### C. context.html: understanding before chat
Views and labels: `analysis` = **Understanding**, `questions` = **Conversation**, `documents` = **Context package**.

**analysis, while reading.** A brief job shows progress per file ("Reading JP_Consent_Contact_Rules.pdf… 6 facts").

**analysis, done: "Here's what I understood from your documents"** (`data-tour="understanding"`).
- Main area: topic cards (Goal & measures · Journeys & scenarios · Data sources · Channels · Consent & contact rules · Handoff · Tests). Each fact shows a "From document" chip with its source, a **Verified** tick, and **Looks right** / **Correct this** actions. One card highlights the conflict found (quiet hours 21:00 vs 20:00 JST).
- **"What I still need"** secondary checklist (`data-tour="still-need"`), 5 items:
  - consent source for consultation requests
  - approved Japanese email templates
  - handoff field list for Salesforce
  - KPI baseline
  - campaign code master

  Each item has **Upload** / **Describe instead** / **I don't have this**. Uploading flips the item to Covered, with a short "reading" state.
- Sticky bottom bar: "3 of 5 extra items added". Secondary **Upload more**. Primary **I've finished uploading — start the conversation** (`data-tour="finish-uploading"`), which goes to `questions`.

**questions.** The chat is centre stage (as planned): inputs strip, "What I found" summary, one question at a time with quick replies, the "Context so far" panel, and the explorer collapsed. The questions cover only what is still unknown after the secondary checklist.

**documents.** The context package, as planned. Its documents also appear in the explorer under "Created by AIAE".

### D. Explorer drawer (shell)
Three sections/tabs:
- **Your inputs**: uploaded files, described items, answers.
- **Created by AIAE**: artifacts in creation order, each with status and version. Upcoming ones appear greyed as "Next: Data mapping…".
- **Conversations**: chat sessions.

**There is no Code section until the first build exists.** After that, a "Code" section appears at the bottom.

### E. system.html#overview: the System home (card-based hub, the landing page when opening a system)
- **Header**: name, tags, overall %, "Your next step" card with its primary button.
- **Story timeline** across the top: Inputs → Understanding → Conversation → Context package → Designs → Prototype → Build → User testing → Hand over → Monitor. Done / current / upcoming, with dates. Each node links to the place where it happened.
- **Section "Your inputs"** (`data-tour="inputs-cards"`), three cards:
  - Documents you uploaded (6), with file chips.
  - Your answers (12), a session link.
  - Lead management setup (data sources, channels, scenarios summary).
- **Section "Context package"** (`data-tour="context-card"`): one card listing the 6 AI documents, approval status (Approved by Kenji Sato · 5 Oct) and an Open link.
- **Section "Designed by AIAE"** (`data-tour="artifacts-cards"`): cards for Requirements, Data mapping, Database design, Architecture diagram, Build plan and Test scenarios. Each card has a status chip (Not started / Drafting / Draft / Approved / Needs redo), version, approver and an Open link. Cards not yet created are greyed with "Created after …".
- **"HTML prototype" card** (`data-tour="prototype-card"`): a large card with a thumbnail, the current version (v2), and the change summary. Buttons: **View prototype ↗** (opens `prototype.html?sys=…&v=2` in a new tab) and **Request changes in chat** (goes to design.html?view=prototype). Also shows the version list.
- **Section "Conversations"** (`data-tour="sessions-list"`): each session row shows a title ("Context questions — 12 answered"), stage chip, date, outcome ("Created context package v1"), message count and **Open**.
- **Section "Build & release"**: hidden or collapsed until the plan is approved. Then it shows sandbox, tests, user testing and monitoring cards.
- Opening a system from the portfolio, the breadcrumb or "← All systems" always lands here. Never on code.

### F. Prototype: chat-based iterations and a standalone viewer
- **design.html#prototype → "Prototype & versions"** (`data-tour="prototype-versions"`, `prototype-chat`, `open-prototype`):
  - Left: version rail. v1 "First draft from approved design · 5 Oct", v2 "Consent step shows LINE as future · Advisor queue sorted by priority", v3 if requested. Each version has a change summary and a thumbnail.
  - Centre: a chat thread for change requests. The user types, or picks a chip ("Sort the advisor queue by priority score", "Add Japanese copy to the thank-you page"). AIAE replies with a plan ("I'll change 2 screens…"), runs the `design.prototype-revise` job, and creates the next version with a "What changed" list.
  - Right: preview card for the selected version, with a thumbnail, **Open v2 in a new tab ↗** and **Compare with v1** (a list of changed screens).
  - The design review gate approves a specific prototype version.
- **prototype.html (new, standalone page, no app shell).** The generated lead management app itself, as a clickable prototype for `?sys=&v=`:
  - Customer screens: newsletter / quote sign-up form, consent preferences, thank-you.
  - Advisor screens: sign in, lead queue, lead profile with priority explanation, lead management timeline, handoff.
  - Manager screen: campaign dashboard.
  - A slim top banner reads "Prototype v2 · Japan Newsletter Subscriber Lead Management… · Sample data · ← Back to AIAE", with a screen menu and a 日本語/English toggle (Japan).
  - Version differences are visible: v2 includes the requested changes.

### G. Chat sessions model
`sys.sessions = [{id, title, stage, view, startedAt, endedAt, messageCount, outcome, artifactIds:[]}]`.

Sessions are created by:
- the context conversation ("Context questions")
- requirement change requests
- prototype change requests (one per version)
- each Ask AIAE drawer conversation (title derived from the first message)
- change scoping

They show in the explorer "Conversations" section and on the System home. Opening a session opens its page and view, with that thread.

### H. Artifacts registry
`sys.artifacts = [{id, kind:'context-summary'|'source-register'|'journey-map'|'requirements'|'data-mapping'|'database-design'|'architecture'|'build-plan'|'test-scenarios'|'prototype'|'evidence-report'|…, title, stage, version, status:'drafting'|'draft'|'approved'|'needs-input'|'stale', createdAt, approvedBy, href}]`.

Pages and jobs push or update entries when they create something. Checkpoint hooks seed them so fastForward shows the right set. The explorer "Created by AIAE" section and the System home read from it.
