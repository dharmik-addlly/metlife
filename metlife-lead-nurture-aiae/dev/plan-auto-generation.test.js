const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--wait', '500', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('Plan starts the Build plan generation alone, without a create screen or a test generator', () => {
  const [result] = browser(`(() => ({
    view: AIAE.ctx().view,
    views: AIAE.stage('plan').views.map(v => ({ key: v.key, label: v.label })),
    heading: document.querySelector('h1')?.textContent.trim(),
    agents: [...document.querySelectorAll('.p-plan-agent')].map(x => x.textContent.replace(/\\s+/g, ' ').trim()),
    createControls: [...document.querySelectorAll('button,a')].filter(x => /create plan/i.test(x.textContent)).length,
    body: document.querySelector('main')?.textContent || '',
    planning: AIAE.ctx().sys.jobs?.['plan.planning']?.status,
    scenarios: AIAE.ctx().sys.jobs?.['plan.testdesign']?.status
  }))()`, ['plan.html?sys=in-lead-nurturing&view=generate&at=plan.running&freeze=1&u=1'], 9571);

  assert.equal(result.view, 'plan');
  assert.deepEqual(result.views, [
    { key: 'plan', label: 'Build plan' },
    { key: 'tests', label: 'Approved test cases' }
  ]);
  assert.equal(result.heading, 'Build plan');
  assert.equal(result.agents.length, 1);
  assert.match(result.agents[0], /Build plan/i);
  assert.equal(result.createControls, 0);
  assert.doesNotMatch(result.body, /Tests & approval|Create plan and tests/i);
  assert.equal(result.planning, 'running');
  assert.equal(result.scenarios, undefined);   // test cases are drafted at Requirements (02a), never at Plan
});

test('final Design approval immediately starts the Build plan job', () => {
  const results = browser(`(async () => {
    if (AIAE.ctx().pageKey === 'design') {
      const editableUrl = new URL(location.href);
      editableUrl.searchParams.delete('at');
      editableUrl.searchParams.delete('preview');
      history.replaceState(null, '', editableUrl.href);
      AIAE.preview = false;
      AIAE.ctx().rerender();
      await new Promise(resolve => setTimeout(resolve, 60));
      document.querySelector('[data-action="design-approve-arch"]')?.click();
      await new Promise(resolve => setTimeout(resolve, 60));
      await AIAE.registry.pages.design.actions['design-approve-ai'](AIAE.ctx());
      await new Promise(resolve => setTimeout(resolve, 60));
      AIAE.ctx().nav.setView('prototype', { v: AIAE.design.latest(AIAE.ctx().sys) });
      await new Promise(resolve => setTimeout(resolve, 60));
      document.querySelector('[data-action="design-approve-stage"]')?.click();
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    const ctx = AIAE.ctx();
    return {
      page: ctx.pageKey,
      design: ctx.sys.gates.design.status,
      planning: ctx.sys.jobs?.['plan.planning']?.status,
      scenarios: ctx.sys.jobs?.['plan.testdesign']?.status,
      view: ctx.view,
      heading: document.querySelector('h1')?.textContent.trim()
    };
  })()`, [
    'design.html?sys=in-lead-nurturing&view=architecture&at=design.done&freeze=1&u=1',
    'plan.html?sys=in-lead-nurturing&freeze=1&u=1'
  ], 9572);

  assert.equal(results[0].design, 'approved');
  assert.equal(results[0].planning, 'running');
  assert.equal(results[0].scenarios, undefined);
  assert.equal(results[1].view, 'plan');
  assert.equal(results[1].heading, 'Build plan');
  assert.equal(results[1].planning, 'running');
  assert.equal(results[1].scenarios, undefined);
});

test('Approved test cases view is a read-only summary under one Plan approval', () => {
  const [result] = browser(`(() => ({
    heading: document.querySelector('h1')?.textContent.trim(),
    stageLabel: AIAE.stage('plan').views.find(v => v.key === 'tests')?.label,
    approve: [...document.querySelectorAll('.c-gatebar button')].map(x => x.textContent.replace(/\\s+/g, ' ').trim()),
    body: document.querySelector('main')?.textContent || ''
  }))()`, ['plan.html?sys=in-lead-nurturing&view=tests&at=plan.review&u=1'], 9573);

  assert.equal(result.heading, 'Approved test cases');
  assert.equal(result.stageLabel, 'Approved test cases');
  assert.ok(result.approve.some(x => /Approve the Build plan/i.test(x)));
  assert.doesNotMatch(result.body, /Tests & approval|plan and tests approved/i);
});
