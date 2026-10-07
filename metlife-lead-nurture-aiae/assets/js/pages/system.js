/* AIAE Lead Nurturing — pages/system.js. Owner: package B1.
 * S14 System home (card-based hub, the landing page for every system; never code) and S46 system settings.
 * Reads sys.context (sources, questions), sys.artifacts, sys.sessions, gates and milestones; works with any of them empty. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;

  var CONTEXT_KINDS = [
    ['context-summary', 'Context summary'], ['source-register', 'Source register'], ['journey-map', 'Lead journey map'],
    ['requirements-draft', 'Requirements draft'], ['mapping-draft', 'Data mapping draft'], ['assumptions', 'Assumptions and open questions']
  ];
  var DESIGNED = [
    { kind: 'requirements', title: 'Requirements', icon: 'list-check', stage: 'requirements', view: 'review', after: 'Created after the context package is approved' },
    { kind: 'data-mapping', title: 'Data mapping', icon: 'arrow-right-left', stage: 'data', view: 'mapping', after: 'Created after requirements are approved' },
    { kind: 'database-design', title: 'Database design', icon: 'database', stage: 'data', view: 'model', after: 'Created after requirements are approved' },
    { kind: 'architecture', title: 'Architecture diagram', icon: 'systems', stage: 'design', view: 'architecture', after: 'Created when design starts' },
    { kind: 'build-plan', title: 'Build plan', icon: 'plan', stage: 'plan', view: 'plan', after: 'Created after the design is approved' },
    { kind: 'test-scenarios', title: 'Test scenarios', icon: 'flask', stage: 'plan', view: 'tests', after: 'Created after the design is approved' }
  ];
  var PROTO_SUMMARY = {
    1: 'First draft from the approved design',
    2: 'Advisor queue sorted by priority score · Clearer consent wording on the sign-up form (Japanese and English)'
  };
  var ART_STATUS = { drafting: 'drafting', draft: { label: 'Draft', tone: 'ai' }, approved: 'approved', 'needs-input': 'needs-review', stale: { label: 'Needs redo', tone: 'warning' } };

  /* ---------------------------------------------------------------- helpers */
  function arr(x) { return Array.isArray(x) ? x : []; }
  function L(ctx) { return ctx.lifecycle; }
  function cpIdx(sys) { return sys.checkpoint ? AIAE.CHECKPOINTS.indexOf(sys.checkpoint) : -1; }
  function reached(sys, cp) { return cpIdx(sys) >= AIAE.CHECKPOINTS.indexOf(cp); }
  function ms(sys, stage, id) { return !!(sys.milestones && sys.milestones[stage] && sys.milestones[stage][id] >= 0.999); }
  function gate(sys, k) { return (sys.gates && sys.gates[k]) || { status: 'locked' }; }
  function approved(sys, k) { return gate(sys, k).status === 'approved'; }
  function personName(id) { var p = AIAE.person(id); return p ? p.name : (id || ''); }
  function pageHref(ctx, stage, view, extra) { var st = AIAE.stage(stage); return ctx.nav.href(st ? st.page : 'system', Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function artsOf(sys, kind) { return arr(sys.artifacts).filter(function (a) { return a.kind === kind; }); }
  function artChip(ui, a) { var s = ART_STATUS[a.status] || a.status || 'draft'; return ui.statusChip(s); }
  function when(ts, sys) { return ts ? U.fmtDate(ts, sys.market) : ''; }

  /* ---------------------------------------------------------------- overview: header */
  function header(ctx) {
    var ui = ctx.ui, sys = ctx.sys;
    var prog = L(ctx).progress(sys);
    var inUse = sys.status === 'in-use';
    var next = L(ctx).nextStep(sys, ctx.user);
    var tags = arr(sys.journeys).map(function (j) { return ui.tag({ kind: 'journey', label: j }); })
      .concat(arr(sys.channels).map(function (c) { return ui.tag({ kind: 'channel', label: c.label, tier: c.tier === 'future' ? 'future' : null, icon: c.id === 'email' ? 'mail' : c.id === 'whatsapp' ? 'chat-phone' : c.id === 'line' ? 'message' : 'sms' }); }));
    var stageName = inUse ? ((AIAE.market(sys.market) || {}).monitoringChip || 'In use') : AIAE.stageLabel(prog.currentStage, sys.market);
    var primary = next.kind === 'wait' ? 'secondary' : 'primary';
    var btnLabel = next.kind === 'approve' ? 'Review and approve' : next.kind === 'wait' ? 'See progress' : next.kind === 'monitor' ? 'Open monitoring' : next.kind === 'send' ? 'Review and send' : 'Continue';
    return h`<section class="p-system-head">
      <div class="p-system-head__main">
        <p class="p-system-head__eyebrow">System home</p>
        <h1 class="p-system-head__title" id="s-page-title">${sys.name}</h1>
        <p class="p-system-head__desc">${sys.description}</p>
        <div class="p-system-head__tags">${ui.marketTag(sys.market)}${tags}</div>
      </div>
      <aside class="p-system-next" data-tour="next-step" aria-label="Your next step">
        <div class="p-system-next__top">
          ${ui.progressRing(inUse ? 100 : prog.overallPct, { size: 64, tone: inUse ? 'success' : null, label: 'Overall progress' })}
          <div class="p-system-next__prog"><span class="p-system-next__k">${inUse ? 'In use' : 'Overall progress'}</span><span class="p-system-next__v">${stageName}</span><span class="p-system-next__s">${inUse ? 'Version ' + ((sys.revision && sys.revision.live) || 1) + ' running' : 'Stage ' + (AIAE.stages.map(function (s) { return s.key; }).indexOf(prog.currentStage) + 1) + ' of ' + (AIAE.stages.length - 1)}</span></div>
        </div>
        <div class="p-system-next__body"><span class="p-system-next__k">Your next step</span><span class="p-system-next__label">${next.label}</span></div>
        ${ui.button({ label: btnLabel, variant: primary, block: true, iconRight: 'arrow-right', href: next.href })}
      </aside>
    </section>`;
  }

  /* ---------------------------------------------------------------- since your last visit */
  function sinceLastVisit(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var first = !(ctx.session.firstRun && ctx.session.firstRun.welcome === false);
    var since = ctx.session.lastSeenAt;
    if (first || !since) return '';
    var items = [];
    arr(sys.audit).filter(function (a) { return a.at > since && a.action !== 'created'; }).slice(-12).reverse().forEach(function (a) {
      if (items.length >= 3) return;
      items.push({ icon: /approv|sign/.test(a.action) ? 'user-check' : a.actor && a.actor.type === 'agent' ? 'sparkles' : 'history', text: a.detail || a.action, at: a.at });
    });
    if (items.length < 3) {
      arr(sys.artifacts).filter(function (a) { return (a.updatedAt || a.createdAt) > since; }).slice(-3).forEach(function (a) {
        if (items.length < 3) items.push({ icon: 'sparkles', text: 'AIAE created ' + a.title + ' · Version ' + (a.version || 1), at: a.updatedAt || a.createdAt });
      });
    }
    if (!items.length) return '';
    return h`<section class="p-system-since" aria-labelledby="p-system-since-t"><h2 class="p-system-since__title" id="p-system-since-t">${ui.icon('clock', { size: 16 })}<span>Since your last visit</span></h2>
      <ul class="p-system-since__list">${items.map(function (it) { return h`<li>${ui.icon(it.icon, { size: 14 })}<span>${it.text}</span><span class="p-system-since__at">${U.relTime(it.at)}</span></li>`; })}</ul></section>`;
  }

  /* ---------------------------------------------------------------- story timeline */
  function story(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var m = AIAE.market(sys.market) || {};
    var protos = artsOf(sys, 'prototype');
    var firstSession = arr(sys.sessions).filter(function (s) { return s.stage === 'context'; })[0];
    var nodes = [
      { label: 'Inputs', done: reached(sys, 'context.analysing') || arr(sys.context && sys.context.sources).length > 0, at: sys.createdAt, href: pageHref(ctx, 'context', 'analysis') },
      { label: 'Understanding', done: ms(sys, 'context', 'analysisDone'), href: pageHref(ctx, 'context', 'analysis') },
      { label: 'Conversation', done: ms(sys, 'context', 'questionsResolved'), at: firstSession && firstSession.endedAt, href: pageHref(ctx, 'context', 'questions') },
      { label: 'Context package', done: approved(sys, 'context'), at: gate(sys, 'context').approvedAt, href: pageHref(ctx, 'context', 'documents') },
      { label: 'Designs', done: approved(sys, 'design'), at: gate(sys, 'design').approvedAt, href: approved(sys, 'requirements') ? pageHref(ctx, 'data', ctx.nav.bestView(sys, 'data')) : pageHref(ctx, 'requirements', 'review') },
      { label: 'Prototype', done: protos.length > 0, at: protos[0] && protos[0].createdAt, href: pageHref(ctx, 'design', 'prototype') },
      { label: 'Build', done: approved(sys, 'code'), at: gate(sys, 'code').approvedAt, href: pageHref(ctx, 'build', ctx.nav.bestView(sys, 'build')) },
      { label: 'User testing', done: approved(sys, 'uat'), at: gate(sys, 'uat').approvedAt, href: pageHref(ctx, 'uat', ctx.nav.bestView(sys, 'uat')) },
      { label: m.goLiveMode === 'pilot' ? 'Go live' : 'Hand over', done: approved(sys, 'golive'), at: gate(sys, 'golive').approvedAt, href: pageHref(ctx, 'golive', 'readiness') },
      { label: 'Monitor', done: false, live: sys.status === 'in-use', href: ctx.nav.href('operations', { sys: sys.id, view: 'overview' }) }
    ];
    var cur = -1;
    nodes.forEach(function (n, i) { if (cur === -1 && !n.done) cur = i; });
    return h`<section class="p-system-story" data-tour="story-timeline" aria-labelledby="p-system-story-t">
      <h2 class="p-system-sec__title" id="p-system-story-t">The story so far</h2>
      <ol class="p-system-story__list">${nodes.map(function (n, i) {
        var st = n.done ? 'done' : (i === cur ? (n.live ? 'live' : 'current') : 'upcoming');
        var mark = st === 'done' ? ui.icon('check', { size: 12 }) : st === 'live' ? ui.icon('activity', { size: 12 }) : raw('<span class="p-system-story__pip"></span>');
        var sub = st === 'done' ? (n.at ? when(n.at, sys) : 'Done') : st === 'current' ? 'Now' : st === 'live' ? 'Running' : 'Next';
        var inner = h`<span class="p-system-story__dot" aria-hidden="true">${mark}</span><span class="p-system-story__label">${n.label}</span><span class="p-system-story__sub">${sub}</span><span class="sr-only">, ${st === 'upcoming' ? 'not started' : st}</span>`;
        return h`<li class="p-system-story__node" data-status="${st}">${st === 'upcoming' ? h`<span class="p-system-story__in">${inner}</span>` : h`<a class="p-system-story__in" href="${n.href}"${raw(st === 'current' ? ' aria-current="step"' : '')}>${inner}</a>`}</li>`;
      })}</ol>
    </section>`;
  }

  /* ---------------------------------------------------------------- your inputs */
  function inputs(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var c = sys.context || {};
    var sources = arr(c.sources);
    var qs = arr(c.questions);
    var answered = qs.filter(function (q) { return q.status === 'answered'; }).length;
    var total = qs.length || (sys.metrics && sys.metrics.questions) || 0;
    if (!qs.length && ms(sys, 'context', 'questionsResolved')) answered = total;
    var ses = arr(sys.sessions).filter(function (s) { return s.stage === 'context'; })[0];
    var chips = sources.slice(0, 6).map(function (s) {
      return h`<li class="p-system-file" title="${s.name}">${ui.icon(ui.fileIcon(s.name), { size: 14 })}<span>${s.name}</span></li>`;
    });
    var docs = h`<article class="p-system-card"><header class="p-system-card__head"><span class="p-system-card__icon" aria-hidden="true">${ui.icon('file-text', { size: 18 })}</span><div><h3 class="p-system-card__title">Documents you uploaded</h3><p class="p-system-card__meta">${U.plural(sources.length, 'document')}</p></div></header>
      ${sources.length ? h`<ul class="p-system-files">${chips}</ul>${sources.length > 6 ? h`<p class="p-system-card__meta">and ${sources.length - 6} more</p>` : ''}` : h`<p class="p-system-card__empty">No documents yet. Add a brief or BRD and AIAE starts reading.</p>`}
      <a class="p-system-card__link" href="${pageHref(ctx, 'context', 'analysis')}">${sources.length ? 'See what AIAE understood' : 'Add your starting documents'}${ui.icon('arrow-right', { size: 14 })}</a></article>`;
    var answers = h`<article class="p-system-card"><header class="p-system-card__head"><span class="p-system-card__icon" aria-hidden="true">${ui.icon('message', { size: 18 })}</span><div><h3 class="p-system-card__title">Your answers</h3><p class="p-system-card__meta">${total ? answered + ' of ' + total + ' questions answered' : 'No questions yet'}</p></div></header>
      ${total ? ui.progressBar(U.pct(answered, total), { size: 4, label: 'Questions answered' }) : ''}
      <p class="p-system-card__empty">${ses ? (ses.title + (ses.outcome ? ' · ' + ses.outcome : '')) : (ms(sys, 'context', 'analysisDone') ? 'AIAE asks one question at a time about what is still missing.' : 'Questions start after AIAE has read your documents.')}</p>
      <a class="p-system-card__link" href="${pageHref(ctx, 'context', 'questions')}">${ses ? 'Open the conversation' : 'Go to the conversation'}${ui.icon('arrow-right', { size: 14 })}</a></article>`;
    var setupRows = [
      { label: 'Data sources', value: arr(sys.leadSources).map(function (s) { return s.label; }).join(' · ') },
      { label: 'Channels', value: arr(sys.channels).map(function (ch) { return ch.label + (ch.tier === 'future' ? ' (future)' : ''); }).join(' · ') },
      { label: 'Journeys', value: arr(sys.journeys).join(' · ') },
      { label: 'Ready leads go to', value: sys.handoff && sys.handoff.destination }
    ];
    var setup = h`<article class="p-system-card"><header class="p-system-card__head"><span class="p-system-card__icon" aria-hidden="true">${ui.icon('workflow', { size: 18 })}</span><div><h3 class="p-system-card__title">Lead nurturing setup</h3><p class="p-system-card__meta">From the setup questions</p></div></header>
      ${ui.dl(setupRows, { stacked: true, className: 'p-system-dl' })}
      <a class="p-system-card__link" href="${ctx.nav.systemHref(sys, { view: 'settings' })}">Edit system details${ui.icon('arrow-right', { size: 14 })}</a></article>`;
    return h`<section class="p-system-sec" aria-labelledby="p-system-inputs-t"><h2 class="p-system-sec__title" id="p-system-inputs-t">Your inputs</h2><p class="p-system-sec__sub">What you gave AIAE to work from.</p>
      <div class="p-system-grid3" data-tour="inputs-cards">${docs}${answers}${setup}</div></section>`;
  }

  /* ---------------------------------------------------------------- context package */
  function contextPackage(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var arts = arr(sys.artifacts).filter(function (a) { return a.stage === 'context'; });
    var g = gate(sys, 'context');
    var status = L(ctx).gateStatusText(sys, 'context', ctx.user);
    var has = arts.length > 0;
    var list = CONTEXT_KINDS.map(function (k) {
      var a = arts.filter(function (x) { return x.kind === k[0] || x.title === k[1]; })[0];
      return h`<li class="p-system-pkg__item${a ? '' : ' is-muted'}">${ui.icon(a ? 'file-text' : 'circle-dashed', { size: 14 })}<span>${a ? a.title : k[1]}</span>${a ? h`<span class="p-system-pkg__v">Version ${a.version || 1}</span>` : ''}</li>`;
    });
    var extra = arts.filter(function (a) { return !CONTEXT_KINDS.some(function (k) { return k[0] === a.kind || k[1] === a.title; }); });
    return h`<section class="p-system-sec" aria-labelledby="p-system-ctx-t"><h2 class="p-system-sec__title" id="p-system-ctx-t">Context package</h2><p class="p-system-sec__sub">What AIAE wrote from your inputs. The Data Owner approves it before anything is designed.</p>
      <article class="p-system-card p-system-pkg${has ? '' : ' is-pending'}" data-tour="context-card">
        <header class="p-system-card__head"><span class="p-system-card__icon is-ai" aria-hidden="true">${ui.icon('layers', { size: 18 })}</span><div><h3 class="p-system-card__title">${has ? U.plural(arts.length, 'AIAE document') : 'Not created yet'}</h3><p class="p-system-card__meta">${has ? 'Drafted by AIAE from ' + U.plural(arr(sys.context && sys.context.sources).length || (sys.metrics && sys.metrics.files) || 0, 'source') : 'Created after the conversation'}</p></div>
          ${g.status === 'approved' ? ui.statusChip({ label: 'Approved by ' + personName(g.approvedBy) + ' · ' + when(g.approvedAt, sys), tone: 'success', icon: 'check' }) : has ? ui.statusChip({ label: status, tone: g.status === 'awaiting' ? 'info' : 'ai' }) : ui.statusChip('not-started')}</header>
        <ul class="p-system-pkg__list">${list}${extra.map(function (a) { return h`<li class="p-system-pkg__item">${ui.icon('file-text', { size: 14 })}<span>${a.title}</span></li>`; })}</ul>
        ${has ? ui.button({ label: 'Open the context package', variant: 'secondary', iconRight: 'arrow-right', href: pageHref(ctx, 'context', 'documents') }) : ''}
      </article></section>`;
  }

  /* ---------------------------------------------------------------- designed by AIAE */
  function designed(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var cards = DESIGNED.map(function (d) {
      var list = artsOf(sys, d.kind);
      var a = list[list.length - 1];
      var sg = AIAE.stage(d.stage).gate;
      if (!a && approved(sys, sg)) a = { title: d.title, version: gate(sys, sg).version || 1, status: 'approved', approvedBy: gate(sys, sg).approvedBy };
      if (!a) {
        return h`<article class="p-system-art is-pending"><span class="p-system-art__icon" aria-hidden="true">${ui.icon(d.icon, { size: 18 })}</span><div class="p-system-art__text"><h3 class="p-system-art__title">${d.title}</h3><p class="p-system-art__meta">${d.after}</p></div>${ui.statusChip('not-started')}</article>`;
      }
      return h`<article class="p-system-art"><span class="p-system-art__icon is-ai" aria-hidden="true">${ui.icon(d.icon, { size: 18 })}</span>
        <div class="p-system-art__text"><h3 class="p-system-art__title"><a href="${a.href || pageHref(ctx, d.stage, d.view)}">${a.title || d.title}</a></h3>
        <p class="p-system-art__meta">Version ${a.version || 1}${a.approvedBy ? ' · Approved by ' + personName(a.approvedBy) : (a.createdAt ? ' · Created ' + U.relTime(a.createdAt) : '')}</p></div>${artChip(ui, a)}</article>`;
    });
    return h`<section class="p-system-sec" aria-labelledby="p-system-des-t"><h2 class="p-system-sec__title" id="p-system-des-t">Designed by AIAE</h2><p class="p-system-sec__sub">Each design appears here as AIAE creates it. Open one to check it.</p>
      <div class="p-system-grid3" data-tour="artifacts-cards">${cards}</div></section>`;
  }

  /* ---------------------------------------------------------------- prototype */
  function thumb(v, mk) {
    var jp = mk !== 'IN';
    return h`<div class="p-system-thumb" aria-hidden="true"><div class="p-system-thumb__bar"><span></span><span></span><span></span><em>Prototype v${v}</em></div>
      <div class="p-system-thumb__body"><div class="p-system-thumb__form"><b>${jp ? 'ニュースレター登録' : 'Get your free guide'}</b><i></i><i></i><i class="is-short"></i><span class="p-system-thumb__check"></span><u>${jp ? '登録する' : 'Sign up'}</u></div>
      <div class="p-system-thumb__side"><b></b><i></i><i></i><i></i></div></div></div>`;
  }
  function prototypeCard(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var protos = artsOf(sys, 'prototype').slice().sort(function (a, b) { return (a.version || 1) - (b.version || 1); });
    if (!protos.length) {
      return h`<section class="p-system-sec" aria-labelledby="p-system-proto-t"><h2 class="p-system-sec__title" id="p-system-proto-t">HTML prototype</h2>
        <article class="p-system-proto is-pending" data-tour="prototype-card"><span class="p-system-proto__ph" aria-hidden="true">${ui.icon('smartphone', { size: 28 })}</span><div><h3 class="p-system-card__title">Your prototype appears after design</h3><p class="p-system-card__empty">AIAE builds a clickable HTML prototype of the lead nurturing app from the approved design. You open it in a new tab and ask for changes in chat.</p></div></article></section>`;
    }
    var latest = protos[protos.length - 1];
    var v = latest.version || protos.length;
    var summary = latest.summary || latest.changeSummary || latest.description || PROTO_SUMMARY[v] || 'Changes requested in chat';
    return h`<section class="p-system-sec" aria-labelledby="p-system-proto-t"><h2 class="p-system-sec__title" id="p-system-proto-t">HTML prototype</h2>
      <article class="p-system-proto" data-tour="prototype-card">
        ${thumb(v, sys.market)}
        <div class="p-system-proto__main">
          <div class="p-system-proto__top">${ui.statusChip({ label: 'HTML prototype is ready', tone: 'success', icon: 'check' })}${artChip(ui, latest)}</div>
          <h3 class="p-system-proto__title">Prototype v${v}</h3>
          <p class="p-system-proto__sum">${summary}</p>
          <div class="p-system-proto__actions">
            ${ui.button({ label: 'View prototype', variant: 'primary', iconRight: 'external', href: ctx.nav.href('prototype', { sys: sys.id, v: v }), target: '_blank' })}
            ${ui.button({ label: 'Request changes in chat', variant: 'secondary', icon: 'chat', href: pageHref(ctx, 'design', 'prototype') })}
          </div>
          <ol class="p-system-proto__versions" aria-label="Prototype versions">${protos.slice().reverse().map(function (p) {
            var pv = p.version || 1;
            return h`<li><a href="${ctx.nav.href('prototype', { sys: sys.id, v: pv })}" target="_blank" rel="noopener"><span class="p-system-proto__vn">v${pv}</span><span class="p-system-proto__vs">${p.summary || p.changeSummary || PROTO_SUMMARY[pv] || p.title}</span><span class="p-system-proto__vd">${when(p.createdAt, sys)}</span></a></li>`;
          })}</ol>
        </div>
      </article></section>`;
  }

  /* ---------------------------------------------------------------- conversations */
  function conversations(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var list = arr(sys.sessions).slice().sort(function (a, b) { return (b.startedAt || 0) - (a.startedAt || 0); });
    var rows = list.map(function (s) {
      var st = s.stage && AIAE.stage(s.stage);
      var isAsk = String(s.id || '').indexOf('ses-ask-') === 0;
      var href = st ? ctx.nav.href(st.page, Object.assign({ sys: sys.id }, s.view ? { view: s.view } : {}, isAsk ? { ask: '1' } : {})) : ctx.nav.systemHref(sys, isAsk ? { ask: '1' } : {});
      return h`<li class="p-system-ses"><span class="p-system-ses__icon" aria-hidden="true">${ui.icon('chat', { size: 16 })}</span>
        <div class="p-system-ses__main"><span class="p-system-ses__title">${s.title}</span><span class="p-system-ses__meta">${st ? ui.tag({ label: AIAE.stageLabel(st.key, sys.market) }) : ui.tag({ label: 'System home' })}<span>${when(s.startedAt, sys)}</span>${s.messageCount ? h`<span>${U.plural(s.messageCount, 'message')}</span>` : ''}</span></div>
        <div class="p-system-ses__out">${s.outcome ? h`${ui.icon('corner-down-right', { size: 14 })}<span>${s.outcome}</span>` : h`<span class="u-subtle">${s.endedAt ? 'Finished' : 'In progress'}</span>`}</div>
        ${ui.button({ label: 'Open', variant: 'tertiary', size: 'sm', iconRight: 'arrow-right', href: href })}</li>`;
    });
    return h`<section class="p-system-sec" aria-labelledby="p-system-ses-t"><h2 class="p-system-sec__title" id="p-system-ses-t">Conversations</h2><p class="p-system-sec__sub">Every chat with AIAE about this system, what it was about and what came out of it.</p>
      <div class="p-system-sessions" data-tour="sessions-list">${rows.length ? h`<ul class="p-system-ses__list">${rows}</ul>` : ui.emptyState({ icon: 'chat', compact: true, title: 'No conversations yet', body: 'They appear here when you chat with AIAE, starting with the context questions.' })}</div></section>`;
  }

  /* ---------------------------------------------------------------- build & release */
  function buildRelease(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var m = AIAE.market(sys.market) || {};
    if (!approved(sys, 'plan')) {
      return h`<section class="p-system-sec" aria-labelledby="p-system-br-t"><h2 class="p-system-sec__title" id="p-system-br-t">Build &amp; release</h2>
        <div class="p-system-locked">${ui.icon('lock', { size: 16 })}<span>Unlocks when the build plan and tests are approved. Code is never shown before the first build.</span></div></section>`;
    }
    var items = [
      { title: 'Test sandbox', icon: 'box', ok: ms(sys, 'build', 'sandboxReady'), stage: 'build', view: 'sandbox', text: 'Sample data only' },
      { title: 'Build', icon: 'hammer', ok: approved(sys, 'code'), stage: 'build', view: ctx.nav.bestView(sys, 'build'), text: 'Code review approved' },
      { title: 'Tests', icon: 'flask', ok: approved(sys, 'uatRelease'), stage: 'test', view: ctx.nav.bestView(sys, 'test'), text: 'Evidence report approved' },
      { title: 'User testing', icon: 'users', ok: approved(sys, 'uat'), stage: 'uat', view: ctx.nav.bestView(sys, 'uat'), text: 'Signed off' },
      { title: m.goLiveMode === 'pilot' ? 'Go live (pilot)' : 'Hand over', icon: 'rocket', ok: approved(sys, 'golive'), stage: 'golive', view: 'readiness', text: 'Approved' },
      { title: 'Monitoring', icon: 'activity', ok: sys.status === 'in-use', href: ctx.nav.href('operations', { sys: sys.id, view: 'overview' }), text: m.monitoringChip || 'In use' }
    ];
    var info = L(ctx).progress(sys).stages;
    return h`<section class="p-system-sec" aria-labelledby="p-system-br-t"><details class="p-system-br" open><summary class="p-system-br__sum"><h2 class="p-system-sec__title" id="p-system-br-t">Build &amp; release</h2>${ui.icon('chevron-down', { size: 16 })}</summary>
      <div class="p-system-grid3">${items.map(function (it) {
        var si = it.stage ? info[it.stage] : null;
        var status = it.ok ? ui.statusChip({ label: it.text, tone: 'success', icon: 'check' }) : si && si.status === 'locked' ? ui.statusChip('locked') : it.stage ? ui.statusChip({ label: (si ? si.pct : 0) + '%', tone: 'info' }) : ui.statusChip('locked');
        var href = it.href || pageHref(ctx, it.stage, it.view);
        var locked = !it.ok && (!si || si.status === 'locked') && !(it.href && it.ok);
        return h`<article class="p-system-art${locked ? ' is-pending' : ''}"><span class="p-system-art__icon" aria-hidden="true">${ui.icon(it.icon, { size: 18 })}</span><div class="p-system-art__text"><h3 class="p-system-art__title">${locked ? it.title : h`<a href="${href}">${it.title}</a>`}</h3><p class="p-system-art__meta">${AIAE.stageLabel(it.stage || 'monitor', sys.market)}</p></div>${status}</article>`;
      })}</div></details></section>`;
  }

  /* ---------------------------------------------------------------- overview view */
  function overview(ctx) {
    var ui = ctx.ui, sys = ctx.sys;
    if (ctx.sim === 'loading') return h`<div class="p-system-loading">${ui.skeleton({ kind: 'text', count: 3 })}${ui.skeleton({ kind: 'card', count: 3 })}${ui.skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'error') return ui.errorState({ title: "This system didn't load", body: 'AIAE could not read this lead nurturing system. Your work is saved. Try again.', retryAction: 'p-system-retry' });
    if (ctx.sim === 'empty') {
      var empty = AIAE.util.clone(sys);
      empty.artifacts = []; empty.sessions = []; empty.context = { sources: [], questions: [] };
      ctx = Object.assign({}, ctx, { sys: empty });
    }
    var inUse = sys.status === 'in-use';
    var m = AIAE.market(sys.market) || {};
    return h`<div class="p-system-home">
      ${header(ctx)}
      ${inUse ? ui.banner({ tone: 'success', title: m.goLiveMode === 'poc' ? 'Running in the Japan POC environment on sample traffic' : 'Running in the India pilot', body: 'Monitoring shows how leads move through the system and any suggestions AIAE has.', actions: [ui.button({ label: 'Open monitoring', variant: 'secondary', size: 'sm', href: ctx.nav.href('operations', { sys: sys.id, view: 'overview' }) })] }) : ''}
      ${sinceLastVisit(ctx)}
      ${story(ctx)}
      ${inputs(ctx)}
      <div class="p-system-split">${contextPackage(ctx)}${prototypeCard(ctx)}</div>
      ${designed(ctx)}
      ${conversations(ctx)}
      ${buildRelease(ctx)}
    </div>`;
  }

  /* ---------------------------------------------------------------- settings view */
  var APPROVER_ROLES = ['businessOwner', 'dataOwner', 'designReviewers', 'prReviewer', 'uatTech', 'uatBiz', 'deploymentOwner', 'opsOwner'];
  function settings(ctx) {
    var ui = ctx.ui, sys = ctx.sys;
    if (ctx.sim === 'loading') return ui.skeleton({ kind: 'card', count: 3 });
    if (ctx.sim === 'error') return ui.errorState({ title: "Settings didn't load", body: 'AIAE could not read the settings for this system. Nothing was changed. Try again.', retryAction: 'p-system-retry' });
    var ws = AIAE.workspace(sys.workspaceId) || {};
    var people = (ws.members || []).map(function (mm) { return AIAE.person(mm.userId); }).filter(Boolean);
    var repo = sys.repo || {};
    var nav = h`<nav class="p-system-snav" aria-label="Settings sections"><a href="#p-set-general">General</a><a href="#p-set-people">People</a><a href="#p-set-repository">Repository</a><a href="#p-set-archive">Archive</a></nav>`;
    return h`<div class="p-system-settings">${nav}<div class="p-system-settings__main">
      <section class="p-system-set" id="p-set-general" aria-labelledby="p-set-general-t">
        <header class="p-system-set__head"><h2 class="p-system-set__title" id="p-set-general-t">General</h2><p class="p-system-set__sub">The name and purpose everyone sees for this system.</p></header>
        <form data-form="p-system-general" class="p-system-form">
          ${ui.input({ name: 'name', label: 'System name', value: sys.name, required: true, help: 'Describe the market, journey and outcome.' })}
          ${ui.input({ name: 'shortName', label: 'Short name', value: sys.shortName })}
          ${ui.textarea({ name: 'description', label: 'Description', value: sys.description, rows: 3 })}
          ${ui.input({ name: 'goal', label: 'Main goal', value: sys.goal })}
          <div class="p-system-form__foot"><button type="submit" class="c-btn c-btn--primary"><span class="c-btn__label">Save changes</span></button></div>
        </form>
      </section>
      <section class="p-system-set" id="p-set-people" aria-labelledby="p-set-people-t">
        <header class="p-system-set__head"><h2 class="p-system-set__title" id="p-set-people-t">People and approvals</h2><p class="p-system-set__sub">Who approves each stage of this system. Defaults come from ${ws.name}.</p></header>
        <form data-form="p-system-people" class="p-system-form p-system-form--grid">
          ${APPROVER_ROLES.map(function (r) {
            var v = sys.approvers && sys.approvers[r];
            if (Array.isArray(v)) v = v.filter(function (id) { return id !== ctx.session.userId; })[0] || v[0];
            return ui.peoplePicker({ name: r, role: r, label: AIAE.model.roleLabel(r), value: v, people: people });
          })}
          <div class="p-system-form__foot"><button type="submit" class="c-btn c-btn--primary"><span class="c-btn__label">Save approvers</span></button></div>
        </form>
      </section>
      <section class="p-system-set" id="p-set-repository" data-tour="repo-settings" aria-labelledby="p-set-repo-t">
        <header class="p-system-set__head"><h2 class="p-system-set__title" id="p-set-repo-t">Code repository</h2><p class="p-system-set__sub">Where AIAE stores this system's code. It works on its own branch and proposes every change for code review; it never changes the main branch directly.</p></header>
        <div class="p-system-repo">
          <div class="p-system-repo__provider"><span class="p-system-repo__logo" aria-hidden="true">${ui.icon('git-branch', { size: 20 })}</span><div><span class="p-system-repo__name">Azure Repos</span><span class="p-system-repo__path u-mono">${repo.org}/${repo.project}/${repo.name}</span></div>${ui.statusChip(repo.status === 'connected' ? 'connected' : 'not-connected')}</div>
          ${ui.dl([{ label: 'Organisation', value: repo.org }, { label: 'Azure area', value: repo.project }, { label: 'Repository', value: repo.name }, { label: 'Main branch', value: repo.defaultBranch }, { label: 'AIAE working branch', value: repo.workBranch }, { label: 'Connected', value: repo.connectedAt ? U.fmtDateTime(repo.connectedAt, sys.market) : '' }])}
          <div class="p-system-repo__other"><span class="p-system-repo__logo is-off" aria-hidden="true">${ui.icon('code', { size: 18 })}</span><span><strong>GitHub Enterprise</strong> · Not enabled for this instance</span></div>
          <div class="p-system-form__foot">${ui.button({ label: 'Change repository', variant: 'secondary', icon: 'edit', action: 'p-system-change-repo' })}</div>
        </div>
      </section>
      <section class="p-system-set" id="p-set-archive" aria-labelledby="p-set-arch-t">
        <header class="p-system-set__head"><h2 class="p-system-set__title" id="p-set-arch-t">Archive</h2><p class="p-system-set__sub">Archiving hides the system from the portfolio and stops any work in progress. Approvals and decisions are kept.</p></header>
        <div>${ui.button({ label: 'Archive this system', variant: 'danger', icon: 'box', disabled: true, disabledReason: 'Not available in the demo' })}</div>
      </section>
    </div></div>`;
  }

  AIAE.page('system', {
    requiresSystem: true,
    layout: 'dashboard',
    views: {
      overview: { label: 'Overview', header: false, render: overview },
      settings: {
        label: 'Settings', render: settings,
        title: function () { return 'System settings'; },
        subtitle: function () { return 'Details, people and the code repository for this system.'; },
        mount: function (ctx) {
          if (ctx.params.section) {
            var el = document.getElementById('p-set-' + ctx.params.section);
            if (el) setTimeout(function () { el.scrollIntoView({ block: 'start' }); }, 50);
          }
        }
      }
    },
    defaultView: function () { return 'overview'; },
    actions: {
      'p-system-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-system-change-repo': function (ctx) {
        var ui = ctx.ui, sys = ctx.sys, repo = sys.repo || {};
        ui.modal.open({
          title: 'Change repository', description: 'AIAE moves its working branch to the new repository.',
          body: h`<div class="p-system-form">${ui.input({ name: 'org', label: 'Organisation', value: repo.org })}${ui.input({ name: 'area', label: 'Azure area', value: repo.project })}${ui.input({ name: 'name', label: 'Repository', value: repo.name })}${ui.input({ name: 'defaultBranch', label: 'Main branch', value: repo.defaultBranch })}</div>`,
          primary: 'Continue', secondary: 'Cancel'
        }).then(function (v) {
          if (v !== 'primary') return;
          var d = Object.assign({}, ui.modal.lastData || {});
          ui.editGuard(ctx, 'code', { what: 'the code repository', reason: 'Code repository changed' }).then(function (ok) {
            if (!ok) return;
            ctx.store.commit('Change repository', function (st) {
              var s = st.systems[sys.id];
              [['org', 'org'], ['area', 'proj' + 'ect'], ['name', 'name'], ['defaultBranch', 'defaultBranch']].forEach(function (k) { if (d[k[0]]) s.repo[k[1]] = String(d[k[0]]).trim(); });
              s.updatedAt = Date.now();
            });
            ui.toast({ tone: 'success', title: 'Repository changed', text: 'AIAE now works in ' + (d.name || repo.name) + '.' });
          });
        });
      }
    },
    forms: {
      'p-system-general': function (ctx, form, data) {
        var name = String(data.name || '').trim();
        if (!name) { ctx.ui.toast({ tone: 'error', text: 'Give the system a name before saving.' }); return; }
        var id = ctx.sys.id;
        ctx.store.commit('Edit system details', function (st) {
          var s = st.systems[id];
          s.name = name; s.shortName = String(data.shortName || '').trim() || name;
          s.description = String(data.description || '').trim(); s.goal = String(data.goal || '').trim(); s.updatedAt = Date.now();
        });
        ctx.ui.toast({ tone: 'success', text: 'System details saved.' });
      },
      'p-system-people': function (ctx, form, data) {
        var id = ctx.sys.id;
        ctx.store.commit('Edit approvers', function (st) {
          var s = st.systems[id];
          APPROVER_ROLES.forEach(function (r) {
            if (!data[r]) return;
            if (r === 'designReviewers') {
              var cur = arr(s.approvers.designReviewers);
              s.approvers.designReviewers = cur.indexOf(ctx.session.userId) !== -1 && data[r] !== ctx.session.userId ? [ctx.session.userId, data[r]] : [data[r]];
            } else s.approvers[r] = data[r];
          });
        });
        ctx.ui.toast({ tone: 'success', text: 'Approvers saved. Approvals already given are kept.' });
      }
    }
  });
})();
