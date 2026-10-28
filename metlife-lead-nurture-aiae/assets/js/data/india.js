/* AIAE Lead Nurturing — data/india.js. India-first demo (docs/design/FEEDBACK_ROUND3.md, HERO_SPEC §12).
 * Content for the India hero system 'in-lead-nurturing' ("India Lead Nurturing System"): one lead nurturing system with
 * seven workflows (journeys) inside it, versions as workflows are added. Everything here is registered with
 * AIAE.defineDocuments / AIAE.defineContent and keyed by 'in-lead-nurturing', so it merges on top of the India base
 * library 'in-common' (AIAE.content resolves in-common ← in-lead-nurturing). Pages that are still being built
 * (requirements, data, go-live, operations, change) pick up their stage keys from here when they arrive.
 * Registration only, no DOM. Fictional sample personas and sample data only. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var REF = 'in-lead-nurturing';
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function base(stage) { return (AIAE.registry.content['in-common'] || {})[stage] || {}; }

  /* ================================================================ workflow catalogue (systems.html, wizard, explorer) */
  /* Discovery candidates only. Segments, systems, service targets and release scope remain proposals until approved. */
  var WORKFLOWS = [
    { id: 'wf-yp', label: 'Young professional', icon: 'user', who: 'Proposed: leads aged 22-35 who asked about term cover; confirm in discovery', what: 'Proposed short explainers, an approved external quote link and a survey reminder.', channels: 'Email · WhatsApp', version: 1 },
    { id: 'wf-le', label: 'Life event', icon: 'sparkles', who: 'Leads who reported marriage, a new child or a new job', what: 'Messages matched to the life event, sent in English or Hindi.', channels: 'Email · WhatsApp · SMS', version: 1 },
    { id: 'wf-senior', label: 'Senior customer', icon: 'users', who: 'Leads aged 55 and over', what: 'Slower cadence (5 days between messages), larger text and Hindi by default when chosen.', channels: 'Email · SMS', version: 2 },
    { id: 'wf-dormant', label: 'Dormant revival', icon: 'refresh', who: 'Leads with no activity for 180 days', what: 'Consent is rechecked first; at most one revival message a month, twice.', channels: 'Email · WhatsApp', version: 2 },
    { id: 'wf-active', label: 'Active buyer', icon: 'target', who: 'Leads who started a quote or premium calculation', what: 'A reminder to finish the quote and a fast route to sales at priority 80.', channels: 'Email · WhatsApp', version: 1 },
    { id: 'wf-f2f', label: 'Face-to-face consultation', icon: 'calendar', who: 'Leads who asked to meet an advisor at a branch', what: 'Branch appointment confirmation and a handoff to the call centre to fix the slot.', channels: 'SMS · WhatsApp', version: 1 },
    { id: 'wf-w2c', label: 'Web-to-call', icon: 'phone', who: 'Leads who pressed "Call me back" on the website', what: 'Proposed 30-minute operating target inside the approved contact window; confirm capacity and next-slot handling in discovery.', channels: 'SMS · WhatsApp', version: 1 }
  ];
  AIAE.defineContent(REF, 'workflows', {
    title: 'Workflows you can include in your system',
    intro: 'Your India Lead Nurturing System is one system. These seven workflow candidates came from the supplied artifacts. Confirm scope, segments, channels and release sequencing during discovery.',
    list: WORKFLOWS,
    versions: [
      { v: 1, label: 'Proposed Version 1', workflows: ['wf-yp', 'wf-le', 'wf-active', 'wf-f2f', 'wf-w2c'], note: 'Candidate first release; confirm integrations, templates and capacity in discovery.' },
      { v: 2, label: 'Proposed later version', workflows: ['wf-senior', 'wf-dormant'], note: 'Candidate later scope after template and Compliance decisions.' }
    ]
  });

  /* ================================================================ sample documents */
  AIAE.defineDocuments([
    {
      id: 'doc-inl-brd', name: 'PNBMetLife_Lead_Nurturing_BRD_v1.0.docx', short: 'Lead nurturing BRD v1.0', kind: 'brd', bytes: 212992, market: 'IN',
      sections: [
        { id: 's1', title: '1. Purpose', body: 'Build one lead nurturing system for PNB MetLife India digital leads. It should move more qualified leads to sales, faster, within the contact rules. Pilot in the India AIAE instance; all times in IST.' },
        { id: 's2', title: '2. Workflows in scope', body: 'The system holds seven workflows: young professional, life event, senior customer, dormant revival, active buyer, face-to-face consultation and web-to-call. Version 1 should cover the workflows with approved templates; the rest follow in later versions.' },
        { id: 's3', title: '3. Candidate lead sources', body: 'The brief proposes website landing pages, Google and Meta campaign forms, and the "Call me back" form. Confirm systems, owners and access in discovery.' },
        { id: 's4', title: '4. Proposed handoff', body: 'The brief proposes a score threshold and Salesforce/call-centre destinations. Confirm queue names, ownership, fields and service targets in discovery.' },
        { id: 's5', title: '5. Candidate success measures', body: 'Survey completion, time from lead to first sales contact, performance against the proposed 30-minute call-back target, and unsubscribe rate per channel. Baselines and targets require discovery approval.' }
      ]
    },
    {
      id: 'doc-inl-workflows', name: 'IN_Workflows_and_Segments_v3.xlsx', short: 'Workflows sheet v3', kind: 'spreadsheet', bytes: 96256, market: 'IN',
      sections: [
        { id: 's1', title: 'Segments', body: 'Young professional: age 22-35 and product_interest term. Life event: survey_life_event is marriage, new child or new job. Senior customer: age 55 and over. Active buyer: quote started in the last 7 days.' },
        { id: 's2', title: 'Cadence', body: 'At most 3 follow-ups per workflow, at least 2 days apart. Senior customer: at least 5 days apart. The survey reminder goes only to leads with an incomplete survey.' },
        { id: 's3', title: 'Web-to-call', body: 'The artifact proposes a 30-minute daytime call-back target. Queue capacity, approved contact hours and next-slot messaging must be confirmed in discovery.' },
        { id: 's4', title: 'Dormant revival', body: 'Leads with no activity for 180 days are dormant. Recheck consent before any revival message; at most one revival message a month, and stop after two.' }
      ]
    },
    {
      id: 'doc-inl-consent', name: 'IN_Consent_DND_Contact_Rules.pdf', short: 'Consent, DND and contact rules', kind: 'pdf', bytes: 327680, market: 'IN',
      sections: [
        { id: 's1', title: '1. Consent per channel', body: 'Consent is recorded per channel: Email, SMS and WhatsApp template messages. A message may go on a channel only when consent for that channel is active.' },
        { id: 's2', title: '2. Do-not-contact', body: 'Every number is checked against the do-not-contact (DND) list before each message. Opt-out on one channel stops that channel at once. India privacy and telecom rules apply; confirm with Compliance.' },
        { id: 's3', title: '3. Contact window', body: 'Messages only between 09:00 and 21:00 IST (proposed). WhatsApp uses approved template messages only; no free-text marketing.' }
      ]
    },
    {
      id: 'doc-inl-fields', name: 'IN_Lead_Intake_Fields.csv', short: 'Lead intake fields', kind: 'spreadsheet', bytes: 4096, market: 'IN',
      sections: [
        { id: 's1', title: 'Fields', body: 'lead_id, full_name, email, phone_e164, source, product_interest, survey_life_event, consent_active, consent_timestamp, channel_pref, preferred_language, callback_requested, branch_city' },
        { id: 's2', title: 'Notes', body: 'consent_active is a single flag on the web form. Per-channel consent lives in the consent store. Older records store consent_active as the text yes.' }
      ]
    },
    {
      id: 'doc-inl-templates', name: 'IN_Approved_Templates_EN_HI.xlsx', short: 'Approved templates (EN/HI)', kind: 'spreadsheet', bytes: 61440, market: 'IN',
      sections: [
        { id: 's1', title: 'English', body: 'Approved: 9 email templates, 6 SMS templates and 7 WhatsApp template messages (one welcome per workflow).' },
        { id: 's2', title: 'Hindi', body: 'Approved: 9 email templates and 7 WhatsApp template messages. Hindi SMS templates are still with Compliance for approval.' }
      ]
    },
    {
      id: 'doc-inl-workshop', name: 'IN_Discovery_Workshop_Notes_2026-09.docx', short: 'Discovery workshop notes', kind: 'notes', bytes: 49152, market: 'IN',
      sections: [
        { id: 's1', title: 'Attendees', body: 'Priya Sharma (Digital Marketing), Arjun Mehta (Customer Data), Kavya Reddy (Campaigns), Sanjay Kulkarni (Compliance). Mumbai, 18 Sep 2026.' },
        { id: 's2', title: 'WhatsApp timing', body: 'Kavya: customers complain about late messages; no WhatsApp after 20:00.' },
        { id: 's3', title: 'Duplicates', body: 'The same person often submits the term form and the call-back form with different emails. phone_e164 is the better match key.' },
        { id: 's4', title: 'Version proposal', body: 'Workshop proposal: start with five workflows and consider senior customer and dormant revival later. Final scope requires approval.' }
      ]
    },
    {
      id: 'doc-inl-dnc', name: 'IN_DND_List_Format.txt', short: 'DND list format', kind: 'notes', bytes: 2048, market: 'IN',
      sections: [{ id: 's1', title: 'Format', body: 'Daily file of phone_e164 numbers on the do-not-contact list, refreshed at 06:00 IST. Sample rows only.' }]
    },
    {
      id: 'doc-inl-sf-fields', name: 'IN_Salesforce_Sales_Queue_Fields.csv', short: 'Sales queue fields', kind: 'spreadsheet', bytes: 3072, market: 'IN',
      sections: [{ id: 's1', title: 'Fields', body: 'lead_id, full_name, phone_e164, email, workflow, priority_score, preferred_language, preferred_call_time, consent_email, consent_sms, consent_whatsapp' }]
    }
  ]);

  /* ================================================================ context (wizard checklist, understanding, conversation, package) */
  function q(id, topic, text, why, required, options, extra) {
    var o = { id: id, topic: topic, text: text, why: why, required: required, options: options };
    Object.keys(extra || {}).forEach(function (k) { o[k] = extra[k]; });
    return o;
  }
  function op(value, label, panel) { return { value: value, label: label, panel: panel || label }; }
  function cite(docId, section, quote) { return { docId: docId, section: section, quote: quote }; }

  AIAE.defineContent(REF, 'context', {
    /* Wizard step 1: simplified, three groups, no Required/Recommended levels (FEEDBACK_ROUND3 §5-6). */
    startGroups: [
      { id: 'brief', label: 'Brief and conversations', items: [
        { id: 'brd', label: 'Brief, BRD or written request', why: 'The goal, the workflows and who receives ready leads.', level: 'optional', icon: 'file-text' },
        { id: 'notes', label: 'Meeting notes, transcripts or chats', why: 'Decisions made outside the BRD.', level: 'optional', icon: 'comment' }
      ] },
      { id: 'workflow', label: 'Workflows and messages', items: [
        { id: 'journeys', label: 'Workflows and segments', why: 'Who gets which messages, and when.', level: 'optional', icon: 'route' },
        { id: 'templates', label: 'Approved message templates', why: 'Email, SMS and WhatsApp wording in English and Hindi.', level: 'optional', icon: 'mail' }
      ] },
      { id: 'data', label: 'Data and rules', items: [
        { id: 'fields', label: 'Data sources and field lists', why: 'Lets AIAE map every field.', level: 'optional', icon: 'database' },
        { id: 'consent', label: 'Consent, DND and contact rules', why: 'Become safety rules and tests.', level: 'optional', icon: 'shield' }
      ] }
    ],
    covers: { 'doc-inl-brd': ['brd'], 'doc-inl-workflows': ['journeys'], 'doc-inl-consent': ['consent'], 'doc-inl-fields': ['fields'], 'doc-inl-templates': ['templates'], 'doc-inl-workshop': ['notes'] },
    sampleDocs: { brd: 'doc-inl-brd', journeys: 'doc-inl-workflows', consent: 'doc-inl-consent', fields: 'doc-inl-fields', templates: 'doc-inl-templates', notes: 'doc-inl-workshop' },
    setup: {
      scenarios: ['Young professional', 'Life event', 'Senior customer', 'Dormant revival', 'Active buyer', 'Face-to-face consultation', 'Web-to-call'],
      handoff: [
        { id: 'salesforce', label: 'Salesforce sales queue', destination: 'Salesforce (sales / call centre)' },
        { id: 'callcentre', label: 'Call-centre queue', destination: 'Call-centre queue (web-to-call and branch visits)' },
        { id: 'other', label: 'Other destination', destination: 'Other sales destination (confirm in discovery)' }
      ],
      goals: ['More qualified leads reach sales, faster, within the contact rules', 'Higher survey completion', 'Faster call-backs', 'Re-engage dormant leads'],
      kpis: ['Survey completion', 'Time to sales', 'Performance against proposed call-back target', 'Unsubscribe rate'],
      flowLabels: { capture: 'Web / campaign lead capture', consent: 'Consent + do-not-contact check', routing: 'Workflow routing', nurture: 'Email, SMS, WhatsApp nurture', priority: 'Priority score', handoff: 'Sales / call-centre handoff' }
    },

    files: [
      { docId: 'doc-inl-brd', itemId: 'brd', facts: 12, steps: 'Reading 11 pages' },
      { docId: 'doc-inl-workflows', itemId: 'journeys', facts: 10, steps: 'Reading 4 sheets, 7 workflows' },
      { docId: 'doc-inl-consent', itemId: 'consent', facts: 7, steps: 'Reading 6 pages' },
      { docId: 'doc-inl-fields', itemId: 'fields', facts: 4, steps: 'Reading 13 fields' },
      { docId: 'doc-inl-templates', itemId: 'templates', facts: 4, steps: 'Reading 38 templates in 2 languages' },
      { docId: 'doc-inl-workshop', itemId: 'notes', facts: 4, steps: 'Reading 4 pages' }
    ],
    lead: 'The documents propose a lead nurturing system that moves consented leads from capture to sales or the call centre. Workflow scope and contact rules need confirmation.',
    topics: [
      { id: 'goal', title: 'Goal & measures', icon: 'target', facts: [
        { id: 'f-goal', text: 'Goal: more qualified leads reach sales, faster, within the contact rules.', cite: cite('doc-inl-brd', 's1', 'move more qualified leads to sales, faster, within the contact rules') },
        { id: 'f-measures', text: 'Proposed measures: survey completion, time to first sales contact, performance against the call-back target and unsubscribe rate; confirm baselines in discovery.', cite: cite('doc-inl-brd', 's5', 'candidate success measures') }
      ] },
      { id: 'journeys', title: 'Workflows', icon: 'route', facts: [
        { id: 'f-seven', text: 'Seven candidate workflows are listed in the brief; they are not all confirmed for the first release.', cite: cite('doc-inl-brd', 's2', 'The system holds seven workflows') },
        { id: 'f-v1', text: 'Proposed Version 1: young professional, life event, active buyer, branch consultation and web-to-call. Senior customer and dormant revival are later candidates.', cite: cite('doc-inl-workshop', 's4', 'version proposal') },
        { id: 'f-segments', text: 'Segments use age, product interest, life event and quote activity.', cite: cite('doc-inl-workflows', 's1', 'Young professional: age 22-35') },
        { id: 'f-dormant', text: 'Dormant after 180 days; consent rechecked before any revival message.', cite: cite('doc-inl-workflows', 's4', 'Recheck consent before any revival message') }
      ] },
      { id: 'data', title: 'Data sources', icon: 'database', facts: [
        { id: 'f-sources', text: 'Candidate sources are landing pages, Google and Meta campaign forms and the "Call me back" form; connections require discovery confirmation.', cite: cite('doc-inl-brd', 's3', 'candidate lead sources') },
        { id: 'f-flag', text: 'The web form has one consent_active flag; per-channel consent lives in the consent store.', cite: cite('doc-inl-fields', 's2', 'consent_active is a single flag on the web form'), gap: true },
        { id: 'f-match', text: 'phone_e164 is the better match key than email.', cite: cite('doc-inl-workshop', 's3', 'phone_e164 is the better match key') }
      ] },
      { id: 'channels', title: 'Channels & languages', icon: 'mail', facts: [
        { id: 'f-channels', text: 'Email (Adobe Campaign), SMS and WhatsApp template messages only.', cite: cite('doc-inl-consent', 's3', 'WhatsApp uses approved template messages only') },
        { id: 'f-hindi-sms', text: 'Hindi SMS templates are not approved yet.', cite: cite('doc-inl-templates', 's2', 'Hindi SMS templates are still with Compliance'), gap: true }
      ] },
      { id: 'consent', title: 'Consent & contact rules', icon: 'shield', facts: [
        { id: 'f-perchannel', text: 'Consent is checked per channel before every message.', cite: cite('doc-inl-consent', 's1', 'Consent is recorded per channel') },
        { id: 'f-dnd', text: 'Every number is checked against the DND list before each message.', cite: cite('doc-inl-consent', 's2', 'checked against the do-not-contact (DND) list') },
        { id: 'f-window', text: 'Contact window 09:00-21:00 IST (proposed).', cite: cite('doc-inl-consent', 's3', 'between 09:00 and 21:00 IST'), conflict: true },
        { id: 'f-cadence', text: 'At most 3 follow-ups per workflow, at least 2 days apart. The proposed senior workflow uses a 5-day interval.', cite: cite('doc-inl-workflows', 's2', 'At most 3 follow-ups per workflow') }
      ] },
      { id: 'handoff', title: 'Handoff', icon: 'hand-off', facts: [
        { id: 'f-handoff80', text: 'The brief proposes score 80 and a Salesforce sales queue; confirm the threshold and destination in discovery.', cite: cite('doc-inl-brd', 's4', 'proposed handoff') },
        { id: 'f-callback', text: 'Web-to-call has a proposed 30-minute daytime target; confirm queue capacity and service ownership in discovery.', cite: cite('doc-inl-workflows', 's3', '30-minute daytime call-back target') }
      ] },
      { id: 'tests', title: 'Tests', icon: 'flask', facts: [
        { id: 'f-tests', text: 'No existing test cases; AIAE proposes them from the requirements.', cite: { label: 'Not in your documents', kind: 'assumption' } }
      ] }
    ],
    conflict: {
      title: 'Two sources disagree about late WhatsApp messages',
      a: { docId: 'doc-inl-consent', section: 's3', quote: 'Messages only between 09:00 and 21:00 IST (proposed).' },
      b: { docId: 'doc-inl-workshop', section: 's2', quote: 'no WhatsApp after 20:00' }
    },
    gaps: ['The web form carries one consent flag for every channel', 'Hindi SMS templates are not approved yet'],
    safety: null,
    stillNeed: [
      { id: 'sn-dnd', label: 'DND list format', why: 'Lets AIAE plan the check before every message.', docId: 'doc-inl-dnc' },
      { id: 'sn-sf-fields', label: 'Salesforce sales queue fields', why: 'Confirms what sales receives.', docId: 'doc-inl-sf-fields' },
      { id: 'sn-hindi-sms', label: 'Hindi SMS templates', why: 'Until approved, Hindi SMS shows "Not approved" in the prototype.' },
      { id: 'sn-callcentre', label: 'Call-centre hours and queue name', why: 'Decides when web-to-call requests are called back.' },
      { id: 'sn-kpi', label: 'Pilot KPI baseline', why: 'Monitoring compares results with it.' },
      { id: 'sn-samples', label: 'Sample lead records (sample data only)', why: 'Lets AIAE check data readiness.' }
    ],
    readyCovered: ['sn-dnd', 'sn-sf-fields'],

    questions: [
      q('q1', 'Goal & measures', 'I read your 6 files. I understand the goal as: one system that moves more qualified leads to sales, faster, within the contact rules, using seven workflows. Is that right, and which result matters most?',
        'Every requirement and test traces back to this goal.', true,
        [op('time', 'Yes, time to first sales contact', 'Time to first sales contact'), op('survey', 'Yes, survey completion', 'Survey completion'), op('callback', 'Yes, performance against the proposed call-back target', 'Proposed call-back target')],
        { type: 'choice', panel: 'goal', answer: 'time', reply: 'Got it. The goal is confirmed and measured by time to first sales contact.', cites: [cite('doc-inl-brd', 's1')] }),
      q('q2', 'Consent & contact rules', 'Your contact rules allow messages 09:00-21:00 IST, but the workshop notes say "no WhatsApp after 20:00". Which applies to WhatsApp?',
        'The contact window becomes a safety rule and a test. Late messages are a complaint and compliance risk.', true,
        [op('21', '09:00-21:00 IST for every channel (rules document)', '09:00-21:00 IST, all channels (proposed)'), op('20', 'WhatsApp until 20:00 IST, others until 21:00', 'WhatsApp 09:00-20:00 IST, others 09:00-21:00 (proposed)'), op('ask', 'Ask Compliance, keep as an open question', 'Open question for Compliance')],
        { type: 'conflict', panel: 'window', answer: '20', reply: 'Got it. WhatsApp stops at 20:00 IST; Email and SMS keep 09:00-21:00 IST (proposed). I will mark it for Sanjay Kulkarni (Compliance) to confirm.',
          conflict: { a: { docId: 'doc-inl-consent', section: 's3', quote: 'Messages only between 09:00 and 21:00 IST (proposed).' }, b: { docId: 'doc-inl-workshop', section: 's2', quote: 'no WhatsApp after 20:00' } } }),
      q('q3', 'Workflows', 'Your system can hold seven workflows. Which should Version 1 include? The others stay ready for a later version.',
        'Sets the scope of Version 1. Each workflow you add later creates a new version.', true,
        [op('yp', 'Young professional'), op('le', 'Life event'), op('active', 'Active buyer'), op('f2f', 'Face-to-face consultation'), op('w2c', 'Web-to-call'), op('senior', 'Senior customer'), op('dormant', 'Dormant revival')],
        { type: 'multi', panel: 'journeys', answer: 'yp|le|active|f2f|w2c', reply: 'Got it. The draft scope proposes five workflows. Senior customer and dormant revival remain later candidates until approved.', cites: [cite('doc-inl-workshop', 's4')] }),
      q('q4', 'Consent & contact rules', 'The web form has one consent_active flag, but your rules need consent per channel. Where should per-channel consent come from?',
        'No message on a channel without consent for that channel.', true,
        [op('store', 'The consent store, per channel (recommended)', 'Consent store, per channel'), op('form', 'The form flag for every channel', 'Form flag for all channels'), op('ask', 'Not sure, log it', 'Open question')],
        { type: 'choice', panel: 'consent', answer: 'store', reply: 'Got it. Consent comes from the consent store, per channel. The form flag only starts the record.', cites: [cite('doc-inl-fields', 's2')] }),
      q('q5', 'Consent & contact rules', 'Check the DND list before every message, or once a day?',
        'Do-not-contact is a pilot test area.', true,
        [op('every', 'Before every message (recommended)', 'Before every message'), op('daily', 'Once a day at 06:00 IST', 'Daily at 06:00 IST')],
        { type: 'choice', panel: 'dnd', answer: 'every', reply: 'Got it. The DND list is checked before every message.', cites: [cite('doc-inl-consent', 's2')] }),
      q('q6', 'Consent & contact rules', 'How many follow-ups per workflow, and how far apart? The workflows sheet says 3, at least 2 days apart, and 5 days for senior customers.',
        'Follow-up limits stay fixed even when monitoring suggests changes.', true,
        [op('3x2', '3 follow-ups, 2 days apart (5 for seniors)', '3 follow-ups, 2 days apart (5 for seniors)'), op('2x3', '2 follow-ups, 3 days apart', '2 follow-ups, 3 days apart')],
        { type: 'choice', panel: 'followups', answer: '3x2', reply: 'Got it. At most 3 follow-ups per workflow, 2 days apart, and 5 days apart for senior customers.', cites: [cite('doc-inl-workflows', 's2')] }),
      q('q7', 'Workflows', 'The source proposes a 30-minute daytime call-back target. What should happen to a request at 22:40 IST, subject to confirmed queue capacity and contact policy?',
        'Records a discovery proposal; it does not create a customer promise.', true,
        [op('sms', 'SMS confirming the first slot next morning (09:30 IST)', 'SMS + first slot next morning'), op('queue', 'Queue silently for the morning', 'Queued for the morning')],
        { type: 'choice', panel: 'callback', answer: 'sms', reply: 'Got it. Late requests get an SMS confirming the 09:30 IST slot the next morning.', cites: [cite('doc-inl-workflows', 's3')] }),
      q('q8', 'Handoff', 'Leads at priority score 80 go to the Salesforce sales queue, and web-to-call and branch requests go straight to the call centre. Keep both?',
        'The threshold decides who reaches sales. The score is rule-based and every change is explained.', true,
        [op('80', 'Keep 80, call centre for requests', 'Score 80 to sales; requests to call centre'), op('70', 'Use 70', 'Score 70 to sales')],
        { type: 'choice', panel: 'score', answer: '80', reply: 'Got it. Handoff at priority score 80 (rule-based) to sales; call-back and branch requests go straight to the call centre.', cites: [cite('doc-inl-brd', 's4')] }),
      q('q9', 'Data sources', 'The same person often submits the term form and the call-back form with different emails. How should we spot them?',
        'Duplicates mean double messages and two sales calls.', true,
        [op('phone', 'phone_e164 first, then email', 'phone_e164, then email'), op('email', 'Email only', 'Email only')],
        { type: 'choice', panel: 'identity', answer: 'phone', reply: 'Got it. The same person is matched by phone_e164 first, then email.', cites: [cite('doc-inl-workshop', 's3')] }),
      q('q10', 'Channels & messages', 'Hindi SMS templates are not approved yet. Continue with placeholder Hindi SMS marked "Not approved", or send SMS in English until they arrive?',
        'Messages must use approved wording. Placeholders are never shown as approved.', false,
        [op('placeholder', 'Placeholders marked "Not approved"', 'Hindi SMS placeholders (not approved)'), op('english', 'English SMS until approved', 'English SMS until Hindi is approved')],
        { type: 'choice', panel: 'templates', answer: 'placeholder', reply: 'Got it. Hindi SMS uses placeholder wording marked "Not approved" until Compliance approves it.' }),
      q('q11', 'Workflows', 'For dormant revival in Version 2: at most one message a month and stop after two. Keep that?',
        'Keeps dormant leads from being over-contacted.', false,
        [op('keep', 'Keep: monthly, stop after two', 'Monthly, stop after two'), op('later', 'Decide in Version 2', 'Decide in Version 2')],
        { type: 'choice', panel: 'dormant', answer: 'keep', reply: 'Got it. Dormant revival: consent recheck, one message a month, stop after two.', cites: [cite('doc-inl-workflows', 's4')] }),
      q('q12', 'Success measures', 'Which measures should the pilot report?',
        'Monitoring compares results with a baseline.', false,
        [op('time', 'Time to first sales contact'), op('callback', 'Performance against proposed call-back target'), op('survey', 'Survey completion'), op('unsub', 'Unsubscribe rate per channel')],
        { type: 'multi', panel: 'measures', answer: 'time|callback|unsub', reply: 'Got it. I will report those measures against the pilot baseline.' })
    ],
    panel: [
      { id: 'market', title: 'Market & language', items: [
        { id: 'market', label: 'Market', value: 'India · Pilot (sample data) · IST', source: 'file', doc: 'doc-inl-brd', conf: 'high' },
        { id: 'language', label: 'Languages', value: 'English, Hindi', source: 'file', doc: 'doc-inl-templates', conf: 'high' },
        { id: 'goal', label: 'Goal measured by', value: null, q: 'q1' }
      ] },
      { id: 'journeys', title: 'Workflows', items: [
        { id: 'journeys', label: 'Proposed Version 1', value: null, q: 'q3' },
        { id: 'callback', label: 'Late web-to-call', value: null, q: 'q7' },
        { id: 'dormant', label: 'Dormant revival', value: null, q: 'q11' }
      ] },
      { id: 'sources', title: 'Lead sources', items: [
        { id: 'web', label: 'Sources', value: 'Landing pages, Google and Meta forms, call-back form', source: 'file', doc: 'doc-inl-brd', conf: 'high' },
        { id: 'identity', label: 'Same person', value: null, q: 'q9' }
      ] },
      { id: 'consent', title: 'Consent & contact rules', items: [
        { id: 'consent', label: 'Consent', value: null, q: 'q4' },
        { id: 'dnd', label: 'Do-not-contact', value: null, q: 'q5' },
        { id: 'window', label: 'Contact window', value: null, q: 'q2' },
        { id: 'followups', label: 'Follow-ups', value: null, q: 'q6' }
      ] },
      { id: 'channels', title: 'Channels & messages', items: [
        { id: 'channels', label: 'Channels', value: 'Email (Adobe Campaign), SMS, WhatsApp template messages', source: 'file', doc: 'doc-inl-consent', conf: 'high' },
        { id: 'templates', label: 'Hindi SMS', value: null, q: 'q10' }
      ] },
      { id: 'priority', title: 'Priority & handoff', items: [{ id: 'score', label: 'Handoff', value: null, q: 'q8' }] },
      { id: 'measures', title: 'Success measures', items: [{ id: 'measures', label: 'Report', value: null, q: 'q12' }] }
    ],
    package: [
      { id: 'art-context-summary', kind: 'context-summary', title: 'Context summary', icon: 'file-text', approverRole: 'dataOwner',
        purpose: 'What AIAE understood, with a source for every fact and how the conflict was settled.', builtFrom: ['6 files', '12 answers'],
        sections: [
          { title: 'Summary', paras: ['One proposed lead nurturing pilot for PNB MetLife India. The draft first version contains five workflow candidates. Channels, templates, source connections and handoff destinations remain subject to discovery and named approvals. Sample data only; times in IST.'] },
          { title: 'Key facts', bullets: ['Consent per channel from the consent store; DND checked before every message.', 'Contact window 09:00-21:00 IST; WhatsApp until 20:00 IST (proposed, confirm with Compliance).', 'At most 3 follow-ups per workflow, 2 days apart (5 for seniors).', 'Priority score 80 to the Salesforce sales queue; call-back and branch requests straight to the call centre.'], cites: ['doc-inl-consent', 'doc-inl-workflows'] },
          { title: 'Conflict settled', table: { columns: ['Topic', 'Sources', 'Decision'], rows: [['WhatsApp timing', 'Contact rules 21:00 · Workshop notes 20:00', 'WhatsApp 09:00-20:00 IST, others 09:00-21:00 (proposed)']] } }
        ] },
      { id: 'art-source-register', kind: 'source-register', title: 'Source register', icon: 'table', approverRole: 'dataOwner',
        purpose: 'Each input with its owner, version, date, permission and status.', builtFrom: ['Upload details'], sections: [{ title: 'Inputs', register: true }] },
      { id: 'art-journey-map', kind: 'journey-map', title: 'Workflow map', icon: 'route', approverRole: 'businessOwner',
        purpose: 'Capture to sales handoff, with the rule at each step and the workflows inside.', builtFrom: ['Workflows sheet', 'Answers 2-9'],
        sections: [{ title: 'Lead flow', flow: true, rules: {
          capture: 'Landing pages, Google and Meta forms and the call-back form.', dedupe: 'Same person matched by phone_e164, then email.',
          consent: 'Consent per channel from the consent store; DND checked before every message.',
          segment: 'Five Version 1 workflows chosen by age, product interest, life event, quote activity and requests.',
          nurture: 'At most 3 follow-ups, 2 days apart; 09:00-21:00 IST, WhatsApp until 20:00 (proposed); English or Hindi.',
          priority: 'Rule-based score from replies, clicks and quote activity.', handoff: 'Score 80+ to Salesforce sales; call-back and branch requests to the call centre.' } }] },
      { id: 'art-assumptions', kind: 'assumptions', title: 'Assumptions, dependencies and exclusions', icon: 'help', approverRole: 'businessOwner',
        purpose: 'Everything not yet backed by a source, shown as an assumption or open question.', builtFrom: ['Optional answers', 'Placeholders'],
        sections: [
          { title: 'Assumptions', bullets: ['Contact window and the WhatsApp 20:00 IST stop are proposed until Compliance confirms.', 'Hindi SMS uses placeholder wording marked "Not approved".', 'Senior customer and dormant revival are Version 2.'] },
          { title: 'Open questions', bullets: ['Call-centre hours and queue name.', 'Pilot KPI baseline values.'] }, { title: 'Dependencies', bullets: ['Adobe Campaign, an SMS provider and a WhatsApp provider (to confirm in discovery).', 'Sales queue access, read-only in the sandbox.', 'Consent and do-not-contact lists from the source systems.'] }, { title: 'Exclusions', bullets: ['Senior customer and dormant revival journeys (Version 2).', 'Real customer data in the sandbox.', 'Chatbots, cross-sell, ULIP and bancassurance.'] }
        ] }
    ]
  });

  /* ================================================================ requirements (picked up by requirements.html when it arrives) */
  var IN_REQ = base('requirements').items || [];
  function rq(id, title, flowStage, statement, acceptance, cites, rewrite) { return { id: id, title: title, flowStage: flowStage, statement: statement, acceptance: acceptance, cites: cites, rewrite: rewrite, workflow: true }; }
  function rcite(docId, label, quote) { return { docId: docId, label: label, quote: quote || null }; }
  function currentRequirementSource(c) {
    var ids = { 'doc-in-schema': 'doc-inl-fields', 'doc-in-consent': 'doc-inl-consent', 'doc-in-brd': 'doc-inl-brd', 'doc-in-journeys': 'doc-inl-workflows' };
    return ids[c.docId] ? Object.assign({}, c, { docId: ids[c.docId] }) : c;
  }
  var HERO_REQ = clone(IN_REQ).map(function (r) {
    if (r.id === 'REQ-03') { r.title = 'Route each lead to one workflow'; r.statement = 'Route each lead into one of the Version 1 workflows (young professional, life event, active buyer, face-to-face consultation, web-to-call) using age, product interest, life event, quote activity and requests.'; r.acceptance = 'Each sample lead lands in exactly one workflow that fits its data.'; r.flowStage = 'segment'; }
    var titles = { 'REQ-01': 'Capture leads without duplicates', 'REQ-02': 'Check consent before every message', 'REQ-04': 'Respect contact times and follow-up limits', 'REQ-05': 'Send qualified leads to sales', 'REQ-06': 'Use approved messages in the preferred language' };
    if (titles[r.id]) r.title = titles[r.id];
    if (r.id === 'REQ-06') {
      r.statement = 'Use an approved template in the selected language (English or Hindi). Hold the message if that template is unavailable; never send placeholder wording.';
      r.acceptance = 'A Hindi-preferring lead receives an approved Hindi template. If it is missing or unapproved, the message is held and the reason is recorded.';
      r.rewrite = { statement: r.statement, acceptance: r.acceptance };
    }
    r.cites = (r.cites || []).map(currentRequirementSource);
    return r;
  }).concat([
    rq('REQ-07', 'Web-to-call service target (proposed)', 'handoff',
      'Submit every "Call me back" request to the approved call-centre queue and record queue acknowledgement time. Measure daytime completion against the target approved in discovery; outside the approved contact window, use only approved next-slot handling.',
      'A sample request records submission and acknowledgement; no customer-facing completion promise is shown until service ownership and capacity are approved.',
      [rcite('doc-inl-workflows', 'Workflows sheet · Web-to-call', 'proposed 30-minute target')],
      { statement: 'Submit each request to the approved call-centre queue and measure acknowledgement and completion separately.', acceptance: 'Evidence distinguishes queue submission from completed call-back and records policy handling outside the contact window.' }),
    rq('REQ-08', 'Handle branch consultation requests', 'handoff',
      'Create one call-centre task to arrange the branch and time. Acknowledge the request using an approved template only when channel consent, DND and contact-window checks allow it. Do not claim the appointment is booked.',
      'One task records branch_city. With valid consent and policy checks, one acknowledgement is sent; without consent, no message is sent and the request is held for policy review.',
      [rcite('doc-inl-brd', 'Lead nurturing BRD · Handoff', 'face-to-face requests go straight to the call-centre queue')]),
    rq('REQ-09', 'Active buyer: remind to finish the quote', 'nurture',
      'If a lead started a quote and did not finish it within 1 day, send one reminder on a consented channel. It counts toward the 3 follow-ups.',
      'A lead who finishes the quote gets no reminder; nobody gets more than one.',
      [rcite('doc-inl-workflows', 'Workflows sheet · Segments', 'quote started in the last 7 days')]),
    rq('REQ-10', 'Record every decision with its rule and version', 'audit',
      'Log every send, hold, block and handoff with the rule, the workflow and the system version that decided it.',
      'Every decision in the log names its rule, workflow and version.',
      [rcite('doc-inl-brd', 'Lead nurturing BRD · Purpose')])
  ]);
  // Keep the package preview and Requirements screen on the same sample rule set.
  var contextPackage = clone(AIAE.registry.content[REF].context.package);
  contextPackage.filter(function (doc) { return doc.kind === 'requirements-draft'; }).forEach(function (doc) {
    doc.sections[0].table.rows = HERO_REQ.map(function (r) { return [r.id, r.title, r.acceptance]; });
  });
  AIAE.defineContent(REF, 'context', { package: contextPackage });
  AIAE.defineContent(REF, 'requirements', {
    summary: {
      body: 'Capture leads, nurture them within approved contact rules, and hand qualified leads to sales or the call centre.',
      facts: [
        { label: 'Scope', value: 'Five proposed Version 1 workflows; senior customer and dormant revival remain later candidates.' },
        { label: 'Channels', value: 'Email (Adobe Campaign), SMS, WhatsApp template messages' },
        { label: 'Handoff', value: 'Salesforce sales queue at score 80; call centre for call-back and branch requests' }
      ],
      cites: [rcite('doc-inl-brd', 'Lead nurturing BRD · Purpose'), rcite('doc-inl-workshop', 'Discovery workshop notes')]
    },
    items: HERO_REQ,
    nonFunctional: clone(base('requirements').nonFunctional || []),
    questions: clone(base('requirements').questions || []).map(function (q) {
      q.cites = (q.cites || []).map(currentRequirementSource);
      if (q.id === 'RQ-2') q.cites = [rcite('doc-inl-fields', 'Lead intake fields · preferred_language')];
      return q;
    }),
    measures: [
      {
        id: 'SM-01', title: 'Time to first sales contact',
        text: 'Measure the time from lead capture to the first recorded sales contact for leads handed to the Salesforce sales queue.',
        target: 'Improve on the approved baseline; the Business Owner confirms the numeric target before the pilot starts.',
        calculation: 'First sales contact time minus lead capture time, reported as the median and the percentage achieved within the approved target.'
      },
      {
        id: 'SM-02', title: 'Call-back service performance',
        text: 'Measure queue acknowledgement and completed call-back separately for every eligible web-to-call request.',
        target: 'Meet the service target approved by the Call-centre Owner before the pilot starts.',
        calculation: 'Report the percentage acknowledged and completed within the approved target, plus the number that missed it.'
      },
      {
        id: 'SM-03', title: 'Consent breaches',
        text: 'Measure confirmed outbound messages sent without valid consent for the channel or sent to a DND number.',
        target: '0 confirmed consent breaches.',
        calculation: 'Count confirmed invalid sends. Report messages stopped by the consent or DND check separately as prevented sends.'
      }
    ],
    assumptions: [
      {
        id: 'AS-01', title: 'The contact window is 09:00-21:00 IST',
        text: 'WhatsApp stops at 20:00 IST while Email and SMS stop at 21:00 IST. AIAE uses these proposed times until Compliance confirms or changes them.',
        impact: 'Message schedules and contact-window tests cannot be finalized until the times are confirmed.',
        confirmedBy: 'Compliance'
      },
      {
        id: 'AS-02', title: 'Senior and dormant workflows are outside Version 1',
        text: 'Version 1 includes the five approved pilot workflows. Senior customer and dormant revival need a later scope decision.',
        impact: 'Approved templates alone do not add these workflows; adding them requires a new system version and approval.',
        confirmedBy: 'Business Owner'
      },
      {
        id: 'AS-03', title: 'Pilot baselines and service targets will be approved',
        text: 'The Business Owner and Call-centre Owner will approve the starting baselines and numeric targets before the pilot begins.',
        impact: 'The pilot can collect results, but it cannot make a pass or fail decision without approved comparison values.',
        confirmedBy: 'Business Owner and Call-centre Owner'
      }
    ]
  });

  /* ================================================================ design (architecture, coverage) */
  var REQ_TITLES = HERO_REQ.map(function (r) { return { id: r.id, title: r.title }; });
  AIAE.defineContent(REF, 'design', {
    inputs: { market: 'India · Pilot', channels: ['Email · Adobe Campaign', 'SMS', 'WhatsApp templates'], future: [], entities: 7, sources: 6, screens: 10 },
    requirements: REQ_TITLES,
    parts: {
      router: { title: 'Workflow router', sub: '5 workflows in Version 1', icon: 'route', layer: 'app', reqs: ['REQ-03'],
        what: 'Places each lead in one workflow: young professional, life event, active buyer, face-to-face consultation or web-to-call. Senior customer and dormant revival are ready for Version 2.', data: ['Workflow assignment', 'survey_life_event', 'callback_requested'], controls: ['One workflow per lead', 'Workflow and version recorded'], questions: [] },
      callback: { title: 'Call-back scheduler', sub: 'Proposed target · confirm in discovery', icon: 'phone', layer: 'app', reqs: ['REQ-07', 'REQ-08'],
        what: 'Sends call-back and branch requests to the call-centre queue at once; outside the contact window it confirms the next-morning slot by SMS.', data: ['Call-back request'], controls: ['Proposed 30-minute target and contact hours; owner confirmation required'], questions: ['Confirm the call-centre hours.'] },
      cadence: { title: 'Contact scheduler', sub: '09:00-21:00 IST · WhatsApp to 20:00', icon: 'clock', layer: 'app', reqs: ['REQ-04', 'REQ-06', 'REQ-09'],
        what: 'Sends inside the contact window (proposed), at most 3 follow-ups per workflow, in the lead\'s preferred language, from approved templates.', data: ['Message event'], controls: ['09:00-21:00 IST, WhatsApp until 20:00 (proposed)', 'At most 3 follow-ups, 2 days apart', 'English or Hindi templates'], questions: ['Confirm the contact window with Compliance.'] },
      callcentre: { title: 'Call-centre queue', sub: 'Call-back and branch requests', icon: 'phone', layer: 'ext', reqs: ['REQ-07', 'REQ-08'], what: 'Receives call-back and branch visit requests.', data: ['Call-back request'], controls: ['Sandbox queue in the pilot'], questions: [] }
    },
    journey: { capture: ['ingest'], dedupe: ['identity'], consent: ['consent'], segment: ['router'], nurture: ['cadence'], priority: ['priority'], handoff: ['handoff', 'callback', 'advisorapp'] },
    journeyData: { capture: 'forms', consent: 'consentstore', nurture: 'messaging', handoff: 'salesforce', segment: 'leaddb' },
    stageControls: { capture: 'Normalise phone', dedupe: 'phone, then email', consent: 'Per channel + DND', segment: '5 workflows (v1)', nurture: '09:00-21:00 IST', priority: 'Explainable score', handoff: 'Score 80+ · call-backs' },
    stageReqs: { capture: ['REQ-01'], dedupe: ['REQ-01'], consent: ['REQ-02'], segment: ['REQ-03'], nurture: ['REQ-04', 'REQ-06', 'REQ-09'], priority: ['REQ-05'], handoff: ['REQ-05', 'REQ-07', 'REQ-08'] },
    layers: [
      { id: 'touch', label: 'Customer and sales screens', parts: ['signupform', 'advisorapp', 'dashboard'] },
      { id: 'app', label: 'Lead nurturing application', parts: ['ingest', 'identity', 'consent', 'router', 'cadence', 'priority', 'handoff', 'callback'] },
      { id: 'data', label: 'Data', parts: ['leaddb', 'decisionlog'] },
      { id: 'ext', label: 'Connected PNB MetLife systems', parts: ['forms', 'consentstore', 'campaign', 'messaging', 'salesforce', 'callcentre'] }
    ],
    connections: [
      { id: 'forms', label: 'Events · new lead' },
      { id: 'consentstore', label: 'Read before send' },
      { id: 'campaign', label: 'Email + events' },
      { id: 'messaging', label: 'SMS / WhatsApp templates' },
      { id: 'salesforce', label: 'REST · sales handoff' },
      { id: 'callcentre', label: 'Queue · call-back task' }
    ],
    decisions: [
      { title: 'One system, many workflows', body: 'Workflows share capture, consent, scheduling and handoff. Adding a workflow is a new version, not a new system.' },
      { title: 'Consent per channel, DND before every send', body: 'The consent check sits in front of the scheduler (REQ-02).' },
      { title: 'WhatsApp until 20:00 IST', body: 'From the conversation; marked proposed until Compliance confirms (REQ-04).' },
      { title: 'Two handoff routes', body: 'Score 80+ to the Salesforce sales queue; call-back and branch requests to the call centre (REQ-05, REQ-07, REQ-08).' },
      { title: 'Everything stays in the India instance', body: 'Dashboards show counts only.' }
    ],
    whatToCheck: ['Are the five Version 1 workflows the right start?', 'Is consent checked per channel before every message?', 'Is the WhatsApp 20:00 IST stop confirmed?', 'Who owns the call-centre queue?'],
    coverage: [
      { req: 'REQ-01', part: 'identity', screen: 'signup' },
      { req: 'REQ-02', part: 'consent', screen: 'preferences' },
      { req: 'REQ-03', part: 'router', screen: 'lead-profile' },
      { req: 'REQ-04', part: 'cadence', screen: 'nurture-timeline' },
      { req: 'REQ-05', part: 'handoff', screen: 'handoff' },
      { req: 'REQ-06', part: 'cadence', screen: 'message-templates' },
      { req: 'REQ-07', part: 'callback', screen: 'lead-queue' },
      { req: 'REQ-08', part: 'callback', screen: 'handoff' },
      { req: 'REQ-09', part: 'cadence', screen: 'nurture-timeline' },
      { req: 'REQ-10', part: 'decisionlog', screen: 'campaign-dashboard' }
    ],
    openQuestions: [
      { text: 'Confirm the contact window and the WhatsApp 20:00 IST stop with Compliance.', owner: 'p-sanjay', kind: 'risk' },
      { text: 'Confirm call-centre hours and the queue name.', owner: 'p-ananya', kind: 'question' },
      { text: 'Hindi SMS templates are waiting for approval.', owner: 'p-kavya', kind: 'question' }
    ],
    comments: [
      { id: 'cm-1', target: 'Prototype v1 · Lead queue', author: 'p-neha', text: 'Sort the queue by priority score and show call-back requests first.', resolved: true, resolution: 'Done in v2' },
      { id: 'cm-2', target: 'Prototype v1 · Preferences', author: 'p-priya', text: 'Make the WhatsApp consent wording clearer in Hindi.', resolved: true, resolution: 'Done in v2' },
      { id: 'cm-3', target: 'Prototype v2 · Message templates', author: 'p-kavya', text: 'Show the WhatsApp template preview for every workflow, in both languages.', resolved: true, resolution: 'Done in v3' }
    ]
  });

  /* ================================================================ prototype (prototype.html; English / Hindi; WhatsApp template preview) */
  AIAE.defineContent(REF, 'design', { prototype: {
    appName: { en: 'PNB MetLife', hi: 'पीएनबी मेटलाइफ़' },
    url: 'preview.aiae.local/in-lead-nurturing',
    screens: [
      { key: 'signup', group: 'Customer', label: 'Lead form', icon: 'smartphone' },
      { key: 'preferences', group: 'Customer', label: 'Contact preferences & consent', icon: 'shield-check' },
      { key: 'thanks', group: 'Customer', label: 'Thank you', icon: 'check-circle' },
      { key: 'advisor-signin', group: 'Advisor', label: 'Sign in with MetLife SSO', icon: 'login' },
      { key: 'lead-queue', group: 'Advisor', label: 'Sales queue', icon: 'list' },
      { key: 'lead-profile', group: 'Advisor', label: 'Lead profile', icon: 'user' },
      { key: 'nurture-timeline', group: 'Advisor', label: 'Message timeline', icon: 'clock' },
      { key: 'handoff', group: 'Advisor', label: 'Handoff', icon: 'hand-off' },
      { key: 'message-templates', group: 'Manager', label: 'WhatsApp & SMS templates', icon: 'chat' },
      { key: 'campaign-dashboard', group: 'Manager', label: 'Workflow dashboard', icon: 'chart-bar' }
    ],
    copy: {
      en: { signupTitle: 'Find the right cover for you', signupLead: 'Tell us a little about you. We reply in your preferred language, only on the channels you choose.', q3: 'What are you looking for?', q3opts: ['Term life', 'Health cover', 'Retirement', 'Not sure yet'], waBody: 'Hello {name}, thank you for your interest in PNB MetLife term cover. Reply 1 to get a call back, or STOP to opt out.' },
      hi: { signupTitle: 'अपने लिए सही कवर चुनें', signupLead: 'अपने बारे में थोड़ा बताएं। हम आपकी पसंदीदा भाषा में, केवल आपके चुने चैनलों पर जवाब देंगे।', q3: 'आप क्या ढूंढ रहे हैं?', q3opts: ['टर्म लाइफ़', 'हेल्थ कवर', 'रिटायरमेंट', 'अभी तय नहीं'], waBody: 'नमस्ते {name}, पीएनबी मेटलाइफ़ टर्म कवर में रुचि के लिए धन्यवाद। कॉल बैक के लिए 1 लिखें, बाहर निकलने के लिए STOP लिखें।' }
    },
    leads: [
      { id: 'L-3105', name: 'Riya Kapoor', latin: 'Riya Kapoor', score: 88, journey: 'Web-to-call', date: '2026/10/05', email: 'riya.k@example.in', phone: '+91 90000 01234', ans: 'Term life · New baby · Hindi', events: ['Pressed "Call me back" (+40)', 'Replied 1 to WhatsApp template (+30)', 'Completed the form (+18)'], consult: true, lang: 'Hindi', callTime: 'Today 11:30 IST' },
      { id: 'L-3098', name: 'Aditya Nair', latin: 'Aditya Nair', score: 82, journey: 'Active buyer', date: '2026/10/05', email: 'aditya.n@example.in', phone: '+91 90000 05678', ans: 'Term life · New job · English', events: ['Started a premium quote (+35)', 'Clicked quote reminder email (+25)', 'Opened 3 emails (+22)'], consult: false, lang: 'English', callTime: 'Evening' },
      { id: 'L-3087', name: 'Sneha Patil', latin: 'Sneha Patil', score: 74, journey: 'Life event', date: '2026/10/04', email: 'sneha.p@example.in', phone: '+91 90000 07788', ans: 'Health cover · Marriage · English', events: ['Clicked life-event email (+20)', 'Replied to WhatsApp template (+30)', 'Completed the survey (+24)'], consult: false, lang: 'English', callTime: 'Weekend' },
      { id: 'L-3072', name: 'Farhan Qureshi', latin: 'Farhan Qureshi', score: 66, journey: 'Face-to-face consultation', date: '2026/10/04', email: 'farhan.q@example.in', phone: '+91 90000 04455', ans: 'Retirement · None · Hindi', events: ['Asked for a branch visit, Pune (+40)', 'Opened confirmation SMS (+10)', 'Opened 2 emails (+16)'], consult: true, lang: 'Hindi', callTime: 'Tomorrow 10:00 IST' },
      { id: 'L-3061', name: 'Karan Malhotra', latin: 'Karan Malhotra', score: 48, journey: 'Young professional', date: '2026/10/03', email: 'karan.m@example.in', phone: '+91 90000 03456', ans: 'Term life · New job · English', events: ['Opened 4 emails (+24)', 'Clicked calculator link (+24)'], consult: false, lang: 'English', callTime: '' }
    ],
    funnel: [['Captured', 2480], ['Consented', 1870], ['In a workflow', 1720], ['Priority 80+', 214], ['Handed to sales', 188]],
    templates: [
      { workflow: 'Young professional', channel: 'WhatsApp', approved: true, en: 'Hi {name}, a term plan can cost less than your monthly phone bill. View your premium: [link]. Reply STOP to opt out.', hi: 'नमस्ते {name}, टर्म प्लान आपके मासिक फ़ोन बिल से भी कम में मिल सकता है। 1 मिनट में प्रीमियम देखें: [link]। बाहर निकलने के लिए STOP लिखें।' },
      { workflow: 'Life event', channel: 'WhatsApp', approved: true, en: 'Congratulations, {name}! New responsibilities deserve the right cover. Shall we call you? Reply 1 for a call back.', hi: 'बधाई हो, {name}! नई ज़िम्मेदारियों के लिए सही कवर ज़रूरी है। क्या हम कॉल करें? कॉल बैक के लिए 1 लिखें।' },
      { workflow: 'Active buyer', channel: 'WhatsApp', approved: true, en: 'Hi {name}, your quote is saved. Continue your quote: [link]. Need help? Reply 1.', hi: 'नमस्ते {name}, आपका कोटेशन सेव है। 2 मिनट में पूरा करें: [link]। मदद चाहिए? 1 लिखें।' },
      { workflow: 'Web-to-call', channel: 'SMS', approved: false, en: 'Sample only: thanks {name}. Your call-back request was received. Timing is confirmed after queue acceptance.', hi: null, hiNote: 'All wording requires approval' },
      { workflow: 'Face-to-face consultation', channel: 'WhatsApp', approved: true, en: 'Hi {name}, we have your request to meet an advisor in {city}. Our team will call to fix a time.', hi: 'नमस्ते {name}, {city} में सलाहकार से मिलने का आपका अनुरोध मिल गया है। समय तय करने के लिए हमारी टीम कॉल करेगी।' }
    ],
    versions: [
      { v: 1, title: 'First version of the lead nurturing app: 5 workflows, consent and DND checks, Salesforce handoff', summary: 'First version · 5 workflows', features: [], changes: [] },
      { v: 2, title: 'Senior customer and dormant revival workflows', summary: 'Senior and dormant workflows',
        request: 'Add a senior customer workflow (age 55+, handed to the senior desk) and a dormant revival workflow with a re-consent email after 90 days of no activity.',
        features: ['queueByScore', 'seniorWorkflow', 'dormantWorkflow'],
        changes: [
          { screen: 'lead-queue', screenLabel: 'Workflows', note: 'Two new workflows with their own steps and templates.', before: '5 workflows', after: '7 workflows: + Senior customer, + Dormant revival' },
          { screen: 'campaign-dashboard', screenLabel: 'Dashboard', note: 'Conversion by workflow includes the new workflows.', before: '5 rows', after: '7 rows' }
        ] },
      { v: 3, title: 'Hindi WhatsApp and SMS templates', summary: 'Hindi templates',
        request: 'Add Hindi versions of the main WhatsApp and SMS templates, and send them to Hindi-speaking leads once approved.',
        features: ['queueByScore', 'seniorWorkflow', 'dormantWorkflow', 'templatePreview'],
        changes: [
          { screen: 'message-templates', screenLabel: 'Templates', note: '5 Hindi templates; the Hindi SMS reminder is pending approval. Language filter added.', before: 'English templates only', after: 'English and Hindi, with approval status' }
        ] }
    ],
    chips: ['Show the Hindi template first for Hindi leads', 'Add the call-back time to the queue', 'Make the consent step shorter']
  } });

  /* Prototype v3 (WhatsApp and SMS template preview) for the India hero, after design.js has added v1 and v2. */
  AIAE.onCheckpoint('design.done', function (sys, c, market, t) {
    if (sys.contentRef !== REF || !AIAE.design || !AIAE.lifecycle) return;
    var seeds = ((c && c.prototype) || {}).versions || [];
    var v3 = seeds[2];
    if (!v3 || (sys.design.versions || []).some(function (x) { return x.v === 3; })) return;
    var L = AIAE.lifecycle, sesId = 'ses-proto-v3', at = t - 12 * 60e3;
    var ses = L.startSession(sys, { id: sesId, title: 'Prototype changes → v3', stage: 'design', view: 'prototype', at: t - 16 * 60e3 });
    var th = (sys.threads = sys.threads || {})['design-prototype'] = (sys.threads['design-prototype'] || []);
    var m = function (role, text, when, extra) { return Object.assign({ id: 'm-v3-' + th.length, role: role, text: text, at: when }, extra || {}); };
    th.push(m('user', v3.request, t - 16 * 60e3));
    th.push(m('assistant', 'I\'ll change 1 screen:\n- Templates: Hindi versions of 5 templates with approval status and a language filter. The Hindi SMS reminder stays "Pending approval" until compliance approves it.\n\nThe other screens stay as they are in v2.', t - 15 * 60e3));
    th.push(m('event', 'Created prototype v3 · 1 screen changed', at, { icon: 'sparkles' }));
    th.push(m('assistant', 'Prototype v3 is ready. Open it in a new tab and switch to Hindi to check the templates.', at, { card: { type: 'proto-version', ref: '3' } }));
    AIAE.design.addVersion(sys, c, Object.assign({}, v3, { sessionId: sesId }), at);
    L.updateSession(sys, sesId, { messageCount: 4 });
    ses.endedAt = at; ses.outcome = 'Created prototype v3';
    if (ses.artifactIds.indexOf('art-prototype-v3') === -1) ses.artifactIds.push('art-prototype-v3');
    AIAE.design.syncMilestones(sys, c);
  });

  /* ================================================================ plan */
  function sc(id, req, type, title, given, when, then, data) { return { id: id, req: req, type: type, title: title, given: given, when: when, then: then, data: data || '' }; }
  function task(id, phase, title, owner, reqs, scenarios, estimate, deps, detail, description) { return { id: id, phase: phase, title: title, owner: owner, reqs: reqs, scenarios: scenarios, estimate: estimate, deps: deps || [], detail: detail, description: description || 'Complete this task for the approved system.' }; }
  var PLAN = base('plan');
  var planTasks = clone(PLAN.tasks || []);
  planTasks.splice(9, 0,
    task('T-15', 3, 'Call-back scheduler for web-to-call and branch requests', { type: 'agent', id: 'coding' }, ['REQ-07', 'REQ-08'], ['SC-19', 'SC-20', 'SC-21', 'SC-22', 'SC-23', 'SC-24'], '4 h', ['T-07'], 'Add leads to the call-centre queue immediately and schedule the SMS for the next contact window when needed.', 'Handle call-back requests from web-to-call and branch journeys.'),
    task('T-16', 3, 'Quote reminder for active buyers', { type: 'agent', id: 'coding' }, ['REQ-09'], ['SC-25', 'SC-26', 'SC-27'], '2 h', ['T-07'], 'Send one reminder after one day and count it within the three approved follow-ups.', 'Remind active buyers to complete their quote.'),
    task('T-17', 3, 'Decision log with workflow and version', { type: 'agent', id: 'coding' }, ['REQ-10'], ['SC-28', 'SC-29', 'SC-30'], '2 h', ['T-05'], 'Record the workflow and version for every send, hold, block and handoff.', 'Keep a clear audit record of every automated decision.'));
  AIAE.defineContent(REF, 'plan', {
    requirements: REQ_TITLES,
    inputs: [
      { id: 'requirements', gate: 'requirements', label: 'Requirements', detail: 'Version 1 · 10 requirements · 5 workflows', view: 'review', page: 'requirements' },
      { id: 'data', gate: 'data', label: 'Data design', detail: 'Field mapping and database design', view: 'model', page: 'data' },
      { id: 'architecture', gate: 'design', label: 'Architecture', detail: 'Version 1', view: 'architecture', page: 'design' },
      { id: 'prototype', gate: 'design', label: 'Prototype', detail: 'Latest approved version (v3)', view: 'prototype', page: 'design' }
    ],
    capabilities: clone(PLAN.capabilities || []).map(function (c) { if (c.id === 'cap-segment') { c.title = 'Workflow routing'; c.body = 'Each lead goes to one of the five Version 1 workflows; senior customer and dormant revival are ready for Version 2.'; } return c; }).concat([
      { id: 'cap-callback', flow: 'handoff', icon: 'phone', title: 'Call-backs and branch visits', body: 'Call-back and branch requests reach the call centre at once; late requests get a next-morning slot by SMS.', reqs: ['REQ-07', 'REQ-08'], phase: 3, scenarios: ['SC-19', 'SC-20', 'SC-21', 'SC-22', 'SC-23', 'SC-24'] },
      { id: 'cap-quote', flow: 'nurture', icon: 'target', title: 'Quote reminders', body: 'Active buyers who did not finish a quote get one reminder after a day.', reqs: ['REQ-09'], phase: 3, scenarios: ['SC-25', 'SC-26', 'SC-27'] },
      { id: 'cap-log', flow: 'handoff', icon: 'history', title: 'Decision log', body: 'Every decision is recorded with its rule, workflow and version.', reqs: ['REQ-10'], phase: 3, scenarios: ['SC-28', 'SC-29', 'SC-30'] }
    ]),
    tasks: planTasks,
    estimateDays: 8,
    scenarios: (PLAN.scenarios || []).concat([
      sc('SC-19', 'REQ-07', 'happy', 'Daytime call-back reaches the call centre at once', 'a lead presses "Call me back" at 11:00 IST', 'the request is captured', 'a call-centre task exists against the proposed response target', 'callback 11:00 IST'),
      sc('SC-20', 'REQ-07', 'compliance', 'Late call-back gets a next-morning slot', 'a lead presses "Call me back" at 22:40 IST', 'the request is captured', 'an SMS confirms the 09:30 IST slot; no call before 09:00 IST', 'callback 22:40 IST'),
      sc('SC-21', 'REQ-07', 'edge', 'Call-back without email is kept', 'a call-back request has a phone number only', 'it is captured', 'it is kept and matched by phone_e164', 'phone only'),
      sc('SC-22', 'REQ-08', 'happy', 'Branch visit request creates one call-centre task', 'a lead asks to meet an advisor in Pune', 'the request is captured', 'one task with branch_city Pune exists', 'branch_city = Pune'),
      sc('SC-23', 'REQ-08', 'happy', 'Branch request gets one confirmation', 'a branch request has WhatsApp consent', 'the confirmation is due', 'one approved WhatsApp template is sent (simulated)', 'consent whatsapp = yes'),
      sc('SC-24', 'REQ-08', 'compliance', 'No contact without permission', 'a branch request has no SMS, WhatsApp or approved call-back permission', 'the confirmation is due', 'nothing is sent and the record routes to manual policy review', 'no contact permission'),
      sc('SC-25', 'REQ-09', 'happy', 'Unfinished quote gets one reminder', 'a lead started a quote yesterday and did not finish', 'the reminder check runs', 'one reminder is sent on a consented channel', 'quote started 1 day ago'),
      sc('SC-26', 'REQ-09', 'negative', 'Finished quote gets no reminder', 'a lead finished the quote', 'the reminder check runs', 'no reminder is sent', 'quote finished'),
      sc('SC-27', 'REQ-09', 'compliance', 'Quote reminder counts toward the limit', 'a lead has had 3 follow-ups', 'a quote reminder would be due', 'nothing is sent', 'follow-ups sent: 3'),
      sc('SC-28', 'REQ-10', 'happy', 'Every send names its rule and workflow', 'a message is sent', 'the decision is logged', 'the log shows rule, workflow and version', 'decision log'),
      sc('SC-29', 'REQ-10', 'happy', 'Every block names its reason', 'a message is blocked by DND', 'the decision is logged', 'the log shows the DND rule', 'DND block'),
      sc('SC-30', 'REQ-10', 'happy', 'Every handoff names its route', 'a lead is handed off', 'the decision is logged', 'the log shows sales or call-centre route and score', 'handoff')
    ]),
    jobSteps: {
      planning: ['Reading 10 approved requirements', 'Mapping consent per channel to tasks', 'Ordering work by the lead flow and workflows', 'Estimating 17 tasks across 5 phases', 'Linking every task to its requirement']
    }
  });

  /* ================================================================ build */
  AIAE.defineContent(REF, 'build', {
    sandbox: {
      name: 'Test sandbox · India Lead Nurturing', leads: 600,
      facts: [
        { icon: 'users', title: '600 sample Indian leads only', body: 'Shaped like the landing-page, campaign and call-back forms. No customer data.' },
        { icon: 'mail', title: 'Email, SMS and WhatsApp are simulated', body: 'Messages are recorded, never delivered.' },
        { icon: 'database', title: 'Sales and call-centre queues are read-only', body: 'Handoffs are checked, nothing is written.' },
        { icon: 'lock', title: 'Only the system team can open it', body: 'Priya Sharma, Neha Iyer, Arjun Mehta and Rohan Gupta.' }
      ]
    },
    repo: { label: 'pnbmetlife-aiae/in-lead-nurturing', branch: 'aiae/in-lead-nurturing' }
  });

  /* ================================================================ test */
  var TEST = base('test');
  function ts(id, req, question, expected, observed, counter) { return { id: id, req: req, question: question, expected: expected, observed: observed, counter: counter }; }
  var testScen = clone(TEST.scenarios || []).map(function (s) {
    if (s.id === 'SC-04' && s.failObserved) { s.failObserved = '5 consented leads got no first message (consent stored as ‘yes’)'; s.failCounter = '412 consented · 5 held back'; s.observed = '412 of 412 consented leads got the first message'; s.counter = '412 consented · 0 held back'; }
    if (s.id === 'SC-08') { s.question = 'Do young professionals get the young professional workflow?'; }
    if (s.id === 'SC-09') { s.question = 'Do active buyers get the active buyer workflow?'; s.expected = 'Quote activity decides the workflow'; s.observed = '64 of 64 in the active buyer workflow'; s.counter = '64 leads · 0 mismatches'; }
    return s;
  }).concat([
    ts('SC-19', 'REQ-07', 'Does a daytime call-back reach the call centre at once?', 'Call-centre task against the proposed response target', '41 daytime requests; slowest 48 s', '41 requests · 0 over 1 min'),
    ts('SC-20', 'REQ-07', 'Does a late call-back get the next-morning slot?', 'SMS with the 09:30 IST slot; no call before 09:00', '9 late requests; all got the SMS and slot', '9 late · 0 called at night'),
    ts('SC-21', 'REQ-07', 'Is a phone-only call-back kept?', 'Kept and matched by phone_e164', '17 phone-only requests kept', '17 phone-only · 0 dropped'),
    ts('SC-22', 'REQ-08', 'Does a branch visit request create one call-centre task?', 'One task with branch_city', '23 branch requests · 23 tasks', '23 tasks · 0 duplicates'),
    ts('SC-23', 'REQ-08', 'Does a branch request get one confirmation?', 'One approved template on a consented channel', '19 confirmations sent (simulated)', '19 sent · 0 repeats'),
    ts('SC-24', 'REQ-08', 'Is a confirmation ever sent without consent?', 'Nothing sent without consent', '4 requests without consent; 0 messages', '4 without consent · 0 sent'),
    ts('SC-25', 'REQ-09', 'Does an unfinished quote get one reminder?', 'One reminder after 1 day', '38 reminders, one each', '38 reminders · 0 repeats'),
    ts('SC-26', 'REQ-09', 'Is a finished quote left alone?', 'No reminder after the quote is finished', '26 finished quotes; 0 reminders', '26 finished · 0 reminded'),
    ts('SC-27', 'REQ-09', 'Does the quote reminder respect the follow-up limit?', 'No reminder after 3 follow-ups', '7 leads at the limit; 0 reminders', '7 at limit · 0 over'),
    ts('SC-28', 'REQ-10', 'Does every send name its rule and workflow?', 'Rule, workflow and version on every send', '3,912 sends, all explained', '3,912 sends · 0 unexplained'),
    ts('SC-29', 'REQ-10', 'Does every block name its reason?', 'DND, consent or window named', '611 blocks, all with a reason', '611 blocks · 0 unexplained'),
    ts('SC-30', 'REQ-10', 'Does every handoff name its route?', 'Sales or call-centre route with score', '188 handoffs, all with route and score', '188 handoffs · 0 unexplained')
  ]);
  AIAE.defineContent(REF, 'test', {
    reqTitles: (function () { var o = {}; REQ_TITLES.forEach(function (r) { o[r.id] = r.title; }); return o; })(),
    leads: 600,
    datasetLabel: 'sample India leads',
    groups: (TEST.groups || []).map(function (g) { return g.req === 'REQ-03' ? { req: g.req, flow: g.flow, label: 'Route to one workflow' } : g; }).concat([
      { req: 'REQ-07', flow: 'handoff', label: 'Web-to-call target (proposed)' },
      { req: 'REQ-08', flow: 'handoff', label: 'Face-to-face branch appointment' },
      { req: 'REQ-09', flow: 'nurture', label: 'Active buyer quote reminder' },
      { req: 'REQ-10', flow: 'handoff', label: 'Decision log' }
    ]),
    scenarios: testScen,
    kpis: [
      { id: 'consent', label: 'Consent breaches', value: '0', hint: 'Messages sent without consent' },
      { id: 'quiet', label: 'Contact-window breaches', value: '0', hint: 'Sends outside the window (WhatsApp after 20:00 IST)' },
      { id: 'callback', label: 'Call-backs in time', value: '41 of 41', hint: 'Daytime requests to the call centre against the proposed response target' },
      { id: 'handoffs', label: 'Handoffs routed', value: '188', hint: 'Sales at 80+ or call centre for requests' }
    ],
    issue: { leads: 5, title: '5 consented leads were held back', happened: 'Five sample leads with active consent never received their first message. The consent check treated them as not consented. No message was sent to anyone without consent.' },
    environment: [
      { label: 'Version', value: 'Version 1 · Build #1' },
      { label: 'Sandbox', value: 'Test sandbox · India Lead Nurturing (sample data only)' },
      { label: 'Data', value: '600 sample India leads · no customer data' },
      { label: 'Messages', value: 'Email, SMS and WhatsApp simulated · nothing sent' },
      { label: 'Queues', value: 'Salesforce sales and call-centre queues, read-only' }
    ]
  });

  /* ================================================================ user testing */
  AIAE.defineContent(REF, 'uat', {
    protoVersion: 3,
    features: ['Lead capture and duplicate check', 'Consent and DND check per channel', 'Proposed first-version workflows', 'Message templates pending approval', 'Call-back target pending operational confirmation', 'Priority handoff proposal'],
    scenarios: [
      { id: 'UAT-01', req: 'REQ-03', title: 'Young professional workflow', role: 'uatBiz', screen: 'lead-form', steps: ['Submit the lead form as a 27-year-old interested in term life, consent for email and WhatsApp', 'Check the first WhatsApp template', 'Confirm the workflow is "Young professional"'] },
      { id: 'UAT-02', req: 'REQ-06', title: 'Life event workflow in Hindi', role: 'uatBiz', screen: 'nurture-timeline', steps: ['Open a life-event lead whose language is Hindi', 'Check every template is in Hindi', 'Confirm at most 3 follow-ups, 2 days apart'] },
      { id: 'UAT-03', req: 'REQ-07', title: 'Web-to-call queue evidence', role: 'uatTech', screen: 'lead-queue', steps: ['Press "Call me back" at 11:00 IST', 'Check submission and queue acknowledgement timestamps are recorded separately'] },
      { id: 'UAT-04', req: 'REQ-07', title: 'Late call-back gets a morning slot', role: 'uatTech', screen: 'handoff', steps: ['Press "Call me back" at 22:40 IST', 'Check the SMS confirms the 09:30 IST slot'] },
      { id: 'UAT-05', req: 'REQ-02', title: 'An opted-out lead gets no messages', role: 'uatTech', screen: 'preferences', steps: ['Opt out of WhatsApp on the preferences screen', 'Check WhatsApp stops and email continues'] },
      { id: 'UAT-06', req: 'REQ-05', title: 'Sales handoff summary is complete', role: 'uatTech', screen: 'lead-profile', steps: ['Open a lead at priority 80+', 'Check the handoff fields', 'Confirm dates read DD/MM/YYYY'] }
    ]
  });

  /* ================================================================ go-live, monitoring, change (for pages still being built) */
  AIAE.defineContent(REF, 'golive', { pilotLabel: 'India Lead Nurturing System · Version 1 pilot', workflows: ['Young professional', 'Life event', 'Active buyer', 'Face-to-face consultation', 'Web-to-call'] });
  AIAE.defineContent(REF, 'monitor', {
    workflowFunnel: [
      { workflow: 'Young professional', captured: 820, handedOff: 46 }, { workflow: 'Life event', captured: 540, handedOff: 39 },
      { workflow: 'Active buyer', captured: 310, handedOff: 52 }, { workflow: 'Face-to-face consultation', captured: 190, handedOff: 21 },
      { workflow: 'Web-to-call', captured: 620, handedOff: 30 }
    ],
    nextVersion: { v: 2, title: 'Add senior customer and dormant revival', workflows: ['Senior customer', 'Dormant revival'] }
  });
  AIAE.defineContent(REF, 'changes', { nextVersion: { v: 2, title: 'Add senior customer and dormant revival workflows', needs: ['Hindi SMS templates approved', 'Lead history extract for dormant leads'] } });
})();
