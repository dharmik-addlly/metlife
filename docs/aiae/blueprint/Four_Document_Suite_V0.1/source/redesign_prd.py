"""Publish a product-focused PRD and an auditable editorial review.

The frozen review baseline retains the 73 original feature/status records.
SOURCE_MAP accounts for every record, including merged parent requirements.
No proposed future feature or acceptance threshold becomes an agreed commitment.
"""
from copy import deepcopy
from html import escape
import json
import re
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
BASELINE = json.loads((ROOT/'source/prd_review_baseline.json').read_text())['records']


def frag(html):
    return BeautifulSoup(html, 'html.parser')


def normalise_environment_wording(soup):
    """Use the requested document term without renaming code or link targets."""
    pattern=re.compile(r'\b(?:(?:development|dev)[ -]+)?sandbox(es)?\b',re.I)
    for node in list(soup.body.find_all(string=pattern)):
        if node.find_parent(['script','style','pre','code']):continue
        def replacement(match):
            word='Development' if match.group()[0].isupper() else 'development'
            return word+(' environments' if match.group(1) else ' environment')
        value=pattern.sub(replacement,str(node)).replace('environment-only','environment only')
        node.replace_with(value)


def link(target, label):
    return f'<a href="#{target}">{escape(label)}</a>'


def note(label, text, tone='blue'):
    return f'<aside class="ep-note ep-{tone}"><strong>{label}</strong><p>{text}</p></aside>'


def table(headers, rows, css='ep-table'):
    return '<table class="'+css+'"><thead><tr>'+''.join('<th scope="col">'+h+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr><th scope="row">'+r[0]+'</th>'+''.join('<td>'+c+'</td>' for c in r[1:])+'</tr>' for r in rows)+'</tbody></table>'


# ID, name, current delivery status, behaviour, acceptance and internal rule map.
# The user confirmed all F requirements as previously planned and in scope.
# Original classifications remain in BASELINE. The user also confirmed P01–P10
# as new requirements in scope; unresolved rule values remain dependencies.
F = [
 ('F01', 'Discovery and questionnaire', 'Previously planned', 'Capture Japan goals, users, journeys, products, channels, policies, data, connectors and constraints through interviews and questionnaires. Retain each answer’s source, owner and unknowns.', 'Two saved questionnaire versions reopen correctly. Conflicting answers can be corrected; each requirement links to its source and owner.', ''),
 ('F02', 'Initial gap assessment', 'Previously planned', 'Before build, compare Japan’s current process with the reference. Separate facts, assumptions and missing inputs; record each gap’s impact, priority, owner and treatment.', 'Each reviewed gap links to its source and resulting requirement or recorded hold.', ''),
 ('F03', 'Context and solution plan', 'Previously planned', 'Create an editable context package: workflows, agents, rules, controls, integrations and implementation plan. Link requirements, assumptions and dependencies.', 'Exported context retains all six areas, source links, open questions and version when reopened.', ''),
 ('F04', 'Context reconfiguration', 'Previously planned', 'Validate edited context against its project, structure and baseline. Preview conflicts before updating workflows, rules or generated agents.', 'A valid change is applied. Invalid or stale input is rejected without overwriting the prior version or another project.', ''),
 ('F05', 'Projects and versions', 'Previously planned', 'Keep project files, workflows, permissions, reviewers, candidate versions and results together. Separate the Japan reference from generated candidates.', 'Two projects, each with two workflows, retain their saved versions. Changes leave the other project’s files, permissions and results unchanged.', ''),
 ('F06', 'Frontend code review', 'Previously planned', 'Compare selected versions by file and line; show additions, changes and deletions linked to the requirement. Review and deployment remain separate decisions.', 'All three change types are visible against the selected versions. A stale baseline requires a fresh comparison.', ''),
 ('F07', 'Screens, data flow and prototype', 'Previously planned', 'Define screens, inputs and user journeys; map approved data sources, keys, relationships, types and validation. Produce ER/data-flow diagrams and a runnable prototype with database code/migrations where needed.', 'The reviewed screens and mappings are reflected in a prototype that builds and starts. Unavailable tools and affected work are recorded.', ''),
 ('F08', 'Human approval gates', 'Previously planned', 'Configure named review, approval and escalation for workflows and decisions. Only optional gates may be disabled; MetLife retains UAT authority.', 'Optional gates can be changed and escalation is demonstrated. Required approval cannot be bypassed.', ''),
 ('F09', 'Controlled deployment', 'Previously planned', 'Deploy the checked, approved candidate to development. Retain its version, decision, deployment result and recoverable prior version.', 'Failed checks or missing required approval block deployment. A prior runnable version is recovered after a failed candidate.', ''),
 ('F10', 'Decision traceability', 'Previously planned', 'Link actor, time, project, requirement, input/output versions, rationale and outcome across runs, approvals, changes and deployments.', 'A requirement can be traced through review, change and deployment. Exported history excludes secrets and unnecessary customer data.', ''),
 ('F11', 'Updates to AIAE-built code', 'Previously planned', 'Revise AIAE-generated applications, including minor rules and intervening human edits. Compare the current version, preserve unrelated work and resolve conflicts before applying the approved change.', 'An approved change works after a human edit; unrelated work is preserved. Both versions, the reviewed diff and affected/regression results are retained.', ''),
 ('F12', 'Approved APIs and existing models', 'Previously planned', 'Use MetLife-provided CRM, database and other APIs with approved contracts and access. Consume legacy ML batch outputs or live endpoints; use mocks when unavailable.', 'Success and failure cases match the approved contract, including invalid input, missing results, denied access, timeout and service errors. Test mode and unchanged supplied scores are recorded.', ''),
 ('F13', 'Testing and independent handover', 'Previously planned', 'Run unit/automated checks, including invalid and denied actions. Transfer platform/POC code, configuration, setup, operating guidance, results, limitations and knowledge to MetLife.', 'MetLife configures, builds, starts/stops and tests the delivery, reviews/applies an approved change and demonstrates recovery without vendor-only access.', ''),
 ('F14', 'Post-handover simulation', 'Previously planned', 'After review and handover, upload Japan business/technical results linked to the tested version. Prioritise application recommendations by impact, effort and cost, with evidence and uncertainty.', 'Incomplete or mismatched evidence is flagged. Human decisions are recorded; only approved changes are replayed on the same fixtures, with outcomes and regressions compared.', ''),
]

J = [
 ('J01', 'Audiences and campaign briefs', 'New requirement', 'Define audiences from approved data; prepare briefs with objective, audience, product and expected response.', 'Audiences match the agreed examples; each brief contains objective, audience, product and expected response.', ''),
 ('J02', 'Content and compliance review', 'New requirement', 'Draft content using approved product facts, claims and brand rules; flag consent, privacy and compliance issues for review.', 'Approved positive and negative examples produce the expected draft or review flag, with the reviewer’s action recorded.', 'B03, B04'),
 ('J03', 'Lead-capture forms', 'New requirement', 'Adapt controlled test forms to the enquiry and validate required fields through mock submissions. This does not create a live D2C acquisition channel.', 'Changing the enquiry type produces the expected fields, validation errors and mock submission.', 'B06'),
 ('J04', 'Intent detection', 'Previously planned', 'Infer intent from approved digital signals before and after lead creation.', 'Intent results match the agreed examples for signals before and after lead creation.', 'B01'),
 ('J05', 'Lead sources and attribution', 'Previously planned', 'Read source-tagged organic, paid and app test records through approved API or mock intake. Retain source/channel through the agent-led journey.', 'Every approved source retains its source/channel attribution through routing and reporting.', 'B06, B09'),
 ('J06', 'Agent-led intake and routing', 'New requirement', 'Receive agent test leads, retain sharing-agent identity and consent, and return the lead to that agent under the agreed rule.', 'Sharing-agent identity and consent remain traceable from intake through assignment back to that agent.', 'B04, B09'),
 ('J07', 'Duplicates and identity', 'Previously planned', 'Merge confirmed duplicates, enrich permitted data and hold uncertain matches for review.', 'Confirmed duplicates merge as agreed; uncertain matches are held for human review.', 'B04'),
 ('J08', 'Contact permissions', 'Previously planned', 'Check permission before simulated contact; enforce preferences, quiet hours and frequency limits.', 'Permitted contact proceeds in simulation; suppression, quiet-hour and frequency-limit cases follow the agreed rules.', 'B04, B06'),
 ('J09', 'Segmentation, personas and next action', 'Previously planned', 'Assign segments/personas from approved profiles and behaviour with confidence; apply agreed next-action rules to legacy ML batch results or approved live endpoint outputs.', 'Segments and recommendations match agreed examples. Supplied scores stay unchanged; missing/disputed results reach the designated human reviewer.', 'B01, B05'),
 ('J10', 'Journey routing and revival', 'Previously planned', 'Respond to changing signals and priorities by moving between nurture, hold, suppression, revival and advisor handoff within Japan rules. Explain the transition.', 'Each permitted transition matches its rule and records a reason, including changed signals, early decisions, route changes and revival priorities.', 'B03, B04, B09'),
 ('J11', 'Engagement recommendations', 'Previously planned', 'Draft personalised messages and recommend approved offers, channels and contact times within permitted context and rules.', 'Drafts, offers, channels and timing match approved examples and permissions. No live message is sent.', 'B03, B04, B06'),
 ('J12', 'Advisor support', 'Previously planned', 'Provide context, previous contact, signals and handoff reason; suggest next actions and talking points.', 'The brief matches the source context and handoff reason; suggested actions remain subject to advisor review.', 'B09'),
 ('J13', 'Conversion and nurture', 'Previously planned', 'Record application/sale test outcomes through approved APIs or mocks; nurture, recycle, revive or retire non-converted leads using engagement and permitted reasons.', 'Agreed nurture actions and recorded outcomes reconcile with test events; supplied scores remain unchanged.', 'B04, B05, B06'),
 ('J14', 'Existing-customer journeys', 'Previously planned', 'Support agreed retention, renewal, referral, up-sell and cross-sell test journeys within purpose and permissions.', 'Each agreed existing-customer journey produces the expected outcome using the permitted purpose and contact permissions.', 'B01, B04'),
 ('J15', 'Source-to-sale reporting', 'Previously planned', 'Report conversion, contact timing and nurture outcomes from POC test events.', 'Report totals, source attribution and contact timings reconcile with the underlying test events.', 'B06'),
]

P = [
 ('P01', 'Lead data validation', 'Check required fields; hold or return invalid records.', 'Invalid records are held or returned according to the agreed field rules, with a reason.'),
 ('P02', 'Customer relationship flag', 'Identify prospects versus existing customers; keep uncertain identities unresolved.', 'Known test records receive the correct relationship flag; uncertain identities remain unresolved.'),
 ('P03', 'Consent history', 'Record permission source, changes and withdrawal.', 'The record shows permission source, subsequent changes and withdrawal in the correct order.'),
 ('P04', 'Priority and status', 'Apply business-defined priority tiers and lead-status rules.', 'Records at, below and above each agreed boundary receive the expected priority tier and status.'),
 ('P05', 'Uncertain-decision review', 'Escalate uncertain persona/score decisions and cases near handoff thresholds.', 'Uncertain and near-threshold cases reach the required human review under the agreed rule.'),
 ('P06', 'Advisor matching', 'Match by location, language, capacity and skills.', 'Advisor assignments satisfy the agreed location, language, capacity and skill rules.'),
 ('P07', 'Response deadlines', 'Track assignment/response deadlines and escalate overdue actions.', 'An overdue test assignment or response triggers the agreed escalation to its named owner.'),
 ('P08', 'Speed to first contact', 'Measure simulated first-contact time against an agreed target.', 'First-contact timing calculated from test events matches the agreed measure and target.'),
 ('P09', 'Stalled applications', 'Use application, identity-check and underwriting test statuses from approved APIs or mocks to suggest follow-up.', 'Delayed application, identity-check and underwriting cases produce the agreed follow-up recommendation.'),
 ('P10', 'Policy and servicing context', 'Use approved test policy/servicing fields for selected Japan journeys.', 'Only agreed policy/servicing fields are used in the selected Japan journeys.'),
]

# Every original record maps to a retained requirement or explicit exclusion.
SOURCE_MAP = {
 'AIAE Lead Management POC':'F07','Foundation of Proven JP Lead Nurturing':'F07','Japan POC configuration and revision':'F11',
 'Project workspace':'F05','Business understanding':'F01','Requirements and journeys':'F01','Screens and workflow design':'F07','Data sources and database design':'F07','Application generation':'F07','Testing and handover':'F13',
 'Requirements discovery and interview flow':'F01','Market questionnaire support':'F01','Initial market gap analysis':'F02','Requirements Discovery':'F01','Context Package & Solution Planning':'F03','Japan Configuration & Reconfiguration':'F04',
 'Multiple projects, workflows and versions':'F05','Frontend code-difference view':'F06','Japan project isolation':'F05','Configurable Human Gates':'F08','Expanded Lead Management Workflows':'J10','Journey Orchestration':'J10',
 'Audience segmentation and targeting':'J01','Campaign planning and briefs':'J01','Campaign content creation':'J02','Campaign compliance and privacy review':'J02','Dynamic lead-capture forms':'J03','Intent detection':'J04',
 'Organic, paid and app lead intake':'J05','Agent-led channel':'J06','Lead data validation':'P01','Duplicate handling and identity':'J07','New or existing customer flag':'P02','Consent capture and history':'P03','Consent checks and preferences':'J08','Lead segmentation and personas':'J09','Score-based next action':'J09','Priority tiers and lead status':'P04','Human review of uncertain decisions':'P05',
 'Dynamic journey routing':'J10','Agent-led routing':'J06','Advisor matching':'P06','Response deadlines and escalation':'P07','Personalised messages':'J11','Offer and incentive selection':'J11','Channel and send-time choice':'J11','Speed to first contact':'P08','Advisor briefing':'J12','Advisor next action and talking points':'J12',
 'Conversion tracking':'J13','Stalled application follow-up':'P09','Non-converted lead nurturing':'J13','Existing-customer journeys':'J14','Policy and servicing context':'P10','Source-to-sale reporting':'J15','Source and channel attribution':'J05','Journey coordination and review':'F14',
 'External-system integration through approved APIs':'F12','Generated integration code without live POC connections':'F12','Updates to generated code':'F11','Continuous Learning':'F14','Governed Change & Deployment':'F09','Auditability & Transparency':'F10','Handover for independent MetLife operation':'F13','Operational Deployment & Validation':'F09','Platform Ownership & Knowledge Transfer':'F13','Simulated continuous improvement using Japan POC data':'F14',
 'Campaign publishing and activation':'X01','Campaign controls':'X01','Traffic routing':'X01','Campaign optimisation':'X01','Advisor coaching and role-play':'X03','Win and loss analysis':'X10',
}


def requirements(records):
    rows=[]
    for rid,name,status,behaviour,check,rules in records:
        label='Planned' if status=='Previously planned' else 'New'
        badge='' if rid.startswith('F') else f'<small class="ep-status ep-{label.lower()}">{label}</small>'
        first=escape(name)+badge
        body=escape(behaviour)+'<small class="ep-check"><b>Check:</b> '+escape(check)+'</small>'
        rows.append((first,body))
    dom=frag(table(['In-scope feature','POC behaviour and acceptance'],rows,'ep-table ep-requirements'))
    for row,record in zip(dom.select('tbody tr'),records):
        row['id']=record[0];row['data-requirement-id']=record[0]
        row['data-delivery-status']=record[2];row['data-scope']='in-scope'
    return str(dom)


def build_pages(soup):
    from reference_prd import build_reference_pages
    return build_reference_pages(soup, F, J, P)


def add_aliases(soup, old_pages, new_pages):
    by_id={p['id']:p for p in new_pages}
    # Route legacy page bookmarks to the consolidated specification.
    destinations={
        'PRD-EXTENSIONS':'PRD-01',
        'PRD-DISCOVERY':'PRD-01','PRD-CONTEXT-REQUIREMENTS':'PRD-01',
        'PRD-WORKSPACE':'PRD-01','PRD-GENERATED-CODE':'PRD-DELIVERY-FEATURES',
        'PRD-PENDING':'PRD-03','PRD-RULES':'PRD-RULES',
        'PRD-ACCEPTANCE':'PRD-ACCEPTANCE','PRD-HANDOVER':'PRD-DELIVERY-FEATURES',
        'RES-ACCEPTANCE':'PRD-ACCEPTANCE','PRD-DEPENDENCIES':'PRD-INTEGRATION',
        'PRD-DECISIONS':'PRD-RULES',
        'PRD-SCOPE-EXCLUSIONS':'PRD-scope','PRD-STAGE-EXCLUSIONS':'PRD-business-scope',
        'PRD-FUTURE':'OOS-PRD-removals','PRD-IMPROVEMENT':'PRD-DELIVERY-FEATURES',
    }
    def marker(anchor,page):
        if soup.find(id=anchor) is None:
            span=soup.new_tag('span',attrs={'id':anchor,'class':'ep-alias','aria-hidden':'true'})
            page.select_one('.content').append(span)
    for old in old_pages:
        pid=old['id'];target=destinations.get(pid,pid)
        if target not in by_id:target='PRD-summary'
        for node in old.select('[id]')+[old]:
            if node['id'] not in {'PRD-cover','PRD-contents'}:
                marker(node['id'],by_id.get(destinations.get(node['id']),by_id[target]))
    # Original feature bookmarks resolve directly to their merged requirement.
    for record in BASELINE:
        anchor=record.get('anchor')
        if not anchor:continue
        rid=SOURCE_MAP[record['name']]
        existing=soup.find(id=anchor)
        if existing:existing.decompose()
        row=soup.find(id=rid)
        span=soup.new_tag('span',attrs={'id':anchor,'class':'ep-alias','aria-hidden':'true'})
        (row.find(['th','td']) or row).append(span)
    for anchor,target in {'suite-contents':'PRD-contents','PRD-SCOPE-BOUNDARIES':'PRD-scope','PRD-removals':'OOS-PRD-removals','PRD-SUCCESS':'PRD-summary'}.items():
        marker(anchor,by_id[target])


def align_integration_boundaries(soup):
    """Apply the user's supplied-API/model/code boundary across existing parts."""
    replacements={
        'Generate and revise the application; deploy to the development environment with approved available APIs or mocks.':'Build and revise the application in development with approved APIs or mocks.',
        'Japan only; development environment. Approved APIs and existing ML batch/live routes; mocks if unavailable. No production release or monitoring.':'Japan only. Approved APIs / ML routes in development; mocks if unavailable. No production release or monitoring.',
        'Reconcile fixtures/results or mark inconclusive; no uplift claim. Live feeds are outside this POC.':'Reconcile uploaded simulation results or mark inconclusive; no uplift claim. Live outcome feeds are excluded from this simulation.',
        'Japan only. Development environment; approved supplied APIs and existing ML batch/live endpoints are in scope. Use mocks if unavailable. No production release or monitoring.':'Japan only; development environment. Approved APIs and existing ML batch/live routes; mocks if unavailable. No production release or monitoring.',
        'No new scoring-model creation or platform self-improvement. Existing ML batch/live endpoints are permitted.':'Existing ML batch/live routes only; no new models or platform self-change.',
        'MetLife provides the controlled development environment, platform services, isolated POC jobs and development environment diagnostics. AIAE supplies configuration, templates and checks. Production deployment and monitoring are excluded. Supplied approved external APIs are in scope; use mocks where unavailable.':'MetLife provides the development environment, platform services, isolated POC jobs and diagnostics. AIAE supplies configuration, templates and checks. Approved APIs are in scope; use mocks if unavailable. No production deployment or monitoring.',
        'A scoring adapter consumes existing legacy batch results or calls an approved live model endpoint. The external model computes the result; AIAE does not create, train, tune or host a new model. Record batch format or endpoint request/response contracts.':'Use existing legacy batch results or approved live model endpoints. The external model computes scores; AIAE does not create, train, tune or host a new model. Record the batch or API contract.',
        'Enhancements, live integration, downstream QA/UAT and approvals, production deployment, maintenance and operations. The POC handover does not perform these activities.':'Enhancements beyond POC scope, production integrations, formal QA/UAT, approvals, release and operations remain with MetLife. Supplied approved API integration in development is included.',
        'Further development, formal QA/UAT, downstream testing, live integrations, required approvals, production deployment, maintenance and operations.':'Further development beyond POC scope, formal QA/UAT, production integration, required approvals, release, maintenance and operations.',
        'Live connections/production remain separate delivery scope.':'Supplied approved APIs are in scope; production activation is separate.',
        'pilot-ready additionally needs live integration/hardening':'pilot-ready additionally needs enterprise activation/hardening',
        'Vendor work on new scope, live integration, enterprise setup, production support or modified downstream code needs separate agreement. This does not disable MetLife’s independent use of the handed-over platform to revise its generated code.':'Vendor services beyond the POC, enterprise setup and production support need separate agreement. MetLife can use AIAE to revise its generated applications after intervening human edits; supplied approved APIs remain within POC scope.',
        'Further development, formal testing, live integrations, release, maintenance and operations after handover.':'Further work beyond POC scope, formal testing, production integration, release, maintenance and operations after handover.',
        'The development environment is the development environment. Apply these controls to the AIAE platform and each generated POC; they do not authorise production deployment or live integration.':'Use the controlled development environment for AIAE and its generated POC. Supplied approved APIs are in scope; production deployment remains excluded.',
        'Approved with conditions / stale result':'Not approved / stale result',
        'Japan only. Development environment and mock business APIs; no live integration, production monitoring or production release.':'Japan only. Development environment; approved supplied APIs and existing ML batch/live endpoints are in scope. Use mocks if unavailable. No production release or monitoring.',
        'No scoring-model work or platform self-improvement.':'No new scoring-model creation or platform self-improvement. Existing ML batch/live endpoints are permitted.',
        'No D2C intake. Supplied scores only; no score calculation, updates or scoring-model work.':'No D2C intake. Use existing ML batch results or approved live endpoints; no new models or supplied-score mutation.',
        'No win/loss analytics, live sales connections or platform self-improvement.':'No win/loss analytics or platform self-improvement. Supplied approved sales APIs are permitted in development.',
        'The generated lead-management application connects to external systems through MetLife-approved APIs. The POC generates integration code and exercises mock endpoints only. An approved API design does not authorise a live connection.':'Provided CRM and other external APIs are in scope when MetLife supplies the approved contract and access. Connect from the development environment using permitted test data. Use mocks where the endpoint or access is unavailable.',
        'Return versioned fixture leads and simulate assignment or status changes.':'Use approved CRM operations with test records; otherwise mock leads and assignment/status results.',
        'Return approved synthetic or Japan test-data records through the mock API.':'Use the approved data-service endpoint with test data, or mock responses if unavailable.',
        'Return fixed test scores; no live model calls, inference, training or score updates.':'Use existing legacy batch outputs or the approved live model endpoint. No new model creation, training or score mutation.',
        'Mock success, denied access, invalid input, timeout and unavailable-service results.':'Check approved endpoint behaviour and mock failures: denied access, invalid input, timeout and service unavailability.',
        'External databases are reached only through approved APIs; their live connections are excluded.':'External databases are reached through supplied approved APIs; direct external database access remains excluded.',
        'Development environment only: generated adapters use allowlisted mock endpoints and approved test data. Approved platform development services such as MetIQ, Git and storage remain separately controlled; they do not enable live CRM, database or scoring-system integration.':'Development environment only: allowlist approved supplied endpoints; use mocks if access is unavailable. Existing legacy ML batch/live routes are supported. MetIQ, Git and storage retain their separate grants. No new ML model creation or production rollout.',
        'Production release, live business-system integration and production monitoring are outside the POC.':'Production release and monitoring are outside the POC. Supplied approved APIs are in scope; mocks cover unavailable connections.',
        'Production deployment, monitoring and live business-system integration are outside the POC.':'Production deployment and monitoring are excluded. Supplied approved external APIs are in scope; use mocks where unavailable.',
        'Generate adapters from approved endpoint contracts; mock success/errors for CRM/scoring/propensity; prove no live connection.':'Integrate supplied approved CRM/other APIs and existing ML batch/live routes. Test success/errors; identify connected, mocked and untested paths.',
        'Generated integration code without live POC connections':'Integration code with mocks where API access is unavailable',
        'POC aliases resolve only to allowlisted development mock endpoints.':'POC aliases resolve to approved supplied endpoints or explicit mocks; record the selected mode.',
        'Record mock test requests/results with sensitive values omitted.':'Record endpoint, batch or mock test results with sensitive values omitted.',
        'A scoring adapter reads fixed supplied-score fixtures in the POC; it does not call a live model, calculate scores or train one. Apply the same endpoint/request/response contract rules to every other service.':'A scoring adapter consumes existing legacy batch results or calls an approved live model endpoint. The external model computes the result; AIAE does not create, train, tune or host a new model. Record batch format or endpoint request/response contracts.',
        'Unrelated existing applications cannot be imported directly. Only approved API integration is supported. Existing platform development services retain their own approved grants; generated external-business adapters remain mocked.':'Unrelated application code cannot be imported or maintained by AIAE; connect through approved APIs. AIAE-generated applications remain editable after human development, subject to current-version comparison and conflict review.',
        'Use fixture-only authentication if required, never live credentials. Verify network policy denies live endpoints, mock selection cannot silently fall back to live services, and the adapter handles malformed responses. The scoring response is a stored fixture, not a computed score.':'For these mock tests, use fixture authentication and block fallback to real endpoints. Connected tests require separately approved endpoint access and non-production credentials. This example score is a fixture; existing batch/live model routes are tested separately.',
        'MetLife owns any later live endpoint activation and integration testing outside the POC.':'Within the POC, MetLife supplies approved endpoint access; record connected tests separately from mock checks. Production activation remains outside scope.',
        'Allow DNS plus the approved proxy, mock endpoint, Blob and request-specific MetIQ route only.':'Allow DNS, approved proxy, supplied API/mock endpoints, Blob and the approved MetIQ route only.',
        'No live connection is included.':'Supplied approved endpoints may be connected; record the test mode and unmet access dependencies.',
        'Assigned server files; no live adapter':'Assigned server files; approved adapters only',
        'No live market extraction, cross-region access or enterprise database mutation.':'No unapproved market extraction, cross-region access or direct enterprise database mutation.',
        'No live market-system connections: CRM, LMS/AMS, sales, messaging, databases or feeds. Approved platform-service APIs remain permitted.':'No unapproved external connections or direct database access. Supplied CRM and other approved APIs are in scope when the contract and access are available.',
        'Live market connections':'Unapproved external connections',
        'Generate integration code from approved API contracts; test with mocks. Data models, ER diagrams, data flows and field mappings remain included.':'Integrate approved available APIs with permitted test data; use mocks where unavailable. Data models, ER diagrams, data flows and mappings remain included.',
        'No direct import of unrelated applications; use approved APIs. No takeover or maintenance of Japan POC or external systems.':'No import or maintenance of unrelated code; use approved APIs. AIAE can revise its generated application after human edits, with comparison and conflict review.',
        'Use approved Japan POC fixtures for comparison and mock external API calls.':'Use approved Japan fixtures for comparison; use supplied approved APIs or mocks where unavailable.',
        'No score calculation, updates, model training, tuning, recalibration or hosting.':'No new ML model creation, training, tuning, recalibration or hosting; do not mutate supplied scores.',
        'Generate adapters for MetLife-provided scoring and propensity APIs; test mock responses and supplied scores. No live scoring or propensity API calls.':'Use existing legacy ML batch outputs or provided approved live scoring/propensity endpoints. Use mocks if unavailable; record result provenance and connection evidence.',
        'AIAE will not analyse sales win/loss reasons or connect to live sales systems. Mock outcome recording is allowed for POC checks and must not change scores.':'AIAE will not analyse sales win/loss reasons. Outcome recording may use an approved supplied sales API or mock data; preserve supplied scores.',
        'Approved test data → Mock market interfaces → POC handover':'Approved test data → Provided APIs or mocks → POC handover',
        'Unrelated existing applications cannot be imported directly into AIAE. Connect them through an approved API. Requirements and API specifications may be supplied as approved references.':'AIAE cannot import or maintain unrelated code; connect through approved APIs. It can adapt its own generated applications after human edits. Approved requirements and specifications may be references.',
        'with mock APIs.':'with approved available APIs or mocks.',
        'using mock APIs.':'using approved available APIs or mocks.',
        'and mock business interfaces.':'and approved available APIs or mock interfaces.',
    }
    for page in soup.select('main > section.page'):
        if page.get('data-part-code')=='2':continue
        for node in list(page.find_all(string=True)):
            if node.find_parent(['script','style','code','pre']):continue
            before=str(node);after=before
            for old,new in replacements.items():after=after.replace(old,new)
            if after!=before:node.replace_with(after)


def run():
    assert set(SOURCE_MAP)=={r['name'] for r in BASELINE},'Unmapped source requirements'
    for record in F+J:
        assert len(record)==6 and record[2] in {'Previously planned','New requirement'},record
    destinations={r[0]:r[2] for r in F+J}|{r[0]:'New requirement' for r in P}
    for record in BASELINE:
        target=SOURCE_MAP[record['name']]
        if record['status']=='Pending decision':assert destinations[target]=='New requirement' and target.startswith('P')
        if record['status']=='New requirement':
            assert destinations[target]==('Previously planned' if target.startswith('F') else 'New requirement')
        if record['status']=='Out of scope':assert target.startswith('X')
    p=ROOT/'AIAE_Master_Sign_Off.html';soup=BeautifulSoup(p.read_text(),'html.parser')
    old=list(soup.select('main > section.page[data-part-code="2"]'))
    pages=build_pages(soup)
    current_nodes={n['data-requirement-id']:n for page in pages for n in page.select('[data-requirement-id]')}
    assert set(current_nodes)==set(destinations),'Missing or unexpected functional requirement'
    assert sum(len(page.select('[data-requirement-id]')) for page in pages)==len(destinations),'Repeated functional requirement'
    for rid,node in current_nodes.items():
        assert node.get('data-delivery-status')==destinations[rid],rid
        assert node.get('data-scope')=='in-scope' and node.select_one('.prd-acceptance'),rid
    old_removal=soup.find(id='OOS-PRD-removals')
    if old_removal and old_removal not in old:old.append(old_removal)
    anchor=old[0]
    for page in pages:anchor.insert_before(page)
    for node in old:node.extract()
    add_aliases(soup,old,pages)
    for style_id in ['enterprise-prd-style','reference-prd-style']:
        style=soup.find(id=style_id)
        if style:style.decompose()
    style=soup.new_tag('style',id='reference-prd-style')
    style.string=(ROOT/'source/reference_prd.css').read_text()+'\n'+(ROOT/'source/reference_prd_overrides.css').read_text()+'\n'+(ROOT/'source/prd_brd_design.css').read_text()
    soup.head.append(style)
    from part_cover_design import install_cover_style
    install_cover_style(soup)
    from master_contents import build_contents
    build_contents(soup)
    normalise_environment_wording(soup)
    align_integration_boundaries(soup)
    inventory=soup.find(id='RES-CAPABILITIES')
    if inventory:
        for node in list(inventory.find_all(string=True)):
            old='existing pending PRD features still require a product decision.'
            if old in str(node):
                node.replace_with(str(node).replace(old,'P01–P10 are new requirements and in scope; their rule values and expected results must be confirmed before affected checks.'))
    ids=[n['id'] for n in soup.select('[id]')]
    broken=[a['href'] for a in soup.select('a[href^="#"]') if soup.find(id=a['href'][1:]) is None]
    assert len(ids)==len(set(ids)), 'Duplicate IDs'
    assert not broken,broken
    from blueprint_reference_language import clean_blueprint_references
    clean_blueprint_references(soup)
    p.write_text(str(soup))
    from sync_product_requirements import sync_product_requirements
    result=sync_product_requirements()
    write_review(soup,result)
    print(json.dumps({'master_pages':len(soup.select('main > section.page')),**result},indent=2))


def write_review(soup,result):
    current_status={r[0]:r[2] for r in F+J}|{r[0]:'New requirement' for r in P}
    record={'review_date':'2026-11-13','source_records':len(BASELINE),'presentation_reference':'BRD design system; concise content from the user-supplied PRD','functional_requirements':len(F+J+P),'new_business_requirements':len(P),'pending_features':0,
            'standalone_pages':result['pages'],'master_pages':len(soup.select('main > section.page')),
            'scope_clarification':'AIAE features are planned/in scope; P01–P10 are new/in scope. Supplied approved APIs and existing legacy ML batch/live routes are in scope when contracts/access are available. Mocks cover unavailable services. AIAE can adapt its generated applications after human edits; unrelated code import/maintenance and new model creation are excluded. Completion and formal sign-off are not inferred.',
            'mapping':[{'source':r['name'],'original_status':r['status'],'destination':SOURCE_MAP[r['name']],
                        'current_status':current_status.get(SOURCE_MAP[r['name']],'Out of scope'),
                        'scope':'in-scope' if SOURCE_MAP[r['name']].startswith(('F','J','P')) else 'out-of-scope'} for r in BASELINE]}
    (ROOT/'AIAE_PRD_Review_Traceability.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
    removed=[
        ('Vague acceptance instructions','Replaced generic test/review directions with observable expected results for all 39 functional requirements. Business-defined values remain governed by the agreed Japan baseline.'),
        ('Separate inputs and decisions page','Removed former master page 36 at the user’s request. Existing business-rule, acceptance and integration sections retain their own requirements.'),
        ('Repeated feature descriptions','Stage features with the same outcome now share one requirement row and acceptance check. No in-scope capability is removed.'),
        ('Repeated exclusion lists','Stage tables show included features only. Business exclusions, delivery boundaries and product removals each have one canonical register.'),
        ('Duplicate governance-removal explanations','The three removals appear once with the decision maker/date, rationale, impact and unrecorded business agreement. Platform boundaries link to that record.'),
        ('Long summary and unused status labels','The summary shows the purpose, four deliverables and current boundary. The glossary explains only the terms/classifications used in this PRD.'),
        ('Implementation prescriptions','Database/vendor choices, CI/CD mechanics and deployment internals remain Architecture/Technical Design concerns; the PRD specifies behaviour, constraints and evidence.'),
        ('Draft approach treated as delivery','An unavailable tool/input produces a recorded dependency and an untested check, not an automatic feature pass. Mock evidence is separate from connected API evidence.'),
    ]
    merged=[
        ('Contents labels and page navigation','Eight numbered sections use matching page headings and automatically calculated start/end page references. Planned and New origins, future scope and open removal agreement have distinct BRD palette cues.'),
        ('Discovery, questionnaires, gap analysis and context','AIAE features: discovery and context; one set of F01–F05 checks.'),
        ('Screens, data design, prototype, updates, code review and gates','AIAE features: design and build; F07, F11, F06 and F08.'),
        ('Deployment, traceability, independent handover and simulation','AIAE features: test and handover; F09, F10, F13 and F14. Simulation remains after review/handover.'),
        ('Audience/briefs; content/compliance; segmentation/next action','Five business-stage tables consolidate the original stage lists. J01–J15 and P01–P10 each have one behaviour and check.'),
        ('Source attribution, agent intake and return-to-agent routing','J05/J06 cover attribution and the agent-led handoff once; reporting is checked separately against recorded events.'),
        ('Supplied APIs, mock fallback and legacy model routes','One integration section defines contract/access dependencies, test modes and code/model boundaries.'),
        ('Acceptance notes scattered across feature and handover pages','Separate platform and Japan validation tracks, a common result record and quality checks. Business inputs remain in their relevant sections.'),
    ]
    gaps=[
        ('Business rules and Japanese review','Agnisha/Japan business owner must confirm values, authoritative wording/examples and the qualified reviewer/deputy before affected work.'),
        ('Japan UAT and acceptance','Priscilla, Agnisha and MetLife QA must supply the authoritative 58-case pack/applicability mapping, additional coverage, expected outcomes, pass thresholds and permitted differences before UAT.'),
        ('Required gates and simulation criteria','Priscilla and named gate owners must record triggers, approvers/deputies, mandatory/optional settings and escalation before gated actions; agree simulation criteria before UAT and confirm readiness before its demonstration.'),
        ('API and environment dependencies','MetLife service/environment owners must provide contracts, permitted test data, access and receiving operators. Missing endpoints are explicitly mocked or untested.'),
        ('Quality and build-time targets','Calvin, Bhagat and QA coordinate applicable workload/performance and recovery targets. Agnisha/Priscilla must decide Yes/No for build-time comparison and agree its basis.'),
        ('Business agreement to removals','Priscilla’s recorded removal decision remains. Agnisha’s response/date and impact treatment are still required for each item.'),
    ]
    mapping=table(['Original feature','Original status','Current classification','Canonical destination'],[(escape(r['name']),escape(r['status']),current_status.get(SOURCE_MAP[r['name']],'Out of scope')+(' · In scope' if SOURCE_MAP[r['name']].startswith(('F','J','P')) else ''),'<a href="01_AIAE_Product_Requirements.html#'+SOURCE_MAP[r['name']]+'">'+SOURCE_MAP[r['name']]+'</a>') for r in BASELINE])
    body=f'<h1>PRD review and changes</h1><p class="lead">V0.2 · 13 November 2026 · {result["pages"]} pages · 39 functional requirements · all 73 original feature/status records accounted for.</p>'
    body+=note('Editorial outcome','The standalone PRD and master contain the same revised specification. Every functional row now includes an acceptance check. Missing stakeholder decisions remain visible; this review does not assert executed tests or formal acceptance.')
    body+='<h2>Removed or shortened</h2>'+table(['Content','Reason'],removed)
    body+='<h2>Consolidated content</h2>'+table(['Original overlap','Revised location'],merged)
    body+='<h2>Conflicts and ambiguities resolved</h2>'+table(['Issue','Treatment'],[
        ('Platform evidence versus Japan’s 58 cases','Platform checks demonstrate AIAE capabilities. The 58 cases validate the generated Japan application; unmapped in-scope behaviour requires additional checks.'),
        ('Forms/source fixtures versus excluded D2C','Controlled forms and source-tagged test records are included; they do not authorise live D2C acquisition. Agent-led intake and return routing are included.'),
        ('Supplied endpoints versus mock-only wording','Approved APIs and legacy ML batch/live endpoints are in scope when contracts/access exist. Mocks cover unavailable services; mock passes do not prove real connectivity.'),
        ('Human edits versus unrelated application import','AIAE may adapt its generated application after human edits, preserving unrelated work and resolving conflicts. Unrelated application code remains API-only.'),
        ('Simulation versus platform self-improvement','After review/handover, uploaded Japan results drive prioritised application recommendations, human decisions and approved replay. AIAE itself is not modified.'),
        ('Removed governance administration versus mandatory controls','MetLife retains enterprise administration. Required POC approval gates, traceability and evidence remain included.'),
        ('Future possibilities versus committed scope','Future delivery requires a separate decision; production operation and additional markets are not commitments of this PRD.')])
    body+='<h2>Confirmations still required</h2>'+table(['Open input or decision','Owner and closure'],gaps)
    body+='<h2>Acceptance location</h2><p>Acceptance checks now sit beside their functional requirements in the <a href="01_AIAE_Product_Requirements.html#PRD-01">PRD feature tables</a>. The <a href="01_AIAE_Product_Requirements.html#PRD-ACCEPTANCE">validation section</a> defines the two evidence tracks and the common result record. This report does not repeat a second acceptance specification.</p>'
    body+='<h2>Complete source mapping</h2><p>Original classifications are retained as history. F01–F14 are planned and in scope; the ten formerly pending P01–P10 requirements are new and in scope. Detailed business inputs still need confirmation. All 39 functional requirements are present once, each with a check.</p>'+mapping
    css='body{font:15px/1.5 Arial,sans-serif;color:#173f55;background:#f3f7fa;margin:0}main{max-width:1080px;margin:30px auto;padding:38px;background:white;border-top:6px solid #0780c8}h1{font-size:32px;margin:0}h2{margin-top:32px;color:#103f59}.lead{color:#486d82}table{width:100%;border-collapse:collapse;margin:16px 0}th,td{text-align:left;vertical-align:top;padding:12px;border-bottom:1px solid #d6e4ec}thead th{background:#103f59;color:white}tbody th{width:30%}a{color:#0780c8}.ep-note{background:#eef7fb;border-left:4px solid #0780c8;padding:16px;margin:20px 0}.ep-note p{margin:5px 0 0}@media print{body{background:white}main{margin:0;padding:0}tr{break-inside:avoid}}'
    (ROOT/'AIAE_PRD_Review_and_Changes.html').write_text('<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>AIAE PRD review and changes</title><style>'+css+'</style><main>'+body+'</main></html>')


if __name__=='__main__':
    run()
