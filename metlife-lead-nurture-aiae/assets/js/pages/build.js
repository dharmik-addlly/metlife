/* AIAE Lead Nurturing — pages/build.js. Owner: package B5.
 * build.html: sandbox (S27) · build (S29) · changes (S30 Review what changed).
 * Content: AIAE.content(sys,'build') + plan content for capabilities and scenarios. State: sys.build, jobs
 * sandbox.provision / build.run / build.revise. Code review gate: 'code'. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var commentOpen = null;   // which diff line has its comment box open (view-only state)
  var demoSeeded = false;   // the tour seeds the demo state once per page load
  var editorOpened = false; // the tour opens the code editor once per page load
  var demoPath = null;      // the file the demo state is on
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
  /* Open the code editor on the file that is being reviewed. */
  function openEditor(ctx, path) {
    if (!AIAE.widgets || !AIAE.widgets.codeEditor) {
      ui().toast({ tone: 'info', text: 'The code editor is not available here.' });
      return;
    }
    AIAE.widgets.codeEditor.open(ctx, { path: path || (ctx.params && ctx.params.file) });
  }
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
  function sbBuildState(ctx){ return (B(ctx).sandboxBuild)||{}; }
  function synState(ctx){ return (B(ctx).sampleData)||{}; }
  function safetyBanner(){
    var R=ui();
    return R.banner({ tone:'info', title:'Sample data only', body:'Only generated sample data is used and production access is blocked. No production systems or production records are accessed.' });
  }
  function simState(ctx, title) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-build-stack">${R.skeleton({ kind: 'tiles', count: 4 })}${R.skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'locked', boxed: true, title: title, body: 'Nothing is here yet for this lead nurturing system.', actions: [{ label: 'Go to coding', variant: 'secondary', href: href(ctx, 'build', 'build') }] });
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
      <div class="p-build-ready__actions">${R.button({ label: 'Review changes', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'build', 'changes') })}</div>
    </section>`;
  }
  function renderSandbox(ctx) {
    var s = simState(ctx, 'No sandbox yet'); if (s) return s;
    var R = ui();
    var j = job(ctx, 'sandbox.provision');
    var ready = sandboxReady(ctx);
    if (!ready && j.status !== 'running' && j.status !== 'failed') {
      setTimeout(function () {
        mutate(ctx, 'Create sandbox', function (sys) { sys.build.sandbox.status = 'provisioning'; });
        if (AIAE.jobs && AIAE.jobs.start) AIAE.jobs.start(ctx.sys.id, 'sandbox.provision');
      }, 20);
    }
    return h`<div class="p-build-sandbox">
      <div class="p-build-cols p-build-cols--even">
        <div class="p-build-stack">${factsCard(ctx)}</div>
        <div class="p-build-stack">${ready ? readyCard(ctx) : provisioning(ctx)}</div>
      </div>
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
      ${!ready ? R.banner({ tone: 'info', title: 'Create the sandbox to apply these rules', body: 'You can read the rules now. They become editable once the sandbox exists.', actions: [{ label: 'Go to coding', variant: 'secondary', href: href(ctx, 'build', 'build') }] }) : ''}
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
      { label: 'Build plan approved', ok: ctx.sys.gates.plan.status === 'approved', href: href(ctx, 'plan', 'plan') },
      { label: 'Test and UAT cases approved and locked', ok: !!(AIAE.requirementsModel && AIAE.requirementsModel.casesLocked(ctx.sys)), href: href(ctx, 'requirements', 'cases') },
      { label: 'Opt-in check on', ok: r.optIn !== false },
      { label: 'Follow-ups capped at ' + (r.maxFollowUps || 3), ok: (r.maxFollowUps || 3) <= 3 },
      { label: 'Approved controls applied', ok: changes(ctx).length === 0 }
    ];
  }
  function taskStatusChip(st) {
    var R = ui();
    if (st === 'done') return R.statusChip('done', { label: 'Done' });
    if (st === 'running') return R.statusChip({ label: 'In progress', tone: 'ai', spin: true });
    if (st === 'failed') return R.statusChip('failed', { label: 'Failed' });
    return R.statusChip('not-started', { label: 'Not started' });
  }
  function renderTaskTable(steps) {
    return h`<div class="c-table-wrap">
      <table class="c-table p-build-tasktable">
        <thead>
          <tr>
            <th scope="col" class="p-build-th-id">Task ID</th>
            <th scope="col" class="p-build-th-name">Task</th>
            <th scope="col" class="p-build-th-status">Status</th>
          </tr>
        </thead>
        <tbody>
          ${steps.map(function (x) {
            return h`<tr class="p-build-task-row" data-status="${x.status}">
              <td class="p-build-td-id"><code class="is-mono">TASK-${String(x.index + 1).padStart(2, '0')}</code></td>
              <td class="p-build-td-name"><strong>${x.step.label}</strong></td>
              <td class="p-build-td-status">${taskStatusChip(x.status)}</td>
            </tr>`;
          })}
        </tbody>
      </table>
    </div>`;
  }
  function taskTimeline(ctx, j) {
    var R = ui(), c = C(ctx);
    var rawSteps = c.buildSteps || [];
    var steps = rawSteps.map(function (s, i) {
      var js = (j.steps || [])[i] || {};
      var st = j.status === 'done' ? 'done' : (js.status === 'pending' || !js.status || js.status === 'cancelled') ? 'waiting' : js.status;
      return { step: s, status: st, index: i };
    });
    var nDone = steps.filter(function (x) { return x.status === 'done'; }).length;
    var nRunning = steps.filter(function (x) { return x.status === 'running'; }).length;
    var nNotStarted = steps.filter(function (x) { return x.status === 'waiting'; }).length;
    return h`<section class="p-build-tasks" data-tour="task-timeline" aria-labelledby="p-build-tasks-h">
      <div class="p-build-tasks__header">
        <div class="p-build-agentrow">${R.avatar('ai', { size: 28 })}<div><h3 id="p-build-tasks-h" class="p-build-tasks__heading">Coding tasks</h3><span class="p-build-muted">AI coding agent</span></div></div>
        <div class="p-build-tasks__counts" role="status" aria-label="Coding tasks progress">
          ${R.statusChip('done', { label: nDone + ' Done' })}
          ${nRunning ? R.statusChip({ label: nRunning + ' In progress', tone: 'ai', spin: true }) : ''}
          ${nNotStarted ? R.statusChip('not-started', { label: nNotStarted + ' Not started' }) : ''}
        </div>
      </div>
      ${renderTaskTable(steps)}
    </section>`;
  }
  function stepTimeline(ctx, key, rawSteps, heading, sub) {
    var R = ui(), j = job(ctx, key);
    var steps = (rawSteps || []).map(function (s, i) {
      var js = (j.steps || [])[i] || {};
      var st = j.status === 'done' ? 'done' : (js.status === 'pending' || !js.status || js.status === 'cancelled') ? 'waiting' : js.status;
      return { step: s, status: st, index: i };
    });
    var nDone = steps.filter(function (x) { return x.status === 'done'; }).length;
    var nRunning = steps.filter(function (x) { return x.status === 'running'; }).length;
    var nNotStarted = steps.filter(function (x) { return x.status === 'waiting'; }).length;
    return h`<section class="p-build-tasks" aria-labelledby="p-build-${key}-h">
      <div class="p-build-tasks__header">
        <div class="p-build-agentrow">${R.avatar('ai', { size: 28 })}<div><h3 id="p-build-${key}-h" class="p-build-tasks__heading">${heading}</h3><span class="p-build-muted">${sub}</span></div></div>
        <div class="p-build-tasks__counts" role="status" aria-label="${heading} progress">
          ${R.statusChip('done', { label: nDone + ' Done' })}
          ${nRunning ? R.statusChip({ label: nRunning + ' In progress', tone: 'ai', spin: true }) : ''}
          ${nNotStarted ? R.statusChip('not-started', { label: nNotStarted + ' Not started' }) : ''}
        </div>
      </div>
      ${renderTaskTable(steps)}
    </section>`;
  }
  function stepTechLog(ctx, key, tag) {
    var R = ui(), j = job(ctx, key);
    var lines = [];
    (j.steps || []).forEach(function (s, i) {
      if (s.status === 'done' || s.status === 'running' || s.status === 'failed') {
        var t = '00:' + String(i * 19 % 60).padStart(2, '0');
        lines.push(t + '  [' + tag + '] ' + (s.status === 'done' ? 'done   ' : s.status === 'failed' ? 'FAILED ' : 'start  ') + String(s.label || '').toLowerCase() + (s.detail ? ' · ' + s.detail : ''));
      }
    });
    if (!lines.length) return '';
    return h`<details class="p-build-tech"><summary>${R.icon('terminal', { size: 16 })}<span>Show technical log</span><span class="p-build-muted">${U.plural(lines.length, 'line')}</span>${R.icon('chevron-down', { size: 16 })}</summary><div class="p-build-tech__body"><pre class="p-build-code"><code>${lines.map(function (l, i) { return h`<span class="p-build-code__line"><span class="p-build-code__no">${i + 1}</span><span>${l}</span></span>`; })}</code></pre></div></details>`;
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
    var R = ui(), rawSteps = C(ctx).buildSteps || [];
    var steps = rawSteps.map(function (s, i) {
      return { step: s, status: 'done', index: i };
    });
    return h`<section class="p-build-built p-build-tasks" data-tour="task-timeline" aria-labelledby="p-build-built-h">
      <div class="p-build-tasks__header">
        <div class="p-build-agentrow">${R.avatar('ai', { size: 28 })}<div><h3 id="p-build-built-h" class="p-build-tasks__heading">Coding tasks</h3><span class="p-build-muted">Completed</span></div></div>
        <div class="p-build-tasks__counts" role="status" aria-label="Coding tasks progress">
          ${R.statusChip('done', { label: steps.length + ' of ' + steps.length + ' Done' })}
        </div>
      </div>
      ${renderTaskTable(steps)}
    </section>`;
  }
  function renderBuild(ctx) {
    var s = simState(ctx, 'Nothing coded yet'); if (s) return s;
    var R = ui(), c = C(ctx), pc = PC(ctx);
    var j = job(ctx, 'build.run');
    var nReq = (pc.requirements || []).length;
    var missingAccess = AIAE.accessKit.missingGrants(ctx.sys, ['repo', 'boards', 'pipeline', 'jfrog']);
    if (!built(ctx) && missingAccess.length && j.status !== 'running') return h`<div class="p-build-running">${R.banner({ tone: 'warning', title: 'Coding waits for MetLife access confirmation', body: 'MetLife IT submits and follows up with support outside AIAE. A person returns with the approved identity, scope, evidence and expiry before this linked coding task starts. Missing: ' + missingAccess.map(function (x) { return x.label; }).join(', ') + '.' })}<a class="c-btn c-btn--primary" href="${href(ctx, 'design', 'it-requests')}">Open IT support requests</a></div>`;
    if (built(ctx)) {
      var run = B(ctx).runs[0];
      var mins = Math.max(1, Math.round((run.finishedAt - run.startedAt) / 60e3));
      return h`<div class="p-build-done">
        <section class="p-build-summary">
          <span class="p-build-ready__icon">${R.icon('check-circle', { size: 24 })}</span>
          <div class="p-build-summary__text"><h2>Coding ${run.id} finished in ${mins} min</h2>
            <p><span>${U.plural(run.filesChanged, 'file')} changed</span><span>${nReq} requirements implemented</span><span>Unit checks passed</span></p>
            <p class="p-build-muted">Branch <code>${branch(ctx)}</code> · ${U.fmtDateTime(run.finishedAt, mk(ctx))}</p></div>
          ${R.button({ label: 'Review code changes', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'build', 'changes') })}
        </section>
        ${builtGrid(ctx)}
        <div class="p-build-foot">
          ${R.button({ label: 'Request changes', variant: 'secondary', icon: 'chat', action: 'build-request-changes' })}
          ${R.button({ label: 'Re-code with feedback', variant: 'secondary', icon: 'refresh', action: 'build-recode-feedback' })}
        </div>
      </div>`;
    }
    if (!built(ctx)) {
      if (j.status === 'idle') {
        setTimeout(function () {
          if (AIAE.jobs && AIAE.jobs.start) AIAE.jobs.start(ctx.sys.id, 'build.run');
        }, 20);
      }
      return h`<div class="p-build-running">
        <section class="p-build-progress">
          <div class="p-build-sechead"><h2>${j.status === 'failed' ? 'Coding stopped' : 'Coding ' + ((j.steps && j.steps[j.stepIndex] && j.steps[j.stepIndex].label) || 'approved plan')}</h2><span class="p-build-pct">${j.progress || 0}%</span></div>
          ${R.progressBar(j.progress || 0, { tone: j.status === 'failed' ? 'danger' : 'ai', label: 'Coding progress', autoTone: false })}
          <div class="p-build-progress__foot"><span class="p-build-muted">${j.status === 'failed' ? 'Nothing from this run was applied.' : (j.steps && j.steps.length ? 'Step ' + (j.stepIndex + 1) + ' of ' + j.steps.length : 'Starting coding agent...')}</span>
            ${j.status === 'running' ? R.button({ label: 'Cancel coding', variant: 'tertiary', icon: 'stop', action: 'build-cancel' }) : j.status === 'failed' ? R.button({ label: 'Try again', variant: 'primary', icon: 'refresh', action: 'build-start' }) : ''}</div>
        </section>
        ${j.status === 'failed' ? R.banner({ tone: 'danger', title: 'Coding stopped', body: (j.error || '') + ' The failed step is marked below.' }) : ''}
        ${taskTimeline(ctx, j)}${techLog(ctx, j)}
      </div>`;
    }
  }

  /* ================================================================ changes (S30) */
  function readiness(ctx) {
    return [
      { label: 'Coding finished', ok: built(ctx), href: href(ctx, 'build', 'build') },
      { label: 'Code review', ok: true }
    ];
  }
  /* The working copy: AIAE's code plus whatever the reviewer changed. Files without a working copy
   * (Japan) keep the hunks that come with the content library. */
  function workingFiles(ctx) {
    var code = B(ctx).code || { files: {} };
    return (C(ctx).files || []).map(function (f) {
      var wc = code.files[f.path];
      if (!wc) return f;
      return { path: f.path, status: wc.status, lang: wc.lang, hunks: AIAE.widgets.diff.hunks(wc.old, wc.current) };
    });
  }
  function editedFiles(ctx) {
    var code = B(ctx).code || { files: {} }, out = {};
    Object.keys(code.files).forEach(function (p) { if (code.files[p].byUser) out[p] = true; });
    return out;
  }
  function findings(ctx) { return (B(ctx).code || {}).findings || []; }
  function blockers(ctx) {
    return findings(ctx).filter(function (f) { return f.severity === 'blocker' && f.state !== 'applied'; });
  }
  function codeTab(ctx) {
    var b = B(ctx);
    var code = B(ctx).code || { files: {} };
    return AIAE.widgets.diff.html(workingFiles(ctx), {
      mode: ctx.params.mode === 'unified' ? 'unified' : 'split', file: ctx.params.file, viewed: b.viewed, comments: b.comments,
      commentOpen: commentOpen, market: mk(ctx), note: 'Each task’s pull request merges into development when its checks pass.',
      edited: editedFiles(ctx), openEditor: Object.keys(code.files || {}).length > 0
    });
  }
  function aiReviewCard(ctx) {
    var R = ui(), list = findings(ctx), code = B(ctx).code || {};
    var checks = code.checks || null;
    if (!list.length && checks) {
      return h`<section class="p-build-aireview" data-tour="change-cards" aria-labelledby="p-build-ai-h">
        <div class="p-build-aireview__head"><h2 id="p-build-ai-h">AIAE code review</h2>${R.statusChip('done', { label: 'All checks pass' })}</div>
        <p class="p-build-muted">AIAE re-checked the code against the approved requirements and the scenario checks. ${checks.pass} of ${checks.total} scenario checks pass.</p>
      </section>`;
    }
    if (!list.length) return '';
    var open = list.filter(function (f) { return f.state !== 'applied'; });
    return h`<section class="p-build-aireview" data-tour="change-cards" aria-labelledby="p-build-ai-h">
      <div class="p-build-aireview__head"><h2 id="p-build-ai-h">AIAE code review</h2>${R.statusChip({ label: U.plural(open.length, 'item') + ' to review', tone: open.length ? 'warning' : 'neutral' })}</div>
      <p class="p-build-muted">AIAE re-checks the code after every change. Open the code in the editor to see what it found and decide what happens.</p>
      <ul class="p-build-ailist">${list.map(function (f) {
        return h`<li data-severity="${f.severity}">
          <span class="p-build-aisev">${f.severity === 'blocker' ? 'Must be fixed' : f.severity === 'should' ? 'Should be fixed' : 'Worth a look'}</span>
          <span class="p-build-aititle">${f.title}</span>
          <code class="p-build-ailoc">${f.path}:${f.line}</code>
          ${f.state === 'kept' ? h`<span class="p-build-aistate">You kept your version</span>` : ''}
        </li>`;
      })}</ul>
    </section>`;
  }
  function renderChanges(ctx) {
    var s = simState(ctx, 'Nothing to show yet'); if (s) return s;
    var R = ui();
    if (!built(ctx)) return R.emptyState({ illustration: 'documents', boxed: true, title: 'Nothing to show yet', body: 'The changes appear here after the coding agent finishes.', actions: [{ label: 'Go to coding', variant: 'primary', href: href(ctx, 'build', 'build') }] });
    var g = ctx.sys.gates.code;
    var p = AIAE.buildPipeline.state(ctx.sys);
    var code = B(ctx).code || {};
    var top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'PR and CI checks passed', body: 'Passed automatically · ' + U.fmtDate(g.approvedAt, mk(ctx)) + '. Every task is merged into development. No person approves code in this stage; the checks decide.', actions: [{ label: 'Open the task pipeline', variant: 'secondary', href: href(ctx, 'build', 'pipeline') }, { label: 'Continue to the dev environment', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'build', 'sandbox-build') }] });
    else if (p.status === 'failed') top = R.banner({ tone: 'danger', title: 'A check failed, so nothing is merged', body: ((p.failed && p.failed.detail) || 'A check failed') + '. The fix goes on the same branch and the checks run again.', actions: [{ label: 'Open the task pipeline', variant: 'primary', href: href(ctx, 'build', 'pipeline') }, { label: 'Open the code editor', variant: 'secondary', icon: 'code', action: 'build-open-editor' }] });
    else top = R.banner({ tone: 'ai', title: 'The PR and CI checks are running', body: 'Each task merges into development by itself when its checks pass.', actions: [{ label: 'Watch the task pipeline', variant: 'primary', href: href(ctx, 'build', 'pipeline') }] });
    var reviewCard = aiReviewCard(ctx);
    return h`<div class="p-build-review">
      ${top}
      <div class="p-build-segrow">
        <span class="p-build-muted">${R.icon('git-branch', { size: 14 })}<span>Azure Repos · <code>${repoLabel(ctx)}</code> · branch <code>${branch(ctx)}</code> · Build #1</span></span>
      </div>
      ${reviewCard}
      <div class="p-build-diffwrap" data-tour="diff">
        ${String(reviewCard) ? '' : h`<span class="sr-only" data-tour="change-cards"></span>`}
        ${codeTab(ctx)}
      </div>
      <footer class="u-pkg-footer" data-tour="decision-bar">
        <div>
          <strong>${g.status === 'approved' ? 'Checks passed automatically' : 'Checks decide, not a person'}</strong>
          <span>${(C(ctx).files || []).length} files changed. This is a plain view of the code. A task merges only when its PR checks pass.</span>
        </div>
        <div class="u-pkg-actions">
          ${R.button({ label: 'Request changes', variant: 'secondary', icon: 'chat', action: 'build-request-changes' })}
          <a class="c-btn c-btn--primary c-btn--lg" href="${href(ctx, 'build', 'pipeline')}"><span>Task pipeline</span>${R.icon('arrow-right', { size: 14 })}</a>
        </div>
      </footer>
    </div>`;
  }

  /* ================================================================ task pipeline (flow stages 07-11) */
  var CHIP = {
    passed: ['done', 'Passed'], ready: ['done', 'Ready'], deployed: ['done', 'Deployed'], running: [{ tone: 'ai', spin: true }, 'Running'],
    queued: ['not-started', 'Waiting'], waiting: ['not-started', 'Waiting'], failed: ['failed', 'Failed'], blocked: [{ tone: 'warning' }, 'Blocked']
  };
  function stateChip(state) {
    var c = CHIP[state] || CHIP.waiting, R = ui();
    return typeof c[0] === 'string' ? R.statusChip(c[0], { label: c[1] }) : R.statusChip(Object.assign({ label: c[1] }, c[0]));
  }
  function checkStrip(title, list, tone) {
    return h`<div class="p-build-checkflow"><span class="p-build-checkflow__t">${title}</span><ol>${list.map(function (x) { return h`<li data-tone="${tone(x)}">${x}</li>`; })}</ol></div>`;
  }
  function checkTone(label) { return /Sonar|Veracode|CSA|scan/i.test(label) ? 'security' : /ACR|merge|Docker/i.test(label) ? 'deploy' : ''; }
  function renderPipeline(ctx) {
    var s = simState(ctx, 'Nothing in the pipeline yet'); if (s) return s;
    var R = ui();
    if (!built(ctx)) return R.emptyState({ illustration: 'locked', boxed: true, title: 'Nothing in the pipeline yet', body: 'Each task enters the pipeline when the coding agent has written it.', actions: [{ label: 'Go to coding', variant: 'primary', href: href(ctx, 'build', 'build') }] });
    var P = AIAE.buildPipeline, rows = P.taskStates(ctx.sys), p = P.state(ctx.sys), j = job(ctx, 'build.pipeline');
    var merged = rows.filter(function (r) { return r.pr === 'passed'; }).length;
    var g = ctx.sys.gates.code, banner;
    var missingChecks = AIAE.accessKit.missingGrants(ctx.sys, ['pipeline', 'sonar', 'veracode', 'containerscan']);
    if (g.status === 'approved' && p.status === 'passed') banner = R.banner({ tone: 'success', title: 'All ' + rows.length + ' tasks passed their PR and CI checks', body: 'Each task merged into development automatically and its image was built. The gate passed by itself; nobody approves code here.', actions: [{ label: 'Continue to the dev environment', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'build', 'sandbox-build') }] });
    else if (p.status === 'failed') banner = R.banner({ tone: 'danger', title: (p.failed && p.failed.task ? p.failed.task + ': ' : '') + 'a check failed and the merge is blocked', body: ((p.failed && p.failed.detail) || 'A check failed') + '. The fix goes on the same branch, then the checks run again. The next task waits.', actions: [{ label: 'Open the code editor', variant: 'primary', icon: 'code', action: 'build-open-editor' }, { label: 'Run the checks again', variant: 'secondary', icon: 'refresh', action: 'build-pipeline-run' }] });
    else if (p.status === 'running') banner = R.banner({ tone: 'ai', title: 'Running the PR and CI checks · ' + merged + ' of ' + rows.length + ' merged', body: 'Each task merges into development as soon as its own checks pass. Failed checks return to the same task.' });
    else if (missingChecks.length) banner = R.banner({ tone: 'warning', title: 'PR and CI checks wait for MetLife IT grants', body: 'MetLife IT resolves the support tickets; AIAE verifies the linked tool profiles before running checks.', actions: [{ label: 'Open IT support requests', variant: 'primary', href: href(ctx, 'design', 'it-requests') }] });
    else banner = R.banner({ tone: 'ai', title: 'The checks start by themselves', body: 'Every task gets its own branch, then PR checks, an automatic merge and a CI image.', actions: [{ label: 'Run the checks now', variant: 'primary', icon: 'play', action: 'build-pipeline-run' }] });
    var table = R.table({
      columns: [
        { key: 'id', label: 'Task', render: function (r) { return h`<span class="p-build-task"><code class="is-mono">${r.task.id}</code><strong>${r.task.title}</strong></span>`; } },
        { key: 'branch', label: 'Branch', mono: true },
        { key: 'pr', label: 'PR checks and merge', render: function (r) { return stateChip(r.pr); } },
        { key: 'ci', label: 'CI image', render: function (r) { return stateChip(r.ci); } },
        { key: 'env', label: 'Dev environment', render: function (r) { return stateChip(r.env); } },
        { key: 'tests', label: 'Task tests', render: function (r) { return stateChip(r.tests); } },
        { key: 'board', label: 'Azure Boards', render: function (r) { return R.tag({ label: r.board }); } }
      ],
      rows: rows, rowKey: 'id', empty: 'The build plan has no coding tasks.'
    });
    return h`<div class="p-build-pipeline" data-tour="task-pipeline">
      ${banner}
      <section class="p-build-checkflows" aria-label="Checks every task goes through">
        ${checkStrip('PR checks, then automatic merge into development', P.PR_CHECKS, checkTone)}
        ${checkStrip('CI after the merge', P.CI_CHECKS, checkTone)}
      </section>
      <section class="p-build-pipetable" aria-labelledby="p-build-pipe-h">
        <div class="p-build-sechead"><h2 id="p-build-pipe-h">Coding tasks</h2><span class="p-build-muted">${merged} of ${rows.length} merged into development</span></div>
        ${table}
        <p class="p-build-muted">Every branch is cut from development. Nothing is written to main. Azure Boards moves each task for you, and a person closes the ticket after acceptance.</p>
      </section>
      ${stepTechLog(ctx, 'build.pipeline', 'pipeline')}
    </div>`;
  }

  /* ================================================================ sandbox build (S31) */
  function sandboxBuildHead(ctx, j, st) {
    var R = ui();
    var head = st.status === 'ready' ? R.statusChip('done', { label: 'Ready' })
      : j.status === 'running' ? h`<span class="p-build-pct">${j.progress || 0}%</span>`
      : j.status === 'failed' ? R.statusChip('failed') : R.statusChip('not-started', { label: 'Not started' });
    return h`<div class="p-build-sechead"><h2>Create sandbox and apply schema</h2>${head}</div>
      ${j.status === 'running' ? R.progressBar(j.progress || 0, { tone: 'ai', label: 'Sandbox build progress', autoTone: false }) : ''}`;
  }
  function renderSandboxBuild(ctx) {
    var s = simState(ctx, 'Sandbox not built'); if (s) return s;
    var R = ui(), j = job(ctx, 'build.sandboxBuild'), st = sbBuildState(ctx);
    return h`<div class="p-build-sandbox">
      ${safetyBanner()}
      <section class="p-build-prov" data-tour="build-sandbox" aria-labelledby="p-build-sb-h">
        <h2 id="p-build-sb-h" class="sr-only">Build Sandbox</h2>
        ${sandboxBuildHead(ctx, j, st)}
        ${stepTimeline(ctx, 'build.sandboxBuild', C(ctx).sandboxBuildSteps || [], 'Sandbox steps', 'Environment agent · isolated from production')}
        ${j.status === 'failed' ? R.banner({ tone: 'danger', title: 'Sandbox build stopped', body: (st.error || 'A step failed.') + ' Nothing was left half-created.', actions: [{ label: 'Try again', icon: 'refresh', variant: 'secondary', action: 'build-sb-retry' }, { label: 'Reset', icon: 'rotate-ccw', variant: 'tertiary', action: 'build-sb-reset' }] }) : ''}
        ${st.status === 'ready' ? R.banner({ tone: 'success', title: 'Sandbox created and schema applied', body: 'The schema is applied on approved existing capacity. No production systems are touched. Next, generate the sample data.', actions: [{ label: 'Go to sample data generator', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'build', 'sample-data') }] }) : ''}
        ${st.status !== 'ready' && j.status !== 'running' && j.status !== 'failed' ? h`<div class="p-build-ready__actions">${R.button({ label: 'Create sandbox', variant: 'primary', icon: 'play', action: 'build-sb-start' })}</div>` : ''}
      </section>
      ${stepTechLog(ctx, 'build.sandboxBuild', 'sandbox')}
    </div>`;
  }

  /* ================================================================ sample data (S32) */
  function renderSampleData(ctx) {
    var s = simState(ctx, 'Sample data not generated'); if (s) return s;
    var R = ui(), j = job(ctx, 'build.sampleData'), st = synState(ctx), sb = sbBuildState(ctx);
    if (sb.status !== 'ready') {
      return h`<div class="p-build-sandbox">${safetyBanner()}
        ${R.emptyState({ illustration: 'locked', boxed: true, title: 'Build the sandbox first', body: 'Sample data can only be seeded once the sandbox exists and the database schema is applied.', actions: [{ label: 'Go to Build Sandbox', variant: 'primary', href: href(ctx, 'build', 'sandbox-build') }] })}
      </div>`;
    }
    var head = st.status === 'ready' ? R.statusChip('done', { label: 'Ready' })
      : j.status === 'running' ? h`<span class="p-build-pct">${j.progress || 0}%</span>`
      : j.status === 'failed' ? R.statusChip('failed') : R.statusChip('not-started', { label: 'Not started' });
    return h`<div class="p-build-sandbox">
      ${safetyBanner()}
      <section class="p-build-prov" data-tour="sample-data-generator" aria-labelledby="p-build-syn-h">
        <h2 id="p-build-syn-h" class="sr-only">Sample data generator</h2>
        <div class="p-build-sechead"><h2>Seed and validate the sample data</h2>${head}</div>
        ${j.status === 'running' ? R.progressBar(j.progress || 0, { tone: 'ai', label: 'Sample data progress', autoTone: false }) : ''}
        ${stepTimeline(ctx, 'build.sampleData', C(ctx).sampleDataSteps || [], 'Data steps', 'Made-up records only · production records are never read')}
        ${j.status === 'failed' ? R.banner({ tone: 'danger', title: 'Sample data generation stopped', body: (st.error || 'A step failed.') + ' The sandbox was left unchanged.', actions: [{ label: 'Try again', icon: 'refresh', variant: 'secondary', action: 'build-syn-retry' }, { label: 'Reset', icon: 'rotate-ccw', variant: 'tertiary', action: 'build-syn-reset' }] }) : ''}
        ${st.status === 'ready' ? R.banner({ tone: 'success', title: 'Sample data is seeded, validated and covered', body: 'Records passed validation and every approved test scenario has the data it needs. Only sample data is used and production access is blocked.', actions: [{ label: 'Start testing', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'test', 'running') }] }) : ''}
        ${st.status !== 'ready' && j.status !== 'running' && j.status !== 'failed' ? h`<div class="p-build-ready__actions">${R.button({ label: 'Generate sample data', variant: 'primary', icon: 'play', action: 'build-syn-start' })}</div>` : ''}
      </section>
      ${stepTechLog(ctx, 'build.sampleData', 'sample-data')}
    </div>`;
  }

  /* ================================================================ module */
  AIAE.page('build', {
    stage: 'build', requiresSystem: true, layout: 'dashboard',
    views: {
      build: {
        title: function () { return 'Coding'; },
        subtitle: function () { return 'AI coding agent implements the approved plan, capability by capability.'; },
        status: function (ctx) { return built(ctx) ? 'done' : 'current'; },
        render: renderBuild,
        mount: function (ctx) {
          if (AIAE.preview) return;
          var j = job(ctx, 'build.run');
          if (!built(ctx) && j.status !== 'running' && j.status !== 'failed' && AIAE.accessKit.missingGrants(ctx.sys, ['repo', 'boards', 'pipeline', 'jfrog']).length === 0) {
            ctx.jobs.start(ctx.sys.id, 'build.run');
          }
        }
      },
      changes: {
        title: function () { return 'What changed'; },
        subtitle: function (ctx) { return U.plural((C(ctx).files || []).length, 'file') + ' changed. A plain view of the code; the checks decide what merges.'; },
        status: function (ctx) { return built(ctx) ? 'done' : 'available'; },
        render: renderChanges,
        mount: function (ctx) {
          var p = ctx.params || {};
          /* The demo tour prepares the reviewer change and opens the editor on the code screen. */
          if (!demoSeeded && (p.codedemo === 'break-consent' || p.codedemo === 'applied')) {
            demoSeeded = true;
            if (AIAE.widgets && AIAE.widgets.codeEditor) demoPath = AIAE.widgets.codeEditor.seedDemo(ctx, p.codedemo) || demoPath;
          }
          if (!editorOpened && p.open === 'editor') {
            editorOpened = true;
            setTimeout(function () { openEditor(ctx, p.file || demoPath); }, 80);
          }
        }
      },
      pipeline: {
        title: function () { return 'Task pipeline'; },
        subtitle: function () { return 'Each task gets its own branch, PR checks, an automatic merge and a CI image. No person approves code.'; },
        status: function (ctx) { return ctx.sys.gates.code.status === 'approved' ? 'done' : (built(ctx) ? 'current' : 'available'); },
        render: renderPipeline
      },
      'sandbox-build': {
        title: function () { return 'Dev environment'; },
        subtitle: function () { return 'Create the isolated dev environment and apply the database schema. Production access is blocked.'; },
        status: function (ctx) { var s = sbBuildState(ctx); return s.status === 'ready' ? 'done' : (built(ctx) ? 'current' : 'available'); },
        render: renderSandboxBuild
      },
      'sample-data': {
        title: function () { return 'Sample data'; },
        subtitle: function () { return 'Seed, validate and cover the sample data. Only made-up data is used and production access is blocked.'; },
        status: function (ctx) { var s = synState(ctx); return s.status === 'ready' ? 'done' : (sbBuildState(ctx).status === 'ready' ? 'current' : 'available'); },
        render: renderSampleData
      }
    },
    defaultView: function (ctx) {
      if (!built(ctx)) return 'build';
      if (ctx.sys.gates.code.status !== 'approved') return 'changes';
      if (sbBuildState(ctx).status !== 'ready') return 'sandbox-build';
      if (synState(ctx).status !== 'ready') return 'sample-data';
      return 'sample-data';
    },
    actions: {
      'build-retry-view': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
      'build-provision': function (ctx) {
        mutate(ctx, 'Create sandbox', function (sys) { sys.build.sandbox.status = 'provisioning'; });
        ctx.jobs.start(ctx.sys.id, 'sandbox.provision');
      },
      'build-cfg': function (ctx, el) { ctx.nav.setView('sandbox-build', { cfg: el.dataset.value }); },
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
      'build-sb-start': function (ctx) { ctx.jobs.start(ctx.sys.id, 'build.sandboxBuild'); },
      'build-sb-retry': function (ctx) { mutate(ctx, 'Retry sandbox build', function (sys) { sys.build.sandboxBuild.status = 'running'; sys.build.sandboxBuild.error = null; }); ctx.jobs.start(ctx.sys.id, 'build.sandboxBuild'); },
      'build-sb-reset': function (ctx) {
        ui().confirm({ title: 'Reset the sandbox build?', body: 'The sandbox and schema are removed so the build can start again from scratch. Your code changes are not affected.', confirmLabel: 'Reset sandbox', tone: 'danger' }).then(function (ok) {
          if (!ok) return;
          mutate(ctx, 'Reset sandbox build', function (sys) {
            sys.build.sandboxBuild = { status: 'not-started', startedAt: null, finishedAt: null, error: null, ready: false };
            sys.build.sampleData = { status: 'not-started', startedAt: null, finishedAt: null, error: null, ready: false };
            if (sys.jobs) { delete sys.jobs['build.sandboxBuild']; delete sys.jobs['build.sampleData']; }
          });
          ui().toast({ tone: 'info', text: 'Sandbox build reset. Start again when you are ready.' });
        });
      },
      'build-syn-start': function (ctx) { ctx.jobs.start(ctx.sys.id, 'build.sampleData'); },
      'build-syn-retry': function (ctx) { mutate(ctx, 'Retry sample data', function (sys) { sys.build.sampleData.status = 'running'; sys.build.sampleData.error = null; }); ctx.jobs.start(ctx.sys.id, 'build.sampleData'); },
      'build-syn-reset': function (ctx) {
        ui().confirm({ title: 'Reset the sample data?', body: 'All generated sample records are removed. The sandbox and schema stay in place, so data can be generated again.', confirmLabel: 'Reset data', tone: 'danger' }).then(function (ok) {
          if (!ok) return;
          mutate(ctx, 'Reset sample data', function (sys) { sys.build.sampleData = { status: 'not-started', startedAt: null, finishedAt: null, error: null, ready: false }; if (sys.jobs) delete sys.jobs['build.sampleData']; });
          ui().toast({ tone: 'info', text: 'Sample data reset.' });
        });
      },
      'build-start': function (ctx) { if (AIAE.accessKit.missingGrants(ctx.sys, ['repo', 'boards', 'pipeline', 'jfrog']).length === 0) ctx.jobs.start(ctx.sys.id, 'build.run'); else ctx.nav.go('design', { sys: ctx.sys.id, view: 'it-requests' }); },
      'build-cancel': function (ctx) {
        ui().confirm({ title: 'Cancel coding?', body: 'Nothing from this run is applied. You can start again at any time.', confirmLabel: 'Cancel coding', cancelLabel: 'Keep coding', tone: 'danger' }).then(function (ok) { if (ok) ctx.jobs.cancel(ctx.sys.id, 'build.run'); });
      },
      'build-request-changes': function (ctx) {
        if (AIAE.shell && AIAE.shell.openAsk) {
          AIAE.shell.openAsk(true, {
            mode: 'request-changes',
            gate: 'code',
            stage: 'build',
            title: 'Request changes',
            topic: 'Coding implementation',
            placeholder: 'Describe what to change in the code…',
            initialMessage: 'What changes would you like to request for the code implementation? Describe any capability, logic, template, or integration to adjust below, or pick a suggested topic.',
            chips: [
              'Change contact window to 09:00–18:00',
              'Update deduplication logic for phone numbers',
              'Add Hindi greeting to SMS templates',
              'Adjust priority scoring threshold'
            ]
          });
        } else {
          ui().requestChangesSheet(ctx, 'code');
        }
      },
      'build-recode-feedback': function (ctx) {
        if (AIAE.shell && AIAE.shell.openAsk) {
          AIAE.shell.openAsk(true, {
            mode: 'request-changes',
            gate: 'code',
            stage: 'build',
            title: 'Re-code with feedback',
            topic: 'Coding agent',
            placeholder: 'Tell the coding agent what to change or re-code…',
            initialMessage: 'Tell me what to re-code or improve. I will re-implement the capabilities incorporating your feedback and prepare updated code diffs.',
            chips: [
              'Adjust contact window to 09:00–18:00',
              'Add Hindi greeting to SMS template',
              'Update deduplication logic',
              'Re-run all build capabilities'
            ]
          });
        } else {
          ui().requestChangesSheet(ctx, 'code');
        }
      },
      'build-rebuild': function (ctx) {
        AIAE.registry.pages.build.actions['build-recode-feedback'](ctx);
      },
      'build-review-tab': function (ctx, el) { commentOpen = null; ctx.nav.setView('changes', { tab: el.dataset.value === 'code' ? 'code' : null }); },
      'diff-file': function (ctx, el) { commentOpen = null; ctx.nav.setView('changes', { tab: 'code', file: el.dataset.path }); },
      'diff-mode': function (ctx, el) { ctx.nav.setView('changes', { tab: 'code', mode: el.dataset.value === 'unified' ? 'unified' : null }); },
      'diff-viewed': function (ctx, el) { var p = el.dataset.path, v = !!el.checked; mutate(ctx, 'Mark viewed', function (sys) { sys.build.viewed[p] = v; }); },
      'diff-comment-open': function (ctx, el) { commentOpen = el.dataset.key; ctx.rerender(); },
      'diff-comment-cancel': function (ctx) { commentOpen = null; ctx.rerender(); },
      'diff-open-editor': function (ctx, el) { openEditor(ctx, el.getAttribute('data-path')); },
      'build-open-editor': function (ctx) { openEditor(ctx, ctx.params.file); },
      'build-pipeline-run': function (ctx) {
        if (AIAE.accessKit.missingGrants(ctx.sys, ['pipeline', 'sonar', 'veracode', 'containerscan']).length) { ctx.nav.go('design', { sys: ctx.sys.id, view: 'it-requests' }); return; }
        mutate(ctx, 'Run the PR and CI checks', function (sys) { sys.build.pipeline = { status: 'idle', startedAt: null, finishedAt: null, failed: null, runs: (sys.build.pipeline && sys.build.pipeline.runs) || 0 }; });
        ctx.jobs.start(ctx.sys.id, 'build.pipeline');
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

  /* Job completion: toast and auto-advance */
  AIAE.bus.on('job', function (p) {
    if (!p || p.type !== 'done' || !AIAE.booted || (AIAE.nav && AIAE.nav.page && AIAE.nav.page() !== 'build')) return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || ctx.sys.id !== p.sysId) return;
    if (p.key === 'build.run') {
      ui().toast({ tone: 'success', title: 'Coding finished', text: 'Starting the PR and CI checks...' });
      setTimeout(function () {
        ctx.nav.setView('pipeline');
      }, 400);
    } else if (p.key === 'build.revise') {
      ui().toast({ tone: 'success', title: 'Code updated', text: 'Running the PR and CI checks again...' });
      setTimeout(function () {
        ctx.nav.setView('pipeline');
      }, 400);
    } else if (p.key === 'build.pipeline') {
      var ps = AIAE.buildPipeline.state(ctx.sys);
      if (ps.status === 'passed') ui().toast({ tone: 'success', title: 'PR and CI checks passed', text: 'Every task is merged into development.' });
      else ui().toast({ tone: 'danger', title: 'A check failed', text: ((ps.failed && ps.failed.detail) || 'A check failed') + '. Nothing is merged until it is fixed.' });
    } else if (p.key === 'build.sandboxBuild') {
      ui().toast({ tone: 'success', title: 'Sandbox ready', text: 'The schema is applied. Generate the sample data next.' });
    } else if (p.key === 'build.sampleData') {
      ui().toast({ tone: 'success', title: 'Sample data ready', text: 'Records are seeded, validated and covered. Testing can start.' });
    }
  });

  /* Automatically start build.revise when code changes are requested */
  AIAE.bus.on('gate:changes-requested', function (p) {
    if (!p || p.gate !== 'code' || !p.sysId) return;
    if (AIAE.jobs && AIAE.jobs.defined('build.revise')) {
      AIAE.jobs.start(p.sysId, 'build.revise');
      var ctx = AIAE.ctx();
      if (ctx && ctx.nav && ctx.nav.page && ctx.nav.page() === 'build') {
        ctx.nav.setView('pipeline');
      }
    }
  });
})();
