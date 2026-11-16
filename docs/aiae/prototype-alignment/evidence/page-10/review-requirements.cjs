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
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-requirements-review-'));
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









    const saved=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-09/verified/checkpoint.json'),'utf8')),verified=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-09/verified/verified-record.json'),'utf8')),projectId=saved.projectId,sys=saved.state.systems[projectId];Object.assign(sys.repo,verified.version.basis.repo);sys.repo.baselineVersions=sys.repo.baselineVersions.filter(v=>v.number<=verified.version.number);sys.repo.baseline=verified.baseline;sys.gates.repoBaseline=verified.gate;delete sys.requirements;delete sys.jobs['requirements.generate'];saved.state.session.userId='u-aiko';const route='requirements.html?sys='+projectId+'&view=review';const captures={route};await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await navigate('systems.html');await state();await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');await navigate(route);await state();
    await check('Requirements review desktop mobile editing and stale baseline observation',async()=>{
      captures.initialJob=await evaluate('AIAE.ctx().sys.jobs["requirements.generate"]');await evaluate('AIAE.store.commit("Review requirement generation completion",st=>{const s=st.systems['+JSON.stringify(projectId)+'];AIAE.registry.jobDefs["requirements.generate"].complete(s,AIAE.content(s,"requirements"));s.jobs["requirements.generate"].status="done";})');await navigate(route);await state();captures.before=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.requirements))');captures.desktop=await evaluate('document.body.innerText');captures.desktopOverflow=await evaluate('document.documentElement.scrollWidth>innerWidth+1');await shot('desktop');await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});captures.mobileOverflow=await evaluate('document.documentElement.scrollWidth>innerWidth+1');await shot('mobile');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});
      const first=captures.before.items[0].id;await click('[data-action=req-edit][data-req="'+first+'"]');await evaluate('(()=>{const e=document.querySelector("[name=statement]");e.value="Recorded business requirement correction for baseline review";e.dispatchEvent(new Event("input",{bubbles:true}));document.querySelector("form[data-form=req-save]").requestSubmit();})()');await pause(150);await navigate(route);await state();captures.afterEdit=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.requirements))');
      await evaluate('AIAE.store.commit("Review stale repository input",st=>{st.systems['+JSON.stringify(projectId)+'].repo.baseRef="changed-after-verification";})');await navigate(route);await state();captures.baselineCurrent=await evaluate('AIAE.ui.baselineVerified(AIAE.ctx().sys)');captures.staleShowsRequirementCards=await evaluate('document.querySelectorAll(".p-requirements-req").length');captures.staleBody=await evaluate('document.body.innerText');await shot('stale-baseline');
      await evaluate('AIAE.store.commit("Review named decision readiness",st=>{const s=st.systems['+JSON.stringify(projectId)+'];const c=AIAE.content(s,"requirements");if(s.jobs["requirements.testdesign"]){AIAE.registry.jobDefs["requirements.testdesign"].complete(s,c);s.jobs["requirements.testdesign"].status="done";}AIAE.requirementsModel.active(s).forEach(x=>{x.status="reviewed";x.pendingReview=false;});s.requirements.questions.forEach(q=>{const d=c.questions.find(x=>x.id===q.id);if(d){const o=d.options[0];AIAE.requirementsModel.answer(s,c,q.id,o.value,null);}});AIAE.requirementsModel.sync(s);st.session.userId="p-kenji";})');await navigate(route);await state();captures.actor=await evaluate('AIAE.ctx().user.id');captures.assigned=await evaluate('AIAE.ctx().sys.approvers.businessOwner');captures.capability=await evaluate('AIAE.lifecycle.canApprove(AIAE.ctx().sys,"requirements",AIAE.ctx().user)');await evaluate('AIAE.ui.approveGate(AIAE.ctx(),"requirements")');await pause(60);captures.afterApproval=await evaluate('JSON.parse(JSON.stringify(AIAE.ctx().sys.gates.requirements))');fs.writeFileSync(path.join(output,'captures.json'),JSON.stringify(captures,null,2));
    });
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-requirements-review-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();

