const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('the India deployment ignores old workspace URLs, saved regions and foreign system links', () => {
  const expression = `(() => {
    const A = window.AIAE;
    if (new URL(location.href).searchParams.has('seedOldSession')) {
      A.store.commit('Simulate an old saved session', state => {
        state.session.workspaceId = 'ws-jp-digital-sales';
        state.session.signedIn = true;
      });
      return { seeded: true };
    }
    const badge = document.querySelector('[data-tour=region-indicator]');
    badge.click();
    return {
      workspace: A.ctx().session.workspaceId,
      name: badge.textContent,
      interactive: badge.matches('button, a, [role=button], [data-action]'),
      switcher: document.body.textContent.includes('Switch workspace'),
      page: A.ctx().pageKey
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9337', '--wait', '800', '--eval', expression,
    'systems.html?u=1&seedOldSession=1',
    'systems.html',
    'systems.html?u=1&ws=ws-jp-digital-sales',
    'system.html?u=1&sys=jp-newsletter'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  for (const report of JSON.parse(run.stdout).slice(1)) {
    assert.equal(report.eval.workspace, 'ws-in-digital-marketing', report.page);
    assert.match(report.eval.name, /India · Lead Nurturing/);
    assert.equal(report.eval.interactive, false);
    assert.equal(report.eval.switcher, false);
    assert.equal(report.eval.page, 'systems');
  }
});
