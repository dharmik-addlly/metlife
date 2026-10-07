/* AIAE Lead Nurturing — pages/uat.js. Owner: package B6.
 * User testing stage (S35–S36): release (Review evidence → Approve → Set up → Invite testers) and testing
 * (Test app · Scenarios · Issues + sign-off panel). State: sys.uat (data/uat.js), jobs uat.deploy / uat.fix, gate 'uat'. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;
  var UL = AIAE.uatLib;
  var T = AIAE.testLib;

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function C(ctx) { return UL.content(ctx.sys); }
  function u(ctx) { return ctx.sys.uat || { deployed: false, invited: [], scenarios: {}, issues: [] }; }
  function running(ctx, key) { return AIAE.jobs.isRunning(ctx.sys, key); }
  function job(ctx, key) { return AIAE.jobs.get(ctx.sys, key); }
  function href(ctx, view, extra) { return ctx.nav.href('uat', Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function pname(id) { var p = AIAE.person(id); return p ? p.name : 'Tester'; }
  function versionNo(ctx) { return (ctx.sys.revision && ctx.sys.revision.working) || 1; }
  function appHref(ctx, screen) {
    var p = { sys: ctx.sys.id, v: UL.protoVersion(ctx.sys), mode: 'uat' };
    if (screen) p.screen = screen;
    return ctx.nav.href('prototype', p);
  }
  function commitSys(ctx, label, fn) { return ctx.store.commit(label, function (state) { return fn(state.systems[ctx.sys.id]); }); }
  function simState(ctx, o) {
    if (ctx.sim === 'loading') return h`<div class="p-uat-stack">${ui().skeleton({ kind: 'tiles', count: 3 })}${ui().skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: o.illus || 'search', boxed: true, title: o.emptyTitle, body: o.emptyBody, actions: o.emptyActions || [] });
    if (ctx.sim === 'error') return ui().errorState({ title: o.errorTitle || "User testing didn't load", body: 'The test app did not answer in time, so nothing is shown. Your results are saved. Try again.', retryAction: 'uat-retry-sim' });
    return null;
  }
  function stagePct(ctx) { var i = ctx.lifecycle.stage(ctx.sys, 'uat'); return i.status === 'done' ? 100 : i.pct; }

  /* ================================================================== S35 release */
  function releaseSteps(ctx) {
    var x = u(ctx), approved = ctx.sys.gates.uatRelease.status === 'approved';
    var deploying = running(ctx, 'uat.deploy');
    return [
      { key: 'evidence', label: 'Review evidence', status: approved ? 'done' : 'current' },
      { key: 'approve', label: 'Approve', status: approved ? 'done' : 'upcoming' },
      { key: 'setup', label: 'Set up', status: x.deployed ? 'done' : (approved ? (deploying ? 'ai' : 'current') : 'upcoming') },
      { key: 'invite', label: 'Invite testers', status: x.invited.length ? 'done' : (x.deployed ? 'current' : 'upcoming') }
    ];
  }
  function stepCard(n, title, status, body, o) {
    o = o || {};
    var chip = status === 'done' ? ui().statusChip('done') : status === 'running' ? ui().statusChip({ label: 'AIAE working', tone: 'ai', spin: true }) : status === 'current' ? ui().statusChip({ label: 'Your next step', tone: 'info' }) : ui().statusChip('not-started', { label: 'Not started' });
    var head = h`<span class="p-uat-step__n" aria-hidden="true">${status === 'done' ? icon('check', { size: 14 }) : n}</span><h2 id="p-uat-step-${n}">${title}</h2>${o.summary && status === 'done' ? h`<span class="p-uat-step__sum">${o.summary}</span>` : ''}${chip}${o.end || ''}`;
    if (o.collapsible && status === 'done') {
      return h`<details class="p-uat-step p-uat-step--fold" data-status="${status}"><summary class="p-uat-step__head">${head}${icon('chevron-down', { size: 16 })}</summary>
        <div class="p-uat-step__body">${body}</div></details>`;
    }
    return h`<section class="p-uat-step" data-status="${status}" aria-labelledby="p-uat-step-${n}">
      <header class="p-uat-step__head">${head}</header>
      <div class="p-uat-step__body">${body}</div></section>`;
  }
  function reqPassList(ctx) {
    var tc = T.content(ctx.sys), res = (ctx.sys.test && ctx.sys.test.results) || {};
    var reqs = {};
    T.scenarios(ctx.sys, tc).forEach(function (s) { reqs[s.req] = reqs[s.req] || { pass: 0, total: 0 }; reqs[s.req].total++; if (res[s.id] === 'passed') reqs[s.req].pass++; });
    return h`<ul class="p-uat-reqs">${Object.keys(reqs).sort().map(function (id) {
      var r = reqs[id], ok = r.pass === r.total;
      return h`<li>${ui().reqChip(id)}<span class="p-uat-reqs__t">${(tc.reqTitles || {})[id] || ''}</span><span class="p-uat-reqs__n u-tabular">${r.pass}/${r.total}</span>${ok ? ui().statusChip('passed') : ui().statusChip({ label: 'Accepted', tone: 'warning' })}</li>`;
    })}</ul>`;
  }
  function evidenceTiles(ctx) {
    var last = T.lastRun(ctx.sys) || { passed: 0, total: T.total(ctx.sys) };
    var t = ctx.sys.test || {};
    var open = t.issue && (t.issue.status === 'open' || t.issue.status === 'fixing') ? 1 : 0;
    return h`<div class="p-uat-tiles">${ui().kpiTile({ label: 'Scenarios passed', value: last.passed + '/' + last.total })}${ui().kpiTile({ label: 'Open issues', value: String(open) })}${ui().kpiTile({ label: 'Safety rules on', value: (T.content(ctx.sys).safety || []).length + '/' + (T.content(ctx.sys).safety || []).length, hint: 'Locked to approved policy' })}</div>`;
  }
  function renderRelease(ctx) {
    var sim = simState(ctx, { emptyTitle: 'Nothing to release yet', emptyBody: 'A test release needs an approved evidence report.', emptyActions: [{ label: 'Open the evidence report', variant: 'primary', href: ctx.nav.href('test', { sys: ctx.sys.id, view: 'evidence' }) }] });
    if (sim) return sim;
    var sys = ctx.sys, x = u(ctx), c = C(ctx);
    var g = sys.gates.uatRelease;
    var steps = releaseSteps(ctx);
    var stepper = h`<div class="p-uat-stepper" data-tour="release-stepper">${ui().stepper({ steps: steps, label: 'Release to user testing' })}<span class="p-uat-stepper__pct">${ui().progressRing(stagePct(ctx), { size: 32 })}<span><strong>${stagePct(ctx)}%</strong><span class="u-subtle"> of user testing</span></span></span></div>`;
    var summary = h`<div class="p-uat-release">
      <div class="p-uat-release__card">
        <div class="p-uat-release__top">${ui().tag({ label: 'Version ' + versionNo(ctx), icon: 'git-branch', size: 'md' })}${ui().marketTag(sys.market)}${ui().tag({ label: 'Prototype v' + UL.protoVersion(sys), icon: 'smartphone', size: 'md' })}</div>
        <p class="p-uat-release__name">${sys.name}</p>
        <div class="p-uat-release__feat">${(c.features || []).map(function (f) { return ui().tag({ label: f }); })}</div>
        ${ui().flowStrip(sys.flow, { size: 'md' })}
      </div>
      <div class="p-uat-release__ev">${evidenceTiles(ctx)}${reqPassList(ctx)}
        ${ui().button({ label: 'View full evidence report', variant: 'secondary', icon: 'file-text', action: 'uat-evidence-sheet' })}</div>
    </div>`;
    var approvedLine = g.status === 'approved' ? (function () {
      var parts = Object.keys(g.signoffs || {}).map(function (r) { return pname(g.signoffs[r].by) + ' (' + ui().roleLabel(r) + ')'; });
      return h`<p class="p-uat-audit">${icon('user-check', { size: 16 })}<span>Approved by ${parts.join(' and ') || pname(g.approvedBy)} · ${U.fmtDateTime(g.approvedAt, sys.market)} · Version ${g.version}</span></p>`;
    })() : h`<p class="p-uat-audit">${icon('clock', { size: 16 })}<span>${ctx.lifecycle.gateStatusText(sys, 'uatRelease', ctx.user)}. Approve it on the evidence report.</span></p>`;
    var deploying = running(ctx, 'uat.deploy');
    var setupBody;
    if (x.deployed) {
      setupBody = ui().checklist([{ label: 'Test app created (prototype v' + (x.version || UL.protoVersion(sys)) + ')', ok: true }, { label: ((sys.metrics && sys.metrics.sampleLeads) || 500) + ' sample leads loaded · no customer data', ok: true }, { label: 'Smoke checks passed on every screen', ok: true }, { label: 'Ready since ' + U.fmtDateTime(x.deployedAt, sys.market), ok: true }], { compact: true });
    } else if (deploying) {
      var j = job(ctx, 'uat.deploy');
      setupBody = h`${ui().progressBar(j.progress, { size: 4, tone: 'ai', label: 'Setting up the test app', autoTone: false })}${ui().timeline(j.steps.map(function (s) { return { label: s.label, status: s.status === 'done' ? 'done' : s.status === 'running' ? 'running' : 'waiting' }; }))}`;
    } else if (j0failed(ctx)) {
      setupBody = h`${ui().banner({ tone: 'danger', title: 'Set-up stopped', body: (job(ctx, 'uat.deploy').error || 'The test app was not created.') + ' Nothing was shared with testers.' })}<div class="p-uat-actions">${ui().button({ label: 'Try the set-up again', variant: 'primary', icon: 'refresh', action: 'uat-deploy' })}</div>`;
    } else {
      setupBody = h`<p class="p-uat-p">AIAE creates a private test app from prototype v${UL.protoVersion(sys)} and loads sample leads. Customers are never contacted and nothing is sent to Salesforce.</p><div class="p-uat-actions">${ui().button({ label: 'Set up the test app', variant: 'primary', icon: 'rocket', action: 'uat-deploy', disabled: g.status !== 'approved', disabledReason: 'Approve the test release first.' })}</div>`;
    }
    var link = appHref(ctx);
    var testers = UL.testers(sys);
    var people = Object.keys(AIAE.registry.people).map(function (k) { return AIAE.registry.people[k]; }).filter(function (p) { return p.market === sys.market && !p.demoUser; });
    var inviteBody = x.deployed ? h`
      <div class="p-uat-share">
        <label class="c-label" for="p-uat-link">Test link</label>
        <div class="p-uat-share__row"><input id="p-uat-link" class="c-input c-input--mono" type="text" readonly value="${link}">${ui().button({ label: 'Copy link', variant: 'secondary', icon: 'copy', action: 'uat-copy-link' })}${ui().button({ label: 'Open', variant: 'tertiary', iconRight: 'external', href: link, target: '_blank' })}</div>
        <p class="c-help">Sample data only · expires ${U.fmtDate(x.expiresAt || Date.now(), sys.market)} · only invited people can open it</p>
      </div>
      <ul class="p-uat-invitees">${testers.map(function (id) {
        var role = id === sys.approvers.uatBiz ? 'uatBiz' : 'uatTech';
        return h`<li>${ui().personChip(id, role)}${x.invited.indexOf(id) !== -1 ? ui().statusChip({ label: 'Invited', tone: 'success', icon: 'check' }) : ui().statusChip('not-started', { label: 'Not invited' })}</li>`;
      })}${x.invited.filter(function (id) { return testers.indexOf(id) === -1; }).map(function (id) { return h`<li>${ui().personChip(id)}${ui().statusChip({ label: 'Invited', tone: 'success', icon: 'check' })}</li>`; })}</ul>
      <form class="p-uat-invite" data-form="uat-invite-extra">${ui().peoplePicker({ name: 'person', label: 'Add another tester (optional)', people: people, value: sys.approvers.compliance || people[0] && people[0].id })}${ui().button({ label: 'Add tester', variant: 'secondary', type: 'submit', icon: 'plus' })}</form>
      <div class="p-uat-actions">${x.invited.length ? ui().button({ label: 'Go to user testing', variant: 'primary', href: href(ctx, 'testing'), iconRight: 'arrow-right' }) : ui().button({ label: 'Invite testers', variant: 'primary', icon: 'send', action: 'uat-invite' })}</div>`
      : h`<p class="p-uat-p u-muted">The test link and invitations appear here once the test app is ready.</p>`;
    return h`<div class="p-uat-stack">
      ${stepper}
      ${stepCard(1, 'Review the evidence', 'done', summary, { collapsible: g.status === 'approved', summary: (function () { var lr = T.lastRun(sys); return lr ? lr.passed + ' of ' + lr.total + ' scenarios passed' : ''; })() })}
      ${stepCard(2, 'Approve the test release', g.status === 'approved' ? 'done' : 'current', approvedLine)}
      ${stepCard(3, 'Set up the test app', x.deployed ? 'done' : deploying ? 'running' : (g.status === 'approved' ? 'current' : 'upcoming'), setupBody, { collapsible: true, summary: x.deployedAt ? 'Ready since ' + U.fmtDateTime(x.deployedAt, sys.market) : '' })}
      ${stepCard(4, 'Invite testers', x.invited.length ? 'done' : (x.deployed ? 'current' : 'upcoming'), inviteBody)}
    </div>`;
  }
  function j0failed(ctx) { var j = job(ctx, 'uat.deploy'); return j.status === 'failed'; }

  /* ================================================================== S36 testing */
  function headerStrip(ctx) {
    var cnt = UL.counts(ctx.sys), x = u(ctx);
    var testers = x.invited.length ? x.invited : UL.testers(ctx.sys);
    return h`<section class="p-uat-strip" aria-label="User testing progress">
      <div class="p-uat-strip__id">${ui().tag({ label: 'Version ' + versionNo(ctx) + ' in user testing', icon: 'git-branch', size: 'md' })}${ui().marketTag(ctx.sys.market)}${ui().tag({ label: 'Sample data only', icon: 'database', size: 'md' })}</div>
      <div class="p-uat-strip__prog"><span class="p-uat-strip__text"><strong>${cnt.accepted} of ${cnt.total} scenarios accepted</strong> · ${U.plural(cnt.open, 'open issue')} · ${cnt.pct}%</span>${ui().progressBar(cnt.pct, { size: 6, label: 'Scenarios accepted' })}</div>
      <div class="p-uat-strip__people" aria-label="Testers">${testers.map(function (id) { return ui().avatar(id, { size: 32 }); })}</div>
    </section>`;
  }
  function testerNote(ctx) {
    if (u(ctx).noteDismissed || ctx.sys.gates.uat.status === 'approved') return '';
    return h`<section class="p-uat-note" aria-label="New to user testing">
      <div class="p-uat-note__text"><strong>New to user testing?</strong> Three steps for testers:</div>
      <ol class="p-uat-note__steps"><li><span>1</span>Open the test app</li><li><span>2</span>Work through your scenarios</li><li><span>3</span>Report anything wrong on that screen</li></ol>
      ${ui().button({ label: 'Got it', variant: 'tertiary', size: 'sm', action: 'uat-dismiss-note' })}
    </section>`;
  }
  function tabApp(ctx) {
    var c = C(ctx), sys = ctx.sys;
    return h`<div class="p-uat-stack">
      <section class="p-uat-hero" data-tour="test-app">
        <div class="p-uat-thumb" aria-hidden="true"><div class="p-uat-thumb__bar"><span></span><span></span><span></span></div><div class="p-uat-thumb__body"><div class="p-uat-thumb__side"></div><div class="p-uat-thumb__main"><span class="p-uat-thumb__h"></span><span></span><span></span><span class="p-uat-thumb__row"></span><span class="p-uat-thumb__row"></span><span class="p-uat-thumb__row"></span></div></div></div>
        <div class="p-uat-hero__text">
          <p class="p-uat-hero__kicker">Test app · prototype v${UL.protoVersion(sys)}</p>
          <h2>Try the full lead journey</h2>
          <p class="u-muted">The test app runs on sample leads in its own tab. Customer screens${sys.market === 'JP' ? ' have Japanese and English copy' : ' are in English and Hindi'}.</p>
          <div class="p-uat-actions">${ui().button({ label: 'Open test app', variant: 'primary', iconRight: 'external', href: appHref(ctx), target: '_blank' })}${ui().button({ label: 'Report an issue', variant: 'secondary', icon: 'flag', action: 'uat-report', data: { screen: '' } })}</div>
        </div>
      </section>
      <section class="p-uat-card"><header class="p-uat-card__head"><h2>Screens by journey stage</h2><span class="u-subtle">Open a screen, or report an issue on it</span></header>
        <div class="p-uat-groups">${(c.screenGroups || []).map(function (g) {
          return h`<div class="p-uat-group"><p class="p-uat-group__label">${g.label}<span class="u-subtle"> · ${g.flow}</span></p><ul>${g.screens.map(function (s) {
            return h`<li><span class="p-uat-group__name">${icon('smartphone', { size: 16 })}${s.label}</span><span class="p-uat-group__acts"><a class="c-link-btn" href="${appHref(ctx, s.id)}" target="_blank" rel="noopener">Open${icon('external', { size: 14 })}</a>${ui().button({ label: 'Report an issue on this screen', variant: 'tertiary', size: 'sm', icon: 'flag', action: 'uat-report', data: { screen: s.id }, ariaLabel: 'Report an issue on ' + s.label })}</span></li>`;
          })}</ul></div>`;
        })}</div></section>
    </div>`;
  }
  function scChip(status) {
    if (status === 'passed') return ui().statusChip('passed');
    if (status === 'failed') return ui().statusChip('failed');
    if (status === 'blocked') return ui().statusChip('blocked');
    return ui().statusChip('not-started');
  }
  function tabScenarios(ctx) {
    var list = UL.scenarioList(ctx.sys);
    return h`<section class="p-uat-card"><header class="p-uat-card__head"><h2>Scenarios</h2><span class="u-subtle">${UL.counts(ctx.sys).accepted} of ${list.length} accepted</span></header>
      <ul class="p-uat-scs">${list.map(function (s) {
        return h`<li class="p-uat-sc" data-status="${s.status}">
          <div class="p-uat-sc__main"><span class="p-uat-sc__id">${s.id}</span><span class="p-uat-sc__title">${s.title}</span>
            <details class="p-uat-sc__steps"><summary>${U.plural(s.steps.length, 'step')}${icon('chevron-down', { size: 14 })}</summary><ol>${s.steps.map(function (st) { return h`<li>${st}</li>`; })}</ol></details></div>
          ${ui().personChip(s.owner, s.role)}
          ${scChip(s.status)}
          ${ui().button({ label: 'Mark result', variant: 'secondary', size: 'sm', action: 'uat-mark', data: { id: s.id } })}
        </li>`;
      })}</ul></section>`;
  }
  var PIPE = [['open', 'Open'], ['fixing', 'Fixing (AIAE)'], ['retest', 'Ready to re-test'], ['closed', 'Closed']];
  function tabIssues(ctx) {
    var x = u(ctx);
    if (!x.issues.length) return ui().emptyState({ illustration: 'normal', boxed: true, title: 'No issues reported', body: 'Testers report issues from the test app or the screen list.' });
    var fixing = running(ctx, 'uat.fix');
    return h`<div class="p-uat-stack">${x.issues.map(function (i) {
      var idx = PIPE.map(function (p) { return p[0]; }).indexOf(i.status);
      var pipe = h`<ol class="p-uat-pipe" aria-label="Issue status">${PIPE.map(function (p, n) { return h`<li data-state="${n < idx ? 'done' : n === idx ? 'current' : 'todo'}"><span class="p-uat-pipe__dot" aria-hidden="true">${n < idx ? icon('check', { size: 12 }) : ''}</span>${p[1]}</li>`; })}</ol>`;
      var act;
      if (i.status === 'open') act = ui().button({ label: 'Ask AIAE to fix', variant: 'primary', icon: 'sparkles', action: 'uat-ask-fix', data: { id: i.id } });
      else if (i.status === 'fixing') act = fixing ? h`<span class="p-uat-fixing">${ui().spinner({ ai: true })}<span>${(job(ctx, 'uat.fix').steps[job(ctx, 'uat.fix').stepIndex] || {}).label}</span></span>` : ui().button({ label: 'Ask AIAE to fix again', variant: 'primary', icon: 'refresh', action: 'uat-ask-fix', data: { id: i.id } });
      else if (i.status === 'retest') act = ui().button({ label: 'Re-test and close', variant: 'primary', icon: 'check', action: 'uat-retest', data: { id: i.id } });
      else act = ui().statusChip({ label: 'Closed · ' + U.fmtDate(i.closedAt || Date.now(), ctx.sys.market), tone: 'success', icon: 'check' });
      return h`<article class="p-uat-issue" data-status="${i.status}">
        <header class="p-uat-issue__head"><span class="p-uat-issue__id">${i.id}</span><h3>${i.title}</h3>${ui().statusChip({ label: i.severity, tone: i.severity === 'High' ? 'danger' : 'warning' })}${i.req ? ui().reqChip(i.req) : ''}</header>
        <p class="p-uat-issue__detail">${i.detail || ''}</p>
        <p class="p-uat-issue__meta">Reported by ${pname(i.reporter)} · screen: ${screenLabel(ctx, i.screen)}${i.scenario ? ' · ' + i.scenario : ''} · ${U.fmtDateTime(i.reportedAt, ctx.sys.market)}</p>
        <div class="p-uat-issue__foot">${pipe}<span class="p-uat-issue__act">${act}</span></div>
      </article>`;
    })}</div>`;
  }
  function screenLabel(ctx, id) {
    var out = id || 'whole app';
    (C(ctx).screenGroups || []).forEach(function (g) { g.screens.forEach(function (s) { if (s.id === id) out = s.label; }); });
    return out;
  }
  function signoffPanel(ctx) {
    var sys = ctx.sys, cnt = UL.counts(sys), g = sys.gates.uat;
    var readiness = [
      { label: 'Every scenario accepted (' + cnt.accepted + ' of ' + cnt.total + ')', ok: cnt.accepted === cnt.total },
      { label: 'No open issues', ok: cnt.open === 0 },
      { label: 'Test app runs the latest fix', ok: u(ctx).deployed && u(ctx).issues.every(function (i) { return i.status === 'closed'; }) }
    ];
    var roles = ctx.lifecycle.approversFor(sys, 'uat');
    var market = AIAE.market(sys.market) || {};
    var nextLabel = market.goLiveMode === 'pilot' ? 'Prepare go-live' : 'Prepare hand-over';
    return h`<aside class="p-uat-rail" data-tour="signoff-panel" aria-label="Sign-off">
      <div class="p-uat-card">
        <header class="p-uat-card__head"><h2>Sign-off</h2></header>
        <p class="p-uat-rail__label">Required approvers</p>
        <ul class="p-uat-approvers">${roles.map(function (r) { return h`<li>${ui().personChip(r.ids[0], r.role)}${r.signed ? ui().statusChip({ label: 'Signed', tone: 'success', icon: 'check' }) : (g.status === 'awaiting' ? ui().statusChip('awaiting', { label: 'Reviewing' }) : ui().statusChip('not-started', { label: 'Not yet' }))}</li>`; })}</ul>
        ${g.status === 'approved' ? '' : h`<p class="p-uat-rail__label">Before sign-off</p>${ui().checklist(readiness, { compact: true })}`}
        ${ui().gateBar(ctx, 'uat', { inline: true, tour: 'uat-gate', primaryLabel: 'Sign off user testing', sendLabel: 'Send for user testing sign-off', secondaryLabel: false, readiness: readiness, summary: g.status === 'ready' ? 'Ready for sign-off' : null })}
        ${g.status === 'approved' ? ui().button({ label: nextLabel, variant: 'primary', block: true, href: ctx.nav.stageHref(sys, 'golive'), iconRight: 'arrow-right' }) : ''}
      </div>
    </aside>`;
  }
  function renderTesting(ctx) {
    var sim = simState(ctx, { illus: 'locked', emptyTitle: "Your test app isn't set up yet", emptyBody: 'Set up the test app and invite testers first.', emptyActions: [{ label: 'Go to release', variant: 'primary', href: href(ctx, 'release') }] });
    if (sim) return sim;
    var x = u(ctx);
    if (!x.deployed) {
      return ui().emptyState({ illustration: 'locked', boxed: true, tour: 'test-app', title: "Your test app isn't set up yet", body: running(ctx, 'uat.deploy') ? 'AIAE is setting it up now. This takes a few seconds.' : 'Release to user testing first: approve, set up the test app, then invite testers.', actions: [{ label: 'Go to release', variant: 'primary', href: href(ctx, 'release'), iconRight: 'arrow-right' }] });
    }
    var tab = ['app', 'scenarios', 'issues'].indexOf(ctx.params.tab) !== -1 ? ctx.params.tab : 'app';
    var cnt = UL.counts(ctx.sys);
    var tabs = ui().tabs({ id: 'p-uat-tabs', label: 'User testing', active: tab, items: [
      { key: 'app', label: 'Test app', href: href(ctx, 'testing', { tab: null }) },
      { key: 'scenarios', label: 'Scenarios', count: cnt.accepted + '/' + cnt.total, href: href(ctx, 'testing', { tab: 'scenarios' }), tour: 'uat-scenarios' },
      { key: 'issues', label: 'Issues', count: cnt.open, href: href(ctx, 'testing', { tab: 'issues' }), tour: 'uat-issues' }
    ] });
    var body = tab === 'scenarios' ? tabScenarios(ctx) : tab === 'issues' ? tabIssues(ctx) : tabApp(ctx);
    return h`<div class="p-uat-stack">${headerStrip(ctx)}${testerNote(ctx)}
      <div class="p-uat-layout"><div class="p-uat-layout__main">${tabs}${body}</div>${signoffPanel(ctx)}</div></div>`;
  }

  /* ================================================================== actions */
  function evidenceSheet(ctx) {
    var sys = ctx.sys, last = T.lastRun(sys), t = sys.test || {};
    ui().sheet.open({
      title: 'Evidence report · Version ' + versionNo(ctx), description: 'Summary of what was tested for this release.', width: 560,
      body: h`<div class="p-uat-stack">${evidenceTiles(ctx)}${last ? h`<p>${last.passed} of ${last.total} scenarios passed on ${last.leads} sample leads · ${U.fmtDateTime(last.at, sys.market)}.</p>` : ''}${t.issue ? h`<p>${t.issue.id}: ${(T.content(sys).issue || {}).title} · ${t.issue.status === 'resolved' ? 'fixed and re-tested' : t.issue.status}.</p>` : ''}${reqPassList(ctx)}${ui().button({ label: 'Open the full report', variant: 'secondary', href: ctx.nav.href('test', { sys: sys.id, view: 'evidence' }), iconRight: 'arrow-right' })}</div>`,
      secondary: 'Close'
    });
  }
  var actions = {
    'uat-retry-sim': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
    'uat-evidence-sheet': function (ctx) { evidenceSheet(ctx); },
    'uat-deploy': function (ctx) { AIAE.jobs.start(ctx.sys.id, 'uat.deploy'); },
    'uat-copy-link': function (ctx) {
      var el = document.getElementById('p-uat-link');
      var text = el ? new URL(el.value, location.href).href : '';
      var done = function () { ui().toast({ tone: 'success', text: 'Test link copied.' }); };
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { if (el) { el.select(); document.execCommand('copy'); } done(); });
        else { if (el) { el.select(); document.execCommand('copy'); } done(); }
      } catch (e) { done(); }
    },
    'uat-invite': function (ctx) {
      var ids = UL.testers(ctx.sys);
      commitSys(ctx, 'Invite testers', function (sys) {
        var x = UL.slice(sys);
        ids.forEach(function (id) { if (x.invited.indexOf(id) === -1) x.invited.push(id); });
        x.invitedAt = Date.now();
        AIAE.model.audit(sys, x.invitedAt, { type: 'human', id: ctx.user.id }, 'invited testers', 'uat', 'Invited ' + ids.map(pname).join(' and ') + ' to user testing.');
      });
      ui().toast({ tone: 'success', title: 'Invitations sent', text: ids.map(pname).join(' and ') + ' can open the test app now.' });
    },
    'uat-dismiss-note': function (ctx) { commitSys(ctx, 'Dismiss tester note', function (sys) { UL.slice(sys).noteDismissed = true; }); },
    'uat-mark': function (ctx, el) {
      var id = el.dataset.id;
      var s = UL.scenarioList(ctx.sys).filter(function (x) { return x.id === id; })[0];
      if (!s) return;
      ui().modal.open({
        title: 'Mark result · ' + id, description: s.title, size: 'sm',
        body: ui().radioGroup({ name: 'result', label: 'Result', value: s.status === 'not-started' ? 'passed' : s.status, options: [{ value: 'passed', label: 'Passed', help: 'Works as agreed' }, { value: 'failed', label: 'Failed', help: 'Report an issue so AIAE can fix it' }, { value: 'blocked', label: 'Blocked', help: 'Could not finish the steps' }] }),
        primary: { label: 'Save result' }, secondary: 'Cancel'
      }).then(function (v) {
        if (v !== 'primary') return;
        var r = (ui().modal.lastData || {}).result || 'passed';
        commitSys(ctx, 'Mark result', function (sys) { UL.slice(sys).scenarios[id] = { status: r, at: Date.now(), by: ctx.user.id }; UL.syncMilestones(sys); });
        ui().toast({ tone: r === 'passed' ? 'success' : 'warning', text: id + ' marked ' + r + '.' });
      });
    },
    'uat-report': function (ctx, el) {
      var screen = el.dataset.screen || '';
      ui().sheet.open({
        title: 'Report an issue', description: 'On ' + screenLabel(ctx, screen) + '. AIAE can fix it, then testers re-test.', width: 480,
        body: h`<div class="c-form-stack">${ui().input({ name: 'title', label: 'What is wrong?', placeholder: 'For example: the consent text is cut off' })}${ui().select({ name: 'severity', label: 'Severity', value: 'Low', options: ['Low', 'Medium', 'High'] })}${ui().textarea({ name: 'detail', label: 'Details', optional: true, rows: 3 })}</div>`,
        primary: { label: 'Report issue', icon: 'flag' }, secondary: 'Cancel',
        onPrimary: function (data, d) {
          var title = String(data.title || '').trim();
          if (!title) { var inp = d.querySelector('input[name="title"]'); if (inp) { inp.setAttribute('aria-invalid', 'true'); inp.focus(); } return false; }
          commitSys(ctx, 'Report issue', function (sys) {
            var x = UL.slice(sys);
            var n = x.issues.length + 1;
            x.issues.push({ id: 'UAT-ISSUE-' + String(n).padStart(2, '0'), status: 'open', reportedAt: Date.now(), reporter: ctx.user.id, screen: screen, title: title, severity: data.severity || 'Low', detail: String(data.detail || '').trim() });
            UL.syncMilestones(sys);
          });
          ui().toast({ tone: 'success', text: 'Issue reported on ' + screenLabel(ctx, screen) + '.', action: { label: 'View issues', href: href(ctx, 'testing', { tab: 'issues' }) } });
          return true;
        }
      });
    },
    'uat-ask-fix': function (ctx, el) {
      var id = el.dataset.id;
      commitSys(ctx, 'Ask AIAE to fix', function (sys) { UL.slice(sys).issues.forEach(function (i) { if (i.id === id) i.status = 'fixing'; }); UL.syncMilestones(sys); });
      AIAE.jobs.start(ctx.sys.id, 'uat.fix');
    },
    'uat-retest': function (ctx, el) {
      var id = el.dataset.id;
      commitSys(ctx, 'Re-test issue', function (sys) {
        var x = UL.slice(sys);
        x.issues.forEach(function (i) {
          if (i.id !== id) return;
          i.status = 'closed'; i.closedAt = Date.now();
          if (i.scenario) x.scenarios[i.scenario] = { status: 'passed', at: Date.now(), by: sys.approvers.uatTech };
        });
        UL.syncMilestones(sys);
      });
      ui().toast({ tone: 'success', text: id + ' re-tested and closed.' });
    }
  };
  var forms = {
    'uat-invite-extra': function (ctx, form, data) {
      var id = data.person;
      if (!id) return;
      commitSys(ctx, 'Invite tester', function (sys) { var x = UL.slice(sys); if (x.invited.indexOf(id) === -1) x.invited.push(id); });
      ui().toast({ tone: 'success', text: 'Invitation sent to ' + pname(id) + '.' });
    }
  };

  AIAE.bus.on('job', function (p) {
    if (!p || p.type !== 'done' || !AIAE.booted || AIAE.nav.page() !== 'uat') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || ctx.sys.id !== p.sysId) return;
    if (p.key === 'uat.deploy') ui().toast({ tone: 'success', text: 'Test app ready. Invite your testers.' });
    if (p.key === 'uat.fix') ui().toast({ tone: 'success', text: 'AIAE fixed the issue. Ready to re-test.' });
  });

  AIAE.page('uat', {
    stage: 'uat', requiresSystem: true, layout: 'dashboard',
    views: {
      release: {
        title: function () { return 'Release to user testing'; },
        subtitle: function () { return 'Approve a test release and AIAE sets up a test app with sample data for your testers. Customers are never contacted.'; },
        status: function (ctx) { var x = u(ctx); return x.deployed && x.invited.length ? 'done' : 'current'; },
        render: renderRelease
      },
      testing: {
        title: function () { return 'User testing (UAT)'; },
        subtitle: function () { return 'Testers try the full journey and report anything that is wrong. You can sign off when every scenario passes and no issues are open.'; },
        status: function (ctx) { return ctx.sys.gates.uat.status === 'approved' ? 'done' : (u(ctx).deployed ? 'current' : 'available'); },
        render: renderTesting
      }
    },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'uat'); },
    actions: actions, forms: forms
  });
})();