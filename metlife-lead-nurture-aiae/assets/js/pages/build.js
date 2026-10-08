/* AIAE Lead Nurturing — pages/build.js. Owner: package B5.
 * build.html: sandbox (S27) · guardrails (S28 Safety rules) · build (S29) · changes (S30 Review what changed).
 * Content: AIAE.content(sys,'build') + plan content for capabilities and scenarios. State: sys.build, jobs
 * sandbox.provision / build.run / build.revise. Code review gate: 'code'. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var commentOpen = null;   // which diff line has its comment box open (view-only state)
  var CFG_TABS = ['sandbox.yaml', 'compose.yaml', 'sandbox.env'];

  function ui() { return AIAE.ui; }
  function C(ctx) { return ctx.content('build'); }
  function PC(ctx) { return ctx.content('plan'); }
  function B(ctx) { return ctx.sys.build || {}; }
  function job(ctx, k) { return ctx.jobs.get(ctx.sys, k); }
  function mk(ctx) { return ctx.sys.market; }
  function person(id) { return AIAE.person(id) || { id: id, name: id || 'Someone' }; }
  function href(ctx, page, view, extra) { return ctx.nav.href(page, Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (s) { fn(s.systems[ctx.sys.id]); }); }
  function sandboxReady(ctx) { return (B(ctx).sandbox || {}).status === 'ready'; }
  function built(ctx) { return (B(ctx).runs || []).length > 0; }
  function flowLabel(ctx, id) {
    if (id === 'audit') return 'Decision log';
    var f = (ctx.sys.flow || []).filter(function (x) { return x.id === id; })[0];
    return f ? f.label : id;
  }
  function flowN(ctx, id) { var i = (ctx.sys.flow || []).map(function (x) { return x.id; }).indexOf(id); return i === -1 ? 6 : Math.min(i + 1, 6); }
  function flowTag(ctx, id) { return h`<span class="p-build-flow">${ui().tag({ kind: 'flow', n: flowN(ctx, id), label: flowLabel(ctx, id) })}</span>`; }
  function repoLabel(ctx) { var r = ctx.sys.repo || {}; return (r.org ? r.org + '/' : '') + (r.name || ''); }
  function branch(ctx) { return (ctx.sys.repo && ctx.sys.repo.workBranch) || 'aiae/' + ctx.sys.id; }
  function simState(ctx, title) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-build-stack">${R.skeleton({ kind: 'tiles', count: 4 })}${R.skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'locked', boxed: true, title: title, body: 'Nothing is here yet for this lead nurturing system.', actions: [{ label: 'Go to the sandbox', variant: 'secondary', href: href(ctx, 'build', 'sandbox') }] });
    if (ctx.sim === 'error') return R.errorState({ title: 'This view didn’t load', body: 'The build service did not answer, so nothing is shown. Your work is saved. Try again.', retryAction: 'build-retry-view' });
    return null;
  }

  /* ================================================================ sandbox (S27) */
  function factsCard(ctx) {
    var R = ui(), c = C(ctx), sb = c.sandbox || {};
    return h`<section class="p-build-env" data-tour="safety-facts" aria-labelledby="p-build-env-h">
      <div class="p-build-env__head"><span class="p-build-env__badge">${R.icon('shield-check', { size: 24 })}</span>
        <div><h2 id="p-build-env-h">${sb.name}</h2><p class="p-build-muted">An isolated test workload on approved existing capacity · ${sb.region}</p></div>
        ${sandboxReady(ctx) ? R.statusChip('done', { label: 'Ready' }) : R.statusChip('not-started', { label: (B(ctx).sandbox || {}).status === 'provisioning' ? 'Setting up' : 'Not created' })}</div>
      <ul class="p-build-facts">${(sb.facts || []).map(function (x) { return h`<li><span class="p-build-facts__icon">${R.icon(x.icon, { size: 18 })}</span><span><strong>${x.title}</strong><span>${x.body}</span></span></li>`; })}</ul>
      <p class="p-build-meta">${R.icon('git-branch', { size: 14 })}<span>Azure Repos · ${repoLabel(ctx)} · branch <code>${branch(ctx)}</code></span></p>
    </section>`;
  }
  function provisioning(ctx) {
    var R = ui(), c = C(ctx);
    var j = job(ctx, 'sandbox.provision');
    var ready = sandboxReady(ctx);
    var steps = (c.provisioning || []).map(function (s, i) {
      var js = (j.steps || [])[i];
      var st = ready ? 'done' : js ? (js.status === 'pending' ? 'waiting' : js.status === 'cancelled' ? 'waiting' : js.status) : 'waiting';
      return { label: s.label, detail: s.detail, status: st };
    });
    var pct = ready ? 100 : (j.status === 'running' ? j.progress : 0);
    var head = j.status === 'running' ? h`<span class="p-build-pct">${pct}%</span>` : ready ? R.statusChip('done') : j.status === 'failed' ? R.statusChip('failed') : R.statusChip('not-started');
    return h`<section class="p-build-prov" data-tour="provisioning" aria-labelledby="p-build-prov-h">
      <div class="p-build-sechead"><h2 id="p-build-prov-h">Setting up</h2>${head}</div>
      ${j.status === 'running' ? R.progressBar(pct, { tone: 'ai', label: 'Sandbox set-up', autoTone: false }) : ''}
      ${R.timeline(steps, { label: 'Sandbox set-up steps' })}
      ${j.status === 'failed' ? R.banner({ tone: 'danger', title: 'Set-up stopped', body: (j.error || 'A step failed.') + ' Nothing was left half-created.', actions: [{ label: 'Try again', icon: 'refresh', variant: 'secondary', action: 'build-provision' }] }) : ''}
    </section>`;
  }
  function readyCard(ctx) {
    var R = ui(), c = C(ctx), sb = c.sandbox || {}, st = B(ctx).sandbox || {};
    return h`<section class="p-build-ready" aria-labelledby="p-build-ready-h">
      <div class="p-build-ready__head"><span class="p-build-ready__icon">${R.icon('check-circle', { size: 24 })}</span><div><h2 id="p-build-ready-h">Test workload ready</h2><p class="p-build-muted">Health check passed ${st.readyAt ? U.relTime(st.readyAt) : ''}. The workload is removed after evidence is saved; evidence and decisions are retained.</p></div></div>
      <div class="p-build-access"><span class="p-build-label">Who can open it</span><div class="p-build-people">${(sb.access || []).map(function (id) { return R.personChip(id, null, { size: 24 }); })}</div></div>
      <div class="p-build-ready__actions">${R.button({ label: 'Review safety rules', variant: 'secondary', href: href(ctx, 'build', 'guardrails') })}${R.button({ label: 'Start building', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'build', 'build') })}</div>
    </section>`;
  }
  function techDetails(ctx) {
    var R = ui(), c = C(ctx);
    var cfg = (c.sandbox || {}).config || {};
    var tab = CFG_TABS.indexOf(ctx.params.cfg) !== -1 ? ctx.params.cfg : CFG_TABS[0];
    var lines = cfg[tab] || [];
    return h`<details class="p-build-tech"${U.raw(ctx.params.cfg ? ' open' : '')}><summary>${R.icon('terminal', { size: 16 })}<span>Technical details</span><span class="p-build-muted">For engineers · plain configuration</span>${R.icon('chevron-down', { size: 16 })}</summary>
      <div class="p-build-tech__body">${R.segmented({ name: 'cfg', size: 'sm', label: 'Configuration file', active: tab, action: 'build-cfg', items: CFG_TABS.map(function (k) { return { key: k, label: k }; }) })}
        <pre class="p-build-code" aria-label="${tab}"><code>${lines.map(function (l, i) { return h`<span class="p-build-code__line"><span class="p-build-code__no">${i + 1}</span><span>${l}</span></span>`; })}</code></pre></div></details>`;
  }
  function renderSandbox(ctx) {
    var s = simState(ctx, 'No sandbox yet'); if (s) return s;
    var R = ui();
    var j = job(ctx, 'sandbox.provision');
    var ready = sandboxReady(ctx);
    var idle = !ready && j.status !== 'running' && j.status !== 'failed';
    return h`<div class="p-build-sandbox">
      <div class="p-build-cols p-build-cols--even">
        <div class="p-build-stack">${factsCard(ctx)}${idle ? h`<div class="p-build-cta"><p class="p-build-muted">${R.icon('shield-check', { size: 16 })}<span>Uses approved existing capacity. Safety rules are applied before test execution.</span></p>${R.button({ label: 'Start isolated test workload', variant: 'primary', size: 'lg', icon: 'server', action: 'build-provision' })}</div>` : ''}</div>
        <div class="p-build-stack">${ready ? readyCard(ctx) : provisioning(ctx)}</div>
      </div>
      ${techDetails(ctx)}
    </div>`;
  }

  /* ================================================================ guardrails (S28) */
  function ruleTests(ctx, key) {
    var g = C(ctx).guardrails || {};
    return { optIn: g.optInScenarios, maxFollowUps: g.followScenarios, quiet: g.quietScenarios, handoff: g.handoffScenarios }[key] || [];
  }
  function changes(ctx) {
    var b = B(ctx), r = b.rules || {}, s = b.saved || {};
    var out = [];
    if (r.optIn !== s.optIn) out.push('optIn');
    if (r.maxFollowUps !== s.maxFollowUps) out.push('maxFollowUps');
    if (r.quietFrom !== s.quietFrom || r.quietTo !== s.quietTo) out.push('quiet');
    if (r.handoff !== s.handoff) out.push('handoff');
    return out;
  }
  function rowWrap(ctx, o) {
    var R = ui(), g = C(ctx).guardrails || {};
    return h`<li class="p-build-rule${o.changed ? ' is-changed' : ''}">
      <div class="p-build-rule__text"><div class="p-build-rule__title"><h3>${o.title}</h3>${R.reqChip(o.req)}${o.policy ? h`<span class="p-build-policy">${R.icon('shield-check', { size: 12 })}Approved policy</span>` : ''}${o.changed ? R.tag({ label: 'Changed', tone: 'warning' }) : ''}</div>
        <p>${o.body}</p>
        <p class="p-build-rule__src">${g.source ? R.sourceChip({ docId: g.source.doc, label: g.source.label }) : R.tag({ label: 'From approved requirements' })}${o.tests && o.tests.length ? h`<span class="p-build-muted">Checked by ${o.tests.join(', ')}</span>` : ''}</p>
        ${o.warn || ''}</div>
      <div class="p-build-rule__control">${o.control}</div></li>`;
  }
  function renderGuardrails(ctx) {
    var s = simState(ctx, 'No safety rules yet'); if (s) return s;
    var R = ui(), c = C(ctx), g = c.guardrails || {}, b = B(ctx), r = b.rules || {};
    var ready = sandboxReady(ctx);
    var ch = changes(ctx);
    var dis = !ready;
    var maxCap = 3;
    var tests = [];
    ch.forEach(function (k) { ruleTests(ctx, k).forEach(function (t) { if (tests.indexOf(t) === -1) tests.push(t); }); });
    var rows = [
      rowWrap(ctx, { title: g.optInLabel, req: g.optInReq, policy: true, body: g.optInBody, tests: g.optInScenarios, changed: ch.indexOf('optIn') !== -1,
        warn: !r.optIn ? R.banner({ tone: 'danger', title: 'Compliance override in place', body: (g.optInScenarios || []).join(' and ') + ' will fail. Reason: ' + ((b.override && b.override.reason) || 'not given') + '.' }) : '',
        control: h`<span class="p-build-lock">${R.icon('lock', { size: 16 })}<span>Required · cannot be waived</span></span>` }),
      rowWrap(ctx, { title: 'Maximum follow-ups per lead', req: g.followReq, policy: true, body: 'After this many follow-ups without a response, no more follow-ups are sent. The approved policy allows up to 3.', tests: g.followScenarios, changed: ch.indexOf('maxFollowUps') !== -1,
        control: h`${R.numberStepper({ name: 'maxFollowUps', label: 'Follow-ups', hideLabel: false, value: r.maxFollowUps, min: 1, max: maxCap, unit: 'follow-ups', action: 'build-rule-num', disabled: dis, warnAbove: 3, policyNote: 'Above the approved policy of 3. Needs a compliance override.' })}${maxCap === 3 && !dis ? R.linkButton({ label: 'Need more than 3?', action: 'build-cap-override', muted: true }) : ''}` }),
      rowWrap(ctx, { title: 'Quiet hours', req: g.quietReq, policy: true, body: 'Messages due in this window are held until it ends. ' + g.quietNote, tests: g.quietScenarios, changed: ch.indexOf('quiet') !== -1,
        control: R.timeRange({ name: 'quiet', label: 'No sends between', tz: g.tz, from: r.quietFrom, to: r.quietTo, status: 'proposed', disabled: dis, bindFrom: 'sys.build.rules.quietFrom', bindTo: 'sys.build.rules.quietTo' }) }),
      rowWrap(ctx, { title: 'Advisor handoff threshold', req: g.handoffReq, policy: true, body: 'Leads at this priority score (rule-based) or above are handed off. Consultation requests are always handed off.', tests: g.handoffScenarios, changed: ch.indexOf('handoff') !== -1,
        control: R.numberStepper({ name: 'handoff', label: 'Priority score', value: r.handoff, min: 60, max: 95, step: 5, action: 'build-rule-num', disabled: dis }) }),
      rowWrap(ctx, { title: 'Channels in the sandbox', req: g.optInReq, policy: false, body: 'Every channel is simulated. Nothing is delivered to a real person.', tests: [],
        control: h`<span class="p-build-chans">${(g.channels || []).map(function (x) { return R.tag({ kind: 'channel', label: x.note ? x.label + ' · ' + x.note : x.label, tier: x.tier }); })}</span>` })
    ];
    var log = (b.changelog || []).slice().reverse();
    return h`<div class="p-build-rules">
      <section data-tour="platform-guardrails"><h2 class="p-build-h3">AIAE platform guardrails</h2><p class="p-build-muted">Blueprint G01-G19. Required controls; enforcement is not connected in this prototype.</p><div class="c-table-wrap"><table class="c-table"><thead><tr><th>Control</th><th>Required check</th><th>Applies at</th></tr></thead><tbody>${(AIAE.platformGuardrails || []).map(function (g) { return h`<tr><th scope="row">${g.id} · ${g.name}</th><td>${g.check}</td><td>${g.where}</td></tr>`; })}</tbody></table></div></section>
      <h2 class="p-build-h3">Application business rules</h2><p class="p-build-muted">Sample rule values require local owner confirmation. They are separate from the platform controls above.</p>
      ${b.override && b.override.status === 'requested' ? R.banner({ tone: 'info', title: 'Policy change request pending', body: 'The current rule remains active. A Policy Owner must propose a versioned change, the required reviewers must approve it, and Operations must activate it. Consent cannot be waived. This prototype does not activate policy exceptions.' }) : ''}
      ${!ready ? R.banner({ tone: 'info', title: 'Create the sandbox to apply these rules', body: 'You can read the rules now. They become editable once the sandbox exists.', actions: [{ label: 'Go to sandbox', variant: 'secondary', href: href(ctx, 'build', 'sandbox') }] }) : ''}
      ${b.demoFailure ? R.banner({ tone: 'warning', title: 'Demo failure is switched on', body: 'The next test run includes one lead emailed without a valid opt-in, so ' + ((g.optInScenarios || [])[0] || 'a compliance test') + ' fails. Real rules are unchanged.', actions: [{ label: 'Switch off', variant: 'secondary', action: 'build-demo-failure', data: { on: '' } }] }) : ''}
      <div class="p-build-cols">
        <ul class="p-build-rulelist" data-tour="guardrails" aria-label="Safety rules">${rows}</ul>
        <aside class="p-build-rail">
          <section class="p-build-card"><h2 class="p-build-h3">${R.icon('history', { size: 16 })}Changes</h2>
            ${log.length ? h`<ol class="p-build-log">${log.map(function (x) { return h`<li><span>${x.text}</span><span class="p-build-muted">${person(x.by).name} · ${U.fmtTime(x.at, mk(ctx))}</span></li>`; })}</ol>` : h`<p class="p-build-muted">No changes yet. Every saved change is recorded here.</p>`}</section>
          <section class="p-build-card p-build-demo"><h2 class="p-build-h3">${R.icon('flask', { size: 16 })}Try a failure (demo)</h2>
            <p class="p-build-muted">See how testing catches a consent breach, without changing the real rules.</p>
            ${R.button({ label: b.demoFailure ? 'Demo failure is on' : 'Simulate a consent breach', variant: 'secondary', size: 'sm', icon: 'alert-triangle', action: 'build-demo-failure', data: { on: '1' }, disabled: !!b.demoFailure || !ready, disabledReason: !ready ? 'Create the sandbox first.' : 'Already switched on.' })}</section>
        </aside>
      </div>
      ${ch.length ? h`<div class="p-build-changebar" role="region" aria-label="Unsaved safety rule changes"><span class="p-build-changebar__text">${R.icon('alert-triangle', { size: 18 })}<span><strong>You changed ${U.plural(ch.length, 'rule')}.</strong> ${U.plural(tests.length, 'test')} must run again${tests.length ? ' (' + tests.join(', ') + ')' : ''}.</span></span><span class="c-btn-group">${R.button({ label: 'Discard', variant: 'secondary', action: 'build-rules-discard' })}${R.button({ label: 'Save rules', variant: 'primary', icon: 'save', action: 'build-rules-save' })}</span></div>` : ''}
    </div>`;
  }

  /* ================================================================ build (S29) */
  function prereqs(ctx) {
    var r = B(ctx).rules || {};
    return [
      { label: 'Plan and tests approved', ok: ctx.sys.gates.plan.status === 'approved', href: href(ctx, 'plan', 'tests') },
      { label: 'Sandbox ready', ok: sandboxReady(ctx), href: href(ctx, 'build', 'sandbox') },
      { label: 'Opt-in check on', ok: r.optIn !== false, href: href(ctx, 'build', 'guardrails') },
      { label: 'Follow-ups capped at ' + (r.maxFollowUps || 3), ok: (r.maxFollowUps || 3) <= 3, href: href(ctx, 'build', 'guardrails') },
      { label: 'Safety rules saved', ok: changes(ctx).length === 0, href: href(ctx, 'build', 'guardrails') }
    ];
  }
  function taskTimeline(ctx, j) {
    var R = ui(), c = C(ctx);
    var steps = (c.buildSteps || []).map(function (s, i) {
      var js = (j.steps || [])[i] || {};
      var st = j.status === 'done' ? 'done' : (js.status === 'pending' || !js.status || js.status === 'cancelled') ? 'waiting' : js.status;
      return { label: s.label, detail: s.detail, status: st, tags: [flowTag(ctx, s.flow)] };
    });
    return h`<div class="p-build-tasks" data-tour="task-timeline"><div class="p-build-agentrow">${R.avatar('ai', { size: 28 })}<span><strong>Coding agent</strong> · one capability at a time, following the lead flow</span></div>${R.timeline(steps, { label: 'Build tasks' })}</div>`;
  }
  function techLog(ctx, j) {
    var R = ui();
    var lines = [];
    (j.steps || []).forEach(function (s, i) {
      if (s.status === 'done' || s.status === 'running' || s.status === 'failed') {
        var t = '00:' + String(i * 23 % 60).padStart(2, '0');
        lines.push(t + '  [coding] ' + (s.status === 'done' ? 'done   ' : s.status === 'failed' ? 'FAILED ' : 'start  ') + s.label.toLowerCase() + (s.detail ? ' · ' + s.detail : ''));
        if (s.status === 'done') lines.push(t + '  [checks] unit checks passed for ' + s.id);
      }
    });
    return h`<details class="p-build-tech"><summary>${R.icon('terminal', { size: 16 })}<span>Show technical log</span><span class="p-build-muted">${U.plural(lines.length, 'line')}</span>${R.icon('chevron-down', { size: 16 })}</summary><div class="p-build-tech__body"><pre class="p-build-code"><code>${lines.map(function (l, i) { return h`<span class="p-build-code__line"><span class="p-build-code__no">${i + 1}</span><span>${l}</span></span>`; })}</code></pre></div></details>`;
  }
  function builtGrid(ctx) {
    var R = ui(), steps = C(ctx).buildSteps || [];
    return h`<section class="p-build-built" data-tour="task-timeline" aria-labelledby="p-build-built-h">
      <div class="p-build-agentrow">${R.avatar('ai', { size: 28 })}<span><strong id="p-build-built-h">What was built</strong> · by the coding agent, following the lead flow</span></div>
      <ul class="p-build-built__list">${steps.map(function (s) {
        return h`<li class="p-build-built__item"><span class="p-build-built__tick">${R.icon('check-circle', { size: 18 })}</span><span class="p-build-built__text"><strong>${s.label}</strong>${s.detail ? h`<span>${s.detail}</span>` : ''}</span>${flowTag(ctx, s.flow)}</li>`;
      })}</ul>
    </section>`;
  }
  function renderBuild(ctx) {
    var s = simState(ctx, 'Nothing built yet'); if (s) return s;
    var R = ui(), c = C(ctx), pc = PC(ctx);
    var j = job(ctx, 'build.run');
    var nReq = (pc.requirements || []).length;
    if (built(ctx)) {
      var run = B(ctx).runs[0];
      var mins = Math.max(1, Math.round((run.finishedAt - run.startedAt) / 60e3));
      return h`<div class="p-build-done">
        <section class="p-build-summary">
          <span class="p-build-ready__icon">${R.icon('check-circle', { size: 24 })}</span>
          <div class="p-build-summary__text"><h2>Build ${run.id} finished in ${mins} min</h2>
            <p><span>${U.plural(run.filesChanged, 'file')} changed</span><span>${nReq} requirements implemented</span><span>Not yet tested</span></p>
            <p class="p-build-muted">Branch <code>${branch(ctx)}</code> · ${U.fmtDateTime(run.finishedAt, mk(ctx))}</p></div>
          ${R.button({ label: 'Review changes', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'build', 'changes') })}
        </section>
        ${builtGrid(ctx)}
        <div class="p-build-foot">${R.button({ label: 'Rebuild', variant: 'tertiary', icon: 'refresh', action: 'build-rebuild' })}</div>
      </div>`;
    }
    if (j.status === 'running' || j.status === 'failed') {
      return h`<div class="p-build-running">
        <section class="p-build-progress">
          <div class="p-build-sechead"><h2>${j.status === 'failed' ? 'Build stopped' : 'Building ' + (j.steps[j.stepIndex] || {}).label}</h2><span class="p-build-pct">${j.progress}%</span></div>
          ${R.progressBar(j.progress, { tone: j.status === 'failed' ? 'danger' : 'ai', label: 'Build progress', autoTone: false })}
          <div class="p-build-progress__foot"><span class="p-build-muted">${j.status === 'failed' ? 'Nothing from this run was applied.' : 'Step ' + (j.stepIndex + 1) + ' of ' + j.steps.length}</span>
            ${j.status === 'running' ? R.button({ label: 'Cancel build', variant: 'tertiary', icon: 'stop', action: 'build-cancel' }) : R.button({ label: 'Try again', variant: 'primary', icon: 'refresh', action: 'build-start' })}</div>
        </section>
        ${j.status === 'failed' ? R.banner({ tone: 'danger', title: 'The build stopped at “' + ((j.steps[j.stepIndex] || {}).label || 'a step') + '”', body: (j.error || '') + ' The failed step is marked below.' }) : ''}
        ${taskTimeline(ctx, j)}${techLog(ctx, j)}
      </div>`;
    }
    var pre = prereqs(ctx);
    var blocked = pre.filter(function (x) { return !x.ok; });
    return h`<div class="p-build-readyview">
      ${j.status === 'cancelled' ? R.banner({ tone: 'neutral', title: 'Build cancelled', body: 'Nothing from that run was applied. Start again when you are ready.' }) : ''}
      <div class="p-build-cols">
        <section aria-labelledby="p-build-what-h"><h2 id="p-build-what-h" class="p-build-h2">What will be built</h2>
          <div class="p-build-capgrid">${(pc.capabilities || []).map(function (cap) {
            return h`<article class="p-build-cap"><div class="p-build-cap__head"><span class="p-build-cap__icon">${R.icon(cap.icon || 'box', { size: 18 })}</span><h3>${cap.title}</h3></div><p>${cap.body}</p><div class="p-build-chips">${cap.reqs.map(function (r) { return R.reqChip(r); })}${flowTag(ctx, cap.flow)}</div></article>`;
          })}</div></section>
        <aside class="p-build-rail"><section class="p-build-card"><h2 class="p-build-h3">Before the build starts</h2>${R.checklist(pre, { compact: true })}
          ${R.button({ label: 'Start build', variant: 'primary', block: true, icon: 'play', action: 'build-start', disabled: blocked.length > 0, disabledReason: 'Finish these first: ' + blocked.map(function (x) { return x.label; }).join('; ') + '.' })}
          <p class="p-build-muted">Build progress appears as each task finishes. Release requires the named approvals.</p></section></aside>
      </div>
    </div>`;
  }

  /* ================================================================ changes (S30) */
  function readiness(ctx) {
    var c = C(ctx), list = c.checklist || [];
    var done = list.filter(function (x) { return B(ctx).checklist[x.id]; }).length;
    return [
      { label: 'Build finished', ok: built(ctx), href: href(ctx, 'build', 'build') },
      { label: 'Review checklist (' + done + ' of ' + list.length + ')', ok: done === list.length },
      { label: 'Sandbox ready', ok: sandboxReady(ctx), href: href(ctx, 'build', 'sandbox') }
    ];
  }
  function summaryTab(ctx) {
    var R = ui(), c = C(ctx), pc = PC(ctx), b = B(ctx);
    var nReq = (pc.requirements || []).length;
    var reqs = {};
    (c.changes || []).forEach(function (x) { x.reqs.forEach(function (r) { reqs[r] = 1; }); });
    var order = ['capture', 'consent', 'routing', 'segment', 'nurture', 'priority', 'handoff', 'audit'];
    var groups = {};
    (c.changes || []).forEach(function (x) { (groups[x.flow] = groups[x.flow] || []).push(x); });
    var list = c.checklist || [];
    var approvers = [ctx.sys.approvers.prReviewer, ctx.sys.approvers.securityOwner].filter(Boolean);
    return h`<div class="p-build-kpis">
        ${R.kpiTile({ label: 'Files changed', value: (c.files || []).length, hint: 'on ' + branch(ctx) })}
        ${R.kpiTile({ label: 'Requirements implemented', value: Object.keys(reqs).length + ' of ' + nReq })}
        ${R.kpiTile({ label: 'Policy warnings', value: b.rules && b.rules.optIn === false ? 1 : 0, hint: 'Against approved safety rules' })}
        ${ctx.sys.gates.code.status === 'approved' ? R.kpiTile({ label: 'Tests', value: 'In testing', href: href(ctx, 'test', 'running'), hint: 'Results are on the Test stage' }) : R.kpiTile({ label: 'Tests', value: 'Not yet tested', hint: 'Testing starts after approval' })}
      </div>
      <div class="p-build-cols">
        <div class="p-build-changes" data-tour="change-cards">${order.filter(function (k) { return groups[k]; }).map(function (k) {
          return h`<section class="p-build-cgroup"><h2 class="p-build-cgroup__title">${flowTag(ctx, k)}</h2>${groups[k].map(function (x) {
            return h`<article class="p-build-change"><div class="p-build-change__head"><span class="p-build-ai">${R.icon('sparkles', { size: 14 })}</span><h3>${x.title}</h3><span class="p-build-risk" data-risk="${x.risk}">${x.risk === 'medium' ? 'Medium risk' : 'Low risk'}</span></div>
              <p>${x.body}</p>
              <div class="p-build-change__foot"><span class="p-build-chips">${x.reqs.map(function (r) { return R.reqChip(r); })}</span><span class="p-build-files">${x.files.map(function (p) { return h`<a class="p-build-file" href="${href(ctx, 'build', 'changes', { tab: 'code', file: p })}">${R.icon('file-code', { size: 12 })}${p.split('/').pop()}</a>`; })}</span></div></article>`;
          })}</section>`;
        })}</div>
        <aside class="p-build-rail">
          <section class="p-build-card"><h2 class="p-build-h3">${R.icon('list-check', { size: 16 })}Review checklist</h2>
            ${ctx.sys.gates.code.status === 'approved' ? R.checklist(list.map(function (x) { return { label: x.text, detail: x.detail, ok: !!b.checklist[x.id] }; }), { compact: true }) : h`<ul class="p-build-checks">${list.map(function (x) {
              return h`<li><label class="c-check"><input type="checkbox" class="c-checkbox" data-action="build-check" data-check="${x.id}"${U.raw(b.checklist[x.id] ? ' checked' : '')}><span class="c-check__text"><span>${x.text}</span><span class="c-check__help">${x.detail}</span></span></label></li>`;
            })}</ul>`}</section>
          <section class="p-build-card"><h2 class="p-build-h3">${R.icon('users', { size: 16 })}Reviewers</h2>
            <ul class="p-build-reviewers">${approvers.map(function (id, i) { return h`<li>${R.personChip(id, i === 0 ? 'prReviewer' : 'securityOwner', { size: 24, ctx: ctx })}${i === 0 ? R.statusChip(ctx.sys.gates.code.status === 'approved' ? 'approved' : 'needs-review') : R.statusChip('reviewed', { label: 'Security scan passed' })}</li>`; })}</ul></section>
        </aside>
      </div>`;
  }
  function codeTab(ctx) {
    var c = C(ctx), b = B(ctx);
    return AIAE.widgets.diff.html(c.files || [], {
      mode: ctx.params.mode === 'unified' ? 'unified' : 'split', file: ctx.params.file, viewed: b.viewed, comments: b.comments,
      commentOpen: commentOpen, market: mk(ctx), note: 'A pull request is opened in Azure Repos after approval.'
    });
  }
  function renderChanges(ctx) {
    var s = simState(ctx, 'Nothing to review yet'); if (s) return s;
    var R = ui();
    if (!built(ctx)) return R.emptyState({ illustration: 'documents', boxed: true, title: 'Nothing to review yet', body: 'Changes appear here after the first build finishes.', actions: [{ label: 'Go to build', variant: 'primary', href: href(ctx, 'build', 'build') }] });
    var tab = ctx.params.tab === 'code' ? 'code' : 'summary';
    var g = ctx.sys.gates.code;
    var rev = job(ctx, 'build.revise');
    var top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'Changes approved', body: 'Approved by ' + person(g.approvedBy).name + ' · ' + U.fmtDate(g.approvedAt, mk(ctx)) + '. Testing runs all scenarios on sample data.', actions: [{ label: 'Open testing', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'test', 'running') }] });
    else if (g.status === 'changes-requested') top = R.banner({ tone: 'ai', title: rev.status === 'running' ? 'The coding agent is applying your comments' : 'Updated changes are ready', body: rev.status === 'running' ? ((rev.steps[rev.stepIndex] || {}).label || 'Working') + ' · ' + rev.progress + '%' : 'Check the summary again, then approve.' });
    return h`<div class="p-build-review">
      ${top}
      <div class="p-build-segrow">${R.segmented({ name: 'review-tab', label: 'Review view', active: tab, action: 'build-review-tab', items: [{ key: 'summary', label: 'Summary', icon: 'list' }, { key: 'code', label: 'Code', icon: 'code' }] })}
        <span class="p-build-muted">${R.icon('git-branch', { size: 14 })}${repoLabel(ctx)} · ${branch(ctx)} · Build #1</span></div>
      ${tab === 'code' ? codeTab(ctx) : summaryTab(ctx)}
      ${R.gateBar(ctx, 'code', {
        readiness: readiness(ctx), primaryLabel: 'Approve changes and start testing',
        targets: (C(ctx).changes || []).map(function (x) { return { value: x.id, label: flowLabel(ctx, x.flow) + ': ' + x.title }; }),
        approveConfirm: { body: 'Approving starts testing in the sandbox with sample data. Nothing reaches real customers.', startsNext: ['All test scenarios run on sample leads in the sandbox.', 'A pull request is opened in Azure Repos.'] }
      })}
    </div>`;
  }

  /* ================================================================ module */
  AIAE.page('build', {
    stage: 'build', requiresSystem: true, layout: 'dashboard',
    views: {
      sandbox: {
        title: function () { return 'Prepare the test sandbox'; },
        subtitle: function () { return 'A private, temporary copy of your system that uses sample data only. No customers are contacted and nothing is sent to Salesforce.'; },
        status: function (ctx) { return sandboxReady(ctx) ? 'done' : 'current'; },
        render: renderSandbox
      },
      guardrails: {
        title: function () { return 'Safety rules'; },
        subtitle: function () { return 'These rules come from your approved requirements. The sandbox applies them to every test message, and the tests check them.'; },
        status: function (ctx) { return sandboxReady(ctx) ? 'done' : 'available'; },
        render: renderGuardrails
      },
      build: {
        title: function () { return 'Build your system'; },
        subtitle: function () { return 'AI agents build the approved plan in your sandbox, one capability at a time. Nothing is released until you review the changes.'; },
        status: function (ctx) { return built(ctx) ? 'done' : (sandboxReady(ctx) ? 'current' : 'available'); },
        render: renderBuild
      },
      changes: {
        title: function () { return 'Review what changed'; },
        subtitle: function (ctx) { return U.plural((C(ctx).files || []).length, 'file') + ' changed. Check requirement coverage and the review checklist before approving for testing.'; },
        status: function (ctx) { return ctx.sys.gates.code.status === 'approved' ? 'done' : (built(ctx) ? 'current' : 'available'); },
        render: renderChanges
      }
    },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'build'); },
    actions: {
      'build-retry-view': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
      'build-provision': function (ctx) {
        mutate(ctx, 'Create sandbox', function (sys) { sys.build.sandbox.status = 'provisioning'; });
        ctx.jobs.start(ctx.sys.id, 'sandbox.provision');
      },
      'build-cfg': function (ctx, el) { ctx.nav.setView('sandbox', { cfg: el.dataset.value }); },
      'build-optin': function (ctx) {
        var R = ui(), g = C(ctx).guardrails || {}, r = B(ctx).rules;
        if (!r.optIn) { mutate(ctx, 'Opt-in back on', function (sys) { sys.build.rules.optIn = true; if (sys.build.override && sys.build.override.rule === 'optIn') sys.build.override = null; }); return; }
        R.modal.open({
          title: 'Compliance override', size: 'sm', icon: 'alert-triangle', tone: 'danger',
          body: h`<p>Turning off the opt-in check lets the sandbox send test emails to leads who did not opt in. This breaks an approved policy.</p>
            <div class="c-impact"><span class="c-impact__title">${R.icon('alert-triangle')}What this changes</span><ul class="c-impact__list"><li>${R.icon('corner-down-right', { size: 14 })}<span>${(g.optInScenarios || []).join(' and ')} will fail</span></li><li>${R.icon('corner-down-right', { size: 14 })}<span>Compliance (${person(ctx.sys.approvers.compliance).name}) must approve the override</span></li></ul></div>
            ${R.textarea({ name: 'reason', label: 'Reason', rows: 2, placeholder: 'Why the check must be off in the sandbox' })}`,
          primary: { label: 'Request override', variant: 'danger' }, secondary: 'Keep it on',
          onPrimary: function (data) { return String(data.reason || '').trim().length > 0; }
        }).then(function (v) {
          if (v !== 'primary') return;
          var reason = String((R.modal.lastData || {}).reason || '').trim();
          mutate(ctx, 'Policy change requested', function (sys) { sys.build.override = { rule: 'optIn', status: 'requested', reason: reason, by: ctx.user.id, at: Date.now() }; });
        });
      },
      'build-cap-override': function (ctx) {
        var R = ui();
        R.confirm({ title: 'Allow more than 3 follow-ups?', body: 'The approved policy is 3. Going higher needs a compliance override and makes the follow-up test fail.', confirmLabel: 'Request override', tone: 'danger' }).then(function (ok) {
          if (ok) mutate(ctx, 'Follow-up change requested', function (sys) { sys.build.override = { rule: 'maxFollowUps', status: 'requested', reason: 'Requested more than 3 follow-ups', by: ctx.user.id, at: Date.now() }; });
        });
      },
      'build-rule-num': function (ctx, el) {
        var name = el.name, v = Number(el.value);
        if (!name || isNaN(v)) return;
        if (name === 'maxFollowUps' && (v < 1 || v > 3)) return;
        mutate(ctx, 'Edit rule', function (sys) { sys.build.rules[name] = v; });
      },
      'build-rules-discard': function (ctx) { mutate(ctx, 'Discard rules', function (sys) { sys.build.rules = JSON.parse(JSON.stringify(sys.build.saved)); sys.build.override = null; }); },
      'build-rules-save': function (ctx) {
        var R = ui();
        var ch = changes(ctx);
        var g = C(ctx).guardrails || {};
        var save = function () {
          mutate(ctx, 'Save safety rules', function (sys) {
            var r = sys.build.rules, s = sys.build.saved, t = Date.now();
            var lines = [];
            if (ch.indexOf('optIn') !== -1) lines.push('Opt-in check ' + (r.optIn ? 'on' : 'off (override)'));
            if (ch.indexOf('maxFollowUps') !== -1) lines.push('Follow-up limit ' + s.maxFollowUps + ' → ' + r.maxFollowUps);
            if (ch.indexOf('quiet') !== -1) lines.push('Quiet hours ' + r.quietFrom + '–' + r.quietTo + ' ' + g.tz);
            if (ch.indexOf('handoff') !== -1) lines.push('Handoff threshold ' + s.handoff + ' → ' + r.handoff);
            lines.forEach(function (l) { sys.build.changelog.push({ text: l, by: ctx.user.id, at: t }); });
            sys.build.saved = JSON.parse(JSON.stringify(r));
          });
          R.toast({ tone: 'success', title: 'Safety rules saved', text: 'The affected tests run again at the next test run.' });
        };
        if (built(ctx) || ctx.sys.gates.code.status === 'approved') R.editGuard(ctx, 'code', { what: 'the safety rules', reason: 'Safety rules changed' }).then(function (ok) { if (ok) save(); });
        else save();
      },
      'build-demo-failure': function (ctx, el) {
        var on = !!el.dataset.on;
        mutate(ctx, 'Demo failure', function (sys) { sys.build.demoFailure = on ? 'consent' : null; });
        ui().toast({ tone: 'info', text: on ? 'Demo failure switched on for the next test run.' : 'Demo failure switched off.' });
      },
      'build-start': function (ctx) { ctx.jobs.start(ctx.sys.id, 'build.run'); },
      'build-cancel': function (ctx) {
        ui().confirm({ title: 'Cancel the build?', body: 'Nothing from this run is applied. You can start again at any time.', confirmLabel: 'Cancel build', cancelLabel: 'Keep building', tone: 'danger' }).then(function (ok) { if (ok) ctx.jobs.cancel(ctx.sys.id, 'build.run'); });
      },
      'build-rebuild': function (ctx) {
        ui().editGuard(ctx, 'code', { what: 'the build', reason: 'Rebuilt the system' }).then(function (ok) {
          if (!ok) return;
          ui().confirm({ title: 'Start a new build?', body: 'The current changes are replaced and need a new review.', confirmLabel: 'Rebuild' }).then(function (yes) {
            if (!yes) return;
            mutate(ctx, 'Rebuild', function (sys) { sys.build.runs = []; sys.build.files = []; sys.build.checklist = {}; sys.build.viewed = {}; ctx.lifecycle.setMilestone(sys, 'build', 'built', 0); ctx.lifecycle.setMilestone(sys, 'build', 'reviewChecklist', 0); });
            ctx.jobs.start(ctx.sys.id, 'build.run');
          });
        });
      },
      'build-review-tab': function (ctx, el) { commentOpen = null; ctx.nav.setView('changes', { tab: el.dataset.value === 'code' ? 'code' : null }); },
      'build-check': function (ctx, el) {
        var id = el.dataset.check, val = !!el.checked, c = C(ctx);
        mutate(ctx, 'Review checklist', function (sys) { sys.build.checklist[id] = val; AIAE.buildUtil.syncChecklist(sys, c); });
      },
      'diff-file': function (ctx, el) { commentOpen = null; ctx.nav.setView('changes', { tab: 'code', file: el.dataset.path }); },
      'diff-mode': function (ctx, el) { ctx.nav.setView('changes', { tab: 'code', mode: el.dataset.value === 'unified' ? 'unified' : null }); },
      'diff-viewed': function (ctx, el) { var p = el.dataset.path, v = !!el.checked; mutate(ctx, 'Mark viewed', function (sys) { sys.build.viewed[p] = v; }); },
      'diff-comment-open': function (ctx, el) { commentOpen = el.dataset.key; ctx.rerender(); },
      'diff-comment-cancel': function (ctx) { commentOpen = null; ctx.rerender(); },
      'gate-approve': function (ctx, el) {
        var gk = el.getAttribute('data-gate');
        var p = ui().approveGate(ctx, gk);
        if (gk !== 'code') return p;
        return p.then(function (ok) {
          if (!ok) return;
          if (ctx.jobs.defined('test.run')) ctx.jobs.start(ctx.sys.id, 'test.run');
          ui().toast({ tone: 'ai', title: 'Testing started', text: 'All scenarios run on sample leads in the sandbox.', action: { label: 'Open testing', href: href(ctx, 'test', 'running') } });
        });
      }
    },
    forms: {
      'diff-comment': function (ctx, form, data) {
        var text = String(data.text || '').trim();
        if (!text) return;
        commentOpen = null;
        mutate(ctx, 'Comment on code', function (sys) { sys.build.comments[data.key] = (sys.build.comments[data.key] || []).concat([{ by: ctx.user.id, at: Date.now(), text: text }]); });
        ui().toast({ tone: 'success', text: 'Comment added. It goes to the coding agent if you request changes.' });
      }
    }
  });
})();
