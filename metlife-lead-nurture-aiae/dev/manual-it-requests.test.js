const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('AIAE only prepares ticket text and waits for a human-reported MetLife approval', () => {
  const expression = `(() => {
    const K = AIAE.accessKit;
    const sys = JSON.parse(JSON.stringify(AIAE.ctx().sys));
    sys.design.access = {};
    sys.design.manualRequests = {};
    const before = K.manualRequests(sys).find(r => r.id === 'dev');
    const fields = { confirmedBy: 'MetLife IT lead', evidence: 'MetLife approval reference', identity: 'service-id', scope: 'India dev POC', expires: '2099-01-01', attested: 'yes' };
    let missingEvidence = false, missingAttestation = false;
    try { K.recordMetLifeApproval(sys, 'dev', { ...fields, evidence: '' }, 'p-priya'); } catch (e) { missingEvidence = true; }
    try { K.recordMetLifeApproval(sys, 'dev', { ...fields, attested: '' }, 'p-priya'); } catch (e) { missingAttestation = true; }
    const stillWaiting = K.manualRequests(sys).find(r => r.id === 'dev');
    K.recordMetLifeApproval(sys, 'dev', fields, 'p-priya');
    const approvedRequest = K.manualRequests(sys).find(r => r.id === 'dev');
    const codingJob = AIAE.registry.jobDefs['build.run'];
    const codingBefore = codingJob.canStart(sys);
    for (const id of ['source', 'tools']) K.recordMetLifeApproval(sys, id, fields, 'p-priya');
    const codingAfter = codingJob.canStart(sys);
    K.setAccess(sys, 'repo', 'verified-grant', 'p-priya', Date.now(), { force: true, approvedBy: 'MetLife IT lead', expires: Date.now() - 1 });
    const expiredRejected = !codingJob.canStart(sys);
    const prototypeJob = AIAE.registry.jobDefs['design.prototype'];
    const prototypeAfterRequirements = prototypeJob.canStart(sys);
    sys.gates.requirements.status = 'pending';
    const prototypeBeforeRequirements = prototypeJob.canStart(sys);
    return { cards: document.querySelectorAll('[data-request]').length,
      approvalForms: document.querySelectorAll('[data-form=design-it-confirm]').length,
      ticketForms: document.querySelectorAll('[data-form=design-it-ticket]').length,
      copyButtons: document.querySelectorAll('[data-action=design-it-copy]').length,
      contents: document.querySelector('[data-request=dev] textarea')?.value || '',
      before: before.status, stillWaiting: stillWaiting.status, missingEvidence, missingAttestation,
      approved: approvedRequest.status, approvedGrant: approvedRequest.grants.every(g => g.status === 'verified-grant' && g.approvedBy === 'MetLife IT lead'),
      otherRequestsOpen: !K.previewGrants(sys).ok, codingBefore, codingAfter, expiredRejected, prototypeAfterRequirements, prototypeBeforeRequirements };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9586', '--fresh', '--wait', '700', '--eval', expression,
    'design.html?sys=in-lead-nurturing&view=it-requests&at=design.ready&u=1&coach=0'], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const report = JSON.parse(run.stdout)[0];
  assert.equal(report.ok, true, JSON.stringify(report));
  const r = report.eval;
  assert.equal(r.cards, 6);
  assert.equal(r.approvalForms, 6);
  assert.equal(r.ticketForms, 0);
  assert.equal(r.copyButtons, 6);
  assert.match(r.contents, /India dev AKS or ACA capacity/);
  assert.equal(r.before, 'needs-confirmation');
  assert.equal(r.stillWaiting, 'needs-confirmation');
  assert.equal(r.missingEvidence, true);
  assert.equal(r.missingAttestation, true);
  assert.equal(r.approved, 'approved');
  assert.equal(r.approvedGrant, true);
  assert.equal(r.otherRequestsOpen, true);
  assert.equal(r.codingBefore, false);
  assert.equal(r.codingAfter, true);
  assert.equal(r.expiredRejected, true);
  assert.equal(r.prototypeAfterRequirements, true);
  assert.equal(r.prototypeBeforeRequirements, false);
});

test('Demo tour visits IT requests and Registration & ARB before prototype versions', () => {
  const root = path.resolve(__dirname, '..');
  const find = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9585', '--fresh', '--wait', '500', '--eval',
    `(() => { const s = AIAE.registry.tourSteps; const i = s.findIndex(x => x.id === 'T43AA'); const a = s.findIndex(x => x.id === 'T39'); return { index: i, sequence: s.slice(a, a + 9).map(x => x.id), page: s[i]?.page, view: s[i]?.params.view, highlight: s[i]?.highlight, tabs: AIAE.stage('design').views.map(v => v.key) }; })()`,
    'design.html?sys=in-lead-nurturing&view=it-requests&at=design.done&u=1&coach=0'],
  { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(find.status, 0, find.stdout + find.stderr);
  const route = JSON.parse(find.stdout)[0].eval;
  assert.deepEqual(route.sequence, ['T39', 'T43A', 'T43AA', 'T43AB', 'T43AC', 'T43B', 'T43C', 'T43D', 'T40']);
  assert.deepEqual(route.tabs, ['architecture', 'it-requests', 'governance', 'prototype', 'preview']);
  assert.equal(route.page, 'design');
  assert.equal(route.view, 'it-requests');
  assert.equal(route.highlight, 'it-requests');
  const open = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9584', '--fresh', '--wait', '700', '--eval',
    `({step:AIAE.tour.activeStep()?.id, target:AIAE.tour.activeTarget(), view:AIAE.ctx().view, cards:document.querySelectorAll('[data-request]').length})`,
    ...['T43AA', 'T43AB', 'T43AC'].map((id, offset) =>
      `design.html?sys=in-lead-nurturing&view=it-requests&at=design.done&u=1&coach=0&tour=${route.index + offset}&tourId=${id}&demo=1&preview=1&freeze=1`),
    `design.html?sys=in-lead-nurturing&view=it-requests&at=design.done&u=1&coach=0&tour=0&tourId=T43AA&demo=1&preview=1&freeze=1`,
    `design.html?sys=in-lead-nurturing&view=it-requests&at=design.done&u=1&coach=0&tour=${route.index - 3}&demo=1&preview=1&freeze=1`],
  { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(open.status, 0, open.stdout + open.stderr);
  const reports = JSON.parse(open.stdout);
  ['T43AA', 'T43AB', 'T43AC'].forEach((id, i) => {
    const report = reports[i];
    assert.equal(report.ok, true, JSON.stringify(report));
    assert.equal(report.eval.step, id);
    assert.equal(report.eval.target.found, true);
    assert.equal(report.eval.view, 'it-requests');
    assert.equal(report.eval.cards, 6);
  });
  assert.equal(reports[3].eval.step, 'T43AA', 'stable ID wins over a stale numeric position');
  assert.equal(reports[4].eval.step, 'T43AA', 'legacy link recovers by its page and view');
});
