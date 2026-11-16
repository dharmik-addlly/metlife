// Independent Page 08 acceptance check. Run with Node 22+ and installed Edge.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { spawn } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '../../../../..');
const app = path.join(root, 'metlife-lead-nurture-aiae');
const output = path.join(__dirname, 'verified');
fs.mkdirSync(output, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-baseline-verification-'));
const browser = spawn('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', [
  '--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile,
  '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--allow-file-access-from-files', '--no-sandbox', '--disable-gpu', 'about:blank'
], { stdio: 'ignore', windowsHide: true });
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const checks = [], errors = [], external = [], pending = new Map();
const priorChecks = process.argv.includes('--remaining') && fs.existsSync(path.join(output, 'results.json'))
  ? JSON.parse(fs.readFileSync(path.join(output, 'results.json'), 'utf8')).checks : [];
let ws, id = 0, afterCheck = async()=>{};
const timeout = setTimeout(() => { browser.kill(); process.exit(2); }, 180000);
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const key = ++id; pending.set(key, { resolve, reject });
  ws.send(JSON.stringify({ id: key, method, params }));
});
async function evaluate(expression) {
  const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
  return result.result.value;
}
async function navigate(page) {
  const [file, query] = page.split('?');
  await send('Page.navigate', { url: pathToFileURL(path.join(app, file)).href + '?' + (query ? query + '&' : '') + 'freeze=1&coach=0' });
  await pause(700);
  await evaluate('document.fonts.ready.then(()=>true)');
}
async function click(selector) { await evaluate(`(()=>{const element=document.querySelector(${JSON.stringify(selector)});element.focus();element.click()})()`); await pause(140); }
async function shot(name) {
  await evaluate('document.getAnimations().forEach(animation=>{if(animation.effect.getTiming().iterations!==Infinity)animation.finish()})');
  const result = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
  fs.writeFileSync(path.join(output, name + '.png'), Buffer.from(result.data, 'base64'));
}
async function state() {
  for (let attempt=0;attempt<40;attempt++) {
    if(await evaluate('!!(window.AIAE && AIAE.ctx && AIAE.ctx().pageKey)')) break;
    await pause(100);
  }
  return evaluate(`({page:AIAE.ctx().pageKey,session:AIAE.store.session(),marker:AIAE.store.get().verificationMarker,keys:Object.keys(AIAE.store.get().systems),url:location.href})`);
}
async function check(name, run) {
  if(process.argv.includes('--core') && checks.length>=4)return;
  if (priorChecks.includes(name) && true) {
    checks.push(name); console.log('PRIOR PASS ' + name); return;
  }
  await run(); checks.push(name);await afterCheck();console.log('PASS ' + name);
}
(async () => {
  try {
    let port;
    for (let i = 0; i < 100; i++) {
      try { port = Number(fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0]); } catch (_) {}
      if (port) break;
      await pause(100);
    }
    assert.ok(port, 'Edge debugging port available');
    const targets = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json();
    ws = new WebSocket(targets.find(item => item.type === 'page').webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
    ws.onmessage = event => {
      const message = JSON.parse(event.data);
      if (pending.has(message.id)) {
        const call = pending.get(message.id); pending.delete(message.id);
        message.error ? call.reject(new Error(message.error.message)) : call.resolve(message.result);
      } else if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails.text);
      else if (message.method === 'Runtime.consoleAPICalled' && message.params.type === 'error') errors.push(message.params.args.map(a => a.value || a.description).join(' '));
      else if (message.method === 'Network.requestWillBeSent' && !/^(file:|data:|blob:|about:)/.test(message.params.request.url)) external.push(message.params.request.url);
    };
    await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');








    const text=()=>evaluate('document.body.innerText');
    const noOverflow=async()=>assert.equal(await evaluate('document.documentElement.scrollWidth>innerWidth+1'),false);
    let projectId;const route=()=> 'context.html?sys='+projectId+'&view=package';
    const system=()=>evaluate('AIAE.store.get().systems['+JSON.stringify(projectId)+']');
    const setField=async(name,value)=>{await evaluate(`(()=>{const el=document.querySelector('[name='+CSS.escape(${JSON.stringify(name)})+']');if(!el)throw Error('Missing field '+${JSON.stringify(name)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));})()`);await pause(80);};
    const checkpointFile=path.join(output,'checkpoint.json');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await navigate('systems.html');await state();
    if(process.argv.includes('--remaining')&&fs.existsSync(checkpointFile)){
      const saved=JSON.parse(fs.readFileSync(checkpointFile,'utf8'));projectId=saved.projectId;await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');
    }else{
      const saved=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-08/verified/checkpoint.json'),'utf8')),approval=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-08/verified/approval.json'),'utf8'));projectId=saved.projectId;const sys=saved.state.systems[projectId];sys.context.packageVersions=sys.context.packageVersions.filter(v=>v.number<=approval.record.version);sys.context.approval=approval.record;sys.gates.context=approval.gate;sys.gates.repoBaseline.status='not-ready';sys.gates.repoBaseline.signoffs={};sys.gates.repoBaseline.history=[];delete sys.repo.baseline;delete sys.repo.baselineVersions;delete sys.repo.baselineReviews;delete sys.repo.baselineEvidence;delete sys.repo.mainProtected;saved.state.session.userId='u-aiko';await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');
    }
    await navigate(route());await state();afterCheck=async()=>fs.writeFileSync(checkpointFile,JSON.stringify({projectId,state:await evaluate('AIAE.store.get()')},null,2));

    const sheetText=()=>evaluate('document.querySelector("dialog.c-baseline-sheet").innerText');
    const openSheet=async()=>{if(!await evaluate('!!document.querySelector("dialog.c-baseline-sheet")'))await click('[data-action=open-repo-baseline]');};
    const latest=async()=>(await system()).repo.baselineVersions?.at(-1);
    const invokeSign=async(role,number)=>evaluate('AIAE.actions["baseline-sign"](AIAE.ctx(),{dataset:{role:'+JSON.stringify(role)+',version:'+JSON.stringify(String(number))+'}})');
    const evidenceKeys=['readAccess','workingBranch','mainProtection','reviewers'];
    await check('initial sheet and sample connection do not invent access protection or reviewers',async()=>{
      const before=(await system()).context;await openSheet();assert.match(await sheetText(),/no remote access test/);assert.match(await sheetText(),/Use sample connection/);assert.doesNotMatch(await sheetText(),/Read access confirmed|Component owners listed|01c/);assert.equal(await evaluate('AIAE.ui.baselineChecks(AIAE.ctx().sys).filter(x=>x.ok).length'),0);await click('[data-action=baseline-connect]');assert.equal((await system()).repo.status,'connected');assert.equal(await evaluate('AIAE.ui.baselineChecks(AIAE.ctx().sys).filter(x=>x.ok).length'),0);assert.match(await sheetText(),/human.recorded evidence/);assert.deepEqual((await system()).context,before);await noOverflow();await shot('initial-desktop');
    });
    await check('details Cancel validation Save and reload preserve exact local identity',async()=>{
      await openSheet();const before=(await system()).repo;await click('[data-action=baseline-details-edit]');await setField('baseline-name','Unsaved repository');await click('[data-action=baseline-cancel]');assert.deepEqual((await system()).repo,before);await click('[data-action=baseline-details-edit]');await click('[data-action=baseline-details-save]');assert.ok(await evaluate('!!document.querySelector("dialog.c-baseline-sheet [role=alert]")'));assert.equal((await system()).repo.baselineVersions?.length||0,0);await setField('baseline-baseRef','1234567890abcdef1234567890abcdef12345678');await click('[data-action=baseline-details-save]');const v=await latest();assert.equal(v.projectId,projectId);assert.equal(v.number,1);assert.equal(v.details.baseRef,'1234567890abcdef1234567890abcdef12345678');assert.equal(v.by,'u-aiko');assert.ok(v.at);for(const key of evidenceKeys)assert.equal(v.evidence[key].status,'pending');await navigate(route());await state();await openSheet();assert.match(await sheetText(),/1234567890abcdef/);assert.deepEqual(await latest(),v);await shot('saved-details');
    });
    await check('evidence requires text distinguishes failed and pending and saves actual actor',async()=>{
      await openSheet();const v1=await latest();await click('[data-action=baseline-evidence-edit]');await setField('baseline-status-readAccess','passed');await click('[data-action=baseline-evidence-save]');assert.ok(await evaluate('!!document.querySelector("dialog.c-baseline-sheet [role=alert]")'));assert.deepEqual(await latest(),v1);await setField('baseline-status-readAccess','failed');await setField('baseline-note-readAccess','Access review failed: permission request remains open');await click('[data-action=baseline-evidence-save]');assert.equal((await latest()).evidence.readAccess.status,'failed');assert.equal(await evaluate('!!document.querySelector("[data-action=baseline-sign]")'),false);await shot('failed-evidence');await click('[data-action=baseline-evidence-edit]');for(const key of evidenceKeys){await setField('baseline-status-'+key,'passed');await setField('baseline-note-'+key,'Recorded human review evidence for '+key);}await click('[data-action=baseline-evidence-save]');const v=await latest();assert.equal(v.number,3);assert.equal(v.status,'pending');for(const key of evidenceKeys){assert.equal(v.evidence[key].status,'passed');assert.equal(v.evidence[key].by,'u-aiko');assert.ok(v.evidence[key].at);}assert.deepEqual((await system()).repo.baselineVersions[0],v1);assert.ok(await evaluate('AIAE.lifecycle.baselineState(AIAE.ctx().sys,null).ok'));await shot('ready-for-review');
    });
    await check('request review missing reviewers and unauthorized direct calls cannot sign',async()=>{
      await openSheet();const v=await latest();await click('[data-action=baseline-request-review]');const sys=await system();assert.equal(sys.repo.baselineReviewRequest.version,v.number);assert.equal(sys.repo.baselineReviewRequest.by,'u-aiko');assert.deepEqual((await latest()).signoffs,{});const gate=sys.gates.repoBaseline;const rejected=await evaluate('AIAE.lifecycle.approve(AIAE.ctx().sys,"repoBaseline",{by:"p-kenji",role:"prReviewer",baselineVersion:'+v.number+'})');assert.equal(rejected.ok,false);assert.deepEqual((await system()).gates.repoBaseline,gate);await evaluate('AIAE.store.commit("Verification missing reviewer",st=>{st.systems['+JSON.stringify(projectId)+'].approvers.techLead="unknown-person";})');await invokeSign('prReviewer',v.number);assert.deepEqual((await latest()).signoffs,{});assert.equal(await evaluate('AIAE.lifecycle.baselineAssignee(AIAE.ctx().sys,"techLead")'),null);await evaluate('AIAE.store.commit("Restore reviewer",st=>{st.systems['+JSON.stringify(projectId)+'].approvers.techLead='+JSON.stringify(sys.approvers.techLead)+';})');await navigate(route());await state();await openSheet();
    });

    await check('two named role decisions keep first waiting and only final enables explicit continuation',async()=>{
      await openSheet();const v=await latest(),contextBefore=(await system()).context,url=await evaluate('location.href');await evaluate('Promise.all([AIAE.actions["baseline-sign"](AIAE.ctx(),{dataset:{role:"prReviewer",version:"'+v.number+'"}}),AIAE.actions["baseline-sign"](AIAE.ctx(),{dataset:{role:"prReviewer",version:"'+v.number+'"}})])');await pause(350);let sys=await system();assert.equal(sys.gates.repoBaseline.status,'awaiting');assert.equal(Object.keys((await latest()).signoffs).length,1);assert.equal((await latest()).signoffs.prReviewer.by,'u-aiko');assert.ok(!sys.repo.baseline);assert.equal(await evaluate('location.href'),url);assert.match(await sheetText(),/Waiting for.*Technical Lead/);assert.equal(await evaluate('!!document.querySelector("[data-action=baseline-continue]")'),false);assert.ok(!sys.jobs['requirements.generate']);await shot('partial-signoff');
      await evaluate('AIAE.store.commit("Select Technical Lead",st=>{st.session.userId='+JSON.stringify(Array.isArray(sys.approvers.techLead)?sys.approvers.techLead[0]:sys.approvers.techLead)+';})');await navigate(route());await state();await openSheet();await click('[data-action=baseline-sign][data-role=techLead]');await pause(350);sys=await system();const approved=await latest();assert.equal(sys.gates.repoBaseline.status,'approved');assert.equal(approved.status,'verified');assert.equal(approved.verifiedBy,sys.approvers.techLead);assert.equal(Object.keys(approved.signoffs).length,2);assert.equal(approved.signoffs.techLead.version,approved.number);assert.equal(sys.gates.repoBaseline.version,approved.number);assert.equal(await evaluate('AIAE.ui.baselineVerified(AIAE.ctx().sys)'),true);assert.equal(new URL(await evaluate('location.href')).pathname.endsWith('/context.html'),true);assert.ok(!sys.jobs['requirements.generate']);assert.deepEqual(sys.context,contextBefore);await shot('verified-baseline');fs.writeFileSync(path.join(output,'verified-record.json'),JSON.stringify({version:approved,gate:sys.gates.repoBaseline,baseline:sys.repo.baseline},null,2));await click('[data-action=baseline-continue]');await pause(650);assert.match(await evaluate('location.href'),/requirements\.html\?sys=.*view=review/);await navigate(route());await state();await openSheet();
    });
    await check('stale edits and changed Context inputs reject while verified history stays immutable',async()=>{
      await openSheet();const original=await system(),versions=original.repo.baselineVersions,old=versions.at(-1);await click('[data-action=baseline-details-edit]');await setField('baseline-workBranch','aiae/unsaved-stale-branch');await evaluate('AIAE.store.commit("Verification external baseline change",st=>{st.systems['+JSON.stringify(projectId)+'].repo.baseRef="external-new-base";})');assert.equal(await evaluate('AIAE.ui.baselineVerified(AIAE.ctx().sys)'),false);await click('[data-action=baseline-details-save]');assert.match(await sheetText(),/changed|stale|new.*version/i);assert.equal(await evaluate('document.querySelector("[name=baseline-workBranch]").value'),'aiae/unsaved-stale-branch');assert.deepEqual((await system()).repo.baselineVersions,versions);await evaluate('AIAE.actions["baseline-continue"](AIAE.ctx())');await pause(300);assert.match(await evaluate('location.href'),/context\.html/);await evaluate('AIAE.store.commit("Restore baseline reference",st=>{st.systems['+JSON.stringify(projectId)+'].repo.baseRef='+JSON.stringify(original.repo.baseRef)+';})');await click('[data-action=baseline-cancel]');
      await evaluate('AIAE.store.commit("Verification current Context changed",st=>{st.systems['+JSON.stringify(projectId)+'].gates.context.approvedAt++;})');assert.equal(await evaluate('AIAE.ui.baselineVerified(AIAE.ctx().sys)'),false);const blocked=await evaluate('AIAE.lifecycle.approve(AIAE.ctx().sys,"repoBaseline",{by:'+JSON.stringify(original.approvers.techLead)+',role:"techLead",baselineVersion:'+old.number+'})');assert.equal(blocked.ok,false);assert.deepEqual((await system()).repo.baselineVersions,versions);await evaluate('AIAE.store.commit("Restore Context approval",st=>{st.systems['+JSON.stringify(projectId)+'].gates.context='+JSON.stringify(original.gates.context)+';})');await navigate(route());await state();await openSheet();await click('[data-action=baseline-details-edit]');await setField('baseline-baseRef','abcdef1234567890abcdef1234567890abcdef12');await click('[data-action=baseline-details-save]');const newer=await latest();assert.equal(newer.number,old.number+1);assert.equal(newer.status,'pending');assert.deepEqual((await system()).repo.baselineVersions.slice(0,-1),versions);assert.equal(await evaluate('AIAE.ui.baselineVerified(AIAE.ctx().sys)'),false);assert.deepEqual(newer.signoffs,{});await evaluate('(()=>{const s=document.querySelector("[data-action=baseline-version]");s.value="'+old.number+'";s.dispatchEvent(new Event("change",{bubbles:true}));})()');await pause(100);assert.match(await sheetText(),/historical read.only/);assert.equal(await evaluate('!!document.querySelector("[data-action=baseline-details-edit]")'),false);assert.equal(await evaluate('!!document.querySelector("[data-action=baseline-evidence-edit]")'),false);await shot('historical-baseline');await navigate(route());await state();await openSheet();
    });

    await check('explicit new repository and same actor dual roles stay separate and project isolated',async()=>{
      const original=await system();await evaluate('AIAE.store.commit("Verification isolated new repository",st=>{const s=JSON.parse(JSON.stringify(st.systems['+JSON.stringify(projectId)+']));s.id="verification-baseline-new";s.name="New repository verification";s.approvers.prReviewer="u-aiko";s.approvers.techLead="u-aiko";s.repo.baselineVersions=[];delete s.repo.baseline;s.repo.baseRef=null;s.repo.newRepository=false;s.gates.repoBaseline={key:"repoBaseline",status:"ready",version:1,approvedBy:null,approvedAt:null,signoffs:{},history:[]};st.systems[s.id]=s;st.session.userId="u-aiko";})');await navigate('context.html?sys=verification-baseline-new&view=package');await state();await openSheet();await click('[data-action=baseline-details-edit]');await evaluate('document.querySelector("[name=baseline-newRepository]").checked=true');await click('[data-action=baseline-details-save]');assert.equal(await evaluate('AIAE.ctx().sys.repo.baselineVersions.at(-1).details.newRepository'),true);assert.equal(await evaluate('AIAE.ctx().sys.repo.baseRef'),null);assert.match(await sheetText(),/New repository - no commit yet/);await click('[data-action=baseline-evidence-edit]');for(const key of evidenceKeys){await setField('baseline-status-'+key,'passed');await setField('baseline-note-'+key,'Human review of new-repository '+key);}await click('[data-action=baseline-evidence-save]');const number=await evaluate('AIAE.ctx().sys.repo.baselineVersions.at(-1).number');await evaluate('Promise.all([AIAE.actions["baseline-sign"](AIAE.ctx(),{dataset:{role:"prReviewer",version:"'+number+'"}}),AIAE.actions["baseline-sign"](AIAE.ctx(),{dataset:{role:"prReviewer",version:"'+number+'"}})])');assert.equal(await evaluate('Object.keys(AIAE.ctx().sys.repo.baselineVersions.at(-1).signoffs).length'),1);assert.equal(await evaluate('AIAE.ctx().sys.gates.repoBaseline.status'),'awaiting');await click('[data-action=baseline-sign][data-role=techLead]');assert.equal(await evaluate('AIAE.ui.baselineVerified(AIAE.ctx().sys)'),true);assert.equal(await evaluate('AIAE.ctx().sys.repo.baselineVersions.at(-1).signoffs.techLead.by'),'u-aiko');assert.deepEqual(await system(),original);await shot('same-person-explicit-roles');await navigate(route());await state();await openSheet();
    });
    await check('concurrent evidence version cannot be overwritten by an open editor',async()=>{
      await openSheet();await click('[data-action=baseline-evidence-edit]');await setField('baseline-note-readAccess','Unsaved stale evidence text');await evaluate('AIAE.store.commit("Verification concurrent evidence version",st=>{const s=st.systems['+JSON.stringify(projectId)+'];const v=JSON.parse(JSON.stringify(s.repo.baselineVersions.at(-1)));v.number++;v.at=Date.now();v.evidence.readAccess={status:"failed",note:"Concurrent saved evidence",by:"u-aiko",at:Date.now()};s.repo.baselineVersions.push(v);})');const before=(await system()).repo.baselineVersions;await click('[data-action=baseline-evidence-save]');assert.deepEqual((await system()).repo.baselineVersions,before);assert.match(await sheetText(),/changed|stale|new.*version/i);assert.equal(await evaluate('document.querySelector("[name=baseline-note-readAccess]").value'),'Unsaved stale evidence text');await click('[data-action=baseline-cancel]');await navigate(route());await state();await openSheet();
    });
    await check('simulated loading error empty retry do not change saved records',async()=>{
      const before=await system();for(const sim of ['loading','error','empty']){await navigate(route()+'&sim='+sim);await state();await evaluate('AIAE.actions["open-repo-baseline"](AIAE.ctx())');await pause(100);assert.match(await sheetText(),/simulated state/);assert.deepEqual(await system(),before);if(sim!=='loading'){await click('[data-action=baseline-retry]');await pause(100);assert.match(await sheetText(),/Baseline details/);assert.deepEqual(await system(),before);}}
      await navigate(route());await state();await openSheet();
    });
    await check('mobile baseline form keyboard history and native sheet remain usable',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await navigate(route());await state();await openSheet();await noOverflow();await shot('mobile-sheet');await click('[data-action=baseline-details-edit]');await evaluate('document.querySelector("[name=baseline-org]").focus()');await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});assert.equal(await evaluate('!!document.activeElement.closest("dialog.c-baseline-sheet")'),true);await evaluate('document.querySelector("[data-action=baseline-cancel]").scrollIntoView({block:"center",behavior:"instant"})');assert.equal(await evaluate('(()=>{const r=document.querySelector("[data-action=baseline-cancel]").getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight;})()'),true);await noOverflow();await shot('mobile-editor');await click('[data-action=baseline-cancel]');await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await pause(250);assert.equal(await evaluate('!!document.querySelector("dialog.c-baseline-sheet[open]")'),false);await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await navigate(route());await state();await openSheet();
    });

    await check('shared old callback cannot complete failed or partial baseline and other gate versions stay unchanged',async()=>{
      const original=await system();await evaluate('AIAE.store.commit("Verification shared baseline caller",st=>{const s=JSON.parse(JSON.stringify(st.systems["verification-baseline-new"]));s.id="verification-baseline-callback";const v=s.repo.baselineVersions.at(-1);v.projectId=s.id;v.status="pending";v.signoffs={};v.verifiedBy=null;v.verifiedAt=null;delete s.repo.baseline;s.gates.repoBaseline={key:"repoBaseline",status:"ready",version:1,approvedBy:null,approvedAt:null,signoffs:{},history:[]};st.systems[s.id]=s;st.session.userId="u-aiko";})');await navigate('context.html?sys=verification-baseline-callback&view=package');await state();await evaluate('window.__baselineCallback=0;AIAE.ui.gateBar(AIAE.ctx(),"repoBaseline",{readiness:AIAE.ui.baselineChecks(AIAE.ctx().sys),afterApprove:()=>{window.__baselineCallback++}})');await evaluate('AIAE.ui.approveGate(AIAE.ctx(),"repoBaseline")');assert.equal(await evaluate('window.__baselineCallback'),0);assert.equal(await evaluate('Object.keys(AIAE.ctx().sys.gates.repoBaseline.signoffs).length'),0);assert.ok(!await evaluate('AIAE.ctx().sys.repo.baseline'));
      await evaluate('(async()=>{const original=AIAE.lifecycle.approve;AIAE.lifecycle.approve=(sys,key,opts)=>original(sys,key,Object.assign({},opts,{baselineVersion:sys.repo.baselineVersions.at(-1).number}));try{await AIAE.ui.approveGate(AIAE.ctx(),"repoBaseline")}finally{AIAE.lifecycle.approve=original}})()');assert.equal(await evaluate('AIAE.ctx().sys.gates.repoBaseline.status'),'awaiting');assert.equal(await evaluate('window.__baselineCallback'),0);assert.ok(!await evaluate('AIAE.ctx().sys.repo.baseline'));assert.match(await evaluate('location.href'),/context\.html/);
      const other=await evaluate('(()=>{const s=JSON.parse(JSON.stringify(AIAE.ctx().sys)),hooks=AIAE.registry.gateHooks;try{AIAE.registry.gateHooks={};s.revision.working=7;s.gates.requirements.status="ready";s.gates.requirements.signoffs={};s.gates.requirements.history=[];const r=AIAE.lifecycle.approve(s,"requirements",{replay:true,by:"u-aiko",baselineVersion:99});return {r,version:s.gates.requirements.history.at(-1).version,working:s.revision.working};}finally{AIAE.registry.gateHooks=hooks}})()');assert.equal(other.r.ok,true);assert.equal(other.version,7);assert.equal(other.working,7);assert.deepEqual(await system(),original);await navigate(route());await state();
    });
    await check('Context footer only offers continuation for current verified baseline',async()=>{
      await navigate('context.html?sys=verification-baseline-new&view=package');await state();const before=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.repo))');assert.ok(await evaluate('Array.from(document.querySelectorAll("a")).some(a=>a.textContent.includes("Continue to Requirements"))'));await evaluate('AIAE.store.commit("Verification footer stale basis",st=>{st.systems["verification-baseline-new"].repo.baseRef="changed-reference";})');await navigate('context.html?sys=verification-baseline-new&view=package');await state();assert.equal(await evaluate('Array.from(document.querySelectorAll("a")).some(a=>a.textContent.includes("Continue to Requirements"))'),false);await evaluate('AIAE.store.commit("Restore footer fixture",st=>{st.systems["verification-baseline-new"].repo='+JSON.stringify(before)+';})');await navigate(route());await state();
    });
    await check('protected prior and future page sources and exact baseline scope are preserved',async()=>{
      const crypto=require('node:crypto'),hash=t=>crypto.createHash('sha256').update(t).digest('hex'),prior=JSON.parse(fs.readFileSync(path.join(__dirname,'boundary-before.json'),'utf8'));for(const file of ['assets/js/data/context.js','assets/js/core.js','assets/js/shell.js','assets/js/chat.js','assets/js/pages/requirements.js','assets/js/pages/system.js','assets/js/pages/new-system.js','assets/js/data/workspaces.js'])assert.equal(hash(fs.readFileSync(path.join(app,file))),prior[file],file);
      const before=fs.readFileSync(path.join(__dirname,'source-before/assets/js/pages/context.js'),'utf8').replace(/\r\n/g,'\n'),now=fs.readFileSync(path.join(app,'assets/js/pages/context.js'),'utf8').replace(/\r\n/g,'\n');const mask=t=>t.replace('  /* v2.2 01c: the repository baseline is the human gate between an approved Context Package and Requirements.\n   * The checks and the decision live in one drawer (ui.baselineSheet), shared with the system overview. */\n','').replace('  /* The repository baseline is reviewed in one shared side sheet. */\n','').replace(/  function baselineBlock\(ctx\) \{[\s\S]*?(?=  function qDefs\(ctx\))/,'').replace(/    var baselineReady = .*;\n/,'');assert.equal(mask(now),mask(before),'only compact baseline and continuation predicate change on Context page');
      const tourBefore=fs.readFileSync(path.join(__dirname,'source-before/assets/js/data/tour-steps.js'),'utf8').replace(/\r\n/g,'\n'),tourNow=fs.readFileSync(path.join(app,'assets/js/data/tour-steps.js'),'utf8').replace(/\r\n/g,'\n');const strip=t=>t.replace(/      id: 'T22C'[\s\S]*?(?=    \},)/,'');assert.equal(strip(tourNow),strip(tourBefore),'only T22C changed');
    });
    await check('concrete parent route opens the read-only Japan repository baseline sheet',async()=>{
      const url='context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=package&at=context.approved&u=1';await navigate(url);await state();assert.match(await text(),/Read-only tour preview/);await click('[data-action=open-repo-baseline]');assert.match(await sheetText(),/Record the repository reference/);assert.match(await sheetText(),/local records/);await noOverflow();await shot('browser-route-sheet');fs.writeFileSync(path.join(output,'browser-route.json'),JSON.stringify({relative:url,absoluteFile:await evaluate('location.href'),readOnlyPreview:true,clickPath:['Review repository baseline','Review and verify'],editableRoute:route()},null,2));
    });

    await check('unchanged explicit new-repository save preserves its verified version',async()=>{
      await navigate('context.html?sys=verification-baseline-new&view=package');await state();await openSheet();const before=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.repo))');assert.equal(await evaluate('AIAE.ui.baselineVerified(AIAE.ctx().sys)'),true);await click('[data-action=baseline-details-edit]');await click('[data-action=baseline-details-save]');assert.deepEqual(await evaluate('AIAE.ctx().sys.repo'),before);assert.equal(await evaluate('AIAE.ui.baselineVerified(AIAE.ctx().sys)'),true);
    });
    // BASELINE_CHECKS
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);checks.push('no runtime errors or external requests');
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-baseline-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();

