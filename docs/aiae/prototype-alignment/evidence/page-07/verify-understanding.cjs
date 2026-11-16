// Independent Page 07 acceptance check. Run with Node 22+ and installed Edge.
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
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-understanding-verification-'));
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
const timeout = setTimeout(() => { browser.kill(); process.exit(2); }, 120000);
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
    let projectId;const route=()=> 'context.html?sys='+projectId+'&view=analysis';
    const context=()=>evaluate('AIAE.store.get().systems['+JSON.stringify(projectId)+'].context');
    const setField=async(name,value)=>{await evaluate(`(()=>{const el=document.querySelector('[name='+CSS.escape(${JSON.stringify(name)})+']');if(!el)throw Error('Missing field '+${JSON.stringify(name)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));})()`);await pause(80);};
    const checkpointFile=path.join(output,'checkpoint.json');
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await navigate('systems.html');await state();
    if(process.argv.includes('--remaining')&&fs.existsSync(checkpointFile)){
      const saved=JSON.parse(fs.readFileSync(checkpointFile,'utf8'));projectId=saved.projectId;await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');
    }else{
      const saved=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-06/verified/checkpoint.json'),'utf8'));projectId=saved.projectId;
      const c=saved.state.systems[projectId].context;c.sources.forEach(s=>{s.status='read';delete s.unreadable;delete s.quarantineReason;});saved.state.systems[projectId].jobs['context.analysis'].status='done';
      await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');
    }
    await navigate(route());await state();
    afterCheck=async()=>fs.writeFileSync(checkpointFile,JSON.stringify({projectId,state:await evaluate('AIAE.store.get()')},null,2));
    const otherFile=path.join(output,'other-projects-before.json');if(!process.argv.includes('--remaining'))fs.writeFileSync(otherFile,JSON.stringify(await evaluate('Object.fromEntries(Object.entries(AIAE.store.get().systems).filter(([id])=>id!=='+JSON.stringify(projectId)+').map(([id,s])=>[id,s.context||null]))')));


    await check('draft labels safe callouts carried questionnaire responsibility and desktop layout',async()=>{
      const t=await text();assert.match(t,/Context.*Understanding/);assert.match(t,/Review the draft understanding, its evidence and pending inputs/);assert.doesNotMatch(t,/High confidence|Low confidence|<div class=|Stage 1 of 12|\bexample\b/);assert.match(t,/Pending inputs and decisions/);assert.match(t,/Confirm permitted advisor destination/);assert.match(t,/Agree the success measure/);assert.match(t,/Not recorded/);assert.ok(await evaluate('!!document.querySelector(".u-callout")'));await noOverflow();await shot('desktop');
      await click('[data-action=ctx-toggle-evidence]');assert.equal(await evaluate('document.querySelector("[data-action=ctx-toggle-evidence]").getAttribute("aria-expanded")'),'true');await shot('evidence-open');
    });

    await check('source metadata edit cancel missing responsibility confirmation and staleness',async()=>{
      const before=await context(),src=before.sources[0],history=before.clarificationVersions;const sourceButton='[data-action=ctx-source-edit][data-source="'+src.id+'"]';
      await click(sourceButton);await setField('version','Unsaved version');await click('[data-action=ctx-source-cancel]');assert.deepEqual((await context()).sources,before.sources);
      await click(sourceButton);await setField('version','Recorded revision 1');await evaluate('document.querySelector("form[data-form=ctx-source-save]").requestSubmit()');await pause(200);assert.match(await text(),/Next action|missing details/);assert.equal(await evaluate('document.querySelector("[name=version]").value'),'Recorded revision 1');
      await setField('pendingOwnerId','u-aiko');await setField('pendingAction','Obtain source ownership and permitted use');await evaluate('document.querySelector("form[data-form=ctx-source-save]").requestSubmit()');await pause(200);let c=await context();assert.equal(c.sources[0].metadataPending.ownerId,'u-aiko');assert.equal(c.sources[0].ownerId,null);assert.equal(await evaluate('Array.from(document.querySelectorAll("button")).find(b=>b.querySelector(".c-btn__label")?.textContent.trim()==="Create Context Package").getAttribute("aria-disabled")==="true"'),true);
      await click(sourceButton);await setField('ownerId','u-aiko');await setField('permittedUse','Permitted project development test data');await evaluate('document.querySelector("form[data-form=ctx-source-save]").requestSubmit()');await pause(200);c=await context();assert.equal(c.sources[0].metadataPending,null);assert.equal(c.sources[0].version,'Recorded revision 1');
      await evaluate('AIAE.store.commit("Verification supplied metadata",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources.slice(1).forEach((s,i)=>{s.version="Recorded "+(i+2);s.ownerId="u-aiko";s.permittedUse="Permitted project development test data";});})');await navigate(route());await state();await click('[data-action=ctx-confirm-sources]');c=await context();assert.equal(c.sourceDetails.by,'u-aiko');assert.equal(c.sourceDetails.sources.length,c.sources.length);assert.ok(c.sourceDetails.at);
      await evaluate('document.querySelector("[data-tour=source-details]").open=true');await click(sourceButton);await setField('version','Recorded revision 2');await evaluate('document.querySelector("form[data-form=ctx-source-save]").requestSubmit()');await pause(200);assert.match(await text(),/stale/i);assert.equal((await context()).sourceDetails.sources[0].version,'Recorded revision 1');await navigate(route());await state();assert.equal((await context()).sources[0].version,'Recorded revision 2');assert.deepEqual((await context()).clarificationVersions,history);await shot('source-stale');
      await evaluate('document.querySelector("[data-tour=source-details]").open=true');await click('[data-action=ctx-confirm-sources]');
    });

    await check('pending gap edits cancel persist with responsibility and leave questionnaire snapshots intact',async()=>{
      const before=await context();const gap=await evaluate('document.querySelector("[data-action=ctx-gap-edit]").dataset.gap');await click('[data-action=ctx-gap-edit][data-gap="'+gap+'"]');await setField('impact','Unsaved impact');await click('[data-action=ctx-gap-cancel]');assert.deepEqual(await context(),before);
      await click('[data-action=ctx-gap-edit][data-gap="'+gap+'"]');await setField('impact','Affected data mapping');await setField('priority','High');await setField('ownerId','u-aiko');await setField('treatment','Hold');await setField('action','Obtain approved mapping');await evaluate('document.querySelector("form[data-form=ctx-gap-save]").requestSubmit()');await pause(200);let rec=(await context()).gapDetails[gap];assert.equal(rec.treatment,'Hold');assert.equal(rec.by,'u-aiko');assert.ok(rec.at);await navigate(route());await state();assert.match(await text(),/Obtain approved mapping/);assert.equal(await evaluate('Array.from(document.querySelectorAll("button")).find(b=>b.querySelector(".c-btn__label")?.textContent.trim()==="Create Context Package").getAttribute("aria-disabled")==="true"'),true);assert.deepEqual((await context()).clarificationVersions,before.clarificationVersions);await shot('pending-inputs');
      await click('[data-action=ctx-gap-edit][data-gap="'+gap+'"]');await setField('treatment','Follow up');await evaluate('document.querySelector("form[data-form=ctx-gap-save]").requestSubmit()');await pause(200);
    });
    await check('held unreadable and missing cited sources stay out of usable synthesis',async()=>{
      const before=await context();await evaluate('AIAE.store.commit("Verification unavailable evidence",st=>{const c=st.systems['+JSON.stringify(projectId)+'].context;c.sources[0].status="quarantined";c.sources[1].unreadable=true;c.sources[1].status="unreadable";c.sources.splice(4,1);})');await navigate(route());await state();
      const check=await evaluate('(()=>{const ctx=AIAE.ctx(),c=ctx.sys.context,topics=AIAE.content(ctx.sys,"context").topics,unavailable=topics.flatMap(t=>t.facts).filter(f=>f.cite&&f.cite.docId&&!c.sources.some(s=>(s.id===f.cite.docId||s.docId===f.cite.docId)&&s.status!=="quarantined"&&s.status!=="unreadable"&&!s.unreadable));return {facts:unavailable.map(f=>f.text),synthesis:Array.from(document.querySelectorAll(".u-topic__synthesis")).map(e=>e.textContent).join(" ")};})()');assert.ok(check.facts.length>0);for(const fact of check.facts)assert.ok(!check.synthesis.includes(fact),fact);assert.match(await text(),/Held source/);assert.equal(await evaluate('Array.from(document.querySelectorAll("button")).find(b=>b.querySelector(".c-btn__label")?.textContent.trim()==="Create Context Package").getAttribute("aria-disabled")==="true"'),true);await shot('held-evidence');assert.deepEqual((await context()).clarificationVersions,before.clarificationVersions);
      await evaluate('AIAE.store.commit("Restore verification sources",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources='+JSON.stringify(before.sources)+';})');await navigate(route());await state();
    });

    await check('fact correction retains original evidence actor and questionnaire history',async()=>{
      const before=await context();await click('[data-action=ctx-toggle-evidence]');const id=await evaluate('document.querySelector("[data-action=ctx-fact-fix]").dataset.fact');const original=await evaluate('AIAE.content(AIAE.ctx().sys,"context").topics.flatMap(t=>t.facts).find(f=>f.id==='+JSON.stringify(id)+').text');await click('[data-action=ctx-fact-fix][data-fact="'+id+'"]');await setField('value','Recorded user correction for verification');await click('dialog[open] button[data-value=primary]');await pause(250);const rec=(await context()).facts[id];assert.equal(rec.value,'Recorded user correction for verification');assert.equal(rec.by,'u-aiko');assert.ok(rec.at);await navigate(route());await state();await click('[data-action=ctx-toggle-evidence]');const t=await text();assert.match(t,/Original statement/);assert.ok(t.includes(original));assert.match(t,/Current user correction/);assert.match(t,/Recorded user correction for verification/);assert.deepEqual((await context()).clarificationVersions,before.clarificationVersions);await shot('correction');
    });
    await check('package transition distinguishes missing responsibility permission holds and pending versions',async()=>{
      const beforeJob=await evaluate('AIAE.ctx().sys.jobs["context.package"]||null');await evaluate('(()=>{const b=Array.from(document.querySelectorAll("button")).find(b=>b.querySelector(".c-btn__label")?.textContent.trim()==="Create Context Package");b.disabled=false;b.removeAttribute("aria-disabled");b.dataset.action="ctx-open-package";b.click();})()');await pause(200);assert.deepEqual(await evaluate('AIAE.ctx().sys.jobs["context.package"]||null'),beforeJob);assert.match(await evaluate('location.href'),/view=analysis/);
      await evaluate('AIAE.store.commit("Verification recorded gap responsibility",st=>{const sys=st.systems['+JSON.stringify(projectId)+'];sys.context.gapDetails=sys.context.gapDetails||{};AIAE.content(sys,"context").topics.forEach(t=>t.facts.forEach(f=>{if(f.gap||f.conflict)sys.context.gapDetails[f.id]={impact:"Affected requirement",priority:"High",ownerId:"u-aiko",treatment:"Follow up",action:"Confirm with business",by:"u-aiko",at:Date.now()};}));const src=sys.context.sources[0];src.version=null;src.metadataPending={ownerId:"u-aiko",action:"Obtain recorded source revision"};})');await navigate(route());await state();await evaluate('document.querySelector("[data-tour=source-details]").open=true');await click('[data-action=ctx-confirm-sources]');assert.equal((await context()).sourceDetails.sources[0].version,null);assert.equal(await evaluate('Array.from(document.querySelectorAll("button")).find(b=>b.querySelector(".c-btn__label")?.textContent.trim()==="Create Context Package").getAttribute("aria-disabled")==="true"'),false);
      await evaluate('AIAE.store.commit("Verification missing authority",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources[0].permittedUse=null;})');await navigate(route());await state();assert.equal(await evaluate('Array.from(document.querySelectorAll("button")).find(b=>b.querySelector(".c-btn__label")?.textContent.trim()==="Create Context Package").getAttribute("aria-disabled")==="true"'),true);
      await evaluate('AIAE.store.commit("Restore recorded authority",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources[0].permittedUse="Permitted project development test data";})');await navigate(route());await state();await evaluate('document.querySelector("[data-tour=source-details]").open=true');if(await evaluate('!!document.querySelector("[data-action=ctx-confirm-sources]")'))await click('[data-action=ctx-confirm-sources]');
      await click('[data-action=ctx-open-package]');await pause(350);assert.match(await evaluate('location.href'),/view=package/);assert.equal(await evaluate('AIAE.ctx().sys.jobs["context.package"].status'),'running');await navigate(route());await state();
    });
    await check('simulation retry and empty input action keep current project and saved data',async()=>{
      const before=await context();for(const sim of ['loading','error','empty']){await navigate(route()+'&sim='+sim);await state();assert.match(await text(),/simulated state/i);assert.deepEqual(await context(),before);if(sim!=='loading'){await click('[data-action=ctx-retry-analysis]');await pause(200);assert.match(await evaluate('location.href'),/view=analysis/);assert.doesNotMatch(await evaluate('location.href'),/sim=/);assert.deepEqual(await context(),before);}}
      await evaluate('AIAE.store.commit("Verification empty sources",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources=[];})');await navigate(route());await state();assert.match(await text(),/Add file to this project/);assert.equal(await evaluate('document.querySelector("[data-action=ctx-pick][data-input=ctx-strip-file]").tagName'),'BUTTON');assert.ok(await evaluate('!!document.querySelector("#ctx-strip-file")'));await shot('empty');await evaluate('AIAE.store.commit("Restore sources",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources='+JSON.stringify(before.sources)+';})');await navigate(route());await state();
    });
    await check('analysis progress counts actual eligible and held source states',async()=>{
      const sources=(await context()).sources;await evaluate('AIAE.store.commit("Verification progress",st=>{const sys=st.systems['+JSON.stringify(projectId)+'];sys.jobs["context.analysis"].status="running";sys.jobs["context.analysis"].progress=80;sys.context.sources.forEach((s,i)=>{s.status=i<2?"read":i===2?"reading":i===3?"queued":i===4?"quarantined":"unreadable";});})');await navigate(route());await state();assert.match(await text(),/2 read.*1 reading.*1 queued.*2 held/);await shot('progress');await evaluate('AIAE.store.commit("Restore progress",st=>{const sys=st.systems['+JSON.stringify(projectId)+'];sys.jobs["context.analysis"].status="done";sys.context.sources='+JSON.stringify(sources)+';})');await navigate(route());await state();
    });
    await check('mobile controls keyboard focus and prior questionnaire remain usable',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});await navigate(route());await state();await noOverflow();await shot('mobile');await evaluate('document.querySelector("[data-tour=source-details]").open=true');await click('[data-action=ctx-source-edit]');await noOverflow();await evaluate('(()=>{const e=document.querySelector("[name=version]");e.scrollIntoView({block:"center",behavior:"instant"});e.focus();})()');assert.equal(await evaluate('document.activeElement.name'),'version');await shot('mobile-source-editor');await click('[data-action=ctx-source-cancel]');await click('[data-action=ctx-gap-edit]');await noOverflow();await click('[data-action=ctx-gap-cancel]');
      const versions=(await context()).clarificationVersions;await navigate('context.html?sys='+projectId+'&view=conversation');await state();assert.match(await text(),/Questionnaire version/);assert.deepEqual((await context()).clarificationVersions,versions);await click('[data-action=ctx-edit-clarifications]');assert.ok(await evaluate('!!document.querySelector("form[data-form=ctx-clarifications]")'));await click('[data-action=ctx-cancel-clarification-edit]');
    });

    await check('approved package record remains available without restarting drafting',async()=>{
      await navigate(route());await state();const before=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.gates.context))');const jobBefore=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.jobs["context.package"]))');
      await evaluate('AIAE.store.commit("Verification approved record",st=>{st.systems['+JSON.stringify(projectId)+'].gates.context.status="approved";})');await navigate(route());await state();const a=await evaluate('Array.from(document.querySelectorAll("a")).find(a=>a.textContent.includes("Open Context Package"))?.getAttribute("href")');assert.ok(a&&a.includes('view=package'));assert.equal(await evaluate('!!document.querySelector("[data-action=ctx-open-package]")'),false);assert.deepEqual(await evaluate('AIAE.ctx().sys.jobs["context.package"]'),jobBefore);
      await evaluate('AIAE.store.commit("Restore gate",st=>{st.systems['+JSON.stringify(projectId)+'].gates.context='+JSON.stringify(before)+';})');await navigate(route());await state();
    });
    await check('concrete Japan preview route and scoped tour targets',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});const url='context.html?sys=jp-newsletter&ws=ws-jp-digital-sales&view=analysis&at=context.ready&u=1';await navigate(url);await state();assert.ok(await evaluate('!!document.querySelector("[data-tour=understanding]")'));assert.match(await text(),/Read-only tour preview/);assert.match(await text(),/Japan Newsletter/);await noOverflow();await shot('browser-route-preview');const steps=await evaluate('AIAE.registry.tourSteps.filter(s=>["T12","T13","T14"].includes(s.id))');assert.equal(steps.length,2);const tourSource=fs.readFileSync(path.join(app,"assets/js/data/tour-steps.js"),"utf8");assert.match(tourSource,/id: 'T14'[\s\S]*?sys: 'jp-newsletter'[\s\S]*?highlight: 'pending-inputs'/);for(const step of steps){assert.equal(step.params.sys,'jp-newsletter');assert.equal(step.params.ws,'ws-jp-digital-sales');assert.ok(await evaluate('!!document.querySelector('+JSON.stringify('[data-tour="'+step.highlight+'"]')+')')||step.id==='T12');}fs.writeFileSync(path.join(output,'browser-route.json'),JSON.stringify({relative:url,absoluteFile:await evaluate('location.href'),readOnlyPreview:true},null,2));
    });
    // DYNAMIC_CHECKS

    await check('source edits stay isolated to the selected project',async()=>{
      await navigate(route());await state();const original=await context();await evaluate('AIAE.store.commit("Verification isolated project",st=>{const clone=JSON.parse(JSON.stringify(st.systems['+JSON.stringify(projectId)+']));clone.id="verification-page07-isolation";clone.name="Verification project";st.systems[clone.id]=clone;})');await navigate('context.html?sys=verification-page07-isolation&view=analysis');await state();await evaluate('document.querySelector("[data-tour=source-details]").open=true');await click('[data-action=ctx-source-edit]');await setField('version','Isolated recorded revision');await evaluate('document.querySelector("form[data-form=ctx-source-save]").requestSubmit()');await pause(200);assert.equal(await evaluate('AIAE.ctx().sys.context.sources[0].version'),'Isolated recorded revision');assert.deepEqual(await context(),original);await navigate(route());await state();assert.deepEqual(await context(),original);
    });
    await check('protected questionnaire package shared-control wizard boundaries',async()=>{

      const crypto=require('node:crypto');const hash=t=>crypto.createHash('sha256').update(t).digest('hex');const prior=JSON.parse(fs.readFileSync(path.join(__dirname,'boundary-before.json'),'utf8'));const s=fs.readFileSync(path.join(app,'assets/js/pages/context.js'),'utf8').replace(/\r\n/g,'\n');
      for(const [key,value] of Object.entries(prior)){if(value.end)assert.equal(hash(s.slice(s.indexOf(key),s.indexOf(value.end))),value.hash,key);else assert.equal(hash(fs.readFileSync(path.join(app,key))),value.hash,key);}
    });

    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);checks.push('no runtime errors or external requests');
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-understanding-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();
