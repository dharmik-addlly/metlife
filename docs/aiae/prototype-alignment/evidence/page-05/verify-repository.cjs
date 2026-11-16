// Independent Page 02 acceptance check. Run with Node 22+ and installed Edge.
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
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-repository-verification-'));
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
  if (priorChecks.includes(name) && true) {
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
    const prep=async()=>{await navigate('new-system.html?step=start&reset=1&u=1');await state();await click('[data-action="wz-samples"]');await navigate('new-system.html?step=repository');await state();};
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await prep();
    const before=await evaluate('AIAE.store.session().wizard');const initialSystems=await evaluate('Object.keys(AIAE.store.get().systems)');
    await check('desktop repository copy and preserved configuration',async()=>{
      const t=await text();for(const p of ['New project','Your project','Project owner',"The repository holds this project's code. AIAE prepares changes on a separate branch for human review.",'Simulate SSO authorization','Proposed permissions','No Azure connection.','Assigned reviewers verify the repository, base version and permitted changes.'])assert.ok(t.includes(p),p);
      assert.doesNotMatch(t,/Your system|System owner|\bexample\b|The Code Reviewer confirms/);assert.equal(await evaluate('document.title'),'Repository '+String.fromCharCode(183)+' AIAE Lead Management');await noOverflow();await shot('desktop');
      assert.equal(await evaluate('document.querySelector("[name=org]").value'),'metlife-jp-aiae');assert.equal(await evaluate('document.querySelector("[name=devops]").value'),'Lead Nurturing');assert.equal(await evaluate('document.querySelector("[name=branch]").value'),'main');
    });
    await check('authorization state and settings persist without external connection',async()=>{
      assert.equal(await evaluate('!!document.querySelector("[data-action=wz-finish]:not([data-later])")'),false);
      await click('[data-action="wz-authorize"]');assert.equal(await evaluate('AIAE.store.session().wizard.repo.status'),'authorizing');await pause(1200);
      assert.equal(await evaluate('AIAE.store.session().wizard.repo.authorized'),true);assert.match(await text(),/Sample access ready/);
      await evaluate('(()=>{const el=document.querySelector("[data-action=wz-repo]");el.dispatchEvent(new Event("change",{bubbles:true}))})()');const repository=await evaluate('AIAE.store.session().wizard.repo');
      await navigate('new-system.html?step=repository');await state();assert.deepEqual(await evaluate('AIAE.store.session().wizard.repo'),repository);assert.deepEqual(await evaluate('AIAE.store.session().wizard.docs'),before.docs);assert.deepEqual(await evaluate('AIAE.store.session().wizard.approvers'),before.approvers);await shot('authorized');
    });
    await check('simulated loading access error guidance and retry preserve settings',async()=>{
      const saved=await evaluate('AIAE.store.session().wizard');await navigate('new-system.html?step=repository&sim=loading');await state();assert.match(await text(),/Loading repository settings.*simulated state/);await shot('loading');
      await navigate('new-system.html?step=repository&sim=error');await state();assert.match(await text(),/Repository access error.*simulated state/);assert.match(await text(),/Simulated access error/);await shot('error');
      await click('[data-action="wz-request-access"]');assert.match(await text(),/project settings/);await shot('access-guidance');await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await pause(100);assert.equal(await evaluate('!!document.querySelector("dialog[open]")'),false);
      await click('[data-action="wz-retry"]');await pause(200);assert.doesNotMatch(await evaluate('location.href'),/sim=error/);assert.deepEqual(await evaluate('AIAE.store.session().wizard'),saved);
    });
    await check('Continue creates one project with truthful simulated connection message',async()=>{
      if(!await evaluate('AIAE.store.session().wizard.repo.authorized')){await click('[data-action="wz-authorize"]');await pause(1200);}
      await evaluate('(()=>{const el=document.querySelector("[data-action=wz-finish]:not([data-later])");el.click();el.click()})()');await pause(1800);await state();await pause(250);
      assert.match(await evaluate('location.href'),/context.html.*view=conversation/);const t=await text();assert.match(t,/Project created/);assert.match(t,/The repository connection is simulated; required baseline review remains pending/);assert.doesNotMatch(t,/AIAE prepared clarification questions from your documents/);
      const sys=await evaluate('AIAE.ctx().sys');assert.equal(sys.repo.status,'connected');assert.equal(sys.checkpoint,'setup.created');assert.equal(await evaluate('Object.keys(AIAE.store.get().systems).length'),initialSystems.length+1);const residual=await evaluate('AIAE.store.session().wizard');if(residual){assert.equal(Object.keys(residual.docs).length,0);assert.equal(residual.repo.authorized,false);assert.equal(residual.repo.status,'idle');}fs.writeFileSync(path.join(output,'post-creation-draft.json'),JSON.stringify(residual,null,2));
      fs.writeFileSync(path.join(output,'connected-transition.json'),JSON.stringify({url:await evaluate('location.href'),repo:sys.repo,checkpoint:sys.checkpoint,message:t.match(/Project created[\s\S]{0,500}/)?.[0]},null,2));
    });
    await check('Connect later keeps repository unconnected and baseline review pending',async()=>{
      await prep();await click('[data-action="wz-finish"][data-later="1"]');await pause(250);await state();await pause(200);assert.match(await evaluate('location.href'),/context.html.*view=conversation/);assert.match(await text(),/Connect the repository from project settings; required baseline review remains pending/);
      const sys=await evaluate('AIAE.ctx().sys');assert.equal(sys.repo.status,'not-connected');assert.equal(sys.checkpoint,'setup.created');assert.equal(await evaluate('Object.keys(AIAE.store.get().systems).length'),initialSystems.length+1);
      fs.writeFileSync(path.join(output,'later-transition.json'),JSON.stringify({url:await evaluate('location.href'),repo:sys.repo,checkpoint:sys.checkpoint},null,2));
    });
    await check('mobile unconnected state and Back navigation are reachable',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});await prep();await noOverflow();await shot('mobile');
      for(const selector of ['[data-action="wz-authorize"]','[data-action="wz-finish"][data-later="1"]']){const r=await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});el.scrollIntoView({block:'center',behavior:'instant'});el.focus({preventScroll:true});const r=el.getBoundingClientRect();return {top:r.top,bottom:r.bottom,focus:document.activeElement===el}})()`);assert.ok(r.top>=0&&r.bottom<=844&&r.focus);}
      const saved=await evaluate('AIAE.store.session().wizard');await navigate('new-system.html?step=repository&sim=empty');await state();assert.deepEqual(await evaluate('AIAE.store.session().wizard'),saved);await noOverflow();
      await click('[data-action="wz-go"][data-step="people"]');await pause(200);assert.match(await evaluate('location.href'),/step=people/);assert.deepEqual(await evaluate('AIAE.store.session().wizard'),saved);
    });
    await check('T11 Japan context and exact copy-only creation boundary',async()=>{
      const step=await evaluate('AIAE.registry.tourSteps.find(s=>s.id==="T11")');assert.equal(step.params.ws,'ws-jp-digital-sales');assert.match(step.narration,/Aiko/);assert.doesNotMatch(JSON.stringify(step),/\bexample\b|Priya|India/);
      const crypto=require('node:crypto');const s=fs.readFileSync(path.join(app,'assets/js/pages/new-system.js'),'utf8').replace(/\r\n/g,'\n');const prior=JSON.parse(fs.readFileSync(path.join(__dirname,'boundary-before.json'),'utf8'));const hash=t=>crypto.createHash('sha256').update(t).digest('hex');
      for(const [a,b] of [['  function viewStart(','  /* ------------------------------------------------------------------ step 2:'],['  function viewPeople(','  /* ------------------------------------------------------------------ step 4:'],['  function validate(','  function finish(']])assert.equal(hash(s.slice(s.indexOf(a),s.indexOf(b))),prior[a]);
      const finish=s.slice(s.indexOf('  function finish('),s.indexOf('  /* ------------------------------------------------------------------ page */')).replace(/st.session.flash = later[\s\S]*?;\n/,'FLASH_COPY;\n');assert.equal(hash(finish),prior.finishWithoutFlash);
      for(const f of ['assets/js/pages/context.js','assets/js/components.js','assets/js/data/workspaces.js'])assert.equal(hash(fs.readFileSync(path.join(app,f))),prior[f]);
    });
    await check('prior wizard titles and Page01 fit remain intact',async()=>{
      for(const step of ['start','people']){await navigate('new-system.html?step='+step);await state();assert.match(await evaluate('document.title'),/AIAE Lead Management/);}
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
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-repository-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();
