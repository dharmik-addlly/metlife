"""Publish current implementation decisions without rewriting the historical baseline."""
from pathlib import Path
from html import escape
import hashlib, json
from bs4 import BeautifulSoup
from content import table, p, note

DECISIONS = [
 ('TD-01','Versioned stage outputs','TDD-STAGE-CONTRACT','DEP-08','AIAE Engineering'),
 ('TD-02','SQLite limits for generated POCs','TDD-DATA','DEP-10','AIAE + MetLife Data'),
 ('TD-03','Controlled database migrations','TDD-05','DEP-12','AIAE + database owner'),
 ('TD-04','Reliable publication of files to Blob','TDD-FILES','DEP-02','AIAE + MetLife Platform'),
 ('TD-05','Prevent actions by an expired worker','TDD-07','DEP-05','AIAE Engineering'),
 ('TD-06','Recover after uncertain service calls','TDD-07','DEP-05','AIAE + destination owner'),
 ('TD-07','Record generated files and code changes','TDD-GENERATION','DEP-03','AIAE Engineering'),
 ('TD-08','Configurable reviews and returned decisions','TDD-REVIEWS','DEP-04','AIAE + project owner'),
 ('TD-09','Rules for candidate readiness','TDD-EVALUATION','DEP-18','AIAE + QA'),
 ('TD-10','MetIQ connection and output validation','TDD-MODEL','DEP-01','AIAE + MetIQ owner'),
 ('TD-11','Separate platform and POC handover packages','TDD-09','DEP-20','AIAE + receiving team'),
 ('TD-12','Saved workspace state and progress','TDD-UI','DEP-15','AIAE frontend/API'),
 ('TD-13','Permitted Git and pipeline operations','TDD-DELIVERY-ADAPTERS','DEP-09','AIAE + repository/process owners'),
 ('TD-14','Validated tool requests and policy checks','TDD-TOOL-CONTRACT','DEP-06','AIAE + Security'),
 ('TD-15','Agreed runtime limits','TDD-PROFILE','DEP-13','AIAE + Platform/MetIQ'),
 ('TD-16','Compatible releases and rollback','TDD-RELEASE','DEP-11','MetLife DevSecOps + AIAE'),
 ('TD-18','Source withdrawal and authorised deletion','TDD-RETENTION','DEP-14','MetLife Data/Records + AIAE'),
]
CHECKS = [
 ('V-01','Access isolation','TDD-08','DEP-15','Forged project/version/object IDs and revoked grants are denied on read, stream, download and execution; no side effects.'),
 ('V-02','Artifact contracts','TDD-STAGE-CONTRACT','DEP-08','Reject malformed, extra, unsupported-major-version, stale and cross-project inputs; valid current artifacts proceed.'),
 ('V-03','Schema and mapping','TDD-DATA','DEP-10','Fresh/upgrade schema agree, invalid FK and mapping inputs fail, restart persists data, reset uses the named fixtures.'),
 ('V-04','Queue and replay','TDD-07','DEP-05','Concurrent identical submit produces one run; only one claim acts; duplicate/reordered replay does not repeat business work.'),
 ('V-05','Uncertain effects','TDD-DELIVERY-ADAPTERS','DEP-05','Timeout after a successful destination write reconciles to one result; stale claim and revision conflict cannot overwrite it.'),
 ('V-06','Blob publication','TDD-FILES','DEP-02','Faults at every DB/Blob boundary expose no partial-ready artifact; retries reconcile hashes and scope once.'),
 ('V-07','New application','TDD-GENERATION','DEP-03','Generate new permitted files from an approved template, migrate, start and pass valid/invalid mapped input cases from a clean environment.'),
 ('V-08','Human edits','TDD-06','DEP-03','A changed human-owned or hash-mismatched file stops generation without losing data; approved rebaseline affects only permitted files.'),
 ('V-09','Reviews','TDD-REVIEWS','DEP-04','Different POC plans, disabled optional review, reassignment, stale decision and missing MetLife outcome all follow configured dependency rules.'),
 ('V-10','Workspace','TDD-UI','DEP-15','Reload/reconnect recovers state without duplicate submit; stale forms and unsafe HTML are rejected; keyboard/error flows are usable.'),
 ('V-11','Tool and runtime denial','TDD-SANDBOX','DEP-06','Injection, unknown commands, path escapes, unavailable policy and unlisted destinations are denied; permitted commands still work.'),
 ('V-12','Secrets and cancellation','TDD-SANDBOX','DEP-07','Generated process cannot read platform secrets; errors/traces redact data; revocation applies; cancellation stops descendants and remote jobs.'),
 ('V-13','Evaluation','TDD-EVALUATION','DEP-18','Failed/not-run mandatory cases hold readiness despite a positive judge. Changed candidate makes prior checks stale.'),
 ('V-14','Japan reference','TDD-BUSINESS-CHECKS','DEP-17','Selected business/language cases match locked expectations; compare fixture groups against owner-agreed fairness rules. Supplied scores stay unchanged and all contact remains simulated.'),
 ('V-15','MetIQ','TDD-MODEL','DEP-01','Qualified route handles valid/invalid output, schema/tool requests, expiry, denial, quota, interruption and timeout; no provider bypass.'),
 ('V-16','Deployment','TDD-INFRA','DEP-11','Installed digests/config/schema agree; dependency readiness, permitted routes and worker synthetic smoke pass.'),
 ('V-17','Rollback','TDD-RELEASE','DEP-12','Drift and incompatible migration stop activation; compatible restore/forward-fix is repeatable; no stale writer publishes.'),
 ('V-19','Restore','TDD-RECOVERY','DEP-14','Restore DB/checkpoint/Blob together; verify hashes, pending effects, permissions and deleted-source handling; measure against agreed RPO/RTO.'),
 ('V-20','Retention','TDD-RETENTION','DEP-14','Withdrawal denies derived reads, legal hold prevents purge, authorised purge is recorded and backup restore cannot resurrect access.'),
 ('V-21','Handover','TDD-09','DEP-20','Independent recipient verifies all file digests and clean setup, repeats agreed cases and records missing/blocked parts distinctly.'),
 ('V-22','Limits and capacity','TDD-PROFILE','DEP-13','Boundary/load cases prove distributed caps, bounded output, durable attempts/deadlines and no automatic limit increase.'),
]
# Explicit disposition groups cover every historical page once, including excluded/future material.
COVERAGE_GROUPS = [
 (list(range(1,6))+[149,150,151],'Historical navigation / terminology','TDD-01','Preserve reference; no implementation feature.'),
 ([6,7,8,9,10,19,23,24,50,51],'Business reference and selected POC validation','TDD-BUSINESS-CHECKS','BRD gives journey context; PRD selects scope. Japan inputs and results remain unconfirmed.'),
 ([11,12,13,44,65,66,67,68,69,70,72,123,126,140,141],'Reviews and handover','TDD-REVIEWS','Use configurable checkpoints and actual MetLife process results; no fixed mandatory roster or new approval module.'),
 ([14,33,34,35,36,37,38,39,40,41,42,43,46,55,122,124],'Engineering delivery','TDD-GENERATION','Implement selected request with exact-candidate checks. Enterprise merges/deployment remain MetLife-owned.'),
 ([15,16,17,18],'Scope reconciliation','TDD-NEW','Current PRD overrides historical exclusions/inclusions: dynamic forms, campaign drafts and agent-led intake/routing allowed; chatbots, conversational AI, D2C intake/routing and automated architecture generation excluded.'),
 ([20,74,75,76,117,118,119,120,121],'Human changes and failure recovery','TDD-06','Apply only authorised changes; recovery needs destination reconciliation and evidence.'),
 ([21,47,48,111,112,125,129],'Future monitoring / improvement','TDD-NEW','No platform self-improvement, live-market monitoring or proven outcome-uplift claim. A separate PRD demonstration may simulate business-process improvement using approved Japan test data, human review and baseline/candidate comparison.'),
 ([22,25,26,27,28,29,30,31,32,62],'Architecture and regional deployment','TDD-INFRA','Architecture is owned by SAD. Reuse only approved data-free patterns; each additional installation requires separate scope.'),
 ([45,52],'Context, platform data and saved state','TDD-05','Design the platform records, migrations, scoped artifacts and durable events; historical table counts are not build requirements.'),
 ([49,60,61,64,113,114,115,116,127,130,143,144,145,146],'Controls and evaluation','TDD-EVALUATION','Retain applicable controls; qualify selected checks/roles. Historical evaluator counts, routes and numeric caps are proposals, not verified features.'),
 ([53,54],'Delivery-tool automation','TDD-DELIVERY-ADAPTERS','Adapter applicability and routes remain open. No assumed two-way sync, auto-merge or automated ITSM.'),
 ([56,57,58,63,79,147,148],'Enterprise dependencies','TDD-TOOL-CONTRACT','MetLife supplies required routes and process outcomes. Excluded identity/provisioning/process product features are not added to AIAE.'),
 ([59],'Generated POC safeguards','TDD-BUSINESS-CHECKS','Apply R01–R08 only to selected mock/test behaviour; rules and expected cases come from MetLife.'),
 ([71,134,135,136,137,138],'Access, privacy and records','TDD-RETENTION','Implement scoped engineering records and permitted data; enterprise audit module excluded. Retention and detector choice remain open.'),
 ([73],'Future production activation','TDD-09','MetLife responsibility after handover; not AIAE current delivery.'),
 ([77,78,80,81,82,83,139,142],'Readiness, schedules and risks','TDD-DEPENDENCIES','Use current open dependency register. Historical dates, budgets and acceptance targets are not confirmed commitments.'),
 ([84,85,86,87,88,89,90,91,93,95,96,97,98,99,100,101,102,103,104,105,106,107,108,109,110],'Agent responsibilities','TDD-AGENT-MAP','Use only task-required roles and typed outputs. Templates/checks do not grant enterprise provisioning; roles are not separate services.'),
 ([92,94],'Architecture generation agents','TDD-NEW','Automated system/enterprise architecture generation and its dedicated review workflow are excluded. POC data design and component notes remain permitted.'),
 ([128,131,132],'Toolchain and technical readiness','TDD-CHECKS','Qualify actual versions and selected checks; package presence and written targets are not passing evidence.'),
 ([133],'Language activation','TDD-BUSINESS-CHECKS','English workspace / Japan validation baseline; owner-approved glossary, native review and fixture cases remain necessary.'),
]
STYLE='''*{box-sizing:border-box}body{margin:0;background:#eaf1f5;color:#163d53;font:15px/1.5 Arial,sans-serif}main{max-width:1140px;margin:28px auto;padding:0 20px}.page{background:white;padding:36px;margin:0 0 24px;border-top:5px solid #128982;border-radius:4px}h1{font-size:30px;line-height:1.15;margin:0 0 20px}h2{font-size:21px;margin:24px 0 12px}p{margin:0 0 14px}a{color:#087abd}table{width:100%;border-collapse:collapse;margin:16px 0 22px;table-layout:fixed}th,td{padding:11px;border-bottom:1px solid #d7e4ea;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#103f59;color:white}tr:nth-child(even){background:#f1f7f9}th:first-child{width:28%}#blueprint-assessment th:nth-child(2){width:12%}#blueprint-assessment th:nth-child(3){width:60%}.suite-note{padding:16px;border-left:4px solid #c58a22;background:#fff7e7;margin:18px 0}.suite-note p{margin-bottom:0}.eyebrow{color:#087abd;font-weight:bold;font-size:12px;letter-spacing:.07em;text-transform:uppercase}.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}.flow div{border-top:3px solid #087abd;background:#edf6fb;padding:15px}.flow b{display:block}.flow span{font-size:13px}input{padding:12px;width:100%;max-width:500px;border:1px solid #8daebd;border-radius:3px}code{overflow-wrap:anywhere}nav{display:flex;gap:18px;flex-wrap:wrap;margin:0 0 20px}@media(max-width:650px){main{padding:0 8px}.page{padding:22px 14px}h1{font-size:26px}th,td{padding:7px;font-size:12px}.flow{grid-template-columns:1fr 1fr}}@page{size:A4;margin:0}@media print{body{background:white;font-size:10.5pt}main{margin:0;padding:0;max-width:none}.page{width:210mm;min-height:297mm;margin:0;padding:15mm 17mm;border:0;border-top:2mm solid #128982;border-radius:0;break-after:page}h1{font-size:24pt}h2{font-size:15pt}th,td{padding:2.8mm;font-size:10pt;line-height:1.4}p{line-height:1.4}.flow{gap:3mm}.flow div{padding:3mm}nav,input{display:none}}'''

def doc(title,body):return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+escape(title)+'</title><style>'+STYLE+'</style></head><body><main>'+body+'</main></body></html>'
def page(title,body,id):return '<section class="page" id="'+id+'"><p class="eyebrow">AIAE · Current implementation design</p><h1>'+title+'</h1>'+body+'</section>'
def ref(anchor,base='../'):return f'<a href="{base}04_AIAE_Technical_Details.html#{anchor}">{anchor}</a>'

def write_review(root,out):
 tdd=BeautifulSoup((out/'04_AIAE_Technical_Details.html').read_text(),'html.parser')
 dependencies=[];assumptions=[]
 for anchor in ['TDD-DEPENDENCIES','TDD-DEPENDENCIES-DELIVERY','TDD-DEPENDENCIES-INPUTS']:
  for tr in tdd.find(id=anchor).select('tbody tr'):
   cells=[x.get_text(' ',strip=True) for x in tr.find_all('td')]
   if not cells:continue
   ident=tr.get('data-record-id','')
   if ident.startswith('DEP-'):
    dependencies.append({'id':ident,'title':cells[0],'status':'Open','owner':cells[1] if len(cells)==3 else 'Named owner pending; see closure','closure':cells[-1],'section':anchor,'evidence':None})
   elif ident.startswith('A-'):assumptions.append({'id':ident,'assumption':cells[0],'resolution':cells[1],'status':'Unconfirmed'})
 # DEP-21 is also the owner of A-02, but appears only once as a dependency row.
 assert {x['id'] for x in dependencies}==({f'DEP-{i:02}' for i in range(1,22)}-{'DEP-19'})
 ps=BeautifulSoup((out/'references/original_blueprint/AIAE_Regional_Platform_Blueprint_V0.1.html').read_text(),'html.parser').select('main#document>section.page')
 coverage=[];seen=set()
 for numbers,area,anchor,disposition in COVERAGE_GROUPS:
  for n in numbers:
   assert n not in seen,n;seen.add(n);c=ps[n-1].select_one('.content');h=c.find(['h1','h2'])
   coverage.append({'source_page':n,'source_id':ps[n-1]['id'],'title':h.get_text(' ',strip=True) if h else 'Cover','area':area,'technical_section':anchor,'disposition':disposition})
 assert seen==set(range(1,152)),set(range(1,152))-seen
 decisions=[dict(zip(['id','proposal','section','dependency','owner'],r),status='Proposed; owner decision pending') for r in DECISIONS]
 checks=[dict(zip(['id','name','section','dependency','expected_result'],r),status='Not run in target environment',evidence=None) for r in CHECKS]
 source_files=[]
 data={'revision':'2026-11-12 pre-development technical design','development_status':'Not started','authority':'BRD and PRD govern scope. SAD and historical Blueprint cannot expand it. Conflicts within business/product requirements require owner clarification.','decisions':decisions,'assumptions':assumptions,'dependencies':sorted(dependencies,key=lambda x:x['id']),'checks':checks,'blueprint_coverage':sorted(coverage,key=lambda x:x['source_page']),'code_evidence':source_files,'runtime_verification':'Not performed; document/schema checks are not application acceptance.'}
 (out/'references/AIAE_Implementation_Register.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
 write_navigation(out)

def write_navigation(out):
 # Old URLs remain entry points; substantive content lives only in the TDD.
 body=page('Now included in Technical Details',p('The technical design, agent flows and implementation registers are included in the Technical Design Document.')
  +table(['Section','Open in Technical Details'],[
   ('Technical decisions',ref('TDD-DECISIONS','')),
   ('Dependencies and assumptions',ref('TDD-DEPENDENCIES','')),
   ('Verification criteria',ref('TDD-CHECKS','')),
   ('Agent flows and scenarios',ref('TDD-AGENT-MAP','')),
   ('Delivery readiness',ref('TDD-PENDING',''))]),'blueprint-assessment')
 (out/'AIAE_Blueprint_Implementation_Update.html').write_text(doc('AIAE · Technical Details navigation',body))
 register=page('Registers are in Technical Details',p('Use the integrated sections below. The JSON file remains a data export.')
  +table(['Register','Open'],[(label,ref(anchor)) for label,anchor in [('Decisions','TDD-DECISIONS'),('Dependencies','TDD-DEPENDENCIES'),('Verification','TDD-CHECKS'),('Agent flows','TDD-AGENT-MAP')]])
  +p('<a href="AIAE_Implementation_Register.json">Download register data</a>'),'register-navigation')
 # Preserve old bookmarked fragments without maintaining duplicate content.
 register='<span id="decisions"></span><span id="dependencies"></span><span id="checks"></span><span id="coverage"></span>'+register
 (out/'references/AIAE_Implementation_Register.html').write_text(doc('AIAE · Technical registers',register))


def integrated_pages(out):
 pages=[]
 body=p('These decisions remain proposed. The responsible team must name the owner and record the agreed choice, reason and supporting evidence.')
 body+=table(['Proposed decision','Responsible team'],[
  (f'<span data-decision-id="{a}"></span>{b}',e) for a,b,c,d,e in DECISIONS])
 pages.append(('TDD-DECISIONS','Technical decisions',body))
 for i,rows in enumerate([CHECKS[:8],CHECKS[8:15],CHECKS[15:]],1):
  anchor='TDD-CHECKS' if i==1 else f'TDD-CHECKS-{i}'
  body=p('Planned verification after implementation. For each applicable case, record the actual result, candidate and fixture versions, environment, tester, date and defect reference.')
  body+=table(['Check','Required result'],[(f'<span data-check-id="{a}"></span>{b}',e) for a,b,c,d,e in rows])
  body+=p('A failed, blocked or unrun mandatory case holds handover. Apply the result format and readiness rule in the evaluator contract.')
  pages.append((anchor,'Verification · '+['data and generation','reviews and model access','deployment and handover'][i-1],body))
 body=p('Confirm the development and delivery prerequisites with the responsible teams. Use the following requirements to plan implementation and demonstrate readiness for handover.')
 body+='<div class="tech-pending"><h2>Implementation requirements</h2><ul>'
 for title,detail in [
  ('Service access','Implement and qualify the approved MetIQ route and Azure Blob adapter.'),
  ('Generation and reviews','Demonstrate application creation, isolated execution and configurable review checkpoints.'),
  ('Owners and contracts','Name the decision owners; agree service contracts, toolchain versions and operating limits.'),
  ('Japan validation inputs','Obtain the reference behaviour, synthetic fixtures, expected results and language rules.'),
  ('Delivery proof','Record deployment, recovery and end-to-end results for the exact handover version.')]:
  body+=f'<li><b>{title}</b> — {detail}</li>'
 body+='</ul></div>'
 body+=table(['Before handover','Record required'],[
  ('Dependency closure','Named owner, agreed decision, affected version and supporting results. Open items remain visible.'),
  ('Candidate readiness','Applicable mandatory checks passed; actual review results returned; known limits and unrun checks recorded.'),
  ('MetLife receipt','Receiving owner, package manifest, reproducible setup and agreed correction boundary.')])
 body+=p('<b>AIAE handover: 31 December 2026.</b> Resolve applicable dependencies before handover. MetLife owns formal QA/UAT and acceptance after handover.')
 pages.append(('TDD-PENDING','Delivery readiness requirements',body))
 return pages
