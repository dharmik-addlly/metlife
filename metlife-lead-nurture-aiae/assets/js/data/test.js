/* AIAE Lead Nurturing — data/test.js. Owner: package B6.
 * Test stage: scenario content (Japan hero + India library), the sys.test slice, checkpoint hooks, simulated jobs
 * (test.run, test.fix, test.evidence) and a small helper library (AIAE.testLib) shared with pages/test.js and pages/uat.js.
 * Data file rule: registration helpers only, no DOM. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;

  /* ------------------------------------------------------------------ content: Japan hero */
  function sc(id, req, question, expected, observed, counter, extra) {
    return Object.assign({ id: id, req: req, question: question, expected: expected, observed: observed, counter: counter }, extra || {});
  }
  var JP_SCENARIOS = [
    sc('SC-01', 'REQ-01', 'Is a person who signs up twice stored only once?', 'One lead record that keeps both sign-up sources', '38 repeat sign-ups merged into 38 leads, with both sources kept', '500 leads checked · 38 duplicates merged'),
    sc('SC-02', 'REQ-01', 'Is a consultation request without an email kept for an advisor?', 'Kept and queued for advisor follow-up', '12 requests without an email kept; all 12 queued for advisors', '12 requests without email · 0 dropped'),
    sc('SC-03', 'REQ-01', 'Are the M/F and 0/1 gender codes turned into one code?', 'Every lead uses one gender code', '500 of 500 leads use one code', '2 code sets · 0 left unmapped'),
    sc('SC-04', 'REQ-02', 'Does every opted-in lead get the welcome email?', 'Every lead with opt-in gets the welcome email', '374 of 374 opted-in leads got the welcome email', '374 opted in · 0 held back',
      { failObserved: '4 opted-in leads got no welcome email (opt-in stored as ‘Y’)', failCounter: '374 opted in · 4 held back' }),
    sc('SC-05', 'REQ-02', 'Is any email sent without opt-in?', 'No email for a lead whose opt-in is 0 or missing', '0 emails queued for 126 leads without opt-in', '500 leads checked · 0 sent without opt-in'),
    sc('SC-06', 'REQ-02', 'Does withdrawing opt-in stop every email?', 'All email stops from the moment of withdrawal', '9 withdrawals; 0 emails sent after any of them', '9 withdrawals · 0 emails after'),
    sc('SC-07', 'REQ-03', 'Does a life-event answer route the lead to the right journey?', 'The journey matches the life-event answer and age band', '41 of 41 life-event leads in the matching journey', '41 leads routed · 0 mismatches'),
    sc('SC-08', 'REQ-03', 'Do leads with missing survey answers get the default journey?', 'Blank answers go to the email newsletter subscriber journey', '57 leads with blank answers in the subscriber journey', '57 blank surveys · 0 unrouted'),
    sc('SC-09', 'REQ-03', 'Do seminar applicants get the seminar journey?', 'Every seminar applicant lands in the seminar journey', '33 of 33 applicants in the seminar journey', '33 applicants · 0 mismatches'),
    sc('SC-10', 'REQ-04', 'Is email due at 22:30 JST held until 08:00 JST?', 'Held during quiet hours 21:00–08:00 JST (proposed)', '64 emails held overnight; all sent from 08:00 JST', '64 held · 0 quiet-hour sends'),
    sc('SC-11', 'REQ-04', 'Is a 4th follow-up ever sent?', 'At most 3 follow-ups per lead', 'Highest count per lead: 3; no 4th follow-up', '1,131 follow-ups · 0 over the limit'),
    sc('SC-12', 'REQ-04', 'Is the survey reminder skipped when the survey is complete?', 'No reminder once the survey is done', '212 reminders skipped for completed surveys', '212 skipped · 0 sent in error'),
    sc('SC-19', 'REQ-07', 'Do leads inactive for 180 days move to the monthly revival email?', 'At most one email a month after 180 days without activity', '27 leads moved; none got more than 1 email a month', '27 dormant · 0 over 1 a month'),
    sc('SC-20', 'REQ-07', 'Does a revival lead who clicks return to the normal cadence?', 'A click puts the lead back on the normal cadence', '5 of 5 clickers back on the normal cadence', '5 clicks · 0 stuck in revival'),
    sc('SC-13', 'REQ-05', 'Do two clicks and a consultation-page visit raise priority, with a reason?', 'Priority rises and the reason lists the events', '18 leads raised, each with its events listed', '18 raised · 18 explained'),
    sc('SC-14', 'REQ-05', 'Do opens without clicks keep priority below 80?', 'Opens alone never reach 80', 'Highest score from opens alone: 62', '143 open-only leads · 0 at 80+'),
    sc('SC-15', 'REQ-05', 'Does every score change list the events used?', 'Each change lists the events behind it', '2,406 score changes, all with their events', '2,406 changes · 0 unexplained'),
    sc('SC-16', 'REQ-06', 'Does a lead at 80+ reach the advisor queue within 5 minutes?', 'In the Salesforce advisor queue within 5 minutes', '49 leads at 80+; slowest handoff 3 min 40 s', '49 handoffs · 0 over 5 min'),
    sc('SC-17', 'REQ-06', 'Does every handoff summary have all 8 fields?', 'QUOTE_NO, name, email, phone, survey answers, last click, notes, face-to-face flag', '61 of 61 summaries complete', '61 summaries · 0 missing fields'),
    sc('SC-18', 'REQ-06', 'Does a consultation request go straight to an advisor?', 'Handed off whatever the priority score', '12 of 12 requests handed off without waiting for a score', '12 requests · 0 waiting on score'),
    sc('SC-21', 'REQ-08', 'Does J-01 (email newsletter subscriber) match the deployed Japan POC?', 'Same journey, emails and decisions as the deployed POC', 'All J-01 cases match; every decision shows its rule and version', 'J-01 cases · 0 differences'),
    sc('SC-22', 'REQ-08', 'Does J-02 (brochure requester) match the deployed Japan POC?', 'Same journey, emails and decisions as the deployed POC', 'All J-02 cases match; every decision shows its rule and version', 'J-02 cases · 0 differences'),
    sc('SC-23', 'REQ-08', 'Does J-03 (OLB applicant) match the deployed Japan POC?', 'Same journey, emails and decisions as the deployed POC', 'All J-03 cases match; every decision shows its rule and version', 'J-03 cases · 0 differences'),
    sc('SC-24', 'REQ-08', 'Does J-04 (seminar applicant) match the deployed Japan POC?', 'Same journey, emails and decisions as the deployed POC', 'All J-04 cases match; every decision shows its rule and version', 'J-04 cases · 0 differences')
  ];

  AIAE.defineContent('jp-newsletter', 'test', {
    reqTitles: { 'REQ-01': 'Capture and de-duplicate sign-ups', 'REQ-02': 'Email only people who opted in', 'REQ-03': 'Route each lead to the right journey', 'REQ-04': 'Respect quiet hours and follow-up limits', 'REQ-05': 'Rule-based priority score', 'REQ-06': 'Hand off ready leads to advisors', 'REQ-07': 'Slow down dormant leads', 'REQ-08': 'Record decisions and match the deployed Japan POC' },
    leads: 500,
    datasetLabel: 'sample Japan leads',
    groups: [
      { req: 'REQ-01', flow: 'capture', label: 'Capture and de-duplicate sign-ups' },
      { req: 'REQ-02', flow: 'consent', label: 'Email only people who opted in' },
      { req: 'REQ-03', flow: 'routing', label: 'Route each lead to the right journey' },
      { req: 'REQ-04', flow: 'nurture', label: 'Quiet hours and follow-up limits' },
      { req: 'REQ-07', flow: 'nurture', label: 'Slow down dormant leads' },
      { req: 'REQ-05', flow: 'priority', label: 'Rule-based priority score' },
      { req: 'REQ-06', flow: 'handoff', label: 'Hand off ready leads to advisors' },
      { req: 'REQ-08', flow: 'audit', label: 'Decision log and match with the deployed Japan POC' }
    ],
    scenarios: JP_SCENARIOS,
    failing: 'SC-04',
    kpis: [
      { id: 'consent', label: 'Opt-in breaches', value: '0', hint: 'Emails sent without opt-in' },
      { id: 'quiet', label: 'Quiet-hour breaches', value: '0', hint: 'Sends 21:00–08:00 JST' },
      { id: 'limit', label: 'Follow-up limit breaches', value: '0', hint: 'A 4th follow-up sent' },
      { id: 'handoffs', label: 'Handoffs routed', value: '61', hint: 'At 80+ or consultation request' }
    ],
    safety: ['Opt-in check locked on (REQ-02)', 'Quiet hours 21:00–08:00 JST (proposed)', 'At most 3 follow-ups (REQ-04)'],
    sampleLeads: [
      { id: 'JP-0117', name: '佐藤 結衣 (Sato Yui)' }, { id: 'JP-0284', name: '田中 健 (Tanaka Ken)' }, { id: 'JP-0391', name: '鈴木 美咲 (Suzuki Misaki)' }
    ],
    issue: {
      id: 'ISSUE-01', title: '4 opted-in leads were held back', severity: 'Medium', req: 'REQ-02', scenario: 'SC-04', leads: 4,
      source: 'Legacy records in T_YEC_QUOTE_MST',
      happened: 'Four sample leads who had opted in never received the welcome email. The opt-in gate treated them as not opted in, so it held every email back. No email was sent to anyone without opt-in.',
      why: 'Some older records in T_YEC_QUOTE_MST store OPT_IN as ‘Y’ instead of 1. The opt-in gate only accepted the number 1, so these leads looked as if they had not opted in.',
      fix: 'Read opt-in values the same way everywhere: 1, ‘1’, ‘Y’ and ‘y’ all mean opted in. Anything else, including a missing or withdrawn opt-in, still blocks all email. The change is one function in src/consent/opt_in_gate.py.',
      file: 'src/consent/opt_in_gate.py',
      diff: [
        ['+', 'OPTED_IN_VALUES = {1, "1", "Y", "y"}'],
        ['+', ''],
        [' ', 'def is_opted_in(lead):'],
        ['-', '    return lead.opt_in == 1'],
        ['+', '    if lead.opt_in_withdrawn:'],
        ['+', '        return False'],
        ['+', '    return lead.opt_in in OPTED_IN_VALUES']
      ],
      safety: [
        'Leads with opt-in 0, missing or withdrawn are still blocked (SC-05 and SC-06 run again).',
        'Only the opt-in check changes. Routing, cadence, priority and handoff code is untouched.',
        'The fix goes into Version 1 and the evidence report shows the issue and its re-test.'
      ],
      retest: ['4 targeted cases: the leads stored with ‘Y’', 'Then all 24 scenarios on the same 500 sample leads']
    },
    environment: [
      { label: 'Version', value: 'Version 1 · Build #1' },
      { label: 'Sandbox', value: 'Test sandbox · Japan (sample data only)' },
      { label: 'Data', value: '500 sample Japanese leads · no customer data' },
      { label: 'Email', value: 'Simulated · nothing sent' },
      { label: 'Salesforce', value: 'Read-only sandbox queue' },
      { label: 'Repository', value: 'Azure Repos · digital-sales/aiae-jp-newsletter · aiae/jp-newsletter' }
    ],
    rules: 'Japan privacy rules: confirm with Compliance (Emi Nakamura).'
  });

  /* ------------------------------------------------------------------ content: India library */
  var IN_SCENARIOS = [
    sc('SC-01', 'REQ-01', 'Is a person who submits twice stored only once?', 'One lead matched by phone_e164 or email', '31 repeat submissions merged into 31 leads', '400 leads checked · 31 duplicates merged'),
    sc('SC-02', 'REQ-01', 'Is a web-to-call request without an email kept?', 'Kept and matched by phone_e164', '22 phone-only requests kept and queued', '22 phone-only · 0 dropped'),
    sc('SC-03', 'REQ-01', 'Are phone numbers stored in one format?', 'Every number in E.164 format', '400 of 400 numbers in E.164 format', '400 numbers · 0 unparsed'),
    sc('SC-04', 'REQ-02', 'Does every consented lead get the first message?', 'Every lead with active consent gets the first message', '296 of 296 consented leads got the first message', '296 consented · 0 held back',
      { failObserved: '3 consented leads got no first message (consent stored as ‘yes’)', failCounter: '296 consented · 3 held back' }),
    sc('SC-05', 'REQ-02', 'Is any message sent without consent for that channel?', 'No message without consent for the channel', '0 messages to 104 leads without consent', '400 leads checked · 0 sent without consent'),
    sc('SC-06', 'REQ-02', 'Does an opt-out or do-not-contact flag stop all messages?', 'All messages stop on opt-out or do-not-contact', '14 opt-outs; 0 messages after any of them', '14 opt-outs · 0 messages after'),
    sc('SC-07', 'REQ-03', 'Does a life-event answer put the lead in the life event journey?', 'Life-event answers go to the life event journey', '58 of 58 in the life event journey', '58 leads segmented · 0 mismatches'),
    sc('SC-08', 'REQ-03', 'Do young professionals get the young professional journey?', 'Age band and product interest decide the journey', '97 of 97 in the young professional journey', '97 leads · 0 mismatches'),
    sc('SC-09', 'REQ-03', 'Do leads with no activity for 180 days get the dormant revival journey?', 'Dormant leads move to revival', '19 of 19 moved to revival', '19 dormant · 0 missed'),
    sc('SC-10', 'REQ-04', 'Is a message due at 22:15 IST held until 09:00 IST?', 'Held outside 09:00–21:00 IST (proposed)', '47 messages held; all sent from 09:00 IST', '47 held · 0 outside the window'),
    sc('SC-11', 'REQ-04', 'Is a 4th follow-up ever sent?', 'At most 3 follow-ups per lead', 'Highest count per lead: 3', '842 follow-ups · 0 over the limit'),
    sc('SC-12', 'REQ-04', 'Are WhatsApp messages sent only as approved templates?', 'Template messages only', '388 WhatsApp messages, all from approved templates', '388 messages · 0 free text'),
    sc('SC-13', 'REQ-05', 'Does a lead at 80+ reach the sales queue within 5 minutes?', 'In the Salesforce queue within 5 minutes', '36 leads at 80+; slowest 4 min 05 s', '36 handoffs · 0 over 5 min'),
    sc('SC-14', 'REQ-05', 'Does a web-to-call request go straight to sales?', 'Handed off whatever the score', '12 of 12 requests handed off at once', '12 requests · 0 waiting'),
    sc('SC-15', 'REQ-05', 'Does every handoff carry the summary sales needs?', 'Name, phone, product interest, consent and last activity', '48 of 48 summaries complete', '48 summaries · 0 missing fields'),
    sc('SC-16', 'REQ-06', 'Do Hindi-preferring leads get messages in Hindi?', 'Messages in the preferred language', '83 of 83 got Hindi templates', '83 Hindi leads · 0 in the wrong language'),
    sc('SC-17', 'REQ-06', 'Do English-preferring leads get messages in English?', 'Messages in the preferred language', '285 of 285 got English templates', '285 English leads · 0 in the wrong language'),
    sc('SC-18', 'REQ-06', 'Does a lead with no language preference get English?', 'English by default', '32 of 32 got English', '32 without preference · 0 errors')
  ];
  AIAE.defineContent('in-common', 'test', {
    reqTitles: { 'REQ-01': 'Capture and de-duplicate leads (phone_e164 or email)', 'REQ-02': 'Respect per-channel consent, opt-out and do-not-contact', 'REQ-03': 'Segment by journey', 'REQ-04': 'Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups', 'REQ-05': 'Priority handoff to sales at a score of 80', 'REQ-06': 'Messages in the preferred language (English or Hindi)' },
    leads: 400,
    datasetLabel: 'sample India leads',
    groups: [
      { req: 'REQ-01', flow: 'capture', label: 'Capture and de-duplicate leads' },
      { req: 'REQ-02', flow: 'consent', label: 'Per-channel consent, opt-out and do-not-contact' },
      { req: 'REQ-03', flow: 'segment', label: 'Segment by journey' },
      { req: 'REQ-04', flow: 'nurture', label: 'Contact window and follow-up limit' },
      { req: 'REQ-05', flow: 'handoff', label: 'Priority handoff to sales' },
      { req: 'REQ-06', flow: 'language', label: 'Messages in the preferred language' }
    ],
    scenarios: IN_SCENARIOS,
    failing: 'SC-04',
    kpis: [
      { id: 'consent', label: 'Consent breaches', value: '0', hint: 'Messages sent without consent' },
      { id: 'quiet', label: 'Contact-window breaches', value: '0', hint: 'Sends outside 09:00–21:00 IST' },
      { id: 'limit', label: 'Follow-up limit breaches', value: '0', hint: 'A 4th follow-up sent' },
      { id: 'handoffs', label: 'Handoffs routed', value: '48', hint: 'At 80+ or web-to-call request' }
    ],
    safety: ['Per-channel consent check locked on (REQ-02)', 'Contact window 09:00–21:00 IST (proposed)', 'At most 3 follow-ups (REQ-04)'],
    sampleLeads: [{ id: 'IN-0412', name: 'Sample lead IN-0412' }, { id: 'IN-0588', name: 'Sample lead IN-0588' }, { id: 'IN-0730', name: 'Sample lead IN-0730' }],
    issue: {
      id: 'ISSUE-01', title: '3 consented leads were held back', severity: 'Medium', req: 'REQ-02', scenario: 'SC-04', leads: 3,
      source: 'Older web form records',
      happened: 'Three sample leads with active consent never received their first message. The consent check treated them as not consented. No message was sent to anyone without consent.',
      why: 'Older web form records store consent_active as the text ‘yes’ instead of true, so the check did not recognise it.',
      fix: 'Read consent values the same way everywhere: true, 1, ‘yes’ and ‘Y’ mean consented. Opt-out and do-not-contact still block every message. The change is one function in src/consent/consent_check.py.',
      file: 'src/consent/consent_check.py',
      diff: [
        ['+', 'CONSENTED = {True, 1, "1", "yes", "Y", "y"}'],
        ['+', ''],
        [' ', 'def has_consent(lead, channel):'],
        ['-', '    return lead.consent_active is True'],
        ['+', '    if lead.opted_out or lead.do_not_contact:'],
        ['+', '        return False'],
        ['+', '    return lead.consent_active in CONSENTED']
      ],
      safety: [
        'Opt-out and do-not-contact still block every message (SC-05 and SC-06 run again).',
        'Only the consent check changes.',
        'The fix goes into Version 1 and the evidence report shows the issue and its re-test.'
      ],
      retest: ['3 targeted cases: the leads stored with ‘yes’', 'Then every scenario on the same sample leads']
    },
    environment: [
      { label: 'Version', value: 'Version 1 · Build #1' },
      { label: 'Sandbox', value: 'Test sandbox · India (sample data only)' },
      { label: 'Data', value: '400 sample India leads · no customer data' },
      { label: 'Messages', value: 'Email, SMS and WhatsApp simulated · nothing sent' },
      { label: 'Salesforce', value: 'Read-only sandbox queue' }
    ],
    rules: 'India data protection and contact rules: confirm with Compliance.'
  });

  /* ------------------------------------------------------------------ helper library */
  var lib = AIAE.testLib = AIAE.testLib || {};
  function content(sys) { return AIAE.content(sys, 'test'); }
  lib.content = content;
  /* Scenarios in lead-journey order (group order), each with its group. */
  lib.scenarios = function (sys, c) {
    c = c || content(sys);
    var out = [];
    (c.groups || []).forEach(function (g, gi) {
      (c.scenarios || []).forEach(function (s) { if (s.req === g.req) out.push(Object.assign({ group: gi, flow: g.flow, groupLabel: g.label }, s)); });
    });
    return out;
  };
  lib.total = function (sys, c) { return lib.scenarios(sys, c).length; };
  lib.leads = function (sys, c) { c = c || content(sys); return (sys.metrics && sys.metrics.sampleLeads) || c.leads || 500; };
  lib.buildNo = function (sys) { var r = sys.build && Array.isArray(sys.build.runs) ? sys.build.runs.length : 0; return Math.max(1, r); };
  lib.versionLabel = function (sys) { return 'Version ' + ((sys.revision && sys.revision.working) || 1) + ' · Build #' + lib.buildNo(sys); };
  lib.lastRun = function (sys) { var r = (sys.test && sys.test.runs) || []; return r[r.length - 1] || null; };

  function slice(sys) {
    sys.test = sys.test || {};
    var t = sys.test;
    t.runs = t.runs || [];
    t.results = t.results || {};
    if (t.issue === undefined) t.issue = null;
    t.evidence = t.evidence || { status: 'none', at: null };
    return t;
  }
  lib.slice = slice;
  function setMs(sys, id, v) { if (AIAE.lifecycle) AIAE.lifecycle.setMilestone(sys, 'test', id, v); }

  /* Records a run. fixed=true → every scenario passes. */
  lib.recordRun = function (sys, c, t, fixed, kind) {
    var st = slice(sys);
    var list = lib.scenarios(sys, c);
    var failing = fixed ? null : c.failing;
    var results = {};
    list.forEach(function (s) { results[s.id] = s.id === failing ? 'failed' : 'passed'; });
    st.results = results;
    var passed = list.length - (failing ? 1 : 0);
    st.runs.push({ n: st.runs.length + 1, at: t, passed: passed, total: list.length, failed: failing ? [failing] : [], kind: kind || 'full', leads: lib.leads(sys, c) });
    setMs(sys, 'scenariosRun', 1);
    setMs(sys, 'scenariosPassed', list.length ? passed / list.length : 0);
    return passed;
  };
  lib.openIssue = function (sys, c, t) {
    var st = slice(sys);
    var iss = c.issue || {};
    if (!st.issue || st.issue.status === 'resolved' || st.issue.status === 'accepted') {
      st.issue = { id: iss.id || 'ISSUE-01', status: 'open', detectedAt: t, proposedAt: t + 40e3, approvedAt: null, retestedAt: null, resolvedAt: null, fixVersion: 1, requests: [], acceptReason: null };
    }
    setMs(sys, 'issuesResolved', 0);
  };
  lib.resolveIssue = function (sys, c, t) {
    var st = slice(sys);
    if (!st.issue) lib.openIssue(sys, c, t - 120e3);
    st.issue.status = 'resolved';
    st.issue.approvedAt = st.issue.approvedAt || t - 90e3;
    st.issue.retestedAt = t - 10e3;
    st.issue.resolvedAt = t;
    setMs(sys, 'issuesResolved', 1);
  };
  /* First run: the hero's 23 of 24 (or the failing scenario re-appears unless already fixed or accepted). */
  lib.applyRun = function (sys, c, t) {
    var st = slice(sys);
    var fixed = !!(st.issue && (st.issue.status === 'resolved' || st.issue.status === 'accepted'));
    lib.recordRun(sys, c, t, fixed, 'full');
    if (!fixed) lib.openIssue(sys, c, t);
    else if (st.issue.status === 'accepted') { setMs(sys, 'scenariosPassed', 1); }
  };
  lib.applyFix = function (sys, c, t) {
    var st = slice(sys);
    if (!st.runs.length) lib.recordRun(sys, c, t - 300e3, false, 'full');
    var last = st.runs[st.runs.length - 1];
    if (!(last && last.failed.length === 0 && last.kind === 'retest')) lib.recordRun(sys, c, t, true, 'retest');
    lib.resolveIssue(sys, c, t);
  };
  lib.applyEvidence = function (sys, c, t) {
    var st = slice(sys);
    st.evidence = { status: 'ready', at: t, version: (sys.revision && sys.revision.working) || 1 };
    if (AIAE.lifecycle) {
      AIAE.lifecycle.upsertArtifact(sys, {
        id: 'art-evidence-report', kind: 'evidence-report', title: 'Evidence report · Version ' + st.evidence.version, stage: 'test',
        version: st.evidence.version, status: sys.gates && sys.gates.uatRelease && sys.gates.uatRelease.status === 'approved' ? 'approved' : 'draft',
        href: AIAE.nav ? AIAE.nav.href('test', { sys: sys.id, view: 'evidence' }) : 'test.html?sys=' + sys.id + '&view=evidence',
        builtFrom: ['art-test-scenarios', 'build-' + lib.buildNo(sys)], at: t
      });
    }
  };
  /* Where a scenario is during a running job (job steps: 0 prepare · 1..n groups · n+1 record). */
  lib.liveStatus = function (sys, s) {
    var job = sys.jobs && sys.jobs['test.run'];
    if (job && job.status === 'running') {
      var g = s.group + 1;
      if (g < job.stepIndex) return 'passed-live';
      if (g === job.stepIndex) return 'running';
      return 'queued';
    }
    return null;
  };

  /* ------------------------------------------------------------------ stage slice + checkpoints */
  AIAE.defineStageInit('test', function () {
    return { runs: [], results: {}, issue: null, evidence: { status: 'none', at: null } };
  });
  AIAE.onCheckpoint('test.running', function (sys) { slice(sys); });
  AIAE.onCheckpoint('test.issue', function (sys, c, m, t) {
    var st = slice(sys);
    if (!st.runs.length) lib.applyRun(sys, c, t);
    if (!st.issue) lib.openIssue(sys, c, t);
  });
  AIAE.onCheckpoint('test.fixed', function (sys, c, m, t) { lib.applyFix(sys, c, t); });
  AIAE.onCheckpoint('test.evidence', function (sys, c, m, t) {
    if (!slice(sys).issue || slice(sys).issue.status !== 'resolved') lib.applyFix(sys, c, t - 60e3);
    lib.applyEvidence(sys, c, t);
  });
  AIAE.onCheckpoint('test.approved', function (sys, c, m, t) {
    if (slice(sys).evidence.status !== 'ready') lib.applyEvidence(sys, c, t);
    var a = AIAE.lifecycle.artifact(sys, 'art-evidence-report');
    if (a) { a.status = 'approved'; a.approvedBy = sys.approvers.uatTech; a.approvedAt = t; }
  });

  AIAE.defineStageView('test', function (sys) {
    var st = sys.test || {};
    if (AIAE.jobs && AIAE.jobs.isRunning(sys, 'test.run')) return 'running';
    if (!st.runs || !st.runs.length) return 'running';
    if (st.issue && (st.issue.status === 'open' || st.issue.status === 'fixing')) return 'issue';
    if (st.evidence && st.evidence.status === 'ready') return 'evidence';
    return 'results';
  });
  /* model.js loads after the data files: register the next-step wording as soon as it defines AIAE.defineNextStep. */
  function whenDefined(name, cb) {
    if (typeof AIAE[name] === 'function') { cb(AIAE[name]); return; }
    var prev = Object.getOwnPropertyDescriptor(AIAE, name);
    var val;
    Object.defineProperty(AIAE, name, {
      configurable: true, enumerable: true,
      get: function () { return prev && prev.get ? prev.get() : val; },
      set: function (v) {
        if (prev && prev.set) prev.set(v);
        Object.defineProperty(AIAE, name, { value: v, writable: true, configurable: true, enumerable: true });
        val = v;
        cb(v);
      }
    });
  }
  whenDefined('defineNextStep', function (def) { def('test', nextStepTest); });
  function nextStepTest(sys) {
    var st = sys.test || {};
    if (sys.gates.uatRelease.status === 'awaiting' || sys.gates.uatRelease.status === 'changes-requested') return null;
    if (AIAE.jobs && AIAE.jobs.isRunning(sys, 'test.run')) return { label: 'Testing in the sandbox (in progress)', view: 'running', kind: 'wait' };
    if (AIAE.jobs && AIAE.jobs.isRunning(sys, 'test.fix')) return { label: 'Re-testing after the fix (in progress)', view: 'results', kind: 'wait' };
    if (!st.runs || !st.runs.length) return { label: 'Run the tests', view: 'running' };
    if (st.issue && st.issue.status === 'open') return { label: 'Decide on ' + st.issue.id, view: 'results' };
    if (!st.evidence || st.evidence.status !== 'ready') return { label: 'Create the evidence report', view: 'results' };
    return null;
  }

  /* ------------------------------------------------------------------ jobs */
  AIAE.defineJob('test.run', {
    agent: 'testing', title: 'Testing in the sandbox',
    steps: function (sys, c) {
      var leads = lib.leads(sys, c);
      var out = [{ id: 'prepare', label: 'Testing & Evidence agent is loading ' + leads + ' ' + (c.datasetLabel || 'sample leads') + ' into the sandbox', ms: 900, detail: 'Sample data only' }];
      (c.groups || []).forEach(function (g) {
        var n = (c.scenarios || []).filter(function (s) { return s.req === g.req; }).length;
        out.push({ id: 'g-' + g.req, label: 'Checking ' + g.req + ': ' + g.label.charAt(0).toLowerCase() + g.label.slice(1), ms: 900 + n * 220, detail: U.plural(n, 'scenario') });
      });
      out.push({ id: 'record', label: 'Saving results and evidence for ' + lib.versionLabel(sys), ms: 700, detail: '' });
      return out;
    },
    complete: function (sys, c) { lib.applyRun(sys, c, Date.now()); }
  });
  AIAE.defineJob('test.fix', {
    agent: 'testing', title: 'Applying the fix and re-testing',
    steps: function (sys, c) {
      var iss = c.issue || {};
      var total = lib.total(sys, c);
      return [
        { id: 'apply', label: 'Coding agent is applying the fix to ' + (iss.file || 'the consent check'), ms: 1100 },
        { id: 'targeted', label: 'Running ' + (iss.leads || 4) + ' targeted cases on the affected leads', ms: 1200 },
        { id: 'safety', label: 'Re-checking that leads without opt-in stay blocked', ms: 1000 },
        { id: 'all', label: 'Re-running all ' + total + ' scenarios on ' + lib.leads(sys, c) + ' sample leads', ms: 1800 },
        { id: 'record', label: 'Recording the re-test for ' + lib.versionLabel(sys), ms: 700 }
      ];
    },
    complete: function (sys, c) { lib.applyFix(sys, c, Date.now()); }
  });
  AIAE.defineJob('test.evidence', {
    agent: 'testing', title: 'Writing the evidence report',
    steps: function (sys, c) {
      return [
        { id: 'collect', label: 'Collecting results for ' + lib.versionLabel(sys), ms: 900 },
        { id: 'trace', label: 'Linking every requirement to its scenarios and results', ms: 1100 },
        { id: 'issues', label: 'Adding ' + ((c.issue && c.issue.id) || 'the issue') + ' with its fix and re-test evidence', ms: 900 },
        { id: 'write', label: 'Writing the evidence report for approvers', ms: 900 }
      ];
    },
    complete: function (sys, c) { lib.applyEvidence(sys, c, Date.now()); }
  });
})();
