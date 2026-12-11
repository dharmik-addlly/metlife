const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('the market dropdown scopes the portfolio and preserves All across navigation', () => {
  const expression = `(async () => {
    const A = window.AIAE;
    if (A.ctx().params.seedIndia) {
      A.store.commit('Seed India for this test', state => {
        state.session.userId = 'p-admin';
        state.session.marketScope = 'ws-jp-digital-sales';
        const seed = A.registry.systemSeeds['in-lead-nurturing'];
        state.systems[seed.id] = A.model.build(seed, 'setup.created', { seed: true });
      });
      A.rerender();
    }
    const trigger = document.querySelector('.s-ws');
    trigger.click();
    await new Promise(resolve => setTimeout(resolve, 40));
    const menu = document.querySelector('[aria-label="Choose market"][role="menu"]');
    const current = document.activeElement.textContent.trim();
    document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }));
    const next = document.activeElement.textContent.trim();
    document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    return {
      options: [...menu.querySelectorAll('a')].map(link => [link.textContent.trim(), new URL(link.href).searchParams.get('ws')]),
      current, next, closed: trigger.getAttribute('aria-expanded') === 'false',
      scope: A.ctx().marketScope.id, workspace: A.ctx().ws.id,
      projects: [...document.querySelectorAll('.p-systems-card__link')].map(link => new URL(link.href).searchParams.get('sys')),
      empty: document.querySelector('.p-systems-empty')?.textContent.trim()
    };
  })()`;
  const japan = 'ws-jp-digital-sales', india = 'ws-in-digital-marketing';
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', '9599', '--fresh', '--wait', '600', '--eval', expression,
    'systems.html?u=1&seedIndia=1', 'systems.html?ws=' + india,
    'systems.html?ws=BD', 'systems.html?ws=KR', 'systems.html?ws=all',
    'system.html?sys=in-lead-nurturing', 'systems.html', 'systems.html?ws=' + japan
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8' });

  assert.equal(run.status, 0, run.stdout + run.stderr);
  const [jp, ind, bd, kr, all, project, restored, switched] = JSON.parse(run.stdout).map(report => report.eval);
  assert.deepEqual(jp.options, [['All markets', 'all'], ['India', india], ['Japan', japan], ['Bangladesh', 'BD'], ['Korea', 'KR']]);
  assert.equal(jp.current, 'Japan');
  assert.equal(jp.next, 'Bangladesh');
  assert.equal(jp.closed, true);
  assert.ok(jp.projects.length > 0 && jp.projects.every(id => id.startsWith('jp-')));
  assert.deepEqual(ind.projects, ['in-lead-nurturing']);
  assert.match(bd.empty, /^No projects in Bangladesh/);
  assert.match(kr.empty, /^No projects in Korea/);
  assert.deepEqual(all.projects.toSorted(), jp.projects.concat(ind.projects).toSorted());
  assert.equal(project.scope, 'all');
  assert.equal(project.workspace, india);
  assert.deepEqual(restored.projects, all.projects);
  assert.deepEqual(switched.projects, jp.projects);
});
