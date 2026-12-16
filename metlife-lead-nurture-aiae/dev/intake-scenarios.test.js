const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('new systems do not inherit demo scenarios and retain user workflow notes', () => {
  const expression = `(() => {
    const A = window.AIAE;
    const initial = A.util.clone(A.store.get().session.wizard);
    A.store.commit('Provide user context', state => {
      const w = state.session.wizard;
      w.docs.brd = { status: 'described', text: 'Nurture only our existing renewal enquiries.' };
      w.setup.scenarios = [];
      w.setup.text.scenarios = 'Renewal enquiries only';
    });
    const before = Object.keys(A.store.get().systems);
    A.runAction('wz-finish', { dataset: { later: '1' } });
    A.jobs.stopTimers();
    const created = Object.values(A.store.get().systems).find(s => !before.includes(s.id));
    return { initialScenarios: initial.setup.scenarios, template: initial.template,
      journeys: created.journeys, workflows: created.workflows || [],
      note: created.intake.setup.text.scenarios };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--acknowledge-setup', '--port', '9334', '--wait', '700',
    '--eval', expression, 'new-system.html?step=start&u=1'],
    { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const report = JSON.parse(run.stdout)[0].eval;
  assert.deepEqual(report.initialScenarios, []);
  assert.equal(report.template, null);
  assert.deepEqual(report.journeys, []);
  assert.deepEqual(report.workflows, []);
  assert.equal(report.note, 'Renewal enquiries only');
});
