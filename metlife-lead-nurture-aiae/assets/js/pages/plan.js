/* AIAE Lead Nurturing — pages/plan.js. Owner: package B5.
 * Plan generation runs in parallel, then Build plan and Test scenarios are reviewed by requirement. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var JOBS = ['plan.planning', 'plan.testdesign'];
  var CASE_TYPES = [
    { key: 'positive', label: 'Positive' },
    { key: 'negative', label: 'Negative' },
    { key: 'boundary', label: 'Boundary' },
    { key: 'edge', label: 'Edge' }
  ];

  function ui() { return AIAE.ui; }
  function C(ctx) { return ctx.content('plan'); }
  function P(ctx) { return (ctx.sys && ctx.sys.plan) || {}; }
  function job(ctx, key) { return ctx.jobs.get(ctx.sys, key); }
  function gate(ctx) { return ctx.sys.gates.plan; }
  function person(id) { return AIAE.person(id) || { id: id, name: id || 'Someone' }; }
  function href(ctx, view, extra) { return ctx.nav.href('plan', Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function created(ctx) { return !!(P(ctx).planCreated && P(ctx).testsCreated); }
  function anyRunning(ctx) { return JOBS.some(function (key) { return job(ctx, key).status === 'running'; }); }
  function requirement(c, id) { return (c.requirements || []).filter(function (r) { return r.id === id; })[0] || null; }
  function scenariosFor(c, id) { return (c.scenarios || []).filter(function (s) { return s.req === id; }); }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (state) { fn(state.systems[ctx.sys.id]); }); }

  function scenarioGroupsFor(c, req) {
    var sources = scenariosFor(c, req.id);
    if (!sources.length) {
      sources = [
        { id: req.id + '-S1', title: 'Expected requirement flow', given: 'valid data meets the approved requirement', when: 'the requirement flow runs', then: 'the expected action completes and is recorded' },
        { id: req.id + '-S2', title: 'Invalid input handling', given: 'a required value is missing or invalid', when: 'the requirement flow runs', then: 'the action is blocked safely and the reason is recorded' }
      ];
    }
    return sources.map(function (source, scenarioIndex) {
      var scenarioId = source.id || req.id + '-SC-' + (scenarioIndex + 1);
      var runStep = source.when || 'Run the requirement flow.';
      var cases = CASE_TYPES.map(function (type, caseIndex) {
        var suffix = { positive: 'P', negative: 'N', boundary: 'B', edge: 'E' }[type.key];
        var testId = 'TC-' + scenarioId + '-' + suffix;
        var base = { id: testId, testId: testId, caseType: type.key, caseLabel: type.label };
        if (type.key === 'positive') return Object.assign(base, { title: 'Expected path', steps: [source.given, runStep].filter(Boolean), expected: source.then });
        if (type.key === 'negative') return Object.assign(base, { title: 'Invalid input', steps: ['Change a required scenario input so it is missing or invalid.', runStep], expected: 'The invalid action is blocked safely and the reason is recorded.' });
        if (type.key === 'boundary') return Object.assign(base, { title: 'Exact rule limit', steps: ['Set the relevant time, score, count, or field value exactly at its approved limit.', runStep], expected: 'The exact limit is handled correctly without an off-by-one error.' });
        return Object.assign(base, { title: 'Unusual valid input', steps: ['Use an unusual but valid variation of the scenario input.', runStep], expected: 'The variation is handled safely without losing data or bypassing the approved rule.' });
      });
      return { id: scenarioId, title: source.title || 'Scenario ' + (scenarioIndex + 1), cases: cases };
    });
  }

  function simState(ctx, kind) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-plan-stack">${R.skeleton({ kind: 'tiles', count: 4 })}${R.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'documents', boxed: true, title: kind === 'tests' ? 'No test scenarios yet' : 'No build plan yet', body: 'AIAE creates the Build plan and Test scenarios automatically after Design approval.' });
    if (ctx.sim === 'error') return R.errorState({ title: 'The plan did not load', body: 'Your work is saved. Try again.', retryAction: 'plan-retry' });
    return null;
  }

  function agentCards(ctx) {
    var R = ui(), c = C(ctx), count = (c.requirements || []).length, scenarioCount = (c.scenarios || []).length;
    var cards = [
      { key: 'plan.planning', agent: 'planning', title: 'Build plan', description: 'Creates tasks, dependencies, owners, and estimates for each requirement', result: (c.tasks || []).length + ' tasks · ' + count + ' requirements' },
      { key: 'plan.testdesign', agent: 'test-design', title: 'Test scenarios', description: 'Creates multiple scenarios per requirement, with four case types for each scenario', result: scenarioCount + ' scenarios · ' + (scenarioCount * 4) + ' cases' }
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
      ${failed ? R.banner({ tone: 'danger', title: 'One generation job stopped', body: 'Retry that job to continue.' }) : stopped ? R.banner({ tone: 'warning', title: 'Generation paused', body: 'Resume both items when you are ready.' }) : R.banner({ tone: 'ai', title: running ? 'Creating the Build plan and Test scenarios' : 'Starting the Build plan and Test scenarios', body: 'Two agents work in parallel from the approved requirements and design.' })}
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
      primaryLabel: 'Approve Build plan and Test scenarios',
      targets: [
        { value: 'plan', label: 'Build plan' },
        { value: 'tasks', label: 'Build tasks' },
        { value: 'scenarios', label: 'Test scenarios' }
      ],
      chips: [
        'Reorder build task dependencies',
        'Add task for WhatsApp sandbox prep',
        'Adjust test scenario coverage for boundary cases',
        'Update task priority and owners'
      ],
      approveConfirm: { body: 'Approval unlocks Build.', startsNext: ['Start the approved build tasks.', 'Prepare the test sandbox with sample data.'] },
      afterApprove: function (ctx) {
        ui().toast({ tone: 'success', title: 'Plan approved', text: 'Starting build tasks...' });
        setTimeout(function () {
          window.location.href = ctx.nav.href('build', { sys: ctx.sys.id, view: 'build' });
        }, 350);
      }
    });
  }

  function renderPlan(ctx) {
    if (!created(ctx)) return renderGenerate(ctx);
    var simulated = simState(ctx, 'plan'); if (simulated) return simulated;
    var R = ui(), g = gate(ctx), revise = job(ctx, 'plan.revise'), top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'Plan approved', body: 'Approved by ' + person(g.approvedBy).name + ' · Version ' + g.version + '.', actions: [{ label: 'Start build', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('build', { sys: ctx.sys.id, view: 'build' }) }] });
    else if (g.status === 'changes-requested') top = R.banner({ tone: 'ai', title: revise.status === 'running' ? 'AIAE is applying your changes' : 'Updated plan ready', body: revise.status === 'running' ? ((revise.steps[revise.stepIndex] || {}).label || 'Working') : 'Review the revised build tasks below.' });
    else if (g.status === 'invalidated') top = R.banner({ tone: 'warning', title: 'Approval cleared', body: 'An earlier stage changed. Review the build tasks again.' });
    return h`<div class="p-plan-page">
      ${top}
      ${P(ctx).changedSince ? ui().banner({ tone: 'ai', title: 'Plan updated', body: 'AIAE revised the affected tasks and test cases.', dismissAction: 'plan-seen-changes' }) : ''}
      ${buildPlanTasks(ctx)}
      ${planGateBar(ctx)}
    </div>`;
  }

  function testScenarioTiles(ctx) {
    var R = ui(), c = C(ctx);
    return h`<section data-tour="scenarios" aria-label="Test scenarios by requirement"><div class="p-plan-reqgrid">${(c.requirements || []).map(function (req) {
      var groups = scenarioGroupsFor(c, req);
      return h`<button type="button" class="p-plan-testtile" data-action="plan-open-test-cases" data-req="${req.id}">
        <span class="p-plan-reqtile__top">${R.reqChip(req.id)}${R.icon('chevron-right', { size: 18 })}</span>
        <strong>${req.title}</strong><span>${U.plural(groups.length, 'scenario')} · ${groups.length * 4} cases</span>
        <span class="p-plan-casetypes">${CASE_TYPES.map(function (type) { return h`<span data-type="${type.key}">${type.label}</span>`; })}</span>
      </button>`;
    })}</div></section>`;
  }

  function openTestRequirement(ctx, id) {
    var R = ui(), c = C(ctx), req = requirement(c, id);
    if (!req) return;
    var groups = scenarioGroupsFor(c, req);
    R.sheet.open({
      title: req.id + ' · ' + req.title,
      description: groups.length + ' test scenarios. Each scenario has Positive, Negative, Boundary, and Edge cases.',
      width: 640,
      secondary: 'Close',
      body: h`<div class="p-plan-scenarios">${groups.map(function (group, groupIndex) {
        return h`<details class="p-plan-scenario"${groupIndex === 0 ? ' open' : ''}><summary><span class="p-plan-scenario__id">${group.id}</span><strong>${group.title}</strong><span>${group.cases.length} cases ${R.icon('chevron-down', { size: 16 })}</span></summary>
          <div class="p-plan-scenario__cases">${group.cases.map(function (testCase, caseIndex) {
            return h`<details class="p-plan-case" data-type="${testCase.caseType}"${groupIndex === 0 && caseIndex === 0 ? ' open' : ''}><summary><span class="p-plan-case__labels"><span class="p-plan-case__type">${testCase.caseLabel}</span><code class="p-plan-case__id">${testCase.testId}</code></span><strong>${testCase.title}</strong>${R.icon('chevron-down', { size: 15 })}</summary>
              <div class="p-plan-case__body"><div class="p-plan-case__steps"><h4>Steps to follow</h4><ol>${testCase.steps.map(function (step) { return h`<li>${step}</li>`; })}</ol></div>
              <div class="p-plan-case__expected"><h4>Expected result</h4><p>${testCase.expected}</p></div></div></details>`;
          })}</div></details>`;
      })}</div>`
    });
  }

  function readiness(ctx) {
    var count = (C(ctx).requirements || []).length;
    return [
      { label: 'Build plan created', ok: !!P(ctx).planCreated, href: href(ctx, 'plan') },
      { label: 'Test scenarios created', ok: !!P(ctx).testsCreated, href: href(ctx, 'tests') },
      { label: 'Every requirement has scenarios with four case types (' + count + ' of ' + count + ')', ok: count > 0 }
    ];
  }

  function renderTests(ctx) {
    var simulated = simState(ctx, 'tests'); if (simulated) return simulated;
    var R = ui(), g = gate(ctx), revise = job(ctx, 'plan.revise'), top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'Plan approved', body: 'Approved by ' + person(g.approvedBy).name + ' · Version ' + g.version + '.', actions: [{ label: 'Start build', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('build', { sys: ctx.sys.id, view: 'build' }) }] });
    else if (g.status === 'changes-requested') top = R.banner({ tone: 'ai', title: revise.status === 'running' ? 'AIAE is applying your changes' : 'Updated plan ready', body: revise.status === 'running' ? ((revise.steps[revise.stepIndex] || {}).label || 'Working') : 'Open the affected requirements and review them again.' });
    else if (g.status === 'invalidated') top = R.banner({ tone: 'warning', title: 'Approval cleared', body: 'An earlier stage changed. Review the affected requirements again.' });
    return h`<div class="p-plan-tests">${top}${testScenarioTiles(ctx)}${planGateBar(ctx)}</div>`;
  }

  AIAE.page('plan', {
    stage: 'plan', requiresSystem: true, layout: 'dashboard',
    views: {
      plan: {
        title: function () { return 'Build plan'; },
        subtitle: function (ctx) { return created(ctx) ? 'Tasks to deliver the approved requirements.' : 'AIAE is creating the Build plan and Test scenarios in parallel.'; },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : 'current'; },
        render: renderPlan,
        mount: function (ctx) {
          if (AIAE.preview || created(ctx) || JOBS.some(function (key) { return job(ctx, key).status !== 'idle'; })) return;
          ctx.jobs.startGroup(ctx.sys.id, JOBS);
        }
      },
      tests: {
        title: function () { return 'Test scenarios'; },
        subtitle: function (ctx) { return 'Multiple scenarios for each approved requirement, with Positive, Negative, Boundary, and Edge cases in every scenario.'; },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : 'available'; },
        locked: function (ctx) { return ctx.sim || P(ctx).testsCreated ? null : 'Test scenarios are being generated with the Build plan.'; },
        render: renderTests,
        mount: function (ctx) {
          if (!ctx.params.req) return;
          setTimeout(function () {
            openTestRequirement(ctx, ctx.params.req);
            var url = new URL(window.location.href);
            url.searchParams.delete('req');
            history.replaceState(null, '', url.href);
          }, 0);
        }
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
            sys.plan.planCreated = false; sys.plan.testsCreated = false;
            ctx.lifecycle.setMilestone(sys, 'plan', 'planCreated', 0);
            ctx.lifecycle.setMilestone(sys, 'plan', 'testsCreated', 0);
          });
          ctx.jobs.startGroup(ctx.sys.id, JOBS);
        });
      },
      'plan-seen-changes': function (ctx) { mutate(ctx, 'Seen plan changes', function (sys) { sys.plan.changedSince = false; }); },
      'plan-open-test-cases': function (ctx, el) { openTestRequirement(ctx, el.dataset.req); },
      'plan-request-changes': function (ctx) {
        if (AIAE.shell && AIAE.shell.openAsk) {
          AIAE.shell.openAsk(true, {
            mode: 'request-changes',
            gate: 'plan',
            stage: 'plan',
            title: 'Request changes',
            topic: 'Build plan & Test scenarios',
            placeholder: 'Describe what to change in the build tasks or test scenarios…',
            initialMessage: 'What changes would you like to request for the Build plan or Test scenarios? Describe any task, dependency, scenario, or case adjustment below, or pick a suggested topic.',
            chips: [
              'Reorder build task dependencies',
              'Add task for WhatsApp sandbox prep',
              'Adjust test scenario coverage for boundary cases',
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
        window.location.href = ctx.nav.href('build', { sys: ctx.sys.id, view: 'build' });
      }, 350);
    }
  });
})();
