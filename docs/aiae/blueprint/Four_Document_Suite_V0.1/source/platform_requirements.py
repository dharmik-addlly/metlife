"""Platform baseline supplied by the user, plus the generated-code change requirement."""
from html import escape

SOURCE = 'September SOW-finalisation requirements, as supplied by the user on 12 November 2026'
TODAY = 'Additional platform requirements supplied by the user on 12 November 2026'

# Each baseline item has one delivery status through product.scope_status.
GROUPS = [
 ('PRD-REGIONAL-PLATFORM', 'Regional platform foundation', [
  ('Reusable Regional AI Platform', 'Planned', 'Provide a reusable, extensible AI-first platform for multiple MetLife markets and business use cases. Separate common capabilities from market configuration and use-case rules. Prove reuse through lead management in this POC; other business use cases need their own agreed scope and acceptance criteria.', SOURCE),
  ('Foundation of Proven JP Lead Nurturing', 'Planned', 'Use the existing Japan Lead Nurturing solution as the foundation. Retain its proven capabilities, governance controls and agentic patterns through a traceable baseline of cleaned requirements, reference behaviours and agreed reusable assets. Record and review any departure; this foundation does not permit direct import of unrelated applications.', SOURCE),
  ('Market Portability & Flexibility', 'Planned', 'Stress-test the common platform against both Japan and India, varying workflows, data, technology and compliance requirements. Keep each market’s configuration and data separate. Demonstrate supported differences in the development sandbox and record unsupported differences, dependencies and required extensions; no live regional rollout is implied.', SOURCE),
 ]),
 ('PRD-CONTEXT-PACKAGE', 'Discovery and market reconfiguration', [
  ('Requirements Discovery', 'Planned', 'Capture each market’s requirements through structured interviews and questionnaires: workflows, products, channels, policies, data sources, connectors and operational constraints. Record owners, evidence, unresolved questions and a reviewed requirements baseline before planning. Reuse the detailed discovery and initial gap-analysis flow in this PRD.', SOURCE),
  ('Context Package & Solution Planning', 'Planned', 'Translate captured requirements into an editable, versioned context package containing proposed workflows, agents, rules, governance controls, integrations and an implementation plan. Link each proposed capability to its source requirement; expose assumptions, dependencies and unresolved decisions for MetLife review.', SOURCE),
  ('Market Localisation & Reconfiguration', 'Planned', 'Allow authorised users to export, edit and upload the context package. Validate its structure, market and baseline version, preview changes and identify conflicts before applying it. Use the revised package to update market configuration, workflows and capabilities, or generate new and revised solution agents. Preserve earlier versions and other markets’ configurations.', SOURCE),
 ]),
 ('PRD-PLATFORM-JOURNEYS', 'Human gates and lead-management journeys', [
  ('Configurable Human Gates', 'Planned', 'Configure, activate or deactivate human review, approval and escalation gates by workflow, decision and market, with named roles and routing. Record gate settings and changes. Optional gates may be disabled by authorised users; mandatory MetLife controls remain enforced. This provides workflow checkpoints, not the removed enterprise approval or ARB management module.', SOURCE),
  ('Expanded Lead Management Workflows', 'Planned', 'Extend the Japan foundation into end-to-end lead management with additional signal inputs, earlier decisioning, dynamic routing, revival prioritisation and broader workflow coverage. Support agent-led journeys and new and existing customers. Demonstrate with approved fixtures and supplied scores; the detailed feature statuses and exclusions continue to define each capability’s delivery scope.', SOURCE),
  ('Journey Orchestration', 'Planned', 'Select and adjust the appropriate customer journey as signals, needs and business objectives change. Apply market rules, consent, suppression, priorities and configured human gates; explain the selected journey and transitions. Exercise nurture, hold, revival and agent handoff using simulated events, without live customer contact.', SOURCE),
 ]),
 ('PRD-PLATFORM-CHANGE', 'Learning, governed change and traceability', [
  ('Continuous Learning', 'Planned', 'Use business outcomes, user interactions and workflow performance to propose improvements, prioritised by impact, effort and cost. For this POC, demonstrate that cycle through Japan-data simulation, not live market results. Human-approved changes improve the generated business solution; autonomous AIAE platform self-improvement remains excluded.', SOURCE),
  ('Governed Change & Deployment', 'Planned', 'Present proposed changes and frontend code differences across affected solution agents, workflows and files. Apply optional human review according to configured gates before controlled automated deployment through CI/CD. Run automated checks and record the exact candidate, gate decision, deployment result and rollback version. POC deployment is only to the controlled development sandbox.', SOURCE),
  ('Auditability & Transparency', 'Planned', 'Maintain traceability of platform decisions, workflow execution, approvals, configuration changes and deployments. Link the actor, time, market, project, requirement, input/output version, rationale and result. Provide reviewable run history and exportable handover records without secrets or unnecessary customer data. Formal enterprise audit-evidence administration remains in MetLife’s existing systems.', SOURCE),
 ]),
 ('PRD-PLATFORM-OPERATIONS', 'Deployment, ownership and knowledge transfer', [
  ('Operational Deployment & Validation', 'Planned', 'Deploy and validate the platform within MetLife-managed infrastructure, including India-hosted environments where required. In the POC, sandbox means the development environment: prove usability, maintainability and readiness for independent operation there. Confirm the host region, access, approved services and dependencies before deployment; production deployment and production monitoring are excluded.', SOURCE),
  ('Platform Ownership & Knowledge Transfer', 'Planned', 'Transfer platform and generated-solution source code, configurations, documentation, operating procedures and knowledge so MetLife can independently operate, modify, enhance and extend the platform. Provide repository and administration access, dependency and licence details, runbooks and practical knowledge-transfer sessions. Record receiving owners, package versions, exercises and unresolved dependencies.', SOURCE),
 ]),
 ('PRD-GENERATED-CODE', 'Updates to generated code', [
  ('Updates to generated code', 'New', 'AIAE will update and enhance the code it has produced, including minor changes. Use the selected existing generated solution and its version as the baseline, capture the changed requirement or business rule, and update affected code, configuration and tests. Preserve unrelated behaviour and prior versions; show the code difference and apply configured review gates before development-sandbox deployment.', TODAY),
 ]),
]

ACCEPTANCE = dict(zip([row[0] for _, _, rows in GROUPS for row in rows], [
 'Run Japan and India lead-management scenarios using a shared platform baseline and separate market packages; identify common assets and local extensions.',
 'Map the agreed Japan capabilities, controls and patterns to the generated solution and existing 58 UAT cases; record retained behaviour and approved differences.',
 'Agree Japan/India scenarios before testing. Vary workflow, data schema, approved technology/API contract and compliance rule; record passed, failed and untested checks for each market.',
 'Trace one market interview and questionnaire through reviewed answers, unresolved items and initial gaps into the requirements baseline.',
 'Export a package containing all six planning areas, edit it and verify requirement links, version identity and unresolved dependencies remain visible.',
 'Re-upload a changed market rule, review validation and differences, and generate a revised workflow or solution agent. Reject invalid or stale packages without overwriting the baseline.',
 'Run an optional gate enabled and disabled, trigger an escalation, and verify a mandatory gate cannot be bypassed by a market configuration change.',
 'Replay an added signal, an early decision, a route change and a revival-priority change; trace each to an agreed feature and expected outcome.',
 'Change a simulated signal and observe a justified journey transition; verify consent, suppression and mandatory gates still hold.',
 'Replay Japan fixtures before and after an approved change; compare business measures and regressions and show impact, effort and cost estimates with their assumptions.',
 'Review an added, edited and deleted file, then deploy the tested candidate through the sandbox pipeline with optional review enabled and disabled. Required gates and failed checks block deployment.',
 'Follow one requirement through its decision, workflow run, approval or configured bypass, configuration revision and sandbox deployment using linked records.',
 'A MetLife operator uses the agreed hosted development environment to run the interface, execute checks, inspect diagnostics and rehearse recovery; retain results and limits.',
 'A MetLife team builds and operates the package, modifies a business rule and produces a tested new candidate without vendor-only access or intervention.',
 'Change one market’s reminder interval in an existing generated application. Show the targeted diff, updated and regression checks, a new candidate version and the unchanged baseline and other market.',
]))

METADATA = {
 'version': '0.7',
 'baseline_source': SOURCE,
 'baseline_status': 'Previously planned',
 'baseline_requirements': [row[0] for _, _, rows in GROUPS[:-1] for row in rows],
 'additional_source': TODAY,
 'additional_status': 'New requirement',
 'additional_requirements': ['Simulated continuous improvement using Japan POC data', 'External-system integration through approved APIs', 'Updates to generated code'],
 'pages': [page_id for page_id, _, _ in GROUPS],
 'market_validation': 'Japan and India development-sandbox portability stress tests, with separately agreed scenarios; no live rollout or cross-region data sharing.',
 'api_boundary': 'Any MetLife-provided approved API, including scoring and propensity; supplied endpoint plus request/response and authentication contract; generated adapters tested against mocks only.',
 'learning_boundary': 'Japan-data simulation improves generated business solutions; proposals ranked by impact, effort and cost; no autonomous platform self-improvement.',
 'evidence': 'Requirements supplied by the user; no signed SOW, completed demonstration or sign-off is asserted.',
}


def pages(render_feature):
 result = []
 for page_id, title, rows in GROUPS:
  baseline = page_id != 'PRD-GENERATED-CODE'
  intro = ('September platform requirements supplied during SOW finalisation, as restated by the user. Previously planned records their origin; it does not claim demonstrated delivery or signed SOW acceptance.' if baseline else 'Additional platform requirement discussed today. Applies to AIAE-generated solutions, including small rule changes.')
  body = '<p class="prd-catalogue-note">' + escape(intro) + '</p>'
  body += '<div class="prd-additional-features">' + ''.join(render_feature(row) for row in rows) + '</div>'
  if page_id == 'PRD-PLATFORM-OPERATIONS':
   body += '<div class="prd-scope-note"><h2>Validation and ownership</h2><p>Agree the Japan and India stress-test cases, expected results, environment and evidence owners before demonstration. The existing 58-case Japan UAT pack remains intact; India portability checks are a separate validation set. Product sign-off and demonstration outcomes must be recorded, not inferred from these requirements.</p></div>'
  if not baseline:
   body += '<div class="prd-scope-note"><h2>Three explicit platform additions</h2><p><a href="#PRD-IMPROVEMENT">Continuous learning through Japan-data simulation</a>; <a href="#PRD-INTEGRATION">integration code for any MetLife-provided approved API, including scoring and propensity models</a>; and updates to existing AIAE-generated code, including minor changes.</p></div>'
   body += '<div class="prd-scope-note"><h2>Versioned change, not platform self-modification</h2><p>Maintain the link from the changed requirement and context package to affected files, checks and deployment. Detect conflicting edits or a stale baseline before applying changes. These workflows modify generated business applications and their solution agents; AIAE does not autonomously rewrite its own agents, services or guardrails. Unrelated existing applications still connect through approved APIs.</p></div>'
  result.append((page_id, title, body))
 return result
