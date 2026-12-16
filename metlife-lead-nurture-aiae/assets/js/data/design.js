/* AIAE Lead Management — data/design.js. Owner: package B4.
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
      what: 'Schedules lead management emails, holds anything due in quiet hours until 08:00 JST, caps follow-ups at 3 and slows dormant leads to one email a month.',
      data: ['Email event', 'Journey assignment'], controls: ['Quiet hours 21:00–08:00 JST (proposed)', 'At most 3 follow-ups, first after 1 day', 'Dormant after 180 days: monthly revival email'], questions: ['Confirm quiet hours with Compliance.'] },
    priority: { title: 'Supplied priority scores', sub: 'Approved legacy output · unchanged', icon: 'target', layer: 'app', reqs: ['REQ-05'],
      what: 'Reads approved supplied priority scores unchanged, retaining the source model/version and permitted decision context. Missing or invalid scores hold the affected handoff.',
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
      what: 'Sends lead management emails and returns delivery, open, click, bounce and unsubscribe events.', data: ['MESSAGE_ID', 'OPEN_TIME', 'CLICK_URL', 'UNSUBSCRIBE'], controls: ['Test workspace in the POC'], questions: ['Adobe Campaign test workspace access.'] },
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
      { id: 'app', label: 'Lead management application', parts: ['ingest', 'identity', 'consent', 'router', 'cadence', 'priority', 'handoff'] },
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
      { title: 'Rule-based priority score', body: 'Use approved supplied score outputs unchanged and retain their source/version context (REQ-05).' },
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
      { key: 'parts', label: 'System parts', purpose: 'The parts of the lead management system, grouped from screens down to connected MetLife systems.' },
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
    priority: { title: 'Supplied priority scores', sub: 'Approved legacy output · unchanged', icon: 'target', layer: 'app', reqs: ['REQ-05'],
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
      what: 'Resolves internal service endpoints within the MetLife-approved region VNet without exposing any database or messaging IP to the public internet.',
      data: ['Internal DNS records', 'Private Link IPs'], controls: ['VNet-linked only', 'No public resolution'], questions: [] },
    'az-aca': { title: 'Azure Container Apps', sub: 'Ingest API & Journey microservices', icon: 'server', cloud: 'azure', layer: 'compute', reqs: ['REQ-01', 'REQ-02'],
      what: 'Serverless container platform hosting the Lead Management core APIs, ingestion endpoints, and business logic with auto-scaling from 1 to 10 replicas.',
      data: ['Lead payload', 'Consent flags', 'Survey data'], controls: ['Managed identity authentication', 'Internal ingress only via App Gateway', 'Runs in MetLife-approved region'], questions: [] },
    'az-func': { title: 'Azure Functions', sub: 'Cadence scheduler & timer triggers', icon: 'clock', cloud: 'azure', layer: 'compute', reqs: ['REQ-04', 'REQ-06'],
      what: 'Serverless event-driven execution for scheduled cadence dispatches, quiet hours queue flush (09:00 IST), and webhook callbacks.',
      data: ['Cadence events', 'Message queue items'], controls: ['09:00–21:00 IST window enforcement', 'Isolated in private subnet', 'Retry with exponential backoff'], questions: [] },
    'az-servicebus': { title: 'Azure Service Bus', sub: 'Async messaging queues & pub/sub', icon: 'workflow', cloud: 'azure', layer: 'compute', reqs: ['REQ-04'],
      what: 'Enterprise message broker with FIFO queues and dead-letter handling ensuring at-least-once delivery for email, SMS, and WhatsApp dispatch jobs.',
      data: ['Message dispatch jobs', 'Delivery receipts'], controls: ['Encrypted with CMEK', 'Dead-letter queue for failed deliveries', 'Private Link enabled'], questions: [] },
    'az-sql': { title: 'Azure SQL Database', sub: 'Encrypted Lead, Consent & Journey DB', icon: 'database', cloud: 'azure', layer: 'data', reqs: ['REQ-01', 'REQ-02'],
      what: 'Primary relational database storing normalized leads, immutable consent history, and journey state. Resident exclusively in Azure MetLife-approved region (Pune).',
      data: ['lead_id', 'phone_e164', 'email', 'consent_active', 'journey_id'], controls: ['Transparent Data Encryption (TDE)', 'Dynamic Data Masking for phone/email', 'India data residency (DPDP Act)'], questions: [] },
    'az-blob': { title: 'Azure Blob Storage', sub: 'Encrypted document context & audit store', icon: 'box', cloud: 'azure', layer: 'data', reqs: ['REQ-08'],
      what: 'Immutable object storage for uploaded requirements, data dictionary specs, campaign brochures, and monthly compliance audit archives.',
      data: ['Uploaded PDFs', 'BRD specifications', 'System snapshots'], controls: ['Immutable WORM policy', '256-bit AES encryption at rest', 'Private endpoints only'], questions: [] },
    'az-cosmos': { title: 'Azure Cosmos DB', sub: 'Session state & interaction events', icon: 'database', cloud: 'azure', layer: 'data', reqs: ['REQ-08'],
      what: 'High-performance document database holding multi-channel customer session state, touchpoint payloads, and real-time interaction ledgers.',
      data: ['Session tokens', 'Touchpoint event JSON', 'State flags'], controls: ['Private Link connected', 'MetLife-approved region region', 'Encryption at rest'], questions: [] },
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
      what: 'Enterprise marketing automation sending personalized lead management emails and returning delivery, open, click, and unsubscribe events via webhooks.',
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
    'ai-metiq': { title: 'MetIQ LLM Engine', sub: 'Private enterprise LLM (Azure MetLife-approved region)', icon: 'sparkles', cloud: 'ai', reqs: ['REQ-06'],
      what: 'MetLife\'s enterprise-approved language model deployed on dedicated private capacity in Azure MetLife-approved region with zero customer data retention.',
      data: ['Grounded prompt contexts', 'Generated drafts'], controls: ['Private Endpoint only', 'No model training on enterprise data', 'Audit logged'], questions: [] },
    'ai-langgraph': { title: 'LangGraph Agent Orchestrator', sub: 'Multi-agent state workflow & planning', icon: 'workflow', cloud: 'ai', reqs: ['REQ-03'],
      what: 'Deterministic state machine directing specialized AI agents (Context Retriever, Scoring Agent, Bilingual Personalizer) through approved verification steps.',
      data: ['Agent state graph', 'Step history', 'Transition conditions'], controls: ['Deterministic transitions', 'Human-in-the-loop checkpoints'], questions: [] },
    'ai-rag': { title: 'RAG Context Retriever', sub: 'Hybrid semantic & lexical search', icon: 'file-search', cloud: 'azure', reqs: ['REQ-06'],
      what: 'Fetches approved insurance product terms, regulatory disclaimers, and journey templates matching customer profile and life events.',
      data: ['Retrieved chunk passages', 'Similarity scores', 'Source document IDs'], controls: ['Only approved documentation indexed', 'Source citation enforced'], questions: [] },
    'ai-vector': { title: 'Azure AI Search (Vectors)', sub: 'Product embeddings & semantic index', icon: 'database', cloud: 'azure', reqs: ['REQ-03'],
      what: 'Vector database storing dense embeddings of MetLife India insurance offerings, customer life-stage taxonomies, and policy benefit guides.',
      data: ['1536-dim vector embeddings', 'Metadata filters'], controls: ['Private Link enabled', 'MetLife-approved region residency'], questions: [] },
    'ai-corpus': { title: 'Approved Evidence Store', sub: 'Grounding corpus · MetLife specifications', icon: 'book', cloud: 'ai', reqs: ['REQ-06'],
      what: 'The authoritative repository of verified MetLife insurance rules, underwriting guides, and IRDAI-approved policy disclosures.',
      data: ['Approved policy documents', 'IRDAI filing disclaimers'], controls: ['Version-controlled', 'Legal & Compliance signed-off'], questions: [] },
    'ai-scoring': { title: 'Supplied Score Adapter', sub: 'Approved legacy output · no recalculation', icon: 'target', cloud: 'ai', reqs: ['REQ-05'],
      what: 'Reads the approved legacy batch output or supplied scoring endpoint without recalculating, training, tuning or mutating the supplied score. Missing access uses an explicit mock or holds affected work.',
      data: ['Supplied score', 'Source model/version', 'Approved contract reference'], controls: ['Supplied score unchanged', 'No training or recalibration', 'Approved handoff rules only'], questions: [] },
    'ai-bilingual': { title: 'Bilingual Personalizer', sub: 'Dynamic English & Hindi template adaptation', icon: 'language', cloud: 'ai', reqs: ['REQ-06'],
      what: 'Adapts pre-approved lead management templates into natural English and Hindi matching the customer\'s preferred language and detected life stage.',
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
      { id: 'app', label: 'Lead management application', parts: ['ingest', 'identity', 'consent', 'router', 'cadence', 'priority', 'handoff'] },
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
      { key: 'parts', label: 'System parts', purpose: 'The parts of the lead management system, from screens down to connected MetLife systems.' },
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

  /* Local screen/technical-choice review. Enterprise architecture and ARB decisions stay with MetLife. */
  function digest(value) {var text=JSON.stringify(value),n=5381;for(var i=0;i<text.length;i++)n=((n<<5)+n)^text.charCodeAt(i);return (n>>>0).toString(36)+'-'+text.length;}
  function current(sys) {var s=sys.design&&sys.design.contracts;return s&&s.versions.find(function(v){return v.id===s.currentId;})||null;}
  function actor(sys,id) {var p=id&&AIAE.person(id),roles=p&&p.roles&&p.roles[sys.workspaceId]||[];return !!(p&&(AIAE.prototypeApprovalsOpen||roles.length&&!(roles.length===1&&roles[0]==='viewer')));}
  function userId() {var st=AIAE.store.get();return st&&st.session.userId;}
  function reviewers(sys) {return [].concat(sys.stageApprovers&&sys.stageApprovers.design||sys.approvers&&sys.approvers.designReviewers||[]).filter(function(id){return actor(sys,id);});}
  function inputReady(sys) {var R=AIAE.requirementsModel,M=AIAE.dataDesignModel;return !!(R&&M&&R.currentRequirementsApproval(sys)&&M.currentMappingApproval(sys)&&M.currentModelApproval(sys));}
  function usesApprovedFlow(sys) {
    // Preserve earlier reviews that included flow. New designs keep their original inputs when flow is approved later.
    var version=current(sys);
    return version ? !!version.inputBasis?.flowVersion : sys.gates.data.status==='approved' && AIAE.dataDesignModel.currentFlowApproval(sys);
  }
  function buildInputBasis(sys) {
    var legacyFlow=usesApprovedFlow(sys);
    var M=AIAE.dataDesignModel,m=M.mappingVersion(sys),f=legacyFlow?M.flowVersion(sys):null,e=M.modelVersion(sys),r=sys.requirements||{};
    return {projectId:sys.id,requirementsVersion:r.version,mappingVersion:m&&m.id,flowVersion:f&&f.id,erVersion:e&&e.id,
      fingerprint:digest({referenceNotes:AIAE.content(sys,'design'),requirements:r.items,requirementReviews:r.approvals,mapping:m,mappingReviews:sys.data&&sys.data.mapping&&sys.data.mapping.reviews,flow:f,flowReviews:legacyFlow?sys.data?.flowContracts?.reviews:undefined,er:e,erReviews:sys.data&&sys.data.modelContracts&&sys.data.modelContracts.reviews,reviewers:reviewers(sys)})};
  }
  function options(sys) {var v=current(sys);return {projectId:sys.id,version:v&&v.id,basis:JSON.stringify(buildInputBasis(sys)),by:userId()};}
  function guard(sys,o) {var now=options(sys);return AIAE.preview||!o||o.projectId!==sys.id||!actor(sys,o.by)||o.by!==now.by?'A known current user must act in saved work.':o.version!==now.version||o.basis!==now.basis?'Design or inputs changed. Reload and review the current version.':!AIAE.prototypeApprovalsOpen&&!inputReady(sys)?'Approve the current requirements, field mapping and ER diagram first.':null;}
  function deriveArchitecture(sys) {
    var c=U.clone(AIAE.content(sys,'design')),M=AIAE.dataDesignModel,m=M.mappingVersion(sys),f=usesApprovedFlow(sys)?M.flowVersion(sys):null,e=M.modelVersion(sys);
    c.lineage={mapping:m?U.clone({id:m.id,maps:m.maps,exclusions:m.exclusions,rules:m.rules}):null,flow:f?U.clone({id:f.id,stages:f.stages}):null,er:e?U.clone({id:e.id,fields:e.fields,relations:e.relations,protection:e.protection}):null};
    c.requirements=U.clone(sys.requirements&&sys.requirements.items||[]);
    return c;
  }
  function prepare(sys) {
    if(AIAE.preview||!inputReady(sys)||!actor(sys,userId()))return {ok:false,reason:'Current approved inputs are required.'};
    sys.design=sys.design||{};var d=sys.design,store=d.contracts||(d.contracts={versions:[],reviews:[]}),basis=buildInputBasis(sys),v=current(sys);
    if(v&&JSON.stringify(v.inputBasis)===JSON.stringify(basis))return {ok:true,version:v};
    var prior=v;v={id:store.versions.length+1,projectId:sys.id,inputBasis:basis,content:deriveArchitecture(sys),coverage:prior?U.clone(prior.coverage):{},at:Date.now()};
    store.versions.push(v);store.currentId=v.id;d.derivedArchitecture=v.content;
    addArchitecture(sys,Date.now());['art-architecture','art-ai-architecture'].forEach(function(id){var a=AIAE.lifecycle.artifact(sys,id);a.version=v.id;a.status='draft';a.approvedBy=null;a.approvedAt=null;});
    if(!versionList(sys).length){var seed=protoContent(AIAE.content(sys,'design')).versions[0];if(seed)addVersion(sys,AIAE.content(sys,'design'),seed,Date.now());}
    else if(prior){var latest=versionList(sys)[versionList(sys).length-1],def=U.clone(latest);def.v=latest.v+1;delete def.inputBasis;delete def.designVersion;def.title='Refreshed Design inputs';addVersion(sys,v.content,def,Date.now());}
    invalidate(sys);syncMilestones(sys,v.content);return {ok:true,version:v};
  }
  function invalidate(sys) {if(AIAE.model&&AIAE.model.refreshGates)AIAE.model.refreshGates(sys);var g=sys.gates&&sys.gates.design;if(g){g.status='ready';g.signoffs={};g.approvedBy=null;g.approvedAt=null;}if(sys.design)sys.design.approvedVersion=null;}
  function coverage(sys) {
    var v=current(sys),c=v?v.content:AIAE.content(sys,'design'),R=AIAE.requirementsModel,tc=R.latestCaseVersion(sys),rows=v?v.coverage:{},reqs=(R.active?R.active(sys):(sys.requirements&&sys.requirements.items||[])).filter(function(r){return !r.removed;});
    return reqs.map(function(r){var row=rows[r.id]||{},group=(tc&&tc.groups||[]).find(function(g){return g.reqId===r.id;}),ids=[];(group&&group.scenarios||[]).forEach(function(g){(g.cases||[]).forEach(function(t){if(t.applicability!=='excluded')ids.push(t.testId);});});
      var valid=!!(row.reason&&c.parts[row.part]&&(c.prototype.screens||[]).some(function(s){return s.key===row.screen;}));
      return {req:r.id,title:r.title,part:row.part||'',screen:row.screen||'',testIds:row.testIds||[],availableTests:ids,reason:row.reason||'',covered:valid};});
  }
  function saveCoverage(sys,row,o) {
    var error=guard(sys,o),v=current(sys);if(error)return {ok:false,reason:error};if(!v)return {ok:false,reason:'Prepare Design first.'};
    if(sys.design.contracts.reviews.some(function(r){return r.designVersion===v.id;}))return {ok:false,reason:'Reopen the reviewed Design before changing coverage.'};
    var next=U.clone(v);next.coverage[row.req]={part:row.part,screen:row.screen,testIds:row.testIds,reason:String(row.reason||'').trim()};
    var req=coverage(sys).find(function(r){return r.req===row.req;});if(!req||!next.content.parts[row.part]||!(next.content.prototype.screens||[]).some(function(s){return s.key===row.screen;})||!Array.isArray(row.testIds)||!next.coverage[row.req].reason)return {ok:false,reason:'Choose an actual component and screen, and record a coverage reason. Test cases are reviewed in the next stage.'};
    next.id=sys.design.contracts.versions.length+1;next.at=Date.now();next.by=o.by;sys.design.contracts.versions.push(next);sys.design.contracts.currentId=next.id;sys.design.derivedArchitecture=next.content;
    invalidate(sys);syncMilestones(sys,next.content);return {ok:true,version:next};
  }
  function currentReview(sys,kind,prototypeVersion) {
    var v=current(sys);if(!v||!inputReady(sys)||JSON.stringify(v.inputBasis)!==JSON.stringify(buildInputBasis(sys)))return false;
    var proto=prototypeVersion||latestVersion(sys),target=kind==='prototype'?versionFor(sys,proto):kind==='ai'?{design:v,limits:AIAE.accessKit.limits(sys)}:v;
    return !!(target&&(sys.design.contracts.reviews||[]).some(function(r){return r.kind===kind&&r.designVersion===v.id&&r.prototypeVersion===(kind==='prototype'?proto:null)&&r.fingerprint===digest(target)&&(AIAE.prototypeApprovalsOpen && AIAE.person(r.by) || reviewers(sys).indexOf(r.by)>=0)&&r.at;}));
  }
  function reasons(sys) {var out=[],v=current(sys);if(AIAE.prototypeApprovalsOpen)return v?out:['Prepare the Design draft.'];if(!inputReady(sys))out.push('Approve the current requirements, field mapping and ER diagram first.');if(!v)out.push('Prepare the Design draft.');else if(JSON.stringify(v.inputBasis)!==JSON.stringify(buildInputBasis(sys)))out.push('Inputs changed. Prepare a refreshed Design version.');if(AIAE.prototypeApprovalsOpen)return out;var rows=coverage(sys);if(!rows.length||rows.some(function(r){return !r.covered;}))out.push('Link every current requirement to a component and screen.');if((sys.design&&sys.design.comments||[]).some(function(c){return c.targetType!=='prototype'&&!c.resolved;}))out.push('Resolve open Design comments.');return out;}
  function review(sys,kind,proto,o) {
    var error=guard(sys,o),v=current(sys);if(error)return {ok:false,reason:error};if(['system','ai','prototype'].indexOf(kind)<0)return {ok:false,reason:'Unknown review kind.'};
    if(!AIAE.prototypeApprovalsOpen && reviewers(sys).indexOf(o.by)<0)return {ok:false,reason:'Only the configured Design Reviewer may sign.'};
    var holds=reasons(sys);if(holds.length)return {ok:false,reason:holds[0]};
    if(kind==='ai'){var validation=validateAILimits(AIAE.accessKit.limits(sys));if(!validation.valid)return {ok:false,reason:validation.errors[0]};}
    if(kind==='prototype'&&proto!==latestVersion(sys))return {ok:false,reason:'Historical prototypes are read only. Review the current version.'};
    var target=kind==='prototype'?versionFor(sys,proto):kind==='ai'?{design:v,limits:AIAE.accessKit.limits(sys)}:v;if(!target)return {ok:false,reason:'No prepared output to review.'};
    if(currentReview(sys,kind,proto))return {ok:false,reason:'This version is already reviewed.'};
    sys.design.contracts.reviews.push({kind:kind,designVersion:v.id,prototypeVersion:kind==='prototype'?proto:null,fingerprint:digest(target),by:o.by,at:Date.now()});
    var a=AIAE.lifecycle.artifact(sys,kind==='system'?'art-architecture':kind==='ai'?'art-ai-architecture':'art-prototype-v'+proto);if(a){a.status='approved';a.approvedBy=o.by;a.approvedAt=Date.now();}syncMilestones(sys,v.content);return {ok:true};
  }
  function currentSignoff(sys) {var v=current(sys),s=sys.design&&sys.design.signoff;return !!(s&&v&&s.version===v.id&&(AIAE.prototypeApprovalsOpen && AIAE.person(s.by) || reviewers(sys).indexOf(s.by)>=0)&&!reasons(sys).length&&(AIAE.prototypeApprovalsOpen&&s.policy==='prototype'||['system','ai'].every(function(k){return currentReview(sys,k);}))&&s.fingerprint===digest(v));}
  function finish(sys,o) {
    var error=guard(sys,o);if(error)return {ok:false,reason:error};if(!AIAE.prototypeApprovalsOpen && reviewers(sys).indexOf(o.by)<0)return {ok:false,reason:'Only the configured Design Reviewer may sign.'};if(currentSignoff(sys))return {ok:false,reason:'Already signed.'};
    var holds=reasons(sys);if(holds.length)return {ok:false,reason:holds[0]};if(!AIAE.prototypeApprovalsOpen&&!['system','ai'].every(function(k){return currentReview(sys,k);}))return {ok:false,reason:'Review system/infrastructure architecture and AI architecture first.'};
    var v=current(sys);sys.design.signoff={version:v.id,prototype:latestVersion(sys),by:o.by,at:Date.now(),fingerprint:digest(v)};sys.design.approvedVersion=latestVersion(sys);
    if(AIAE.prototypeApprovalsOpen){sys.design.signoff.policy='prototype';sys.design.signoff.reviewedOutputs=['system','ai'].filter(function(k){return currentReview(sys,k);});}
    var g=sys.gates.design;g.status='approved';g.version=v.id;g.approvedBy=o.by;g.approvedAt=Date.now();g.signoffs={designReviewers:{by:o.by,at:g.approvedAt,version:v.id}};(g.history||(g.history=[])).push({status:'approved',by:o.by,at:g.approvedAt,version:v.id,prototype:latestVersion(sys)});
    AIAE.lifecycle.upsertArtifact(sys,{id:'art-design-stage',kind:'design-stage',title:'Local Design review',stage:'design',version:v.id,status:'approved',approvedBy:o.by,approvedAt:g.approvedAt});return {ok:true};
  }
  function reopen(sys,o) {var error=guard(sys,o);if(error)return {ok:false,reason:error};var v=current(sys);if(!v)return {ok:false,reason:'Prepare Design first.'};var next=U.clone(v);next.id=sys.design.contracts.versions.length+1;next.at=Date.now();next.by=o.by;sys.design.contracts.versions.push(next);sys.design.contracts.currentId=next.id;invalidate(sys);syncMilestones(sys,next.content);return {ok:true};}
  function validateAILimits(l) {
    var errors=[];['tokensPerDay','costCeilingPerDay','timeoutSec','maxRetries'].forEach(function(k){if(l[k]===undefined||String(l[k]).trim()===''||!Number.isSafeInteger(Number(l[k]))||Number(l[k])<(k==='maxRetries'?0:1))errors.push('Enter valid whole-number '+k+'.');});
    if(!String(l.failurePolicy||'').trim())errors.push('Record a bounded failure policy.');
    if(!String(l.modelContractRef||'').trim())errors.push('Record the approved model/API contract reference or an explicit mock/no-runtime decision.');
    if(['mock','untested','connected'].indexOf(l.connectionMode)<0)errors.push('Choose mock, untested or connected.');
    if(l.connectionMode==='connected'&&(!String(l.consumerRef||'').trim()||!String(l.certificateRef||'').trim()||!String(l.credentialRef||'').trim()||!String(l.accessEvidenceRef||'').trim()))errors.push('Connected mode needs separate consumer, certificate, Key Vault and approved access references; never enter secrets.');
    return {valid:!errors.length,errors:errors};
  }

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
    if(found)return found;
    if (!found) {
      found = U.clone(def);
      found.createdAt = t;
      /* P16-04: Bind version to input basis */
      found.inputBasis = found.inputBasis || buildInputBasis(sys);
      found.designVersion = current(sys) && current(sys).id;
      sys.design.versions.push(found);
    }
    sys.design.versions.sort(function (a, b) { return a.v - b.v; });
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-prototype-v' + def.v, kind: 'prototype', title: 'HTML prototype v' + def.v, stage: 'design', version: def.v,
      status: 'draft', href: protoHref(sys, def.v), builtFrom: found.inputBasis.artifactRefs, at: t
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
  function syncMilestones(sys,c) {
    var L=AIAE.lifecycle,v=current(sys),rows=coverage(sys);
    L.setMilestone(sys,'design','architectureReady',v?1:0);
    L.setMilestone(sys,'design','prototypeReady',versionList(sys).length?1:0);
    L.setMilestone(sys,'design','commentsResolved',(sys.design&&sys.design.comments||[]).some(function(x){return !x.resolved;})?0:1);
    L.setMilestone(sys,'design','coverage',rows.length&&rows.every(function(r){return r.covered;})?1:0);
    ['system','ai','prototype'].forEach(function(k){L.setMilestone(sys,'design',k+'Approved',currentReview(sys,k)?1:0);});
  }
  /* Maps a free-text change request to a prototype feature. */
  function classify(text) {
    var t = String(text || '').toLowerCase();
    if (/thank|ありがとう|お礼/.test(t)) return 'thanksMessage';
    if (/consent|opt-in|shorter|同意/.test(t)) return 'shortConsent';
    if (/score|priority|queue/.test(t)) return 'scoreDetail';
    return 'custom';
  }

  /* P16-10: Map change request feature to affected requirements */
  function affectedRequirements(feature, c) {
    var map = {
      thanksMessage: ['REQ-01', 'REQ-02'],
      shortConsent: ['REQ-02', 'REQ-04'],
      scoreDetail: ['REQ-05', 'REQ-06'],
      custom: (c.coverage || []).map(function (r) { return r.req; })
    };
    return (map[feature] || map.custom).filter(function (r, i, a) { return a.indexOf(r) === i; });
  }
  AIAE.design = {
    versions: versionList, version: versionFor, latest: latestVersion, features: featuresFor, protoHref: protoHref, classify: classify,
    syncMilestones: syncMilestones, addVersion: addVersion, deriveArchitecture: deriveArchitecture, validateAILimits: validateAILimits,
    buildInputBasis: buildInputBasis, affectedRequirements: affectedRequirements,
    inputReady:inputReady, prepare:prepare, current:current, options:options, coverage:coverage, saveCoverage:saveCoverage,
    review:review, currentReview:currentReview, reasons:reasons, finish:finish, currentSignoff:currentSignoff, reopen:reopen
  };

  /* ------------------------------------------------------------------ stage slice */
  function requestPrototypeChange(ctx, text, targetScreen) {
    function ui(){return AIAE.ui;}
    function C(ctx){var v=AIAE.design.current(ctx.sys);return v?v.content:AIAE.content(ctx.sys,'design');}
    function mk(ctx){return ctx.sys.market;}
    function latest(ctx){return AIAE.design.latest(ctx.sys);}
    function screenLabel(ctx,key){var found=(C(ctx).prototype.screens||[]).find(function(s){return s.key===key;});return found?found.label:key;}
    function commit(ctx,label,fn){ctx.store.commit(label,function(state){fn(state.systems[ctx.sys.id]);});}
    var THREAD='design-prototype';
    var t = String(text || '').trim();
    if (!t || !ctx.sys || AIAE.preview || !AIAE.design.current(ctx.sys) || !AIAE.design.inputReady(ctx.sys)) return;
    if (ctx.jobs.isRunning(ctx.sys, 'design.prototype-revise')) { ui().toast({ tone: 'info', text: 'AIAE is still making the last change. Send this one when it is ready.' }); return; }
    var feature = AIAE.design.classify(t);
    var affectedReqs = AIAE.design.affectedRequirements(feature, C(ctx));
    var IN = mk(ctx) === 'IN';
    var plan = {
      thanksMessage: { screens: ['thanks'], notes: [IN ? 'Adds a Hindi thank-you message under the confirmation.' : 'Adds a Japanese thank-you message under the confirmation.'], title: IN ? 'Hindi thank-you message' : 'Japanese thank-you message', before: ['Confirmation text only'], after: ['Confirmation plus a thank-you message'] },
      shortConsent: { screens: ['signup'], notes: ['Shortens the consent step to one clear line and removes the life-event question.'], title: 'Shorter consent step', before: ['Long consent text and 3 survey questions'], after: ['One-line consent and 2 questions'] },
      scoreDetail: { screens: ['lead-queue'], notes: ['Shows the priority score and the top reason on every queue card.'], title: 'Priority score and reason on queue cards', before: ['Score chip only'], after: ['Score chip plus the event that raised it'] },
      custom: { screens: [targetScreen || 'lead-queue'], notes: ['Applies your request: "' + t + '".'], title: t.length > 60 ? t.slice(0, 57) + '…' : t, before: ['As in the previous version'], after: ['Updated as requested'] }
    }[feature];
    if (targetScreen && plan.screens.indexOf(targetScreen) === -1) {
      plan.screens = [targetScreen];
      plan.title = (screenLabel(ctx, targetScreen) || targetScreen) + ': ' + (t.length > 40 ? t.slice(0, 37) + '…' : t);
      plan.notes = ['Updates ' + (screenLabel(ctx, targetScreen) || targetScreen) + ' per request: "' + t + '".'];
    }
    var next = latest(ctx) + 1;
    var sesId = 'ses-proto-v' + next;
    var now = U.now();

    /* P16-10: Show affected requirements before confirming */
    var confirmMsg = 'The local simulator will create prototype v' + next + ' with the following changes:\n' +
      plan.screens.map(function (k, i) { return '- ' + screenLabel(ctx, k) + ': ' + plan.notes[i]; }).join('\n') +
      (affectedReqs.length ? '\n\nCandidate affected requirements (confirm coverage before approval):\n' + affectedReqs.map(function (r) { return '- ' + r; }).join('\n') : '') +
      '\n\nConsent and contact rules stay as approved.\n\nProceed?';

    var requestOptions=AIAE.design.options(ctx.sys),basePrototype=latest(ctx);
    ui().confirm({ title: 'Confirm prototype v' + next, body: confirmMsg, confirmLabel: 'Create version', cancelLabel: 'Cancel' }).then(function (ok) {
      if (!ok) return;
      if(JSON.stringify(requestOptions)!==JSON.stringify(AIAE.design.options(ctx.sys)) || basePrototype!==latest(ctx)){ui().toast({tone:'warning',text:'Inputs changed. Your request was not applied; review the latest version.'});return;}
      commit(ctx, 'Prototype change request', function (s) {
        s.threads = s.threads || {};
        (s.threads[THREAD] = s.threads[THREAD] || []).push({ id: U.uid('m'), at: now, role: 'user', text: t });
        ctx.lifecycle.startSession(s, { id: sesId, title: 'Prototype changes → v' + next, stage: 'prototype', view: 'prototype', at: now, messageCount: 1 });
        s.design.pending = { text: t, feature: feature, title: plan.title, screens: plan.screens, screenLabels: plan.screens.map(function (k) { return screenLabel(ctx, k); }), notes: plan.notes, before: plan.before, after: plan.after, sessionId: sesId, affectedRequirements: affectedReqs, options:requestOptions, basePrototype:basePrototype, casesBasis:AIAE.requirementsModel.caseBasis(s) };
      });
      (function () {
        commit(ctx, 'AIAE plan', function (s) {
          var lines = plan.screens.map(function (k, i) { return '- ' + screenLabel(ctx, k) + ': ' + plan.notes[i]; });
          s.threads[THREAD].push({ id: U.uid('m'), at: U.now(), role: 'assistant', text: 'Here is my plan for v' + next + ':\n' + lines.join('\n') + '\n- Consent and contact rules stay as approved.\n\nI\'m starting now. v' + latest(ctx) + ' stays available.' });
          ctx.lifecycle.updateSession(s, sesId, { messageCount: 2 });
        });
        ctx.jobs.start(ctx.sys.id, 'design.prototype-revise');
      })();
    });
  }

  AIAE.design.requestPrototypeChange=requestPrototypeChange;

  AIAE.defineStageInit('design', function (sys, c) {
    return { versions: [], selectedVersion: null, reviewVersion: null, approvedVersion: null, comments: [], pending: null, redoCount: 0 };
  });

  /* Reference checkpoints expose library examples only. Saved outputs require explicit preparation. */
  AIAE.onCheckpoint('design.ready', function () {});
  AIAE.onCheckpoint('design.running', function () {});
  AIAE.onCheckpoint('design.done', function () {});

  /* ------------------------------------------------------------------ Prepare jobs (P16-13) */
  AIAE.defineJob('design.architecture', {
    agent: 'architecture', title: 'Preparing architecture draft',
    steps: function (sys, c) {
      var market = sys.market || 'JP';
      var arch = AIAE.design.deriveArchitecture(sys, market);
      return [
        { id: 'read', label: 'Reading approved inputs', ms: 800, detail: 'Requirements, field mapping and ER diagram' },
        { id: 'derive', label: 'Preparing reference component notes', ms: 1200, detail: (arch.tabs||[]).length + ' reference views, ' + Object.keys(arch.parts).length + ' parts' },
        { id: 'trace', label: 'Linking mapping sources, flow consumers, ER entities', ms: 1000, detail: 'Local lineage references; no execution evidence' },
        { id: 'create', label: 'Creating draft architecture artifacts', ms: 600, detail: 'System + AI architecture' }
      ];
    },
    canStart: function(sys){return !AIAE.preview && inputReady(sys) && actor(sys,userId());},
    signature: function(sys){return JSON.stringify(buildInputBasis(sys));},
    onStep:function(sys,step,i){if(i===0){sys.design=sys.design||{};sys.design.pendingBasis=JSON.stringify(buildInputBasis(sys));}},
    complete: function(sys){if(sys.design.pendingBasis===JSON.stringify(buildInputBasis(sys)))prepare(sys);}
  });
  AIAE.defineJob('design.prototype', {
    agent: 'prototype', title: 'Preparing prototype v1',
    steps: function (sys, c) {
      var P = (c.prototype || {});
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
    canStart:function(sys){return !AIAE.preview && inputReady(sys) && actor(sys,userId());},
    signature:function(sys){return JSON.stringify(buildInputBasis(sys));},
    complete:function(sys){prepare(sys);}
  });
  AIAE.defineJob('design.prototype-revise', {
    agent: 'prototype', title: 'Preparing a local prototype revision',
    canStart:function(sys){return !AIAE.preview && inputReady(sys) && !!(sys.design&&sys.design.pending);},
    signature:function(sys){return JSON.stringify(buildInputBasis(sys));},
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
      if (!p || guard(sys,p.options) || p.basePrototype!==latestVersion(sys) || !AIAE.requirementsModel.currentCasesApproval(sys) || JSON.stringify(p.casesBasis)!==JSON.stringify(AIAE.requirementsModel.caseBasis(sys))) return;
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
    canStart:function(){return false;},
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
