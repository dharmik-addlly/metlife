"""Editorial reconciliation of the sign-off suite; no delivery approvals are inferred."""
from html import escape
from bs4 import BeautifulSoup
from blueprint_completion import body, p, table, note

VERSIONS={'BRD':'0.4','PRD':'0.7','SAD':'0.4','TDD':'0.4'}
MASTER_VERSION='0.2'
OMITTED={
 'PRD':{'PRD-platform-scope':'OOS-PRD-platform-scope','PRD-scope':'OOS-PRD-scope','PRD-business-scope':'OOS-PRD-business-scope','PRD-removals':'OOS-PRD-removals'},
 'SAD':{'SAD-LIMITS':'TDD-PROFILE'},
}
# Each replacement narrows ambiguous wording to the already agreed POC boundary.
PATCHES={
 'BRD-REGIONAL':{'Additional markets require a separate scope decision.':'Japan and India portability tests are included. Further market delivery and new regional installations require separate decisions.'},
 'BRD-05':{'QA, UAT, all remaining testing and required approvals':'Formal QA/UAT, acceptance and downstream approvals', 'Record pass, fail or not demonstrated.':'Record passed, failed or untested, with reasons for untested cases.'},
 'BRD-IMPROVEMENT':{'pass / fail / not demonstrated':'passed / failed / untested'},
 'PRD-summary':{'no live connections or score calculation.':'no live market-system connections or score calculation.'},
 'PRD-scope':{
  'No live POC inference.':'No live scoring or propensity API calls.',
  'No live CRM, LMS/AMS, sales, messaging, API, database or feed connections or tests against live systems.':'No live market-system connections: CRM, LMS/AMS, sales, messaging, databases or feeds. Approved platform-service APIs remain permitted.',
  'Each additional installation requires its own scope and activation approval.':'Japan/India portability is included; new regional installations need separate activation approval.',
 },
 'SAD-SCOPE':{'Additional markets require separate scope.':'Japan/India portability is included; further market delivery requires separate scope.'},
 'SAD-POC-REVIEW':{'live customer contact and autonomous deployment remain excluded.':'live customer contact and unapproved deployment remain excluded. Controlled automated sandbox deployment follows configured gates and required checks.'},
 'SAD-SANDBOX':{'Approved container or OS isolation;':'Approved AKS workload isolation for the hosted POC;'},
 'SAD-08':{'QA, UAT, all remaining testing, live integrations':'formal QA/UAT, downstream testing, live integrations', 'passed, failed and not-demonstrated cases':'passed, failed and untested cases'},
 'TDD-01':{'If documents conflict, the BRD and PRD decide the scope. Track approval separately.':'The BRD defines business needs; the PRD defines delivery scope and status. Technical designs implement that scope and cannot expand it. Record unresolved decisions explicitly.'},
 'TDD-04':{},
 'TDD-STAGE-CONTRACT':{'MetLife confirms receipt of the complete package and can begin its required QA/UAT and acceptance processes.':'MetLife confirms receipt. Pre-handover checks may use the 58-case pack; formal MetLife QA/UAT and acceptance remain separate after handover.'},
 'TDD-EVALUATION':{'case_id, status (passed / failed / blocked / not_run), expected, actual, safe evidence references, start/end UTC, runner, defect and retest references.':'case_id, technical status (passed / failed / blocked / not_run), expected/actual, evidence, timing, runner and defects. For the 58-case UAT register, map blocked/not_run to untested with a reason; retain the technical status.'},
 'TDD-DELIVERY-ADAPTERS':{
  'Pipeline / registry · conditional':'Sandbox pipeline / registry',
  'Approved pipeline ID, POC build SHA and config hash → job ID, result and locked image hash. On timeout read that job; never deploy an unconfirmed hash.':'Approved sandbox pipeline ID, POC build SHA and config hash → job ID, result and locked image hash. Qualify this required deployment route; on timeout reconcile the job before retry.',
  'Two-way Boards updates and automatic development merges are not confirmed. Decide whether this POC needs them. If not, use manual references and keep automation off.':'Sandbox CI/CD is required; endpoint, identity and permissions need qualification. Two-way Boards updates and automatic development merges are separate pending decisions; keep those optional automations off until agreed.',
 },
 'TDD-SANDBOX':{
  'Each build or generated-POC execution uses a dedicated AKS Job in its regional development namespace.':'Build/test runs use AKS Jobs; the reviewer-facing POC uses a restricted long-running AKS workload with separate runtime credentials and approved persistent storage.',
  'Read-only POC build mount plus emptyDir work and tmp volumes. No hostPath, Docker socket, privileged mode or writable platform volume. Writable storage is removed after evidence upload.':'Read-only build inputs and bounded temporary volumes. No hostPath, Docker socket or platform mounts. Reviewer POC data uses approved persistent storage; temporary cleanup requires recorded owner authority.',
  'Lifecycle':'Build/test lifecycle',
  'activeDeadlineSeconds=1800, terminationGracePeriodSeconds=15 and ttlSecondsAfterFinished=3600. Cancellation sends TERM, waits 15 seconds, sends KILL to the process group and confirms pod termination.':'Build/test jobs: activeDeadlineSeconds=1800 and terminationGracePeriodSeconds=15. Enable TTL cleanup only under an owner-approved policy. Cancel with TERM, then KILL after the grace period; confirm stop. Reviewer workloads remain for the agreed review window.',
  'Run locked approved hash only. No latest tag. Delete working volumes, short-lived credentials and network grants after success, failure or cancellation; retain only authorised evidence references.':'Use an approved immutable hash. Revoke temporary credentials/grants when a run ends. Delete temporary volumes only under recorded owner approval and after evidence is saved; preserve reviewer data, persistent volumes and held evidence until authorised deletion.',
 },
 'TDD-08':{'Local accounts are approved only for the POC environment.':'Local accounts are proposed only for the POC; MetLife must authorise their use before access is enabled.'},
 'TDD-MODEL':{'Allow up to 100,000 input tokens and 16,000 output tokens per call, or the lower MetIQ limit. Stop a call after 120 seconds. Retry a temporary failure at most twice. Allow one format correction within the same time limit.':'Use the shared development operating profile (TDD-PROFILE), including lower MetIQ limits, call deadlines, retries and format repair. Bind the qualified profile version to each call.'},
 'TDD-OPS':{
  'Diagnostics 30 days and development evidence 90 days, subject to records rules and holds.':'Use the approved class schedule; the shared profile’s retention periods remain proposals until owner approval.',
  'acknowledge within 30 minutes during the agreed development support window.':'proposed acknowledgement within 30 minutes during the agreed development support window; confirm the owner and response target before activation.',
 },
 'TDD-MILESTONES':{'AIAE handover: 31 December 2026.':'Planned AIAE handover: 31 December 2026.'},
 'TDD-GANTT':{'AIAE handover: 31 December 2026.':'Planned AIAE handover: 31 December 2026.'},
 'TDD-PENDING':{'AIAE handover: 31 December 2026.':'Planned AIAE handover: 31 December 2026.'},
 'TDD-SUPPORT':{
  'For 10 business days after package receipt, AIAE corrects reproducible defects against the agreed request and handover POC build, then supplies a new identified package and affected development-check results.':'Proposed service window: 10 business days after receipt, subject to the agreed handover support terms. Correct reproducible defects against the accepted request/build; provide a new package and affected check results.',
  'New features, changed business rules, live integrations, enterprise setup, production support and defects in modified downstream code require a separate agreement.':'Vendor work on new scope, live integration, enterprise setup, production support or modified downstream code needs separate agreement. This does not disable MetLife’s independent use of the handed-over platform to revise its generated code.',
  'The window closes when its date expires or agreed defects reported during the window are resolved. Known unresolved items remain in the final manifest.':'The reporting window ends on the agreed date. Resolve or explicitly disposition timely reported, in-scope defects under the support agreement; expiry alone does not erase an accepted defect. Retain open items in the manifest.',
 },
 'TDD-BENCHMARK':{'Proposed target: ≥8/10 first-pass tasks, all critical cases passed and no unresolved critical/high finding.':'Apply the proposed qualification target in PRD-BASELINE-DECISIONS; record its approval before execution.'},
 'TDD-AGENT-MATRIX-1':{'Core and Light identify the approved MetIQ model route.':'Core and Light identify route classes that require MetIQ qualification and approval.'},
 'TDD-AGENT-MATRIX-3':{'Templates only; no apply/deploy':'Prepares templates; approved pipeline identity deploys to sandbox. No enterprise provisioning.'},
 'TDD-AGENTS-RUNTIME':{'No apply/destroy, deployment or policy waiver.':'The review agent has no apply/destroy, deployment or waiver authority; an approved pipeline performs sandbox deployment.'},
 'INFRA-AIAE':{
  'Traces agent steps and model outputs to diagnose errors and evaluate quality.':'Development diagnostics only. Trace content requires regional/data approval; otherwise retain safe version IDs and metrics.',
  'Collects service logs and metrics; alerts the team to failures.':'Collects development-sandbox logs and metrics; production monitoring is excluded.',
 },
}
FULL_PAGES={
 'TDD-COST-CONTROL':('Usage limits and MetLife cost reporting',body(
 p('AIAE enforces approved execution and service-usage limits and exports technical consumption records. MetLife performs budgeting, funding approval, timesheet collection and financial reporting in its existing systems; those product features remain excluded.')
 +table(['Control','Implementation and owner'],[
 ('Funding and estimate','MetLife Budget Owner approves rates, allocations and funding outside AIAE. No budget-approval UI or timesheet feature is introduced.'),
 ('Execution allowance','Platform/MetIQ owners configure approved per-task and service allowances. Warn at 80% and pause new chargeable work at 100% of the configured allowance; monetary calculation needs approved rates.'),
 ('Retries and recovery','Count calls, tokens, runtime and retries across worker restarts. Do not reset consumed allowances or bypass a provider limit.'),
 ('AIAE usage output','Export version-bound calls/tokens, compute/storage usage, retries and rework identifiers. Do not collect human timesheets or treat missing provider usage as zero.'),
 ('MetLife financial report','MetLife combines technical exports with people hours and approved rates to report forecast, actual cost, variance and cost per accepted task/POC.'),
 ('At a limit','AIAE checkpoints and pauses the affected work. MetLife records any funding decision; authorised service owners apply a revised configuration before resumption.')])
 +note('Scope and evidence','Technical safeguards are not a budget-management product module. Rates, named owners and approved amounts remain pending until MetLife supplies them. Measurement definitions are maintained in BRD-MEASUREMENT.'))),
}
# Repeated explanatory paragraphs belong on the first page of each register.
CONTINUATIONS={
 **{f'TDD-TRACE-PLATFORM-{i}':'TDD-TRACE-PLATFORM-1' for i in range(2,6)},
 'TDD-PERMISSIONS-2':'TDD-PERMISSIONS',
 'TDD-RISKS-2':'TDD-RISKS-1',
 **{f'TDD-AGENT-MATRIX-{i}':'TDD-AGENT-MATRIX-1' for i in range(2,5)},
 'TDD-CHECKS-2':'TDD-CHECKS','TDD-CHECKS-3':'TDD-CHECKS',
 **{id:'PRD-REGIONAL-PLATFORM' for id in ['PRD-CONTEXT-PACKAGE','PRD-PLATFORM-JOURNEYS','PRD-PLATFORM-CHANGE','PRD-PLATFORM-OPERATIONS']},
}

def revise_body(id, html):
 soup=BeautifulSoup(html,'html.parser')
 for node in list(soup.find_all(string=True)):
  text=str(node)
  for before,after in PATCHES.get(id,{}).items():text=text.replace(before,after)
  if id=='TDD-01':text=text.replace('AIAE handover · 31 December 2026','Planned AIAE handover · 31 December 2026')
  if text!=str(node):node.replace_with(text)
 if id in CONTINUATIONS:
  target=CONTINUATIONS[id]
  intro=soup.select_one('p')
  if intro:
   intro.clear();intro.append('Continued. ')
   a=soup.new_tag('a',href='#'+target);a.string='Definitions and evidence rules';intro.append(a);intro.append(' apply to this register.')
  if id in ['TDD-PERMISSIONS-2','TDD-RISKS-2']:
   for element in soup.select('.completion-note'):element.decompose()
  if id.startswith('TDD-AGENT-MATRIX-'):
   for element in list(soup.select('aside')):
    if 'Retry and stopping rule' in element.get_text():element.decompose()
   for element in soup.select('h2,h3'):
    if element.get_text(strip=True)=='Retry and stopping rule':
     following=element.find_next_sibling('p')
     if following:following.decompose()
     element.decompose()
 if id=='PRD-status':
  paragraph=soup.select_one('.prd-small')
  if paragraph and 'September parent requirements' not in paragraph.get_text():paragraph.append(' September parent requirements and later detailed acceptance requirements retain their own origins; neither status demonstrates delivery of the other.')
 return str(soup)

def apply_pages(pages):
 result=[]
 for id,title,html in pages:
  if id in FULL_PAGES:title,html=FULL_PAGES[id]
  result.append((id,title,revise_body(id,html)))
 return result

AUDIT={
 'review':'Conflicts and redundancy review, 12 November 2026',
 'master_version':MASTER_VERSION,
 'resolved':[
  'Japan and India portability included; further markets and additional regional activation require separate decisions.',
  'Live market-system APIs excluded; approved platform services and qualified MetIQ use are permitted.',
  'Configured sandbox CI/CD required; work-item sync and auto-merge remain separate pending decisions.',
  'Build/test jobs are time-limited; reviewer-facing POCs use separate longer-lived workloads and approved persistent storage.',
  'Temporary cleanup requires recorded owner authority; persistent data and held evidence need separate deletion authority.',
  'AIAE exports technical usage; MetLife owns budgets, timesheets and financial reporting.',
  'UAT results have three states; blocked/not_run technical results map to untested with reasons.',
  'Retention, local-account activation, response targets and support terms require their stated approvals.',
  'Independent generated-code changes remain a platform capability; additional vendor support is a separate service scope.',
 ],
 'consolidated':{'scope_register':'Appendix B, one copy','operating_profile':'TDD-PROFILE, one copy','continued_registers':'Definitions and common instructions on the first page; continued pages link back'},
 'preserved':'Unique requirements, decisions, evidence fields, exclusions and diagrams; no missing approval or result is invented.',
}
