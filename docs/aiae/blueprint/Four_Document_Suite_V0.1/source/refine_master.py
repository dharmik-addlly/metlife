"""Build the separately reviewed V0.2 edition; never overwrite the source master."""
from master_v24_design import apply_v24_design
from master_visual_consistency import apply_visual_consistency
from brd_clarity import apply_brd_clarity
from prd_clarity import apply_prd_clarity
from clean_blueprint import apply_clean_layout
from part_glossaries import add_part_glossaries
from integrate_master_parts import integrate_parts
from master_contents import build_contents, add_overview_pages
from pathlib import Path
from copy import deepcopy
from hashlib import sha256
import json
import re
from html import escape
from bs4 import BeautifulSoup
from japan_poc_scope import apply_japan_scope

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'Final_V0.2'
SOURCE = ROOT / 'AIAE_Master_Sign_Off.html'
NAME = 'AIAE_Master_Blueprint_V0.2_Refined'
soup = BeautifulSoup(SOURCE.read_text(), 'html.parser')
original_hash = sha256(SOURCE.read_bytes()).hexdigest()
changes = []

def frag(html):
    return BeautifulSoup(html, 'html.parser')

def p(text):
    return f'<p>{text}</p>'

def table(rows, headers=('Topic', 'Requirement and evidence')):
    return '<table class="refinement-table"><thead><tr>'+''.join(f'<th scope="col">{x}</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{x}</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table>'

def link(id, text):
    return f'<a href="#{id}">{text}</a>'

def content(id):
    return soup.find(id=id).select_one('.content')

def record(id, severity, issue, action):
    changes.append(dict(section=id, severity=severity, issue=issue, action=action))

def replace(old, new, id=None):
    target = soup.find(id=id) if id else soup.main
    count=0
    for node in list(target.find_all(string=True)):
        if node.parent.name not in ('style','script') and old in node:
            node.replace_with(str(node).replace(old,new));count+=1
    return count

def page(id, title, body):
    c=content(id); c.clear()
    c.append(frag(f'<h1>{title}</h1>{body}'))
    soup.find(id=id)['class'].append('refinement-page')

def new_page(id, title, body, after):
    base=deepcopy(soup.find(id='MASTER-contents'))
    base['id']=id; base['class']=['page','suite-page','master-page','refinement-page']
    for attr in ('data-source','data-source-id','data-page','data-part','data-master-contents'):base.attrs.pop(attr,None)
    soup.find(id=after).insert_after(base)
    page(id,title,body)

def append(id, html):
    content(id).append(frag(html))

def row(id, label, text):
    for tr in soup.find(id=id).select('tbody tr'):
        cells=tr.find_all(['td','th'],recursive=False)
        if cells and cells[0].get_text(' ',strip=True).startswith(label):
            cells[-1].clear();cells[-1].append(frag(text));return
    raise ValueError((id,label))

# Review status and evidence precedence apply to the whole edition.
soup.title.string='AIAE Lead Management · Master Blueprint · V0.2 · Refined review edition'
soup.body['id']='refined-blueprint'
new_page('MASTER-reading-guide','Blueprint purpose and evidence',
    p('This V0.2 review edition describes the AIAE platform and the lead-management application it produces. The four named owners review their own parts. A completed document is not an implementation certificate or a signed acceptance.')+
    table([
      ('Business outcome','Use the traffic-to-lead-to-sale journey to agree market needs, accountable people and expected outcomes. The BRD is the business reference; the PRD selects delivery scope.'),
      ('Platform and generated application','AIAE discovers requirements, plans, generates and checks an application. The generated application has its own users, business rules, database and mock business interfaces. Neither inherits the other’s credentials.'),
      ('Confirmed scope direction','Development sandbox only; agent-led channels; approved Japan fixtures; Japan/India portability; supplied scores; approved API contracts tested through mocks; human-reviewed changes to generated solutions.'),
      ('Proposed design','Technical schemas, hosting configuration, numeric thresholds, staffing and service targets require their named owners’ decisions. A repository declaration establishes source presence only, not operation or MetLife approval.'),
      ('Assumed or pending','Market assumptions require validation. Actual endpoint contracts, MetIQ deployments, signed baselines, implementation results and the four sign-offs remain pending where no evidence is recorded.'),
      ('Acceptance','Agree the cleaned Japan baseline and all 58 original UAT case IDs before UAT. Record passed, failed and untested cases. Keep platform qualification, generated-application readiness, package receipt and formal acceptance distinct.'),
    ])+p('Read Part 1 for business intent, Part 2 for the delivery catalogue, Part 3 for component and trust boundaries, and Part 4 for engineering contracts and checks. Appendix B is the authoritative exclusion register. '+link('RES-DECISIONS','Outstanding stakeholder decisions')+' remain open until the responsible owner supplies a decision or result.'), 'MASTER-contents')
record('MASTER-reading-guide','High','Requirements, proposals and implementation evidence were not consistently distinguished.','Added one evidence and scope hierarchy; retained unrecorded sign-offs.')

# Remove objectively false development claims and conversational boilerplate.
replace('Development has not started.','Repository implementation exists; integrated delivery and acceptance evidence remain unverified.')
replace('Development has not started, so this section defines how cost will be estimated and controlled; it does not state an approved amount.','This section defines the cost-estimation method; no approved amount or measured delivery cost has been supplied.')
replace('Planned Planned','Planned')
replace('test test data','test-data')
replace('POC POC build','POC build')
replace('limited repair exhaustion','Exhausted repair limits')
replace('rule-based rules','deterministic rules')
replace('compare with its own version','compare the identified versions')
replace('today’s clarifications','the subsequent platform clarifications')
replace('Additional platform requirement discussed today.','Additional platform requirement supplied for this review.')
replace('as restated by the user','as supplied for this review')
replace('Original wording, diagrams, tables and page layout are retained.','')
for node in list(soup.main.find_all('p')):
    if node.get_text(' ',strip=True) in (
      'Continued. Definitions and evidence rules apply to this register.',
      'Proposed flow · Use the required roles and apply the agreed checks and reviews.',
      'New requirements for POC development. Demonstration and acceptance evidence must be recorded before delivery is claimed.',
      'Proposed technology selection. Confirm package approval, versions and compatibility before development.'):
        node.decompose()
record('TDD-01','High','“Development has not started” contradicted the repository and source-inspection claims.','Replaced with an evidence-qualified implementation statement; did not claim executed application tests.')
record('PRD-01','Medium','Repeated conversational notes and duplicate filler obscured requirements.','Removed repeated boilerplate, repaired wording and used stable evidence/status references.')

record('OOS-PRD-scope','High','The user has confirmed that India is outside the POC scope.','Removed India discovery, hosting, language, privacy and portability requirements; limited delivery to AIAE Lead Management POC, validated by generating the Japan POC; removed regional rollout and other-market/use-case exercises.')

# Parent catalogue entries establish intent; child pages own testable acceptance details.
for id, labels in {
 'PRD-CONTEXT-PACKAGE':['PRD-DISCOVERY','PRD-GENERATED-CODE'],
 'PRD-PLATFORM-JOURNEYS':['PRD-04','PRD-LANGUAGE-ACCESS'],
 'PRD-PLATFORM-CHANGE':['PRD-IMPROVEMENT','PRD-WORKSPACE'],
 'PRD-PLATFORM-OPERATIONS':['PRD-HANDOVER'],
}.items():
    append(id,p('Detailed acceptance: '+', '.join(link(k,content(k).find('h1').get_text()) for k in labels)+'. The parent requirement retains its historical delivery status; the detailed addition has its own stated status. Neither is a demonstration result.'))
replace('Retain its proven capabilities, governance controls and agentic patterns','Retain the owner-confirmed reference capabilities, governance controls and agentic patterns', 'PRD-REGIONAL-PLATFORM')
record('PRD-REGIONAL-PLATFORM','Medium','“Proven” could be read as certification of the inspected Japan code; parent and detailed feature origins were easy to confuse.','Qualified Japan baseline evidence and linked parent intent to detailed acceptance without changing feature status.')

# Technical corrections: physical declarations versus proposed logical records.
page('TDD-SCHEMA','Platform data model: existing and proposed records',
 p('The source repository and this target design are different evidence levels. The schema diagrams in Part 3 describe inspected declarations. The following mapping prevents conceptual names from being mistaken for implemented SQL tables. Deployed migrations and runtime behaviour still require verification.')+
 table([
  ('Project and version','Inspected names: <code>workspaces</code>, <code>systems</code>, <code>system_versions</code>. A “project” in the interface maps to a system. Preserve workspace ownership and same-system version references.'),
  ('Sources and saved outputs','Inspected names: <code>artifacts</code> and <code>artifact_objects</code>. “Saved output” is a domain term, not a separate physical table. Object readiness and checksums identify usable bytes.'),
  ('Commands and progress','Inspected names: <code>agent_runs</code> and <code>agent_run_events</code>. Keep ordered events and system/requester idempotency. <code>executions</code> records related agent activity; correlation is not a direct command-to-execution foreign key.'),
  ('Effects and code','Inspected names: <code>execution_operations</code>, <code>code_runs</code>, <code>code_run_events</code>, <code>code_check_results</code> and <code>delivery_candidates</code>. Code changes have their own lifecycle and exact commit/result references.'),
  ('Proposed domain records','Review plans, submissions, returned results, expected cases, evaluation specifications and manifests are versioned contracts. Reconcile them with existing artifacts and supporting tables before deciding whether migrations are needed. Do not create parallel stores merely because this document uses a domain name.'),
  ('Concurrency and audit','Row-version checks, immutable results and scoped references are required target controls. Confirm support table-by-table; not every inspected table is proven to implement the same row-version scheme. Approve any missing migration and test stale updates, isolation and event integrity.'),
 ])+p('Engineering owns the logical-to-physical mapping and migration plan. Use '+link('SAD-DB-CORE','project relationships')+', '+link('SAD-DB-RUNS','run relationships')+' and '+link('TDD-SCHEMA-2','database rules')+' together. No attached schema document or live database inspection is implied.'))
record('TDD-SCHEMA','High','Conceptual tables and statuses conflicted with the physical schema described in Architecture.','Mapped domain terms to inspected names and explicitly separated proposed records and unverified migrations.')

page('TDD-UI','Command state and workflow state',
 p('Display the durable command and the longer-lived workflow separately. A human reply creates a new authorised command against the saved workflow; it does not rewrite the outcome of the earlier command.')+
 table([
  ('Current command contract','Repository declarations include <code>queued</code>, <code>running</code>, <code>waiting_human</code>, <code>completed</code>, <code>failed</code> and <code>cancelled</code>. The current request union covers context, requirements and data design; code-change runs are separate.'),
  ('Human wait','A command may end at <code>waiting_human</code> while the workflow remains open. Persist the checkpoint, pending question/review and exact input references. A new command validates the actor, version and answer before resuming that workflow.'),
  ('Cancellation','A request to cancel is an intent, not proof that processes stopped. Show cancellation pending until the worker and any remote job confirm termination; reconcile uncertain effects before reporting a final outcome.'),
  ('Target workflow states','Context, requirements, design/plan, build, checks and handover are workflow phases. Blocked, pause_requested and paused are proposed control states. They require contract/storage/UI changes and tests before use; they are not current agent_runs enum values.'),
  ('Terminal meaning','A completed command means that command finished, not that the application passed UAT. Workflow handover records package receipt. Formal MetLife acceptance remains a separate decision.'),
  ('Reconnect and stale forms','SSE replays persisted events; a disconnected browser shows connection status separately from job outcome. Bind human actions to current input hashes and authority. Reject stale forms and reload; never submit a second command merely to reconnect.'),
 ])+p('Target phase routing: '+link('TDD-ORCHESTRATION','workflow orchestration')+'. Proposed operator pause: '+link('RES-PAUSE','pause and safe resume')+'. Actual request contracts and migration compatibility must be reconciled before implementation.'))
replace('handover → succeeded','handover → package_received')
replace('handover when all mandatory checks pass','handover when all mandatory checks pass')
replace('Complete manifest → succeeded after receipt record','Complete manifest → package_received after receipt record','TDD-ORCHESTRATION')
replace('Terminal states never transition in place.','Command terminal states never transition in place. Workflow phase/control states are separate from the command status.','TDD-ORCHESTRATION')
replace('queued/validating/running → pause_requested → paused.','Proposed workflow-control transition: active or queued workflow → pause_requested → paused.','RES-PAUSE')
record('TDD-UI','High','Current durable-command statuses were mixed with proposed workflow phases and pause states.','Defined separate state authorities, new-command resume and cancellation acknowledgement; marked pause extensions as proposed.')

replace('Compare in one database transaction','Protect the filesystem change','TDD-06')
replace('Check file/base just before write. Stop on hash mismatch; never automatically reset or stash human work.',
 'Serialize writes to the assigned worktree. Under the same worktree lock, recheck the base commit, dirty-file hashes and permissions; write to a temporary file and replace the target only if the expected state still matches. Record the result after verification. A PostgreSQL transaction does not make Git or filesystem changes atomic. On a crash, reconcile actual hashes before retry; never reset or stash human work.', 'TDD-06')
append('TDD-07',p('A row lock protects the database claim only. Releasing the transaction does not stop an expired worker from calling another system. Enforce a claim generation at the execution boundary and use destination idempotency or a conditional write where supported. If a destination cannot fence or reconcile a write, keep its outcome uncertain and require an operator decision; do not claim exactly-once external execution.'))
record('TDD-06','High','A database transaction was incorrectly presented as protection for a filesystem compare-and-write.','Required a serialized worktree/hash check and crash reconciliation; clarified that database locks do not fence external effects.')

row('TDD-SCHEMA-3','Connection','Enable foreign-key enforcement for each connection. If WAL is selected, configure and verify its persistent journal mode; use one application writer on a compatible single-host volume. The proposed busy timeout is 5,000 ms, subject to owner approval. Use parameterised statements and test contention; do not use WAL across a network filesystem.')
row('TDD-SCHEMA-3','Persistence and backup','Use the approved persistent volume and a verified consistent-backup procedure. Stop writers and close/checkpoint cleanly, or use a supported backup mechanism. Do not copy only the main database file while uncheckpointed WAL changes exist. Record checksum, schema and application version; restore and replay expected cases.')
append('TDD-SCHEMA-3',p('Engineering reference: <a href="https://www.sqlite.org/wal.html">SQLite WAL persistence, concurrency and filesystem constraints</a>. This describes engine behaviour, not approval of the POC storage configuration.'))
record('TDD-SCHEMA-3','High','SQLite journal configuration and backup wording omitted persistent WAL and same-host constraints.','Clarified connection-level foreign keys, journal verification and consistent backup/restore; linked official SQLite guidance.')

row('TDD-SANDBOX','Resources','Apply the owner-approved values from '+link('TDD-PROFILE','the shared operating profile')+'. CPU, memory and storage limits are not proof of process-count enforcement. MetLife Platform must verify the kubelet/node-pool PID policy or an equivalent runtime mechanism; a normal Pod resource limit alone cannot configure the proposed 128-process cap.')
row('TDD-SANDBOX','Build/test lifecycle','Proposed Job deadline 1,800 seconds and termination grace 15 seconds, matching '+link('TDD-PROFILE','the shared profile')+'. Approve and test these values before activation. Confirm all descendants and external jobs stop; a cancelled database row or deleted control object alone is insufficient. The reviewer-facing workload remains available for its separately agreed review window.')
replace('Implementation baseline: the sandbox is the development environment.','Proposed runtime design: the sandbox is the development environment.','TDD-SANDBOX')
append('TDD-SANDBOX',p('Engineering reference: <a href="https://kubernetes.io/docs/concepts/policy/pid-limiting/">Kubernetes PID policy</a>. MetLife Platform must confirm the available controls in its approved AKS configuration.'))
record('TDD-SANDBOX','High','The process-count cap was listed as though it were a normal per-Pod resource setting.','Specified the node/runtime enforcement dependency and activation proof; retained all numeric settings as proposals.')

replace('Implementation baseline','Proposed security profile', 'TDD-08')
append('TDD-08',p('The existing principal contract contains tenant and object identifiers; it does not prove that these local-account controls are implemented or that SSO is enabled. MetLife Security must approve the development access design, credential policy and tested implementation before users are admitted. Enterprise SSO integration remains excluded.'))
append('TDD-MODEL',p('All numeric qualification values on this page are proposed targets, not approved commitments. QA, MetIQ and the relevant business owner must agree the rubric, denominators and sample set before execution. A calibration percentage is not a statistical guarantee.'))
append('TDD-OBS',p('Alert thresholds are proposed development settings. Platform and Operations must agree applicability, collection coverage and alert ownership before activation; no monitoring installation or production service level is asserted.'))
replace('Use LangSmith for model traces only after data and regional approval.','LangSmith is an optional tracing proposal; use it only after service, data and regional approval.','TDD-OBS')
replace('Azure Monitor is the existing diagnostic destination.','Azure Monitor is the proposed diagnostic destination; deployed service evidence is not supplied.','RES-STACK')
replace('Python/FastAPI/Pydantic API; React/TypeScript UI;','Python/FastAPI/Pydantic API; React/Vite UI using the repository’s JavaScript baseline. TypeScript adoption remains a separate proposed decision;','RES-STACK')
replace('Every proposed generated-solution AI feature must carry this plan before build.','For each selected generated-solution AI feature, prepare this proposed review plan before dependent build work.','RES-AI-PLAN')
replace('Mandatory AI-feature plan','AI-feature review plan')
record('TDD-08','High','Security, model-quality and monitoring values appeared mandatory although approval was missing.','Labelled local authentication, numeric targets and alert settings as proposed; named the approval and test gates.')
record('RES-STACK','Medium','The appendix prescribed TypeScript although the stack reference treated adoption as optional.','Aligned the target UI with the inspected React/Vite JavaScript baseline; TypeScript remains a decision.')

# Do not substitute public model names for an actual MetIQ deployment catalogue.
page('SAD-MODELS','MetIQ capabilities and qualification',
 p('MetLife must supply the actual approved MetIQ deployments, API capabilities, regions and quotas. Public model names or examples do not establish availability in MetIQ. Start with one qualified core route; add a route only when the selected task needs it.')+
 table([
  ('Core engineering route','Required capabilities: source-grounded English/Japanese interpretation where enabled, structured outputs, tool use through approved controls, planning, code changes and test generation. Qualify on the protected task and language cases.'),
  ('Optional complex-work route','Use only if the core route cannot meet an agreed task-quality requirement. Record the reason, added cost and comparative result before activation. No unapproved provider fallback.'),
  ('Optional light-task route','Extraction, labels and summaries may use a separately qualified route. It must preserve source meaning, permissions and uncertainty; low cost does not authorise a weaker business rule.'),
  ('Activation record','Deployment ID/version, endpoint alias, owner, region, permitted data, schema/tool support, context/output limits, quota, expiry and qualification results. Missing required values keep model-backed work blocked.'),
  ('Failure and ownership','Denied/expired access stops the affected work. Transient faults use the approved retry allowance. Validate output before use and retain safe result references. Generated POCs require their own consumer grant.'),
 ])+p('Model controls and proposed qualification thresholds: '+link('TDD-MODEL','MetIQ contract')+'. Per-role assignment: '+link('RES-MODELS','agent cards')+'. The blueprint makes no claim that a named public model is provisioned or licensed for this environment.'))
page('INFRA-POC','Generated POC infrastructure',
 p('MetLife confirms capacity, service availability, hosting region and access before provisioning. Generated applications use separate permissions from AIAE.')+
 table([
  ('Application runtime','Restricted long-running AKS workload for review, with isolated Jobs for build/test. Both are proposed deployment choices to qualify, not evidence of installed capacity.'),
  ('POC database','SQLite on an approved single-instance persistent volume if the request permits it; otherwise a separately approved database. Supply schema migrations, fixture reset and restore checks. Never use AIAE’s platform database for business records.'),
  ('Files and secrets','A separately permitted Blob area and workload-specific secret references. Shared infrastructure does not confer shared access.'),
  ('Optional AI feature','A separate MetIQ consumer grant only when the selected application needs AI. Use '+link('SAD-MODELS','the capability-based model request')+' and the qualified route registry; deployment IDs are pending.'),
  ('Capacity and recovery','MetLife Platform/Operations approves compute, database/disk capacity, quotas, backups and recovery targets. '+link('TDD-PROFILE','The shared profile')+' is a proposal requiring enforcement tests.'),
  ('Tracing','Safe development metrics are required; content tracing and any LangSmith installation need separate data, region and service approval. Include the cost and ownership of any newly selected service.'),
 ])+p('Approved test fixtures and mock business interfaces only. Platform-service access, reviewer access and generated-application permissions must be tested independently.'))
record('SAD-MODELS','High','Named model examples and public-reference claims were not evidence of MetIQ availability.','Replaced names with capability-based route requirements and one owner-supplied deployment registry.')

# Fix overstatement in tool descriptions without introducing a new tool choice.
replace('Tracks and terminates complete process trees when a build or test exceeds its limits.','Inspects processes and can assist local termination. Runtime/job controls must independently prove descendant and remote-job cancellation; this library alone is not an isolation boundary.')
replace('Provides accessible React SVG icons used across the interface.','Provides SVG icons. Accessible names, decorative hiding and keyboard behaviour remain the application’s responsibility.')
replace('Calculates and displays text differences for requirements and code review.','Calculates text differences; the interface renders the comparison, file states and accessible review controls.')
replace('proposed batch completion ≤5 minutes','proposed batch completion ≤5 minutes')
replace('with a 60-day virtual follow-up window including any required lag.','with the owner-approved virtual follow-up window (60 simulated days is proposed), including any required lag.','RES-OCASES')
replace('A >5 percentage-point drop','A proposed >5 percentage-point drop','RES-OPERATIONS')
replace('Approve cleaned Japan baseline, selected 58 cases and differences','Approve the cleaned Japan baseline, applicability of all 58 original cases and permitted differences','RES-DECISIONS')
append('RES-DECISIONS',p('EA/application ownership and funding: Calvin and Priscilla must obtain a named accountable technical owner and the POC DPC/funding route through MetLife. The 11 November Tech Connect records escalation to Piyush; it does not record resolution. Business document ownership does not satisfy this deployment dependency.'))
record('RES-DECISIONS','High','EA/application technical ownership and funding could be lost among generic owner dependencies.','Made the Tech Connect deployment blocker explicit, with coordinators and no invented assignee or approval.')

# One canonical explanation for repeated operational and simulation topics.
ALIASES={
 'SAD-POC-REVIEW':'TDD-CHANGE-REVIEW',
 'SAD-08':'TDD-09',
 'SAD-OPERATING-BOUNDARY':'TDD-REGIONAL-HANDOVER',
 'TDD-SUMMARY':'TDD-01',
 'TDD-CONTROL-FLOW':'SAD-WORK',
 'TDD-PENDING':'RES-DECISIONS',
 'TDD-SIMULATION-CASES':'RES-OCASES',
}
# Preserve the unique general simulation procedure when consolidating its case list.
append('RES-OCASES',p('For every case, rank proposed changes by impact, effort and cost with assumptions. After human approval, produce a versioned candidate and replay the same scenarios. Record before/after measures, regressions and the accept/reject decision. Keep or restore the baseline on regression; an observed case is not a demonstrated business gain.'))
append('TDD-09',p('Supporting component/configuration notes enable MetLife’s architecture, security and formal testing processes. Distinguish working functions from draft approaches and assign every unresolved dependency an owner and next action. A repeatable POC proves only its selected cases, not regional production readiness or live conversion uplift.'))
append('TDD-01',p('The delivery comprises a browser workspace and API; a shared agent workflow with guardrails and evaluators; PostgreSQL and Blob storage; and isolated generated-application execution. MetLife provides approved development services and retains formal acceptance and subsequent production delivery. '+link('TDD-NEW','Component responsibilities')+' explain the interaction and '+link('TDD-TRACE','requirement traceability')+' identifies the evidence.'))
for old,new in ALIASES.items():
    assert soup.find(id=old) and soup.find(id=new)
    soup.find(id=old).decompose()
    record(old,'Medium','Repeated a topic already defined elsewhere in the master.',f'Consolidated into {new}; preserved unique handover and simulation detail and redirected all references.')

# Place design/implementation details beside the corresponding contracts.
MOVES={
 'SAD-POC':['RES-CAPABILITIES','RES-APP-FLOW'],
 'SAD-REGIONAL':['RES-REGIONAL'],
 'SAD-08':[],
 'TDD-SCHEMA':['SAD-DB-FIELDS','SAD-DB-RUN-FIELDS'],
 'TDD-NEW':['RES-PERSONAS'],
 'TDD-REVIEWS':['RES-REVIEWS'],
 'TDD-STAGE-RULES':['RES-UPGRADES','RES-PAUSE','RES-TRIGGERS'],
 'TDD-EXTERNAL-CONTRACT':['RES-CONNECTORS','RES-OUTCOMES'],
 'TDD-MODEL':['RES-MODELS','RES-AI-PLAN'],
 'TDD-PERMISSIONS-2':['RES-ROLES'],
 'JAPAN-capabilities-3':['RES-JAPAN','RES-METRICS','RES-SIMULATION','RES-OCASES'],
 'TDD-RETENTION-CLASSES':['RES-DATA'],
 'TDD-OPS':['RES-STACK','RES-OPERATIONS','RES-HARNESS'],
 'TDD-CHECKS-3':['RES-SAFETY','RES-TESTS'],
 'TDD-DEPENDENCIES-DELIVERY':['RES-DEPENDENCIES'],
 'PRD-LANGUAGE-ACCESS':['RES-DISCOVERY'],
 'PRD-REGIONAL-PLATFORM':['RES-REUSE','RES-EXTENSION'],
}
for anchor,ids in MOVES.items():
    for id in ids:
        node=soup.find(id=id).extract();soup.find(id=anchor).insert_after(node);anchor=id
record('MASTER-contents','Medium','Engineering and market details were detached in a catch-all gap appendix.','Moved detailed topics into their business/product/architecture/technical context. Removed the gap overview; integrated acceptance, delivery and evidence into the four parts, with approvals beside their requirements.')

# Canonical references use internal links, never a second HTML document.
for a in soup.select('a[href^="#"]'):
    target=a['href'][1:]
    if target in ALIASES:a['href']='#'+ALIASES[target]
for old,new in ALIASES.items():replace(old,new)
replace('in the next page','in the referenced section')
replace('on the next page','in the referenced section')
replace('in the following pages','in the linked sections')
replace('on the previous page','in the delivery-boundary section')
replace('The following pages add','The linked sections add')
replace('The next page explains','The exclusion register explains')
replace('September parent requirements and later detailed acceptance requirements retain their own origins; neither status demonstrates delivery of the other.','Parent and detailed requirements retain their own recorded origins; neither status demonstrates delivery of the other.')

# A reader-friendly, accurate data-path diagram complements the platform architecture.
flow='''<figure class="refinement-flow"><div class="flow-grid">
<div><b>01 · Mock input</b><span>Approved fixture and contract<br>Source and consent references</span></div>
<div><b>02 · Validate and route</b><span>Schema, identity and permission<br>Hold missing or ambiguous input</span></div>
<div><b>03 · Draft and review</b><span>Approved facts; optional MetIQ grant<br>Human decision for the exact version</span></div>
<div><b>04 · Schedule and recheck</b><span>Persist due work and stable operation ID<br>Recheck permission before action</span></div>
<div><b>05 · Simulate and hand off</b><span>Mock action; supplied scores only<br>One accountable advisor/owner</span></div>
<div><b>06 · Record and evaluate</b><span>Versioned events and outcome<br>Replay evidence, not live uplift</span></div>
</div><figcaption>Read in numbered order. Rejected, stale or uncertain inputs hold the dependent step. Resumption requires current authority and reconciled state; no live business-system connection is present.</figcaption></figure>'''
append('RES-APP-FLOW',flow)
record('RES-APP-FLOW','Medium','The generated-application flow was described only in dense prose.','Added a numbered, explained data-path figure with human review and failure handling; retained the platform/runtime separation.')

# Document labels stay V0.2; section numbering and page references are regenerated.
apply_clean_layout(soup)
record('PRD-03','Medium','Dense cards and status panels required small text and repeated decoration.','Converted business capability and scope catalogues into readable tables while retaining each feature and delivery status.')
replace('Appendix A · Agent technical matrix','Agent technical matrix')
replace('Appendices · agents, scenarios and tools','Technical reference · agents, scenarios and tools')

for appendix_id,letter,description in [
    ('INFRA-appendix','A','Hosting, services and permissions for the platform and its generated application. MetLife confirms provisioning and access before dependent work.'),
    ('OOS-appendix','B','One exclusion register for all four parts, including product removals, decision attribution and business-owner agreement.')]:
    c=content(appendix_id)
    for el in list(c.children):
        if getattr(el,'name',None) and not el.get_text(strip=True):el.decompose()
    c.insert(0,frag(f'<p class="appendix-label">Appendix {letter}</p>'))
    c.append(frag(f'<div class="appendix-description">{description}</div>'))
    soup.find(id=appendix_id)['class'].append('refined-appendix-cover')

apply_japan_scope(soup)
integrate_parts(soup)
add_part_glossaries(soup)
apply_brd_clarity(soup)
apply_prd_clarity(soup)

parts=[('MASTER-cover','Front matter','0'),('BRD-cover','Business Requirements','1'),('PRD-cover','Product Requirements','2'),('SAD-cover','Solution Architecture and Infrastructure','3'),('TDD-cover','Technical Design','4'),('INFRA-appendix','Infrastructure Requirements','A'),('OOS-appendix','Out-of-Scope Register','B')]
page_nodes=soup.select('main > section.page')
part_by_start={x[0]:x for x in parts};current=parts[0];counts={};sections={}
for node in page_nodes:
    if node['id'] in part_by_start:current=part_by_start[node['id']]
    _,label,code=current;node['data-part-label']=label;node['data-part-code']=code
    if node.select_one('.master-eyebrow'):node.select_one('.master-eyebrow').decompose()
    if node['id'].endswith('-cover') or node['id'].endswith('-contents') or node['id'].endswith('-appendix') or node.get('data-part-contents') or code=='0':continue
    counts[code]=counts.get(code,0)+1;section=f'{code}.{counts[code]:02}'
    sections[node['id']]=section;node['data-section']=section
    eyebrow=soup.new_tag('p',attrs={'class':'refinement-eyebrow'});eyebrow.string=f'{section}  /  {label}'
    kicker=node.select_one('.bc-kicker')
    if kicker:kicker.string=section+' / '+kicker.get_text()
    else:node.select_one('.content').insert(0,eyebrow)

# The master directory and detailed part contents are regenerated after refinement.
for a in soup.select('a[href^="#"]'):
    target=a['href'][1:]
    if a.get_text(strip=True)==target and target in sections:
        a.string='§'+sections[target]
        a['title']=soup.find(id=target).select_one('h1').get_text(' ',strip=True)

# These totals are set by the render pass after any layout-driven continuations.
for a in soup.select('.master-toc > a'):
    if a['href']=='#RES-START':
        a.h2.string='Acceptance and Decisions'
        a.p.string='Appendix D · V0.2 · Measures, delivery and outstanding decisions'
for pnode in soup.select('#MASTER-contents .master-toc p'):
    pnode.string=re.sub(r' · (?:\d+ retained pages · )?Pages? \d+(?:–\d+)?','',pnode.get_text())
replace('Gap Resolution and Acceptance','Acceptance and Decisions')

style=soup.new_tag('style',id='refined-publication-style')
style.string=(ROOT/'source/refined_publication.css').read_text()
soup.head.append(style)
apply_v24_design(soup)
apply_clean_layout(soup)
add_overview_pages(soup)
build_contents(soup)
apply_visual_consistency(soup)
DEST.mkdir(exist_ok=True)
(DEST/(NAME+'.html')).write_text(str(soup))
(DEST/'review/Refinement_Changes.json').write_text(json.dumps(changes,indent=2))
manifest={'source':str(SOURCE),'original_sha256':original_hash,'output':NAME+'.html','version':'0.2','source_pages':len(BeautifulSoup(SOURCE.read_text(), 'html.parser').select('main > section.page')),'logical_pages':len(soup.select('main > section.page')),'removed_duplicate_sections':ALIASES,'section_numbers':sections,'moves':MOVES,'review_date':'2026-11-12'}
(DEST/'review/Refinement_Manifest.json').write_text(json.dumps(manifest,indent=2))
assert sha256(SOURCE.read_bytes()).hexdigest()==original_hash
print(f'{NAME}.html: {manifest["logical_pages"]} logical pages; {len(changes)} changes; original preserved.')
