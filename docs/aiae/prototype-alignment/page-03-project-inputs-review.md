# Page 03 — new-project inputs

Status: **complete**. Approved implementation and independent source/browser verification passed on 13 November 2026.

Approval recorded 13 November 2026: the user said **“approved”** for P03-01–P03-06 and the stated Inputs/dependency boundary. GPT-6 Sol implements; GPT-6 Astra independently verifies. Approvers and Repository implementation remain unapproved.

Reviewed 13 November 2026 by GPT-6 Astra after Page 02 passed its completion gate. Scope: **`new-system.html?step=start`**, the Inputs screen, its local document interactions, saved/empty/loading/error states and immediate Cancel/Continue destinations. The Approvers and Repository steps are separate subsequent review gates. Their bodies, role requirements, repository logic and downstream Context are outside this plan.

The platform is **AIAE Lead Management**, applicable across markets. Japan lead-management POC is the project being built; do not label it an “example.” Preserve compatible India data and explicit market links. Retain concise factual sample-data/local-preview disclosures.

## Authoritative evidence

Source: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.

| Anchor / printed page | Evidence and interpretation for this screen |
|---|---|
| `#SAD-04`, p62, line 7473 | “The interface calls a systems record a project.” Use Project for the displayed record; internal IDs/routes need not change. |
| `#PRD-01`, p24, line 7429 | Discovery retains answers' source, owner and unknowns. Projects keep files, permissions, reviewers and versions together. The entry may gather initial inputs without claiming they have already been approved or analysed. |
| `#TDD-AGENT-MAP`, p94, line 7562 | Context uses permitted source versions; its output includes the business request, process boundary and pending inputs. Each missing source has an owner and action. Unsafe/unreadable inputs hold affected work. This supports clear initial-input guidance, not a new claim that the browser performs security or permission checks. |

Japan-specific acceptance scope in the source does not make the platform Japan-exclusive. The user clarification controls platform framing. The source does not prescribe the exact card layout, upload categories, minimum entry-document count or new backend integrations.

## Baseline — preserve

- Existing three-step creation navigation, current workspace, editable suggested name, editable owner with workspace-person picker, optional description, four upload categories, multiple local files, sample documents, preview/removal, draft autosave, Cancel and Continue.
- Initial Japan name is **Japan Newsletter Subscriber Nurture with Consultation Handoff**; owner is **Aiko Tanaka**. These are project data, not platform branding; retain them.
- Existing minimum of one accepted document and a nonblank project name before Continue; no requirement to populate every upload category. This is existing behavior, not a newly inferred sign-off requirement.
- Source file handling accepts listed formats up to 20 MB. Text/Markdown/CSV/VTT have local text preview; binary documents are represented by metadata without actual document extraction. Existing “Added” does not mean approved, safe or parsed.
- Browser: fresh 1440 × 900 and 390 × 844 layouts have no horizontal page overflow. Vertical scrolling is needed for the document sections; preserve reachability and the sticky action bar. This is different from Page 01's unnecessary desktop overflow.
- Clicking Continue without documents shows the existing prompt. Use samples adds Japan documents; they persist on reload, and Continue reaches `new-system.html?step=people`. No project is created during this entry transition. No external requests or runtime errors occurred in the bounded baseline probe.

Source references: `assets/js/pages/new-system.js:59` (initial draft), `:142` (name resolution), `:157` (owner field), `:185` (local file handling), `:284` (simulated states), `:292` (document rows), `:320` (Inputs), `:469` (validation), `:530` (page title), `:553` (Continue), `:589` (samples); `assets/js/data/tour-steps.js:72` (T07); `assets/js/core.js:169` (route metadata).

## Approved changes implemented

| ID | Concrete change | Boundary / preservation |
|---|---|---|
| P03-01 | Inputs heading **New project**; fields **Project name**, **Project owner**; description placeholder **Purpose of this project**. Align owner-picker accessible labels, validation copy and this entry's browser title with **AIAE Lead Management**. | Preserve stored fields, IDs, default project name and owner editing. No renaming of fixture data. Scope runtime title/heading overrides to Inputs; later steps retain their separate review gate. Static HTML title/noscript may use the platform name as a route-wide fallback. |
| P03-02 | Add subtitle **Name your project and add the inputs you have.** Under Documents, add **Add permitted requirements, workflows, approved test data, rules or supplied API contracts. Start with what you have; unresolved required inputs hold the affected work.** | Keep the four categories, optional description and current one-document entry prerequisite. Do not require every category, add new consent/approval checkboxes or imply that upload grants permission. API contracts fit the existing Other category. |
| P03-03 | Add one concise local-file disclosure beside the format hint: **Files stay in this browser. Text files can be previewed; other formats are listed without content extraction.** Keep sample badges on sample documents and the existing **Use samples** action. | No external upload, parsing service, malware scanner or new integration. Preserve multi-file upload, size/format checks, text preview, per-file removal and draft persistence. No “example” labels. |
| P03-04 | For Inputs only, label loading/error as simulated: **Loading project inputs — simulated state**; **Draft loading error — simulated state** with **This state does not change your saved draft. Try again to reopen project inputs.** Keep Retry. | Do not assert a real service failed or saved data exists before it has been created. Keep empty-state behavior and entered draft data; do not change other wizard steps' simulations. |
| P03-05 | Update T07 to the Japan workspace/Aiko context, heading **Create a project**, describing name, owner and permitted source documents. Remove the claim that India is fixed by sign-in. Use explicit Japan workspace context and avoid forcing the India template. | Change T07 only; do not change T10/T11 or later chapters. Keep sample action and tour inclusion. Preserve other-market direct links outside this tour step. |
| P03-06 | Keep the existing visual structure and typography. Fit the short new guidance within the form and keep all upload controls/footer reachable at desktop/mobile sizes. Reconcile only the checker exceptions needed for the approved Inputs/T07 project terminology. | No redesign, font shrinking, hidden/clipped page scrolling or shared shell changes. No lifecycle/data migration or Approvers/Repository implementation. |

### Functional changes and removals

No existing feature is proposed for removal. No new backend or workflow capability is proposed. The behavior change is T07 entering the intended Japan project context; the remaining changes are entry terminology, guidance, state honesty and necessary layout accommodation. The minimum-input rule remains visible and functional. Approval or safety enforcement is not inferred from adding a file.

### Shared dependency boundary

`new-system.js` serves all wizard steps, and `core.js` computes browser titles. Any approved edit must be conditional on the Inputs view when affecting its title/state/copy; shared file location does not authorize later-step changes. Static HTML metadata/noscript branding and the narrowly matched checker allowance are the only planned route-wide effects. Preserve the existing `new-system.html?step=people` destination. No other page body is included.

## Rendered evidence

Local installed Edge in an isolated profile; no account or server requests. [Review runner](evidence/page-03/review-entry.cjs), [captured content/state](evidence/page-03/baseline/captures.json), [run result](evidence/page-03/baseline/results.json).

- [Desktop Inputs](evidence/page-03/baseline/start-1440.png), [mobile Inputs](evidence/page-03/baseline/start-390.png), [sample documents](evidence/page-03/baseline/sample-documents.png).
- [Loading](evidence/page-03/baseline/loading.png), [error](evidence/page-03/baseline/error.png), [empty](evidence/page-03/baseline/empty.png).

The baseline confirms rendering and sampled interactions, not full acceptance. Binary document parsing and external authorization are absent in this local prototype. Their implementation is not proposed by this page plan.

## Approval gate

- User approval: **received**, 13 November 2026, for P03-01–P03-06 and the stated dependency boundary.
- Implementation: **complete**, by GPT-6 Sol; independent verification by GPT-6 Astra **passed**.
- Verification after approval: fresh/saved drafts; exact entry copy and T07; current workspace/deep-link preservation; name/owner editing; document prerequisite; sample add/preview/remove; local text file preview and rejected-file state; reload persistence; loading/error/empty and Retry; Cancel and Continue targets; desktop/mobile overflow and keyboard access to files/footer. Confirm untouched later-step source/behavior boundary and preserved Pages 01–02 where shared metadata is affected.
- After this screen passes, review the **Approvers** step separately. No later-step implementation is authorized by this plan.

## Completion evidence — 13 November 2026

Changed implementation/checker files: `assets/js/pages/new-system.js`, `assets/js/core.js`, `assets/js/data/tour-steps.js`, `new-system.html`, and `dev/check.js`, under `metlife-lead-nurture-aiae`. No CSS change was needed. Inputs titles and simulations are conditional on the start view; T07 uses Japan context without a forced India template. The approved static HTML title/noscript fallback is the only route-wide branding change.

**11 independent verification groups passed**, with no runtime errors or external requests. [Runner](evidence/page-03/verify-inputs.cjs), [results](evidence/page-03/verified/results.json), and [later-step boundary hashes captured before implementation](evidence/page-03/boundary-before.json).

Verified the document prerequisite; name/owner/description edits and reload; real local File input events; text preview and Escape; unsupported/empty file rejection; individual removal; sample deduplication; saved draft preservation; loading/error/empty states and Retry; mobile control reachability; explicit India workspace context; Cancel/Continue destinations; T07; and unchanged underlying project records. Hash comparison confirmed the Approvers/Repository bodies, validation and creation functions remain unchanged. Source review confirmed shared title changes are scoped to Inputs.

Visual inspection at **1440 × 900** and **390 × 844** found readable guidance and no horizontal page overflow. Vertical scrolling remains available to reach all upload categories and the sticky actions. [Desktop](evidence/page-03/verified/desktop.png), [mobile](evidence/page-03/verified/mobile.png), [text preview](evidence/page-03/verified/text-preview.png), [rejected files](evidence/page-03/verified/rejected-files.png), and [sample documents](evidence/page-03/verified/sample-documents.png).

Page 01 remains exactly 650px tall at 1280 × 650; Page 02 retains its platform/project browser title and no horizontal overflow. Syntax checks, `node dev/check.js` (0 errors, 0 warnings), and `git diff --check` passed. The runner corrected two measurement assumptions (smooth scrolling and Windows newline normalization); no application defect was involved. `--remaining` retained previously passed groups rather than replaying the full sequence.

Limits: local Edge prototype verification; no binary-document extraction, external upload, live identity or real source-approval service is claimed. Existing upload size/type validation remains unchanged. Approvers and Repository are not approved by this completion; the next review is Approvers only.
