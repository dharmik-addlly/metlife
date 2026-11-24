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
const buildSteps = steps.filter(step => step.chapter === 'Build');

test('Build tour gives each page one introduction and each review topic one explanation', () => {
  const expected = ['T48', 'T48T', 'T51', 'T51M', 'T52C', 'T52D', 'T52E', 'T52F',
    'T51AI', 'T51A', 'T52AI', 'T52A', 'T52BI', 'T52B'];
  assert.deepEqual(Array.from(buildSteps, step => step.id), expected);
  for (const view of ['build', 'changes', 'pipeline', 'sandbox-build', 'sample-data']) {
    const pageSteps = buildSteps.filter(step => step.params.view === view);
    assert.equal(pageSteps[0].highlight, 'build-page-intro', view);
    assert.equal(pageSteps.filter(step => step.highlight === 'build-page-intro').length, 1, view);
  }
  assert.equal(new Set(buildSteps.map(step => step.title)).size, expected.length);
  assert.equal(new Set(buildSteps.map(step => step.narration)).size, expected.length);
  assert.deepEqual(Array.from(buildSteps.filter(step => step.params.demoStage), step => step.params.demoStage),
    ['failure', 'correction', 'review']);
});

test('Build desktop tour targets, readable explanations and Next navigation work in both markets', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].flatMap(sys => buildSteps.map(step =>
    `build.html?${new URLSearchParams({ ...step.params, sys, tourId: step.id, demo: '1', preview: '1', freeze: '1', coach: '0', u: '1' })}`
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
    assert.equal(r.id, buildSteps[i % buildSteps.length].id);
    assert.equal(r.visible, 1, JSON.stringify(r));
    assert.equal(r.inViewport, true, JSON.stringify(r));
    assert.equal(r.readable, true, JSON.stringify(r));
    assert.deepEqual(r.missing, [], JSON.stringify(r));
    assert.equal(r.overflow, false, JSON.stringify(r));
    assert.equal(r.next, steps[steps.findIndex(step => step.id === r.id) + 1].id);
    if (r.sys) assert.equal(r.sys, i < buildSteps.length ? 'in-lead-nurturing' : 'jp-newsletter');
  });
});

test('Build task inspection opens in the reference workspace without creating candidate records', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].map(sys =>
    `build.html?sys=${sys}&view=build&at=build.running&preview=1&freeze=1&coach=0&u=1`
  );
  const expression = `(() => {
    const before = JSON.stringify(AIAE.ctx().sys);
    const task = document.querySelector('.b18-task-detail');
    task.querySelector('summary').click();
    const expanded = task.open && task.querySelector('.b18-task-detail__body').getBoundingClientRect().height > 0;
    task.querySelector('[data-action="build-candidate-task-view"]').click();
    return { expanded, sheet: !!document.querySelector('dialog[open]'),
      unchanged: before === JSON.stringify(AIAE.ctx().sys), candidate: AIAE.buildModel.current(AIAE.ctx().sys) };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9904', '--width', '1440', '--height', '1000',
    '--wait', '900', '--eval', expression, ...pages], { cwd: root, encoding: 'utf8', timeout: 60000, maxBuffer: 8000000 });
  const rows = JSON.parse(run.stdout);
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach(row => {
    assert.equal(row.eval.expanded, true);
    assert.equal(row.eval.sheet, true);
    assert.equal(row.eval.unchanged, true);
    assert.equal(row.eval.candidate, null);
  });
});
