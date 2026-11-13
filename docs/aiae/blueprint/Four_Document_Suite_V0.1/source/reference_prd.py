"""Publish the reviewed PRD in the shared BRD visual language.

Functional records have one definition in redesign_prd.py. This module places
those records, acceptance checks and the controlled scope/decision registers.
"""
from copy import deepcopy
from pathlib import Path
from html import escape
from bs4 import BeautifulSoup

ROOT = Path(__file__).parent


def fragment(text):
    return BeautifulSoup(text, 'html.parser')


def build_reference_pages(soup, platform_records, journey_records, new_records):
    reference = BeautifulSoup((ROOT/'reference_prd_pages.html').read_text(), 'html.parser')
    template = reference.find(id='PRD-01')
    pages = {}
    topics = {}

    def page(pid, title, body, topic):
        p = deepcopy(template)
        p['id'] = pid
        p['class'] = ['page', 'suite-page', 'prd-page', 'reference-prd', 'prd-brd-style']
        p['data-part-code'] = '2'
        p['data-part-label'] = 'Product Requirements'
        p['data-reference-prd'] = 'true'
        p['data-prd-redesign'] = 'true'
        p.select_one('.ph span').string = '02 / Product Requirements · Review draft'
        content = p.select_one('.content')
        content.clear()
        content.append(fragment('<p class="prd-section-kicker">Product requirements / '+escape(topic)+'</p><h1>'+escape(title)+'</h1>'+body))
        pages[pid] = p
        topics[pid] = topic
        return p

    def table(headers, rows, css='reference-scope-table'):
        return ('<table class="'+css+'"><thead><tr>'
                + ''.join('<th scope="col">'+escape(h)+'</th>' for h in headers)
                + '</tr></thead><tbody>'
                + ''.join('<tr><th scope="row">'+r[0]+'</th>'
                          + ''.join('<td>'+c+'</td>' for c in r[1:])+'</tr>' for r in rows)
                + '</tbody></table>')

    def callout(title, text, green=False, amber=False):
        css = 'prd-handover' if green else 'prd-scope-note'
        if amber:
            css += ' prd-decision-note'
        return '<aside class="'+css+'"><b>'+title+'</b><p>'+text+'</p></aside>'

    def ref(pid, label):
        return '<a href="#'+pid+'">'+label+'</a>'

    records = {r[0]: r for r in platform_records+journey_records}
    records.update({r[0]: (r[0], r[1], 'New requirement', r[2], r[3], '') for r in new_records})

    def feature_table(ids, platform=False):
        rows = []
        for rid in ids:
            _, name, status, behaviour, check, _ = records[rid]
            origin = 'Planned' if status == 'Previously planned' else 'New'
            label = escape(name)
            if not platform:
                label += '<small class="prd-origin-tag" data-origin="'+origin+'">'+origin+' · In scope</small>'
            rows.append((label, '<p class="prd-behaviour">'+escape(behaviour)+'</p><p class="prd-acceptance"><b>Acceptance</b> '+escape(check)+'</p>'))
        dom = fragment(table(['AIAE capability' if platform else 'In-scope capability', 'Behaviour and acceptance'], rows, 'reference-scope-table reference-feature-table'))
        for row, rid in zip(dom.select('tbody tr'), ids):
            row.attrs.update({'id': rid, 'data-requirement-id': rid,
                              'data-delivery-status': records[rid][2], 'data-scope': 'in-scope'})
        return str(dom)

    cover = deepcopy(reference.find(id='PRD-cover'))
    cover['class'] = list(cover.get('class', [])) + ['blueprint-unified-page', 'prd-brd-cover']
    cover['data-part-code'] = '2'
    cover['data-part-label'] = 'Product Requirements'
    cover['data-reference-prd'] = 'true'
    cover['data-prd-redesign'] = 'true'
    for node in list(cover.find_all(string=True)):
        before = str(node)
        after = before.replace('Lead Nurturing POC', 'Lead Management POC').replace('V0.1', 'V0.2')
        if after != before:
            node.replace_with(after)
    for meta in cover.select('.publication-meta > div'):
        if 'Version' in meta.get_text():
            meta.find('b').string = '0.2'
        if 'Date' in meta.get_text():
            meta.find('b').string = '13 November 2026'
    cover.select_one('.publication-purpose').string = 'What AIAE will deliver, how the Japan POC will be checked, and where delivery responsibility ends.'
    cover.select('.publication-path li small')[-1].string = 'Independent MetLife operation'
    from part_cover_design import refine_cover
    refine_cover(cover, 'Priscilla')
    pages['PRD-cover'] = cover

    page('PRD-summary', 'Purpose and scope',
         '<div class="prd-purpose"><span class="prd-eyebrow">AIAE Lead Management POC</span><p>Validate AIAE by generating a usable Japan lead-management application from cleaned, agreed requirements.</p></div>'
         '<ol class="prd-flow"><li><span>01 · Agree</span><b>Japan baseline</b><p>Requirements, business rules and expected results.</p></li><li><span>02 · Generate</span><b>AIAE platform</b><p>Design, build, review and test the candidate.</p></li><li><span>03 · Validate</span><b>MetLife review</b><p>Assess the evidence and take over operation.</p></li></ol>'
         + table(['Deliverable', 'What MetLife receives'], [
             ('AIAE platform', 'Discovery, context, projects/versions, generation, review and controlled change capabilities.'),
             ('Japan application', 'Runnable application with a usable interface and the agreed lead-management behaviour. Exact reproduction of the reference UI is not required.'),
             ('Validation evidence', 'Platform feature checks, Japan UAT mapping, automated results, code differences and recorded decisions.'),
             ('Independent operation', 'Versioned platform/application code, configuration, setup, operating guidance and knowledge transfer. The Japan improvement simulation follows review and handover.')])
         + callout('Current boundary', 'Japan only, in a development environment. Supplied approved APIs or mocks use permitted test data. '+ref('PRD-scope', 'Delivery exclusions')+' define the limits.')
         + '<p class="prd-catalogue-note"><b>Labels:</b> Planned / New shows origin; listed features are in scope. Delivery requires evidence.</p>'
         + callout('Unavailable input or tool', 'Record the affected requirement, owner and next step. A draft approach is not a completed feature; mark its check untested with the blocking reason. Any scope change needs an explicit product decision.'), 'Purpose and deliverables')

    page('PRD-01', 'AIAE features · discovery and context',
         '<p class="prd-shared-labels"><b>All features:</b> Planned · In scope</p>'
         + feature_table(['F01','F02','F03','F04','F05'], True), 'Platform features')
    page('PRD-BUILD-FEATURES', 'AIAE features · design and build',
         '<p class="prd-shared-labels"><b>All features:</b> Planned · In scope</p>'
         + feature_table(['F07','F11','F06','F08'], True), 'Platform features')
    page('PRD-DELIVERY-FEATURES', 'AIAE features · test and handover',
         '<p class="prd-shared-labels"><b>All features:</b> Planned · In scope</p>'
         + feature_table(['F09','F10','F13','F14'], True)
         + '<p class="prd-boundary-note">Simulation recommends changes to the generated application; AIAE’s own agents, services, models and guardrails remain unchanged.</p>', 'Platform features')

    page('PRD-INTEGRATION', 'External integrations and dependencies',
         '<p class="prd-shared-labels"><b>Approved API integration:</b> Planned · In scope</p>'
         + feature_table(['F12'], True)
         + table(['Dependency / boundary', 'Required treatment'], [
             ('MetLife supplies the contract', 'Approved endpoint/method, authentication and access, request/response or batch format, field mappings, errors, examples, permitted operations and a named service owner.'),
             ('Endpoint or access unavailable', 'Generate the adapter and test mocks. Record connected, mocked and untested paths separately; a passing mock does not prove the real connection.'),
             ('Existing ML only', 'Use legacy scoring/propensity batch results or approved live endpoints. No new model creation, training, tuning, recalibration or hosting.'),
             ('Unrelated application code', 'Do not import or maintain applications AIAE did not generate. Connect through an approved API. '+ref('F11', 'AIAE-built code')+' remains editable after human development.')])
         + callout('Connection approval', 'MetLife’s service owner authorises the operation, access and test data before connection. Missing contract details block the affected adapter; other work may continue.'), 'Integration')
    pages['PRD-INTEGRATION'].select('table')[1].select('tbody tr')[2]['id']='X07'
    pages['PRD-INTEGRATION'].select('table')[1].select('tbody tr')[3]['id']='X06'

    stages = [
        ('PRD-02', 'Traffic generation and lead intent', 'Stages 1–2 · Prepare the audience and understand the enquiry.', ['J01','J02','J03','J04']),
        ('PRD-03', 'Lead capture and identity', 'Stage 3 · Receive permitted test leads and establish a reliable record.', ['J05','J06','P01','J07','P02','P03']),
        ('PRD-QUALIFICATION', 'Permission, qualification and priority', 'Stages 3–4 · Decide whether and how a lead may progress.', ['J08','J09','P04','P05']),
        ('PRD-04', 'Allocation, engagement and advice', 'Stages 5–7 · Route the lead, support contact and prepare the advisor.', ['J10','P06','P07','J11','P08','J12']),
        ('PRD-06', 'Conversion, nurture and reporting', 'Stages 8–11 · Record outcomes, manage follow-up and assess the journey.', ['J13','P09','J14','P10','J15']),
    ]
    for pid, title, intro, ids in stages:
        page(pid, title, '<p class="prd-catalogue-note">'+intro+'</p>'+feature_table(ids), 'MetLife business stages')
    pages['PRD-02'].select_one('.content').append(fragment(callout('Test capture, not a live acquisition channel', 'Forms and source fixtures validate the approved journey. Agent-led intake/routing is included. '+ref('PRD-business-scope', 'Business exclusions')+' cover campaign operation, D2C and chatbots.')))
    pages['PRD-QUALIFICATION'].select_one('.content').append(fragment(callout('Rules need business authority', 'The '+ref('PRD-RULES', 'business-rule register')+' identifies the values and examples to agree before affected build and tests. In-scope features remain included while those inputs are confirmed.')))

    page('PRD-RULES', 'Business rules to confirm',
         '<p class="prd-catalogue-note">Agnisha coordinates business confirmation with the Japan business owner. Store the agreed values, examples, owner and version with the Japan baseline.</p>'
         + table(['Rule group', 'Business input needed before affected work'], [
             ('Capture and identity', 'Required fields; permitted enrichment; confirmed-duplicate matching and merge precedence; treatment of uncertain identity; prospect/existing-customer flags.'),
             ('Permission and contact', 'Permitted purposes and channels; consent evidence/withdrawal; quiet hours, frequency limits and suppression rules. Unknown authority cannot be treated as permission.'),
             ('Scores, priorities and status', 'Meaning and permitted use of supplied scores; decision owner; missing/disputed-result treatment; persona confidence, priority tiers and status thresholds.'),
             ('Routing and advisor response', 'Sharing-agent return rule, permitted journey transitions and revival priority; location, language, capacity and skill constraints; response deadlines and escalation owner.'),
             ('Content and customer journeys', 'Authoritative Japanese wording, product facts, offers and disclosures; allowed servicing fields; expected outcomes for retention, renewal, referral, up-sell and cross-sell.'),
             ('Human decision points', 'For each required review: trigger, named approver/deputy, evidence, mandatory/optional setting and escalation. Missing mandatory approval blocks the affected action.')])
         + callout('Closure', 'Business confirms the rule set; Priscilla confirms its product interpretation and QA attaches positive, negative and boundary examples. Until recorded, dependent work is held or its check remains untested. No default threshold is invented.'), 'Business rules')

    page('PRD-ACCEPTANCE', 'Acceptance and validation evidence',
         '<p class="prd-catalogue-note">Agree expected results, pass thresholds, permitted differences and simulation criteria before UAT. The two validation tracks serve different purposes.</p>'
         + table(['Evidence area', 'Required evidence'], [
             ('AIAE platform', 'Demonstrate the checks beside each AIAE feature, including provided APIs, context/version protection, human gates, code changes, recovery and independent handover.'),
             ('Generated Japan application', 'Account for all 58 original UAT cases with their IDs, applicability and expected results. Map them to the stage requirements; add checks for in-scope behaviour the original pack does not cover.'),
             ('Automated checks', 'Record unit/automated results for expected, invalid, denied-access and failure cases against the exact candidate and approved data.'),
             ('Post-handover simulation', 'Use the approved upload, recommendation, human-decision and replay checks in '+ref('F14', 'simulated improvement')+'. Keep this evidence separate from the initial Japan validation.')])
         + callout('One result record per check', 'Requirement or case ID · candidate/context/data version · expected and actual result · Passed / Failed / Untested · evidence · reviewer. Failed or untested results need a reason, owner and next action.')
         + callout('MetLife acceptance', 'QA accounts for every case; Priscilla and Agnisha record the product/business decision and date. Untested does not mean passed. Permitted differences and failed-case treatment must be explicitly agreed; sign-off remains Approved or Not approved.', True)
         + '<p class="prd-boundary-note">The 58 cases do not by themselves prove every AIAE platform feature.</p>', 'Acceptance')

    page('PRD-QUALITY', 'POC quality and operating checks',
         '<p class="prd-catalogue-note">These checks apply to the platform and generated application where relevant. They do not assert production readiness.</p>'
         + table(['Quality area', 'Evidence required'], [
             ('Access and project separation', 'Using agreed roles, show that an unauthorised user cannot read, change or approve another project’s records. Keep project data and results isolated.'),
             ('Data and credentials', 'Use approved non-production/synthetic fixtures and access. Check exported evidence and logs for secrets and unnecessary customer data.'),
             ('Usability and Japanese output', 'An intended MetLife user completes the agreed tasks; validation errors and review outcomes are understandable. The qualified Japanese reviewer checks agreed terminology, disclosures and examples.'),
             ('Recovery and integrity', 'Retain valid prior context/code versions and traceable results after a failed change. Demonstrate the recovery check in '+ref('F09', 'controlled deployment')+' without silently overwriting accepted work.'),
             ('Performance and capacity', 'Record the environment, workload and observed task times. Agree expected volume, concurrency and response targets before a performance pass/fail claim; proposed technical limits are not approved acceptance targets.'),
             ('Independent operation', 'The receiving MetLife team performs the '+ref('F13', 'handover check')+' with the supplied package and access. List unresolved external services or permissions explicitly.')])
         + callout('Measurement decisions remain open', 'Agree any recovery-time/data-loss targets and whether time-to-build is compared with the Japan POC. If build time is measured, record matching scope, start/stop points, human effort and excluded waiting time.'), 'Non-functional requirements')

    page('PRD-platform-scope', 'Platform exclusions and ownership',
         '<p class="prd-catalogue-note">These enterprise responsibilities remain with MetLife; they are not AIAE product features.</p>'
         + table(['Excluded capability', 'Reason and delivery boundary'], [
             ('Automated system architecture', 'Enterprise/solution architecture design and approval remain MetLife responsibilities. AIAE supplies component notes, ER/data-flow diagrams and mappings for review.'),
             ('Single sign-on (SSO) / Entra', 'Identity registration and enterprise sign-in/role validation are MetLife setup dependencies. AIAE supplies setup notes; required POC permissions still apply.'),
             ('CAF, networks and enterprise pipelines', 'MetLife controls environment provisioning and authorised infrastructure changes. AIAE supplies draft templates/guidance and deploys the approved candidate within the available development environment.')])
         + callout('Three recorded product removals', ref('OOS-PRD-removals', 'ARB workflow, enterprise approval/evidence administration, and budget/time management')+' have one decision record covering their impact and outstanding business agreement.')
         + callout('Approval controls still apply', 'Excluding enterprise administration does not remove required POC human gates, audit history, test evidence or MetLife’s formal sign-off.'), 'Platform boundaries')
    pages['PRD-platform-scope'].select_one('tbody tr')['id']='X09'

    page('PRD-scope', 'Delivery exclusions',
         table(['Out of scope', 'Reason / responsibility boundary'], [
             ('Production data and credentials', 'The POC uses approved non-production/synthetic data. Production customer, lead, policy and business records, production reads/writes and credentials are excluded; do not copy real customer data into fixtures.'),
             ('Production operation', 'The POC validates a development candidate. Live customer communication, production release, monitoring and maintenance remain MetLife’s separate delivery responsibility.'),
             ('Unapproved external access', 'Only authorised supplied APIs and legacy ML routes may be used. Direct external database access and unapproved operations are excluded. '+ref('PRD-INTEGRATION', 'Integration boundaries')+' also cover unrelated code and new model development.'),
             ('Other markets and regional sharing', 'The approved validation scope is Japan. Other markets, rollout and cross-region sharing of project/customer data, memory, indexes, logs, telemetry or backups need separate scope and activation approval.'),
             ('AIAE platform self-improvement', 'The included simulation changes the generated business application after human approval. Autonomous modification of AIAE agents, services, models, permissions or guardrails is excluded.')])
         + callout('Future scope · separate decision', 'Production operation, additional markets and improvement from live market outcomes may be considered after the POC. No later-phase feature, date or delivery commitment is approved by this PRD.', amber=True), 'Delivery boundaries')
    for index, rid in [(0,'X05'),(3,'X04'),(4,'X08')]:
        pages['PRD-scope'].select('tbody tr')[index]['id']=rid

    page('PRD-business-scope', 'Business-feature exclusions',
         '<p class="prd-catalogue-note">The exclusions below have one authoritative scope record; the stage tables contain only included requirements.</p>'
         + table(['Out-of-scope feature', 'Rationale and included alternative'], [
             ('Campaign operation', 'The POC prepares and reviews campaign inputs; it does not run acquisition. Publishing/activation, targeting controls, bids, budgets, schedules, traffic routing and campaign-performance optimisation are excluded. Audience design, briefs and content review remain included.'),
             ('Chatbots and conversational AI', 'Creation of conversational lead-capture applications is outside AIAE’s agreed delivery capability. Controlled test forms remain included.'),
             ('D2C intake and routing', 'The approved channel scope is agent-led. Live direct-to-consumer acquisition and routing are excluded; returning a lead to its sharing agent and approved advisor handoff remain included.'),
             ('Advisor coaching and role-play', 'Training simulations are excluded; the POC supports the advisor’s current lead through briefs, suggested actions and talking points.'),
             ('Sales win/loss analysis', 'Diagnostic sales analysis is excluded; outcome recording and source-to-sale reporting from test events remain included. Approved supplied APIs or mocks can provide those outcomes.')])
         + callout('Changing an exclusion', 'A separate product decision must state the reason, owner, business agreement and delivery impact before the requirement is added. These boundaries do not remove the Planned or New features already in scope.'), 'Business boundaries')
    for index, rid in [(0,'X01'),(1,'X02'),(3,'X03'),(4,'X10')]:
        pages['PRD-business-scope'].select('tbody tr')[index]['id']=rid

    page('OOS-PRD-removals', 'Recorded product removals',
         '<p class="prd-catalogue-note"><b>Decision maker:</b> Priscilla Huang · <b>Decision date:</b> 11 November 2026.<br>These three items are removed by product decision.</p>'
         + table(['Removed capability', 'Rationale and impact'], [
             ('Architecture Review Board (ARB) workflow', 'Use MetLife’s architecture process. AIAE supplies review documents; MetLife submits, tracks and approves them. There is no AIAE ARB administration screen.'),
             ('Enterprise approval / evidence administration', 'Use MetLife’s governance tools for formal administration and records. POC human gates, traceability, check results and handover evidence remain included.'),
             ('Budget and time management', 'Use MetLife’s project processes for budgets, cost approvals, schedules and time records. Agreed engineering measurement can still be performed.')])
         + callout('Business agreement is not recorded', 'For each removal, Agnisha must record agreement or disagreement, date and treatment of the impact. The product removal is recorded; business closure is not claimed.', amber=True), 'Product decisions')

    page('PRD-glossary', 'Glossary and definitions',
         table(['Term', 'Meaning'], [
             ('AIAE', 'AI-First Adaptive Engineering: the platform being validated.'),
             ('Japan reference / candidate', 'Existing Japan lead-management baseline / the comparable application generated by AIAE.'),
             ('Development environment', 'Controlled non-production environment for building, deploying and testing with approved data and APIs or mocks.'),
             ('Context package', 'Versioned requirements, workflows, agents, rules, controls, integrations and implementation plan.'),
             ('Human gate', 'Named review, approval or escalation at a required stage. Mandatory controls cannot be disabled.'),
             ('API / CRM', 'Service interface with an endpoint and request/response contract / customer relationship management application.'),
             ('Batch / live model endpoint', 'Existing model output supplied as a dataset or through an approved service. AIAE consumes the result; it does not build the model.'),
             ('Mock', 'Controlled substitute for an unavailable service. Results prove only the behaviour tested against that substitute.'),
             ('UAT', 'MetLife user acceptance testing of the generated application against agreed cases and expected outcomes.'),
             ('Improvement simulation', 'Post-handover upload of Japan results, recommendations, human decision and approved application replay; no AIAE platform modification.'),
             ('Planned / New', 'Earlier-plan requirement / added requirement. Both are in scope in the feature tables; neither means completed or demonstrated.'),
             ('Out of scope / Removed / Future', 'Excluded now / explicitly removed by product decision / subject to a separate later delivery decision.')]), 'Terminology')

    order = ['PRD-cover','PRD-contents','PRD-summary','PRD-01','PRD-BUILD-FEATURES','PRD-DELIVERY-FEATURES',
             'PRD-02','PRD-03','PRD-QUALIFICATION','PRD-04','PRD-06','PRD-INTEGRATION',
             'PRD-ACCEPTANCE','PRD-QUALITY','PRD-RULES',
             'PRD-platform-scope','PRD-scope','PRD-business-scope','OOS-PRD-removals','PRD-glossary']
    contents = deepcopy(reference.find(id='suite-contents'))
    contents.attrs.update({'id':'PRD-contents', 'class':['page','suite-page','v24-contents-page','v24-local-contents'],
                          'data-part-code':'2','data-part-label':'Product Requirements','data-reference-prd':'true',
                          'data-prd-redesign':'true','data-part-contents':'true','data-design-template':'contents'})
    contents.select_one('.ph span').string = 'AIAE · Product Requirements'
    content = contents.select_one('.content')
    content['class'] = ['content','suite-copy']
    content.clear()
    sections = [
        ('PRD-summary','PRD-summary','Purpose and scope'),
        ('PRD-01','PRD-DELIVERY-FEATURES','AIAE features'),
        ('PRD-02','PRD-06','POC capabilities across MetLife stages'),
        ('PRD-INTEGRATION','PRD-INTEGRATION','External integrations and dependencies'),
        ('PRD-ACCEPTANCE','PRD-QUALITY','Acceptance, quality and handover'),
        ('PRD-RULES','PRD-RULES','Business rules'),
        ('PRD-platform-scope','OOS-PRD-removals','Exclusions, product decisions and future scope'),
        ('PRD-glossary','PRD-glossary','Glossary and definitions'),
    ]
    entries = ''
    for number, (pid, end, label) in enumerate(sections, 1):
        code = f'{number:02d}'
        for page_id in order[order.index(pid):order.index(end)+1]:
            pages[page_id]['data-prd-section'] = code
            pages[page_id].select_one('.prd-section-kicker').string = 'Product requirements / '+code+' · '+label
        page_range = '<span class="ref-page" data-target="'+pid+'"></span>'
        if pid != end:
            page_range += '<span aria-hidden="true">–</span><span class="ref-page" data-target="'+end+'"></span>'
        entries += ('<a class="v24-toc-row" href="#'+pid+'"><span class="v24-toc-label">'
                    + '<span class="prd-toc-index" aria-hidden="true">'+code+'</span>'+escape(label)
                    + '</span><span class="v24-toc-dots" aria-hidden="true"></span>'
                    + '<b class="prd-toc-range">'+page_range+'</b></a>')
    content.append(fragment('<h1>Contents</h1><p class="v24-toc-intro">Product Requirements</p><nav class="v24-toc-grid toc-single-column" aria-label="Product Requirements contents"><div class="v24-toc-column"><div class="toc-column-label"><span>Section</span><span>Page</span></div>'+entries+'</div></nav><p class="v24-full-contents"><a href="#MASTER-contents">← Blueprint contents</a></p>'))
    pages['PRD-contents'] = contents
    return [pages[pid] for pid in order]
