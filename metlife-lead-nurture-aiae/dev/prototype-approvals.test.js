const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
function browser(expression,port,width=1440){
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','900','--wait','650','--eval',expression,'context.html?sys=jp-newsletter&view=analysis&at=context.ready&u=1&coach=0'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:12e6});
 assert.equal(run.status,0,run.stdout+run.stderr);const r=JSON.parse(run.stdout)[0];assert.equal(r.eval.evalError,undefined,JSON.stringify(r.eval));return r.eval;
}
test('any signed-in prototype user, including viewers and admin, can approve Understanding through the visible action',()=>{
 const r=browser(`(async()=>{const A=AIAE;A.preview=false;const rows=[];
  for(const by of ['u-aiko','p-priya','p-admin']){
   A.store.commit('Choose an unassigned prototype reviewer',state=>{state.session.userId=by;const s=state.systems[A.ctx().sys.id];s.stageApprovers=Object.assign({},s.stageApprovers,{context:'p-kenji'});s.context.understandingApproval=null;s.context.clarifications.forEach(q=>{q.status='skipped';q.answer=q.answerLabel=null;});});
   A.nav.setView('analysis');A.rerender();const button=document.querySelector('[data-action=ctx-understanding-approve]'),enabled=button&&!button.disabled&&button.getAttribute('aria-disabled')!=='true';
   button.click();for(let i=0;i<100&&(document.getElementById('app').inert||document.querySelector('.c-stage-loading--overlay'));i++)await new Promise(r=>setTimeout(r,30));A.jobs.stopTimers();const s=A.ctx().sys,c=A.content(s,'context'),approval=A.contextKit.currentUnderstandingApproval(s,c);
   rows.push({by,enabled,approved:approval&&approval.by===by,assigned:s.stageApprovers.context,history:s.context.understandingApprovals.at(-1).by});
  }
  A.store.commit('Change the current user',state=>state.session.userId='u-aiko');
  return {rows,validAfterUserChange:!!A.contextKit.currentUnderstandingApproval(A.ctx().sys,A.content(A.ctx().sys,'context')),unknownBlocked:!A.canApproveAs('unknown'),open:A.prototypeApprovalsOpen};
 })()`,9730);
 assert.equal(r.open,true);assert.equal(r.validAfterUserChange,true);assert.equal(r.unknownBlocked,true);r.rows.forEach(row=>{assert.equal(row.enabled,true,row.by);assert.equal(row.approved,true,row.by);assert.equal(row.assigned,'p-kenji');assert.equal(row.history,row.by);});
});
test('open prototype approvals retain readiness and actual-session checks',()=>{
 const r=browser(`(()=>{const A=AIAE,K=A.contextKit;A.preview=false;const s=A.ctx().sys,actor=A.ctx().user.id;s.stageApprovers={context:'p-kenji'};
  s.context.understandingApproval=null;s.context.clarifications[0].status='pending';
  const pending=K.approveUnderstanding(s,A.content(s,'context'),actor);
  s.context.clarifications.forEach(q=>{q.status='skipped';q.answer=q.answerLabel=null;});
  const forged=K.approveUnderstanding(s,A.content(s,'context'),'p-kenji');
  A.store.get().session.userId=null;const signedOut=K.approveUnderstanding(s,A.content(s,'context'),actor);
  const gateSignedOut=A.lifecycle.approve(s,'context',{by:actor,role:'dataOwner'});
  return {pending:pending.ok,reason:pending.reason,forged:forged.ok,signedOut:signedOut.ok,gateSignedOut:gateSignedOut.ok,noRecord:!s.context.understandingApproval};
 })()`,9731,390);
 assert.equal(r.pending,false);assert.match(r.reason,/Save your clarification answers/);for(const key of ['forged','signedOut','gateSignedOut'])assert.equal(r[key],false,key);assert.equal(r.noRecord,true);
});

test('unassigned users can fill pending gate roles across the lifecycle without bypassing readiness',()=>{
 const r=browser(`(()=>{const A=AIAE;A.preview=false;const s=A.util.clone(A.ctx().sys),by=A.ctx().user.id;
  s.stageApprovers=Object.fromEntries(A.aiaeStages().filter(x=>x.gate).map(x=>[x.key,'p-kenji']));
  Object.values(s.gates).forEach(g=>{g.status='ready';g.signoffs={};});
  const keys=['context','repoBaseline','requirements','data','testCases','preview','synthetic','plan','uatRelease','golive'];
  const roles=keys.map(key=>({key,allowed:A.lifecycle.canApprove(s,key,by).roleOk}));
  const baseline=A.lifecycle.baselineState(s,by,'prReviewer'),requirements=A.requirementsModel.approvalState(s,by,'businessOwner'),cases=A.requirementsModel.caseApprovalState(s,by,'qaLead');
  return {roles,baseline:!baseline.reasons.some(x=>/Only the current named reviewer/.test(x)),requirements:!requirements.reasons.some(x=>/Only the current named reviewer/.test(x)),cases:!cases.reasons.some(x=>/Only the current named reviewer/.test(x)),stillBlocked:A.lifecycle.canApprove(s,'context',by).ok===false};
 })()`,9732);
 r.roles.forEach(row=>assert.equal(row.allowed,true,row.key));for(const key of ['baseline','requirements','cases','stillBlocked'])assert.equal(r[key],true,key);
});
