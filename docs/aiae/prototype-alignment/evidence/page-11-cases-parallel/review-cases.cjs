// One isolated, read-only source audit of the current Test cases route.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { spawn } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '../../../../..');
const app = path.join(root, 'metlife-lead-nurture-aiae');
const output = __dirname;
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-cases-audit-'));
const browser = spawn('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', [
  '--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile,
  '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--allow-file-access-from-files', '--no-sandbox', '--disable-gpu', 'about:blank'
], { stdio: 'ignore', windowsHide: true });
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const pending = new Map(), errors = [], external = [];
let ws, seq = 0;
const limit = setTimeout(() => { browser.kill(); process.exit(2); }, 120000);
function send(method, params = {}) { return new Promise((resolve, reject) => {
  const id = ++seq; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params }));
}); }
async function evaluate(expression) {
  const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
  return result.result.value;
}
async function navigate(file, query = '') {
  await send('Page.navigate', { url: pathToFileURL(path.join(app, file)).href + '?' + query + (query ? '&' : '') + 'freeze=1&coach=0' });
  await pause(800);
  await evaluate('document.fonts.ready.then(()=>true)');
}
async function shot(name) {
  await evaluate('document.getAnimations().forEach(a=>{if(a.effect.getTiming().iterations!==Infinity)a.finish()})');
  const result = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
  fs.writeFileSync(path.join(output, name + '.png'), Buffer.from(result.data, 'base64'));
}
(async () => {
  try {
    let port;
    for (let i = 0; i < 100; i++) { try { port = Number(fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0]); } catch (_) {} if (port) break; await pause(100); }
    if (!port) throw new Error('Edge debugging port unavailable');
    const targets = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json();
    ws = new WebSocket(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
    ws.onmessage = event => { const m = JSON.parse(event.data);
      if (pending.has(m.id)) { const call = pending.get(m.id); pending.delete(m.id); m.error ? call.reject(new Error(m.error.message)) : call.resolve(m.result); }
      else if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.text);
      else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map(x => x.value || x.description).join(' '));
      else if (m.method === 'Network.requestWillBeSent' && !/^(file:|data:|blob:|about:)/.test(m.params.request.url)) external.push(m.params.request.url);
    };
    await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
    const saved = JSON.parse(fs.readFileSync(path.join(__dirname, '../page-09/verified/checkpoint.json'), 'utf8'));
    const verified = JSON.parse(fs.readFileSync(path.join(__dirname, '../page-09/verified/verified-record.json'), 'utf8'));
    const projectId = saved.projectId, sys = saved.state.systems[projectId];
    Object.assign(sys.repo, verified.version.basis.repo);
    sys.repo.baselineVersions = sys.repo.baselineVersions.filter(v => v.number <= verified.version.number);
    sys.repo.baseline = verified.baseline; sys.gates.repoBaseline = verified.gate;
    delete sys.requirements; delete sys.jobs['requirements.generate'];
    saved.state.session.userId = 'u-aiko';
    await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await navigate('systems.html');
    await evaluate('localStorage.setItem(AIAE.store.key,' + JSON.stringify(JSON.stringify(saved.state)) + ')');
    await navigate('requirements.html', 'sys=' + projectId + '&view=cases');
    await evaluate('AIAE.store.commit("Prepare isolated cases audit",st=>{const s=st.systems[' + JSON.stringify(projectId) + '],c=AIAE.content(s,"requirements");AIAE.registry.jobDefs["requirements.generate"].complete(s,c);s.gates.requirements.status="approved";AIAE.registry.jobDefs["requirements.testdesign"].complete(s,c);})');
    await navigate('requirements.html', 'sys=' + projectId + '&view=cases');
    const captures = { route: 'requirements.html?sys=' + projectId + '&view=cases' };
    captures.desktop = await evaluate('({title:document.title,text:document.body.innerText,overflow:document.documentElement.scrollWidth>innerWidth+1,actor:AIAE.ctx().user.id,assigned:AIAE.ctx().sys.approvers,requirementsVersion:AIAE.ctx().sys.requirements.version,cases:AIAE.requirementsModel.casesState(AIAE.ctx().sys),counts:AIAE.requirementsModel.caseCounts(AIAE.ctx().sys),coverage:AIAE.requirementsModel.caseCoverage(AIAE.ctx().sys),capability:AIAE.lifecycle.canApprove(AIAE.ctx().sys,"testCases",AIAE.ctx().user)})');
    await shot('desktop');
    await evaluate('document.querySelector("[data-action=req-open-cases]")?.click()'); await pause(150);
    captures.detail = await evaluate('({title:document.querySelector("dialog[open]")?.querySelector(".c-overlay__title")?.textContent,text:document.querySelector("dialog[open]")?.innerText,caseCount:document.querySelectorAll("dialog[open] .p-reqcases-case").length})');
    await shot('case-detail');
    await evaluate('document.querySelector("dialog[open] [data-action=close-overlay]")?.click()');
    await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true }); await pause(100);
    captures.mobile = await evaluate('({overflow:document.documentElement.scrollWidth>innerWidth+1,text:document.body.innerText})'); await shot('mobile');
    captures.errors = errors; captures.external = external;
    fs.writeFileSync(path.join(output, 'captures.json'), JSON.stringify(captures, null, 2));
    console.log(JSON.stringify({ route: captures.route, counts: captures.desktop.counts, overflow: [captures.desktop.overflow, captures.mobile.overflow], detailCases: captures.detail.caseCount, errors, external }, null, 2));
  } catch (error) { console.error(error.stack); process.exitCode = 1; }
  finally { clearTimeout(limit); if (ws) ws.close(); browser.kill(); }
})();
