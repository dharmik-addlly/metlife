# Page 14 — Data Flow review

Status: **approved, implemented and locally verified** — 16 November 2026.

The original review followed “go for data flow”. The user subsequently approved implementation: “do changes for data flow after changes done then update md file accordingly”. P14-01–P14-08 are implemented. Original source/model findings below are historical preimplementation evidence. Verification was local to the implementing agent; no independent Astra acceptance is claimed. No PNGs or browser-verification files are retained.

## Scope and authority

Route: `data.html?sys=<saved-project-id>&view=flow`. Cover the diagram, stage input/output contracts, flow-version review, exact-version Data Owner approval and immediate continuation to ER. Preserve completed Sources/Mapping behavior. ER model contents, generated migrations, whole-stage Data approval and later lifecycle screens remain separate scopes.

Authoritative Master sections:

- [Delivery workflow, p109](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-AGENT-MAP): current permitted inputs and named human review of the exact output version; unresolved dependencies hold affected work.
- [Data design, p121](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-DATA): stable source/mapping/target identity; explicit conversion/constraints/defaults; failure hold with safe reason and source reference; unchanged supplied scores; no uncertain identity merging.
- [Data readiness, p211](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-AGENTS-PLAN): feasible paths and dependent gaps; documented fields versus accessible test inputs; missing consent/identifiers/rules require owner clarification; availability is not permission.
- [Integration, p51](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#PRD-INTEGRATION): approved service contracts/owners; connected, mocked and untested paths remain distinct; no new model training or supplied-score recalculation.

## Historical preimplementation findings

| Finding | Evidence and consequence |
|---|---|
| Fixed lineage ignores saved mapping contracts | `pages/data.js:552` builds stages/cards/links from `lib(ctx).flow`; flow uses the fixed regional content. It does not consume the approved `sys.data.mapping` version, actual source-field IDs, exclusion decisions, conversions or safe holds. Current mapping approval guards page entry, but does not establish that the displayed body matches that mapping. |
| Unsupported verification claims | `pages/data.js:604` always renders **Verified**. Loader description at `:584` claims contract validation; `data/data-design.js:985` defines timed simulated steps without executing records or remote services. Draft, reviewed and executed evidence are not distinguished. |
| Approval bypass at mutation boundary | `data/data-design.js:877` treats flow approval as generic artifact status mutation. An ephemeral probe approved `art-data-flow` with `unknown-actor`, no approved mapping and no current Cases approval. The configured Data Owner was `p-kenji`; recorded reviewer became the unknown actor. |
| Stale approval persists | After the probe changed `sys.requirements.version`, `designApproved(sys,'art-data-flow')` remained true. `:893` checks only artifact status for flow. `artFlow` at `:873` records generic artifact dependencies/working revision rather than an exact flow contract and input basis. |
| Diagram ordering is inferred from object order | `flowSpec` connects each system stage to the preceding stage. Japan order is capture → consent → routing → nurture → priority → handoff → match. The matching stage is appended after handoff despite its text saying matching precedes follow-up. No persisted dependency/branch/hold graph establishes the actual order. |
| Reference behavior can conflict with agreed scope | Japan flow copy says events raise/recalculate scores and describes active email sending/Salesforce handoff, while some source permissions/connections may be unknown or contract-only. Reference process ideas must not become asserted approved rules or connected runtime behavior. |
| Approval automatically advances | `pages/data.js:832` approves, starts `data.model` and navigates immediately. There is no separate current-version Continue decision. `data.model` at `data/data-design.js:999` has no prerequisite guard. Direct ER entry/start can bypass the intended immediate dependency. |
| No controlled flow-content review | The current flow exposes read-only fixed contracts and a generic chat change request. There is no local immutable flow history, reviewed-rule editor, compare or input-refresh preview preserving human decisions. Reopening mutates the artifact rather than recording a new flow output version. |

The mutation probe used a synthetic in-memory project and existing model helpers; it did not modify saved browser data. This was a source/model review, not browser acceptance. Rendering, keyboard and mobile findings must be verified during implementation.

## Approved bounded implementation scope

| ID | Change | Boundary |
|---|---|---|
| P14-01 | Build project-local lineage from the exact approved mapping version: source record/version/field → mapping ID and reviewed conversion/constraints → target → declared consuming step/destination. Carry exclusions and safe holds explicitly. Label regional stage ideas as reference proposals until reviewed. | Reuse Mapping and Sources predicates and snapshots. Do not invent business stages, target consumers, external endpoints, consent or samples. Missing lineage needs a recorded owner/action and holds affected work. |
| P14-02 | Introduce immutable flow-contract versions with exact mapping/Requirements/Cases/source/target basis, stage/edge IDs and separate human review records. Add native history, controlled new draft, Compare and explicit refresh preview/Apply/Cancel. | Preserve valid human edits and historical approvals; stale input holds current release. Use a flow-specific slice, not a generic version framework. |
| P14-03 | Provide a compact editor for stage purpose, source/target bindings, mapping/rule references, dependency order, branches, handoffs, constraints and safe failure/hold routes. Record destination/interface reference and documented/mocked/connected/untested evidence with owner and reason. | Local contract review only. No fabricated remote connection, execution result, statistical confidence, automatic identity merge or changed supplied score. Missing mandatory consent/identifiers/rules cannot be waived by assigning an owner. |
| P14-04 | Validate all edits at the model boundary: known current actor, exact project/version/basis, existing mapping/field/stage references, valid dependency graph and documented branches/holds. Keep unresolved contract gaps visible and block inappropriate normal-output paths. Preserve typed edits on concurrent rejection. | Retain useful diagram lanes/grouping and offer a keyboard-friendly contract list. Save/Cancel/reload must preserve decisions. Approved contracts describe intended behavior; they are not proof of executed validation. |
| P14-05 | Replace unconditional Verified/validation claims with truthful proposal, contract review, approved, stale and held states. Separate reviewed contract coverage from actual execution evidence and external integration availability. | Keep useful stage/link counts, but derive them from the selected actual flow version. A mock or human-recorded connection assertion does not prove a live integration. |
| P14-06 | Require the actual session user matching the configured Data Owner to approve the exact current, fully reviewed flow version. Reject unknown, unauthorized, missing, duplicate, stale and direct bypass submissions. Reopen creates a new draft. | Flow-only approval; do not approve the whole Data gate or force a persona. Reuse the existing configured role rather than adding a role. |
| P14-07 | Signing remains on Data Flow. Show a separate Continue to ER after current approval. Guard flow preparation/retry/completion and the immediate `data.model` start/completion/route boundary against stale or unapproved flow inputs. | Only ER's entry dependency is included. ER body/protection/schema/migration/whole-stage approval redesign remains out of scope. No silent generation or navigation on signing. |
| P14-08 | Verify fresh/legacy/historical states, mapping refresh/source replacement, constraints and safe holds, invalid references/dependencies, unchanged scores, actual reviewer, stale/concurrent decisions, isolation, reload, explicit continuation and desktop/mobile/keyboard behavior. Update progress documents with results. | Keep model regression tests. Honor the user's cleanup preference: do not retain PNGs or extra browser fixture/verification files; summarize browser results in this audit. No independent Astra verification is implied. |

Likely write set: flow-specific portions of `assets/js/pages/data.js` and `assets/js/data/data-design.js`, scoped Data CSS and flow tour narration; narrow vocabulary allowance only if needed; a persistent flow model regression test. Modify the flow widget only if actual rendering/accessibility needs it. One writer owns shared files. No React/backend, global lifecycle rewrite, seed-hook/storage reset, ER body or production integration work is proposed.

## Reviewable acceptance criteria

1. Replacing or editing a mapping changes the current flow basis and blocks stale release; the displayed source/mapping/rule/target lineage matches the selected version.
2. A safe-held required input has a visible no-output route and cannot appear as an ordinary connected send/handoff. Missing consent/identity/business rules remain held.
3. Reference stages and untested connections never appear as executed or verified results. Supplied scores remain unchanged.
4. Flow content/history is project-local; saved changes produce immutable versions; refresh/compare preserve prior content and human decisions with renewed review where required.
5. Unknown/wrong/missing actors, malformed references, invalid dependencies and stale direct actions cannot approve or release. Only the actual configured Data Owner can sign.
6. Approval does not navigate or start ER. Explicit Continue and direct ER/job paths require current flow approval; later ER content remains unchanged.
7. Save/Cancel, concurrent-edit preservation, historical read-only access, reload, keyboard alternatives and mobile wrapping pass local verification. Sources/Mapping regressions remain passing.

**Implementation approval received and scope completed.** The receiving developer explicitly authorized the changes. Local prototype verification is separate from MetLife formal acceptance.


## Completed implementation

| Plan | Delivered behavior |
|---|---|
| P14-01 | Flow snapshots capture actual source record/version/field, mapping ID, unchanged conversion/constraints, target and declared consumer. The diagram/list uses these saved bindings; exclusions and required safe holds are visible. Regional process names remain reference ideas, not automatically approved stages. |
| P14-02 | `sys.data.flowContracts` stores immutable `versions`, `currentId` and separate `reviews`. Save/remove, controlled new draft and refresh create versions. Native history and Compare reopen prior contracts read-only. Refresh previews added stages and obsolete mapping/hold bindings; human text survives, changed input basis requires renewed review. Stale history remains readable while release is blocked. |
| P14-03 | The stage editor records title/purpose, mapping and input/output bindings, constraints/rule references, explicit dependencies, conditional normal/hold branches, failure route, owner and reason. Destination/interface/authorization/evidence references are recorded separately from connection status. Missing-input owner/actions persist as unresolved no-output holds. No stage edit can change a saved mapping conversion or supplied score. |
| P14-04 | Model guards validate actual current actor, project, version/basis, IDs, source/target bindings, explicit create/update, dependency/branch destinations and acyclic graph. Invalid dependencies, incomplete coverage and required holds block approval. Holds propagate through all declared dependencies; the diagram suppresses affected ordinary outputs. Concurrent rejection keeps typed sheet content. |
| P14-05 | Removed unconditional Verified and simulated validation claims. Labels distinguish proposal, reviewed contract, stale version, required hold and actual version-bound approval. Connections are documented/mocked/untested or owner-reported; none is presented as tested by this prototype. Diagram stages and links reflect the selected version, not regional object order. |
| P14-06 | The actual session user matching the configured Data Owner signs the exact current flow version. Unknown/wrong/forged/missing actors, stale or duplicate submissions and raw legacy artifact-status shortcuts cannot release the flow. Reopening creates a new draft and retains prior review records. |
| P14-07 | Signing stays on Flow. Separate Continue to ER starts the eligible ER job and opens its route. Current-flow predicates/signatures guard ER entry, start/retry and completion, and flow preparation/retry/completion uses current approved mapping inputs. A new mapping invalidates flow release immediately; a newly approved mapping still requires flow refresh/review. The default Data-stage route selects Flow until current approval exists. ER contents and whole-stage approval were not redesigned. |
| P14-08 | Model/browser checks covered fresh and historical states, Japan/India model behavior, invalid bindings/branches/cycles, owner/actor checks, source replacement, pending inputs, unchanged scores, stale/concurrent edits, refresh, project isolation, reload, explicit continuation and desktop/mobile/native-dialog keyboard behavior. Progress documents are updated; temporary browser material was removed. |

Changed prototype paths: flow-specific logic in `assets/js/data/data-design.js` and `assets/js/pages/data.js`, scoped `assets/css/pages/data.css`, flow-only narration in `assets/js/data/tour-steps.js`, and new `dev/data-flow.test.js`. The existing flow widget is reused. No dependencies, React/backend changes, global role rewrite, seed-hook changes, storage reset, commits, pushes or deployment were introduced.

### Verification summary

- **14/14 Data Flow model groups** passed, covering contracts, actors, exact versions, dependencies/branches, holds, source changes, refresh, history, job prerequisites, isolation and supplied scores.
- **12/12 Mapping model groups** passed; the completed Page13 behavior remains the upstream baseline.
- **3/3 existing Context browser regressions** passed with the existing launcher outside the sandbox.
- **35 browser assertions** passed: 19 editor/history/approval/rendering assertions, 10 reload/mobile/ER/stale-input assertions, and six normal-output/interface/dependency-hold assertions. The isolated retained-source fixture used eight sources and 18 actual mapped fields. A further stale-history check confirmed read-only history remains available with no release/edit controls when mapping approval changes.
- Desktop **1440×900** and mobile **390×844** had no horizontal document overflow. The native historical-contract dialog retained keyboard focus on Tab and closed on Escape. The read-only reference preview provided no live approvals or Verified claim.
- Application self-test reported no runtime errors or external requests. Approval persisted through reload in local storage. Connection and mapping choices in browser checks were explicitly synthetic test decisions, not real business approval.
- JavaScript syntax, static checking (**zero errors / zero warnings**) and diff-whitespace checks passed.

Run retained tests from the repository root:

```sh
node metlife-lead-nurture-aiae/dev/data-flow.test.js
node metlife-lead-nurture-aiae/dev/field-mapping.test.js
```

From the prototype directory, run `node dev/check.js` and `node --test dev/context-clarifications.test.js`. A supported headless Chrome/Edge launcher is required for the latter. The browser checks used an isolated session and temporary scripts only. Per the user's cleanup preference, no PNGs, browser fixtures, result logs or verification helper files were added to the repository; temporary scratch scripts were removed after use. This Markdown retains the verification summary rather than replay artifacts.

### Routes, editable state and limits

Tested saved route (isolated synthetic fixture): `data.html?sys=newsletter-subscriber-nurture-with-consultation-handoff&view=flow&coach=0&freeze=1`. Normal work substitutes the user's actual saved project ID: `data.html?sys=<saved-project-id>&view=flow`. A draft with current approved mapping inputs is editable by a known current reviewer. Historical, approved and stale versions are read-only; refresh/new draft is required for further review. Only the actual configured Data Owner may approve.

Tested read-only reference route: `data.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=flow&at=data.mapping&u=1&coach=0`. Reference process ideas and lack of live saved approvals are explicit.

The contract model conservatively blocks ordinary processing/handoffs throughout the local flow while any required mapping source remains held. Scoped per-record release would require separately approved applicability rules; it is not inferred from prose or ownership alone. A reviewed no-output design can be approved for subsequent schema review, but never represents actual message sending or a runnable processing path. Flow-specific decisions cannot waive missing consent/identifiers or override mapping constraints.

This is a local design-contract prototype. No records, external APIs, model calls, message sends or database migrations were executed by Data Flow. Owner-reported connection evidence is not independently tested. Browser-local quota/fallback limitations still apply. There was no independent Astra run or complete lifecycle/MetLife QA/UAT acceptance.

**Next scope:** Page15 ER/data model review (`data.html?view=model`), including schema provenance, relationships, constraints, protection, versioned review and its legacy whole-stage approval shortcuts. Only the ER entry prerequisite was corrected in Page14.


## Client presentation refinement — 16 November 2026

The user requested a client-ready presentation after the reference tour showed unstyled text, zero stages and an empty contract view. Flow-only presentation in `assets/js/pages/data.js` and scoped rules in `assets/css/pages/data.css` now provide:

- A connected, numbered seven-step illustrative journey for available regional reference stages, with source/destination context and concise preview labels. The India and Japan reference pages no longer lead with an empty diagram or empty sign-off section.
- A shorter page heading/subtitle, compact summary metrics, styled review holds, expandable actual stage/lineage/history details and a bounded, internally scrollable saved-version diagram.
- Responsive desktop/mobile styling using existing MetLife tokens and icons. The preview does not create a flow version, mapping approval or review record; it remains explicitly illustrative and read-only. Real saved flows continue using their actual contracts and approval guards.

The initial intermediate refresh showed new markup before its stylesheet rules had been written. The CSS is now present and browser-verified (`display: grid` for the journey). Checks passed at 1440×900 and 390×844: seven reference steps, no horizontal document overflow or runtime errors, no synthetic saved preview version/approval. A separate visual review passed with no blocking revisions. Nine saved-flow UI assertions passed, including actual holds/diagram availability, incomplete-review validation, Cancel, Save and stale-editor content preservation. Existing Flow, Mapping and ER regression suites pass; static checking reports zero errors/warnings, and syntax/whitespace checks pass.

The newer ER rendering/editor section was compared against the existing staged version and is unchanged. No model helpers, approval predicates, seed/storage definitions or ER behavior were modified. Existing staged changes were preserved byte-for-byte; all presentation edits and these progress notes remain unstaged for the user's review. No PNGs or browser-verification helpers/results are retained in the repository; temporary checks were cleaned up.

Tested illustrative routes: `data.html?sys=in-lead-nurturing&view=flow&at=data.mapping&u=1&coach=0` and `data.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=flow&at=data.mapping&u=1&coach=0`. Actual saved work continues at `data.html?sys=<saved-project-id>&view=flow`, with the existing editable-draft versus read-only historical/approved/stale rules.
