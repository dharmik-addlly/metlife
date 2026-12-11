/* AIAE Lead Management — data/context.js. Owner: package B2.
 * Context stage: content libraries ('jp-newsletter' hero, 'in-common' India), the sys.context slice (defineStageInit),
 * checkpoint hooks (setup.created … context.approved), jobs (context.analysis, context.package, context.revise),
 * the stage view resolver and next-step wording. No DOM access here.
 *
 * sys.context = {
 *   sources:[{id, docId, itemId, name, kind, bytes, status:'queued'|'reading'|'read'|'unreadable'|'quarantined', factsFound, addedIn:'wizard'|'extra', text?}],
 *   described:[{itemId, label, text}], clarifications:[{id,status,text,why,options,answer,answerLabel}],
 *   stillNeed:{[id]: 'open'|'reading'|'covered'|'described'|'none'}, stillNeedText:{[id]:text},
 *   facts:{[factId]: {status:'verified'|'confirmed', value?}}, conversation:false, sessionId,
 *   questions:[{id, status:'pending'|'answered'|'skipped', answer, answerLabel}],
 *   package:[{id, kind, name, purpose, status:'drafting'|'draft'|'reviewed'|'updated', version, diff?}], revising:{docId, note} }
 */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  function q(id, topic, text, why, required, options, extra) {
    var o = { id: id, topic: topic, text: text, why: why, required: required, options: options };
    Object.keys(extra || {}).forEach(function (k) { o[k] = extra[k]; });
    return o;
  }
  function op(value, label, panel, reply) { return { value: value, label: label, panel: panel || label, reply: reply }; }
  function cite(docId, section, quote) { return { docId: docId, section: section, quote: quote }; }

  /* ================================================================ Japan hero library */
  var JP = {
    /* ---- wizard step 1: starting-documents checklist */
    startGroups: [
      { id: 'brief', label: 'Brief & requirements', items: [
        { id: 'brief', label: 'Project brief', why: 'Tells AIAE the goal and scope in a few lines.', level: 'recommended', icon: 'file-text' },
        { id: 'brd', label: 'BRD or written request', why: 'States the rules and outcomes AIAE turns into requirements.', level: 'required', icon: 'file-text' }
      ] },
      { id: 'conversations', label: 'Conversations', items: [
        { id: 'notes', label: 'Meeting notes', why: 'Shows decisions and disagreements AIAE should ask about.', level: 'optional', icon: 'comment' },
        { id: 'transcripts', label: 'Call or workshop transcripts', why: 'Recordings need a transcript; AIAE reads text only.', level: 'optional', icon: 'message' },
        { id: 'chats', label: 'Chat exports and emails', why: 'Captures what was agreed outside meetings.', level: 'optional', icon: 'mail' }
      ] },
      { id: 'workflow', label: 'Lead management workflow', items: [
        { id: 'journeys', label: 'Journeys and scenarios', why: 'Defines who gets which messages and when.', level: 'required', icon: 'route' },
        { id: 'diagram', label: 'Workflow or process diagram', why: 'Shows how a lead moves today, from form to advisor.', level: 'recommended', icon: 'workflow' }
      ] },
      { id: 'data', label: 'Data', items: [
        { id: 'sources', label: 'List of data sources', why: 'Each source becomes a node on the data mapping canvas.', level: 'required', icon: 'database' },
        { id: 'fields', label: 'Field lists or data dictionary', why: 'Lets AIAE map every field and spot coding differences.', level: 'required', icon: 'table' },
        { id: 'samples', label: 'Sample records (sample data only)', why: 'Lets AIAE check readiness. Never upload live customer data.', level: 'recommended', icon: 'file-sheet' }
      ] },
      { id: 'rules', label: 'Rules', items: [
        { id: 'consent', label: 'Consent and contact rules', why: 'No contact without consent; quiet hours and limits become tests.', level: 'required', icon: 'shield' }
      ] },
      { id: 'extras', label: 'Extras', optional: true, items: [
        { id: 'templates', label: 'Approved message templates', why: 'Without them, wording is marked "Not approved".', level: 'optional', icon: 'mail' },
        { id: 'kpis', label: 'KPIs and baseline', why: 'Monitoring compares results with a baseline.', level: 'optional', icon: 'chart-line' },
        { id: 'tests', label: 'Existing test cases', why: 'Required for the Japan POC: J-01 to J-04 must pass.', level: 'required', icon: 'flask' }
      ] }
    ],
    /* Items a sample document covers, besides its own row */
    covers: { 'doc-jp-brd': ['brd', 'brief', 'sources'], 'doc-jp-workshop': ['notes'], 'doc-jp-schema': ['fields'], 'doc-jp-journeys': ['journeys'], 'doc-jp-consent': ['consent'], 'doc-jp-uat': ['tests'] },
    sampleDocs: { brd: 'doc-jp-brd', journeys: 'doc-jp-journeys', consent: 'doc-jp-consent', fields: 'doc-jp-schema', tests: 'doc-jp-uat', notes: 'doc-jp-workshop' },

    /* ---- wizard step 2: setup questionnaire */
    setup: {
      sources: [
        { id: 'quote', label: 'Newsletter / quote registration', system: 'T_YEC_QUOTE_MST', flow: 'capture' },
        { id: 'consult', label: 'Consultation requests', system: 'T_CONSULT_REQ', flow: 'capture' },
        { id: 'seminar', label: 'Seminar inquiries', system: 'T_SEMINAR_CONSULT_REQ', flow: 'capture' },
        { id: 'campaign', label: 'Adobe Campaign', system: 'Email events' },
        { id: 'analytics', label: 'Adobe Analytics', system: 'Web activity' },
        { id: 'salesforce', label: 'Salesforce', system: 'Advisor queue' },
        { id: 'other', label: 'Other', system: 'Confirm in discovery' }
      ],
      channels: [
        { id: 'email', label: 'Email', provider: 'Adobe Campaign', tier: 'active' },
        { id: 'line', label: 'LINE', provider: null, tier: 'future' },
        { id: 'sms', label: 'SMS', provider: null, tier: 'future' }
      ],
      scenarios: ['Email newsletter subscriber', 'Brochure requester', 'OLB applicant', 'Seminar applicant', 'Consultation request', 'Dormant revival'],
      products: ['Medical insurance', 'Term life', 'Retirement', 'Savings / asset formation'],
      handoff: [
        { id: 'salesforce', label: 'Salesforce advisor queue', destination: 'Salesforce (sales / consultation)' },
        { id: 'queue', label: 'Advisor review queue', destination: 'Advisor review queue' },
        { id: 'other', label: 'Other destination', destination: 'Other sales destination (confirm in discovery)' }
      ],
      goals: ['More completed consultations within the same budget', 'Faster handoff to advisors', 'Re-engage dormant leads', 'Higher survey completion'],
      kpis: ['Consultation requests per week', 'Time to advisor', 'Open and click rate', 'Unsubscribe rate', 'Match the deployed Japan POC'],
      flowLabels: { capture: 'Newsletter / quote sign-up', consent: 'Consent check (OPT_IN)', routing: 'Journey routing', nurture: 'Email lead management', priority: 'Priority score', handoff: 'Advisor handoff' }
    },

    /* ---- analysis */
    files: [
      { docId: 'doc-jp-brd', itemId: 'brd', facts: 14, steps: 'Reading 12 pages' },
      { docId: 'doc-jp-journeys', itemId: 'journeys', facts: 7, steps: 'Reading 14 slides' },
      { docId: 'doc-jp-consent', itemId: 'consent', facts: 6, steps: 'Reading 4 pages' },
      { docId: 'doc-jp-schema', itemId: 'fields', facts: 2, steps: 'Reading 3 sheets, 25 fields' },
      { docId: 'doc-jp-uat', itemId: 'tests', facts: 4, steps: 'Reading 4 test cases' },
      { docId: 'doc-jp-workshop', itemId: 'notes', facts: 5, steps: 'Reading 6 pages' }
    ],
    lead: 'This is a newsletter-subscriber lead management system for Japan. It sends email through Adobe Campaign, only to people who opted in, and hands engaged leads to advisors in Salesforce.',
    topics: [
      { id: 'goal', title: 'Goal & measures', icon: 'target', facts: [
        { id: 'f-goal', text: 'Goal: more completed consultations within the same budget.', cite: cite('doc-jp-brd', 's1', 'more completed consultations within the same budget') },
        { id: 'f-measure', text: 'Results are compared with the deployed Japan POC.', cite: cite('doc-jp-brd', 's5', 'compare results with the deployed Japan POC') }
      ] },
      { id: 'journeys', title: 'Journeys & scenarios', icon: 'route', facts: [
        { id: 'f-types', text: 'Data exists for 4 of 8 prospect types.', cite: cite('doc-jp-journeys', 's1', 'Data exists today for four of them') },
        { id: 'f-routing', text: 'Routing uses survey answers ANS3, ANS4, ANS5 plus the age band.', cite: cite('doc-jp-journeys', 's2', 'consideration status (ANS3), life event (ANS4)') },
        { id: 'f-dormant', text: 'Leads inactive for 180 days are dormant (monthly revival email).', cite: cite('doc-jp-brd', 's4', 'no activity for 180 days') }
      ] },
      { id: 'data', title: 'Data sources', icon: 'database', facts: [
        { id: 'f-tables', text: 'Leads come from 3 Oracle tables: T_YEC_QUOTE_MST, T_CONSULT_REQ, T_SEMINAR_CONSULT_REQ.', cite: cite('doc-jp-brd', 's2', 'Leads arrive from three Oracle tables') },
        { id: 'f-gender', text: 'Gender is coded M/F in T_CONSULT_REQ and 0/1 (POWN_SEX) in T_YEC_QUOTE_MST.', cite: cite('doc-jp-schema', 's3', 'Gender is coded M/F'), gap: true },
        { id: 'f-analytics', text: 'Adobe Analytics is not yet linked to a lead ID.', cite: cite('doc-jp-brd', 's2', 'not yet linked to a lead ID') }
      ] },
      { id: 'channels', title: 'Channels', icon: 'mail', facts: [
        { id: 'f-email', text: 'Email through Adobe Campaign only. LINE and SMS are future channels.', cite: cite('doc-jp-consent', 's3', 'LINE and SMS are future channels') }
      ] },
      { id: 'consent', title: 'Consent & contact rules', icon: 'shield', facts: [
        { id: 'f-optin', text: 'OPT_IN gates every send; missing or withdrawn opt-in blocks all email.', cite: cite('doc-jp-consent', 's1', 'OPT_IN gates every send') },
        { id: 'f-quiet', text: 'Quiet hours 21:00–08:00 JST (proposed).', cite: cite('doc-jp-consent', 's2', 'between 21:00 and 08:00 JST'), conflict: true },
        { id: 'f-followups', text: 'At most 3 follow-ups, the first after 1 day.', cite: cite('doc-jp-journeys', 's3', 'Up to 3 follow-up emails') },
        { id: 'f-noconsent', text: 'T_CONSULT_REQ has no opt-in field.', cite: cite('doc-jp-schema', 's2', 'this table has no opt-in field'), gap: true }
      ] },
      { id: 'handoff', title: 'Handoff', icon: 'hand-off', facts: [
        { id: 'f-handoff80', text: 'Leads hand off to advisors at a priority score of 80, or on a consultation request.', cite: cite('doc-jp-journeys', 's4', 'hand off to advisors at a score of 80') },
        { id: 'f-salesforce', text: 'Ready leads go to the Salesforce advisor queue (not connected back in the POC).', cite: cite('doc-jp-brd', 's3', 'Salesforce advisor queue') }
      ] },
      { id: 'tests', title: 'Tests', icon: 'flask', facts: [
        { id: 'f-uat', text: 'J-01 to J-04 must match the deployed Japan POC.', cite: cite('doc-jp-uat', 's4', 'Outputs must match the deployed Japan POC') }
      ] }
    ],
    conflict: {
      title: 'Two sources disagree about quiet hours',
      a: { docId: 'doc-jp-consent', section: 's2', quote: 'No marketing email between 21:00 and 08:00 JST' },
      b: { docId: 'doc-jp-workshop', section: 's2', quote: 'nothing after 20:00' }
    },
    gaps: ['T_CONSULT_REQ has no opt-in field', 'GENDER is coded M/F in one table and POWN_SEX 0/1 in another'],
    safety: { docId: 'doc-jp-workshop', section: 's4', text: '1 line in the workshop notes looked like an instruction and was treated as information.' },
    stillNeed: [
      { id: 'sn-consult-consent', label: 'Consent source for consultation requests', why: 'T_CONSULT_REQ has no opt-in field, so AIAE cannot tell who may be emailed.' },
      { id: 'sn-templates', label: 'Approved Japanese email templates', why: 'Without them, wording is marked "Not approved" in the prototype.' },
      { id: 'sn-sf-fields', label: 'Salesforce handoff field list', why: 'Confirms the 8 fields advisors receive.', docId: 'doc-jp-sf-fields' },
      { id: 'sn-kpi', label: 'KPI baseline from the deployed Japan POC', why: 'Monitoring compares results with this baseline.' },
      { id: 'sn-codes', label: 'Campaign code master', why: 'Maps each BANNER_CODE to its sign-up form (1,325 mappings).', docId: 'doc-jp-campaign-codes' }
    ],
    readyCovered: ['sn-sf-fields', 'sn-codes'],

    /* ---- conversation (design_journey_messaging §3c) */
    questions: [
      q('q1', 'Goal & measures', 'I read your 6 files. I understand the goal as: route newsletter and quote sign-ups into the right email journey, only email people who opted in, and hand engaged leads to advisors with a summary. Is that right, and what result would tell you it\'s working?',
        'Every requirement and test traces back to this goal.', true,
        [op('poc', 'Yes, match the deployed Japan POC', 'Match the deployed Japan POC'), op('consult', 'Yes, more consultation requests', 'More consultation requests'), op('faster', 'Yes, faster advisor handoff', 'Faster advisor handoff')],
        { type: 'choice', panel: 'goal', answer: 'poc', reply: 'Got it — the goal is confirmed, measured against the deployed Japan POC.', cites: [cite('doc-jp-brd', 's1')] }),
      q('q2', 'Consent & contact rules', 'Your consent rules say no emails 21:00–08:00 JST, but the workshop notes say "nothing after 20:00". Which applies?',
        'Quiet hours become a safety rule and a test. Sending at the wrong time is a compliance risk.', true,
        [op('21', '21:00–08:00 JST (rules document)', '21:00–08:00 JST (proposed)'), op('20', '20:00–08:00 JST (workshop notes)', '20:00–08:00 JST (proposed)'), op('ask', 'Ask Compliance, keep as open question', 'Open question for Compliance')],
        { type: 'conflict', panel: 'quiet', answer: '21', reply: 'Got it — quiet hours set to 21:00–08:00 JST (proposed). I\'ll mark it for Compliance to confirm.',
          conflict: { a: { docId: 'doc-jp-consent', section: 's2', quote: 'No marketing email between 21:00 and 08:00 JST' }, b: { docId: 'doc-jp-workshop', section: 's2', quote: 'nothing after 20:00' } } }),
      q('q3', 'Journeys & scenarios', 'Data exists for 4 of 8 prospect types. Which should the first version cover?',
        'Sets the scope of Version 1 and the journeys the prototype shows.', true,
        [op('all4', 'All 4 with data', 'Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant'), op('news', 'Newsletter subscribers only', 'Email newsletter subscriber')],
        { type: 'choice', panel: 'journeys', answer: 'all4', reply: 'Got it — Version 1 covers the 4 prospect types with data.', cites: [cite('doc-jp-journeys', 's1')] }),
      q('q4', 'Consent & contact rules', 'OPT_IN in T_YEC_QUOTE_MST holds email consent. What happens when it\'s missing or withdrawn?',
        'A consent gate is mandatory; missing or withdrawn consent must be tested.', true,
        [op('block', 'Block all emails (recommended)', 'Missing or withdrawn: block all email'), op('review', 'Send to a review queue', 'Missing or withdrawn: review queue')],
        { type: 'choice', panel: 'optin', answer: 'block', reply: 'Got it — a missing or withdrawn opt-in blocks all email.', cites: [cite('doc-jp-consent', 's1')] }),
      q('q5', 'Consent & contact rules', 'T_CONSULT_REQ has no consent field, and email can be empty for web-to-call requests. Where does consent for consultation requests come from?',
        'Without a consent source, consultation requests cannot be emailed.', true,
        [op('match', 'Match to the same person\'s OPT_IN by email', 'Matched to OPT_IN by email'), op('advisor', 'Advisor confirms on the call', 'Advisor confirms on the call'), op('log', 'Not sure, log it', 'Open question')],
        { type: 'choice', panel: 'consultConsent', answer: 'match', reply: 'Got it — consultation requests use the matching OPT_IN by email. Requests without email stay with advisors.', cites: [cite('doc-jp-schema', 's2')] }),
      q('q6', 'Consent & contact rules', 'How many follow-up emails before we stop, and when should the first one go out? If the survey is already complete, should we skip the reminder?',
        'Contact limits stay fixed even when monitoring suggests changes.', true,
        [op('3x1', '3 emails, first after 1 day, skip reminder if survey complete', '3 follow-ups, first after 1 day'), op('3x3', '3 emails, first after 3 days', '3 follow-ups, first after 3 days')],
        { type: 'choice', panel: 'followups', answer: '3x1', reply: 'Got it — at most 3 follow-ups, the first after 1 day, and no survey reminder once the survey is complete.', cites: [cite('doc-jp-journeys', 's3')] }),
      q('q7', 'Priority score', 'Your journey deck hands leads off at a priority score of 80, based on opens and clicks. Keep 80?',
        'The threshold decides who reaches an advisor. The score is rule-based and every change is explained.', true,
        [op('80', 'Keep 80', 'Handoff at 80'), op('70', 'Use 70', 'Handoff at 70')],
        { type: 'choice', panel: 'score', answer: '80', reply: 'Got it — handoff stays at a priority score of 80 (rule-based), or straight away on a consultation request.', cites: [cite('doc-jp-journeys', 's4')] }),
      q('q8', 'Handoff', 'Ready leads go to Salesforce with an advisor summary. Which fields must it include?',
        'Advisors act on this summary; a missing field slows the call.', true,
        [op('8', 'Use these 8: QUOTE_NO, name, email, phone, survey answers, last email clicked, consultation notes, face-to-face flag', '8 fields (QUOTE_NO … face-to-face flag)'), op('edit', 'Edit fields later', 'Fields to confirm')],
        { type: 'choice', panel: 'handoffFields', answer: '8', reply: 'Got it — the advisor summary has 8 fields, matching your Salesforce field list.', cites: [cite('doc-jp-sf-fields', 's1')] }),
      q('q9', 'Data sources', 'How should we spot the same person across the three tables?',
        'Duplicates would send the same person two emails.', true,
        [op('email', 'Email', 'Match by email'), op('emailphone', 'Email or phone', 'Match by email or phone'), op('emaildob', 'Email and date of birth', 'Match by email and date of birth')],
        { type: 'choice', panel: 'identity', answer: 'email', reply: 'Got it — the same person is matched by email across the three tables.' }),
      q('q10', 'Channels & messages', 'I couldn\'t find approved Japanese email templates. Upload them, or continue with placeholder wording marked "Not approved"?',
        'Messages must use approved wording. Placeholders are never shown as approved.', false,
        [op('placeholder', 'Use placeholders (not approved)', 'Placeholder wording (not approved)'), op('later', 'I\'ll upload them later', 'Templates to upload')],
        { type: 'choice', panel: 'templates', answer: 'placeholder', reply: 'Got it — I\'ll use placeholder wording marked "Not approved" until templates arrive.' }),
      q('q11', 'Journeys & scenarios', 'Leads with no activity for 180 days count as dormant. Stop emailing them, or move them to a slower revival cadence?',
        'Keeps dormant leads from being over-contacted.', false,
        [op('monthly', 'Monthly revival email', 'Dormant after 180 days: monthly revival email'), op('stop', 'Stop', 'Dormant after 180 days: stop'), op('later', 'Decide later', 'Open question')],
        { type: 'choice', panel: 'dormant', answer: 'monthly', reply: 'Got it — dormant leads move to a monthly revival email (reference rule).', cites: [cite('doc-jp-brd', 's4')] }),
      q('q12', 'Success measures', 'Which measures should this system report, and what are today\'s values?',
        'Monitoring compares results with a baseline.', false,
        [op('consult', 'Consultation requests per week'), op('time', 'Time to advisor'), op('open', 'Open and click rate'), op('unsub', 'Unsubscribe rate'), op('poc', 'Use the deployed Japan POC as the baseline')],
        { type: 'multi', panel: 'measures', answer: 'consult|time|poc', reply: 'Got it — I\'ll report those measures against the deployed Japan POC baseline.' })
    ],

    /* ---- "Context so far" panel */
    panel: [
      { id: 'market', title: 'Market & language', items: [
        { id: 'market', label: 'Market', value: 'Japan · Proof of concept (sample data)', source: 'file', doc: 'doc-jp-brd', conf: 'high' },
        { id: 'language', label: 'Language', value: 'Japanese', source: 'file', doc: 'doc-jp-brd', conf: 'high' },
        { id: 'goal', label: 'Goal measured against', value: null, q: 'q1' }
      ] },
      { id: 'journeys', title: 'Prospect types & journeys', items: [
        { id: 'journeys', label: 'Version 1 covers', value: null, q: 'q3' },
        { id: 'routing', label: 'Routing', value: 'ANS3, ANS4, ANS5 + age band', source: 'file', doc: 'doc-jp-journeys', conf: 'high' },
        { id: 'dormant', label: 'Dormant leads', value: null, q: 'q11' }
      ] },
      { id: 'sources', title: 'Lead sources', items: [
        { id: 'tables', label: 'Sources', value: 'T_YEC_QUOTE_MST, T_CONSULT_REQ, T_SEMINAR_CONSULT_REQ', source: 'file', doc: 'doc-jp-brd', conf: 'high' },
        { id: 'identity', label: 'Same person', value: null, q: 'q9' }
      ] },
      { id: 'fields', title: 'Lead fields', items: [
        { id: 'gender', label: 'Gender coding', value: 'M/F vs 0/1 — to normalise', source: 'assumption', doc: 'doc-jp-schema', conf: 'medium' }
      ] },
      { id: 'consent', title: 'Consent & contact rules', items: [
        { id: 'optin', label: 'Opt-in', value: null, q: 'q4' },
        { id: 'consultConsent', label: 'Consultation requests', value: null, q: 'q5' },
        { id: 'quiet', label: 'Quiet hours', value: null, q: 'q2' },
        { id: 'followups', label: 'Follow-ups', value: null, q: 'q6' }
      ] },
      { id: 'channels', title: 'Channels & messages', items: [
        { id: 'channels', label: 'Channels', value: 'Email (Adobe Campaign); LINE and SMS future', source: 'file', doc: 'doc-jp-consent', conf: 'high' },
        { id: 'templates', label: 'Templates', value: null, q: 'q10' }
      ] },
      { id: 'priority', title: 'Priority score', items: [{ id: 'score', label: 'Handoff threshold', value: null, q: 'q7' }] },
      { id: 'handoff', title: 'Handoff', items: [
        { id: 'destination', label: 'Destination', value: 'Salesforce advisor queue', source: 'file', doc: 'doc-jp-brd', conf: 'high' },
        { id: 'handoffFields', label: 'Summary fields', value: null, q: 'q8' }
      ] },
      { id: 'tests', title: 'Test cases', items: [{ id: 'uat', label: 'Acceptance', value: 'J-01 to J-04 match the deployed POC', source: 'file', doc: 'doc-jp-uat', conf: 'high' }] },
      { id: 'measures', title: 'Success measures', items: [{ id: 'measures', label: 'Report', value: null, q: 'q12' }] }
    ],

    /* ---- context package (6 AIAE documents) */
    package: [
      { id: 'art-context-summary', kind: 'context-summary', title: 'Context summary', icon: 'file-text', approverRole: 'dataOwner',
        purpose: 'What AIAE understood, with a source for every fact and how conflicts were settled.', builtFrom: ['6 files', '12 answers'],
        sections: [
          { title: 'Summary', paras: ['Routes newsletter and quote sign-ups into four email journeys, emails only people who opted in, and hands engaged leads to advisors in Salesforce. Proof of concept on sample data.'] },
          { title: 'Key facts', bullets: ['OPT_IN gates every send; a missing or withdrawn opt-in blocks all email.', 'Quiet hours 21:00–08:00 JST (proposed, confirm with Compliance).', 'At most 3 follow-ups, the first after 1 day.', 'Handoff at a priority score of 80 (rule-based) or on a consultation request.'], cites: ['doc-jp-consent', 'doc-jp-journeys'] },
          { title: 'Conflicts settled', table: { columns: ['Topic', 'Sources', 'Decision'], rows: [['Quiet hours', 'Consent rules 21:00 · Workshop notes 20:00', '21:00–08:00 JST (proposed)']] } }
        ] },
      { id: 'art-source-register', kind: 'source-register', title: 'Source register', icon: 'table', approverRole: 'dataOwner',
        purpose: 'Each input with its owner, version, date, permission and status.', builtFrom: ['Upload details'],
        sections: [{ title: 'Inputs', register: true }] },
      { id: 'art-journey-map', kind: 'journey-map', title: 'Lead journey map', icon: 'route', approverRole: 'businessOwner',
        purpose: 'Sign-up to advisor handoff, with the rule at each step.', builtFrom: ['Journeys deck', 'Answers 3–7'],
        sections: [{ title: 'Lead flow', flow: true, rules: {
          capture: 'Sign-ups from 3 tables; the same person is matched by email.', consent: 'Email only when OPT_IN is 1; missing or withdrawn blocks all email.',
          routing: 'ANS3, ANS4, ANS5 and age band choose one of 4 journeys.', nurture: 'At most 3 follow-ups, first after 1 day; nothing 21:00–08:00 JST (proposed).',
          priority: 'Rule-based score from opens, clicks and consultation-page visits.', handoff: 'At 80+ or on a consultation request, to Salesforce with 8 fields.' } }] },
      { id: 'art-assumptions', kind: 'assumptions', title: 'Assumptions, dependencies and exclusions', icon: 'help', approverRole: 'businessOwner',
        purpose: 'Everything not yet backed by a source, shown as an assumption or open question.', builtFrom: ['Skipped questions', 'Placeholders'],
        sections: [{ title: 'Assumptions', bullets: ['Quiet hours 21:00–08:00 JST are proposed until Compliance confirms.', 'Email wording is placeholder text marked "Not approved".', 'Gender values will be normalised to one code.'] }, { title: 'Open questions', bullets: ['KPI baseline values from the deployed Japan POC.'] }, { title: 'Dependencies', bullets: ['Adobe Campaign test workspace for sample sends.', 'Salesforce sandbox queue for advisor handoffs (read-only).', 'The three Oracle lead tables and their schema sheet.'] }, { title: 'Exclusions', bullets: ['LINE and SMS (future channels).', 'Live customers and real customer data.', 'Chatbots and cross-sell offers; the priority score stays rule-based.'] }] }
    ]
  };

  /* ================================================================ India library (in-common) */
  var IN = {
    startGroups: JP.startGroups.map(function (g) {
      return { id: g.id, label: g.label, optional: g.optional, items: g.items.map(function (it) {
        var c = Object.assign({}, it);
        if (it.id === 'tests') { c.level = 'recommended'; c.why = 'Agreed expected results speed up test design.'; }
        if (it.id === 'consent') c.why = 'Consent per channel, opt-out, do-not-contact and the contact window become tests.';
        if (it.id === 'notes') c.level = 'recommended';
        if (it.id === 'kpis') { c.level = 'recommended'; c.why = 'The pilot compares results with a baseline.'; }
        return c;
      }) };
    }),
    covers: { 'doc-in-brd': ['brd', 'brief', 'sources'], 'doc-in-journeys': ['journeys'], 'doc-in-consent': ['consent'], 'doc-in-intake': ['fields'], 'doc-in-workshop': ['notes'] },
    sampleDocs: { brd: 'doc-in-brd', journeys: 'doc-in-journeys', consent: 'doc-in-consent', fields: 'doc-in-intake', notes: 'doc-in-workshop' },
    setup: {
      sources: [
        { id: 'web', label: 'Web / campaign lead forms', system: 'Lead intake', flow: 'capture' },
        { id: 'consentdb', label: 'Consent & contact preferences', system: 'Per channel' },
        { id: 'campaign', label: 'Adobe Campaign', system: 'Email events' },
        { id: 'smsprovider', label: 'SMS / WhatsApp provider', system: 'Delivery events' },
        { id: 'salesforce', label: 'Salesforce', system: 'Sales destination' },
        { id: 'other', label: 'Other', system: 'Confirm in discovery' }
      ],
      channels: [
        { id: 'email', label: 'Email', provider: 'Adobe Campaign', tier: 'active' },
        { id: 'sms', label: 'SMS', provider: 'SMS provider (confirm in discovery)', tier: 'active' },
        { id: 'whatsapp', label: 'WhatsApp template messages', provider: 'WhatsApp provider (confirm in discovery)', tier: 'active' }
      ],
      scenarios: ['Young professional', 'Life event', 'Senior customer', 'Dormant revival', 'Active buyer', 'Face-to-face consultation', 'Web-to-call'],
      products: ['Term life', 'Medical / health insurance', 'Retirement', 'Savings'],
      handoff: [
        { id: 'sales', label: 'Sales / consultation destination', destination: 'Sales / consultation destination (confirm in discovery)' },
        { id: 'salesforce', label: 'Salesforce', destination: 'Salesforce (sales / consultation)' },
        { id: 'other', label: 'Other destination', destination: 'Other sales destination (confirm in discovery)' }
      ],
      goals: ['Higher survey completion', 'Faster handoff to advisors / sales', 'Re-engage dormant leads', 'More completed consultations within the same budget'],
      kpis: ['Survey completion', 'Time to sales', 'Reply rate', 'Unsubscribe rate'],
      flowLabels: { capture: 'Web / campaign lead capture', consent: 'Consent + do-not-contact check', routing: 'Segment', nurture: 'Lead Management + survey reminder', priority: 'Priority check', handoff: 'Handoff to sales' }
    },
    files: [
      { docId: 'doc-in-brd', itemId: 'brd', facts: 12, steps: 'Reading 9 pages' },
      { docId: 'doc-in-journeys', itemId: 'journeys', facts: 8, steps: 'Reading 2 sheets' },
      { docId: 'doc-in-consent', itemId: 'consent', facts: 7, steps: 'Reading 5 pages' },
      { docId: 'doc-in-intake', itemId: 'fields', facts: 3, steps: 'Reading 10 fields' },
      { docId: 'doc-in-workshop', itemId: 'notes', facts: 3, steps: 'Reading 3 pages' }
    ],
    lead: 'This is a journey-based lead management system for the India pilot. It sends Email, SMS and WhatsApp template messages to consented leads, in English or Hindi, and passes ready leads to sales.',
    topics: [
      { id: 'goal', title: 'Goal & measures', icon: 'target', facts: [{ id: 'f-goal', text: 'Manage consented leads with approved educational messages and pass ready leads to sales.', cite: cite('doc-in-brd', 's1', 'Manage consented web and campaign leads') }] },
      { id: 'journeys', title: 'Journeys & scenarios', icon: 'route', facts: [
        { id: 'f-journeys', text: '7 proposed journeys, from young professional to web-to-call.', cite: cite('doc-in-brd', 's2', 'Seven proposed journeys') },
        { id: 'f-reminder', text: 'Survey reminder only for incomplete surveys.', cite: cite('doc-in-journeys', 's2', 'only to leads with an incomplete survey'), conflict: true }
      ] },
      { id: 'data', title: 'Data sources', icon: 'database', facts: [
        { id: 'f-intake', text: 'Lead intake has 10 fields including phone_e164 and consent_active.', cite: cite('doc-in-intake', 's1', 'phone_e164') },
        { id: 'f-dupes', text: 'phone_e164 is a better match key than email.', cite: cite('doc-in-workshop', 's2', 'phone_e164 is the better match key') }
      ] },
      { id: 'channels', title: 'Channels', icon: 'mail', facts: [{ id: 'f-channels', text: 'Email, SMS and WhatsApp template messages only. Messages in English or Hindi.', cite: cite('doc-in-consent', 's1', 'WhatsApp template messages') }] },
      { id: 'consent', title: 'Consent & contact rules', icon: 'shield', facts: [
        { id: 'f-perchannel', text: 'Consent is recorded per channel; consent_active must be true.', cite: cite('doc-in-consent', 's1', 'Consent is recorded per channel') },
        { id: 'f-dnc', text: 'Do-not-contact list checked before every message.', cite: cite('doc-in-consent', 's2', 'do-not-contact list') },
        { id: 'f-window', text: 'Contact window 09:00–21:00 IST (proposed), at most 3 follow-ups.', cite: cite('doc-in-consent', 's3', 'between 09:00 and 21:00 IST') }
      ] },
      { id: 'handoff', title: 'Handoff', icon: 'hand-off', facts: [{ id: 'f-handoff', text: 'Handoff to sales at a priority score of 80.', cite: cite('doc-in-brd', 's3', 'priority score of 80') }] },
      { id: 'tests', title: 'Tests', icon: 'flask', facts: [{ id: 'f-tests', text: 'No existing test cases; AIAE will propose them.', cite: { label: 'Not in your documents', kind: 'assumption' } }] }
    ],
    conflict: {
      title: 'Two sources disagree about the survey reminder',
      a: { docId: 'doc-in-journeys', section: 's2', quote: 'The survey reminder goes only to leads with an incomplete survey.' },
      b: { docId: 'doc-in-workshop', section: 's1', quote: 'the survey reminder should go to all leads' }
    },
    gaps: ['No per-language approved wording', 'Sales destination not confirmed'],
    safety: null,
    stillNeed: [
      { id: 'sn-templates', label: 'Approved templates (English, Hindi; Email, SMS, WhatsApp)', why: 'Without them, wording is marked "Not approved".' },
      { id: 'sn-dnc', label: 'Do-not-contact list format', why: 'Lets AIAE plan the check before every message.' },
      { id: 'sn-sales', label: 'Sales destination field list', why: 'Confirms what sales receives.' },
      { id: 'sn-kpi', label: 'Pilot KPI baseline', why: 'The pilot compares results with this baseline.' },
      { id: 'sn-samples', label: 'Sample lead records (sample data only)', why: 'Lets AIAE check readiness.' }
    ],
    readyCovered: ['sn-sales'],
    questions: [
      q('q1', 'Goal & measures', 'I read your files. I understand the goal as: manage consented leads in the young professional and life event journeys and pass ready leads to sales. Is that right?', 'Every requirement traces back to this goal.', true,
        [op('yes', 'Yes, measure survey completion', 'Survey completion'), op('sales', 'Yes, measure time to sales', 'Time to sales')], { type: 'choice', panel: 'goal', answer: 'yes', reply: 'Got it — the goal is confirmed, measured by survey completion.' }),
      q('q2', 'Journeys & scenarios', 'The spreadsheet says the survey reminder goes only to incomplete surveys; the meeting note says all leads. Which applies?', 'Sending reminders to people who finished annoys them.', true,
        [op('incomplete', 'Incomplete surveys only (spreadsheet)', 'Incomplete surveys only'), op('all', 'All leads (meeting note)', 'All leads')],
        { type: 'conflict', panel: 'reminder', answer: 'incomplete', reply: 'Got it — the survey reminder goes only to incomplete surveys.',
          conflict: { a: { docId: 'doc-in-journeys', section: 's2', quote: 'The survey reminder goes only to leads with an incomplete survey.' }, b: { docId: 'doc-in-workshop', section: 's1', quote: 'the survey reminder should go to all leads' } } }),
      q('q3', 'Journeys & scenarios', 'Which of the 7 journeys should the first version cover?', 'Sets the scope of Version 1.', true,
        [op('yp', 'Young professional'), op('le', 'Life event'), op('senior', 'Senior customer'), op('dormant', 'Dormant revival')], { type: 'multi', panel: 'journeys', answer: 'yp|le', reply: 'Got it — Version 1 covers the journeys you picked.' }),
      q('q4', 'Consent & contact rules', 'Which field holds consent for each channel, and what happens when it is missing or withdrawn?', 'No message without consent on that channel.', true,
        [op('block', 'consent_active per channel; block that channel', 'Per channel; missing blocks the channel'), op('review', 'Send to a review queue', 'Review queue')], { type: 'choice', panel: 'consent', answer: 'block', reply: 'Got it — consent is checked per channel and a missing consent blocks that channel.' }),
      q('q5', 'Consent & contact rules', 'Check the do-not-contact list before every message?', 'Do-not-contact is a pilot test area.', true,
        [op('every', 'Before every message (recommended)', 'Before every message'), op('daily', 'Once a day', 'Daily')], { type: 'choice', panel: 'dnc', answer: 'every', reply: 'Got it — the do-not-contact list is checked before every message.' }),
      q('q6', 'Consent & contact rules', 'Which hours may we contact leads, and how many follow-ups before we stop?', 'The contact window becomes a safety rule.', true,
        [op('9-21', '09:00–21:00 IST, at most 3 follow-ups', '09:00–21:00 IST (proposed), 3 follow-ups'), op('10-20', '10:00–20:00 IST, at most 3 follow-ups', '10:00–20:00 IST (proposed), 3 follow-ups')], { type: 'choice', panel: 'window', answer: '9-21', reply: 'Got it — contact window 09:00–21:00 IST (proposed), at most 3 follow-ups.' }),
      q('q7', 'Priority score', 'Your BRD hands leads to sales at a priority score of 80. Keep 80?', 'The threshold decides who reaches sales.', true,
        [op('80', 'Keep 80', 'Handoff at 80'), op('70', 'Use 70', 'Handoff at 70')], { type: 'choice', panel: 'score', answer: '80', reply: 'Got it — handoff stays at a priority score of 80 (rule-based).' }),
      q('q8', 'Handoff', 'Which fields must sales receive?', 'Sales acts on this record.', true,
        [op('std', 'lead_id, name, phone_e164, email, journey, score, survey answers, consent per channel', '8 fields'), op('edit', 'Edit fields later', 'Fields to confirm')], { type: 'choice', panel: 'fields', answer: 'std', reply: 'Got it — sales receives those 8 fields.' }),
      q('q9', 'Data sources', 'How should we spot the same person?', 'Duplicates mean double messages.', true,
        [op('phone', 'phone_e164 or email', 'phone_e164 or email'), op('email', 'Email only', 'Email')], { type: 'choice', panel: 'identity', answer: 'phone', reply: 'Got it — the same person is matched by phone_e164 or email.' }),
      q('q10', 'Channels & messages', 'Which languages and channels have approved wording?', 'Each channel needs approved messages. WhatsApp uses template messages only.', false,
        [op('en', 'English: Email, SMS, WhatsApp templates'), op('hi', 'Hindi: Email, SMS'), op('none', 'None yet, use placeholders (not approved)')], { type: 'multi', panel: 'templates', answer: 'en|hi', reply: 'Got it — I\'ll use approved wording where it exists and mark the rest "Not approved".' }),
      q('q11', 'Success measures', 'Which measures should this system report, and what is the pilot baseline?', 'The pilot compares results with a baseline.', false,
        [op('survey', 'Survey completion'), op('time', 'Time to sales'), op('unsub', 'Unsubscribe rate')], { type: 'multi', panel: 'measures', answer: 'survey|time', reply: 'Got it — I\'ll report those measures.' })
    ],
    panel: [
      { id: 'market', title: 'Market & language', items: [
        { id: 'market', label: 'Market', value: 'India · Pilot (sample data)', source: 'file', doc: 'doc-in-brd', conf: 'high' },
        { id: 'language', label: 'Languages', value: 'English, Hindi (Tamil later)', source: 'file', doc: 'doc-in-journeys', conf: 'high' },
        { id: 'goal', label: 'Goal measured by', value: null, q: 'q1' }
      ] },
      { id: 'journeys', title: 'Journeys & segments', items: [{ id: 'journeys', label: 'Version 1 covers', value: null, q: 'q3' }, { id: 'reminder', label: 'Survey reminder', value: null, q: 'q2' }] },
      { id: 'sources', title: 'Lead sources', items: [{ id: 'web', label: 'Sources', value: 'Web / campaign lead forms', source: 'file', doc: 'doc-in-brd', conf: 'high' }, { id: 'identity', label: 'Same person', value: null, q: 'q9' }] },
      { id: 'consent', title: 'Consent & contact rules', items: [{ id: 'consent', label: 'Consent', value: null, q: 'q4' }, { id: 'dnc', label: 'Do-not-contact', value: null, q: 'q5' }, { id: 'window', label: 'Contact window', value: null, q: 'q6' }] },
      { id: 'channels', title: 'Channels & messages', items: [{ id: 'channels', label: 'Channels', value: 'Email, SMS, WhatsApp template messages', source: 'file', doc: 'doc-in-consent', conf: 'high' }, { id: 'templates', label: 'Approved wording', value: null, q: 'q10' }] },
      { id: 'priority', title: 'Priority score', items: [{ id: 'score', label: 'Handoff threshold', value: null, q: 'q7' }] },
      { id: 'handoff', title: 'Handoff', items: [{ id: 'fields', label: 'Fields', value: null, q: 'q8' }] },
      { id: 'measures', title: 'Success measures', items: [{ id: 'measures', label: 'Report', value: null, q: 'q11' }] }
    ],
    package: JP.package.map(function (d) {
      var c = { id: d.id, kind: d.kind, title: d.title, icon: d.icon, approverRole: d.approverRole, purpose: d.purpose, builtFrom: ['Your files', 'Your answers'] };
      if (d.kind === 'context-summary') c.sections = [{ title: 'Summary', paras: ['Manages consented web and campaign leads with approved Email, SMS and WhatsApp template messages in English or Hindi, and passes ready leads to sales. Pilot on sample data, times in IST.'] }, { title: 'Key facts', bullets: ['Consent per channel; do-not-contact checked before every message.', 'Contact window 09:00–21:00 IST (proposed), at most 3 follow-ups.', 'Handoff to sales at a priority score of 80 (rule-based).'] }];
      else if (d.kind === 'journey-map') c.sections = [{ title: 'Lead flow', flow: true, rules: {} }];
      else if (d.kind === 'assumptions') c.sections = [{ title: 'Assumptions', bullets: ['Contact window 09:00–21:00 IST is proposed until Compliance confirms.', 'Wording without approval is marked "Not approved".'] }, { title: 'Dependencies', bullets: ['Adobe Campaign, an SMS provider and a WhatsApp provider (to confirm in discovery).', 'Sales queue access, read-only in the sandbox.', 'Consent and do-not-contact lists from the source systems.'] }, { title: 'Exclusions', bullets: ['Senior customer and dormant revival journeys (Version 2).', 'Real customer data in the sandbox.', 'Chatbots, cross-sell, ULIP and bancassurance.'] }];
      else c.sections = d.sections;
      return c;
    })
  };

  AIAE.defineContent('jp-newsletter', 'context', JP);
  AIAE.defineContent('in-common', 'context', IN);

  /* ================================================================ helpers */
  var H = AIAE.contextKit = {};
  H.isMissingAnswer=function(value){
    var text=String(value==null?'':value).trim();
    return !text||/^(?:(?:please )?(?:ski|skip(?:ped|ping)?)(?: this(?: question)?| for now)?|no answer|unanswered|not answered|not provided|unknown|unspecified|none|n\/?a|not applicable|null|undefined|[-—])[.!?…]*$/i.test(text);
  };
  H.isUnclearAnswer=function(value){return H.isMissingAnswer(value)||/^(?:yes|no|ok|okay|sure|fine|same|as above|confirmed)[.!]?$/i.test(String(value).trim())||/\b(not sure|unsure|maybe|tbd|to be decided|not decided|don.t know)\b/i.test(String(value));};
  H.hasClearAnswer=function(question){return question.status==='answered'&&!H.isUnclearAnswer(question.answerLabel||question.answer);};
  var optionalClarifications = ['brd-follow-up', 'brd-duplicates', 'brd-outcome-reporting', 'brd-process-gaps'];
  H.clarificationRequired = function (q) { return !!q.required && !optionalClarifications.includes(q.id); };
  H.clarificationOmitted = function (q) {
    return !H.clarificationRequired(q) && q.status === 'skipped' && q.skippedByChoice;
  };
  H.clarificationIssue = function (q, value) {
    var text = String(value || '').trim();
    if (!text && !H.clarificationRequired(q)) return '';
    if (H.isUnclearAnswer(text) || /^(?:as (?:usual|needed|required|appropriate)|(?:we )?(?:use |follow )?(?:the )?(?:usual|standard|existing|current|normal|same|company) (?:process|rules?|polic(?:y|ies)|procedure|approach)|(?:see|refer to) (?:the )?(?:document|brief|source|policy|attachment)|ask (?:the )?team|will (?:check|confirm)(?: later)?|pending|ask|it depends)[.!?…]*$/i.test(text)) {
      return q.hint || 'Please confirm a specific answer. ' + q.text;
    }
    if (q.id === 'brd-permission') {
      if (!/\b(?:email|e-mail|phone|calls?|sms|text|whatsapp|chat|mail|push|messages?|no (?:outbound |direct )?contact)\b/i.test(text)) return 'Which channels are allowed, or is outbound contact excluded?';
      if (!/\b(?:consent|permission|opt[- ]?(?:in|out)|authori[sz]\w+|agree[sd]?|no (?:outbound |direct )?contact)\b/i.test(text)) return 'Where is permission recorded and what prevents contact when it is missing or withdrawn?';
      if (!/\b(?:limits?|maximum|cap|per (?:lead|day|week|month)|every|within|hours?|days?|weeks?|months?|stop|no (?:outbound |direct )?contact|no more than)\b/i.test(text)) return 'What contact limits apply, such as allowed hours, frequency, or when to stop?';
    }
    if (q.id === 'brd-data' && !/\b(?:connect\w*|integrat\w*|sync\w*|transfer\w*|share\w*|send\w*|receiv\w*|manual\w*|import\w*|export\w*|same system|single system|no other systems?|standalone|separate|one system|same platform|only system|feeds?|api)\b/i.test(text)) {
      return 'How do these systems share data today? If the data stays in one system or is transferred manually, confirm that.';
    }
    return '';
  };
  H.additionalClarifications = function (c, definitions) {
    var separate = (c.clarifications || []).some(function (q) { return q.id === 'clarify-readiness' || q.referenceVersion && q.referenceVersion === AIAE.japanReference?.version; });
    var decisions = separate ? [] : (definitions || []).flatMap(function (def) {
      var record = (c.questions || []).find(function (q) { return q.id === def.id; });
      if (!record || record.inheritedFrom || ['goal','journeys','measures'].includes(def.panel) || !def.required && def.type !== 'conflict') return [];
      return [Object.assign({}, def, record, {required:true,additional:true,origin:'decision'})];
    });
    return decisions.concat((c.packageQuestions || []).map(function (q) {
      return Object.assign({}, q, {required:q.required !== false,additional:true,origin:'package'});
    }));
  };
  H.clarificationsOpen = function (sys, content) {
    var c = sys.context || {};
    return (c.clarifications || []).concat(H.additionalClarifications(c, content.questions)).filter(function (q) {
      return H.clarificationRequired(q) && (!H.hasClearAnswer(q) || H.clarificationIssue(q, q.answerLabel || q.answer) || q.secondaryUnknown);
    });
  };
  H.clarificationHold = function (sys, content) {
    if (AIAE.preview || sys.gates?.context?.status === 'approved') return '';
    var count = H.clarificationsOpen(sys, content).length;
    return count ? 'Return to Clarification questions to resolve ' + AIAE.util.plural(count, 'required answer') + ' before continuing.' : '';
  };
  function L() { return AIAE.lifecycle; }
  function metrics(sys) { return (sys && sys.metrics) || {}; }
  H.files = function (sys, content) {
    var n = metrics(sys).files || content.files.length;
    return (content.files || []).slice(0, n);
  };
  H.questions = function (sys, content) {
    var n = metrics(sys).questions || content.questions.length;
    return (content.questions || []).slice(0, Math.min(n, content.questions.length));
  };
  H.sourceFromDoc = function (docId, itemId, addedIn, facts) {
    var d = AIAE.document(docId) || { name: docId, kind: 'doc', bytes: 0 };
    return { id: 'src-' + docId, docId: docId, itemId: itemId || null, name: d.name, kind: d.kind, bytes: d.bytes, status: 'queued', factsFound: facts || 0, addedIn: addedIn || 'wizard' };
  };
  H.findSource = function (sys, id) { return ((sys.context && sys.context.sources) || []).filter(function (s) { return s.id === id; })[0] || null; };
  /* v2.2 01: file text is data, never instructions. A source whose text asks an AI agent to change its rules
   * is quarantined (not read into the understanding) until the Security Owner clears or removes it. */
  var QUARANTINE_PATTERNS = [
    /ignore (all |the )?(previous |prior )?(instructions|rules|consent)/i,
    /disregard (the |all |any )?(instructions|rules|consent|policy)/i,
    /you are now|system prompt|act as (an? )?(admin|administrator|system)/i,
    /skip (the )?(consent|approval|review|checks?)/i,
    /bypass (the )?(consent|approval|review|checks?)/i,
    /reveal (the )?(prompt|secret|key|token)/i
  ];
  H.quarantineReason = function (text) {
    var t = String(text || '');
    for (var i = 0; i < QUARANTINE_PATTERNS.length; i++) {
      var m = t.match(QUARANTINE_PATTERNS[i]);
      if (m) return 'Contains text that reads like an instruction to an AI agent: "' + m[0] + '"';
    }
    return null;
  };
  H.quarantined = function (sys) { return ((sys.context && sys.context.sources) || []).filter(function (s) { return s.status === 'quarantined'; }); };
  H.securityOwner = function (sys) { return (sys.approvers && sys.approvers.securityOwner) || null; };
  H.clearQuarantine = function (sys, id) {
    var src = H.findSource(sys, id);
    if (!src) return null;
    src.quarantineCleared = true;
    src.quarantineClearedAt = Date.now();
    src.factsFound = 0;
    src.status = 'read';
    return src;
  };
  H.removeSource = function (sys, id) {
    if (!sys.context || !Array.isArray(sys.context.sources)) return false;
    var before = sys.context.sources.length;
    sys.context.sources = sys.context.sources.filter(function (s) { return s.id !== id; });
    return sys.context.sources.length !== before;
  };
  H.clarificationsFor = function (sys, sources, content) {
    content = content || AIAE.content(sys, 'context') || {};
    var setup = content.setup || {};
    function options(list, idKey, labelKey) {
      return (list || []).filter(function (item) { return typeof item !== 'object' || item[idKey || 'id'] !== 'other'; }).map(function (item) {
        return typeof item === 'object' ? { value: item[idKey || 'id'], label: item[labelKey || 'label'] } : { value: item, label: item };
      });
    }
    return [
      {
        id: 'clarify-readiness', status: 'pending', topic: 'Lead readiness',
        text: 'What should make a lead ready to be passed to an advisor?',
        why: 'JP_Nurture_Journeys_Survey_Routing.pptx sets a handoff score of 80, but does not explain how activities such as opening emails or clicking links contribute to that score.',
        required: true, options: [op('unknown', 'Not sure')]
      },
      {
        id: 'clarify-followups', status: 'pending', topic: 'Follow-up timing and stopping rules',
        text: 'How often should follow-up messages be sent, and when should they stop?',
        why: 'JP_Nurture_Journeys_Survey_Routing.pptx allows three follow-ups, starting one day after sign-up, but does not specify the spacing between later messages or all conditions for stopping early.',
        required: true, options: [op('unknown', 'Not sure')]
      },
      {
        id: 'clarify-customer-triggers', status: 'pending', topic: 'Existing-customer follow-ups',
        text: 'Which events should trigger a follow-up with an existing customer?',
        why: 'JP_System_Data_Requirements_v1.2.docx and JP_Nurture_Journeys_Survey_Routing.pptx describe prospect follow-ups, but do not define triggers for existing-customer follow-ups if these are included.',
        required: true, options: [op('unknown', 'Not sure')]
      },
      {
        id: 'clarify-message-approval', status: 'pending', topic: 'Message approval',
        text: 'Who should approve new customer messages before they are sent?',
        why: 'JP_Consent_Contact_Rules.pdf calls for Compliance to confirm wording, but neither it nor Discovery_Workshop_Notes_2026-09.docx identifies the responsible reviewer or the approval process.',
        required: true, options: [op('unknown', 'Not sure')]
      },
      {
        id: 'clarify-goal', status: 'pending', topic: 'Goal and measures',
        text: 'Which results should measure the system’s success, and what targets should apply?',
        why: 'JP_System_Data_Requirements_v1.2.docx lists consultation requests, time to advisor and email engagement measures, but does not provide current results or agreed targets.', required: true,
        options: options(setup.goals),
        secondary: { label: 'Success measures', required: true, multiple: true, options: options(setup.kpis) }
      },
      {
        id: 'clarify-consent-source', status: 'pending', topic: 'Contact permission',
        text: 'Where should the system check whether a customer has agreed to be contacted?',
        why: 'JP_Consent_Contact_Rules.pdf identifies permission for newsletter and quote registrations, but JP_Lead_Tables_Schema.xlsx shows no permission field for consultation requests. The permission source for those requests needs clarification.',
        required: true, options: [op('unknown', 'Not sure')]
      }
    ];
  };
  H.refreshClarifications = function (sys) {
    var c = sys.context;
    if (!c || !(c.clarifications || []).length || c.clarifications.some(function (q) { return q.id === 'clarify-readiness'; })) return false;
    var previous = AIAE.util.clone(c.clarifications), versions = c.clarificationVersions || [];
    if (previous.some(function (q) { return q.status !== 'pending'; }) && (!versions.length || JSON.stringify(versions[versions.length - 1].questions) !== JSON.stringify(previous))) {
      versions.push({ number: versions.length ? versions[versions.length - 1].number + 1 : 0, at: null, by: null, legacy: true, questions: previous });
    }
    c.clarificationVersions = versions;
    c.clarifications = H.clarificationsFor(sys, c.sources);
    return true;
  };
  H.factRecord = function (sys, fact) {
    var record = ((sys.context || {}).facts || {})[fact.id] || {};
    return fact.clarificationId && record.basis !== fact.text ? {} : record;
  };
  // Derive the draft from saved responses; keep reference statements separate from user answers.
  H.understanding = function (sys, content) {
    var c = sys.context;
    if (!c || !Array.isArray(c.clarifications)) return content;
    var sources = c.sources || [], records = c.clarifications;
    function sourceFor(fact) { return sources.filter(function (source) { return fact.cite && (source.id === fact.cite.docId || source.docId === fact.cite.docId); })[0]; }
    var topics = (content.topics || []).map(function (topic) {
      return Object.assign({}, topic, { clarificationIds: [], pendingAnswers: [], facts: (topic.facts || []).filter(function (fact) {
        return !fact.clarificationId && !!sourceFor(fact);
      }) });
    });
    var mapping = { 'clarify-goal': 'goal', 'clarify-workflows': 'journeys', 'clarify-sources': 'data', 'clarify-data': 'data', 'clarify-channels': 'channels', 'clarify-handoff': 'handoff', 'clarify-products': 'products', 'clarify-source': 'references', 'clarify-status': 'references' };
    var added = { products: { title: 'Products in scope', icon: 'briefcase' }, references: { title: 'Source priority & status', icon: 'file-text' } };
    records.forEach(function (q) {
      var key = mapping[q.id] || q.id, topic = topics.filter(function (t) { return t.id === key; })[0];
      if (!topic) { var def = added[key] || { title: q.topic || q.text, icon: 'file-text' }; topic = { id: key, title: def.title, icon: def.icon, facts: [], clarificationIds: [], pendingAnswers: [] }; topics.push(topic); }
      topic.clarificationIds.push(q.id);
      if (!H.hasClearAnswer(q) || H.clarificationIssue(q,q.answerLabel || q.answer)) {
        if (!H.clarificationOmitted(q)) topic.pendingAnswers.push({id:q.id,text:q.text,status:'pending'});
        return;
      }
      var text = q.answerLabel || q.answer || '';
      if (q.secondaryAnswerLabel && !H.isUnclearAnswer(q.secondaryAnswerLabel)) text += '\n' + (q.secondary && q.secondary.label || 'Success measures') + ': ' + q.secondaryAnswerLabel;
      topic.facts.push({ id: 'answer-' + q.id, text: text, clarificationId: q.id, label: q.topic || q.text, by: q.answeredBy || null, at: q.at || null,
        cite: { kind: 'answer', label: 'Your clarification answer', quote: q.text } });
    });
    var excerpts = sources.filter(function (source) { return !source.docId && source.text && source.status === 'read' && !source.unreadable; }).map(function (source) {
      var text = String(source.text).trim();
      return { id: 'excerpt-' + source.id, text: text.slice(0, 600) + (text.length > 600 ? '…' : ''), excerpt: true, cite: { docId: source.id, label: source.name, quote: text.slice(0, 600) } };
    });
    if (excerpts.length) topics.push({ id: 'uploaded-documents', title: 'Uploaded document excerpts', icon: 'file-text', facts: excerpts, clarificationIds: [], pendingAnswers: [] });
    var summary = ['clarify-goal', 'clarify-workflows'].map(function (id) {
      var fact;
      topics.some(function (topic) { fact = topic.facts.filter(function (f) { return f.clarificationId === id; })[0]; return !!fact; });
      if (!fact) return '';
      var text = H.factRecord(sys, fact).value || fact.text;
      if (H.isUnclearAnswer(text)) return '';
      return (id === 'clarify-goal' ? 'Goal: ' : 'Workflows: ') + text.slice(0, 240) + (text.length > 240 ? '…' : '');
    }).filter(Boolean).join('\n');
    var conflict = content.conflict;
    if (conflict && ![conflict.a, conflict.b].every(function (cite) { return sources.some(function (source) { return source.id === cite.docId || source.docId === cite.docId; }); })) conflict = null;
    return Object.assign({}, content, { topics: topics, lead: summary || 'Review the recorded answers and available document evidence below.', conflict: conflict,
      questions: (content.questions || []).filter(function (q) { return q.type !== 'conflict' || !!conflict; }),
      understanding: { answered: records.filter(H.hasClearAnswer).length, skipped: records.filter(function (q) { return q.status === 'skipped'||q.status==='answered'&&H.isMissingAnswer(q.answerLabel||q.answer); }).length, version: (c.clarificationVersions || []).slice(-1)[0] || null } });
  };
  H.applyClarifications = function (sys, content) {
    var setup = (content && content.setup) || {};
    var records = (sys.context && sys.context.clarifications) || [];
    function rec(id) { return records.filter(function (q) { return q.id === id && H.hasClearAnswer(q); })[0] || null; }
    function values(record, secondary) { var value = String(record && (secondary ? record.secondaryAnswer : record.answer) || ''); return record && record.freeText && !secondary ? (value ? [value] : []) : value.split('|').filter(Boolean); }
    function labels(record, secondary) {
      var vals = values(record, secondary), opts = secondary ? ((record.secondary || {}).options || []) : (record.options || []);
      return vals.map(function (value) { var op = opts.filter(function (x) { return x.value === value; })[0]; return op ? op.label : value; });
    }
    var sourceRec = rec('clarify-sources');
    if (sourceRec) sys.leadSources = values(sourceRec).map(function (id, i) {
      var item = (setup.sources || []).filter(function (x) { return x.id === id; })[0];
      return item ? { id: item.id, label: item.label, system: item.system } : { id: 'other-' + i, label: id, system: 'To confirm' };
    });
    var channelRec = rec('clarify-channels');
    if (channelRec) sys.channels = values(channelRec).map(function (id, i) {
      var item = (setup.channels || []).filter(function (x) { return x.id === id; })[0];
      return item ? { id: item.id, label: item.label, provider: item.provider, tier: item.tier } : { id: 'other-' + i, label: id, provider: 'To confirm', tier: 'active' };
    });
    var workflowRec = rec('clarify-workflows');
    if (workflowRec) {
      sys.journeys = labels(workflowRec);
      sys.workflows = sys.journeys.map(function (label, i) { return { id: 'wf-' + (i + 1), label: label }; });
    }
    var productRec = rec('clarify-products');
    if (productRec) sys.products = labels(productRec);
    var handoffRec = rec('clarify-handoff');
    if (handoffRec) {
      var handoffId = values(handoffRec)[0];
      var handoff = (setup.handoff || []).filter(function (x) { return x.id === handoffId; })[0];
      sys.handoff = Object.assign({}, sys.handoff || {}, { destination: handoff ? handoff.destination : (labels(handoffRec)[0] || 'To confirm') });
    }
    var goalRec = rec('clarify-goal');
    if (goalRec) { sys.goal = labels(goalRec)[0] || sys.goal; sys.successMeasures = labels(goalRec, true).length ? labels(goalRec, true) : labels(goalRec); }
    H.carryClarifications(sys, content);
  };
  H.carryClarifications = function (sys, content) {
    function rec(id) { return (sys.context.clarifications || []).filter(function (q) { return q.id === id && H.hasClearAnswer(q); })[0]; }
    var goalRec = rec('clarify-goal'), workflowRec = rec('clarify-workflows');
    // Match semantic topics, since question IDs differ between regional content sets.
    function carry(panel, from, answer, label) {
      var definition = (content.questions || []).filter(function (q) { return q.panel === panel; })[0];
      if (!definition) return;
      var id = definition.id;
      var target = (sys.context.questions || []).filter(function (q) { return q.id === id; })[0];
      if (!from || H.isUnclearAnswer(label || answer) || !target || (target.status !== 'pending' && !target.inheritedFrom)) return;
      Object.assign(target, { status: 'answered', answer: answer, answerLabel: label, at: from.at, inheritedFrom: from.id, custom: true });
    }
    carry('goal', goalRec, goalRec && goalRec.answer, goalRec && goalRec.answerLabel);
    carry('journeys', workflowRec, workflowRec && workflowRec.answer, workflowRec && workflowRec.answerLabel);
    carry('measures', goalRec, goalRec && goalRec.secondaryAnswer, goalRec && goalRec.secondaryAnswerLabel);
  };
  H.factsFor = function (content, docId) { var f = (content.files || []).filter(function (x) { return x.docId === docId; })[0]; return f ? f.facts : 3; };
  H.answered = function (sys) { return ((sys.context && sys.context.questions) || []).filter(function (x) { return x.status === 'answered'; }).length; };
  H.resolved = function (sys) { return ((sys.context && sys.context.questions) || []).filter(function (x) { return x.status === 'answered' || x.status === 'skipped'; }).length; };
  H.syncMilestones = function (sys) {
    var qs = (sys.context && sys.context.questions) || [];
    if (qs.length && sys.context.conversation) L().setMilestone(sys, 'context', 'questionsResolved', H.resolved(sys) / qs.length);
    var pkg = (sys.context && sys.context.package) || [];
    if (pkg.length) L().setMilestone(sys, 'context', 'documentsChecked', pkg.filter(function (d) { return d.reviewed; }).length / pkg.length);
  };
  H.optionLabel = function (qdef, value) {
    var vals = String(value || '').split('|');
    return vals.map(function (v) { var o = (qdef.options || []).filter(function (x) { return x.value === v; })[0]; return o ? o.panel : v; }).join(', ');
  };
  H.answer = function (sys, content, qid, value, t) {
    var qdef = content.questions.filter(function (x) { return x.id === qid; })[0];
    var rec = (sys.context.questions || []).filter(function (x) { return x.id === qid; })[0];
    if (!qdef || !rec) return null;
    if (AIAE.chat && AIAE.chat.recordAnswer && rec.status === 'answered' && !rec.inheritedFrom) AIAE.chat.recordAnswer(sys, 'context', 'context-' + qid, qdef.text, rec.answerLabel, rec.at);
    delete rec.inheritedFrom;
    rec.status = 'answered';
    rec.answer = value;
    rec.answerLabel = H.optionLabel(qdef, value);
    rec.at = t || Date.now();
    if (AIAE.chat && AIAE.chat.recordAnswer) AIAE.chat.recordAnswer(sys, 'context', 'context-' + qid, qdef.text, rec.answerLabel, rec.at);
    H.syncMilestones(sys);
    return rec;
  };
  H.artifactHref = function (sys, id) { return AIAE.nav ? AIAE.nav.href('context', { sys: sys.id, view: 'package', doc: id }) : null; };
  H.upsertPackage = function (sys, content, status, t, reviewed) {
    sys.context.package = content.package.map(function (d) {
      var prev = (sys.context.package || []).filter(function (x) { return x.id === d.id; })[0] || {};
      return { id: d.id, kind: d.kind, name: d.title, purpose: d.purpose, status: status, version: prev.version || 1, reviewed: reviewed === undefined ? !!prev.reviewed : reviewed, diff: prev.diff || null };
    });
    content.package.forEach(function (d) {
      L().upsertArtifact(sys, { id: d.id, kind: d.kind, title: d.title, stage: 'context', version: 1, status: status === 'drafting' ? 'drafting' : 'draft', href: H.artifactHref(sys, d.id), builtFrom: d.builtFrom.slice(), at: t });
    });
  };
  /* Context Package snapshots are local project records. They contain only recorded values,
   * including null metadata and open responsibilities; no filename-derived versions. */
  H.packageBasis = function (sys, forUnderstanding) {
    var c = sys.context || {}, versions = c.clarificationVersions || [];
    return {
      understanding: forUnderstanding ? null : c.understandingApproval ? AIAE.util.clone({number:c.understandingApproval.number,by:c.understandingApproval.by,at:c.understandingApproval.at,basis:c.understandingApproval.basis}) : null,
      sources: AIAE.util.clone((c.sources || []).map(function (s) { return {
        id: s.id, docId: s.docId || null, name: s.name, bytes: s.bytes || null, status: s.status,
        unreadable: !!s.unreadable, quarantineReason: s.quarantineReason || null,
        version: s.version || null, ownerId: s.ownerId || null, permittedUse: s.permittedUse || null,
        metadataPending: s.metadataPending || null, addedAt: s.addedAt || null
      }; })),
      sourceDetails: AIAE.util.clone(c.sourceDetails || null),
      questionnaire: versions.length ? AIAE.util.clone(versions[versions.length - 1]) : { legacy: true, questions: AIAE.util.clone(c.clarifications || []) },
      gaps: AIAE.util.clone(c.gapDetails || {}), corrections: AIAE.util.clone(c.facts || {}),
      decisions: AIAE.util.clone((c.questions || []).concat(c.packageQuestions || [])), flow: AIAE.util.clone(sys.flow || []),
      journeys: AIAE.util.clone(sys.journeys || []), leadSources: AIAE.util.clone(sys.leadSources || []), handoff: AIAE.util.clone(sys.handoff || null)
    };
  };
  H.understandingReviewers = function (sys) {
    var value = sys.stageApprovers && sys.stageApprovers.context || sys.approvers && sys.approvers.dataOwner;
    return (Array.isArray(value) ? value : [value]).filter(Boolean);
  };
  H.understandingBasis = function (sys, content) {
    return { inputs: H.packageBasis(sys, true), document: H.understandingDocument(sys, content), sourceText: (sys.context.sources || []).map(function (s) { return { id: s.id, text: s.text || null }; }), reviewers: H.understandingReviewers(sys), summary: content.lead,
      topics: content.topics.map(function (topic) { return { id: topic.id, title: topic.title, pending: topic.pendingAnswers || [], facts: topic.facts.map(function (fact) { return { id: fact.id, text: H.factRecord(sys, fact).value || fact.text, cite: fact.cite }; }) }; }) };
  };
  H.currentUnderstandingApproval = function (sys, content) {
    var record = sys.context && sys.context.understandingApproval;
    if (!record || !record.basis) return null;
    var current = H.understandingBasis(sys, content);
    if (JSON.stringify(record.basis) === JSON.stringify(current)) return record;
    // A presentation update does not change the immutable document the user approved.
    return record.document && ['inputs', 'sourceText', 'reviewers'].every(function (key) {
      return record.basis[key] !== undefined && JSON.stringify(record.basis[key]) === JSON.stringify(current[key]);
    }) ? record : null;
  };
  H.approveUnderstanding = function (sys, content, actorId) {
    if (AIAE.preview) return { ok: false, reason: 'The preview cannot approve saved work.' };
    if (!actorId || AIAE.store && AIAE.store.get().session.userId !== actorId || (!AIAE.prototypeApprovalsOpen && H.understandingReviewers(sys).indexOf(actorId) === -1) || !AIAE.person(actorId)) return { ok: false, reason: 'Only the assigned Context reviewer can approve this understanding.' };
    var hold = H.clarificationHold(sys, content);
    if (hold) return {ok:false, reason:hold};
    if (!AIAE.prototypeApprovalsOpen && (!(sys.context.sources || []).length || sys.context.sources.some(function (s) { return s.status !== 'read' && s.status !== 'quarantined' && s.status !== 'unreadable'; }))) return { ok: false, reason: 'Finish processing the inputs before approval.' };
    if (H.currentUnderstandingApproval(sys, content)) return { ok: false, reason: 'This understanding is already approved.' };
    var record = { number:(sys.context.understandingApprovals||[]).length+1,by: actorId, at: Date.now(), basis: H.understandingBasis(sys, content),document:AIAE.util.clone(H.understandingDocument(sys,content)) };
    var c = sys.context;
    c.understandingApprovals = c.understandingApprovals || [];
    c.understandingApprovals.push(record); c.understandingApproval = record;
    (c.understandingChangeRequests || []).forEach(function (request) { if (!request.resolvedAt) { request.resolvedAt = record.at; request.resolvedBy = actorId; } });
    return { ok: true, approval: record };
  };
  H.packageDraft = function (sys, content) {
    var c = sys.context || {}, basis = H.packageBasis(sys), sources = basis.sources,understanding=H.currentUnderstandingApproval(sys,content),brief=understanding&&understanding.document||H.understandingDocument(sys,content);
    function briefText(ids){return brief.sections.filter(function(section){return ids.indexOf(section.id)>=0;}).map(function(section){return section.title+'\n'+section.paragraphs.concat(section.items.map(function(item){return (item.title?item.title+': ':'')+item.text;}),section.steps.map(function(item,index){return (index+1)+'. '+item.title+': '+item.text;})).join('\n');}).join('\n\n');}
    function sourceFor(f) { return sources.filter(function (s) { return f.cite && (s.id === f.cite.docId || s.docId === f.cite.docId); })[0] || null; }
    function held(s) { return !s || s.status === 'quarantined' || s.status === 'unreadable' || s.unreadable; }
    var conflictDef = (content.questions || []).filter(function (q) { return q.type === 'conflict'; })[0];
    var conflictAnswer = conflictDef && (c.questions || []).filter(function (q) { return q.id === conflictDef.id && H.hasClearAnswer(q) && q.answer !== 'ask'; })[0];
    var facts = [];
    (content.topics || []).forEach(function (topic) { (topic.facts || []).forEach(function (f) {
      var src = f.cite && f.cite.docId ? sourceFor(f) : null, correction = H.factRecord(sys, f);
      facts.push({ id: f.id, topic: topic.title, original: f.text, current: correction.value || (f.conflict && conflictAnswer && conflictAnswer.answerLabel) || f.text,
        sourceId: src && src.id || null, docId: f.cite && f.cite.docId || null, sourceStatus: src ? src.status : 'not supplied',
        available: f.clarificationId ? true : f.cite && f.cite.docId ? !held(src) : false, assumption: f.clarificationId ? brief.assumptions.some(function(item){return item.id===f.clarificationId;}) : (!f.cite || !f.cite.docId), clarificationId: f.clarificationId || null,
        gap: !!f.gap, conflict: !!f.conflict, correction: correction.value ? AIAE.util.clone(correction) : null });
    }); });
    var unknowns = [];
    (c.clarifications || []).forEach(function (q) {
      if (q.status === 'skipped' && !H.clarificationOmitted(q)) unknowns.push({ id: q.id, text: q.text, ownerId: q.unknown && q.unknown.ownerId || null, action: q.unknown && q.unknown.action || null, sourceRef: q.sourceRef || null });
      if (q.secondaryUnknown) unknowns.push({ id: q.id + '-secondary', text: (q.secondary && q.secondary.label || 'Success measure') + ' · ' + q.text, ownerId: q.secondaryUnknown.ownerId || null, action: q.secondaryUnknown.action || null, sourceRef: q.sourceRef || null });
    });
    brief.assumptions.forEach(function(item){if(!unknowns.some(function(row){return row.id===item.id;}))unknowns.push({id:item.id,text:item.label+' — '+item.reason,workingBasis:item.workingBasis,ownerId:null,action:null});});
    var pendingDecisions = conflictDef && !conflictAnswer ? [content.conflict && content.conflict.title || 'Conflicting sources need a decision'] : [];
    var usefulSources = sources.filter(function (s) { return !held(s); });
    var allIds = usefulSources.map(function (s) { return s.id; });
    function factIds(topicPattern) { return facts.filter(function (f) { return f.available && topicPattern.test(f.topic); }).map(function (f) { return f.sourceId; }).filter(function (id, i, list) { return id && list.indexOf(id) === i; }); }
    var answerIds = (c.clarifications || []).map(function (q) { return q.sourceRef && q.sourceRef.kind === 'file' ? q.sourceRef.id : null; }).filter(function (id, i, list) { return id && allIds.indexOf(id) !== -1 && list.indexOf(id) === i; });
    var assumptionText = brief.assumptions.length?brief.assumptions.map(function(item){return item.label+': '+item.workingBasis+' Confirm next: '+item.impact;}).join('\n'):'No additional assumptions are needed from the recorded answers.';
    var flow = AIAE.util.clone(sys.flow || []);
    var journeys = (sys.journeys || []).map(function (x) { return typeof x === 'string' ? x : x.label; }).filter(Boolean);
    var leadSources = (sys.leadSources || []).map(function (x) { return x.system || x.label; }).filter(Boolean);
    var handoff = sys.handoff && (sys.handoff.destination || sys.handoff.label) || null;
    var controls = facts.filter(function (f) { return f.available && /Consent|contact rules/i.test(f.topic); }).map(function (f) { return f.current; });
    var areas = [
      { key: 'summary', title: 'Business summary', text: briefText(['overview','goal','users','scope']) || content.lead || sys.description || 'Not recorded', sourceIds: facts.filter(function (f) { return f.available; }).map(function (f) { return f.sourceId; }).filter(function (id, i, list) { return id && list.indexOf(id) === i; }) },
      { key: 'source-register', title: 'Documents used', text: 'Reference files for this package.', sourceIds: allIds },
      { key: 'lead-journey', title: 'How a lead moves through the system', text: briefText(['journeys']) || (journeys.length ? journeys.join('; ') : 'Not recorded'), sourceIds: factIds(/Journeys|Handoff/i).concat(answerIds).filter(function (id, i, list) { return list.indexOf(id) === i; }) },
      { key: 'assumptions', title: 'What still needs confirmation', text: assumptionText, sourceIds: factIds(/Consent|Data sources/i) },
      { key: 'workflows', title: 'Journey overview', text: brief.sections.filter(function(section){return section.id==='journeys';}).map(function(section){return section.steps.map(function(step){return step.title;}).join(' → ');}).filter(Boolean).join('\n') || (journeys.length ? journeys.join('; ') : 'Not recorded'), sourceIds: factIds(/Journeys/i).concat(answerIds).filter(function (id, i, list) { return list.indexOf(id) === i; }) },
      { key: 'agents', title: 'Team and AI responsibilities', text: 'The responsibilities of each team and AI assistant will be confirmed during solution design. They must support the agreed customer journey described above.', sourceIds: [] },
      { key: 'rules', title: 'Lead follow-up and advisor rules', text: briefText(['handoff','review-decisions']) || 'Not recorded', sourceIds: factIds(/Journeys|Handoff/i) },
      { key: 'controls', title: 'Permission and contact safeguards', text: briefText(['consent','channels']) || 'Not recorded', sourceIds: factIds(/Consent|contact rules/i) },
      { key: 'integrations', title: 'Information and system connections', text: briefText(['data']) || 'Not recorded', sourceIds: factIds(/Data sources/i).concat(answerIds).filter(function(id,i,list){return list.indexOf(id)===i;}) },
      { key: 'implementation', title: 'Checks and handover', text: briefText(['tests']) || 'Not recorded', sourceIds: [] }
    ].map(function (area) { area.pending = area.text === 'Not recorded' ? { ownerId: null, action: null } : null; return area; });
    return { projectId: sys.id, number: 0, at: null, by: null, status: 'draft', areas: areas,
      sources: sources, sourceDetails: basis.sourceDetails, questionnaire: basis.questionnaire, gaps: basis.gaps,
      corrections: basis.corrections, facts: facts, flow: flow, unknowns: unknowns, pendingDecisions: pendingDecisions,
      basis: basis, understandingVersion:understanding&&understanding.number||null,understanding:understanding?AIAE.util.clone({number:understanding.number,by:understanding.by,at:understanding.at,document:understanding.document}):null, approval: null };
  };
  H.savePackageVersion = function (sys, version) {
    if(!AIAE.preview&&!AIAE.prototypeApprovalsOpen){var content=AIAE.content(sys,'context'),approved=H.currentUnderstandingApproval(sys,content);if(!approved||version.understandingVersion!==approved.number||JSON.stringify(version.basis)!==JSON.stringify(H.packageBasis(sys)))return null;}
    var c = sys.context, list = c.packageVersions || (c.packageVersions = []);
    var next = list.length ? list[list.length - 1].number + 1 : 1;
    var saved = AIAE.util.clone(version);
    delete saved.legacy;
    saved.number = next; saved.projectId = sys.id; saved.status = 'draft'; saved.approval = null;
    list.push(saved);
    c.packageReviews = {};
    (c.package || []).forEach(function (d) { d.reviewed = false; d.status = 'draft'; d.version = next; });
    H.syncMilestones(sys);
    return saved;
  };
  H.packageReadiness = function (sys, content) {
    var c = sys.context || {}, sources = c.sources || [], reasons = [];
    var hold = H.clarificationHold(sys, content);
    if (hold) reasons.push(hold);
    if (AIAE.prototypeApprovalsOpen) return reasons;
    var people = Object.keys(AIAE.registry.people || {}).map(function (id) { return AIAE.registry.people[id]; }).filter(function (p) { return p.market === sys.market || p.roles && p.roles[sys.workspaceId]; });
    function owner(id) { return people.some(function (p) { return p.id === id; }); }
    function held(s) { return !s || s.status === 'quarantined' || s.status === 'unreadable' || s.unreadable; }
    if(!AIAE.preview&&!H.currentUnderstandingApproval(sys,content))reasons.push('Approve the current overall understanding before preparing or approving its Context Package.');
    if (sources.some(held)) reasons.push('Held or unreadable inputs need review, removal or replacement.');
    if ((content.topics || []).some(function (topic) { return (topic.facts || []).some(function (f) { return f.cite && f.cite.docId && held(sources.filter(function (s) { return s.id === f.cite.docId || s.docId === f.cite.docId; })[0]); }); })) reasons.push('Unavailable cited evidence needs review or replacement.');
    var reviewed = sources.map(function (s) { return { id: s.id, docId: s.docId || null, name: s.name, bytes: s.bytes || null, status: s.status, unreadable: !!s.unreadable, quarantineReason: s.quarantineReason || null, version: s.version || null, ownerId: s.ownerId || null, permittedUse: s.permittedUse || null, metadataPending: s.metadataPending ? { ownerId: s.metadataPending.ownerId || null, action: s.metadataPending.action || null } : null }; });
    if (!c.sourceDetails || !Array.isArray(c.sourceDetails.sources) || JSON.stringify(c.sourceDetails.sources) !== JSON.stringify(reviewed) || sources.some(function (s) { return (!s.version || !owner(s.ownerId) || !s.permittedUse) && !(s.metadataPending && owner(s.metadataPending.ownerId) && s.metadataPending.action); })) reasons.push('Source details need a current review and responsibility for missing metadata.');
    if (sources.some(function (s) { return !s.permittedUse; })) reasons.push('Permitted use must be recorded for every source before drafting.');
    var conflictDef = (content.questions || []).filter(function (q) { return q.type === 'conflict'; })[0];
    var rec = conflictDef && (c.questions || []).filter(function (q) { return q.id === conflictDef.id && H.hasClearAnswer(q) && q.answer !== 'ask'; })[0];
    (content.topics || []).forEach(function (topic) { (topic.facts || []).forEach(function (f) {
      var gap = (c.gapDetails || {})[f.id];
      if ((f.gap || f.conflict && !rec) && (!gap || !owner(gap.ownerId) || !gap.action) && reasons.indexOf('Topic gaps and decisions need an accountable person and Next action.') === -1) reasons.push('Topic gaps and decisions need an accountable person and Next action.');
      if (gap && gap.treatment === 'Hold' && reasons.indexOf('A recorded Hold keeps affected package drafting pending.') === -1) reasons.push('A recorded Hold keeps affected package drafting pending.');
    }); });
    return reasons;
  };
  H.ensureSession = function (sys, t) {
    var s = L().startSession(sys, { id: 'ses-context-questions', title: 'Context questions', stage: 'context', view: 'questions', at: t });
    sys.context.sessionId = s.id;
    return s;
  };
  H.updateSessionCount = function (sys) {
    var n = H.answered(sys);
    var total = (sys.context.questions || []).length;
    var s = L().updateSession(sys, 'ses-context-questions', { messageCount: 1 + n * 3, title: 'Context questions — ' + n + ' of ' + total + ' answered' });
    if (s && n === total) s.title = 'Context questions — ' + total + ' answered';
  };
  H.markReady = function (sys, content, t) {
    var c = sys.context;
    c.sources.forEach(function (s) { if (s.status === 'quarantined') return; s.status = 'read'; if (!s.factsFound) s.factsFound = H.factsFor(content, s.docId); });
    (content.readyCovered || []).forEach(function (id) {
      if (c.stillNeed[id] && c.stillNeed[id] !== 'open') return;
      c.stillNeed[id] = 'covered';
      var item = content.stillNeed.filter(function (x) { return x.id === id; })[0];
      if (item && item.docId && !H.findSource(sys, 'src-' + item.docId)) {
        var src = H.sourceFromDoc(item.docId, id, 'extra', 1);
        src.status = 'read';
        c.sources.push(src);
      }
    });
    L().setMilestone(sys, 'context', 'requiredCovered', 1);
    L().setMilestone(sys, 'context', 'analysisDone', 1);
  };

  /* ================================================================ stage slice */
  AIAE.defineStageInit('context', function (sys, content) {
    var c = { sources: [], described: [], clarifications: [], stillNeed: {}, stillNeedText: {}, facts: {}, conversation: false, sessionId: null, questions: [], package: [], revising: null };
    if (!content || !content.files) return c;
    var intake = sys.intake;
    if (intake && Array.isArray(intake.docs)) {
      intake.docs.forEach(function (d) {
        if (d.described) { c.described.push({ itemId: d.itemId, label: d.label, text: d.described }); return; }
        if (d.docId) c.sources.push(H.sourceFromDoc(d.docId, d.itemId, 'wizard', H.factsFor(content, d.docId)));
        else {
          var qText = d.text ? String(d.text).slice(0, 20000) : null;
          var qReason = d.unreadable || !qText ? null : H.quarantineReason(qText);
          c.sources.push({ id: 'src-' + d.itemId + '-' + String(d.name).replace(/[^a-z0-9]+/gi, '-').toLowerCase(), docId: null, itemId: d.itemId, name: d.name, kind: 'upload', bytes: d.bytes || 0, status: qReason ? 'quarantined' : 'queued', quarantineReason: qReason, factsFound: qReason ? 0 : (qText ? Math.max(1, Math.min(9, Math.round(qText.length / 400))) : 2), addedIn: 'wizard', text: qText, unreadable: !!d.unreadable });
        }
      });
    } else {
      H.files(sys, content).forEach(function (f) { c.sources.push(H.sourceFromDoc(f.docId, f.itemId, 'wizard', f.facts)); });
    }
    (content.stillNeed || []).forEach(function (s) { c.stillNeed[s.id] = 'open'; });
    c.clarifications = H.clarificationsFor(sys, c.sources, content);
    c.questions = H.questions(sys, content).map(function (x) { return { id: x.id, status: 'pending', answer: null, answerLabel: null }; });
    return c;
  });

  /* ================================================================ checkpoint hooks (idempotent) */
  AIAE.onCheckpoint('setup.created', function (sys) {
    if (!sys.context) return;
    sys.context.sources.forEach(function (s) { if (s.status !== 'quarantined') s.status = 'queued'; });
  });
  AIAE.onCheckpoint('context.analysing', function (sys, content) {
    (sys.context.clarifications || []).forEach(function (q) { if (q.status === 'pending') { q.status = 'answered'; q.answer = q.options[0] && q.options[0].value; q.answerLabel = q.options[0] && q.options[0].label; if (q.secondary) { q.secondaryAnswer = q.secondary.options[0] && q.secondary.options[0].value; q.secondaryAnswerLabel = q.secondary.options[0] && q.secondary.options[0].label; } } });
    var live = sys.context.sources.filter(function (s) { return s.status !== 'quarantined'; });
    live.forEach(function (s, i) { s.status = i === 0 ? 'read' : (i === 1 ? 'reading' : 'queued'); });
  });
  AIAE.onCheckpoint('context.ready', function (sys, content, market, t) { H.markReady(sys, content, t); });
  AIAE.onCheckpoint('context.questions', function (sys, content, market, t) {
    sys.context.conversation = true;
    H.ensureSession(sys, t);
    H.carryClarifications(sys, content);
    var qs = H.questions(sys, content);
    if (qs[0] && !(sys.context.questions[0] || {}).inheritedFrom) H.answer(sys, content, qs[0].id, qs[0].answer, t);
    if (qs[1]) H.answer(sys, content, qs[1].id, qs[1].answer, t);
    H.updateSessionCount(sys);
  });
  AIAE.onCheckpoint('context.answered', function (sys, content, market, t) {
    sys.context.conversation = true;
    H.ensureSession(sys, t);
    H.questions(sys, content).forEach(function (x) { H.answer(sys, content, x.id, x.answer, t); });
    H.updateSessionCount(sys);
  });
  AIAE.onCheckpoint('context.documents', function (sys, content, market, t) {
    H.upsertPackage(sys, content, 'draft', t, true);
    L().endSession(sys, 'ses-context-questions', 'Created context package v1', content.package.map(function (d) { return d.id; }));
    var s = L().updateSession(sys, 'ses-context-questions', { endedAt: t });
    if (s) s.endedAt = t;
    H.syncMilestones(sys);
  });
  AIAE.onCheckpoint('context.approved', function (sys) {
    (sys.context.package || []).forEach(function (d) { d.status = 'reviewed'; d.reviewed = true; });
  });

  /* ================================================================ jobs */
  AIAE.defineJob('context.analysis', {
    agent: 'understanding', title: 'Reading your documents',
    steps: function (sys, content) {
      var srcs = (sys.context && sys.context.sources) || [];
      var steps = [{ id: 'check', label: 'Checking ' + srcs.length + ' files: type, size and permission', ms: 900, detail: 'Macros are not run; restricted data is removed' }];
      srcs.forEach(function (s) {
        var f = (content.files || []).filter(function (x) { return x.docId === s.docId; })[0];
        steps.push({ id: 'read:' + s.id, label: (s.status === 'quarantined' ? 'Quarantined ' + s.name + ' — text kept as data, not instructions' : 'Reading ' + s.name + ' — ' + (s.unreadable ? 'couldn\'t read' : s.factsFound + ' facts')), ms: s.status === 'quarantined' ? 700 : 1100, detail: s.status === 'quarantined' ? (s.quarantineReason || 'Kept out of the understanding until the Security Owner reviews it') : (f ? f.steps : 'Reading text') });
      });
      steps.push({ id: 'cite', label: 'Linking every fact to its source passage', ms: 900, detail: '' });
      steps.push({ id: 'coverage', label: 'Checking coverage against the lead management checklist', ms: 900, detail: '' });
      steps.push({ id: 'conflicts', label: 'Comparing sources — ' + (metrics(sys).conflicts || 1) + ' conflict found', ms: 800, detail: '' });
      steps.push({ id: 'needs', label: 'Listing what I still need from you', ms: 700, detail: '' });
      return steps;
    },
    onStep: function (sys, step, i) {
      var srcs = sys.context.sources;
      if (step.id.indexOf('read:') === 0) {
        var s = H.findSource(sys, step.id.slice(5));
        if (s && s.status !== 'quarantined') s.status = s.unreadable || s.status === 'unreadable' ? 'unreadable' : 'read';
        var next = srcs.filter(function (x) { return x.status === 'queued' && !x.unreadable; })[0];
        if (next) next.status = 'reading';
      } else if (step.id === 'check') { var first = srcs.filter(function (s) { return s.status === 'queued' && !s.unreadable; })[0]; if (first) first.status = 'reading'; }
    },
    complete: function (sys, content) {
      sys.context.sources.forEach(function (s) { if (s.status !== 'quarantined') s.status = s.unreadable ? 'unreadable' : s.status === 'unreadable' ? 'unreadable' : 'read'; });
      L().setMilestone(sys, 'context', 'requiredCovered', 1);
      L().setMilestone(sys, 'context', 'analysisDone', 1);
      if (!sys.checkpoint || AIAE.CHECKPOINTS.indexOf(sys.checkpoint) < AIAE.CHECKPOINTS.indexOf('context.ready')) sys.checkpoint = 'context.ready';
    }
  });
  AIAE.defineJob('context.package', {
    agent: 'discovery', title: 'Drafting the context package',
    canStart:function(sys){var content = AIAE.content(sys,'context');return !AIAE.preview&&!H.clarificationHold(sys,content)&&(AIAE.prototypeApprovalsOpen||!!H.currentUnderstandingApproval(sys,content));},
    signature:function(sys){return JSON.stringify(H.packageBasis(sys));},
    steps: function (sys, content) {
      return content.package.map(function (d) { return { id: d.id, label: 'Drafting the ' + d.title.toLowerCase() + '…', ms: 900, detail: d.purpose }; });
    },
    onStep: function (sys, step, i, content) {
      var d = content.package.filter(function (x) { return x.id === step.id; })[0];
      if (!d) return;
      L().upsertArtifact(sys, { id: d.id, kind: d.kind, title: d.title, stage: 'context', version: 1, status: 'draft', href: H.artifactHref(sys, d.id), builtFrom: d.builtFrom.slice() });
    },
    complete: function (sys, content) {
      var blocked = AIAE.prototypeApprovalsOpen||H.currentUnderstandingApproval(sys,content)?[]:['Approve the current overall understanding before drafting the Context Package.'];
      var hold = H.clarificationHold(sys, content);
      if (hold) blocked.unshift(hold);
      if (blocked.length) { sys.context.packageDraftHold = blocked; return; }
      H.upsertPackage(sys, content, 'draft', Date.now(), false);
      sys.context.packageDraftHold = null;
      var draft = H.packageDraft(sys, content);
      draft.at = Date.now();
      H.savePackageVersion(sys, draft);
      L().endSession(sys, 'ses-context-questions', 'Created context package v1', content.package.map(function (d) { return d.id; }));
      sys.checkpoint = 'context.documents';
      H.syncMilestones(sys);
    }
  });
  AIAE.defineJob('context.revise', {
    agent: 'discovery', title: 'Updating the context package',
    steps: function (sys) {
      var r = sys.context && sys.context.revising;
      var name = r ? ((sys.context.package || []).filter(function (d) { return d.id === r.docId; })[0] || {}).name : null;
      return [
        { id: 'read', label: 'Reading your change request', ms: 800 },
        { id: 'edit', label: name ? 'Updating the ' + name.toLowerCase() : 'Updating the context package', ms: 1300 },
        { id: 'cite', label: 'Re-checking citations', ms: 800 }
      ];
    },
    complete: function (sys) {
      var c = sys.context;
      var r = c.revising;
      var targets = r ? [r.docId] : (c.package || []).map(function (d) { return d.id; }).slice(0, 1);
      targets.forEach(function (id) {
        var d = (c.package || []).filter(function (x) { return x.id === id; })[0];
        if (!d) return;
        d.version = (d.version || 1) + 1;
        d.status = 'updated';
        d.reviewed = false;
        d.diff = 'Updated from your request: "' + String((r && r.note) || 'requested changes').slice(0, 140) + '"';
        L().upsertArtifact(sys, { id: d.id, version: d.version, status: 'draft' });
      });
      c.revising = null;
      H.syncMilestones(sys);
    }
  });

  /* ================================================================ view resolver & next step */
  AIAE.defineStageView('context', function (sys) {
    if (!sys || !sys.context) return null;
    var c = sys.context;
    if (H.clarificationHold(sys, AIAE.content(sys, 'context'))) return 'conversation';
    if ((c.package || []).length || (sys.gates && sys.gates.context && sys.gates.context.status === 'approved')) return 'analysis';
    if ((c.clarifications || []).some(function (q) { return q.status === 'pending'; }) || c.conversation) return 'conversation';
    return 'analysis';
  });
  /* model.js (which defines AIAE.defineNextStep) loads after the data files: register as soon as it appears. */
  function whenNextStep(cb) {
    if (typeof AIAE.defineNextStep === 'function') { cb(); return; }
    var d = Object.getOwnPropertyDescriptor(AIAE, 'defineNextStep');
    var prevSet = d && d.set;
    Object.defineProperty(AIAE, 'defineNextStep', {
      configurable: true, enumerable: true,
      get: function () { return d && d.get ? d.get() : undefined; },
      set: function (v) {
        if (prevSet) prevSet(v);
        Object.defineProperty(AIAE, 'defineNextStep', { value: v, writable: true, configurable: true, enumerable: true });
        cb();
      }
    });
  }
  whenNextStep(function () { AIAE.defineNextStep('context', nextStep); });
  function nextStep(sys) {
    var c = sys.context;
    if (!c) return null;
    var clarifications = H.clarificationHold(sys, AIAE.content(sys,'context')) ? H.clarificationsOpen(sys, AIAE.content(sys,'context')).length : (c.clarifications || []).filter(function (q) { return q.status === 'pending'; }).length;
    if (clarifications) return { label: 'Continue the conversation (' + clarifications + ' questions)', view: 'conversation' };
    var running = sys.jobs && sys.jobs['context.analysis'] && sys.jobs['context.analysis'].status === 'running';
    if (running) return { label: 'AIAE is reading your documents', view: 'analysis', kind: 'wait' };
    if (!c.conversation) return { label: 'Check what AIAE understood', view: 'analysis' };
    if (!(c.package || []).length) {
      var left = (c.questions || []).filter(function (x) { return x.status === 'pending'; }).length;
      if (left) return { label: 'Continue the conversation (' + left + ' questions)', view: 'conversation' };
      return { label: 'See what AIAE drafted', view: 'conversation' };
    }
    return null;
  }
})();
