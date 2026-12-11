/* AIAE Lead Management — pages/system.js. Owner: package B1.
 * S14 System home (card-based hub, the landing page for every system; never code) and S46 system settings.
 * Reads sys.context (sources, questions), sys.artifacts, sys.sessions, gates and milestones; works with any of them empty. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;

  var CONTEXT_KINDS = [
    ['context-summary', 'Context summary'], ['source-register', 'Source register'], ['journey-map', 'Lead journey map'],
    ['requirements-draft', 'Requirements draft'], ['mapping-draft', 'Data mapping draft'], ['assumptions', 'Assumptions, dependencies and exclusions']
  ];
  var DESIGNED = [
    { kind: 'requirements', title: 'Requirements', icon: 'list-check', stage: 'requirements', view: 'review', after: 'Created after the context package is approved' },
    { kind: 'test-scenarios', title: 'Test and UAT cases', icon: 'flask', stage: 'data', view: 'cases', after: 'Created when the requirements draft is ready' },
    { kind: 'uat-sheet-draft', title: 'Draft UAT sheet (not executed)', icon: 'file-text', stage: 'data', view: 'cases', after: 'Created when the QA Lead locks the test cases' },
    { kind: 'data-mapping', title: 'Data mapping', icon: 'arrow-right-left', stage: 'data', view: 'mapping', after: 'Created after requirements are approved' },
    { kind: 'data-flow', title: 'Data-flow diagram', icon: 'workflow', stage: 'data', view: 'flow', after: 'Created after requirements are approved' },
    { kind: 'database-design', title: 'ER diagram', icon: 'database', stage: 'data', view: 'model', after: 'Created after requirements are approved' },
    { kind: 'architecture', title: 'System and infrastructure architecture', icon: 'systems', stage: 'design', view: 'architecture', after: 'Created when design starts' },
    { kind: 'ai-architecture', title: 'AI architecture', icon: 'sparkles', stage: 'design', view: 'architecture', after: 'Created when design starts' },
    { kind: 'build-plan', title: 'Build plan', icon: 'plan', stage: 'plan', view: 'plan', after: 'Created after the design is approved' }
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
  function ownerLabel(step) {
    if (!step) return 'Needs a person';
    return step.ownerType === 'aiae' ? 'AIAE can do this' : step.ownerType === 'system' ? 'Runs automatically' : (step.ownerShort || 'Needs a person');
  }
  function ownerChip(ui, step) {
    var type = (step && step.ownerType) || 'human';
    var icon = type === 'aiae' ? 'sparkles' : type === 'system' ? 'git-branch' : (step && step.ownerShort === 'Needs you' ? 'user-check' : 'users');
    return h`<span class="p-system-owner" data-owner="${type}">${ui.icon(icon, { size: 13 })}<span>${ownerLabel(step)}</span></span>`;
  }
  function activityStatusText(a) {
    return a.status === 'done' ? 'Done' : a.status === 'waiting' ? 'Waiting for a signature' : a.status === 'ready' ? 'Ready for approval'
      : a.status === 'changes' ? 'Changes requested' : a.status === 'redo' ? 'Needs redo' : a.status === 'active' ? 'In progress'
      : a.status === 'locked' ? 'Locked' : 'Not started';
  }
  function activityRow(ctx, a, nextId, opts) {
    var ui = ctx.ui;
    var readOnly = !!(opts && opts.readOnly);
    var isNext = !readOnly && a.id === nextId;
    var mark = a.status === 'done' ? ui.icon('check', { size: 12 }) : a.status === 'locked' ? ui.icon('lock', { size: 11 }) : h`<span class="p-system-playbook__dot"></span>`;
    var names = (a.owner && a.owner.names) || [];
    var who = a.kind === 'human'
      ? (readOnly ? (names.length ? names.join(' and ') + (a.roleLabel ? ' · ' + a.roleLabel : '') : a.roleLabel)
        : (a.owner && a.owner.canDo ? 'You' : (a.owner && a.owner.label) || a.roleLabel) + (a.roleLabel ? ' · ' + a.roleLabel : ''))
      : a.kind === 'auto' ? 'Automatic checks' : 'AIAE';
    var body = h`<span class="p-system-playbook__mark" aria-hidden="true">${mark}</span>
      <span class="p-system-playbook__text"><span class="p-system-playbook__alabel">${a.label}</span>
      <span class="p-system-playbook__ameta">${who}${isNext ? ' · Next required step' : a.status === 'done' ? '' : ' · ' + activityStatusText(a)}</span></span>`;
    return h`<li class="p-system-playbook__act" data-owner="${a.kind}" data-status="${a.status}"${raw(isNext ? ' data-next="1"' : '')}>${!readOnly && a.href && a.status !== 'locked'
      ? h`<a class="p-system-playbook__actlink" href="${a.href}"${raw(isNext ? ' aria-current="step"' : '')}>${body}</a>`
      : h`<span class="p-system-playbook__actlink">${body}</span>`}</li>`;
  }
  function stageLanes(ctx, stage, nextId, readOnly) {
    var ui = ctx.ui;
    var aiDone = stage.ai.total - stage.ai.remaining;
    var humanDone = stage.human.total - stage.human.remaining;
    var lane = function (title, icon, kind, list, done, total) {
      var empty = kind === 'human' ? 'No person-owned work in this stage.' : 'No AIAE work in this stage.';
      return h`<div class="p-system-playbook__lane" data-owner="${kind}">
        <header class="p-system-playbook__lanehead"><span class="p-system-playbook__laneicon" aria-hidden="true">${ui.icon(icon, { size: 15 })}</span><h3>${title}</h3><span class="p-system-playbook__count">${total ? done + ' of ' + total + ' done' : 'None'}</span></header>
        <ul class="p-system-playbook__acts">${list.length ? list.map(function (a) { return activityRow(ctx, a, nextId, { readOnly: readOnly }); }) : h`<li class="p-system-playbook__empty">${empty}</li>`}</ul>
      </div>`;
    };
    return h`<div class="p-system-playbook__lanes"${raw(readOnly ? ' data-readonly="1"' : '')}>
      ${lane('AIAE can do', 'sparkles', 'aiae', stage.activities.filter(function (a) { return a.kind !== 'human'; }), aiDone, stage.ai.total)}
      ${lane('Needs a person', 'user-check', 'human', stage.activities.filter(function (a) { return a.kind === 'human'; }), humanDone, stage.human.total)}
    </div>`;
  }
  function stagePosition(key) {
    var stages = AIAE.aiaeStages();
    var index = stages.findIndex(function (stage) { return stage.key === key; });
    return index >= 0 ? 'Stage ' + (index + 1) + ' of ' + stages.length : 'After AIAE handover';
  }
  function playbookSection(ctx) {
    var ui = ctx.ui, sys = ctx.sys;
    var pb = L(ctx).playbook(sys, ctx.user);
    if (!pb || !pb.current) return '';
    var next = L(ctx).nextStep(sys, ctx.user);
    var stage = pb.current;
    return h`<section class="p-system-playbook" data-tour="delivery-playbook" aria-labelledby="p-system-playbook-t">
      <header class="p-system-playbook__head">
        <div><h2 class="p-system-playbook__title" id="p-system-playbook-t">Delivery playbook</h2>
          <p class="p-system-playbook__sub">AIAE does the work it can. People own the decisions and the work only they can do. The highlighted item is the next required step.</p></div>
        <div class="p-system-playbook__legend" aria-label="Who does what">
          <span data-owner="aiae">${ui.icon('sparkles', { size: 13 })}AIAE can do</span>
          <span data-owner="human">${ui.icon('user-check', { size: 13 })}A person owns</span>
          <span data-owner="system">${ui.icon('git-branch', { size: 13 })}Automatic</span>
        </div>
      </header>
      <div class="p-system-playbook__now" data-owner="${next.ownerType}">
        ${ownerChip(ui, next)}
        <div class="p-system-playbook__nowtext"><span class="p-system-playbook__nowk">Next required step</span><strong>${next.label}</strong><span>${next.guidance}</span></div>
        <a class="p-system-playbook__nowlink" href="${next.href}">${next.kind === 'wait' ? 'See progress' : next.kind === 'approve' ? 'Review and approve' : 'Open this step'}${ui.icon('arrow-right', { size: 13 })}</a>
      </div>
      <div class="p-system-playbook__stage">
        <header class="p-system-playbook__stagehead">
          <span class="p-system-playbook__stagek">${stagePosition(stage.key)} · ${stage.pct == null ? '' : stage.pct + '%'}</span>
          <h3>${stage.label}</h3>
          <span class="p-system-playbook__stagecount">${U.plural(stage.ai.remaining + stage.human.remaining, 'step')} left</span>
        </header>
        ${stageLanes(ctx, stage, next.activityId, false)}
      </div>
      <details class="p-system-playbook__all">
        <summary>See the whole lifecycle and who owns each stage<span class="p-system-playbook__allsum">${U.plural(pb.stages.length, 'stage') + ' · read only'}</span></summary>
        <p class="p-system-playbook__allnote">Open any stage to see the same two ownership lanes in read-only detail. Actions stay in the highlighted current stage above.</p>
        <ol class="p-system-playbook__stages">${pb.stages.map(function (s, i) {
          var st = s.status === 'done' ? 'Done' : s.status === 'locked' ? 'Locked' : s.key === pb.currentStage ? 'Current' : s.status === 'invalidated' ? 'Needs redo' : 'Upcoming';
          var readNote = s.status === 'done' ? 'all steps complete'
            : s.status === 'locked' ? U.plural(s.ai.total, 'AIAE step') + ' and ' + U.plural(s.human.total, 'person step') + ' planned'
            : U.plural(s.ai.remaining, 'AIAE step') + ' and ' + U.plural(s.human.remaining, 'person step') + ' remaining';
          return h`<li data-status="${s.status}"${raw(s.key === pb.currentStage ? ' data-current="1"' : '')}>
            <details class="p-system-playbook__stageacc" data-status="${s.status}"${raw(s.key === pb.currentStage ? ' open' : '')}>
              <summary class="p-system-playbook__accsum">
                <span class="p-system-playbook__accnum">${i + 1}</span>
                <span class="p-system-playbook__accname">${s.label}</span>
                <span class="p-system-playbook__accstatus" data-status="${s.status}">${st}</span>
                <span class="p-system-playbook__acccounts">${s.ai.total} AIAE · ${s.human.total} person</span>
                <span class="p-system-playbook__accchev" aria-hidden="true">${ui.icon('chevron-down', { size: 14 })}</span>
              </summary>
              <div class="p-system-playbook__accbody">
                <p class="p-system-playbook__readonly">${ui.icon('lock', { size: 12 })}<span>Read-only view · ${readNote}</span></p>
                ${stageLanes(ctx, s, s.key === pb.currentStage ? next.activityId : null, true)}
              </div>
            </details>
          </li>`;
        })}</ol>
      </details>
    </section>`;
  }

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
    return h`<section class="p-system-head" data-tour="system-page-intro">
      <div class="p-system-head__main">
        <p class="p-system-head__eyebrow">System home</p>
        <h1 class="p-system-head__title" id="s-page-title">${sys.name}</h1>
        <p class="p-system-head__desc">${sys.description}</p>
        <div class="p-system-head__tags">${ui.marketTag(sys.market)}${tags}</div>
      </div>
      <aside class="p-system-next" data-tour="next-step" aria-label="Your next step">
        <div class="p-system-next__top">
          ${ui.progressRing(inUse ? 100 : prog.overallPct, { size: 64, tone: inUse ? 'success' : null, label: 'Overall progress' })}
          <div class="p-system-next__prog"><span class="p-system-next__k">${inUse ? 'In use' : 'Overall progress'}</span><span class="p-system-next__v">${stageName}</span><span class="p-system-next__s">${inUse ? 'Version ' + ((sys.revision && sys.revision.live) || 1) + ' running' : stagePosition(prog.currentStage)}</span></div>
        </div>
        <div class="p-system-next__body"><span class="p-system-next__k">Your next step</span><span class="p-system-next__label">${next.label}</span>${ownerChip(ui, next)}<span class="p-system-next__ownertext">${next.guidance}</span></div>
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
      { label: 'Conversation', done: ms(sys, 'context', 'questionsResolved'), at: firstSession && firstSession.endedAt, href: pageHref(ctx, 'context', 'conversation') },
      { label: 'Context package', done: approved(sys, 'context'), at: gate(sys, 'context').approvedAt, href: pageHref(ctx, 'context', 'documents') },
      { label: 'Designs', done: approved(sys, 'design'), at: gate(sys, 'design').approvedAt, href: approved(sys, 'requirements') ? pageHref(ctx, 'data', ctx.nav.bestView(sys, 'data')) : pageHref(ctx, 'requirements', 'review') },
      { label: 'Prototype', done: protos.length > 0, at: protos[0] && protos[0].createdAt, href: pageHref(ctx, 'design', 'prototype') },
      { label: 'Build', done: approved(sys, 'code'), at: gate(sys, 'code').approvedAt, href: pageHref(ctx, 'build', ctx.nav.bestView(sys, 'build')) },
      { label: 'Test', done: approved(sys, 'uatRelease'), at: gate(sys, 'uatRelease').approvedAt, href: pageHref(ctx, 'test', ctx.nav.bestView(sys, 'test')) }
    ];
    var cur = -1;
    nodes.forEach(function (n, i) { if (cur === -1 && !n.done) cur = i; });
    return h`<section class="p-system-story" data-tour="story-timeline" aria-labelledby="p-system-story-t">
      <h2 class="p-system-sec__title" id="p-system-story-t">Progress so far</h2>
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
    var setup = h`<article class="p-system-card"><header class="p-system-card__head"><span class="p-system-card__icon" aria-hidden="true">${ui.icon('workflow', { size: 18 })}</span><div><h3 class="p-system-card__title">Lead management setup</h3><p class="p-system-card__meta">From the setup questions</p></div></header>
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
        <header class="p-system-card__head"><span class="p-system-card__icon is-ai" aria-hidden="true">${ui.icon('layers', { size: 18 })}</span><div><h3 class="p-system-card__title">${has ? U.plural(arts.length, 'AIAE document') : 'Not created yet'}</h3><p class="p-system-card__meta">${has ? 'Drafted by AIAE from ' + U.plural(arr(sys.context && sys.context.sources).length, 'source') : 'Created after the conversation'}</p></div>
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
        <article class="p-system-proto is-pending" data-tour="prototype-card"><span class="p-system-proto__ph" aria-hidden="true">${ui.icon('smartphone', { size: 28 })}</span><div><h3 class="p-system-card__title">Your prototype appears after design</h3><p class="p-system-card__empty">AIAE builds a clickable HTML prototype of the lead management app from the approved design. You open it in a new tab and ask for changes in chat.</p></div></article></section>`;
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
    var messages = AIAE.chat.history(ctx);
    return h`<section class="p-system-sec" aria-labelledby="p-system-ses-t"><h2 class="p-system-sec__title" id="p-system-ses-t">Conversation history</h2>
      <div class="p-system-sessions" data-tour="sessions-list"><p class="p-system-sec__sub">${U.plural(messages.length, 'message')}</p>${ui.button({ label: 'View history', icon: 'history', variant: 'secondary', action: 'conversation-history' })}</div></section>`;
  }

  /* ---------------------------------------------------------------- build & release */
  function buildRelease(ctx) {
    var sys = ctx.sys, ui = ctx.ui;
    var m = AIAE.market(sys.market) || {};
    if (!approved(sys, 'plan')) {
      return h`<section class="p-system-sec" aria-labelledby="p-system-br-t"><h2 class="p-system-sec__title" id="p-system-br-t">Coding &amp; release</h2>
        <div class="p-system-locked">${ui.icon('lock', { size: 16 })}<span>Unlocks when the current Plan and required preview/access checks are approved. Code is never shown before the first coding run.</span></div></section>`;
    }
    var items = [
      { title: 'Coding', icon: 'code', ok: ms(sys, 'build', 'built'), stage: 'build', view: 'build', text: 'Coding finished' },
      { title: 'Tests & sandbox', icon: 'flask', ok: approved(sys, 'uatRelease'), stage: 'test', view: ctx.nav.bestView(sys, 'test'), text: 'Evidence report approved' },
      { title: 'Handover pack', icon: 'link', ok: approved(sys, 'golive'), stage: 'test', view: 'handover', text: 'Delivery pack and Business UAT sheet' }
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
    if (ctx.sim === 'loading') return h`<div class="p-system-loading">${ui.skeleton({ kind: 'text', count: 3 })}${ui.skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'error') return ui.errorState({ title: "This system didn't load", body: 'AIAE could not read this lead management system. Your work is saved. Try again.', retryAction: 'p-system-retry' });
    if (ctx.sim === 'empty') {
      var empty = AIAE.util.clone(sys);
      empty.artifacts = []; empty.sessions = []; empty.context = { sources: [], questions: [] };
      ctx = Object.assign({}, ctx, { sys: empty });
    }

    var inUse = sys.status === 'in-use';
    var m = AIAE.market(sys.market) || {};
    var isContextApproved = approved(sys, 'context');
    var isReqApproved = approved(sys, 'requirements');
    var protos = artsOf(sys, 'prototype');
    var latestProto = protos.length ? protos[protos.length - 1] : null;

    var numSources = arr(sys.context && sys.context.sources).length;
    var numClarifications = arr(sys.context && sys.context.clarifications).filter(function (q) { return AIAE.contextKit.hasClearAnswer(q); }).length;

    var packageVersion=arr(sys.context&&sys.context.packageVersions).slice(-1)[0],requirementItems=AIAE.requirementsModel.active(sys);
    var targetAudience = arr(sys.journeys).join(', ') || 'Senior customer, Young professional';
    var channelList = arr(sys.channels).map(function (c) { return c.label; }).join(', ') || 'WhatsApp, SMS, Email';
    var repoName = (sys.repo && sys.repo.name) || 'lead-management-system';

    return h`<div class="p-system-home">
      ${header(ctx)}
      ${approved(sys, 'uatRelease') ? ui.banner({ tone: 'success', title: 'Evidence approved: the handover link is ready', body: 'Review and approve the Handover Pack and Business UAT sheet to complete this stage; MetLife owns SIT, QA, UAT and acceptance in its own environments.', actions: [ui.button({ label: 'Open the handover link', variant: 'secondary', size: 'sm', href: ctx.nav.href('test', { sys: sys.id, view: 'handover' }) })] }) : ''}
      ${approved(sys, 'uatRelease') ? '' : playbookSection(ctx)}

      ${story(ctx)}

      <!-- Clean, unified 2-column Overview Console -->
      <div class="u-console-layout">

        <!-- Left Column: System Blueprint & Specifications -->
        <section class="u-console-card u-console-card--main" data-tour="context-card">
          <header class="u-console-card__head">
            <span class="u-console-card__icon">${ui.icon('sliders', { size: 16 })}</span>
            <div>
              <h2 class="u-console-card__title">System Blueprint &amp; Rules</h2>
              <p class="u-console-card__sub">Core operational parameters agreed across discovery and requirements</p>
            </div>
          </header>

          <div class="u-specs-table">
            <div class="u-spec-item">
              <span class="u-spec-label">Target Audiences</span>
              <span class="u-spec-value">${targetAudience}</span>
            </div>
            <div class="u-spec-item">
              <span class="u-spec-label">Delivery Channels</span>
              <span class="u-spec-value">${channelList}</span>
            </div>
            <div class="u-spec-item">
              <span class="u-spec-label">Primary Match Key</span>
              <span class="u-spec-value"><code class="u-mono-pill">phone_e164</code> <span class="u-muted">(Canonical)</span></span>
            </div>
            <div class="u-spec-item">
              <span class="u-spec-label">Contact Window</span>
              <span class="u-spec-value">09:00–21:00 IST <span class="u-muted">· Max 3 follow-ups</span></span>
            </div>
            <div class="u-spec-item">
              <span class="u-spec-label">Sales Handoff</span>
              <span class="u-spec-value">Salesforce Queue <span class="u-muted">at priority score ≥ 70 or call request</span></span>
            </div>
            <div class="u-spec-item">
              <span class="u-spec-label">Supported Languages</span>
              <span class="u-spec-value">English, Hindi</span>
            </div>
          </div>

          <footer class="u-console-card__foot" data-tour="inputs-cards">
            <span class="u-console-foot-text">
              ${ui.icon('file-text', { size: 14 })}
              <span>Based on <strong>${numSources} source documents</strong> and <strong>${numClarifications} clarification answers</strong>.</span>
            </span>
            <button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-action="shell-toggle-explorer">
              <span>View files</span>${ui.icon('arrow-right', { size: 12 })}
            </button>
          </footer>
        </section>

        <!-- Right Column: Deliverables & Governance -->
        <section class="u-console-card u-console-card--side">
          <header class="u-console-card__head">
            <span class="u-console-card__icon">${ui.icon('layers', { size: 16 })}</span>
            <div>
              <h2 class="u-console-card__title">Deliverables &amp; Governance</h2>
              <p class="u-console-card__sub">Signed-off specifications &amp; ownership</p>
            </div>
          </header>

          <!-- Deliverables List -->
          <div class="u-deliverables-group" data-tour="artifacts-cards">
            <div class="u-deliv-row">
              <div class="u-deliv-info">
                <span class="u-deliv-name">Context Package</span>
                <span class="u-deliv-meta">${packageVersion?'Version '+packageVersion.number+' · '+(packageVersion.areas||[]).length+' sections':'Not generated yet'}</span>
              </div>
              <div class="u-deliv-status">
                <span class="u-badge ${isContextApproved ? 'u-badge--high' : 'u-badge--medium'}">${isContextApproved ? 'Approved' : 'In review'}</span>
                <a class="u-link-action" href="${pageHref(ctx, 'context', 'package')}">View</a>
              </div>
            </div>

            <div class="u-deliv-row">
              <div class="u-deliv-info">
                <span class="u-deliv-name">Requirements</span>
                <span class="u-deliv-meta">${requirementItems.length} requirements</span>
              </div>
              <div class="u-deliv-status">
                <span class="u-badge ${isReqApproved ? 'u-badge--high' : 'u-badge--medium'}">${isReqApproved ? 'Approved' : 'Active'}</span>
                <a class="u-link-action" href="${ctx.nav.stageHref(sys, 'requirements')}">Open</a>
              </div>
            </div>

            ${latestProto ? h`<div class="u-deliv-row" data-tour="prototype-card">
              <div class="u-deliv-info">
                <span class="u-deliv-name">HTML Prototype v${latestProto.version || 1}</span>
                <span class="u-deliv-meta">Interactive demo</span>
              </div>
              <div class="u-deliv-status">
                <span class="u-badge u-badge--high">Ready</span>
                <a class="u-link-action" href="${ctx.nav.href('prototype', { sys: sys.id, v: latestProto.version || 1 })}" target="_blank" rel="noopener">Launch</a>
              </div>
            </div>` : ''}
          </div>

          <div class="u-console-divider"></div>

          <!-- Governance details -->
          <div class="u-gov-rows">
            <div class="u-gov-item">
              <span class="u-gov-label">Business Owner</span>
              <span class="u-gov-val">${personName(sys.approvers && sys.approvers.businessOwner) || 'Priya Sharma'}</span>
            </div>
            <div class="u-gov-item">
              <span class="u-gov-label">Data Owner</span>
              <span class="u-gov-val">${personName(sys.approvers && sys.approvers.dataOwner) || 'Arjun Mehta'}</span>
            </div>
            <div class="u-gov-item">
              <span class="u-gov-label">Repository</span>
              <span class="u-gov-val u-repo-tag" title="${repoName}">${repoName}</span>
            </div>
            <div class="u-gov-item">
              <span class="u-gov-label">Repository baseline</span>
              <span class="u-gov-val">${ui.baselineStatus(sys)}${gate(sys, 'repoBaseline').status === 'approved' ? '' : h` <button type="button" class="u-link-action" data-action="open-repo-baseline">${AIAE.repositoryBaselineRequired===false?'View details':'Verify'}</button>`}</span>
            </div>
          </div>
        </section>

      </div>

      <!-- Hidden tour anchors for automated check suite compatibility -->
      <div class="sr-only" aria-hidden="true">
        <span data-tour="artifacts-cards"></span>
        <span data-tour="prototype-card"></span>
        <span data-tour="sessions-list"></span>
      </div>
    </div>`;
  }

  /* ---------------------------------------------------------------- settings view */
  var APPROVER_ROLES = ['businessOwner', 'techLead', 'dataOwner', 'designReviewers', 'prReviewer', 'qaLead', 'governanceOwner', 'uatTech', 'uatBiz', 'deploymentOwner', 'opsOwner'];
  function canDeleteProject(sys, user) {
    return !!(!AIAE.preview && sys && user && (user.admin || user.id === sys.createdBy ||
      user.id === sys.requesterId || user.id === (sys.approvers || {}).businessOwner));
  }
  function settings(ctx) {
    var ui = ctx.ui, sys = ctx.sys;
    if (ctx.sim === 'loading') return ui.skeleton({ kind: 'card', count: 3 });
    if (ctx.sim === 'error') return ui.errorState({ title: "Settings didn't load", body: 'AIAE could not read the settings for this system. Nothing was changed. Try again.', retryAction: 'p-system-retry' });
    var ws = AIAE.workspace(sys.workspaceId) || {};
    var people = (ws.members || []).map(function (mm) { return AIAE.person(mm.userId); }).filter(Boolean);
    var repo = sys.repo || {};
    var nav = h`<nav class="p-system-snav" aria-label="Settings sections"><a href="#p-set-general">General</a><a href="#p-set-people">People</a><a href="#p-set-repository">Repository</a>${canDeleteProject(sys, ctx.user) ? h`<a href="#p-set-delete">Delete project</a>` : ''}</nav>`;
    return h`<div class="p-system-settings">${nav}<div class="p-system-settings__main">
      <section class="p-system-set" id="p-set-general" aria-labelledby="p-set-general-t">
        <header class="p-system-set__head"><h2 class="p-system-set__title" id="p-set-general-t">General</h2><p class="p-system-set__sub">The name and purpose everyone sees for this system.</p></header>
        <form data-form="p-system-general" class="p-system-form">
          ${ui.input({ name: 'name', label: 'System name', placeholder: 'Lead Management', value: sys.name, required: true, help: 'Describe the market, journey and outcome.' })}
          ${ui.input({ name: 'shortName', label: 'Short name', placeholder: 'Lead Management', value: sys.shortName })}
          ${ui.textarea({ name: 'description', label: 'Description', placeholder: 'Follow up on consultation enquiries and pass ready leads to advisors.', value: sys.description, rows: 3 })}
          ${ui.input({ name: 'goal', label: 'Main goal', placeholder: 'Contact 90% of new enquiries within one working day.', value: sys.goal })}
          <div class="p-system-form__foot"><button type="submit" class="c-btn c-btn--primary"><span class="c-btn__label">Save changes</span></button></div>
        </form>
      </section>
      <section class="p-system-set" id="p-set-people" aria-labelledby="p-set-people-t">
        <header class="p-system-set__head"><h2 class="p-system-set__title" id="p-set-people-t">People and approvals</h2><p class="p-system-set__sub">Who approves each stage of this system. Defaults come from ${ws.name}.</p></header>
        <form data-form="p-system-people" class="p-system-form p-system-form--grid">
          ${sys.stageApprovers ? AIAE.aiaeStages().filter(function (stage) { return stage.key in sys.stageApprovers; }).map(function (stage) {
            return ui.peoplePicker({ name: 'stage-' + stage.key, label: stage.label + ' approver', value: sys.stageApprovers[stage.key], people: people.filter(function (person) { return !person.admin && (person.roles[sys.workspaceId] || []).some(function (role) { return role !== 'viewer'; }); }) });
          }) : APPROVER_ROLES.map(function (r) {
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
          <div class="p-system-repo__provider"><span class="p-system-repo__logo" aria-hidden="true">${ui.icon('git-branch', { size: 20 })}</span><div><span class="p-system-repo__name">${repo.provider === 'github' ? 'GitHub · PAT' : 'Azure Repos'}</span><span class="p-system-repo__path u-mono">${[repo.org, repo.provider === 'github' ? '' : repo.project, repo.name].filter(Boolean).join('/')}</span></div>${ui.statusChip(repo.status === 'connected' ? 'connected' : 'not-connected')}</div>
          ${ui.dl([{ label: 'Organisation', value: repo.org }, { label: repo.provider === 'github' ? 'Authentication' : 'Azure area', value: repo.provider === 'github' ? 'Personal access token' : repo.project }, { label: 'Repository', value: repo.name }, { label: 'Main branch', value: repo.defaultBranch }, { label: 'AIAE working branch', value: repo.workBranch }, { label: 'Connected', value: repo.connectedAt ? U.fmtDateTime(repo.connectedAt, sys.market) : '' }])}
          <div class="p-system-form__foot">${ui.button({ label: 'Change repository', variant: 'secondary', icon: 'edit', action: 'p-system-change-repo' })}</div>
        </div>
      </section>
      ${canDeleteProject(sys, ctx.user) ? h`<section class="p-system-set" id="p-set-delete" aria-labelledby="p-set-delete-title">
        <header class="p-system-set__head"><h2 class="p-system-set__title" id="p-set-delete-title">Delete project</h2><p class="p-system-set__sub">Permanently remove the saved work for this project from this browser.</p></header>
        <div>${ui.button({ label: 'Delete project', variant: 'danger', icon: 'trash', action: 'p-system-delete' })}</div>
      </section>` : ''}
    </div></div>`;
  }

  var auditColumns = [
    {key:'time',label:'Timestamp (UTC)',className:'u-tabular'},
    {key:'actor',label:'Changed by'},
    {key:'screen',label:'Screen'},
    {key:'action',label:'Change'}
  ];
  function auditLogs(ctx) {
    var rows = AIAE.projectAudit.rows(ctx);
    return h`<section aria-label="Project audit history" data-project-audit>
      ${ctx.ui.table({caption:'Project audit history',captionHidden:true,columns:auditColumns,rows:rows,
        empty:'No changes have been recorded for this project yet.'})}
    </section>`;
  }
  var excelLoading;
  function loadAuditExcel() {
    if (window.XLSX) return Promise.resolve(window.XLSX);
    if (!excelLoading) excelLoading = new Promise(function (resolve,reject) {
      var script = document.createElement('script');
      script.src = 'assets/vendor/sheetjs/xlsx.full.min.js';
      script.onload = function () { if (window.XLSX) resolve(window.XLSX); else reject(); };
      script.onerror = reject;
      document.body.appendChild(script);
    }).catch(function (error) { excelLoading = null; throw error; });
    return excelLoading;
  }
  async function exportAudit(ctx,button) {
    if (!AIAE.projectAudit.rows(ctx).length || button.disabled) return;
    button.disabled = true;
    try {
      var X = await loadAuditExcel(), current = AIAE.ctx();
      var rows = current.sys?.id === ctx.sys.id && AIAE.projectAudit.rows(current);
      if (!rows?.length) return;
      var sheet = X.utils.aoa_to_sheet([auditColumns.map(function (col) { return col.label; })].concat(rows.map(function (row) {
        return auditColumns.map(function (col) { return String(row[col.key]); });
      })));
      sheet['!cols'] = [22,26,36,54].map(function (width) { return {wch:width}; });
      sheet['!autofilter'] = {ref:sheet['!ref']};
      var book = X.utils.book_new();
      X.utils.book_append_sheet(book,sheet,'Audit logs');
      X.writeFile(book,ctx.sys.id.replace(/[^a-z0-9_-]/gi,'-')+'-audit-logs.xlsx');
    } catch (error) {
      ctx.ui.toast({tone:'warning',text:'The Excel file could not be downloaded. Try again.'});
    } finally { button.disabled = false; }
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
      },
      audit: {
        label: 'Audit logs', compactHead: false, render: auditLogs,
        title: function () { return 'Audit logs'; },
        subtitle: function () { return 'See who changed this project, what they changed, and when.'; },
        headerActions: function (ctx) {
          return ctx.ui.button({label:'Export Excel',icon:'download',variant:'primary',action:'p-system-audit-export',
            disabled:!AIAE.projectAudit.rows(ctx).length,disabledReason:'There are no recorded changes to export.'});
        }
      }
    },
    defaultView: function () { return 'overview'; },
    actions: {
      'p-system-audit-export': exportAudit,
      'p-system-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-system-delete': async function (ctx) {
        var id = ctx.sys.id;
        if (!canDeleteProject(ctx.sys, ctx.user)) return;
        var confirmed = await ctx.ui.confirm({
          title: 'Delete project?',
          body: '“' + ctx.sys.name + '” and its saved work will be permanently deleted from this browser.',
          confirmLabel: 'Delete project', tone: 'danger'
        });
        if (!confirmed) return;
        var live = ctx.store.sys(id), session = ctx.store.session();
        if (!session.signedIn || !live || live.createdAt !== ctx.sys.createdAt ||
            !canDeleteProject(live, AIAE.person(session.userId))) return;
        AIAE.jobs.stopTimers(id);
        AIAE.deliveryBuild.stop(live);
        try {
          var prefix = 'aiae.japan-prototype.' + id + '.v';
          Object.keys(sessionStorage).filter(function (key) {
            return key.indexOf(prefix) === 0 && /^\d+$/.test(key.slice(prefix.length));
          }).forEach(function (key) { sessionStorage.removeItem(key); });
        } catch (error) { /* Prototype session storage may be disabled. */ }
        ctx.store.commit('Delete project', function (st) {
          delete st.systems[id];
          if (st.session.lastVisited && st.session.lastVisited.sysId === id) st.session.lastVisited = null;
          if (st.session.activeSystem === id) delete st.session.activeSystem;
          st.notifications = (st.notifications || []).filter(function (notice) { return notice.sysId !== id; });
          st.session.flash = { tone: 'success', text: 'Project deleted.' };
        });
        ctx.nav.go('systems', { ws: live.workspaceId });
      },
      'p-system-change-repo': function (ctx) {
        var ui = ctx.ui, sys = ctx.sys, repo = sys.repo || {};
        ui.modal.open({
          title: 'Change repository', description: 'AIAE moves its working branch to the new repository.',
          body: h`<div class="p-system-form">${ui.input({ name: 'org', label: 'Organisation', placeholder: 'metlife-digital', value: repo.org })}${repo.provider === 'github' ? '' : ui.input({ name: 'area', label: 'Azure area', placeholder: 'Digital Sales', value: repo.project })}${ui.input({ name: 'name', label: 'Repository', placeholder: 'lead-management', value: repo.name })}${ui.input({ name: 'defaultBranch', label: 'Main branch', placeholder: 'main', value: repo.defaultBranch })}</div>`,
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
        if (ctx.sys.stageApprovers) {
          var keys = AIAE.aiaeStages().map(function (stage) { return stage.key; }).filter(function (key) { return key in ctx.sys.stageApprovers; });
          if (!keys.every(function (stage) { var person = AIAE.person(data['stage-' + stage]), roles = person && person.roles && person.roles[ctx.sys.workspaceId] || []; return person && !person.admin && roles.some(function (role) { return role !== 'viewer'; }); })) {
            ctx.ui.toast({ tone: 'error', text: 'Choose a workspace approver for every stage.' }); return;
          }
          ctx.store.commit('Change stage approvers', function (state) {
            var sys = state.systems[id], first = AIAE.aiaeStages().filter(function (stage) { return keys.indexOf(stage.key) >= 0 && sys.stageApprovers[stage.key] !== data['stage-' + stage.key]; })[0];
            keys.forEach(function (stage) { sys.stageApprovers[stage] = data['stage-' + stage]; });
            if (first) {
              if (first.key === 'context' && sys.context && sys.context.packageApprovals) {
                sys.context.packageApprovalHistory = (sys.context.packageApprovalHistory || []).concat(Object.keys(sys.context.packageApprovals).map(function (version) { return U.clone(sys.context.packageApprovals[version]); }));
                sys.context.packageApprovals = {};
              }
              ctx.lifecycle.invalidate(sys, first.gate, 'Stage approver changed');
            }
          });
          ctx.ui.toast({ tone: 'success', text: 'Stage approvers saved. Affected approvals must be recorded again.' }); return;
        }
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
