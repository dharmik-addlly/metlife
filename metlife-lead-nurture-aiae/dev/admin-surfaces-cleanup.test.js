const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function smoke(expression, pages, port, extra = []) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', String(port), '--wait', '650', ...extra,
    '--eval', expression, ...pages
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout);
}

test('workspace people view is compact and exposes member administration actions', () => {
  const expression = `(() => {
    const card = document.querySelector('[data-tour="members"]');
    return {
      text: card?.textContent.replace(/\\s+/g, ' ').trim(),
      columns: Array.from(card?.querySelectorAll('thead th') || []).map(x => x.textContent.trim()),
      add: !!card?.querySelector('[data-action="p-workspace-add-member"]'),
      edits: card?.querySelectorAll('[data-action="p-workspace-edit-member"]').length || 0,
      removes: card?.querySelectorAll('[data-action="p-workspace-remove-member"]').length || 0,
      ssoTable: !!document.querySelector('#p-ws-groups'),
      overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth
    };
  })()`;
  const report = smoke(expression, ['workspace.html?u=1'], 9541)[0];
  assert.deepEqual(report.errors, []);
  assert.deepEqual(report.eval.columns, ['Person', 'Roles', 'Access group', 'Actions']);
  assert.equal(report.eval.add, true);
  assert.ok(report.eval.edits >= 8);
  assert.ok(report.eval.removes >= 8);
  assert.equal(report.eval.ssoTable, false);
  assert.doesNotMatch(report.eval.text, /Sample persona|SG-AIAE|Active/);
  assert.equal(report.eval.overflow, false);
});

test('workspace member can be added, edited and removed in the session', () => {
  const expression = `(async () => {
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    document.querySelector('[data-action="p-workspace-add-member"]')?.click();
    await wait(50);
    let dialog = document.querySelector('dialog[open]');
    const person = dialog?.querySelector('[name="person"]');
    if (person) person.value = 'p-meera';
    const viewer = dialog?.querySelector('[name="roles"][value="viewer"]');
    if (viewer) viewer.checked = true;
    const group = dialog?.querySelector('[name="group"]');
    if (group) group.value = 'AIAE-IN-DigitalMarketing-Viewers';
    dialog?.querySelector('button[type="submit"]')?.click();
    await wait(180);
    const added = !!document.querySelector('[data-member="p-meera"]');

    document.querySelector('[data-action="p-workspace-edit-member"][data-member="p-meera"]')?.click();
    await wait(50);
    dialog = document.querySelector('dialog[open]');
    const ops = dialog?.querySelector('[name="roles"][value="opsOwner"]');
    if (ops) ops.checked = true;
    dialog?.querySelector('button[type="submit"]')?.click();
    await wait(180);
    const edited = document.querySelector('[data-member="p-meera"]')?.textContent.includes('Operations Owner');

    document.querySelector('[data-action="p-workspace-remove-member"][data-member="p-meera"]')?.click();
    await wait(50);
    dialog = document.querySelector('dialog[open]');
    dialog?.querySelector('button[type="submit"]')?.click();
    await wait(180);
    return {
      added,
      edited,
      removed: !document.querySelector('[data-member="p-meera"]'),
      override: AIAE.store.get().session.p_wsMembers?.['ws-in-digital-marketing']
    };
  })()`;
  const report = smoke(expression, ['workspace.html?u=1'], 9422, ['--fresh'])[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.added, true);
  assert.equal(report.eval.edited, true);
  assert.equal(report.eval.removed, true);
  assert.ok(Array.isArray(report.eval.override));
});

test('monitoring connections are selected and stored per system', () => {
  const expression = `(async () => {
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    const hero = AIAE.registry.systemSeeds['in-lead-nurturing'];
    const second = AIAE.registry.systemSeeds['in-web2call'];
    AIAE.store.commit('Add monitoring systems', st => {
      st.systems['in-lead-nurturing'] = AIAE.model.build(hero, 'design.start', { seed: true });
      st.systems['in-web2call'] = AIAE.model.build(second, 'setup.created', { seed: true });
    });
    await wait(100);
    const connect = document.querySelector('[data-action="ops-manage-workspace-monitoring"]');
    connect?.click();
    await wait(50);
    let sheet = document.querySelector('dialog[open]');
    const systemSelect = sheet?.querySelector('[name="monitoring-system"]');
    const title = sheet?.querySelector('h1,h2,[class*="title"]')?.textContent.replace(/\\s+/g, ' ').trim();
    const initialText = sheet?.textContent.replace(/\\s+/g, ' ').trim();
    const names = Array.from(sheet?.querySelectorAll('[data-workspace-monitor-source]') || []).map(x => x.textContent.replace(/\\s+/g, ' ').trim());
    sheet?.querySelector('[data-action="ops-edit-workspace-source"][data-source="database"]')?.click();
    await wait(60);
    let dialog = Array.from(document.querySelectorAll('dialog[open]')).pop();
    dialog.querySelector('[name="endpoint"]').value = 'sample-database-reference';
    dialog?.querySelector('button[type="submit"]')?.click();
    await wait(180);
    document.querySelector('[data-action="ops-manage-workspace-monitoring"]')?.click();
    await wait(50);
    sheet = document.querySelector('dialog[open]');
    const database = sheet?.querySelector('[data-workspace-monitor-source="database"]');
    const firstConnected = database?.textContent.includes('Connected');
    const switcher = sheet?.querySelector('[name="monitoring-system"]');
    if (switcher) {
      switcher.value = 'in-web2call';
      switcher.dispatchEvent(new Event('change', { bubbles: true }));
    }
    await wait(320);
    sheet = document.querySelector('dialog[open]');
    const secondDatabase = sheet?.querySelector('[data-workspace-monitor-source="database"]');
    const stored = AIAE.store.get().session.p_monitoringConnections || {};
    return {
      button: !!connect,
      title,
      initialText,
      selected: systemSelect?.value,
      choices: Array.from(systemSelect?.options || []).map(x => x.textContent.trim()),
      names,
      firstConnected,
      secondConnected: secondDatabase?.textContent.includes('Connected'),
      heroStored: stored['in-lead-nurturing']?.database?.status,
      secondStored: stored['in-web2call']?.database?.status,
      test: !!database?.querySelector('[data-action="ops-test-workspace-source"]'),
      edit: !!database?.querySelector('[data-action="ops-edit-workspace-source"]'),
      disconnect: !!database?.querySelector('[data-action="ops-disconnect-workspace-source"]')
    };
  })()`;
  const report = smoke(expression, ['operations.html?u=1'], 9423, ['--fresh'])[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.button, true);
  assert.match(report.eval.title, /Monitoring connections · India Lead Management System/);
  assert.doesNotMatch(report.eval.initialText, /India workspace/);
  assert.equal(report.eval.selected, 'in-lead-nurturing');
  assert.deepEqual(report.eval.choices, ['India Lead Management System', 'India Web-to-Call & Face-to-Face Fast-Track']);
  assert.equal(report.eval.names.length, 5);
  assert.match(report.eval.names.join(' '), /Application database/i);
  assert.match(report.eval.names.join(' '), /Application logs/i);
  assert.match(report.eval.names.join(' '), /Metrics and traces/i);
  assert.match(report.eval.names.join(' '), /LangSmith AI traces/i);
  assert.match(report.eval.names.join(' '), /Alert destination/i);
  assert.equal(report.eval.firstConnected, true);
  assert.equal(report.eval.secondConnected, false);
  assert.equal(report.eval.heroStored, 'connected');
  assert.equal(report.eval.secondStored, undefined);
  assert.equal(report.eval.test, true);
  assert.equal(report.eval.edit, true);
  assert.equal(report.eval.disconnect, true);
});

test('approvals page uses compact queues and a light empty state', () => {
  const expression = `(() => ({
    text: document.querySelector('main')?.textContent.replace(/\\s+/g, ' ').trim(),
    tabs: Array.from(document.querySelectorAll('#p-approvals-tabs .c-tabs__list > .c-tab')).map(x => x.textContent.replace(/\\s+/g, ' ').trim()),
    banner: !!document.querySelector('.p-approvals-note'),
    boxed: !!document.querySelector('.p-approvals-body .c-empty--boxed'),
    art: !!document.querySelector('.p-approvals-body .c-empty__art'),
    viewSystems: !!document.querySelector('.p-approvals-body a[href*="systems.html"]'),
    overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth
  }))()`;
  const report = smoke(expression, ['approvals.html?sim=empty&u=1'], 9544)[0];
  assert.deepEqual(report.errors, []);
  assert.deepEqual(report.eval.tabs, ['For you0', 'Waiting for others0', 'Completed0']);
  assert.equal(report.eval.banner, false);
  assert.equal(report.eval.boxed, false);
  assert.equal(report.eval.art, false);
  assert.equal(report.eval.viewSystems, true);
  assert.doesNotMatch(report.eval.text, /What is an approval/);
  assert.equal(report.eval.overflow, false);
});

test('desktop navigation collapses to an icon rail and expands again', () => {
  const expression = `(async () => {
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    const root = document.querySelector('#app > .s-shell');
    const button = document.querySelector('[data-action="shell-toggle-sidebar-collapse"]');
    const before = root?.getAttribute('data-sb');
    const beforeLabel = button?.getAttribute('aria-label');
    button?.click();
    await wait(80);
    return {
      controls: document.querySelectorAll('[data-action="shell-toggle-sidebar-collapse"]').length,
      before,
      after: root?.getAttribute('data-sb'),
      beforeLabel,
      afterLabel: document.querySelector('[data-action="shell-toggle-sidebar-collapse"]')?.getAttribute('aria-label'),
      saved: AIAE.store.get().session.prefs.sidebarCollapsed,
      iconLinksHaveTitles: Array.from(document.querySelectorAll('.s-sidebar a')).every(x => !!x.getAttribute('title')),
      overflow: document.documentElement.scrollWidth > innerWidth
    };
  })()`;
  const reports = smoke(expression, [
    'systems.html?u=1',
    'context.html?sys=in-lead-nurturing&view=questions&u=1'
  ], 9545);
  reports.forEach(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval.controls, 1);
    assert.equal(report.eval.iconLinksHaveTitles, true);
    assert.equal(report.eval.overflow, false);
  });
  assert.deepEqual(
    reports.map(report => [report.eval.before, report.eval.after, report.eval.beforeLabel, report.eval.afterLabel, report.eval.saved]),
    [
      ['full', 'rail', 'Collapse navigation', 'Expand navigation', true],
      ['rail', 'full', 'Expand navigation', 'Collapse navigation', false]
    ]
  );
});
