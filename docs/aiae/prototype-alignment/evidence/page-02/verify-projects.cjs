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
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-projects-verification-'));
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

    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await navigate('systems.html?reset=1&firstrun=1&u=1'); await state();
    const initialSystems=await evaluate('AIAE.store.get().systems');
    const inspectText=async()=>{
      const text=await evaluate('document.body.innerText');
      assert.doesNotMatch(text,/\bexample\b|Healthy|Check monitoring|Stage \d+ of|Region fixed by your sign-in|Build, test and release|AIAE Lead Nurturing/i);
      assert.equal(await evaluate('document.documentElement.scrollWidth>innerWidth+1'),false);
      return text;
    };
    await check('first-time project wording, six-stage guidance and data disclosure',async()=>{
      const text=await inspectText();
      for(const phrase of ['Create your first lead-management project','Turn business requirements into a reviewable application with AI assistance and human approval.','Project: Japan lead-management POC','Create a project','Sample data'])assert.ok(text.includes(phrase),phrase);
      assert.equal(await evaluate('document.querySelectorAll(".p-systems-jstep").length'),6);
      const steps=await evaluate('Array.from(document.querySelectorAll(".p-systems-jstep__title")).map(e=>e.innerText.replace(/^Step \\d+:\\s*/,""))');
      for(const name of ['Context','Requirements','Design & plan','Build','Development checks','Handover'])assert.ok(steps.some(s=>s.includes(name)),name);
      assert.match(text,/formal QA, UAT and acceptance after handover/);
      assert.equal(await evaluate('document.querySelectorAll(".p-systems-cell").length'),2);
      assert.match(await evaluate('document.title'),/Lead-management projects.*AIAE Lead Management|Projects.*AIAE Lead Management/);
      await shot('first-time-desktop');
    });
    await navigate('systems.html?returning=1');await state();
    await check('returning portfolio preserves outcome data without live claims',async()=>{
      const text=await inspectText();
      for(const phrase of ['Lead-management projects','Projects with outcome data','Advisor handoffs','Business outcomes','332','Illustrative trend','Open project'])assert.ok(text.includes(phrase),phrase);
      const href=await evaluate('Array.from(document.querySelectorAll(".p-systems-card__next")).find(a=>a.textContent.includes("Open project"))?.getAttribute("href")');
      assert.match(href,/system\.html\?sys=jp-consult/);
      assert.deepEqual(await evaluate('AIAE.store.get().systems'),initialSystems);
      await shot('returning-desktop');
    });
    await check('filters, no-results reset and persistent card/table layout',async()=>{
      await evaluate('(()=>{const q=document.querySelector("[data-pfilter=q]");q.value="consultation";q.dispatchEvent(new Event("input",{bubbles:true}))})()');
      assert.equal(await evaluate('document.querySelectorAll(".p-systems-cell:not([hidden])").length'),1);
      await evaluate('(()=>{const q=document.querySelector("[data-pfilter=q]");q.value="zz-no-match";q.dispatchEvent(new Event("input",{bubbles:true}))})()');
      assert.equal(await evaluate('document.querySelector(".p-systems-noresults").hidden'),false);
      await click('[data-action="p-systems-clear"]');
      assert.equal(await evaluate('document.querySelectorAll(".p-systems-cell:not([hidden])").length'),2);
      await evaluate('(()=>{const s=document.querySelector("[data-pfilter=stage]");s.value="monitor";s.dispatchEvent(new Event("change",{bubbles:true}))})()');
      assert.equal(await evaluate('document.querySelectorAll(".p-systems-cell:not([hidden])").length'),1);
      await click('[data-action="p-systems-clear"]');
      await click('[data-action="p-systems-layout"][data-value="table"]');
      assert.equal(await evaluate('!!document.querySelector(".p-systems-table")'),true);
      await inspectText();await shot('table-desktop');
      await send('Page.reload');await pause(900);await state();
      assert.equal(await evaluate('!!document.querySelector(".p-systems-table")'),true);
      await click('[data-action="p-systems-layout"][data-value="grid"]');
    });
    await check('help sheet opens with six stages and closes with keyboard focus restored',async()=>{
      await click('[data-action="p-systems-how"]');
      assert.equal(await evaluate('document.querySelectorAll("#overlays .p-systems-jstep").length'),6);
      assert.doesNotMatch(await evaluate('document.querySelector("#overlays").innerText'),/Seven steps|Build, test and release|Data Owner approves|\bexample\b/);
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
      await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
      assert.equal(await evaluate('!!document.activeElement.closest("#overlays")'),true);
      await shot('how-it-works');
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await pause(200);
      assert.equal(await evaluate('document.querySelector("#overlays").innerText.trim()'),'');
      assert.equal(await evaluate('document.activeElement.dataset.action'),'p-systems-how');
    });
    await check('creation/review links and outcome-project Continue destination',async()=>{
      const links=await evaluate('Array.from(document.querySelectorAll("main a[href]")).map(a=>({text:a.innerText,href:a.getAttribute("href")}))');
      assert.ok(links.some(a=>a.href==='new-system.html?step=start'));
      assert.ok(links.some(a=>a.href==='approvals.html'));
      assert.ok(links.some(a=>/data\.html\?sys=jp-seminar/.test(a.href)));
      await evaluate('AIAE.store.commit("Verify resume target",s=>{s.session.lastVisited={sysId:"jp-consult",page:"operations",view:"overview",at:Date.now()}})');await pause(200);
      assert.match(await evaluate('document.querySelector(".p-systems-continue__actions a.c-btn").getAttribute("href")'),/system\.html\?sys=jp-consult/);
      assert.deepEqual(await evaluate('AIAE.store.get().systems'),initialSystems);
    });
    await check('shared platform/project labels and workspace tooltip',async()=>{
      assert.equal(await evaluate('document.querySelector(".s-brand__product").innerText'),'AIAE Lead Management');
      assert.doesNotMatch(await evaluate('document.querySelector("[data-tour=region-indicator]").title'),/sign-in|Entra|fixed/i);
      await click('[data-action="shell-search"]');
      assert.doesNotMatch(await evaluate('document.querySelector("#overlays").innerText'),/assigned through your sign-in|Systems in this workspace/);
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await pause(200);
    });
    await check('desktop empty/loading/error presentations and retry',async()=>{
      for(const sim of ['empty','loading','error']){
        await navigate('systems.html?sim='+sim);await state();await inspectText();await shot(sim+'-desktop');
        if(sim==='empty')assert.ok(await evaluate('!!document.querySelector(".p-systems-hero")'));
        if(sim==='error'){
          await click('[data-action="p-systems-retry"]');await pause(200);
          assert.ok(await evaluate('!!document.querySelector(".p-systems-grid,.p-systems-table")'));
        }
      }
    });
    await check('mobile first-time/returning layouts and required states remain reachable',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});
      for(const params of ['firstrun=1','returning=1','sim=empty','sim=loading','sim=error']){
        await navigate('systems.html?'+params);await state();await inspectText();await shot(params.replace('=','-')+'-mobile');
      }
    });
    await check('T03-T06 use Japan project context without example wording',async()=>{
      const steps=await evaluate('AIAE.registry.tourSteps.filter(s=>["T03","T04","T05","T06"].includes(s.id))');
      assert.equal(steps.length,1);assert.equal(steps[0].id,'T03');
      assert.doesNotMatch(JSON.stringify(steps),/\bexample\b|India|Priya|seven steps/i);
      assert.ok(steps.every(s=>s.params.ws==='ws-jp-digital-sales'));
      const source=fs.readFileSync(path.join(app,'assets/js/data/tour-steps.js'),'utf8');
      const definitions=source.slice(source.indexOf("id: 'T03'"),source.indexOf('/* ---------------------------------------------------------------- 3.'));
      for(const id of ['T03','T04','T05','T06'])assert.ok(definitions.includes("id: '"+id+"'"));
      assert.doesNotMatch(definitions,/\bexample\b|India|Priya|seven steps/i);
    });
    await check('Page 01 shared-title/no-scroll regression at 1280x650',async()=>{
      await send('Emulation.setDeviceMetricsOverride',{width:1280,height:650,deviceScaleFactor:1,mobile:false});
      await navigate('index.html');await state();
      assert.equal(await evaluate('document.title'),'Sign in \u00b7 AIAE Lead Management');
      assert.equal(await evaluate('document.documentElement.scrollHeight'),650);
      assert.match(await evaluate('document.body.innerText'),/Project: Japan lead-management POC/);
      assert.doesNotMatch(await evaluate('document.body.innerText'),/\bexample\b/);await shot('entry-regression');
    });
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    checks.push('no runtime errors or external network requests');
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-projects-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();
