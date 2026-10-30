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
      { id: 'env-sandbox', gate: 'PR and CI checks · automatic' },
      { id: 'env-uat', gate: 'Final test evidence · Business Owner + Technical UAT' },
      { id: 'env-poc', gate: 'Handover and acceptance · Deployment Owner + Business Owner' }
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

  var CLOUD_AND_AI_PARTS = {
    'az-appgw': { title: 'Azure Application Gateway', sub: 'WAF v2 · SSL termination · DDoS protection', icon: 'shield-check', cloud: 'azure', layer: 'edge', reqs: ['REQ-01'],
      what: 'Layer 7 load balancer with Web Application Firewall (WAF v2), SSL offloading, and automated threat protection.',
      data: ['HTTPS traffic', 'Client IP', 'Request headers'], controls: ['TLS 1.3 enforced', 'DDoS Network Protection enabled', 'WAF Prevention mode'], questions: [] },
    'az-entra': { title: 'Microsoft Entra ID (SSO)', sub: 'Enterprise SSO · MFA · RBAC', icon: 'lock', cloud: 'azure', layer: 'edge', reqs: ['REQ-05'],
      what: 'Enterprise identity provider managing MetLife advisor and manager authentication via SAML/OIDC with conditional access and role-based permissions.',
      data: ['User identity', 'Roles', 'Session tokens'], controls: ['MFA required', 'Single Sign-On (SSO)', 'Conditional access policies'], questions: [] },
    'az-keyvault': { title: 'Azure Key Vault (HSM)', sub: 'Cryptographic keys & connection secrets', icon: 'key', cloud: 'azure', layer: 'edge', reqs: ['REQ-02'],
      what: 'FIPS 140-2 Level 2 Hardware Security Module (HSM) storing database credentials, external API tokens, and customer-managed encryption keys (CMEK).',
      data: ['Secrets', 'Certificates', 'Encryption keys'], controls: ['Private endpoint only', 'Automated key rotation (90 days)', 'Audit logging to Log Analytics'], questions: [] },
    'az-dns': { title: 'Azure Private DNS', sub: 'Private link resolution · Zero public IP', icon: 'globe', cloud: 'azure', layer: 'edge', reqs: ['REQ-01'],
      what: 'Resolves internal service endpoints within the Central India VNet without exposing any database or messaging IP to the public internet.',
      data: ['Internal DNS records', 'Private Link IPs'], controls: ['VNet-linked only', 'No public resolution'], questions: [] },
    'az-aca': { title: 'Azure Container Apps', sub: 'Ingest API & Journey microservices', icon: 'server', cloud: 'azure', layer: 'compute', reqs: ['REQ-01', 'REQ-02'],
      what: 'Serverless container platform hosting the Lead Nurturing core APIs, ingestion endpoints, and business logic with auto-scaling from 1 to 10 replicas.',
      data: ['Lead payload', 'Consent flags', 'Survey data'], controls: ['Managed identity authentication', 'Internal ingress only via App Gateway', 'Runs in Central India'], questions: [] },
    'az-func': { title: 'Azure Functions', sub: 'Cadence scheduler & timer triggers', icon: 'clock', cloud: 'azure', layer: 'compute', reqs: ['REQ-04', 'REQ-06'],
      what: 'Serverless event-driven execution for scheduled cadence dispatches, quiet hours queue flush (09:00 IST), and webhook callbacks.',
      data: ['Cadence events', 'Message queue items'], controls: ['09:00–21:00 IST window enforcement', 'Isolated in private subnet', 'Retry with exponential backoff'], questions: [] },
    'az-servicebus': { title: 'Azure Service Bus', sub: 'Async messaging queues & pub/sub', icon: 'workflow', cloud: 'azure', layer: 'compute', reqs: ['REQ-04'],
      what: 'Enterprise message broker with FIFO queues and dead-letter handling ensuring at-least-once delivery for email, SMS, and WhatsApp dispatch jobs.',
      data: ['Message dispatch jobs', 'Delivery receipts'], controls: ['Encrypted with CMEK', 'Dead-letter queue for failed deliveries', 'Private Link enabled'], questions: [] },
    'az-sql': { title: 'Azure SQL Database', sub: 'Encrypted Lead, Consent & Journey DB', icon: 'database', cloud: 'azure', layer: 'data', reqs: ['REQ-01', 'REQ-02'],
      what: 'Primary relational database storing normalized leads, immutable consent history, and journey state. Resident exclusively in Azure Central India (Pune).',
      data: ['lead_id', 'phone_e164', 'email', 'consent_active', 'journey_id'], controls: ['Transparent Data Encryption (TDE)', 'Dynamic Data Masking for phone/email', 'India data residency (DPDP Act)'], questions: [] },
    'az-blob': { title: 'Azure Blob Storage', sub: 'Encrypted document context & audit store', icon: 'box', cloud: 'azure', layer: 'data', reqs: ['REQ-08'],
      what: 'Immutable object storage for uploaded requirements, data dictionary specs, campaign brochures, and monthly compliance audit archives.',
      data: ['Uploaded PDFs', 'BRD specifications', 'System snapshots'], controls: ['Immutable WORM policy', '256-bit AES encryption at rest', 'Private endpoints only'], questions: [] },
    'az-cosmos': { title: 'Azure Cosmos DB', sub: 'Session state & interaction events', icon: 'database', cloud: 'azure', layer: 'data', reqs: ['REQ-08'],
      what: 'High-performance document database holding multi-channel customer session state, touchpoint payloads, and real-time interaction ledgers.',
      data: ['Session tokens', 'Touchpoint event JSON', 'State flags'], controls: ['Private Link connected', 'Central India region', 'Encryption at rest'], questions: [] },
    'az-redis': { title: 'Azure Cache (Redis)', sub: 'Deduplication locks & rate limits', icon: 'database', cloud: 'azure', layer: 'data', reqs: ['REQ-01'],
      what: 'In-memory Redis cache for sub-millisecond duplicate lead detection, rate limiting, and ephemeral session tracking.',
      data: ['phone_e164 hash', 'Idempotency keys'], controls: ['TLS in transit', 'No PII stored in plaintext', 'Auto-eviction TTL 24h'], questions: [] },
    'az-monitor': { title: 'Azure Monitor & APM', sub: 'Distributed tracing · APM · SLA alerts', icon: 'monitor', cloud: 'azure', layer: 'ops', reqs: ['REQ-08'],
      what: 'Application performance monitoring (APM), real-time error tracking, API latency metrics, and SLA breach alert dispatching to operations.',
      data: ['HTTP metrics', 'Exception logs', 'Latency percentiles'], controls: ['No PII in monitoring strings', 'Alert rules for 99.9% uptime SLA'], questions: [] },
    'az-loganalytics': { title: 'Azure Log Analytics', sub: 'Immutable audit workspace & decision logs', icon: 'history', cloud: 'azure', layer: 'ops', reqs: ['REQ-08'],
      what: 'Centralized workspace holding append-only audit records of every lead send, hold, and advisor handoff decision for 7-year regulatory retention.',
      data: ['Decision records', 'Audit events', 'Access logs'], controls: ['Append-only immutable tables', '7-year retention policy for MetLife Compliance'], questions: [] },
    'ext-sf': { title: 'Salesforce CRM', sub: 'Sales destination queue (Score 80+)', icon: 'hand-off', layer: 'ext', reqs: ['REQ-05'],
      what: 'MetLife sales cloud environment receiving prioritized leads with full 8-field customer dossiers and consultation notes within 5 minutes.',
      data: ['Advisor handoff payload', 'Lead score', 'Survey answers'], controls: ['Mutual TLS (mTLS) authentication', 'Restricted IP range', 'Field-level security'], questions: [] },
    'ext-adobe': { title: 'Adobe Campaign', sub: 'Outbound email delivery & event webhooks', icon: 'mail', layer: 'ext', reqs: ['REQ-04'],
      what: 'Enterprise marketing automation sending personalized nurture emails and returning delivery, open, click, and unsubscribe events via webhooks.',
      data: ['Email message', 'Event tracking IDs'], controls: ['DKIM / SPF authentication', 'Opt-out webhook synchronization'], questions: [] },
    'ext-wa': { title: 'WhatsApp / SMS Gateway', sub: 'Approved template messages (09:00-21:00)', icon: 'sms', layer: 'ext', reqs: ['REQ-02', 'REQ-06'],
      what: 'Meta-verified WhatsApp enterprise gateway delivering pre-approved utility and transactional templates in English and Hindi with explicit opt-out.',
      data: ['WhatsApp template payloads', 'Read receipts', 'STOP opt-out replies'], controls: ['Template messages only', '09:00–21:00 IST window', 'Instant opt-out processing'], questions: [] },
    'ai-intake': { title: 'Inbound Lead Context', sub: 'Intake forms, clicks & customer interactions', icon: 'smartphone', cloud: 'ai', reqs: ['REQ-01'],
      what: 'Gathers multi-channel customer inputs, life-event indicators, product inquiries, and campaign touchpoint signals for AI context enrichment.',
      data: ['Survey answers', 'Interaction history', 'Life-stage indicators'], controls: ['Encrypted payload', 'PII isolation'], questions: [] },
    'ai-copilot': { title: 'Advisor Copilot UI', sub: 'Lead 360 summary & conversation guidance', icon: 'desktop', cloud: 'ai', reqs: ['REQ-05'],
      what: 'Assists MetLife advisors with AI-generated prospect dossiers, recommended conversation talking points, and tailored policy options.',
      data: ['Lead summary', 'Key triggers', 'Objection handling notes'], controls: ['Advisors see only assigned leads', 'MetLife SSO authenticated'], questions: [] },
    'ai-safety': { title: 'Azure AI Content Safety', sub: 'Prompt defense & input moderation', icon: 'shield-check', cloud: 'azure', reqs: ['REQ-02'],
      what: 'Enterprise guardrail scanning prompts and inputs for prompt-injection attacks, jailbreaks, malicious payloads, and toxic language before reaching the LLM.',
      data: ['Prompt text', 'Safety classification scores'], controls: ['Zero data retention in safety filter', 'Strict threshold blocking'], questions: [] },
    'ai-pii': { title: 'PII Redaction Engine', sub: 'DPDP compliance · Masking & tokenization', icon: 'lock', cloud: 'ai', reqs: ['REQ-02'],
      what: 'Detects and masks sensitive personal identifiers (Aadhaar, PAN, phone, email, full address) into surrogate tokens before external reasoning.',
      data: ['Redacted tokens', 'De-identification mapping'], controls: ['Runs entirely inside India instance', 'DPDP Act compliant'], questions: [] },
    'ai-metiq': { title: 'MetIQ LLM Engine', sub: 'Private enterprise LLM (Azure Central India)', icon: 'sparkles', cloud: 'ai', reqs: ['REQ-06'],
      what: 'MetLife\'s enterprise-approved language model deployed on dedicated private capacity in Azure Central India with zero customer data retention.',
      data: ['Grounded prompt contexts', 'Generated drafts'], controls: ['Private Endpoint only', 'No model training on enterprise data', 'Audit logged'], questions: [] },
    'ai-langgraph': { title: 'LangGraph Agent Orchestrator', sub: 'Multi-agent state workflow & planning', icon: 'workflow', cloud: 'ai', reqs: ['REQ-03'],
      what: 'Deterministic state machine directing specialized AI agents (Context Retriever, Scoring Agent, Bilingual Personalizer) through approved verification steps.',
      data: ['Agent state graph', 'Step history', 'Transition conditions'], controls: ['Deterministic transitions', 'Human-in-the-loop checkpoints'], questions: [] },
    'ai-rag': { title: 'RAG Context Retriever', sub: 'Hybrid semantic & lexical search', icon: 'file-search', cloud: 'azure', reqs: ['REQ-06'],
      what: 'Fetches approved insurance product terms, regulatory disclaimers, and journey templates matching customer profile and life events.',
      data: ['Retrieved chunk passages', 'Similarity scores', 'Source document IDs'], controls: ['Only approved documentation indexed', 'Source citation enforced'], questions: [] },
    'ai-vector': { title: 'Azure AI Search (Vectors)', sub: 'Product embeddings & semantic index', icon: 'database', cloud: 'azure', reqs: ['REQ-03'],
      what: 'Vector database storing dense embeddings of MetLife India insurance offerings, customer life-stage taxonomies, and policy benefit guides.',
      data: ['1536-dim vector embeddings', 'Metadata filters'], controls: ['Private Link enabled', 'Central India residency'], questions: [] },
    'ai-corpus': { title: 'Approved Evidence Store', sub: 'Grounding corpus · MetLife specifications', icon: 'book', cloud: 'ai', reqs: ['REQ-06'],
      what: 'The authoritative repository of verified MetLife insurance rules, underwriting guides, and IRDAI-approved policy disclosures.',
      data: ['Approved policy documents', 'IRDAI filing disclaimers'], controls: ['Version-controlled', 'Legal & Compliance signed-off'], questions: [] },
    'ai-scoring': { title: 'Explainable Scoring Agent', sub: 'Rule + behavioral scoring (Score 80+)', icon: 'target', cloud: 'ai', reqs: ['REQ-05'],
      what: 'Evaluates behavioral engagement signals (opens, quote requests, life event milestones) into an explainable 0–100 score with human-readable rationale.',
      data: ['Score factor weights', 'Event ledger', 'Explanatory bullet points'], controls: ['Rule-governed floor/ceiling', 'Deterministic 80+ sales trigger'], questions: [] },
    'ai-bilingual': { title: 'Bilingual Personalizer', sub: 'Dynamic English & Hindi template adaptation', icon: 'language', cloud: 'ai', reqs: ['REQ-06'],
      what: 'Adapts pre-approved nurture templates into natural English and Hindi matching the customer\'s preferred language and detected life stage.',
      data: ['Bilingual template variants', 'Tone constraints'], controls: ['Approved template boundaries strictly preserved', 'No fabricated policy terms'], questions: [] },
    'ai-hitl': { title: 'Human-in-the-Loop Gate', sub: 'Advisor sign-off before high-touch action', icon: 'user-check', cloud: 'ai', reqs: ['REQ-05'],
      what: 'Ensures high-intent actions and high-touch outbound consultations require explicit advisor confirmation before dispatching.',
      data: ['Advisor approval timestamp', 'Sign-off decision'], controls: ['Non-bypassable for high-priority leads'], questions: [] },
    'ai-langsmith': { title: 'LangSmith Tracing', sub: 'Step-by-step LLM tokens, latency & evaluation', icon: 'monitor', cloud: 'ai', reqs: ['REQ-08'],
      what: 'Comprehensive observability platform capturing prompt tokens, completions, latency, tool calls, and model cost across all agent invocations.',
      data: ['Trace spans', 'Latency profiles', 'Token counts'], controls: ['Redacted traces', 'Exported to Azure Log Analytics'], questions: [] },
    'ai-audit': { title: 'AI Decision Audit Trail', sub: 'Immutable audit linked to model & version', icon: 'history', cloud: 'ai', reqs: ['REQ-08'],
      what: 'Permanent audit ledger binding every generated message and scoring decision to the exact model checkpoint, prompt template, and evidence version.',
      data: ['Model hash', 'Prompt version ID', 'Decision timestamp'], controls: ['Immutable ledger', 'MetLife AI Governance compliant'], questions: [] },
    messaging: { title: 'SMS / WhatsApp Gateway', sub: 'Multi-channel outbound & template delivery', icon: 'sms', layer: 'ext', reqs: ['REQ-02', 'REQ-06'],
      what: 'Sends approved SMS and WhatsApp template messages in compliance with regulations and quiet hours.',
      data: ['Message event', 'Delivery receipts'], controls: ['Template messages only', 'Quiet hours 09:00-21:00 IST'], questions: [] },
    consentstore: { title: 'Consent & Contact Preferences', sub: 'Per-channel consent repository', icon: 'shield', layer: 'ext', reqs: ['REQ-02'],
      what: 'Central repository of consent timestamps, channel opt-ins, and do-not-contact flags.',
      data: ['consent_active', 'consent_timestamp', 'channel_pref'], controls: ['Checked before every message', 'Tamper-evident logs'], questions: [] }
  };
  Object.assign(IN_PARTS, CLOUD_AND_AI_PARTS);
  Object.assign(JP_PARTS, CLOUD_AND_AI_PARTS);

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
      { id: 'env-sandbox', gate: 'PR and CI checks · automatic' },
      { id: 'env-uat', gate: 'Final test evidence · Business Owner + Technical UAT' },
      { id: 'env-poc', gate: 'Handover and acceptance · Deployment Owner + Business Owner' }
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
  function versionFor(sys, v) { return versionList(sys).filter(function (x) { return x.v === v; })[0] || null; }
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
      id: 'art-architecture', kind: 'architecture', title: 'System and infrastructure architecture', stage: 'design', version: 1, status: 'draft',
      href: 'design.html?sys=' + encodeURIComponent(sys.id) + '&view=architecture', builtFrom: ['requirements', 'art-data-mapping', 'art-database-design'], at: t
    });
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-ai-architecture', kind: 'ai-architecture', title: 'AI architecture', stage: 'design', version: 1, status: 'draft',
      href: 'design.html?sys=' + encodeURIComponent(sys.id) + '&view=architecture&kind=ai', builtFrom: ['requirements', 'art-data-mapping'], at: t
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
    /* The prototype and the two architectures are approved one by one; each approval is its own artifact status. */
    var approved = function (id) { var a = L.artifact(sys, id); return !!(a && a.status === 'approved'); };
    L.setMilestone(sys, 'design', 'prototypeApproved', (sys.artifacts || []).some(function (a) { return a.kind === 'prototype' && a.status === 'approved'; }) ? 1 : 0);
    L.setMilestone(sys, 'design', 'systemApproved', approved('art-architecture') ? 1 : 0);
    L.setMilestone(sys, 'design', 'aiApproved', approved('art-ai-architecture') ? 1 : 0);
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
    versions: versionList, version: versionFor, latest: latestVersion, features: featuresFor, protoHref: protoHref, classify: classify,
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
    ['art-architecture', 'art-ai-architecture'].forEach(function (id) {
      var a = AIAE.lifecycle.artifact(sys, id);
      if (a) { a.status = 'approved'; a.approvedBy = a.approvedBy || (sys.approvers && sys.approvers.designReviewers && sys.approvers.designReviewers[0]) || null; a.approvedAt = a.approvedAt || t; }
    });
    (sys.artifacts || []).forEach(function (a) {
      if (a.kind === 'prototype') { if (a.version === v) { a.status = 'approved'; } else if (a.status === 'approved') { a.status = 'draft'; a.approvedBy = null; } }
    });
  });

  /* ------------------------------------------------------------------ jobs */
  AIAE.defineJob('design.architecture', {
    agent: 'architecture', title: 'Drafting the architecture',
    canStart: function (sys) { var g = sys.gates || {}; return !!(g.requirements && g.requirements.status === 'approved' && g.testCases && g.testCases.status === 'approved'); },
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
    canStart: function (sys) { var g = sys.gates || {}; return !!(g.requirements && g.requirements.status === 'approved' && g.testCases && g.testCases.status === 'approved'); },
    steps: function (sys, c) {
      var lang = sys.market === 'IN' ? 'English and Hindi' : 'Japanese and English';
      var screenCount = ((c.prototype || {}).screens || []).length;
      return [
        { id: 'read', label: 'Reading the approved design inputs', ms: 900, detail: 'Requirements and lead flow' },
        { id: 'screens', label: 'Generating ' + screenCount + ' screens', ms: 1800, detail: 'Customer · Advisor · Manager' },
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
