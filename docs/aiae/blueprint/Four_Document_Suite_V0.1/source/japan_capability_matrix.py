"""Japan feature reference in the master's Technical Design; PRD scope unchanged."""
from blueprint_completion import body, p, table, note

GROUPS = [
    ('JAPAN-capabilities-1', 'Japan capabilities · 1 of 3', 'Intake, classification and understanding', [
        ('Source-record intake', 'Provides import paths for quote, consultation, seminar and engagement-history records, retaining the source context used by the workflow.'),
        ('Identity and signal context', 'Assembles lead, quote, consultation and engagement information into a shared context for downstream workflow steps.'),
        ('Seven journey routes', 'S1 young professional; S2 life event; S3 senior-labelled; S4 dormant revival; S5 active buyer; S6 face-to-face consultation; S7 web-to-call. Rules select the route from source, survey and customer context.'),
        ('Persona classification', 'Assigns scenario/persona information and a rule-derived confidence value. Uncertain classifications enter a human review queue.'),
        ('Japanese formality', 'Selects Japanese tone and formality for the journey, including polite, respectful and most-respectful keigo levels using the prototype’s age rules.'),
        ('Intent and memo interpretation', 'Interprets consultation notes and engagement context to support relevant follow-up and advisor handoff.'),
    ]),
    ('JAPAN-capabilities-2', 'Japan capabilities · 2 of 3', 'Content, human review and follow-up', [
        ('Content strategy and templates', 'Chooses journey-specific content, template, tone and next-message strategy using the lead context and configured scenario.'),
        ('Japanese message drafting', 'Prepares personalised Japanese email subjects and bodies, with generated drafts passed to content review before the send step.'),
        ('Human review queues', 'Five gates: G1 content review; G2 persona review; G3 revival campaign approval; G4 sales handoff review; G5 near-threshold score review. Workflow interrupts retain the pending decision.'),
        ('Consent and suppression checks', 'Rechecks suppression before contact and revival. In this prototype, opt_in=True means suppressed; the field must be mapped using an owner-confirmed consent definition.'),
        ('Cadence, quiet hours and contact caps', 'Uses scenario-specific intervals and message limits, a Japanese-time quiet window, an internal outbox and scheduled timers for held follow-up.'),
        ('Dormant-lead revival', 'Checks inactivity, suppression, cooldown and consultation status, assigns a revival segment and sends eligible cases through campaign review before follow-up.'),
    ]),
    ('JAPAN-capabilities-3', 'Japan capabilities · 3 of 3', 'Handoff, visibility and administration', [
        ('Engagement scoring and next action', 'Japan code calculates rule-based engagement scores and chooses nurture, edge review or handoff. This is reference behaviour only: the AIAE POC uses supplied test scores and excludes score calculation or updates.'),
        ('Advisor briefing and handoff', 'Builds an advisor summary with lead context, signals and talking points; routes handoff through human review and retains an internal handoff record.'),
        ('Internal delivery and engagement records', 'Records communications, simulated delivery, engagement events and held/sent outbox states. Internal timestamps do not establish delivery through an external provider.'),
        ('Lead and workflow views', 'Provides lead lists/details, activity history, review queues and agent/workflow status views, including event-stream updates.'),
        ('Dashboards and analytics', 'Displays journey and outcome summaries, engagement measures, review timing and agent activity from application records. These views do not establish measured live business uplift.'),
        ('User and scenario administration', 'Provides sign-in and user-management interfaces, scenario settings, workflow controls and template management. Their presence is not proof of enterprise identity integration or approved access policy.'),
    ]),
]

PAGES = []
for index, (page_id, title, subtitle, rows) in enumerate(GROUPS):
    intro = ('Feature inventory from the local lead_nurturing code, reviewed on 12 November 2026. '
             'It describes the Japan reference; it does not claim executed tests or AIAE delivery.') if index == 0 else subtitle + '.'
    content = p(intro) + table(['Japan feature', 'Reference capability'], rows)
    if index == 0:
        content += note('Reference boundary', 'Existing PRD delivery statuses and exclusions continue to apply. Source code and interface definitions are evidence of design, not business approval.')
    elif index == 1:
        content += p('Reference: scenario rules, workflow graph, content/writer nodes, review gates, send engine and dormancy logic.')
    else:
        content += p('Reference: scoring and handoff nodes, application APIs and frontend pages. Live integrations and production operation are not established by this inventory.')
    PAGES.append((page_id, title, body(content)))

SOURCE_PATHS = [
    'lead_nurturing/metlife_agents_backend/scripts/seed_database.py',
    'lead_nurturing/metlife_agents_backend/core/v1/services/agents/graph.py',
    'lead_nurturing/metlife_agents_backend/core/v1/services/agents/rules/scenario_rules.py',
    'lead_nurturing/metlife_agents_backend/core/v1/services/agents/rules/scoring_rules.py',
    *['lead_nurturing/metlife_agents_backend/core/v1/services/agents/nodes/' + name + '.py' for name in [
        'identity_unifier', 'persona_classifier', 'intent_analyser', 'content_strategist',
        'generative_writer', 'hitl_gates', 'send_engine', 'dormancy_agent', 'sales_handoff']],
    'lead_nurturing/metlife_agents_backend/core/v1/api/analytics/analytics_api.py',
    *['lead_nurturing/metlife-frontend/pages/' + name + '.jsx' for name in [
        'Leads', 'LeadDetail', 'Reviews', 'Activity', 'Agents', 'Analytics', 'Settings']],
]
