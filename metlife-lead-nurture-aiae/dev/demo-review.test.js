const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');
const vm = require('node:vm');

test('policy requests never disable consent or increase the active follow-up cap', async () => {
  let page;
  const A = {
    util: { html: () => '' }, person: () => ({ name: 'Sample compliance role' }),
    page: (key, definition) => { page = definition; },
    bus: { on: () => {} },
    ui: { icon: () => '', textarea: () => '', confirm: () => Promise.resolve(true),
      modal: { open: () => Promise.resolve('primary'), lastData: { reason: 'Test proposal' } } }
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/pages/build.js'), 'utf8'), { window: { AIAE: A } });
  const sys = { id: 'test', approvers: { compliance: 'reviewer' }, build: { rules: { optIn: true, maxFollowUps: 3 } } };
  const ctx = { sys, user: { id: 'requester' }, content: () => ({ guardrails: {} }), store: { commit: (label, fn) => fn({ systems: { test: sys } }) } };
  page.actions['build-optin'](ctx);
  await new Promise(setImmediate);
  assert.equal(sys.build.rules.optIn, true);
  assert.equal(sys.build.override.status, 'requested');
  page.actions['build-cap-override'](ctx);
  await new Promise(setImmediate);
  assert.equal(sys.build.rules.maxFollowUps, 3);
  assert.equal(sys.build.override.status, 'requested');
  page.actions['build-rule-num'](ctx, { name: 'maxFollowUps', value: '5' });
  assert.equal(sys.build.rules.maxFollowUps, 3);
});

test('tour previews preserve saved work and cannot create approval records', () => {
  const expression = `(() => {
    const A = window.AIAE;
    const key = A.store.key;
    A.jobs.stopTimers();
    if (!A.preview) {
      sessionStorage.setItem('review-saved-work', localStorage.getItem(key));
      return { baseline: true, sampleNotice: !!document.querySelector('.s-sample-notice'), demoBadge: !!document.querySelector('[data-tour="demo-badge"]') };
    }
    const saved = sessionStorage.getItem('review-saved-work');
    const before = JSON.stringify(A.store.get().systems);
    A.store.commit('Attempt preview mutation', state => {
      state.systems['in-lead-nurturing'].name = 'MUST NOT BE SAVED';
    });
    const sys = A.store.sys('in-lead-nurturing');
    const result = {
      savedUnchanged: localStorage.getItem(key) === saved,
      previewUnchanged: JSON.stringify(A.store.get().systems) === before,
      audit: sys.audit.length,
      namedApprovals: Object.values(sys.gates).filter(g => g.approvedBy || g.history.length).length,
      complianceBy: sys.golive?.compliance?.by || null,
      pilotBy: sys.golive?.pilot?.by || null,
      platformControls: A.platformGuardrails.length,
      shortSteps: A.registry.tourSteps.filter(s => s.track.includes('short')).length,
      fullSteps: A.registry.tourSteps.filter(s => s.track.length === 1 && s.track[0] === 'full').length,
      tourTrack: A.store.get().session.tour.track,
      trackControl: !!document.querySelector('[data-action="tour-track"]'),
      shortLabel: document.querySelector('#s-tour')?.textContent.includes('Short') || false,
      sampleNotice: !!document.querySelector('.s-sample-notice')
    };
    if (A.ctx().pageKey === 'build') {
      A.runAction('build-optin', { dataset: {} });
      result.consentOn = A.store.sys(sys.id).build.rules.optIn;
    }
    return result;
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9323', '--wait', '700', '--eval', expression,
    'systems.html?returning=1',
    'go-live.html?sys=in-lead-nurturing&at=golive.readiness&view=readiness&u=1',
    'operations.html?sys=in-lead-nurturing&at=acceptance.approved&u=1',
    'build.html?sys=in-lead-nurturing&at=build.running&view=build&u=1',
    'change.html?sys=in-lead-nurturing&at=change.ready&view=user-check&phase=uatTech&u=1'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout);
  assert.equal(reports[0].eval.sampleNotice, false);
  assert.equal(reports[0].eval.demoBadge, true);
  for (const report of reports.slice(1)) {
    assert.equal(report.eval.savedUnchanged, true, report.page);
    assert.equal(report.eval.previewUnchanged, true, report.page);
    assert.equal(report.eval.audit, 0, report.page);
    assert.equal(report.eval.namedApprovals, 0, report.page);
    assert.equal(report.eval.complianceBy, null, report.page);
    assert.equal(report.eval.pilotBy, null, report.page);
    assert.equal(report.eval.platformControls, 19);
    assert.equal(report.eval.shortSteps, 0);
    assert.equal(report.eval.fullSteps, 65);
    assert.equal(report.eval.tourTrack, 'full');
    assert.equal(report.eval.trackControl, false);
    assert.equal(report.eval.shortLabel, false);
    assert.equal(report.eval.sampleNotice, true);
    if (report.eval.consentOn !== undefined) assert.equal(report.eval.consentOn, true);
  }
});

test('legacy short-tour links open the single complete demo flow', () => {
  const expression = `(() => ({
    track: window.AIAE.store.get().session.tour.track,
    steps: window.AIAE.registry.tourSteps.length,
    progress: document.querySelector('.s-tour__ptext')?.textContent.trim(),
    hasTrackControl: !!document.querySelector('[data-action="tour-track"]'),
    hasShortCopy: document.querySelector('#s-tour')?.textContent.includes('Short') || false
  }))()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9324', '--wait', '700', '--eval', expression,
    'systems.html?tour=0&demo=1&track=short'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const report = JSON.parse(run.stdout)[0].eval;
  assert.equal(report.track, 'full');
  assert.equal(report.steps, 65);
  assert.equal(report.progress, 'Step 1 of 65');
  assert.equal(report.hasTrackControl, false);
  assert.equal(report.hasShortCopy, false);
});
