"""Planned product features from the BRD and the supplied 6 November comparison."""
from html import escape
from content import p, table, cards

# Stage labels distinguish earlier Japan POC validation plans from additions in Agnisha's BRD.
GROUPS = [
 ('PRD-01', 'AIAE platform features', [
  ('Project workspace', 'Planned', 'Keep project access, regional data, documents and version history in one place.', 'Blueprint PF-01–03, PF-20'),
  ('Business understanding', 'Planned', 'Read the BRD, clarify missing information and confirm the business requirements.', 'Blueprint PF-04–05; BRD §§1–6'),
  ('Requirements and journeys', 'Planned', 'Define requirements, user journeys, owners, business rules and expected results.', 'Blueprint PF-06; BRD §§4–9'),
  ('Data and solution design', 'Planned', 'Review data sources, field mappings, screens and application structure; confirm the MetLife-approved stack and available tools.', 'Blueprint PF-07–08; BRD §10'),
  ('Application generation', 'Planned', 'Build POCs within MetLife’s lead-management boundaries using available approved tools. For missing tools, draft the approach, dependencies and next steps.', 'Blueprint PF-09–11'),
  ('Testing and progress', 'Planned', 'Track, reconnect or cancel work; recover tasks, test POC behavior and measure quality, time, effort and cost.', 'Blueprint PF-12–13, PF-21'),
  ('Approvals and evidence', 'Planned', 'Keep approvals, change history and test evidence; use approved data, models and tools.', 'Blueprint PF-17, PF-19, PF-22; BRD §9 and cross-stage controls'),
  ('Handover and improvement', 'Planned', 'Hand over POC code, guides, test results, limitations, improvement recommendations and draft approaches for tool gaps.', 'Blueprint PF-14–16, PF-18, PF-23–24'),
 ]),
 ('PRD-02', 'Campaign features', [
  ('Audience segmentation and targeting', 'New', 'Define target audiences using approved customer, market and channel information.', 'Comparison 1a'),
  ('Campaign planning and briefs', 'New', 'Create campaign plans with clear objectives, audiences, products and expected responses.', 'Comparison 1b'),
  ('Campaign content creation', 'New', 'Draft on-brand content using approved product facts and claims.', 'Comparison 2a'),
  ('Campaign compliance and privacy review', 'New', 'Review content and targeting against approval, consent and privacy rules.', 'Comparison 2b–2c'),
  ('Campaign publishing and activation', 'New', 'Publish approved campaigns across search, social, display and organic channels.', 'Comparison 2d'),
  ('Campaign controls', 'New', 'Manage targeting, bids, budgets and schedules within agreed limits.', 'Comparison 2e'),
  ('Traffic routing', 'New', 'Send visitors to relevant content, landing pages or acquisition journeys.', 'Comparison 2f'),
  ('Campaign optimisation', 'New', 'Improve audiences, content, channels and spending using campaign results and agreed limits.', 'Comparison 2g'),
 ]),
 ('PRD-03', 'Lead capture and permission', [
  ('Conversational and dynamic capture', 'New', 'Capture enquiries through chat and adaptive forms, reducing incomplete submissions.', 'Comparison 3a'),
  ('Intent detection', 'Planned', 'Detect intent from digital behaviour before and after a lead is created.', 'Comparison 3b'),
  ('Organic, paid and app lead intake', 'Planned', 'Receive organic, paid and MetLife app leads with their acquisition source.', 'Comparison 4a'),
  ('Agent-led and D2C lead intake', 'New', 'Capture agent-led and direct-to-consumer leads, retaining agent and channel details.', 'Comparison 4b'),
  ('Lead data validation', 'New', 'Check required fields and data quality; hold or return invalid records.', 'Comparison 4c gap'),
  ('Duplicate handling and identity', 'Planned', 'Merge confirmed duplicates, enrich permitted data and hold uncertain matches for review.', 'Comparison 4c–4d existing-scope portion'),
  ('New or existing customer flag', 'New', 'Identify new prospects and existing customers; keep unresolved identities separate.', 'Comparison 4d gap'),
  ('Consent capture and history', 'New', 'Record permission, its source, changes and withdrawal.', 'Comparison 5a gap'),
  ('Consent checks and preferences', 'Planned', 'Check permission before each send; apply channel preferences, quiet hours and frequency limits.', 'Comparison 5a–5b'),
 ]),
 ('PRD-04', 'Scoring and routing', [
  ('Lead segmentation and personas', 'Planned', 'Classify leads using approved profile and behaviour data, showing confidence to reviewers.', 'Comparison 6a'),
  ('Lead scoring and next action', 'Planned', 'Score leads from the first intent signal; update scores and next actions as signals change.', 'Comparison 6b'),
  ('Priority tiers and lead status', 'New', 'Apply business-defined priority tiers and lead-status rules.', 'Comparison 6c gap'),
  ('Human review of uncertain decisions', 'New', 'Escalate uncertain persona or score decisions, including leads near handoff thresholds.', 'Comparison 6d'),
  ('Dynamic journey routing', 'Planned', 'Move leads between nurture, hold, suppress, revive and advisor handoff.', 'Comparison 7a'),
  ('D2C and agent-led routing', 'New', 'Route eligible leads to a direct-to-consumer journey or the appropriate sharing agent.', 'Comparison 7a–7b excluded portions'),
  ('Advisor matching', 'New', 'Match leads to advisors by location, language, capacity and skills.', 'Comparison 7b'),
  ('Response deadlines and escalation', 'New', 'Track assignment and response deadlines; escalate overdue actions.', 'Comparison 7c'),
  ('Agent-link and channel attribution', 'Planned', 'Credit each lead to the correct source, agent link and channel.', 'BRD §7 cross-stage capability'),
 ]),
 ('PRD-05', 'Engagement and advisor support', [
  ('Personalised messages', 'Planned', 'Draft relevant messages from permitted context, with review where required.', 'Comparison 8a'),
  ('Offer and incentive selection', 'Planned', 'Recommend approved offers or incentives using intent and agreed rules.', 'Comparison 8b'),
  ('Channel and send-time choice', 'Planned', 'Choose contact channels and times within permission, preference and frequency rules.', 'Comparison 8c'),
  ('Speed to first contact', 'New', 'Measure time to first contact and flag delays against agreed targets.', 'Comparison 8d'),
  ('Advisor briefing', 'Planned', 'Summarise lead context, previous contact, signals and the reason for handoff.', 'Comparison 9a'),
  ('Advisor next action and talking points', 'Planned', 'Suggest next steps and talking points; the advisor makes the customer decision.', 'Comparison 9b'),
  ('Advisor coaching and role-play', 'New', 'Provide practice conversations and feedback for advisor preparation.', 'Comparison 9c'),
 ]),
 ('PRD-06', 'Conversion and nurturing', [
  ('Conversion tracking', 'Planned', 'Record application and sales outcomes; feed permitted results into journeys and scoring.', 'Comparison 10a'),
  ('Win and loss analysis', 'New', 'Analyse conversion and non-conversion reasons from sales outcomes.', 'Comparison 10a excluded portion'),
  ('Stalled application follow-up', 'New', 'Detect stalled applications using application, identity-check and underwriting status; suggest follow-up.', 'Comparison 10b'),
  ('Non-converted lead nurturing', 'Planned', 'Nurture, recycle, revive or retire leads using permission, engagement and non-conversion reasons.', 'BRD §7 stage 9; comparison 11a partial'),
  ('Existing-customer journeys', 'Planned', 'Support retention, renewal, referral, up-sell and cross-sell under agreed purpose and permission rules.', 'BRD §§6–7 stage 10'),
  ('Policy and servicing context', 'New', 'Use permitted policy and servicing data for customer journeys and scoring.', 'Comparison 6b gap; BRD §7 stage 10'),
  ('Source-to-sale reporting', 'Planned', 'Report source-to-sale conversion, contact speed, nurture results and customer growth.', 'BRD §7 stage 11; §11'),
  ('Journey orchestration and learning', 'Planned', 'Coordinate journey stages and propose rule improvements from results for human review.', 'BRD §7 cross-stage and stage 11'),
 ]),
]


# MetLife stage names follow the regional BRD. Each feature appears once.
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
 (11, 'Learning', GROUPS[5][2][6:7]),
 (None, 'Across stages', [GROUPS[3][2][8], GROUPS[5][2][7]]),
]
LAYOUT = [
 ('PRD-02', 'MetLife stage 1: Traffic generation', STAGES[:1]),
 ('PRD-03', 'MetLife stages 2–3: Lead capture', STAGES[1:3]),
 ('PRD-04', 'MetLife stages 4–5: Lead allocation', STAGES[3:5]),
 ('PRD-05', 'MetLife stages 6–7: Customer engagement', STAGES[5:7]),
 ('PRD-06', 'MetLife stages 8–11: Conversion and nurture', STAGES[7:]),
]
FEATURE_STAGE={row[0]:'AIAE platform' for row in GROUPS[0][2]}
FEATURE_PAGE={row[0]:'PRD-01' for row in GROUPS[0][2]}
for page,heading,stages in LAYOUT:
 for number,name,rows in stages:
  for row in rows:
   FEATURE_STAGE[row[0]]=f'{number}. {name}' if number else name
   FEATURE_PAGE[row[0]]=page

def row_html(row):
 name,label,description,reference=row
 return f'<tr data-feature="{escape(name,quote=True)}"><td>{escape(name)}</td><td><span class="feature-label {label.lower()}">{label}</span></td><td>{escape(description)}</td></tr>'

summary=p('MetLife’s business requirements define what AIAE needs to create and demonstrate. AIAE will create proof-of-concept (POC) applications only within MetLife’s lead-management functional boundaries, using MetLife-approved technology.')
summary+=table(['Purpose','Summary'],[
 ('Business outcome','Support a consistent lead journey, clear ownership, permitted contact and measurable outcomes.'),
 ('AIAE’s role','Build and test POCs when the required approved tools are available. Otherwise, provide a draft approach for the affected work, covering gaps, dependencies and next steps.'),
 ('MetLife’s business requirements','Define features across the eleven business stages from traffic generation to learning, including shared capabilities.'),
 ('After handover','MetLife’s team owns further development, production readiness, live integrations, deployment, maintenance and operations.'),
])
summary+=p('For MetLife’s stages:')
summary+=cards([
 ('Planned','Features already planned for validation through the Japan POC.'),
 ('New','Additional features introduced in Agnisha’s BRD.'),
])
summary+=p('These labels describe requirement origin, not build status.')
PAGES=[('PRD-summary','Executive summary',summary)]
platform='<table class="suite-table"><thead><tr><th>AIAE feature</th><th>Type</th><th>Description</th></tr></thead><tbody>'+''.join(row_html(row) for row in GROUPS[0][2])+'</tbody></table>'
PAGES.append(('PRD-01','AIAE platform features',platform))
TOC_ENTRIES=[('PRD-summary','Executive summary'),('PRD-01','AIAE platform features')]
for page,heading,stages in LAYOUT:
 body='<table class="suite-table stage-features"><thead><tr><th>POC feature AIAE will create</th><th>Type</th><th>Description</th></tr></thead>'
 for number,name,rows in stages:
  anchor=f'PRD-stage-{number:02}' if number else 'PRD-cross-stage'
  label=f'Stage {number} · {name}' if number else name
  attr=f' data-metlife-stage="{number}"' if number else ''
  body+=(f'<tbody id="{anchor}"{attr}>' if len(stages)==1 else f'<tbody><tr class="stage-heading" id="{anchor}"{attr}><th colspan="3" scope="rowgroup">{label}</th></tr>')
  body+=''.join(row_html(row) for row in rows)+'</tbody>'
  TOC_ENTRIES.append((anchor,f'MetLife {label}' if number else name))
 body+='</table>'
 PAGES.append((page,heading,body))
