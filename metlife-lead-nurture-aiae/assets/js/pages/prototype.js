/* AIAE Lead Nurturing — pages/prototype.js. Owner: package B4.
 * The generated product, opened in a new tab: prototype.html?sys=&v=&screen=&id=&mode=
 * A slim AIAE banner (version, sample data, back to AIAE; mode=uat adds "User testing" and "Report an issue") on top of
 * the full lead management app AIAE builds: sign in → dashboard, leads (+ detail), workflows (+ step editor), templates,
 * rules & setup, sales handoff queue, reports, change history. Data: AIAE.protoApp (data/prototype-screens.js), copied
 * into in-memory state per system + version, so edits show across screens until the tab is reloaded. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var STORE = {};
  var NAV = [
    { key: 'dashboard', label: 'Dashboard', icon: 'grid' },
    { key: 'leads', label: 'Leads', icon: 'users' },
    { key: 'workflows', label: 'Workflows', icon: 'workflow' },
    { key: 'templates', label: 'Templates', icon: 'message' },
    { key: 'handoff', label: 'Sales handoff', icon: 'hand-off' },
    { key: 'reports', label: 'Reports', icon: 'chart-bar' },
    { key: 'rules', label: 'Rules & setup', icon: 'sliders' },
    { key: 'history', label: 'Change history', icon: 'history' }
  ];
  var HERO_SCREENS = [
    { key: 'signup', label: 'Newsletter & quote sign-up', group: 'Customer' },
    { key: 'preferences', label: 'Email preferences & consent', group: 'Customer' },
    { key: 'thanks', label: 'Thank you', group: 'Customer' },
    { key: 'advisor-signin', label: 'Sign in with MetLife SSO', group: 'Sales' },
    { key: 'lead-queue', label: 'Lead queue', group: 'Sales' },
    { key: 'lead-profile', label: 'Lead profile', group: 'Sales' },
    { key: 'nurture-timeline', label: 'Nurture timeline', group: 'Sales' },
    { key: 'handoff', label: 'Advisor handoff', group: 'Sales' },
    { key: 'campaign-dashboard', label: 'Campaign dashboard', group: 'Manager' }
  ];
  var HERO_KEYS = HERO_SCREENS.map(function (s) { return s.key; });
  var SCREENS = ['signin', 'lead', 'workflow'].concat(NAV.map(function (n) { return n.key; }));
  var STAGES = ['New', 'In nurture', 'Ready for sales', 'Handed off', 'Paused', 'Opted out'];

  function screenChoices(ctx) {
    var prototype = AIAE.content(ctx.sys, 'design').prototype || {};
    return HERO_SCREENS.concat(ctx.sys.market === 'IN' && (prototype.templates || []).length
      ? [{ key: 'message-templates', label: 'WhatsApp & SMS templates', group: 'Sales' }] : []);
  }
  function heroScreen(ctx) {
    var p = ctx.params.screen;
    if (p && screenChoices(ctx).some(function (s) { return s.key === p; })) return p;
    if (p === 'signin') return 'advisor-signin';
    if (p === 'dashboard') return 'campaign-dashboard';
    if (p === 'leads') return 'lead-queue';
    if (p === 'lead') return 'lead-profile';
    return 'signup';
  }
  function isHeroScreen(key) {
    return HERO_KEYS.indexOf(key) !== -1 || key === 'message-templates';
  }
  function screenInfo(key, ctx) {
    var s = (ctx ? screenChoices(ctx) : HERO_SCREENS).filter(function (x) { return x.key === key; })[0];
    if (s) {
      if (s.group === 'Sales' && ctx && ctx.sys && ctx.sys.market === 'JP') {
        return { key: s.key, label: s.label, group: 'Advisor' };
      }
      return s;
    }
    return { key: key, label: key, group: 'Screen' };
  }
  function sendPrototypeChange(ctx, text, targetScreen) {
    var t = String(text || '').trim();
    if (!t || !ctx.sys) return;
    if (ctx.jobs.isRunning(ctx.sys, 'design.prototype-revise')) {
      ui().toast({ tone: 'info', text: 'AIAE is still making the last change. Send this one when it is ready.' });
      return;
    }
    var feature = AIAE.design ? AIAE.design.classify(t) : 'custom';
    var IN = ctx.sys.market === 'IN';
    var plan = {
      thanksMessage: { screens: ['thanks'], notes: [IN ? 'Adds a Hindi thank-you message under the confirmation.' : 'Adds a Japanese thank-you message under the confirmation.'], title: IN ? 'Hindi thank-you message' : 'Japanese thank-you message', before: ['Confirmation text only'], after: ['Confirmation plus a thank-you message'] },
      shortConsent: { screens: ['signup'], notes: ['Shortens the consent step to one clear line and removes the life-event question.'], title: 'Shorter consent step', before: ['Long consent text and 3 survey questions'], after: ['One-line consent and 2 questions'] },
      scoreDetail: { screens: ['lead-queue'], notes: ['Shows the priority score and the top reason on every queue card.'], title: 'Priority score and reason on queue cards', before: ['Score chip only'], after: ['Score chip plus the event that raised it'] },
      custom: { screens: [targetScreen || 'lead-queue'], notes: ['Applies your request: "' + t + '".'], title: t.length > 60 ? t.slice(0, 57) + '…' : t, before: ['As in the previous version'], after: ['Updated as requested'] }
    }[feature] || { screens: [targetScreen || 'lead-queue'], notes: ['Applies your request: "' + t + '".'], title: t.length > 60 ? t.slice(0, 57) + '…' : t, before: ['As in the previous version'], after: ['Updated as requested'] };

    if (targetScreen && plan.screens.indexOf(targetScreen) === -1) {
      plan.screens = [targetScreen];
      plan.title = (screenInfo(targetScreen, ctx).label || targetScreen) + ': ' + (t.length > 40 ? t.slice(0, 37) + '…' : t);
      plan.notes = ['Updates ' + (screenInfo(targetScreen, ctx).label || targetScreen) + ' per request: "' + t + '".'];
    }

    var next = (AIAE.design ? AIAE.design.latest(ctx.sys) : curV(ctx)) + 1;
    var sesId = 'ses-proto-v' + next;
    var now = U.now();

    AIAE.store.commit('Prototype change request', function (s) {
      s.threads = s.threads || {};
      (s.threads['design:prototype'] = s.threads['design:prototype'] || []).push({ id: U.uid('m'), at: now, role: 'user', text: t });
      if (ctx.lifecycle && ctx.lifecycle.startSession) {
        ctx.lifecycle.startSession(s, { id: sesId, title: 'Prototype changes → v' + next, stage: 'design', view: 'prototype', at: now, messageCount: 1 });
      }
      s.design = s.design || {};
      s.design.pending = { text: t, feature: feature, title: plan.title, screens: plan.screens, screenLabels: plan.screens.map(function (k) { return screenInfo(k, ctx).label; }), notes: plan.notes, before: plan.before, after: plan.after, sessionId: sesId };
    });

    AIAE.store.commit('AIAE plan', function (s) {
      var lines = plan.screens.map(function (k, i) { return '- ' + screenInfo(k, ctx).label + ': ' + plan.notes[i]; });
      (s.threads['design:prototype'] = s.threads['design:prototype'] || []).push({ id: U.uid('m'), at: U.now(), role: 'assistant', text: 'Here is my plan for v' + next + ':\n' + lines.join('\n') + '\n- Consent and contact rules stay as approved.\n\nI\'m starting now. v' + curV(ctx) + ' stays available.' });
      if (ctx.lifecycle && ctx.lifecycle.updateSession) {
        ctx.lifecycle.updateSession(s, sesId, { messageCount: 2 });
      }
    });

    ctx.jobs.start(ctx.sys.id, 'design.prototype-revise');
    ui().toast({ tone: 'ai', title: 'AIAE is creating v' + next, text: 'Applying change to ' + screenInfo(targetScreen, ctx).label });
  }

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o || { size: 16 }); }
  function toast(text) { ui().toast({ tone: 'success', text: text }); }
  function fmt(n) { return Number(n).toLocaleString('en-IN'); }
  function sel(b) { return raw(b ? ' selected' : ''); }
  function chk(b) { return raw(b ? ' checked' : ''); }
  function versions(ctx) { return AIAE.preview ? ((AIAE.content(ctx.sys,'design').prototype||{}).versions||[]) : AIAE.design ? AIAE.design.versions(ctx.sys) : []; }
  function curV(ctx) {
    var list = versions(ctx), p = Number(ctx.params.v);
    if (p && list.some(function (x) { return x.v === p; })) return p;
    return list.length ? list[list.length - 1].v : 0;
  }
  function D(ctx) { return ctx.sys.market === 'JP' ? AIAE.protoApp.JP : AIAE.protoApp.IN; }
  function S(ctx) {
    var v = curV(ctx), key = ctx.sys.id + '|' + v;
    if (!STORE[key]) {
      var d = JSON.parse(JSON.stringify(D(ctx)));
      var on = function (x) { return (x.since || 1) <= v; };
      d.workflows = d.workflows.filter(on); d.templates = d.templates.filter(on); d.leads = d.leads.filter(on);
      d.history = d.history.filter(on);
      d.v = v; d.drafts = []; d.signedIn = false;
      d.ui = { f: {}, tplLang: 'all', tplCh: 'all', step: null, editTpl: null, q: '' };
      STORE[key] = d;
    }
    return STORE[key];
  }
  function screen(ctx) {
    var s = ctx.params.screen;
    if (SCREENS.indexOf(s) !== -1) return s;
    return S(ctx).signedIn ? 'dashboard' : 'signin';
  }
  function go(ctx, screenKey, extra) { S(ctx).signedIn = true; ctx.nav.setView('app', Object.assign({ screen: screenKey, id: null }, extra || {})); window.scrollTo(0, 0); }
  function wfOf(s, id) { return s.workflows.filter(function (w) { return w.id === id; })[0]; }
  function leadOf(s, id) { return s.leads.filter(function (l) { return l.id === id; })[0]; }
  function tplOf(s, id) { return s.templates.filter(function (t) { return t.id === id; })[0]; }
  function draft(s, what, detail) { s.drafts.unshift({ what: what, detail: detail, by: s.user.name, at: 'Just now' }); }
  function now(s) { return '5 Oct · ' + (s.tz === 'IST' ? '11:42' : '15:12'); }

  /* ---------- small pieces */
  function stageTag(st) {
    var tone = { 'New': 'blue', 'In nurture': 'teal', 'Ready for sales': 'amber', 'Handed off': 'green', 'Paused': 'grey', 'Opted out': 'red' }[st] || 'grey';
    return h`<span class="la-tag" data-tone="${tone}">${st}</span>`;
  }
  function statusTag(st) {
    var tone = st === 'Approved' ? 'green' : st === 'Pending approval' ? 'amber' : 'grey';
    return h`<span class="la-tag" data-tone="${tone}">${st}</span>`;
  }
  function score(s, n) {
    var tone = n >= s.rules.threshold ? 'hot' : n >= 50 ? 'warm' : 'cool';
    return h`<span class="la-score" data-tone="${tone}">${n}</span>`;
  }
  function chIcon(ch) { return icon({ WhatsApp: 'chat', SMS: 'sms', Email: 'mail', System: 'settings' }[ch] || 'message', { size: 14 }); }
  function bar(pct, tone) { return h`<span class="la-bar" style="--w:${Math.max(2, Math.min(100, Math.round(pct)))}%" data-tone="${tone || 'blue'}"><i></i></span>`; }
  function pageHead(title, sub, actions) {
    return h`<div class="la-head"><div><h1 class="la-h1">${title}</h1>${sub ? h`<p class="la-sub">${sub}</p>` : ''}</div>${actions ? h`<div class="la-head__actions">${actions}</div>` : ''}</div>`;
  }
  function btn(label, action, opts) {
    opts = opts || {};
    var data = Object.keys(opts.data || {}).map(function (k) { return ' data-' + k + '="' + U.esc(opts.data[k]) + '"'; }).join('');
    return h`<button type="${opts.submit ? 'submit' : 'button'}" class="${'la-btn la-btn--' + (opts.variant || 'secondary')}"${raw(action ? ' data-action="' + action + '"' : '')}${raw(data)}${raw(opts.disabled ? ' disabled' : '')}>${opts.icon ? icon(opts.icon, { size: 14 }) : ''}<span>${label}</span></button>`;
  }
  function draftBar(s) {
    if (!s.drafts.length) return '';
    return h`<div class="la-draftbar">${icon('edit', { size: 14 })}<span><strong>${s.drafts.length} draft ${s.drafts.length === 1 ? 'change' : 'changes'}</strong> not yet live: ${s.drafts[0].what}${s.drafts.length > 1 ? ' and more' : ''}.</span>
      ${btn('Review', 'la-go', { data: { screen: 'history' }, variant: 'ghost' })}${btn('Publish changes', 'la-publish', { variant: 'primary', icon: 'check' })}</div>`;
  }

  /* ---------- chrome */
  function banner(ctx) {
    var v = curV(ctx), sys = ctx.sys, uat = ctx.params.mode === 'uat';
    var sc = heroScreen(ctx);
    var g = (ctx.sys.gates && ctx.sys.gates.design) || {};
    var isApproved = (g.status === 'approved');
    var isRevising = ctx.jobs && ctx.jobs.isRunning(ctx.sys, 'design.prototype-revise');

    return h`<header class="p-proto-banner" data-tour="prototype-banner">
      <div class="p-proto-banner__start">
        <a class="p-proto-back" href="${ctx.nav.stageHref(sys, 'design', { view: 'prototype' })}">${icon('arrow-left', { size: 14 })}<span>Back to Design</span></a>
        <span class="p-proto-sep" aria-hidden="true"></span>
        <span class="p-proto-ver">v${v}</span>
        <span class="p-proto-name" title="${sys.name}">${sys.name}</span>
        <span class="p-proto-sep" aria-hidden="true"></span>
        <div class="p-proto-screen-picker">
          <label class="sr-only" for="p-proto-screen-sel">Select screen</label>
          <select id="p-proto-screen-sel" class="p-proto-screen-select" data-action="proto-switch-screen">
            ${['Customer', sys.market === 'JP' ? 'Advisor' : 'Sales', 'Manager'].map(function (grp) {
              return h`<optgroup label="${grp}">
                ${screenChoices(ctx).filter(function (s) { return (s.group === 'Sales' && sys.market === 'JP' ? 'Advisor' : s.group) === grp; }).map(function (s) {
                  return h`<option value="${s.key}"${sel(s.key === sc)}>${s.label}</option>`;
                })}
              </optgroup>`;
            })}
          </select>
        </div>
        ${isRevising ? h`<span class="p-proto-revising">${raw('<span class="c-spinner c-spinner--sm" aria-hidden="true"></span>')} Making changes…</span>` : ''}
        ${uat ? h`<span class="p-proto-uat">${icon('users', { size: 12 })}User testing</span>` : ''}
      </div>
      <div class="p-proto-banner__end">
        <button type="button" class="p-proto-btn p-proto-btn--edit" data-action="proto-open-change" data-screen="${sc}"${raw(AIAE.preview ? ' disabled title="Return to saved work to request changes"' : '')}>
          ${icon('edit', { size: 14 })}<span>Request change on this screen</span>
        </button>
        ${AIAE.preview ? h`<span class="p-proto-uat">Read-only reference</span>` : isApproved ? h`<span class="p-proto-approved">${icon('check-circle', { size: 14 })}<span>Design approved</span></span><a class="p-proto-btn p-proto-btn--plan" href="${ctx.nav.stageHref(sys, 'plan')}"><span>Build Plan</span>${icon('arrow-right', { size: 12 })}</a>` : h`<button type="button" class="p-proto-btn p-proto-btn--approve" data-action="proto-approve-btn">
          ${icon('check', { size: 14 })}<span>Approve prototype</span>
        </button>`}
        ${uat ? h`<a class="p-proto-report" href="${ctx.nav.href('uat', { sys: sys.id, view: 'testing', tab: 'issues' })}">${icon('flag', { size: 14 })}<span>Report an issue</span></a>` : ''}
      </div>
    </header>`;
  }
  function logo() { return raw('<svg viewBox="0 0 34 36" aria-hidden="true"><path fill="#0090DA" d="M3 2c10 0 17 12 17 23v9H3z"/><path fill="#A4CE4E" d="M31 2c-10 0-17 12-17 23v9h17z"/></svg>'); }
  function shell(ctx, active, body) {
    var s = S(ctx);
    var ready = s.leads.filter(function (l) { return l.stage === 'Ready for sales'; }).length;
    return h`<div class="la-app">
      <aside class="la-side" aria-label="${s.short}">
        <div class="la-brand"><span class="la-brand__logo">${logo()}</span><span class="la-brand__name">${s.short}<small>${s.org}</small></span></div>
        <nav class="la-nav">${NAV.map(function (n) {
          var on = n.key === active;
          return h`<button type="button" class="${'la-nav__item' + (on ? ' is-active' : '')}" data-action="la-go" data-screen="${n.key}"${raw(on ? ' aria-current="page"' : '')}>${icon(n.icon)}<span>${n.label}</span>${n.key === 'handoff' && ready ? h`<span class="la-nav__badge">${ready}</span>` : ''}${n.key === 'history' && s.drafts.length ? h`<span class="la-nav__badge la-nav__badge--amber">${s.drafts.length}</span>` : ''}</button>`;
        })}</nav>
        <div class="la-side__foot">${icon('clock', { size: 14 })}<span>Contact window ${s.rules.start}–${s.rules.end} ${s.tz}</span></div>
      </aside>
      <div class="la-main">
        <header class="la-top">
          <label class="la-search">${icon('search', { size: 14 })}<span class="sr-only">Search leads</span><input type="search" placeholder="Search leads by name or ID" data-action="la-search" value="${s.ui.q}"></label>
          <span class="la-top__env">Version ${s.v}</span>
          <button type="button" class="la-iconbtn" data-action="la-go" data-screen="dashboard" aria-label="Alerts">${icon('bell')}<span class="la-dot" aria-hidden="true"></span></button>
          <span class="la-user"><span class="la-avatar" aria-hidden="true">${s.user.initials}</span><span class="la-user__txt">${s.user.name}<small>${s.user.role}</small></span></span>
          <button type="button" class="la-iconbtn" data-action="la-signout" aria-label="Sign out">${icon('logout')}</button>
        </header>
        <main class="la-content" id="main">${draftBar(s)}${body}</main>
      </div>
    </div>`;
  }

  /* ---------- screens */
  var R = {};
  R.signin = function (ctx) {
    var s = S(ctx);
    return h`<div class="la-signin"><div class="la-signin__card">
      <span class="la-signin__logo">${logo()}</span>
      <h1 class="la-h1">${s.product}</h1>
      <p class="la-sub">Sign in with your MetLife account to manage lead nurturing.</p>
      <button type="button" class="la-btn la-btn--primary la-btn--block" data-action="la-signin">${icon('login', { size: 16 })}<span>Sign in with MetLife SSO</span></button>
      <p class="la-fine">${icon('lock', { size: 12 })}<span>Single sign-on. No separate password for this app.</span></p>
    </div></div>`;
  };

  R.dashboard = function (ctx) {
    var s = S(ctx), t = s.totals;
    var handed = t.handed + s.leads.filter(function (l) { return l.stage === 'Handed off'; }).length - D(ctx).leads.filter(function (l) { return l.stage === 'Handed off' && (l.since || 1) <= s.v; }).length;
    var activeWf = s.workflows.filter(function (w) { return w.active; });
    var allSum = s.workflows.reduce(function (a, w) { return a + w.leads; }, 0) || 1;
    var nurture = Math.round(t.nurture * activeWf.reduce(function (a, w) { return a + w.leads; }, 0) / allSum);
    var kpis = [['Leads', fmt(t.leads), 'Last 30 days', 'users'], ['Consented', fmt(t.consented), Math.round(t.consented / t.leads * 100) + '% of leads', 'shield-check'], ['In nurture', fmt(nurture), activeWf.length + ' of ' + s.workflows.length + ' workflows on', 'workflow'], ['Handed to sales', fmt(handed), 'Priority ' + s.rules.threshold + '+ or call-back', 'hand-off'], ['Converted', fmt(t.converted), (t.converted / Math.max(1, handed) * 100).toFixed(1) + '% of handoffs', 'target']];
    var funnel = [['Captured', t.leads], ['Consented', t.consented], ['In a workflow', nurture], ['Handed to sales', handed], ['Converted', t.converted]];
    var pending = s.templates.filter(function (x) { return x.status !== 'Approved'; });
    var off = s.workflows.filter(function (w) { return !w.active; });
    var alerts = [];
    if (s.channels.indexOf('SMS') !== -1) alerts.push(['alert-triangle', 'amber', '37 SMS not sent this week: numbers on the DND list', 'Emails and WhatsApp still go out where consent allows.', 'rules']);
    alerts.push(['clock', 'blue', '12 messages held until ' + s.rules.start + ' ' + s.tz, 'They arrived outside the contact window and go out in the morning.', 'leads']);
    if (pending.length) alerts.push(['message', 'amber', pending.length + ' ' + (pending.length === 1 ? 'template is' : 'templates are') + ' waiting for approval', pending.map(function (x) { return x.name + (x.lang === 'hi' ? ' (Hindi)' : ''); }).join(', '), 'templates']);
    off.forEach(function (w) { alerts.push(['power', 'grey', w.name + ' workflow is off', 'New leads for this workflow wait in "New" until it is switched on.', 'workflows']); });
    var maxC = Math.max.apply(null, s.workflows.map(function (w) { return w.conv; }));
    return h`${pageHead('Dashboard', 'Lead nurturing at a glance · last 30 days · sample data')}
      <div class="la-kpis">${kpis.map(function (k) { return h`<div class="la-kpi"><span class="la-kpi__icon">${icon(k[3])}</span><span class="la-kpi__label">${k[0]}</span><span class="la-kpi__n">${k[1]}</span><span class="la-kpi__sub">${k[2]}</span></div>`; })}</div>
      <div class="la-grid2">
        <section class="la-card"><h2 class="la-h2">Funnel</h2>
          <ol class="la-funnel">${funnel.map(function (f) { return h`<li><span class="la-funnel__label">${f[0]}</span>${bar(f[1] / t.leads * 100)}<span class="la-funnel__n">${fmt(f[1])}</span></li>`; })}</ol></section>
        <section class="la-card"><h2 class="la-h2">Conversion by workflow</h2>
          <ol class="la-funnel">${s.workflows.map(function (w) { return h`<li><button type="button" class="la-linkbtn la-funnel__label" data-action="la-go" data-screen="workflow" data-id="${w.id}">${w.name}</button>${w.active ? bar(w.conv / maxC * 100, 'green') : h`<span class="la-off">Off</span>`}<span class="la-funnel__n">${w.conv.toFixed(1)}%</span></li>`; })}</ol></section>
      </div>
      <section class="la-card"><h2 class="la-h2">Alerts</h2>
        <ul class="la-alerts">${alerts.map(function (a) { return h`<li class="la-alert" data-tone="${a[1]}">${icon(a[0])}<span><strong>${a[2]}</strong><small>${a[3]}</small></span>${btn('Open', 'la-go', { data: { screen: a[4] }, variant: 'ghost' })}</li>`; })}</ul></section>`;
  };

  function filtered(s) {
    var f = s.ui.f, q = (s.ui.q || '').toLowerCase();
    return s.leads.filter(function (l) {
      if (f.wf && l.wf !== f.wf) return false;
      if (f.stage && l.stage !== f.stage) return false;
      if (f.channel && l.channel !== f.channel) return false;
      if (f.priority === 'high' && l.score < s.rules.threshold) return false;
      if (f.priority === 'low' && l.score >= s.rules.threshold) return false;
      if (f.consent === 'dnd' && !l.dnd) return false;
      if (f.consent === 'none' && Object.keys(l.consent).some(function (k) { return l.consent[k]; })) return false;
      if (f.consent === 'all' && !Object.keys(l.consent).every(function (k) { return l.consent[k]; })) return false;
      if (q && (l.name + ' ' + l.id).toLowerCase().indexOf(q) === -1) return false;
      return true;
    }).sort(function (a, b) { return b.score - a.score; });
  }
  function fsel(key, label, opts, cur) {
    return h`<label class="la-filter"><span>${label}</span><select data-action="la-filter" data-key="${key}"><option value="">All</option>${opts.map(function (o) { return h`<option value="${o[0]}"${sel(cur === o[0])}>${o[1]}</option>`; })}</select></label>`;
  }
  R.leads = function (ctx) {
    var s = S(ctx), f = s.ui.f, list = filtered(s);
    var any = Object.keys(f).some(function (k) { return f[k]; }) || s.ui.q;
    return h`${pageHead('Leads', list.length + ' of ' + s.leads.length + ' sample leads · highest priority first')}
      <div class="la-filters">
        ${fsel('wf', 'Workflow', s.workflows.map(function (w) { return [w.id, w.name]; }), f.wf)}
        ${fsel('stage', 'Stage', STAGES.map(function (x) { return [x, x]; }), f.stage)}
        ${fsel('channel', 'Channel', s.channels.map(function (x) { return [x, x]; }), f.channel)}
        ${fsel('priority', 'Priority', [['high', s.rules.threshold + ' or more'], ['low', 'Below ' + s.rules.threshold]], f.priority)}
        ${fsel('consent', 'Consent', [['all', 'All channels'], ['none', 'No consent'], ['dnd', 'On DND list']], f.consent)}
        ${any ? btn('Clear filters', 'la-clear', { variant: 'ghost', icon: 'x' }) : ''}
      </div>
      <div class="la-card la-card--flush"><table class="la-table">
        <thead><tr><th>Lead</th><th>Workflow</th><th>Stage</th><th>Channel</th><th>Consent</th><th class="la-num">Priority</th></tr></thead>
        <tbody>${list.length ? list.map(function (l) {
          var w = wfOf(s, l.wf);
          return h`<tr class="la-tr" data-action="la-go" data-screen="lead" data-id="${l.id}" tabindex="0" role="link">
            <td><span class="la-person"><span class="la-avatar la-avatar--sm" aria-hidden="true">${l.name.slice(0, 1)}</span><span><strong>${l.name}</strong><small>${l.id} · ${l.city} · ${l.lang}</small></span></span></td>
            <td>${w ? w.name : '—'}</td><td>${stageTag(l.stage)}${l.callback ? h` <span class="la-tag" data-tone="blue">Call-back</span>` : ''}</td>
            <td><span class="la-ch">${chIcon(l.channel)}${l.channel}</span></td>
            <td><span class="la-consents">${s.channels.map(function (c) { return h`<span class="${'la-cdot' + (l.consent[c] ? ' is-on' : '')}" title="${c + (l.consent[c] ? ': consent given' : ': no consent')}">${c.slice(0, 1)}</span>`; })}${l.dnd ? h`<span class="la-tag" data-tone="red">DND</span>` : ''}</span></td>
            <td class="la-num">${score(s, l.score)}</td></tr>`;
        }) : h`<tr><td colspan="6" class="la-empty">No leads match these filters.</td></tr>`}</tbody></table></div>`;
  };

  R.lead = function (ctx) {
    var s = S(ctx), l = leadOf(s, ctx.params.id) || filtered(s)[0] || s.leads[0], w = wfOf(s, l.wf);
    var total = l.reasons.reduce(function (a, r) { return a + r[1]; }, 0);
    var paused = l.stage === 'Paused', done = l.stage === 'Handed off' || l.stage === 'Opted out';
    var dirLabel = { out: 'Sent', 'in': 'Reply', held: 'Held', skip: 'Not sent' };
    return h`<button type="button" class="la-back" data-action="la-go" data-screen="leads">${icon('arrow-left', { size: 14 })}All leads</button>
      ${pageHead(l.name, l.id + ' · ' + l.city + ' · age ' + l.age + ' · ' + (w ? w.name : '') + ' workflow', h`${stageTag(l.stage)}${score(s, l.score)}`)}
      <div class="la-actions">
        ${btn(paused ? 'Resume nurture' : 'Pause nurture', 'la-pause', { data: { id: l.id }, icon: paused ? 'play' : 'pause', disabled: done })}
        ${btn('Send re-consent request', 'la-reconsent', { data: { id: l.id }, icon: 'refresh', disabled: l.stage === 'Opted out' })}
        ${btn(l.stage === 'Handed off' ? 'Handed off' : 'Hand off to sales', 'la-handoff', { data: { id: l.id }, variant: 'primary', icon: 'hand-off', disabled: done })}
      </div>
      <div class="la-grid3">
        <div class="la-stack">
          <section class="la-card"><h2 class="la-h2">Profile</h2><dl class="la-dl">
            <dt>Preferred channel</dt><dd>${l.channel}</dd><dt>Language</dt><dd>${l.lang}</dd><dt>Workflow</dt><dd>${w ? w.name : '—'}</dd><dt>Owner</dt><dd>${l.stage === 'Handed off' ? s.advisor.name : 'Nurture (automatic)'}</dd></dl></section>
          <section class="la-card"><h2 class="la-h2">Consent by channel</h2><ul class="la-consentlist">
            ${s.channels.map(function (c) {
              var blocked = l.dnd && c === 'SMS';
              return h`<li>${chIcon(c)}<span>${c}</span>${blocked ? h`<span class="la-tag" data-tone="red">DND list</span>` : l.consent[c] ? h`<span class="la-tag" data-tone="green">Consent given</span>` : h`<span class="la-tag" data-tone="grey">No consent</span>`}</li>`;
            })}</ul>
            ${s.rules.dnd && s.channels.indexOf('SMS') !== -1 ? h`<p class="la-note">${icon('info', { size: 14 })}<span>${l.dnd ? 'Number is on the DND list: no SMS or calls, even with consent.' : 'Number checked against the DND list before each SMS.'}</span></p>` : ''}</section>
          <section class="la-card"><h2 class="la-h2">Survey answers</h2><dl class="la-dl">${l.survey.map(function (q) { return h`<dt>${q[0]}</dt><dd>${q[1]}</dd>`; })}</dl></section>
        </div>
        <div class="la-stack">
          <section class="la-card"><h2 class="la-h2">Why priority ${l.score}</h2><p class="la-sub">Rule-based. Each event adds points. Handoff at ${s.rules.threshold}.</p>
            <ul class="la-reasons">${l.reasons.map(function (r) { return h`<li><span>${r[0]}</span><span class="${'la-pts' + (r[1] < 0 ? ' is-neg' : '')}">${r[1] > 0 ? '+' : ''}${r[1]}</span></li>`; })}<li class="la-reasons__total"><span>Total</span><span>${total}</span></li></ul>
            <p class="la-note">${icon('target', { size: 14 })}<span>${l.score >= s.rules.threshold ? 'At or above ' + s.rules.threshold + ': ready for sales.' : l.callback ? 'Call-back requested: goes to sales whatever the score.' : (s.rules.threshold - l.score) + ' points below the handoff threshold: stays in nurture.'}</span></p></section>
          <section class="la-card"><h2 class="la-h2">Handoff summary</h2>
            <p class="la-summary">${l.name}, ${l.age}, ${l.city}. ${l.survey[0][1]}. Prefers ${l.lang} on ${l.channel}. ${l.callback ? 'Asked for a call back. ' : ''}Top signal: ${l.reasons[0][0].toLowerCase()}.</p>
            <p class="la-fine">${icon('database', { size: 12 })}<span>Sent to ${s.rules.queue}</span></p></section>
        </div>
        <section class="la-card"><h2 class="la-h2">Message timeline</h2>
          <ol class="la-timeline">${l.timeline.slice().reverse().map(function (e) {
            return h`<li class="la-tl" data-dir="${e[1]}"><span class="la-tl__icon">${chIcon(e[0])}</span><span class="la-tl__body"><strong>${e[2]}</strong><small>${e[0]} · ${dirLabel[e[1]] || ''} · ${e[3]} ${s.tz}</small></span></li>`;
          })}</ol></section>
      </div>`;
  };

  R.workflows = function (ctx) {
    var s = S(ctx);
    return h`${pageHead('Workflows', s.workflows.filter(function (w) { return w.active; }).length + ' of ' + s.workflows.length + ' on · each one runs consent checks before every message', btn('New workflow', 'la-newwf', { variant: 'primary', icon: 'plus' }))}
      <div class="la-wfgrid">${s.workflows.map(function (w) {
        var msgs = w.steps.filter(function (x) { return x.type === 'message'; });
        return h`<article class="${'la-wf' + (w.active ? '' : ' is-off')}">
          <div class="la-wf__head"><h2 class="la-h2">${w.name}</h2>${w.since > 1 ? h`<span class="la-tag" data-tone="purple">New in v${w.since}</span>` : ''}
            <label class="la-switch"><input type="checkbox" data-action="la-wftoggle" data-id="${w.id}"${chk(w.active)}><span class="la-switch__ui" aria-hidden="true"></span><span class="sr-only">${w.name} on</span></label></div>
          <p class="la-sub">${w.audience}</p>
          <p class="la-wf__trigger">${icon('play', { size: 12 })}<span>${w.trigger}</span></p>
          <div class="la-wf__chs">${msgs.map(function (m) { return h`<span class="la-ch">${chIcon(m.channel)}${m.channel}</span>`; })}</div>
          <dl class="la-wf__stats"><div><dt>In workflow</dt><dd>${fmt(w.leads)}</dd></div><div><dt>Handed off</dt><dd>${w.handed}</dd></div><div><dt>Conversion</dt><dd>${w.conv.toFixed(1)}%</dd></div></dl>
          ${btn('Open editor', 'la-go', { data: { screen: 'workflow', id: w.id }, icon: 'edit' })}
        </article>`;
      })}</div>`;
  };

  R.workflow = function (ctx) {
    var s = S(ctx), w = wfOf(s, ctx.params.id) || s.workflows[0];
    var st = w.steps.filter(function (x) { return x.id === s.ui.step; })[0];
    var stepIcon = { trigger: 'play', consent: 'shield-check', wait: 'clock', message: 'send', priority: 'target', handoff: 'hand-off' };
    function detail(x) {
      if (x.type === 'message') { var t = tplOf(s, x.template); return x.channel + ' · ' + (t ? t.name : x.template) + ' · within ' + s.rules.start + '–' + s.rules.end + ' ' + s.tz; }
      if (x.type === 'priority') return 'Score ' + s.rules.threshold + '+ or call-back request → hand off. Otherwise up to ' + s.rules.maxFollow + ' follow-ups.';
      if (x.type === 'handoff') return s.rules.queue;
      if (x.type === 'wait') return 'Then wait for the next contact window';
      return x.note || '';
    }
    var editor = '';
    if (st && (st.type === 'message' || st.type === 'wait')) {
      var tpls = s.templates;
      editor = h`<form class="la-card la-editor" data-form="la-step"><input type="hidden" name="wf" value="${w.id}"><input type="hidden" name="step" value="${st.id}">
        <div class="la-editor__head"><h2 class="la-h2">Edit step: ${st.title}</h2><button type="button" class="la-iconbtn" data-action="la-step" data-id="" aria-label="Close editor">${icon('x')}</button></div>
        ${st.type === 'message' ? h`<label class="la-field"><span>Channel</span><select name="channel">${s.channels.map(function (c) { return h`<option${sel(c === st.channel)}>${c}</option>`; })}</select></label>
          <label class="la-field"><span>Template</span><select name="template">${tpls.map(function (t) { return h`<option value="${t.id}"${sel(t.id === st.template)}>${t.name} · ${t.channel} · ${t.lang === 'hi' ? 'Hindi' : t.lang === 'ja' ? 'Japanese' : 'English'}${t.status !== 'Approved' ? ' (not approved)' : ''}</option>`; })}</select></label>
          <p class="la-note">${icon('clock', { size: 14 })}<span>Sent only between ${s.rules.start} and ${s.rules.end} ${s.tz}. Skipped if the lead has no consent for this channel.</span></p>`
        : h`<label class="la-field"><span>Wait</span><select name="wait">${['1 day', '2 days', '3 days', '4 days', '7 days'].map(function (x) { return h`<option${sel(x === st.wait)}>${x}</option>`; })}</select></label>`}
        <div class="la-row">${btn('Save as draft', null, { submit: true, variant: 'primary', icon: 'save' })}${btn('Cancel', 'la-step', { data: { id: '' }, variant: 'ghost' })}</div>
      </form>`;
    } else if (st) {
      editor = h`<div class="la-card la-editor"><div class="la-editor__head"><h2 class="la-h2">${st.title}</h2><button type="button" class="la-iconbtn" data-action="la-step" data-id="" aria-label="Close">${icon('x')}</button></div><p class="la-sub">${detail(st)}</p><p class="la-note">${icon('sliders', { size: 14 })}<span>This step uses the shared rules. Change it in Rules & setup.</span></p>${btn('Open Rules & setup', 'la-go', { data: { screen: 'rules' } })}</div>`;
    }
    if (!st) {
      var msgs = w.steps.filter(function (x) { return x.type === 'message'; });
      editor = h`<aside class="la-card la-editor"><h2 class="la-h2">How this workflow runs</h2>
        <dl class="la-dl"><dt>Trigger</dt><dd>${w.trigger}</dd><dt>Messages</dt><dd>${msgs.length} (${msgs.map(function (m) { return m.channel; }).join(', ')})</dd><dt>Contact window</dt><dd>${s.rules.start}–${s.rules.end} ${s.tz}</dd><dt>Follow-up limit</dt><dd>${s.rules.maxFollow}</dd><dt>Handoff</dt><dd>Priority ${s.rules.threshold}+ → ${s.rules.queue}</dd></dl>
        <dl class="la-wf__stats"><div><dt>In workflow</dt><dd>${fmt(w.leads)}</dd></div><div><dt>Handed off</dt><dd>${w.handed}</dd></div><div><dt>Conversion</dt><dd>${w.conv.toFixed(1)}%</dd></div></dl>
        <p class="la-note">${icon('edit', { size: 14 })}<span>Select a message or wait step to change its template, channel or wait. Changes are saved as drafts until you publish.</span></p></aside>`;
    }
    return h`<button type="button" class="la-back" data-action="la-go" data-screen="workflows">${icon('arrow-left', { size: 14 })}All workflows</button>
      ${pageHead(w.name, w.audience + ' · ' + fmt(w.leads) + ' leads in this workflow', h`<label class="la-switch la-switch--label"><input type="checkbox" data-action="la-wftoggle" data-id="${w.id}"${chk(w.active)}><span class="la-switch__ui" aria-hidden="true"></span><span>${w.active ? 'On' : 'Off'}</span></label>`)}
      <div class="${'la-flowwrap' + (st ? ' has-editor' : '')}">
        <ol class="la-flow">${w.steps.map(function (x, i) {
          return h`<li class="la-flow__item">${i ? h`<span class="la-flow__line" aria-hidden="true"></span>` : ''}
            <button type="button" class="${'la-step' + (st && st.id === x.id ? ' is-active' : '')}" data-type="${x.type}" data-action="la-step" data-id="${x.id}">
              <span class="la-step__icon">${icon(stepIcon[x.type])}</span><span class="la-step__body"><strong>${x.title}</strong><small>${detail(x)}</small></span>${x.type === 'message' || x.type === 'wait' ? icon('edit', { size: 14 }) : icon('chevron-right', { size: 14 })}</button></li>`;
        })}</ol>
        ${editor}
      </div>`;
  };

  R.templates = function (ctx) {
    var s = S(ctx), lang = s.ui.tplLang, ch = s.ui.tplCh;
    var list = s.templates.filter(function (t) { return (lang === 'all' || t.lang === lang) && (ch === 'all' || t.channel === ch); });
    var langName = function (k) { return (s.langs.filter(function (l) { return l.key === k; })[0] || {}).label || k; };
    var tabs = [{ key: 'all', label: 'All languages' }].concat(s.langs);
    return h`${pageHead('Templates', s.templates.length + ' templates · ' + s.templates.filter(function (t) { return t.status === 'Approved'; }).length + ' approved · only approved templates are sent')}
      <div class="la-filters">
        <div class="la-seg" role="group" aria-label="Language">${tabs.map(function (t) { return h`<button type="button" class="${'la-seg__btn' + (t.key === lang ? ' is-active' : '')}" data-action="la-tpllang" data-key="${t.key}" aria-pressed="${t.key === lang ? 'true' : 'false'}">${t.label}</button>`; })}</div>
        ${s.channels.length > 1 ? h`<label class="la-filter"><span>Channel</span><select data-action="la-tplch"><option value="all">All</option>${s.channels.map(function (c) { return h`<option${sel(c === ch)}>${c}</option>`; })}</select></label>` : ''}
      </div>
      ${!s.templates.some(function (t) { return t.lang === 'hi'; }) && s.tz === 'IST' ? h`<p class="la-note la-note--box">${icon('info', { size: 14 })}<span>No Hindi templates yet in this version. Hindi-speaking leads get the English template.</span></p>` : ''}
      <div class="la-tplgrid">${list.length ? list.map(function (t) {
        var editing = s.ui.editTpl === t.id;
        return h`<article class="la-tpl"><div class="la-tpl__head"><span class="la-ch">${chIcon(t.channel)}${t.channel}</span><span class="la-tag" data-tone="grey">${langName(t.lang)}</span>${t.since > 1 ? h`<span class="la-tag" data-tone="purple">New in v${t.since}</span>` : ''}${statusTag(t.status)}</div>
          <h2 class="la-h3">${t.name}</h2>
          ${editing ? h`<form data-form="la-tpl"><input type="hidden" name="id" value="${t.id}"><label class="la-field"><span class="sr-only">Message text</span><textarea name="body" rows="5" lang="${t.lang}">${t.body}</textarea></label>
              <p class="la-fine">Saving sends the template for approval again.</p><div class="la-row">${btn('Save and send for approval', null, { submit: true, variant: 'primary', icon: 'send' })}${btn('Cancel', 'la-tpledit', { data: { id: '' }, variant: 'ghost' })}</div></form>`
            : h`<p class="${'la-bubble la-bubble--' + t.channel.toLowerCase()}" lang="${t.lang}">${t.body.replace('{name}', t.lang === 'ja' ? '佐藤' : 'Riya').replace('{city}', 'Pune')}</p>
              <div class="la-row">${btn('Edit', 'la-tpledit', { data: { id: t.id }, icon: 'edit', variant: 'ghost' })}${t.status !== 'Approved' ? btn('Mark approved', 'la-tplapprove', { data: { id: t.id }, icon: 'check', variant: 'ghost' }) : ''}</div>`}
        </article>`;
      }) : h`<p class="la-empty">No templates for this filter.</p>`}</div>`;
  };

  R.rules = function (ctx) {
    var s = S(ctx), r = s.rules, IN = s.tz === 'IST';
    var hours = []; for (var i = 6; i <= 23; i++) hours.push((i < 10 ? '0' : '') + i + ':00');
    return h`${pageHead('Rules & setup', 'Shared rules every workflow follows. Saving creates a draft change.')}
      <form class="la-card" data-form="la-rules">
        <h2 class="la-h2">Consent and contact</h2>
        <div class="la-formgrid">
          <label class="la-field"><span>Contact window starts (${s.tz})</span><select name="start">${hours.map(function (x) { return h`<option${sel(x === r.start)}>${x}</option>`; })}</select></label>
          <label class="la-field"><span>Contact window ends (${s.tz})</span><select name="end">${hours.map(function (x) { return h`<option${sel(x === r.end)}>${x}</option>`; })}</select></label>
          <label class="la-field"><span>Follow-up limit per lead</span><input type="number" name="maxFollow" min="1" max="10" value="${r.maxFollow}"></label>
          <label class="la-field"><span>Ask for consent again after (days)</span><input type="number" name="reconsent" min="30" max="730" value="${r.reconsent}"></label>
        </div>
        ${IN ? h`<label class="la-check"><input type="checkbox" name="dnd" value="1"${chk(r.dnd)}><span>Check the DND list before every SMS and call (required)</span></label>` : ''}
        <label class="la-check"><input type="checkbox" name="quietSunday" value="1"${chk(r.quietSunday)}><span>No messages on Sundays</span></label>
        <h2 class="la-h2 la-mt">Priority and handoff</h2>
        <div class="la-formgrid">
          <label class="la-field"><span>Hand off at priority score</span><input type="number" name="threshold" min="40" max="100" value="${r.threshold}"></label>
          <label class="la-field"><span>Handoff destination</span><select name="queue">${[r.queue, IN ? 'Salesforce · IN_Senior_Desk queue' : 'Salesforce · JP_Branch queue'].map(function (x) { return h`<option${sel(x === r.queue)}>${x}</option>`; })}</select></label>
        </div>
        <div class="la-row">${btn('Save as draft', null, { submit: true, variant: 'primary', icon: 'save' })}</div>
      </form>
      <div class="la-grid2">
        <section class="la-card"><h2 class="la-h2">Channels and providers</h2><ul class="la-list">${s.providers.map(function (p) { return h`<li>${chIcon(p[0])}<span><strong>${p[1]}</strong><small>${p[3]}</small></span><span class="la-tag" data-tone="green">${p[2]}</span></li>`; })}</ul></section>
        <section class="la-card"><h2 class="la-h2">Users and roles</h2><ul class="la-list">${s.users.map(function (u) { return h`<li><span class="la-avatar la-avatar--sm" aria-hidden="true">${u[0].slice(0, 1)}</span><span><strong>${u[0]}</strong><small>${u[1]}</small></span><span class="la-tag" data-tone="${u[2] === 'Admin' ? 'blue' : 'grey'}">${u[2]}</span></li>`; })}</ul></section>
      </div>`;
  };

  R.handoff = function (ctx) {
    var s = S(ctx);
    var q = s.leads.filter(function (l) { return l.stage === 'Ready for sales' || l.stage === 'Handed off'; }).sort(function (a, b) { return (a.stage === b.stage ? b.score - a.score : a.stage === 'Ready for sales' ? -1 : 1); });
    return h`${pageHead('Sales handoff', 'Advisor view · ' + s.advisor.name + ', ' + s.advisor.role + ' · ' + s.rules.queue)}
      <div class="la-handgrid">${q.length ? q.map(function (l) {
        var w = wfOf(s, l.wf);
        return h`<article class="la-hand"><div class="la-hand__head"><span class="la-person"><span class="la-avatar" aria-hidden="true">${l.name.slice(0, 1)}</span><span><strong>${l.name}</strong><small>${l.id} · ${l.city}</small></span></span>${score(s, l.score)}</div>
          <div class="la-row la-row--tight">${stageTag(l.stage)}${l.callback ? h`<span class="la-tag" data-tone="blue">Call-back requested</span>` : ''}<span class="la-tag" data-tone="grey">${w ? w.name : ''}</span></div>
          <p class="la-summary">${l.survey[0][1]}. Prefers ${l.lang} on ${l.channel}. Top signal: ${l.reasons[0][0].toLowerCase()}. Last: ${l.timeline[l.timeline.length - 1][2].toLowerCase()}.</p>
          <div class="la-row">${l.stage === 'Ready for sales' ? btn('Accept and call', 'la-handoff', { data: { id: l.id }, variant: 'primary', icon: 'phone' }) : h`<span class="la-done">${icon('check-circle', { size: 14 })}With ${s.advisor.name}</span>`}${btn('View lead', 'la-go', { data: { screen: 'lead', id: l.id }, variant: 'ghost' })}</div>
        </article>`;
      }) : h`<p class="la-empty">No leads waiting for sales.</p>`}</div>`;
  };

  R.reports = function (ctx) {
    var s = S(ctx);
    var maxL = Math.max.apply(null, s.workflows.map(function (w) { return w.leads; }));
    return h`${pageHead('Reports', 'Output of lead nurturing · last 30 days · sample data', btn('Download CSV', 'la-csv', { icon: 'download' }))}
      <section class="la-card la-card--flush"><h2 class="la-h2 la-pad">Performance by workflow</h2><table class="la-table">
        <thead><tr><th>Workflow</th><th>Status</th><th>Leads</th><th class="la-num">Handed off</th><th class="la-num">Conversion</th></tr></thead>
        <tbody>${s.workflows.map(function (w) { return h`<tr><td><strong>${w.name}</strong></td><td>${w.active ? h`<span class="la-tag" data-tone="green">On</span>` : h`<span class="la-tag" data-tone="grey">Off</span>`}</td><td><span class="la-barcell">${bar(w.leads / maxL * 100)}<span>${fmt(w.leads)}</span></span></td><td class="la-num">${w.handed}</td><td class="la-num">${w.conv.toFixed(1)}%</td></tr>`; })}</tbody></table></section>
      <div class="la-grid2">
        <section class="la-card la-card--flush"><h2 class="la-h2 la-pad">Message delivery by channel</h2><table class="la-table">
          <thead><tr><th>Channel</th><th class="la-num">Sent</th><th>Delivered</th><th class="la-num">Engaged</th></tr></thead>
          <tbody>${s.channelStats.map(function (c) { return h`<tr><td><span class="la-ch">${chIcon(c[0])}${c[0]}</span></td><td class="la-num">${fmt(c[1])}</td><td><span class="la-barcell">${bar(c[2], 'green')}<span>${c[2]}%</span></span></td><td class="la-num">${c[3]}%</td></tr>`; })}</tbody></table></section>
        <section class="la-card la-card--flush"><h2 class="la-h2 la-pad">By language</h2><table class="la-table">
          <thead><tr><th>Language</th><th class="la-num">Leads</th><th class="la-num">Conversion</th></tr></thead>
          <tbody>${s.langStats.map(function (c) { return h`<tr><td>${c[0]}</td><td class="la-num">${fmt(c[1])}</td><td class="la-num">${c[2]}%</td></tr>`; })}</tbody></table>
          ${s.tz === 'IST' && s.v < 3 ? h`<p class="la-note la-pad">${icon('info', { size: 14 })}<span>Hindi leads get English templates in this version.</span></p>` : ''}</section>
      </div>`;
  };

  R.history = function (ctx) {
    var s = S(ctx);
    return h`${pageHead('Change history', 'What changed in each version, and your draft changes')}
      ${s.drafts.length ? h`<section class="la-card la-card--amber"><div class="la-editor__head"><h2 class="la-h2">Draft changes · not live yet</h2>${btn('Publish changes', 'la-publish', { variant: 'primary', icon: 'check' })}</div>
        <ul class="la-changes">${s.drafts.map(function (d) { return h`<li>${icon('edit', { size: 14 })}<span><strong>${d.what}</strong><small>${d.detail} · ${d.by} · ${d.at}</small></span></li>`; })}</ul></section>` : ''}
      <ol class="la-versions">${s.history.slice().reverse().map(function (x) {
        return h`<li class="${'la-version' + (x.v === s.v ? ' is-current' : '')}"><div class="la-version__head"><span class="la-version__v">v${x.v}</span><h2 class="la-h2">${x.title}</h2><span class="la-sub">${x.at}</span>${x.v === s.v ? h`<span class="la-tag" data-tone="blue">You are viewing this version</span>` : ''}</div>
          <ul class="la-changes">${x.items.map(function (it) { return h`<li>${icon(x.v === 1 ? 'check' : 'plus', { size: 14 })}<span>${it}</span></li>`; })}</ul></li>`;
      })}</ol>`;
  };

  function empty(ctx) {
    return h`<div class="p-proto-empty">${ui().emptyState({ illustration: 'documents', boxed: true, headingLevel: 1, title: 'This prototype has not been created yet', body: 'The working app appears after AIAE designs the system. Start design in AIAE, then open it from Prototype & versions.', actions: [{ label: 'Back to AIAE', variant: 'primary', href: ctx.nav.href('design', { sys: ctx.sys.id, view: 'architecture' }), icon: 'arrow-left' }] })}</div>`;
  }
  function title(ctx) { document.title = 'Prototype v' + curV(ctx) + ' · ' + S(ctx).product + ' · AIAE Lead Nurturing'; }

  AIAE.page('prototype', {
    shell: false, requiresSystem: true, tabs: false, coach: false,
    views: {
      app: {
        label: 'Prototype',
        render: function (ctx) {
          if (ctx.sim === 'loading') return h`<div class="p-proto-empty">${ui().skeleton({ kind: 'card', count: 2 })}</div>`;
          if (ctx.sim === 'error') return h`<div class="p-proto-empty">${ui().errorState({ title: "The prototype didn't load", body: 'Something went wrong while opening the prototype. Try again.', retryAction: 'proto-retry' })}</div>`;
          if (ctx.sim === 'empty' || !curV(ctx)) return empty(ctx);
          title(ctx);
          var scParam = ctx.params.screen;
          var sc = heroScreen(ctx);
          var s = S(ctx);

          if (!scParam || isHeroScreen(scParam)) {
            var protoData = (AIAE.content && AIAE.content(ctx.sys, 'design').prototype) || {};
            var v = curV(ctx);
            var features = AIAE.design ? AIAE.design.features(ctx.sys, v) : [];
            var ver = (AIAE.design ? AIAE.design.version(ctx.sys, v) : null) || {};
            var changedIn = {};
            (ver.changes || []).forEach(function (ch) { changedIn[ch.screen] = v; });

            var opts = {
              lang: ctx.sys.market === 'JP' ? 'ja' : 'en',
              market: ctx.sys.market || 'IN',
              v: v,
              features: features,
              changedIn: changedIn,
              custom: (ver && ver.custom) || (ctx.sys.design && ctx.sys.design.pending && ctx.sys.design.pending.text) || null,
              customScreen: (ver && ver.changes && ver.changes[0] && ver.changes[0].screen) || null,
              state: s.state || {}
            };

            var screenHtml = AIAE.widgets.prototype.screen(protoData, sc, opts);
            return h`<div class="p-proto" data-tour="prototype-app">
              ${banner(ctx)}
              <main id="main" class="p-proto-screen-canvas" aria-label="${screenInfo(sc, ctx).label}">
                ${screenHtml}
              </main>
            </div>`;
          }

          var body = scParam === 'signin' ? R.signin(ctx) : shell(ctx, scParam === 'lead' ? 'leads' : scParam === 'workflow' ? 'workflows' : scParam, R[scParam] ? R[scParam](ctx) : R.dashboard(ctx));
          return h`<div class="p-proto" data-tour="prototype-app">${banner(ctx)}<h1 class="sr-only">Prototype v${curV(ctx)} of ${ctx.sys.name}</h1>${body}</div>`;
        },
        mount: function (ctx) { if (curV(ctx)) title(ctx); }
      }
    },
    defaultView: function () { return 'app'; },
    actions: {
      'proto-retry': function (ctx) { ctx.nav.setView('app', { sim: null }); },
      'proto-switch-screen': function (ctx, el) {
        ctx.nav.setView('app', { screen: el.value });
      },
      'pp-go': function (ctx, el) {
        ctx.nav.setView('app', { screen: el.dataset.screen });
      },
      'pp-lead': function (ctx, el) {
        var s = S(ctx);
        s.state = s.state || {};
        s.state.lead = el.dataset.lead;
        ctx.nav.setView('app', { screen: 'lead-profile', lead: el.dataset.lead });
      },
      'pp-handoff': function (ctx, el) {
        var s = S(ctx);
        s.state = s.state || {};
        s.state.handedOff = el.dataset.lead;
        toast('Lead handed off to advisor queue.');
        ctx.rerender();
      },
      'proto-sheet-fill': function (ctx, el) {
        var ta = document.querySelector('#p-proto-screen-notes');
        if (ta) {
          ta.value = el.dataset.text;
          ta.focus();
        }
      },
      'proto-open-change': function (ctx, el) {
        var v = curV(ctx);
        var key = el.dataset.screen || heroScreen(ctx);
        var scInfo = screenInfo(key, ctx);
        var next = (AIAE.design ? AIAE.design.latest(ctx.sys) : v) + 1;
        var suggestions = {
          'signup': ['Shorter 1-line consent', 'Add phone number field', 'Remove life event question', 'Add instant quote preview'],
          'preferences': ['Add WhatsApp opt-in toggle', 'Set default quiet hours 21:00-08:00', 'Add channel frequency slider'],
          'thanks': ['Add Hindi thank-you message', 'Add policy brochure download link', 'Show advisor contact card'],
          'advisor-signin': ['Add MetLife Okta SSO button', 'Remember device toggle', 'Role switcher demo'],
          'lead-queue': ['Show priority score & reason on card', 'Add filter by product interest', 'Sort by SLA deadline'],
          'lead-profile': ['Highlight recent life events', 'Add income bracket tier', 'Show consultation notes history'],
          'nurture-timeline': ['Highlight clicked email events', 'Show WhatsApp delivery status', 'Filter by channel'],
          'handoff': ['Add warm-transfer summary notes', 'Include preferred appointment time', 'Auto-assign top advisor'],
          'campaign-dashboard': ['Add channel conversion chart', 'Show weekly drop-off funnel', 'Export CSV summary']
        }[key] || ['Update layout styling', 'Revise field copy', 'Add action button'];

        ui().sheet.open({
          title: 'Update ' + scInfo.label + ' · v' + v,
          description: 'Describe changes for this specific screen. AIAE will apply them and produce prototype version v' + next + '.',
          width: 520,
          body: h`<div class="c-form-stack">
            <label class="c-field"><span class="c-field__label">Quick suggestion chips</span>
              <div class="p-proto-suggest-row">
                ${suggestions.map(function (s) {
                  return h`<button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-action="proto-sheet-fill" data-text="${s}"><span>${s}</span></button>`;
                })}
              </div>
            </label>
            <label class="c-field"><span class="c-field__label">Describe what should change on this screen</span>
              <textarea class="c-textarea" name="screen_notes" id="p-proto-screen-notes" rows="4" placeholder="E.g., Modify fields, add disclaimer text, adjust action buttons..."></textarea>
            </label>
          </div>`,
          primary: 'Generate v' + next + ' with this change',
          secondary: 'Cancel',
          onOpen: function (d) {
            var ta = d.querySelector('#p-proto-screen-notes');
            d.addEventListener('click', function (ev) {
              var b = ev.target.closest('[data-action="proto-sheet-fill"]');
              if (b && ta) {
                ta.value = b.dataset.text;
                ta.focus();
              }
            });
          },
          onPrimary: function (d) {
            var ta = d.querySelector('#p-proto-screen-notes');
            var val = ta ? ta.value.trim() : '';
            if (!val) {
              ui().toast({ tone: 'warning', text: 'Please describe the change first.' });
              return false;
            }
            sendPrototypeChange(ctx, val, key);
            return true;
          }
        });
      },
      'proto-approve-btn': function (ctx) {
        var v = curV(ctx);
        AIAE.store.commit('Approve prototype from player', function (s) {
          s.gates = s.gates || {};
          s.gates.design = s.gates.design || {};
          s.gates.design.status = 'approved';
          s.gates.design.approvedAt = U.now();
          s.gates.design.approvedBy = ctx.user ? ctx.user.id : ctx.session.userId;
          s.gates.design.approvedVersion = v;
          s.design = s.design || {};
          s.design.approvedVersion = v;
          s.design.reviewVersion = v;
          (s.artifacts || []).forEach(function (a) {
            if (a.id === 'art-architecture' || a.id === ('art-prototype-v' + v)) {
              a.reviewed = true;
              a.reviewedAt = U.now();
              a.reviewedBy = ctx.user ? ctx.user.id : ctx.session.userId;
              a.status = 'approved';
            }
          });
        });
        AIAE.bus.emit('gate:approved', { gate: 'design', sysId: ctx.sys.id });
        ctx.jobs.startGroup(ctx.sys.id, ['plan.planning']);
        ui().toast({
          tone: 'success',
          title: 'Design approved',
          text: 'Registration and the ARB decision come next; the Build plan is drafted meanwhile.'
        });
        setTimeout(function () {
          window.location.href = ctx.nav.href('design', { sys: ctx.sys.id, view: 'governance' });
        }, 350);
      },
      'la-signin': function (ctx) { toast('Signed in as ' + S(ctx).user.name + ' (sample account).'); go(ctx, 'dashboard'); },
      'la-signout': function (ctx) { S(ctx).signedIn = false; ctx.nav.setView('app', { screen: 'signin', id: null }); },
      'la-go': function (ctx, el) { S(ctx).ui.step = null; S(ctx).ui.editTpl = null; go(ctx, el.dataset.screen, el.dataset.id ? { id: el.dataset.id } : null); },
      'la-search': function (ctx, el) { var s = S(ctx); s.ui.q = el.value; go(ctx, 'leads'); },
      'la-filter': function (ctx, el) { S(ctx).ui.f[el.dataset.key] = el.value; ctx.rerender(); },
      'la-clear': function (ctx) { var s = S(ctx); s.ui.f = {}; s.ui.q = ''; ctx.rerender(); },
      'la-pause': function (ctx, el) {
        var s = S(ctx), l = leadOf(s, el.dataset.id); if (!l) return;
        var resume = l.stage === 'Paused';
        l.stage = resume ? 'In nurture' : 'Paused';
        l.timeline.push(['System', 'out', (resume ? 'Nurture resumed by ' : 'Nurture paused by ') + s.user.name, now(s)]);
        toast(resume ? 'Nurture resumed for ' + l.name + '.' : 'Nurture paused for ' + l.name + '. No more messages until you resume.');
        ctx.rerender();
      },
      'la-reconsent': function (ctx, el) {
        var s = S(ctx), l = leadOf(s, el.dataset.id); if (!l) return;
        var ch = s.channels.indexOf('WhatsApp') !== -1 && l.consent.WhatsApp ? 'WhatsApp' : 'Email';
        l.timeline.push([ch, 'out', 'Re-consent request sent', now(s)]);
        toast('Re-consent request sent to ' + l.name + ' by ' + ch + '.');
        ctx.rerender();
      },
      'la-handoff': function (ctx, el) {
        var s = S(ctx), l = leadOf(s, el.dataset.id); if (!l) return;
        l.stage = 'Handed off';
        l.timeline.push(['System', 'out', 'Handed off to ' + s.advisor.name + ' · ' + s.rules.queue, now(s)]);
        toast(l.name + ' handed off. A task was created in ' + s.rules.queue + '.');
        ctx.rerender();
      },
      'la-wftoggle': function (ctx, el) {
        var s = S(ctx), w = wfOf(s, el.dataset.id); if (!w) return;
        w.active = !!el.checked;
        draft(s, w.name + ' workflow switched ' + (w.active ? 'on' : 'off'), 'Workflows');
        toast(w.name + ' is now ' + (w.active ? 'on' : 'off') + '. Saved as a draft change.');
        ctx.rerender();
      },
      'la-newwf': function () { ui().toast({ tone: 'info', text: 'New workflows are added by describing them to AIAE. This prototype shows the existing ones.' }); },
      'la-step': function (ctx, el) { S(ctx).ui.step = el.dataset.id || null; ctx.rerender(); },
      'la-tpllang': function (ctx, el) { S(ctx).ui.tplLang = el.dataset.key; ctx.rerender(); },
      'la-tplch': function (ctx, el) { S(ctx).ui.tplCh = el.value; ctx.rerender(); },
      'la-tpledit': function (ctx, el) { S(ctx).ui.editTpl = el.dataset.id || null; ctx.rerender(); },
      'la-tplapprove': function (ctx, el) {
        var s = S(ctx), t = tplOf(s, el.dataset.id); if (!t) return;
        t.status = 'Approved'; draft(s, 'Template approved: ' + t.name, 'Templates');
        toast(t.name + ' marked approved.'); ctx.rerender();
      },
      'la-publish': function (ctx) {
        var s = S(ctx), n = s.drafts.length; if (!n) return;
        s.history.push({ v: s.v, title: 'Published by ' + s.user.name, at: 'Today', items: s.drafts.map(function (d) { return d.what; }) });
        s.drafts = [];
        toast(n + ' ' + (n === 1 ? 'change' : 'changes') + ' published (sample data).'); ctx.rerender();
      },
      'la-csv': function () { ui().toast({ tone: 'info', text: 'In the real app this downloads the report. The prototype uses sample data only.' }); }
    },
    forms: {
      'pp-signup': function (ctx, form, d) {
        var s = S(ctx);
        s.state = s.state || {};
        s.state.submitted = true;
        toast('Intake form submitted successfully.');
        ctx.nav.setView('app', { screen: 'thanks' });
      },
      'pp-prefs': function (ctx, form, d) {
        toast('Preferences saved successfully.');
        ctx.nav.setView('app', { screen: 'thanks' });
      },
      'la-step': function (ctx, form, d) {
        var s = S(ctx), w = wfOf(s, d.wf); if (!w) return;
        var st = w.steps.filter(function (x) { return x.id === d.step; })[0]; if (!st) return;
        if (st.type === 'message') {
          st.channel = d.channel; st.template = d.template;
          var t = tplOf(s, d.template);
          draft(s, w.name + ': "' + st.title + '" now uses ' + (t ? t.name : d.template) + ' by ' + d.channel, 'Workflow editor');
        } else { st.wait = d.wait; st.title = 'Wait ' + d.wait; draft(s, w.name + ': wait changed to ' + d.wait, 'Workflow editor'); }
        s.ui.step = null;
        toast('Step saved as a draft change.'); ctx.rerender();
      },
      'la-tpl': function (ctx, form, d) {
        var s = S(ctx), t = tplOf(s, d.id); if (!t) return;
        t.body = d.body; t.status = 'Pending approval'; s.ui.editTpl = null;
        draft(s, 'Template edited: ' + t.name, 'Templates · sent for approval');
        toast(t.name + ' saved and sent for approval.'); ctx.rerender();
      },
      'la-rules': function (ctx, form, d) {
        var s = S(ctx), r = s.rules, ch = [];
        var next = { start: d.start, end: d.end, maxFollow: Number(d.maxFollow), reconsent: Number(d.reconsent), threshold: Number(d.threshold), queue: d.queue, dnd: s.tz === 'IST' ? !!d.dnd : r.dnd, quietSunday: !!d.quietSunday };
        if (next.start !== r.start || next.end !== r.end) ch.push('Contact window ' + next.start + '–' + next.end + ' ' + s.tz);
        if (next.maxFollow !== r.maxFollow) ch.push('Follow-up limit ' + next.maxFollow);
        if (next.threshold !== r.threshold) ch.push('Handoff at priority ' + next.threshold);
        if (next.queue !== r.queue) ch.push('Handoff to ' + next.queue);
        if (next.reconsent !== r.reconsent) ch.push('Re-consent after ' + next.reconsent + ' days');
        if (next.dnd !== r.dnd) ch.push('DND check ' + (next.dnd ? 'on' : 'off'));
        if (next.quietSunday !== r.quietSunday) ch.push('Sunday messages ' + (next.quietSunday ? 'off' : 'on'));
        if (!ch.length) { ui().toast({ tone: 'info', text: 'Nothing changed.' }); return; }
        Object.assign(r, next);
        draft(s, ch.join(' · '), 'Rules & setup');
        toast('Rules saved as a draft change.'); ctx.rerender();
      }
    }
  });

  AIAE.bus.on('job', function (e) {
    if (!e || e.type !== 'done') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || ctx.sys.id !== e.sysId) return;
    if (e.key === 'design.prototype-revise') {
      var v = AIAE.design ? AIAE.design.latest(ctx.sys) : (curV(ctx) + 1);
      ui().toast({ tone: 'success', title: 'Prototype v' + v + ' is ready', text: 'Showing updated screen.' });
      ctx.nav.setView('app', { v: v, screen: heroScreen(ctx) });
    }
  });
})();
