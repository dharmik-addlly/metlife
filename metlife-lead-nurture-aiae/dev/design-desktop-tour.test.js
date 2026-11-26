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
const designSteps = steps.filter(step => step.chapter === 'Design & prototype');
function route(step, sys) {
  const params = { ...step.params, sys, tourId: step.id, demo: '1', preview: '1', freeze: '1', coach: '0', u: '1' };
  if (step.page === 'prototype' && sys === 'jp-newsletter') params.screen = 'signup';
  return `${step.page}.html?${new URLSearchParams(params)}`;
}

test('Design has one concise explanation per purpose, with no repeated architecture introductions', () => {
  const expected = ['T36', 'T38D', 'T39', 'T38II', 'T43BI', 'T43B', 'T43AB', 'T43AR',
    'T40I', 'T43D', 'T40', 'T42', 'T43C', 'T41', 'T43E'];
  assert.deepEqual(Array.from(designSteps, step => step.id), expected);
  assert.deepEqual(Array.from(designSteps.filter(step => step.highlight === 'design-page-intro'), step => step.id), ['T36', 'T40I']);
  for (const kind of ['system', 'infrastructure', 'ai']) {
    const diagrams = designSteps.filter(step => step.highlight === 'arch-canvas' && (step.params.kind || 'system') === kind);
    assert.equal(diagrams.length, 1, kind + ' gets one combined purpose and diagram explanation');
  }
  assert.equal(designSteps.filter(step => step.page === 'prototype').length, 1);
  assert.equal(designSteps.filter(step => step.params.support === 'access').length, 1);
  assert.equal(new Set(designSteps.map(step => step.title)).size, expected.length);
  assert.equal(new Set(designSteps.map(step => step.narration)).size, expected.length);
});

test('each desktop Design tour highlight is visible and unique in both markets', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].flatMap(sys => designSteps.map(step => route(step, sys)));
  const expression = `(() => {
    const step = AIAE.tour.activeStep();
    const visible = step ? [...document.querySelectorAll(step.highlight)].filter(el => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden';
    }) : [];
    const r = visible[0]?.getBoundingClientRect();
    const missing = AIAE.tour.missingTargets();
    const narration = document.querySelector('.s-tour__narration');
    const readable = !!narration && narration.scrollHeight <= narration.clientHeight + 1;
    let next;
    AIAE.nav.go = (page, params) => { next = { id: params.tourId, sys: params.sys }; };
    document.querySelector('[data-action="tour-next"]')?.click();
    return { id: step?.id, next, readable, visible: visible.length, inViewport: !!r && r.bottom > 80 && r.top < innerHeight - 40,
      missing, overflow: document.documentElement.scrollWidth > innerWidth };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9890', '--width', '1440', '--height', '1000',
    '--wait', '900', '--eval', expression, ...pages], { cwd: root, encoding: 'utf8', timeout: 180000, maxBuffer: 24000000 });
  let rows;
  try { rows = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-3000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach((row, i) => {
    const r = row.eval;
    assert.equal(r.id, designSteps[i % designSteps.length].id);
    const nextStep = steps[steps.findIndex(step => step.id === r.id) + 1];
    assert.equal(r.next?.id, nextStep.id, JSON.stringify(r));
    if (r.next?.sys) assert.equal(r.next.sys, i < designSteps.length ? 'in-lead-nurturing' : 'jp-newsletter');
    assert.equal(r.readable, true, JSON.stringify(r));
    assert.equal(r.visible, 1, JSON.stringify(r));
    assert.equal(r.inViewport, true, JSON.stringify(r));
    assert.deepEqual(r.missing, [], JSON.stringify(r));
    assert.equal(r.overflow, false, JSON.stringify(r));
  });
});

test('desktop Design preview switches architecture views and gallery filters without saving reviews', () => {
  const pages = ['in-lead-nurturing', 'jp-newsletter'].flatMap(sys => ['architecture', 'prototype'].map(view =>
    `design.html?sys=${sys}&view=${view}&at=design.done&preview=1&freeze=1&coach=0&u=1`
  ));
  const expression = `(async () => {
    const before = JSON.stringify(AIAE.ctx().sys), view = AIAE.ctx().view;
    const result = { view, checks: [] };
    const settle = () => new Promise(resolve => setTimeout(resolve, 100));
    if (view === 'architecture') {
      for (const kind of ['infrastructure', 'ai', 'system']) {
        document.querySelector('[data-action="arch-kind-view"][data-kind="'+kind+'"]').click();
        await settle();
        const actual = document.querySelector('[data-p-canvas]').getAttribute('data-p-canvas');
        result.checks.push(actual === kind || (kind === 'system' && actual === 'journey'));
      }
    } else {
      const count = document.querySelectorAll('.p-proto-tile').length;
      document.querySelector('[data-action="proto-filter"][data-filter="customer"]').click();
      await settle();
      const filtered = document.querySelectorAll('.p-proto-tile').length;
      result.checks.push(filtered > 0 && filtered < count);
      result.checks.push(document.querySelector('[data-filter="customer"]').getAttribute('aria-pressed') === 'true');
      document.querySelector('[data-action="proto-filter"][data-filter="all"]').click();
      await settle();
      result.checks.push(document.querySelectorAll('.p-proto-tile').length === count);
      const grid = document.querySelector('.p-proto-tiles-grid');
      result.checks.push(getComputedStyle(grid).gridTemplateColumns.split(' ').length === 3);
      result.checks.push(getComputedStyle(grid).maxHeight === 'none');
      result.checks.push(!!(grid.compareDocumentPosition(document.querySelector('.p-design-review-rail')) & Node.DOCUMENT_POSITION_FOLLOWING));
      document.querySelector('[data-action="design-history-view"]').click();
      result.checks.push(!!document.querySelector('dialog[open]'));
    }
    result.unchanged = before === JSON.stringify(AIAE.ctx().sys);
    return result;
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9891', '--width', '1440', '--height', '1000',
    '--wait', '900', '--eval', expression, ...pages], { cwd: root, encoding: 'utf8', timeout: 90000, maxBuffer: 12000000 });
  const rows = JSON.parse(run.stdout);
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach(row => {
    assert.ok(row.eval.checks.every(Boolean), JSON.stringify(row.eval));
    assert.equal(row.eval.unchanged, true, JSON.stringify(row.eval));
  });
});
