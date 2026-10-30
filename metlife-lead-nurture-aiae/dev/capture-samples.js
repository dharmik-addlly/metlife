#!/usr/bin/env node
// Run the local prototype and capture one slide image for each AIAE stage and external reference.
// Requires Node 22+ and Chrome or Edge. No npm install or external network is needed.
'use strict';

const http = require('node:http');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');

const repo = path.resolve(__dirname, '../..');
const out = path.resolve(__dirname, '../prototype_samples');
const prototypeRoot = '/metlife-lead-nurture-aiae/';
// The first nine images cover the AIAE lifecycle through handover. The rest explain MetLife ownership and future scope.
const stageShots = [
  ['context', 'Context', 'T20'],
  ['requirements', 'Requirements', 'T28'],
  ['data', 'Data', 'T32'],
  ['design', 'Design & prototype', 'T40'],
  ['plan', 'Plan', 'T45'],
  ['budget', 'Time & budget', 'T47A'],
  ['build', 'Build', 'T51A'],
  ['test', 'Test', 'T56'],
  ['golive', 'Handover', 'T60'],
  ['enterprise', 'MetLife delivery', 'T84'],
  ['uat', 'MetLife SIT and UAT', 'T58'],
  ['acceptance', 'MetLife acceptance', 'T85'],
  ['monitor', 'Future scope', 'T80']
];
const browserCandidates = [
  process.env.AIAE_BROWSER,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'
];
const browser = browserCandidates.find(candidate => candidate && fs.existsSync(candidate));
if (!browser) throw new Error('Chrome or Edge is required; set AIAE_BROWSER to its executable path');

// These are the incorrect comparison captures from the previous script version.
const obsoleteSamples = [
  '01-blueprint-version-record.png', '02-blueprint-india-scope.png',
  '03-blueprint-india-rules.png', '04-blueprint-india-journeys.png',
  '05-blueprint-definition-lifecycle.png', '06-blueprint-build-handoff.png',
  '07-blueprint-metlife-validation.png', '08-prototype-dashboard.png',
  '09-prototype-workflows.png', '10-prototype-rules.png',
  '11-prototype-handoff.png', '12-prototype-reports.png'
];
const mime = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.woff2': 'font/woff2', '.json': 'application/json' };
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

function serve(req, res) {
  let pathname;
  try { pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname); }
  catch { res.writeHead(400).end(); return; }
  const target = path.resolve(repo, '.' + pathname);
  if (!target.startsWith(repo + path.sep) || !fs.existsSync(target) || !fs.statSync(target).isFile()) {
    res.writeHead(404).end('Not found'); return;
  }
  res.writeHead(200, { 'Content-Type': mime[path.extname(target).toLowerCase()] || 'application/octet-stream', 'Cache-Control': 'no-store' });
  fs.createReadStream(target).pipe(res);
}

async function devtoolsPort(profile) {
  const file = path.join(profile, 'DevToolsActivePort');
  for (let attempt = 0; attempt < 100; attempt++) {
    try {
      if (fs.existsSync(file)) {
        const port = Number(fs.readFileSync(file, 'utf8').split(/\r?\n/)[0]);
        if (port > 0) return port;
      }
    } catch (error) {
      if (error.code !== 'EBUSY' && error.code !== 'ENOENT') throw error;
    }
    await delay(100);
  }
  throw new Error('Browser DevTools did not start');
}

async function main() {
  fs.mkdirSync(out, { recursive: true });
  for (const name of obsoleteSamples) {
    const file = path.join(out, name);
    if (fs.existsSync(file)) fs.unlinkSync(file);
  }
  const server = http.createServer(serve);
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-capture-'));
  let chrome, ws;
  const pending = new Map();
  let nextId = 0;
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression => {
    const reply = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (reply.exceptionDetails) throw new Error(reply.exceptionDetails.text);
    return reply.result.value;
  };
  const navigate = async url => {
    await send('Page.navigate', { url });
    await delay(650);
    await evaluate('document.fonts.ready.then(() => true)');
  };
  const records = [];
  try {
    chrome = spawn(browser, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
      '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--window-size=1600,900', 'about:blank'], { stdio: 'ignore' });
    const port = await devtoolsPort(profile);
    const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const page = pages.find(item => item.type === 'page');
    if (!page) throw new Error('Browser page target was not found');
    ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
    ws.onmessage = event => {
      const message = JSON.parse(event.data);
      const call = pending.get(message.id);
      if (!call) return;
      pending.delete(message.id);
      message.error ? call.reject(new Error(message.error.message)) : call.resolve(message.result);
    };
    await send('Page.enable');
    await send('Runtime.enable');
    await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 900, deviceScaleFactor: 1, mobile: false });
    console.log(`Local preview: ${base}${prototypeRoot}`);
    await navigate(base + prototypeRoot + 'index.html?tour=0&demo=1&preview=1&freeze=1');
    const steps = await evaluate('AIAE.tour.steps().map(({id,chapter,title,page,params,highlight}) => ({id,chapter,title,page,params,highlight}))');
    if (!steps || !steps.length) throw new Error('No prototype Demo tour steps found');
    const stages = await evaluate('AIAE.stages.map(({key,label}) => ({key,label}))');
    if (stages.length !== stageShots.length || stages.some((stage, i) => stage.key !== stageShots[i][0])) {
      throw new Error('Stage screenshot list is out of sync with AIAE.stages');
    }
    console.log(`Capturing ${stageShots.length} AIAE and follow-up screens`);
    for (let order = 0; order < stageShots.length; order++) {
      const [stageKey, stageLabel, stepId] = stageShots[order];
      const index = steps.findIndex(step => step.id === stepId);
      if (index < 0) throw new Error(`Demo tour checkpoint missing for ${stageKey}: ${stepId}`);
      const step = steps[index];
      // Use the tour's own navigation so its route, checkpoint, drawer and preview logic stay authoritative.
      await evaluate(`AIAE.tour.goto(${index})`);
      await delay(950);
      await evaluate('document.fonts.ready.then(() => true)');
      const state = await evaluate(`(() => {
        const active = AIAE.tour.activeStep();
        const target = AIAE.tour.activeTarget();
        return { activeId: active && active.id, target, title: document.title,
          error: /This view didn.t load|The prototype didn.t load/.test(document.body.textContent) };
      })()`);
      if (state.activeId !== step.id || state.error) throw new Error(`Stage ${stageKey} did not render: ${JSON.stringify(state)}`);
      // Start every slide at the top of its stage, without presenter controls obscuring the product UI.
      await evaluate(`(() => {
        const panel = document.getElementById('s-tour'); if (panel) panel.style.display = 'none';
        const spot = document.querySelector('.s-tour-spot'); if (spot) spot.style.display = 'none';
        window.scrollTo({top:0, left:0, behavior:'instant'});
        for (const element of document.querySelectorAll('*')) {
          if (element !== document.documentElement && element !== document.body && element.scrollTop > 0) element.scrollTop = 0;
        }
        return true;
      })()`);
      await delay(100);
      const name = `${String(order + 1).padStart(2, '0')}-${stageKey}.png`;
      const shot = await send('Page.captureScreenshot', { format: 'png' });
      fs.writeFileSync(path.join(out, name), Buffer.from(shot.data, 'base64'));
      records.push({ order: order + 1, stage: stageKey, stageLabel, tourStep: step.id, checkpointTitle: step.title, file: name,
        page: step.page + '.html', params: step.params, highlightedControl: step.highlight,
        targetFound: !!(state.target && state.target.found) });
      console.log(`${String(order + 1).padStart(2, '0')}/${stageShots.length} ${stageLabel}: ${step.title}${state.target && !state.target.found ? ' (highlight missing)' : ''}`);
    }
    fs.writeFileSync(path.join(out, 'manifest.json'), JSON.stringify({ capturedAt: new Date().toISOString(), source: 'Current AIAE India prototype', note: 'Nine AIAE stages through handover, then four MetLife ownership and future-scope references. Clean 1600 × 900 PNGs in PPT order. Routes use read-only preview state.', files: records }, null, 2) + '\n');
    console.log(`Saved ${records.length} screenshots and manifest in ${out}`);
  } finally {
    try { if (ws) await Promise.race([send('Browser.close'), delay(500)]); } catch (_) { /* the browser may already be closing */ }
    if (ws) ws.close();
    if (chrome) chrome.kill();
    server.close();
    await delay(500);
    try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 15, retryDelay: 200 }); }
    catch (error) { console.warn(`Temporary browser profile could not be removed: ${error.message}`); }
  }
}

main().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
