/* AIAE Lead Nurturing — data/changes.js. Owner: package B7.
 * Changes started from AIAE suggestions (change.html): CHG-01 "Hand off consultation-page visitors at 70" for the Japan
 * hero (from REC-01), the technical REC-02 change, the Consultation Fast-Track change and the India changes (Hindi revival
 * messages for Senior & Dormant Revival). Version 1 keeps running while the next version is built and tested.
 * Content: 'changes' for 'jp-newsletter', 'jp-consult', 'in-common', 'in-senior-dormant' — list[] keyed by recId (arrays
 * replace on merge). defaultChange.title is read by model.js when change.scope creates CHG-01.
 * Registers checkpoint hooks change.scope / change.building / change.ready / change.released and the jobs change.accept,
 * change.approve, change.build, change.test, change.usercheck and change.release.
 * AIAE.changeKit holds the change helpers used by pages/change.js and pages/operations.js. Placeholders in text:
 * {deploymentOwner} {opsOwner} {businessOwner} {compliance} {uatTech} {uatBiz} {v} {base} {existing} {total} {newFrom}
 * {newTo} {leads} {env}. No DOM access here. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;

  /* ---------------------------------------------------------------- Japan hero */
  var JP_REC01 = {
    recId: 'REC-01', kind: 'business',
    title: 'Hand off consultation-page visitors at 70',
    summary: 'Here is the change in plain words. Today a lead goes to an advisor at priority 80, or when they ask for a consultation. In Version {v}, leads who visited the consultation page are also handed off once their priority score reaches 70.\n\nWhy: in 30 days, 41 leads scored 70–79 and visited the consultation page, and 22% of them later asked for a consultation themselves, versus 6% of others. It is a small sample, so I suggest a trial.\n\nVersion {base} keeps running while I build and test this. I have 3 quick questions.',
    questions: [
      {
        id: 'q1', text: 'Should the lower threshold apply to consultation-page visitors only, or to all leads?',
        why: 'The evidence is about visitors of the consultation page. Lowering it for everyone would hand off about three times more leads.',
        options: [
          { value: 'visitors', label: 'Consultation-page visitors only', recommended: true, note: 'Good. Everyone else still needs priority 80.' },
          { value: 'all', label: 'All leads', note: 'Noted. That would roughly triple handoffs, so I will show the advisor workload in the test results.' }
        ]
      },
      {
        id: 'q2', text: 'Keep the follow-up limit at 3 emails?',
        why: 'The limit is part of REQ-04. Changing it would need its own change and a Compliance check.',
        options: [
          { value: 'keep', label: 'Yes, keep 3', recommended: true, note: 'The follow-up limit stays at 3.' },
          { value: 'separate', label: 'Change it separately', note: 'I will note it as a separate suggestion. This change keeps the limit at 3.' }
        ]
      },
      {
        id: 'q3', text: 'Trial for 30 days, then compare with Version {base}?',
        why: 'A trial tells us whether the 22% holds on more leads before it becomes the normal rule.',
        options: [
          { value: 'trial', label: 'Yes, 30-day trial', recommended: true, note: 'I will compare Version {v} with Version {base} after 30 days and show it in monitoring.' },
          { value: 'keep-on', label: 'No trial, keep it on', note: 'Understood. Monitoring still compares both versions.' }
        ]
      }
    ],
    closing: 'Thanks. The scope is ready: REQ-06 changes, 3 new scenarios ({newFrom} to {newTo}) are added, and nothing else changes. Check "What changes" and approve the scope when you are happy.',
    diff: {
      reqId: 'REQ-06', reqTitle: 'Hand off ready leads to advisors',
      before: 'Leads at priority 80+, or who request a consultation, go to the Salesforce advisor queue with an 8-field summary.',
      after: 'Leads at priority 80+, leads who visited the consultation page and reach priority 70+, or who request a consultation, go to the Salesforce advisor queue with an 8-field summary.',
      afterBy: { q1: { all: 'Leads at priority 70+, or who request a consultation, go to the Salesforce advisor queue with an 8-field summary.' } }
    },
    flow: ['handoff'],
    flowNote: 'Only the advisor handoff step changes. Capture, consent, routing, nurture and the priority score work as before.',
    scenarios: [
      { text: 'Consultation-page visitor at priority 72 reaches the advisor queue within 5 minutes', type: 'happy' },
      { text: 'Lead at priority 72 who did not visit the consultation page stays in nurture', type: 'negative' },
      { text: 'Opted-out consultation-page visitor still gets no email', type: 'compliance' }
    ],
    unchanged: ['Consent check (REQ-02)', 'Quiet hours and the follow-up limit (REQ-04)', 'Priority score rules (REQ-05)'],
    approverRoles: ['businessOwner'],
    complianceNote: 'Compliance is not needed: consent and contact rules do not change.',
    build: { steps: [
      { id: 'scope', label: 'Reading the approved scope: REQ-06 updated', ms: 900 },
      { id: 'rule', label: 'Updating the handoff rule in the Salesforce handoff step', ms: 1400 },
      { id: 'signal', label: 'Adding the consultation-page condition to the priority rules', ms: 1200 },
      { id: 'scenarios', label: 'Writing scenarios {newFrom} to {newTo}', ms: 1000 },
      { id: 'sandbox', label: 'Building Version {v} in the test sandbox', ms: 1300 }
    ] },
    test: { steps: [
      { id: 'existing', label: 'Running the {existing} existing scenarios on {leads} sample leads', ms: 1500 },
      { id: 'new', label: 'Running the new scenarios {newFrom} to {newTo}', ms: 1100 },
      { id: 'compare', label: 'Comparing Version {v} with Version {base} on the same leads', ms: 1300 },
      { id: 'evidence', label: 'Saving evidence for Version {v}', ms: 800 }
    ] },
    comparison: [
      { label: 'Scenarios passed', v1: '{existing} of {existing}', v2: '{total} of {total}', tone: 'same' },
      { label: 'Leads handed to advisors ({leads} sample leads)', v1: '61', v2: '67', tone: 'better' },
      { label: 'Consultation-page visitors at 70–79 handed off', v1: '0', v2: '6', tone: 'better' },
      { label: 'Opt-in breaches', v1: '0', v2: '0', tone: 'same' },
      { label: 'Quiet-hour breaches', v1: '0', v2: '0', tone: 'same' },
      { label: 'Follow-up limit breaches', v1: '0', v2: '0', tone: 'same' }
    ],
    effect: '+6 advisor handoffs a month (estimate)',
    effectNote: 'Based on 30 days of sample traffic. Monitoring compares both versions during the trial.',
    userCheck: [
      { id: 'UC-1', text: 'Consultation-page visitor at 72 reaches an advisor', tester: 'uatBiz', expected: 'Appears in the Salesforce sandbox queue within 5 minutes with all 8 fields.' },
      { id: 'UC-2', text: 'Opted-out visitor still gets no email', tester: 'uatTech', expected: 'No email is queued, whatever the score.' }
    ],
    release: {
      notes: [
        'Consultation-page visitors are handed to an advisor at priority 70 instead of 80.',
        'Everyone else still needs priority 80, or a consultation request.',
        'Consent, quiet hours and the follow-up limit do not change.',
        '{total} of {total} scenarios passed on {leads} sample leads.'
      ],
      rollout: 'Japan POC environment (sample traffic)',
      approverRole: 'deploymentOwner',
      steps: [
        { id: 'send', label: 'Sent to {deploymentOwner} for release approval', ms: 1000 },
        { id: 'approve', label: '{deploymentOwner} approved the release', ms: 1500 },
        { id: 'switch', label: 'Switching the Japan POC environment to Version {v}', ms: 1300 },
        { id: 'check', label: 'Checking the first sample sends against the guardrails', ms: 1200 },
        { id: 'monitor', label: 'Monitoring Version {v}', ms: 800 }
      ],
      rollback: 'Roll back to Version {base} at any time, in one step. Records are kept.'
    }
  };
  var JP_REC02 = {
    recId: 'REC-02', kind: 'technical',
    title: 'Spread morning emails over 30 minutes',
    summary: 'Here is the change in plain words. Emails held overnight all go out at 08:00 JST when quiet hours end, and Adobe Campaign then reports delivery late (p95 11 min at 08:00–08:15). In Version {v}, held emails go out in batches between 08:00 and 08:30 JST.\n\nQuiet hours stay 21:00–08:00 JST. Version {base} keeps running while I build and test this. I have 3 quick questions.',
    questions: [
      { id: 'q1', text: 'Spread the morning emails over 30 minutes, or 15?', why: 'Thirty minutes brings the delay under 5 minutes in the sample; fifteen halves the batches.',
        options: [{ value: '30', label: '30 minutes (08:00–08:30 JST)', recommended: true, note: 'Six batches of 5 minutes.' }, { value: '15', label: '15 minutes (08:00–08:15 JST)', note: 'Noted. The sample suggests the delay would stay around 7 minutes.' }] },
      { id: 'q2', text: 'Keep the emails in their original order?', why: 'Oldest first keeps the journey timing closest to today.',
        options: [{ value: 'oldest', label: 'Yes, oldest first', recommended: true, note: 'Oldest first.' }, { value: 'priority', label: 'Highest priority first', note: 'Noted. Leads closest to handoff get their email first.' }] },
      { id: 'q3', text: 'Check the result for 7 days, then compare with Version {base}?', why: 'Seven mornings show whether the delay stays low.',
        options: [{ value: 'trial', label: 'Yes, check for 7 days', recommended: true, note: 'I will compare both versions after 7 days.' }, { value: 'keep-on', label: 'No, keep it on', note: 'Understood. Monitoring still shows the morning delay.' }] }
    ],
    closing: 'Thanks. The scope is ready: REQ-04 changes, 3 new scenarios ({newFrom} to {newTo}) are added, and nothing else changes. Check "What changes" before it is sent for approval.',
    diff: {
      reqId: 'REQ-04', reqTitle: 'Respect quiet hours and follow-up limits',
      before: 'No email 21:00–08:00 JST (proposed). At most 3 follow-ups, the first after 1 day. Skip the survey reminder if the survey is already complete.',
      after: 'No email 21:00–08:00 JST (proposed); emails held overnight go out in batches between 08:00 and 08:30 JST. At most 3 follow-ups, the first after 1 day. Skip the survey reminder if the survey is already complete.',
      afterBy: { q1: { '15': 'No email 21:00–08:00 JST (proposed); emails held overnight go out in batches between 08:00 and 08:15 JST. At most 3 follow-ups, the first after 1 day. Skip the survey reminder if the survey is already complete.' } }
    },
    flow: ['nurture'],
    flowNote: 'Only the email nurture step changes: when held emails are sent.',
    scenarios: [
      { text: 'Email held overnight goes out between 08:00 and 08:30 JST', type: 'compliance' },
      { text: 'No email goes out before 08:00 JST', type: 'compliance' },
      { text: 'p95 send delay at 08:00–08:30 JST stays under 5 minutes on {leads} sample leads', type: 'edge' }
    ],
    unchanged: ['Quiet hours 21:00–08:00 JST (REQ-04)', 'Consent check (REQ-02)', 'Advisor handoff (REQ-06)'],
    approverRoles: ['opsOwner'],
    complianceNote: 'Compliance is not needed: quiet hours stay 21:00–08:00 JST.',
    build: { steps: [
      { id: 'scope', label: 'Reading the approved scope: REQ-04 updated', ms: 900 },
      { id: 'batch', label: 'Changing the cadence scheduler to send in batches', ms: 1400 },
      { id: 'scenarios', label: 'Writing scenarios {newFrom} to {newTo}', ms: 1000 },
      { id: 'sandbox', label: 'Building Version {v} in the test sandbox', ms: 1300 }
    ] },
    test: { steps: [
      { id: 'existing', label: 'Running the {existing} existing scenarios on {leads} sample leads', ms: 1500 },
      { id: 'new', label: 'Running the new scenarios {newFrom} to {newTo}', ms: 1100 },
      { id: 'compare', label: 'Comparing Version {v} with Version {base} on the same leads', ms: 1300 },
      { id: 'evidence', label: 'Saving evidence for Version {v}', ms: 800 }
    ] },
    comparison: [
      { label: 'Scenarios passed', v1: '{existing} of {existing}', v2: '{total} of {total}', tone: 'same' },
      { label: 'p95 send delay at 08:00 JST (sample)', v1: '11 min', v2: '4.6 min', tone: 'better' },
      { label: 'Emails sent before 08:00 JST', v1: '0', v2: '0', tone: 'same' },
      { label: 'Quiet-hour breaches', v1: '0', v2: '0', tone: 'same' }
    ],
    effect: 'Morning p95 send delay under 5 min (estimate)',
    effectNote: 'Based on 30 mornings of sample traffic.',
    userCheck: [
      { id: 'UC-1', text: 'Email due at 23:00 JST goes out between 08:00 and 08:30 JST', tester: 'uatTech', expected: 'Sent in one of the morning batches.' },
      { id: 'UC-2', text: 'Nothing is sent before 08:00 JST', tester: 'uatBiz', expected: 'No send events before 08:00 JST.' }
    ],
    release: {
      notes: ['Emails held overnight go out in batches between 08:00 and 08:30 JST.', 'Quiet hours, consent and the follow-up limit do not change.', '{total} of {total} scenarios passed on {leads} sample leads.'],
      rollout: 'Japan POC environment (sample traffic)', approverRole: 'deploymentOwner',
      steps: [
        { id: 'send', label: 'Sent to {deploymentOwner} for release approval', ms: 1000 },
        { id: 'approve', label: '{deploymentOwner} approved the release', ms: 1500 },
        { id: 'switch', label: 'Switching the Japan POC environment to Version {v}', ms: 1300 },
        { id: 'monitor', label: 'Monitoring Version {v}', ms: 800 }
      ],
      rollback: 'Roll back to Version {base} at any time, in one step. Records are kept.'
    }
  };
  AIAE.defineContent('jp-newsletter', 'changes', {
    defaultChange: { title: 'Hand off consultation-page visitors at 70', recId: 'REC-01' },
    list: [JP_REC01, JP_REC02]
  });

  /* ---------------------------------------------------------------- Japan: Consultation Fast-Track */
  AIAE.defineContent('jp-consult', 'changes', {
    defaultChange: { title: 'Spread morning confirmation emails over 30 minutes', recId: 'REC-01' },
    list: [{
      recId: 'REC-01', kind: 'technical',
      title: 'Spread morning confirmation emails over 30 minutes',
      summary: 'Here is the change in plain words. Confirmations queued overnight all go out at 08:00 JST, and Adobe Campaign reports delivery late (p95 10.6 min at 08:00–08:15). In Version {v}, they go out in batches between 08:00 and 08:30 JST.\n\nVersion {base} keeps running while I build and test this. I have 3 quick questions.',
      questions: [
        { id: 'q1', text: 'Spread the confirmations over 30 minutes, or 15?', why: 'Thirty minutes keeps the delay under 5 minutes in the sample.',
          options: [{ value: '30', label: '30 minutes (08:00–08:30 JST)', recommended: true, note: 'Six batches of 5 minutes.' }, { value: '15', label: '15 minutes (08:00–08:15 JST)', note: 'Noted. The delay would stay around 7 minutes.' }] },
        { id: 'q2', text: 'Send face-to-face requests first?', why: 'Face-to-face requests usually need a call back sooner.',
          options: [{ value: 'f2f', label: 'Yes, face-to-face first', recommended: true, note: 'Face-to-face confirmations go in the first batch.' }, { value: 'oldest', label: 'No, oldest first', note: 'Oldest first.' }] },
        { id: 'q3', text: 'Check the result for 7 days, then compare with Version {base}?', why: 'Seven mornings show whether the delay stays low.',
          options: [{ value: 'trial', label: 'Yes, check for 7 days', recommended: true, note: 'I will compare both versions after 7 days.' }, { value: 'keep-on', label: 'No, keep it on', note: 'Understood.' }] }
      ],
      closing: 'Thanks. The scope is ready: one requirement changes and 3 new scenarios ({newFrom} to {newTo}) are added. Check "What changes" before it is sent for approval.',
      diff: {
        reqId: 'REQ-04', reqTitle: 'Respect quiet hours',
        before: 'No confirmation email 21:00–08:00 JST (proposed). Held confirmations go out at 08:00 JST.',
        after: 'No confirmation email 21:00–08:00 JST (proposed). Held confirmations go out in batches between 08:00 and 08:30 JST, face-to-face requests first.',
        afterBy: {}
      },
      flow: ['handoff'],
      flowNote: 'Only the timing of confirmation emails changes.',
      scenarios: [
        { text: 'Confirmation held overnight goes out between 08:00 and 08:30 JST', type: 'compliance' },
        { text: 'Face-to-face confirmations go out in the first batch', type: 'happy' },
        { text: 'No confirmation goes out before 08:00 JST', type: 'compliance' }
      ],
      unchanged: ['Quiet hours 21:00–08:00 JST', 'Consent check', 'Advisor handoff summary'],
      approverRoles: ['opsOwner'],
      complianceNote: 'Compliance is not needed: quiet hours stay 21:00–08:00 JST.',
      build: { steps: [
        { id: 'scope', label: 'Reading the approved scope', ms: 900 },
        { id: 'batch', label: 'Changing the confirmation schedule to send in batches', ms: 1400 },
        { id: 'scenarios', label: 'Writing scenarios {newFrom} to {newTo}', ms: 1000 },
        { id: 'sandbox', label: 'Building Version {v} in the test sandbox', ms: 1300 }
      ] },
      test: { steps: [
        { id: 'existing', label: 'Running the {existing} existing scenarios on {leads} sample leads', ms: 1500 },
        { id: 'new', label: 'Running the new scenarios {newFrom} to {newTo}', ms: 1100 },
        { id: 'compare', label: 'Comparing Version {v} with Version {base}', ms: 1300 }
      ] },
      comparison: [
        { label: 'Scenarios passed', v1: '{existing} of {existing}', v2: '{total} of {total}', tone: 'same' },
        { label: 'p95 send delay at 08:00 JST (sample)', v1: '10.6 min', v2: '4.4 min', tone: 'better' },
        { label: 'Confirmations sent before 08:00 JST', v1: '0', v2: '0', tone: 'same' }
      ],
      effect: 'Morning p95 send delay under 5 min (estimate)',
      effectNote: 'Based on 30 mornings of sample traffic.',
      userCheck: [
        { id: 'UC-1', text: 'Face-to-face request at 22:00 JST is confirmed in the first morning batch', tester: 'uatBiz', expected: 'Confirmation sent between 08:00 and 08:05 JST.' },
        { id: 'UC-2', text: 'Nothing is sent before 08:00 JST', tester: 'uatTech', expected: 'No send events before 08:00 JST.' }
      ],
      release: {
        notes: ['Confirmations held overnight go out in batches between 08:00 and 08:30 JST, face-to-face first.', 'Quiet hours and the consent check do not change.', '{total} of {total} scenarios passed on {leads} sample leads.'],
        rollout: 'Japan POC environment (sample traffic)', approverRole: 'deploymentOwner',
        steps: [
          { id: 'send', label: 'Sent to {deploymentOwner} for release approval', ms: 1000 },
          { id: 'approve', label: '{deploymentOwner} approved the release', ms: 1500 },
          { id: 'switch', label: 'Switching the Japan POC environment to Version {v}', ms: 1300 },
          { id: 'monitor', label: 'Monitoring Version {v}', ms: 800 }
        ],
        rollback: 'Roll back to Version {base} at any time, in one step. Records are kept.'
      }
    }]
  });

  /* ---------------------------------------------------------------- India base */
  AIAE.defineContent('in-common', 'changes', {
    defaultChange: { title: 'Send the survey reminder after 2 days instead of 3', recId: 'REC-01' },
    list: [{
      recId: 'REC-01', kind: 'business',
      title: 'Send the survey reminder after 2 days instead of 3',
      summary: 'Here is the change in plain words. Today leads who have not finished the survey get a reminder on day 3. In Version {v}, the reminder goes on day 2. The 3-follow-up limit and the contact window stay the same.\n\nVersion {base} keeps running while I build and test this. I have 3 quick questions.',
      questions: [
        { id: 'q1', text: 'Move the reminder to day 2 for every journey, or only Young professional?', why: 'The evidence covers both journeys, but most of it comes from Young professional leads.',
          options: [{ value: 'all', label: 'Every journey', recommended: true, note: 'Every journey gets the day-2 reminder.' }, { value: 'yp', label: 'Only Young professional', note: 'Noted. Life event leads keep the day-3 reminder.' }] },
        { id: 'q2', text: 'Keep the limit of 3 follow-ups?', why: 'The limit is part of REQ-04 and protects leads from too many messages.',
          options: [{ value: 'keep', label: 'Yes, keep 3', recommended: true, note: 'The limit stays at 3.' }, { value: 'separate', label: 'Change it separately', note: 'I will note it as a separate suggestion.' }] },
        { id: 'q3', text: 'Trial for 30 days, then compare with Version {base}?', why: 'A trial shows whether the improvement holds on more leads.',
          options: [{ value: 'trial', label: 'Yes, 30-day trial', recommended: true, note: 'I will compare both versions after 30 days.' }, { value: 'keep-on', label: 'No trial, keep it on', note: 'Understood.' }] }
      ],
      closing: 'Thanks. The scope is ready: REQ-04 changes and 3 new scenarios ({newFrom} to {newTo}) are added. Check "What changes" before it is sent for approval.',
      diff: {
        reqId: 'REQ-04', reqTitle: 'Contact window and at most 3 follow-ups',
        before: 'Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups. The survey reminder goes on day 3.',
        after: 'Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups. The survey reminder goes on day 2.',
        afterBy: { q1: { yp: 'Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups. The survey reminder goes on day 2 for Young professional leads and day 3 for others.' } }
      },
      flow: ['nurture'],
      flowNote: 'Only the timing of the survey reminder changes.',
      scenarios: [
        { text: 'Lead who has not finished the survey gets the reminder on day 2', type: 'happy' },
        { text: 'Lead who finished the survey gets no reminder', type: 'negative' },
        { text: 'The reminder never makes a 4th follow-up', type: 'compliance' }
      ],
      unchanged: ['Consent per channel and do-not-contact (REQ-02)', 'Contact window (REQ-04)', 'Handoff at priority 80 (REQ-05)'],
      approverRoles: ['businessOwner'],
      complianceNote: 'Compliance is not needed: consent and contact rules do not change.',
      build: { steps: [
        { id: 'scope', label: 'Reading the approved scope: REQ-04 updated', ms: 900 },
        { id: 'timing', label: 'Moving the survey reminder to day 2', ms: 1300 },
        { id: 'scenarios', label: 'Writing scenarios {newFrom} to {newTo}', ms: 1000 },
        { id: 'sandbox', label: 'Building Version {v} in the test sandbox', ms: 1300 }
      ] },
      test: { steps: [
        { id: 'existing', label: 'Running the {existing} existing scenarios on {leads} sample leads', ms: 1500 },
        { id: 'new', label: 'Running the new scenarios {newFrom} to {newTo}', ms: 1100 },
        { id: 'compare', label: 'Comparing Version {v} with Version {base}', ms: 1300 }
      ] },
      comparison: [
        { label: 'Scenarios passed', v1: '{existing} of {existing}', v2: '{total} of {total}', tone: 'same' },
        { label: 'Surveys finished (sample)', v1: '24%', v2: '31% (estimate)', tone: 'better' },
        { label: 'Leads with a 4th follow-up', v1: '0', v2: '0', tone: 'same' },
        { label: 'Contact-window breaches', v1: '0', v2: '0', tone: 'same' }
      ],
      effect: '+12 finished surveys a month (estimate)',
      effectNote: 'Based on 30 days of pilot traffic.',
      userCheck: [
        { id: 'UC-1', text: 'Lead who has not finished the survey gets the reminder on day 2', tester: 'uatBiz', expected: 'Reminder sent on day 2, inside the contact window.' },
        { id: 'UC-2', text: 'Lead on the do-not-contact list still gets nothing', tester: 'uatTech', expected: 'No message in any channel.' }
      ],
      release: {
        notes: ['The survey reminder goes on day 2 instead of day 3.', 'Consent, do-not-contact, the contact window and the follow-up limit do not change.', '{total} of {total} scenarios passed on {leads} sample leads.'],
        rollout: 'India pilot', approverRole: 'deploymentOwner',
        steps: [
          { id: 'send', label: 'Sent to {deploymentOwner} for release approval', ms: 1000 },
          { id: 'approve', label: '{deploymentOwner} approved the release', ms: 1500 },
          { id: 'switch', label: 'Switching the India pilot to Version {v}', ms: 1300 },
          { id: 'monitor', label: 'Monitoring Version {v}', ms: 800 }
        ],
        rollback: 'Roll back to Version {base} at any time, in one step. Records are kept.'
      }
    }]
  });

  /* ---------------------------------------------------------------- India: Senior & Dormant Revival (Hindi) */
  AIAE.defineContent('in-senior-dormant', 'changes', {
    defaultChange: { title: 'Send revival messages in Hindi to Hindi-preferring seniors', recId: 'REC-IN-01' },
    list: [{
      recId: 'REC-IN-01', kind: 'business',
      title: 'Send revival messages in Hindi to Hindi-preferring seniors',
      summary: 'Here is the change in plain words. Today every revival message goes out in English. In Version {v}, seniors whose preferred language is Hindi get the approved Hindi templates instead.\n\nWhy: in 30 days, 640 seniors who chose Hindi replied to 4.1% of English revival messages, versus 9.8% for seniors who chose English.\n\nVersion {base} keeps running while I build and test this. Because the outreach wording changes, Compliance approves too. I have 3 quick questions.',
      questions: [
        { id: 'q1', text: 'Use the Hindi templates in every channel, or email only first?', why: 'Hindi email templates are approved; the SMS and WhatsApp templates need Compliance to confirm the wording.',
          options: [{ value: 'all', label: 'Email, SMS and WhatsApp', recommended: true, note: 'All three channels, with templates approved by Compliance.' }, { value: 'email', label: 'Email only first', note: 'Noted. SMS and WhatsApp stay in English for now.' }] },
        { id: 'q2', text: 'What if a Hindi template is not approved yet for a message?', why: 'Holding a message delays the revival; English keeps it going.',
          options: [{ value: 'english', label: 'Fall back to English', recommended: true, note: 'The English template goes out instead, and monitoring counts these cases.' }, { value: 'hold', label: 'Hold the message', note: 'Noted. The message waits until the Hindi template is approved.' }] },
        { id: 'q3', text: 'Trial for 30 days, then compare with Version {base}?', why: 'A trial shows whether replies really rise.',
          options: [{ value: 'trial', label: 'Yes, 30-day trial', recommended: true, note: 'I will compare both versions after 30 days.' }, { value: 'keep-on', label: 'No trial, keep it on', note: 'Understood.' }] }
      ],
      closing: 'Thanks. The scope is ready: REQ-06 changes and 3 new scenarios ({newFrom} to {newTo}) are added. {businessOwner} and {compliance} approve the scope.',
      diff: {
        reqId: 'REQ-06', reqTitle: 'Messages in the lead’s preferred language (English or Hindi)',
        before: 'Messages in the lead’s preferred language (English or Hindi). Revival messages are sent in English only.',
        after: 'Messages, including revival messages, in the lead’s preferred language (English or Hindi), using templates approved by Compliance. If a Hindi template is not approved yet, the English one is sent.',
        afterBy: { q2: { hold: 'Messages, including revival messages, in the lead’s preferred language (English or Hindi), using templates approved by Compliance. If a Hindi template is not approved yet, the message is held.' } }
      },
      flow: ['segment'],
      flowNote: 'Only the language step changes. Consent and do-not-contact are rechecked as before.',
      scenarios: [
        { text: 'Hindi-preferring senior gets the Hindi revival message', type: 'happy' },
        { text: 'Lead without a language preference gets English', type: 'edge' },
        { text: 'Lead who opted out of WhatsApp gets no WhatsApp message in any language', type: 'compliance' }
      ],
      unchanged: ['Consent per channel and do-not-contact recheck (REQ-02)', 'Contact window and follow-up limit (REQ-04)', 'Handoff to sales (REQ-05)'],
      approverRoles: ['businessOwner', 'compliance'],
      complianceNote: 'Compliance is added automatically because the outreach wording changes.',
      build: { steps: [
        { id: 'scope', label: 'Reading the approved scope: REQ-06 updated', ms: 900 },
        { id: 'templates', label: 'Linking the approved Hindi revival templates', ms: 1300 },
        { id: 'language', label: 'Choosing the template by preferred language', ms: 1200 },
        { id: 'scenarios', label: 'Writing scenarios {newFrom} to {newTo}', ms: 1000 },
        { id: 'sandbox', label: 'Building Version {v} in the test sandbox', ms: 1300 }
      ] },
      test: { steps: [
        { id: 'existing', label: 'Running the {existing} existing scenarios on {leads} sample leads', ms: 1500 },
        { id: 'new', label: 'Running the new scenarios {newFrom} to {newTo}', ms: 1100 },
        { id: 'compare', label: 'Comparing Version {v} with Version {base} on the same leads', ms: 1300 },
        { id: 'evidence', label: 'Saving evidence for Version {v}', ms: 800 }
      ] },
      comparison: [
        { label: 'Scenarios passed', v1: '{existing} of {existing}', v2: '{total} of {total}', tone: 'same' },
        { label: 'Replies from Hindi-preferring seniors (sample)', v1: '4.1%', v2: '9.0% (estimate)', tone: 'better' },
        { label: 'Consent breaches', v1: '0', v2: '0', tone: 'same' },
        { label: 'Do-not-contact breaches', v1: '0', v2: '0', tone: 'same' },
        { label: 'Contact-window breaches', v1: '0', v2: '0', tone: 'same' }
      ],
      effect: '+40 replies a month (estimate)',
      effectNote: 'Based on 30 days of pilot traffic. Monitoring compares both versions during the trial.',
      userCheck: [
        { id: 'UC-1', text: 'Hindi-preferring senior receives the Hindi revival email', tester: 'uatBiz', expected: 'The approved Hindi template, inside the contact window.' },
        { id: 'UC-2', text: 'Lead on the do-not-contact list still gets nothing', tester: 'uatTech', expected: 'No message in any channel or language.' }
      ],
      release: {
        notes: ['Seniors who prefer Hindi get revival messages in Hindi, using templates approved by Compliance.', 'Everyone else still gets English.', 'Consent, do-not-contact, the contact window and the follow-up limit do not change.', '{total} of {total} scenarios passed on {leads} sample leads.'],
        rollout: 'India pilot', approverRole: 'deploymentOwner',
        steps: [
          { id: 'send', label: 'Sent to {deploymentOwner} for release approval', ms: 1000 },
          { id: 'approve', label: '{deploymentOwner} approved the release', ms: 1500 },
          { id: 'switch', label: 'Switching the India pilot to Version {v}', ms: 1300 },
          { id: 'check', label: 'Checking the first messages against the guardrails', ms: 1200 },
          { id: 'monitor', label: 'Monitoring Version {v}', ms: 800 }
        ],
        rollback: 'Roll back to Version {base} at any time, in one step. Records are kept.'
      }
    }]
  });

  /* ---------------------------------------------------------------- helpers */
  var OPEN = ['scoping', 'building', 'testing', 'user-check', 'ready'];
  var ROLES = ['deploymentOwner', 'opsOwner', 'businessOwner', 'compliance', 'uatTech', 'uatBiz', 'dataOwner'];
  function firstId(v) { return Array.isArray(v) ? v[0] : v; }
  function personName(id) { var p = id ? AIAE.person(id) : null; return p ? p.name : 'the approver'; }
  function pad2(n) { return n < 10 ? '0' + n : String(n); }
  function content(sys) { return AIAE.content(sys, 'changes'); }
  function defFor(sys, recId) {
    if (sys && sys.manualChangeDefs && sys.manualChangeDefs[recId]) return sys.manualChangeDefs[recId];
    var c = content(sys);
    var list = c.list || [];
    return list.filter(function (d) { return d.recId === recId; })[0] || null;
  }
  function changes(sys) { return (sys && sys.changes) || []; }
  function byId(sys, id) { return changes(sys).filter(function (c) { return c.id === id; })[0] || null; }
  function openChange(sys) { var l = changes(sys).filter(function (c) { return OPEN.indexOf(c.status) !== -1; }); return l[l.length - 1] || null; }
  function latest(sys) { var l = changes(sys); return l[l.length - 1] || null; }
  function withStatus(sys, list) { var l = changes(sys).filter(function (c) { return list.indexOf(c.status) !== -1; }); return l[l.length - 1] || null; }
  function scenarioInfo(sys) {
    var existing = (sys && sys.metrics && sys.metrics.scenarios) || 24;
    return { existing: existing, total: existing + 3, ids: [1, 2, 3].map(function (k) { return 'SC-' + pad2(existing + k); }) };
  }
  function fill(sys, chg, text) {
    if (!text) return '';
    var out = String(text);
    var g = sys && sys.golive ? sys.golive : {};
    ROLES.forEach(function (r) {
      var id = r === 'opsOwner' && g.opsOwner ? g.opsOwner : firstId(sys && sys.approvers ? sys.approvers[r] : null);
      out = out.split('{' + r + '}').join(personName(id));
    });
    var si = scenarioInfo(sys);
    var live = (sys && sys.revision && (sys.revision.live || sys.revision.working)) || 1;
    var base = chg ? chg.baseVersion : live;
    var v = chg ? chg.workingVersion : live + 1;
    var env = sys && sys.market === 'IN' ? 'India pilot' : 'Japan POC environment';
    return out.split('{v}').join(String(v)).split('{base}').join(String(base))
      .split('{existing}').join(String(si.existing)).split('{total}').join(String(si.total))
      .split('{newFrom}').join(si.ids[0]).split('{newTo}').join(si.ids[2])
      .split('{leads}').join(String((sys && sys.metrics && sys.metrics.sampleLeads) || 500))
      .split('{env}').join(env);
  }
  function approverIds(sys, roles) {
    var out = [];
    (roles || []).forEach(function (r) { var id = firstId(sys.approvers && sys.approvers[r]); if (id && out.indexOf(id) === -1) out.push(id); });
    return out;
  }
  function names(ids) {
    var n = ids.map(personName);
    return n.length > 1 ? n.slice(0, -1).join(', ') + ' and ' + n[n.length - 1] : (n[0] || 'the approver');
  }
  function isDemo(id) { return !!(AIAE.model && AIAE.model.isDemoUser && AIAE.model.isDemoUser(id)); }
  function canDecide(sys, roles) {
    var ids = approverIds(sys, roles);
    return ids.length > 0 && ids.every(function (id) { return isDemo(id); });
  }
  function answerFor(d, chg, qid) { return chg && chg.answers ? chg.answers[qid] : null; }
  function afterText(d, chg) {
    var after = d.diff.after;
    Object.keys(d.diff.afterBy || {}).forEach(function (q) {
      var a = answerFor(d, chg, q);
      if (a && d.diff.afterBy[q][a]) after = d.diff.afterBy[q][a];
    });
    return after;
  }
  function answeredCount(d, chg) { return (d.questions || []).filter(function (q) { return chg && chg.answers && chg.answers[q.id]; }).length; }
  /* Change progress: Scope 25 · Build & test 35 · User check 25 · Release 15 */
  function progress(sys, chg) {
    var d = chg ? defFor(sys, chg.recId) : null;
    var out = { scope: 0, buildTest: 0, userCheck: 0, release: 0 };
    if (!chg || !d) return { parts: out, pct: 0 };
    var qn = (d.questions || []).length || 1;
    var scopeOk = chg.gates && chg.gates.scope && chg.gates.scope.status === 'approved';
    out.scope = scopeOk ? 25 : Math.round(answeredCount(d, chg) / qn * 20);
    var done = ['user-check', 'ready', 'released', 'rolled-back'].indexOf(chg.status) !== -1 || !!chg.results;
    if (done) out.buildTest = 35;
    else if (scopeOk) {
      var jb = sys.jobs && sys.jobs['change.build'], jt = sys.jobs && sys.jobs['change.test'];
      var b = chg.status === 'testing' ? 1 : (jb && jb.status === 'running' ? (jb.progress || 0) / 100 : 0);
      var t = chg.status === 'testing' && jt && jt.status === 'running' ? (jt.progress || 0) / 100 : 0;
      out.buildTest = Math.round(b * 20 + t * 15);
    }
    if (['ready', 'released', 'rolled-back'].indexOf(chg.status) !== -1) out.userCheck = 25;
    else if (chg.status === 'user-check') {
      var uc = d.userCheck || [];
      var passed = uc.filter(function (u) { return chg.userCheck && chg.userCheck[u.id] === 'passed'; }).length;
      out.userCheck = Math.round(passed / Math.max(1, uc.length) * 20);
    }
    if (chg.status === 'released' || chg.status === 'rolled-back') out.release = 15;
    return { parts: out, pct: out.scope + out.buildTest + out.userCheck + out.release };
  }
  function viewFor(chg) {
    if (!chg) return 'scope';
    return ({ scoping: 'scope', building: 'build-test', testing: 'build-test', 'user-check': 'user-check', ready: 'release', released: 'release', 'rolled-back': 'release' })[chg.status] || 'scope';
  }
  function newGate(k) { return { key: k, status: 'locked', version: 1, approvedBy: null, role: null, approvedAt: null, comment: '', signoffs: {}, history: [] }; }
  function audit(sys, t, actorId, action, detail) {
    if (AIAE.model && AIAE.model.audit) AIAE.model.audit(sys, t, { type: actorId ? 'human' : 'agent', id: actorId || 'aiae' }, action, null, detail);
  }
  function setRec(sys, recId, patch) {
    if (!sys.monitor) return;
    sys.monitor.suggestions = sys.monitor.suggestions || [];
    var r = sys.monitor.suggestions.filter(function (s) { return s.id === recId; })[0];
    if (!r) { r = { id: recId, status: 'pending', decidedAt: null, decidedBy: null, reason: '', changeId: null }; sys.monitor.suggestions.push(r); }
    Object.keys(patch).forEach(function (k) { r[k] = patch[k]; });
  }
  function relHref(sys, chg, view) { return 'change.html?sys=' + encodeURIComponent(sys.id) + '&change=' + encodeURIComponent(chg.id) + '&view=' + view; }
  function sessionId(chg) { return 'ses-' + String(chg.id).toLowerCase() + '-scope'; }
  /* Fills in what the model's change.scope does not know (which suggestion, questions, session, artifact). Idempotent. */
  function initChange(sys, chg, recId, t) {
    var d = defFor(sys, recId) || (content(sys).list || [])[0];
    if (!d) return;
    chg.recId = d.recId;
    chg.origin = { type: 'suggestion', recId: d.recId };
    chg.title = d.title;
    chg.approverRoles = (d.approverRoles || ['businessOwner']).slice();
    chg.answers = chg.answers || {};
    chg.answerAt = chg.answerAt || {};
    chg.thread = chg.thread || [];
    chg.userCheck = chg.userCheck || {};
    chg.results = chg.results || null;
    if (!chg.gates) chg.gates = { scope: newGate('scope'), release: newGate('release') };
    if (chg.gates.scope.status === 'locked') chg.gates.scope.status = 'not-ready';
    if (AIAE.lifecycle) {
      AIAE.lifecycle.startSession(sys, { id: sessionId(chg), title: 'Change scope · ' + chg.id, stage: 'monitor', view: null, at: t, messageCount: 1 });
      AIAE.lifecycle.upsertArtifact(sys, { id: 'art-' + String(chg.id).toLowerCase() + '-scope', kind: 'change-scope', title: 'Change scope · ' + chg.id, stage: 'monitor', version: chg.workingVersion, status: 'drafting', href: relHref(sys, chg, 'scope'), builtFrom: ['art-release-record'], at: t });
    }
    setRec(sys, d.recId, { status: 'in-change', changeId: chg.id, decidedAt: t });
    if (sys.monitor) { sys.monitor.startingRec = null; sys.monitor.acceptingRec = null; sys.monitor.banner = null; }
  }
  /* Starts a change from a suggestion (inside a commit). CHG-01 goes through the model's change.scope checkpoint. */
  function startChange(sys, recId, t, by) {
    var open = openChange(sys);
    if (open) return open;
    t = t || Date.now();
    if (sys.monitor) sys.monitor.startingRec = recId;
    var chg;
    if (!byId(sys, 'CHG-01') && AIAE.model && AIAE.model.applyCheckpoint) {
      AIAE.model.applyCheckpoint(sys, 'change.scope', t);
      chg = byId(sys, 'CHG-01');
    } else {
      var live = sys.revision.live || sys.revision.working;
      var maxV = live;
      changes(sys).forEach(function (c) { if (c.workingVersion > maxV) maxV = c.workingVersion; });
      chg = { id: 'CHG-' + pad2(changes(sys).length + 1), title: (defFor(sys, recId) || {}).title || 'Change', origin: { type: 'suggestion', recId: recId },
        baseVersion: live, workingVersion: maxV + 1, status: 'scoping', createdAt: t, updatedAt: t, gates: { scope: newGate('scope'), release: newGate('release') } };
      chg.gates.scope.status = 'not-ready';
      sys.changes = changes(sys).concat([chg]);
      sys.revision.working = chg.workingVersion;
      audit(sys, t, by || firstId(sys.approvers && sys.approvers.businessOwner), 'started change', 'Started change ' + chg.id + ' (Version ' + chg.workingVersion + '). Version ' + chg.baseVersion + ' keeps running.');
      initChange(sys, chg, recId, t);
    }
    if (chg && by && !isDemo(by)) chg.startedBy = by;
    return chg;
  }
  function manualDef(sys, recId, summary) {
    var title = String(summary || 'Update this system').trim();
    var lower = title.charAt(0).toLowerCase() + title.slice(1);
    return {
      recId: recId, kind: 'manual', title: title,
      summary: 'Here is the change in plain words. You asked AIAE to update this existing system: ' + lower + '. Version {base} keeps running while I scope, build and test Version {v}.',
      questions: [
        { id: 'q1', text: 'Should this update apply to the running version after testing?', why: 'The current version keeps running until release approval.', options: [{ value: 'yes', label: 'Yes, prepare Version {v}', recommended: true, note: 'I will prepare the next version and keep Version {base} live.' }, { value: 'draft', label: 'Scope it as a draft first', note: 'I will keep it in scope until you approve build.' }] },
        { id: 'q2', text: 'Keep existing consent, contact-window and follow-up guardrails unchanged?', why: 'Changing safety rules usually needs a separate compliance review.', options: [{ value: 'keep', label: 'Yes, keep guardrails', recommended: true, note: 'Existing guardrails stay unchanged.' }, { value: 'review', label: 'Review guardrails too', note: 'I will add a compliance check to the scope.' }] },
        { id: 'q3', text: 'Compare Version {v} with Version {base} in monitoring after release?', why: 'Monitoring should show whether the update helped.', options: [{ value: 'compare', label: 'Yes, compare versions', recommended: true, note: 'Monitoring will compare both versions after release.' }, { value: 'standard', label: 'Standard monitoring only', note: 'The normal monitoring views stay on.' }] }
      ],
      closing: 'Thanks. The scope is ready. Check "What changes" and approve the scope when you are happy.',
      diff: { reqId: 'REQ-UPD', reqTitle: 'Requested system update', before: 'The running system keeps the current approved behavior and monitoring guardrails.', after: 'AIAE prepares this update for the next version: ' + title + '. Existing safety guardrails stay unchanged unless you choose to review them.' },
      flow: ['nurture', 'handoff'],
      flowNote: 'AIAE updates only the affected parts of the current system. The running version stays live until release.',
      scenarios: [
        { text: 'Requested update works on sample leads', type: 'happy' },
        { text: 'Existing guardrails still block unsafe contact', type: 'compliance' },
        { text: 'Monitoring compares Version {v} with Version {base}', type: 'edge' }
      ],
      unchanged: ['Current live version until release approval', 'Audit trail and approval records', 'Monitoring guardrails'],
      approverRoles: ['businessOwner'],
      complianceNote: 'Compliance is added only if the update changes message wording, consent or contact rules.',
      build: { steps: [
        { id: 'scope', label: 'Reading the requested update', ms: 900 },
        { id: 'change', label: 'Updating the affected workflow, rule or message', ms: 1400 },
        { id: 'scenarios', label: 'Writing scenarios {newFrom} to {newTo}', ms: 1000 },
        { id: 'sandbox', label: 'Building Version {v} in the test sandbox', ms: 1300 }
      ] },
      test: { steps: [
        { id: 'existing', label: 'Running the {existing} existing scenarios on {leads} sample leads', ms: 1500 },
        { id: 'new', label: 'Running the new scenarios {newFrom} to {newTo}', ms: 1100 },
        { id: 'compare', label: 'Comparing Version {v} with Version {base} on the same leads', ms: 1300 },
        { id: 'evidence', label: 'Saving evidence for Version {v}', ms: 800 }
      ] },
      comparison: [
        { label: 'Scenarios passed', v1: '{existing} of {existing}', v2: '{total} of {total}', tone: 'same' },
        { label: 'Requested update', v1: 'Not available', v2: 'Available in Version {v}', tone: 'better' },
        { label: 'Guardrail breaches', v1: '0', v2: '0', tone: 'same' }
      ],
      effect: 'Update ready for approval and monitored after release',
      effectNote: 'AIAE uses sample leads first. Production behavior changes only after release approval.',
      userCheck: [
        { id: 'UC-1', text: 'Requested update is visible in the test app', tester: 'uatBiz', expected: 'Business owner confirms the requested behavior.' },
        { id: 'UC-2', text: 'Guardrails still pass', tester: 'uatTech', expected: 'Consent, contact-window and follow-up checks remain green.' }
      ],
      release: { notes: ['Requested update: ' + title + '.', 'Existing guardrails stay unchanged unless separately approved.', '{total} of {total} scenarios passed on {leads} sample leads.'], rollout: (sys.market === 'IN' ? 'India pilot environment' : 'Japan POC environment'), approverRole: 'deploymentOwner', steps: [
        { id: 'send', label: 'Sent to {deploymentOwner} for release approval', ms: 1000 },
        { id: 'approve', label: '{deploymentOwner} approved the release', ms: 1500 },
        { id: 'switch', label: 'Switching the environment to Version {v}', ms: 1300 },
        { id: 'monitor', label: 'Monitoring Version {v}', ms: 800 }
      ], rollback: 'Roll back to Version {base} at any time. Records are kept.' }
    };
  }
  function startManualChange(sys, summary, t, by) {
    var open = openChange(sys);
    if (open) return open;
    t = t || Date.now();
    var recId = 'MAN-' + pad2((sys.manualChangeSeq || 0) + 1);
    sys.manualChangeSeq = (sys.manualChangeSeq || 0) + 1;
    sys.manualChangeDefs = sys.manualChangeDefs || {};
    sys.manualChangeDefs[recId] = manualDef(sys, recId, summary);
    if (sys.monitor) sys.monitor.startingRec = recId;
    var live = sys.revision.live || sys.revision.working;
    var maxV = live;
    changes(sys).forEach(function (c) { if (c.workingVersion > maxV) maxV = c.workingVersion; });
    var chg = { id: 'CHG-' + pad2(changes(sys).length + 1), title: sys.manualChangeDefs[recId].title, origin: { type: 'manual', recId: recId }, baseVersion: live, workingVersion: maxV + 1, status: 'scoping', createdAt: t, updatedAt: t, gates: { scope: newGate('scope'), release: newGate('release') } };
    chg.gates.scope.status = 'not-ready';
    sys.changes = changes(sys).concat([chg]);
    sys.revision.working = chg.workingVersion;
    audit(sys, t, by || firstId(sys.approvers && sys.approvers.businessOwner), 'started change', 'Started change ' + chg.id + ' from Monitoring. Version ' + chg.baseVersion + ' keeps running.');
    initChange(sys, chg, recId, t);
    if (chg && by && !isDemo(by)) chg.startedBy = by;
    return chg;
  }
  function answerAll(sys, chg, d, t) {
    (d.questions || []).forEach(function (q, i) {
      if (chg.answers[q.id]) return;
      var rec = (q.options || []).filter(function (o) { return o.recommended; })[0] || (q.options || [])[0];
      chg.answers[q.id] = rec ? rec.value : 'yes';
      chg.answerAt[q.id] = t - (3 - i) * 4 * 60e3;
    });
  }
  function approveScope(sys, chg, t, byIds) {
    var d = defFor(sys, chg.recId) || {};
    var roles = chg.approverRoles || d.approverRoles || ['businessOwner'];
    var g = chg.gates.scope;
    g.signoffs = g.signoffs || {};
    roles.forEach(function (r, n) { var id = firstId(sys.approvers[r]); g.signoffs[r] = { by: id, at: t - (roles.length - 1 - n) * 60e3, comment: '' }; });
    var last = firstId(sys.approvers[roles[roles.length - 1]]);
    g.status = 'approved'; g.approvedBy = (byIds && byIds[0]) || last; g.role = roles[0]; g.approvedAt = t; g.version = chg.workingVersion;
    g.history = g.history || [];
    g.history.push({ status: 'approved', by: g.approvedBy, role: roles[0], at: t, version: chg.workingVersion });
    chg.status = 'building';
    chg.updatedAt = t;
    chg.approvalPending = false;
    if (AIAE.lifecycle) {
      AIAE.lifecycle.endSession(sys, sessionId(chg), 'Scope approved: ' + d.diff.reqId + ' updated · 3 new scenarios', ['art-' + String(chg.id).toLowerCase() + '-scope']);
      AIAE.lifecycle.upsertArtifact(sys, { id: 'art-' + String(chg.id).toLowerCase() + '-scope', status: 'approved', approvedBy: g.approvedBy, approvedAt: t, at: t });
    }
    audit(sys, t, g.approvedBy, 'approved scope', 'Scope of ' + chg.id + ' approved by ' + names(approverIds(sys, roles)) + ' (Version ' + chg.workingVersion + ').');
  }
  function recordResults(sys, chg, t) {
    var si = scenarioInfo(sys);
    chg.results = { passed: si.total, total: si.total, existing: si.existing, added: 3, at: t };
    if (AIAE.lifecycle) AIAE.lifecycle.upsertArtifact(sys, { id: 'art-evidence-report-v' + chg.workingVersion, kind: 'evidence-report', title: 'Evidence report · Version ' + chg.workingVersion, stage: 'monitor', version: chg.workingVersion, status: 'draft', href: relHref(sys, chg, 'build-test'), builtFrom: ['art-' + String(chg.id).toLowerCase() + '-scope'], at: t });
  }
  function releaseChange(sys, chg, t) {
    var by = firstId(sys.approvers && sys.approvers.deploymentOwner);
    var g = chg.gates.release;
    if (g.status !== 'approved') {
      g.status = 'approved'; g.approvedBy = by; g.role = 'deploymentOwner'; g.approvedAt = t; g.version = chg.workingVersion;
      g.history = g.history || [];
      g.history.push({ status: 'approved', by: by, role: 'deploymentOwner', at: t, version: chg.workingVersion });
    }
    chg.status = 'released';
    chg.releasedAt = chg.releasedAt || t;
    chg.updatedAt = t;
    sys.revision.live = chg.workingVersion;
    sys.revision.working = chg.workingVersion;
    setRec(sys, chg.recId, { status: 'released' });
    if (sys.monitor) sys.monitor.banner = { kind: 'released', changeId: chg.id, version: chg.workingVersion, base: chg.baseVersion, at: t };
    if (AIAE.lifecycle) {
      AIAE.lifecycle.upsertArtifact(sys, { id: 'art-evidence-report-v' + chg.workingVersion, status: 'approved', approvedBy: by, approvedAt: t, at: t });
      AIAE.lifecycle.upsertArtifact(sys, { id: 'art-release-record-v' + chg.workingVersion, kind: 'release-record', title: 'Release record · Version ' + chg.workingVersion, stage: 'monitor', version: chg.workingVersion, status: 'approved', approvedBy: by, approvedAt: t, href: relHref(sys, chg, 'release'), builtFrom: ['art-evidence-report-v' + chg.workingVersion], at: t });
    }
  }
  function rollback(sys, chg, t, by) {
    chg.status = 'rolled-back';
    chg.rolledBackAt = t;
    chg.updatedAt = t;
    sys.revision.live = chg.baseVersion;
    sys.revision.working = chg.baseVersion;
    setRec(sys, chg.recId, { status: 'pending', changeId: null });
    if (sys.monitor) sys.monitor.banner = { kind: 'rolled-back', changeId: chg.id, version: chg.baseVersion, from: chg.workingVersion, at: t };
    audit(sys, t, by, 'rolled back', 'Rolled back from Version ' + chg.workingVersion + ' to Version ' + chg.baseVersion + '. Records are kept.');
  }
  function live(sys) { return !!(AIAE.store && AIAE.store.sys && AIAE.store.sys(sys.id) === sys); }
  function later(sysId, fn) { setTimeout(function () { var s = AIAE.store.sys(sysId); if (s) fn(s); }, 0); }

  AIAE.changeKit = {
    OPEN: OPEN, defFor: defFor, byId: byId, openChange: openChange, latest: latest, scenarioInfo: scenarioInfo, fill: fill,
    approverIds: approverIds, names: names, canDecide: canDecide, afterText: afterText, answeredCount: answeredCount,
    progress: progress, viewFor: viewFor, startChange: startChange, startManualChange: startManualChange, approveScope: approveScope, rollback: rollback,
    personName: personName, firstId: firstId, sessionId: sessionId, setRec: setRec
  };

  /* ---------------------------------------------------------------- checkpoint hooks (idempotent) */
  AIAE.onCheckpoint('change.scope', function (sys, c, market, t) {
    var chg = byId(sys, 'CHG-01');
    if (!chg) return;
    var recId = (sys.monitor && sys.monitor.startingRec) || chg.recId || (c.defaultChange && c.defaultChange.recId) || 'REC-01';
    initChange(sys, chg, recId, t);
  });
  AIAE.onCheckpoint('change.building', function (sys, c, market, t) {
    var chg = byId(sys, 'CHG-01');
    if (!chg) return;
    var d = defFor(sys, chg.recId);
    if (!d) return;
    answerAll(sys, chg, d, t);
    if (!chg.scopeApprovedAt) {
      approveScope(sys, chg, t, null);
      chg.scopeApprovedAt = t;
    }
    chg.status = 'building';
  });
  AIAE.onCheckpoint('change.ready', function (sys, c, market, t) {
    var chg = byId(sys, 'CHG-01');
    if (!chg) return;
    var d = defFor(sys, chg.recId);
    if (!d) return;
    answerAll(sys, chg, d, t);
    if (!chg.results) recordResults(sys, chg, t - 30 * 60e3);
    (d.userCheck || []).forEach(function (u) { chg.userCheck[u.id] = 'passed'; });
    chg.signedOffAt = chg.signedOffAt || t - 5 * 60e3;
    chg.signedOffBy = chg.signedOffBy || firstId(sys.approvers.businessOwner);
    chg.status = 'ready';
    if (chg.gates.release.status !== 'approved') chg.gates.release.status = 'ready';
  });
  AIAE.onCheckpoint('change.released', function (sys, c, market, t) {
    var chg = byId(sys, 'CHG-01');
    if (!chg) return;
    releaseChange(sys, chg, t);
  });

  /* ---------------------------------------------------------------- jobs */
  function jobSteps(sys, chg, list, agent) {
    return (list || []).map(function (s) { return { id: s.id, label: fill(sys, chg, s.label), ms: s.ms || 1200, agent: agent }; });
  }
  AIAE.defineJob('change.accept', {
    agent: 'Approvals', title: 'Decision on the suggestion',
    steps: function (sys) {
      var recId = sys.monitor && sys.monitor.acceptingRec;
      var d = defFor(sys, recId) || {};
      var ids = approverIds(sys, d.approverRoles || ['businessOwner']);
      return [
        { id: 'send', label: 'Sent to ' + names(ids), ms: 900, agent: 'Approvals' },
        { id: 'review', label: personName(ids[0]) + ' is reviewing the suggestion', ms: 1800, agent: 'Approvals' },
        { id: 'record', label: 'Recording the decision and starting the change', ms: 800, agent: 'Approvals' }
      ];
    },
    complete: function (sys) {
      var recId = sys.monitor && sys.monitor.acceptingRec;
      if (!recId) return;
      var d = defFor(sys, recId) || {};
      var by = approverIds(sys, d.approverRoles || ['businessOwner'])[0];
      setRec(sys, recId, { status: 'accepted', decidedBy: by, decidedAt: Date.now() });
      if (live(sys)) later(sys.id, function () {
        AIAE.store.commit('Start change', function (st) { var s = st.systems[sys.id]; if (s) startChange(s, recId, Date.now(), by); });
      });
    }
  });
  AIAE.defineJob('change.approve', {
    agent: 'Approvals', title: 'Scope approval',
    steps: function (sys) {
      var chg = withStatus(sys, ['scoping']);
      var ids = approverIds(sys, (chg && chg.approverRoles) || ['businessOwner']);
      return [
        { id: 'send', label: 'Sent to ' + names(ids), ms: 900, agent: 'Approvals' },
        { id: 'review', label: names(ids) + (ids.length > 1 ? ' are' : ' is') + ' checking the scope', ms: 1900, agent: 'Approvals' },
        { id: 'record', label: 'Recording the decision', ms: 800, agent: 'Approvals' }
      ];
    },
    complete: function (sys) {
      var chg = withStatus(sys, ['scoping']);
      if (!chg || !chg.approvalPending) return;
      approveScope(sys, chg, Date.now(), null);
      if (live(sys)) later(sys.id, function () { AIAE.jobs.start(sys.id, 'change.build'); });
    }
  });
  AIAE.defineJob('change.build', {
    agent: 'Coding', title: 'Building the next version',
    steps: function (sys) {
      var chg = withStatus(sys, ['building', 'scoping']) || latest(sys);
      var d = chg ? defFor(sys, chg.recId) : null;
      return jobSteps(sys, chg, d && d.build ? d.build.steps : [{ id: 'build', label: 'Building the next version', ms: 1500 }], 'Coding');
    },
    complete: function (sys) {
      var chg = withStatus(sys, ['building']);
      if (!chg) return;
      chg.status = 'testing';
      chg.builtAt = Date.now();
      chg.updatedAt = chg.builtAt;
      if (live(sys)) later(sys.id, function (s) { var c2 = withStatus(s, ['testing']); if (c2 && !(s.jobs && s.jobs['change.test'] && s.jobs['change.test'].status === 'running')) AIAE.jobs.start(sys.id, 'change.test'); });
    }
  });
  AIAE.defineJob('change.test', {
    agent: 'Testing & Evidence', title: 'Testing the next version',
    steps: function (sys) {
      var chg = withStatus(sys, ['testing', 'building']) || latest(sys);
      var d = chg ? defFor(sys, chg.recId) : null;
      return jobSteps(sys, chg, d && d.test ? d.test.steps : [{ id: 'test', label: 'Running every scenario', ms: 1500 }], 'Testing & Evidence');
    },
    complete: function (sys) {
      var chg = withStatus(sys, ['testing', 'building']);
      if (!chg) return;
      var t = Date.now();
      recordResults(sys, chg, t);
      chg.status = 'user-check';
      chg.updatedAt = t;
      var d = defFor(sys, chg.recId) || {};
      (d.userCheck || []).forEach(function (u) { if (!chg.userCheck[u.id]) chg.userCheck[u.id] = 'todo'; });
    }
  });
  AIAE.defineJob('change.usercheck', {
    agent: 'Approvals', title: 'Quick user check',
    steps: function (sys) {
      var chg = withStatus(sys, ['user-check']) || latest(sys);
      var d = chg ? defFor(sys, chg.recId) : null;
      var uc = (d && d.userCheck) || [];
      var testers = approverIds(sys, uc.map(function (u) { return u.tester; }));
      var out = [{ id: 'send', label: 'Sent to ' + names(testers), ms: 900, agent: 'Approvals' }];
      uc.forEach(function (u) { out.push({ id: u.id, label: personName(firstId(sys.approvers[u.tester])) + ' is trying: ' + u.text, ms: 1600, agent: 'Approvals' }); });
      out.push({ id: 'record', label: 'Recording the results', ms: 700, agent: 'Approvals' });
      return out;
    },
    onStep: function (sys, step) {
      var chg = withStatus(sys, ['user-check']);
      if (chg && /^UC-/.test(step.id)) chg.userCheck[step.id] = 'passed';
    },
    complete: function (sys) {
      var chg = withStatus(sys, ['user-check']);
      if (!chg) return;
      var d = defFor(sys, chg.recId) || {};
      (d.userCheck || []).forEach(function (u) { chg.userCheck[u.id] = 'passed'; });
      chg.checkedAt = Date.now();
    }
  });
  AIAE.defineJob('change.release', {
    agent: 'Release', title: 'Releasing the next version',
    steps: function (sys) {
      var chg = withStatus(sys, ['ready']) || latest(sys);
      var d = chg ? defFor(sys, chg.recId) : null;
      return jobSteps(sys, chg, d && d.release ? d.release.steps : [{ id: 'release', label: 'Releasing', ms: 1500 }], 'Release');
    },
    complete: function (sys) {
      var chg = withStatus(sys, ['ready']);
      if (!chg) return;
      var t = Date.now();
      releaseChange(sys, chg, t);
      audit(sys, t, firstId(sys.approvers && sys.approvers.deploymentOwner), 'released', 'Version ' + chg.workingVersion + ' released (' + chg.id + '). Version ' + chg.baseVersion + ' is kept for roll-back.');
      if (live(sys) && AIAE.model && AIAE.model.notify) AIAE.model.notify(sys, 'Version ' + chg.workingVersion + ' released. Version ' + chg.baseVersion + ' is kept for roll-back.', 'operations.html?sys=' + encodeURIComponent(sys.id) + '&view=overview');
    }
  });
})();
