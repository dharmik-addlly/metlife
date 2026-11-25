/* AIAE Lead Nurturing — pages/plan.js. Owner: package B5.
 * The Build plan is generated here. Test and UAT cases are drafted and locked in the Data stage (flow stage 6); this page only links to the
 * approved, locked set (view `tests`) and never writes or revises it. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var JOBS = ['plan.planning'];
  var viewState = { system: null, tab: 'tasks', phase: null };
  function planTasks(ctx) { var version = !AIAE.preview && AIAE.planModel.current(ctx.sys); return version ? version.tasks : C(ctx).tasks || []; }
  function phasesFor(ctx) { var tasks = planTasks(ctx); return (C(ctx).phases || []).filter(function(phase) { return tasks.some(function(task) { return String(task.phase) === String(phase.n); }); }); }
  function ownerLabel(task) { var id = typeof task.owner === 'object' ? task.owner.id : task.owner; var known = AIAE.person(id); return known ? known.name : id || 'Not recorded'; }
  function estimateLabel(task) { return task.estimate === undefined || task.estimate === null ? 'Not recorded' : task.estimate + (typeof task.estimate === 'number' ? ' hours' : ''); }
  function resetView(ctx) { if (viewState.system !== ctx.sys.id) { viewState = { system: ctx.sys.id, tab: 'tasks', phase: null }; } }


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

  function planCover(ctx, tests, rows) {
    var tasks = planTasks(ctx), phases = phasesFor(ctx), version = !AIAE.preview && AIAE.planModel.current(ctx.sys);
    var reqs = []; tasks.forEach(function(task) { (task.reqs || []).forEach(function(id) { if (reqs.indexOf(id) < 0) reqs.push(id); }); });
    var counts = tests ? [{label:'Requirements',value:rows.length},{label:'Scenarios',value:rows.reduce(function(n,row){return n+row.scenarios;},0)},{label:'Cases',value:rows.reduce(function(n,row){return n+row.cases;},0)}]
      : [{label:'Tasks',value:tasks.length},{label:'Requirements',value:reqs.length},{label:'Phases',value:phases.length},{label:'Estimate',value:version ? tasks.reduce(function(n,task){return n+(Number(task.estimate)||0);},0)+' hours' : C(ctx).estimateDays+' days'}];
    return h`<header class="p-plan-cover" data-tour="plan-page-intro"><div><h2>${tests ? 'Test scenarios' : 'Build plan'}<span class="p-plan-status">${AIAE.preview ? 'Version 1 · For review' : version ? 'Version '+version.id+' · '+(AIAE.planModel.currentApproval(ctx.sys)?'Approved':'For review') : 'For review'}</span></h2><p>${tests ? 'Review scenario coverage for each requirement and its link to planned work. Expected results are reviewed in Data · Test cases.' : 'Tasks to deliver the approved requirements. Every task names the requirements it answers and the scenarios that check it.'}</p></div><dl>${counts.map(function(stat){return h`<div><dt>${stat.label}</dt><dd>${stat.value}</dd></div>`;})}</dl></header>`;
  }
  function buildPlanTasks(ctx) {
    var R = ui(), c = C(ctx), tasks = planTasks(ctx), phases = phasesFor(ctx);
    var selected = phases.some(function(phase){return String(phase.n)===viewState.phase;}) ? viewState.phase : String(phases[0] && phases[0].n);
    return h`<section class="p-plan-task-section" data-tour="requirement-plan" aria-label="Build plan tasks"><div class="p-plan-section-head"><div><h3>Tasks by phase</h3><p>Select a phase, then expand a task to review its requirements, dependencies and implementation details.</p></div><span>${tasks.length} tasks · ${phases.length} phases</span></div>
      <div class="p-plan-phases" role="group" aria-label="Select build phase">${phases.map(function(phase){return h`<button type="button" data-action="plan-phase-view" data-phase="${phase.n}" aria-pressed="${String(selected===String(phase.n))}">Phase ${phase.n}<span>${tasks.filter(function(task){return String(task.phase)===String(phase.n);}).length}</span></button>`;})}</div>
      ${phases.map(function(phase){return h`<section class="p-plan-phase" data-phase="${phase.n}"${U.raw(selected!==String(phase.n)?' hidden':'')}><header><h4>Phase ${phase.n} · ${phase.label}</h4><span>${tasks.filter(function(task){return String(task.phase)===String(phase.n);}).length} tasks</span></header><div class="p-plan-taskgrid">${tasks.filter(function(task){return String(task.phase)===String(phase.n);}).map(function(task){return h`<details class="p-plan-task" data-task="${task.id}"><summary><code>${task.id}</code><div><h3>${task.title}</h3><p>${ownerLabel(task)} · ${estimateLabel(task)} · ${(task.reqs||[]).join(', ')}</p></div>${R.icon('chevron-down',{size:16})}</summary><div class="p-plan-task-body">
        <p class="p-plan-task-phase">Phase ${phase.n} · ${phase.label}</p><div class="p-plan-task__description"><h4>Description</h4><p>${task.description || 'Complete this task for the approved system.'}</p></div><div class="p-plan-task__detail"><h4>Details</h4><p>${task.detail}</p></div>
        <dl class="p-plan-contract"><div><dt>Owner</dt><dd>${ownerLabel(task)}</dd></div><div><dt>Estimate</dt><dd>${estimateLabel(task)}</dd></div><div><dt>Depends on</dt><dd>${(task.deps||[]).join(', ')||'No dependencies'}</dd></div>${(task.contract?['files','baseline','interfaces','outputs','checks','reviews','testIds']:[]).map(function(k){var value=task.contract[k];return h`<div><dt>${{files:'Permitted files',baseline:'File baseline',interfaces:'Interface references',outputs:'Expected outputs',checks:'Development checks',reviews:'Selected reviews',testIds:'Approved cases'}[k]}</dt><dd>${Array.isArray(value)?value.join(', ')||'Decision needed':value||'Decision needed'}</dd></div>`;})}</dl>
        ${!AIAE.preview?R.button({label:'Review task contract',action:'plan-task-edit',data:{id:task.id},variant:'secondary',size:'sm'}):''}<footer class="p-plan-task__requirements" aria-label="Related requirements">${(task.reqs||[]).map(function(id){return R.reqChip(id);})}<span>${(task.scenarios||[]).length} scenario references</span></footer></div></details>`;})}</div></section>`;})}
    </section>`;
  }
  function dependencies(ctx) {
    return h`<section class="p-plan-tab-section" data-tour="plan-dependencies"><h3>Task execution order</h3><p>Review the tasks that must finish before each task can start. These are planned dependencies, not execution results.</p><ol class="p-plan-dependency-list">${planTasks(ctx).map(function(task){return h`<li><code>${task.id}</code><strong>${task.title}</strong><span>${(task.deps||[]).length ? 'Waits on '+task.deps.join(', ') : 'No task dependencies'}</span></li>`;})}</ol><div class="p-plan-external"><h4>External enablers</h4><p>Access and environment prerequisites are confirmed through MetLife’s support process before the affected work can start.</p></div></section>`;
  }
  function risks(ctx) {
    var reasons = AIAE.preview ? [] : AIAE.planModel.reasons(ctx.sys);
    return h`<section class="p-plan-tab-section p-plan-risk-columns" data-tour="plan-risks"><div><h3>Risks &amp; review considerations</h3><p>Confirm these points before the planned work proceeds.</p><ul>${(reasons.length?reasons:C(ctx).whatToCheck||[]).map(function(line){return h`<li>${line}</li>`;})}</ul></div><div><h3>Led by MetLife, not estimated here</h3><p>Technical access, deployment approvals and formal acceptance remain with MetLife.</p><ul>${(C(ctx).phases||[]).filter(function(phase){return phase.owner==='human';}).map(function(phase){return h`<li><strong>${phase.label}</strong><span>${phase.summary}</span></li>`;})}</ul><p class="p-plan-muted">Task estimates are planning assumptions. Approval of the Plan does not grant access or start coding.</p></div></section>`;
  }
  function planDocument(ctx) {
    resetView(ctx);
    var requested = ctx.params.tab, tab = requested === 'dependencies' || requested === 'risks' ? requested : viewState.tab;
    return h`<article class="p-plan-document">${planCover(ctx,false)}<div class="p-plan-inputs"><span>Built from</span>${(C(ctx).inputs||[]).map(function(input){return h`<a href="${ctx.nav.href(input.page,{sys:ctx.sys.id,view:input.view})}">${input.label}</a>`;})}</div>
      <div class="p-plan-view-tabs" role="tablist" aria-label="Build plan views">${[['tasks','Build tasks'],['dependencies','Dependencies'],['risks','Risks & scope']].map(function(item){return h`<button type="button" role="tab" id="plan-tab-${item[0]}" aria-controls="plan-panel-${item[0]}" aria-selected="${String(tab===item[0])}" data-action="plan-tab-view" data-tab="${item[0]}">${item[1]}</button>`;})}</div>
      <div role="tabpanel" id="plan-panel-tasks" aria-labelledby="plan-tab-tasks"${U.raw(tab!=='tasks'?' hidden':'')}>${buildPlanTasks(ctx)}</div><div role="tabpanel" id="plan-panel-dependencies" aria-labelledby="plan-tab-dependencies"${U.raw(tab!=='dependencies'?' hidden':'')}>${dependencies(ctx)}</div><div role="tabpanel" id="plan-panel-risks" aria-labelledby="plan-tab-risks"${U.raw(tab!=='risks'?' hidden':'')}>${risks(ctx)}</div>${planReview(ctx)}</article>`;
  }
  function planReview(ctx) {
    if (!AIAE.preview) return h`<section class="p-plan-review" data-tour="plan-review-preview">${planGateBar(ctx)}</section>`;
    return ui().signoffGate(ctx, {
      id:'plan-signoff', tour:'plan-review-preview', code:'G7 · plan', title:'Approve the Build plan', approvedTitle:'Build plan approved', version:1,
      intro:'The assigned approvers review the tasks, scenarios and delivery scope. Every named person approves the same Plan version before Build proceeds.',
      covers:['Build tasks, owners and estimates','Dependencies and delivery risks','Requirement and scenario coverage','Boundaries for implementation and development checks'],
      checks:[{met:planTasks(ctx).length>0,label:'Build plan tasks are available'},{met:true,label:'Test scenarios are prepared'},{met:true,label:'Requirements have linked tasks and scenarios'}],
      signers:[{id:'business-owner',role:'Business Owner',personId:AIAE.model.stageApprovers(ctx.sys, 'plan').businessOwner,note:'Confirms the scope and business outcomes'},{id:'technical-owner',role:'Technical Owner',personId:AIAE.model.stageApprovers(ctx.sys, 'plan').techLead,note:'Confirms the task boundaries and delivery approach'}],
      requestHint:'Request changes if tasks, dependencies or coverage need revision.',continueHref:ctx.nav.stageHref(ctx.sys,'build'),continueLabel:'Continue to Build'
    });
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
    if(AIAE.preview)return h`<div class="p-plan-page">${planDocument(ctx)}</div>`;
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
      ${planDocument(ctx)}
    </div>`;
  }

  /* v2.2 02a: the cases are approved and locked in Data · Test cases. This view only summarises them and links back. */
  function casesHref(ctx, extra) { return ctx.nav.href('data', Object.assign({ sys: ctx.sys.id, view: 'cases' }, extra || {})); }
  function casesLocked(ctx) { return AIAE.requirementsModel && AIAE.requirementsModel.casesLocked(ctx.sys); }

  function readiness(ctx) {
    var RM = AIAE.requirementsModel;
    return AIAE.planModel.reasons(ctx.sys).map(function(reason){return {label:reason,ok:false};}).concat([{label:'Current task contracts reviewed',ok:AIAE.planModel.reasons(ctx.sys).length===0}]);
  }

  function caseRows(ctx) {
    var RM=AIAE.requirementsModel, tasks=planTasks(ctx);
    if(AIAE.preview)return RM.draftCaseGroups(ctx.sys).map(function(group){return {id:group.reqId,title:group.reqTitle,scenarios:group.scenarios.length,cases:RM.caseItems({groups:[group]}).length,tasks:tasks.filter(function(task){return (task.reqs||[]).indexOf(group.reqId)>=0;}).length};});
    return RM.caseRequirements(ctx.sys).map(function(req){var groups=RM.caseGroups(ctx.sys,req);return {id:req.id,title:req.title,scenarios:groups.length,cases:groups.reduce(function(n,group){return n+(group.cases||[]).length;},0),tasks:tasks.filter(function(task){return (task.reqs||[]).indexOf(req.id)>=0;}).length};});
  }
  function scenarioTiles(ctx, rows) {
    return h`<section data-tour="scenarios" aria-label="Test cases by requirement"><header class="p-plan-case-heading"><h3>Scenarios by requirement</h3><p>Open a requirement to read its scenarios and expected results in Data · Test cases.</p></header><div class="p-plan-reqgrid">${rows.map(function(row){return h`<a class="p-plan-testtile" href="${casesHref(ctx,{req:row.id})}"><span class="p-plan-reqtile__top">${ui().reqChip(row.id)}${ui().icon('chevron-right',{size:16})}</span><strong>${row.title}</strong><span>${row.scenarios} scenarios · ${row.cases} ${'cases'} · ${row.tasks} ${AIAE.preview?'proposed tasks':'tasks'}</span><span class="p-plan-casetypes">${AIAE.requirementsModel.CASE_TYPES.map(function(type){return h`<span data-type="${type.key}">${type.label}</span>`;})}</span></a>`;})}</div></section>`;
  }
  function renderTests(ctx) {
    var simulated=simState(ctx,'tests'); if(simulated)return simulated;
    var rows=caseRows(ctx), locked=!AIAE.preview && casesLocked(ctx), g=gate(ctx), top='';
    if(!AIAE.preview && g.status==='approved')top=ui().banner({tone:'success',title:'Plan approved',body:'Approved by '+person(g.approvedBy).name+' · Version '+g.version+'.',actions:[{label:'Continue to Build',variant:'primary',href:ctx.nav.stageHref(ctx.sys,'build')}]});
    else if(!AIAE.preview && g.status==='invalidated')top=ui().banner({tone:'warning',title:'Approval cleared',body:'An earlier stage changed. Review the Plan again.'});
    return h`<div class="p-plan-tests">${top}<article class="p-plan-document">${planCover(ctx,true,rows)}<div class="p-plan-case-basis">${ui().icon(locked?'lock':'info',{size:17})}<p>${AIAE.preview ? 'Test cases and expected results are reviewed in Data · Test cases. This Plan links them to the implementation tasks.' : locked ? 'Current test cases are approved and locked in Data · Test cases. Plan links to them without changing expected results.' : 'Cases still need their current review and approval in Data · Test cases before Plan can be approved.'}</p><a href="${casesHref(ctx)}">View in Data · Test cases</a></div>${scenarioTiles(ctx,rows)}${planReview(ctx)}</article></div>`;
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
        subtitle: function (ctx) { return AIAE.preview ? 'Review the proposed tasks, dependencies and scope before the Plan decision.' : created(ctx) ? 'Tasks to deliver the approved requirements, linked to the locked test cases.' : 'AIAE is creating the Build plan from the approved requirements and design.'; },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : 'current'; },
        render: renderPlan,
        mount: function (ctx) {
          if (AIAE.preview || !AIAE.planModel.ready(ctx.sys) || created(ctx) || JOBS.some(function (key) { return job(ctx, key).status !== 'idle'; })) return;
          ctx.jobs.startGroup(ctx.sys.id, JOBS);
        }
      },
      tests: {
        title: function () { return 'Test scenarios'; },
        subtitle: function () { return AIAE.preview?'Explore case coverage and the Plan review decision.':'The test and UAT cases approved and locked in Data · Test cases. Plan links to them and never changes them.'; },
        status: function (ctx) { return gate(ctx).status === 'approved' ? 'done' : 'available'; },
        render: renderTests
      }
    },
    defaultView: function (ctx) { return ctx.nav.bestView(ctx.sys, 'plan'); },
    actions: {
      'plan-tab-view':function(ctx,el){viewState.tab=el.dataset.tab;ctx.nav.setView('plan',{tab:el.dataset.tab==='tasks'?null:el.dataset.tab});},
      'plan-phase-view':function(ctx,el){viewState.phase=el.dataset.phase;ctx.rerender();var button=document.querySelector('.p-plan-phases [data-phase="'+viewState.phase+'"]');if(button)button.focus();},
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
