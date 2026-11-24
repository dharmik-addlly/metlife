const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const root = path.resolve(__dirname, '..');

test('Requirements desktop filters, contents and active client tour targets', () => {
  const expression = `(() => {
    const before = document.querySelectorAll('.p-requirements-req').length;
    const out = {
      title: document.querySelector('.p-requirements-cover h2')?.textContent,
      path: document.querySelectorAll('.p-requirements-path button').length,
      contents: !!document.querySelector('.p-requirements-outline'),
      target: AIAE.tour.activeStep()?.id,
      missing: AIAE.tour.missingTargets(),
      overflow: document.documentElement.scrollWidth > innerWidth,
      pendingDecisions: document.querySelectorAll('.p-requirements-todo [data-kind="decision"] .p-requirements-todo__chip').length,
      covers: document.querySelector('.p-requirements-approval-covers')?.textContent
    };
    document.querySelector('[data-action="req-filter"][data-filter="needs"]').click();
    out.filterSelected = document.querySelector('[data-filter="needs"]').getAttribute('aria-selected');
    document.querySelector('[data-action="req-section-view"][data-target="p-req-sec-summary"]').click();
    out.restored = document.querySelectorAll('.p-requirements-req').length === before;
    return out;
  })()`;
  const pages = ['in-lead-nurturing', 'jp-newsletter'].flatMap(sys => [
    ['T28', 'requirements.review', '&req=REQ-02'],
    ['T30', 'requirements.approved', '']
  ].map(([tourId, at, extra]) => `requirements.html?sys=${sys}&view=review&at=${at}&tourId=${tourId}&demo=1&preview=1&freeze=1&coach=0&u=1${extra}`));
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--fresh', '--port', '9876', '--width', '1440', '--height', '1000',
    '--wait', '1000', '--eval', expression, ...pages
  ], { cwd: root, encoding: 'utf8', timeout: 120000, maxBuffer: 15000000 });
  const rows = JSON.parse(run.stdout);
  assert.equal(run.status, 0, JSON.stringify(rows.filter(row => !row.ok)));
  rows.forEach((row, i) => {
    const r = row.eval;
    assert.match(r.title, /Review & approve/);
    assert.equal(r.path, 3);
    assert.equal(r.contents, true);
    assert.equal(r.target, i % 2 ? 'T30' : 'T28');
    assert.deepEqual(r.missing, [], JSON.stringify(r));
    assert.equal(r.overflow, false);
    assert.equal(r.filterSelected, 'true');
    assert.equal(r.restored, true);
    if (r.pendingDecisions) assert.doesNotMatch(r.covers, /Every required decision has a recorded rule/);
  });
});
