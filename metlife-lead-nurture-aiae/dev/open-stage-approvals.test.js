const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {spawnSync} = require('node:child_process');

async function approvalWorkflow() {
  const A=AIAE, H=A.contextKit, R=A.requirementsModel, M=A.dataDesignModel;
  A.preview=false; A.jobs.stopTimers(); A.nav.go=()=>{};
  const s=A.ctx().sys, by='p-priya', checked=[];
  A.store.get().session.userId=by;
  s.stageApprovers={context:'p-kenji',requirements:null,data:null,design:null,cases:null,prototype:null,synthetic:null,plan:null,test:null};
  s.approvers.qaLead=null;
  const must=(step,result)=>{if(!result||!result.ok)throw Error(step+': '+JSON.stringify(result));checked.push(step);return result;};
  const sign=(key,version)=>{for(const role of A.lifecycle.pendingRoles(s,key)){
    const opts={by,role,requestOthers:false};
    if(key==='requirements')opts.requirementsVersion=version;
    if(key==='testCases')opts.casesVersion=version;
    must(key+' '+role,A.lifecycle.approve(s,key,opts));
  }};
  // Reproduce a saved package whose source status and questionnaire changed afterwards.
  must('Understanding with unanswered questions',H.approveUnderstanding(s,A.content(s,'context'),by));
  A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));
  s.context.sources[0].status='quarantined';
  s.context.sources[0].ownerId=null; s.context.sources[0].permittedUse=null;
  s.context.clarifications[0].status='pending'; s.context.understandingApproval=null;
  const sources=JSON.stringify(s.context.sources);
  A.nav.setView('package'); A.rerender();
  const button=document.querySelector('[data-action=ctx-pkg-approve]');
  if(!button||button.disabled)throw Error('Context Approve is disabled: '+JSON.stringify({button:button?.outerHTML,cap:A.lifecycle.canApprove(s,'context',by),versions:s.context.packageVersions?.map(v=>({number:v.number,projectId:v.projectId})),body:document.querySelector("main")?.textContent.slice(-1100),preview:A.preview,view:A.ctx().view}));
  button.click();await new Promise(r=>setTimeout(r,150));A.jobs.stopTimers();
  if(s.gates.context.status!=='approved')throw Error('Context approval was not saved');
  checked.push('Context visible approval');
  const contextImmutable=sources===JSON.stringify(s.context.sources);
  R.saveVersion(s,by,'Prototype review',{refresh:true});
  sign('requirements',R.latestVersion(s).number);
  must('Select sources',M.confirmAll(s,{projectId:s.id,basis:M.mappingBasis(s),by,sourceIds:M.sourceList(s).map(x=>x.id)}));
  must('Prepare mapping',M.refreshMapping(s,M.mappingOptions(s),M.mappingRefreshPreview(s)));
  must('Approve mapping',M.approveMapping(s,M.mappingOptions(s)));
  must('Prepare flow',M.refreshFlow(s,M.flowOptions(s),M.flowRefreshPreview(s)));
  must('Approve flow',M.approveFlow(s,M.flowOptions(s)));
  must('Prepare ER',M.refreshModel(s,M.modelOptions(s),M.modelRefreshPreview(s)));
  must('Approve ER',M.approveModel(s,M.modelOptions(s)));
  sign('data');
  must('Prepare architecture',A.design.prepare(s));
  must('Approve architecture',A.design.finish(s,A.design.options(s)));
  must('Prepare cases',R.saveCaseVersion(s,R.draftCaseGroups(s),by,R.latestCaseVersion(s)?.number||0,R.caseBasis(s),{refresh:true}));
  sign('testCases',R.latestCaseVersion(s).number);
  must('Prepare prototype',A.workflow.preparePrototype(s));
  s.design.pending={note:'Existing review feedback'};
  must('Approve prototype with feedback',A.workflow.approvePrototype(s,by));
  must('Generate dataset',A.syntheticData.generate(s));
  // Approval acknowledges the dataset without fabricating a successful validation.
  s.syntheticData.validation={ok:false,errors:[{message:'Unresolved review item'}]};
  must('Approve dataset with review item',A.syntheticData.approve(s,by));
  const validationRetained=s.syntheticData.validation.ok===false;
  must('Prepare plan',A.planModel.prepare(s));
  must('Approve plan',A.planModel.finish(s,A.planModel.options(s)));
  A.model.refreshGates(s);
  const approvals={requirements:R.currentRequirementsApproval(s),mapping:M.currentMappingApproval(s),flow:M.currentFlowApproval(s),er:M.currentModelApproval(s),architecture:A.design.currentSignoff(s),cases:R.currentCasesApproval(s),prototype:A.workflow.currentPrototypeApproval(s),synthetic:A.syntheticData.currentApproval(s),plan:A.planModel.currentApproval(s)};
  A.store.persist();
  const saved=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id];
  const forged=H.approveUnderstanding(s,A.content(s,'context'),'p-kenji');
  A.prototypeApprovalsOpen=false;
  const strictBlocked=H.packageReadiness(s,A.content(s,'context')).length>0;
  A.prototypeApprovalsOpen=true;
  return {checked,approvals,contextImmutable,validationRetained,strictBlocked,forgedBlocked:!forged.ok,persisted:saved.gates.plan.status==='approved',feedbackRetained:!!s.design.pending};
}

test('unassigned prototype user approves every prepared stage without owner, source, review or validation blockers',()=>{
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9861','--wait','500','--eval','('+approvalWorkflow.toString()+')()',
    'context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0'],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:12e6,timeout:90000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const report=JSON.parse(run.stdout)[0];assert.deepEqual(report.errors,[]);
  const result=report.eval;assert.equal(result.evalError,undefined,JSON.stringify(result));
  for(const [key,value] of Object.entries(result.approvals))assert.equal(value,true,key);
  for(const key of ['contextImmutable','validationRetained','strictBlocked','forgedBlocked','persisted','feedbackRetained'])assert.equal(result[key],true,key);
});

for(const width of [1440,390])test('Context Approve works on a saved custom project route ('+width+'px)',()=>{
 const expression=`(async()=>{
   const A=AIAE;A.preview=false;A.jobs.stopTimers();
   if(A.ctx().sys.id==='jp-newsletter'){
     A.store.commit('Custom project with incomplete source review',state=>{
       const s=A.util.clone(A.ctx().sys);s.id='lead-management-system-2';
       s.context.packageVersions=[];s.context.packageApprovals={};s.context.understandingApproval=null;
       s.context.sources[0].status='quarantined';s.context.sources[0].ownerId=null;s.context.sources[0].permittedUse=null;
       Object.assign(s.gates.context,{status:'ready',signoffs:{},approvedBy:null});
       A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));
       state.systems[s.id]=s;
     });
     return {seeded:true};
   }
   A.store.get().session.userId='p-admin';A.rerender();
   const button=document.querySelector('[data-action=ctx-pkg-approve]'),enabled=!!button&&!button.disabled;
   const transitions=[];A.nav.go=page=>transitions.push(page);
   button.click();await new Promise(r=>setTimeout(r,150));A.jobs.stopTimers();A.ui.hideStageLoading();
   const s=A.ctx().sys,saved=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id];
   return {enabled,approved:s.gates.context.approvedBy==='p-admin',persisted:saved.gates.context.status==='approved',advanced:transitions.includes('requirements'),sourceStillHeld:s.context.sources[0].status==='quarantined'&&!s.context.sources[0].ownerId&&!s.context.sources[0].permittedUse};
 })()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(width===1440?9865:9866),'--width',String(width),'--height','1000','--wait','500','--shots','/tmp/aiae-open-approvals','--eval',expression,
   'http://localhost:5175/context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0',
   'http://localhost:5175/context.html?sys=lead-management-system-2&view=package&u=1&coach=0'],
   {cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:12e6,timeout:60000});
 assert.equal(run.status,0,run.stdout+run.stderr);
 const reports=JSON.parse(run.stdout);reports.forEach(r=>{assert.deepEqual(r.errors,[]);assert.equal(r.overflowX,false);assert.equal(r.eval.evalError,undefined,JSON.stringify(r.eval));});
 for(const [key,value]of Object.entries(reports[1].eval))assert.equal(value,true,key);
});

for(const explicitSignOut of [false,true])test(explicitSignOut?'explicit Sign out still prevents automatic Build execution':'direct project link restores the legacy prototype session and starts Build automatically',()=>{
 const expression=`(async()=>{
   const A=AIAE;
   if(A.ctx().pageKey==='context'){
     await (${approvalWorkflow.toString()})();
     if(${explicitSignOut})A.runAction('shell-sign-out',{dataset:{}});
     else {A.store.get().session.signedIn=false;delete A.store.get().session.signedOut;}
     A.store.persist();return {prepared:true};
   }
   A.nav.go=()=>{};
   if(${explicitSignOut}){
     await new Promise(r=>setTimeout(r,250));
     return {signedOut:!A.ctx().session.signedIn&&A.ctx().session.signedOut===true,notStarted:!A.deliveryBuild.state(A.ctx().sys),signInVisible:document.querySelector('main').textContent.includes('Sign in to start Build')};
   }
   for(let i=0;i<120&&!A.deliveryBuild.state(A.ctx().sys)?.tasks.some(t=>t.checks.length);i++)await new Promise(r=>setTimeout(r,50));
   const s=A.ctx().sys,run=A.deliveryBuild.state(s),saved=JSON.parse(localStorage.getItem(A.store.key));
   return {signedIn:A.ctx().session.signedIn===true,persisted:saved.session.signedIn===true,started:!!run?.startedAt,checksExecuted:run?.tasks.some(t=>t.checks.length&&t.checks.every(c=>typeof c.duration==='number')),noSignInBlock:!document.querySelector('main').textContent.includes('Sign in to start Build')};
 })()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(explicitSignOut?9868:9867),'--wait','600','--eval',expression,
   'http://localhost:5175/context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0',
   'http://localhost:5175/build.html?sys=jp-newsletter&view=build&coach=0'],
   {cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:12e6,timeout:60000});
 assert.equal(run.status,0,run.stdout+run.stderr);
 const reports=JSON.parse(run.stdout);reports.forEach(r=>{assert.deepEqual(r.errors,[]);assert.equal(r.eval.evalError,undefined,JSON.stringify(r.eval));});
 for(const [key,value]of Object.entries(reports[1].eval))assert.equal(value,true,key);
});
