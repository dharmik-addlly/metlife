"""Publish the architecture in a stakeholder reading order and shared design.

The frozen baseline preserves the existing diagrams, fields, control catalogue,
contracts and decisions. This publisher changes order and presentation, and
aligns older mock-only/code-reuse wording with the agreed PRD boundaries.
"""
from copy import deepcopy
from pathlib import Path
from html import escape
import base64
import json
from bs4 import BeautifulSoup
from master_contents import build_contents, page_number_map
from document_link_cleanup import remove_reference_strips
from architecture_stack_reference import make_stack_pages
from architecture_deduplication import consolidate
from regional_isolation_diagram import add_regional_pattern
from blueprint_reference_language import clean_blueprint_references
from part_cover_design import refine_cover, install_cover_style

ROOT=Path(__file__).resolve().parent.parent


def fragment(value):
    return BeautifulSoup(value,'html.parser')


REPLACEMENTS={
 'Use approved technology, test data and mock interfaces.':'Use approved technology, test data and supplied APIs or mocks.',
 'Each request selects its screens, rules, data and mock market interfaces.':'Each request selects its screens, rules, data and approved API or mock interfaces.',
 'Market interfaces are mocks; optional MetIQ access needs its own permission.':'Business interfaces use approved supplied APIs or mocks; optional MetIQ access needs its own permission.',
 'Mock interfaces':'APIs / mocks',
 'Mock source →':'Approved API / mock source →',
 'In the POC each business adapter resolves to a mock.':'Each adapter uses its approved supplied endpoint when contract/access are available; otherwise it uses an explicit mock.',
 'Use approved test fixtures and mock interfaces; these controls do not authorise live customer contact.':'Use approved test fixtures with supplied approved APIs or mocks; these controls do not authorise live customer contact.',
 'using fixtures and mocks.':'using approved test fixtures and provided APIs or mocks.',
 'Mock outcomes, nurture/post-sale state and business reporting from test events.':'Test outcomes, nurture/post-sale state and business reporting from approved API or mock events.',
 'Test fixtures + mocks':'Test data + APIs / mocks',
 'Test fixtures + events':'Approved test events',
 'Use Japan test data and mock CRM, database, scoring and other business API contracts.':'Use Japan test data with supplied approved CRM, database, scoring and other APIs, or mocks where access is unavailable.',
 'Use Japan test fixtures and mock business interfaces; do not inherit AIAE service credentials.':'Use Japan test fixtures and approved API or mock interfaces; do not inherit AIAE service credentials.',
 'Live business-system connections, production monitoring, production deployment and additional-market installations are excluded.':'Unapproved business-system access, production monitoring, production deployment and additional-market installations are excluded. Supplied approved APIs remain in scope.',
 'Unlisted egress fails; approved mock access succeeds without broader network access.':'Unlisted egress fails; approved endpoint/mock access succeeds without broader network access.',
 'mock contracts and permitted runtime config':'approved API/mock contracts and permitted runtime config',
 'Supplied scores are inputs; external events remain simulated.':'Existing ML batch outputs or approved live endpoints supply the scores. Use permitted test events and preserve supplied results.',
 'records acceptance, conditions or further findings through its required process.':'records Approved or Not approved, with findings and required follow-up through its process.',
 'Development environment means the controlled development environment. AIAE and generated-POC deployment in this delivery is development environment only.':'AIAE and generated POCs deploy only to the controlled development environment.',
 'Select a table name for all of its fields, defaults, references and validation rules.':'The selected fields below explain identity, versioning and integrity rules.',
 'Select a table name to inspect all fields, defaults and references.':'The selected fields below explain execution, review and candidate identity.',
 'Start from permitted Japan code, prompts, rules and tests after ownership, security, licence and business-rule review. Measure adaptation effort and coupling to local assumptions. Known scope differences include scoring, source semantics and mocked delivery; no blanket prohibition on reusing Japan assets.':'Use approved Japan requirements, prompts, rules and tests as references after ownership, security and licence review. AIAE may revise code it originally generated, including human edits. Unrelated Japan application code cannot be imported for maintenance; connect legacy services through approved APIs. Measure adaptation effort and Japan-specific assumptions.',
 'Reuse Japan directly':'Reuse Japan reference assets',
}

REPLACEMENTS.update({'Every generated output must be understandable, traceable to its inputs and open to human correction. A fluent answer or model review is not proof that a requirement is met.': 'Outputs must be understandable, source-linked and open to human correction. Fluent wording or model review alone does not prove a requirement is met.', 'Link rules to permitted sources. Separate facts, assumptions and open questions.': 'Link rules to permitted sources; distinguish facts, assumptions and unknowns.', 'A required rule or source is missing or conflicting.': 'A required rule/source is missing or conflicting.', 'Use permitted test data and minimal prompt fields. Derived context inherits source permissions.': 'Minimise permitted prompt fields; derived context inherits source permissions.', 'Input contains secrets or exceeds the data boundary.': 'Secrets or data-boundary breach.', 'Check audience/routing examples, local language and accessibility for unfair exclusions. Keep advice with people.': 'Check audience/routing, language and accessibility for unfair exclusions. People retain advice decisions.', 'A business rule needs owner clarification.': 'A rule needs owner clarification.', 'Validate model output. Enforce file, destination and runtime permissions outside the model.': 'Validate outputs; enforce file, destination and runtime permissions outside the model.', 'Action denied, injected instructions detected or access expired.': 'Denied action, injected instructions or expired access.', 'Compare actual behaviour with agreed expected results. A model review cannot override execution checks.': 'Compare actual and agreed results; model review cannot override execution checks.', 'A required check fails or has not run.': 'A required check fails or is unrun.', 'Record decisions and returned MetLife findings against the exact artifact. Reopen affected checks after changes.': 'Bind decisions and MetLife findings to the artifact; repeat affected checks after changes.', 'A selected review or required process result is pending, failed or stale.': 'Required review/process result is pending, failed or stale.', 'Show the source references, input version, applied business rule, result and limitations. For a failed check, show expected versus actual behaviour and the next action.': 'Show sources, input version, applied rule, result and limits. Explain a failure with expected/actual behaviour and next action.', 'Show what changed, why, affected fields/screens/rules and the checks rerun. Show reasons and supporting evidence. Do not invent confidence scores or hide failures.': 'Show the change, reason, affected fields/screens/rules, evidence and rerun checks. Do not invent confidence scores or hide failures.', 'MetLife owns AI ARB, data/privacy decisions and formal acceptance. Name the owner for harmful output or complaints; users can challenge, correct or stop a result. AIAE supplies documents and check results.': 'MetLife owns AI ARB, data/privacy and acceptance. Name the harmful-output/complaint owner; users may challenge, correct or stop results. AIAE supplies documents and check results.', 'Use the Japan feature inventory as the starting point. Each selected capability must have configuration, expected cases and a runtime contract; P01–P10 are new requirements and in scope; their rule values and expected results must be confirmed before affected checks.': 'Use the Japan inventory. Agree each capability’s runtime contract, configuration, rules and expected cases before build. P01–P10 are new and in scope.', 'A capability enters the build only after its PRD status, rules and expected cases permit it.': 'Build only after product scope, rules and expected cases are agreed.', 'During POC setup, the admin selects review checkpoints and assigns project participants. One person may cover several responsibilities. Required MetLife controls remain mandatory.': 'At setup, the admin selects checkpoints and assigns participants; one person may hold several roles. Required MetLife controls remain mandatory.', 'Output and stage; optional project review or required MetLife process; assigned reviewer, submission owner and receiving team.': 'Output/stage, optional review or required MetLife process, reviewer, submission owner and receiving team.', 'Exact requirement, design and candidate versions; check results and known gaps needed by the receiving team.': 'Exact requirement/design/candidate versions, check results and receiving-team gaps.', 'Process reference, reviewed version, outcome, findings, conditions, reviewer and date. Missing results stay pending.': 'Process reference, version, outcome, findings/conditions, reviewer and date. Missing results remain pending.', 'Required outcome and who confirms it. Hold dependent work until conditions are met. Changed inputs reopen affected checks.': 'Required outcome and confirming owner. Hold dependent work until met; changed inputs reopen affected checks.', 'Show “Review not required” when unselected. Record reviewer changes. The admin cannot disable required controls or grant acceptance authority.': 'Show “Review not required” when unselected; log reviewer changes. Required controls and acceptance authority cannot be waived.', 'An approval inside AIAE alone cannot close an external checkpoint. The internal team submits the files and returns the process result; AIAE records it and makes agreed corrections.': 'AIAE approval cannot close an external checkpoint. The internal team submits files and returns MetLife’s result; AIAE records it and applies agreed corrections.', 'Keep each request tied to its permitted sources, users and code. These are application controls; enterprise identity and governance remain MetLife responsibilities.': 'Tie requests to permitted sources, users and code. MetLife retains enterprise identity and governance.', 'No changes to human-owned files, main branches or platform controls.': 'No edits to explicitly protected paths, main branches or platform controls. AIAE-built code remains editable after human changes.', 'Record source owner, version, purpose and allowed fields. Use approved test fixtures; do not copy production records to manufacture test data. Reject secrets and unpermitted content before model calls.': 'Record source owner/version, purpose and fields. Use approved test fixtures; no copied production records. Reject secrets and unpermitted content before model calls.', 'Derived context, indexes, exports and logs inherit source restrictions. Revoke access when a source is withdrawn. MetLife sets retention and deletion rules, including backups and holds; do not assume a 30-day policy.': 'Context, indexes, exports and logs inherit source restrictions. Revoke withdrawn-source access. MetLife sets retention/deletion, backups and holds; no default interval is assumed.', 'Record human-owned and AIAE-editable paths. MetLife controls protected branches and merge decisions. Follow the version and resume process on the next page.': 'Record protected and AIAE-editable paths. MetLife controls protected branches and merges. Apply the version/resume process.', 'Keep safe project/run IDs, input and code versions, actions, timestamps and results. Preserve earlier failed results. Enterprise approval records and full audit-management workflows remain outside this POC.': 'Retain safe project/run IDs, versions, actions, times and results, including failures. Enterprise approval/audit administration remains excluded.', 'Keep source hashes, candidate commits, check results and superseded decisions. A correction creates a new revision; it must not rewrite the result of an earlier failed check.': 'Keep source hashes, candidate commits, check results and superseded decisions. Corrections create revisions; earlier failed results are never rewritten.', 'Stage file bytes, calculate checksum and record metadata; expose only ready objects. Reconcile abandoned writes and missing bytes. Save failure status rather than publishing an incomplete artifact.': 'Stage bytes, checksum and metadata; expose ready objects only. Reconcile abandoned writes/missing bytes and record failures instead of publishing incomplete artifacts.', 'Agree artifact types and validation, reviewer authority, uniqueness and stale-result rules. Add any necessary migrations and show configured-review and external-result tests. Existing approval tables alone are insufficient.': 'Agree artifact types/validation, reviewer authority, uniqueness and stale-result rules. Supply needed migrations and review/external-result tests; existing approval tables alone do not prove this design.', 'Migration 20261111_17 consolidates budgets into executions, worktree state into code_runs and tool calls into execution_operations. The focused diagrams use current declarations; they do not reintroduce removed tables.': 'Migration 20261111_17: budgets → executions; worktree state → code_runs; tool calls → execution_operations. Diagrams use current declarations, without restoring removed tables.'})

REPLACEMENTS.update({'Build the AIAE Lead Management POC and validate it by using AIAE to generate the Japan lead-management POC from cleaned, agreed Japan requirements. Keep AIAE engineering services separate from the generated application runtime, data and credentials in the approved development environment.': 'Validate AIAE Lead Management by generating the Japan POC from cleaned, agreed requirements. Keep platform engineering services separate from the application runtime, data and credentials in the approved development environment.', 'The worker lease is not an overall execution deadline. The current configuration explicitly has no overall run deadline. A bounded operating profile and process-tree cancellation must be implemented and demonstrated before relying on those controls.': 'A worker lease is not an execution deadline. Current configuration has no overall run deadline. Implement and prove the bounded operating profile and process-tree cancellation before relying on those controls.', 'Show sources, input version, applied rule, result and limits. Explain a failure with expected/actual behaviour and next action.': 'Show sources, input version, rule, result and limits. Explain failure with expected/actual behaviour and next action.', 'Show the change, reason, affected fields/screens/rules, evidence and rerun checks. Do not invent confidence scores or hide failures.': 'Show the change, reason, affected fields/screens/rules, evidence and rerun checks. Never invent confidence or hide failures.', 'AIAE supplies reviewed Alembic revisions; the authorised environment owner applies them. Capture pre-change backup, revision and restore instructions. Never assume downgrade is safe after destructive changes.': 'AIAE supplies reviewed Alembic revisions; the authorised owner applies them. Capture backup, revision and restore instructions. Destructive changes may prevent safe downgrade.', 'execution_operations can record reserved, running, uncertain, succeeded, failed or cancelled. A lost response may hide a completed external effect. Stable operation keys and destination-specific reconciliation are required before retrying writes.': 'execution_operations records reserved, running, uncertain, succeeded, failed or cancelled. A lost response may hide success. Use stable operation keys and destination-specific reconciliation before retrying writes.', 'MetLife validates the revised package and records Approved or Not approved, with findings and required follow-up through its process. AIAE records the returned result; it does not self-accept.': 'MetLife validates the exact package and records Approved or Not approved, findings and follow-up through its process. AIAE records the result without self-acceptance.', 'The backend library reference separates packages already declared in the repository from proposed additions. MetLife technology approval and working-environment checks remain separate decisions.': 'The reference distinguishes declared packages from proposals. MetLife technology approval and environment qualification remain separate from repository declarations.'})

def align_scope(page):
    for node in list(page.find_all(string=True)):
        if node.find_parent(['style','script']):continue
        old=str(node);new=old
        for before,after in REPLACEMENTS.items():new=new.replace(before,after)
        if new!=old:node.replace_with(new)
    for node in page.select('[aria-label]'):
        for before,after in REPLACEMENTS.items():node['aria-label']=node['aria-label'].replace(before,after)
    for img in page.select('img[src^="data:image/svg+xml;base64,"]'):
        svg=base64.b64decode(img['src'].split(',',1)[1]).decode()
        for before,after in REPLACEMENTS.items():svg=svg.replace(before,after)
        svg=svg.replace('Mock interfaces','APIs / mocks')
        img['src']='data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()


def make_page(template,pid,title,body):
    page=deepcopy(template);page['id']=pid
    content=page.select_one('.content');content.clear()
    content.append(fragment('<h1>'+escape(title)+'</h1>'+body))
    return page


def split_controls(pages,pid,new_id,title,next_title,cut):
    first=pages[pid];table=first.select_one('table');rows=list(table.select('tbody > tr'))
    second=make_page(first,new_id,next_title,'')
    second_table=deepcopy(table)
    for row in list(second_table.select('tbody > tr'))[:cut]:row.decompose()
    for row in rows[cut:]:row.decompose()
    first.select_one('h1').string=title
    second.select_one('.content').append(second_table)
    for after in list(table.next_siblings):second.select_one('.content').append(after.extract())
    pages[new_id]=second


def normalise_page(page,chapter,code):
    if page['id']=='SAD-cover':return
    classes=list(dict.fromkeys(page.get('class',[])+['sa-page']))
    page['class']=[c for c in classes if c not in ['blueprint-compact-page','blueprint-airy-table']]
    if page['id'] in {'SAD-RUN-STATES','SAD-GOVERNANCE','SAD-SERVICE-CONTRACTS','SAD-08'}:
        page['class'].append('sa-balanced-rows')
    page['data-part-code']='3';page['data-part-label']='Solution Architecture and Infrastructure'
    page['data-sa-chapter']=code
    content=page.select_one('.content')
    for kicker in list(content.select('.blueprint-page-kicker,.sa-kicker')):kicker.decompose()
    content.insert(0,fragment('<p class="sa-kicker">Solution architecture / '+code+' · '+escape(chapter)+'</p>'))
    page.select_one('.ph span').string='03 / Solution Architecture · Review draft'
    for table in content.select('table'):
        headers=table.select('thead tr:first-child > th')
        if len(headers)==3 and headers[0].get_text(strip=True)!='PASS' and page['id']!='SAD-MODELS':
            # A full-width narrative is easier to scan than two narrow text
            # columns. Preserve the second/third-column meaning explicitly.
            labels=[h.get_text(' ',strip=True) for h in headers]
            labels[2]={
                'When it holds dependent work':'Hold when',
                'Catalogue groups':'Catalogue',
                'What AIAE checks':'Check',
                'Required evidence':'Evidence',
                'POC execution':'POC execution',
            }.get(labels[2],labels[2])
            headers[1].string=labels[1]+' / '+labels[2]
            headers[2].decompose()
            for row in table.select('tbody > tr'):
                cells=row.find_all(['td','th'],recursive=False)
                if len(cells)==3:
                    extra=cells[2].extract()
                    cells[1].append(fragment(' <b class="sa-inline-label">'+escape(labels[2])+':</b> '))
                    for child in list(extra.contents):cells[1].append(child.extract())
        if table.thead:
            for th in table.thead.select('th'):th['scope']='col'
        for row in table.select('tbody > tr'):
            cells=row.find_all(['td','th'],recursive=False)
            if cells:cells[0].name='th';cells[0]['scope']='row'
        table['class']=list(table.get('class',[]))+['sa-table']
        if table.thead and len(table.thead.select('tr:first-child > th'))>2:
            table['class'].append('sa-table-multi')
    for n in content.select('a:not([href])'):n.unwrap()
    for a in content.select('a[href^="#"]'):
        if a.get_text(strip=True)==a['href'][1:]:a['data-semantic-label']='true'
    # Separate full schema descriptions into two calm columns.
    for cards in content.select('.sad-schema-cards'):
        cards['class']=list(cards.get('class',[]))+['sa-schema-grid']
    for p in content.find_all('p',recursive=False):
        if p.get('class')==['sa-kicker']:continue
        if p.find('a') and len(p.get_text(' ',strip=True).split())<30:
            p['class']=list(p.get('class',[]))+['sa-caption']


def export_standalone(master):
    doc=BeautifulSoup('<!DOCTYPE html><html lang="en"><head></head><body><main id="document"></main></body></html>','html.parser')
    doc.head.replace_with(deepcopy(master.head));doc.body.attrs=deepcopy(master.body.attrs);doc.main.attrs=deepcopy(master.main.attrs)
    doc.title.string='AIAE Lead Management POC · Solution Architecture and Infrastructure · V0.2'
    for page in master.select('main > section.page[data-part-code="3"]'):doc.main.append(deepcopy(page))
    for a in list(doc.select('a[href^="#"]')):
        if doc.find(id=a['href'][1:]) is None:a.unwrap()
    for note in list(doc.select('.v24-full-contents')):note.decompose()
    pages=doc.select('main > section.page');numbers=page_number_map(doc)
    for i,p in enumerate(pages,1):
        p['data-page']=str(i);p.select_one('.pf').clear();p.select_one('.pf').append(fragment(f'<span class="page-number">Page {i} of {len(pages)}</span>'))
    for ref in doc.select('.ref-page'):ref.string=str(numbers[ref['data-target']])
    ids=[n['id'] for n in doc.select('[id]')];assert len(ids)==len(set(ids))
    assert not [a['href'] for a in doc.select('a[href^="#"]') if doc.find(id=a['href'][1:]) is None]
    (ROOT/'03_AIAE_Solution_Architecture.html').write_text(str(doc))
    return len(pages)


def publish():
    master_path=ROOT/'AIAE_Master_Sign_Off.html';soup=BeautifulSoup(master_path.read_text(),'html.parser')
    baseline=BeautifulSoup((ROOT/'source/solution_architecture_baseline.html').read_text(),'html.parser')
    pages={p['id']:deepcopy(p) for p in baseline.select('main > section.page')}
    for page in pages.values():align_scope(page)
    # Display each model once; API identifiers belong to deployment configuration.
    for row in pages['SAD-MODELS'].select('tbody > tr'):
        cell=row.find_all(['th','td'],recursive=False)[1]
        names=[str(n).strip() for n in cell.find_all(string=True) if not n.find_parent('code') and str(n).strip()]
        cell.clear();cell.append(fragment('<br/>'.join(escape(name) for name in names)))
    cover=pages['SAD-cover'];cover['data-custom-contents']='true'
    refine_cover(cover,'Calvin')
    cover.select_one('.publication-type h2').string='Solution Architecture and Infrastructure'
    cover.select_one('.publication-purpose').string='How the AIAE platform, generated Japan application, controls and development environment work together.'
    cover.select('.publication-path li small')[-1].string='Independent MetLife operation'
    for meta in cover.select('.publication-meta > div'):
        if 'Date' in meta.get_text():meta.find('b').string='13 November 2026'
    # Keep the detailed landscape drawing in the reference chapter; the primary
    # view explains the same components at a readable portrait scale.
    overview=make_page(pages['SAD-01'],'SAD-PLATFORM-OVERVIEW','AIAE platform · system view','''
<p>Keep the engineering platform and the generated Japan application separate. They exchange approved artifacts and results through controlled build and test steps.</p>
<div class="sa-system-board">
<div class="sa-system-layer"><small>01 · WORKSPACE</small><h2>React workspace</h2><p>Requests · projects · context · versions · code review</p></div>
<div class="sa-connect" aria-hidden="true">↓</div>
<div class="sa-system-pair"><article><small>02 · CONTROL</small><h2>FastAPI + run services</h2><p>Commands, permissions, durable state and review decisions.</p></article><article><small>03 · ENGINEERING</small><h2>Worker + LangGraph</h2><p>Coordinate agents, approved tools and versioned outputs.</p></article></div>
<div class="sa-stage-line"><b>Context</b><span>→</span><b>Requirements</b><span>→</span><b>Design / plan</b><span>→</span><b>Build</b><span>→</span><b>Checks</b><span>→</span><b>Handover</b></div>
<div class="sa-control-pair"><article><b>Guardrails</b><span>Constrain access, actions and execution.</span></article><article><b>Evaluators + human gates</b><span>Check outputs and required approvals.</span></article></div>
<div class="sa-services"><article><b>PostgreSQL</b><span>State + command queue</span></article><article><b>Azure Blob</b><span>Sources + outputs</span></article><article><b>MetIQ</b><span>Approved model route</span></article><article><b>Git</b><span>Code + versions</span></article></div>
</div>
<div class="sa-system-pair sa-bottom-pair"><article><small>GENERATED JAPAN POC</small><h2>Own application boundary</h2><p>Interface + API, own database/files and approved API or mock adapters. No platform credentials or administration rights.</p></article><article><small>METLIFE</small><h2>Review and operating authority</h2><p>Required enterprise processes, formal QA/UAT and acceptance. MetLife provisions the environment and receives the operating package.</p></article></div>
<p class="sa-caption">Proposed MetLife-managed infrastructure: AKS, Key Vault/network controls, ACR/pipelines, Azure Monitor and LangSmith where approved. <a href="#SAD-DIAGRAM">Detailed component view</a> · <a href="#SAD-INFRA">Infrastructure requirements</a>.</p>''')
    pages[overview['id']]=overview
    pages['SAD-DIAGRAM'].select_one('h1').string='Platform components · detailed reference'
    split_controls(pages,'SAD-GUARDRAILS-INPUT','SAD-GUARDRAILS-DECISIONS','AI guardrails · inputs and sources','AI guardrails · actions and decisions',5)
    split_controls(pages,'SAD-GUARDRAILS-BUILD','SAD-GUARDRAILS-HANDOVER','AI guardrails · build and execution','AI guardrails · limits and handover',5)
    split_controls(pages,'SAD-POC-GUARDS','SAD-POC-GUARDS-REVIEW','Generated POC · permission and content','Generated POC · review and safe actions',4)
    # Keep supporting examples and command mechanics off the main overview.
    example=pages['SAD-EVALUATOR-STAGES'].select_one('.sad-example')
    worked=make_page(pages['SAD-EVALUATOR-STAGES'],'SAD-CHECK-EXAMPLE','Worked example · checking a nurture request','')
    worked.select_one('.content').append(example.extract())
    pages[worked['id']]=worked
    data_page=pages['SAD-04'];tables=data_page.select('table')
    command=make_page(data_page,'SAD-COMMAND-LIFECYCLE','Command state and transaction boundaries','')
    second=tables[1];previous=second.find_previous_sibling()
    if previous and previous.name=='h2':command.select_one('.content').append(previous.extract())
    following=list(second.next_siblings)
    command.select_one('.content').append(second.extract())
    for item in following:command.select_one('.content').append(item.extract())
    pages[command['id']]=command
    evaluator_flow=pages['SAD-EVALUATORS'].select_one('svg.sad-diagram')
    if evaluator_flow:
        evaluator_flow.replace_with(fragment('<p class="sa-checkline"><b>Select applicable checks</b> → Run rule, execution and model checks against independent expectations → Record the artifact version, result and next action. Complete required reviews and MetLife process results before continuing.</p>'))
    checkpoint_flow=pages['SAD-WORK'].select_one('svg.sad-diagram')
    checkpoint_flow.replace_with(fragment('''<div class="sa-checkpoint-board"><ol class="sa-checkpoint-grid">
<li><b>01 · Requirements</b><span>MetLife supplies processes, rules and expected results.</span></li>
<li><b>02 · Design and build</b><span>AIAE clarifies gaps; creates designs, code and development tests.</span></li>
<li><b>03 · Required checks</b><span>Internal team submits files; MetLife runs its process.</span></li>
<li><b>04 · Returned findings</b><span>MetLife returns decisions, findings and conditions.</span></li>
<li><b>05 · Agreed corrections</b><span>AIAE records findings, updates and reruns checks.</span></li>
<li><b>06 · Validate and accept</b><span>MetLife checks the revision and records its decision.</span></li>
</ol><p>Revised work repeats the applicable required checks.</p></div>'''))
    build_hold=pages['SAD-VERSIONS'].select_one('.suite-note p')
    if build_hold:
        build_hold.clear();build_hold.append(fragment('Hold unclear ownership or failed/unrun mandatory checks. Preserve human edits; never force a push. Apply the <a href="#SAD-SANDBOX">execution boundary</a> and limits, then freeze the candidate for <a href="#SAD-08">handover</a>.'))
    # Remove repeated API instructions while retaining every integration limit.
    external=pages['SAD-EXTERNAL-APIS'];external.select_one('.content').clear()
    external.select_one('.content').append(fragment('''<h1>External systems through approved APIs</h1>
<p>Connect from development when MetLife supplies the approved contract, access and test data. Generate adapters and use explicit mocks where access is unavailable.</p>
<table><thead><tr><th>External system</th><th>Design and POC behaviour</th></tr></thead><tbody>
<tr><th>CRM / lead systems</th><td>Use approved lead, assignment and outcome operations. Record identifiers, field mappings and permitted actions. Exercise test records or mock the lead/assignment/status response when unavailable.</td></tr>
<tr><th>External databases</th><td>Use the approved data-service API with test records or mock responses. No direct external database credentials, SQL access or source-system replication.</td></tr>
<tr><th>Existing scoring models</th><td>Read legacy batch outputs or call the approved live endpoint, retaining model/version context. No new model creation, training, tuning, recalibration, hosting or mutation of supplied scores.</td></tr>
<tr><th>Other services</th><td>Approve the owner, operation, purpose and permitted data. Check successful results, invalid input, denied access, timeouts and unavailable-service behaviour; mock failure paths where needed.</td></tr>
</tbody></table>
<aside class="suite-note"><b>Required contract</b><p>System owner and approval reference; endpoint alias, HTTP method/path; authentication/headers; request fields, types and validation; response schema and status/error codes; version and limits. Confirm actual formats before generating the adapter.</p></aside>
<div class="sad-cards"><article><h2>Separate persistence</h2><p>AIAE’s PostgreSQL and each generated POC’s approved database are internal persistence. External systems are reached through approved APIs.</p></article><article><h2>Application code boundary</h2><p>Unrelated code is not imported or maintained. AIAE can adapt its own generated application after human edits. Approved requirements and specifications may be references.</p></article></div>
<p class="sa-caption">MetIQ, Git and storage retain separate access grants. Allowlist supplied endpoints; use mocks if unavailable. Production rollout remains excluded.</p>'''))
    # Put the simulated improvement demonstration after operational handover.
    review=pages['SAD-POC-REVIEW'];cards=review.select_one('.alignment-cards')
    simulation=make_page(review,'SAD-SIMULATION','After handover · Japan improvement simulation','')
    intro=review.select_one('h1').find_next_sibling('p')
    original=intro.get_text(' ',strip=True);intro.string='The frontend supports version-specific code review.'
    simulation.select_one('.content').append(fragment('<p>'+escape(original.replace('The frontend supports version-specific code review. ',''))+'</p>'))
    simulated_cards=deepcopy(cards);simulated_cards.select_one('article').decompose()
    simulation_flow=simulated_cards.select_one('article')
    simulation_flow.decompose()
    simulation.select_one('.content').append(fragment('''<ol class="sa-simulation-flow">
<li><b>01 · Upload</b><span>Approved Japan business outcomes and technical results tied to the candidate version.</span></li>
<li><b>02 · Assess</b><span>Validate and analyse the uploaded result packs.</span></li>
<li><b>03 · Recommend</b><span>Return ranked recommendations linked to supporting evidence.</span></li>
<li><b>04 · Decide</b><span>Record MetLife’s decision. Approved changes produce a revised candidate, diff and replay on the same fixtures.</span></li>
</ol>'''))
    simulation.select_one('.content').append(simulated_cards)
    boundary=simulated_cards.select('article')[-1].select_one('p')
    boundary.string='Only the generated solution’s agreed business process changes. Run checked candidates in development through configured gates. Platform self-improvement, model training, changing supplied scores, live customer contact and unapproved deployment remain excluded.'
    for card in list(cards.select('article'))[1:]:card.decompose()
    review.select_one('h1').string='Frontend code-difference review'
    review.select_one('.content').append(fragment('''<ol class="sa-review-flow"><li><b>01 · Select</b><span>Project, workflow, baseline and candidate.</span></li><li><b>02 · Compare</b><span>Added, changed and deleted files and lines.</span></li><li><b>03 · Decide</b><span>Record the review against the exact versions.</span></li></ol>'''))
    note=review.select_one('.alignment-note')
    if note:simulation.select_one('.content').append(note.extract())
    pages[simulation['id']]=simulation
    stack_order=make_stack_pages(pages,soup,make_page)
    redirects=consolidate(pages,make_page,fragment)
    add_regional_pattern(pages,make_page)
    groups=[
      ('Purpose and scope',['SAD-01','SAD-SCOPE']),
      ('System architecture',['SAD-PLATFORM-OVERVIEW','SAD-POC','RES-CAPABILITIES','RES-APP-FLOW']),
      ('Engineering workflow and change',['SAD-AGENTS','SAD-WORK','SAD-RUNTIME','SAD-RUN-STATES','SAD-VERSIONS','SAD-POC-REVIEW']),
      ('AI controls and evaluation',['SAD-GOVERNANCE','SAD-GUARDRAILS-INPUT','SAD-GUARDRAILS-DECISIONS','SAD-GUARDRAILS-BUILD','SAD-GUARDRAILS-HANDOVER','SAD-POC-GUARDS','SAD-POC-GUARDS-REVIEW','SAD-EVALUATORS','SAD-EVALUATOR-STAGES','SAD-CHECK-EXAMPLE']),
      ('Data, project access and integrity',['SAD-04','SAD-COMMAND-LIFECYCLE','SAD-CONTROLS','SAD-DATA-INTEGRITY']),
      ('Interfaces, APIs and model services',['SAD-SERVICE-CONTRACTS','SAD-EXTERNAL-APIS','SAD-MODELS']),
      ('Technology stack and CLI tools',stack_order),
      ('Deployment, regional isolation and operations',['SAD-INFRA','SAD-REGIONAL','SAD-REGIONAL-ISOLATION','RES-REGIONAL','SAD-SANDBOX','SAD-METLIFE-SETUP','SAD-METLIFE-DELIVERY','SAD-ACCESS','SAD-OPS']),
      ('Handover and post-handover simulation',['SAD-08','SAD-OPERATING-BOUNDARY','SAD-SIMULATION']),
      ('Design choices and technical reference',['RES-ALTERNATIVES','SAD-DIAGRAM','SAD-DB-CORE','SAD-DB-RUNS','SAD-DB-FIELDS','SAD-DB-RUN-FIELDS']),
      ('Architecture glossary',['SAD-glossary'])]
    for _,ids in groups:ids[:]=[pid for pid in ids if pid not in redirects]
    order=['SAD-cover','SAD-contents']
    for num,(title,ids) in enumerate(groups,1):
        for pid in ids:normalise_page(pages[pid],title,f'{num:02d}')
        order.extend(ids)
    assert set(order)-{'SAD-contents'}==set(pages),'Architecture page omitted or repeated'
    contents=deepcopy(soup.find(id='PRD-contents'));contents['id']='SAD-contents'
    contents['data-part-code']='3';contents['data-part-label']='Solution Architecture and Infrastructure'
    for key in ['data-reference-prd','data-prd-redesign']:contents.attrs.pop(key,None)
    contents['data-custom-contents']='true'
    contents.select_one('.ph span').string='AIAE · Solution Architecture'
    c=contents.select_one('.content');c.clear()
    entries=''
    for num,(title,ids) in enumerate(groups,1):
        start,end=ids[0],ids[-1]
        refs='<span class="ref-page" data-target="'+start+'"></span>'
        if end!=start:refs+='<span aria-hidden="true">–</span><span class="ref-page" data-target="'+end+'"></span>'
        entries+='<a class="v24-toc-row" href="#'+start+'"><span class="v24-toc-label"><span class="sa-toc-index">'+f'{num:02d}'+'</span>'+escape(title)+'</span><span class="v24-toc-dots" aria-hidden="true"></span><b class="sa-toc-range">'+refs+'</b></a>'
    c.append(fragment('<h1>Contents</h1><p class="v24-toc-intro">Solution Architecture and Infrastructure</p><nav class="v24-toc-grid toc-single-column" aria-label="Solution Architecture contents"><div class="v24-toc-column"><div class="toc-column-label"><span>Section</span><span>Page</span></div>'+entries+'</div></nav><p class="v24-full-contents"><a href="#MASTER-contents">← Blueprint contents</a></p>'))
    pages['SAD-contents']=contents
    old=list(soup.select('main > section.page[data-part-code="3"]'));anchor=old[0]
    for pid in order:anchor.insert_before(pages[pid])
    for page in old:page.extract()
    # Keep all inline references and old browser bookmarks working after merges.
    for old,target in redirects.items():
        for a in soup.select('a[href="#'+old+'"]'):a['href']='#'+target
        for ref in soup.select('.ref-page[data-target="'+old+'"]'):ref['data-target']=target
    for a in soup.select('section[data-part-code="3"] a[data-semantic-label]'):
        target=soup.find(id=a['href'][1:])
        target_page=target if target and target.name=='section' else target.find_parent('section',class_='page') if target else None
        if target_page and target_page.h1:a.string=target_page.h1.get_text(' ',strip=True)
        a.attrs.pop('data-semantic-label',None)
    for target,label in [('SAD-POC','Generated POC'),('RES-APP-FLOW','Application flow'),('RES-JAPAN','Japan UAT baseline'),('RES-OCASES','Replay cases')]:
        for a in soup.select('#RES-CAPABILITIES a[href="#'+target+'"]'):a.string=label
    oldstyle=soup.find(id='solution-architecture-design-style')
    if oldstyle:oldstyle.decompose()
    style=soup.new_tag('style',id='solution-architecture-design-style')
    style.string=Path(__file__).with_name('solution_architecture_design.css').read_text();soup.head.append(style)
    refine_cover(soup.find(id='PRD-cover'),'Priscilla');install_cover_style(soup)
    build_contents(soup)
    ids=[n['id'] for n in soup.select('[id]')]
    broken=[a['href'] for a in soup.select('a[href^="#"]') if soup.find(id=a['href'][1:]) is None]
    assert len(ids)==len(set(ids)), 'Duplicate IDs'
    assert not broken,broken
    # All 19 platform and eight generated-POC controls retain their catalogue rows.
    control_labels=[r.find(['th','td']).get_text(' ',strip=True) for p in pages.values() for r in p.select('tbody > tr') if r.find(['th','td'])]
    for prefix,total in [('G',19),('R',8)]:
        for n in range(1,total+1):assert sum(t.startswith(f'{prefix}{n:02d} ·') for t in control_labels)==1,(prefix,n)
    # Ancillary downloads/reference strips are omitted from the publication.
    for page in soup.select('main > section[data-part-code="3"]'):
        remove_reference_strips(page)
    runtime=soup.find(id='SAD-RUNTIME')
    for table in list(runtime.select('table')):
        if 'One submitted command, worker ownership' in table.get_text(' ',strip=True):table.decompose()
    clean_blueprint_references(soup)
    master_path.write_text(str(soup))
    count=export_standalone(soup)
    from sync_product_requirements import sync_product_requirements
    sync_product_requirements()
    # Keep the PRD review's page totals current after architecture repagination.
    review_json=ROOT/'AIAE_PRD_Review_Traceability.json'
    if review_json.exists():
        data=json.loads(review_json.read_text());data['master_pages']=len(soup.select('main > section.page'));review_json.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'architecture_pages':count,'master_pages':len(soup.select('main > section.page')),'chapters':len(groups),'platform_controls':19,'poc_controls':8},indent=2))


if __name__=='__main__':publish()
