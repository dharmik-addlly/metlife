const confirmedClarifications = require('./confirmed-clarifications');
const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
function browser(expression,port,page='context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0'){
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--wait','650','--eval',expression,page],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:12e6});assert.equal(run.status,0,run.stdout+run.stderr);const row=JSON.parse(run.stdout)[0];assert.equal(row.eval.evalError,undefined,JSON.stringify(row.eval));return row.eval;
}
test('Context Review saves its approval before opening Business requirements',()=>{
 const r=browser(`(async()=>{const A=AIAE,K=A.contextKit;A.preview=false;const s=A.ctx().sys,actor=A.ctx().user.id,transitions=[];A.nav.go=(page,params)=>{const saved=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id];transitions.push({page,params,persisted:saved.gates.context.status==='approved'&&!!saved.context.packageApprovals[saved.gates.context.version]});};
  ${confirmedClarifications}A.rerender();
  for(let i=0;i<150&&!document.querySelector('[data-action=ctx-pkg-approve]:not([aria-disabled=true])');i++)await new Promise(r=>setTimeout(r,40));
  const reviewedInPlace=A.ctx().view==='analysis'&&document.querySelector('#ctx-package-title')?.textContent==='Context Review';
  const approvalButtons=document.querySelectorAll('[data-action=ctx-pkg-approve],[data-action=ctx-understanding-approve]').length;
  const assumptions=document.querySelector('#ctx-package-build-assumptions');
  const assumptionsVisible=assumptions?.querySelector('h2').textContent==='Assumptions'&&assumptions.textContent.includes('Test data')&&!!document.querySelector('.p-context-package-toc a[href="#ctx-package-build-assumptions"]');
  let exported;
  const create=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
  URL.createObjectURL=blob=>{exported=blob;return create(blob);};HTMLAnchorElement.prototype.click=function(){};
  try{document.querySelector('[data-action=ctx-pkg-export]').click();}finally{URL.createObjectURL=create;HTMLAnchorElement.prototype.click=click;}
  const assumptionsExport=JSON.parse(await exported.text()).package.areas.find(area=>area.key==='build-assumptions');
  document.querySelector('[data-action=ctx-pkg-approve]').click();await new Promise(r=>setTimeout(r,120));A.jobs.stopTimers();
  const approval=s.context.packageApprovals[s.gates.context.version];
  const assumptionsApproved=assumptionsExport.text===approval.content.areas.find(area=>area.key==='build-assumptions').text;
  const requirements=document.querySelector('.s-rail__sub[data-stage="requirements"]');
  const sidebarReady=requirements.dataset.status!=='locked' && new URL(requirements.href).pathname.endsWith('/requirements.html');
  return {sidebarReady,reviewedInPlace,approvalButtons,assumptionsVisible,assumptionsApproved,understandingApprovals:(s.context.understandingApprovals||[]).length,transitions,approved:s.gates.context.status==='approved',signer:approval.by,noDialog:!document.querySelector('dialog[open]')};})()`,9765,'context.html?sys=jp-newsletter&view=analysis&at=context.ready&speed=instant&u=1&coach=0');
 assert.equal(r.reviewedInPlace,true);assert.equal(r.approvalButtons,1);assert.equal(r.understandingApprovals,0);
 assert.equal(r.assumptionsVisible,true);assert.equal(r.assumptionsApproved,true);
 assert.equal(r.approved,true);assert.equal(r.signer,'u-aiko');assert.equal(r.noDialog,true);
 assert.deepEqual(r.transitions,[{page:'requirements',params:{sys:'jp-newsletter',view:'review'},persisted:true}]);
 assert.equal(r.sidebarReady,true);
});

test('Context Review adds build assumptions to an older draft and preserves its edits',()=>{
 const r=browser(`(async()=>{const A=AIAE,K=A.contextKit;A.preview=false;const s=A.ctx().sys,actor=A.ctx().user.id;
  ${confirmedClarifications}const draft=K.packageDraft(s,A.content(s,'context'));
  draft.areas=draft.areas.filter(area=>area.key!=='build-assumptions');draft.areas[0].text='Existing edited summary.';
  const original=K.savePackageVersion(s,draft);const originalJson=JSON.stringify(original);
  A.rerender();for(let i=0;i<100&&s.context.packageVersions.at(-1).number===original.number;i++)await new Promise(r=>setTimeout(r,30));
  const latest=s.context.packageVersions.at(-1);
  return {retained:JSON.stringify(original)===originalJson,edited:latest.areas[0].text==='Existing edited summary.',
    revised:latest.number===original.number+1,assumptions:latest.areas.some(area=>area.key==='build-assumptions'),
    pending:s.gates.context.status!=='approved'};})()`,9768);
 assert.deepEqual(r,{retained:true,edited:true,revised:true,assumptions:true,pending:true});
});
test('a signed-out Context approval never opens the next stage or records a decision',()=>{
 const r=browser(`(async()=>{const A=AIAE;A.preview=false;A.store.get().session.userId=null;const transitions=[];A.nav.go=(...args)=>transitions.push(args);await A.runAction('ctx-pkg-approve',{dataset:{}});return {count:transitions.length,approved:A.ctx().sys.gates.context.status==='approved',records:Object.keys(A.ctx().sys.context.packageApprovals||{}).length};})()`,9766);
 assert.deepEqual(r,{count:0,approved:false,records:0});
});
test('Plan opens Build only when the approval is complete',()=>{
 const r=browser(`(()=>{const A=AIAE;A.preview=false;const transitions=[];A.nav.go=(page,params)=>transitions.push({page,params});let calls=0;A.planModel.options=()=>({version:1});A.planModel.finish=()=>({ok:++calls>1,approved:calls===3,reason:'Current inputs need review.'});A.runAction('plan-approve',{dataset:{}});const rejected=transitions.length===0;A.runAction('plan-approve',{dataset:{}});const partial=transitions.length===0;A.runAction('plan-approve',{dataset:{}});return {rejected,partial,calls,transitions,noDialog:!document.querySelector('dialog[open]')};})()`,9767,'plan.html?sys=jp-newsletter&at=context.ready&view=plan&u=1&coach=0');
 assert.equal(r.rejected,true);assert.equal(r.partial,true);assert.equal(r.calls,3);assert.equal(r.noDialog,true);
 assert.deepEqual(r.transitions,[{page:'build',params:{sys:'jp-newsletter',view:'build'}}]);
});
