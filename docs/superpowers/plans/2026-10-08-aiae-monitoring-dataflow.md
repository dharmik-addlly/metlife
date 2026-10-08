# AIAE Monitoring Dataflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a standalone, compact AIAE monitoring and continuous-improvement graph and add the blueprint's G01-G19 guardrails to the existing delivery graph.

**Architecture:** Reuse the standalone HTML/CSS/JavaScript interaction architecture in `01_aiae_delivery_dataflow.html`: data-defined phases and fields render a connected graph and one accessible details dialog. Each file owns an identical G01-G19 catalog and attaches guardrail IDs to relevant steps; the monitoring file adds incident and improvement branches that loop back to continuous observation.

**Tech Stack:** HTML5, CSS, browser JavaScript, Node.js built-in test runner, headless Google Chrome through the Chrome DevTools Protocol.

**Spec:** `docs/superpowers/specs/2026-10-08-aiae-monitoring-dataflow-design.md`

## Global Constraints

- `02_aiae_monitoring_dataflow.html` must visually and behaviorally match `01_aiae_delivery_dataflow.html`.
- Both HTML files remain standalone and require no package installation or build step.
- Workspace and regional instance are automatic; monitoring lets the user choose any authorized released project.
- All 19 blueprint guardrails, G01-G19, must be named and mapped to enforcement points in both files.
- Project rules may add restrictions but cannot weaken platform guardrails.
- Monitoring agents are read-only advisors and cannot change infrastructure, policy, business rules, code, or releases.
- Findings remain suggestions until approved under G19.
- Every approval uses the complete approval envelope defined by the spec.
- The canvas stays compact; detailed fields, routes, approvals, evidence, and guardrails live in the modal.
- Preserve ASCII in source except where existing product names or symbols require otherwise.

## Review Focus

- Unauthorized or unreleased projects must route to access or delivery readiness, never live telemetry; structural route tests belong to Task 3.
- Revoked signal approval or stale telemetry must pause only dependent collection and raise an owned finding; structural route tests belong to Task 3.
- Missing, conflicting, or stale policy versions must stop affected work and must not be presented as a passing guardrail result; catalog and route tests belong to Tasks 2 and 3.
- Low sample size or incomplete data must produce an inconclusive outcome and an extended observation route, not an improvement claim; outcome tests belong to Task 3.
- A live guardrail breach or failed release check must preserve evidence and approvals while routing through containment and rollback; route and browser tests belong to Tasks 3 and 4.

---

### Task 1: Write the Cross-Flow Contract Tests

**Files:**
- Modify: `tests/test_delivery_dataflow.mjs`
- Create: `tests/test_monitoring_dataflow.mjs`
- Create: `tests/browser_monitoring_dataflow.mjs`

**Interfaces:**
- Consumes: the approved specification and existing delivery browser-test conventions.
- Produces: executable contracts for the delivery guardrail additions and the complete monitoring artifact.

- [ ] **Step 1: Add failing delivery guardrail catalog tests**

Extend `tests/test_delivery_dataflow.mjs` with tests that assert `guardrailCatalog` contains each unique ID G01-G19, requires `guardrailIds` on relevant step rows, renders a Guardrails section in the modal, includes platform and project policy versions, and routes failed release guardrails away from deployment.

- [ ] **Step 2: Add failing delivery lifecycle tests**

Assert explicit intake/data/access, approval/scope/code, and execution/evidence/monitoring checkpoints; require a monitoring handoff containing `guardrail_policy_version`, `project_policy_version`, `guardrail_result`, `evidence_link`, and `audit_event_id`.

- [ ] **Step 3: Create failing monitoring structural tests**

In `tests/test_monitoring_dataflow.mjs`, assert:

- exactly 12 named lifecycle phases from sign-in through session close;
- at least 85 small connected steps;
- project selection but no workspace-selection step;
- all required data-domain fields from the spec;
- G01-G19 exactly once in the catalog;
- technical, business, agent, and guardrail observation steps;
- complete approval envelopes;
- explicit access, eligibility, connection, telemetry, confidence, incident, proposal, test, release, rollback, and outcome branches;
- continuous-observation return routes and sign-out that does not stop monitoring;
- modal, Focus mode, collapsible phases, deep links, and keyboard-focus behavior.

- [ ] **Step 4: Create the monitoring browser test before the HTML exists**

Adapt the Chrome DevTools Protocol harness into `tests/browser_monitoring_dataflow.mjs`. It must serve `02_aiae_monitoring_dataflow.html`, test desktop and 1024/768/390/320 widths, open every modal, verify every non-entry node has an incoming graph edge, exercise Focus mode, open a deep-linked step, follow an incident branch, follow an approved improvement branch, check print visibility, and collect runtime exceptions.

- [ ] **Step 5: Run the new tests and verify RED**

Run:

```bash
node --test tests/test_delivery_dataflow.mjs tests/test_monitoring_dataflow.mjs
node tests/browser_monitoring_dataflow.mjs
```

Expected: structural tests fail because delivery guardrail metadata and `02_aiae_monitoring_dataflow.html` do not exist; browser QA fails because the monitoring document is missing.

- [ ] **Step 6: Commit the failing contracts**

```bash
git add tests/test_delivery_dataflow.mjs tests/test_monitoring_dataflow.mjs tests/browser_monitoring_dataflow.mjs
git commit -m "test: define monitoring and guardrail flow contracts"
```

### Task 2: Add Blueprint Guardrails to the Delivery Flow

**Files:**
- Modify: `01_aiae_delivery_dataflow.html`
- Test: `tests/test_delivery_dataflow.mjs`

**Interfaces:**
- Consumes: `guardrailCatalog` contract and G01-G19 requirements from Task 1.
- Produces: `guardrailCatalog: Record<string, GuardrailDefinition>`, per-step `guardrailIds: string[]`, modal guardrail rendering, guardrail checkpoint routes, and a monitoring handoff consumed conceptually by Task 3.

- [ ] **Step 1: Add the exact G01-G19 catalog**

Define `guardrailCatalog` with each ID, blueprint name, check, enforcement location, failure behavior, and owner. Add guardrail fields including `guardrail_policy_id`, `guardrail_policy_version`, `project_policy_version`, `guardrail_result`, `guardrail_evidence_id`, `audit_event_id`, `failure_route`, and `policy_owner`.

- [ ] **Step 2: Attach guardrails to existing delivery steps**

Extend the step tuple/parser with `guardrailIds`. Map G01-G07 to intake, sources, agents, and tool operations; G08-G13 to approvals, versions, design, handoffs, code, packages, and branches; and G14-G19 to sandboxes, infrastructure, limits, evidence, audit, and monitoring handoff.

- [ ] **Step 3: Add visible stop/go checkpoints**

Add compact checkpoint steps for intake protection, policy and scope validation, candidate guardrails, release guardrails, and monitoring handoff. Missing, conflicting, stale, or failing controls route back to the owning correction step or Operations Owner. Release cannot proceed after a failed guardrail decision.

- [ ] **Step 4: Render guardrails in the existing modal**

Add a Guardrails section showing ID, name, check, enforcement point, result expectation, owner, and failure route for the selected step. Keep the graph node dimensions and current modal navigation unchanged.

- [ ] **Step 5: Run delivery tests and verify GREEN**

Run:

```bash
node --test tests/test_delivery_dataflow.mjs
node tests/browser_delivery_dataflow.mjs
```

Expected: all delivery structural and browser tests pass, with the browser step-count assertion updated to the new exact count.

- [ ] **Step 6: Commit the delivery guardrails**

```bash
git add 01_aiae_delivery_dataflow.html tests/test_delivery_dataflow.mjs tests/browser_delivery_dataflow.mjs
git commit -m "feat: add blueprint guardrails to delivery flow"
```

### Task 3: Build the Standalone Monitoring and Improvement Graph

**Files:**
- Create: `02_aiae_monitoring_dataflow.html`
- Test: `tests/test_monitoring_dataflow.mjs`
- Test: `tests/browser_monitoring_dataflow.mjs`

**Interfaces:**
- Consumes: the visual/interaction model from `01_aiae_delivery_dataflow.html`, the G01-G19 catalog shape from Task 2, and Task 1 contracts.
- Produces: a standalone 12-phase monitoring flow with at least 85 connected steps, complete field metadata, explicit branches, and accessible modal interactions.

- [ ] **Step 1: Reproduce the approved visual shell**

Create the document shell, restrained MetLife styling, responsive graph grid, SVG edge layer, phase navigation, All/Focus segmented control, collapsible phase controls, footer, and details dialog. Change the title and intro to monitoring and continuous improvement.

- [ ] **Step 2: Define monitoring data groups and field dictionaries**

Create groups for identity/access, project connection, monitoring contract, telemetry quality, guardrails, technical performance, business performance, agent results, findings/incidents, improvements/releases, outcomes, and approvals. Every field must include description, validation, required state, source, destination, owner, regional/privacy treatment, and approval requirement where relevant.

- [ ] **Step 3: Define the 12 lifecycle phases**

Use these exact phase titles:

1. Sign in & authorize
2. Connect a project
3. Define monitoring contract
4. Provision telemetry
5. Establish baseline
6. Observe operations
7. Evaluate guardrails
8. Handle incidents
9. Propose improvement
10. Build, test & release
11. Measure & close loop
12. Save & sign out

Split each phase into small actor-owned steps. Include user, system, AIAE, and approval actions and keep the total at or above 85.

- [ ] **Step 4: Implement the complete route graph**

Add explicit routes for access allowed/requested; released/not-ready project; existing/new connection; valid/invalid telemetry; sufficient/insufficient baseline; normal/watch/breach/inconclusive findings; incident containment/recovery/escalation; proposal approved/deferred/declined; test pass/fail; release healthy/rollback; and outcome achieved/inconclusive/worse. All resolved operational branches return to continuous observation.

- [ ] **Step 5: Apply G01-G19 and policy-change controls**

Add the exact catalog and per-step IDs. Guardrail evaluation must show policy resolution, regional/project separation, sensitive-data protection, source integrity, agent/tool access, action and retry validation, current approval/scope/version, immutable action history, and G19 suggestion-only behavior. Add Policy Owner proposal/test, independent reviewer approval, and Operations Owner activation steps for policy changes.

- [ ] **Step 6: Implement incident and improvement boundaries**

Route urgent customer-impacting, unsafe-agent, and guardrail-breach events to the Operations Owner and containment flow. Route non-urgent findings to an evidence-backed proposal. Keep Technical Monitoring and Business Performance agents read-only and preserve uncertainty or inconclusive status when evidence is insufficient.

- [ ] **Step 7: Render field and guardrail details in the modal**

Reuse the delivery modal contract and add a concise Guardrails section. Ensure previous/next controls, route links, direct URL state, focus trap, Escape/backdrop close, and focus restoration work for every step.

- [ ] **Step 8: Run monitoring structural tests and verify GREEN**

Run:

```bash
node --test tests/test_monitoring_dataflow.mjs
```

Expected: all monitoring structure, field, catalog, approval, and routing tests pass.

- [ ] **Step 9: Commit the monitoring artifact**

```bash
git add 02_aiae_monitoring_dataflow.html tests/test_monitoring_dataflow.mjs
git commit -m "feat: add AIAE monitoring improvement flow"
```

### Task 4: Browser QA, Visual Review, and Localhost Handoff

**Files:**
- Modify if needed: `01_aiae_delivery_dataflow.html`
- Modify if needed: `02_aiae_monitoring_dataflow.html`
- Modify if needed: `tests/browser_delivery_dataflow.mjs`
- Modify if needed: `tests/browser_monitoring_dataflow.mjs`

**Interfaces:**
- Consumes: completed delivery and monitoring artifacts.
- Produces: verified responsive behavior, screenshots, clean runtime output, and review URLs.

- [ ] **Step 1: Run both structural suites together**

Run:

```bash
node --test tests/test_delivery_dataflow.mjs tests/test_monitoring_dataflow.mjs
```

Expected: zero failures.

- [ ] **Step 2: Run both browser suites**

Run:

```bash
node tests/browser_delivery_dataflow.mjs
node tests/browser_monitoring_dataflow.mjs
```

Expected: zero runtime exceptions, no horizontal page overflow, no clipped graph titles, every modal opens, graph coverage is complete, Focus/deep links/branches work, and print reveals all phases.

- [ ] **Step 3: Capture desktop and mobile screenshots**

Use headless Chrome at 1440x1000 and 390x844 for both files. Save temporary screenshots outside the repository and inspect them for graph framing, edge crossings, clipped labels, modal overflow, overlapping controls, and color balance.

- [ ] **Step 4: Correct visual or behavioral defects and rerun full verification**

Apply only scoped fixes, then rerun all four commands from Steps 1 and 2. Do not report completion from a partial run.

- [ ] **Step 5: Start or reuse the local static server**

Serve `/Users/sahilsingh/Desktop/metlife` on an available localhost port and verify both URLs return HTTP 200:

```text
/01_aiae_delivery_dataflow.html
/02_aiae_monitoring_dataflow.html
```

- [ ] **Step 6: Commit final QA adjustments**

```bash
git add 01_aiae_delivery_dataflow.html 02_aiae_monitoring_dataflow.html tests/
git commit -m "test: verify AIAE dataflow experiences"
```
