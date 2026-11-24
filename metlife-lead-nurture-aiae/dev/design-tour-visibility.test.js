const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const vm = require('node:vm');
const fs = require('node:fs');
const app = { defineTourSteps(steps) { this.steps = steps; } };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/data/tour-steps.js'), 'utf8'), { window: { AIAE: app } });
const steps = app.steps.filter(s => s.chapter === 'Design & prototype');

function verify(selected, sys, width, port) {
  const pages = selected.map(s => s.page + '.html?' + new URLSearchParams({ ...s.params, sys, tourId: s.id,
    demo: '1', preview: '1', freeze: '1', u: '1', coach: '0',
    ...(sys === 'jp-consult' && s.id === 'T42' ? { screen: 'signup' } : {}) }));
  const expression = `(() => {
    const active = AIAE.tour.activeStep(), target = document.querySelector(active.highlight), r = target?.getBoundingClientRect();
    const headers = [...document.querySelectorAll('.s-appbar,.s-sysheader,.s-viewtabs,.s-subhead')]
      .map(e => e.getBoundingClientRect()).filter(r => r.width && r.height && r.top >= 0 && r.top < innerHeight / 2);
    const drawer = target?.closest('.p-design-support-drawer');
    const top = drawer ? drawer.querySelector('.p-design-support-drawer__head').getBoundingClientRect().bottom : Math.max(0, ...headers.map(r => r.bottom));
    return {id: active.id, visible: !!r && r.top >= top - 1 && r.top < innerHeight - 40 && r.bottom > top + 30,
      spot: !document.querySelector('.s-tour-spot').hidden, top: r?.top, header: top, height: innerHeight};
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width),
    '--height', '900', '--wait', '650', '--eval', expression, ...pages],
  { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 24 * 1024 * 1024, timeout: 120000 });
  let reports;
  try { reports = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-2000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(reports.filter(r => !r.ok)) + run.stderr);
  assert.deepEqual(reports.flatMap((r, i) => r.eval?.id === selected[i].id && r.eval?.visible && r.eval?.spot
    ? [] : [{ step: selected[i].id, ...r.eval }]), []);
}

for (const [i, sys] of ['jp-consult', 'in-lead-nurturing'].entries()) {
  test('every Design step reveals its spotlight below the sticky header: ' + sys, () => verify(steps, sys, 1440, 9492 + i));
}
test('mobile Design coverage and sign-off reveal the requested section', () => {
  verify(steps.filter(s => ['T43C', 'T43', 'T43E'].includes(s.id)), 'jp-consult', 390, 9494);
});
test('consecutive Design explanations identify distinct targets', () => {
  const context = step => JSON.stringify([step.page, step.params.view, step.params.kind || 'system', step.highlight]);
  for (let i = 1; i < steps.length; i++) assert.notEqual(context(steps[i]), context(steps[i - 1]), steps[i].id);
  assert.ok(steps.every(s => !s.narration.includes('Review tab')));
});
