# Business Requirements Document

## AIAE Lead-Nurturing POC Generation Pilot

**Version:** 1.0  
**Status:** Verified draft for business approval  
**Date:** 30 October 2026  
**Business owners:** MetLife Asia and PMLI (MetLife India)  

---

## Page 1 — Business need, objectives and scope

### 1. Purpose

MetLife requires a governed way to turn approved business context into a reviewable proof-of-concept (POC) application, with clear human decisions, regional data separation and evidence linked to the exact solution version. The pilot will validate the **AI-First Adaptive Engineering (AIAE)** platform against the approved Japan Lead Management POC baseline and, after that validation gate, use AIAE to generate an India lead-nurturing POC.

In plain language, AIAE prepares and proves a candidate application; MetLife decides whether it is acceptable. The India POC will help PMLI nurture permitted PSF existing-customer and BRV bank-referral leads through approved email journeys, identify approved expressions of interest and prepare a controlled handoff to one human advisor. It will not make insurance, underwriting, pricing, eligibility or product-recommendation decisions.

### 2. Business objectives

1. Demonstrate that AIAE can convert approved context into traceable requirements, design, code, tests and a versioned POC candidate.
2. Validate the AIAE engineering process against a locked Japan baseline before India code generation begins.
3. Deliver an India POC covering PSF nurture, BRV referral nurture and dormant-lead revival, with permission, content, contact and handoff controls.
4. Give MetLife an exact candidate, evidence pack and open handoff pull request for its own integration, SIT, QA, UAT and final POC acceptance.
5. Preserve MetLife authority over business rules, data, enterprise systems, source control, environments, release and operations.

### 3. Scope and operating boundary

| Component | In scope | Business boundary |
|---|---|---|
| AIAE platform | Separate regional workspace; approved-source intake; clarification; requirements; synthetic data design; architecture; task planning; code generation; development validation; evidence and handoff. | AIAE works only in approved regional and development boundaries. It cannot approve its own work, write to `main`, run MetLife UAT or deploy to production. |
| Japan validation | Re-create and test the approved Japan POC behavior against a version-locked baseline and synthetic case set. | The result validates the AIAE process for that exact version; it does not modify, connect to or approve a live Japan system. |
| India POC | Three core journeys, supplied P1/P2/Rest bands, approved English/Hindi email content, strong-interest response handling, advisor handoff and audit evidence. | MetLife approves local rules and content, connects test systems, executes formal testing and decides acceptance. |
| MetLife continuation | Access, governance, infrastructure, repository control, real integrations, SIT, QA, UAT and final POC acceptance. | Production integration, release, monitoring and operations require separate MetLife decisions outside this pilot. |

**Primary stakeholders:** MetLife Business/Product Owners, Japan Business/Data/QA, PMLI Business/Data/Compliance/Sales/IT, MetLife Engineering/Security/Architecture/QA, Release and Operations owners, and the AIAE delivery team.

### Key terms

| Term | Plain-language meaning |
|---|---|
| POC | Proof of concept: a candidate used to demonstrate and test the agreed behavior; it is not a production system. |
| PSF / BRV | The two approved India lead sources: existing-customer leads and bank-referral leads, respectively. |
| P1 / P2 / Rest | India-supplied priority bands. AIAE reads them but does not create or change them. |
| PR | Pull request: a controlled request for MetLife to review a code change before it reaches the protected `main` branch. |
| SIT / QA / UAT | System integration testing, quality-assurance testing and user acceptance testing. MetLife performs these formal tests. |

---

## Page 2 — Business and functional requirements

### 4. AIAE platform requirements

| ID | Requirement | Acceptance outcome |
|---|---|---|
| PL-01 | AIAE shall maintain an isolated project record per region, including sources, versions, decisions, requirements, artifacts, tests and evidence. | India and Japan customer data, memory, logs, indexes and credentials cannot cross regional boundaries. |
| PL-02 | AIAE shall ingest only permitted sources, retain provenance and identify gaps, conflicts, assumptions and unanswered questions before formal scope approval. | Context acceptance is recorded before the POC BRD and requirement baseline are approved. |
| PL-03 | AIAE shall maintain stable requirement and test identifiers and trace each approved need through design, task, code, result and decision. | Every mandatory requirement has linked acceptance evidence for the exact candidate. |
| PL-04 | AIAE shall generate code on feature branches, apply approved quality/security checks, and merge passing task PRs only into `development`. | A failed check blocks the affected task; AIAE has no `main` write or production-deployment authority. |
| PL-05 | AIAE shall validate the assembled candidate using approved synthetic data and mocked interfaces, recording expected and actual results, defects and limitations. | Synthetic validation is reproducible and is not represented as live integration, production readiness or business uplift. |
| PL-06 | India generation shall start only after Japan reviewers accept the exact Japan platform-validation evidence and all blocking defects are closed. | The gate records the candidate, baseline, cases, versions, reviewers, results and decision. India discovery/design may proceed earlier with approval. |
| PL-07 | AIAE shall hand off one exact candidate package and open or update one unmerged `development`-to-`main` PR. | MetLife can verify the commit, manifest, hashes, evidence, limitations and draft downstream cases before deciding whether to integrate it. |

### 5. India lead-nurturing requirements

| ID | Requirement | Acceptance outcome |
|---|---|---|
| IN-01 | The POC shall receive PSF and BRV leads and preserve source, partner/campaign, `LEAD_ID`, identity, permission evidence and latest supplied priority band with source version/freshness. | Unknown sources or missing/conflicting required data are held with a reason; identities are never merged by AI guess. |
| IN-02 | The POC shall support three core journeys: PSF existing-customer nurture, BRV bank-referral nurture and dormant-lead revival. | Each eligible synthetic lead follows the approved journey; interest and advisor handoff operate as response paths within those journeys. |
| IN-03 | The POC shall recheck current permission, suppression, contact eligibility and exclusions before every proposed send or revival. | Unknown permission, opt-out, complaint, identity conflict or disqualifying state stops or holds contact and creates an attributable record. |
| IN-04 | The POC shall use the approved supplied P1/P2/Rest band and shall not train, recalibrate or rescore a lead. | Missing/stale band or an email open alone cannot qualify a lead. Only an approved band rule plus an approved strong signal may qualify. |
| IN-05 | The POC shall prepare only approved English/Hindi email content and apply approved cadence, touch limits, quiet hours, retry, hold and stop rules. | Unsupported claims, inferred advice, unapproved language or unresolved timing/content policy are blocked for human review. |
| IN-06 | The POC shall record approved clicks/replies and distinguish engagement from qualification. Ambiguous intent shall be routed for review. | Only a click or reply that meets the current approved qualification rule can trigger advisor review; an open remains engagement only. |
| IN-07 | The POC shall prepare a versioned lead brief, assign one advisor owner, record receipt/status and pause automated outreach while handoff is pending or accepted. | No duplicate ownership, conflicting contact or silent restart occurs; reassignment and return-to-nurture follow approved rules. |
| IN-08 | The POC shall maintain an immutable, time-stamped record of holds, approvals, messages, signals, handoffs, corrections and matched outcomes. | Every material action is attributable to a person or system version and can be reconciled without counting retries twice. |

---

## Page 3 — Controls, integrations and non-functional needs

### 6. Business controls

- **Human authority:** Named MetLife owners approve context, scope, rules, design, protected tests, business content and acceptance. Agents cannot self-approve or bypass a failed mandatory control.
- **Contact safety:** Current permission is required before every proposed send. Opt-out, complaint, suppression or unresolved identity/permission stops contact.
- **Content safety:** Only approved templates, facts, disclosures and languages may be used. No insurance advice, unsupported claim or autonomous sales decision is permitted.
- **Regional isolation:** Data, prompts containing market information, project memory, indexes, logs, telemetry and backups remain in the approved region. Credentials stay in MetLife-approved stores and outside prompts.
- **Data minimisation:** AI agents and tools receive only fields required for the approved task and purpose. Retention and deletion follow named Data, Privacy and Security owner decisions.
- **Idempotency and recovery:** Retries, restarts and partial failures must not create duplicate contact, handoff or outcome records. Saved checkpoints and evidence must survive recoverable failure.
- **Auditability:** Every gate records artifact/version, approver or deputy, date, evidence, outcome and conditions. A material scope or version change invalidates affected approvals and tests.

### 7. Integration requirements

The POC shall represent approved contracts for lead intake, consent/suppression, supplied priority bands, email events and advisor operations. A future live outcome feed requires separate approval. For each interface, India IT and Data owners shall confirm the system owner, schema, identifiers, purpose, security method, frequency/freshness, receipt, retry, reconciliation, failure handling and test approach. AIAE development uses synthetic fixtures and mocks; MetLife proves real interfaces in SIT/UAT. Where an approved API is unavailable, an approved batch or manual exchange may be used without implying live integration.

### 8. Non-functional and measurement requirements

| Area | Requirement / evidence |
|---|---|
| Safety and security | All mandatory permission, isolation, secret, approval and branch-protection denial cases pass; zero unauthorized sends occur in the mandatory test set. |
| Functional quality | All approved mandatory cases pass on the exact candidate with no open critical/high defect or unexplained requirement gap. |
| Access and usability | Roles, revocation, wrong-project denial, supported browsers, keyboard operation and English/Hindi journeys are tested. |
| Capacity and recovery | India IT/QA approve peak load, concurrency, batch/burst, error/queue limits, recovery time and permitted data loss before performance or recovery claims are made. |
| Cost and execution | Agent time, queue time, retries, token/tool use, human wait and development-resource lifetime are measured separately against approved limits. |
| Business measures | Permission safety, journey correctness, reachable leads, delivery/engagement, qualified handoff, advisor response and verified business outcome use approved formulas, sources, cohorts and windows. |

No conversion improvement, accepted capacity or production-readiness claim may be made from prototype or synthetic evidence. A later outcome study requires a separately approved baseline/control, attribution rule, observation window and safety limits.

### 9. Explicit exclusions

New WhatsApp, SMS, khUshi, voice, LINE, chatbot or open-ended assistant channels; new lead groups, products or markets; predictive-model training or rescoring; premium, eligibility, underwriting, claims, recommendation or advice decisions; transfer of Japan customer data/rules/content into India; autonomous AIAE changes; enterprise infrastructure provisioning; live-system discovery; `main` merge; production deployment; and live outcome monitoring are out of scope.

---

## Page 4 — Delivery, acceptance and decisions

### 10. Delivery and acceptance flow

MetLife enablement—governance, access, repositories, tools and environments—starts as early as the required information is available and runs in parallel. A missing enabler pauses only the activity that needs it; a submitted ticket is not proof of working access.

1. **Define:** Register permitted sources; accept context; approve the POC BRD, traceable requirements and locked draft test specification.
2. **Design:** Approve the synthetic data package, mock contracts, architecture, guardrails, build plan, dependencies, cost and limits.
3. **Generate and prove:** Build on feature branches, merge passing task PRs into `development`, validate the exact candidate and demonstrate scenarios and limitations.
4. **Hand off:** Deliver the exact package and one open, unmerged `development`-to-`main` PR with knowledge transfer.
5. **MetLife validate:** MetLife completes governance and provisioning, reviews/integrates the candidate, and leads SIT, QA and business UAT. Authoritative results remain in MetLife systems; AIAE may hold status/evidence references and receives a structured record when an applicable POC correction is required.
6. **Accept or correct:** Final POC acceptance occurs only after all applicable mandatory UAT cases pass. A MetLife-recorded POC defect returns to AIAE for a versioned repair, updated PR and MetLife retest.

### 11. Required deliverables

- Accepted context package, approved BRD, requirement baseline, decision log and end-to-end traceability.
- Synthetic data/mapping package, architecture, interface contracts, security/guardrail design and build plan.
- India POC source, configuration, approved content templates, automated tests and development evidence.
- Locked draft SIT/QA/UAT cases, defect/correction history, candidate manifest, hashes, limitations and risks.
- Open handoff PR, setup/deployment templates, runbooks, support notes, release notes and knowledge-transfer material.

### 12. Approval responsibilities

| Decision | Accountable approval |
|---|---|
| Business context, scope and requirements | Business/Product Owner with the Technical Lead; Data/Compliance/Sales owners approve their domain rules. |
| Japan platform-validation gate | Japan Business, Product, Data, Technical, native-language and QA reviewers. |
| Architecture, security and build readiness | Solution Architecture, Security/Privacy, Platform/AI Technical Leads, Engineering and Budget owners. |
| India content, contact and handoff policy | PMLI Business, Compliance, Data, Campaign and Sales Operations owners. |
| Candidate handoff readiness | Business/Product Owner and AIAE Technical Reviewer. |
| Integration, SIT, QA, UAT and final POC acceptance | MetLife Engineering, QA/UAT Lead and Business/Product Owner. Production release remains a separate Release/Operations decision. |

### 13. Decisions required before affected implementation or testing

PMLI shall approve: PSF/BRV and dormant eligibility; identity/deduplication keys; permission source, purpose, expiry and withdrawal; eligible priority bands and freshness; qualifying click/reply definitions; English/Hindi templates and disclosures; cadence, quiet hours, shared caps and revival interval; whether draft/revival human gates are required; advisor assignment, receipt target, reassignment and return-to-nurture; interface contracts; KPI formulas/baselines/targets; peak capacity; and recovery objectives. A missing decision blocks only the dependent behavior and remains visibly on hold.

### 14. Planning baseline and completion criteria

The readiness-based planning targets are: Japan POC build from **7 December 2026**, AIAE pilot-validation decision by **21 December 2026**, India build-readiness review on **4 January 2027**, and India candidate-handoff decision on **11–12 February 2027**. Elapsed or dependency-blocked dates must be formally marked complete, delayed or replanned with evidence.

The pilot is complete when the Japan gate is recorded; the India candidate satisfies all approved mandatory synthetic cases; controls and negative cases pass; the complete versioned package and unmerged PR are received; MetLife completes applicable SIT/QA/UAT; and the authorized MetLife owners record final POC acceptance or a documented close decision. Any accepted limitation must be non-blocking, documented and linked to the exact candidate. Production use is not implied.

