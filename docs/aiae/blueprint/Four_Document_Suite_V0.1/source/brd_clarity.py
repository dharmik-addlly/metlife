"""Concise business requirements with explicit owners, evidence and scope boundaries."""
from pathlib import Path
from bs4 import BeautifulSoup

def frag(html):return BeautifulSoup(html,'html.parser')
def table(headers, rows):
    return '<table class="bc-table"><thead><tr>'+''.join('<th scope="col">'+h+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr><th scope="row">'+r[0]+'</th>'+''.join('<td>'+v+'</td>' for v in r[1:])+'</tr>' for r in rows)+'</tbody></table>'
def cards(items, cols=2):
    return f'<div class="bc-cards bc-cols-{cols}">'+''.join(f'<article><h2>{title}</h2><p>{body}</p></article>' for title,body in items)+'</div>'
def flow(items):
    return '<ol class="bc-flow">'+''.join(f'<li><b>{i:02}</b><h2>{title}</h2><p>{body}</p></li>' for i,(title,body) in enumerate(items,1))+'</ol>'
def note(title,body):return f'<aside class="bc-note"><strong>{title}</strong><p>{body}</p></aside>'
def lanes(items):
    return '<div class="bc-lanes">'+''.join(f'<article><h2>{title}</h2><p>{body}</p></article>' for title,body in items)+'</div>'
def steps(items):
    return '<div class="bc-steps">'+''.join(f'<div><b>{i:02}</b><h2>{title}</h2><p>{body}</p></div>' for i,(title,body) in enumerate(items,1))+'</div>'
def tiles(items):
    return '<div class="bc-tiles">'+''.join(f'<article><span>{label}</span><h2>{title}</h2><p>{body}</p></article>' for label,title,body in items)+'</div>'
def ribbon(title,body):return f'<aside class="bc-ribbon"><h2>{title}</h2><p>{body}</p></aside>'

BRD_SEQUENCE = (
    'BRD-01', 'BRD-04', 'BRD-JOURNEYS', 'BRD-CHANNELS', 'BRD-REVIEWS',
    'BRD-ASSESSMENT', 'BRD-REGIONAL', 'BRD-03', 'BRD-JAPAN-VALIDATION',
    'BRD-IMPROVEMENT', 'BRD-MEASUREMENT', 'BRD-05', 'BRD-glossary',
)
BRD_TITLES = {
    'BRD-ASSESSMENT': 'How Japan manages leads today',
    'BRD-REGIONAL': 'Agree the Japan POC reference',
    'BRD-IMPROVEMENT': 'Business needs and later improvement',
    'BRD-MEASUREMENT': 'How we judge the POC’s value',
    'BRD-05': 'Handover and business acceptance',
}

def order_brd(soup):
    """Keep business context, baseline, validation and acceptance in reading order."""
    anchor=soup.find(id='BRD-contents') or soup.find(id='BRD-cover')
    for pid in BRD_SEQUENCE:
        page=soup.find(id=pid)
        if page is not None and anchor is not None:
            anchor.insert_after(page.extract())
            anchor=page

PAGES={
'BRD-JOURNEYS':('Understand','The customer relationship changes the entry point and advice needed. Both journeys need permission, an owner and a visible outcome.',
 '<div class="bc-journey-lanes">'+''.join('<article><span class="bc-lane-label">'+label+'</span><h2>'+title+'</h2><ol>'+''.join('<li><b>'+stage+'</b><p>'+body+'</p></li>' for stage,body in rows)+'</ol></article>' for label,title,rows in [
 ('New customer','Interest → first relationship',[
 ('Identify','Start with interest or an enquiry. Resolve identity; leave uncertain records unclassified.'),
 ('Assign & contact','Confirm permission and need. Assign an agent or team; retain agent-led ownership.'),
 ('Advise & decide','Authorised advice → proposal → application. Record sale, decline, withdrawal or follow-up.'),
 ('Continue','Nurture, revive, hold or retire eligible non-converted leads; support customers after sale.')]),
 ('Existing customer','Known relationship → new need',[
 ('Confirm','Confirm identity, relationship owner and the appropriate entry stage; earlier stages may be complete.'),
 ('Understand','Use permitted policy, servicing and interaction context. Retain the servicing/sharing agent; avoid competing contact.'),
 ('Advise & decide','Support renewal, retention, up-sell or cross-sell. Distinguish sale, renewal, servicing and no additional need.'),
 ('Continue','Record the outcome, post-sale support and permitted future engagement.')])])+'</div>'+
 '<h2 class="bc-heading">Keep the customer in control</h2>'+steps([
 ('Classify correctly','A dormant prospect is not a lapsed policyholder. A person resolves uncertain matches.'),
 ('Respect choices','Apply withdrawal, contact preferences and permitted purpose throughout.'),
 ('Keep case evidence','Record entry stage, owner, expected outcome and permitted follow-up.')])),
'BRD-glossary':('Terminology','',
 table(['Term','Meaning'],[
 ('Lead','A potential sales opportunity recorded for follow-up.'),
 ('Lead management','Managing traffic, lead capture, qualification, assignment and follow-up through to a recorded sale or non-sale outcome.'),
 ('Agent-led channel','A channel where a human insurance agent or advisor receives and follows up leads.'),
 ('New customer','A prospect who does not yet have a customer relationship with MetLife.'),
 ('Existing customer','A person who already has a customer relationship with MetLife. Use their data only for approved purposes.'),
 ('Business gap','A difference between how work is done today and the required business outcome. Confirm it before build.'),
 ('Japan baseline','The agreed Japan requirements, expected behaviour and test cases used to assess the application generated by AIAE.'),
 ('POC (Proof of concept)','A limited, controlled test that shows whether a solution can work. It does not confirm production readiness.'),
 ('UAT (User acceptance testing)','MetLife’s review against agreed business expectations and the existing 58 Japan test cases.') ])),
'BRD-JAPAN-VALIDATION':('Validate','Match the agreed Japan features and behaviour through a usable interface. Screens, styling and layout may differ; an exact UI copy is not required.',
 '<div class="bc-validation-pair"><article><span>Reference</span><h2>Existing Japan POC</h2><p>Agreed features, behaviour and business outcomes</p></article><b aria-hidden="true">↔</b><article><span>Candidate</span><h2>AIAE-generated application</h2><p>Created from the cleaned Japan requirements</p></article></div>'+
 '<h2 class="bc-heading">Demonstrate, then review</h2>'+flow([
 ('Agree how to pass','Before UAT, Business and QA owners agree expected results, success criteria, pass thresholds, permitted differences and simulation criteria.'),
 ('Generate & check','Provide a usable interface in the development sandbox, approved Japan test data and mock business interfaces. Run unit and automated checks.'),
 ('Review with MetLife','Compare actual and expected features, journeys, rules and human decisions. Link evidence and defects to the tested application version.')])+
 '<div class="bc-validation-evidence"><div><b>58</b><span>original UAT cases<br>all accounted for</span></div><div><h2>Record every outcome</h2><ul><li>Passed</li><li>Failed</li><li>Untested</li></ul><p>Keep case IDs, reasons and evidence, including why a case was not tested.</p></div></div>'+
 ribbon('Decision evidence','Report applicable cases, mandatory passes, failures and accepted differences. Leave unresolved results visible for MetLife’s acceptance decision; the demonstration proves POC capability in the sandbox.')),
'BRD-01':('Understand','Connect traffic, leads and sales so each opportunity has a clear owner, permitted next action and recorded outcome.',
 '<div class="bc-business-hero" id="BRD-02"><span>Business objective</span><h2>One connected lead-management journey</h2><div class="bc-hero-route"><b>Traffic</b><i aria-hidden="true">→</i><b>Lead</b><i aria-hidden="true">→</i><b>Sale / non-sale</b></div><p>Continue permitted follow-up for prospects and existing customers.</p></div>'+
 '<h2 class="bc-heading">Three business needs</h2>'+cards([
 ('Know the customer','Resolve missing information and duplicates across sources before choosing the next action.'),
 ('Make ownership clear','Retain the responsible agent or team. Know who acts next, by when and whether contact is permitted.'),
 ('See the outcome','Connect the source, activity and result. Show progress, stalled opportunities and follow-up still needed.')],3)+
 '<h2 class="bc-heading">From business need to POC delivery</h2><div class="bc-document-flow"><div><b>BRD</b><p>Agree outcomes, journeys, rules and decisions.</p></div><span aria-hidden="true">→</span><div><b>PRD</b><p>Define capabilities, delivery status and scope.</p></div><span aria-hidden="true">→</span><div><b>AIAE</b><p>Generate the application from the agreed request.</p></div></div>'+ribbon('Focus of this POC','Validate AIAE Lead Management by recreating the agreed Japan POC. The business journey guides the build; it does not make every journey capability a delivery commitment.')),
'BRD-CHANNELS':('Understand','Keep acquisition source separate from later contact channel. Link each lead to its source, responsible owner and outcome.',
 '<h2 class="bc-heading">Recognise each entry route</h2>'+lanes([
 ('Organic / owned digital','Capture enquiry, source, permitted identity, consent and the receiving Japan team or advisor.'),
 ('Paid campaigns','Retain campaign, traffic, lead quality and outcomes. Marketing confirms attribution and available costs.'),
 ('Agent-led · in scope','Keep the sharing agent, permission and referral context through intake and routing.'),
 ('Existing-customer app / portal','Confirm identity, purpose, permitted relationship context, entry stage and servicing owner.'),
 ('Other routes','Confirm actual Japan usage and differences. D2C delivery remains out of scope.')])+
 '<h2 class="bc-heading">Compare performance by channel</h2>'+tiles([
 ('Acquisition','Traffic → lead','Leads or enquiries ÷ eligible traffic, by period. Include available abandonment and missing attribution.'),
 ('Conversion','Lead → sale','Qualified leads, accepted handoffs and policy sales for the same cohort; separate new and existing customers.'),
 ('Service','Timely, permitted follow-up','Response time, overdue handoffs, duplicates, invalid leads and consent completeness.'),
 ('Contribution','Source → sale','Channel mix and sales contribution. Cost per lead or sale requires approved, comparable cost data.')])+
 ribbon('Use comparable measures','MetLife agrees definitions, period, denominator, attribution, data owner and baseline. Show missing data. Test data and mocks do not prove live channel performance.')),
'BRD-REVIEWS':('Understand','Human owners make customer decisions. Required approvals apply at the relevant stages; optional checkpoints can be configured.',
 '<div class="bc-gates">'+''.join(f'<article><b>{i:02}</b><div><h2>{stage}</h2><span>{owner}</span></div><p>{body}</p></article>' for i,(stage,owner,body) in enumerate([
 ('Confirm the customer','Data Owner','Resolve uncertain matches, duplicates and ownership disputes before using customer information.'),
 ('Prioritise & assign','Business Owner / distribution supervisor','Confirm priority, receiving owner and overdue handoffs. Retain the sharing agent.'),
 ('Approve contact','Marketing / Compliance / Privacy','Approve purpose, channel and content. Stop affected contact if permission is withdrawn or required approval is missing.'),
 ('Give suitable advice','Authorised advisor','Own advice and suitability. Review recommendations before customer decisions.'),
 ('Confirm proposal & sale','Underwriting / authorised functions','Own pricing, eligibility and underwriting; record the approved sale or non-sale outcome.')],1))+'</div>'+
 ribbon('Supplied scores & propensity','The Business Owner defines what each result means and how it may be used. The supervisor resolves missing or disputed results before any affected action.')+
 '<h2 class="bc-heading">When a decision is missing or disputed</h2>'+steps([
 ('Pause','Hold affected work; assign an owner and deadline.'),
 ('Decide & record','Keep evidence, reason, decision-maker, date and approval, rejection or override conditions.'),
 ('Resume or stop','Recheck permissions and approvals. Record the outcome and next owner; silence is not approval.')])+
 '<p class="bc-control-line"><strong>Required Japan controls stay active.</strong> MetLife names reviewers and uses its existing approval processes.</p>'),
'BRD-ASSESSMENT':('Assess','Establish how Japan actually works today. Use the findings as evidence for the build decision.',
 '<h2 class="bc-heading">Ask six practical questions</h2>'+cards([(title,body) for _,title,body in [
 ('Journey','Where do leads enter and exit?','Trace the 11 stages and repeat routes for new/existing customers, dormant prospects and lapsed policyholders.'),
 ('Ownership','Who acts and receives each handoff?','Confirm channels, sharing/servicing agents, receiving teams, volumes and response expectations.'),
 ('Information','Which data may be used?','Confirm fields, owners, completeness, consent and permitted use; existing records do not grant access.'),
 ('Controls','Who decides and escalates?','Identify required Japan reviews, approvals, overrides and escalation routes.'),
 ('Performance','Where does work break down?','Find delays, drop-off, duplicates and poor follow-up. Label estimates and unconfirmed starting measures.'),
 ('Evidence','How will we establish the facts?','Use structured interviews and a Japan questionnaire, supported by approved documents, walkthroughs, blank forms, anonymised examples or aggregates.')]])+
 '<h2 class="bc-heading">Keep one evidence record</h2>'+lanes([
 ('What happens','Stage, channel, customer type, actual activity, responsible role and outcome.'),
 ('Who supplied it','Contributor, date, supporting evidence and the owner who confirms the final business account.'),
 ('What remains uncertain','Confirmed / partly confirmed / differs from reference / not applicable / not done. Record unknowns, dependencies, resolving owner and any build blocker.')])+
 ribbon('Confirm actual practice','MetLife coordinates interviews. AIAE analyses answers and flags uncertainty; the Business Owner confirms the account. Keep today’s process separate from desired changes.')),
'BRD-REGIONAL':('Baseline','Freeze a clear reference before generation, so MetLife can compare the application fairly.',
 '<h2 class="bc-heading">Identify three baseline assets</h2>'+flow([
 ('Cleaned requirements','Name the agreed version covering Japan journeys, stages, channels, ownership and handoffs.'),
 ('Existing Japan POC','Identify its version and supporting evidence of proven behaviour and required governance controls.'),
 ('58 original UAT cases','Keep every original case ID linked to its requirement, expected result and approved test data.')])+
 '<h2 class="bc-heading">Resolve the comparison decisions</h2>'+lanes([
 ('Applicability','State which requirements and cases apply. Explain exclusions while keeping all original cases visible.'),
 ('Permitted differences','Agree allowed changes to outcomes, data, contact permissions, human decisions and performance measures before affected work starts.'),
 ('Japanese authority','Name a qualified Japanese business reviewer. Agree the authoritative wording, disclosures and expected outcomes for validation before UAT.'),
 ('Open questions','Name an owner and resolution for each missing input or disputed difference. Missing evidence is not approval; stay within PRD scope.')])+
 ribbon('Baseline record','Record versions, evidence, permitted differences, owners and agreement dates before generation. Keep unresolved items visible.')),
'BRD-03':('Agree','A business gap is the difference between current practice and the required outcome. Confirm the evidence before deciding what to build.',
 '<div class="bc-path"><b>Compare</b><span aria-hidden="true">→</span><b>Prioritise</b><span aria-hidden="true">→</span><b>Agree action</b></div>'+
 '<h2 class="bc-heading">Example · keep the sharing agent visible</h2>'+cards([
 ('Current practice','A handoff record omits the sharing agent. Confirm this through an approved example or interview.'),
 ('Required outcome','The receiving team can identify the sharing agent and trace the handoff response.'),
 ('Business gap','Ownership is lost at handoff. Confirm the affected stage, customer type, channel and customer impact.')],3)+
 '<h2 class="bc-heading">Make each gap actionable</h2>'+lanes([
 ('Evidence & priority','Record actual versus required practice, business value, customer impact, evidence, unknowns, dependencies, priority and owner.'),
 ('Agreed response','Choose proceed, clarify, defer or request scope change. Missing evidence does not prove a capability is absent.'),
 ('Acceptance','State the expected result, an example, reviewer and decision date. The Business Owner agrees priority needs before build.')])+
 ribbon('Ready to build?','Confirm PRD scope, approved data and tools, dependencies, decisions and the proposed approach. Resolve blockers before affected work starts.')),
'BRD-IMPROVEMENT':('Agree','Initial gaps guide the build. After review and handover, uploaded Japan results support a separate simulation of business-process improvement.',
 '<div class="bc-stage-stack bc-improvement-phases">'+''.join('<article><div class="bc-phase-header"><b>'+number+'</b><div><span>'+timing+'</span><h2>'+title+'</h2></div></div><div class="bc-phase-columns">'+''.join('<section><h3>'+label+'</h3><p>'+body+'</p></section>' for label,body in columns)+'</div></article>' for number,timing,title,columns in [
 ('01','Before build','Agree the initial need',[
 ('Input','Confirmed current practice, Japan reference and evidenced gaps.'),
 ('Decision','MetLife agrees priorities, expected results and owners; resolve blockers.'),
 ('Outcome','The agreed need informs PRD scope and POC design.')]),
 ('02','After review and handover · POC demonstration','Simulate improvement from Japan results',[
 ('Upload & recommend','MetLife uploads approved business and technical results for the handed-over version. AIAE recommends changes with evidence, impact, effort and cost.'),
 ('Human approval','MetLife accepts or rejects each recommendation before any change to the generated application.'),
 ('Replay & compare','Apply only approved changes. Replay the same Japan cases; compare original/revised results and record failures and regressions.')]),
 ('03','After rollout · Outside this POC','Review real business improvement',[
 ('Input','MetLife uses live outcomes and operational feedback against agreed baselines and targets.'),
 ('Decision','Business and Operations owners approve changes, intended benefit, scope and validation.'),
 ('Outcome','MetLife measures comparable periods/cohorts, discloses limitations and follows its change process.')])])+'</div>'+
 ribbon('AIAE platform stays unchanged','Recommendations concern the generated Japan application. AIAE’s own behaviour, models, permissions and guardrails stay unchanged. Use approved test data; simulated results do not establish live business benefit.')),
'BRD-05':('Handover','MetLife can run the delivered POC and request a change independently. Acceptance applies to an identified version.',
 '<h2 class="bc-heading">One versioned handover package</h2>'+cards([
 ('Application & setup','Source code, configuration, setup guide, operating procedures and knowledge transfer.'),
 ('Evidence & decisions','Agreed request, baseline and gap decisions; repeatable cases, actual results and version links.'),
 ('Open items & ownership','Known limitations, draft approaches, dependencies, resolving owners and agreed next steps.')],3)+
 '<h2 class="bc-heading">Prove the handover works</h2>'+steps([
 ('MetLife runs it','The receiving team follows the guide, starts the exact version and repeats the demonstration independently.'),
 ('MetLife requests a change','The team can identify a business-rule change, raise it through the agreed process and state the expected result.'),
 ('MetLife reviews the evidence','The named approver assesses the candidate, validation results and open items against agreed acceptance criteria.')])+
 '<div class="bc-decision"><strong>Decision for the exact version</strong><div><b>Approved</b><b>Not approved</b></div><p>Record the approver and decision date. If not approved, correct agreed findings and recheck.</p></div>'+
 ribbon('MetLife’s later responsibilities','Enhancements, live integration, downstream QA/UAT and approvals, production deployment, maintenance and operations. The POC handover does not perform these activities.')),
'BRD-MEASUREMENT':('Validate','Judge POC value through quality, delivery effort and the receiving team’s ability to operate it.',
 ribbon('Agree the comparison','Before measurement, record comparable scope, conventional-delivery baseline, targets, tasks, expected results, pass criteria and method. Do not treat unrecorded targets as achieved.')+
 '<div class="bc-value-scorecard">'+''.join('<article><div class="bc-value-question"><span>'+number+'</span><h2>'+question+'</h2><small>'+owner+'</small></div><div class="bc-value-evidence">'+''.join('<p><strong>'+label+'</strong> '+body+'</p>' for label,body in evidence)+'</div></article>' for number,question,owner,evidence in [
 ('01','Does it work?','Business + QA',[
 ('Quality:','Use the Japan validation results. Count tasks accepted without repair out of all tasks evaluated; record correction cycles and issue severity.')]),
 ('02','What did it take?','Engineering · Delivery · Budget Owner',[
 ('Effort:','Active hours by role from discovery to handover, including review, testing and correction. Separate onboarding and governance.'),
 ('Time:','Accepted requirements to sandbox-ready candidate. Separate active work, queues, reviews and service waits. Before UAT, decide Yes/No on comparison with the Japan POC; agree start, end and exclusions.'),
 ('Cost:','People hours and approved service usage, using the <a href="#TDD-COST">cost method</a>. MetLife records rates and allocations in its existing systems.')]),
 ('03','Can MetLife run it?','Platform + QA',[
 ('Repeatability:','Measure setup, test replay, restart, restore and duplicate prevention for the exact version against agreed development-environment targets.')])])+'</div>'+
 '<div class="bc-decision"><strong>Business + Engineering · decide the next step</strong><div><b>Continue</b><b>Reduce scope</b><b>Change approach</b><b>Stop</b></div><p>Use actual quality, effort, cost and operability. Show comparison differences, sample counts, missing data and repeatability. Claim savings only when measured.</p></div>')
}

def clean_brd_notes(soup):
    """Remove reading/reference boilerplate from the BRD, retaining business controls."""
    for node in list(soup.select('#BRD-04 .lm-reading-order, #BRD-04 .lm-loop, #BRD-04 .lm-controls, #BRD-04 .lm-map figcaption, #BRD-JOURNEYS p.brd-source, #BRD-glossary .part-glossary-intro')):
        node.decompose()
    for page in soup.select('main > section.page[data-part-code="1"]'):
        for node in list(page.select('.bc-next')):node.decompose()
    replacements={
        'BRD-04': [(' Product commitments remain defined by the PRD.','')],
        'BRD-ASSESSMENT': [('Separate actual from desired practice; regional BRD assumptions are not confirmed Japan facts.','Separate actual from desired practice.')],
        'BRD-REGIONAL': [(' The capability matrix stays in Technical Design.','')],
        'BRD-03': [('MetLife validates the evidence and outcome; PRD/design define features and implementation.','MetLife validates the evidence and outcome.')],
    }
    for pid, pairs in replacements.items():
        page=soup.find(id=pid)
        if not page:continue
        for node in list(page.select_one('.content').find_all(string=True)):
            text=str(node)
            for before,after in pairs:text=text.replace(before,after)
            if text!=str(node):node.replace_with(text)
    stage_page=soup.find(id='BRD-04')
    if stage_page:
        stage_page['class']=list(dict.fromkeys(stage_page.get('class',[])+['brd-clarity','brd-visual']))
        kicker=stage_page.select_one('.blueprint-page-kicker')
        if kicker:
            kicker['class']=['bc-kicker']
            kicker.string='Business requirements / Understand'
        intro=stage_page.select_one('.lm-intro')
        if intro:intro.string='Follow the lead from acquisition to a recorded outcome. Continue through the appropriate nurture or post-sale route.'
    page=soup.find(id='BRD-05')
    if page:
        for paragraph in page.select('p.bc-boundary'):
            if paragraph.select_one('a[href="#PRD-SUCCESS"]'):
                paragraph.string=paragraph.get_text(' ',strip=True).replace(' See POC success criteria .','')


def apply_brd_clarity(soup, page_ids=None):
    # Keep the requested page-10 reference line out of regenerated masters.
    for paragraph in soup.select('#BRD-04 p.brd-cross-reference'):
        if paragraph.get_text(' ',strip=True).startswith('Stage features:'):
            paragraph.decompose()
    for pid,(phase,intro,body) in PAGES.items():
        if page_ids is not None and pid not in page_ids:
            continue
        page=soup.find(id=pid)
        if not page:continue
        title=BRD_TITLES.get(pid, page.h1.get_text(' ',strip=True))
        page['class']=list(dict.fromkeys(page.get('class',[])+['brd-clarity']))
        if pid not in ('BRD-01','BRD-JAPAN-VALIDATION'):
            page['class']=list(dict.fromkeys(page['class']+['brd-visual']))
        content=page.select_one('.content');content.clear()
        intro_html=f'<p class="bc-intro">{intro}</p>' if intro else ''
        content.append(frag(f'<p class="bc-kicker">Business requirements / {phase}</p><h1>{title}</h1>'+intro_html+body))
        for link in soup.select(f'a[href="#{pid}"] .v24-toc-label'):
            link.string=title
    clean_brd_notes(soup)
    order_brd(soup)
    old=soup.find('style',id='brd-clarity-style')
    if old:old.decompose()
    style=soup.new_tag('style',id='brd-clarity-style');style.string=Path(__file__).with_suffix('.css').read_text();soup.head.append(style)
