/* AIAE Lead Nurturing — pages/test.js. Owner: package B6.
 * Test stage (S31–S34): running · results · issue · evidence. State lives in sys.test (data/test.js) and the jobs
 * test.run / test.fix / test.evidence. Every number on screen is derived from that state. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;
  var T = AIAE.testLib;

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

  /* ------------------------------------------------------------------ shared states */
  function simState(ctx, o) {
    if (ctx.sim === 'loading') return h`<div class="p-test-stack">${ui().skeleton({ kind: 'tiles', count: 4 })}${ui().skeleton({ kind: 'table', count: 6 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: o.illus || 'search', title: o.emptyTitle, body: o.emptyBody, boxed: true, actions: o.emptyActions || [] });
    if (ctx.sim === 'error') return ui().errorState({ title: o.errorTitle || "Test results didn't load", body: o.errorBody || 'The sandbox did not answer in time, so nothing is shown. Your results are saved. Try again.', retryAction: 'test-retry-sim' });
    return null;
  }
  function scStatusChip(status) {
    if (status === 'running') return ui().statusChip({ label: 'Running', tone: 'ai', spin: true });
    if (status === 'passed' || status === 'passed-live') return ui().statusChip('passed');
    if (status === 'failed') return ui().statusChip('failed');
    return ui().statusChip('queued');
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
    var left = 0;
    (j.steps || []).forEach(function (s, i) { if (i >= j.stepIndex) left += s.ms || 1000; });
    var secs = Math.max(1, Math.round(left / 1000));
    return 'about ' + secs + ' s left';
  }
  function scenarioRows(ctx, mode) {
    var c = C(ctx), s = st(ctx);
    var list = T.scenarios(ctx.sys, c);
    var lastGroup = -1;
    return h`<ol class="p-test-rows" aria-label="Scenarios in lead-journey order">${list.map(function (sc) {
      var status = mode === 'live' ? (T.liveStatus(ctx.sys, sc) || 'queued') : (s.results[sc.id] || 'queued');
      var groupHead = '';
      if (sc.group !== lastGroup) {
        lastGroup = sc.group;
        groupHead = h`<li class="p-test-rows__group"><span class="c-flow-num" data-n="${Math.min(sc.group + 1, 6)}" aria-hidden="true">${sc.group + 1}</span><span>${flowLabel(ctx, sc.flow)}</span><span class="u-subtle">· ${sc.groupLabel}</span></li>`;
      }
      var counter = status === 'queued' ? 'Waiting to run' : (status === 'running' ? 'Checking ' + T.leads(ctx.sys, c) + ' leads…' : counterOf(ctx, sc, status));
      return h`${groupHead}<li class="p-test-row" data-status="${status}">
        <span class="p-test-row__status">${scStatusChip(status)}</span>
        <span class="p-test-row__main"><span class="p-test-row__q">${sc.question}</span><span class="p-test-row__counter">${counter}</span></span>
        <span class="p-test-row__meta">${ui().reqChip(sc.req)}<span class="p-test-row__id">${sc.id}</span></span>
      </li>`;
    })}</ol>`;
  }
  function techLog(ctx, j) {
    var lines = [];
    var t0 = j.startedAt || Date.now();
    (j.steps || []).forEach(function (s, i) {
      if (s.status === 'pending') return;
      lines.push(U.fmtTime(t0 + i * 1000, ctx.sys.market).replace(' ' + marketTz(ctx), '') + '  ' + (s.status === 'done' ? 'OK   ' : s.status === 'running' ? 'RUN  ' : 'STOP ') + s.label + (s.detail ? ' (' + s.detail + ')' : ''));
    });
    if (!lines.length) lines.push('No log yet.');
    return h`<details class="p-test-log"><summary>${icon('terminal', { size: 16 })}<span>Technical log</span><span class="u-subtle">for engineers</span>${icon('chevron-down', { size: 14 })}</summary><pre class="p-test-log__pre">${lines.join('\n')}</pre></details>`;
  }
  function renderRunning(ctx) {
    var sim = simState(ctx, { emptyTitle: 'No scenarios to run yet', emptyBody: 'Test scenarios come from the approved build plan.', emptyActions: [{ label: 'Open the build plan', href: ctx.nav.href('plan', { sys: ctx.sys.id, view: 'tests' }), variant: 'secondary' }] });
    if (sim) return sim;
    var sys = ctx.sys, c = C(ctx), s = st(ctx);
    var total = T.total(sys, c);
    if (sys.gates.code.status !== 'approved') {
      return ui().emptyState({ illustration: 'locked', boxed: true, tour: 'scenario-progress', title: 'Build the system before testing', body: 'Testing starts after the code changes are reviewed and approved in the Build stage.', actions: [{ label: 'Go to Build', href: ctx.nav.stageHref(sys, 'build'), variant: 'primary', iconRight: 'arrow-right' }] });
    }
    var j = job(ctx, 'test.run');
    if (j.status === 'running') {
      var done = T.scenarios(sys, c).filter(function (x) { return T.liveStatus(sys, x) === 'passed-live'; }).length;
      var pct = total ? Math.round(done / total * 100) : 0;
      var cur = j.steps[j.stepIndex] || {};
      return h`<div class="p-test-stack">
        <section class="p-test-progress" data-tour="scenario-progress" aria-live="polite">
          <div class="p-test-progress__top">
            <div class="p-test-progress__tags">${versionTag(ctx)}${datasetTag(ctx)}</div>
            ${ui().button({ label: 'Cancel testing', variant: 'secondary', size: 'sm', icon: 'stop', action: 'cancel-job', data: { job: 'test.run' } })}
          </div>
          <div class="p-test-progress__body">
            <div class="p-test-progress__pct u-tabular">${pct}<small>%</small></div>
            <div class="p-test-progress__text">
              <span class="p-test-progress__count">${done} of ${total} scenarios done</span>
              <span class="p-test-progress__eta">${etaText(j)} · ${T.leads(sys, c)} leads per scenario</span>
            </div>
          </div>
          ${ui().progressBar(pct, { size: 8, tone: 'ai', label: 'Testing progress', autoTone: false })}
          <p class="p-test-progress__step">${ui().spinner({ ai: true })}<span>${cur.label || 'Starting…'}</span></p>
        </section>
        <section class="p-test-card" aria-labelledby="p-test-sc-h"><header class="p-test-card__head"><h2 id="p-test-sc-h">Scenarios</h2><span class="u-subtle">In lead-journey order · each one a plain question</span></header>${scenarioRows(ctx, 'live')}</section>
        ${techLog(ctx, j)}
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
            <div class="p-test-start__text"><h2>Ready to test ${T.versionLabel(sys).split(' · ')[0]}</h2><p>AIAE runs ${total} scenarios from the approved plan on ${T.leads(sys, c)} ${c.datasetLabel} in the test sandbox. Each scenario is a plain question with a live count. It takes about a minute.</p></div>
            ${ui().button({ label: stopped ? 'Run the tests again' : 'Start testing', variant: 'primary', size: 'lg', icon: 'play', action: 'test-start' })}
          </div>
        </section>
        <section class="p-test-card"><header class="p-test-card__head"><h2>Scenarios to run</h2><span class="u-subtle">${total} scenarios · ${(c.groups || []).length} requirements</span></header>${scenarioRows(ctx, 'idle')}</section>
      </div>`;
    }
    return h`<div class="p-test-stack">
      ${ui().banner({ tone: last.failed.length ? 'warning' : 'success', title: 'Testing finished: ' + last.passed + ' of ' + last.total + ' passed', body: 'Run ' + last.n + ' · ' + U.fmtDateTime(last.at, sys.market) + ' · ' + last.leads + ' ' + c.datasetLabel + '.', actions: [{ label: 'See results', variant: 'primary', href: href(ctx, 'results'), iconRight: 'arrow-right' }] })}
      <section class="p-test-progress p-test-progress--done" data-tour="scenario-progress">
        <div class="p-test-progress__top"><div class="p-test-progress__tags">${versionTag(ctx)}${datasetTag(ctx)}</div>${ui().button({ label: 'Re-run tests', variant: 'secondary', size: 'sm', icon: 'refresh', action: 'test-rerun' })}</div>
        <div class="p-test-progress__body"><div class="p-test-progress__pct u-tabular">100<small>%</small></div><div class="p-test-progress__text"><span class="p-test-progress__count">${last.total} of ${last.total} scenarios run</span><span class="p-test-progress__eta">${last.passed} passed · ${last.failed.length} failed</span></div></div>
        ${ui().progressBar(100, { size: 8, label: 'Testing progress' })}
      </section>
      <section class="p-test-card"><header class="p-test-card__head"><h2>Scenarios</h2><span class="u-subtle">Latest run</span></header>${scenarioRows(ctx, 'final')}</section>
      ${techLog(ctx, j.steps && j.steps.length ? j : { steps: [], startedAt: last.at })}
    </div>`;
  }

  /* ================================================================== S32 results */
  function kpis(ctx) {
    var c = C(ctx), last = T.lastRun(ctx.sys);
    var tiles = [ui().kpiTile({ label: 'Scenarios passed', value: last.passed + '/' + last.total, hint: last.failed.length ? U.plural(last.failed.length, 'scenario') + ' failed' : 'Every scenario passed' }),
      ui().kpiTile({ label: 'Leads tested', value: String(last.leads), hint: 'Sample data only' })];
    (c.kpis || []).forEach(function (k) { tiles.push(ui().kpiTile({ label: k.label, value: k.value, hint: k.hint })); });
    return h`<div class="p-test-kpis">${tiles}</div>`;
  }
  function resultsTable(ctx) {
    var c = C(ctx), s = st(ctx);
    var list = T.scenarios(ctx.sys, c);
    var filter = ['passed', 'failed', 'issues'].indexOf(ctx.params.filter) !== -1 ? ctx.params.filter : 'all';
    var issueSc = s.issue ? (c.issue || {}).scenario : null;
    var counts = { all: list.length, passed: 0, failed: 0, issues: 0 };
    list.forEach(function (x) { var r = s.results[x.id]; if (r === 'passed') counts.passed++; if (r === 'failed') counts.failed++; if (x.id === issueSc) counts.issues++; });
    var rows = list.filter(function (x) {
      var r = s.results[x.id];
      if (filter === 'passed') return r === 'passed';
      if (filter === 'failed') return r === 'failed';
      if (filter === 'issues') return x.id === issueSc;
      return true;
    });
    /* The shared table component reads a row's `group` field as a group heading and then renders only that number
       (1, 1, 1, 2, 2, 2 ...). Group 0 is falsy, so only the first 3 rows looked right. Pass rows without `group`. */
    rows = rows.map(function (x) { var r = Object.assign({}, x); r.groupIndex = r.group; delete r.group; return r; });
    var tabs = ui().tabs({ id: 'p-test-filter', label: 'Filter results', active: filter, items: [
      { key: 'all', label: 'All', count: counts.all, href: href(ctx, 'results', { filter: null }) },
      { key: 'passed', label: 'Passed', count: counts.passed, href: href(ctx, 'results', { filter: 'passed' }) },
      { key: 'failed', label: 'Failed', count: counts.failed, href: href(ctx, 'results', { filter: 'failed' }) },
      { key: 'issues', label: 'Issues', count: counts.issues, href: href(ctx, 'results', { filter: 'issues' }) }
    ] });
    var table = ui().table({
      caption: 'Results by scenario', captionHidden: true, rowKey: 'id', className: 'p-test-table',
      empty: filter === 'failed' ? 'No failed scenarios in the latest run.' : 'Nothing matches this filter.',
      columns: [
        { key: 'question', label: 'Scenario', render: function (r) { return h`<span class="p-test-table__q">${r.question}</span><span class="p-test-table__id">${r.id}${r.groupLabel ? ' · ' + r.groupLabel : ''}</span>`; } },
        { key: 'req', label: 'Requirement', render: function (r) { return ui().reqChip(r.req); } },
        { key: 'expected', label: 'Expected', className: 'p-test-table__muted' },
        { key: 'observed', label: 'Observed', render: function (r) { return observedOf(ctx, r, s.results[r.id]); } },
        { key: 'ev', label: 'Evidence', render: function (r) { return ui().button({ label: 'View', variant: 'tertiary', size: 'sm', icon: 'eye', action: 'test-evidence-drawer', data: { sc: r.id }, ariaLabel: 'View evidence for ' + r.id }); } },
        { key: 'status', label: 'Status', render: function (r) { return scStatusChip(s.results[r.id]); } }
      ],
      rows: rows
    });
    return h`<section class="p-test-card" data-tour="results-table" aria-labelledby="p-test-res-h"><header class="p-test-card__head"><h2 id="p-test-res-h">Results by scenario</h2><span class="u-subtle">Expected against observed, on the same sample leads</span></header>${tabs}${table}</section>`;
  }
  function issuesPanel(ctx) {
    var s = st(ctx), c = C(ctx);
    if (!s.issue) return h`<section class="p-test-card p-test-issues"><header class="p-test-card__head"><h2>Issues</h2></header><p class="u-muted">No issues found in this run.</p></section>`;
    var iss = c.issue || {};
    var stat = s.issue.status === 'resolved' ? ui().statusChip('resolved') : s.issue.status === 'accepted' ? ui().statusChip({ label: 'Accepted', tone: 'neutral' }) : s.issue.status === 'fixing' && running(ctx, 'test.fix') ? ui().statusChip({ label: 'Re-testing', tone: 'ai', spin: true }) : ui().statusChip({ label: 'Needs your decision', tone: 'warning' });
    return h`<section class="p-test-card p-test-issues" aria-labelledby="p-test-iss-h"><header class="p-test-card__head"><h2 id="p-test-iss-h">Issues</h2><span class="u-subtle">1 found</span></header>
      <a class="p-test-issue-row" href="${href(ctx, 'issue')}">
        <span class="p-test-issue-row__icon" aria-hidden="true">${icon(s.issue.status === 'resolved' ? 'check-circle' : 'alert-triangle', { size: 18 })}</span>
        <span class="p-test-issue-row__main"><span class="p-test-issue-row__title">${s.issue.id} · ${iss.title}</span><span class="p-test-issue-row__meta">${iss.severity} · ${U.plural(iss.leads, 'lead')} · ${iss.scenario} · ${iss.source}</span></span>
        ${ui().reqChip(iss.req)}${stat}<span class="p-test-issue-row__go">Review${icon('chevron-right', { size: 14 })}</span>
      </a></section>`;
  }
  function renderResults(ctx) {
    var sim = simState(ctx, { emptyTitle: 'No results yet', emptyBody: 'Results appear here when the first test run finishes.', emptyActions: [{ label: 'Go to testing', href: href(ctx, 'running'), variant: 'primary' }] });
    if (sim) return sim;
    var s = st(ctx), last = T.lastRun(ctx.sys);
    if (!last) {
      return ui().emptyState({ illustration: 'search', boxed: true, tour: 'verdict', title: 'No results yet', body: running(ctx, 'test.run') ? 'Testing is running. Results appear here when it finishes.' : 'Run the tests to see results for ' + T.versionLabel(ctx.sys) + '.', actions: [{ label: running(ctx, 'test.run') ? 'Watch testing' : 'Go to testing', href: href(ctx, 'running'), variant: 'primary' }] });
    }
    var verdict;
    if (issueOpen(s)) {
      var fixing = running(ctx, 'test.fix');
      verdict = ui().banner({ tone: 'warning', tour: 'verdict', title: '1 issue needs your decision', body: last.passed + ' of ' + last.total + ' scenarios passed. ' + (fixing ? 'AIAE is applying the approved fix and re-testing.' : 'Decide on ' + s.issue.id + ' before the evidence report is created.'), actions: [{ label: 'Review the issue', variant: 'primary', href: href(ctx, 'issue'), iconRight: 'arrow-right' }] });
    } else {
      var accepted = s.issue && s.issue.status === 'accepted';
      var title = last.failed.length ? (last.passed + ' of ' + last.total + ' passed · issue accepted') : 'All ' + last.total + ' scenarios passed';
      var act = running(ctx, 'test.evidence') ? { label: 'Writing the evidence report…', variant: 'primary', loading: true } : (evidenceReady(s) ? { label: 'Open the evidence report', variant: 'primary', href: href(ctx, 'evidence'), iconRight: 'arrow-right' } : { label: 'Create evidence report', variant: 'primary', icon: 'file-text', action: 'test-create-evidence' });
      verdict = ui().banner({ tone: accepted ? 'info' : 'success', tour: 'verdict', title: title, body: (s.issue && s.issue.status === 'resolved' ? s.issue.id + ' was fixed and re-tested. ' : '') + 'No opt-in, quiet-hour or follow-up limit breaches. Next: the evidence report for approvers.', actions: [act] });
    }
    return h`<div class="p-test-stack">${verdict}${kpis(ctx)}${issuesPanel(ctx)}${resultsTable(ctx)}</div>`;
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
  function diffBlock(iss) {
    return h`<details class="p-test-diff"><summary>${icon('code', { size: 16 })}<span>Show the code change</span><span class="p-test-diff__file">${iss.file}</span>${icon('chevron-down', { size: 14 })}</summary>
      <pre class="p-test-diff__pre">${(iss.diff || []).map(function (l) { return h`<span class="p-test-diff__line" data-op="${l[0] === '+' ? 'add' : l[0] === '-' ? 'del' : 'ctx'}"><span class="p-test-diff__op" aria-hidden="true">${l[0]}</span>${l[1]}${'\n'}</span>`; })}</pre></details>`;
  }
  function decisionBar(ctx) {
    var s = st(ctx), i = s.issue;
    var fixing = running(ctx, 'test.fix');
    var summary, acts = [];
    if (i.status === 'resolved') {
      summary = h`<span class="c-gatebar__tile p-test-tile--ok" aria-hidden="true">${icon('check-circle')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Resolved: all ${T.total(ctx.sys, C(ctx))} scenarios passed</span><span class="c-gatebar__sub">Fix approved by ${ctx.user ? ctx.user.name : 'you'} · re-tested ${U.fmtDateTime(i.retestedAt, ctx.sys.market)}</span></div>`;
      acts.push(ui().button({ label: 'Back to results', variant: 'primary', href: href(ctx, 'results'), iconRight: 'arrow-right' }));
    } else if (i.status === 'accepted') {
      summary = h`<span class="c-gatebar__tile" aria-hidden="true">${icon('flag')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Accepted without a fix</span><span class="c-gatebar__sub">Your reason is logged and shown in the evidence report.</span></div>`;
      acts.push(ui().button({ label: 'Back to results', variant: 'primary', href: href(ctx, 'results'), iconRight: 'arrow-right' }));
    } else if (fixing) {
      var j = job(ctx, 'test.fix');
      summary = h`<span class="c-gatebar__tile p-test-tile--ai" aria-hidden="true">${ui().spinner({ ai: true })}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Re-testing after your approval · ${j.progress}%</span><span class="c-gatebar__sub">${(j.steps[j.stepIndex] || {}).label}</span></div>`;
      acts.push(ui().button({ label: 'Approve fix and re-test', variant: 'primary', icon: 'check', disabled: true, disabledReason: 'The re-test is running.' }));
    } else {
      summary = h`<span class="c-gatebar__tile" aria-hidden="true">${icon('user-check')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Your decision</span><span class="c-gatebar__sub">Approving applies the fix and re-runs every scenario. Nothing changes until you decide.</span></div>`;
      acts.push(ui().button({ label: 'Accept and continue', variant: 'tertiary', action: 'test-issue-accept' }));
      acts.push(ui().button({ label: 'Ask for a different fix', variant: 'secondary', icon: 'comment', action: 'test-issue-different' }));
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
        <section class="p-test-card p-test-sec p-test-sec--ai"><h2>Proposed fix${i.fixVersion > 1 ? h` <span class="u-subtle">· option ${i.fixVersion}</span>` : ''}</h2><p>${iss.fix}</p>
          ${lastReq ? h`<p class="p-test-note">${icon('comment', { size: 14 })}<span>You asked: “${lastReq.text}”. AIAE revised the proposal to keep the same safety checks.</span></p>` : ''}
          ${diffBlock(iss)}</section>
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
      { label: 'Every scenario passed or was accepted', ok: !!last && (!last.failed.length || (s.issue && s.issue.status === 'accepted')), href: href(ctx, 'results') },
      { label: 'No open issues', ok: !issueOpen(s), href: href(ctx, 'issue') }
    ];
  }
  function toc() {
    var items = [['ev-summary', 'Summary'], ['ev-coverage', 'Coverage'], ['ev-evidence', 'Evidence'], ['ev-issues', 'Issues'], ['ev-signoff', 'Sign-off'], ['ev-environment', 'Environment']];
    return h`<nav class="p-test-toc" data-tour="evidence-toc" aria-label="In this report"><p class="p-test-toc__title">In this report</p><ol>${items.map(function (x, i) { return h`<li><a href="#${x[0]}"><span class="p-test-toc__n">${i + 1}</span>${x[1]}</a></li>`; })}</ol></nav>`;
  }
  function evidenceDoc(ctx) {
    var sys = ctx.sys, c = C(ctx), s = st(ctx), last = T.lastRun(sys), iss = c.issue || {};
    var reqs = reqsOf(ctx);
    var covered = reqs.filter(function (r) { return r.scenarios.every(function (x) { return x.status === 'passed'; }); }).length;
    var reasons = [
      last.passed + ' of ' + last.total + ' scenarios passed on ' + last.leads + ' ' + c.datasetLabel + '.',
      covered + ' of ' + reqs.length + ' requirements are covered by passing scenarios.',
      s.issue ? (s.issue.status === 'resolved' ? s.issue.id + ' was fixed and re-tested; no issues are open.' : s.issue.id + ' was accepted without a fix; the reason is logged.') : 'No issues were found.'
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
        <div class="p-test-kpis p-test-kpis--4">${ui().kpiTile({ label: 'Scenarios passed', value: last.passed + '/' + last.total, hint: 'Latest run' })}${ui().kpiTile({ label: 'Requirements', value: covered + '/' + reqs.length, hint: 'Covered by passing scenarios' })}${ui().kpiTile({ label: 'Open issues', value: String(issueOpen(s) ? 1 : 0), hint: issueOpen(s) ? 'Needs a decision' : 'Nothing waiting' })}${ui().kpiTile({ label: 'Leads tested', value: String(last.leads), hint: 'Sample data only' })}</div>
        <p class="p-test-note">${icon('info', { size: 14 })}<span>${c.rules}</span></p>
      </section>
      <section id="ev-coverage" class="p-test-doc__sec"><h3>Coverage</h3><p class="u-muted">Every requirement, the scenarios that prove it and the result.</p>
        ${ui().table({ caption: 'Requirement coverage', captionHidden: true, className: 'p-test-cov', columns: [
          { key: 'id', label: 'Requirement', render: function (r) { return h`${ui().reqChip(r.id)}<span class="p-test-cov__title">${r.title}</span>`; } },
          { key: 'sc', label: 'Scenarios', render: function (r) { return h`<span class="p-test-cov__scs">${r.scenarios.map(function (x) { return h`<span class="p-test-sc" data-status="${x.status}">${x.id}</span>`; })}</span>`; } },
          { key: 'res', label: 'Result', render: function (r) { return r.scenarios.every(function (x) { return x.status === 'passed'; }) ? ui().statusChip('passed') : ui().statusChip({ label: 'Accepted risk', tone: 'warning' }); } }
        ], rows: reqs })}
      </section>
      <section id="ev-evidence" class="p-test-doc__sec"><h3>Evidence</h3><p class="u-muted">What each scenario expected and what the sandbox recorded.</p>
        ${reqs.map(function (r, i) {
          var list = T.scenarios(sys, c).filter(function (x) { return x.req === r.id; });
          return h`<details class="p-test-acc"${i === 0 ? U.raw(' open') : ''}><summary>${ui().reqChip(r.id)}<span class="p-test-acc__title">${r.title}</span><span class="u-subtle">${U.plural(list.length, 'scenario')}</span>${icon('chevron-down', { size: 14 })}</summary>
            <ul class="p-test-acc__list">${list.map(function (x) { return h`<li><span class="p-test-acc__q"><strong>${x.id}</strong> ${x.question}</span><span class="p-test-acc__row"><span class="u-subtle">Expected</span>${x.expected}</span><span class="p-test-acc__row"><span class="u-subtle">Observed</span>${observedOf(ctx, x, s.results[x.id])}</span></li>`; })}</ul></details>`;
        })}
      </section>
      <section id="ev-issues" class="p-test-doc__sec"><h3>Issues</h3>
        ${s.issue ? h`<div class="p-test-evissue"><div class="p-test-evissue__head">${ui().tag({ label: s.issue.id, icon: 'flag' })}<strong>${iss.title}</strong>${s.issue.status === 'resolved' ? ui().statusChip('resolved') : ui().statusChip({ label: 'Accepted', tone: 'warning' })}</div>
          ${ui().dl([{ label: 'Found', value: iss.scenario + ' · ' + U.fmtDateTime(s.issue.detectedAt, sys.market) }, { label: 'Cause', value: iss.why }, s.issue.status === 'resolved' ? { label: 'Fix', value: iss.fix } : { label: 'Reason accepted', value: s.issue.acceptReason }, { label: 'Re-test evidence', value: retest ? retest.passed + ' of ' + retest.total + ' scenarios passed · ' + iss.leads + ' targeted cases passed · ' + U.fmtDateTime(retest.at, sys.market) : 'Not re-tested (accepted)' }])}</div>` : h`<p class="u-muted">No issues were found.</p>`}
      </section>
      <section id="ev-signoff" class="p-test-doc__sec"><h3>Sign-off</h3><p class="u-muted">The test release needs both approvals before user testing starts.</p><ul class="p-test-signs">${signoff}</ul></section>
      <section id="ev-environment" class="p-test-doc__sec"><h3>Environment</h3>
        <details class="p-test-acc"><summary>${icon('server', { size: 16 })}<span class="p-test-acc__title">Sandbox, data and safety rules</span>${icon('chevron-down', { size: 14 })}</summary><div class="p-test-acc__body">${ui().dl((c.environment || []).concat([{ label: 'Safety rules', value: (c.safety || []).join(' · ') }]))}</div></details>
      </section>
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
        { label: 'No open issues', ok: !issueOpen(s) },
        { label: 'Evidence report created', ok: evidenceReady(s) }
      ],
      approveConfirm: { body: 'You approve the test release as Business Owner. ' + person(sys.approvers.uatTech) + ' (Technical UAT approver) is asked to approve next.', startsNext: [person(sys.approvers.uatTech) + ' reviews this evidence report and approves.', 'User testing unlocks: AIAE sets up a test app with sample data.'] }
    });
    var approved = g.status === 'approved';
    return h`<aside class="p-test-evrail" aria-label="Approval">
      <div class="p-test-card"><header class="p-test-card__head"><h2>Approval</h2></header>
        <p class="u-muted p-test-evrail__lead">${approved ? 'The test release is approved. User testing is unlocked.' : 'Business Owner and Technical UAT approver approve the test release.'}</p>
        ${bar}
        ${approved ? ui().button({ label: 'Release to user testing', variant: 'primary', block: true, href: ctx.nav.href('uat', { sys: sys.id, view: 'release' }), iconRight: 'arrow-right' }) : ''}
      </div>
      <div class="p-test-card">${ui().button({ label: 'Download summary (.txt)', variant: 'secondary', block: true, icon: 'download', action: 'test-download' })}<p class="u-subtle p-test-evrail__meta">Version ${s.evidence.version || 1} · ${T.leads(sys, C(ctx))} sample leads</p></div>
    </aside>`;
  }
  function renderEvidence(ctx) {
    var sim = simState(ctx, { illus: 'documents', emptyTitle: 'No evidence report yet', emptyBody: 'AIAE writes it after every scenario passes.', emptyActions: [{ label: 'Go to results', href: href(ctx, 'results'), variant: 'primary' }] });
    if (sim) return sim;
    var s = st(ctx);
    if (running(ctx, 'test.evidence')) {
      return h`<div class="p-test-narrow">${ui().agentCard({ job: job(ctx, 'test.evidence'), agent: 'testing', description: 'Writing the evidence report for ' + T.versionLabel(ctx.sys), cancelAction: 'cancel-job', jobKey: 'test.evidence' })}</div>`;
    }
    if (!evidenceReady(s)) {
      var missing = missingForEvidence(ctx);
      var ready = missing.every(function (m) { return m.ok; });
      if (!ready) {
        return ui().emptyState({ illustration: 'documents', boxed: true, title: 'The evidence report is not ready yet', body: 'AIAE writes it when these are done:', list: missing.map(function (m) { return { label: m.label, ok: m.ok }; }), actions: [{ label: issueOpen(s) ? 'Review the issue' : 'Go to results', variant: 'primary', href: href(ctx, issueOpen(s) ? 'issue' : 'results') }] });
      }
      return ui().emptyState({ illustration: 'documents', boxed: true, title: 'Create the evidence report', body: 'Everything approvers need before user testing: requirement coverage, results, issues and how they were fixed, for ' + T.versionLabel(ctx.sys) + '.', list: missing.map(function (m) { return { label: m.label, ok: m.ok }; }), actions: [{ label: 'Create evidence report', variant: 'primary', icon: 'file-text', action: 'test-create-evidence' }] });
    }
    return h`<div class="p-test-evidence">${toc()}${evidenceDoc(ctx)}${evidenceRail(ctx)}</div>`;
  }

  /* ================================================================== actions */
  function commitSys(ctx, label, fn) { return ctx.store.commit(label, function (state) { return fn(state.systems[ctx.sys.id]); }); }
  function startRun(ctx) { AIAE.jobs.start(ctx.sys.id, 'test.run'); }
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
      U.fmtTime(at + 4000, ctx.sys.market) + '  ' + sc.id + '  rule=' + sc.req + '  version=1  ' + counterOf(ctx, sc, status),
      U.fmtTime(at + 6000, ctx.sys.market) + '  ' + sc.id + '  result=' + (failed ? 'FAILED' : 'PASSED')
    ];
    ui().sheet.open({
      title: sc.id + ' evidence', description: sc.question, width: 560,
      body: h`<div class="p-test-drawer">
        <div class="p-test-drawer__chips">${ui().reqChip(sc.req)}${scStatusChip(status)}</div>
        ${ui().dl([{ label: 'Expected', value: sc.expected }, { label: 'Observed', value: observedOf(ctx, sc, status) }, { label: 'Count', value: counterOf(ctx, sc, status) }])}
        <h3 class="p-test-drawer__h">Sample leads</h3>
        ${ui().table({ caption: 'Sample leads', captionHidden: true, compact: true, columns: [{ key: 'id', label: 'Lead', mono: true }, { key: 'name', label: 'Name' }, { key: 'decision', label: 'Decision' }, { key: 'status', label: 'Result', render: function (r) { return scStatusChip(r.status); } }], rows: leads })}
        <h3 class="p-test-drawer__h">Log excerpt</h3><pre class="p-test-log__pre">${log.join('\n')}</pre>
      </div>`,
      secondary: 'Close'
    });
  }
  function downloadText(ctx) {
    var sys = ctx.sys, c = C(ctx), s = st(ctx), last = T.lastRun(sys);
    var lines = ['AIAE Lead Nurturing · Evidence report · Version ' + ((s.evidence && s.evidence.version) || 1), sys.name, 'Sample data only. Nothing connects to MetLife systems or customers.', ''];
    if (last) lines.push('Result: ' + last.passed + ' of ' + last.total + ' scenarios passed on ' + last.leads + ' ' + c.datasetLabel + '.');
    if (s.issue) lines.push(s.issue.id + ' (' + (c.issue || {}).title + '): ' + s.issue.status + '.');
    lines.push('', 'Scenarios:');
    T.scenarios(sys, c).forEach(function (x) { lines.push(x.id + '  ' + x.req + '  ' + (s.results[x.id] || 'not run') + '  ' + x.question); });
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
    'test-start': function (ctx) { startRun(ctx); },
    'test-rerun': function (ctx) {
      return ui().confirm({ title: 'Re-run all tests?', body: 'AIAE runs every scenario again on the same sample leads. The current results stay until the new run finishes.', confirmLabel: 'Re-run tests' }).then(function (ok) {
        if (!ok) return;
        startRun(ctx);
        ctx.nav.setView('running');
      });
    },
    'test-evidence-drawer': function (ctx, el) { evidenceDrawer(ctx, el.dataset.sc); },
    'test-create-evidence': function (ctx) { AIAE.jobs.start(ctx.sys.id, 'test.evidence'); ctx.nav.setView('evidence'); },
    'test-download': function (ctx) { downloadText(ctx); },
    'test-issue-approve': function (ctx) {
      var c = C(ctx), iss = c.issue || {};
      return ui().confirm({ title: 'Approve the fix and re-test?', body: 'AIAE changes ' + iss.file + ', runs ' + iss.leads + ' targeted cases, then all ' + T.total(ctx.sys, c) + ' scenarios again.', impact: iss.safety, impactTitle: 'Safety checks that stay in place', confirmLabel: 'Approve fix and re-test', confirmIcon: 'check' }).then(function (ok) {
        if (!ok) return;
        commitSys(ctx, 'Approve fix', function (sys) {
          var i = sys.test.issue;
          i.status = 'fixing'; i.approvedAt = Date.now();
          AIAE.model.audit(sys, i.approvedAt, { type: 'human', id: ctx.user.id, role: 'businessOwner' }, 'approved fix', null, i.id + ': fix approved; re-test started.');
        });
        AIAE.jobs.start(ctx.sys.id, 'test.fix');
      });
    },
    'test-issue-different': function (ctx) {
      ui().sheet.open({
        title: 'Ask for a different fix', description: 'Say what should be different. AIAE proposes another fix; nothing changes until you approve it.', width: 480,
        body: h`<div class="c-form-stack">${ui().textarea({ name: 'text', label: 'What should be different?', rows: 4, placeholder: 'For example: only accept Y and 1, not lower-case y' })}</div>`,
        primary: { label: 'Send to AIAE', icon: 'send' }, secondary: 'Cancel',
        onPrimary: function (data, d) {
          var text = String(data.text || '').trim();
          if (!text) { var ta = d.querySelector('textarea'); if (ta) { ta.setAttribute('aria-invalid', 'true'); ta.focus(); } return false; }
          commitSys(ctx, 'Ask for a different fix', function (sys) {
            var i = sys.test.issue;
            i.requests = i.requests || [];
            i.requests.push({ text: text, at: Date.now(), by: ctx.user.id });
            i.fixVersion = (i.fixVersion || 1) + 1;
            i.proposedAt = Date.now();
            AIAE.model.audit(sys, Date.now(), { type: 'human', id: ctx.user.id }, 'asked for a different fix', null, i.id + ': ' + text);
          });
          ui().toast({ tone: 'ai', title: 'AIAE revised the fix', text: 'Check fix option ' + (st(ctx).issue.fixVersion) + ', then approve it.' });
          return true;
        }
      });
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
      if (ctx.view === 'running') ctx.nav.setView('results');
    } else if (p.key === 'test.fix' && last) {
      ui().toast({ tone: 'success', text: 'Re-test finished: ' + last.passed + ' of ' + last.total + ' passed' });
    } else if (p.key === 'test.evidence') {
      ui().toast({ tone: 'success', text: 'Evidence report ready for approval.' });
    }
  });

  AIAE.page('test', {
    stage: 'test', requiresSystem: true, layout: 'dashboard',
    views: {
      running: {
        title: function () { return 'Testing in the sandbox'; },
        subtitle: function (ctx) { var c = C(ctx); return 'Running ' + T.total(ctx.sys, c) + ' scenarios on ' + T.leads(ctx.sys, c) + ' ' + c.datasetLabel + '. No customer data is used and no emails are sent.'; },
        status: function (ctx) { return running(ctx, 'test.run') ? 'current' : (T.lastRun(ctx.sys) ? 'done' : 'current'); },
        render: renderRunning
      },
      results: {
        title: function () { return 'Test results'; },
        subtitle: function (ctx) {
          var s = st(ctx), last = T.lastRun(ctx.sys);
          if (!last) return 'Results appear here when testing finishes.';
          if (issueOpen(s)) return last.passed + ' of ' + last.total + ' scenarios passed. One issue needs your decision before the evidence report.';
          return last.passed + ' of ' + last.total + ' scenarios passed on ' + last.leads + ' sample leads.';
        },
        headerActions: function (ctx) { return T.lastRun(ctx.sys) && !running(ctx, 'test.run') ? ui().button({ label: 'Re-run tests', variant: 'secondary', icon: 'refresh', action: 'test-rerun' }) : null; },
        status: function (ctx) { return T.lastRun(ctx.sys) ? (issueOpen(st(ctx)) ? 'available' : 'done') : 'available'; },
        render: renderResults
      },
      issue: {
        title: function (ctx) { var s = st(ctx); return s.issue ? (C(ctx).issue || {}).title : 'Issues'; },
        subtitle: function (ctx) {
          var s = st(ctx);
          if (!s.issue) return 'Failed scenarios become issues for a person to decide.';
          if (s.issue.status === 'resolved') return 'Fixed and re-tested. All scenarios passed.';
          if (s.issue.status === 'accepted') return 'Accepted without a fix. Your reason is logged in the evidence report.';
          if (running(ctx, 'test.fix')) return 'You approved the fix. AIAE is re-running every scenario on the same sample leads.';
          return 'AIAE has a fix ready and will re-run all ' + T.total(ctx.sys, C(ctx)) + ' scenarios once you approve.';
        },
        status: function (ctx) { var s = st(ctx); return s.issue && (s.issue.status === 'resolved' || s.issue.status === 'accepted') ? 'done' : 'available'; },
        render: renderIssue
      },
      evidence: {
        title: function (ctx) { return 'Evidence report · Version ' + ((ctx.sys.revision && ctx.sys.revision.working) || 1); },
        subtitle: function () { return 'Everything approvers need before user testing: requirement coverage, results, issues and how they were fixed, for the exact version tested.'; },
        status: function (ctx) { return ctx.sys.gates.uatRelease.status === 'approved' ? 'done' : (evidenceReady(st(ctx)) ? 'current' : 'available'); },
        render: renderEvidence
      }
    },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'test'); },
    actions: actions
  });
})();