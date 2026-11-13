"""POC architecture and implementation clarifications, 12 November 2026."""
from html import escape

VERSION = '0.2'

def para(text): return '<p>'+text+'</p>'
def grid(rows):
 return '<div class="alignment-cards">'+''.join(f'<article><h2>{escape(title)}</h2><p>{text}</p></article>' for title,text in rows)+'</div>'
def matrix(headers,rows):
 return '<table class="alignment-table cols-'+str(len(headers))+'"><thead><tr>'+''.join('<th>'+escape(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+v+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table>'
def banner(text):return '<div class="alignment-note">'+para(text)+'</div>'

SAD_ADDITIONS = [
 ('SAD-EXTERNAL-APIS','External systems through approved APIs',
  para('The generated lead-management application connects to external systems through MetLife-approved APIs. The POC generates integration code and exercises mock endpoints only. An approved API design does not authorise a live connection.')
  +matrix(['External system','Integration design','POC execution'],[
   ('CRM / lead systems','Use approved lead, assignment and outcome API operations. Capture identifiers, fields and permitted actions.','Return versioned fixture leads and simulate assignment or status changes.'),
   ('External databases','Use an approved data-service API. No direct external database credentials, SQL or source-system replication.','Return approved synthetic or Japan test-data records through the mock API.'),
   ('Scoring models','Use an approved service contract to read supplied scores and model/version context.','Return fixed test scores; no live model calls, inference, training or score updates.'),
   ('Other services','Approve each operation separately, including its system owner, purpose and permitted data.','Mock success, denied access, invalid input, timeout and unavailable-service results.')])
  +grid([
   ('Required contract','Record system owner and approval reference; endpoint alias, HTTP method and path; authentication and headers; request fields/types and validation; response schema, status/error codes, version and limits. Actual external endpoints and formats require owner confirmation before adapter generation.'),
   ('Separate database boundaries','AIAE’s own PostgreSQL and the generated POC’s own approved database remain internal persistence. External databases are reached only through approved APIs; their live connections are excluded.'),
   ('No application import','Unrelated existing applications cannot be imported directly into AIAE. Connect them through an approved API. Requirements and API specifications may be supplied as approved references.')])
  +banner('Development sandbox only: generated adapters use allowlisted mock endpoints and approved test data. Approved platform development services such as MetIQ, Git and storage remain separately controlled; they do not enable live CRM, database or scoring-system integration.')),
 ('SAD-POC-REVIEW','Code review and Japan improvement simulation',
  para('The frontend supports version-specific code review. After review and handover, the AIAE POC accepts approved Japan business and technical result packs and returns human-reviewed improvement recommendations. It does not change AIAE’s own behaviour or permit production deployment.')
  +grid([
   ('Frontend code-difference review','Select the project, workflow, baseline and candidate. Show added, changed and deleted files and line-level differences, linked to requirements and test results. Record the authorised reviewer’s decision for the exact versions; changed inputs invalidate a stale review. Viewing or accepting a diff does not itself merge or deploy code.'),
   ('Japan simulation flow','Review and hand over the Japan candidate → upload approved business outcomes and technical test results tied to its version → validate and analyse the packs → return evidence-linked, ranked recommendations → record MetLife’s decision. Only an approved recommendation may produce a revised generated candidate, code diff and replay against the same fixtures.'),
   ('Evidence and ownership','Keep upload source, pack type and version, fixture and candidate IDs, supporting business/technical results, recommendation, reviewer decision and date. For an approved change, retain baseline/candidate results and regressions. MetLife owns acceptance; the simulation does not prove live conversion uplift.'),
   ('Preserved boundaries','Only the generated solution’s agreed business process changes. Platform self-improvement, model training, score recalculation, live customer contact and autonomous deployment remain excluded. Run accepted candidates only in the controlled development sandbox.')])
  +banner('Use the cleaned Japan requirements and agreed 58-case UAT pack. The PRD success criteria and time-to-build comparison decision must be agreed before MetLife UAT starts.')),
 ('SAD-OPERATING-BOUNDARY','Regional separation and independent operation',
  para('Sandbox means the controlled development environment. AIAE and generated-POC deployment in this delivery is sandbox-only. Production release, live business-system integration and production monitoring are outside the POC.')
  +grid([
   ('Regional and workspace separation','Each approved region keeps its own installation, workspace permissions, databases, object storage, secrets, queues, execution state, logs and backups. Projects and workflows remain separated inside each workspace. Enforce ownership on every read, write, download and job; do not rely on a region selector in the frontend.'),
   ('Reuse without moving business data','Share only approved release assets or templates without project/customer data or secrets. Additional regional deployments need separate approval. A market may share an approved regional installation but keeps its authorised project and data boundary; market and region are not interchangeable.'),
   ('Independent MetLife operation','Deliver source, build/dependency versions, deployment templates, migrations, configuration placeholders, API contracts/mocks, test fixtures, results and runbooks for both AIAE and generated POCs. Transfer administration and repository access to named MetLife owners. Routine operation must not depend on vendor-only credentials or Addlly-hosted services.'),
   ('Receipt demonstration','MetLife builds and starts the package in its approved development sandbox, runs the checks, reviews a code diff and completes a change workflow without vendor intervention. Rehearse backup/restore and record missing services or permissions before accepting independent operation.')])
  +banner('Logs, health checks and alerts in this design diagnose the development sandbox only. MetLife owns subsequent production integration, deployment, monitoring and operations under a separate scope and approval.')),
]

TDD_ADDITIONS = [
 ('TDD-EXTERNAL-CONTRACT','External API contract requirements',
  para('Generated integrations use approved, versioned API contracts. Actual external endpoints and formats remain to be supplied and approved by each system owner. Missing details block the affected adapter; they must not be guessed.')
  +matrix(['Contract field','Required record'],[
   ('Identity and destination','Contract ID/version, system owner, approval reference, region/workspace, purpose, allowed operations; endpoint alias, HTTP method, path and API version. POC aliases resolve only to allowlisted development mock endpoints.'),
   ('Request format','Content type; required headers and authentication mechanism; path/query parameters; JSON body fields, types, required/optional rules, enum/range constraints, identifiers and field mappings. No credentials in generated source, prompts or browser state.'),
   ('Response format','Success status codes and content type; JSON fields/types, nullability and required values; paging where used; error schema, error codes and correlation ID. Validate responses before changing workflow state.'),
   ('Failure and limits','Owner-agreed timeout, rate/payload limits, bounded retry rules and cancellation. Do not retry non-idempotent operations without a confirmed idempotency/reconciliation contract; retain uncertainty rather than claiming success.'),
   ('Version and evidence','Bind contract, fixture, adapter code and candidate versions. Record mock test requests/results with sensitive values omitted. Reject unsupported or stale schemas and missing required approval.')])
  +grid([
   ('CRM and database access','CRM operations and external data reads use approved APIs. External database access must use a data-service API; no direct SQL, database credentials or arbitrary query endpoint. Internal platform/POC persistence keeps its separately approved database access.'),
   ('Scoring and other services','A scoring adapter reads fixed supplied-score fixtures in the POC; it does not call a live model, calculate scores or train one. Apply the same endpoint/request/response contract rules to every other service.')])
  +banner('Unrelated existing applications cannot be imported directly. Only approved API integration is supported. Existing platform development services retain their own approved grants; generated external-business adapters remain mocked.')),
 ('TDD-MOCK-APIS','Mock endpoint and payload examples',
  para('Illustrative JSON contracts for local mock services only. These paths and fields are not actual MetLife endpoints or approved production schemas. Replace them with system-owner-approved contracts before generating the corresponding adapter.')
  +matrix(['Mock request','Example response'],[
   ('<code>GET /mock/crm/v1/leads/JP-TEST-001</code><br/>Header: <code>Accept: application/json</code><br/>Request body: none.', '<code>200</code><pre>{"lead_id":"JP-TEST-001",\n "status":"assigned",\n "agent_id":"AGENT-TEST-01"}</pre>'),
   ('<code>POST /mock/data/v1/customer-context</code><br/>Header: <code>Content-Type: application/json</code><pre>{"customer_ref":"JP-TEST-001"}</pre>', '<code>200</code><pre>{"customer_ref":"JP-TEST-001",\n "customer_type":"existing"}</pre>'),
   ('<code>GET /mock/scoring/v1/supplied-scores/JP-TEST-001</code><br/>Header: <code>Accept: application/json</code><br/>Request body: none.', '<code>200</code><pre>{"lead_id":"JP-TEST-001",\n "score":0.72,\n "score_version":"fixture-v1"}</pre>'),
   ('<code>GET /mock/services/v1/agent-availability?region=JP</code><br/>Header: <code>Accept: application/json</code><br/>Request body: none.', '<code>200</code><pre>{"agents":[{"agent_id":\n "AGENT-TEST-01","available":true}]}</pre>')])
  +grid([
   ('Negative cases','Simulate 400 invalid input, 401/403 denied access, 404 missing record, 429 rate limit, 503 unavailable service and a timeout. Example error JSON: <code>{"code":"NOT_FOUND","message":"Test lead missing","correlation_id":"mock-01"}</code>. Confirm each contract’s actual error format separately.'),
   ('Execution proof','Use fixture-only authentication if required, never live credentials. Verify network policy denies live endpoints, mock selection cannot silently fall back to live services, and the adapter handles malformed responses. The scoring response is a stored fixture, not a computed score.')])
  +banner('Hand over adapter code, approved schemas, mock fixtures, test commands and results, plus configuration placeholders. MetLife owns any later live endpoint activation and integration testing outside the POC.')),
 ('TDD-CHANGE-REVIEW','Frontend diff and Japan simulation flow',
  para('Implement a frontend code-difference view and a human-reviewed change workflow for generated POCs. Compare code within the selected regional workspace, project and workflow only.')
  +matrix(['Step','Required behaviour and evidence'],[
   ('Bind versions','The server authorises workspace/project/workflow access and resolves immutable baseline and candidate IDs. Return file names, change type and before/after content or diff hunks; never trust a client-supplied filesystem path.'),
   ('Render the comparison','Show added, modified and deleted files with line additions/removals, selected version labels, requirement links and test outcomes. Escape code as text; do not execute it. For binary/large files, identify the limitation and provide an authorised download instead of pretending to show a full diff.'),
   ('Record review','Record reviewer, timestamp, exact baseline/candidate and accept/reject/changes-requested result. Reject a stale review if the baseline or candidate changes. A review does not automatically merge, deploy or grant new permissions.'),
   ('Simulate improvement','After review and handover, accept approved versioned Japan business and technical result packs for the candidate. Validate source, schema and version; flag gaps. Return evidence-linked recommendations for human decision. Only an approved change creates a new generated candidate, code diff and replay on the same fixtures; retain regressions and untested cases.'),
   ('Decide and preserve','Compare agreed measures and record the business owner’s decision. Retain rejected candidates and results as history. An accepted candidate can run only in the authorised development sandbox; it does not replace production code.')])
  +grid([
   ('Verify the interface','Exercise added/edited/deleted files, stale versions, denied cross-project access, unsafe text and a failed check. Confirm review history survives reload and repeated submission cannot duplicate the decision.'),
   ('Japan evidence','Use the agreed requirements, supplied scores and approved test data. Account for all 58 UAT cases as passed, failed or untested; agree the PRD success criteria before UAT. No platform self-improvement, model training, score updates or live business monitoring.')])
  +banner('Example: uploaded business results show overdue follow-ups and technical results show the candidate passed its checks. AIAE recommends a reminder-rule change; a reviewer approves or rejects it. If approved, compare v1 and v2 on the same Japan fixtures, including routing and consent, without asserting live uplift.')),
 ('TDD-REGIONAL-HANDOVER','Regional isolation and independent handover',
  para('The sandbox is the development environment. Apply these controls to the AIAE platform and each generated POC; they do not authorise production deployment or live integration.')
  +matrix(['Boundary','Implementation and verification'],[
   ('Regional installation','Bind deployment configuration to one approved region and its database, object store, secrets, logs, backups and model route. Reject a resource reference outside that boundary; no cross-region replication of project/customer records or runtime state.'),
   ('Workspace and project','Derive permitted workspace/project IDs from server-side identity and grants. Check every API query, stream, object download, workflow and background job. Blob keys and cache namespaces include the authorised scope; identifiers alone are not access control.'),
   ('Negative isolation checks','Attempt cross-workspace reads/writes, forged project IDs, copied object links and foreign-region jobs. All must fail without exposing data or causing side effects. Validate backup/restore and log access with the same regional and project constraints.'),
   ('Transfer the package','Deliver separate platform and POC manifests with source, locked dependencies/licences, build scripts, dev-sandbox deployment configuration, migrations, API schemas/mocks, fixtures, test results, known limits and operating runbooks. Use secret references/placeholders only.'),
   ('Transfer operation','Name MetLife repository, administration, service and recovery owners. Provide access and approved service/licence arrangements so operation does not require vendor-only credentials or Addlly-hosted services. Unmet dependencies remain explicit acceptance issues.')])
  +grid([
   ('Independent-operation exercise','MetLife follows the runbook in a clean approved development sandbox to build, configure, start, test, stop and restore the package. The team reviews a code difference and completes one agreed change workflow without vendor intervention. Record operator, versions, results and remaining gaps.'),
   ('Monitoring boundary','Collect development health, job status, check results and safe diagnostics only. Production monitoring, live business KPI feeds and production operations are outside this POC and require separate MetLife scope and approval.')])
  +banner('Only approved code/templates without business data or secrets may be reused across regions. Extra regional activation remains a separate decision. Receipt of a package is distinct from MetLife’s formal acceptance.')),
]

# Corrections apply to existing pages as well as the added detail.
PATCHES = {
 'AIAE develops lead-management POCs from requests agreed with MetLife’s business team.':'AIAE develops lead-management POCs from agreed MetLife requests and deploys them only to the controlled development sandbox.',
 'MetLife provides the approved hosting, workers, isolated job environment, PostgreSQL, Blob Storage, MetIQ route, repositories, package access, registry, pipelines, secrets, network controls and monitoring. AIAE provides its configuration, approved templates and checks.':'MetLife provides the controlled development sandbox, platform services, isolated POC jobs and sandbox diagnostics. AIAE supplies configuration, templates and checks. Production deployment, monitoring and live business-system integration are outside the POC.',
 'Planned/New describes origin, not implementation.': 'Use the seven current PRD delivery statuses; none alone proves implementation.',
 'Implement the seven platform capabilities defined in the PRD.': 'Implement the core platform capabilities and additional requirements defined in the current PRD.',
 'Build once and promote the same locked POC build through the authorised MetLife pipeline. Production release remains outside AIAE responsibility.': 'Build once and deploy the locked POC build only to the controlled development sandbox through authorised MetLife controls. Production promotion and release are outside the POC.',
 'Build once and promote the same immutable candidate through authorised MetLife controls. Production release remains outside AIAE responsibility.': 'Build once and deploy the candidate only to the controlled development sandbox through authorised MetLife controls. Production promotion and release are outside the POC.',
 '6 · Deploy POC environment':'6 · Deploy development sandbox',
 '7 · Promote or rollback':'7 · Validate or roll back in dev',
 'Promote the same hash. On failure, drain workers and restore the last compatible code/config/schema/data set; image rollback alone never claims data rollback.':'Validate the deployed development-sandbox hash. On failure, drain workers and restore compatible code/config/schema/data; image rollback alone does not restore data.',
 'Azure Monitor holds the official operational records.':'Azure Monitor holds development-sandbox diagnostic records only. Production monitoring and live business KPI feeds are excluded from the POC.',
 'MetLife provisions the environment. Persistent platform services and generated POC jobs use separate permissions and runtime resources.':'MetLife provisions the controlled development sandbox, the only POC deployment environment. Platform services and generated POC jobs use separate permissions and runtime resources; production monitoring is excluded.',
 'One approved environment · separate platform and POC permissions':'Development sandbox · separate platform and POC permissions',
 'Deployment model: a separate AIAE installation in each approved region. MetLife selects the hosting region and the markets it serves; a market does not automatically require a separate installation.':'Use a separate development-sandbox installation in each approved region. MetLife selects the region and markets served; a market does not automatically require a separate installation. Additional activation needs separate approval.',
 'Provide regional compute, PostgreSQL, Blob, secrets, network and monitoring; configure the approved MetIQ route.':'Provide development compute, PostgreSQL, Blob, secrets, network and sandbox diagnostics; configure the approved MetIQ route.',
 'Required design: generated code must run under a separate, restricted identity.':'The sandbox is the controlled development environment and the only deployment target in this POC. Generated code must run under a separate, restricted identity.',
 'This page lists the deployment package and startup order. Hosting and resource sizes still require agreement.':'This page defines deployment only to the controlled development sandbox. Sandbox means development environment; production deployment and monitoring are excluded. Hosting and sizes still require agreement.',
 'Implementation baseline: each build or generated-POC execution uses a dedicated AKS Job in the regional execution namespace.':'Implementation baseline: the sandbox is the development environment. Each build or generated-POC execution uses a dedicated AKS Job in its regional development namespace.',
 'The receiving team verifies file hashes, performs clean setup and repeats the agreed demonstration.':'MetLife verifies file hashes, performs clean setup and repeats the demonstration independently, without vendor-only access. The handover includes runbooks and approved service access.',
}
TITLE_PATCHES={'TDD-OBS':'Development sandbox monitoring','TDD-RELEASE':'Development sandbox build and deployment','SAD-REGIONAL':'Regional development workspaces'}
INSERT_AFTER={
 'SAD':{'SAD-SERVICE-CONTRACTS':['SAD-EXTERNAL-APIS'],'SAD-VERSIONS':['SAD-POC-REVIEW'],'SAD-08':['SAD-OPERATING-BOUNDARY']},
 'TDD':{'TDD-DELIVERY-ADAPTERS':['TDD-EXTERNAL-CONTRACT','TDD-MOCK-APIS'],'TDD-06':['TDD-CHANGE-REVIEW'],'TDD-SUPPORT':['TDD-REGIONAL-HANDOVER']},
}
def align_pages(pages,kind):
 extras={row[0]:row for row in (SAD_ADDITIONS if kind=='SAD' else TDD_ADDITIONS)}
 result=[]
 for anchor,title,body in pages:
  for before,after in PATCHES.items():body=body.replace(before,after)
  result.append((anchor,TITLE_PATCHES.get(anchor,title),body))
  result.extend(extras[key] for key in INSERT_AFTER[kind].get(anchor,[]))
 return result

def align_toc(toc,kind):
 ends={'SAD-08':'SAD-OPERATING-BOUNDARY'} if kind=='SAD' else {'TDD-06':'TDD-CHANGE-REVIEW','TDD-SUPPORT':'TDD-REGIONAL-HANDOVER'}
 result=[]
 for start,title,desc,end in toc:
  if kind=='SAD' and start=='SAD-SERVICE-CONTRACTS':desc='Approved external APIs, mock contracts, access, development operating limits and recovery.'
  if kind=='SAD' and start=='SAD-04':desc='Data, versions, frontend code review, Japan simulation and isolated development execution.'
  if kind=='TDD' and start=='TDD-07':desc='Commands, frontend differences, generation and Japan-data improvement simulation.'
  if kind=='TDD' and start=='TDD-MODEL':desc='External API contracts and mocks, platform adapters, isolation and evaluation.'
  if start in ['SAD-INFRA','TDD-INFRA']:title='Development sandbox and operations';desc='Development deployment, regional separation, diagnostics, controls and MetLife setup.'
  if start in ['SAD-08','TDD-CHECKS']:desc+=' Independent MetLife operation and regional isolation.'
  result.append((start,title,desc,ends.get(end,end)))
 return result
