// Independent Page 06 acceptance check. Run with Node 22+ and installed Edge.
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
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-questionnaire-verification-'));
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
    let projectId;const route=()=> 'context.html?sys='+projectId+'&view=conversation';
    const context=()=>evaluate('AIAE.store.get().systems['+JSON.stringify(projectId)+'].context');
    const setField=async(name,value)=>{await evaluate(`(()=>{const el=document.querySelector('[name='+CSS.escape(${JSON.stringify(name)})+']');if(!el)throw Error('Missing field '+${JSON.stringify(name)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));})()`);await pause(80);};
    const choose=async(name,value)=>{await evaluate(`(()=>{const el=Array.from(document.querySelectorAll('input')).find(e=>e.name===${JSON.stringify(name)}&&e.value===${JSON.stringify(value)});if(!el)throw Error('Missing choice '+${JSON.stringify(name)}+' '+${JSON.stringify(value)});el.click();})()`);await pause(80);};
    const edit=async()=>{await navigate(route());await state();if(!await evaluate('!!document.querySelector("form[data-form=ctx-clarifications]")'))await click('[data-action="ctx-edit-clarifications"]');};
    const submit=async()=>{await evaluate('document.querySelector("form[data-form=ctx-clarifications]").requestSubmit()');await pause(250);await state();};
    const fillListed=async()=>{await evaluate('(()=>{const form=document.querySelector("form[data-form=ctx-clarifications]");const names=[...new Set(Array.from(form.querySelectorAll("input[type=radio],input[type=checkbox]")).map(e=>e.name))];names.forEach(name=>{const inputs=Array.from(form.querySelectorAll("input")).filter(e=>e.name===name);inputs.forEach(e=>e.checked=false);const first=inputs.find(e=>!e.disabled&&!e.value.startsWith("__"));if(first){first.checked=true;first.dispatchEvent(new Event("change",{bubbles:true}));}});})()');await pause(150);};
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    const checkpointFile=path.join(output,'checkpoint.json');
    if(process.argv.includes('--remaining')&&fs.existsSync(checkpointFile)){
      const saved=JSON.parse(fs.readFileSync(checkpointFile,'utf8'));projectId=saved.projectId;
      await navigate('systems.html');await state();await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');await navigate(route());await state();
    }else{
      await navigate('new-system.html?step=start&reset=1&u=1');await state();await click('[data-action="wz-samples"]');await navigate('new-system.html?step=repository');await state();await click('[data-action="wz-finish"][data-later="1"]');await pause(350);await state();projectId=await evaluate('AIAE.ctx().sys.id');await navigate(route());await state();
    }
    afterCheck=async()=>fs.writeFileSync(checkpointFile,JSON.stringify({projectId,state:await evaluate('AIAE.store.get()')},null,2));
    await check('fresh clarification copy and all supplied source choices',async()=>{
      const t=await text();assert.ok(t.includes('Confirm the starting details for your project.'));assert.ok(t.includes('Context'));assert.doesNotMatch(t,/Stage 1 of 12|\bexample\b/);assert.match(await evaluate('document.title'),/AIAE Lead Management/);
      const c=await context();assert.equal(await evaluate('document.querySelectorAll("[data-clarification]").length'),9);
      const options=await evaluate('Array.from(document.querySelectorAll("input[name=clarify-clarify-source]")).map(e=>e.value)');for(const src of c.sources)assert.ok(options.includes(src.id),src.name);assert.ok(c.sources.length>3);await noOverflow();await shot('fresh-desktop');
    });
    await check('Other and secondary text survive validation and exclusive Not sure changes',async()=>{
      await edit();await fillListed();await choose('clarify-clarify-products','__other');await setField('clarify-clarify-products-other','Custom product alpha');
      await choose('clarify-clarify-goal-secondary','__other');await setField('clarify-clarify-goal-secondary-other','Custom measure alpha');
      await choose('clarify-clarify-handoff','__unsure');await submit();assert.match(await evaluate('location.href'),/view=conversation/);assert.ok(await evaluate('!!document.querySelector("[data-error]")'));assert.equal((await context()).clarificationVersions?.length||0,0);
      assert.equal(await evaluate('document.querySelector("[name=clarify-clarify-products-other]").value'),'Custom product alpha');assert.equal(await evaluate('document.querySelector("[name=clarify-clarify-goal-secondary-other]").value'),'Custom measure alpha');
      await choose('clarify-clarify-products','__unsure');assert.deepEqual(await evaluate('Array.from(document.querySelectorAll("input[name=clarify-clarify-products]:checked")).map(e=>e.value)'),['__unsure']);await choose('clarify-clarify-products','__other');assert.equal(await evaluate('document.querySelector("input[name=clarify-clarify-products][value=__unsure]").checked'),false);
      await setField('clarify-clarify-products-other','Custom product alpha');await setField('clarify-clarify-handoff-owner','u-aiko');await setField('clarify-clarify-handoff-action','Confirm permitted advisor destination');
      const source=(await context()).sources[4];await setField('clarify-clarify-products-source',source.id);await submit();assert.match(await evaluate('location.href'),/view=analysis/);
      const c=await context();assert.equal(c.clarificationVersions.length,1);assert.equal(c.clarifications.find(q=>q.id==='clarify-handoff').status,'skipped');assert.equal(c.clarifications.find(q=>q.id==='clarify-handoff').unknown.ownerId,'u-aiko');
    });
    await check('first saved version has accurate actor source unknowns and custom edit hydration',async()=>{
      await navigate(route());await state();const c=await context();const v=c.clarificationVersions[0];assert.equal(v.by,'u-aiko');assert.ok(v.at);const q=v.questions.find(q=>q.id==='clarify-products');assert.equal(q.answeredBy,'u-aiko');assert.equal(q.sourceRef.kind,'file');assert.equal(q.sourceRef.id,c.sources[4].id);assert.equal(q.sourceRef.name,c.sources[4].name);
      assert.match(await text(),/Unresolved/);assert.match(await text(),/Confirm permitted advisor destination/);await shot('saved-v1');
      await click('[data-action="ctx-edit-clarifications"]');assert.equal(await evaluate('document.querySelector("[name=clarify-clarify-products-other]").value'),'Custom product alpha');assert.equal(await evaluate('document.querySelector("[name=clarify-clarify-goal-secondary-other]").value'),'Custom measure alpha');assert.ok(await evaluate('document.querySelector("input[name=clarify-clarify-products][value=__other]").checked'));
      await setField('clarify-clarify-products-other','Unsaved replacement');await click('[data-action="ctx-cancel-clarification-edit"]');assert.deepEqual((await context()).clarificationVersions[0],v);await navigate(route());await state();await click('[data-action="ctx-edit-clarifications"]');assert.equal(await evaluate('document.querySelector("[name=clarify-clarify-products-other]").value'),'Custom product alpha');
    });
    await check('second version preserves first snapshot and unresolved secondary responsibility',async()=>{
      await edit();const first=(await context()).clarificationVersions[0];await setField('clarify-clarify-products-other','Custom product beta');await choose('clarify-clarify-goal-secondary','__unsure');await submit();assert.match(await evaluate('location.href'),/view=conversation/);assert.equal((await context()).clarificationVersions.length,1);
      await setField('clarify-clarify-goal-secondary-owner','p-yuki');await setField('clarify-clarify-goal-secondary-action','Agree the success measure');await submit();assert.match(await evaluate('location.href'),/view=analysis/);const c=await context();assert.equal(c.clarificationVersions.length,2);assert.deepEqual(c.clarificationVersions[0],first);assert.equal(c.clarifications.find(q=>q.id==='clarify-goal').secondaryUnknown.ownerId,'p-yuki');
    });
    await check('older questionnaire is read-only and Edit always opens latest answers',async()=>{
      await navigate(route());await state();const before=await context();await evaluate('(()=>{const el=document.querySelector("[data-action=ctx-clarification-version]");el.value=el.options[0].value;el.dispatchEvent(new Event("change",{bubbles:true}));})()');await pause(150);
      assert.match(await text(),/Custom product alpha/);assert.ok(!await evaluate('!!document.querySelector("form[data-form=ctx-clarifications]")'));assert.deepEqual(await context(),before);await shot('older-version');await click('[data-action="ctx-edit-clarifications"]');assert.equal(await evaluate('document.querySelector("[name=clarify-clarify-products-other]").value'),'Custom product beta');await click('[data-action="ctx-cancel-clarification-edit"]');assert.deepEqual(await context(),before);
    });
    await check('held sources unavailable and remain held across submit and every job transition',async()=>{
      await evaluate('AIAE.store.commit("Verification held sources",st=>{const sys=st.systems['+JSON.stringify(projectId)+'];sys.context.sources[0].status="quarantined";sys.context.sources[0].quarantineReason="Held verification input";sys.context.sources[1].status="queued";sys.context.sources[1].unreadable=true;})');await edit();
      const c=await context();for(const src of c.sources.slice(0,2)){assert.equal(await evaluate('document.querySelector('+JSON.stringify('input[name=clarify-clarify-source][value="'+src.id+'"]')+')?.disabled'),true);}
      assert.match(await text(),/Held|held|Quarantined|quarantined/);await choose('clarify-clarify-source','ask-on-conflict');await submit();assert.match(await evaluate('location.href'),/view=analysis/);
      let statuses=(await context()).sources.slice(0,2).map(s=>s.status);assert.deepEqual(statuses,['quarantined','unreadable']);
      const transitions=await evaluate('(()=>{const sys=AIAE.store.get().systems['+JSON.stringify(projectId)+'];const def=AIAE.registry.jobDefs["context.analysis"];const content=AIAE.content(sys,"context");const result=[];def.steps(sys,content).forEach((step,i)=>{def.onStep(sys,step,i,content);result.push(sys.context.sources.slice(0,2).map(s=>s.status));});def.complete(sys,content);result.push(sys.context.sources.slice(0,2).map(s=>s.status));return result;})()');for(const pair of transitions)assert.deepEqual(pair,['quarantined','unreadable']);fs.writeFileSync(path.join(output,'held-transitions.json'),JSON.stringify(transitions,null,2));
    });
    await check('saved loading error empty and true no-source states do not mutate answers',async()=>{
      await navigate(route());await state();const saved=(await context()).clarificationVersions;for(const sim of ['loading','error','empty']){await navigate(route()+'&sim='+sim);await state();assert.match(await text(),/simulated state/i);await noOverflow();await shot(sim);assert.deepEqual((await context()).clarificationVersions,saved);}
      const action=await evaluate('Array.from(document.querySelectorAll("[data-action]")).find(e=>/Return|Try again/.test(e.textContent))?.dataset.action');if(action){await click('[data-action="'+action+'"]');await pause(150);assert.deepEqual((await context()).clarificationVersions,saved);}
      const cloneId='verification-legacy';await evaluate('AIAE.store.commit("Verification project isolation",st=>{const original=st.systems['+JSON.stringify(projectId)+'];const clone=JSON.parse(JSON.stringify(original));clone.id="verification-legacy";clone.name="Legacy questionnaire project";delete clone.context.clarificationVersions;clone.context.clarifications.forEach(q=>{delete q.answeredBy;delete q.sourceRef;});st.systems[clone.id]=clone;})');
      await navigate('context.html?sys='+cloneId+'&view=conversation');await state();assert.match(await text(),/Previous saved answers/);assert.match(await text(),/Unknown|unknown|Not recorded|not recorded/);await shot('legacy');assert.deepEqual((await context()).clarificationVersions,saved);await click('[data-action="ctx-edit-clarifications"]');await fillListed();await submit();const legacyVersions=await evaluate('AIAE.ctx().sys.context.clarificationVersions');assert.equal(legacyVersions[0].legacy,true);assert.equal(legacyVersions[0].by,null);assert.ok(legacyVersions[0].questions.every(q=>!q.answeredBy));assert.equal(legacyVersions[1].by,'u-aiko');assert.deepEqual((await context()).clarificationVersions,saved);
      await evaluate('AIAE.store.commit("Verification no sources",st=>{st.systems["verification-legacy"].context.sources=[];})');await navigate('context.html?sys='+cloneId+'&view=conversation');await state();assert.match(await text(),/No .*source|No .*input|No .*document|Add .*input|Add .*document/i);assert.deepEqual((await context()).clarificationVersions,saved);
    });
    await check('mobile form history and keyboard access remain reachable',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});await edit();await noOverflow();await shot('mobile-form');
      for(const name of ['clarify-clarify-products-other','clarify-clarify-handoff-owner','clarify-clarify-goal-secondary-action']){const r=await evaluate(`(()=>{const el=document.querySelector('[name='+CSS.escape(${JSON.stringify(name)})+']');el.scrollIntoView({block:'center',behavior:'instant'});el.focus({preventScroll:true});const r=el.getBoundingClientRect();return {top:r.top,bottom:r.bottom,focus:document.activeElement===el}})()`);assert.ok(r.top>=0&&r.bottom<=844&&r.focus,JSON.stringify({name,r}));}
      await click('[data-action="ctx-cancel-clarification-edit"]');await noOverflow();await shot('mobile-review');
    });
    await check('historical source evidence survives new holds and initial simulated states stay local',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
      const before=(await context()).clarificationVersions;
      await evaluate('AIAE.store.commit("Verification historical source hold",st=>{st.systems['+JSON.stringify(projectId)+'].context.sources[4].status="quarantined";})');await edit();
      await submit();assert.match(await evaluate('location.href'),/view=conversation/);assert.deepEqual((await context()).clarificationVersions,before);
      await setField('clarify-clarify-products-source','person');const eligible=(await context()).sources[5];await setField('clarify-clarify-goal-source',eligible.id);await submit();assert.match(await evaluate('location.href'),/view=analysis/);
      const after=(await context()).clarificationVersions;assert.deepEqual(after.slice(0,before.length),before);assert.equal(after.at(-1).questions.find(q=>q.id==='clarify-goal').sourceRef.version,eligible.version||null);
      fs.writeFileSync(path.join(output,'historical-source-preservation.json'),JSON.stringify({priorVersions:before.length,currentVersions:after.length,priorSnapshotsUnchanged:true,heldSourceId:(await context()).sources[4].id,recordedVersion:after.at(-1).questions.find(q=>q.id==='clarify-goal').sourceRef.version},null,2));
      await evaluate('AIAE.store.commit("Verification initial states",st=>{const clone=JSON.parse(JSON.stringify(st.systems['+JSON.stringify(projectId)+']));clone.id="verification-initial";delete clone.context.clarificationVersions;clone.context.clarifications.forEach(q=>{q.status="pending";q.answer=null;q.secondaryAnswer=null;});st.systems[clone.id]=clone;})');
      const initial=await evaluate('AIAE.store.get().systems["verification-initial"].context');
      for(const sim of ['loading','error','empty']){await navigate('context.html?sys=verification-initial&view=conversation&sim='+sim);await state();assert.match(await text(),/simulated state/i);assert.deepEqual(await evaluate('AIAE.store.get().systems["verification-initial"].context'),initial);}
      await navigate(route());await state();assert.deepEqual((await context()).clarificationVersions,after);
    });
    await check('protected renderer shared-control wizard boundaries and tour context',async()=>{
      const crypto=require('node:crypto');const hash=t=>crypto.createHash('sha256').update(t).digest('hex');const prior=JSON.parse(fs.readFileSync(path.join(__dirname,'boundary-before.json'),'utf8'));const s=fs.readFileSync(path.join(app,'assets/js/pages/context.js'),'utf8').replace(/\r\n/g,'\n');
      for(const [key,value] of Object.entries(prior)){if(value.end)assert.equal(hash(s.slice(s.indexOf(key),s.indexOf(value.end))),value.hash,key);else assert.equal(hash(fs.readFileSync(path.join(app,key))),value.hash,key);}
      const steps=await evaluate('AIAE.registry.tourSteps.filter(s=>["T77","T15"].includes(s.id))');assert.equal(steps.length,2);for(const step of steps){assert.doesNotMatch(JSON.stringify(step),/Priya|India|\bexample\b/);assert.match(JSON.stringify(step),/jp-newsletter|ws-jp-digital-sales/);}
      await send('Emulation.setDeviceMetricsOverride',{width:1280,height:650,deviceScaleFactor:1,mobile:false});await navigate('index.html');await state();assert.equal(await evaluate('document.documentElement.scrollHeight'),650);
    });
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);checks.push('no runtime errors or external requests');
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-questionnaire-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();
