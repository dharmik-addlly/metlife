/* AIAE Lead Nurturing — shell.js. Owner: package A3.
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
    sbOverlay: false, explorer: false, ask: false, askTyping: false, askCount: -1,
    coachKey: null, coachTimer: null, viewKey: null, lastCtx: null, mq: []
  };
  shell.state = function () { return { explorer: S.explorer, ask: S.ask, sidebarOverlay: S.sbOverlay, kind: S.kind }; };

  /* ------------------------------------------------------------------ page context helpers */
  function isBare(ctx) {
    var def = ctx.page || {};
    var reg = AIAE.PAGES[ctx.pageKey] || {};
    return def.shell === false || reg.shell === false;
  }
  function pageStage(ctx) { var st = AIAE.stageByPage(ctx.pageKey); return st ? st.key : (ctx.page && ctx.page.stage) || null; }
  function isSystemMode(ctx) { return !!ctx.sys; }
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
    if (def.views && Object.keys(def.views).length) {
      return Object.keys(def.views).map(function (k) {
        var known = base.filter(function (b) { return b.key === k; })[0];
        return { key: k, label: (def.views[k] && def.views[k].label) || (known && known.label) || k };
      });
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
    var st = pageStage(ctx);
    if (st) return st;
    if (ctx.pageKey === 'change') return 'change';
    if (ctx.pageKey === 'system') return 'system';
    return null;
  }
  shell.askStage = askStage;
  function askKey(stage) { return 'ask-' + (stage || 'system'); }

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
          '<aside class="s-explorer" data-region="explorer" aria-label="Files" hidden></aside>' +
          '<div class="s-col">' +
            '<div class="s-sysheader" data-region="sysheader" hidden></div>' +
            '<div class="s-viewtabs" data-region="tabs" hidden></div>' +
            '<main id="main" class="s-main" tabindex="-1" aria-labelledby="s-page-title">' +
              '<div class="s-content"><div data-region="pagehead"></div><div class="s-view" data-region="view"></div></div>' +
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
    var collapsed = !!(ctx.session.prefs && ctx.session.prefs.sidebarCollapsed);
    if (w >= 1280) return { mode: collapsed ? 'rail' : 'full', col: collapsed ? '56' : '248' };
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
  function renderAppbar(ctx) {
    var ws = AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {};
    var count = pending(ctx).length;
    var user = ctx.user || {};
    var sb = sidebarMode(ctx);
    var expanded = sb.mode === 'full' || sb.mode === 'overlay';
    return h`<div class="s-appbar__start">
        <button type="button" class="s-iconbtn" data-action="shell-toggle-sidebar" aria-label="${expanded ? 'Collapse navigation' : 'Expand navigation'}" aria-expanded="${expanded ? 'true' : 'false'}" title="${expanded ? 'Collapse navigation' : 'Expand navigation'}">${icon('panel-left', { size: 20 })}</button>
        <a class="s-brand" href="${href('systems')}" aria-label="AIAE Lead Nurturing, all systems">${raw(MARK)}<span class="s-brand__metlife">MetLife</span><span class="s-brand__divider" aria-hidden="true"></span><span class="s-brand__product">AIAE Lead Nurturing</span></a>
        <button type="button" class="s-ws" data-action="shell-ws-menu" data-tour="workspace-switcher" aria-haspopup="dialog" aria-expanded="false" title="Switch workspace">
          <span class="s-ws__tile" data-market="${ws.market || 'JP'}" aria-hidden="true">${ws.market || 'JP'}</span>
          <span class="s-ws__name"><span class="sr-only">Workspace: </span>${ws.name || 'Choose a workspace'}</span>
          <span class="s-ws__short" aria-hidden="true">${ws.shortName || ws.name || ''}</span>
          ${icon('chevron-down', { size: 16 })}
        </button>
      </div>
      <div class="s-appbar__center">
        <button type="button" class="s-search" data-action="shell-search" aria-haspopup="dialog" aria-expanded="false" aria-keyshortcuts="Control+K" title="Search (Ctrl K)">
          ${icon('search', { size: 16 })}<span class="s-search__ph">Search systems, documents, requirements</span><kbd class="s-search__kbd">Ctrl K</kbd>
        </button>
      </div>
      <div class="s-appbar__end">
        <button type="button" class="s-demo" data-action="shell-demo-info" data-tour="demo-badge" aria-haspopup="dialog" aria-expanded="false" title="About this demo environment">${icon('flask', { size: 14 })}<span class="s-demo__label">Demo environment</span></button>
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
      return h`<li><a class="s-recent" href="${nav().systemHref(sys)}" title="${sys.name}"><span class="s-recent__dot" data-market="${sys.market}" aria-hidden="true"></span><span class="s-recent__name">${sys.shortName || sys.name}</span><span class="s-recent__meta">${inUse ? 'In use' : p.overallPct + '%'}</span></a></li>`;
    });
    return h`<nav class="s-nav" aria-label="Workspace">
        <ul class="s-nav__list">
          ${navItem({ href: href('systems'), icon: 'systems', label: 'Systems', active: pk === 'systems' || pk === 'new-system' })}
          ${navItem({ href: href('approvals'), icon: 'approvals', label: 'Approvals', active: pk === 'approvals', count: count })}
          ${navItem({ href: href('operations'), icon: 'activity', label: 'Monitoring', active: pk === 'operations' })}
        </ul>
        ${recent.length ? h`<div class="s-nav__section"><h2 class="s-nav__heading">Recent systems</h2><ul class="s-nav__list s-nav__list--recent">${recent}</ul></div>` : ''}
      </nav>
      <div class="s-sidebar__foot">
        <ul class="s-nav__list">${navItem({ href: href('workspace'), icon: 'settings', label: 'Workspace settings', active: pk === 'workspace' })}</ul>
        ${collapseButton(ctx)}
      </div>`;
  }
  function collapseButton(ctx) {
    var sb = sidebarMode(ctx);
    if (width() < 1280) return '';
    var collapsed = sb.mode === 'rail';
    return h`<button type="button" class="s-collapse" data-action="shell-toggle-sidebar" aria-label="${collapsed ? 'Expand navigation' : 'Collapse navigation'}" title="${collapsed ? 'Expand navigation' : 'Collapse navigation'}">${icon(collapsed ? 'chevron-right' : 'chevron-left', { size: 16 })}<span class="s-nav__label">Collapse</span></button>`;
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
    if (pageStage(ctx) === st.key) return pageViews(ctx);
    return st.views.slice();
  }
  function railRow(ctx, st, info, prog, running) {
    var sys = ctx.sys;
    var onStage = pageStage(ctx) === st.key;
    var expand = onStage || (!pageStage(ctx) && prog && prog.currentStage === st.key && ctx.pageKey !== 'operations');
    var needs = false;
    try { needs = L().needsYou(sys, st.key, ctx.user); } catch (e) { needs = false; }
    var status = info.status;
    var isRunning = !!running[st.key] && status !== 'done' && status !== 'locked';
    var meta = '';
    if (status === 'invalidated') meta = h`<span class="s-pill s-pill--warning">Needs redo</span>`;
    else if (needs && status !== 'locked') meta = h`<span class="s-pill">Needs you</span>`;
    else if (st.key === 'monitor') meta = '';
    else if (status === 'current' || status === 'available') meta = h`<span class="s-rail__pct${isRunning ? ' is-ai' : ''}">${info.pct || 0}%</span>`;
    var label = stageLabel(st.key, sys);
    var reasonId = 's-rail-why-' + st.key;
    var reason = status === 'locked' ? (info.blockers && info.blockers[0]) || 'Unlocks when the previous stage is approved.' : '';
    var title = status === 'locked' ? label + ': ' + reason
      : st.key === 'monitor' ? label + (L() ? ' · ' + L().stageStatusText(sys, 'monitor', ctx.user) : '')
      : label + ' · ' + (status === 'done' ? 'Done' : status === 'invalidated' ? 'Needs redo' : (isRunning ? 'AIAE is working · ' : '') + (info.pct || 0) + '%');
    var subs = '';
    if (expand && status !== 'locked') {
      var views = stageViewList(ctx, st);
      if (views.length > 1) {
        var best = nav().bestView(sys, st.key);
        var bestIdx = views.map(function (v) { return v.key; }).indexOf(best);
        subs = h`<ol class="s-rail__subs" aria-label="${label} steps">${views.map(function (v, i) {
          var vs = viewStatus(ctx, st.key, v.key, i, info, bestIdx);
          var active = onStage && ctx.view === v.key;
          var dot = vs.status === 'locked' ? icon('lock', { size: 12 }) : vs.status === 'done' ? icon('check', { size: 12 }) : raw('<span class="s-rail__dot" aria-hidden="true"></span>');
          var srs = { done: 'done', current: 'in progress', available: 'not started', locked: 'locked' }[vs.status] || vs.status;
          return h`<li><a class="s-rail__sub" data-status="${vs.status}" href="${href(st.page, { sys: sys.id, view: v.key })}"${raw(active ? ' aria-current="page"' : '')} title="${vs.reason ? v.label + ': ' + vs.reason : v.label}"><span class="s-rail__subicon" aria-hidden="true">${dot}</span><span class="s-rail__sublabel">${v.label}</span><span class="sr-only">, ${srs}</span></a></li>`;
        })}</ol>`;
      }
    }
    var srStatus = status === 'done' ? 'done' : status === 'locked' ? 'locked' : status === 'invalidated' ? 'needs redo' : (needs ? 'needs you, ' : '') + (st.key === 'monitor' ? '' : (info.pct || 0) + '%');
    return h`<li class="s-rail__item" data-status="${isRunning ? 'running' : status}"${raw(onStage ? ' data-active="1"' : '')}${raw(subs ? ' data-expanded="1"' : '')}>
      <a class="s-rail__row" href="${nav().stageHref(sys, st.key)}" title="${title}"${raw(onStage ? ' aria-current="step"' : '')}${raw(status === 'locked' ? ' aria-disabled="true" aria-describedby="' + reasonId + '"' : '')}>
        <span class="s-rail__icon" aria-hidden="true">${railRing(info, isRunning)}</span>
        <span class="s-rail__label">${label}</span>
        <span class="sr-only">, ${srStatus}</span>
        ${meta}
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
    var rows = AIAE.stages.map(function (st) {
      var info = prog.stages[st.key] || safeStage(sys, st.key) || { key: st.key, status: 'locked', pct: 0, blockers: [] };
      info.key = st.key;
      return railRow(ctx, st, info, prog, running);
    });
    var m = AIAE.market(sys.market) || {};
    var statusLine = inUse ? (m.goLiveMode === 'poc' ? 'POC · Version ' + (live || 1) : 'Pilot · Version ' + (live || 1) + ' live') : 'Overall progress';
    var R = ui();
    var onSettings = ctx.pageKey === 'system' && ctx.view === 'settings';
    return h`<a class="s-back" href="${href('systems')}" title="All systems">${icon('arrow-left', { size: 16 })}<span class="s-nav__label">All systems</span></a>
      <a class="s-mini" href="${nav().systemHref(sys, { view: 'overview' })}" title="${sys.name}"${raw(ctx.pageKey === 'system' && ctx.view === 'overview' ? ' aria-current="page"' : '')}>
        <span class="s-mini__ring" aria-hidden="true">${R.progressRing ? R.progressRing(inUse ? 100 : prog.overallPct, { size: 32, tone: inUse ? 'success' : null, valueLabel: inUse ? '' : String(prog.overallPct), checkAtFull: true }) : ''}</span>
        <span class="s-mini__body">
          <span class="s-mini__top">${R.marketTag ? R.marketTag(sys.market) : sys.market}</span>
          <span class="s-mini__name">${sys.name}</span>
          <span class="s-mini__progress"><span>${statusLine}</span>${inUse ? '' : h`<span class="s-mini__pct">${prog.overallPct}%</span>`}</span>
          ${inUse ? '' : (R.progressBar ? R.progressBar(prog.overallPct, { size: 4, label: 'Overall progress', autoTone: false }) : '')}
        </span>
      </a>
      <nav class="s-rail" aria-label="Lifecycle" data-tour="lifecycle-rail">
        <h2 class="s-nav__heading">Lifecycle</h2>
        <ol class="s-rail__list">${rows}</ol>
      </nav>
      <div class="s-sidebar__foot">
        <ul class="s-nav__list">
          <li><button type="button" class="s-nav__item" data-action="shell-toggle-explorer" aria-pressed="${S.explorer ? 'true' : 'false'}" title="Files">${icon('folder', { size: 18 })}<span class="s-nav__label">Files</span><span class="s-nav__meta">${filesCount(sys) || ''}</span></button></li>
          ${navItem({ href: nav().systemHref(sys, { view: 'settings' }), icon: 'settings', label: 'Settings', active: onSettings })}
        </ul>
        ${collapseButton(ctx)}
      </div>`;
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
    if (!sys) return '';
    var R = ui();
    var tags = sysTags(sys);
    var shown = tags.slice(0, 3);
    var more = tags.length - shown.length;           /* fitTags() hides chips that don't fit and updates the count */
    var flowN = arr(sys.flow).length;
    var ss = stageStatus(ctx);
    var onOverview = ctx.pageKey === 'system' && ctx.view === 'overview';
    var nameInner = h`<span class="s-sysheader__nametext">${sys.name}</span>`;
    var files = filesCount(sys);
    return h`<div class="s-sysheader__main">
        ${onOverview ? h`<span class="s-sysheader__name" title="${sys.name}">${nameInner}</span>` : h`<a class="s-sysheader__name" href="${nav().systemHref(sys, { view: 'overview' })}" title="${sys.name} (open system home)">${nameInner}</a>`}
        <div class="s-sysheader__tags">
          ${R.marketTag ? R.marketTag(sys.market) : ''}
          <span class="s-sysheader__chips">${shown.map(function (t) { return R.tag ? R.tag(t) : ''; })}</span>
          ${tags.length ? h`<button type="button" class="s-chipbtn s-sysheader__more" data-action="shell-tags-popover" data-total="${tags.length}" aria-haspopup="dialog" aria-expanded="false" aria-label="Show all ${tags.length} tags" title="All tags"${raw(more > 0 ? '' : ' hidden')}>+${more}</button>` : ''}
          ${flowN ? h`<button type="button" class="s-chipbtn" data-action="shell-flow-popover" aria-haspopup="dialog" aria-expanded="false" title="Show the lead flow">${icon('workflow', { size: 14 })}<span>${flowN}-step flow</span></button>` : ''}
        </div>
      </div>
      <div class="s-sysheader__end">
        <span class="s-stagestat" title="${ss.label}">${R.progressRing ? R.progressRing(ss.pct, { size: 24, tone: ss.tone, icon: ss.icon, spin: ss.spin, showValue: false, label: ss.label }) : ''}<span class="s-stagestat__label" aria-hidden="true"><span class="s-stagestat__name">${ss.name} · </span>${ss.value}</span></span>
        <button type="button" class="s-hbtn" data-action="shell-toggle-explorer" data-tour="explorer" aria-pressed="${S.explorer ? 'true' : 'false'}" aria-controls="s-explorer" title="Files: your inputs, what AIAE created and conversations">${icon('folder', { size: 16 })}<span class="s-hbtn__label">Files</span>${files ? h`<span class="s-hbtn__count">${files}</span>` : ''}</button>
        <button type="button" class="s-hbtn s-hbtn--ai" data-action="shell-toggle-ask" data-tour="ask-aiae" aria-pressed="${S.ask ? 'true' : 'false'}" aria-controls="s-ask" title="Ask AIAE about this stage">${icon('bot', { size: 16 })}<span class="s-hbtn__label">Ask AIAE</span></button>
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
  function renderTabs(ctx) {
    if (!wantsTabs(ctx)) return '';
    var views = pageViews(ctx);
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
        key: v.key, label: v.label, href: href(ctx.pageKey, Object.assign({}, keep, { view: v.key })),
        locked: vs.status === 'locked', icon: vs.status === 'done' && v.key !== ctx.view ? 'check-circle' : null,
        description: vs.reason ? v.label + ': ' + vs.reason : null, data: { status: vs.status }
      };
    });
    var label = st ? stageLabel(st.key, ctx.sys) + ' steps' : (AIAE.PAGES[ctx.pageKey] || {}).title || 'Views';
    return h`<div class="s-viewtabs__inner">${ui().tabs ? ui().tabs({ id: 's-viewtabs', items: items, active: ctx.view, label: label, flush: true }) : ''}</div>`;
  }

  /* ------------------------------------------------------------------ page header + view */
  function stageLock(ctx) {
    var def = ctx.page || {};
    var key = pageStage(ctx);
    if (def.stageLock === false || !ctx.sys || !key || ctx.sim) return null;
    var info = safeStage(ctx.sys, key);
    if (!info || info.status !== 'locked') return null;
    var prog = safeProgress(ctx.sys);
    var cur = prog ? prog.currentStage : null;
    return {
      title: stageLabel(key, ctx.sys) + ' is locked',
      reason: (info.blockers && info.blockers[0]) || 'It unlocks when the previous stage is approved.',
      href: cur && cur !== key ? nav().stageHref(ctx.sys, cur) : nav().systemHref(ctx.sys, { view: 'overview' }),
      hrefLabel: cur && cur !== key ? 'Go to ' + stageLabel(cur, ctx.sys) : 'Open system home'
    };
  }
  function renderPageHead(ctx) {
    var def = ctx.page || {}, v = viewDef(ctx);
    if (def.header === false || (v && v.header === false)) return '';
    var title = call(v && v.title, [ctx], null) || call(def.title, [ctx, ctx.view], null) || AIAE.routeTitle(ctx.pageKey, ctx.view, ctx.sys);
    var sub = call(v && v.subtitle, [ctx], null) || call(def.subtitle, [ctx, ctx.view], null);
    var actions = call(v && v.headerActions, [ctx], null) || call(def.headerActions, [ctx, ctx.view], null);
    var key = pageStage(ctx);
    var eyebrow = def.eyebrow !== undefined ? call(def.eyebrow, [ctx, ctx.view], def.eyebrow) : null;
    if (eyebrow === null && key && ctx.sys) {
      var st = AIAE.stage(key);
      var idx = AIAE.stages.indexOf(st);
      eyebrow = key === 'monitor' ? stageLabel(key, ctx.sys) : 'Stage ' + (idx + 1) + ' of ' + (AIAE.stages.length - 1) + ' · ' + stageLabel(key, ctx.sys);
    }
    return h`<header class="s-pagehead">
      <div class="s-pagehead__text">
        ${eyebrow ? h`<p class="s-pagehead__eyebrow">${eyebrow}</p>` : ''}
        <h1 class="s-pagehead__title" id="s-page-title">${title}</h1>
        ${sub ? h`<p class="s-pagehead__sub">${sub}</p>` : ''}
      </div>
      ${actions ? h`<div class="s-pagehead__actions">${actions}</div>` : ''}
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
        if (isBare(ctx)) out = h`<div class="s-bareph"><p class="s-bareph__brand">${raw(MARK)}<span>AIAE Lead Nurturing</span></p>${out}</div>`;
      }
      return out === undefined || out === null ? '' : out;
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
    { kind: 'context-summary', title: 'Context summary', stage: 'context', view: 'documents', icon: 'file-text' },
    { kind: 'source-register', title: 'Source register', stage: 'context', view: 'documents', icon: 'table' },
    { kind: 'journey-map', title: 'Lead journey map', stage: 'context', view: 'documents', icon: 'route' },
    { kind: 'requirements', title: 'Requirements', stage: 'requirements', view: 'review', icon: 'list-check' },
    { kind: 'data-mapping', title: 'Data mapping', stage: 'data', view: 'mapping', icon: 'arrow-right-left' },
    { kind: 'database-design', title: 'Database design', stage: 'data', view: 'model', icon: 'database' },
    { kind: 'architecture', title: 'Architecture diagram', stage: 'design', view: 'architecture', icon: 'systems' },
    { kind: 'prototype', title: 'HTML prototype', stage: 'design', view: 'prototype', icon: 'smartphone' },
    { kind: 'build-plan', title: 'Build plan', stage: 'plan', view: 'plan', icon: 'plan' },
    { kind: 'test-scenarios', title: 'Test scenarios', stage: 'plan', view: 'tests', icon: 'flask' },
    { kind: 'evidence-report', title: 'Evidence report', stage: 'test', view: 'evidence', icon: 'shield-check' }
  ];
  var ART_STATUS = { drafting: 'drafting', draft: 'ai-draft', approved: 'approved', 'needs-input': 'needs-review', stale: 'invalidated' };
  function explorerSection(id, title, count, body, open) {
    return h`<details class="s-exsec" data-sec="${id}"${raw(open ? ' open' : '')}><summary class="s-exsec__head"><span class="s-exsec__chev" aria-hidden="true">${icon('chevron-right', { size: 14 })}</span><span class="s-exsec__title">${title}</span>${count !== null && count !== undefined ? h`<span class="s-exsec__count">${count}</span>` : ''}</summary><div class="s-exsec__body">${body}</div></details>`;
  }
  function exRow(o) {
    var inner = h`<span class="s-exrow__icon" aria-hidden="true">${icon(o.icon || 'file', { size: 16 })}</span><span class="s-exrow__text"><span class="s-exrow__title">${o.title}</span>${o.meta ? h`<span class="s-exrow__meta">${o.meta}</span>` : ''}</span>${o.end || ''}`;
    var cls = 's-exrow' + (o.muted ? ' is-muted' : '') + (o.ai ? ' is-ai' : '');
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
      var meta = st === 'unreadable' ? "Couldn't read" : st === 'reading' || st === 'queued' ? 'Reading…' : (s.factsFound ? U.plural(s.factsFound, 'fact') + ' found' : (s.kind || 'Document'));
      return exRow({ icon: R.fileIcon ? R.fileIcon(s.name) : 'file', title: s.name || 'Document', meta: meta, href: href('context', { sys: sys.id, view: 'analysis' }), end: st === 'reading' ? raw('<span class="c-spinner c-spinner--ai" aria-hidden="true"></span>') : '' });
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
      ${setup.length ? h`<p class="s-exsec__label">Lead nurturing setup</p><ul class="s-exlist">${setup}</ul>` : ''}`;
    /* Created by AIAE */
    var arts = arr(sys.artifacts).slice().sort(function (a, b) { return (a.createdAt || 0) - (b.createdAt || 0); });
    var have = {};
    arts.forEach(function (a) { have[a.kind] = true; have[a.id] = true; });
    var artRows = arts.map(function (a) {
      var plan = ARTIFACT_PLAN.filter(function (p) { return p.kind === a.kind; })[0] || {};
      var st = ART_STATUS[a.status] || a.status || 'ai-draft';
      var meta = 'Version ' + (a.version || 1) + (a.approvedBy ? ' · Approved by ' + personName(a.approvedBy) : (a.createdAt ? ' · ' + U.relTime(a.createdAt) : ''));
      return exRow({ icon: plan.icon || 'sparkles', title: a.title, meta: meta, ai: true, href: a.href || href(AIAE.stage(a.stage || plan.stage || 'context').page, { sys: sys.id, view: plan.view }), end: R.statusChip ? R.statusChip(st) : '' });
    });
    /* Upcoming = planned documents of stages that are not finished yet (finished stages list what they really created). */
    var upcoming = ARTIFACT_PLAN.filter(function (p) {
      if (have[p.kind]) return false;
      var si = safeStage(sys, p.stage);
      return !si || si.status !== 'done';
    });
    var upRows = upcoming.map(function (p, i) {
      return exRow({ icon: p.icon, title: (i === 0 ? 'Next: ' : '') + p.title, meta: 'Created in ' + stageLabel(p.stage, sys), muted: true, tip: p.title + ' appears here when AIAE creates it' });
    });
    var createdBody = h`${artRows.length ? h`<ul class="s-exlist">${artRows}</ul>` : h`<p class="s-exempty">Nothing yet. AIAE adds each document here as it creates it.</p>`}${upRows.length ? h`<p class="s-exsec__label">Coming next</p><ul class="s-exlist">${upRows}</ul>` : ''}`;
    /* Conversations */
    var sessions = arr(sys.sessions).slice().sort(function (a, b) { return (b.startedAt || 0) - (a.startedAt || 0); });
    var sesRows = sessions.map(function (s) {
      var st = s.stage && AIAE.stage(s.stage);
      var isAsk = String(s.id || '').indexOf('ses-ask-') === 0;
      var target = st ? href(st.page, Object.assign({ sys: sys.id, view: s.view || undefined }, isAsk ? { ask: '1' } : {})) : nav().systemHref(sys, isAsk ? { ask: '1' } : {});
      var meta = [st ? stageLabel(st.key, sys) : null, s.startedAt ? U.fmtDate(s.startedAt, mk) : null, s.messageCount ? U.plural(s.messageCount, 'message') : null].filter(Boolean).join(' · ');
      return exRow({ icon: 'chat', title: s.title || 'Conversation with AIAE', meta: s.outcome ? meta + ' · ' + s.outcome : meta, href: target });
    });
    var convBody = sesRows.length ? h`<ul class="s-exlist">${sesRows}</ul>` : h`<p class="s-exempty">No conversations yet. They appear here when you chat with AIAE.</p>`;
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
    if (runs && runs.length) {
      var files = arr(sys.build.files);
      var codeRows = files.slice(0, 12).map(function (f) {
        var name = typeof f === 'string' ? f : (f.path || f.name || 'file');
        return exRow({ icon: 'file-code', title: name.split('/').pop(), meta: name, href: href('build', { sys: sys.id, view: 'changes', tab: 'code', file: name }) });
      });
      if (!codeRows.length) codeRows = [exRow({ icon: 'code', title: 'Review what changed', meta: U.plural((sys.metrics && sys.metrics.filesChanged) || 0, 'file') + ' changed', href: href('build', { sys: sys.id, view: 'changes' }) })];
      codeSec = explorerSection('code', 'Code', files.length || null, h`<ul class="s-exlist">${codeRows}</ul>`, false);
    }
    return h`<div class="s-explorer__head" id="s-explorer">
        <div><h2 class="s-explorer__title">Files</h2><p class="s-explorer__sub">${sys.shortName || sys.name}</p></div>
        <button type="button" class="s-iconbtn" data-action="shell-close-explorer" aria-label="Close files" title="Close (Esc)">${icon('x', { size: 18 })}</button>
      </div>
      <div class="s-explorer__body" data-preserve-scroll="explorer">
        ${explorerSection('inputs', 'Your inputs', sources.length, inputsBody, true)}
        ${explorerSection('created', 'Created by AIAE', upcoming.length ? arts.length + ' of ' + (arts.length + upcoming.length) : arts.length, createdBody, true)}
        ${explorerSection('conversations', 'Conversations', sessions.length, convBody, true)}
        ${explorerSection('decisions', 'Decisions', decisions.length, decBody, false)}
        ${codeSec}
      </div>`;
  }

  /* ------------------------------------------------------------------ Ask AIAE drawer */
  function askMessages(ctx, stage) { return (ctx.sys && ctx.sys.threads && arr(ctx.sys.threads[askKey(stage)])) || []; }
  function renderAsk(ctx) {
    var sys = ctx.sys;
    if (!sys || !S.ask) return '';
    var chat = AIAE.chat || {};
    var stage = askStage(ctx);
    var reg = (AIAE.registry.assistant || {})[stage] || {};
    var msgs = askMessages(ctx, stage);
    var about = stage === 'system' ? 'System home' : stage === 'change' ? 'Change' : stageLabel(stage, sys);
    var greeting = chat.greeting ? chat.greeting(ctx, stage) : 'Ask me about this stage.';
    var chips = arr(reg.chips).slice(0, 4);
    var thread = '';
    var greetMsg = { id: 's-greet', role: 'assistant', text: greeting, chips: chips };
    if (!msgs.length) thread = chat.message ? h`<div class="c-chat" aria-label="Conversation with AIAE">${chat.message(ctx, greetMsg, { showChips: true, chipAction: 'shell-ask-chip', stageKey: stage })}</div>` : '';
    else if (chat.thread) {
      thread = h`<div class="s-ask__greet">${chat.message(ctx, { id: 's-greet', role: 'assistant', text: greeting }, {})}</div>${chat.thread(ctx, { stageKey: stage, messages: msgs, chipAction: 'shell-ask-chip', typing: S.askTyping, label: 'Conversation with AIAE' })}`;
    }
    return h`<div class="s-ask" id="s-ask">
      <div class="s-ask__head">
        ${ui().avatar ? ui().avatar('ai', { size: 28 }) : ''}
        <div class="s-ask__headtext"><h2 class="s-ask__title">Ask AIAE</h2><p class="s-ask__sub">About ${about} · ${sys.shortName || sys.name}</p></div>
        <button type="button" class="s-iconbtn" data-action="shell-close-ask" aria-label="Close Ask AIAE" title="Close (Esc)">${icon('x', { size: 18 })}</button>
      </div>
      <div class="s-ask__body" data-preserve-scroll="ask">${thread}</div>
      <div class="s-ask__foot">
        ${chat.composer ? chat.composer({ id: 's-ask-input', action: 'shell-ask-send', stageKey: stage, placeholder: 'Ask about ' + about.toLowerCase() + '…', hint: false, label: 'Message AIAE' }) : ''}
        <p class="s-ask__note">${icon('info', { size: 12 })}<span>AIAE answers from this system's documents and decisions. It never approves anything.</span></p>
      </div>
    </div>`;
  }
  function askSend(ctx, stage, text) {
    var t = String(text || '').trim();
    if (!t || !ctx.sys || !AIAE.chat) return;
    var sysId = ctx.sys.id, key = askKey(stage);
    var reply = AIAE.chat.reply(ctx, stage, t);
    var sesStage = AIAE.stage(stage) ? stage : null;
    function bump(sys, n) {
      var lc = L();
      if (!lc || !lc.startSession) return;
      var ses = lc.startSession(sys, { id: 'ses-ask-' + (stage || 'system'), title: 'Ask AIAE: ' + clip(t, 52), stage: sesStage, view: ctx.view || null });
      lc.updateSession(sys, ses.id, { messageCount: n });
    }
    ctx.store.commit('Ask AIAE', function (st) {
      var sys = st.systems[sysId];
      if (!sys) return;
      sys.threads = sys.threads || {};
      var list = sys.threads[key] = sys.threads[key] || [];
      list.push({ id: U.uid('m'), at: U.now(), role: 'user', text: t });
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
      if (!ctx.sys) { S.explorer = false; S.ask = false; }
      setRegion('appbar', renderAppbar(ctx), false);
      setRegion('sidebar', renderSidebar(ctx), false);
      setRegion('sysheader', renderSysHeader(ctx));
      setRegion('tabs', renderTabs(ctx));
      setRegion('pagehead', renderPageHead(ctx), false);
      setRegion('explorer', renderExplorer(ctx));
      setRegion('drawer', renderAsk(ctx));
      var viewKey = ctx.pageKey + '|' + (ctx.view || '');
      if (S.viewKey !== viewKey) { S.cache.view = null; S.viewKey = viewKey; }
      var replaced = setRegion('view', renderViewBody(ctx), false);
      mountView(ctx, replaced);
      applyFrameAttrs(ctx);
      afterRender(ctx);
    }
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
    fitTags();
    watchTags();
    if (S.ask && ctx.sys) {
      var n = askMessages(ctx, askStage(ctx)).length + (S.askTyping ? 1 : 0);
      if (n !== S.askCount) {
        S.askCount = n;
        var body = document.querySelector('.s-ask__body');
        if (body) body.scrollTop = body.scrollHeight;
      }
    }
  }
  shell.mount = function (ctx) {
    ctx = ctx || AIAE.ctx();
    installGlobal();
    var p = ctx.session.prefs || {};
    var w = width();
    S.explorer = !!(ctx.sys && p.explorerOpen && w >= 1280);
    S.ask = !!(ctx.sys && p.askOpen && w >= 1440);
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
  shell.openAsk = function (on) {
    var ctx = AIAE.ctx();
    if (!ctx.sys) return;
    S.ask = on === undefined ? true : !!on;
    if (S.ask) { S.explorer = false; S.askCount = -1; }
    savePrefs();
    rerenderNow();
    AIAE.bus.emit('shell:drawer', { name: 'ask', open: S.ask });
    if (S.ask) focusLater('#s-ask-input');
    else focusLater('.s-sysheader [data-action="shell-toggle-ask"]');
  };
  shell.toggleAsk = function () { shell.openAsk(!S.ask); };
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
        meta: inUse ? 'In use · Monitoring' : stageLabel(p.currentStage, sys) + ' · ' + p.overallPct + '% complete',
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
        out.push({ kind: 'doc', icon: 'file-text', title: name, meta: (sys.shortName || sys.name) + ' · Context package', href: href('context', { sys: sys.id, view: 'documents', doc: d.id }), text: name + ' ' + (d.purpose || '') });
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
    var idx = searchIndex(ctx);
    var terms = String(q || '').toLowerCase().trim().split(/\s+/).filter(Boolean);
    var hits = terms.length ? idx.filter(function (r) { var t = (r.text + ' ' + r.title).toLowerCase(); return terms.every(function (x) { return t.indexOf(x) !== -1; }); }) : idx.filter(function (r) { return r.kind === 'system'; });
    var ws = AIAE.workspace(ctx.session.workspaceId) || {};
    if (!hits.length) {
      return h`<div class="s-sr__empty">${icon('search', { size: 20 })}<p><strong>No results${q ? h` for "${q}"` : ''}</strong></p><p>Search covers systems, AIAE documents and requirements in ${ws.name || 'this workspace'}.</p></div>`;
    }
    var groups = [['system', terms.length ? 'Systems' : 'Systems in this workspace'], ['doc', 'AIAE documents'], ['req', 'Requirements']];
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
      <div class="s-searchpop__field">${icon('search', { size: 16 })}<label class="sr-only" for="s-search-input">Search ${ws.name || 'this workspace'}</label><input id="s-search-input" class="s-searchpop__input" type="search" autocomplete="off" spellcheck="false" placeholder="Search ${ws.name || 'this workspace'}"><kbd>Esc</kbd></div>
      <div class="s-searchpop__results" aria-live="polite">${searchResults(ctx, '')}</div>
      <p class="s-searchpop__foot">Only systems in ${ws.name || 'this workspace'} are searched. Switch workspace to search the other region.</p>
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
      { label: 'Sign in with MetLife SSO', ok: !!s.signedIn, detail: 'Your MetLife account. No separate password.' },
      { label: 'Choose your workspace', ok: !!s.signedIn && !!s.workspaceId, detail: 'One department in one region.', href: href('index', { view: 'workspace' }) },
      { label: 'Create your first lead nurturing system', ok: !!sys, detail: 'Pick a type, add what you have and connect a repository.', href: href('new-system', { step: 'start' }) },
      { label: 'Check what AIAE understood from your documents', ok: ms('context', 'analysisDone'), detail: 'Verified facts, conflicts and what is still missing.', href: sys ? href('context', { sys: sys.id, view: 'analysis' }) : null },
      { label: "Answer AIAE's questions", ok: ms('context', 'questionsResolved'), detail: 'One question at a time; skip anything you are unsure about.', href: sys ? href('context', { sys: sys.id, view: 'questions' }) : null },
      { label: 'Get your first approval', ok: anyGate, detail: 'A named person approves each stage in the decision bar.', href: sys ? nav().systemHref(sys, { view: 'overview' }) : null }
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
      <div class="s-gloss__search">${icon('search', { size: 16 })}<label class="sr-only" for="s-gloss-q">Filter the glossary</label><input id="s-gloss-q" type="search" class="s-gloss__input" placeholder="Filter terms" autocomplete="off"></div>
      ${groups.map(function (gr) {
        return h`<section class="s-gloss__group" data-group><h3 class="s-gloss__h">${gr}</h3><dl class="s-gloss__list">${items.filter(function (g) { return (g.group || 'Other') === gr; }).map(function (g) {
          return h`<div class="s-gloss__item" data-term="${(g.term + ' ' + g.plain).toLowerCase()}"><dt>${g.term}</dt><dd>${g.plain}</dd></div>`;
        })}</dl></section>`;
      })}
      <p class="s-gloss__none" hidden>No matching terms.</p>
    </div>`;
    R.sheet.open({
      title: 'Glossary', description: 'Plain-language meanings of the words used in AIAE Lead Nurturing.', body: body, width: 480,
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
    if (width() >= 1280) {
      AIAE.store.commit('Toggle navigation', function (st) { st.session.prefs = st.session.prefs || {}; st.session.prefs.sidebarCollapsed = !st.session.prefs.sidebarCollapsed; });
    } else setSidebarOverlay(!S.sbOverlay);
  };
  SA['shell-ws-menu'] = function (ctx, el) {
    var cur = ctx.session.workspaceId;
    var wss = Object.keys(AIAE.registry.workspaces).map(function (id) { return AIAE.workspace(id); });
    var model = AIAE.model || {};
    var content = h`<div class="s-wspop">
      <p class="c-popover__title">Switch workspace</p>
      <p class="s-wspop__hint">Each workspace is one department in one region. Japan and India data, rules and approvers never mix.</p>
      <ul class="s-wspop__list">${wss.map(function (ws) {
        var n = systemsHere({ state: ctx.state, session: { workspaceId: ws.id } }).length;
        var role = model.primaryRoleLabel ? model.primaryRoleLabel(ctx.user, ws.id) : '';
        var isCur = ws.id === cur;
        return h`<li><button type="button" class="s-wsitem" data-action="shell-switch-ws" data-ws="${ws.id}"${raw(isCur ? ' aria-current="true"' : '')}>
          <span class="s-ws__tile" data-market="${ws.market}" aria-hidden="true">${ws.market}</span>
          <span class="s-wsitem__text"><span class="s-wsitem__name">${ws.name}</span><span class="s-wsitem__meta">${role} · ${U.plural(n, 'system')}</span><span class="s-wsitem__meta">${ws.instance}</span></span>
          ${isCur ? h`<span class="s-wsitem__check">${icon('check', { size: 16 })}<span class="sr-only">Current workspace</span></span>` : ''}
        </button></li>`;
      })}</ul>
      <div class="c-popover__foot"><a class="c-link-btn" href="${href('workspace')}">${icon('settings', { size: 14 })}<span>Workspace settings</span></a></div>
    </div>`;
    pop(el, content, { pad: false, className: 's-pop s-pop--ws', label: 'Switch workspace', focusFirst: true });
  };
  SA['shell-switch-ws'] = function (ctx, el) {
    var id = el.dataset.ws;
    var ws = AIAE.workspace(id);
    if (!ws || id === ctx.session.workspaceId) return;
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    wsInterstitial(ws);
    setTimeout(function () {
      AIAE.store.commit('Switch workspace', function (st) { st.session.workspaceId = id; });
      nav().go('systems', { ws: id });
    }, reduce ? 300 : 600);
  };
  SA['shell-search'] = function (ctx, el) { openSearch(el); };
  SA['shell-demo-info'] = function (ctx, el) {
    pop(el, h`<div class="s-demopop"><p class="c-popover__title">${icon('flask', { size: 14 })} Demo environment</p><p>Sample data only. Nothing connects to MetLife systems or customers.</p><ul class="s-demopop__list"><li>People are fictional sample personas with role labels.</li><li>AI agents and approvals are simulated in this browser.</li><li>Times are shown in Japan (JST) or India (IST) time.</li></ul><div class="c-popover__foot">${ui().button({ label: 'Reset demo data', icon: 'refresh', variant: 'tertiary', size: 'sm', action: 'reset-demo' })}</div></div>`, { label: 'About the demo environment', placement: 'bottom-end', className: 's-pop' });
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
    AIAE.store.commit('Sign out', function (st) { st.session.signedIn = false; if (st.session.tour) st.session.tour.active = false; });
    nav().go('index', { view: 'sign-in', sim: 'signedout' });
  };
  SA['shell-toggle-explorer'] = function () { if (S.sbOverlay) S.sbOverlay = false; shell.toggleExplorer(); };
  SA['shell-close-explorer'] = function () { shell.openExplorer(false); };
  SA['shell-toggle-ask'] = function () { shell.toggleAsk(); };
  SA['shell-close-ask'] = function () { shell.openAsk(false); };
  SA['shell-ask-chip'] = function (ctx, el) { askSend(ctx, el.getAttribute('data-stage') || askStage(ctx), el.getAttribute('data-value')); };
  SF['shell-ask-send'] = function (ctx, form, data) { askSend(ctx, form.getAttribute('data-stage') || askStage(ctx), data && data.message); };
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
    pop(el, h`<div class="s-flowpop"><p class="c-popover__title">Lead flow · ${arr(sys.flow).length} steps</p><p class="s-flowpop__sub">How one lead moves through ${sys.shortName || 'this system'}, from sign-up to handoff.</p>${ui().flowStrip(sys.flow, { size: 'md' })}
      ${dataInfo && dataInfo.status !== 'locked' ? h`<div class="c-popover__foot"><a class="c-link-btn" href="${href('data', { sys: sys.id, view: 'flow' })}"><span>See the lead flow in detail</span>${icon('arrow-right', { size: 14 })}</a></div>` : ''}</div>`, { label: 'Lead flow', className: 's-pop s-pop--flow' });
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
      { label: S.ask ? 'Close Ask AIAE' : 'Ask AIAE', icon: 'bot', action: 'shell-toggle-ask' }
    ], { label: 'System actions' });
  };

  /* ------------------------------------------------------------------ global listeners */
  var installed = false;
  function installGlobal() {
    if (installed) return;
    installed = true;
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
      if (ctx.sys && key !== 'system') actions.push(R.button({ label: 'Open system home', variant: 'secondary', icon: 'home', href: ctx.nav.systemHref(ctx.sys, { view: 'overview' }) }));
      else if (!ctx.sys && key !== 'systems') actions.push(R.button({ label: 'Open lead nurturing systems', variant: 'secondary', icon: 'systems', href: ctx.nav.href('systems', {}) }));
      var empty = R.emptyState({
        illustration: opts.illustration || 'documents', boxed: opts.shell !== false, headingLevel: opts.shell === false ? 1 : 2,
        title: (key === 'index' ? 'Sign in' : label) + ' is being built',
        body: 'This screen arrives in the next build step. Use the navigation or the demo tour to look around.',
        actions: actions
      });
      if (opts.shell !== false) return empty;
      return h`<div class="s-bareph"><p class="s-bareph__brand">${raw(MARK)}<span>AIAE Lead Nurturing</span></p>${empty}</div>`;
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
