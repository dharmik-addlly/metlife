const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
const root=path.resolve(__dirname,'..');
function browser(expression,port,width=1440,extra=""){const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','900','--shots','/tmp/metlife-lifecycle-review','--wait','650','--eval',expression,'synthetic-data.html?sys=jp-newsletter&at=context.ready&u=1&coach=0'+extra],{cwd:root,encoding:'utf8',maxBuffer:12e6});assert.equal(run.status,0,run.stdout+run.stderr);const r=JSON.parse(run.stdout)[0];assert.equal(r.eval.evalError,undefined,JSON.stringify(r.eval));assert.equal(r.overflowX,false);return r.eval;}
// Upstream decisions are isolated fixtures; generation, forms, validation, approval and persistence are production code.
const fixture=`
 const A=AIAE;A.preview=false;const transitions=[];A.nav.go=(page,params)=>transitions.push({page,params});
 A.design.currentSignoff=()=>true;A.requirementsModel.currentCasesApproval=()=>true;A.workflow.currentPrototypeApproval=()=>true;
 A.dataDesignModel.currentModelApproval=()=>true;
 A.dataDesignModel.lib=()=>({entities:[{id:'auth',title:'Authentication'},{id:'lead',title:'Leads'}]});
 A.dataDesignModel.modelVersion=sys=>sys.erFixture;
 A.store.commit('Install reviewed ER fixture',state=>{const s=state.systems[A.ctx().sys.id];const user=state.session.userId;
 s.stageApprovers={context:user,requirements:user,data:user,design:user,cases:user,prototype:user,synthetic:user,plan:user,test:user,golive:user};
 ['context','repoBaseline','requirements','data','design','testCases'].forEach(k=>{s.gates[k].status='approved';});s.gates.synthetic.status='ready';
 s.erFixture={id:1,basis:'fixture',fields:{'auth.id':{ref:'auth.id',decision:'include',type:'integer',key:'pk',nullable:'no'},'auth.email':{ref:'auth.email',decision:'include',type:'email',nullable:'no',unique:'yes'},'lead.id':{ref:'lead.id',decision:'include',type:'integer',key:'pk',nullable:'no'},'lead.auth_id':{ref:'lead.auth_id',decision:'include',type:'integer',references:'auth.id',nullable:'no'},'lead.title':{ref:'lead.title',decision:'include',type:'text',nullable:'no',values:['Newsletter','Consultation']}},relations:{owner:{from:'lead.auth_id',to:'auth.id',cardinality:'many-one'}}};});
 A.rerender();const wait=()=>new Promise(r=>setTimeout(r,90));
`;
test('ER data generates automatically, previews and approves; regeneration preserves history',()=>{
 const r=browser(`(async()=>{${fixture}
 await wait();await wait();const names=A.aiaeStages().map(s=>s.label),sys=()=>A.store.get().systems[A.ctx().sys.id],S=A.syntheticData,v=S.current(sys());
 const generated={lead:v.tables.lead.length,auth:v.tables.auth.length,preview:document.querySelector('[data-tour="synthetic-preview"]').textContent};
 const actions=document.querySelector('.sd-preview-actions');
 const download=actions.querySelector('[data-action="sd-download"]'),regenerate=actions.querySelector('[data-action="sd-generate"]');
 const downloadLeft=download.getBoundingClientRect().right<=regenerate.getBoundingClientRect().left&&download.offsetTop===regenerate.offsetTop;
 const simple=Object.keys(A.ctx().page.views).join(',')==='data'&&document.querySelectorAll('[data-action="sd-download"]').length===1&&!document.querySelector('.sd-sources,.sd-page input[type=file],[data-action="sd-use-sample"],[data-action="sd-validate"]');
 const passed=sys().syntheticData.validation.ok&&v.tables.lead.every((row,index)=>row.title===['Newsletter','Consultation'][index%2]),enabled=document.querySelector('[data-action="sd-approve"]').getAttribute('aria-disabled')!=='true';
 const picker=document.querySelector('[aria-label="Preview ER table"]');picker.value='lead';picker.dispatchEvent(new Event('change',{bubbles:true}));await wait();const preview=document.querySelector('.sd-preview').textContent.includes('50 records in Leads');
 document.querySelector('[data-action="sd-approve"]').click();await wait();const approved=S.currentApproval(sys()),cleanApproval=document.querySelector('.wf-decision').textContent.includes('Dataset approved')&&!document.querySelector('[data-action="sd-approve"]');
 const persisted=JSON.parse(localStorage.getItem(A.store.key)).systems[sys().id].syntheticData.currentId;
 A.rerender();await wait();const unchanged=sys().syntheticData.versions.length===1&&S.currentApproval(sys());
 document.querySelector('[data-action="sd-generate"]').click();await wait();
 return {names,generated,simple,downloadLeft,passed,enabled,preview,approved,cleanApproval,persisted,unchanged,advanced:transitions.some(t=>t.page==='interactive-prototype'&&t.params.view==='prototype'&&t.params.sys===sys().id),versions:sys().syntheticData.versions.length,freshApprovalRequired:!S.currentApproval(sys())&&sys().syntheticData.validation.ok,history:sys().syntheticData.approvals.length===1,overflow:document.documentElement.scrollWidth>innerWidth};})()`,9471);
 assert.deepEqual(r.names,['Context','Requirements','Data Design','Solution Design','Test Cases','Synthetic Data','Interactive preview','Build Plan','Build','Application Testing & Handover']);assert.equal(r.generated.lead,50);assert.equal(r.generated.auth,4);assert.ok(r.generated.preview.includes('Data preview'));for(const k of ['simple','downloadLeft','passed','enabled','preview','approved','cleanApproval','unchanged','freshApprovalRequired','advanced','history'])assert.equal(r[k],true,k);assert.equal(r.persisted,1);assert.equal(r.versions,2);assert.equal(r.overflow,false);
});
test('mobile previews existing approvals and regenerates without a file upload',()=>{
 const r=browser(`(async()=>{${fixture}
 await wait();await wait();
 const S=A.syntheticData, sys=()=>A.ctx().sys, badge=()=>document.querySelector('.sd-dataset-meta .wf-badge')?.textContent;
 const oldRouteUsesGenerated=badge()==='AIAE generated'&&!!document.querySelector('.sd-preview-actions [data-action="sd-download"]')&&!document.querySelector('.sd-sources,.sd-page input[type=file]');
 A.store.commit('Restore a previously uploaded and approved dataset',state=>{
  const project=state.systems[sys().id];
  const records=S.current(project).tables.auth.map(row=>({...row,email:'archived-'+row.email}));
  S.importRows(project,records,'auth');
  S.validate(project);
  S.approve(project,state.session.userId);
 });
 A.rerender();await wait();
 const legacy=S.current(sys()),snapshot=JSON.stringify(legacy),version=legacy.id;
 const legacyApproved=legacy.origin==='uploaded'&&badge()==='Uploaded data'&&S.currentApproval(sys())&&!!document.querySelector('.sd-preview tbody tr');
 document.querySelector('[data-action="sd-generate"]').click();await wait();
 const regenerated=S.current(sys()).id===version+1&&S.current(sys()).origin==='generated'&&sys().syntheticData.validation.ok&&badge()==='AIAE generated';
 const historyRetained=JSON.stringify(sys().syntheticData.versions.find(item=>item.id===version))===snapshot&&sys().syntheticData.approvals.some(approval=>approval.version===version);
 return {oldRouteUsesGenerated,legacyApproved,regenerated,historyRetained};})()`,9472,390,'&source=uploaded');
 for(const [key,value] of Object.entries(r))assert.equal(value,true,key);
});
