/* Task progress is driven by actual browser-prototype assertions, never by timers. */
(function(){
 'use strict';var A=window.AIAE,h=A.util.html,B=A.deliveryBuild,preparing=null,preparationErrors={};
 function preparationKey(ctx){return B.basis(ctx.sys)+':'+ctx.session.userId+':'+ctx.session.signedIn;}
 function preparationError(ctx){var error=preparationErrors[ctx.sys.id];return error&&error.key===preparationKey(ctx)?error.reason:null;}
 function rememberError(ctx,reason){preparationErrors[ctx.sys.id]={key:preparationKey(ctx),reason:reason};}
 function signedIn(ctx){return !!(ctx.user&&ctx.session.signedIn);}
 function displayedTasks(ctx){
  var run=B.current(ctx.sys);
  if(run||!A.preview)return run;
  var plan=A.planModel.current(ctx.sys)||A.content(ctx.sys,'plan');
  return {tasks:(plan.tasks||[]).map(function(task){
   return {id:task.id,title:task.title,reqs:task.reqs||[],deps:task.deps||[],status:'not-started',checks:[]};
  })};
 }
 function render(ctx){var r=displayedTasks(ctx);var done=r?r.tasks.filter(function(t){return B.passed(t,r);}).length:0,total=r?r.tasks.length:0,running=B.active(ctx.sys),ready=B.ready(ctx.sys)||A.preview,error=preparationError(ctx);return h`<div class="delivery-page"><header class="delivery-heading" data-tour="build-page-intro"><div><h1 id="s-page-title">Build</h1></div><div class="delivery-actions">${ctx.ui.button({label:'Browse all code',tour:'build-code-browser',icon:'code',action:'build-code-open',variant:'secondary'})}${r&&!B.complete(ctx.sys)&&ready&&signedIn(ctx)&&!A.preview?ctx.ui.button({label:running?'Stop':r.startedAt?'Retry unfinished tasks':'Build all tasks',action:running?'build-stop':'build-run',variant:'primary'}):''}</div></header>
 ${!ready?h`<section class="delivery-empty"><h2>Approve the current Implementation Plan</h2><p>Build uses the approved plan, interactive preview and ER-based test dataset.</p>${ctx.ui.button({label:'Review plan',href:ctx.nav.href('plan',{sys:ctx.sys.id,view:'plan'}),variant:'primary'})}</section>`:!r?(!signedIn(ctx)?h`<section class="delivery-empty" role="alert"><h2>Sign in to start Build</h2><p>Your saved approvals are available. Sign in again to prepare and run the tasks.</p>${ctx.ui.button({label:'Sign in',href:ctx.nav.href('index',{view:'sign-in'}),variant:'primary'})}</section>`:error?h`<section class="delivery-empty" role="alert"><h2>Tasks could not be prepared</h2><p>${error}</p>${ctx.ui.button({label:'Retry preparation',action:'build-prepare-retry',variant:'primary'})}</section>`:h`<section class="delivery-empty" role="status"><span class="c-spinner"></span><h2>Preparing your tasks</h2></section>`):h`
 ${error?ctx.ui.banner({tone:'warning',title:'Build could not start',body:error}):''}
 <section class="delivery-progress" aria-label="Build progress">${A.preview?h`<p class="delivery-demo-note">Sample tour state · Task progress illustrates local checks and is not saved build evidence.</p>`:''}<div><strong>${done} / ${total}</strong><span>tasks completed</span><span class="delivery-scope">Local prototype checks</span></div><progress aria-label="Completed implementation tasks" max="${total||1}" value="${done}">${done} of ${total}</progress><p>Each task must pass its own checks before Application Testing begins. Independent tasks run in parallel. Tasks with dependencies wait for them to pass.</p></section>
 <section class="delivery-task-list" data-tour="task-timeline" aria-label="Implementation tasks">${B.featureGroups(ctx.sys,r.tasks,function(t){return t.reqs;}).map(function(group){return h`<details open class="delivery-feature" data-feature="${group.id}"><summary><strong>${group.title}</strong><span>${A.util.plural(group.items.length,'task')}</span></summary>${group.items.map(function(t){var complete=B.passed(t,r),started=t.status!=='not-started',failed=t.checks.filter(function(c){return c.status!=='passed';}).length,passed=t.checks.length-failed,canRun=t.deps.every(function(dep){return r.tasks.some(function(row){return row.id===dep&&B.passed(row,r);});});return h`<article class="delivery-task" data-task="${t.id}"><div class="delivery-task-main"><code>${t.id}</code><h2 title="${t.title}">${t.title}</h2><p>${(t.reqs||[]).map(function(id){return h`<a href="${ctx.nav.href('requirements',{sys:ctx.sys.id,view:'review',req:id})}">${id}</a> `;})}${t.deps.length?' · After '+t.deps.join(', '):''}</p></div><div class="delivery-task-state"><span class="delivery-status" data-status="${complete?'completed':started?'in-progress':'not-started'}">${complete?ctx.ui.icon('check-circle',{size:15}):running&&started&&!t.finishedAt?ctx.ui.spinner():''}${complete?'Completed':started?'In progress':'Not started'}</span><button type="button" class="delivery-check-link" aria-label="View checks for ${t.id}" data-action="build-checks-open" data-id="${t.id}">${t.checks.length?passed+' / '+t.checks.length+' task checks passed':'Task checks not run'}</button>${t.error?h`<small class="delivery-error">${t.error}</small>`:''}</div><div class="delivery-task-actions">${ctx.ui.button({icon:'code',label:'View code',ariaLabel:'View code for '+t.id,variant:'tertiary',size:'sm',action:'build-code-open',data:{id:t.id}})}${!complete&&!A.preview&&signedIn(ctx)&&!running&&canRun?ctx.ui.button({label:started?'Retry':'Build',action:'build-run',data:{id:t.id},variant:'secondary',size:'sm'}):''}</div></article>`;})}</details>`;})}</section>
 ${B.complete(ctx.sys)?h`<footer class="delivery-next"><div><strong>All task checks passed</strong><p>Run the final application regression and prepare the evidence and handover pack.</p></div>${ctx.ui.button({label:'Application Testing & Handover',href:ctx.nav.href('test',{sys:ctx.sys.id,view:'final'}),variant:'primary',iconRight:'arrow-right'})}</footer>`:''}`}</div>`;}
 async function launch(ctx,id){
  try{var result=await B.start(ctx.sys,id);if(!result.ok){rememberError(ctx,result.reason||'The task checks could not start. Retry Build.');ctx.ui.toast({tone:'warning',text:result.reason});ctx.rerender();}else if(!result.cancelled&&A.ctx().pageKey==='build'&&B.complete(A.store.sys(ctx.sys.id))){ctx.ui.beginStageNavigation('Application Testing & Handover');ctx.nav.go('test',{sys:ctx.sys.id,view:'final'});}}
  catch(error){rememberError(ctx,error.message||'The task checks could not start. Retry Build.');ctx.rerender();}
 }
 function mount(ctx){
  var run=B.current(ctx.sys);if(A.preview||!signedIn(ctx)||!B.ready(ctx.sys)||B.active(ctx.sys)||run&&run.startedAt||preparationError(ctx)||preparing===ctx.sys.id)return;
  preparing=ctx.sys.id;
  setTimeout(function(){var current=A.ctx();try{
   if(current.pageKey!=='build'||!current.sys||current.sys.id!==ctx.sys.id||!signedIn(current))return;
   if(!B.current(current.sys)){
    var result=A.store.commit('Prepare task-wise build',function(state){return B.prepare(state.systems[ctx.sys.id]);});
    if(!result||!result.ok)throw Error(result&&result.reason||'Task preparation did not complete. Retry preparation.');
   }
   current=A.ctx();if(!B.current(current.sys))throw Error('Build inputs changed while preparing tasks. Retry preparation using the current approved plan.');
   launch(current);
  }catch(error){rememberError(current,error.message||'Task preparation failed. Retry preparation.');current.rerender();}
  finally{preparing=null;}},0);
 }
 A.page('build',{stage:'build',requiresSystem:true,header:false,compactHead:false,coach:false,views:{build:{stageDescription:function(){return 'Prototype checks start when the approved inputs are ready. Build can take several hours, depending on the complexity of your requirements. You can come back later to check progress.';},render:render,mount:mount,update:mount}},defaultView:function(){return 'build';},actions:{
  'build-code-open':function(ctx,el){return A.deliveryCode.open(ctx,el.dataset.id);},
  'build-run':function(ctx,el){delete preparationErrors[ctx.sys.id];return launch(ctx,el.dataset.id);},
  'build-prepare-retry':function(ctx){delete preparationErrors[ctx.sys.id];mount(ctx);ctx.rerender();},
  'build-stop':function(ctx){B.stop(ctx.sys);ctx.rerender();},
  'build-checks-open':function(ctx,el){var r=displayedTasks(ctx),t=r&&r.tasks.find(function(t){return t.id===el.dataset.id;});if(!t)return;ctx.ui.modal.open({title:t.id+' · Task checks',description:'Planned task: '+t.title+'. These results verify the local browser-prototype implementation. Reference code, repository PR/merge operations, production CI and business UAT were not executed.',size:'lg',body:h`<div class="delivery-check-results">${t.checks.length?t.checks.map(function(c){return h`<div><span class="delivery-status" data-status="${c.status==='passed'?'completed':'failed'}">${c.status==='passed'?'Passed':'Failed'}</span><strong>${c.name}</strong>${c.message?h`<p>${c.message}</p>`:''}</div>`;}):h`<p>No checks have run for this task yet.</p>`}</div>`});}
 }});
})();
