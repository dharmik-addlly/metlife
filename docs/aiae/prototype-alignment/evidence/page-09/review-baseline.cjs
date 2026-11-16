// Independent Page 08 acceptance check. Run with Node 22+ and installed Edge.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { spawn } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '../../../../..');
const app = path.join(root, 'metlife-lead-nurture-aiae');
const output = path.join(__dirname, 'baseline');
fs.mkdirSync(output, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-baseline-review-'));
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








    const saved=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-08/verified/checkpoint.json'),'utf8'));const approval=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-08/verified/approval.json'),'utf8'));const projectId=saved.projectId,sys=saved.state.systems[projectId];sys.context.packageVersions=sys.context.packageVersions.filter(v=>v.number<=approval.record.version);sys.context.approval=approval.record;sys.gates.context=approval.gate;sys.gates.repoBaseline.status='not-ready';sys.gates.repoBaseline.signoffs={};sys.gates.repoBaseline.history=[];delete sys.repo.baseline;saved.state.session.userId=Array.isArray(sys.approvers.prReviewer)?sys.approvers.prReviewer[0]:sys.approvers.prReviewer;
    const route='context.html?sys='+projectId+'&view=package';await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await navigate('systems.html');await state();await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');await navigate(route);await state();const capture={route,repository:await evaluate('AIAE.ctx().sys.repo'),approvers:await evaluate('AIAE.ctx().sys.approvers'),actor:await evaluate('AIAE.ctx().user')};
    await check('baseline desktop mobile checks and partial signoff observation',async()=>{
      await click('[data-action=open-repo-baseline]');capture.desktop=await evaluate('document.querySelector("dialog.c-baseline-sheet").innerText');capture.checks=await evaluate('AIAE.ui.baselineChecks(AIAE.ctx().sys)');await shot('desktop');await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});capture.mobileOverflow=await evaluate('document.documentElement.scrollWidth>innerWidth+1');await shot('mobile');await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
      await evaluate('AIAE.store.commit("Baseline missing protection probe",st=>{delete st.systems['+JSON.stringify(projectId)+'].repo.mainProtected;})');capture.missingProtectionChecks=await evaluate('AIAE.ui.baselineChecks(AIAE.ctx().sys)');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await navigate(route);await state();await click('[data-action=open-repo-baseline]');await click('[data-action=baseline-connect]');capture.afterConnect=await evaluate('AIAE.ui.baselineChecks(AIAE.ctx().sys)');capture.beforeGate=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.gates.repoBaseline))');capture.capability=await evaluate('AIAE.lifecycle.canApprove(AIAE.ctx().sys,"repoBaseline",AIAE.ctx().user.id)');await evaluate('AIAE.ui.approveGate(AIAE.ctx(),"repoBaseline")');await pause(100);capture.afterGate=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.gates.repoBaseline))');capture.afterBaseline=await evaluate('AIAE.ctx().sys.repo.baseline');capture.messages=await evaluate('document.body.innerText.slice(-1000)');await pause(700);capture.afterUrl=await evaluate('location.href');fs.writeFileSync(path.join(output,'captures.json'),JSON.stringify(capture,null,2));
    });
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-baseline-review-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();

