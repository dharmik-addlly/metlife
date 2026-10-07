/* AIAE Lead Nurturing — pages/approvals.js. Owner: package B1.
 * S13 approvals inbox: Waiting for you · Waiting for others · Done (?tab=you|others|done), grouped by workspace. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var TABS = [{ key: 'you', label: 'Waiting for you' }, { key: 'others', label: 'Waiting for others' }, { key: 'done', label: 'Done' }];

  function personName(id) { var p = AIAE.person(id); return p ? p.name : (id || 'Someone'); }
  function stageHref(ctx, sysId, gate) {
    var def = AIAE.GATES[gate];
    return ctx.nav.href(AIAE.stage(def.stage).page, { sys: sysId, view: AIAE.model.GATE_VIEW[gate] });
  }
  /* Gates that are ready (or awaiting) and need someone else. */
  function others(ctx) {
    var out = [];
    var me = ctx.user && ctx.user.id;
    var myWs = ctx.user && ctx.user.roles ? Object.keys(ctx.user.roles) : [];
    Object.keys(ctx.state.systems).forEach(function (id) {
      var sys = ctx.state.systems[id];
      if (myWs.indexOf(sys.workspaceId) === -1) return;
      AIAE.GATE_ORDER.forEach(function (k, i) {
        var g = sys.gates[k];
        if (g.status !== 'awaiting' && g.status !== 'ready') return;
        var c = ctx.lifecycle.canApprove(sys, k, ctx.user);
        if (c.roleOk && (g.status === 'awaiting' || c.ready)) return;
        if (g.status === 'ready' && !c.ready) return;
        var names = [];
        c.waitingFor.forEach(function (w) { w.ids.forEach(function (pid) { if (pid !== me) names.push(personName(pid) + ' · ' + w.roleLabel); }); });
        if (!names.length) return;
        var next = AIAE.GATE_ORDER[i + 1];
        out.push({ sysId: sys.id, sysName: sys.name, workspaceId: sys.workspaceId, market: sys.market, gate: k, label: AIAE.GATES[k].label, version: g.version,
          since: g.requestedAt || sys.updatedAt, requestedBy: g.requestedBy, status: g.status, waiting: names,
          unlocks: AIAE.stageLabel(next ? AIAE.GATES[next].stage : 'monitor', sys.market), href: stageHref(ctx, sys.id, k) });
      });
    });
    return out.sort(function (a, b) { return (b.since || 0) - (a.since || 0); });
  }
  function data(ctx) {
    var inbox = { waitingForYou: [], done: [] };
    try { inbox = ctx.lifecycle.approvalsInbox(ctx.state, ctx.user); } catch (e) { /* keep empty */ }
    return { you: inbox.waitingForYou || [], others: others(ctx), done: inbox.done || [] };
  }
  function tabOf(ctx) { var t = ctx.params.tab; return t === 'others' || t === 'done' ? t : 'you'; }

  function row(ctx, it, kind) {
    var ui = ctx.ui;
    var sys = ctx.state.systems[it.sysId] || {};
    var title = kind === 'you' && it.kind === 'gate' ? ctx.lifecycle.approveLabel(it.gate, AIAE.market(it.market)) : (it.label || it.title);
    var meta, action;
    if (kind === 'you') {
      meta = h`${it.version ? 'Version ' + it.version + ' · ' : ''}${it.since ? 'Requested ' + U.relTime(it.since) : 'Ready for approval'}${it.roleLabel ? ' · as ' + it.roleLabel : ''}`;
      action = ui.button({ label: 'Review', variant: 'primary', size: 'sm', iconRight: 'arrow-right', href: it.href });
    } else if (kind === 'others') {
      meta = h`${it.version ? 'Version ' + it.version + ' · ' : ''}Waiting for ${it.waiting.join(', ')}${it.since ? ' · since ' + U.relTime(it.since) : ''}`;
      action = ui.button({ label: 'Open', variant: 'secondary', size: 'sm', href: it.href });
    } else {
      meta = h`Approved by ${personName(it.approvedBy)}${it.approvedAt ? ' · ' + U.fmtDate(it.approvedAt, it.market) : ''}${it.version ? ' · Version ' + it.version : ''}`;
      action = ui.button({ label: 'View', variant: 'tertiary', size: 'sm', href: it.href });
    }
    var unlock = kind === 'done' ? 'Unlocked ' + it.unlocks : 'Approving unlocks ' + it.unlocks;
    return h`<li class="p-approvals-row" data-kind="${kind}">
      <span class="p-approvals-row__icon" aria-hidden="true">${ui.icon(kind === 'done' ? 'check-circle' : kind === 'you' ? 'user-check' : 'clock', { size: 18 })}</span>
      <div class="p-approvals-row__main">
        <div class="p-approvals-row__title"><span>${title}</span>${kind === 'others' && it.status === 'ready' ? ui.statusChip({ label: 'Ready to send', tone: 'neutral' }) : ''}</div>
        <a class="p-approvals-row__sys" href="${ctx.nav.systemHref(it.sysId)}">${sys.name || it.sysName}</a>
        <div class="p-approvals-row__meta">${meta}</div>
      </div>
      <div class="p-approvals-row__unlock">${ui.icon(kind === 'done' ? 'unlock' : 'lock', { size: 14 })}<span>${unlock}</span></div>
      <div class="p-approvals-row__act">${action}</div>
    </li>`;
  }
  function groups(ctx, items, kind) {
    var cur = ctx.session.workspaceId;
    var wsIds = [cur].concat(Object.keys(AIAE.registry.workspaces).filter(function (w) { return w !== cur; }));
    return wsIds.map(function (wsId) {
      var list = items.filter(function (x) { return (x.workspaceId || (ctx.state.systems[x.sysId] || {}).workspaceId) === wsId; });
      if (!list.length) return '';
      var ws = AIAE.workspace(wsId) || {};
      var isCur = wsId === cur;
      return h`<section class="p-approvals-group" aria-label="${ws.name}">
        <header class="p-approvals-group__head"><span class="p-approvals-group__tile" data-market="${ws.market}" aria-hidden="true">${ws.market}</span><h2 class="p-approvals-group__title">${ws.name}</h2><span class="p-approvals-group__n">${list.length}</span>
          ${isCur ? h`<span class="p-approvals-group__cur">Current workspace</span>` : h`<button type="button" class="c-btn c-btn--tertiary c-btn--sm p-approvals-group__switch" data-action="switch-workspace" data-ws="${wsId}" data-page="approvals">${ctx.ui.icon('arrow-right-left')}<span class="c-btn__label">Switch</span></button>`}</header>
        <ul class="p-approvals-list">${list.map(function (it) { return row(ctx, it, kind); })}</ul>
      </section>`;
    });
  }
  var EMPTY = {
    you: { title: 'Nothing is waiting for you', body: 'When a stage needs your approval it appears here, with what approving unlocks.' },
    others: { title: 'You are not waiting on anyone', body: 'Approvals you sent to other people appear here until they decide.' },
    done: { title: 'No decisions yet', body: 'Approved stages are listed here with who approved them and when.' }
  };

  function render(ctx) {
    var ui = ctx.ui;
    var tab = tabOf(ctx);
    if (ctx.sim === 'loading') return ui.skeleton({ kind: 'table', count: 5 });
    if (ctx.sim === 'error') return ui.errorState({ title: "Approvals didn't load", body: 'AIAE could not read the decisions for this workspace. Nothing was changed. Try again.', retryAction: 'p-approvals-retry' });
    var d = ctx.sim === 'empty' ? { you: [], others: [], done: [] } : data(ctx);
    if (!ctx.params.tab && !d.you.length && d.others.length) tab = 'others';
    var items = d[tab];
    var first = !(ctx.session.firstRun && ctx.session.firstRun.welcome === false);
    var body = items.length ? h`${groups(ctx, items, tab)}` : ui.emptyState({ illustration: 'inbox', title: EMPTY[tab].title, body: EMPTY[tab].body, boxed: true, actions: [ui.button({ label: 'Open lead nurturing systems', variant: 'secondary', href: ctx.nav.href('systems', {}) })] });
    return h`
      ${first ? h`<div class="p-approvals-note">${ui.banner({ tone: 'info', title: 'What is an approval?', body: 'A named person signs off a stage before the next one starts. Approve only from the decision bar on the stage itself, after checking the work.' })}</div>` : ''}
      ${ui.tabs({ id: 'p-approvals-tabs', label: 'Approvals', active: tab, items: TABS.map(function (t) { return { key: t.key, label: t.label, count: d[t.key].length, href: ctx.nav.href('approvals', t.key === 'you' ? {} : { tab: t.key }) }; }) })}
      <div class="p-approvals-body" data-tour="approvals-list">${body}</div>`;
  }

  AIAE.page('approvals', {
    requiresSystem: false,
    layout: 'dashboard',
    title: function () { return 'Approvals'; },
    subtitle: function () { return "Decisions waiting for you, and decisions you're waiting on, across this workspace."; },
    render: render,
    actions: { 'p-approvals-retry': function () { AIAE.nav.setView(null, { sim: '' }); } }
  });
})();
