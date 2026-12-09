/* AIAE Lead Management — tour.js. Owner: package A3.
 * The presenter's Demo tour (design_implementation.md §6): a floating "Demo tour" pill (bottom-right, every page),
 * a non-modal panel (chapters, narration, presenter notes, product-owner feedback tags, Prev/Next,
 * restart, first-time view, reset, spotlight toggle) and a spotlight around [data-tour="<highlight>"].
 *
 *   AIAE.tour.init(ctx)          called by core boot after the shell mounted (core already applied ?at=, ?ws=, ?firstrun=)
 *   AIAE.tour.goto(i) / next() / prev() / restart() / open() / close() / toggle() / isOpen()
 *   AIAE.tour.activeStep()       {id, highlight:'[data-tour="key"]'} | null
 *   AIAE.tour.activeTarget()     {id, key, onPage, found} | null
 *   AIAE.tour.missingTargets()   [] or ['T18: [data-tour="question-card"]'] for selftest (placeholder pages are skipped)
 * Steps: AIAE.registry.tourSteps = [{id, chapter, track:['full'], oldScreens:[n], page, params:{}, title,
 *   narration, notes:[], feedback:[], highlight:'key', open?:'explorer'|'ask', actions?:[{label, run, data}]}].
 * The panel never covers the spotlighted section (FEEDBACK_ROUND3 §8): it docks to the corner of the screen that does not
 * overlap the highlight (data-dock="br|bl|tr|tl"), and shrinks to a compact view (title + controls) when no corner is
 * free. The presenter can also collapse or expand it (session.tour.size 'auto' | 'mini' | 'full').
 * State lives in session.tour {active, index, stepId, track, open, spot, size} and in the URL (?tour=<index>&tourId=<id>&demo=1).
 * The stable step ID keeps saved tour positions aligned when steps are inserted. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var tour = AIAE.tour = AIAE.tour || {};
  var A = AIAE.actions = AIAE.actions || {};

  var T = { inited: false, root: null, spot: null, missing: null, found: false, observer: null, raf: 0, timer: 0, scrolledFor: null };

  function ui() { return AIAE.ui || {}; }
  function icon(n, o) { return ui().icon ? ui().icon(n, o) : raw(''); }
  function steps() { return (AIAE.registry && AIAE.registry.tourSteps) || []; }
  function ctx() { try { return AIAE.ctx(); } catch (e) { return { params: {}, pageKey: null }; } }
  /* Step text is written once and shows the market on screen: {persona}, {market} and {caseSummary} are filled from the project the
   * viewer is in, so the narration never names Japan while an India project is open (or the reverse). */
  var PERSONA = { JP: 'Aiko', IN: 'Priya' };
  function marketCode(c) {
    var sel = null; try { sel = selectedSys(c); } catch (e) { sel = null; }
    var obj = (sel && sel.obj) || (c && c.sys) || null;
    if (obj && obj.market) return obj.market;
    if (c && c.ws && c.ws.market) return c.ws.market;
    var id = (sel && sel.id) || (c && c.params && c.params.tsys) || '';
    return /^in-/.test(id) ? 'IN' : 'JP';
  }
  function caseSummary(c) {
    var RM = AIAE.requirementsModel, sys = (c && c.sys) || null;
    if (!RM || !sys) return 'Each tile lists the proposed cases for one requirement.';
    var latest = RM.latestCaseVersion && RM.latestCaseVersion(sys);
    var groups = latest && latest.groups ? latest.groups : RM.draftCaseGroups(sys);
    if (!groups.length) return 'Each tile lists the proposed cases for one requirement.';
    var counts = groups.map(function (g) { return { sc: g.scenarios.length, cs: g.scenarios.reduce(function (n, x) { return n + x.cases.length; }, 0) }; });
    var total = counts.reduce(function (n, x) { return n + x.cs; }, 0);
    var types = RM.CASE_TYPES.length;
    var uniform = counts.every(function (x) { return x.sc === counts[0].sc && x.cs === counts[0].cs; });
    return uniform
      ? 'Each tile is one requirement: AIAE proposes ' + counts[0].sc + ' scenarios for it and runs every scenario through ' + types + ' case types, so the tile lists ' + counts[0].cs + ' proposed cases. ' + total + ' across ' + U.plural(groups.length, 'requirement') + '.'
      : 'Each tile is one requirement: AIAE proposes scenarios for it and runs every scenario through ' + types + ' case types, so each tile shows its own scenario and case count. ' + total + ' proposed cases across ' + U.plural(groups.length, 'requirement') + '.';
  }
  function sourceSummary(c) {
    var DM = AIAE.dataDesignModel, sys = (c && c.sys) || null;
    var list = DM && DM.sourceList && sys ? DM.sourceList(sys) : [];
    if (!list.length) return 'Each tile is a candidate source or destination.';
    var names = list.map(function (s) { return s.name || s.title || s.id; });
    var last = names.length > 1 ? ' and ' + names[names.length - 1] : '';
    return 'This project lists ' + list.length + ' candidate records (sources, destinations and reference data): ' + (names.length > 1 ? names.slice(0, -1).join(', ') : names[0]) + last + '.';
  }
  function L(text) {
    if (typeof text !== 'string' || text.indexOf('{') === -1) return text;
    var c = ctx(), code = marketCode(c), m = AIAE.market(code) || {};
    return text.replace(/\{persona\}/g, PERSONA[code] || 'Aiko').replace(/\{market\}/g, m.name || (code === 'IN' ? 'India' : 'Japan'))
      .replace(/\{sourceSummary\}/g, function () { return sourceSummary(c); })
      .replace(/\{caseSummary\}/g, function () { return caseSummary(c); })
      .replace(/ ?\{channelNote\}/g, code === 'IN' ? ' The India prototype also includes WhatsApp and SMS template previews.' : '');
  }
  function session() { var st = AIAE.store && AIAE.store.get && AIAE.store.get(); return st ? st.session : null; }
  function tstate() {
    var s = session();
    if (!s) return { active: false, index: 0, track: 'full', open: false, spot: true };
    s.tour = s.tour || {};
    var t = s.tour;
    if (t.stepId) { var saved = steps().findIndex(function (x) { return x.id === t.stepId; }); if (saved !== -1) t.index = saved;else { t.index=0;t.stepId=null;t.active=false; } }
    if (typeof t.index !== 'number' || !steps()[t.index]) t.index = 0;
    if (!AIAE.tourTracks.some(function (item) { return item.key === t.track; })) t.track = 'full';
    if (t.spot === undefined) t.spot = true;
    if (t.size !== 'mini' && t.size !== 'full') t.size = 'auto';
    return t;
  }
  function save() { if (AIAE.store && AIAE.store.persist) AIAE.store.persist(); }
  function pageKey(p) { return String(p || 'index').replace(/^.*\//, '').replace(/\.html$/, ''); }
  function indexForId(id) { return steps().findIndex(function (s) { return s.id === id; }); }
  // Audience ownership also applies when exploring outside the floating guide.
  tour.audience = function (c) {
    if (!c && (!AIAE.store || !AIAE.store.get())) return 'full';
    c = c || ctx();
    var track = (c.params || {}).track || (c.session && c.session.tour || {}).track;
    return AIAE.tourTracks.some(function (item) { return item.key === track; }) ? track : 'full';
  };
  function audienceSteps(c) { return AIAE.tourStepsFor(tour.audience(c), marketCode(c)); }
  function screenMatches(s, page, p) {
    if (pageKey(s.page) !== pageKey(page)) return false;
    return ['view', 'step', 'kind', 'jpScreen', 'screen', 'handoff'].every(function (key) {
      var value = p[key];
      if (page === 'context' && key === 'view' && (value === 'questions' || value === 'clarify')) value = 'conversation';
      return !value || value === (s.params || {})[key];
    });
  }
  tour.allows = function (page, p, c) {
    c = c || ctx(); p = p || {};
    if (tour.audience(c) === 'full' || page === 'index' || page === 'systems') return true;
    return audienceSteps(c).some(function (s) { return screenMatches(s, page, p); });
  };
  tour.allowsHref = function (href, c) {
    var url = new URL(href, window.location.href), page = pageKey(url.pathname);
    if (url.origin !== window.location.origin || !/\.html$/.test(url.pathname) ||
        !AIAE.PAGES[page] && !AIAE.stageByPage(page)) return true;
    return tour.allows(page, Object.fromEntries(url.searchParams), c);
  };
  tour.allowsArtifact = function (kind, c) {
    var track = tour.audience(c);
    var reference = steps().find(function (s) { return s.id === 'HANDOVER-' + kind; });
    return track === 'full' || !!(reference && reference.audiences.indexOf(track) !== -1);
  };
  tour.entry = function (page, p, c) {
    c = c || ctx(); p = p || {};
    var list = audienceSteps(c);
    return list.find(function (s) { return screenMatches(s, page, p); }) ||
      list.find(function (s) { return s.page === page; }) ||
      list.find(function (s) { return s.params && s.params.sys; }) || list[0];
  };
  tour.entryParams = function (s, c) {
    return Object.assign({}, stepParams(s, c), { track:tour.audience(c), tour:steps().indexOf(s), tourId:s.id, preview:'1', freeze:'1' });
  };
  tour.guard = function (c) {
    var route = Object.assign({}, c.params);
    if (c.pageKey === 'new-system') route.step = c.view;
    else route.view = c.view;
    if (tour.allows(c.pageKey, route, c)) return false;
    var s = tour.entry(c.pageKey, c.params, c);
    window.location.replace(AIAE.nav.href(s.page, tour.entryParams(s, c)));
    return true;
  };
  tour.filterNavigation = function (c) {
    document.querySelectorAll('[data-audience-hidden]').forEach(function (el) {
      el.hidden = false; el.style.display = el.dataset.audienceHidden; delete el.dataset.audienceHidden;
    });
    if (tour.audience(c) === 'full') return;
    function hide(el) {
      if (el.hidden) return;
      el.dataset.audienceHidden = el.style.display;
      el.hidden = true; el.style.display = 'none';
    }
    document.querySelectorAll('a[href]').forEach(function (el) {
      if (!tour.allowsHref(el.href, c)) hide(el);
    });
    document.querySelectorAll('[data-action="jp-go"], [data-action="pp-go"], [data-action="la-go"]').forEach(function (el) {
      if (!tour.allows('prototype', el.dataset.action === 'jp-go' ? {jpScreen:el.dataset.screen} : {screen:el.dataset.screen}, c)) hide(el);
    });
    document.querySelectorAll('[data-action="jp-pick"] option, [data-action="proto-switch-screen"] option').forEach(function (el) {
      if (!tour.allows('prototype', el.parentElement.dataset.action === 'jp-pick' ? {jpScreen:el.value} : {screen:el.value}, c)) el.remove();
    });
  };
  /* The tour stays in the project the viewer chose: the project on screen, else the one carried in the tour link (pages such as the
   * approvals inbox have no project), else the sample project of the selected workspace's market. Step defaults are only a last resort. */
  var SAMPLE_BY_MARKET = { JP: 'jp-newsletter', IN: 'in-lead-nurturing' };
  function selectedSys(c) {
    c = c || ctx();
    if (c.sys) return { id: c.sys.id, ws: c.sys.workspaceId, obj: c.sys };
    var ws = c.ws || null, carried = c.params && c.params.tsys;
    if (carried && ws) return { id: carried, ws: ws.id, obj: AIAE.store && AIAE.store.sys ? AIAE.store.sys(carried) : null };
    if (ws && SAMPLE_BY_MARKET[ws.market]) return { id: SAMPLE_BY_MARKET[ws.market], ws: ws.id, obj: null };
    return null;
  }
  // Tour checkpoints belong to the selected project; step defaults are only a fallback.
  function stepParams(s, c) {
    var p = Object.assign({}, s.params || {}), sel = selectedSys(c);
    if (p.sys && sel) {
      p.sys = sel.id;
      p.ws = sel.ws;
      var sysObj = sel.obj;
      if(s.page==='prototype'&&sysObj&&AIAE.design)p.v=AIAE.design.latest(sysObj)||p.v;
      if (s.page === 'prototype' && p.screen === 'message-templates' && sysObj && sysObj.market !== 'IN') p.screen = 'signup';
      if (p.view === 'mapping' && p.item && AIAE.dataDesignModel && sysObj) {
        var maps = AIAE.dataDesignModel.mappingMaps(sysObj);
        if (!maps.some(function (m) { return m.id === p.item; })) {
          var mapping = maps.find(function (m) { return /^consent\./.test(m.to); }) || maps[0];
          p.item = mapping ? mapping.id : null;
        }
      }
    } else if (p.ws) {
      var w = (sel && sel.ws) || (c.ws && c.ws.id);
      if (w) p.ws = w;
    }
    if (sel && !p.sys) p.tsys = sel.id;
    return p;
  }
  function trackList(track) { return AIAE.tourStepsFor(track||tstate().track,marketCode(ctx())).map(function(s){return steps().indexOf(s);}).filter(function(i){return i!==-1;}); }
  function step() {
    var t = tstate(), s = t.active && !T.choosing ? steps()[t.index] || null : null;
    return s && s.highlightByTrack && s.highlightByTrack[t.track] ? Object.assign({}, s, {highlight:s.highlightByTrack[t.track]}) : s;
  }
  function stepFrom(i, dir) {
    var list=trackList(),position=list.indexOf(i);return position<0?-1:list[position+dir]===undefined?-1:list[position+dir];
  }
  function inField(el) {
    if (!el || el === document.body) return false;
    var t = el.tagName;
    return t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT' || el.isContentEditable;
  }
  function onStepPage(s, c) {
    if (!s || !c) return false;
    c = c || ctx();
    if (pageKey(s.page) !== c.pageKey) return false;
    var p = stepParams(s, c);
    if (p.view && c.view && p.view !== c.view) return false;
    if (p.step && c.view && p.step !== c.view) return false;
    if (p.sys && !(c.sys && c.sys.id === p.sys)) return false;
    if(p.jpScreen&&p.jpScreen!==((c.params||{}).jpScreen||'login'))return false;
    if(p.s1Step&&p.s1Step!==(c.params||{}).s1Step)return false;
    if(p.kind&&p.kind!==(c.params||{}).kind)return false;
    if(p.handoff&&p.handoff!==(c.params||{}).handoff)return false;
    return true;
  }
  function oldLabel(s) {
    var o = s.oldScreens || [];
    if (!o.length) return 'New screen';
    return (o.length === 1 ? 'Old screen ' : 'Old screens ') + o.join(', ');
  }
  function findTarget(key) {
    if (!key) return null;
    var list;
    try { list = document.querySelectorAll('[data-tour="' + key + '"]'); } catch (e) { return null; }
    for (var i = 0; i < list.length; i++) {
      if (T.root && T.root.contains(list[i]) && key !== 'team-handoff') continue;
      var r = list[i].getBoundingClientRect();
      if (r.width > 0 && r.height > 0) return list[i];
    }
    return list[0] || null;
  }
  function chapters() {
    var out = [];
    trackList().forEach(function (i) {
      var c = steps()[i].chapter || 'Tour';
      var last = out[out.length - 1];
      if (!last || last.name !== c) out.push({ name: c, first: i, count: 1 });
      else last.count++;
    });
    return out;
  }

  /* ------------------------------------------------------------------ navigation */
  tour.viewPreviewHref = function (ctx, page, view) {
    if (!ctx.sys) return null;
    var index = steps().findIndex(function (s,i) { return trackList().indexOf(i)!==-1&&pageKey(s.page) === pageKey(page) && s.params && s.params.view === view && s.intro; });
    if (index < 0) return null;
    var s = steps()[index], active = ctx.params.tourId || ctx.params.tour !== undefined;
    return AIAE.nav.href(page, Object.assign({}, stepParams(s, ctx), {sys:ctx.sys.id, track:tstate().track, preview:'1', freeze:'1', tour:active?index:null, tourId:active?s.id:null}));
  };
  tour.stagePreviewHref = function (ctx, stageKey) {
    var stage = typeof stageKey === 'object' && stageKey ? stageKey : AIAE.stage(stageKey);
    if (!stage || !ctx.sys) return null;
    var list = steps();
    var index = list.findIndex(function (step,i) { return trackList().indexOf(i)!==-1&&pageKey(step.page) === stage.page && step.params && step.params.at; });
    if (index === -1) return null;
    var step = list[index];
    var params = Object.assign({}, stepParams(step, ctx), { sys: ctx.sys.id, track:tstate().track, tour: index, tourId: step.id, preview: '1', freeze: '1', demo: '1', atsys: null, phase: null });
    return AIAE.nav.href(stage.page, params);
  };
  function keepParams(c) {
    var out = {};
    var drop = ['reset', 'firstrun', 'returning', 'at', 'atsys', 'u', 'ws', 'tour', 'tourId', 'demo', 'track'];
    Object.keys(c.params || {}).forEach(function (k) { if (drop.indexOf(k) === -1) out[k] = c.params[k]; });
    return out;
  }
  tour.goto = function (i) {
    var list=trackList();if(list.indexOf(i)===-1)i=list.find(function(index){return index>=i;})||list[0];
    var s = steps()[i];
    if (!s) return;
    stopHandoff();
    T.choosing = false;
    var dialog = document.querySelector('dialog[open]');
    if (dialog) { dialog.addEventListener('close',schedulePlace,{once:true}); ui().modal.close(); }
    var t = tstate();
    t.active = true; t.index = i; t.stepId = s.id; t.open = true;
    save();
    var params = Object.assign({ s1Step:null }, stepParams(s, ctx()), { tour: i, tourId: s.id, walkthrough:t.track, demo: '1', preview: '1', freeze: '1' });
    // All stops belong to this application. Keep sample edits while moving through the guide.
    AIAE.nav.setView('app', params);
    render();
    locate(true);
    focusPanel();
  };
  tour.next = function (submitted) {
    var t = tstate();
    if (!t.active) { tour.choose(); return; }
    if(t.track==='stakeholder' && submitted!==true){
      var forms={'JP-CUSTOMER-INTENT':'customer','JP-CUSTOMER-HANDOFF':'customer-handoff','JP-CUSTOMER-INBOX':'customer-outcome'};
      var kind=forms[step()?.id], form=kind && document.querySelector('main form[data-kind="'+kind+'"]');
      if(form){
        form.requestSubmit();
        if(kind==='customer-outcome')AIAE.productLoading.idle().then(function(){
          if(step()?.id==='JP-CUSTOMER-INBOX' && !document.querySelector('main form[data-kind="customer-outcome"]'))tour.next(true);
        });
        return;
      }
    }
    var n = stepFrom(t.index, 1);
    if (n === -1) { if (ui().toast) ui().toast({ tone: 'success', text: 'That was the last step of the demo tour.' }); return; }
    if (steps()[n].afterApproval) {
      var approval = steps()[n];
      if (ctx().pageKey !== approval.page) { tour.goto(indexForId(approval.approvalStep)); return; }
      var approve = document.querySelector('main [data-action="' + approval.approvalAction + '"]');
      if (approve) { if (!approve.disabled) AIAE.runAction(approval.approvalAction, approve); return; }
      var gate = ctx().sys && ctx().sys.gates[steps()[n].afterApproval];
      if (!gate || gate.status !== 'approved') return;
    }
    if (t.track === 's1') {
      if(!AIAE.japanPrototype.validateS1(step()))return;
      var replay=AIAE.japanPrototype.state(ctx()).s1Replay;
      if (replay && step().practice.last) {
        var alternate=T.root.querySelector('[data-s1-alternate]')?.checked;
        var destination=alternate && replay.alternateId || replay.nextId;
        n=indexForId('JP-S1-'+destination);
        AIAE.japanS1Tour.resumeFrom(destination);
      }
    }
    tour.goto(n);
  };
  tour.afterApproval = function (gate) {
    var s = step();
    if (!s || pageKey(s.page) !== ctx().pageKey) return false;
    var next = trackList().find(function (i) { return steps()[i].afterApproval === gate && steps()[i].page === s.page; });
    if (next === undefined) return false;
    tour.goto(next);
    return true;
  };
  tour.prev = function () {
    var t = tstate();
    if (!t.active) return;
    var n = stepFrom(t.index, -1);
    if (t.track==='s1' && n!==-1 && steps()[n].branch) n=stepFrom(n,-1);
    if (n !== -1) tour.goto(n);
  };
  tour.restart = function () { if (!tstate().active) { tour.choose(); return; } var first = trackList()[0]; if (first !== undefined) { if (tstate().track === 's1') AIAE.japanS1Tour.resumeFrom('origin'); tour.goto(first); } };
  tour.setTrack = function (value, fromStart) {
    if (!AIAE.tourTracks.some(function (item) { return item.key === value; })) return;
    var t = tstate(), wasActive = t.active;
    t.track = value;
    var url = new URL(window.location.href);
    url.searchParams.set('walkthrough', value);
    window.history.replaceState(null, '', url.href);
    var list = trackList(value), next = fromStart ? list[0] : list.indexOf(t.index) !== -1 ? t.index : list.find(function (i) { return i >= t.index; });
    save();
    if (wasActive || fromStart) { tour.goto(next === undefined ? list[0] : next); return; }
    AIAE.rerender(); render();
  };
  tour.choose = function () {
    var t = tstate(), c = ctx(), wasReplay = ['s1','stakeholder'].includes(t.track) && c.params.demo==='1';
    t.active = false;
    t.open = T.choosing = true;
    if (c.params.demo === '1') {
      var params = { demo:null, tour:null, tourId:null, s1Step:null };
      if (wasReplay) Object.assign(params,{ jpScreen:'dashboard', id:null });
      AIAE.nav.setView(null, params);
    }
    save();
    render();
    placeSpot();
    focusPanel();
  };
  tour.isOpen = function () { var t = tstate(); return !!t.open; };
  tour.open = function () {
    var t = tstate();
    if (!t.active) { tour.choose(); return; }
    if (['s1','stakeholder'].includes(t.track)) { tour.goto(t.index); return; }
    t.open = true;
    save();
    if (onStepPage(step(), ctx())) AIAE.nav.setView(null, { demo: '1' });
    render();
    if (step() && step().openAction) applyStepDrawers(ctx());
    locate(true);
    showHandoff();
    focusPanel();
  };
  tour.close = function () {
    stopHandoff();
    var t = tstate();
    t.open = false;
    T.choosing = false;
    save();
    var params = t.active ? { demo:null } : { demo:null, tour:null, tourId:null };
    if (['s1','stakeholder'].includes(t.track)) Object.assign(params,{ jpScreen:'dashboard', id:null, s1Step:null });
    AIAE.nav.setView(null, params);
    render();
    placeSpot();
    var pill = T.root && T.root.querySelector('.s-tour__pill');
    if (pill) pill.focus();
  };
  tour.toggle = function () { if (tour.isOpen()) tour.close(); else tour.open(); };
  function focusPanel() { setTimeout(function () { var el = T.root?.querySelector('#s-tour-title'); if (el) { try { el.focus({ preventScroll: true }); } catch (e) { el.focus(); } } }, 30); }
  function resetDemo() { tour.restart(); }
  function firstTime() {
    var c = ctx(), t = tstate();
    var p = Object.assign(keepParams(c), { firstrun:'1',preview:'1',freeze:'1' });
    p.walkthrough=t.track;
    if (t.active) { p.tour = t.index; p.tourId = steps()[t.index] && steps()[t.index].id; }
    if (t.open) p.demo = '1';
    AIAE.nav.go(c.pageKey || 'systems', p);
  }

  /* ------------------------------------------------------------------ spotlight */
  /* Docking: keep the current corner while it is clear of the highlight; otherwise move to the corner that overlaps it
   * least. If even that corner overlaps, the panel switches to its compact view (unless the presenter expanded it). */
  function intersect(a, b) {
    var w = Math.min(a.right, b.right) - Math.max(a.left, b.left), hh = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return w > 0 && hh > 0 ? w * hh : 0;
  }
  function dockRect(corner, size) {
    var vw = document.documentElement.clientWidth, vh = window.innerHeight, m = 16, pill = 44;
    var top = (parseInt(getComputedStyle(document.documentElement).getPropertyValue('--appbar-h'), 10) || 48) + m;
    var bottomGap = document.body.getAttribute('data-s-gatebar') === '1' ? 76 : 0;
    var x = corner.charAt(1) === 'r' ? vw - m - size.w : m;
    var y = corner.charAt(0) === 'b' ? vh - m - bottomGap - pill - size.h : top + pill;
    return { left: x, top: y, right: x + size.w, bottom: y + size.h };
  }
  function applyMini() {
    if (!T.root) return;
    var t = tstate();
    var mini = !!step() && !step().handoff && (t.size === 'mini' || (t.size !== 'full' && !!T.autoMini));
    if ((T.root.getAttribute('data-mini') === '1') === mini) return;
    T.root.setAttribute('data-mini', mini ? '1' : '0');
    var btn = T.root.querySelector('[data-action="tour-size"]');
    if (btn) render();   /* refresh the collapse / expand button */
  }
  function dock(r) {
    if (!T.root || T.root.hasAttribute('data-positioned')) return;
    var panel = T.root.querySelector('.s-tour__panel');
    var cur = T.root.getAttribute('data-dock') || 'br';
    if (panel && T.root.getAttribute('data-mini') !== '1') T.fullH = panel.offsetHeight;
    if (!r || !panel) { T.autoMini = false; applyMini(); return; }
    var size = { w: panel.offsetWidth || 360, h: T.fullH || panel.offsetHeight || 320 };
    var best = cur, bestArea = intersect(dockRect(cur, size), r);
    if (bestArea > 0) {
      ['br', 'bl', 'tr', 'tl'].forEach(function (c) { var a = intersect(dockRect(c, size), r); if (a < bestArea) { best = c; bestArea = a; } });
    }
    if (step() && step().open === 'request-changes' && window.innerWidth <= 1023) best = 'tr';
    if (best !== cur) T.root.setAttribute('data-dock', best);
    T.autoMini = bestArea > 0;
    applyMini();
  }
  function placeSpot() {
    T.raf = 0;
    if (!T.spot) return;
    var t = tstate(), s = step();
    if (s && s.handoff) { T.spot.hidden = true; T.autoMini = false; applyMini(); return; }
    var onPage = !document.querySelector('dialog[open]')&&t.active && t.open && s && s.highlight && onStepPage(s, ctx());
    var target = onPage ? findTarget(s.highlight) : null;
    var tr = target ? target.getBoundingClientRect() : null;
    dock(tr && tr.width > 0 && tr.height > 0 ? tr : null);
    if (tr && s.track.includes('s1') && !T.root.hasAttribute('data-positioned')) {
      var xCenter=tr.left+tr.width/2, yCenter=tr.top+tr.height/2;
      if (T.root.contains(document.elementFromPoint(xCenter,yCenter))) {
        var corner=T.root.getAttribute('data-dock')||'br';
        T.root.setAttribute('data-dock',(corner[0]==='b'?'t':'b')+corner[1]);
      }
    }
    var show = onPage && t.spot !== false;
    var el = show ? target : null;
    var r = el ? tr : null;
    if (!r || r.width < 1 || r.height < 1) { T.spot.hidden = true; return; }
    var pad = el.classList.contains('jp-content') ? -6 : 6;
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var x = Math.max(4, r.left - pad), y = Math.max(4, r.top - pad);
    var w = Math.min(vw - 4, r.right + pad) - x, hh = Math.min(vh - 4, r.bottom + pad) - y;
    if (w < 8 || hh < 8) { T.spot.hidden = true; return; }
    T.spot.style.setProperty('--x', Math.round(x) + 'px');
    T.spot.style.setProperty('--y', Math.round(y) + 'px');
    T.spot.style.setProperty('--w', Math.round(w) + 'px');
    T.spot.style.setProperty('--h', Math.round(hh) + 'px');
    T.spot.hidden = false;
  }
  function schedulePlace() { if (!T.raf) T.raf = (window.requestAnimationFrame || setTimeout)(placeSpot); }
  function stopObserver() { if (T.observer) { T.observer.disconnect(); T.observer = null; } clearTimeout(T.timer); }
  function scrollToTarget(el) {
    // Wait for page mounts before calling this, then reveal the target immediately.
    // Smooth scrolling races page restoration and supporting-panel mounts.
    var top = 8;
    document.querySelectorAll('.s-appbar, .s-sysheader, .s-viewtabs, .s-subhead').forEach(function (header) {
      var r = header.getBoundingClientRect();
      if (r.width && r.height && r.top >= 0 && r.top < window.innerHeight / 2) top = Math.max(top, r.bottom + 12);
    });
    var r = el.getBoundingClientRect();
    var revealThrough = el.classList.contains('jp-content') ? r.top : r.bottom;
    if (r.top >= top && revealThrough <= window.innerHeight - 80) return;
    try { el.scrollIntoView({ block: 'start', behavior: 'instant' }); } catch (e) { el.scrollIntoView(); }
    // The supporting drawer scrolls independently of the page's sticky header.
    if (!el.closest('.p-design-support-drawer')) {
      r = el.getBoundingClientRect();
      window.scrollBy({ top: r.top - top, behavior: 'instant' });
    }
  }

  function locate(scroll) {
    stopObserver();
    var s = step(), t = tstate();
    T.found = false;
    var before = T.missing;
    T.missing = null;
    if (s && s.handoff) { T.found = onStepPage(s, ctx()); schedulePlace(); return; }
    if (!s || !s.highlight || !onStepPage(s, ctx())) { schedulePlace(); if (before) render(); return; }
    var done = function (el) {
      stopObserver();
      T.found = true; T.missing = null;
      if (scroll && t.open && T.scrolledFor !== el) {
        T.scrolledFor = el;
        requestAnimationFrame(function () { requestAnimationFrame(function () {
          if (step() && step().id === s.id) {
            var current = findTarget(s.highlight);
            if (!current) return;
            if(t.track==='stakeholder' && window.matchMedia('(max-width:640px)').matches){
              current.scrollIntoView({block:'start',behavior:'instant'});
              window.scrollBy({top:current.getBoundingClientRect().top-68,behavior:'instant'});
            }else if (s.track.includes('s1') || t.track==='stakeholder') current.scrollIntoView({block:'center',behavior:'instant'});
            else scrollToTarget(current);
            schedulePlace();
          }
        }); });
      }
      schedulePlace();
      if (before) render();
    };
    var el = findTarget(s.highlight);
    if (el) { done(el); return; }
    var until = Date.now() + 2000;
    var check = function () {
      var e = findTarget(s.highlight);
      if (e) { done(e); return; }
      if (Date.now() >= until) { stopObserver(); T.missing = s.highlight; render(); placeSpot(); }
    };
    if (window.MutationObserver) {
      T.observer = new MutationObserver(check);
      T.observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-tour', 'hidden'] });
    }
    T.timer = setTimeout(check, 2050);
  }

  /* Handoff progress is a transient demo animation, never project execution state. */
  function stopHandoff() {
    var run = T.handoffRun;
    T.handoffRun = null;
    if (!run) return;
    clearTimeout(run.timer);
    if (run.popup) run.popup.close();
  }
  function showHandoff() {
    var s = step(), t = tstate();
    if (!s || !s.handoff || !t.open || !onStepPage(s, ctx()) || T.handoffRun) return;
    if (s.afterApproval && (!ctx().sys || ctx().sys.gates[s.afterApproval].status !== 'approved')) {
      tour.goto(indexForId(s.approvalStep));
      return;
    }
    var run = T.handoffRun = { id: s.id, track: t.track, timer: 0 };
    run.popup = ui().modal.open({
      title: L(s.title), size: 'md', maximizable: false,
      body: h`<div class="s-tour__handoff" data-tour="team-handoff" tabindex="0" aria-label="Other teams working with AIAE">
        <p class="s-tour__narration">${L(s.narration)}</p>
        ${s.work.map(function (work) { return h`<section class="s-tour__box" data-handoff-stage>
          ${ui().progressBar(0, {showLabel:true, label:work.label, tone:'ai', valueText:work.team+' and AIAE: Waiting, 0%'})}
          <p class="s-tour__meta">${work.team} + AIAE · <span data-handoff-status aria-live="polite">Waiting</span></p>
        </section>`; })}
        <p class="s-tour__meta">The tour continues automatically when all stages are complete.</p>
      </div>`,
      secondary: 'Pause tour', footNote: 'Demo progress · Saved project work is unchanged.'
    });
    var rows = run.popup.el.querySelectorAll('[data-handoff-stage]');
    function current() { return T.handoffRun === run && tstate().open && tstate().track === run.track && step() && step().id === run.id && onStepPage(s, ctx()); }
    function start(index) {
      if (!current()) { if (T.handoffRun === run) stopHandoff(); return; }
      var row = rows[index], bar = row.querySelector('[role="progressbar"]'), started = performance.now();
      row.querySelector('[data-handoff-status]').textContent = 'In progress';
      function tick() {
        if (!current()) { if (T.handoffRun === run) stopHandoff(); return; }
        var pct = Math.min(100, Math.floor((performance.now() - started) / 20));
        bar.style.setProperty('--pct', pct + '%');
        bar.setAttribute('aria-valuenow', pct);
        bar.setAttribute('aria-valuetext', s.work[index].team + ' and AIAE: ' + (pct === 100 ? 'Complete' : 'In progress') + ', ' + pct + '%');
        row.querySelector('.c-progress-field__value').textContent = pct + '%';
        if (pct < 100) { run.timer = setTimeout(tick, 50); return; }
        bar.dataset.tone = 'success';
        row.querySelector('[data-handoff-status]').textContent = 'Complete';
        run.timer = setTimeout(function () {
          if (!current()) { if (T.handoffRun === run) stopHandoff(); return; }
          if (index + 1 < rows.length) start(index + 1);
          else { stopHandoff(); tour.next(); }
        }, index + 1 < rows.length ? 350 : 600);
      }
      tick();
    }
    run.popup.then(function () {
      if (T.handoffRun !== run) return;
      clearTimeout(run.timer);
      T.handoffRun = null;
      tour.close();
    });
    run.timer = setTimeout(function () { start(0); }, 300);
  }

  /* ------------------------------------------------------------------ panel */
  function enableTourMovement(root) {
    var drag = null, suppressClick = false;

    // Fractions of the available travel keep both the panel and the pill on screen
    // when a step changes height, the tour closes, or the device rotates.
    function position(left, top) {
      var xRange = document.documentElement.clientWidth - root.offsetWidth;
      var yRange = window.innerHeight - root.offsetHeight;
      function percent(value, range) {
        return (range > 0 ? Math.max(0, Math.min(1, value / range)) * 100 : 0) + '%';
      }
      root.style.setProperty('--tour-x', percent(left, xRange));
      root.style.setProperty('--tour-y', percent(top, yRange));
      root.setAttribute('data-positioned', '');
    }

    root.addEventListener('pointerdown', function (ev) {
      if (!ev.isPrimary || ev.button !== 0) return;
      suppressClick = false;
      var handle = ev.target.closest('.s-tour__pill,.s-tour__head');
      if (!handle || (handle.matches('.s-tour__head') && ev.target.closest('button'))) return;
      var rect = root.getBoundingClientRect();
      drag = { id:ev.pointerId, x:ev.clientX, y:ev.clientY, left:rect.left, top:rect.top };
    });
    document.addEventListener('pointermove', function (ev) {
      if (!drag || drag.id !== ev.pointerId) return;
      var dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
      if (!root.hasAttribute('data-dragging')) {
        if (Math.hypot(dx, dy) < 6) return;
        root.setPointerCapture(ev.pointerId);
        root.setAttribute('data-dragging', '');
      }
      position(drag.left + dx, drag.top + dy);
    });
    function endDrag(ev) {
      if (!drag || drag.id !== ev.pointerId) return;
      suppressClick = ev.type === 'pointerup' && root.hasAttribute('data-dragging');
      root.removeAttribute('data-dragging');
      drag = null;
    }
    ['pointerup','pointercancel'].forEach(function (type) {
      document.addEventListener(type, endDrag);
    });
    root.addEventListener('click', function (ev) {
      if (!suppressClick || !ev.detail) return;
      suppressClick = false;
      ev.preventDefault();
      ev.stopImmediatePropagation();
    }, true);
    root.addEventListener('keydown', function (ev) {
      if (!ev.target.matches('.s-tour__pill')) return;
      var offsets = { ArrowLeft:[-24,0], ArrowRight:[24,0], ArrowUp:[0,-24], ArrowDown:[0,24] };
      var offset = offsets[ev.key];
      if (offset) {
        var rect = root.getBoundingClientRect();
        position(rect.left + offset[0], rect.top + offset[1]);
      } else if (ev.key === 'Home') {
        root.removeAttribute('data-positioned');
        root.dataset.dock = 'br';
        schedulePlace();
      } else return;
      ev.preventDefault();
      ev.stopPropagation();
    });
  }

  function render() {
    if (!T.root) return;
    var t = tstate(), s = step(), c = ctx();
    var list = trackList();
    var pos = s ? list.indexOf(t.index) : -1;
    var R = ui(),trackDef=AIAE.tourTracks.find(function(item){return item.key===t.track;});
    var hadFocus = T.root.contains(document.activeElement) ? (document.activeElement.getAttribute('data-action') || document.activeElement.id || null) : null;
    T.root.dataset.track=t.track;
    T.root.setAttribute('data-open', t.open ? '1' : '0');
    Array.prototype.forEach.call(document.querySelectorAll('.s-tour-mobile'), function (button) {
      button.setAttribute('aria-expanded', t.open ? 'true' : 'false');
      button.setAttribute('aria-label', t.open ? 'Close demo tour' : 'Open demo tour');
      button.setAttribute('title', t.open ? 'Close demo tour' : 'Demo tour');
    });
    if (!T.root.getAttribute('data-dock')) T.root.setAttribute('data-dock', 'br');
    var miniNow = t.size === 'mini' || (t.size !== 'full' && !!T.autoMini);
    var pillStep = s ? (pos >= 0 ? (pos + 1) + ' / ' + list.length : 'Step ' + (t.index + 1)) : '';
    var pill = h`<button type="button" class="s-tour__pill" data-action="tour-toggle" aria-expanded="${t.open ? 'true' : 'false'}" aria-controls="s-tour-panel" title="${t.open ? 'Hide the demo tour panel' : 'Show the demo tour'} (Alt+Shift+T). Drag or use the arrow keys to move. Home restores automatic placement.">${icon('play', { size: 16 })}<span>${s ? trackDef.label : 'Demo Tour'}</span>${pillStep ? h`<span class="s-tour__pillstep">${pillStep}</span>` : ''}</button>`;
    var panel = h`<div id="s-tour-panel" hidden></div>`;
    if (t.open && !(s && s.handoff)) {
      var chs = chapters();
      var curChapter = s ? (s.chapter || 'Tour') : null;
      var controls = h`<div class="s-tour__controls">
        <label class="sr-only" for="s-tour-chapter">Jump to a chapter</label>
        <select id="s-tour-chapter" class="c-select s-tour__select" data-action="tour-chapter">
          ${s ? '' : h`<option value="" selected>Jump to a chapter…</option>`}
          ${chs.map(function (ch, i) { return h`<option value="${ch.first}"${raw(ch.name === curChapter ? ' selected' : '')}>${i + 1}. ${ch.name} (${U.plural(ch.count, 'step')})</option>`; })}
        </select>
      </div>`;
      var body;
      if (!s) {
        body = h`<div class="s-tour__body">
          <h2 class="s-tour__title" id="s-tour-title" tabindex="-1">Explore Lead Management</h2>
          <p class="s-tour__narration">Learn the application step by step, from the first enquiry to customer follow-up.</p>
          <div class="s-tour__choices" data-tour-choices>${AIAE.tourTracks.map(function (item) {
            return h`<button type="button" class="s-tour__choice" data-action="tour-start" data-track="${item.key}" aria-labelledby="${'tour-choice-title-'+item.key}" aria-describedby="${'tour-choice-desc-'+item.key}"><strong id="${'tour-choice-title-'+item.key}">${item.label}</strong><span id="${'tour-choice-desc-'+item.key}">${item.description}</span>${icon('arrow-right',{size:16})}</button>`;
          })}</div>
        </div>`;
      } else {
        var here = onStepPage(s, c);
        var replay = here && t.track === 's1' ? AIAE.japanPrototype.state(c).s1Replay : null;
        var demoActs = (s.actions || []).map(function (a, i) { return R.button({ label: a.label, variant: 'secondary', size: 'sm', icon: a.icon || 'user-check', action: 'tour-run', data: { index: i } }); });
        body = h`<div class="s-tour__body">
          <p class="s-tour__meta"><span>${s.chapter || 'Tour'}</span><span aria-hidden="true">·</span><span>${s.practice ? 'Stage '+s.practice.position+' of '+s.practice.total+' · '+({navigate:'Navigate',inspect:'Inspect',fill:'Enter details',action:'Take action'}[s.practice.kind]) : replay?.branch ? 'Alternate case' : 'Sample walkthrough'}</span></p>
          <h2 class="s-tour__title" id="s-tour-title" tabindex="-1">${L(s.title)}</h2>
          <p class="s-tour__narration">${L(s.narrationByTrack&&s.narrationByTrack[t.track]||s.narration)}${replay?.nextId && s.practice?.last ? h`<br><strong>Next</strong> ${replay.branch?'Resume the main journey. ':''}${replay.nextAction} · ${replay.nextAgent}` : ''}</p>${s.explore&&here?h`<div>${R.button({label:'Explore this step',variant:'secondary',size:'sm',icon:'maximize',action:'tour-explore'})}</div>`:''}
          ${here ? '' : h`<div class="s-tour__away"><span>This step is on another screen: <strong>${AIAE.routeTitle(pageKey(s.page), (s.params || {}).view || (s.params || {}).step, null)}</strong>.</span><div>${R.button({ label: 'Open this step', variant: 'primary', size: 'sm', iconRight: 'arrow-right', action: 'tour-open-step' })}</div></div>`}
          ${c.params.presenter === '1' && (s.notes || []).length ? h`<div class="s-tour__box"><p class="s-tour__label">Presenter notes</p><ul class="s-tour__notes">${s.notes.map(function (n) { return h`<li>${L(n)}</li>`; })}</ul></div>` : ''}
          ${c.params.presenter === '1' && (s.feedback || []).length ? h`<div><p class="s-tour__label">Feedback this answers</p><div class="s-tour__feedback">${s.feedback.map(function (f) { return h`<span class="s-tour__fb">${icon('check', { size: 12 })}<span>${f}</span></span>`; })}</div></div>` : ''}
          ${c.params.presenter === '1' && demoActs.length ? h`<div><p class="s-tour__label">Demo controls</p><div class="s-tour__demo">${demoActs}</div></div>` : ''}
          ${here && T.missing ? h`<p class="s-tour__missing">${icon('info', { size: 12 })}<span>The highlighted area is not on this screen yet, so the spotlight is off for this step.</span></p>` : ''}
        </div>`;
      }
      if (replay?.alternateId && s.practice?.last) controls=h`${controls}<label class="s-tour__label"><input type="checkbox" data-s1-alternate> Include alternate case on Next: ${replay.alternateLabel}</label>`;
      var prevIdx = s ? stepFrom(t.index, -1) : -1;
      var nextIdx = s ? stepFrom(t.index, 1) : (list[0] !== undefined ? list[0] : -1);
      var pct = s && pos >= 0 ? Math.round((pos + 1) / list.length * 100) : 0;
      var foot = h`<div class="s-tour__foot">
        ${R.button({ label: 'Back', variant: 'secondary', size: 'sm', icon: 'arrow-left', action: 'tour-prev', disabled: prevIdx === -1, disabledReason: s ? 'This is the first step of the tour.' : 'Start the tour first.' })}
        <div class="s-tour__progress"><div class="s-tour__bar" role="progressbar" aria-label="Tour progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" style="--pct:${pct}%"><span></span></div><span class="s-tour__ptext">${s ? 'Step ' + (pos + 1) + ' of ' + list.length : U.plural(list.length, 'step')}</span></div>
        ${R.button({ label: s ? (nextIdx === -1 ? 'Finish' : 'Next') : 'Start the tour', variant: 'primary', size: 'sm', iconRight: nextIdx === -1 && s ? 'check' : 'arrow-right', action: s && nextIdx === -1 ? 'tour-close' : 'tour-next', data:s && nextIdx === -1 ? {finish:'1'} : {} })}
      </div>`;
      panel = h`<section class="s-tour__panel" id="s-tour-panel" role="dialog" aria-modal="false" aria-labelledby="s-tour-title">
        <div class="s-tour__head" title="Drag to move the tour panel">
          <p class="s-tour__brand">${icon('play', { size: 16 })}<span>${s ? trackDef.label : 'Demo Tour'}</span>${s && pos >= 0 ? h`<span class="s-tour__count">· ${pos + 1} of ${list.length}</span>` : ''}</p>
          ${s && !s.handoff ? h`<button type="button" class="s-iconbtn" data-action="tour-size" aria-pressed="${miniNow ? 'true' : 'false'}" aria-label="${miniNow ? 'Show the full tour panel' : 'Make the tour panel smaller'}" title="${miniNow ? 'Expand' : 'Collapse'}">${icon(miniNow ? 'maximize' : 'minimize', { size: 16 })}</button>` : ''}
          ${s ? h`<button type="button" class="s-iconbtn" data-action="tour-menu" aria-haspopup="menu" aria-expanded="false" aria-label="Tour options" title="Tour options">${icon('more-horizontal', { size: 18 })}</button>` : ''}
          <button type="button" class="s-iconbtn" data-action="tour-close" aria-label="Hide the demo tour panel" title="Hide (Esc)">${icon('x', { size: 18 })}</button>
        </div>
        ${body}${s ? h`<div class="s-tour__chapters">${controls}</div>${foot}` : ''}
      </section>`;
    }
    T.root.dataset.readable = s ? '1' : '0';
    T.root.innerHTML = String(h`${panel}${pill}`);
    applyMini();
    if (hadFocus) {
      var back = T.root.querySelector('[data-action="' + hadFocus + '"]') || T.root.querySelector('#' + hadFocus);
      if (back) { try { back.focus({ preventScroll: true }); } catch (e) { back.focus(); } }
    }
  }

  /* ------------------------------------------------------------------ actions */
  A['tour-choose'] = function () { tour.choose(); };
  A['tour-start'] = function (c, el) {
    T.choosing = false;
    tour.setTrack(el.dataset.track, true);
  };
  A['tour-explore'] = function(){var s=step(),el=s&&s.explore&&document.querySelector(s.explore);if(el&&!el.disabled)el.click();};
  A['tour-toggle'] = function () { tour.toggle(); };
  A['tour-close'] = function (c, el) { if (el && el.dataset.finish === '1') tstate().active = false; tour.close(); };
  A['tour-next'] = function () {
    var current=step();
    if(current?.practice?.kind==='action') {
      if(!AIAE.japanPrototype.validateS1(current))return;
      return AIAE.productLoading.run('Processing '+(current.practice.form==='capture'?'enquiry':'decision')+'…',function(){tour.next();});
    }
    tour.next();
  };
  A['tour-prev'] = function () { tour.prev(); };
  A['tour-restart'] = function () { tour.restart(); };
  A['tour-open-step'] = function () { var t = tstate(); tour.goto(t.index); };
  A['tour-goto'] = function (c, el) { var i = parseInt(el.dataset.index, 10); if (!isNaN(i)) tour.goto(i); };
  A['tour-chapter'] = function (c, el) { var i = parseInt(el.value, 10); if (!isNaN(i)) tour.goto(i); };
  A['tour-size'] = function () {
    var t = tstate();
    var mini = t.size === 'mini' || (t.size !== 'full' && T.autoMini);
    t.size = mini ? 'full' : 'mini';
    save(); render(); schedulePlace();
  };
  A['tour-spot'] = function () { var t = tstate(); t.spot = t.spot === false; save(); render(); placeSpot(); };
  A['tour-reset'] = function () { resetDemo(); };
  A['tour-firsttime'] = function () { firstTime(); };
  A['tour-shortcuts'] = function () { if (AIAE.runAction && AIAE.resolveAction && AIAE.resolveAction('shell-shortcuts')) AIAE.runAction('shell-shortcuts'); };
  A['tour-run'] = function (c, el) {
    var s = step();
    var a = s && s.actions ? s.actions[parseInt(el.dataset.index, 10)] : null;
    if (!a || !a.run) return;
    AIAE.runAction(a.run, { dataset: Object.assign({}, a.data || {}) });
    if (ui().toast) ui().toast({ tone: 'info', text: a.done || 'Done. The screen now shows the result.' });
  };
  A['tour-menu'] = function (c, el) {
    var t = tstate();
    var R = ui();
    if (!R.popover || !R.menu) return;
    var p = R.popover(el, R.menu([
      { label: 'Choose a walkthrough', icon: 'play', action: 'tour-choose' },
      { label: 'Restart from the first step', icon: 'undo', action: 'tour-restart' },
      { label: 'View as first-time user', icon: 'user', action: 'tour-firsttime' },
      { label: t.spot === false ? 'Show spotlight' : 'Hide spotlight', icon: t.spot === false ? 'eye' : 'eye-off', action: 'tour-spot' },
      { label: 'Keyboard shortcuts', icon: 'key', action: 'tour-shortcuts', meta: '?' }
    ], { label: 'Tour options' }), { pad: false, role: 'presentation', placement: 'top-end', focusFirst: true, className: 's-tour-menu' });
    if (p && AIAE.a11y) {
      var m = p.el.querySelector('.c-menu');
      if (m) AIAE.a11y.rovingTabindex(m, '.c-menu__item', { orientation: 'vertical' });
      var first = p.el.querySelector('.c-menu__item');
      if (first) setTimeout(function () { first.focus(); }, 0);
    }
  };

  /* ------------------------------------------------------------------ keyboard & listeners */
  function onKey(ev) {
    if(document.querySelector('.jp-loading'))return;
    var k = ev.key;
    if (ev.altKey && ev.shiftKey && !ev.ctrlKey && !ev.metaKey) {
      if (ev.code === 'KeyT' || k === 'T' || k === 't') { ev.preventDefault(); tour.toggle(); return; }
      if (ev.code === 'KeyR' || k === 'R' || k === 'r') { ev.preventDefault(); resetDemo(); return; }
    }
    var t = tstate();
    if (!t.open || ev.defaultPrevented || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    if (T.choosing || !t.active) { if (k === 'Escape') { ev.preventDefault(); tour.close(); } return; }
    if (inField(ev.target) || document.querySelector('dialog[open]')) return;
    var inWidget = ev.target && ev.target.closest ? ev.target.closest('[role="tablist"], [role="radiogroup"], [role="menu"], [role="listbox"], [role="slider"], [role="grid"], [role="tree"], .c-popover, .d-canvas') : null;
    if (k === 'PageDown' || (k === 'ArrowRight' && !inWidget)) { ev.preventDefault(); A['tour-next'](); }
    else if (k === 'PageUp' || (k === 'ArrowLeft' && !inWidget)) { ev.preventDefault(); tour.prev(); }
    else if (k === 'Home' && !inWidget) { ev.preventDefault(); tour.restart(); }
    else if (k === 'Escape') { if (document.querySelector('.c-popover, .c-coach')) return; ev.preventDefault(); tour.close(); }
    else if (k === '?') { ev.preventDefault(); A['tour-shortcuts'](); }
  }
  function applyStepDrawers(c) {
    var s = step();
    var sh = AIAE.shell;
    if (!s || !sh || !c.sys || !onStepPage(s, c)) return;
    if (s.open === 'request-changes' && s.openAction) AIAE.runAction(s.openAction);
    else if (s.open === 'explorer' && sh.openExplorer) sh.openExplorer(true);
    else if (s.open === 'ask' && sh.openAsk) sh.openAsk(true);
    else if (sh.state && (sh.state().ask || sh.state().explorer) && sh.closeDrawers) sh.closeDrawers();
  }

  function linkedTourStep(c) {
    var p = c.params || {};
    var index = p.tourId ? indexForId(p.tourId) : p.tour ? Number(p.tour) : -1;
    var linked = steps()[index];
    return AIAE.tourStepsFor(p.walkthrough || 'full', marketCode(c)).includes(linked) ? linked : null;
  }
  tour.isGuidedStep = function (c) {
    return c.params.demo === '1' && onStepPage(linkedTourStep(c), c);
  };

  /* ------------------------------------------------------------------ init & selftest hooks */
  tour.init = function (c) {
    c = c || ctx();
    if (c.params.surface === 'lead-gen') return;
    // This standalone product owns its Japan demo guide, including when embedded for sharing.
    if (T.inited) return;
    T.inited = true;
    var t = tstate();
    var p = c.params || {};
    if(AIAE.tourTracks.some(function(item){return item.key===p.walkthrough;}))t.track=p.walkthrough;
    var linkedStep = linkedTourStep(c);
    // Ordinary workspace links can still contain tour parameters from earlier navigation.
    var requested = p.demo === '1';
    t.open = requested && onStepPage(linkedStep, c);
    if (requested && !t.open) {
      linkedStep = null;
      AIAE.nav.setView(null, { demo: null, tour: null, tourId: null });
    }
    t.active = !!linkedStep;
    t.index = linkedStep ? steps().indexOf(linkedStep) : 0;
    t.stepId = linkedStep ? linkedStep.id : null;
    save();
    T.root = document.createElement('div');
    T.root.className = 's-tour';
    T.root.id = 's-tour';
    T.spot = document.createElement('div');
    T.spot.className = 's-tour-spot';
    T.spot.hidden = true;
    T.spot.setAttribute('aria-hidden', 'true');
    document.body.appendChild(T.spot);
    document.body.appendChild(T.root);
    enableTourMovement(T.root);
    render();
    if (t.open) applyStepDrawers(ctx());
    showHandoff();
    locate(true);
    window.addEventListener('pagehide', stopHandoff);
    window.addEventListener('pageshow', function (ev) { if (ev.persisted) showHandoff(); });
    document.addEventListener('keydown', onKey);
    window.addEventListener('scroll', schedulePlace, true);
    window.addEventListener('resize', schedulePlace);
    T.here = onStepPage(step(), ctx());
    AIAE.bus.on('rendered', function () {
      var s = step();
      var here = onStepPage(s, ctx());
      if (here && s.track.includes('s1') && tstate().open) {
        T.here = true;
        locate(true);
        return;
      }
      if (here !== T.here) { T.here = here; render(); locate(false); return; }   /* a view change moved on or off the step's screen */
      if (s && (T.found || T.missing) && findTarget(s.highlight)) { var was = T.missing; T.missing = null; T.found = true; if (was) render(); }
      schedulePlace();
    });
    AIAE.bus.on('shell:drawer', function () { setTimeout(schedulePlace, 320); });
  };
  tour.activeStep = function () { var s = step(); return s ? { id: s.id, highlight: s.highlight ? '[data-tour="' + s.highlight + '"]' : null } : null; };
  tour.activeTarget = function () {
    var s = step();
    if (!s) return null;
    var here = onStepPage(s, ctx());
    return { id: s.id, key: s.highlight || null, onPage: here, found: here && !!findTarget(s.highlight) };
  };
  tour.missingTargets = function () {
    var s = step();
    var c = ctx();
    if (!s || !s.highlight || !onStepPage(s, c) || (s.handoff && !tstate().open)) return [];
    if (c.page && c.page.placeholder) return [];
    return findTarget(s.highlight) ? [] : [s.id + ': [data-tour="' + s.highlight + '"]'];
  };
  tour.steps = steps;
  tour.trackSteps=function(){return trackList().map(function(i){return steps()[i];});};
})();
