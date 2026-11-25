const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('repository keeps its guided form, visible permissions and a working skip path', () => {
  const expression = `(async () => {
    const A = window.AIAE;
    A.store.commit('Reset repository test state', state => {
      state.session.wizard.repo.status = 'idle';
      state.session.wizard.repo.authorized = false;
    });
    A.rerender();
    const footer = document.querySelector('.p-new-system-foot');
    const actions = footer.querySelectorAll('.p-new-system-foot__end button');
    if (actions.length !== 2) return { footerActions: actions.length };
    const mode = new URL(location.href).searchParams.get('mode');
    const guided = document.querySelector('#wz-repo-h').textContent === 'Connect your code repository';
    const summary = document.querySelector('.p-new-system-rail').textContent;
    const nextSteps = summary.includes('What happens next') && summary.includes('Project owner');
    const permissions = document.querySelector('.p-new-system-perms');
    const visiblePermissions = !!permissions && !permissions.closest('details');
    const branch = document.querySelector('[name="branch"]');
    const branchVisible = !!branch && branch.value === 'main';
    const primary = () => document.querySelector('.p-new-system-foot .c-btn--primary');
    const disabledInitially = primary().getAttribute('aria-disabled') === 'true';
    A.runAction('wz-samples', { dataset: {} });
    if (mode === 'skip' || mode === 'error') {
      const before = Object.keys(A.store.get().systems);
      A.runAction('wz-finish', { dataset: { later: '1' } });
      A.jobs.stopTimers();
      const sys = Object.values(A.store.get().systems).find(s => !before.includes(s.id));
      return { footerActions: 2, guided, nextSteps, visiblePermissions, branchVisible, skipped: !!sys && sys.repo.status !== 'connected' };
    }
    const tokenForm=document.querySelector('form[data-form="wz-pat-connect"]');tokenForm.querySelector('[name="pat"]').value='demo-pat-not-a-real-token';tokenForm.requestSubmit();
    const until = Date.now() + 4000;
    while (!A.store.get().session.wizard.repo.authorized) {
      if (Date.now() > until) throw Error('PAT connection timed out');
      await new Promise(r => setTimeout(r, 50));
    }
    A.rerender();
    const enabledAfter = primary().getAttribute('aria-disabled') !== 'true';
    A.runAction('wz-finish', { dataset: {} });
    A.rerender();
    const busy = primary().getAttribute('aria-disabled') === 'true';
    return { footerActions: 2, guided, nextSteps, visiblePermissions, branchVisible, disabledInitially, enabledAfter, busy };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9553', '--wait', '700', '--eval', expression,
    'new-system.html?step=repository&u=1',
    'new-system.html?step=repository&u=1&mode=skip',
    'new-system.html?step=repository&u=1&mode=error&sim=error'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout);
  for (const report of reports) {
    assert.equal(report.eval.footerActions, 2, report.page);
    assert.equal(report.eval.guided, true);
    assert.equal(report.eval.nextSteps, true);
    assert.equal(report.eval.visiblePermissions, true);
    assert.equal(report.eval.branchVisible, true);
  }
  assert.equal(reports[0].eval.disabledInitially, true);
  assert.equal(reports[0].eval.enabledAfter, true);
  assert.equal(reports[0].eval.busy, true);
  assert.equal(reports[1].eval.skipped, true);
  assert.equal(reports[2].eval.skipped, true);
});
