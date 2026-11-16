# Page 12 - Data sources and systems

Status: **complete - independently verified**. User approval recorded 16 November 2026 (Asia/Calcutta): **"approved"** for both Page11 and Page12 plans and their shared dependencies. Reviewed 16 November 2026. GPT-6 Sol captured isolated read-only evidence in parallel; GPT-6 Astra inspected the current source, master and evidence. Pages10 and11 are complete; Page12 was independently verified against their current approval predicates.

## Route and boundary

`data.html?sys=<saved-project-id>&view=sources`: source inventory/cards, field detail, local schema input, add/edit/confirm source, preparation states and immediate transition to Field mapping. Mapping, data flow, ER, Design and other Data-stage approval bodies remain outside this page.

Preview captured: `metlife-lead-nurture-aiae/data.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=sources&at=data.sources&u=1` (**read-only tour**). This prototype's next screen after Cases is Data sources, then Field mapping.

## Master support

Source: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.

- PRD Japan journeys/source-record intake, **page 38, line 8262**: approved synthetic/non-production inputs with documented meanings; source workbooks alone do not grant permission. Retain identifiers/intake context/errors, and hold/reject missing or invalid inputs.
- TDD input/source contract, **page 109, line 8395**: preserve uncertainty, source versions and permission; changed inputs invalidate derived work. Unsupported/unreadable material remains incomplete.
- TDD data design/field mapping, **page 119, line 8411**: actual source fields, types, allowed values and agreed null/conversion rules; unclear meaning/defaults require owners rather than guesses.
- Data Mapping & Feasibility Agent, **page 208, line 8461**: distinguish documented fields from accessible permitted test inputs; report feasible paths and missing inputs. Mapping runs only on ready inputs; this is not proof of live integration.

These support source readiness and truthful field/provenance controls. They do not require a new global Data Sources approval gate or remote connectivity tests.

## Baseline, defects and preserved behavior

Seven Japan systems are shown (five ingestion, one destination, one reference), with grouping, source/owner labels, gap notices, field detail, upload/replace and individual confirmation. Preserve that useful layout, the multi-market platform, existing project data and navigation.

Confirmed source and captured UI:

1. Footer **Approve Data Sources** is enabled at 0/7; `pages/data.js:727` calls `DM.confirmAll`, starts mapping and navigates. `data/data-design.js:636`-`:638` stores a confirmation toggle and bulk-confirms without checking inputs.
2. `pages/data.js:892` accepts workbook/CSV/JSON, waits 600 ms, never reads bytes, sets field count to at least 10 and reports parsing success. It mutates reference content and auto-confirms.
3. Field detail (`pages/data.js:852`) reads static nodes, sometimes none despite a positive card count, and presents reference values as extracted fields.
4. Added sources are considered confirmed immediately and get invented field count 5 and existence/link defaults (`pages/data.js:920`; `data/data-design.js:550`, `:639`). Description alone cannot prove a schema or permission.
5. Local source confirmation is distinct from the later Data gate. Preserve that distinction; no whole-stage approval or downstream Design release is implied.

[Audit and citations](evidence/page-12-data-sources-parallel/findings.md), [later desktop](evidence/page-12-data-sources-parallel/post-change-desktop.png), [later mobile](evidence/page-12-data-sources-parallel/post-change-mobile.png), [later captured state](evidence/page-12-data-sources-parallel/post-change-desktop.json) (these later captures are not the original baseline; see provenance correction below). Desktop 1440 x 900/mobile 390 x 844 had no horizontal overflow or runtime errors. Mutation findings are from source trace, not claimed as executed interactions in the read-only preview. Astra's Page10 source comparison confirms both Data files are unchanged; upstream Requirements approval has since been corrected, and Page11's case guard must be consumed explicitly.

## Proposed changes

| ID | Concrete change | Preserve / limit |
|---|---|---|
| P12-01 | Keep **Data sources and systems**; explain **Review source definitions, field evidence and permitted test inputs before mapping.** Label documented contracts/reference fields separately from locally parsed schema and permitted samples. Counts come from actual saved field lists. | Keep seven seeded source descriptions as documented references; do not claim connection, extraction, permission or confirmation from their presence. |
| P12-02 | Add project-local source records with actual source/document version, owner, permitted-use statement, field definition/evidence and pending owner/action. Retain available metadata and explicit unknowns. Editing a source invalidates its current confirmation and dependent readiness while retaining prior review records. | Preserve source IDs and gaps. Availability is not permission. Do not mutate shared regional fixtures or another project. |
| P12-03 | Make local upload truthful: read supported CSV/JSON and show the actual parsed field names plus local preview/errors before acceptance; Save/Cancel/replace persists a project-local result. Workbook types that cannot actually be parsed remain **Received - field review required**, with an explicit manual documented-field entry path. | Keep supported file intake without fake parse success or invented field counts. No external parser/AI service is required; unsupported/malformed input cannot auto-confirm. No embedded links or macros execute. |
| P12-04 | Make View fields show the selected source's real saved/documented field list, provenance and missing definitions. Add/edit source starts **Needs review** with zero/unknown fields until recorded. Allow explicit field names/types/meaning and source references; unresolved required meanings stay held with responsibility. | Keep existing field-detail presentation and source/destination/reference grouping. No hardcoded sample value is presented as an extracted customer record. |
| P12-05 | Individual **Confirm source** validates the exact current source record, known project actor and required field/provenance/permission evidence; record actor/time/version and the actual review. Missing required inputs remain pending. Documented contracts may support draft mapping when their meaning is confirmed; lack of a sample remains visible and cannot imply sample access or execution readiness. | Preserve existing role permissions and individual Undo. Do not add a new universal role/gate. Unknown nonessential metadata can remain with owner/action; missing required fields or permission for supplied data cannot be waived silently. |
| P12-06 | Remove footer bulk-confirm. Use **Continue to Field mapping**, enabled only for the current reviewed source set and current upstream Requirements/Cases approval. Recheck in the action and scoped preparation/mapping-start boundary; no false confirmation through direct URL/callback. Block affected sources with clear reasons and preserve previously saved work. | This is source-readiness continuation, not whole Data-stage approval. No auto-confirm, remote access assertion or Data/Design signoff. Mapping/flow/ER bodies stay unchanged. |
| P12-07 | Verify local add/upload/replace/preview/cancel/reload, invalid/unreadable files, stale review, unknown owner/permission, source/project isolation, loading/error/empty retry, keyboard/mobile and exact next destination. Update only this source screen's referenced tour/caption text. | Keep market-neutral platform naming and normal Japan project terminology; no 'example' labels. |

## Dependency-aware parallel implementation

Likely files: source-only portions/actions of `pages/data.js`, source records/counts/readiness/jobs in `data/data-design.js`, source-scoped CSS and referenced tour steps. A source-specific shared predicate may be needed to protect preparation and direct mapping-start callers; its ownership and callers must be listed during implementation. No mapping renderer or global lifecycle redesign is included.

Both page plans were explicitly approved on 16 November 2026. Separate workers are implementing Cases files and Data files concurrently. **One designated writer** owns shared `model.js`/tour or other shared changes; agree the current-case-approval predicate first. Data UI/intake can proceed independently, while its final continuation integrates only after the Cases guard is stable. Astra verifies each page and the combined Cases-to-Sources path before completion.

## Approval gate

User approval: **received**, 16 November 2026. Implementation: **complete**. Final acceptance: **passed independent Astra verification**. The current preview is evidence, not a claim that new source-intake or readiness functions already work. Completion will include the tested route, actual file-format limitations and editable/read-only status.


## Completed implementation and independent acceptance - 16 November 2026

Implemented P12-01 through P12-07. Source records are project-local, versioned and individually reviewed. Native CSV/JSON intake reads actual bytes, previews local fields/rows, validates permission and preserves Cancel/stale-edit behavior. Workbooks remain received/unparsed and use manual field definitions. Source cards resolve the selected actual reference. No upload/add/bulk action auto-confirms; mapping continuation and delayed completion require current Cases/Requirements approval and current reviewed sources.

Nine Sources-specific functional groups passed: current upstream entry; actual BOM/quoted CSV preview/permission/Cancel; malformed/empty/duplicate input plus JSON array/object and workbook; metadata editing/reload/manual workbook fields/exact review; stale upload/direct editor rejection; zero-field unreviewed Add source; invalid permission/field payload and source evidence guards; individual reviews plus explicit continuation/project isolation; actual paused mapping invalidation after changed-and-reconfirmed source. Three shared groups cover mobile/keyboard/states, exact routes and protected source/shared-gate semantics.

Tested browser route: `metlife-lead-nurture-aiae/data.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=sources&at=data.sources&u=1`. This is a read-only tour of documented references, initially 0/7 reviewed. For editable functionality use the saved project's **Continue to Data sources** after current QA Lead and Business Owner case approval. The isolated editable route used `data.html?sys=newsletter-subscriber-nurture-with-consultation-handoff&view=sources`; QA storage is not installed into the user's browser.

Limits: local CSV/JSON files under 2 MB; preview retains the first three rows. XLS/XLSX are not parsed, and their field definitions require human entry. No external connections, production data access or actual schema extraction from workbook bytes is claimed.

Evidence provenance correction: the worker accidentally replaced the original provisional Page12 desktop/mobile capture files while checking the implementation. Those later captures are explicitly renamed `post-change-*` in the provisional evidence directory. They are not baseline screenshots. Original defect findings remain supported by the preserved pre-change source snapshot; independent before/after interaction evidence for this implementation is under `evidence/pages-11-12/verified`.

Combined acceptance: **19 functional browser groups passed**, plus no runtime errors or external requests. Desktop 1440 x 900 and mobile 390 x 844 checked; dialogs retain keyboard focus and Escape, with no horizontal document overflow. The real native file picker was driven through Edge CDP using a trusted user gesture. Earlier passing groups were retained across targeted corrections; the runner checkpoints the isolated fixture. **3/3 focused Context clarification regressions passed** using the documented disposable Edge launcher override. JavaScript syntax checks and `git diff --check` passed; static checker: **0 errors, 0 warnings**.

Nine implementation files changed across both pages: Cases page/data/CSS, Sources page/data/CSS, testCases-only `model.js`, T30 tour steps and the static checker vocabulary. Core, shell, general drawer/components and Context sources are unchanged from this pair's baseline. Requirements review data/render spans and Data mapping/flow/model renderers match pre-change source. Differential checks preserve unrelated gates' approval capabilities.

Evidence: [independent runner](evidence/pages-11-12/verify-cases-sources.cjs), [accepted checks](evidence/pages-11-12/verified/results.json), [source boundaries](evidence/pages-11-12/verified/source-boundary.json), [exact route captures](evidence/pages-11-12/verified/tested-routes.json). Field mapping remains a separate unapproved page review.
