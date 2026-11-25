/* AIAE Lead Nurturing — pages/test.js. Owner: package B6.
 * Test stage (S31–S34): running · results · evidence. Failed-scenario decisions stay inside Results.
 * test.run / test.fix / test.evidence. Every number on screen is derived from that state. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;
  var raw = U.raw;
  var T = AIAE.testLib;
  function caseTypeCount() { return T.caseTypes.length; }
  function caseTypeLabels() { return T.caseTypes.map(function (type) { return type.label; }).join(', '); }

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function C(ctx) { return T.content(ctx.sys); }
  function st(ctx) { return ctx.sys.test || { runs: [], results: {}, issue: null, evidence: { status: 'none' } }; }
  function job(ctx, key) { return AIAE.jobs.get(ctx.sys, key); }
  function running(ctx, key) { return AIAE.jobs.isRunning(ctx.sys, key); }
  function href(ctx, view, extra) { return ctx.nav.href('test', Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function person(id) { var p = AIAE.person(id); return p ? p.name : 'the approver'; }
  function issueOpen(s) { return !!(s.issue && (s.issue.status === 'open' || s.issue.status === 'fixing')); }
  function evidenceReady(s) { return !!(s.evidence && s.evidence.status === 'ready'); }
  function marketTz(ctx) { return U.tzLabel(ctx.sys.market); }

  function testLoaderSection(ctx, j, opts) {
    opts = opts || {};
    var steps = j.steps || [];
    var stepIdx = typeof j.stepIndex === 'number' ? j.stepIndex : 0;
    var pct = Math.max(0, Math.min(100, Number(j.progress !== undefined ? j.progress : (opts.pct !== undefined ? opts.pct : 0))));
    var stepList = steps.length ? h`<ol class="p-test-steps-list">${steps.map(function (s, idx) {
      var st = (j.status === 'done' || idx < stepIdx) ? 'done' : (idx === stepIdx && j.status === 'running') ? 'running' : 'todo';
      return h`<li data-status="${st}">
        <span class="p-test-step-mark" aria-hidden="true">${st === 'done' ? icon('check', { size: 12 }) : st === 'running' ? raw('<span class="c-spinner c-spinner--ai"></span>') : ''}</span>
        <span>${s.label}</span>
      </li>`;
    })}</ol>` : '';

    return h`<div class="p-test-step-loader">
      <section class="p-test-preparation" aria-live="polite" aria-busy="true">
        <span class="p-test-preparation__spinner" aria-hidden="true"></span>
        <div class="p-test-preparation__copy">
          <div class="p-test-progress__tags">${versionTag(ctx)}${datasetTag(ctx)}</div>
          <h2 class="p-test-preparation__title">${opts.title || 'Testing in the sandbox'}</h2>
          <p class="p-test-preparation__sub">${opts.subtitle || 'Executing test scenarios in the isolated test workload'}</p>
        </div>
        <strong class="p-test-preparation__percent">${pct}%</strong>
      </section>
      <div class="p-test-loader-agent">
        ${ui().agentCard({
          job: j,
          jobKey: opts.jobKey || 'test.run',
          agent: opts.agent || 'testing',
          title: opts.agentTitle || 'Testing & Verification Agent',
          description: opts.agentDesc || ('Running in isolated sandbox · ' + T.leads(ctx.sys, C(ctx)) + ' sample leads · No emails sent'),
          cancelAction: opts.cancelAction || 'cancel-job'
        })}
        ${stepList}
      </div>
    </div>`;
  }

  /* ------------------------------------------------------------------ shared states */
  function simState(ctx, o) {
    if (ctx.sim === 'loading') return h`<div class="p-test-stack">${ui().skeleton({ kind: 'tiles', count: 4 })}${ui().skeleton({ kind: 'table', count: 6 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: o.illus || 'search', title: o.emptyTitle, body: o.emptyBody, boxed: true, actions: o.emptyActions || [] });
    if (ctx.sim === 'error') return ui().errorState({ title: o.errorTitle || "Test results didn't load", body: o.errorBody || 'The sandbox did not answer in time, so nothing is shown. Your results are saved. Try again.', retryAction: o.retryAction || 'test-retry-sim' });
    return null;
  }
  function scStatusChip(status) {
    if (status === 'running') return ui().statusChip({ label: 'In progress', tone: 'ai', spin: true });
    if (status === 'passed' || status === 'passed-live') return ui().statusChip({ label: 'Tested · Passed', tone: 'success', icon: 'check' });
    if (status === 'failed') return ui().statusChip({ label: 'Tested · Failed', tone: 'danger', icon: 'x' });
    return ui().statusChip({ label: 'Not tested', tone: 'neutral' });
  }
  function caseSummaryText(sc, status) {
    var cases = sc.cases || [];
    var total = cases.length || 4;
    if (status === 'running') return 'Running ' + total + ' cases…';
    if (status === 'queued') return total + ' cases ready';
    if (status === 'failed') {
      var nFailed = cases.filter(function (tc) { return T.caseStatus(sc, tc, status) === 'failed'; }).length || 1;
      return (total - nFailed) + ' passed · ' + nFailed + ' failed';
    }
    return total + ' of ' + total + ' passed';
  }
  function versionTag(ctx) { return ui().tag({ label: T.versionLabel(ctx.sys), icon: 'git-branch', size: 'md' }); }
  function datasetTag(ctx) {
    var c = C(ctx);
    return ui().tag({ label: T.leads(ctx.sys, c) + ' ' + c.datasetLabel + ' · no customer data · no emails sent', icon: 'database', size: 'md' });
  }
  function scenarioById(ctx, id) { return T.scenarios(ctx.sys, C(ctx)).filter(function (s) { return s.id === id; })[0] || null; }
  function observedOf(ctx, s, status) {
    if (status === 'failed' && s.failObserved) return s.failObserved;
    return s.observed;
  }
  function counterOf(ctx, s, status) {
    if (status === 'failed' && s.failCounter) return s.failCounter;
    return s.counter;
  }
  function flowLabel(ctx, flowId) {
    var f = (ctx.sys.flow || []).filter(function (x) { return x.id === flowId; })[0];
    if (f) return f.label;
    return flowId === 'audit' ? 'Decision log' : (flowId.charAt(0).toUpperCase() + flowId.slice(1));
  }

  /* ================================================================== S31 running */
  function etaText(j) {
    return 'Step ' + Math.min((j.stepIndex || 0) + 1, (j.steps || []).length) + ' of ' + (j.steps || []).length;
  }
  function scenarioRows(ctx, mode) {
    var c = C(ctx), s = st(ctx);
    var list = T.scenarios(ctx.sys, c);
    var lastGroup = -1;
    var rows = [];
    rows.push(h`<li class="p-test-task-head" aria-hidden="true">
      <span class="p-test-task-th p-test-task-th--status">Status</span>
      <span class="p-test-task-th p-test-task-th--req">Requirement</span>
      <span class="p-test-task-th p-test-task-th--scenario">Scenario</span>
      <span class="p-test-task-th p-test-task-th--cases">All Tests (Plan cases)</span>
      <span class="p-test-task-th p-test-task-th--evidence">Evidence / Verified</span>
    </li>`);
    list.forEach(function (sc) {
      var status = mode === 'live' ? (T.liveStatus(ctx.sys, sc) || 'queued') : (s.results[sc.id] || 'queued');
      if (sc.group !== lastGroup) {
        lastGroup = sc.group;
        rows.push(h`<li class="p-test-rows__group"><span class="c-flow-num" data-n="${Math.min(sc.group + 1, 6)}" aria-hidden="true">${sc.group + 1}</span><span>${flowLabel(ctx, sc.flow)}</span><span class="u-subtle">· ${sc.groupLabel}</span></li>`);
      }
      var counter = status === 'queued' ? 'Waiting to run · ' + caseTypeCount() + ' cases' : (status === 'running' ? 'Checking ' + T.leads(ctx.sys, c) + ' leads · running ' + caseTypeCount() + ' cases…' : counterOf(ctx, sc, status));
      rows.push(h`<li class="p-test-row p-test-task-row" data-status="${status}">
        <div class="p-test-task-col p-test-task-col--status">
          ${scStatusChip(status)}
        </div>
        <div class="p-test-task-col p-test-task-col--req">
          ${ui().reqChip(sc.req)}
          <span class="p-test-task-flow">${flowLabel(ctx, sc.flow)}</span>
        </div>
        <div class="p-test-task-col p-test-task-col--scenario">
          <div class="p-test-task-topline">
            <span class="p-test-task-id">${sc.id}</span>
            <strong class="p-test-task-title">${sc.planTitle || sc.title}</strong>
            ${ui().tag({ label: sc.type ? (sc.type.charAt(0).toUpperCase() + sc.type.slice(1) + ' path') : 'Happy path', size: 'sm' })}
          </div>
          <div class="p-test-task-q">${sc.question}</div>
        </div>
        <div class="p-test-task-col p-test-task-col--cases">
          <div class="p-test-casetypes" aria-label="${caseTypeCount()} test cases">
            ${(sc.cases || []).map(function (tc) {
              var tcStat = T.caseStatus(sc, tc, status);
              return h`<span class="p-test-case-chip" data-type="${tc.caseType}" data-status="${tcStat}" title="${tc.testId}: ${tc.caseLabel} (${tc.title}) · ${tcStat}">${tc.caseLabel}</span>`;
            })}
          </div>
          <span class="p-test-task-cases-summary">${caseSummaryText(sc, status)}</span>
        </div>
        <div class="p-test-task-col p-test-task-col--evidence">
          <span class="p-test-task-counter">${counter}</span>
        </div>
      </li>`);
    });
    return h`<ol class="p-test-rows p-test-task-list" aria-label="Scenarios in lead-journey order">${rows}</ol>`;
  }
  function renderRunning(ctx) {
    var sim = simState(ctx, { emptyTitle: 'No scenarios to run yet', emptyBody: 'Test scenarios come from the approved build plan.', emptyActions: [{ label: 'Open the build plan', href: ctx.nav.href('plan', { sys: ctx.sys.id, view: 'tests' }), variant: 'secondary' }] });
    if (sim) return sim;
    var sys = ctx.sys, c = C(ctx), s = st(ctx);
    var total = T.total(sys, c);
    var totalCases = total * caseTypeCount();
    if (sys.gates.code.status !== 'approved') {
      return ui().emptyState({ illustration: 'locked', boxed: true, tour: 'scenario-progress', title: 'Build the system before testing', body: 'Independent testing needs a reviewed Build candidate and real execution results. This prototype connects no test runner, so nothing here has run. The sample walkthrough shows what the stage looks like.', actions: [{ label: 'Go to Build', href: ctx.nav.stageHref(sys, 'build'), variant: 'primary', iconRight: 'arrow-right' }, { label: 'See the sample walkthrough', href: ctx.nav.href('test', { sys: sys.id, view: 'running', at: 'test.running', preview: '1', freeze: '1', demo: '1', tourId: 'T53' }), variant: 'secondary' }] });
    }
    var j = job(ctx, 'test.run');
    if (j.status === 'running') {
      var done = T.scenarios(sys, c).filter(function (x) { return T.liveStatus(sys, x) === 'passed-live'; }).length;
      var doneCases = done * caseTypeCount();
      var pct = total ? Math.round(done / total * 100) : 0;
      var cur = j.steps[j.stepIndex] || {};
      return h`<div class="p-test-stack">
        ${testLoaderSection(ctx, j, {
          title: 'Testing in the sandbox',
          subtitle: done + ' of ' + total + ' scenarios verified (' + doneCases + ' of ' + totalCases + ' test cases) · ' + (cur.label || 'Running tests'),
          pct: pct,
          jobKey: 'test.run',
          agent: 'testing',
          agentTitle: 'Testing & Verification Agent',
          agentDesc: 'Running ' + total + ' test scenarios (' + totalCases + ' cases) on ' + T.leads(sys, c) + ' ' + c.datasetLabel + ' in the sandbox',
          cancelAction: 'cancel-job'
        })}
        <section class="p-test-card" aria-labelledby="p-test-sc-h"><header class="p-test-card__head"><h2 id="p-test-sc-h">Scenarios from approved plan</h2><span class="u-subtle">In lead-journey order · ${total} scenarios · ${totalCases} test cases</span></header>${scenarioRows(ctx, 'live')}</section>
      </div>`;
    }
    var last = T.lastRun(sys);
    if (!last) {
      var stopped = j.status === 'cancelled' || j.status === 'failed';
      return h`<div class="p-test-stack">
        ${j.status === 'failed' ? ui().banner({ tone: 'danger', title: 'Testing stopped', body: (j.error || 'The run stopped before it finished.') + ' Nothing was recorded.' }) : ''}
        ${j.status === 'cancelled' ? ui().banner({ tone: 'neutral', title: 'Testing was cancelled', body: 'Nothing from that run was recorded. Start again when you are ready.' }) : ''}
        <section class="p-test-progress p-test-progress--idle" data-tour="scenario-progress">
          <div class="p-test-progress__top"><div class="p-test-progress__tags">${versionTag(ctx)}${datasetTag(ctx)}</div></div>
          <div class="p-test-start">
            <span class="p-test-start__icon" aria-hidden="true">${icon('flask', { size: 24 })}</span>
            <div class="p-test-start__text"><h2>Ready to test ${T.versionLabel(sys).split(' · ')[0]}</h2><p>AIAE runs all ${total} test scenarios (${totalCases} test cases: ${caseTypeLabels()}) from the approved plan on ${T.leads(sys, c)} ${c.datasetLabel} in the isolated test workload. Each scenario includes ${caseTypeCount()} test cases with verified sandbox evidence.</p></div>
            ${ui().button({ label: stopped ? 'Run the tests again' : 'Start testing', variant: 'primary', size: 'lg', icon: 'play', action: 'test-start' })}
          </div>
        </section>
        <section class="p-test-card"><header class="p-test-card__head"><h2>Scenarios to run</h2><span class="u-subtle">${total} scenarios · ${totalCases} test cases · ${(c.groups || []).length} requirements</span></header>${scenarioRows(ctx, 'idle')}</section>
      </div>`;
    }
    var lastCases = last.totalCases || (last.total * caseTypeCount());
    var passedCases = last.passedCases || (last.passed * caseTypeCount() - (last.failed.length ? 1 : 0));
    return h`<div class="p-test-stack">
      ${ui().banner({ tone: last.failed.length ? 'warning' : 'success', title: 'Testing finished: ' + last.passed + ' of ' + last.total + ' passed (' + passedCases + ' of ' + lastCases + ' test cases)', body: 'Run ' + last.n + ' · ' + U.fmtDateTime(last.at, sys.market) + ' · ' + last.leads + ' ' + c.datasetLabel + ' · all test scenarios and test cases from the approved plan executed.', actions: [{ label: 'See results', variant: 'primary', href: href(ctx, 'results'), iconRight: 'arrow-right' }] })}
      <section class="p-test-progress p-test-progress--done" data-tour="scenario-progress">
        <div class="p-test-progress__top"><div class="p-test-progress__tags">${versionTag(ctx)}${datasetTag(ctx)}</div>${ui().button({ label: 'Re-run tests', variant: 'secondary', size: 'sm', icon: 'refresh', action: 'test-rerun' })}</div>
        <div class="p-test-progress__body"><div class="p-test-progress__pct u-tabular">100<small>%</small></div><div class="p-test-progress__text"><span class="p-test-progress__count">${last.total} of ${last.total} scenarios run · ${lastCases} test cases verified</span><span class="p-test-progress__eta">${last.passed} scenarios passed · ${passedCases} test cases passed · ${last.failed.length} failed</span></div></div>
        ${ui().progressBar(100, { size: 8, label: 'Testing progress' })}
      </section>
      <section class="p-test-card"><header class="p-test-card__head"><h2>Scenarios from approved plan</h2><span class="u-subtle">${last.total} scenarios · ${lastCases} test cases · latest run</span></header>${scenarioRows(ctx, 'final')}</section>
    </div>`;
  }

  /* One testing workspace: requirement-linked scenarios, cases and results stay together. */
  function workspaceStatusLabel(status) {
    if (status === 'in-progress') return 'In progress';
    if (status === 'done') return 'Done';
    return 'Not started';
  }
  function workspaceCase(ctx, scenario, testCase) {
    var result = T.caseResult(ctx.sys, scenario, testCase);
    var isDone = result.status === 'done';
    var isFailed = result.outcome === 'failed';
    var resolution = result.resolution;
    return h`<details class="p-testing-case" data-test-case="${testCase.id}" data-case-type="${testCase.caseType}"${isFailed || resolution ? raw(' open') : ''}>
      <summary class="p-testing-case__summary">
        <span class="p-testing-case__type" data-type="${testCase.caseType}">${testCase.caseLabel}</span>
        <code class="p-testing-case__id">${testCase.testId}</code>
        <strong class="p-testing-case__title">${testCase.title}</strong>
        ${isDone ? h`<span class="p-testing-case__outcome" data-outcome="${result.outcome}" data-case-outcome>${result.outcome === 'passed' ? 'Passed' : 'Failed'}</span>` : h`<span class="p-testing-case__state">${workspaceStatusLabel(result.status)}</span>`}
        ${icon('chevron-down', { size: 16 })}
      </summary>
      <div class="p-testing-case__body">
        <section class="p-testing-case__section">
          <h4>Steps to follow</h4>
          <ol data-case-steps>${(testCase.steps || []).map(function (step) { return h`<li>${step}</li>`; })}</ol>
        </section>
        <section class="p-testing-case__section">
          <h4>Expected result</h4>
          <p data-case-expected>${testCase.expected}</p>
        </section>
        ${isDone ? h`<section class="p-testing-case__section p-testing-case__section--actual" data-outcome="${result.outcome}">
          <h4>Actual result</h4>
          <p data-case-actual>${result.actual}</p>
        </section>` : ''}
        ${resolution ? h`<div class="p-testing-case__resolution">${icon('check-circle', { size: 18 })}<div><strong>Resolved and re-tested</strong><p>${resolution.note}</p></div></div>` : ''}
        ${isFailed && !resolution ? h`<div class="p-testing-case__failure">
          <div><strong>This case needs a fix</strong><p>The result did not match the approved requirement. Apply the proposed fix and run this case again.</p></div>
          ${ui().button({ label: 'Apply fix and re-test', variant: 'primary', size: 'sm', icon: 'refresh', action: 'test-issue-approve' })}
        </div>` : ''}
      </div>
    </details>`;
  }
  function workspaceScenario(ctx, scenario, index) {
    var status = T.scenarioStatus(ctx.sys, scenario);
    var cases = scenario.cases || T.casesForScenario(scenario);
    var hasFailed = cases.some(function (testCase) { return T.caseResult(ctx.sys, scenario, testCase).outcome === 'failed'; });
    return h`<details class="p-testing-scenario" data-test-scenario="${scenario.id}" data-requirement="${scenario.req}" data-status="${status}"${index === 0 || status === 'in-progress' || hasFailed ? raw(' open') : ''}>
      <summary class="p-testing-scenario__summary">
        <span class="p-testing-scenario__number">${index + 1}</span>
        <div class="p-testing-scenario__name"><span><strong>${scenario.id}</strong> · ${scenario.planTitle || scenario.title}</span><small>${scenario.req} · ${caseTypeCount()} cases</small></div>
        <span class="p-testing-scenario__status" data-scenario-status data-status="${status}">${workspaceStatusLabel(status)}</span>
        ${icon('chevron-down', { size: 18 })}
      </summary>
      <div class="p-testing-scenario__cases">${cases.map(function (testCase) { return workspaceCase(ctx, scenario, testCase); })}</div>
    </details>`;
  }
  function testingDecisionFooter(ctx, options) {
    var sys = ctx.sys, s = st(ctx), done = options.done, total = options.total, failedCases = options.failedCases;
    var ver = (sys.revision && sys.revision.working) || 1;
    var evReady = evidenceReady(s);
    var gate = sys.gates && sys.gates.uatRelease;
    var approved = gate && gate.status === 'approved';
    var apprName = (gate && (gate.approvedBy || AIAE.model.stageApprovers(sys, 'test').uatBiz)) ? person(gate.approvedBy || AIAE.model.stageApprovers(sys, 'test').uatBiz) : 'Business Owner';

    var title, subtitle, actionsHtml;

    if (approved) {
      title = 'Testing approved · Version v' + ver;
      subtitle = 'Approved by ' + apprName + '. Evidence report generated and released to User Testing.';
      actionsHtml = h`<a class="c-btn c-btn--primary c-btn--lg" href="${href(ctx, 'evidence')}"><span>View Evidence Report</span>${icon('arrow-right', { size: 14 })}</a>`;
    } else if (failedCases > 0) {
      title = 'Testing complete with ' + failedCases + ' failed ' + (failedCases === 1 ? 'case' : 'cases') + ' · Needs attention';
      subtitle = 'Review failed test cases or request changes before the final system tests.';
      actionsHtml = h`<button type="button" class="c-btn c-btn--secondary" data-action="test-request-changes">${icon('chat', { size: 14 })}<span>Request changes</span></button>
        <button type="button" class="c-btn c-btn--approve c-btn--lg" disabled aria-disabled="true" title="Resolve failed cases before the final system tests">${icon('check', { size: 16 })}<span>Run the final system tests</span></button>`;
    } else if (!T.finalDone(sys)) {
      title = 'Task tests passed · ' + done + ' of ' + total + ' scenarios';
      subtitle = 'All ' + total + ' scenarios and ' + (total * caseTypeCount()) + ' test cases passed in sandbox. Next: test the whole system together.';
      actionsHtml = h`<button type="button" class="c-btn c-btn--secondary" data-action="test-request-changes">${icon('chat', { size: 14 })}<span>Request changes</span></button>
        <a class="c-btn c-btn--approve c-btn--lg" href="${href(ctx, 'final')}">${icon('flask', { size: 16 })}<span>Run the final system tests</span></a>`;
    } else if (evReady) {
      title = 'Test results verified · Evidence report ready';
      subtitle = 'Evidence report has been generated for Version v' + ver + '. Review and sign off before releasing to User Testing.';
      actionsHtml = h`<button type="button" class="c-btn c-btn--secondary" data-action="test-request-changes">${icon('chat', { size: 14 })}<span>Request changes</span></button>
        <a class="c-btn c-btn--approve c-btn--lg" href="${href(ctx, 'evidence')}">${icon('file-text', { size: 16 })}<span>Review Evidence Report</span></a>`;
    } else {
      title = 'Final system tests passed · Evidence report pending';
      subtitle = 'Create the evidence report for Version v' + ver + ' and review it before releasing to User Testing.';
      actionsHtml = h`<button type="button" class="c-btn c-btn--secondary" data-action="test-request-changes">${icon('chat', { size: 14 })}<span>Request changes</span></button>
        <a class="c-btn c-btn--approve c-btn--lg" href="${href(ctx, 'evidence')}">${icon('file-text', { size: 16 })}<span>Create the Evidence Report</span></a>`;
    }

    return h`<footer class="u-pkg-footer p-testing-footer" data-tour="testing-approval-footer">
      <div>
        <strong>${title}</strong>
        <span>${subtitle}</span>
      </div>
      <div class="u-pkg-actions">
        ${actionsHtml}
      </div>
    </footer>`;
  }
  function savedTestHead(ctx, view) {
    var copy = view === 'final' ? ['Final system testing', 'The whole candidate, checked together'] : ['Development validation', 'Test execution results'];
    return h`<header class="t19-head p-test-reference-cover" data-tour="test-page-intro"><div class="t19-head__copy"><span class="t19-eyebrow">AIAE Test · ${copy[0]}</span><h2>${copy[1]}</h2><p>${T.versionLabel(ctx.sys)} · Development validation only · Not SIT, QA or UAT</p></div></header>`;
  }
  function renderTestingWorkspace(ctx) {
    var sim = simState(ctx, { emptyTitle: 'No scenarios to run yet', emptyBody: 'Test scenarios come from the approved build plan.', emptyActions: [{ label: 'Open the build plan', href: ctx.nav.href('plan', { sys: ctx.sys.id, view: 'tests' }), variant: 'secondary' }] });
    if (sim) return sim;
    var sys = ctx.sys, c = C(ctx), scenarios = T.scenarios(sys, c), j = job(ctx, 'test.run');
    if (sys.gates.code.status !== 'approved') {
      return ui().emptyState({ illustration: 'locked', boxed: true, title: 'Build the system before testing', body: 'Independent testing needs a reviewed Build candidate and real execution results. This prototype connects no test runner, so nothing here has run. The sample walkthrough shows what the stage looks like.', actions: [{ label: 'Go to Build', href: ctx.nav.stageHref(sys, 'build'), variant: 'primary', iconRight: 'arrow-right' }, { label: 'See the sample walkthrough', href: ctx.nav.href('test', { sys: sys.id, view: 'running', at: 'test.running', preview: '1', freeze: '1', demo: '1', tourId: 'T53' }), variant: 'secondary' }] });
    }
    var statuses = scenarios.map(function (scenario) { return T.scenarioStatus(sys, scenario); });
    var done = statuses.filter(function (status) { return status === 'done'; }).length;
    var active = statuses.filter(function (status) { return status === 'in-progress'; }).length;
    var pct = scenarios.length ? Math.round((done + (active ? .5 : 0)) / scenarios.length * 100) : 0;
    var last = T.lastRun(sys);
    var failedCases = 0;
    scenarios.forEach(function (scenario) {
      (scenario.cases || []).forEach(function (testCase) {
        if (T.caseResult(sys, scenario, testCase).outcome === 'failed') failedCases++;
      });
    });
    var action = '';
    if (j.status !== 'running') action = ui().button({ label: last ? 'Re-run tests' : 'Start testing', variant: 'primary', icon: last ? 'refresh' : 'play', action: last ? 'test-rerun' : 'test-start' });
    var footer = '';
    if (j.status !== 'running' && (last || done === scenarios.length)) {
      footer = testingDecisionFooter(ctx, { done: done, total: scenarios.length, failedCases: failedCases, last: last });
    }
    var topBanner = '';
    if (sys.gates.uatRelease && sys.gates.uatRelease.status === 'approved') {
      topBanner = ui().banner({
        tone: 'success',
        title: 'Test release approved',
        body: 'Approved by ' + person(sys.gates.uatRelease.approvedBy || AIAE.model.stageApprovers(sys, 'test').uatBiz) + ' · Version v' + ((sys.revision && sys.revision.working) || 1) + ' released to User Testing.',
        actions: [
          { label: 'View Evidence report', variant: 'secondary', href: href(ctx, 'evidence') },
          { label: 'Go to User Testing', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('uat', { sys: sys.id, view: 'testing' }) }
        ]
      });
    }
    return h`<div class="p-testing-workspace">
      ${savedTestHead(ctx, 'running')}${topBanner}
      <section class="p-testing-progress" data-tour="scenario-progress" aria-live="polite"${j.status === 'running' ? raw(' aria-busy="true"') : ''}>
        <span class="p-testing-progress__ring" style="--progress:${pct}" aria-hidden="true"></span>
        <div class="p-testing-progress__copy">
          <h2>${j.status === 'running' ? 'Testing is in progress' : (last ? 'Testing complete' : 'Ready to test')}</h2>
          <p>${done} of ${scenarios.length} scenarios done${failedCases ? ' · ' + failedCases + ' failed case needs attention' : ''}</p>
        </div>
        <strong class="p-testing-progress__percent">${pct}%</strong>
        ${action}
      </section>
      <div class="p-testing-list" aria-label="Test scenarios in requirement order">
        ${scenarios.map(function (scenario, index) { return workspaceScenario(ctx, scenario, index); })}
      </div>
      ${footer}
    </div>`;
  }

  /* ================================================================== S32 results */
  function kpis(ctx) {
    var c = C(ctx), last = T.lastRun(ctx.sys);
    var totalCases = last.totalCases || (last.total * caseTypeCount());
    var passedCases = last.passedCases || (last.passed * caseTypeCount() - (last.failed.length ? 1 : 0));
    var tiles = [
      ui().kpiTile({ label: 'Scenarios passed', value: last.passed + '/' + last.total, hint: last.failed.length ? U.plural(last.failed.length, 'scenario') + ' failed' : 'From approved plan' }),
      ui().kpiTile({ label: 'Plan test cases', value: passedCases + '/' + totalCases, hint: caseTypeLabels() }),
      ui().kpiTile({ label: 'Leads tested', value: String(last.leads), hint: 'Sample data only' })
    ];
    (c.kpis || []).slice(0, 1).forEach(function (k) { tiles.push(ui().kpiTile({ label: k.label, value: k.value, hint: k.hint })); });
    return h`<div class="p-test-kpis">${tiles}</div>`;
  }
  function resultsTable(ctx) {
    var c = C(ctx), s = st(ctx);
    var list = T.scenarios(ctx.sys, c);
    var filter = ['passed', 'failed'].indexOf(ctx.params.filter) !== -1 ? ctx.params.filter : 'all';
    var counts = { all: list.length, passed: 0, failed: 0 };
    list.forEach(function (x) { var r = s.results[x.id]; if (r === 'passed') counts.passed++; if (r === 'failed') counts.failed++; });
    var rows = list.filter(function (x) {
      var r = s.results[x.id];
      if (filter === 'passed') return r === 'passed';
      if (filter === 'failed') return r === 'failed';
      return true;
    });
    /* The shared table component reads a row's `group` field as a group heading and then renders only that number
       (1, 1, 1, 2, 2, 2 ...). Group 0 is falsy, so only the first 3 rows looked right. Pass rows without `group`. */
    rows = rows.map(function (x) { var r = Object.assign({}, x); r.groupIndex = r.group; delete r.group; return r; });
    var tabs = ui().tabs({ id: 'p-test-filter', label: 'Filter results', active: filter, items: [
      { key: 'all', label: 'All', count: counts.all, href: href(ctx, 'results', { filter: null }) },
      { key: 'passed', label: 'Passed', count: counts.passed, href: href(ctx, 'results', { filter: 'passed' }) },
      { key: 'failed', label: 'Failed', count: counts.failed, href: href(ctx, 'results', { filter: 'failed' }) }
    ] });
    var table = ui().table({
      caption: 'Results by scenario', captionHidden: true, rowKey: 'id', className: 'p-test-table',
      empty: filter === 'failed' ? 'No failed scenarios in the latest run.' : 'Nothing matches this filter.',
      columns: [
        { key: 'status', label: 'Status', render: function (r) { return scStatusChip(s.results[r.id]); } },
        { key: 'req', label: 'Requirement', render: function (r) {
          return h`<div class="p-test-table__req-cell">${ui().reqChip(r.req)}<span class="p-test-table__flow-tag">${flowLabel(ctx, r.flow)}</span></div>`;
        } },
        { key: 'question', label: 'Scenario', render: function (r) {
          return h`<span class="p-test-table__title"><strong>${r.planTitle || r.title}</strong></span>
            <span class="p-test-table__q">${r.question}</span>
            <span class="p-test-table__id">${r.id} · ${ui().tag({ label: r.type ? (r.type.charAt(0).toUpperCase() + r.type.slice(1) + ' path') : 'Happy path', size: 'sm' })}</span>`;
        } },
        { key: 'cases', label: 'All Tests (Plan cases)', render: function (r) {
          var scStat = s.results[r.id];
          return h`<div class="p-test-table__cases-cell">
            <span class="p-test-casetypes" aria-label="${caseTypeCount()} test cases">
              ${(r.cases || []).map(function (tc) {
                var tcStat = T.caseStatus(r, tc, scStat);
                return h`<span class="p-test-case-chip" data-type="${tc.caseType}" data-status="${tcStat}" title="${tc.testId}: ${tc.caseLabel} (${tc.title}) · ${tcStat}">${tc.caseLabel.charAt(0)}</span>`;
              })}
            </span>
            <span class="p-test-table__cases-sub">${caseSummaryText(r, scStat)}</span>
          </div>`;
        } },
        { key: 'expected', label: 'Expected result', render: function (r) {
          return h`<div class="p-test-res-cell p-test-res-cell--expected">
            <span class="p-test-res-cell__text">${r.expected}</span>
          </div>`;
        } },
        { key: 'observed', label: 'Actual result', render: function (r) {
          var isFailed = s.results[r.id] === 'failed';
          var obs = observedOf(ctx, r, s.results[r.id]);
          return h`<div class="p-test-res-cell p-test-res-cell--actual${isFailed ? ' is-failed' : ' is-passed'}">
            <span class="p-test-res-cell__badge">${isFailed ? icon('x', { size: 12 }) + ' Mismatch' : icon('check', { size: 12 }) + ' Matched'}</span>
            <span class="p-test-res-cell__text">${obs}</span>
          </div>`;
        } },
        { key: 'ev', label: 'Evidence', render: function (r) { return ui().button({ label: 'View', variant: 'tertiary', size: 'sm', icon: 'eye', action: 'test-evidence-drawer', data: { sc: r.id }, ariaLabel: 'View evidence for ' + r.id }); } }
      ],
      rows: rows
    });
    var totalCases = list.length * caseTypeCount();
    var passedCases = (counts.passed * caseTypeCount()) - (counts.failed ? 1 : 0);
    return h`<details class="p-test-card p-test-results-detail" data-tour="results-table" open><summary><span id="p-test-res-h">Test scenarios: Expected vs Actual results</span><span class="u-subtle">${counts.passed} of ${list.length} scenarios passed · ${passedCases} of ${totalCases} test cases verified</span>${icon('chevron-down', { size: 14 })}</summary><div class="p-test-results-detail__body">${tabs}${table}</div></details>`;
  }
  function issuesPanel(ctx) {
    var s = st(ctx), c = C(ctx);
    if (!s.issue) return '';
    var iss = c.issue || {};
    var i = s.issue;
    var isResolved = i.status === 'resolved';
    var isAccepted = i.status === 'accepted';
    var isFixing = i.status === 'fixing' && running(ctx, 'test.fix');
    var isOpen = issueOpen(s);

    var stat = isResolved
      ? ui().statusChip('resolved')
      : isAccepted
      ? ui().statusChip({ label: 'Accepted', tone: 'neutral' })
      : isFixing
      ? ui().statusChip({ label: 'Re-testing…', tone: 'ai', spin: true })
      : ui().statusChip({ label: 'Needs your decision', tone: 'warning' });

    var lastReq = i.requests && i.requests.length ? i.requests[i.requests.length - 1] : null;
    var fixVersion = i.fixVersion || 1;
    var fixDesc = (i && i.fixDescription) || iss.fix;

    var scList = T.scenarios(ctx.sys, c);
    var scObj = scList.filter(function (x) { return x.id === iss.scenario; })[0];
    var scTitle = scObj ? (scObj.planTitle || scObj.title) : 'First message consent check';

    return h`<section class="p-test-card p-test-issues" id="test-issue-review" aria-labelledby="p-test-iss-h">
      <header class="p-test-card__head p-test-issue-header">
        <div class="p-test-issue-header__main">
          <div class="p-test-issue-header__badge" data-status="${i.status}" aria-hidden="true">
            ${icon(isResolved ? 'check-circle' : isAccepted ? 'flag' : 'alert-triangle', { size: 20 })}
          </div>
          <div class="p-test-issue-header__titles">
            <div class="p-test-issue-header__topline">
              <span class="p-test-issue-header__tag">${i.id}</span>
              <h2 id="p-test-iss-h" class="p-test-issue-header__title">${iss.title}</h2>
            </div>
            <p class="p-test-issue-header__sub">
              ${isResolved
                ? 'Fixed and verified across all test scenarios. Added to the audit trail for Version ' + T.versionLabel(ctx.sys) + '.'
                : isAccepted
                ? 'Accepted without code changes. Reason logged for the evidence report.'
                : 'AIAE detected 1 behavioral mismatch during automated test execution. Review the diagnosis and proposed patch.'}
            </p>
          </div>
        </div>
        <div class="p-test-issue-header__chips">
          ${ui().statusChip({ label: iss.severity + ' severity', tone: iss.severity === 'High' ? 'danger' : 'warning' })}
          ${ui().tag({ label: U.plural(iss.leads, 'lead') + ' affected', icon: 'database', size: 'sm' })}
          ${ui().reqChip(iss.req, { title: (c.reqTitles || {})[iss.req] })}
          ${stat}
        </div>
      </header>

      <div class="p-test-issue-facts">
        <div class="p-test-issue-fact">
          <span class="p-test-issue-fact__label">Failed Scenario</span>
          <span class="p-test-issue-fact__val"><strong>${iss.scenario}</strong> · ${scTitle}</span>
        </div>
        <div class="p-test-issue-fact">
          <span class="p-test-issue-fact__label">Data Origin</span>
          <span class="p-test-issue-fact__val">${iss.source}</span>
        </div>
        <div class="p-test-issue-fact">
          <span class="p-test-issue-fact__label">Safety Perimeter</span>
          <span class="p-test-issue-fact__val p-test-issue-fact__val--safe">
            ${icon('shield-check', { size: 14 })} 0 messages sent without consent (No breach)
          </span>
        </div>
      </div>

      <div class="p-test-diag-grid">
        <div class="p-test-diag-card p-test-diag-card--symptom">
          <div class="p-test-diag-card__head">
            <span class="p-test-diag-card__icon p-test-diag-card__icon--warn" aria-hidden="true">${icon('alert-circle', { size: 16 })}</span>
            <h3 class="p-test-diag-card__title">What happened</h3>
            <span class="p-test-diag-card__pill">Observed symptom</span>
          </div>
          <div class="p-test-diag-card__body">
            <p>${iss.happened}</p>
          </div>
        </div>

        <div class="p-test-diag-card p-test-diag-card--cause">
          <div class="p-test-diag-card__head">
            <span class="p-test-diag-card__icon p-test-diag-card__icon--ai" aria-hidden="true">${icon('sparkles', { size: 16 })}</span>
            <h3 class="p-test-diag-card__title">Why it happened</h3>
            ${ui().tag({ kind: 'ai', label: 'Root cause found by AIAE' })}
          </div>
          <div class="p-test-diag-card__body">
            <p>${iss.why}</p>
          </div>
        </div>
      </div>

      <div class="p-test-fix-card">
        <div class="p-test-fix-card__head">
          <div class="p-test-fix-card__title-group">
            <span class="p-test-fix-card__icon" aria-hidden="true">${icon('code', { size: 16 })}</span>
            <h3 class="p-test-fix-card__title">Proposed fix${fixVersion > 1 ? ' · Option ' + fixVersion : ''}</h3>
            ${ui().tag({ kind: 'ai', label: 'AIAE patch' })}
          </div>
          ${isOpen ? h`<div class="p-test-fix-card__tools">
            ${ui().button({ label: 'Ask for a different fix', variant: 'secondary', size: 'sm', icon: 'chat', action: 'test-issue-different' })}
          </div>` : ''}
        </div>

        <p class="p-test-fix-card__desc">${fixDesc}</p>

        ${lastReq ? h`<div class="p-test-fix-note">
          <span class="p-test-fix-note__icon" aria-hidden="true">${icon('chat', { size: 14 })}</span>
          <span class="p-test-fix-note__text"><strong>You requested:</strong> “${lastReq.text}”. AIAE revised the fix logic to match your criteria while preserving all security guardrails.</span>
        </div>` : ''}

        ${renderDiffViewer(iss, i)}
      </div>

      <div class="p-test-safety-grid">
        <div class="p-test-safety-box">
          <div class="p-test-safety-box__head">
            <span class="p-test-safety-box__icon p-test-safety-box__icon--ok" aria-hidden="true">${icon('shield-check', { size: 16 })}</span>
            <h4 class="p-test-safety-box__title">Checks kept in place</h4>
          </div>
          <ul class="p-test-safety-list">
            ${(iss.safety || []).map(function (x) {
              return h`<li class="p-test-safety-list__item">
                <span class="p-test-safety-list__bullet" aria-hidden="true">${icon('check-circle', { size: 14 })}</span>
                <span class="p-test-safety-list__text">${x}</span>
              </li>`;
            })}
          </ul>
        </div>

        <div class="p-test-safety-box">
          <div class="p-test-safety-box__head">
            <span class="p-test-safety-box__icon p-test-safety-box__icon--plan" aria-hidden="true">${icon('refresh', { size: 16 })}</span>
            <h4 class="p-test-safety-box__title">Re-test verification</h4>
          </div>
          <ol class="p-test-retest-list">
            ${(iss.retest || []).map(function (x, idx) {
              return h`<li class="p-test-retest-list__item">
                <span class="p-test-retest-list__step">${idx + 1}</span>
                <span class="p-test-retest-list__text">${x}</span>
              </li>`;
            })}
          </ol>
        </div>
      </div>

      ${decisionBar(ctx)}
    </section>`;
  }
  function renderResults(ctx) {
    var sim = simState(ctx, { emptyTitle: 'No results yet', emptyBody: 'Results appear here when the first test run finishes.', emptyActions: [{ label: 'Go to testing', href: href(ctx, 'running'), variant: 'primary' }] });
    if (sim) return sim;
    var s = st(ctx), last = T.lastRun(ctx.sys);
    if (!last) {
      return ui().emptyState({ illustration: 'search', boxed: true, tour: 'verdict', title: 'No results yet', body: running(ctx, 'test.run') ? 'Testing is running. Results appear here when it finishes.' : 'Run the tests to see results for ' + T.versionLabel(ctx.sys) + '.', actions: [{ label: running(ctx, 'test.run') ? 'Watch testing' : 'Go to testing', href: href(ctx, 'running'), variant: 'primary' }] });
    }
    var totalCases = last.totalCases || (last.total * caseTypeCount());
    var passedCases = last.passedCases || (last.passed * caseTypeCount() - (last.failed.length ? 1 : 0));
    var verdict;
    if (issueOpen(s)) {
      var fixing = running(ctx, 'test.fix');
      verdict = ui().banner({ tone: 'warning', tour: 'verdict', title: '1 scenario needs your decision', body: last.passed + ' of ' + last.total + ' scenarios passed (' + passedCases + ' of ' + totalCases + ' test cases from the approved plan verified). ' + (fixing ? 'AIAE is applying the approved fix and re-testing.' : 'Review ' + s.issue.id + ' below before the evidence report is created.'), actions: [{ label: 'Review failed scenario', variant: 'primary', href: href(ctx, 'results') + '#test-issue-review', iconRight: 'arrow-down' }] });
    } else {
      var accepted = s.issue && s.issue.status === 'accepted';
      var title = last.failed.length ? (last.passed + ' of ' + last.total + ' passed · failed scenario accepted') : 'All ' + last.total + ' scenarios passed (' + totalCases + ' test cases)';
      var act = running(ctx, 'test.evidence') ? { label: 'Writing the evidence report…', variant: 'primary', loading: true } : (evidenceReady(s) ? { label: 'Open the evidence report', variant: 'primary', href: href(ctx, 'evidence'), iconRight: 'arrow-right' } : { label: 'Create evidence report', variant: 'primary', icon: 'file-text', action: 'test-create-evidence' });
      verdict = ui().banner({ tone: accepted ? 'info' : 'success', tour: 'verdict', title: title, body: (s.issue && s.issue.status === 'resolved' ? s.issue.id + ' was fixed and re-tested. ' : '') + 'All ' + last.total + ' scenarios and ' + totalCases + ' test cases from the approved plan verified in the sandbox. No opt-in, quiet-hour or follow-up limit breaches. Next: the evidence report for approvers.', actions: [act] });
    }
    var fixRunning = running(ctx, 'test.fix');
    var fixJob = fixRunning ? job(ctx, 'test.fix') : null;
    var fixLoader = fixRunning ? testLoaderSection(ctx, fixJob, {
      title: 'Applying the fix and re-testing',
      subtitle: 'Testing agent is applying the fix to consent logic and re-running all test scenarios',
      pct: fixJob.progress,
      jobKey: 'test.fix',
      agent: 'testing',
      agentTitle: 'Automated Fix & Re-test Agent',
      agentDesc: 'Patching code, validating targeted cases on affected leads, and re-executing all test scenarios'
    }) : '';
    return h`<div class="p-test-stack">${fixLoader}${verdict}${issuesPanel(ctx)}${kpis(ctx)}${resultsTable(ctx)}</div>`;
  }

  /* ================================================================== S33 issue */
  function timelineList(items) {
    return h`<ol class="p-test-tl">${items.map(function (it) {
      var mark = it.status === 'running' ? ui().spinner({ ai: true }) : it.status === 'done' ? icon('check-circle', { size: 18 }) : it.status === 'warning' ? icon('flag', { size: 18 }) : it.status === 'current' ? icon('user-check', { size: 18 }) : '';
      return h`<li class="p-test-tl__item" data-status="${it.status}"><span class="p-test-tl__mark" aria-hidden="true">${mark}</span><span class="p-test-tl__body"><span class="p-test-tl__title">${it.label}</span>${it.time ? h`<span class="p-test-tl__time">${it.time}</span>` : ''}${it.detail ? h`<span class="p-test-tl__detail">${it.detail}</span>` : ''}</span></li>`;
    })}</ol>`;
  }
  function issueTimeline(ctx) {
    var s = st(ctx), i = s.issue, m = ctx.sys.market;
    var fixing = running(ctx, 'test.fix');
    var t = function (ts) { return ts ? U.fmtDateTime(ts, m) : ''; };
    var items = [
      { label: 'Detected', status: 'done', detail: 'By AIAE · run ' + ((s.runs[0] || {}).n || 1) + ' · ' + (C(ctx).issue || {}).scenario, time: t(i.detectedAt) },
      { label: 'Fix proposed', status: 'done', detail: 'By AIAE · fix option ' + (i.fixVersion || 1) + (i.requests && i.requests.length ? ' · after your request' : ''), time: t(i.proposedAt) }
    ];
    if (i.status === 'accepted') {
      items.push({ label: 'Accepted by you', status: 'warning', detail: 'Reason: ' + i.acceptReason, time: t(i.acceptedAt), person: ctx.user && ctx.user.id });
    } else {
      items.push({ label: 'Approved by you', status: i.approvedAt ? 'done' : 'current', detail: i.approvedAt ? (ctx.user ? ctx.user.name : '') : 'Waiting for your decision', time: t(i.approvedAt) });
      items.push({ label: 'Re-tested', status: fixing ? 'running' : (i.retestedAt ? 'done' : 'waiting'), detail: fixing ? (job(ctx, 'test.fix').steps[job(ctx, 'test.fix').stepIndex] || {}).label : (i.retestedAt ? 'All ' + T.total(ctx.sys, C(ctx)) + ' scenarios passed' : 'Targeted cases, then every scenario'), time: t(i.retestedAt) });
      items.push({ label: 'Resolved', status: i.resolvedAt ? 'done' : 'waiting', detail: i.resolvedAt ? 'Added to the evidence report' : '', time: t(i.resolvedAt) });
    }
    return h`<aside class="p-test-rail" aria-label="Issue timeline"><div class="p-test-card"><header class="p-test-card__head"><h2>Timeline</h2></header>${timelineList(items)}</div>
      <div class="p-test-card p-test-rail__facts">${ui().dl([{ label: 'Version', value: T.versionLabel(ctx.sys) }, { label: 'Found in', value: 'Sandbox · ' + T.leads(ctx.sys, C(ctx)) + ' sample leads' }, { label: 'Affected leads', value: String((C(ctx).issue || {}).leads) }], { stacked: true })}</div></aside>`;
  }
  function renderDiffViewer(iss, currentIssue) {
    var diff = (currentIssue && currentIssue.diff) || iss.diff || [];
    var adds = 0, dels = 0;
    diff.forEach(function (l) {
      if (l[0] === '+') adds++;
      else if (l[0] === '-') dels++;
    });

    var oldNo = 12, newNo = 10;
    var rows = diff.map(function (l) {
      var op = l[0], text = l[1];
      var oNum = '', nNum = '', type = 'ctx';
      if (op === '+') {
        type = 'add';
        nNum = newNo++;
      } else if (op === '-') {
        type = 'del';
        oNum = oldNo++;
      } else {
        type = 'ctx';
        oNum = oldNo++;
        nNum = newNo++;
      }
      var highlighted = (AIAE.widgets && AIAE.widgets.diff && AIAE.widgets.diff.highlight)
        ? AIAE.widgets.diff.highlight(text, 'python')
        : U.esc(text);
      return { op: op, type: type, oNum: oNum, nNum: nNum, html: highlighted };
    });

    var file = iss.file || 'src/consent/consent_check.py';
    return h`<div class="p-test-codeview">
      <div class="p-test-codeview__head">
        <div class="p-test-codeview__file">
          <span class="p-test-codeview__fileicon" aria-hidden="true">${icon('code', { size: 14 })}</span>
          <code class="p-test-codeview__filepath">${file}</code>
          <span class="p-test-codeview__lang">Python</span>
        </div>
        <div class="p-test-codeview__stats">
          <span class="p-test-codeview__add">+${adds}</span>
          <span class="p-test-codeview__del">−${dels}</span>
          <span class="p-test-codeview__statlabel">${U.plural(adds + dels, 'line')} changed</span>
        </div>
      </div>
      <div class="p-test-codeview__body">
        <table class="p-test-codeview__table" aria-label="Code diff for ${file}">
          <colgroup>
            <col class="p-test-codeview__col-num">
            <col class="p-test-codeview__col-num">
            <col class="p-test-codeview__col-op">
            <col class="p-test-codeview__col-code">
          </colgroup>
          <tbody>
            ${rows.map(function (r) {
              return h`<tr class="p-test-codeview__row" data-type="${r.type}">
                <td class="p-test-codeview__cell p-test-codeview__cell--num">${r.oNum}</td>
                <td class="p-test-codeview__cell p-test-codeview__cell--num">${r.nNum}</td>
                <td class="p-test-codeview__cell p-test-codeview__cell--op" aria-hidden="true">${r.op}</td>
                <td class="p-test-codeview__cell p-test-codeview__cell--code"><pre class="p-test-codeview__pre">${U.raw(r.html)}</pre></td>
              </tr>`;
            })}
          </tbody>
        </table>
      </div>
    </div>`;
  }
  function diffBlock(iss, currentIssue) {
    return renderDiffViewer(iss, currentIssue);
  }
  function decisionBar(ctx) {
    var s = st(ctx), i = s.issue;
    var fixing = running(ctx, 'test.fix');
    var summary, acts = [];
    if (i.status === 'resolved') {
      summary = h`<span class="c-gatebar__tile p-test-tile--ok" aria-hidden="true">${icon('check-circle')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Resolved: all ${T.total(ctx.sys, C(ctx))} scenarios passed</span><span class="c-gatebar__sub">Fix approved by ${ctx.user ? ctx.user.name : 'you'} · re-tested ${U.fmtDateTime(i.retestedAt, ctx.sys.market)}</span></div>`;
      if (evidenceReady(s)) {
        acts.push(ui().button({ label: 'Open evidence report', variant: 'primary', href: href(ctx, 'evidence'), iconRight: 'arrow-right' }));
      } else {
        acts.push(ui().button({ label: 'Create evidence report', variant: 'primary', icon: 'file-text', action: 'test-create-evidence' }));
      }
    } else if (i.status === 'accepted') {
      summary = h`<span class="c-gatebar__tile" aria-hidden="true">${icon('flag')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Accepted without a fix</span><span class="c-gatebar__sub">Your reason is logged and shown in the evidence report.</span></div>`;
      if (evidenceReady(s)) {
        acts.push(ui().button({ label: 'Open evidence report', variant: 'primary', href: href(ctx, 'evidence'), iconRight: 'arrow-right' }));
      } else {
        acts.push(ui().button({ label: 'Create evidence report', variant: 'primary', icon: 'file-text', action: 'test-create-evidence' }));
      }
    } else if (fixing) {
      var j = job(ctx, 'test.fix');
      summary = h`<span class="c-gatebar__tile p-test-tile--ai" aria-hidden="true">${ui().spinner({ ai: true })}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Re-testing after your approval · ${j.progress}%</span><span class="c-gatebar__sub">${(j.steps[j.stepIndex] || {}).label}</span></div>`;
      acts.push(ui().button({ label: 'Approve fix and re-test', variant: 'primary', icon: 'check', disabled: true, disabledReason: 'The re-test is running.' }));
    } else {
      summary = h`<span class="c-gatebar__tile" aria-hidden="true">${icon('user-check')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Your decision</span><span class="c-gatebar__sub">Approving applies the fix and re-runs every scenario. Nothing changes until you decide.</span></div>`;
      acts.push(ui().button({ label: 'Accept and continue', variant: 'tertiary', action: 'test-issue-accept' }));
      acts.push(ui().button({ label: 'Ask for a different fix', variant: 'secondary', icon: 'chat', action: 'test-issue-different' }));
      acts.push(ui().button({ label: 'Approve fix and re-test', variant: 'primary', icon: 'check', action: 'test-issue-approve' }));
    }
    return h`<div class="c-gatebar p-test-decision" data-tour="issue-decision" role="region" aria-label="Decision: ${i.id}"><div class="c-gatebar__summary">${summary}</div><div class="c-gatebar__actions">${acts}</div></div>`;
  }
  function renderIssue(ctx) {
    var sim = simState(ctx, { illus: 'normal', emptyTitle: 'No issues found', emptyBody: 'Every scenario passed, so there is nothing to decide.', emptyActions: [{ label: 'Back to results', href: href(ctx, 'results'), variant: 'primary' }] });
    if (sim) return sim;
    var s = st(ctx), c = C(ctx), iss = c.issue || {};
    if (!s.issue) {
      var last = T.lastRun(ctx.sys);
      return ui().emptyState({ illustration: 'normal', boxed: true, tour: 'issue-decision', title: 'No issues found', body: last ? 'All ' + last.total + ' scenarios passed in the latest run.' : 'Issues appear here if a scenario fails. Nothing has been tested yet.', actions: last ? [{ label: 'Create evidence report', variant: 'primary', action: 'test-create-evidence' }] : [{ label: 'Go to testing', variant: 'primary', href: href(ctx, 'running') }] });
    }
    var i = s.issue;
    var stat = i.status === 'resolved' ? ui().statusChip('resolved') : i.status === 'accepted' ? ui().statusChip({ label: 'Accepted', tone: 'neutral' }) : running(ctx, 'test.fix') ? ui().statusChip({ label: 'Re-testing', tone: 'ai', spin: true }) : ui().statusChip({ label: 'Needs your decision', tone: 'warning' });
    var lastReq = i.requests && i.requests.length ? i.requests[i.requests.length - 1] : null;
    return h`<div class="p-test-issue">
      <div class="p-test-issue__main">
        ${i.status === 'resolved' ? ui().banner({ tone: 'success', title: i.id + ' is resolved', body: 'The fix was applied and all ' + T.total(ctx.sys, c) + ' scenarios passed on the same sample leads. The issue and its re-test appear in the evidence report.' }) : ''}
        <div class="p-test-issue__chips">${ui().tag({ label: i.id, icon: 'flag', size: 'md' })}${ui().statusChip({ label: 'Severity: ' + iss.severity + ' · ' + U.plural(iss.leads, 'lead') + ' affected', tone: 'warning' })}${ui().reqChip(iss.req, { title: (c.reqTitles || {})[iss.req] })}${ui().tag({ label: iss.source, icon: 'database', size: 'md' })}${stat}</div>
        <section class="p-test-card p-test-sec"><h2>What happened</h2><p>${iss.happened}</p></section>
        <section class="p-test-card p-test-sec"><h2>Why it happened</h2><p>${iss.why}</p>${ui().tag({ kind: 'ai', label: 'Root cause found by AIAE' })}</section>
        <section class="p-test-card p-test-sec p-test-sec--ai"><h2>Proposed fix${i.fixVersion > 1 ? h` <span class="u-subtle">· option ${i.fixVersion}</span>` : ''}</h2><p>${i.fixDescription || iss.fix}</p>
          ${lastReq ? h`<p class="p-test-note">${icon('chat', { size: 14 })}<span>You asked: “${lastReq.text}”. AIAE revised the proposal to keep the same safety checks.</span></p>` : ''}
          ${diffBlock(iss, i)}</section>
        <section class="p-test-card p-test-sec"><h2>Impact and safety</h2>${ui().checklist((iss.safety || []).map(function (x) { return { label: x, ok: true }; }), { compact: true })}</section>
        <section class="p-test-card p-test-sec"><h2>Re-test plan</h2><ol class="p-test-plan">${(iss.retest || []).map(function (x) { return h`<li>${x}</li>`; })}</ol></section>
      </div>
      ${issueTimeline(ctx)}
    </div>
    ${decisionBar(ctx)}`;
  }

  /* ================================================================== S34 evidence */
  function reqsOf(ctx) {
    var c = C(ctx), list = T.scenarios(ctx.sys, c), s = st(ctx);
    var seen = {}, out = [];
    list.forEach(function (x) {
      if (!seen[x.req]) { seen[x.req] = { id: x.req, title: (c.reqTitles || {})[x.req] || x.groupLabel, scenarios: [] }; out.push(seen[x.req]); }
      seen[x.req].scenarios.push({ id: x.id, status: s.results[x.id] || 'queued' });
    });
    return out.sort(function (a, b) { return a.id < b.id ? -1 : 1; });
  }
  function missingForEvidence(ctx) {
    var s = st(ctx), last = T.lastRun(ctx.sys);
    return [
      { label: 'Tests have run on ' + T.versionLabel(ctx.sys), ok: !!last, href: href(ctx, 'running') },
      { label: 'Every scenario passed or was accepted', ok: !!last && (!last.failed.length || (s.issue && s.issue.status === 'accepted')), href: href(ctx, 'running') },
      { label: 'No open failed scenarios', ok: !issueOpen(s), href: href(ctx, 'running') }
    ];
  }
  function toc() {
    var items = [['ev-summary', 'Summary'], ['ev-coverage', 'Coverage'], ['ev-evidence', 'Evidence'], ['ev-failures', 'Failed scenarios'], ['ev-signoff', 'Sign-off'], ['ev-environment', 'Environment']];
    return h`<nav class="p-test-toc" data-tour="evidence-toc" aria-label="In this report"><p class="p-test-toc__title">In this report</p><ol>${items.map(function (x, i) { return h`<li><a href="#${x[0]}"><span class="p-test-toc__n">${i + 1}</span>${x[1]}</a></li>`; })}</ol></nav>`;
  }
  function evidenceDoc(ctx) {
    var sys = ctx.sys, c = C(ctx), s = st(ctx), last = T.lastRun(sys), iss = c.issue || {};
    var reqs = reqsOf(ctx);
    var covered = reqs.filter(function (r) { return r.scenarios.every(function (x) { return x.status === 'passed'; }); }).length;
    var totalCases = last.totalCases || (last.total * caseTypeCount());
    var passedCases = last.passedCases || (last.passed * caseTypeCount() - (last.failed.length ? 1 : 0));
    var reasons = [
      last.passed + ' of ' + last.total + ' scenarios (' + passedCases + ' of ' + totalCases + ' test cases) from the approved plan passed on ' + last.leads + ' ' + c.datasetLabel + '.',
      covered + ' of ' + reqs.length + ' requirements are covered by passing test scenarios and cases.',
      s.issue ? (s.issue.status === 'resolved' ? s.issue.id + ' was fixed and re-tested; no failed scenarios remain.' : s.issue.id + ' was accepted without a fix; the reason is logged.') : 'No scenarios failed.'
    ];
    var gate = sys.gates.uatRelease;
    var roles = AIAE.lifecycle.approversFor(sys, 'uatRelease');
    var signoff = roles.map(function (r) {
      var signed = r.signed;
      return h`<li class="p-test-sign">${ui().personChip(r.ids[0], r.role, { ctx: ctx })}<span>${signed ? ui().statusChip({ label: 'Approved · ' + U.fmtDate(signed.at, sys.market), tone: 'success', icon: 'check' }) : (gate.status === 'awaiting' ? ui().statusChip('awaiting') : ui().statusChip('not-started', { label: 'Not signed yet' }))}</span></li>`;
    });
    var runs = s.runs || [];
    var retest = runs.filter(function (r) { return r.kind === 'retest'; })[0];
    return h`<article class="p-test-doc">
      <header class="p-test-doc__head"><p class="p-test-doc__kicker">${T.versionLabel(sys)} · created ${U.fmtDateTime(s.evidence.at, sys.market)}</p><h2 class="p-test-doc__title">Evidence report · Version ${s.evidence.version || 1}</h2><p class="u-muted">${sys.name}</p></header>
      <section id="ev-summary" class="p-test-doc__sec"><h3>Summary</h3>
        <div class="p-test-reco"><span class="p-test-reco__icon" aria-hidden="true">${icon('shield-check', { size: 24 })}</span><div><p class="p-test-reco__title">Recommendation: ready for user testing</p><ul class="p-test-reco__list">${reasons.map(function (r) { return h`<li>${icon('check', { size: 14 })}<span>${r}</span></li>`; })}</ul></div></div>
        <div class="p-test-kpis p-test-kpis--4">
          ${ui().kpiTile({ label: 'Scenarios passed', value: last.passed + '/' + last.total, hint: 'From approved plan' })}
          ${ui().kpiTile({ label: 'Plan test cases', value: passedCases + '/' + totalCases, hint: caseTypeLabels() })}
          ${ui().kpiTile({ label: 'Requirements', value: covered + '/' + reqs.length, hint: 'Covered by passing scenarios' })}
          ${ui().kpiTile({ label: 'Leads tested', value: String(last.leads), hint: 'Sample data only' })}
        </div>
        <p class="p-test-note">${icon('info', { size: 14 })}<span>${c.rules}</span></p>
      </section>
      <section id="ev-coverage" class="p-test-doc__sec"><h3>Coverage</h3><p class="u-muted">Every requirement, the plan test scenarios and cases that prove it and the result.</p>
        ${ui().table({ caption: 'Requirement coverage', captionHidden: true, className: 'p-test-cov', columns: [
          { key: 'id', label: 'Requirement', render: function (r) { return h`${ui().reqChip(r.id)}<span class="p-test-cov__title">${r.title}</span>`; } },
          { key: 'sc', label: 'Plan Scenarios & Test Cases', render: function (r) {
            var totalReqCases = r.scenarios.length * caseTypeCount();
            return h`<div class="p-test-cov__group"><span class="p-test-cov__scs">${r.scenarios.map(function (x) { return h`<span class="p-test-sc" data-status="${x.status}">${x.id}</span>`; })}</span><span class="u-subtle">(${r.scenarios.length} scenarios · ${totalReqCases} cases)</span></div>`;
          } },
          { key: 'res', label: 'Result', render: function (r) { return r.scenarios.every(function (x) { return x.status === 'passed'; }) ? ui().statusChip('passed') : ui().statusChip({ label: 'Accepted risk', tone: 'warning' }); } }
        ], rows: reqs })}
      </section>
      <section id="ev-evidence" class="p-test-doc__sec"><h3>Evidence</h3><p class="u-muted">Plan specifications, ${caseTypeCount()} test cases per scenario and recorded sandbox results.</p>
        ${reqs.map(function (r, i) {
          var list = T.scenarios(sys, c).filter(function (x) { return x.req === r.id; });
          var reqCases = list.length * caseTypeCount();
          return h`<details class="p-test-acc"${i === 0 ? U.raw(' open') : ''}><summary>${ui().reqChip(r.id)}<span class="p-test-acc__title">${r.title}</span><span class="u-subtle">${U.plural(list.length, 'scenario')} · ${reqCases} test cases</span>${icon('chevron-down', { size: 14 })}</summary>
            <ul class="p-test-acc__list">${list.map(function (x) {
              return h`<li>
                <span class="p-test-acc__q">
                  <strong>${x.id}</strong> ${x.planTitle || x.title}
                  ${ui().tag({ label: x.type ? (x.type.charAt(0).toUpperCase() + x.type.slice(1) + ' path') : 'Happy path', size: 'sm' })}
                </span>
                <span class="p-test-acc__sub">${x.question}</span>
                ${x.given ? h`<span class="p-test-acc__spec"><span class="u-subtle">Given:</span> ${x.given} <span class="u-subtle">When:</span> ${x.when} <span class="u-subtle">Then:</span> ${x.then}</span>` : ''}
                <span class="p-test-acc__casetypes">
                  <span class="p-test-casetypes">
                    ${(x.cases || []).map(function (tc) {
                      var tcStat = T.caseStatus(x, tc, s.results[x.id]);
                      return h`<span class="p-test-case-chip" data-type="${tc.caseType}" data-status="${tcStat}">${tc.caseLabel}: ${tcStat}</span>`;
                    })}
                  </span>
                </span>
                <span class="p-test-acc__row"><span class="u-subtle">Expected</span>${x.expected}</span>
                <span class="p-test-acc__row"><span class="u-subtle">Observed</span>${observedOf(ctx, x, s.results[x.id])}</span>
              </li>`;
            })}</ul></details>`;
        })}
      </section>
      <section id="ev-failures" class="p-test-doc__sec"><h3>Failed scenarios</h3>
        ${s.issue ? h`<div class="p-test-evissue"><div class="p-test-evissue__head">${ui().tag({ label: s.issue.id, icon: 'flag' })}<strong>${iss.title}</strong>${s.issue.status === 'resolved' ? ui().statusChip('resolved') : ui().statusChip({ label: 'Accepted', tone: 'warning' })}</div>
          ${ui().dl([{ label: 'Found', value: iss.scenario + ' · ' + U.fmtDateTime(s.issue.detectedAt, sys.market) }, { label: 'Cause', value: iss.why }, s.issue.status === 'resolved' ? { label: 'Fix', value: iss.fix } : { label: 'Reason accepted', value: s.issue.acceptReason }, { label: 'Re-test evidence', value: retest ? retest.passed + ' of ' + retest.total + ' scenarios passed · ' + iss.leads + ' targeted cases passed · ' + U.fmtDateTime(retest.at, sys.market) : 'Not re-tested (accepted)' }])}</div>` : h`<p class="u-muted">No scenarios failed.</p>`}
      </section>
      <section id="ev-signoff" class="p-test-doc__sec"><h3>Sign-off</h3><p class="u-muted">The test release needs approval from every assigned person before user testing starts.</p><ul class="p-test-signs">${signoff}</ul></section>
      <section id="ev-environment" class="p-test-doc__sec"><h3>Environment</h3>
        <details class="p-test-acc"><summary>${icon('server', { size: 16 })}<span class="p-test-acc__title">Sandbox, data and controls</span>${icon('chevron-down', { size: 14 })}</summary><div class="p-test-acc__body">${ui().dl((c.environment || []).concat([{ label: 'Approved controls', value: (c.safety || []).join(' · ') }]))}</div></details>
      <footer class="p-context-package-doc__review u-pkg-footer" data-tour="evidence-approval-footer">
        <div>
          <strong>${sys.gates.uatRelease.status === 'approved' ? 'Evidence report approved · Version v' + ((s.evidence && s.evidence.version) || 1) + ' released to User Testing' : 'Evidence report approval · Version v' + ((s.evidence && s.evidence.version) || 1)}</strong>
          <span>${sys.gates.uatRelease.status === 'approved' ? 'Approved by ' + person(sys.gates.uatRelease.approvedBy || AIAE.model.stageApprovers(sys, 'test').uatBiz) + '. Test application is unlocked for user testing.' : 'Review requirement coverage, test scenarios, and sandbox evidence, then approve to release to User Testing.'}</span>
        </div>
        <div class="u-pkg-actions">
          ${sys.gates.uatRelease.status !== 'approved' ? h`<button type="button" class="c-btn c-btn--secondary" data-action="test-request-changes">${icon('chat', { size: 14 })}<span>Request changes</span></button>` : ''}
          ${sys.gates.uatRelease.status !== 'approved' ? h`<button type="button" class="c-btn c-btn--approve c-btn--lg" data-action="test-approve-evidence">${icon('check', { size: 16 })}<span>Approve &amp; Release to User Testing</span></button>` : h`<a class="c-btn c-btn--primary c-btn--lg" href="${ctx.nav.href('uat', { sys: sys.id, view: 'testing' })}"><span>Go to User Testing</span>${icon('arrow-right', { size: 14 })}</a>`}
        </div>
      </footer>
    </article>`;
  }
  function evidenceRail(ctx) {
    var sys = ctx.sys, s = st(ctx), last = T.lastRun(sys);
    var g = sys.gates.uatRelease;
    var bar = ui().gateBar(ctx, 'uatRelease', {
      inline: true, tour: 'evidence-gate', primaryLabel: 'Send for user testing approval', secondaryLabel: false,
      summary: g.status === 'ready' || g.status === 'not-ready' ? 'Ready for the test release decision' : null,
      readiness: [
        { label: 'All scenarios passed or accepted', ok: !!last && (!last.failed.length || (s.issue && s.issue.status === 'accepted')) },
        { label: 'No unresolved failed scenarios', ok: !issueOpen(s) },
        { label: 'Evidence report created', ok: evidenceReady(s) }
      ],
      approveConfirm: { body: 'You approve the test release as Business Owner. ' + person(AIAE.model.stageApprovers(sys, 'test').uatTech) + ' (Technical UAT approver) is asked to approve next.', startsNext: [person(AIAE.model.stageApprovers(sys, 'test').uatTech) + ' reviews this evidence report and approves.', 'User testing unlocks: AIAE sets up a test app with sample data.'] }
    });
    var approved = g.status === 'approved';
    return h`<aside class="p-test-evrail" aria-label="Approval">
      <div class="p-test-card"><header class="p-test-card__head"><h2>Approval</h2></header>
        <p class="u-muted p-test-evrail__lead">${approved ? 'The test release is approved. User testing is unlocked.' : 'Business Owner and Technical UAT approver approve the test release.'}</p>
        ${bar}
        ${approved ? ui().button({ label: 'Open user testing', variant: 'primary', block: true, href: ctx.nav.href('uat', { sys: sys.id, view: 'testing' }), iconRight: 'arrow-right' }) : ''}
      </div>
      <div class="p-test-card">${ui().button({ label: 'Download summary (.txt)', variant: 'secondary', block: true, icon: 'download', action: 'test-download' })}<p class="u-subtle p-test-evrail__meta">Version ${s.evidence.version || 1} · ${T.leads(sys, C(ctx))} sample leads</p></div>
    </aside>`;
  }
  /* ================================================================== final system testing (flow stage 12) */
  function finalTable(ctx) {
    var rows = T.finalKinds(ctx.sys, C(ctx));
    return ui().table({
      columns: [
        { key: 'label', label: 'Kind of check', strong: true },
        { key: 'detail', label: 'What it covers' },
        { key: 'cases', label: 'Checks passed', numeric: true, render: function (r) { return r.passed + ' of ' + r.total; } },
        { key: 'status', label: 'Result', render: function (r) { return r.passed === r.total ? ui().statusChip('passed') : ui().statusChip('not-started', { label: 'Not run yet' }); } }
      ],
      rows: rows, rowKey: 'id'
    });
  }
  function traceTable(ctx) {
    var rows = T.traceability(ctx.sys, C(ctx));
    return ui().table({
      columns: [
        { key: 'req', label: 'Requirement', render: function (r) { return h`<span class="p-test-trace__req">${ui().reqChip(r.req)}<span>${r.title}</span></span>`; } },
        { key: 'tasks', label: 'Tasks', mono: true, render: function (r) { return r.tasks.join(', ') || '—'; } },
        { key: 'merged', label: 'PR and CI', render: function (r) { return r.merged === null ? '—' : (r.merged ? ui().statusChip('passed') : ui().statusChip('not-started', { label: 'Waiting' })); } },
        { key: 'scenarios', label: 'Scenarios passed', numeric: true, render: function (r) { return r.passed + ' of ' + r.scenarios; } },
        { key: 'defects', label: 'Open defects', numeric: true }
      ],
      rows: rows, rowKey: 'req'
    });
  }
  function renderFinal(ctx) {
    var sim = simState(ctx, { illus: 'documents', emptyTitle: 'No final system tests yet', emptyBody: 'They run after every task has passed its tests.', emptyActions: [{ label: 'Go to task tests', variant: 'primary', href: href(ctx, 'running') }] });
    if (sim) return sim;
    var sys = ctx.sys, s = st(ctx), last = T.lastRun(sys), R = ui();
    if (running(ctx, 'test.final')) {
      var fj = job(ctx, 'test.final');
      return h`<div class="p-test-stack">${testLoaderSection(ctx, fj, {
        title: 'Final system testing', subtitle: 'Testing the whole system together for ' + T.versionLabel(sys),
        pct: fj.progress, jobKey: 'test.final', agent: 'testing', agentTitle: 'Testing & Evidence Agent',
        agentDesc: 'Regression, complete journeys, integrations, accessibility, security and recovery'
      })}</div>`;
    }
    if (!last || issueOpen(s)) {
      return R.emptyState({ illustration: 'locked', boxed: true, title: 'Finish the task tests first', body: 'The final system tests start once every task has passed its own tests and no failed scenario is open.', actions: [{ label: 'Go to task tests', variant: 'primary', href: href(ctx, 'running') }] });
    }
    var done = T.finalDone(sys);
    var banner = done
      ? R.banner({ tone: 'success', title: 'Final system tests passed', body: 'Regression, complete journeys, integrations, accessibility, security and recovery all passed. The evidence report is ready for the decision.', actions: [{ label: 'Open the evidence report', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'evidence') }] })
      : R.banner({ tone: 'ai', title: 'Every task has passed. Test the whole system together.', body: 'AIAE runs the final checks on all merged tasks at once, then reconciles each requirement, task, PR, test result and open defect.', actions: [{ label: 'Run the final system tests', variant: 'primary', icon: 'play', action: 'test-run-final' }] });
    return h`<div class="p-test-stack" data-tour="final-testing">${savedTestHead(ctx, 'final')}
      ${banner}
      ${R.card({ title: 'Final checks', icon: 'flask', body: finalTable(ctx) })}
      ${R.card({ title: 'Requirement traceability', icon: 'list-check', body: h`${traceTable(ctx)}<p class="u-subtle">Each row links a requirement to its tasks, their PR and CI result, its scenarios and any defect still open.</p>` })}
    </div>`;
  }
  function finalSection(ctx) {
    if (!T.finalDone(ctx.sys)) return '';
    var rows = T.finalKinds(ctx.sys, C(ctx));
    return h`<section class="p-evidence-section" data-evidence-section="final-testing">
      <h3>Final system testing</h3>
      <p><strong>${rows.reduce(function (a, r) { return a + r.passed; }, 0)} of ${rows.reduce(function (a, r) { return a + r.total; }, 0)} checks passed</strong> across ${rows.map(function (r) { return r.label.toLowerCase(); }).join(', ')}.</p>
    </section>`;
  }
  function compactEvidenceDoc(ctx) {
    var sys = ctx.sys, c = C(ctx), s = st(ctx), last = T.lastRun(sys), reqs = reqsOf(ctx);
    var totalCases = last.totalCases || (last.total * caseTypeCount());
    var passedCases = last.passedCases || (last.passed * caseTypeCount() - (last.failed.length ? 1 : 0));
    var issue = s.issue;
    return h`<article class="p-evidence-doc" data-tour="evidence-toc">
      <header class="p-evidence-doc__head" data-tour="test-page-intro">
        <div><p>Evidence report</p><h2>${sys.name}</h2></div>
        ${ui().button({ label: 'Download', variant: 'secondary', icon: 'download', action: 'test-download' })}
      </header>
      <section class="p-evidence-section" data-evidence-section="tested-version">
        <h3>Tested version</h3>
        <p><strong>${T.versionLabel(sys)}</strong> · tested ${U.fmtDateTime(last.at, sys.market)} using ${last.leads} sample leads.</p>
      </section>
      <section class="p-evidence-section" data-evidence-section="overall-outcome">
        <h3>Overall outcome</h3>
        <p><strong>${last.passed} of ${last.total} scenarios passed</strong> · ${passedCases} of ${totalCases} test cases passed.</p>
      </section>
      ${finalSection(ctx)}
      <section class="p-evidence-section" data-evidence-section="requirement-coverage">
        <h3>Requirement coverage</h3>
        <div class="p-evidence-coverage">${reqs.map(function (req) {
          var passed = req.scenarios.every(function (scenario) { return scenario.status === 'passed'; });
          return h`<div class="p-evidence-coverage__row">${ui().reqChip(req.id)}<span>${req.title}</span><strong>${req.scenarios.length} scenarios</strong>${ui().statusChip(passed ? 'passed' : { label: 'Review needed', tone: 'warning' })}</div>`;
        })}</div>
      </section>
      <section class="p-evidence-section" data-evidence-section="resolved-failures">
        <h3>Resolved failures</h3>
        ${issue ? h`<div class="p-evidence-resolution">${icon('check-circle', { size: 20 })}<div><strong>${issue.id} · ${issue.status === 'resolved' ? 'Resolved and re-tested' : 'Accepted with a recorded decision'}</strong><p>${issue.status === 'resolved' ? 'The failed case passed after the fix and its resolution is included in the test record.' : issue.acceptReason}</p></div></div>` : h`<p>No test cases failed.</p>`}
      </section>
      <section class="p-evidence-section" data-evidence-section="evidence-links">
        <h3>Evidence links</h3>
        <div class="p-evidence-links">${T.scenarios(sys, c).map(function (scenario) {
          return h`<button type="button" class="p-evidence-link" data-action="test-evidence-drawer" data-sc="${scenario.id}"><span><strong>${scenario.id}</strong> · ${scenario.planTitle || scenario.title}</span>${icon('chevron-right', { size: 16 })}</button>`;
        })}</div>
      </section>
    </article>`;
  }
  function compactEvidenceDecision(ctx) {
    var sys = ctx.sys, s = st(ctx), last = T.lastRun(sys);
    var g = sys.gates && sys.gates.uatRelease;
    var approved = g && g.status === 'approved';
    var bar = ui().gateBar(ctx, 'uatRelease', {
      inline: true,
      tour: 'evidence-gate',
      primaryLabel: 'Approve the final evidence',
      secondaryLabel: 'Request changes',
      summary: 'Evidence report ready for approval',
      readiness: [
        { label: 'All scenarios passed or have a recorded resolution', ok: !!last && !issueOpen(s) },
        { label: 'Final system tests passed', ok: T.finalDone(sys), href: href(ctx, 'final') },
        { label: 'Evidence report created', ok: evidenceReady(s) }
      ],
      afterApprove: function (approvalCtx, result) {
        if (!result || !result.approved) return;
        if (typeof approvalCtx.rerender === 'function') approvalCtx.rerender();
      }
    });
    if (approved) {
      return h`<div class="p-evidence-decision-wrap">
        ${bar}
        <div class="p-evidence-approved-next">
          ${ui().button({
            label: 'Go to User Testing',
            variant: 'primary',
            iconRight: 'arrow-right',
            href: ctx.nav.href('uat', { sys: sys.id, view: 'testing' })
          })}
        </div>
      </div>`;
    }
    return bar;
  }
  function uatPreparation(ctx) {
    var j = job(ctx, 'uat.deploy');
    var step = (j.steps || [])[j.stepIndex] || {};
    return h`<section class="p-test-uat-preparation" aria-live="polite" aria-busy="true">
      <span class="p-test-uat-preparation__spinner" aria-hidden="true"></span>
      <div><h2>Preparing the user testing system</h2><p>${step.label || 'Creating the test system and loading sample data.'}</p></div>
      <strong>${Math.round(j.progress || 0)}%</strong>
    </section>`;
  }
  function renderEvidence(ctx) {
    var sim = simState(ctx, { illus: 'documents', emptyTitle: 'No evidence report yet', emptyBody: 'AIAE writes it after every scenario passes.', emptyActions: [{ label: 'Go to testing', href: href(ctx, 'running'), variant: 'primary' }] });
    if (sim) return sim;
    var sys = ctx.sys, s = st(ctx);
    if (running(ctx, 'uat.deploy')) return uatPreparation(ctx);
    if (running(ctx, 'test.evidence')) {
      var ej = job(ctx, 'test.evidence');
      return h`<div class="p-test-stack">
        ${testLoaderSection(ctx, ej, {
          title: 'Writing the evidence report',
          subtitle: 'Collecting results, linking requirements, and preparing formal approval document for ' + T.versionLabel(ctx.sys),
          pct: ej.progress,
          jobKey: 'test.evidence',
          agent: 'testing',
          agentTitle: 'Evidence & Traceability Agent',
          agentDesc: 'Documenting requirement coverage, scenario test cases, and sandbox verification evidence for sign-off'
        })}
      </div>`;
    }
    if (!evidenceReady(s)) {
      var missing = missingForEvidence(ctx);
      var ready = missing.every(function (m) { return m.ok; });
      if (!ready) {
        return ui().emptyState({ illustration: 'documents', boxed: true, title: 'The evidence report is not ready yet', body: 'AIAE writes it when these are done:', list: missing.map(function (m) { return { label: m.label, ok: m.ok }; }), actions: [{ label: issueOpen(s) ? 'Review failed case' : 'Go to testing', variant: 'primary', href: href(ctx, 'running') }] });
      }
      return ui().emptyState({ illustration: 'documents', boxed: true, title: 'Create the evidence report', body: 'Everything approvers need before user testing: requirement coverage, results, failed scenarios and fixes for ' + T.versionLabel(ctx.sys) + '.', list: missing.map(function (m) { return { label: m.label, ok: m.ok }; }), actions: [{ label: 'Create evidence report', variant: 'primary', icon: 'file-text', action: 'test-create-evidence' }] });
    }
    var top = '';
    var g = sys.gates && sys.gates.uatRelease;
    if (g && g.status === 'approved') {
      top = ui().banner({
        tone: 'success',
        title: 'Final evidence approved',
        body: 'Approved by ' + person(g.approvedBy || AIAE.model.stageApprovers(sys, 'test').uatBiz) + ' · Version v' + ((s.evidence && s.evidence.version) || (sys.revision && sys.revision.working) || 1) + '. Next, share the handover link below.'
      });
    }
    var linkPanel = T.finalDone(sys) && evidenceReady(s) ? handoverPanel(ctx, { approved: !!(g && g.status === 'approved') }) : '';
    return h`<div class="p-evidence-page">${top}${compactEvidenceDoc(ctx)}${compactEvidenceDecision(ctx)}${linkPanel}</div>`;
  }

  /* ================================================================== Page 19 · sample walkthrough (reference mode only)
   * Everything below renders read-only SAMPLE outcomes from AIAE.testReference. Nothing here saves evidence,
   * records a decision or approves a gate; saved projects keep the guarded renderers above. */
  function isRef() { return !!AIAE.preview && !!AIAE.testReference; }
  var refCache = {};
  function RM(ctx) { var k = ctx.sys.id; if (!refCache[k]) refCache[k] = AIAE.testReference.build(ctx.sys); return refCache[k]; }
  var SMETA = { passed: { label: 'Passed', icon: 'check' }, failed: { label: 'Failed', icon: 'x' }, blocked: { label: 'Blocked', icon: 'lock' }, unrun: { label: 'Not run', icon: 'circle-dashed' } };
  function sPill(status, text, size) {
    return h`<span class="t19-pill" data-status="${status}"${size ? raw(' data-size="' + size + '"') : ''}>${icon(SMETA[status].icon, { size: 12 })}<span>${text || SMETA[status].label}</span></span>`;
  }
  function sBar(c, label) {
    var segs = ['passed', 'failed', 'blocked', 'unrun'].filter(function (k) { return c[k] > 0; });
    return h`<span class="t19-bar" role="img" aria-label="${label || (c.passed + ' passed, ' + c.failed + ' failed, ' + c.blocked + ' blocked, ' + c.unrun + ' not run')}">${segs.map(function (k) { return h`<span data-status="${k}" style="--n:${c[k]}"></span>`; })}</span>`;
  }
  function untestedOf(c) { return c.blocked + c.unrun; }
  function refRun(ctx, dflt) { return ctx.params.run === '2' ? 2 : (ctx.params.run === '1' ? 1 : dflt); }
  function refCandidate(m, run) { return run === 1 ? m.candidates.tested : m.candidates.corrected; }
  function refCaseById(m, id) { return m.cases.filter(function (x) { return x.id === id; })[0] || null; }
  function refScenario(m, id) { return m.scenarios.filter(function (s) { return s.id === id; })[0] || null; }
  function refReqTitle(m, id) { var r = m.requirements.filter(function (x) { return x.id === id; })[0]; return r ? r.title : id; }
  /* The handover link: once final testing is done and the evidence report is ready, this same report page offers a link to hand over.
   * It opens this report for the exact candidate (with its open items); no separate Hand over screen exists. */
  function handoverUrl(ctx) {
    var rel = ctx.nav.href('test', { sys: ctx.sys.id, view: 'evidence' });
    try { return new URL(rel, window.location.href).href; } catch (e) { return rel; }
  }
  function handoverPanel(ctx, o) {
    o = o || {};
    var url = handoverUrl(ctx), pkg = null;
    try { pkg = AIAE.handoverReference && o.reference ? AIAE.handoverReference.build(ctx.sys) : null; } catch (e) { pkg = null; }
    var flagFor = { ready: 'passed', open: 'blocked', unavailable: 'unrun' };
    var pill = o.reference ? sPill('unrun', 'Sample evidence · not executed') : (o.approved ? sPill('passed', 'Evidence approved') : sPill('blocked', 'Approval pending'));
    return h`<section class="t19-handoverlink" data-tour="test-handoff" aria-labelledby="t19-hl-h">
      <header class="t19-handoverlink__head"><div><span class="t19-kicker">HANDOVER</span><h3 id="t19-hl-h">Hand over to MetLife</h3>
        <p>${o.reference ? 'This sample link illustrates a handover of the candidate, evidence and known limitations. No actual tests ran and no approval is recorded. MetLife carries out its own SIT, QA and UAT.' : "Final testing is done and the evidence report is ready. Share this link with MetLife: it opens this report for the exact tested candidate, with its open items. AIAE's work ends here; MetLife then runs its own SIT, QA and UAT."}</p></div>${pill}</header>
      <div class="t19-linkrow"><label class="sr-only" for="t19-hl-input">Handover link</label><input id="t19-hl-input" class="c-input" type="text" readonly value="${url}" data-handover-link>
        <button type="button" class="c-btn c-btn--primary" data-action="test-select-handover-link">${icon('link', { size: 15 })}<span>Copy link</span></button>
        <a class="c-btn c-btn--secondary" href="${url}">${icon('external', { size: 14 })}<span>Open link</span></a></div>
      ${pkg ? h`<div class="t19-includes"><span class="t19-kicker">WHAT METLIFE RECEIVES</span><ul>${pkg.package.map(function (p) { return h`<li data-status="${p.status}">${icon(p.status === 'ready' ? 'check' : p.status === 'open' ? 'alert-triangle' : 'circle-dashed', { size: 12 })}<span>${p.name}</span><em>${p.statusLabel}</em></li>`; })}</ul>
        <p class="t19-muted">${pkg.untested} cases stay untested and are listed in this report with their reason, owner and next action. They are not counted as passed. Sample content only: no file is produced.</p></div>` : ''}
    </section>`;
  }

  function refHead(ctx, m, view, run) {
    var c = m.counts['run' + run], cand = refCandidate(m, run);
    var copy = {
      running: ['AIAE Test · Development validation', 'Test execution results', 'Run ' + run + ' · ' + m.dataset + ' · No customer data · Nothing sent'],
      final: ['AIAE Test · Final system testing', 'The whole candidate, checked together', 'Review the bounded correction and retest, then the system-wide checks. Open checks stay visible and are not counted as passed.'],
      evidence: ['AIAE Test · Evidence report', ctx.sys.name, 'Evidence for ' + cand.label + '. Development validation only · Not SIT, QA or UAT.']
    }[view];
    var stat = function (label, value, tone) { return h`<div${tone ? raw(' data-status="' + tone + '"') : ''}><dt>${label}</dt><dd>${value}</dd></div>`; };
    return h`<header class="t19-head" data-tour="test-page-intro"><div class="t19-head__copy"><span class="t19-eyebrow">${icon('flask', { size: 15 })}${copy[0]}</span><h2>${copy[1]}</h2><p>${copy[2]}</p></div>
      <div class="t19-head__actions"><span class="t19-pill" data-status="blue">Sample results · ${cand.label}</span>${view === 'evidence' ? h`<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="test-download">${icon('download', { size: 14 })}<span>Download sample summary</span></button>` : ''}</div>
      <dl class="t19-stats">${stat('Cases in scope', c.total)}${stat('Passed', c.passed, 'passed')}${stat('Failed', c.failed, c.failed ? 'failed' : null)}${stat('Blocked', c.blocked, c.blocked ? 'blocked' : null)}${stat('Not run', c.unrun, c.unrun ? 'unrun' : null)}</dl></header>`;
  }
  function refJourney(ctx, m, active) {
    var steps = ['Candidate received', 'Cases run', 'Finding recorded', 'Correction and retest', 'Review and handover'];
    return h`<section class="t19-journey" aria-label="Sample Test journey"><div><span class="t19-eyebrow">SAMPLE WALKTHROUGH</span><strong>From the reviewed candidate to a handover decision</strong><p>Illustrative results on ${m.dataset} · no code runs and no saved approvals change.</p></div>
      <ol>${steps.map(function (label, i) { return h`<li data-state="${i < active ? 'done' : i === active ? 'current' : 'todo'}"${i === active ? raw(' aria-current="step"') : ''}><span>${i < active ? icon('check', { size: 13 }) : String(i + 1)}</span>${label}</li>`; })}</ol></section>`;
  }

  /* ---- case detail drawer */
  function refCaseSheet(ctx, id) {
    var m = RM(ctx), cs = refCaseById(m, id);
    if (!cs) return;
    var sc = refScenario(m, cs.scenarioId), isF = m.failure.caseRecord && m.failure.caseRecord.id === cs.id;
    var runRows = [[1, m.candidates.tested, cs.run1], [2, m.candidates.corrected, cs.run2]].map(function (r) {
      var res = r[2];
      return h`<li data-status="${res.status}">
        <div class="t19-runrow__head"><strong>Run ${r[0]} · ${r[1].label}</strong>${sPill(res.status, res.retested ? 'Passed on retest' : null)}</div>
        <p>${res.observed}</p>
        ${res.reason ? h`<p class="t19-muted"><strong>${res.status === 'failed' ? 'Why it failed' : 'Why it did not run'}:</strong> ${res.reason}</p>` : ''}
        ${res.owner ? h`<p class="t19-muted"><strong>Owner:</strong> ${res.owner} · <strong>Next:</strong> ${res.next}</p>` : ''}
      </li>`;
    });
    ui().sheet.open({
      title: cs.testId + ' · ' + cs.title,
      description: sc.id + ' · ' + sc.title,
      width: 640,
      className: 't19-sheet',
      body: h`<div class="t19-drawer" data-case="${cs.id}">
        <div class="t19-drawer__chips">${ui().reqChip(cs.req, { title: refReqTitle(m, cs.req) })}${ui().tag({ label: cs.label + ' case', size: 'sm' })}${sPill(cs.run2.status, 'Latest · ' + SMETA[cs.run2.status].label)}</div>
        <section class="t19-drawer__sec"><h3>Sample results</h3><ol class="t19-runrows">${runRows}</ol></section>
        <section class="t19-drawer__sec"><h3>Inputs</h3>
          ${isF ? h`<dl class="t19-dl">${m.failure.inputs.map(function (row) { return h`<div><dt>${row[0]}</dt><dd>${row[1]}</dd></div>`; })}</dl>`
                : h`<dl class="t19-dl">${sc.given ? h`<div><dt>Given</dt><dd>${sc.given}</dd></div>` : ''}${sc.when ? h`<div><dt>When</dt><dd>${sc.when}</dd></div>` : ''}${sc.data ? h`<div><dt>Data</dt><dd>${sc.data}</dd></div>` : ''}<div><dt>Dataset</dt><dd>${m.dataset} · no customer data</dd></div></dl>`}
          <h4>Approved steps</h4><ol class="t19-steps">${cs.steps.map(function (s) { return h`<li>${s}</li>`; })}</ol>
        </section>
        <section class="t19-drawer__sec t19-lockbox"><h3>${icon('lock', { size: 15 })}Expected result · approved</h3><p>${cs.expected}</p>
          <p class="t19-muted">Approved with the test cases. A correction changes the code, never this result.</p>
          <a class="c-btn c-btn--secondary c-btn--sm" href="${ctx.nav.href('data', { sys: ctx.sys.id, view: 'cases' })}">Open the approved cases ${icon('arrow-right', { size: 13 })}</a></section>
      </div>`,
      secondary: 'Close'
    });
  }

  /* ---- view 1 · task tests */
  function refSummary(ctx, m, run) {
    var c = m.counts['run' + run], cand = refCandidate(m, run), filter = ['failed', 'blocked', 'unrun'].indexOf(ctx.params.status) !== -1 ? ctx.params.status : 'all';
    var title = c.failed ? c.failed + ' failed case needs a correction' : 'No failed cases; ' + untestedOf(c) + ' remain untested';
    var verdict = c.failed ? sPill('failed', c.failed + ' failed') : sPill('blocked', untestedOf(c) + ' untested');
    var chips = [['all', 'All attention', c.failed + untestedOf(c)], ['failed', 'Failed', c.failed], ['blocked', 'Blocked', c.blocked], ['unrun', 'Not run', c.unrun]];
    return h`<section class="t19-panel t19-summary" data-tour="scenario-progress" aria-labelledby="t19-sum-h">
      <header class="t19-panel__head">
        <div><span class="t19-kicker">RUN ${run} · ${cand.label.toUpperCase()}</span><h3 id="t19-sum-h">${title}</h3>
          <p>${run === 1 ? 'The first independent run uses the cases approved earlier, unchanged.' : 'Eligible cases were retested on the corrected candidate; blocked and not-run cases remain untested.'} ${c.passed} of ${c.total} sample cases passed. Blocked and not-run cases are never counted as passed.</p></div>
        ${verdict}
      </header>
      ${sBar(c)}
      <div class="t19-filters" role="group" aria-label="Filter cases by result">${chips.map(function (f) {
        return h`<button type="button" class="t19-filter" data-action="test-status-filter" data-status-key="${f[0]}" data-tone="${f[0]}" aria-pressed="${String(filter === f[0])}">${f[1]}<span>${f[2]}</span></button>`;
      })}</div>
      ${refAttention(ctx, m, run, filter)}
    </section>`;
  }
  /* Untested cases that share one reason are shown once, with every affected case one click away. */
  function refGroupUntested(list, key) {
    var out = [];
    list.forEach(function (x) {
      var r = x[key], k = r.status + '|' + r.reason, g = out.filter(function (o) { return o.k === k; })[0];
      if (!g) { g = { k: k, status: r.status, res: r, cases: [] }; out.push(g); }
      g.cases.push(x);
    });
    return out;
  }
  function refUntestedRow(m, g, withOwner) {
    var scs = [], reqs = [];
    g.cases.forEach(function (x) { if (scs.indexOf(x.scenarioId) === -1) scs.push(x.scenarioId); if (reqs.indexOf(x.req) === -1) reqs.push(x.req); });
    var names = scs.map(function (id) { return refScenario(m, id).title; });
    return h`<li class="t19-attn__row" data-status="${g.status}">${sPill(g.status)}<div class="t19-attn__main">
      <div><strong>${g.cases.length} ${g.cases.length === 1 ? 'case' : 'cases'}</strong> <span class="t19-muted">· ${names.length > 2 ? scs.join(', ') : names.join(' · ')}</span></div>
      <p>${g.res.reason}</p>${withOwner ? h`<p class="t19-muted"><strong>Owner:</strong> ${g.res.owner} · <strong>Next:</strong> ${g.res.next}</p>` : ''}
      <div class="t19-chiprow">${g.cases.map(function (x) { return h`<button type="button" class="t19-idchip" data-action="test-case-open" data-case="${x.id}" aria-label="Inspect ${x.testId}">${x.testId}</button>`; })}</div></div>
      <div class="t19-attn__side">${reqs.map(function (r) { return ui().reqChip(r, { title: refReqTitle(m, r) }); })}</div></li>`;
  }
  function refAttention(ctx, m, run, filter) {
    var key = 'run' + run, c = m.counts[key];
    var failed = m.cases.filter(function (x) { return x[key].status === 'failed'; });
    var blocked = m.cases.filter(function (x) { return x[key].status === 'blocked'; });
    var unrun = m.cases.filter(function (x) { return x[key].status === 'unrun'; });
    var retested = filter === 'all' ? m.cases.filter(function (x) { return x[key].retested; }) : [];
    var groups = filter === 'all' ? [['failed', failed], ['blocked', blocked], ['unrun', unrun]] : [[filter, filter === 'failed' ? failed : filter === 'blocked' ? blocked : unrun]];
    var rows = [];
    groups.forEach(function (g) { g[1].forEach(function (x) { rows.push([g[0], x]); }); });
    var head = filter === 'all' ? 'Needs attention' : SMETA[filter].label + ' cases';
    var body;
    if (!rows.length && !retested.length) {
      body = h`<div class="t19-empty">${icon('check-circle', { size: 20 })}<div><strong>${filter === 'all' ? 'Every case ran and passed' : 'No ' + SMETA[filter].label.toLowerCase() + ' cases in run ' + run}</strong><p>${filter === 'failed' && run === 2 ? 'The run 1 failure passed on retest. Its original record stays available in run 1.' : 'Nothing here needs a decision.'}</p></div>${run === 2 && filter === 'failed' ? h`<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="test-run-select" data-run="1">View the run 1 failure</button>` : ''}</div>`;
    } else {
      var others = rows.filter(function (r) { return r[0] !== 'failed'; }).map(function (r) { return r[1]; });
      body = h`<ul class="t19-attn">${rows.filter(function (r) { return r[0] === 'failed'; }).map(function (r) {
        var st = r[0], x = r[1], res = x[key], sc = refScenario(m, x.scenarioId);
        {
          return h`<li class="t19-finding" data-status="failed" data-tour="failed-case">
            <div class="t19-finding__head">${sPill('failed')}<code>${x.testId}</code><strong>${x.title}</strong><span class="t19-muted">${sc.title}</span>${ui().reqChip(x.req, { title: refReqTitle(m, x.req) })}</div>
            <div class="t19-finding__grid">
              <section><h3>Inputs</h3><dl class="t19-dl">${m.failure.inputs.map(function (row) { return h`<div><dt>${row[0]}</dt><dd>${row[1]}</dd></div>`; })}</dl></section>
              <section class="t19-lockbox"><h3>${icon('lock', { size: 14 })}Expected result · approved</h3><p>${x.expected}</p><p class="t19-muted">Fixed. A correction never edits it.</p></section>
              <section class="t19-observed"><h3>Observed · sample</h3><p>${res.observed}</p><p class="t19-muted">${m.failure.timeline}</p></section>
              <section><h3>Why it failed</h3><p>${res.reason}</p><p class="t19-muted">${m.failure.impact}</p></section>
            </div>
            <div class="t19-finding__foot"><button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="test-case-open" data-case="${x.id}">Inspect full case ${icon('arrow-right', { size: 13 })}</button>
              <button type="button" class="c-btn c-btn--primary c-btn--sm" data-action="test-run-select" data-run="2">See the correction and retest ${icon('arrow-right', { size: 13 })}</button></div>
          </li>`;
        }
      })}${refGroupUntested(others, key).map(function (g) { return refUntestedRow(m, g, false); })}${retested.map(function (x) {
        return h`<li class="t19-finding t19-finding--resolved" data-status="passed"><div class="t19-finding__head">${sPill('passed', 'Passed on retest')}<code>${x.testId}</code><strong>${x.title}</strong><span class="t19-muted">failed in run 1 · ${m.failure.id}</span></div>
          <p>${x.run2.observed}</p><div class="t19-finding__foot"><button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-action="test-case-open" data-case="${x.id}">Compare both runs</button></div></li>`;
      })}</ul>`;
    }
    return h`<div class="t19-attention"><h3>${head}</h3>${body}</div>`;
  }
  function refCoverage(ctx, m, run) {
    var key = 'run' + run;
    var firstAttn = m.requirements.filter(function (r) { return r[key].failed || r.id === (m.failure.caseRecord && m.failure.caseRecord.req); })[0] || m.requirements.filter(function (r) { return untestedOf(r[key]); })[0] || m.requirements[0];
    var sel = m.requirements.filter(function (r) { return r.id === ctx.params.req; })[0] || firstAttn;
    var list = m.scenarios.filter(function (s) { return s.req === sel.id; });
    return h`<section class="t19-panel" data-tour="coverage" id="t19-coverage" aria-labelledby="t19-cov-h">
      <header class="t19-panel__head"><div><span class="t19-kicker">COVERAGE</span><h2 id="t19-cov-h">Every requirement, scenario and approved case</h2>
        <p>${m.requirements.length} requirements · ${m.scenarios.length} scenarios · ${m.total} approved cases. Select a requirement, then open any case.</p></div>
        <div class="t19-legend" aria-label="Result key">${['passed', 'failed', 'blocked', 'unrun'].map(function (k) { return sPill(k, null, 'sm'); })}</div></header>
      <div class="t19-cov">
        <nav class="t19-reqlist" aria-label="Requirements">${m.requirements.map(function (r) {
          var c = r[key];
          return h`<button type="button" class="t19-req" data-action="test-req-select" data-req="${r.id}" aria-pressed="${String(r.id === sel.id)}">
            <span class="t19-req__top">${ui().reqChip(r.id)}<span class="t19-req__t">${r.title}</span></span>
            ${sBar(c)}
            <span class="t19-req__n">${c.passed} of ${c.total} passed${c.failed ? ' · ' + c.failed + ' failed' : ''}${untestedOf(c) ? ' · ' + untestedOf(c) + ' untested' : ''}</span></button>`;
        })}</nav>
        <div class="t19-scenarios" aria-label="Scenarios for ${sel.id}">
          <h3>${sel.id} · ${sel.title}</h3>
          ${list.map(function (s) {
            return h`<article class="t19-scn"><header><span class="t19-scn__id">${s.id}</span><strong>${s.title}</strong></header>
              <p class="t19-muted">Then: ${s.then}</p>
              <div class="t19-cases">${s.cases.map(function (x) {
                var res = x[key], label = x.label + ': ' + SMETA[res.status].label;
                return h`<button type="button" class="t19-case" data-status="${res.status}" data-action="test-case-open" data-case="${x.id}" aria-label="${x.testId}, ${label}. Open details" title="${x.testId} · ${x.title} · ${SMETA[res.status].label}">${icon(SMETA[res.status].icon, { size: 12 })}<span>${x.label}</span></button>`;
              })}</div></article>`;
          })}
        </div>
      </div>
    </section>`;
  }
  function refRunSwitch(ctx, m, run) {
    return h`<div class="t19-runswitch" role="group" aria-label="Choose a run">${[1, 2].map(function (n) {
      var cand = refCandidate(m, n), c = m.counts['run' + n];
      return h`<button type="button" data-action="test-run-select" data-run="${n}" aria-pressed="${String(run === n)}"><strong>Run ${n} · ${cand.label}</strong><span>${n === 1 ? 'First independent run · ' + c.failed + ' failed' : 'Retest after correction · ' + c.failed + ' failed'}</span></button>`;
    })}</div>`;
  }
  function refStateFallback(ctx) {
    var sim = simState(ctx, { retryAction: 'test-retry-view', emptyTitle: 'No sample results to show', emptyBody: 'The approved case set is needed before sample results can be shown.', emptyActions: [{ label: 'Open the approved cases', href: ctx.nav.href('data', { sys: ctx.sys.id, view: 'cases' }), variant: 'secondary' }], errorTitle: "Sample results didn't load", errorBody: 'Nothing is saved or changed. Try again.' });
    if (sim) return sim;
    var m = RM(ctx);
    if (!m) return ui().emptyState({ illustration: 'search', boxed: true, title: 'No sample results to show', body: 'The approved case set is needed before sample results can be shown.', actions: [{ label: 'Open the approved cases', href: ctx.nav.href('data', { sys: ctx.sys.id, view: 'cases' }), variant: 'secondary' }] });
    return null;
  }
  function refRunning(ctx) {
    var fb = refStateFallback(ctx);
    if (fb) return fb;
    var m = RM(ctx), run = refRun(ctx, 1);
    return h`<div class="t19-stack" data-reference-test="running">${refHead(ctx, m, 'running', run)}${refJourney(ctx, m, run === 1 ? 2 : 3)}${refRunSwitch(ctx, m, run)}${refSummary(ctx, m, run)}${refCoverage(ctx, m, run)}</div>`;
  }

  /* ---- view 2 · correction, retest and whole-system checks */
  function refTimeline(ctx, m) {
    var c1 = m.counts.run1, c2 = m.counts.run2, f = m.failure, id = f.caseRecord ? f.caseRecord.testId : '';
    var items = [
      ['done', 'Candidate 02 received', 'Build passed it to independent testing with the approved case set and a sample reviewer decision.'],
      ['done', 'Run 1 · ' + (c1.passed + c1.failed) + ' of ' + c1.total + ' cases attempted', c1.passed + ' passed · ' + c1.failed + ' failed · ' + c1.blocked + ' blocked · ' + c1.unrun + ' not run.'],
      ['fail', 'Finding ' + f.id + ' recorded', id + ' failed. The original result is kept and cannot be edited. ' + f.impact],
      ['done', 'Candidate 03 prepared', 'One bounded change: ' + f.fix + ' The expected result stays exactly as approved.'],
      ['done', 'Independent review of Candidate 03 (sample)', 'Scope limited to the send path. Human-owned edits and supplied scores are untouched.'],
      ['done', 'Run 2 · ' + (c2.passed + c2.failed) + ' of ' + c2.total + ' cases retested', id + ' passed on retest. ' + c2.passed + ' passed · ' + c2.failed + ' failed · ' + untestedOf(c2) + ' still untested.']
    ];
    return h`<ol class="t19-timeline">${items.map(function (it, i) {
      return h`<li data-state="${it[0]}"><span class="t19-timeline__mark">${it[0] === 'fail' ? icon('x', { size: 12 }) : icon('check', { size: 12 })}</span><div><strong>${it[1]}</strong><p>${it[2]}</p></div></li>`;
    })}</ol>`;
  }
  function refCompareCol(m, n) {
    var c = m.counts['run' + n], cand = refCandidate(m, n);
    return h`<div class="t19-compare__col"><span class="t19-kicker">RUN ${n} · ${cand.label.toUpperCase()}</span>
      <strong>${c.passed} passed</strong>${sBar(c)}
      <span class="t19-compare__meta">${sPill('failed', String(c.failed), 'sm')}${sPill('blocked', String(c.blocked), 'sm')}${sPill('unrun', String(c.unrun), 'sm')}</span></div>`;
  }
  function refCompare(m) {
    return h`<div class="t19-compare">${refCompareCol(m, 1)}<span class="t19-compare__arrow" aria-hidden="true">${icon('arrow-right', { size: 22 })}</span>${refCompareCol(m, 2)}</div>`;
  }
  function refDiff(m) {
    return h`<div class="t19-diff" role="group" aria-label="Illustrative change in Candidate 03"><div class="t19-diff__head">${icon('code', { size: 14 })}<strong>Illustrative change · Candidate 03</strong><span class="t19-muted">Sample, not applied to any repository</span></div>
      <pre tabindex="0">${m.failure.diff.map(function (l) { return h`<span class="t19-diff__line" data-op="${l[0]}"><i aria-hidden="true">${l[0]}</i>${l[1]}</span>`; })}</pre></div>`;
  }
  function refFinalChecks(ctx, m) {
    return h`<section class="t19-panel" data-tour="final-testing" aria-labelledby="t19-fin-h">
      <header class="t19-panel__head"><div><span class="t19-kicker">FINAL SYSTEM CHECKS · ${m.candidates.corrected.label.toUpperCase()}</span><h2 id="t19-fin-h">The whole system, tested together</h2>
        <p>Regression, complete journeys, integrations, accessibility, security and recovery. Blocked and not-run checks are never counted as passed.</p></div></header>
      <div class="t19-table-wrap"><table class="t19-table t19-final-table"><thead><tr><th scope="col">Kind of check</th><th scope="col">What it covers</th><th scope="col">Checks passed</th><th scope="col">Result</th></tr></thead><tbody>${m.finalChecks.map(function (k) {
        var overall = k.failed ? 'failed' : k.blocked ? 'blocked' : k.unrun ? 'unrun' : 'passed';
        return h`<tr data-status="${overall}"><th scope="row">${k.label}</th><td><span>${k.detail}</span>${k.note ? h`<span class="t19-checks__note">${k.note}</span>` : ''}</td><td>${sBar(k)}<span class="t19-muted">${k.passed} of ${k.total} passed</span></td><td>${sPill(overall, overall === 'passed' ? 'All passed' : overall === 'blocked' ? 'Blocked' : overall === 'unrun' ? 'Not run' : 'Failed')}</td></tr>`;
      })}</tbody></table></div>
    </section>`;
  }
  function refFinal(ctx) {
    var fb = refStateFallback(ctx);
    if (fb) return fb;
    var m = RM(ctx), f = m.failure;
    return h`<div class="t19-stack" data-reference-test="final">${refHead(ctx, m, 'final', 2)}${refJourney(ctx, m, 3)}
      <section class="t19-panel" data-tour="retest-history" aria-labelledby="t19-ret-h">
        <header class="t19-panel__head"><div><span class="t19-kicker">CORRECTION AND RETEST</span><h2 id="t19-ret-h">${f.id} was corrected and retested</h2>
          <p>Run 1 stays on record. Candidate 03 changes the code, not the approved expectation, and eligible cases are retested. Blocked and not-run cases remain untested.</p></div>${sPill('passed', 'Retest passed')}</header>
        ${refCompare(m)}
        <div class="t19-retest">
          ${refTimeline(ctx, m)}
          <aside class="t19-correction"><h3>What changed in Candidate 03</h3>
            <div class="t19-beforeafter"><div><span>Before</span><code>${f.before}</code></div><div><span>After</span><code>${f.after}</code></div></div>
            <ul class="t19-ticks">${f.preserved.map(function (p) { return h`<li>${icon('check-circle', { size: 15 })}<span>${p}</span></li>`; })}</ul>
            ${refDiff(m)}
          </aside>
        </div>
      </section>
      ${refFinalChecks(ctx, m)}</div>`;
  }

  /* ---- view 3 · evidence, independent review and handoff */
  function refEvidence(ctx) {
    var fb = refStateFallback(ctx);
    if (fb) return fb;
    var m = RM(ctx), c = m.counts.run2, f = m.failure, rv = m.review;
    var stateOf = function (r) { var k = r.run2; return k.failed ? 'failed' : k.blocked ? 'blocked' : k.unrun ? 'unrun' : 'passed'; };
    return h`<div class="t19-stack" data-reference-test="evidence">${refHead(ctx, m, 'evidence', 2)}${refJourney(ctx, m, 4)}
      <article class="t19-evidence-document"><div class="t19-evidence-layout">
      <nav class="t19-evidence-contents" data-tour="evidence-toc" aria-label="Evidence report contents"><p>Contents</p><ol>${[['summary','Validation summary'],['coverage','Requirement coverage'],['open','Open items & limitations'],['record','Execution record']].map(function(item,index){return h`<li><a href="#t19-report-${item[0]}"><span>${index+1}</span>${item[1]}</a></li>`;})}</ol></nav>
      <div class="t19-evidence-content">
      <section id="t19-report-summary" class="t19-panel t19-evidence-summary" aria-labelledby="t19-report-summary-h"><header class="t19-panel__head"><div><span class="t19-kicker">01 · VALIDATION SUMMARY</span><h2 id="t19-report-summary-h">Development validation outcome</h2><p>Sample evidence for the exact candidate. This does not certify formal SIT, QA or UAT.</p></div>${sPill('blocked', 'Open items remain')}</header><div class="t19-review__body"><p><strong>${c.passed} of ${c.total} cases passed in the sample retest.</strong> ${c.blocked} blocked and ${c.unrun} not run cases remain untested; none is counted as passed.</p><p>The original ${f.id} finding and its corrected result remain traceable across both runs. Approved expected results stay unchanged.</p></div></section>
      <section id="t19-report-coverage" class="t19-panel" aria-labelledby="t19-cov2-h">
        <header class="t19-panel__head"><div><span class="t19-kicker">REQUIREMENT COVERAGE</span><h2 id="t19-cov2-h">What the evidence covers</h2><p>Results from run 2 on ${m.candidates.corrected.label}.</p></div></header>
        <div class="t19-table-wrap"><table class="t19-table"><thead><tr><th scope="col">Requirement</th><th scope="col">Scenarios</th><th scope="col">Cases</th><th scope="col">Result</th></tr></thead><tbody>${m.requirements.map(function (r) {
          var k = r.run2, st = stateOf(r), retested = f.caseRecord && f.caseRecord.req === r.id;
          return h`<tr><th scope="row"><span class="t19-reqcell">${ui().reqChip(r.id)}<span>${r.title}</span></span></th><td data-label="Scenarios">${r.scenarios}</td><td data-label="Cases">${sBar(k)}<span class="t19-muted">${k.passed} of ${k.total} passed</span></td>
            <td data-label="Result">${sPill(st, st === 'passed' ? (retested ? 'Passed after correction' : 'All passed') : (k.blocked ? k.blocked + ' blocked' + (k.unrun ? ' · ' + k.unrun + ' not run' : '') : k.unrun + ' not run'))}</td></tr>`;
        })}</tbody></table></div>
      </section>
      <section id="t19-report-open" class="t19-panel" aria-labelledby="t19-open-h">
        <header class="t19-panel__head"><div><span class="t19-kicker">OPEN ITEMS AND KNOWN LIMITATIONS</span><h2 id="t19-open-h">${m.untested.length} cases are not proven yet · ${refGroupUntested(m.untested, 'run2').length} open items</h2><p>Each has a reason, an owner and a next action. None of them is counted as passed.</p></div></header>
        <ul class="t19-attn">${refGroupUntested(m.untested, 'run2').map(function (g) { return refUntestedRow(m, g, true); })}</ul>
      </section>
      <section id="t19-report-record" class="t19-panel t19-record" aria-labelledby="t19-rec-h">
        <header class="t19-panel__head"><div><span class="t19-kicker">SAMPLE EXECUTION RECORD</span><h2 id="t19-rec-h">What this walkthrough did and did not do</h2></div>${sPill('unrun', 'Illustrative only')}</header>
        <dl class="t19-dl t19-dl--wide"><div><dt>Candidates</dt><dd>${m.candidates.tested.label} (run 1) · ${m.candidates.corrected.label} (run 2)</dd></div><div><dt>Dataset</dt><dd>${m.dataset} · no customer data</dd></div><div><dt>Execution</dt><dd>No tests ran. Results are written sample content shown to explain the stage.</dd></div><div><dt>Saved evidence</dt><dd>None. Nothing here changes a gate or counts toward a real release.</dd></div></dl>
      </section>
      </div></div></article>
      <section class="t19-panel t19-review" data-tour="test-review" aria-labelledby="t19-rev-h">
        <header class="t19-panel__head"><div><span class="t19-kicker">EVIDENCE READINESS</span><h3 id="t19-rev-h">Evidence record · no additional approval gate</h3><p>G9 approval is handled at Build Review. This page records the results, coverage and limitations for the exact candidate.</p></div>${sPill('passed','Evidence report prepared')}</header>
        <div class="t19-review__body"><ul class="t19-ticks"><li>${icon('check-circle',{size:16})}<span>${m.total} expected results retained without changes.</span></li><li>${icon('check-circle',{size:16})}<span>${f.id} remains attached to its correction and retest.</span></li><li>${icon('alert-triangle',{size:16})}<span>${untestedOf(c)} cases remain untested and travel with the handover as known limitations.</span></li></ul></div>
      </section>
      ${handoverPanel(ctx, { reference: true })}
    </div>`;
  }
  function refDownload(ctx) {
    var m = RM(ctx); if (!m) return;
    var c = m.counts.run2, lines = ['AIAE Lead Management · SAMPLE evidence summary', ctx.sys.name, 'Illustrative content for a client walkthrough. No tests ran and nothing here is saved evidence.', '',
      'Candidates: ' + m.candidates.tested.label + ' (run 1), ' + m.candidates.corrected.label + ' (run 2)', 'Dataset: ' + m.dataset + ' (no customer data)',
      'Run 2: ' + c.passed + ' of ' + c.total + ' passed · ' + c.failed + ' failed · ' + c.blocked + ' blocked · ' + c.unrun + ' not run', '',
      'Finding ' + m.failure.id + ' (' + (m.failure.caseRecord ? m.failure.caseRecord.testId : '') + '): failed in run 1, passed on retest. Original result kept.', '', 'Open items (not counted as passed):'];
    m.untested.forEach(function (x) { lines.push('- ' + x.testId + ' [' + x.run2.status + '] ' + x.run2.reason + ' Owner: ' + x.run2.owner); });
    try {
      var blob = new Blob([lines.join('\r\n')], { type: 'text/plain;charset=utf-8' }), url = URL.createObjectURL(blob), a = document.createElement('a');
      a.href = url; a.download = 'SAMPLE_evidence_summary_' + ctx.sys.id + '.txt'; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      ui().toast({ tone: 'info', text: 'Sample summary downloaded. It is illustrative, not evidence.' });
    } catch (e) { ui().toast({ tone: 'warning', text: 'The browser could not download the sample summary.' }); }
  }

  /* ================================================================== actions */
  function commitSys(ctx, label, fn) { return ctx.store.commit(label, function (state) { return fn(state.systems[ctx.sys.id]); }); }
  function startRun(ctx) { AIAE.jobs.start(ctx.sys.id, 'test.run'); }
  function startFinal(ctx) { AIAE.jobs.start(ctx.sys.id, 'test.final'); }
  function evidenceDrawer(ctx, id) {
    var sc = scenarioById(ctx, id);
    if (!sc) return;
    var c = C(ctx), status = st(ctx).results[id] || 'queued', last = T.lastRun(ctx.sys);
    var failed = status === 'failed';
    var leads = (c.sampleLeads || []).map(function (l, i) {
      var bad = failed && i < 2;
      return { id: l.id, name: l.name, decision: bad ? 'Held back: opt-in read as not given' : 'As expected', status: bad ? 'failed' : 'passed' };
    });
    var at = last ? last.at : Date.now();
    var log = [
      U.fmtTime(at, ctx.sys.market) + '  run ' + (last ? last.n : 1) + '  ' + sc.id + '  start  leads=' + T.leads(ctx.sys, c),
      U.fmtTime(at + 1000, ctx.sys.market) + '  ' + sc.id + '  plan_scenario=' + (sc.planTitle || sc.title),
      U.fmtTime(at + 2000, ctx.sys.market) + '  ' + sc.id + '  test_cases=' + caseTypeCount() + ' (' + caseTypeLabels() + ')',
      U.fmtTime(at + 4000, ctx.sys.market) + '  ' + sc.id + '  rule=' + sc.req + '  version=1  ' + counterOf(ctx, sc, status),
      U.fmtTime(at + 6000, ctx.sys.market) + '  ' + sc.id + '  result=' + (failed ? 'FAILED' : 'PASSED')
    ];
    var cases = sc.cases || T.casesForScenario(sc);
    ui().sheet.open({
      title: sc.id + ' · ' + (sc.planTitle || sc.title),
      description: sc.question,
      width: 640,
      body: h`<div class="p-test-drawer">
        <div class="p-test-drawer__chips">
          ${ui().reqChip(sc.req)}
          ${ui().tag({ label: sc.type ? (sc.type.charAt(0).toUpperCase() + sc.type.slice(1) + ' path') : 'Happy path', size: 'sm' })}
          ${scStatusChip(status)}
        </div>

        <div class="p-test-gwt">
          <h3 class="p-test-drawer__h">Plan specification</h3>
          ${sc.given ? h`<div class="p-test-gwt__row"><span class="p-test-gwt__lbl">Given</span><span class="p-test-gwt__val">${sc.given}</span></div>` : ''}
          ${sc.when ? h`<div class="p-test-gwt__row"><span class="p-test-gwt__lbl">When</span><span class="p-test-gwt__val">${sc.when}</span></div>` : ''}
          ${sc.then ? h`<div class="p-test-gwt__row"><span class="p-test-gwt__lbl">Then</span><span class="p-test-gwt__val">${sc.then}</span></div>` : ''}
          ${sc.data ? h`<div class="p-test-gwt__row"><span class="p-test-gwt__lbl">Data</span><span class="p-test-gwt__val u-subtle">${sc.data}</span></div>` : ''}
        </div>

        <h3 class="p-test-drawer__h">Executed test cases from approved plan (${cases.length} cases)</h3>
        <div class="p-test-drawer__cases">
          ${cases.map(function (tc) {
            var tcStat = T.caseStatus(sc, tc, status);
            return h`<details class="p-test-drawer__case" data-type="${tc.caseType}" open>
              <summary>
                <span class="p-test-case-chip" data-type="${tc.caseType}">${tc.caseLabel}</span>
                <code>${tc.testId}</code>
                <strong>${tc.title}</strong>
                ${scStatusChip(tcStat)}
                ${icon('chevron-down', { size: 14 })}
              </summary>
              <div class="p-test-drawer__case-body">
                <div class="p-test-drawer__case-steps">
                  <h5>Steps followed in sandbox</h5>
                  <ol>${(tc.steps || []).map(function (step) { return h`<li>${step}</li>`; })}</ol>
                </div>
                <div class="p-test-drawer__case-expected">
                  <h5>Expected outcome</h5>
                  <p>${tc.expected}</p>
                </div>
              </div>
            </details>`;
          })}
        </div>

        <h3 class="p-test-drawer__h">Sandbox verification</h3>
        ${ui().dl([
          { label: 'Expected', value: sc.expected },
          { label: 'Observed', value: observedOf(ctx, sc, status) },
          { label: 'Count', value: counterOf(ctx, sc, status) }
        ])}

        <h3 class="p-test-drawer__h">Sample leads verified</h3>
        ${ui().table({ caption: 'Sample leads', captionHidden: true, compact: true, columns: [{ key: 'id', label: 'Lead', mono: true }, { key: 'name', label: 'Name' }, { key: 'decision', label: 'Decision' }, { key: 'status', label: 'Result', render: function (r) { return scStatusChip(r.status); } }], rows: leads })}

        <h3 class="p-test-drawer__h">Sandbox execution log</h3>
        <pre class="p-test-log__pre">${log.join('\n')}</pre>
      </div>`,
      secondary: 'Close'
    });
  }
  function downloadText(ctx) {
    var sys = ctx.sys, c = C(ctx), s = st(ctx), last = T.lastRun(sys);
    var lines = ['AIAE Lead Management · Evidence report · Version ' + ((s.evidence && s.evidence.version) || 1), sys.name, 'Sample data only. Nothing connects to MetLife systems or customers.', ''];
    if (last) {
      var totalCases = last.totalCases || (last.total * caseTypeCount());
      var passedCases = last.passedCases || (last.passed * caseTypeCount() - (last.failed.length ? 1 : 0));
      lines.push('Result: ' + last.passed + ' of ' + last.total + ' scenarios (' + passedCases + ' of ' + totalCases + ' test cases) passed on ' + last.leads + ' ' + c.datasetLabel + '.');
    }
    if (s.issue) lines.push(s.issue.id + ' (' + (c.issue || {}).title + '): ' + s.issue.status + '.');
    lines.push('', 'Test scenarios from approved plan:');
    T.scenarios(sys, c).forEach(function (x) {
      lines.push(x.id + ' [' + x.req + '] (' + (x.type || 'happy') + ') ' + (x.planTitle || x.title) + ' -> ' + (s.results[x.id] || 'not run'));
      lines.push('  Question: ' + x.question);
      if (x.given) lines.push('  Given: ' + x.given + ' | When: ' + x.when + ' | Then: ' + x.then);
      (x.cases || []).forEach(function (tc) {
        lines.push('    * ' + tc.testId + ' (' + tc.caseLabel + '): ' + tc.title + ' -> ' + T.caseStatus(x, tc, s.results[x.id]));
      });
    });
    lines.push('', c.rules);
    try {
      var blob = new Blob([lines.join('\r\n')], { type: 'text/plain;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = 'Evidence_report_Version_' + ((s.evidence && s.evidence.version) || 1) + '_' + sys.id + '.txt';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      ui().toast({ tone: 'success', text: 'Evidence summary downloaded.' });
    } catch (e) { window.print(); }
  }

  var actions = {
    'test-retry-sim': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
    'test-select-handover-link': function (ctx) {
      var input = document.querySelector('[data-handover-link]'), text = input ? input.value : '';
      if (input) { input.focus(); input.select(); }
      var done = function () { ui().toast({ tone: 'success', text: 'Handover link copied.' }); };
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { ui().toast({ tone: 'info', text: 'The link is selected. Press Ctrl+C to copy it.' }); });
        else if (document.execCommand && document.execCommand('copy')) done();
        else ui().toast({ tone: 'info', text: 'The link is selected. Press Ctrl+C to copy it.' });
      } catch (e) { ui().toast({ tone: 'info', text: 'The link is selected. Press Ctrl+C to copy it.' }); }
    },
    'test-retry-view': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
    'test-case-open': function (ctx, el) { if (isRef()) refCaseSheet(ctx, el.dataset.case); },
    'test-run-select': function (ctx, el) { ctx.nav.setView('running', { run: el.dataset.run === '2' ? '2' : '1', status: null, req: null }); },
    'test-status-filter': function (ctx, el) { var k = el.dataset.statusKey; ctx.nav.setView('running', { status: k === 'all' ? null : (ctx.params.status === k ? null : k) }); },
    'test-req-select': function (ctx, el) { ctx.nav.setView('running', { req: el.dataset.req }); },
    'test-start': function (ctx) { startRun(ctx); },
    'test-run-final': function (ctx) { startFinal(ctx); },
    'test-rerun': function (ctx) {
      startRun(ctx);
      ctx.nav.setView('running');
    },
    'test-evidence-drawer': function (ctx, el) { evidenceDrawer(ctx, el.dataset.sc); },
    'test-create-evidence': function (ctx) { AIAE.jobs.start(ctx.sys.id, 'test.evidence'); ctx.nav.setView('evidence'); },
    'test-download': function (ctx) { if (isRef()) refDownload(ctx); else downloadText(ctx); },
    'test-approve-testing': function (ctx) {
      return ui().withApprovalLock(ctx, 'test-running', function () {
        commitSys(ctx, 'Approve test results', function (sys) {
          ctx.lifecycle.setMilestone(sys, 'test', 'scenariosRun', 1);
          ctx.lifecycle.setMilestone(sys, 'test', 'scenariosPassed', 1);
          if (!issueOpen(st(ctx))) {
            ctx.lifecycle.setMilestone(sys, 'test', 'issuesResolved', 1);
          }
          var by = ctx.user ? ctx.user.id : 'priya';
          if (!sys.test) sys.test = {};
          sys.test.approvedAt = Date.now();
          sys.test.approvedBy = by;
          AIAE.model.audit(sys, sys.test.approvedAt, { type: 'human', id: by, role: 'businessOwner' }, 'approved test results', null, 'Testing complete for Version ' + T.versionLabel(sys) + '; generating evidence report.');
        });
        ui().toast({
          tone: 'success',
          title: 'Testing approved',
          text: 'Generating evidence report with requirement coverage and test case evidence...'
        });
        if (ctx.jobs && ctx.jobs.defined('test.evidence')) {
          ctx.jobs.start(ctx.sys.id, 'test.evidence');
        }
        setTimeout(function () {
          ctx.nav.setView('evidence');
        }, 350);
        return true;
      });
    },
    'test-approve-evidence': function (ctx, el) {
      return ui().withApprovalLock(ctx, 'uatRelease', function () {
        var R = ui();
        commitSys(ctx, 'Approve test release', function (sys) {
          var by = ctx.user ? ctx.user.id : 'priya';
          if (ctx.lifecycle.approveAsPersonas) {
            ctx.lifecycle.approveAsPersonas(sys, 'uatRelease');
          } else {
            ctx.lifecycle.approve(sys, 'uatRelease', { by: by, role: 'businessOwner', comment: 'Approved evidence report.' });
          }
          var a = ctx.lifecycle.artifact(sys, 'art-evidence-report');
          if (a) {
            a.status = 'approved';
            a.approvedBy = (sys.gates && sys.gates.uatRelease && sys.gates.uatRelease.approvedBy) || by;
            a.approvedAt = Date.now();
          }
        });
        R.toast({
          tone: 'success',
          title: 'Evidence report approved',
          text: 'Test release approved. Preparing the user testing system...'
        });
        if (ctx.jobs && ctx.jobs.defined('uat.deploy')) {
          ctx.jobs.start(ctx.sys.id, 'uat.deploy');
        }
        if (typeof ctx.rerender === 'function') ctx.rerender();
        return true;
      });
    },
    'gate-approve': function (ctx, el) {
      var gk = (el && el.getAttribute && el.getAttribute('data-gate')) || 'uatRelease';
      if (gk === 'uatRelease') {
        return actions['test-approve-evidence'](ctx, el);
      }
      return ui().approveGate(ctx, gk);
    },
    'test-issue-approve': function (ctx) {
      commitSys(ctx, 'Approve fix', function (sys) {
        var i = sys.test.issue;
        i.status = 'fixing'; i.approvedAt = Date.now();
        AIAE.model.audit(sys, i.approvedAt, { type: 'human', id: ctx.user.id, role: 'businessOwner' }, 'approved fix', null, i.id + ': fix approved; re-test started.');
      });
      AIAE.jobs.start(ctx.sys.id, 'test.fix');
      ui().toast({ tone: 'info', title: 'Fix approved', text: 'Applying patch and re-testing all scenarios...' });
    },
    'test-issue-different': function (ctx) {
      if (ui().sheet && typeof ui().sheet.close === 'function') {
        try { ui().sheet.close(); } catch (e) {}
      }
      var s = st(ctx), iss = (C(ctx).issue || {});
      var fixOpt = (s.issue && s.issue.fixVersion) || 1;
      var issId = s.issue ? s.issue.id : 'ISSUE-01';
      var topic = issId + ' · ' + (iss.title || 'Failed scenario fix');
      var placeholder = 'For example: only accept Y and 1, not lower-case y…';
      var initialMsg = 'What should be different in the proposed fix for **' + issId + '** (' + (iss.title || 'Failed scenario') + ')?' +
        '\n\nCurrently, Fix Option ' + fixOpt + ' proposes updating `' + (iss.file || 'opt_in_gate.py') + '` to treat legacy opt-in formats as valid consent.' +
        '\n\nTell AIAE how you would like the fix logic, safety checks, or validation to differ (Option ' + (fixOpt + 1) + '). Nothing changes until you approve it.';
      var chips = [
        'Only accept Y and 1, reject lowercase y',
        'Strict boolean 1 and 0 only',
        'Log audit warning for legacy Y format',
        'Preserve original opt-in timestamps'
      ];

      if (AIAE.shell && AIAE.shell.openAsk) {
        AIAE.shell.openAsk(true, {
          mode: 'request-changes',
          stage: 'test',
          title: 'Ask for a different fix',
          topic: topic,
          placeholder: placeholder,
          initialMessage: initialMsg,
          chips: chips
        });
      } else {
        ui().requestChangesSheet(ctx, 'uatRelease', {
          title: 'Ask for a different fix',
          topic: topic,
          placeholder: placeholder,
          initialMessage: initialMsg,
          chips: chips
        });
      }
    },
    'test-issue-accept': function (ctx) {
      ui().modal.open({
        title: 'Accept without a fix?', size: 'sm', icon: 'flag',
        body: h`<p>The failed scenario stays failed and the evidence report shows your reason. Approvers see it before user testing.</p>${ui().textarea({ name: 'reason', label: 'Reason (required)', rows: 3, placeholder: 'Why it is safe to continue' })}`,
        primary: { label: 'Accept and continue' }, secondary: 'Cancel',
        onPrimary: function (data, d) {
          var reason = String(data.reason || '').trim();
          if (!reason) { var ta = d.querySelector('textarea'); if (ta) { ta.setAttribute('aria-invalid', 'true'); ta.focus(); } return false; }
          commitSys(ctx, 'Accept issue', function (sys) {
            var i = sys.test.issue;
            i.status = 'accepted'; i.acceptReason = reason; i.acceptedAt = Date.now();
            AIAE.lifecycle.setMilestone(sys, 'test', 'issuesResolved', 1);
            AIAE.lifecycle.setMilestone(sys, 'test', 'scenariosPassed', 1);
            AIAE.model.audit(sys, i.acceptedAt, { type: 'human', id: ctx.user.id, role: 'businessOwner' }, 'accepted issue', null, i.id + ' accepted without a fix. Reason: ' + reason);
          });
          ui().toast({ tone: 'info', text: 'Accepted. Your reason is logged.' });
          return true;
        }
      });
    },
    'test-request-changes': function (ctx) {
      var s = st(ctx);
      var curV = (s.evidence && s.evidence.version) || (ctx.sys.revision && ctx.sys.revision.working) || 1;
      var isRunning = ctx.view === 'running';
      var topic = isRunning ? ('Testing workspace · Version ' + curV) : ('Evidence report · Version ' + curV);
      var title = isRunning ? 'Request changes on Test Results' : 'Request changes on Evidence Report';
      var placeholder = isRunning ? 'Describe what needs to change in the test scenarios or results…' : 'Describe what needs to change in the evidence report or test results…';
      var initialMsg = isRunning ?
        'What changes would you like to request for the test scenarios or execution before generating the Evidence report? Describe any scenario, test case, safety rule, or threshold to adjust below.' :
        'What changes or additional evidence would you like before approving the release to User Testing? Describe any scenario, test case, safety rule, or threshold to adjust below.';
      var chips = [
        'Request additional boundary case checks',
        'Verify quiet hours contact window again',
        'Re-check language preference fallback',
        'Request another test run on fresh sample leads'
      ];
      if (AIAE.shell && AIAE.shell.openAsk) {
        AIAE.shell.openAsk(true, {
          mode: 'request-changes',
          gate: 'uatRelease',
          stage: 'test',
          title: title,
          topic: topic,
          placeholder: placeholder,
          initialMessage: initialMsg,
          chips: chips
        });
      } else {
        ui().requestChangesSheet(ctx, 'uatRelease', {
          title: title,
          topic: topic,
          placeholder: placeholder,
          initialMessage: initialMsg,
          chips: chips
        });
      }
    }
  };

  /* Job completion: toast and move on in place. */
  AIAE.bus.on('job', function (p) {
    if (!p || p.type !== 'done' || !AIAE.booted || AIAE.nav.page() !== 'test') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || ctx.sys.id !== p.sysId) return;
    var last = T.lastRun(ctx.sys);
    if (p.key === 'test.run' && last) {
      ui().toast({ tone: last.failed.length ? 'warning' : 'success', text: 'Testing finished: ' + last.passed + ' of ' + last.total + ' passed' });
      if (ctx.view === 'running') setTimeout(function () { ctx.nav.setView('running'); }, 150);
    } else if (p.key === 'test.fix' && last) {
      ui().toast({ tone: 'success', text: 'Re-test finished: ' + last.passed + ' of ' + last.total + ' passed' });
    } else if (p.key === 'test.final') {
      ui().toast({ tone: 'success', text: 'Final system tests passed.' });
      setTimeout(function () { ctx.nav.setView('final'); }, 150);
    } else if (p.key === 'test.evidence') {
      ui().toast({ tone: 'success', text: 'Evidence report ready for approval.' });
    }
  });

  AIAE.page('test', {
    stage: 'test', requiresSystem: true, layout: 'dashboard',
    views: {
      running: {
        title: function () { return 'Task tests'; },
        subtitle: function (ctx) {
          if (isRef()) { var rm = RM(ctx); return rm ? 'Independent testing of the sample candidate · ' + rm.scenarios.length + ' scenarios · ' + rm.total + ' approved cases, each with steps and a fixed expected result.' : 'Independent testing of the sample candidate.'; }
          var c = C(ctx);
          var totalCases = T.totalCases(ctx.sys, c);
          return T.total(ctx.sys, c) + ' requirement-linked scenarios · ' + totalCases + ' test cases with steps and expected results.';
        },
        status: function (ctx) { if (isRef()) return ctx.view === 'running' ? 'current' : 'available'; return running(ctx, 'test.run') ? 'current' : (T.lastRun(ctx.sys) ? 'done' : 'current'); },
        render: function (ctx) { return isRef() ? refRunning(ctx) : renderTestingWorkspace(ctx); }
      },
      final: {
        title: function () { return 'Final system testing'; },
        subtitle: function () { return isRef() ? 'Correction and retest, then the whole system tested together: regression, journeys, integrations, accessibility, security and recovery.' : 'When every task has passed, the whole system is tested together: regression, complete journeys, integrations, accessibility, security and recovery.'; },
        status: function (ctx) { if (isRef()) return ctx.view === 'final' ? 'current' : 'available'; return T.finalDone(ctx.sys) ? 'done' : (T.lastRun(ctx.sys) && !issueOpen(st(ctx)) ? 'current' : 'available'); },
        render: function (ctx) { return isRef() ? refFinal(ctx) : renderFinal(ctx); }
      },
      evidence: {
        title: function (ctx) { return isRef() ? 'Evidence report' : 'Evidence report · Version ' + ((ctx.sys.revision && ctx.sys.revision.working) || 1); },
        subtitle: function () { return isRef() ? 'Sample evidence, independent review and open items, then the handover link.' : 'Everything approvers need before user testing: requirement coverage, results, failed scenarios and fixes for the exact version tested.'; },
        status: function (ctx) { if (isRef()) return ctx.view === 'evidence' ? 'current' : 'available'; return ctx.sys.gates.uatRelease.status === 'approved' ? 'done' : (evidenceReady(st(ctx)) ? 'current' : 'available'); },
        render: function (ctx) { return isRef() ? refEvidence(ctx) : renderEvidence(ctx); }
      }
    },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'test'); },
    actions: actions
  });
})();
