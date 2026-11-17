# Verification before Page 18 / Build

Date: 17 November 2026. Scope: close the identified case-sheet issue, verify the saved Requirements → Data → Design → Plan sequence, and audit the standalone sample player. Page 18 implementation has not started.

## Corrections

- **Requirements case steps:** render the existing recorded `steps` in the case sheet. Missing steps are explicitly identified; no action or expected result is invented. No case records or approved expected results were rewritten.
- **Plan approval ordering:** create the exact-version approval snapshot before invoking the lifecycle approval API, because that API refreshes gates internally. Restore the prior snapshot if approval fails. Previously refresh could invalidate Plan during its own successful approval. Tests now assert both a current snapshot and an actual `approved` gate.
- **Player review:** remove the legacy direct state-root Design approval, automatic planning start and obsolete ARB handoff. The player records only the current prototype output review through the configured-reviewer API. Final Design sign-off stays separate.
- **Player changes:** reuse a shared `design.requestPrototypeChange` workflow from both Design and the standalone player. Correct the player sheet callback signature. Requests are confirmed, scoped to the selected system and bound to the current Design/prototype input identity; cancellation creates no request. The implementation no longer writes pending work to the state root.
- **Sample interactions:** allow only explicitly listed player navigation and sample forms in reference mode. Validate name, email and consent before showing the sample sign-up result. Sample preferences and handoff remain local/in-memory; no customer record, message, external handoff or saved approval is produced. Japan suggestions no longer default to Hindi or WhatsApp-only changes.
- **Tour regression timing:** wait for application bootstrap in the complete-tour test rather than assuming all scripts have initialized after a fixed short delay. Step-count and target assertions remain intact.

## Saved-workflow evidence

`dev/prebuild-workflow.test.js` is a reproducible browser regression. It supplies explicitly synthetic Context and repository-baseline input records, then uses the production Requirements, Cases, Mapping, Flow, ER, whole Data-stage, Design and Plan APIs. Their approval predicates are not stubbed.

The fixture verifies:

1. Requirements and a 168-case set are saved and approved through the required role decisions.
2. Mapping, Flow and ER use actual version contracts, with explicit no-output holds for missing required mappings, followed by separate Data-stage sign-off.
3. Design coverage links actual current case IDs. Component, AI and prototype reviews remain separate from final Design sign-off.
4. Plan task contracts record boundaries, baseline references, interfaces, outputs, planned checks, selected reviews and current case links. Exact-version approval remains approved through store/lifecycle refresh.
5. Approved cases are unchanged by Design/Plan. Another project's records are unchanged.
6. A real navigation/reload without checkpoint replay retains current Requirements, Cases, Mapping, Flow, ER, Design and Plan approval and the approved Plan gate.
7. An unassigned actor is rejected. Changed Requirements invalidate Design/Plan on an isolated copy.
8. From the actual standalone player page, cancelling a change leaves no pending work; confirming records the target screen and version-bound request only on that project.

The saved fixture was approximately 4.4 MB and persisted through the existing localStorage backend. This is evidence for this bounded fixture, not unrestricted storage durability or a server persistence implementation. Context/baseline fixture evidence is synthetic; no remote repository access or formal MetLife approval is claimed.

## Regression checks

- Focused Mapping/Flow/ER/Design/Plan/project-tour run: **65 tests pass**.
- Requirements case-step, Plan and prototype preview checks pass; the previously failing case-step assertion is now resolved without weakening it.
- All nine customer/advisor/manager player screens render for Japan and India with matching screen selectors and no reference approval actions.
- Sample sign-up, consent rejection, queue/profile navigation and preferences work for both markets without saved-system mutation or external requests. Direct reference approval invocation creates no gate event or state-root approval.
- Complete **65-step tour** passes after bootstrap-aware initialization. Design visibility checks pass for Japan, India and mobile review targets.
- Static checker: zero errors/warnings. Changed JavaScript syntax and whitespace checks pass.

## Baseline comparison and limits

The older `dev/lifecycle-phase2.test.js` and `dev/requirements-experience.test.js` run reports **2 passing / 15 failing** on both an isolated `git archive HEAD` copy and the current workspace. The failing test names match exactly; no new failing test was introduced in that comparison. Their assertions include legacy checkpoint approvals, old artifact/label expectations and older Requirements experience assumptions. They remain visible test debt; this report does not waive them or claim every failure has been individually resolved.

The repository-wide suite is therefore **not fully green**. The new saved-workflow regression provides current-contract evidence; it does not prove every existing route, two projects each with two executed workflows, API authorization, backend recovery or generated application execution. Further test migration must retain readiness, role, history and current-input protections.

## Next action

Proceed to the **Page 18 bounded review**, reading the Master and creating its review document before implementing Build changes. Keep generated code/database/runtime checks, actual file-hash enforcement, deployment and formal MetLife acceptance open. Resolve or explicitly account for relevant legacy test debt during that review; do not treat a local approved Plan as permission to run enterprise operations.

Changes remain unstaged. Temporary browser helpers, archive copies and logs from this verification are removed after checking the results; no screenshots are added to the repository.
