/* AIAE Lead Nurturing — pages/plan.js. Owner: package B5.
 * plan.html: generate (S24 Create the build plan) · plan (S25 Build plan) · tests (S26 Approve the plan and tests).
 * Content: AIAE.content(sys,'plan') (data/plan.js). State: sys.plan + jobs plan.planning / plan.testdesign. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var JOBS = ['plan.planning', 'plan.testdesign'];
  var TYPE_LABEL = { happy: 'Happy path', compliance: 'Compliance', negative: 'Negative', edge: 'Edge case' };
  var TABS = [
    { key: 'capabilities', label: 'What the system will do', tour: 'capabilities' },
    { key: 'deliverables', label: 'What you’ll receive', tour: 'deliverables' },
    { key: 'timeline', label: 'Timeline', tour: 'timeline' },
    { key: 'tasks', label: 'Tasks', tour: null }
  ];

  function ui() { return AIAE.ui; }
  function C(ctx) { return ctx.content('plan'); }
  function P(ctx) { return (ctx.sys && ctx.sys.plan) || {}; }
  function job(ctx, k) { return ctx.jobs.get(ctx.sys, k); }
  function anyRunning(ctx) { return JOBS.some(function (k) { return job(ctx, k).status === 'running'; }); }
  function created(ctx) { return !!(P(ctx).planCreated && P(ctx).testsCreated); }
  function gate(ctx) { return ctx.sys.gates.plan; }
  function person(id) { return AIAE.person(id) || { id: id, name: id || 'Someone' }; }
  function mk(ctx) { return ctx.sys.market; }
  function scenariosFor(c, req) { return (c.scenarios || []).filter(function (s) { return s.req === req; }); }
  function totalDays(c) { return (c.phases || []).reduce(function (a, p) { return a + (p.days || 0); }, 0); }
  function covered(c) { return (c.requirements || []).filter(function (r) { return scenariosFor(c, r.id).length > 0; }).length; }
  function needsList(ctx) {
    var st = P(ctx).needs || {};
    return (C(ctx).needs || []).map(function (n) { return Object.assign({}, n, st[n.id] || { status: 'open' }); });
  }
  function needsOpen(ctx) { return needsList(ctx).filter(function (n) { return n.status !== 'resolved'; }).length; }
  function href(ctx, view, extra) { return ctx.nav.href('plan', Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (s) { fn(s.systems[ctx.sys.id]); }); }
  function simState(ctx, kind) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-plan-stack">${R.skeleton({ kind: 'tiles', count: 4 })}${R.skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'documents', boxed: true, title: kind === 'tests' ? 'No test scenarios yet' : 'No build plan yet', body: 'AIAE creates the plan and the test scenarios from your approved requirements and design.', actions: [{ label: 'Create plan and tests', variant: 'primary', href: href(ctx, 'generate') }] });
    if (ctx.sim === 'error') return R.errorState({ title: 'The plan didn’t load', body: 'The plan could not be read just now, so nothing is shown. Your work is saved. Try again.', retryAction: 'plan-retry' });
    return null;
  }

  /* ================================================================ generate (S24) */
  function inputItems(ctx) {
    var c = C(ctx);
    return (c.inputs || []).map(function (inp) {
      var g = ctx.sys.gates[inp.gate];
      var ok = g && g.status === 'approved';
      return Object.assign({}, inp, { ok: ok, by: ok ? g.approvedBy : null, at: ok ? g.approvedAt : null, href: ctx.nav.href(inp.page, { sys: ctx.sys.id, view: inp.view }) });
    });
  }
  function inputsCard(ctx) {
    var items = inputItems(ctx);
    var R = ui();
    var ready = items.every(function (i) { return i.ok; });
    return h`<section class="p-plan-inputs" data-tour="plan-inputs" aria-labelledby="p-plan-inputs-h">
      <div class="p-plan-sechead"><h2 id="p-plan-inputs-h">Approved inputs AIAE will use</h2><span class="p-plan-muted">${items.filter(function (i) { return i.ok; }).length} of ${items.length} approved</span></div>
      <ul class="p-plan-inputs__list">${items.map(function (i) {
        return h`<li class="p-plan-input" data-ok="${i.ok ? 'true' : 'false'}">
          <span class="p-plan-input__icon" aria-hidden="true">${R.icon(i.ok ? 'check-circle' : 'alert-triangle', { size: 20 })}</span>
          <span class="p-plan-input__text"><span class="p-plan-input__label">${i.label}</span><span class="p-plan-input__detail">${i.detail}</span>
            <span class="p-plan-input__meta">${i.ok ? h`Approved by ${person(i.by).name} · ${U.fmtDate(i.at, mk(ctx))}` : 'Not approved yet'}</span></span>
          ${i.ok ? h`<a class="c-link-btn c-link-btn--muted" href="${i.href}">Open</a>` : h`<a class="c-link-btn" href="${i.href}">Review</a>`}
        </li>`;
      })}</ul>
      ${ready ? '' : R.banner({ tone: 'warning', title: 'Planning starts only from approved inputs', body: 'Approve the inputs marked in amber first. AIAE never plans from drafts.' })}
    </section>`;
  }
  function agentCards(ctx) {
    var R = ui();
    var c = C(ctx);
    var nReq = (c.requirements || []).length, nSc = (c.scenarios || []).length;
    var cards = [
      { key: 'plan.planning', agent: 'planning', title: 'Planning agent', desc: 'Turns the approved design into phases, tasks and owners', result: (c.phases || []).length + ' phases · ' + (c.tasks || []).length + ' tasks' },
      { key: 'plan.testdesign', agent: 'test-design', title: 'Test design agent', desc: 'Writes the scenarios that prove each requirement', result: nSc + ' scenarios · ' + covered(c) + ' of ' + nReq + ' requirements covered' }
    ];
    return h`<div class="p-plan-agents" data-tour="agent-cards">${cards.map(function (x) {
      var j = job(ctx, x.key);
      var log = (j.steps || []).filter(function (s) { return s.status === 'done' || s.status === 'running'; });
      return h`<div class="p-plan-agent">${R.agentCard({ job: j, jobKey: x.key, agent: x.agent, title: x.title, description: x.desc, cancelAction: 'plan-cancel', retryAction: 'plan-retry-job', result: x.result })}
        ${log.length && j.status !== 'idle' ? h`<ol class="p-plan-log" aria-label="${x.title} activity">${log.map(function (s) {
          return h`<li data-status="${s.status}">${s.status === 'done' ? R.icon('check', { size: 14 }) : R.spinner({ ai: true })}<span>${s.label}</span></li>`;
        })}</ol>` : ''}</div>`;
    })}</div>`;
  }
  function renderGenerate(ctx) {
    var s = simState(ctx, 'plan'); if (s) return s;
    var R = ui();
    var c = C(ctx);
    var items = inputItems(ctx);
    var ready = items.every(function (i) { return i.ok; });
    var running = anyRunning(ctx);
    var started = JOBS.some(function (k) { return job(ctx, k).status !== 'idle'; });
    var failed = JOBS.some(function (k) { return job(ctx, k).status === 'failed'; });
    var done = created(ctx);
    var nReq = (c.requirements || []).length;
    var body;
    if (done) {
      body = h`${R.banner({ tone: 'success', title: 'Your build plan and tests are ready', body: (c.phases || []).length + ' phases · ' + (c.tasks || []).length + ' tasks · ' + (c.scenarios || []).length + ' scenarios · ' + covered(c) + ' of ' + nReq + ' requirements covered', actions: [{ label: 'Review build plan', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'plan') }] })}
        ${agentCards(ctx)}
        <div class="p-plan-foot">${R.button({ label: 'Ask AIAE to redo', variant: 'tertiary', icon: 'refresh', action: 'plan-redo' })}</div>`;
    } else if (started && !(JOBS.every(function (k) { return job(ctx, k).status === 'cancelled'; }))) {
      body = h`${running ? R.banner({ tone: 'ai', title: 'Two agents are working side by side', body: 'You can leave this page. The plan keeps going and you’ll find it here.' }) : ''}
        ${failed ? R.banner({ tone: 'danger', title: 'One agent stopped', body: 'Nothing from the stopped run was applied. Try that agent again.' }) : ''}
        ${agentCards(ctx)}`;
    } else {
      body = h`<section class="p-plan-get" aria-labelledby="p-plan-get-h">
          <h2 id="p-plan-get-h" class="p-plan-h2">What you’ll get</h2>
          <div class="p-plan-tiles">
            <div class="p-plan-tile"><span class="p-plan-tile__icon">${R.icon('plan', { size: 20 })}</span><h3>Build plan</h3><p>What the system will do, what you’ll receive, the phases, tasks and owners for your ${ctx.market ? ctx.market.name : ''} lead nurturing system.</p></div>
            <div class="p-plan-tile"><span class="p-plan-tile__icon">${R.icon('flask', { size: 20 })}</span><h3>Test scenarios</h3><p>How each requirement will be proven, written as a situation and an expected result, including ${mk(ctx) === 'JP' ? 'opt-in, quiet hours and the J-01 to J-04 cases' : 'consent per channel, do-not-contact and the contact window'}.</p></div>
          </div>
        </section>
        <div class="p-plan-cta">
          <p class="p-plan-muted">${R.icon('clock', { size: 16 })}<span>Takes about 2 minutes. You’ll review before anything is built.</span></p>
          ${R.button({ label: 'Create plan and tests', variant: 'primary', size: 'lg', icon: 'sparkles', action: 'plan-start', disabled: !ready, disabledReason: 'Approve every input above first: ' + items.filter(function (i) { return !i.ok; }).map(function (i) { return i.label; }).join(', ') + '.' })}
        </div>`;
    }
    return h`<div class="p-plan-generate">${inputsCard(ctx)}${body}</div>`;
  }

  /* ================================================================ plan (S25) */
  function kpis(ctx) {
    var R = ui(), c = C(ctx);
    var nReq = (c.requirements || []).length;
    return h`<div class="p-plan-kpis">
      ${R.kpiTile({ label: 'Phases', value: (c.phases || []).length, hint: 'Sandbox to user testing' })}
      ${R.kpiTile({ label: 'Tasks', value: (c.tasks || []).length, hint: (c.tasks || []).filter(function (t) { return t.owner.type === 'human'; }).length + ' need a person' })}
      ${R.kpiTile({ label: 'Requirements covered', value: covered(c) + '/' + nReq, hint: U.pct(covered(c), nReq) + '% traced' })}
      ${R.kpiTile({ label: 'Test scenarios', value: (c.scenarios || []).length, href: href(ctx, 'tests'), hint: 'Given / When / Then' })}
      ${R.kpiTile({ label: 'Estimate', value: totalDays(c), unit: ' working days', hint: 'AI agents do most of the work' })}
    </div>`;
  }
  function tags(ctx) {
    var R = ui(), sys = ctx.sys;
    var ch = (sys.channels || []).map(function (x) { return R.tag({ kind: 'channel', label: x.label, tier: x.tier }); });
    return h`<div class="p-plan-tags">${R.marketTag(sys.market)}${ch}${(sys.products || []).slice(0, 2).map(function (p) { return R.tag({ kind: 'product', label: p }); })}${R.flowStrip(sys.flow || [], { interactive: true })}</div>`;
  }
  function flowLabel(ctx, id) {
    if (id === 'audit') return 'Decision log';
    var f = (ctx.sys.flow || []).filter(function (x) { return x.id === id; })[0];
    return f ? f.label : id;
  }
  function flowIndex(ctx, id) { var i = (ctx.sys.flow || []).map(function (x) { return x.id; }).indexOf(id); return i === -1 ? 6 : i + 1; }
  function capabilities(ctx) {
    var R = ui(), c = C(ctx);
    return h`<section class="p-plan-caps" data-tour="capabilities" aria-label="What the system will do">
      <p class="p-plan-lead">In lead-journey order. Each capability says which approved requirement it delivers and which tests prove it.</p>
      <ol class="p-plan-caplist">${(c.capabilities || []).map(function (cap, i) {
        return h`<li class="p-plan-cap">
          <div class="p-plan-cap__head"><span class="p-plan-cap__num" data-n="${Math.min(flowIndex(ctx, cap.flow), 6)}">${i + 1}</span><span class="p-plan-cap__icon">${R.icon(cap.icon || 'box', { size: 18 })}</span>
            <div><h3 class="p-plan-cap__title">${cap.title}</h3><span class="p-plan-cap__flow">${flowLabel(ctx, cap.flow)}</span></div></div>
          <p class="p-plan-cap__body">${cap.body}</p>
          <div class="p-plan-cap__foot"><span class="p-plan-chips">${cap.reqs.map(function (r) { return R.reqChip(r); })}</span>
            <span class="p-plan-cap__meta">${R.icon('calendar', { size: 14 })}Built in phase ${cap.phase}</span>
            <a class="p-plan-cap__meta c-link-btn" href="${href(ctx, 'tests', { req: cap.reqs[0] })}">${R.icon('flask', { size: 14 })}Proven by ${U.plural(cap.scenarios.length, 'scenario')}</a></div>
        </li>`;
      })}</ol>
    </section>`;
  }
  function deliverables(ctx) {
    var R = ui(), c = C(ctx);
    return h`<section class="p-plan-dels" data-tour="deliverables" aria-label="What you'll receive">
      <p class="p-plan-lead">What you’ll have in your hands at the end. Nothing is released to real customers as part of this plan.</p>
      <div class="p-plan-delgrid">${(c.deliverables || []).map(function (d) {
        return h`<article class="p-plan-del"><span class="p-plan-tile__icon">${R.icon(d.icon, { size: 20 })}</span><div><h3>${d.title}</h3><p>${d.body}</p><span class="p-plan-del__when">${R.icon('calendar', { size: 14 })}${d.when}</span></div></article>`;
      })}</div>
    </section>`;
  }
  function timeline(ctx) {
    var R = ui(), c = C(ctx);
    var tot = totalDays(c) || 1;
    var start = 0;
    return h`<section class="p-plan-tl" data-tour="timeline" aria-label="Timeline">
      <p class="p-plan-lead">${totalDays(c)} working days in ${(c.phases || []).length} phases. A person approves at each marked point before the next phase starts.</p>
      <div class="p-plan-tl__bar" role="img" aria-label="Phase durations">${(c.phases || []).map(function (p) {
        var w = Math.max(8, p.days / tot * 100);
        return h`<span class="p-plan-tl__seg" data-n="${p.n}" style="--w:${w}%" title="Phase ${p.n}: ${p.label}, ${p.days} days"><span>${p.n}</span></span>`;
      })}</div>
      <ol class="p-plan-tl__list">${(c.phases || []).map(function (p) {
        var from = start; start += p.days;
        var tasks = (c.tasks || []).filter(function (t) { return t.phase === p.n; });
        return h`<li class="p-plan-phase">
          <div class="p-plan-phase__num" data-n="${p.n}">${p.n}</div>
          <div class="p-plan-phase__body">
            <div class="p-plan-phase__top"><h3>${p.label}</h3><span class="p-plan-muted">${dayRange(from, start)} · ${p.days} ${p.days === 1 ? 'day' : 'days'}</span></div>
            <p>${p.summary}</p>
            <div class="p-plan-phase__meta">${p.owner === 'agent' ? h`<span class="p-plan-owner">${R.avatar('ai', { size: 24 })}<span>AI agents · ${U.plural(tasks.length, 'task')}</span></span>` : h`<span class="p-plan-owner">${R.avatar(person(ctx.sys.approvers.uatTech), { size: 24, decorative: true })}<span>People · ${U.plural(tasks.length, 'task')}</span></span>`}
              ${p.gate ? h`<span class="p-plan-gate">${R.icon('user-check', { size: 14 })}${p.gate}</span>` : ''}</div>
          </div></li>`;
      })}</ol>
    </section>`;
  }
  function dayRange(from, to) {
    var a = Math.floor(from) + 1, b = Math.ceil(to);
    return a >= b ? 'Day ' + b : 'Days ' + a + '–' + b;
  }
  function ownerChip(ctx, o) {
    var R = ui();
    if (o.type === 'agent') { var a = AIAE.registry.agents[o.id]; return h`<span class="p-plan-owner">${R.avatar('ai', { size: 24 })}<span>${a ? a.label : 'AI agent'}</span></span>`; }
    var id = ctx.sys.approvers[o.id]; id = Array.isArray(id) ? id[0] : id;
    return h`<span class="p-plan-owner">${R.avatar(person(id), { size: 24, decorative: true })}<span>${person(id).name}</span></span>`;
  }
  function tasks(ctx) {
    var R = ui(), c = C(ctx);
    return h`<section class="p-plan-tasks" aria-label="Tasks">
      <p class="p-plan-lead">${(c.tasks || []).length} tasks grouped by phase. Select a task to see what it does and what it depends on.</p>
      ${(c.phases || []).map(function (p) {
        var list = (c.tasks || []).filter(function (t) { return t.phase === p.n; });
        return h`<details class="p-plan-tgroup" open><summary><span class="p-plan-phase__num" data-n="${p.n}">${p.n}</span><span class="p-plan-tgroup__title">${p.label}</span><span class="p-plan-muted">${U.plural(list.length, 'task')} · ${p.days} ${p.days === 1 ? 'day' : 'days'}</span>${R.icon('chevron-down', { size: 16 })}</summary>
          <ul class="p-plan-tlist">${list.map(function (t) {
            return h`<li><button type="button" class="p-plan-task" data-action="plan-task" data-task="${t.id}">
              <span class="p-plan-task__id">${t.id}</span><span class="p-plan-task__title">${t.title}</span>
              ${ownerChip(ctx, t.owner)}<span class="p-plan-chips">${t.reqs.slice(0, 2).map(function (r) { return R.reqChip(r); })}${t.reqs.length > 2 ? h`<span class="p-plan-more">+${t.reqs.length - 2}</span>` : ''}</span>
              <span class="p-plan-task__est">${t.estimate}</span>${R.icon('chevron-right', { size: 16 })}</button></li>`;
          })}</ul></details>`;
      })}
    </section>`;
  }
  function needsRail(ctx) {
    var R = ui();
    var list = needsList(ctx);
    var open = needsOpen(ctx);
    return h`<aside class="p-plan-rail" data-tour="needs-from-you" aria-labelledby="p-plan-needs-h">
      <div class="p-plan-rail__head"><h2 id="p-plan-needs-h">Needs from you</h2>${open ? R.countBadge(open, { tone: 'warning', label: open + ' open' }) : R.statusChip('done', { label: 'All resolved' })}</div>
      <p class="p-plan-muted">The plan is waiting for these. Approval needs all of them resolved.</p>
      <ul class="p-plan-needs">${list.map(function (n) {
        var who = person(n.assignee || n.owner);
        var done = n.status === 'resolved';
        return h`<li class="p-plan-need" data-status="${n.status}">
          <span class="p-plan-need__icon">${R.icon(done ? 'check-circle' : 'circle', { size: 18 })}</span>
          <div class="p-plan-need__text"><span class="p-plan-need__title">${n.text}</span><span class="p-plan-need__detail">${n.detail}</span>
            <span class="p-plan-need__meta">${R.reqChip(n.req)}<span>${done ? 'Resolved' : (n.status === 'assigned' ? 'Assigned to ' : 'Owner: ') + who.name}</span></span>
            <span class="p-plan-need__actions">${done ? R.button({ label: 'Reopen', variant: 'tertiary', size: 'sm', action: 'plan-need-reopen', data: { need: n.id } }) : h`${R.button({ label: 'Assign', variant: 'secondary', size: 'sm', icon: 'user', action: 'plan-need-assign', data: { need: n.id } })}${R.button({ label: 'Mark resolved', variant: 'tertiary', size: 'sm', icon: 'check', action: 'plan-need-resolve', data: { need: n.id } })}`}</span></div>
        </li>`;
      })}</ul>
    </aside>`;
  }
  function renderPlan(ctx) {
    var s = simState(ctx, 'plan'); if (s) return s;
    var R = ui();
    var tab = TABS.map(function (t) { return t.key; }).indexOf(ctx.params.tab) !== -1 ? ctx.params.tab : 'capabilities';
    var items = TABS.map(function (t) { return { key: t.key, label: t.label, data: t.tour && t.key !== tab ? { tour: t.tour } : null }; });
    var body = tab === 'deliverables' ? deliverables(ctx) : tab === 'timeline' ? timeline(ctx) : tab === 'tasks' ? tasks(ctx) : capabilities(ctx);
    var approved = gate(ctx).status === 'approved';
    return h`<div class="p-plan-page">
      ${P(ctx).changedSince ? R.banner({ tone: 'ai', title: 'Changed since you last looked', body: 'AIAE revised the plan after your change request. Affected tasks and scenarios are updated.', dismissAction: 'plan-seen-changes' }) : ''}
      ${kpis(ctx)}${tags(ctx)}
      <div class="p-plan-cols">
        <div class="p-plan-main">
          <div class="p-plan-segrow">${R.segmented({ name: 'plan-tab', label: 'Plan views', active: tab, action: 'plan-tab', items: items })}</div>
          ${body}
        </div>
        ${needsRail(ctx)}
      </div>
      <div class="p-plan-next">
        <p class="p-plan-muted">${approved ? 'The plan and tests are approved.' : 'Next: check the test scenarios, then approve the plan and tests together.'}</p>
        ${R.button({ label: approved ? 'Open tests and approval' : 'Review test scenarios', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'tests') })}
      </div>
    </div>`;
  }

  /* ================================================================ tests (S26) */
  function coverage(ctx) {
    var R = ui(), c = C(ctx);
    var reqs = c.requirements || [];
    var max = Math.max.apply(null, reqs.map(function (r) { return scenariosFor(c, r.id).length; }).concat([1]));
    var pct = U.pct(covered(c), reqs.length);
    return h`<section class="p-plan-cov" aria-labelledby="p-plan-cov-h">
      <div class="p-plan-sechead"><h2 id="p-plan-cov-h">Requirement coverage</h2><span class="p-plan-covpct">${R.progressRing(pct, { size: 40, label: 'Requirements covered' })}<span><strong>${pct}%</strong> covered</span></span></div>
      <table class="p-plan-covtable"><caption class="sr-only">Scenarios per requirement</caption><thead><tr><th scope="col">Requirement</th><th scope="col">Scenarios</th><th scope="col" class="p-plan-covtype">By type</th></tr></thead><tbody>
      ${reqs.map(function (r) {
        var list = scenariosFor(c, r.id);
        var by = {};
        list.forEach(function (x) { by[x.type] = (by[x.type] || 0) + 1; });
        return h`<tr><th scope="row"><a class="p-plan-covreq" href="${href(ctx, 'tests', { req: r.id })}">${R.reqChip(r.id)}<span>${r.title}</span></a></th>
          <td><span class="p-plan-covbar" style="--pct:${Math.round(list.length / max * 100)}%"><span></span></span><span class="p-plan-covn">${list.length || h`<span class="p-plan-gap">No scenario</span>`}</span></td>
          <td class="p-plan-covtype">${Object.keys(by).map(function (k) { return h`<span class="p-plan-type" data-type="${k}">${by[k]} ${TYPE_LABEL[k]}</span>`; })}</td></tr>`;
      })}</tbody></table>
    </section>`;
  }
  function filters(ctx) {
    var R = ui(), c = C(ctx);
    var type = ctx.params.type || '', req = ctx.params.req || '';
    var types = ['happy', 'compliance', 'negative', 'edge'].filter(function (t) { return (c.scenarios || []).some(function (s) { return s.type === t; }); });
    function chip(label, active, data, count) {
      return h`<button type="button" class="p-plan-fchip" aria-pressed="${active ? 'true' : 'false'}" data-action="plan-filter"${U.raw(Object.keys(data).map(function (k) { return ' data-' + k + '="' + U.esc(data[k]) + '"'; }).join(''))}>${label}${count !== undefined ? h`<span>${count}</span>` : ''}</button>`;
    }
    return h`<div class="p-plan-filters" role="group" aria-label="Filter scenarios">
      <div class="p-plan-frow"><span class="p-plan-flabel">Type</span>${chip('All', !type, { type: '', req: req }, (c.scenarios || []).length)}${types.map(function (t) { return chip(TYPE_LABEL[t], type === t, { type: t, req: req }, (c.scenarios || []).filter(function (s) { return s.type === t; }).length); })}</div>
      <div class="p-plan-frow"><span class="p-plan-flabel">Requirement</span>${chip('All', !req, { type: type, req: '' })}${(c.requirements || []).map(function (r) { return chip(r.id, req === r.id, { type: type, req: r.id }); })}</div>
    </div>`;
  }
  function scenarioCards(ctx) {
    var R = ui(), c = C(ctx);
    var type = ctx.params.type || '', req = ctx.params.req || '';
    var list = (c.scenarios || []).filter(function (s) { return (!type || s.type === type) && (!req || s.req === req); });
    var comments = P(ctx).comments || {};
    if (!list.length) return R.emptyState({ icon: 'filter', title: 'No scenarios match these filters', body: 'Clear a filter to see more.', compact: true, boxed: true, actions: [{ label: 'Clear filters', variant: 'secondary', action: 'plan-filter', data: { type: '', req: '' } }] });
    return h`<ol class="p-plan-scs" data-tour="scenarios" aria-label="Test scenarios">${list.map(function (s) {
      var n = (comments[s.id] || []).length;
      return h`<li class="p-plan-sc" data-type="${s.type}">
        <div class="p-plan-sc__head"><span class="p-plan-sc__id">${s.id}</span><h3>${s.title}</h3>
          <span class="p-plan-sc__tags"><span class="p-plan-type" data-type="${s.type}">${TYPE_LABEL[s.type]}</span>${R.reqChip(s.req)}</span>
          <button type="button" class="p-plan-sc__comment" data-action="plan-sc-comment" data-sc="${s.id}" aria-label="Comment on ${s.id}${n ? ' (' + n + ')' : ''}" title="Comment on this scenario">${R.icon('comment', { size: 16 })}${n ? h`<span>${n}</span>` : ''}</button></div>
        <dl class="p-plan-gwt"><div><dt>Given</dt><dd>${s.given}</dd></div><div><dt>When</dt><dd>${s.when}</dd></div><div><dt>Then</dt><dd>${s.then}</dd></div></dl>
        ${s.data ? h`<p class="p-plan-sc__data">${R.icon('database', { size: 14 })}<span>Sample data: ${s.data}</span></p>` : ''}
      </li>`;
    })}</ol>`;
  }
  function readiness(ctx) {
    var c = C(ctx);
    var nReq = (c.requirements || []).length;
    return [
      { label: 'Build plan created', ok: !!P(ctx).planCreated, href: href(ctx, 'generate') },
      { label: 'Test scenarios created', ok: !!P(ctx).testsCreated, href: href(ctx, 'generate') },
      { label: 'Every requirement has a scenario (' + covered(c) + ' of ' + nReq + ')', ok: covered(c) === nReq },
      { label: needsOpen(ctx) ? 'Needs from you resolved (' + needsOpen(ctx) + ' open)' : 'Needs from you resolved', ok: needsOpen(ctx) === 0, href: href(ctx, 'plan') }
    ];
  }
  function renderTests(ctx) {
    var s = simState(ctx, 'tests'); if (s) return s;
    var R = ui(), c = C(ctx);
    var g = gate(ctx);
    var nReq = (c.requirements || []).length;
    var reviseJob = job(ctx, 'plan.revise');
    var top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'Plan and tests approved', body: 'Approved by ' + person(g.approvedBy).name + ' · ' + U.fmtDate(g.approvedAt, mk(ctx)) + ' · Version ' + g.version + '. The sandbox can be prepared now. Nothing reaches real customers.', actions: [{ label: 'Prepare the sandbox', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('build', { sys: ctx.sys.id, view: 'sandbox' }) }] });
    else if (g.status === 'changes-requested') top = R.banner({ tone: 'ai', title: reviseJob.status === 'running' ? 'AIAE is revising the plan and tests' : 'Revised plan and tests are ready', body: reviseJob.status === 'running' ? ((reviseJob.steps[reviseJob.stepIndex] || {}).label || 'Working') + ' · ' + reviseJob.progress + '%' : 'Check the changes, then approve.' });
    else if (g.status === 'invalidated') top = R.banner({ tone: 'warning', title: 'Approval cleared', body: (g.invalidatedReason || 'An earlier step changed') + '. Check the plan again before approving.' });
    var openNeeds = needsOpen(ctx);
    return h`<div class="p-plan-tests">
      ${top}
      <section class="p-plan-summary" aria-label="Plan summary">
        <div class="p-plan-summary__stats"><span><strong>${(c.phases || []).length}</strong> phases</span><span><strong>${(c.tasks || []).length}</strong> tasks</span><span><strong>${(c.scenarios || []).length}</strong> scenarios</span><span><strong>${covered(c)}/${nReq}</strong> requirements</span><span><strong>${totalDays(c)}</strong> working days</span></div>
        <div class="p-plan-summary__links">${openNeeds ? h`<a class="c-link-btn" href="${href(ctx, 'plan')}">${R.icon('alert-triangle', { size: 14 })}${U.plural(openNeeds, 'item')} still needed from you</a>` : ''}<a class="c-link-btn" href="${href(ctx, 'plan')}">View build plan</a></div>
      </section>
      <div class="p-plan-cols">
        <div class="p-plan-main">
          ${coverage(ctx)}
          <div class="p-plan-sechead p-plan-sechead--list"><h2>Scenarios</h2><span class="p-plan-muted">Each reads as a situation and an expected result</span></div>
          ${filters(ctx)}
          ${scenarioCards(ctx)}
        </div>
        <aside class="p-plan-rail p-plan-rail--wtc">${R.whatToCheck(c.whatToCheck || [])}
          <div class="c-next p-plan-nextbox"><span class="c-next__title">What approving does</span><div class="c-next__item">${R.icon('server')}<span>Prepares a private test sandbox with sample data</span></div><div class="c-next__item">${R.icon('code')}<span>Starts the build, one capability at a time</span></div><div class="c-next__item">${R.icon('shield')}<span>Nothing reaches real customers</span></div></div>
        </aside>
      </div>
      ${R.gateBar(ctx, 'plan', {
        readiness: readiness(ctx),
        primaryLabel: 'Approve plan and tests',
        targets: [{ value: 'plan', label: 'Build plan' }, { value: 'scenarios', label: 'Test scenarios' }, { value: 'timeline', label: 'Timeline' }],
        approveConfirm: { body: 'Approving prepares the sandbox and starts the build. Nothing reaches real customers.', startsNext: ['The test sandbox can be prepared with sample data.', 'The coding agent builds the approved plan.'] }
      })}
    </div>`;
  }

  /* ================================================================ module */
  AIAE.page('plan', {
    stage: 'plan', requiresSystem: true, layout: 'dashboard',
    views: {
      generate: {
        title: function () { return 'Create the build plan'; },
        subtitle: function () { return 'AIAE turns your approved design into a step-by-step plan and the test scenarios that will prove each requirement. You approve both before anything is built.'; },
        status: function (ctx) { return created(ctx) ? 'done' : 'current'; },
        render: renderGenerate
      },
      plan: {
        title: function () { return 'Build plan'; },
        subtitle: function () { return 'What the system will do, what you’ll receive, and when. Every item traces back to an approved requirement.'; },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : (created(ctx) ? 'current' : 'available'); },
        locked: function (ctx) { return ctx.sim || P(ctx).planCreated ? null : 'The build plan appears here once AIAE has created it. Start it from Create plan.'; },
        render: renderPlan
      },
      tests: {
        title: function (ctx) { return gate(ctx).status === 'approved' ? 'Plan and tests approved' : 'Approve the plan and tests'; },
        subtitle: function (ctx) {
          var c = C(ctx);
          return (c.scenarios || []).length + ' test scenarios prove your ' + (c.requirements || []).length + ' requirements' + (mk(ctx) === 'JP' ? ', including the Japan POC acceptance cases J-01 to J-04' : '') + '. Approving prepares the sandbox and starts the build.';
        },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : (created(ctx) ? 'available' : 'available'); },
        locked: function (ctx) { return ctx.sim || P(ctx).testsCreated ? null : 'The test scenarios appear here once AIAE has created them. Start them from Create plan.'; },
        render: renderTests
      }
    },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'plan'); },
    actions: {
      'plan-start': function (ctx) {
        ctx.jobs.startGroup(ctx.sys.id, JOBS);
        ui().toast({ tone: 'ai', title: 'Planning started', text: 'Two agents are drafting the plan and the tests.' });
      },
      'plan-cancel': function (ctx, el) { ctx.jobs.cancel(ctx.sys.id, el.dataset.job); },
      'plan-retry-job': function (ctx, el) { ctx.jobs.start(ctx.sys.id, el.dataset.job, { group: JOBS.join('+') }); },
      'plan-retry': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
      'plan-redo': function (ctx) {
        ui().editGuard(ctx, 'plan', { what: 'the build plan', reason: 'Asked AIAE to redo the plan' }).then(function (ok) {
          if (!ok) return;
          mutate(ctx, 'Redo plan', function (sys) { sys.plan.planCreated = false; sys.plan.testsCreated = false; ctx.lifecycle.setMilestone(sys, 'plan', 'planCreated', 0); ctx.lifecycle.setMilestone(sys, 'plan', 'testsCreated', 0); });
          ctx.jobs.startGroup(ctx.sys.id, JOBS);
        });
      },
      'plan-tab': function (ctx, el) { ctx.nav.setView('plan', { tab: el.dataset.value === 'capabilities' ? null : el.dataset.value }); },
      'plan-seen-changes': function (ctx) { mutate(ctx, 'Seen plan changes', function (sys) { sys.plan.changedSince = false; }); },
      'plan-filter': function (ctx, el) { ctx.nav.setView('tests', { type: el.dataset.type || null, req: el.dataset.req || null }); },
      'plan-need-resolve': function (ctx, el) {
        var id = el.dataset.need, c = C(ctx);
        mutate(ctx, 'Resolve need', function (sys) { sys.plan.needs[id] = Object.assign({}, sys.plan.needs[id], { status: 'resolved', resolvedAt: Date.now() }); AIAE.planUtil.syncNeeds(sys, c); });
        ui().toast({ tone: 'success', text: 'Marked as resolved.' });
      },
      'plan-need-reopen': function (ctx, el) {
        var id = el.dataset.need, c = C(ctx);
        mutate(ctx, 'Reopen need', function (sys) { sys.plan.needs[id].status = 'open'; AIAE.planUtil.syncNeeds(sys, c); });
      },
      'plan-need-assign': function (ctx, el) {
        var id = el.dataset.need, R = ui();
        var n = needsList(ctx).filter(function (x) { return x.id === id; })[0];
        var people = Object.keys(AIAE.registry.people).map(function (k) { return AIAE.registry.people[k]; }).filter(function (p) { return p.market === ctx.sys.market; });
        R.modal.open({ title: 'Assign: ' + n.text, size: 'sm', body: R.peoplePicker({ name: 'person', label: 'Who should handle this?', value: n.assignee || n.owner, people: people }), primary: { label: 'Assign', icon: 'user-check' }, secondary: 'Cancel' }).then(function (v) {
          if (v !== 'primary') return;
          var pid = (R.modal.lastData || {}).person;
          mutate(ctx, 'Assign need', function (sys) { sys.plan.needs[id] = Object.assign({}, sys.plan.needs[id], { status: 'assigned', assignee: pid }); });
          R.toast({ tone: 'success', text: 'Assigned to ' + person(pid).name + '. They see it in Approvals.' });
        });
      },
      'plan-task': function (ctx, el) {
        var R = ui(), c = C(ctx);
        var t = (c.tasks || []).filter(function (x) { return x.id === el.dataset.task; })[0];
        if (!t) return;
        var ph = (c.phases || []).filter(function (p) { return p.n === t.phase; })[0] || {};
        var deps = t.deps.map(function (d) { var x = (c.tasks || []).filter(function (y) { return y.id === d; })[0]; return x ? d + ' · ' + x.title : d; });
        var scs = t.scenarios.map(function (id) { var x = (c.scenarios || []).filter(function (y) { return y.id === id; })[0]; return x ? h`<li><a href="${href(ctx, 'tests', { req: x.req })}">${id}</a> ${x.title}</li>` : ''; });
        R.sheet.open({
          title: t.id + ' · ' + t.title, description: 'Phase ' + t.phase + ' · ' + (ph.label || ''), width: 480, secondary: 'Close',
          body: h`<div class="p-plan-sheet"><p>${t.detail}</p>
            ${R.dl([{ label: 'Owner', value: ownerChip(ctx, t.owner) }, { label: 'Estimate', value: t.estimate }, { label: 'Requirements', value: h`<span class="p-plan-chips">${t.reqs.map(function (r) { return R.reqChip(r); })}</span>` }])}
            <h3>Depends on</h3>${deps.length ? h`<ul class="p-plan-sheetlist">${deps.map(function (d) { return h`<li>${d}</li>`; })}</ul>` : h`<p class="p-plan-muted">Nothing. This task can start first.</p>`}
            <h3>Proven by</h3>${scs.length ? h`<ul class="p-plan-sheetlist">${scs}</ul>` : h`<p class="p-plan-muted">A person-led task; it is checked at the approval.</p>`}</div>`
        });
      },
      'plan-sc-comment': function (ctx, el) {
        var R = ui(), c = C(ctx);
        var id = el.dataset.sc;
        var s = (c.scenarios || []).filter(function (x) { return x.id === id; })[0];
        var list = (P(ctx).comments || {})[id] || [];
        R.sheet.open({
          title: 'Comment on ' + id, description: s ? s.title : '', width: 480, primary: { label: 'Add comment', icon: 'send' }, secondary: 'Close',
          body: h`<div class="p-plan-sheet">${list.length ? h`<ul class="p-plan-comments">${list.map(function (m) { return h`<li>${R.personChip(m.by, null, { size: 24 })}<p>${m.text}</p><span class="p-plan-muted">${U.fmtDateTime(m.at, mk(ctx))}</span></li>`; })}</ul>` : h`<p class="p-plan-muted">No comments yet. Comments go to the test design agent and are included if you request changes.</p>`}
            ${R.textarea({ name: 'text', label: 'Your comment', rows: 3, placeholder: 'For example: also check a lead who opted in twice' })}</div>`,
          onPrimary: function (data) {
            var text = String(data.text || '').trim();
            if (!text) return false;
            mutate(ctx, 'Comment on scenario', function (sys) { sys.plan.comments = sys.plan.comments || {}; sys.plan.comments[id] = (sys.plan.comments[id] || []).concat([{ by: ctx.user.id, at: Date.now(), text: text }]); });
            R.toast({ tone: 'success', text: 'Comment added to ' + id + '.' });
            return true;
          }
        });
      }
    }
  });
})();
