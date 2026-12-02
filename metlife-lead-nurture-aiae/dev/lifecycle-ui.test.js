const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
const root=path.resolve(__dirname,'..');
function browser(expression,port,width=1440){const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','900','--shots','/tmp/metlife-lifecycle-review','--wait','650','--eval',expression,'synthetic-data.html?sys=jp-newsletter&at=context.ready&u=1&coach=0'],{cwd:root,encoding:'utf8',maxBuffer:12e6});assert.equal(run.status,0,run.stdout+run.stderr);const r=JSON.parse(run.stdout)[0];assert.equal(r.eval.evalError,undefined,JSON.stringify(r.eval));assert.equal(r.overflowX,false);return r.eval;}
// Upstream decisions are isolated fixtures; generation, forms, validation, approval and persistence are production code.
const fixture=`
 const A=AIAE;A.preview=false;const transitions=[];A.nav.go=(page,params)=>transitions.push({page,params});
 A.design.currentSignoff=()=>true;A.requirementsModel.currentCasesApproval=()=>true;A.workflow.currentPrototypeApproval=()=>true;
 A.dataDesignModel.currentModelApproval=()=>true;
 A.dataDesignModel.lib=()=>({entities:[{id:'auth',title:'Authentication'},{id:'lead',title:'Leads'}]});
 A.dataDesignModel.modelVersion=sys=>sys.erFixture;
 A.store.commit('Install reviewed ER fixture',state=>{const s=state.systems[A.ctx().sys.id];const user=state.session.userId;
 s.stageApprovers={context:user,requirements:user,data:user,design:user,cases:user,prototype:user,synthetic:user,plan:user,test:user,golive:user};
 ['context','repoBaseline','requirements','data','design','testCases','preview'].forEach(k=>{s.gates[k].status='approved';});s.gates.synthetic.status='ready';
 s.erFixture={id:1,basis:'fixture',fields:{'auth.id':{ref:'auth.id',decision:'include',type:'integer',key:'pk',nullable:'no'},'auth.email':{ref:'auth.email',decision:'include',type:'email',nullable:'no',unique:'yes'},'lead.id':{ref:'lead.id',decision:'include',type:'integer',key:'pk',nullable:'no'},'lead.auth_id':{ref:'lead.auth_id',decision:'include',type:'integer',references:'auth.id',nullable:'no'},'lead.title':{ref:'lead.title',decision:'include',type:'text',nullable:'no'}},relations:{owner:{from:'lead.auth_id',to:'auth.id',cardinality:'many-one'}}};});
 A.rerender();const wait=()=>new Promise(r=>setTimeout(r,90));
 const finishUpload=async()=>{
  const bar=document.querySelector('dialog[open] [data-upload-progress]');
  if(!bar)throw Error('Upload progress did not open');
  for(let i=0;i<100&&bar.isConnected;i++)await wait();
  if(bar.isConnected)throw Error('Upload progress did not close');
 };
`;
test('ER data generates automatically, previews and approves; regeneration preserves history',()=>{
 const r=browser(`(async()=>{${fixture}
 await wait();await wait();const names=A.aiaeStages().map(s=>s.label),sys=()=>A.store.get().systems[A.ctx().sys.id],S=A.syntheticData,v=S.current(sys());
 const generated={lead:v.tables.lead.length,auth:v.tables.auth.length,preview:document.querySelector('[data-tour="synthetic-preview"]').textContent};
 const simple=Object.keys(A.ctx().page.views).join(',')==='data'&&document.querySelectorAll('.sd-source').length===2&&!document.querySelector('[data-form="sd-generate"]')&&!document.querySelector('[data-action="sd-validate"]');
 const passed=sys().syntheticData.validation.ok,enabled=document.querySelector('[data-action="sd-approve"]').getAttribute('aria-disabled')!=='true';
 const picker=document.querySelector('[aria-label="Preview ER table"]');picker.value='lead';picker.dispatchEvent(new Event('change',{bubbles:true}));await wait();const preview=document.querySelector('.sd-preview').textContent.includes('50 records in Leads');
 document.querySelector('[data-action="sd-approve"]').click();await wait();const approved=S.currentApproval(sys()),cleanApproval=!document.querySelector('.wf-decision');
 const persisted=JSON.parse(localStorage.getItem('aiae.v3in.state')).systems[sys().id].syntheticData.currentId;
 A.rerender();await wait();const unchanged=sys().syntheticData.versions.length===1&&S.currentApproval(sys());
 document.querySelector('[data-action="sd-generate"]').click();await wait();
 return {names,generated,simple,passed,enabled,preview,approved,cleanApproval,persisted,unchanged,advanced:transitions.some(t=>t.page==='plan'&&t.params.sys===sys().id),versions:sys().syntheticData.versions.length,freshApprovalRequired:!S.currentApproval(sys())&&sys().syntheticData.validation.ok,history:sys().syntheticData.approvals.length===1,overflow:document.documentElement.scrollWidth>innerWidth};})()`,9471);
 assert.deepEqual(r.names,['Context','Requirements','Data Design','Solution Design','Test Cases','Interactive Prototype','Synthetic Test Data','Implementation Plan','Build','Application Testing & Handover']);assert.equal(r.generated.lead,50);assert.equal(r.generated.auth,4);assert.ok(r.generated.preview.includes('Data preview'));for(const k of ['simple','passed','enabled','preview','approved','cleanApproval','unchanged','freshApprovalRequired','advanced','history'])assert.equal(r[k],true,k);assert.equal(r.persisted,1);assert.equal(r.versions,2);assert.equal(r.overflow,false);
});
test('existing CSV/JSON uploads retain records, validate automatically and surface errors on mobile',()=>{
 const r=browser(`(async()=>{${fixture}
 await wait();await wait();const S=A.syntheticData;const upload=async(text,name)=>{const file=new File([text],name),transfer=new DataTransfer();transfer.items.add(file);const input=document.querySelector('#sd-upload');input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));await finishUpload();};
 const option=document.querySelector('[name="sd-source"][value="uploaded"]');option.checked=true;option.dispatchEvent(new Event('change',{bubbles:true}));await wait();
 await upload('id,email\\r\\n1,first@example.test\\r\\n2,second@example.test\\r\\n3,third@example.test\\r\\n4,fourth@example.test','auth.csv');
 let sys=A.ctx().sys,v=S.current(sys);const uploaded={origin:v.origin,auth:v.tables.auth.length,lead:v.tables.lead.length,valid:sys.syntheticData.validation.ok};const previous=JSON.stringify(v.tables);
 await upload('{broken','broken.json');const parseError=!!document.querySelector('[role="alert"]')&&JSON.stringify(S.current(A.ctx().sys).tables)===previous;
 const openApprovals=A.prototypeApprovalsOpen;A.prototypeApprovalsOpen=false;
 await upload('id,email\\n1,one@example.test\\n1,two@example.test','auth.csv');const invalid=!A.ctx().sys.syntheticData.validation.ok&&document.querySelector('.wf-decision [aria-disabled="true"]')!==null&&document.querySelector('.wf-validation').textContent.includes('Duplicate primary key');
 A.prototypeApprovalsOpen=openApprovals;
 const valid=JSON.parse(previous);await upload(JSON.stringify({tables:valid}),'existing.json');sys=A.ctx().sys;v=S.current(sys);
 const corrected=sys.syntheticData.validation.ok&&document.querySelector('[data-action="sd-approve"]').getAttribute('aria-disabled')!=='true';
 const uploadFits=[...document.querySelectorAll('.wf-upload>input,.wf-upload>select')].every(el=>el.getBoundingClientRect().right<=document.querySelector('.wf-upload').getBoundingClientRect().right);const version=v.id;document.querySelector('[name="sd-source"][value="generated"]').click();await wait();const kept=S.current(A.ctx().sys).id===version&&S.current(A.ctx().sys).origin==='uploaded';
 return {uploaded,parseError,invalid,corrected,kept,uploadFits,versions:sys.syntheticData.versions.length,overflow:document.documentElement.scrollWidth>innerWidth};})()`,9472,390);
 assert.equal(r.uploaded.origin,'uploaded');assert.equal(r.uploaded.auth,4);assert.equal(r.uploaded.lead,50);assert.equal(r.uploaded.valid,true);for(const k of ['parseError','invalid','corrected','kept','uploadFits'])assert.equal(r[k],true,k);assert.equal(r.versions,4);assert.equal(r.overflow,false);
});

for(const width of [1440,390])test(`Excel XLSX/XLS upload maps ER sheets, preserves types and rejects malformed workbooks (${width}px)`,()=>{
 const r=browser(`(async()=>{${fixture}
 await wait();await wait();const S=A.syntheticData,X=window.XLSX;
 A.store.commit('Add reviewed ER date and boolean fields',state=>{const fields=state.systems[A.ctx().sys.id].erFixture.fields;fields['lead.created_at']={ref:'lead.created_at',decision:'include',type:'date',nullable:'no'};fields['lead.active']={ref:'lead.active',decision:'include',type:'boolean',nullable:'no'};});
 document.querySelector('[data-action="sd-generate"]').click();await wait();
 const original=JSON.parse(JSON.stringify(S.current(A.ctx().sys).tables)),data=JSON.parse(JSON.stringify(original));data.lead.forEach((row,i)=>{row.title='日本のリード '+(i+1);row.created_at=new Date('2026-11-25T00:00:00Z');row.active=i%2===0;});
 const book=X.utils.book_new();for(const [name,rows]of Object.entries(data))X.utils.book_append_sheet(book,X.utils.json_to_sheet(rows),name);
 const option=document.querySelector('[name="sd-source"][value="uploaded"]');option.checked=true;option.dispatchEvent(new Event('change',{bubbles:true}));await wait();
 const previewBadge=()=>document.querySelector('.sd-dataset-meta .wf-badge')?.textContent,download=()=>document.querySelector('[data-action="sd-download"]');
 const emptyUpload=previewBadge()==='Uploaded data'&&!download()&&!document.querySelector('.sd-preview tbody tr');
 document.querySelector('[name="sd-source"][value="generated"]').click();await wait();
 const generatedView=previewBadge()==='AIAE generated'&&!!download()&&!!document.querySelector('.sd-preview tbody tr');
 document.querySelector('[name="sd-source"][value="uploaded"]').click();await wait();
 document.querySelector('[data-action="sd-use-sample"]').click();
 const bar=document.querySelector('dialog[open] [role=progressbar]');
 const startsAtZero=bar?.getAttribute('aria-valuenow')==='0';
 await finishUpload();
 const sampleLoaded=startsAtZero&&previewBadge()==='Uploaded data'&&!!document.querySelector('.sd-preview tbody tr')&&A.ctx().sys.syntheticData.validation.ok;
 const labels=[...document.querySelectorAll('.sd-source strong')].map(el=>el.textContent),accept=document.querySelector('#sd-upload').accept;
 const upload=async(bytes,name)=>{const transfer=new DataTransfer();transfer.items.add(new File([bytes],name));const input=document.querySelector('#sd-upload');input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));await finishUpload();};
 await upload(X.write(book,{type:'array',bookType:'xlsx',compression:true}),'existing.xlsx');
 let sys=A.ctx().sys,v=S.current(sys);const xlsx=previewBadge()==='Uploaded data'&&!download()&&sys.syntheticData.validation.ok&&v.origin==='uploaded'&&v.tables.auth.length===4&&v.tables.lead.length===50&&v.tables.lead[0].title==='日本のリード 1'&&v.tables.lead[0].created_at==='2026-11-25'&&v.tables.lead[0].active===true;
 await upload(X.write(book,{type:'array',bookType:'biff8'}),'existing.xls');sys=A.ctx().sys;v=S.current(sys);const xls=sys.syntheticData.validation.ok&&v.tables.lead[0].title==='日本のリード 1'&&v.tables.lead[0].created_at==='2026-11-25';
 const single=X.utils.book_new();X.utils.book_append_sheet(single,X.utils.json_to_sheet(original.auth.map(row=>({...row,email:'replacement'+row.id+'@example.test'}))),'Sheet1');await upload(X.write(single,{type:'array',bookType:'xlsx'}),'single.xlsx');const singleTable=S.current(A.ctx().sys).tables.auth[0].email==='replacement1@example.test'&&S.current(A.ctx().sys).tables.lead[0].title==='日本のリード 1';
 const version=S.current(A.ctx().sys).id,bad=X.utils.book_new();X.utils.book_append_sheet(bad,X.utils.aoa_to_sheet([['id','id'],[1,2]]),'auth');await upload(X.write(bad,{type:'array',bookType:'xlsx'}),'duplicate.xlsx');const duplicate=S.current(A.ctx().sys).id===version&&document.querySelector('[role="alert"]').textContent.includes('unique column headers');
 const unknown=X.utils.book_new();X.utils.book_append_sheet(unknown,X.utils.json_to_sheet(original.auth),'auth');X.utils.book_append_sheet(unknown,X.utils.json_to_sheet(original.auth),'unknown');await upload(X.write(unknown,{type:'array',bookType:'xlsx'}),'unknown.xlsx');const unmapped=S.current(A.ctx().sys).id===version&&document.querySelector('[role="alert"]').textContent.includes('Unknown worksheet');
 const oversized=X.utils.book_new();X.utils.book_append_sheet(oversized,X.utils.aoa_to_sheet([['id','email'],...Array.from({length:1001},(_,i)=>[i,'test@example.test'])]),'auth');await upload(X.write(oversized,{type:'array',bookType:'xlsx',compression:true}),'too-many.xlsx');const bounded=S.current(A.ctx().sys).id===version&&document.querySelector('[role="alert"]').textContent.includes('1,000 data rows');
 await upload('broken spreadsheet','broken.xlsx');const malformed=S.current(A.ctx().sys).id===version&&document.querySelector('[role="alert"]').textContent.includes('not a readable Excel');
 return {labels,accept,emptyUpload,generatedView,sampleLoaded,xlsx,xls,singleTable,duplicate,unmapped,bounded,malformed,overflow:document.documentElement.scrollWidth>innerWidth};})()`,width===1440?9473:9474,width);
 assert.deepEqual(r.labels,['AIAE generated','Upload and use existing']);for(const ext of ['.xlsx','.xls','.csv','.json'])assert.ok(r.accept.split(',').includes(ext));for(const key of ['emptyUpload','generatedView','sampleLoaded','xlsx','xls','singleTable','duplicate','unmapped','bounded','malformed'])assert.equal(r[key],true,key);assert.equal(r.overflow,false);
});
