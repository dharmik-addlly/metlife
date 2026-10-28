const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--width', String(width), '--wait', '600', '--eval', expression, ...pages], {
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

test('lifecycle v2.1 order: budget before build, handover then MetLife delivery then user testing then acceptance', () => {
  const [r] = browser(`(() => {
    const A = AIAE;
    return { gates: A.GATE_ORDER, stages: A.stages.map(s => s.key), weights: Object.values(A.STAGE_WEIGHTS).reduce((a, b) => a + b, 0),
      cps: A.CHECKPOINTS.filter(c => /^(plan\\.approved|budget|golive\\.done|enterprise|uat\\.release|acceptance)/.test(c)),
      stageGates: A.stages.filter(s => s.gate).every(s => A.GATES[s.gate].stage === s.key),
      gateStages: A.GATE_ORDER.every(k => A.GATES[k].substage || A.stage(A.GATES[k].stage).gate === k) };
  })()`, ['index.html'], 9631);
  assert.deepEqual(r.gates, ['context', 'repoBaseline', 'requirements', 'testCases', 'data', 'design', 'arb', 'plan', 'budget', 'preview', 'code', 'uatRelease', 'golive', 'enterprise', 'uat', 'acceptance']);
  assert.deepEqual(r.stages, ['context', 'requirements', 'data', 'design', 'plan', 'budget', 'build', 'test', 'golive', 'enterprise', 'uat', 'acceptance', 'monitor']);
  assert.equal(r.weights, 100);
  assert.deepEqual(r.cps, ['plan.approved', 'budget.review', 'budget.approved', 'golive.done', 'enterprise.review', 'enterprise.deployed', 'uat.release', 'acceptance.review', 'acceptance.approved']);
  assert.equal(r.stageGates, true);
  assert.equal(r.gateStages, true);
});

test('monitoring starts when the POC is accepted, not when the handover is approved', () => {
  const [r] = browser(`(() => {
    const M = AIAE.model;
    const spine = M.spineFor(AIAE.ctx().sys);
    AIAE.jobs.stopTimers();
    const handedOver = M.build(spine, 'golive.done'), enterprise = M.build(spine, 'enterprise.deployed'), accepted = M.build(spine, 'acceptance.approved');
    const stage = s => AIAE.lifecycle.stage(s, 'monitor');
    return {
      handoverStatus: handedOver.status, handoverLive: handedOver.revision.live, handoverEnterprise: handedOver.gates.enterprise.status,
      enterpriseUat: enterprise.gates.uat.status, enterpriseGate: enterprise.gates.enterprise.status,
      acceptedStatus: accepted.status, acceptedLive: accepted.revision.live, acceptedAll: AIAE.GATE_ORDER.every(k => accepted.gates[k].status === 'approved'),
      monitorLocked: stage(handedOver).status, monitorOpen: stage(accepted).status
    };
  })()`, ['context.html?sys=in-lead-nurturing&view=conversation&at=context.questions&u=1'], 9632);
  assert.equal(r.handoverStatus, 'building');
  assert.equal(r.handoverLive, null);
  assert.notEqual(r.handoverEnterprise, 'approved');
  assert.equal(r.enterpriseGate, 'approved');
  assert.notEqual(r.enterpriseUat, 'approved');
  assert.equal(r.acceptedStatus, 'in-use');
  assert.equal(r.acceptedLive, 1);
  assert.equal(r.acceptedAll, true);
  assert.equal(r.monitorLocked, 'locked');
  assert.notEqual(r.monitorOpen, 'locked');
});

test('the code gate is automatic: it passes by itself when its PR and CI checks complete, and nobody can sign it', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, L = A.lifecycle;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const sys = M.build(spine, 'build.provisioning');   // coding waits for the deployed preview (06c)
    L.milestones(sys, 'build').forEach(m => L.setMilestone(sys, 'build', m.id, 1));
    const before = sys.gates.code.status;
    M.refreshGates(sys);
    const cap = L.canApprove(sys, 'code', sys.approvers.businessOwner);
    return { before, after: sys.gates.code.status, auto: sys.gates.code.auto, approvedBy: sys.gates.code.approvedBy, next: sys.gates.uatRelease.status, canSign: cap.ok, isAuto: L.isAutoGate('code'), roles: A.GATES.code.roles };
  })()`, ['context.html?sys=in-lead-nurturing&view=conversation&at=context.questions&u=1'], 9633);
  assert.equal(r.after, 'approved');
  assert.equal(r.auto, true);
  assert.equal(r.approvedBy, null);
  assert.notEqual(r.next, 'locked');
  assert.equal(r.canSign, false);
  assert.equal(r.isAuto, true);
  assert.deepEqual(r.roles, []);
});

test('Azure Boards uses To Do, In Progress, Review and Closed and has tickets for the new stages', () => {
  const [r] = browser(`(() => {
    const sys = AIAE.ctx().sys, snap = AIAE.boards.snapshot(sys);
    return { states: AIAE.boards.stateOrder, used: [...new Set(snap.items.map(i => i.state))], stages: [...new Set(snap.items.map(i => i.stage))],
      columns: [...document.querySelectorAll('.p-az-col')].map(c => c.getAttribute('data-state')) };
  })()`, ['boards.html?sys=in-lead-nurturing&view=board&at=acceptance.approved&u=1'], 9634);
  assert.deepEqual(r.states, ['To Do', 'In Progress', 'Review', 'Closed']);
  r.used.forEach(s => assert.ok(r.states.includes(s), s));
  ['budget', 'enterprise', 'acceptance'].forEach(s => assert.ok(r.stages.includes(s), s));
  assert.deepEqual(r.columns, ['to-do', 'in-progress', 'review', 'closed']);
});

test('the budget, MetLife delivery and acceptance pages render with their decision bar', () => {
  const results = browser(`(() => ({
    page: AIAE.nav.page(), h1: document.querySelector('h1')?.textContent.trim(),
    gateBar: !!document.querySelector('.c-gatebar'), tiles: document.querySelectorAll('.c-kpi').length,
    rail: [...document.querySelectorAll('.s-rail__row')].some(a => /Time & budget|MetLife delivery|Acceptance/.test(a.getAttribute('aria-label') || a.title || ''))
  }))()`, [
    'budget.html?sys=in-lead-nurturing&view=budget&at=budget.review&u=1',
    'enterprise.html?sys=in-lead-nurturing&view=delivery&at=enterprise.review&u=1',
    'acceptance.html?sys=in-lead-nurturing&view=decision&at=acceptance.review&u=1'
  ], 9635);
  assert.deepEqual(results.map(r => r.page), ['budget', 'enterprise', 'acceptance']);
  results.forEach(r => { assert.equal(r.gateBar, true, JSON.stringify(r)); assert.equal(r.rail, true, JSON.stringify(r)); });
  assert.ok(results[0].tiles >= 4);
  assert.ok(results[2].tiles >= 4);
  assert.match(results[0].h1, /time and budget/i);
});
