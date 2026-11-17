# Page 16 — Local Design review and prototype correction

Status: **corrected and locally verified — 17 November 2026**. This is a local prototype implementation checkpoint, not MetLife business acceptance, independent Astra sign-off, working enterprise infrastructure or generated-application execution evidence.

## Authorization and corrected scope

The receiving developer requested a read-only review of another LLM's Page16 changes. That review found broken Prototype/Review routes, incorrect Data API assumptions, disconnected validation, stale job names and unsupported approval claims. The user then authorized corrections: “can you do it”. The previous pending-approval P16-01–P16-14 plan is superseded by this bounded scope; it was not an accurate implementation or acceptance record.

The Master is authoritative:

- [PRD platform exclusions, p55](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#PRD-platform-scope): enterprise/solution architecture design and approval remain MetLife responsibilities. AIAE supplies component notes, ER/data-flow diagrams and mappings for review.
- Master p58, **Recorded product removals**: no AIAE ARB administration screen; MetLife submits, tracks and approves through its own process. Enterprise approval/evidence administration is excluded. Required POC human review and traceability remain included.
- [TDD context-to-plan workflow, p109](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-AGENT-MAP): screen flow, data sources/mapping/ER, technical choices and configured exact-output human review remain in scope. Missing inputs hold affected work.
- [Service contracts, p84](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#SAD-SERVICE-CONTRACTS), [approved API boundaries, p85](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#SAD-EXTERNAL-APIS), and [MetIQ qualification, p86](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#SAD-MODELS): retain approved-contract references and distinguish mock, untested and connected paths. The p86 section is not a mandate for an AIAE certificate-issuance or ARB workflow.

Japan remains the sole agreed POC market. Existing India sample UI is retained for compatibility, not as a commitment to India delivery or regional validation. The earlier proposal for automated enterprise architecture, governance administration, formal evidence uploads and ARB approval is excluded, not silently deferred as mandatory Page16 work.

## Delivered corrections

| Area | Final local behavior |
|---|---|
| Content and galleries | Restored the complete market libraries, prototype screens, regions and reference component content. A prepared Design snapshot preserves all content rather than replacing it with an incomplete architecture object. Japan no longer receives the India system-layout labels. |
| Data lineage | Uses the actual `mappingVersion`, `flowVersion`, `modelVersion` readers and their `maps`, `rules`, `exclusions`, `stages`, `fields`, `relations` and `protection` records. The integrated Prototype & review workspace exposes version-bound global lineage; component diagrams remain reference notes, not automatically generated enterprise architecture. |
| Preparation | Established `design.architecture` / `design.prototype` keys are used consistently by the page and runner. Explicit preparation requires current Requirements/Cases, Mapping/Flow/ER and whole Data-stage approval, plus a known current user. Jobs prepare local review material and do not approve anything. |
| Immutable history | `sys.design.contracts` holds Design `versions`, `currentId` and separate `reviews`. Input basis records actual Requirements/Cases/Mapping/Flow/ER versions and a fingerprint of relevant records/reviews and configured reviewers. Coverage saves, input refresh and reopening create new Design versions. Prototype content versions remain in `sys.design.versions`. |
| Coverage | Every current non-removed requirement needs an explicit component, actual screen, actual non-excluded case linked to that requirement in the approved set, and a coverage reason. Static reference coverage rows do not satisfy review. New requirements, unknown IDs and missing cases hold release. Form saves carry the rendered version/basis and reject stale submissions. |
| Human decisions | Only the actual session user assigned in `designReviewers` can review current system/component notes, AI choices and the latest prototype. Reviews are bound to the exact Design/prototype content. A separate Complete Design action records the named reviewer and releases the local gate. Generic/persona approval cannot substitute for it. |
| Invalidation | Changed inputs, reviewers, prototype content or AI choices cannot inherit current sign-off. Design changes invalidate later approved/awaiting gates without changing approved upstream Data/Requirements versions. Historical Design/prototype records remain readable. New review draft/refresh is explicit. |
| AI choices | Actual form and review path share validation for finite whole-number limits, bounded failure-policy text, contract/mock decision reference and route status. Connected mode additionally requires non-secret separate consumer, certificate, Key Vault and access-evidence references. Mock and untested decisions do not claim granted access. These references are human records, not verified connections; the existing seven-day access-planning note remains guidance, not a fabricated issuance check. |
| Prototype requests | Correct Promise-based confirmation shows the selected screen and candidate affected requirements before recording a request. Cancel creates no pending request/version. Confirmation starts the scoped local revision job; its captured basis/base prototype protects against stale completion. A revision preserves previous versions and requires renewed review. Keyword-based feature suggestions remain a local simulation, not actual requirement-impact analysis or generated application code. |
| Review and comments | Prototype & review integrates coverage, comments, review status and separate sign-off with the screen gallery. Focused coverage/history/snapshot editors preserve lineage and review records. Legacy Review links resolve to this workspace. Comments reopen review; unresolved comments block release, and configured reviewers record resolution. |
| Enterprise handoff | Access request notes are available through an explicitly labelled, non-modal supporting drawer. Enterprise handoff is not a separate lifecycle tab; legacy governance URLs resolve to Prototype & review. No registration decision, SAD submission, ARB condition or formal enterprise approval is recorded by these screens. ARB is removed from required gate ordering and Design activities; legacy definitions/data remain for compatibility. Plan navigation is separate from Design sign-off. |
| Reference tour | Reference galleries read library examples directly. Design and India checkpoint hooks no longer create saved versions, backdated sessions/messages or approval artifacts. Tour copy and visible anchors describe reference notes, local preparation and exact-version human review truthfully. System/Infrastructure/AI are the three displayed modes; the old five-view claim is not retained. |

## Routes and normal workflow

Saved project main views: `design.html?sys=<saved-project-id>&view=architecture` and `view=prototype` (**Prototype & review**). Coverage/sign-off are integrated with the prototype. **Access request notes**, **Review component notes**, **Review AI choices**, **Review coverage** and **History & inputs** are explicit supporting entry points. Old `view=review`/`governance` links resolve to Prototype & review; old `it-requests` links open the Architecture access drawer. Deployed preview remains a route for the later workflow, not an early Design tab.

1. Complete the current Requirements, Cases and whole Data-stage reviews.
2. Explicitly prepare Design. Link current requirements to actual components/screens/cases and record coverage reasons.
3. Record AI contract/route decisions and limits. Resolve comments.
4. The configured actual Design Reviewer reviews component notes, AI choices and the current prototype separately.
5. Complete Design signs the exact local version. Continue to Build Plan is separate. Enterprise architecture and ARB remain outside AIAE.

Read-only reference routes use `sys=jp-newsletter` or the retained India sample, `preview=1&freeze=1&at=design.done&u=1&coach=0`. They supply no current saved approvals. Legacy Review/Handoff URLs resolve to the integrated workspace without recording approval.

## Local verification and limits

- Seven dependency-free Design contract groups exercise production Data-version readers/shapes, actual prepare-job completion, immutable coverage, invented/stale inputs, named/forged/duplicate reviewers, separate final sign-off, AI settings and new prototype/comment invalidation. Upstream approval predicates are explicitly stubbed in this focused unit test; the complete Data approval rules have their own unchanged regressions.
- Four browser regression groups check Japan/India reference galleries, Japan System/Infrastructure/AI modes, real Review/handoff routes, absence of enterprise-administration controls and desktop/mobile overflow.
- Combined focused run: **60 checks passed**, covering Design, Mapping, Flow, ER, Cases tour and project-tour continuity. Static checker: **zero errors / zero warnings**. Syntax and whitespace checks pass.
- Isolated saved browser fixture used the actual Mapping/Flow/ER contract APIs and real separate Data-stage approvals before Design. Verified preparation, unauthorized-review rejection, explicit coverage, actual reviewer output decisions, stage remaining open before final sign-off, separate completion, and retained reviewer/version after reload of a compact local snapshot. A selected Thank-you request created no pending/version before confirmation; confirmation created v2 for that screen and cleared pending work. No synthetic decision is MetLife business-approved content.
- Browser self-tests reported no runtime errors, dead controls, missing targets, external requests or document overflow; saved Review also checked at 390×844. Temporary browser material stays outside the repository and is removed after verification.

Existing browser storage quota/fallback and seed-fingerprint reset behavior remain. A large historical fixture exceeded local storage during preparation and used the inherited window-name fallback; the compact fixture was explicitly recovered to local storage before the successful reload check. This is not a storage-recovery implementation or a claim of durable database storage. Changed seed hooks may reset old sample browser state under the existing policy.

No actual model call, source transformation, deployed integration, certificate issuance, enterprise architecture approval, SAD submission, runnable POC generation or formal MetLife QA/UAT/acceptance is proved here. No independent Astra or cross-provider design acceptance was performed. The standalone `prototype.html` saved runtime and later Plan, preview/build/test/deployment bodies still require their own bounded reviews; only their read-only reference rendering compatibility is covered here.

## Changed files and next scope

Prototype: narrowly scoped reference-only compatibility branches in `assets/js/pages/prototype.js`, `assets/js/pages/plan.js` and the Plan preview-only shell lock check in `assets/js/shell.js` (library examples without saved approvals; no saved-runtime/Plan implementation sign-off), `assets/js/data/design.js`, the narrow India Design-checkpoint block in `assets/js/data/india.js`, `assets/js/pages/design.js`, scoped `assets/css/pages/design.css`, Japan/region handling in `assets/js/widgets/architecture.js`, Design-only route/gate integration in `assets/js/core.js` and `assets/js/model.js`, Design tour copy and the retired ARB-anchor list in `dev/check.js`. Tests: `dev/design-architecture.test.js` and revised `dev/design-parallel-experience.test.js` replace the previous shallow/skipped checks and obsolete automated-reference/persona assumptions. The existing `dev/tour-onboarding.test.js` now expects the already-corrected Requirements→Cases narration and prints concise failing-page diagnostics.

The receiving developer's existing staged index remains unchanged; all new corrections and documentation edits are unstaged. Data stage implementation files are unchanged by this correction. No commit, push or deployment was performed.

Next bounded scope: review `prototype.html` runtime behavior and then Page17 Plan/task/check contracts, followed by Build. Do not mark runnable prototype, database, enterprise integration or later delivery checks complete from these local review screens.


## Final client-facing navigation and presentation — 17 November 2026

User feedback superseded the earlier separate Access/Handoff/Review screen layout. The Master requires review capabilities, not six Design tabs. Final primary navigation and sidebar contain only **Architecture** and **Prototype & review**. The latter combines the screen/version gallery, explicit review summary, styled requirement coverage, feedback and separate exact-version final sign-off. Supporting access notes open through a visible button in a non-modal drawer; history, immutable snapshots and coverage editing use deliberate focused controls. The drawer leaves Demo tour Next usable. No required review, provenance or approval guard was removed.

The tour now opens supporting surfaces and targets the actual integrated regions; narration explains component notes, AI choices, access preparation, coverage and local sign-off. Retired enterprise-registration/SAD administration steps are replaced with relevant local review guidance. Reference associations are labelled illustrative, with no invented case IDs or saved decisions. Architecture diagrams actually mount in reference previews and reference mutation controls are disabled. Mobile checks cover panel bounds in addition to document overflow, so ancestor clipping cannot hide layout failures. Supplied-score notes now preserve legacy outputs unchanged; reference note content also participates in the input fingerprint.

Tests include two-tab/legacy-route compatibility, actual diagram nodes/height, mobile panel containment, real request selection/copy without project mutation, and a pointer-accessible tour Next with the non-modal drawer open. Saved coverage browser checks confirmed incomplete Save keeps the sheet/version, and a valid Save creates exactly one new immutable version and closes the editor. A separate visual evaluation is performed using a fresh reviewer session; no independent Astra or different-provider acceptance is implied.

Final acceptance for the presentation iteration: the fresh visual reviewer returned **PASS on attempt 2** after mobile intrinsic-width clipping, reference Architecture mounting and read-only controls were corrected. Desktop, tablet and 390/375px layouts passed. The complete **65-step walkthrough passed** with aligned targets; three existing Context regressions also passed. Static/syntax/whitespace checks pass. The source and changed-file inventory reflect the two-tab structure, explicit supporting drawers and legacy route compatibility. Temporary screenshots, fixtures, scripts and evaluation reports were removed after verification; only repository tests and this summary remain.


### Prototype tour blank-screen correction — 17 November 2026

Fixed the Japan walkthrough opening the India-only WhatsApp/SMS template screen with zero workflows. T42 now opens Japan's populated sign-up screen while preserving India's template preview. Unsupported template links fall back to sign-up; the screen selector matches the rendered content and includes the template option only where supplied. Tour narration describes navigation without promising India-only language controls in Japan. Read-only previews expose no approval button and disable change requests.

Verified Japan's Japanese form and India's five template cards in the browser; market-content regression and seven project-tour checks pass. Static checker: zero errors/warnings. Changes remain unstaged; temporary screenshot removed. This verifies sample UI, not a running generated application or external messaging.


### Design walkthrough visibility and Next behavior — 17 November 2026

Fixed competing scroll actions: the Design page no longer scrolls to coverage after the tour targets review/sign-off. The tour waits for page mounts and positions the target below the visible sticky header immediately; supporting access notes retain their independent scrolling. Consecutive Design steps now highlight distinct surfaces: component-flow summary, history control, screen gallery, output-review checklist and exact-version sign-off. Narration references the current Architecture / Prototype & review navigation. The 65-step sequence and approval requirements are preserved.

Verification: 14 automated tests pass, including visible spotlight checks for all 15 Design steps in Japan and India, three mobile review targets, single-step Next progression for both markets, and the complete 65-step tour regression. A real browser Next click moved directly from output review to visible sign-off without manual scrolling. Static checks: zero errors/warnings; syntax and whitespace checks pass. Temporary screenshot removed; staged index unchanged.

Files: `assets/js/tour.js`, `assets/js/pages/design.js`, `assets/js/data/tour-steps.js`, `dev/check.js`, `docs/CONTRACT.md`, new `dev/design-tour-visibility.test.js` and extended `dev/tour-project.test.js` (paths relative to `metlife-lead-nurture-aiae`).


### Follow-up approval regression correction — 17 November 2026

Reviewed and corrected the subsequent LLM changes. Retained the Requirements case-sheet null checks. Removed demo-user exceptions from Design review/sign-off: the actual configured reviewer is required, and missing options reject safely. Output reviews no longer automatically sign Design or start planning. Complete Design remains an explicit action, emits its approval event only on success, and leaves Continue to Plan as a separate user action; the existing Plan page starts its planning job. Corrected the review toast to reference Prototype & review. Removed template-ID checkpoint fallback because template spines do not guarantee system identity/workspace; retained supported existing-system/seed replay.

Added regression coverage for unassigned demo identity rejection, missing options and invalid review authors. Design model and project-tour test files pass; six Design/prototype browser tests pass, including created-system previews, market content, responsive navigation and nonmodal access notes. Static checker zero errors/warnings; syntax and whitespace checks pass. No claim is made that previously reported Plan/lifecycle failures have been resolved. Staged index remains unchanged; no temporary browser artifacts were added.
