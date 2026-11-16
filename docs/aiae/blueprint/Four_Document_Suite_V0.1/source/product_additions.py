"""Product requirements added by the document owner on 12 November 2026."""
from html import escape

SOURCE = 'User-requested PRD additions, 12 November 2026'
GROUPS = [
 ('PRD-DISCOVERY', 'Discovery and market assessment', [
  ('Requirements discovery and interview flow', 'New', 'Guide business users through a structured interview: identify the market and stakeholders, capture workflows, products, channels, policies, data sources, connectors and operational constraints across the traffic-to-sale journey. Show unanswered questions and conflicting answers; let reviewers correct the summary before it becomes a versioned requirements baseline. This is an internal requirements workflow, not a customer-facing chatbot.', SOURCE),
  ('Market questionnaire support', 'New', 'Provide a reusable questionnaire covering channels, customers, process steps, data, existing systems, human decisions and performance measures. Allow market-specific questions, answer owners, supporting documents, dates and draft responses. Mark unknown or not-applicable answers explicitly and retain questionnaire versions.', SOURCE),
  ('Initial market gap analysis', 'New', 'Before build, compare market responses and evidence with the regional business baseline. Separate confirmed practice, assumptions, missing information and gaps. Record each gap’s business impact, priority, owner and proposed treatment: common requirement, local configuration, material exception or not ready. Obtain business review before creating build requirements.', SOURCE),
 ]),
 ('PRD-WORKSPACE', 'Workspace, code review and markets', [
  ('Multiple projects, workflows and versions', 'New', 'Support multiple named projects in a workspace and multiple discovery, generation and change workflows within each project. Show the selected project, market, workflow and version throughout. Retain separate requirements, designs, code candidates and results; reopening a workflow must restore its own saved state without overwriting another project.', SOURCE),
  ('Frontend code-difference view', 'New', 'Provide a frontend view that compares a selected baseline and generated candidate version. List added, changed and deleted files and show line-level additions and removals. Link the comparison to its requirement and workflow. Let the reviewer accept or reject the candidate; a comparison alone must not merge, release or deploy code.', SOURCE),
  ('Multiple-market project use', 'New', 'Keep each market’s questionnaire, gap assessment, configuration, permissions and acceptance criteria identifiable in its own project. Reuse approved templates and common requirements while preserving local differences. Stress-test the common platform against Japan and India using locally confirmed scenarios; separate configurations and data. This does not approve live rollout or cross-region sharing.', SOURCE),
 ]),
 ('PRD-HANDOVER', 'Independent MetLife operation', [
  ('Handover for independent MetLife operation', 'New', 'Hand over both the AIAE platform and each generated POC with versioned source, build and deployment instructions, dependency versions and licences, database migrations, configuration templates, test fixtures, results, known limits and operating runbooks. Transfer the necessary repository and administration access to named MetLife owners without embedding credentials. Routine operation must not depend on Addlly-hosted services or vendor-only access.', SOURCE),
 ]),
 ('PRD-IMPROVEMENT', 'Japan POC business-process improvement', [
  ('Simulated continuous improvement using Japan POC data', 'New', 'After review and handover, authorised MetLife users upload approved, versioned Japan business and technical result packs tied to the reviewed candidate and fixtures. AIAE validates source, schema, versions and completeness; missing evidence is flagged. It compares results with expected outcomes and returns ranked recommendations for the generated lead-management workflow or code, with evidence, rationale, impact, effort, cost and uncertainty. MetLife accepts or rejects each recommendation. Only approved changes update generated code, show a diff and replay the same fixtures. No live results or autonomous platform self-improvement.', SOURCE),
 ]),
 ('PRD-INTEGRATION', 'Approved APIs and integration code', [
  ('External-system integration through approved APIs', 'New', 'Support integration with any API provided and approved by MetLife, including CRM, lead-scoring and propensity models, databases exposed through APIs, and other services. MetLife supplies the endpoint; capture its method, request/response formats, authentication, field mappings and errors. Generate and test the adapter against mocks in the POC. Record missing contract details as dependencies; MetLife controls later live activation.', SOURCE),
  ('Generated integration code without live POC connections', 'New', 'Generate API client or adapter code, request and response validation, configuration placeholders, contract tests and setup guidance from the approved API contract. Test success, invalid data, denied access, timeouts and error responses against mocks. Package the generated integration code with its limitations; do not use live POC connections, production credentials or direct external database access.', SOURCE),
 ]),
]

ACCEPTANCE = {
 'Requirements discovery and interview flow': 'A reviewer can follow a sample request from interview answers to agreed requirements, see unresolved questions, amend an answer and identify the resulting baseline version.',
 'Market questionnaire support': 'Save, reopen and compare two market questionnaires; show which questions are answered, missing, not applicable or awaiting review, together with their evidence and owners.',
 'Initial market gap analysis': 'Trace a sample gap to its questionnaire answer and evidence, record the business owner’s decision, and link an accepted gap to a proposed requirement before generation begins.',
 'Multiple projects, workflows and versions': 'Switch between two projects and two workflows per project. Reopen earlier versions and verify that files, review decisions and results remain attached to the correct project and workflow.',
 'Frontend code-difference view': 'Compare two generated versions containing an added, edited and deleted file. Check visible line changes and version identifiers; a stale baseline requires a fresh comparison before acceptance.',
 'Multiple-market project use': 'Stress-test separate Japan and India projects with different workflows, data, technology and compliance rules. Record expected/actual results; a change in one must not affect the other.',
 'Handover for independent MetLife operation': 'A MetLife operator follows the package in an approved clean environment to build, configure, start, stop, run tests and execute one approved change workflow without vendor intervention. Record any unmet dependency before acceptance.',
 'Simulated continuous improvement using Japan POC data': 'After handover, upload one approved business-result pack and one technical-result pack tied to the Japan candidate. Verify version and completeness checks, evidence-linked recommendations and a reviewer’s accept or reject decision. For an approved change, replay the same fixtures against baseline and candidate and show regressions. No recommendation changes code or deploys by itself.',
 'External-system integration through approved APIs': 'Generate adapters for a lead-status API and a scoring or propensity API from supplied endpoint contracts. Verify mock success/error responses and versioned mappings; no live calls or local score calculation.',
 'Generated integration code without live POC connections': 'Run generated contract tests with only approved mock endpoints enabled. Confirm invalid configuration fails clearly and no request reaches a live market system. Hand over the adapter and documented activation prerequisites.',
}


def note(title, text):
 return f'<div class="prd-scope-note"><h2>{escape(title)}</h2><p>{escape(text)}</p></div>'


def pages(render_feature):
 result=[]
 for page_id,title,rows in GROUPS:
  body='<p class="prd-catalogue-note">New requirements for POC development. Demonstration and acceptance evidence must be recorded before delivery is claimed.</p>'
  body+='<div class="prd-additional-features">'+''.join(render_feature(row) for row in rows)+'</div>'
  if page_id=='PRD-DISCOVERY':
   body+=note('Before build', 'Questionnaire → stakeholder interview → current-state evidence → initial gap assessment → business review → versioned requirements. Initial assessment establishes what to build; later improvement evaluates a solution that already exists.')
  elif page_id=='PRD-WORKSPACE':
   body+=note('Illustrative market examples', 'Japan: run the foundation journey and compare candidate v2 with v1. India: stress-test a locally confirmed workflow, input schema, API contract and consent rule against the same platform baseline. Agree expected differences, record results and keep both markets’ data separate. This is POC portability validation, not a claim about current market practice or live rollout.')
  elif page_id=='PRD-HANDOVER':
   body+=note('Operational package', 'Include installation and upgrade steps, backup and restore procedures, troubleshooting, logs, access administration, API dependencies and recovery instructions. Identify the version, receiving owner and unresolved dependency for every package; document approved service, licence and support arrangements.')
   body+=note('MetLife acceptance exercise', 'The receiving team reproduces the build, runs the agreed fixtures, reviews a code difference and produces a new candidate. It rehearses recovery using the runbook and records the result. Resolve vendor-only permissions or undocumented setup steps before confirming independent operation.')
   body+=note('Ownership after handover', 'MetLife owns deployment in its approved environments, live integration, formal QA/UAT, mandatory reviews, maintenance and operations. Independent operation means the package and agreed services are sufficient for MetLife’s team; it does not remove those responsibilities.')
  elif page_id=='PRD-IMPROVEMENT':
   body+=note('Example simulation', 'After handover, MetLife uploads a Japan business-result pack showing overdue follow-ups and a technical-result pack showing passed checks and timing. AIAE recommends a bounded reminder-rule change with the supporting records and expected trade-offs. A reviewer accepts or rejects it; only an accepted change produces candidate v2 for the same fixture replay.')
   body+=note('Data and control boundaries', 'Use approved Japan non-production result packs and fixtures only. Missing, mismatched or unapproved packs make the recommendation inconclusive; never substitute production data. No live contact, score recalculation, model training or platform agent, permission or guardrail changes. Approved generated-solution changes deploy only through development-sandbox CI/CD.')
   body+=note('Separate demonstration and ownership', 'Initial gap analysis precedes build. This POC simulation follows Japan candidate review and handover: uploaded business and technical results produce recommendations for MetLife decision. It does not train models or improve AIAE itself. MetLife owns later live improvement.')
  elif page_id=='PRD-INTEGRATION':
   body+=note('Existing application boundary', 'Unrelated existing applications cannot be imported directly into AIAE. They must be connected through an approved API. Uploading their source code, repository, application archive or database is not a supported substitute for API integration. Requirements documents and API specifications may be supplied as approved references.')
   body+=note('Example: lead-status API', 'Given an approved lead-status or propensity-model endpoint and contract, generate a client and test mock success, missing-record, denied-access and timeout responses. Scoring fixtures represent returned model outputs; AIAE does not calculate scores or train the model. Endpoint details alone do not define payloads or authentication: resolve missing inputs before adapter generation. The POC makes no live call.')
  result.append((page_id,title,body))
 return result
