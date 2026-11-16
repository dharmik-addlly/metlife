# Page 05 — project repository

Status: **complete**. Approved implementation and independent source/browser verification passed on 13 November 2026.

Approval recorded 13 November 2026: the user said **“proceed with the implementation”** for P05-01–P05-06 and the copy-only completion-message boundary. GPT-6 Sol implements in the original `metlife-lead-nurture-aiae` prototype; GPT-6 Astra independently verifies. Context implementation remains unapproved.

Reviewed 13 November 2026 by GPT-6 Astra after Page 04 passed its completion gate. Scope: **`new-system.html?step=repository`**, its sample authorization/access states, guidance dialog, Back/Continue/Connect later, T11, and the completion message written by this wizard. The Context destination body is not reviewed or changed here.

Platform: **AIAE Lead Management**, market-agnostic. Japan lead-management POC is the depicted project, without “example” labels. Preserve concise, truthful sample authorization and local behavior disclosures.

## Sign-off evidence

Source: `docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html`.

| Anchor / printed page / source line | Applicable requirement |
|---|---|
| `#TDD-NEW`, p93, line7562 | Code service manages repository baseline, permitted files and change plan; credentials never belong in prompts or the browser. Show draft, blocked and complete states clearly. |
| `#TDD-CODE-CONTRACT`, p119, line7578 | Record repository, base commit, permitted files and required checks before changes. Assigned reviewers consider the exact plan; preserve human edits and distinguish actual from unrun checks. |
| `#PRD-INTEGRATION`, p32, line7429 | MetLife supplies approved contracts/access; record connected, mocked and untested paths separately. A passing mock does not prove the real connection. |
| `#PRD-platform-scope`, p36, line7429 | Identity registration and enterprise sign-in/role validation belong to MetLife. Required POC permissions still apply. This does not require deleting a clearly simulated sign-in interaction. |
| `#SAD-04`, p62, line7473 | Displayed records are projects. |

The sign-off specifies baseline and access responsibilities, not these exact repository names, branch strings or a new live connector on this prototype screen. Preserve the existing Azure Repos representation and configuration. No credential collection or external connection is proposed.

## Baseline and preserve

The current screen already has useful read-only organisation/Azure DevOps project/default-branch settings, a repository selection, a working-branch explanation, proposed permissions, project summary, next-step summary, Back, Connect later and Continue. Preserve those controls and data. “Azure DevOps project” is the external service's entity name; **Lead Nurturing** in that field is stored configuration, not platform branding to replace.

**Simulate SSO authorization**, **Sample connection**, **Demo only. No Azure connection.**, sample access states and the permission guidance dialog already honestly identify local simulation. Keep them; do not replace them with a real auth request or remove the interaction merely because enterprise SSO is a MetLife responsibility.

Source/runtime findings:

- Page heading **New system**, owner/summary text and runtime title **Repository · AIAE Lead Nurturing** retain old terminology.
- The next-step summary names the **Code Reviewer** for repository verification, while completion text names **Repository Owner and Technical Lead**. Use assigned-reviewer language rather than adding a new owner assignment or claiming a single universal reviewer role.
- Completion text says **AIAE prepared clarification questions from your documents**. This local wizard has only added files and opened the conversation; it has not demonstrated document extraction or analysis. The message should describe the next action accurately.
- The loading presentation lacks explicit simulated-state text. Error is partly identified as sample access but lacks a direct retry to return to saved repository settings.
- `sim=empty` is currently the same usable unconnected/configured screen; it does not erase repository data. Preserve this behavior rather than introducing a destructive reset or an unnecessary new setup flow.

Source references: `assets/js/pages/new-system.js:192` (defaults), `:265` (footer), `:299` (states), `:446` (repository view), `:494` (finish), `:538` (connection record/completion messages), `:653` (authorization), `:659` (guidance), `:660` (finish action); `assets/js/data/tour-steps.js:86` (T11). Source lines may move after implementation.

## Approved changes implemented

| ID | Concrete change | Preserve / boundary |
|---|---|---|
| P05-01 | Heading **New project**, runtime title **Repository · AIAE Lead Management**, **Your project**, **Project owner**, **Dedicated repository for this project.** Repository description: **The repository holds this project's code. AIAE prepares changes on a separate branch for human review.** | Keep existing route/step keys, real fixture/project names, organisation, Azure DevOps project, repository/branch values and defaults. |
| P05-02 | Keep the authorization action and concise simulation disclosure. Label any connecting presentation **Connecting sample**. Keep the four items under **Proposed permissions**, never present them as permissions actually granted by MetLife. | No new live auth, access check, repository creation, credential field or external service request. Preserve authorization timing, enabled/disabled controls and retryable local states. |
| P05-03 | In “What happens next,” retain Conversation and document review. Use **The assigned reviewer confirms the context and unresolved inputs before the next stage.** For repository baseline, use **Assigned reviewers verify the repository, base version and permitted changes. Requirements remain locked until the required baseline review passes.** | Keep the existing prerequisite behavior. The sign-off does not require removing the prototype's earlier baseline gate; any sequencing changes belong to the workflow page review. Do not add new reviewer fields or pretend a connected sample has completed review. |
| P05-04 | Completion heading **Project created**. With Connect later: **Review the starting information and clarify missing inputs. Connect the repository from project settings; required baseline review remains pending.** With simulated connection: **Review the starting information and clarify missing inputs. The repository connection is simulated; required baseline review remains pending.** Update the access-guidance reference from System settings to **project settings**. | Copy-only change to `finish`'s two flash messages. Preserve project creation, source/owner/reviewer data, repository status, audit entries, draft clearing and `context.html?...&view=conversation`. No Context body changes. |
| P05-05 | Loading: **Loading repository settings — simulated state**. Error chip/banner: **Simulated access error** / **Repository access error — simulated state**. Keep Access guidance and Connect later; add **Try again** using the existing retry action to clear the simulation and reopen saved settings. | Retry must retain name, files, reviewers and repository configuration; it must not grant real permission or auto-authorize. Unconnected/empty representation stays usable and non-destructive. |
| P05-06 | T11 uses explicit Japan workspace and Aiko context. Explain proposed Azure Repos settings, simulated authorization, human review and the choice to connect later. Preserve the normal sample-data disclosure without “example” terminology. Keep current desktop/mobile layout, adjusting local spacing only if needed. | T11 only; no later tour chapters. No global role/lifecycle/checker weakening. Inputs and Approvers remain unchanged. |

### Functionality and removal

No existing feature is removed. The only added interaction is **Try again** in the simulated repository error state, reusing the existing local reset of the simulation flag. All other changes are labels, state/transition truthfulness and T11 context. The planned generated-code baseline workflow remains subject to its own review; this screen does not manufacture a commit hash, successful connection or approval evidence.

### Explicit dependency boundary

Likely files: `assets/js/pages/new-system.js`, repository-only title handling in `assets/js/core.js`, T11 in `assets/js/data/tour-steps.js`, a narrow checker allowance, and local repository CSS only if needed. Unlike prior page scopes, this approval would allow **only the two completion-message strings inside `finish`**; its mutations, model call, navigation and validation must remain unchanged.

No shared picker, workspace fixture, underlying role, global lifecycle or Context implementation. A sample connection may retain the existing internal `connected` marker, but UI and audit must continue identifying it as simulated. Existing enterprise-role data does not become an approval through this step.

## Baseline browser evidence

Local Edge, isolated profile. [Review runner](evidence/page-05/review-repository.cjs), [captured content/state](evidence/page-05/baseline/captures.json), [results](evidence/page-05/baseline/results.json).

- [Desktop](evidence/page-05/baseline/repository-1440.png), [mobile](evidence/page-05/baseline/repository-390.png), [authorized sample](evidence/page-05/baseline/authorized.png), [loading](evidence/page-05/baseline/loading.png), [error](evidence/page-05/baseline/error.png), [access guidance](evidence/page-05/baseline/access-guidance.png), [unconnected/empty](evidence/page-05/baseline/empty.png).
- At 1440 × 900 and 390 × 844, no horizontal overflow. Mobile scrolls to settings, permissions and summary; sticky navigation remains available.
- Simulated authorization enabled Continue. Continue created a local project with sample `connected` status and opened the conversation route. Connect later created the project with `not-connected` status and the same destination. Both remained at `setup.created`, with no baseline approval recorded.
- The access-guidance dialog opened and closed with Escape. Loading/error/unconnected states rendered; no runtime errors or external requests occurred. Only destination URL and local creation metadata were inspected; the Context body was not analysed.

## Approval gate

- User approval: **received**, 13 November 2026, for P05-01–P05-06 and the copy-only completion-message boundary.
- Implementation: **complete**, by GPT-6 Sol; independent verification by GPT-6 Astra **passed**.
- Verification: fresh/saved configuration; authorization timing and disabled controls; loading/error/retry/guidance; Back; both completion paths and exact messages; unchanged drafts/reviewers/files until creation; no duplicate creation from repeated action; local status/audit honesty; T11; desktop/mobile keyboard access; preserved earlier-step bodies and lifecycle; no external requests.
- After completion, review the **Context conversation entry** reached by this wizard, under its own approval gate. No Context implementation is authorized by this plan.

## Completion evidence — 13 November 2026

Four implementation/checker files changed for Page 05: `assets/js/pages/new-system.js`, `assets/js/core.js`, `assets/js/data/tour-steps.js`, and `dev/check.js`, all in `metlife-lead-nurture-aiae`. No CSS, React frontend, Context body, fixtures or shared picker changes were made.

**Nine independent groups passed**, with no runtime errors or external requests. [Runner](evidence/page-05/verify-repository.cjs), [results](evidence/page-05/verified/results.json), [preimplementation boundary hashes](evidence/page-05/boundary-before.json). Checked exact copy and preserved configuration, sample authorization/reload, loading/error/guidance/Retry, both creation paths and messages, double-click single-project creation, mobile/Back navigation, T11, protected source boundaries and prior-page title/fit regressions. Previously passed groups were retained with `--remaining`; a destination readiness wait was corrected in the harness.

The connected path creates exactly one local project with the existing sample `connected` marker; Connect later retains `not-connected`. Both reach `context.html?...&view=conversation` at `setup.created`, with pending baseline review and truthful completion text. [Connected transition](evidence/page-05/verified/connected-transition.json), [Connect later transition](evidence/page-05/verified/later-transition.json).

Source hashes confirm Inputs, Approvers, validation, Context, shared components and workspace fixtures are unchanged. `finish` matches its preimplementation hash after excluding only its two approved flash-message strings. No creation mutations or navigation were changed. Page 01 still fits exactly 650px at 1280 × 650; previous wizard titles remain correct.

Visual inspection at **1440 × 900** and **390 × 844** confirms readable settings/guidance, reachable actions and no horizontal overflow. [Desktop](evidence/page-05/verified/desktop.png), [mobile](evidence/page-05/verified/mobile.png), [authorized sample](evidence/page-05/verified/authorized.png), [error](evidence/page-05/verified/error.png), [access guidance](evidence/page-05/verified/access-guidance.png). Syntax, static checker (0 errors, 0 warnings), and `git diff --check` passed.

**Preserved pre-existing quirk:** creation clears the old wizard, but the current screen rerender initializes a new blank draft before navigating. The replacement has no old documents or description, has idle/unauthorized repository state and defaults only; no duplicate project was created. [Observed blank replacement](evidence/page-05/verified/post-creation-draft.json). The unchanged creation/render behavior was retained under the approved boundary; this page does not claim that the session's wizard slot remains null after creation.

Limits: local simulation, not a real repository/identity/permission connection or completed baseline approval. Context body remains unreviewed by this completion and receives the next approval gate. Final whole-app workflow verification remains pending.
