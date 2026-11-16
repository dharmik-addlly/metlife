// Independent Page 02 acceptance check. Run with Node 22+ and installed Edge.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { spawn } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '../../../../..');
const app = path.join(root, 'metlife-lead-nurture-aiae');
const output = path.join(__dirname, process.argv.includes('--empty-only') ? 'empty-state-correction' : 'verified');
fs.mkdirSync(output, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-reviewers-verification-'));
const browser = spawn('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', [
  '--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile,
  '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--allow-file-access-from-files', '--no-sandbox', '--disable-gpu', 'about:blank'
], { stdio: 'ignore', windowsHide: true });
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const checks = [], errors = [], external = [], pending = new Map();
const priorChecks = process.argv.includes('--remaining') && fs.existsSync(path.join(output, 'results.json'))
  ? JSON.parse(fs.readFileSync(path.join(output, 'results.json'), 'utf8')).checks : [];
let ws, id = 0;
const timeout = setTimeout(() => { browser.kill(); process.exit(2); }, 90000);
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
  if(process.argv.includes('--empty-only') && !name.startsWith('empty simulation'))return;
  if (priorChecks.includes(name) && !name.startsWith('empty simulation')) {
    checks.push(name); console.log('PRIOR PASS ' + name); return;
  }
  await run(); checks.push(name); console.log('PASS ' + name);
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
    const read=()=>evaluate('AIAE.store.session().wizard.approvers');
    const roleSelect=role=>'[data-action="wz-approver"][data-role="'+role+'"]';
    const choose=async(role,value)=>{await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(roleSelect(role))});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('change',{bubbles:true}));})()`);await pause(150);};
    const baseline=JSON.parse(fs.readFileSync(path.join(__dirname,'baseline/captures.json'),'utf8')).find(x=>x.state==='reloaded').approvers;
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await navigate('new-system.html?step=people&reset=1&u=1');await state();
    const defaults=await read();
    const systemSnapshot=await evaluate('AIAE.store.get().systems');
    const retained=['businessOwner','techLead','dataOwner','designReviewers','securityOwner','prReviewer','qaLead','deploymentOwner','uatTech','uatBiz','opsOwner'];
    await check('desktop retained roles and exact responsibility boundary',async()=>{
      const t=await text();for(const phrase of ['New project','Reviewers and contacts','Context and requirements','Design and development review','Handover','MetLife after handover','Selecting a person assigns responsibility; it does not approve any work.','MetLife owns formal QA, UAT, acceptance and subsequent operation after handover.'])assert.ok(t.includes(phrase),phrase);
      assert.doesNotMatch(t,/Budget Owner|Governance Owner|Advanced roles|\bexample\b|Approves delivery time and budget/);
      const roles=await evaluate('Array.from(document.querySelectorAll("[data-action=wz-approver]")).map(e=>e.dataset.role)');assert.equal(roles.length,12);assert.deepEqual([...new Set(roles)].sort(),retained.slice().sort());assert.equal(roles.filter(r=>r==='designReviewers').length,2);
      assert.equal(await evaluate('document.title'),'Reviewers and contacts '+String.fromCharCode(183)+' AIAE Lead Management');await noOverflow();await shot('desktop');
    });
    await check('reviewer edit persists, reset changes visible keys only',async()=>{
      await evaluate('AIAE.store.commit("Verification legacy values",st=>{st.session.wizard.approvers.budgetOwner="legacy-budget-marker";st.session.wizard.approvers.governanceOwner="legacy-arb-marker";})');
      await choose('businessOwner','p-yuki');assert.equal((await read()).businessOwner,'p-yuki');assert.match(await text(),/Changed from default/);
      await navigate('new-system.html?step=people');await state();assert.equal((await read()).businessOwner,'p-yuki');
      await click('[data-action="wz-approvers-reset"]');const current=await read();for(const role of retained)assert.deepEqual(current[role],defaults[role]);assert.equal(current.budgetOwner,'legacy-budget-marker');assert.equal(current.governanceOwner,'legacy-arb-marker');
      assert.deepEqual(await evaluate('AIAE.store.get().systems'),systemSnapshot);
    });
    await check('unknown and missing reviewer values display no invented person',async()=>{
      await evaluate('AIAE.store.commit("Verification missing assignments",st=>{st.session.wizard.approvers.businessOwner="missing-person";st.session.wizard.approvers.dataOwner=null;})');await navigate('new-system.html?step=people');await state();
      for(const role of ['businessOwner','dataOwner']){const selected=await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(roleSelect(role))});return {value:el.value,label:el.options[el.selectedIndex].text}})()`);assert.equal(selected.value,'');assert.match(selected.label,/Choose a person|Not assigned/);}
      assert.equal((await read()).businessOwner,'missing-person');assert.equal((await read()).dataOwner,null);await shot('unassigned');
      await choose('businessOwner','u-aiko');assert.equal((await read()).businessOwner,'u-aiko');await click('[data-action="wz-approvers-reset"]');
    });
    await check('empty simulation is visibly unassigned and never changes saved assignments',async()=>{
      const before=await read();await navigate('new-system.html?step=people&sim=empty');await state();assert.match(await text(),/Unassigned reviewers.*simulated state/);
      assert.equal(await evaluate('Array.from(document.querySelectorAll("[data-action=wz-approver]")).every(e=>e.value==="")'),true);await shot('empty');
      await choose('businessOwner','p-yuki');assert.deepEqual(await read(),before);assert.equal(await evaluate('Array.from(document.querySelectorAll("button")).find(e=>e.querySelector(".c-btn__label")?.textContent==="Reset defaults").getAttribute("aria-disabled")'),"true");assert.equal(await evaluate('Array.from(document.querySelectorAll("button")).find(e=>e.querySelector(".c-btn__label")?.textContent==="Continue").getAttribute("aria-disabled")'),"true");await click('[data-action="wz-retry"]');await pause(200);assert.deepEqual(await read(),before);assert.equal(await evaluate('document.querySelector("[data-action=wz-approver]").disabled'),false);
      await navigate('new-system.html?step=people');await state();assert.deepEqual(await read(),before);
    });
    await check('loading error and retry preserve assignments',async()=>{
      const before=await read();for(const sim of ['loading','error']){await navigate('new-system.html?step=people&sim='+sim);await state();await noOverflow();await shot(sim);assert.match(await text(),sim==='loading'?/Loading reviewers.*simulated state/:/Reviewer loading error.*simulated state/);}
      await click('[data-action="wz-retry"]');await pause(250);assert.ok(await evaluate('!!document.querySelector("[data-action=wz-approver]")'));assert.deepEqual(await read(),before);
    });
    await check('mobile grouped form and keyboard-focus reachability',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});await navigate('new-system.html?step=people');await state();await noOverflow();await shot('mobile');
      for(const role of ['businessOwner','designReviewers','deploymentOwner','opsOwner']){const rect=await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(roleSelect(role))});el.scrollIntoView({block:'center',behavior:'instant'});el.focus({preventScroll:true});const r=el.getBoundingClientRect();return {top:r.top,bottom:r.bottom,focus:document.activeElement===el}})()`);assert.ok(rect.top>=0&&rect.bottom<=844&&rect.focus,JSON.stringify({role,rect}));}
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});assert.ok(await evaluate('document.activeElement!==document.body'));
    });
    await check('Back and Continue retain destinations without approving or creating',async()=>{
      const before=await read();await click('[data-action="wz-go"][data-step="start"]');await pause(250);assert.match(await evaluate('location.href'),/step=start/);assert.deepEqual(await read(),before);
      await navigate('new-system.html?step=people');await state();await click('[data-action="wz-next"]');await pause(250);assert.match(await evaluate('location.href'),/step=repository/);assert.deepEqual(await read(),before);assert.deepEqual(await evaluate('AIAE.store.get().systems'),systemSnapshot);
    });
    await check('T10 Japan context and protected source boundaries',async()=>{
      const step=await evaluate('AIAE.registry.tourSteps.find(s=>s.id==="T10")');assert.equal(step.params.ws,'ws-jp-digital-sales');assert.doesNotMatch(JSON.stringify(step),/\bexample\b|Priya|India|pilot release/);assert.match(step.narration,/Aiko/);
      const crypto=require('node:crypto');const s=fs.readFileSync(path.join(app,'assets/js/pages/new-system.js'),'utf8').replace(/\r\n/g,'\n');const prior=JSON.parse(fs.readFileSync(path.join(__dirname,'boundary-before.json'),'utf8'));
      for(const [a,b] of [['  function viewStart(','  /* ------------------------------------------------------------------ step 2:'],['  function viewRepository(','  /* ------------------------------------------------------------------ page */']])assert.equal(crypto.createHash('sha256').update(s.slice(s.indexOf(a),s.indexOf(b))).digest('hex'),prior[a]);
      for(const f of ['assets/js/components.js','assets/js/data/workspaces.js'])assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(app,f))).digest('hex'),prior[f]);
    });
    await check('prior Inputs and Page01 title fit regression plus India workspace',async()=>{
      await navigate('new-system.html?step=start&ws=ws-in-digital-marketing');await state();assert.equal(await evaluate('AIAE.store.session().wizard.market'),'IN');assert.match(await text(),/Name your project and add the inputs you have/);assert.match(await evaluate('document.title'),/AIAE Lead Management/);
      await send('Emulation.setDeviceMetricsOverride',{width:1280,height:650,deviceScaleFactor:1,mobile:false});await navigate('index.html');await state();assert.equal(await evaluate('document.documentElement.scrollHeight'),650);assert.match(await evaluate('document.title'),/AIAE Lead Management/);
    });
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);checks.push('no runtime errors or external requests');
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-reviewers-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();
