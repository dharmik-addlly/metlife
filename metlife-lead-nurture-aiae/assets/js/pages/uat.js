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
        <div class="p-uat-release__top">${ui().tag({ label: 'Version ' + versionNo(ctx), icon: 'git-branch', size: 'md' })}${ui().tag({ label: 'Prototype v' + UL.protoVersion(sys), icon: 'smartphone', size: 'md' })}</div>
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
      <div class="p-uat-strip__id">${ui().tag({ label: 'Version ' + versionNo(ctx) + ' in user testing', icon: 'git-branch', size: 'md' })}${ui().tag({ label: 'Sample data only', icon: 'database', size: 'md' })}</div>
      <div class="p-uat-strip__prog"><span class="p-uat-strip__text"><strong>${cnt.accepted} of ${cnt.total} scenarios accepted</strong> · ${U.plural(cnt.open, 'open issue')} · ${cnt.pct}%</span>${ui().progressBar(cnt.pct, { size: 6, label: 'Scenarios accepted' })}</div>
      <div class="p-uat-strip__people" aria-label="Testers">${testers.map(function (id) { return ui().avatar(id, { size: 32 }); })}</div>
    </section>`;
  }
  function testerNote(ctx) {
    if (AIAE.preview || u(ctx).noteDismissed || ctx.sys.gates.uat.status === 'approved') return '';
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
      <section class="p-uat-card"><header class="p-uat-card__head"><h2>Screens by journey stage</h2><span class="u-subtle">Open a screen to test it</span></header>
        <div class="p-uat-groups">${(c.screenGroups || []).map(function (g) {
          return h`<div class="p-uat-group"><p class="p-uat-group__label">${g.label}<span class="u-subtle"> · ${g.flow}</span></p><ul>${g.screens.map(function (s) {
            return h`<li><span class="p-uat-group__name">${icon('smartphone', { size: 16 })}${s.label}</span><span class="p-uat-group__acts"><a class="c-link-btn" href="${appHref(ctx, s.id)}" target="_blank" rel="noopener">Open${icon('external', { size: 14 })}</a></span></li>`;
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
  function testUrlCard(ctx) {
    var sys = ctx.sys;
    var liveUrl = appHref(ctx);
    return h`<section class="p-uat-url-card" aria-label="Test Application URL">
      <div class="p-uat-url-card__kicker">
        <span class="c-tag c-tag--neutral">${icon('globe', { size: 12 })} Staging Environment</span>
        <span class="c-tag c-tag--success">${icon('shield-check', { size: 12 })} Isolated Test Sandbox</span>
        <span class="c-tag c-tag--ai">${icon('database', { size: 12 })} Sample Leads Loaded</span>
        <span class="c-tag c-tag--neutral">${icon('smartphone', { size: 12 })} Prototype v${UL.protoVersion(sys)}</span>
      </div>
      <div class="p-uat-url-card__title">
        <h3>Live Test Application</h3>
        <p class="u-muted">Try customer screens, advisor queue, and message timeline for Version ${versionNo(ctx)}. Run through each scenario, observe actual output, and record your feedback below.</p>
      </div>
      <div class="p-uat-url-card__field">
        <input id="p-uat-live-url" class="c-input c-input--mono p-uat-url-card__input" type="text" readonly value="${liveUrl}">
        ${ui().button({ label: 'Copy URL', variant: 'secondary', size: 'sm', icon: 'copy', action: 'uat-copy-live-url' })}
        <a class="c-btn c-btn--primary c-btn--sm" href="${appHref(ctx)}" target="_blank" rel="noopener"><span>Launch Test App</span>${icon('external', { size: 13 })}</a>
      </div>
    </section>`;
  }
  function tabScenarios(ctx) {
    var list = UL.scenarioList(ctx.sys);
    var counts = UL.counts(ctx.sys);
    return h`<section class="p-uat-card">
      <header class="p-uat-card__head">
        <h2>Scenarios &amp; Test Cases</h2>
        <span class="u-subtle">${counts.accepted} of ${list.length} accepted · ${counts.withFeedback || 0} with tester feedback</span>
      </header>
      <div class="p-uat-sc-list">
        ${list.map(function (s) {
          var isPassed = s.status === 'passed';
          var isFailed = s.status === 'failed';
          var hasFeedback = !!s.feedback;
          var cases = s.cases || [];
          return h`<article class="p-uat-sc-card" data-status="${s.status}">
            <div class="p-uat-sc-head">
              <div class="p-uat-sc-meta">
                ${scChip(s.status)}
                ${s.req ? ui().reqChip(s.req) : ''}
                <span class="p-uat-sc-id">${s.id}</span>
                <span class="p-uat-sc-title">${s.title}</span>
                <a class="p-uat-sc-screen" href="${appHref(ctx, s.screen)}" target="_blank" rel="noopener">
                  ${icon('smartphone', { size: 13 })}<span>${screenLabel(ctx, s.screen)}</span>${icon('external', { size: 11 })}
                </a>
              </div>
              <div class="p-uat-sc-owner">
                ${ui().personChip(s.owner, s.role)}
              </div>
            </div>

            <details class="p-uat-sc__steps">
              <summary>${icon('chevron-down', { size: 13 })}<span>Verification steps (${s.steps.length})</span></summary>
              <ol>${s.steps.map(function (st) { return h`<li>${st}</li>`; })}</ol>
            </details>

            <div class="p-uat-sc-cases">
              <span class="p-uat-sc-cases__title">All Test Cases (${cases.length} plan cases)</span>
              <div class="p-uat-sc-cases__grid">
                ${cases.map(function (tc) {
                  return h`<div class="p-uat-case-pill" data-type="${tc.caseType}">
                    <span class="p-uat-case-pill__badge">${tc.caseLabel.charAt(0)}</span>
                    <div><strong>${tc.caseLabel}</strong>: ${tc.expected}</div>
                  </div>`;
                })}
              </div>
            </div>

            <div class="p-uat-out-grid">
              <div class="p-uat-out-box p-uat-out-box--expected">
                <span class="p-uat-out-box__lbl">${icon('info', { size: 12 })} Expected Output</span>
                <span class="p-uat-out-box__text">${s.expected}</span>
              </div>
              <div class="p-uat-out-box p-uat-out-box--actual${isFailed ? ' is-mismatch' : ''}">
                <span class="p-uat-out-box__lbl">${isFailed ? icon('alert-triangle', { size: 12 }) + ' Actual Output · Mismatch' : icon('check-circle', { size: 12 }) + ' Actual Output · Verified'}</span>
                <span class="p-uat-out-box__text">${s.observed}</span>
              </div>
            </div>

            <div class="p-uat-feedback-wrap">
              ${hasFeedback ? h`<div class="p-uat-feedback-bubble">
                <div class="p-uat-feedback-bubble__top">
                  <span><strong>Tester feedback</strong> · ${pname(s.feedbackBy || ctx.user.id)} (${ui().roleLabel(s.role || 'uatBiz')}) · ${U.fmtDateTime(s.feedbackAt || Date.now(), ctx.sys.market)}</span>
                  <button type="button" class="c-btn c-btn--tertiary c-btn--xs" data-action="uat-edit-feedback">${icon('edit-3', { size: 12 })}<span>Edit feedback</span></button>
                </div>
                <p class="p-uat-feedback-bubble__text">“${s.feedback}”</p>
              </div>` : ''}

              <div class="p-uat-feedback-form"${hasFeedback ? ' hidden' : ''}>
                <label class="c-label" for="fb-${s.id}">Tester feedback &amp; observations</label>
                <textarea id="fb-${s.id}" name="feedback" rows="2" class="c-input p-uat-feedback-ta" placeholder="Enter your feedback, edge case notes, or verification observations…">${s.feedback || ''}</textarea>
                <div class="p-uat-feedback-chips">
                  <button type="button" class="p-uat-fb-chip" data-action="uat-insert-chip" data-text="Verified on mobile and desktop view">Verified on mobile and desktop</button>
                  <button type="button" class="p-uat-fb-chip" data-action="uat-insert-chip" data-text="Screen copy and branding match MetLife guidelines">Branding &amp; copy approved</button>
                  <button type="button" class="p-uat-fb-chip" data-action="uat-insert-chip" data-text="Consent opt-out logic verified across all channels">Consent opt-out confirmed</button>
                  <button type="button" class="p-uat-fb-chip" data-action="uat-insert-chip" data-text="Sales advisor handoff triggered within expected window">Handoff timing confirmed</button>
                </div>
                <div class="p-uat-feedback-actions">
                  <div class="p-uat-feedback-radios">
                    <label class="c-radio"><input type="radio" name="res-${s.id}" value="passed"${isPassed || !isFailed ? ' checked' : ''}><span>Pass</span></label>
                    <label class="c-radio"><input type="radio" name="res-${s.id}" value="failed"${isFailed ? ' checked' : ''}><span>Needs changes</span></label>
                    <label class="c-radio"><input type="radio" name="res-${s.id}" value="blocked"${s.status === 'blocked' ? ' checked' : ''}><span>Blocked</span></label>
                  </div>
                  <div class="p-uat-actions">
                    ${isFailed ? ui().button({ label: 'Report as UAT Issue', variant: 'secondary', size: 'sm', icon: 'flag', action: 'uat-report', data: { screen: s.screen, scenario: s.id } }) : ''}
                    ${ui().button({ label: 'Save feedback & mark result', variant: 'primary', size: 'sm', icon: 'check', action: 'uat-submit-feedback', data: { id: s.id } })}
                  </div>
                </div>
              </div>
            </div>
          </article>`;
        })}
      </div>
    </section>`;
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
    return h`<aside class="p-uat-rail" data-tour="signoff-panel" aria-label="Sign-off">
      <div class="p-uat-card">
        <header class="p-uat-card__head"><h2>Sign-off</h2></header>
        <p class="p-uat-rail__label">Required approvers</p>
        <ul class="p-uat-approvers">${roles.map(function (r) { return h`<li>${ui().personChip(r.ids[0], r.role)}${r.signed ? ui().statusChip({ label: 'Signed', tone: 'success', icon: 'check' }) : (g.status === 'awaiting' ? ui().statusChip('awaiting', { label: 'Reviewing' }) : ui().statusChip('not-started', { label: 'Not yet' }))}</li>`; })}</ul>
        ${g.status === 'approved' ? '' : h`<p class="p-uat-rail__label">Before sign-off</p>${ui().checklist(readiness, { compact: true })}`}
        ${ui().gateBar(ctx, 'uat', { inline: true, tour: 'uat-gate', primaryLabel: 'Sign off user testing', sendLabel: 'Send for user testing sign-off', secondaryLabel: false, readiness: readiness, summary: g.status === 'ready' ? 'Ready for sign-off' : null })}
        ${g.status === 'approved' ? ui().button({ label: 'Open monitoring', variant: 'primary', block: true, href: ctx.nav.href('operations', { sys: sys.id, view: 'overview' }), iconRight: 'arrow-right' }) : ''}
      </div>
    </aside>`;
  }
  var manualErrors = {};
  var CASE_FILTERS = ['all', 'pending', 'failed', 'passed'];
  /* A case is "needs feedback" when it failed but has no comment yet, which is what blocks sign-off. */
  function caseState(testCase) {
    var r = testCase.record || {};
    if (r.outcome === 'passed') return 'passed';
    if (r.outcome === 'blocked') return 'blocked';
    if (r.outcome === 'failed') return String(r.comment || '').trim() ? 'failed' : 'needs-feedback';
    return 'pending';
  }
  function manualTally(ctx) {
    var t = { all: 0, pending: 0, failed: 0, passed: 0, needsFeedback: 0, blocked: 0 };
    UL.caseList(ctx.sys).forEach(function (testCase) {
      t.all++;
      var s = caseState(testCase);
      if (s === 'passed') t.passed++;
      else if (s === 'failed') t.failed++;
      else if (s === 'needs-feedback') { t.failed++; t.needsFeedback++; t.pending++; }
      else if (s === 'blocked') { t.blocked++; t.pending++; }
      else t.pending++;
    });
    return t;
  }
  function caseFilter(ctx) {
    var f = ctx.params.filter;
    return CASE_FILTERS.indexOf(f) !== -1 ? f : 'all';
  }
  function caseMatches(state, filter) {
    if (filter === 'pending') return state === 'pending' || state === 'needs-feedback' || state === 'blocked';
    if (filter === 'failed') return state === 'failed' || state === 'needs-feedback' || state === 'blocked';
    if (filter === 'passed') return state === 'passed';
    return true;
  }
  function manualCase(ctx, testCase) {
    var record = testCase.record || {};
    var complete = record.outcome === 'passed' || record.outcome === 'failed';
    var outcomeName = 'outcome';
    var ticket = (record.outcome && (record.outcome !== 'passed' || record.everFailed) && AIAE.boards) ? AIAE.boards.ticketForCase(ctx.sys, testCase.id) : null;
    var state = caseState(testCase);
    var chip = state === 'passed' ? ui().statusChip('passed')
      : state === 'failed' ? ui().statusChip('failed')
      : state === 'needs-feedback' ? ui().statusChip({ label: 'Needs feedback', tone: 'warning' })
      : state === 'blocked' ? ui().statusChip({ label: 'Blocked', tone: 'warning' })
      : ui().statusChip('not-started', { label: 'Not recorded' });
    return h`<details class="p-uat-manual-case" data-uat-case="${testCase.id}" data-case-type="${testCase.caseType}" data-state="${state}"${complete || record.outcome === 'blocked' || manualErrors[testCase.id] ? U.raw(' open') : ''}>
      <summary>
        <span class="p-uat-manual-case__type" data-type="${testCase.caseType}">${testCase.caseLabel}</span>
        <code>${testCase.id}</code>
        <strong>${testCase.title}</strong>
        ${chip}
        ${icon('chevron-down', { size: 16 })}
      </summary>
      <form class="p-uat-manual-form" data-form="uat-save-case" data-case-id="${testCase.id}" novalidate>
        <div class="p-uat-manual-reference">
          <section><h4>Steps to follow</h4><ol data-uat-steps>${testCase.steps.map(function (step) { return h`<li>${step}</li>`; })}</ol></section>
          <section><h4>Expected result</h4><p data-uat-expected>${testCase.expected}</p></section>
        </div>
        <div class="p-uat-manual-entry">
          <label><span>Actual result</span><textarea class="c-textarea" name="actual" rows="3" data-uat-draft placeholder="Write what happened when you followed the steps">${record.actual || ''}</textarea></label>
          <label><span>Comment or feedback${record.outcome === 'failed' || record.outcome === 'blocked' ? ' (required)' : ''}</span><textarea class="c-textarea" name="comment" rows="3" data-uat-draft placeholder="Add feedback, especially when the test fails">${record.comment || ''}</textarea></label>
        </div>
        <fieldset class="p-uat-manual-outcome"><legend>Result</legend>
          <label><input type="radio" name="${outcomeName}" value="passed"${record.outcome === 'passed' ? U.raw(' checked') : ''}><span>${icon('check', { size: 16 })} Pass</span></label>
          <label><input type="radio" name="${outcomeName}" value="failed"${record.outcome === 'failed' ? U.raw(' checked') : ''}><span>${icon('x', { size: 16 })} Fail</span></label>
          <label><input type="radio" name="${outcomeName}" value="blocked"${record.outcome === 'blocked' ? U.raw(' checked') : ''}><span>${icon('lock', { size: 16 })} Blocked</span></label>
        </fieldset>
        ${ticket ? h`<p class="p-uat-manual-ticket" data-uat-ticket="${ticket.id}">${icon('azure', { size: 14 })}<span>Linked Azure Boards bug <strong>#${ticket.id}</strong> for ${testCase.req} · ${ticket.state}. ${ticket.state === 'Closed' ? '' : 'It is not closed until a person closes it after acceptance.'}</span><a class="c-link-btn" href="${ctx.nav.href('boards', { sys: ctx.sys.id, view: 'work-items' })}">Open Boards</a></p>` : ''}
        ${manualErrors[testCase.id] ? h`<p class="p-uat-manual-error" data-uat-error role="alert">${manualErrors[testCase.id]}</p>` : ''}
        <div class="p-uat-manual-actions">
          ${complete ? h`<span class="p-uat-manual-saved">Recorded by ${pname(record.tester)} · ${U.fmtDateTime(record.completedAt, ctx.sys.market)}</span>` : h`<span class="u-muted">Complete this after testing the live system.</span>`}
          ${ui().button({ label: complete ? 'Update result' : 'Save result', variant: 'primary', type: 'submit', size: 'sm' })}
        </div>
      </form>
    </details>`;
  }
  /* Scenario header keeps a visible status rail (one tick per case) so progress is readable
     without expanding anything. Groups with no matching case are dropped when a filter is on. */
  function scenarioRail(scenario, filter) {
    return h`<span class="p-uat-manual-rail" aria-hidden="true">${scenario.cases.map(function (testCase) {
      var s = caseState(testCase);
      return h`<span class="p-uat-manual-rail__tick" data-state="${s}"${caseMatches(s, filter) ? '' : U.raw(' data-dim="1"')}></span>`;
    })}</span>`;
  }
  function manualScenarios(ctx) {
    var filter = caseFilter(ctx);
    var grouped = {};
    var order = [];
    UL.caseList(ctx.sys).forEach(function (testCase) {
      if (!grouped[testCase.scenarioId]) { grouped[testCase.scenarioId] = { id: testCase.scenarioId, title: testCase.scenarioTitle, req: testCase.req, cases: [] }; order.push(testCase.scenarioId); }
      grouped[testCase.scenarioId].cases.push(testCase);
    });
    var openFirst = true;
    return order.map(function (key) {
      var scenario = grouped[key];
      var shown = scenario.cases.filter(function (testCase) { return caseMatches(caseState(testCase), filter); });
      if (!shown.length) return '';
      var completed = scenario.cases.filter(function (testCase) { return caseState(testCase) === 'passed' || caseState(testCase) === 'failed' || caseState(testCase) === 'needs-feedback'; }).length;
      var pending = scenario.cases.length - completed;
      /* Keep the first group with outstanding work open so the tester can start straight away. */
      var open = pending > 0 && openFirst;
      if (open) openFirst = false;
      return h`<section class="p-uat-manual-scenario" data-uat-scenario="${scenario.id}"${open ? U.raw(' data-open="1"') : ''}>
        <header class="p-uat-manual-scenario__head">
          <div class="p-uat-manual-scenario__main">
            <strong>${scenario.id} · ${scenario.title}</strong>
            <small>${scenario.req}${pending ? ' · ' + U.plural(pending, 'case') + ' left' : ' · all ' + U.plural(completed, 'case') + ' recorded'}</small>
          </div>
          ${scenarioRail(scenario, filter)}
          ${ui().statusChip(pending ? { label: U.plural(pending, 'case') + ' left', tone: 'warning' } : 'passed', { label: 'Complete' })}
        </header>
        <div class="p-uat-manual-cases">${shown.map(function (testCase) { return manualCase(ctx, testCase); })}</div>
      </section>`;
    }).filter(Boolean);
  }
  function golivePreparation(ctx) {
    var j = job(ctx, 'golive.prepare');
    var step = (j.steps || [])[j.stepIndex] || {};
    return h`<section class="p-uat-next-loader" aria-live="polite" aria-busy="true"><span class="p-uat-next-loader__spinner" aria-hidden="true"></span><div><h2>Preparing go live documents</h2><p>${step.label || 'Creating the readiness documents for review.'}</p></div><strong>${Math.round(j.progress || 0)}%</strong></section>`;
  }
  /* Filter bar + progress. The tester arrives here wanting one question answered: what is left? */
  function manualTallyBar(ctx) {
    var t = manualTally(ctx);
    var filter = caseFilter(ctx);
    var pct = t.all ? Math.round((t.all - t.pending) / t.all * 100) : 0;
    var items = [
      { key: 'pending', label: 'To do', count: t.pending },
      { key: 'failed', label: 'Failed', count: t.failed },
      { key: 'passed', label: 'Passed', count: t.passed },
      { key: 'all', label: 'All cases', count: t.all }
    ];
    var tabs = ui().tabs({
      id: 'p-uat-case-filter', label: 'Filter test cases', active: filter,
      items: items.map(function (it) { return { key: it.key, label: it.label, count: it.count, href: href(ctx, 'testing', { filter: it.key === 'all' ? null : it.key }) }; })
    });
    var blockers = t.needsFeedback;
    return h`<section class="p-uat-manual-progress" aria-labelledby="p-uat-progress-h">
      <div class="p-uat-manual-progress__top">
        <div>
          <h2 id="p-uat-progress-h">Test cases</h2>
          <p>${t.all - t.pending} of ${t.all} recorded · ${t.passed} passed · ${t.failed} failed${t.blocked ? ' · ' + t.blocked + ' blocked' : ''}</p>
        </div>
        ${ui().progressBar(pct, { size: 6, label: 'User testing progress' })}
      </div>
      ${t.blocked ? h`<p class="p-uat-manual-blockers">${icon('lock', { size: 14 })}<span>${U.plural(t.blocked, 'blocked case')} must be unblocked and run before sign-off.</span></p>` : ''}
      ${blockers ? h`<p class="p-uat-manual-blockers">${icon('alert-triangle', { size: 14 })}<span>${U.plural(blockers, 'failed case')} still ${blockers === 1 ? 'needs' : 'need'} feedback before sign-off.</span></p>` : ''}
      ${tabs}
    </section>`;
  }
  function renderManualTesting(ctx) {
    var cases = UL.caseList(ctx.sys);
    var returns = (ctx.sys.uat && ctx.sys.uat.feedbackPackages) || [];
    return h`<div class="p-uat-manual p-uat-external">
      ${ui().banner({ tone: 'info', title: 'Initial AIAE generation ends at handover', body: 'MetLife runs SIT, QA and UAT in its own environments. AIAE has no access to those environments and does not execute or approve the tests. It resumes only for an applicable POC correction recorded by MetLife.' })}
      <section class="p-uat-external__card" data-tour="test-app">
        <h2>MetLife testing after handover</h2>
        <ol><li>MetLife deploys the handed-over candidate in its controlled environments.</li><li>MetLife runs the generated cases and any additional scenarios, then records its own results and evidence.</li><li>If a POC fix is needed, MetLife sends the failed case, actual result and supporting evidence back to AIAE.</li></ol>
      </section>
      <section class="p-uat-external__card" data-tour="uat-cases">
        <h2>Generated cases supplied to MetLife <small>${cases.length} draft cases</small></h2>
        <p>Draft SIT, QA and UAT material — not executed by AIAE. MetLife keeps authoritative test evidence in its own systems.</p>
        <details><summary>View case IDs and scenarios</summary><ul class="p-uat-external__cases">${cases.map(function (item) { return h`<li><code>${item.id}</code><span>${item.title}</span></li>`; })}</ul></details>
      </section>
      <section class="p-uat-external__card" data-tour="uat-results">
        <h2>Return results for a POC fix</h2>
        <p>MetLife records an applicable POC correction here. Environment, integration and access issues stay with MetLife. This local prototype saves the correction details and file name in this browser; it does not transfer the file.</p>
        <form data-form="uat-return-results" class="p-uat-external__form">
          <label>Failed case ID <input name="caseIds" type="text" required placeholder="For example: UAT-01"></label>
          <label>Requirement ID <input name="requirementId" type="text" required placeholder="For example: REQ-01"></label>
          <label>Candidate commit <input name="candidateCommit" type="text" required placeholder="Exact tested commit"></label>
          <label>MetLife environment <select name="environment" required><option value="">Select environment</option><option value="SIT">SIT</option><option value="QA">QA</option><option value="UAT">UAT</option></select></label>
          <label class="p-uat-external__summary">Expected result <textarea name="expected" rows="2" required></textarea></label>
          <label class="p-uat-external__summary">Actual result <textarea name="actual" rows="2" required></textarea></label>
          <label>Severity <select name="severity" required><option value="">Select severity</option><option value="critical">Critical</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></label>
          <label>MetLife owner <input name="owner" type="text" required placeholder="Name or team"></label>
          <label class="p-uat-external__summary">Results evidence <input name="resultsFile" type="file" accept=".pdf,.csv,.xlsx,.xls,.json,.txt,.docx" required></label>
          ${ui().button({ label: 'Record POC correction', variant: 'primary', type: 'submit' })}
        </form>
        ${returns.length ? h`<h3>POC corrections recorded by MetLife</h3><ul class="p-uat-external__returns">${returns.map(function (item) { return h`<li><strong>${item.caseIds} · ${item.requirementId || 'Requirement pending'}</strong><span>${item.environment || 'Environment pending'} · ${item.candidateCommit || 'Commit pending'} · ${item.severity || 'Severity pending'} · Owner: ${item.owner || 'Pending'}</span><span>Expected: ${item.expected || 'Not recorded'} · Actual: ${item.actual || item.summary || 'Not recorded'}</span><span>Evidence reference: ${item.fileName}</span></li>`; })}</ul>` : ''}
      </section>
    </div>`;
  }
  function renderTesting(ctx) {
    var sim = simState(ctx, { illus: 'locked', emptyTitle: "Your test app isn't set up yet", emptyBody: 'Set up the test app and invite testers first.', emptyActions: [{ label: 'Go to release', variant: 'primary', href: href(ctx, 'release') }] });
    if (sim) return sim;
    var x = u(ctx);
    if (!x.deployed) {
      if (running(ctx, 'uat.deploy')) {
        var j = job(ctx, 'uat.deploy');
        return h`<div class="p-uat-stack"><div class="p-uat-hero">${ui().progressBar(j.progress, { size: 6, tone: 'ai', label: 'Setting up the test app', autoTone: false })}<p class="u-muted">${(j.steps && j.steps[j.stepIndex] && j.steps[j.stepIndex].label) || 'Setting up live test app...'}</p></div></div>`;
      }
      UL.startTesting(ctx.sys, Date.now());
      x = u(ctx);
    }
    var tab = ['app', 'scenarios', 'issues'].indexOf(ctx.params.tab) !== -1 ? ctx.params.tab : 'scenarios';
    var cnt = UL.counts(ctx.sys);
    var tabs = ui().tabs({ id: 'p-uat-tabs', label: 'User testing', active: tab, items: [
      { key: 'scenarios', label: 'Scenarios & Test Cases', count: cnt.accepted + '/' + cnt.total, href: href(ctx, 'testing', { tab: 'scenarios' }), tour: 'uat-scenarios' },
      { key: 'app', label: 'Test app screens', href: href(ctx, 'testing', { tab: 'app' }) },
      { key: 'issues', label: 'Issues', count: cnt.open, href: href(ctx, 'testing', { tab: 'issues' }), tour: 'uat-issues' }
    ] });
    var body = tab === 'app' ? tabApp(ctx) : tab === 'issues' ? tabIssues(ctx) : tabScenarios(ctx);
    var g = ctx.sys.gates.uat;
    var isApproved = g.status === 'approved';
    var approverNames = [pname(ctx.sys.approvers.uatBiz), pname(ctx.sys.approvers.uatTech)].join(' and ');
    var footer = h`<footer class="p-context-package-doc__review u-pkg-footer" data-tour="uat-approval-footer">
      <div>
        <strong>${isApproved ? 'User testing signed off · Version ' + versionNo(ctx) + ' ready for production' : 'Sign off user testing · Version ' + versionNo(ctx)}</strong>
        <span>${isApproved ? 'Signed off by ' + approverNames + '. System is approved for production deployment.' : 'Review all test scenarios, observe actual outputs, and record tester feedback before production sign-off.'}</span>
      </div>
      <div class="u-pkg-actions">
        ${!isApproved ? h`<button type="button" class="c-btn c-btn--secondary" data-action="uat-request-changes">${icon('chat', { size: 14 })}<span>Request changes</span></button>` : ''}
        ${!isApproved ? h`<button type="button" class="c-btn c-btn--approve c-btn--lg" data-action="uat-signoff">${icon('check', { size: 16 })}<span>Sign off User Testing</span></button>` : h`<a class="c-btn c-btn--primary c-btn--lg" href="${ctx.nav.href('operations', { sys: ctx.sys.id, view: 'overview' })}"><span>Go to Live Monitoring</span>${icon('arrow-right', { size: 14 })}</a>`}
      </div>
    </footer>`;
    return h`<div class="p-uat-stack">${headerStrip(ctx)}${testerNote(ctx)}${testUrlCard(ctx)}
      <div class="p-uat-layout"><div class="p-uat-layout__main">${tabs}${body}${footer}</div>${signoffPanel(ctx)}</div></div>`;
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
    },
    'uat-quick-pass': function (ctx, el) {
      var id = el.dataset.id;
      commitSys(ctx, 'Mark passed', function (sys) {
        UL.slice(sys).scenarios[id] = { status: 'passed', at: Date.now(), by: ctx.user.id };
        UL.syncMilestones(sys);
      });
      ui().toast({ tone: 'success', text: id + ' marked passed.' });
    },
    'uat-request-changes': function (ctx) {
      var curV = versionNo(ctx);
      var topic = 'User Testing (UAT) · Version ' + curV;
      var placeholder = 'Describe what needs to change from user testing…';
      var initialMsg = 'What changes would you like to request from User Testing? Describe any issue, screen flow, wording, or validation adjustment below.';
      var chips = [
        'Fix date format on lead profile',
        'Add Hindi confirmation SMS template',
        'Adjust priority scoring threshold',
        'Update quiet hours notification banner'
      ];
      if (AIAE.shell && AIAE.shell.openAsk) {
        AIAE.shell.openAsk(true, {
          mode: 'request-changes',
          gate: 'uat',
          stage: 'uat',
          title: 'Request changes from User Testing',
          topic: topic,
          placeholder: placeholder,
          initialMessage: initialMsg,
          chips: chips
        });
      } else {
        ui().requestChangesSheet(ctx, 'uat', {
          title: 'Request changes from User Testing',
          topic: topic,
          placeholder: placeholder,
          initialMessage: initialMsg,
          chips: chips
        });
      }
    },
    'uat-copy-live-url': function () {
      var el = document.getElementById('p-uat-live-url');
      var text = el ? el.value : '';
      var done = function () { ui().toast({ tone: 'success', text: 'Test application URL copied.' }); };
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { if (el) { el.select(); document.execCommand('copy'); } done(); });
        else { if (el) { el.select(); document.execCommand('copy'); } done(); }
      } catch (e) { done(); }
    },
    'uat-submit-feedback': function (ctx, el) {
      var card = el.closest ? el.closest('.p-uat-sc-card') : null;
      var id = el.getAttribute('data-id');
      if (!card || !id) return;
      var ta = card.querySelector('textarea[name="feedback"]');
      var fbText = ta ? String(ta.value || '').trim() : '';
      var rad = card.querySelector('input[name="res-' + id + '"]:checked');
      var resVal = rad ? rad.value : 'passed';
      commitSys(ctx, 'Record tester feedback', function (sys) {
        var x = UL.slice(sys);
        x.scenarios[id] = {
          status: resVal,
          feedback: fbText,
          feedbackAt: Date.now(),
          feedbackBy: ctx.user ? ctx.user.id : 'priya',
          at: Date.now()
        };
        UL.syncMilestones(sys);
      });
      ui().toast({ tone: resVal === 'passed' ? 'success' : 'warning', text: 'Feedback saved and ' + id + ' marked ' + resVal + '.' });
    },
    'uat-edit-feedback': function (ctx, el) {
      var card = el.closest ? el.closest('.p-uat-sc-card') : null;
      if (!card) return;
      var form = card.querySelector('.p-uat-feedback-form');
      var bubble = card.querySelector('.p-uat-feedback-bubble');
      if (form) form.hidden = false;
      if (bubble) bubble.hidden = true;
    },
    'uat-insert-chip': function (ctx, el) {
      var card = el.closest ? el.closest('.p-uat-sc-card') : null;
      if (!card) return;
      var ta = card.querySelector('textarea[name="feedback"]');
      if (ta) {
        var text = el.getAttribute('data-text') || el.textContent;
        ta.value = ta.value ? (ta.value + '. ' + text) : text;
        ta.focus();
      }
    }
  };
  var forms = {
    'uat-return-results': function (ctx, form, data) {
      var file = data.resultsFile;
      var caseIds = String(data.caseIds || '').trim();
      var requirementId = String(data.requirementId || '').trim();
      var candidateCommit = String(data.candidateCommit || '').trim();
      var environment = String(data.environment || '');
      var expected = String(data.expected || '').trim();
      var actual = String(data.actual || '').trim();
      var severity = String(data.severity || '');
      var owner = String(data.owner || '').trim();
      if (!caseIds || !requirementId || !candidateCommit || ['SIT', 'QA', 'UAT'].indexOf(environment) === -1 ||
        !expected || !actual || ['critical', 'high', 'medium', 'low'].indexOf(severity) === -1 || !owner || !file || !file.name) {
        ui().toast({ tone: 'warning', text: 'Complete the failed case, candidate, environment, outcome, severity, owner and evidence.' });
        return;
      }
      commitSys(ctx, 'Record MetLife results return', function (sys) {
        sys.uat = sys.uat || {};
        sys.uat.feedbackPackages = sys.uat.feedbackPackages || [];
        sys.uat.feedbackPackages.push({
          caseIds: caseIds, requirementId: requirementId, candidateCommit: candidateCommit,
          environment: environment, expected: expected, actual: actual, severity: severity,
          owner: owner, fileName: file.name, classification: 'applicable-poc-correction',
          route: 'build-stage-06', status: 'reported', at: Date.now()
        });
      });
      ui().toast({ tone: 'success', text: 'POC correction reference recorded in this browser for AIAE review.' });
    },
    'uat-save-case': function (ctx, form, data) {
      var id = form.getAttribute('data-case-id');
      var validation = !String(data.actual || '').trim() ? 'Enter the actual result.'
        : (data.outcome !== 'passed' && data.outcome !== 'failed' && data.outcome !== 'blocked') ? 'Select Pass, Fail or Blocked.'
          : (data.outcome === 'failed' && !String(data.comment || '').trim()) ? 'Add feedback for a failed test case.'
            : (data.outcome === 'blocked' && !String(data.comment || '').trim()) ? 'Say what blocked this test case.' : '';
      if (validation) {
        manualErrors[id] = validation;
        var error = form.querySelector('[data-uat-error]');
        if (!error) {
          error = document.createElement('p');
          error.className = 'p-uat-manual-error';
          error.setAttribute('data-uat-error', '');
          error.setAttribute('role', 'alert');
          var actions = form.querySelector('.p-uat-manual-actions');
          form.insertBefore(error, actions || null);
        }
        error.textContent = validation;
        return;
      }
      var result = commitSys(ctx, 'Record UAT test case', function (sys) {
        return UL.recordCase(sys, id, { actual: data.actual, comment: data.comment, outcome: data.outcome }, ctx.user && ctx.user.id, Date.now());
      });
      if (!result || !result.ok) {
        manualErrors[id] = (result && result.error) || 'Complete this test case.';
        ctx.rerender();
        return;
      }
      delete manualErrors[id];
      ui().toast({ tone: result.record.outcome === 'passed' ? 'success' : 'warning', text: id + ' result saved.' });
    },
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
    stage: 'uat', stageLock: false, eyebrow: 'MetLife-owned activity · after AIAE handover', requiresSystem: true, layout: 'dashboard',
    views: {
      testing: {
        title: function () { return 'MetLife SIT and UAT'; },
        subtitle: function () { return 'MetLife tests in its own environments and returns results when a POC fix is needed.'; },
        status: function () { return 'done'; },
        render: renderManualTesting
      }
    },
    defaultView: function () { return 'testing'; },
    actions: actions, forms: forms
  });

  document.addEventListener('input', function (ev) {
    var field = ev.target;
    if (AIAE.preview || !field || !field.matches || !field.matches('[data-uat-draft]')) return;
    var form = field.closest('form[data-form="uat-save-case"]');
    if (!form) return;
    var ctx = AIAE.ctx();
    if (!ctx || ctx.pageKey !== 'uat' || !ctx.sys) return;
    var id = form.getAttribute('data-case-id');
    var patch = {};
    patch[field.name] = field.value;
    UL.saveCaseDraft(ctx.sys, id, patch);
    AIAE.store.persist();
  });
})();
