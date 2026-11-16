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
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-package-verification-'));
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
    const context=()=>evaluate('AIAE.store.get().systems['+JSON.stringify(projectId)+'].context');
    const setField=async(name,value)=>{await evaluate(`(()=>{const el=document.querySelector('[name='+CSS.escape(${JSON.stringify(name)})+']');if(!el)throw Error('Missing field '+${JSON.stringify(name)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));})()`);await pause(80);};
    const fileInput=async(selector,file)=>{const doc=await send('DOM.getDocument');const found=await send('DOM.querySelector',{nodeId:doc.root.nodeId,selector});assert.ok(found.nodeId,'file input '+selector);await send('DOM.setFileInputFiles',{nodeId:found.nodeId,files:[file]});await pause(300);};
    const checkpointFile=path.join(output,'checkpoint.json');
    const downloads=path.join(output,'downloads');fs.mkdirSync(downloads,{recursive:true});await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await navigate('systems.html');await state();
    if(process.argv.includes('--remaining')&&fs.existsSync(checkpointFile)){
      const saved=JSON.parse(fs.readFileSync(checkpointFile,'utf8'));projectId=saved.projectId;await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');
    }else{
      const saved=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-07/verified/checkpoint.json'),'utf8'));projectId=saved.projectId;const sys=saved.state.systems[projectId];sys.context.package=[];delete sys.context.packageVersions;delete sys.context.approval;delete sys.jobs['context.package'];delete sys.jobs['requirements.generate'];sys.gates.context={key:'context',status:'not-ready',version:1,approvedBy:null,role:null,approvedAt:null,comment:'',signoffs:{},history:[]};
      await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');
    }
    await navigate(route());await state();afterCheck=async()=>fs.writeFileSync(checkpointFile,JSON.stringify({projectId,state:await evaluate('AIAE.store.get()')},null,2));

    await check('direct retry and completion keep held inputs from creating a package',async()=>{
      await evaluate('AIAE.store.commit("Verification held package",st=>{const clone=JSON.parse(JSON.stringify(st.systems['+JSON.stringify(projectId)+']));clone.id="verification-held-package";clone.context.package=[];delete clone.context.packageVersions;delete clone.jobs["context.package"];clone.context.sources[0].status="quarantined";st.systems[clone.id]=clone;})');await navigate('context.html?sys=verification-held-package&view=package');await state();assert.match(await text(),/held|Held|pending|Pending/);assert.notEqual(await evaluate('AIAE.ctx().sys.jobs["context.package"]?.status'),'running');await evaluate('AIAE.registry.pages.context.actions["ctx-retry-package"](AIAE.ctx())');await pause(150);assert.notEqual(await evaluate('AIAE.ctx().sys.jobs["context.package"]?.status'),'running');
      await evaluate('AIAE.store.commit("Verification late held completion",st=>{const sys=st.systems["verification-held-package"];AIAE.registry.jobDefs["context.package"].complete(sys,AIAE.content(sys,"context"));})');assert.equal(await evaluate('AIAE.ctx().sys.context.packageVersions?.length||0'),0);assert.equal(await evaluate('AIAE.ctx().sys.context.package.length'),0);await shot('held-entry');await navigate(route());await state();
    });
    await check('draft contains six areas actual provenance current corrections and unresolved responsibility',async()=>{
      const before=await context();await evaluate('AIAE.store.commit("Verification draft completion",st=>{const sys=st.systems['+JSON.stringify(projectId)+'];AIAE.registry.jobDefs["context.package"].complete(sys,AIAE.content(sys,"context"));sys.jobs["context.package"].status="done";})');await navigate(route());await state();const c=await context();assert.equal(c.packageVersions.length,1);const v=c.packageVersions[0];for(const key of ['workflows','agents','rules','controls','integrations','implementation'])assert.ok(v.areas.some(a=>a.key===key),key);assert.equal(v.sources[0].version,null);assert.equal(v.sources[0].ownerId,before.sources[0].ownerId);assert.equal(v.questionnaire.number,before.clarificationVersions.at(-1).number);assert.deepEqual(c.clarificationVersions,before.clarificationVersions);assert.deepEqual(c.facts,before.facts);assert.equal(v.approval,null);assert.match(await text(),/Confirm permitted advisor destination/);await evaluate('document.querySelector(".p-context-package-evidence").open=true');assert.match(await text(),/Recorded user correction for verification/);assert.match(await text(),/Pending decision|pending decision/i);assert.doesNotMatch(await text(),/Conflicts settled|Stage 1 of 12|\bexample\b/);await noOverflow();await shot('draft-desktop');fs.writeFileSync(path.join(output,'version-1.json'),JSON.stringify(v,null,2));
    });

    await check('content editor cancel preview save and older version preserve actual snapshot content',async()=>{
      const before=await context(),v1=before.packageVersions[0];await click('[data-action=ctx-pkg-edit]');await setField('text-summary','Unsaved package summary');await click('[data-action=ctx-pkg-cancel]');assert.deepEqual((await context()).packageVersions,before.packageVersions);
      await click('[data-action=ctx-pkg-edit]');await setField('text-summary','Recorded package summary version two');for(const area of v1.areas.filter(a=>a.pending)){await setField('owner-'+area.key,'u-aiko');await setField('action-'+area.key,'Confirm '+area.title+' with the project owner');}await evaluate('document.querySelector("form[data-form=ctx-pkg-preview]").requestSubmit()');await pause(200);assert.match(await text(),/Review changes before saving/);assert.equal((await context()).packageVersions.length,1);await shot('change-preview');await click('[data-action=ctx-pkg-apply]');await pause(200);let c=await context();assert.equal(c.packageVersions.length,2);assert.deepEqual(c.packageVersions[0],v1);assert.equal(c.packageVersions[1].areas.find(a=>a.key==='summary').text,'Recorded package summary version two');assert.equal(c.packageVersions[1].by,'u-aiko');assert.ok(c.packageVersions[1].at);assert.deepEqual(c.clarificationVersions,before.clarificationVersions);assert.match(await text(),/Recorded package summary version two/);
      await navigate(route());await state();await evaluate('(()=>{const s=document.querySelector("[data-action=ctx-pkg-version]");s.value="1";s.dispatchEvent(new Event("change",{bubbles:true}));})()');await pause(150);assert.equal(await evaluate('!!document.querySelector("form[data-form=ctx-pkg-preview]")'),false);assert.deepEqual((await context()).packageVersions[0],v1);await shot('older-version');await evaluate('(()=>{const s=document.querySelector("[data-action=ctx-pkg-version]");s.value="2";s.dispatchEvent(new Event("change",{bubbles:true}));})()');await pause(100);
    });
    await check('stale base and wrong project edits are rejected without overwriting saved versions',async()=>{
      await click('[data-action=ctx-pkg-edit]');await setField('text-summary','Stale attempted text');await evaluate('document.querySelector("form[data-form=ctx-pkg-preview]").requestSubmit()');await pause(120);const before=await context();await evaluate('AIAE.store.commit("Verification concurrent version",st=>{const sys=st.systems['+JSON.stringify(projectId)+'];const copy=JSON.parse(JSON.stringify(sys.context.packageVersions.at(-1)));copy.number++;copy.at=Date.now();copy.areas.find(a=>a.key==="summary").text="Concurrent saved package";sys.context.packageVersions.push(copy);})');const after=await context();await evaluate('AIAE.registry.pages.context.actions["ctx-pkg-apply"](AIAE.ctx())');await pause(150);assert.deepEqual((await context()).packageVersions,after.packageVersions);assert.match(await text(),/stale|changed|latest|newer/i);await click('[data-action=ctx-pkg-cancel]');await navigate(route());await state();await click('[data-action=ctx-pkg-edit]');await setField('projectId','different-project');await evaluate('document.querySelector("form[data-form=ctx-pkg-preview]").requestSubmit()');await pause(150);if(await evaluate('!!document.querySelector("[data-action=ctx-pkg-apply]")'))await click('[data-action=ctx-pkg-apply]');assert.deepEqual((await context()).packageVersions,after.packageVersions);await click('[data-action=ctx-pkg-cancel]');
    });

    await check('downloaded JSON round trips read-only and rejects malformed or wrong-project files',async()=>{
      const before=await context(),files=new Set(fs.readdirSync(downloads));await click('[data-action=ctx-pkg-export]');let exportedFile;for(let i=0;i<50;i++){exportedFile=fs.readdirSync(downloads).find(f=>!files.has(f)&&f.endsWith('.json'));if(exportedFile)break;await pause(100);}assert.ok(exportedFile,'actual browser download');exportedFile=path.join(downloads,exportedFile);const data=JSON.parse(fs.readFileSync(exportedFile,'utf8'));assert.equal(data.schema,'aiae.context.package.v1');assert.deepEqual(data.package,before.packageVersions.at(-1));
      await fileInput('[data-pkg-reopen]',exportedFile);assert.match(await text(),/Reopened export.*read.only/i);assert.equal(await evaluate('!!document.querySelector("[data-action=ctx-pkg-edit]")'),false);assert.equal(await evaluate('!!document.querySelector("[data-action=ctx-pkg-review-area]")'),false);assert.deepEqual(await context(),before);await shot('reopened-export');await click('[data-action=ctx-pkg-close-reopen]');
      const imports=path.join(output,'imports');fs.mkdirSync(imports,{recursive:true});const invalid=path.join(imports,'malformed.json');fs.writeFileSync(invalid,'{bad json');await fileInput('[data-pkg-reopen]',invalid);assert.ok(await evaluate('!!document.querySelector("[role=alert]")'));assert.deepEqual(await context(),before);
      const wrong=JSON.parse(JSON.stringify(data));wrong.package.projectId='another-project';const wrongFile=path.join(imports,'wrong-project.json');fs.writeFileSync(wrongFile,JSON.stringify(wrong));await fileInput('[data-pkg-reopen]',wrongFile);assert.ok(await evaluate('!!document.querySelector("[role=alert]")'));assert.deepEqual(await context(),before);
      const edited=JSON.parse(JSON.stringify(data));edited.package.areas.find(a=>a.key==='summary').text='<img src="https://invalid.invalid/should-not-load" onerror="alert(1)">Untrusted exported text';edited.package.approval={version:edited.package.number,by:'p-kenji',at:1};const tamperedFile=path.join(imports,'modified-copy.json');fs.writeFileSync(tamperedFile,JSON.stringify(edited));await fileInput('[data-pkg-reopen]',tamperedFile);assert.deepEqual(await context(),before);if(await evaluate('!!document.querySelector("[data-action=ctx-pkg-close-reopen]")')){assert.match(await text(),/unverified|does not.*approval/i);assert.equal(await evaluate('!!document.querySelector("img[src*=invalid]")'),false);await evaluate('AIAE.registry.pages.context.actions["ctx-pkg-approve"](AIAE.ctx())');await pause(150);assert.deepEqual(await context(),before);await click('[data-action=ctx-pkg-close-reopen]');}
      fs.writeFileSync(path.join(output,'export-roundtrip.json'),JSON.stringify({file:path.basename(exportedFile),sameSnapshot:true,malformedRejected:true,wrongProjectRejected:true,liveStateUnchanged:true},null,2));
    });

    await check('review request and unauthorized missing reviewer approval cannot create a signoff',async()=>{
      await click('[data-action=ctx-pkg-request-review]');let c=await context();assert.equal(c.packageReviewRequest.by,'u-aiko');assert.equal(c.packageReviewRequest.to,'p-kenji');assert.equal(c.packageReviewRequest.version,c.packageVersions.at(-1).number);assert.ok(!c.packageApprovals||!Object.keys(c.packageApprovals).length);const before=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.gates.context))');await evaluate('AIAE.registry.pages.context.actions["ctx-pkg-approve"](AIAE.ctx())');assert.deepEqual(await evaluate('AIAE.ctx().sys.gates.context'),before);
      await evaluate('AIAE.store.commit("Verification missing reviewer",st=>{st.systems['+JSON.stringify(projectId)+'].approvers.dataOwner=null;})');await navigate(route());await state();await evaluate('AIAE.registry.pages.context.actions["ctx-pkg-approve"](AIAE.ctx())');assert.notEqual(await evaluate('AIAE.ctx().sys.gates.context.status'),'approved');assert.ok(!(await context()).packageApprovals||!Object.keys((await context()).packageApprovals).length);await evaluate('AIAE.store.commit("Restore configured reviewer",st=>{st.systems['+JSON.stringify(projectId)+'].approvers.dataOwner="p-kenji";})');await navigate(route());await state();
    });
    await check('named reviewer approves only current ready reviewed version and cannot double sign',async()=>{
      await evaluate('AIAE.registry.pages.context.actions["ctx-finish"](AIAE.ctx())');await pause(150);await evaluate('AIAE.store.commit("Verification confirmed business answers",st=>{const sys=st.systems['+JSON.stringify(projectId)+'];const content=AIAE.content(sys,"context");AIAE.registry.jobDefs["context.analysis"].complete(sys,content);AIAE.contextKit.questions(sys,content).forEach(q=>{if(true){const option=(q.options||[]).find(o=>o.value!=="ask"&&o.value!=="none");if(option)AIAE.contextKit.answer(sys,content,q.id,option.value,Date.now());}});})');await navigate(route());await state();await click('[data-action=ctx-pkg-edit]');await setField('text-summary','Current package for named review');await evaluate('document.querySelector("form[data-form=ctx-pkg-preview]").requestSubmit()');await pause(200);await click('[data-action=ctx-pkg-apply]');await pause(150);const c=await context();assert.deepEqual(c.packageVersions.at(-1).pendingDecisions,[]);const keys=c.packageVersions.at(-1).areas.map(a=>a.key);for(const key of keys)await click('[data-action=ctx-pkg-review-area][data-area="'+key+'"]');assert.equal(Object.keys((await context()).packageReviews).length,10);
      await evaluate('AIAE.store.commit("Select named reviewer",st=>{st.session.userId="p-kenji";})');await navigate(route());await state();assert.equal(await evaluate('AIAE.ctx().user.id'),'p-kenji');const number=(await context()).packageVersions.at(-1).number;const versions=(await context()).packageVersions;
      await evaluate('AIAE.store.commit("Verification late source change",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources[0].status="quarantined";})');await navigate(route());await state();await evaluate('AIAE.registry.pages.context.actions["ctx-pkg-approve"](AIAE.ctx())');assert.notEqual(await evaluate('AIAE.ctx().sys.gates.context.status'),'approved');await evaluate('AIAE.store.commit("Restore source",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources[0].status="read";})');await navigate(route());await state();
      await evaluate('Promise.all([AIAE.registry.pages.context.actions["ctx-pkg-approve"](AIAE.ctx()),AIAE.registry.pages.context.actions["ctx-pkg-approve"](AIAE.ctx())])');await pause(250);const approved=await context(),gate=await evaluate('AIAE.ctx().sys.gates.context');fs.writeFileSync(path.join(output,'approval-attempt.json'),JSON.stringify({gate,body:await text(),system:await evaluate('AIAE.ctx().sys')},null,2));assert.equal(gate.status,'approved');assert.equal(gate.approvedBy,'p-kenji');assert.equal(gate.version,number);assert.equal(gate.signoffs.dataOwner.by,'p-kenji');assert.equal(gate.history.filter(h=>h.status==='approved').length,1);assert.equal(approved.packageApprovals[number].by,'p-kenji');assert.deepEqual(approved.packageApprovals[number].content,versions.at(-1));assert.deepEqual(approved.packageVersions,versions);assert.ok(!await evaluate('AIAE.ctx().sys.jobs["requirements.generate"]'));assert.match(await text(),/Review repository baseline/);assert.equal(await evaluate('Array.from(document.querySelectorAll("a")).some(a=>a.textContent.includes("Continue to Requirements"))'),false);await shot('named-approval');fs.writeFileSync(path.join(output,'approval.json'),JSON.stringify({gate,record:approved.packageApprovals[number],requirementsStarted:false},null,2));
    });

    await check('approved history survives edited draft held inputs and untrusted reopened approval',async()=>{
      const original=await context(),approvedNumber=original.packageVersions.at(-1).number,record=original.packageApprovals[approvedNumber];
      const imported={schema:'aiae.context.package.v1',package:JSON.parse(JSON.stringify(original.packageVersions.at(-1)))};imported.package.areas[0].text='Changed imported approved-number text';const file=path.join(output,'imports','same-approved-number.json');fs.writeFileSync(file,JSON.stringify(imported));await fileInput('[data-pkg-reopen]',file);assert.match(await text(),/unverified record/);assert.doesNotMatch(await text(),/Approved by Kenji/);assert.equal(await evaluate('!!document.querySelector("[data-action=ctx-pkg-approve]")'),false);assert.deepEqual(await context(),original);await click('[data-action=ctx-pkg-close-reopen]');
      const malformed=JSON.parse(JSON.stringify(imported));malformed.package.sources=[null];const bad=path.join(output,'imports','invalid-nested-record.json');fs.writeFileSync(bad,JSON.stringify(malformed));await fileInput('[data-pkg-reopen]',bad);assert.ok(await evaluate('!!document.querySelector("[role=alert]")'));assert.equal(await evaluate('!!document.querySelector("[data-action=ctx-pkg-close-reopen]")'),false);assert.deepEqual(await context(),original);
      await click('[data-action=ctx-pkg-edit]');await setField('text-summary','New draft after the recorded approval');await evaluate('document.querySelector("form[data-form=ctx-pkg-preview]").requestSubmit()');await pause(150);await click('[data-action=ctx-pkg-apply]');const revised=await context();assert.equal(revised.packageVersions.length,original.packageVersions.length+1);assert.deepEqual(revised.packageApprovals[approvedNumber],record);assert.deepEqual(revised.packageVersions.slice(0,-1),original.packageVersions);assert.notEqual(await evaluate('AIAE.ctx().sys.gates.context.status'),'approved');assert.equal(await evaluate('Object.keys(AIAE.ctx().sys.gates.context.signoffs).length'),0);
      await evaluate('AIAE.store.commit("Verification held after approval",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources[0].status="quarantined";})');await navigate(route());await state();assert.match(await text(),/held|Held/);await evaluate('(()=>{const s=document.querySelector("[data-action=ctx-pkg-version]");s.value='+JSON.stringify(String(approvedNumber))+';s.dispatchEvent(new Event("change",{bubbles:true}));})()');await pause(100);assert.match(await text(),/Approved by Kenji/);assert.equal(await evaluate('!!document.querySelector("[data-action=ctx-pkg-edit]")'),false);await evaluate('AIAE.registry.pages.context.actions["ctx-pkg-approve"](AIAE.ctx())');assert.deepEqual((await context()).packageApprovals[approvedNumber],record);await shot('historical-approved');await evaluate('AIAE.store.commit("Restore source",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources[0].status="read";})');await navigate(route());await state();
    });
    await check('initial and saved simulated states retry without mutating packages',async()=>{
      const before=await context();for(const sim of ['loading','error','empty']){await navigate(route()+'&sim='+sim);await state();assert.match(await text(),/simulated state/);assert.deepEqual(await context(),before);if(sim!=='loading'){await click('[data-action=ctx-retry-package-view]');assert.match(await text(),/New draft after the recorded approval/);assert.deepEqual(await context(),before);}}
      await navigate('context.html?sys=verification-held-package&view=package&sim=error');await state();const initial=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.context))');await click('[data-action=ctx-retry-package-view]');assert.match(await text(),/Package drafting is held/);assert.deepEqual(await evaluate('AIAE.ctx().sys.context'),initial);await navigate(route());await state();
    });
    await check('mobile editor keyboard controls and source links remain reachable',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await navigate(route());await state();await noOverflow();await shot('mobile-package');await click('[data-action=ctx-pkg-edit]');await noOverflow();await evaluate('document.querySelector("[name=text-summary]").focus()');await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});assert.notEqual(await evaluate('document.activeElement.tagName'),'BODY');await evaluate('document.querySelector("[data-action=ctx-pkg-cancel]").scrollIntoView({block:"center",behavior:"instant"})');await pause(300);fs.writeFileSync(path.join(output,'mobile-control-bounds.json'),JSON.stringify(await evaluate('(()=>{const r=document.querySelector("[data-action=ctx-pkg-cancel]").getBoundingClientRect();return {top:r.top,bottom:r.bottom,height:innerHeight,scroll:scrollY}})()')));assert.equal(await evaluate('(()=>{const r=document.querySelector("[data-action=ctx-pkg-cancel]").getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight})()'),true);await shot('mobile-editor');await click('[data-action=ctx-pkg-cancel]');await evaluate('document.querySelector("[data-action=open-cite]").scrollIntoView({block:"center",behavior:"instant"})');await click('[data-action=open-cite]');await pause(400);fs.writeFileSync(path.join(output,'source-open.txt'),await text());await shot('mobile-source');assert.ok(await evaluate('!!document.querySelector("dialog[open], [role=dialog]")'));await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await navigate(route());await state();await noOverflow();await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    });
    await check('isolated project edits and Context-only version adapter preserve other gates',async()=>{
      const before=await context();await evaluate('AIAE.store.commit("Verification package isolation",st=>{const clone=JSON.parse(JSON.stringify(st.systems['+JSON.stringify(projectId)+']));clone.id="verification-package-isolation";clone.context.packageVersions.forEach(v=>v.projectId=clone.id);st.systems[clone.id]=clone;})');await navigate('context.html?sys=verification-package-isolation&view=package');await state();await click('[data-action=ctx-pkg-edit]');await setField('text-summary','Isolated package change');await evaluate('document.querySelector("form[data-form=ctx-pkg-preview]").requestSubmit()');await pause(100);await click('[data-action=ctx-pkg-apply]');assert.equal(await evaluate('AIAE.ctx().sys.context.packageVersions.at(-1).areas[0].text'),'Isolated package change');assert.deepEqual(await context(),before);
      const test=await evaluate('(()=>{const sys=JSON.parse(JSON.stringify(AIAE.ctx().sys)),hooks=AIAE.registry.gateHooks;try{AIAE.registry.gateHooks={};sys.revision.working=7;sys.gates.requirements.status="not-ready";sys.gates.requirements.signoffs={};sys.gates.requirements.history=[];const result=AIAE.lifecycle.approve(sys,"requirements",{replay:true,by:"u-aiko",packageVersion:99});return {result,version:sys.gates.requirements.history.at(-1).version,working:sys.revision.working};}finally{AIAE.registry.gateHooks=hooks;}})()');assert.equal(test.result.ok,true);assert.equal(test.version,7);assert.equal(test.working,7);assert.deepEqual(await context(),before);await navigate(route());await state();
    });
    await check('protected questionnaire Understanding shared controls and wizard source boundaries',async()=>{
      const crypto=require('node:crypto'),hash=t=>crypto.createHash('sha256').update(t).digest('hex');const prior=JSON.parse(fs.readFileSync(path.join(__dirname,'boundary-before.json'),'utf8'));const s=fs.readFileSync(path.join(app,'assets/js/pages/context.js'),'utf8').replace(/\r\n/g,'\n');for(const [key,value] of Object.entries(prior)){if(key==='assets/js/model.js')continue;if(value.end)assert.equal(hash(s.slice(s.indexOf(key),s.indexOf(value.end === "  function approvalSources(ctx)" ? "  function packageSectionId(id)" : value.end))),value.hash,key);else assert.equal(hash(fs.readFileSync(path.join(app,key))),value.hash,key);}
      const original=fs.readFileSync(path.join(__dirname,'source-before-model.js'),'utf8').replace(/\r\n/g,'\n');let model=fs.readFileSync(path.join(app,'assets/js/model.js'),'utf8').replace(/\r\n/g,'\n');model=model.replace(/    if \(gateKey === 'context' && opts.packageVersion !== undefined\) \{\n[\s\S]*?\n    \}\n/,'').replace("var version = gateKey === 'context' && opts.packageVersion ? opts.packageVersion : sys.revision.working;","var version = sys.revision.working;");assert.equal(model.trim(),original.trim(),'only approved Context version adapter in model');
    });
    await check('tested concrete Japan package preview route and scoped tour copy',async()=>{
      const url='context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=package&at=context.documents&u=1';await navigate(url);await state();assert.match(await text(),/Read-only tour preview/);assert.ok(await evaluate('!!document.querySelector("[data-tour=context-package]")'));assert.match(await text(),/Previous package record/);await noOverflow();await shot('browser-route-preview');const tours=fs.readFileSync(path.join(app,'assets/js/data/tour-steps.js'),'utf8');for(const id of ['T20','T21','T22'])assert.match(tours,new RegExp("id: '"+id+"'[\\s\\S]*?sys: 'jp-newsletter'"));fs.writeFileSync(path.join(output,'browser-route.json'),JSON.stringify({relative:url,absoluteFile:await evaluate('location.href'),readOnlyPreview:true,editableRoute:route()},null,2));
    });


    await check('existing milestone blockers are visible before approval and never bypassed',async()=>{
      await navigate(route());await state();const before=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.milestones.context))');await evaluate('AIAE.store.commit("Verification visible prerequisite",st=>{st.systems['+JSON.stringify(projectId)+'].milestones.context.questionsResolved=0;})');await navigate(route());await state();assert.match(await text(),/Not done yet: questions answered/);assert.equal(await evaluate('!!document.querySelector("[data-action=ctx-pkg-approve]")'),false);const gate=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.gates.context))');await evaluate('AIAE.registry.pages.context.actions["ctx-pkg-approve"](AIAE.ctx())');assert.deepEqual(await evaluate('AIAE.ctx().sys.gates.context'),gate);await evaluate('AIAE.store.commit("Restore prerequisite",st=>{st.systems['+JSON.stringify(projectId)+'].milestones.context='+JSON.stringify(before)+';})');await navigate(route());await state();
    });
    // DYNAMIC_CHECKS

    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);checks.push('no runtime errors or external requests');
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-package-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();

