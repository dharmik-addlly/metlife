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

test('every coding task goes through the pipeline and the code gate passes by itself when all checks pass', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, P = A.buildPipeline;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const built = M.build(spine, 'build.review');
    const rows = P.taskStates(built);
    const tasks = P.codeTasks(built);
    const plan = A.content(built, 'plan').tasks;
    return {
      gate: built.gates.code.status, auto: built.gates.code.auto, by: built.gates.code.approvedBy, pipeline: P.state(built).status,
      checks: built.milestones.build.checksPassed, tasks: tasks.length, rows: rows.length,
      pr: [...new Set(rows.map(x => x.pr))], ci: [...new Set(rows.map(x => x.ci))], board: [...new Set(rows.map(x => x.board))], tests: [...new Set(rows.map(x => x.tests))],
      branch: rows[0].branch, humanCodeTask: plan.some(t => t.owner.type === 'human' && t.owner.id === 'prReviewer'),
      allAgents: tasks.every(t => t.owner.type === 'agent'), prChecks: P.PR_CHECKS, ciChecks: P.CI_CHECKS
    };
  })()`, [ANY], 9661);
  assert.equal(r.gate, 'approved');
  assert.equal(r.auto, true);
  assert.equal(r.by, null);
  assert.equal(r.pipeline, 'passed');
  assert.equal(r.checks, 1);
  assert.ok(r.tasks >= 5);
  assert.equal(r.rows, r.tasks);
  assert.deepEqual(r.pr, ['passed']);
  assert.deepEqual(r.ci, ['passed']);
  assert.deepEqual(r.board, ['In Progress']);
  assert.deepEqual(r.tests, ['waiting']);
  assert.match(r.branch, /\/t-\d+$/);
  assert.equal(r.humanCodeTask, false);
  assert.equal(r.allAgents, true);
  assert.ok(r.prChecks.includes('Veracode SAST') && r.prChecks.includes('SonarQube') && r.prChecks.includes('Secret scan'));
  assert.ok(r.ciChecks.includes('ACR') && r.ciChecks.includes('JFrog deps') && r.ciChecks.includes('CSA'));
});

test('a failing check blocks the task, the tasks after it wait, and fixing it lets the pipeline pass again', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, L = A.lifecycle, P = A.buildPipeline;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const sys = M.build(spine, 'build.review');
    const tasks = P.codeTasks(sys);
    const failing = tasks[2].id;
    sys.build.code.findings.push({ id: 'f-x', severity: 'blocker', state: 'open', req: tasks[2].reqs[0], title: 'The do-not-contact check is missing', path: 'src/consent/consent_check.py' });
    P.syncChecks(sys);
    const withBlocker = { checks: sys.build.milestones, ms: L.milestones(sys, 'build').filter(m => m.id === 'checksPassed')[0].value };
    sys.build.pipeline = { status: 'failed', startedAt: 1, finishedAt: null, failed: { task: failing, check: 'Test', detail: 'The do-not-contact check is missing' }, runs: 1 };
    const rows = P.taskStates(sys);
    const at = rows.map(x => x.task.id).indexOf(failing);
    const states = { before: rows.slice(0, at).every(x => x.pr === 'passed'), failed: rows[at].pr, ci: rows[at].ci, after: rows.slice(at + 1).every(x => x.pr === 'queued'), note: rows[at].note };
    sys.build.code.findings[sys.build.code.findings.length - 1].state = 'applied';
    sys.build.pipeline = { status: 'passed', startedAt: 1, finishedAt: 2, failed: null, runs: 2 };
    P.syncChecks(sys);
    const fixed = L.milestones(sys, 'build').filter(m => m.id === 'checksPassed')[0].value;
    L.invalidate(sys, 'code', 'The code changed');
    const reopened = { gate: sys.gates.code.status, ms: L.milestones(sys, 'build').filter(m => m.id === 'checksPassed')[0].value };
    return { withBlocker: withBlocker.ms, states, fixed, reopened, openBlockers: P.openBlockers(sys).length };
  })()`, [ANY], 9662);
  assert.equal(r.withBlocker, 0);
  assert.equal(r.states.before, true);
  assert.equal(r.states.failed, 'failed');
  assert.equal(r.states.ci, 'blocked');
  assert.equal(r.states.after, true);
  assert.match(r.states.note, /do-not-contact/);
  assert.equal(r.fixed, 1);
  assert.notEqual(r.reopened.gate, 'approved');
  assert.equal(r.reopened.ms, 0);
  assert.equal(r.openBlockers, 0);
});

test('Azure Boards has one ticket per coding task that AIAE moves and a person closes', () => {
  const results = browser(`(() => {
    const A = AIAE, sys = A.ctx().sys, snap = A.boards.snapshot(sys);
    const tasks = snap.items.filter(i => /^T-\\d+ · /.test(i.title));
    return { count: tasks.length, codeTasks: A.buildPipeline.codeTasks(sys).length, states: [...new Set(tasks.map(t => t.state))], who: [...new Set(tasks.map(t => t.assignees[0].kind))],
      approveTicket: snap.items.some(i => /Approve the code changes|checklist/.test(i.title)), reqs: tasks.every(t => t.reqs.length > 0) };
  })()`, [
    'boards.html?sys=in-lead-nurturing&view=work-items&at=plan.approved&u=1',
    'boards.html?sys=in-lead-nurturing&view=work-items&at=build.review&u=1',
    'boards.html?sys=in-lead-nurturing&view=work-items&at=test.evidence&u=1',
    'boards.html?sys=in-lead-nurturing&view=work-items&at=acceptance.approved&u=1'
  ], 9663);
  const [planned, coding, tested, accepted] = results;
  assert.ok(planned.count >= 5);
  assert.equal(planned.count, planned.codeTasks);
  assert.deepEqual(planned.states, ['To Do']);
  assert.deepEqual(coding.states, ['In Progress']);
  assert.deepEqual(tested.states, ['Review']);
  assert.deepEqual(accepted.states, ['Closed']);
  assert.deepEqual(coding.who, ['agent']);
  assert.equal(coding.approveTicket, false);
  assert.equal(coding.reqs, true);
});

test('final system testing runs after the task tests and the evidence approval waits for it', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, L = A.lifecycle, T = A.testLib;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const fixed = M.build(spine, 'test.fixed'), evidence = M.build(spine, 'test.evidence');
    const ms = (s, id) => L.milestones(s, 'test').filter(m => m.id === id)[0].value;
    const trace = T.traceability(evidence);
    const kinds = T.finalKinds(evidence).map(k => k.id);
    return {
      fixed: { done: T.finalDone(fixed), ms: ms(fixed, 'finalChecks'), ready: L.canApprove(fixed, 'uatRelease', fixed.approvers.businessOwner).ready, reasons: L.canApprove(fixed, 'uatRelease', fixed.approvers.businessOwner).reasons },
      evidence: { done: T.finalDone(evidence), ms: ms(evidence, 'finalChecks'), passed: T.finalKinds(evidence).every(k => k.passed === k.total) },
      kinds, traceRows: trace.length, traceOk: trace.every(x => x.passed === x.scenarios && x.defects === 0), traceTasks: trace.some(x => x.tasks.length > 0),
      weights: A.MILESTONES.test.reduce((a, m) => a + m[1], 0), job: !!A.registry.jobDefs['test.final']
    };
  })()`, [ANY], 9664);
  assert.equal(r.fixed.done, false);
  assert.equal(r.fixed.ms, 0);
  assert.equal(r.fixed.ready, false);
  assert.ok(r.fixed.reasons.some(x => /final system tests/i.test(x)), JSON.stringify(r.fixed.reasons));
  assert.equal(r.evidence.done, true);
  assert.equal(r.evidence.ms, 1);
  assert.equal(r.evidence.passed, true);
  assert.deepEqual(r.kinds, ['regression', 'journeys', 'integration', 'accessibility', 'security', 'recovery']);
  assert.ok(r.traceRows >= 6);
  assert.equal(r.traceOk, true);
  assert.equal(r.traceTasks, true);
  assert.equal(r.weights, 90);
  assert.equal(r.job, true);
});

test('the task pipeline, what changed and final testing screens show the new flow without a code approval', () => {
  const results = browser(`(() => {
    const text = document.querySelector('main')?.textContent.replace(/\\s+/g, ' ') || '';
    return {
      page: AIAE.nav.page(), view: AIAE.ctx().view,
      rows: document.querySelectorAll('.p-build-pipeline tbody tr').length,
      flows: document.querySelectorAll('.p-build-checkflow').length,
      approveCode: document.querySelectorAll('[data-action="build-approve-code"]').length,
      checklist: document.querySelectorAll('[data-action="build-check"]').length,
      runFinal: !!document.querySelector('[data-action="test-run-final"]'),
      finalRows: document.querySelectorAll('.c-table tbody tr').length,
      text: text.slice(0, 600)
    };
  })()`, [
    'build.html?sys=in-lead-nurturing&view=pipeline&at=build.review&u=1&coach=0',
    'build.html?sys=in-lead-nurturing&view=changes&at=build.review&u=1&coach=0',
    'test.html?sys=in-lead-nurturing&view=final&at=test.fixed&u=1&coach=0',
    'test.html?sys=in-lead-nurturing&view=final&at=test.evidence&u=1&coach=0'
  ], 9665);
  const [pipeline, changes, finalOpen, finalDone] = results;
  assert.equal(pipeline.view, 'pipeline');
  assert.ok(pipeline.rows >= 5);
  assert.equal(pipeline.flows, 2);
  assert.match(pipeline.text, /passed their PR and CI checks/);
  assert.equal(changes.approveCode, 0);
  assert.equal(changes.checklist, 0);
  assert.match(changes.text, /PR and CI checks passed|Checks passed automatically/);
  assert.equal(finalOpen.view, 'final');
  assert.equal(finalOpen.runFinal, true);
  assert.equal(finalDone.runFinal, false);
  assert.match(finalDone.text, /Final system tests passed/);
});

test('the pipeline job runs by itself after coding, passes every task, and the code gate approves itself', () => {
  const [r] = browser(`(async () => {
    const A = AIAE;
    const url = new URL(location.href); url.searchParams.delete('at'); url.searchParams.delete('preview'); url.searchParams.delete('freeze');
    history.replaceState(null, '', url.href);
    A.preview = false;
    const id = A.ctx().sys.id;
    A.store.commit('Reset the pipeline', st => {
      const s = st.systems[id];
      s.fixture = false;
      s.build.pipeline = { status: 'idle', startedAt: null, finishedAt: null, failed: null, runs: 0 };
      s.milestones.build.checksPassed = 0;
      Object.assign(s.gates.code, { status: 'not-ready', approvedAt: null, approvedBy: null, auto: false, signoffs: {} });
      delete s.jobs['build.pipeline'];
    });
    const wait = (ms) => new Promise(r => setTimeout(r, ms));
    let started = null, tries = 0;
    while (tries++ < 120) {
      const s = A.store.sys(id);
      if (!started && s.jobs['build.pipeline']) started = s.jobs['build.pipeline'].status;
      if (s.gates.code.status === 'approved') break;
      await wait(100);
    }
    const s = A.store.sys(id), rows = A.buildPipeline.taskStates(s);
    return { started, gate: s.gates.code.status, auto: s.gates.code.auto, pipeline: s.build.pipeline.status, runs: s.build.pipeline.runs, job: s.jobs['build.pipeline'] && s.jobs['build.pipeline'].status,
      steps: s.jobs['build.pipeline'] && s.jobs['build.pipeline'].steps.length, tasks: rows.length, pr: [...new Set(rows.map(x => x.pr))], checks: s.milestones.build.checksPassed, next: s.gates.uatRelease.status };
  })()`, ['build.html?sys=in-lead-nurturing&view=pipeline&at=build.review&u=1&speed=instant&coach=0'], 9666);
  assert.ok(['running', 'done'].includes(r.started), r.started);
  assert.equal(r.job, 'done');
  assert.equal(r.gate, 'approved');
  assert.equal(r.auto, true);
  assert.equal(r.pipeline, 'passed');
  assert.equal(r.runs, 1);
  assert.equal(r.steps, r.tasks);
  assert.deepEqual(r.pr, ['passed']);
  assert.equal(r.checks, 1);
});

test('a blocking finding makes the pipeline fail at its task and fixing it lets the next run pass', () => {
  const [r] = browser(`(async () => {
    const A = AIAE;
    const url = new URL(location.href); url.searchParams.delete('at'); url.searchParams.delete('preview'); url.searchParams.delete('freeze');
    history.replaceState(null, '', url.href);
    A.preview = false;
    const id = A.ctx().sys.id, wait = (ms) => new Promise(r => setTimeout(r, ms));
    const waitFor = async (fn) => { for (let i = 0; i < 150; i++) { if (fn(A.store.sys(id))) return true; await wait(100); } return false; };
    const task = A.buildPipeline.codeTasks(A.ctx().sys)[1];
    A.store.commit('Break a check', st => {
      const s = st.systems[id];
      s.fixture = false;
      s.build.code.findings.push({ id: 'f-demo', severity: 'blocker', state: 'open', req: task.reqs[0], title: 'The do-not-contact check is missing', path: 'src/consent/consent_check.py' });
      s.build.pipeline = { status: 'idle', startedAt: null, finishedAt: null, failed: null, runs: 0 };
      s.milestones.build.checksPassed = 0;
      Object.assign(s.gates.code, { status: 'not-ready', approvedAt: null, approvedBy: null, auto: false, signoffs: {} });
      delete s.jobs['build.pipeline'];
    });
    await waitFor(s => s.build.pipeline.status === 'failed');
    const failed = A.store.sys(id);
    const first = { pipeline: failed.build.pipeline.status, task: failed.build.pipeline.failed && failed.build.pipeline.failed.task, gate: failed.gates.code.status, checks: failed.milestones.build.checksPassed };
    A.store.commit('Apply the fix', st => { const f = st.systems[id].build.code.findings.filter(x => x.id === 'f-demo')[0]; f.state = 'applied'; });
    await waitFor(s => s.gates.code.status === 'approved');
    const done = A.store.sys(id);
    return { first, expectedTask: A.buildPipeline.codeTasks(done).filter(t => t.reqs.indexOf(task.reqs[0]) !== -1)[0].id, second: { pipeline: done.build.pipeline.status, gate: done.gates.code.status, runs: done.build.pipeline.runs, checks: done.milestones.build.checksPassed } };
  })()`, ['build.html?sys=in-lead-nurturing&view=pipeline&at=build.review&u=1&speed=instant&coach=0'], 9667);
  assert.equal(r.first.pipeline, 'failed');
  assert.equal(r.first.task, r.expectedTask);
  assert.notEqual(r.first.gate, 'approved');
  assert.equal(r.first.checks, 0);
  assert.equal(r.second.pipeline, 'passed');
  assert.equal(r.second.gate, 'approved');
  assert.ok(r.second.runs >= 1);
  assert.equal(r.second.checks, 1);
});
