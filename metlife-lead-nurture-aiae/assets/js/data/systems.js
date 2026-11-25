/* AIAE Lead Nurturing — data/systems.js. Owner: package A1.
 * System spines (a System without stage slices; CONTRACT §4.3–4.4). At seed time every spine with seedOnStart !== false
 * is built and fast-forwarded to its seedCheckpoint. The hero (jp-newsletter) is NOT in state on first run: the wizard
 * (template 'jp-newsletter') or any ?at= link creates it.
 * Seed-only fields: seedOnStart, seedCheckpoint, seedState {milestones, gates}, createdOffsetMin, updatedOffsetMin,
 * defaultCheckpoint. metrics holds the numbers every screen must reuse (never hard-code them elsewhere).
 * monitorSeed is a hint for the monitoring package (pending suggestions to show for that system). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var JP_WS = 'ws-jp-digital-sales';
  var IN_WS = 'ws-in-digital-marketing';
  var JP_EMAIL = { id: 'email', label: 'Email', provider: 'Adobe Campaign', tier: 'active' };
  var JP_FUTURE = [{ id: 'line', label: 'LINE', provider: null, tier: 'future', note: 'Future' }, { id: 'sms', label: 'SMS', provider: null, tier: 'future', note: 'Future' }];
  var IN_EMAIL = { id: 'email', label: 'Email', provider: 'Adobe Campaign', tier: 'active' };
  var IN_SMS = { id: 'sms', label: 'SMS', provider: 'SMS provider (confirm in discovery)', tier: 'active' };
  var IN_WHATSAPP = { id: 'whatsapp', label: 'WhatsApp', provider: 'WhatsApp provider (confirm in discovery)', tier: 'active', note: 'Template messages only' };
  var JP_APPROVERS = {
    businessOwner: 'u-aiko', dataOwner: 'u-aiko', designReviewers: ['u-aiko'], securityOwner: 'u-aiko', budgetOwner: 'u-aiko', prReviewer: 'u-aiko', techLead: 'u-aiko', qaLead: 'u-aiko', governanceOwner: 'u-aiko',
    uatTech: 'u-aiko', uatBiz: 'u-aiko', deploymentOwner: 'u-aiko', opsOwner: 'u-aiko', compliance: 'u-aiko'
  };
  var IN_APPROVERS = {
    businessOwner: 'p-priya', dataOwner: 'p-priya', designReviewers: ['p-priya'], securityOwner: 'p-priya', budgetOwner: 'p-priya', prReviewer: 'p-priya', techLead: 'p-priya', qaLead: 'p-priya', governanceOwner: 'p-priya',
    uatTech: 'p-priya', uatBiz: 'p-priya', deploymentOwner: 'p-priya', opsOwner: 'p-priya', compliance: 'p-priya'
  };
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function repo(org, name, id) {
    return { provider: 'azure-repos', org: org, project: 'Lead Nurturing', name: name, defaultBranch: 'main', workBranch: 'aiae/' + id, status: 'not-connected', connectedAt: null };
  }
  var DAY = 24 * 60;

  /* ---------------------------------------------------------------- Japan */
  AIAE.defineSystemSeed({
    id: 'jp-newsletter', workspaceId: JP_WS, market: 'JP', contentRef: 'jp-newsletter', templateId: 'jp-newsletter',
    seedOnStart: false, defaultCheckpoint: 'context.questions', kind: 'new', requesterId: 'u-aiko',
    name: 'Japan Newsletter Subscriber Lead Management System with Consultation Handoff',
    shortName: 'Newsletter → Consultation',
    description: 'Routes newsletter and quote sign-ups into email journeys, emails only people who opted in, and hands engaged leads to advisors. Proof of concept on sample data.',
    goal: 'More completed consultations within the same budget',
    type: 'subscriber-nurture', typeLabel: 'Subscriber lead management system with advisor handoff',
    journeys: ['Newsletter subscriber', 'Consultation request'],
    segments: ['Considering insurance now', 'Life event', 'Asset formation'],
    products: ['Medical insurance', 'Savings / asset formation'],
    leadSources: [
      { id: 'quote', label: 'Newsletter / quote registration', system: 'Oracle T_YEC_QUOTE_MST' },
      { id: 'consult', label: 'Consultation request form', system: 'Oracle T_CONSULT_REQ' }
    ],
    languages: ['Japanese'],
    channels: [clone(JP_EMAIL)].concat(clone(JP_FUTURE)),
    handoff: {
      destination: 'Salesforce (sales / consultation)', note: 'Not connected back in the POC',
      fields: ['Lead ID (QUOTE_NO)', 'Name', 'Email (MAIL_ID)', 'Phone', 'Survey answers', 'Last email clicked', 'Consultation notes', 'Face-to-face flag']
    },
    flow: [
      { id: 'capture', label: 'Newsletter / quote sign-up' },
      { id: 'consent', label: 'Consent check (OPT_IN)' },
      { id: 'routing', label: 'Journey routing' },
      { id: 'nurture', label: 'Email-based lead management system' },
      { id: 'priority', label: 'Priority score' },
      { id: 'handoff', label: 'Advisor handoff' }
    ],
    approvers: clone(JP_APPROVERS),
    repo: repo('metlife-jp-aiae', 'jp-newsletter-nurture', 'jp-newsletter'),
    metrics: {
      files: 6, facts: 38, conflicts: 1, gaps: 10, questions: 12, questionsRequired: 9, questionsOptional: 3,
      checklist: { total: 15, required: 7, recommended: 4, optional: 4, requiredCovered: 6, requiredPartly: 1 },
      aiDocuments: 6, requirements: 8, scenarios: 24, uatCases: 4, filesChanged: 12, sampleLeads: 500,
      firstRun: { passed: 23, total: 24 }, finalRun: { passed: 24, total: 24 }, issueId: 'ISSUE-01', issueLeads: 4,
      funnel: [
        { id: 'captured', label: 'Captured', count: 1240 },
        { id: 'optedIn', label: 'Opted in', count: 930 },
        { id: 'nurture', label: 'In the lead management system', count: 860 },
        { id: 'priority', label: 'Priority score 80+', count: 112 },
        { id: 'handedOff', label: 'Handed to advisors', count: 96 }
      ]
    }
  });

  AIAE.defineSystemSeed({
    id: 'jp-seminar', workspaceId: JP_WS, market: 'JP', contentRef: 'jp-seminar', templateId: null,
    seedCheckpoint: 'data.mapping', createdOffsetMin: -9 * DAY, updatedOffsetMin: -95, kind: 'new', requesterId: 'u-aiko',
    name: 'Japan Brochure & Seminar Applicant Follow-up',
    shortName: 'Brochure & Seminar Follow-up',
    description: 'Follows up brochure requesters and seminar applicants with helpful emails, emails only people who opted in, and passes ready leads to advisors. Proof of concept on sample data.',
    goal: 'More completed consultations within the same budget',
    type: 'applicant-follow-up', typeLabel: 'Applicant follow-up with advisor handoff',
    journeys: ['Brochure requester', 'Seminar applicant'],
    segments: ['Brochure requested', 'Seminar inquiry'],
    products: ['Medical insurance', 'Retirement'],
    leadSources: [
      { id: 'brochure', label: 'Brochure request form', system: 'Oracle T_YEC_QUOTE_MST' },
      { id: 'seminar', label: 'Seminar inquiry', system: 'Oracle T_SEMINAR_CONSULT_REQ' }
    ],
    languages: ['Japanese'],
    channels: [clone(JP_EMAIL)].concat(clone(JP_FUTURE)),
    handoff: { destination: 'Advisor review queue', note: 'Not connected back in the POC', fields: ['Lead ID', 'Name', 'Email', 'Seminar inquiry', 'Brochure requested', 'Last email clicked'] },
    flow: [
      { id: 'capture', label: 'Brochure / seminar inquiry' },
      { id: 'consent', label: 'Consent check (OPT_IN)' },
      { id: 'match', label: 'Match to existing lead' },
      { id: 'nurture', label: 'Follow-up emails' },
      { id: 'priority', label: 'Priority score' },
      { id: 'handoff', label: 'Advisor handoff' }
    ],
    approvers: clone(JP_APPROVERS),
    repo: repo('metlife-jp-aiae', 'jp-seminar-follow-up', 'jp-seminar'),
    metrics: {
      files: 5, facts: 31, conflicts: 2, gaps: 7, questions: 9, questionsRequired: 7, questionsOptional: 2,
      checklist: { total: 15, required: 7, recommended: 4, optional: 4, requiredCovered: 7, requiredPartly: 0 },
      aiDocuments: 6, requirements: 7, scenarios: 18, uatCases: 0, filesChanged: 9, sampleLeads: 300,
      firstRun: { passed: 18, total: 18 }, finalRun: { passed: 18, total: 18 },
      funnel: [
        { id: 'captured', label: 'Captured', count: 480 },
        { id: 'optedIn', label: 'Opted in', count: 372 },
        { id: 'nurture', label: 'In the lead management system', count: 351 },
        { id: 'priority', label: 'Priority score 80+', count: 41 },
        { id: 'handedOff', label: 'Handed to advisors', count: 35 }
      ]
    }
  });

  AIAE.defineSystemSeed({
    id: 'jp-consult', workspaceId: JP_WS, market: 'JP', contentRef: 'jp-consult', templateId: null,
    seedCheckpoint: 'acceptance.approved', createdOffsetMin: -41 * DAY, updatedOffsetMin: -6 * 60, kind: 'new', requesterId: 'u-aiko',
    name: 'Japan Consultation Request Fast-Track',
    shortName: 'Consultation Fast-Track',
    description: 'Moves consultation and web-to-call requests to advisors quickly with a complete handoff summary. Incomplete requests go to a review route first. Running in the Japan POC environment on sample traffic.',
    goal: 'Faster handoff to advisors',
    type: 'consultation-fast-track', typeLabel: 'Consultation fast-track',
    journeys: ['Face-to-face consultation', 'Web-to-call'],
    segments: ['Face-to-face request', 'Call-back request'],
    products: ['Medical insurance', 'Term life'],
    leadSources: [
      { id: 'consult', label: 'Consultation request form', system: 'Oracle T_CONSULT_REQ' },
      { id: 'web2call', label: 'Web-to-call request', system: 'Oracle T_CONSULT_REQ' }
    ],
    languages: ['Japanese'],
    channels: [clone(JP_EMAIL)].concat(clone(JP_FUTURE)),
    handoff: { destination: 'Salesforce (sales / consultation)', note: 'Not connected back in the POC', fields: ['Request ID', 'Name', 'Phone', 'Email (if given)', 'Face-to-face flag', 'Preferred time', 'Memo'] },
    flow: [
      { id: 'capture', label: 'Consultation request' },
      { id: 'consent', label: 'Consent check' },
      { id: 'complete', label: 'Completeness check' },
      { id: 'priority', label: 'Priority + assignment' },
      { id: 'handoff', label: 'Advisor handoff' },
      { id: 'feedback', label: 'Status feedback' }
    ],
    approvers: clone(JP_APPROVERS),
    repo: repo('metlife-jp-aiae', 'jp-consultation-fast-track', 'jp-consult'),
    metrics: {
      files: 5, facts: 27, conflicts: 1, gaps: 6, questions: 8, questionsRequired: 6, questionsOptional: 2,
      checklist: { total: 15, required: 7, recommended: 4, optional: 4, requiredCovered: 7, requiredPartly: 0 },
      aiDocuments: 6, requirements: 6, scenarios: 16, uatCases: 2, filesChanged: 8, sampleLeads: 300,
      firstRun: { passed: 16, total: 16 }, finalRun: { passed: 16, total: 16 },
      medianHandoffMinutes: 42,
      funnel: [
        { id: 'captured', label: 'Requests', count: 420 },
        { id: 'optedIn', label: 'Consent confirmed', count: 398 },
        { id: 'nurture', label: 'Complete records', count: 351 },
        { id: 'priority', label: 'Assigned', count: 340 },
        { id: 'handedOff', label: 'Handed to advisors', count: 332 }
      ]
    },
    monitorSeed: {
      suggestions: [{ id: 'REC-01', kind: 'technical', status: 'pending', title: 'Spread morning confirmation emails over 30 minutes', summary: 'Confirmations queued overnight all send at 08:00 JST when quiet hours end.' }]
    }
  });


  /* ---------------------------------------------------------------- India HERO (FEEDBACK_ROUND3: India-first)
   * One lead nurturing system with many workflows (journeys). NOT in state on first run: the India portfolio starts
   * empty; the wizard (template 'in-lead-nurturing') or any ?at= link creates it. Versions grow as workflows are added. */
  AIAE.defineSystemSeed({
    id: 'in-lead-nurturing', workspaceId: IN_WS, market: 'IN', contentRef: 'in-lead-nurturing', templateId: 'in-lead-nurturing',
    seedOnStart: false, defaultCheckpoint: 'context.questions', kind: 'new', requesterId: 'p-priya', hero: true,
    name: 'India Lead Management System',
    shortName: 'India Lead Management System',
    description: 'One system for PNB MetLife India digital leads: captures and de-duplicates web and campaign leads, checks consent per channel and the do-not-contact list, runs each lead through the right workflow with approved Email, SMS and WhatsApp template messages in English or Hindi, and hands ready leads to sales or the call centre. Pilot on sample data.',
    goal: 'More qualified leads reach sales, faster, within the contact rules',
    type: 'lead-nurturing', typeLabel: 'Lead Management System (multi-workflow)',
    journeys: ['Young professional', 'Life event', 'Senior customer', 'Dormant revival', 'Active buyer', 'Face-to-face consultation', 'Web-to-call'],
    workflows: [
      { id: 'wf-yp', label: 'Young professional', version: 1 }, { id: 'wf-le', label: 'Life event', version: 1 },
      { id: 'wf-senior', label: 'Senior customer', version: 1 }, { id: 'wf-dormant', label: 'Dormant revival', version: 1 },
      { id: 'wf-active', label: 'Active buyer', version: 1 }, { id: 'wf-f2f', label: 'Face-to-face consultation', version: 1 },
      { id: 'wf-w2c', label: 'Web-to-call', version: 1 }
    ],
    segments: ['Young professional (22-35)', 'Life event (marriage, child, new job)', 'Senior customer (55+)', 'Dormant 180+ days', 'Active buyer (quote started)', 'Branch visit request', 'Call-back request'],
    products: ['Term life', 'Medical / health insurance', 'Retirement', 'Savings'],
    leadSources: [
      { id: 'web', label: 'Website / campaign lead forms', system: 'Web lead forms (lead intake)' },
      { id: 'web2call', label: 'Web-to-call and branch visit requests', system: 'Web lead forms (call-back form)' },
      { id: 'history', label: 'Earlier campaign leads (dormant)', system: 'Lead history extract' }
    ],
    languages: ['English', 'Hindi'],
    channels: [clone(IN_EMAIL), clone(IN_SMS), clone(IN_WHATSAPP)],
    handoff: {
      destination: 'Salesforce (sales / call centre)', note: 'Sample connection only in the pilot',
      fields: ['lead_id', 'full_name', 'phone_e164', 'email', 'Workflow', 'Priority score', 'Preferred language', 'Preferred call time', 'Consent per channel']
    },
    flow: [
      { id: 'capture', label: 'Web / campaign lead capture' },
      { id: 'dedupe', label: 'Duplicate check (phone or email)' },
      { id: 'consent', label: 'Consent + do-not-contact check' },
      { id: 'segment', label: 'Workflow routing' },
      { id: 'nurture', label: 'Lead Management System: Email, SMS and WhatsApp' },
      { id: 'priority', label: 'Priority score' },
      { id: 'handoff', label: 'Sales / call-centre handoff' }
    ],
    approvers: clone(IN_APPROVERS),
    repo: repo('pnbmetlife-aiae', 'in-lead-nurturing', 'in-lead-nurturing'),
    metrics: {
      files: 6, facts: 41, conflicts: 1, gaps: 8, questions: 12, questionsRequired: 9, questionsOptional: 3,
      checklist: { total: 10, required: 0, recommended: 6, optional: 4, requiredCovered: 0, requiredPartly: 0 },
      aiDocuments: 6, requirements: 10, scenarios: 30, uatCases: 0, filesChanged: 14, sampleLeads: 600, workflows: 7,
      firstRun: { passed: 29, total: 30 }, finalRun: { passed: 30, total: 30 }, issueId: 'ISSUE-01', issueLeads: 5,
      funnel: [
        { id: 'captured', label: 'Captured', count: 2480 },
        { id: 'optedIn', label: 'Consented', count: 1870 },
        { id: 'nurture', label: 'In a workflow', count: 1720 },
        { id: 'priority', label: 'Priority score 80+', count: 214 },
        { id: 'handedOff', label: 'Handed to sales', count: 188 }
      ]
    }
  });

  /* ---------------------------------------------------------------- India (PNB MetLife) */
  /* The three systems below are kept as content references only. They are NOT seeded into
   * the India workspace any more (FEEDBACK_ROUND3 §3: India portfolio starts empty). */
  AIAE.defineSystemSeed({
    id: 'in-yp-lifeevent', workspaceId: IN_WS, seedOnStart: false, market: 'IN', contentRef: 'in-common', templateId: null,
    seedCheckpoint: 'requirements.review', createdOffsetMin: -6 * DAY, updatedOffsetMin: -3 * 60, kind: 'new', requesterId: 'p-priya',
    seedState: { milestones: { requirements: { reviewed: 1, questionsResolved: 1 } }, gates: { requirements: 'awaiting' } },
    name: 'India Young Professional & Life Event Lead Management System',
    shortName: 'Young Professional & Life Event',
    description: 'The lead management system follows up with consented web and campaign leads in the young professional and life event journeys with approved educational messages, reminds leads who have not finished the survey, and passes ready leads to sales.',
    goal: 'Higher survey completion',
    type: 'journey-nurture', typeLabel: 'Journey-based lead management system with sales handoff',
    journeys: ['Young professional', 'Life event'],
    segments: ['Young professional', 'Life event'],
    products: ['Term life', 'Medical / health insurance'],
    leadSources: [
      { id: 'web', label: 'Website / campaign forms', system: 'Web lead forms' }
    ],
    languages: ['English', 'Hindi'],
    channels: [clone(IN_EMAIL), clone(IN_SMS)],
    handoff: { destination: 'Sales / consultation destination (confirm in discovery)', fields: ['lead_id', 'full_name', 'phone_e164', 'email', 'Journey', 'Priority score', 'Survey answers', 'Consent per channel'] },
    flow: [
      { id: 'capture', label: 'Web / campaign lead capture' },
      { id: 'dedupe', label: 'Duplicate check' },
      { id: 'consent', label: 'Consent + do-not-contact check' },
      { id: 'segment', label: 'Segment' },
      { id: 'nurture', label: 'Lead Management System + survey reminder' },
      { id: 'priority', label: 'Priority check' },
      { id: 'handoff', label: 'Handoff to sales' }
    ],
    approvers: clone(IN_APPROVERS),
    repo: repo('pnbmetlife-aiae', 'in-young-professional-life-event', 'in-yp-lifeevent'),
    metrics: {
      files: 5, facts: 33, conflicts: 1, gaps: 8, questions: 11, questionsRequired: 8, questionsOptional: 3,
      checklist: { total: 15, required: 6, recommended: 6, optional: 3, requiredCovered: 6, requiredPartly: 0 },
      aiDocuments: 6, requirements: 8, scenarios: 22, uatCases: 0, filesChanged: 11, sampleLeads: 400,
      firstRun: { passed: 22, total: 22 }, finalRun: { passed: 22, total: 22 },
      funnel: [
        { id: 'captured', label: 'Captured', count: 2150 },
        { id: 'optedIn', label: 'Consented', count: 1610 },
        { id: 'nurture', label: 'In the lead management system', count: 1495 },
        { id: 'priority', label: 'Priority score 80+', count: 188 },
        { id: 'handedOff', label: 'Handed to sales', count: 162 }
      ]
    }
  });

  AIAE.defineSystemSeed({
    id: 'in-web2call', workspaceId: IN_WS, seedOnStart: false, market: 'IN', contentRef: 'in-web2call', templateId: null,
    seedCheckpoint: 'test.issue', createdOffsetMin: -18 * DAY, updatedOffsetMin: -50, kind: 'new', requesterId: 'p-priya',
    name: 'India Web-to-Call & Face-to-Face Fast-Track',
    shortName: 'Web-to-Call Fast-Track',
    description: 'Moves active buyers, web-to-call and face-to-face consultation requests to sales quickly with a complete handoff record. Incomplete records go to a review route first. People make the calls.',
    goal: 'Faster handoff to advisors / sales',
    type: 'consultation-fast-track', typeLabel: 'Consultation fast-track',
    journeys: ['Active buyer', 'Web-to-call', 'Face-to-face consultation'],
    segments: ['Active buyer', 'Call-back request', 'Face-to-face request'],
    products: ['Term life', 'Retirement'],
    leadSources: [
      { id: 'web2call', label: 'Web-to-call request', system: 'Web lead forms' },
      { id: 'consult', label: 'Consultation request form', system: 'Web lead forms' }
    ],
    languages: ['English', 'Hindi'],
    channels: [clone(IN_EMAIL), clone(IN_SMS)],
    handoff: { destination: 'Sales / consultation destination (confirm in discovery)', fields: ['lead_id', 'full_name', 'phone_e164', 'Preferred call time', 'Product interest', 'Lead history', 'Consent per channel'] },
    flow: [
      { id: 'capture', label: 'Consultation / web-to-call request' },
      { id: 'consent', label: 'Consent check' },
      { id: 'complete', label: 'Completeness check' },
      { id: 'priority', label: 'Priority + assignment' },
      { id: 'handoff', label: 'Sales / advisor handoff' },
      { id: 'feedback', label: 'Status feedback' }
    ],
    approvers: clone(IN_APPROVERS),
    repo: repo('pnbmetlife-aiae', 'in-web-to-call-fast-track', 'in-web2call'),
    metrics: {
      files: 4, facts: 29, conflicts: 1, gaps: 6, questions: 10, questionsRequired: 8, questionsOptional: 2,
      checklist: { total: 15, required: 6, recommended: 6, optional: 3, requiredCovered: 6, requiredPartly: 0 },
      aiDocuments: 6, requirements: 9, scenarios: 26, uatCases: 0, filesChanged: 14, sampleLeads: 400,
      firstRun: { passed: 25, total: 26 }, finalRun: { passed: 26, total: 26 }, issueId: 'ISSUE-01', issueLeads: 6,
      funnel: [
        { id: 'captured', label: 'Requests', count: 640 },
        { id: 'optedIn', label: 'Consent confirmed', count: 602 },
        { id: 'nurture', label: 'Complete records', count: 548 },
        { id: 'priority', label: 'Assigned', count: 530 },
        { id: 'handedOff', label: 'Handed to sales', count: 511 }
      ]
    }
  });

  AIAE.defineSystemSeed({
    id: 'in-senior-dormant', workspaceId: IN_WS, seedOnStart: false, market: 'IN', contentRef: 'in-senior-dormant', templateId: null,
    seedCheckpoint: 'acceptance.approved', createdOffsetMin: -56 * DAY, updatedOffsetMin: -2 * 60, kind: 'new', requesterId: 'p-priya',
    name: 'India Senior Customer & Dormant Lead Revival',
    shortName: 'Senior & Dormant Revival',
    description: 'The lead management system re-engages leads that have gone quiet and follows up with senior customers at longer intervals. Consent, opt-out and do-not-contact are checked again before every revival message.',
    goal: 'Re-engage dormant leads',
    type: 'dormant-revival', typeLabel: 'Lead management system for dormant revival and senior customers',
    journeys: ['Senior customer', 'Dormant revival'],
    segments: ['Senior customer', 'Dormant 180+ days'],
    products: ['Retirement', 'Medical / health insurance'],
    leadSources: [
      { id: 'web', label: 'Website / campaign forms', system: 'Web lead forms' },
      { id: 'other', label: 'Earlier campaign leads', system: 'Lead history (confirm in discovery)' }
    ],
    languages: ['English', 'Hindi'],
    channels: [clone(IN_EMAIL), clone(IN_SMS), clone(IN_WHATSAPP)],
    handoff: { destination: 'Sales / consultation destination (confirm in discovery)', fields: ['lead_id', 'full_name', 'phone_e164', 'Preferred language', 'Last reply', 'Consent per channel'] },
    flow: [
      { id: 'select', label: 'Select dormant / senior leads' },
      { id: 'consent', label: 'Consent + do-not-contact recheck' },
      { id: 'segment', label: 'Language + segment' },
      { id: 'nurture', label: 'Revival message from the lead management system' },
      { id: 'track', label: 'Track replies + unsubscribes' },
      { id: 'handoff', label: 'Handoff or archive' }
    ],
    approvers: clone(IN_APPROVERS),
    repo: repo('pnbmetlife-aiae', 'in-senior-dormant-revival', 'in-senior-dormant'),
    metrics: {
      files: 5, facts: 35, conflicts: 2, gaps: 7, questions: 10, questionsRequired: 7, questionsOptional: 3,
      checklist: { total: 15, required: 6, recommended: 6, optional: 3, requiredCovered: 6, requiredPartly: 0 },
      aiDocuments: 6, requirements: 9, scenarios: 25, uatCases: 0, filesChanged: 13, sampleLeads: 400,
      firstRun: { passed: 24, total: 25 }, finalRun: { passed: 25, total: 25 },
      funnel: [
        { id: 'captured', label: 'Selected', count: 3400 },
        { id: 'optedIn', label: 'Consent rechecked', count: 2210 },
        { id: 'nurture', label: 'Messaged', count: 2050 },
        { id: 'priority', label: 'Replied', count: 236 },
        { id: 'handedOff', label: 'Handed to sales', count: 74 }
      ]
    },
    monitorSeed: {
      suggestions: [{ id: 'REC-01', kind: 'business', status: 'pending', title: 'Send revival messages in Hindi to leads who prefer Hindi', summary: 'Leads who chose Hindi replied less often to English messages. Needs Business Owner approval (and Compliance, because outreach wording changes).' }]
    }
  });
})();
