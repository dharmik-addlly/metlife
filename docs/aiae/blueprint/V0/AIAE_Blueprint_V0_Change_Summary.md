# AIAE Blueprint v0 — Change Summary

## Blueprint revision

The revised blueprint is a 192-page PDF and an editable DOCX with 192 page sections. It preserves the reference blueprint's platform architecture, workflow, 28 agent specifications, G01–G19 guardrails, scenarios, evidence appendices and glossary. The [page-by-page content map](V24_to_V0_Content_Mapping.csv) records 81 retained, 49 reframed, 19 replaced and four removed reference pages. The four removed pages were the dated India implementation schedule.

## Client identity and access model

- Added an enterprise architecture page with separate DEV/APIM and QA/PROD/CyberArk trust-boundary diagrams.
- Defined Microsoft Entra ID as the user and workload identity authority; approved consumer/provider identities and functional IDs govern enterprise access.
- Required APIM mediation for MetLife enterprise APIs and prohibited direct system calls where APIM is required. GitHub, JFrog and ticketing routes remain subject to MetLife confirmation.
- Documented permitted developer supervision in DEV, no permanent developer access in QA/PROD, MetLife approval and CyberArk privileged execution for higher environments, and no independent AIAE production operation.
- Added credential-handling and audit-correlation requirements linking the AIAE run, task, developer, functional identity, APIM request, system action, approval and CyberArk session where applicable.
- Added six explicitly open decisions: IAM-01, IAM-02, API-01, AUD-01, PAM-01 and OPS-01. Their required evidence and integration-readiness conditions are stated without claiming implementation.
- Kept Azure Boards work tracking separate from ITSM access provisioning.

## Evaluator guardrails

Section 4.16 now defines how rule, execution and LLM-judge evaluators bind to a candidate, record PASS/FAIL/BLOCKED results, stop dependent work and return decisions to named humans. Appendix G integrates all 317 proposed checks across six upstream design roles and 28 AIAE agent roles, preserving each evaluator ID, trigger, verification method and failure action. Three long agent tables use continuation pages to keep every row readable. The guide is identified as a proposed control specification, not evidence of implemented evaluators or completed tests. Live outcome evaluation remains outside the current POC.

## Scope, questions and tracker

The current POC remains limited to the approved Japan validation reference, synthetic or approved sample data, mocks and isolated development evidence. Market-system integration and production deployment remain outside the current phase. The published DOCX and PDF no longer cite the reference blueprint or original gap-tracker files.

The evidence-led improvement capability now states that processing operational logs and detecting possible improvements requires approved access to telemetry and relevant systems, including CRM, databases or Adobe Analytics. Without that access, no log-based improvement is claimed.

The published PDF was audited for footer collisions. Redundant later-phase boundary callouts were removed from pages 36, 37, 79 and 83 because the same boundary is already stated in each section. The business-acceptance table on page 131 was compacted so its final “Not approved if” condition remains fully visible above the footer.

The classification register preserves 70 original prompts and GAP IDs in order: 52 regional/in-scope and 18 market-dependent/deferred. The gap tracker preserves every original cell value and adds the requested `Classification` column. Both workbooks retain their two-value, stop-error Excel dropdowns through row 500.

The V0 folder contains the six requested deliverables and the content-mapping CSV. Temporary rendering files, layout sources, scripts, extracted text and local dependency copies were removed after validation.
