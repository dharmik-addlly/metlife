# Handover link on the Test evidence report

Status: **implemented and verified locally; prototype only — 18 November 2026**.

## Requirement

There is no separate UI for handover. In the Test stage, after final testing is done and the evidence report is ready, the same page shows a panel that gives the handover link.

## What changed

- **Stages.** The Hand over stage (`go-live`) is retired. The sidebar, progress and playbook now end at **Test** (7 stages). `AIAE.aiaeStages()` stops at `test`.
- **Evidence report.** After the independent review, `assets/js/pages/test.js` renders a **Handover link** panel (`data-tour="test-handoff"`): a read-only link field, **Copy link**, **Open link**, and a list of what the link covers (evidence report, open items, known limitations). The link is a real URL to this evidence report for the exact candidate (`test.html?sys=…&view=evidence`); it is not an external or fabricated address.
- **Reference vs saved work.** In the reference walkthrough the panel is labelled as sample and nothing is sent or saved. In saved work it appears only when final testing is done and the evidence report is ready, and shows whether the evidence is approved.
- **Next step.** When the evidence gate is approved, the project's next step is “Share the handover link”, pointing at the evidence report.
- **Old route.** `go-live.html` stays as a short notice (“Handover now starts from the evidence report”) with links to the report and the overview. Retired history is preserved. Overview now lists a “Handover link” deliverable from the evidence report.
- **Tour.** The three Hand over steps (T59–T61) are removed and **T56H “Hand over with a link”** ends the Test chapter: **55 steps**, both markets, spotlight on the link panel.

## Not changed / limits

- No package is built, nothing is uploaded or emailed, no approval is recorded from the reference view, and no backend is involved.
- MetLife SIT, QA, UAT and deployment remain outside AIAE's work.
- Japan-as-default market is on hold and unaffected.

## Verification (18 November 2026)

See the developer handover note for the run results. Tests: `dev/handover-experience.test.js` (rewritten for the link), `dev/test-experience.test.js`, `dev/boards-retirement.test.js`, `dev/tour-onboarding.test.js`.
