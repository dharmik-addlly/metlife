/* Source-bound local prototype checks. Production CI requires a separate execution adapter. */
(function () {
  'use strict';
  var A=window.AIAE, U=A.util, active={}, samples={}, revision=2;
  function state(sys){return sys.build&&sys.build.localRun||null;}
  function actor(){var session=A.store.get().session;return session.signedIn&&A.person(session.userId);}
  function basis(sys){return JSON.stringify({plan:A.planModel.current(sys),approval:sys.plan&&sys.plan.approval,dataset:A.syntheticData.current(sys),prototype:sys.interactivePrototype,revision:revision});}
  function ready(sys){return !!(A.planModel.currentApproval(sys)&&A.syntheticData.currentApproval(sys)&&A.workflow.currentPrototypeApproval(sys));}
  function checkSuites(sys,task){
    if(Array.isArray(task.checkSuites))return task.checkSuites.slice();
    var canonical=(A.content(sys,'plan').tasks||[]).find(function(t){return t.id===task.id&&t.title===task.title;});
    if(canonical&&canonical.checkSuites)return canonical.checkSuites.slice();
    var auth={'T-AUTH-01':['Implement account registration and email verification','auth-register'],'T-AUTH-02':['Implement email/password sign-in and protected sessions','auth-signin'],'T-AUTH-03':['Implement sign-out and access checks','auth-signout'],'T-AUTH-04':['Implement password reset','auth-reset']}[task.id];
    if(auth&&task.title===auth[0])return [auth[1]];
    if(canonical){var legacy=['sandbox','data','intake','identity','consent','routing','cadence','scoring','allocation','workspace','integration','audit','evidence','handover'];var index=Number(task.id.slice(2))-1;if(index>=0&&index<legacy.length)return [legacy[index]];}
    return [];
  }
  function files(){var R=A.deliveryRuntime;return {'prototype-runtime/domain.js':'/* Browser-prototype domain. Reference application and production CI are not executed here. */\nvar createDomain = '+R.domain.toString()+';\n','prototype-runtime/checks.js':'/* Executed local assertions; not production CI evidence. */\nvar createChecks = '+R.checks.toString()+';\n'};}
  async function hash(value){var bytes=await window.crypto.subtle.digest('SHA-256',typeof value==='string'?new TextEncoder().encode(value):value);return Array.from(new Uint8Array(bytes)).map(function(b){return b.toString(16).padStart(2,'0');}).join('');}
  function sourceKey(run){return JSON.stringify(run.files);}
  function current(sys){var demo=sample(sys);if(demo)return demo.run;var r=state(sys);return r&&r.basis===basis(sys)&&(!r.checkedSource||r.checkedSource===sourceKey(r))?r:null;}
  function passed(task,run){return !!(run&&run.checkedSource===sourceKey(run)&&task&&task.status==='completed'&&task.sourceHash===run.sourceHash&&task.checks.length&&task.checks.every(function(c){return c.status==='passed';}));}
  function complete(sys){var demo=sample(sys);if(demo)return demo.phase!=='building';var r=current(sys);return !!(ready(sys)&&r&&r.tasks.length&&r.tasks.every(function(t){return passed(t,r);}));}
  function finalPassed(sys){var demo=sample(sys);if(demo)return demo.final.status==='passed';var r=current(sys),f=sys.deliveryFinal;return !!(complete(sys)&&f&&f.buildId===r.id&&f.sourceHash===r.sourceHash&&f.basis===r.basis&&f.status==='passed'&&f.results.length&&f.results.every(function(c){return c.status==='passed';}));}
  // Read-only tour snapshots are separate from saved Build, execution and approval records.
  function sample(sys){
    var p=A.nav&&A.nav.params?A.nav.params():{},phase=p.delivery;if(!A.preview||['building','built','running','failed','passed','evidence','handover'].indexOf(phase)===-1||!sys)return null;
    var key=sys.id+':'+sys.checkpoint+':'+phase;if(samples[key])return samples[key];
    var plan=A.planModel.preview(sys),dataset=A.syntheticData.preview(sys),schema=A.syntheticData.schema(sys),source=files(),sourceHash='sample-preview',at=Date.now(),run={id:'sample',scope:'browser-prototype',sample:true,files:source,checkedSource:JSON.stringify(source),sourceHash:sourceHash,basis:'sample-preview',tasks:[]};
    var input={tasks:plan.tasks.map(function(t){return {id:t.id,checkSuites:checkSuites(sys,t)};}),scope:'browser-prototype',productionChecks:'not-run',planVersion:plan.id,datasetVersion:dataset&&dataset.id,dataset:dataset&&dataset.tables||{},schema:schema,validation:dataset?A.syntheticData.validateRows(schema,dataset.tables,dataset.config):{ok:false,errors:[]},sourceHash:sourceHash,uat:A.workflow.handover(sys).businessUat,targetBranch:'development'},definitions=A.deliveryRuntime.checks(A.deliveryRuntime.domain(),input);
    function checks(id){return (definitions[id]||[]).map(function(c){var started=performance.now(),row={taskId:id,name:c.name,status:'passed',sample:true};try{c.run();}catch(error){row.status='failed';row.message=error.message;}row.duration=performance.now()-started;return row;});}
    plan.tasks.forEach(function(t){var results=checks(t.id);run.tasks.push({id:t.id,title:t.title,reqs:t.reqs||[],deps:t.deps||[],checkSuites:checkSuites(sys,t),status:results.length&&results.every(function(c){return c.status==='passed';})?'completed':'in-progress',checks:results,sourceHash:sourceHash,finishedAt:at,sample:true});});
    var results=run.tasks.reduce(function(all,t){return all.concat(t.checks);},[]).concat(checks('FINAL')),final={buildId:run.id,sourceHash:sourceHash,basis:run.basis,status:results.length&&results.every(function(c){return c.status==='passed';})?'passed':'failed',results:results,startedAt:at,finishedAt:at,sample:true,scope:'browser-prototype'};
    if(phase==='building')run.tasks.forEach(function(t,i){if(i>0){t.status=i===1?'in-progress':'not-started';t.checks=[];t.finishedAt=null;}});
    if(phase==='running'){final.status='running';final.results=[];delete final.finishedAt;}
    if(phase==='failed'){final.status='failed';var failed=final.results.find(function(c){return c.taskId==='FINAL';});if(failed){failed.status='failed';failed.message='Illustrative failure: the expected advisor handoff was not recorded. This is a sample failure state.';}}
    var snapshot=samples[key]={phase:phase,run:run,final:final,plan:plan,dataset:dataset};
    if(phase==='running'){
      A.deliveryRuntime.runChecks(definitions,input.tasks.map(function(t){return t.id;}).concat('FINAL'),function(rows){
        final.results=rows;
        A.bus.emit('delivery:test-progress',sys.id);
      }).then(function(rows){
        final.results=rows;final.finishedAt=Date.now();
        final.status=rows.length&&rows.every(function(c){return c.status==='passed';})?'passed':'failed';
        var ctx=A.ctx();
        if(ctx.pageKey==='test'&&ctx.sys&&ctx.sys.id===sys.id&&A.nav.params().delivery===phase)A.rerender();
      });
    }
    return snapshot;
  }
  function invalidate(sys,keys){keys.forEach(function(k){var g=sys.gates[k];if(g){if(g.status==='approved')(g.history||(g.history=[])).push({status:'invalidated',at:Date.now(),version:g.version,note:'Prototype source, inputs or evidence changed.'});g.status='ready';g.signoffs={};g.approvedBy=null;g.approvedAt=null;}});if(sys.handover)delete sys.handover.approval;}
  function prepare(sys){
    if(A.preview||!actor()||!ready(sys))return {ok:false,reason:'Approve the current Implementation Plan, prototype and test data first.'};
    var old=state(sys);if(current(sys))return {ok:true};
    sys.build=sys.build||{};
    if(old)(sys.build.localHistory||(sys.build.localHistory=[])).push(U.clone(old));
    sys.build.localRun={id:(old&&old.id||0)+1,basis:basis(sys),scope:'browser-prototype',files:files(),sourceHash:null,tasks:A.planModel.current(sys).tasks.map(function(t){return {id:t.id,title:t.title,reqs:t.reqs||[],deps:t.deps||[],checkSuites:checkSuites(sys,t),status:'not-started',checks:[],attempts:[]};}),at:Date.now()};
    invalidate(sys,['code','uatRelease','golive']);
    if(sys.deliveryFinal)(sys.deliveryFinalHistory||(sys.deliveryFinalHistory=[])).push(U.clone(sys.deliveryFinal));
    sys.deliveryFinal=null;
    ['sandboxReady','built','checksPassed'].forEach(function(k){A.lifecycle.setMilestone(sys,'build',k,0);});
    return {ok:true};
  }
  function input(sys,run,task){var schema=A.syntheticData.schema(sys),v=A.syntheticData.current(sys);return {tasks:run.tasks.map(function(t){return {id:t.id,checkSuites:t.checkSuites||checkSuites(sys,t)};}),task:task,selectedTasks:run.tasks.map(function(t){return t.id;}),scope:'browser-prototype',productionChecks:'not-run',market:sys.market,planVersion:A.planModel.current(sys).id,datasetVersion:v.id,dataset:v.tables,schema:schema,validation:A.syntheticData.validateRows(schema,v.tables,v.config),sourceHash:run.sourceHash,uat:A.workflow.handover(sys).businessUat,targetBranch:'development'};}
  function execute(run,data,controller,onProgress){
    return new Promise(function(resolve,reject){
      var domain=run.files['prototype-runtime/domain.js'].replace(/^[\s\S]*?var createDomain = /,'').replace(/;\s*$/,''),checks=run.files['prototype-runtime/checks.js'].replace(/^[\s\S]*?var createChecks = /,'').replace(/;\s*$/,''),url=URL.createObjectURL(new Blob([A.deliveryRuntime.workerSource(domain,checks)],{type:'text/javascript'})),worker=new Worker(url),settled=false;
      var timer=setTimeout(function(){finish(Error('The local check timed out.'));},20000);
      function finish(error,results){if(settled)return;settled=true;clearTimeout(timer);worker.terminate();URL.revokeObjectURL(url);controller.cancels.delete(cancel);error?reject(error):resolve(results);}
      function cancel(){finish(Error('Interrupted. Retry the task checks.'));}
      controller.cancels.add(cancel);
      worker.onmessage=function(e){if(e.data.progress){if(onProgress&&!settled)onProgress(e.data.progress);return;}finish(null,e.data.results);};
      worker.onerror=function(e){e.preventDefault();finish(Error(e.message||'The local check could not run.'));};
      worker.postMessage(data);
    });
  }
  async function runTask(project,id,controller){
    var sys=A.store.sys(project),r=current(sys),task=r&&r.tasks.find(function(t){return t.id===id;});
    if(!r||!task)throw Error('Prepare the current build first.');
    if(!task.deps.every(function(dep){return r.tasks.some(function(t){return t.id===dep&&passed(t,r);});}))throw Error('Complete this task’s dependencies first.');
    var source=sourceKey(r),fingerprint=await hash(source),buildId=r.id,start=Date.now();
    if(current(A.store.sys(project))!==r||sourceKey(r)!==source||controller.cancelled)throw Error('Build inputs changed.');
    A.store.commit('Start local task checks',function(){r.checkedSource=source;r.sourceHash=fingerprint;task.status='in-progress';task.error=null;task.startedAt=start;task.finishedAt=null;});
    var results;try{results=await execute(r,input(sys,r,id),controller);}catch(error){results=[{name:'Execution',taskId:id,status:'failed',message:error.message}];}
    if(controller.cancelled)return;
    A.store.commit('Record actual local task results',function(store){
      var s=store.systems[project],run=current(s);if(!run||run.id!==buildId||sourceKey(run)!==source)return;
      var t=run.tasks.find(function(t){return t.id===id;});
      t.checks=results;t.sourceHash=fingerprint;t.finishedAt=Date.now();t.status=results.length&&results.every(function(c){return c.status==='passed';})?'completed':'in-progress';t.error=results.length?null:'No runnable prototype checks are mapped to this task.';
      t.attempts.push({at:start,finishedAt:t.finishedAt,sourceHash:fingerprint,checks:U.clone(results)});
      A.lifecycle.setMilestone(s,'build','sandboxReady',1);A.lifecycle.setMilestone(s,'build','built',run.tasks.filter(function(t){return passed(t,run);}).length/run.tasks.length);A.lifecycle.setMilestone(s,'build','checksPassed',complete(s)?1:0);
    });
  }
  async function start(sys,id){
    if(A.preview||!actor()||!ready(sys))return {ok:false,reason:'Approve the current Plan and test inputs first.'};
    if(active[sys.id])return {ok:false,reason:'A check is already running.'};
    if(!current(sys))return {ok:false,reason:'Prepare the current build first.'};
    var controller={cancelled:false,cancels:new Set()},attempted=new Set(),inflight=new Set();active[sys.id]=controller;
    A.store.commit('Start dependency-aware build',function(){var r=current(sys);r.startedAt=r.startedAt||Date.now();r.paused=false;});
    try{
      if(id)await runTask(sys.id,id,controller);
      else for(;;){
        var r=current(A.store.sys(sys.id));if(!r||controller.cancelled)break;
        var pending=r.tasks.filter(function(t){return !passed(t,r)&&!attempted.has(t.id);});
        var eligible=pending.filter(function(t){return t.deps.every(function(dep){return r.tasks.some(function(row){return row.id===dep&&passed(row,r);});});});
        // ponytail: three workers cap browser CPU; move execution to an adapter for production CI.
        while(eligible.length&&inflight.size<3){
          var next=eligible.shift();attempted.add(next.id);
          (function(task){var work=runTask(sys.id,task.id,controller).then(function(){return null;},function(error){return error;}).then(function(error){inflight.delete(work);if(error)controller.error=error.message;});inflight.add(work);})(next);
        }
        if(!inflight.size){
          if(pending.length&&!r.tasks.some(function(t){return attempted.has(t.id)&&!passed(t,r);}))throw Error('Resolve missing or cyclic task dependencies.');
          break;
        }
        await Promise.race(Array.from(inflight));
      }
      await Promise.all(Array.from(inflight));
      if(!controller.cancelled&&controller.error)return {ok:false,reason:controller.error};
      return {ok:true,cancelled:controller.cancelled};
    }catch(error){return {ok:false,reason:error.message};}
    finally{if(active[sys.id]===controller)delete active[sys.id];A.rerender();}
  }
  function stop(sys){var c=active[sys.id];if(!c)return;c.cancelled=true;Array.from(c.cancels).forEach(function(cancel){cancel();});delete active[sys.id];A.store.commit('Pause local checks',function(store){var s=store.systems[sys.id],r=current(s);if(r){r.paused=true;r.tasks.forEach(function(t){if(t.status==='in-progress')t.error='Paused. Resume to continue task checks.';});}if(s.deliveryFinal&&s.deliveryFinal.status==='running'){s.deliveryFinal.status='failed';s.deliveryFinal.error='Interrupted. Run regression again.';}});}
  async function final(sys){
    if(A.preview||!actor()||!complete(sys))return {ok:false,reason:'Complete every Build task first.'};
    if(active[sys.id])return {ok:false,reason:'A check is already running.'};
    var controller={cancelled:false,cancels:new Set()},r=current(sys),buildId=r.id,key=r.sourceHash,source=sourceKey(r),record={buildId:buildId,sourceHash:key,basis:r.basis,status:'running',results:[],startedAt:Date.now(),scope:'browser-prototype'};
    active[sys.id]=controller;
    A.store.commit('Start final prototype regression',function(store){var s=store.systems[sys.id];if(s.deliveryFinal)(s.deliveryFinalHistory||(s.deliveryFinalHistory=[])).push(U.clone(s.deliveryFinal));invalidate(s,['uatRelease','golive']);s.deliveryFinal=record;s.test.final={status:'running'};s.test.evidence={status:'not-started'};['scenariosRun','scenariosPassed','issuesResolved','finalChecks'].forEach(function(k){A.lifecycle.setMilestone(s,'test',k,0);});});
    try{
      var results=await execute(r,input(sys,r,'FINAL'),controller,function(rows){
        if(controller.cancelled||(A.store.sys(sys.id)||{}).deliveryFinal!==record)return;
        record.results=rows;
        A.bus.emit('delivery:test-progress',sys.id);
      });
      A.store.commit('Record final regression evidence',function(store){var s=store.systems[sys.id],run=current(s);if(controller.cancelled||!run||run.id!==buildId||sourceKey(run)!==source||s.deliveryFinal!==record)return;record.results=results;record.finishedAt=Date.now();record.status=results.length&&results.every(function(c){return c.status==='passed';})?'passed':'failed';s.test.final={status:record.status,at:record.finishedAt,scope:record.scope,sourceHash:key};if(record.status==='passed'){['scenariosRun','scenariosPassed','issuesResolved','finalChecks'].forEach(function(k){A.lifecycle.setMilestone(s,'test',k,1);});s.test.evidence={status:'ready',at:record.finishedAt,scope:record.scope,sourceHash:key,productionChecks:'not-run'};}});
      return {ok:true};
    }catch(error){A.store.commit('Record regression execution failure',function(store){var s=store.systems[sys.id];if(s&&s.deliveryFinal===record){record.status='failed';record.error=error.message;record.finishedAt=Date.now();s.test.final={status:'failed',at:record.finishedAt,scope:record.scope,sourceHash:key};}});return {ok:false,reason:error.message};}
    finally{if(active[sys.id]===controller)delete active[sys.id];A.rerender();}
  }
  function approveEvidence(sys,by){
    var run=current(sys),evidence=sys.deliveryFinal;
    if(A.preview||!actor()||actor().id!==by||!run||!evidence||evidence.buildId!==run.id||evidence.sourceHash!==run.sourceHash||evidence.basis!==run.basis||evidence.status==='running'||!A.prototypeApprovalsOpen&&!finalPassed(sys))return {ok:false,reason:'Review the current final test results before approval.'};
    var g=sys.gates.uatRelease;if(g.status==='approved')return {ok:false,reason:'This evidence is already approved.'};
    g.status='approved';g.approvedBy=by;g.approvedAt=Date.now();g.version=state(sys).id;g.scope='browser-prototype';g.signoffs={qaLead:{by:by,at:g.approvedAt,scope:g.scope}};(g.history||(g.history=[])).push({status:'approved',by:by,at:g.approvedAt,sourceHash:state(sys).sourceHash,scope:g.scope});sys.deliveryFinal.approval={by:by,at:g.approvedAt,sourceHash:state(sys).sourceHash};return {ok:true};
  }
  var legacyRelease=A.buildModel.canRelease;A.buildModel.canRelease=function(sys){return state(sys)?complete(sys):legacyRelease(sys);};

  // Keep the same requirement-based feature names as Test Cases. A result belongs to one feature.
  function featureGroups(sys,items,requirements) {
    var groups=new Map(), titles=new Map((sys.requirements.items||[]).map(function(req){return [req.id,req.title];}));
    var fallback='Cross-feature checks';
    items.forEach(function(item){
      var id=(requirements(item)||[]).find(Boolean)||'';
      if(!groups.has(id))groups.set(id,{id:id,title:titles.get(id)||id||fallback,items:[]});
      groups.get(id).items.push(item);
    });
    return Array.from(groups.values());
  }
  A.deliveryBuild={featureGroups:featureGroups,sample:sample,prepare:prepare,state:state,current:current,basis:basis,ready:ready,files:files,checkSuites:checkSuites,hash:hash,start:start,stop:stop,active:function(sys){var demo=sample(sys);return demo?demo.phase==='building'||demo.final.status==='running':!!active[sys.id];},passed:passed,complete:complete,final:final,finalPassed:finalPassed,approveEvidence:approveEvidence,input:input};
})();
