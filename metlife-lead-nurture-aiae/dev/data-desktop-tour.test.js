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
const dataSteps = steps.filter(step => step.page === 'data');

test('Data tour introduces each page before explaining its main areas', () => {
  const views = ['sources', 'mapping', 'flow', 'model', 'cases'];
  const firstVisits = [];
  dataSteps.forEach(step => {
    const view = step.params.view;
    if (!firstVisits.includes(view)) {
      firstVisits.push(view);
      assert.equal(step.highlight, 'data-page-intro', `${view} needs a page introduction first`);
      assert.ok(step.narration.length > 100, `${view} needs a purpose explanation`);
    }
  });
  assert.deepEqual(firstVisits, views);
  views.forEach(view => assert.ok(dataSteps.filter(step => step.params.view === view).length >= 2));
});

test('every desktop Data tour highlight is visible and unique in India and Japan', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].flatMap(sys => dataSteps.map(step =>
    `data.html?${new URLSearchParams({ ...step.params, sys, tourId: step.id, demo: '1', preview: '1', freeze: '1', coach: '0', u: '1' })}`
  ));
  const expression = `(() => {
    const step = AIAE.tour.activeStep();
    const targets = step ? [...document.querySelectorAll(step.highlight)] : [];
    const visible = targets.filter(el => {
      const rect = el.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0 && getComputedStyle(el).visibility !== 'hidden';
    });
    return { id: step?.id, visible: visible.length, missing: AIAE.tour.missingTargets(),
      overflow: document.documentElement.scrollWidth > innerWidth };
  })()`;
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--fresh', '--port', '9882', '--width', '1440', '--height', '1000',
    '--wait', '900', '--eval', expression, ...pages
  ], { cwd: root, encoding: 'utf8', timeout: 180000, maxBuffer: 20000000 });
  let rows;
  try { rows = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-3000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach((row, index) => {
    const result = row.eval;
    assert.equal(result.id, dataSteps[index % dataSteps.length].id);
    assert.equal(result.visible, 1, JSON.stringify(result));
    assert.deepEqual(result.missing, [], JSON.stringify(result));
    assert.equal(result.overflow, false, JSON.stringify(result));
  });
});

test('Data preview supports source inspection and switches mapping and flow views without changing saved data', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].flatMap(sys => ['sources', 'mapping', 'flow'].map(view =>
    `data.html?sys=${sys}&view=${view}&at=${view === 'sources' ? 'data.sources' : 'data.mapping'}&preview=1&freeze=1&coach=0&u=1`
  ));
  const expression = `(() => {
    const before = JSON.stringify(AIAE.ctx().sys);
    const view = AIAE.ctx().view;
    let opened, restored;
    if (view === 'sources') {
      const row = document.querySelector('.p-data-source-row');
      row.querySelector('summary').click();
      opened = row.open;
      row.querySelector('[data-action="data-src-fields-view"]').click();
      restored = !!document.querySelector('dialog[open]');
    } else {
      const kind = view === 'mapping' ? 'mapping' : 'flow';
      const detail = kind === 'mapping' ? 'list' : 'stages';
      document.getElementById('data-' + kind + '-tab-' + detail).click();
      const panel = document.getElementById('data-' + kind + '-panel-' + detail);
      opened = document.getElementById('data-' + kind + '-tab-' + detail).getAttribute('aria-selected') === 'true'
        && !!panel && !panel.hidden && panel.getBoundingClientRect().height > 0;
      document.getElementById('data-' + kind + '-tab-diagram').click();
      restored = document.getElementById('data-' + kind + '-tab-diagram').getAttribute('aria-selected') === 'true';
    }
    return { view, opened, restored, unchanged: before === JSON.stringify(AIAE.ctx().sys) };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9887', '--width', '1440', '--height', '1000',
    '--wait', '900', '--eval', expression, ...pages], { cwd: root, encoding: 'utf8', timeout: 90000, maxBuffer: 10000000 });
  const rows = JSON.parse(run.stdout);
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach(row => {
    assert.equal(row.eval.opened, true, JSON.stringify(row.eval));
    assert.equal(row.eval.restored, true, JSON.stringify(row.eval));
    assert.equal(row.eval.unchanged, true, JSON.stringify(row.eval));
  });
});
