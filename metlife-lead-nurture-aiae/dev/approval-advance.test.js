const confirmedClarifications = require('./confirmed-clarifications');
const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
function browser(expression,port,page='context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0'){
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--wait','650','--eval',expression,page],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:12e6});assert.equal(run.status,0,run.stdout+run.stderr);const row=JSON.parse(run.stdout)[0];assert.equal(row.eval.evalError,undefined,JSON.stringify(row.eval));return row.eval;
}
test('Context approval saves the reviewed version and opens Requirements immediately without a Continue action',()=>{
 const r=browser(`(async()=>{const A=AIAE,K=A.contextKit;A.preview=false;const s=A.ctx().sys,actor=A.ctx().user.id,transitions=[];A.nav.go=(page,params)=>{const saved=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id];transitions.push({page,params,persisted:saved.gates.context.status==='approved'&&!!saved.context.packageApprovals[saved.gates.context.version]});};
  ${confirmedClarifications}K.approveUnderstanding(s,A.content(s,'context'),actor);A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));A.rerender();
  document.querySelector('[data-action=ctx-pkg-approve]').click();await new Promise(r=>setTimeout(r,120));A.jobs.stopTimers();
  return {transitions,approved:s.gates.context.status==='approved',signer:s.context.packageApprovals[s.gates.context.version].by,noDialog:!document.querySelector('dialog[open]'),noContinue:!document.querySelector('[data-tour=context-gate]').textContent.includes('Continue to Requirements')};})()`,9765);
 assert.equal(r.approved,true);assert.equal(r.signer,'u-aiko');assert.equal(r.noDialog,true);assert.equal(r.noContinue,true);assert.deepEqual(r.transitions,[{page:'requirements',params:{sys:'jp-newsletter',view:'review'},persisted:true}]);
});
test('a signed-out Context approval never opens the next stage or records a decision',()=>{
 const r=browser(`(async()=>{const A=AIAE;A.preview=false;A.store.get().session.userId=null;const transitions=[];A.nav.go=(...args)=>transitions.push(args);await A.runAction('ctx-pkg-approve',{dataset:{}});return {count:transitions.length,approved:A.ctx().sys.gates.context.status==='approved',records:Object.keys(A.ctx().sys.context.packageApprovals||{}).length};})()`,9766);
 assert.deepEqual(r,{count:0,approved:false,records:0});
});
test('Plan approval uses one click, advances only after success, and retains rejection handling',()=>{
 const r=browser(`(()=>{const A=AIAE;A.preview=false;const transitions=[];A.nav.go=(page,params)=>transitions.push({page,params});let calls=0;A.planModel.options=()=>({version:1});A.planModel.finish=()=>({ok:++calls===2,reason:'Current inputs need review.'});A.runAction('plan-approve',{dataset:{}});const rejected=transitions.length===0;A.runAction('plan-approve',{dataset:{}});return {rejected,calls,transitions,noDialog:!document.querySelector('dialog[open]')};})()`,9767,'plan.html?sys=jp-newsletter&at=context.ready&view=plan&u=1&coach=0');
 assert.equal(r.rejected,true);assert.equal(r.calls,2);assert.equal(r.noDialog,true);assert.deepEqual(r.transitions,[{page:'build',params:{sys:'jp-newsletter',view:'build'}}]);
});
