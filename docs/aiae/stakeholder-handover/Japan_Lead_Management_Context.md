# Japan lead management · business and product context

**Review baseline, 10 December 2026.** Use this companion with the saved context, requirements and test evidence in the handover ZIP. It records the Japan synthetic workflow, its operating rules and the work needed to take that build into a MetLife environment. Business UAT is open.

## Business outcome and scope

A Japan reviewer needs to know why a lead entered a journey, whether contact is permitted, and which decision is waiting. A sales advisor needs a single accepted handoff with its history. Today the inputs arrive separately as quotes, consultation requests, seminar requests and engagement events. A spreadsheet row, an email attempt, an accepted handoff and a completed sale represent different business events. Keeping their identities separate prevents a second email or an inflated conversion count.

The tested scope covers synthetic intake, classification, Japanese email review, timers, simulated delivery, human decisions, internal handoff and reporting. Production marketing consent, dispatch, market sign-off and live Adobe or CRM connections each require separate authorization. The workflow uses UTC for audit events and Japan Standard Time for contact windows. [Japan requirements and parity checks](../../../AIAE%20Japan%20Test%20Data) · [Reference BRD and evidence register](../../../lead_nurturing/BRD_CONTEXT_PACKAGE.md)

## What each person can do

| Person | Work and authority | Evidence a reviewer should see |
|---|---|---|
| Operator | Import records, identify unmatched rows and inspect the review queue. | The source identifier, match result and reason for each exception. |
| Authorized reviewer | Decide the assigned gate, edit permitted content and give a reason for a return. | The actor, gate, thread, UTC time, decision, edits and resulting state. |
| Viewer | Read the workspace and lead history. | A decision is denied even if attempted directly. |
| Sales advisor | Receive an accepted internal handoff and track assignment and completion. | One handoff identity per thread. Assignment and completion are distinct events. |
| Market, compliance and platform owners | Authorize live use, retention, external connections, service targets and the operating environment. | A named decision owner and recorded release evidence before enabling the relevant capability. |

These are functional responsibilities. Production identity groups and named approvers remain deployment decisions. [Governance and parity inputs](../../../AIAE%20Japan%20Test%20Data/05_Japan_Acceptance_and_Parity_Checks.docx)

## Product behavior and acceptance

| Requirement | Rule for this build | Observable check |
|---|---|---|
| REQ-001 · Intake | Import quote, consultation and seminar workbooks. W022 and W033 indicate face-to-face, W011 indicates callback. A linked seminar selects S7. | A seminar carrying generic W033 still reaches S7. Retain the original source-row identity. |
| REQ-002 · Analytics | Match synthetic AdobeAnalytics.xlsx events by unique legacy quote-row ID, raw quote number or known imported lead ID in order. Keep ambiguity visible. | Unmatched event 403 appears as an exception. It adds no engagement to an arbitrary lead. |
| REQ-003 · Routing | Apply suppression first, then a locked scenario, linked request, registration source, banner character, survey rules and fallback. | A locked route survives a rerun. Age 35 enters S3 on the applicable ANS3 C path. Missing survey evidence falls back to S1 with low confidence. |
| REQ-004 · Persona | Confidence below 0.60 opens G2. Consultation and callback paths start at 0.40. Carry the human decision into intent assessment. | A low-confidence consultation pauses. The reviewer can confirm or override and resume the same thread. |
| REQ-005 · Permission | The legacy true flag suppresses contact. False alone cannot establish marketing consent. Hold unknown, conflicting or withdrawn permission. A missing email still permits an eligible internal consultation handoff. | Recheck withdrawal after waiting. Write zero email attempts for the suppressed contact. |
| REQ-006 · Timing | Check the journey cap and cadence, then quiet hours. Hold contact from 23:00 inclusive to 08:00 exclusive JST. | At 22:59 and 08:00 the time rule permits evaluation. At 23:00 and 07:59 it holds. All other eligibility checks still apply. |
| REQ-007 · Content | G1 reviews the Japanese subject and body. A return needs a reason and keeps the message number for redrafting. S5 defaults to medical insurance when interest is still missing after the first email. | Approval records the edited copy and at most one simulated email. A return records the reason and emits no email. |
| REQ-008 · Handoff | G5 considers scores from threshold minus 0.10 inclusive to threshold exclusive. Promotion opens G4. A booked consultation can qualify independently of score. | Repeated G4 acceptance produces one internal handoff, no open duplicate review and no email. |
| REQ-009 · Revival | At the 180-day dormancy threshold, screen for recent activity, active threads, existing consultations, opt-outs, cooldowns and converted leads. Route an eligible S4 candidate to G3. | Excluded leads stay out of the queue. An eligible lead awaits a human revival decision. |
| REQ-010 · Controls and reporting | Enforce role limits, record review decisions, retain thread identity across recovery and reconcile the six operator views. | Viewer writes fail. Refresh or replay cannot create a second handoff. A dashboard count can be traced to the records that produced it. |

Sources for implementation and acceptance are the approved documents **requirement_baseline.md** and **test_case_baseline.md** under **documents/** in the handover ZIP. Field definitions and Japanese copy have separate source owners. [Field workbook](../../../AIAE%20Japan%20Test%20Data/02_Japan_Available_Data_Fields.xlsx) · [Email template reference](../../../AIAE%20Japan%20Test%20Data/03_Japan_Email_Template_Reference.docx)

### Journey settings

Use the following synthetic configuration to reproduce acceptance. Keep each value attached to its journey. A cap of one prevents a second contact even when another cadence interval has elapsed. These numbers carry no live campaign authorization. [Japan BRD, journey configuration table](../../../AIAE%20Japan%20Test%20Data/01_Japan_Lead_Nurturing_Requirements.docx)

| Journey | Starting score | Handoff threshold | Cadence in days | Email cap |
|---|---:|---:|---:|---:|
| S1 | 0.40 | 0.80 | 3 | 5 |
| S2 | 0.45 | 0.80 | 3 | 5 |
| S3 | 0.35 | 0.80 | 1 | 5 |
| S4 | 0.20 | 0.75 | 7 | 2 |
| S5 | 0.60 | 0.80 | 2 | 3 |
| S6 | 0.85 | 0.85 | 1 | 1 |
| S7 | 0.88 | 0.85 | 1 | 1 |

### How business UAT should read the workspace

Open the Dashboard, follow a pending item into Review queue, inspect the Lead detail and make an authorized synthetic decision. Verify the resulting Activity record and Analytics count. Repeat as a viewer, after a withdrawal, across the JST boundary and with an email-less consultation. Switch between Japanese and English while editing and verify the selected record and draft survive. The Leads screen should still find the same source identifier.

Count pending decisions by open review items and internal conversions by accepted handoffs. Define the reporting period, eligible cohort and denominator with the market owner before interpreting a simulated delivery percentage as a business KPI. No conversion improvement or production service target was measured in this review.

## Architecture and engineering review

| Area | Evidence from the reference and the verified delivery | Work before production |
|---|---|---|
| Orchestration | The reference LangGraph wires identity, persona, intent, strategy, writing, send, scoring, handoff, dormancy and cadence nodes. It binds the LLM to selected tasks. The delivered journey service also compiles a LangGraph, with nine ordered classification nodes. | Demonstrate checkpoint recovery and retry for each external effect on the chosen durable runtime. Keep deterministic consent, timing and approval rules enforceable independently of model output. |
| Frontend structure | The reference separates its shell, navigation and lead components. The generated App.tsx is 809 lines and combines several screens. | Extract the shared shell and queue, lead detail and review views along their existing state boundaries. Keep selection, locale and unfinished edits across navigation. Repeat the same browser journeys after extraction. |
| Service structure | The generated routes module is 970 lines and intake service is 2,101 lines. This concentrates import, mapping and workflow changes in a few files. | Separate workbook adapters and matching decisions at existing interfaces. Keep the route responsible for authorization, validation and response mapping. Run frozen tests against the same data before and after moving logic. |
| Database and replay | The generated FastAPI startup opens SQLite, creates tables through SQLAlchemy and invokes seed logic. The package lists Alembic as a dependency but contains no versioned migration chain. | Add a PostgreSQL connection path, explicit versioned migrations and a separate synthetic seed command. Validate foreign keys, time types and a database-enforced uniqueness rule for the handoff business key. Test concurrent submissions in separate transactions, migrate an existing database and rehearse restore. |
| Infrastructure | The master blueprint describes a target Azure platform. The handover evidence identifies a tested local runtime. | Follow the Azure guide for ownership, private networking, identity, AKS, registry, database, files, messaging, telemetry, and release and recovery checks. Record actual resource configuration in MetLife's delivery repository. |

[Reference graph](../../../lead_nurturing/metlife_agents_backend/core/v1/services/agents/graph.py) · [Reference components](../../../lead_nurturing/metlife-frontend/components) · [Reference database models](../../../lead_nurturing/metlife_agents_backend/model/database/v1) · [Master blueprint](../blueprint/Four_Document_Suite_V0.1/Final_V0.2/AIAE_Master_Blueprint_V0.2_Refined.html) · [Azure setup guide](../../../aiae_development/backend/core/v1/services/build/azure-setup.html)

## Handover decision

The packaged regression evidence reports **89 automated tests, zero failures, errors or skips** for build v2, source SHA-256 `6bf541bdc00c88e4727f6f43fe2a3cda51dc07bc459de519227fd4aa61dd59f1`. Business UAT is recorded as **not run**. Use the pack for the synthetic handover. Production release still needs business UAT, database migration and recovery evidence, security and market approval, and a named operating team.

**MetLife owns the environment and its operation after handover.** This includes tenant and subscription selection, provisioning, access, cost, monitoring, incident response, backup restoration and production release authorization. The receiving team should record who accepts each responsibility and when.
