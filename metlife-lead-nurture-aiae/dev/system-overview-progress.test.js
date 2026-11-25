const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const root = path.resolve(__dirname, '..');
test('overview follows lifecycle stages after Context and stays in sync with the guided tour', () => {
  const cases = [
    { at: 'context.ready', current: 'context', done: [] },
    { at: 'context.approved', current: 'requirements', done: ['context'] },
    { at: 'requirements.approved', current: 'data', done: ['context', 'requirements'] },
    { at: 'context.approved', tourId: 'T25', current: 'requirements', done: ['context'] },
    { at: 'test.evidence', tourId: 'T56H', done: ['context', 'requirements', 'data', 'design', 'plan', 'build', 'test'] }
  ];
  const pages = ['jp-newsletter', 'in-lead-nurturing'].flatMap(sys => cases.map(c =>
    'system.html?' + new URLSearchParams({ sys, view: 'overview', at: c.at, ...(c.tourId ? { tourId: c.tourId, demo: '1' } : {}), preview: '1', freeze: '1', coach: '0', u: '1' })
  ));
  const expression = `(() => ({
    heading: document.querySelector('#p-system-story-t')?.textContent,
    tourTitle: document.querySelector('.s-tour__title')?.textContent,
    nodes: [...document.querySelectorAll('.p-system-story__node')].map(n => ({
      stage: n.dataset.stage, status: n.dataset.status,
      label: n.querySelector('.p-system-story__label').textContent,
      sub: n.querySelector('.p-system-story__sub').textContent,
      page: n.querySelector('a') ? new URL(n.querySelector('a').href).pathname.split('/').pop() : null,
      current: !!n.querySelector('[aria-current="step"]')
    }))
  }))()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9955', '--width', '1440', '--height', '1000', '--wait', '700', '--eval', expression, ...pages],
    { cwd: root, encoding: 'utf8', timeout: 90000, maxBuffer: 16 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const rows = JSON.parse(run.stdout);
  rows.forEach((row, index) => {
    const expected = cases[index % cases.length], result = row.eval;
    assert.equal(result.heading, 'The progress so far');
    assert.deepEqual(result.nodes.map(n => n.label), ['Context', 'Requirements', 'Data', 'Design', 'Plan', 'Build', 'Test']);
    assert.deepEqual(result.nodes.filter(n => n.status === 'done').map(n => n.stage), expected.done, row.page);
    assert.deepEqual(result.nodes.filter(n => n.status === 'current').map(n => n.stage), expected.current ? [expected.current] : [], row.page);
    result.nodes.forEach(n => {
      assert.equal(n.current, n.status === 'current');
      if (n.status === 'current') { assert.equal(n.sub, 'Now'); assert.equal(n.page, n.stage + '.html'); }
      if (n.status === 'upcoming') { assert.equal(n.sub, 'Next'); assert.equal(n.page, null); }
    });
    if (expected.tourId === 'T25') assert.equal(result.tourTitle, 'The progress so far');
  });
});
