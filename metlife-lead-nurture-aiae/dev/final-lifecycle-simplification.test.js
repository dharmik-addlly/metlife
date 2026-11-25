const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', String(port), '--width', String(width), '--wait', '450', '--eval', expression, ...pages
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.evalError, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('final lifecycle exposes only surviving views', () => {
  const [result] = browser(`(() => ({
    test: AIAE.stage('test').views.map(view => view.key),
    uat: AIAE.stage('uat').views.map(view => view.key),
    golive: AIAE.stage('golive').views.map(view => view.key)
  }))()`, ['test.html?sys=in-lead-nurturing&view=running&at=test.running&u=1'], 9501);

  assert.deepEqual(result.test, ['running', 'final', 'evidence']);
  assert.deepEqual(result.uat, ['testing']);
  assert.deepEqual(result.golive, ['readiness']);
});

test('legacy final lifecycle links resolve to surviving views', () => {
  const results = browser(`(() => ({ page: AIAE.ctx().pageKey, view: AIAE.ctx().view }))()`, [
    'test.html?sys=in-lead-nurturing&view=results&at=test.issue&u=1',
    'test.html?sys=in-lead-nurturing&view=issue&at=test.issue&u=1',
    'uat.html?sys=in-lead-nurturing&view=release&at=uat.release&u=1'
  ], 9502);

  assert.deepEqual(results.map(result => result.view), ['running', 'running', 'testing']);
});

test('test outcomes and manual UAT records stay separate', () => {
  const [result] = browser(`(() => {
    const base = AIAE.ctx().sys;
    const testSys = AIAE.model.build(AIAE.model.spineFor(base), 'test.issue');
    const scenarios = AIAE.testLib.scenarios(testSys);
    const firstScenario = scenarios[0];
    const firstCase = firstScenario.cases[0];
    const stableId = firstCase.id;
    const uatCase = AIAE.uatLib.caseList(testSys)[0];
    const automatedBefore = JSON.stringify(testSys.test);
    const draft = AIAE.uatLib.saveCaseDraft(testSys, uatCase.id, { actual: 'Observed a duplicate lead.' });
    const rejected = AIAE.uatLib.recordCase(testSys, uatCase.id, {
      actual: 'Observed a duplicate lead.', comment: '', outcome: 'failed'
    }, 'p-priya', 123456);
    const saved = AIAE.uatLib.recordCase(testSys, uatCase.id, {
      actual: 'Observed a duplicate lead.', comment: 'The second submission was not merged.', outcome: 'failed'
    }, 'p-priya', 123456);
    const testResult = AIAE.testLib.caseResult(testSys, firstScenario, firstCase);
    return {
      stableId,
      expectedId: 'TC-' + firstScenario.id + '-P',
      scenarioStatus: AIAE.testLib.scenarioStatus(testSys, firstScenario),
      testResult,
      draft,
      rejected,
      saved,
      automatedUnchanged: automatedBefore === JSON.stringify(testSys.test),
      counts: AIAE.uatLib.counts(testSys)
    };
  })()`, ['test.html?sys=in-lead-nurturing&view=running&at=test.issue&u=1'], 9503);

  assert.equal(result.stableId, result.expectedId);
  assert.equal(result.scenarioStatus, 'done');
  assert.equal(result.testResult.status, 'done');
  assert.equal(result.draft.actual, 'Observed a duplicate lead.');
  assert.equal(result.draft.tester, undefined);
  assert.equal(result.rejected.ok, false);
  assert.match(result.rejected.error, /comment|feedback/i);
  assert.equal(result.saved.ok, true);
  assert.equal(result.saved.record.tester, 'p-priya');
  assert.equal(result.saved.record.completedAt, 123456);
  assert.equal(result.automatedUnchanged, true);
  assert.equal(result.counts.failed, 1);
  assert.equal(result.counts.ready, false);
});

test('go live readiness is based on nine documents', () => {
  const [result] = browser(`(() => {
    const sys = AIAE.model.build(AIAE.model.spineFor(AIAE.ctx().sys), 'golive.readiness');
    const initial = AIAE.golive.documentReadiness(sys);
    const docs = AIAE.golive.requiredDocuments(sys);
    docs.forEach((doc, index) => {
      AIAE.golive.setDocument(sys, doc.id, { name: doc.id + '.pdf', url: 'files/' + doc.id + '.pdf' }, 'p-priya', 1000 + index);
      AIAE.golive.setDocumentReviewed(sys, doc.id, true, 'p-priya', 2000 + index);
    });
    const complete = AIAE.golive.documentReadiness(sys);
    return { names: docs.map(doc => doc.name), initial, complete };
  })()`, ['go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.readiness&u=1'], 9504);

  assert.deepEqual(result.names, [
    'Handover document',
    'Knowledge-transfer guide and session record',
    'Operations runbook',
    'Monitoring and alert guide',
    'Deployment and rollback guide',
    'Support contacts and escalation path',
    'Delivery record: PR links, image digest and configuration',
    'UAT sheet and MetLife deployment guide',
    'Known limitations, open defects and required access'
  ]);
  assert.deepEqual(result.initial, { total: 9, present: 0, reviewed: 0, ready: false });
  assert.deepEqual(result.complete, { total: 9, present: 9, reviewed: 9, ready: true });
});

/* Page 19: the reference Test stage shows labelled sample results (see dev/test-experience.test.js for the full contract).
 * These four checks keep the original intent: every approved scenario and seven case types stay in requirement order,
 * all result states are distinct, each case keeps steps/expected/observed together, and legacy runner clutter is gone. */
test('testing shows every scenario and seven case types in requirement order', () => {
  const [result] = browser(`(() => {
    const expected = AIAE.testLib.scenarios(AIAE.ctx().sys);
    const model = AIAE.testReference.build(AIAE.ctx().sys);
    const shown = [...document.querySelectorAll('.t19-scn')];
    const req = document.querySelector('.t19-req[aria-pressed="true"]').dataset.req;
    return {
      expected: expected.map(item => ({ id: item.id, req: item.req })),
      actual: model.scenarios.map(item => ({ id: item.id, req: item.req, types: item.cases.map(c => c.type).join(',') })),
      shownCount: shown.length,
      shownExpected: expected.filter(item => item.req === req).length,
      shownCases: shown.map(item => item.querySelectorAll('.t19-case').length)
    };
  })()`, ['test.html?sys=in-lead-nurturing&view=running&at=test.fixed&u=1'], 9505);

  assert.deepEqual(result.actual.map(item => ({ id: item.id, req: item.req })), result.expected);
  assert.ok(result.actual.every(item => item.types === 'positive,negative,boundary,failure,consent,permission,recovery'));
  assert.equal(result.shownCount, result.shownExpected);
  assert.ok(result.shownCases.every(count => count === 7));
});

test('testing shows passed failed blocked and not run states', () => {
  const results = browser(`(() => ({
    statuses: [...new Set([...document.querySelectorAll('.t19-case')].map(item => item.dataset.status))].sort(),
    summary: [...document.querySelectorAll('.t19-filter')].map(item => item.textContent.replace(/\s+/g, ' ').trim()),
    failedFinding: !!document.querySelector('.t19-finding[data-status="failed"]')
  }))()`, [
    'test.html?sys=in-lead-nurturing&view=running&at=test.running&freeze=1&u=1&run=1',
    'test.html?sys=in-lead-nurturing&view=running&at=test.running&freeze=1&u=1&run=2'
  ], 9506);

  assert.ok(results[0].failedFinding);
  assert.ok(results[0].summary.some(label => /^Failed ?1$/.test(label)));
  assert.ok(!results[1].failedFinding);
  assert.ok(results[1].summary.some(label => /^Failed ?0$/.test(label)));
  assert.ok(results[1].summary.some(label => /^Blocked ?[1-9]/.test(label)) && results[1].summary.some(label => /^Not run ?[1-9]/.test(label)));
});

test('completed cases keep steps expected actual and outcome together', () => {
  const [result] = browser(`(async () => {
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    document.querySelector('[data-action="test-case-open"]').click();
    await wait(350);
    const drawer = document.querySelector('.t19-drawer');
    return {
      steps: drawer.querySelectorAll('.t19-steps li').length,
      expected: drawer.querySelector('.t19-lockbox p')?.textContent.trim() || '',
      runs: [...drawer.querySelectorAll('.t19-runrows li')].map(item => ({ status: item.dataset.status, observed: item.querySelector('p')?.textContent.trim() || '' }))
    };
  })()`, ['test.html?sys=in-lead-nurturing&view=running&at=test.issue&u=1'], 9507);

  assert.ok(result.steps > 0);
  assert.ok(result.expected.length > 0);
  assert.equal(result.runs.length, 2);
  assert.ok(result.runs.every(run => /passed|failed|blocked|unrun/.test(run.status) && run.observed.length > 0));
});

test('testing removes legacy result clutter and pretend runners', () => {
  const results = browser(`(() => ({
    views: AIAE.stage('test').views.map(view => view.label),
    clutter: document.querySelectorAll('.p-test-kpis,.c-agent-card,#p-test-filter,.p-test-rows__group,.p-test-task-col--evidence,[data-test-technical],#test-issue-review').length,
    start: document.querySelectorAll('[data-action="test-start"],[data-action="test-rerun"],[data-action="test-issue-approve"]').length,
    overflow: document.documentElement.scrollWidth > innerWidth + 1
  }))()`, [
    'test.html?sys=in-lead-nurturing&view=running&at=test.fixed&u=1',
    'test.html?sys=in-lead-nurturing&view=running&at=test.fixed&u=1'
  ], 9508, 390);

  results.forEach(result => {
    assert.deepEqual(result.views, ['Task tests', 'Final system testing', 'Evidence report']);
    assert.equal(result.clutter, 0);
    assert.equal(result.start, 0);
    assert.equal(result.overflow, false);
  });
});

test('evidence report has six concise sections and one inline decision', () => {
  const [result] = browser(`(() => {
    const ctx = AIAE.ctx();
    AIAE.preview = false;
    ctx.sys.fixture = false;
    ctx.sys.gates.uatRelease.sample = false;
    ctx.rerender();
    return {
      sections: [...document.querySelectorAll('[data-evidence-section]')].map(item => item.dataset.evidenceSection),
      gates: document.querySelectorAll('.c-gatebar[data-gate="uatRelease"]').length,
      requestChanges: document.querySelectorAll('[data-action="gate-request-changes"][data-gate="uatRelease"]').length,
      customApprovals: document.querySelectorAll('[data-action="test-approve-evidence"]').length,
      kpis: document.querySelectorAll('.p-test-kpis').length
    };
  })()`, ['test.html?sys=in-lead-nurturing&view=evidence&at=test.evidence&u=1'], 9509);

  assert.deepEqual(result.sections, ['tested-version', 'overall-outcome', 'final-testing', 'requirement-coverage', 'resolved-failures', 'evidence-links']);
  assert.equal(result.gates, 1);
  assert.equal(result.requestChanges, 1);
  assert.equal(result.customApprovals, 0);
  assert.equal(result.kpis, 0);
});

test('evidence approval starts one UAT preparation without a modal', () => {
  const [result] = browser(`(async () => {
    const ctx = AIAE.ctx();
    const editableUrl = new URL(location.href);
    editableUrl.searchParams.delete('at');
    editableUrl.searchParams.delete('preview');
    editableUrl.searchParams.delete('freeze');
    history.replaceState(null, '', editableUrl.href);
    AIAE.preview = false;
    ctx.sys.fixture = false;
    ctx.sys.gates.uatRelease.sample = false;
    AIAE.lifecycle.approve(ctx.sys, 'uatRelease', { by: 'p-rohan', role: 'uatTech', replay: true });
    AIAE.model.refreshGates(ctx.sys);
    ctx.rerender();
    await new Promise(resolve => setTimeout(resolve, 40));
    const approve = document.querySelector('[data-action="gate-approve"][data-gate="uatRelease"]');
    approve?.click();
    approve?.click();
    await new Promise(resolve => setTimeout(resolve, 100));
    const sys = AIAE.store.sys(ctx.sys.id);
    return {
      found: !!approve,
      approved: sys.gates.uatRelease.status,
      approvals: sys.gates.uatRelease.history.filter(item => item.status === 'approved').length,
      job: ((sys.jobs || {})['uat.deploy'] || {}).status || 'missing',
      loader: !!document.querySelector('.p-test-uat-preparation'),
      modal: !!document.querySelector('.c-modal,[role="dialog"]')
    };
  })()`, ['test.html?sys=in-lead-nurturing&view=evidence&at=test.evidence&u=1&returning=1&coach=0'], 9510);

  assert.equal(result.found, true);
  assert.equal(result.approved, 'approved');
  assert.equal(result.approvals, 1);
  assert.match(result.job, /running|done/);
  assert.equal(result.loader, true);
  assert.equal(result.modal, false);
});

test('UAT is one manual case workspace with one test URL and one decision', () => {
  const [result] = browser(`(() => ({
    urls: document.querySelectorAll('[data-uat-url]').length,
    openActions: document.querySelectorAll('[data-uat-open-system]').length,
    scenarios: document.querySelectorAll('[data-uat-scenario]').length,
    cases: [...document.querySelectorAll('[data-uat-case]')].map(item => ({
      id: item.dataset.uatCase,
      type: item.dataset.caseType,
      steps: item.querySelectorAll('[data-uat-steps] li').length,
      expected: item.querySelector('[data-uat-expected]')?.textContent.trim() || '',
      actual: !!item.querySelector('[name="actual"]'),
      comment: !!item.querySelector('[name="comment"]'),
      outcomes: item.querySelectorAll('[name="outcome"]').length
    })),
    gates: document.querySelectorAll('.c-gatebar[data-gate="uat"]').length,
    clutter: document.querySelectorAll('.p-uat-stepper,.p-uat-tiles,#p-uat-tabs,.p-uat-groups,.p-uat-issue,.p-uat-rail').length,
    overflow: document.documentElement.scrollWidth > innerWidth + 1
  }))()`, ['uat.html?sys=in-lead-nurturing&view=testing&at=uat.testing&u=1'], 9511, 390);

  assert.equal(result.urls, 1);
  assert.equal(result.openActions, 1);
  assert.ok(result.scenarios > 0);
  assert.ok(result.cases.length > 0);
  assert.ok(result.cases.every(item => item.id && item.type && item.steps && item.expected && item.actual && item.comment && item.outcomes === 3));
  assert.equal(result.gates, 1);
  assert.equal(result.clutter, 0);
  assert.equal(result.overflow, false);
});

test('UAT preserves drafts and requires feedback for failed cases', () => {
  const [result] = browser(`(async () => {
    const ctx = AIAE.ctx();
    AIAE.preview = false;
    ctx.sys.fixture = false;
    const card = document.querySelector('[data-uat-case]');
    const id = card.dataset.uatCase;
    const actual = card.querySelector('[name="actual"]');
    const comment = card.querySelector('[name="comment"]');
    actual.value = 'The lead remained duplicated.';
    actual.dispatchEvent(new Event('input', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 60));
    ctx.rerender();
    await new Promise(resolve => setTimeout(resolve, 60));
    const rerendered = document.querySelector('[data-uat-case="' + id + '"]');
    const kept = rerendered.querySelector('[name="actual"]').value;
    rerendered.querySelector('[name="outcome"][value="failed"]').checked = true;
    rerendered.querySelector('form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    await new Promise(resolve => setTimeout(resolve, 60));
    const error = document.querySelector('[data-uat-case="' + id + '"] [data-uat-error]')?.textContent || '';
    const finalCard = document.querySelector('[data-uat-case="' + id + '"]');
    finalCard.querySelector('[name="comment"]').value = 'The second submission was not merged.';
    finalCard.querySelector('form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    await new Promise(resolve => setTimeout(resolve, 80));
    const record = AIAE.store.sys(ctx.sys.id).uat.cases[id];
    return { kept, error, record };
  })()`, ['uat.html?sys=in-lead-nurturing&view=testing&at=uat.testing&u=1&returning=1&coach=0'], 9512);

  assert.equal(result.kept, 'The lead remained duplicated.');
  assert.match(result.error, /feedback|comment/i);
  assert.equal(result.record.outcome, 'failed');
  assert.equal(result.record.actual, 'The lead remained duplicated.');
  assert.equal(result.record.comment, 'The second submission was not merged.');
  assert.ok(result.record.tester);
  assert.ok(result.record.completedAt);
});

test('UAT approval goes straight to the acceptance decision and starts no handover job', () => {
  const [result] = browser(`(async () => {
    const ctx = AIAE.ctx();
    AIAE.preview = false;
    ctx.sys.fixture = false;
    ctx.sys.gates.uat.sample = false;
    AIAE.lifecycle.approve(ctx.sys, 'uat', { by: 'p-rohan', role: 'uatTech', replay: true });
    AIAE.model.refreshGates(ctx.sys);
    ctx.rerender();
    await new Promise(resolve => setTimeout(resolve, 40));
    const approve = document.querySelector('[data-action="gate-approve"][data-gate="uat"]');
    approve?.click();
    approve?.click();
    await new Promise(resolve => setTimeout(resolve, 100));
    const sys = AIAE.store.sys(ctx.sys.id);
    return {
      found: !!approve,
      status: sys.gates.uat.status,
      approvals: sys.gates.uat.history.filter(item => item.status === 'approved').length,
      job: ((sys.jobs || {})['golive.prepare'] || {}).status || 'missing',
      loader: !!document.querySelector('.p-uat-next-loader'),
      acceptanceLink: !!document.querySelector('a[href*="acceptance.html"]'),
      modal: !!document.querySelector('.c-modal,[role="dialog"]')
    };
  })()`, ['uat.html?sys=in-lead-nurturing&view=testing&at=uat.ready&u=1&returning=1&coach=0'], 9513);

  assert.equal(result.found, true);
  assert.equal(result.status, 'approved');
  assert.equal(result.approvals, 1);
  assert.equal(result.job, 'missing');
  assert.equal(result.loader, false);
  assert.equal(result.acceptanceLink, true);
  assert.equal(result.modal, false);
});

/* Page 20: the reference Hand over now shows a flat, inspectable package inventory with honest per-item status instead of nine
 * identical "reviewed" rows. The original intent is kept: flat readable rows with an owner and one action each, no layered
 * summary/aside clutter, a single decision area and no overflow on a narrow screen. */
test('go live shows a flat package inventory with an owner, a status and one inspect action per item', () => {
  const [result] = browser(`(() => ({
    items: [...document.querySelectorAll('.h20-item')].map(item => ({
      name: item.querySelector('.h20-item__main strong')?.textContent.trim() || '',
      owner: /Receiving: \\S/.test(item.querySelector('.h20-item__main')?.textContent || ''),
      status: item.dataset.status,
      inspect: item.querySelectorAll('[data-action="golive-item-open"]').length
    })),
    decisions: document.querySelectorAll('[data-tour="golive-decision"]').length,
    gates: document.querySelectorAll('.c-gatebar').length,
    uploads: document.querySelectorAll('main input[type="file"], main [data-action="golive-upload-document"]').length,
    clutter: document.querySelectorAll('.p-go-live-summary,.p-go-live-layout,.p-go-live-item,.p-go-live-aside,.p-go-live-review,[data-tour="readiness-ring"]').length,
    overflow: document.documentElement.scrollWidth > innerWidth + 1
  }))()`, ['go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.readiness&u=1'], 9514, 390);

  assert.deepEqual(result.items.map(item => item.name), [
    'Source and change manifest',
    'Setup and configuration guide',
    'Data and migration notes',
    'Case and result summary',
    'Known limitations and open items',
    'Operations guidance',
    'MetLife validation guide',
    'Delivery record: pull requests, image digest, deployment'
  ]);
  assert.ok(result.items.every(item => item.owner && item.inspect === 1 && ['ready', 'open', 'unavailable'].includes(item.status)));
  assert.equal(result.items.filter(item => item.status === 'unavailable').length, 1);
  assert.equal(result.decisions, 1);
  assert.equal(result.gates, 0);
  assert.equal(result.uploads, 0);
  assert.equal(result.clutter, 0);
  assert.equal(result.overflow, false);
});

test('the handover needs two acceptances, then starts one handover job without a modal', () => {
  const [result] = browser(`(async () => {
    const ctx = AIAE.ctx();
    AIAE.preview = false;
    ctx.sys.fixture = false;
    ctx.sys.gates.golive.sample = false;
    AIAE.model.refreshGates(ctx.sys);
    ctx.rerender();
    await new Promise(resolve => setTimeout(resolve, 40));
    const approve = document.querySelector('[data-action="gate-approve"][data-gate="golive"]');
    approve?.click();
    approve?.click();
    await new Promise(resolve => setTimeout(resolve, 100));
    const afterOne = { status: AIAE.store.sys(ctx.sys.id).gates.golive.status, pending: AIAE.lifecycle.pendingRoles(AIAE.store.sys(ctx.sys.id), 'golive') };
    AIAE.store.commit('Second acceptance', st => { const s = st.systems[ctx.sys.id]; AIAE.lifecycle.pendingRoles(s, 'golive').forEach(role => AIAE.lifecycle.approve(s, 'golive', { by: AIAE.model.pickApprover(s, role), role, requestOthers: false })); });
    await new Promise(resolve => setTimeout(resolve, 200));
    const sys = AIAE.store.sys(ctx.sys.id);
    return {
      found: !!approve,
      afterOne,
      status: sys.gates.golive.status,
      approvals: sys.gates.golive.history.filter(item => item.status === 'approved').length,
      job: ((sys.jobs || {})['golive.release'] || {}).status || 'missing',
      loader: !!document.querySelector('.p-golive-release-loader'),
      modal: !!document.querySelector('.c-modal,[role="dialog"]')
    };
  })()`, ['go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.confirm&u=1&returning=1&coach=0'], 9515);

  assert.equal(result.found, true);
  assert.equal(result.afterOne.status, 'awaiting');
  assert.equal(result.afterOne.pending.length, 1);
  assert.equal(result.status, 'approved');
  assert.equal(result.approvals, 1);
  assert.match(result.job, /running|done/);
  assert.equal(result.modal, false);
});

test('go live is one clean handover document and decision flow', () => {
  const [result] = browser(`(() => {
    const ctx = AIAE.ctx();
    AIAE.preview = false;
    ctx.sys.fixture = false;
    ctx.sys.gates.golive.sample = false;
    AIAE.model.refreshGates(ctx.sys);
    ctx.rerender();
    return {
      summaries: document.querySelectorAll('[data-golive-summary]').length,
      documents: document.querySelectorAll('[data-golive-document]').length,
      gates: document.querySelectorAll('.c-gatebar[data-gate="golive"]').length,
      requestChanges: document.querySelectorAll('[data-action="gate-request-changes"][data-gate="golive"]').length,
      approve: document.querySelectorAll('[data-action="gate-approve"][data-gate="golive"]').length,
      duplicatePackages: document.querySelectorAll('.p-go-live-banner,.p-go-live-guide,#p-go-live-handover-tabs,.p-golive-docs-collapsible').length,
      text: document.querySelector('main')?.innerText || '',
      overflow: document.documentElement.scrollWidth > innerWidth + 1
    };
  })()`, ['go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.confirm&u=1&returning=1&coach=0'], 9520, 390);

  assert.equal(result.summaries, 1);
  assert.equal(result.documents, 9);
  assert.equal(result.gates, 1);
  assert.equal(result.requestChanges, 1);
  assert.equal(result.approve, 1);
  assert.equal(result.duplicatePackages, 0);
  assert.doesNotMatch(result.text, /ingestion webhook|vault reference valid|monitoring listener/i);
  assert.equal(result.overflow, false);
});

test('handover completion opens MetLife delivery, and monitoring connections open after acceptance', () => {
  const results = browser(`(async () => {
    const ctx = AIAE.ctx();
    if (ctx.pageKey === 'operations') return {
      page: ctx.pageKey,
      view: ctx.view,
      system: ctx.sys.id,
      handover: document.querySelector('[data-monitor-handover]')?.textContent.replace(/\\s+/g, ' ').trim() || ''
    };
    AIAE.preview = false;
    ctx.sys.fixture = false;
    ctx.sys.gates.golive.sample = false;
    AIAE.model.refreshGates(ctx.sys);
    ctx.rerender();
    await new Promise(resolve => setTimeout(resolve, 40));
    document.querySelector('[data-action="gate-approve"][data-gate="golive"]')?.click();
    await new Promise(resolve => setTimeout(resolve, 100));
    AIAE.store.commit('Second acceptance', st => { const s = st.systems[ctx.sys.id]; AIAE.lifecycle.pendingRoles(s, 'golive').forEach(role => AIAE.lifecycle.approve(s, 'golive', { by: AIAE.model.pickApprover(s, role), role, requestOthers: false })); });
    for (let i = 0; i < 30 && !document.querySelector('.p-golive-complete'); i++) await new Promise(resolve => setTimeout(resolve, 10));
    return {
      page: ctx.pageKey,
      target: document.querySelector('.p-golive-complete a')?.href || '',
      success: !!document.querySelector('.p-golive-complete'),
      modal: !!document.querySelector('.c-modal,[role="dialog"]')
    };
  })()`, [
    'go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.confirm&u=1&returning=1&coach=0&speed=instant',
    'operations.html?sys=in-lead-nurturing&view=connections&at=acceptance.approved&handover=1&u=1&returning=1&coach=0'
  ], 9521);

  assert.equal(results[0].page, 'go-live');
  assert.equal(results[0].success, true);
  assert.match(results[0].target, /enterprise\.html.*sys=in-lead-nurturing.*view=delivery/i);
  assert.equal(results[0].modal, false);
  assert.equal(results[1].page, 'operations');
  assert.equal(results[1].view, 'connections');
  assert.equal(results[1].system, 'in-lead-nurturing');
  assert.match(results[1].handover, /India Lead Management System|Version 1/i);
});

test('complete demo covers approval inbox handover approval activation and monitoring', () => {
  const [result] = browser(`(() => ({
    ids: AIAE.registry.tourSteps.map(step => step.id),
    titles: AIAE.registry.tourSteps.map(step => step.title),
    pages: AIAE.registry.tourSteps.map(step => step.page),
    highlights: AIAE.registry.tourSteps.map(step => step.highlight)
  }))()`, ['systems.html?ws=ws-in-digital-marketing&returning=1&u=1'], 9522);

  assert.ok(result.pages.includes('approvals'));
  assert.ok(result.highlights.includes('golive-decision'));
  assert.ok(result.highlights.includes('golive-activation'));
  assert.ok(result.highlights.includes('monitoring-handover'));
  assert.ok(result.highlights.includes('monitoring-connections'));
  assert.ok(result.titles.some(title => /Accepting the handover/i.test(title)));
});
