const test=require('node:test'), assert=require('node:assert/strict'), {spawnSync}=require('node:child_process'), path=require('node:path');
const root=path.resolve(__dirname,'..');
function smoke(pages,expression,port,width=1440) {
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','900','--wait','800','--eval',expression,...pages],{cwd:root,encoding:'utf8',maxBuffer:12*1024*1024,timeout:120000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  return JSON.parse(run.stdout).map(report=>{assert.ok(!report.eval?.evalError,JSON.stringify(report));assert.deepEqual(report.selftest.errors,[]);return report.eval;});
}
test('logs produce traceable proposals and a preserved lifecycle draft across reloads',()=>{
  const results=smoke(['improvements.html?sys=jp-consult&view=logs&track=business&u=1','improvements.html?sys=jp-consult&view=recommendations&track=business&u=1','requirements.html?sys=jp-consult&view=review&track=business&u=1'],String.raw`(async()=>{
    const A=AIAE,ctx=A.ctx(),wait=()=>new Promise(r=>setTimeout(r,200));
    if(ctx.pageKey==='requirements') {
      const report=ctx.sys.improvements.reports[0],id=report.requests[0].requirementId;
      document.querySelector('[data-action="req-select"][data-req="'+id+'"]').click();await wait();
      return {draft:!!A.requirementsModel.findItem(ctx.sys,id),source:!!document.querySelector('main a[href*="view=logs"], aside a[href*="view=logs"]'),preview:A.preview};
    }
    if(ctx.params.view==='recommendations')return {logs:ctx.sys.improvements.logs.length,reports:ctx.sys.improvements.reports.length,requests:ctx.sys.improvements.reports[0].requests.length,linked:!!document.querySelector('a[href*="req=REQ-"]')};
    const M=A.improvements,sys=ctx.sys;
    A.requirementsModel.ensureVersion(sys);
    const before={versions:JSON.stringify(sys.requirements.versions),approvals:JSON.stringify(sys.requirements.approvals),live:sys.revision.live,context:sys.gates.context.status};
    let rejected=0;
    for(const [text,format] of [['','txt'],['{bad','json'],['[]','json'],['a,b\n1','csv'],['x'.repeat(M.limit+1),'txt']])try{M.parse(text,format);}catch{rejected++;}
    const csv=M.parse('level,message\nERROR,"timeout, retry exhausted"','csv');
    const jsonl=M.parse('{"event":"duplicate"}\n{"event":"ok"}','jsonl');
    let previewBlocked=false; A.preview=true;
    try{M.addLog(sys,'Preview import','timeout','txt',ctx.user.id);}catch{previewBlocked=true;}finally{A.preview=false;}
    const viewerBlocked=!M.canWrite({workspaceId:'ws-in-digital-marketing'},'u-aiko');
    const upload=document.querySelector('[data-form="imp-import"]'),dt=new DataTransfer();
    dt.items.add(new File(['ERROR delivery_failed timeout\nWARN duplicate\nINFO consent_withdrawn suppressed\nWARN handoff_delayed advisor_unavailable\nERROR validation_error missing_required'],'system.log',{type:'text/plain'}));upload.elements.file.files=dt.files;upload.requestSubmit();await wait();
    const log=sys.improvements.logs[0];
    const report=sys.improvements.reports[0], evidence=report.suggestions.every(s=>s.count===1&&s.evidence[0].logId===log.id);
    document.querySelector('[data-action="imp-view-log"]').click();const sourceVisible=document.querySelector('dialog pre').textContent===log.text;A.ui.modal.close();
    const build=document.querySelector('[data-form="imp-build"]');build.elements.request.value='Show a recovery queue with clear ownership.';build.requestSubmit();await wait();
    const request=report.requests[0],version=sys.requirements.version;
    M.build(sys,report.id,report.suggestions[0].id,'Repeated click',ctx.user.id);
    const href=document.querySelector('a[href*="req=REQ-"]').href;
    const quiet=M.addLog(sys,'Successful events','INFO delivered\nINFO handoff completed','txt',ctx.user.id);
    const empty=M.analyze(sys,[quiet.id],'',ctx.user.id);
    A.store.persist();
    return {rejected,csv:csv.length,jsonl:jsonl.length,evidence,sourceVisible,previewBlocked,viewerBlocked,suggestions:report.suggestions.length,empty:empty.suggestions.length,
      duplicate:report.requests.length===1&&sys.requirements.version===version,record:request.requirementId,
      oldVersions:JSON.stringify(sys.requirements.versions.slice(0,-1))===before.versions,oldApprovals:JSON.stringify(sys.requirements.approvals)===before.approvals,
      liveUnchanged:sys.revision.live===before.live,contextApproved:sys.gates.context.status===before.context,requirementsReopened:sys.gates.requirements.status!=='approved',
      downstreamReopened:sys.gates.data.status!=='approved',draftLink:!/[?&](tour|tourId|at|preview)=/.test(href),
      separate:!document.querySelector('nav[aria-label="Improvements"]')&&!document.querySelector('nav[aria-label="Lifecycle"] a[href*="improvements"]'),
      isolated:!A.store.sys('jp-seminar').improvements};
  })()`,9811);
  const r=results[0];assert.equal(r.rejected,5);assert.equal(r.csv,1);assert.equal(r.jsonl,2);assert.equal(r.suggestions,5);assert.equal(r.empty,0);
  for(const key of ['evidence','sourceVisible','previewBlocked','viewerBlocked','duplicate','oldVersions','oldApprovals','liveUnchanged','contextApproved','requirementsReopened','downstreamReopened','draftLink','separate','isolated'])assert.equal(r[key],true,key+': '+JSON.stringify(r));
  assert.deepEqual(results[1],{logs:2,reports:2,requests:1,linked:false});
  assert.deepEqual(results[2],{draft:true,source:true,preview:false});
});
test('upload input, audience access, empty/error/loading views and mobile layout',()=>{
  const pages=['improvements.html?sys=jp-consult&view=logs&u=1',...['full','business','technical','qa'].map(track=>'improvements.html?sys=jp-consult&view=recommendations&track='+track+'&u=1'),...['empty','error','loading'].map(sim=>'improvements.html?sys=jp-consult&view=logs&sim='+sim+'&u=1')];
  for(const width of [1024,390]) {
    const rows=smoke(pages,String.raw`(async()=>{const ctx=AIAE.ctx();if(ctx.params.view!=='logs'||ctx.sim)return {page:ctx.pageKey};const form=document.querySelector('[data-form="imp-import"]'),dt=new DataTransfer();dt.items.add(new File(['[{"event":"timeout"}]'],'application.json',{type:'application/json'}));form.elements.file.files=dt.files;form.requestSubmit();await new Promise(r=>setTimeout(r,200));return {uploaded:ctx.sys.improvements.logs[0].count===1,format:ctx.sys.improvements.logs[0].format};})()`,width===1024?9812:9813,width);
    assert.deepEqual(rows[0],{uploaded:true,format:'json'});for(const row of rows.slice(1))assert.equal(row.page,'improvements');
  }
});

test('an improvement can start before Context approval or a requirements draft exists',()=>{
  const rows=smoke(['systems.html?u=1','improvements.html?sys=improvement-new&view=logs&u=1','improvements.html?sys=improvement-new&view=recommendations&u=1'],String.raw`(async()=>{
    const A=AIAE,ctx=A.ctx(),wait=()=>new Promise(r=>setTimeout(r,150));
    if(ctx.pageKey==='systems'){A.model.createSystem({id:'improvement-new',templateId:'jp-newsletter',overrides:{name:'Improvement review'}});return {created:true};}
    if(ctx.params.view==='recommendations')return {persisted:ctx.sys.improvements.reports[0].requests.length===1,contextLink:!!document.querySelector('main a[href*="context.html"]')};
    const context=ctx.sys.gates.context.status;
    A.store.commit('Start without a requirements draft',st=>{st.systems[ctx.sys.id].requirements.items=[];st.systems[ctx.sys.id].requirements.versions=[];});await wait();
    const upload=document.querySelector('[data-form="imp-import"]'),dt=new DataTransfer();
    dt.items.add(new File(['ERROR delivery_failed timeout\nWARN duplicate\nINFO consent_withdrawn suppressed\nWARN handoff_delayed advisor_unavailable\nERROR validation_error missing_required'],'system.log',{type:'text/plain'}));upload.elements.file.files=dt.files;upload.requestSubmit();await wait();
    const form=document.querySelector('[data-form="imp-build"]'),enabled=!form.querySelector('[type="submit"]').disabled;
    const blankRequest=form.elements.request.value===''&&!!form.elements.request.placeholder&&!form.checkValidity(),requiredMarker=!!form.querySelector('label .c-label__required');
    form.elements.request.value='Add a recovery queue with clear ownership.';form.requestSubmit();await wait();
    const request=ctx.sys.improvements.reports[0].requests[0];
    return {enabled,blankRequest,requiredMarker,contextUnapproved:context!=='approved'&&ctx.sys.gates.context.status===context,draft:!!request&&!!A.requirementsModel.findItem(ctx.sys,request.requirementId),contextLink:!!document.querySelector('main a[href*="context.html"]')};
  })()`,9819);
  assert.deepEqual(rows,[{created:true},{enabled:true,blankRequest:true,requiredMarker:true,contextUnapproved:true,draft:true,contextLink:true},{persisted:true,contextLink:true}]);
});

test('one upload analyzes each log type, keeps history separate and preserves old artifact links',()=>{
  const rows=smoke(['improvements.html?sys=jp-consult&u=1','improvements.html?sys=jp-consult&view=business&u=1','improvements.html?sys=jp-consult&view=recommendations&u=1'],String.raw`(async()=>{
    const A=AIAE,ctx=A.ctx(),M=A.improvements,wait=()=>new Promise(r=>setTimeout(r,250));
    const upload=async(text,name)=>{const form=document.querySelector('[data-form="imp-import"]'),dt=new DataTransfer();dt.items.add(new File([text],name));form.elements.file.files=dt.files;form.requestSubmit();await wait();};
    if(ctx.params.view==='recommendations') {
      const report=ctx.sys.improvements.reports.find(r=>r.category==='business');
      ctx.nav.setView('recommendations',{report:report.id});await wait();
      return {legacyLink:A.ctx().view==='business',artifact:document.querySelector('[data-tour="improvement-artifact"] h2').textContent===report.title};
    }
    if(ctx.view==='business')return {persisted:M.state(ctx.sys).logs.length===2&&reports().length===1,selected:document.querySelector('[aria-current="page"].c-tab')?.textContent||A.ctx().view,artifact:!!document.querySelector('[data-tour="improvement-artifact"]')};
    function reports(){return M.state(ctx.sys).reports.filter(r=>M.category(r)===A.ctx().view);}
    const form=document.querySelector('[data-form="imp-import"]');
    const simple=form.querySelectorAll('input,textarea,select').length===1&&form.elements.file.required&&!form.checkValidity();
    const tabs=[...document.querySelectorAll('.s-viewtabs [role="tab"]')].map(el=>el.textContent.trim());
    const singleNav=!document.querySelector('nav[aria-label="Improvements"]');
    await upload('ERROR timeout','technical.log');
    const technical=M.state(ctx.sys).reports[0],technicalId=technical.id;
    const automatic=technical.category==='technical'&&technical.suggestions[0].id==='recovery'&&!!document.querySelector('[data-tour="improvement-artifact"]');
    delete M.state(ctx.sys).logs[0].category;delete technical.category;A.store.persist();
    ctx.nav.setView('business',{report:null});await wait();
    const separateEmpty=!document.querySelector('[data-tour="improvement-artifact"]')&&!document.querySelector('.p-improvements-history');
    await upload('event,lead\nfollow_up_overdue,test-1\napplication_abandoned,test-2\ntimeout,test-3','business.csv');
    const business=M.state(ctx.sys).reports[1];
    const evidence=business.category==='business'&&business.suggestions.length===2&&business.suggestions.every(s=>s.evidence.every(e=>e.logId===business.logIds[0]));
    const businessHistory=document.querySelector('.p-improvements-history').textContent.includes('business.csv')&&!document.querySelector('.p-improvements-history').textContent.includes('technical.log');
    let mixedBlocked=false;try{M.analyze(ctx.sys,M.state(ctx.sys).logs.map(l=>l.id),'',ctx.user.id);}catch{mixedBlocked=true;}
    await upload('{bad','broken.json');
    const errorShown=!!document.querySelector('[data-error]').textContent&&!document.querySelector('[data-form="imp-import"] button[type="submit"]').disabled;
    const noBadSave=M.state(ctx.sys).logs.length===2&&M.state(ctx.sys).reports.length===2;
    ctx.nav.setView('technical',{report:null});await wait();
    const legacyPreserved=document.querySelector('.p-improvements-history').textContent.includes('technical.log')&&reports()[0].id===technicalId;
    const clean=A.selftest().errors.length===0&&document.documentElement.scrollWidth<=innerWidth;
    return {simple,tabs,singleNav,automatic,separateEmpty,evidence,businessHistory,mixedBlocked,errorShown,noBadSave,legacyPreserved,clean};
  })()`,9820);
  assert.deepEqual(rows[0].tabs,['Technical logs','Business logs']);
  for(const [key,value] of Object.entries(rows[0]))if(key!=='tabs')assert.equal(value,true,key);
  assert.equal(rows[1].persisted,true);assert.equal(rows[1].artifact,true);
  assert.deepEqual(rows[2],{legacyLink:true,artifact:true});
});
