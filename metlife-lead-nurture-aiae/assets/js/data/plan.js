/* AIAE Lead Nurturing — data/plan.js. Owner: package B5.
 * Plan stage: content library (JP hero 'jp-newsletter' + India 'in-common'), stage init, jobs and checkpoint hooks.
 * Content (immutable) = capabilities, deliverables, phases, tasks, scenarios, needs. State (sys.plan) = what the user did:
 * created flags, needs status, scenario comments. Numbers on screen are counted from this content (HERO_SPEC §5). */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  function sc(id, req, type, title, given, when, then, data) {
    return { id: id, req: req, type: type, title: title, given: given, when: when, then: then, data: data || '' };
  }
  function task(id, phase, title, owner, reqs, scenarios, estimate, deps, detail) {
    return { id: id, phase: phase, title: title, owner: owner, reqs: reqs, scenarios: scenarios, estimate: estimate, deps: deps || [], detail: detail };
  }

  /* ================================================================ Japan hero */
  AIAE.defineContent('jp-newsletter', 'plan', {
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
    inputs: [
      { id: 'requirements', gate: 'requirements', label: 'Requirements', detail: 'Version 1 · 8 requirements', view: 'review', page: 'requirements' },
      { id: 'data', gate: 'data', label: 'Data design', detail: 'Field mapping and database design', view: 'model', page: 'data' },
      { id: 'architecture', gate: 'design', label: 'Architecture', detail: 'Version 1 · 10 system parts', view: 'architecture', page: 'design' },
      { id: 'prototype', gate: 'design', label: 'Prototype', detail: 'v2 · 9 screens', view: 'prototype', page: 'design' }
    ],
    capabilities: [
      { id: 'cap-capture', flow: 'capture', icon: 'users', title: 'Capture and de-duplicate sign-ups', body: 'Newsletter, quote, consultation and seminar sign-ups are collected from the three Oracle tables. A person who signs up twice is kept once, with both sources recorded.', reqs: ['REQ-01'], phase: 2, scenarios: ['SC-01', 'SC-02', 'SC-03'] },
      { id: 'cap-consent', flow: 'consent', icon: 'shield-check', title: 'Opt-in check before every email', body: 'Every send path checks OPT_IN first. A missing or withdrawn opt-in blocks all email, and the block is recorded.', reqs: ['REQ-02'], phase: 2, scenarios: ['SC-04', 'SC-05', 'SC-06'] },
      { id: 'cap-routing', flow: 'routing', icon: 'route', title: 'Journey routing', body: 'Survey answers (ANS3, ANS4, ANS5) and age band place each lead in one of four journeys: newsletter subscriber, brochure requester, OLB applicant or seminar applicant.', reqs: ['REQ-03'], phase: 2, scenarios: ['SC-07', 'SC-08', 'SC-09'] },
      { id: 'cap-nurture', flow: 'nurture', icon: 'mail', title: 'Email nurture with quiet hours', body: 'Approved Japanese emails go out through Adobe Campaign. Nothing is sent 21:00–08:00 JST (proposed), at most 3 follow-ups, and quiet leads move to a monthly revival email after 180 days.', reqs: ['REQ-04', 'REQ-07'], phase: 3, scenarios: ['SC-10', 'SC-11', 'SC-12', 'SC-19', 'SC-20'] },
      { id: 'cap-priority', flow: 'priority', icon: 'target', title: 'Priority score (rule-based)', body: 'Opens, clicks and consultation-page visits raise a lead’s priority score. Every change lists the events that caused it, so advisors can see why.', reqs: ['REQ-05'], phase: 3, scenarios: ['SC-13', 'SC-14', 'SC-15'] },
      { id: 'cap-handoff', flow: 'handoff', icon: 'hand-off', title: 'Advisor handoff', body: 'Leads at priority 80+, or who ask for a consultation, reach the Salesforce advisor queue within 5 minutes with an 8-field summary.', reqs: ['REQ-06'], phase: 3, scenarios: ['SC-16', 'SC-17', 'SC-18'] },
      { id: 'cap-audit', flow: 'audit', icon: 'history', title: 'Decision log', body: 'Every send, hold and handoff is recorded with the rule and version behind it. Results are compared with the deployed Japan POC for J-01 to J-04.', reqs: ['REQ-08'], phase: 4, scenarios: ['SC-21', 'SC-22', 'SC-23', 'SC-24'] }
    ],
    deliverables: [
      { id: 'del-system', icon: 'server', title: 'A working system in the test sandbox', body: 'Your lead nurturing system running on 500 sample Japanese leads. Emails are simulated; nothing reaches customers.', when: 'Phase 3' },
      { id: 'del-code', icon: 'git-branch', title: 'Code on Azure Repos, reviewed by you', body: 'All changes on branch aiae/jp-newsletter. You review a plain summary first; a pull request is opened after approval.', when: 'Phase 3' },
      { id: 'del-evidence', icon: 'shield-check', title: 'Test evidence report', body: 'Results for all 24 scenarios on the exact version tested, including J-01 to J-04 compared with the deployed Japan POC.', when: 'Phase 4' },
      { id: 'del-uat', icon: 'smartphone', title: 'User-testing app', body: 'A link for Mei Kobayashi and Daichi Suzuki to try the advisor and customer screens on sample data.', when: 'Phase 5' },
      { id: 'del-handover', icon: 'book', title: 'Handover notes', body: 'Knowledge transfer, install guide and operations runbook for the Japan POC team.', when: 'Phase 5' },
      { id: 'del-release', icon: 'flag', title: 'Release record', body: 'Who approved what, on which version, with links to the evidence. Kept for audit.', when: 'Phase 5' }
    ],
    phases: [
      { n: 1, id: 'ph-sandbox', label: 'Prepare sandbox', days: 0.5, owner: 'agent', gate: null, summary: 'Isolated environment, 500 sample leads, safety rules' },
      { n: 2, id: 'ph-core', label: 'Build capture, consent and routing', days: 1.5, owner: 'agent', gate: null, summary: 'Sign-up ingest, identity match, opt-in gate, journey router' },
      { n: 3, id: 'ph-engage', label: 'Build nurture, priority and handoff', days: 2, owner: 'agent', gate: 'You review the code changes', summary: 'Cadence and quiet hours, priority rules, Salesforce handoff, advisor screens' },
      { n: 4, id: 'ph-test', label: 'Test in sandbox', days: 1, owner: 'agent', gate: 'Business Owner and Technical UAT approve the test release', summary: '24 scenarios on sample data, evidence report' },
      { n: 5, id: 'ph-release', label: 'Release to user testing', days: 1, owner: 'human', gate: 'User testing sign-off', summary: 'Test app for the user testers, sign-off' }
    ],
    tasks: [
      task('T-01', 1, 'Create the isolated test sandbox', { type: 'agent', id: 'sandbox' }, ['REQ-02', 'REQ-04'], [], '2 h', [], 'Sets up a private environment with the safety rules from the approved requirements.'),
      task('T-02', 1, 'Load 500 sample Japanese leads', { type: 'agent', id: 'sandbox' }, ['REQ-01'], ['SC-01'], '1 h', ['T-01'], 'Sample data only, shaped like T_YEC_QUOTE_MST, T_CONSULT_REQ and T_SEMINAR_CONSULT_REQ.'),
      task('T-03', 2, 'Sign-up ingest from the three lead tables', { type: 'agent', id: 'coding' }, ['REQ-01'], ['SC-01', 'SC-02'], '4 h', ['T-02'], 'Reads newsletter, quote, consultation and seminar sign-ups. Keeps consultation requests without email for advisor follow-up.'),
      task('T-04', 2, 'Identity match by email and gender normalisation', { type: 'agent', id: 'coding' }, ['REQ-01'], ['SC-01', 'SC-03'], '3 h', ['T-03'], 'One person per email; GENDER M/F and POWN_SEX 0/1 become one code.'),
      task('T-05', 2, 'Opt-in gate on every send path', { type: 'agent', id: 'coding' }, ['REQ-02'], ['SC-04', 'SC-05', 'SC-06'], '3 h', ['T-04'], 'OPT_IN must be 1. Missing or withdrawn opt-in blocks all email, and the block is logged.'),
      task('T-06', 2, 'Journey router (survey answers and age band)', { type: 'agent', id: 'coding' }, ['REQ-03'], ['SC-07', 'SC-08', 'SC-09'], '4 h', ['T-04'], 'ANS3, ANS4, ANS5 and age from POWN_DOB route into four journeys; missing answers go to the default subscriber journey.'),
      task('T-07', 3, 'Cadence scheduler with quiet hours', { type: 'agent', id: 'coding' }, ['REQ-04', 'REQ-07'], ['SC-10', 'SC-11', 'SC-12', 'SC-19', 'SC-20'], '5 h', ['T-05', 'T-06'], 'Holds email due 21:00–08:00 JST until 08:00 JST, caps follow-ups at 3 and moves 180-day inactive leads to monthly revival.'),
      task('T-08', 3, 'Priority rules with explanations', { type: 'agent', id: 'coding' }, ['REQ-05'], ['SC-13', 'SC-14', 'SC-15'], '4 h', ['T-07'], 'Rule-based score from opens, clicks and consultation-page visits; each change lists its events.'),
      task('T-09', 3, 'Salesforce advisor handoff with 8-field summary', { type: 'agent', id: 'coding' }, ['REQ-06'], ['SC-16', 'SC-17', 'SC-18'], '4 h', ['T-08'], 'Leads at 80+ or with a consultation request reach the advisor queue (read-only in the sandbox).'),
      task('T-10', 3, 'Advisor screens: lead queue and lead profile', { type: 'agent', id: 'frontend' }, ['REQ-05', 'REQ-06'], ['SC-15', 'SC-17'], '5 h', ['T-08'], 'Built from prototype v2: queue sorted by priority score, profile with the score explanation.'),
      task('T-11', 3, 'Review the code changes', { type: 'human', id: 'prReviewer' }, ['REQ-01', 'REQ-02', 'REQ-03', 'REQ-04', 'REQ-05', 'REQ-06', 'REQ-07', 'REQ-08'], [], '1 h', ['T-09', 'T-10'], 'You read the plain summary by flow step and approve before testing starts.'),
      task('T-12', 4, 'Decision log and J-01 to J-04 comparison tests', { type: 'agent', id: 'testing' }, ['REQ-08'], ['SC-21', 'SC-22', 'SC-23', 'SC-24'], '3 h', ['T-11'], 'Records rule and version for every decision and compares outputs with the deployed Japan POC.'),
      task('T-13', 4, 'Run all 24 scenarios and write the evidence report', { type: 'agent', id: 'testing' }, ['REQ-01', 'REQ-02', 'REQ-03', 'REQ-04', 'REQ-05', 'REQ-06', 'REQ-07', 'REQ-08'], [], '3 h', ['T-12'], 'Runs every scenario on 500 sample leads and saves evidence for the exact version tested.'),
      task('T-14', 5, 'Release to user testing', { type: 'human', id: 'uatTech' }, ['REQ-08'], [], '1 day', ['T-13'], 'Mei Kobayashi and Daichi Suzuki test the app on sample data and sign off.')
    ],
    needs: [
      { id: 'need-quiet', text: 'Confirm quiet hours with Compliance', detail: '21:00–08:00 JST is proposed. Emi Nakamura (Compliance) confirms before testing.', owner: 'p-emi', req: 'REQ-04' },
      { id: 'need-adobe', text: 'Adobe Campaign test workspace access', detail: 'Needed in phase 3 to simulate email events in the sandbox.', owner: 'u-aiko', req: 'REQ-04' },
      { id: 'need-sf', text: 'Salesforce sandbox queue name', detail: 'The advisor queue the handoff writes to (read-only in the sandbox).', owner: 'p-kenji', req: 'REQ-06' }
    ],
    estimateDays: 6,
    scenarios: [
      sc('SC-01', 'REQ-01', 'happy', 'Same person signs up twice with one email: stored once', 'Sato Yui signs up for the newsletter, then requests a quote with the same email', 'both sign-ups are ingested', 'one lead record exists with both sources recorded', 'yui.sato@example.jp · T_YEC_QUOTE_MST + T_CONSULT_REQ'),
      sc('SC-02', 'REQ-01', 'edge', 'Consultation request without email is kept for advisor follow-up', 'a web-to-call consultation request has a phone number but no EMAIL_ADDRESS', 'it is ingested', 'it is kept, sent to an advisor and never queued for email', 'REQUEST_ID 40211 · phone only'),
      sc('SC-03', 'REQ-01', 'edge', 'GENDER M/F and POWN_SEX 0/1 are normalised', 'one lead has GENDER = F and another POWN_SEX = 1', 'identity match runs', 'both are stored with the same normalised gender code', 'T_CONSULT_REQ.GENDER · T_YEC_QUOTE_MST.POWN_SEX'),
      sc('SC-04', 'REQ-02', 'happy', 'Opted-in lead receives the welcome email', 'Tanaka Ken signs up with OPT_IN = 1', 'the welcome email is due at 10:00 JST', 'it is queued in Adobe Campaign (simulated) and logged', 'OPT_IN 1 · newsletter journey'),
      sc('SC-05', 'REQ-02', 'compliance', 'Lead with OPT_IN 0 gets no email', 'a lead has OPT_IN = 0', 'any nurture email becomes due', 'nothing is queued and the block is logged with its rule', 'OPT_IN 0'),
      sc('SC-06', 'REQ-02', 'compliance', 'Opt-in withdrawn mid-journey stops all email', 'Suzuki Misaki is on day 3 of a journey', 'she withdraws opt-in', 'every pending email is cancelled and no new email is queued', 'OPT_IN 1 → withdrawn'),
      sc('SC-07', 'REQ-03', 'happy', 'Life-event answer routes to the right journey', 'a lead answers ANS4 = marriage and is 31 years old', 'routing runs', 'the lead lands in exactly one matching journey', 'ANS4 marriage · age band 30–39'),
      sc('SC-08', 'REQ-03', 'edge', 'Missing survey answers route to the default subscriber journey', 'a newsletter sign-up has no ANS3, ANS4 or ANS5', 'routing runs', 'the lead lands in the email newsletter subscriber journey', 'ANS3–ANS5 empty'),
      sc('SC-09', 'REQ-03', 'happy', 'Seminar applicant routes to the seminar journey', 'a person applies through T_SEMINAR_CONSULT_REQ', 'routing runs', 'the lead lands in the seminar applicant journey', 'seminar inquiry'),
      sc('SC-10', 'REQ-04', 'compliance', 'Email due at 22:30 JST is held until 08:00 JST', 'follow-up 2 for an opted-in lead is due at 22:30 JST', 'the scheduler runs', 'the email is held and sent at 08:00 JST the next morning', 'due 22:30 JST'),
      sc('SC-11', 'REQ-04', 'compliance', 'A 4th follow-up is never sent', 'a lead has received 3 follow-ups and did not respond', 'a 4th follow-up would be due', 'nothing is sent and the cap is logged', 'follow-ups sent: 3'),
      sc('SC-12', 'REQ-04', 'happy', 'Survey reminder is skipped when the survey is complete', 'a lead completed the survey yesterday', 'the survey reminder becomes due', 'the reminder is skipped and the next email is scheduled', 'survey complete'),
      sc('SC-13', 'REQ-05', 'happy', 'Two clicks plus a consultation-page visit raise priority, with an explanation', 'a lead has a priority score of 40', 'they click two emails and visit the consultation page', 'the score rises and the explanation lists those three events', 'score 40 → 85'),
      sc('SC-14', 'REQ-05', 'negative', 'Opens without clicks keep priority below 80', 'a lead opens five emails but clicks none', 'the score is recalculated', 'the score stays below 80', '5 opens · 0 clicks'),
      sc('SC-15', 'REQ-05', 'happy', 'Score explanation lists the events used', 'an advisor opens a lead profile', 'they look at the priority score', 'each score change shows the events and rule version behind it', 'lead profile'),
      sc('SC-16', 'REQ-06', 'happy', 'Lead at priority 80+ reaches the advisor queue within 5 minutes', 'a lead’s score reaches 82', 'the handoff runs', 'the lead is in the Salesforce advisor queue within 5 minutes', 'score 82'),
      sc('SC-17', 'REQ-06', 'happy', 'Handoff summary has all 8 fields', 'a lead is handed to an advisor', 'the summary is created', 'QUOTE_NO, name, email, phone, survey answers, last email clicked, consultation notes and face-to-face flag are all present', '8 fields'),
      sc('SC-18', 'REQ-06', 'happy', 'Consultation request goes straight to an advisor, whatever the score', 'a lead with a score of 20 requests a consultation', 'the request is ingested', 'the lead is handed off at once', 'score 20 · consultation request'),
      sc('SC-19', 'REQ-07', 'happy', 'Lead inactive 180 days moves to the monthly revival email', 'a lead has had no activity for 180 days', 'the scheduler runs', 'the lead receives at most one revival email a month', 'last activity 180 days ago'),
      sc('SC-20', 'REQ-07', 'edge', 'Revival lead who clicks returns to the normal cadence', 'a revival lead clicks the monthly email', 'the click is recorded', 'the lead returns to the normal nurture cadence', 'revival · 1 click'),
      sc('SC-21', 'REQ-08', 'compliance', 'J-01 Email newsletter subscriber journey matches the deployed POC', 'the J-01 sample leads', 'the newsletter subscriber journey runs end to end', 'every send, hold and handoff matches the deployed Japan POC', 'J-01'),
      sc('SC-22', 'REQ-08', 'compliance', 'J-02 Brochure requester journey matches the deployed POC', 'the J-02 sample leads', 'the brochure requester journey runs end to end', 'outputs match the deployed Japan POC', 'J-02'),
      sc('SC-23', 'REQ-08', 'compliance', 'J-03 OLB applicant journey matches the deployed POC', 'the J-03 sample leads', 'the OLB applicant journey runs end to end', 'outputs match the deployed Japan POC', 'J-03'),
      sc('SC-24', 'REQ-08', 'compliance', 'J-04 Seminar applicant journey matches the deployed POC', 'the J-04 sample leads', 'the seminar applicant journey runs end to end', 'outputs match the deployed Japan POC and each decision shows its rule and version', 'J-04')
    ],
    whatToCheck: [
      'Every requirement has at least one scenario, including the opt-in and quiet-hours rules.',
      'The J-01 to J-04 cases match the acceptance cases from the deployed Japan POC.',
      'The sample data looks like your real leads (journeys, survey answers, consultation requests).',
      'Nothing in the plan contacts real customers or writes to Salesforce.'
    ],
    jobSteps: {
      planning: ['Reading 8 approved requirements', 'Mapping REQ-02 opt-in to tasks', 'Ordering work by the lead flow', 'Estimating 14 tasks across 5 phases', 'Listing what the plan needs from you'],
      testdesign: ['Reading the approved prototype v2', 'Drafting quiet-hours scenario 22:30 JST', 'Adding J-01 to J-04 acceptance cases', 'Linking scenarios to requirements']
    }
  });

  /* ================================================================ India library */
  AIAE.defineContent('in-common', 'plan', {
    requirements: [
      { id: 'REQ-01', title: 'Capture and de-duplicate leads (phone_e164 or email)' },
      { id: 'REQ-02', title: 'Respect per-channel consent, opt-out and do-not-contact' },
      { id: 'REQ-03', title: 'Segment by journey' },
      { id: 'REQ-04', title: 'Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups' },
      { id: 'REQ-05', title: 'Priority handoff to sales at a score of 80' },
      { id: 'REQ-06', title: 'Messages in the lead’s preferred language' }
    ],
    inputs: [
      { id: 'requirements', gate: 'requirements', label: 'Requirements', detail: 'Version 1 · 6 requirements', view: 'review', page: 'requirements' },
      { id: 'data', gate: 'data', label: 'Data design', detail: 'Field mapping and database design', view: 'model', page: 'data' },
      { id: 'architecture', gate: 'design', label: 'Architecture', detail: 'Version 1', view: 'architecture', page: 'design' },
      { id: 'prototype', gate: 'design', label: 'Prototype', detail: 'Latest approved version', view: 'prototype', page: 'design' }
    ],
    capabilities: [
      { id: 'cap-capture', flow: 'capture', icon: 'users', title: 'Capture and de-duplicate leads', body: 'Web and campaign leads are matched by phone_e164 or email, so each person is kept once.', reqs: ['REQ-01'], phase: 2, scenarios: ['SC-01', 'SC-02', 'SC-03'] },
      { id: 'cap-consent', flow: 'consent', icon: 'shield-check', title: 'Consent and do-not-contact check', body: 'Before every message the system checks consent for that channel, opt-out and the do-not-contact list.', reqs: ['REQ-02'], phase: 2, scenarios: ['SC-04', 'SC-05', 'SC-06'] },
      { id: 'cap-segment', flow: 'segment', icon: 'route', title: 'Journey segments', body: 'Leads are placed in the young professional, life event, senior or dormant revival journey.', reqs: ['REQ-03'], phase: 2, scenarios: ['SC-07', 'SC-08', 'SC-09'] },
      { id: 'cap-nurture', flow: 'nurture', icon: 'mail', title: 'Messages within the contact window', body: 'Email, SMS and WhatsApp template messages go out only 09:00–21:00 IST (proposed), with at most 3 follow-ups.', reqs: ['REQ-04'], phase: 3, scenarios: ['SC-10', 'SC-11', 'SC-12'] },
      { id: 'cap-language', flow: 'nurture', icon: 'language', title: 'Preferred language', body: 'Each message uses the lead’s preferred language, English or Hindi, from approved templates.', reqs: ['REQ-06'], phase: 3, scenarios: ['SC-16', 'SC-17', 'SC-18'] },
      { id: 'cap-handoff', flow: 'handoff', icon: 'hand-off', title: 'Priority handoff to sales', body: 'Leads at priority 80 (rule-based) go to the sales destination with a complete handoff record.', reqs: ['REQ-05'], phase: 3, scenarios: ['SC-13', 'SC-14', 'SC-15'] }
    ],
    deliverables: [
      { id: 'del-system', icon: 'server', title: 'A working system in the test sandbox', body: 'Running on sample Indian leads only. Messages are simulated; nothing reaches customers.', when: 'Phase 3' },
      { id: 'del-code', icon: 'git-branch', title: 'Code on Azure Repos, reviewed by you', body: 'All changes on the system’s AIAE branch, summarised in plain words before review.', when: 'Phase 3' },
      { id: 'del-evidence', icon: 'shield-check', title: 'Test evidence report', body: 'Results for every scenario on the exact version tested.', when: 'Phase 4' },
      { id: 'del-uat', icon: 'smartphone', title: 'User-testing app', body: 'A link for the user testers to try the screens on sample data.', when: 'Phase 5' },
      { id: 'del-handover', icon: 'book', title: 'Handover notes', body: 'Install guide and operations runbook for the pilot team.', when: 'Phase 5' },
      { id: 'del-release', icon: 'flag', title: 'Release record', body: 'Approvals, versions and evidence, kept for audit and the pilot decision.', when: 'Phase 5' }
    ],
    phases: [
      { n: 1, id: 'ph-sandbox', label: 'Prepare sandbox', days: 0.5, owner: 'agent', gate: null, summary: 'Isolated environment, sample leads, safety rules' },
      { n: 2, id: 'ph-core', label: 'Build capture, consent and segments', days: 1.5, owner: 'agent', gate: null, summary: 'Lead capture, duplicate check, consent and do-not-contact' },
      { n: 3, id: 'ph-engage', label: 'Build messages, language and handoff', days: 2, owner: 'agent', gate: 'You review the code changes', summary: 'Contact window, follow-ups, language, sales handoff' },
      { n: 4, id: 'ph-test', label: 'Test in sandbox', days: 1, owner: 'agent', gate: 'Business Owner and Technical UAT approve the test release', summary: 'All scenarios on sample data, evidence report' },
      { n: 5, id: 'ph-release', label: 'Release to user testing', days: 1, owner: 'human', gate: 'User testing sign-off', summary: 'Test app for the user testers, sign-off' }
    ],
    tasks: [
      task('T-01', 1, 'Create the isolated test sandbox', { type: 'agent', id: 'sandbox' }, ['REQ-02', 'REQ-04'], [], '2 h', [], 'Private environment with the approved safety rules.'),
      task('T-02', 1, 'Load sample Indian leads', { type: 'agent', id: 'sandbox' }, ['REQ-01'], ['SC-01'], '1 h', ['T-01'], 'Sample data only, shaped like the web and campaign lead forms.'),
      task('T-03', 2, 'Lead capture from web and campaign forms', { type: 'agent', id: 'coding' }, ['REQ-01'], ['SC-01', 'SC-02'], '3 h', ['T-02'], 'Reads lead_id, full_name, email, phone_e164 and channel_pref.'),
      task('T-04', 2, 'Duplicate check by phone_e164 or email', { type: 'agent', id: 'coding' }, ['REQ-01'], ['SC-02', 'SC-03'], '3 h', ['T-03'], 'One person per phone number or email.'),
      task('T-05', 2, 'Consent, opt-out and do-not-contact check', { type: 'agent', id: 'coding' }, ['REQ-02'], ['SC-04', 'SC-05', 'SC-06'], '4 h', ['T-04'], 'Checked per channel before every message.'),
      task('T-06', 2, 'Journey segments', { type: 'agent', id: 'coding' }, ['REQ-03'], ['SC-07', 'SC-08', 'SC-09'], '3 h', ['T-04'], 'Young professional, life event, senior and dormant revival.'),
      task('T-07', 3, 'Contact window and follow-up cap', { type: 'agent', id: 'coding' }, ['REQ-04'], ['SC-10', 'SC-11', 'SC-12'], '4 h', ['T-05', 'T-06'], 'Messages only 09:00–21:00 IST (proposed); at most 3 follow-ups.'),
      task('T-08', 3, 'Preferred language templates', { type: 'agent', id: 'coding' }, ['REQ-06'], ['SC-16', 'SC-17', 'SC-18'], '3 h', ['T-07'], 'English or Hindi from approved templates; WhatsApp template messages only.'),
      task('T-09', 3, 'Priority rules and sales handoff', { type: 'agent', id: 'coding' }, ['REQ-05'], ['SC-13', 'SC-14', 'SC-15'], '4 h', ['T-07'], 'Rule-based score; handoff at 80 with a complete record.'),
      task('T-10', 3, 'Sales screens: lead queue and lead profile', { type: 'agent', id: 'frontend' }, ['REQ-05'], ['SC-15'], '4 h', ['T-09'], 'Built from the approved prototype.'),
      task('T-11', 3, 'Review the code changes', { type: 'human', id: 'prReviewer' }, ['REQ-01', 'REQ-02', 'REQ-03', 'REQ-04', 'REQ-05', 'REQ-06'], [], '1 h', ['T-08', 'T-09', 'T-10'], 'Plain summary by flow step, then approve.'),
      task('T-12', 4, 'Decision log for every message and handoff', { type: 'agent', id: 'testing' }, ['REQ-02', 'REQ-05'], ['SC-06', 'SC-15'], '2 h', ['T-11'], 'Records the rule and version behind each decision.'),
      task('T-13', 4, 'Run all scenarios and write the evidence report', { type: 'agent', id: 'testing' }, ['REQ-01', 'REQ-02', 'REQ-03', 'REQ-04', 'REQ-05', 'REQ-06'], [], '3 h', ['T-12'], 'Evidence for the exact version tested.'),
      task('T-14', 5, 'Release to user testing', { type: 'human', id: 'uatTech' }, ['REQ-04'], [], '1 day', ['T-13'], 'User testers try the app on sample data and sign off.')
    ],
    needs: [
      { id: 'need-window', text: 'Confirm the contact window with Compliance', detail: '09:00–21:00 IST is proposed. Sanjay Kulkarni (Compliance) confirms before testing.', owner: 'p-sanjay', req: 'REQ-04' },
      { id: 'need-templates', text: 'Approved WhatsApp and SMS templates', detail: 'Template messages only, in English and Hindi.', owner: 'p-priya', req: 'REQ-06' },
      { id: 'need-sales', text: 'Sales destination for handoffs', detail: 'Where ready leads go in the sandbox (read-only).', owner: 'p-arjun', req: 'REQ-05' }
    ],
    estimateDays: 6,
    scenarios: [
      sc('SC-01', 'REQ-01', 'happy', 'A new web lead is captured once', 'a lead submits the website form', 'it is ingested', 'one lead record exists with its source', 'web form · +91 98xxx xxx01'),
      sc('SC-02', 'REQ-01', 'edge', 'Same phone number from two campaigns is merged', 'two leads arrive with the same phone_e164', 'the duplicate check runs', 'they are stored as one lead with both sources', 'phone_e164 match'),
      sc('SC-03', 'REQ-01', 'edge', 'Lead with email but no phone is kept', 'a campaign lead has an email and no phone', 'it is ingested', 'it is kept and matched by email', 'email only'),
      sc('SC-04', 'REQ-02', 'happy', 'Consented lead receives an email', 'a lead has consent_active for email', 'the first email is due', 'it is queued (simulated) and logged', 'consent email = yes'),
      sc('SC-05', 'REQ-02', 'compliance', 'No SMS without SMS consent', 'a lead has email consent but no SMS consent', 'an SMS becomes due', 'no SMS is sent and the block is logged', 'consent sms = no'),
      sc('SC-06', 'REQ-02', 'compliance', 'Do-not-contact number gets no message', 'a lead’s number is on the do-not-contact list', 'any message becomes due', 'nothing is sent and the block is logged', 'DND listed'),
      sc('SC-07', 'REQ-03', 'happy', 'Young professional is placed in the right journey', 'a lead aged 27 shows interest in term life', 'segmenting runs', 'the lead lands in the young professional journey', 'age 27 · term life'),
      sc('SC-08', 'REQ-03', 'happy', 'Life event answer routes to the life event journey', 'a lead reports a new child', 'segmenting runs', 'the lead lands in the life event journey', 'survey_life_event = new child'),
      sc('SC-09', 'REQ-03', 'edge', 'Inactive lead moves to dormant revival', 'a lead has had no activity for 180 days', 'segmenting runs', 'the lead lands in the dormant revival journey', 'inactive 180 days'),
      sc('SC-10', 'REQ-04', 'compliance', 'Message due at 22:00 IST waits until 09:00 IST', 'a follow-up is due at 22:00 IST', 'the scheduler runs', 'it is held and sent at 09:00 IST', 'due 22:00 IST'),
      sc('SC-11', 'REQ-04', 'compliance', 'A 4th follow-up is never sent', 'a lead has received 3 follow-ups', 'a 4th would be due', 'nothing is sent and the cap is logged', 'follow-ups sent: 3'),
      sc('SC-12', 'REQ-04', 'happy', 'Message inside the window is sent on time', 'a follow-up is due at 11:00 IST', 'the scheduler runs', 'it is sent at 11:00 IST', 'due 11:00 IST'),
      sc('SC-13', 'REQ-05', 'happy', 'Lead at priority 80 goes to sales', 'a lead’s score reaches 80', 'the handoff runs', 'the lead reaches the sales destination with a complete record', 'score 80'),
      sc('SC-14', 'REQ-05', 'negative', 'Lead below 80 stays in nurture', 'a lead’s score is 65', 'the handoff check runs', 'the lead stays in nurture', 'score 65'),
      sc('SC-15', 'REQ-05', 'happy', 'Handoff record lists consent per channel', 'a lead is handed to sales', 'the record is created', 'it includes consent for each channel', 'handoff record'),
      sc('SC-16', 'REQ-06', 'happy', 'Hindi-preferring lead gets the Hindi template', 'a lead prefers Hindi', 'a message is due', 'the approved Hindi template is used', 'language = hi'),
      sc('SC-17', 'REQ-06', 'happy', 'English is the default when no preference is set', 'a lead has no language preference', 'a message is due', 'the approved English template is used', 'language empty'),
      sc('SC-18', 'REQ-06', 'compliance', 'WhatsApp uses template messages only', 'a WhatsApp message is due', 'it is prepared', 'only an approved template message is sent', 'channel = whatsapp')
    ],
    whatToCheck: [
      'Every requirement has scenarios, including consent per channel and do-not-contact.',
      'The contact window is in IST and marked proposed until Compliance confirms.',
      'Sample data looks like your real leads.',
      'Nothing in the plan contacts real customers.'
    ],
    jobSteps: {
      planning: ['Reading 6 approved requirements', 'Mapping REQ-02 consent to tasks', 'Ordering work by the lead flow', 'Estimating 14 tasks across 5 phases', 'Listing what the plan needs from you'],
      testdesign: ['Reading the approved prototype', 'Drafting contact-window scenario 22:00 IST', 'Adding do-not-contact cases', 'Linking scenarios to requirements']
    }
  });

  /* ================================================================ state */
  function needsSlice(content) {
    var out = {};
    (content.needs || []).forEach(function (n) { out[n.id] = { status: 'open', assignee: n.owner || null }; });
    return out;
  }
  AIAE.defineStageInit('plan', function (sys, content) {
    return { planCreated: false, testsCreated: false, needs: needsSlice(content), comments: {}, changedSince: false, revisions: 0 };
  });

  function L() { return AIAE.lifecycle; }
  function needsProgress(sys, content) {
    var ids = (content.needs || []).map(function (n) { return n.id; });
    if (!ids.length) return 1;
    var done = ids.filter(function (id) { var x = sys.plan.needs && sys.plan.needs[id]; return x && x.status === 'resolved'; }).length;
    return done / ids.length;
  }
  AIAE.planUtil = {
    needsProgress: needsProgress,
    syncNeeds: function (sys, content) { L().setMilestone(sys, 'plan', 'needsResolved', needsProgress(sys, content)); }
  };
  function artifactBase(sys, kind, t) {
    var plan = kind === 'build-plan';
    return {
      id: plan ? 'art-build-plan' : 'art-test-scenarios', kind: kind, title: plan ? 'Build plan' : 'Test scenarios', stage: 'plan', version: 1,
      status: 'draft', href: AIAE.nav ? AIAE.nav.href('plan', { sys: sys.id, view: plan ? 'plan' : 'tests' }) : null,
      builtFrom: ['art-requirements', 'art-architecture', 'art-data-mapping'], at: t
    };
  }
  function markPlan(sys, t) {
    sys.plan.planCreated = true;
    L().setMilestone(sys, 'plan', 'planCreated', 1);
    L().upsertArtifact(sys, artifactBase(sys, 'build-plan', t));
  }
  function markTests(sys, t) {
    sys.plan.testsCreated = true;
    L().setMilestone(sys, 'plan', 'testsCreated', 1);
    L().upsertArtifact(sys, artifactBase(sys, 'test-scenarios', t));
  }
  function drafting(sys, kind, t) {
    var a = artifactBase(sys, kind, t);
    a.status = 'drafting';
    if (!L().artifact(sys, a.id)) L().upsertArtifact(sys, a);
  }

  /* ================================================================ jobs */
  function stepsFrom(list, agent) {
    var ms = [900, 1300, 1100, 1500, 1000, 1200];
    return (list || []).map(function (label, i) { return { id: 's' + (i + 1), label: label, ms: ms[i % ms.length], agent: agent }; });
  }
  AIAE.defineJob('plan.planning', {
    agent: 'planning', title: 'Planning agent: build plan',
    steps: function (sys, c) { return stepsFrom((c.jobSteps || {}).planning, 'planning'); },
    signature: function (sys) { return String(sys.gates.design.status); },
    onStep: function (sys, step, i) { if (i === 0) drafting(sys, 'build-plan', Date.now()); },
    complete: function (sys) { markPlan(sys, Date.now()); }
  });
  AIAE.defineJob('plan.testdesign', {
    agent: 'test-design', title: 'Test design agent: test scenarios',
    steps: function (sys, c) { return stepsFrom((c.jobSteps || {}).testdesign, 'test-design'); },
    signature: function (sys) { return String(sys.gates.design.status); },
    onStep: function (sys, step, i) { if (i === 0) drafting(sys, 'test-scenarios', Date.now()); },
    complete: function (sys) { markTests(sys, Date.now()); }
  });
  AIAE.defineJob('plan.revise', {
    agent: 'planning', title: 'Revising the plan and tests',
    steps: function () {
      return [
        { id: 'read', label: 'Reading your change request', ms: 900 },
        { id: 'plan', label: 'Updating the affected tasks', ms: 1300 },
        { id: 'tests', label: 'Updating the linked scenarios', ms: 1200 },
        { id: 'trace', label: 'Checking every requirement is still covered', ms: 1000 }
      ];
    },
    complete: function (sys) {
      sys.plan.revisions = (sys.plan.revisions || 0) + 1;
      sys.plan.changedSince = true;
      ['art-build-plan', 'art-test-scenarios'].forEach(function (id) {
        var a = L().artifact(sys, id);
        if (a) { a.version = (a.version || 1) + 1; a.status = 'draft'; a.updatedAt = Date.now(); }
      });
    }
  });

  /* ================================================================ checkpoints */
  AIAE.onCheckpoint('plan.ready', function (sys, content) {
    if (!sys.plan || !sys.plan.needs) sys.plan = { planCreated: false, testsCreated: false, needs: needsSlice(content), comments: {}, revisions: 0 };
  });
  AIAE.onCheckpoint('plan.running', function (sys, content, market, t) {
    drafting(sys, 'build-plan', t);
    drafting(sys, 'test-scenarios', t);
  });
  AIAE.onCheckpoint('plan.review', function (sys, content, market, t) {
    markPlan(sys, t);
    markTests(sys, t + 1);
    var first = (content.needs || [])[1];
    if (first && sys.plan.needs[first.id]) sys.plan.needs[first.id].status = 'resolved';
    AIAE.planUtil.syncNeeds(sys, content);
  });
  AIAE.onCheckpoint('plan.approved', function (sys, content, market, t) {
    markPlan(sys, t);
    markTests(sys, t);
    Object.keys(sys.plan.needs || {}).forEach(function (k) { sys.plan.needs[k].status = 'resolved'; });
    L().setMilestone(sys, 'plan', 'needsResolved', 1);
    var g = sys.gates.plan;
    ['art-build-plan', 'art-test-scenarios'].forEach(function (id) {
      var a = L().artifact(sys, id);
      if (a) { a.status = 'approved'; a.approvedBy = g.approvedBy; a.approvedAt = g.approvedAt || t; }
    });
  });

  AIAE.defineStageView('plan', function (sys) {
    if (!sys || !sys.plan) return null;
    if (sys.gates.plan.status === 'approved' || sys.gates.plan.status === 'awaiting') return 'tests';
    var running = sys.jobs && ((sys.jobs['plan.planning'] || {}).status === 'running' || (sys.jobs['plan.testdesign'] || {}).status === 'running');
    if (running || !sys.plan.planCreated || !sys.plan.testsCreated) return 'generate';
    return 'plan';
  });
})();
