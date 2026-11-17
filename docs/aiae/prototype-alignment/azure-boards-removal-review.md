# Azure Boards removal and final AIAE boundary

Status: implemented — 17 November 2026.

## Confirmed product decisions

The receiving developer confirmed the senior's instruction to remove Azure Boards. They also clarified that AIAE ends at Hand over; MetLife handles subsequent delivery, QA/UAT, acceptance and deployment. Proposed new external-process UI was cancelled/discarded. These explicit decisions supersede earlier prototype navigation/tour requirements and earlier 64-step completion counts; they do not rewrite the Master or assert actual enterprise acceptance.

## Implemented

- Removed Azure Boards navigation, board/list interaction, board coach marks, its access-catalog entry and related active guidance/links. Required reviews remain on their own lifecycle screens and in Approvals.
- Old `boards.html` bookmarks show a retirement notice with overview/handover links. No drag, ticket update, external board link or board action remains there. Historical `sys.boards` data and dormant compatibility helpers stay intact; no data migration/reset or backend work.
- Removed tour steps T25A/B/C. Context/system-home now continues directly into Requirements.
- Removed the external MetLife delivery, SIT/UAT, acceptance and future-monitoring stops from the active tour. It has **57 steps**, ending at **T61, Hand over**, with the tour's existing Finish behavior.
- Hand over explains that MetLife owns later work, retains all open items and pending recipient review, and returns to the selected application's overview instead of advancing to enterprise delivery.
- Main navigation, stage denominator, delivery playbook and overall-progress calculation now consistently describe the **eight AIAE stages**, Context → Requirements → Data → Design → Plan → Build → Test → Hand over. Legacy external routes/gates/history remain preserved outside that active journey; later gate decisions are not fabricated.
- Static tour coverage now requires historical screens1–25. Screens26–30 represent the explicitly excluded external/future portion; no false coverage is assigned to replacement screens.

## Scope and deferred work

Prototype only. No real execution, database, external ticket, deployment, receiving-team signature or formal acceptance is implemented. Older Markdown entries mentioning 64 steps/11 stages are historical. This change completes the requested Boards removal and AIAE navigation boundary; it is not repository-wide Master certification.


Verification: retirement/final-step regressions **2/2** (Japan/India; no board rail/links/actions, preserved history across actual rerender, eight-stage playbook, final Finish and selected-overview return). Handover **9/9**, Test **9/9**, complete **57-step tour 1/1**, saved Requirements → Data → Design → Plan → 14-file candidate workflow/reload **1/1**: **20/20** combined browser tests. Candidate-model/project navigation suites also passed. Static checker **0 errors / 0 warnings**, 25/25 in-scope historical screens covered; whitespace check clean. No whole-suite-green or runtime-acceptance claim.

The staged-index digest remains `e01efdb7d835a7cba4703546b22ae0f4cd1d6d3a75c2cd18eb30afab4091e3c4`, identical to removal-task entry. All new edits are unstaged. No backend work, screenshots or temporary browser artifacts were added to the repository.
