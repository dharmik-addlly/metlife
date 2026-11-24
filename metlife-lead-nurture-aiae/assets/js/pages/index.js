/* AIAE Lead Management — pages/index.js. Owner: package B1.
 * S01 simulated sign-in (states redirecting · not-provisioned · expired · signedout).
 * No app shell. ?sim=redirecting|not-provisioned|expired|signedout|loading|empty|error. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var MARK = '<svg class="p-index-mark" viewBox="0 0 34 36" aria-hidden="true" focusable="false"><path fill="#0090DA" d="M3 2c10 0 17 12 17 23v9H3z"/><path fill="#A4CE4E" d="M31 2c-10 0-17 12-17 23v9h17z"/></svg>';
  var ENTRA = '<svg class="p-index-entra" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="#7FC1EA" d="M12 2 3 13.2l9 5.3z"/><path fill="#0090DA" d="M12 2v16.5l9-5.3z"/><path fill="#0061A0" d="M3 13.2 12 22l9-8.8-9 5.3z"/></svg>';
  var STEPS = [
    { n: 1, title: 'Describe your requirements', body: 'Bring your business requirements, workflows and permitted sources.',
      art: '<rect x="10" y="8" width="26" height="32" rx="3" class="p-index-a1"/><rect x="15" y="15" width="16" height="2.5" rx="1.2" class="p-index-a2"/><rect x="15" y="21" width="12" height="2.5" rx="1.2" class="p-index-a2"/><rect x="15" y="27" width="14" height="2.5" rx="1.2" class="p-index-a2"/><path d="M42 30v-12m-5 5 5-5 5 5" class="p-index-a3"/>' },
    { n: 2, title: 'Generate and check', body: 'AI agents help design, plan, build and check your lead-management application.',
      art: '<circle cx="24" cy="24" r="13" class="p-index-a1"/><path d="M24 15q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9z" class="p-index-a4"/><circle cx="44" cy="12" r="3" class="p-index-a5"/><circle cx="46" cy="34" r="2.5" class="p-index-a5"/>' },
    { n: 3, title: 'Review and hand over', body: 'Named people approve required stages. MetLife owns formal QA, UAT and acceptance after handover.',
      art: '<rect x="8" y="10" width="40" height="28" rx="4" class="p-index-a1"/><path d="m18 24 6 6 12-12" class="p-index-a6"/>' }
  ];
  var redirecting = false;
  var pendingUser = null;
  /* Sample accounts on the sign-in picker. The first is the standard demo user. */
  var ACCOUNTS = [
    { id: 'u-aiko', note: 'The standard walkthrough: Business Owner in the Japan sample workspace.', icon: 'user' },
    { id: 'p-admin', note: 'Reads conversations in the Japan sample workspace. Read-only: cannot approve or change anything.', icon: 'shield-check', admin: true }
  ];
  function defaultUserId() {
    var ppl = (AIAE.registry && AIAE.registry.people) || {};
    var id = Object.keys(ppl).filter(function (k) { return ppl[k].demoUser; })[0];
    return id || 'u-aiko';
  }

  function brandPanel() {
    return h`<section class="p-index-brand" aria-label="About AIAE Lead Management">
      <div class="p-index-brand__top">${raw(MARK)}<span class="p-index-brand__metlife">MetLife</span><span class="p-index-brand__div" aria-hidden="true"></span><span class="p-index-brand__product">AIAE Lead Management</span></div>
      <div class="p-index-brand__body">
        <h2 class="p-index-brand__title">Generate and review lead-management applications across markets with AI assistance and human approval.</h2>
        <p class="p-index-brand__lede">Bring requirements and permitted sources to create an application. AI agents assist with the work; named people approve required stages.</p>
        <ol class="p-index-steps">${STEPS.map(function (s, i) {
          return h`<li class="p-index-step" style="--i:${i}"><span class="p-index-step__art"><svg viewBox="0 0 56 48" aria-hidden="true" focusable="false">${raw(s.art)}</svg></span><span class="p-index-step__text"><span class="p-index-step__n">Step ${s.n}</span><span class="p-index-step__title">${s.title}</span><span class="p-index-step__body">${s.body}</span></span></li>`;
        })}</ol>
      </div>
      <p class="p-index-brand__foot">Demo environment · sample data only. Nothing connects to MetLife systems or customers.</p>
    </section>`;
  }

  function authFrame(ctx, inner) {
    return h`<div class="p-index-split">${brandPanel()}<section class="p-index-side"><div class="p-index-card">${inner}</div>
      <footer class="p-index-foot"><span>AIAE · AI-first Adaptive Engineering</span><span aria-hidden="true">·</span><span>MetLife internal</span></footer></section></div>`;
  }

  function signIn(ctx) {
    var ui = ctx.ui;
    var sim = ctx.sim;
    var busy = redirecting || sim === 'redirecting';
    var alert = '';
    if (sim === 'not-provisioned') alert = ui.banner({ tone: 'warning', title: 'Sample state: access not provisioned', body: 'This simulated state holds entry. MetLife manages enterprise identity, sign-in and role validation; required POC permissions still apply. Use the internal access process for guidance.', actions: [ui.button({ label: 'Access guidance', size: 'sm', variant: 'secondary', action: 'p-index-request' })] });
    else if (sim === 'expired') alert = ui.banner({ tone: 'info', title: 'Sample state: session expired', body: 'This simulated session has expired. Try the demo sign-in again to continue.', actions: [ui.button({ label: 'Sign in again', size: 'sm', variant: 'secondary', action: 'p-index-sso' })] });
    else if (sim === 'signedout') alert = ui.banner({ tone: 'success', title: 'Sample state: signed out', body: 'Try the demo sign-in again whenever you are ready.' });
    else if (sim === 'error') alert = ui.banner({ tone: 'danger', title: 'Sample state: sign-in error', body: 'This simulated sign-in did not complete. Nothing was changed. Try again.', actions: [ui.button({ label: 'Try again', size: 'sm', variant: 'secondary', action: 'p-index-sso' })] });
    var body = busy
      ? h`<div class="p-index-redirect" role="status" aria-live="polite"><span class="c-spinner p-index-redirect__spin" aria-hidden="true"></span><p class="p-index-redirect__title">Opening the sample workspace…</p><p class="p-index-redirect__sub">No identity or permission check is performed in this prototype.</p></div>`
      : sim === 'not-provisioned' ? h`<p role="status">Demo entry is held in this sample access state.</p>`
      : h`<button type="button" class="c-btn c-btn--primary c-btn--lg c-btn--block p-index-sso" data-action="p-index-sso" data-tour="sso-button" autofocus>${raw(ENTRA)}<span class="c-btn__label">Try Microsoft SSO (demo)</span></button>
        <button type="button" class="c-btn c-btn--secondary c-btn--lg c-btn--block" data-action="p-index-sso" data-account="other"><span class="c-btn__label">Use another sample account</span></button>`;
    return authFrame(ctx, h`
      <div class="p-index-card__brand">${raw(MARK)}</div>
      <div data-tour="index-page-intro"><h1 class="p-index-card__title">Sign in to AIAE Lead Management</h1>
      <p class="p-index-card__sub">Explore the platform with sample data, from business requirements to development checks and handover.</p></div>
      <p class="p-index-card__sub">Project: Japan lead-management POC</p>
      ${alert ? h`<div class="p-index-alert">${alert}</div>` : ''}
      <div class="p-index-actions">${body}</div>
      ${busy ? h`<span data-tour="sso-button" class="p-index-tourhold"></span>` : ''}
      <p class="p-index-help">${ctx.ui.icon('shield-check', { size: 14 })}<span>Explore the platform as a sample user. This prototype does not authenticate users or verify permissions. Enterprise identity, sign-in and role validation are MetLife setup dependencies.</span></p>
      <p class="p-index-help p-index-help--link">Need access? <button type="button" class="c-link-btn" data-action="p-index-request">View access guidance</button></p>`);
  }

  function accountPicker(ctx) {
    var ui = ctx.ui;
    ui.modal.open({
      title: 'Choose a sample account', size: 'sm',
      description: 'Sample people only. Choosing an account changes the demo persona; no identity or permission is checked.',
      secondary: { label: 'Cancel' },
      body: h`<ul class="p-index-accounts">${ACCOUNTS.map(function (a) {
        var p = AIAE.person(a.id) || { name: a.id };
        return h`<li><button type="button" class="p-index-account" data-action="p-index-account" data-user="${a.id}">
          ${ui.avatar(p, { size: 40, decorative: true })}
          <span class="p-index-account__text"><span class="p-index-account__name">${p.name}<span class="p-index-account__role">${p.roleLabel || ''}${a.admin ? '' : ' · standard demo user'}</span></span><span class="p-index-account__note">${a.note}</span></span>
          ${ui.icon('arrow-right', { size: 16 })}
        </button></li>`;
      })}</ul>`
    });
  }

  function finishSignIn(ctx) {
    redirecting = false;
    var userId = pendingUser || defaultUserId();
    pendingUser = null;
    var person = AIAE.person(userId);
    /* Sign-in selects the Japan example workspace; other market links remain available. */
    var home = AIAE.HOME_WORKSPACE || 'ws-jp-digital-sales';
    var target = home;
    AIAE.store.commit('Sign in', function (st) { st.session.signedIn = true; st.session.workspaceId = target; st.session.userId = userId; });
    AIAE.nav.go(person && person.admin ? 'admin' : 'systems', { ws: target });
  }

  AIAE.page('index', {
    shell: false,
    requiresSystem: false,
    views: {
      'sign-in': { label: 'Sign in', render: signIn }
    },
    defaultView: function () { return 'sign-in'; },
    actions: {
      'p-index-sso': function (ctx, el) {
        if (redirecting) return;
        if (ctx.sim === 'not-provisioned') return;
        if (el && el.getAttribute && el.getAttribute('data-account') === 'other') { accountPicker(ctx); return; }
        pendingUser = null;
        redirecting = true;
        ctx.rerender();
        var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        setTimeout(function () { finishSignIn(AIAE.ctx()); }, reduce ? 400 : 1200);
      },
      'p-index-account': function (ctx, el) {
        var id = el && el.getAttribute && el.getAttribute('data-user');
        if (!id || redirecting || ctx.sim === 'not-provisioned') return;
        ctx.ui.modal.close();
        pendingUser = id;
        redirecting = true;
        ctx.rerender();
        var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        setTimeout(function () { finishSignIn(AIAE.ctx()); }, reduce ? 400 : 1200);
      },
      'p-index-request': function (ctx) {
        ctx.ui.modal.open({
          title: 'Access guidance for the sample state', size: 'sm',
          body: h`<p>This prototype does not check access. Enterprise identity, sign-in and role validation are MetLife setup dependencies. MetLife manages required POC permissions through its internal access process.</p>`,
          primary: 'Close'
        });
      },
      'p-index-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-index-signout': function () {
        AIAE.store.commit('Sign out', function (st) { st.session.signedIn = false; });
        AIAE.nav.setView('sign-in', { sim: 'signedout' });
      }
    }
  });
})();
