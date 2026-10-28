const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

const root = path.resolve(__dirname, '..');

function browser(port, expression, page) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', String(port), '--wait', '900', '--eval', expression, page
  ], { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout)[0].eval;
}

test('Requirements exposes complete review evidence and two change routes', () => {
  const result = browser(9671, `(() => ({
    requirements: document.querySelectorAll('.p-requirements-req').length,
    attributes: document.querySelectorAll('.p-requirements-req__attributes').length,
    traceRows: document.querySelectorAll('.p-requirements-trace tbody tr').length,
    correction: !!document.querySelector('[data-action="req-correction"]'),
    scopeChange: !!document.querySelector('[data-action="req-scope-change"]'),
    roles: AIAE.GATES.requirements.roles
  }))()`, 'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1&coach=0');

  assert.ok(result.requirements > 0);
  assert.equal(result.attributes, result.requirements);
  assert.equal(result.traceRows, result.requirements);
  assert.equal(result.correction, true);
  assert.equal(result.scopeChange, true);
  assert.deepEqual(result.roles, ['businessOwner', 'techLead']);
});

test('Requirements and test-case gates keep Data locked until every sign-off exists', () => {
  const result = browser(9672, `(() => {
    const A = AIAE, sys = A.ctx().sys;
    A.requirementsModel.markAllReviewed(sys, A.content(sys, 'requirements'));
    A.model.refreshGates(sys);
    const business = A.lifecycle.approve(sys, 'requirements', {
      by: sys.approvers.businessOwner, role: 'businessOwner', requestOthers: false
    });
    const afterBusiness = sys.gates.requirements.status;
    const technical = A.lifecycle.approve(sys, 'requirements', {
      by: sys.approvers.techLead, role: 'techLead', requestOthers: false
    });
    A.requirementsModel.markDrafted(sys);
    A.model.refreshGates(sys);
    const beforeCases = sys.gates.data.status;
    A.lifecycle.approveAsPersonas(sys, 'testCases');
    A.model.refreshGates(sys);
    return {
      businessApproved: business.approved,
      afterBusiness,
      technicalApproved: technical.approved,
      requirements: sys.gates.requirements.status,
      beforeCases,
      testCases: sys.gates.testCases.status,
      data: sys.gates.data.status,
      locked: A.requirementsModel.casesLocked(sys),
      types: A.requirementsModel.CASE_TYPES.map(item => item.key),
      prepare: ((sys.jobs || {})['data.prepare'] || {}).status || 'idle'
    };
  })()`, 'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1&coach=0');

  assert.equal(result.businessApproved, false);
  assert.equal(result.afterBusiness, 'awaiting');
  assert.equal(result.technicalApproved, true);
  assert.equal(result.requirements, 'approved');
  assert.equal(result.beforeCases, 'locked');
  assert.equal(result.testCases, 'approved');
  assert.equal(result.data, 'not-ready');
  assert.equal(result.locked, true);
  assert.deepEqual(result.types, ['positive', 'negative', 'boundary', 'failure', 'consent', 'permission', 'recovery']);
  assert.equal(result.prepare, 'idle');
});
