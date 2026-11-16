"""Planned product features from the BRD and the supplied 6 November comparison."""
from html import escape
from content import p
from scope import prd_scope, business_scope, platform_scope, removal_register, BUSINESS_EXCLUSIONS, PLATFORM_EXCLUSIONS, exclusion_status

from product_additions import GROUPS as ADDITIONAL_GROUPS, ACCEPTANCE, pages as additional_pages
from platform_requirements import GROUPS as PLATFORM_GROUPS, ACCEPTANCE as PLATFORM_ACCEPTANCE, pages as platform_pages

VERSION = '0.5'
ADDITIONAL_GROUPS = ADDITIONAL_GROUPS + PLATFORM_GROUPS
ACCEPTANCE = {**ACCEPTANCE, **PLATFORM_ACCEPTANCE}

# Stage labels distinguish earlier Japan POC validation plans from additions in Agnisha's BRD.
GROUPS = [
 ('PRD-01', 'AIAE platform features', [
  ('Project workspace', 'Planned', 'Keep files, access and versions together. The admin selects POC checkpoints and assigns reviewers.', 'Blueprint PF-01–03, PF-20'),
  ('Business understanding', 'Planned', 'Summarise users, the intended outcome and open questions. Check that the request fits the lead-management scope.', 'Blueprint PF-04–05; BRD §§1–6'),
  ('Requirements and journeys', 'Planned', 'Document the user journey, business rules, owners and example inputs with expected results.', 'Blueprint PF-06; BRD §§4–9'),
  ('Screens and workflow design', 'Planned', 'Produce a screen flow and input-field specification for the agreed POC journey.', 'Blueprint PF-07–08; BRD §10; narrowed to screens and workflow'),
  ('Data sources and database design', 'Planned', 'Identify approved data sources. Define tables, keys and relationships in an ER diagram. Show data flows and map source fields to database fields, with types and validation rules. Confirm the design with MetLife before generating database code. AIAE uses PostgreSQL; generated POCs can use SQLite internally when approved for the request.', 'Blueprint PF-07–08; BRD §10; user-confirmed POC data design'),
  ('Application generation', 'Planned', 'Generate runnable POC code and database migrations from the agreed requirements and data design. List dependencies and tool gaps.', 'Blueprint PF-09–11'),
  ('Testing and handover', 'Planned', 'Check normal inputs, invalid inputs, permissions and failures against agreed results. Hand over code, design documents, setup instructions, results and known limits.', 'Blueprint PF-12–16, PF-18, PF-21, PF-23–24; testing and handover only'),
 ]),
 ('PRD-02', 'Campaign features', [
  ('Audience segmentation and targeting', 'New', 'Define target audiences using approved customer, market and channel information.', 'Comparison 1a'),
  ('Campaign planning and briefs', 'New', 'Create campaign plans with clear objectives, audiences, products and expected responses.', 'Comparison 1b'),
  ('Campaign content creation', 'New', 'Draft on-brand content using approved product facts and claims.', 'Comparison 2a'),
  ('Campaign compliance and privacy review', 'New', 'Flag content, consent and privacy issues against approved rules for MetLife review.', 'Comparison 2b–2c'),
  ('Campaign publishing and activation', 'New', 'Not included: publishing or launching campaigns on search, social, display or organic channels.', 'Comparison 2d'),
  ('Campaign controls', 'New', 'Not included: operating campaign targeting, bids, budgets or publishing schedules.', 'Comparison 2e'),
  ('Traffic routing', 'New', 'Not included: directing visitors to content, landing pages or acquisition journeys.', 'Comparison 2f'),
  ('Campaign optimisation', 'New', 'Not included: optimising audiences, creative, channels or media spend from campaign results.', 'Comparison 2g'),
 ]),
 ('PRD-03', 'Lead capture and permission', [
  ('Dynamic lead-capture forms', 'New', 'Create forms that adapt to the enquiry and validate required fields. Use approved test data and mock interfaces; no chatbots or conversational AI.', 'Comparison 3a'),
  ('Intent detection', 'Planned', 'Detect intent from digital behaviour before and after a lead is created.', 'Comparison 3b'),
  ('Organic, paid and app lead intake', 'Planned', 'Read test lead records representing organic, paid and MetLife app sources; retain the source on each record.', 'Comparison 4a'),
  ('Agent-led channel', 'New', 'Receive test leads from agents and retain the sharing agent and consent. Use mock interfaces; D2C intake remains excluded.', 'Comparison 4b'),
  ('Lead data validation', 'New', 'Check required fields and data quality; hold or return invalid records.', 'Comparison 4c gap'),
  ('Duplicate handling and identity', 'Planned', 'Merge confirmed duplicates, enrich permitted data and hold uncertain matches for review.', 'Comparison 4c–4d existing-scope portion'),
  ('New or existing customer flag', 'New', 'Identify new prospects and existing customers; keep unresolved identities separate.', 'Comparison 4d gap'),
  ('Consent capture and history', 'New', 'Record permission, its source, changes and withdrawal.', 'Comparison 5a gap'),
  ('Consent checks and preferences', 'Planned', 'Check permission before a simulated send; apply preferences, quiet hours and frequency limits.', 'Comparison 5a–5b'),
 ]),
 ('PRD-04', 'Scoring and routing', [
  ('Lead segmentation and personas', 'Planned', 'Classify leads using approved profile and behaviour data, showing confidence to reviewers.', 'Comparison 6a'),
  ('Score-based next action', 'Planned', 'Read supplied test scores and apply agreed next-action rules. Do not calculate or update scores.', 'Comparison 6b'),
  ('Priority tiers and lead status', 'New', 'Apply business-defined priority tiers and lead-status rules.', 'Comparison 6c gap'),
  ('Human review of uncertain decisions', 'New', 'Escalate uncertain persona or score decisions, including leads near handoff thresholds.', 'Comparison 6d'),
  ('Dynamic journey routing', 'Planned', 'Move leads between nurture, hold, suppress, revive and advisor handoff.', 'Comparison 7a'),
  ('Agent-led routing', 'New', 'Route a test lead back to its sharing agent under agreed rules. Use mock interfaces; D2C journeys remain excluded.', 'Comparison 7a–7b agent-led portion'),
  ('Advisor matching', 'New', 'Match leads to advisors by location, language, capacity and skills.', 'Comparison 7b'),
  ('Response deadlines and escalation', 'New', 'Track assignment and response deadlines; escalate overdue actions.', 'Comparison 7c'),
  ('Source and channel attribution', 'Planned', 'Track permitted sources and channels, including agent-led intake and routing, in the POC. D2C remains excluded.', 'BRD §7 cross-stage capability'),
 ]),
 ('PRD-05', 'Engagement and advisor support', [
  ('Personalised messages', 'Planned', 'Draft relevant messages from permitted context, with review where required.', 'Comparison 8a'),
  ('Offer and incentive selection', 'Planned', 'Recommend approved offers or incentives using intent and agreed rules.', 'Comparison 8b'),
  ('Channel and send-time choice', 'Planned', 'Recommend a channel and time within consent, preference and frequency rules; no live sends.', 'Comparison 8c'),
  ('Speed to first contact', 'New', 'Measure simulated first-contact time and flag delays against agreed targets.', 'Comparison 8d'),
  ('Advisor briefing', 'Planned', 'Summarise lead context, previous contact, signals and the reason for handoff.', 'Comparison 9a'),
  ('Advisor next action and talking points', 'Planned', 'Suggest next steps and talking points; the advisor makes the customer decision.', 'Comparison 9b'),
  ('Advisor coaching and role-play', 'New', 'Not included: coaching simulations, practice conversations or role-play tools.', 'Comparison 9c'),
 ]),
 ('PRD-06', 'Conversion and nurturing', [
  ('Conversion tracking', 'Planned', 'Record mock application and sales outcomes to check approved journeys. Do not update scores.', 'Comparison 10a'),
  ('Win and loss analysis', 'New', 'Not included: analysing sales win/loss reasons or connecting to live sales systems.', 'Comparison 10a excluded portion'),
  ('Stalled application follow-up', 'New', 'Use mock application, identity-check and underwriting status to detect delays and suggest follow-up.', 'Comparison 10b'),
  ('Non-converted lead nurturing', 'Planned', 'Nurture, recycle, revive or retire leads using permission, engagement and non-conversion reasons.', 'BRD §7 stage 9; comparison 11a partial'),
  ('Existing-customer journeys', 'Planned', 'Support retention, renewal, referral, up-sell and cross-sell under agreed purpose and permission rules.', 'BRD §§6–7 stage 10'),
  ('Policy and servicing context', 'New', 'Use approved test policy and servicing data to check agreed Japan customer journeys.', 'Comparison 6b gap; BRD §7 stage 10'),
  ('Source-to-sale reporting', 'Planned', 'Report source-to-sale conversion, contact timing and nurture results from POC test events.', 'BRD §7 stage 11; §11'),
  ('Journey coordination and review', 'Planned', 'Coordinate POC journeys and suggest business-rule improvements for human review. Do not change AIAE itself.', 'BRD §7 cross-stage and stage 11'),
 ]),
]


GROUPS.extend(ADDITIONAL_GROUPS)

# Stage 11 is the BRD Learning stage, described as business reporting to avoid implying platform self-improvement.
STAGES = [
 (1, 'Traffic generation', GROUPS[1][2]),
 (2, 'Traffic-to-lead', GROUPS[2][2][:2]),
 (3, 'Capture', GROUPS[2][2][2:]),
 (4, 'Qualification', GROUPS[3][2][:4]),
 (5, 'Allocation', GROUPS[3][2][4:8]),
 (6, 'Engagement', GROUPS[4][2][:4]),
 (7, 'Advice', GROUPS[4][2][4:]),
 (8, 'Conversion', GROUPS[5][2][:3]),
 (9, 'Nurture', GROUPS[5][2][3:4]),
 (10, 'Post-sale', GROUPS[5][2][4:6]),
 (11, 'Reporting and insights', GROUPS[5][2][6:7]),
 (None, 'Across stages', [GROUPS[3][2][8], GROUPS[5][2][7]]),
]
LAYOUT = [
 ('PRD-02', 'Traffic generation and lead intent', STAGES[:2]),
 ('PRD-03', 'Capture and qualification', STAGES[2:4]),
 ('PRD-04', 'Allocation, engagement and advice', STAGES[4:7]),
 ('PRD-06', 'Conversion, nurture and reporting', STAGES[7:]),
]
FEATURE_STAGE={row[0]:'AIAE platform' for row in GROUPS[0][2]}
FEATURE_PAGE={row[0]:'PRD-01' for row in GROUPS[0][2]}
for page,heading,stages in LAYOUT:
 for number,name,rows in stages:
  for row in rows:
   FEATURE_STAGE[row[0]]=f'{number}. {name}' if number else name
   FEATURE_PAGE[row[0]]=page

for page,_,rows in ADDITIONAL_GROUPS:
 for row in rows:
  FEATURE_STAGE[row[0]]='AIAE platform'
  FEATURE_PAGE[row[0]]=page

# Planned/New records origin; current POC treatment is a separate scope decision.
INCLUDED_FEATURES = {
 'Audience segmentation and targeting',
 'Campaign planning and briefs',
 'Campaign content creation',
 'Campaign compliance and privacy review',
 'Dynamic lead-capture forms',
 'Agent-led channel',
 'Agent-led routing',
 *[row[0] for row in GROUPS[0][2]],
 *[row[0] for _,_,rows in ADDITIONAL_GROUPS for row in rows],
}
EXCLUDED_FEATURES = {
 *[row[0] for row in GROUPS[1][2][4:]],
 'Advisor coaching and role-play',
 'Win and loss analysis',
}
LIMITED_FEATURES = {'Score-based next action': 'Supplied test scores only', 'Source and channel attribution': 'Permitted sources only'}

DELIVERY_STATUSES = {
 'Demonstrated in the POC': 'Working behaviour shown against agreed examples, with a dated demonstration or test record and its limits.',
 'Designed for later production use': 'Documented production design with an agreed later-delivery boundary; not implemented or proven by the POC.',
 'Previously planned': 'Present in an earlier plan or blueprint. This records the baseline, not completed delivery or a new commitment.',
 'New requirement': 'An addition to the earlier baseline, accepted for the current POC scope. Demonstration is still required.',
 'Removed by product decision': 'Previously proposed functionality removed by a recorded product decision; the removal record states the owner, reason, business agreement and impact.',
 'Out of scope': 'Excluded from the current delivery. This does not by itself establish a prior commitment or a product-removal decision.',
 'Pending decision': 'The feature is identified, but inclusion, acceptance or delivery treatment still needs an explicit decision.',
}
FEATURE_ORIGIN = {row[0]:row[1] for _,_,rows in GROUPS for row in rows}

def scope_status(name):
 if name in EXCLUDED_FEATURES:return 'Out of scope', 'excluded'
 if FEATURE_ORIGIN[name]=='Planned':return 'Previously planned', 'previously-planned'
 if name in INCLUDED_FEATURES:return 'New requirement', 'new-requirement'
 return 'Pending decision', 'pending-decision'

FEATURE_DELIVERY_STATUSES = {name:scope_status(name)[0] for name in FEATURE_ORIGIN}
FEATURE_DELIVERY_STATUSES.update({name:'Out of scope' for _,name,_ in BUSINESS_EXCLUSIONS})
FEATURE_DELIVERY_STATUSES.update({name:exclusion_status(name) for name,_,_,_ in PLATFORM_EXCLUSIONS})

def scope_treatment(name):
 if name in EXCLUDED_FEATURES:return 'Excluded from the current platform and POC delivery.'
 if name in LIMITED_FEATURES:return LIMITED_FEATURES[name] + '; confirm the requested demonstration and expected results.'
 if name in INCLUDED_FEATURES:return 'Included in the current POC scope; no completed demonstration is asserted. Agree examples and expected results before build.'
 return 'Confirm selection and expected results for a specific business request before delivery; no completed demonstration is asserted.'

def feature_html(row):
 name,label,description,reference=row
 extra=' prd-deferred' if name in EXCLUDED_FEATURES else ''
 scope_label,scope_class=scope_status(name)
 status=f'<span class="scope-status {scope_class}" aria-label="Delivery status: {scope_label}">{scope_label}</span>'
 body=f'<p>{escape(description)}</p>'
 if name=='Data sources and database design':
  body=('<div class="prd-data-design"><div><b>Data sources</b><p>Identify approved sources and the data needed for the POC.</p></div>'
        '<div><b>ER and data-flow diagrams</b><p>Show tables, keys and relationships, and how data moves through the POC.</p></div>'
        '<div><b>Field mapping</b><p>Map source fields to database fields, with data types and validation rules.</p></div></div>'
        '<p class="prd-data-rule">Confirm the data design with MetLife before generating code. AIAE uses PostgreSQL; generated POCs can use SQLite internally when approved for the request.</p>')
 if name in ACCEPTANCE:
  body+=f'<p class="prd-acceptance"><b>Acceptance example:</b> {escape(ACCEPTANCE[name])}</p>'
 badges=f'<div class="prd-badges">{status}</div>'
 return (f'<article class="prd-feature{extra}" data-feature="{escape(name,quote=True)}" data-origin="{label}" data-delivery-status="{scope_label}" data-poc-included="{str(name in INCLUDED_FEATURES).lower()}" aria-label="{escape(name,quote=True)}: {scope_label}">'
         f'<header><h3>{escape(name)}</h3>{badges}</header>'
         f'{body}</article>')

summary='<div class="prd-purpose"><span class="prd-eyebrow">AIAE Lead Management</span>'+p('AIAE is a reusable regional AI-first platform. This POC uses the Japan foundation to generate and revise lead-management solutions and stress-test portability against Japan and India.')+'</div>'
summary+='<ol class="prd-flow"><li><span>01 · MetLife</span><b>Share the request</b><p>Define the business need and expected result.</p></li><li><span>02 · AIAE</span><b>Create the prototype</b><p>Build from agreed requirements and check expected results.</p></li><li><span>03 · MetLife</span><b>Take it forward</b><p>Receive the package and own the remaining delivery.</p></li></ol>'
summary+='<div class="prd-focus"><h2>Initial delivery focus</h2><p>Read business requests, agree the screens and data design, and build a POC package MetLife can run. Generate database code and migrations from the agreed ER diagram and field mappings when needed.</p></div>'
summary+='<div class="prd-tool-paths"><article><b>Approved tools available</b><p>Build and check the supported parts of the POC.</p></article><article><b>Required tool unavailable</b><p>Provide a draft approach for the affected work, including gaps and next steps.</p></article></div>'
summary+='<div class="prd-scope-note"><h2>Keep the initial POC focused</h2><p>Use the Japan POC as the validation baseline, together with the accepted BRD additions: campaign planning, audience targeting, content drafting, compliance/privacy review, dynamic forms and agent-led intake/routing. Use test data and mock interfaces; no live connections or score calculation. <a href="#PRD-platform-scope">See all current exclusions →</a></p></div>'
summary+='<p class="prd-small">Every feature has one delivery status. Prior plans and accepted requirements are not evidence of completed delivery. <a href="#PRD-status">See status definitions and evidence rules →</a></p>'
summary+='<aside class="prd-handover"><b>After POC handover, MetLife owns the remaining work</b><p>Independent operation of the handed-over platform and POCs, further development, live integrations, QA, UAT, required approvals, production deployment, maintenance and operations.</p></aside>'
status_guide='<p class="prd-catalogue-note">One status per feature. Use the definitions below consistently across the catalogue and exclusion register.</p>'
status_guide+='<div class="prd-status-definitions">'+''.join(f'<article><h3>{escape(label)}</h3><p>{escape(detail)}</p></article>' for label,detail in DELIVERY_STATUSES.items())+'</div>'
status_guide+='<div class="prd-scope-note"><h2>Current evidence</h2><p>The supplied suite describes pre-development work. It contains no accepted feature-level demonstration record or agreed later-production feature allocation. Neither status is assigned on that basis alone.</p><p>Previously planned features retain their earlier baseline. Accepted additions are New requirement; unagreed additions are Pending decision. Existing test-data, mock-interface and supplied-score limits still apply.</p></div>'
status_guide+='<p class="prd-small">Priscilla records product decisions; Agnisha’s business agreement is recorded separately. A change to Demonstrated in the POC requires a dated result and evidence reference. <a href="#PRD-removals">See removal decisions →</a></p>'
status_guide+='<div class="prd-handover-checks"><h2>Checks before handover</h2><ol><li><b>Expected results</b><span>Agreed examples produce the expected behaviour and mapped data.</span></li><li><b>Boundaries hold</b><span>Invalid inputs and prohibited actions are blocked or flagged as agreed.</span></li><li><b>Package runs</b><span>Follow setup instructions in the approved environment. Record failures and limits.</span></li></ol></div>'
POC_SUCCESS_CRITERIA = [
 ('Receive cleaned Japan requirements', 'AIAE receives the cleaned Japan requirements from MetLife. Record the agreed version, scope, owners and unresolved inputs before generation.'),
 ('Generate a comparable application', 'Generate a lead-management application comparable to the existing Japan POC against agreed behaviour and requirements. Record permitted differences; identical source code is not required.'),
 ('Include a usable interface', 'Provide a working interface through which MetLife reviewers can complete the agreed lead-management journeys and understand validation, errors and outcomes.'),
 ('Deploy to the controlled sandbox', 'AIAE deploys the identified candidate to the approved controlled sandbox using authorised access. Record its version, deployment result, reviewer access and smoke checks; no production release or live market connection.'),
 ('Run unit and automated checks', 'Run unit tests and agreed automated checks against the deployed candidate’s source version. Retain commands, expected and actual results, logs, defects and rerun evidence.'),
 ('Enable review of all 58 UAT cases', 'Receive and version MetLife’s existing 58-case UAT pack. Map every case to the cleaned requirements and candidate, and provide sandbox access and fixtures so MetLife can review the result.'),
 ('Record passed, failed and untested', 'Keep all 58 case IDs in the results register with expected/actual results, evidence, reviewer and candidate version. Passed + failed + untested must total 58. Blocked or unrun cases are untested with a reason; they are never counted as passed.'),
 ('Confirm time-to-build measurement', 'Before UAT, record whether time-to-build will be measured against the Japan POC: Yes or No, with the decision owner, date and reason. The decision and baseline are currently not recorded.'),
]
success='<p class="prd-catalogue-note">AIAE will deliver and evidence the following outcomes. These are acceptance criteria to agree, not claims of completed work.</p>'
success+='<table class="prd-success-table"><thead><tr><th scope="col">Success criterion</th><th scope="col">Required outcome and evidence</th></tr></thead><tbody>'+''.join(f'<tr><th scope="row">{escape(title)}</th><td>{escape(detail)}</td></tr>' for title,detail in POC_SUCCESS_CRITERIA)+'</tbody></table>'
success+='<div class="prd-scope-note"><h2>Agree before UAT starts</h2><p>Agnisha, Priscilla and MetLife’s named UAT and technical reviewers must agree the criteria, 58-case pack, expected results, allowed differences, pass thresholds and treatment of failed or untested cases. Record the version, decision, owners and date. Agreement is not recorded; UAT must not start until it is.</p></div>'
success+='<p class="prd-small"><b>If time-to-build is measured:</b> agree the Japan baseline and comparable scope, start/end events, elapsed time versus effort, and treatment of waiting time and rework. Suggested window: accepted cleaned requirements to sandbox-ready candidate after automated checks. Agree any improvement target before UAT; do not claim a speed gain without comparable evidence.</p>'
PAGES=[('PRD-summary','Executive summary',summary),('PRD-SUCCESS','POC success criteria',success),('PRD-status','Delivery status definitions',status_guide)]
platform=p('AIAE will help MetLife define, build and hand over lead-management POCs.')
platform+='<div class="prd-platform-flow"><span>Understand</span><i>→</i><span>Design</span><i>→</i><span>Generate</span><i>→</i><span>Check</span><i>→</i><span>Hand over</span></div>'
platform+='<p class="prd-shared-labels">These seven core features remain included. The following pages add the September regional platform baseline and today’s clarifications. Completed delivery is not asserted.</p>'
platform+='<div class="prd-platform-grid">'+''.join(feature_html(row) for row in GROUPS[0][2])+'</div>'
platform+='<p class="prd-small prd-boundary-note">POC reviews are configurable. MetLife owns required processes and formal QA/UAT. AIAE supplies files and makes agreed corrections.</p>'
PAGES.append(('PRD-01','AIAE platform features',platform))
PAGES.extend(platform_pages(feature_html))
PAGES.extend(additional_pages(feature_html))
TOC = [
 ('PRD-summary','POC success and delivery status','Success criteria, the 58-case UAT review, agreement before UAT and delivery status definitions.','PRD-status'),
 ('PRD-01','AIAE platform requirements','September baseline, Japan/India portability, context packages, human gates, simulation, API integration and generated-code updates.','PRD-INTEGRATION'),
 ('PRD-02','POC capabilities across MetLife’s stages','Feature status and behaviour across the lead-management journey.','PRD-06'),
 ('PRD-platform-scope','Exclusions and product decisions','Current boundaries, removed features and decision records.','PRD-removals'),
]
TOC_ENTRIES=[(start,title) for start,title,_,_ in TOC]
PAGE_FLOWS={
 'PRD-02':['Audience','Campaign','Lead intent'],
 'PRD-03':['Lead record','Validation','Qualification'],
 'PRD-04':['Allocation','Engagement','Advice'],
 'PRD-06':['Sales outcome','Nurture or post-sale','Report and review'],
}
def outcome_flow():
 return '<svg class="prd-page-flow prd-outcome-flow" viewBox="0 0 660 100" role="img" aria-label="Sales outcome branches: converted leads go to post-sale; non-converted leads go to nurture. Both feed business reporting and insights."><g fill="#edf6fb" stroke="#bdd7e2"><rect x="1" y="30" width="155" height="40" rx="3"/><rect x="230" y="1" width="200" height="40" rx="3"/><rect x="230" y="59" width="200" height="40" rx="3"/><rect x="500" y="30" width="159" height="40" rx="3"/></g><g fill="none" stroke="#087abd" stroke-width="1.6"><path d="M156 50 H188 V21 H225 M219 16 L225 21 L219 26 M188 50 V79 H225 M219 74 L225 79 L219 84"/><path d="M430 21 H465 V50 H495 M489 45 L495 50 L489 55 M430 79 H465 V50"/></g><g fill="#103f59" font-family="Inter, Arial, sans-serif" font-size="12" font-weight="600" text-anchor="middle"><text x="78" y="54">Sales outcome</text><text x="330" y="17">Converted</text><text x="330" y="32">Post-sale</text><text x="330" y="75">Not converted</text><text x="330" y="90">Nurture</text><text x="580" y="46">Reporting</text><text x="580" y="61">and insights</text></g></svg>'

for page,heading,stages in LAYOUT:
 body='<p class="prd-catalogue-note">One delivery status per feature. Confirm the selected demonstration and expected results; use test data and mock interfaces.</p>'
 diagram='<svg class="prd-page-flow" viewBox="0 0 660 48" role="img" aria-label="'+escape(' → '.join(PAGE_FLOWS[page]),quote=True)+'">'
 for index,step in enumerate(PAGE_FLOWS[page]):
  x=index*230
  diagram+=f'<rect x="{x+1}" y="1" width="198" height="46" rx="3" fill="#edf6fb" stroke="#c7dfe8"/><path d="M{x+1} 2 H{x+199}" stroke="#087abd" stroke-width="3"/><text x="{x+100}" y="29" text-anchor="middle" fill="#103f59" font-family="Inter, Arial, sans-serif" font-size="13" font-weight="600">{escape(step)}</text>'
  if index<2:diagram+=f'<path d="M{x+205} 24 H{x+225} M{x+219} 18 L{x+225} 24 L{x+219} 30" fill="none" stroke="#087abd" stroke-width="1.6"/>'
 diagram+='</svg>'
 body+=outcome_flow() if page=='PRD-06' else diagram
 for number,name,rows in stages:
  anchor=f'PRD-stage-{number:02}' if number else 'PRD-cross-stage'
  attr=f' data-metlife-stage="{number}"' if number else ''
  number_label=f'Stage {number}' if number else '↔'
  if number==6:body+='<span id="PRD-05" aria-hidden="true"></span>'
  body+=f'<section class="prd-stage-section" id="{anchor}"{attr}><h2><span>{number_label}</span>{escape(name)}</h2><div class="prd-feature-list">'
  body+=''.join(feature_html(row) for row in rows)+'</div></section>'
 PAGES.append((page,heading,body))

PAGES.append(('PRD-platform-scope','Platform exclusions and removals',platform_scope()))
PAGES.append(('PRD-scope','Out of scope: delivery boundaries',prd_scope()))
PAGES.append(('PRD-business-scope','Out of scope: business features',business_scope()))

PAGES.append(('PRD-removals','Product removal decisions',removal_register()))

# Restore selected V0.1 detail within the current product scope.
from blueprint_completion import VERSIONS, complete_pages, complete_toc
VERSION = VERSIONS['PRD']
PAGES = complete_pages(PAGES, 'PRD')
TOC = complete_toc(TOC, 'PRD')
TOC_ENTRIES = [(start, title) for start, title, _, _ in TOC]

# Consolidated scope and ownership wording.
from document_consistency import VERSIONS as CURRENT_VERSIONS, apply_pages
VERSION = CURRENT_VERSIONS['PRD']
PAGES = apply_pages(PAGES)
