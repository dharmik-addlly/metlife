const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function smoke(expression, pages, port, extra = []) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', String(port), '--wait', '700', ...extra,
    '--eval', expression, ...pages
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout);
}

test('the fixed workspace and global system selector appear on workspace and system pages', () => {
  const expression = `(async () => {
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    document.querySelector('[data-action="shell-system-menu"]')?.click();
    await wait(40);
    return {
      workspace: document.querySelector('.s-ws')?.textContent.replace(/\\s+/g, ' ').trim(),
      selector: document.querySelector('.s-system-context')?.textContent.replace(/\\s+/g, ' ').trim(),
      all: !!document.querySelector('[data-system-option="all"]'),
      options: Array.from(document.querySelectorAll('[data-system-option]')).map(x => x.textContent.replace(/\\s+/g, ' ').trim()),
      optionRoles: Array.from(document.querySelectorAll('[data-system-option]')).map(x => x.getAttribute('role')),
      current: document.querySelector('.s-system-context')?.getAttribute('data-system-id') || '',
      overflow: document.documentElement.scrollWidth > innerWidth
    };
  })()`;
  const reports = smoke(expression, [
    'systems.html?at=context.questions&atsys=in-lead-nurturing&u=1',
    'context.html?sys=in-lead-nurturing&view=conversation&at=context.questions&u=1'
  ], 9441);
  reports.forEach(report => assert.deepEqual(report.errors, []));
  assert.match(reports[0].eval.workspace, /India · Lead Management/);
  assert.match(reports[0].eval.selector, /All systems/);
  assert.equal(reports[0].eval.all, true);
  assert.ok(reports[0].eval.optionRoles.length > 0 && reports[0].eval.optionRoles.every(role => role === 'menuitem'));
  assert.ok(reports[0].eval.options.some(x => /India Lead Management System/.test(x) && /Context|Requirements|Data|Design|Plan|Build|Test|User testing|Go live|Monitor/.test(x)));
  assert.equal(reports[1].eval.current, 'in-lead-nurturing');
  assert.match(reports[1].eval.selector, /India Lead Management System/);
  assert.equal(reports[1].eval.overflow, false);
});

test('switching systems preserves a lifecycle page and its current view', () => {
  const expression = `(async () => {
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    const seed = AIAE.registry.systemSeeds['in-web2call'];
    AIAE.store.get().systems['in-web2call'] = AIAE.model.build(seed, 'setup.created', { seed: true });
    AIAE.rerender();
    await wait(80);
    document.querySelector('[data-action="shell-system-menu"]')?.click();
    await wait(40);
    const link = document.querySelector('[data-system-option="in-web2call"]');
    return {
      label: link?.textContent.replace(/\\s+/g, ' ').trim(),
      href: link?.getAttribute('href') || ''
    };
  })()`;
  const report = smoke(expression, [
    'context.html?sys=in-lead-nurturing&view=conversation&at=context.questions&u=1'
  ], 9442)[0];
  assert.deepEqual(report.errors, []);
  assert.match(report.eval.label, /India Web-to-Call/);
  assert.match(report.eval.label, /Context/);
  assert.match(report.eval.href, /context\.html/);
  assert.match(report.eval.href, /sys=in-web2call/);
  assert.match(report.eval.href, /view=conversation/);
});

test('the global system context stays compact on mobile', () => {
  const expression = `(() => ({
    selector: !!document.querySelector('.s-system-context'),
    collapseControls: document.querySelectorAll('[data-action="shell-toggle-sidebar-collapse"]').length,
    overflow: document.documentElement.scrollWidth > innerWidth,
    width: document.querySelector('.s-system-context')?.getBoundingClientRect().width || 0
  }))()`;
  const report = smoke(expression, [
    'context.html?sys=in-lead-nurturing&view=conversation&at=context.questions&u=1'
  ], 9443, ['--width', '390', '--height', '844'])[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.selector, true);
  assert.equal(report.eval.collapseControls, 0);
  assert.equal(report.eval.overflow, false);
  assert.ok(report.eval.width > 0 && report.eval.width <= 180);
});
