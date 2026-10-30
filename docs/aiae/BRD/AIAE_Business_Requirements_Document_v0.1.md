# AIAE Lead Management — Build Requirements

**Version:** 0.2 working draft · **Date:** 23 October 2026 · **Purpose:** Concise definition of the product to be built.

This document describes the required AIAE platform and the India Lead Management application. It focuses on product scope, workflow, controls, deliverables and completion criteria.

## Page 1 — Product and scope

### What we are building

**AIAE (AI-First Adaptive Engineering)** is a MetLife-owned engineering platform that turns approved business inputs into a versioned Lead Management solution. It supports requirement discovery, design, code preparation, testing, review evidence and controlled change. The application produced through AIAE operates independently from the engineering platform.

| Product component | Required purpose |
|---|---|
| AIAE engineering platform | Convert approved documents and business decisions into traceable requirements, designs, application code, tests and handover evidence. |
| India Lead Management application | Manage approved PSF existing-customer and BRV bank-referral leads from intake through permitted follow-up, human sales handoff and outcome capture. |
| MetLife delivery environment | Provide approved identities, repositories, environments, interfaces, deployment controls and operational ownership. |

:::flow Approved business inputs | Clarify and confirm requirements | Approve design and plan | Build and test candidate | MetLife accepts and releases

### Scope of the first build

- Create separate India and Japan workspaces so that data, rules, configurations, logs and approvals remain isolated by market.
- Use the original approved Japan Lead Management POC context and test cases as the reference for validating platform reuse. The build does not change or connect to a live Japan application.
- Build the India application for PSF and BRV leads using supplied source data and supplied P1, P2 or Rest priority bands. AIAE does not create or retrain the scoring model.
- Support approved English and Hindi customer content. The contact channel, cadence and templates shall be configurable and activated only after PMLI approval.
- Prepare customer follow-up and advisor handoff without making underwriting, eligibility, pricing or product-recommendation decisions.

### Product boundary

AIAE prepares versioned engineering outputs and evidence. MetLife retains approval of requirements, architecture, customer-contact rules, real interfaces, testing, deployment and production operation. AIAE shall not deploy or modify a live application without the required MetLife decision.

## Page 2 — India business workflow

### Lead lifecycle to be supported

:::flow PSF or BRV lead received | Validate identity and permission | Read supplied priority | Prepare permitted follow-up | Detect qualifying response | Human advisor handoff | Record verified outcome

| Stage | Required application behaviour |
|---|---|
| 1. Intake | Receive a PSF or BRV lead, retain its source and lead identifier, and reject or hold an unknown source. |
| 2. Validation | Check required identity, contact permission, suppression and duplicate indicators. Missing or conflicting information places the lead on hold for human resolution. |
| 3. Priority and journey | Read the latest supplied P1, P2 or Rest result, retain its source and freshness, and select an approved follow-up path without altering the supplied score. |
| 4. Customer follow-up | Prepare content from approved templates and product facts. Apply the approved channel, language, timing, frequency and human-review rules before contact. |
| 5. Qualification | Treat an approved click, interested reply, callback request or appointment request as a potential qualifying signal. An open or priority score alone does not qualify a lead. |
| 6. Handoff and outcome | Prepare a versioned advisor brief for a named sales owner, pause conflicting follow-up, and record advisor and policy/application outcomes separately from the handoff. |

### Required controls

- An opt-out, complaint, missing permission or unresolved identity conflict stops further customer contact.
- Customer content uses only approved facts and templates. Unsupported claims are blocked for review.
- When a named advisor accepts ownership under the approved coordination rule, digital follow-up pauses so the customer does not receive conflicting communication.
- A lead is counted as converted only when an approved application or policy outcome is matched to that lead.
- Every hold, approval, message, handoff, correction and outcome is time-stamped and attributable to a person or system action.

### Integration boundary

The application must support approved information exchanges with or through CRM, LMS/AMS, Oracle ODS, supplied scoring data, the approved customer-contact service, advisor operations and the approved outcome source. Each exchange requires an owner, data definition, security method, operating frequency, failure handling and reconciliation rule. Where an approved API is unavailable, the application shall use the approved manual or batch exchange until an API and test interface are provided.

## Page 3 — Platform capabilities and completion

### Required AIAE capabilities

| Capability | Required result |
|---|---|
| Discover and clarify | Ingest approved source material, identify gaps or conflicts, and retain unanswered questions for the responsible owner. |
| Maintain context | Keep versioned requirements, business rules, data mappings, decisions and acceptance criteria for each market and candidate. |
| Design and plan | Present the proposed workflow, application design, interfaces, dependencies and tests for human approval before build. |
| Build and review | Prepare candidate code and configuration in a controlled branch, run code and dependency checks, and record review findings. |
| Test and evidence | Run agreed tests in a temporary dev environment and bind results, defects and approvals to the exact candidate version. |
| Change and improve | Assess requested changes against affected requirements, components and tests. Monitoring may propose a change but cannot alter production automatically. |

### Deliverables

- AIAE platform source code, configuration, workflows and deployment materials.
- India Lead Management application source code and market configuration.
- Approved requirement, decision, design, data and interface records.
- Test cases, results, defect history and version-linked acceptance evidence.
- Runbooks, support procedures, release notes and knowledge-transfer material.

### Definition of done

| Area | Completion condition |
|---|---|
| Platform | An approved input package can be traced through clarification, design, candidate build, tests and handover evidence. |
| India workflow | Agreed PSF and BRV test scenarios pass from intake through consent controls, follow-up, qualification, advisor handoff and outcome recording. |
| Interfaces | Every required exchange works through an approved API, batch or manual method and passes reconciliation testing. |
| Controls | Negative cases prove that missing permission, suppression, identity conflict, unsupported content and duplicate actions are blocked. |
| Ownership | MetLife receives the source, configuration, documentation, evidence and operating material needed to maintain and extend the solution. |

### Decisions required before customer-contact testing

PMLI shall confirm the pilot population, contact channels, English/Hindi content, consent source, contact timing and frequency, exact qualification signals, advisor ownership, interface owners and UAT signatories. These decisions configure the application; they do not change the product boundary described above.

