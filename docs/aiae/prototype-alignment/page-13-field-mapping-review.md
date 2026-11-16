# Page 13 — Field mapping review

Status: **reviewed; approval pending; implementation not started**. Handover priority supersedes further implementation. Reviewed 16 November 2026 by Astra after Pages 11 and 12 passed.

Scope: `data.html?sys=<saved-project>&view=mapping`, its canvas/inspector, local mapping decisions and immediate Data Flow continuation. Data Flow/ER bodies and the whole-stage Data approval are separate reviews.

## Evidence and authoritative requirements

- Master `AIAE_Master_Sign_Off.html#TDD-DATA`, page 121, source line 8462: stable mapping ID; actual source saved output/field and target entity/column; type, length/precision, unit, permitted values; required/null/empty/default/format/timezone/conversion decisions. Missing business defaults require owner confirmation. Invalid records retain a source reference, mapping ID and safe hold reason; supplied scores remain unchanged.
- Master `#TDD-AGENT-MAP`, page 109, source line 8446: dependent outputs require current inputs and applicable named review of the exact output version.
- Master `#TDD-AGENTS-PLAN`, pages 206 and 211, source line 8512: mapping reads approved field details/permitted test input, distinguishes documented fields from accessible samples, and holds missing consent/identifiers/rules for owner clarification.
- Existing mapping-specific role is **Data Owner** (`assets/js/model.js:227`). The later whole Data gate uses Business Owner and Data Owner (`core.js:204`); this plan does not merge those decisions or invent a new role.

Independent [browser baseline](evidence/page-13/baseline/facts.json), [desktop](evidence/page-13/baseline/mapping-desktop.png), [mobile](evidence/page-13/baseline/mapping-mobile.png), [reusable probe](evidence/page-13/review-mapping.cjs), and [supporting source facts](evidence/page-13/mapping-audit-facts.md).

The isolated saved project had eight individually reviewed source records containing 18 fields. The canvas still displayed 21 static reference fields, including names absent from the reviewed uploaded files. At **18/21 mapped, 1 conflict, 2 unmapped and 1 required target unresolved**, clicking **Approve Field Mapping** approved artifact Version 1 as Aiko, silently accepted eight suggestions and navigated to Data Flow. The conflicts and missing fields remained. No runtime errors/external requests occurred. Mobile had no horizontal document overflow, but its summary strip partially clipped the last metric.

Relevant source: `pages/data.js:327` builds nodes from the static library; `:392` inspector; `:463` renderer; `:826` approval action. `data/data-design.js:568` resolves library mappings, `:650` coarse mutations, `:768` unguarded artifact approval, `:867` matching job.

## Proposed changes for separate approval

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

Approval: **not received**. Implementation and acceptance: **pending**. This page is not checked off in the developer handover.
