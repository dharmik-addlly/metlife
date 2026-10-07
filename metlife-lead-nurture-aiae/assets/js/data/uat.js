/* AIAE Lead Nurturing — data/uat.js. Owner: package B6.
 * User testing stage: content (Japan hero + India library), the sys.uat slice, checkpoint hooks, simulated jobs
 * (uat.deploy, uat.fix) and AIAE.uatLib helpers shared with pages/uat.js. Registration helpers only, no DOM. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  AIAE.defineContent('jp-newsletter', 'uat', {
    protoVersion: 2,
    features: ['Sign-up capture', 'Opt-in check', 'Journey routing', 'Email nurture (Adobe Campaign)', 'Priority score (rule-based)', 'Advisor handoff'],
    scenarios: [
      { id: 'UAT-01', title: 'J-01 Email newsletter subscriber journey', role: 'uatBiz', screen: 'signup', steps: ['Sign up for the newsletter as 佐藤 結衣 with opt-in ticked', 'Check the welcome email in the nurture timeline', 'Confirm the journey shows "Email newsletter subscriber"'] },
      { id: 'UAT-02', title: 'J-02 Brochure requester journey', role: 'uatBiz', screen: 'lead-queue', steps: ['Open 田中 健 in the lead queue', 'Check the brochure follow-up emails and their timing', 'Confirm no email is planned between 21:00 and 08:00 JST'] },
      { id: 'UAT-03', title: 'J-03 OLB applicant journey', role: 'uatTech', screen: 'nurture-timeline', steps: ['Open an OLB applicant', 'Check the follow-up count never goes above 3', 'Confirm each decision shows its rule and version'] },
      { id: 'UAT-04', title: 'J-04 Seminar applicant journey', role: 'uatTech', screen: 'lead-profile', steps: ['Open 鈴木 美咲, a seminar applicant', 'Check the seminar journey and reminder', 'Confirm the result matches the deployed Japan POC'] },
      { id: 'UAT-05', title: 'An opted-out lead gets no email', role: 'uatBiz', screen: 'preferences', steps: ['Withdraw opt-in on the email preferences screen', 'Check the nurture timeline shows every email stopped', 'Confirm the decision log names the opt-in rule'] },
      { id: 'UAT-06', title: 'Advisor handoff summary is complete', role: 'uatTech', screen: 'handoff', steps: ['Open a lead at priority 80+', 'Check the handoff summary has all 8 fields', 'Confirm dates read YYYY/MM/DD on the lead profile'] }
    ],
    atTesting: { 'UAT-01': 'passed', 'UAT-02': 'passed', 'UAT-03': 'passed', 'UAT-04': 'passed', 'UAT-05': 'not-started', 'UAT-06': 'failed' },
    issue: {
      id: 'UAT-ISSUE-01', title: 'Lead profile shows dates as MM/DD instead of YYYY/MM/DD', severity: 'Low', req: 'REQ-06', screen: 'lead-profile',
      scenario: 'UAT-06', reporter: 'uatBiz', file: 'web/advisor/LeadProfile.tsx',
      detail: 'Sign-up and last-activity dates on the lead profile read 10/02. Advisors in Japan expect 2026/10/02.'
    },
    screenGroups: [
      { label: 'Customer', flow: 'Capture and consent', screens: [{ id: 'signup', label: 'Newsletter & quote sign-up' }, { id: 'preferences', label: 'Email preferences & consent' }, { id: 'thanks', label: 'Thank you' }] },
      { label: 'Advisor', flow: 'Priority and handoff', screens: [{ id: 'advisor-signin', label: 'Sign in with MetLife SSO' }, { id: 'lead-queue', label: 'Lead queue' }, { id: 'lead-profile', label: 'Lead profile' }, { id: 'nurture-timeline', label: 'Nurture timeline' }, { id: 'handoff', label: 'Handoff' }] },
      { label: 'Manager', flow: 'Results', screens: [{ id: 'campaign-dashboard', label: 'Campaign dashboard' }] }
    ],
    expiryDays: 14
  });

  AIAE.defineContent('in-common', 'uat', {
    protoVersion: 1,
    features: ['Lead capture', 'Consent and do-not-contact check', 'Journey segments', 'Email, SMS and WhatsApp templates', 'Priority handoff to sales', 'English and Hindi'],
    scenarios: [
      { id: 'UAT-01', title: 'Young professional journey', role: 'uatBiz', screen: 'lead-form', steps: ['Submit the lead form with consent for email and WhatsApp', 'Check the first WhatsApp template message', 'Confirm the journey is "Young professional"'] },
      { id: 'UAT-02', title: 'Life event journey', role: 'uatBiz', screen: 'lead-queue', steps: ['Open a life-event lead', 'Check the message timing stays within 09:00–21:00 IST', 'Confirm at most 3 follow-ups'] },
      { id: 'UAT-03', title: 'Hindi messages for Hindi-preferring leads', role: 'uatBiz', screen: 'nurture-timeline', steps: ['Open a lead whose preferred language is Hindi', 'Check every template is in Hindi'] },
      { id: 'UAT-04', title: 'Web-to-call goes straight to sales', role: 'uatTech', screen: 'handoff', steps: ['Submit a web-to-call request', 'Check it reaches the sales queue within 5 minutes'] },
      { id: 'UAT-05', title: 'An opted-out lead gets no messages', role: 'uatTech', screen: 'preferences', steps: ['Opt out on the preferences screen', 'Check every channel stops'] },
      { id: 'UAT-06', title: 'Sales handoff summary is complete', role: 'uatTech', screen: 'lead-profile', steps: ['Open a lead at priority 80+', 'Check the handoff summary fields', 'Confirm dates read DD/MM/YYYY'] }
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
  lib.testers = function (sys) { return [sys.approvers.uatBiz, sys.approvers.uatTech].filter(Boolean); };
  lib.scenarioList = function (sys) {
    var u = slice(sys);
    return (content(sys).scenarios || []).map(function (s) {
      var r = u.scenarios[s.id] || {};
      return Object.assign({}, s, { owner: sys.approvers[s.role], status: r.status || 'not-started', at: r.at || null });
    });
  };
  lib.counts = function (sys) {
    var list = lib.scenarioList(sys);
    var accepted = list.filter(function (s) { return s.status === 'passed'; }).length;
    var open = slice(sys).issues.filter(function (i) { return i.status !== 'closed'; }).length;
    return { total: list.length, accepted: accepted, open: open, pct: list.length ? Math.round(accepted / list.length * 100) : 0 };
  };
  lib.syncMilestones = function (sys) {
    var u = slice(sys);
    var c = lib.counts(sys);
    var L = AIAE.lifecycle;
    L.setMilestone(sys, 'uat', 'appSetUp', u.deployed ? 1 : 0);
    L.setMilestone(sys, 'uat', 'scenariosAccepted', c.total ? c.accepted / c.total : 0);
    L.setMilestone(sys, 'uat', 'issuesClosed', u.deployed && c.open === 0 ? 1 : 0);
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
  lib.startTesting = function (sys, t) {
    var u = slice(sys);
    var c = content(sys);
    if (!u.deployed) lib.deploy(sys, t - 3600e3);
    if (!u.invited.length) { u.invited = lib.testers(sys); u.invitedAt = t - 3000e3; }
    Object.keys(c.atTesting || {}).forEach(function (id, i) {
      if (!u.scenarios[id]) u.scenarios[id] = { status: c.atTesting[id], at: t - (6 - i) * 600e3 };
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
    (content(sys).scenarios || []).forEach(function (s) { if (!u.scenarios[s.id] || u.scenarios[s.id].status !== 'passed') u.scenarios[s.id] = { status: 'passed', at: t - 200e3 }; });
    lib.syncMilestones(sys);
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-uat-results', kind: 'uat-results', title: 'User testing results · Version ' + ((sys.revision && sys.revision.working) || 1), stage: 'uat',
      version: (sys.revision && sys.revision.working) || 1, status: 'draft',
      href: AIAE.nav ? AIAE.nav.href('uat', { sys: sys.id, view: 'testing' }) : 'uat.html?sys=' + sys.id + '&view=testing',
      builtFrom: ['art-evidence-report'], at: t
    });
  };

  AIAE.defineStageInit('uat', function () { return { deployed: false, invited: [], scenarios: {}, issues: [] }; });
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
    var u = sys.uat || {};
    if (!u.deployed || !(u.invited && u.invited.length)) return 'release';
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
})();
