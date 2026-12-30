/* AIAE Lead Management — shell.js. Owner: package A3.
 * The app frame around every signed-in page (docs/CONTRACT.md §6, design_visual_system.md §2):
 * app bar · sidebar (workspace mode / system mode with the vertical lifecycle rail) · system header · view tabs ·
 * <main id="main"> with the page header · left explorer drawer · right Ask AIAE drawer.
 *
 *   AIAE.shell.mount(ctx)      first render (core boot)            AIAE.shell.render(ctx)  every rerender
 *   AIAE.shell.openExplorer(on) / toggleExplorer() / openAsk(on) / toggleAsk() / closeDrawers() / openSearch()
 *   AIAE.shell.askStage(ctx)   stage key the Ask AIAE drawer is scoped to
 *   AIAE.shell.placeholderPage(key, opts)  registers a placeholder page module (used by pages/*.js until replaced)
 *
 * Page module options read by the shell (all optional):
 *   shell:false            no frame (index, prototype): the view renders full screen
 *   layout                 'reading' | 'form' | 'dashboard' | 'canvas' (or fn(ctx, view)); a view may set its own layout
 *   title(ctx, view) / subtitle(ctx, view) / eyebrow(ctx, view) / headerActions(ctx, view)   page header (views may define title/subtitle/headerActions too)
 *   header:false           page renders its own header (also per view)
 *   tabs:false|true        view tabs row (default: on for stage pages, system and change)
 *   stageLock:false        the page handles a locked stage itself (default: shell renders ui.lockedState)
 *   coach:false            no automatic coach marks (default: coach key "<page>.<view>" shows once for first-time users)
 *   views[k].mount(ctx, el) runs whenever the view DOM is (re)created; views[k].update(ctx, el) runs when the shell kept it
 * The shell only replaces a region when its HTML changed, so open popovers, widget pan/zoom and typed text survive
 * job ticks. Region DOM: [data-region="appbar|sidebar|sysheader|tabs|pagehead|view|explorer|drawer"]. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var shell = AIAE.shell = AIAE.shell || {};
  var SA = AIAE.shellActions = AIAE.shellActions || {};
  var SF = AIAE.shellForms = AIAE.shellForms || {};

  /* ------------------------------------------------------------------ helpers */
  function ui() { return AIAE.ui || {}; }
  function icon(name, o) { return ui().icon ? ui().icon(name, o) : raw(''); }
  function L() { return AIAE.lifecycle || null; }
  function arr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  function clip(s, n) { s = String(s || '').replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1).replace(/\s+\S*$/, '') + '…' : s; }
  function call(fn, args, fallback) {
    if (typeof fn !== 'function') return fallback;
    try { return fn.apply(null, args); } catch (e) { console.error('AIAE shell: page hook failed', e); return fallback; }
  }
  function nav() { return AIAE.nav; }
  function href(page, p) { return nav().href(page, p || {}); }
  function width() { return window.innerWidth || document.documentElement.clientWidth || 1440; }
  function persistSession() { if (AIAE.store && typeof AIAE.store.persist === 'function') AIAE.store.persist(); }
  function announce(t) { if (AIAE.a11y && AIAE.a11y.announce) AIAE.a11y.announce(t); }
  function inField(el) {
    if (!el || el === document.body) return false;
    var t = el.tagName;
    return t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT' || el.isContentEditable;
  }
  function personName(id) { var p = AIAE.person(id); return p ? p.name : (id || 'Someone'); }
  function stageLabel(key, sys) { return AIAE.stageLabel(key, sys && sys.market) || key; }
  function marketName(code) { var m = AIAE.market(code); return (m && m.name) || (code === 'IN' ? 'India' : 'Japan'); }
  function safeStage(sys, key) { var lc = L(); try { return lc ? lc.stage(sys, key) : null; } catch (e) { return null; } }
  function safeProgress(sys) { var lc = L(); try { return lc ? lc.progress(sys) : null; } catch (e) { return null; } }
  function pending(ctx) {
    var lc = L();
    try {
      return lc ? lc.pendingApprovals(ctx.state, ctx.user).filter(function (item) {
        return AIAE.workspaceInScope(ctx.marketScope.id, item.workspaceId);
      }) : [];
    } catch (e) { return []; }
  }
  function systemsHere(ctx) {
    var lc = L();
    try { return lc ? lc.systemsInWorkspace(ctx.state, ctx.marketScope.id) : []; } catch (e) { return []; }
  }
  function runningStages(sys) {
    var out = {};
    var model = AIAE.model;
    Object.keys((sys && sys.jobs) || {}).forEach(function (k) {
      var j = sys.jobs[k];
      if (j && j.status === 'running') out[model && model.jobStage ? model.jobStage(k) : String(k).split('.')[0]] = true;
    });
    return out;
  }
  var MARK = '<svg class="s-mark" viewBox="0 0 34 36" aria-hidden="true" focusable="false"><path class="s-mark__a" d="M3 2c10 0 17 12 17 23v9H3z"/><path class="s-mark__b" d="M31 2c-10 0-17 12-17 23v9h17z"/></svg>';

  /* ------------------------------------------------------------------ shell state (per page load) */
  var S = {
    mounted: false, kind: null, cache: {}, regions: {},
    sbOverlay: false, sbCollapsed: false, explorer: false, ask: false, askTyping: false, askCount: -1,
    askAttachments: {}, askDrafts: {}, dismissedAskItem: null,
    coachKey: null, coachTimer: null, viewKey: null, lastCtx: null, mq: []
  };
  var railExpanded = {};
  try { railExpanded = JSON.parse(localStorage.getItem('aiae.v2.lifecycleGroups')) || {}; } catch (e) { /* storage unavailable */ }
  function saveRailExpanded() {
    try { localStorage.setItem('aiae.v2.lifecycleGroups', JSON.stringify(railExpanded)); } catch (e) { /* keep choices for this page */ }
  }
  shell.state = function () { return { explorer: S.explorer, ask: S.ask, sidebarOverlay: S.sbOverlay, sidebarCollapsed: S.sbCollapsed, kind: S.kind }; };

  /* ------------------------------------------------------------------ page context helpers */
  function isBare(ctx) {
    var def = ctx.page || {};
    var reg = AIAE.PAGES[ctx.pageKey] || {};
    return def.shell === false || reg.shell === false;
  }
  function pageStage(ctx) { var st = AIAE.stageByPage(ctx.pageKey); return st ? st.key : (ctx.page && ctx.page.stage) || null; }
  function isSystemMode(ctx) { return !!ctx.sys && ctx.pageKey !== 'new-system'; }
  function viewDef(ctx) { var d = ctx.page || {}; return d.views && ctx.view ? d.views[ctx.view] || null : null; }
  function registryViews(pageKey) {
    var st = AIAE.stageByPage(pageKey);
    if (st) return st.views.slice();
    var p = AIAE.PAGES[pageKey] || {};
    return (p.views || []).slice();
  }
  function pageViews(ctx) {
    var def = ctx.page || {};
    var stage = AIAE.workspaceAccess.stageFor(ctx.pageKey);
    function allowed(v) { return AIAE.workspaceAccess.canView(ctx, stage, v.key); }
    var base = registryViews(ctx.pageKey).filter(allowed);
    if (ctx.pageKey === 'data') return base.filter(function (v) {
      return ctx.view !== 'flow' && v.key !== 'flow' && AIAE.tour.allows('data', {view:v.key}, ctx);
    });
    if(ctx.pageKey==='design')return base.filter(function (v) { return AIAE.tour.allows(ctx.pageKey, {view:v.key}, ctx); });
    if (def.views && Object.keys(def.views).length) {
      return Object.keys(def.views).filter(function (k) { return def.views[k].tab !== false; }).map(function (k) {
        var known = base.filter(function (b) { return b.key === k; })[0];
        return { key: k, label: (def.views[k] && def.views[k].label) || (known && known.label) || k };
      }).filter(function (v) { return allowed(v) && AIAE.tour.allows(ctx.pageKey, {view:v.key}, ctx); });
    }
    return base;
  }
  function layoutOf(ctx) {
    var def = ctx.page || {}, v = viewDef(ctx);
    var l = (v && v.layout) || def.layout;
    if (typeof l === 'function') l = call(l, [ctx, ctx.view], null);
    return ['reading', 'form', 'dashboard', 'canvas'].indexOf(l) !== -1 ? l : 'dashboard';
  }
  function askStage(ctx) {
    if (S.askStageOverride) return S.askStageOverride;
    var st = pageStage(ctx);
    if (st) return st;
    if (ctx.pageKey === 'change') return 'change';
    if (ctx.pageKey === 'system') return 'system';
    return null;
  }
  shell.askStage = askStage;
  shell.askSend = function (ctx, stage, text, attachments) { return askSend(ctx, stage, text, attachments); };

  /* ------------------------------------------------------------------ frame */
  function ensureFrame(app, kind) {
    if (S.kind === kind && app.querySelector('[data-region="view"]')) return;
    S.cache = {};
    S.kind = kind;
    if (kind === 'bare') {
      app.className = 's-app s-app--bare';
      app.innerHTML = '<main id="main" class="s-bare" tabindex="-1"><div class="s-bare__view" data-region="view"></div></main>';
    } else {
      app.className = 's-app';
      app.innerHTML = '<div class="s-shell">' +
        '<header class="s-appbar" data-region="appbar"></header>' +
        '<div class="s-frame">' +
          '<aside id="s-sidebar" class="s-sidebar" data-region="sidebar" aria-label="Navigation"></aside>' +
          '<button type="button" class="s-nav-backdrop" data-action="shell-dismiss-navigation" aria-label="Close navigation" tabindex="-1"></button>' +
          '<div data-region="sbcollapse"></div>' +
          '<aside id="s-explorer" class="s-explorer" data-region="explorer" aria-label="Files" hidden></aside>' +
          '<div class="s-col">' +
            '<div class="s-sysheader" data-region="sysheader" hidden></div>' +
            '<div class="s-viewtabs" data-region="tabs" hidden></div>' +
            '<main id="main" class="s-main" tabindex="-1">' +
              '<div class="s-content"><div class="s-localtabs" data-region="localtabs" hidden></div><div class="s-subhead" data-region="subhead" hidden></div><div data-region="pagehead"></div><div class="s-view" data-region="view"></div></div>' +
            '</main>' +
          '</div>' +
          '<aside id="s-conversation-drawer" class="s-drawer" data-region="drawer" aria-label="Conversation" hidden></aside>' +
        '</div></div>';
    }
    S.regions = {};
    Array.prototype.forEach.call(app.querySelectorAll('[data-region]'), function (el) { S.regions[el.getAttribute('data-region')] = el; });
  }
  /* Replace a region only when its HTML changed. Returns true when the DOM was replaced. */
  function setRegion(name, content, hideWhenEmpty) {
    var el = S.regions[name];
    if (!el) return false;
    var str = content === null || content === undefined ? '' : String(content);
    if (hideWhenEmpty !== false) el.hidden = !str;
    if (S.cache[name] === str) return false;
    el.innerHTML = str;
    S.cache[name] = str;
    return true;
  }
  function sidebarMode(ctx) {
    var w = width();
    if (w >= 1280) return S.sbCollapsed ? { mode: 'rail', col: '56' } : { mode: 'full', col: '248' };
    if (w >= 1024) return { mode: S.sbOverlay ? 'overlay' : 'rail', col: '56' };
    return { mode: S.sbOverlay ? 'overlay' : 'hidden', col: '0' };
  }
  /* --s-mainw lets sticky decision bars span the whole content column (see shell.css). */
  var mainObserver = null;
  function measureMain(root) {
    var main = document.getElementById('main');
    if (!main || !root) return;
    root.style.setProperty('--s-mainw', main.clientWidth + 'px');
    if (!mainObserver && window.ResizeObserver) {
      mainObserver = new ResizeObserver(function () {
        var r = document.querySelector('#app > .s-shell'), m = document.getElementById('main');
        if (r && m) r.style.setProperty('--s-mainw', m.clientWidth + 'px');
      });
      mainObserver.observe(main);
    }
  }
  function applyFrameAttrs(ctx) {
    var root = document.querySelector('#app > .s-shell');
    if (!root) return;
    var sb = sidebarMode(ctx);
    var w = width();
    var hasSys = isSystemMode(ctx);
    root.setAttribute('data-sb', sb.mode);
    root.setAttribute('data-sbcol', sb.col);
    var navTrigger = root.querySelector('[data-action="shell-toggle-sidebar"]');
    if (navTrigger) navTrigger.setAttribute('aria-expanded', String(sb.mode === 'overlay'));
    root.setAttribute('data-explorer', hasSys && S.explorer ? (w >= 1280 ? 'push' : 'overlay') : '');
    root.setAttribute('data-drawer', hasSys && S.ask ? (w >= 1440 ? 'push' : 'overlay') : '');
    root.setAttribute('data-layout', layoutOf(ctx));
    root.setAttribute('data-sys', hasSys ? '1' : '');
    root.setAttribute('data-tabs', S.cache.tabs ? '1' : '');
    root.setAttribute('data-page', ctx.pageKey || '');
    root.setAttribute('data-view', ctx.view || '');
    measureMain(root);
    if (document.body) {
      document.body.setAttribute('data-s-drawer', hasSys && S.ask ? 'ask' : '');
      document.body.setAttribute('data-s-gatebar', document.querySelector('#main .c-gatebar:not(.c-gatebar--static)') ? '1' : '');
    }
  }

  /* ------------------------------------------------------------------ app bar */
  function systemContextHref(ctx, sys) {
    if (!sys) return ctx.pageKey === 'operations' ? href('operations') : href('systems');
    if (ctx.pageKey === 'boards') return href('boards', {sys:sys.id,view:ctx.view});
    return nav().systemHref(sys, { view: 'overview' });
  }
  function systemContextMeta(sys) {
    if (sys.status === 'in-use') return 'Business outcomes';
    var progress = safeProgress(sys) || { currentStage: 'context' };
    return stageLabel(progress.currentStage || 'context', sys);
  }
  function renderSystemContext(ctx) {
    var sys = isSystemMode(ctx) ? ctx.sys : null;
    var name = sys ? sys.name || sys.shortName : 'All projects';
    return h`<button type="button" class="s-system-context" data-action="shell-system-menu" data-system-id="${sys ? sys.id : ''}" aria-label="Project: ${name}" aria-haspopup="menu" aria-expanded="false">
      <span class="s-system-context__prefix">Project</span>${ctx.regionalAdmin && sys ? h`<span class="s-project-market">${sys.market}</span>` : ''}<span class="s-system-context__name">${name}</span>
      ${icon('chevron-down', { size: 14 })}
    </button>`;
  }
  function marketChoices() {
    return AIAE.marketOptions.slice()
      .sort(function (a,b) { return Number(b.id==='all')-Number(a.id==='all'); });
  }
  function renderMarketContext(ctx) {
    var market = ctx.marketScope;
    var name = AIAE.market(market.market)?.name || market.name;
    var badge = market.id==='all' ? icon('globe',{size:16}) : h`<span class="s-ws__tile" data-market="${market.market}">${market.market}</span>`;
    var content = h`${badge}<span class="s-ws__name">${name}</span><span class="s-ws__short" aria-hidden="true">${name}</span>`;
    return ctx.regionalAdmin ? h`<button class="s-ws" type="button" data-action="shell-market-menu" aria-label="Market: ${name}" aria-haspopup="menu" aria-expanded="false">${content}${icon('chevron-down',{size:14})}</button>`
      : h`<span class="s-ws s-ws--locked" title="${name} · Market locked">${content}${icon('lock',{size:14})}<span class="sr-only">Market locked</span></span>`;
  }
  function openSystemMenu(ctx, anchor) {
    var currentId = ctx.sys && ctx.sys.id;
    var rows = systemsHere(ctx).map(function (sys) {
      return h`<a class="s-system-option" role="menuitem" data-system-option="${sys.id}" href="${systemContextHref(ctx, sys)}"${raw(currentId === sys.id ? ' aria-current="page"' : '')}>
        ${ctx.regionalAdmin && sys.market ? h`<span class="s-project-market" title="${marketName(sys.market)}">${sys.market}</span>` : ''}
        <span class="s-system-option__body"><strong>${sys.name}</strong><span>${systemContextMeta(sys)}</span></span>
        ${currentId === sys.id ? icon('check', { size: 16 }) : ''}
      </a>`;
    });
    menuPopover(anchor, h`<div class="s-system-menu" role="menu" aria-label="My projects">
      <a class="s-system-option" role="menuitem" data-system-option="all" href="${systemContextHref(ctx, null)}"${raw(!currentId ? ' aria-current="page"' : '')}>
        <span class="s-system-option__mark" aria-hidden="true">${icon('systems', { size: 16 })}</span>
        <span class="s-system-option__body"><strong>All projects</strong><span>Project overview and approvals</span></span>
        ${!currentId ? icon('check', { size: 16 }) : ''}
      </a>
      <div class="s-system-menu__rule" aria-hidden="true"></div>${rows}
    </div>`, { pad: false, label: 'My projects', placement: 'bottom-start', className: 's-pop s-pop--systems' });
  }
  function renderAppbar(ctx) {
    var count = pending(ctx).length;
    var user = ctx.user || {};
    var narrow = width() < 1280;
    return h`<div class="s-appbar__start">
        ${narrow ? h`<button type="button" class="s-iconbtn" data-action="shell-toggle-sidebar" aria-label="Navigation" aria-controls="s-sidebar" aria-expanded="false" title="Navigation">${icon('menu', { size: 20 })}</button>` : ''}
        <a class="s-brand" href="${href('systems')}" aria-label="AIAE Lead Management, My projects">${raw(MARK)}<span class="s-brand__metlife">MetLife</span><span class="s-brand__divider" aria-hidden="true"></span><span class="s-brand__product">AIAE Lead Management</span></a>
        ${renderMarketContext(ctx)}${renderSystemContext(ctx)}
      </div>
      <div class="s-appbar__center">
        <button type="button" class="s-search" data-action="shell-search" aria-label="Search projects, documents and requirements" aria-haspopup="dialog" aria-expanded="false" aria-keyshortcuts="Control+K Meta+K" title="Search projects, documents and requirements">
          ${icon('search', { size: 16 })}<span class="s-search__ph">Search projects, documents, requirements</span><kbd class="s-search__kbd">Ctrl K</kbd>
        </button>
      </div>
      <div class="s-appbar__end">
        <button type="button" class="s-demo" data-action="shell-demo-info" data-tour="demo-badge" aria-haspopup="dialog" aria-expanded="false" title="About this demo environment">${icon('flask', { size: 14 })}<span class="s-demo__label">Demo environment</span></button>
        <button type="button" class="s-iconbtn s-tour-mobile" data-action="tour-toggle" aria-expanded="false" aria-controls="s-tour-panel" aria-label="Open demo tour" title="Demo tour">${icon('play', { size: 18 })}</button>
        <button type="button" class="s-iconbtn s-bell" data-action="shell-approvals" data-tour="approvals-bell" aria-haspopup="dialog" aria-expanded="false" aria-label="${count ? 'Approvals, ' + count + ' waiting for you' : 'Approvals, nothing waiting for you'}" title="Approvals">${icon('bell', { size: 20 })}${count ? h`<span class="s-bell__count" aria-hidden="true">${count > 9 ? '9+' : count}</span>` : ''}</button>
        <button type="button" class="s-iconbtn" data-action="shell-help" aria-haspopup="menu" aria-expanded="false" aria-label="Help" title="Help">${icon('help', { size: 20 })}</button>
        <button type="button" class="s-avatarbtn" data-action="shell-account" aria-haspopup="menu" aria-expanded="false" aria-label="Account: ${user.name || 'Signed in'}" title="${user.name || 'Account'}">${ui().avatar ? ui().avatar(user, { size: 28, decorative: true }) : ''}</button>
      </div>`;
  }

  /* ------------------------------------------------------------------ sidebar: workspace mode */
  function navItem(o) {
    return h`<li><a class="s-nav__item" href="${o.href}"${raw(o.active ? ' aria-current="page"' : '')} title="${o.label}">${icon(o.icon, { size: 18 })}<span class="s-nav__label">${o.label}</span>${o.count ? h`<span class="s-nav__count" aria-label="${o.count} waiting for you">${o.count}</span>` : ''}</a></li>`;
  }
  function renderWorkspaceNav(ctx) {
    var pk = ctx.pageKey;
    var count = pending(ctx).length;
    var systems = systemsHere(ctx).slice(0, 4);
    var recent = systems.map(function (sys) {
      var p = safeProgress(sys) || { overallPct: 0 };
      var inUse = sys.status === 'in-use';
      return h`<li><a class="s-recent" href="${nav().systemHref(sys)}" title="${sys.name}">${ctx.regionalAdmin?h`<span class="s-project-market" title="${marketName(sys.market)}">${sys.market}</span>`:h`<span class="s-recent__dot" data-market="${sys.market}" aria-hidden="true"></span>`}<span class="s-recent__name">${sys.shortName || sys.name}</span><span class="s-recent__meta">${inUse ? 'Business outcomes' : p.overallPct + '%'}</span></a></li>`;
    });
    return h`<nav class="s-nav" aria-label="Workspace">
        <ul class="s-nav__list">
          ${navItem({ href: href('systems'), icon: 'systems', label: 'Projects', active: pk === 'systems' || pk === 'new-system' })}
          ${navItem({ href: href('approvals'), icon: 'approvals', label: 'Approvals', active: pk === 'approvals', count: count })}
        </ul>
        ${recent.length ? h`<div class="s-nav__section"><h2 class="s-nav__heading">Recent projects</h2><ul class="s-nav__list s-nav__list--recent">${recent}</ul></div>` : ''}
      </nav>
      ${ctx.session.signedIn && AIAE.workspaceAccess.isAdmin(ctx.user,ctx.ws?.id,ctx.session) ? h`<div class="s-sidebar__foot">
        <ul class="s-nav__list">${navItem({ href: href('workspace'), icon: 'settings', label: 'Workspace settings', active: pk === 'workspace' })}</ul>
      </div>` : ''}`;
  }

  /* ------------------------------------------------------------------ sidebar: system mode */
  function railRing(info, running) {
    var R = ui();
    if (!R.progressRing) return '';
    if (info.key === 'monitor') {
      return info.status === 'locked' ? R.progressRing(0, { size: 24, icon: 'lock' }) : R.progressRing(100, { size: 24, tone: 'success', icon: 'activity' });
    }
    if (running && info.status !== 'done' && info.status !== 'locked') return R.progressRing(Math.max(info.pct || 0, 28), { size: 24, tone: 'ai', spin: true, showValue: false });
    switch (info.status) {
      case 'done': return R.progressRing(100, { size: 24, tone: 'success', icon: 'check' });
      case 'locked': return R.progressRing(0, { size: 24, icon: 'lock' });
      case 'invalidated': return R.progressRing(0, { size: 24, tone: 'warning', icon: 'alert-triangle' });
      default: return R.progressRing(info.pct || 0, { size: 24, showValue: false });
    }
  }
  function viewStatus(ctx, stageKey, viewKey, idx, info, bestIdx) {
    if (info.tourViews && info.tourViews[viewKey]) return { status: info.tourViews[viewKey] };
    if (!AIAE.preview && stageKey === 'data' && viewKey === 'flow' && ctx.sys.gates.design.status !== 'approved') {
      return {status:'locked', reason:'Approve Architecture before reviewing Business flow.'};
    }
    var isPage = pageStage(ctx) === stageKey && ctx.page && ctx.page.views && ctx.page.views[viewKey];
    if (isPage) {
      var vd = ctx.page.views[viewKey];
      var lockReason = call(vd.locked, [ctx], null);
      if (lockReason) return { status: 'locked', reason: lockReason };
      var s = call(vd.status, [ctx], null);
      if (s) return { status: s };
    }
    if (info.status === 'done') return { status: 'done' };
    if (info.status === 'locked') return { status: 'locked', reason: info.blockers && info.blockers[0] };
    if (bestIdx < 0) return { status: idx === 0 ? 'current' : 'available' };
    return { status: idx < bestIdx ? 'done' : idx === bestIdx ? 'current' : 'available' };
  }
  function pageViewHref(ctx, page, view) {
    var entry = AIAE.preview && page === 'design' && AIAE.tour && AIAE.tour.viewPreviewHref ? AIAE.tour.viewPreviewHref(ctx, page, view) : null;
    if (page === 'context' && view === 'analysis') return href(page, {sys:ctx.sys && ctx.sys.id,view:view,tour:null,tourId:null,at:AIAE.preview && ctx.view === 'conversation' ? 'context.ready' : ctx.params.at});
    return entry || href(page, {sys:ctx.sys && ctx.sys.id, view:view});
  }
  function activeTab(ctx) { return (viewDef(ctx) || {}).tabParent || ctx.view; }
  var lifecycleGroups = [
    {key:'requirements', label:'Requirements', stages:['context','requirements']},
    {key:'design', label:'Design', stages:['data','design']},
    {key:'testing', label:'Validation', stages:['cases','synthetic','prototype']},
    {key:'build', label:'Build', stages:['plan','build','test'], testViews:['final']},
    {key:'handover', label:'Handover', stages:['test'], testViews:['handover']}
  ];
  var lifecycleLinkLabels = {
    analysis:'Context review', review:'Business requirements', mapping:'Field mapping',
    flow:'Data flow', model:'ER diagram', architecture:'Architecture', build:'Code build'
  };
  function projectTool(ctx, key) { return AIAE.workspaceAccess.canView(ctx, AIAE.workspaceAccess.stageFor('system'), key); }
  function visibleRailViews(ctx, st, onlyViews) {
    return st.views.filter(function (view) {
      return (!onlyViews || onlyViews.includes(view.key)) && AIAE.workspaceAccess.canView(ctx, st, view.key) &&
        (st.views.length === 1 || AIAE.tour.allows(st.page, {view:view.key}, ctx));
    });
  }
  function groupLinks(ctx, st, info, onlyViews) {
    var onStage = pageStage(ctx) === st.key;
    var best = onStage ? activeTab(ctx) : nav().bestView(ctx.sys, st.key);
    var bestIdx = st.views.findIndex(function (view) { return view.key === best; });
    var single = st.views.length === 1;
    var visible = visibleRailViews(ctx, st, onlyViews);
    var mapping = visible.find(function (view) { return view.key === 'mapping'; });
    var model = visible.find(function (view) { return view.key === 'model'; });
    var links = st.key === 'data' ? [mapping, model, visible.find(function (view) { return view.key === 'flow'; })].filter(Boolean) : visible;
    return links.map(function (view) {
      var state = single || st.key === 'test' && info.status === 'locked' ? {status:info.status, reason:info.blockers && info.blockers[0]} :
        viewStatus(ctx, st.key, view.key, st.views.indexOf(view), info, bestIdx);
      var label = lifecycleLinkLabels[view.key] || (single ? stageLabel(st.key, ctx.sys) : view.label);
      var active = onStage && (single || view.key === best);
      var preview = single && AIAE.preview && AIAE.tour.stagePreviewHref(ctx, st.key);
      var route = preview || (single ? nav().stageHref(ctx.sys, st.key) : pageViewHref(ctx, st.page, view.key));
      var marker = state.status === 'done' ? icon('check', {size:12}) :
        state.status === 'locked' && !AIAE.preview ? icon('lock', {size:12}) : h`<span class="s-rail__dot"></span>`;
      return h`<li><a class="s-rail__sub" data-stage="${st.key}" data-status="${state.status}"
        href="${route}" title="${state.status === 'locked' && state.reason ? state.reason : label}"
        ${raw(active ? 'aria-current="page"' : '')}${raw(!onStage ? ' data-stage-link' : '')}>
        <span class="s-rail__subicon" aria-hidden="true">${marker}</span><span class="s-rail__sublabel">${label}</span></a></li>`;
    });
  }
  function testGroupInfo(ctx, group, info) {
    var finalGate = ctx.sys.gates.uatRelease;
    var status = info.tourViews?.[group.testViews[0]];
    if (group.key === 'build') {
      if (finalGate.status === 'approved' || status === 'done') return {...info,status:'done',pct:100};
      return info;
    }
    if (!AIAE.preview && finalGate.status !== 'approved') {
      return {...info,status:'locked',pct:0,blockers:['Approve Application Testing before opening Handover.']};
    }
    return info;
  }
  function lifecycleGroup(ctx, group, visible, progress, running) {
    var stages = group.stages.map(function (key) { return visible[key]; }).filter(function (st) {
      return st && (st.key !== 'test' || visibleRailViews(ctx, st, group.testViews).length);
    });
    if (!stages.length) return '';
    var infos = stages.map(function (st) {
      var info = progress.stages[st.key] || safeStage(ctx.sys, st.key) || {status:'locked', pct:0};
      return st.key === 'test' ? testGroupInfo(ctx, group, info) : info;
    });
    var active = stages.some(function (st) {
      return pageStage(ctx) === st.key && (st.key !== 'test' || group.testViews.includes(activeTab(ctx)));
    });
    var done = infos.every(function (info) { return info.status === 'done'; });
    var needs = !done && stages.some(function (st, idx) {
      return !infos[idx].sampleOnly && !['done','locked'].includes(infos[idx].status) && L().needsYou(ctx.sys, st.key, ctx.user);
    });
    var pct = Math.round(infos.reduce(function (total, info) { return total + (info.pct || 0); }, 0) / infos.length);
    var status = done ? 'done' :
      infos.some(function (info) { return info.status === 'invalidated'; }) ? 'invalidated' :
      infos.every(function (info) { return info.status === 'locked'; }) ? 'locked' : active ? 'current' : 'available';
    var working = stages.some(function (st, idx) { return running[st.key] && infos[idx].status !== 'done' && infos[idx].status !== 'locked'; });
    var expanded = sidebarMode(ctx).mode !== 'rail' && railExpanded[group.key] !== false;
    var items = stages.map(function (st, idx) {
      var views = st.key === 'data' ? ['mapping','model'] : st.key === 'test' ? group.testViews : null;
      return groupLinks(ctx, st, infos[idx], views);
    });
    // Mapping and Business flow share a page, with Architecture reviewed between them.
    if (group.key === 'design' && stages.includes(visible.data)) {
      items.push(groupLinks(ctx, visible.data, infos[stages.indexOf(visible.data)], ['flow']));
    }
    var inputs = group.key === 'requirements' && visible.context && projectTool(ctx,'files');
    var hasInputs = arr(ctx.sys.context && ctx.sys.context.sources).length > 0;
    return h`<li class="s-rail__group" data-group="${group.key}" data-status="${status}" data-active="${active ? '1' : '0'}">
      <button type="button" class="s-rail__row s-rail__group-toggle" data-action="shell-toggle-lifecycle-group" data-group="${group.key}"
        aria-expanded="${expanded ? 'true' : 'false'}" aria-controls="s-rail-group-${group.key}" title="${group.label}"
        aria-label="${group.label}, ${done ? 'done' : needs ? 'needs you' : status === 'invalidated' ? 'needs redo' : status === 'locked' ? 'locked' : pct+'%'}">
        <span class="s-rail__icon" aria-hidden="true">${railRing({status:status,pct:pct}, working)}</span>
        <span class="s-rail__label">${group.label}</span>${needs ? h`<span class="s-pill" aria-hidden="true">Needs you</span>` : ''}
        <span class="s-rail__group-chevron" aria-hidden="true">${icon(expanded ? 'chevron-down' : 'chevron-right', {size:14})}</span>
      </button>
      <ol class="s-rail__subs s-rail__group-links" id="s-rail-group-${group.key}" ${raw(expanded ? '' : 'hidden')}>
        ${inputs ? h`<li><button type="button" class="s-rail__sub" data-status="${hasInputs ? 'done' : 'available'}" data-action="shell-toggle-explorer">
          <span class="s-rail__subicon" aria-hidden="true">${hasInputs ? icon('check', {size:12}) : h`<span class="s-rail__dot"></span>`}</span><span class="s-rail__sublabel">Inputs</span>
        </button></li>` : ''}${items}
      </ol>
    </li>`;
  }
  function filesCount(sys) {
    var c = sys.context || {};
    return arr(c.sources).length + arr(sys.artifacts).length;
  }
  function renderSystemNav(ctx) {
    var sys = ctx.sys;
    var prog = safeProgress(sys) || { overallPct: 0, stages: {}, currentStage: 'context' };
    var running = runningStages(sys);
    var inUse = sys.status === 'in-use';
    var live = sys.revision && sys.revision.live;
    var visible = Object.fromEntries(AIAE.aiaeStages().filter(function (st) {
      return AIAE.workspaceAccess.canView(ctx, st) && AIAE.tour.allows(st.page, {}, ctx);
    }).map(function (st) { return [st.key, st]; }));
    var rows = lifecycleGroups.map(function (group) { return lifecycleGroup(ctx, group, visible, prog, running); });
    var statusLine = inUse ? 'Sample release · Version ' + (live || 1) : 'Overall progress';
    var R = ui();
    return h`<a class="s-back" href="${href('systems')}" title="My projects">${icon('arrow-left', { size: 16 })}<span class="s-nav__label">My projects</span></a>
      <a class="s-mini" href="${nav().systemHref(sys, { view: 'overview' })}" title="${sys.name}"${raw(ctx.pageKey === 'system' && ctx.view === 'overview' ? ' aria-current="page"' : '')}>
        <span class="s-mini__ring" aria-hidden="true">${R.progressRing ? R.progressRing(inUse ? 100 : prog.overallPct, { size: 32, tone: inUse ? 'success' : null, valueLabel: inUse ? '' : String(prog.overallPct), checkAtFull: true }) : ''}</span>
        <span class="s-mini__body">
          <span class="s-mini__name">${sys.name}</span>
          <span class="s-mini__progress"><span>${statusLine}</span>${inUse ? '' : h`<span class="s-mini__pct">${prog.overallPct}%</span>`}</span>
          ${inUse ? '' : (R.progressBar ? R.progressBar(prog.overallPct, { size: 4, label: 'Overall progress', autoTone: false }) : '')}
        </span>
      </a>
      <nav class="s-rail" aria-label="Lifecycle" data-tour="lifecycle-rail">
        <ol class="s-rail__list">${rows}</ol>
      </nav>
      ${projectTool(ctx, 'settings') && AIAE.tour.allows('system', {view:'settings'}, ctx) ? h`<div class="s-sidebar__foot"><ul class="s-nav__list">${navItem({href:nav().systemHref(sys,{view:'settings',section:'general'}),icon:'settings',label:'Settings',active:ctx.pageKey==='system'&&ctx.view==='settings'})}</ul></div>` : ''}`;
  }
  function sidebarCollapseControl() {
    if (width() < 1280) return '';
    var collapsed = S.sbCollapsed;
    var label = collapsed ? 'Expand navigation' : 'Collapse navigation';
    return h`<button type="button" class="s-sidebar__toggle" data-action="shell-toggle-sidebar-collapse" aria-controls="s-sidebar" aria-expanded="${!collapsed}" aria-label="${label}" title="${label}">${icon(collapsed ? 'chevron-right' : 'chevron-left', { size: 16 })}</button>`;
  }
  function renderSidebar(ctx) {
    return h`<div class="s-sidebar__overlay-head"><strong>Navigation</strong><button type="button" class="s-iconbtn" data-action="shell-dismiss-navigation" aria-label="Close navigation">${icon('x', { size: 18 })}</button></div>${isSystemMode(ctx) ? renderSystemNav(ctx) : renderWorkspaceNav(ctx)}`;
  }

  /* ------------------------------------------------------------------ system header */
  function stageStatus(ctx) {
    var sys = ctx.sys;
    var key = pageStage(ctx);
    var prog = safeProgress(sys);
    if (!key || key === 'monitor') {
      if (key === 'monitor' || sys.status === 'in-use') {
        var m = AIAE.market(sys.market) || {};
        var chip = m.monitoringChip || (m.goLiveMode === 'poc' ? 'POC · sample traffic' : 'Pilot');
        return { label: 'Monitor · ' + chip, name: 'Monitor', value: chip, pct: 100, tone: 'success', icon: 'activity' };
      }
      key = prog ? prog.currentStage : 'context';
    }
    var info = (prog && prog.stages[key]) || safeStage(sys, key) || { status: 'locked', pct: 0 };
    var running = runningStages(sys)[key] && info.status !== 'done';
    var txt = info.status === 'done' ? 'Done' : info.status === 'locked' ? 'Locked' : info.status === 'invalidated' ? 'Needs redo' : (info.pct || 0) + '%';
    return { label: stageLabel(key, sys) + ' · ' + txt, name: stageLabel(key, sys), value: txt, pct: info.status === 'done' ? 100 : (info.pct || 0), tone: info.status === 'done' ? 'success' : running ? 'ai' : info.status === 'invalidated' ? 'warning' : null, icon: info.status === 'locked' ? 'lock' : null, spin: running };
  }
  function stageHeading(ctx) {
    var headings = {
      context: {conversation:'Clarification questions', questions:'Clarification questions', analysis:'Context review', package:'Context review'},
      requirements:'Business requirements',
      data: {sources:'Data sources', mapping:'Field mapping', flow:'Data flow', model:'ER diagram'},
      design:'Architecture',
      cases:'Test cases',
      'interactive-prototype':'Interactive prototype',
      'synthetic-data':'Synthetic test data',
      plan:'Implementation plan',
      build:'Code build',
      test:{final:'Application testing', evidence:'Application testing', handover:'Handover'},
      system:{overview:'Project overview', settings:'Project settings', audit:'Audit logs', logs:'AI recommendations'},
      improvements:'AI recommendations'
    };
    var heading = headings[ctx.pageKey];
    return (typeof heading === 'string' ? heading : heading?.[ctx.view]) || call(viewDef(ctx)?.title, [ctx], '') || AIAE.stage(ctx.page?.stage || ctx.pageKey)?.label || 'Project overview';
  }
  function renderSysHeader(ctx) {
    var sys = ctx.sys;
    if (!isSystemMode(ctx)) return '';
    var R = ui();
    var ss = stageStatus(ctx);
    var files = filesCount(sys);
    return h`<div class="s-sysheader__main">
        <h1 class="s-sysheader__name" id="s-system-title">${stageHeading(ctx)}</h1>
      </div>
      <div class="s-sysheader__end">
        <span class="s-stagestat" title="${ss.label}">${R.progressRing ? R.progressRing(ss.pct, { size: 24, tone: ss.tone, icon: ss.icon, spin: ss.spin, showValue: false, label: ss.label }) : ''}<span class="s-stagestat__label" aria-hidden="true"><span class="s-stagestat__name">${ss.name} · </span>${ss.value}</span></span>
        ${projectTool(ctx,'files') ? h`<button type="button" class="s-hbtn" data-action="shell-toggle-explorer" data-tour="explorer" aria-label="${files ? 'Files, ' + U.plural(files, 'document') : 'Files'}" aria-expanded="${S.explorer ? 'true' : 'false'}" aria-controls="s-explorer" title="Files: inputs and generated documents">${icon('folder', { size: 16 })}<span class="s-hbtn__label">Files</span>${files ? h`<span class="s-hbtn__count">${files}</span>` : ''}</button>` : ''}
        <button type="button" class="s-hbtn s-hbtn--ai" data-action="shell-toggle-ask" data-tour="ask-aiae" aria-label="Conversation" aria-expanded="${S.ask ? 'true' : 'false'}" aria-controls="s-conversation-drawer" title="System conversation">${icon('chat', { size: 16 })}<span class="s-hbtn__label">Conversation</span></button>
        <button type="button" class="s-iconbtn" data-action="shell-project-more" aria-label="More actions for ${sys.name}" title="More" aria-haspopup="menu" aria-expanded="false">${icon('more-horizontal', {size:20})}</button>
      </div>`;
  }

  /* ------------------------------------------------------------------ view tabs */
  function wantsTabs(ctx) {
    var def = ctx.page || {};
    if (def.tabs === false || ctx.pageKey === 'new-system') return false;
    if (def.tabs === true) return true;
    return !!(AIAE.stageByPage(ctx.pageKey) || ctx.pageKey === 'system' || ctx.pageKey === 'change');
  }
  function headerTabBar(options, local) {
    return h`<div class="${local ? 's-localtabs__inner' : 's-viewtabs__inner'}">${ui().tabs(Object.assign({id: 's-viewtabs', flush: true}, options))}</div>`;
  }
  function renderTabs(ctx, local) {
    if (!!local !== isSystemMode(ctx) || !wantsTabs(ctx)) return '';
    if (local && (viewDef(ctx)?.hideLocalTabs || viewDef(ctx)?.localNavigation === false)) return '';
    var views = pageViews(ctx), view = viewDef(ctx);
    if (!views.length) return '';
    if (view && view.headerTabs && views.some(function (v) { return v.key === ctx.view; }) && !stageLock(ctx)) {
      var options = view.headerTabs(ctx);
      if (options) return headerTabBar(options, local);
    }
    // Lifecycle routes are already present in the sidebar. Only page-local mode
    // controls (above), and navigation absent from the sidebar, belong in content.
    if (local && AIAE.aiaeStages().some(function (stage) { return stage.page === ctx.pageKey; })) return '';
    var st = AIAE.stageByPage(ctx.pageKey);
    if (views.length === 1 && st?.views.length === 1 && AIAE.aiaeStages().includes(st)) return '';
    var info = st && ctx.sys ? safeStage(ctx.sys, st.key) : null;
    var best = st && ctx.sys ? nav().bestView(ctx.sys, st.key) : null;
    var bestIdx = views.map(function (v) { return v.key; }).indexOf(best);
    var keep = {};
    if (ctx.sys) keep.sys = ctx.sys.id;
    if (ctx.params.change) keep.change = ctx.params.change;
    var items = views.map(function (v, i) {
      var vs = st && info ? viewStatus(ctx, st.key, v.key, i, info, bestIdx) : { status: 'available' };
      var vd = ctx.page && ctx.page.views && ctx.page.views[v.key];
      if (!st && vd) {
        var lr = call(vd.locked, [ctx], null);
        if (lr) vs = { status: 'locked', reason: lr };
        else { var s2 = call(vd.status, [ctx], null); if (s2) vs = { status: s2 }; }
      }
      return {
        key: v.key, label: v.label, href: vs.status === 'locked' ? null : AIAE.preview ? pageViewHref(ctx, ctx.pageKey, v.key) : href(ctx.pageKey, Object.assign({}, keep, { view: v.key })),
        locked: vs.status === 'locked', disabled: vs.status === 'locked', disabledReason: vs.reason || 'Not available yet', icon: vs.status === 'done' && v.key !== ctx.view ? 'check-circle' : null,
        description: vs.reason ? v.label + ': ' + vs.reason : null, data: { status: vs.status }
      };
    });
    var label = st ? stageLabel(st.key, ctx.sys) + ' steps' : (AIAE.PAGES[ctx.pageKey] || {}).title || 'Views';
    return headerTabBar({items: items, active: activeTab(ctx), label: label}, local);
  }

  /* ------------------------------------------------------------------ page header + view */
  function stageLock(ctx) {
    var def = ctx.page || {};
    var key = pageStage(ctx);
    if (def.stageLock === false || viewDef(ctx)?.stageLock === false || !ctx.sys || !key || ctx.sim || (AIAE.preview && ctx.pageKey === 'plan')) return null;
    if (AIAE.preview && ctx.pageKey === 'test' && AIAE.deliveryBuild.sample(ctx.sys)) return null;
    var info = safeStage(ctx.sys, key);
    if (!info || info.status !== 'locked') return null;
    var title = stageLabel(key, ctx.sys) + ' is locked';
    var reason = (info.blockers && info.blockers[0]) || 'It unlocks when the previous stage is approved.';
    if (AIAE.aiaeStages().some(function (stage) { return stage.key === key; })) return { title: title, reason: reason };
    var prog = safeProgress(ctx.sys);
    var cur = prog ? prog.currentStage : null;
    var preceding = AIAE.aiaeStages().slice(0, AIAE.aiaeStages().map(function (stage) { return stage.key; }).indexOf(key));
    var missing = preceding.find(function (stage) { return safeStage(ctx.sys, stage.key).status !== 'done'; });
    if (missing) cur = missing.key;
    return {
      title: title,
      reason: reason,
      href: cur && cur !== key ? nav().stageHref(ctx.sys, cur) : nav().systemHref(ctx.sys, { view: 'overview' }),
      hrefLabel: cur && cur !== key ? 'Go to ' + stageLabel(cur, ctx.sys) : 'Open system home'
    };
  }
  function pageTitle(ctx) {
    var def = ctx.page || {}, v = viewDef(ctx);
    return call(v && v.title, [ctx], null) || call(def.title, [ctx, ctx.view], null) || AIAE.routeTitle(ctx.pageKey, ctx.view, ctx.sys);
  }
  function pageHeadParts(ctx) {
    var def = ctx.page || {}, v = viewDef(ctx);
    var sub = call(v && v.subtitle, [ctx], null) || call(def.subtitle, [ctx, ctx.view], null);
    var actions = call(v && v.headerActions, [ctx], null) || call(def.headerActions, [ctx, ctx.view], null);
    var key = pageStage(ctx);
    var eyebrow = def.eyebrow !== undefined ? call(def.eyebrow, [ctx, ctx.view], def.eyebrow) : null;
    if (eyebrow === null && key && ctx.sys) {
      var st = AIAE.stage(key);
      var idx = AIAE.stages.indexOf(st);
      eyebrow = ctx.pageKey === 'requirements' && ctx.view === 'review' ? '' : ctx.pageKey === 'context' && ctx.view === 'conversation' ? 'Context · Clarification questions' : ctx.pageKey === 'context' && ctx.view === 'analysis' ? 'Context · Review' : ctx.pageKey === 'context' && ctx.view === 'package' ? 'Context · Context package' : key === 'monitor' ? stageLabel(key, ctx.sys) : 'Stage ' + (idx + 1) + ' of ' + AIAE.aiaeStages().length + ' · ' + stageLabel(key, ctx.sys);
    }
    /* The compact header carries stage guidance for views already named by their tabs. */
    var compact = isSystemMode(ctx) || (v && v.compactHead !== undefined ? !!call(v.compactHead, [ctx], v.compactHead)
      : def.compactHead !== undefined ? !!def.compactHead : !!S.cache.tabs);
    return { title: pageTitle(ctx), sub: sub, actions: actions, eyebrow: eyebrow, compact: compact, tabs: !!S.cache.tabs };
  }
  function renderSubHead(ctx, picker, historical) {
    var p = pageHeadParts(ctx);
    var view = viewDef(ctx);
    var stageDescription = call(view?.stageDescription, [ctx], null);
    if (picker || stageDescription) {
      var description = stageDescription || p.sub;
      var actions = !historical && !stageLock(ctx) ? p.actions : '';
      var tourKey = call(view?.stageIntroTour, [ctx], view?.stageIntroTour) || '';
      return h`<header class="s-stage-description" data-tour="${tourKey}" data-context-help="off">
        <div class="s-stage-description__context">
          ${description ? h`<p class="s-subhead__sub">${description}</p>` : ''}
          ${actions ? h`<div class="s-subhead__actions">${actions}</div>` : ''}
        </div>
        ${picker}
      </header>`;
    }
    if (!p.compact || !(p.eyebrow || p.sub || p.actions)) return '';
    return h`<header class="s-subhead__inner">
      ${p.eyebrow ? h`<p class="s-subhead__stage">${p.eyebrow}</p>` : ''}
      ${p.sub ? h`<p class="s-subhead__sub">${p.sub}</p>` : ''}
      ${p.actions ? h`<div class="s-subhead__actions">${p.actions}</div>` : ''}
    </header>`;
  }
  function renderPageHead(ctx, hasVersion) {
    var def = ctx.page || {}, v = viewDef(ctx);
    if (isSystemMode(ctx) || hasVersion || v?.stageDescription || def.header === false || v?.header === false) return '';
    var p = pageHeadParts(ctx);
    if (p.compact) return '';   /* rendered by renderSubHead, outside the max-width content column */
    return h`<header class="s-pagehead">
      <div class="s-pagehead__text">
        ${p.eyebrow ? h`<p class="s-pagehead__eyebrow">${p.eyebrow}</p>` : ''}
        <h1 class="s-pagehead__title" id="s-page-title">${p.title}</h1>
        ${p.sub ? h`<p class="s-pagehead__sub">${p.sub}</p>` : ''}
      </div>
      ${p.actions ? h`<div class="s-pagehead__actions">${p.actions}</div>` : ''}
    </header>`;
  }
  function renderViewBody(ctx) {
    var def = ctx.page || {}, v = viewDef(ctx);
    var R = ui();
    try {
      var lock = stageLock(ctx);
      if (lock) return R.lockedState ? R.lockedState({ title: lock.title, reason: lock.reason, href: lock.href, hrefLabel: lock.hrefLabel }) : lock.reason;
      var reason = v ? call(v.locked, [ctx], null) : null;
      if (reason) {
        return R.lockedState({ title: 'This step is locked', reason: reason, href: ctx.sys && pageStage(ctx) ? nav().stageHref(ctx.sys, pageStage(ctx)) : null, hrefLabel: 'Go to the current step' });
      }
      var out = null;
      if (v && typeof v.render === 'function') out = v.render(ctx);
      else if (typeof def.render === 'function') out = def.render(ctx);
      else {
        out = R.emptyState ? R.emptyState({ illustration: 'documents', title: 'This screen is being built', body: 'It arrives in the next build step.', boxed: !isBare(ctx), headingLevel: isBare(ctx) ? 1 : 2 }) : '';
        if (isBare(ctx)) out = h`<div class="s-bareph"><p class="s-bareph__brand">${raw(MARK)}<span>AIAE Lead Management</span></p>${out}</div>`;
      }
      return h`${out === undefined || out === null ? '' : out}`;
    } catch (e) {
      console.error('AIAE: view render failed (' + ctx.pageKey + ' / ' + ctx.view + ')', e);
      return R.errorState ? R.errorState({ title: "This view didn't load", body: 'Something went wrong while drawing this screen. Your work is saved. Reload the page to try again.' }) : '';
    }
  }
  function mountView(ctx, replaced) {
    var el = S.regions.view;
    if (!el || (stageLock(ctx))) return;
    var def = ctx.page || {}, v = viewDef(ctx);
    if (v && call(v.locked, [ctx], null)) return;
    var hook = replaced ? ((v && v.mount) || def.mount) : ((v && v.update) || def.update);
    if (typeof hook === 'function') {
      try { hook.call(v || def, ctx, el); } catch (e) { console.error('AIAE: view ' + (replaced ? 'mount' : 'update') + ' failed (' + ctx.pageKey + ' / ' + ctx.view + ')', e); }
    }
  }

  /* ------------------------------------------------------------------ explorer drawer */
  var ARTIFACT_PLAN = [
    { kind: 'context-summary', title: 'Context summary', stage: 'context', view: 'analysis', icon: 'file-text' },
    { kind: 'source-register', title: 'Source register', stage: 'context', view: 'analysis', icon: 'table' },
    { kind: 'journey-map', title: 'Lead journey map', stage: 'context', view: 'analysis', icon: 'route' },
    { kind: 'requirements', title: 'Requirements', stage: 'requirements', view: 'review', icon: 'list-check' },
    { kind: 'test-scenarios', title: 'Test and UAT cases', stage: 'data', view: 'cases', icon: 'flask' },
    { kind: 'uat-sheet-draft', title: 'Draft UAT sheet (not executed)', stage: 'data', view: 'cases', icon: 'file-text' },
    { kind: 'data-mapping', title: 'Data mapping', stage: 'data', view: 'mapping', icon: 'arrow-right-left' },
    { kind: 'data-flow', title: 'Data-flow diagram', stage: 'data', view: 'flow', icon: 'workflow' },
    { kind: 'database-design', title: 'ER diagram', stage: 'data', view: 'model', icon: 'database' },
    { kind: 'architecture', title: 'System and infrastructure architecture', stage: 'design', view: 'architecture', icon: 'systems' },
    { kind: 'ai-architecture', title: 'AI architecture', stage: 'design', view: 'architecture', icon: 'sparkles' },
    { kind: 'prototype', title: 'HTML prototype', stage: 'prototype', view: 'prototype', icon: 'smartphone' },
    { kind: 'build-plan', title: 'Build plan', stage: 'plan', view: 'plan', icon: 'plan' },
    { kind: 'evidence-report', title: 'Evidence report', stage: 'test', view: 'evidence', icon: 'shield-check' }
  ];
  var ART_STATUS = { drafting: 'drafting', draft: 'ai-draft', approved: 'approved', 'needs-input': 'needs-review', stale: 'invalidated' };
  function explorerSection(id, title, count, body, open) {
    return h`<details class="s-exsec" data-sec="${id}"${raw(open ? ' open' : '')}><summary class="s-exsec__head"><span class="s-exsec__chev" aria-hidden="true">${icon('chevron-right', { size: 14 })}</span><span class="s-exsec__title">${title}</span>${count !== null && count !== undefined ? h`<span class="s-exsec__count">${count}</span>` : ''}</summary><div class="s-exsec__body">${body}</div></details>`;
  }
  function exRow(o) {
    var inner = h`<span class="s-exrow__icon ${o.extClass || ''}" aria-hidden="true">${icon(o.icon || 'file', { size: 16 })}</span><span class="s-exrow__text"><span class="s-exrow__title" title="${o.title}">${o.title}</span>${o.meta ? h`<span class="s-exrow__meta">${o.meta}</span>` : ''}</span>${o.end || ''}`;
    var cls = 's-exrow' + (o.muted ? ' is-muted' : '') + (o.ai ? ' is-ai' : '');
    if (o.action) {
      var dAttrs = o.data ? Object.keys(o.data).map(function(k) { return 'data-' + k + '="' + U.esc(o.data[k]) + '"'; }).join(' ') : '';
      return h`<li><button type="button" class="${cls} s-exrow--btn" data-action="${o.action}" ${raw(dAttrs)} title="${o.tip || o.title}">${inner}</button></li>`;
    }
    return o.href ? h`<li><a class="${cls}" href="${o.href}" title="${o.tip || o.title}">${inner}</a></li>` : h`<li><span class="${cls}" title="${o.tip || o.title}">${inner}</span></li>`;
  }
  function renderExplorer(ctx) {
    var sys = ctx.sys;
    if (!sys || !S.explorer || !projectTool(ctx,'files')) return '';
    var R = ui();
    var c = sys.context || {};
    var mk = sys.market;
    /* Your inputs */
    var sources = arr(c.sources);
    var docRows = sources.map(function (s) {
      var st = s.status || 'read';
      var ext = ((s.name || '').split('.').pop() || 'file').toLowerCase();
      var extClass = 's-exicon--' + ext;
      var meta = st === 'unreadable' ? "Couldn't read" : st === 'reading' || st === 'queued' ? 'Reading…' :
        (Number.isFinite(s.factsFound) ? U.plural(s.factsFound, 'fact') + ' extracted · ' : '') + ext.toUpperCase();
      var previewBtn = h`<span class="s-exbtn" title="Preview uploaded document">${icon('eye', { size: 13 })}<span>Preview</span></span>`;
      return exRow({
        icon: R.fileIcon ? R.fileIcon(s.name) : 'file',
        extClass: extClass,
        title: s.name || 'Document',
        meta: meta,
        action: 'shell-preview-source',
        data: { id: s.id, name: s.name, 'doc-id': s.docId || s.id },
        end: st === 'reading' ? raw('<span class="c-spinner c-spinner--ai" aria-hidden="true"></span>') : previewBtn
      });
    });
    var qs = arr(c.questions);
    var answered = qs.filter(function (q) { return q.status === 'answered'; }).length;
    var setup = [];
    if (arr(sys.leadSources).length) setup.push(exRow({ icon: 'database', title: 'Data sources', meta: arr(sys.leadSources).map(function (s) { return s.label; }).join(' · ') }));
    if (arr(sys.channels).length) setup.push(exRow({ icon: 'mail', title: 'Channels', meta: arr(sys.channels).map(function (ch) { return ch.label + (ch.tier === 'future' ? ' (future)' : ''); }).join(' · ') }));
    if (sys.handoff && sys.handoff.destination) setup.push(exRow({ icon: 'hand-off', title: 'Where ready leads go', meta: sys.handoff.destination }));
    var inputsBody = h`
      <p class="s-exsec__label">Documents you added</p>
      ${docRows.length ? h`<ul class="s-exlist">${docRows}</ul>` : h`<p class="s-exempty">No documents yet. ${raw('<a href="' + U.esc(href('context', { sys: sys.id, view: 'analysis' })) + '">Add your starting documents</a>')}</p>`}
      ${qs.length ? h`<p class="s-exsec__label">Your answers</p><ul class="s-exlist">${exRow({ icon: 'message', title: answered + ' of ' + qs.length + ' questions answered', href: href('context', { sys: sys.id, view: 'questions' }) })}</ul>` : ''}
      ${setup.length ? h`<p class="s-exsec__label">Lead management setup</p><ul class="s-exlist">${setup}</ul>` : ''}`;
    /* Created by AIAE */
    var arts = arr(sys.artifacts).filter(function (a) {
      if (a.kind === 'improvement-report') return true;
      var plan = ARTIFACT_PLAN.find(function (p) { return p.kind === a.kind; });
      var stage = AIAE.stage(a.stage || (plan && plan.stage));
      return stage ? AIAE.tour.allows(stage.page, {}, ctx) : AIAE.tour.audience(ctx) === 'full';
    }).sort(function (a, b) { return (a.createdAt || 0) - (b.createdAt || 0); });
    var have = {};
    arts.forEach(function (a) { have[a.kind] = true; have[a.id] = true; });
    var artRows = arts.map(function (a) {
      var plan = ARTIFACT_PLAN.filter(function (p) { return p.kind === a.kind; })[0] || {};
      var st = ART_STATUS[a.status] || a.status || 'ai-draft';
      var meta = 'Version ' + (a.version || 1) + ' · ' + (R.STATUS[st] ? R.STATUS[st][0] : st.replace(/-/g, ' '));
      var previewBtn = h`<span class="s-exbtn s-exbtn--ai" title="Preview AI generated document">${icon('sparkles', { size: 12 })}<span>Preview</span></span>`;
      return exRow({
        icon: plan.icon || 'sparkles',
        title: a.title,
        meta: meta,
        ai: true,
        action: 'shell-preview-artifact',
        data: { id: a.id, kind: a.kind, title: a.title, stage: a.stage || plan.stage || 'context' },
        end: previewBtn
      });
    });
    /* Upcoming = planned documents of stages that are not finished yet (finished stages list what they really created). */
    var upcoming = ARTIFACT_PLAN.filter(function (p) {
      var stage = AIAE.stage(p.stage);
      if (stage && !AIAE.tour.allows(stage.page, {}, ctx)) return false;
      if (have[p.kind]) return false;
      var si = safeStage(sys, p.stage);
      return !si || si.status !== 'done';
    });
    var upRows = upcoming.map(function (p, i) {
      return exRow({ icon: p.icon, title: (i === 0 ? 'Next: ' : '') + p.title, meta: 'Created in ' + stageLabel(p.stage, sys), muted: true, tip: p.title + ' appears here when AIAE creates it' });
    });
    var createdBody = h`${artRows.length ? h`<ul class="s-exlist">${artRows}</ul>` : h`<p class="s-exempty">Nothing yet. AIAE adds each document here as it creates it.</p>`}${upRows.length ? h`<p class="s-exsec__label">Coming next</p><ul class="s-exlist">${upRows}</ul>` : ''}`;
    /* Decisions */
    var decisions = arr(sys.audit).filter(function (a) { return a.gate && /approv|request|clear|started version|sign/i.test(a.action || ''); }).slice(-8).reverse();
    var decRows = decisions.map(function (a) {
      var who = a.actor && a.actor.id ? personName(a.actor.id) : 'AIAE';
      var g = AIAE.GATES[a.gate];
      var act = String(a.action || '');
      return exRow({ icon: /approv|sign/.test(act) && !/request/.test(act) ? 'user-check' : 'history', title: (g ? g.label : a.gate) + ' · ' + act.charAt(0).toUpperCase() + act.slice(1), meta: who + ' · ' + U.fmtDate(a.at, mk) + ' · Version ' + (a.version || 1), tip: a.detail || act });
    });
    var decBody = decRows.length ? h`<ul class="s-exlist">${decRows}</ul>` : h`<p class="s-exempty">No decisions recorded yet.</p>`;
    /* Code (only after the first build) */
    var runs = sys.build && arr(sys.build.runs);
    var codeSec = '';
    if (runs && runs.length && AIAE.tour.allowsArtifact('code', ctx)) {
      var files = arr(sys.build.files);
      var codeRows = files.slice(0, 12).map(function (f) {
        var name = typeof f === 'string' ? f : (f.path || f.name || 'file');
        return exRow({ icon: 'file-code', title: name.split('/').pop(), meta: name, href: href('build', { sys: sys.id, view: 'changes', tab: 'code', file: name }) });
      });
      if (!codeRows.length) codeRows = [exRow({ icon: 'code', title: 'Review what changed', meta: U.plural((sys.metrics && sys.metrics.filesChanged) || 0, 'file') + ' changed', href: href('build', { sys: sys.id, view: 'changes' }) })];
      codeSec = explorerSection('code', 'Code', files.length || null, h`<ul class="s-exlist">${codeRows}</ul>`, false);
    }
    return h`<div class="s-explorer__head">
        <div><h2 class="s-explorer__title">Files</h2><p class="s-explorer__sub">${sys.shortName || sys.name}</p></div>
        <button type="button" class="s-iconbtn" data-action="shell-close-explorer" aria-label="Close files" title="Close (Esc)">${icon('x', { size: 18 })}</button>
      </div>
      <div class="s-explorer__body" data-preserve-scroll="explorer">
        ${explorerSection('inputs', 'Your inputs', sources.length, inputsBody, true)}
        ${explorerSection('created', 'Created by AIAE', upcoming.length ? arts.length + ' of ' + (arts.length + upcoming.length) : arts.length, createdBody, true)}
        ${explorerSection('decisions', 'Decisions', decisions.length, decBody, false)}
        ${codeSec}
      </div>`;
  }

  /* ------------------------------------------------------------------ Ask AIAE drawer */
  /* A page can own the conversation for its stage by registering AIAE.askProviders[stage] =
   * { messages(ctx) -> {list, typing}, chipAction, toolbar(ctx) -> html, placeholder(ctx), send(ctx, text) -> true when handled }.
   * The Change page uses it so the scope questions are answered in this drawer instead of inside the page. */
  function askProvider(stage) { var p = (AIAE.askProviders || {})[stage]; return p || null; }
  function askMessages(ctx, stage) {
    var prov = askProvider(stage), pm = prov && prov.messages(ctx);
    if (pm) return pm.list;
    var messages=AIAE.chat ? AIAE.chat.stageMessages(ctx, stage) : [];
    var opts=S.askOpts;
    if(AIAE.preview)messages=(opts&&opts.previewMessages||messages).concat((S.askPreviewMessages||{})[askKey(ctx,stage)]||[]);
    if(opts&&opts.taskDetails){
      var doc=opts.document;
      return messages.filter(function(m){return m.document&&m.document.targetId===doc.targetId&&m.document.version===doc.version;});
    }
    return messages;
  }
  function askKey(ctx, stage) { return ((ctx.sys && ctx.sys.id) || 'system') + '|' + (stage || 'system'); }
  function askDraftKey(ctx, stage) {
    var doc = S.askOpts && S.askOpts.document;
    return askKey(ctx, stage) + (doc ? '|request|' + doc.href + '|' + doc.title + '|' + doc.version : '');
  }
  function askAttachments(ctx, stage) { return S.askAttachments[askDraftKey(ctx, stage)] || []; }
  function askDraft(ctx, stage) { return S.askDrafts[askDraftKey(ctx, stage)] || ''; }
  function requirementAmbiguity(ctx, stage) {
    if (stage !== 'requirements' || !ctx.sys || !ctx.sys.requirements || !ctx.sys.requirements.activeAmbiguity) return null;
    var qid = ctx.sys.requirements.activeAmbiguity;
    var record = arr(ctx.sys.requirements.questions).filter(function (q) { return q.id === qid && q.status === 'open'; })[0];
    var definition = arr(AIAE.content(ctx.sys, 'requirements').questions).filter(function (q) { return q.id === qid; })[0];
    return record && definition ? { record: record, definition: definition } : null;
  }
  function conversationItem(ctx, stage) {
    var href=location.pathname.split('/').pop()+location.search+location.hash;
    if(!S.ask||S.dismissedAskItem===href||S.askOpts&&S.askOpts.mode==='request-changes')return null;
    var dataset=ctx.pageKey==='synthetic-data';
    var title=dataset?stageLabel('synthetic',ctx.sys):AIAE.routeTitle(ctx.pageKey,ctx.view,ctx.sys);
    var version=dataset&&ctx.sys.syntheticData&&ctx.sys.syntheticData.currentId;
    return {title:title,stage:stage,version:version||null,href:href};
  }
  function askHistoryControls() {
    return h`<button type="button" class="s-iconbtn" data-action="history-new-conversation" aria-label="New conversation" title="New conversation">${icon('plus', { size: 18 })}</button>
      <button type="button" class="s-iconbtn" data-action="conversation-history" aria-label="Search conversation history" title="Search conversation history">${icon('history', { size: 18 })}</button>`;
  }
  function renderTaskAsk(ctx, opts, conversation) {
    return h`<div class="s-task-review${conversation ? ' s-task-review--split' : ''}" id="s-ask">
      <section class="s-ask s-task-review__details" aria-labelledby="ask-task-heading">
        <div class="s-ask__head">
          <div class="s-ask__headtext"><h2 class="s-ask__title" id="ask-task-heading" tabindex="-1">${opts.detailsTitle || 'Task details'}</h2><p class="s-ask__sub">${AIAE.chat.documentMeta(ctx,opts.document)}</p></div>
          <button type="button" class="s-iconbtn" data-action="shell-close-ask" aria-label="Close details">${icon('x',{size:18})}</button>
        </div>
        <div class="s-ask__body" data-preserve-scroll="task-${opts.document.targetId}">${opts.taskDetails}</div>
        ${conversation || opts.detailsReadOnly ? '' : h`<div class="s-ask__foot">${opts.detailsSecondaryAction ? h`<div class="s-task-review__secondary-action">${opts.detailsSecondaryAction}</div>` : ''}${ui().button({label:'Request changes',icon:'chat',variant:'secondary',action:'shell-task-conversation'})}</div>`}
      </section>
      ${conversation || ''}
    </div>`;
  }
  function renderAsk(ctx) {
    var sys = ctx.sys;
    if (!sys || !S.ask) return '';
    var chat = AIAE.chat || {};
    var stage = askStage(ctx);
    var reg = (AIAE.registry.assistant || {})[stage] || {};
    var taskDetails=S.askOpts&&S.askOpts.taskDetails;
    if(taskDetails&&!S.taskConversation)return renderTaskAsk(ctx,S.askOpts);
    var msgs = askMessages(ctx, stage);
    var prov = askProvider(stage), provMsgs = prov && prov.messages(ctx);
    var ambiguity = S.askOpts && S.askOpts.mode === 'request-changes' ? null : requirementAmbiguity(ctx, stage);
    if (ambiguity) msgs = msgs.concat([{
      id: 'active-' + ambiguity.record.id,
      role: 'assistant', at: U.now(), text: ambiguity.definition.text,
      chips: arr(ambiguity.definition.options).map(function (option) { return { label: option.label, value: option.label }; })
    }]);
    var about = S.askOpts && S.askOpts.topic ? S.askOpts.topic : (stage === 'system' ? 'System home' : stage === 'change' ? 'Change' : stageLabel(stage, sys));
    var title = (S.askOpts && S.askOpts.title) || (S.askOpts && S.askOpts.mode === 'request-changes' ? 'Request changes' : 'Conversation');
    var greeting = (S.askOpts && S.askOpts.initialMessage) || (chat.greeting ? chat.greeting(ctx, stage) : 'Ask me about this stage.');
    var chips = S.askOpts && Array.isArray(S.askOpts.chips) ? S.askOpts.chips : arr(reg.chips).slice(0, 4);
    var placeholder = (S.askOpts && S.askOpts.placeholder) || (prov && prov.placeholder && prov.placeholder(ctx)) || ('What needs review in ' + about.toLowerCase() + '?');
    var thread = '';
    var greetMsg = { id: 's-greet', role: 'assistant', text: greeting, chips: chips };
    var banner = '';
    var isReqChangeMode = S.askOpts && S.askOpts.mode === 'request-changes';
    if (isReqChangeMode && msgs.length && !taskDetails) {
      banner = h`<div class="s-ask__greet c-impact" data-tone="ai">
        <span class="c-impact__title">${icon('sparkles')}<span>${title} · ${about}</span></span>
        <p class="c-impact__body">${greeting}</p>
        ${chips && chips.length ? chat.quickReplies(chips, 'shell-ask-chip', { stageKey: stage }) : ''}
      </div>`;
    }
    if (!msgs.length && chat.message) {
      thread = h`<div class="c-chat" aria-label="Conversation with AIAE">${chat.message(ctx, greetMsg, { showChips: true, chipAction: 'shell-ask-chip', stageKey: stage })}</div>`;
    } else if (msgs.length && chat.thread) {
      thread = h`${banner}${chat.thread(ctx, { stageKey: stage, messages: msgs, chipAction: provMsgs && prov.chipAction || 'shell-ask-chip', typing: !!(provMsgs && provMsgs.typing), tour: provMsgs && prov.tour || null })}`;
    }
    var item=conversationItem(ctx,stage);
    var composer = h`
        ${isReqChangeMode && S.askOpts.document ? h`<a class="s-ask__document" href="${S.askOpts.document.href}">${icon('file-text',{size:18})}<span><small>Requesting changes to</small><strong>${S.askOpts.document.title}</strong><small>${chat.documentMeta(ctx,S.askOpts.document)} · View item</small></span>${icon('arrow-up-right',{size:16})}</a>` : ''}
        ${item?h`<div class="s-ask__document">${icon('file-text',{size:18})}<span><small>Discussing</small><strong>${item.title}</strong><small>${chat.documentMeta(ctx,item)||sys.name}</small></span><button type="button" class="s-iconbtn" data-action="shell-remove-ask-item" aria-label="Remove item from conversation" title="Remove item from conversation">${icon('x',{size:16})}</button></div>`:''}
        ${!isReqChangeMode && prov && prov.toolbar ? prov.toolbar(ctx) : ''}
        ${chat.composer ? chat.composer({ id: 's-ask-input', action: 'shell-ask-send', stageKey: stage, placeholder: placeholder, hint: false, label: isReqChangeMode ? 'Changes requested for ' + about : 'Message AIAE', value: askDraft(ctx, stage), attach: 'shell-chat-attach', fileInput: true, multiple: true, attachments: askAttachments(ctx, stage), removeAttachment: 'shell-chat-remove-file', allowEmpty: true }) : ''}
        <p class="s-ask__note">${icon(isReqChangeMode ? 'link' : 'info', { size: 12 })}<span>${isReqChangeMode ? (AIAE.preview ? 'Try a sample change request. Saved project work is unchanged.' : 'Your message will be saved as a change request for this item.') : "AIAE answers from this system's documents and decisions. It never approves anything."}</span></p>
    `;
    var conversation = h`<section class="s-ask${taskDetails ? ' s-task-review__conversation' : ''}" id="${taskDetails ? 'ask-task-conversation' : 's-ask'}" aria-labelledby="ask-conversation-heading"${raw(isReqChangeMode ? ' data-tour="request-sheet"' : '')}>
      <div class="s-ask__head">
        ${ui().avatar ? ui().avatar('ai', { size: 28 }) : ''}
        <div class="s-ask__headtext"><h2 class="s-ask__title" id="ask-conversation-heading">${taskDetails ? 'Conversation' : title}</h2>${isReqChangeMode && !taskDetails ? h`<p class="s-ask__sub">${stageLabel(stage,sys)}</p>` : ''}</div>
        ${askHistoryControls()}
        <button type="button" class="s-iconbtn" data-action="${taskDetails ? 'shell-task-details' : 'shell-close-ask'}" aria-label="Close conversation" title="Close conversation">${icon('x', { size: 18 })}</button>
      </div>
      <div class="s-ask__body s-ask__conversation-body" data-preserve-scroll="${taskDetails ? 'task-conversation-'+S.askOpts.document.targetId : 'ask'}">${thread}</div>
      <div class="s-ask__foot">${composer}</div>
    </section>`;
    return taskDetails ? renderTaskAsk(ctx,S.askOpts,conversation) : conversation;
  }
  function askSend(ctx, stage, text, attachments) {
    var t = String(text || '').trim();
    attachments = arr(attachments).map(function (file) { return Object.assign({}, file); });
    if ((!t && !attachments.length) || !ctx.sys || !AIAE.chat) return;
    var sysId = ctx.sys.id, key = stage || 'system';
    if (!t) t = 'Shared ' + attachments.map(function (file) { return file.name; }).join(', ');

    if(S.askOpts&&S.askOpts.mode==='request-changes'){
      var requestOpts=S.askOpts,documentRef=U.clone(requestOpts.document||{title:requestOpts.topic,href:location.pathname+location.search}),actor=ctx.user&&ctx.user.id;
      if(!actor)return;
      var at=U.now(),message={id:U.uid('m'),role:'user',by:actor,at:at,text:t,attachments:attachments,kind:'change-request',document:documentRef,links:[{label:documentRef.title+' · '+AIAE.chat.documentMeta(ctx,documentRef),href:documentRef.href}]};
      var reply={id:U.uid('m'),role:'assistant',at:at,document:documentRef,text:'Your change request is recorded for '+documentRef.title+'. Review the revised version before approving.',links:message.links};
      if(AIAE.preview){S.askPreviewMessages=S.askPreviewMessages||{};var previewKey=askKey(ctx,key);S.askPreviewMessages[previewKey]=(S.askPreviewMessages[previewKey]||[]).concat([message,reply]);}
      else ctx.store.commit('Request document changes',function(state){
        var sys=state.systems[sysId];if(!sys)return;
        sys.threads=sys.threads||{};var thread=sys.threads[key]=sys.threads[key]||[];thread.push(message);
        if(requestOpts.onRequest)requestOpts.onRequest(sys,t,documentRef);
        else if(L()&&sys.gates&&sys.gates[requestOpts.gate])L().requestChanges(sys,requestOpts.gate,[{target:requestOpts.topic,problem:t,document:documentRef}],{by:actor});
        thread.push(reply);
      });
      S.askDrafts[askDraftKey(ctx,key)]='';S.askAttachments[askDraftKey(ctx,key)]=[];
      if(requestOpts.onRecorded)requestOpts.onRecorded();
      rerenderNow();requestAnimationFrame(function(){var body=document.querySelector('.s-ask__conversation-body');if(body)body.scrollTop=body.scrollHeight;});return;
    }

    var prov = askProvider(stage || 'system');
    if (prov && prov.send && !attachments.length && prov.send(ctx, t)) {
      S.askDrafts[askDraftKey(ctx, stage || 'system')] = '';
      return;
    }

    if (/re-code now/i.test(t) || /recode now/i.test(t)) {
      if (ctx.jobs && typeof ctx.jobs.start === 'function') {
        ctx.jobs.start(sysId, 'build.run');
      }
    }

    var reply = null;
    if (/approve fix/i.test(t) || /approve and re-test/i.test(t) || /approve the fix/i.test(t)) {
      var curFix = (ctx.sys && ctx.sys.test && ctx.sys.test.issue && ctx.sys.test.issue.fixVersion) || 1;
      if (ctx.sys && ctx.sys.test && ctx.sys.test.issue) {
        var issObj = ctx.sys.test.issue;
        issObj.status = 'fixing';
        issObj.approvedAt = U.now();
        if (AIAE.model && AIAE.model.audit) {
          AIAE.model.audit(ctx.sys, issObj.approvedAt, { type: 'human', id: (ctx.user && ctx.user.id) || 'user', role: 'businessOwner' }, 'approved fix', null, issObj.id + ': fix approved; re-test started.');
        }
      }
      if (ctx.jobs && typeof ctx.jobs.start === 'function') {
        ctx.jobs.start(sysId, 'test.fix');
      }
      reply = {
        id: U.uid('m'),
        at: U.now(),
        role: 'assistant',
        chips: ['View test results', 'Check sandbox execution log'],
        links: [{ label: 'View test results', href: (ctx.nav && typeof ctx.nav.href === 'function' ? ctx.nav.href('test', { sys: sysId, view: 'results' }) : 'test.html?sys=' + sysId + '&view=results') }],
        text: 'Fix Option ' + curFix + ' approved. AIAE is now applying the patch and re-running all test scenarios in the sandbox.'
      };
      if (ui().toast) {
        ui().toast({ tone: 'ai', title: 'Fix approved', text: 'Re-running sandbox test suite…' });
      }
    } else if (/review revised diff/i.test(t) || /view diff/i.test(t)) {
      var curFixVer = (ctx.sys && ctx.sys.test && ctx.sys.test.issue && ctx.sys.test.issue.fixVersion) || 1;
      var cObj = AIAE.content ? AIAE.content(ctx.sys, 'test') : null;
      var file = (cObj && cObj.issue && cObj.issue.file) || (ctx.sys.market === 'india' ? 'src/consent/consent_check.py' : 'src/consent/opt_in_gate.py');
      var diffSnippet = ctx.sys.market === 'india'
        ? '+ CONSENTED = {True, 1, "1", "yes", "Y"}\n \n def has_consent(lead, channel):\n-    return lead.consent_active is True\n+    if lead.opted_out or lead.do_not_contact:\n+        return False\n+    return lead.consent_active in CONSENTED'
        : '+ OPTED_IN_VALUES = {1, "1", "Y"}\n \n def is_opted_in(lead):\n-    return lead.opt_in == 1\n+    if lead.opt_in_withdrawn:\n+        return False\n+    return lead.opt_in in OPTED_IN_VALUES';
      reply = {
        id: U.uid('m'),
        at: U.now(),
        role: 'assistant',
        chips: ['Approve fix and re-test', 'Ask for another fix'],
        links: [{ label: 'Review on test results page', href: (ctx.nav && typeof ctx.nav.href === 'function' ? ctx.nav.href('test', { sys: sysId, view: 'results' }) + '#test-issue-review' : 'test.html?sys=' + sysId + '&view=results#test-issue-review') }],
        text: '### Proposed code change · Fix Option ' + curFixVer + '\n\nFile: `' + file + '`\n\n```python\n' + diffSnippet + '\n```\n\n• **Safety checks**: All safety rules and opt-out guards stay intact.\n• You can approve this fix to start the re-test.'
      };
    }

    var ambiguity = !attachments.length ? requirementAmbiguity(ctx, key) : null;
    var ambiguityOption = ambiguity ? arr(ambiguity.definition.options).filter(function (option) { return option.label === t || option.value === t; })[0] || null : null;

    var isReqChange = (S.askOpts && S.askOpts.mode === 'request-changes') ||
      /^(change|update|fix|modify|adjust|add|remove|replace|set|recode|revise|request change|ask for|reject|accept|strict|only)/i.test(t);

    if (!reply && ambiguity) {
      reply = {
        id: U.uid('m'), at: U.now(), role: 'assistant', chips: [], links: [],
        text: 'Recorded for ' + ambiguity.definition.affects + ': ' + (ambiguityOption ? ambiguityOption.label : t) + '. The requirement and approval checks are updated.'
      };
    } else if (!reply && attachments.length) {
      reply = {
        id: U.uid('m'), at: U.now(), role: 'assistant', chips: [], links: [],
        text: stage === 'context'
          ? 'Added ' + U.plural(attachments.length, 'document') + ' to Files. It will be included the next time Understanding analyses the inputs.'
          : 'Added ' + U.plural(attachments.length, 'document') + ' to Files and linked ' + (attachments.length === 1 ? 'it' : 'them') + ' to this ' + stageLabel(stage, ctx.sys).toLowerCase() + ' conversation. This does not change approved work by itself.'
      };
    }

    if (!reply && isReqChange && key === 'prototype') {
      reply = AIAE.chat.reply(ctx, key, 'Review the shared template');
    }
    if (!reply && isReqChange) {
      var topic = (S.askOpts && S.askOpts.topic) || stageLabel(key, ctx.sys);
      var followChips = [];
      if (key === 'build' || key === 'code') {
        followChips = ['Re-code now with this feedback', 'Review changed files', 'Run sandbox test suite'];
      } else if (key === 'design') {
        followChips = ['View updated architecture', 'Check AI safety guardrails', 'Request another change'];
      } else if (key === 'data') {
        followChips = ['Check field mappings', 'View canonical model', 'Request another change'];
      } else if (key === 'requirements') {
        followChips = ['View updated requirements', 'Check compliance impact', 'Request another change'];
      } else if (key === 'test') {
        followChips = ['Approve fix and re-test', 'Review revised diff', 'Ask for another fix'];
      } else {
        followChips = ['Review updated draft', 'Request another change'];
      }

      if (key === 'test') {
        var fixVer = 1;
        var cObj = AIAE.content ? AIAE.content(ctx.sys, 'test') : null;
        var file = (cObj && cObj.issue && cObj.issue.file) || (ctx.sys.market === 'india' ? 'src/consent/consent_check.py' : 'src/consent/opt_in_gate.py');
        if (ctx.sys && ctx.sys.test && ctx.sys.test.issue) {
          var issRec = ctx.sys.test.issue;
          issRec.requests = issRec.requests || [];
          issRec.requests.push({ text: t, at: U.now(), by: (ctx.user && ctx.user.id) || 'user' });
          issRec.fixVersion = (issRec.fixVersion || 1) + 1;
          fixVer = issRec.fixVersion;
          issRec.proposedAt = U.now();
          issRec.fixDescription = 'Option ' + fixVer + ': Updated ' + file + ' to enforce: "' + t + '". All safety checks preserved.';
          if (/reject lowercase/i.test(t) || /only accept y and 1/i.test(t)) {
            issRec.diff = ctx.sys.market === 'india'
              ? [['+', 'CONSENTED = {True, 1, "1", "yes", "Y"}  # reject lowercase y'], ['+', ''], [' ', 'def has_consent(lead, channel):'], ['-', '    return lead.consent_active is True'], ['+', '    if lead.opted_out or lead.do_not_contact:'], ['+', '        return False'], ['+', '    return lead.consent_active in CONSENTED']]
              : [['+', 'OPTED_IN_VALUES = {1, "1", "Y"}  # reject lowercase y'], ['+', ''], [' ', 'def is_opted_in(lead):'], ['-', '    return lead.opt_in == 1'], ['+', '    if lead.opt_in_withdrawn:'], ['+', '        return False'], ['+', '    return lead.opt_in in OPTED_IN_VALUES']];
          } else if (/strict/i.test(t) || /boolean/i.test(t)) {
            issRec.diff = ctx.sys.market === 'india'
              ? [['+', 'CONSENTED = {True, 1, "1"}  # strict boolean and numeric 1'], ['+', ''], [' ', 'def has_consent(lead, channel):'], ['-', '    return lead.consent_active is True'], ['+', '    if lead.opted_out or lead.do_not_contact:'], ['+', '        return False'], ['+', '    return lead.consent_active in CONSENTED']]
              : [['+', 'OPTED_IN_VALUES = {1, "1"}  # strict numeric 1 and string 1'], ['+', ''], [' ', 'def is_opted_in(lead):'], ['-', '    return lead.opt_in == 1'], ['+', '    if lead.opt_in_withdrawn:'], ['+', '        return False'], ['+', '    return lead.opt_in in OPTED_IN_VALUES']];
          }
          if (AIAE.model && AIAE.model.audit) {
            AIAE.model.audit(ctx.sys, U.now(), { type: 'human', id: (ctx.user && ctx.user.id) || 'user' }, 'asked for a different fix', null, issRec.id + ': ' + t);
          }
        }
        reply = {
          id: U.uid('m'),
          at: U.now(),
          role: 'assistant',
          chips: followChips,
          links: [],
          text: 'Prepared **Fix Option ' + fixVer + '** for **' + topic + '** based on your feedback:\n\n' +
                '“' + t + '”\n\n' +
                '• **Logic revision**: Updated validation in `' + file + '` to reflect: *' + t + '*.\n' +
                '• **Safety rules**: All compliance checks remain active (no outreach without consent, quiet hours respected, follow-up limits enforced).\n' +
                '• **Next step**: Approve Fix Option ' + fixVer + ' to apply the patch and re-test all scenarios in the sandbox.'
        };
        if (ui().toast) {
          ui().toast({ tone: 'ai', title: 'AIAE revised the fix', text: 'Check fix option ' + fixVer + ', then approve it.' });
        }
      } else {
        reply = {
          id: U.uid('m'),
          at: U.now(),
          role: 'assistant',
          chips: followChips,
          links: [],
          text: 'Recorded your change request for **' + topic + '**:\n\n' +
                '“' + t + '”\n\n' +
                '• **Status**: Revision registered in audit record\n' +
                '• **Next step**: AIAE is preparing an updated version incorporating this change.\n\n' +
                'You can review the updated changes side-by-side once ready.'
        };

        var gateKey = (S.askOpts && S.askOpts.gate) || (AIAE.stage(key) && AIAE.stage(key).gate);
        if (gateKey && ctx.sys && ctx.sys.gates && ctx.sys.gates[gateKey]) {
          var lc = L();
          if (lc && typeof lc.requestChanges === 'function') {
            try {
              lc.requestChanges(ctx.sys, gateKey, [{ target: topic, problem: t, outcome: 'Applied in revised version' }]);
              if (AIAE.bus) AIAE.bus.emit('gate:changes-requested', { sysId: sysId, gate: gateKey, items: [{ target: topic, problem: t }] });
            } catch (e) {
              console.error('AIAE: requestChanges failed', e);
            }
          }
        }
        if (ui().toast) {
          ui().toast({ tone: 'ai', title: 'Change request recorded', text: 'AIAE is preparing a revised draft.' });
        }
      }
    }

    if (!reply) {
      reply = AIAE.chat.reply(ctx, stage, t);
    }
    var sesStage = AIAE.stage(stage) ? stage : null;
    function bump(sys, n) {
      var lc = L();
      if (!lc || !lc.startSession) return;
      var ses = lc.startSession(sys, { id: 'ses-ask-' + (stage || 'system'), title: 'Ask AIAE: ' + clip(t, 52), stage: sesStage, view: ctx.view || null });
      lc.updateSession(sys, ses.id, { messageCount: n });
    }
    S.askAttachments[askDraftKey(ctx, key)] = [];
    S.askDrafts[askDraftKey(ctx, key)] = '';
    var item=conversationItem(ctx,stage);
    ctx.store.commit(attachments.length ? 'Share conversation documents' : 'Ask AIAE', function (st) {
      var sys = st.systems[sysId];
      if (!sys) return;
      sys.context = sys.context || {};
      sys.context.sources = sys.context.sources || [];
      attachments.forEach(function (file) {
        var exists = sys.context.sources.some(function (source) { return source.name === file.name && Number(source.bytes || 0) === Number(file.bytes || 0); });
        if (!exists) sys.context.sources.push({
          id: 'src-conversation-' + U.uid('file'), docId: null, name: file.name,
          kind: stageLabel(key, sys) + ' conversation', bytes: file.bytes,
          status: key === 'context' ? 'queued' : 'read', factsFound: 0,
          addedIn: 'conversation', stage: key, uploadedAt: U.now()
        });
      });
      sys.threads = sys.threads || {};
      var list = sys.threads[key] = sys.threads[key] || [];
      if (ambiguity && AIAE.requirementsModel) {
        AIAE.requirementsModel.answer(sys, AIAE.content(sys, 'requirements'), ambiguity.record.id, ambiguityOption && ambiguityOption.value, ambiguityOption ? null : t);
        sys.requirements.activeAmbiguity = null;
        list = sys.threads[key] || list;
      } else {
        var message={ id: U.uid('m'), at: U.now(), role: 'user', text: t, attachments: attachments };
        if(item){message.kind='conversation-item';message.document=item;}
        list.push(message);
      }
      bump(sys, list.length);
    });
    S.askTyping = true;
    setTimeout(function () {
      S.askTyping = false;
      reply.at = U.now();
      AIAE.store.commit('AIAE reply', function (st) {
        var sys = st.systems[sysId];
        if (!sys) return;
        sys.threads = sys.threads || {};
        var list = sys.threads[key] = sys.threads[key] || [];
        list.push(reply);
        bump(sys, list.length);
      });
      announce('AIAE replied');
    }, 550);
  }

  /* ------------------------------------------------------------------ render */
  function renderBare(ctx, app) {
    ensureFrame(app, 'bare');
    var replaced = setRegion('view', renderViewBody(ctx), false);
    mountView(ctx, replaced);
    AIAE.a11y.prepareScrollRegions(document);
  }
  function labelMain(ctx) {
    var main = document.getElementById('main');
    var fallback = main.querySelector('[data-shell-heading]');
    var systemHeading = document.getElementById('s-system-title');
    if (systemHeading) {
      if (fallback) fallback.remove();
      main.setAttribute('aria-labelledby', systemHeading.id);
      return;
    }
    var heading = Array.from(main.querySelectorAll('h1:not([data-shell-heading])')).find(function (el) {
      return !el.closest('[hidden], [aria-hidden="true"], dialog:not([open])');
    });
    if (heading) {
      if (fallback) fallback.remove();
    } else {
      heading = fallback || document.createElement('h1');
      heading.className = 'sr-only';
      heading.setAttribute('data-shell-heading', '');
      heading.textContent = pageTitle(ctx);
      if (!fallback) main.prepend(heading);
    }
    if (!heading.id) heading.id = main.querySelector('#s-page-title') ? 's-main-heading' : 's-page-title';
    main.setAttribute('aria-labelledby', heading.id);
  }
  shell.render = function (ctx) {
    ctx = ctx || AIAE.ctx();
    var app = document.getElementById('app');
    if (!app) return;
    S.lastCtx = ctx;
    if (isBare(ctx)) {
      renderBare(ctx, app);
    } else {
      ensureFrame(app, 'full');
      var versions = stageLock(ctx) ? null : AIAE.stageVersions?.state(ctx);
      var historical = AIAE.stageVersions?.historical(versions);
      var picker = AIAE.stageVersions?.picker(versions) || '';
      if (!isSystemMode(ctx)) { S.explorer = false; S.ask = false; }
      setRegion('appbar', renderAppbar(ctx), false);
      setRegion('sidebar', renderSidebar(ctx), false);
      setRegion('sbcollapse', sidebarCollapseControl(), false);
      setRegion('sysheader', renderSysHeader(ctx));
      setRegion('tabs', renderTabs(ctx, false));
      setRegion('localtabs', renderTabs(ctx, true));
      setRegion('pagehead', historical ? '' : renderPageHead(ctx, !!picker), false);
      setRegion('subhead', renderSubHead(ctx, picker, historical));
      setRegion('explorer', renderExplorer(ctx));
      setRegion('drawer', renderAsk(ctx));
      var viewKey = ctx.pageKey + '|' + (ctx.view || '');
      if (S.viewKey !== viewKey) { S.cache.view = null; S.viewKey = viewKey; }
      var replaced = setRegion('view', h`${historical ? AIAE.stageVersions.render(ctx,versions) : renderViewBody(ctx)}${AIAE.stageVersions?.decision(ctx, versions) || ''}`, false);
      if (!historical) mountView(ctx, replaced);
      applyFrameAttrs(ctx);
      afterRender(ctx);
    }
    if(AIAE.contextHelp)AIAE.contextHelp.enhance(app,ctx);
    if (AIAE.tour) AIAE.tour.filterNavigation(ctx);
    labelMain(ctx);
    document.title = AIAE.documentTitle(ctx.pageKey, ctx.view, ctx.sys);
    scheduleCoach(ctx);
  };
  function afterRender(ctx) {
    AIAE.a11y.prepareScrollRegions(document);
    if (S.ask && ctx.sys && !(S.askOpts && S.askOpts.taskDetails && !S.taskConversation)) {
      var pr = askProvider(askStage(ctx)), pm = pr && pr.messages(ctx);
      var n = askMessages(ctx, askStage(ctx)).length + (S.askTyping || (pm && pm.typing) ? 1 : 0);
      if (n !== S.askCount) {
        S.askCount = n;
        var body = document.querySelector('.s-ask__conversation-body');
        var openingSample = S.askOpts && S.askOpts.previewMessages && !(S.askPreviewMessages || {})[askKey(ctx, askStage(ctx))];
        if (body) body.scrollTop = openingSample || pr && pr.scrollTop && pr.scrollTop(ctx) ? 0 : body.scrollHeight;
      }
    }
  }
  shell.mount = function (ctx) {
    ctx = ctx || AIAE.ctx();
    installGlobal();
    var p = ctx.session.prefs || {};
    var w = width();
    S.sbCollapsed = !!p.sidebarCollapsed;
    S.explorer = !!(ctx.sys && p.explorerOpen && w >= 1280);
    S.ask = false;
    if (ctx.params.ask === '1' && ctx.sys) { S.ask = true; S.explorer = false; }
    if (ctx.params.files === '1' && ctx.sys) { S.explorer = true; S.ask = false; }
    if (S.ask && S.explorer) S.explorer = false;          /* one drawer at a time */
    S.mounted = true;
    shell.render(ctx);
  };

  /* ------------------------------------------------------------------ drawers API */
  function savePrefs() {
    var st = AIAE.store && AIAE.store.get();
    if (!st || !st.session) return;
    st.session.prefs = st.session.prefs || {};
    st.session.prefs.explorerOpen = S.explorer;
    st.session.prefs.askOpen = S.ask;
    st.session.prefs.sidebarCollapsed = S.sbCollapsed;
    persistSession();
  }
  function rerenderNow() { if (typeof AIAE.rerender === 'function') AIAE.rerender(); }
  function focusLater(sel) { setTimeout(function () { var el = document.querySelector(sel); if (el) { try { el.focus({ preventScroll: true }); } catch (e) { el.focus(); } } }, 30); }
  shell.openExplorer = function (on, restoreFocus) {
    if (on && !projectTool(AIAE.ctx(),'files')) return;
    var ctx = AIAE.ctx();
    if (!ctx.sys) return;
    S.explorer = on === undefined ? true : !!on;
    if (S.explorer && S.ask) shell.openAsk(false,{restoreFocus:false});
    savePrefs();
    rerenderNow();
    AIAE.bus.emit('shell:drawer', { name: 'explorer', open: S.explorer });
    if (S.explorer) focusLater('.s-explorer [data-action="shell-close-explorer"]');
    else if (restoreFocus !== false) focusLater('.s-sysheader [data-action="shell-toggle-explorer"]');
  };
  shell.toggleExplorer = function () { shell.openExplorer(!S.explorer); };
  shell.openAsk = function (on, opts) {
    var ctx = AIAE.ctx();
    if (!ctx.sys) return;
    S.ask = on === undefined ? true : !!on;
    var previousDetails=S.askOpts?.taskDetails && S.askOpts;
    S.taskConversation=!!opts?.openConversation;
    S.dismissedAskItem = null;
    if (S.ask) {
      S.explorer = false;
      S.askCount = -1;
      S.askOpts = opts || null;
      S.askStageOverride = opts && opts.stage || null;
      if (opts) {
        if (opts.draft !== undefined) {
          var targetStage = opts.stage || askStage(ctx) || 'system';
          S.askDrafts[askDraftKey(ctx, targetStage)] = opts.draft;
        }
      }
    } else {
      S.askOpts = null;
      S.askStageOverride = null;
    }
    if (!S.ask) previousDetails?.onDetailsClose?.(ctx);
    savePrefs();
    rerenderNow();
    AIAE.bus.emit('shell:drawer', { name: 'ask', open: S.ask, opts: S.askOpts });
    if (S.ask) focusLater(opts?.taskDetails && !S.taskConversation ? '#ask-task-heading' : '#s-ask-input');
    else if (opts && opts.restoreFocus === false) return;
    else if(previousDetails)focusLater(previousDetails.detailsOpener || '[data-action="plan-task-open"][data-task="'+CSS.escape(previousDetails.document.targetId)+'"]');
    else focusLater('.s-sysheader [data-action="shell-toggle-ask"]');
  };
  shell.toggleAsk = function () { shell.openAsk(!S.ask); };
  shell.isRequestChanges = function(){return !!(S.askOpts&&S.askOpts.mode==='request-changes');};
  shell.isAskOpen = function () { return S.ask; };
  shell.detailsTarget = function () { return S.ask && S.askOpts?.taskDetails ? S.askOpts.document.targetId : null; };
  shell.isExplorerOpen = function () { return S.explorer; };
  shell.closeDrawers = function () {
    if (!S.ask && !S.explorer) return;
    S.explorer = false;
    if (S.ask) { shell.openAsk(false,{restoreFocus:false}); return; }
    savePrefs();
    rerenderNow();
  };
  function setSidebarOverlay(on, restoreFocus) {
    S.sbOverlay = !!on;
    applyFrameAttrs(AIAE.ctx());
    if (on) S.regions.sidebar.querySelector('[data-action="shell-dismiss-navigation"]').focus();
    else if (restoreFocus) document.querySelector('[data-action="shell-toggle-sidebar"]')?.focus();
  }

  /* ------------------------------------------------------------------ popovers */
  function pop(anchor, content, o) {
    if (!ui().popover || !anchor) return null;
    return ui().popover(anchor, content, Object.assign({ placement: 'bottom-start' }, o || {}));
  }
  function menuPopover(anchor, content, o) {
    var p = pop(anchor, content, Object.assign({ pad: false, role: 'presentation', placement: 'bottom-end', focusFirst: true }, o));
    if (p && AIAE.a11y) {
      AIAE.a11y.rovingTabindex(p.el.querySelector('[role="menu"]'), '[role="menuitem"]:not([aria-disabled="true"])', { orientation: 'vertical' });
    }
    return p;
  }
  function menuPop(anchor, items, o) {
    return menuPopover(anchor, ui().menu(items, { label: (o && o.label) || 'Menu' }), o);
  }
  function wsInterstitial(ws) {
    var el = document.createElement('div');
    el.className = 's-interstitial';
    el.setAttribute('role', 'status');
    el.innerHTML = String(h`<div class="s-interstitial__card"><span class="s-interstitial__tile" data-market="${ws.market}" aria-hidden="true">${ws.market}</span><span class="c-spinner" aria-hidden="true"></span><p class="s-interstitial__title">Switching to ${marketName(ws.market)} instance…</p><p class="s-interstitial__sub">${ws.instance || ''} · ${ws.name}</p></div>`);
    document.body.appendChild(el);
    announce('Switching to ' + marketName(ws.market) + ' instance');
    return el;
  }

  /* search */
  function searchIndex(ctx) {
    var out = [];
    systemsHere(ctx).forEach(function (sys) {
      var p = safeProgress(sys) || { overallPct: 0, currentStage: 'context' };
      var inUse = sys.status === 'in-use';
      out.push({
        kind: 'system', icon: 'systems', title: sys.name, href: nav().systemHref(sys),
        meta: inUse ? 'Business outcomes · Sample data' : stageLabel(p.currentStage, sys) + ' · ' + p.overallPct + '% sample progress',
        text: [sys.name, sys.shortName, sys.description, arr(sys.journeys).join(' '), arr(sys.products).join(' '), arr(sys.channels).map(function (c) { return c.label; }).join(' ')].join(' ')
      });
      var seen = {};
      arr(sys.artifacts).forEach(function (a) {
        seen[String(a.title).toLowerCase()] = true;
        var plan = ARTIFACT_PLAN.filter(function (x) { return x.kind === a.kind; })[0] || {};
        var st = AIAE.stage(a.stage || plan.stage || 'context');
        out.push({ kind: 'doc', icon: plan.icon || 'file-text', title: a.title, meta: (sys.shortName || sys.name) + ' · Version ' + (a.version || 1), href: a.href || href(st.page, { sys: sys.id, view: plan.view }), text: a.title + ' ' + (a.kind || '') });
      });
      arr(sys.context && sys.context.package).forEach(function (d) {
        var name = d.name || d.title;
        if (!name || seen[String(name).toLowerCase()]) return;
        out.push({ kind: 'doc', icon: 'file-text', title: name, meta: (sys.shortName || sys.name) + ' · Context package', href: href('context', { sys: sys.id, view: 'analysis', doc: d.id }), text: name + ' ' + (d.purpose || '') });
      });
      var reqs = sys.requirements && (arr(sys.requirements.items).length ? sys.requirements.items : arr(sys.requirements.list));
      arr(reqs).forEach(function (r) {
        out.push({ kind: 'req', icon: 'list-check', title: (r.id ? r.id + ' · ' : '') + (r.title || r.statement || ''), meta: sys.shortName || sys.name, href: href('requirements', { sys: sys.id, view: 'review', req: r.id }), text: [r.id, r.title, r.statement].join(' ') });
      });
    });
    return out;
  }
  function markText(title, q) {
    var s = String(title || '');
    var t = String(q || '').trim().split(/\s+/)[0];
    if (!t) return U.esc(s);
    var i = s.toLowerCase().indexOf(t.toLowerCase());
    if (i < 0) return U.esc(s);
    return U.esc(s.slice(0, i)) + '<mark>' + U.esc(s.slice(i, i + t.length)) + '</mark>' + U.esc(s.slice(i + t.length));
  }
  function searchResults(ctx, q) {
    var idx = searchIndex(ctx).filter(function (item) { return AIAE.tour.allowsHref(item.href, ctx); });
    var terms = String(q || '').toLowerCase().trim().split(/\s+/).filter(Boolean);
    var hits = terms.length ? idx.filter(function (r) { var t = (r.text + ' ' + r.title).toLowerCase(); return terms.every(function (x) { return t.indexOf(x) !== -1; }); }) : idx.filter(function (r) { return r.kind === 'system'; });
    var ws = ctx.marketScope || {};
    if (!hits.length) {
      return h`<div class="s-sr__empty">${icon('search', { size: 20 })}<p><strong>No results${q ? h` for "${q}"` : ''}</strong></p><p>Search covers projects, AIAE documents and requirements in ${ws.name || 'this workspace'}.</p></div>`;
    }
    var groups = [['system', 'Projects'], ['doc', 'AIAE documents'], ['req', 'Requirements']];
    return h`${groups.map(function (g) {
      var list = hits.filter(function (r) { return r.kind === g[0]; }).slice(0, 6);
      if (!list.length) return '';
      return h`<div class="s-sr__group" role="group" aria-label="${g[1]}"><p class="s-sr__heading">${g[1]}</p>${list.map(function (r) {
        return h`<a class="s-sr" href="${r.href}"><span class="s-sr__icon" aria-hidden="true">${icon(r.icon, { size: 16 })}</span><span class="s-sr__text"><span class="s-sr__title">${raw(markText(r.title, q))}</span><span class="s-sr__meta">${r.meta}</span></span>${icon('arrow-right', { size: 14 })}</a>`;
      })}</div>`;
    })}`;
  }
  function openSearch(anchor) {
    var ctx = AIAE.ctx();
    anchor = anchor || document.querySelector('.s-search');
    if (!anchor) return;
    var ws = ctx.marketScope || {};
    var content = h`<div class="s-searchpop">
      <div class="s-searchpop__field">${icon('search', { size: 16 })}<label class="sr-only" for="s-search-input">Search ${ws.name || 'this workspace'}</label><input id="s-search-input" class="s-searchpop__input" type="search" autocomplete="off" spellcheck="false" placeholder="e.g. advisor handoff"><kbd>Esc</kbd></div>
      <div class="s-searchpop__results" aria-live="polite">${searchResults(ctx, '')}</div>
      <p class="s-searchpop__foot">Market view · ${ws.name || 'Current workspace'}</p>
    </div>`;
    var p = pop(anchor, content, { pad: false, className: 's-pop s-pop--search', label: 'Search', focusFirst: true, placement: 'bottom-start' });
    if (!p) return;
    var input = p.el.querySelector('input');
    var results = p.el.querySelector('.s-searchpop__results');
    input.addEventListener('input', function () { results.innerHTML = String(searchResults(AIAE.ctx(), input.value)); });
    p.el.addEventListener('keydown', function (ev) {
      var links = Array.prototype.slice.call(results.querySelectorAll('a.s-sr'));
      if (!links.length) return;
      var i = links.indexOf(document.activeElement);
      if (ev.key === 'ArrowDown') { ev.preventDefault(); (links[i + 1] || links[0]).focus(); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); if (i <= 0) input.focus(); else links[i - 1].focus(); }
      else if (ev.key === 'Enter' && document.activeElement === input) { ev.preventDefault(); links[0].click(); }
    });
    setTimeout(function () { try { input.focus(); } catch (e) { /* ignore */ } }, 0);
  }
  shell.openSearch = function () { openSearch(); };

  /* ------------------------------------------------------------------ sheets: getting started, glossary, shortcuts */
  function gettingStarted(ctx) {
    var s = ctx.session;
    var mine = systemsHere(ctx).filter(function (x) { return x.createdBy === s.userId || x.id === AIAE.HERO_ID; });
    var sys = mine[0] || null;
    var ms = function (stage, id) { return !!(sys && sys.milestones && sys.milestones[stage] && sys.milestones[stage][id] >= 0.999); };
    var anyGate = !!(sys && AIAE.GATE_ORDER.some(function (k) { return sys.gates[k] && sys.gates[k].status === 'approved'; }));
    return [
      { label: 'Sign in with email and password', ok: !!s.signedIn, detail: 'Use your email address and password.' },
      { label: 'Open your assigned region', ok: !!s.signedIn && !!s.workspaceId, detail: 'Assigned to your account for this deployment.' },
      { label: 'Create your first lead management system', ok: !!sys, detail: 'Review what to prepare, then add your project inputs and connect a repository.', href: href('new-system', { step: 'prepare' }) },
      { label: 'Check what AIAE understood from your documents', ok: ms('context', 'analysisDone'), detail: 'Source-linked facts, conflicts and what is still missing.', href: sys ? href('context', { sys: sys.id, view: 'analysis' }) : null },
      { label: "Answer AIAE's questions", ok: ms('context', 'questionsResolved'), detail: 'One question at a time; skip anything you are unsure about.', href: sys ? href('context', { sys: sys.id, view: 'questions' }) : null },
      { label: 'Get your first approval', ok: anyGate, detail: 'A named person approves required gates in the decision bar.', href: sys ? nav().systemHref(sys, { view: 'overview' }) : null }
    ];
  }
  function openGettingStarted(ctx) {
    var items = gettingStarted(ctx);
    var done = items.filter(function (i) { return i.ok; }).length;
    var R = ui();
    R.sheet.open({
      title: 'Getting started', description: done + ' of ' + items.length + ' done. Each step links to where you do it.',
      body: h`<div class="s-gs">${R.progressBar(Math.round(done / items.length * 100), { label: 'Getting started', size: 6 })}${R.checklist(items, { label: 'Getting started checklist' })}
        <div class="s-gs__more"><h3 class="s-gs__h">Need a hand?</h3><p>Tips explain each screen the first time you open it. You can bring them back at any time.</p>
        <div class="u-row">${R.button({ label: 'Show tips again', icon: 'sparkle', variant: 'secondary', size: 'sm', action: 'shell-tips-again' })}${R.button({ label: 'Open the glossary', icon: 'book', variant: 'tertiary', size: 'sm', action: 'shell-glossary' })}</div></div></div>`,
      secondary: 'Close'
    });
  }
  function openGlossary() {
    var R = ui();
    var items = arr(AIAE.registry.glossary);
    var groups = [];
    items.forEach(function (g) { if (groups.indexOf(g.group || 'Other') === -1) groups.push(g.group || 'Other'); });
    var body = h`<div class="s-gloss">
      <div class="s-gloss__search">${icon('search', { size: 16 })}<label class="sr-only" for="s-gloss-q">Filter the glossary</label><input id="s-gloss-q" type="search" class="s-gloss__input" placeholder="e.g. consent" autocomplete="off"></div>
      ${groups.map(function (gr) {
        return h`<section class="s-gloss__group" data-group><h3 class="s-gloss__h">${gr}</h3><dl class="s-gloss__list">${items.filter(function (g) { return (g.group || 'Other') === gr; }).map(function (g) {
          return h`<div class="s-gloss__item" data-term="${(g.term + ' ' + g.plain).toLowerCase()}"><dt>${g.term}</dt><dd>${g.plain}</dd></div>`;
        })}</dl></section>`;
      })}
      <p class="s-gloss__none" hidden>No matching terms.</p>
    </div>`;
    R.sheet.open({
      title: 'Glossary', description: 'Plain-language meanings of the words used in AIAE Lead Management.', body: body, width: 480,
      onOpen: function (d) {
        var q = d.querySelector('#s-gloss-q');
        if (!q) return;
        q.addEventListener('input', function () {
          var v = q.value.toLowerCase().trim(), any = false;
          Array.prototype.forEach.call(d.querySelectorAll('.s-gloss__item'), function (it) { var hit = !v || it.getAttribute('data-term').indexOf(v) !== -1; it.hidden = !hit; if (hit) any = true; });
          Array.prototype.forEach.call(d.querySelectorAll('[data-group]'), function (g) { g.hidden = !g.querySelector('.s-gloss__item:not([hidden])'); });
          d.querySelector('.s-gloss__none').hidden = any;
        });
      }
    });
  }
  var SHORTCUTS = [
    ['Search', [['Ctrl', 'K'], ['/']]],
    ['Close a menu, drawer or dialog', [['Esc']]],
    ['Show keyboard shortcuts', [['?']]],
    ['Demo tour: show or hide the panel', [['Alt', 'Shift', 'T']]],
    ['Demo tour: next step', [['Page Down'], ['→']]],
    ['Demo tour: previous step', [['Page Up'], ['←']]],
    ['Demo tour: back to the first step', [['Home']]],
    ['Demo tour: reset the demo data', [['Alt', 'Shift', 'R']]]
  ];
  shell.shortcuts = SHORTCUTS;
  function openShortcuts() {
    var R = ui();
    R.modal.open({
      title: 'Keyboard shortcuts', size: 'sm', secondary: 'Close',
      body: h`<dl class="s-keys">${SHORTCUTS.map(function (s) {
        return h`<div class="s-keys__row"><dt>${s[0]}</dt><dd>${s[1].map(function (combo, i) { return h`${i ? h`<span class="s-keys__or">or</span>` : ''}${combo.map(function (k, j) { return h`${j ? '+' : ''}<kbd>${k}</kbd>`; })}`; })}</dd></div>`;
      })}</dl><p class="s-keys__note">Demo tour keys work while the tour panel is open and you are not typing in a field.</p>`
    });
  }

  /* ------------------------------------------------------------------ coach marks */
  function coachTargetExists(t) {
    if (!t) return false;
    var sel = /^[a-z0-9-]+$/i.test(t) ? '[data-tour="' + t + '"]' : t;
    try { var el = document.querySelector(sel); return !!(el && el.getClientRects().length); } catch (e) { return false; }
  }
  function scheduleCoach(ctx) {
    var key = ctx.pageKey + (ctx.view ? '.' + ctx.view : '');
    if (S.coachKey === key) return;
    S.coachKey = key;
    clearTimeout(S.coachTimer);
    var reg = AIAE.registry.coach || {};
    var k = reg[key] ? key : (reg[ctx.pageKey] ? ctx.pageKey : null);
    if (!k || ctx.params.coach === '0' || (ctx.page && ctx.page.coach === false) || !ui().coach) return;
    S.coachTimer = setTimeout(function () {
      if (AIAE.tour && typeof AIAE.tour.isOpen === 'function' && AIAE.tour.isOpen()) return;
      if (document.querySelector('dialog[open]') || (ui().__popoverOpen && ui().__popoverOpen())) return;
      var steps = reg[k];
      if (steps && !Array.isArray(steps)) steps = steps.steps;
      /* The page's main element (first step) must be on screen; otherwise the tips would point at nothing. */
      var list = arr(steps);
      if (!list.length || !coachTargetExists(list[0].target)) return;
      ui().coach.show(k);
    }, 900);
  }
  function tipsAgain() {
    AIAE.store.commit('Show tips again', function (st) {
      st.session.firstRun = st.session.firstRun || {};
      st.session.firstRun.coach = {};
    });
    try { localStorage.removeItem('aiae.v2.coachSeen'); } catch (e) { /* storage blocked */ }
    S.coachKey = null;
    if (ui().toast) ui().toast({ tone: 'info', text: 'Tips will show again the first time you open each screen.' });
    var ctx = AIAE.ctx();
    var reg = AIAE.registry.coach || {};
    var key = ctx.pageKey + (ctx.view ? '.' + ctx.view : '');
    var k = reg[key] ? key : (reg[ctx.pageKey] ? ctx.pageKey : null);
    if (k && ui().coach) setTimeout(function () { ui().coach.show(k, { force: true }); }, 400);
  }

  /* ------------------------------------------------------------------ shell actions */
  SA['shell-stage-version'] = function (ctx, el) {
    var versions = AIAE.stageVersions.state(ctx);
    if (!versions || !versions.latest) return;
    var selected = versions.versions.find(function (v) { return el.value === versions.key + ':' + v.id; });
    if (selected) {
      if (shell.detailsTarget()) shell.openAsk(false);
      ctx.nav.setView(null,{stageVersion:selected === versions.latest ? null : el.value});
      window.scrollTo(0,0);
    }
  };
  SA['shell-use-stage-version'] = function (ctx) { return AIAE.stageVersions.use(ctx); };
  SA['shell-toggle-lifecycle-group'] = function (ctx, el) {
    var key = el.dataset.group;
    if (sidebarMode(ctx).mode === 'rail') {
      if (width() >= 1280) { S.sbCollapsed = false; savePrefs(); }
      else setSidebarOverlay(true);
      railExpanded[key] = true;
    } else railExpanded[key] = el.getAttribute('aria-expanded') !== 'true';
    saveRailExpanded();
    rerenderNow();
    focusLater('.s-rail__group-toggle[data-group="' + key + '"]');
  };
  SA['shell-toggle-sidebar'] = function (ctx) {
    if (width() < 1280) setSidebarOverlay(!S.sbOverlay);
  };
  SA['shell-dismiss-navigation'] = function () { setSidebarOverlay(false, true); };
  SA['shell-toggle-sidebar-collapse'] = function () {
    if (width() < 1280) return;
    S.sbCollapsed = !S.sbCollapsed;
    savePrefs();
    rerenderNow();
    announce(S.sbCollapsed ? 'Navigation collapsed' : 'Navigation expanded');
    focusLater('[data-action="shell-toggle-sidebar-collapse"]');
  };
  SA['shell-project-more'] = function (ctx, el) {
    var items = [];
    function link(label, iconName, view, section) {
      var params = {view:view};
      if (section) params.section = section;
      if (projectTool(ctx, view) && AIAE.tour.allows('system', params, ctx)) {
        items.push({label:label,icon:iconName,href:nav().systemHref(ctx.sys,params)});
      }
    }
    link('Progress so far', 'home', 'overview');
    link('Project settings', 'settings', 'settings', 'general');
    link('Code repository', 'git-branch', 'settings', 'repository');
    if (projectTool(ctx,'files')) items.push({label:'Show files',icon:'folder',action:'shell-toggle-explorer'});
    items.push({label:'Conversation history',icon:'history',action:'conversation-history'});
    link('Audit logs', 'list', 'audit');
    link('AI recommendations', 'sparkles', 'logs');
    menuPop(el, items, {label:'Project actions',placement:'bottom-end'});
  };
  SA['shell-system-menu'] = function (ctx, el) { openSystemMenu(ctx, el); };
  SA['shell-market-menu'] = function (ctx, el) {
    if (!ctx.regionalAdmin) return;
    var page = ['systems','workspace','approvals'].includes(ctx.pageKey) ? ctx.pageKey : 'systems';
    var menu = menuPop(el, marketChoices().map(function (market) {
      return {label:AIAE.market(market.market)?.name || market.name,active:market.id===ctx.marketScope.id,href:href(page==='workspace'&&!AIAE.workspace(market.id)?'systems':page,{ws:market.id})};
    }), {label:'Choose market',placement:'bottom-start',focusFirst:false});
    menu?.el.querySelector('[aria-current="true"]')?.focus();
  };
  SA['shell-new-project-market'] = function (ctx, el) {
    if (!ctx.regionalAdmin) return;
    var markets = AIAE.marketOptions.filter(function (option) {
      return !!AIAE.workspace(option.id);
    });
    menuPop(el, markets.map(function (option) {
      return {label:option.name,href:href('new-system',{step:'prepare',ws:option.id})};
    }), {label:'Project market',placement:'bottom-end'});
  };
  SA['shell-search'] = function (ctx, el) { openSearch(el); };
  SA['shell-demo-info'] = function (ctx, el) {
    pop(el, h`<div class="s-demopop"><p class="c-popover__title">${icon('flask', { size: 14 })} Demo environment</p><p>Sample data only. Nothing connects to MetLife systems or customers.</p><ul class="s-demopop__list"><li>People are fictional sample personas with role labels.</li><li>The guided tour can load later checkpoints explicitly; normal approval requests remain pending for the named person.</li></ul><div class="c-popover__foot">${ui().button({ label: 'Reset demo data', icon: 'refresh', variant: 'tertiary', size: 'sm', action: 'reset-demo' })}</div></div>`, { label: 'About the demo environment', placement: 'bottom-end', className: 's-pop' });
  };
  SA['shell-approvals'] = function (ctx, el) {
    var items = pending(ctx);
    var list = items.slice(0, 5).map(function (it) {
      var title = (it.kind === 'gate' && L() ? L().approveLabel(it.gate, AIAE.market(it.market)) : (it.title || it.label));
      return h`<li><a class="s-appr" href="${it.href || href('approvals')}"><span class="s-appr__icon" aria-hidden="true">${icon('user-check', { size: 16 })}</span><span class="s-appr__text"><span class="s-appr__title">${title}</span><span class="s-appr__meta">${it.sysShortName || it.sysName || ''}${it.version ? ' · Version ' + it.version : ''}${it.since ? ' · ' + U.relTime(it.since) : ''}</span></span></a></li>`;
    });
    pop(el, h`<div class="s-apprpop"><p class="c-popover__title">Waiting for you${items.length ? h` <span class="s-apprpop__n">${items.length}</span>` : ''}</p>
      ${list.length ? h`<ul class="s-apprpop__list">${list}</ul>` : h`<div class="s-apprpop__empty">${icon('check-circle', { size: 20 })}<p>Nothing is waiting for you. Decisions you need to make will show up here.</p></div>`}
      <div class="c-popover__foot"><a class="c-link-btn" href="${href('approvals')}"><span>Open approvals</span>${icon('arrow-right', { size: 14 })}</a></div></div>`, { pad: false, label: 'Approvals waiting for you', placement: 'bottom-end', className: 's-pop s-pop--appr' });
  };
  function helpItems() {
    return [
      { label: 'Getting started', icon: 'list-check', action: 'shell-getting-started' },
      { label: 'Show tips again', icon: 'sparkle', action: 'shell-tips-again' },
      { label: 'Glossary', icon: 'book', action: 'shell-glossary' },
      { label: 'Keyboard shortcuts', icon: 'key', action: 'shell-shortcuts', meta: '?' },
      '-',
      { label: 'Demo tour', icon: 'play', action: 'shell-open-tour', meta: 'Alt+Shift+T' },
      { label: 'Reset demo', icon: 'refresh', action: 'reset-demo' }
    ];
  }
  SA['shell-help'] = function (ctx, el) {
    menuPop(el, [{ heading: 'Help' }].concat(helpItems()), { label: 'Help' });
  };
  SA['shell-getting-started'] = function (ctx) { openGettingStarted(ctx); };
  SA['shell-tips-again'] = function () { if (ui().sheet) ui().sheet.close(); tipsAgain(); };
  SA['shell-glossary'] = function () { if (ui().sheet) ui().sheet.close(); setTimeout(openGlossary, 0); };
  SA['shell-shortcuts'] = function () { openShortcuts(); };
  SA['shell-open-tour'] = function () { if (AIAE.tour && AIAE.tour.open) AIAE.tour.open(); };
  SA['shell-account'] = function (ctx, el) {
    var u = ctx.user || {};
    var ws = AIAE.workspace(ctx.session.workspaceId) || {};
    var role = AIAE.model && AIAE.model.primaryRoleLabel ? AIAE.model.primaryRoleLabel(u, ws.id) : '';
    var items = [{ label: 'Approvals', icon: 'approvals', href: href('approvals') }];
    if (ctx.session.signedIn && AIAE.workspaceAccess.isAdmin(u,ws.id,ctx.session)) items.unshift({ label: 'Workspace settings', icon: 'settings', href: href('workspace') });
    if (width() < 480) items = items.concat('-', { heading: 'Help' }, helpItems());
    items.push('-', { label: 'Sign out', icon: 'logout', action: 'shell-sign-out' });
    menuPopover(el, h`<div class="s-acct">
      <div class="s-acct__head">${ui().avatar(u, { size: 40, decorative: true })}<div class="s-acct__text"><p class="s-acct__name">${u.name || ''}</p><p class="s-acct__role">${role}${ws.name ? ' · ' + ws.name : ''}</p><p class="s-acct__title">${u.title || ''}</p></div></div>
      ${ui().menu(items, { label: 'Account' })}
    </div>`, { className: 's-pop s-pop--acct' });
  };
  SA['shell-sign-out'] = function () {
    AIAE.store.commit('Sign out', function (st) { st.session.signedIn = false; st.session.signedOut = true; if (st.session.tour) st.session.tour.active = false; });
    nav().go('index', { view: 'sign-in', sim: 'signedout' });
  };
  /* Preview handlers for Uploaded vs AI Generated Documents */
  SA['shell-preview-source'] = function (ctx, el) {
    var sys = (ctx && ctx.sys) || (AIAE.ctx && AIAE.ctx().sys);
    var srcId = el.getAttribute('data-id');
    var docName = el.getAttribute('data-name');
    var source = arr(sys.context && sys.context.sources).find(function (s) { return s.id === srcId || s.name === docName; });
    var doc = AIAE.document(el.getAttribute('data-doc-id') || srcId) || source;
    if (doc) {
      openUploadedDocSheet(sys, doc);
    } else {
      AIAE.ui.toast({ tone: 'warning', text: 'This document is no longer available in Files.' });
    }
  };

  SA['shell-preview-artifact'] = function (ctx, el) {
    var sys = (ctx && ctx.sys) || (AIAE.ctx && AIAE.ctx().sys);
    var artId = el.getAttribute('data-id');
    var artKind = el.getAttribute('data-kind');
    if (artKind === 'improvement-report') {
      ctx.nav.go('system', {sys:sys.id,view:'logs',report:artId,tour:null,tourId:null,demo:null});
      return;
    }
    var art = L().artifact(sys, artId || artKind);
    if (art) openAiArtifactSheet(sys, art);
    else AIAE.ui.toast({ tone: 'warning', text: 'This document is no longer available in Files.' });
  };

  function openUploadedDocSheet(sys, doc) {
    var registered = AIAE.document(doc.docId || doc.id);
    if (registered && (registered.original || registered.derived || registered.legacy)) return AIAE.widgets.docViewer.open(registered);
    var R = ui();
    var metadata = [
      { label: 'File type', value: ((doc.name || '').split('.').pop() || doc.kind || 'File').toUpperCase() },
      { label: 'File size', value: Number.isFinite(doc.bytes) ? R.fmtBytes(doc.bytes) : 'Size not recorded' }
    ];
    var sections = (doc.sections || []).filter(function (section) { return String(section.body || '').trim(); });
    if (!sections.length && doc.text) sections = [{ title: 'Document text', body: doc.text }];
    R.sheet.open({
      title: doc.name || 'Source document',
      description: 'Uploaded document',
      width: 680,
      className: 'u-sheet--uploaded',
      body: h`<div class="u-prev-wrap">${R.dl(metadata)}
        ${sections.length ? sections.map(function (section) {
          return h`<section class="u-prev-sec"><h3>${section.title || 'Document text'}</h3><p>${section.body}</p></section>`;
        }) : R.banner({ tone: 'info', title: 'Text preview unavailable', body: 'Add a DOCX or text copy to review the contents here.' })}
      </div>`,
      secondary: 'Close',
      primary: { label: 'Open context review', icon: 'arrow-right', href: href('context', { sys: sys.id, view: 'analysis' }) }
    });
  }

  function openAiArtifactSheet(sys, art) {
    var R = ui();
    var stage = art.stage || 'context';
    var status = ART_STATUS[art.status] || art.status || 'ai-draft';
    var record = arr(sys.context && sys.context.package).find(function (doc) { return doc.id === art.id; });
    var description = art.summary || art.description || (record && record.purpose);
    var references = arr(art.builtFrom).map(function (ref) {
      if (typeof ref !== 'string') return ref && (ref.title || ref.name || ref.id);
      var linked = L().artifact(sys, ref) || AIAE.document(ref);
      return linked ? linked.title || linked.name : ref;
    }).filter(Boolean);
    var metadata = [
      { label: 'Project', value: sys.name },
      { label: 'Stage', value: stageLabel(stage, sys) },
      { label: 'Status', value: R.statusChip(status) }
    ];
    if (art.updatedAt) metadata.push({ label: 'Last updated', value: U.fmtDate(art.updatedAt, sys.market) });
    if (status === 'approved' && art.approvedBy) metadata.push({ label: 'Approved by', value: personName(art.approvedBy) });
    R.sheet.open({
      title: art.title,
      description: 'Generated document · Version ' + (art.version || 1),
      width: 680,
      className: 'u-sheet--ai',
      body: h`<div class="u-prev-wrap">${description ? h`<p>${description}</p>` : ''}${R.dl(metadata)}
        ${references.length ? h`<details class="s-document-sources"${raw(references.length <= 3 ? ' open' : '')}>
          <summary>Source references (${references.length})</summary>
          <ul>${references.map(function (ref) { return h`<li>${ref}</li>`; })}</ul>
        </details>` : ''}
      </div>`,
      secondary: 'Close',
      primary: { label: 'Open document', icon: 'arrow-right', href: art.href || nav().stageHref(sys, stage) }
    });
  }

  SA['shell-toggle-explorer'] = function () { if (S.sbOverlay) S.sbOverlay = false; shell.toggleExplorer(); };
  SA['shell-close-explorer'] = function () { shell.openExplorer(false); };
  SA['shell-toggle-ask'] = function () { shell.toggleAsk(); };
  SA['shell-task-conversation'] = function () {
    S.taskConversation = true;
    S.askCount = -1;
    rerenderNow();
    focusLater('#s-ask-input');
  };
  SA['shell-task-details'] = function () {
    S.taskConversation = false;
    rerenderNow();
    focusLater('#s-ask [data-action="shell-task-conversation"]');
  };
  SA['shell-remove-ask-item'] = function (ctx) {
    var item=conversationItem(ctx,askStage(ctx));
    if(!item)return;
    S.dismissedAskItem=item.href;
    rerenderNow();
    focusLater('#s-ask-input');
  };
  SA['shell-close-ask'] = function () { shell.openAsk(false); };
  SA['shell-ask-chip'] = function (ctx, el) { askSend(ctx, el.getAttribute('data-stage') || askStage(ctx), el.getAttribute('data-value')); };
  SA['shell-chat-attach'] = function (ctx, el) {
    var input = document.getElementById(el.getAttribute('data-input'));
    if (input) input.click();
  };
  SA['shell-chat-remove-file'] = function (ctx, el) {
    var stage = el.getAttribute('data-stage') || askStage(ctx);
    var key = askDraftKey(ctx, stage);
    var id = el.getAttribute('data-file');
    S.askAttachments[key] = askAttachments(ctx, stage).filter(function (file) { return file.id !== id; });
    rerenderNow();
  };
  SF['shell-ask-send'] = function (ctx, form, data) {
    var stage = form.getAttribute('data-stage') || askStage(ctx);
    askSend(ctx, stage, data && data.message, askAttachments(ctx, stage));
  };
  SA['shell-tags-popover'] = function (ctx, el) {
    var sys = ctx.sys;
    if (!sys) return;
    var R = ui();
    var group = function (title, list) { return list.length ? h`<div class="s-tagpop__group"><p class="s-tagpop__h">${title}</p><div class="u-row">${list}</div></div>` : ''; };
    pop(el, h`<div class="s-tagpop">
      ${group('Channels', arr(sys.channels).map(function (c) { return R.tag({ kind: 'channel', label: c.provider && c.tier !== 'future' && c.id === 'email' ? c.label + ' · ' + c.provider : c.label, tier: c.tier === 'future' ? 'future' : null, title: c.note || null }); }))}
      ${group('Products', arr(sys.products).map(function (p) { return R.tag({ kind: 'product', label: p }); }))}
      ${group('Journeys', arr(sys.journeys).map(function (j) { return R.tag({ kind: 'journey', label: j }); }))}
      ${group('Languages', arr(sys.languages).map(function (l) { return R.tag({ kind: 'neutral', label: l }); }))}
    </div>`, { label: 'All tags', className: 's-pop' });
  };
  SA['shell-flow-popover'] = function (ctx, el) {
    var sys = ctx.sys;
    if (!sys) return;
    var dataInfo = safeStage(sys, 'data');
    pop(el, h`<div class="s-flowpop"><p class="c-popover__title">Data flow · ${arr(sys.flow).length} steps</p><p class="s-flowpop__sub">How one lead moves through ${sys.shortName || 'this system'}, from sign-up to handoff.</p>${ui().flowStrip(sys.flow, { size: 'md' })}
      ${dataInfo && dataInfo.status !== 'locked' ? h`<div class="c-popover__foot"><a class="c-link-btn" href="${href('data', { sys: sys.id, view: 'flow' })}"><span>See the data flow in detail</span>${icon('arrow-right', { size: 14 })}</a></div>` : ''}</div>`, { label: 'Data flow', className: 's-pop s-pop--flow' });
  };
  /* ------------------------------------------------------------------ global listeners */
  var installed = false;
  function installGlobal() {
    if (installed) return;
    installed = true;
    document.addEventListener('change', function (ev) {
      var input = ev.target;
      if (!input || !input.matches || !input.matches('input[data-shell-chat-files]')) return;
      var ctx = AIAE.ctx();
      var stage = input.getAttribute('data-stage') || askStage(ctx);
      var key = askDraftKey(ctx, stage);
      var pendingFiles = askAttachments(ctx, stage).slice();
      Array.prototype.slice.call(input.files || []).forEach(function (file) {
        var duplicate = pendingFiles.some(function (item) { return item.name === file.name && item.bytes === file.size && item.lastModified === file.lastModified; });
        if (!duplicate) pendingFiles.push({ id: U.uid('pending-file'), name: file.name, bytes: file.size, type: file.type || '', lastModified: file.lastModified || 0, stage: stage });
      });
      input.value = '';
      S.askAttachments[key] = pendingFiles;
      announce(U.plural(pendingFiles.length, 'document') + ' ready to send');
      rerenderNow();
    });
    document.addEventListener('input', function (ev) {
      var input = ev.target;
      if (!input || input.id !== 's-ask-input') return;
      var ctx = AIAE.ctx();
      var stage = input.closest('form') && input.closest('form').getAttribute('data-stage') || askStage(ctx);
      S.askDrafts[askDraftKey(ctx, stage)] = input.value;
    });
    document.addEventListener('keydown', function (ev) {
      if (S.kind !== 'full') return;
      var k = ev.key;
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && (k === 'k' || k === 'K')) {
        ev.preventDefault();
        if (document.querySelector('dialog[open]')) return;
        var existing = document.querySelector('.s-pop--search');
        if (existing) { var inp = existing.querySelector('input'); if (inp) inp.focus(); return; }
        openSearch();
        return;
      }
      if (ev.defaultPrevented || ev.ctrlKey || ev.metaKey || ev.altKey || (k !== 'Escape' && inField(ev.target))) return;
      if (k === '/' && !document.querySelector('dialog[open], .c-popover')) { ev.preventDefault(); openSearch(); return; }
      if (k === '?' && !(AIAE.tour && AIAE.tour.isOpen && AIAE.tour.isOpen()) && !document.querySelector('dialog[open]')) { ev.preventDefault(); openShortcuts(); return; }
      if (k === 'Escape') {
        if (document.querySelector('dialog[open], .c-popover, .c-coach')) return;
        var a = document.activeElement;
        if (S.sbOverlay) { ev.preventDefault(); setSidebarOverlay(false, true); return; }
        if (a && a.closest('.s-tour__panel')) return;
        var root = document.querySelector('#app > .s-shell');
        var inAsk = a && a.closest && a.closest('.s-drawer');
        var inEx = a && a.closest && a.closest('.s-explorer');
        if (S.ask && (inAsk || (root && root.getAttribute('data-drawer') === 'overlay'))) {
          ev.preventDefault();
          if (S.taskConversation && a?.closest('.s-task-review__conversation')) SA['shell-task-details']();
          else shell.openAsk(false);
          return;
        }
        if (S.explorer && (inEx || (root && root.getAttribute('data-explorer') === 'overlay'))) { ev.preventDefault(); shell.openExplorer(false); }
      }
    });
    document.addEventListener('mousedown', function (ev) {
      if (S.kind !== 'full') return;
      var t = ev.target;
      if (!t || !t.closest || t.closest('#overlays, dialog, .c-popover, .c-coach, .s-tour, .c-toast-stack')) return;
      var root = document.querySelector('#app > .s-shell');
      if (!root) return;
      if (S.sbOverlay && !t.closest('.s-sidebar, .s-nav-backdrop, [data-action="shell-toggle-sidebar"]')) setSidebarOverlay(false);
      if (S.ask && root.getAttribute('data-drawer') === 'overlay' && !t.closest('.s-drawer, [data-action="shell-toggle-ask"]')) shell.openAsk(false, { restoreFocus: false });
      if (S.explorer && root.getAttribute('data-explorer') === 'overlay' && !t.closest('.s-explorer, [data-action="shell-toggle-explorer"]')) shell.openExplorer(false, false);
    });
    document.addEventListener('focusin', function (ev) {
      if (S.sbOverlay && !ev.target.closest('.s-sidebar, .s-nav-backdrop, [data-action="shell-toggle-sidebar"]')) setSidebarOverlay(false);
    });
    var onBp = function () {
      if (!S.mounted || S.kind !== 'full') return;
      if (width() >= 1280) S.sbOverlay = false;
      rerenderNow();
    };
    if (window.matchMedia) {
      ['(min-width: 1024px)', '(min-width: 1280px)', '(min-width: 1440px)'].forEach(function (q) {
        var m = window.matchMedia(q);
        if (m.addEventListener) m.addEventListener('change', onBp); else if (m.addListener) m.addListener(onBp);
      });
    }
  }

  /* ------------------------------------------------------------------ placeholder pages (until page packages land) */
  shell.placeholderPage = function (key, opts) {
    opts = opts || {};
    var st = AIAE.stageByPage(key);
    var list = st ? st.views : ((AIAE.PAGES[key] || {}).views || (AIAE.PAGES[key] || {}).steps || []);
    if (opts.views) list = opts.views;
    var views = {};
    var render = function (ctx) {
      var R = ctx.ui;
      var label = AIAE.routeTitle(key, ctx.view, ctx.sys);
      var actions = [];
      if (ctx.sys && key !== 'system') actions.push(R.button({ label: 'Open project overview', variant: 'secondary', icon: 'home', href: ctx.nav.systemHref(ctx.sys, { view: 'overview' }) }));
      else if (!ctx.sys && key !== 'systems') actions.push(R.button({ label: 'Open projects', variant: 'secondary', icon: 'systems', href: ctx.nav.href('systems', {}) }));
      var empty = R.emptyState({
        illustration: opts.illustration || 'documents', boxed: opts.shell !== false, headingLevel: opts.shell === false ? 1 : 2,
        title: (key === 'index' ? 'Sign in' : label) + ' is being built',
        body: 'This screen arrives in the next build step. Use the navigation or the demo tour to look around.',
        actions: actions
      });
      if (opts.shell !== false) return empty;
      return h`<div class="s-bareph"><p class="s-bareph__brand">${raw(MARK)}<span>AIAE Lead Management</span></p>${empty}</div>`;
    };
    list.forEach(function (v) { views[v.key] = { label: v.label, render: render, layout: (opts.layouts && opts.layouts[v.key]) || undefined }; });
    var def = {
      placeholder: true, layout: opts.layout || 'dashboard', views: views,
      requiresSystem: opts.requiresSystem
    };
    if (st) def.stage = st.key;
    if (opts.shell === false) def.shell = false;
    if (opts.tabs !== undefined) def.tabs = opts.tabs;
    if (!list.length) def.render = render;
    if (st) def.defaultView = function (ctx) { return ctx.nav.bestView(ctx.sys, st.key); };
    AIAE.page(key, def);
    return def;
  };
})();
