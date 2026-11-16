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
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-inputs-verification-'));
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
  if (priorChecks.includes(name) && !name.startsWith('mobile ')) {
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
    const input=async(selector,value)=>{await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}))})()`);await pause(200);};
    const upload=async(name,content,type='text/plain')=>{await evaluate(`(()=>{const dt=new DataTransfer();dt.items.add(new File([${JSON.stringify(content)}],${JSON.stringify(name)},{type:${JSON.stringify(type)}}));const el=document.querySelector('#wz-documents-requirements');el.files=dt.files;el.dispatchEvent(new Event('change',{bubbles:true}));})()`);await pause(250);};
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await navigate('new-system.html?step=start&reset=1&u=1');await state();
    const systemSnapshot=await evaluate('AIAE.store.get().systems');
    await check('desktop entry copy, project context and required document gate',async()=>{
      const t=await text();for(const phrase of ['New project','Project name','Project owner','Name your project and add the inputs you have.','Files stay in this browser.','unresolved required inputs hold the affected work.'])assert.ok(t.includes(phrase),phrase);
      assert.doesNotMatch(t,/\bexample\b|System name|System owner/);assert.match(await evaluate('document.title'),/AIAE Lead Management/);
      assert.equal(await evaluate('AIAE.store.session().workspaceId'),'ws-jp-digital-sales');await noOverflow();await shot('desktop');
      await click('[data-action="wz-next"]');assert.match(await text(),/Upload a document to continue/);assert.match(await evaluate('location.href'),/step=start/);
    });
    await check('name and workspace owner edits autosave and reopen',async()=>{
      await input('[data-action="wz-name"]','Japan lead-management POC');
      await input('[data-action="wz-owner"]','Aiko Tanaka');
      await input('[data-action="wz-desc"]','Advisor handoff requirements');
      await navigate('new-system.html?step=start');await state();
      const w=await evaluate('AIAE.store.session().wizard');assert.equal(w.name,'Japan lead-management POC');assert.equal(w.description,'Advisor handoff requirements');assert.equal(w.ownerName,'Aiko Tanaka');assert.equal(w.ownerId,'u-aiko');
    });
    await check('local text file preview, keyboard dialog exit and saved content',async()=>{
      await upload('requirements.txt','Approved test input: route eligible leads to the advisor.');
      const docs=await evaluate('AIAE.store.session().wizard.docs');assert.equal(Object.values(docs).filter(d=>d.status==='ready').length,1);
      await click('[data-action="wz-preview"]');assert.match(await text(),/Approved test input: route eligible leads to the advisor/);await shot('text-preview');
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await pause(150);
      await navigate('new-system.html?step=start');await state();assert.match(JSON.stringify(await evaluate('AIAE.store.session().wizard.docs')),/Approved test input/);
    });
    await check('unsupported and empty files rejected, individual removal preserved',async()=>{
      await upload('bad.exe','not executable');await upload('empty.txt','');
      const docs=await evaluate('AIAE.store.session().wizard.docs');assert.equal(Object.values(docs).filter(d=>d.status==='unreadable').length,2);await shot('rejected-files');
      await evaluate('Array.from(document.querySelectorAll("[data-state=unreadable] [data-action=wz-clear]")).map(el=>el.dataset.item).forEach(id=>{const el=document.querySelector(`[data-action=wz-clear][data-item="${id}"]`);if(el)el.click()})');await pause(200);
      assert.equal(Object.values(await evaluate('AIAE.store.session().wizard.docs')).filter(d=>d.status==='unreadable').length,0);
    });
    await check('sample documents deduplicate, remove and continue without creating a project',async()=>{
      await click('[data-action="wz-samples"]');const count=await evaluate('Object.keys(AIAE.store.session().wizard.docs).length');assert.ok(count>1);
      await click('[data-action="wz-samples"]');assert.equal(await evaluate('Object.keys(AIAE.store.session().wizard.docs).length'),count);
      await click('[data-action="wz-clear"]');assert.equal(await evaluate('Object.keys(AIAE.store.session().wizard.docs).length'),count-1);await shot('sample-documents');
      await click('[data-action="wz-next"]');await pause(250);assert.match(await evaluate('location.href'),/step=people/);assert.deepEqual(await evaluate('AIAE.store.get().systems'),systemSnapshot);
    });
    await check('loading error empty states and retry preserve saved draft',async()=>{
      for(const sim of ['loading','error','empty']){
        await navigate('new-system.html?step=start&sim='+sim);await state();await noOverflow();await shot(sim);
        if(sim==='loading')assert.match(await text(),/Loading project inputs.*simulated state/);
        if(sim==='error'){assert.match(await text(),/Draft loading error.*simulated state/);await click('[data-action="wz-retry"]');await pause(250);assert.ok(await evaluate('!!document.querySelector("[data-action=wz-name]")'));}
      }
      assert.equal(await evaluate('AIAE.store.session().wizard.name'),'Japan lead-management POC');
    });
    await check('mobile inputs scroll to all controls with no horizontal overflow',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});await navigate('new-system.html?step=start');await state();await noOverflow();await shot('mobile');
      for(const selector of ['[data-action="wz-owner"]','#wz-documents-other + button','[data-action="wz-next"]']){
        if(!await evaluate(`!!document.querySelector(${JSON.stringify(selector)})`))continue;
        const rect=await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});el.scrollIntoView({block:'center',behavior:'instant'});el.focus({preventScroll:true});const r=el.getBoundingClientRect();return {top:r.top,bottom:r.bottom,focused:document.activeElement===el}})()`);assert.ok(rect.top>=0&&rect.bottom<=844&&rect.focused,JSON.stringify({selector,rect}));
      }
    });
    await check('explicit India workspace link preserved and Cancel returns to Projects',async()=>{
      await navigate('new-system.html?step=start&ws=ws-in-digital-marketing');await state();assert.equal(await evaluate('AIAE.store.session().workspaceId'),'ws-in-digital-marketing');
      assert.equal(await evaluate('AIAE.store.session().wizard.market'),'IN');
      const cancel=await evaluate('Array.from(document.querySelectorAll(".p-new-system-foot a")).find(a=>a.textContent.trim()==="Cancel")?.getAttribute("href")');assert.match(cancel,/systems.html/);
    });
    await check('T07 Japan context and untouched later-step implementation',async()=>{
      const step=await evaluate('AIAE.registry.tourSteps.find(s=>s.id==="T07")');assert.equal(step.params.ws,'ws-jp-digital-sales');assert.doesNotMatch(JSON.stringify(step),/\bexample\b|Priya|India/);assert.match(step.narration,/Aiko/);
      const crypto=require('node:crypto');const s=fs.readFileSync(path.join(app,'assets/js/pages/new-system.js'),'utf8').replace(/\r\n/g,'\n');
      const prior=JSON.parse(fs.readFileSync(path.join(__dirname,'boundary-before.json'),'utf8'));
      for(const [a,b] of [['  function viewPeople(','  function validate('],['  function validate(','  /* ------------------------------------------------------------------ page */']])assert.equal(crypto.createHash('sha256').update(s.slice(s.indexOf(a),s.indexOf(b))).digest('hex'),prior[a]);
    });
    await check('Pages01 and02 shared metadata regression',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:1280,height:650,deviceScaleFactor:1,mobile:false});await navigate('index.html');await state();assert.equal(await evaluate('document.documentElement.scrollHeight'),650);assert.match(await evaluate('document.title'),/AIAE Lead Management/);
      await navigate('systems.html?returning=1');await state();assert.equal(await evaluate('document.title'),'Lead-management projects '+String.fromCharCode(183)+' AIAE Lead Management');await noOverflow();
    });
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);checks.push('no runtime errors or external requests');
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-inputs-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();
