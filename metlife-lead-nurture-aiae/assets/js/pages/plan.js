/* AIAE Lead Nurturing — pages/plan.js. Owner: package B5.
 * The Build plan is generated here. Test and UAT cases are drafted and locked in the Data stage (flow stage 6); this page only links to the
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
  function created(ctx) { return !!AIAE.planModel.current(ctx.sys); }
  function anyRunning(ctx) { return JOBS.some(function (key) { return job(ctx, key).status === 'running'; }); }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (state) { fn(state.systems[ctx.sys.id]); }); }

  function simState(ctx, kind) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-plan-stack">${R.skeleton({ kind: 'tiles', count: 4 })}${R.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'documents', boxed: true, title: kind === 'tests' ? 'No approved test cases yet' : 'No build plan yet', body: kind === 'tests' ? 'Test and UAT cases are approved and locked in Data · Test cases before Plan begins.' : 'AIAE creates the Build plan automatically after Design approval.' });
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
    var R = ui(), c = C(ctx), version=AIAE.preview?null:AIAE.planModel.current(ctx.sys);
    return h`<section data-tour="requirement-plan" aria-label="Build plan tasks"><div class="p-plan-taskgrid">${(version?version.tasks:c.tasks || []).map(function (task) {
      return h`<article class="p-plan-task">
        <header class="p-plan-task__header"><code>${task.id}</code><h2>${task.title}</h2></header>
        <div class="p-plan-task__description"><h3>Description</h3><p>${task.description || 'Complete this task for the approved system.'}</p></div>
        <div class="p-plan-task__detail"><h3>Details</h3><p>${task.detail}</p></div>
        <dl class="p-plan-contract"><div><dt>Owner</dt><dd>${typeof task.owner==='object'?task.owner.id:task.owner}</dd></div><div><dt>Estimate</dt><dd>${task.estimate}${typeof task.estimate==='number'?' hours':''}</dd></div><div><dt>Depends on</dt><dd>${(task.deps||[]).join(', ')||'No dependencies'}</dd></div>${(task.contract?['files','baseline','interfaces','outputs','checks','reviews','testIds']:[]).map(function(k){var value=task.contract&&task.contract[k];return h`<div><dt>${{files:'Permitted files',baseline:'File baseline',interfaces:'Interface references',outputs:'Expected outputs',checks:'Development checks',reviews:'Selected reviews',testIds:'Approved cases'}[k]}</dt><dd>${Array.isArray(value)?value.join(', ')||'Decision needed':value||'Decision needed'}</dd></div>`;})}</dl>
        ${!AIAE.preview?R.button({label:'Review task contract',action:'plan-task-edit',data:{id:task.id},variant:'secondary',size:'sm'}):''}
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
      approveConfirm: { body: 'Approval opens Build readiness. The test cases stay locked; a changed test needs QA approval in Data · Test cases.', startsNext: ['Review Build readiness and required access.', 'Coding waits for the remaining preview and access checks.'] }
    });
  }

  function renderPlan(ctx) {
    if(AIAE.preview)return h`<div class="p-plan-page">${ui().banner({tone:'info',title:'Reference plan · read only',body:'Illustrative tasks only. No current saved Design or Plan approval is supplied.'})}${buildPlanTasks(ctx)}</div>`;
    if (!AIAE.planModel.ready(ctx.sys)) return ui().banner({tone:'warning',title:'Plan preparation is on hold',body:'Complete the current Design sign-off and approved test cases first.',actions:[{label:'Review Design',href:ctx.nav.href('design',{sys:ctx.sys.id,view:'prototype'})}]});
    if (!created(ctx)) return renderGenerate(ctx);
    var simulated = simState(ctx, 'plan'); if (simulated) return simulated;
    var R = ui(), g = gate(ctx), revise = job(ctx, 'plan.revise'), top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'Plan approved', body: 'Approved by ' + person(g.approvedBy).name + ' · Version ' + g.version + '.', actions: [{ label: 'Continue to Build', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(ctx.sys, 'build') }] });
    else if (g.status === 'changes-requested') top = R.banner({ tone: 'ai', title: revise.status === 'running' ? 'AIAE is applying your changes' : 'Updated plan ready', body: revise.status === 'running' ? ((revise.steps[revise.stepIndex] || {}).label || 'Working') : 'Review the revised build tasks below.' });
    else if (g.status === 'invalidated') top = R.banner({ tone: 'warning', title: 'Approval cleared', body: 'An earlier stage changed. Review the build tasks again.' });
    return h`<div class="p-plan-page">
      ${top}
      <section class="p-plan-contract-header"><h2>Plan version ${AIAE.planModel.current(ctx.sys).id}</h2><p>Local review contracts · no build or development checks run here.</p>${R.button({label:'Refresh approved inputs',action:'plan-refresh',variant:'secondary'})}${R.button({label:'Version history',action:'plan-history',variant:'secondary'})}<p>${AIAE.planModel.reasons(ctx.sys).length} review items remain. ${AIAE.planModel.reasons(ctx.sys)[0]||'Ready for the configured reviewer.'}</p></section>
      ${P(ctx).changedSince ? ui().banner({ tone: 'ai', title: 'Plan updated', body: 'AIAE revised the affected tasks. The locked test cases were not changed.', dismissAction: 'plan-seen-changes' }) : ''}
      ${buildPlanTasks(ctx)}
      ${planGateBar(ctx)}
    </div>`;
  }

  /* v2.2 02a: the cases are approved and locked in Data · Test cases. This view only summarises them and links back. */
  function casesHref(ctx, extra) { return ctx.nav.href('data', Object.assign({ sys: ctx.sys.id, view: 'cases' }, extra || {})); }
  function casesLocked(ctx) { return AIAE.requirementsModel && AIAE.requirementsModel.casesLocked(ctx.sys); }

  function readiness(ctx) {
    var RM = AIAE.requirementsModel;
    return AIAE.planModel.reasons(ctx.sys).map(function(reason){return {label:reason,ok:false};}).concat([{label:'Current task contracts reviewed',ok:AIAE.planModel.reasons(ctx.sys).length===0}]);
  }

  function lockedCasesSummary(ctx) {
    var R = ui(), RM = AIAE.requirementsModel, locked = casesLocked(ctx), n = RM.caseCounts(ctx.sys);
    var banner = locked
      ? R.banner({ tone: 'success', title: 'Approved test cases (locked)', body: n.cases + ' cases across ' + U.plural(n.requirements, 'requirement') + '. Tasks link to these cases. A changed test needs QA approval and renewed evidence in Data · Test cases.', actions: [{ label: 'View in Data · Test cases', variant: 'secondary', iconRight: 'arrow-right', href: casesHref(ctx) }] })
      : R.banner({ tone: 'warning', title: 'The test cases are not locked yet', body: 'The QA Lead approves and locks them in Data · Test cases. This plan links to the locked set.', actions: [{ label: 'Open the test cases', variant: 'secondary', iconRight: 'arrow-right', href: casesHref(ctx) }] });
    var rows = RM.caseRequirements(ctx.sys).map(function (req) {
      var groups = RM.caseGroups(ctx.sys, req);
      var tasks = ((AIAE.planModel.current(ctx.sys)||{}).tasks || []).filter(function (t) { return (t.reqs || []).indexOf(req.id) !== -1; }).length;
      return h`<a class="p-plan-testtile" href="${casesHref(ctx, { req: req.id })}">
        <span class="p-plan-reqtile__top">${R.reqChip(req.id)}${R.icon(locked ? 'lock' : 'chevron-right', { size: 16 })}</span>
        <strong>${req.title}</strong><span>${U.plural(groups.length, 'scenario')} · ${groups.length * RM.CASE_TYPES.length} cases · ${U.plural(tasks, 'task')}</span>
      </a>`;
    });
    return h`${banner}<section data-tour="scenarios" aria-label="Approved test cases by requirement"><div class="p-plan-reqgrid">${rows}</div></section>`;
  }

  function renderTests(ctx) {
    if(AIAE.preview){var groups=AIAE.requirementsModel.draftCaseGroups(ctx.sys),count=groups.reduce(function(n,g){return n+AIAE.requirementsModel.caseItems({groups:[g]}).length;},0);return h`<div class="p-plan-tests" data-tour="scenarios"><section class="p-plan-contract-header"><h2>Test-case coverage</h2><p>Explore ${count} reference case proposals across ${groups.length} requirements. Expected results are reviewed and locked in Data · Test cases; no saved approval is supplied in this tour.</p></section><section class="p-plan-contract-header" data-tour="plan-review-preview"><h2>Review the Build plan</h2><p>The configured reviewer checks task boundaries, dependencies, planned development checks and links to the approved cases before approving this exact Plan version. Case approval stays in Data · Test cases.</p>${ui().button({label:'Approve the Build plan',variant:'primary',icon:'check',disabled:true,disabledReason:'Read-only tour preview. Return to saved work to record approval.'})}<span>Read-only preview · no approval recorded</span></section><section aria-label="Reference test cases by requirement"><div class="p-plan-reqgrid">${groups.map(function(g){var tasks=(C(ctx).tasks||[]).filter(function(t){return (t.reqs||[]).indexOf(g.reqId)>=0;});return h`<a class="p-plan-testtile" href="${casesHref(ctx,{req:g.reqId})}"><span class="p-plan-reqtile__top">${ui().reqChip(g.reqId)}${ui().icon('arrow-right',{size:16})}</span><strong>${g.reqTitle}</strong><span>${g.scenarios.length} scenarios · ${AIAE.requirementsModel.caseItems({groups:[g]}).length} reference cases · ${tasks.length} proposed tasks</span><small>View inputs and expected results</small></a>`;})}</div></section></div>`;}

    var simulated = simState(ctx, 'tests'); if (simulated) return simulated;
    var R = ui(), g = gate(ctx), revise = job(ctx, 'plan.revise'), top = '';
    if (g.status === 'approved') top = R.banner({ tone: 'success', title: 'Plan approved', body: 'Approved by ' + person(g.approvedBy).name + ' · Version ' + g.version + '.', actions: [{ label: 'Continue to Build', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(ctx.sys, 'build') }] });
    else if (g.status === 'changes-requested') top = R.banner({ tone: 'ai', title: revise.status === 'running' ? 'AIAE is applying your changes' : 'Updated plan ready', body: revise.status === 'running' ? ((revise.steps[revise.stepIndex] || {}).label || 'Working') : 'Review the revised build tasks.' });
    else if (g.status === 'invalidated') top = R.banner({ tone: 'warning', title: 'Approval cleared', body: 'An earlier stage changed. Review the plan again.' });
    return h`<div class="p-plan-tests">${top}${lockedCasesSummary(ctx)}${planGateBar(ctx)}</div>`;
  }

  function approvePlan(ctx){var options=AIAE.planModel.options(ctx.sys);return ui().confirm({title:'Approve Plan v'+options.version,body:'Approve these exact task contracts and current inputs. This opens Build readiness; it does not start coding.',confirmLabel:'Approve Plan'}).then(function(ok){if(!ok)return;var result;mutate(ctx,'Approve exact Plan version',function(sys){result=AIAE.planModel.finish(sys,options);});ui().toast({tone:result.ok?'success':'warning',text:result.ok?'Plan approved. Continue to Build when ready.':result.reason});ctx.rerender();});}
  function editTask(ctx,id){var M=AIAE.planModel,v=M.current(ctx.sys),task=v&&v.tasks.find(function(t){return t.id===id;});if(!task)return;var opts=M.options(ctx.sys),c=task.contract||{},fields=[['owner','Owner',task.owner],['estimate','Estimate in hours',task.estimate],['deps','Dependencies (comma-separated task IDs)',task.deps],['files','Permitted files (comma-separated relative paths)',c.files],['baseline','File baseline / commit reference (or explicitly new files)',c.baseline],['interfaces','Interface references or explicit no-interface reason',c.interfaces],['outputs','Expected outputs',c.outputs],['checks','Development checks to run',c.checks],['reviews','Selected reviews and responsible roles',c.reviews],['testIds','Approved case IDs (comma-separated)',c.testIds]];
    ui().sheet.open({title:'Review '+id,description:'Record explicit boundaries. Missing decisions hold approval; checks are planned, not executed.',body:h`<div class="p-plan-stack">${fields.map(function(f){return h`<label>${f[1]}<input class="c-input" name="${f[0]}" value="${Array.isArray(f[2])?f[2].join(', '):f[2]||''}"></label>`;})}<p>Available cases: ${M.caseIds(ctx.sys,task.reqs).join(', ')||'None'}</p></div>`,primary:{label:'Save new Plan version'},secondary:'Cancel',onPrimary:function(data,dialog){var patch={};fields.forEach(function(f){patch[f[0]]=dialog.querySelector('[name="'+f[0]+'"]').value.trim();});['deps','files','testIds'].forEach(function(k){patch[k]=patch[k].split(',').map(function(x){return x.trim();}).filter(Boolean);});var result;mutate(ctx,'Review task contract',function(sys){result=M.save(sys,id,patch,opts);});if(!result.ok){ui().toast({tone:'warning',text:result.reason});return false;}ctx.rerender();return true;}});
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
          if (AIAE.preview || !AIAE.planModel.ready(ctx.sys) || created(ctx) || JOBS.some(function (key) { return job(ctx, key).status !== 'idle'; })) return;
          ctx.jobs.startGroup(ctx.sys.id, JOBS);
        }
      },
      tests: {
        title: function () { return 'Approved test cases'; },
        subtitle: function () { return AIAE.preview?'Explore case coverage and the Plan review decision.':'The test and UAT cases approved and locked in Data · Test cases. Plan links to them and never changes them.'; },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : 'available'; },
        render: renderTests
      }
    },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'plan'); },
    actions: {
      'plan-refresh':function(ctx){mutate(ctx,'Refresh Plan inputs',function(sys){var r=AIAE.planModel.prepare(sys);if(!r.ok)ui().toast({tone:'warning',text:r.reason});});ctx.rerender();},
      'plan-task-edit':function(ctx,el){editTask(ctx,el.dataset.id);},
      'plan-history':function(ctx){ui().sheet.open({title:'Plan version history',body:h`<div class="p-plan-stack">${(P(ctx).versions||[]).slice().reverse().map(function(v){return h`<section><h3>Plan v${v.id}</h3><p>${new Date(v.at).toISOString()} · ${v.tasks.length} task contracts</p><pre class="p-plan-snapshot">${JSON.stringify(v,null,2)}</pre></section>`;})}</div>`,secondary:'Close'});},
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
      'plan-request-changes':function(ctx){ui().toast({tone:'info',text:'Use Review task contract on the affected task. Saving creates a new Plan version and clears downstream approval.'});},
      'plan-approve': function (ctx) {
        return approvePlan(ctx);
      },
      'gate-approve': function (ctx, el) {
        var gk = (el && el.getAttribute && el.getAttribute('data-gate')) || 'plan';
        if(gk==='plan')return approvePlan(ctx);
        return ui().approveGate(ctx, gk);
      }
    }
  });

})();
