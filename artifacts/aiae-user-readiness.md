# AIAE user readiness

## Release decision

Use AIAE for a supervised pilot with the configured React/FastAPI build environment. General self-service release remains unverified. A clean run means the AIAE source fingerprint stays fixed between project creation and verified handover. Project review decisions, automatic retries, human intervention and generated-application changes are recorded separately.

| Run | What users asked the system to build | Current evidence | AIAE code edits during the run |
|---|---|---|---|
| Test 234 clean | Task management with notifications | Handover verified on development commit `8745f1efb5d1226f48219af26d320d78e83996cc`. All 31 executable acceptance tests passed. Six automation cases were held. Nine additional browser, access and scheduler checks passed. Business UAT was pending. | None. Project review, retry and generated-code changes were needed. |
| Test 567 | Japan lead nurturing with durable human review and server-side Gemini | Build is in progress on the approved 12-task plan. Independent QA verified the campaign importer and a live fictional Gemini request. On the fourth merge, three survey branches produced the wrong journey and an SDK timeout returned placeholder text as a successful result. Final source verification and handover are pending. | Yes. Architecture inference, state modeling, validation, lifecycle recovery, test isolation and revision handling needed changes. |
| LN | Fresh Japan lead nurturing delivery against the same business reference | GitHub private visibility verified for lovishaddlly/LN. Project creation follows Test 567 handover. | To be measured from a fresh source fingerprint. |

[Clean-run evidence](test234-clean-validation.md) · [Japan project evidence](test567/Japan-QA-record.md)

## Criteria for the final assessment

| Question | Evidence to record |
|---|---|
| Can an ordinary project user operate AIAE? | Start from project creation using the supported UI or public workflow. Record every intervention that requires a developer, database access, private service calls or a custom script. |
| Does AIAE generate the right application? | Link the source business requirements and each Japan journey to approved architecture, persisted records, a user-facing path and an executed acceptance result. Record omissions. |
| Does it recover from faults? | Resume interrupted work, preserve approval lineage and saved edits, and verify that retries produce one logical outcome. Distinguish platform-worker recovery from the generated application's own restart test. |
| Is the generated application ready for UAT? | Verify the repository revision, reproduce the local setup, exercise JP/EN operator journeys, review gates, timers, consent changes, duplicate events, a real Gemini call using fictional data and the handover archive. Keep business-owned sign-off open until performed. |
| Can the result generalize? | Record which application classes, integrations, runtimes and deployment profiles were exercised. A second Japan delivery tests repeatability within that class. |
