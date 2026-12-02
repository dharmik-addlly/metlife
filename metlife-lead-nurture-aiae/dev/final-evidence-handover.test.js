const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),source=fs.readFileSync(path.join(__dirname,'delivery-experience.test.js'),'utf8');
const fixture=JSON.parse(source.slice(source.indexOf('const fixture=')+14,source.indexOf(';\nfunction browser')));
function browser(body,{port,width=1440,shot=''}={}){
 const args=['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','1000','--wait','650'];if(shot)args.push('--shots',shot);
 args.push('--eval','(async()=>{'+fixture+body+'})()','http://localhost:5175/test.html?sys=jp-newsletter&view=final&at=build.running&u=1&coach=0');
 const run=spawnSync(process.execPath,args,{cwd:root,encoding:'utf8',maxBuffer:16e6});assert.equal(run.status,0,run.stdout+run.stderr);const report=JSON.parse(run.stdout)[0];assert.ok(report.eval,run.stdout);assert.equal(report.eval.evalError,undefined,JSON.stringify(report.eval));assert.deepEqual(report.errors,[]);return report.eval;
}
const wait=`const delay=ms=>new Promise(r=>setTimeout(r,ms));async function finished(){for(let i=0;i<500&&(!sys().deliveryFinal||sys().deliveryFinal.status==='running'||B.active(sys()));i++)await delay(40);}`;
test('final regression starts automatically once, preserves approval, and shows all scoped results',()=>{
 const r=browser(wait+`
 await B.start(sys());await finished();const f=sys().deliveryFinal,passed=B.finalPassed(sys());
 A.rerender();A.rerender();await delay(150);const once=sys().deliveryFinal===f&&!(sys().deliveryFinalHistory||[]).length;
 A.nav.setView('evidence');await delay(150);
 const counters=[...document.querySelectorAll('.delivery-test-stats strong')].map(e=>Number(e.textContent)),realCounts=[f.results.filter(c=>c.status==='passed').length,0,A.workflow.handover(sys()).businessUat.length];
 const suite=document.querySelector('[data-result-suite]'),filter=document.querySelector('[data-result-status]'),search=document.querySelector('[data-result-search]');
 filter.value='failed';filter.dispatchEvent(new Event('change',{bubbles:true}));const empty=document.querySelector('[data-result-rows]').textContent.includes('No matching results');
 filter.value='all';filter.dispatchEvent(new Event('change',{bubbles:true}));let count=document.querySelectorAll('[data-result-rows] tr').length;while(!document.querySelector('[data-result-next]').disabled){document.querySelector('[data-result-next]').click();count+=document.querySelectorAll('[data-result-rows] tr').length;}
 suite.value='cases';suite.dispatchEvent(new Event('change',{bubbles:true}));const unrun=[...document.querySelectorAll('[data-result-rows] .delivery-status')].every(e=>e.textContent==='Not run');
 search.value='TC-REQ-09';search.dispatchEvent(new Event('input',{bubbles:true}));const searchable=document.querySelector('[data-result-count]').textContent.includes('of 1 results');
 document.querySelector('[data-action="delivery-result-detail"]').click();await delay(100);const actualBlank=document.querySelector('dialog').textContent.includes('Actual results and sign-off are blank');document.querySelector('dialog [data-action="close-overlay"]').click();await delay(250);
 A.store.commit('Approve test evidence',()=>B.approveEvidence(sys(),'u-aiko'));A.nav.setView('final');await delay(180);const preserved=sys().deliveryFinal===f&&sys().gates.uatRelease.status==='approved';
 const old=sys().deliveryFinal;A.store.commit('Simulate interrupted saved final run',()=>{old.status='running';sys().test.final.status='running';});A.rerender();await finished();const recovered=B.finalPassed(sys())&&sys().deliveryFinal!==old;
 return {recovered,passed,once,counters,realCounts,empty,count,total:f.results.length,unrun,searchable,actualBlank,preserved,audit:A.selftest()};
 `,{port:9851});
 for(const k of ['recovered','passed','once','empty','unrun','searchable','actualBlank','preserved'])assert.equal(r[k],true,k);assert.deepEqual(r.counters,r.realCounts);assert.equal(r.count,r.total);assert.deepEqual(r.audit.deadControls,[]);
});
test('failed final assertions show failure details and stay failed until explicit retry',()=>{
 const r=browser(wait+`
 const run=B.current(sys());run.files['prototype-runtime/checks.js']=run.files['prototype-runtime/checks.js'].replace("assert(D.priority(l,0.8)==='Handoff');","assert(false,'Advisor handoff assertion failed');");
 await B.start(sys());await finished();const f=sys().deliveryFinal,failed=f.status==='failed'&&sys().test.final.status==='failed'&&!A.testLib.finalDone(sys())&&!B.finalPassed(sys());
 A.rerender();await delay(120);
 const noApprove=document.querySelector('.delivery-testing .c-btn--approve')?.getAttribute('aria-disabled')==='true'&&!document.querySelector('.delivery-test-banner [data-action="delivery-evidence-download"]');
 const noAutoRetry=sys().deliveryFinal===f&&!(sys().deliveryFinalHistory||[]).length;
 A.nav.setView('evidence');await delay(150);const filter=document.querySelector('[data-result-status]');filter.value='failed';filter.dispatchEvent(new Event('change',{bubbles:true}));
 const finalNav=[...document.querySelectorAll('.s-rail__sub')].find(e=>e.textContent.includes('Application testing')),notDone=!!finalNav&&finalNav.dataset.status!=='done';
 const text=document.querySelector('[data-result-rows]').textContent,counters=[...document.querySelectorAll('.delivery-test-stats strong')].map(e=>Number(e.textContent));
 document.querySelector('[data-action="delivery-result-detail"]').click();await delay(100);const details=document.querySelector('dialog').textContent,canDownload=!!document.querySelector('[data-action="delivery-evidence-download"]');
 document.querySelector('dialog [data-action="close-overlay"]').click();await delay(250);A.nav.setView('final');document.querySelector('[data-action="delivery-final-run"]').click();await finished();const retried=sys().deliveryFinal!==f&&sys().deliveryFinalHistory.length===1;
 return {notDone,retried,failed,noAutoRetry,actualFailure:text.includes('Advisor handoff assertion failed'),details:details.includes('Failure details')&&details.includes('Advisor handoff assertion failed'),failedCount:counters[1],canDownload,noApprove};
 `,{port:9852});
 for(const k of ['notDone','retried','failed','noAutoRetry','actualFailure','details','canDownload','noApprove'])assert.equal(r[k],true,k);assert.equal(r.failedCount,1);
});
for(const width of [1440,390])test('handover previews show real artifacts, support maximize and preserve data ('+width+'px)',()=>{
 const r=browser(wait+`
 await B.start(sys());await finished();A.nav.setView('handover');await delay(150);
 const before=JSON.stringify({data:S.current(sys()),final:sys().deliveryFinal,uat:A.workflow.handover(sys()).businessUat}),buttons=document.querySelectorAll('[data-action="delivery-artifact-preview"]').length;const previews={};
 async function open(kind){document.querySelector('[data-action="delivery-artifact-preview"][data-kind="'+kind+'"]').click();await delay(200);return document.querySelector('dialog[open]');}
 async function close(d){
   const title=d.querySelector('.c-overlay__headtext').getBoundingClientRect(),controls=d.querySelector('.c-overlay__controls').getBoundingClientRect();
   if(title.right>controls.left+1&&title.bottom>controls.top&&title.top<controls.bottom)throw Error('Popup title overlaps controls');
   const scroller=d.querySelector('.delivery-preview-table,.delivery-result-table');
   if(scroller){
     scroller.style.maxHeight='150px';
     const head=scroller.querySelector('thead th'),bodyRows=[...scroller.querySelectorAll('tbody tr')];
     const headerTop=head.getBoundingClientRect().top;
     for(const offset of [80,240]){
       scroller.scrollTop=offset;await delay(30);
       if(!scroller.scrollTop||Math.abs(head.getBoundingClientRect().top-headerTop)>1)throw Error('Column header did not stay pinned');
       for(const row of bodyRows){
         if(Math.abs(row.cells[0].getBoundingClientRect().top-row.cells[1].getBoundingClientRect().top)>1)throw Error('Row label overlaps another row');
       }
     }
   }
   d.querySelector('[data-action="close-overlay"]').click();await delay(250);
 }
 let d=await open('code');for(let i=0;i<200&&!d.querySelector('.delivery-current-file').textContent;i++)await delay(50);
 previews.code=!!d.querySelector('.delivery-current-file').textContent;await close(d);
 d=await open('documents');const picker=d.querySelector('[data-preview-document]');picker.value='documents/requirements.md';picker.dispatchEvent(new Event('change'));const requirements=d.querySelector('pre').textContent;
 previews.documents=requirements.startsWith('# Requirements')&&sys().requirements.items.every(r=>requirements.includes('## '+r.id+' · '));
 let selected;A.deliveryArtifacts.download=(name,body)=>{selected={name,body};};
 d.querySelector('[data-download-document]').click();
 previews.selectedDownload=selected.name==='requirements.md'&&selected.body===requirements;d.querySelector('[data-action="overlay-maximize"]').click();previews.maximized=d.classList.contains('is-maximized');await close(d);
 d=await open('data');const ds=d.querySelector('[data-preview-table]'),table=S.schema(sys()).tables.find(t=>S.current(sys()).tables[t.id].length>=40);ds.value=table.id;ds.dispatchEvent(new Event('change'));d.querySelector('[data-preview-next]').click();previews.data=d.querySelector('tbody tr th').textContent==='11';await close(d);
 d=await open('evidence');previews.evidence=d.querySelectorAll('[data-result-rows] tr').length>0;await close(d);
 d=await open('uat');previews.uat=d.textContent.includes('Actual results, tester and sign-off remain blank')&&d.querySelectorAll('tbody tr').length===Math.min(10,A.workflow.handover(sys()).businessUat.length);await close(d);
 d=await open('prototype');const frame=d.querySelector('iframe');for(let i=0;i<100&&!frame.contentDocument?.querySelector('.jp-auth');i++)await delay(50);previews.prototype=frame.src.includes('experience=template')&&!!frame.contentDocument.querySelector('.jp-auth');await close(d);
 if(innerWidth>600){
   for(const kind of ['code','prototype','data','documents','evidence','uat']){
     const file=new Promise(resolve=>{A.deliveryArtifacts.download=(name,body)=>resolve({name,body});});
     document.querySelector('[data-action="delivery-artifact-download"][data-kind="'+kind+'"]').click();
     const {name,body}=await Promise.race([file,delay(45000).then(()=>{throw Error('Download timed out: '+kind);})]);
     if(kind==='code'||kind==='prototype'){
       const archive=await JSZip.loadAsync(body);
       previews[kind+'Download']=!!archive.file('prototype/index.html')&&!!archive.file('prototype/project-state.js')&&
         (kind==='code'?!!archive.file('reference-application/backend/fastapi_application.py')&&!!archive.file('prototype-runtime/checks.js'):!archive.file('prototype-runtime/checks.js'));
     }else if(kind==='uat'){previews.uatDownload=body===A.deliveryArtifacts.uatCSV(A.workflow.handover(sys()).businessUat);}
     else if(kind==='documents'){
       const archive=await JSZip.loadAsync(body);
       previews.documentsDownload=name.endsWith('.zip')&&!!archive.file('documents/requirements.md')&&!!archive.file('documents/ai-architecture.svg')&&!archive.file(/\.json$/).length;
     }else{
       const book=XLSX.read(body,{type:'array'});
       const records=XLSX.utils.sheet_to_json;
       if(kind==='data'){
         const tables=S.current(sys()).tables;
         previews.dataDownload=name.endsWith('.xlsx')&&Object.keys(tables).every(t=>book.Sheets[t]&&records(book.Sheets[t]).length===tables[t].length);
       }else{
         previews.evidenceDownload=name.endsWith('.xlsx')&&records(book.Sheets['Final regression']).length===sys().deliveryFinal.results.length&&!!book.Sheets['Execution summary'];
       }
     }
   }
   const complete=await JSZip.loadAsync(await A.deliveryArtifacts.zip(sys()));
   const manifest=JSON.parse(await complete.file('manifest.json').async('string'));
   previews.completeZip=true;
   for(const path of ['data/test-data.xlsx','evidence/test-evidence.xlsx']){
     const bytes=await complete.file(path).async('uint8array');
     const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(b=>b.toString(16).padStart(2,'0')).join('');
     previews.completeZip&&=digest===manifest.files.find(f=>f.path===path).hash;
   }
 }
 const after=JSON.stringify({data:S.current(sys()),final:sys().deliveryFinal,uat:A.workflow.handover(sys()).businessUat});return {buttons,previews,immutable:before===after,overflow:document.documentElement.scrollWidth>innerWidth,audit:A.selftest()};
 `,{port:width===1440?9853:9854,width,shot:'/tmp/metlife-testing-handover-'+width});
 assert.equal(r.buttons,6);for(const [k,v]of Object.entries(r.previews))assert.equal(v,true,k);assert.equal(r.immutable,true);assert.equal(r.overflow,false);assert.deepEqual(r.audit.deadControls,[]);
});
