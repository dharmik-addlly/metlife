const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function runSmoke(expression, pages, port) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', String(port), '--wait', '700', '--eval', expression, ...pages
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout);
}

test('monitoring connections show every evidence source and its permission boundary', () => {
  const expression = `(() => {
    const ctx = AIAE.ctx();
    const rows = Array.from(document.querySelectorAll('[data-monitor-connection]'));
    return {
      view: ctx.view,
      tour: !!document.querySelector('[data-tour="monitoring-connections"]'),
      sources: rows.map(row => row.textContent.replace(/\\s+/g, ' ').trim()),
      readiness: document.querySelector('[data-monitor-readiness]')?.textContent.replace(/\\s+/g, ' ').trim(),
      controls: document.querySelector('[data-monitor-controls]')?.textContent.replace(/\\s+/g, ' ').trim(),
      overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth
    };
  })()`;
  const report = runSmoke(expression, [
    'operations.html?sys=in-lead-nurturing&view=connections&at=acceptance.approved&u=1'
  ], 9399)[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.view, 'connections');
  assert.equal(report.eval.tour, true);
  assert.equal(report.eval.sources.length, 6);
  assert.match(report.eval.sources.join(' '), /Application database/i);
  assert.match(report.eval.sources.join(' '), /Application logs/i);
  assert.match(report.eval.sources.join(' '), /Metrics and traces/i);
  assert.match(report.eval.sources.join(' '), /Campaign delivery events/i);
  assert.match(report.eval.sources.join(' '), /Sales handoff outcomes/i);
  assert.match(report.eval.sources.join(' '), /AIAE run results/i);
  assert.match(report.eval.sources.join(' '), /consent/i);
  assert.match(report.eval.sources.join(' '), /errors/i);
  assert.match(report.eval.sources.join(' '), /response time/i);
  assert.match(report.eval.sources.join(' '), /delivery/i);
  assert.match(report.eval.readiness, /Ready to analyse/i);
  assert.match(report.eval.controls, /Read-only/i);
  assert.match(report.eval.controls, /approved fields/i);
  assert.match(report.eval.controls, /India region/i);
  assert.match(report.eval.controls, /sensitive/i);
  assert.match(report.eval.controls, /cannot restart/i);
  assert.equal(report.eval.overflow, false);
});

test('missing monitoring evidence changes readiness and explains the unavailable analysis', () => {
  const expression = `(() => {
    const ctx = AIAE.ctx(), sys = ctx.sys;
    const before = AIAE.monitoring.connectionState(sys);
    sys.monitor.connections.logs.status = 'not-connected';
    const after = AIAE.monitoring.connectionState(sys);
    document.querySelector('[data-monitor-connection="logs"] button')?.click();
    const sheet = document.querySelector('.c-sheet');
    return {
      before: before.key,
      after: after.key,
      impact: after.detail,
      title: sheet?.querySelector('.c-overlay__title')?.textContent.trim(),
      detail: sheet?.textContent.replace(/\\s+/g, ' ').trim(),
      testAction: !!sheet?.querySelector('[data-action="ops-test-connection"]')
    };
  })()`;
  const report = runSmoke(expression, [
    'operations.html?sys=in-lead-nurturing&view=connections&at=acceptance.approved&u=1'
  ], 9400)[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.before, 'ready');
  assert.equal(report.eval.after, 'partial');
  assert.match(report.eval.impact, /logs|failures|retries/i);
  assert.match(report.eval.title, /Application logs/i);
  assert.match(report.eval.detail, /Read-only/i);
  assert.match(report.eval.detail, /Retention/i);
  assert.match(report.eval.detail, /Approval/i);
  assert.equal(report.eval.testAction, true);
});

test('overview cannot report healthy when a required monitoring connection is missing', () => {
  const expression = `(() => {
    const ctx = AIAE.ctx(), sys = ctx.sys;
    sys.monitor.connections.database.status = 'not-connected';
    AIAE.shell.render(AIAE.ctx());
    return {
      state: document.querySelector('[data-monitor-evidence]')?.textContent.replace(/\\s+/g, ' ').trim(),
      connectionLink: !!document.querySelector('[data-action="ops-open-connections"]')
    };
  })()`;
  const report = runSmoke(expression, [
    'operations.html?sys=in-lead-nurturing&view=overview&at=acceptance.approved&u=1'
  ], 9401)[0];
  assert.deepEqual(report.errors, []);
  assert.doesNotMatch(report.eval.state, /^Healthy\b/i);
  assert.match(report.eval.state, /Partial|connection|database/i);
  assert.equal(report.eval.connectionLink, true);
});

test('system health exposes the current suggestion for review', () => {
  const expression = `(async () => {
    const section = document.querySelector('[data-tour="suggestions"]');
    const button = section?.querySelector('[data-action="ops-open-rec"]');
    const suggestion = button?.textContent.replace(/\\s+/g, ' ').trim();
    button?.click();
    await new Promise(resolve => setTimeout(resolve, 400));
    return {
      heading: section?.querySelector('h2')?.textContent.trim(),
      suggestion,
      headerAction: document.querySelector('.p-operations-actions [data-action="ops-open-rec"]')?.textContent.trim(),
      /* A suggestion opens as a message in the Conversation panel, with its evidence card. */
      drawer: !!document.querySelector('.s-ask .p-operations-recbody')
    };
  })()`;
  const report = runSmoke(expression, [
    'operations.html?sys=in-lead-nurturing&view=health&at=acceptance.approved&u=1'
  ], 9402)[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.heading, 'Suggestions to review');
  assert.match(report.eval.suggestion, /REC-/i);
  assert.match(report.eval.headerAction, /Review suggestion/i);
  assert.ok(report.eval.drawer);
});
