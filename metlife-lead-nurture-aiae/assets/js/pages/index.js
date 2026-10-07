/* AIAE Lead Nurturing — pages/index.js. Owner: package B1.
 * S01 sign-in (MetLife SSO; states redirecting · not-provisioned · expired · signedout) and S02 workspace picker.
 * No app shell. ?sim=redirecting|not-provisioned|expired|signedout|loading|empty|error. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var MARK = '<svg class="p-index-mark" viewBox="0 0 34 36" aria-hidden="true" focusable="false"><path fill="#0090DA" d="M3 2c10 0 17 12 17 23v9H3z"/><path fill="#A4CE4E" d="M31 2c-10 0-17 12-17 23v9h17z"/></svg>';
  var ENTRA = '<svg class="p-index-entra" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="#7FC1EA" d="M12 2 3 13.2l9 5.3z"/><path fill="#0090DA" d="M12 2v16.5l9-5.3z"/><path fill="#0061A0" d="M3 13.2 12 22l9-8.8-9 5.3z"/></svg>';
  var STEPS = [
    { n: 1, title: 'Describe your system', body: 'Upload what you already have: briefs, BRDs, transcripts and data sources.',
      art: '<rect x="10" y="8" width="26" height="32" rx="3" class="p-index-a1"/><rect x="15" y="15" width="16" height="2.5" rx="1.2" class="p-index-a2"/><rect x="15" y="21" width="12" height="2.5" rx="1.2" class="p-index-a2"/><rect x="15" y="27" width="14" height="2.5" rx="1.2" class="p-index-a2"/><path d="M42 30v-12m-5 5 5-5 5 5" class="p-index-a3"/>' },
    { n: 2, title: 'AI agents analyse, design and build', body: 'AIAE confirms what it understood, asks what is missing and designs the system.',
      art: '<circle cx="24" cy="24" r="13" class="p-index-a1"/><path d="M24 15q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9z" class="p-index-a4"/><circle cx="44" cy="12" r="3" class="p-index-a5"/><circle cx="46" cy="34" r="2.5" class="p-index-a5"/>' },
    { n: 3, title: 'You approve and monitor', body: 'A named MetLife person approves every stage before the next one starts.',
      art: '<rect x="8" y="10" width="40" height="28" rx="4" class="p-index-a1"/><path d="m18 24 6 6 12-12" class="p-index-a6"/>' }
  ];
  var redirecting = false;
  var selectedWs = null;

  function wsList() { return Object.keys(AIAE.registry.workspaces).map(function (id) { return AIAE.workspace(id); }); }
  function sysCount(ctx, wsId) { try { return ctx.lifecycle.systemsInWorkspace(ctx.state, wsId).length; } catch (e) { return 0; } }
  function roleOf(ctx, wsId) { return AIAE.model && AIAE.model.primaryRoleLabel ? AIAE.model.primaryRoleLabel(ctx.user, wsId) : ''; }

  function brandPanel() {
    return h`<section class="p-index-brand" aria-label="About AIAE Lead Nurturing">
      <div class="p-index-brand__top">${raw(MARK)}<span class="p-index-brand__metlife">MetLife</span><span class="p-index-brand__div" aria-hidden="true"></span><span class="p-index-brand__product">AIAE Lead Nurturing</span></div>
      <div class="p-index-brand__body">
        <h2 class="p-index-brand__title">Lead nurturing systems for Japan and India, built with AI and approved by your people.</h2>
        <p class="p-index-brand__lede">Turn the documents you already have into a tested lead nurturing system. AI agents do the groundwork; named MetLife people approve every step.</p>
        <ol class="p-index-steps">${STEPS.map(function (s, i) {
          return h`<li class="p-index-step" style="--i:${i}"><span class="p-index-step__art"><svg viewBox="0 0 56 48" aria-hidden="true" focusable="false">${raw(s.art)}</svg></span><span class="p-index-step__text"><span class="p-index-step__n">Step ${s.n}</span><span class="p-index-step__title">${s.title}</span><span class="p-index-step__body">${s.body}</span></span></li>`;
        })}</ol>
        <div class="p-index-brand__chips"><span class="p-index-chip"><span class="p-index-chip__dot" data-market="JP" aria-hidden="true"></span>Japan · POC</span><span class="p-index-chip"><span class="p-index-chip__dot" data-market="IN" aria-hidden="true"></span>India · Pilot</span></div>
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
    if (sim === 'not-provisioned') alert = ui.banner({ tone: 'warning', title: "You don't have access yet", body: 'Your MetLife account is not in an AIAE workspace. Ask your workspace admin to add you to the right SSO group.', actions: [ui.button({ label: 'Request access', size: 'sm', variant: 'secondary', action: 'p-index-request' })] });
    else if (sim === 'expired') alert = ui.banner({ tone: 'info', title: 'Your session has expired', body: 'For security you were signed out after a period of inactivity. Sign in again to continue where you left off.', actions: [ui.button({ label: 'Sign in again', size: 'sm', variant: 'secondary', action: 'p-index-sso' })] });
    else if (sim === 'signedout') alert = ui.banner({ tone: 'success', title: "You've signed out", body: 'Sign in again whenever you are ready.' });
    else if (sim === 'error') alert = ui.banner({ tone: 'danger', title: "MetLife SSO didn't respond", body: 'The sign-in service took too long to answer. Nothing was changed. Try again.', actions: [ui.button({ label: 'Try again', size: 'sm', variant: 'secondary', action: 'p-index-sso' })] });
    var body = busy
      ? h`<div class="p-index-redirect" role="status" aria-live="polite"><span class="c-spinner p-index-redirect__spin" aria-hidden="true"></span><p class="p-index-redirect__title">Signing you in with MetLife SSO…</p><p class="p-index-redirect__sub">You may be asked to confirm with Microsoft Authenticator.</p></div>`
      : h`<button type="button" class="c-btn c-btn--primary c-btn--lg c-btn--block p-index-sso" data-action="p-index-sso" data-tour="sso-button" autofocus>${raw(ENTRA)}<span class="c-btn__label">Sign in with MetLife SSO</span></button>
        <button type="button" class="c-btn c-btn--secondary c-btn--lg c-btn--block" data-action="p-index-sso" data-account="other"><span class="c-btn__label">Use a different MetLife account</span></button>`;
    return authFrame(ctx, h`
      <div class="p-index-card__brand">${raw(MARK)}</div>
      <h1 class="p-index-card__title">Sign in to AIAE Lead Nurturing</h1>
      <p class="p-index-card__sub">Create, change and monitor lead nurturing systems for PNB MetLife India.</p>
      ${alert ? h`<div class="p-index-alert">${alert}</div>` : ''}
      <div class="p-index-actions">${body}</div>
      ${busy ? h`<span data-tour="sso-button" class="p-index-tourhold"></span>` : ''}
      <p class="p-index-help">${ctx.ui.icon('shield-check', { size: 14 })}<span>Sign-in uses Microsoft Entra ID. There are no separate passwords. Access is managed through MetLife SSO groups.</span></p>
      <p class="p-index-help p-index-help--link">Need access? <button type="button" class="c-link-btn" data-action="p-index-request">Request access</button></p>`);
  }

  function workspaceView(ctx) {
    var ui = ctx.ui;
    var list = wsList();
    var cur = selectedWs || ctx.session.workspaceId || (list[0] && list[0].id);
    var content;
    if (ctx.sim === 'loading') content = h`${ui.skeleton({ kind: 'card', count: 2 })}`;
    else if (ctx.sim === 'error') content = ui.errorState({ title: "Your workspaces didn't load", body: 'AIAE could not read your SSO groups. Nothing was changed. Try again.', retryAction: 'p-index-retry', compact: true });
    else if (ctx.sim === 'empty' || !list.length) content = ui.emptyState({ icon: 'users', compact: true, title: 'No workspaces yet', body: 'Your account is not in an AIAE workspace. Ask your workspace admin to add you to an SSO group.', actions: [ui.button({ label: 'Request access', variant: 'secondary', action: 'p-index-request' })] });
    else {
      content = h`<form data-form="p-index-open" class="p-index-wsform">
        <fieldset class="p-index-wslist" data-tour="workspace-cards"><legend class="sr-only">Workspaces</legend>
        ${list.map(function (ws) {
          var n = sysCount(ctx, ws.id);
          return h`<label class="p-index-ws">
            <input type="radio" name="ws" value="${ws.id}" class="p-index-ws__radio"${raw(ws.id === cur ? ' checked' : '')}>
            <span class="p-index-ws__tile" data-market="${ws.market}" aria-hidden="true">${ws.market}</span>
            <span class="p-index-ws__text"><span class="p-index-ws__name">${ws.name}</span>
              <span class="p-index-ws__meta"><strong>${roleOf(ctx, ws.id)}</strong> · ${U.plural(n, 'system')}</span>
              <span class="p-index-ws__inst">${ws.instance}</span></span>
            <span class="p-index-ws__check" aria-hidden="true">${ui.icon('check', { size: 14 })}</span>
          </label>`;
        })}</fieldset>
        ${ui.checkbox({ name: 'remember', label: 'Remember my choice', help: 'Next time you go straight to this workspace.', checked: !!ctx.session.rememberWorkspace })}
        <button type="submit" class="c-btn c-btn--primary c-btn--lg c-btn--block"><span class="c-btn__label">Open workspace</span>${ui.icon('arrow-right')}</button>
      </form>`;
    }
    var user = ctx.user || {};
    return authFrame(ctx, h`
      <div class="p-index-user">${ui.avatar(user, { size: 32, decorative: true })}<span class="p-index-user__text"><span class="p-index-user__name">${user.name || ''}</span><span class="p-index-user__mail">Signed in with MetLife SSO</span></span>
        <button type="button" class="c-link-btn p-index-user__out" data-action="p-index-signout">Not you?</button></div>
      <h1 class="p-index-card__title">Choose a workspace</h1>
      <p class="p-index-card__sub">Each workspace belongs to one department in one region. Japan and India data, rules and approvers are kept separate.</p>
      ${content}`);
  }

  function finishSignIn(ctx) {
    redirecting = false;
    /* India-first (FEEDBACK_ROUND3 §4): sign-in goes straight into the demo user's home workspace. The workspace
     * picker stays reachable at ?view=workspace and through the app-bar switcher. */
    var s = AIAE.store.get().session;
    var home = AIAE.HOME_WORKSPACE || 'ws-in-digital-marketing';
    var target = s.rememberWorkspace && s.workspaceId && AIAE.workspace(s.workspaceId) ? s.workspaceId : home;
    AIAE.store.commit('Sign in', function (st) { st.session.signedIn = true; st.session.workspaceId = target; });
    AIAE.nav.go('systems', { ws: target });
  }

  AIAE.page('index', {
    shell: false,
    requiresSystem: false,
    views: {
      'sign-in': { label: 'Sign in', render: signIn },
      workspace: { label: 'Choose a workspace', render: workspaceView }
    },
    defaultView: function () { return 'sign-in'; },
    actions: {
      'p-index-sso': function (ctx) {
        if (redirecting) return;
        redirecting = true;
        ctx.rerender();
        var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        setTimeout(function () { finishSignIn(AIAE.ctx()); }, reduce ? 400 : 1200);
      },
      'p-index-request': function (ctx) {
        ctx.ui.modal.open({
          title: 'Request access to AIAE Lead Nurturing', size: 'sm',
          body: h`<p>Your request goes to the workspace admin for your department. They add you to the right MetLife SSO group, for example <strong>AIAE-IN-DigitalMarketing-Owners</strong>.</p>${ctx.ui.select({ name: 'ws', label: 'Workspace', options: wsList().map(function (w) { return { value: w.id, label: w.name }; }) })}${ctx.ui.textarea({ name: 'why', label: 'Why you need access', optional: true, rows: 2, placeholder: 'For example: I run the India lead nurturing pilot.' })}`,
          primary: 'Send request', secondary: 'Cancel'
        }).then(function (v) { if (v === 'primary') ctx.ui.toast({ tone: 'success', title: 'Request sent (demo)', text: 'Your workspace admin will review it. You will get an email when access is ready.' }); });
      },
      'p-index-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-index-signout': function () {
        AIAE.store.commit('Sign out', function (st) { st.session.signedIn = false; });
        AIAE.nav.setView('sign-in', { sim: 'signedout' });
      }
    },
    forms: {
      'p-index-open': function (ctx, form, data) {
        var id = data.ws;
        if (!AIAE.workspace(id)) return;
        selectedWs = id;
        AIAE.store.commit('Open workspace', function (st) {
          st.session.signedIn = true;
          st.session.workspaceId = id;
          st.session.rememberWorkspace = !!data.remember;
        });
        AIAE.nav.go('systems', { ws: id });
      }
    }
  });
})();
