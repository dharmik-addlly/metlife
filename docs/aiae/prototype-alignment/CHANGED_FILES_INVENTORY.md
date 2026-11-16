# Complete scoped file inventory

Prepared 16 November 2026 for [Developer handover](DEVELOPER_HANDOVER.md).

This inventory covers the prototype files differing from initial baseline `575b35e` and every current file under `docs/aiae/prototype-alignment/`. It does not attribute unrelated repository changes, Master edits or React/backend changes to this alignment task. Screenshot/state artifacts are retained evidence, not additional implemented features.

## Prototype files

30 net changed prototype files: 29 alignment files and one separately identified merged test change. 16 are still modified relative to current HEAD. Detailed behavior is described file by file in the handover.

| File | Handover classification | State relative to HEAD |
|---|---|---|
| [metlife-lead-nurture-aiae/assets/css/components.css](../../../metlife-lead-nurture-aiae/assets/css/components.css) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/css/pages/context.css](../../../metlife-lead-nurture-aiae/assets/css/pages/context.css) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/css/pages/data.css](../../../metlife-lead-nurture-aiae/assets/css/pages/data.css) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/css/pages/index.css](../../../metlife-lead-nurture-aiae/assets/css/pages/index.css) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/assets/css/pages/requirements.css](../../../metlife-lead-nurture-aiae/assets/css/pages/requirements.css) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/css/pages/systems.css](../../../metlife-lead-nurture-aiae/assets/css/pages/systems.css) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/assets/js/components.js](../../../metlife-lead-nurture-aiae/assets/js/components.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/core.js](../../../metlife-lead-nurture-aiae/assets/js/core.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/data/context.js](../../../metlife-lead-nurture-aiae/assets/js/data/context.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/data/data-design.js](../../../metlife-lead-nurture-aiae/assets/js/data/data-design.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/data/people.js](../../../metlife-lead-nurture-aiae/assets/js/data/people.js) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/assets/js/data/requirements.js](../../../metlife-lead-nurture-aiae/assets/js/data/requirements.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/data/tour-steps.js](../../../metlife-lead-nurture-aiae/assets/js/data/tour-steps.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/model.js](../../../metlife-lead-nurture-aiae/assets/js/model.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/pages/context.js](../../../metlife-lead-nurture-aiae/assets/js/pages/context.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/pages/data.js](../../../metlife-lead-nurture-aiae/assets/js/pages/data.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/pages/index.js](../../../metlife-lead-nurture-aiae/assets/js/pages/index.js) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/assets/js/pages/new-system.js](../../../metlife-lead-nurture-aiae/assets/js/pages/new-system.js) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/assets/js/pages/requirements.js](../../../metlife-lead-nurture-aiae/assets/js/pages/requirements.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/assets/js/pages/systems.js](../../../metlife-lead-nurture-aiae/assets/js/pages/systems.js) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/assets/js/shell.js](../../../metlife-lead-nurture-aiae/assets/js/shell.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/context.html](../../../metlife-lead-nurture-aiae/context.html) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/dev/blueprint-alignment.test.js](../../../metlife-lead-nurture-aiae/dev/blueprint-alignment.test.js) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/dev/check.js](../../../metlife-lead-nurture-aiae/dev/check.js) | Alignment implementation/check adjustment | Uncommitted modification |
| [metlife-lead-nurture-aiae/dev/context-clarifications.test.js](../../../metlife-lead-nurture-aiae/dev/context-clarifications.test.js) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/dev/plan-requirement-tiles.test.js](../../../metlife-lead-nurture-aiae/dev/plan-requirement-tiles.test.js) | Unrelated merged duplicate-test change; not an alignment implementation | Already committed |
| [metlife-lead-nurture-aiae/dev/workspace-lock.test.js](../../../metlife-lead-nurture-aiae/dev/workspace-lock.test.js) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/index.html](../../../metlife-lead-nurture-aiae/index.html) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/new-system.html](../../../metlife-lead-nurture-aiae/new-system.html) | Alignment implementation/check adjustment | Already committed |
| [metlife-lead-nurture-aiae/systems.html](../../../metlife-lead-nurture-aiae/systems.html) | Alignment implementation/check adjustment | Already committed |

## Audit, documentation and evidence files

402 current files including this inventory. This is an exhaustive path list, grouped for navigation. The status is a snapshot taken while preparing the handover; committing/transferring later will change it.

An early comparison capture can differ from the final implementation. Files named post-change are not preimplementation baselines. Final acceptance results and source-boundary records are identified in each completed page audit. Page13 artifacts remain findings for unimplemented work.

### Top-level documents and baseline records

| File | Purpose | Git state at handover |
|---|---|---|
| [CHANGED_FILES_INVENTORY.md](CHANGED_FILES_INVENTORY.md) | Exhaustive scoped path inventory | Untracked |
| [DEVELOPER_HANDOVER.md](DEVELOPER_HANDOVER.md) | Developer summary, file changes, routes, contracts and limitations | Untracked |
| [MASTER_SIGN_OFF_CHECKLIST.md](MASTER_SIGN_OFF_CHECKLIST.md) | Current-Master completed/pending checklist | Untracked |
| [page-01-entry-review.md](page-01-entry-review.md) | Page findings/approval/completion audit; status inside document | Tracked |
| [page-02-desktop-baseline.json](page-02-desktop-baseline.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [page-02-interactions.json](page-02-interactions.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [page-02-mobile-baseline.json](page-02-mobile-baseline.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [page-02-projects-review.md](page-02-projects-review.md) | Page findings/approval/completion audit; status inside document | Tracked |
| [page-03-project-inputs-review.md](page-03-project-inputs-review.md) | Page findings/approval/completion audit; status inside document | Tracked |
| [page-04-approvers-review.md](page-04-approvers-review.md) | Page findings/approval/completion audit; status inside document | Tracked |
| [page-05-repository-review.md](page-05-repository-review.md) | Page findings/approval/completion audit; status inside document | Tracked |
| [page-06-context-conversation-review.md](page-06-context-conversation-review.md) | Page findings/approval/completion audit; status inside document | Tracked |
| [page-07-understanding-review.md](page-07-understanding-review.md) | Page findings/approval/completion audit; status inside document | Modified |
| [page-08-context-package-review.md](page-08-context-package-review.md) | Page findings/approval/completion audit; status inside document | Untracked |
| [page-09-repository-baseline-review.md](page-09-repository-baseline-review.md) | Page findings/approval/completion audit; status inside document | Untracked |
| [page-10-requirements-review.md](page-10-requirements-review.md) | Page findings/approval/completion audit; status inside document | Untracked |
| [page-11-test-cases-review.md](page-11-test-cases-review.md) | Page findings/approval/completion audit; status inside document | Untracked |
| [page-12-data-sources-review.md](page-12-data-sources-review.md) | Page findings/approval/completion audit; status inside document | Untracked |
| [page-13-field-mapping-review.md](page-13-field-mapping-review.md) | Page findings/approval/completion audit; status inside document | Untracked |
| [workflow-coordination.md](workflow-coordination.md) | Current coordination status and chronological ownership/approval record | Untracked |

### evidence/master-handover-inventory.md

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/master-handover-inventory.md](evidence/master-handover-inventory.md) | Supporting review/evidence instructions | Untracked |

### evidence/page-01

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-01/baseline-desktop/index_html_1440.png](evidence/page-01/baseline-desktop/index_html_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/baseline-mobile/index_html_390.png](evidence/page-01/baseline-mobile/index_html_390.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/baseline-session.json](evidence/page-01/baseline-session.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-01/baseline-states/index_html_sim_error_1440.png](evidence/page-01/baseline-states/index_html_sim_error_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/baseline-states/index_html_sim_expired_1440.png](evidence/page-01/baseline-states/index_html_sim_expired_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/baseline-states/index_html_sim_not_provisioned_1440.png](evidence/page-01/baseline-states/index_html_sim_not_provisioned_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/baseline-states/index_html_sim_redirecting_1440.png](evidence/page-01/baseline-states/index_html_sim_redirecting_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/baseline-states/index_html_sim_signedout_1440.png](evidence/page-01/baseline-states/index_html_sim_signedout_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/scrollbar-correction/account-dialog-mobile.png](evidence/page-01/scrollbar-correction/account-dialog-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/scrollbar-correction/entry-1280x650.png](evidence/page-01/scrollbar-correction/entry-1280x650.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/scrollbar-correction/entry-1366x768.png](evidence/page-01/scrollbar-correction/entry-1366x768.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/scrollbar-correction/entry-1440x900.png](evidence/page-01/scrollbar-correction/entry-1440x900.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/scrollbar-correction/entry-390x560.png](evidence/page-01/scrollbar-correction/entry-390x560.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/scrollbar-correction/guidance-dialog-mobile.png](evidence/page-01/scrollbar-correction/guidance-dialog-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/scrollbar-correction/results.json](evidence/page-01/scrollbar-correction/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-01/verified/access-guidance.png](evidence/page-01/verified/access-guidance.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verified/account-picker.png](evidence/page-01/verified/account-picker.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verified/entry-desktop.png](evidence/page-01/verified/entry-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verified/entry-mobile.png](evidence/page-01/verified/entry-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verified/error.png](evidence/page-01/verified/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verified/expired.png](evidence/page-01/verified/expired.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verified/not-provisioned.png](evidence/page-01/verified/not-provisioned.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verified/redirecting.png](evidence/page-01/verified/redirecting.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verified/results.json](evidence/page-01/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-01/verified/signedout.png](evidence/page-01/verified/signedout.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/verify-entry.cjs](evidence/page-01/verify-entry.cjs) | Read-only review or acceptance runner/helper | Tracked |
| [evidence/page-01/viewport-fit-correction/account-dialog-mobile.png](evidence/page-01/viewport-fit-correction/account-dialog-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/viewport-fit-correction/entry-1280x650.png](evidence/page-01/viewport-fit-correction/entry-1280x650.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/viewport-fit-correction/entry-1366x768.png](evidence/page-01/viewport-fit-correction/entry-1366x768.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/viewport-fit-correction/entry-1440x900.png](evidence/page-01/viewport-fit-correction/entry-1440x900.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/viewport-fit-correction/entry-390x560.png](evidence/page-01/viewport-fit-correction/entry-390x560.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/viewport-fit-correction/guidance-dialog-mobile.png](evidence/page-01/viewport-fit-correction/guidance-dialog-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-01/viewport-fit-correction/results.json](evidence/page-01/viewport-fit-correction/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |

### evidence/page-02

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-02/desktop/systems_html_reset_1_firstrun_1_u_1_coach_0_1440.png](evidence/page-02/desktop/systems_html_reset_1_firstrun_1_u_1_coach_0_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/desktop/systems_html_returning_1_coach_0_1440.png](evidence/page-02/desktop/systems_html_returning_1_coach_0_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/desktop/systems_html_sim_empty_coach_0_1440.png](evidence/page-02/desktop/systems_html_sim_empty_coach_0_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/desktop/systems_html_sim_error_coach_0_1440.png](evidence/page-02/desktop/systems_html_sim_error_coach_0_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/desktop/systems_html_sim_loading_coach_0_1440.png](evidence/page-02/desktop/systems_html_sim_loading_coach_0_1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/mobile/systems_html_reset_1_firstrun_1_u_1_coach_0_390.png](evidence/page-02/mobile/systems_html_reset_1_firstrun_1_u_1_coach_0_390.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/mobile/systems_html_returning_1_coach_0_390.png](evidence/page-02/mobile/systems_html_returning_1_coach_0_390.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/empty-desktop.png](evidence/page-02/verified/empty-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/entry-regression.png](evidence/page-02/verified/entry-regression.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/error-desktop.png](evidence/page-02/verified/error-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/first-time-desktop.png](evidence/page-02/verified/first-time-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/firstrun-1-mobile.png](evidence/page-02/verified/firstrun-1-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/how-it-works.png](evidence/page-02/verified/how-it-works.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/loading-desktop.png](evidence/page-02/verified/loading-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/results.json](evidence/page-02/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-02/verified/returning-1-mobile.png](evidence/page-02/verified/returning-1-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/returning-desktop.png](evidence/page-02/verified/returning-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/sim-empty-mobile.png](evidence/page-02/verified/sim-empty-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/sim-error-mobile.png](evidence/page-02/verified/sim-error-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/sim-loading-mobile.png](evidence/page-02/verified/sim-loading-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verified/table-desktop.png](evidence/page-02/verified/table-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-02/verify-projects.cjs](evidence/page-02/verify-projects.cjs) | Read-only review or acceptance runner/helper | Tracked |

### evidence/page-03

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-03/baseline/captures.json](evidence/page-03/baseline/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-03/baseline/empty.png](evidence/page-03/baseline/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/baseline/error.png](evidence/page-03/baseline/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/baseline/loading.png](evidence/page-03/baseline/loading.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/baseline/results.json](evidence/page-03/baseline/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-03/baseline/sample-documents.png](evidence/page-03/baseline/sample-documents.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/baseline/start-1440.png](evidence/page-03/baseline/start-1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/baseline/start-390.png](evidence/page-03/baseline/start-390.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/boundary-before.json](evidence/page-03/boundary-before.json) | Protected-source boundary/hash evidence | Tracked |
| [evidence/page-03/review-entry.cjs](evidence/page-03/review-entry.cjs) | Read-only review or acceptance runner/helper | Tracked |
| [evidence/page-03/verified/desktop.png](evidence/page-03/verified/desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/verified/empty.png](evidence/page-03/verified/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/verified/error.png](evidence/page-03/verified/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/verified/loading.png](evidence/page-03/verified/loading.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/verified/mobile.png](evidence/page-03/verified/mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/verified/rejected-files.png](evidence/page-03/verified/rejected-files.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/verified/results.json](evidence/page-03/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-03/verified/sample-documents.png](evidence/page-03/verified/sample-documents.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/verified/text-preview.png](evidence/page-03/verified/text-preview.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-03/verify-inputs.cjs](evidence/page-03/verify-inputs.cjs) | Read-only review or acceptance runner/helper | Tracked |

### evidence/page-04

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-04/baseline/approvers-1440.png](evidence/page-04/baseline/approvers-1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/baseline/approvers-390.png](evidence/page-04/baseline/approvers-390.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/baseline/captures.json](evidence/page-04/baseline/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-04/baseline/empty.png](evidence/page-04/baseline/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/baseline/error.png](evidence/page-04/baseline/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/baseline/loading.png](evidence/page-04/baseline/loading.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/baseline/results.json](evidence/page-04/baseline/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-04/boundary-before.json](evidence/page-04/boundary-before.json) | Protected-source boundary/hash evidence | Tracked |
| [evidence/page-04/empty-state-correction/empty.png](evidence/page-04/empty-state-correction/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/empty-state-correction/results.json](evidence/page-04/empty-state-correction/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-04/review-approvers.cjs](evidence/page-04/review-approvers.cjs) | Read-only review or acceptance runner/helper | Tracked |
| [evidence/page-04/verified/desktop.png](evidence/page-04/verified/desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/verified/empty.png](evidence/page-04/verified/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/verified/error.png](evidence/page-04/verified/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/verified/loading.png](evidence/page-04/verified/loading.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/verified/mobile.png](evidence/page-04/verified/mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/verified/results.json](evidence/page-04/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-04/verified/unassigned.png](evidence/page-04/verified/unassigned.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-04/verify-approvers.cjs](evidence/page-04/verify-approvers.cjs) | Read-only review or acceptance runner/helper | Tracked |

### evidence/page-05

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-05/baseline/access-guidance.png](evidence/page-05/baseline/access-guidance.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/baseline/authorized.png](evidence/page-05/baseline/authorized.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/baseline/captures.json](evidence/page-05/baseline/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-05/baseline/empty.png](evidence/page-05/baseline/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/baseline/error.png](evidence/page-05/baseline/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/baseline/loading.png](evidence/page-05/baseline/loading.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/baseline/repository-1440.png](evidence/page-05/baseline/repository-1440.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/baseline/repository-390.png](evidence/page-05/baseline/repository-390.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/baseline/results.json](evidence/page-05/baseline/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-05/boundary-before.json](evidence/page-05/boundary-before.json) | Protected-source boundary/hash evidence | Tracked |
| [evidence/page-05/review-repository.cjs](evidence/page-05/review-repository.cjs) | Read-only review or acceptance runner/helper | Tracked |
| [evidence/page-05/verified/access-guidance.png](evidence/page-05/verified/access-guidance.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/verified/authorized.png](evidence/page-05/verified/authorized.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/verified/connected-transition.json](evidence/page-05/verified/connected-transition.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-05/verified/desktop.png](evidence/page-05/verified/desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/verified/error.png](evidence/page-05/verified/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/verified/later-transition.json](evidence/page-05/verified/later-transition.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-05/verified/loading.png](evidence/page-05/verified/loading.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/verified/mobile.png](evidence/page-05/verified/mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-05/verified/post-creation-draft.json](evidence/page-05/verified/post-creation-draft.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-05/verified/results.json](evidence/page-05/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-05/verify-repository.cjs](evidence/page-05/verify-repository.cjs) | Read-only review or acceptance runner/helper | Tracked |

### evidence/page-06

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-06/baseline/captures.json](evidence/page-06/baseline/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-06/baseline/conversation-desktop.png](evidence/page-06/baseline/conversation-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/baseline/conversation-mobile.png](evidence/page-06/baseline/conversation-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/baseline/edit-other.png](evidence/page-06/baseline/edit-other.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/baseline/empty.png](evidence/page-06/baseline/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/baseline/error.png](evidence/page-06/baseline/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/baseline/loading.png](evidence/page-06/baseline/loading.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/baseline/results.json](evidence/page-06/baseline/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-06/baseline/saved-review.png](evidence/page-06/baseline/saved-review.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/boundary-before.json](evidence/page-06/boundary-before.json) | Protected-source boundary/hash evidence | Tracked |
| [evidence/page-06/focused-test-edge.md](evidence/page-06/focused-test-edge.md) | Focused regression reproduction/results | Tracked |
| [evidence/page-06/hold-probe/results.json](evidence/page-06/hold-probe/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-06/hold-probe/source-status.json](evidence/page-06/hold-probe/source-status.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-06/review-conversation.cjs](evidence/page-06/review-conversation.cjs) | Read-only review or acceptance runner/helper | Tracked |
| [evidence/page-06/review-held-source.cjs](evidence/page-06/review-held-source.cjs) | Read-only review or acceptance runner/helper | Tracked |
| [evidence/page-06/verified/checkpoint.json](evidence/page-06/verified/checkpoint.json) | Isolated synthetic browser checkpoint; not live user state | Tracked |
| [evidence/page-06/verified/empty.png](evidence/page-06/verified/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verified/error.png](evidence/page-06/verified/error.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verified/fresh-desktop.png](evidence/page-06/verified/fresh-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verified/held-transitions.json](evidence/page-06/verified/held-transitions.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-06/verified/historical-source-preservation.json](evidence/page-06/verified/historical-source-preservation.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-06/verified/legacy.png](evidence/page-06/verified/legacy.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verified/loading.png](evidence/page-06/verified/loading.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verified/mobile-form.png](evidence/page-06/verified/mobile-form.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verified/mobile-review.png](evidence/page-06/verified/mobile-review.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verified/older-version.png](evidence/page-06/verified/older-version.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verified/results.json](evidence/page-06/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-06/verified/saved-v1.png](evidence/page-06/verified/saved-v1.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-06/verify-conversation.cjs](evidence/page-06/verify-conversation.cjs) | Read-only review or acceptance runner/helper | Tracked |

### evidence/page-07

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-07/baseline/captures.json](evidence/page-07/baseline/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-07/baseline/desktop.png](evidence/page-07/baseline/desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-07/baseline/evidence-open.png](evidence/page-07/baseline/evidence-open.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-07/baseline/held-and-unresolved.png](evidence/page-07/baseline/held-and-unresolved.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-07/baseline/mobile.png](evidence/page-07/baseline/mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-07/baseline/results.json](evidence/page-07/baseline/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-07/baseline/review-notes.json](evidence/page-07/baseline/review-notes.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-07/baseline/running-after-questionnaire.png](evidence/page-07/baseline/running-after-questionnaire.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-07/boundary-before.json](evidence/page-07/boundary-before.json) | Protected-source boundary/hash evidence | Untracked |
| [evidence/page-07/focused-test-edge.md](evidence/page-07/focused-test-edge.md) | Focused regression reproduction/results | Untracked |
| [evidence/page-07/hold-probe/captures.json](evidence/page-07/hold-probe/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Tracked |
| [evidence/page-07/hold-probe/held-and-unresolved.png](evidence/page-07/hold-probe/held-and-unresolved.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-07/hold-probe/results.json](evidence/page-07/hold-probe/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Tracked |
| [evidence/page-07/hold-probe/running-after-questionnaire.png](evidence/page-07/hold-probe/running-after-questionnaire.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Tracked |
| [evidence/page-07/review-held-understanding.cjs](evidence/page-07/review-held-understanding.cjs) | Read-only review or acceptance runner/helper | Tracked |
| [evidence/page-07/review-understanding.cjs](evidence/page-07/review-understanding.cjs) | Read-only review or acceptance runner/helper | Tracked |
| [evidence/page-07/verified/browser-route-preview.png](evidence/page-07/verified/browser-route-preview.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/browser-route.json](evidence/page-07/verified/browser-route.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-07/verified/checkpoint.json](evidence/page-07/verified/checkpoint.json) | Isolated synthetic browser checkpoint; not live user state | Untracked |
| [evidence/page-07/verified/correction.png](evidence/page-07/verified/correction.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/desktop.png](evidence/page-07/verified/desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/empty.png](evidence/page-07/verified/empty.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/evidence-open.png](evidence/page-07/verified/evidence-open.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/held-evidence.png](evidence/page-07/verified/held-evidence.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/mobile-source-editor.png](evidence/page-07/verified/mobile-source-editor.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/mobile.png](evidence/page-07/verified/mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/other-projects-before.json](evidence/page-07/verified/other-projects-before.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-07/verified/pending-inputs.png](evidence/page-07/verified/pending-inputs.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/progress.png](evidence/page-07/verified/progress.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verified/results.json](evidence/page-07/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Untracked |
| [evidence/page-07/verified/source-stale.png](evidence/page-07/verified/source-stale.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-07/verify-understanding.cjs](evidence/page-07/verify-understanding.cjs) | Read-only review or acceptance runner/helper | Untracked |

### evidence/page-08

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-08/baseline/after-approval.png](evidence/page-08/baseline/after-approval.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/baseline/before-approval.png](evidence/page-08/baseline/before-approval.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/baseline/captures.json](evidence/page-08/baseline/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/baseline/desktop.png](evidence/page-08/baseline/desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/baseline/direct-held-entry.png](evidence/page-08/baseline/direct-held-entry.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/baseline/mobile.png](evidence/page-08/baseline/mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/baseline/results.json](evidence/page-08/baseline/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Untracked |
| [evidence/page-08/boundary-before.json](evidence/page-08/boundary-before.json) | Protected-source boundary/hash evidence | Untracked |
| [evidence/page-08/focused-test-edge.md](evidence/page-08/focused-test-edge.md) | Focused regression reproduction/results | Untracked |
| [evidence/page-08/review-package.cjs](evidence/page-08/review-package.cjs) | Read-only review or acceptance runner/helper | Untracked |
| [evidence/page-08/source-before-context.js](evidence/page-08/source-before-context.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-08/source-before-model.js](evidence/page-08/source-before-model.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-08/verified/approval-attempt.json](evidence/page-08/verified/approval-attempt.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/approval.json](evidence/page-08/verified/approval.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/browser-route-preview.png](evidence/page-08/verified/browser-route-preview.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/browser-route.json](evidence/page-08/verified/browser-route.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/change-preview.png](evidence/page-08/verified/change-preview.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/checkpoint.json](evidence/page-08/verified/checkpoint.json) | Isolated synthetic browser checkpoint; not live user state | Untracked |
| [evidence/page-08/verified/downloads/aiae-context-newsletter-subscriber-nurture-with-consultation-handoff-v3.json](evidence/page-08/verified/downloads/aiae-context-newsletter-subscriber-nurture-with-consultation-handoff-v3.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/draft-desktop.png](evidence/page-08/verified/draft-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/export-roundtrip.json](evidence/page-08/verified/export-roundtrip.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/held-entry.png](evidence/page-08/verified/held-entry.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/historical-approved.png](evidence/page-08/verified/historical-approved.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/imports/invalid-nested-record.json](evidence/page-08/verified/imports/invalid-nested-record.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/imports/malformed.json](evidence/page-08/verified/imports/malformed.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/imports/modified-copy.json](evidence/page-08/verified/imports/modified-copy.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/imports/same-approved-number.json](evidence/page-08/verified/imports/same-approved-number.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/imports/wrong-project.json](evidence/page-08/verified/imports/wrong-project.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/mobile-control-bounds.json](evidence/page-08/verified/mobile-control-bounds.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verified/mobile-editor.png](evidence/page-08/verified/mobile-editor.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/mobile-package.png](evidence/page-08/verified/mobile-package.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/mobile-source.png](evidence/page-08/verified/mobile-source.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/named-approval.png](evidence/page-08/verified/named-approval.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/older-version.png](evidence/page-08/verified/older-version.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/reopened-export.png](evidence/page-08/verified/reopened-export.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-08/verified/results.json](evidence/page-08/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Untracked |
| [evidence/page-08/verified/source-open.txt](evidence/page-08/verified/source-open.txt) | Supporting artifact; inspect associated page audit | Untracked |
| [evidence/page-08/verified/version-1.json](evidence/page-08/verified/version-1.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-08/verify-package.cjs](evidence/page-08/verify-package.cjs) | Read-only review or acceptance runner/helper | Untracked |

### evidence/page-09

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-09/baseline/captures.json](evidence/page-09/baseline/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-09/baseline/desktop.png](evidence/page-09/baseline/desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/baseline/mobile.png](evidence/page-09/baseline/mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/baseline/results.json](evidence/page-09/baseline/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Untracked |
| [evidence/page-09/boundary-before.json](evidence/page-09/boundary-before.json) | Protected-source boundary/hash evidence | Untracked |
| [evidence/page-09/focused-test-edge.md](evidence/page-09/focused-test-edge.md) | Focused regression reproduction/results | Untracked |
| [evidence/page-09/review-baseline.cjs](evidence/page-09/review-baseline.cjs) | Read-only review or acceptance runner/helper | Untracked |
| [evidence/page-09/source-before/assets/css/components.css](evidence/page-09/source-before/assets/css/components.css) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/css/pages/context.css](evidence/page-09/source-before/assets/css/pages/context.css) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/chat.js](evidence/page-09/source-before/assets/js/chat.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/components.js](evidence/page-09/source-before/assets/js/components.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/core.js](evidence/page-09/source-before/assets/js/core.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/data/context.js](evidence/page-09/source-before/assets/js/data/context.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/data/tour-steps.js](evidence/page-09/source-before/assets/js/data/tour-steps.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/data/workspaces.js](evidence/page-09/source-before/assets/js/data/workspaces.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/model.js](evidence/page-09/source-before/assets/js/model.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/pages/context.js](evidence/page-09/source-before/assets/js/pages/context.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/pages/new-system.js](evidence/page-09/source-before/assets/js/pages/new-system.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/pages/requirements.js](evidence/page-09/source-before/assets/js/pages/requirements.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/pages/system.js](evidence/page-09/source-before/assets/js/pages/system.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/assets/js/shell.js](evidence/page-09/source-before/assets/js/shell.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/source-before/dev/check.js](evidence/page-09/source-before/dev/check.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-09/verified/browser-route-sheet.png](evidence/page-09/verified/browser-route-sheet.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/browser-route.json](evidence/page-09/verified/browser-route.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-09/verified/checkpoint.json](evidence/page-09/verified/checkpoint.json) | Isolated synthetic browser checkpoint; not live user state | Untracked |
| [evidence/page-09/verified/failed-evidence.png](evidence/page-09/verified/failed-evidence.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/historical-baseline.png](evidence/page-09/verified/historical-baseline.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/initial-desktop.png](evidence/page-09/verified/initial-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/mobile-editor.png](evidence/page-09/verified/mobile-editor.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/mobile-sheet.png](evidence/page-09/verified/mobile-sheet.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/partial-signoff.png](evidence/page-09/verified/partial-signoff.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/ready-for-review.png](evidence/page-09/verified/ready-for-review.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/results.json](evidence/page-09/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Untracked |
| [evidence/page-09/verified/same-person-explicit-roles.png](evidence/page-09/verified/same-person-explicit-roles.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/saved-details.png](evidence/page-09/verified/saved-details.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/verified-baseline.png](evidence/page-09/verified/verified-baseline.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-09/verified/verified-record.json](evidence/page-09/verified/verified-record.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-09/verify-baseline.cjs](evidence/page-09/verify-baseline.cjs) | Read-only review or acceptance runner/helper | Untracked |

### evidence/page-10

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-10/baseline/captures.json](evidence/page-10/baseline/captures.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-10/baseline/desktop.png](evidence/page-10/baseline/desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/baseline/mobile.png](evidence/page-10/baseline/mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/baseline/results.json](evidence/page-10/baseline/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Untracked |
| [evidence/page-10/baseline/stale-baseline.png](evidence/page-10/baseline/stale-baseline.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/boundary-before.json](evidence/page-10/boundary-before.json) | Protected-source boundary/hash evidence | Untracked |
| [evidence/page-10/review-requirements.cjs](evidence/page-10/review-requirements.cjs) | Read-only review or acceptance runner/helper | Untracked |
| [evidence/page-10/source-before/assets/css/pages/requirements.css](evidence/page-10/source-before/assets/css/pages/requirements.css) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/chat.js](evidence/page-10/source-before/assets/js/chat.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/components.js](evidence/page-10/source-before/assets/js/components.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/core.js](evidence/page-10/source-before/assets/js/core.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/data/context.js](evidence/page-10/source-before/assets/js/data/context.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/data/data-design.js](evidence/page-10/source-before/assets/js/data/data-design.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/data/requirements.js](evidence/page-10/source-before/assets/js/data/requirements.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/data/tour-steps.js](evidence/page-10/source-before/assets/js/data/tour-steps.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/data/workspaces.js](evidence/page-10/source-before/assets/js/data/workspaces.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/model.js](evidence/page-10/source-before/assets/js/model.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/pages/context.js](evidence/page-10/source-before/assets/js/pages/context.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/pages/data.js](evidence/page-10/source-before/assets/js/pages/data.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/pages/requirements.js](evidence/page-10/source-before/assets/js/pages/requirements.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/assets/js/shell.js](evidence/page-10/source-before/assets/js/shell.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/source-before/dev/check.js](evidence/page-10/source-before/dev/check.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/page-10/verified/approved-two-reviewers.png](evidence/page-10/verified/approved-two-reviewers.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/approved.json](evidence/page-10/verified/approved.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-10/verified/browser-route.json](evidence/page-10/verified/browser-route.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-10/verified/browser-route.png](evidence/page-10/verified/browser-route.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/checkpoint.json](evidence/page-10/verified/checkpoint.json) | Isolated synthetic browser checkpoint; not live user state | Untracked |
| [evidence/page-10/verified/checks-log.txt](evidence/page-10/verified/checks-log.txt) | Supporting artifact; inspect associated page audit | Untracked |
| [evidence/page-10/verified/draft-desktop.png](evidence/page-10/verified/draft-desktop.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/failure-ui.json](evidence/page-10/verified/failure-ui.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-10/verified/held-generation.png](evidence/page-10/verified/held-generation.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/historical-approved-version.png](evidence/page-10/verified/historical-approved-version.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/mobile-compare.png](evidence/page-10/verified/mobile-compare.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/mobile-editor.png](evidence/page-10/verified/mobile-editor.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/mobile-review.png](evidence/page-10/verified/mobile-review.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/mobile-viewport.png](evidence/page-10/verified/mobile-viewport.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/older-requirements.png](evidence/page-10/verified/older-requirements.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/owner-source-records.png](evidence/page-10/verified/owner-source-records.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/partial-named-review.png](evidence/page-10/verified/partial-named-review.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/ready-for-signoff.json](evidence/page-10/verified/ready-for-signoff.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-10/verified/recorded-decisions.png](evidence/page-10/verified/recorded-decisions.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/refreshed-preserved-correction.png](evidence/page-10/verified/refreshed-preserved-correction.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/results.json](evidence/page-10/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Untracked |
| [evidence/page-10/verified/source-boundary.json](evidence/page-10/verified/source-boundary.json) | Protected-source boundary/hash evidence | Untracked |
| [evidence/page-10/verified/stale-approved-readable.png](evidence/page-10/verified/stale-approved-readable.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/page-10/verified/version-1.json](evidence/page-10/verified/version-1.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/page-10/verify-requirements.cjs](evidence/page-10/verify-requirements.cjs) | Read-only review or acceptance runner/helper | Untracked |

### evidence/page-11-cases-parallel

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-11-cases-parallel/captures.json](evidence/page-11-cases-parallel/captures.json) | Parallel read-only audit evidence; consult audit for capture provenance - captured state/metadata | Untracked |
| [evidence/page-11-cases-parallel/case-detail.png](evidence/page-11-cases-parallel/case-detail.png) | Parallel read-only audit evidence; consult audit for capture provenance - browser capture | Untracked |
| [evidence/page-11-cases-parallel/desktop.png](evidence/page-11-cases-parallel/desktop.png) | Parallel read-only audit evidence; consult audit for capture provenance - browser capture | Untracked |
| [evidence/page-11-cases-parallel/findings.md](evidence/page-11-cases-parallel/findings.md) | Supporting review/evidence instructions | Untracked |
| [evidence/page-11-cases-parallel/mobile.png](evidence/page-11-cases-parallel/mobile.png) | Parallel read-only audit evidence; consult audit for capture provenance - browser capture | Untracked |
| [evidence/page-11-cases-parallel/review-cases.cjs](evidence/page-11-cases-parallel/review-cases.cjs) | Read-only review or acceptance runner/helper | Untracked |

### evidence/page-12-data-sources-parallel

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-12-data-sources-parallel/capture.cjs](evidence/page-12-data-sources-parallel/capture.cjs) | Read-only review or acceptance runner/helper | Untracked |
| [evidence/page-12-data-sources-parallel/findings.md](evidence/page-12-data-sources-parallel/findings.md) | Supporting review/evidence instructions | Untracked |
| [evidence/page-12-data-sources-parallel/post-change-browser-errors.json](evidence/page-12-data-sources-parallel/post-change-browser-errors.json) | Parallel read-only audit evidence; consult audit for capture provenance - captured state/metadata | Untracked |
| [evidence/page-12-data-sources-parallel/post-change-desktop.json](evidence/page-12-data-sources-parallel/post-change-desktop.json) | Parallel read-only audit evidence; consult audit for capture provenance - captured state/metadata | Untracked |
| [evidence/page-12-data-sources-parallel/post-change-desktop.png](evidence/page-12-data-sources-parallel/post-change-desktop.png) | Parallel read-only audit evidence; consult audit for capture provenance - browser capture | Untracked |
| [evidence/page-12-data-sources-parallel/post-change-mobile.json](evidence/page-12-data-sources-parallel/post-change-mobile.json) | Parallel read-only audit evidence; consult audit for capture provenance - captured state/metadata | Untracked |
| [evidence/page-12-data-sources-parallel/post-change-mobile.png](evidence/page-12-data-sources-parallel/post-change-mobile.png) | Parallel read-only audit evidence; consult audit for capture provenance - browser capture | Untracked |

### evidence/page-13

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/page-13/baseline/facts.json](evidence/page-13/baseline/facts.json) | Pending Page13 review evidence - captured state/metadata | Untracked |
| [evidence/page-13/baseline/mapping-desktop.png](evidence/page-13/baseline/mapping-desktop.png) | Pending Page13 review evidence - browser capture | Untracked |
| [evidence/page-13/baseline/mapping-mobile.png](evidence/page-13/baseline/mapping-mobile.png) | Pending Page13 review evidence - browser capture | Untracked |
| [evidence/page-13/baseline/results.json](evidence/page-13/baseline/results.json) | Pending Page13 review evidence - recorded check results | Untracked |
| [evidence/page-13/mapping-audit-facts.md](evidence/page-13/mapping-audit-facts.md) | Supporting review/evidence instructions | Untracked |
| [evidence/page-13/review-mapping.cjs](evidence/page-13/review-mapping.cjs) | Read-only review or acceptance runner/helper | Untracked |

### evidence/pages-11-12

| File | Purpose | Git state at handover |
|---|---|---|
| [evidence/pages-11-12/boundary-before.json](evidence/pages-11-12/boundary-before.json) | Protected-source boundary/hash evidence | Untracked |
| [evidence/pages-11-12/boundary-checks.txt](evidence/pages-11-12/boundary-checks.txt) | Protected-source boundary/hash evidence | Untracked |
| [evidence/pages-11-12/final-case-checks.txt](evidence/pages-11-12/final-case-checks.txt) | Supporting artifact; inspect associated page audit | Untracked |
| [evidence/pages-11-12/final-checks.txt](evidence/pages-11-12/final-checks.txt) | Supporting artifact; inspect associated page audit | Untracked |
| [evidence/pages-11-12/fixtures/source-duplicate-fields.csv](evidence/pages-11-12/fixtures/source-duplicate-fields.csv) | Synthetic native-file test input | Untracked |
| [evidence/pages-11-12/fixtures/source-empty.csv](evidence/pages-11-12/fixtures/source-empty.csv) | Synthetic native-file test input | Untracked |
| [evidence/pages-11-12/fixtures/source-malformed.json](evidence/pages-11-12/fixtures/source-malformed.json) | Synthetic native-file test input | Untracked |
| [evidence/pages-11-12/fixtures/source-object.json](evidence/pages-11-12/fixtures/source-object.json) | Synthetic native-file test input | Untracked |
| [evidence/pages-11-12/fixtures/source-unparsed.xlsx](evidence/pages-11-12/fixtures/source-unparsed.xlsx) | Synthetic native-file test input | Untracked |
| [evidence/pages-11-12/fixtures/source-valid.csv](evidence/pages-11-12/fixtures/source-valid.csv) | Synthetic native-file test input | Untracked |
| [evidence/pages-11-12/fixtures/source-valid.json](evidence/pages-11-12/fixtures/source-valid.json) | Synthetic native-file test input | Untracked |
| [evidence/pages-11-12/integration-checks.txt](evidence/pages-11-12/integration-checks.txt) | Supporting artifact; inspect associated page audit | Untracked |
| [evidence/pages-11-12/source-before/assets/css/pages/data.css](evidence/pages-11-12/source-before/assets/css/pages/data.css) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/css/pages/requirements.css](evidence/pages-11-12/source-before/assets/css/pages/requirements.css) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/chat.js](evidence/pages-11-12/source-before/assets/js/chat.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/components.js](evidence/pages-11-12/source-before/assets/js/components.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/core.js](evidence/pages-11-12/source-before/assets/js/core.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/data/context.js](evidence/pages-11-12/source-before/assets/js/data/context.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/data/data-design.js](evidence/pages-11-12/source-before/assets/js/data/data-design.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/data/requirements.js](evidence/pages-11-12/source-before/assets/js/data/requirements.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/data/tour-steps.js](evidence/pages-11-12/source-before/assets/js/data/tour-steps.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/model.js](evidence/pages-11-12/source-before/assets/js/model.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/pages/context.js](evidence/pages-11-12/source-before/assets/js/pages/context.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/pages/data.js](evidence/pages-11-12/source-before/assets/js/pages/data.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/pages/requirements.js](evidence/pages-11-12/source-before/assets/js/pages/requirements.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/assets/js/shell.js](evidence/pages-11-12/source-before/assets/js/shell.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-before/dev/check.js](evidence/pages-11-12/source-before/dev/check.js) | Protected preimplementation source snapshot | Untracked |
| [evidence/pages-11-12/source-checks.txt](evidence/pages-11-12/source-checks.txt) | Supporting artifact; inspect associated page audit | Untracked |
| [evidence/pages-11-12/verified/boundary-worker.json](evidence/pages-11-12/verified/boundary-worker.json) | Protected-source boundary/hash evidence | Untracked |
| [evidence/pages-11-12/verified/cases-approved.json](evidence/pages-11-12/verified/cases-approved.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/pages-11-12/verified/cases-concurrent-protected.png](evidence/pages-11-12/verified/cases-concurrent-protected.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-historical-approved.png](evidence/pages-11-12/verified/cases-historical-approved.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-initial.png](evidence/pages-11-12/verified/cases-initial.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-mobile-detail.png](evidence/pages-11-12/verified/cases-mobile-detail.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-mobile-final.png](evidence/pages-11-12/verified/cases-mobile-final.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-mobile.png](evidence/pages-11-12/verified/cases-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-ready-review.json](evidence/pages-11-12/verified/cases-ready-review.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/pages-11-12/verified/cases-refresh-preserves-edits.png](evidence/pages-11-12/verified/cases-refresh-preserves-edits.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-tested-preview-route.png](evidence/pages-11-12/verified/cases-tested-preview-route.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-ui-approved.png](evidence/pages-11-12/verified/cases-ui-approved.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/cases-ui-partial-review.png](evidence/pages-11-12/verified/cases-ui-partial-review.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/checkpoint.json](evidence/pages-11-12/verified/checkpoint.json) | Isolated synthetic browser checkpoint; not live user state | Untracked |
| [evidence/pages-11-12/verified/failure-ui.json](evidence/pages-11-12/verified/failure-ui.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/pages-11-12/verified/initial-case-set.json](evidence/pages-11-12/verified/initial-case-set.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/pages-11-12/verified/initial-sources.json](evidence/pages-11-12/verified/initial-sources.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/pages-11-12/verified/results.json](evidence/pages-11-12/verified/results.json) | Page evidence; consult page audit for baseline/final classification - recorded check results | Untracked |
| [evidence/pages-11-12/verified/source-added-needs-review.png](evidence/pages-11-12/verified/source-added-needs-review.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/source-boundary.json](evidence/pages-11-12/verified/source-boundary.json) | Protected-source boundary/hash evidence | Untracked |
| [evidence/pages-11-12/verified/source-csv-fields.png](evidence/pages-11-12/verified/source-csv-fields.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/source-reviewed-workbook.png](evidence/pages-11-12/verified/source-reviewed-workbook.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/sources-final-selected-reference.png](evidence/pages-11-12/verified/sources-final-selected-reference.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/sources-initial.png](evidence/pages-11-12/verified/sources-initial.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/sources-mobile-editor.png](evidence/pages-11-12/verified/sources-mobile-editor.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/sources-mobile-fields.png](evidence/pages-11-12/verified/sources-mobile-fields.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/sources-mobile.png](evidence/pages-11-12/verified/sources-mobile.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/sources-ready-individual-reviews.png](evidence/pages-11-12/verified/sources-ready-individual-reviews.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/sources-ready.json](evidence/pages-11-12/verified/sources-ready.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/pages-11-12/verified/sources-tested-preview-route.png](evidence/pages-11-12/verified/sources-tested-preview-route.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verified/tested-routes.json](evidence/pages-11-12/verified/tested-routes.json) | Page evidence; consult page audit for baseline/final classification - captured state/metadata | Untracked |
| [evidence/pages-11-12/verified/workbook-received.png](evidence/pages-11-12/verified/workbook-received.png) | Page evidence; consult page audit for baseline/final classification - browser capture | Untracked |
| [evidence/pages-11-12/verify-cases-sources.cjs](evidence/pages-11-12/verify-cases-sources.cjs) | Read-only review or acceptance runner/helper | Untracked |

