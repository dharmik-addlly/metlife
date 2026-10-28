const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--wait', '800', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.ok(!report.eval.evalError, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('live setup validates fields, persists per system and never marks live checks as passed', () => {
  const [result] = browser(`(async () => {
    const wait = () => new Promise(r => setTimeout(r, 80));
    AIAE.preview = false;
    const ctx = AIAE.ctx();
    delete ctx.sys.monitor.environment;
    const connections = JSON.stringify(ctx.sys.monitor.connections);
    ctx.rerender();
    document.querySelector('[data-action="ops-setup-next"]').click();
    const blockedEmpty = AIAE.ctx().params.setup === 'environment';
    const fill = (name, value) => { document.querySelector('[name="' + name + '"]').value = value; };
    fill('url', 'https://user:secret@example.com');
    fill('resourceGroup', 'production-resources');
    fill('identity', 'monitor-reader');
    document.querySelector('[data-action="ops-setup-next"]').click();
    const urlError = document.querySelector('[data-setup-error]').textContent;
    fill('url', 'https://system.example.com');
    document.querySelector('[data-action="ops-setup-next"]').click();
    await wait();
    const sourcesStep = AIAE.ctx().params.setup;
    const draftStatus = AIAE.ctx().sys.monitor.environment.status;
    AIAE.ctx().nav.setView('connections', { setup: 'check' });
    await wait();
    document.querySelector('[data-action="ops-setup-finish"]').click();
    const incompleteBlocked = AIAE.ctx().params.setup === 'check' && /Complete/.test(document.querySelector('[data-setup-error]').textContent);
    AIAE.ctx().nav.setView('connections', { setup: 'sources' });
    await wait();
    ['database', 'logs', 'metrics', 'campaign', 'sales'].forEach(name => fill(name, name + '-reference'));
    document.querySelector('[data-action="ops-setup-next"]').click();
    await wait();
    document.querySelector('[data-action="ops-setup-check"]').click();
    await wait();
    const checked = !!AIAE.ctx().sys.monitor.environment.demoCheckedAt;
    const resultText = document.querySelector('[data-setup-result]').textContent;
    const pending = document.querySelector('.p-operations-checks').textContent;
    document.querySelector('[data-action="ops-setup-finish"]').click();
    await wait();
    const saved = AIAE.store.sys(ctx.sys.id).monitor.environment;
    const other = AIAE.model.build(AIAE.registry.systemSeeds['in-web2call'], 'setup.created', { seed: true });
    return { blockedEmpty, urlError, sourcesStep, draftStatus, incompleteBlocked, checked, resultText, pending, saved,
      otherConfig: other.monitor?.environment || null,
      connectionsUnchanged: connections === JSON.stringify(AIAE.ctx().sys.monitor.connections),
      finished: !AIAE.ctx().params.setup };
  })()`, ['operations.html?sys=in-lead-nurturing&view=connections&setup=environment&at=acceptance.approved&u=1&coach=0'], 9571);
  assert.equal(result.blockedEmpty, true);
  assert.match(result.urlError, /without credentials/);
  assert.equal(result.sourcesStep, 'sources');
  assert.equal(result.draftStatus, 'draft');
  assert.equal(result.incompleteBlocked, true);
  assert.equal(result.checked, true);
  assert.match(result.resultText, /Live connectivity has not been tested/);
  assert.match(result.pending, /Live check pending/);
  assert.equal(result.saved.url, 'https://system.example.com');
  assert.equal(result.saved.logs, 'logs-reference');
  assert.equal(result.saved.status, 'configured');
  assert.equal(result.otherConfig, null);
  assert.equal(result.connectionsUnchanged, true);
  assert.equal(result.finished, true);
});

test('connection setup is available before release and tour steps do not save sample details', () => {
  const results = browser(`(() => ({
    form: !!document.querySelector('#monitoring-setup-form'),
    step: document.querySelector('[data-setup-step]')?.dataset.setupStep,
    stored: AIAE.ctx().sys.monitor?.environment || null,
    notice: document.querySelector('.p-operations-setup__notice')?.textContent
  }))()`, [
    'operations.html?sys=in-lead-nurturing&view=connections&setup=environment&at=design.done&u=1',
    'operations.html?sys=in-lead-nurturing&view=connections&setup=sources&at=acceptance.approved&u=1',
    'operations.html?sys=in-lead-nurturing&view=connections&setup=check&at=acceptance.approved&u=1'
  ], 9572);
  results.forEach(result => {
    assert.equal(result.form, true);
    assert.equal(result.stored, null);
    assert.match(result.notice, /No live environment is contacted/);
  });
  assert.deepEqual(results.map(result => result.step), ['environment', 'sources', 'check']);
});
