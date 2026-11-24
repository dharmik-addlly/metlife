const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const root = path.resolve(__dirname, '..');
let steps;
vm.runInNewContext(fs.readFileSync(path.join(root, 'assets/js/data/tour-steps.js'), 'utf8'), {
  window: { AIAE: { defineTourSteps(value) { steps = value; } } }
});
const planSteps = steps.filter(step => step.chapter === 'Plan');

test('Plan tour has seven distinct purposes and one introduction per page', () => {
  assert.deepEqual(Array.from(planSteps, step => step.id), ['T45I', 'T45', 'T45D', 'T45R', 'T47I', 'T47', 'T47A']);
  for (const view of ['plan', 'tests']) {
    const pageSteps = planSteps.filter(step => step.params.view === view);
    assert.equal(pageSteps[0].highlight, 'plan-page-intro');
    assert.equal(pageSteps.filter(step => step.highlight === 'plan-page-intro').length, 1);
  }
  assert.equal(new Set(planSteps.map(step => step.title)).size, planSteps.length);
  assert.equal(new Set(planSteps.map(step => step.narration)).size, planSteps.length);
  assert.equal(planSteps.find(step => step.id === 'T45D').params.tab, 'dependencies');
  assert.equal(planSteps.find(step => step.id === 'T45R').params.tab, 'risks');
});

test('Plan desktop tour targets, readable explanations and Next navigation work in both markets', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].flatMap(sys => planSteps.map(step =>
    `plan.html?${new URLSearchParams({ ...step.params, sys, tourId: step.id, demo: '1', preview: '1', freeze: '1', coach: '0', u: '1' })}`
  ));
  const expression = `(() => {
    const step = AIAE.tour.activeStep();
    const targets = step ? [...document.querySelectorAll(step.highlight)].filter(el => {
      const rect = el.getBoundingClientRect();
      return rect.width && rect.height && getComputedStyle(el).visibility !== 'hidden';
    }) : [];
    const rect = targets[0]?.getBoundingClientRect();
    const narration = document.querySelector('.s-tour__narration');
    const out = { id: step?.id, visible: targets.length, missing: AIAE.tour.missingTargets(),
      inViewport: !!rect && rect.bottom > 80 && rect.top < innerHeight - 40,
      readable: !!narration && narration.scrollHeight <= narration.clientHeight + 1,
      overflow: document.documentElement.scrollWidth > innerWidth };
    AIAE.nav.go = (page, params) => { out.next = params.tourId; out.sys = params.sys; };
    document.querySelector('[data-action="tour-next"]')?.click();
    return out;
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9900', '--width', '1440', '--height', '1000',
    '--wait', '900', '--eval', expression, ...pages], { cwd: root, encoding: 'utf8', timeout: 120000, maxBuffer: 16000000 });
  let rows;
  try { rows = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-3000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach((row, i) => {
    const r = row.eval;
    assert.equal(r.id, planSteps[i % planSteps.length].id);
    assert.equal(r.visible, 1, JSON.stringify(r));
    assert.equal(r.inViewport, true, JSON.stringify(r));
    assert.equal(r.readable, true, JSON.stringify(r));
    assert.deepEqual(r.missing, [], JSON.stringify(r));
    assert.equal(r.overflow, false, JSON.stringify(r));
    assert.equal(r.next, steps[steps.findIndex(step => step.id === r.id) + 1].id);
    if (r.sys) assert.equal(r.sys, i < planSteps.length ? 'in-lead-nurturing' : 'jp-newsletter');
  });
});

test('Plan preview tabs, phase selection and task expansion do not change saved work', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].map(sys =>
    `plan.html?sys=${sys}&view=plan&tab=risks&at=plan.review&preview=1&freeze=1&coach=0&u=1`
  );
  const expression = `(async () => {
    const before = JSON.stringify(AIAE.ctx().sys), checks = [];
    const settle = () => new Promise(resolve => setTimeout(resolve, 100));
    checks.push(document.getElementById('plan-tab-risks').getAttribute('aria-selected') === 'true');
    for (const tab of ['dependencies', 'tasks']) {
      document.getElementById('plan-tab-' + tab).click();
      await settle();
      const panel = document.getElementById('plan-panel-' + tab);
      checks.push(!panel.hidden && panel.getBoundingClientRect().height > 0);
      checks.push(document.getElementById('plan-tab-' + tab).getAttribute('aria-selected') === 'true');
    }
    const phaseButtons = [...document.querySelectorAll('[data-action="plan-phase-view"]')];
    const selected = phaseButtons.at(-1).dataset.phase;
    phaseButtons.at(-1).click();
    const phase = document.querySelector('.p-plan-phase:not([hidden])');
    checks.push(phase.dataset.phase === selected);
    const task = phase.querySelector('.p-plan-task');
    task.querySelector('summary').click();
    checks.push(task.open && task.querySelector('.p-plan-task-body').getBoundingClientRect().height > 0);
    checks.push(document.querySelectorAll('.p-plan-phase:not([hidden])').length === 1);
    return { checks, unchanged: before === JSON.stringify(AIAE.ctx().sys) };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9901', '--width', '1440', '--height', '1000',
    '--wait', '900', '--eval', expression, ...pages], { cwd: root, encoding: 'utf8', timeout: 60000, maxBuffer: 8000000 });
  const rows = JSON.parse(run.stdout);
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach(row => {
    assert.ok(row.eval.checks.every(Boolean), JSON.stringify(row.eval));
    assert.equal(row.eval.unchanged, true);
  });
});
