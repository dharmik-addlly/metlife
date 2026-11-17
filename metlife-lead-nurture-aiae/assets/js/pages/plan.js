/* AIAE Lead Nurturing — pages/plan.js. Owner: package B5.
 * The Build plan is generated here. Test and UAT cases are drafted and locked at Requirements (v2.2 02a); this page only links to the
 * approved, locked set (view `tests`) and never writes or revises it. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var JOBS = ['plan.planning'];

  function ui() { return AIAE.ui; }
  function C(ctx) { return ctx.content('plan'); }
  function P(ctx) { return (ctx.sys && ctx.sys.plan) || {}; }
  function job(ctx, key) { return ctx.jobs.get(ctx.sys, key); }
  function gate(ctx) { return ctx.sys.gates.plan; }
  function person(id) { return AIAE.person(id) || { id: id, name: id || 'Someone' }; }
  function href(ctx, view, extra) { return ctx.nav.href('plan', Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function created(ctx) { return !!P(ctx).planCreated; }
  function anyRunning(ctx) { return JOBS.some(function (key) { return job(ctx, key).status === 'running'; }); }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (state) { fn(state.systems[ctx.sys.id]); }); }

  function simState(ctx, kind) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-plan-stack">${R.skeleton({ kind: 'tiles', count: 4 })}${R.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'documents', boxed: true, title: kind === 'tests' ? 'No approved test cases yet' : 'No build plan yet', body: kind === 'tests' ? 'Test and UAT cases are approved and locked on Requirements before Plan begins.' : 'AIAE creates the Build plan automatically after Design approval.' });
    if (ctx.sim === 'error') return R.errorState({ title: 'The plan did not load', body: 'Your work is saved. Try again.', retryAction: 'plan-retry' });
    return null;
  }

  function agentCards(ctx) {
    var R = ui(), c = C(ctx), count = (c.requirements || []).length;
    var cards = [
      { key: 'plan.planning', agent: 'planning', title: 'Build plan', description: 'Creates tasks, dependencies, owners, and estimates for each requirement, linked to the locked test cases', result: (c.tasks || []).length + ' tasks · ' + count + ' requirements' }
    ];
    return h`<div class="p-plan-agents" data-tour="agent-cards">${cards.map(function (card) {
      var current = job(ctx, card.key);
      var log = (current.steps || []).filter(function (step) { return step.status === 'done' || step.status === 'running'; });
      return h`<div class="p-plan-agent">${R.agentCard({ job: current, jobKey: card.key, agent: card.agent, title: card.title, description: card.description, cancelAction: 'plan-cancel', retryAction: 'plan-retry-job', result: card.result })}
        ${log.length && current.status !== 'idle' ? h`<ol class="p-plan-log" aria-label="${card.title} activity">${log.map(function (step) { return h`<li data-status="${step.status}">${step.status === 'done' ? R.icon('check', { size: 14 }) : R.spinner({ ai: true })}<span>${step.label}</span></li>`; })}</ol>` : ''}</div>`;
    })}</div>`;
  }

  function renderGenerate(ctx) {
    var simulated = simState(ctx, 'plan'); if (simulated) return simulated;
    var R = ui(), running = anyRunning(ctx);
    var started = JOBS.some(function (key) { return job(ctx, key).status !== 'idle'; });
    var failed = JOBS.some(function (key) { return job(ctx, key).status === 'failed'; });
    var stopped = started && !running && !failed;
    return h`<div class="p-plan-generate">
      ${failed ? R.banner({ tone: 'danger', title: 'The Build plan stopped', body: 'Retry to continue.' }) : stopped ? R.banner({ tone: 'warning', title: 'Generation paused', body: 'Resume the Build plan when you are ready.' }) : R.banner({ tone: 'ai', title: running ? 'Creating the Build plan' : 'Starting the Build plan', body: 'The planning agent works from the approved requirements, design and the locked test cases.' })}
      ${agentCards(ctx)}
    </div>`;
  }

  function buildPlanTasks(ctx) {
    var R = ui(), c = C(ctx);
    return h`<section data-tour="requirement-plan" aria-label="Build plan tasks"><div class="p-plan-taskgrid">${(c.tasks || []).map(function (task) {
      return h`<article class="p-plan-task">
        <header class="p-plan-task__header"><code>${task.id}</code><h2>${task.title}</h2></header>
        <div class="p-plan-task__description"><h3>Description</h3><p>${task.description || 'Complete this task for the approved system.'}</p></div>
        <div class="p-plan-task__detail"><h3>Details</h3><p>${task.detail}</p></div>
        <footer class="p-plan-task__requirements" aria-label="Related requirements">${(task.reqs || []).map(function (id) { return R.reqChip(id); })}</footer>
      </article>`;
    })}</div></section>`;
  }

  function planGateBar(ctx) {
    return ui().gateBar(ctx, 'plan', {
      readiness: readiness(ctx),
      primaryLabel: 'Approve the Build plan',
      targets: [
        { value: 'plan', label: 'Build plan' },
        { value: 'tasks', label: 'Build tasks' }
      ],
      chips: [
        'Reorder build task dependencies',
        'Add task for WhatsApp sandbox prep',
        'Link a task to a locked test case',
        'Update task priority and owners'
      ],
      approveConfirm: { body: 'Approval unlocks Time & budget. The test cases stay locked; a changed test needs QA approval at Requirements.', startsNext: ['Approve Time & budget.', 'Coding starts only after Time & budget is approved.'] }
    });
  }

  function renderPlan(ctx) {
    if(AIAE.preview)return h`<div class="p-plan-page">${ui().banner({tone:'info',title:'Reference plan · read only',body:'Illustrative tasks only. No current saved Design or Plan approval is supplied.'})}${buildPlanTasks(ctx)}</div>`;
    if (!created(ctx)) return renderGenerate(ctx);
    var simulated = simState(ctx, 'plan'); if (simulated) return simulated;
    var R = ui(), g = gate(ctx), revise = job(ctx, 'plan.revise'), top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'Plan approved', body: 'Approved by ' + person(g.approvedBy).name + ' · Version ' + g.version + '.', actions: [{ label: 'Review approved test cases', variant: 'primary', iconRight: 'arrow-right', href: href(ctx, 'tests') }] });
    else if (g.status === 'changes-requested') top = R.banner({ tone: 'ai', title: revise.status === 'running' ? 'AIAE is applying your changes' : 'Updated plan ready', body: revise.status === 'running' ? ((revise.steps[revise.stepIndex] || {}).label || 'Working') : 'Review the revised build tasks below.' });
    else if (g.status === 'invalidated') top = R.banner({ tone: 'warning', title: 'Approval cleared', body: 'An earlier stage changed. Review the build tasks again.' });
    return h`<div class="p-plan-page">
      ${top}
      ${P(ctx).changedSince ? ui().banner({ tone: 'ai', title: 'Plan updated', body: 'AIAE revised the affected tasks. The locked test cases were not changed.', dismissAction: 'plan-seen-changes' }) : ''}
      ${buildPlanTasks(ctx)}
      ${planGateBar(ctx)}
    </div>`;
  }

  /* v2.2 02a: the cases are approved and locked on Requirements. This view only summarises them and links back. */
  function casesHref(ctx, extra) { return ctx.nav.href('requirements', Object.assign({ sys: ctx.sys.id, view: 'cases' }, extra || {})); }
  function casesLocked(ctx) { return AIAE.requirementsModel && AIAE.requirementsModel.casesLocked(ctx.sys); }

  function readiness(ctx) {
    var RM = AIAE.requirementsModel;
    return [
      { label: 'Build plan created', ok: !!P(ctx).planCreated, href: href(ctx, 'plan') },
      { label: 'Test and UAT cases approved and locked (Requirements)', ok: !!casesLocked(ctx), href: casesHref(ctx) },
      { label: 'Every task links to a requirement and its locked cases (' + (RM ? RM.caseCounts(ctx.sys).requirements : 0) + ' requirements covered)', ok: !!P(ctx).planCreated && !!casesLocked(ctx) }
    ];
  }

  function lockedCasesSummary(ctx) {
    var R = ui(), RM = AIAE.requirementsModel, locked = casesLocked(ctx), n = RM.caseCounts(ctx.sys);
    var banner = locked
      ? R.banner({ tone: 'success', title: 'Approved test cases (locked)', body: n.cases + ' cases across ' + U.plural(n.requirements, 'requirement') + '. Tasks link to these cases. A changed test needs QA approval and renewed evidence on Requirements.', actions: [{ label: 'View on Requirements', variant: 'secondary', iconRight: 'arrow-right', href: casesHref(ctx) }] })
      : R.banner({ tone: 'warning', title: 'The test cases are not locked yet', body: 'The QA Lead approves and locks them on Requirements. This plan links to the locked set.', actions: [{ label: 'Open the test cases', variant: 'secondary', iconRight: 'arrow-right', href: casesHref(ctx) }] });
    var rows = RM.caseRequirements(ctx.sys).map(function (req) {
      var groups = RM.caseGroups(ctx.sys, req);
      var tasks = (C(ctx).tasks || []).filter(function (t) { return (t.reqs || []).indexOf(req.id) !== -1; }).length;
      return h`<a class="p-plan-testtile" href="${casesHref(ctx, { req: req.id })}">
        <span class="p-plan-reqtile__top">${R.reqChip(req.id)}${R.icon(locked ? 'lock' : 'chevron-right', { size: 16 })}</span>
        <strong>${req.title}</strong><span>${U.plural(groups.length, 'scenario')} · ${groups.length * RM.CASE_TYPES.length} cases · ${U.plural(tasks, 'task')}</span>
      </a>`;
    });
    return h`${banner}<section data-tour="scenarios" aria-label="Approved test cases by requirement"><div class="p-plan-reqgrid">${rows}</div></section>`;
  }

  function renderTests(ctx) {
    if(AIAE.preview)return h`<section class="p-plan-tests" data-tour="scenarios">${ui().banner({tone:'info',title:'Reference case links · read only',body:'These reference requirement links are not an approved saved case set. Cases are reviewed separately on Requirements.'})}<a class="c-btn c-btn--secondary" href="${casesHref(ctx)}">Open Requirements test cases</a></section>`;
    var simulated = simState(ctx, 'tests'); if (simulated) return simulated;
    var R = ui(), g = gate(ctx), revise = job(ctx, 'plan.revise'), top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'Plan approved', body: 'Approved by ' + person(g.approvedBy).name + ' · Version ' + g.version + '.', actions: [{ label: 'Continue to Time & budget', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(ctx.sys, 'budget') }] });
    else if (g.status === 'changes-requested') top = R.banner({ tone: 'ai', title: revise.status === 'running' ? 'AIAE is applying your changes' : 'Updated plan ready', body: revise.status === 'running' ? ((revise.steps[revise.stepIndex] || {}).label || 'Working') : 'Review the revised build tasks.' });
    else if (g.status === 'invalidated') top = R.banner({ tone: 'warning', title: 'Approval cleared', body: 'An earlier stage changed. Review the plan again.' });
    return h`<div class="p-plan-tests">${top}${lockedCasesSummary(ctx)}${planGateBar(ctx)}</div>`;
  }

  AIAE.page('plan', {
    stage: 'plan', requiresSystem: true, layout: 'dashboard',
    views: {
      plan: {
        title: function () { return 'Build plan'; },
        subtitle: function (ctx) { return created(ctx) ? 'Tasks to deliver the approved requirements, linked to the locked test cases.' : 'AIAE is creating the Build plan from the approved requirements and design.'; },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : 'current'; },
        render: renderPlan,
        mount: function (ctx) {
          if (AIAE.preview || created(ctx) || JOBS.some(function (key) { return job(ctx, key).status !== 'idle'; })) return;
          ctx.jobs.startGroup(ctx.sys.id, JOBS);
        }
      },
      tests: {
        title: function () { return 'Approved test cases'; },
        subtitle: function () { return 'The test and UAT cases approved and locked on Requirements. Plan links to them and never changes them.'; },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : 'available'; },
        render: renderTests
      }
    },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'plan'); },
    actions: {
      'plan-cancel': function (ctx, el) { ctx.jobs.cancel(ctx.sys.id, el.dataset.job); },
      'plan-retry-job': function (ctx, el) { ctx.jobs.start(ctx.sys.id, el.dataset.job, { group: JOBS.join('+') }); },
      'plan-retry': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
      'plan-redo': function (ctx) {
        ui().editGuard(ctx, 'plan', { what: 'the build plan', reason: 'Asked AIAE to redo the plan' }).then(function (ok) {
          if (!ok) return;
          mutate(ctx, 'Redo plan', function (sys) {
            sys.plan.planCreated = false;
            ctx.lifecycle.setMilestone(sys, 'plan', 'planCreated', 0);
          });
          ctx.jobs.startGroup(ctx.sys.id, JOBS);
        });
      },
      'plan-seen-changes': function (ctx) { mutate(ctx, 'Seen plan changes', function (sys) { sys.plan.changedSince = false; }); },
      'plan-request-changes': function (ctx) {
        if (AIAE.shell && AIAE.shell.openAsk) {
          AIAE.shell.openAsk(true, {
            mode: 'request-changes',
            gate: 'plan',
            stage: 'plan',
            title: 'Request changes',
            topic: 'Build plan',
            placeholder: 'Describe what to change in the build tasks…',
            initialMessage: 'What changes would you like to request for the Build plan? Describe any task, dependency or ordering change below, or pick a suggested topic. Test cases are locked; changing one needs QA approval on Requirements.',
            chips: [
              'Reorder build task dependencies',
              'Add task for WhatsApp sandbox prep',
              'Link a task to a locked test case',
              'Update task priority and owners'
            ]
          });
        } else {
          ui().requestChangesSheet(ctx, 'plan');
        }
      },
      'plan-approve': function (ctx) {
        return ui().approveGate(ctx, 'plan');
      },
      'gate-approve': function (ctx, el) {
        var gk = (el && el.getAttribute && el.getAttribute('data-gate')) || 'plan';
        return ui().approveGate(ctx, gk);
      }
    }
  });

  AIAE.bus.on('gate:approved', function (e) {
    if (!e || e.gate !== 'plan') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || ctx.sys.id !== e.sysId) return;
    if (AIAE.nav && AIAE.nav.page && AIAE.nav.page() === 'plan') {
      setTimeout(function () {
        window.location.href = href(ctx, 'tests');
      }, 350);
    }
  });
})();
