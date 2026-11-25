/* AIAE Lead Nurturing — data/uat.js. Owner: package B6.
 * User testing stage: content (Japan hero + India library), the sys.uat slice, checkpoint hooks, simulated jobs
 * (uat.deploy, uat.fix) and AIAE.uatLib helpers shared with pages/uat.js. Registration helpers only, no DOM. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  AIAE.defineContent('jp-newsletter', 'uat', {
    protoVersion: 2,
    features: ['Sign-up capture', 'Opt-in check', 'Journey routing', 'Email-based lead management system (Adobe Campaign)', 'Priority score (rule-based)', 'Advisor handoff'],
    scenarios: [
      { id: 'UAT-01', req: 'REQ-01', title: 'J-01 Email newsletter subscriber journey', role: 'uatBiz', screen: 'signup', expected: 'Sign-up captured, duplicate merged, routed to Email newsletter subscriber journey.', observed: 'Sign-up recorded as 佐藤 結衣, welcome email visible in the lead management system timeline.', steps: ['Sign up for the newsletter as 佐藤 結衣 with opt-in ticked', 'Check the welcome email in the lead management system timeline', 'Confirm the journey shows "Email newsletter subscriber"'] },
      { id: 'UAT-02', req: 'REQ-04', title: 'J-02 Brochure requester journey', role: 'uatBiz', screen: 'lead-queue', expected: 'Quiet hours 21:00–08:00 JST respected; at most 3 brochure follow-up emails.', observed: 'Brochure follow-ups queued for 08:30 JST send; 0 emails sent during quiet hours.', steps: ['Open 田中 健 in the lead queue', 'Check the brochure follow-up emails and their timing', 'Confirm no email is planned between 21:00 and 08:00 JST'] },
      { id: 'UAT-03', req: 'REQ-08', title: 'J-03 OLB applicant journey', role: 'uatTech', screen: 'nurture-timeline', expected: 'OLB applicant journey decisions match deployed Japan POC with rules and version.', observed: 'POC rule parity confirmed; all decision trace logs verified.', steps: ['Open an OLB applicant', 'Check the follow-up count never goes above 3', 'Confirm each decision shows its rule and version'] },
      { id: 'UAT-04', req: 'REQ-03', title: 'J-04 Seminar applicant journey', role: 'uatTech', screen: 'lead-profile', expected: 'Seminar applicant routed to seminar journey with timing reminders.', observed: 'Routed to seminar journey; reminder email scheduled 2 days before event.', steps: ['Open 鈴木 美咲, a seminar applicant', 'Check the seminar journey and reminder', 'Confirm the result matches the deployed Japan POC'] },
      { id: 'UAT-05', req: 'REQ-02', title: 'An opted-out lead gets no email', role: 'uatBiz', screen: 'preferences', expected: 'Withdrawing opt-in on email preferences stops all emails immediately.', observed: 'Pending verification in live test app.', steps: ['Withdraw opt-in on the email preferences screen', 'Check the lead management system timeline shows every email stopped', 'Confirm the decision log names the opt-in rule'] },
      { id: 'UAT-06', req: 'REQ-06', title: 'Advisor handoff summary is complete', role: 'uatTech', screen: 'handoff', expected: 'Advisor handoff summary has all 8 fields with YYYY/MM/DD dates.', observed: 'Dates read MM/DD (10/02) on lead profile instead of YYYY/MM/DD (2026/10/02).', failObserved: 'Dates read MM/DD instead of YYYY/MM/DD.', steps: ['Open a lead at priority 80+', 'Check the handoff summary has all 8 fields', 'Confirm dates read YYYY/MM/DD on the lead profile'] }
    ],
    atTesting: { 'UAT-01': 'passed', 'UAT-02': 'passed', 'UAT-03': 'passed', 'UAT-04': 'passed', 'UAT-05': 'not-started', 'UAT-06': 'failed' },
    issue: {
      id: 'UAT-ISSUE-01', title: 'Lead profile shows dates as MM/DD instead of YYYY/MM/DD', severity: 'Low', req: 'REQ-06', screen: 'lead-profile',
      scenario: 'UAT-06', reporter: 'uatBiz', file: 'web/advisor/LeadProfile.tsx',
      detail: 'Sign-up and last-activity dates on the lead profile read 10/02. Advisors in Japan expect 2026/10/02.'
    },
    screenGroups: [
      { label: 'Customer', flow: 'Capture and consent', screens: [{ id: 'signup', label: 'Newsletter & quote sign-up' }, { id: 'preferences', label: 'Email preferences & consent' }, { id: 'thanks', label: 'Thank you' }] },
      { label: 'Advisor', flow: 'Priority and handoff', screens: [{ id: 'advisor-signin', label: 'Sign in with MetLife SSO' }, { id: 'lead-queue', label: 'Lead queue' }, { id: 'lead-profile', label: 'Lead profile' }, { id: 'nurture-timeline', label: 'Lead Management System timeline' }, { id: 'handoff', label: 'Handoff' }] },
      { label: 'Manager', flow: 'Results', screens: [{ id: 'campaign-dashboard', label: 'Campaign dashboard' }] }
    ],
    expiryDays: 14
  });

  AIAE.defineContent('in-common', 'uat', {
    protoVersion: 1,
    features: ['Lead capture', 'Consent and do-not-contact check', 'Journey segments', 'Email, SMS and WhatsApp templates', 'Priority handoff to sales', 'English and Hindi'],
    scenarios: [
      { id: 'UAT-01', req: 'REQ-01', title: 'Young professional journey', role: 'uatBiz', screen: 'lead-form', expected: 'Lead captured with multi-channel consent and routed to Young Professional journey.', observed: 'Lead IN-0412 saved, WhatsApp template queued in timeline within 45s.', steps: ['Submit the lead form with consent for email and WhatsApp', 'Check the first WhatsApp template message', 'Confirm the journey is "Young professional"'] },
      { id: 'UAT-02', req: 'REQ-04', title: 'Life event journey', role: 'uatBiz', screen: 'lead-queue', expected: 'Messages scheduled strictly between 09:00 and 21:00 IST; maximum 3 follow-ups.', observed: 'Message dispatch scheduled for 09:15 IST next morning. Follow-up counter capped at 3.', steps: ['Open a life-event lead', 'Check the message timing stays within 09:00–21:00 IST', 'Confirm at most 3 follow-ups'] },
      { id: 'UAT-03', req: 'REQ-06', title: 'Hindi messages for Hindi-preferring leads', role: 'uatBiz', screen: 'nurture-timeline', expected: 'Hindi template selected for Hindi preference; fallback to English if blank.', observed: 'Hindi SMS and WhatsApp templates selected and verified on test screen.', steps: ['Open a lead whose preferred language is Hindi', 'Check every template is in Hindi'] },
      { id: 'UAT-04', req: 'REQ-05', title: 'Web-to-call goes straight to sales', role: 'uatTech', screen: 'handoff', expected: 'Web-to-call request sent directly to Salesforce sales queue within 5 minutes.', observed: 'Queued to sales queue in 1 min 20s with full contact and consent payload.', steps: ['Submit a web-to-call request', 'Check it reaches the sales queue within 5 minutes'] },
      { id: 'UAT-05', req: 'REQ-02', title: 'An opted-out lead gets no messages', role: 'uatTech', screen: 'preferences', expected: 'Opt-out stops all future communications across SMS, email, and WhatsApp.', observed: 'Opt-out flag set to True; future scheduled messages cancelled immediately.', steps: ['Opt out on the preferences screen', 'Check every channel stops'] },
      { id: 'UAT-06', req: 'REQ-05', title: 'Sales handoff summary is complete', role: 'uatTech', screen: 'lead-profile', expected: 'Lead profile displays all 8 summary fields with DD/MM/YYYY date formatting.', observed: 'All 8 fields present, but dates display as MM/DD/YYYY instead of DD/MM/YYYY.', failObserved: 'Dates read MM/DD/YYYY (10/02/2026) instead of DD/MM/YYYY (02/10/2026).', steps: ['Open a lead at priority 80+', 'Check the handoff summary fields', 'Confirm dates read DD/MM/YYYY'] }
    ],
    atTesting: { 'UAT-01': 'passed', 'UAT-02': 'passed', 'UAT-03': 'passed', 'UAT-04': 'passed', 'UAT-05': 'not-started', 'UAT-06': 'failed' },
    issue: {
      id: 'UAT-ISSUE-01', title: 'Lead profile shows dates as MM/DD/YYYY instead of DD/MM/YYYY', severity: 'Low', req: 'REQ-05', screen: 'lead-profile',
      scenario: 'UAT-06', reporter: 'uatBiz', file: 'web/sales/LeadProfile.tsx',
      detail: 'Dates on the lead profile read 10/02/2026. Sales teams in India expect 02/10/2026.'
    },
    screenGroups: [
      { label: 'Customer', flow: 'Capture and consent', screens: [{ id: 'lead-form', label: 'Lead form' }, { id: 'preferences', label: 'Contact preferences & consent' }, { id: 'thanks', label: 'Thank you' }] },
      { label: 'Sales', flow: 'Priority and handoff', screens: [{ id: 'lead-queue', label: 'Sales queue' }, { id: 'lead-profile', label: 'Lead profile' }, { id: 'nurture-timeline', label: 'Message timeline' }, { id: 'handoff', label: 'Handoff' }] },
      { label: 'Manager', flow: 'Results', screens: [{ id: 'campaign-dashboard', label: 'Campaign dashboard' }] }
    ],
    expiryDays: 14
  });

  /* ------------------------------------------------------------------ helper library */
  var lib = AIAE.uatLib = AIAE.uatLib || {};
  function content(sys) { return AIAE.content(sys, 'uat'); }
  lib.content = content;
  function slice(sys) {
    sys.uat = sys.uat || {};
    var u = sys.uat;
    u.deployed = !!u.deployed;
    u.invited = u.invited || [];
    u.scenarios = u.scenarios || {};
    u.cases = u.cases || {};
    u.issues = u.issues || [];
    return u;
  }
  lib.slice = slice;
  lib.protoVersion = function (sys) {
    var arts = (sys.artifacts || []).filter(function (a) { return a.kind === 'prototype'; });
    var approved = arts.filter(function (a) { return a.status === 'approved'; }).map(function (a) { return a.version || 1; });
    if (approved.length) return Math.max.apply(null, approved);
    return content(sys).protoVersion || 1;
  };
  /* v2.2 02a: the draft UAT sheet MetLife later executes (stage 15). It is generated when the QA Lead locks the test cases and
   * stays labelled "Draft — not executed UAT" until a person runs it on the exact candidate. Rows come from the UAT scenarios;
   * each row also counts the locked test cases for its requirement, so the sheet and the cases cannot drift apart. */
  lib.DRAFT_NOTE = 'Draft — not executed UAT. A generated UAT sheet is not executed UAT.';
  lib.draftSheet = function (sys) {
    var c = content(sys) || {};
    var plan = (AIAE.content(sys, 'plan') || {});
    var cases = function (req) { return (plan.scenarios || []).filter(function (x) { return x.req === req; }).length * AIAE.requirementsModel.CASE_TYPES.length; };
    var roleLabel = { uatBiz: 'Business UAT approver', uatTech: 'Technical UAT approver' };
    var rows = (c.scenarios || []).map(function (s) {
      return {
        id: s.id, req: s.req, title: s.title, screen: s.screen || '', role: s.role, roleLabel: roleLabel[s.role] || 'UAT tester',
        expected: s.expected || (s.steps && s.steps[s.steps.length - 1]) || 'Behaves as the approved requirement states.', lockedCases: cases(s.req), result: 'Not executed'
      };
    });
    return { title: 'Draft UAT sheet', note: lib.DRAFT_NOTE, rows: rows, executed: false };
  };
  lib.testers = function (sys) { return [sys.approvers.uatBiz, sys.approvers.uatTech].filter(Boolean); };
  lib.scenarioList = function (sys) {
    var u = slice(sys);
    var c = content(sys);
    return (c.scenarios || []).map(function (s) {
      var r = u.scenarios[s.id] || {};
      var cases = (s.cases && s.cases.length) ? s.cases : (AIAE.testLib ? AIAE.testLib.casesForScenario(s) : []);
      var records = cases.map(function (testCase) { return u.cases[testCase.id] || {}; });
      var complete = records.filter(function (record) { return record.outcome === 'passed' || record.outcome === 'failed'; }).length;
      var failed = records.filter(function (record) { return record.outcome === 'failed'; }).length;
      var status = failed ? 'failed' : (cases.length && complete === cases.length ? 'passed' : (complete ? 'in-progress' : (r.status || 'not-started')));
      return Object.assign({}, s, {
        owner: sys.approvers[s.role] || sys.approvers.uatBiz,
        status: status,
        at: r.at || null,
        feedback: r.feedback || '',
        feedbackAt: r.feedbackAt || null,
        feedbackBy: r.feedbackBy || null,
        expected: s.expected || (s.steps && s.steps[s.steps.length - 1]) || 'Action completes and matches specification.',
        observed: r.status === 'failed' ? (s.failObserved || 'Observed mismatch during verification.') : (s.observed || 'Verified in live test app.'),
        cases: cases
      });
    });
  };
  lib.caseList = function (sys) {
    var u = slice(sys);
    var out = [];
    lib.scenarioList(sys).forEach(function (scenario) {
      (scenario.cases || []).forEach(function (testCase) {
        var steps = testCase.steps || [];
        if (testCase.caseType === 'positive' && scenario.steps && scenario.steps.length) steps = scenario.steps.slice();
        out.push({
          scenarioId: scenario.id,
          scenarioTitle: scenario.title,
          id: testCase.id,
          caseType: testCase.caseType,
          caseLabel: testCase.caseLabel,
          title: testCase.title,
          req: scenario.req,
          steps: steps,
          expected: testCase.caseType === 'positive' ? scenario.expected : testCase.expected,
          record: u.cases[testCase.id] || null
        });
      });
    });
    return out;
  };
  function knownCase(sys, caseId) {
    return lib.caseList(sys).filter(function (testCase) { return testCase.id === caseId; })[0] || null;
  }
  lib.saveCaseDraft = function (sys, caseId, patch) {
    var u = slice(sys);
    if (!knownCase(sys, caseId)) return null;
    var current = u.cases[caseId] || {};
    var next = Object.assign({}, current);
    if (patch && patch.actual !== undefined) next.actual = String(patch.actual);
    if (patch && patch.comment !== undefined) next.comment = String(patch.comment);
    u.cases[caseId] = next;
    return next;
  };
  lib.recordCase = function (sys, caseId, patch, actorId, at) {
    if (!knownCase(sys, caseId)) return { ok: false, error: 'Test case was not found.' };
    patch = patch || {};
    var actual = String(patch.actual || '').trim();
    var comment = String(patch.comment || '').trim();
    var outcome = patch.outcome;
    if (!actual) return { ok: false, error: 'Enter the actual result.' };
    if (outcome !== 'passed' && outcome !== 'failed' && outcome !== 'blocked') return { ok: false, error: 'Select Pass, Fail or Blocked.' };
    if (outcome === 'failed' && !comment) return { ok: false, error: 'Add feedback for a failed test case.' };
    if (outcome === 'blocked' && !comment) return { ok: false, error: 'Say what blocked this test case.' };
    var before = slice(sys).cases[caseId] || {};
    var record = { actual: actual, comment: comment, outcome: outcome, tester: actorId || null, completedAt: at || Date.now(), everFailed: !!before.everFailed || outcome !== 'passed' };
    slice(sys).cases[caseId] = record;
    lib.syncMilestones(sys);
    return { ok: true, record: record };
  };
  lib.counts = function (sys) {
    var list = lib.caseList(sys);
    var records = list.map(function (testCase) { return testCase.record || {}; });
    var completed = records.filter(function (record) { return record.outcome === 'passed' || record.outcome === 'failed'; }).length;
    var passed = records.filter(function (record) { return record.outcome === 'passed'; }).length;
    var failed = records.filter(function (record) { return record.outcome === 'failed'; }).length;
    var invalidFailed = records.filter(function (record) { return record.outcome === 'failed' && !String(record.comment || '').trim(); }).length;
    var blocked = records.filter(function (record) { return record.outcome === 'blocked'; }).length;
    /* A blocked case is not finished: it has to be unblocked and run before sign-off. */
    var ready = list.length > 0 && completed === list.length && invalidFailed === 0 && blocked === 0;
    return { total: list.length, completed: completed, passed: passed, failed: failed, blocked: blocked, ready: ready,
      accepted: passed, open: invalidFailed, withFeedback: records.filter(function (record) { return !!record.comment; }).length,
      pct: list.length ? Math.round(completed / list.length * 100) : 0 };
  };
  lib.syncMilestones = function (sys) {
    var u = slice(sys);
    var c = lib.counts(sys);
    var L = AIAE.lifecycle;
    L.setMilestone(sys, 'uat', 'appSetUp', u.deployed ? 1 : 0);
    L.setMilestone(sys, 'uat', 'scenariosAccepted', c.total ? c.completed / c.total : 0);
    L.setMilestone(sys, 'uat', 'issuesClosed', u.deployed && c.ready ? 1 : 0);
  };
  lib.deploy = function (sys, t) {
    var u = slice(sys);
    var c = content(sys);
    u.deployed = true;
    u.deployedAt = u.deployedAt || t;
    u.expiresAt = u.deployedAt + (c.expiryDays || 14) * 86400e3;
    u.version = lib.protoVersion(sys);
    lib.syncMilestones(sys);
  };
  var SEEDED_FEEDBACK = {
    'UAT-01': 'Submitted lead form with valid email and WhatsApp consent. First template message received in timeline within 30s. Journey set correctly.',
    'UAT-02': 'Verified quiet hours policy. Messages scheduled outside quiet window as expected.',
    'UAT-03': 'Follow-up limit strictly enforced at 3 emails. Audit decision rule logged.',
    'UAT-04': 'Lead profile and seminar reminder match deployed staging specifications.',
    'UAT-06': 'Date format shows MM/DD instead of expected regional format.'
  };
  lib.startTesting = function (sys, t) {
    var u = slice(sys);
    var c = content(sys);
    if (!u.deployed) lib.deploy(sys, t - 3600e3);
    if (!u.invited.length) { u.invited = lib.testers(sys); u.invitedAt = t - 3000e3; }
    Object.keys(c.atTesting || {}).forEach(function (id, i) {
      if (!u.scenarios[id]) {
        var stat = c.atTesting[id];
        u.scenarios[id] = {
          status: stat,
          at: t - (6 - i) * 600e3,
          feedback: SEEDED_FEEDBACK[id] || '',
          feedbackAt: stat !== 'not-started' ? (t - (6 - i) * 600e3) : null,
          feedbackBy: sys.approvers.uatBiz
        };
      }
      if (c.atTesting[id] !== 'not-started') {
        var scenario = lib.scenarioList(sys).filter(function (item) { return item.id === id; })[0];
        (scenario && scenario.cases || []).forEach(function (testCase, caseIndex) {
          if (u.cases[testCase.id] && u.cases[testCase.id].outcome) return;
          var failed = c.atTesting[id] === 'failed' && caseIndex === 0;
          u.cases[testCase.id] = {
            actual: failed ? (scenario.failObserved || 'The observed result did not match the expected result.') : (scenario.observed || 'The expected result was observed in the UAT system.'),
            comment: failed ? (SEEDED_FEEDBACK[id] || 'Tester feedback is required.') : '',
            outcome: failed ? 'failed' : 'passed',
            tester: sys.approvers.uatBiz,
            completedAt: t - (6 - i) * 600e3
          };
        });
      }
    });
    if (!u.issues.length && c.issue) {
      u.issues.push({ id: c.issue.id, status: 'open', reportedAt: t - 900e3, reporter: sys.approvers[c.issue.reporter], screen: c.issue.screen, scenario: c.issue.scenario, title: c.issue.title, severity: c.issue.severity, req: c.issue.req, detail: c.issue.detail, seeded: true });
    }
    lib.syncMilestones(sys);
  };
  lib.finishTesting = function (sys, t) {
    var u = slice(sys);
    lib.startTesting(sys, t);
    u.issues.forEach(function (i) { if (i.status !== 'closed') { i.status = 'closed'; i.closedAt = t - 300e3; } });
    lib.caseList(sys).forEach(function (testCase, i) {
      u.cases[testCase.id] = {
        actual: 'The tester followed the steps and observed the expected result.', comment: '', outcome: 'passed',
        tester: sys.approvers.uatBiz, completedAt: t - (200 + i) * 1e3
      };
    });
    lib.syncMilestones(sys);
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-uat-results', kind: 'uat-results', title: 'User testing results · Version ' + ((sys.revision && sys.revision.working) || 1), stage: 'uat',
      version: (sys.revision && sys.revision.working) || 1, status: 'draft',
      href: AIAE.nav ? AIAE.nav.href('uat', { sys: sys.id, view: 'testing' }) : 'uat.html?sys=' + sys.id + '&view=testing',
      builtFrom: ['art-evidence-report'], at: t
    });
  };

  AIAE.defineStageInit('uat', function () { return { deployed: false, invited: [], scenarios: {}, cases: {}, issues: [] }; });
  AIAE.onCheckpoint('uat.release', function (sys) { slice(sys); });
  AIAE.onCheckpoint('uat.deploying', function (sys) { slice(sys); });
  AIAE.onCheckpoint('uat.testing', function (sys, c, m, t) { lib.startTesting(sys, t); });
  AIAE.onCheckpoint('uat.ready', function (sys, c, m, t) { lib.finishTesting(sys, t); });
  AIAE.onCheckpoint('uat.signedoff', function (sys, c, m, t) {
    lib.finishTesting(sys, t - 60e3);
    var a = AIAE.lifecycle.artifact(sys, 'art-uat-results');
    if (a) { a.status = 'approved'; a.approvedBy = sys.approvers.uatBiz; a.approvedAt = t; }
  });

  AIAE.defineStageView('uat', function (sys) {
    return 'testing';
  });

  AIAE.defineJob('uat.deploy', {
    agent: 'sandbox', title: 'Setting up the test app',
    steps: function (sys) {
      var leads = (sys.metrics && sys.metrics.sampleLeads) || 500;
      return [
        { id: 'create', label: 'Sandbox Environment agent is creating the test app (prototype v' + lib.protoVersion(sys) + ')', ms: 1200 },
        { id: 'load', label: 'Loading ' + leads + ' sample leads · no customer data', ms: 1300 },
        { id: 'smoke', label: 'Running smoke checks on every screen', ms: 1200 },
        { id: 'ready', label: 'Test app ready for testers', ms: 600 }
      ];
    },
    complete: function (sys) { lib.deploy(sys, Date.now()); }
  });
  AIAE.defineJob('uat.fix', {
    agent: 'coding', title: 'Fixing the user testing issue',
    steps: function (sys) {
      var u = slice(sys);
      var iss = u.issues.filter(function (i) { return i.status === 'fixing'; })[0] || {};
      var c = content(sys).issue || {};
      return [
        { id: 'read', label: 'Reading ' + (iss.id || 'the issue') + ' and the screen it was reported on', ms: 900 },
        { id: 'change', label: 'Coding agent is changing ' + (iss.seeded ? (c.file || 'the screen') : 'the reported screen'), ms: 1300 },
        { id: 'check', label: 'Running the related checks again', ms: 1100 },
        { id: 'update', label: 'Updating the test app', ms: 700 }
      ];
    },
    complete: function (sys) {
      slice(sys).issues.forEach(function (i) { if (i.status === 'fixing') { i.status = 'retest'; i.fixedAt = Date.now(); } });
      lib.syncMilestones(sys);
    }
  });
  /* Requesting changes on the uat gate starts this job (model.js requestChanges). Without it the gate stays
     'changes-requested' forever and sign-off stays disabled. Recorded results describe the previous build, so
     every case goes back to "Not recorded" and the tester re-runs them against the revised test app. */
  AIAE.defineJob('uat.revise', {
    agent: 'uat', title: 'AIAE: preparing the revised test app',
    steps: function (sys) {
      var n = lib.caseList(sys).length;
      return [
        { id: 'read', label: 'Reading your change request', ms: 900 },
        { id: 'apply', label: 'Applying the change to the test app', ms: 1400 },
        { id: 'reload', label: 'Reloading the sample data', ms: 1100 },
        { id: 'reset', label: 'Clearing ' + (n === 1 ? '1 recorded test result' : n + ' recorded test results'), ms: 700 },
        { id: 'ready', label: 'Revised test app ready to test again', ms: 600 }
      ];
    },
    complete: function (sys) {
      var u = slice(sys);
      u.cases = {};
      u.revisedAt = Date.now();
      lib.syncMilestones(sys);
    }
  });
})();
