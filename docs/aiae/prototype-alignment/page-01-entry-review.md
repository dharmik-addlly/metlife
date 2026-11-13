# Page 01 — entry / simulated sign-in

Status: **implemented — independent verification passed**. Page 01 is complete; Page 02 requires its own approval.

Approval recorded 13 November 2026: the user said **“implement it”**, approving the current E01–E06 plan, revised market-agnostic copy, Japan example application and stated shared dependency boundary. GPT-6 Sol has been assigned implementation; GPT-6 Astra retains independent verification. This approval does not extend to Page 02.

Reviewed and independently verified 13 November 2026 by GPT-6 Astra, the user-designated planner/coordinator/verifier. GPT-6 Sol implemented the approved changes. Page 02 review begins only after this completion gate.

## User clarification — 13 November 2026

The user clarified that **AIAE Lead Management is a market-agnostic platform**. The **Japan lead-management POC is the example product/application that the platform builds** through the prototype journey. Japan's business context and agreed baseline support the initial validation of the platform's capabilities; they do not define its exclusive purpose. India in the existing prototype is an illustrative example, not itself a product-scope compliance violation. Use Japan for the proposed example application while keeping platform descriptions applicable across markets.

This clarification supersedes the earlier Japan-only platform interpretation in this review. The source document's Japan POC delivery boundaries remain accurately recorded below; they do not restrict the platform's intended market applicability. The clarification itself was not implementation approval; the subsequent **“implement it”** approval is recorded above.

Terminology throughout this review:

- **Platform:** AIAE Lead Management — the workspace and engineering capabilities used to create and revise lead-management applications for different markets.
- **Project/application output:** Japan lead-management POC — the product AIAE builds, from its business requirements through checks and handover. The latest user correction below supersedes earlier “example” terminology in historical planning records.
- **Sample workspace/account:** demonstration context for using the platform. Choosing a Japan workspace or persona does not turn the platform into a Japan-only product.

Keep that platform/output distinction consistent as subsequent pages are reviewed individually. This document authorizes no changes to those pages.

## Scope and baseline

- Prototype: `metlife-lead-nurture-aiae/index.html`, `assets/js/pages/index.js`, page CSS, and the immediate session/navigation dependencies only.
- Authoritative source: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.
- Repository baseline: `575b35e`. Six pre-existing untracked Gantt/questionnaire artifacts were present; they are unrelated and untouched.
- No applicable `AGENTS.md` was found in the checkout or inspected ancestor paths. Ponytail and Sites local-preview instructions were read. User's page-by-page approval requirement controls this work.
- At baseline, no prototype code had been changed. Approved implementation is now in progress; final changed files and verification will be recorded below.
- Next page, after this page is approved, implemented and verified: `systems.html` (workspace landing). Other routes are not reviewed here.

## Authoritative evidence

The source has long combined HTML lines; section IDs and printed page numbers are the precise locators.

| Reference | Requirement relevant to this entry page |
|---|---|
| `#MASTER-executive-overview`, p4, source line 7358 | The document labels the platform under validation **AIAE Lead Management POC** and separately identifies its generated Japan POC output. The generated application is compared with the Japan baseline and 58 UAT cases. User-facing platform naming follows the clarification: **AIAE Lead Management**. |
| `#MASTER-responsibility-overview`, p5, line 7368 | Requirements → design → plan → build → test/review → handover; required named human approvals. Formal MetLife QA/UAT and acceptance follow handover. Uploaded Japan results support human-reviewed improvement recommendations. “No production release or monitoring.” |
| `#PRD-platform-scope`, p36, line 7429 | “Identity registration and enterprise sign-in/role validation are MetLife setup dependencies.” AIAE supplies setup notes; required POC permissions still apply. Required human gates and audit history remain. |
| `#PRD-scope`, p37, line 7429 | This agreed validation engagement uses Japan; validating/delivering additional markets needs separate scope. Approved non-production/synthetic data only. Production operation and platform self-improvement excluded. These engagement limits do not define a Japan-exclusive platform. |
| `#OOS-PRD-scope`, p236, line 7649 | Japan is the sole market in the agreed POC validation; India discovery/localisation/hosting validation/portability are outside that engagement. India sample visuals do not themselves constitute delivery of those excluded activities. |

These are product/scope requirements, not a pixel-level UI specification. Existing branding, layout and working interactions should be retained where compatible. The SSO dependency statement does **not** by itself require deletion of a clearly marked simulated sign-in or sample-account picker.

Interpretation following the user's clarification: the Japan references above describe the initial agreed validation engagement and its example application. User-facing platform naming is **AIAE Lead Management**, with market-agnostic descriptions of its capabilities. Identify the Japan lead-management POC separately as the example being built. Selecting that example does not require deleting India fixtures or preventing use in other markets.

## What already matches

- MetLife branding, legible desktop split layout, responsive single-column layout, primary/secondary button hierarchy.
- Clear sample-data-only/no-MetLife-connection disclosure and explicit statement that the prototype provides no authentication/access protection.
- Document intake, AI assistance and named human decisions in onboarding copy.
- Existing India sample content is compatible with an illustrative multi-market platform. The current example's market is not, by itself, a compliance defect.
- Simulated primary sign-in, alternate-account picker, access guidance and redirect/expired/signed-out/error states are established prototype interactions worth retaining.
- Existing local JavaScript/static-file implementation requires no new framework, service or dependency.

## Findings and approved change set

| ID | Baseline and evidence | Proposed change |
|---|---|---|
| E01 | `pages/index.js:70` presents the India example; `core.js:286–294` makes India the home workspace/hero, and `core.js:1119` forces that workspace on every boot. India is a valid illustration; the user wants the Japan POC retained as the application built in the proposed demonstration. | Keep platform positioning market-agnostic. Propose the existing Japan workspace, Japan example application and Japan Business Owner **Aiko Tanaka** (`u-aiko`) as the default demonstration context. This is selection of an example output, not a restriction of platform capability. The default change was approved and implemented. Preserve other market fixtures, stored systems and explicit deep links. |
| E02 | Page title/header use AIAE Lead Nurturing. Headline at `pages/index.js:36`, step 3 at line 15 and subtitle at line 70 promise monitoring. | Use **AIAE Lead Management** on this entry page, per user clarification. Describe the platform's generation, development checks, review and handover capabilities without restricting it to Japan. Remove unsupported monitoring promises. Keep three onboarding steps; no new dashboard or workflow. |
| E03 | Redirecting copy at line 76 says “Workspace access valid … role checked” despite no authentication request. Help at line 78 commits to production Entra sign-in. | Keep the clearly labelled, market-neutral platform sign-in demo. Replace false validation with “Opening the sample workspace. No identity or permission check is performed in this prototype.” Explain that enterprise identity/sign-in/role validation is a MetLife setup dependency, and required POC permissions still apply. This interaction enters AIAE Lead Management; it does not define authentication for the application AIAE generates. Do not implement real SSO or credential collection. |
| E04 | Account picker lines 21–24 uses India Business Owner and India administrator; these are valid sample personas. | Preserve primary/alternate sample account interaction and existing administrator route. If the preferred Japan default is approved, use Aiko as the standard sample Business Owner and make the read-only administrator's displayed context consistent with the selected sample workspace, without granting new capabilities or removing other market examples. Read-only conversation inspection is not automatically equated with excluded enterprise approval/evidence administration. That destination awaits its own review. |
| E05 | `not-provisioned` and error/expired banners read as actual enterprise checks; line 56 specifically invents a missing “AIAE Administrator” permission. Sign-in actions lines 124–144 do not check the demonstrated missing-access state. | Clearly label simulated access/error/session examples, remove the invented administrator-role requirement, and explain MetLife ownership. In the demonstrated missing-access state, hold entry instead of showing an immediate successful role check; keep access guidance available. This is a prototype state guard, not security enforcement. Preserve retry for the simulated service-error/expired states. |
| E06 | Entry tour step T01 (`data/tour-steps.js:25–29`) names Priya/India; T02 immediately navigates to the India workspace. | If the Japan example default is approved, align only entry narration and immediate next-step destination with Aiko and the Japan example application. Explain that the user is entering AIAE Lead Management to build an example product. Preserve tour entry and navigation. The same platform/output distinction should guide later tour/page reviews, but their content is not changed under this page's approval. |

### Reviewable copy direction

- Page title / heading: **Sign in to AIAE Lead Management**.
- Brand headline: **Generate and review lead-management applications across markets with AI assistance and human approval.**
- Entry subtitle: **Explore the platform with sample data, from business requirements to development checks and handover.**
- Step 1: **Describe your requirements** — “Bring your business requirements, workflows and permitted sources.”
- Step 2: **Generate and check** — “AI agents help design, plan, build and check your lead-management application.”
- Step 3: **Review and hand over** — “Named people approve required stages. MetLife owns formal QA, UAT and acceptance after handover.”
- Current project label, updated by the user's wording correction: **Project: Japan lead-management POC**. Keep the project distinct from platform capabilities without calling it an “example” or adding redundant sample-workspace branding.
- Keep **Try Microsoft SSO (demo)** and **Use another sample account** as market-neutral controls for entering the AIAE Lead Management platform. Suggested helper copy: **“Explore the platform as a sample user. This prototype does not authenticate users or verify permissions.”** Account selection changes the demonstration persona; it is not a market-capability restriction or a sign-in requirement for the generated Japan application. No real identity requests or credentials are introduced.
- Keep the sample-only/no-connections footer. If mentioning post-handover improvement in product copy, describe approved uploaded results and human-reviewed recommendations, never live monitoring or autonomous platform change. The initial validation uses Japan results; that detail need not narrow the entry page's platform description.

### Approved shared dependency boundary

Market-agnostic platform copy is independent of which example application is selected. The proposed Japan example default cannot be made reliable by changing just the subtitle or `ws` query: `core.js` overwrites workspace selection on every destination boot. The approved scope includes the smallest shared home-workspace/default-user/hero change that keeps the selected example context through navigation/reload, plus corresponding sample-person metadata. Do not replace the India lock with a Japan-only platform restriction. Preserve other market fixtures, explicit deep-link targets and existing stored systems; avoid destructive store resets. Check both fresh and previously India-populated sessions. This dependency selects the example application; it does not add or remove the platform's ability to serve other markets.

Likely touched files: `index.html`, `assets/js/pages/index.js`, narrowly scoped defaults in `assets/js/core.js` and `assets/js/data/people.js`, and only the entry/immediate-next-step records in `assets/js/data/tour-steps.js`. Page CSS changes are conditional on an observed regression after revised copy, not an unrequested redesign. Existing tests with India-default assertions must be updated only where this approved default change invalidates them.

The approved shared default change affects landing context and default recovery paths. That boundary was verified during Page 01 implementation; detailed contents, navigation and role behavior of destination pages remain pending their own approval. Do not claim those pages aligned merely because they can load.

## Rendered baseline evidence

Browser: installed Microsoft Edge, isolated headless temporary profile, native CDP through the repository's existing `dev/smoke.js`. Used local `file://` entry as documented by the prototype; no server or external authentication requests. Initial Chrome helper attempts produced no captures; Edge with headless sandbox disabled in the disposable test profile worked. No app/browser configuration was persisted.

- Desktop 1440 × 900: [baseline](evidence/page-01/baseline-desktop/index_html_1440.png). Visually inspected. Existing self-test passes; no console/network errors, dead controls, bad links or horizontal overflow.
- Mobile 390 × 844: [baseline](evidence/page-01/baseline-mobile/index_html_390.png). Visually inspected. Single-column layout, readable controls, no horizontal overflow; primary button is 332 × 44 px. Autofocus scrolls to sign-in, hence the upper brand panel is above the captured viewport.
- Desktop states captured and checked: [missing access](evidence/page-01/baseline-states/index_html_sim_not_provisioned_1440.png), [expired](evidence/page-01/baseline-states/index_html_sim_expired_1440.png), [signed out](evidence/page-01/baseline-states/index_html_sim_signedout_1440.png), [error](evidence/page-01/baseline-states/index_html_sim_error_1440.png), [redirecting](evidence/page-01/baseline-states/index_html_sim_redirecting_1440.png). All existing self-tests pass without console/network errors or horizontal overflow. Text extracted from the rendered DOM confirms E01/E03/E05.
- `#main` exists at runtime. Existing skip-link target is therefore valid; no speculative accessibility fix is proposed.
- Browser interaction probe opened the alternate-account picker and access-guidance dialog, closed them, and clicked primary sign-in. Both dialogs rendered correctly; the busy state appeared and the captured navigation request was `systems` with `ws-in-digital-marketing`. Navigation was intercepted at the entry boundary so the next page was not analyzed. This confirms the India destination is actual behavior, not merely stale copy.

Baseline screenshots/self-tests establish rendering, not compliance with the new master. In particular the old checks do not establish real access enforcement.

## Approval and implementation gate

- User approval: **received**, 13 November 2026, for E01–E06 and the stated shared dependency boundary.
- Prototype implementation: **complete**, by GPT-6 Sol.
- Independent post-change verification: **passed**, by GPT-6 Astra.
- Completion gate: Astra compares source and rendered desktop/mobile page, account picker, guidance, loading/failure/session states and immediate selected-workspace navigation against the approved plan, master and user's market-agnostic platform clarification. Verify that platform capability descriptions are market-neutral, the Japan POC is clearly the project/application being built, and the simulated sign-in is for entering the platform. If the Japan default is approved, verify it without removing other market examples or breaking deep links. Check keyboard focus/cancel/escape, repeated clicks, fresh/stored sessions, reduced motion, no unexpected external calls and no destructive data resets. Verify missing-access demonstration holds entry. Run a meaningful focused regression check for session/navigation logic.
- Any material change beyond this approved plan returns for user approval. Only after verified completion may Page 02 begin. Final whole-app verification remains pending all page gates.

## Implementation and independent verification — 13 November 2026

Implemented E01–E06 in six prototype files:

- `index.html`: entry title and no-JavaScript platform name.
- `assets/js/pages/index.js`: approved market-agnostic headline/subtitle/steps, separately labelled Japan example application, Aiko sample account, honest simulated identity/access/session states, missing-access entry guard and guidance.
- `assets/js/core.js`: Japan default example and user fallback; index-only runtime title; explicit application/workspace links take precedence, otherwise retain a valid stored workspace. Uncreated example links resolve their existing seed's workspace. Returning-session recovery stays within the selected workspace.
- `assets/js/data/people.js`: Aiko default persona, retained India personas and read-only administrator sample context.
- `assets/js/data/tour-steps.js`: T01/T02 narration and immediate Japan destination only.
- `dev/workspace-lock.test.js`: updated regression for Japan default plus preserved sessions, systems and explicit market links.

No CSS redesign, new dependency, authentication integration, seed-version bump, storage reset, unrelated system-data edit or destination-page implementation was introduced. Other pages' older product naming/content remain subject to their own reviews.

Astra independently inspected the complete source diff and rendered desktop/mobile UI, then ran [verify-entry.cjs](evidence/page-01/verify-entry.cjs). All **11 check groups passed**, with no runtime errors or external network requests: exact approved copy/runtime title; account picker keyboard containment/Escape/focus return; access guidance; repeated entry clicks/Japan navigation/reload; original pre-change India session and complete system-data preservation; explicit India/Japan application deep links; existing administrator route; blocked missing-access entry and working guidance; failure/session states with retries; mobile layout and reduced-motion entry; runtime/network checks. [Machine-readable results](evidence/page-01/verified/results.json).

Rendered evidence: [desktop](evidence/page-01/verified/entry-desktop.png), [mobile](evidence/page-01/verified/entry-mobile.png), [account picker](evidence/page-01/verified/account-picker.png), [access guidance](evidence/page-01/verified/access-guidance.png), [missing access](evidence/page-01/verified/not-provisioned.png), [error](evidence/page-01/verified/error.png), [expired](evidence/page-01/verified/expired.png), [signed out](evidence/page-01/verified/signedout.png), [redirecting](evidence/page-01/verified/redirecting.png). Screenshot capture finishes finite entrance animations for stable evidence. Desktop 1440 × 900 and mobile 390 × 844 have no horizontal overflow; full-page mobile evidence includes the existing keyboard-focused skip link.

Sol's focused `node --test dev/workspace-lock.test.js` passed **1/1**; syntax checks passed for changed JavaScript and `git diff --check` was clean. Independent verification found and returned two corrections before passing: runtime title override and workspace resolution for uncreated example links. A duplicate busy-state explanation was removed during source review.

Limits: this remains a static prototype with simulated identity and sample data. Verification of destination routes established only Page 01's immediate navigation/data-preservation boundary; it does not certify those pages' content or flows. The whole-app audit remains pending sequential page completion. No additional implementation is approved by completing this page.

## User correction — hide Page 01 scrollbar, 13 November 2026

**Superseded by the viewport-fit correction below.** The user clarified that actual scrolling was unwanted; hiding its scrollbar did not satisfy that intent. These historical rules were removed.

The user explicitly requested removal of Page 01's visible scrollbar. This authorized a narrow Page 01 correction; Page 02 remains unapproved and unchanged.

Baseline measurement at 1366 × 768 showed the entry exactly fits the document viewport. Shorter desktop and stacked mobile layouts require scrolling because of their content height; the global base stylesheet supplies the visible thin document scrollbar. No unnecessary desktop wrapper overflow was found, so the existing layout and spacing were retained.

GPT-6 Sol added two rules in `assets/css/pages/index.css`, scoped to `html:has(body[data-page="index"])`: `scrollbar-width: none` and the WebKit scrollbar fallback. Only the document scrollbar is visually hidden. Vertical scrolling, content height, keyboard/focus access and nested dialog overflow remain available. No `overflow: hidden` or global scroll suppression was added.

GPT-6 Astra independently ran `node docs/aiae/prototype-alignment/evidence/page-01/verify-entry.cjs --scrollbar`. All **6 focused check groups passed**: desktop 1440 × 900, desktop 1366 × 768, short desktop 1280 × 650, mobile 390 × 560, account/guidance dialogs with keyboard access, and unchanged scrollbar styling on another page. Checked zero document scrollbar width, no horizontal overflow or clipping, Page Down movement where content is tall, reachable footer, and focused sign-in control scrolled into view. No runtime errors or external requests. Dialog screenshots were visually inspected; their own overflow styling is untouched. `git diff --check` passed.

Evidence: [results](evidence/page-01/scrollbar-correction/results.json), [short desktop](evidence/page-01/scrollbar-correction/entry-1280x650.png), [mobile](evidence/page-01/scrollbar-correction/entry-390x560.png), [mobile account dialog](evidence/page-01/scrollbar-correction/account-dialog-mobile.png), [mobile guidance dialog](evidence/page-01/scrollbar-correction/guidance-dialog-mobile.png). Full-page captures include content beyond the physical viewport to document reachability.

Correction status: **complete and verified**. No Page 02 implementation was performed.

## Superseding correction — fit the desktop viewport, 13 November 2026

The user clarified: **“my intention was actually to remove the scrolling, not just the scrollbar.”** The previous cosmetic scrollbar fix was insufficient and has been removed.

Measured cause at 1280 × 650: the left panel's intrinsic content/spacing totaled **726 px**: 538 px content, 28 px logo row, 16 px footer, 80 px vertical padding and 64 px outer gaps. Body/app/main simply followed this height; their margins, padding and border-box sizing did not add erroneous overflow. Reducing surplus vertical spacing is enough to fit this desktop viewport without shrinking text or clipping content.

GPT-6 Sol changed only `assets/css/pages/index.css`: removed both scrollbar-hiding rules and added a short-desktop media query (`min-width: 861px`, `max-height: 760px`). It reduces the brand panel's vertical padding from 40 to 24 px, its outer gaps from 32 to 16 px, and its content gaps from 24 to 16 px. This saves 80 px. Text sizes, approved content, illustrations, cards and normal desktop/mobile layout remain unchanged. No `overflow: hidden`, forced height or scroll suppression was introduced.

GPT-6 Astra independently ran the focused `verify-entry.cjs --fit` checks and visually inspected the corrected short-desktop rendering. Exact root dimensions:

| Viewport | Root client size | Root scroll size | Actual document scrolling |
|---|---|---|---|
| 1440 × 900 | 1440 × 900 | 1440 × 900 | None |
| 1366 × 768 | 1366 × 768 | 1366 × 768 | None |
| 1280 × 650 | 1280 × 650 | 1280 × 650 | None |

Mouse-wheel and Page Down input leave `scrollY` at zero at all three desktop sizes. All text groups, step cards, sign-in card and footers are within viewport bounds. The root retains ordinary scrollbar styling; there is simply no overflow requiring it.

All **6 focused check groups passed**, including mobile 390 × 560 reachability, keyboard entry/dialog controls, and unchanged other-page scrollbar styling. Mobile's genuine stacked content remains naturally scrollable; the fix does not compress it into an unreadable single screen. Viewports shorter than the verified 650 px desktop height may also legitimately need scrolling. No runtime errors or external requests; `git diff --check` passed. Page 02 remains untouched and awaiting approval.

Evidence: [results](evidence/page-01/viewport-fit-correction/results.json), [1280 × 650 desktop](evidence/page-01/viewport-fit-correction/entry-1280x650.png), [1440 × 900 desktop](evidence/page-01/viewport-fit-correction/entry-1440x900.png), [mobile](evidence/page-01/viewport-fit-correction/entry-390x560.png). Final correction status: **actual desktop overflow removed and independently verified**.

## User wording correction — present Japan as a project, 13 November 2026

The user directed that the prototype depict how the real AIAE Lead Management platform works and not call the Japan POC an **“example.”** This overrides earlier approved wording, not the market-agnostic platform positioning. Historical planning/evidence above is retained as history; the current visible label is **Project: Japan lead-management POC**.

GPT-6 Sol changed only `assets/js/pages/index.js` and entry tour records T01/T02 in `assets/js/data/tour-steps.js`: replaced the project/context label, changed “simulated example” to “simulated state,” and removed “example” from entry narration/notes. Authentication and sample-data disclosures remain truthful. No CSS, state logic, stored data or later tour/page implementation changed.

GPT-6 Astra reviewed the changed strings and independently reran only the targeted text/viewport checks (`verify-entry.cjs --fit`). The visible entry and T01/T02 contain no “example” wording, retain the authentication disclosure, and show the current project label. All **6 focused groups passed** with no runtime errors or external requests. Desktop root dimensions remain exactly 1440 × 900, 1366 × 768 and 1280 × 650, with no wheel/Page Down movement; mobile/dialog access remains intact. The updated 1280 × 650 screenshot was visually inspected. Both changed JavaScript files passed syntax checks and the focused diff check passed.

The pending Page 02 plan now uses **Project: Japan lead-management POC**, **Open project**, **Projects with outcome data**, **Advisor handoffs** and **Business outcomes**, with a concise sample-data disclosure where needed. Page 02 implementation remains **unapproved and untouched**. Future pages will apply this wording policy during their own reviews rather than through a whole-app rewrite.

Wording correction status: **complete and independently verified**.
