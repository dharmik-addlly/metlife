/* AIAE Lead Nurturing — pages/systems.js. Owner: package B1.
 * S03/S04: "Start here" (first-time / empty workspace: hero, illustrated 7-step journey, prepare checklist, templates)
 * and the portfolio (KPIs, filters, grid/table, system cards, continue row). ?firstrun=1 · ?returning=1 · ?sim=loading|empty|error. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var LAYOUT_KEY = 'aiae.v2.systemsLayout';
  var F = { q: '', stage: '', journey: '', channel: '', owner: '' };
  var layout = (function () { try { return localStorage.getItem(LAYOUT_KEY) || 'grid'; } catch (e) { return 'grid'; } })();

  /* ---------------------------------------------------------------- journey content */
  var ART = {
    upload: '<rect x="14" y="10" width="30" height="38" rx="4" class="a-paper"/><rect x="20" y="18" width="18" height="3" rx="1.5" class="a-line"/><rect x="20" y="25" width="14" height="3" rx="1.5" class="a-line"/><rect x="20" y="32" width="16" height="3" rx="1.5" class="a-line"/><rect x="34" y="20" width="30" height="34" rx="4" class="a-paper2"/><path d="M49 46V31m-6 6 6-6 6 6" class="a-up"/>',
    confirm: '<rect x="10" y="12" width="40" height="40" rx="5" class="a-paper"/><path d="m18 24 4 4 7-8" class="a-ok"/><rect x="33" y="22" width="11" height="3" rx="1.5" class="a-line"/><path d="m18 38 4 4 7-8" class="a-ok"/><rect x="33" y="36" width="11" height="3" rx="1.5" class="a-line"/><circle cx="58" cy="22" r="8" class="a-ai"/><path d="M58 17q.6 4.4 5 5-4.4.6-5 5-.6-4.4-5-5 4.4-.6 5-5z" class="a-spark"/>',
    chat: '<path d="M8 14h34a5 5 0 0 1 5 5v14a5 5 0 0 1-5 5H22l-8 7v-7H8a5 5 0 0 1-5-5V19a5 5 0 0 1 5-5z" class="a-ai-soft"/><rect x="11" y="22" width="24" height="3" rx="1.5" class="a-ai-line"/><rect x="11" y="28" width="16" height="3" rx="1.5" class="a-ai-line"/><path d="M38 34h22a5 5 0 0 1 5 5v8a5 5 0 0 1-5 5h-3v6l-7-6H38a5 5 0 0 1-5-5v-8a5 5 0 0 1 5-5z" class="a-blue-soft"/><rect x="40" y="41" width="16" height="3" rx="1.5" class="a-blue-line"/>',
    package: '<rect x="12" y="20" width="44" height="34" rx="4" class="a-box"/><path d="M12 30h44" class="a-boxline"/><rect x="28" y="20" width="12" height="16" class="a-tape"/><rect x="20" y="8" width="16" height="20" rx="2" class="a-paper"/><rect x="34" y="6" width="16" height="20" rx="2" class="a-paper2"/><circle cx="58" cy="48" r="8" class="a-okfill"/><path d="m54.5 48 2.5 2.5 5-5" class="a-okw"/>',
    design: '<rect x="6" y="10" width="20" height="14" rx="3" class="a-node"/><rect x="44" y="10" width="20" height="14" rx="3" class="a-node"/><rect x="25" y="40" width="20" height="14" rx="3" class="a-node2"/><path d="M26 17h18M16 24c0 12 9 16 9 23M54 24c0 12-9 16-9 23" class="a-edge"/><circle cx="35" cy="17" r="2.5" class="a-dot"/>',
    prototype: '<rect x="8" y="10" width="40" height="30" rx="4" class="a-screen"/><rect x="8" y="10" width="40" height="7" rx="4" class="a-bar"/><rect x="13" y="22" width="18" height="3" rx="1.5" class="a-line"/><rect x="13" y="28" width="12" height="7" rx="2" class="a-btn"/><rect x="40" y="22" width="20" height="34" rx="4" class="a-phone"/><rect x="44" y="28" width="12" height="3" rx="1.5" class="a-line"/><rect x="44" y="34" width="12" height="3" rx="1.5" class="a-line"/><text x="20" y="54" class="a-ver">v1 v2 v3</text>',
    release: '<rect x="8" y="34" width="12" height="16" rx="2" class="a-bar1"/><rect x="24" y="26" width="12" height="24" rx="2" class="a-bar2"/><rect x="40" y="18" width="12" height="32" rx="2" class="a-bar3"/><path d="M8 54h52" class="a-axis"/><path d="m50 10 8-4-2 9" class="a-up"/><path d="M14 24 28 16l10 6 18-14" class="a-trend"/>'
  };
  var STEPS = [
    { key: 'upload', band: 'Discover', title: 'Upload what you have', body: 'Brief, BRD, meeting notes and transcripts, data sources, your lead nurturing workflow.' },
    { key: 'confirm', band: 'Discover', title: 'AIAE confirms what it understood', body: 'It shows what it found in your documents and lists what is still missing.' },
    { key: 'chat', band: 'Discover', title: 'Chat to fill the gaps', body: 'AIAE asks one question at a time. Skip anything you are unsure about.' },
    { key: 'package', band: 'Discover', title: 'Context package', body: 'AIAE writes the context summary and requirements; the Data Owner approves.', gate: 'Data Owner approves' },
    { key: 'design', band: 'Design', title: 'AIAE designs the system', body: 'Data mapping, database design, architecture diagram and build plan.' },
    { key: 'prototype', band: 'Design', title: 'Clickable HTML prototype', body: 'Open it in a new tab, ask for changes in chat; each change becomes a new version.', gate: 'You approve the design' },
    { key: 'release', band: 'Build & release', title: 'Build, test and release', body: 'Sandbox build, tests, user testing, hand over, then monitoring.', gate: 'You approve each release' }
  ];
  var PREPARE = {
    must: [
      { label: 'Project brief or BRD', detail: 'Goals, scope and what success looks like.' },
      { label: 'Lead nurturing workflow', detail: 'Journeys or scenarios, even as a rough diagram.' },
      { label: 'Data sources and field lists', detail: 'Tables or exports that hold your leads (sample data only).' },
      { label: 'Consent and contact rules', detail: 'Consent per channel, do-not-contact, contact hours and follow-up limits.' }
    ],
    helpful: [
      { label: 'Meeting notes, call transcripts and chat exports' },
      { label: 'Approved message templates' },
      { label: 'KPIs and baseline' },
      { label: 'Existing test cases' }
    ]
  };
  var FALLBACK_TEMPLATES = {
    JP: [
      { id: 'jp-newsletter', name: 'Newsletter subscriber nurture with consultation handoff', description: 'Email journeys for newsletter and quote sign-ups; engaged leads go to advisors.', journeys: ['Newsletter subscriber', 'Consultation request'], icon: 'mail' },
      { id: 'jp-brochure-seminar', name: 'Brochure and seminar applicant follow-up', description: 'Helpful follow-up emails for brochure requesters and seminar applicants.', journeys: ['Brochure requester', 'Seminar applicant'], icon: 'calendar' },
      { id: 'jp-consultation', name: 'Consultation request fast-track', description: 'Moves consultation and web-to-call requests to advisors with a full summary.', journeys: ['Face-to-face consultation', 'Web-to-call'], icon: 'hand-off' }
    ],
    IN: [
      { id: 'in-yp-lifeevent', name: 'Young professional and life event nurture', description: 'Educational messages in English or Hindi, with survey reminders and a sales handoff.', journeys: ['Young professional', 'Life event'], icon: 'users' },
      { id: 'in-web2call', name: 'Web-to-call and face-to-face fast-track', description: 'Moves active buyers and call-back requests to sales with a complete record.', journeys: ['Web-to-call', 'Active buyer'], icon: 'phone' },
      { id: 'in-senior-dormant', name: 'Senior customer and dormant lead revival', description: 'Re-engages quiet leads with consent rechecked before every message.', journeys: ['Senior customer', 'Dormant revival'], icon: 'refresh' }
    ]
  };

  /* ---------------------------------------------------------------- helpers */
  function L(ctx) { return ctx.lifecycle; }
  function arr(x) { return Array.isArray(x) ? x : []; }
  function wsOf(ctx) { return AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {}; }
  function marketOf(ctx) { return wsOf(ctx).market || 'JP'; }
  function systemsHere(ctx) { try { return L(ctx).systemsInWorkspace(ctx.state, ctx.session.workspaceId); } catch (e) { return []; } }
  function ownerId(sys) { return sys.createdBy || sys.requesterId || (sys.approvers && sys.approvers.businessOwner) || null; }
  function personName(id) { var p = AIAE.person(id); return p ? p.name : 'Unassigned'; }
  function firstTime(ctx) { return !(ctx.session.firstRun && ctx.session.firstRun.welcome === false); }
  function templatesFor(ctx) {
    var m = marketOf(ctx);
    var reg = AIAE.registry.templates || {};
    var list = Object.keys(reg).map(function (k) { return reg[k]; }).filter(function (t) { return t && (t.market === m || (!t.market && m === 'JP')) && t.hidden !== true; });
    if (!list.length) list = FALLBACK_TEMPLATES[m] || [];
    return list.slice(0, 3);
  }
  function stageKeyOf(ctx, sys) { if (sys.status === 'in-use') return 'monitor'; try { return L(ctx).progress(sys).currentStage; } catch (e) { return 'context'; } }
  function handoffs(sys) {
    var f = arr(sys.metrics && sys.metrics.funnel);
    var last = f[f.length - 1];
    return last ? last.count : 0;
  }
  function spark(sys) {
    var total = handoffs(sys) || 30;
    var out = [], seed = 0;
    String(sys.id).split('').forEach(function (c) { seed = (seed * 31 + c.charCodeAt(0)) % 997; });
    for (var i = 0; i < 12; i++) { seed = (seed * 37 + 11) % 997; out.push(Math.round(total / 12 * (0.75 + (seed % 50) / 100 + i * 0.02))); }
    return out;
  }
  function pendingHere(ctx) {
    var ws = ctx.session.workspaceId;
    try { return L(ctx).pendingApprovals(ctx.state, ctx.user).filter(function (x) { return x.workspaceId === ws; }); } catch (e) { return []; }
  }

  /* ---------------------------------------------------------------- start here */
  function journey(ctx, opts) {
    opts = opts || {};
    var bands = [['Discover', 1, 5], ['Design', 5, 7], ['Build & release', 7, 8]];
    return h`<div class="p-systems-journey${opts.compact ? ' p-systems-journey--compact' : ''}"${raw(opts.tour === false ? '' : ' data-tour="how-it-works"')}>
      <div class="p-systems-journey__bands" aria-hidden="true">${bands.map(function (b) { return h`<span class="p-systems-band" style="--from:${b[1]};--to:${b[2]}">${b[0]}</span>`; })}</div>
      <ol class="p-systems-journey__steps" aria-label="How AIAE works, 7 steps">${STEPS.map(function (s, i) {
        return h`<li class="p-systems-jstep" style="--i:${i}" data-band="${s.band}">
          <span class="p-systems-jstep__art"><svg viewBox="0 0 70 60" aria-hidden="true" focusable="false">${raw(ART[s.key])}</svg></span>
          <span class="p-systems-jstep__band">${s.band}</span>
          <span class="p-systems-jstep__head"><span class="p-systems-jstep__n" aria-hidden="true">${i + 1}</span><span class="p-systems-jstep__title"><span class="sr-only">Step ${i + 1}: </span>${s.title}</span></span>
          <span class="p-systems-jstep__body">${s.body}</span>
          ${s.gate ? h`<span class="p-systems-gate">${ctx.ui.icon('user-check', { size: 14 })}<span>You approve</span><span class="sr-only">: ${s.gate}</span></span>` : ''}
        </li>`;
      })}</ol>
    </div>`;
  }
  function prepareCard(ctx) {
    var ui = ctx.ui;
    var sampleTpl = marketOf(ctx) === 'IN' ? (templatesFor(ctx)[0] || {}).id : 'jp-newsletter';
    var item = function (it, must) {
      return h`<li class="p-systems-prep__item"><span class="p-systems-prep__icon" data-must="${must ? '1' : '0'}" aria-hidden="true">${ui.icon(must ? 'check-circle' : 'circle-dashed', { size: 16 })}</span><span><span class="p-systems-prep__label">${it.label}</span>${it.detail ? h`<span class="p-systems-prep__detail">${it.detail}</span>` : ''}</span></li>`;
    };
    return h`<section class="p-systems-panel p-systems-prep" data-tour="prepare-checklist" aria-labelledby="p-systems-prep-t">
      <div class="p-systems-panel__head"><span class="p-systems-panel__icon" aria-hidden="true">${ui.icon('list-check', { size: 20 })}</span><div><h2 class="p-systems-panel__title" id="p-systems-prep-t">Prepare before you start</h2><p class="p-systems-panel__sub">Bring what you have. All of it or only some: anything missing can be added later, and AIAE asks about it.</p></div></div>
      <div class="p-systems-prep__cols">
        <div><h3 class="p-systems-prep__h">Most useful</h3><ul class="p-systems-prep__list">${PREPARE.must.map(function (x) { return item(x, true); })}</ul></div>
        <div><h3 class="p-systems-prep__h">Helpful</h3><ul class="p-systems-prep__list">${PREPARE.helpful.map(function (x) { return item(x, false); })}</ul></div>
      </div>
      <div class="p-systems-panel__foot">
        <button type="button" class="c-btn c-btn--secondary" data-handled data-p-download>${ui.icon('download')}<span class="c-btn__label">Download checklist</span></button>
        ${ui.button({ label: 'Use sample documents', variant: 'tertiary', icon: 'file-text', href: ctx.nav.href('new-system', { step: 'start', template: sampleTpl }) })}
      </div>
    </section>`;
  }
  function templatesCard(ctx) {
    var ui = ctx.ui;
    var list = templatesFor(ctx);
    return h`<section class="p-systems-panel p-systems-tpl" data-tour="templates" aria-labelledby="p-systems-tpl-t">
      <div class="p-systems-panel__head"><span class="p-systems-panel__icon" aria-hidden="true">${ui.icon('layers', { size: 20 })}</span><div><h2 class="p-systems-panel__title" id="p-systems-tpl-t">Start from a template</h2><p class="p-systems-panel__sub">Templates for ${wsOf(ctx).name || 'this workspace'}. Each one pre-fills the setup questions.</p></div></div>
      <ul class="p-systems-tpl__list">${list.map(function (t) {
        return h`<li><a class="p-systems-tplcard" href="${ctx.nav.href('new-system', { step: 'start', template: t.id })}">
          <span class="p-systems-tplcard__icon" aria-hidden="true">${ui.icon(t.icon || 'systems', { size: 18 })}</span>
          <span class="p-systems-tplcard__text"><span class="p-systems-tplcard__name">${t.name || t.title}</span><span class="p-systems-tplcard__desc">${t.description || t.summary || ''}</span>
          ${arr(t.journeys).length ? h`<span class="p-systems-tplcard__tags">${arr(t.journeys).slice(0, 2).map(function (j) { return ui.tag({ kind: 'journey', label: j }); })}</span>` : ''}</span>
          <span class="p-systems-tplcard__go" aria-hidden="true">${ui.icon('arrow-right', { size: 16 })}</span></a></li>`;
      })}</ul>
    </section>`;
  }
  /* India (FEEDBACK_ROUND3 §2-3): the journeys are workflows inside one system, not separate systems or templates. */
  function workflowsCard(ctx) {
    var ui = ctx.ui;
    var c = AIAE.content({ id: AIAE.HERO_ID, market: 'IN', contentRef: AIAE.HERO_ID }, 'workflows');
    var list = arr(c.list);
    if (!list.length) return templatesCard(ctx);
    return h`<section class="p-systems-panel p-systems-wf" data-tour="templates" aria-labelledby="p-systems-wf-t">
      <div class="p-systems-panel__head"><span class="p-systems-panel__icon" aria-hidden="true">${ui.icon('route', { size: 20 })}</span><div><h2 class="p-systems-panel__title" id="p-systems-wf-t">${c.title}</h2><p class="p-systems-panel__sub">${c.intro}</p></div></div>
      <ul class="p-systems-wf__list">${list.map(function (w) {
        return h`<li class="p-systems-wf__item"><span class="p-systems-wf__icon" aria-hidden="true">${ui.icon(w.icon || 'route', { size: 16 })}</span>
          <span class="p-systems-wf__text"><span class="p-systems-wf__name">${w.label}</span><span class="p-systems-wf__who">${w.who}</span></span>
          <span class="p-systems-wf__ch">${w.channels}</span></li>`;
      })}</ul>
      <div class="p-systems-panel__foot">${ui.button({ label: 'Create the system and choose workflows', variant: 'secondary', icon: 'plus', href: ctx.nav.href('new-system', { step: 'start' }) })}</div>
    </section>`;
  }
  function startHere(ctx, withPortfolio) {
    var ui = ctx.ui;
    var ws = wsOf(ctx);
    return h`<section class="p-systems-start${withPortfolio ? ' p-systems-start--inline' : ''}" aria-labelledby="p-systems-hero-t">
      <div class="p-systems-hero" data-tour="welcome-cards">
        <div class="p-systems-hero__text">
          <p class="p-systems-hero__eyebrow">${ui.marketTag(ws.market || 'JP')}<span>${withPortfolio ? 'Welcome to AIAE Lead Nurturing' : 'Start here'}</span></p>
          <h1 class="p-systems-hero__title" id="p-systems-hero-t">${ws.market === 'IN' ? 'Create your India lead nurturing system' : 'Create your first lead nurturing system'}</h1>
          <p class="p-systems-hero__sub">${ws.market === 'IN' ? 'One system holds all your workflows, from young professional to web-to-call. AIAE turns what you already have (briefs, BRDs, meeting notes, data sources, templates) into a tested system, and you approve every step. Add workflows later and each addition becomes a new version.' : 'AIAE turns what you already have (briefs, BRDs, transcripts, data sources, your lead nurturing workflow) into a tested system, and you approve every step.'}</p>
          <div class="p-systems-hero__actions">
            ${ui.button({ label: 'Create a lead nurturing system', variant: 'primary', size: 'lg', icon: 'plus', href: ctx.nav.href('new-system', { step: 'start' }) })}
            ${ui.button({ label: 'Take the 2-minute tour', variant: 'secondary', size: 'lg', icon: 'play', action: 'shell-open-tour' })}
            ${withPortfolio ? ui.button({ label: 'Got it — hide this', variant: 'tertiary', action: 'p-systems-hide-welcome' }) : ''}
          </div>
        </div>
        <h2 class="p-systems-hero__how">How it works</h2>
        ${journey(ctx)}
      </div>
      <div class="p-systems-start__cards">${prepareCard(ctx)}${marketOf(ctx) === 'IN' ? workflowsCard(ctx) : templatesCard(ctx)}</div>
    </section>`;
  }

  /* ---------------------------------------------------------------- portfolio */
  function kpis(ctx, list) {
    var ui = ctx.ui;
    var inUse = list.filter(function (s) { return s.status === 'in-use'; });
    var waiting = pendingHere(ctx).length;
    var hand = inUse.reduce(function (n, s) { return n + handoffs(s); }, 0);
    return h`<div class="p-systems-kpis" data-tour="kpis">
      ${ui.kpiTile({ label: 'In progress', value: list.length - inUse.length, hint: 'Being designed, built or tested' })}
      ${ui.kpiTile({ label: 'In use', value: inUse.length, hint: marketOf(ctx) === 'JP' ? 'Japan POC · sample traffic' : 'Pilot' })}
      ${ui.kpiTile({ label: 'Waiting for you', value: waiting, href: ctx.nav.href('approvals', {}), hint: waiting ? 'Open your approvals' : 'Nothing to approve' })}
      ${ui.kpiTile({ label: 'Advisor handoffs · last 30 days', value: hand ? hand.toLocaleString('en-US') : 0, hint: inUse.length ? 'Systems in use, sample traffic' : 'No system in use yet' })}
    </div>`;
  }
  function stageOptions(ctx, list) {
    var seen = {}, out = [{ value: '', label: 'All stages' }];
    list.forEach(function (s) { var k = stageKeyOf(ctx, s); if (!seen[k]) { seen[k] = 1; out.push({ value: k, label: k === 'monitor' ? 'In use' : AIAE.stageLabel(k, s.market) }); } });
    return out;
  }
  function distinct(list, fn, allLabel) {
    var seen = {}, out = [{ value: '', label: allLabel }];
    list.forEach(function (s) { fn(s).forEach(function (v) { if (v && !seen[v.value]) { seen[v.value] = 1; out.push(v); } }); });
    return out;
  }
  function filters(ctx, list) {
    var ui = ctx.ui;
    return h`<div class="p-systems-filters" role="search" aria-label="Filter systems">
      ${ui.input({ name: 'p-q', label: 'Search systems', hideLabel: true, icon: 'search', placeholder: 'Search by name, journey or channel', value: F.q, data: { pfilter: 'q' }, className: 'p-systems-filters__q' })}
      ${ui.select({ name: 'p-stage', label: 'Stage', hideLabel: true, value: F.stage, options: stageOptions(ctx, list), data: { pfilter: 'stage' } })}
      ${ui.select({ name: 'p-journey', label: 'Journey', hideLabel: true, value: F.journey, options: distinct(list, function (s) { return arr(s.journeys).map(function (j) { return { value: j, label: j }; }); }, 'All journeys'), data: { pfilter: 'journey' } })}
      ${ui.select({ name: 'p-channel', label: 'Channel', hideLabel: true, value: F.channel, options: distinct(list, function (s) { return arr(s.channels).filter(function (c) { return c.tier !== 'future'; }).map(function (c) { return { value: c.label, label: c.label }; }); }, 'All channels'), data: { pfilter: 'channel' } })}
      ${ui.select({ name: 'p-owner', label: 'Owner', hideLabel: true, value: F.owner, options: distinct(list, function (s) { var o = ownerId(s); return o ? [{ value: o, label: personName(o) }] : []; }, 'All owners'), data: { pfilter: 'owner' } })}
      <span class="p-systems-filters__sp"></span>
      ${ui.segmented({ name: 'p-layout', label: 'Layout', size: 'sm', active: layout, action: 'p-systems-layout', items: [{ key: 'grid', label: 'Cards', icon: 'grid' }, { key: 'table', label: 'Table', icon: 'list' }] })}
    </div>`;
  }
  function dataAttrsFor(ctx, s) {
    var text = [s.name, s.shortName, s.description, arr(s.journeys).join(' '), arr(s.channels).map(function (c) { return c.label; }).join(' ')].join(' ').toLowerCase();
    return raw(' data-pf-text="' + U.esc(text) + '" data-pf-stage="' + U.esc(stageKeyOf(ctx, s)) + '" data-pf-journey="' + U.esc('|' + arr(s.journeys).join('|') + '|') + '" data-pf-channel="' + U.esc('|' + arr(s.channels).filter(function (c) { return c.tier !== 'future'; }).map(function (c) { return c.label; }).join('|') + '|') + '" data-pf-owner="' + U.esc(ownerId(s) || '') + '"');
  }
  function card(ctx, s, i) {
    var ui = ctx.ui;
    var prog = L(ctx).progress(s);
    var inUse = s.status === 'in-use';
    var next = L(ctx).nextStep(s, ctx.user);
    var needs = next.kind === 'approve';
    var stageKey = prog.currentStage;
    var tags = arr(s.journeys).map(function (j) { return { kind: 'journey', label: j }; })
      .concat(arr(s.channels).filter(function (c) { return c.tier !== 'future'; }).map(function (c) { return { kind: 'channel', label: c.label, icon: c.id === 'email' ? 'mail' : c.id === 'whatsapp' ? 'chat-phone' : 'sms' }; }));
    var shown = tags.slice(0, 3), more = tags.length - shown.length;
    var m = AIAE.market(s.market) || {};
    var owner = ownerId(s);
    var body = inUse
      ? h`<div class="p-systems-card__live">
          <span class="p-systems-health"><span class="p-systems-health__dot" aria-hidden="true"></span>Healthy · ${m.monitoringChip || 'In use'}</span>
          <div class="p-systems-card__livegrid"><span class="p-systems-card__stat"><span class="p-systems-card__statv">${handoffs(s).toLocaleString('en-US')}</span><span class="p-systems-card__statl">handoffs · 30 days</span></span>
          <span class="p-systems-card__spark">${AIAE.widgets && AIAE.widgets.charts ? AIAE.widgets.charts.sparkline(spark(s), { width: 120, height: 32, label: 'Leads handed off, last 12 weeks' }) : ''}</span></div>
        </div>`
      : h`<div class="p-systems-card__prog"><div class="p-systems-card__progrow"><span>${AIAE.stageLabel(stageKey, s.market)} · Stage ${AIAE.stages.map(function (x) { return x.key; }).indexOf(stageKey) + 1} of ${AIAE.stages.length - 1}</span><span class="p-systems-card__pct">${prog.overallPct}%</span></div>${ui.progressBar(prog.overallPct, { size: 4, label: 'Overall progress', autoTone: false })}</div>`;
    return h`<li class="p-systems-cell"${dataAttrsFor(ctx, s)}><article class="p-systems-card${needs ? ' is-needs' : ''}"${raw(i === 0 ? ' data-tour="system-card"' : '')} aria-labelledby="p-sc-${s.id}">
      <div class="p-systems-card__top">${ui.marketTag(s.market)}${inUse ? ui.statusChip('in-use') : needs ? ui.statusChip('needs-you') : ui.statusChip({ label: 'Building', tone: 'neutral' })}</div>
      <h3 class="p-systems-card__name" id="p-sc-${s.id}"><a class="p-systems-card__link" href="${ctx.nav.systemHref(s)}">${s.name}</a></h3>
      <p class="p-systems-card__desc">${s.description}</p>
      <div class="p-systems-card__tags">${shown.map(function (t) { return ui.tag(t); })}${more > 0 ? h`<span class="p-systems-card__more" title="${tags.slice(3).map(function (t) { return t.label; }).join(', ')}">+${more}</span>` : ''}</div>
      ${ui.flowStrip(s.flow, { size: 'sm' })}
      ${body}
      <div class="p-systems-card__foot">
        <a class="p-systems-card__next" href="${next.href}"><span class="p-systems-card__nextl">${inUse ? 'Next' : 'Your next step'}</span><span class="p-systems-card__nextv">${next.label}</span>${ui.icon('arrow-right', { size: 14 })}</a>
        <span class="p-systems-card__meta">${ui.avatar(owner, { size: 20 })}<span>Updated ${U.relTime(s.updatedAt || s.createdAt)}</span></span>
      </div>
    </article></li>`;
  }
  function tableView(ctx, list) {
    var ui = ctx.ui;
    var rows = list.map(function (s) {
      var prog = L(ctx).progress(s), next = L(ctx).nextStep(s, ctx.user), inUse = s.status === 'in-use';
      return h`<tr class="p-systems-cell"${dataAttrsFor(ctx, s)}>
        <th scope="row"><a href="${ctx.nav.systemHref(s)}" class="p-systems-tname">${s.name}</a><span class="p-systems-tsub">${arr(s.journeys).join(' · ')}</span></th>
        <td>${inUse ? ui.statusChip('in-use') : AIAE.stageLabel(prog.currentStage, s.market)}</td>
        <td class="is-num">${inUse ? '—' : prog.overallPct + '%'}</td>
        <td><a href="${next.href}">${next.label}</a></td>
        <td>${ui.personChip(ownerId(s), null, { size: 20, inline: true })}</td>
        <td class="p-systems-tmuted">${U.relTime(s.updatedAt || s.createdAt)}</td></tr>`;
    });
    return h`<div class="c-table-wrap p-systems-table"><table class="c-table"><caption class="sr-only">Lead nurturing systems</caption><thead><tr><th scope="col">System</th><th scope="col">Stage</th><th scope="col" class="is-num">Progress</th><th scope="col">Your next step</th><th scope="col">Owner</th><th scope="col">Updated</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function continueRow(ctx, list) {
    var ui = ctx.ui;
    var lv = ctx.session.lastVisited;
    var sys = lv && lv.sysId ? list.filter(function (s) { return s.id === lv.sysId; })[0] : null;
    var target, where;
    if (sys) {
      var page = lv.page && lv.page !== 'new-system' ? lv.page : 'system';
      var p = { sys: sys.id }; if (lv.view) p.view = lv.view;
      target = ctx.nav.href(page, p);
      where = (page === 'system' ? 'System home' : AIAE.routeTitle(page, lv.view, sys)) + ' · ' + U.relTime(lv.at || sys.updatedAt);
    } else {
      sys = list[0];
      if (!sys) return '';
      var n = L(ctx).nextStep(sys, ctx.user);
      target = n.href; where = n.label;
    }
    var prog = L(ctx).progress(sys);
    var waiting = pendingHere(ctx).length;
    return h`<section class="p-systems-continue" data-tour="continue-row" aria-label="Continue where you left off">
      <span class="p-systems-continue__ring">${ui.progressRing(sys.status === 'in-use' ? 100 : prog.overallPct, { size: 40, tone: sys.status === 'in-use' ? 'success' : null })}</span>
      <div class="p-systems-continue__text"><span class="p-systems-continue__eyebrow">Continue where you left off</span><span class="p-systems-continue__name">${sys.name}</span><span class="p-systems-continue__where">${where}</span></div>
      <div class="p-systems-continue__actions">
        ${waiting ? h`<a class="p-systems-waitchip" href="${ctx.nav.href('approvals', {})}">${ui.icon('user-check', { size: 14 })}<span>${U.plural(waiting, 'approval')} waiting for you</span></a>` : ''}
        ${ui.button({ label: 'Continue', variant: 'primary', iconRight: 'arrow-right', href: target })}
      </div>
    </section>`;
  }
  function portfolio(ctx, list, showHead) {
    var ui = ctx.ui;
    var returning = !firstTime(ctx);
    return h`
      ${showHead ? h`<header class="s-pagehead p-systems-head"><div class="s-pagehead__text"><h1 class="s-pagehead__title" id="s-page-title">Lead nurturing systems</h1><p class="s-pagehead__sub">Every system ${wsOf(ctx).name || 'this workspace'} is building or running, how far along it is, and what is needed from you next.</p></div>
        <div class="s-pagehead__actions">${returning ? ui.button({ label: 'How AIAE works', variant: 'tertiary', icon: 'help', action: 'p-systems-how' }) : ''}${ui.button({ label: 'New lead nurturing system', variant: 'primary', icon: 'plus', href: ctx.nav.href('new-system', { step: 'start' }) })}</div></header>`
      : h`<header class="p-systems-subhead"><h2 class="p-systems-subhead__title">Lead nurturing systems in ${wsOf(ctx).name || 'this workspace'}</h2>${ui.button({ label: 'New lead nurturing system', variant: 'secondary', icon: 'plus', href: ctx.nav.href('new-system', { step: 'start' }) })}</header>`}
      ${returning ? continueRow(ctx, list) : ''}
      ${kpis(ctx, list)}
      ${filters(ctx, list)}
      ${layout === 'table' ? tableView(ctx, list) : h`<ul class="p-systems-grid" aria-label="Systems">${list.map(function (s, i) { return card(ctx, s, i); })}</ul>`}
      <div class="p-systems-noresults" hidden>${ui.emptyState({ illustration: 'search', title: 'No systems match these filters', body: 'Try a different search or clear the filters to see every system in this workspace.', actions: [ui.button({ label: 'Clear filters', variant: 'secondary', action: 'p-systems-clear' })], boxed: true })}</div>`;
  }

  function render(ctx) {
    var ui = ctx.ui;
    if (ctx.sim === 'loading') {
      return h`<div class="p-systems-loading"><header class="s-pagehead"><div class="s-pagehead__text"><h1 class="s-pagehead__title" id="s-page-title">Lead nurturing systems</h1></div></header>${ui.skeleton({ kind: 'tiles', count: 4 })}${ui.skeleton({ kind: 'card', count: 3 })}</div>`;
    }
    if (ctx.sim === 'error') {
      return h`<header class="s-pagehead"><div class="s-pagehead__text"><h1 class="s-pagehead__title" id="s-page-title">Lead nurturing systems</h1></div></header>${ui.errorState({ title: "Your systems didn't load", body: 'AIAE could not reach this workspace. Nothing was changed. Try again.', retryAction: 'p-systems-retry' })}`;
    }
    var list = ctx.sim === 'empty' ? [] : systemsHere(ctx);
    if (!list.length) return startHere(ctx, false);
    if (firstTime(ctx)) return h`${startHere(ctx, true)}${portfolio(ctx, list, false)}`;
    return portfolio(ctx, list, true);
  }

  function applyFilters(el) {
    var cells = U.qsa('.p-systems-cell', el);
    var n = 0;
    cells.forEach(function (c) {
      var ok = (!F.q || c.getAttribute('data-pf-text').indexOf(F.q.toLowerCase()) !== -1) &&
        (!F.stage || c.getAttribute('data-pf-stage') === F.stage) &&
        (!F.journey || c.getAttribute('data-pf-journey').indexOf('|' + F.journey + '|') !== -1) &&
        (!F.channel || c.getAttribute('data-pf-channel').indexOf('|' + F.channel + '|') !== -1) &&
        (!F.owner || c.getAttribute('data-pf-owner') === F.owner);
      c.hidden = !ok;
      if (ok) n += 1;
    });
    var none = U.qs('.p-systems-noresults', el);
    var grid = U.qs('.p-systems-grid, .p-systems-table', el);
    if (none) none.hidden = n > 0 || !cells.length;
    if (grid) grid.hidden = n === 0 && cells.length > 0;
  }
  function downloadChecklist(ctx) {
    var ws = wsOf(ctx);
    var lines = ['AIAE Lead Nurturing — Prepare before you start', 'Workspace: ' + (ws.name || ''), '', 'MUST HAVE'];
    PREPARE.must.forEach(function (x) { lines.push('[ ] ' + x.label + (x.detail ? ' — ' + x.detail : '')); });
    lines.push('', 'HELPFUL');
    PREPARE.helpful.forEach(function (x) { lines.push('[ ] ' + x.label); });
    lines.push('', 'You can provide all of it or only some. AIAE confirms what it understood and asks about the rest.', 'Sample data only.');
    try {
      var blob = new Blob([lines.join('\r\n')], { type: 'text/plain;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = 'AIAE-lead-nurturing-checklist.txt';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      ctx.ui.toast({ tone: 'success', text: 'Checklist downloaded as a text file.' });
    } catch (e) { ctx.ui.toast({ tone: 'error', text: "The checklist couldn't be downloaded in this browser." }); }
  }
  function mount(ctx, el) {
    if (!el.__pSystems) {
      el.__pSystems = true;
      el.addEventListener('input', function (ev) {
        var k = ev.target && ev.target.getAttribute && ev.target.getAttribute('data-pfilter');
        if (k) { F[k] = ev.target.value; applyFilters(el); }
      });
      el.addEventListener('change', function (ev) {
        var k = ev.target && ev.target.getAttribute && ev.target.getAttribute('data-pfilter');
        if (k) { F[k] = ev.target.value; applyFilters(el); }
      });
      el.addEventListener('click', function (ev) {
        var b = ev.target && ev.target.closest && ev.target.closest('[data-p-download]');
        if (b) { ev.preventDefault(); downloadChecklist(AIAE.ctx()); }
      });
    }
    applyFilters(el);
  }

  AIAE.page('systems', {
    requiresSystem: false,
    layout: 'dashboard',
    header: false,
    render: render,
    mount: mount,
    update: function (ctx, el) { applyFilters(el); },
    actions: {
      'p-systems-hide-welcome': function (ctx) {
        ctx.store.commit('Hide welcome', function (st) { st.session.firstRun = st.session.firstRun || {}; st.session.firstRun.welcome = false; });
        ctx.ui.toast({ tone: 'info', text: 'Hidden. "How AIAE works" at the top of this page brings it back.' });
      },
      'p-systems-how': function (ctx) {
        ctx.ui.sheet.open({ title: 'How AIAE works', description: 'Seven steps from your documents to a tested lead nurturing system. You approve every stage.', width: 640, body: journey(ctx, { compact: true, tour: false }), secondary: 'Close' });
      },
      'p-systems-layout': function (ctx, el) {
        layout = el.getAttribute('data-value') === 'table' ? 'table' : 'grid';
        try { localStorage.setItem(LAYOUT_KEY, layout); } catch (e) { /* storage blocked */ }
        ctx.rerender();
      },
      'p-systems-clear': function (ctx) {
        F = { q: '', stage: '', journey: '', channel: '', owner: '' };
        U.qsa('[data-pfilter]').forEach(function (i) { i.value = ''; });
        var el = U.qs('[data-region="view"]');
        if (el) applyFilters(el);
      },
      'p-systems-retry': function () { AIAE.nav.setView(null, { sim: '' }); }
    }
  });
})();
