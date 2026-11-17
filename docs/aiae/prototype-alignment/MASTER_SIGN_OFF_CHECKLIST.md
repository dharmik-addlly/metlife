
# Master Sign-Off alignment checklist

Developer handover status: **16 November 2026**.

Authoritative document: [AIAE Master Sign-Off](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html), 242 printed pages. The directory is named `Four_Document_Suite_V0.1`; the document's four approval entries are Version 0.2 and their decisions/dates remain **Not recorded** on printed page 2. User approvals of prototype page plans do not constitute those business sign-offs.

**Master revision warning:** the current document is commit `a68c8f2`, SHA-256 `4C1DB1CAC627B674A54292AA90051B24A0264C321FE68B31EC665FEC28E28AD7`. It changed during the alignment work, including the 16 November revision. Earlier audit printed-page/line references can therefore drift. Completed ticks below certify the approved and tested page scopes at implementation time, not a fresh certification of every later Master addition. Current printed-page references below are a handover map; reconcile older evidence against the latest content before final acceptance.

`[x]` means the stated **prototype alignment work** was implemented and verified. Pages01–12 have earlier independent verification; Pages13–14 were verified locally by the implementing agent, without a separate Astra run. `[ ]` means pending, partially covered, unapproved or not yet verified; existing screens/code are not proof of compliance. This checklist is a handover work breakdown across the full Master, not a claim of completed platform delivery. Detailed page audits retain exact acceptance evidence and limitations.

Target: `metlife-lead-nurture-aiae/`. The separate `aiae_development/` React/backend tree was not changed or certified by this workflow.

## Governing decisions

- [x] Apply the user's terminology: **AIAE Lead Management** is market-agnostic; Japan is the preferred initial project/validation context, not the platform's exclusive purpose. Preserve other markets and existing valid deep links.
- [x] Remove “example” presentation from the reviewed Japan-project UI. Retain accurate, concise local sample/authentication disclosures; do not imply production integrations.
- [x] Record explicit per-page approvals and use separate coding ownership with independent Astra verification. Pages 11 and 12 were approved and implemented in parallel with disjoint files and serial integration checks.
- [ ] Reconcile **all completed Pages 01-12** against additions and changes in the current Master, including requirements introduced after their approved review. Record exact differences and obtain approval for any expanded implementation scope; do not silently mark earlier working pages incomplete or claim full recertification.
- [ ] Obtain the four actual Master document owner decisions and dates: BRD/Agnisha, PRD/Priscilla, Architecture/Calvin, Technical Design/Bhagat (Master p2).
- [x] Receiving developer explicitly approved the Page13 plan on 16 November; the bounded mapping implementation and local checks are recorded in its audit.
- [x] Receiving developer explicitly approved P14-01–P14-08; Data Flow implementation and local verification are recorded in its audit.
- [x] Receiving developer explicitly approved P15-01–P15-08; the ER/data model implementation and local verification are recorded in its audit.
- [ ] Preserve separate bounded review for the remaining prototype runtime, Plan/Build and later lifecycle. Page16 local review screens do not approve those bodies.

## Completed prototype pages

These checked entries cover the reviewed screen and its explicitly approved shared dependencies. They do not certify real server authentication, database durability, external connections, generated-code execution or formal UAT.

- [x] **01 — Entry** (`index.html`): market-neutral platform copy, honest demo SSO/sample-account behavior and states, preferred Japan context preserving other paths, and actual desktop layout fit without unnecessary document scrolling. Mobile content remains reachable. [Audit and corrections](page-01-entry-review.md).
- [x] **02 — Projects** (`systems.html`): project terminology, sample metric attribution, six-stage explanation, create/continue/review links and existing filters/cards/table behavior. Approved shared branding/navigation labels are aligned. [Audit](page-02-projects-review.md).
- [x] **03 — Inputs** (`new-system.html?step=start`): truthful project/document inputs, actual local file acceptance/rejection/preview, sample assets, persistence and required-document prerequisite, with preserved wizard navigation. [Audit](page-03-project-inputs-review.md).
- [x] **04 — Approvers** (`new-system.html?step=people`): retained named review roles and two design slots, truthful unassigned values, removal of Budget Owner/ARB controls, visible-key reset and preservation of hidden legacy data. This does not authorize legacy budget/ARB flows. [Audit](page-04-approvers-review.md).
- [x] **05 — Repository setup** (`new-system.html?step=repository`): accurate repository/auth/sample metadata, Connect and Connect later, creation states and honest project-created transition. No assertion of actual document analysis or remote Git verification. [Audit](page-05-repository-review.md).
- [x] **06 — Context questionnaire** (`context.html?view=conversation`): restored custom/secondary answers, source/actor provenance, explicit unknown owner/action, immutable versions with older read-only views, and quarantine/unreadable preservation through immediate jobs. [Audit](page-06-context-conversation-review.md).
- [x] **07 — Understanding** (`context.html?view=analysis`): factual evidence states, held-source fact exclusion, source metadata/current review, original facts plus human corrections, editable gaps/responsibilities, honest progress and package-readiness guards. [Audit](page-07-understanding-review.md).
- [x] **08 — Context package** (`context.html?view=package`): six content areas, project-local immutable package versions, safe edit/concurrency, portable JSON export/validated read-only reopening, actual actor/version approval, protected direct/retry transitions and explicit baseline continuation. [Audit](page-08-context-package-review.md).
- [x] **09 — Repository baseline sheet** (opened from Context): versioned baseline metadata, human-recorded Pending/Passed/Failed evidence, configured reviewers' separate exact-version sign-offs, preserved history and explicit continuation. No remote repository/check execution claim. [Audit](page-09-repository-baseline-review.md).
- [x] **10 — Requirements review** (`requirements.html?view=review`): current input snapshots, source/owner metadata, versioned mutations and answers, stale-but-readable drafts, human review records, exact Business Owner + Technical Lead decisions and guarded release. [Audit](page-10-requirements-review.md).
- [x] **11 — Test and UAT cases** (`requirements.html?view=cases`): immutable expected-case sets tied to Requirements, controlled editing/history/refresh, individual review, configured QA Lead + Business Owner exact-version decisions, protected expected results and explicit Data continuation. Original 58-case pack coverage is not invented. [Audit](page-11-test-cases-review.md).
- [x] **12 — Data sources** (`data.html?view=sources`): actual local CSV/JSON field intake and preview, received/unparsed workbooks with manual definitions, project-local source versions/permission/owner, exact individual review, factual selected-source labels and guarded explicit Field mapping continuation. [Audit](page-12-data-sources-review.md).

- [x] **13 — Field mapping** (`data.html?view=mapping`): actual source fields and provenance; immutable contracts/history/refresh; explicit per-field rules, exclusions and safe holds; stale/concurrent/actor protection; configured Data Owner exact-version approval; separate guarded Data Flow continuation. Local verification: 12 model groups, 25 browser checks and three Context regressions. No executed transformation or independent Astra acceptance is claimed. [Audit](page-13-field-mapping-review.md).

- [x] **14 — Data Flow** (`data.html?view=flow`): actual approved-mapping lineage, editable versioned stage contracts, explicit dependencies/branches, no-output holds, configured Data Owner approval and guarded separate ER continuation. Local checks: 14 Flow model groups, 12 Mapping groups, 35 browser assertions and three Context regressions. No execution or independent Astra acceptance is claimed. [Audit](page-14-data-flow-review.md).

Latest paired acceptance: **19 functional browser groups**, clean runtime/external-request check, **3/3 focused Context regressions**, static checker **0 errors/0 warnings**, syntax and diff checks passed. [Combined results](evidence/pages-11-12/verified/results.json), [source boundaries](evidence/pages-11-12/verified/source-boundary.json). Earlier page-specific counts and corrections remain in their individual audits; they are not a single complete application test run.

## Full Master delivery coverage still to complete

### Business baseline and generated Japan application

Master: BRD pp8–19 and milestones pp20–26; PRD stages pp34–38, Japan capabilities/journeys pp39–50, rules p54.

- [ ] Agree the actual cleaned Japan reference requirements, current-process evidence, business gaps/priorities, permitted differences and decision owners. Questionnaire/gap UI is implemented; the external business baseline is not supplied or signed off by that fact.
- [ ] Deliver and verify generated-application traffic → lead → sale/non-sale behavior, new/existing customer journeys, lead channels, ownership/handoff and permitted follow-up against the selected baseline.
- [ ] Verify Japan lead capture/deduplication, persona/journey routing, consent/channel restrictions, quiet hours/timing/follow-up/revival, prioritization and advisor handoff where specified by the agreed Japan requirements.
- [ ] Preserve supplied scores and their approved meanings; do not recalculate or train a new model. Hold missing/disputed results for the responsible owner.
- [ ] Implement/verify Japan application's required content/persona/revival/handoff human decisions and rejection/edit/hold/resume semantics against exact actor/content/version. These application gates are distinct from engineering-stage approvals.
- [ ] Agree expected outcomes, pass thresholds, permitted differences, simulation criteria and any build-time measurement before UAT. Do not infer these from prototype metrics.
- [ ] Account for all **58 original Japan UAT cases** with original ID, applicability/exclusion reason, approved fixture and expected result. Pages10–11 provide controlled local case mechanisms but do not ingest or execute the original pack.

### Discovery, project/version integrity and cross-application controls

Master: [PRD discovery/context p31](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html), PRD build/test/handover pp32–33; TDD pp108–120, 128–133.

- [x] Prototype questionnaire histories, explicit source/owner/unknowns, gap/correction tracking and six-area context package export/reopen are implemented in Pages06–08.
- [ ] Demonstrate the full Master acceptance case of **two projects, each with two workflows**, retaining their versions/files/permissions/results across real service reloads and updates. Existing isolated browser project tests are narrower evidence.
- [ ] Implement real persistence of immutable source/input/output versions and exact dependency identity. LocalStorage snapshots are prototype behavior, not official backend records.
- [ ] Validate context reconfiguration through its dependent workflows/rules/generated agents, showing valid changes applied and invalid/stale/cross-project changes rejected throughout the full platform.
- [ ] Review remaining workspace/project overview, files/source management, search/general conversation, approvals, settings/admin and cross-project navigation. Candidate routes: `workspace.html`, `system.html`, remaining Context views, `approvals.html`, `admin.html`, `boards.html` and shared shell/components. Do not assume page-scoped fixes cover those surfaces.
- [ ] Audit all remaining direct actions, jobs, callbacks, replay/preview paths, unauthorized/stale/duplicate decisions and optional/required gate configuration. Remove any residual forced personas or automatic all-reviewed shortcuts in later screens.
- [ ] Demonstrate escalation and configurable **optional** reviews without bypassing required MetLife reviews. Preserve formal MetLife UAT/acceptance authority.
- [ ] Complete final whole-application regression after all page implementations, including prior-page compatibility, project isolation, history, accessibility/responsiveness and all required transitions.

### Data design — Mapping/Flow/ER completed locally; runtime database verification pending

Master: [TDD workflow p109](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-AGENT-MAP), [mapping/storage p121](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-DATA), agent data preparation p211/design p213.

- [x] Prototype source intake/permission/field review and current Cases/source readiness are implemented in Page12.
- [x] **Page13 Field mapping**: implemented the [approved bounded plan](page-13-field-mapping-review.md). The canvas uses actual source fields; signing does not accept proposals or bypass unresolved contracts. Local verification is recorded separately from the historical independent page checks.
- [x] Bind local source record/version/field to stable mapping ID and target column, with recorded type/precision/unit/allowed values and explicit null/empty/default/format/timezone/conversion decisions. Pending owner/actions remain held; required-source safe holds produce no output. These are reviewed contracts, not executed transformations.
- [x] Preserve local mapping/rule versions, actual configured Data Owner review, exact current input identities, safe failure/hold reason and source reference. Proposals, reviewed decisions and exclusions remain distinct; runtime evidence is not fabricated.
- [x] **Page14 Data Flow** (`data.html?view=flow`): actual source/mapping/rule/target/consumer contracts, explicit dependency/branch graph and no-output holds, immutable versions/history/refresh, exact configured Data Owner review, stale release guards and separate ER continuation. [Completed scope and local checks](page-14-data-flow-review.md#completed-implementation). No record execution or independently verified connection is claimed.
- [x] **Page15 ER/data model** (`data.html?view=model`): the schema is built from the approved mapping and flow versions, with per-column and per-relationship contracts, a migration record, protection items that need a reference, immutable versions/history/refresh, exact configured Data Owner sign-off, a separate Data stage sign-off and an explicit Continue to Design & Architecture. [Completed scope and local checks](page-15-er-model-review.md#completed-implementation). No table, migration, protection rule or constraint is executed, and no independent Astra acceptance is claimed.
- [ ] Verify generated database code/migrations, fresh versus upgraded schema equivalence, referential failures, restart durability, approved fixture reset and recovery. A diagram does not prove a working database.
- [ ] Keep platform PostgreSQL records separate from the generated application's approved database/schema/runtime (SQLite is a limited POC option). Do not use platform database access for POC queries.

### Screens, planning, code generation and controlled change

Master: PRD p32; [TDD code contract p134](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-CODE-CONTRACT), change review p137; agent planning/design/build flows pp211–225.

- [ ] Review the in-scope screen/journey/prototype/technology portions of `design.html` and `prototype.html`. Show source-linked screens/inputs, approved technology and runnable prototype evidence; exact reproduction of the reference UI is not required.
- [x] **Page16 local Design correction:** reference diagrams and complete galleries restored; current Data lineage, explicit coverage against actual cases, immutable Design versions, configured reviewer decisions and separate exact-version sign-off implemented. Enterprise architecture/ARB administration removed from the active Design screens and required gate sequence. [Scope, verification and limits](page-16-design-architecture-review.md). This does not certify the standalone prototype runtime, integrations or generated application.
- [ ] Review `plan.html`: tasks, dependencies, selected reviews, permitted files/interfaces, expected outputs and development-check plan against current approved inputs. Shared-file task ordering must be explicit.
- [ ] Review `build.html`: actual generated application code/configuration/database changes, permitted write boundaries, isolated build/start and exact candidate identity.
- [ ] Implement/verify approved edits to AIAE-built code after intervening human edits, preserving unrelated work and stopping conflicts. Do not import/maintain unrelated applications merely because a repository is accessible.
- [ ] Provide selected-version file/line diffs showing additions, modifications and deletions linked to requirements; stale baselines require refreshed comparison. Review and deployment remain separate decisions.
- [ ] Verify controlled revision, affected/regression checks and recoverable prior candidate. Protect approved expected results from agent/repair mutation.

### Real workspace APIs, run lifecycle and integrations

Master: Architecture pp60–104, service contracts pp84–86; TDD pp108, 128–148; [PRD integration p51](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#PRD-INTEGRATION).

- [ ] Implement/verify actual project/version access checks and input validation at API/service boundaries; browser checks alone are not security controls.
- [ ] Bind official records, file objects, source hashes, runs/checkpoints, events and schema versions to project/version ownership. Blob contents and workflow checkpoint state must not replace authoritative business records.
- [ ] Verify run start/status/event replay/cancellation/retry/recovery with idempotency/concurrency, current inputs and meaningful failure states. Distinguish queued/running/failed/completed from claims of actual tool execution.
- [ ] Integrate approved MetIQ/model routes and tools using the agreed service contracts; no unapproved public-provider fallback or browser/prompt credentials. Record bounded retries and stop on denied access, stale/conflicting input or mandatory-check failure.
- [ ] Bind model/tool calls to approved source versions, identities, allowed operations and review decisions. Treat documents/tool results as untrusted inputs; no embedded instruction/link execution.
- [ ] Implement approved external API adapters from supplied endpoint/method/authentication/request/response/error/field contracts and named service-owner authorization. Keep connected, mocked, unavailable and untested paths distinct.
- [ ] Verify permitted legacy ML batch/live consumption without training/tuning/hosting a new model or modifying supplied scores.
- [ ] Record unavailable contracts/tools/permissions with affected requirement, owner and next action; do not label blocked or mocked paths production-ready.

### Access, data protection and development infrastructure

Master: Architecture controls p82, architecture/environment sections pp60–104 and Appendix A pp239–241; TDD security pp149–155, development operation pp156–173, retention p163/data lifecycle pp167–168.

- [ ] Implement actual MetLife-owned identity/SSO setup, project/workspace authorization and least-privilege service/tool access. Page01 intentionally remains simulated authentication.
- [ ] Verify secret handling, trust boundaries, isolation of generated code, restricted network/filesystem access and audit records. Real service credentials must not enter browser state or prompts.
- [ ] Verify permitted synthetic/non-production data use, masking, withdrawal/hold/purge/retention and restore behavior. Source availability or a workbook upload does not grant access or consent.
- [ ] Reconcile market/data packs, regional policy and project isolation with the agreed deployment scope; the platform stays market-neutral while the current validation baseline is Japan.
- [ ] Provision and verify the agreed development environments, services/storage/networking, image/package dependencies, configuration, migrations, backup/restore and operating ownership from Architecture/Appendix A. Existing diagrams/declarations are not deployed-infrastructure evidence.
- [ ] Verify development candidate deployment blocks on failed checks/missing approval and can recover a prior runnable candidate. No production release is authorized by the Master.
- [ ] Review `operations.html` and related settings/status copy for truthful development operation versus excluded production monitoring. Required run/check/security observability is distinct from excluded ongoing production/business monitoring.

### Development checks, delivery evidence and independent handover

Master: PRD pp33, 52–53; TDD pp174–200; [handover p187](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#RES-DELIVERY), [delivery exit p188](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-DELIVERY-EXIT).

- [ ] Review `test.html` for actual unit/integration/security/invalid-input/denied-access/failure checks against exact candidate, source versions and approved fixtures. Separate passed, failed, blocked and untested; AI review is not execution evidence.
- [ ] Execute the full platform feature acceptance checks and generated Japan application comparison independently. Preserve per-case expected/observed results, logs/artifacts, defects and known limits.
- [ ] Review `go-live.html`/`enterprise.html`/`uat.html`/`acceptance.html` and related labels/gates against **development handover followed by MetLife formal QA/UAT/acceptance**. Existing route names must not imply production release or agent-owned business acceptance.
- [ ] Produce separate versioned platform and generated-POC manifests: source/code/configuration, dependencies, setup/migration/run instructions, approved templates/fixtures, selected designs, checks/results, hashes and known limitations.
- [ ] Demonstrate clean receiving-team setup, run, change, restore/reset and operational independence; record knowledge transfer, receipt and unresolved owner/actions.
- [ ] Record MetLife's formal UAT/acceptance against agreed criteria after handover. Prototype page approval and developer handover documentation are not that acceptance.

### Post-handover improvement simulation

Master: Architecture p97; TDD pp201–205 ([simulation evidence p203](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#RES-SIMULATION)). Candidate UI: `change.html` and possibly `operations.html`; routes require audit.

- [ ] Accept approved, versioned Japan **business-result and technical-result packs** after review/handover, tied to the exact application/baseline/fixtures and permitted use.
- [ ] Validate package shape, provenance, mismatched/stale/missing/inconclusive evidence and separate observed results from unsupported claims.
- [ ] Produce evidence-linked process/code recommendations with reasons, impact, effort/cost and known uncertainty for the generated application.
- [ ] Record actual human accept/reject/hold decisions. Only an approved recommendation can create a candidate change/diff and affected checks/replay on identified fixtures.
- [ ] Verify unchanged control behavior and compare results without claiming unproven business uplift. No autonomous customer contact, production deployment, model training or platform self-improvement.

### Explicit exclusions and residual legacy cleanup

Master: PRD exclusions pp55–58; TDD scope p107; Appendix B p242. Exclusions still require UI/flow reconciliation; they are not new functions to build.

- [x] Removed Budget Owner/ARB selection controls on the reviewed Approvers screen; retained hidden legacy data without granting new authority.
- [ ] Reconcile remaining `budget.html`, architecture/governance/ARB/enterprise flows, lifecycle labels/milestones and global gates with excluded budget/time management and enterprise architecture/ARB administration. Their shared definitions were deliberately outside earlier page approvals.
- [ ] Ensure inactive Architecture, Architecture Review, Technical Monitoring and Business Performance reference roles do not execute active automation flows.
- [ ] Remove/relabel misleading production deployment, production operations/monitoring and live performance assertions in remaining screens while preserving supported development checks and permitted simulation.
- [ ] Keep production data/credentials/contact/rollout, cross-region project-data sharing and other-market delivery outside the current agreed POC scope unless explicitly changed. This is not a Japan-only limitation on the platform's design.
- [ ] Keep new ML training/tuning/hosting, supplied-score changes, autonomous platform self-improvement and unrelated application maintenance excluded.
- [ ] Confirm all residual terminology/navigation after later page changes; do not globally delete working functionality solely because a reference role or route exists.

## Evidence and next developer action

1. Read [Developer handover](DEVELOPER_HANDOVER.md) and the completed page audits before editing shared files.
2. Start from the approved/completed Pages01–12 baseline. Preserve existing user edits and the original prototype target.
3. Pages13–15 and the corrected Page16 local Design review scope are implemented and locally verified. Next review the standalone prototype runtime and **Page17 Plan**, then Build. Runnable generated code, database execution and formal enterprise/MetLife acceptance remain open.
4. Assign one writer per shared file, verify each affected page plus integration boundaries, retain evidence, and provide an exact tested browser route on every completion.
5. Update this checklist only from demonstrated evidence. Leave actual service/deployment/UAT tasks unchecked until their own acceptance passes.

Supporting inventory: [remaining Master/route scan](evidence/master-handover-inventory.md). Browser evidence uses isolated local profiles; synthetic QA projects were not injected into the user's saved browser storage. One provisional Page12 baseline capture was overwritten during work and is explicitly identified as later evidence in its audit; the preserved source snapshot and independent acceptance evidence remain available.


### Prototype tour blank-screen correction — 17 November 2026

Fixed the Japan walkthrough opening the India-only WhatsApp/SMS template screen with zero workflows. T42 now opens Japan's populated sign-up screen while preserving India's template preview. Unsupported template links fall back to sign-up; the screen selector matches the rendered content and includes the template option only where supplied. Tour narration describes navigation without promising India-only language controls in Japan. Read-only previews expose no approval button and disable change requests.

Verified Japan's Japanese form and India's five template cards in the browser; market-content regression and seven project-tour checks pass. Static checker: zero errors/warnings. Changes remain unstaged; temporary screenshot removed. This verifies sample UI, not a running generated application or external messaging.


### Design walkthrough visibility and Next behavior — 17 November 2026

Fixed competing scroll actions: the Design page no longer scrolls to coverage after the tour targets review/sign-off. The tour waits for page mounts and positions the target below the visible sticky header immediately; supporting access notes retain their independent scrolling. Consecutive Design steps now highlight distinct surfaces: component-flow summary, history control, screen gallery, output-review checklist and exact-version sign-off. Narration references the current Architecture / Prototype & review navigation. The 65-step sequence and approval requirements are preserved.

Verification: 14 automated tests pass, including visible spotlight checks for all 15 Design steps in Japan and India, three mobile review targets, single-step Next progression for both markets, and the complete 65-step tour regression. A real browser Next click moved directly from output review to visible sign-off without manual scrolling. Static checks: zero errors/warnings; syntax and whitespace checks pass. Temporary screenshot removed; staged index unchanged.

Files: `assets/js/tour.js`, `assets/js/pages/design.js`, `assets/js/data/tour-steps.js`, `dev/check.js`, `docs/CONTRACT.md`, new `dev/design-tour-visibility.test.js` and extended `dev/tour-project.test.js` (paths relative to `metlife-lead-nurture-aiae`).
