/* AIAE Lead Management — pages/index.js. Owner: package B1.
 * S01 simulated sign-in (states redirecting · not-provisioned · expired · signedout).
 * No app shell. ?sim=redirecting|not-provisioned|expired|signedout|loading|empty|error. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var MARK = '<svg class="p-index-mark" viewBox="0 0 34 36" aria-hidden="true" focusable="false"><path fill="#0090DA" d="M3 2c10 0 17 12 17 23v9H3z"/><path fill="#A4CE4E" d="M31 2c-10 0-17 12-17 23v9h17z"/></svg>';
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
  var emailValue = '';
  var errors = {};
  var DEMO_PASSWORD = 'Demo@123';
  var ACCOUNTS = [
    { id: 'u-aiko', email: 'aiko.tanaka@aiae.example', workspace: 'ws-jp-digital-sales', project: 'jp-newsletter', label: 'Japan · Digital Sales' },
    { id: 'p-priya', email: 'priya.sharma@aiae.example', workspace: 'ws-in-digital-marketing', project: 'in-lead-nurturing', label: 'India · Lead Management System' },
    { id: 'p-admin', email: 'admin@aiae.example', workspace: 'ws-jp-digital-sales', project: 'jp-newsletter', label: 'Japan · Administrator' }
  ];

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
    var ui = ctx.ui, sim = ctx.sim, busy = redirecting || sim === 'redirecting';
    if (!emailValue) emailValue = ACCOUNTS[(ctx.ws && ctx.ws.market === 'IN') || (ctx.params && ctx.params.ws === 'ws-in-digital-marketing') ? 1 : 0].email;
    var held = sim === 'not-provisioned', alert = '';
    if (held) alert = ui.banner({ tone: 'warning', title: 'Access is not available', body: 'Contact your workspace administrator to request access.', actions: [ui.button({ label: 'Access guidance', size: 'sm', variant: 'secondary', action: 'p-index-request' })] });
    else if (sim === 'expired') alert = ui.banner({ tone: 'info', title: 'Your session has expired', body: 'Select Sign in to continue with your demo account.' });
    else if (sim === 'signedout') alert = ui.banner({ tone: 'success', title: 'You have signed out', body: 'Sign in again whenever you are ready.' });
    else if (sim === 'error') alert = ui.banner({ tone: 'danger', title: 'Sign-in could not be completed', body: 'Check your details and try again.' });
    var body = busy
      ? h`<div class="p-index-redirect" role="status" aria-live="polite"><span class="c-spinner p-index-redirect__spin" aria-hidden="true"></span><p class="p-index-redirect__title">Signing you in…</p><p class="p-index-redirect__sub">Opening your workspace.</p></div>`
      : h`<form class="p-index-form" data-form="p-index-sign-in" novalidate>
          ${errors.form ? h`<p class="p-index-form__error" role="alert">${ui.icon('alert-circle', { size: 16 })}<span>${errors.form}</span></p>` : ''}
          <div class="p-index-field"><label class="c-label" for="p-index-email">Email address</label><input class="c-input" id="p-index-email" name="email" type="email" autocomplete="username" inputmode="email" value="${emailValue}" required readonly aria-invalid="${String(!!errors.email)}"${raw(errors.email ? ' aria-describedby="p-index-email-error"' : '')}${raw(held ? ' disabled' : '')}>${errors.email ? h`<p class="p-index-field__error" id="p-index-email-error">${errors.email}</p>` : ''}</div>
          <div class="p-index-field"><label class="c-label" for="p-index-password">Password</label><div class="p-index-password"><input class="c-input" id="p-index-password" name="password" type="password" autocomplete="current-password" value="${DEMO_PASSWORD}" required readonly aria-invalid="${String(!!errors.password)}"${raw(errors.password ? ' aria-describedby="p-index-password-error"' : '')}${raw(held ? ' disabled' : '')}><button type="button" class="p-index-password__toggle" data-action="p-index-toggle-password" aria-controls="p-index-password" aria-label="Show password" aria-pressed="false"${raw(held ? ' disabled' : '')}>Show</button></div>${errors.password ? h`<p class="p-index-field__error" id="p-index-password-error">${errors.password}</p>` : ''}</div>
          ${ui.button({ label: 'Sign in', variant: 'primary', size: 'lg', type: 'submit', className: 'c-btn--block', disabled: held })}
        </form>`;
    return authFrame(ctx, h`
      <div class="p-index-card__brand">${raw(MARK)}</div>
      <div data-tour="index-page-intro"><h1 class="p-index-card__title">Sign in to AIAE Lead Management</h1><p class="p-index-card__sub">Your demo account is ready. Select Sign in to continue.</p></div>
      ${alert ? h`<div class="p-index-alert">${alert}</div>` : ''}
      <div class="p-index-actions" data-tour="sign-in-form">${body}</div>
      ${!busy ? h`<div class="p-index-demo"><button type="button" class="c-link-btn" data-action="p-index-demo-accounts-open"${raw(held ? ' disabled' : '')}>Switch demo account</button><p>Demo credentials are already filled in.</p></div>` : ''}
      <p class="p-index-help p-index-help--link">Need access? <button type="button" class="c-link-btn" data-action="p-index-request">View access guidance</button></p>`);
  }

  function accountPicker(ctx) {
    ctx.ui.modal.open({
      title: 'Choose a demo account', size: 'md',
      description: 'Choose a sample user to fill in the email and password, then select Sign in.',
      secondary: { label: 'Cancel' },
      body: h`<ul class="p-index-accounts">${ACCOUNTS.map(function (account) {
        var person = AIAE.person(account.id) || { name: account.id };
        return h`<li><button type="button" class="p-index-account" data-action="p-index-account" data-user="${account.id}">
          ${ctx.ui.avatar(person, { size: 40, decorative: true })}
          <span class="p-index-account__text"><span class="p-index-account__name">${person.name}<span class="p-index-account__role">${person.roleLabel || ''}</span></span><span class="p-index-account__email">${account.email}</span><span class="p-index-account__note">${account.label}</span></span>${ctx.ui.icon('arrow-right', { size: 16 })}
        </button></li>`;
      })}</ul>`
    });
  }

  function finishSignIn(ctx) {
    redirecting = false;
    var account = ACCOUNTS.filter(function (item) { return item.id === pendingUser; })[0];
    pendingUser = null;
    if (!account) return;
    var person = AIAE.person(account.id), params = ctx.params || {};
    AIAE.store.commit('Sign in', function (state) {
      state.session.signedIn = true;
      state.session.workspaceId = account.workspace;
      state.session.userId = account.id;
    });
    var route = { ws: account.workspace, sys: null, tsys: null, at: null, atsys: null, tour: null, tourId: null, sim: null };
    if (!(person && person.admin) && (params.tourId || params.tour !== undefined)) {
      var steps = AIAE.registry.tourSteps || [];
      var intro = steps.findIndex(function (step) { return step.id === 'T03I'; });
      if (intro >= 0) { route.tour = intro; route.tourId = steps[intro].id; route.tsys = account.project; }
    }
    AIAE.nav.go(person && person.admin ? 'admin' : 'systems', route);
  }

  AIAE.page('index', {
    shell: false,
    requiresSystem: false,
    views: { 'sign-in': { label: 'Sign in', render: signIn } },
    defaultView: function () { return 'sign-in'; },
    actions: {
      'p-index-demo-accounts-open': function (ctx) { if (!redirecting && ctx.sim !== 'not-provisioned') accountPicker(ctx); },
      'p-index-account': function (ctx, el) {
        var account = ACCOUNTS.filter(function (item) { return item.id === el.dataset.user; })[0];
        if (!account || redirecting || ctx.sim === 'not-provisioned') return;
        ctx.ui.modal.close();
        emailValue = account.email;
        errors = {};
        ctx.rerender();
        var input = document.getElementById('p-index-password');
        if (input) input.value = DEMO_PASSWORD;
        setTimeout(function () { var button = document.querySelector('.p-index-form button[type="submit"]'); if (button) button.focus(); }, 250);
      },
      'p-index-toggle-password': function (ctx, el) {
        var input = document.getElementById('p-index-password');
        if (!input) return;
        var showing = input.type === 'password';
        input.type = showing ? 'text' : 'password';
        el.textContent = showing ? 'Hide' : 'Show';
        el.setAttribute('aria-label', showing ? 'Hide password' : 'Show password');
        el.setAttribute('aria-pressed', String(showing));
      },
      'p-index-request': function (ctx) {
        ctx.ui.modal.open({ title: 'Request workspace access', size: 'sm', body: h`<p>Contact your workspace administrator to request an account or reset your sign-in details. For this prototype, Switch demo account selects another sample user.</p>`, primary: 'Close' });
      },
      'p-index-retry': function () { redirecting = false; errors = {}; AIAE.nav.setView('sign-in', { sim: null }); },
      'p-index-signout': function () {
        AIAE.store.commit('Sign out', function (state) { state.session.signedIn = false; });
        AIAE.nav.setView('sign-in', { sim: 'signedout' });
      }
    },
    forms: {
      'p-index-sign-in': function (ctx, form, data) {
        if (redirecting || ctx.sim === 'not-provisioned') return;
        emailValue = String(data.email || '').trim().toLowerCase();
        var validPassword = data.password === DEMO_PASSWORD;
        var hasPassword = !!data.password;
        delete data.password;
        form.elements.password.value = '';
        errors = {};
        if (!emailValue) errors.email = 'Enter your email address.';
        else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailValue)) errors.email = 'Enter a valid email address.';
        if (!hasPassword) errors.password = 'Enter your password.';
        var account = ACCOUNTS.filter(function (item) { return item.email === emailValue; })[0];
        if (!errors.email && !errors.password && (!account || !validPassword)) errors.form = 'Email or password is incorrect. Switch demo account to try the sample sign-in.';
        if (Object.keys(errors).length) {
          ctx.rerender();
          var field = document.getElementById(errors.email ? 'p-index-email' : 'p-index-password');
          if (field) field.focus();
          return;
        }
        pendingUser = account.id;
        redirecting = true;
        ctx.rerender();
        var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        setTimeout(function () { finishSignIn(AIAE.ctx()); }, reduce ? 400 : 900);
      }
    }
  });
})();
