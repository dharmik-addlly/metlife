# Lead Management — standalone prototype

This folder contains the standalone Lead Management application. Its sign-in artwork, page headers, dashboard cards, lead register and review queue follow the local Japan lead-nurturing frontend. Primary navigation follows the Japan workspace: Dashboard, Leads, Agents, Campaigns, Human reviews, Analytics and Settings. Each lead shows its journey. Open the email library from Campaigns and advisor allocation from Human reviews or the lead’s handoff.

## Open

For a first visit, use the [four-page user handoff guide](Lead%20Management%20Handoff%20Guide.pdf). It includes sign-in details, a simulator exercise, worked customer scenarios and a screen directory.

Double-click **index.html** in Chrome or Edge. No installation, build, server, or network connection is needed. Copy or share this entire folder; all runtime assets are included locally.

Use the floating **Demo Tour** button to start the guided walkthrough. Sign in and use the application's own navigation to explore independently.

- The app opens at sign-in. Expand **Demo accounts** for sample Admin, Manager, Reviewer, and Viewer sign-ins. All use the sample password `Demo123!`.
- Aiko Tanaka (`advisor@example.test`) is the assigned reviewer for the sample decisions. The other Reviewer, Manager, Admin, and Viewer accounts can inspect the queue. Sign in as `admin@example.test` with `Demo123!` and open **Users** to create accounts with individual passwords and roles, reset passwords, or change access. Accounts are stored in this browser. The assigned reviewer also has sample operation and settings permissions for the end-to-end walkthrough.
- The signed-out Demo Tour shows sample screens. In its Existing customers chapter you can prepare a brief, assign an advisor and enter an outcome using an isolated example. The prototype checks access in the browser and records the signed-in actor with decisions. A connected candidate requires server-side session and permission enforcement.
- Changes are saved in this browser, independently of the AIAE engineering workspace. Use **Settings → Reset sample workspace** to restore the bundled records, or **Export workspace** to download your edited state for testing.

## Stakeholder review

To try the email workflow, open **Leads → New enquiry → Create demo leads**, choose **S3 · Senior**, and generate one lead. Open **Emi Mori** and choose **Demo simulator**. Simulate marketing permission and follow the action for each stage. Once the email is sent, try an open, a product click, or a consultation booking. The lead history records the simulated steps. For an imported or manually entered enquiry, **Create practice lead** starts a separate example. All email and agent activity runs locally.

Start with **Demo Tour → Stakeholder walkthrough**. Use **Next** to run the worked example or enter your own brief, handoff decision and outcome in Haruka’s chapter. The chapter selector also opens each case directly.

| Case | What to inspect | Expected outcome |
| --- | --- | --- |
| Haruka Ito · existing customer | Recorded policy and source, servicing permission, recorded premium concern, suggested retention conversation, suggested advisor question and G4 decision | The matched advisor receives the brief with the original servicing owner. A held brief stays unassigned. |
| Yuna Mori · agent referral | Verify 0.82 against extract row 18, return the referral at G4, then follow the stalled underwriting application | The introducing Tokyo advisor owns the follow-up. Completing it records the result and leaves underwriting pending. |
| Maya Sato · young professional | Quote answers, permission evidence, S1 persona baseline, 92% classification confidence, G1 revisions, follow-up approval and G4 assignment | Two sends and a product click raise the score from 0.40 to 0.70. G5 promotes Maya and G4 records the advisor and response deadline. |
| Keiko Jozuka · dormant lead | Inactivity evidence, supplied P2 segment, G3 restart decision, G1 email review and a consultation booking that raises the score from 0.46 to 1.01 | The booking requests G4 review. The advisor records first contact, an application and a **Not ready** outcome with a reference. |

The Japan baseline comes from the local lead-nurturing review screen, dormancy agent and email template seed. The master blueprint’s JP-16 through JP-20 cover revival eligibility, supplied-score routing, consultation events, reviewed handoff and outcome history. New workspaces use supplied scores. The assigned reviewer verifies a replacement for a missing or disputed result against its source. Existing saved scoring preferences are retained. The Maya and Keiko reference chapters use Japan engagement scoring; operators can also select it in Settings. Campaigns → Email templates contains 30 Japan reference templates with Japanese source subjects and plain-text bodies. English bodies are sample copy. G1 can select a template or compose a fresh message. Settings controls each scenario’s baseline, handoff threshold, cadence, contact cap and drafting policy. The simulator records opens, product clicks, consultations and other signals against the delivered message.

The referral demo maps AG-JP-002 to the Tokyo advisor and AG-JP-014 to the Osaka advisor. Unmapped or ineligible sharing agents keep the handoff on hold. The prototype flags pending identity or underwriting checkpoints after 48 hours and lets the operator assign a dated follow-up to the accountable advisor. These identifiers and timing are demonstration assumptions.

## Dashboard counts

**Total Leads** counts lead records after duplicate merges. **Active Leads** counts work in progress, including scheduled contact, advisor follow-up and open applications. Leads waiting for review, on hold, suppressed or closed are excluded. **Awaiting review** counts open source verifications and G1–G5 decisions for leads, campaigns and customer briefs. **Waiting for action** counts leads held for allocation or assigned and awaiting first contact. **Advisor handoffs** counts lead assignments and existing-customer briefs delivered to an advisor. Recording a customer follow-up outcome leaves the policy sales count unchanged.

## Reusable data

The application includes all 4,410 intake records from the four supplied synthetic workbooks, 26 generated end-to-end workflow scenarios, seven applications and two post-sale journeys. All 30,100 analytics events are retained in the reusable data pack; uniquely matched events appear on their leads. Lists and operational queues are paginated and searchable.

The standalone workspace uses English for testing. Imported contacts have numbered display aliases, and their enquiry notes and prefectures are shown in English. Source workbook values remain available in the raw record data.

See [data/README.md](data/README.md) for the canonical JSON, CSV tables, source workbooks, data dictionary, source-quality cases, evidence rules and reproducible generator. Source-derived records and generated scenario evidence are distinguished, with workbook/row traceability. Source scores and permissions are never silently invented.

## Guided demo

The product shows a branded startup screen and progress feedback for sign-in, navigation, form saves, workflow actions and exports. Pending operations block repeated clicks; saves wait for browser persistence before returning control. Loading errors release the controls, and startup errors offer Retry. The Lead Journey also shows progress when submitting practice forms. All operations still use local data and simulated external services.

**Demo Tour** offers three walkthroughs.

- **Stakeholder walkthrough** follows Haruka from policy evidence to a retention handoff, Yuna from score verification through referral return and underwriting follow-up, Maya from quote through two emails and borderline-score review to advisor assignment, and Keiko from inactivity checks through G3 revival, G1 content approval and G4 advisor acceptance. Choose a chapter to start with a particular case. Keiko uses a generated P2 segment and a 180-day demonstration cutoff. The last two steps show Keiko’s application and her recorded decision to defer. All four cases run on isolated sample records. The 180-day default matches the local Japan prototype. Settings can change the interval for the signed-in workspace.

- **Demo Tour** follows a new enquiry through permission, review, advisor contact, application and outcome. It covers all seven lead journeys and shows how to work with an existing customer, prepare an advisor brief, hand it off and record the outcome. Jump to **Existing customers** in the chapter selector to see that flow.
- **Lead Journey** demonstrates the supplied-score integration in 57 guided stages (including optional alternate cases). Select sidebar sections and lead records, enter enquiry details and consent evidence, complete persona/content reviews, and accept an advisor handoff. Each stage explains where to navigate, what to enter, what to submit and what changed. Forms include suggested sample values; you can edit contact details, evidence, messages and notes. Route-defining answers are validated to keep this sample journey consistent. Click the highlighted navigation or save action, or use Next. Back retains your entries; Restart clears the practice entries. The tour uses isolated records and mock external events/scores, leaving the saved workspace intact.

- **Back / Next** moves between screens with a spotlight and progress indicator. Workspace edits stay intact as you move through the guide and reload the app.
- The **chapter selector** jumps to a topic. **Tour options** offers restart and spotlight controls.
- **Hide** closes the panel for free exploration. The floating **Demo Tour** button resumes it. **Tour options → Restart from the first step** restarts the walkthrough. **Finish** ends the guide.
- **Page Down / Right arrow** advances; **Page Up / Left arrow** goes back; **Home** restarts; **Esc** hides the guide; **Alt+Shift+T** toggles it. Navigation shortcuts do not interfere with typing in fields.
- Tour links retain their step in the URL, so a specific step can be shared or reopened locally.

The records come from the supplied synthetic workbooks and generated workflow fixtures. Messages, model calls, service integrations, authentication, and policy outcomes are demonstrations, not connected production operations.

## Optional local hosting

From this folder run `python -m http.server 5176 --bind 127.0.0.1`, then visit `http://127.0.0.1:5176/`. Any static host can serve this folder as its document root.

## Verification

With Node.js 22+ and Chrome or Edge installed:

```sh
node --test --test-concurrency=1 dev/*.test.js
```

The checks open the independent copy over `file://`, cover desktop and mobile layouts, walk all three tours through Finish, and exercise the Japan lead journey through reviews, consent, handoff, and a simulated sale. They also check that old India URLs open only the Japan product. The copied runtime retains shared sample models needed by the preview; the loader includes only the Japan preview page and its dependencies.

## Hosted Japan screen review

The comparison covered Restricted Access, Login, Signup, Dashboard, Leads, Lead Detail, Agents analytics, Campaigns / Batch Processing, the HITL Review Queue, Review Detail, Analytics, Activity, Profile and Settings. Hosted data was viewed through the UI. Local reports use the prototype’s own records and timestamps.

| To inspect | Open in this prototype |
| --- | --- |
| Daily intake, review backlog and scheduled contact | Dashboard |
| Current agent, scenario, score, sorting and selection | Leads |
| Human gate, message history, scores and simulator | Leads → select a record |
| Scenario batches, pipeline health and activity export | Campaigns for batch runs, Agents for activity reports |
| Filtered decisions, draft comparisons and grouped email approval | Human reviews → open a pending review or select visible email drafts |
| Japanese reference copy and editable English drafts | Campaigns → Email templates, or G1 review detail |
| Scenario progression and source-to-sale reporting | Analytics |
| Searchable review and agent history | Dashboard → All activity |
| Account details and display name | Header profile control or Settings → Open profile |
| Create 1–10 demo leads for a chosen scenario | Leads → New enquiry → Create demo leads |
| Intake mode, quiet hours, dormant scan and per-scenario rules | Settings |
| Staff accounts, roles, activation and access history | Users (local Admin account) |

The hosted access password applies to the Azure deployment. The standalone file uses local demo accounts. EN / JP switches common interface labels. Lead evidence, entered content and tour narration retain their authored language. Dormant scans and due timers run once per minute while an authorized operator has the workspace open, with an additional check on tab return. The configured scan interval and candidate limit apply. Quiet hours use the configured Japanese demo clock. Agent reports measure recorded workflow actions and failures. Server execution latency and live delivery require a connected deployment.
