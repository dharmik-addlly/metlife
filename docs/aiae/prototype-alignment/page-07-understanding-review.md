# Page 07 — Understanding

Status: **complete - implemented and independently verified**, 16 November 2026.

Approval recorded 16 November 2026: the user said **"approved"** for P07-01-P07-08 and requested a concrete browser route in each completed-page handoff. GPT-6 Sol implements; GPT-6 Astra independently verifies. Current working tree was clean before implementation.

Reviewed 13 November 2026 by GPT-6 Astra after Page06 passed 11 independent browser groups and 3 focused existing tests. Scope: **`context.html?sys=…&view=analysis`** — analysis progress, combined understanding, source details, evidence disclosures, corrections/pending inputs and this view's transition to Context package. Context package contents/approval, general conversation drawer and later routes are separate reviews.

The platform is market-agnostic **AIAE Lead Management**. Japan is the depicted project. Do not call it an “example”; preserve other-market data and compatible navigation.

## Source requirements

Authoritative file: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.

| Evidence | Requirement and application here |
|---|---|
| `#PRD-01`, p24, line7429 — discovery/context | Retain answer source, owner and unknowns; allow conflicting answers to be corrected. The summary must carry the saved questionnaire's unresolved responsibilities and distinguish corrections from approvals. |
| `#PRD-01`, p24 — initial gap assessment | “Separate facts, assumptions and missing inputs”; record gap impact, priority, owner and treatment. Reviewed gaps link to their source and resulting requirement or recorded hold. Understanding needs visible, actionable gaps, not only an unowned promise that AIAE will ask later. Downstream requirement linking is outside this page. |
| `#TDD-AGENT-MAP`, p94, line7562 | Context uses permitted source versions; output includes business request, approved source list, process boundary and pending inputs. Each missing source input has owner/action; “Unsafe or unreadable input holds affected work.” A source chip cannot turn a held file into usable evidence. |
| `#PRD-RULES`, p35, line7429 | “Unknown authority cannot be treated as permission.” Missing mandatory approval blocks affected action. Source ownership/permitted use must not be invented from a project-level role or default text. |
| `#SAD-04`, p62, line7473 | UI systems records are projects; source metadata records version and readiness. Filename patterns are not verified version metadata. |

The master is textual: the exact controls and arrangement below are proposed implementation choices, not a claimed pixel specification. Sample Japan business rules remain project content; this review does not invent replacement thresholds or claim production validation.

## Preserve

The grouped understanding covers goals, journeys, data, channels, consent, handoff and tests. Keep the project header, readable topic layout, source links, working expandable evidence, current stored fact corrections, source-preview/review controls, Request changes, analysis start/retry and Context package destination. Keep existing approval records and questionnaire history. Preserve draft understanding when information is incomplete; saving a business answer is not human approval.

## Confirmed findings

1. **Gap/conflict callouts render raw HTML.** Desktop/mobile display literal `<div class="u-callout…">` strings. String concatenation of safe template fragments in `combinedUnderstanding` loses their template identity. This is a rendering defect, not a new visual requirement.
2. **Held evidence still appears authoritative.** A project with two quarantined files and an unreadable journey file still displays their statements and “High confidence” badges. A banner simultaneously says quarantined files were not used. Confidence is derived from the presence of citation/assumption metadata, without checking source availability. Assumptions can receive High confidence merely because they are labelled assumptions.
3. **Questionnaire unknowns disappear from this view.** Saved handoff responsibility (Aiko, “Confirm permitted advisor destination”) and secondary measure responsibility (Yuki, “Agree the success measure”) exist in state but are absent from Understanding. The summary counts skipped questions as clarification answers. Static gap messages offer no owner/action, impact, priority or treatment controls.
4. **Source details are guessed.** `sourceVersion` parses `v…` from filenames; every row shows the project's Data Owner as the file's accountable owner; missing permitted use defaults to “Design this system only · sample data.” Confirm source details only records a global actor/time, so it can confirm guessed/incomplete values.
5. **Evidence correction is incomplete on the active screen.** Existing Looks right/Correct this handlers exist, but combined Understanding evidence rows expose neither. The synthesis uses saved corrections while the evidence quote always uses original `f.text`, without identifying original versus corrected text. Conflict guidance points vaguely to “the conversation” without a relevant action. General Request changes remains useful and will be preserved.
6. **Progress, states and navigation overclaim.** Progress derives files-read counts from percentage, including held files. Subtitle says every file/answer was understood. Empty state sends the current project to the new-project wizard. Simulated states lack the explicit local simulation treatment used on Page06. Shared `ctx-retry` clears the current view instead of explicitly restoring Understanding. T12–T14 use India/Priya targets or unsupported extraction/sanitization claims; T14 highlights a missing active `still-need` section.
7. **Package creation has no local readiness check.** `ctx-open-package` immediately starts drafting regardless of held files or missing input responsibility. This page must not imply usable/approved evidence or silently release affected work. Package rendering and actual approval gates need their own later review.

Source references (pre-change): `assets/js/pages/context.js:19` (`readDone`), `:33`–`:51` (source metadata), `:134` (states), `:357` (progress), `:422`–`:519` (combined understanding/evidence/actions), `:616` (view), `:947` (subtitle), `:1032` (retry), `:1040` (fact correction), `:1062` (source confirmation), `:1145` (package transition). Tours: `assets/js/data/tour-steps.js:102`–`:122` (T12–T14).

## Proposed changes for approval

| ID | Concrete change | Boundary/preserve |
|---|---|---|
| P07-01 | Use **Context · Understanding** for this view's caption and **Review the draft understanding, its evidence and pending inputs.** for the subtitle. Summary counts eligible/held inputs and answered/unresolved entries separately. Repair gap/conflict markup as safe templates. | Retain layout, typography and topic content. No global lifecycle rewrite or broad terminology replacement. |
| P07-02 | Replace inferred confidence with evidence states: **Source-linked draft**, **Assumption**, **Needs review**, or **Held source**. Resolve cited source IDs against this project's current records (including docId mappings). Exclude held/unreadable/missing-source statements from usable synthesis; retain them in evidence as unavailable, with the reason. Do not silently treat an unavailable citation as an assumption. | Preserve original facts/citations for audit and historic questionnaire snapshots. No invented extraction, probabilities or approvals. Other eligible statements remain reviewable. |
| P07-03 | Add **Pending inputs and decisions**. Carry Page06 primary/secondary unknowns with their saved owner/action and a link to Edit latest answers. Expose topic gaps/conflicts with source, impact, priority, accountable workspace person and treatment/next action, initially **Not recorded** where absent. Allow these gap details to be saved/cancelled locally; a deliberate **Hold** remains visible. | Minimal project-local records keyed to existing gap/fact IDs; no generic workflow engine. Do not rewrite questionnaires from this screen or invent owners/priorities. Preserve responsibility through reload and project switching. Do not require invented answers merely to keep draft understanding available. |
| P07-04 | Source details show explicit recorded version, per-source accountable owner and permitted use, otherwise **Not recorded**. Add a compact **Edit source details** control for those fields. Confirm only the actual reviewed metadata, recording actor/time and the source records reviewed; later metadata/source changes make that confirmation stale. Missing required details remain pending with owner/action instead of being confirmed by default. | The project Data Owner may be shown as the reviewer, never silently copied as every file's owner. Preserve actual supplied metadata. No filename version inference, fake hashes or permission grants. Limit helpers to the Understanding panel; package/source workspace renderers remain unchanged. |
| P07-05 | Evidence shows original statement, current correction (when any), source availability and assumption/gap/conflict status. Expose the existing correction action within relevant evidence rows; retain original text/source and record correction actor/time. Label it a user correction, not approval. Add explicit actions to review questionnaire answers or the existing conversation as appropriate to the identified issue. | Reuse existing local sheet/handlers with narrow metadata additions. Keep Request changes and the general conversation drawer implementation unchanged. Do not alter saved historical snapshots. |
| P07-06 | Make progress reflect actual eligible queued/reading/read/held source states; use concise sample-processing wording where the implementation is simulated. Add explicit nonmutating loading/error/empty handling and an Understanding-specific Retry/Return. True no-input state uses the existing current-project Add file action. | Preserve start/cancel/retry behavior and source holds. No backend extraction or new upload pipeline. Existing global retry behavior for other views remains untouched. |
| P07-07 | Guard **Create Context Package** on this view and its action handler. Explain held/unreadable sources affecting the package, unreviewed/missing source permission details, and missing required input responsibility; prevent starting that affected drafting action until those conditions are addressed through existing review/remove/replace and metadata/responsibility controls. Keep **Open Context Package** available for already approved records. | An unresolved question with recorded owner/action is not automatically a new blanket blocker; it remains a pending input in draft context. Do not alter global lifecycle gates or package approval logic. This guard protects the transition from Understanding only; other downstream entry points remain subject to later review. |
| P07-08 | Update **T12–T14 only** to Japan/Aiko, actual eligible-input progress, draft evidence and pending responsibilities. Correct tour targets to existing Understanding controls. Keep source metadata/evidence/pending controls usable on mobile and by keyboard. | No other tour chapters, role fixtures or market defaults. No user-visible “example” branding or invented live security/extraction claims. |

## Explicit implementation boundary

Likely changes: Understanding sections and its local handlers in `assets/js/pages/context.js`; narrowly necessary local helpers/state and Context CSS; Understanding-only title/caption in `core.js`/`shell.js`; T12–T14; focused checker/test expectations. Source metadata edits use actual `sys.context.sources` fields and local confirmation records; correction/gap records stay on this project's context. New source metadata becomes available to Page06's existing source-reference selector on future saves, while earlier questionnaire snapshots remain immutable. This cross-page data effect is explicitly proposed.

Do not change Context package bodies or approval handlers, source-security clearance permissions, questionnaire submit/history, general conversation drawer, shared components/people fixtures, global stage gates or later pages. Do not broadly change `sourceVersion`/`sourceUse` calls used by other views: use Understanding-scoped metadata rendering. Existing legacy sidebar Budget/ARB descriptions remain recorded for their own review, not certified here. No React/frontend tree changes.

## Baseline evidence and limits

Independent installed Edge/CDP: [desktop](evidence/page-07/baseline/desktop.png), [evidence expanded](evidence/page-07/baseline/evidence-open.png), [mobile](evidence/page-07/baseline/mobile.png), [runner](evidence/page-07/review-understanding.cjs), [baseline notes](evidence/page-07/baseline/review-notes.json). Desktop 1440 × 900 and mobile 390 × 844 render without horizontal document overflow; evidence expands correctly. Long content intentionally scrolls. The seed baseline is an explicit read-only tour preview.

Separate current-project probe resumes Page06's saved data and completes the local analysis job in isolated browser state: [runner](evidence/page-07/review-held-understanding.cjs), [captured UI/state](evidence/page-07/hold-probe/captures.json), [results](evidence/page-07/hold-probe/results.json), [held/unresolved screenshot](evidence/page-07/hold-probe/held-and-unresolved.png). It confirms held facts remain displayed and saved questionnaire responsibility is absent. No external requests or runtime errors in that probe. No real file extraction is asserted.

The additional simulated-state baseline attempt was interrupted during navigation; no completed browser assertion is claimed for those states. Their proposed corrections are supported by the source above and require post-approval browser verification. No package body or downstream route was functionally reviewed.

## Approval and verification gate

- User approval: **pending** for P07-01–P07-08 and the explicitly listed shared data/action dependencies.
- Implementation: **complete** by GPT-6 Sol; independently verified by GPT-6 Astra.
- Verify after implementation: rendered callouts (no literal markup); eligible/held/missing citations and assumptions; current corrections versus original evidence; owner/action and gap persistence/cancel/reload/project isolation; source metadata/stale confirmation; historical questionnaire immutability; actual progress/states/retry/current-project input route; package transition guards without altering approved records; desktop/mobile/keyboard/tours; preserved questionnaire and unchanged package/global boundaries.
- Next page after this page passes: **Context package**, for a separate approval plan.

## Implementation and verification

P07-01-P07-08 are complete. Six prototype files changed: `assets/js/pages/context.js`, `assets/css/pages/context.css`, `assets/js/core.js`, `assets/js/shell.js`, `assets/js/data/tour-steps.js`, and `dev/check.js`. Changes remain within the approved Understanding view, local source/gap/correction records, title/caption and tour/checker boundaries.

Source metadata stays factual. Missing version/owner remains Not recorded with valid pending responsibility; reviewing that actual nullable record is labelled Reviewed with pending details. This alone does not force invented metadata or block draft work. Missing permitted use, missing valid responsibility, stale review, held/unavailable cited evidence and deliberate Hold still block this view's package-creation action. Source confirmation snapshots include actual metadata and pending responsibility. Current edits do not rewrite questionnaire history.

Independent installed Edge/CDP checks: **14 groups passed**, no runtime errors or external requests. [Runner](evidence/page-07/verify-understanding.cjs), [results](evidence/page-07/verified/results.json). Coverage: safe callouts and evidence states; carried primary/secondary unknowns; source edit/cancel/validation/pending responsibility/confirmation/staleness; gap edits and Hold; held/unreadable/missing cited facts excluded from synthesis; original evidence versus attributed corrections; package guards and successful drafting with responsibly assigned unknowns; nonmutating simulated states/Understanding retry/current-project Add file; actual progress counts; mobile controls/focus and Page06 review/edit; approved package navigation without restarting drafting; concrete Japan route/tour targets; direct project isolation; protected source boundaries.

Passing groups were retained while targeted remaining groups ran after corrections. The initial broad comparison of old fixture records against tour-preview state included existing text normalization and the synthesized preview project; it was replaced with a direct test that edits a loaded cloned project through the real form and verifies the original context remains exactly unchanged. Source hashes independently confirm untouched questionnaire rendering/submit, package rendering/approval, general drawer, shared components, workspace fixtures, wizard and source-job definitions.

Corrections found during verification: imported unknown owners cannot count as valid responsibility; validation errors retain typed source values; stale source review remains visible; and a confirmed source panel stays open while editing so its controls remain reachable by keyboard/mobile. Existing T14's definition now targets Pending inputs and decisions; its pre-existing exclusion from the active tour sequence is preserved. Active T12/T13 targets pass.

Visual evidence: [desktop](evidence/page-07/verified/desktop.png), [stale source review](evidence/page-07/verified/source-stale.png), [held evidence](evidence/page-07/verified/held-evidence.png), [correction](evidence/page-07/verified/correction.png), [mobile](evidence/page-07/verified/mobile.png), [mobile source editor](evidence/page-07/verified/mobile-source-editor.png), [progress](evidence/page-07/verified/progress.png). No horizontal document overflow at 1440 x 900 or 390 x 844; long content and the source table retain appropriate scrolling.

Focused existing Page06 tests pass **3/3** using an invocation-only Edge override and 2000 ms smoke settling; [reproduction and results](evidence/page-07/focused-test-edge.md). The default short-wait smoke invocation was timing-sensitive; no shared test launcher or application source was changed to work around it. Final changed JavaScript syntax checks pass; `node dev/check.js` reports 0 errors and 0 warnings; `git diff --check` passes.

Limits: persistence and processing are local prototype behavior. A reviewed source record is not a permission grant, a correction is not approval, and the local guard does not certify other package-entry paths or downstream gates. Package contents/approval remain for the next review.

### Browser route

From the prototype base, open:

`context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=analysis&at=context.ready&u=1`

Full local file URL: `file:///D:/Addlly/MetLife/metlife/metlife-lead-nurture-aiae/context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=analysis&at=context.ready&u=1`.

This tested route is explicitly a **read-only Japan tour preview**, so it is suitable for visual review. [Route evidence](evidence/page-07/verified/browser-route.json), [screenshot](evidence/page-07/verified/browser-route-preview.png). For editable controls, enter through `index.html`, open/create a project, complete its starting inputs and clarification questions, then choose Context > Understanding. Its editable route is `context.html?sys=<that-project-id>&view=analysis`, without `at`; the project ID comes from that user's saved project. No localhost server address is claimed.
