/* AIAE Lead Nurturing — pages/design.js. Owner: package B4.
 * Design stage: start (S20) · architecture (S21) · prototype and inline approval (S22–S23).
 * Content: data/design.js + data/prototype-screens.js. Widgets: widgets/architecture.js, widgets/prototype-player.js (thumbs). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var THREAD = 'design-prototype';
  var JOBS = ['design.architecture', 'design.prototype'];

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function C(ctx) { return AIAE.content(ctx.sys, 'design'); }
  function P(ctx) { return C(ctx).prototype || {}; }
  function D(ctx) { return (ctx.sys && ctx.sys.design) || {}; }
  function art(ctx, id) { return ctx.lifecycle.artifact(ctx.sys, id); }
  function job(ctx, k) { return ctx.jobs.get(ctx.sys, k); }
  function versions(ctx) { return AIAE.design.versions(ctx.sys); }
  function latest(ctx) { return AIAE.design.latest(ctx.sys); }
  function hasDesign(ctx) { return !!art(ctx, 'art-architecture') && versions(ctx).length > 0; }
  function gate(ctx) { return ctx.sys.gates.design; }
  function approved(ctx) { return gate(ctx).status === 'approved'; }
  function mk(ctx) { return ctx.sys.market; }
  function href(ctx, view, extra) { return ctx.nav.href('design', Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function protoHref(ctx, v, extra) { return ctx.nav.href('prototype', Object.assign({ sys: ctx.sys.id, v: v }, extra || {})); }
  function selV(ctx) {
    var p = Number(ctx.params.v);
    var list = versions(ctx);
    if (p && list.some(function (x) { return x.v === p; })) return p;
    return D(ctx).selectedVersion || latest(ctx);
  }
  function version(ctx, v) { return versions(ctx).filter(function (x) { return x.v === v; })[0] || null; }
  function reviewV(ctx) { return D(ctx).approvedVersion || D(ctx).reviewVersion || latest(ctx); }
  function commit(ctx, label, fn) { ctx.store.commit(label, function (st) { var s = st.systems[ctx.sys.id]; if (s) fn(s); }); }
  function screenLabel(ctx, key) { var s = (P(ctx).screens || []).filter(function (x) { return x.key === key; })[0]; return s ? s.label : key; }
  function artifactReviewed(ctx, id) { var a = art(ctx, id); return !!(a && (a.reviewed || a.status === 'approved')); }
  function artifactReview(ctx, id, label, action) {
    var done = artifactReviewed(ctx, id) || approved(ctx);
    return h`<section class="p-design-inline-review" aria-label="${label} review"><div><strong>${label}</strong><span>${done ? 'Reviewed on this screen' : 'Check this artifact, then mark it reviewed.'}</span></div>${ui().button({ label: done ? 'Reviewed' : 'Mark reviewed', variant: done ? 'secondary' : 'primary', size: 'sm', icon: 'check', action: action, disabled: done })}</section>`;
  }
  function designGate(ctx) {
    var rows = coverageRows(ctx), gaps = rows.filter(function (r) { return !r.part || !r.screen; });
    var open = (D(ctx).comments || []).filter(function (x) { return !x.resolved; });
    var v = selV(ctx), protoId = 'art-prototype-v' + v;
    return h`<div class="p-design-inline-approval" data-tour="design-gate">
      ${artifactReview(ctx, protoId, 'Prototype v' + v, 'design-review-prototype')}
      ${ui().gateBar(ctx, 'design', {
        tour: 'design-gate-decision',
        readiness: [
          { label: 'Architecture reviewed', ok: artifactReviewed(ctx, 'art-architecture'), href: href(ctx, 'architecture') },
          { label: 'Prototype v' + v + ' reviewed', ok: artifactReviewed(ctx, protoId) },
          { label: gaps.length ? U.plural(gaps.length, 'requirement') + ' not covered' : 'All ' + rows.length + ' requirements covered', ok: !gaps.length },
          { label: open.length ? U.plural(open.length, 'open comment') + ' to resolve' : 'Comments resolved', ok: !open.length }
        ],
        primaryLabel: 'Approve design with prototype v' + v,
        targets: [{ value: 'architecture', label: 'Architecture' }, { value: 'prototype', label: 'Prototype v' + v }, { value: 'both', label: 'Both' }],
        approveConfirm: { body: 'You are approving the reviewed architecture and prototype v' + v + '. Other prototype versions stay as drafts.', startsNext: ['Approving unlocks the build plan.'] }
      })}
    </div>`;
  }

  /* sim states (CONTRACT §5): only the exact values, so sim=fail:<job> still reaches the job runner */
  function simView(ctx, kind) {
    if (ctx.sim === 'loading') return kind === 'canvas' ? ui().skeleton({ kind: 'canvas' }) : h`${ui().skeleton({ kind: 'tiles', count: 3 })}<div class="p-design-gap"></div>${ui().skeleton({ kind: 'card', count: 2 })}`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'documents', boxed: true, title: 'Nothing designed yet', body: 'The architecture and the clickable prototype appear here once AIAE has drafted them from your approved inputs.', actions: [{ label: 'Go to Start design', href: href(ctx, 'start'), variant: 'primary' }] });
    if (ctx.sim === 'error') return ui().errorState({ title: "The design didn't load", body: 'Something went wrong while loading the design. Nothing was changed. Try again.', retryAction: 'design-sim-retry' });
    return null;
  }
  function notReady(ctx, what) {
    return ui().emptyState({ illustration: 'documents', boxed: true, title: what + ' not created yet', body: 'Start design and two AIAE agents draft the architecture and a clickable prototype from your approved inputs. Progress and evidence appear as each task completes.', actions: [{ label: 'Go to Start design', href: href(ctx, 'start'), variant: 'primary', iconRight: 'arrow-right' }] });
  }

  /* ================================================================ start (S20) */
  function prereqs(ctx) {
    var g = ctx.sys.gates;
    var who = function (k) { return g[k].status === 'approved' ? 'Approved by ' + AIAE.model.personName(g[k].approvedBy) + ' · ' + U.fmtDate(g[k].approvedAt, mk(ctx)) : 'Not approved yet'; };
    return [
      { label: 'Context package approved', ok: g.context.status === 'approved', detail: who('context'), href: ctx.nav.stageHref(ctx.sys, 'context') },
      { label: 'Requirements approved', ok: g.requirements.status === 'approved', detail: who('requirements'), href: ctx.nav.stageHref(ctx.sys, 'requirements') },
      { label: 'Data design approved', ok: g.data.status === 'approved', detail: who('data'), href: ctx.nav.stageHref(ctx.sys, 'data') }
    ];
  }
  function inputsCard(ctx) {
    var c = C(ctx), sys = ctx.sys, inp = c.inputs || {};
    var reqs = c.requirements || [];
    var docs = sys.context && sys.context.sources ? sys.context.sources.length : 0;
    var row = function (ic, label, val) { return h`<div class="p-design-input"><span class="p-design-input__icon" aria-hidden="true">${icon(ic, { size: 16 })}</span><span class="p-design-input__label">${label}</span><span class="p-design-input__val">${val}</span></div>`; };
    return h`<section class="p-design-panel" data-tour="design-inputs" aria-labelledby="p-design-inputs-t">
      <div class="p-design-panel__head"><h2 class="p-design-h2" id="p-design-inputs-t">What the agents will use</h2><span class="p-design-muted">Only approved work</span></div>
      ${row('mail', 'Channels', h`${(inp.channels || []).map(function (x) { return ui().tag({ kind: 'channel', label: x, icon: 'mail' }); })}${(inp.future || []).map(function (x) { return ui().tag({ kind: 'channel', label: x, tier: 'future' }); })}`)}
      ${row('workflow', 'Lead flow', ui().flowStrip(sys.flow || [], { interactive: true }))}
      ${row('list-check', 'Requirements', h`<span class="p-design-reqs">${reqs.map(function (r) { return ui().reqChip(r.id, { title: r.title, status: 'confirmed' }); })}</span><span class="p-design-muted">${reqs.length} approved</span>`)}
      ${row('database', 'Data design', h`${inp.entities || 7} entities · ${inp.sources || 7} sources ${ui().statusChip(sys.gates.data.status === 'approved' ? 'approved' : 'draft')}`)}
      ${row('file-text', 'Documents', h`${U.plural(docs || 0, 'document')} and the context package`)}
    </section>`;
  }
  function outcomeTiles(ctx) {
    return h`<div class="p-design-tiles">
      <div class="p-design-tile"><span class="p-design-tile__icon" aria-hidden="true">${icon('systems', { size: 20 })}</span><div><strong>System architecture</strong><span>5 views, from the lead journey to where it runs</span></div></div>
      <div class="p-design-tile"><span class="p-design-tile__icon" aria-hidden="true">${icon('smartphone', { size: 20 })}</span><div><strong>Clickable prototype</strong><span>${(C(ctx).inputs || {}).screens || 9} screens for customers, advisors and managers</span></div></div>
    </div>`;
  }
  function agentCards(ctx) {
    var c = C(ctx);
    var a = job(ctx, 'design.architecture'), p = job(ctx, 'design.prototype');
    var stepList = function (j) {
      if (!j.steps || !j.steps.length) return '';
      return h`<ol class="p-design-steps">${j.steps.map(function (s) {
        var st = s.status === 'done' ? 'done' : s.status === 'running' ? 'running' : s.status === 'failed' ? 'failed' : 'todo';
        return h`<li data-status="${st}"><span class="p-design-steps__mark" aria-hidden="true">${st === 'done' ? icon('check', { size: 12 }) : st === 'running' ? raw('<span class="c-spinner c-spinner--ai"></span>') : st === 'failed' ? icon('x', { size: 12 }) : ''}</span><span>${s.label}</span></li>`;
      })}</ol>`;
    };
    var card = function (j, key, title, desc) {
      return h`<div class="p-design-agent">${ui().agentCard({ job: j, jobKey: key, agent: key === 'design.architecture' ? 'architecture' : 'prototype', title: title, description: desc, cancelAction: 'cancel-job', retryAction: 'design-retry' })}${stepList(j)}</div>`;
    };
    return h`<div class="p-design-agents" data-tour="agent-cards">
      ${card(a, 'design.architecture', (c.agents || {}).architecture || 'Architecture agent', 'Drafts how the system handles a lead, from sign-up to advisor handoff')}
      ${card(p, 'design.prototype', (c.agents || {}).prototype || 'Prototype agent', 'Builds a clickable HTML prototype you open in a new tab')}
    </div>`;
  }
  function resultCards(ctx) {
    var c = C(ctx);
    var v = latest(ctx);
    var vv = version(ctx, v) || {};
    var dec = (c.decisions || []).slice(0, 3);
    return h`<div class="p-design-results" data-tour="agent-cards">
      <article class="p-design-result">
        <div class="p-design-result__thumb p-design-result__thumb--arch" aria-hidden="true">${archMini(ctx)}</div>
        <div class="p-design-result__body"><div class="p-design-result__head"><h3 class="p-design-h3">System architecture</h3>${ui().statusChip('ai-draft')}<span class="p-design-chip">Version 1</span></div>
          <ul class="p-design-dec">${dec.map(function (d) { return h`<li>${icon('check-circle', { size: 14 })}<span><strong>${d.title}.</strong> ${d.body}</span></li>`; })}</ul>
          <div class="p-design-row">${ui().button({ label: 'Open architecture', variant: 'primary', href: href(ctx, 'architecture'), iconRight: 'arrow-right' })}</div></div>
      </article>
      <article class="p-design-result">
        <div class="p-design-result__thumb" aria-hidden="true">${AIAE.widgets.prototype.thumb('lead-queue', { features: AIAE.design.features(ctx.sys, v), label: 'Lead queue' })}</div>
        <div class="p-design-result__body"><div class="p-design-result__head"><h3 class="p-design-h3">Clickable prototype</h3>${ui().statusChip('ai-draft')}<span class="p-design-chip">v${v}</span></div>
          <ul class="p-design-dec">
            <li>${icon('check-circle', { size: 14 })}<span><strong>9 screens</strong> for customers, advisors and campaign managers.</span></li>
            <li>${icon('check-circle', { size: 14 })}<span><strong>${mk(ctx) === 'IN' ? 'English and Hindi' : 'Japanese and English'}</strong> copy on the customer screens.</span></li>
            <li>${icon('check-circle', { size: 14 })}<span><strong>Latest: v${v}.</strong> ${vv.summary || ''}</span></li>
          </ul>
          <div class="p-design-row">${ui().button({ label: 'Open prototype', variant: 'secondary', href: href(ctx, 'prototype'), iconRight: 'arrow-right' })}</div></div>
      </article>
    </div>`;
  }
  function archMini(ctx) {
    var flow = ctx.sys.flow || [];
    var s = '';
    flow.forEach(function (f, i) {
      var x = 8 + i * (144 / Math.max(flow.length, 1));
      s += '<rect x="' + x + '" y="16" width="' + (144 / flow.length - 6) + '" height="16" rx="3" class="t-stage"/>';
      s += '<rect x="' + x + '" y="44" width="' + (144 / flow.length - 6) + '" height="14" rx="3" class="t-card"/>';
      if (i % 2 === 0) s += '<rect x="' + x + '" y="70" width="' + (144 / flow.length - 6) + '" height="12" rx="3" class="t-input"/>';
    });
    return raw('<svg class="p-thumb" viewBox="0 0 160 100" aria-hidden="true"><rect width="160" height="100" rx="6" class="t-bg"/>' + s + '</svg>');
  }
  var startView = {
    layout: 'dashboard',
    title: function (ctx) { return 'Design your lead nurturing system'; },
    subtitle: function (ctx) {
      var n = (C(ctx).requirements || []).length;
      return 'Two AIAE agents draft the system architecture and a clickable prototype at the same time, from your ' + n + ' approved requirements and data design. You review both before anything is built.';
    },
    headerActions: function (ctx) {
      if (!hasDesign(ctx) || ctx.sim) return null;
      return ui().button({ label: 'More', icon: 'more-horizontal', variant: 'tertiary', action: 'design-more', ariaLabel: 'More design actions', haspopup: 'menu' });
    },
    render: function (ctx) {
      var s = simView(ctx); if (s) return s;
      var a = job(ctx, 'design.architecture'), p = job(ctx, 'design.prototype');
      var running = a.status === 'running' || p.status === 'running';
      var failed = a.status === 'failed' || p.status === 'failed';
      if (running || failed) {
        var failJob = a.status === 'failed' ? a : p;
        return h`${failed ? ui().banner({ tone: 'danger', title: 'A design agent stopped', body: (failJob.error || 'The run stopped before it finished.') + ' Nothing from the stopped run was applied.', actions: [{ label: 'Try again', variant: 'secondary', icon: 'refresh', action: 'design-retry', data: { job: failJob.key } }] }) : ui().banner({ tone: 'ai', title: 'AIAE is designing your system', body: 'Both agents work side by side. You can leave this page; they keep going and the results appear here.' })}
          <div class="p-design-gap"></div>${agentCards(ctx)}`;
      }
      if (hasDesign(ctx)) {
        return h`${ui().banner({ tone: approved(ctx) ? 'success' : 'ai', title: approved(ctx) ? 'Design approved' : 'Your design drafts are ready', body: approved(ctx) ? 'Prototype v' + reviewV(ctx) + ' and the architecture are approved. The build plan is unlocked.' : 'Check the architecture first, then try the prototype and ask for any changes in chat.' })}
          <div class="p-design-gap"></div>${resultCards(ctx)}
          <div class="p-design-next">${ui().button({ label: approved(ctx) ? 'Continue to the build plan' : 'Check the architecture', variant: 'primary', size: 'lg', href: approved(ctx) ? ctx.nav.stageHref(ctx.sys, 'plan') : href(ctx, 'architecture'), iconRight: 'arrow-right' })}</div>`;
      }
      var pre = prereqs(ctx);
      var blocked = pre.filter(function (x) { return !x.ok; });
      return h`<div class="p-design-start">
        <div class="p-design-start__main">${inputsCard(ctx)}</div>
        <aside class="p-design-start__side">
          <section class="p-design-panel"><h2 class="p-design-h2">What you'll get</h2>${outcomeTiles(ctx)}</section>
          <section class="p-design-panel"><h2 class="p-design-h2">Before you start</h2>${ui().checklist(pre, { compact: true })}</section>
          <div class="p-design-cta">
            ${ui().button({ label: 'Start design', variant: 'primary', size: 'lg', icon: 'sparkles', block: true, action: 'design-start', disabled: !!blocked.length, disabledReason: blocked.length ? 'Approve these first: ' + blocked.map(function (b) { return b.label.toLowerCase(); }).join('; ') : null })}
            <p class="p-design-muted">${blocked.length ? h`Waiting for: ${blocked[0].label.toLowerCase()}. ${raw('<a href="' + U.esc(blocked[0].href) + '">Go there</a>')}` : 'Two agents start at once. You can leave this page while they work.'}</p>
          </div>
        </aside></div>`;
    }
  };

  /* ================================================================ architecture (S21) */
  var TAB_KEYS = ['journey', 'parts', 'connections', 'privacy', 'environments'];
  function archTab(ctx) { var t = ctx.params.tab; return TAB_KEYS.indexOf(t) !== -1 ? t : 'journey'; }
  function pinsOf(ctx) {
    var out = {};
    (D(ctx).comments || []).forEach(function (cm) { if (cm.node && !cm.resolved) out[cm.node] = (out[cm.node] || 0) + 1; });
    return out;
  }
  function inspectorHtml(ctx, id) {
    var c = C(ctx);
    var p = AIAE.widgets.architecture.part(c, id);
    if (!p || !c.parts || !c.parts[id]) return '';
    var reqs = c.requirements || [];
    var title = function (r) { var x = reqs.filter(function (q) { return q.id === r; })[0]; return x ? x.title : ''; };
    var comments = (D(ctx).comments || []).filter(function (cm) { return cm.node === id; });
    var sec = function (t, body) { return h`<section class="p-design-insec"><h3 class="p-design-insec__t">${t}</h3>${body}</section>`; };
    var body = h`${sec('What it does', h`<p>${p.what}</p>`)}
      ${sec('Requirements it meets', h`<ul class="p-design-inlist">${(p.reqs || []).map(function (r) { return h`<li>${ui().reqChip(r, { title: title(r) })}<span>${title(r)}</span></li>`; })}</ul>`)}
      ${sec('Data it touches', h`<div class="p-design-chips">${(p.data || []).map(function (d) { return h`<span class="p-design-mono">${d}</span>`; })}</div>`)}
      ${sec('Controls', h`<ul class="p-design-inlist">${(p.controls || []).map(function (x) { return h`<li>${icon('shield-check', { size: 14 })}<span>${x}</span></li>`; })}</ul>`)}
      ${(p.questions || []).length ? sec('Open questions', h`<ul class="p-design-inlist">${p.questions.map(function (q) { return h`<li>${icon('help', { size: 14 })}<span>${q}</span></li>`; })}</ul>`) : ''}
      ${sec('Comments', h`${comments.length ? h`<ul class="p-design-comments">${comments.map(function (cm) { return h`<li>${ui().personChip(cm.author, null, { size: 20, inline: true })}<p>${cm.text}</p></li>`; })}</ul>` : h`<p class="p-design-muted">No comments yet.</p>`}
        <form class="p-design-addc" data-form="design-add-comment"><input type="hidden" name="node" value="${id}"><label class="sr-only" for="p-design-c-${id}">Add a comment</label><textarea class="c-textarea" id="p-design-c-${id}" name="text" rows="2" placeholder="What should change here?"></textarea>${ui().button({ label: 'Add comment', variant: 'secondary', size: 'sm', type: 'submit', icon: 'comment' })}</form>`)}`;
    return AIAE.widgets.diagram.inspector({ id: 'p-design-insp', title: p.title, subtitle: p.sub, body: body, closeAction: 'arch-close', tour: 'node-inspector' });
  }
  var archView = {
    layout: 'canvas',
    title: function () { return 'System architecture'; },
    subtitle: function (ctx) { return 'Components, data and controls from lead capture to ' + (mk(ctx) === 'IN' ? 'sales' : 'advisor') + ' handoff.'; },
    render: function (ctx) {
      var s = simView(ctx, 'canvas'); if (s) return s;
      if (!art(ctx, 'art-architecture')) return notReady(ctx, 'Architecture');
      var c = C(ctx), tab = archTab(ctx);
      var tabs = c.tabs || [];
      var cur = tabs.filter(function (t) { return t.key === tab; })[0] || tabs[0];
      var node = ctx.params.node && c.parts && c.parts[ctx.params.node] ? ctx.params.node : null;
      var g = gate(ctx);
      var status = g.status === 'approved' ? ui().statusChip('approved') : g.status === 'changes-requested' ? ui().statusChip('changes-requested') : ui().statusChip({ label: 'AI draft · ready for review', tone: 'ai' });
      var cr = (g.changeRequests || []).slice(-1)[0];
      return h`<div class="p-design-arch">
        ${g.status === 'changes-requested' && cr ? ui().banner({ tone: 'warning', title: 'Changes requested', body: cr.items.map(function (i) { return (i.targetLabel ? i.targetLabel + ': ' : '') + i.problem; }).join(' · ') }) : ''}
        <div class="p-design-artbar">
          <div class="p-design-artbar__top">
            <div class="p-design-artbar__title"><h2 class="p-design-h2">Architecture diagram</h2>${status}<span class="p-design-chip">Version 1</span></div>
            <div class="p-design-artbar__tools">
              <span class="p-design-region">${icon('map', { size: 14 })}${c.region}</span>
              <button type="button" class="c-btn c-btn--secondary c-btn--sm" data-handled data-p-download aria-haspopup="menu">${icon('download')}<span class="c-btn__label">Download</span>${icon('chevron-down', { size: 14 })}</button>
              ${ui().button({ label: 'Fullscreen', icon: 'maximize', size: 'sm', action: 'arch-fullscreen' })}
            </div>
          </div>
          ${ui().tabs({ id: 'p-design-archtabs', items: tabs.map(function (t) { return { key: t.key, label: t.label, action: 'arch-tab', description: t.purpose, count: pinsCount(ctx, t.key) }; }), active: tab, label: 'Architecture views', tour: 'arch-tabs', className: 'p-design-archtabs' })}
          <p class="p-design-purpose">${icon('info', { size: 14 })}<span>${cur ? cur.purpose : ''}</span></p>
        </div>
        <div class="p-design-canvaswrap${node ? ' has-inspector' : ''}">
          <div class="p-design-canvas" data-tour="arch-canvas" data-p-canvas="${tab}"></div>
          ${tab === 'journey' ? AIAE.widgets.diagram.legend([{ label: 'Lead moves to', status: 'control' }, { label: 'Handled by', status: 'default' }, { label: 'Reads or writes data', status: 'data' }, { label: 'Gap', status: 'review' }], { className: 'd-legend--overlay p-design-legend' }) : ''}
          ${node ? inspectorHtml(ctx, node) : ''}
        </div>
        ${tab === 'privacy' ? h`<section class="p-design-panel p-design-privacy"><h3 class="p-design-h3">Data protection · confirm with Compliance</h3><ul class="p-design-inlist">${(c.privacy.notes || []).map(function (n) { return h`<li>${icon('shield', { size: 14 })}<span>${n}</span></li>`; })}</ul></section>` : ''}
        <div class="p-design-below">
          ${ui().whatToCheck(c.whatToCheck || [])}
          <section class="p-design-panel"><h3 class="p-design-h3">Key decisions (${(c.decisions || []).length})</h3><ol class="p-design-keydec">${(c.decisions || []).map(function (d) { return h`<li><strong>${d.title}</strong><span>${d.body}</span></li>`; })}</ol></section>
        </div>
        ${artifactReview(ctx, 'art-architecture', 'Architecture Version 1', 'design-review-architecture')}
        <div class="p-design-next">${ui().button({ label: 'Continue to prototype', variant: 'primary', size: 'lg', href: href(ctx, 'prototype'), iconRight: 'arrow-right' })}</div>
      </div>`;
    },
    mount: function (ctx, el) { mountArch(ctx, el); },
    update: function (ctx, el) { if (!el.querySelector('.d-canvas')) mountArch(ctx, el); }
  };
  function pinsCount(ctx, tab) {
    var n = 0, pins = pinsOf(ctx);
    if (tab !== 'journey' && tab !== 'parts') return null;
    Object.keys(pins).forEach(function (k) { n += pins[k]; });
    return n || null;
  }
  function mountArch(ctx, el) {
    var cv = el.querySelector('[data-p-canvas]');
    if (!cv || !ctx.sys || !art(ctx, 'art-architecture')) return;
    var tab = cv.getAttribute('data-p-canvas');
    var node = ctx.params.node || null;
    var inst = AIAE.widgets.architecture.render(cv, tab, { content: C(ctx), sys: ctx.sys, selected: node, pins: pinsOf(ctx), id: 'arch-' + ctx.sys.id + '-' + tab, label: 'Architecture: ' + tab });
    if (node && inst) {
      var n = cv.querySelector('[data-node="' + node + '"]');
      if (n) setTimeout(function () { var r = { x: parseFloat(n.style.getPropertyValue('--x')), y: parseFloat(n.style.getPropertyValue('--y')), w: 200, h: 112 }; try { inst.focusRect(r, 400); } catch (e) { /* ignore */ } }, 60);
    }
    var dl = el.querySelector('[data-p-download]');
    if (dl) dl.addEventListener('click', function () {
      var menu = document.createElement('div');
      menu.innerHTML = String(ui().menu([{ label: 'SVG of this view', icon: 'image', action: 'arch-download-svg' }, { label: 'Diagram description (text)', icon: 'file-text', action: 'arch-download-txt' }], { label: 'Download' }));
      menu.addEventListener('click', function (ev) {
        var b = ev.target.closest('[data-action]');
        if (!b) return;
        ev.stopPropagation();
        download(ctx, tab, b.getAttribute('data-action') === 'arch-download-txt' ? 'txt' : 'svg');
        ui().closePopover();
      });
      ui().popover(dl, menu.firstChild, { pad: false, placement: 'bottom-end' });
    });
  }
  function download(ctx, tab, kind) {
    var c = C(ctx);
    var name = (ctx.sys.id + '-architecture-' + tab);
    var text, type;
    if (kind === 'svg') { text = AIAE.widgets.architecture.toSvg(tab, c, ctx.sys); type = 'image/svg+xml'; name += '.svg'; }
    else {
      var lay = AIAE.widgets.architecture.layout(tab, c, ctx.sys);
      text = 'Architecture · ' + tab + ' · ' + ctx.sys.name + ' · Version 1 (AI draft)\n\n' + lay.nodes.map(function (n) { return '- ' + n.title + (n.sub ? ' — ' + n.sub : '') + ((n.reqs || []).length ? ' [' + n.reqs.join(', ') + ']' : ''); }).join('\n');
      type = 'text/plain'; name += '.txt';
    }
    try {
      var url = URL.createObjectURL(new Blob([text], { type: type }));
      var a = document.createElement('a'); a.href = url; a.download = name; a.setAttribute('data-handled', '');
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
      ui().toast({ tone: 'success', text: 'Downloaded ' + name });
    } catch (e) { ui().toast({ tone: 'error', title: "Couldn't download", text: 'Your browser blocked the download. Try again.' }); }
  }

  /* ================================================================ prototype (S22 revised) */
  AIAE.chat.defineCard('proto-version', function (ctx, ref) {
    var v = Number(ref);
    var ver = version(ctx, v);
    if (!ver) return '';
    return h`<div class="p-design-vcard"><div class="p-design-vcard__head"><strong>Prototype v${v}</strong>${ui().statusChip('ai-draft')}</div>
      <ul class="p-design-vcard__list">${(ver.changes || []).map(function (ch) { return h`<li>${icon('corner-down-right', { size: 14 })}<span><strong>${ch.screenLabel}:</strong> ${ch.note}</span></li>`; })}</ul>
      <div class="p-design-row">${ui().button({ label: 'Open v' + v + ' in a new tab', href: protoHref(ctx, v), target: '_blank', size: 'sm', variant: 'secondary', iconRight: 'external' })}${ui().button({ label: 'Select v' + v, size: 'sm', variant: 'tertiary', action: 'proto-select', data: { v: v } })}</div></div>`;
  });
  function versionRail(ctx) {
    var cur = selV(ctx), list = versions(ctx).slice().reverse();
    var ap = D(ctx).approvedVersion;
    var revising = ctx.jobs.isRunning(ctx.sys, 'design.prototype-revise');
    return h`<nav class="p-design-vrail" data-tour="prototype-versions" aria-label="Prototype versions">
      <h2 class="p-design-h3">Versions</h2>
      ${revising ? h`<div class="p-design-vitem is-pending">${raw('<span class="c-spinner c-spinner--ai" aria-hidden="true"></span>')}<div><strong>v${latest(ctx) + 1}</strong><span>AIAE is making your change…</span></div></div>` : ''}
      <ol class="p-design-vlist">${list.map(function (x) {
        return h`<li><button type="button" class="${'p-design-vitem' + (x.v === cur ? ' is-active' : '')}" data-action="proto-select" data-v="${x.v}" aria-current="${x.v === cur ? 'true' : 'false'}">
          <span class="p-design-vitem__thumb" aria-hidden="true">${AIAE.widgets.prototype.thumb((x.changes[0] || {}).screen || 'signup', { features: AIAE.design.features(ctx.sys, x.v) })}</span>
          <span class="p-design-vitem__text"><span class="p-design-vitem__row"><strong>v${x.v}</strong>${ap === x.v ? ui().statusChip('approved') : ''}</span><span class="p-design-vitem__sum">${x.summary || x.title}</span><span class="p-design-muted">${U.fmtDate(x.createdAt, mk(ctx))}</span></span></button></li>`;
      })}</ol></nav>`;
  }
  function chatPane(ctx) {
    var msgs = AIAE.chat.stageMessages(ctx, 'design');
    var revising = ctx.jobs.isRunning(ctx.sys, 'design.prototype-revise');
    var rj = job(ctx, 'design.prototype-revise');
    return h`<section class="p-design-chat" data-tour="prototype-chat" aria-label="Change requests">
      <header class="p-design-chat__head"><div><h2 class="p-design-h3">Ask for changes</h2><span class="p-design-muted">Each change you ask for becomes a new version. v1 and earlier versions stay available.</span></div></header>
      <div class="p-design-chat__body" data-preserve-scroll="proto-chat">${AIAE.chat.thread(ctx, { stageKey: THREAD, messages: msgs, emptyTitle: 'Ask for a prototype change', emptyBody: 'Describe what should change in plain words. I reply with a short plan, make the change and create the next version.', chips: [], label: 'Prototype change requests' })}
        ${revising ? h`<div class="p-design-chat__job">${ui().agentCard({ job: rj, jobKey: 'design.prototype-revise', agent: 'prototype', title: 'Prototype agent', description: 'Making v' + (latest(ctx) + 1) })}</div>` : ''}</div>
      <footer class="p-design-chat__foot">${AIAE.chat.quickReplies(P(ctx).chips || [], 'proto-chip', { label: 'Suggested changes' })}
        ${AIAE.shell && AIAE.shell.isAskOpen() ? '' : AIAE.chat.composer({ id: 'p-design-composer', action: 'proto-send', placeholder: 'Describe a change to the prototype', disabled: revising, hint: revising ? 'AIAE is making the last change. You can send the next one when it is ready.' : 'Enter to send · each request creates a new version' })}</footer>
    </section>`;
  }
  function previewCard(ctx) {
    var v = selV(ctx), ver = version(ctx, v);
    if (!ver) return '';
    var screens = P(ctx).screens || [];
    var changed = {};
    (ver.changes || []).forEach(function (ch) { changed[ch.screen] = true; });
    return h`<aside class="p-design-preview" aria-label="Preview of v${v}">
      <div class="p-design-preview__thumb">${AIAE.widgets.prototype.thumb((ver.changes[0] || {}).screen || 'lead-queue', { features: AIAE.design.features(ctx.sys, v), label: 'Prototype v' + v })}</div>
      <div class="p-design-preview__head"><h2 class="p-design-h3">Prototype v${v}</h2>${D(ctx).approvedVersion === v ? ui().statusChip('approved') : ui().statusChip('ai-draft')}</div>
      <p class="p-design-muted">${ver.title}</p>
      ${ui().button({ label: 'Open v' + v + ' in a new tab', variant: 'primary', block: true, href: protoHref(ctx, v), target: '_blank', iconRight: 'external', tour: 'open-prototype' })}
      ${v > 1 ? ui().button({ label: 'Compare with v' + (v - 1), variant: 'secondary', block: true, icon: 'arrow-right-left', action: 'proto-compare', data: { v: v } }) : ''}
      <h3 class="p-design-insec__t">${screens.length} screens</h3>
      <ul class="p-design-screens">${['Customer', 'Advisor', 'Manager'].map(function (g) {
        return h`<li class="p-design-screens__g">${g === 'Advisor' && mk(ctx) === 'IN' ? 'Sales' : g}</li>${screens.filter(function (s) { return s.group === g; }).map(function (s) {
          return h`<li><a href="${protoHref(ctx, v, { screen: s.key })}" target="_blank" rel="noopener">${icon(s.icon, { size: 14 })}<span>${s.label}</span>${changed[s.key] ? h`<span class="p-design-new">Changed</span>` : ''}</a></li>`;
        })}`;
      })}</ul>
    </aside>`;
  }
  var protoView = {
    layout: 'dashboard',
    title: function () { return 'Prototype & versions'; },
    subtitle: function () { return 'Prototype versions and requested changes.'; },
    render: function (ctx) {
      var s = simView(ctx); if (s) return s;
      if (!versions(ctx).length) return notReady(ctx, 'Prototype');
      return h`<div class="p-design-studio">${versionRail(ctx)}${chatPane(ctx)}${previewCard(ctx)}</div>${designGate(ctx)}`;
    },
    mount: function (ctx, el) { var b = el.querySelector('.p-design-chat__body'); if (b) b.scrollTop = b.scrollHeight; }
  };
  function sendRequest(ctx, text) {
    var t = String(text || '').trim();
    if (!t || !ctx.sys) return;
    if (ctx.jobs.isRunning(ctx.sys, 'design.prototype-revise')) { ui().toast({ tone: 'info', text: 'AIAE is still making the last change. Send this one when it is ready.' }); return; }
    var feature = AIAE.design.classify(t);
    var IN = mk(ctx) === 'IN';
    var plan = {
      thanksMessage: { screens: ['thanks'], notes: [IN ? 'Adds a Hindi thank-you message under the confirmation.' : 'Adds a Japanese thank-you message under the confirmation.'], title: IN ? 'Hindi thank-you message' : 'Japanese thank-you message', before: ['Confirmation text only'], after: ['Confirmation plus a thank-you message'] },
      shortConsent: { screens: ['signup'], notes: ['Shortens the consent step to one clear line and removes the life-event question.'], title: 'Shorter consent step', before: ['Long consent text and 3 survey questions'], after: ['One-line consent and 2 questions'] },
      scoreDetail: { screens: ['lead-queue'], notes: ['Shows the priority score and the top reason on every queue card.'], title: 'Priority score and reason on queue cards', before: ['Score chip only'], after: ['Score chip plus the event that raised it'] },
      custom: { screens: ['lead-queue'], notes: ['Applies your request: "' + t + '".'], title: t.length > 60 ? t.slice(0, 57) + '…' : t, before: ['As in the previous version'], after: ['Updated as requested'] }
    }[feature];
    var next = latest(ctx) + 1;
    var sesId = 'ses-proto-v' + next;
    var now = U.now();
    commit(ctx, 'Prototype change request', function (s) {
      s.threads = s.threads || {};
      (s.threads[THREAD] = s.threads[THREAD] || []).push({ id: U.uid('m'), at: now, role: 'user', text: t });
      ctx.lifecycle.startSession(s, { id: sesId, title: 'Prototype changes → v' + next, stage: 'design', view: 'prototype', at: now, messageCount: 1 });
      s.design.pending = { text: t, feature: feature, title: plan.title, screens: plan.screens, screenLabels: plan.screens.map(function (k) { return screenLabel(ctx, k); }), notes: plan.notes, before: plan.before, after: plan.after, sessionId: sesId };
    });
    (function () {
      commit(ctx, 'AIAE plan', function (s) {
        var lines = plan.screens.map(function (k, i) { return '- ' + screenLabel(ctx, k) + ': ' + plan.notes[i]; });
        s.threads[THREAD].push({ id: U.uid('m'), at: U.now(), role: 'assistant', text: 'Here is my plan for v' + next + ':\n' + lines.join('\n') + '\n- Consent and contact rules stay as approved.\n\nI\'m starting now. v' + latest(ctx) + ' stays available.' });
        ctx.lifecycle.updateSession(s, sesId, { messageCount: 2 });
      });
      ctx.jobs.start(ctx.sys.id, 'design.prototype-revise');
    })();
  }

  /* ================================================================ review (S23) */
  function coverageRows(ctx) {
    var c = C(ctx);
    return (c.requirements || []).map(function (r) {
      var cov = (c.coverage || []).filter(function (x) { return x.req === r.id; })[0] || {};
      return { req: r, part: cov.part ? AIAE.widgets.architecture.part(c, cov.part) : null, partId: cov.part, screen: cov.screen || null };
    });
  }
  var reviewView = {
    layout: 'dashboard',
    title: function () { return 'Review and approve the design'; },
    subtitle: function (ctx) { return 'Check that every requirement appears in both the architecture and the prototype. Approving unlocks the build plan.'; },
    render: function (ctx) {
      var s = simView(ctx); if (s) return s;
      if (!hasDesign(ctx)) return notReady(ctx, 'The design');
      var c = C(ctx), d = D(ctx), rows = coverageRows(ctx);
      var rv = reviewV(ctx), ver = version(ctx, rv) || {};
      var gaps = rows.filter(function (r) { return !r.part || !r.screen; });
      var comments = d.comments || [];
      var open = comments.filter(function (x) { return !x.resolved; });
      var isApproved = approved(ctx);
      var g = gate(ctx);
      var archC = comments.filter(function (x) { return /^Architecture/.test(x.target || ''); }).length;
      var protoC = comments.length - archC;
      var user = ctx.user;
      var readiness = [
        { label: 'Architecture drafted', ok: !!art(ctx, 'art-architecture'), href: href(ctx, 'architecture') },
        { label: 'Prototype v' + rv + ' selected for approval', ok: !!ver.v, href: href(ctx, 'prototype') },
        { label: gaps.length ? U.plural(gaps.length, 'requirement') + ' not covered' : 'All ' + rows.length + ' requirements covered', ok: !gaps.length },
        { label: open.length ? U.plural(open.length, 'open comment') + ' to resolve' : 'Comments resolved', ok: !open.length }
      ];
      return h`<div class="p-design-review">
        ${isApproved ? ui().banner({ tone: 'success', title: 'Design approved · prototype v' + rv, body: 'Approved by ' + AIAE.model.personName(g.approvedBy) + ' · ' + U.fmtDateTime(g.approvedAt, mk(ctx)) + '. The build plan is unlocked.', actions: [{ label: 'Continue to the build plan', variant: 'primary', href: ctx.nav.stageHref(ctx.sys, 'plan'), iconRight: 'arrow-right' }] }) : ''}
        <div class="p-design-approver">${ui().personChip(user ? user.id : ctx.session.userId, 'designReviewers', { ctx: ctx })}<span class="p-design-muted">${isApproved ? 'Design reviewers approve this step.' : 'You are reviewing as Design Reviewer · signed in with MetLife SSO'}</span></div>
        <div class="p-design-summary">
          <article class="p-design-sumcard"><div class="p-design-sumcard__thumb" aria-hidden="true">${archMini(ctx)}</div><div><h3 class="p-design-h3">Architecture · Version 1</h3><p class="p-design-muted">${(c.decisions || []).length} key decisions · ${U.plural(archC, 'comment')}</p>${ui().linkButton({ label: 'Open architecture', href: href(ctx, 'architecture'), iconRight: 'arrow-right' })}</div></article>
          <article class="p-design-sumcard"><div class="p-design-sumcard__thumb" aria-hidden="true">${AIAE.widgets.prototype.thumb('lead-queue', { features: AIAE.design.features(ctx.sys, rv) })}</div><div><h3 class="p-design-h3">Prototype v${rv}</h3><p class="p-design-muted">9 screens · ${U.plural(protoC, 'comment')}</p>
            ${!isApproved && versions(ctx).length > 1 ? h`<div class="p-design-vpick">${ui().segmented({ name: 'reviewV', label: 'Prototype version to approve', items: versions(ctx).map(function (x) { return { key: String(x.v), label: 'v' + x.v }; }), active: String(rv), action: 'review-version', size: 'sm' })}</div>` : ''}
            ${ui().linkButton({ label: 'Open v' + rv + ' in a new tab', href: protoHref(ctx, rv), iconRight: 'external' })}</div></article>
        </div>
        <section class="p-design-panel" data-tour="coverage-matrix" aria-labelledby="p-design-cov-t">
          <div class="p-design-panel__head"><h2 class="p-design-h2" id="p-design-cov-t">Requirements coverage</h2>${gaps.length ? ui().statusChip({ label: U.plural(gaps.length, 'gap'), tone: 'warning' }) : ui().statusChip({ label: 'All ' + rows.length + ' covered', tone: 'success', icon: 'check' })}</div>
          ${ui().table({ caption: 'Each requirement mapped to an architecture part and a prototype screen', captionHidden: true, compact: true, columns: [
            { key: 'req', label: 'Requirement', render: function (r) { return h`<span class="p-design-covreq">${ui().reqChip(r.req.id)}<span>${r.req.title}</span></span>`; } },
            { key: 'part', label: 'Architecture part', render: function (r) { return r.part ? h`<a class="p-design-cov" href="${href(ctx, 'architecture', { node: r.partId })}">${icon('check-circle', { size: 14 })}${r.part.title}</a>` : h`<span class="p-design-gapcell">${icon('alert-triangle', { size: 14 })}Missing</span>`; } },
            { key: 'screen', label: 'Prototype screen', render: function (r) { return r.screen ? h`<a class="p-design-cov" href="${protoHref(ctx, rv, { screen: r.screen })}" target="_blank" rel="noopener">${icon('check-circle', { size: 14 })}${screenLabel(ctx, r.screen)}</a>` : h`<span class="p-design-gapcell">${icon('alert-triangle', { size: 14 })}Missing</span>`; } }
          ], rows: rows.map(function (r) { r.id = r.req.id; return r; }) })}
          ${gaps.length ? h`<p class="p-design-gaptext">${icon('alert-triangle', { size: 14 })}Approval is blocked until every requirement has a part and a screen.</p>` : ''}
        </section>
        <div class="p-design-cols">
          <section class="p-design-panel"><h2 class="p-design-h2">Open questions & risks</h2><ul class="p-design-qs">${(c.openQuestions || []).map(function (q) { return h`<li>${ui().tag({ label: q.kind === 'risk' ? 'Risk' : q.kind === 'gap' ? 'Gap' : 'Question', tone: q.kind === 'risk' ? 'warning' : 'info' })}<span>${q.text}</span>${ui().personChip(q.owner, null, { size: 20, inline: true })}</li>`; })}</ul></section>
          <section class="p-design-panel"><h2 class="p-design-h2">Comments (${comments.length})</h2>
            <ul class="p-design-clist">${comments.map(function (cm, i) {
              return h`<li class="${cm.resolved ? 'is-resolved' : ''}"><div class="p-design-clist__head">${ui().personChip(cm.author, null, { size: 20, inline: true })}<span class="p-design-muted">${cm.target}</span></div><p>${cm.text}</p>
                <div class="p-design-clist__foot">${cm.resolved ? h`<span class="p-design-resolved">${icon('check-circle', { size: 14 })}${cm.resolution || 'Resolved'}</span>` : h`${ui().checkbox({ name: 'inc-' + cm.id, label: 'Include in a change request', checked: !!cm.include, action: 'review-include', data: { id: cm.id } })}${isApproved ? '' : ui().button({ label: 'Resolve', size: 'sm', variant: 'tertiary', icon: 'check', action: 'review-resolve', data: { id: cm.id } })}`}</div></li>`;
            })}</ul></section>
        </div>
        ${ui().gateBar(ctx, 'design', {
          readiness: readiness,
          primaryLabel: 'Approve design (prototype v' + rv + ')',
          targets: [{ value: 'architecture', label: 'Architecture' }, { value: 'prototype', label: 'Prototype v' + rv }, { value: 'both', label: 'Both' }],
          prefill: { problem: open.filter(function (x) { return x.include; }).map(function (x) { return x.target + ': ' + x.text; }).join('\n') },
          approveConfirm: { body: 'You are approving the architecture (Version 1) and prototype v' + rv + '. Other prototype versions stay as drafts.', startsNext: ['Approving unlocks the build plan.'] }
        })}
      </div>`;
    }
  };

  /* ================================================================ page */
  AIAE.page('design', {
    stage: 'design', requiresSystem: true,
    layout: function (ctx, v) { return v === 'architecture' ? 'canvas' : 'dashboard'; },
    views: { start: startView, architecture: archView, prototype: protoView },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'design'); },
    actions: {
      'design-sim-retry': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
      'design-start': function (ctx) {
        AIAE.jobs.startGroup(ctx.sys.id, JOBS);
        ui().toast({ tone: 'ai', title: 'Design started', text: 'Two agents are drafting the architecture and the prototype.' });
      },
      'design-retry': function (ctx, el) {
        var k = el.dataset.job;
        if (k) AIAE.jobs.start(ctx.sys.id, k); else JOBS.forEach(function (j) { if (job(ctx, j).status !== 'done') AIAE.jobs.start(ctx.sys.id, j); });
      },
      'design-more': function (ctx, el) {
        ui().popover(el, ui().menu([{ label: 'Ask AIAE to redo the design', icon: 'refresh', action: 'design-redo' }, { label: 'View approval record', icon: 'history', action: 'gate-record', data: { gate: 'design' } }], { label: 'Design actions' }), { pad: false, placement: 'bottom-end' });
      },
      'design-redo': function (ctx) {
        ui().editGuard(ctx, 'design', { what: 'the design', reason: 'Asked AIAE to redo the design' }).then(function (ok) {
          if (!ok) return;
          AIAE.jobs.startGroup(ctx.sys.id, JOBS);
          ui().toast({ tone: 'ai', text: 'AIAE is redoing the design. Existing versions stay available.' });
        });
      },
      'arch-tab': function (ctx, el) { ctx.nav.setView('architecture', { tab: el.dataset.key === 'journey' ? null : el.dataset.key, node: null }); },
      'arch-node': function (ctx, el) {
        var id = el.dataset.node;
        AIAE.shell.openAsk(false);
        ctx.nav.setView('architecture', { node: ctx.params.node === id ? null : id });
      },
      'arch-close': function (ctx) { ctx.nav.setView('architecture', { node: null }); },
      'arch-fullscreen': function (ctx) {
        var tab = archTab(ctx);
        var t = (C(ctx).tabs || []).filter(function (x) { return x.key === tab; })[0] || {};
        ui().modal.open({ title: 'Architecture · ' + (t.label || ''), description: t.purpose, size: 'lg', className: 'p-design-fullmodal', body: raw('<div class="p-design-fullcanvas"></div>'), secondary: 'Close',
          onOpen: function (d) { var el = d.querySelector('.p-design-fullcanvas'); setTimeout(function () { AIAE.widgets.architecture.render(el, tab, { content: C(ctx), sys: ctx.sys, id: 'archfs-' + tab, nodeAction: 'arch-node-fs', markerId: 'archfs' }); }, 50); } });
      },
      'arch-node-fs': function (ctx, el) { ui().modal.close(); ctx.nav.setView('architecture', { node: el.dataset.node }); },
      'proto-select': function (ctx, el) {
        var v = Number(el.dataset.v);
        commit(ctx, 'Select prototype version', function (s) { s.design.selectedVersion = v; });
        ctx.nav.setView('prototype', { v: v });
      },
      'design-review-architecture': function (ctx) {
        commit(ctx, 'Review architecture', function (s) { var a = AIAE.lifecycle.artifact(s, 'art-architecture'); if (a) { a.reviewed = true; a.reviewedAt = U.now(); a.reviewedBy = ctx.user ? ctx.user.id : ctx.session.userId; } });
        ui().toast({ tone: 'success', text: 'Architecture marked reviewed.' });
      },
      'design-review-prototype': function (ctx) {
        var v = selV(ctx);
        commit(ctx, 'Review prototype v' + v, function (s) { var a = AIAE.lifecycle.artifact(s, 'art-prototype-v' + v); if (a) { a.reviewed = true; a.reviewedAt = U.now(); a.reviewedBy = ctx.user ? ctx.user.id : ctx.session.userId; } s.design.reviewVersion = v; });
        ui().toast({ tone: 'success', text: 'Prototype v' + v + ' marked reviewed.' });
      },
      'proto-chip': function (ctx, el) { sendRequest(ctx, el.dataset.value); },
      'proto-compare': function (ctx, el) {
        var v = Number(el.dataset.v), ver = version(ctx, v);
        if (!ver) return;
        ui().modal.open({ title: 'Compare v' + v + ' with v' + (v - 1), description: U.plural((ver.changes || []).length, 'screen') + ' changed. Every other screen is the same as v' + (v - 1) + '.', size: 'md',
          body: h`<ul class="p-design-compare">${(ver.changes || []).map(function (ch) { return h`<li><h3 class="p-design-h3">${ch.screenLabel}</h3><div class="p-design-compare__cols"><div><span class="p-design-compare__l">v${v - 1}</span><p>${ch.before}</p></div>${icon('arrow-right', { size: 16 })}<div><span class="p-design-compare__l is-new">v${v}</span><p>${ch.after}</p></div></div><p class="p-design-muted">${ch.note}</p></li>`; })}</ul>`,
          primary: { label: 'Open v' + v + ' in a new tab' }, secondary: 'Close',
          onPrimary: function () { window.open(protoHref(ctx, v), '_blank', 'noopener'); return true; } });
      },
      'review-version': function (ctx, el) { var v = Number(el.dataset.value); commit(ctx, 'Choose version to approve', function (s) { s.design.reviewVersion = v; s.design.selectedVersion = v; }); },
      'review-include': function (ctx, el) { var id = el.dataset.id, on = !!el.checked; commit(ctx, 'Include comment', function (s) { (s.design.comments || []).forEach(function (c) { if (c.id === id) c.include = on; }); }); },
      'review-resolve': function (ctx, el) {
        var id = el.dataset.id;
        commit(ctx, 'Resolve comment', function (s) { (s.design.comments || []).forEach(function (c) { if (c.id === id) { c.resolved = true; c.resolution = 'Resolved by ' + (ctx.user ? ctx.user.name : 'you'); } }); AIAE.design.syncMilestones(s, AIAE.content(s, 'design')); });
      }
    },
    forms: {
      'proto-send': function (ctx, form, data) { sendRequest(ctx, data.message); },
      'design-add-comment': function (ctx, form, data) {
        var text = String(data.text || '').trim();
        if (!text) { ui().toast({ tone: 'warning', text: 'Write the comment first.' }); return; }
        var p = AIAE.widgets.architecture.part(C(ctx), data.node);
        commit(ctx, 'Add comment', function (s) {
          s.design.comments = s.design.comments || [];
          s.design.comments.push({ id: U.uid('cm'), node: data.node, target: 'Architecture · ' + p.title, author: ctx.user ? ctx.user.id : ctx.session.userId, text: text, resolved: false, at: U.now() });
          AIAE.design.syncMilestones(s, AIAE.content(s, 'design'));
        });
        ui().toast({ tone: 'success', text: 'Comment added. Resolve it before approving the prototype.' });
      }
    }
  });

  /* Approving the design approves the chosen prototype version only. */
  AIAE.bus.on('gate:approved', function (e) {
    if (!e || e.gate !== 'design') return;
    AIAE.store.commit('Approve prototype version', function (st) {
      var s = st.systems[e.sysId]; if (!s) return;
      var v = s.design.reviewVersion || AIAE.design.latest(s);
      s.design.approvedVersion = v;
      (s.artifacts || []).forEach(function (a) { if (a.kind === 'prototype' && a.version !== v && a.status === 'approved') { a.status = 'draft'; a.approvedBy = null; } });
    });
  });
  AIAE.bus.on('job', function (e) {
    if (!e || e.type !== 'done') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || ctx.sys.id !== e.sysId) return;
    if (e.key === 'design.prototype-revise') {
      var v = AIAE.design.latest(ctx.sys);
      ui().toast({ tone: 'success', title: 'Prototype v' + v + ' is ready', action: { label: 'Open in a new tab', onClick: function () { window.open(ctx.nav.href('prototype', { sys: ctx.sys.id, v: v }), '_blank', 'noopener'); } } });
      if (ctx.view === 'prototype') ctx.nav.setView('prototype', { v: v });
    }
  });
  AIAE.bus.on('job-group', function (e) {
    var ctx = AIAE.ctx();
    if (!e || e.status !== 'done' || !ctx.sys || ctx.sys.id !== e.sysId || e.group !== JOBS.join('+')) return;
    ui().toast({ tone: 'success', title: 'Design drafts ready', text: 'Open the architecture first, then try the prototype.' });
  });
})();
