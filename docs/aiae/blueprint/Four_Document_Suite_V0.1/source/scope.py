"""Current POC exclusions, shared by the PRD and standalone scope document."""
from html import escape

EXCLUSIONS = [
 ('01', 'Production data and credentials', 'No production records, credentials, reads or writes.', 'No production customer, lead, policy or business records, credentials, reads or writes.', 'Use approved non-production or synthetic test data. Do not create synthetic data by copying real customer records.'),
 ('02', 'Live market connections', 'No live market integrations or tests against live systems.', 'No live CRM, LMS/AMS, sales, messaging, API, database or feed connections or tests against live systems.', 'Generate integration code from approved API contracts; test with mocks. Data models, ER diagrams, data flows and field mappings remain included.'),
 ('03', 'Production release and operations', 'No live customer messages, production deployment or market-system operations.', 'No live customer communication, production deployment or operation of market systems.', 'QA, UAT, further delivery, enterprise changes, release and operations after handover.'),
 ('04', 'Additional market requirements', 'Japan and India portability tests are included; further markets need agreed scope.', 'No unagreed market delivery or live rollout. Japan/India sandbox portability tests are included.', 'Agree local workflows, data, technology, compliance rules and expected results before testing. Further markets need separate scope.'),
 ('05', 'Existing applications and ownership', 'No takeover or maintenance of the original Japan POC or human-owned systems.', 'No direct import of unrelated applications; use approved APIs. No takeover or maintenance of Japan POC or external systems.', 'Use approved Japan POC fixtures for comparison and mock external API calls.'),
 ('06', 'Scoring and models', 'No score calculation or model work; API adapters are included.', 'No score calculation, updates, model training, tuning, recalibration or hosting.', 'Generate adapters for MetLife-provided scoring and propensity APIs; test mock responses and supplied scores. No live POC inference.'),
 ('07', 'Platform self-improvement', 'Platform self-improvement is excluded. Agents cannot change their own behaviour, services, models, permissions or guardrails, or deploy platform changes from feedback.', 'Platform self-improvement is excluded. Agents cannot change their own behaviour, services, models, permissions or guardrails, or deploy platform changes from feedback.', 'Included simulation uses Japan test data and human review to improve business processes. AIAE remains unchanged.'),
 ('08', 'Regional sharing or rollout', 'No cross-region sharing of records, memory, indexes, logs, telemetry or backups.', 'No cross-region sharing of customer or project records, memory, indexes, logs, telemetry or backups.', 'Each additional installation requires its own scope and activation approval.'),
]


# Product direction recorded in Tech Connect, 11 November 2026, sections 2 and 6.
# Business-owner agreement is not established by those minutes.
REMOVALS = [
 {'feature':'ARB workflow and approval', 'decision_maker':'Priscilla Huang', 'date':'11 November 2026',
  'reason':'Keep ARB workflow and approval tracking in MetLife processes outside AIAE; focus the POC on generating the lead-management package.',
  'business_agreement':'Not recorded — Agnisha’s agreement remains to be confirmed.',
  'impact':'AIAE provides review documents, but no ARB workflow or approval UI. MetLife must submit, track and complete ARB through its existing process.'},
 {'feature':'Approval and evidence management', 'decision_maker':'Priscilla Huang', 'date':'11 November 2026',
  'reason':'Governance and approval administration should remain outside AIAE. Keep only the POC reviews and handover outputs needed for delivery.',
  'business_agreement':'Not recorded — Agnisha’s agreement remains to be confirmed.',
  'impact':'No enterprise approval or audit-evidence module. MetLife retains formal decisions and evidence in its existing systems; POC checkpoints and handover files remain.'},
 {'feature':'Budget and time management', 'decision_maker':'Priscilla Huang', 'date':'11 November 2026',
  'reason':'Remove optional administrative functions from the six-week delivery focus; budget and time tracking belong in MetLife project processes.',
  'business_agreement':'Not recorded — Agnisha’s agreement remains to be confirmed.',
  'impact':'No AIAE budget, cost-approval or timesheet screens. MetLife manages budgets and time records through its project tools.'},
]
REMOVED_FEATURES = {row['feature'] for row in REMOVALS}

def exclusion_status(name):
 return 'Removed by product decision' if name in REMOVED_FEATURES else 'Out of scope'

def removal_register():
 body='<p class="prd-catalogue-note">Product direction: Priscilla Huang, Tech Connect, 11 November 2026 (§§2 and 6). These records do not imply business sign-off.</p><div class="prd-removal-register">'
 for row in REMOVALS:
  body+=f'<article data-removal-feature="{escape(row["feature"],quote=True)}"><h2>{escape(row["feature"])}</h2><dl>'
  for label,key in [('Decision by','decision_maker'),('Decision date','date'),('Why removed','reason'),('Business-owner agreement','business_agreement'),('Impact','impact')]:
   body+=f'<div><dt>{label}</dt><dd>{escape(row[key])}</dd></div>'
  body+='</dl></article>'
 return body+'</div><p class="prd-small">Before closing a removal, record the business owner’s response and any conditions. Other exclusions remain Out of scope unless a separate removal decision is documented.</p>'

def prd_scope():
 body='<p class="prd-catalogue-note">These limits apply to every POC. <a href="#PRD-business-scope">The next page explains the excluded business features.</a></p>'
 body+='<div class="scope-strip"><b>Approved test data</b><span>→</span><b>Mock market interfaces</b><span>→</span><b>POC handover</b></div><div class="scope-compact">'
 for num,title,short,detail,alternative in EXCLUSIONS:
  alternative_label={'01':'Use instead','02':'Use instead','03':'MetLife owns','04':'Separate agreement','05':'Reference only','06':'Permitted input','07':'Separate demonstration','08':'Separate approval'}[num]
  body+=f'<article><span>{num}</span><div><h3>{escape(title)}</h3><p>{escape(detail)}</p><p class="scope-alternative"><b>{alternative_label}:</b> {escape(alternative)}</p></div></article>'
 body+='</div><p class="scope-platform"><a href="#PRD-platform-scope">Platform exclusions: architecture generation, SSO, CAF setup, ARB and process tools →</a></p>'
 body+='<p class="prd-small">AIAE may prepare and check infrastructure templates. Authorised MetLife pipelines apply enterprise changes; agents use only approved development-runtime permissions.</p>'
 return body

BUSINESS_EXCLUSIONS = [
 (1, 'Campaign publishing and activation', 'AIAE will not publish or launch campaigns on search, social, display or organic channels. Campaign planning, content drafting and review are included.'),
 (1, 'Campaign controls', 'AIAE will not operate campaign targeting, bids, budgets or publishing schedules. Designing target audiences is included.'),
 (1, 'Traffic routing', 'AIAE will not direct visitors to content, landing pages or acquisition journeys.'),
 (1, 'Campaign optimisation', 'AIAE will not optimise audiences, creative, channel mix or media spend from campaign performance.'),
 (2, 'Chatbots and conversational AI', 'AIAE does not create chatbots or conversational AI solutions in this scope, including conversational lead capture for web or app journeys.'),
 (3, 'D2C lead intake', 'AIAE will not take in leads from direct-to-consumer channels. Agent-led intake is in scope using approved test data and mock interfaces.'),
 (5, 'D2C routing', 'AIAE will not route leads into D2C journeys. Agent-led routing, including return to the sharing agent, is in scope using mock interfaces.'),
 (7, 'Advisor coaching and role-play', 'AIAE will not create coaching simulations or role-play tools. Advisor briefs and talking points remain separate capabilities.'),
 (8, 'Win and loss analysis', 'AIAE will not analyse sales win/loss reasons or connect to live sales systems. Mock outcome recording is allowed for POC checks and must not change scores.'),
]

def business_scope():
 body='<p class="prd-catalogue-note">These business features are excluded from the current POC. Dynamic forms and agent-led channels are in scope; chatbots and conversational AI are out of scope.</p>'
 body+='<div class="scope-business-grid">'
 for stage,name,explanation in BUSINESS_EXCLUSIONS:
  body+=f'<article data-scope-feature="{escape(name,quote=True)}" data-delivery-status="Out of scope"><span>Stage {stage} · Out of scope</span><h3>{escape(name)}</h3><p>{escape(explanation)}</p></article>'
 body+='</div><p class="scope-platform">Adding an excluded feature requires a separate scope decision. The delivery boundaries on the previous page still apply.</p>'
 return body


PLATFORM_EXCLUSIONS = [
 ('System architecture generation',
  'Automated solution or enterprise architecture design.',
  'POC component notes, ER diagrams, data flows and field mappings.',
  'Solution and enterprise architecture design, review and approval.'),
 ('SSO integration',
  'Connection to MetLife SSO / Microsoft Entra in this POC build.',
  'POC setup and handover documentation.',
  'Pilot SSO integration, application registration and access approvals. Validate sign-in and roles before pilot use.'),
 ('CAF and enterprise environment setup',
  'Provisioning or operating enterprise environments, networks and pipelines.',
  'Draft templates and setup guidance where needed.',
  'CAF setup and authorised infrastructure changes through its deployment pipelines.'),
 ('ARB workflow and approval',
  'An Architecture Review Board (ARB) workflow inside AIAE, or automated architecture approval.',
  'POC component and setup documentation for review.',
  'ARB submission, review and approval. Mandatory reviews still apply.'),
 ('Approval and evidence management',
  'An enterprise approval or audit-evidence management module.',
  'POC review settings, check results and handover files.',
  'Required reviews, decisions and audit evidence in its existing systems.'),
 ('Budget and time management',
  'Project budgeting, cost approval and timesheet features.',
  'The agreed POC scope and handover documents.',
  'Budgets, schedules and time records through its project tools.'),
]

def platform_scope():
 body='<p class="prd-catalogue-note">These capabilities are excluded from current delivery. Recorded product removals are identified separately; MetLife still completes the required setup and approvals.</p>'
 body+='<div class="scope-strip"><b>AIAE POC build</b><span>→</span><b>MetLife setup and review</b><span>→</span><b>Pilot readiness</b></div>'
 body+='<div class="scope-business-grid scope-platform-grid">'
 for title,excluded,aiae,metlife in PLATFORM_EXCLUSIONS:
  body+=f'<article data-platform-exclusion="{escape(title,quote=True)}" data-delivery-status="{exclusion_status(title)}"><span class="prd-exclusion-status">{exclusion_status(title)}</span><h3>{escape(title)}</h3><p><b>Excluded:</b> {escape(excluded)}</p><div class="scope-alternative"><p><b>AIAE delivers:</b> {escape(aiae)}</p><p><b>MetLife handles:</b> {escape(metlife)}</p></div></article>'
 body+='</div><p class="scope-platform"><a href="#PRD-removals">Removal decisions and business agreement →</a> Platform self-improvement remains excluded; see <a href="#PRD-scope">delivery boundary 07</a>. The separate Japan test-data demonstration improves business processes only. MetLife owns QA, UAT and delivery after POC handover.</p>'
 return body
