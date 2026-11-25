const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path'),fs=require('node:fs'),vm=require('node:vm');
const root=path.resolve(__dirname,'..');
let steps;vm.runInNewContext(fs.readFileSync(path.join(root,'assets/js/data/tour-steps.js'),'utf8'),{window:{AIAE:{defineTourSteps(s){steps=s;}}}});
function browser(pages,expr,port){const r=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width','1440','--height','1000','--wait','700','--eval',expr,...pages],{cwd:root,encoding:'utf8',timeout:120000,maxBuffer:16000000});assert.equal(r.status,0,r.stdout+r.stderr);const rows=JSON.parse(r.stdout);for(const row of rows)assert.ok(!row.eval?.evalError,JSON.stringify(row));return rows;}
const url=(id,sys)=>{const s=steps.find(x=>x.id===id);return s.page+'.html?'+new URLSearchParams({...s.params,sys,ws:sys==='jp-newsletter'?'ws-jp-digital-sales':'ws-in-digital-marketing',tourId:id,preview:'1',freeze:'1',coach:'0',u:'1'});};
test('every demo stage shows one distinct approver by default',()=>{
 const ids=['T22','T30','T33G','T34G','T35G','T30B','T43E','T47A','T52F'];
 const rows=browser(['jp-newsletter','in-lead-nurturing'].flatMap(sys=>ids.map(id=>url(id,sys))),`(()=>({count:document.querySelectorAll('.c-signoff__signers li').length,missing:AIAE.tour.missingTargets(),text:document.querySelector('.c-signoff')?.innerText}))()`,9957);
 for(const r of rows){assert.equal(r.eval.count,1,r.page+' '+r.eval.text);assert.deepEqual(r.eval.missing,[]);assert.doesNotMatch(r.eval.text,/both owners|both roles|both approvals/i);}
});
test('one decision completes all assigned roles, while stage overrides require the additional person',()=>{
 const rows=browser(['jp-newsletter','in-lead-nurturing'].map(sys=>'system.html?'+new URLSearchParams({sys,view:'settings',at:'context.approved',preview:'1',freeze:'1',coach:'0',u:'1'})),`(()=>{
 const M=AIAE.model,L=AIAE.lifecycle,sys=structuredClone(AIAE.ctx().sys),owner=sys.approvers.businessOwner;
 const other=(AIAE.workspace(sys.workspaceId).members||[]).map(m=>m.userId).find(id=>id!==owner&&(AIAE.person(id).roles[sys.workspaceId]||[]).some(r=>r!=='viewer'));
 const prepare=()=>{sys.jobs={};sys.gates.code.status='approved';sys.gates.uatRelease.status='ready';sys.gates.uatRelease.signoffs={};Object.keys(sys.milestones.test).forEach(k=>sys.milestones.test[k]=1);};
 prepare();const first=L.approve(sys,'uatRelease',{by:owner});
 const single=first.ok&&first.approved&&sys.gates.uatRelease.signoffs.businessOwner.by===owner&&sys.gates.uatRelease.signoffs.uatTech.by===owner;
 const error=M.saveApprovalConfiguration(sys,{defaultApproverId:owner,'approver-test-uatTech':other,'approver-design-techLead':other});
 prepare();const denied=L.approve(sys,'uatRelease',{by:'p-no-such-user'}),partial=L.approve(sys,'uatRelease',{by:owner}),second=L.approve(sys,'uatRelease',{by:other});
 const isolated=M.stageApprovers(sys,'design').techLead===other&&M.stageApprovers(sys,'requirements').techLead===owner&&M.stageApprovers(sys,'context').dataOwner===owner;
 const copy=JSON.stringify(sys),invalid=M.saveApprovalConfiguration(sys,{defaultApproverId:'p-no-such-user'});
 return {single,error,denied:!denied.ok,partial:partial.ok&&!partial.approved,complete:second.ok&&second.approved,isolated,validation:!!invalid&&copy===JSON.stringify(sys),fields:document.querySelectorAll('#p-set-people details.c-approval-config__stage').length};
 })()`,9958);
 rows.forEach(r=>{for(const k of ['single','denied','partial','complete','isolated','validation'])assert.equal(r.eval[k],true,k+': '+JSON.stringify(r.eval));assert.equal(r.eval.error,null);assert.equal(r.eval.fields,7);});
});
test('wizard and saved settings retain the default and independent stage assignments',()=>{
 const expr=`(async()=>{
 if(AIAE.ctx().pageKey==='system')AIAE.preview=false;
 const wizard=AIAE.ctx().pageKey==='new-system',ctx=AIAE.ctx(),ws=AIAE.workspace(ctx.session.workspaceId),ids=ws.members.map(m=>m.userId).filter(id=>(AIAE.person(id).roles[ws.id]||[]).some(r=>r!=='viewer'));
 const owner=ids[0],other=ids.find(id=>id!==owner);
 let field=document.querySelector('[name="defaultApproverId"]');field.value=owner;if(wizard){field.dispatchEvent(new Event('change',{bubbles:true}));await new Promise(r=>setTimeout(r,100));}
 field=document.querySelector('[name="approver-requirements-techLead"]');field.value=other;
 if(wizard){field.dispatchEvent(new Event('change',{bubbles:true}));await new Promise(r=>setTimeout(r,100));}else{field.closest('form').requestSubmit();await new Promise(r=>setTimeout(r,250));}
 const record=wizard?AIAE.store.get().session.wizard:AIAE.store.get().systems[ctx.sys.id];
 const result={record:{workspace:record.workspaceId,stages:record.stageApprovers,owner,other,wizard},primary:record.defaultApproverId===owner,override:AIAE.model.stageApprovers(record,'requirements').techLead===other,isolated:AIAE.model.stageApprovers(record,'design').techLead===owner,fields:document.querySelectorAll('details.c-approval-config__stage').length};
 if(wizard){field=document.querySelector('[name="approver-requirements-techLead"]');field.value='';field.dispatchEvent(new Event('change',{bubbles:true}));await new Promise(r=>setTimeout(r,100));const w=AIAE.store.get().session.wizard;result.reset=AIAE.model.stageApprovers(w,'requirements').techLead===owner;}else result.reset=true;
 return result;
 })()`;
 const pages=['new-system.html?step=people&ws=ws-jp-digital-sales&u=1&coach=0','system.html?sys=jp-newsletter&view=settings&at=context.approved&u=1&coach=0'];
 browser(pages,expr,9959).forEach(r=>{for(const k of ['primary','override','isolated','reset'])assert.equal(r.eval[k],true,r.page+' '+k+': '+JSON.stringify(r.eval));assert.equal(r.eval.fields,7);});
});
test('an extra Design approver gets a separate demo decision',()=>{
 const rows=browser([url('T43E','jp-newsletter')],`(async()=>{
 const sys=AIAE.ctx().sys,owner=sys.approvers.businessOwner,other=AIAE.workspace(sys.workspaceId).members.map(m=>m.userId).find(id=>id!==owner&&(AIAE.person(id).roles[sys.workspaceId]||[]).some(r=>r!=='viewer'));
 sys.stageApprovers={design:{techLead:other}};AIAE.rerender();await new Promise(r=>setTimeout(r,100));
 const card=()=>document.querySelector('[data-tour="design-gate"]'),buttons=()=>card().querySelectorAll('[data-action="demo-approval-open"]');const two=buttons().length===2;
 buttons()[0].click();document.querySelector('dialog[open] form').requestSubmit();await new Promise(r=>setTimeout(r,250));
 const pending=buttons().length===1&&!card().textContent.includes('What was approved');
 buttons()[0].click();document.querySelector('dialog[open] form').requestSubmit();await new Promise(r=>setTimeout(r,250));
 return {two,pending,complete:buttons().length===0&&card().textContent.includes('What was approved'),isolated:AIAE.model.stageApprovers(sys,'requirements').techLead===owner};
 })()`,9960);rows.forEach(r=>Object.entries(r.eval).forEach(([k,v])=>assert.equal(v,true,k+': '+JSON.stringify(r.eval))));
});
test('saved case approvals show the shared approver once',()=>{
 const rows=browser(['jp-newsletter','in-lead-nurturing'].map(sys=>url('T30B',sys)),`(()=>{AIAE.preview=false;AIAE.rerender();return {count:document.querySelectorAll('.p-reqcases-reviewer').length};})()`,9961);
 rows.forEach(r=>assert.equal(r.eval.count,1,r.page));
});
