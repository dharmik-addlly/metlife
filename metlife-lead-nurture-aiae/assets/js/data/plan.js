/* AIAE Lead Management — data/plan.js. Owner: package B5.
 * Plan stage: content library (JP hero 'jp-newsletter' + India 'in-common'), stage init, jobs and checkpoint hooks.
 * Content (immutable) = capabilities, deliverables, phases, tasks and scenarios. State (sys.plan) = what the user did:
 * created flags and review comments. Numbers on screen are counted from this content (HERO_SPEC §5). */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  function sc(id, req, type, title, given, when, then, data) {
    return { id: id, req: req, type: type, title: title, given: given, when: when, then: then, data: data || '' };
  }
  function task(id, phase, title, owner, reqs, scenarios, estimate, deps, detail, description) {
    return { id: id, phase: phase, title: title, owner: owner, reqs: reqs, scenarios: scenarios, estimate: estimate, deps: deps || [], detail: detail, description: description || 'Complete this task for the approved system.' };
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
      { id: 'cap-nurture', flow: 'nurture', icon: 'mail', title: 'Email lead management with quiet hours', body: 'Approved Japanese emails go out through Adobe Campaign. Nothing is sent 21:00–08:00 JST (proposed), at most 3 follow-ups, and quiet leads move to a monthly revival email after 180 days.', reqs: ['REQ-04', 'REQ-07'], phase: 3, scenarios: ['SC-10', 'SC-11', 'SC-12', 'SC-19', 'SC-20'] },
      { id: 'cap-priority', flow: 'priority', icon: 'target', title: 'Priority score (rule-based)', body: 'Opens, clicks and consultation-page visits raise a lead’s priority score. Every change lists the events that caused it, so advisors can see why.', reqs: ['REQ-05'], phase: 3, scenarios: ['SC-13', 'SC-14', 'SC-15'] },
      { id: 'cap-handoff', flow: 'handoff', icon: 'hand-off', title: 'Advisor handoff', body: 'Leads at priority 80+, or who ask for a consultation, reach the Salesforce advisor queue within 5 minutes with an 8-field summary.', reqs: ['REQ-06'], phase: 3, scenarios: ['SC-16', 'SC-17', 'SC-18'] },
      { id: 'cap-audit', flow: 'audit', icon: 'history', title: 'Decision log', body: 'Every send, hold and handoff is recorded with the rule and version behind it. Results are compared with the deployed Japan POC for J-01 to J-04.', reqs: ['REQ-08'], phase: 4, scenarios: ['SC-21', 'SC-22', 'SC-23', 'SC-24'] }
    ],
    deliverables: [
      { id: 'del-system', icon: 'server', title: 'A working system in the test sandbox', body: 'Your lead management system running on 500 sample Japanese leads. Emails are simulated; nothing reaches customers.', when: 'Phase 3' },
      { id: 'del-code', icon: 'git-branch', title: 'Code on Azure Repos, checked automatically', body: 'Each task has its own branch. A task that passes its PR checks merges into development by itself; a plain summary of what changed is always available.', when: 'Phase 3' },
      { id: 'del-evidence', icon: 'shield-check', title: 'Test evidence report', body: 'Results for all 24 scenarios on the exact version tested, including J-01 to J-04 compared with the deployed Japan POC.', when: 'Phase 4' },
      { id: 'del-uat', icon: 'smartphone', title: 'User testing on MetLife’s UAT environment', body: 'Mei Kobayashi and Daichi Suzuki run the generated UAT cases on sample data after MetLife deploys the handed-over version.', when: 'Phase 5' },
      { id: 'del-handover', icon: 'book', title: 'Handover notes', body: 'Knowledge transfer, install guide and operations runbook for the Japan POC team.', when: 'Phase 5' },
      { id: 'del-release', icon: 'flag', title: 'Release record', body: 'Who approved what, on which version, with links to the evidence. Kept for audit.', when: 'Phase 5' }
    ],
    phases: [
      { n: 1, id: 'ph-sandbox', label: 'Prepare sandbox', days: 0.5, owner: 'agent', gate: null, summary: 'Isolated environment, 500 sample leads, safety rules' },
      { n: 2, id: 'ph-core', label: 'Build capture, consent and routing', days: 1.5, owner: 'agent', gate: null, summary: 'Sign-up ingest, identity match, opt-in gate, journey router' },
      { n: 3, id: 'ph-engage', label: 'Build lead management, priority and handoff', days: 2, owner: 'agent', gate: 'PR and CI checks pass automatically', summary: 'Cadence and quiet hours, priority rules, Salesforce handoff, advisor screens' },
      { n: 4, id: 'ph-test', label: 'Test in sandbox', days: 1, owner: 'agent', gate: 'Business Owner and Technical UAT approve the final test evidence', summary: '24 scenarios on sample data, evidence report' },
      { n: 5, id: 'ph-release', label: 'Hand over and MetLife user testing', days: 1, owner: 'human', gate: 'User testing sign-off', summary: 'Handover to MetLife, MetLife UAT deployment, sign-off' }
    ],
    tasks: [
      task('T-01', 1, 'Create the isolated test sandbox', { type: 'agent', id: 'sandbox' }, ['REQ-02', 'REQ-04'], [], '2 h', [], 'Sets up a private environment with the safety rules from the approved requirements.'),
      task('T-02', 1, 'Load 500 sample Japanese leads', { type: 'agent', id: 'sandbox' }, ['REQ-01'], ['SC-01'], '1 h', ['T-01'], 'Sample data only, shaped like T_YEC_QUOTE_MST, T_CONSULT_REQ and T_SEMINAR_CONSULT_REQ.'),
      task('T-03', 2, 'Sign-up ingest from the three lead tables', { type: 'agent', id: 'coding' }, ['REQ-01'], ['SC-01', 'SC-02'], '4 h', ['T-02'], 'Reads newsletter, quote, consultation and seminar sign-ups. Keeps consultation requests without email for advisor follow-up.'),
      task('T-04', 2, 'Identity match by email and gender normalisation', { type: 'agent', id: 'coding' }, ['REQ-01'], ['SC-01', 'SC-03'], '3 h', ['T-03'], 'One person per email; GENDER M/F and POWN_SEX 0/1 become one code.'),
      task('T-05', 2, 'Opt-in gate on every send path', { type: 'agent', id: 'coding' }, ['REQ-02'], ['SC-04', 'SC-05', 'SC-06'], '3 h', ['T-04'], 'OPT_IN must be 1. Missing or withdrawn opt-in blocks all email, and the block is logged.'),
      task('T-06', 2, 'Journey router (survey answers and age band)', { type: 'agent', id: 'coding' }, ['REQ-03'], ['SC-07', 'SC-08', 'SC-09'], '4 h', ['T-04'], 'ANS3, ANS4, ANS5 and age from POWN_DOB route into four journeys; missing answers go to the default subscriber journey.'),
      task('T-07', 3, 'Cadence scheduler with quiet hours', { type: 'agent', id: 'coding' }, ['REQ-04', 'REQ-07'], ['SC-10', 'SC-11', 'SC-12', 'SC-19', 'SC-20'], '5 h', ['T-05', 'T-06'], 'Holds email due 21:00–08:00 JST until 08:00 JST, caps follow-ups at 3 and moves 180-day inactive leads to monthly revival.'),
      task('T-08', 3, 'Supplied priority score and explanation', { type: 'agent', id: 'coding' }, ['REQ-05'], ['SC-13', 'SC-14', 'SC-15'], '4 h', ['T-07'], 'Read the approved supplied score and explanation unchanged; do not train, recalculate or invent scoring rules.'),
      task('T-09', 3, 'Salesforce advisor handoff with 8-field summary', { type: 'agent', id: 'coding' }, ['REQ-06'], ['SC-16', 'SC-17', 'SC-18'], '4 h', ['T-08'], 'Leads at 80+ or with a consultation request reach the advisor queue (read-only in the sandbox).'),
      task('T-10', 3, 'Advisor screens: lead queue and lead profile', { type: 'agent', id: 'frontend' }, ['REQ-05', 'REQ-06'], ['SC-15', 'SC-17'], '5 h', ['T-08'], 'Built from prototype v2: queue sorted by priority score, profile with the score explanation.'),
      task('T-11', 3, 'Open pull requests, run checks and merge each task', { type: 'agent', id: 'testing' }, ['REQ-01', 'REQ-02', 'REQ-03', 'REQ-04', 'REQ-05', 'REQ-06', 'REQ-07', 'REQ-08'], [], '2 h', ['T-09', 'T-10'], 'Every task runs secret and dependency scans, tests, build, SonarQube and Veracode SAST. A task that passes merges into development by itself; a task that fails is fixed on the same branch.'),
      task('T-12', 4, 'Decision log and J-01 to J-04 comparison tests', { type: 'agent', id: 'testing' }, ['REQ-08'], ['SC-21', 'SC-22', 'SC-23', 'SC-24'], '3 h', ['T-11'], 'Records rule and version for every decision and compares outputs with the deployed Japan POC.'),
      task('T-13', 4, 'Run all 24 scenarios and write the evidence report', { type: 'agent', id: 'testing' }, ['REQ-01', 'REQ-02', 'REQ-03', 'REQ-04', 'REQ-05', 'REQ-06', 'REQ-07', 'REQ-08'], [], '3 h', ['T-12'], 'Runs every scenario on 500 sample leads and saves evidence for the exact version tested.'),
      task('T-14', 5, 'Hand over to MetLife and run user testing', { type: 'human', id: 'uatTech' }, ['REQ-08'], [], '1 day', ['T-13'], 'After MetLife deploys to its own UAT environment, Mei Kobayashi and Daichi Suzuki run the generated UAT cases on sample data and sign off.')
    ],
    estimateDays: 6,
    scenarios: [
      sc('SC-01', 'REQ-01', 'happy', 'Same person signs up twice with one email: stored once', 'Sato Yui signs up for the newsletter, then requests a quote with the same email', 'both sign-ups are ingested', 'one lead record exists with both sources recorded', 'yui.sato@example.jp · T_YEC_QUOTE_MST + T_CONSULT_REQ'),
      sc('SC-02', 'REQ-01', 'edge', 'Consultation request without email is kept for advisor follow-up', 'a web-to-call consultation request has a phone number but no EMAIL_ADDRESS', 'it is ingested', 'it is kept, sent to an advisor and never queued for email', 'REQUEST_ID 40211 · phone only'),
      sc('SC-03', 'REQ-01', 'edge', 'GENDER M/F and POWN_SEX 0/1 are normalised', 'one lead has GENDER = F and another POWN_SEX = 1', 'identity match runs', 'both are stored with the same normalised gender code', 'T_CONSULT_REQ.GENDER · T_YEC_QUOTE_MST.POWN_SEX'),
      sc('SC-04', 'REQ-02', 'happy', 'Opted-in lead receives the welcome email', 'Tanaka Ken signs up with OPT_IN = 1', 'the welcome email is due at 10:00 JST', 'it is queued in Adobe Campaign (simulated) and logged', 'OPT_IN 1 · newsletter journey'),
      sc('SC-05', 'REQ-02', 'compliance', 'Lead with OPT_IN 0 gets no email', 'a lead has OPT_IN = 0', 'any lead management email becomes due', 'nothing is queued and the block is logged with its rule', 'OPT_IN 0'),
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
      sc('SC-20', 'REQ-07', 'edge', 'Revival lead who clicks returns to the normal cadence', 'a revival lead clicks the monthly email', 'the click is recorded', 'the lead returns to the normal lead management cadence', 'revival · 1 click'),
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
      planning: ['Reading 8 approved requirements', 'Mapping REQ-02 opt-in to tasks', 'Ordering work by the lead flow', 'Estimating 14 tasks across 5 phases', 'Linking every task to its requirement']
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
      { id: 'del-code', icon: 'git-branch', title: 'Code on Azure Repos, checked automatically', body: 'Each task has its own branch and merges into development when its PR checks pass, with a plain summary of what changed.', when: 'Phase 3' },
      { id: 'del-evidence', icon: 'shield-check', title: 'Test evidence report', body: 'Results for every scenario on the exact version tested.', when: 'Phase 4' },
      { id: 'del-uat', icon: 'smartphone', title: 'User testing on MetLife’s UAT environment', body: 'The user testers run the generated UAT cases on sample data after MetLife deploys the handed-over version.', when: 'Phase 5' },
      { id: 'del-handover', icon: 'book', title: 'Handover notes', body: 'Install guide and operations runbook for the pilot team.', when: 'Phase 5' },
      { id: 'del-release', icon: 'flag', title: 'Release record', body: 'Approvals, versions and evidence, kept for audit and the pilot decision.', when: 'Phase 5' }
    ],
    phases: [
      { n: 1, id: 'ph-sandbox', label: 'Prepare sandbox', days: 0.5, owner: 'agent', gate: null, summary: 'Isolated environment, sample leads, safety rules' },
      { n: 2, id: 'ph-core', label: 'Build capture, consent and segments', days: 1.5, owner: 'agent', gate: null, summary: 'Lead capture, duplicate check, consent and do-not-contact' },
      { n: 3, id: 'ph-engage', label: 'Build messages, language and handoff', days: 2, owner: 'agent', gate: 'PR and CI checks pass automatically', summary: 'Contact window, follow-ups, language, sales handoff' },
      { n: 4, id: 'ph-test', label: 'Test in sandbox', days: 1, owner: 'agent', gate: 'Business Owner and Technical UAT approve the final test evidence', summary: 'All scenarios on sample data, evidence report' },
      { n: 5, id: 'ph-release', label: 'Hand over and MetLife user testing', days: 1, owner: 'human', gate: 'User testing sign-off', summary: 'Handover to MetLife, MetLife UAT deployment, sign-off' }
    ],
    tasks: [
      task('T-01', 1, 'Create the isolated test sandbox', { type: 'agent', id: 'sandbox' }, ['REQ-02', 'REQ-04'], [], '2 h', [], 'Create a private environment and apply the approved controls before any build starts.', 'Prepare a safe environment for building and testing.'),
      task('T-02', 1, 'Load sample Indian leads', { type: 'agent', id: 'sandbox' }, ['REQ-01'], ['SC-01'], '1 h', ['T-01'], 'Load sample records shaped like the web and campaign lead forms. No customer data is used.', 'Add realistic sample leads for the build and tests.'),
      task('T-03', 2, 'Lead capture from web and campaign forms', { type: 'agent', id: 'coding' }, ['REQ-01'], ['SC-01', 'SC-02'], '3 h', ['T-02'], 'Read lead_id, full_name, email, phone_e164 and channel_pref from each approved source.', 'Build the lead intake flow for web and campaign submissions.'),
      task('T-04', 2, 'Duplicate check by phone_e164 or email', { type: 'agent', id: 'coding' }, ['REQ-01'], ['SC-02', 'SC-03'], '3 h', ['T-03'], 'Match by phone_e164 first and email second so one person has one lead record.', 'Prevent duplicate lead records across sources.'),
      task('T-05', 2, 'Consent, opt-out and do-not-contact check', { type: 'agent', id: 'coding' }, ['REQ-02'], ['SC-04', 'SC-05', 'SC-06'], '4 h', ['T-04'], 'Check consent for the selected channel, opt-out status and the do-not-contact list before every message.', 'Block contact when the lead has not given permission.'),
      task('T-06', 2, 'Journey segments', { type: 'agent', id: 'coding' }, ['REQ-03'], ['SC-07', 'SC-08', 'SC-09'], '3 h', ['T-04'], 'Place leads into young professional, life event, senior or dormant revival journeys.', 'Route each lead into the correct lead management journey.'),
      task('T-07', 3, 'Contact window and follow-up cap', { type: 'agent', id: 'coding' }, ['REQ-04'], ['SC-10', 'SC-11', 'SC-12'], '4 h', ['T-05', 'T-06'], 'Allow messages only from 09:00 to 21:00 IST and stop after three follow-ups.', 'Keep every message within the approved contact limits.'),
      task('T-08', 3, 'Preferred language templates', { type: 'agent', id: 'coding' }, ['REQ-06'], ['SC-16', 'SC-17', 'SC-18'], '3 h', ['T-07'], 'Select an approved English or Hindi template. Use approved template messages for WhatsApp.', 'Send each message in the lead’s preferred language.'),
      task('T-09', 3, 'Priority rules and sales handoff', { type: 'agent', id: 'coding' }, ['REQ-05'], ['SC-13', 'SC-14', 'SC-15'], '4 h', ['T-07'], 'Preserve the supplied score unchanged and apply only the approved handoff contract with a complete record.', 'Identify sales-ready leads and hand them to the sales team.'),
      task('T-10', 3, 'Sales screens: lead queue and lead profile', { type: 'agent', id: 'frontend' }, ['REQ-05'], ['SC-15'], '4 h', ['T-09'], 'Build the approved lead queue and lead profile screens from Prototype V1.', 'Create the screens sales users need to review priority leads.'),
      task('T-11', 3, 'Open pull requests, run checks and merge each task', { type: 'agent', id: 'testing' }, ['REQ-01', 'REQ-02', 'REQ-03', 'REQ-04', 'REQ-05', 'REQ-06'], [], '2 h', ['T-08', 'T-09', 'T-10'], 'Run the PR checks for every task and merge each passing task into development automatically.', 'Failed checks return to the same task; nothing merges until they pass.'),
      task('T-12', 4, 'Decision log for every message and handoff', { type: 'agent', id: 'testing' }, ['REQ-02', 'REQ-05'], ['SC-06', 'SC-15'], '2 h', ['T-11'], 'Record the rule, workflow and version behind every send, block and handoff decision.', 'Make each automated decision traceable.'),
      task('T-13', 4, 'Run all scenarios and write the evidence report', { type: 'agent', id: 'testing' }, ['REQ-01', 'REQ-02', 'REQ-03', 'REQ-04', 'REQ-05', 'REQ-06'], [], '3 h', ['T-12'], 'Run the approved scenarios against the exact build version and save the results in one report.', 'Prove the build satisfies the approved requirements.'),
      task('T-14', 5, 'Hand over to MetLife and run user testing', { type: 'human', id: 'uatTech' }, ['REQ-04'], [], '1 day', ['T-13'], 'MetLife deploys the handed-over version to its UAT environment; testers run the generated UAT cases on sample data and sign off.', 'MetLife leads user testing after the handover.')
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
      sc('SC-14', 'REQ-05', 'negative', 'Lead below 80 stays in lead management', 'a lead’s score is 65', 'the handoff check runs', 'the lead stays in lead management', 'score 65'),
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
      planning: ['Reading 6 approved requirements', 'Mapping REQ-02 consent to tasks', 'Ordering work by the lead flow', 'Estimating 14 tasks across 5 phases', 'Linking every task to its requirement']
    }
  });

  /* ================================================================ state */
  AIAE.defineStageInit('plan', function () {
    return { planCreated: false, comments: {}, changedSince: false, revisions: 0 };
  });

  function L() { return AIAE.lifecycle; }
  /* v2.2: only the Build plan is drafted here. Test and UAT cases are drafted and locked in the Data stage (flow stage 6); the plan links to them. */
  function artifactBase(sys, kind, t) {
    return {
      id: 'art-build-plan', kind: kind, title: 'Build plan', stage: 'plan', version: 1,
      status: 'draft', href: AIAE.nav ? AIAE.nav.href('plan', { sys: sys.id, view: 'plan' }) : null,
      builtFrom: ['art-requirements', 'art-test-scenarios', 'art-architecture', 'art-data-mapping'], at: t
    };
  }
  function markPlan(sys, t) {
    sys.plan.planCreated = true;
    L().setMilestone(sys, 'plan', 'planCreated', 1);
    L().upsertArtifact(sys, artifactBase(sys, 'build-plan', t));
  }
  function drafting(sys, kind, t) {
    var a = artifactBase(sys, kind, t);
    a.status = 'drafting';
    if (!L().artifact(sys, a.id)) L().upsertArtifact(sys, a);
  }

  // Local review contracts. Reference tasks are proposals until their boundaries are reviewed.
  var clone=AIAE.util.clone;
  function current(sys){var p=sys.plan||{};return (p.versions||[]).find(function(v){return v.id===p.currentId;})||null;}
  function basis(sys){var d=AIAE.design.current(sys),payload=JSON.stringify({design:d,signoff:sys.design.signoff,cases:sys.requirements.cases,requirements:sys.requirements.items,synthetic:AIAE.syntheticData&&AIAE.syntheticData.current(sys),reviewers:sys.stageApprovers&&sys.stageApprovers.plan||sys.approvers.designReviewers}),hash=2166136261;for(var i=0;i<payload.length;i++){hash^=payload.charCodeAt(i);hash=Math.imul(hash,16777619);}return JSON.stringify({designVersion:d&&d.id,designInputs:d&&d.inputBasis,prototype:AIAE.design.latest(sys),fingerprint:(hash>>>0).toString(16)});}

  /* Task briefs describe proposed work; they do not authorize file changes or claim execution. */
  var BRIEF_REVISION=1;
  var LIBRARIES={
    api:['FastAPI','Implement typed API routes, authentication dependencies and consistent error responses.','Japan backend reference'],
    validation:['Pydantic','Validate input/output DTOs and reject invalid fields before persistence.','Japan backend reference'],
    db:['SQLAlchemy','Read and write the approved ER entities using transactions and bound parameters.','Japan backend reference'],
    migration:['Alembic','Version schema changes and provide an upgrade/rollback path.','Japan backend reference'],
    settings:['pydantic-settings','Load validated environment configuration without embedding credentials.','Japan backend reference'],
    graph:['LangGraph','Wire agent nodes, conditional transitions, checkpoints and human review interrupts.','Japan backend reference'],
    llm:['LangChain / existing MetIQ adapter','Reuse the configured model client for permitted drafting; validate structured outputs and retain evidence.','Japan backend reference; endpoint/model contract still required'],
    react:['React + React DOM','Build the approved screens with reusable components and explicit loading, empty and error states.','Japan frontend reference'],
    router:['react-router-dom','Provide protected navigation and stable links to lead and review details.','Japan frontend reference'],
    i18n:['i18next + react-i18next','Reuse Japanese and English translations and locale-aware labels.','Japan frontend reference'],
    style:['Tailwind CSS + lucide-react','Reuse the Japan app spacing, visual tokens and icon set.','Japan frontend reference'],
    vite:['Vite + ESLint','Reuse the existing frontend build and lint configuration.','Japan frontend reference'],
    hash:['bcrypt','Reuse the existing password hash/verifier; validate input against its supported password policy.','Japan backend reference'],
    jwt:['PyJWT','Verify the configured signing algorithm, issuer, audience and expiry; connect tokens to revocable sessions.','Japan backend reference'],
    files:['Python csv / json + openpyxl','Read the approved dataset; CSV/JSON use the standard library and Excel uses openpyxl.','Python standard library / Japan backend reference'],
    time:['Python datetime + zoneinfo','Use timezone-aware instants and the configured market timezone for timers and contact windows.','Python standard library'],
    secure:['Python secrets + hashlib','Create unpredictable verification/reset tokens and persist only token digests.','Python standard library'],
    unit:['Python unittest + unittest.mock','Run focused service checks with deterministic time, database fixtures and mocked external calls.','Python standard library'],
    e2e:['Playwright','Exercise the approved browser workflows and collect screenshots/traces for the tested build.','Proposed development dependency; confirm in the target repository']
  };
  function brief(scope,steps,libraries,outputs,acceptance,codeAreas,interfaces){return {scope:scope,steps:steps,libraries:libraries,outputs:outputs,acceptance:acceptance,codeAreas:codeAreas,interfaces:interfaces||[]};}
  var TASK_BRIEFS={
    'T-01':brief('Prepare an isolated application environment that can run the API, frontend and approved data store without contacting live customers.',[
      'Inspect the target repository lockfiles and the approved infrastructure diagram; reuse their runtime, database dialect and deployment conventions.',
      'Add validated settings for database connections, allowed origins, application URLs, delivery mode and approved integration endpoints. Keep credentials in the existing secret store.',
      'Create the private sandbox configuration and health/readiness checks. Default Adobe Campaign and Salesforce adapters to recorded mock responses.',
      'Apply the approved schema migrations and configure a separate test-data namespace. Fail startup when required configuration is missing.',
      'Document startup, shutdown, reset and rollback commands so another developer can reproduce the environment.'
    ],['api','settings','db','migration','vite'],['Sandbox configuration and example environment file without secrets','Health/readiness endpoints and reproducible startup commands','Mock integration adapters and reset instructions'],['The frontend and API start using the documented commands.','The sandbox uses its own data store and cannot send live email or modify production Salesforce records.','Missing required settings produce a clear startup failure.'],['config/v1/','fastapi_application.py','Frontend Vite configuration','Deployment and environment configuration'],['Approved infrastructure resources and database connection contract','Adobe Campaign and Salesforce sandbox/mock endpoints']),
    'T-02':brief('Load the exact dataset approved in Synthetic Data into the sandbox, preserving ER keys and relationships.',[
      'Read the approved dataset version, ER version, table names and recorded row counts; do not generate a replacement dataset or assume 500 leads.',
      'Map each included table and column to its approved ER entity. Convert supported dates, numbers and booleans without silently changing identifiers.',
      'Validate required values, unique keys and foreign keys before writing. Order inserts by dependencies and use a transaction for the import.',
      'Make repeated imports identifiable by dataset version so a retry cannot duplicate previously loaded records.',
      'Return per-table imported/rejected counts and row-level error details. Keep source files and raw customer details out of logs.'
    ],['files','validation','db'],['Version-aware dataset import command/service','Per-table import manifest with dataset and ER versions','Readable validation errors and sandbox reset procedure'],['Imported counts match the approved dataset for every included table.','Re-importing the same dataset does not duplicate records.','Invalid references leave the existing data unchanged or roll back the failed transaction.'],['scripts/seed_database.py or the existing dataset importer','model/database/v1/','Dataset validation and import services'],['Approved ER schema and Synthetic Data snapshot']),
    'T-03':brief('Implement lead intake that turns each permitted source record into a validated lead and preserves the source, campaign/referral attribution and enquiry details.',[
      'Define request DTOs for newsletter/quote, consultation and seminar intake using the approved data mapping; vary required fields by enquiry type.',
      'Build the intake service and source adapters for T_YEC_QUOTE_MST, T_CONSULT_REQ and T_SEMINAR_CONSULT_REQ where those sources are selected.',
      'Preserve original source IDs, timestamps, introducing-agent references and survey/MEMO values alongside the normalized lead ID.',
      'Accept consultation enquiries without an email when the approved channel contract permits a callback; never infer marketing email consent.',
      'Use source-event IDs or a stable idempotency key to handle retries. Validate and quarantine malformed rows before starting the agent workflow.',
      'Persist the intake record and initial workflow state transactionally, then return the saved lead ID and ingestion status.'
    ],['api','validation','db','graph'],['Source-specific intake DTOs and API/service handlers','Idempotent ingestion adapters and source attribution records','Initial lead/workflow state and ingestion audit events'],['Replaying the same source event creates no additional lead or intake event.','A permitted callback-only enquiry is retained with no fabricated email or opt-in.','Invalid inputs return field-level errors and do not start the agent workflow.'],['core/v1/api/lead intake routes','model/api/v1/leads.py','core/v1/services/lead intake','model/database/v1/leads.py'],['Approved source-to-ER mapping','Identity-resolution service and workflow entry point']),
    'T-04':brief('Resolve whether incoming records belong to the same person, normalize documented identity codes and retain the provenance of every merged record.',[
      'Normalize matching keys using the approved mapping. Preserve raw email/phone and gender values separately from normalized values.',
      'Apply the explicit gender-code translation from each source; keep unknown or unmapped codes unresolved rather than guessing.',
      'Look up potential matches using indexed normalized keys and enforce uniqueness at the database layer to handle concurrent requests.',
      'Route ambiguous matches to the existing identity review flow. Do not silently merge people who merely share incomplete identifiers.',
      'When a reviewer confirms a merge, combine source references and activity history without overwriting consent evidence, supplied scores or introducing-agent attribution.',
      'Write an audit entry identifying the source records, decision, actor and resulting canonical lead.'
    ],['validation','db','migration','graph'],['Identity matching and normalization service','Index/constraint migration and merge transaction','Ambiguity response and identity decision audit'],['Known duplicate source records resolve to one canonical person with both sources retained.','Unknown codes and ambiguous matches remain explicit review items.','A retry or concurrent intake cannot create duplicate canonical identities.'],['core/v1/services/agents/nodes/identity_unifier.py','model/database/v1/leads.py','alembic/versions/'],['Approved identity matching rules and source code dictionary','Identity review decision contract']),
    'T-05':brief('Enforce current consent and channel/purpose permissions at every contact boundary, including queued messages and advisor callbacks.',[
      'Represent consent evidence with channel, purpose, status, recorded time and source. Treat missing evidence as unknown rather than granted.',
      'Create one reusable permission check used before drafting/queuing, before dispatch and before callback handoff.',
      'Implement withdrawal/unsubscribe handling that records the new preference and cancels pending messages for the affected purpose and channel.',
      'Re-read current permission immediately before dispatch so a message queued before withdrawal cannot still be sent.',
      'Return a stable hold reason and audit event when contact is blocked. Keep callback permission separate from marketing email permission.',
      'Expose the latest permission state to the lead detail and review screens without displaying secrets or excessive personal data.'
    ],['api','validation','db','graph'],['Shared consent/purpose policy service','Preference update and unsubscribe handlers','Pending-message cancellation and permission hold events'],['Missing, denied or withdrawn email consent prevents both queuing and dispatch.','Withdrawal stops pending messages and is honored on a worker retry.','Callback permission does not automatically grant marketing email permission.'],['Consent models and API DTOs','core/v1/services/agents/nodes/send_engine.py','Workflow permission checks','Lead preference screens'],['Approved consent/contact rules','Campaign unsubscribe callback and message outbox']),
    'T-06':brief('Implement the approved Japan journey/scenario routing and connect agent decisions to persistent workflow state and human review gates.',[
      'Translate the approved survey/age/MEMO routing rules into a versioned deterministic decision function; keep the original input values for traceability.',
      'Wire the reference LangGraph flow from identity and persona classification into strategy, writing, review, dispatch and handoff nodes.',
      'Implement G2 review for the documented confidence and scenario conditions; persist the proposed classification and resume only from an explicit reviewer decision.',
      'Keep the direct consultation path separate from the email path; a permitted enquiry without email must not wait for an email draft.',
      'Persist G1 content-review decisions before any A6 dispatch. Route G3 revival, G4 advisor acceptance and G5 priority decisions through their respective task services rather than bypassing a human gate.',
      'Apply the approved model adapter, permitted input fields, PII redaction, structured-output validation, timeouts and retry limits. Keep consent and routing decisions deterministic and record redacted traces.',
      'Use the approved checkpoint store and stable lead/run IDs so restarts cannot repeat external effects or lose a waiting review.',
      'Record rule version, input references, selected route and decision reason. Apply a default route only where the approved rules explicitly define one.'
    ],['graph','validation','db','llm'],['Versioned routing function and connected agent graph','Checkpointed workflow state and G2 pause/resume handlers','Route explanations and invalid/unresolved-input responses'],['Each lead has one current route and a recorded reason tied to the applied rule version.','A waiting human gate survives a restart and resumes once for the recorded decision.','A permitted callback-only consultation follows the approved handoff route without requiring email.'],['core/v1/services/agents/graph.py','core/v1/services/agents/state.py','core/v1/services/agents/rules/scenario_rules.py','core/v1/services/agents/nodes/persona_classifier.py'],['Approved scenario rules and AI architecture','MetIQ input/output contract and checkpoint provider']),
    'T-07':brief('Implement durable follow-up scheduling that applies the approved timezone, quiet hours, contact limits and dormant-lead rules before each dispatch.',[
      'Store due times as timezone-aware instants and evaluate contact windows in Asia/Tokyo for Japan; load the actual window and limits from approved runtime settings.',
      'Create persistent timer/outbox records keyed by lead, message and cadence step. Use the approved scheduler trigger instead of in-process sleep loops.',
      'Before releasing a due message, recheck consent, current workflow state, review approval and the contact count.',
      'Move messages falling in quiet hours to the next permitted instant. Atomically claim due work so concurrent workers cannot dispatch it twice.',
      'Respect the approved follow-up cap and skip completed survey reminders. Enter dormancy/revival only under the confirmed inactivity and G3 rules.',
      'Record scheduling, holds, cancellation, retry and delivery outcomes; do not increase the completed-contact count for a failed send.'
    ],['time','db','graph','settings'],['Persistent cadence/timer service and worker entry point','Outbox idempotency, retry and cancellation handling','Contact-window explanations in workflow activity'],['Messages due in a blocked window remain held until the next permitted time.','Withdrawal, a failed human gate or the contact cap prevents release even after a worker retry.','Restarts and concurrent workers do not duplicate a send or lose due work.'],['core/v1/services/agents/utils/timer_utils.py','core/v1/services/schedulers/','model/database/v1/workflow_timers.py','model/database/v1/email_outbox.py'],['Approved contact rules and runtime settings','G1/G3 review decisions and Campaign delivery adapter']),
    'T-08':brief('Consume the approved supplied priority score and its explanation unchanged, then apply only the confirmed routing threshold and human override policy.',[
      'Define a score-input DTO containing the supplied value, source reference, effective timestamp and available explanation.',
      'Persist the received value and provenance as a snapshot. Never train a model, recalculate the score from engagement or invent a missing value.',
      'Evaluate the approved threshold and direct-consultation conditions using the stored score snapshot.',
      'Implement G5 for the documented borderline conditions: a reviewer may choose handoff or continued lead management while the supplied score remains unchanged.',
      'If a score is missing or outdated, record a data hold with the source dependency instead of adding a separate manual score-entry review.',
      'Expose the exact supplied value, explanation and route reason to advisor screens and handoff payloads.'
    ],['validation','db','graph'],['Supplied-score adapter and provenance model','Deterministic priority route and G5 decision handler','Score explanation DTO for lead detail and handoff'],['The value displayed, stored and handed off matches the supplied source value.','G5 changes the route without altering or replacing the score.','Missing scores remain unknown and are never fabricated or manually recalculated.'],['Supplied-score ingestion adapter','core/v1/services/agents/rules/scoring_rules.py','core/v1/services/agents/nodes/hitl_gates.py','Lead detail score DTO'],['Approved supplied-score extract/API contract','Priority threshold and G5 route decision contract']),
    'T-09':brief('Prepare an advisor-ready lead handoff, record the G4 decision and submit an idempotent handoff to the approved Salesforce sandbox or mock adapter.',[
      'Check the approved handoff conditions, current contact permission and lead identity before assembling the brief.',
      'Populate the confirmed summary fields from saved lead, survey/MEMO, engagement and supplied-score records; mark missing optional values explicitly.',
      'Use A9 to prepare a grounded needs brief and preserve its evidence; never treat model-generated text as a verified customer fact.',
      'Implement G4 acceptance/hold/rejection and advisor allocation using region, language, skills and capacity rules.',
      'Send the approved payload through the existing integration client using a stable handoff key, configured timeout and bounded retries; record failures without claiming delivery.',
      'Persist external acknowledgement, advisor assignment and follow-up deadline. Keep first contact, application and actual policy sale as separate outcomes.'
    ],['api','validation','db','graph','llm','time'],['Structured handoff DTO and grounded advisor brief','G4 decision/allocation service and Salesforce adapter','Acknowledgement, failure/retry and follow-up status records'],['A retry cannot create a second handoff for the same approved decision.','Only an eligible advisor receives an accepted assignment; failed delivery remains visible.','A handoff acknowledgement is never counted as a completed consultation or policy sale.'],['core/v1/services/agents/nodes/sales_handoff.py','model/database/v1/sales_handoffs.py','Advisor allocation service','Salesforce sandbox/mock adapter'],['Confirmed summary field mapping and Salesforce API contract','G4 reviewer decision and advisor capacity data']),
    'T-10':brief('Build the clean Japan lead queue and detailed lead workspace from the approved interactive prototype, connected to real application APIs.',[
      'Reuse the reference React layout, navigation, Japanese typography, spacing and icons; use the approved prototype as the screen specification.',
      'Implement lead queue search, filtering, pagination and stable links to each lead. Show supplied scores and statuses returned by the API.',
      'Build lead detail sections for profile, source/consent evidence, current status, connected agent progress, activity and communication history.',
      'Connect G1–G5 review entry points, advisor allocation and first-contact actions to their API DTOs; use centered maximizable detail modals where specified.',
      'Add request cancellation, loading, empty, validation-error and retry states; refresh affected records after successful actions without losing the selected lead.',
      'Protect routes/actions using server-validated permissions and verify keyboard focus, modal behavior, mobile layout and Japanese/English text.'
    ],['react','router','i18n','style','vite'],['Reusable queue, lead detail and review components','Typed/mapped API service calls and navigation links','Responsive loading/error/empty states and accessible modal behavior'],['Queue links open the correct lead and retain active filters on return.','Displayed score, consent, workflow and handoff state come from API records.','Key actions work on desktop and mobile with keyboard access and visible error handling.'],['src/pages/ lead queue and lead detail','src/components/ shared cards and modal','src/services/leadsApi.js','src/services/hitlApi.js','src/i18n/'],['Approved interactive prototype and API response contracts','Authenticated current-user/session state']),
    'T-11':brief('Configure a task-wise pull request workflow that checks the exact candidate commit before merging it into development.',[
      'Create a task branch from the approved development base and associate its commits and pull request with the planned task and requirement IDs.',
      'Reuse the existing dependency lockfiles and pipeline definition; run lint, compilation and the approved automated checks in a clean job.',
      'Connect configured secret/dependency/security scanning and independent code review, recording their actual outcomes for the same commit.',
      'Keep failed checks on the same task branch for correction and rerun; do not mark skipped or unavailable checks as passed.',
      'Allow the merge only after branch protection and the configured review policy succeed. Use the approved automation identity and token reference.',
      'Store the PR URL, commit, check evidence and merge result so full-application regression can identify the exact integrated version.'
    ],['vite','unit'],['Task PR and protected-branch pipeline configuration','Check results and independent review references','Merge record linking task, requirements and candidate commit'],['A failing or missing required check prevents the merge.','The recorded checks and review refer to the same commit that is merged.','The integrated branch is development and failed work stays on its task branch.'],['Existing CI pipeline definition','Repository branch protection configuration','Task PR metadata and evidence manifest'],['GitHub PAT / approved repository automation credential reference','Configured CI scanners and reviewer policy']),
    'T-12':brief('Implement an append-only decision trail and compare the approved Japan baseline outputs against the exact candidate build.',[
      'Define an audit event containing lead/run ID, action, rule/configuration version, source references, actor, timestamp and outcome.',
      'Emit events for ingestion, classification, consent holds, review decisions, schedule/send transitions and advisor handoffs.',
      'Persist decision events transactionally with state changes or through the approved outbox so failures do not produce contradictory records.',
      'Apply field redaction and authorized access to audit views; keep model prompts, tokens and unnecessary personal data out of general logs.',
      'Run the approved baseline comparisons using the saved dataset and candidate commit; report actual differences with input and output references.',
      'Expose a readable timeline and an export manifest that can be traced back to the version used.'
    ],['db','validation','time','unit'],['Decision-event model and append-only write service','Lead activity timeline/export DTO','Version-bound comparison results and difference report'],['Every externally relevant state change has a traceable decision event.','A failed transaction cannot leave an audit event claiming a successful send or handoff.','Comparison results identify the dataset, baseline and exact tested commit.'],['core/v1/services/agents/utils/audit_utils.py','Decision-event database model','Activity API and export service','Baseline comparison runner'],['Approved audit data fields and retention/access configuration','Saved Japan baseline and approved comparison inputs']),
    'T-13':brief('Execute the approved application checks against the integrated candidate and package reproducible evidence for application testing and handover.',[
      'Resolve the candidate commit, approved dataset version and current approved check IDs before execution.',
      'Start the sandbox from its documented configuration and restore a known dataset state for a reproducible run.',
      'Run the existing service checks and browser workflows, using mocks for external delivery when the approved environment requires them.',
      'Capture actual pass/fail/error results, timings, relevant logs, screenshots and traces; distinguish checks that were not run.',
      'Link failures to affected requirements/tasks and rerun after fixes against the new candidate commit.',
      'Produce an evidence index with file hashes, environment, dataset and commit references for Application Testing and Handover.'
    ],['unit','e2e','files'],['Execution runner configuration for the approved checks','Actual result files and screenshot/trace evidence','Evidence index bound to dataset, environment and candidate version'],['Evidence identifies the exact candidate and approved dataset used.','Failed, blocked or unexecuted checks remain distinguishable from passed checks.','Reruns preserve the earlier result history and identify the corrected commit.'],['Existing service-check suite','Browser workflow automation','Evidence manifest/export scripts'],['Approved check IDs and full-application candidate','Application Testing & Handover evidence contract']),
    'T-14':brief('Package the integrated application and its evidence so the business and technical team can install it, operate it and perform UAT.',[
      'Collect the final candidate reference, build artifacts, schema migration order and dependency lockfiles.',
      'Write setup, configuration, rollback and operations instructions using secret references rather than credential values.',
      'Include a business UAT sheet with requirement links, steps and expected outcomes; leave actual results and business decisions for the UAT team.',
      'Attach approved dataset/evidence references, known limitations and unresolved integration dependencies.',
      'Perform a clean-install walkthrough in the permitted environment and record the handover package version.',
      'Record the receiving team and handover acknowledgement separately from formal UAT acceptance and policy-sale outcomes.'
    ],['files'],['Versioned handover pack and operations/runbook documents','Business UAT sheet with empty actual-result/sign-off fields','Clean-install walkthrough and candidate/evidence references'],['A receiving developer can follow the recorded setup and rollback instructions.','The pack includes dependency locks, migrations, approved data and evidence references.','No unperformed business UAT result or acceptance is prefilled as passed.'],['Deployment and installation documentation','Operations and rollback runbook','Handover manifest and Business UAT sheet'],['Final candidate artifacts and actual evidence','Receiving team UAT environment and acceptance process']),
    'T-AUTH-01':brief('Build account registration and email verification using the existing email/password authentication service and the approved user/role ER model.',[
      'Implement the registration form and request DTO for name, normalized email and password, with matching client/server validation.',
      'Enforce uniqueness using a database constraint and handle concurrent registration without creating duplicate accounts.',
      'Hash the password with the existing bcrypt verifier and store only the hash; never return password fields in API responses or logs.',
      'Generate a random email-verification token, save its digest and expiry, and deliver the link through the approved transactional-email adapter.',
      'Activate the account only after an unused valid token is confirmed. Keep expired, reused and unknown tokens rejected with safe responses.',
      'Assign only the approved initial role and provide clear success, validation, duplicate and delivery-failure states.'
    ],['react','api','validation','db','migration','hash','secure'],['Registration UI/API and unique-user constraint','Password hash storage and verification-token lifecycle','Transactional verification-email adapter'],['Registration never persists or logs a plaintext password.','A duplicate email cannot create a second account, including concurrent submissions.','Expired or reused verification tokens cannot activate an account.'],['src/pages/ registration form','src/services/authApi.js','core/v1/services/authentication/authentication.py','model/database/v1/users.py','Verification token model'],['Approved user/role ER fields and password policy','Transactional email endpoint and application verification URL']),
    'T-AUTH-02':brief('Implement email/password sign-in with protected sessions and consistent access checks across the frontend and API.',[
      'Connect the sign-in form to the existing authentication service; normalize email and verify the stored password hash.',
      'Rate limit failed attempts and return a generic invalid-credentials response without disclosing whether the email exists.',
      'Create a revocable session and issue/verify tokens using the configured signing algorithm, issuer, audience and expiry.',
      'Store browser credentials using the approved session mechanism; if cookies are used, apply secure cookie settings and CSRF protection.',
      'Add a shared current-user dependency to protected API routes and a frontend route guard; enforce permissions on the server.',
      'Handle session expiry and unauthorized responses consistently, returning the user to sign-in without exposing protected data.'
    ],['react','router','api','validation','hash','jwt','db'],['Sign-in UI and authentication endpoint','Session/token validation and current-user dependency','Protected route/API guards and failed-login controls'],['Incorrect credentials return a safe response and repeated failures are limited.','Expired, invalid or revoked credentials cannot access protected APIs.','Successful sign-in grants only the current user’s authorized permissions.'],['src/pages/ sign-in','src/services/authApi.js','core/v1/services/authentication/authentication.py','utils/v1/jwt_utils.py','Session model and current-user dependency'],['Approved session storage, signing-key reference and expiry policy','User/role records and protected API routes']),
    'T-AUTH-03':brief('Implement sign-out that revokes server-side access and removes the signed-in state from every protected screen.',[
      'Add an authenticated logout operation that revokes the current session and any refresh credential associated with it.',
      'Make API authentication consult session revocation or the approved denylist; clearing browser state alone is insufficient.',
      'Clear the permitted browser credentials and in-memory user/lead caches, then return to sign-in.',
      'Ensure expired sessions and repeated logout requests are handled safely and idempotently.',
      'Enforce permissions for direct URLs and every protected API action after logout, including another browser tab.'
    ],['react','router','api','jwt','db'],['Logout endpoint and session revocation handling','Frontend sign-out action and sensitive-cache clearing','Post-logout API/route access checks'],['Reusing the old session after logout cannot call a protected API.','Back navigation and another tab do not expose cached protected data.','A repeated logout is safe and does not restore access.'],['src/services/authApi.js','src/App.jsx route guard','Authentication API and session service','Session/revocation model'],['Current session identifier and approved revocation mechanism']),
    'T-AUTH-04':brief('Build a password-reset flow with expiring single-use links, safe account responses and revocation of existing sessions.',[
      'Implement request-reset and reset-password forms with matching request DTO validation.',
      'Always return the same acknowledgement for a reset request, regardless of whether the account exists; limit repeated requests.',
      'Create a cryptographically random token, persist only its digest and expiry, and send a link through the configured email adapter.',
      'On reset, atomically consume a valid unused token and update the password hash using the approved password policy.',
      'Revoke existing sessions and outstanding reset tokens after a successful reset; reject expired, replayed or invalid links.',
      'Show a clear success/error state without displaying the reset token in logs or leaking account details.'
    ],['react','api','validation','hash','secure','db'],['Reset-request and password-reset UI/API','Hashed reset-token model and transactional consumption','Password update and session revocation audit events'],['Reset requests do not reveal whether an email is registered.','A reset link works once before expiry and cannot be replayed.','Old passwords and previously active sessions no longer grant access after reset.'],['src/pages/ password reset forms','src/services/authApi.js','Authentication/reset service','Reset-token and session models'],['Approved reset-token expiry and transactional email contract'])
  };
  function taskDetails(sys,t){
    var spec=TASK_BRIEFS[t.id],requirements=(sys.requirements&&sys.requirements.items||[]).filter(function(r){return !r.removed&&(t.reqs||[]).includes(r.id);});
    if(sys.market==='JP'&&AIAE.japanReference&&AIAE.japanReference.taskBriefs[t.id]){
      var japanBrief=AIAE.japanReference.taskBriefs[t.id];
      spec=brief(t.detail,japanBrief.steps,japanBrief.libraries,japanBrief.outputs,requirements.map(function(r){return r.acceptance;}),japanBrief.codeAreas,['Approved Japan requirements and clarification answers','Approved ER schema, architecture and source contracts']);
    }
    if(sys.market==='IN'&&t.id==='T-08')spec=brief('Select the approved language and channel template for each lead without sending unreviewed or unconsented content.',['Read the saved language preference and allowed contact channel.','Resolve the approved English/Hindi template and validate all required variables.','Prepare content through the existing writer and G1 review path; hold unsupported language or missing template cases.','Queue only reviewed content and recheck purpose/channel permission at dispatch.'],['i18n','validation','graph','db'],['Language-aware template resolver','Variable validation and review-to-outbox mapping'],['Every queued message uses a permitted channel and approved language template.','Missing templates or variables create a visible hold instead of guessed text.'],['Template service','Content strategy/writer nodes','Message outbox'],['Approved channel/language templates']);
    if(!spec)spec=brief(t.description||t.detail||t.title,['Implement '+t.title+' for the linked requirements and their recorded acceptance criteria.','Identify the existing service/component and preserve its API and data contracts.','Validate inputs, persist changes transactionally where needed, and return explicit success or failure states.','Handle the recorded dependencies before enabling the new operation.','Document the outputs and any unresolved repository or integration decisions.'],t.owner==='frontend'||t.owner&&t.owner.id==='frontend'?['react','router','validation']:['api','validation','db'],['Implementation of '+t.title,'Updated interface/data definitions and error handling'],requirements.map(function(r){return r.acceptance;}).filter(Boolean),['Existing component or service for '+t.title],['Linked requirement and approved architecture contracts']);
    var out=clone(spec),design=AIAE.design.current(sys),dataset=AIAE.syntheticData&&AIAE.syntheticData.current(sys);
    out.revision=BRIEF_REVISION;out.libraries=spec.libraries.map(function(id){var l=LIBRARIES[id];return {name:l[0],purpose:l[1],source:l[2]};});out.requirements=clone(requirements.map(function(r){return {id:r.id,title:r.title,statement:r.statement||'',acceptance:r.acceptance||''};}));
    out.basis={architectureVersion:design&&design.id||null,datasetVersion:dataset&&dataset.id||null};
    out.note='Implementation proposal based on the linked requirements and Japan reference stack. Reuse target-repository lockfile versions. Confirm proposed code paths, integration contracts and any additional dependencies against the approved Solution Design.';
    if(sys.market==='IN'){
      out.steps=out.steps.map(function(line){return line.replace('Asia/Tokyo for Japan','Asia/Kolkata for India').replace('approved Japan journey/scenario','approved journey/scenario');});
      if(t.id==='T-03'){out.scope='Implement intake for the approved web and campaign lead sources, preserving contact preferences and attribution.';out.steps[1]='Build the approved web/campaign source adapters for lead_id, full_name, email, phone_e164 and channel_pref; include only sources selected in Data Design.';}
      if(t.id==='T-04')out.steps[1]='Normalize phone_e164 and email under the approved matching rules; preserve original values and hold ambiguous matches.';
      if(t.id==='T-09'){out.scope='Preserve the supplied priority score and hand off eligible leads using the approved sales destination contract.';out.steps[0]='Read the supplied score unchanged and evaluate the approved threshold or explicit consultation request; never calculate a replacement score.';}
    }
    if(t.id==='T-02'&&dataset)out.inputs=Object.keys(dataset.tables||{}).map(function(id){return id+': '+dataset.tables[id].length+' approved records (dataset v'+dataset.id+')';});
    return out;
  }
  function detailedTasks(sys,list){return list.map(function(t){var item=clone(t);item.implementation=taskDetails(sys,t);if(t.id==='T-02'&&/^Load (500 sample Japanese leads|sample Indian leads)$/.test(item.title))item.title='Load the approved ER-based test dataset';return item;});}
  function hasTaskDetails(v){return !!(v&&v.tasks.every(function(t){return t.implementation&&t.implementation.revision===BRIEF_REVISION;}));}

  function ready(sys){return !AIAE.preview&&AIAE.design.currentSignoff(sys)&&AIAE.requirementsModel.currentCasesApproval(sys)&&AIAE.syntheticData&&AIAE.syntheticData.currentApproval(sys)&&AIAE.workflow.currentPrototypeApproval(sys);}
  function actor(sys,by){var session=AIAE.store.get().session;return !!(session&&session.userId===by&&AIAE.person(by)&&(AIAE.prototypeApprovalsOpen || [].concat(sys.stageApprovers&&sys.stageApprovers.plan||sys.approvers.designReviewers||[]).indexOf(by)>=0));}
  function options(sys){var v=current(sys);return {projectId:sys.id,version:v&&v.id,basis:basis(sys),by:AIAE.store.get().session.userId};}
  function guard(sys,o){var n=options(sys);return AIAE.preview||!o||o.projectId!==sys.id||!actor(sys,o.by)?'Only the actual configured Plan reviewer may record this decision.':o.version!==n.version||o.basis!==n.basis?'Plan or inputs changed. Reload the current version.':!AIAE.prototypeApprovalsOpen&&!ready(sys)?'Current architecture, test cases, test data and interactive preview approvals are required.':null;}
  function invalidate(sys){(AIAE.GATE_ORDER||[]).slice((AIAE.GATE_ORDER||[]).indexOf('plan')+1).forEach(function(k){var gate=sys.gates[k];if(gate&&['approved','awaiting'].indexOf(gate.status)>=0){gate.status='invalidated';gate.signoffs={};gate.approvedBy=null;gate.approvedAt=null;}});var g=sys.gates.plan;g.status='ready';g.signoffs={};g.approvedBy=null;g.approvedAt=null;sys.plan.approval=null;}
  function append(sys,tasks){var p=sys.plan;p.versions=p.versions||[];var v={id:p.versions.length+1,at:Date.now(),by:AIAE.store.get().session.userId,basis:basis(sys),tasks:clone(tasks)};p.versions.push(v);p.currentId=v.id;p.planCreated=true;L().setMilestone(sys,'plan','planCreated',1);invalidate(sys);return v;}
  function prepare(sys){if(!ready(sys))return {ok:false,reason:'Current architecture, test cases, test data and interactive preview approvals are required.'};var v=current(sys);if(v&&v.basis===basis(sys)){if(hasTaskDetails(v))return {ok:true};var prior=sys.plan.approval;if(prior)(sys.plan.approvalHistory||(sys.plan.approvalHistory=[])).push(clone(prior));append(sys,detailedTasks(sys,v.tasks));return {ok:true};}append(sys,draftTasks(sys));return {ok:true};}
  function draftTasks(sys){var reqs=sys.requirements.items.map(function(r){return r.id;});var tasks=(AIAE.content(sys,'plan').tasks||[]).filter(function(t){return t.reqs.some(function(r){return reqs.indexOf(r)>=0;});}).map(function(t){var item=clone(t);item.reqs=item.reqs.filter(function(r){return reqs.indexOf(r)>=0;});item.owner=typeof item.owner==='object'?item.owner.id:item.owner;item.estimate=parseFloat(item.estimate)||0;item.contract={files:[],baseline:'',interfaces:'',outputs:'',checks:'',reviews:'',testIds:[]};return item;});
    var auth=sys.requirements.items.find(function(r){return !r.removed&&r.flowStage==='authentication';});
    if(auth){[
      ['T-AUTH-01','Implement account registration and email verification',[],'Create a unique account, validate registration input, verify email ownership and store only password hashes.'],
      ['T-AUTH-02','Implement email/password sign-in and protected sessions',['T-AUTH-01'],'Validate credentials, rate limit failures, enforce session expiry and protect application routes and APIs.'],
      ['T-AUTH-03','Implement sign-out and access checks',['T-AUTH-02'],'Invalidate the session on sign-out and enforce assigned permissions for every protected action.'],
      ['T-AUTH-04','Implement password reset',['T-AUTH-02'],'Issue expiring single-use reset links; reject used or expired tokens and invalidate sessions after reset.']
    ].forEach(function(row){var item=task(row[0],2,row[1],{type:'agent',id:'coding'},[auth.id],[],'3 h',row[2],row[3],row[3]);item.checkSuites=[({'T-AUTH-01':'auth-register','T-AUTH-02':'auth-signin','T-AUTH-03':'auth-signout','T-AUTH-04':'auth-reset'})[row[0]]];item.owner='coding';item.estimate=3;item.contract={files:[],baseline:'',interfaces:'',outputs:'',checks:'',reviews:'',testIds:[]};tasks.push(item);});}
    return detailedTasks(sys,tasks);}
  function preview(sys){return AIAE.preview?{id:'sample',tasks:draftTasks(sys)}:null;}

  function caseIds(sys,reqs){var v=AIAE.requirementsModel.latestCaseVersion(sys),ids=[];(v&&v.groups||[]).forEach(function(g){if(reqs.indexOf(g.reqId)<0)return;(g.scenarios||[]).forEach(function(s){(s.cases||[]).forEach(function(c){if(c.applicability!=='excluded')ids.push(c.testId);});});});return ids;}
  function pathOK(p){return typeof p==='string'&&p.indexOf(String.fromCharCode(92))<0&&!!p.trim()&&!/^[/\\]|^[a-z]+:/i.test(p)&&p.split(/[\\/]/).every(function(s){return s&&s!=='.'&&s!=='..';})&&!/[\s*?<>|]/.test(p);}
  function reasons(sys){var out=[],v=current(sys);if(AIAE.prototypeApprovalsOpen)return v?out:['Prepare a current Plan draft.'];if(!ready(sys))out.push('Current architecture, test cases, test data and interactive preview approvals are required.');if(!v)return out.concat('Prepare a current Plan draft.');if(v.basis!==basis(sys))out.push('Inputs changed. Refresh the Plan draft.');if(!v.tasks.length)out.push('No tasks cover the current requirements.');if(AIAE.prototypeApprovalsOpen)return out;var ids=v.tasks.map(function(t){return t.id;});var reaches=function(id,wanted,seen){if(id===wanted)return true;if(seen.indexOf(id)>=0)return false;var t=v.tasks.find(function(t){return t.id===id;});return !!t&&(t.deps||[]).some(function(d){return reaches(d,wanted,seen.concat(id));});};
    v.tasks.forEach(function(t){var c=t.contract||{},allowed=caseIds(sys,t.reqs);if(!t.owner||!Number.isFinite(t.estimate)||t.estimate<=0)out.push(t.id+': record an owner and positive estimate.');if(!c.files||!c.files.length||c.files.some(function(p){return !pathOK(p);}))out.push(t.id+': record explicit relative permitted files.');['baseline','interfaces','outputs','checks','reviews'].forEach(function(k){if(!String(c[k]||'').trim())out.push(t.id+': record '+k+'.');});if(!c.testIds||!c.testIds.length||c.testIds.some(function(id){return allowed.indexOf(id)<0;}))out.push(t.id+': link current approved cases.');(t.deps||[]).forEach(function(d){if(ids.indexOf(d)<0||reaches(d,t.id,[]))out.push(t.id+': resolve missing or cyclic dependency '+d+'.');});});
    sys.requirements.items.forEach(function(r){if(!v.tasks.some(function(t){return t.reqs.indexOf(r.id)>=0&&caseIds(sys,[r.id]).some(function(id){return (t.contract.testIds||[]).indexOf(id)>=0;});}))out.push(r.id+': no task links this requirement to an approved case.');});
    v.tasks.forEach(function(a,i){v.tasks.slice(i+1).forEach(function(b){if((a.contract.files||[]).some(function(p){return (b.contract.files||[]).indexOf(p)>=0;})&&!reaches(a.id,b.id,[])&&!reaches(b.id,a.id,[]))out.push(a.id+' / '+b.id+': order tasks that edit shared files.');});});return out;
  }
  function save(sys,id,patch,o){var error=guard(sys,o),v=current(sys);if(error)return {ok:false,reason:error};if(!v)return {ok:false,reason:'Prepare the Plan first.'};var tasks=clone(v.tasks),t=tasks.find(function(t){return t.id===id;});if(!t)return {ok:false,reason:'Unknown task.'};if(!patch||!Array.isArray(patch.files)||!Array.isArray(patch.deps)||!Array.isArray(patch.testIds))return {ok:false,reason:'Supply a complete task contract.'};if(!patch.files.every(pathOK))return {ok:false,reason:'Use explicit relative file paths; no wildcards or traversal.'};t.owner=String(patch.owner||'').trim();t.estimate=Number(patch.estimate);t.deps=patch.deps;t.contract={files:patch.files,baseline:patch.baseline,interfaces:patch.interfaces,outputs:patch.outputs,checks:patch.checks,reviews:patch.reviews,testIds:patch.testIds};append(sys,tasks);return {ok:true};}
  function approvalCurrent(sys){var v=current(sys),a=sys.plan&&sys.plan.approval;return !!(v&&a&&a.version===v.id&&a.snapshot===JSON.stringify(v)&&actorForRecord(sys,a.by)&&!reasons(sys).length);}
  function actorForRecord(sys,by){return !!AIAE.person(by)&&(AIAE.prototypeApprovalsOpen || [].concat(sys.stageApprovers&&sys.stageApprovers.plan||sys.approvers.designReviewers||[]).indexOf(by)>=0);}
  function finish(sys,o){var error=guard(sys,o);if(error)return {ok:false,reason:error};var holds=reasons(sys);if(holds.length)return {ok:false,reason:holds[0]};if(approvalCurrent(sys))return {ok:false,reason:'Already approved.'};var previous=sys.plan.approval;sys.plan.approval={version:o.version,by:o.by,at:Date.now(),snapshot:JSON.stringify(current(sys))};var result;try{result=AIAE.lifecycle.approve(sys,'plan',{by:o.by,role:'designReviewers',planVersion:o.version,planBasis:o.basis});}catch(error){sys.plan.approval=previous;throw error;}if(!result.ok||!result.approved)sys.plan.approval=previous;return result;}
  function useVersion(sys,version) {
    var error = guard(sys,options(sys));
    if (error) return {ok:false,reason:error};
    if (version.basis !== basis(sys)) return {ok:false,reason:'This plan uses different approved inputs. Review the latest plan or request changes to it.'};
    var prior = sys.plan.approval;
    if (prior) (sys.plan.approvalHistory ||= []).push(clone(prior));
    return {ok:true,version:append(sys,version.tasks)};
  }
  AIAE.planModel={preview:preview,current:current,options:options,ready:ready,basis:basis,prepare:prepare,save:save,reasons:reasons,guard:guard,caseIds:caseIds,currentApproval:approvalCurrent,finish:finish,taskDetails:taskDetails,hasTaskDetails:hasTaskDetails,useVersion:useVersion};

  /* ================================================================ jobs */
  function stepsFrom(list, agent) {
    var ms = [900, 1300, 1100, 1500, 1000, 1200];
    return (list || []).map(function (label, i) { return { id: 's' + (i + 1), label: label, ms: ms[i % ms.length], agent: agent }; });
  }
  AIAE.defineJob('plan.planning', {
    agent: 'planning', title: 'Planning agent: build plan',
    steps: function (sys, c) { return stepsFrom((c.jobSteps || {}).planning, 'planning'); },
    canStart: ready,
    signature: basis,
    onStep: function (sys, step, i) { if (i === 0 && ready(sys)) drafting(sys, 'build-plan', Date.now()); },
    complete: function (sys) { if(prepare(sys).ok)markPlan(sys, Date.now()); }
  });
  AIAE.defineJob('plan.revise', {agent:'planning',title:'Review task contracts',canStart:function(){return false;},steps:function(){return [];},complete:function(){}});

  /* ================================================================ checkpoints */
  AIAE.onCheckpoint('plan.ready', function (sys) {
    if (!sys.plan) sys.plan = { planCreated: false, comments: {}, changedSince: false, revisions: 0 };
  });
  AIAE.onCheckpoint('plan.running', function (sys, content, market, t) {
    drafting(sys, 'build-plan', t);
  });
  AIAE.onCheckpoint('plan.review', function (sys, content, market, t) {
    markPlan(sys, t);
  });
  AIAE.onCheckpoint('plan.approved', function (sys, content, market, t) {
    markPlan(sys, t);
    var g = sys.gates.plan;
    var a = L().artifact(sys, 'art-build-plan');
    if (a) { a.status = 'approved'; a.approvedBy = g.approvedBy; a.approvedAt = g.approvedAt || t; }
  });

  AIAE.defineStageView('plan', function (sys) {
    if (!sys || !sys.plan) return null;
    return 'plan';
  });
})();
