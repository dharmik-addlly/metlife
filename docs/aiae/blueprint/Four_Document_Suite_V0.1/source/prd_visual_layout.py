"""Use the BRD's visual reading rhythm for Product Requirements pages 23–48."""
from html import escape
from pathlib import Path
from bs4 import BeautifulSoup


def fragment(html):
    return BeautifulSoup(html,'html.parser')


def ribbon(label,body):
    return '<aside class="pv-ribbon"><strong>'+label+'</strong><p>'+body+'</p></aside>'


def route(labels):
    return '<ol class="pv-route" style="--pv-cols:'+str(len(labels))+'">'+''.join('<li><span>'+f'{n:02}'+'</span><b>'+label+'</b></li>' for n,label in enumerate(labels,1))+'</ol>'


def cards(items,cols=2):
    return '<div class="pv-cards" style="--pv-cols:'+str(cols)+'">'+''.join('<article><span class="pv-card-tag">'+tag+'</span><h2>'+title+'</h2><p>'+body+'</p></article>' for tag,title,body in items)+'</div>'


def table(headers,rows,css='pv-reference'):
    return '<table class="'+css+'"><thead><tr>'+''.join('<th scope="col">'+h+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr><th scope="row">'+r[0]+'</th>'+''.join('<td>'+c+'</td>' for c in r[1:])+'</tr>' for r in rows)+'</tbody></table>'


def render(page,phase,intro,body):
    content=page.select_one('.content')
    ids=[n['id'] for n in content.select('[id]')]
    title=content.h1.get_text(' ',strip=True)
    content.clear()
    content.append(fragment('<p class="blueprint-page-kicker">Product requirements / '+phase+'</p><h1>'+escape(title)+'</h1>'
                            +('<p class="pv-intro">'+intro+'</p>' if intro else '')+body))
    for anchor in ids:
        if content.find(id=anchor) is None:content.append(fragment('<span class="ps-alias" id="'+escape(anchor)+'"></span>'))


# Keep each unique behaviour, input and failure condition. Detailed checks stay
# beside the feature; repeated acceptance narratives become short visual bands.
FEATURE_COPY={
 'Project workspace':('Keep project files, access and versions together; admin assigns checkpoints and reviewers.','Reopen a project; verify files, version, access and reviewers.'),
 'Business understanding':('Summarise users, outcome and open questions; confirm lead-management scope.','Review the request and unresolved questions before generation.'),
 'Requirements and journeys':('Record journeys, rules, owners and examples with expected results.','Trace a journey to its rules, owner and expected result.'),
 'Screens and workflow design':('Produce the agreed screen flow, input fields and validation.','Review screens, fields and validation against the journey.'),
 'Data sources and database design':('Define approved sources, tables/keys/relationships, ER/data flows and field mappings with types/validation. MetLife confirms the design before generation. AIAE: PostgreSQL; approved generated POCs: internal SQLite.','Review diagrams, mappings and generated migration.'),
 'Application generation':('Generate runnable code/migrations from agreed requirements/design; list dependencies and tool gaps.','Build/start the candidate; record dependency or tool gaps.'),
 'Testing and handover':('Check valid, invalid, denied-access and failure cases. Transfer code, designs, setup, results and known limits.','Replay the agreed cases; retain results and the package.'),
 'Audience segmentation and targeting':('Define audiences from approved customer, market and channel data.','Review fixture audiences against approved data and selection rules.'),
 'Campaign planning and briefs':('Create briefs with objective, audience, product and expected response.','Verify all four planning fields.'),
 'Campaign content creation':('Draft on-brand content from approved product facts/claims.','Review brand, facts and claims against approved references.'),
 'Campaign compliance and privacy review':('Flag content, consent and privacy issues against approved rules for MetLife review.','Replay positive/negative examples; record issues and reviewer action.'),
 'Dynamic lead-capture forms':('Adapt forms to the enquiry; validate required fields. Test data and mocks only; no chatbots/conversational AI.','Change enquiry type; check fields, errors and mock submission.'),
 'Intent detection':('Infer intent from approved digital behaviour before/after lead creation.','Replay signals before/after capture; review intent.'),
 'Requirements Discovery':('Earlier discovery requirement. The interview, questionnaire and gap-assessment specifications are held together in Discovery tools.','Use the Discovery tools checks and reviewed baseline.'),
 'Context Package & Solution Planning':('Export an editable context package: workflows, agents, rules, controls, integrations and implementation plan. Preserve source-requirement links, assumptions, dependencies and open decisions.','Edit/export all six areas; verify links, versions and unresolved dependencies.'),
 'Japan Configuration & Reconfiguration':('Allow authorised export, edit and re-upload. Validate structure, Japan context and baseline; preview conflicts. Update configurations, workflows, capabilities or solution agents. Keep prior versions and other projects unchanged.','Change one rule; reject invalid/stale packages without overwriting the baseline.'),
 'AIAE Lead Management POC':('Generate a usable Japan lead-management application from approved requirements, with code and checks.','Run the interface and agreed Japan journeys.'),
 'Foundation of Proven JP Lead Nurturing':('Retain agreed Japan behaviour, governance and agent patterns; record permitted differences.','Compare with the approved Japan baseline.'),
 'Japan POC configuration and revision':('Revise Japan workflows and business rules; preserve prior versions and unaffected behaviour.','Test the changed rule and unaffected journeys.'),
 'Multiple projects, workflows and versions':('Support named projects with multiple discovery, generation and change workflows. Show project, Japan context, workflow and version. Keep requirements, designs, candidates, results and saved state separate.','Switch two projects and two workflows each; reopen versions with correct files, decisions and results.'),
 'Frontend code-difference view':('Compare baseline/candidate versions. Show added, edited and deleted files and line differences, linked to requirement/workflow. Accept/reject is separate from merge, release and deployment.','Review all three change types. A stale baseline requires a fresh comparison.'),
 'Japan project isolation':('Keep each Japan project’s requirements, configuration, permissions, versions and results separate, including baseline and candidate projects.','Change project A; project B’s files, permissions and results stay unchanged.'),
 'Configurable Human Gates':('Configure review, approval and escalation by workflow/decision in Japan, with named roles and recorded settings. Authorised users may disable optional gates; mandatory controls remain active. Enterprise ARB/approval administration is excluded.','Enable/disable an optional gate; trigger escalation; verify mandatory gates cannot be bypassed.'),
 'Expanded Lead Management Workflows':('Support extra signals, earlier decisions, dynamic routing and revival priority for agent-led, new/existing-customer journeys. Use approved fixtures and supplied scores; each detailed feature retains its own scope status.','Replay a new signal, early decision, route change and revival-priority change against expected outcomes.'),
 'Journey Orchestration':('Adjust journeys to signals, needs and objectives. Explain transitions; enforce Japan rules, consent, suppression, priorities and human gates. Simulate nurture, hold, revival and agent handoff without live contact.','Change a signal; verify the transition, permissions, suppression and mandatory gates.'),
 'External-system integration through approved APIs':('Generate adapters for any MetLife-approved API: CRM, scoring/propensity, API-exposed databases or other services. Capture endpoint/method, authentication, request/response formats, field mappings and errors. Missing contract details block dependent work; MetLife owns later live activation.','Generate lead-status and scoring/propensity adapters. Verify versioned mappings and mock success/errors; no live calls or local score calculation.'),
 'Generated integration code without live POC connections':('Deliver client/adapter code, payload validation, configuration placeholders, contract tests, setup guidance and activation prerequisites. Use approved mock endpoints; no production credentials or direct external database access.','Test success, invalid data/configuration, missing records, denied access, timeouts and errors. Verify no live market-system request.'),
 'Updates to generated code':('Revise an existing AIAE-generated version for approved requirements, including minor rules. Update affected code/configuration/tests; preserve prior versions and unrelated behaviour. Show differences and apply configured gates before sandbox deployment.','Change a reminder interval; verify targeted/regression tests, new candidate, unchanged baseline and unaffected Japan project.'),
 'Continuous Learning':('Earlier learning requirement, addressed only by the separate post-handover Japan simulation. Human approval applies; platform self-improvement stays excluded.','Use the Japan simulation checks.'),
 'Governed Change & Deployment':('Show changes across solution agents, workflows and files. Run automated checks and configured human review before sandbox CI/CD. Record exact candidate, gate decision, deployment result and rollback version.','Review added/edited/deleted files. Test optional review on/off; mandatory gates and failed checks block deployment.'),
 'Auditability & Transparency':('Link actor/time, Japan project, requirement, input/output versions, rationale and outcome across decisions, runs, approvals, configuration and deployments. Export reviewable history without secrets or unnecessary customer data. Formal audit administration stays with MetLife.','Trace one requirement through decision, workflow, approval or permitted bypass, revision and sandbox deployment.'),
 'Handover for independent MetLife operation':('Transfer the versioned platform, Japan POC and operating package. Named owners receive repository/admin access; no embedded credentials or vendor-only dependencies.','MetLife independently builds, configures, starts/stops, tests and performs an approved change in a clean environment. Record unmet dependencies.'),
 'Operational Deployment & Validation':('Deploy in MetLife’s approved development sandbox; prove usability, maintainability and independent operation. Confirm host/access/services/dependencies. No production release/monitoring.','Run the interface, checks, diagnostics and recovery; retain results and limits.'),
 'Platform Ownership & Knowledge Transfer':('Earlier ownership requirement; the versioned operating package and independent-operation exercise below are the single handover specification.','MetLife proves independent operation using that package.'),
 'Simulated continuous improvement using Japan POC data':('Use approved, versioned Japan business and technical results after review and handover. Recommend changes to the generated application; MetLife decides.','Validate packs; review recommendations; replay approved changes on the same fixtures and record regressions.'),
}

# The opening scope table combines the behaviour and its matching review in one
# sentence. Full requirements/checks remain in the detailed rendering sources.
PLANNED_SCOPE_COPY={
 'AIAE Lead Management POC':'Generate a usable Japan lead-management application; demonstrate the agreed journeys and automated checks.',
 'Foundation of Proven JP Lead Nurturing':'Match agreed Japan features, behaviour and governance; record permitted differences. Exact UI replication is not required.',
 'Japan POC configuration and revision':'Change agreed workflows and business rules; verify prior versions and unrelated journeys remain intact.',
 'Project workspace':'Keep project files, access, versions and named reviewers together; confirm they are retained when reopened.',
 'Business understanding':'Review the users, business outcome, scope and unanswered questions before generation.',
 'Requirements and journeys':'Record journeys, rules and owners; link them to examples with expected results.',
 'Screens and workflow design':'Review screen flows, input fields and validation against the agreed customer journey.',
 'Data sources and database design':'Review approved sources, tables, keys/relationships, ER/data flows, typed field mappings and migration before generation.',
 'Application generation':'Generate runnable code and migrations; verify build/start-up and record missing dependencies or tools.',
 'Testing and handover':'Check valid, invalid, denied-access and failure cases; hand over code, designs, setup, results and known limits.',
}

BUSINESS_COPY=[
 ('Campaign publishing and activation','Live launch/channel operation is excluded.','Campaign plans, content drafts and review.'),
 ('Campaign controls','Operating bids, budgets, targeting and publishing schedules is excluded.','Audience design and campaign briefs.'),
 ('Traffic routing','Live visitor/acquisition routing is excluded.','Mock lead-source records and forms.'),
 ('Campaign optimisation','Live audience, creative, channel-mix and spend optimisation is excluded.','Agreed test-data reporting.'),
 ('Chatbots and conversational AI','Conversational application creation is outside the agreed solution type.','Dynamic forms and internal discovery.'),
 ('D2C lead intake','The agreed intake scope is agent-led.','Agent test leads through mock interfaces.'),
 ('D2C routing','D2C journeys are excluded.','Agent-led routing, including the sharing agent.'),
 ('Advisor coaching and role-play','Training simulations/practice tools are excluded.','Advisor briefs and talking points.'),
 ('Win and loss analysis','Sales-reason analytics and live sales connections are excluded.','Mock outcomes; supplied scores stay unchanged.'),
]
DELIVERY_COPY=[
 ('Japan-only validation; no other markets or cross-region sharing.','Separate Japan projects and data.'),
 ('No production records/credentials or live CRM, sales, messaging, external database or scoring calls.','Approved test data, contract-based mocks and approved platform-service APIs.'),
 ('Delivery ends at the development sandbox and handover.','Sandbox checks/diagnostics; MetLife owns later live contact, release, monitoring and operations.'),
 ('No direct import of unrelated applications.','Approved APIs; requirements documents/API specifications as references.'),
 ('Supplied outputs only; no score calculation, training, tuning, recalibration or model hosting.','Scoring/propensity mocks and generated adapters.'),
 ('Feedback cannot rewrite AIAE agents, services, models, permissions or guardrails.','Human-approved simulation changes the generated Japan application only.'),
 ('MetLife retains enterprise architecture, SSO integration and authorised CAF/infrastructure setup.','POC notes, ER/data flows, mappings and draft setup templates.'),
 ('Keep ARB tracking and approval in MetLife processes.','AIAE supplies documents; MetLife submits and tracks ARB.'),
 ('Enterprise approval/audit administration stays in MetLife systems.','POC checkpoints, results and handover files remain.'),
 ('Budgeting and timesheets are outside the focused POC.','MetLife project tools; agreed measurement remains possible.'),
]


def feature_table(page):
    node=page.select_one('table.ps-feature-table')
    return str(node) if node else ''


def format_features(page):
    for node in page.select('table.ps-feature-table'):
        for cols in list(node.select(':scope > colgroup')):cols.decompose()
        node.insert(0,fragment('<colgroup><col style="width:28%"/><col style="width:44%"/><col style="width:28%"/></colgroup>').colgroup)
        node['class']=list(dict.fromkeys(node.get('class',[])+['pv-feature-table']))
        node.thead.clear();node.thead.append(fragment('<tr><th scope="col">Feature / status</th><th scope="col">Required behaviour</th><th scope="col">Acceptance check</th></tr>'))
        for heading in node.select('.clean-stage-row th'):heading['colspan']='3'
        for row in node.select('tr[data-feature]'):
            name=row['data-feature'];status=row['data-delivery-status']
            label=row.th.get_text(' ',strip=True)
            badge=row.th.select_one('.ps-status')
            if badge:badge.decompose();label=row.th.get_text(' ',strip=True)
            requirement=row.select_one('.clean-requirement').get_text(' ',strip=True)
            check=row.select_one('.ps-check').get_text(' ',strip=True)
            requirement,check=FEATURE_COPY.get(name,(requirement,check))
            anchors=[n['id'] for n in row.select('[id]')]
            row.clear()
            row.append(fragment('<th scope="row" title="'+escape(name)+'"><span class="pv-feature-label">'+escape(label)+'</span><span class="ps-status">'+escape(status)+'</span></th>'))
            row.append(fragment('<td class="clean-requirement">'+escape(requirement)+'</td>'))
            row.append(fragment('<td class="ps-check">'+escape(check)+'</td>'))
            for anchor in anchors:row.th.append(fragment('<span class="ps-alias" id="'+escape(anchor)+'"></span>'))


def apply_prd_visual_layout(soup):
    pages=[p for p in soup.select('main > section.page[data-part-code="2"]') if p.get('data-prd-group') and p['id']!='PRD-status']
    by_id={p['id']:p for p in pages}
    for p in pages:
        p['class']=list(dict.fromkeys(p.get('class',[])+['pv-page']))
        format_features(p)
    def write(pid,phase,intro,body):
        if pid in by_id:render(by_id[pid],phase,intro,body)
    def f(pid):return feature_table(by_id[pid])
    write('PRD-summary','Scope','Generate a Japan lead-management application to validate AIAE. Japan is the only POC market.',
          cards([('Platform','AIAE Lead Management POC','Requirements → design → plan → build → test → handover.'),('Validation output','Japan application','Comparable features and behaviour, a usable interface and 58 UAT cases.')])
          +'<h2>Included delivery boundaries</h2>'+table(['Area','Included scope'],[
              ('Build & check','Approved-tool generation, screen/data design, runnable code and automated checks.'),
              ('Workspace & controls','Japan projects, workflows, versions, permissions, traceability and required human gates; individual feature statuses still apply.'),
              ('API & changes','Approved-contract adapters, supplied test scores, mock business APIs and approved generated-code revisions.'),
              ('Handover & simulation','Independent MetLife operation; after review/handover, upload business/technical results for recommendations and approved replay.')])
          +ribbon('Read the status','New requirement = accepted addition, evidence still needed. Previously planned = earlier baseline, not completed delivery or a new commitment. Pending decision = inclusion not agreed.')
          +'<nav class="ps-links" aria-label="Product scope tables">'+''.join('<a href="#'+pid+'">'+label+' <b class="ref-page" data-target="'+pid+'"></b></a>' for pid,label in [('PRD-REGIONAL-PLATFORM','POC / future ·'),('PRD-NEW-REQUIREMENTS','New requirements ·'),('PRD-SCOPE-EXCLUSIONS','Exclusions ·')])+'</nav>'
          +ribbon('Controlled delivery','Development sandbox, approved test data and mock business connections. If a required tool is unavailable, supply a draft approach, dependency and next steps; do not claim an executable capability.'))
    # The additions index becomes two visual panels; every detailed feature is linked.
    p=by_id.get('PRD-NEW-REQUIREMENTS')
    if p:
        groups=[]
        for node in p.select('table.ps-new-register'):
            entries=[]
            for row in node.select('tbody tr'):
                name=row.th.get_text(' ',strip=True);a=row.find('a')
                entries.append((name,a['href']))
            groups.append(entries)
        if len(groups)==2:
            body='<div class="pv-register-grid">'
            for label,entries in zip(['Platform additions','Japan application additions'],groups):
                body+='<section class="pv-register-panel"><div class="pv-register-head"><b>'+str(len(entries))+'</b><h2>'+label+'</h2></div>'+table(['New requirement'],[('<a href="'+href+'">'+escape(name)+'<span aria-hidden="true">↗</span></a>',) for name,href in entries],'pv-new-table')+'</section>'
            body+='</div>'+ribbon('Status remains unchanged','All 18 are New requirement. Earlier planned features and pending decisions retain their labels; no feature is claimed as demonstrated without evidence.')
            p.h1.string='In scope · new requirements'
            write('PRD-NEW-REQUIREMENTS','In scope · new','18 new POC requirements. Select a feature for its behaviour and acceptance check.',body)
    p=by_id.get('PRD-SCOPE-EXCLUSIONS')
    if p:
        for row,(name,reason,alternative) in zip(p.select('tbody tr'),BUSINESS_COPY):
            cells=row.find_all(['th','td'],recursive=False);cells[1].string=reason;cells[2].string=alternative
        for badge in p.select('.ps-status'):badge.decompose()
        node=str(p.select_one('table'))
        write(p['id'],'Business exclusions','Business-feature exclusions. Platform boundaries and removal decisions follow.',
              '<h2>Keep preparation separate from live operation</h2>'+node+ribbon('Scope decisions','Priscilla records changes. Adding an excluded feature needs a separate decision. <a href="#OOS-PRD-business-scope">Detailed exclusion register →</a>'))
    p=by_id.get('PRD-SCOPE-BOUNDARIES')
    if p:
        records=p.select('tbody tr:not(.ps-removal-divider)')
        for row,(reason,alternative) in zip(records,DELIVERY_COPY):
            cells=row.find_all(['th','td'],recursive=False);cells[1].string=reason;cells[2].string=alternative
        write(p['id'],'Delivery exclusions','Out-of-scope boundaries and recorded removals. Required MetLife approvals still apply.',
              str(p.select_one('table'))+ribbon('Removal decisions','Priscilla Huang · 11 November 2026. Agnisha’s business agreement is unrecorded. <a href="#OOS-PRD-removals">Owner, reason, agreement and impact →</a>'))
    future=by_id.get('PRD-01')
    if future:future.h1.string='Future after the POC'
    write('PRD-01','Future scope','Possible product enhancements for a later phase. None is an approved delivery commitment.',
          ribbon('Confirmed future features','None agreed. The following are proposals for a separate product decision.')
          +table(['Possible future feature','What would change after the POC'],[
              ('Live API-connected journeys','Use approved live CRM and scoring responses instead of mocks and supplied test outputs.'),
              ('Outcome-based improvement recommendations','Use actual business outcomes instead of uploaded simulation results; retain human review of changes.'),
              ('Additional market configurations','Adapt workflows, language and local rules for another approved market; Japan remains the only POC market.'),
              ('Additional business workflows','Extend the platform beyond the agreed Japan lead-management workflows.')], 'pv-reference pv-future-table')
          +ribbon('Before any future delivery','Agree the feature, business owner, acceptance checks, dependencies, delivery phase and scope approval.')
          +ribbon('Still excluded','AIAE platform self-improvement remains excluded. Future recommendations concern the generated business application.'))
    write('PRD-DISCOVERY','Discovery','Turn Japan answers into reviewed, versioned build requirements.',
          route(['Capture','Clarify','Review','Version'])+'<h2>Discovery tools</h2>'+f('PRD-DISCOVERY')
          +ribbon('Before build','Questionnaire + interview + current-state evidence → gap assessment → business review → versioned requirements. Later simulation evaluates an existing application.'))
    write('PRD-CONTEXT-PACKAGE','Configuration','Make the agreed plan editable without losing its history.',
          route(['Export','Edit','Validate','Apply'])+'<h2>Context and reconfiguration</h2>'+f('PRD-CONTEXT-PACKAGE')
          +ribbon('Protect the baseline','Reject invalid/stale packages; preview differences and conflicts before applying a revised Japan configuration.'))
    phase=by_id.get('PRD-REGIONAL-PLATFORM')
    if phase:phase.h1.string='In scope · previously planned'
    baseline=fragment(f('PRD-REGIONAL-PLATFORM')).table
    if baseline:
        baseline['class']=['ps-feature-table','pv-planned-table']
        baseline.colgroup.decompose()
        baseline.thead.clear();baseline.thead.append(fragment('<tr><th scope="col">Planned feature</th><th scope="col">What the POC provides</th></tr>'))
        for row in baseline.select('tr[data-feature]'):
            assert row['data-delivery-status']=='Previously planned'
            row['aria-label']=row['data-feature']+': Previously planned'
            for badge in row.select('.ps-status'):badge.decompose()
            check=row.select_one('td.ps-check')
            check.decompose()
            scope=row.select_one('.clean-requirement');scope.clear()
            text=PLANNED_SCOPE_COPY[row['data-feature']]
            scope.append(fragment('<span class="ps-check">'+escape(text)+'</span>'))
    write('PRD-REGIONAL-PLATFORM','In scope · planned','Planned platform foundations. Planned journey features follow in the stage tables; delivery evidence is still required.',
          str(baseline)
          +ribbon('Data-design boundary','AIAE uses PostgreSQL. Generated POCs may use internal SQLite. MetLife confirms the design before generation.')
          +'<nav class="ps-links" aria-label="Feature scope details">'+''.join('<a href="#'+pid+'">'+label+' <b class="ref-page" data-target="'+pid+'"></b></a>' for pid,label in [('PRD-NEW-REQUIREMENTS','New requirements'),('PRD-SCOPE-EXCLUSIONS','Out of scope'),('PRD-01','Future after POC')])+'</nav>')
    write('PRD-WORKSPACE','Workspace','Keep projects, workflows and versions distinct; review every proposed difference.',
          route(['Project','Workflow','Version','Review'])+'<h2>Workspace capabilities</h2>'+f('PRD-WORKSPACE')
          +cards([('Project A','Baseline v1 → candidate v2','Make one approved change; retain its files, decisions and regression results.'),('Project B','Unchanged','Files, permissions and results remain independent.')]))
    write('PRD-PLATFORM-JOURNEYS','Human control','Configure optional reviews while keeping mandatory controls active.',
          route(['Signal','Journey rules','Required review','Simulated action'])+'<h2>Gates and orchestration</h2>'+f('PRD-PLATFORM-JOURNEYS'))
    write('RES-DISCOVERY','Input quality','Agree the operating inputs and test packs before dependent work starts.',
          '<h2>Capture measurable workload inputs</h2>'+table(['Input group','Record'],[
              ('Load','Leads/day, peak burst, active users, concurrent workflows, payload sizes and message/timer throughput.'),
              ('Service expectations','Latency by action, accessible UI needs and human review windows.'),
              ('Recovery & cost','Permitted data loss, recovery tolerance and cost ceiling. For every value: unit, source, owner and applicability.')])
          +'<h2>Prepare controlled evidence</h2>'+cards([
              ('Japanese content','Approved language pack','Proposed English UI; Japanese documents, customer drafts and advisor briefs. Retain original Japanese beside translation. Name reviewer/deputy; supply glossary, disclosures and a golden set.'),
              ('Synthetic data','Repeatable fixtures','QA uses schema-driven records, fixed seed and reserved fake IDs. Version locale/name/address and edge-case packs; never transform production rows. Scan every export and review samples; detection is not anonymity assurance.')])
          +ribbon('Language checks','Test mixed scripts, Kanji/Kana, punctuation, long names, dates/numbers, timezone boundaries, keyboard navigation and screen-reader labels. Unknown language or uncertain rule translation holds affected work.')
          +ribbon('Other markets','Outside this POC. A separate scope needs approved language, identifiers, formats, rules and positive/negative fixtures; Data, Compliance and language reviewers must approve activation.'))
    write('PRD-LANGUAGE-ACCESS','Language and access','English workspace. Approved Japanese source and generated content. Project-based permissions.',
          cards([('Workspace','English','Additional UI languages are outside scope. A later activation needs approved navigation, errors, accessibility, date/number formats and role terms.'),
                 ('Japan content','Japanese','Retain originals, detect script and record translation uncertainty. Hold unsupported or unclear rules for the qualified reviewer; use approved wording, templates and disclosures.')])
          +'<h2>Access and approval controls</h2>'+table(['Control','Required behaviour'],[
              ('Project / role','Control view, upload, edit, approve, test, export, delete and administer. Test allowed/denied actions through UI, API, jobs and downloads.'),
              ('Independent authority','Admin is not automatically approver. Separate author from required reviewer and builder from final UAT authority. Optional settings cannot waive mandatory controls.'),
              ('Language activation','Record market, locale/script, surface, reviewer/deputy, glossary/templates, golden/mixed-script cases, rendering/accessibility, thresholds, fallback and effective version. Missing/failed criteria keep it disabled.')])
          +ribbon('Acceptance evidence','Demonstrate supported/unsupported inputs, ambiguous translation, mixed scripts and denied actions using approved fixtures. No default export, deletion or admin access for requesters/agents. Other languages need separate scope and an approved pack.'))
    write('PRD-BASELINE-DECISIONS','Qualification','Keep baseline approval, candidate checks and operational readiness distinct.',
          cards([
              ('J0 · Before generation','Approve the input baseline','Japan Business + QA confirm reference owner/release, configuration, journeys, rules, permitted differences, supplied-score contract, fixtures/data dictionary, mocks and protected expected cases. Name Japanese reviewer/deputy and language criteria. Missing critical inputs hold generation.'),
              ('J1 · Generated result','Qualify the exact candidate','Compare deterministic behaviour, explanations, Japanese output, safe failure/recovery and requirement-to-test links. Keep expected/actual results, model/prompt/tool versions and defects. All mandatory cases pass; safety/critical failures block handover. Business + QA agree non-critical differences and retests.'),
              ('A · Platform readiness','Prove the controls','Platform, Technical and Security/Operations owners record gates, isolation, install/recovery tests, runbooks and trained receiving owners.'),
              ('B · POC readiness','Prove the package','Business, QA and Technical owners retain J1, build/scan/test evidence, limitations and reproducible handover. Readiness/receipt is separate from formal MetLife UAT acceptance.')])
          +ribbon('Separate coding benchmark','Engineering + QA first agree ten reproducible repository tasks and the proposed ≥8/10 first-pass target. All critical cases must pass; zero unresolved critical/high security findings. This does not replace the 58-case Japan UAT pack.')
          +ribbon('Reference limits','If the original model route is unavailable, approve/disclose a behaviour-based comparison; no same-model parity claim. Changed expected results require a new baseline and affected retests. All 58 cases remain accounted for.'))
    write('RES-ACCEPTANCE','Acceptance','Proposed development targets. Agree them before execution; no result is claimed as achieved.',
          '<div class="pv-metrics"><article><b>≤2 s</b><h2>Non-model API p95</h2></article><article><b>≤5 s</b><h2>Non-model API p99</h2></article><article><b>&lt;1%</b><h2>Server-error rate</h2></article></div>'
          +ribbon('Proposed workload','10 simultaneous reviewers, 100 saved runs, 30 minutes and the approved queued/active limits in <a href="#TDD-PROFILE">the shared profile</a>. Report model latency separately.')
          +'<h2>Evidence required for acceptance</h2>'+table(['Measure','Required check'],[
              ('Functional / security','All applicable mandatory cases pass; zero unresolved critical/high findings. Retain fixture/candidate hashes and independent expected results. <a href="#PRD-BASELINE-DECISIONS">Coding qualification is specified separately →</a>'),
              ('Capacity / recovery','Exercise profile queue, concurrency, upload and resource boundaries; safely reject excess load. Prove duplicate prevention, bounded cancellation and matching DB/Blob restore against proposed RPO/RTO. No production SLA.'),
              ('Engineering value','Proposed ≥20% reduction in active engineering hours on comparable tasks, with mandatory quality intact. Separately report request-to-sandbox time, waits, rework and cost. No conventional baseline means benefit unmeasured.'),
              ('Japan timing decision','Before UAT, Agnisha/Priscilla with Delivery/QA record Yes/No, baseline source, exclusions and reason. This proves neither cross-market portability nor live conversion uplift.')])
          +ribbon('Record each result','Definition, agreed target, workload, method, owner, version, actual value, passed/failed/untested and evidence. Approved targets and measured results remain pending.'))
    write('PRD-02','Lead-management stages','Feature status and behaviour across MetLife’s lead-management journey. Validate the selected capabilities against Japan.',
          f('PRD-02')
          +'<div class="pv-validation" id="PRD-SUCCESS"><div><b>58</b><span>original UAT cases</span></div><section><h2>Record every outcome</h2><div class="pv-results"><span>Passed</span><span>Failed</span><span>Untested</span></div><p>Usable sandbox interface, fixtures and unit/automated results. Link every ID to requirements, candidate version, expected/actual results, reviewer, evidence and reruns. Totals must equal 58; blocked/unrun cases are untested with reasons. Agree differences and pass thresholds before UAT. <a href="#BRD-JAPAN-VALIDATION">Business criteria →</a></p></section></div>')
    for pid,phase,intro in [('PRD-03','Capture and qualify','Retain source, identity, permission and priority through intake.'),('PRD-04','Route and engage','Assign the right owner; support permitted contact and human advice.'),('PRD-06','Outcomes and reporting','Record outcomes, continue permitted journeys and reconcile test results.')]:
        write(pid,phase,intro,f(pid))
    write('PRD-INTEGRATION','API integration','Generate and test adapters from approved contracts. Business-system connections are mocked.',
          route(['Approved contract','Generated adapter','Mock checks','Handover'])+'<h2>Integration requirements</h2>'+f('PRD-INTEGRATION')
          +ribbon('Contract readiness','An endpoint alone is insufficient: supply authentication, request/response formats, mappings and error cases before generation. Scoring fixtures are supplied outputs; no local calculation, model training or live scoring calls.')
          +ribbon('Existing applications','No direct import of unrelated source code, repositories, application archives or databases. Use approved APIs; approved documents/specifications may be references. Existing Japan/external systems remain externally owned; their takeover or maintenance is excluded.'))
    write('PRD-GENERATED-CODE','Generated changes','Revise AIAE-generated applications, including a small business-rule change.',
          route(['Request','Targeted change','Review & test','Sandbox'])+'<h2>Change the selected version</h2>'+f('PRD-GENERATED-CODE')
          +cards([('Preserve','Protect existing work','Keep requirement/context links, human-owned paths, unrelated behaviour and prior versions. Resolve conflicting edits or stale baselines before acceptance.'),
                 ('Recover','Keep a runnable baseline','Demonstrate recovery after a failed candidate. Only generated Japan applications and solution agents change; AIAE’s platform/guardrails stay unchanged. External applications remain API-connected.')]))
    write('PRD-PLATFORM-CHANGE','Governed delivery','Make changes traceable and release only a checked candidate.',
          route(['Decision','Version','Checks & gates','Sandbox CI/CD'])+'<h2>Governance capabilities</h2>'+f('PRD-PLATFORM-CHANGE')
          +ribbon('Required controls','Mandatory gates and failed checks block deployment. Optional review settings never override MetLife’s required controls.'))
    write('PRD-HANDOVER','Handover','MetLife can run the platform and generated POC, review a difference and request a change independently.',
          f('PRD-HANDOVER')
          +'<h2>One versioned operating package</h2>'+cards([
              ('Build','Code + configuration','Source, build/deployment instructions, dependency versions/licences, migrations, configuration templates and named repository/admin access.'),
              ('Operate','Run + recover','Install/upgrade instructions; fixtures/results, limits, runbooks, backup/restore, troubleshooting, diagnostics, logs and access administration.'),
              ('Own','Ownership','Named owners, knowledge transfer and unresolved dependencies. No embedded credentials, vendor-only access or dependence on Addlly-hosted services.')],3)
          +ribbon('Deployment & ownership','<strong>Before deployment:</strong> confirm MetLife host region, development environment, access, approved services/licences and dependencies. Reproduce build, fixtures, diff review, approved change and recovery. <strong>After handover:</strong> MetLife owns live integration, formal QA/UAT, mandatory reviews, production deployment, maintenance and operations.'))
    write('RES-REUSE','Asset ownership','Keep approved assets and exact versions in MetLife repositories.',
          route(['Register','Approve & pin','Upgrade or retire'])+'<h2>Ownership and lifecycle rules</h2>'+table(['Rule','Required control'],[
              ('Identify each asset','ID/type, source owner, semantic version, licence/hash, dependencies/compatible platform range, configuration schema, required controls, test pack, approver/reference and retirement date. Includes workflows, prompt skeletons, connector mocks and locale/test templates.'),
              ('Release & adopt','Source owner removes data/secrets; platform owner checks provenance, licence and tests. Pin approved versions in the Japan candidate and rerun checks.'),
              ('Upgrade safely','Patch: no silent contract change. Minor: optional configuration. Breaking change: major version + migration note. Existing projects stay pinned until owner acceptance.'),
              ('Retire / incident','Block withdrawn/vulnerable assets for new builds; identify consumers and notify owners. Assess existing candidates without automatic rewrites; retain replacement/retest records.')])
          +cards([('Ownership boundary','Managed + human-owned paths','Version the ownership manifest/CODEOWNERS. Custom code uses typed ports/events; generated changes include impact tests across the boundary.'),
                 ('Manual change','Rebaseline before reuse','Manual edits invalidate stale hashes. The owner must confirm the new baseline before accepting generated changes.')]))
    write('PRD-IMPROVEMENT','After review and handover','Simulate business-process improvement from uploaded Japan results.',
          '<h2>Included simulation requirement</h2>'+f('PRD-IMPROVEMENT')
          +'<h2>From results to an approved revision</h2>'+cards([
              ('01 · Upload','Validate the result packs','Authorised MetLife users supply approved business and technical packs tied to the reviewed candidate and fixtures. Validate source/provenance, schema, versions and completeness; flag missing evidence.'),
              ('02 · Recommend','Explain the proposed change','Compare results with expected outcomes. Rank workflow/code recommendations with evidence, rationale, impact, effort, cost and uncertainty; for example, revise a reminder rule after delayed handoffs.'),
              ('03 · Human decision','Accept or reject','MetLife decides before any generated-code change. No recommendation changes code or deploys by itself.'),
              ('04 · Replay','Compare baseline and candidate','For approved changes, show the diff and replay the same fixtures. Record original/revised results, overdue actions, routing, consent checks, failures and regressions.')])
          +ribbon('Simulation boundary','Approved non-production packs only. Missing/mismatched/unapproved evidence is inconclusive; never substitute production data. No live contact, score recalculation, model training or platform/permission/guardrail changes. Approved revisions deploy through development-sandbox CI/CD.'))
    write('PRD-CHANGE-COVERAGE','Coverage','Agree applicable cases and expected results before execution. These examples do not expand scope.',
          '<div class="pv-case-grid"><section><h2>Human-requested changes</h2><span class="pv-case-code">H-01–H-08</span><ul>'+''.join('<li>'+label+'</li>' for label in ['Approved content','Nurture branch','Incomplete-record validation','Approved-language message','Local consent/contact rule','New KPI','Changed business objective','Plan revised after review'])+'</ul></section><section><h2>Japan simulation</h2><span class="pv-case-code">O-01–O-08</span><ul>'+''.join('<li>'+label+'</li>' for label in ['Delayed handoff','Falling replies / rising unsubscribes','Low replies despite reads','Repeated classification corrections','Weak revival results','Incomplete handoffs','Changed approved customer priorities','Generated-solution errors / slowness'])+'</ul></section></div>'
          +'<h2>Shared acceptance rules</h2>'+table(['Check','Required evidence'],[
              ('Requested change','Trace requirement/context to affected agents, workflows and files. Preserve human-owned paths; retain diff, targeted/regression checks, new version and handover decision.'),
              ('Simulation','After handover: validate approved versioned results; show evidence-linked ranking by impact/effort/cost and a human decision. Replay only approved changes on the same fixtures.'),
              ('Inconclusive / regression','Reject or revise unsupported proposals. Retain baseline and reason for regression; no automatic promotion from sample data.')])
          +ribbon('Coverage and measurement','Technical Design holds all sixteen cases and expected evidence. Use mocks, supplied scores and sandbox CI/CD; no live contact, model training, platform self-improvement or production monitoring. Record task success, human corrections, first-pass quality, work/wait time and approved costs under the BRD plan; decide Japan time comparison before UAT.'))
    p=by_id.get('PRD-glossary')
    if p:
        node=str(p.select_one('table'))
        write(p['id'],'Terminology','',node+'<p class="pv-glossary-link"><a href="#PRD-status">Delivery-status definitions →</a></p>')
    for p in pages:
        for heading in p.select('.content > h2'):
            heading['class']=list(dict.fromkeys(heading.get('class',[])+['bc-heading']))
    # Keep baseline records as references to one detailed specification.
    references={
        'AIAE Lead Management POC':('PRD-feature-application-generation','Application generation'),
        'Foundation of Proven JP Lead Nurturing':('PRD-BASELINE-DECISIONS','Qualification controls'),
        'Japan POC configuration and revision':('PRD-GENERATED-CODE','Generated-code changes'),
        'Requirements Discovery':('PRD-DISCOVERY','Discovery tools'),
        'Continuous Learning':('PRD-IMPROVEMENT','Japan simulation'),
    }
    for p in pages:
        for row in p.select('tr[data-feature]'):
            target=references.get(row['data-feature'])
            if target and not row.select_one('.pv-spec-link'):
                if row.find_parent('table',class_='pv-planned-table'):
                    label=row.select_one('.pv-feature-label')
                    if label:
                        link=soup.new_tag('a',href='#'+target[0],attrs={'class':'pv-planned-link'})
                        label.wrap(link)
                else:
                    row.select_one('.ps-check').append(fragment('<br/><a class="pv-spec-link" href="#'+target[0]+'">'+target[1]+' →</a>'))
    style=soup.find('style',id='prd-visual-layout-style')
    if style:style.decompose()
    style=soup.new_tag('style',id='prd-visual-layout-style');style.string=Path(__file__).with_suffix('.css').read_text();soup.head.append(style)
