/* AIAE Lead Nurturing — data/markets.js. Owner: package A1.
 * Japan (proof of concept) and India (pilot). Each region has its own AIAE instance; data, rules and approvals never
 * cross. Rules and laws are sample references to confirm with Compliance; unconfirmed values are marked (proposed). */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  AIAE.defineMarket('JP', {
    name: 'Japan', label: 'Japan', adjective: 'Japanese',
    phase: 'POC', phaseLabel: 'Proof of concept', phaseNote: 'Proof of concept on sample data. No live customers.',
    instance: 'Japan AIAE instance',
    tz: 'Asia/Tokyo', tzLabel: 'JST', locale: 'ja-JP', phonePrefix: '+81',
    languages: [{ id: 'ja', label: 'Japanese' }, { id: 'en', label: 'English' }],
    defaultLanguages: ['Japanese'],
    channels: [
      { id: 'email', label: 'Email', provider: 'Adobe Campaign', tier: 'active', note: 'Approved Japanese email templates' },
      { id: 'line', label: 'LINE', provider: null, tier: 'future', note: 'Future' },
      { id: 'sms', label: 'SMS', provider: null, tier: 'future', note: 'Future' }
    ],
    regs: [
      { id: 'jp-privacy', label: 'Japan privacy rules (APPI)', note: 'Sample reference — confirm with Compliance' },
      { id: 'jp-email', label: 'Japan rules for marketing email (opt-in)', note: 'Sample reference — confirm with Compliance' }
    ],
    defaults: {
      quietHours: { from: '21:00', to: '08:00', status: 'proposed', label: 'No sends 21:00–08:00 JST (proposed)' },
      maxFollowUps: 3, handoffScore: 80, dormancyDays: 180,
      consentModel: 'single-email-opt-in', consentField: 'OPT_IN', doNotContactList: false
    },
    goLiveMode: 'poc',
    goLiveLabel: 'Hand over',
    goLiveTitle: 'Hand over the Japan POC',
    goLiveAction: 'Accept the handover',
    monitoringChip: 'POC · sample traffic',
    envLabel: 'Japan POC environment · sample traffic',
    uatCases: [
      { id: 'J-01', title: 'A newsletter sign-up with email opt-in gets the first email from the lead management system in the right journey' },
      { id: 'J-02', title: 'A lead whose OPT_IN is missing or withdrawn gets no email' },
      { id: 'J-03', title: 'No email is sent between 21:00 and 08:00 JST (proposed quiet hours)' },
      { id: 'J-04', title: 'A lead reaching priority score 80 is handed to an advisor with a consultation summary' }
    ],
    uatFocus: ['Email opt-in (OPT_IN) before every send', 'Quiet hours in JST', 'Journey routing by survey answers and age', 'Advisor handoff summary', 'Comparison with the deployed Japan POC'],
    journeys: ['Newsletter subscriber', 'Brochure requester', 'Seminar applicant', 'OLB applicant', 'Consultation request', 'Face-to-face consultation', 'Web-to-call'],
    prospectTypes: [
      { id: 'newsletter', label: 'Email newsletter subscriber', hasData: true },
      { id: 'brochure', label: 'Brochure requester', hasData: true },
      { id: 'olb', label: 'OLB applicant', hasData: true },
      { id: 'seminar', label: 'Seminar applicant', hasData: true }
    ],
    prospectTypesNote: 'Data is confirmed for 4 of 8 prospect types. Discovery confirms the rest.',
    surveyRouting: ['Considering insurance now (ANS3)', 'Life event (ANS4)', 'Asset formation interest (ANS5)'],
    products: ['Medical insurance', 'Term life', 'Savings / asset formation', 'Retirement'],
    leadSources: [
      { id: 'quote', label: 'Newsletter / quote registration', system: 'Oracle T_YEC_QUOTE_MST' },
      { id: 'consult', label: 'Consultation request form', system: 'Oracle T_CONSULT_REQ' },
      { id: 'seminar', label: 'Seminar inquiry', system: 'Oracle T_SEMINAR_CONSULT_REQ' },
      { id: 'web2call', label: 'Web-to-call request', system: 'Oracle T_CONSULT_REQ' }
    ],
    handoffDestinations: ['Salesforce (sales / consultation)', 'Advisor review queue'],
    connections: [
      { id: 'adobe-campaign', label: 'Adobe Campaign', note: 'Sample email events in the POC' },
      { id: 'adobe-analytics', label: 'Adobe Analytics', note: 'Not linked to lead IDs yet (SESSION_ID gap)' },
      { id: 'salesforce', label: 'Salesforce', note: 'Not connected back in the POC' }
    ],
    keyDates: [
      { id: 'build-start', label: 'Japan POC build starts', date: '2026-12-07' },
      { id: 'build-test', label: 'Japan POC build and test', from: '2026-12-07', to: '2026-12-18' }
    ],
    outOfScope: ['Changes to Japan’s existing lead management system', 'Live customers or live connections', 'LINE and SMS (future tier)', 'Predictive scoring models (the priority score stays rule-based)'],
    rules: [
      { id: 'consent', text: 'Email opt-in (OPT_IN) gates every send', status: 'from-document' },
      { id: 'quiet', text: 'No sends 21:00–08:00 JST', status: 'proposed' },
      { id: 'dormant', text: 'Leads with no activity for 180 days count as dormant', status: 'reference' },
      { id: 'handoff', text: 'Hand off at priority score 80 (rule-based, from opens and clicks)', status: 'from-document' }
    ]
  });

  AIAE.defineMarket('IN', {
    name: 'India', label: 'India', adjective: 'Indian',
    phase: 'Pilot', phaseLabel: 'Pilot', phaseNote: 'Pilot. Live use only after the pilot decision (11–12 Feb 2027) and release approval.',
    instance: 'India AIAE instance (PNB MetLife)',
    tz: 'Asia/Kolkata', tzLabel: 'IST', locale: 'en-IN', phonePrefix: '+91',
    languages: [{ id: 'en', label: 'English' }, { id: 'hi', label: 'Hindi' }, { id: 'ta', label: 'Tamil' }],
    defaultLanguages: ['English'],
    channels: [
      { id: 'email', label: 'Email', provider: 'Adobe Campaign', tier: 'active', note: 'Approved templates' },
      { id: 'sms', label: 'SMS', provider: 'SMS provider (confirm in discovery)', tier: 'active', note: 'Approved templates' },
      { id: 'whatsapp', label: 'WhatsApp', provider: 'WhatsApp provider (confirm in discovery)', tier: 'active', note: 'Template messages only' }
    ],
    regs: [
      { id: 'in-privacy', label: 'India data protection rules (DPDP Act 2023)', note: 'Sample reference — confirm with Compliance' },
      { id: 'in-telemarketing', label: 'India telemarketing preferences (TRAI TCCCPR / DND)', note: 'Sample reference — confirm with Compliance' }
    ],
    defaults: {
      quietHours: { from: '21:00', to: '08:00', status: 'proposed', label: 'No contact 21:00–08:00 IST (proposed)' },
      maxFollowUps: 3, handoffScore: 80, dormancyDays: 180,
      consentModel: 'per-channel', consentField: 'consent_active', doNotContactList: true
    },
    goLiveMode: 'pilot',
    goLiveLabel: 'Handover',
    goLiveTitle: 'Handover to MetLife',
    goLiveAction: 'Accept the handover',
    monitoringChip: 'Pilot',
    envLabel: 'India pilot environment',
    uatCases: [],
    uatFocus: ['Consent per channel, opt-out and do-not-contact', 'Contact window in IST', 'Message language', 'Assignment and priority requests', 'Handoff to sales'],
    journeys: ['Young professional', 'Life event', 'Senior customer', 'Dormant revival', 'Active buyer', 'Face-to-face consultation', 'Web-to-call'],
    journeysNote: 'Seven proposed journeys. India discovery confirms the final list.',
    prospectTypes: [],
    products: ['Term life', 'Medical / health insurance', 'Retirement', 'Savings'],
    leadSources: [
      { id: 'web', label: 'Website / campaign forms', system: 'Web lead forms' },
      { id: 'consult', label: 'Consultation request form', system: 'Web lead forms' },
      { id: 'web2call', label: 'Web-to-call request', system: 'Web lead forms' },
      { id: 'other', label: 'Other lead source (confirm in discovery)', system: null }
    ],
    handoffDestinations: ['Sales / consultation destination (confirm in discovery)', 'Advisor review queue'],
    connections: [
      { id: 'adobe-campaign', label: 'Adobe Campaign', note: 'Agreed in discovery' },
      { id: 'adobe-analytics', label: 'Adobe Analytics', note: 'Agreed in discovery' },
      { id: 'metiq', label: 'MetIQ model gateway', note: 'Approved AI models' },
      { id: 'sales', label: 'Sales / consultation destination', note: 'Agreed in discovery' }
    ],
    keyDates: [
      { id: 'readiness', label: 'India readiness review', date: '2027-01-04' },
      { id: 'build', label: 'India build', from: '2027-01-04', to: '2027-01-15' },
      { id: 'change-test', label: 'Change cycle test', from: '2027-01-18', to: '2027-01-29' },
      { id: 'pilot-decision', label: 'Pilot decision (not a deployment date)', from: '2027-02-11', to: '2027-02-12' }
    ],
    outOfScope: ['WhatsApp chatbots', 'Product recommendation', 'AI role-play or open-ended assistants', 'Voice bots or automated calls', 'Reusing Japan content, data or rules'],
    rules: [
      { id: 'consent', text: 'No contact without valid consent for that channel', status: 'from-document' },
      { id: 'dnc', text: 'Do-not-contact list is checked before every message', status: 'from-document' },
      { id: 'window', text: 'No contact 21:00–08:00 IST', status: 'proposed' },
      { id: 'handoff', text: 'Hand off at priority score 80 (rule-based)', status: 'proposed' }
    ]
  });
})();
