# Page 13 — Field mapping review

Status: **approved, implemented and locally verified — 16 November 2026**. The receiving developer approved the eight changes below. Historical Astra findings and baseline evidence are retained; this continuation did not include a separate independent Astra verification.

Scope: `data.html?sys=<saved-project>&view=mapping`, its canvas/inspector, local mapping decisions and immediate Data Flow continuation. Data Flow/ER bodies and the whole-stage Data approval are separate reviews.

## Evidence and authoritative requirements

- Master `AIAE_Master_Sign_Off.html#TDD-DATA`, page 121, source line 8462: stable mapping ID; actual source saved output/field and target entity/column; type, length/precision, unit, permitted values; required/null/empty/default/format/timezone/conversion decisions. Missing business defaults require owner confirmation. Invalid records retain a source reference, mapping ID and safe hold reason; supplied scores remain unchanged.
- Master `#TDD-AGENT-MAP`, page 109, source line 8446: dependent outputs require current inputs and applicable named review of the exact output version.
- Master `#TDD-AGENTS-PLAN`, pages 206 and 211, source line 8512: mapping reads approved field details/permitted test input, distinguishes documented fields from accessible samples, and holds missing consent/identifiers/rules for owner clarification.
- Existing mapping-specific role is **Data Owner** (`assets/js/model.js:227`). The later whole Data gate uses Business Owner and Data Owner (`core.js:204`); this plan does not merge those decisions or invent a new role.

Independent [browser baseline](evidence/page-13/baseline/facts.json), [desktop](evidence/page-13/baseline/mapping-desktop.png), [mobile](evidence/page-13/baseline/mapping-mobile.png), [reusable probe](evidence/page-13/review-mapping.cjs), and [supporting source facts](evidence/page-13/mapping-audit-facts.md).

The isolated saved project had eight individually reviewed source records containing 18 fields. The canvas still displayed 21 static reference fields, including names absent from the reviewed uploaded files. At **18/21 mapped, 1 conflict, 2 unmapped and 1 required target unresolved**, clicking **Approve Field Mapping** approved artifact Version 1 as Aiko, silently accepted eight suggestions and navigated to Data Flow. The conflicts and missing fields remained. No runtime errors/external requests occurred. Mobile had no horizontal document overflow, but its summary strip partially clipped the last metric.

Relevant source: `pages/data.js:327` builds nodes from the static library; `:392` inspector; `:463` renderer; `:826` approval action. `data/data-design.js:568` resolves library mappings, `:650` coarse mutations, `:768` unguarded artifact approval, `:867` matching job.

## Approved implementation scope (original plan)

| ID | Change | Preserve / boundary |
|---|---|---|
| P13-01 | Build source nodes/counts from the current reviewed source-record field lists. Bind stable source record/version/field identifiers and actual provenance. Keep reference proposals explicitly labeled; do not claim statistical AI confidence or sample inspection that did not run. | Retain canvas, grouping, connections, inspector and documented target model. Never infer unavailable uploaded fields or expose static sample values as extracted records. |
| P13-02 | Save project-local immutable mapping versions tied to exact Requirements/Cases/source reviews and target/rule basis. Add version selection, controlled new draft, Compare and explicit refresh preview/Apply/Cancel preserving human decisions where their fields remain valid. | Historical/approved versions stay readable; changed upstream basis holds current release rather than overwriting history. No generic version framework. |
| P13-03 | Add compact mapping/rule editing for actual source/target, type and applicable length/precision/unit/permitted-values, required/null/empty/default/format/timezone/conversion treatment, failure/hold reason and references. Support explicit not-applicable with reason and missing-input owner/action. | Do not invent defaults, identities, scores or execution evidence. Required business rules remain blocking until decided; responsibility alone cannot waive missing consent/identifier/rule. |
| P13-04 | Make Accept/Remove/Connect/conflict precedence/Not needed/required-target decisions validate actual current field/rule IDs, actor, version and project. Save/Cancel/reload retain work; stale concurrent saves reject without discarding typed edits. Replace one-click assumed defaults with explicit recorded decisions/reasons. | Keep useful interactions and existing IDs. An explicit batch-review preview may replace the confidence shortcut, with every included decision visible; signing never auto-accepts suggestions. |
| P13-05 | Separate proposed, individually reviewed, unresolved and excluded counts. Required targets and included sources need valid reviewed mapping/rule or a justified permitted exclusion. Preserve per-version actor/time review independently of content snapshots. | “Mapped” cannot mean validated/executed. Keep local contract-only work distinguishable from accessible test inputs. |
| P13-06 | Require the actually configured Data Owner to sign the exact current mapping version after all required decisions and source readiness pass. Reject unauthorized, unknown, missing, stale and duplicate direct submissions. | Mapping-only approval; no forced actor and no whole Data-stage approval. Other artifacts/gates keep existing behavior pending their own reviews. |
| P13-07 | Replace automatic redirect/job start with **Continue to Data Flow** only after current mapping approval. Guard mapping mount/retry/job completion/direct model/action paths and the immediate flow-start predicate against stale inputs. | Reuse completed Cases/source readiness predicates. Data Flow/ER renderers, later job outputs and global gate definitions are outside scope. |
| P13-08 | Verify fresh/legacy/historical/stale states, source replacement, malformed decisions, conflicts/defaults/score preservation, authorized review, explicit continuation, project isolation, keyboard/canvas alternatives and mobile inspector/summary. Update mapping tour/caption references only. | Read-only legacy tour remains truthful. No claims of remote matching or runtime validation. |

Likely owned files: mapping-only `assets/js/pages/data.js`, mapping state/actions/jobs in `assets/js/data/data-design.js`, mapping CSS and referenced tour steps. A narrow `art-data-mapping` branch in existing approval/reopen/readiness helpers and a `data.flow` start guard are the explicit shared dependencies; other artifact behavior stays unchanged. One writer owns each shared file during integration.

Historical approval state at the original handover: **not received**. Superseded by the receiving-developer approval and implementation below.


## Implementation and local acceptance — 16 November 2026

User authorization: “yes do changes also update .md file after that so i will be updated by the progress”. Work began on `dharmik-dev` at `90ee596`; existing staged documentation was preserved. The Page13 scope is implemented. Data Flow/ER bodies and whole-stage Data approval remain outside this sign-off.

| Plan | Delivered behavior |
|---|---|
| P13-01 | Canvas uses actual source-record fields, saved source versions and provenance. The retained eight-source fixture renders its 18 fields rather than the former 21 static in-scope fields. Stable field IDs derive from source record and exact field name. Remaining reference proposals are labeled without statistical confidence or extracted samples. |
| P13-02 | `sys.data.mapping.versions` holds immutable snapshots; `currentId` selects the live draft and `reviews` stores separate version-bound human approvals. Every saved content change creates a version. Native history selection is read-only, Compare shows the selected/previous snapshots, and refresh has preview/Apply/Cancel. Valid contracts survive refresh; changed input basis requires renewed review. |
| P13-03 | Contract editor records source/target and type, length/precision, unit, allowed values, required/null/empty/default/format/timezone/conversion treatments, failure reason, reference and decision reason. Non-applicable properties require a reason. Missing-input owner/action persists as an unresolved decision. Required-source safe holds explicitly produce no output and cannot manufacture consent or a default. |
| P13-04 | Validated model actions reject unknown IDs, malformed decisions, foreign projects, unknown/forged actors and stale editor versions/bases. Stale saves keep the sheet and typed content. Connect opens review; Remove/undo create new versions. Conflict precedence must identify an actual winning source. Legacy bulk/assumed-default helpers cannot approve contracts. |
| P13-05 | Proposals, reviewed contracts, conflicts, excluded fields and unresolved release holds are distinct. Per-decision actor/time remains in each immutable version. Supplied scores permit only unchanged score output. A reviewed contract is never presented as executed transformation evidence. |
| P13-06 | Only the actual session user matching the configured Data Owner can sign the exact current version/basis. Missing, unknown, unauthorized, duplicate, changed-owner, stale-input and unresolved submissions reject. Artifact status alone cannot satisfy current mapping approval. |
| P13-07 | Signing stays on Field mapping. A separate Continue starts Data Flow. Matching uses current Cases/source predicates and captured input signature; retries cannot overwrite existing contracts. Flow start/retry/completion and direct route rendering require current mapping approval. Source changes hold the transition immediately. |
| P13-08 | Model checks cover Japan/India, malformed and stale states, source replacement, missing rules, scores, project isolation, reload and job preservation. Browser checks cover actual retained source readiness, Save/Cancel, concurrent typed-edit protection, refresh, history, actual reviewer, explicit continuation and 390px layout/inspector. Read-only reference tour remains distinct from saved work. |

Changed prototype files: `assets/js/data/data-design.js`, `assets/js/pages/data.js`, `assets/js/widgets/mapping-canvas.js`, `assets/js/data/tour-steps.js`, `assets/css/pages/data.css`, `dev/check.js`, and new `dev/field-mapping.test.js`. Changes to the widget are limited to truthful proposal/review labels. No global role, seed-hook, storage-key, React or backend changes were made.

### Verification summary

Before cleanup, local checks passed: 12 model groups, 16 browser workflow checks, nine history/mobile/transition checks, and three existing Context regressions. Static checking reported zero errors/warnings; syntax and whitespace checks passed. Desktop was checked at 1440×900 and mobile at 390×844, with no horizontal document overflow. Application self-test reported no runtime errors or external requests.

At the user's request, the newly created browser fixture helper, browser acceptance scripts, screenshots, result files, test logs and source-hash record were removed after verification. The original handover baseline evidence remains. These results are a summary of the completed run; the removed artifacts are no longer retained for replay or inspection.

The implementation's dependency-free model regression test remains runnable from the repository root:

```sh
node metlife-lead-nurture-aiae/dev/field-mapping.test.js
```

These checks were performed by the implementing agent. They do not replace independent Astra review, full lifecycle regression, actual transformation execution or MetLife QA/UAT/acceptance. The browser fixture used synthetic mapping decisions, not business-approved mapping content.

### Tested routes and next work

Saved, editable draft route: `data.html?sys=newsletter-subscriber-nurture-with-consultation-handoff&view=mapping&coach=0&freeze=1` in the isolated fixture; normal users substitute their own saved project ID. Historical/approved versions are read-only. New draft creates an editable current version; only the configured actual Data Owner may approve.

Read-only reference route: `data.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=mapping&at=data.mapping&u=1&coach=0`. This supplies reference proposals and unknown/current-input holds, not live source reviews or approvals.

Next: a separate bounded review of `data.html?view=flow`, followed by `data.html?view=model`. Their existing bodies, later approvals and generated database behavior have not been certified by Page13.


## Field Mapping presentation refinement — 16 November 2026

The client-facing Mapping page now places the source-to-target canvas before review lists. A compact cover and version toolbar replace the oversized summary; source fields and required target decisions are grouped into styled, expandable sections. All prerequisite reasons remain accessible in a collapsed disclosure. Technical identifiers and provenance remain available as secondary details.

Read-only reference previews show labeled reference counts and proposal details, omit the empty version selector, and do not imply saved contracts or approvals. The reference inspector explains its illustrative status. Saved drafts retain version/history, refresh, comparison, contract review, exclusion, safe-hold and approval controls with the existing guards. No model, action-handler, Flow or ER implementation changed.

Local verification: Mapping/Flow/ER model suites passed; JavaScript syntax, whitespace and static checks passed (zero errors/warnings). Desktop 1440px and mobile 390px browser self-tests reported no runtime errors, dead controls, missing targets, external requests or document overflow. An isolated saved draft retained version/history/refresh/compare controls; opening a contract worked, incomplete Save was rejected, and Cancel preserved Version 1. A separate visual evaluation passed desktop/tablet/mobile, expanded decisions and the reference inspector. These checks do not establish runtime transformation or business acceptance.

Existing staged work was preserved byte-for-byte; all presentation and documentation changes remain unstaged. Temporary browser material was kept outside the repository and removed after verification.
