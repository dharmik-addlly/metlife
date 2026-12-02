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
  function pending(ctx) { var lc = L(); try { return lc ? lc.pendingApprovals(ctx.state, ctx.user) : []; } catch (e) { return []; } }
  function systemsHere(ctx) {
    var lc = L(), ws = ctx.session && ctx.session.workspaceId;
    try { return lc ? lc.systemsInWorkspace(ctx.state, ws) : []; } catch (e) { return []; }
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
    var base = registryViews(ctx.pageKey);
    if(ctx.pageKey==='design'||ctx.pageKey==='data')return base.filter(function (v) { return AIAE.tour.allows(ctx.pageKey, {view:v.key}, ctx); });
    if (def.views && Object.keys(def.views).length) {
      return Object.keys(def.views).filter(function (k) { return def.views[k].tab !== false; }).map(function (k) {
        var known = base.filter(function (b) { return b.key === k; })[0];
        return { key: k, label: (def.views[k] && def.views[k].label) || (known && known.label) || k };
      }).filter(function (v) { return AIAE.tour.allows(ctx.pageKey, {view:v.key}, ctx); });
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
          '<aside class="s-sidebar" data-region="sidebar" aria-label="Navigation"></aside>' +
          '<div data-region="sbcollapse"></div>' +
          '<aside id="s-explorer" class="s-explorer" data-region="explorer" aria-label="Files" hidden></aside>' +
          '<div class="s-col">' +
            '<div class="s-sysheader" data-region="sysheader" hidden></div>' +
            '<div class="s-viewtabs" data-region="tabs" hidden></div>' +
            '<main id="main" class="s-main" tabindex="-1" aria-labelledby="s-page-title">' +
              '<div class="s-content"><div class="s-subhead" data-region="subhead" hidden></div><div data-region="pagehead"></div><div class="s-view" data-region="view"></div></div>' +
            '</main>' +
          '</div>' +
          '<aside class="s-drawer" data-region="drawer" aria-label="Ask AIAE" hidden></aside>' +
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
    var sub = S.regions.subhead;
    var subOn = false; // Stage guidance scrolls with the content; only navigation stays sticky.
    /* The sub head is sticky, so --s-top must include its measured height or content hides under it. */
    if (subOn) { root.setAttribute('data-subhead', '1'); root.style.setProperty('--subhead-h', sub.offsetHeight + 'px'); }
    else { root.setAttribute('data-subhead', ''); root.style.removeProperty('--subhead-h'); }
    root.setAttribute('data-sb', sb.mode);
    root.setAttribute('data-sbcol', sb.col);
    root.setAttribute('data-explorer', hasSys && S.explorer ? (w >= 1280 ? 'push' : 'overlay') : '');
    root.setAttribute('data-drawer', hasSys && S.ask ? (w >= 1440 ? 'push' : 'overlay') : '');
    root.setAttribute('data-layout', layoutOf(ctx));
    root.setAttribute('data-sys', hasSys ? '1' : '');
    root.setAttribute('data-tabs', S.cache.tabs ? '1' : '');
    root.setAttribute('data-page', ctx.pageKey || '');
    measureMain(root);
    if (document.body) {
      document.body.setAttribute('data-s-drawer', hasSys && S.ask ? 'ask' : '');
      document.body.setAttribute('data-s-gatebar', document.querySelector('#main .c-gatebar:not(.c-gatebar--static)') ? '1' : '');
    }
  }

  /* ------------------------------------------------------------------ app bar */
  function systemContextHref(ctx, sys) {
    if (!sys) return ctx.pageKey === 'operations' ? href('operations') : href('systems');
    if (ctx.sys) {
      var sameSection = { sys: sys.id };
      if (ctx.view) sameSection.view = ctx.view;
      return href(ctx.pageKey, sameSection);
    }
    if (ctx.pageKey === 'operations') return href('operations', { sys: sys.id, view: 'connections' });
    if (ctx.pageKey === 'workspace') return nav().systemHref(sys, { view: 'settings' });
    return nav().systemHref(sys, { view: 'overview' });
  }
  function systemContextMeta(sys) {
    if (sys.status === 'in-use') return 'Business outcomes';
    var progress = safeProgress(sys) || { currentStage: 'context' };
    return stageLabel(progress.currentStage || 'context', sys);
  }
  function renderSystemContext(ctx) {
    var sys = isSystemMode(ctx) ? ctx.sys : null;
    return h`<button type="button" class="s-system-context" data-action="shell-system-menu" data-system-id="${sys ? sys.id : ''}" aria-haspopup="menu" aria-expanded="false" title="${sys ? sys.name : 'All projects'}">
      <span class="s-system-context__prefix">Project:</span>
      <span class="s-system-context__name">${sys ? sys.shortName || sys.name : 'All projects'}</span>
      ${icon('chevron-down', { size: 14 })}
    </button>`;
  }
  function openSystemMenu(ctx, anchor) {
    var currentId = ctx.sys && ctx.sys.id;
    var rows = systemsHere(ctx).map(function (sys) {
      return h`<a class="s-system-option" role="menuitem" data-system-option="${sys.id}" href="${systemContextHref(ctx, sys)}"${raw(currentId === sys.id ? ' aria-current="page"' : '')}>
        <span class="s-system-option__mark" aria-hidden="true">${sys.market || 'IN'}</span>
        <span class="s-system-option__body"><strong>${sys.name}</strong><span>${systemContextMeta(sys)}</span></span>
        ${currentId === sys.id ? icon('check', { size: 16 }) : ''}
      </a>`;
    });
    pop(anchor, h`<div class="s-system-menu" role="menu" aria-label="Choose project">
      <a class="s-system-option" role="menuitem" data-system-option="all" href="${systemContextHref(ctx, null)}"${raw(!currentId ? ' aria-current="page"' : '')}>
        <span class="s-system-option__mark" aria-hidden="true">${icon('systems', { size: 16 })}</span>
        <span class="s-system-option__body"><strong>All projects</strong><span>Workspace overview</span></span>
        ${!currentId ? icon('check', { size: 16 }) : ''}
      </a>
      <div class="s-system-menu__rule" aria-hidden="true"></div>${rows}
    </div>`, { pad: false, label: 'Choose project', placement: 'bottom-start', className: 's-pop s-pop--systems' });
  }
  function renderAppbar(ctx) {
    var ws = AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {};
    var count = pending(ctx).length;
    var user = ctx.user || {};
    var narrow = width() < 1280;
    return h`<div class="s-appbar__start">
        ${narrow ? h`<button type="button" class="s-iconbtn" data-action="shell-toggle-sidebar" aria-label="Open navigation" aria-expanded="${S.sbOverlay ? 'true' : 'false'}" title="Open navigation">${icon('menu', { size: 20 })}</button>` : ''}
        <a class="s-brand" href="${href('systems')}" aria-label="AIAE Lead Management, all projects">${raw(MARK)}<span class="s-brand__metlife">MetLife</span><span class="s-brand__divider" aria-hidden="true"></span><span class="s-brand__product">AIAE Lead Management</span></a>
        <div class="s-ws" data-tour="region-indicator" title="Selected workspace">
          <span class="s-ws__tile" data-market="${ws.market || 'JP'}" aria-hidden="true">${ws.market || 'JP'}</span>
          <span class="s-ws__name"><span class="sr-only">Selected workspace: </span>${ws.name || 'Workspace'}</span>
          <span class="s-ws__short" aria-hidden="true">${ws.shortName || ws.name || ''}</span>
        </div>
        ${renderSystemContext(ctx)}
      </div>
      <div class="s-appbar__center">
        <button type="button" class="s-search" data-action="shell-search" aria-haspopup="dialog" aria-expanded="false" aria-keyshortcuts="Control+K" title="Search (Ctrl K)">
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
      return h`<li><a class="s-recent" href="${nav().systemHref(sys)}" title="${sys.name}"><span class="s-recent__dot" data-market="${sys.market}" aria-hidden="true"></span><span class="s-recent__name">${sys.shortName || sys.name}</span><span class="s-recent__meta">${inUse ? 'Business outcomes' : p.overallPct + '%'}</span></a></li>`;
    });
    return h`<nav class="s-nav" aria-label="Workspace">
        <ul class="s-nav__list">
          ${ctx.user && ctx.user.admin ? navItem({ href: href('admin'), icon: 'chat', label: 'Conversations', active: pk === 'admin' }) : ''}
          ${navItem({ href: href('systems'), icon: 'systems', label: 'Projects', active: pk === 'systems' || pk === 'new-system' })}
          ${navItem({ href: href('approvals'), icon: 'approvals', label: 'Approvals', active: pk === 'approvals', count: count })}
        </ul>
        ${recent.length ? h`<div class="s-nav__section"><h2 class="s-nav__heading">Recent projects</h2><ul class="s-nav__list s-nav__list--recent">${recent}</ul></div>` : ''}
      </nav>
      <div class="s-sidebar__foot">
        <ul class="s-nav__list">${navItem({ href: href('workspace'), icon: 'settings', label: 'Workspace settings', active: pk === 'workspace' })}</ul>
      </div>`;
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
  function stageViewList(ctx, st) {
    return st.views.filter(function (v) { return AIAE.tour.allows(st.page, {view:v.key}, ctx); });
  }
  function pageViewHref(ctx, page, view) {
    var entry = AIAE.preview && page === 'design' && AIAE.tour && AIAE.tour.viewPreviewHref ? AIAE.tour.viewPreviewHref(ctx, page, view) : null;
    if (page === 'context' && view === 'analysis') return href(page, {sys:ctx.sys && ctx.sys.id,view:view,tour:null,tourId:null,at:AIAE.preview && ctx.view === 'conversation' ? 'context.ready' : ctx.params.at});
    return entry || href(page, {sys:ctx.sys && ctx.sys.id, view:view});
  }
  function activeTab(ctx) { return (viewDef(ctx) || {}).tabParent || ctx.view; }
  function stageSubs(ctx, st, info) {
    if (pageStage(ctx) !== st.key) return '';
    var views = stageViewList(ctx, st);
    var activeIdx = views.findIndex(function (view) { return view.key === activeTab(ctx); });
    if (activeIdx < 0) activeIdx = 0;
    return h`<ol class="s-rail__subs" aria-label="${stageLabel(st.key, ctx.sys)} steps">${views.map(function (view, idx) {
      var state = viewStatus(ctx, st.key, view.key, idx, info, activeIdx);
      var active = view.key === activeTab(ctx);
      var marker = state.status === 'done' ? icon('check', { size: 12 }) : state.status === 'locked' ? icon('lock', { size: 12 }) : h`<span class="s-rail__dot"></span>`;
      return h`<li><a class="s-rail__sub" data-status="${state.status}" href="${pageViewHref(ctx, st.page, view.key)}"${raw(active ? ' aria-current="page"' : '')}><span class="s-rail__subicon" aria-hidden="true">${marker}</span><span class="s-rail__sublabel">${view.label}</span></a></li>`;
    })}</ol>`;
  }
  function railRow(ctx, st, info, prog, running) {
    var sys = ctx.sys;
    var onStage = pageStage(ctx) === st.key;
    var needs = false;
    try { needs = L().needsYou(sys, st.key, ctx.user); } catch (e) { needs = false; }
    if (info.sampleOnly) needs = false;   /* sample Test results never ask a real person for a decision */
    var status = info.status;
    var previewHref = AIAE.preview && AIAE.tour && AIAE.tour.stagePreviewHref ? AIAE.tour.stagePreviewHref(ctx, st.key) : null;
    var isRunning = !!running[st.key] && status !== 'done' && status !== 'locked';
    var meta = '';
    if (info.previewComplete) meta = h`<span class="s-rail__pct">100%</span>`;
    else if (status === 'invalidated') meta = h`<span class="s-pill s-pill--warning">Needs redo</span>`;
    else if (info.gateStatus === 'awaiting') meta = h`<span class="s-pill">In review</span>`;
    else if (needs && status !== 'locked') meta = h`<span class="s-pill">Needs you</span>`;
    else if (st.key === 'monitor') meta = '';
    else if (status === 'current' || status === 'available') meta = h`<span class="s-rail__pct${isRunning ? ' is-ai' : ''}">${info.pct || 0}%</span>`;
    var label = stageLabel(st.key, sys);
    var reasonId = 's-rail-why-' + st.key;
    var reason = status === 'locked' ? (info.blockers && info.blockers[0]) || 'Unlocks when the previous stage is approved.' : '';
    var title = previewHref ? 'Preview ' + label
      : status === 'locked' ? label + ': ' + reason
      : st.key === 'monitor' ? label + (L() ? ' · ' + L().stageStatusText(sys, 'monitor', ctx.user) : '')
      : label + ' · ' + (status === 'done' ? 'Done' : status === 'invalidated' ? 'Needs redo' : (isRunning ? 'AIAE is working · ' : '') + (info.pct || 0) + '%');
    var subs = stageSubs(ctx, st, info);
    var srStatus = status === 'done' ? 'done' : status === 'locked' ? 'locked' : status === 'invalidated' ? 'needs redo' : (needs ? 'needs you, ' : '') + (st.key === 'monitor' ? '' : (info.pct || 0) + '%');
    return h`<li class="s-rail__item" data-stage="${st.key}" data-status="${isRunning ? 'running' : status}"${raw(onStage ? ' data-active="1"' : '')}${raw(subs ? ' data-expanded="1"' : '')}>
      <a class="s-rail__row" href="${previewHref || nav().stageHref(sys, st.key)}" title="${title}" aria-label="${previewHref ? title : label + ', ' + (info.gateStatus === 'awaiting' ? 'in review' : srStatus)}"${raw(onStage ? ' aria-current="step"' : '')}${raw(status === 'locked' && !previewHref ? ' aria-describedby="' + reasonId + '"' : '')}>
        <span class="s-rail__icon" aria-hidden="true">${previewHref && status === 'locked' ? icon('circle', { size: 22 }) : railRing(info, isRunning)}</span>
        <span class="s-rail__label">${label}</span>
        <span aria-hidden="true">${meta}</span>
        ${reason ? h`<span class="sr-only" id="${reasonId}">${reason}</span>` : ''}
      </a>${subs}</li>`;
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
    var rows = AIAE.aiaeStages().filter(function (st) { return AIAE.tour.allows(st.page, {}, ctx); }).map(function (st) {
      var info = prog.stages[st.key] || safeStage(sys, st.key) || { key: st.key, status: 'locked', pct: 0, blockers: [] };
      info.key = st.key;
      return railRow(ctx, st, info, prog, running);
    });
    var m = AIAE.market(sys.market) || {};
    var statusLine = inUse ? 'Sample release · Version ' + (live || 1) : 'Overall progress';
    var R = ui();
    var onSettings = ctx.pageKey === 'system' && ctx.view === 'settings';
    return h`<a class="s-back" href="${href('systems')}" title="All projects">${icon('arrow-left', { size: 16 })}<span class="s-nav__label">All projects</span></a>
      <a class="s-mini" href="${nav().systemHref(sys, { view: 'overview' })}" title="${sys.name}"${raw(ctx.pageKey === 'system' && ctx.view === 'overview' ? ' aria-current="page"' : '')}>
        <span class="s-mini__ring" aria-hidden="true">${R.progressRing ? R.progressRing(inUse ? 100 : prog.overallPct, { size: 32, tone: inUse ? 'success' : null, valueLabel: inUse ? '' : String(prog.overallPct), checkAtFull: true }) : ''}</span>
        <span class="s-mini__body">
          <span class="s-mini__name">${sys.name}</span>
          <span class="s-mini__progress"><span>${statusLine}</span>${inUse ? '' : h`<span class="s-mini__pct">${prog.overallPct}%</span>`}</span>
          ${inUse ? '' : (R.progressBar ? R.progressBar(prog.overallPct, { size: 4, label: 'Overall progress', autoTone: false }) : '')}
        </span>
      </a>
      <nav class="s-rail" aria-label="Lifecycle" data-tour="lifecycle-rail">
        <h2 class="s-nav__heading">Lifecycle</h2>
        <ol class="s-rail__list">${rows}</ol>
      </nav>

      <nav class="s-nav__section s-improvements-nav" aria-label="Improvements">
        <h2 class="s-nav__heading">Improvements</h2>
        <ul class="s-nav__list">${navItem({href:href('improvements',{sys:sys.id,view:'technical',tour:null,tourId:null,demo:null}), icon:'sparkles',
          label:'Logs & recommendations',active:ctx.pageKey==='improvements'})}</ul>
      </nav>

      <div class="s-sidebar__foot">
        <ul class="s-nav__list">
          ${navItem({ href: nav().systemHref(sys, { view: 'settings' }), icon: 'settings', label: 'Settings', active: onSettings })}
        </ul>
      </div>`;
  }
  function sidebarCollapseControl() {
    if (width() < 1280) return '';
    var collapsed = S.sbCollapsed;
    var label = collapsed ? 'Expand navigation' : 'Collapse navigation';
    return h`<button type="button" class="s-sidebar__toggle" data-action="shell-toggle-sidebar-collapse" aria-label="${label}" title="${label}">${icon(collapsed ? 'chevron-right' : 'chevron-left', { size: 16 })}</button>`;
  }
  function renderSidebar(ctx) { return isSystemMode(ctx) ? renderSystemNav(ctx) : renderWorkspaceNav(ctx); }

  /* ------------------------------------------------------------------ system header */
  function sysTags(sys) {
    var tags = [];
    arr(sys.channels).filter(function (c) { return c.tier !== 'future'; }).forEach(function (c) { tags.push({ kind: 'channel', label: c.provider && c.id === 'email' ? c.label + ' · ' + c.provider : c.label, icon: c.id === 'email' ? 'mail' : c.id === 'sms' ? 'sms' : c.id === 'whatsapp' ? 'chat-phone' : 'message' }); });
    arr(sys.products).forEach(function (p) { tags.push({ kind: 'product', label: p }); });
    arr(sys.journeys).forEach(function (j) { tags.push({ kind: 'journey', label: j }); });
    return tags;
  }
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
  function renderSysHeader(ctx) {
    var sys = ctx.sys;
    if (!isSystemMode(ctx)) return '';
    var R = ui();
    var ss = stageStatus(ctx);
    var onOverview = ctx.pageKey === 'system' && ctx.view === 'overview';
    var nameInner = h`<span class="s-sysheader__nametext">${sys.shortName || sys.name}</span><span class="sr-only">${sys.shortName && sys.shortName !== sys.name ? ' · ' + sys.name : ''}</span>`;
    var files = filesCount(sys);
    return h`<div class="s-sysheader__main">
        ${onOverview ? h`<span class="s-sysheader__name" title="${sys.name}">${nameInner}</span>` : h`<a class="s-sysheader__name" href="${nav().systemHref(sys, { view: 'overview' })}" title="${sys.name} (open system home)">${nameInner}</a>`}
      </div>
      <div class="s-sysheader__end">
        <span class="s-stagestat" title="${ss.label}">${R.progressRing ? R.progressRing(ss.pct, { size: 24, tone: ss.tone, icon: ss.icon, spin: ss.spin, showValue: false, label: ss.label }) : ''}<span class="s-stagestat__label" aria-hidden="true"><span class="s-stagestat__name">${ss.name} · </span>${ss.value}</span></span>
        <button type="button" class="s-hbtn" data-action="shell-toggle-explorer" data-tour="explorer" aria-expanded="${S.explorer ? 'true' : 'false'}" aria-controls="s-explorer" title="Files: inputs and generated documents">${icon('folder', { size: 16 })}<span class="s-hbtn__label">Files</span>${files ? h`<span class="s-hbtn__count">${files}</span>` : ''}</button>
        <button type="button" class="s-hbtn s-hbtn--ai" data-action="shell-toggle-ask" data-tour="ask-aiae" aria-pressed="${S.ask ? 'true' : 'false'}" title="System conversation">${icon('chat', { size: 16 })}<span class="s-hbtn__label">Conversation</span></button>
        <button type="button" class="s-iconbtn" data-action="shell-sys-menu" aria-haspopup="menu" aria-expanded="false" aria-label="More actions for this system" title="More">${icon('more-horizontal', { size: 20 })}</button>
      </div>`;
  }

  /* ------------------------------------------------------------------ view tabs */
  function wantsTabs(ctx) {
    var def = ctx.page || {};
    if (def.tabs === false || ctx.pageKey === 'new-system') return false;
    if (def.tabs === true) return true;
    return !!(AIAE.stageByPage(ctx.pageKey) || ctx.pageKey === 'system' || ctx.pageKey === 'change');
  }
  function headerTabBar(options) {
    return h`<div class="s-viewtabs__inner">${ui().tabs(Object.assign({id: 's-viewtabs', flush: true}, options))}</div>`;
  }
  function renderTabs(ctx) {
    if (!wantsTabs(ctx)) return '';
    var views = pageViews(ctx), view = viewDef(ctx);
    if (view && view.headerTabs && views.some(function (v) { return v.key === ctx.view; }) && !stageLock(ctx)) {
      var options = view.headerTabs(ctx);
      if (options) return headerTabBar(options);
    }
    if (views.length < 2) return '';
    var st = AIAE.stageByPage(ctx.pageKey);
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
    return headerTabBar({items: items, active: activeTab(ctx), label: label});
  }

  /* ------------------------------------------------------------------ page header + view */
  function stageLock(ctx) {
    var def = ctx.page || {};
    var key = pageStage(ctx);
    if (def.stageLock === false || !ctx.sys || !key || ctx.sim || (AIAE.preview && ctx.pageKey === 'plan')) return null;
    if (AIAE.preview && ctx.pageKey === 'test' && AIAE.deliveryBuild.sample(ctx.sys)) return null;
    var info = safeStage(ctx.sys, key);
    if (!info || info.status !== 'locked') return null;
    var prog = safeProgress(ctx.sys);
    var cur = prog ? prog.currentStage : null;
    var preceding = AIAE.aiaeStages().slice(0, AIAE.aiaeStages().map(function (stage) { return stage.key; }).indexOf(key));
    var missing = preceding.find(function (stage) { return safeStage(ctx.sys, stage.key).status !== 'done'; });
    if (missing) cur = missing.key;
    return {
      title: stageLabel(key, ctx.sys) + ' is locked',
      reason: (info.blockers && info.blockers[0]) || 'It unlocks when the previous stage is approved.',
      href: cur && cur !== key ? nav().stageHref(ctx.sys, cur) : nav().systemHref(ctx.sys, { view: 'overview' }),
      hrefLabel: cur && cur !== key ? 'Go to ' + stageLabel(cur, ctx.sys) : 'Open system home'
    };
  }
  function pageHeadParts(ctx) {
    var def = ctx.page || {}, v = viewDef(ctx);
    var title = call(v && v.title, [ctx], null) || call(def.title, [ctx, ctx.view], null) || AIAE.routeTitle(ctx.pageKey, ctx.view, ctx.sys);
    var sub = call(v && v.subtitle, [ctx], null) || call(def.subtitle, [ctx, ctx.view], null);
    var actions = call(v && v.headerActions, [ctx], null) || call(def.headerActions, [ctx, ctx.view], null);
    var key = pageStage(ctx);
    var eyebrow = def.eyebrow !== undefined ? call(def.eyebrow, [ctx, ctx.view], def.eyebrow) : null;
    if (eyebrow === null && key && ctx.sys) {
      var st = AIAE.stage(key);
      var idx = AIAE.stages.indexOf(st);
      eyebrow = ctx.pageKey === 'requirements' && ctx.view === 'review' ? '' : ctx.pageKey === 'context' && ctx.view === 'conversation' ? 'Context · Clarification questions' : ctx.pageKey === 'context' && ctx.view === 'analysis' ? 'Context · Review' : ctx.pageKey === 'context' && ctx.view === 'package' ? 'Context · Context package' : key === 'monitor' ? stageLabel(key, ctx.sys) : 'Stage ' + (idx + 1) + ' of ' + AIAE.aiaeStages().length + ' · ' + stageLabel(key, ctx.sys);
    }
    /* Compact head: when the tab bar is visible it already names the view, so the big h1 is
       dropped and only the stage + "what happens next" line is shown, in the subhead slot
       (sibling of the tabs) so it spans the full column and can be sticky. The h1 stays for
       screen readers because <main> is labelled by it. Without tabs the h1 is the only label. */
    var compact = v && v.compactHead !== undefined ? !!call(v.compactHead, [ctx], v.compactHead)
      : def.compactHead !== undefined ? !!def.compactHead : !!S.cache.tabs;
    return { title: title, sub: sub, actions: actions, eyebrow: eyebrow, compact: compact, tabs: !!S.cache.tabs };
  }
  function renderSubHead(ctx) {
    var p = pageHeadParts(ctx);
    if (!p.compact) return '';
    return h`<header class="s-subhead__inner">
      <h1 class="sr-only" id="s-page-title">${p.title}</h1>
      <p class="s-subhead__stage">${p.eyebrow}</p>
      ${p.sub ? h`<p class="s-subhead__sub">${p.sub}</p>` : ''}
      ${p.actions ? h`<div class="s-subhead__actions">${p.actions}</div>` : ''}
    </header>`;
  }
  function renderPageHead(ctx) {
    var def = ctx.page || {}, v = viewDef(ctx);
    if (def.header === false || (v && v.header === false)) return '';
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
    if (!sys || !S.explorer) return '';
    var R = ui();
    var c = sys.context || {};
    var mk = sys.market;
    /* Your inputs */
    var sources = arr(c.sources);
    var docRows = sources.map(function (s) {
      var st = s.status || 'read';
      var ext = (s.name.split('.').pop() || 'doc').toLowerCase();
      var extClass = 's-exicon--' + ext;
      var facts = s.factsFound || 3;
      var meta = st === 'unreadable' ? "Couldn't read" : st === 'reading' || st === 'queued' ? 'Reading…' : (facts + ' facts extracted · ' + ext.toUpperCase());
      var previewBtn = h`<span class="s-exbtn" title="Preview uploaded document">${icon('eye', { size: 13 })}<span>Preview</span></span>`;
      return exRow({
        icon: R.fileIcon ? R.fileIcon(s.name) : 'file',
        extClass: extClass,
        title: s.name || 'Document',
        meta: meta,
        action: 'shell-preview-source',
        data: { id: s.id, name: s.name, docId: s.docId || s.id },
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
      var meta = 'Version ' + (a.version || 1) + (a.approvedBy ? ' · Approved' : ' · AI Draft');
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
  function renderAsk(ctx) {
    var sys = ctx.sys;
    if (!sys || !S.ask) return '';
    var chat = AIAE.chat || {};
    var stage = askStage(ctx);
    var reg = (AIAE.registry.assistant || {})[stage] || {};
    var taskDetails=S.askOpts&&S.askOpts.taskDetails;
    if(taskDetails&&!S.taskConversation)return h`<div class="s-ask" id="s-ask">
      <div class="s-ask__head"><div class="s-ask__headtext"><h2 class="s-ask__title" id="ask-task-heading" tabindex="-1">Task details</h2><p class="s-ask__sub">Implementation Plan · Version ${S.askOpts.document.version}</p></div><button type="button" class="s-iconbtn" data-action="shell-close-ask" aria-label="Close task details">${icon('x',{size:18})}</button></div>
      <div class="s-ask__body" data-preserve-scroll="task-${S.askOpts.document.targetId}">${taskDetails}</div>
      <div class="s-ask__foot">${ui().button({label:'Request changes',icon:'chat',variant:'secondary',action:'shell-task-conversation'})}</div>
    </div>`;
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
    if (S.askOpts && S.askOpts.mode === 'request-changes' && msgs.length) {
      banner = h`<div class="s-ask__greet c-impact" data-tone="ai">
        <span class="c-impact__title">${icon('sparkles')}<span>${title} · ${about}</span></span>
        <p class="c-impact__body">${greeting}</p>
        ${chips && chips.length ? chat.quickReplies(chips, 'shell-ask-chip', { stageKey: stage }) : ''}
      </div>`;
    }
    if (!msgs.length) thread = chat.message ? h`<div class="c-chat" aria-label="Conversation with AIAE">${chat.message(ctx, greetMsg, { showChips: true, chipAction: 'shell-ask-chip', stageKey: stage })}</div>` : '';
    else if (chat.thread) {
      thread = h`${banner}${chat.thread(ctx, { stageKey: stage, messages: msgs, chipAction: provMsgs && prov.chipAction || 'shell-ask-chip', typing: !!(provMsgs && provMsgs.typing), tour: provMsgs && prov.tour || null })}`;
    }
    var isReqChangeMode = S.askOpts && S.askOpts.mode === 'request-changes';
    var item=conversationItem(ctx,stage);
    return h`<div class="s-ask" id="s-ask"${raw(isReqChangeMode ? ' data-tour="request-sheet"' : '')}>
      <div class="s-ask__head">
        ${taskDetails?h`<button type="button" class="s-iconbtn" data-action="shell-task-details" aria-label="Back to task details" title="Back to task details">${icon('arrow-left',{size:18})}</button>`:ui().avatar ? ui().avatar('ai', { size: 28 }) : ''}
        <div class="s-ask__headtext"><h2 class="s-ask__title">${title}</h2>${isReqChangeMode?h`<p class="s-ask__sub">${stageLabel(stage,sys)}</p>`:''}</div>
        <button type="button" class="s-iconbtn" data-action="history-new-conversation" aria-label="New conversation" title="New conversation">${icon('plus', { size: 18 })}</button>
        <button type="button" class="s-iconbtn" data-action="conversation-history" aria-label="Search conversation history" title="Search conversation history">${icon('history', { size: 18 })}</button>
        <button type="button" class="s-iconbtn" data-action="shell-close-ask" aria-label="Close conversation" title="Close (Esc)">${icon('x', { size: 18 })}</button>
      </div>
      <div class="s-ask__body" data-preserve-scroll="ask">${thread}</div>
      <div class="s-ask__foot">
        ${isReqChangeMode && S.askOpts.document ? h`<a class="s-ask__document" href="${S.askOpts.document.href}">${icon('file-text',{size:18})}<span><small>Requesting changes to</small><strong>${S.askOpts.document.title}</strong><small>${chat.documentMeta(ctx,S.askOpts.document)} · View item</small></span>${icon('arrow-up-right',{size:16})}</a>` : ''}
        ${item?h`<div class="s-ask__document">${icon('file-text',{size:18})}<span><small>Discussing</small><strong>${item.title}</strong><small>${chat.documentMeta(ctx,item)||sys.name}</small></span><button type="button" class="s-iconbtn" data-action="shell-remove-ask-item" aria-label="Remove item from conversation" title="Remove item from conversation">${icon('x',{size:16})}</button></div>`:''}
        ${!isReqChangeMode && prov && prov.toolbar ? prov.toolbar(ctx) : ''}
        ${chat.composer ? chat.composer({ id: 's-ask-input', action: 'shell-ask-send', stageKey: stage, placeholder: placeholder, hint: false, label: isReqChangeMode ? 'Changes requested for ' + about : 'Message AIAE', value: askDraft(ctx, stage), attach: 'shell-chat-attach', fileInput: true, multiple: true, attachments: askAttachments(ctx, stage), removeAttachment: 'shell-chat-remove-file', allowEmpty: true }) : ''}
        <p class="s-ask__note">${icon(isReqChangeMode ? 'link' : 'info', { size: 12 })}<span>${isReqChangeMode ? (AIAE.preview ? 'Try a sample change request. Saved project work is unchanged.' : 'Your message will be saved as a change request for this item.') : "AIAE answers from this system's documents and decisions. It never approves anything."}</span></p>
      </div>
    </div>`;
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
      rerenderNow();requestAnimationFrame(function(){var body=document.querySelector('.s-ask__body');if(body)body.scrollTop=body.scrollHeight;});return;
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
  shell.render = function (ctx) {
    ctx = ctx || AIAE.ctx();
    var app = document.getElementById('app');
    if (!app) return;
    S.lastCtx = ctx;
    if (isBare(ctx)) {
      renderBare(ctx, app);
    } else {
      ensureFrame(app, 'full');
      if (!isSystemMode(ctx)) { S.explorer = false; S.ask = false; }
      setRegion('appbar', renderAppbar(ctx), false);
      setRegion('sidebar', renderSidebar(ctx), false);
      setRegion('sbcollapse', sidebarCollapseControl(), false);
      setRegion('sysheader', renderSysHeader(ctx));
      setRegion('tabs', renderTabs(ctx));
      setRegion('pagehead', renderPageHead(ctx), false);
      setRegion('subhead', renderSubHead(ctx));
      setRegion('explorer', renderExplorer(ctx));
      setRegion('drawer', renderAsk(ctx));
      var viewKey = ctx.pageKey + '|' + (ctx.view || '');
      if (S.viewKey !== viewKey) { S.cache.view = null; S.viewKey = viewKey; }
      var replaced = setRegion('view', renderViewBody(ctx), false);
      mountView(ctx, replaced);
      applyFrameAttrs(ctx);
      afterRender(ctx);
    }
    if(AIAE.contextHelp)AIAE.contextHelp.enhance(app,ctx);
    if (AIAE.tour) AIAE.tour.filterNavigation(ctx);
    document.title = AIAE.documentTitle(ctx.pageKey, ctx.view, ctx.sys);
    scheduleCoach(ctx);
  };
  /* Show as many tag chips as fit on the system header's second line; the rest go behind "+n". */
  function fitTags() {
    var wrap = document.querySelector('.s-sysheader__tags');
    if (!wrap) return;
    var chips = Array.prototype.slice.call(wrap.querySelectorAll('.s-sysheader__chips > *'));
    var more = wrap.querySelector('.s-sysheader__more');
    var total = more ? parseInt(more.getAttribute('data-total'), 10) || chips.length : chips.length;
    chips.forEach(function (c) { c.hidden = false; });
    var visible = chips.length;
    var sync = function () {
      if (!more) return;
      var n = total - visible;
      more.hidden = n <= 0;
      more.textContent = '+' + n;
    };
    sync();
    var box = wrap.querySelector('.s-sysheader__chips');
    if (box) box.hidden = false;
    while (visible > 0 && wrap.scrollWidth > wrap.clientWidth + 1) {
      visible -= 1;
      chips[visible].hidden = true;
      sync();
    }
    if (box) box.hidden = visible === 0;
  }
  var fitObserver = null;
  function watchTags() {
    var head = S.regions.sysheader;
    if (fitObserver || !head || !window.ResizeObserver) return;
    fitObserver = new ResizeObserver(function () { fitTags(); });
    fitObserver.observe(head);
  }
  function afterRender(ctx) {
    AIAE.a11y.prepareScrollRegions(document);
    fitTags();
    watchTags();
    if (S.ask && ctx.sys && !(S.askOpts && S.askOpts.taskDetails && !S.taskConversation)) {
      var pr = askProvider(askStage(ctx)), pm = pr && pr.messages(ctx);
      var n = askMessages(ctx, askStage(ctx)).length + (S.askTyping || (pm && pm.typing) ? 1 : 0);
      if (n !== S.askCount) {
        S.askCount = n;
        var body = document.querySelector('.s-ask__body');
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
  shell.openExplorer = function (on) {
    var ctx = AIAE.ctx();
    if (!ctx.sys) return;
    S.explorer = on === undefined ? true : !!on;
    if (S.explorer) S.ask = false;
    savePrefs();
    rerenderNow();
    AIAE.bus.emit('shell:drawer', { name: 'explorer', open: S.explorer });
    if (S.explorer) focusLater('.s-explorer [data-action="shell-close-explorer"]');
    else focusLater('.s-sysheader [data-action="shell-toggle-explorer"]');
  };
  shell.toggleExplorer = function () { shell.openExplorer(!S.explorer); };
  shell.openAsk = function (on, opts) {
    var ctx = AIAE.ctx();
    if (!ctx.sys) return;
    S.ask = on === undefined ? true : !!on;
    var previousTask=S.askOpts&&S.askOpts.taskDetails&&S.askOpts.document.targetId;
    S.taskConversation=false;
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
    savePrefs();
    rerenderNow();
    AIAE.bus.emit('shell:drawer', { name: 'ask', open: S.ask, opts: S.askOpts });
    if (S.ask) focusLater(opts&&opts.taskDetails?'#ask-task-heading':'#s-ask-input');
    else if(previousTask)focusLater('[data-action="plan-task-open"][data-task="'+CSS.escape(previousTask)+'"]');
    else focusLater('.s-sysheader [data-action="shell-toggle-ask"]');
  };
  shell.toggleAsk = function () { shell.openAsk(!S.ask); };
  shell.isRequestChanges = function(){return !!(S.askOpts&&S.askOpts.mode==='request-changes');};
  shell.isAskOpen = function () { return S.ask; };
  shell.isExplorerOpen = function () { return S.explorer; };
  shell.closeDrawers = function () {
    if (!S.ask && !S.explorer) return;
    S.ask = false; S.explorer = false;
    savePrefs();
    rerenderNow();
  };
  function setSidebarOverlay(on) {
    S.sbOverlay = !!on;
    rerenderNow();
    if (S.sbOverlay) focusLater('.s-sidebar a, .s-sidebar button');
  }

  /* ------------------------------------------------------------------ popovers */
  function pop(anchor, content, o) {
    if (!ui().popover || !anchor) return null;
    return ui().popover(anchor, content, Object.assign({ placement: 'bottom-start' }, o || {}));
  }
  function menuPop(anchor, items, o) {
    var p = pop(anchor, ui().menu(items, { label: (o && o.label) || 'Menu' }), Object.assign({ pad: false, role: 'presentation', placement: 'bottom-end', focusFirst: true }, o || {}));
    if (p && AIAE.a11y) {
      var m = p.el.querySelector('.c-menu');
      if (m) AIAE.a11y.rovingTabindex(m, '.c-menu__item:not([aria-disabled="true"])', { orientation: 'vertical' });
      var first = p.el.querySelector('.c-menu__item:not([aria-disabled="true"])');
      if (first) setTimeout(function () { first.focus(); }, 0);
    }
    return p;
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
    var lc = L();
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
    if (!lc) return out;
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
    var ws = AIAE.workspace(ctx.session.workspaceId) || {};
    if (!hits.length) {
      return h`<div class="s-sr__empty">${icon('search', { size: 20 })}<p><strong>No results${q ? h` for "${q}"` : ''}</strong></p><p>Search covers projects, AIAE documents and requirements in ${ws.name || 'this workspace'}.</p></div>`;
    }
    var groups = [['system', terms.length ? 'Projects' : 'Projects in this workspace'], ['doc', 'AIAE documents'], ['req', 'Requirements']];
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
    var ws = AIAE.workspace(ctx.session.workspaceId) || {};
    var content = h`<div class="s-searchpop">
      <div class="s-searchpop__field">${icon('search', { size: 16 })}<label class="sr-only" for="s-search-input">Search ${ws.name || 'this workspace'}</label><input id="s-search-input" class="s-searchpop__input" type="search" autocomplete="off" spellcheck="false" placeholder="e.g. advisor handoff"><kbd>Esc</kbd></div>
      <div class="s-searchpop__results" aria-live="polite">${searchResults(ctx, '')}</div>
      <p class="s-searchpop__foot">Search is limited to the selected workspace.</p>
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
      { label: 'Create your first lead management system', ok: !!sys, detail: 'Pick a type, add what you have and connect a repository.', href: href('new-system', { step: 'start' }) },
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
  SA['shell-toggle-sidebar'] = function (ctx) {
    if (width() < 1280) setSidebarOverlay(!S.sbOverlay);
  };
  SA['shell-toggle-sidebar-collapse'] = function () {
    if (width() < 1280) return;
    S.sbCollapsed = !S.sbCollapsed;
    savePrefs();
    rerenderNow();
    announce(S.sbCollapsed ? 'Navigation collapsed' : 'Navigation expanded');
    focusLater('[data-action="shell-toggle-sidebar-collapse"]');
  };
  SA['shell-system-menu'] = function (ctx, el) { openSystemMenu(ctx, el); };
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
  SA['shell-help'] = function (ctx, el) {
    menuPop(el, [
      { heading: 'AIAE · AI-first Adaptive Engineering' },
      { label: 'Getting started', icon: 'list-check', action: 'shell-getting-started' },
      { label: 'Show tips again', icon: 'sparkle', action: 'shell-tips-again' },
      { label: 'Glossary', icon: 'book', action: 'shell-glossary' },
      { label: 'Keyboard shortcuts', icon: 'key', action: 'shell-shortcuts', meta: '?' },
      '-',
      { label: 'Demo tour', icon: 'play', action: 'shell-open-tour', meta: 'Alt+Shift+T' },
      { label: 'Reset demo', icon: 'refresh', action: 'reset-demo' }
    ], { label: 'Help' });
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
    var p = pop(el, h`<div class="s-acct">
      <div class="s-acct__head">${ui().avatar(u, { size: 40, decorative: true })}<div class="s-acct__text"><p class="s-acct__name">${u.name || ''}</p><p class="s-acct__role">${role}${ws.name ? ' · ' + ws.name : ''}</p><p class="s-acct__title">${u.title || ''}</p></div></div>
      ${ui().menu([{ label: 'Workspace settings', icon: 'settings', href: href('workspace') }, { label: 'Approvals', icon: 'approvals', href: href('approvals') }, '-', { label: 'Sign out', icon: 'logout', action: 'shell-sign-out' }], { label: 'Account' })}
    </div>`, { pad: false, role: 'presentation', placement: 'bottom-end', className: 's-pop s-pop--acct', focusFirst: true });
    if (p && AIAE.a11y) { var m = p.el.querySelector('.c-menu'); if (m) AIAE.a11y.rovingTabindex(m, '.c-menu__item', { orientation: 'vertical' }); }
  };
  SA['shell-sign-out'] = function () {
    AIAE.store.commit('Sign out', function (st) { st.session.signedIn = false; st.session.signedOut = true; if (st.session.tour) st.session.tour.active = false; });
    nav().go('index', { view: 'sign-in', sim: 'signedout' });
  };
  /* Preview handlers for Uploaded vs AI Generated Documents */
  SA['shell-preview-source'] = function (ctx, el) {
    var sys = (ctx && ctx.sys) || (AIAE.ctx && AIAE.ctx().sys);
    var srcId = el.getAttribute('data-id') || el.getAttribute('data-doc-id');
    var docName = el.getAttribute('data-name');
    var doc = AIAE.document ? AIAE.document(srcId) : null;
    if (!doc && AIAE.registry && AIAE.registry.documents) {
      var docs = AIAE.registry.documents;
      doc = Object.keys(docs).map(function(k){ return docs[k]; }).filter(function (d) {
        return d.id === srcId || d.name === docName;
      })[0];
    }
    if (!doc && sys && sys.context && sys.context.sources) {
      var s = sys.context.sources.filter(function(x){ return x.id === srcId || x.name === docName; })[0];
      if (s) {
        doc = { id: s.id, name: s.name, kind: s.kind || 'doc', bytes: s.bytes || 204800, sections: [{ id: 's1', title: 'Extracted Content', body: s.text || 'File content parsed and loaded into AIAE discovery graph.' }] };
      }
    }
    if (doc) {
      openUploadedDocSheet(sys, doc);
    } else {
      AIAE.ui.toast({ tone: 'info', text: 'Opening document: ' + (docName || srcId) });
    }
  };

  SA['shell-preview-artifact'] = function (ctx, el) {
    var sys = (ctx && ctx.sys) || (AIAE.ctx && AIAE.ctx().sys);
    var artId = el.getAttribute('data-id');
    var artKind = el.getAttribute('data-kind');
    if (artKind === 'improvement-report') {
      ctx.nav.go('improvements', {sys:sys.id,view:'recommendations',report:artId,tour:null,tourId:null,demo:null});
      return;
    }
    var artTitle = el.getAttribute('data-title');
    var stage = el.getAttribute('data-stage') || 'context';
    var art = sys && sys.artifacts ? sys.artifacts.filter(function (a) { return a.id === artId || a.kind === artKind || a.title === artTitle; })[0] : null;
    openAiArtifactSheet(sys, art || { id: artId, title: artTitle, kind: artKind, stage: stage, version: 1, status: 'approved' });
  };

  function openUploadedDocSheet(sys, doc) {
    var registered = AIAE.document(doc.docId || doc.id);
    if (registered && (registered.original || registered.derived || registered.legacy)) return AIAE.widgets.docViewer.open(registered);
    var ui = AIAE.ui;
    var ext = (doc.name.split('.').pop() || 'doc').toUpperCase();
    var bytes = doc.bytes ? (Math.round(doc.bytes / 1024) + ' KB') : 'Size not recorded';
    var sections = doc.sections || [{ id: 's1', title: 'Document content', body: doc.text || '' }];
    var hasText = sections.some(function (s) { return !!String(s.body || '').trim(); });

    var secHtml = sections.map(function (s) {
      return h`<section class="u-prev-sec">
        <h3 class="u-prev-sec__title">${s.title}</h3>
        <p class="u-prev-sec__body">${s.body}</p>
      </section>`;
    });

    ui.sheet.open({
      title: doc.name,
      description: 'Original source document · Uploaded for discovery',
      width: 680,
      className: 'u-sheet--uploaded',
      body: h`<div class="u-prev-wrap">
        <div class="u-prev-banner u-prev-banner--uploaded">
          <div class="u-prev-tags">
            <span class="u-pill u-pill--blue">${ui.icon('file-text', { size: 12 })} Uploaded Input</span>
            <span class="u-pill u-pill--gray">${ext} · ${bytes}</span>
            <span class="u-pill u-pill--gray">${hasText ? 'Text available' : 'File recorded'}</span>
          </div>
          <div class="u-prev-callout">
            ${ui.icon('sparkles', { size: 15 })}
            <div>
              <strong>${hasText ? 'Uploaded document text' : 'Text preview unavailable'}</strong>
              <p>${hasText ? 'Review this input alongside the recorded clarification answers. Uploading does not confirm its contents as approved business rules.' : 'This prototype records the file details. Add a DOCX or text copy to make its content readable here.'}</p>
            </div>
          </div>
        </div>
        <div class="u-prev-content">
          <div class="u-prev-meta-strip">
            <div><span class="u-prev-k">Source Type</span><span class="u-prev-v">${doc.kind || 'Document'}</span></div>
            <div><span class="u-prev-k">File Size</span><span class="u-prev-v">${bytes}</span></div>
            <div><span class="u-prev-k">Content</span><span class="u-prev-v">${hasText ? 'Text preview' : 'Metadata only'}</span></div>
          </div>
          <div class="u-prev-doc-body">${secHtml}</div>
        </div>
      </div>`,
      secondary: 'Close',
      primary: {
        label: 'View in Review',
        icon: 'arrow-right',
        href: href('context', { sys: sys.id, view: 'analysis' })
      }
    });
  }

  function openAiArtifactSheet(sys, art) {
    var ui = AIAE.ui;
    var version = art.version || 1;
    var isApproved = art.status === 'approved' || (sys.gates && sys.gates.context && sys.gates.context.status === 'approved');
    var stage = art.stage || 'context';

    var sectionsHtml = '';
    if (art.kind === 'context-package' || art.id === 'art-context-package' || /context/i.test(art.title)) {
      sectionsHtml = h`<div class="u-prev-doc-body">
        <section class="u-prev-sec">
          <h3 class="u-prev-sec__title">01. Context Summary</h3>
          <p class="u-prev-sec__body">Manages consented web and campaign leads with approved Email, SMS and WhatsApp template messages in English or Hindi, and passes ready leads to sales. Pilot on sample data, times in IST.</p>
        </section>
        <section class="u-prev-sec">
          <h3 class="u-prev-sec__title">02. Lead Journey Map &amp; Controls</h3>
          <p class="u-prev-sec__body">5 workflows in Version 1. Consent is verified per channel before every send. Contact window strictly 09:00–21:00 IST. High priority handoff at score 80 to Salesforce; call-backs to call centre.</p>
        </section>
        <section class="u-prev-sec">
          <h3 class="u-prev-sec__title">03. Source Register</h3>
          <p class="u-prev-sec__body">Synthesised and trace-linked across 6 uploaded source files (BRD, Workflows, Consent Rules, Field lists) and 9 clarification answers.</p>
        </section>
      </div>`;
    } else {
      sectionsHtml = h`<div class="u-prev-doc-body">
        <section class="u-prev-sec">
          <h3 class="u-prev-sec__title">Document Synthesis</h3>
          <p class="u-prev-sec__body">${art.summary || art.description || 'AI-generated specification aligned with confirmed inputs and verified business rules.'}</p>
        </section>
      </div>`;
    }

    ui.sheet.open({
      title: art.title,
      description: 'AIAE Synthesised Document · Version ' + version,
      width: 680,
      className: 'u-sheet--ai',
      body: h`<div class="u-prev-wrap">
        <div class="u-prev-banner u-prev-banner--ai">
          <div class="u-prev-tags">
            <span class="u-pill u-pill--purple">${ui.icon('sparkles', { size: 12 })} Created by AIAE</span>
            <span class="u-pill u-pill--gray">Version ${version}</span>
            <span class="u-pill ${isApproved ? 'u-pill--green' : 'u-pill--amber'}">${isApproved ? 'Approved' : 'AI Draft'}</span>
          </div>
          <div class="u-prev-trace">
            <span class="u-trace-title">Synthesised from source inputs:</span>
            <div class="u-trace-chips">
              <span class="u-trace-chip">${ui.icon("file-text", { size: 12 })} Lead management BRD v1.0</span>
              <span class="u-trace-chip">${ui.icon("table", { size: 12 })} Workflows sheet v3</span>
              <span class="u-trace-chip">${ui.icon("shield", { size: 12 })} Consent rules</span>
              <span class="u-trace-chip">${ui.icon("message", { size: 12 })} 9 Clarification answers</span>
            </div>
          </div>
        </div>
        <div class="u-prev-content">
          ${sectionsHtml}
        </div>
      </div>`,
      secondary: 'Close',
      primary: {
        label: 'Open Stage Document',
        icon: 'arrow-right',
        href: art.href || (stage === 'context' ? href('context', { sys: sys.id, view: 'package' }) : href(stage, { sys: sys.id }))
      }
    });
  }

  SA['shell-toggle-explorer'] = function () { if (S.sbOverlay) S.sbOverlay = false; shell.toggleExplorer(); };
  SA['shell-close-explorer'] = function () { shell.openExplorer(false); };
  SA['shell-toggle-ask'] = function () { shell.toggleAsk(); };
  SA['shell-task-conversation'] = function () {
    S.taskConversation=true;S.askCount=-1;rerenderNow();focusLater('#s-ask-input');
  };
  SA['shell-task-details'] = function () {
    S.taskConversation=false;rerenderNow();focusLater('#ask-task-heading');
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
  SA['shell-sys-menu'] = function (ctx, el) {
    var sys = ctx.sys;
    if (!sys) return;
    menuPop(el, [
      { label: 'System home', icon: 'home', href: nav().systemHref(sys, { view: 'overview' }) },
      { label: 'System settings', icon: 'settings', href: nav().systemHref(sys, { view: 'settings' }) },
      { label: 'Code repository', icon: 'git-branch', href: nav().systemHref(sys, { view: 'settings', section: 'repository' }) },
      '-',
      { label: S.explorer ? 'Hide files' : 'Show files', icon: 'folder', action: 'shell-toggle-explorer' },
      { label: 'Conversation history', icon: 'history', action: 'conversation-history' }
    ], { label: 'System actions' });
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
      if (ev.defaultPrevented || inField(ev.target) || ev.ctrlKey || ev.metaKey || ev.altKey) return;
      if (k === '/' && !document.querySelector('dialog[open], .c-popover')) { ev.preventDefault(); openSearch(); return; }
      if (k === '?' && !(AIAE.tour && AIAE.tour.isOpen && AIAE.tour.isOpen()) && !document.querySelector('dialog[open]')) { ev.preventDefault(); openShortcuts(); return; }
      if (k === 'Escape') {
        if (document.querySelector('dialog[open], .c-popover, .c-coach')) return;
        var a = document.activeElement;
        if (S.sbOverlay) { ev.preventDefault(); setSidebarOverlay(false); focusLater('[data-action="shell-toggle-sidebar"]'); return; }
        var root = document.querySelector('#app > .s-shell');
        var inAsk = a && a.closest && a.closest('.s-drawer');
        var inEx = a && a.closest && a.closest('.s-explorer');
        if (S.ask && (inAsk || (root && root.getAttribute('data-drawer') === 'overlay'))) { ev.preventDefault(); shell.openAsk(false); return; }
        if (S.explorer && (inEx || (root && root.getAttribute('data-explorer') === 'overlay'))) { ev.preventDefault(); shell.openExplorer(false); }
      }
    });
    document.addEventListener('mousedown', function (ev) {
      if (S.kind !== 'full') return;
      var t = ev.target;
      if (!t || !t.closest || t.closest('#overlays, dialog, .c-popover, .c-coach, .s-tour, .c-toast-stack')) return;
      var root = document.querySelector('#app > .s-shell');
      if (!root) return;
      if (S.sbOverlay && !t.closest('.s-sidebar, [data-action="shell-toggle-sidebar"]')) setSidebarOverlay(false);
      if (S.ask && root.getAttribute('data-drawer') === 'overlay' && !t.closest('.s-drawer, [data-action="shell-toggle-ask"]')) shell.openAsk(false);
      if (S.explorer && root.getAttribute('data-explorer') === 'overlay' && !t.closest('.s-explorer, [data-action="shell-toggle-explorer"]')) shell.openExplorer(false);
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
