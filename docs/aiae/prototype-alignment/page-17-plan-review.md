# Page 17 — Build Plan review

Status: **local task-contract implementation verified; broader integration and one Requirements test issue pending — 17 November 2026**.

This review covers `plan.html` and its local planning model. It does not certify generated application code, database execution, real repository permissions, development checks, deployment or MetLife acceptance. Japan is the agreed POC; India samples remain compatibility content.

## Requirement basis

Read alongside [MASTER_SIGN_OFF_CHECKLIST.md](MASTER_SIGN_OFF_CHECKLIST.md), [DEVELOPER_HANDOVER.md](DEVELOPER_HANDOVER.md) and [Page 16](page-16-design-architecture-review.md).

The authoritative source is [AIAE Master Sign Off](../blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html):

- PRD p32 and TDD p134: plan tasks and affected files, interfaces and checks before generation; preserve human edits and review the exact candidate.
- TDD p212: trace changes to requirements, tasks and regression cases; missing context remains open; protected expected results cannot be weakened by repairs.
- TDD p214: assign limited tasks/files/interfaces/outputs, serialize shared-file writes, validate patches against file hashes and submit the identifiable build for independent review.
- TDD pp215–216: bind approved API/data/runtime contracts; record checks and mock/untested limitations; do not imply enterprise database changes or provisioning authority.

## Findings before correction

1. Plan readiness equated a created flag plus locked cases with complete task coverage; it did not validate actual links.
2. Saved rendering read reference-library tasks without an immutable current Plan snapshot or exact input identity.
3. Task cards omitted permitted file boundaries, file baseline references, interface references, expected outputs, checks and selected reviews.
4. Dependencies were not validated for unknown tasks/cycles or unordered shared-file writes.
5. Planning jobs used only the Design gate status as a signature. Two different approved versions were indistinguishable.
6. Generic/persona approval was not bound to a specific reviewed Plan version.
7. Legacy chat revision simulated an updated artifact without recording actual changed task contracts.
8. Plan tour narration described requirement tiles that the page did not render; supplied-score task wording also needed correction.

## Implemented local scope

| Area | Behavior |
| --- | --- |
| Preparation | Requires current Design sign-off and approved cases. Candidate tasks remain review proposals. Uncovered requirements block release; no task or case coverage is invented. |
| Identity | Plan versions record Design/input version identities and a local content fingerprint spanning the Design snapshot/sign-off, Requirements, case records and configured reviewers. The fingerprint is a prototype stale-state check, not a cryptographic security boundary. Jobs recheck this basis. |
| Task review | Explicit editor records owner, positive estimate, dependencies, relative permitted files, baseline/commit reference, interfaces, outputs, planned development checks, selected reviews and actual approved case IDs. |
| Validation | Missing decisions, invented/excluded case IDs, invalid paths, unknown/cyclic dependencies, uncovered requirements and unordered shared-file edits hold approval. Relative paths are design declarations, not filesystem authorization. |
| Versions | Each saved task contract creates a new Plan version. Earlier snapshots remain available in history. Saving clears Plan approval and invalidates downstream approved decisions. Refreshing changed inputs prepares fresh proposals requiring renewed review. |
| Decisions | Only the actual configured Design/Plan reviewer can save task decisions and approve. Generic approval without exact Plan version/basis is rejected, including replay attempts. No demo-user bypass. |
| Continuation | Plan approval does not run Build or navigate automatically. Continue to Build opens readiness explicitly; required preview/access checks remain separate. |
| Cases | Plan only reads the approved case set and links to Requirements. It does not regenerate or alter expected results. |
| Reference preview | Reference tasks remain visibly read-only, without review/approval actions or saved-contract claims. |
| Revision | Use the explicit task editor. The old simulated chat revision job is disabled because it did not produce reviewed task edits. |
| Scoring | Planned tasks preserve approved supplied scores unchanged; they do not train or recalculate scores. |

## Verification

- `dev/plan-contracts.test.js`: five focused model groups pass, covering held prerequisites, immutable snapshots/case preservation, task boundaries, shared-file ordering/cycles, actual reviewer/exact-version decisions, stale inputs and job guards.
- `dev/plan-experience.test.js`: browser integration passes with the real Plan editor and lifecycle approval API. Upstream Design/Cases approvals are explicitly stubbed in this isolated fixture; this is not full Requirements → Data → Design → Plan acceptance evidence. Verified ten editor fields, generic-approval rejection, current approval, invalidation after changed Design inputs, unchanged cases and preserved earlier versions.
- Existing Design model and selected-project tour test files pass.
- Complete 65-step tour regression and Design visibility checks pass (Japan, India and mobile review targets).
- Saved Plan browser fixture renders 14 cards without horizontal overflow or self-test errors.
- Static checker: zero errors/warnings. Syntax and whitespace checks pass.

### Legacy test migration and remaining failure

Updated Plan-specific tests to explicit reference/saved semantics: reference previews start no jobs, missing Design approval prevents generation, task metadata is visible, and reference case links do not claim locked saved approval. Removed the duplicated Plan-summary test and used fresh browser profiles.

The final combined run of `dev/plan-auto-generation.test.js` and `dev/plan-requirement-tiles.test.js` reports **6 passing, 1 failing**. All Plan-specific checks pass. The remaining Requirements case-sheet assertion expects `.p-reqcases-case__steps` for all 21 displayed cases, but the current sheet renders no such elements (it renders preconditions, inputs and expected results). That assertion has not been weakened or removed. Investigating the missing action/step presentation remains separate Requirements work. This is not a green repository-wide test suite.

## Remaining scope and next work

- Resolve the remaining Requirements case-step presentation/test mismatch without weakening protected expected results; rerun broader lifecycle checks.
- Verify a full saved upstream lifecycle fixture and reload/recovery with realistic immutable histories and storage limits.
- For requirements not covered by reference task proposals, hold release until a reviewed task-authoring/generation path is supplied. This implementation does not invent tasks for custom requirements.
- Build must enforce actual repository baseline/file hashes, write permissions, shared-file serialization, isolated execution and protected-case results. Plan text and relative paths do not prove those controls.
- Review the standalone prototype runtime and Page 18/Build scope separately. Do not treat local Plan approval as runnable-code, runtime-database or deployment evidence.

No changes were staged. No repository screenshots or temporary browser helpers are retained.


### Plan tour content and Design preview completion — 17 November 2026

Replaced the link-only Plan case preview with populated requirement cards showing reference scenario/case/task counts and links to the corresponding Requirements case details. A visible Plan review panel explains the separate task-contract decision and shows the disabled approval control before the cards. Reference proposals are not labelled as saved locked cases. T47 narration now matches this content. Once the active read-only tour moves beyond its last Design step, the Design rail displays 100% / done as presentation progress only; no saved gate, sign-off or history is manufactured.

Plan browser integration tests pass for populated cards, case destinations, disabled approval, Design 100%, absent saved sign-off and absent saved Plan version. Plan startup/reference tests pass; static checker zero errors/warnings, syntax and whitespace checks pass. Existing unrelated Requirements case-step test issue remains as recorded above. Nothing staged.


Design rail first-render correction — 17 November 2026: the shell mounts before tour initialization, so the previous post-init model check missed the displayed 90%. Preview completion now resolves the explicit URL step before tour initialization; the rail renders a completed indicator and 100%. Added a browser regression asserting the actual Design sidebar DOM at T45, not only the model result. All three Plan experience checks and static/whitespace checks pass. Saved Design approval remains unchanged. Nothing staged.


### Pre–Page 18 verification — 17 November 2026

See [pre-page-18-verification.md](pre-page-18-verification.md) for the corrected case-step presentation, Plan approval transaction ordering, standalone player review/request fixes and verified saved Requirements → Data → Design → Plan workflow. The production approval APIs pass a synthetic-input fixture through real reload without predicate stubs. Player sample interactions remain isolated from saved records; all nine screens are checked for Japan and India. New regression files: `dev/prebuild-workflow.test.js` and `dev/prototype-interactions.test.js`.

The prior missing case-step issue is closed. Focused domain checks and the full 65-step tour pass. The two older lifecycle/Requirements test files still have the same 15 failing tests as an isolated HEAD baseline (2 pass); no whole-suite green claim is made. Page18 implementation has not started; its bounded review is next. Nothing staged.


### Time & budget removal and Page 18 review — 17 November 2026

User confirmed the senior's instruction to remove Time & budget, matching Master pp55/58. Removed it from active stages, required gate ordering, progress weight, tour, workspace assignment controls, generated board tasks, summary links and assistant guidance. Plan now continues directly to Build readiness. Current Plan approval plus the existing preview/access prerequisites remain required before coding; no removed gate is fabricated or auto-approved. Historical budget records and retired board ID slots are preserved. The old budget route is a non-actionable retirement notice. Active lifecycle: 11 stages; current tour: 64 steps.

Created [page-18-build-review.md](page-18-build-review.md): authoritative scope, corrected entry flow, initial Build findings and proposed bounded implementation sequence. Remaining Page18 work is **not implemented or accepted**. Planning estimates and usage measurements do not reinstate financial approval, schedules or time-record management. Existing deployed-preview workflow is retained pending its own Master-alignment review.

Verification covers static/syntax/whitespace checks, the updated tour and saved Plan-to-Build readiness with retired-gate rejection and historical-record preservation. Previously staged content remains unchanged; new removal/review changes are unstaged.
