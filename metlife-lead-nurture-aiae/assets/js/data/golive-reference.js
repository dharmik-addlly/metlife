/* AIAE Lead Management — data/golive-reference.js. Page 20: read-only SAMPLE handover package for the client walkthrough.
 * It reads the Page 19 test sample (counts, finding, untested cases, reasons, owners) and the Page 18 reference manifest, so the
 * handover can never disagree with them. Nothing here writes to a project, records a decision or creates a signature.
 * Data file rule: registration helpers only, no DOM. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var LABEL = { ready: 'Ready for review', open: 'Open items', unavailable: 'Not available' };

  function first(v) { return Array.isArray(v) ? v[0] : v; }
  function person(sys, role) {
    var id = first(sys.approvers && sys.approvers[role]), p = id && AIAE.person && AIAE.person(id);
    return { id: id || null, name: p ? p.name : 'Not assigned' };
  }

  /* Market wording. The sample story is identical; only names, times and channels differ. */
  var MARKET = {
    JP: { env: 'Japan POC', window: 'Quiet hours 21:00–08:00 JST (proposed; confirm with Compliance)', channels: 'email', queue: 'Salesforce advisor queue', tz: 'JST',
          checks: 'Run the agreed J-01 to J-04 comparison once MetLife supplies the deployed POC outputs' },
    IN: { env: 'India', window: 'Contact window 09:00–21:00 IST (proposed; confirm with Compliance)', channels: 'email, SMS and WhatsApp (approved templates only)', queue: 'sales and call-centre destinations', tz: 'IST',
          checks: 'Run the template and destination cases once MetLife confirms the reviewed templates and sandbox destinations' }
  };

  /* Untested and resolved items, one record per shared reason. Reasons, owners and next actions come from the Page 19 model. */
  function openItems(t, sys) {
    var items = [], f = t.failure, fc = f.caseRecord;
    if (fc) {
      items.push({ id: 'OI-01', kind: 'resolved', status: 'resolved', title: f.id + ' · ' + fc.title + ' (' + fc.testId + ')',
        reason: f.cause, resolution: 'Corrected in Candidate 03 at the send step and retested in run 2. The approved expected result was not changed.',
        owner: 'Independent testing', next: 'None. The run 1 failure stays on record.', cases: [fc], run1: fc.run1.observed, run2: fc.run2.observed });
    }
    var groups = [];
    t.untested.forEach(function (x) {
      var r = x.run2, k = r.status + '|' + r.reason, g = groups.filter(function (o) { return o.k === k; })[0];
      if (!g) { g = { k: k, status: r.status, reason: r.reason, owner: r.owner, next: r.next, cases: [] }; groups.push(g); }
      g.cases.push(x);
    });
    groups.forEach(function (g, i) {
      var scs = [];
      g.cases.forEach(function (x) { if (scs.indexOf(x.scenarioId) === -1) scs.push(x.scenarioId); });
      items.push({ id: 'OI-' + String(i + 2).padStart(2, '0'), kind: 'untested', status: g.status, title: g.cases.length + (g.cases.length === 1 ? ' case' : ' cases') + ' · ' + scs.join(', '),
        reason: g.reason, owner: g.owner, next: g.next, cases: g.cases });
    });
    // Regression is already represented by the task-case items above. Other
    // system checks retain their own scope and never inflate task-case totals.
    t.finalChecks.filter(function (check) { return check.id !== 'regression'; }).forEach(function (check) {
      ['failed', 'blocked', 'unrun'].forEach(function (status) {
        if (!check[status]) return;
        var assigned = person(sys, 'uatTech');
        items.push({ id: 'OI-SYS-' + check.id + '-' + status, kind: 'system-check', status: status,
          title: check.label + ' · ' + check[status] + ' system checks',
          reason: check.note || check.detail,
          owner: assigned.id ? assigned.name + ' · QA and UAT lead' : 'QA and UAT lead · not assigned',
          next: check.id === 'accessibility' ? 'Arrange the qualified language and accessibility review, then record the outstanding check results.' : 'Resolve the stated prerequisite or finding and rerun the outstanding system checks.',
          checkId: check.id, checkCount: check[status], cases: [] });
      });
    });
    return items;
  }

  function packageItems(sys, t, b, mk, items) {
    var c2 = t.counts.run2, c1 = t.counts.run1, f = t.failure, M = MARKET[mk];
    var attempted = c2.passed + c2.failed, untested = c2.blocked + c2.unrun;
    var open = items.filter(function (x) { return x.status !== 'resolved'; });
    var rows = (b && b.manifest || []).map(function (m) { return m.path + ' · ' + m.operation + ' · ' + m.taskId + ' · ' + (m.requirements || []).join(', '); });
    return [
      { id: 'manifest', group: 'Candidate', name: 'Source and change manifest', icon: 'git-branch', status: 'ready', role: 'deploymentOwner',
        summary: 'The files and bounded changes that make up Candidate 03.',
        availability: 'Sample · opens in the reader',
        sections: [
          { title: 'Candidate', lines: ['Candidate 03: a bounded correction of Candidate 02, which was independently reviewed in Build.', 'Hashes are not recorded in this sample. No repository, commit or pull request exists here.'] },
          { title: 'Reference manifest from Build', lines: rows.length ? rows : ['No reference manifest is available.'] },
          { title: 'Correction made in Candidate 03', lines: ['Before: ' + f.before, 'After: ' + f.after, 'Approved expected results, supplied priority scores and human-owned edits are unchanged.'] }
        ] },
      { id: 'setup', group: 'Candidate', name: 'Setup and configuration guide', icon: 'wrench', status: 'ready', role: 'opsOwner',
        summary: 'What the receiving team needs before a clean setup, and the settings that matter.',
        availability: 'Sample · opens in the reader',
        sections: [
          { title: 'Before setup', lines: ['Access to the receiving environment, approved and granted by MetLife.', 'Credentials held in the vault by reference. They are never typed into AIAE or sent by email.', 'The approved cases and fixtures from the Test stage.'] },
          { title: 'Settings that matter', lines: ['Consent is checked again at the moment of sending (the Candidate 03 correction).', M.window + '.', 'At most 3 follow-ups per lead.', 'Channels in scope: ' + M.channels + '.'] },
          { title: 'Clean setup check', lines: ['The receiving team performs a clean setup from this package. That exercise has not happened; it is not part of this prototype.'] }
        ] },
      { id: 'data', group: 'Candidate', name: 'Data and migration notes', icon: 'database', status: 'open', role: 'opsOwner',
        summary: 'What the data design approves and what has not been proven by running it.',
        availability: 'Sample · opens in the reader',
        sections: [
          { title: 'Approved in Data', lines: ['Source mapping, lead flow and the data model were approved in the Data stage for this application.', 'Sample data only. No customer records were used.'] },
          { title: 'Not proven', lines: ['No database was created or migrated, so a fresh setup and an upgrade have not been compared.', 'Constraint behaviour, restart durability and restore have not been run.'] },
          { title: 'Next action', lines: ['The receiving team verifies migrations against its approved database before relying on the data model. Owner: MetLife Platform and Data.'] }
        ] },
      { id: 'results', group: 'Quality evidence', name: 'Case and result summary', icon: 'list-check', status: 'open', role: 'uatTech',
        summary: attempted + ' of ' + t.total + ' approved cases attempted; ' + untested + ' remain untested.',
        availability: 'Sample · opens in the reader',
        sections: [
          { title: 'Result by run', lines: ['Run 1 on Candidate 02: ' + c1.passed + ' passed · ' + c1.failed + ' failed · ' + c1.blocked + ' blocked · ' + c1.unrun + ' not run.', 'Run 2 on Candidate 03: ' + c2.passed + ' passed · ' + c2.failed + ' failed · ' + c2.blocked + ' blocked · ' + c2.unrun + ' not run.', 'Blocked and not-run cases are never counted as passed.'] },
          { title: 'Finding ' + f.id, lines: ['A consent case failed in run 1: ' + f.timeline + '.', 'Candidate 03 corrected it and the case passed in run 2. The original result is kept.'] },
          { title: 'Final system checks', lines: t.finalChecks.map(function (k) { return k.label + ': ' + k.passed + ' of ' + k.total + ' passed' + (k.blocked ? ' · ' + k.blocked + ' blocked' : '') + (k.unrun ? ' · ' + k.unrun + ' not run' : ''); }) },
          { title: 'Evidence status', lines: ['These are sample results shown to explain the stage. No test ran in this prototype.'] }
        ] },
      { id: 'limits', group: 'Quality evidence', name: 'Known limitations and open items', icon: 'flag', status: 'open', role: 'deploymentOwner',
        summary: open.length + ' open items travel with the package; ' + f.id + ' is resolved.',
        availability: 'Sample · opens in the reader',
        sections: [{ title: 'Open items', lines: open.map(function (o) { return o.title + ': ' + o.reason + ' Owner: ' + o.owner + '. Next: ' + o.next; }) },
          { title: 'Resolved', lines: [f.id + ' (consent at send time) was corrected in Candidate 03 and retested.'] },
          { title: 'Always true of this package', lines: ['Sample results are not execution evidence.', 'Formal MetLife SIT, QA and UAT have not started.', 'No deployment has taken place.'] }] },
      { id: 'operations', group: 'Run and support', name: 'Operations guidance', icon: 'activity', status: 'ready', role: 'opsOwner',
        summary: 'Daily checks, what to do when something looks wrong, and how to return to a previous version.',
        availability: 'Sample · opens in the reader',
        sections: [
          { title: 'Daily', lines: ['Open System health and confirm each step of the lead flow.', 'Confirm the consent, follow-up and ' + (mk === 'JP' ? 'quiet-hour' : 'contact-window') + ' guardrails are on.'] },
          { title: 'If something looks wrong', lines: ['Messages stop: check the channel step first.', 'A lead was contacted without consent: pause sending, then contact Compliance the same day.'] },
          { title: 'Rollback', lines: ['The Deployment Owner can return to the previous version. Records are kept. Monitoring starts only after MetLife accepts the work.'] }
        ] },
      { id: 'validation', group: 'Run and support', name: 'MetLife validation guide', icon: 'clipboard-check', status: 'ready', role: 'uatBiz',
        summary: 'How MetLife runs its own SIT, QA and UAT from the approved cases.',
        availability: 'Sample · opens in the reader',
        sections: [
          { title: 'What MetLife does', lines: ['Runs the approved cases in its own SIT and UAT environments and keeps the authoritative results.', 'Records any failure with the case, candidate, expected and actual result, evidence and owner.'] },
          { title: 'Where AIAE stops', lines: ['AIAE work on this candidate ends at handover. Formal acceptance is a MetLife decision made outside AIAE.', 'Results return to AIAE only if a correction to the handed-over candidate is needed.'] },
          { title: 'Start here', lines: [M.checks + '.'] }
        ] },
      { id: 'delivery', group: 'Run and support', name: 'Delivery record: pull requests, image digest, deployment', icon: 'package', status: 'unavailable', role: 'deploymentOwner',
        summary: 'Not produced in this prototype.',
        availability: 'Not available',
        sections: [{ title: 'Why it is not here', lines: ['This prototype creates no pull requests, container images or deployments, so there is nothing to list.', 'A real handover would include this record. It remains a deferred requirement.'] }] }
    ];
  }

  function build(sys) {
    var T = AIAE.testReference, B = AIAE.buildModel;
    if (!sys || !T) return null;
    var t = T.build(sys); if (!t) return null;
    var mk = sys.market === 'IN' ? 'IN' : 'JP', b = B && B.reference ? B.reference(sys) : null;
    var items = openItems(t, sys), pkg = packageItems(sys, t, b, mk, items);
    pkg.forEach(function (p) { p.owner = person(sys, p.role); p.statusLabel = LABEL[p.status]; });
    var c2 = t.counts.run2, c1 = t.counts.run1;
    var roles = [
      { role: 'deploymentOwner', title: 'Deployment Owner', duty: 'Receives the package and checks it is complete.' },
      { role: 'uatTech', title: 'QA and UAT lead', duty: 'Reviews the test evidence and every open item.' },
      { role: 'uatBiz', title: 'Business UAT approver', duty: 'Leads MetLife business testing after receipt.' },
      { role: 'opsOwner', title: 'Operations Owner', duty: 'Runs the package once MetLife accepts it.' },
      { role: 'compliance', title: 'Compliance', duty: 'Answers consent and contact-rule questions.' }
    ].map(function (r) { var p = person(sys, r.role); return { role: r.role, title: r.title, duty: r.duty, name: p.name, id: p.id }; });
    return {
      reference: true, market: mk, env: MARKET[mk].env, candidate: t.candidates.corrected, tested: t.candidates.tested, dataset: t.dataset,
      test: t, counts: { run1: c1, run2: c2 }, total: t.total, attempted: c2.passed + c2.failed, untested: c2.blocked + c2.unrun,
      package: pkg, open: items, roles: roles,
      phases: [
        { key: 'prepare', label: 'Prepare the package', state: 'done', note: 'Sample package assembled with open items listed.' },
        { key: 'review', label: 'Recipient review', state: 'current', note: 'Named recipients check completeness and open items.' },
        { key: 'testing', label: 'MetLife testing and acceptance', state: 'outside', note: 'MetLife runs SIT, QA and UAT and decides. Outside AIAE.' },
        { key: 'deploy', label: 'Deployment', state: 'outside', note: 'MetLife owns every environment. Nothing deploys from here.' }
      ],
      labels: LABEL
    };
  }
  AIAE.handoverReference = { build: build, LABEL: LABEL };
})();
