const test=require('node:test');
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const path=require('node:path');
const {readFileSync}=require('node:fs');

test('Startup offers retry only after a loading failure',()=>{
  // Hold startup before boot replaces the loader so both states can be inspected.
  const shell=readFileSync(path.resolve(__dirname,'../index.html'),'utf8')
    .replace(/<script src="assets\/js\/load\.js[^"]*"><\/script>/,'');
  const expression=`(async()=>{
    const frame=document.createElement('iframe');
    const loaded=new Promise(resolve=>frame.onload=resolve);
    frame.srcdoc=${JSON.stringify(shell)};
    document.body.appendChild(frame);
    await loaded;
    const doc=frame.contentDocument, retry=doc.querySelector('[data-startup-retry]'), spinner=doc.querySelector('.jp-loading-spinner');
    const loading={retry:retry.checkVisibility(),spinner:spinner.checkVisibility()};
    frame.contentWindow.metlifeStartupError();
    return {loading,failed:{retry:retry.checkVisibility(),spinner:spinner.checkVisibility()}};
  })()`;
  const run=spawnSync(process.execPath,['dev/smoke.js','--port','9852','--eval',expression,'index.html'],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:60000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  assert.deepEqual(JSON.parse(run.stdout)[0].eval,{loading:{retry:false,spinner:true},failed:{retry:true,spinner:false}});
});

for(const width of [1440,390])test(`Product loading, duplicate protection and recovery (${width}px)`,()=>{
  const expression=`(async()=>{
    const A=AIAE,L=A.productLoading,J=A.japanPrototype,s=J.state(A.ctx()),results={};
    const login=document.querySelector('form[data-kind=login]');
    login.elements.email.value='advisor@example.test';login.elements.password.value='wrong';
    login.requestSubmit();
    results.signingIn=!!document.querySelector('.jp-loading[role=status]')&&document.getElementById('app').inert&&!s.signedIn;
    await L.idle();
    results.invalidLoginRecovers=!document.querySelector('.jp-loading')&&!document.getElementById('app').inert&&!!login.querySelector('.jp-form-error').textContent;
    login.elements.password.value='Demo123!';login.requestSubmit();login.requestSubmit();
    await L.idle();
    results.signedIn=s.signedIn&&A.ctx().params.jpScreen==='dashboard';
    document.querySelector('.jp-sidebar [data-screen=leads]').click();
    results.navigationPending=document.querySelector('.jp-loading').textContent.includes('Loading Leads')&&A.ctx().params.jpScreen==='dashboard';
    await new Promise(resolve=>setTimeout(resolve,120));
    results.pageWaitsForLoader=!!document.querySelector('.jp-loading')&&A.ctx().params.jpScreen==='dashboard'&&!document.querySelector('.jp-register-row');
    await L.idle();
    document.querySelector('main [data-screen=capture]').click();await L.idle();
    const form=document.querySelector('form[data-kind=capture]');
    for(const [name,value]of Object.entries({name:'Loading check',email:'loading@example.test',phone:'090-0000-7777',needs:'Compare protection options.'}))form.elements[name].value=value;
    const count=s.leads.length;
    form.requestSubmit();form.requestSubmit();
    results.createPending=document.querySelector('.jp-loading').textContent.includes('Creating lead')&&s.leads.length===count;
    await new Promise(resolve=>setTimeout(resolve,120));
    results.dataWaitsForLoader=!!document.querySelector('.jp-loading')&&s.leads.length===count;
    await L.idle();
    results.createdOnce=s.leads.length===count+1&&s.leads.filter(lead=>lead.email==='loading@example.test').length===1;
    const transaction=await new Promise(resolve=>{const request=indexedDB.open('metlife-japan-lead-management',1);request.onsuccess=()=>resolve(request.result);});
    const stored=await new Promise(resolve=>{const request=transaction.transaction('workspace').objectStore('workspace').get('current');request.onsuccess=()=>resolve(request.result);});transaction.close();
    results.persistedBeforeReady=stored.leads.some(lead=>lead.email==='loading@example.test');
    const log=console.error;console.error=()=>{};
    const failed=await L.run('Saving changes…',()=>{throw Error('Expected test failure');},true);console.error=log;
    results.failureRecovery=failed===false&&!document.querySelector('.jp-loading')&&!document.getElementById('app').inert&&document.body.textContent.includes('couldn’t complete this action');
    let calls=0,release,entered;
    const started=new Promise(resolve=>{entered=resolve;});
    const task=L.run('Preparing export…',()=>new Promise(resolve=>{release=resolve;entered();}));
    const duplicate=L.run('Preparing export…',()=>{calls++;});
    await started;
    results.onePendingTask=task===duplicate&&calls===0;
    release();await task;
    results.readyAgain=document.getElementById('app').getAttribute('aria-busy')==='false'&&!document.querySelector('.jp-loading');
    return results;
  })()`;
  const run=spawnSync(process.execPath,['dev/smoke.js','--port',String(width===1440?9850:9851),'--width',String(width),'--eval',expression,'index.html'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:60000,maxBuffer:5e6});
  assert.equal(run.status,0,run.stdout+run.stderr);
  for(const report of JSON.parse(run.stdout)){
    assert.equal(report.ok,true,JSON.stringify(report));
    assert.ok(!report.eval.evalError,JSON.stringify(report.eval));
    for(const [key,value]of Object.entries(report.eval))assert.equal(value,true,key);
  }
});
