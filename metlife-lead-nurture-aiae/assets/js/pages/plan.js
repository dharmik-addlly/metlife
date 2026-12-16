/* Build Plan: the saved plan and its tasks. */
(function(){
  'use strict';
  var A=window.AIAE,h=A.util.html,view={sys:null,phase:'all',opened:null},JOBS=['plan.planning'];
  function reset(ctx){if(view.sys!==ctx.sys.id)view={sys:ctx.sys.id,phase:'all',opened:null};}
  function tasks(ctx){var v=A.preview?A.planModel.preview(ctx.sys):A.planModel.current(ctx.sys);return v?v.tasks:(ctx.content('plan').tasks||[]).map(function(t){return Object.assign({},t,{title:t.id==='T-02'&&/^Load (500 sample Japanese leads|sample Indian leads)$/.test(t.title)?'Load the approved ER-based test dataset':t.title,implementation:A.planModel.taskDetails(ctx.sys,t)});});}
  function phases(ctx){var list=tasks(ctx),defs=ctx.content('plan').phases||[],ids=[];list.forEach(function(t){if(!ids.includes(String(t.phase)))ids.push(String(t.phase));});return ids.map(function(id){return defs.find(function(p){return String(p.n)===id;})||{n:id,label:'Phase '+id};});}
  function description(task){if(task.implementation)return task.implementation.scope;return task.description&&task.description!=='Complete this task for the approved system.'?task.description:task.detail||'';}
  function estimate(task){return typeof task.estimate==='number'?A.util.plural(task.estimate,'hour'):task.estimate||'To estimate';}
  function taskRow(ctx, task) {
    var selected=A.shell.detailsTarget()===task.id;
    return h`<tr class="p-plan-task${selected?' is-selected':''}" data-task="${task.id}">
      <th scope="row"><code>${task.id}</code><strong>${task.title}</strong><span class="p-plan-task-description">${description(task)}</span></th>
      <td class="p-plan-table-meta"><div class="p-plan-task-reqs">${(task.reqs||[]).map(function(id){return h`<span>${id}</span>`;})}</div></td>
      <td class="p-plan-table-meta">${(task.deps||[]).length?'After '+task.deps.join(', '):'None'}</td>
      <td class="p-plan-table-meta">${estimate(task)}</td>
      <td class="p-plan-table-action">${ctx.ui.button({label:'View details',ariaLabel:'View details for '+task.id+' '+task.title,
        action:'plan-task-open',data:{task:task.id},variant:'secondary',size:'sm'})}</td>
    </tr>`;
  }
  function taskTable(ctx, list, groups, selected) {
    return h`<div class="c-table-wrap p-plan-table"><table class="c-table">
      <caption class="sr-only">Build tasks by phase</caption>
      <thead><tr><th scope="col">Task</th><th scope="col" class="p-plan-table-meta">Requirements</th>
        <th scope="col" class="p-plan-table-meta">Dependencies</th><th scope="col" class="p-plan-table-meta">Estimate</th>
        <th scope="col" class="p-plan-table-action">Actions</th></tr></thead>
      ${groups.filter(function(phase){return selected==='all'||selected===String(phase.n);}).map(function(phase){
        var rows=list.filter(function(task){return String(task.phase)===String(phase.n);});
        return h`<tbody class="p-plan-phase" data-phase="${phase.n}">
          <tr><th scope="rowgroup" colspan="5"><div class="p-plan-phase-heading">
            <span class="p-plan-phase-number">${phase.n}</span><strong>${phase.label}</strong><span>${A.util.plural(rows.length,'task')}</span>
          </div></th></tr>
          ${rows.map(function(task){return taskRow(ctx,task);})}
        </tbody>`;
      })}
    </table></div>`;
  }
  function mutate(ctx,label,fn){var result;ctx.store.commit(label,function(state){result=fn(state.systems[ctx.sys.id]);});if(result&&!result.ok)ctx.ui.toast({tone:'warning',text:result.reason});ctx.rerender();return result;}
  function generation(ctx){var job=ctx.jobs.get(ctx.sys,'plan.planning'),failed=job.status==='failed',paused=job.status==='cancelled';return h`<section class="p-plan-preparing" data-tour="agent-cards" role="status">${failed||paused?ctx.ui.icon('refresh',{size:28}):ctx.ui.spinner({ai:true})}<h2>${failed?'Plan generation stopped':paused?'Plan generation paused':'Preparing your Build Plan'}</h2><p>${failed||paused?'Retry to prepare the tasks and their delivery order.':(job.steps&&job.steps[job.stepIndex]||{}).label||'Breaking down the approved requirements into implementation tasks…'}</p>${failed||paused?ctx.ui.button({label:'Retry',action:'plan-retry',variant:'secondary'}):''}</section>`;}
  function render(ctx){
    reset(ctx);var M=A.planModel,v=!A.preview&&M.current(ctx.sys),approved=!A.preview&&M.currentApproval(ctx.sys),ready=A.preview||M.ready(ctx.sys),list=tasks(ctx),groups=phases(ctx),reqs=new Set(),hours=0;
    list.forEach(function(t){(t.reqs||[]).forEach(function(id){reqs.add(id);});hours+=parseFloat(t.estimate)||0;});
    var approvalReason=A.preview?'Open saved work to approve this plan.':!ctx.user?'Sign in to approve this plan.':M.reasons(ctx.sys)[0];
    var stale=v&&v.basis!==M.basis(ctx.sys),selected=groups.some(function(p){return String(p.n)===view.phase;})?view.phase:'all';
    if(ctx.sim==='loading')return ctx.ui.skeleton({kind:'card',count:2});
    if(ctx.sim==='error')return ctx.ui.errorState({title:'The plan did not load',body:'Your work is saved. Try again.',retryAction:'plan-retry'});
    return h`<div class="p-plan-page">
      ${!ready?h`<section class="p-plan-empty"><h2>The plan is waiting for approved inputs</h2><p>Approve the Interactive preview to prepare the Build Plan.</p></section>`:!v&&!A.preview?generation(ctx):h`
      ${stale&&!A.prototypeApprovalsOpen?h`<div class="p-plan-notice" role="status"><p>The approved inputs changed. Refresh this plan before approval.</p>${ctx.ui.button({label:'Refresh plan',action:'plan-refresh',variant:'secondary',size:'sm'})}</div>`:''}
      <div class="p-plan-summary"><span><strong>${list.length}</strong> tasks</span><span><strong>${groups.length}</strong> phases</span><span><strong>${reqs.size}</strong> requirements</span><span><strong>${hours}</strong> estimated hours</span></div>
      <section class="p-plan-work" data-tour="requirement-plan" aria-label="Build tasks"><div class="p-plan-toolbar"><h2>Build tasks</h2><label>Phase<select class="c-select" data-action="plan-phase-view" aria-label="Filter tasks by phase"><option value="all"${A.util.raw(selected==='all'?' selected':'')}>All phases</option>${groups.map(function(p){return h`<option value="${p.n}"${A.util.raw(selected===String(p.n)?' selected':'')}>${p.n}. ${p.label}</option>`;})}</select></label></div>
      ${list.length?taskTable(ctx,list,groups,selected):h`<p class="p-plan-empty">No build tasks in this plan yet.</p>`}</section>
      ${!approved?h`<footer class="p-plan-review c-review-footer" data-tour="plan-review-preview"><div class="c-review-footer__actions" data-tour="decision-bar">${ctx.ui.button({label:'Request changes',action:'plan-request-changes',variant:'secondary'})}${ctx.ui.button({label:'Approve',action:'plan-approve',variant:'approve',disabled:!!approvalReason,disabledReason:approvalReason})}</div></footer>`:''}`}</div>`;
  }
  function bullets(items,ordered){if(!items||!items.length)return '';return ordered?h`<ol class="p-plan-detail-steps c-review-detail__list">${items.map(function(item){return h`<li>${item}</li>`;})}</ol>`:h`<ul class="p-plan-detail-list c-review-detail__list">${items.map(function(item){return h`<li>${item}</li>`;})}</ul>`;}
  function openTask(ctx,id){
    var t=tasks(ctx).find(function(row){return row.id===id;});if(!t)return;
    var p=phases(ctx).find(function(p){return String(p.n)===String(t.phase);}),contract=t.contract||{},d=t.implementation||A.planModel.taskDetails(ctx.sys,t);
    var version=(A.preview?A.planModel.preview(ctx.sys):A.planModel.current(ctx.sys))||{};
    var topic=t.id+' · '+t.title;
    var recorded=t.description||'', scopeText=String(d.scope||'').replace(/\s+/g,' ').trim();
    var showRecorded=recorded && recorded!=='Complete this task for the approved system.' && recorded.replace(/\s+/g,' ').trim()!==scopeText;
    var details=h`<div class="p-plan-task-detail c-review-detail">
      <header><h3>${t.title}</h3><p>${t.id} · ${p?p.label:'Implementation task'}</p></header>
      <dl class="p-plan-task-meta c-review-detail__meta"><div><dt>Estimate</dt><dd>${estimate(t)}</dd></div><div><dt>Dependencies</dt><dd>${(t.deps||[]).join(', ')||'No dependencies'}</dd></div></dl>
      <section data-task-section="assumptions"><h3>Assumptions and inputs</h3><p>Review the project assumptions in the <a href="${ctx.nav.href('context',{sys:ctx.sys.id,view:'package'})}">Context Package</a>. The linked requirements and dependencies for this task are listed here.</p></section>
      <section data-task-section="scope"><h3>What to develop</h3><p>${d.scope}</p>${showRecorded?h`<p class="p-plan-recorded-description">${t.description}</p>`:''}</section>
      <section data-task-section="steps"><h3>How to implement</h3>${bullets(d.steps,true)}</section>
      <section data-task-section="libraries"><h3>Libraries and tools</h3><p class="p-plan-detail-note">${d.note}</p><div class="p-plan-library-table" role="region" aria-label="Libraries and tools" tabindex="0"><table><thead><tr><th scope="col">Library / tool</th><th scope="col">Use in this task</th></tr></thead><tbody>${d.libraries.map(function(l){return h`<tr><th scope="row">${l.name}<small>${l.source}</small></th><td>${l.purpose}</td></tr>`;})}</tbody></table></div></section>
      ${d.inputs&&d.inputs.length?h`<section data-task-section="inputs"><h3>Approved data inputs</h3>${bullets(d.inputs)}</section>`:''}
      <section data-task-section="code"><h3>Proposed code areas</h3>${bullets(d.codeAreas)}</section>
      ${d.interfaces&&d.interfaces.length?h`<section data-task-section="interfaces"><h3>Integration contracts</h3>${bullets(d.interfaces)}</section>`:''}
      <section data-task-section="outputs"><h3>Expected deliverables</h3>${bullets(d.outputs)}${contract.outputs?h`<p class="p-plan-recorded-description">Recorded output: ${contract.outputs}</p>`:''}</section>
      <section data-task-section="acceptance"><h3>Acceptance criteria</h3>${bullets(d.acceptance)}</section>
      <section data-task-section="requirements"><h3>Requirements</h3><div class="p-plan-task-requirements">${(t.reqs||[]).map(function(id){return ctx.ui.reqChip(id,{href:ctx.nav.href('requirements',{sys:ctx.sys.id,view:'review',req:id})});})}</div>${(d.requirements||[]).map(function(r){return h`<div class="p-plan-requirement-context"><strong>${r.id} · ${r.title}</strong>${r.statement?h`<p>${r.statement}</p>`:''}${r.acceptance?h`<p><span>Requirement acceptance:</span> ${r.acceptance}</p>`:''}</div>`;})}</section>
    </div>`;
    ctx.ui.requestChangesSheet(ctx,'plan',{
      topic:topic,targetId:t.id,version:version.id||1,
      href:ctx.nav.href('plan',{sys:ctx.sys.id,view:'plan',task:t.id}),
      detailsOpener:'[data-action="plan-task-open"][data-task="'+CSS.escape(t.id)+'"]',
      taskDetails:details,placeholder:'e.g. Remove this task because the existing integration covers it.',
      initialMessage:'What would you like to change about '+topic+'?'
    });
  }
  function mount(ctx){
    reset(ctx);
    var current=A.planModel.current(ctx.sys);
    if(!A.preview&&ctx.user&&A.planModel.ready(ctx.sys)&&current&&!A.planModel.hasTaskDetails(current)&&!view.upgrading){view.upgrading=true;setTimeout(function(){try{var active=A.ctx();if(active.pageKey==='plan'&&active.sys.id===ctx.sys.id)mutate(active,'Expand implementation task details',function(sys){return A.planModel.prepare(sys);});}finally{view.upgrading=false;}},0);return;}
    var saved=A.store.sys(ctx.sys.id);
    if(!A.preview&&ctx.user&&saved&&A.planModel.ready(saved)&&!A.planModel.current(saved)&&['idle','done'].includes(ctx.jobs.get(saved,'plan.planning').status)){
      ctx.jobs.startGroup(saved.id,JOBS);
      // An instant job can finish before the initial render can schedule an update.
      if(A.planModel.current(saved))setTimeout(function(){
        var active=A.ctx();
        if(active.pageKey==='plan'&&active.sys?.id===saved.id)A.rerender();
      },0);
    }
    if(ctx.params.task&&view.opened!==ctx.params.task&&tasks(ctx).some(function(t){return t.id===ctx.params.task;})){view.opened=ctx.params.task;openTask(ctx,ctx.params.task);}
  }
  function approve(ctx){
    if(A.preview)return;
    var result=mutate(ctx,'Approve Build Plan',function(sys){return A.planModel.finish(sys,A.planModel.options(sys));});
    if(result&&result.ok&&result.approved)ctx.ui.finishApproval(ctx,'plan');return result;
  }
  A.page('plan',{stage:'plan',requiresSystem:true,header:false,compactHead:false,coach:false,views:{plan:{
    stageDescription:function(){return 'See how approved requirements translate into build tasks, what each task depends on and how long it is expected to take.';},
    stageIntroTour:'plan-page-intro',
    headerActions:function(ctx){return !A.preview && A.planModel.currentApproval(ctx.sys) ? ctx.ui.statusChip('approved') : '';},
    render:render,mount:mount,update:mount}},defaultView:function(){return 'plan';},actions:{
    'plan-phase-view':function(ctx,el){view.phase=el.value;ctx.rerender();var select=document.querySelector('[data-action="plan-phase-view"]');if(select)select.focus();},
    'plan-task-open':function(ctx,el){openTask(ctx,el.dataset.task);},
    'plan-refresh':function(ctx){mutate(ctx,'Refresh Build Plan',function(sys){return A.planModel.prepare(sys);});},
    'plan-request-changes':function(ctx){ctx.ui.requestChangesSheet(ctx,'plan',{topic:'Build Plan',version:(A.planModel.current(ctx.sys)||{}).id||(A.preview?1:null)});},
    'plan-approve':approve,
    'gate-approve':function(ctx,el){return !el.dataset.gate||el.dataset.gate==='plan'?approve(ctx):ctx.ui.approveGate(ctx,el.dataset.gate);},
    'plan-retry':function(ctx){if(ctx.sim){ctx.nav.setView('plan',{sim:null});return;}ctx.jobs.start(ctx.sys.id,'plan.planning',{group:JOBS.join('+')});}
  }});
})();
