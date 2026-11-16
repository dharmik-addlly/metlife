# Page 02 — project workspace / landing

Status: **complete**. Approved implementation and independent source/browser verification passed on 13 November 2026.

Approval recorded 13 November 2026: the user said **“implement the plan”**, explicitly selecting the shared-scope section. This approves P02-01–P02-07 and the stated shared branding/project-navigation boundary. GPT-6 Sol implements; GPT-6 Astra independently verifies. Page 03 remains unapproved.

Reviewed 13 November 2026 by GPT-6 Astra, after Page 01 passed its completion gate. Scope is `systems.html`, its first-time/returning/empty/loading/error presentations, visible workspace shell and immediate outgoing links. No destination-page implementation or analysis is included.

The platform is **AIAE Lead Management**, applicable across markets. The **Japan lead-management POC** is the project/application it builds. Existing India project data remains valid. Japan-specific validation scope is not a Japan-exclusive platform purpose.


User wording correction, 13 November 2026: portray how the platform works naturally. Do not use **“example”** to label the Japan POC, its project navigation or business outcomes. Use **Project: Japan lead-management POC** and **Open project**. Keep necessary authentication/sample-data disclosures concise, without repeating demonstration terminology throughout the product UI. The wording correction itself was not implementation approval; the subsequent approval is recorded above.

## Evidence from the authoritative sign-off

Source: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`. IDs and printed pages disambiguate combined HTML source lines.

| Section | Relevant requirement |
|---|---|
| `#SAD-04`, p62, line 7473 | “The interface calls a systems record a project”; a workspace bounds access to its projects/data. |
| `#SAD-PLATFORM-OVERVIEW`, p45, line 7449 | Separate engineering platform and generated Japan application. Workspace supports requests, projects, context, versions and code review. |
| `#TDD-AGENT-MAP`, p94, line 7562 | Context → Requirements → Design and plan. Permitted sources, explicit missing-input owners, expected results, data contracts and required named human decisions. Missing information holds affected work. |
| `#TDD-STAGE-CONTRACT`, p95, line 7562 | Build → Development checks → Handover. Formal MetLife QA/UAT and acceptance follow handover. Planned checks do not substitute for actual execution. |
| `#PRD-platform-scope`, p36, line 7429 | Enterprise architecture/approval and identity validation belong to MetLife. Required POC human gates remain; do not remove them with excluded enterprise approval administration. |
| `#MASTER-responsibility-overview`, p5, line 7368; `#PRD-scope`, p37, line 7429 | No production release/monitoring in the agreed engagement. Uploaded approved business/technical results can support human-reviewed improvement recommendations. |

These requirements do not prohibit business-outcome metrics in the generated application. Preserve useful sample data and interactions; correct claims that imply actual operational observation or completed delivery.

## Baseline and what to preserve

The existing page supports a useful first-time introduction and returning project portfolio, workspace-filtered records, create/continue links, search and stage/journey/channel/owner filters, cards/table layouts, an explanatory sheet, loading/error/empty states, required-review links and a mobile layout. Keep those capabilities, existing sample projects and underlying IDs/data. Keep MetLife visual styling and accessible controls.

Rendered findings:

- First-time: old platform name and “Design, deliver, and monitor” promise; seven-step tutorial ends “Build, test and release.” Tutorial also assigns context approval to the Data Owner without reference to the configured named reviewer.
- Returning: two Japan fixture records; one is displayed as “Healthy,” “In use,” with **332** handoffs over “30 days,” an algorithmically generated trend, and **Check monitoring** as the next action. Some sample labels are present, but health/running/time-window claims remain more specific than the evidence supports.
- Progress says “Data · Stage 3 of 12” and 19%, inherited from the older lifecycle. The new introduction must not imply that this legacy stage count is the approved workflow.
- Header, navigation, browser title, search and row/table labels use the old platform name and “systems.” Workspace tooltip says “Region fixed by your sign-in,” which conflicts with the now explicitly simulated entry and preserved project links.
- First-time and returning layouts are readable at 1440 × 900 and 390 × 844, without horizontal page overflow. Mobile intentionally scrolls; the Continue title truncates within its card rather than overflowing.

Relevant source locations: `assets/js/pages/systems.js:22` (tutorial), `:109` (preparation), `:123` (welcome), `:145` (KPIs), `:183` (cards), `:213` (table), `:254` (portfolio), `:347` (help sheet); `assets/js/shell.js:261` (brand), `:262` (workspace tooltip), `:289` (workspace navigation); `assets/js/data/tour-steps.js:42` (T03–T06).

## Approved changes implemented

| ID | Change | Preserve / boundary |
|---|---|---|
| P02-01 | Use **AIAE Lead Management** for platform branding and **Lead-management projects** / **Projects** for the portfolio, navigation, controls, table caption and runtime title. Use **New project** and **Create a project** for the existing creation link. | Keep `systems.html`, internal record keys and existing routes. Do not rename stored data or turn the platform into a Japan-only product. |
| P02-02 | Replace the seven-step tutorial with **Context → Requirements → Design & plan → Build → Development checks → Handover**, using the existing illustrated layout. Include named human review where required and a clear note that MetLife owns formal QA/UAT/acceptance after handover. Describe screen/data design and component notes, not automated enterprise architecture approval. | Keep the welcome view and “How AIAE works” sheet. This changes explanations only, not the global workflow engine or other pages' gates. |
| P02-03 | Update preparation guidance to permitted documents, approved test data/field mappings, consent/business rules and supplied API contracts where relevant. Explain that users can start with partial inputs but unresolved required information holds affected work. | Keep the compact checklist; do not invent mandatory upload fields or globally block starting a request. Existing model outputs are inputs, not newly trained models. |
| P02-04 | Preserve business metrics, but label them honestly: **Projects with outcome data** instead of “In use”; **Advisor handoffs** with a concise **Sample data** disclosure instead of unsupported observed “last 30 days”; **Business outcomes** instead of “Healthy.” Keep the **332** sample count and other fixture data. Label any retained generated sparkline **Illustrative trend**, not observed weekly activity. Qualify fixture descriptions that currently say they are running. | No deletion of Japan project outcomes or underlying records; no live telemetry integration. This is platform-versus-generated-application presentation, not a prohibition on business reporting in generated applications. |
| P02-05 | For a card/row with outcome data, replace **Check monitoring** with **Open project**, linking to its existing `system.html?sys=...` overview. Keep genuine current-stage next actions and required-review links. Remove the legacy “Stage X of 12” claim; retain current-stage display, and keep the existing progress display under the concise sample-data disclosure, rather than implying validated delivery. Do not call a fixture “AIAE working” solely because AIAE owns its next step; use **Next: AIAE** unless an actual simulated run is active. | Apply equivalent wording in cards/table/Continue/recent-items as needed on this page. Preserve stored status/checkpoint/progress values. No global lifecycle rewrite, no removal of operations or approval destination pages. Those receive separate review. |
| P02-06 | Identify **Project: Japan lead-management POC** separately from platform capabilities. Align this page's T03–T06 tour context/narration with the Japan project and approved six-stage explanation. Explicitly mark error/loading demo states where wording might otherwise imply a real service request. | Preserve other market fixtures and explicit links. Limit tour changes to this page's onboarding steps; later chapters await their page reviews. |
| P02-07 | Align visible shared header/workspace navigation wording: platform name, Projects/Recent projects, selected workspace and project search. Replace false sign-in validation/locked-by-identity wording with selected-workspace context. | Keep the workspace indicator and navigation; do not add a workspace switcher, role manager or permission bypass. See the explicit shared scope below. |

### Approved introductory copy

- Heading: **Create your first lead-management project**.
- Description: **Turn business requirements into a reviewable application with AI assistance and human approval.**
- Context label: **Project: Japan lead-management POC**.
- Primary action: **Create a project** (existing `new-system.html?step=start` route).
- Returning heading: **Lead-management projects**.
- Returning description: **Review projects in this workspace, their current stage and the next action needed from you.**
- Process note: **AIAE prepares the application and development-check evidence for handover. MetLife owns formal QA, UAT and acceptance after handover.**

### Approved shared scope

The brand/header/workspace navigation is rendered by `assets/js/shell.js`, while runtime titles/route labels come from `assets/js/core.js`. Page 02 approval includes correcting shared static platform branding and project-navigation labels, plus the misleading workspace tooltip. Those shared labels may appear on other pages; their bodies, workflows and data remain untouched. Page-specific status/metric presentation must not change the shared lifecycle engine or mutate fixtures. If a shared recent-item renderer changes project status wording, apply only the agreed presentation meaning and retain links/data.

Likely files: `systems.html`, `assets/js/pages/systems.js`, small layout adjustments in `assets/css/pages/systems.css` for six steps/clear metric captions, narrowly scoped shell/core label handling and T03–T06 in `assets/js/data/tour-steps.js`. Any checker that bans the word “project” on this screen must be reconciled with the explicit p62 terminology, without weakening unrelated checks.

## Browser evidence and interaction checks

Installed Edge, isolated local `file://` preview, using the existing smoke helper. No server, external account request or application edit was needed for review.

- Desktop: [first-time](evidence/page-02/desktop/systems_html_reset_1_firstrun_1_u_1_coach_0_1440.png), [returning](evidence/page-02/desktop/systems_html_returning_1_coach_0_1440.png), [empty](evidence/page-02/desktop/systems_html_sim_empty_coach_0_1440.png), [loading](evidence/page-02/desktop/systems_html_sim_loading_coach_0_1440.png), [error](evidence/page-02/desktop/systems_html_sim_error_coach_0_1440.png).
- Mobile: [first-time](evidence/page-02/mobile/systems_html_reset_1_firstrun_1_u_1_coach_0_390.png), [returning](evidence/page-02/mobile/systems_html_returning_1_coach_0_390.png).
- All seven baseline renders passed existing self-tests with no runtime/network errors, missing controls/links or horizontal page overflow. These tests establish current rendering, not sign-off alignment.
- Interaction probe: unmatched search correctly shows no-results state; Clear filters restores both fixture records; Table control switches layout and persists the preference; “How AIAE works” opens/closes its sheet; simulated error Retry returns to the list. Outgoing create/continue/project/review links were inspected without reviewing their destination pages.
- Raw results: [desktop](page-02-desktop-baseline.json), [mobile](page-02-mobile-baseline.json), [interactions](page-02-interactions.json).

## Approval gate and later verification

- User approval: **received**, 13 November 2026, for P02-01–P02-07 and stated shared-label scope.
- Implementation: **complete**, by GPT-6 Sol; independent verification **passed**, by GPT-6 Astra.
- The approved scope was verified against the sign-off and user corrections, including six-stage explanation, sample-data/metric presentation, unchanged fixture counts/data, filtering/clear, layout persistence, help sheet keyboard behavior, navigation targets and shared labels.
- The next page after Page 02 completion is the existing creation entry, `new-system.html`; it is not analyzed here. Final whole-app verification remains pending sequential page completion.

## Completion evidence — 13 November 2026

Implemented files: `systems.html`, `assets/js/pages/systems.js`, `assets/css/pages/systems.css`, `assets/js/shell.js`, `assets/js/core.js`, `assets/js/data/tour-steps.js`, `dev/check.js`, and `dev/blueprint-alignment.test.js` (all under `metlife-lead-nurture-aiae`). Shared changes are presentation labels and the scoped portfolio title; no lifecycle, fixture or destination-page body changes were made for Page 02.

Independent checks: **11 groups passed**, with no runtime errors or external requests. [Runner](evidence/page-02/verify-projects.cjs) and [results](evidence/page-02/verified/results.json) cover first-time/returning content, unchanged project data and 332 handoffs, filters and no-results reset, persistent cards/table selection, help sheet keyboard containment/Escape focus restoration, create/review links, outcome-project Continue/overview links, shared labels, desktop/mobile empty/loading/error states, T03–T06 wording and the Page 01 regression. The existing tour inclusion list exposes T03; T04–T06 remain dormant definitions, verified from source without changing tour inclusion.

Visual inspection at **1440 × 900** and **390 × 844** confirmed readable content and no horizontal page overflow. The mobile named-review badge initially collided with Requirements; the final responsive rule places badges below their stage name. [Desktop introduction](evidence/page-02/verified/first-time-desktop.png), [returning](evidence/page-02/verified/returning-desktop.png), [table](evidence/page-02/verified/table-desktop.png), and [corrected mobile introduction](evidence/page-02/verified/firstrun-1-mobile.png) preserve the evidence. Mobile and the full introductory page intentionally scroll vertically.

Verification also corrected a stale search footer and a tour note promising a nonexistent download control. After the isolated mobile correction, the runner's `--remaining` mode retained seven already-passed groups and reran the mobile group plus remaining checks; unrelated passing groups were not repeated. [Page 01 regression](evidence/page-02/verified/entry-regression.png) confirms its document height remains exactly **650px at 1280 × 650**, with current platform/project wording intact.

Sol's syntax checks, the focused workspace/region alignment test (**1/1**), and `node dev/check.js` (**0 errors, 0 warnings**) passed. Astra independently checked the source boundary and `git diff --check` (clean).

Limits: this is a local Edge prototype verification with simulated data. It does not certify live identity, external services, production monitoring, MetLife QA/UAT or destination pages. Later page bodies and later tour chapters remain subject to their own sequential reviews. Page 03 implementation is not approved.
