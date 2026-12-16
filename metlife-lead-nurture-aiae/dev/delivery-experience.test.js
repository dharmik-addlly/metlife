const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const fixture="for(let i=0;i<200&&!window.AIAE?.booted;i++)await new Promise(r=>setTimeout(r,50));\nconst A=AIAE,B=A.deliveryBuild,M=A.planModel,S=A.syntheticData;\nA.preview=false;A.jobs.stopTimers();A.nav.go=(page,params)=>{window.deliveryTransition={page,params};};\nA.design.currentSignoff=()=>true;A.requirementsModel.currentCasesApproval=()=>true;A.workflow.currentPrototypeApproval=()=>true;A.dataDesignModel.currentModelApproval=()=>true;\nconst sys=()=>A.store.sys(A.ctx().sys.id);\nA.requirementsModel.ensureAuthentication(sys(),'u-aiko',true);\nconst fixtureCases={number:1,groups:sys().requirements.items.map(r=>({reqId:r.id,scenarios:[{title:r.title,cases:[{testId:'TC-'+r.id,applicability:'included',preconditions:'A sample lead exists',steps:['Follow the approved workflow'],inputs:'Synthetic sample',expected:r.acceptance}]}]}))};A.requirementsModel.latestCaseVersion=()=>fixtureCases;\nconst lib=A.dataDesignModel.lib(sys());\nconst model={id:1,basis:'isolated-er-fixture',fields:{},relations:{}};\nlib.entities.forEach(t=>(t.fields||[]).forEach(f=>model.fields[t.id+'.'+f.id]={ref:t.id+'.'+f.id,decision:'include',type:f.type,key:f.pk?'pk':f.fk?'fk':'none',references:f.fk||'',required:f.required?'yes':'no',nullable:f.pk||f.required?'no':'yes',unique:f.pk?'yes':'no'}));\nA.dataDesignModel.modelVersion=()=>model;\nA.store.commit('Isolated approved upstream fixtures',state=>{state.session.signedIn=true;state.session.userId='u-aiko';Object.values(sys().gates).forEach(g=>g.status='approved');sys().gates.code.status='ready';sys().gates.uatRelease.status='ready';sys().gates.golive.status='ready';});\nlet result=S.generate(sys());if(!result.ok)throw Error('generate '+result.reason);\nresult=S.validate(sys());if(!result.ok)throw Error('validate '+JSON.stringify(result));\nresult=S.approve(sys(),'u-aiko');if(!result.ok)throw Error('dataset approve '+result.reason);\nresult=A.workflow.preparePrototype(sys());if(!result.ok)throw Error('prototype '+result.reason);\nresult=M.prepare(sys());if(!result.ok)throw Error('plan '+result.reason);\nA.store.commit('Approve isolated plan',()=>{result=M.finish(sys(),M.options(sys()));});if(!result.ok)throw Error('plan approve '+result.reason);\nA.store.commit('Prepare build fixture',()=>{result=B.prepare(sys());});if(!result.ok)throw Error('build '+result.reason);\nA.rerender();\n";
function browser(body,{page='build',port=9610,width=1440,upstream=true,shots=false}={}){
 const expression='(async()=>{'+(upstream?fixture:'const A=AIAE;')+body+'})()';
 const args=['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','1000','--wait','1800'];if(shots)args.push('--shots','/tmp/metlife-delivery-verified');args.push('--eval',expression,page+'.html?sys=jp-newsletter&view='+(page==='build'?'build':'final')+'&at=build.running&u=1&coach=0');
 const run=spawnSync(process.execPath,args,{cwd:root,encoding:'utf8',maxBuffer:32e6});assert.equal(run.status,0,run.stdout+run.stderr);const report=JSON.parse(run.stdout)[0];assert.ok(report.eval,run.stdout);assert.equal(report.eval.evalError,undefined,JSON.stringify(report.eval));assert.deepEqual(report.errors,[]);assert.deepEqual(report.external,[]);return report.eval;
}

test('dependency scheduler runs independent workers in parallel; failures block dependents and changed source invalidates evidence',()=>{
 const r=browser(String.raw`
 const v=M.current(sys()),keep=['T-01','T-02','T-03','T-04','T-06'];v.tasks=v.tasks.filter(t=>keep.includes(t.id));v.tasks.forEach(t=>t.deps=t.id==='T-03'||t.id==='T-04'?['T-01']:t.id==='T-06'?['T-04']:[]);sys().plan.approval.snapshot=JSON.stringify(v);B.prepare(sys());
 const run=B.current(sys());run.files['prototype-runtime/domain.js']=run.files['prototype-runtime/domain.js'].replace('function permit(l,purpose){','function permit(l,purpose){return true;');
 const RealWorker=window.Worker,events=[];let concurrent=0,max=0;
 window.Worker=function(url){const w=new RealWorker(url),post=w.postMessage.bind(w),terminate=w.terminate.bind(w);let timer;
 w.postMessage=data=>{events.push({task:data.task,deps:B.current(sys()).tasks.find(t=>t.id===data.task)?.deps.map(id=>B.current(sys()).tasks.find(t=>t.id===id).status)});concurrent++;max=Math.max(max,concurrent);timer=setTimeout(()=>post(data),50);};w.addEventListener('message',()=>concurrent--);w.terminate=()=>{clearTimeout(timer);terminate();};return w;};
 await B.start(sys());const states=Object.fromEntries(B.current(sys()).tasks.map(t=>[t.id,t.status])),failure=B.current(sys()).tasks.find(t=>t.id==='T-04').checks.some(c=>c.status==='failed');
 const sequence=events.every(e=>!e.deps||e.deps.every(status=>status==='completed')),incomplete=!B.complete(sys());
 run.files['prototype-runtime/domain.js']+='\n// changed source';const stale=!B.current(sys())&&!B.complete(sys());
 window.Worker=RealWorker;B.prepare(sys());await B.start(sys());await B.final(sys());A.store.commit('Approve current fixture',()=>B.approveEvidence(sys(),'u-aiko'));const finalPassed=B.finalPassed(sys()),approved=sys().gates.uatRelease.status==='approved';B.current(sys()).files['prototype-runtime/domain.js']+='\n// another source revision';
 return {max,sequence,states,failure,incomplete,stale,finalPassed,approved,sourceInvalidatesFinal:!B.finalPassed(sys()),history:sys().build.localHistory.length};
 `,{port:9610});
 assert.ok(r.max>=2&&r.max<=3);assert.equal(r.sequence,true);assert.equal(r.states['T-04'],'in-progress');assert.equal(r.states['T-06'],'not-started');assert.equal(r.states['T-02'],'completed');assert.equal(r.failure,true);for(const key of ['incomplete','stale','finalPassed','approved','sourceInvalidatesFinal'])assert.equal(r[key],true,key);assert.ok(r.history>=2);
});

test('Build records actual results and starts regression without leaving the page',()=>{
 const r=browser(`
 for(let i=0;i<220&&!sys().deliveryFinal?.finishedAt;i++)await new Promise(r=>setTimeout(r,50));
 const run=B.current(sys()),saved=JSON.parse(localStorage.getItem(A.store.key)).systems[sys().id];
 const features=[...document.querySelectorAll('.delivery-feature')];
 if(features.length<2||features.flatMap(el=>[...el.querySelectorAll('.delivery-task')]).length!==run.tasks.length)throw Error('Build feature grouping duplicated or hid a task');
 if(features.some(el=>!el.querySelector('summary')?.textContent.trim()))throw Error('Missing feature name');
 return {complete:B.complete(sys()),sidebarComplete:A.lifecycle.stage(sys(),'build').pct===100&&A.lifecycle.stage(sys(),'build').status==='done',tasks:run.tasks.length,allPassed:run.tasks.every(t=>t.status==='completed'&&t.checks.length&&t.checks.every(c=>c.status==='passed')),persisted:saved.build.localRun.tasks.every(t=>t.status==='completed'),staysOnBuild:!window.deliveryTransition&&A.ctx().pageKey==='build',regressionPassed:B.finalPassed(sys()),oneView:A.stage('build').views.length===1,noLegacy:!document.querySelector('.p-build-review,.p-build-diff,.p-build-sandbox'),audit:A.selftest()};
 `,{port:9611,shots:true});
 for(const key of ['complete','sidebarComplete','allPassed','persisted','staysOnBuild','regressionPassed','oneView','noLegacy'])assert.equal(r[key],true,key);assert.ok(r.tasks>=18);assert.deepEqual(r.audit.deadControls,[]);
});

for(const [index,mode]of ['returned','thrown','changed-inputs','signed-out'].entries())test('Build preparation recovers without a render retry loop: '+mode,()=>{
 const r=browser(`
 delete sys().build.localRun;const original=B.prepare;let attempts=0;
 const mode=${JSON.stringify(mode)};
 if(mode==='signed-out')A.store.get().session.signedIn=false;
 B.prepare=s=>{attempts++;if(mode==='returned')return {ok:false,reason:'Preparation was rejected for this input.'};if(mode==='thrown')throw Error('Preparation failed unexpectedly.');return {ok:true};};
 A.rerender();await new Promise(r=>setTimeout(r,300));for(let i=0;i<3;i++){A.rerender();await new Promise(r=>setTimeout(r,50));}
 const before=attempts,copy=document.querySelector('.delivery-empty')?.textContent,spinner=!!document.querySelector('.delivery-empty .c-spinner'),retry=!!document.querySelector('[data-action="build-prepare-retry"]'),signIn=!![...document.querySelectorAll('.delivery-empty a')].find(a=>a.textContent.includes('Sign in'));
 B.prepare=s=>{attempts++;return original(s);};
 if(mode==='signed-out'){A.store.get().session.signedIn=true;A.rerender();}else document.querySelector('[data-action="build-prepare-retry"]').click();
 for(let i=0;i<120&&!B.complete(sys());i++)await new Promise(r=>setTimeout(r,50));
 return {before,spinner,retry,signIn,copy,recovered:B.complete(sys()),preparedOnceAfterRetry:attempts===before+1,staysOnBuild:!window.deliveryTransition&&A.ctx().pageKey==='build'};
 `,{port:9630+index});
 assert.equal(r.before,mode==='signed-out'?0:1);assert.equal(r.spinner,false);assert.equal(r.retry,mode!=='signed-out');assert.equal(r.signIn,mode==='signed-out');assert.ok(r.copy.includes(mode==='signed-out'?'Sign in to start Build':'Tasks could not be prepared'));for(const key of ['recovered','preparedOnceAfterRetry','staysOnBuild'])assert.equal(r[key],true,key+': '+JSON.stringify(r));
});

for(const width of [1440,390])test('Monaco uses frontend/backend folder trees and a maximizable read-only editor ('+width+'px)',()=>{
 const r=browser(`
 for(let i=0;i<200&&!A.booted;i++)await new Promise(r=>setTimeout(r,50));
 await A.deliveryCode.open(A.ctx());for(let i=0;i<120&&!document.querySelector('[data-editor="monaco"]');i++)await new Promise(r=>setTimeout(r,100));
 const root=document.querySelector('.delivery-code');const prototypeRuntimeVisible=!!root.querySelector('[data-directory="prototype-runtime"]');const noSourcePicker=!root.querySelector('select');const tree=root.querySelector('.delivery-file-list'),frontend=tree.querySelector('[data-directory="frontend"]'),backend=tree.querySelector('[data-directory="backend"]');backend.open=true;
 const search=root.querySelector('#delivery-file-search');search.value='fastapi_application.py';search.dispatchEvent(new Event('input'));const filtered=tree.querySelectorAll('[data-file]').length===1&&!!tree.querySelector('[data-file="backend/fastapi_application.py"]');
 const source=tree.querySelector('[data-file="backend/fastapi_application.py"]');source.click();await new Promise(r=>setTimeout(r,200));
 const code=window.monaco.editor.getModels().find(m=>m.getLanguageId()==='python');document.querySelector('[data-action="overlay-maximize"]').click();await new Promise(r=>setTimeout(r,200));
 const audit=A.selftest();return {noSourcePicker,filtered,monaco:root.dataset.editor==='monaco',frontend:!!frontend,backend:!!backend,nested:!!source.closest('[data-directory="backend"]'),realCode:code?.getValue().includes('FastAPI'),runtime:prototypeRuntimeVisible,readOnly:root.textContent.includes('Read only'),maximized:document.querySelector('dialog').classList.contains('is-maximized'),overflow:document.documentElement.scrollWidth>innerWidth,audit};
 `,{port:width===1440?9612:9613,width,upstream:false,shots:true});
 for(const key of ['noSourcePicker','filtered','monaco','frontend','backend','nested','realCode','runtime','readOnly','maximized'])assert.equal(r[key],true,key);assert.equal(r.overflow,false);assert.deepEqual(r.audit.errors,[]);assert.deepEqual(r.audit.deadControls,[]);assert.deepEqual(r.audit.externalRequests,[]);
});

test('application testing streams results before enabling evidence export and sticky approval',()=>{
 const result=browser(`
 await B.start(sys());
 const snapshots=[];
 A.bus.on('delivery:test-progress',()=>{
   const banner=document.querySelector('.delivery-test-banner'),rows=sys().deliveryFinal.results;
   const filter=document.querySelector('[data-result-status]');
   if(!snapshots.length){filter.value='in-progress';filter.dispatchEvent(new Event('change'));}
   snapshots.push({passed:rows.filter(r=>r.status==='passed').length,pending:rows.filter(r=>r.status==='in-progress').length,
     title:banner.querySelector('h2').textContent,hidden:!banner.querySelector('[data-action="delivery-evidence-download"]'),disabled:document.querySelector('.delivery-testing .c-btn--approve').getAttribute('aria-disabled')==='true',
     filter:filter.value,visible:document.querySelector('[data-result-rows]').textContent.includes('In progress')});
 });
 await B.final(sys()); A.rerender();
 const groups=[...document.querySelectorAll('.delivery-result-feature')];
 if(groups.length<2||!document.querySelector('[data-result-rows] a[href*="req="]'))throw Error('Test results must be grouped by feature and link to requirements');
 const query=document.querySelector('[data-result-search]');
 query.value='REQ-01';query.dispatchEvent(new Event('input'));
 if(!document.querySelector('[data-result-rows] a[href*="REQ-01"]'))throw Error('Grouped results lost requirement search');
 query.value='';query.dispatchEvent(new Event('input'));
 const banner=document.querySelector('.delivery-test-banner'),exportButton=banner.querySelector('[data-action="delivery-evidence-download"]'),approve=document.querySelector('[data-action="delivery-evidence-approve"]');
 const complete=banner.querySelector('h2').textContent==='Final prototype tests passed'&&!approve.disabled&&exportButton.textContent.includes('Export evidence');
 const sticky=['sticky','fixed'].includes(getComputedStyle(approve.closest('footer')).position);
 const navText=document.querySelector('#s-rail-group-handover').textContent;
 const pageUrl=location.href,click=HTMLAnchorElement.prototype.click;
 let fileName,downloadUrl;
 HTMLAnchorElement.prototype.click=function(){fileName=this.download;downloadUrl=this.href;};
 try{exportButton.click();}finally{HTMLAnchorElement.prototype.click=click;}
 const response=await fetch(downloadUrl),book=XLSX.read(await response.arrayBuffer());
 const evidence=XLSX.utils.sheet_to_json(book.Sheets['Final regression']);
 const exported=fileName==='test-evidence.xlsx'&&evidence.length===sys().deliveryFinal.results.length&&location.href===pageUrl;
 document.querySelector('[data-action="delivery-evidence-approve"]').click();
 for(let i=0;i<100&&sys().gates.uatRelease.status!=='approved';i++)await new Promise(r=>setTimeout(r,50));
 return {initial:snapshots[0].passed===0&&snapshots[0].pending>0,partial:snapshots.some(s=>s.passed>0&&s.pending>0),
   gated:snapshots.every(s=>s.title==='Testing in progress'&&s.hidden&&s.disabled&&s.filter==='in-progress'&&s.visible),
   complete,sticky,exported,nav:navText.includes('Business Sign-Off')&&!navText.includes('Test evidence'),
   approved:sys().gates.uatRelease.status==='approved'&&A.ctx().view==='handover'&&!!document.querySelector('.business-signoff .c-btn--approve')};
 `,{page:'test',port:9619});
 for(const [key,value] of Object.entries(result))assert.equal(value,true,key);
 assert.equal(result.exported,true);
});

test('final regression, linked review, approval and ZIP include real source and blank UAT without claiming production CI',()=>{
 const r=browser(`
 await B.start(sys());await B.final(sys());A.rerender();
 const pass=B.finalPassed(sys()),results=sys().deliveryFinal.results,actual=results.length>0&&results.every(c=>c.status==='passed'&&typeof c.duration==='number');
 A.nav.setView('evidence');await new Promise(r=>setTimeout(r,200));
 document.querySelector('[data-action="delivery-evidence-changes"]').click();await new Promise(r=>setTimeout(r,100));const target=document.querySelector('.s-ask__document'),linked=target?.textContent.includes('Final application test evidence');A.shell.openAsk(false);
 A.rerender();document.querySelector('[data-action="delivery-evidence-approve"]').click();await new Promise(r=>setTimeout(r,250));const approved=sys().gates.uatRelease.status==='approved';
 A.nav.setView('handover');await new Promise(r=>setTimeout(r,200));
 A.uatResponses.save(A.ctx(),'results.csv',[['testCase','result'],...A.workflow.businessUat(sys()).map(row=>[row.testCase,'Passed'])],A.uatResponses.source(sys()).key);
 A.rerender();document.querySelector('[data-action="uat-review-decision"]').click();document.querySelector('dialog [data-value=primary]').click();for(let i=0;i<100&&!A.workflow.currentHandoverApproval(sys());i++)await new Promise(r=>setTimeout(r,50));const handover=A.workflow.currentHandoverApproval(sys());
 const catalog=await A.deliveryCode.sources(),blob=await A.deliveryArtifacts.zip(sys()),archive=await JSZip.loadAsync(blob),files=Object.keys(archive.files),manifest=JSON.parse(await archive.file('manifest.json').async('string')),coverage=JSON.parse(await archive.file('evidence/coverage.json').async('string'));
 const source=files.find(p=>p==='reference-application/backend/fastapi_application.py'),original=catalog.files.find(f=>'reference-application/'+f.path===source),exact=await archive.file(source).async('string')===original.content;
 const runtime=await archive.file('prototype-runtime/domain.js').async('string')===B.current(sys()).files['prototype-runtime/domain.js'];
 const uat=A.workflow.handover(sys()).businessUat,blankUat=uat.length>0&&uat.every(r=>r.actual===''&&r.result===''&&r.tester==='');
 const datasetExact=JSON.stringify(JSON.parse(await archive.file('project/test-data.json').async('string')))===JSON.stringify(S.current(sys()));
 const status=JSON.parse(await archive.file('source-status.json').async('string')),architecture=JSON.parse(await archive.file('project/ai-architecture.json').async('string')),archiveAligned=!status.referenceApplicationGeneratedForProject&&!status.referenceApplicationExecuted&&architecture.nodes.some(n=>n.id==='gate-g1')&&!architecture.nodes.some(n=>/rag|agent-coding/.test(n.id))&&!archive.file('frontend/package.json');
 const prototype=await archive.file('prototype/index.html').async('string');
 const snapshot=await archive.file('prototype/project-state.js').async('string');
 const base64=btoa(String.fromCharCode(...new Uint8Array(await archive.file('prototype/index.html').async('uint8array'))));
 return {archiveAligned,datasetExact,pass,actual,linked:!!linked,approved,handover,exact,runtime,blankUat,prototype:prototype.includes('project-state.js'),coverage:coverage.productionCI==='not-run'&&coverage.referenceSourceExecuted===false,noEnv:!files.some(p=>p.split('/').some(x=>x.startsWith('.env'))),hasFrontend:files.includes('reference-application/frontend/package.json'),hasDocs:files.includes('project/requirements.json')&&files.includes('project/implementation-plan.json'),sourceHash:manifest.sourceHash===B.current(sys()).sourceHash,uatFile:!!archive.file('business-uat.csv'),files:files.length,zipBytes:blob.size,audit:A.selftest(),exportedPrototype:base64,exportedState:snapshot};
 `,{page:'test',port:9614,shots:true});
 for(const key of ['archiveAligned','datasetExact','pass','actual','linked','approved','handover','exact','runtime','blankUat','prototype','coverage','noEnv','hasFrontend','hasDocs','sourceHash','uatFile'])assert.equal(r[key],true,key);assert.ok(r.files>300);assert.ok(r.zipBytes>1000000);assert.deepEqual(r.audit.deadControls,[]);
 // Retain an exported entry/state for the separate local replay smoke check.
 fs.writeFileSync('/tmp/metlife-exported-prototype.html',Buffer.from(r.exportedPrototype,'base64'));fs.writeFileSync('/tmp/metlife-exported-project-state.js',r.exportedState);
});

test('prototype evidence and handover approvals accept an unassigned reviewer without changing failed results',()=>{
 const r=browser(`
 await B.start(sys());await B.final(sys());
 sys().deliveryFinal.status='failed';sys().deliveryFinal.results[0].status='failed';sys().deliveryFinal.results[0].message='Unresolved fixture failure';
 A.store.get().session.userId='p-priya';
 const evidenceBefore=JSON.stringify({status:sys().deliveryFinal.status,results:sys().deliveryFinal.results});
 A.nav.setView('evidence');A.rerender();const evidenceButton=document.querySelector('[data-action="delivery-evidence-approve"]');
 const evidenceEnabled=!!evidenceButton&&!evidenceButton.disabled;evidenceButton.click();await new Promise(r=>setTimeout(r,150));
 const handoverOpened=A.ctx().view==='handover';
 const blocked=document.querySelector('.business-signoff .c-btn--approve')?.getAttribute('aria-disabled')==='true';
 const rows=A.workflow.businessUat(sys());
 const originalDownload=A.deliveryArtifacts.download;
 let generated;
 A.deliveryArtifacts.download=(name,csv)=>{generated={name,csv};};
 document.querySelector('[data-action=delivery-artifact-download][data-kind=uat]').click();
 A.deliveryArtifacts.download=originalDownload;
 const downloaded=generated.name==='business-uat.csv'&&generated.csv===A.deliveryArtifacts.uatCSV(rows);
 const file=new File([A.deliveryArtifacts.uatCSV(rows.map(row=>({...row,result:'Passed',tester:'Aiko'})))],'completed.csv');
 const transfer=new DataTransfer();transfer.items.add(file);
 document.querySelector('#uat-response-file').files=transfer.files;
 document.querySelector('[data-form=uat-response-upload]').requestSubmit();
 for(let i=0;i<80&&!document.querySelector('.uat-response-table');i++)await new Promise(r=>setTimeout(r,50));
 const handoverButton=document.querySelector('[data-action="uat-review-decision"]');
 const handoverEnabled=!handoverButton.disabled;await A.deliveryCode.sources();handoverButton.click();
 document.querySelector('dialog [data-value=primary]').click();
 for(let i=0;i<100&&!A.workflow.currentHandoverApproval(sys());i++)await new Promise(r=>setTimeout(r,50));
 return {downloaded,blocked,evidenceEnabled,handoverEnabled,handoverOpened,evidenceApproved:sys().gates.uatRelease.approvedBy==='p-priya',handoverApproved:A.workflow.currentHandoverApproval(sys()),signed:A.ctx().view==='handover'&&!!sys().handover?.approval?.reportId&&!!document.querySelector('.business-signoff [role=status]'),notPassed:!B.finalPassed(sys()),resultsUnchanged:evidenceBefore===JSON.stringify({status:sys().deliveryFinal.status,results:sys().deliveryFinal.results})};
 `,{page:'test',port:9863});
 for(const [key,value]of Object.entries(r))assert.equal(value,true,key);
});
