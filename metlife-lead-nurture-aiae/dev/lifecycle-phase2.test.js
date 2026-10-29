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

test('the three data designs are approved one by one and the data gate waits for all of them', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, L = A.lifecycle, DM = A.dataDesignModel;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const sys = M.build(spine, 'data.model');
    const status = id => (L.artifact(sys, id) || {}).status;
    const ms = id => L.milestones(sys, 'data').filter(m => m.id === id)[0].value;
    const atModel = { mapping: status('art-data-mapping'), flow: status('art-data-flow'), er: status('art-database-design'), erMs: ms('erApproved'), mapMs: ms('mappingApproved'), flowMs: ms('flowApproved'), gate: sys.gates.data.status };
    DM.approveDesign(sys, 'art-database-design', sys.approvers.dataOwner);
    M.refreshGates(sys);
    const afterEr = { erMs: ms('erApproved'), gate: sys.gates.data.status };
    DM.reopenDesign(sys, 'art-data-flow'); M.refreshGates(sys);
    const afterReopen = { flowMs: ms('flowApproved'), gate: sys.gates.data.status, flow: status('art-data-flow') };
    const approvedSys = M.build(spine, 'data.approved');
    const sealed = ['art-data-mapping', 'art-data-flow', 'art-database-design'].map(id => (L.artifact(approvedSys, id) || {}).status);
    L.invalidate(approvedSys, 'data', 'test');
    const reset = L.milestones(approvedSys, 'data').filter(m => ['mappingApproved','flowApproved','erApproved'].includes(m.id)).map(m => m.value);
    return { atModel, afterEr, afterReopen, sealed, reset, weights: A.MILESTONES.data.reduce((a, m) => a + m[1], 0) };
  })()`, [ANY], 9641);
  assert.deepEqual([r.atModel.mapping, r.atModel.flow, r.atModel.er], ['approved', 'approved', 'draft']);
  assert.deepEqual([r.atModel.mapMs, r.atModel.flowMs, r.atModel.erMs], [1, 1, 0]);
  assert.notEqual(r.atModel.gate, 'approved');
  assert.equal(r.afterEr.erMs, 1);
  assert.equal(r.afterReopen.flow, 'draft');
  assert.equal(r.afterReopen.flowMs, 0);
  assert.notEqual(r.afterReopen.gate, 'ready');
  assert.deepEqual(r.sealed, ['approved', 'approved', 'approved']);
  assert.deepEqual(r.reset, [0, 0, 0]);
  assert.equal(r.weights, 90);
});

test('the ER diagram cannot be approved before the mapping and the data flow', () => {
  const [r] = browser(`(() => {
    const result = AIAE.registry.pages.data.actions['data-approve-model'](AIAE.ctx());
    const sys = AIAE.ctx().sys;
    return { result, gate: sys.gates.data.status, er: (AIAE.lifecycle.artifact(sys, 'art-database-design') || {}).status };
  })()`, ['data.html?sys=in-lead-nurturing&view=model&at=data.mapping&u=1&coach=0'], 9642);
  assert.equal(r.result, false);
  assert.notEqual(r.gate, 'approved');
  assert.notEqual(r.er, 'approved');
});

test('the design stage has three approvals: prototype, system and infrastructure architecture, and AI architecture', () => {
  const results = browser(`(() => {
    const A = AIAE, L = A.lifecycle, sys = A.ctx().sys;
    const text = document.querySelector('main')?.textContent.replace(/\\s+/g, ' ') || '';
    return {
      titles: ['art-architecture', 'art-ai-architecture'].map(id => (L.artifact(sys, id) || {}).title),
      ms: L.milestones(sys, 'design').map(m => m.id),
      weights: A.MILESTONES.design.reduce((a, m) => a + m[1], 0),
      aiButton: !!document.querySelector('[data-action="design-approve-ai"]'),
      sysButton: !!document.querySelector('[data-action="design-approve-arch"]'),
      evaluation: /Evaluation approach/.test(text)
    };
  })()`, [
    'design.html?sys=in-lead-nurturing&view=architecture&at=design.done&u=1&coach=0',
    'design.html?sys=in-lead-nurturing&view=architecture&kind=ai&at=design.done&u=1&coach=0'
  ], 9643);
  assert.deepEqual(results[0].titles, ['System and infrastructure architecture', 'AI architecture']);
  ['prototypeApproved', 'systemApproved', 'aiApproved'].forEach(id => assert.ok(results[0].ms.includes(id), id));
  assert.equal(results[0].weights, 90);
  assert.equal(results[0].sysButton, true);
  assert.equal(results[0].aiButton, false);
  assert.equal(results[1].aiButton, true);
  assert.equal(results[1].sysButton, false);
  assert.equal(results[1].evaluation, true);
});

test('the design gate stays closed until all three design approvals are in', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, L = A.lifecycle;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const sys = M.build(spine, 'design.done');
    const ms = id => L.milestones(sys, 'design').filter(m => m.id === id)[0].value;
    const approve = id => { const a = L.artifact(sys, id); a.status = 'approved'; };
    approve('art-architecture'); A.design.syncMilestones(sys, A.content(sys, 'design')); M.refreshGates(sys);
    const one = { system: ms('systemApproved'), ai: ms('aiApproved'), proto: ms('prototypeApproved'), ready: L.canApprove(sys, 'design', sys.approvers.designReviewers[0]).ready };
    approve('art-ai-architecture');
    sys.artifacts.filter(a => a.kind === 'prototype').forEach(a => { a.status = 'approved'; });
    A.design.syncMilestones(sys, A.content(sys, 'design')); M.refreshGates(sys);
    const all = { ai: ms('aiApproved'), proto: ms('prototypeApproved'), gate: sys.gates.design.status };
    const sealed = M.build(spine, 'design.approved');
    return { one, all, sealed: ['art-architecture', 'art-ai-architecture'].map(id => (L.artifact(sealed, id) || {}).status) };
  })()`, [ANY], 9644);
  assert.deepEqual([r.one.system, r.one.ai, r.one.proto], [1, 0, 0]);
  assert.equal(r.one.ready, false);
  assert.deepEqual([r.all.ai, r.all.proto], [1, 1]);
  assert.notEqual(r.all.gate, 'locked');
  assert.deepEqual(r.sealed, ['approved', 'approved']);
});

test('the context stage records source details and lists dependencies and exclusions', () => {
  const [r] = browser(`(() => {
    const panel = document.querySelector('.p-context-srcdetails');
    const before = { panel: !!panel, rows: panel ? panel.querySelectorAll('tbody tr').length : 0, confirm: !!document.querySelector('[data-action="ctx-confirm-sources"]') };
    const sys = JSON.parse(JSON.stringify(AIAE.ctx().sys));
    const fake = { sys, user: { id: 'p-priya' }, ui: { toast() {} }, store: { commit(label, fn) { fn({ systems: { [sys.id]: sys } }); } } };
    AIAE.registry.pages.context.actions['ctx-confirm-sources'](fake);
    const art = AIAE.content(sys, 'context').package.filter(d => d.kind === 'assumptions')[0];
    return { before, confirmed: sys.context.sourceDetails && sys.context.sourceDetails.by, title: art.title, sections: art.sections.map(s => s.title) };
  })()`, ['context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&u=1&coach=0'], 9645);
  assert.equal(r.before.panel, true);
  assert.ok(r.before.rows >= 1);
  assert.equal(r.before.confirm, true);
  assert.equal(r.confirmed, 'p-priya');
  assert.equal(r.title, 'Assumptions, dependencies and exclusions');
  assert.deepEqual(r.sections.slice(-2), ['Dependencies', 'Exclusions']);
});

test('each requirement shows its drafted test scenarios and draft UAT cases', () => {
  const [r] = browser(`(() => ({
    blocks: document.querySelectorAll('.p-requirements-req__linked').length,
    cards: document.querySelectorAll('.p-requirements-req').length,
    uat: document.querySelectorAll('.p-requirements-req__uat li').length,
    text: document.querySelector('.p-requirements-req__linked')?.textContent.replace(/\\s+/g, ' ')
  }))()`, ['requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1&coach=0'], 9646);
  assert.ok(r.cards >= 1);
  assert.equal(r.blocks, r.cards);
  assert.ok(r.uat >= 1);
  assert.match(r.text, /Checks drafted for this requirement/);
});

test('the test cases view shows coverage of positive, negative, boundary, consent and failure checks', () => {
  const [r] = browser(`(() => ({
    items: [...document.querySelectorAll('.p-reqcases-coverage li')].map(li => li.textContent.replace(/\\s+/g, ' ').trim())
  }))()`, ['requirements.html?sys=in-lead-nurturing&view=cases&at=requirements.approved&u=1&coach=0'], 9647);
  assert.equal(r.items.length, 7);
  ['Positive', 'Negative', 'Boundary', 'Consent', 'Permission', 'Failure', 'Recovery'].forEach(label => assert.ok(r.items.some(item => new RegExp(label).test(item))));
});

test('AIAE prices every cost line itself, shows an estimated total range and offers no rate form', () => {
  const [r] = browser(`(() => {
    const B = AIAE.budgetLib, sys = AIAE.ctx().sys, c = B.costs(sys), t = B.totals(sys);
    return { ids: c.lines.map(l => l.id), allPriced: c.allPriced, every: c.lines.every(l => l.priced && l.low > 0 && l.high >= l.low),
      sum: c.totalLow === c.lines.reduce((a, l) => a + l.low, 0), high: c.totalHigh >= c.totalLow,
      tokens: t.count > 0 && t.typical > 0,
      form: document.querySelectorAll('form[data-form="budget-rates"], .p-budget-rates').length,
      total: !!document.querySelector('.p-budget-total'), how: !!document.querySelector('.p-budget-how'),
      text: document.querySelector('main').textContent };
  })()`, ['budget.html?sys=in-lead-nurturing&view=budget&at=budget.review&u=1&coach=0'], 9648);
  assert.deepEqual(r.ids, ['compute', 'tokens', 'security', 'services', 'paused']);
  assert.equal(r.allPriced, true);
  assert.equal(r.every, true);
  assert.equal(r.sum, true);
  assert.equal(r.high, true);
  assert.equal(r.tokens, true);
  assert.equal(r.form, 0);
  assert.equal(r.total, true);
  assert.equal(r.how, true);
  assert.match(r.text, /Nobody types a rate in/);
  assert.doesNotMatch(r.text, /Rate to be confirmed|Save rates/);
});
