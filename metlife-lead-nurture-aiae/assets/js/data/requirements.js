/* AIAE Lead Management — data/requirements.js. Owner: package B3.
 * Requirements stage (S15): content libraries ('jp-newsletter' hero, 'in-common' India, per-system overrides),
 * the requirements slice (defineStageInit), checkpoint hooks (requirements.review, requirements.approved), the
 * 'requirements.revise' job, and AIAE.requirementsModel (pure helpers shared by the page, hooks and jobs; no DOM).
 * IDs and wording follow docs/HERO_SPEC.md §2 and §12. Unconfirmed rules carry "(proposed)". Sample data only.
 *
 * Slice: sys.requirements = { version, items:[{id,title,statement,acceptance,flowStage,markets,cites,status:'drafted'|
 *   'reviewed'|'changed', pendingReview, revisedFrom, revisedBy, revisionNote, removed, notes, origin}],
 *   questions:[{id,status:'open'|'answered'|'skipped',answer,answerLabel,at}], revision, nextId } */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;

  function cite(docId, label, quote) { return { docId: docId, label: label, quote: quote || null }; }

  /* ================================================================ Japan hero library */
  AIAE.defineContent('jp-newsletter', 'requirements', {
    summary: {
      body: 'A lead management system for MetLife Japan that captures newsletter, quote, consultation and seminar sign-ups, emails only people who opted in, routes each lead into one of four journeys and hands engaged leads to advisors in Salesforce. It runs as a proof of concept on sample data and must match the deployed Japan POC for J-01–J-04.',
      facts: [
        { label: 'Goal', value: 'More completed consultations within the same budget' },
        { label: 'Market', value: 'Japan · proof of concept · times in JST' },
        { label: 'Channel', value: 'Email through Adobe Campaign. LINE and SMS later.' },
        { label: 'Handoff', value: 'Salesforce advisor queue with an 8-field summary' }
      ],
      cites: [cite('doc-jp-brd', 'BRD v1.2 · Goals'), cite('doc-jp-workshop', 'Workshop notes · Sep 2026')]
    },
    items: [
      {
        id: 'REQ-01', title: 'Capture and de-duplicate sign-ups', flowStage: 'capture',
        dependencies: [],
        statement: 'Capture newsletter, quote, consultation and seminar sign-ups, and match the same person across the three tables by email.',
        acceptance: 'A person who signs up twice is stored once, with both sources recorded.',
        cites: [cite('doc-jp-schema', 'Schema · 3 lead tables', 'T_YEC_QUOTE_MST, T_CONSULT_REQ, T_SEMINAR_CONSULT_REQ'), cite('doc-jp-brd', 'BRD v1.2 · §2 Lead capture')],
        rewrite: { statement: 'Capture every newsletter, quote, consultation and seminar sign-up. When the same email appears in more than one table, keep one lead and record each source.', acceptance: 'A person who signs up twice is stored once, and both sign-ups are listed on the lead.' }
      },
      {
        id: 'REQ-02', title: 'Email only people who opted in', flowStage: 'consent',
        dependencies: ['REQ-01'],
        statement: 'Send lead management email only when OPT_IN is 1. A missing or withdrawn opt-in blocks all email.',
        acceptance: 'No email is queued for a lead whose opt-in is 0, missing or withdrawn.',
        cites: [cite('doc-jp-consent', 'Consent rules · §1 Opt-in', 'Marketing email requires OPT_IN = 1'), cite('doc-jp-schema', 'Schema · OPT_IN')],
        rewrite: { statement: 'Send lead management email only to people whose OPT_IN is 1. If the opt-in is missing or has been withdrawn, send nothing.', acceptance: 'A lead with OPT_IN 0, no OPT_IN or a withdrawn opt-in never has an email queued.' }
      },
      {
        id: 'REQ-03', title: 'Route each lead to the right journey', flowStage: 'routing',
        dependencies: ['REQ-01'],
        statement: 'Route each lead using survey answers (consideration status ANS3, life event ANS4, asset formation ANS5) and age (from POWN_DOB) into four journeys: Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant.',
        acceptance: 'Each sample lead lands in exactly one journey that matches its answers and age band.',
        cites: [cite('doc-jp-journeys', 'Journeys deck · Survey routing'), cite('doc-jp-schema', 'Schema · ANS3–ANS5')],
        rewrite: { statement: 'Put each lead into one of four journeys (Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant) using the survey answers ANS3, ANS4 and ANS5 and the age band from POWN_DOB.', acceptance: 'Every sample lead ends up in exactly one journey that fits its answers and age band.' }
      },
      {
        id: 'REQ-04', title: 'Respect quiet hours and follow-up limits', flowStage: 'nurture',
        dependencies: ['REQ-02', 'REQ-03'],
        statement: 'No email 21:00–08:00 JST (proposed). At most 3 follow-ups, the first after 1 day. Skip the survey reminder if the survey is already complete.',
        acceptance: 'Email due during quiet hours is held until 08:00 JST, and a 4th follow-up is never sent.',
        cites: [cite('doc-jp-consent', 'Consent rules · §3 Quiet hours', 'No marketing email between 21:00 and 08:00'), cite('doc-jp-workshop', 'Workshop notes · follow-ups')],
        rewrite: { statement: 'Hold email between 21:00 and 08:00 JST (proposed). Send at most 3 follow-ups, starting 1 day after sign-up, and skip the survey reminder when the survey is already done.', acceptance: 'An email due during quiet hours waits until 08:00 JST, and no lead ever gets a 4th follow-up.' }
      },
      {
        id: 'REQ-05', title: 'Rule-based priority score', flowStage: 'priority',
        dependencies: ['REQ-03', 'REQ-04'],
        statement: 'Score priority from email opens and clicks and consultation-page visits. Every score change is explainable.',
        acceptance: 'Each score change lists the events that caused it.',
        cites: [cite('doc-jp-brd', 'BRD v1.2 · §5 Priority score')],
        rewrite: { statement: 'Raise a lead’s priority score (rule-based) when they open or click an email or visit the consultation page, and keep the reason for every change.', acceptance: 'Every score change shows the events that caused it.' }
      },
      {
        id: 'REQ-06', title: 'Hand off ready leads to advisors', flowStage: 'handoff',
        dependencies: ['REQ-05'],
        statement: 'Leads at priority 80+, or who request a consultation, go to the Salesforce advisor queue with an 8-field summary.',
        acceptance: 'Leads at 80+ reach the advisor queue within 5 minutes with all 8 fields.',
        cites: [cite('doc-jp-brd', 'BRD v1.2 · §6 Advisor handoff'), { kind: 'answer', label: 'Your answer · handoff fields' }],
        rewrite: { statement: 'Send a lead to the Salesforce advisor queue when its priority score reaches 80 or when it asks for a consultation, with the 8-field handoff summary.', acceptance: 'A lead at 80+ is in the advisor queue within 5 minutes, with all 8 summary fields filled.' }
      },
      {
        id: 'REQ-07', title: 'Slow down dormant leads', flowStage: 'nurture',
        dependencies: ['REQ-02', 'REQ-03'],
        statement: 'Leads with no activity for 180 days move to a monthly revival email (reference rule).',
        acceptance: 'An inactive lead gets at most one email a month.',
        cites: [cite('doc-jp-journeys', 'Journeys deck · Dormant leads')],
        rewrite: { statement: 'When a lead has done nothing for 180 days, switch it to one revival email a month (reference rule).', acceptance: 'A lead inactive for 180 days receives no more than one email a month.' }
      },
      {
        id: 'REQ-08', title: 'Record decisions and match the deployed Japan POC', flowStage: 'audit',
        dependencies: ['REQ-02', 'REQ-04', 'REQ-06'],
        statement: 'Keep an audit trail of every send, hold and handoff decision with its rule and version. Outputs match the deployed Japan POC for J-01–J-04.',
        acceptance: 'J-01–J-04 pass, and each decision shows its rule and version.',
        cites: [cite('doc-jp-uat', 'UAT cases · J-01–J-04')],
        rewrite: { statement: 'Log every send, hold and handoff with the rule and version that decided it, and produce the same results as the deployed Japan POC for J-01–J-04.', acceptance: 'J-01 to J-04 pass, and every decision in the log names its rule and version.' }
      }
    ],
    nonFunctional: [
      { id: 'NFR-01', title: 'Times in Japan time', text: 'Every schedule, hold and report uses JST.' },
      { id: 'NFR-02', title: 'Data stays in Japan', text: 'Lead data is stored and processed only in the Japan AIAE instance (confirm with Compliance).' },
      { id: 'NFR-03', title: 'Fast advisor handoff', text: 'A ready lead reaches the advisor queue within 5 minutes.' },
      { id: 'NFR-04', title: 'Sample data in the POC', text: 'The proof of concept runs on sample leads and never contacts live customers.' },
      { id: 'NFR-05', title: 'Explainable decisions', text: 'Every send, hold and handoff can be traced to its rule and version.' }
    ],
    measures: [
      { id: 'SM-01', title: 'Completed consultations', text: 'More completed consultations within the same budget, against the KPI baseline from the deployed Japan POC.' },
      { id: 'SM-02', title: 'Zero consent breaches', text: 'No email to a lead without OPT_IN 1, and none during quiet hours.' },
      { id: 'SM-03', title: 'Handoff time', text: 'Leads at priority 80+ reach an advisor within 5 minutes.' },
      { id: 'SM-04', title: 'Matches the deployed POC', text: 'J-01–J-04 produce the same outcomes as the deployed Japan POC.' }
    ],
    assumptions: [
      { id: 'AS-01', title: 'Quiet hours are proposed', text: 'Quiet hours of 21:00–08:00 JST stay proposed until Compliance confirms them.' },
      { id: 'AS-02', title: 'Four prospect types first', text: 'Data is confirmed for 4 of 8 prospect types. The other four follow discovery.' },
      { id: 'AS-03', title: 'Salesforce is one-way', text: 'Salesforce is not connected back in the POC, so advisor outcomes are not read.' },
      { id: 'AS-04', title: 'Page visits after linking', text: 'Consultation-page visits count once Adobe Analytics is linked to lead IDs. Until then the score uses email opens and clicks.' }
    ],
    questions: [
      {
        id: 'RQ-1', affects: 'REQ-04', topic: 'Follow-ups',
        text: 'Does the survey reminder count toward the 3 follow-ups?',
        why: 'REQ-04 allows at most 3 follow-ups, but the journeys deck lists the survey reminder separately.',
        cites: [cite('doc-jp-journeys', 'Journeys deck · Survey reminder')],
        options: [
          { value: 'separate', label: 'No, it’s separate', effect: { field: 'statement', append: 'The survey reminder does not count toward the 3 follow-ups.' } },
          { value: 'counts', label: 'Yes, it counts as one', effect: { field: 'statement', append: 'The survey reminder counts as one of the 3 follow-ups.' } }
        ],
        defaultValue: 'separate'
      },
      {
        id: 'RQ-2', affects: 'REQ-06', topic: 'Handoff',
        text: 'A consultation request can arrive without an email address (web-to-call). Should it still go to an advisor?',
        why: 'T_CONSULT_REQ allows an empty EMAIL_ADDRESS. REQ-06 hands consultation requests to advisors, but REQ-01 matches people by email.',
        cites: [cite('doc-jp-schema', 'Schema · T_CONSULT_REQ')],
        options: [
          { value: 'phone', label: 'Yes, with the phone number', effect: { field: 'acceptance', append: 'A consultation request without an email still reaches the advisor queue, with the phone number.' } },
          { value: 'hold', label: 'No, hold it', effect: { field: 'acceptance', append: 'A consultation request without an email is held until an email is added.' } }
        ],
        defaultValue: 'phone'
      }
    ],
    whatToCheck: [
      'Each requirement describes what your team does today, in words you would use.',
      'Every acceptance check is something a tester could prove with sample leads.',
      'Rules marked (proposed), such as quiet hours, still need Compliance to confirm them.',
      'Nothing from the deployed Japan POC (J-01–J-04) is missing.'
    ],
    revisions: {
      'REQ-04': {
        statement: 'No email 21:00–08:00 JST (proposed). At most 3 follow-ups: the first 1 day after sign-up, then 3 and 7 days later. Skip the survey reminder if the survey is already complete.',
        acceptance: 'Email due during quiet hours is held until 08:00 JST, follow-ups go out on days 1, 3 and 7, and a 4th follow-up is never sent.',
        note: 'Added when each follow-up is sent (days 1, 3 and 7).'
      },
      'REQ-06': {
        acceptance: 'Leads at 80+ reach the advisor queue within 5 minutes with all 8 fields, and the advisor can see why the lead was handed off.',
        note: 'The advisor now sees the reason for each handoff.'
      }
    },
    revisionDefault: 'REQ-04',
    approvesUnlock: 'Data design unlocks: AIAE maps your lead data sources to the new system.'
  });

  /* ================================================================ India library (HERO_SPEC §12) */
  AIAE.defineContent('in-common', 'requirements', {
    summary: {
      body: 'A lead management system for PNB MetLife India that captures website and campaign leads, contacts each lead only on channels they consented to, sends approved messages in their preferred language and hands ready leads to sales. It runs as a pilot; live use starts only after the pilot decision and release approval.',
      facts: [
        { label: 'Market', value: 'India · pilot · times in IST' },
        { label: 'Channels', value: 'Email (Adobe Campaign), SMS, WhatsApp template messages' },
        { label: 'Languages', value: 'English and Hindi (Tamil later)' },
        { label: 'Handoff', value: 'Sales destination at a priority score of 80' }
      ],
      cites: [cite('doc-in-brd', 'India BRD · Goals')]
    },
    items: [
      {
        id: 'REQ-01', title: 'Capture and de-duplicate leads (phone_e164 or email)', flowStage: 'capture',
        dependencies: [],
        statement: 'Capture website and campaign form leads and keep one record per person, matched by phone number (E.164) or email.',
        acceptance: 'A person who submits two forms with the same phone number is stored once, with both sources recorded.',
        cites: [cite('doc-in-schema', 'Lead form fields · phone_e164')],
        rewrite: { statement: 'Capture every website and campaign lead, and keep a single record per person, matched on phone_e164 or email.', acceptance: 'Two forms from the same phone number create one lead that lists both sources.' }
      },
      {
        id: 'REQ-02', title: 'Respect per-channel consent, opt-out and do-not-contact', flowStage: 'consent',
        dependencies: ['REQ-01'],
        statement: 'Contact a lead on a channel only with valid consent for that channel. Opt-outs and the do-not-contact list are checked before every message.',
        acceptance: 'No email, SMS or WhatsApp message goes to a lead without consent for that channel, or to a lead on the do-not-contact list.',
        cites: [cite('doc-in-consent', 'Consent policy · per channel')],
        rewrite: { statement: 'Before every message, check that the lead consented to that channel, has not opted out and is not on the do-not-contact list.', acceptance: 'A lead without consent for a channel, or on the do-not-contact list, never receives a message on it.' }
      },
      {
        id: 'REQ-03', title: 'Segment by journey (young professional / life event / senior / dormant revival)', flowStage: 'routing',
        dependencies: ['REQ-01'],
        statement: 'Put each lead into one journey using survey answers and age: young professional, life event, senior customer or dormant revival.',
        acceptance: 'Each sample lead lands in exactly one journey that matches its answers.',
        cites: [cite('doc-in-journeys', 'Journeys · segments')],
        rewrite: { statement: 'Use the survey answers and age to place each lead in one journey: young professional, life event, senior customer or dormant revival.', acceptance: 'Every sample lead is in exactly one journey that fits its answers.' }
      },
      {
        id: 'REQ-04', title: 'Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups', flowStage: 'nurture',
        dependencies: ['REQ-02', 'REQ-03'],
        statement: 'Send messages only between 09:00 and 21:00 IST (proposed), with at most 3 follow-ups per journey.',
        acceptance: 'A message due at 22:00 IST waits until 09:00 IST, and a 4th follow-up is never sent.',
        cites: [cite('doc-in-consent', 'Consent policy · contact window')],
        rewrite: { statement: 'Only send between 09:00 and 21:00 IST (proposed), and never more than 3 follow-ups in a journey.', acceptance: 'A message due at 22:00 IST is held until 09:00 IST, and no lead gets a 4th follow-up.' }
      },
      {
        id: 'REQ-05', title: 'Priority handoff to sales at a score of 80', flowStage: 'handoff',
        dependencies: ['REQ-03', 'REQ-04'],
        statement: 'Score priority (rule-based) from message opens, clicks and replies. Leads at 80+ go to sales with a handoff summary.',
        acceptance: 'A lead at 80+ reaches the sales destination with its summary and the reasons for its score.',
        cites: [cite('doc-in-brd', 'India BRD · Sales handoff')],
        rewrite: { statement: 'Raise the priority score (rule-based) on opens, clicks and replies, and send leads at 80+ to sales with a summary.', acceptance: 'A lead at 80+ arrives at the sales destination with its summary and score reasons.' }
      },
      {
        id: 'REQ-06', title: 'Messages in the lead’s preferred language (English or Hindi)', flowStage: 'nurture',
        dependencies: ['REQ-02', 'REQ-03'],
        statement: 'Use the lead’s preferred language for every message, English or Hindi, from approved templates. WhatsApp uses template messages only.',
        acceptance: 'A lead who chose Hindi gets every message in Hindi from an approved template.',
        cites: [cite('doc-in-brd', 'India BRD · Languages')],
        rewrite: { statement: 'Send every message in the language the lead chose (English or Hindi), using approved templates only. WhatsApp messages are templates only.', acceptance: 'A lead who prefers Hindi receives every message in Hindi from an approved template.' }
      }
    ],
    nonFunctional: [
      {
        id: 'NFR-01', title: 'Use India time consistently',
        text: 'Evaluate contact windows, schedule messages and show business reports in IST.',
        verification: 'Test messages due at 08:59, 09:00, 21:00 and 21:01 IST. The system must send or hold each message at the correct boundary.',
        status: 'Ready to test'
      },
      {
        id: 'NFR-02', title: 'Keep lead data in India',
        text: 'Store and process lead data, uploaded files, backups and operational logs only in the approved India hosting boundary.',
        verification: 'Review the deployment, storage, backup and logging locations before release and confirm that customer data is not sent outside the approved boundary.',
        status: 'Compliance confirmation required'
      },
      {
        id: 'NFR-03', title: 'Send approved message versions only',
        text: 'SMS and WhatsApp can use only the active version of a template approved for the selected channel and language.',
        verification: 'An active approved template sends successfully. A missing, retired or unapproved template is blocked and the reason is recorded.',
        status: 'Template owner confirmation required'
      },
      {
        id: 'NFR-04', title: 'Make every automated decision traceable',
        text: 'Record each send, hold, block and sales handoff with the lead, outcome, rule, rule version and time of the decision.',
        verification: 'Choose a sample outcome and trace it back to the exact rule version and source information that produced it.',
        status: 'Ready to test'
      }
    ],
    measures: [
      {
        id: 'SM-01', title: 'Survey completion rate',
        text: 'Compare the share of eligible managed leads who complete the survey with the approved current-campaign baseline.',
        target: 'Improve on the approved baseline; the Business Owner confirms the numeric target before the pilot starts.',
        calculation: 'Completed surveys divided by eligible managed leads during the same reporting period.'
      },
      {
        id: 'SM-02', title: 'Consent breaches',
        text: 'Measure confirmed outbound messages sent without valid channel consent or sent to a do-not-contact lead.',
        target: '0 confirmed consent breaches.',
        calculation: 'Count confirmed invalid sends. Report messages blocked by the consent check separately as prevented sends.'
      },
      {
        id: 'SM-03', title: 'Timely sales handoff',
        text: 'Measure how quickly a lead with a priority score of 80 or more reaches the selected sales destination with its handoff summary.',
        target: 'Every eligible lead reaches sales on the same business day.',
        calculation: 'Time the handoff from the first qualifying score to confirmed receipt by the sales destination, and report any failures.'
      }
    ],
    assumptions: [
      {
        id: 'AS-01', title: 'The contact window is 09:00–21:00 IST',
        text: 'AIAE uses this proposed window for the draft journeys until Compliance confirms or changes it.',
        impact: 'Message schedules and contact-window tests cannot be finalized until the window is confirmed.',
        confirmedBy: 'Compliance'
      },
      {
        id: 'AS-02', title: 'SMS and WhatsApp providers will be available',
        text: 'The selected providers, sandbox access, credentials and webhook documentation will be available before channel integration starts.',
        impact: 'SMS and WhatsApp integration and end-to-end testing cannot finish without provider access.',
        confirmedBy: 'Integration Owner'
      },
      {
        id: 'AS-03', title: 'Version 1 supports English and Hindi',
        text: 'Tamil message templates are outside the pilot and will be added in a later approved version.',
        impact: 'The pilot needs an agreed fallback for a lead who requests Tamil.',
        confirmedBy: 'Business Owner'
      }
    ],
    questions: [
      {
        id: 'RQ-1', affects: 'REQ-02', topic: 'Consent',
        text: 'If a lead replies STOP to an SMS, should email stop too?',
        why: 'REQ-02 checks consent per channel. A STOP reply is clear for SMS, but the policy does not say whether it covers email.',
        impact: 'This decision controls whether an SMS opt-out also blocks email. Until it is confirmed, AIAE cannot finalize or test the cross-channel suppression rule in REQ-02.',
        cites: [cite('doc-in-consent', 'Consent policy · opt-out')],
        options: [
          { value: 'sms', label: 'No, SMS only', effect: { field: 'statement', append: 'A STOP reply to an SMS stops SMS only.' } },
          { value: 'all', label: 'Yes, every channel', effect: { field: 'statement', append: 'A STOP reply to an SMS stops every channel.' } }
        ],
        defaultValue: 'sms'
      },
      {
        id: 'RQ-2', affects: 'REQ-06', topic: 'Language',
        text: 'Which language should the first message use when a lead hasn’t chosen one?',
        why: 'REQ-06 uses the preferred language, but some campaign forms do not ask for it.',
        impact: 'This decision sets the default first-message language. Until it is confirmed, AIAE cannot fully test the language fallback in REQ-06.',
        cites: [cite('doc-in-schema', 'Lead form fields · channel_pref')],
        options: [
          { value: 'en', label: 'English', effect: { field: 'statement', append: 'Without a preference, the first message is in English.' } },
          { value: 'hi', label: 'Hindi', effect: { field: 'statement', append: 'Without a preference, the first message is in Hindi.' } },
          { value: 'ask', label: 'Ask in the first message', effect: { field: 'statement', append: 'Without a preference, the first message asks which language the lead prefers.' } }
        ],
        defaultValue: 'en'
      }
    ],
    whatToCheck: [
      'Each requirement describes what your team does today, in words you would use.',
      'Every acceptance check is something a tester could prove with sample leads.',
      'Rules marked (proposed), such as the contact window, still need Compliance to confirm them.',
      'Consent is checked per channel, including WhatsApp template messages.'
    ],
    revisions: {
      'REQ-04': {
        statement: 'Send messages only between 09:00 and 21:00 IST (proposed), with at most 3 follow-ups per journey, at least 2 days apart.',
        acceptance: 'A message due at 22:00 IST waits until 09:00 IST, follow-ups are at least 2 days apart, and a 4th follow-up is never sent.',
        note: 'Added a minimum gap of 2 days between follow-ups.'
      }
    },
    revisionDefault: 'REQ-04',
    approvesUnlock: 'Data design unlocks: AIAE maps your lead sources, consent records and channels to the new system.'
  });

  /* Per-system overrides (arrays replace the library list, so each one is complete). */
  var IN_ITEMS = AIAE.registry.content['in-common'].requirements.items;
  AIAE.defineContent('in-yp-lifeevent', 'requirements', {
    items: IN_ITEMS.concat([
      {
        id: 'REQ-07', title: 'Remind leads who haven’t finished the survey', flowStage: 'nurture',
        dependencies: ['REQ-02', 'REQ-03', 'REQ-04'],
        statement: 'Send one survey reminder by email or SMS if the survey is not finished within 2 days. It counts toward the 3 follow-ups.',
        acceptance: 'A lead who finishes the survey gets no reminder, and nobody gets more than one.',
        cites: [cite('doc-in-journeys', 'Journeys · survey reminder')],
        rewrite: { statement: 'If a lead hasn’t finished the survey after 2 days, send one reminder by email or SMS. It is one of the 3 follow-ups.', acceptance: 'Leads who finished the survey never get the reminder, and no one gets it twice.' }
      },
      {
        id: 'REQ-08', title: 'Record every decision', flowStage: 'audit',
        dependencies: ['REQ-02', 'REQ-04', 'REQ-05'],
        statement: 'Keep an audit trail of every message, hold and handoff with its rule and version.',
        acceptance: 'Each decision shows its rule and version.',
        cites: [cite('doc-in-brd', 'India BRD · Audit')],
        rewrite: { statement: 'Log every message, hold and handoff with the rule and version that decided it.', acceptance: 'Every decision in the log names its rule and version.' }
      }
    ])
  });
  var JP_ITEMS = AIAE.registry.content['jp-newsletter'].requirements.items;
  function jp(id) { return U.clone(JP_ITEMS.filter(function (x) { return x.id === id; })[0]); }
  AIAE.defineContent('jp-seminar', 'requirements', {
    items: [
      Object.assign(jp('REQ-01'), {
        title: 'Capture brochure and seminar inquiries',
        statement: 'Capture brochure requests and seminar inquiries from T_YEC_QUOTE_MST and T_SEMINAR_CONSULT_REQ.',
        acceptance: 'Every sample inquiry is captured once, with its source recorded.',
        rewrite: { statement: 'Capture every brochure request and seminar inquiry, and record which form it came from.', acceptance: 'Each sample inquiry appears once, with its source.' }
      }),
      jp('REQ-02'),
      {
        id: 'REQ-03', title: 'Match inquiries to existing leads', flowStage: 'match',
        statement: 'Match a new inquiry to an existing lead by email before any follow-up starts.',
        acceptance: 'A seminar applicant who already requested a brochure is stored as one lead.',
        cites: [cite('doc-jp-schema', 'Schema · EMAIL')],
        rewrite: { statement: 'Before following up, check whether the inquiry belongs to a lead we already have, using the email.', acceptance: 'A brochure requester who later applies for a seminar stays one lead.' }
      },
      jp('REQ-04'), jp('REQ-05'),
      Object.assign(jp('REQ-06'), {
        statement: 'Leads at priority 80+, or seminar applicants who ask for a consultation, go to the advisor review queue with a summary.',
        acceptance: 'Leads at 80+ reach the advisor review queue with their summary.',
        rewrite: { statement: 'Send leads at 80+, and seminar applicants who ask for a consultation, to the advisor review queue with a summary.', acceptance: 'A lead at 80+ is in the advisor review queue with its summary.' }
      }),
      Object.assign(jp('REQ-08'), {
        id: 'REQ-07', title: 'Record every decision',
        statement: 'Keep an audit trail of every send, hold and handoff decision with its rule and version.',
        acceptance: 'Each decision shows its rule and version.',
        rewrite: { statement: 'Log every send, hold and handoff with the rule and version that decided it.', acceptance: 'Every decision in the log names its rule and version.' }
      })
    ],
    questions: [AIAE.registry.content['jp-newsletter'].requirements.questions[0]],
    revisions: { 'REQ-04': AIAE.registry.content['jp-newsletter'].requirements.revisions['REQ-04'] }
  });

  /* ================================================================ model helpers (pure; no DOM) */
  var KIND_LABEL = { authentication: 'Authentication', capture: 'Capture', match: 'Matching', consent: 'Consent check', routing: 'Journey routing', nurture: 'Lead Management', priority: 'Priority score', handoff: 'Handoff', audit: 'Audit trail' };
  /* Maps a sys.flow step to a stage kind, so content written for the hero works for every lead flow. */
  function flowKind(f) {
    if (!f) return null;
    var s = (String(f.id || '') + ' ' + String(f.label || '')).toLowerCase();
    if (/consent|opt[_ -]?in/.test(s)) return 'consent';
    if (/priority|score|track|assign/.test(s)) return 'priority';
    if (/hand ?off|advisor|sales/.test(s)) return 'handoff';
    if (/rout|segment|journey|language/.test(s)) return 'routing';
    if (/dedupe|duplicate|match|complete/.test(s)) return 'match';
    if (/lead management|nurture|follow|revival|message|remind|email/.test(s)) return 'nurture';
    if (/capture|sign|select|request|inquiry|registration/.test(s)) return 'capture';
    return String(f.id || '');
  }
  /* {n, label, kind, id} of the sys.flow step for a kind, or a plain label when the flow has no such step. */
  function flowFor(sys, kind) {
    var flow = (sys && sys.flow) || [];
    for (var i = 0; i < flow.length; i++) {
      if (flowKind(flow[i]) === kind || flow[i].id === kind) return { n: i + 1, label: flow[i].label, kind: kind, id: flow[i].id };
    }
    return { n: null, label: KIND_LABEL[kind] || kind, kind: kind, id: null };
  }
  function slice(sys) { return (sys && sys.requirements) || null; }
  function active(sys) { var r = slice(sys); return r ? (r.items || []).filter(function (x) { return !x.removed; }) : []; }
  function isReviewed(it) { return it.status === 'reviewed' || (it.status === 'changed' && !it.pendingReview); }
  function counts(sys) {
    var items = active(sys);
    var r = slice(sys) || {}, qs = r.questions || [];
    var exact = (r.versions || []).length && !(r.versions[r.versions.length - 1] || {}).legacy;
    var reviewed = items.filter(function (it) { return isReviewed(it) && (!exact || it.review && it.review.version === r.version && it.review.by && it.review.at); }).length;
    var open = qs.filter(function (q) { return q.status !== 'answered'; }).length;
    return { total: items.length, reviewed: reviewed, pending: items.length - reviewed, questions: qs.length, open: open, resolved: qs.length - open };
  }
  function sync(sys) {
    if (!sys || !AIAE.lifecycle) return;
    var c = counts(sys);
    AIAE.lifecycle.setMilestone(sys, 'requirements', 'reviewed', c.total ? c.reviewed / c.total : 0);
    AIAE.lifecycle.setMilestone(sys, 'requirements', 'questionsResolved', c.questions ? c.resolved / c.questions : 1);
  }
  var PRIORITIES = ['Critical', 'High', 'Medium', 'Low'];
  function priorityLabel(value) {
    var label = String(value || '').trim().toLowerCase();
    if (/^should(?: have)?$/.test(label)) return 'Medium';
    if (/^could(?: have)?$/.test(label)) return 'Low';
    return PRIORITIES.find(function (priority) { return priority.toLowerCase() === label; }) || 'High';
  }
  function freshItem(src) {
    return {
      id: src.id, title: src.title, statement: src.statement, acceptance: src.acceptance, flowStage: src.flowStage,
      type: src.type || 'Functional', priority: priorityLabel(src.priority), exclusions: U.clone(src.exclusions || []),
      assumptions: U.clone(src.assumptions || []),
      dependencies: U.clone(src.dependencies || []),
      businessReason: src.businessReason || null, dependencyNote: src.dependencyNote || null,
      markets: src.markets || null, cites: U.clone(src.cites || []), status: 'drafted', pendingReview: false,
      revisedFrom: null, revisedBy: null, revisionNote: null, removed: false, notes: [], origin: 'ai',
      ownerId: null, sourceRefs: [], pending: { ownerId: null, action: null }, review: null
    };
  }
  function acceptanceCriteria(item) {
    return String(item.acceptance || '').split(/\n+/).map(function (line) {
      return line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, '').trim();
    }).filter(Boolean);
  }
  function requirementAssumptions(sys, item, historical) {
    var assumptions = item.assumptions, reference = false;
    if (assumptions == null && !historical && item.origin === 'ai') {
      var match = (AIAE.content(sys,'requirements').items || []).find(function (entry) {
        return entry.id === item.id && entry.title === item.title && entry.statement === item.statement && entry.acceptance === item.acceptance;
      });
      assumptions = match?.assumptions;
      reference = true;
    }
    return {items:Array.isArray(assumptions) ? assumptions.filter(text=>typeof text === 'string' && text.trim()) : [],reference:reference};
  }
  function build(content) {
    var items = (content.items || []).map(freshItem);
    return {
      version: 1, items: items,
      questions: (content.questions || []).map(function (q) { return { id: q.id, status: 'open', answer: null, answerLabel: null, at: null, by: null, pending: null }; }),
      revision: null, nextId: items.length + 1, versions: [], approvals: {}, reviewsByVersion: {}
    };
  }
  function ensure(sys, content) {
    if (!sys.requirements || !Array.isArray(sys.requirements.items)) sys.requirements = build(content || AIAE.content(sys, 'requirements'));
    return sys.requirements;
  }
  function hasAuthentication(sys) {
    return active(sys).some(function(item){return item.flowStage==='authentication'||/authentication|sign[ -]?in|log[ -]?in/i.test(item.title);});
  }
  function ensureAuthentication(sys, by, initial) {
    if(hasAuthentication(sys)||!by||!AIAE.person(by))return false;
    var r=ensure(sys);if(!initial)ensureVersion(sys);
    var authId=active(sys).some(function(item){return item.id==='REQ-09';})?nextId(sys):'REQ-09';
    var item=freshItem({id:authId,title:'Authentication and secure access',flowStage:'authentication',
      statement:'Provide account registration, sign-in and sign-out using an email address and password. Users must authenticate before opening lead-management screens or calling protected APIs.\n\nAccount creation: validate the email and required fields, prevent duplicate accounts, and verify email ownership before activating access. Store password hashes; never store, display or log plaintext passwords.\n\nSign-in and session: validate credentials, create a protected session, enforce the user’s assigned permissions, and handle invalid credentials without exposing account details. Expired or signed-out sessions must lose access.\n\nAccount recovery: let a user request an expiring, single-use password-reset link. A successful reset invalidates the used link and existing sessions.',
      acceptance:[
        'A user can register with an email address and password; missing or invalid input is rejected without creating an account.',
        'Registering an email already in use does not create a second account.',
        'An unverified account cannot access protected application screens or APIs.',
        'A verified, active user can sign in with the correct email and password and reach the lead-management workspace.',
        'Incorrect credentials show a generic error, do not create a session, and repeated failed attempts are rate limited.',
        'An unauthenticated user is sent to sign-in when opening a protected screen; protected API requests are rejected.',
        'A signed-in user cannot access data or actions beyond their assigned permissions.',
        'Sign-out ends the session; returning to a protected URL or reusing that session does not restore access.',
        'An expired session requires sign-in again before protected actions can continue.',
        'Password-reset requests do not reveal whether an account exists; expired or previously used links cannot reset a password.',
        'After a successful reset, the new password works, the previous password fails, and existing sessions are invalidated.',
        'Password values are hashed at rest and do not appear in application logs or error messages.'
      ].join('\n'),businessReason:'Protects lead information and ensures every user action is associated with an authenticated account.',
      cites:[{kind:'answer',label:'Confirmed application scope · Email and password authentication'}]});
    item.origin='user-request';item.ownerId=assigned(sys,'businessOwner')||by;item.pending=null;
    item.scopeDecision={projectId:sys.id,by:by,at:Date.now(),source:'user-request',text:'Use email and password authentication, including sign-up, sign-in, sign-out and password recovery.'};
    r.items.push(item);r.nextId=Number(item.id.replace(/\D/g,''))+1;
    if(!initial){saveVersion(sys,by,'Added email and password authentication',{refresh:true});artifact(sys,{status:'draft',version:r.version,at:Date.now()});}
    return true;
  }
  function sourceChoices(sys) {
    var context = sys.context || {}, gate = sys.gates && sys.gates.context || {};
    var approval = context.packageApprovals && context.packageApprovals[gate.version];
    var approved = approval && approval.sources || [];
    return approved.map(function (s) {
      var live = (context.sources || []).filter(function (x) { return x.id === s.id; })[0] || null;
      var held = !live || live.unreadable || ['quarantined','unreadable'].indexOf(live.status) !== -1;
      // Prototype Context approval accepts blank metadata; unchanged blanks are not a permission change.
      var permissionAccepted = AIAE.prototypeApprovalsOpen && gate.status === 'approved' || !!(live && live.permittedUse);
      return { id:s.id, name:s.name, docId:s.docId || null, version:s.version || null, currentVersion:live && live.version || null,
        permittedUse:live && live.permittedUse || null, approvedPermittedUse:s.permittedUse || null,
        status:live ? live.status : 'missing', eligible:!held && !!(live && live.status === 'read' && permissionAccepted && (live.permittedUse || null) === (s.permittedUse || null) && (live.version || null) === (s.version || null)) };
    });
  }
  function inputBasis(sys) {
    var c = sys.context || {}, context = sys.gates && sys.gates.context || {};
    var approval = c.packageApprovals && c.packageApprovals[context.version] || null;
    return U.clone({ projectId:sys.id,
      context:{ version:context.version || null, by:context.approvedBy || null, at:context.approvedAt || null,
        packageNumber:approval && approval.version || null, areas:approval && approval.content && approval.content.areas || null,
        sources:approval && approval.sources || null, questionnaire:approval && approval.questionnaire || null,
        gaps:approval && approval.content && approval.content.gaps || null, corrections:approval && approval.content && approval.content.corrections || null,
        liveQuestionnaire:(c.clarificationVersions || []).slice(-1)[0] || null, liveGaps:c.gapDetails || null, liveCorrections:c.facts || null,
        currentSources:(c.sources || []).map(function (s) { return { id:s.id, docId:s.docId || null, version:s.version || null, status:s.status, unreadable:!!s.unreadable, permittedUse:s.permittedUse || null }; }) } });
  }
  function readiness(sys) {
    var reasons = [], context = sys.gates && sys.gates.context || {};
    if (context.status !== 'approved') reasons.push('Approve the current Context Package first.');
    if (AIAE.prototypeApprovalsOpen) return reasons;
    var approved = sys.context && sys.context.packageApprovals && sys.context.packageApprovals[context.version];
    if(approved&&approved.content&&approved.content.understandingVersion&&!AIAE.preview&&!AIAE.contextKit.currentUnderstandingApproval(sys,AIAE.content(sys,'context')))reasons.push('The overall Understanding changed. Approve it and its new Context Package before generating requirements.');
    if (approved && approved.content && approved.content.basis && AIAE.contextKit && JSON.stringify(approved.content.basis) !== JSON.stringify(AIAE.contextKit.packageBasis(sys))) reasons.push('The approved Context Package no longer matches current inputs. Review and approve a new package version.');
    var held = sourceChoices(sys).filter(function (s) { return !s.eligible; });
    if (held.length) reasons.push('Source permission or readability changed for ' + held.map(function (s) { return s.name; }).join(', ') + '.');
    if (AIAE.contextKit && AIAE.contextKit.packageReadiness) reasons = reasons.concat(AIAE.contextKit.packageReadiness(sys, AIAE.content(sys, 'context')));
    return reasons;
  }
  function versionRecord(sys, number, by, at, basis, legacy) {
    var r = ensure(sys);
    return { projectId:sys.id, number:number, at:at || null, by:by || null, basis:U.clone(basis || null),
      items:U.clone(r.items), questions:U.clone(r.questions), revision:U.clone(r.revision), legacy:!!legacy };
  }
  function latestVersion(sys) {
    var r = slice(sys); if (!r) return null;
    var list = r.versions || [];
    return list[list.length - 1] || versionRecord(sys, r.version || 1, null, null, null, true);
  }
  function ensureVersion(sys) {
    var r = ensure(sys);
    if (!r.versions) r.versions = [];
    if (!r.approvals) r.approvals = {};
    if (!r.versions.length) r.versions.push(versionRecord(sys, r.version || 1, null, null, null, true));
    return r.versions[r.versions.length - 1];
  }
  function canSaveVersion(sys, baseNumber, baseBasis) {
    var current = latestVersion(sys);
    return !!(current && current.projectId === sys.id && current.number === Number(baseNumber) && JSON.stringify(baseBasis) === JSON.stringify(inputBasis(sys)));
  }
  function saveVersion(sys, by, reason, opts) {
    var r = ensure(sys), old = ensureVersion(sys), number = old.number + 1;
    r.version = number;
    r.items.forEach(function (it) { if (it.removed) return; it.review = null; if (it.status === 'changed') it.pendingReview = true; else it.status = 'drafted'; });
    var saved = versionRecord(sys, number, by, Date.now(), opts && opts.refresh ? inputBasis(sys) : old.basis, false);
    saved.reason = reason || null; r.versions.push(saved);
    if (r.cases) r.cases.current = false;
    var g = sys.gates && sys.gates.requirements;
    if (g && ['approved','awaiting','changes-requested','invalidated'].indexOf(g.status) !== -1) {
      g.status = 'ready'; g.signoffs = {}; g.approvedBy = null; g.approvedAt = null; g.version = null;
      g.history = g.history || []; g.history.push({ status:'invalidated', at:Date.now(), version:number, note:'Requirements changed; current version needs review.' });
    }
    sync(sys); return saved;
  }
  function captureInitial(sys, at) {
    var r = ensure(sys), list = r.versions || (r.versions = []);
    if (!list.length) list.push(versionRecord(sys, r.version || 1, 'aiae', at || Date.now(), inputBasis(sys), false));
    return list[list.length - 1];
  }
  function markReviewed(sys, id, by, at) {
    var it = findItem(sys, id), r = slice(sys);
    if (!it || !r || !by) return null;
    it.status = it.status === 'changed' ? 'changed' : 'reviewed'; it.pendingReview = false;
    it.review = { by:by, at:at || Date.now(), version:r.version || 1 };
    r.reviewsByVersion = r.reviewsByVersion || {};
    r.reviewsByVersion[r.version] = r.reviewsByVersion[r.version] || {};
    r.reviewsByVersion[r.version][id] = U.clone(it.review);
    sync(sys); return it.review;
  }
  function assigned(sys, role, stage) {
    var value = sys.stageApprovers && sys.stageApprovers[stage || 'requirements'] || sys.approvers && sys.approvers[role], id = Array.isArray(value) ? value[0] : value;
    var person = id && AIAE.person(id);
    return person && person.roles && person.roles[sys.workspaceId] ? id : null;
  }
  function approvalState(sys, by, role) {
    var r = slice(sys), current = latestVersion(sys), reasons = AIAE.prototypeApprovalsOpen ? [] : readiness(sys), basis = inputBasis(sys);
    var g = sys.gates && sys.gates.requirements || {}, ids = sourceChoices(sys).filter(function (s) { return s.eligible; }).map(function (s) { return s.id; });
    function known(id) { var p = id && AIAE.person(id); return !!(p && p.roles && p.roles[sys.workspaceId]); }
    if (!r || !current || current.legacy || current.projectId !== sys.id) reasons.push('Save a current requirements version first.');
    else if (!AIAE.prototypeApprovalsOpen && JSON.stringify(current.basis) !== JSON.stringify(basis)) reasons.push('The approved context changed. Refresh requirements from current inputs.');
    if (!AIAE.prototypeApprovalsOpen && !basis.context.packageNumber) reasons.push('The approved Context Package source version is not recorded.');
    (r && active(sys) || []).forEach(function (it) {
      if (!it.statement || !it.acceptance) reasons.push(it.id + ' needs a business rule and expected result.');
      if (!AIAE.prototypeApprovalsOpen && (!it.ownerId || !AIAE.person(it.ownerId) || !(AIAE.person(it.ownerId).roles || {})[sys.workspaceId])) reasons.push(it.id + ' needs a recorded project owner.');
      var scope=it.scopeDecision,confirmedScope=it.flowStage==='authentication'&&scope&&scope.projectId===sys.id&&scope.source==='user-request'&&known(scope.by)&&!!scope.at;
      if (!AIAE.prototypeApprovalsOpen && !confirmedScope && (!it.sourceRefs || !it.sourceRefs.length || it.sourceRefs.some(function (id) { return ids.indexOf(id) === -1; }))) reasons.push(it.id + ' needs current permitted source evidence; held input remains pending.');
      if (!AIAE.prototypeApprovalsOpen && it.pending) reasons.push(it.id + ' has unresolved owner or source input.');
      if (!AIAE.prototypeApprovalsOpen && (!it.review || it.review.version !== r.version || !known(it.review.by) || !it.review.at || !isReviewed(it))) reasons.push(it.id + ' needs review for Version ' + r.version + '.');
    });
    if (!AIAE.prototypeApprovalsOpen) (r && r.questions || []).forEach(function (q) { if (q.status !== 'answered' || !q.answerLabel || !known(q.by) || !q.at) reasons.push('Required decision ' + q.id + ' needs an actual recorded answer.'); });
    var people = { businessOwner:assigned(sys, 'businessOwner'), techLead:assigned(sys, 'techLead') };
    if (!AIAE.prototypeApprovalsOpen && (!people.businessOwner || !people.techLead)) reasons.push('Assign the project Business Owner and Technical Lead.');
    var pending = ['businessOwner','techLead'].filter(function (key) { return !(g.signoffs && g.signoffs[key]); });
    var mine = pending.filter(function (key) { return AIAE.prototypeApprovalsOpen && AIAE.person(by) || people[key] === by; });
    var chosen = role || mine[0] || null;
    if (by && (!chosen || mine.indexOf(chosen) === -1)) reasons.push('Only the current named reviewer can record a pending sign-off.');
    return { ok:!reasons.length, reasons:reasons, role:chosen, current:current, basis:basis };
  }
  function findItem(sys, id) { return (slice(sys) ? slice(sys).items : []).filter(function (x) { return x.id === id; })[0] || null; }
  function qContent(content, qid) { return (content.questions || []).filter(function (q) { return q.id === qid; })[0] || null; }
  function sentence(s) { s = String(s || '').trim(); if (!s) return ''; return /[.!?。]$/.test(s) ? s : s + '.'; }
  /* Records an answer and folds its effect into the affected requirement. text = a typed answer. */
  function answer(sys, content, qid, value, text, t, by) {
    var r = ensure(sys, content);
    var q = r.questions.filter(function (x) { return x.id === qid; })[0];
    var qc = qContent(content, qid);
    if (!q || !qc) return null;
    var live = !by && r.activeAmbiguity === qid && AIAE.ctx && AIAE.ctx().sys && AIAE.ctx().sys.id === sys.id && AIAE.ctx().pageKey === 'requirements';
    if (live) {
      var latest = latestVersion(sys), blocked = readiness(sys);
      if (latest && latest.basis && JSON.stringify(latest.basis) !== JSON.stringify(inputBasis(sys))) blocked.push('Refresh requirements from current inputs before answering.');
      if (blocked.length) { r.lastAnswerHold = { at:Date.now(), reasons:blocked }; return null; }
      by = AIAE.ctx().user && AIAE.ctx().user.id || null;
      if (!by) { r.lastAnswerHold = { at:Date.now(), reasons:['A named actor is required for this answer.'] }; return null; }
      ensureVersion(sys);
    }
    var opt = (qc.options || []).filter(function (o) { return o.value === value; })[0] || null;
    var item = findItem(sys, qc.affects);
    q.status = 'answered';
    q.answer = opt ? opt.value : 'text';
    q.answerLabel = opt ? opt.label : String(text || '').trim();
    q.at = t || Date.now();
    q.by = by || null; q.pending = null;
    if (AIAE.chat && AIAE.chat.recordAnswer) AIAE.chat.recordAnswer(sys, 'requirements', 'requirements-' + qid, qc.text, q.answerLabel, q.at);
    if (item) {
      item.notes = (item.notes || []).filter(function (n) { return n.q !== qid; });
      if (opt && opt.effect) {
        var field = opt.effect.field || 'statement';
        var base = item['_base_' + field] !== undefined ? item['_base_' + field] : item[field];
        item['_base_' + field] = base;
        item[field] = String(base).trim() + ' ' + sentence(opt.effect.append);
        item.notes.push({ q: qid, text: opt.label, kind: 'option' });
      } else if (text) {
        item.notes.push({ q: qid, text: sentence(text), kind: 'text' });
      }
      item.answeredBy = qid;
    }
    sync(sys);
    if (live) { saveVersion(sys, by, 'Business answer from Requirements conversation'); r.lastAnswerHold = null; }
    return item;
  }
  function skip(sys, qid, t, by, ownerId, action) {
    var r = slice(sys);
    var q = r && r.questions.filter(function (x) { return x.id === qid; })[0];
    if (!q) return;
    q.status = 'skipped'; q.at = t || Date.now(); q.by = by || null;
    q.pending = { ownerId:ownerId || null, action:action || null };
    sync(sys);
  }
  function reopenQuestion(sys, qid) {
    var r = slice(sys);
    var q = r && r.questions.filter(function (x) { return x.id === qid; })[0];
    if (!q) return;
    q.status = 'open'; q.answer = null; q.answerLabel = null; q.at = null; q.by = null; q.pending = null;
    sync(sys);
  }
  function markAllReviewed(sys, content, t) {
    var r = ensure(sys, content);
    r.questions.forEach(function (q) {
      if (q.status !== 'open') return;
      var qc = qContent(content, q.id);
      if (qc) answer(sys, content, q.id, qc.defaultValue || (qc.options[0] && qc.options[0].value), null, t);
    });
    r.items.forEach(function (it) { if (!it.removed && !isReviewed(it)) { it.status = 'reviewed'; it.pendingReview = false; } });
    sync(sys);
  }
  function nextId(sys) {
    var r = slice(sys);
    var max = 0;
    (r ? r.items : []).forEach(function (x) { var n = Number(String(x.id).replace(/\D/g, '')); if (n > max) max = n; });
    return 'REQ-' + String(max + 1).padStart(2, '0');
  }
  function snapshot(it) { return { title: it.title, statement: it.statement, acceptance: it.acceptance, priority: priorityLabel(it.priority) }; }
  function href(sys) { return 'requirements.html?sys=' + encodeURIComponent(sys.id) + '&view=review'; }
  function artifact(sys, patch) {
    var r = slice(sys) || {};
    return AIAE.lifecycle.upsertArtifact(sys, Object.assign({
      id: 'art-requirements', kind: 'requirements', title: 'Requirements', stage: 'requirements', version: r.version || 1,
      href: href(sys), builtFrom: ['art-requirements-draft', 'art-context-summary', 'art-source-register']
    }, patch || {}));
  }
  function seedOf(sys) {
    var id = (sys.origin && sys.origin.seedId) || sys.id;
    return AIAE.registry.systemSeeds[id] || null;
  }
  /* REQ ids the latest change request targets (falls back to the library's default target). */
  function reviseTargets(sys, content) {
    var g = sys.gates && sys.gates.requirements;
    var cr = g && g.changeRequests ? g.changeRequests[g.changeRequests.length - 1] : null;
    var ids = [];
    (cr ? cr.items : []).forEach(function (it) {
      var t = String(it.target || '');
      var m = t.match(/REQ-\d+/g);
      (m || []).forEach(function (id) { if (ids.indexOf(id) === -1 && findItem(sys, id)) ids.push(id); });
    });
    if (!ids.length && content.revisionDefault && findItem(sys, content.revisionDefault)) ids.push(content.revisionDefault);
    if (!ids.length && active(sys)[0]) ids.push(active(sys)[0].id);
    return { ids: ids, request: cr };
  }

  /* ================================================================ v2.2 02a: test and UAT cases
   * The case library (scenarios per requirement) stays in the plan content so Test, Design and UAT keep resolving it. What moved
   * here is ownership: the cases are drafted with the requirements, approved and locked at gate `testCases` (QA Lead + Business
   * Owner), and Plan only links to the locked set. State lives in sys.requirements.cases; the lock itself is derived from the gate,
   * so reopening or invalidating the gate unlocks the cases again. */
  var CASE_TYPES = [
    { key: 'positive', label: 'Positive', suffix: 'P' },
    { key: 'negative', label: 'Negative', suffix: 'N' },
    { key: 'boundary', label: 'Boundary', suffix: 'B' },
    { key: 'failure', label: 'Failure', suffix: 'F' },
    { key: 'consent', label: 'Consent', suffix: 'C' },
    { key: 'permission', label: 'Permission', suffix: 'A' },
    { key: 'recovery', label: 'Recovery', suffix: 'R' }
  ];
  function planContent(sys) { return AIAE.content(sys, 'plan') || {}; }
  // Older sample projects saved the approval status without an approved version.
  function restoreSampleApproval(sys) {
    var r = slice(sys), g = sys.gates && sys.gates.requirements;
    if (!AIAE.prototypeApprovalsOpen || !sys.fixture || !g?.sample || g.status !== 'approved' ||
      g.approvedBy || g.approvedAt || g.history?.length || Object.keys(g.signoffs || {}).length ||
      !r?.items?.length || g.version !== r.version || r.approvals?.[g.version] || readiness(sys).length) return;
    var version = r.versions?.length ? latestVersion(sys) : captureInitial(sys, sys.updatedAt);
    if (version.legacy || version.projectId !== sys.id || version.number !== g.version ||
      JSON.stringify(version.items) !== JSON.stringify(r.items) ||
      JSON.stringify(version.questions) !== JSON.stringify(r.questions)) return;
    r.approvals = r.approvals || {};
    r.approvals[g.version] = {
      sample:true, projectId:sys.id, number:version.number, by:null, at:null,
      basis:U.clone(version.basis), items:U.clone(version.items), questions:U.clone(version.questions), signoffs:{}
    };
  }
  function currentRequirementsApproval(sys) {
    var r = slice(sys), g = sys.gates && sys.gates.requirements || {}, v = latestVersion(sys);
    var a = r && r.approvals && r.approvals[g.version];
    return !!(g.status === 'approved' && v && !v.legacy && a && a.projectId === sys.id &&
      (!a.sample || AIAE.prototypeApprovalsOpen && sys.fixture && g.sample && !readiness(sys).length) &&
      g.version === v.number && a.number === v.number && JSON.stringify(a.basis) === JSON.stringify(v.basis) &&
      JSON.stringify(a.items) === JSON.stringify(r.items) && JSON.stringify(a.questions) === JSON.stringify(r.questions) &&
      JSON.stringify(a.signoffs) === JSON.stringify(g.signoffs) &&
      approvalState(sys, null, null).ok);
  }
  function caseBasis(sys) {
    var r = slice(sys), g = sys.gates && sys.gates.requirements || {}, v = latestVersion(sys), a = r && r.approvals && r.approvals[g.version];
    return U.clone({ projectId:sys.id, requirementsVersion:v && v.number || null,
      requirementsBasis:v && v.basis || null, requirementsItems:v && v.items || null,
      approval:a || null, approved:currentRequirementsApproval(sys), architecture:AIAE.design && AIAE.design.current(sys), architectureApproval:sys.design && sys.design.signoff });
  }
  function caseVersions(sys) { var r = slice(sys); return r && r.cases && r.cases.versions || []; }
  function latestCaseVersion(sys) { var list = caseVersions(sys); return list[list.length - 1] || null; }
  function caseReviewers(sys) { return { qaLead:assigned(sys, 'qaLead', 'cases'), businessOwner:assigned(sys, 'businessOwner', 'cases') }; }
  function caseUatChoices(sys) { var content=AIAE.uatLib&&AIAE.uatLib.content&&AIAE.uatLib.content(sys); return (content&&content.scenarios||[]).map(function(s){return {id:s.id,reqId:s.req,title:s.title};}); }
  function caseWriter(sys, id) { var p=id&&AIAE.person(id), roles=p&&p.roles&&p.roles[sys.workspaceId]; return !!(p && (AIAE.prototypeApprovalsOpen || Array.isArray(roles) && roles.some(function(r){return r!=='viewer';}))); }
  function caseDraftReady(sys) {
    var v = latestVersion(sys);
    return !!(v && !v.legacy && v.projectId === sys.id && (AIAE.prototypeApprovalsOpen || JSON.stringify(v.basis) === JSON.stringify(inputBasis(sys)) && !readiness(sys).length));
  }
  function caseInputReady(sys) { return caseDraftReady(sys) && currentRequirementsApproval(sys) && AIAE.design.currentSignoff(sys) && sys.gates.data.status==='approved'; }
  function caseRecord(sys, groups, by, reason, basis) {
    var old = latestCaseVersion(sys);
    return { projectId:sys.id, number:old ? old.number + 1 : 1, at:Date.now(), by:by || 'aiae',
      reason:reason || null, basis:U.clone(basis), groups:U.clone(groups), status:'draft' };
  }
  function draftCaseGroups(sys) {
    return caseRequirements(sys).map(function (req) {
      return { reqId:req.id, reqTitle:req.title, scenarios:caseGroups(sys, req).map(function (group) {
        return { id:group.id, title:group.title, cases:group.cases.map(function (c) {
          return Object.assign({}, U.clone(c), { reqId:req.id, scenarioId:group.id,
            preconditions:c.steps && c.steps[0] || '', inputs:c.steps && c.steps[1] || '',
            mandatory:null, applicability:'pending', applicabilityReason:'', sourceRefs:[], testDataRefs:[], uatRefs:[],
            pending:{ ownerId:null, action:'' } });
        }) };
      }) };
    });
  }
  function caseItems(v) {
    return (v && v.groups || []).reduce(function (all, req) {
      return all.concat((req.scenarios || []).reduce(function (items, scenario) { return items.concat(scenario.cases || []); }, []));
    }, []);
  }
  function saveCaseVersion(sys, groups, by, baseNumber, baseBasis, opts) {
    var c = ensure(sys).cases || {}, old = latestCaseVersion(sys);
    if (!caseWriter(sys, by)) return { ok:false, reason:'A named project editor must save this case set.' };
    if ((old ? old.number : 0) !== Number(baseNumber || 0) || (old && old.projectId !== sys.id) ||
      JSON.stringify(baseBasis) !== JSON.stringify(caseBasis(sys))) return { ok:false, reason:'The requirements or case set changed. Reopen the current draft before saving.' };
    if (old && c.approvals && c.approvals[old.number] && !(opts && opts.newDraft)) return { ok:false, reason:'Create a controlled new draft before changing approved expected results.' };
    if (!caseDraftReady(sys)) return { ok:false, reason:'Resolve held inputs and save a current requirements draft before editing cases.' };
    var basis = opts && opts.refresh ? caseBasis(sys) : old ? old.basis : caseBasis(sys);
    var reqIds=caseRequirements(sys).map(function(x){return x.id;}), groupIds=[];
    if (!Array.isArray(groups) || !groups.length || !groups.every(function (g) {
      if (!g || reqIds.indexOf(g.reqId)===-1 || groupIds.indexOf(g.reqId)!==-1 || !Array.isArray(g.scenarios)) return false;
      groupIds.push(g.reqId);
      return g.scenarios.every(function(s){return s && Array.isArray(s.cases) && s.cases.every(function(it){return it && it.reqId===g.reqId && it.scenarioId===s.id && typeof it.testId==='string';});});
    })) return { ok:false, reason:'The case set contains an unrelated or incomplete requirement group.' };
    if (old && !(opts && opts.force) && JSON.stringify(old.groups) === JSON.stringify(groups) && JSON.stringify(old.basis) === JSON.stringify(basis)) return { ok:true, current:old, unchanged:true };
    var saved = caseRecord(sys, groups, by, opts && opts.reason || 'Cases edited', basis);
    c.versions = c.versions || []; c.versions.push(saved); c.reviewsByVersion = c.reviewsByVersion || {};
    c.drafted = true; c.draftedAt = saved.at; c.inputVersion = casesVersion(sys); c.current = true;
    c.testsLocked = false; c.lockedAt = null; c.lockedBy = null; c.lockedVersion = null; c.uatSheet = null;
    ensure(sys).cases = c;
    var gate = sys.gates && sys.gates.testCases;
    if (gate && ['approved','awaiting','changes-requested','invalidated'].indexOf(gate.status) !== -1) {
      gate.status = 'ready'; gate.signoffs = {}; gate.approvedBy = null; gate.approvedAt = null; gate.version = null;
      gate.history = gate.history || []; gate.history.push({ status:'invalidated', at:saved.at, version:saved.number, note:'Case set changed; current version needs review.' });
    }
    casesArtifact(sys, { status:'draft', version:saved.number, at:saved.at });
    return { ok:true, current:saved };
  }
  function markCaseReviewed(sys, testId, by) {
    var v = latestCaseVersion(sys), c = ensure(sys).cases, item = caseItems(v).filter(function (x) { return x.testId === testId; })[0];
    if (!v || !item || c.approvals && c.approvals[v.number] || !caseWriter(sys,by) || JSON.stringify(v.basis) !== JSON.stringify(caseBasis(sys))) return null;
    c.reviewsByVersion = c.reviewsByVersion || {}; c.reviewsByVersion[v.number] = c.reviewsByVersion[v.number] || {};
    return c.reviewsByVersion[v.number][testId] = { by:by, at:Date.now(), version:v.number };
  }
  function caseApprovalState(sys, by, role) {
    var v = latestCaseVersion(sys), c = slice(sys) && slice(sys).cases || {}, g = sys.gates && sys.gates.testCases || {};
    var reasons = [], people = caseReviewers(sys), choices = sourceChoices(sys).filter(function (s) { return s.eligible; }).map(function (s) { return s.id; });
    if (!AIAE.prototypeApprovalsOpen && !caseInputReady(sys)) reasons.push('Approve Solution Design and the current requirements, and resolve held inputs first.');
    if (!v || v.projectId !== sys.id || !AIAE.prototypeApprovalsOpen && JSON.stringify(v.basis) !== JSON.stringify(caseBasis(sys))) reasons.push('Save a case set against the current approved requirements.');
    var items = caseItems(v), reviews = c.reviewsByVersion && v && c.reviewsByVersion[v.number] || {};
    var uatIds=caseUatChoices(sys).map(function(x){return x.id;});
    if (!items.length) reasons.push('The case set has no recorded cases.');
    var currentReqs = caseRequirements(sys).map(function (req) { return req.id; });
    currentReqs.forEach(function (id) { if (!items.some(function (it) { return it.reqId === id; })) reasons.push(id + ' needs a current linked case.'); });
    var seenCaseIds=[];
    items.forEach(function (it) {
      var id = it.testId || it.id, p = it.pending || {}, review = reviews[id], reviewer = review && AIAE.person(review.by);
      if (!id || seenCaseIds.indexOf(id)!==-1) reasons.push('Each case needs a distinct recorded ID.');
      seenCaseIds.push(id);
      if (!it.reqId || currentReqs.indexOf(it.reqId) === -1 || !it.preconditions || !it.inputs || !it.expected) reasons.push(id + ' needs a current requirement, preconditions, inputs and expected result.');
      if (!AIAE.prototypeApprovalsOpen && (it.mandatory === null || it.mandatory === undefined || !['applicable','excluded'].includes(it.applicability) || (it.applicability === 'excluded' && !it.applicabilityReason))) reasons.push(id + ' needs a mandatory and applicability decision.');
      if (!AIAE.prototypeApprovalsOpen && (it.sourceRefs || []).some(function (ref) { return choices.indexOf(ref) === -1; })) reasons.push(id + ' cites a held or unavailable source.');
      if (!AIAE.prototypeApprovalsOpen && (it.uatRefs || []).some(function (ref) { return uatIds.indexOf(ref) === -1; })) reasons.push(id + ' cites an unknown UAT reference.');
      if (!AIAE.prototypeApprovalsOpen && (!p.ownerId || !p.action || !caseWriter(sys,p.ownerId))) reasons.push(id + ' needs a named owner and next action for test-data mapping.');
      if (!AIAE.prototypeApprovalsOpen && (!review || review.version !== v.number || !reviewer || !caseWriter(sys,review.by))) reasons.push(id + ' needs a human review for this case-set version.');
    });
    if (!AIAE.prototypeApprovalsOpen && (!people.qaLead || !people.businessOwner)) reasons.push('Assign the project QA Lead and Business Owner.');
    var pending = ['qaLead','businessOwner'].filter(function (key) { return !(g.signoffs && g.signoffs[key]); });
    var mine = pending.filter(function (key) { return AIAE.prototypeApprovalsOpen && AIAE.person(by) || people[key] === by; }), chosen = role || mine[0] || null;
    if (by && (!chosen || mine.indexOf(chosen) === -1)) reasons.push('Only the current named reviewer can sign the selected role.');
    return { ok:!reasons.length, reasons:reasons, current:v, basis:caseBasis(sys), people:people, pending:pending, role:chosen, items:items };
  }
  function currentCasesApproval(sys) {
    var r = slice(sys), c = r && r.cases || {}, g = sys.gates && sys.gates.testCases || {}, v = latestCaseVersion(sys);
    var a = v && c.approvals && c.approvals[v.number];
    return !!(g.status === 'approved' && v && a && a.projectId === sys.id && a.number === v.number && g.version === v.number &&
      JSON.stringify(a.basis) === JSON.stringify(v.basis) && JSON.stringify(a.groups) === JSON.stringify(v.groups) &&
      JSON.stringify(a.signoffs) === JSON.stringify(g.signoffs) && caseApprovalState(sys, null, null).ok &&
      ['qaLead','businessOwner'].every(function (role) { return g.signoffs && g.signoffs[role] && g.signoffs[role].version === v.number && (AIAE.prototypeApprovalsOpen && AIAE.person(g.signoffs[role].by) || g.signoffs[role].by === caseReviewers(sys)[role]); }));
  }
  function casesState(sys) {
    var r = slice(sys), c = (r && r.cases) || {};
    return { drafted: !!c.drafted, draftedAt: c.draftedAt || null, inputVersion:c.inputVersion || null,
      current:!!(latestCaseVersion(sys) && latestCaseVersion(sys).projectId === sys.id && JSON.stringify(latestCaseVersion(sys).basis) === JSON.stringify(caseBasis(sys))),
      testsLocked: !!c.testsLocked, lockedAt: c.lockedAt || null, lockedBy: c.lockedBy || null, lockedVersion: c.lockedVersion || null, uatSheet: c.uatSheet || null };
  }
  function writeCases(sys, patch) { var r = ensure(sys); r.cases = Object.assign(r.cases || {}, patch); return r.cases; }
  function casesLocked(sys) { return currentCasesApproval(sys); }
  function casesVersion(sys) { return (slice(sys) && slice(sys).version) || 1; }
  /* The requirements the cases are written against: the live requirement list, or the library list before the draft exists. */
  function caseRequirements(sys) {
    var items = active(sys);
    if (items.length) return items.map(function (it) { return { id: it.id, title: it.title }; });
    return (planContent(sys).requirements || []).map(function (r) { return { id: r.id, title: r.title }; });
  }
  function casesForScenario(source, scenarioId) {
    scenarioId = scenarioId || source.id;
    var runStep = source.when || 'Run the requirement flow.';
    return CASE_TYPES.map(function (type) {
      var testId = 'TC-' + scenarioId + '-' + type.suffix;
      var base = { id: testId, testId: testId, caseType: type.key, caseLabel: type.label };
      if (type.key === 'positive') return Object.assign(base, { title: 'Expected path', steps: [source.given, runStep].filter(Boolean), expected: source.then || source.expected || 'The expected action completes and is recorded.' });
      if (type.key === 'negative') return Object.assign(base, { title: 'Invalid input', steps: ['Change a required scenario input so it is missing or invalid.', runStep], expected: 'The invalid action is blocked safely and the reason is recorded.' });
      if (type.key === 'boundary') return Object.assign(base, { title: 'Exact rule limit', steps: ['Set the relevant time, score, count, or field value exactly at its approved limit.', runStep], expected: 'The exact limit is handled correctly without an off-by-one error.' });
      if (type.key === 'failure') return Object.assign(base, { title: 'Dependency failure', steps: ['Make a required dependency unavailable or return an error.', runStep], expected: 'The action fails safely, records the cause and does not create a partial outcome.' });
      if (type.key === 'consent') return Object.assign(base, { title: 'Consent withdrawn', steps: ['Remove or withdraw the relevant channel consent.', runStep], expected: 'Contact is blocked before sending and the consent decision is recorded.' });
      if (type.key === 'permission') return Object.assign(base, { title: 'Insufficient permission', steps: ['Run the action as a user or service without the required permission.', runStep], expected: 'Access is denied without exposing protected data, and the denial is recorded.' });
      return Object.assign(base, { title: 'Recovery and retry', steps: ['Cause a temporary failure, restore the dependency, then retry once.', runStep], expected: 'The flow recovers without duplicate contact, duplicate handoff or lost data.' });
    });
  }
  /* Every scenario gets the seven v2.2 case classes. */
  function caseGroups(sys, req) {
    var sources = (planContent(sys).scenarios || []).filter(function (x) { return x.req === req.id; });
    if (!sources.length) {
      sources = [
        { id: req.id + '-S1', title: 'Expected requirement flow', given: 'valid data meets the approved requirement', when: 'the requirement flow runs', then: 'the expected action completes and is recorded' },
        { id: req.id + '-S2', title: 'Invalid input handling', given: 'a required value is missing or invalid', when: 'the requirement flow runs', then: 'the action is blocked safely and the reason is recorded' }
      ];
    }
    return sources.map(function (source, scenarioIndex) {
      var scenarioId = source.id || req.id + '-SC-' + (scenarioIndex + 1);
      var cases = casesForScenario(source, scenarioId);
      return { id: scenarioId, title: source.title || 'Scenario ' + (scenarioIndex + 1), cases: cases };
    });
  }
  function caseCounts(sys) {
    var reqs = caseRequirements(sys), scenarios = 0;
    reqs.forEach(function (r) { scenarios += caseGroups(sys, r).length; });
    return { requirements: reqs.length, scenarios: scenarios, cases: scenarios * CASE_TYPES.length };
  }
  /* How the cases cover the kinds of check the delivery flow asks for. Derived from the scenarios, never typed in. */
  function caseCoverage(sys) {
    var list = planContent(sys).scenarios || [], reqs = caseRequirements(sys);
    var consentReqs = reqs.filter(function (r) { return /consent|opt-in|do-not-contact|permission/i.test(r.title); }).map(function (r) { return r.id; });
    var count = function (fn) { return list.filter(fn).length; };
    return [
      { label: 'Positive', n: count(function (x) { return x.type === 'happy'; }) },
      { label: 'Negative', n: count(function (x) { return x.type === 'negative'; }) },
      { label: 'Boundary', n: reqs.length },
      { label: 'Consent', n: consentReqs.length || reqs.length },
      { label: 'Permission', n: reqs.length },
      { label: 'Failure', n: reqs.length },
      { label: 'Recovery', n: reqs.length }
    ];
  }
  function casesArtifact(sys, patch) {
    return AIAE.lifecycle.upsertArtifact(sys, Object.assign({
      id: 'art-test-scenarios', kind: 'test-scenarios', title: 'Test and UAT cases', stage: 'data', version: latestCaseVersion(sys) && latestCaseVersion(sys).number || 1,
      href: 'cases.html?sys=' + encodeURIComponent(sys.id) + '&view=cases', builtFrom: ['art-requirements']
    }, patch || {}));
  }
  function markDrafted(sys, t) {
    t = t || Date.now();
    if (!caseDraftReady(sys)) return null;
    var prior = latestCaseVersion(sys);
    if (prior) return prior;
    var record = caseRecord(sys, draftCaseGroups(sys), 'aiae', 'Generated proposal for human review', caseBasis(sys));
    var c = writeCases(sys, { drafted:true, draftedAt:t, inputVersion:casesVersion(sys), current:true });
    c.versions = c.versions || []; c.versions.push(record);
    casesArtifact(sys, { status:'draft', version:record.number, at:t });
    return record;
  }
  /* 02a approved: expected results are locked and the draft UAT sheet is generated. Idempotent (live approval + replays). */
  function lockCases(sys, gateKey, t) {
    t = t || Date.now();
    var v = latestCaseVersion(sys);
    if (!v || !caseApprovalState(sys, null, null).ok) return;
    var g = (sys.gates && sys.gates.testCases) || {};
    var version = v.number, c = writeCases(sys, { testsLocked:true, lockedAt:g.approvedAt || t, lockedBy:g.approvedBy || null,
      lockedVersion:version, uatSheet:{ id:'art-uat-sheet-draft', version:version, rows:caseItems(v).length, at:t } });
    c.approvals = c.approvals || {};
    c.approvals[version] = { projectId:sys.id, number:version, by:g.approvedBy, at:g.approvedAt || t,
      basis:U.clone(v.basis), groups:U.clone(v.groups), reviews:U.clone(c.reviewsByVersion && c.reviewsByVersion[version] || {}), signoffs:U.clone(g.signoffs || {}) };
    casesArtifact(sys, { status:'approved', approvedBy:g.approvedBy || null, approvedAt:g.approvedAt || t, version:version, at:t });
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-uat-sheet-draft', kind: 'uat-sheet-draft', title: 'Draft UAT sheet (not executed)', stage: 'data', version: version, status: 'draft',
      href: 'cases.html?sys=' + encodeURIComponent(sys.id) + '&view=cases', builtFrom: ['art-test-scenarios'], at: t
    });
  }

  AIAE.requirementsModel = {
    PRIORITIES: PRIORITIES, priorityLabel: priorityLabel,
    acceptanceCriteria: acceptanceCriteria, assumptions: requirementAssumptions,
    flowKind: flowKind, flowFor: flowFor, KIND_LABEL: KIND_LABEL,
    active: active, isReviewed: isReviewed, counts: counts, sync: sync, ensure: ensure, build: build, findItem: findItem,
    inputBasis: inputBasis, sourceChoices: sourceChoices, readiness: readiness, latestVersion: latestVersion,
    ensureVersion: ensureVersion, canSaveVersion: canSaveVersion, saveVersion: saveVersion, captureInitial: captureInitial,
    approvalState: approvalState, markReviewed: markReviewed, hasAuthentication:hasAuthentication, ensureAuthentication:ensureAuthentication,
    questionContent: qContent, answer: answer, skip: skip, reopenQuestion: reopenQuestion, markAllReviewed: markAllReviewed,
    nextId: nextId, snapshot: snapshot, artifact: artifact, href: href, reviseTargets: reviseTargets, sentence: sentence,
    CASE_TYPES: CASE_TYPES, casesForScenario: casesForScenario, casesState: casesState, casesLocked: casesLocked, caseRequirements: caseRequirements, caseGroups: caseGroups,
    restoreSampleApproval:restoreSampleApproval, currentRequirementsApproval:currentRequirementsApproval,
    currentCasesApproval:currentCasesApproval, caseBasis:caseBasis, latestCaseVersion:latestCaseVersion,
    caseItems:caseItems, draftCaseGroups:draftCaseGroups, saveCaseVersion:saveCaseVersion, markCaseReviewed:markCaseReviewed, caseApprovalState:caseApprovalState, caseUatChoices:caseUatChoices,
    caseCounts: caseCounts, caseCoverage: caseCoverage, markDrafted: markDrafted, lockCases: lockCases
  };

  /* ================================================================ stage init, checkpoints, job */
  AIAE.defineStageInit('requirements', function (sys, content) { return build(content); });

  AIAE.onCheckpoint('requirements.review', function (sys, content, market, t) {
    ensure(sys, content);
    var seed = seedOf(sys);
    var ms = seed && seed.seedCheckpoint === 'requirements.review' && seed.seedState && seed.seedState.milestones ? seed.seedState.milestones.requirements : null;
    if (ms && ms.reviewed >= 1) markAllReviewed(sys, content, t);
    artifact(sys, { status: 'draft', at: t });
    markDrafted(sys, t);
    sync(sys);
  });
  AIAE.onCheckpoint('requirements.approved', function (sys, content, market, t) {
    markAllReviewed(sys, content, t);
    var g = sys.gates.requirements || {};
    artifact(sys, { status: 'approved', approvedBy: g.approvedBy || sys.approvers.businessOwner, approvedAt: g.approvedAt || t, at: t });
    markDrafted(sys, t);
    sync(sys);
  });
  /* Flow stage 6 replay: the QA Lead and Business Owner approve the cases at the checkpoint after the data design, so Design is unlocked on seeded systems. */
  AIAE.onCheckpoint('data.cases', function (sys, content, market, t) { lockCases(sys, 'testCases', t); });
  AIAE.onGateApproved('testCases', lockCases);
  AIAE.defineStageView('data', function (sys) {
    var DM = AIAE.dataDesignModel;
    if (!sys || !DM) return 'mapping';
    if (sys.gates.data.status === 'approved' || DM.currentModelApproval(sys)) return 'flow';
    return DM.currentMappingApproval(sys) ? 'model' : 'mapping';
  });
  AIAE.GATES.testCases.ready = function (sys) { return casesState(sys).drafted ? null : 'The test and UAT cases are still being drafted.'; };
  AIAE.GATES.testCases.notReadyLabel = 'AIAE is drafting the test and UAT cases';
  AIAE.GATES.testCases.reviseJob = 'requirements.casesrevise';   // QA changes revise the cases, never the requirement wording

  AIAE.defineJob('requirements.generate', {
    agent: 'discovery', title: 'Preparing requirements',
    canStart: function (sys) { return readiness(sys).length === 0; },
    steps: function (sys, content) {
      return [
        { id: 'context', label: 'Reading the approved Context Package', ms: 850 },
        { id: 'draft', label: 'Drafting requirements and acceptance checks', ms: 1150 },
        { id: 'ambiguities', label: 'Finding ambiguities that need a decision', ms: 900 },
        { id: 'dependencies', label: 'Linking requirement dependencies', ms: 800 }
      ];
    },
    onStep: function (sys, step, i) { if (i === 0) sys.requirementsGenerationBasis = inputBasis(sys); },
    complete: function (sys, content) {
      var t = Date.now();
      var blocked = readiness(sys);
      if (sys.requirementsGenerationBasis && JSON.stringify(sys.requirementsGenerationBasis) !== JSON.stringify(inputBasis(sys))) blocked.push('Inputs changed while requirements were being drafted. Retry from the current approved inputs.');
      if (blocked.length) { sys.requirementsGenerationHold = { at:t, reasons:blocked }; return; }
      var r = ensure(sys, content), previous = latestVersion(sys);
      var sources = sourceChoices(sys).filter(function (s) { return s.eligible; });
      r.items.forEach(function (it) {
        if (!it.ownerId) it.ownerId = assigned(sys, 'businessOwner');
        if (!it.sourceRefs || !it.sourceRefs.length) it.sourceRefs = sources.filter(function (s) { return (it.cites || []).some(function (cite) { return cite.docId && cite.docId === s.docId; }); }).map(function (s) { return s.id; });
        if (it.ownerId && it.sourceRefs.length && !(it.pending && it.pending.action)) it.pending = null;
      });
      var session=AIAE.store&&AIAE.store.get().session;
      var authenticationAdded=ensureAuthentication(sys,session&&session.userId,true);
      if ((r.versions || []).length && (authenticationAdded || previous.legacy || JSON.stringify(previous.basis) !== JSON.stringify(inputBasis(sys)))) saveVersion(sys, 'aiae', 'Prepared from the current approved Context Package', { refresh:true });
      else captureInitial(sys, t);
      sys.requirementsGenerationHold = null;
      sys.requirementsGenerationBasis = null;
      sys.checkpoint = 'requirements.review';
      artifact(sys, { status: 'draft', at: t });
      sync(sys);
      AIAE.model.refreshGates(sys);
    }
  });

  AIAE.defineJob('requirements.revise', {
    agent: 'discovery', title: 'Revising the requirements',
    canStart: function (sys) { return readiness(sys).length === 0; },
    steps: function (sys, content) {
      var tg = reviseTargets(sys, content).ids;
      var list = tg.join(', ') || 'the requirements';
      return [
        { id: 'read', label: 'Reading your change request', ms: 900, detail: 'What should change and why' },
        { id: 'trace', label: 'Checking the sources behind ' + list, ms: 1300, detail: 'Documents and your answers' },
        { id: 'rewrite', label: 'Rewriting ' + list + ' and ' + (tg.length > 1 ? 'their acceptance checks' : 'its acceptance check'), ms: 1600, detail: 'Plain words a business owner can check' },
        { id: 'agree', label: 'Checking the other requirements still agree', ms: 1000, detail: 'No conflicts with consent or handoff rules' },
        { id: 'save', label: 'Saving the revised draft', ms: 700, detail: 'Version ' + ((sys.requirements && sys.requirements.version) || 1) + ' draft' }
      ];
    },
    onStep: function (sys, step, i) {
      if (i !== 0) return;
      sys.requirementsRevisionBasis = inputBasis(sys);
      var open = (sys.sessions || []).filter(function (s) { return s.stage === 'requirements' && !s.endedAt && /^Requirement changes/.test(s.title); })[0];
      if (!open) AIAE.lifecycle.startSession(sys, { title: 'Requirement changes', stage: 'requirements', view: 'review', messageCount: 1, artifactIds: ['art-requirements'] });
    },
    complete: function (sys, content) {
      var blocked = readiness(sys);
      if (sys.requirementsRevisionBasis && JSON.stringify(sys.requirementsRevisionBasis) !== JSON.stringify(inputBasis(sys))) blocked.push('Inputs changed while requirements were being revised. Retry from current inputs.');
      if (blocked.length) { sys.requirementsRevisionHold = { at:Date.now(), reasons:blocked }; return; }
      var r = ensure(sys, content);
      ensureVersion(sys);
      var res = reviseTargets(sys, content);
      var t = Date.now();
      var reqText = res.request && res.request.items && res.request.items[0] ? res.request.items[0] : {};
      res.ids.forEach(function (id) {
        var it = findItem(sys, id);
        if (!it) return;
        var rev = (content.revisions || {})[id] || null;
        if (!it.revisedFrom) it.revisedFrom = snapshot(it);
        if (rev) {
          if (rev.title) it.title = rev.title;
          if (rev.statement) it.statement = rev.statement;
          if (rev.acceptance) it.acceptance = rev.acceptance;
          it.revisionNote = rev.note || 'Revised from your request.';
        } else {
          var add = sentence(reqText.outcome || '');
          if (add) it.statement = String(it.statement).trim() + ' ' + add;
          it.revisionNote = add ? 'Added what you asked for.' : 'Clarified the wording.';
        }
        delete it._base_statement; delete it._base_acceptance;
        it.status = 'changed'; it.pendingReview = true; it.revisedBy = 'ai';
      });
      r.revision = { at: t, ids: res.ids.slice(), problem: reqText.problem || '', outcome: reqText.outcome || '' };
      var saved = saveVersion(sys, 'aiae', 'Revision from approved change request');
      sys.requirementsRevisionHold = null;
      sys.requirementsRevisionBasis = null;
      var open = (sys.sessions || []).filter(function (s) { return s.stage === 'requirements' && !s.endedAt && /^Requirement changes/.test(s.title); })[0];
      if (!open) open = AIAE.lifecycle.startSession(sys, { title: 'Requirement changes', stage: 'requirements', view: 'review', at: t - 6000, artifactIds: ['art-requirements'] });
      AIAE.lifecycle.updateSession(sys, open.id, { messageCount: 2 });
      AIAE.lifecycle.endSession(sys, open.id, 'Revised ' + res.ids.join(', ') + ' · Version ' + saved.number + ' draft', ['art-requirements']);
      artifact(sys, { status: 'draft', updatedAt: t });
      sync(sys);
    }
  });

  /* Runs once the requirements draft is ready (started from the Requirements page), so the cases are there while the draft is reviewed. */
  AIAE.defineJob('requirements.testdesign', {
    agent: 'test-design', title: 'Test design agent: test and UAT cases',
    canStart: function (sys) { return caseInputReady(sys) && !latestCaseVersion(sys); },
    signature: function (sys) { return JSON.stringify(caseBasis(sys)); },
    steps: function (sys) {
      var n = caseRequirements(sys).length;
      return [
        { id: 'read', label: 'Reading ' + n + ' requirements and their acceptance checks', ms: 900, agent: 'test-design' },
        { id: 'cases', label: 'Drafting seven required case types for every scenario', ms: 1300, agent: 'test-design' },
        { id: 'consent', label: 'Adding consent, permission and failure-recovery cases', ms: 1100, agent: 'test-design' },
        { id: 'link', label: 'Linking every case to its requirement', ms: 1000, agent: 'test-design' },
        { id: 'expected', label: 'Writing expected results for the QA Lead to review', ms: 1100, agent: 'test-design' }
      ];
    },
    onStep: function (sys, step, i) {
      if (i === 0) {
        writeCases(sys, { pendingBasis:caseBasis(sys) });
        if (!AIAE.lifecycle.artifact(sys, 'art-test-scenarios')) casesArtifact(sys, { status: 'drafting', at: Date.now() });
      }
    },
    complete: function (sys) {
      var c = slice(sys) && slice(sys).cases || {};
      if (!caseInputReady(sys) || latestCaseVersion(sys) || !c.pendingBasis || JSON.stringify(c.pendingBasis) !== JSON.stringify(caseBasis(sys))) {
        writeCases(sys, { current:false, hold:{ at:Date.now(), reason:'Requirements or source inputs changed while cases were drafted.' } }); return;
      }
      markDrafted(sys, Date.now());
      writeCases(sys, { pendingBasis:null, hold:null });
      casesArtifact(sys, { status: casesLocked(sys) ? 'approved' : 'draft', at: Date.now() });
      AIAE.model.refreshGates(sys);
    }
  });

  /* QA Lead's change request on 02a: revises the cases (never the requirements) and returns them for review. */
  AIAE.defineJob('requirements.casesrevise', {
    agent: 'test-design', title: 'Revising the test and UAT cases',
    canStart: function (sys) { return caseInputReady(sys) && !!latestCaseVersion(sys) && sys.gates && sys.gates.testCases && sys.gates.testCases.status === 'changes-requested'; },
    signature: function (sys) { return JSON.stringify({basis:caseBasis(sys), version:latestCaseVersion(sys) && latestCaseVersion(sys).number, gate:sys.gates.testCases.status}); },
    steps: function () {
      return [
        { id: 'read', label: 'Reading the QA Lead’s change request', ms: 900 },
        { id: 'cases', label: 'Updating the affected cases and expected results', ms: 1300 },
        { id: 'outcomes', label: 'Checking the outcomes still match the approved requirements', ms: 1000 },
        { id: 'save', label: 'Saving the revised cases for QA review', ms: 700 }
      ];
    },
    onStep: function (sys, step, i) { if (i === 0) writeCases(sys, { revisionBasis:caseBasis(sys), revisionVersion:latestCaseVersion(sys).number }); },
    complete: function (sys) {
      var t = Date.now();
      var c = slice(sys) && slice(sys).cases || {}, old = latestCaseVersion(sys);
      if (!caseInputReady(sys) || !old || !sys.gates || !sys.gates.testCases || sys.gates.testCases.status !== 'changes-requested' ||
        c.revisionVersion !== old.number || JSON.stringify(c.revisionBasis) !== JSON.stringify(caseBasis(sys))) {
        writeCases(sys, { hold:{ at:t, reason:'Requirements or source inputs changed while cases were revised.' } }); return;
      }
      var next = caseRecord(sys, old.groups, 'aiae', 'Change request recorded; case correction and human review required', old.basis);
      ensure(sys).cases.versions.push(next);
      writeCases(sys, { revisedAt:t, testsLocked:false, lockedAt:null, lockedBy:null, lockedVersion:null, uatSheet:null });
      casesArtifact(sys, { status: 'draft', updatedAt: t });
      AIAE.lifecycle.markRevised(sys, 'testCases', t);
    }
  });
})();
