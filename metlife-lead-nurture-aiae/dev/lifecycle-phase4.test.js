const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--width', String(width), '--wait', '700', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 12 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    assert.equal(report.eval?.evalError, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}
const ANY = 'context.html?sys=in-lead-nurturing&view=conversation&at=context.questions&u=1';

test('the handover review lists release documents and the required draft-case label', () => {
  const [r] = browser(`(() => {
    const A = AIAE, K = A.golive, M = A.model;
    const sys = M.build(M.spineFor(A.ctx().sys), 'golive.readiness');
    const docs = K.requiredDocuments(sys);
    const text = docs.map(d => d.sections.map(s => s.title + ' ' + s.body).join(' ')).join(' ');
    const filled = K.fill(sys, '{digest}');
    return { roles: A.GATES.golive.roles, label: A.GATES.golive.label, names: docs.map(d => d.name), digest: filled, hasToken: text.indexOf('{digest}') !== -1,
      cleanup: /cleanup/i.test(text), prLinks: /pull request/i.test(text), uatSheet: /Draft SIT, QA and UAT material/.test(text), limits: /Known limitations/i.test(text), access: /Access MetLife needs/i.test(text) };
  })()`, [ANY], 9691);
  assert.deepEqual(r.roles, ['deploymentOwner', 'uatTech']);
  assert.equal(r.label, 'Handover accepted');
  assert.equal(r.names.length, 9);
  assert.match(r.digest, /^sha256:[0-9a-f]{20}…$/);
  assert.equal(r.hasToken, true);
  assert.ok(r.cleanup && r.prLinks && r.uatSheet && r.limits && r.access);
});

test('MetLife confirms its PR checks, CI build and UAT deployment, and AIAE records who and when', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, D = A.delivery, L = A.lifecycle;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const review = M.build(spine, 'enterprise.review'), deployed = M.build(spine, 'enterprise.deployed');
    const ms = (s, id) => L.milestones(s, 'enterprise').filter(m => m.id === id)[0].value;
    return {
      review: { pr: ms(review, 'enterprisePr'), ci: ms(review, 'enterpriseCi'), uat: ms(review, 'uatDeployed'), gate: review.gates.enterprise.status },
      deployed: { pr: ms(deployed, 'enterprisePr'), ci: ms(deployed, 'enterpriseCi'), uat: ms(deployed, 'uatDeployed'), gate: deployed.gates.enterprise.status, who: D.slice(deployed).confirmed.uatDeployed.by, at: !!D.slice(deployed).deployedAt },
      prs: D.prRefs(deployed).length, tasks: A.buildPipeline.codeTasks(deployed).length, digest: D.digest(deployed), same: D.digest(deployed) === D.digest(deployed),
      steps: D.CONFIRM_STEPS.map(s => s.id), ok: D.confirm(review, 'bogus', 'x', 1)
    };
  })()`, [ANY], 9692);
  assert.deepEqual([r.review.pr, r.review.ci, r.review.uat], [1, 1, 0]);
  assert.notEqual(r.review.gate, 'approved');
  assert.deepEqual([r.deployed.pr, r.deployed.ci, r.deployed.uat], [1, 1, 1]);
  assert.ok(r.deployed.who);
  assert.equal(r.deployed.at, true);
  assert.equal(r.prs, r.tasks);
  assert.equal(r.same, true);
  assert.match(r.digest, /^sha256:/);
  assert.deepEqual(r.steps, ['enterprisePr', 'enterpriseCi', 'uatDeployed']);
  assert.equal(r.ok, false);
});

test('the MetLife delivery reference shows the handover package without AIAE confirmation controls', () => {
  const [open, pending] = browser(`(() => ({
    cards: document.querySelectorAll('.p-enterprise-flows .c-card').length,
    confirms: [...document.querySelectorAll('[data-action="enterprise-confirm"]')].map(b => b.dataset.milestone),
    pkg: document.querySelector('[data-tour="enterprise-package"]')?.textContent.replace(/\\s+/g, ' ') || '',
    prs: document.querySelectorAll('.p-enterprise-prs li').length,
    externalLinks: [...document.querySelectorAll('main a')].filter(a => /^https?:/.test(a.getAttribute('href') || '')).length
  }))()`, [
    'enterprise.html?sys=in-lead-nurturing&view=delivery&at=enterprise.review&u=1&coach=0',
    'enterprise.html?sys=in-lead-nurturing&view=delivery&at=golive.done&u=1&coach=0'
  ], 9693);
  assert.equal(open.cards, 3);
  assert.deepEqual(open.confirms, []);
  assert.match(open.pkg, /Image digest.*sha256:/);
  assert.match(open.pkg, /UAT sheet/);
  assert.ok(open.prs >= 5);
  assert.equal(open.externalLinks, 0);
  assert.deepEqual(pending.confirms, []);
});

test('a UAT case can be Pass, Fail or Blocked, and a non-pass creates a linked Azure Boards bug that a person closes', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, UL = A.uatLib, B = A.boards;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const sys = M.build(spine, 'uat.testing');
    const first = UL.caseList(sys)[0], second = UL.caseList(sys)[1];
    const noComment = UL.recordCase(sys, first.id, { actual: 'x', outcome: 'blocked' }, 'p-rohan', 1);
    const noFail = UL.recordCase(sys, second.id, { actual: 'x', outcome: 'failed' }, 'p-rohan', 1);
    const blocked = UL.recordCase(sys, first.id, { actual: 'x', comment: 'The UAT environment was not reachable', outcome: 'blocked' }, 'p-rohan', 2);
    const countsBlocked = UL.counts(sys);
    const failed = UL.recordCase(sys, second.id, { actual: 'x', comment: 'Wrong result', outcome: 'failed' }, 'p-rohan', 3);
    const t1 = B.ticketForCase(sys, first.id), t2 = B.ticketForCase(sys, second.id);
    const stateWhileOpen = [t1.state, t2.state];
    UL.recordCase(sys, second.id, { actual: 'fixed', outcome: 'passed' }, 'p-rohan', 4);
    const retested = B.ticketForCase(sys, second.id).state;
    sys.gates.acceptance.status = 'approved';
    const closed = B.ticketForCase(sys, second.id).state;
    const none = B.ticketForCase(sys, UL.caseList(sys)[5].id);
    return { noComment: noComment.ok, noFail: noFail.ok, blocked: blocked.ok, blockedReady: countsBlocked.ready, blockedN: countsBlocked.blocked,
      failed: failed.ok, type: t2.type, reqs: t2.reqs, caseReq: second.req, stateWhileOpen, retested, closed, none, assignee: t2.assignees[0].kind, ids: t1.id !== t2.id };
  })()`, [ANY], 9694);
  assert.equal(r.noComment, false);
  assert.equal(r.noFail, false);
  assert.equal(r.blocked, true);
  assert.equal(r.blockedReady, false);
  assert.equal(r.blockedN, 1);
  assert.equal(r.failed, true);
  assert.equal(r.type, 'Bug');
  assert.deepEqual(r.reqs, [r.caseReq]);
  assert.deepEqual(r.stateWhileOpen, ['To Do', 'To Do']);
  assert.equal(r.retested, 'Review');
  assert.equal(r.closed, 'Closed');
  assert.equal(r.none, null);
  assert.equal(r.assignee, 'person');
  assert.equal(r.ids, true);
});

test('the MetLife testing reference does not execute UAT or open an environment', () => {
  const [open, signed] = browser(`(() => ({
    outcomes: [...document.querySelectorAll('[data-uat-case]')][0]?.querySelectorAll('[name="outcome"]').length,
    returnForm: !!document.querySelector('[data-form="uat-return-results"]'),
    correctionFields: [...document.querySelectorAll('[data-form="uat-return-results"] [name]')].map(el => el.name),
    environmentLink: !!document.querySelector('[data-uat-open-system]'),
    approval: !!document.querySelector('[data-action="gate-approve"]'),
    env: document.querySelector('.p-uat-manual-url')?.textContent.replace(/\\s+/g, ' ') || '',
    stepper: document.querySelectorAll('.p-uat-stepper').length,
    acceptanceLink: !!document.querySelector('main a[href*="acceptance.html"]'),
    subtitle: document.querySelector('.s-subhead, .s-pagehead')?.textContent.replace(/\\s+/g, ' ') || ''
  }))()`, [
    'uat.html?sys=in-lead-nurturing&view=testing&at=uat.testing&u=1&coach=0',
    'uat.html?sys=in-lead-nurturing&view=testing&at=uat.signedoff&u=1&coach=0'
  ], 9695);
  assert.equal(open.outcomes, undefined);
  assert.equal(open.returnForm, true);
  assert.deepEqual(open.correctionFields, ['caseIds', 'requirementId', 'candidateCommit', 'environment', 'expected', 'actual', 'severity', 'owner', 'resultsFile']);
  assert.equal(open.environmentLink, false);
  assert.equal(open.approval, false);
  assert.equal(open.env, '');
  assert.equal(open.stepper, 0);
  assert.equal(open.acceptanceLink, false);
  assert.equal(signed.acceptanceLink, false);
});

test('acceptance records accept, defer or reject with a reason, lists the defects and the tickets a person closes', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, D = A.delivery;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const sys = M.build(spine, 'acceptance.review');
    const review = D.reviewTickets(sys).filter(t => /^T-\\d+ · /.test(t.title)).length, tasks = A.buildPipeline.codeTasks(sys).length;
    const before = D.acceptance(sys).decision;
    D.decide(sys, 'defer', { by: sys.approvers.businessOwner, reason: 'Two UAT cases still fail' });
    const deferred = JSON.parse(JSON.stringify(D.acceptance(sys)));
    const audit = sys.audit.filter(a => a.gate === 'acceptance').length;
    const accepted = M.build(spine, 'acceptance.approved');
    return { review, tasks, before, deferred, audit, acceptedDecision: D.acceptance(accepted).decision, acceptedStatus: accepted.status,
      closedAfter: A.boards.snapshot(accepted).items.filter(i => /^T-\\d+ · /.test(i.title)).every(i => i.state === 'Closed'), defects: D.remainingDefects(sys).length };
  })()`, [ANY], 9696);
  assert.equal(r.review, r.tasks);
  assert.equal(r.before, null);
  assert.equal(r.deferred.decision, 'defer');
  assert.equal(r.deferred.reason, 'Two UAT cases still fail');
  assert.ok(r.audit >= 0);
  assert.equal(r.acceptedDecision, 'accept');
  assert.equal(r.acceptedStatus, 'in-use');
  assert.equal(r.closedAfter, true);
});

test('the acceptance reference leaves the decision with MetLife outside AIAE', () => {
  const [r] = browser(`(() => {
    const text = document.querySelector('main')?.textContent.replace(/\\s+/g, ' ') || '';
    const cards = ['acceptance-defects', 'acceptance-tickets', 'acceptance-conditions'].map(k => !!document.querySelector('[data-tour="' + k + '"]'));
    const secondary = [...document.querySelectorAll('.c-gatebar button')].map(b => b.textContent.replace(/\\s+/g, ' ').trim());
    return { cards, text: text.slice(0, 500), secondary,
      resultsLink: !!document.querySelector('main a[href*="uat.html"]') };
  })()`, ['acceptance.html?sys=in-lead-nurturing&view=decision&at=acceptance.review&u=1&coach=0'], 9697);
  assert.deepEqual(r.cards, [false, false, false]);
  assert.match(r.text, /MetLife makes the POC acceptance decision/);
  assert.deepEqual(r.secondary, []);
  assert.equal(r.resultsLink, true);
});

test('the handover package is prepared on its own once the final evidence is approved', () => {
  const [r] = browser(`(async () => {
    const A = AIAE;
    const url = new URL(location.href); url.searchParams.delete('at'); url.searchParams.delete('preview'); url.searchParams.delete('freeze');
    history.replaceState(null, '', url.href);
    A.preview = false;
    const id = A.ctx().sys.id;
    A.store.commit('No package yet', st => { const s = st.systems[id]; s.fixture = false; s.golive.documents = {}; delete s.jobs['golive.prepare']; });
    const mount = A.registry.pages['go-live'].views.readiness.mount;
    mount(A.ctx());
    const wait = ms => new Promise(r => setTimeout(r, ms));
    for (let i = 0; i < 80; i++) { const s = A.store.sys(id); if (s.jobs['golive.prepare'] && s.jobs['golive.prepare'].status === 'done') break; await wait(100); }
    const s = A.store.sys(id);
    return { job: s.jobs['golive.prepare'] && s.jobs['golive.prepare'].status, present: A.golive.documentReadiness(s).present, total: A.golive.documentReadiness(s).total };
  })()`, ['go-live.html?sys=in-lead-nurturing&view=readiness&at=test.approved&u=1&speed=instant&coach=0'], 9698);
  assert.equal(r.job, 'done');
  assert.equal(r.present, r.total);
  assert.equal(r.total, 9);
});
