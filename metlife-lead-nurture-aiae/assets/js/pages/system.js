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
        <h2 class="p-system-head__title" id="s-page-title">${sys.name}</h2>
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
      { title: 'Business Sign-Off', icon: 'link', ok: approved(sys, 'golive'), stage: 'test', view: 'handover', text: 'Delivery pack and Business UAT sheet' }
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
  var overviewPages = {}, activityPages = {};
  var progressGroups = [
    {label:'Requirements',stages:['context','requirements']}, {label:'Design',stages:['data','design']},
    {label:'Validation',stages:['cases','synthetic','prototype']}, {label:'Build',stages:['plan','build']}, {label:'Handover',stages:['test']}
  ];
  function permittedRoute(ctx,page,view) {
    var stage=AIAE.workspaceAccess.stageFor(page);
    return (!stage || AIAE.workspaceAccess.canView(ctx,stage,view)) && AIAE.tour.allows(page,{view:view},ctx);
  }
  function selectedRecord(store) {
    var versions=arr(store?.versions);
    return versions.find(function(item){return String(item.id ?? item.number ?? item.v)===String(store.currentId);}) || versions.at(-1);
  }
  function recordNumber(record) { return record?.number ?? record?.v ?? record?.version ?? (typeof record?.id==='number' || /^\d+$/.test(String(record?.id || '')) ? record.id : null); }
  function positiveApproval(value,record) {
    if(!value || ['pending','rejected','changes_requested','changes-requested','invalidated'].includes(value.status))return false;
    if(value.version!=null && String(value.version)!==String(recordNumber(record)))return false;
    if(value.number!=null && String(value.number)!==String(recordNumber(record)))return false;
    if(value.basis!=null && record.basis!=null && JSON.stringify(value.basis)!==JSON.stringify(record.basis))return false;
    if(value.snapshot && JSON.stringify(value.snapshot)!==JSON.stringify(record))return false;
    return value.status==='approved' || !!(value.by && value.at) || !!(value.approvedBy && value.approvedAt);
  }
  function savedReview(store,record) {return arr(store?.reviews).find(function(review){return String(review.version)===String(recordNumber(record)) && positiveApproval(review,record);});}
  function savedWork(ctx) {
    var sys=ctx.sys, c=sys.context || {}, rows=[], covered=new Set();
    function add(title,page,view,record,gk,options) {
      options=options || {};
      if(!record || !permittedRoute(ctx,page,view))return;
      var g=sys.gates?.[gk] || {}, approval=record.approval || options.approval;
      var approved=!['invalidated','changes-requested'].includes(g.status) && (positiveApproval(approval,record) || record.status==='approved' || (gk==='code' && g.status==='approved' && String(g.version)===String(recordNumber(record))));
      var status=options.status || (approved ? 'Approved' : g.status==='changes-requested' ? 'Changes requested' : g.status==='invalidated' ? 'Needs review' : 'Saved');
      rows.push({title:title,page:page,view:view,version:options.version || (recordNumber(record)!=null?'Version '+recordNumber(record):'Not recorded'),status:status,
        tone:['Approved','Recorded'].includes(status)?'success':status==='Changes requested'||status==='Needs review'?'warning':null,
        href:pageHref(ctx,AIAE.stageByPage(page)?.key || 'context',view,options.params),icon:options.icon || 'file-text'});
      (options.kinds || []).forEach(function(kind){covered.add(kind);});
    }
    var answers=arr(c.clarificationVersions).at(-1), answered=arr(c.clarifications).some(function(q){return q.status==='answered' && (q.answer || q.answerLabel);});
    if(answers || answered)add('Clarification answers','context','conversation',answers || {},'context',{version:'Saved answers',status:'Recorded',icon:'check-circle'});
    add('Saved Understanding','context','analysis',c.understandingApproval || arr(c.understandingApprovals).at(-1),'context',{approval:c.understandingApproval || arr(c.understandingApprovals).at(-1),kinds:['understanding']});
    var packageRecord=arr(c.packageVersions).at(-1);
    add('Context review','context','package',packageRecord,'context',{approval:c.packageApprovals?.[recordNumber(packageRecord)],kinds:['context-summary','source-register','journey-map','assumptions','context-package']});
    var requirements=selectedRecord(sys.requirements);
    add('Business requirements','requirements','review',requirements,'requirements',{approval:sys.requirements?.approvals?.[recordNumber(requirements)],kinds:['requirements','requirements-draft']});
    add('Data sources','data','mapping',arr(sys.data?.sourceVersions).at(-1) || arr(sys.data?.sourceApprovals).at(-1),null,{status:'Saved',kinds:['data-sources']});
    add('Field mapping','data','mapping',selectedRecord(sys.data?.mapping),'data',{approval:savedReview(sys.data?.mapping,selectedRecord(sys.data?.mapping)),kinds:['data-mapping']});
    add('Data flow','data','flow',selectedRecord(sys.data?.flowContracts),'data',{approval:savedReview(sys.data?.flowContracts,selectedRecord(sys.data?.flowContracts)),kinds:['data-flow']});
    add('ER diagram','data','model',selectedRecord(sys.data?.modelContracts),'data',{approval:savedReview(sys.data?.modelContracts,selectedRecord(sys.data?.modelContracts)),kinds:['database-design']});
    add('Architecture','design','architecture',selectedRecord(sys.design?.contracts),'design',{approval:sys.design?.signoff,kinds:['architecture','ai-architecture']});
    var cases=selectedRecord(sys.requirements?.cases);
    add('Test cases','cases','cases',cases,'testCases',{approval:sys.requirements?.cases?.approvals?.[recordNumber(cases)],kinds:['test-scenarios','test-cases','uat-sheet-draft']});
    add('Interactive prototype','interactive-prototype','prototype',arr(sys.design?.versions).at(-1),'preview',{approval:sys.interactivePrototype?.approval,kinds:['prototype','html-prototype']});
    add('Synthetic test data','synthetic-data','data',selectedRecord(sys.syntheticData),'synthetic',{approval:sys.syntheticData?.approval,kinds:['synthetic-data','dataset']});
    add('Implementation plan','plan','plan',selectedRecord(sys.plan),'plan',{approval:sys.plan?.approval,kinds:['build-plan']});
    add('Code build','build','build',sys.build?.localRun || arr(sys.build?.localHistory).at(-1),'code',{kinds:['build-candidate']});
    add('Application testing','test','final',sys.deliveryFinal || arr(sys.deliveryFinalHistory).at(-1),'uatRelease',{kinds:['final-test-report','test-report']});
    arr(sys.artifacts).forEach(function(artifact) {
      if(covered.has(artifact.kind))return;
      var stage=AIAE.stage(artifact.stage), page=stage?.page, view=stage?.views?.[0]?.key;
      if(!page || !view || !permittedRoute(ctx,page,view))return;
      add(artifact.title,page,view,artifact,stage.gate,{status:artifact.status==='approved'?'Approved':artifact.status==='stale'?'Needs review':artifact.status==='drafting'?'Draft':'Saved',icon:artifact.icon || 'file-text'});
    });
    return rows;
  }
  function savedTable(ctx) {
    var ui=ctx.ui, rows=ctx.sim==='empty'?[]:savedWork(ctx), state=overviewPages[ctx.sys.id] ||= {page:0,size:10};
    var count=rows.length,pages=Math.max(1,Math.ceil(count/state.size));state.page=Math.min(state.page,pages-1);
    var from=state.page*state.size;
    return h`<section class="p-project-saved" aria-labelledby="saved-work-title"><header><h2 id="saved-work-title">Saved work</h2></header>
      ${count ? h`<div class="p-project-table-scroll" tabindex="0" role="region" aria-label="Saved project work"><table class="c-table p-project-table"><caption class="sr-only">Saved project work</caption><thead><tr><th scope="col">No.</th><th scope="col">Deliverable</th><th scope="col">Version</th><th scope="col">Status</th><th scope="col" class="p-project-table__actions">Actions</th></tr></thead><tbody>${rows.slice(from,from+state.size).map(function(row,index){return h`<tr><td>${from+index+1}</td><td><a class="p-project-deliverable" href="${row.href}"><span>${ui.icon(row.icon,{size:16})}</span><strong>${row.title}</strong></a></td><td>${row.version}</td><td>${ui.tag({label:row.status,tone:row.tone})}</td><td class="p-project-table__actions">${ui.iconButton({label:'View '+row.title,icon:'eye',href:row.href,size:'sm'})}</td></tr>`;})}</tbody></table></div>
      <footer class="p-project-pagination"><span>Showing ${from+1}–${Math.min(from+state.size,count)} of ${count} items</span><div><label class="sr-only" for="p-project-saved-size">Items per page</label><select id="p-project-saved-size">${[10,25,50].map(function(size){return h`<option value="${size}" ${raw(size===state.size?'selected':'')}>${size}</option>`;})}</select>${ui.iconButton({label:'Previous page',icon:'chevron-left',action:'p-project-saved-page',data:{direction:-1},disabled:state.page===0,disabledReason:'This is the first page.'})}<span aria-current="page" class="p-project-current-page">${state.page+1}</span>${ui.iconButton({label:'Next page',icon:'chevron-right',action:'p-project-saved-page',data:{direction:1},disabled:state.page>=pages-1,disabledReason:'This is the last page.'})}</div></footer>` : h`<div class="p-project-empty">${ui.emptyState({icon:'file-text',title:'No saved work yet',body:'Completed reviews and generated deliverables will appear here.'})}</div>`}</section>`;
  }
  function overview(ctx) {
    var ui=ctx.ui,sys=ctx.sys,progress=L(ctx).progress(sys),next=L(ctx).nextStep(sys,ctx.user);
    var group=progressGroups.find(function(item){return item.stages.includes(progress.currentStage);}) || progressGroups.at(-1);
    var complete=progressGroups.filter(function(item){return item.stages.every(function(key){return progress.stages[key]?.status==='done';});}).length;
    var pct=Math.max(0,Math.min(100,Math.round(progress.overallPct || 0)));
    var job=Object.values(sys.jobs || {}).find(function(item){return item.status==='running';});
    return h`<div class="p-system-overview" data-context-help="off"><section class="p-project-progress" data-tour="system-page-intro" aria-label="Project progress"><div class="p-project-progress__body"><div class="p-project-progress__title"><h2 id="p-system-story-t">Progress so far</h2><strong>${pct}%</strong></div>${ui.progressBar(pct,{size:6,label:'Project progress',autoTone:false})}<p>${group.label} · Stage ${progressGroups.indexOf(group)+1} of ${progressGroups.length} · ${complete} complete</p>${sys.description?h`<p class="p-project-progress__description">${sys.description}</p>`:''}</div>${job?h`<p class="p-project-progress__run" role="status">${job.label || job.title || 'AIAE is preparing the current stage.'}</p>`:''}${next?.href?h`<a class="c-btn c-btn--primary" href="${next.href}" data-tour="next-step">${next.label}${ui.icon('arrow-right',{size:16})}</a>`:''}</section>
      <div class="p-project-overview-body">${ctx.sim==='loading'?ui.skeleton({kind:'table',count:5}):ctx.sim==='error'?ui.errorState({title:'Project progress could not be loaded',body:'Try loading your saved project again.',retryAction:'p-system-retry'}):savedTable(ctx)}</div></div>`;
  }

  /* ---------------------------------------------------------------- settings view */
  var APPROVER_ROLES = ['businessOwner', 'techLead', 'dataOwner', 'designReviewers', 'prReviewer', 'qaLead', 'governanceOwner', 'uatTech', 'uatBiz', 'deploymentOwner', 'opsOwner'];
  function canDeleteProject(sys, user) {
    return !!(!AIAE.preview && sys && user && (user.admin || user.id === sys.createdBy ||
      user.id === sys.requesterId || user.id === (sys.approvers || {}).businessOwner));
  }
  var generalDrafts = {}, reviewModes = {};
  var settingsSections = [{key:'general',label:'General'},{key:'token-usage',label:'Token usage'},{key:'activity',label:'Activity',owner:true},{key:'reviews',label:'Review policy',admin:true},{key:'repository',label:'Code repository'},{key:'archive',label:'Archive and deletion',owner:true}];
  function projectAdmin(ctx) { return AIAE.workspaceAccess.isAdmin(ctx.user,ctx.sys.workspaceId,ctx.session); }
  function visibleSettings(ctx) { return settingsSections.filter(function(section){return (!section.admin || projectAdmin(ctx)) && (!section.owner || canDeleteProject(ctx.sys,ctx.user));}); }
  function settingsSection(ctx) {
    var key=ctx.params.section || (window.location.hash.match(/^#system-settings-([a-z-]+)/) || [])[1] || 'general';
    key={people:'reviews',delete:'archive',repo:'repository'}[key] || key;
    return visibleSettings(ctx).find(function(section){return section.key===key;})?.key || 'general';
  }
  function settingsHref(ctx,section) { return ctx.nav.systemHref(ctx.sys,{view:'settings',section:section}); }
  function generalDraft(ctx) {
    var sys=ctx.sys,draft=generalDrafts[sys.id];
    if(!draft || (draft.name===draft.baseName && draft.description===draft.baseDescription && (draft.baseName!==sys.name || draft.baseDescription!==(sys.description || '')))) {
      draft=generalDrafts[sys.id]={name:sys.name,description:sys.description || '',baseName:sys.name,baseDescription:sys.description || ''};
    }
    return draft;
  }
  function generalChanged(ctx) { var draft=generalDraft(ctx);return draft.name.trim()!==ctx.sys.name || draft.description.trim()!==(ctx.sys.description || '').trim(); }
  function generalSettings(ctx) {
    var ui=ctx.ui,draft=generalDraft(ctx);
    return h`<section class="p-project-settings-card" aria-labelledby="p-set-general-t"><h2 id="p-set-general-t">Project details</h2><p>Update the name and description shown to everyone on the project.</p><form id="project-details-form" data-form="p-system-general" class="p-system-form">
      ${ui.input({name:'name',label:'Project name',value:draft.name,required:true,maxlength:120})}${ui.textarea({name:'description',label:'Description',value:draft.description,rows:3,maxlength:2000})}
      <p class="p-project-form-error" data-project-general-error role="alert" hidden></p>
    </form></section>`;
  }
  function policyRows(ctx) {
    var sys=ctx.sys,stageBased=!!sys.stageApprovers;
    return stageBased ? AIAE.aiaeStages().filter(function(stage){return stage.key in sys.stageApprovers;}).map(function(stage){return {key:'stage-'+stage.key,label:AIAE.stageLabel(stage.key,sys.market),value:sys.stageApprovers[stage.key]};}) : APPROVER_ROLES.map(function(role){var value=sys.approvers?.[role];return {key:role,label:AIAE.model.roleLabel(role),value:Array.isArray(value)?value.find(function(id){return id!==ctx.user.id;}) || value[0]:value};});
  }
  function reviewSettings(ctx) {
    var ui=ctx.ui,rows=policyRows(ctx),people=AIAE.workspaceAccess.members(ctx.session,AIAE.workspace(ctx.sys.workspaceId) || {}).map(function(member){return AIAE.person(member.userId);}).filter(function(person){return person && !person.admin && AIAE.workspaceAccess.ownerRoles(AIAE.workspaceAccess.members(ctx.session,AIAE.workspace(ctx.sys.workspaceId)).find(function(member){return member.userId===person.id;})).length;});
    var common=rows[0]?.value,shared=common && rows.every(function(row){return row.value===common;}),mode=reviewModes[ctx.sys.id] || (shared?'same':'individual');
    return h`<section class="p-project-settings-card" aria-labelledby="p-set-people-t"><h2 id="p-set-people-t">Review policy</h2><p>Assign reviewers to the ${rows.length} approval assignments supported by this project. Changing an assignment reopens affected approvals.</p>
      <form id="project-review-form" data-form="p-system-people" class="p-system-form"><fieldset class="p-project-review-modes"><legend>Reviewer assignment</legend><label><input type="radio" name="reviewerMode" value="same" ${raw(mode==='same'?'checked':'')}> Same reviewer for all stages</label><label><input type="radio" name="reviewerMode" value="individual" ${raw(mode==='individual'?'checked':'')}> Individual reviewers</label></fieldset>
      <div data-common-reviewer ${raw(mode==='same'?'':'hidden')}>${ui.select({name:'commonReviewer',label:'Reviewer for all stages',placeholder:'Choose a reviewer',value:shared?common:'',options:people.map(function(person){return {value:person.id,label:person.name};})})}</div>
      <div class="p-project-review-rows">${rows.map(function(row){return h`<div><strong>${row.label}</strong><span>Approval required</span><div data-individual-reviewer ${raw(mode==='individual'?'':'hidden')}>${ui.select({name:row.key,label:row.label+' reviewer',value:row.value,required:true,options:people.map(function(person){return {value:person.id,label:person.name};})})}</div></div>`;})}</div></form>
      <p class="p-project-review-note">Existing stage gates, version checks and execution evidence remain required.</p></section>`;
  }
  function repositorySettings(ctx) {
    var repo=ctx.sys.repo || {},ui=ctx.ui;
    return h`<section class="p-project-settings-card" id="p-set-repository" data-tour="repo-settings"><h2>Code repository</h2><p>Manage the repository and development branch used by AIAE.</p><div class="p-project-repository-summary">${ui.icon('git-branch',{size:24})}<div><strong>${repo.provider==='github'?'GitHub · PAT':'Azure Repos'}</strong><p>${[repo.org,repo.provider==='github'?'':repo.project,repo.name].filter(Boolean).join('/') || 'No repository configured'}</p></div>${ui.tag({label:repo.status==='connected'?'Demo connection saved':'Not connected',tone:repo.status==='connected'?'info':null})}</div>
      ${ui.dl([{label:'Organisation',value:repo.org || 'Not configured'},{label:'Repository',value:repo.name || 'Not configured'},{label:'Main branch',value:repo.defaultBranch || 'Not configured'},{label:'AIAE working branch',value:repo.workBranch || 'Not configured'}])}<p class="p-project-review-note">Repository changes are saved in this browser. No remote connection is verified here.</p>${ui.button({label:'Change repository',variant:'secondary',icon:'edit',action:'p-system-change-repo',disabled:!!AIAE.preview,disabledReason:'Open saved work to change the repository.'})}</section>`;
  }
  function visibleConversations(ctx) {return AIAE.chat.conversations(ctx).filter(function(thread){var stage=AIAE.stage(thread.stage);return thread.messages.some(function(message){return message.role==='user';}) && (!stage || permittedRoute(ctx,stage.page,stage.views[0]?.key));});}
  function projectActivity(ctx) {
    var ui=ctx.ui,kind=['conversations','approvals','other'].includes(ctx.params.activity)?ctx.params.activity:'conversations';
    var allowed=AIAE.projectAudit.rows(ctx),ids=new Set(allowed.map(function(row){return row.id;}));
    var entries=arr(ctx.sys.audit).filter(function(entry){return ids.has(entry.id) && entry.actor?.type==='human';});
    var rows=kind==='conversations' ? visibleConversations(ctx).map(function(thread){return {id:thread.id,title:thread.title,person:'Conversation',section:AIAE.chat.historyLabel(ctx,thread.stage),time:when(thread.updatedAt,ctx.sys),thread:thread};}) : allowed.filter(function(row){var entry=entries.find(function(item){return item.id===row.id;});return entry && (kind==='approvals'?!!entry.gate || /approv|sign.?off|reject|request.*change/i.test(entry.action):!entry.gate && !/approv|sign.?off|reject|request.*change/i.test(entry.action));}).map(function(row){return {id:row.id,title:row.action,person:row.actor,section:row.screen,time:row.time};});
    var state=activityPages[ctx.sys.id+':'+kind] ||= {page:0,size:10};
    var pages=Math.max(1,Math.ceil(rows.length/state.size));state.page=Math.min(state.page,pages-1);var start=state.page*state.size;
    var empty={conversations:['No human conversations yet','Chats will appear after someone sends a message.'],approvals:['No human approval decisions yet','People’s approval decisions and feedback will appear here.'],other:['No other human activity yet','Saved edits, answers and document changes will appear here.']}[kind];
    return h`<section class="p-project-settings-card p-project-activity"><h2>Project activity</h2><p>Review human conversations, approvals, and other saved actions in this project.</p><div class="p-project-activity-nav"><div role="tablist" aria-label="Project activity sections">${[['conversations','Conversations'],['approvals','Approvals'],['other','Other']].map(function(item){return h`<button type="button" role="tab" aria-selected="${kind===item[0]?'true':'false'}" data-action="p-project-activity-section" data-kind="${item[0]}">${item[1]}</button>`;})}</div>${ui.iconButton({label:'Refresh project activity',icon:'refresh',action:'p-project-refresh-activity'})}</div>
      ${rows.length ? h`<div class="p-project-table-scroll" tabindex="0" role="region" aria-label="Project activity"><table class="c-table p-project-table"><thead><tr><th>No.</th><th>${kind==='conversations'?'Conversation':'Action'}</th><th>Person</th><th>Section</th><th>Recorded</th>${kind==='conversations'?h`<th>Actions</th>`:''}</tr></thead><tbody>${rows.slice(start,start+state.size).map(function(row,index){return h`<tr><td>${start+index+1}</td><td>${row.title}</td><td>${row.person}</td><td>${row.section}</td><td>${row.time}</td>${row.thread?h`<td>${ui.iconButton({label:'View '+row.title,icon:'eye',action:'p-project-conversation',data:{id:row.id}})}</td>`:''}</tr>`;})}</tbody></table></div><footer class="p-project-pagination"><span>Showing ${start+1}–${Math.min(start+state.size,rows.length)} of ${rows.length} items</span><div>${ui.iconButton({label:'Previous activity page',icon:'chevron-left',action:'p-project-activity-page',data:{direction:-1},disabled:state.page===0,disabledReason:'This is the first page.'})}<span class="p-project-current-page">${state.page+1}</span>${ui.iconButton({label:'Next activity page',icon:'chevron-right',action:'p-project-activity-page',data:{direction:1},disabled:state.page===pages-1,disabledReason:'This is the last page.'})}</div></footer>` : h`<div class="p-project-empty">${ui.emptyState({icon:'history',title:empty[0],body:empty[1]})}</div>`}</section>`;
  }
  function archiveSettings(ctx) {
    var ui=ctx.ui;
    return h`<section class="p-project-settings-card" aria-labelledby="p-set-delete-title"><h2 id="p-set-delete-title">Archive and deletion</h2><p>Manage whether this project remains in this browser.</p><div class="p-project-archive-row"><div><h3>Archive project</h3><p>Archiving is not available for this local project. Saved work remains available.</p></div>${ui.button({label:'Archive project',variant:'secondary',disabled:true,disabledReason:'Archiving is not supported for this local project.'})}</div><div class="p-project-archive-row"><div><h3>Delete project</h3><p>Permanently remove this project and its saved work from this browser.</p></div>${ui.button({label:'Delete project',variant:'danger',icon:'trash',action:'p-system-delete'})}</div></section>`;
  }
  var tokenDetails = {};
  var tokenSamplePhases = Object.freeze([
    {key:'requirements',label:'Requirements',steps:[{label:'Context review',input:150000,output:20000},{label:'Business requirements',input:204540,output:31100}]},
    {key:'design',label:'Design',steps:[{label:'Field mapping',input:80000,output:8000},{label:'Data flow',input:70000,output:7000},{label:'ER diagram',input:40000,output:3840},{label:'Architecture',input:38310,output:5000}]},
    {key:'validation',label:'Validation',steps:[{label:'Test cases',input:250000,output:15000},{label:'Interactive prototype',input:300000,output:18000},{label:'Synthetic test data',input:131615,output:5395}]},
    {key:'build',label:'Build',steps:[{label:'Implementation plan',input:200000,output:15000},{label:'Code build',input:10458205,output:506857,partial:true}]},
    {key:'handover',label:'Handover',input:null,output:null},
    {key:'conversation',label:'Conversation',input:113860,output:138}
  ].map(function(phase){
    if(phase.steps){phase.steps=Object.freeze(phase.steps.map(function(step){return Object.freeze(step);}));phase.input=phase.steps.reduce(function(sum,step){return sum+step.input;},0);phase.output=phase.steps.reduce(function(sum,step){return sum+step.output;},0);phase.partial=phase.steps.some(function(step){return step.partial;});}
    return Object.freeze(phase);
  }));
  var compactTokens = new Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:2});
  var exactTokens = new Intl.NumberFormat('en-US');
  function tokenSampleTotals() {
    return tokenSamplePhases.reduce(function(total,phase){if(phase.input!=null){total.input+=phase.input;total.output+=phase.output;total.partial=total.partial || !!phase.partial;}return total;},{input:0,output:0,partial:false});
  }
  function tokenCount(value,partial) {
    if(value==null)return h`<span class="p-project-token-missing">Not reported</span>`;
    var exact=exactTokens.format(value)+' tokens'+(partial?', partial count':'');
    return h`<span class="p-project-token-count" title="${exact}"><span aria-hidden="true">${compactTokens.format(value)}${partial?h`<sup>*</sup>`:''}</span><span class="sr-only">${exact}</span></span>`;
  }
  function tokenUsage(ctx) {
    var totals=tokenSampleTotals(),projectTotal=totals.input+totals.output,opened=tokenDetails[ctx.sys.id] || {};
    var metrics=[{key:'total',label:'Project total',value:projectTotal,partial:totals.partial},{key:'input',label:'Input',value:totals.input,partial:totals.partial},{key:'cached',label:'Cached input',value:null},{key:'output',label:'Output',value:totals.output,partial:totals.partial}];
    return h`<section class="p-project-settings-card p-project-token-sample" data-token-sample="true"><div class="p-project-token-title"><h2>Token usage</h2>${ctx.ui.tag({label:'Sample data',tone:'info'})}</div><p>Illustrative token counts for this demo, not measured project usage.</p>
      <dl class="p-project-token-summary" aria-label="Sample project token totals">${metrics.map(function(metric){return h`<div data-token-metric="${metric.key}" data-value="${metric.value==null?'':metric.value}"><dt>${metric.label}</dt><dd>${tokenCount(metric.value,metric.partial)}</dd></div>`;})}</dl>
      <h3 class="p-project-token-subtitle">Usage by stage</h3><div class="p-project-token-table-wrap" role="region" aria-label="Sample token usage table" tabindex="0"><table class="p-project-token-table" aria-label="Sample project and stage token usage"><thead><tr><th scope="col">Stage</th><th scope="col">Input</th><th scope="col">Output</th><th scope="col">Total</th><th scope="col"><span class="sr-only">Stage details</span></th></tr></thead>
      ${tokenSamplePhases.map(function(phase){
        var total=phase.input==null?null:phase.input+phase.output,open=!!opened[phase.key],share=total==null?null:total/projectTotal;
        var detailId='project-token-details-'+phase.key,buttonId='project-token-toggle-'+phase.key;
        return h`<tbody class="p-project-token-phase"><tr data-token-stage="${phase.key}" data-input-tokens="${phase.input==null?'':phase.input}" data-output-tokens="${phase.output==null?'':phase.output}" data-total-tokens="${total==null?'':total}" data-partial="${phase.partial?'true':'false'}"><th scope="row">${phase.label}</th>${total==null?h`<td colspan="3" class="p-project-token-no-usage">No recorded usage</td>`:h`<td>${tokenCount(phase.input,phase.partial)}</td><td>${tokenCount(phase.output,phase.partial)}</td><td class="p-project-token-total">${tokenCount(total,phase.partial)}<div class="p-project-token-share" data-stage-share="${share}" role="img" aria-label="${phase.label}: ${(share*100).toFixed(2)}% of sample tokens"><span style="--token-share:${(share*100).toFixed(5)}%"></span></div></td>`}<td>${phase.steps?h`<button type="button" id="${buttonId}" class="c-btn c-btn--secondary c-btn--sm" data-action="p-project-token-details" data-phase="${phase.key}" aria-expanded="${open?'true':'false'}" aria-controls="${detailId}">${open?'Hide details':'View details'}<span class="sr-only"> for ${phase.label}</span></button>`:''}</td></tr></tbody>
        ${phase.steps?h`<tbody id="${detailId}" class="p-project-token-details" ${raw(open?'':'hidden')}>${phase.steps.map(function(step){return h`<tr data-token-step="${phase.key}" data-input-tokens="${step.input}" data-output-tokens="${step.output}" data-total-tokens="${step.input+step.output}" data-partial="${step.partial?'true':'false'}"><th scope="row">${step.label}</th><td>${tokenCount(step.input,step.partial)}</td><td>${tokenCount(step.output,step.partial)}</td><td class="p-project-token-total">${tokenCount(step.input+step.output,step.partial)}</td><td></td></tr>`;})}</tbody>`:''}`;
      })}</table></div><p class="p-project-token-footnote">Bars show each stage’s share of sample tokens. * Partial count.</p></section>`;
  }

  function settings(ctx) {
    var ui=ctx.ui,sys=ctx.sys,section=settingsSection(ctx),sections=visibleSettings(ctx),owner=AIAE.person(sys.createdBy || sys.requesterId || sys.approvers?.businessOwner);
    var panel=section==='general'?generalSettings(ctx):section==='reviews'?reviewSettings(ctx):section==='repository'?repositorySettings(ctx):section==='activity'?projectActivity(ctx):section==='archive'?archiveSettings(ctx):tokenUsage(ctx);
    var changed=section==='general' && generalChanged(ctx);
    return h`<div class="p-system-settings-modern" data-section="${section}" data-context-help="off"><nav class="p-project-settings-nav" aria-label="Settings sections"><div class="p-project-settings-tabs">${sections.map(function(item){return h`<a href="${settingsHref(ctx,item.key)}" data-action="p-project-settings-section" data-section="${item.key}" ${raw(section===item.key?'aria-current="page"':'')}>${item.label}</a>`;})}</div><label class="sr-only" for="p-project-settings-section">Settings section</label><select id="p-project-settings-section" class="p-project-settings-select">${sections.map(function(item){return h`<option value="${item.key}" ${raw(section===item.key?'selected':'')}>${item.label}</option>`;})}</select></nav>
      <div class="p-project-settings-body ${section==='activity'?'p-project-settings-body--activity':''}">${ctx.sim==='loading'?ui.skeleton({kind:'card',count:2}):ctx.sim==='error'?ui.errorState({title:'Settings could not be loaded',body:'Try loading this project again.',retryAction:'p-system-retry'}):h`${panel}${section!=='activity'?h`<aside class="p-project-summary" aria-label="Project summary"><h2>Project summary</h2><dl><div><dt>Project</dt><dd>${sys.name}</dd></div>${owner?h`<div><dt>Owner</dt><dd>${owner.name}</dd></div>`:''}</dl></aside>`:''}`}</div>
      ${section==='general'?h`<footer class="p-project-settings-footer"><p data-project-save-state role="status">${changed?'You have unsaved changes.':'All changes saved.'}</p><button type="submit" form="project-details-form" class="c-btn c-btn--primary" data-project-general-save ${raw(!changed || AIAE.preview?'disabled':'')}>Save changes</button></footer>`:section==='reviews'?h`<footer class="p-project-settings-footer"><p>Reviewer changes reopen affected approvals.</p><div>${ui.button({label:'Discard changes',variant:'secondary',action:'p-project-review-discard'})}${ui.button({label:'Save review policy',variant:'primary',action:'p-project-review-confirm',disabled:!!AIAE.preview,disabledReason:'Open saved work to change reviewers.'})}</div></footer>`:''}</div>`;
  }
  function mountProject(ctx,root) {
    root.querySelector('#p-project-saved-size')?.addEventListener('change',function(event){var state=overviewPages[ctx.sys.id];state.size=Number(event.target.value);state.page=0;AIAE.rerender();});
    root.querySelector('#p-project-settings-section')?.addEventListener('change',function(event){ctx.nav.setView('settings',{section:event.target.value});});
    var form=root.querySelector('[data-form=p-system-general]');
    form?.addEventListener('input',function(){var draft=generalDraft(AIAE.ctx());draft.name=form.elements.name.value;draft.description=form.elements.description.value;var changed=generalChanged(AIAE.ctx());root.querySelector('[data-project-save-state]').textContent=changed?'You have unsaved changes.':'All changes saved.';root.querySelector('[data-project-general-save]').disabled=!changed || !draft.name.trim() || !!AIAE.preview;});
    var review=root.querySelector('[data-form=p-system-people]');
    review?.addEventListener('change',function(event){
      var mode=review.querySelector('[name=reviewerMode]:checked').value;reviewModes[ctx.sys.id]=mode;
      review.querySelector('[data-common-reviewer]').hidden=mode!=='same';review.querySelectorAll('[data-individual-reviewer]').forEach(function(field){field.hidden=mode!=='individual';});
      if(mode==='same' && review.elements.commonReviewer.value)policyRows(ctx).forEach(function(row){review.elements[row.key].value=review.elements.commonReviewer.value;});
    });
  }

  var auditColumns = AIAE.projectAudit.columns;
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
      overview: { label: 'Overview', header: false, localNavigation:false, render: overview, mount:mountProject },
      settings: {label:'Settings',header:false,localNavigation:false,title:function(){return 'Project settings';},render:settings,mount:mountProject},
      logs: AIAE.logReview.view,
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
      ...AIAE.logReview.actions,
      'p-system-audit-export': exportAudit,
      'p-system-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-project-token-details':function(ctx,el){
        var phase=tokenSamplePhases.find(function(item){return item.key===el.dataset.phase && item.steps;});if(!phase)return;
        var body=document.querySelector('.p-project-settings-body'),table=document.querySelector('.p-project-token-table-wrap'),top=body?.scrollTop || 0,left=table?.scrollLeft || 0;
        var opened=tokenDetails[ctx.sys.id] ||= {};opened[phase.key]=!opened[phase.key];AIAE.rerender();
        requestAnimationFrame(function(){var currentBody=document.querySelector('.p-project-settings-body'),currentTable=document.querySelector('.p-project-token-table-wrap');if(currentBody)currentBody.scrollTop=top;if(currentTable)currentTable.scrollLeft=left;document.getElementById('project-token-toggle-'+phase.key)?.focus({preventScroll:true});});
      },
      'p-project-settings-section':function(ctx,el,event){if(event&&(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey))return;ctx.nav.setView('settings',{section:el.dataset.section});return false;},
      'p-project-saved-page':function(ctx,el){(overviewPages[ctx.sys.id] ||= {page:0,size:10}).page+=Number(el.dataset.direction);AIAE.rerender();},
      'p-project-activity-section':function(ctx,el){ctx.nav.setView('settings',{section:'activity',activity:el.dataset.kind});},
      'p-project-refresh-activity':function(){AIAE.rerender();},
      'p-project-activity-page':function(ctx,el){var key=ctx.sys.id+':'+(ctx.params.activity || 'conversations');(activityPages[key] ||= {page:0,size:10}).page+=Number(el.dataset.direction);AIAE.rerender();},
      'p-project-conversation':function(ctx,el){var thread=visibleConversations(ctx).find(function(item){return item.id===el.dataset.id;});if(thread)ctx.ui.modal.open({title:thread.title,description:AIAE.chat.historyLabel(ctx,thread.stage),body:AIAE.chat.historyBody(ctx,thread.messages),secondary:'Close'});},
      'p-project-review-discard':function(ctx){delete reviewModes[ctx.sys.id];AIAE.rerender();},
      'p-project-review-confirm':async function(ctx){if(AIAE.preview || !projectAdmin(ctx))return;var form=document.querySelector('[data-form=p-system-people]');if(!form || !form.reportValidity())return;var ok=await ctx.ui.confirm({title:'Confirm reviewer changes',body:'Save these reviewer assignments? Affected approvals will need review again.',confirmLabel:'Confirm changes'});if(ok)form.requestSubmit();},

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
      ...AIAE.logReview.forms,
      'p-system-general': function (ctx, form, data) {
        var name = String(data.name || '').trim();
        if (!name) { ctx.ui.toast({ tone: 'error', text: 'Give the system a name before saving.' }); return; }
        var id = ctx.sys.id;
        if (AIAE.preview) return;
        delete generalDrafts[id];
        ctx.store.commit('Edit system details', function (st) {
          var s = st.systems[id];
          s.name = name;
          if (Object.hasOwn(data,'shortName')) s.shortName = String(data.shortName || '').trim() || name;
          s.description = String(data.description || '').trim();
          if (Object.hasOwn(data,'goal')) s.goal = String(data.goal || '').trim();
          s.updatedAt = Date.now();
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
