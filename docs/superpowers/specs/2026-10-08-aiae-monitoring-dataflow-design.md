# AIAE Monitoring Dataflow Design

## Purpose

Create a compact, presentation-ready monitoring and continuous-improvement flow for the AIAE regional pilot. A signed-in user can connect any project they are authorized to monitor, establish approved telemetry, detect operational or business issues, and take an evidence-backed improvement through approval, testing, release, measurement, and closure.

The artifact must explain the complete user flow and data flow without placing all detail on the canvas. The graph shows small connected steps; selecting a step opens a modal with the full operational contract.

This work also strengthens the existing delivery flow so that the same guardrails are defined, approved, tested, enforced, monitored, and revalidated before an application reaches production.

## Deliverables

1. Create `02_aiae_monitoring_dataflow.html` as a standalone responsive HTML application.
2. Extend `01_aiae_delivery_dataflow.html` with explicit guardrail fields, checkpoints, decision routes, and runtime handoff to monitoring.
3. Add structural and browser-level tests for both artifacts.
4. Serve the files from the existing local MetLife prototype server for review.

## Chosen Approach

Use `01_aiae_delivery_dataflow.html` as the direct visual and interaction reference for `02_aiae_monitoring_dataflow.html`: the same compact connected graph, phase navigation, All and Focus views, collapsible phases, shareable step links, and one reusable details dialog. The monitoring file remains independently usable and contains its own monitoring-specific data model and routes.

This is preferred to separate technical and business diagrams because a single lifecycle makes ownership and handoffs visible without duplicating sign-in, access, approval, change, release, and measurement steps. Technical incident handling and business improvement remain explicit branches inside the same graph.

## Experience Principles

- Keep the default canvas compact and scannable.
- Put descriptions, fields, systems, approvals, evidence, and routing detail inside the step modal.
- Show every meaningful user action, automated action, approval, decision, failure route, and recovery route.
- Use short operational labels rather than explanatory paragraphs on the canvas.
- Do not ask generic discovery questions. The conversational step asks only for information missing from an evidence-backed proposal.
- Keep workspace and regional instance automatic after sign-in.
- Let the user choose any project allowed by regional role-based access.
- Treat monitoring as continuous. Signing out ends the user session, not the monitoring service.

## Monitoring Lifecycle

### 01. Sign In and Authorize

Authenticate through regional SSO, establish the session, derive the regional instance, resolve roles, load authorized projects, and open the monitoring workspace. If the role does not include monitoring access, create an access request and resume after approval.

### 02. Connect Project

Select an authorized project, verify it has a released or in-use version, load owners and operational context, check for an existing monitoring connection, and either resume it or request a new connection. The connection record links the project, live release, owners, requirements, runbooks, and regional instance.

Projects that are not yet in use route back to delivery readiness rather than enabling live telemetry.

### 03. Define Monitoring Contract

Select technical monitoring, business performance monitoring, or both. Register signal sources, approved fields, purpose, read scope, metrics, dimensions, baseline window, comparison window, targets, warning and breach thresholds, SLOs, incident severity rules, alert owners, retention, redaction, and review frequency.

The Data Owner approves signal use. The Business Owner approves business KPIs and improvement authority. The Operations Owner approves technical thresholds and incident routing. Security or Privacy approval is required where classification or policy demands it.

### 04. Provision and Validate Telemetry

Raise read-only provisioning requests for application database views, APIs, logs, agent audit results, journey outcomes, and approved external telemetry. Owners approve the exact source and scope. Configure collectors and queries using secret references rather than exposed credentials.

Run approved sample events before live collection. Validate schema, timestamps, time zone, freshness, completeness, duplicate handling, redaction, regional residency, consent fields, and failure behavior. Invalid telemetry loops back to connection repair. Live collection starts only after telemetry approval.

### 05. Establish Baseline

Collect an initial approved window, perform quality checks, calculate technical and business baselines, segment by version and approved dimensions, verify sample size and confidence, and obtain baseline approval. The baseline is versioned and immutable after approval; later comparisons create new versions.

### 06. Observe Operations

Scheduled and event-triggered checks collect only permitted signals. Technical monitoring evaluates availability, latency, errors, failed calls, retries, duplicates, queue delays, workflow failures, integration health, agent tool failures, and guardrail events.

Business monitoring evaluates lead capture, consent eligibility, engagement, qualification, handoff completion, response time, opt-out, stuck leads, and agreed outcome measures. Results are compared with targets and the approved baseline, then classified as normal, watch, breach, or inconclusive.

### 07. Enforce Guardrails

Evaluate every monitored run against the blueprint's G01-G19 controls and application-specific consent, contact, data-retention, and escalation rules. Monitoring must make the active policy version, enforcement point, result, and evidence visible. A guardrail pass returns to observation. A warning creates a watch finding. A breach stops the affected automation when policy requires, records evidence, notifies the accountable owner, and routes to incident handling.

Monitoring agents can read approved signals, explain evidence and uncertainty, suggest a reproduction test, and propose an improvement. They cannot restart services, change capacity, grant access, modify policy or business rules, combine regional data, apply repairs, merge code, or release changes.

### 08. Handle Incidents

Create an incident for urgent technical failures, customer-impacting guardrail breaches, or unsafe agent behavior. Notify the Operations Owner, protect customers, stop only the affected automation where possible, preserve redacted evidence, investigate root cause, and select containment, recovery, or rollback.

Authorized operators execute approved actions. Recovery validation checks service health, data integrity, consent state, completed actions, and guardrails. If an agent caused the incident, repeat testing and obtain reapproval before resuming it. Complete the post-incident review and return to observation.

### 09. Create Improvement Proposal

Route non-urgent findings to the project improvement backlog. Group repeated symptoms, classify the finding as technical or business, validate evidence and sample quality, link the affected requirement, rule, component, journey, and live version, and calculate confidence and expected effect.

AIAE generates a hypothesis and bounded change scope. It asks the user conversationally only for missing facts that block a decision. The proposal modal shows evidence, sample, confidence, expected effect, risk, affected guardrails, approvers, and compliance notes. The accountable owner can approve, defer, or decline. Every decision remains auditable.

### 10. Build, Test, and Release Improvement

An approved proposal creates a managed change against the current version. Reuse the delivery controls for design and plan approval, sandbox provisioning, build, current-versus-proposed comparison on identical samples, regression tests, security checks, guardrail tests, UAT, technical sign-off, business sign-off, pull-request approval, and release approval.

Deploy through an authorized pipeline, run live health and guardrail checks, and retain the previous version for rollback. Failed tests return to the build step. Failed live checks route to rollback and recovery.

### 11. Measure and Close the Loop

Observe the stabilization window and compare the released version with both the original baseline and the immediately previous version. Verify the expected technical or business effect and confirm no regression in consent, guardrails, security, regional separation, or customer outcomes.

Classify the result as achieved, inconclusive, or worse. Achieved results are accepted and can establish a new approved baseline. Inconclusive results extend the observation window without claiming success. Worse results trigger rollback or a new proposal. Save the report, decision, evidence, audit history, next review date, and return the project to continuous monitoring.

### 12. Sign Out

End the interactive session, preserve the current view and authorized work state, and leave scheduled monitoring active. A later sign-in can resume the same project connection and open findings.

## Graph Routes

The graph must visibly represent these non-linear routes:

- access allowed or access request;
- released project or return to delivery;
- existing connection or new connection;
- telemetry valid or repair required;
- baseline sufficient or extend collection;
- normal, watch, breach, or inconclusive observation;
- urgent incident or non-urgent improvement backlog;
- proposal approved, deferred, or declined;
- tests passed or returned to build;
- live release healthy or rollback;
- outcome achieved, inconclusive, or worse;
- return to continuous observation after every resolved branch.

## Step Modal Contract

Every step modal must include:

- phase, step number, title, actor, and processor;
- action description;
- source and destination systems;
- input and output summaries;
- field-level table with name, description, validation, required state, direction, and data route;
- approval or guardrail note where applicable;
- all valid next routes;
- previous and next navigation;
- direct-link URL state.

The dialog must close by close control, Escape, and backdrop interaction. Keyboard focus remains trapped while open and returns to the launching step after close.

## Data Domains

### Identity and Access

`auth_request_id`, `user_id`, `session_id`, `region`, `regional_instance_id`, `user_roles`, `project_access_status`, `access_request_id`.

### Project Connection

`project_id`, `system_id`, `project_name`, `release_id`, `live_version`, `monitoring_connection_id`, `connection_status`, `project_owner`, `operations_owner`, `business_owner`, `data_owner`, `runbook_id`.

### Monitoring Contract

`monitoring_contract_id`, `contract_version`, `monitoring_mode`, `signal_source_id`, `signal_type`, `signal_owner`, `approved_fields`, `requested_use`, `approved_use`, `read_scope`, `retention_rule`, `redaction_rule`, `timezone`, `metric_id`, `metric_name`, `metric_description`, `metric_type`, `unit`, `dimension`, `baseline_window`, `comparison_window`, `target`, `warning_threshold`, `breach_threshold`, `slo_id`, `severity_rule`, `alert_owner`, `notification_route`, `review_frequency`.

### Telemetry and Quality

`collector_id`, `query_id`, `telemetry_schema_version`, `event_timestamp`, `ingested_at`, `freshness_seconds`, `completeness_rate`, `duplicate_rate`, `sample_event_id`, `validation_run_id`, `evidence_link`.

### Guardrails

`guardrail_policy_id`, `guardrail_version`, `guardrail_type`, `rule_expression`, `enforcement_point`, `allowed_action`, `blocked_action`, `consent_status`, `contact_window_status`, `regional_boundary_status`, `pii_redaction_status`, `agent_action_status`, `confidence_threshold`, `guardrail_result`, `breach_id`, `breach_severity`, `containment_required`.

### Technical Performance

`uptime_rate`, `p50_latency`, `p95_latency`, `error_rate`, `failure_count`, `retry_count`, `duplicate_count`, `queue_delay`, `integration_status`, `tool_failure_count`.

### Business Performance

`lead_count`, `consent_rate`, `contact_eligible_count`, `engagement_rate`, `qualification_rate`, `handoff_count`, `handoff_rate`, `median_response_time`, `opt_out_rate`, `stuck_lead_count`, `outcome_value`.

### Findings and Incidents

`finding_id`, `finding_type`, `finding_status`, `observed_value`, `expected_value`, `variance`, `sample_size`, `confidence_level`, `affected_version`, `affected_requirement`, `incident_id`, `incident_severity`, `root_cause`, `containment_action`, `recovery_status`.

### Improvements and Outcomes

`suggestion_id`, `hypothesis`, `expected_effect`, `risk_level`, `scope_version`, `change_id`, `base_version`, `proposed_version`, `branch_name`, `commit_sha`, `test_run_id`, `image_digest`, `measurement_window`, `outcome_status`, `measured_effect`, `baseline_version`, `new_baseline_version`, `next_review_date`, `report_id`, `audit_event_id`.

### Approval Envelope

Every human approval records `approval_id`, `approver_role`, `approver_name`, `approved_version`, `decision`, `timestamp`, `evidence_link`, and `next_review_date`.

## Delivery Flow Guardrail Additions

The existing delivery flow must be extended without changing its overall interaction model.

1. Define project guardrail requirements while confirming scope and requirements.
2. Apply all blueprint guardrails G01-G19. Project rules may add restrictions but cannot weaken platform rules.
3. Record application rules for consent, opt-out, channel eligibility, contact windows, data minimization, retention, confidence, and business escalation.
4. Require accountable owner approval of the exact platform-policy and project-policy versions.
5. Include guardrails in intake, context creation, design, threat and privacy review, implementation, automated tests, evaluation, UAT, release approval, smoke checks, rollback validation, and monitoring handoff.
6. Block affected work when a required guardrail is missing, conflicting, unapproved, untested, stale, or failing.
7. Include approved policy versions and enforcement results in test evidence, the release manifest, action history, and monitoring handoff.
8. Route production guardrail warnings and breaches into the monitoring lifecycle.

## Blueprint Guardrail Contract

Both HTML files must represent the following controls from Appendix B of the blueprint. Each control appears either as a visible graph checkpoint or in the relevant step modal with its enforcement location and failure route.

### Inputs, Data, and Access

- **G01 Input check:** validate file type, size, readability, and required information at the API and intake boundary.
- **G02 Unsafe instruction check:** treat documents and tool responses as untrusted information, detect attempts to override instructions, and apply the check during intake, saved-context use, and tool replies.
- **G03 Sensitive data protection:** remove or block secrets and restricted data in MetIQ, uploaded files, logs, and AI traces; send data only to approved destinations.
- **G04 Region and project separation:** keep data inside its approved region and project, and remove access when permission ends.
- **G05 Source check:** link facts and rules to approved sources and mark unsupported details as questions or assumptions.
- **G06 Agent access check:** give every agent only the tools and data required for its current task; supporting agents cannot extend permission.
- **G07 Tool action check:** revalidate the action, settings, and destination on every tool call and retry.

### Approvals, Scope, and Code

- **G08 Human approval check:** wait for the required authorized human decision on the current version at every approval point.
- **G09 Scope and version check:** verify plan and setting versions, pause affected work when scope changes, and prevent older work from replacing newer results.
- **G10 Design check:** verify architecture, schema, and technology choices against approved standards.
- **G11 Output check:** require all expected fields, results, and files before handoff between agents or stages.
- **G12 Code and package check:** require code, security, dependency, package, and image checks; AI review cannot waive checks or weaken tests.
- **G13 Protected main branch:** keep work on a feature branch and require passing checks plus human approval before merge.

### Execution, Evidence, and Monitoring

- **G14 Sandbox separation:** isolate previews, builds, tests, and UAT from the platform and from one another.
- **G15 Infrastructure access check:** allow agents to prepare and validate Terraform templates only; separate permission is needed to read cloud details, and authorized administrators apply or destroy infrastructure.
- **G16 Time and cost limits:** cap runtime, retries, model use, and resources; repeated failures escalate to a person.
- **G17 Test evidence check:** link evidence to the exact code and image, save it before cleanup, and block UAT when evidence is missing or cleanup fails.
- **G18 Action history:** immutably record actors, actions, decisions, approvals, versions, and results; stop an affected action when audit recording fails.
- **G19 Improvement approval check:** keep monitoring findings as suggestions until the change is planned and approved.

### Policy Decisions and Rule Changes

- Scanners and validation tools check content and code; review agents assess quality. Neither grants access.
- Identity and approval records are the source of truth, never AI output.
- A Policy Owner proposes and tests a policy change, a separate reviewer approves it, and the Operations Owner activates it.
- Project policies cannot weaken platform policies.
- Missing or conflicting rules stop affected work.
- Every action records the policy version used.
- Evidence capture and cleanup still run after failed, cancelled, or timed-out tests; unresolved failures route to the Operations Owner.

## Visual Design

- Match the delivery artifact's restrained MetLife presentation style.
- Keep the canvas light, dense, and operational rather than promotional.
- Use a maximum card radius of 4px for graph nodes and 7px for the modal.
- Use actor accent colors consistently for user/system, AIAE, and approval steps.
- Add a guardrail status accent only where it clarifies an enforcement or breach route; do not turn the page into a fourth dominant color theme.
- Use stable grid dimensions so titles and states do not shift the layout.
- Preserve responsive 6, 4, 3, and 2-column behavior.
- Avoid nested cards, decorative illustrations, gradients, and explanatory feature copy.

## Error and Recovery Behavior

- Missing or unauthorized projects are not connectable and explain the owner or request route.
- Revoked source approval pauses only dependent collectors and records the impact.
- Collector failures preserve the last known good timestamp and raise a freshness finding.
- Invalid or incomplete data cannot produce a confident business conclusion.
- Duplicate events are detected before metric aggregation.
- Regional boundary or PII redaction failures are treated as guardrail breaches.
- Interrupted user work resumes from a saved project and step reference.
- Incident recovery preserves completed actions, approvals, and audit evidence.
- Monitoring continues independently of the browser session.

## Testing and Acceptance

Structural tests must verify phase coverage, required field dictionaries, approval envelopes, guardrail lifecycle steps, explicit decision branches, continuous-monitoring loops, direct links, Focus mode, and modal accessibility behavior.

Browser tests must verify desktop and mobile rendering, graph edge layout, phase navigation, modal open and close behavior, keyboard navigation, URL synchronization, branch navigation, and absence of overflow or overlapping text. Screenshots must be inspected at desktop and mobile widths.

Acceptance requires:

- the monitoring flow starts at sign-in and reaches continuous monitoring, improvement release, measurement, and sign-out;
- a user can select any authorized released project;
- technical, business, agent, and guardrail signals are represented;
- every approval and data movement is explicit;
- incident and improvement routes are distinct but reconnect to observation;
- the delivery flow defines and validates guardrails before monitoring receives the application;
- both files remain standalone and usable from localhost without a build step.

## Out of Scope

- Real authentication, database, telemetry, or deployment integrations.
- Persisting changes outside the browser URL state.
- Executing incident actions or production changes.
- Replacing the existing prototype application screens.
- Vendor-specific configuration beyond illustrative source and destination names.
