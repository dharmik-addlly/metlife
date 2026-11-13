"""Present product scope, additions and checks without changing recorded decisions."""
from copy import deepcopy
from html import escape
from pathlib import Path
import re
from bs4 import BeautifulSoup


def fragment(html):
    return BeautifulSoup(html, 'html.parser')


def simple_table(headers, rows, css='ps-reference-table'):
    return ('<table class="'+css+'"><thead><tr>'+''.join('<th scope="col">'+h+'</th>' for h in headers)
            +'</tr></thead><tbody>'+''.join('<tr><th scope="row">'+r[0]+'</th>'+''.join('<td>'+v+'</td>' for v in r[1:])+'</tr>' for r in rows)+'</tbody></table>')


def band(title, text):
    return '<aside class="ps-band"><strong>'+title+'</strong><p>'+text+'</p></aside>'


def replace_content(page, title, intro, body):
    content=page.select_one('.content')
    # Retain stable anchors if an earlier publication attached them to the body.
    anchors=[node['id'] for node in content.select('[id]') if not node.get('data-feature') and not node.find_parent('tr',attrs={'data-feature':True})]
    content.clear()
    content.append(fragment('<p class="blueprint-page-kicker">02 / Product Requirements</p><h1>'+escape(title)+'</h1>'
                            +('<p class="ps-intro">'+intro+'</p>' if intro else '')+body))
    for anchor in anchors:
        if not content.find(id=anchor):content.append(fragment('<span class="ps-alias" id="'+escape(anchor)+'"></span>'))


def feature_id(name):
    return 'PRD-feature-'+re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')


CHECKS={
    'Project workspace':'Reopen a project; verify its files, version, access and assigned reviewers.',
    'Business understanding':'Review the request summary and unresolved questions before generation.',
    'Requirements and journeys':'Trace a journey to its rules, owner and expected example result.',
    'Screens and workflow design':'Review the screen flow, fields and validation against the agreed journey.',
    'Data sources and database design':'Review the ER diagram, source-to-field mappings and generated migration before use.',
    'Application generation':'Build and start the generated candidate; record dependency or tool gaps.',
    'Testing and handover':'Replay valid, invalid, denied-access and failure cases; retain results and the package.',
    'Requirements Discovery':'Trace a reviewed answer and its evidence to the saved requirements version.',
    'AIAE Lead Management POC':'Run the generated interface and agreed Japan journeys in the dev sandbox.',
    'Foundation of Proven JP Lead Nurturing':'Compare agreed behaviours and governance controls; record permitted differences.',
    'Japan POC configuration and revision':'Change one approved rule; retain the original baseline and unaffected work.',
    'Audience segmentation and targeting':'Review a sample target audience against the approved data and selection rules.',
    'Campaign planning and briefs':'Check that the brief identifies objective, audience, product and expected response.',
    'Campaign content creation':'Review a draft against approved product facts, claims and brand guidance.',
    'Campaign compliance and privacy review':'Use approved positive/negative examples; record flagged issues and reviewer action.',
    'Dynamic lead-capture forms':'Change an enquiry type; verify adapted fields, required-field errors and mock submission.',
    'Intent detection':'Replay approved signals before and after capture; review the resulting intent.',
    'Organic, paid and app lead intake':'Load each source fixture and verify the source remains attached to the lead.',
    'Agent-led channel':'Receive an agent fixture; verify sharing-agent identity and consent remain attached.',
    'Lead data validation':'If included: submit missing/invalid fields; verify hold or return with a reason.',
    'Duplicate handling and identity':'Replay a confirmed duplicate and an uncertain match; verify merge versus review.',
    'New or existing customer flag':'If included: classify known fixtures; keep uncertain identities unresolved.',
    'Consent capture and history':'If included: record consent, change and withdrawal with source and history.',
    'Consent checks and preferences':'Replay allowed and suppressed contact; verify quiet hours and frequency limits.',
    'Lead segmentation and personas':'Review classifications and confidence against approved examples.',
    'Score-based next action':'Supply a fixed test score; verify the action without recalculating the score.',
    'Priority tiers and lead status':'If included: replay examples at agreed priority and status boundaries.',
    'Human review of uncertain decisions':'If included: trigger uncertainty or a threshold case and verify escalation.',
    'Dynamic journey routing':'Replay nurture, hold, suppression, revival and advisor-handoff transitions.',
    'Agent-led routing':'Verify a test lead returns to the sharing agent under the agreed rule.',
    'Advisor matching':'If included: check location, language, capacity and skill constraints using fixtures.',
    'Response deadlines and escalation':'If included: simulate an overdue response and verify escalation.',
    'Personalised messages':'Review a draft for permitted context and required human review; no live send.',
    'Offer and incentive selection':'Verify that the recommendation uses only approved offers and rules.',
    'Channel and send-time choice':'Check recommendations against permission, preferences and contact limits.',
    'Speed to first contact':'If included: compare simulated elapsed time with the agreed target.',
    'Advisor briefing':'Review the brief against fixture context, signals and handoff reason.',
    'Advisor next action and talking points':'Review suggested actions; verify the advisor retains the customer decision.',
    'Conversion tracking':'Record a mock sale/non-sale outcome and verify supplied scores stay unchanged.',
    'Stalled application follow-up':'If included: replay delayed mock statuses and review the proposed follow-up.',
    'Non-converted lead nurturing':'Replay eligible nurture, recycle, revive and retire cases with permissions.',
    'Existing-customer journeys':'Review approved renewal, retention, referral, up-sell and cross-sell fixtures.',
    'Policy and servicing context':'If included: verify only approved test policy and servicing fields are used.',
    'Source-to-sale reporting':'Reconcile report totals and timing with the underlying POC test events.',
    'Source and channel attribution':'Trace source and channel through agent-led intake, routing and the report.',
    'Journey coordination and review':'Review a proposed business-rule change; verify AIAE itself is unchanged.',
    'Continuous Learning':'Use the post-handover Japan simulation; no autonomous platform modification.',
    'Platform Ownership & Knowledge Transfer':'MetLife uses the transferred source, access and runbook independently.',
}

# Short labels and direct checks keep the dense journey tables readable.
# Canonical feature names, statuses and stable links remain in data-feature.
DISPLAY_NAMES={
    'Data sources and database design':'Data & database design',
    'Requirements discovery and interview flow':'Requirements interview',
    'Market questionnaire support':'Japan questionnaire',
    'Initial market gap analysis':'Initial gap assessment',
    'Organic, paid and app lead intake':'Lead intake by source',
    'Duplicate handling and identity':'Duplicates & identity',
    'New or existing customer flag':'Customer relationship flag',
    'Consent capture and history':'Consent history',
    'Consent checks and preferences':'Contact permissions',
    'Lead segmentation and personas':'Segments & personas',
    'Priority tiers and lead status':'Priority & status',
    'Human review of uncertain decisions':'Uncertain-decision review',
    'Response deadlines and escalation':'Deadlines & escalation',
    'Offer and incentive selection':'Offers & incentives',
    'Channel and send-time choice':'Channel & contact time',
    'Advisor next action and talking points':'Advisor actions & talking points',
    'Stalled application follow-up':'Stalled applications',
    'Policy and servicing context':'Policy & servicing context',
    'Source and channel attribution':'Source attribution',
    'Journey coordination and review':'Journey review',
}
REQUIREMENTS={
    'Data sources and database design':'Identify approved sources. Define tables, keys, relationships, ER/data-flow diagrams and source-to-target mappings with types and validation. MetLife confirms the design before generation. AIAE uses PostgreSQL; approved generated POCs may use SQLite internally.',
    'Requirements discovery and interview flow':'Guide Japan stakeholders through workflows, products, channels, policies, sources, connectors and constraints. Flag unanswered or conflicting answers; allow summary correction before saving a versioned baseline. This is internal discovery, not a customer chatbot.',
    'Market questionnaire support':'Version the Japan questionnaire and its channels, customers, process, data, systems, human decisions and measures. Support local questions, draft answers, owners, documents and dates; mark unknown or not applicable.',
    'Initial market gap analysis':'Compare Japan responses/evidence with the agreed business baseline before build. Distinguish facts, assumptions, missing inputs and gaps. Record impact, priority, owner and treatment: common requirement, local configuration, material exception or not ready. Obtain business review.',
    'Organic, paid and app lead intake':'Read test leads from organic, paid and MetLife app sources; retain each source.',
    'Agent-led channel':'Receive agent test leads; retain sharing agent and consent. Mocks only; no D2C intake.',
    'Lead data validation':'Check required fields and quality; hold or return invalid records.',
    'Duplicate handling and identity':'Merge confirmed duplicates, enrich permitted data and hold uncertain matches for review.',
    'New or existing customer flag':'Identify prospects and existing customers; keep unresolved identities separate.',
    'Consent capture and history':'Record permission, source, changes and withdrawal.',
    'Consent checks and preferences':'Check permission before simulated contact; enforce preferences, quiet hours and frequency limits.',
    'Lead segmentation and personas':'Classify from approved profile/behaviour data; show confidence.',
    'Score-based next action':'Apply agreed action rules to supplied test scores; never calculate or update scores.',
    'Priority tiers and lead status':'Apply business-defined priority tiers and status rules.',
    'Human review of uncertain decisions':'Escalate uncertain persona/score decisions and cases near handoff thresholds.',
    'Dynamic journey routing':'Route between nurture, hold, suppress, revive and advisor handoff.',
    'Agent-led routing':'Return test leads to their sharing agent under agreed rules. Mocks only; no D2C routing.',
    'Advisor matching':'Match by location, language, capacity and skills.',
    'Response deadlines and escalation':'Track assignment/response deadlines; escalate overdue actions.',
    'Personalised messages':'Draft from permitted context, with required human review.',
    'Offer and incentive selection':'Recommend approved offers/incentives from intent and agreed rules.',
    'Channel and send-time choice':'Recommend channel/time within consent, preferences and frequency limits; no live sends.',
    'Speed to first contact':'Measure simulated first-contact time; flag delays against agreed targets.',
    'Advisor briefing':'Summarise context, previous contact, signals and handoff reason.',
    'Advisor next action and talking points':'Suggest actions/talking points; the advisor owns customer decisions.',
    'Conversion tracking':'Record mock application/sale outcomes for agreed journeys; never update scores.',
    'Stalled application follow-up':'Detect delays from mock application, identity-check and underwriting status; suggest follow-up.',
    'Non-converted lead nurturing':'Nurture, recycle, revive or retire using permission, engagement and non-conversion reasons.',
    'Existing-customer journeys':'Support retention, renewal, referral, up-sell and cross-sell within agreed purpose and permissions.',
    'Policy and servicing context':'Use approved test policy/servicing data for agreed Japan journeys.',
    'Source-to-sale reporting':'Report conversion, contact timing and nurture results from POC test events.',
    'Source and channel attribution':'Retain permitted sources/channels through agent-led intake and routing; no D2C.',
    'Journey coordination and review':'Coordinate journeys; propose business-rule changes for human review. AIAE itself stays unchanged.',
    'Handover for independent MetLife operation':'Transfer both platform and generated POC: versioned source, build/deployment instructions, dependency versions/licences, migrations, configuration templates, fixtures/results, limits and runbooks. Give named MetLife owners repository/admin access without embedded credentials. Routine operation must use agreed services and must not depend on Addlly-hosted services or vendor-only access.',
}
CHECK_OVERRIDES={
    'Requirements discovery and interview flow':'Trace answers to the agreed baseline; correct an answer, resolve conflicts and identify the new version.',
    'Market questionnaire support':'Save/reopen two Japan versions. Compare answers, unknowns, review state, owners and evidence.',
    'Initial market gap analysis':'Trace one gap to evidence, the business decision and the proposed build requirement.',
    'Data sources and database design':'Review diagrams, field mappings and the generated migration.',
    'Organic, paid and app lead intake':'Load each source; verify source retention.',
    'Agent-led channel':'Verify agent identity and consent survive intake.',
    'Lead data validation':'If included: reject/hold invalid fixtures with reasons.',
    'Duplicate handling and identity':'Verify confirmed merge versus uncertain-match review.',
    'New or existing customer flag':'If included: classify fixtures; preserve unresolved cases.',
    'Consent capture and history':'If included: replay changes and withdrawal history.',
    'Consent checks and preferences':'Replay permitted, suppressed and out-of-hours contact.',
    'Lead segmentation and personas':'Review approved examples and displayed confidence.',
    'Score-based next action':'Verify actions; supplied scores remain unchanged.',
    'Priority tiers and lead status':'If included: test agreed tier/status boundaries.',
    'Human review of uncertain decisions':'If included: trigger uncertainty and threshold review.',
    'Dynamic journey routing':'Replay every permitted transition.',
    'Agent-led routing':'Verify the lead returns to its sharing agent.',
    'Advisor matching':'If included: test all four matching constraints.',
    'Response deadlines and escalation':'If included: simulate overdue response and escalation.',
    'Personalised messages':'Review permitted context and required approvals.',
    'Offer and incentive selection':'Verify approved offers and rule compliance.',
    'Channel and send-time choice':'Verify permitted recommendations; no live send.',
    'Speed to first contact':'If included: compare fixture timing with target.',
    'Advisor briefing':'Compare brief with source fixture and handoff.',
    'Advisor next action and talking points':'Review suggestions; retain advisor decision authority.',
    'Conversion tracking':'Verify mock outcome and unchanged scores.',
    'Stalled application follow-up':'If included: replay delays and review follow-up.',
    'Non-converted lead nurturing':'Replay each action with permission checks.',
    'Existing-customer journeys':'Review fixtures for each permitted journey.',
    'Policy and servicing context':'If included: verify approved fields only.',
    'Source-to-sale reporting':'Reconcile report figures with test events.',
    'Source and channel attribution':'Trace agent-led source through routing/reporting.',
    'Journey coordination and review':'Review a proposal; platform remains unchanged.',
    'Handover for independent MetLife operation':'MetLife follows the package in a clean approved environment to build, configure, start/stop, test and perform an approved change without vendor intervention. Record unmet dependencies before acceptance.',
}

BUSINESS_EXCLUSIONS=[
 ('Campaign publishing and activation','Delivery covers preparation and review, not campaign launch or live channel operation.','Campaign plans, content drafts and review.'),
 ('Campaign controls','Operating bids, budgets, targeting and publishing schedules is outside the POC.','Audience design and campaign briefs.'),
 ('Traffic routing','Live visitor routing and acquisition-channel operation are excluded.','Mock lead-source records and forms.'),
 ('Campaign optimisation','Live campaign performance and media-spend optimisation are outside delivery.','Agreed test-data reporting.'),
 ('Chatbots and conversational AI','Conversational application creation is excluded from the agreed solution type.','Dynamic forms and internal requirements discovery.'),
 ('D2C lead intake','The agreed channel scope is agent-led; D2C intake is excluded.','Agent-led test leads through mocks.'),
 ('D2C routing','D2C journeys are excluded from the agreed routing scope.','Agent-led routing, including the sharing agent.'),
 ('Advisor coaching and role-play','Training simulations and practice tools are excluded from lead-management delivery.','Advisor briefs and talking points.'),
 ('Win and loss analysis','Sales-reason analytics and live sales-system connections are excluded.','Mock sale/non-sale outcome recording; no score changes.'),
]

DELIVERY_EXCLUSIONS=[
 ('Additional markets & regional sharing','Out of scope','Japan is the sole validation market; regional expansion and cross-region sharing are excluded.','Japan-only projects and isolated data.'),
 ('Production data & live market connections','Out of scope','Controlled testing excludes production records, credentials and live CRM, sales, messaging, database or scoring calls.','Approved test data, API contracts and mocks; approved platform-service APIs remain permitted.'),
 ('Production release, monitoring & live contact','Out of scope','This delivery ends at the development sandbox and POC handover.','Sandbox deployment, checks and diagnostics; MetLife owns later live delivery.'),
 ('Direct import of unrelated applications','Out of scope','Existing applications are external systems, not supported importable AIAE projects.','Connect through approved APIs; documents and API specifications may be references.'),
 ('Score calculation & model development','Out of scope','The POC consumes supplied results; training, tuning, recalibration and model hosting are excluded.','Mock scoring/propensity responses and generated adapters.'),
 ('AIAE platform self-improvement','Out of scope','Feedback must not rewrite AIAE agents, services, models, permissions or guardrails.','Human-approved simulation changes the generated Japan application only.'),
 ('Enterprise architecture, SSO & CAF setup','Out of scope','MetLife retains enterprise architecture, sign-on integration and authorised infrastructure provisioning.','POC component notes, ER/data-flow diagrams, mappings and draft setup templates.'),
 ('ARB workflow and approval','Removed by product decision','Keep ARB workflow and approval tracking in MetLife processes.','AIAE supplies review documents; MetLife submits and tracks ARB.'),
 ('Approval and evidence management','Removed by product decision','Enterprise approval and audit administration remain in MetLife’s existing systems.','POC checkpoints, check results and handover files remain included.'),
 ('Budget and time management','Removed by product decision','Administrative budgeting and timesheet functions are outside the focused POC delivery.','MetLife project tools retain budgets and time records; agreed measurement remains possible.'),
]


def make_feature_tables(soup):
    for page in soup.select('main > section.page[data-part-code="2"]'):
        for table in page.select('table'):
            records=table.select('tbody tr[data-feature]')
            if not records or 'ps-exclusions-table' in table.get('class',[]):continue
            for old in table.select(':scope > colgroup'):old.decompose()
            cols=fragment('<colgroup><col class="ps-col-feature"/><col class="ps-col-status"/><col class="ps-col-requirement"/><col class="ps-col-check"/></colgroup>').colgroup
            table.insert(0,cols)
            table['class']=['clean-requirements-table','prd-clear-table','ps-feature-table']
            head=table.find('thead')
            if head:head.clear();head.append(fragment('<tr>'+''.join('<th scope="col">'+h+'</th>' for h in ['Feature','Delivery status','POC requirement','Acceptance check'])+'</tr>'))
            for stage in table.select('.clean-stage-row th'):stage['colspan']='4'
            for row in records:
                name=row['data-feature'];status=row['data-delivery-status']
                row['id']=row.get('id') or feature_id(name)
                row['data-scope-position']={'New requirement':'included-addition','Previously planned':'baseline-plan','Pending decision':'pending','Out of scope':'excluded'}.get(status,'recorded')
                cell=row.select_one('.clean-requirement') or row.find_all(['th','td'],recursive=False)[-1]
                copy=deepcopy(cell)
                for nested in copy.select('.ps-check'):nested.decompose()
                check=copy.select_one('.prd-acceptance')
                text=check.get_text(' ',strip=True) if check else ''
                if check:check.decompose()
                text=re.sub(r'^(?:Check:|Acceptance example:)\s*','',text)
                requirement=REQUIREMENTS.get(name,copy.get_text(' ',strip=True))
                previous_check=row.select_one('.ps-check')
                if previous_check:text=previous_check.get_text(' ',strip=True)
                preserved_ids=[node['id'] for node in row.select('[id]')]
                row.clear()
                text=CHECK_OVERRIDES.get(name,text)
                row.append(fragment('<th scope="row" title="'+escape(name)+'">'+escape(DISPLAY_NAMES.get(name,name))+'</th>'))
                row.append(fragment('<td class="clean-status"><span class="ps-status">'+escape(status)+'</span></td>'))
                row.append(fragment('<td class="clean-requirement">'+escape(requirement)+'</td>'))
                row.append(fragment('<td class="ps-check">'+escape(text or CHECKS.get(name,'Review the required behaviour against agreed inputs and expected results.'))+'</td>'))
                for anchor in preserved_ids:
                    if anchor!=row['id']:row.th.append(fragment('<span class="ps-alias" id="'+escape(anchor)+'"></span>'))


def apply_prd_scope_tables(soup):
    # Reuse existing pages so the master retains its overall page count.
    scope_business=soup.select_one('main > section.page#PRD-SCOPE-EXCLUSIONS')
    old_operations=soup.select_one('main > section.page#PRD-PLATFORM-OPERATIONS')
    if scope_business is None and old_operations is not None:
        handover=soup.find(id='PRD-HANDOVER')
        target=handover.select_one('table tbody')
        for row in list(old_operations.select('tr[data-feature]')):target.append(row.extract())
        old_operations['id']='PRD-SCOPE-EXCLUSIONS';scope_business=old_operations
        handover.select_one('.content').append(fragment('<span class="ps-alias" id="PRD-PLATFORM-OPERATIONS"></span>'))
    scope_delivery=soup.select_one('main > section.page#PRD-SCOPE-BOUNDARIES')
    old_extension=soup.select_one('main > section.page#RES-EXTENSION')
    if scope_delivery is None and old_extension is not None:
        old_extension['id']='PRD-SCOPE-BOUNDARIES';scope_delivery=old_extension
        soup.find(id='PRD-GENERATED-CODE').select_one('.content').append(fragment('<span class="ps-alias" id="RES-EXTENSION"></span>'))
    register=soup.select_one('main > section.page#PRD-NEW-REQUIREMENTS')
    old_success=soup.select_one('main > section.page#PRD-SUCCESS')
    if register is None and old_success is not None:
        old_success['id']='PRD-NEW-REQUIREMENTS';register=old_success
    features={r['data-feature']:r for p in soup.select('main > section.page[data-part-code="2"]') for r in p.select('tr[data-feature]')}
    for name,row in features.items():row['id']=row.get('id') or feature_id(name)
    # Move, rather than copy, excluded feature records out of the active plans.
    excluded={name:features[name].extract() for name,_,_ in BUSINESS_EXCLUSIONS if name in features}
    summary=soup.find(id='PRD-summary')
    replace_content(summary,'Product overview and POC scope',
        'AIAE Lead Management POC generates the Japan lead-management application from agreed requirements. Japan is the only validation market.',
        '<div class="ps-hero"><span>Delivery focus</span><h2>Define → design → plan → build → test → hand over</h2><p>Use the generated application to validate AIAE. After review and handover, demonstrate improvement recommendations from uploaded Japan results.</p></div>'
        +'<h2>Included delivery boundaries</h2>'+simple_table(['Area','What is included'],[
            ('Engineering workflow','Requirements capture, screen/data design, runnable application generation, checks and handover using approved tools.'),
            ('Japan validation','Comparable agreed features and behaviour through a usable interface; development sandbox, test data, mock APIs and the existing 58 UAT cases.'),
            ('Workspace & controls','Japan projects, workflows and versions, access separation, traceability and required human gates, as specified by each feature’s status.'),
            ('API adapters & revisions','Approved-contract integration code, supplied test scores and approved updates to AIAE-generated code; no live business-system connections.'),
            ('Independent operation & simulation','MetLife receives the platform and generated-solution package. After handover, uploaded business/technical results support recommendations and approved replay.')])
        +band('Read scope and status separately','<strong>New requirement</strong> identifies an accepted addition; demonstration evidence is still needed. <strong>Previously planned</strong> records the earlier plan, not completion or a new commitment. <strong>Pending decision</strong> is not an agreed delivery commitment.')
        +'<nav class="ps-links" aria-label="Product scope tables">'+''.join('<a href="#'+pid+'">'+label+' <b class="ref-page" data-target="'+pid+'"></b></a>' for pid,label in [('PRD-NEW-REQUIREMENTS','New requirements ·'),('PRD-SCOPE-EXCLUSIONS','Business exclusions ·'),('PRD-SCOPE-BOUNDARIES','Delivery exclusions ·')])+'</nav>'
        +'<p class="ps-footnote">If an approved tool is unavailable, provide a draft approach, dependency and next steps for affected work; do not claim an executable capability.</p>')
    if scope_business:
        replace_content(scope_business,'Out of scope · lead-management features',
            'These features are excluded. The reason and the permitted POC alternative are shown together.',
            simple_table(['Excluded feature','Why excluded','What remains included'],[(escape(name)+'<span class="ps-status">Out of scope</span>',escape(reason),escape(alternative)) for name,reason,alternative in BUSINESS_EXCLUSIONS],'ps-exclusions-table')
            +band('Scope owner','Priscilla records product scope decisions. Any addition needs a separate scope decision. <a href="#OOS-PRD-business-scope">Appendix B retains the detailed exclusion register →</a>'))
        rows=scope_business.select('tbody tr')
        for (name,_,_),new in zip(BUSINESS_EXCLUSIONS,rows):
            old=excluded.get(name)
            if old is not None:
                new.attrs.update(old.attrs)
                new['class']=list(dict.fromkeys(new.get('class',[])+['ps-excluded-record']))
    if scope_delivery:
        replace_content(scope_delivery,'Out of scope · platform and delivery',
            'Delivery limits are out of scope. Product removals are identified separately below. Required MetLife approvals still apply.',
            simple_table(['Capability','Why excluded / removed','Permitted alternative / impact'],[
                (escape(name),escape(reason),escape(alternative)) for name,status,reason,alternative in DELIVERY_EXCLUSIONS],'ps-exclusions-table ps-delivery-exclusions')
            +band('Removal decisions','<strong>Priscilla Huang · 11 November 2026.</strong> Agnisha’s business-owner agreement is not recorded. <a href="#OOS-PRD-removals">See each removal’s owner, reason, agreement and impact →</a>'))
        delivery_rows=scope_delivery.select('tbody tr')
        for row,(_,status,_,_) in zip(delivery_rows,DELIVERY_EXCLUSIONS):row['data-delivery-status']=status
        delivery_rows[7].insert_before(fragment('<tr class="ps-removal-divider"><th colspan="3" scope="rowgroup">Removed by product decision</th></tr>'))
    # An index of additions, not another copy of the detailed requirements.
    new_rows=[r for r in features.values() if r.get('data-delivery-status')=='New requirement']
    groups=[('Platform additions',[r for r in new_rows if r['data-feature'] not in {'Audience segmentation and targeting','Campaign planning and briefs','Campaign content creation','Campaign compliance and privacy review','Dynamic lead-capture forms','Agent-led channel','Agent-led routing'}]),
            ('Generated Japan application',[r for r in new_rows if r['data-feature'] in {'Audience segmentation and targeting','Campaign planning and briefs','Campaign content creation','Campaign compliance and privacy review','Dynamic lead-capture forms','Agent-led channel','Agent-led routing'}])]
    if register:
        body=''
        for title,records in groups:
            body+='<h2>'+title+'</h2>'+simple_table(['New requirement','Detailed specification'],[(escape(r['data-feature']),'<a href="#'+r['id']+'">View requirement and check →</a>') for r in records],'ps-new-register')
        replace_content(register,'New requirements register',
            str(len(new_rows))+' accepted additions. Each is labelled “New requirement” in its detailed feature table; none is claimed as demonstrated without evidence.',
            body+band('Keep the earlier plan visible','Previously planned features retain their original label. Pending items require a recorded product decision; they are not counted as accepted additions.'))
    # Put product checks beside the relevant application features; business
    # rationale and the measurement decision remain in the BRD.
    japan=soup.find(id='PRD-02')
    if japan and not japan.select_one('#PRD-SUCCESS'):
        japan.select_one('.content').append(fragment('<aside class="ps-band" id="PRD-SUCCESS"><strong>Japan product validation</strong><p>Provide a usable interface, sandbox candidate, unit/automated results and fixtures. Map all 58 case IDs to requirements and the tested version. Record expected/actual results, reviewer, evidence and reruns. Passed + failed + untested = 58; blocked/unrun cases are untested with reasons. Agree results, differences and pass thresholds before UAT. <a href="#BRD-JAPAN-VALIDATION">Business validation criteria →</a></p></aside>'))
    discovery=soup.find(id='PRD-DISCOVERY')
    if discovery and discovery.h1:discovery.h1.string='Discovery tools and questionnaire'
    language=soup.find(id='PRD-LANGUAGE-ACCESS')
    if language:
        if language.h1:language.h1.string='Japan languages and workspace permissions'
        for row in language.select('tbody tr'):
            cells=row.find_all(['th','td'],recursive=False)
            if cells and cells[0].get_text(' ',strip=True)=='Workspace':
                cells[1].string='English browser workspace is the POC baseline. Additional UI languages are outside this POC; separately approve navigation, errors, accessibility, date/number formatting and role terminology before activation.'
    baseline=soup.find(id='PRD-BASELINE-DECISIONS')
    if baseline and baseline.h1:baseline.h1.string='Product qualification controls'
    handover=soup.find(id='PRD-HANDOVER')
    if handover:
        for node in list(handover.select('.prd-scope-note, .ps-band')):node.decompose()
        # Preserve the complete package requirement; remove overlapping prose.
        handover.select_one('.content').append(fragment(band('Deployment prerequisites','Confirm the host region, approved MetLife development environment, access, services, licences and dependencies before deployment. Package installation/upgrades, recovery, troubleshooting, logs and access administration; identify the receiving owner and unresolved dependencies.')
            +band('Independent operation','The receiving team reproduces the build, fixtures, code review, approved change and recovery without vendor-only services or access. MetLife owns later live integration, formal QA/UAT, approvals, production deployment, maintenance and operations.')))
    generated=soup.find(id='PRD-GENERATED-CODE')
    if generated:
        for node in list(generated.select('.prd-scope-note')):
            if 'Three explicit platform additions' in node.get_text():node.decompose()
            elif 'Versioned change, not platform self-modification' in node.get_text():
                paragraph=node.find('p')
                if paragraph:paragraph.string='Link the changed requirement/context version to affected files, checks and deployment. Preserve human-owned paths and unrelated behaviour. Resolve conflicting edits or stale baselines before acceptance. Retain the prior runnable version and demonstrate recovery after a failed candidate. Changes affect generated Japan applications and solution agents; AIAE’s platform and guardrails stay unchanged. Unrelated applications connect through approved APIs.'
    improvement=soup.find(id='PRD-IMPROVEMENT')
    if improvement:
        for node in list(improvement.select('.prd-scope-note')):
            if 'Separate demonstration and ownership' in node.get_text():node.decompose()
    platform=soup.find(id='PRD-01')
    if platform:
        for node in list(platform.select('.prd-platform-flow')):node.decompose()
        intro=platform.select_one('.content > p:not(.blueprint-page-kicker)')
        if intro:intro.string='Platform capabilities and observable checks for the Japan POC.'
    for page in soup.select('main > section.page[data-part-code="2"]'):
        if page.get('id','').endswith('cover') or page.get('data-part-contents'):continue
        page['class']=list(dict.fromkeys([c for c in page.get('class',[]) if c not in {'blueprint-airy-table','blueprint-compact-page'}]+['prd-clear','prd-scope-page']))
        for note in page.select('.prd-catalogue-note'):
            if note.get_text(' ',strip=True).startswith('Additional platform requirement discussed today.'):
                note.string='Revise the selected AIAE-generated version, including a minor business-rule change.'
    make_feature_tables(soup)
    style=soup.find('style',id='prd-scope-table-style')
    if style:style.decompose()
    style=soup.new_tag('style',id='prd-scope-table-style')
    style.string=Path(__file__).with_suffix('.css').read_text()
    soup.head.append(style)
