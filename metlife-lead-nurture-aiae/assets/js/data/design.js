/* AIAE Lead Nurturing — data/design.js. Owner: package B4.
 * Design stage content (architecture graphs for 5 views, decisions, coverage, questions) for the Japan hero library
 * ('jp-newsletter') and the India library ('in-common'), plus the design stage slice, checkpoint hooks and jobs.
 * Data file: registration helpers only, no DOM. Prototype screens/versions live in data/prototype-screens.js. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;

  /* ------------------------------------------------------------------ Japan hero library */
  var JP_PARTS = {
    ingest: { title: 'Sign-up ingest', sub: 'Reads 3 Oracle tables', icon: 'upload', layer: 'app', reqs: ['REQ-01'],
      what: 'Collects newsletter, quote, consultation and seminar sign-ups from the three Oracle tables every 15 minutes.',
      data: ['T_YEC_QUOTE_MST', 'T_CONSULT_REQ', 'T_SEMINAR_CONSULT_REQ'], controls: ['Sample data only in the sandbox'], questions: [] },
    identity: { title: 'Identity match', sub: 'Match by email', icon: 'users', layer: 'app', reqs: ['REQ-01'],
      what: 'Finds the same person across the three tables by email and keeps one lead with every source recorded.',
      data: ['Lead', 'MAIL_ID', 'EMAIL_ADDRESS'], controls: ['Requests without email are kept for advisor follow-up'], questions: ['Should phone number be a second match key when email is empty?'] },
    consent: { title: 'Opt-in gate', sub: 'OPT_IN must be 1', icon: 'shield-check', layer: 'app', reqs: ['REQ-02'],
      what: 'Blocks every email unless the lead has opted in. A missing or withdrawn opt-in stops all email at once.',
      data: ['Consent', 'OPT_IN'], controls: ['Checked before every send', 'Withdrawal stops the journey immediately'], questions: ['Where is consent recorded for consultation requests (T_CONSULT_REQ has no opt-in field)?'] },
    router: { title: 'Journey router', sub: '4 journeys from ANS3–ANS5 and age', icon: 'route', layer: 'app', reqs: ['REQ-03'],
      what: 'Routes each lead into one of four journeys using survey answers ANS3, ANS4, ANS5 and the age band from POWN_DOB.',
      data: ['Journey assignment', 'ANS3', 'ANS4', 'ANS5', 'POWN_DOB'], controls: ['Missing answers go to the default subscriber journey'], questions: [] },
    cadence: { title: 'Cadence scheduler', sub: 'Quiet hours 21:00–08:00 JST', icon: 'clock', layer: 'app', reqs: ['REQ-04', 'REQ-07'],
      what: 'Schedules nurture emails, holds anything due in quiet hours until 08:00 JST, caps follow-ups at 3 and slows dormant leads to one email a month.',
      data: ['Email event', 'Journey assignment'], controls: ['Quiet hours 21:00–08:00 JST (proposed)', 'At most 3 follow-ups, first after 1 day', 'Dormant after 180 days: monthly revival email'], questions: ['Confirm quiet hours with Compliance.'] },
    priority: { title: 'Priority rules', sub: 'Priority score (rule-based)', icon: 'target', layer: 'app', reqs: ['REQ-05'],
      what: 'Adds points for email opens, clicks and consultation-page visits. Every score change lists the events that caused it.',
      data: ['Priority score', 'Email event'], controls: ['Rule-based and explainable', 'Web visits need a lead ID link (gap)'], questions: [] },
    handoff: { title: 'Salesforce handoff', sub: 'Priority 80+ or consultation request', icon: 'hand-off', layer: 'app', reqs: ['REQ-06'],
      what: 'Sends ready leads to the Salesforce advisor queue with an 8-field summary within 5 minutes.',
      data: ['Advisor handoff', 'QUOTE_NO', 'Survey answers', 'Consultation notes'], controls: ['Threshold 80', 'All 8 summary fields required'], questions: ['Which Salesforce sandbox queue receives handoffs?'] },
    decisionlog: { title: 'Decision log', sub: 'Rule + version per decision', icon: 'history', layer: 'data', reqs: ['REQ-08'],
      what: 'Records every send, hold and handoff decision with the rule and version that made it.',
      data: ['Decision record'], controls: ['Append-only', 'Kept in the Japan instance'], questions: ['Retention period (confirm with Compliance).'] },
    advisorapp: { title: 'Advisor web app', sub: 'Lead queue and profile', icon: 'desktop', layer: 'touch', reqs: ['REQ-05', 'REQ-06'],
      what: 'Lets advisors sign in with MetLife SSO, see the lead queue by priority score and read why a lead is ready.',
      data: ['Lead', 'Priority score', 'Advisor handoff'], controls: ['MetLife SSO', 'Contact details shown to assigned advisors only'], questions: [] },
    dashboard: { title: 'Campaign dashboard', sub: 'Funnel for campaign managers', icon: 'chart-bar', layer: 'touch', reqs: ['REQ-08'],
      what: 'Shows the funnel from capture to advisor handoff, with no personal data on screen.',
      data: ['Aggregated counts only'], controls: ['Masked in reports'], questions: [] },
    signupform: { title: 'Sign-up form', sub: 'Newsletter & quote, Japanese', icon: 'smartphone', layer: 'touch', reqs: ['REQ-01', 'REQ-02'],
      what: 'The customer-facing newsletter and quote form with explicit email opt-in wording.',
      data: ['Lead', 'Consent'], controls: ['Opt-in box unticked by default'], questions: [] },
    leaddb: { title: 'Lead store', sub: 'Lead, consent, journey', icon: 'database', layer: 'data', reqs: ['REQ-01', 'REQ-03'],
      what: 'Holds leads, consent records and journey assignments for the Japan POC.',
      data: ['Lead', 'Consent', 'Journey assignment', 'Priority score'], controls: ['Personal data', 'Data stays in the Japan instance'], questions: [] },
    /* connections */
    oracle: { title: 'Oracle lead tables', sub: '3 tables · nightly + 15 min', icon: 'server', layer: 'ext', reqs: ['REQ-01'],
      what: 'T_YEC_QUOTE_MST, T_CONSULT_REQ and T_SEMINAR_CONSULT_REQ are read, never written.', data: ['T_YEC_QUOTE_MST', 'T_CONSULT_REQ', 'T_SEMINAR_CONSULT_REQ'], controls: ['Read-only'], questions: [] },
    campaign: { title: 'Adobe Campaign', sub: 'Email send + events', icon: 'mail', layer: 'ext', reqs: ['REQ-02', 'REQ-04'],
      what: 'Sends nurture emails and returns delivery, open, click, bounce and unsubscribe events.', data: ['MESSAGE_ID', 'OPEN_TIME', 'CLICK_URL', 'UNSUBSCRIBE'], controls: ['Test workspace in the POC'], questions: ['Adobe Campaign test workspace access.'] },
    analytics: { title: 'Adobe Analytics', sub: 'Web visits · not linked yet', icon: 'chart-line', layer: 'ext', reqs: ['REQ-05'], gap: true,
      what: 'Consultation-page visits feed the priority score once sessions are linked to a lead ID.', data: ['SESSION_ID', 'PAGE', 'EVENT_TIME'], controls: ['Gap: not linked to lead ID'], questions: ['How will web sessions be linked to a lead ID?'] },
    salesforce: { title: 'Salesforce', sub: 'Advisor queue', icon: 'hand-off', layer: 'ext', reqs: ['REQ-06'],
      what: 'Receives ready leads in the advisor queue. Nothing is read back in Version 1.', data: ['Advisor handoff'], controls: ['Sandbox queue in the POC'], questions: [] },
    codes: { title: 'Campaign code master', sub: '1,325 BANNER_CODE mappings', icon: 'table', layer: 'ext', reqs: ['REQ-03'],
      what: 'Maps BANNER_CODE to the form URL so each lead keeps its campaign.', data: ['BANNER_CODE'], controls: ['Reference data'], questions: [] },
    /* environments */
    'env-sandbox': { title: 'Test sandbox', sub: '500 sample leads', icon: 'flask', layer: 'env', reqs: ['REQ-08'],
      what: 'Where AIAE builds and tests. Emails are simulated and Salesforce is read-only.', data: ['Sample data only'], controls: ['Only the system team has access'], questions: [] },
    'env-uat': { title: 'User testing', sub: 'Test app · sample data', icon: 'users', layer: 'env', reqs: ['REQ-08'],
      what: 'Business and technical testers try the system with sample data.', data: ['Sample data only'], controls: ['Testers sign off before hand over'], questions: [] },
    'env-poc': { title: 'Japan POC environment', sub: 'Sample traffic only', icon: 'rocket', layer: 'env', reqs: ['REQ-08'],
      what: 'The Japan POC environment, connected to the Adobe Campaign test workspace and a Salesforce sandbox queue.', data: ['Sample traffic'], controls: ['Never contacts live customers'], questions: [] }
  };
  var JP_DESIGN = {
    region: 'Japan POC · Japan instance',
    regionShort: 'Japan instance',
    agents: { architecture: 'Architecture agent', prototype: 'Prototype agent' },
    inputs: { market: 'Japan · POC', channels: ['Email · Adobe Campaign'], future: ['LINE', 'SMS'], entities: 7, sources: 7, screens: 9 },
    requirements: [
      { id: 'REQ-01', title: 'Capture and de-duplicate sign-ups' },
      { id: 'REQ-02', title: 'Email only people who opted in' },
      { id: 'REQ-03', title: 'Route each lead to the right journey' },
      { id: 'REQ-04', title: 'Respect quiet hours and follow-up limits' },
      { id: 'REQ-05', title: 'Rule-based priority score' },
      { id: 'REQ-06', title: 'Hand off ready leads to advisors' },
      { id: 'REQ-07', title: 'Slow down dormant leads' },
      { id: 'REQ-08', title: 'Record decisions and match the deployed Japan POC' }
    ],
    parts: JP_PARTS,
    journey: { capture: ['ingest', 'identity'], consent: ['consent'], routing: ['router'], nurture: ['cadence'], priority: ['priority'], handoff: ['handoff', 'advisorapp'] },
    journeyData: { capture: 'leaddb', routing: 'codes', nurture: 'campaign', priority: 'analytics', handoff: 'salesforce', consent: 'decisionlog' },
    stageControls: { capture: 'De-duplicate by email', consent: 'OPT_IN = 1', routing: '4 journeys', nurture: 'Quiet hours · max 3', priority: 'Explainable score', handoff: '80+ or request' },
    stageReqs: { capture: ['REQ-01'], consent: ['REQ-02'], routing: ['REQ-03'], nurture: ['REQ-04', 'REQ-07'], priority: ['REQ-05'], handoff: ['REQ-06'] },
    layers: [
      { id: 'touch', label: 'Customer and advisor screens', parts: ['signupform', 'advisorapp', 'dashboard'] },
      { id: 'app', label: 'Lead nurturing application', parts: ['ingest', 'identity', 'consent', 'router', 'cadence', 'priority', 'handoff'] },
      { id: 'data', label: 'Data', parts: ['leaddb', 'decisionlog'] },
      { id: 'ext', label: 'Connected MetLife systems', parts: ['oracle', 'campaign', 'analytics', 'salesforce', 'codes'] }
    ],
    connections: [
      { id: 'oracle', label: 'Batch read · every 15 min' },
      { id: 'campaign', label: 'Send + email events' },
      { id: 'analytics', label: 'Web visits (gap)' },
      { id: 'salesforce', label: 'REST · handoff' },
      { id: 'codes', label: 'Reference lookup' }
    ],
    privacy: {
      inside: [
        { id: 'leaddb', badge: 'Personal data' },
        { id: 'consent', badge: 'Consent record' },
        { id: 'decisionlog', badge: 'Decision record' },
        { id: 'advisorapp', badge: 'Contact data' }
      ],
      outside: [{ id: 'dashboard', label: 'Aggregated, no personal data' }],
      notes: [
        'Japanese privacy rules apply (confirm with Compliance).',
        'Data stays in the Japan instance.',
        'Retention period (confirm with Compliance).',
        'Contact details are masked in reports.',
        'Only the assigned advisor sees contact details.'
      ]
    },
    environments: [
      { id: 'env-sandbox', gate: 'Code review · PR Reviewer' },
      { id: 'env-uat', gate: 'Test release · Business Owner + Technical UAT' },
      { id: 'env-poc', gate: 'Hand over · Deployment Owner' }
    ],
    decisions: [
      { title: 'Email only in Version 1', body: 'Adobe Campaign sends every message. LINE and SMS are shown as Future.' },
      { title: 'Opt-in checked before every send', body: 'The opt-in gate sits in front of the scheduler, so no path can skip it (REQ-02).' },
      { title: 'Rule-based priority score', body: 'Opens, clicks and consultation-page visits add points; each change is explained (REQ-05).' },
      { title: 'Hand off at 80 or on request', body: 'Ready leads reach the Salesforce queue with an 8-field summary (REQ-06).' },
      { title: 'Everything stays in the Japan instance', body: 'Lead data, consent and the decision log stay in Japan; dashboards show counts only.' }
    ],
    whatToCheck: [
      'Is Salesforce the right place for ready leads, and is the 8-field summary complete?',
      'Is email the only channel for Version 1 (LINE and SMS later)?',
      'Is the opt-in checked before every email, including follow-ups?',
      'Who owns the advisor handoff queue in Salesforce?'
    ],
    tabs: [
      { key: 'journey', label: 'Lead journey', purpose: 'How one lead moves from sign-up to advisor handoff, and the part that handles each step.' },
      { key: 'parts', label: 'System parts', purpose: 'The parts of the lead nurturing system, grouped from screens down to connected MetLife systems.' },
      { key: 'connections', label: 'Connections', purpose: 'The MetLife systems this system reads from or sends to, and how.' },
      { key: 'privacy', label: 'Data & privacy', purpose: 'Where personal data lives and what leaves the Japan instance (only counts).' },
      { key: 'environments', label: 'Where it runs', purpose: 'From the test sandbox to user testing to the Japan POC environment, with the approval at each step.' }
    ],
    coverage: [
      { req: 'REQ-01', part: 'identity', screen: 'signup' },
      { req: 'REQ-02', part: 'consent', screen: 'preferences' },
      { req: 'REQ-03', part: 'router', screen: 'lead-profile' },
      { req: 'REQ-04', part: 'cadence', screen: 'nurture-timeline' },
      { req: 'REQ-05', part: 'priority', screen: 'lead-queue' },
      { req: 'REQ-06', part: 'handoff', screen: 'handoff' },
      { req: 'REQ-07', part: 'cadence', screen: 'nurture-timeline' },
      { req: 'REQ-08', part: 'decisionlog', screen: 'campaign-dashboard' }
    ],
    openQuestions: [
      { text: 'Confirm quiet hours 21:00–08:00 JST with Compliance.', owner: 'p-emi', kind: 'risk' },
      { text: 'Adobe Analytics visits are not linked to a lead ID yet, so the score uses email events only.', owner: 'p-kenji', kind: 'gap' },
      { text: 'Consent source for consultation requests (T_CONSULT_REQ has no opt-in field).', owner: 'p-kenji', kind: 'question' }
    ],
    comments: [
      { id: 'cm-1', target: 'Prototype v1 · Lead queue', author: 'p-yuki', text: 'Advisors will want the queue sorted by priority score, not by date.', resolved: true, resolution: 'Done in v2' },
      { id: 'cm-2', target: 'Prototype v1 · Sign-up', author: 'u-aiko', text: 'The consent wording should say clearly that we will send emails.', resolved: true, resolution: 'Done in v2' },
      { id: 'cm-3', target: 'Architecture · Opt-in gate', author: 'p-yuki', text: 'Show that withdrawal stops follow-ups already scheduled.', resolved: true, resolution: 'Added to the opt-in gate controls' }
    ]
  };

  /* ------------------------------------------------------------------ India library */
  var IN_PARTS = {
    ingest: { title: 'Lead capture', sub: 'Web and campaign forms', icon: 'upload', layer: 'app', reqs: ['REQ-01'],
      what: 'Receives leads from web and campaign forms and normalises phone numbers to phone_e164.', data: ['lead_id', 'phone_e164', 'email'], controls: ['Sample data only in the sandbox'], questions: [] },
    identity: { title: 'Duplicate check', sub: 'phone_e164 or email', icon: 'users', layer: 'app', reqs: ['REQ-01'],
      what: 'Keeps one lead per person, matching on phone_e164 or email.', data: ['Lead'], controls: ['Both sources recorded'], questions: [] },
    consent: { title: 'Consent + do-not-contact', sub: 'Per channel', icon: 'shield-check', layer: 'app', reqs: ['REQ-02'],
      what: 'Checks consent per channel (email, SMS, WhatsApp) and the do-not-contact list before every message.', data: ['Consent', 'consent_active', 'channel_pref'], controls: ['Checked before every send', 'Opt-out stops that channel at once'], questions: ['Confirm the do-not-contact source with Compliance.'] },
    router: { title: 'Journey segmenter', sub: '4 journeys', icon: 'route', layer: 'app', reqs: ['REQ-03'],
      what: 'Places each lead in young professional, life event, senior or dormant revival.', data: ['Journey assignment', 'survey_life_event'], controls: ['One journey per lead'], questions: [] },
    cadence: { title: 'Contact scheduler', sub: '09:00–21:00 IST window', icon: 'clock', layer: 'app', reqs: ['REQ-04', 'REQ-06'],
      what: 'Sends inside the 09:00–21:00 IST window (proposed), at most 3 follow-ups, in the lead\'s preferred language.', data: ['Message event'], controls: ['Contact window 09:00–21:00 IST (proposed)', 'At most 3 follow-ups', 'English or Hindi templates'], questions: ['Confirm the contact window with Compliance.'] },
    priority: { title: 'Priority rules', sub: 'Priority score (rule-based)', icon: 'target', layer: 'app', reqs: ['REQ-05'],
      what: 'Scores replies, clicks and form completions. Every change is explained.', data: ['Priority score'], controls: ['Rule-based and explainable'], questions: [] },
    handoff: { title: 'Sales handoff', sub: 'Score 80+', icon: 'hand-off', layer: 'app', reqs: ['REQ-05'],
      what: 'Sends ready leads to the sales destination in Salesforce with a summary.', data: ['Advisor handoff'], controls: ['Threshold 80'], questions: ['Which Salesforce queue receives pilot leads?'] },
    decisionlog: { title: 'Decision log', sub: 'Rule + version', icon: 'history', layer: 'data', reqs: ['REQ-02'],
      what: 'Records every send, hold and handoff decision with its rule and version.', data: ['Decision record'], controls: ['Kept in the India instance'], questions: [] },
    advisorapp: { title: 'Sales web app', sub: 'Lead queue and profile', icon: 'desktop', layer: 'touch', reqs: ['REQ-05'],
      what: 'Sales staff sign in with MetLife SSO and see leads by priority score.', data: ['Lead', 'Priority score'], controls: ['MetLife SSO'], questions: [] },
    dashboard: { title: 'Campaign dashboard', sub: 'Funnel by journey', icon: 'chart-bar', layer: 'touch', reqs: ['REQ-03'],
      what: 'Funnel from capture to handoff with counts only.', data: ['Aggregated counts only'], controls: ['Masked in reports'], questions: [] },
    signupform: { title: 'Lead form', sub: 'English and Hindi', icon: 'smartphone', layer: 'touch', reqs: ['REQ-01', 'REQ-06'],
      what: 'Customer form with a consent choice per channel.', data: ['Lead', 'Consent'], controls: ['Per-channel consent, unticked by default'], questions: [] },
    leaddb: { title: 'Lead store', sub: 'Lead, consent, journey', icon: 'database', layer: 'data', reqs: ['REQ-01'],
      what: 'Holds leads, consent per channel and journey assignments.', data: ['Lead', 'Consent'], controls: ['Personal data', 'Data stays in the India instance'], questions: [] },
    forms: { title: 'Web / campaign lead forms', sub: 'Lead source', icon: 'globe', layer: 'ext', reqs: ['REQ-01'], what: 'Where leads come from.', data: ['lead_id', 'source'], controls: ['Read-only'], questions: [] },
    campaign: { title: 'Adobe Campaign', sub: 'Email', icon: 'mail', layer: 'ext', reqs: ['REQ-04'], what: 'Sends email and returns events.', data: ['Message event'], controls: ['Test workspace in the pilot'], questions: [] },
    messaging: { title: 'SMS / WhatsApp provider', sub: 'Template messages only', icon: 'sms', layer: 'ext', reqs: ['REQ-02', 'REQ-06'], what: 'Sends approved SMS and WhatsApp template messages.', data: ['Message event'], controls: ['WhatsApp template messages only'], questions: ['Confirm the provider in discovery.'] },
    salesforce: { title: 'Salesforce', sub: 'Sales destination', icon: 'hand-off', layer: 'ext', reqs: ['REQ-05'], what: 'Receives ready leads.', data: ['Advisor handoff'], controls: ['Sandbox in the pilot'], questions: [] },
    consentstore: { title: 'Consent & contact preferences', sub: 'Per-channel consent', icon: 'shield', layer: 'ext', reqs: ['REQ-02'], what: 'Source of consent and do-not-contact flags.', data: ['consent_active', 'consent_timestamp'], controls: ['Read before every send'], questions: [] },
    'env-sandbox': { title: 'Test sandbox', sub: 'Sample leads', icon: 'flask', layer: 'env', reqs: ['REQ-02'], what: 'Build and test with sample data.', data: ['Sample data only'], controls: ['Messages simulated'], questions: [] },
    'env-uat': { title: 'User testing', sub: 'Test app · sample data', icon: 'users', layer: 'env', reqs: ['REQ-02'], what: 'Testers try the system with sample data.', data: ['Sample data only'], controls: ['Sign-off required'], questions: [] },
    'env-poc': { title: 'India pilot', sub: 'Gated by pilot decision', icon: 'rocket', layer: 'env', reqs: ['REQ-05'], what: 'The pilot environment in the India instance.', data: ['Pilot leads'], controls: ['Released only after the pilot decision'], questions: [] }
  };
  var IN_DESIGN = {
    region: 'India pilot · India instance',
    regionShort: 'India instance',
    inputs: { market: 'India · Pilot', channels: ['Email · Adobe Campaign', 'SMS', 'WhatsApp templates'], future: [], entities: 6, sources: 5, screens: 9 },
    requirements: [
      { id: 'REQ-01', title: 'Capture and de-duplicate leads (phone_e164 or email)' },
      { id: 'REQ-02', title: 'Respect per-channel consent, opt-out and do-not-contact' },
      { id: 'REQ-03', title: 'Segment by journey' },
      { id: 'REQ-04', title: 'Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups' },
      { id: 'REQ-05', title: 'Priority handoff to sales at a score of 80' },
      { id: 'REQ-06', title: 'Messages in the lead\'s preferred language (English or Hindi)' }
    ],
    parts: IN_PARTS,
    journey: { capture: ['ingest'], dedupe: ['identity'], consent: ['consent'], segment: ['router'], nurture: ['cadence'], priority: ['priority'], handoff: ['handoff', 'advisorapp'], match: ['identity'], complete: ['identity'], feedback: ['decisionlog'] },
    journeyData: { capture: 'forms', consent: 'consentstore', nurture: 'messaging', handoff: 'salesforce', segment: 'leaddb' },
    stageControls: { capture: 'Normalise phone', dedupe: 'phone or email', consent: 'Per channel + DNC', segment: '4 journeys', nurture: '09:00–21:00 IST', priority: 'Explainable score', handoff: 'Score 80+' },
    stageReqs: { capture: ['REQ-01'], dedupe: ['REQ-01'], consent: ['REQ-02'], segment: ['REQ-03'], nurture: ['REQ-04', 'REQ-06'], priority: ['REQ-05'], handoff: ['REQ-05'] },
    layers: [
      { id: 'touch', label: 'Customer and sales screens', parts: ['signupform', 'advisorapp', 'dashboard'] },
      { id: 'app', label: 'Lead nurturing application', parts: ['ingest', 'identity', 'consent', 'router', 'cadence', 'priority', 'handoff'] },
      { id: 'data', label: 'Data', parts: ['leaddb', 'decisionlog'] },
      { id: 'ext', label: 'Connected MetLife systems', parts: ['forms', 'consentstore', 'campaign', 'messaging', 'salesforce'] }
    ],
    connections: [
      { id: 'forms', label: 'Events · new lead' },
      { id: 'consentstore', label: 'Read before send' },
      { id: 'campaign', label: 'Email + events' },
      { id: 'messaging', label: 'SMS / WhatsApp templates' },
      { id: 'salesforce', label: 'REST · handoff' }
    ],
    privacy: {
      inside: [{ id: 'leaddb', badge: 'Personal data' }, { id: 'consent', badge: 'Consent record' }, { id: 'decisionlog', badge: 'Decision record' }, { id: 'advisorapp', badge: 'Contact data' }],
      outside: [{ id: 'dashboard', label: 'Aggregated, no personal data' }],
      notes: ['India data protection rules apply (confirm with Compliance).', 'Data stays in the India instance.', 'Retention period (confirm with Compliance).', 'Contact details are masked in reports.', 'Only assigned sales staff see contact details.']
    },
    environments: [
      { id: 'env-sandbox', gate: 'Code review · PR Reviewer' },
      { id: 'env-uat', gate: 'Test release · Business Owner + Technical UAT' },
      { id: 'env-poc', gate: 'Go live (pilot) · Deployment Owner' }
    ],
    decisions: [
      { title: 'Three channels, consent per channel', body: 'Email, SMS and WhatsApp template messages, each with its own consent.' },
      { title: 'Do-not-contact checked before every send', body: 'The consent check sits in front of the scheduler (REQ-02).' },
      { title: 'English or Hindi', body: 'Templates follow the lead\'s preferred language (REQ-06).' },
      { title: 'Hand off at 80', body: 'Ready leads reach the sales destination in Salesforce (REQ-05).' },
      { title: 'Everything stays in the India instance', body: 'Dashboards show counts only.' }
    ],
    whatToCheck: ['Are the three channels right for this pilot?', 'Is consent checked per channel before every message?', 'Is the 09:00–21:00 IST window confirmed?', 'Who owns the sales handoff queue?'],
    tabs: [
      { key: 'journey', label: 'Lead journey', purpose: 'How one lead moves from capture to sales handoff, and the part that handles each step.' },
      { key: 'parts', label: 'System parts', purpose: 'The parts of the lead nurturing system, from screens down to connected MetLife systems.' },
      { key: 'connections', label: 'Connections', purpose: 'The MetLife systems this system reads from or sends to, and how.' },
      { key: 'privacy', label: 'Data & privacy', purpose: 'Where personal data lives and what leaves the India instance (only counts).' },
      { key: 'environments', label: 'Where it runs', purpose: 'From the test sandbox to user testing to the India pilot, with the approval at each step.' }
    ],
    coverage: [
      { req: 'REQ-01', part: 'identity', screen: 'signup' },
      { req: 'REQ-02', part: 'consent', screen: 'preferences' },
      { req: 'REQ-03', part: 'router', screen: 'lead-profile' },
      { req: 'REQ-04', part: 'cadence', screen: 'nurture-timeline' },
      { req: 'REQ-05', part: 'handoff', screen: 'handoff' },
      { req: 'REQ-06', part: 'cadence', screen: 'preferences' }
    ],
    openQuestions: [
      { text: 'Confirm the 09:00–21:00 IST contact window with Compliance.', owner: 'p-sanjay', kind: 'risk' },
      { text: 'Confirm the SMS / WhatsApp provider.', owner: 'p-arjun', kind: 'question' }
    ],
    comments: [
      { id: 'cm-1', target: 'Prototype v1 · Lead queue', author: 'p-neha', text: 'Sort the queue by priority score.', resolved: true, resolution: 'Done in v2' },
      { id: 'cm-2', target: 'Prototype v1 · Preferences', author: 'p-priya', text: 'Make the WhatsApp consent wording clearer.', resolved: true, resolution: 'Done in v2' }
    ]
  };
  JP_DESIGN.agents = IN_DESIGN.agents = { architecture: 'Architecture agent', prototype: 'Prototype agent' };
  AIAE.defineContent('jp-newsletter', 'design', JP_DESIGN);
  AIAE.defineContent('in-common', 'design', IN_DESIGN);

  /* ------------------------------------------------------------------ helpers shared with the page (AIAE.design) */
  function protoContent(c) { return c.prototype || {}; }
  function versionList(sys) { return (sys.design && sys.design.versions) || []; }
  function latestVersion(sys) { var l = versionList(sys); return l.length ? l[l.length - 1].v : 0; }
  function featuresFor(sys, v) {
    var out = [];
    versionList(sys).forEach(function (x) { if (x.v <= v) (x.features || []).forEach(function (f) { if (out.indexOf(f) === -1) out.push(f); }); });
    return out;
  }
  function protoHref(sys, v) { return 'prototype.html?sys=' + encodeURIComponent(sys.id) + '&v=' + v; }
  function addVersion(sys, c, def, t) {
    sys.design = sys.design || {};
    sys.design.versions = sys.design.versions || [];
    var found = sys.design.versions.filter(function (x) { return x.v === def.v; })[0];
    if (!found) { found = U.clone(def); found.createdAt = t; sys.design.versions.push(found); }
    sys.design.versions.sort(function (a, b) { return a.v - b.v; });
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-prototype-v' + def.v, kind: 'prototype', title: 'HTML prototype v' + def.v, stage: 'design', version: def.v,
      status: 'draft', href: protoHref(sys, def.v), builtFrom: def.v === 1 ? ['art-architecture', 'requirements', 'art-database-design'] : ['art-prototype-v' + (def.v - 1)], at: t
    });
    sys.design.selectedVersion = def.v;
    sys.design.reviewVersion = def.v;
    return found;
  }
  function addArchitecture(sys, t) {
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-architecture', kind: 'architecture', title: 'Architecture diagram', stage: 'design', version: 1, status: 'draft',
      href: 'design.html?sys=' + encodeURIComponent(sys.id) + '&view=architecture', builtFrom: ['requirements', 'art-data-mapping', 'art-database-design'], at: t
    });
  }
  function msg(role, text, at, extra) { return Object.assign({ id: U.uid('m'), role: role, text: text, at: at }, extra || {}); }
  function syncMilestones(sys, c) {
    var L = AIAE.lifecycle;
    var arch = !!L.artifact(sys, 'art-architecture');
    var proto = versionList(sys).length > 0;
    L.setMilestone(sys, 'design', 'architectureReady', arch ? 1 : 0);
    L.setMilestone(sys, 'design', 'prototypeReady', proto ? 1 : 0);
    var comments = (sys.design && sys.design.comments) || [];
    var open = comments.filter(function (x) { return !x.resolved; }).length;
    L.setMilestone(sys, 'design', 'commentsResolved', !arch ? 0 : (comments.length ? (comments.length - open) / comments.length : 1));
    var gaps = (c.coverage || []).filter(function (r) { return !r.part || !r.screen; }).length;
    L.setMilestone(sys, 'design', 'coverage', arch && proto && !gaps ? 1 : 0);
  }
  /* Maps a free-text change request to a prototype feature. */
  function classify(text) {
    var t = String(text || '').toLowerCase();
    if (/thank|ありがとう|お礼/.test(t)) return 'thanksMessage';
    if (/consent|opt-in|shorter|同意/.test(t)) return 'shortConsent';
    if (/score|priority|queue/.test(t)) return 'scoreDetail';
    return 'custom';
  }
  AIAE.design = {
    versions: versionList, latest: latestVersion, features: featuresFor, protoHref: protoHref, classify: classify,
    syncMilestones: syncMilestones, addVersion: addVersion
  };

  /* ------------------------------------------------------------------ stage slice */
  AIAE.defineStageInit('design', function (sys, c) {
    return { versions: [], selectedVersion: null, reviewVersion: null, approvedVersion: null, comments: [], pending: null, redoCount: 0 };
  });

  /* ------------------------------------------------------------------ checkpoint hooks */
  AIAE.onCheckpoint('design.ready', function (sys, c) {
    sys.design = sys.design || {};
    syncMilestones(sys, c);
  });
  AIAE.onCheckpoint('design.running', function (sys, c) {
    sys.design = sys.design || {};
  });
  AIAE.onCheckpoint('design.done', function (sys, c, market, t) {
    var P = protoContent(c);
    var L = AIAE.lifecycle;
    addArchitecture(sys, t - 40 * 60e3);
    var seeds = P.versions || [];
    if (seeds[0]) addVersion(sys, c, seeds[0], t - 38 * 60e3);
    sys.design.comments = U.clone(c.comments || []);
    if (seeds[1]) {
      var sesId = 'ses-proto-v2';
      var ses = L.startSession(sys, { id: sesId, title: 'Prototype changes → v2', stage: 'design', view: 'prototype', at: t - 25 * 60e3 });
      var req = seeds[1].request || 'Sort the advisor queue by priority score and make the consent wording clearer.';
      sys.threads = sys.threads || {};
      sys.threads['design-prototype'] = [
        msg('user', req, t - 25 * 60e3),
        msg('assistant', (P.planText || 'I\'ll change 2 screens:') + '\n' + (seeds[1].changes || []).map(function (ch) { return '- ' + ch.screenLabel + ': ' + ch.note; }).join('\n') + '\n\nThe other screens stay as they are in v1.', t - 24 * 60e3),
        msg('event', 'Created prototype v2 · ' + U.plural((seeds[1].changes || []).length, 'screen') + ' changed', t - 21 * 60e3, { icon: 'sparkles' }),
        msg('assistant', 'Prototype v2 is ready. Open it in a new tab to try it, or compare it with v1.', t - 21 * 60e3, { card: { type: 'proto-version', ref: '2' } })
      ];
      addVersion(sys, c, Object.assign({}, seeds[1], { sessionId: sesId }), t - 21 * 60e3);
      L.updateSession(sys, sesId, { messageCount: 4 });
      ses.endedAt = t - 21 * 60e3;
      ses.outcome = 'Created prototype v2';
      if (ses.artifactIds.indexOf('art-prototype-v2') === -1) ses.artifactIds.push('art-prototype-v2');
    }
    syncMilestones(sys, c);
  });
  AIAE.onCheckpoint('design.approved', function (sys, c, market, t) {
    var v = (sys.design && (sys.design.reviewVersion || latestVersion(sys))) || 2;
    sys.design.approvedVersion = v;
    (sys.artifacts || []).forEach(function (a) {
      if (a.kind === 'prototype') { if (a.version === v) { a.status = 'approved'; } else if (a.status === 'approved') { a.status = 'draft'; a.approvedBy = null; } }
    });
  });

  /* ------------------------------------------------------------------ jobs */
  AIAE.defineJob('design.architecture', {
    agent: 'architecture', title: 'Drafting the architecture',
    steps: function (sys, c) {
      var n = (c.requirements || []).length;
      var m = sys.market === 'IN' ? 'consent and contact-window' : 'opt-in and quiet-hour';
      return [
        { id: 'read', label: 'Reading ' + n + ' approved requirements', ms: 1100, detail: 'Requirements, data mapping and database design' },
        { id: 'parts', label: 'Choosing system parts', ms: 1300, detail: 'No AIAE platform parts in the product design' },
        { id: 'flow', label: 'Mapping the lead flow', ms: 1400, detail: (sys.flow || []).map(function (f) { return f.label; }).join(' → ') },
        { id: 'controls', label: 'Applying ' + m + ' controls', ms: 1200, detail: 'Checked before every send' },
        { id: 'draw', label: 'Drawing the diagram', ms: 1000, detail: '5 views' }
      ];
    },
    complete: function (sys, c) { addArchitecture(sys, Date.now()); syncMilestones(sys, c); }
  });
  AIAE.defineJob('design.prototype', {
    agent: 'prototype', title: 'Building the clickable prototype',
    steps: function (sys, c) {
      var lang = sys.market === 'IN' ? 'English and Hindi' : 'Japanese and English';
      return [
        { id: 'read', label: 'Reading the approved design inputs', ms: 900, detail: 'Requirements and lead flow' },
        { id: 'screens', label: 'Generating 9 screens', ms: 1800, detail: 'Customer · Advisor · Manager' },
        { id: 'consent', label: 'Wiring the consent step', ms: 1300, detail: 'Nothing is sent without consent' },
        { id: 'copy', label: 'Writing ' + lang + ' copy', ms: 1400, detail: 'Sample names, sample data' },
        { id: 'publish', label: 'Publishing prototype v1', ms: 700, detail: 'Opens in a new tab' }
      ];
    },
    complete: function (sys, c) {
      var seeds = protoContent(c).versions || [];
      if (seeds[0]) addVersion(sys, c, seeds[0], Date.now());
      syncMilestones(sys, c);
    }
  });
  AIAE.defineJob('design.prototype-revise', {
    agent: 'prototype', title: 'Making your prototype change',
    steps: function (sys, c) {
      var p = (sys.design && sys.design.pending) || {};
      var next = latestVersion(sys) + 1;
      return [
        { id: 'read', label: 'Reading your request', ms: 800, detail: p.text || '' },
        { id: 'screens', label: 'Updating ' + U.plural((p.screens || []).length || 1, 'screen'), ms: 1500, detail: (p.screenLabels || []).join(' · ') },
        { id: 'copy', label: sys.market === 'IN' ? 'Writing English and Hindi copy' : 'Writing Japanese and English copy', ms: 1100, detail: '' },
        { id: 'check', label: 'Checking against the approved requirements', ms: 900, detail: 'Consent and contact rules unchanged' },
        { id: 'publish', label: 'Publishing prototype v' + next, ms: 600, detail: '' }
      ];
    },
    complete: function (sys, c) {
      var p = sys.design && sys.design.pending;
      if (!p) return;
      var t = Date.now();
      var v = latestVersion(sys) + 1;
      var def = { v: v, title: p.title, summary: p.title, features: [p.feature], request: p.text, sessionId: p.sessionId,
        changes: p.screens.map(function (s, i) { return { screen: s, screenLabel: p.screenLabels[i], note: p.notes[i], before: p.before[i], after: p.after[i] }; }), custom: p.feature === 'custom' ? p.text : null };
      addVersion(sys, c, def, t);
      sys.threads = sys.threads || {};
      var th = sys.threads['design-prototype'] = sys.threads['design-prototype'] || [];
      th.push(msg('event', 'Created prototype v' + v + ' · ' + U.plural(def.changes.length, 'screen') + ' changed', t, { icon: 'sparkles' }));
      th.push(msg('assistant', 'Prototype v' + v + ' is ready. The change is marked "Changed in v' + v + '" on the screen.', t, { card: { type: 'proto-version', ref: String(v) } }));
      AIAE.lifecycle.endSession(sys, p.sessionId, 'Created prototype v' + v, ['art-prototype-v' + v]);
      AIAE.lifecycle.updateSession(sys, p.sessionId, { messageCount: 4 });
      sys.design.pending = null;
      syncMilestones(sys, c);
    }
  });
  AIAE.defineJob('design.revise', {
    agent: 'architecture', title: 'Revising the design',
    steps: function () {
      return [
        { id: 'read', label: 'Reading the requested changes', ms: 900 },
        { id: 'apply', label: 'Updating the architecture and prototype', ms: 1500 },
        { id: 'check', label: 'Re-checking requirement coverage', ms: 900 }
      ];
    },
    complete: function (sys, c) {
      (sys.design.comments || []).forEach(function (x) { if (x.include && !x.resolved) { x.resolved = true; x.resolution = 'Addressed in the revised design'; } });
      syncMilestones(sys, c);
    }
  });
})();
