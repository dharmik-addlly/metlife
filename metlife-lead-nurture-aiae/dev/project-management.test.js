const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('project settings can cancel or confirm deletion and keep it deleted after navigation', () => {
  const id = 'deletion-test-project';
  const expression = `(async () => {
    const app = AIAE, ctx = app.ctx(), id = '${id}';
    const wait = () => new Promise(resolve => setTimeout(resolve, 200));
    if (ctx.pageKey === 'systems') {
      if (new URL(location.href).searchParams.has('create')) {
        app.model.createSystem({ id, templateId: 'jp-newsletter', overrides: { name: 'Deletion test project' } });
        document.querySelector('[data-action="shell-system-menu"]').click();
        const retiredInPicker = !!document.querySelector('[data-system-option="jp-consult"]');
        app.ui.closeOverlay();
        return { retiredInPicker, market:app.ctx().marketScope.name,
          marketOption:!!document.querySelector('[data-action="shell-market-menu"]') };
      }
      return { deleted: !app.store.sys(id), retiredOnPage: /Consultation Request Fast-Track/.test(document.querySelector('main').innerText) };
    }
    const gear = document.querySelector('#s-sidebar a[href*="view=settings"]');
    if (ctx.view === 'overview') {
      const target = new URL(gear.href);
      return { heading: document.querySelector('#p-system-story-t').textContent,
        gearOpensSettings: target.pathname.endsWith('/system.html') && target.searchParams.get('sys') === id && target.searchParams.get('view') === 'settings',
        sideSettingsPresent: !!document.querySelector('#s-sidebar a[href*="view=settings"]'),
        morePresent: !!document.querySelector('[data-action="shell-project-more"]') };
    }
    const gearSelected = gear.getAttribute('aria-current') === 'page';
    const button = document.querySelector('[data-action="p-system-delete"]');
    const deleteAtEnd = !!button.closest('.p-project-settings-card') && document.querySelector('.p-system-settings-modern').dataset.section==='archive';
    button.click();
    document.querySelector('dialog [data-value="secondary"]').click();
    await wait();
    const survivedCancel = !!app.store.sys(id);
    let destination;
    app.nav.go = (page, options) => { destination = { page, options }; };
    app.rerender = () => {};
    button.click();
    document.querySelector('dialog [data-value="primary"]').click();
    for (let attempt = 0; attempt < 5 && app.store.sys(id); attempt++) await wait();
    return { gearSelected, deleteAtEnd, survivedCancel, removed: !app.store.sys(id), destination };
  })()`;
  const pages = [
    'systems.html?u=1&coach=0&create=1',
    'system.html?sys=' + id + '&view=overview&coach=0',
    'system.html?sys=' + id + '&view=settings&section=archive&coach=0',
    'systems.html?u=1&coach=0'
  ];
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '14995',
    '--wait', '650', '--eval', expression, ...pages],
  { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8e6 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const [initial, overview, deletion, reloaded] = JSON.parse(run.stdout).map(row => row.eval);
  assert.deepEqual(initial, { retiredInPicker: false, market: 'Japan', marketOption: false });
  assert.deepEqual(overview, { heading: 'Progress so far', gearOpensSettings: true, sideSettingsPresent: true, morePresent: true });
  assert.deepEqual(deletion, { gearSelected: true, deleteAtEnd: true, survivedCancel: true, removed: true,
    destination: { page: 'systems', options: { ws: 'ws-jp-digital-sales' } } });
  assert.deepEqual(reloaded, { deleted: true, retiredOnPage: false });
});
