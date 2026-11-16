# Page 04 — project reviewers and contacts

Status: **complete**. Approved implementation and independent source/browser verification passed on 13 November 2026.

Approval recorded 13 November 2026: the user said **“approved”** for P04-01–P04-07, including the two UI removals and preserved legacy-data boundary. GPT-6 Sol implements in `metlife-lead-nurture-aiae`; GPT-6 Astra independently verifies. Repository implementation remains unapproved.

Reviewed 13 November 2026 by GPT-6 Astra after Page 03 passed verification. Scope: **`new-system.html?step=people`**, its reviewer assignments, saved/default/empty/loading/error presentations, T10 and immediate Back/Continue navigation. Inputs remains complete; Repository is the next separate gate. No repository or downstream approval-page implementation is included.

## Source of truth

`docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`:

| Anchor / page / source line | Applicable requirement |
|---|---|
| `#PRD-BUILD-FEATURES`, p25, line7429 | Named review, approval and escalation are supported; only optional gates may be disabled. Required approval cannot be bypassed. |
| `#PRD-RULES`, p35, line7429 | Required human decisions have a trigger, named approver/deputy, evidence, mandatory/optional setting and escalation. Missing mandatory approval blocks the affected action. |
| `#PRD-platform-scope`, p36, line7429 | ARB workflow, enterprise approval/evidence administration and budget/time management are recorded product removals. Required POC human gates, audit history and test evidence remain. |
| `#TDD-AGENT-MAP`, p94, line7562 | Named human review applies at required stages; agents cannot invent approval. Missing information holds affected work. |
| `#TDD-STAGE-CONTRACT`, p95, line7562 | Development checks precede handover; MetLife confirms receipt and owns formal QA/UAT and acceptance after handover. |
| `#SAD-04`, p62, line7473 | The UI calls a systems record a project. |

User corrections remain binding: market-agnostic **AIAE Lead Management**, Japan POC depicted naturally as a project, no “example” terminology, concise truthful simulation disclosures.

## Baseline and findings

Already useful: workspace defaults, named native-select pickers, two design-review slots, change indicators, autosave/reload, Reset defaults, Back to Inputs and Continue to Repository. Keep these interactions and compatible market/workspace context.

The current screen displays **13 role types / 14 pickers**, grouped as three primary roles plus ten “Advanced roles.” It exposes Budget Owner (“Approves delivery time and budget”) and Governance Owner (ARB) (“Records MetLife registration and the ARB decision on the design”), which directly conflict with the explicit product removals. Required human reviewers must not be removed along with these enterprise features.

The remaining roles mix application-development review with formal UAT and operations; Deployment Owner is described as approving “hand-over or release.” The screen does not explain the handover boundary. Its page title is “New system”; runtime title is “Approvers · AIAE Lead Nurturing.” T10 still describes Priya/India architecture, testing and pilot-release roles rather than the Japan project context reached by T07.

Loading/error states are generic, and error claims a saved draft exists. `sim=empty` still displays populated defaults; it only suppresses “Changed from default.” Shared `ui.peoplePicker` also falls back visually to the first person for missing/unrecognised values, which must not be presented as a real saved assignment on this screen.

At **1440 × 900** and **390 × 844**, content is readable without horizontal overflow; the long form intentionally scrolls and has sticky Back/Continue controls. Changing a reviewer persists on reload; Reset defaults restores the prior workspace assignments; Continue reaches `?step=repository`. No runtime errors or external requests occurred in the baseline probe.

References: `assets/js/pages/new-system.js:21` (role descriptions), `:403` (people view), `:470` (validation), `:620` (assignment/reset handlers); `assets/js/components.js:990` (picker fallback); `assets/js/data/workspaces.js:37` (Japan defaults); `assets/js/data/tour-steps.js:79` (T10). Line numbers describe the reviewed source and may move after implementation.

## Approved changes implemented

| ID | Concrete change | Preserve / boundary |
|---|---|---|
| P04-01 | Heading **New project**; section **Reviewers and contacts**; description **Workspace defaults are selected. Confirm the people who will review this project and receive its handover.** Runtime title **Reviewers and contacts · AIAE Lead Management** for this view. | Keep route/step keys, the Approvers stepper label, stored records and other views' content. |
| P04-02 | Remove the **Budget Owner** and **Governance Owner (ARB)** assignment controls and their enterprise-approval descriptions from this screen. | Explicit source-backed removal of product UI. Preserve existing stored `budgetOwner`/`governanceOwner` values/defaults and downstream behavior until those pages receive review; do not silently migrate data or bypass any gate. Reset visible assignments only, preserving the two hidden values. |
| P04-03 | Replace “Advanced roles” with clear groups: **Context and requirements**, **Design and development review**, **Handover**, **MetLife after handover**. Retain all eleven other role types and both design-review slots, with local labels/descriptions below. | Preserve picker IDs, values and assignments. No new person, role permission, identity integration or global role-label change. Formal UAT/operations remain editable contacts, not claims that AIAE performs or approves those activities. |
| P04-04 | Add **Selecting a person assigns responsibility; it does not approve any work. Required reviews still hold the affected action until the named person records a decision.** Add to the MetLife group: **MetLife owns formal QA, UAT, acceptance and subsequent operation after handover.** | No approval toggles, bypasses or new all-roles-complete requirement at creation. This screen assigns people; triggers, deputies, escalation and actual decisions remain in the relevant workflow review, not falsely certified here. |
| P04-05 | Missing/unrecognised assignments show **Choose a person** / **Not assigned**, without visually inventing a saved first-person selection. Make `sim=empty` display unassigned controls without erasing the saved draft, and clearly label it **Unassigned reviewers — simulated state**. Loading/error explicitly identify simulated states; Retry returns to saved assignments. | Use a people-view-local rendering solution; do not change the shared picker component. Keep existing valid default selections and edit/autosave behavior. Simulation must not persist blank assignments or change validation/gates. |
| P04-06 | Update T10 to Japan workspace/Aiko and the retained review/handover roles, explaining that selecting reviewers is not approval and formal MetLife UAT follows handover. | T10 only; no T11 or later tour changes. No “example” labels, no claim of validated identity/permissions. |
| P04-07 | Preserve existing layout/typography, responsive columns, keyboard-accessible pickers and sticky navigation. Adjust only local spacing needed for the four groups and concise notes. | No global CSS, workflow rewrite, Repository changes or removal of vertical scrolling. Narrow checker/title allowances only as needed for this view. |

### Exact role mapping and descriptions

Existing storage keys remain unchanged. Labels below are local to this screen.

| Group | Existing key → visible label | Description |
|---|---|---|
| Context and requirements | `businessOwner` → Business Owner | Confirms business scope, requirements and expected results. |
| Context and requirements | `techLead` → Technical Lead | Reviews feasibility and the repository baseline. |
| Context and requirements | `dataOwner` → Data Owner | Confirms permitted sources, data use and field mappings. |
| Design and development review | `designReviewers` → Design Reviewer 1 / 2 | Reviews screen flow, data design and the build plan. |
| Design and development review | `securityOwner` → Security Reviewer | Reviews application security findings and required corrections. |
| Design and development review | `prReviewer` → Code Reviewer | Reviews changes against the agreed requirements and baseline. |
| Design and development review | `qaLead` → Development-check Reviewer | Reviews expected cases and development-check evidence. Formal MetLife QA/UAT remains separate. |
| Handover | `deploymentOwner` → Handover Contact | Coordinates receipt of code, setup instructions, results and known limitations. |
| MetLife after handover | `uatTech` → Technical UAT Contact | Coordinates MetLife technical UAT after handover. |
| MetLife after handover | `uatBiz` → Business UAT Contact | Coordinates MetLife business UAT and acceptance after handover. |
| MetLife after handover | `opsOwner` → Operations Contact | Receives operating guidance for subsequent MetLife operation. |

These groupings communicate the sign-off responsibility boundary; the master does not prescribe this exact UI or a universal mandatory assignment for every role. No new required person or prerequisite is inferred.

### States and flow

Loading: **Loading reviewers — simulated state**. Error: **Reviewer loading error — simulated state**, with **This state does not change saved assignments. Try again to reopen reviewers and contacts.** Keep Retry.

Back remains `new-system.html?step=start`. Continue remains `new-system.html?step=repository`, saving current assignments without recording approvals or creating a project. Existing workflow gates are unchanged. Reset defaults applies to the visible retained keys; hidden enterprise keys are not mutated.

### Explicit shared/storage boundary

Likely changes: the people renderer/role presentation and scoped handlers in `assets/js/pages/new-system.js`; people-only runtime title in `assets/js/core.js`; T10; small people-view CSS if needed; a narrow checker allowance. Keep `components.js`, workspace fixtures, underlying role keys, `validate`, `finish`, global lifecycle and Repository body unchanged.

Removing the two visible enterprise assignments does **not** claim their old downstream gates have been removed across the prototype. Those will be reconciled at their own page gates; final whole-app verification remains pending. Likewise, this page does not claim that selecting a contact implements enterprise access validation, deputies/escalation or a recorded approval.

Preserved legacy values are historical configuration only, not decisions or authority to run removed workflows. This change must not create an approval, satisfy a gate, invoke an ARB/budget flow or add an automatic transition from those values. Existing downstream uses remain an explicit later-review item; their compliance is not certified by this page.

## Evidence

[Baseline runner](evidence/page-04/review-approvers.cjs), [captured content/state](evidence/page-04/baseline/captures.json), [result](evidence/page-04/baseline/results.json).

[Desktop](evidence/page-04/baseline/approvers-1440.png), [mobile](evidence/page-04/baseline/approvers-390.png), [loading](evidence/page-04/baseline/loading.png), [error](evidence/page-04/baseline/error.png), [current empty simulation](evidence/page-04/baseline/empty.png).

## Approval gate

- User approval: **received**, 13 November 2026, for P04-01–P04-07, including the two explicit UI removals and preserved-storage boundary.
- Implementation: **complete**, by GPT-6 Sol; independent verification by GPT-6 Astra **passed**.
- Required verification: retained defaults/assignments and two design-review slots; edit/reload/reset; hidden values preserved; missing assignment truthfulness and nonmutating simulation; keyboard/mobile reachability and overflow; Back/Continue; loading/error/Retry; T10/context; exact later-step/shared-component/lifecycle boundary; previous-page regression only where touched.
- Next review after completion: **Repository** (`new-system.html?step=repository`), with its own approval. No Repository implementation is authorized here.

## Completion evidence — 13 November 2026

Changed files for this page: `assets/js/pages/new-system.js`, `assets/js/core.js`, `assets/js/data/tour-steps.js`, and `dev/check.js`, all in the original `metlife-lead-nurture-aiae` prototype. No React/frontend, fixture, shared picker or CSS file changed for Page 04.

**10 independent groups passed**, covering the exact retained roles, two design slots, copy and titles; edit/reload/reset; preservation of distinct hidden Budget/ARB marker values; unknown/missing selections; nonmutating empty simulation; loading/error/Retry; mobile and keyboard reachability; Back/Continue without approving or creating a project; T10; protected source hashes; and previous Inputs/Page 01 regressions. No runtime errors or external requests occurred. [Runner](evidence/page-04/verify-approvers.cjs), [initial results](evidence/page-04/verified/results.json), [preimplementation boundary hashes](evidence/page-04/boundary-before.json).

Source hashes confirmed unchanged Inputs, Repository, validation/creation logic, `components.js` and workspace fixtures. Legacy assignments are preserved configuration, never treated as a new approval by this screen. Page 01 still fits exactly 650px at 1280 × 650; Inputs retains its platform title, content and India workspace support.

Visual review at **1440 × 900** and **390 × 844** confirms readable grouped roles, no horizontal overflow, and reachable controls through normal vertical scrolling. [Desktop](evidence/page-04/verified/desktop.png), [mobile](evidence/page-04/verified/mobile.png), [unassigned values](evidence/page-04/verified/unassigned.png).

Final empty-state usability correction: Reset and Continue now visibly explain their disabled state, and **Return to saved reviewers** clears the simulation. The simulation subtitle no longer claims defaults are selected. The isolated `--empty-only` check passed, confirming unchanged assignments and restored editable selectors; unrelated passing groups were not replayed. [Corrected empty state](evidence/page-04/empty-state-correction/empty.png), [targeted results](evidence/page-04/empty-state-correction/results.json). The harness was adjusted to inspect the shared button helper's `aria-disabled` and label span rather than native `disabled`/whole text; this did not require a product change.

Syntax, static checker (0 errors, 0 warnings), and `git diff --check` passed. Limits remain: local prototype only; this is not live identity/role validation or formal approval. Legacy downstream Budget/ARB workflow uses and Repository are not certified here and remain separate review items. No Repository implementation is approved.
