# AIAE Lead Nurturing Pilot — Blueprint V0 Executive Summary

## What the blueprint intends

The blueprint defines a governed regional engineering platform—AIAE—that can turn approved business context into a reviewable lead-nurturing proof-of-concept (POC). It describes how AIAE gathers evidence, clarifies requirements, designs a solution, generates and reviews code, runs controlled tests, and hands an exact candidate to MetLife for validation.

The immediate objective is to validate AIAE against the existing Japan POC. It is not an authorization to launch a Japan production system or to deploy a common application across markets. The Japan POC supplies a documented comparison baseline; the platform itself is intended to be reusable, while every regional installation and later market implementation remains separately approved and isolated.

## The central operating model

The blueprint separates three things that must not be confused:

1. **Regional AIAE platform** — the governed engineering capability that manages context, agents, tools, evidence, prompts, models and workflow.
2. **POC candidate** — the lead-nurturing application generated and tested for the approved validation scope.
3. **Market implementation** — any later live system, which requires its own business ownership, data approval, integration, security review, testing and release process.

AIAE develops and validates candidates in controlled development environments. MetLife retains authority over protected branches, enterprise integrations, SIT/QA/UAT, production credentials, release decisions and production operation. AIAE never independently deploys or operates production.

## Current scope and boundaries

The current POC includes:

- Approved document intake, clarification and traceable requirements.
- Solution, architecture, data, UX and test design.
- Task planning and impact analysis.
- Development of a POC application and mock interfaces on feature branches.
- Independent source, security, dependency, correctness, infrastructure and image review.
- Synthetic or approved sample-data testing in an isolated development environment.
- Evidence packaging, knowledge transfer and an open pull request for MetLife review.
- Comparison with the approved Japan reference and a recorded human validation decision.

The current POC excludes:

- Customer or production data unless separately authorized.
- Direct production, QA or privileged-environment access by AIAE.
- Autonomous main-branch merge, release or deployment.
- Assumed live CRM, database, Adobe Analytics or telemetry connectivity.
- Claims of conversion improvement, business uplift or successful live monitoring without approved outcome evidence.
- Automatic approval by an AI agent, evaluator or guardrail.

## Delivery lifecycle

The lifecycle is evidence-led and gated:

| Stage | Intended result | Human/control boundary |
|---|---|---|
| 00 — Intake | Permitted sources are registered with owner, provenance, region and access status. | Rejected, unreadable or unapproved material is excluded. |
| 01 — Understand | A source-linked Context Package records facts, gaps, conflicts and questions. | The Business Owner accepts context; conversation alone cannot approve scope. |
| 02 — Requirements | Approved context becomes a POC BRD, requirements and acceptance criteria. | Named reviewers approve scope, rules and exclusions. |
| 03 — Design | Architecture, UX, data, APIs, agents, prompts, guardrails, tests and recovery are specified. | Architecture, security, data and business decisions remain human-owned. |
| 04 — Plan | Work is divided into traceable tasks with dependencies, tests and owners. | The approved design and plan define what agents may change. |
| 05 — Build | Specialist agents implement scoped work on development branches. | No direct main-branch write; work outside the plan returns for review. |
| 06 — Review | Independent specialists review source, dependencies, security, correctness, IaC and images. | Missing or failed mandatory checks block progress. |
| 07 — Test | The exact candidate is run against approved cases and evidence is recorded. | A failed required case remains visible and cannot be waived by an agent. |
| 08 — Handoff | The versioned candidate, evidence, runbooks, configuration and PR are packaged. | MetLife decides whether the candidate is ready for formal validation. |
| 09 — MetLife validation | MetLife performs applicable integration, SIT/QA/UAT and acceptance work. | MetLife owns release and production decisions; AIAE resumes only for an approved correction. |

## Architecture and enterprise access

Each approved region receives a separate AIAE instance with its own runtime, identity, secrets, model route, state, logs, audit records and recovery path. A signed data-free software release may be reused, but data, credentials and operational state do not move between regions.

Microsoft Entra ID is the authoritative identity platform. Workload access uses short-lived or managed identities and approved functional access; secrets belong in Key Vault, not prompts, repositories, artifacts or logs.

APIM is the mandatory boundary when MetLife APIs require mediation. AIAE must not bypass APIM with a direct system call. Whether GitHub, JFrog, ticketing and other internal services are routed through APIM remains an explicit integration decision rather than an assumption.

DEV permits authenticated developers to initiate and supervise approved AIAE work. QA and PROD do not use permanent developer credentials. MetLife approval and CyberArk-controlled privileged execution govern higher environments. The design does not assume that AIAE can call CyberArk programmatically until MetLife approves a specific API or workflow.

## Agents, tools and models

The blueprint defines coordinated roles across discovery, requirements, design, planning, build, review, test, handoff, documentation, operations and business-performance analysis. Agents receive scoped inputs, allowed tools, access limits, required outputs and explicit controls. They operate through a Tool Broker and governed model routes rather than unrestricted system access.

Prompts, models, policies, tools and evaluation sets are versioned engineering artifacts. A model or prompt change becomes usable only after independent evaluation and the required approval. AIAE cannot modify or deploy its own platform without the normal controlled change process.

## Guardrails and evaluation

Generated lead-nurturing systems must enforce a baseline that includes consent and send permission, contact limits, approved content, minimum necessary data, human decisions, safe identity and handoff, idempotent retries, auditability and monitoring.

Appendix G specifies 317 proposed evaluator checks for six deterministic controls and agents 01–28. Evaluators fall into three classes:

- **Rule checks** validate schemas, permissions, allowed values and other deterministic conditions.
- **Execution checks** run tests, scans, simulations or reproducibility checks.
- **Judge checks** assess grounding, correctness, completeness, conflict handling and unsupported claims.

Every evaluator has an ID, trigger, verification method and failure action. Mandatory checks that have not run are treated as blocked—not passed. Evaluators can recommend repair or escalation but cannot approve scope, waive policy or replace a named human gate.

## Evidence, traceability and audit

Every material output must link back to approved context, requirement, task, code version, test and decision. The intended enterprise audit chain connects:

`AIAE run ID → task/change ID → initiating developer → AIAE or functional identity → APIM request ID → system action → approval ID → CyberArk session ID (when applicable)`

The blueprint requires this correlation but does not claim that every identifier or integration already exists. Missing, stale or inaccessible evidence produces an unknown or blocked result, never an assumed success.

## Monitoring and improvement

In the current POC, AIAE may demonstrate detection and proposal logic with development logs, test evidence and synthetic outcome sequences. Evidence-led improvement in a later market requires approved read-only access to the necessary telemetry or external systems—for example CRM, a database, an outcome API or Adobe Analytics.

If that access is not approved, AIAE cannot claim live observation, reliable outcome diagnosis, conversion uplift or continuous self-improvement. When evidence is available, AIAE may identify a pattern and propose a bounded change; impact review, testing, approval and release remain human-controlled.

## Deliverables and handoff

The handoff package includes the exact tested candidate, open PR, source and image review evidence, test results, interface contracts, configuration templates, dependency records, known limitations, runbooks and knowledge-transfer material. The receiving MetLife team verifies reproducibility and decides whether the package can enter its formal validation and release process.

## Decisions still required from MetLife

Six enterprise integration decisions remain open:

- **IAM-01:** dedicated AIAE managed identity, delegated developer identity or both.
- **IAM-02:** ownership and lifecycle of functional IDs.
- **API-01:** approved APIM/API inventory, scopes and DEV connectivity.
- **AUD-01:** attribution of a functional-ID action to the initiating developer.
- **PAM-01:** approved CyberArk API/workflow or documented manual process.
- **OPS-01:** QA/PROD approval, execution and evidence responsibilities.

These are dependencies to close with architecture, ownership and test evidence. They must not be silently converted into design assumptions.

## The blueprint in one sentence

AIAE is a reusable but regionally isolated engineering platform that can generate and validate a traceable lead-nurturing POC under strict identity, access, guardrail, evaluation and human-approval controls, while MetLife retains enterprise integration, formal testing, release and production authority.

> This summary is a reader aid. The full Blueprint V0 remains the authoritative source for detailed controls, evaluator definitions, evidence requirements and acceptance criteria.
