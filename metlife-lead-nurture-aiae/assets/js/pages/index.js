/* AIAE Lead Management — pages/index.js. Owner: package B1.
 * S01 simulated sign-in (states redirecting · not-provisioned · expired · signedout).
 * No app shell. ?sim=redirecting|not-provisioned|expired|signedout|loading|empty|error. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var MARK = '<svg class="p-index-mark" viewBox="0 0 34 36" aria-hidden="true" focusable="false"><path fill="#0090DA" d="M3 2c10 0 17 12 17 23v9H3z"/><path fill="#A4CE4E" d="M31 2c-10 0-17 12-17 23v9h17z"/></svg>';
  var STEPS = [
    { n: '01', title: 'Describe what you need', body: 'Bring your requirements and workflows.' },
    { n: '02', title: 'Let AI do the groundwork', body: 'Design, build and check your application.' },
    { n: '03', title: 'Review and hand over', body: 'Your team approves the work at each stage.' }
  ];
  var redirecting = false;
  var checkingPassword = false;
  var pendingUser = null;
  /* Public demo credentials only; this static prototype has no authentication server. */
  var DEMO_PASSWORD = 'Demo123!';
  function demoAccounts(ctx) {
    var accounts = [{id:'p-admin',email:'ishaan.verma@example.com'}];
    Object.values(AIAE.registry.workspaces).forEach(function (workspace) {
      AIAE.workspaceAccess.members(ctx.session, workspace).forEach(function (member) {
        var person = AIAE.person(member.userId);
        if (!person || member.account || person.admin || person.market !== workspace.market) return;
        if (!member.screenRoles && !AIAE.workspaceAccess.isAdmin(person,workspace.id,ctx.session) && !['u-aiko','p-yuki','p-kenji'].includes(person.id)) return;
        accounts.push({id:person.id, email:AIAE.workspaceAccess.directoryEmail(person)});
      });
    });
    return accounts;
  }

  function brandPanel() {
    return h`<section class="p-index-brand" aria-label="About AIAE Lead Management">
      <div class="p-index-brand__top">${raw(MARK)}<span class="p-index-brand__metlife">MetLife</span><span class="p-index-brand__div" aria-hidden="true"></span><span class="p-index-brand__product">AIAE Lead Management</span></div>
      <div class="p-index-brand__body">
        <p class="p-index-brand__eyebrow">AI-assisted engineering</p>
        <h2 class="p-index-brand__title">From requirements<br><span>to ready for review.</span></h2>
        <p class="p-index-brand__lede">Create lead-management applications with AI assistance and human oversight.</p>
        <ol class="p-index-steps">${STEPS.map(function (s) {
          return h`<li class="p-index-step"><span class="p-index-step__n" aria-hidden="true">${s.n}</span><span class="p-index-step__text"><span class="p-index-step__title">${s.title}</span><span class="p-index-step__body">${s.body}</span></span></li>`;
        })}</ol>
      </div>
      <p class="p-index-brand__foot">Demo environment <span aria-hidden="true">·</span> Sample data only</p>
    </section>`;
  }

  function authFrame(ctx, inner) {
    return h`<div class="p-index-split">${brandPanel()}<section class="p-index-side"><div class="p-index-card">${inner}</div></section></div>`;
  }

  function signIn(ctx) {
    var ui = ctx.ui;
    var sim = ctx.sim;
    var busy = redirecting || sim === 'redirecting';
    var alert = '';
    if (sim === 'not-provisioned') alert = ui.banner({ tone: 'warning', title: 'Sample state: access not provisioned', body: 'This simulated state holds entry. MetLife manages enterprise identity, sign-in and role validation; required POC permissions still apply. Use the internal access process for guidance.', actions: [ui.button({ label: 'Access guidance', size: 'sm', variant: 'secondary', action: 'p-index-request' })] });
    else if (sim === 'expired') alert = ui.banner({ tone: 'info', title: 'Sample state: session expired', body: 'This simulated session has expired. Try the demo sign-in again to continue.', actions: [ui.button({ label: 'Sign in again', size: 'sm', variant: 'secondary', action: 'p-index-retry' })] });
    else if (sim === 'signedout') alert = ui.banner({ tone: 'success', title: 'Sample state: signed out', body: 'Try the demo sign-in again whenever you are ready.' });
    else if (sim === 'error') alert = ui.banner({ tone: 'danger', title: 'Sample state: sign-in error', body: 'This simulated sign-in did not complete. Nothing was changed. Try again.', actions: [ui.button({ label: 'Try again', size: 'sm', variant: 'secondary', action: 'p-index-retry' })] });
    var body = busy
      ? h`<div class="p-index-redirect" role="status" aria-live="polite"><span class="c-spinner p-index-redirect__spin" aria-hidden="true"></span><p class="p-index-redirect__title">Opening the sample workspace…</p><p class="p-index-redirect__sub">Opening your demo account. No MetLife connection is made.</p></div>`
      : sim === 'not-provisioned' ? h`<p role="status">Demo entry is held in this sample access state.</p>`
      : h`<form class="p-index-login" data-form="p-index-login" data-tour="login-form">
          ${ui.input({ name: 'email', label: 'Email address', type: 'email', size: 'lg', autocomplete: 'username', required: true, placeholder: 'you@example.com' })}
          ${ui.input({ name: 'password', label: 'Password', type: 'password', size: 'lg', autocomplete: 'current-password', required: true })}
          <p class="c-field-error" id="p-index-login-error" role="alert" hidden></p>
          <button type="submit" class="c-btn c-btn--primary c-btn--lg c-btn--block"><span class="c-btn__label">Sign in</span>${ui.icon('arrow-right', { size: 16 })}</button>
        </form>
        <details class="p-index-demo"><summary>Demo accounts</summary>
          <ul class="p-index-accounts">${demoAccounts(ctx).map(function (a) {
            var person = AIAE.person(a.id);
            var marketAdmin = !person.admin && AIAE.marketOptions.find(function (option) { return AIAE.workspaceAccess.isAdmin(person,option.id,ctx.session); });
            return h`<li><strong>${person.name}${person.admin ? ' (Regional admin)' : marketAdmin ? ' (Market admin)' : ''}</strong><br>${a.email}${person.admin ? h`<p>Switch between markets and manage user access.</p>` : marketAdmin ? h`<p>Manage users and projects in <span>${marketAdmin.name}</span> only.</p>` : ''}</li>`;
          })}</ul>
          <p>Demo password: <code>${DEMO_PASSWORD}</code></p>
        </details>`;
    return authFrame(ctx, h`
      <div class="p-index-card__heading" data-tour="index-page-intro"><p class="p-index-card__product">AIAE Lead Management</p><h1 class="p-index-card__title">Welcome back</h1></div>
      ${alert ? h`<div class="p-index-alert">${alert}</div>` : ''}
      <div class="p-index-actions">${body}</div>
      ${busy ? h`<span data-tour="login-form" class="p-index-tourhold"></span>` : ''}`);
  }

  function finishSignIn(ctx) {
    redirecting = false;
    var userId = pendingUser;
    if (!userId) return;
    pendingUser = null;
    if (AIAE.preview) {
      // Resume saved work before leaving the tour; never save its staged sample data.
      AIAE.store.init({ nostore: ctx.params.nostore });
      AIAE.preview = false;
    }
    var person = AIAE.person(userId);
    if (!person) { ctx.rerender(); return; }
    var home = AIAE.marketOptions.find(function (option) { return person && option.market===person.market && AIAE.workspace(option.id); });
    var target = person.workspaceId || (home ? home.id : AIAE.HOME_WORKSPACE || 'ws-jp-digital-sales');
    AIAE.store.commit('Sign in', function (st) { st.session.signedIn = true; st.session.signedOut = false; st.session.workspaceId = target; st.session.userId = userId; });
    AIAE.nav.go('systems', { ws: person.admin ? 'all' : target });
  }

  AIAE.page('index', {
    shell: false,
    requiresSystem: false,
    views: {
      'sign-in': { label: 'Sign in', render: signIn }
    },
    defaultView: function () { return 'sign-in'; },
    forms: {
      'p-index-login': async function (ctx, form, data) {
        if (redirecting || checkingPassword || ctx.sim === 'not-provisioned' || !form.reportValidity()) return;
        var email = String(data.email || '').trim().toLowerCase();
        var member = AIAE.workspaceAccess.localUsers(ctx.session).find(function (m) { return m.account.person.email === email; });
        var demo = demoAccounts(ctx).find(function (a) { return a.email === email; });
        var id = demo && data.password === DEMO_PASSWORD ? demo.id : null;
        if (member) {
          checkingPassword = true;
          try {
            if (await AIAE.workspaceAccess.passwordHash(data.password, member.account.salt) === member.account.hash) id = member.userId;
          } catch (error) {
            AIAE.a11y.fieldError(form, form.elements.password, 'Sign-in verification is unavailable in this browser.');
            return;
          } finally { checkingPassword = false; }
        }
        if (!id) {
          form.elements.password.value = '';
          AIAE.a11y.fieldError(form, form.elements.password, 'Invalid email or password. Try a demo account.');
          return;
        }
        pendingUser = id;
        form.reset();
        redirecting = true;
        ctx.rerender();
        var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        setTimeout(function () { finishSignIn(AIAE.ctx()); }, reduce ? 400 : 1200);
      }
    },
    actions: {
      'p-index-request': function (ctx) {
        ctx.ui.modal.open({
          title: 'Access guidance for the sample state', size: 'sm',
          body: h`<p>This prototype does not check access. Enterprise identity, sign-in and role validation are MetLife setup dependencies. MetLife manages required POC permissions through its internal access process.</p>`,
          primary: 'Close'
        });
      },
      'p-index-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-index-signout': function () {
        AIAE.store.commit('Sign out', function (st) { st.session.signedIn = false; st.session.signedOut = true; });
        AIAE.nav.setView('sign-in', { sim: 'signedout' });
      }
    }
  });
})();
