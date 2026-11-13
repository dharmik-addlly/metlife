"""Business needs for the complete lead-management journey and pre-build assessment."""
from html import escape
from content import p, table
from product import PAGES as PRODUCT_PAGES

VERSION = '0.2'
COVER_PURPOSE = 'MetLife’s business needs from traffic to lead to sale, including new and existing customers, market assessment and the gaps to resolve before build.'
TOC = [
 ('BRD-01', 'The complete business journey', 'Business outcomes and all eleven lead-management stages.', 'BRD-04'),
 ('BRD-JOURNEYS', 'Customers and entry channels', 'New and existing customers, channel ownership and performance.', 'BRD-CHANNELS'),
 ('BRD-REVIEWS', 'Human review and intervention', 'Decisions, exceptions, approvals and accountable owners.', 'BRD-REVIEWS'),
 ('BRD-ASSESSMENT', 'Market and regional assessment', 'Evidence of current practice and comparison with the Asia baseline.', 'BRD-REGIONAL'),
 ('BRD-03', 'Gap analysis before build', 'Confirm unmet needs, priorities and acceptance; distinguish later improvement.', 'BRD-IMPROVEMENT'),
 ('BRD-05', 'Business acceptance and results', 'Handover responsibilities, business evidence and success measures.', 'BRD-05'),
]

# Cross-stage business rules retained in the traceability workbook.
BUSINESS_REQUIREMENTS = [
 ('Reliable customer identity',
  'Keep lead records complete and avoid duplicates. Confirm identity before classifying a new prospect or existing customer.',
  'An uncertain match stays unclassified for review.', 'PRD-03, PRD-06'),
 ('Permission before contact',
  'Check purpose, channel and timing permissions before contact. Record permission changes and withdrawal.',
  'Withdrawing permission blocks the next contact.', 'PRD-02–03, PRD-05'),
 ('Explainable lead priority',
  'Apply agreed priority and next-action rules. Explain the result and send uncertain decisions for review.',
  'A changed signal triggers a fresh priority check.', 'PRD-04'),
 ('Clear follow-up ownership',
  'Show the owner, next action and deadline. Respect the sharing agent and the agreed, permitted customer route.',
  'An overdue action follows the agreed escalation rule.', 'PRD-04–05'),
 ('Human control of decisions',
  'Keep advice, suitability, underwriting, pricing and eligibility decisions with authorised people. Record required approvals.',
  'A step requiring approval waits until it is recorded.', 'PRD-01, PRD-04–05'),
 ('Continued customer follow-up',
  'Continue permitted follow-up for stalled and non-converted leads. Keep prospect and existing-customer journeys distinct.',
  'A non-converted lead follows its agreed nurture, hold or retirement rule.', 'PRD-06'),
 ('Traceable business results',
  'Connect the source, owner, contact history and sales outcome. Use agreed statuses and record non-conversion reasons.',
  'A lead’s source, contacts and sales outcome remain linked.', 'PRD-03–06'),
 ('Rules for each market',
  'Apply agreed local language, data-use, data-location and process rules. Record differences from the regional approach.',
  'The journey follows the selected market’s language and data rules.', 'PRD-01, PRD-02–06'),
 ('Complete traffic-to-sale journey',
  'Link traffic, enquiries, qualification, allocation, engagement, advice and sales outcomes; continue with permitted nurture and post-sale follow-up.',
  'A case can be traced from its entry channel to a sale, non-sale or ongoing follow-up.', 'BRD-01, BRD-04; PRD-02–06'),
 ('Distinct customer journeys',
  'Separate new prospects, existing customers, dormant prospects and lapsed policyholders. Confirm identity, permitted data and ownership before choosing a route.',
  'An existing-customer enquiry uses the agreed entry stage without being treated as a new prospect.', 'BRD-JOURNEYS; PRD-03, PRD-06'),
 ('Lead-entry channel context',
  'Retain how the lead entered, the source or campaign, permissions and the responsible agent or team. Assess regional channels separately from committed POC scope.',
  'An agent-led lead retains its sharing agent through an agreed handoff.', 'BRD-CHANNELS; PRD-03–04'),
 ('Comparable channel performance',
  'Agree traffic-to-lead, lead-to-sale, response-time and channel-mix measures, with a period, denominator, owner and data-quality limitations.',
  'A channel comparison states the customer cohort, attribution rule and missing information.', 'BRD-CHANNELS, BRD-05; PRD-06'),
 ('Evidence-based market current state',
  'Confirm the actual process, channels, data, owners, decision gates and performance before treating a regional assumption as a local requirement.',
  'Each material current-state statement has a market owner, evidence and a confirmation status.', 'BRD-ASSESSMENT; PRD-01'),
 ('Regional comparison and material differences',
  'Compare the selected market with the Asia baseline and confirmed market practices; agree common needs, local variations, material exceptions and readiness gaps.',
  'A regional difference records its business impact and agreed treatment without assuming another market works the same way.', 'BRD-REGIONAL; PRD-01'),
 ('Initial gap analysis before build',
  'Use submitted evidence to identify missing, conflicting or unmet business needs, prioritise them and agree owners and expected results before selecting the POC request.',
  'The business owner validates each priority gap and its acceptance criteria before the affected work proceeds.', 'BRD-03; PRD-01'),
 ('Separate later business improvement',
  'After rollout, MetLife reviews actual outcomes against an agreed baseline and approves any changes through a new business request and scope decision.',
  'A later improvement is recorded separately from the initial gap assessment and cannot change AIAE autonomously.', 'BRD-IMPROVEMENT; PRD-06, PRD-scope'),
]

# Eleven stages follow the regional BRD and the PRD; stages 9 and 10 are outcome branches.
LEAD_STAGES = [
 ('Traffic generation', 'Reach potential customers through approved campaigns and channels.'),
 ('Traffic-to-lead', 'Turn interest into an enquiry through approved forms and agent-led entry.'),
 ('Capture', 'Validate details, resolve identity and record consent.'),
 ('Qualification', 'Assess intent, segment leads and set priority.'),
 ('Allocation', 'Confirm the sharing agent or approved owner, route and deadline.'),
 ('Engagement', 'Make timely, permitted contact through the right channel.'),
 ('Advice', 'Understand needs; authorised people guide advice and suitability.'),
 ('Conversion', 'Track the proposal, application and sale or non-sale outcome.'),
 ('Nurture', 'Follow up, revive or retire eligible non-converted and dormant leads.'),
 ('Post-sale', 'Onboard customers and support permitted renewal, up-sell and cross-sell.'),
 ('Reporting and review', 'Measure traffic-to-sale results; MetLife approves later business improvements.'),
]

def stage_card(number):
 name,description=LEAD_STAGES[number-1]
 return (f'<article class="lm-stage" id="BRD-stage-{number:02}" data-lead-stage="{number}">'
         f'<div class="lm-stage-heading"><span>{number:02}</span><h3>{escape(name)}</h3></div>'
         f'<p>{escape(description)}</p></article>')

stage_diagram='<figure class="lm-map" aria-label="MetLife lead-management stages and outcome routes"><div class="lm-reading-order">Read each row left to right, then continue down.</div>'
for label,numbers in [('Attract and identify',[1,2,3]),('Qualify and engage',[4,5,6]),('Advise and record the outcome',[7,8])]:
 stage_diagram+=f'<div class="lm-phase"><h2>{label}</h2><div class="lm-stage-row">'+''.join(stage_card(n) for n in numbers)+'</div></div>'
 stage_diagram+='<div class="lm-down" aria-hidden="true">↓</div>'
stage_diagram+=('<div class="lm-outcomes"><h2>Continue according to the outcome</h2><div class="lm-branch-line" aria-hidden="true"></div>'
 '<div class="lm-branch-grid"><div><span class="lm-route">Not converted / dormant lead</span>'+stage_card(9)+'</div>'
 '<div><span class="lm-route">Policy sold / existing customer</span>'+stage_card(10)+'</div></div></div>'
 '<div class="lm-down" aria-hidden="true">↓</div><div class="lm-learning">'+stage_card(11)+
 '<span class="lm-loop">↶ Later business review informs earlier stages</span></div>'
 '<figcaption>Existing customers may enter at later stages. The route follows the market, channel, customer status and permissions.</figcaption></figure>')

def business_cards(rows):
 return '<div class="brd-requirements">'+''.join(
  f'<article><h2>{escape(title)}</h2><p>{escape(text)}</p></article>' for title,text in rows)+'</div>'

def business_record(title, rows):
 return f'<div class="brd-proof"><h2>{escape(title)}</h2><dl>'+''.join(
  f'<div><dt>{escape(label)}</dt><dd>{escape(text)}</dd></div>' for label,text in rows)+'</dl></div>'

PAGES = {
 'BRD': [
  ('BRD-01', 'Business needs from traffic to sale',
   '<div class="brd-intro"><span class="brd-eyebrow">Business requirement</span>'
   + p('Manage traffic to lead to sale, with continued follow-up for non-converted leads and existing customers.') + '</div>'
   + '<h2>Today → required improvement</h2>'
   + '<p class="brd-assumption">These current-process assumptions come from the regional BRD. Each market must confirm its actual process.</p>'
     '<div class="brd-comparison"><div class="brd-comparison-head"><b>Assumed current process</b><b>Required improvement</b></div>'
     '<article><div><b>Scattered lead records</b><p>Several sources, missing fields and duplicate information.</p></div><span aria-hidden="true">→</span><div><b>A reliable customer record</b><p>Identify the customer before choosing the next action.</p></div></article>'
     '<article><div><b>Uneven follow-up</b><p>Assignment and contact depend on the team or channel.</p></div><span aria-hidden="true">→</span><div><b>Clear responsibility</b><p>Show who acts next, by when and whether contact is permitted.</p></div></article>'
     '<article><div><b>Disconnected results</b><p>Lead sources, activities and sales outcomes are hard to connect.</p></div><span aria-hidden="true">→</span><div><b>Visible progress and outcomes</b><p>Explain what happened and what follow-up is still needed.</p></div></article></div>'
   + '<h2 id="BRD-02">Intended lead-management journey</h2>'
     '<ol class="brd-journey">'
     '<li><span>01</span><b>Attract and identify</b><p>Generate interest, capture an enquiry and resolve customer identity.</p></li>'
     '<li><span>02</span><b>Prioritise and act</b><p>Qualify, assign and contact the lead; support the advisor or direct journey.</p></li>'
     '<li><span>03</span><b>Record and continue</b><p>Track sales, nurture eligible leads and support existing customers.</p></li>'
     '</ol><div class="brd-feedback">Before build: assess current practice and agree the gaps. After rollout: MetLife reviews results and approves improvements.</div>'
   + '<aside class="brd-context"><b>Business needs guide the POC request</b>'
   + p('This BRD defines business outcomes, journeys, rules and decisions. The PRD specifies product capabilities and delivery scope. AIAE builds the POC from a validated business request.')
   + '</aside><p class="brd-source">Source: Agnisha Ghosh’s Asia Lead Management BRD v0.6. Each market must validate the process assumptions; POC requests are defined separately.</p>'),

  ('BRD-04', 'Lead-management stages',
   '<p class="lm-intro">Traffic becomes a lead, then a sale or a recorded non-sale outcome. Nurturing and post-sale activity continue the journey. Product commitments remain defined by the PRD.</p>'
   + stage_diagram
   + '<div class="lm-controls"><b>Rules across the journey</b><span>Identity &amp; permissions</span><span>Priority &amp; ownership</span><span>Human decisions</span><span>Local rules &amp; traceability</span></div>'
   + '<p class="brd-cross-reference lm-reference">Stage features: <a href="01_AIAE_Product_Requirements.html#PRD-stage-01">Product Requirements document</a>. Detailed business rules: <a href="AIAE_Coverage_and_Traceability.xlsx">traceability workbook</a>.</p>'),

  ('BRD-JOURNEYS', 'New and existing customer journeys',
   p('Both journeys cover identification, permitted engagement, human advice and a visible business outcome. Existing customers may enter later because identity or a relationship is already known; permitted use of their data still needs confirmation.')
   + business_cards([
    ('New customer / prospect', 'Start with interest or a submitted enquiry. Resolve identity, validate contact permission, qualify the need and assign an owner. Continue through advice, proposal and application to a sale or recorded non-sale outcome.'),
    ('Existing customer', 'Confirm the customer and relationship owner. Use only permitted policy, servicing and interaction context to understand a new need. Support relevant renewal, retention, up-sell or cross-sell, with authorised advice and a recorded outcome.')])
   + table(['Business moment','New-customer need','Existing-customer need'],[
    ('Entry and identity','Keep anonymous or uncertain identities unclassified until resolved.','Confirm the existing relationship and the correct entry stage.'),
    ('Ownership and contact','Assign the responsible agent or team; retain an agent-led source.','Confirm the servicing or sharing agent and prevent competing contact.'),
    ('Decision and outcome','Record proposal, sale, decline, withdrawal or ongoing follow-up.','Distinguish a new sale from renewal, servicing or no additional need.'),
    ('Continued relationship','Nurture, revive, hold or retire an eligible non-converted lead.','Provide post-sale follow-up and permitted future engagement.')])
   + business_record('Rules that apply to both journeys',[
    ('Distinct status','A dormant prospect is not a lapsed policyholder. Uncertain matches require human review.'),
    ('Customer control','Respect withdrawal, contact preferences and changes in purpose at every stage.'),
    ('Business evidence','Confirm the entry stage, owner, expected outcome and permitted follow-up for each selected case.')])
   + '<p class="brd-source">These are business needs. Detailed capabilities and POC delivery limits are defined in the PRD.</p>'),

  ('BRD-CHANNELS', 'Lead-entry channels and performance',
   p('Understand how each lead enters, what is known at entry and who owns the next action. Keep acquisition source separate from the channel used later to contact the customer.')
   + table(['Entry channel','Business information needed','Ownership and scope'],[
    ('Organic / owned digital','Source, enquiry, permitted identity and consent; connect interest to a lead.','Confirm the receiving market team or advisor.'),
    ('Paid campaigns','Campaign source, traffic and lead volumes, quality and outcomes.','Marketing confirms attribution and available cost information.'),
    ('Agent-led channel','Sharing agent, submitted customer details, permission and referral context.','Agent-led intake and routing are in scope; retain the agreed agent owner.'),
    ('Existing-customer app / portal','Confirmed identity, purpose and permitted relationship context.','Agree the entry stage and servicing or relationship owner.'),
    ('D2C / other market routes','Record whether they exist, their contribution and material differences.','Assess regional practice; D2C delivery remains out of scope for this POC.')])
   + '<h2>Compare performance across the complete journey</h2>'
   + business_cards([
    ('Traffic → lead', 'Measure enquiries or leads against eligible traffic for the same channel and period. Record abandonment and missing attribution where available.'),
    ('Lead → sale', 'Compare qualified leads, accepted handoffs and policy sales against the agreed lead cohort. Separate new and existing customers.'),
    ('Service and quality', 'Track response time, overdue handoffs, duplicate or invalid leads, consent completeness and permitted follow-up.'),
    ('Channel contribution', 'Compare channel mix and source-to-sale contribution. Use cost per lead or sale only where approved, comparable cost data is available.')])
   + '<aside class="brd-context"><b>Agree the measurement basis</b><p>MetLife confirms the definition, period, denominator, attribution rule, data owner and baseline for each measure. Missing data stays explicit. POC demonstrations use approved test data and mock interfaces; they do not prove live channel performance.</p></aside>'),

  ('BRD-REVIEWS', 'Human review and intervention points',
   p('The business must identify who can decide, when an action must wait and how an exception returns to the agreed journey. Required market controls apply even when routine POC review checkpoints are configurable.')
   + table(['Point in the journey','Accountable MetLife role','Business requirement'],[
    ('Before build','Business Owner and market process owners','Confirm the current-state evidence, priority gaps, scope and expected results.'),
    ('Capture and identity','Data Owner','Resolve ambiguous identity, duplicates or disputed ownership before using customer context.'),
    ('Qualification and allocation','Distribution / supervisor','Review uncertain priorities, unsuitable assignments and overdue handoffs; preserve the sharing agent where agreed.'),
    ('Contact and communications','Marketing / Compliance / Privacy','Confirm permitted purpose, channel and content. Stop affected contact on withdrawal or a missing approval.'),
    ('Needs and advice','Authorised advisor','Own customer advice and suitability; review recommendations before customer decisions.'),
    ('Proposal and policy outcome','Underwriting / authorised functions','Own underwriting, pricing and eligibility decisions; record the approved sale or non-sale outcome.'),
    ('Acceptance and later change','Named approver / Business Owner','Accept the POC evidence and decide separately on any later business improvement.')])
   + business_record('Required handling of intervention',[
    ('Hold and escalate','Give the pending decision an owner and response deadline. Do not treat no response as approval.'),
    ('Explain the decision','Record the reason, evidence, decision-maker, date and conditions for an override, rejection or approval.'),
    ('Resume or stop','Continue only after the required decision and permission checks; retain the outcome and next accountable owner.')])
   + '<p class="brd-source">MetLife names the people and uses its existing approval processes. This need does not add an enterprise approval-management product feature to AIAE.</p>'),

  ('BRD-ASSESSMENT', 'Market current-state assessment',
   p('Before choosing what to build, establish how the selected market manages leads today. Record actual practice separately from desired future practice; the regional BRD is a starting assumption, not a confirmed local baseline.')
   + business_cards([
    ('Process and customer routes', 'Confirm entry and exit points across all eleven stages, new versus existing customer variants, dormant and lapsed cases, and where work stops or repeats.'),
    ('Channels and ownership', 'Identify channels in use, the sharing or servicing agent, team handoffs, volumes where available and differences in the response model.'),
    ('Information and permissions', 'Identify information available at each stage, its owner, completeness, approved uses, consent records and material gaps. Do not assume data access from its existence.'),
    ('Human decisions and exceptions', 'Confirm who decides, what requires review, escalation and override practices, response expectations and required local controls.'),
    ('Performance and pain points', 'Collect agreed traffic-to-lead-to-sale measures and examples of delay, drop-off, duplication or poor follow-up. Label estimates and unknown baselines.'),
    ('Evidence and readiness', 'Use approved process documents, walkthroughs, blank forms, anonymised examples and aggregate measures. Confirm evidence dates, responsible owners and dependencies.')])
   + business_record('Current-state record required from the market',[
    ('Description','Market, stage, channel, customer type, actual activity, responsible role and business outcome.'),
    ('Evidence','Source, date and validating owner; distinguish documented practice, an interview statement and an assumption.'),
    ('Confirmation','Record confirmed, partly confirmed, different or not applicable / not done. Missing evidence remains not confirmed.'),
    ('Readiness','List unresolved decisions, unavailable information and responsible owners; agree what must be resolved before the affected POC work.')])
   + '<p class="brd-source">MetLife coordinates market participation and validates the record. AIAE analyses supplied material and requests clarification; it does not infer missing market facts.</p>'),

  ('BRD-REGIONAL', 'Regional MetLife comparison',
   p('Compare the market with the Asia baseline and confirmed practices from Japan, Korea, China, India and Bangladesh. Use common topics and definitions to identify material differences.')
   + table(['Comparison topic','Business difference to establish','Evidence to retain'],[
    ('Workflow and customers','Different stage sequence, entry point, customer variant or outcome.','Regional assumption, actual market process and validating owner.'),
    ('Channels and responsibility','Agent-led, digital or D2C practice; sharing-agent ownership and handoff rules.','Market response and an approved process example.'),
    ('Data and permitted contact','Different available information, consent, contact rules or approved uses.','Data owner and market control requirements.'),
    ('Human intervention','Different advice, review, approval or escalation points.','Responsible role, decision condition and evidence required.'),
    ('Statuses and performance','Different lead, sale, renewal or KPI definitions and measurement periods.','Definitions, baseline source and comparability limitations.')])
   + '<h2>Agree the treatment of each material difference</h2>'
   + business_cards([
    ('Common requirement', 'Confirmed practice fits the regional business need. Record the evidence and retain the shared definition.'),
    ('Local variation', 'The same outcome needs a different local business rule. Record the rule, reason and market owner.'),
    ('Material exception', 'The difference changes the regional need, decision gates, available data or measure. The Regional Business Owner agrees the treatment.'),
    ('Not ready / not confirmed', 'Evidence, access, ownership or a required decision is missing. Assign an action and retain the uncertainty.')])
   + '<aside class="brd-context"><b>A comparison is not a rollout commitment</b><p>MetLife validates market responses and decides regional treatment. Assessing a channel or practice does not include it in the POC; the PRD remains the delivery scope. Additional markets require a separate scope decision.</p></aside>'
   + '<p class="brd-source">Basis: Asia BRD v0.6 and Market Validation Approach / Request. Market owners must confirm regional assumptions.</p>'),

  ('BRD-03', 'How AIAE identifies gaps before build',
   p('AIAE compares the request with the full journey, market evidence, regional baseline and PRD scope. MetLife validates gaps, priorities, owners and expected results before POC build.')
   + '<ol class="brd-generation">'
     '<li><span>01 · Establish</span><b>Collect evidence</b><p>Read process descriptions, market responses and approved examples.</p></li>'
     '<li><span>02 · Compare</span><b>Identify gaps</b><p>Check missing, conflicting or unmet needs by stage and customer route.</p></li>'
     '<li><span>03 · Assess</span><b>Prioritise impact</b><p>Explain customer impact, business value, dependencies and uncertainty.</p></li>'
     '<li><span>04 · Agree</span><b>Validate the need</b><p>MetLife confirms the finding, owner, scope and expected result.</p></li>'
     '</ol>'
   + '<h2>Business questions the assessment must resolve</h2>'
   + business_cards([
    ('Journey gaps', 'Identify lost enquiries, unclear ownership, delayed contact or disconnected outcomes across new- and existing-customer journeys.'),
    ('Information and control gaps', 'Identify missing customer, permission, channel or outcome information, unclear human decisions and unsupported local rules.'),
    ('Regional differences', 'Identify validated differences in entry stage, ownership, controls or success measures.'),
    ('Delivery readiness', 'Confirm scope fit, approved data, tools and decisions. Record dependencies and a draft approach for affected work.')])
   + business_record('Initial gap register and build-entry decision',[
    ('Finding','Stage, market, customer and channel; expected business outcome versus evidenced current practice.'),
    ('Impact and priority','Customer or operational consequence, supporting evidence, uncertainty, priority and accountable owner.'),
    ('Agreed treatment','Proceed within scope, clarify, defer or request a scope change. Missing evidence is not proof that a capability is absent.'),
    ('Acceptance','Required result, example cases, reviewer and target date. The Business Owner validates priority findings before the affected work proceeds.')])
   + '<aside class="brd-context"><b>Illustrative business need</b><p>If validated evidence shows agent-referred leads lose their owner at handoff, require sharing-agent ownership and a traceable response. MetLife confirms the outcome; product and implementation details remain in the PRD and design documents.</p></aside>'),

  ('BRD-IMPROVEMENT', 'Initial gaps and later continuous improvement',
   p('Initial gap analysis decides what business problem a POC should address. Later continuous improvement uses observed business outcomes after MetLife rollout. They have different evidence, ownership and approval points.')
   + table(['Business distinction','Initial assessment · before build','Continuous improvement · later'],[
    ('Trigger','A business-team request or a selected market assessment.','An agreed business review after rollout, or a new issue raised by MetLife.'),
    ('Evidence','Current-state material, regional assumptions, validated differences and missing inputs.','Actual channel and customer outcomes, operational feedback and agreed performance baselines.'),
    ('Purpose','Identify unmet needs and agree scope, priorities, owners and expected POC results.','Identify whether a business rule, process or requirement should change.'),
    ('Output','An approved business need, initial gap register and acceptance examples.','An improvement proposal with evidence, intended benefit and impact.'),
    ('Decision owner','MetLife Business Owner and relevant market / control owners.','MetLife business and operational owners through their change process.'),
    ('Next step','Select a request for the PRD and POC design; resolve blocking inputs.','Approve a new business request, scope and validation before any implementation.')])
   + business_cards([
    ('What POC checking proves', 'Demonstrate the selected cases with test data, record pass / fail / not demonstrated and correct agreed defects. These checks do not establish live sales uplift or channel effectiveness.'),
    ('What later review requires', 'Compare equivalent periods and customer cohorts, identify data limitations and agree whether the evidence supports a change. MetLife owns production measurement and ongoing review.')])
   + '<aside class="brd-context"><b>Human approval remains required</b><p>A separate POC demonstration may simulate business-process improvement using approved Japan test data and human-reviewed changes. This does not prove live uplift. Platform self-improvement remains excluded: AIAE must not change its own behaviour, models, permissions or guardrails. MetLife owns later live improvement; initial delivery ends at POC handover.</p></aside>'),

  ('BRD-05', 'Handover and success measures',
   '<div class="brd-ownership">'
     '<article class="brd-aiae"><span class="brd-eyebrow">AIAE delivers</span><h2>Business evidence and POC</h2><ul><li>Agreed request, baseline and gap decisions</li><li>Demonstrated POC, repeatable cases and actual results</li><li>Limitations, draft approaches and next-step owners</li></ul></article>'
     '<article class="brd-metlife"><span class="brd-eyebrow">MetLife owns after handover</span><h2>All remaining delivery</h2><ul><li>Further development and live integrations</li><li>QA, UAT, all remaining testing and required approvals</li><li>Production deployment, maintenance and operations</li></ul></article>'
     '</div>'
   + '<h2>Three checks at POC handover</h2>'
     '<ol class="brd-acceptance">'
     '<li><span>01 · Business reviewer</span><h3>Does it meet the rules?</h3><p>Review expected and actual results for each agreed case. Record pass, fail or not demonstrated.</p></li>'
     '<li><span>02 · Receiving technical team</span><h3>Can we run it?</h3><p>Use the setup guide to run the POC and repeat the agreed demonstration.</p></li>'
     '<li><span>03 · Named MetLife approver</span><h3>Can we accept it?</h3><p>Review unresolved items, dependencies, owners and next steps against the acceptance criteria.</p></li>'
     '</ol>'
   + '<div class="brd-decision"><b>POC handover decision</b><div><span>Accept the identified version</span><span>Accept with recorded conditions</span><span>Return for correction and recheck</span></div></div>'
   + '<p class="brd-assumption">Before UAT, MetLife and AIAE agree POC success criteria, reviewers, expected results and the existing 58-case Japan UAT pack. Record approval before UAT starts; agreed findings return to AIAE for correction.</p>'
   + '<h2>Measure success at the right stage</h2>'
     '<div class="brd-measures"><article><span class="brd-eyebrow">At POC handover</span><h3>Demonstrated and repeatable</h3><p>Review all 58 Japan UAT cases; record passed, failed and untested totals, evidence and reasons for untested cases. Confirm before UAT whether time-to-build is compared with the Japan POC.</p></article>'
     '<article><span class="brd-eyebrow">After MetLife rollout</span><h3>Business improvement</h3><p>Compare traffic-to-lead-to-sale results by channel and customer type, response times and continued engagement against agreed baselines and targets.</p></article></div>'
   + '<p class="brd-source">See <a href="01_AIAE_Product_Requirements.html#PRD-SUCCESS">POC success criteria</a>: cleaned Japan requirements, comparable application, usable interface, sandbox deployment and unit/automated checks. Baselines, targets and agreement remain unrecorded. POC results do not prove live uplift; MetLife owns delivery after handover.</p>'),
 ],
 'PRD': PRODUCT_PAGES,
}

# Business measurement requirements retained from V0.1.
from blueprint_completion import VERSIONS, complete_pages, complete_toc
VERSION = VERSIONS['BRD']
PAGES['BRD'] = complete_pages(PAGES['BRD'], 'BRD')
TOC = complete_toc(TOC, 'BRD')

# Consolidated scope and ownership wording.
from document_consistency import VERSIONS as CURRENT_VERSIONS, apply_pages
VERSION = CURRENT_VERSIONS['BRD']
PAGES['BRD'] = apply_pages(PAGES['BRD'])
