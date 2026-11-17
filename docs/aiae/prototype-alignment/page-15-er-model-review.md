# Page 15 — ER / data model review

Status: **approved, implemented and locally verified** — 16 November 2026.

The original review followed “go for data flow”, so the next bounded scope is the ER / data model (`data.html?view=model`). The user then approved implementation: “for next task you have to follow same patter create a review file do changes and update me files properly so i can see the progress”. P15-01–P15-08 are implemented. Original source findings below are historical pre-implementation evidence. Verification was local to the implementing agent; no independent Astra acceptance is claimed. No PNGs or browser-verification files are retained.

## Scope and authority

Route: `data.html?sys=<saved-project-id>&view=model`. Cover schema provenance, keys, nullability, uniqueness, relationships, referential actions, duplicate policy, protection items, the migration record, versioned review and the legacy whole-stage Data approval shortcuts. Preserve completed Sources/Mapping/Flow behavior. Later lifecycle screens remain separate scopes.

Authoritative Master sections:

- [Data model, storage and integrity, p121](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-DATA): stable mapping ID with source saved output/field and target entity/column; type, length/precision, unit and permitted values; required versus nullable; empty versus absent; range/format; timezone; conversion; explicit default with owner confirmation for a missing business default; primary/foreign keys, cardinality, unique constraints, referential actions and duplicate policy without silently merging uncertain identities; failure route with mapping ID and safe reason; migration revision and parent revision, affected fields, transformation, constraint checks and recovery method, with an owner decision for destructive changes.
- [Delivery workflow, p109](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-AGENT-MAP): current permitted inputs and named human review of the exact output version; unresolved dependencies hold affected work.
- [Data readiness, p211](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-AGENTS-PLAN): documented fields versus accessible test inputs; missing consent, identifiers or rules require owner clarification; availability is not permission.
- [Data lifecycle, p168](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#TDD-DATA-LIFECYCLE): region and accountable roles, duration, purpose, hold rule, backup expiry and approving reference for each retention class.

## Historical pre-implementation findings

| Finding | Evidence and consequence |
|---|---|
| The diagram ignores the approved mapping and flow | `pages/data.js` built the ERD from the fixed library entities. The Page13 mapping contract (type, required/null/default/conversion, exclusions, safe holds) and the Page14 flow lineage were never read. An excluded or held source looked identical to a reviewed one. |
| Provenance used legacy mapping state | `DM.provenance` read `s.map`, the pre-Page13 state, so the “Gets its value from” detail could disagree with the approved mapping version shown on the Flow page. |
| Protection items were self-attested booleans | `setProtection` stored `s.protection[id] = true` with no actor, time, version, reason or reference, and the list came from the fixed library `c.protection`. Checking an item asserted nothing about the schema. |
| Approval checked every protection item for you | `data-approve-model` looped over `c.protection` and set each item to checked inside the same commit that approved the Data stage, so the Data protection checklist could never fail. |
| The whole Data stage was approved as a side effect | The same action set `DM.state(sys).done`, `matched`, called `AIAE.lifecycle.approveAsPersonas(sys,'data')` — signing the Business Owner and Data Owner roles as the named personas rather than as the actual session user — and forced the gate status to `approved`. |
| Approval navigated and started downstream work | The action started `design.architecture` and `design.prototype` and redirected to Design & Architecture after 350 ms. There was no separate Continue decision. |
| Stale ER approval persisted | `DM.designApproved(sys,'art-database-design')` only checked the artifact status. `onCheckpoint('data.model')` forced `art-data-mapping` and `art-data-flow` to `approved`, and `onCheckpoint('data.approved')` approved all three artifacts and checked every protection item, regardless of the exact-version reviews. |
| No versioned schema review | There was no schema version, history, Compare or refresh. A change request only flipped the artifact status back to draft, and the artifact version was the global working revision number. |
| No schema decisions could be recorded | The diagram was read-only. Key choice, nullability, uniqueness, referential action, duplicate policy, retention reference, migration revision and recovery method had no place in the model. |
| The job claimed work it did not do | `data.model` steps said “Compiling canonical entity structures” and “Applying MetLife data protection and retention policies — PII masking and access control”, while `complete` only called `sync`. No schema, policy or migration was produced. |
| The loader overstated the work | The page announced “Synthesizing relational schema, primary & foreign keys, table cardinality, and compliance controls” and “Validates foreign key relationships, personal data (PII) tags, and relational integrity”. |

The mutation review used source reading and an isolated model probe; it did not modify saved browser data. Rendering, keyboard and mobile findings were verified during implementation.

## Approved bounded implementation scope

| ID | Change | Boundary |
|---|---|---|
| P15-01 | Build the schema from the current approved mapping and flow versions: every target column carries its actual source record/version/field, mapping ID and unchanged conversion/constraints, or an explicit safe hold. Library-only columns stay reference proposals until a human records where the value comes from. Before a schema version exists, the page still shows the reference entity skeleton, labelled as a reference proposal with no approval. | Reuse the Mapping and Flow predicates. Do not invent entities, columns, consumers, endpoints, consent or samples. A held input produces no output and cannot claim a default. |
| P15-02 | Introduce immutable schema versions with the exact mapping/flow version basis, per-column and per-relationship contracts, a separate human review record and the migration record. Add native history, controlled new draft, Compare and explicit refresh preview/Apply/Cancel. | Preserve valid human edits and historical approvals; a changed input basis holds the current release. The input basis is fingerprinted, not copied, so versions stay small. |
| P15-03 | Provide a compact editor for each column (decision, stored type, key, referenced column, required, nullable, unique, default, protection class, retention reference, value source, reason), each relationship (cardinality, referential action, unique constraint, duplicate policy, reason), each protection item (decision, reference, note, reason, pending owner/action) and the migration record (revision, parent revision, affected fields, transformation, constraint checks, recovery method, destructive flag, owner decision, reason). | Local contract review only. No fabricated connection, executed migration, statistical confidence, automatic identity merge or changed supplied score. Missing consent, identifiers or rules cannot be waived by assigning an owner. |
| P15-04 | Validate all edits at the model boundary: known current actor, exact project/version/basis, existing target and relationship references, supported decisions, acyclic and complete coverage, and a named owner decision for destructive changes. Keep unresolved gaps visible and block the release. | A visible batch review may record several column or relationship decisions at once, but every included decision is listed before it is confirmed. Save/Cancel/reload preserve decisions. |
| P15-05 | Replace unsupported claims with truthful states: proposal, reviewed contract, stale version, held input, approved. Separate reviewed schema coverage from applied protection, executed migrations and live integrations. | Keep useful table, relation and protection counts, derived from the selected version. |
| P15-06 | Require the actual session user matching the configured Data Owner to approve the exact current, fully reviewed schema version. Reject unknown, unauthorized, missing, duplicate, stale and direct bypass submissions. Reopening creates a new draft. | Schema-only approval. Do not approve the whole Data stage and do not force a persona. Reuse the existing configured role. |
| P15-07 | The whole Data stage sign-off stays a separate human decision that requires the current schema approval and records the actual user for their role. Signing the schema no longer starts jobs or navigates; a separate Continue moves to Design & Architecture. Guard the schema entry, job and completion against stale or unapproved flow inputs. | Only the ER entry prerequisite and the legacy shortcuts are in scope. Later Data, Design and lifecycle screens remain separate scopes. No silent generation or navigation on signing. |
| P15-08 | Verify fresh/legacy/historical states, source replacement, invalid references, decisions, dependencies, holds, unchanged scores, the actual reviewer, stale and concurrent decisions, isolation, reload, explicit continuation and desktop/mobile/keyboard behavior. Update the progress documents. | Keep the model regression tests. Honor the cleanup preference: no PNGs, browser fixtures or verification files are retained; browser results are summarized in this audit. |
Likely write set: the ER portions of `assets/js/pages/data.js` and `assets/js/data/data-design.js`, scoped Data CSS and the ER tour narration; a persistent schema model regression test. Modify the flow widget only if actual rendering or accessibility needs it. One writer owns shared files. No React/backend, global lifecycle rewrite, seed-hook/storage reset, Design body or production integration work is proposed.

## Reviewable acceptance criteria

1. The displayed schema matches the selected version and the approved mapping: reviewed sources, unchanged conversions and constraints, exclusions and required safe holds are visible; reference-only columns stay proposals.
2. A safe-held required input produces a visible no-output column that cannot carry a default value, and missing consent, identifiers and business rules remain held.
3. Reference columns and untested connections never appear as executed or verified results. Supplied scores remain unchanged.
4. Schema content and history are project-local; saved changes produce immutable versions; refresh and Compare preserve prior content and human decisions, with renewed review where the input basis changed.
5. Unknown, wrong, missing, malformed, invalid and stale submissions cannot approve or release. Only the actual configured Data Owner can sign the schema.
6. Schema approval does not approve the whole Data stage, start jobs or navigate. The Data stage sign-off is a separate human decision, and the move to Design & Architecture is explicit.
7. Save/Cancel, concurrent-edit protection, historical read-only access, reload, keyboard alternatives and mobile wrapping pass local verification. Sources, Mapping and Flow regressions remain passing.

**Implementation approval received and scope completed.** The receiving developer explicitly authorized the changes. Local prototype verification is separate from MetLife formal acceptance.

## Completed implementation

| Plan | Delivered behavior |
|---|---|
| P15-01 | `sys.data.modelContracts` lineage is built from the current approved mapping version and the current flow version. Each target column records the actual source references, mapping IDs and the unchanged mapping contract, or the safe hold reason. Library-only columns remain reference proposals with the reference origin shown. |
| P15-02 | Immutable schema versions with `versions`, `currentId` and separate `reviews`. Every saved contract creates a version. Native history selection is read-only, Compare shows the previous and selected snapshots, and refresh previews new and obsolete contracts; human text survives while a changed input basis requires renewed review. The input basis is fingerprinted, so a version stays small. |
| P15-03 | Editors record the column decision, type, key, referenced column, required, nullable, unique, default, protection class, retention reference, value source and reason; the relationship cardinality, referential action, unique constraint and duplicate policy; the protection decision, reference, note, reason and pending owner/action; and the migration revision, parent revision, affected fields, transformation, constraint checks, recovery method, destructive flag and owner decision. A column marked not needed disappears from the diagram. |
| P15-04 | The model boundary validates the actor, project, version, basis, target and relationship references, supported decision values, destructive-owner rules and coverage. A visible batch review records each included decision separately. Invalid, stale and foreign submissions are rejected and typed content is preserved. |
| P15-05 | Unconditional “Verified” and simulated validation claims were removed from the page and the job. Labels distinguish proposal, reviewed contract, stale version, required hold and approved version. The job now prepares a reviewable draft and says so. |
| P15-06 | Only the actual session user matching the configured Data Owner signs the exact current schema version. Unknown, wrong, forged, missing, stale and duplicate submissions reject. Artifact status alone cannot satisfy the schema approval, and reopening creates a new draft. |
| P15-07 | Signing stays on the ER page. The Data stage sign-off is a separate action that records the actual user for their role and requires the current schema approval; the checkpoint hooks no longer forge mapping, flow or schema approvals or pre-check protection items. A separate Continue to Design & Architecture starts the design work after the stage sign-off. |
| P15-08 | Model and browser checks covered fresh and historical states, Japan and India, invalid references and decisions, destructive referential actions, protection holds, owner and actor checks, source replacement, unchanged scores, stale and concurrent edits, refresh, project isolation, reload, explicit continuation and desktop/mobile behavior. Progress documents are updated; temporary browser material was removed. |

Changed prototype paths: the ER portions of `assets/js/data/data-design.js` and `assets/js/pages/data.js`, `assets/js/data/tour-steps.js`, scoped `assets/css/pages/data.css` for the flow empty state, and new `dev/er-model.test.js`. The existing ERD widget is reused. No dependencies, React/backend changes, global role rewrite, storage reset, commits, pushes or deployments were introduced.

### Verification summary

- **17/17 ER / data model model groups** passed, covering lineage, actors, exact versions, column and relationship decisions, holds, protection reviews, destructive changes, migration records, isolation and supplied scores.
- **14/14 Data Flow model groups** and **12/12 Mapping model groups** passed; the completed Page13 and Page14 behavior remains the upstream baseline.
- **19 browser assertions** passed: rendering and truthful copy, protection panel, contract list and migration record, release holds, the disabled approve action, the column, batch, relationship and migration editors, version history, actor refusal, the Data Owner sign-off, the approved state after reload, the separate Data stage sign-off, mobile layout and a clean runtime.
- **Demo-tour highlights** for the Data flow (`lead-flow`) and the ER diagram (`erd`) now resolve to visible content in every state. The flow view shows an explicit "no local flow contract version is prepared" panel instead of an empty highlighted band, and the ER page carries the `erd` tour key in the preparing, not-prepared and prepared states, so the tour no longer reports "the highlighted area is not on this screen yet".
- **The ER view always shows a diagram.** Before a schema version exists — which is the case in the read-only tour preview — the page renders the reference entity skeleton with its relations under a "Reference proposal — no saved schema version in this view" notice, states that no column decision or migration record exists and that nothing is approved or applied, and keeps the "Prepare the schema" action in saved work. Local check: 7 tables, 40 columns and 6 relations rendered in the tour view with no runtime errors.
- Desktop **1440×900** and mobile **390×844** had no horizontal document overflow. The application reported no runtime errors and no external requests.
- Approval survived a reload in the isolated local session. The isolated fixture uses seven reviewed sources with two fields each; the browser-local storage quota fallback remains an existing prototype limitation and is not changed by this scope.
- JavaScript syntax, static checking (**zero errors / zero warnings**) and diff-whitespace checks passed.

Run the retained tests from the repository root:

```sh
node metlife-lead-nurture-aiae/dev/er-model.test.js
node metlife-lead-nurture-aiae/dev/data-flow.test.js
node metlife-lead-nurture-aiae/dev/field-mapping.test.js
```

From the prototype directory, run `node dev/check.js`. The browser checks used an isolated session, an isolated fixture built from the retained Pages 11–12 checkpoint and temporary scripts only. Per the user's cleanup preference, no PNGs, browser fixtures, result logs or verification helper files were added to the repository; the temporary scratch script was removed after use. This Markdown retains the verification summary rather than replay artifacts.

### Routes, editable state and limits

Tested saved route (isolated fixture): `data.html?sys=newsletter-subscriber-nurture-with-consultation-handoff&view=model&coach=0&freeze=1`. Normal work substitutes the user's actual saved project ID: `data.html?sys=<saved-project-id>&view=model`. Historical, approved and stale versions are read-only; a new draft or a refresh is required for further review. Only the actual configured Data Owner may approve the schema, and the Data stage sign-off remains a separate decision by its named approvers.

The schema contract model is a local design record. It does not create a table, apply a migration, execute a constraint, mask a field or prove that a protection rule is in force. A destructive referential action requires a destructive migration record with a named owner decision. A safe-held required input keeps a no-output column and cannot claim a default value. Supplied scores are unchanged.

This is a local design-contract prototype. No records, external APIs, model calls, message sends or database migrations were executed by the ER page. The Data stage sign-off uses the existing lifecycle gate and its named roles. There was no independent Astra run or complete lifecycle/MetLife QA/UAT acceptance.

**Next scope:** the remaining lifecycle after the Data stage — Design & Architecture and prototype review (`design.html?view=architecture`), followed by the Plan/Build and later stages. The Design body, its approvals and generated code remain unproved by Page15.
