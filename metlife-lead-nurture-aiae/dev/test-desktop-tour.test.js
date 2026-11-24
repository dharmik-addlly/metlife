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
const testSteps = steps.filter(step => step.chapter === 'Test');

test('Test tour introduces each page once and progresses from findings to evidence and handover', () => {
  const expected = ['T53I','T53','T54','T55','T56I','T56A','T56S','T56EI','T56D','T56','T56H'];
  assert.deepEqual(Array.from(testSteps, step => step.id), expected);
  for (const view of ['running','final','evidence']) {
    const pageSteps = testSteps.filter(step => step.params.view === view);
    assert.equal(pageSteps[0].highlight, 'test-page-intro', view);
    assert.equal(pageSteps.filter(step => step.highlight === 'test-page-intro').length, 1, view);
  }
  assert.equal(new Set(testSteps.map(step=>step.title)).size, expected.length);
  assert.equal(new Set(testSteps.map(step=>step.narration)).size, expected.length);
  assert.equal(steps.at(-1).id, 'T56H');
});

test('Test desktop tour targets, readable explanations and Next navigation work in both markets', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].flatMap(sys => testSteps.map(step =>
    `test.html?${new URLSearchParams({ ...step.params, sys, tourId: step.id, demo: '1', preview: '1', freeze: '1', coach: '0', u: '1' })}`
  ));
  const expression = `(async () => {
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
    const next = document.querySelector('[data-action="tour-next"]');
    if (next) next.click();
    else {
      document.querySelector('.s-tour__foot [data-action="tour-close"]').click();
      await new Promise(resolve=>setTimeout(resolve,80));
      out.closed = !document.querySelector('.s-tour__panel');
    }
    return out;
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9905', '--width', '1440', '--height', '1000',
    '--wait', '900', '--eval', expression, ...pages], { cwd: root, encoding: 'utf8', timeout: 120000, maxBuffer: 16000000 });
  let rows;
  try { rows = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-3000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach((row, i) => {
    const r = row.eval;
    assert.equal(r.id, testSteps[i % testSteps.length].id);
    assert.equal(r.visible, 1, JSON.stringify(r));
    assert.equal(r.inViewport, true, JSON.stringify(r));
    assert.equal(r.readable, true, JSON.stringify(r));
    assert.deepEqual(r.missing, [], JSON.stringify(r));
    assert.equal(r.overflow, false, JSON.stringify(r));
    const nextStep = steps[steps.findIndex(step => step.id === r.id) + 1];
    if (nextStep) assert.equal(r.next, nextStep.id);
    else assert.equal(r.closed, true);
    if (r.sys) assert.equal(r.sys, i < testSteps.length ? 'in-lead-nurturing' : 'jp-newsletter');
  });
});
