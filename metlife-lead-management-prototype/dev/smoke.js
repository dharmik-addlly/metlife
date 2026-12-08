#!/usr/bin/env node
/*
 * Headless smoke tester for the AIAE prototype. Zero dependencies (Node >= 22 + Chrome/Edge).
 * Opens pages over file:// (proves double-click works), collects console errors, uncaught
 * exceptions and failed requests, runs AIAE.selftest() when present, and can save screenshots.
 *
 * Usage:
 *   node dev/smoke.js [--port 9300] [--width 1440] [--height 900] [--shots dev/shots] [--wait 1200]
 *                     [--fresh] [--eval "js expr"] [--walk-tour --walk-log PATH] <page-or-url> [<page-or-url> ...]
 *   Pages are relative to the prototype root, e.g. "index.html" or "context.html?sys=jp-newsletter&view=questions".
 *   --fresh   clears localStorage before the first page (i.e. first-run state)
 *   --eval    extra expression evaluated on every page; its JSON result is printed
 *   --walk-tour follows the walkthrough?s action buttons from one initial URL (max 200 steps)
 *   --walk-log writes each completed walk step as JSONL; stdout remains the final JSON array
 * Exit code 1 if any page has errors.
 * Use a distinct --port per parallel run (each run gets its own Chrome profile).
 */
'use strict';
const { spawn } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const args = process.argv.slice(2);
const opt = { port: 9300, width: 1440, height: 900, shots: '', wait: 1200, fresh: false, evalExpr: '', walkTour: false, walkLog: '' };
const pages = [];
for (let i = 0; i < args.length; i++) {
  const a = args[i];
  if (a === '--port') opt.port = Number(args[++i]);
  else if (a === '--width') opt.width = Number(args[++i]);
  else if (a === '--height') opt.height = Number(args[++i]);
  else if (a === '--shots') opt.shots = args[++i];
  else if (a === '--wait') opt.wait = Number(args[++i]);
  else if (a === '--fresh') opt.fresh = true;
  else if (a === '--eval') opt.evalExpr = args[++i];
  else if (a === '--walk-tour') opt.walkTour = true;
  else if (a === '--walk-log') opt.walkLog = args[++i];
  else pages.push(a);
}
if (!pages.length) pages.push('index.html');
if (opt.walkTour && pages.length !== 1) { console.error('--walk-tour accepts exactly one initial URL'); process.exit(2); }

const CANDIDATES = [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium',
];
const browserPath = CANDIDATES.find(p => fs.existsSync(p));
if (!browserPath) { console.error('No Chrome/Edge found'); process.exit(2); }

function toUrl(p) {
  if (/^(file|https?):/.test(p)) return p;
  const [file, query] = p.split(/(?=[?#])/);
  const abs = path.join(ROOT, file).replace(/\\/g, '/');
  return 'file:///' + encodeURI(abs).replace(/^\/+/, '') + (query || '');
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function getWsUrl(port) {
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await res.json();
      const pageT = list.find(t => t.type === 'page');
      if (pageT) return pageT.webSocketDebuggerUrl;
    } catch (_) { /* not up yet */ }
    await sleep(250);
  }
  throw new Error('Chrome DevTools endpoint did not come up');
}

(async () => {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-smoke-'));
  const chrome = spawn(browserPath, [
    '--headless=new', `--remote-debugging-port=${opt.port}`, `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--allow-file-access-from-files', `--window-size=${opt.width},${opt.height}`, 'about:blank',
  ], { stdio: 'ignore', windowsHide: true });

  let ws, id = 0;
  const pending = new Map();
  let current = null;
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const msgId = ++id;
    pending.set(msgId, { resolve, reject });
    ws.send(JSON.stringify({ id: msgId, method, params }));
  });

  const report = [];
  let failed = false;
  try {
    ws = new WebSocket(await getWsUrl(opt.port));
    await new Promise((res, rej) => {
      const timeout = setTimeout(() => rej(new Error('Browser connection timed out')), 15000);
      ws.onopen = () => { clearTimeout(timeout); res(); };
      ws.onerror = error => { clearTimeout(timeout); rej(error); };
    });
    ws.onclose = () => {
      for (const request of pending.values()) request.reject(new Error('Browser connection closed'));
      pending.clear();
    };
    ws.onmessage = ev => {
      const msg = JSON.parse(ev.data);
      if (msg.id && pending.has(msg.id)) {
        const p = pending.get(msg.id); pending.delete(msg.id);
        msg.error ? p.reject(new Error(msg.error.message)) : p.resolve(msg.result);
        return;
      }
      if (!current) return;
      if (msg.method === 'Runtime.consoleAPICalled' && ['error', 'assert'].includes(msg.params.type)) {
        current.errors.push('console.' + msg.params.type + ': ' + msg.params.args.map(a => a.value ?? a.description ?? '').join(' '));
      } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'warning') {
        current.warnings.push(msg.params.args.map(a => a.value ?? a.description ?? '').join(' '));
      } else if (msg.method === 'Runtime.exceptionThrown') {
        const d = msg.params.exceptionDetails;
        current.errors.push('exception: ' + (d.exception?.description || d.text) + (d.url ? ` @ ${path.basename(d.url)}:${d.lineNumber + 1}` : ''));
      } else if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
        current.errors.push('log: ' + msg.params.entry.text + (msg.params.entry.url ? ' ' + msg.params.entry.url : ''));
      } else if (msg.method === 'Network.loadingFailed' && !msg.params.canceled) {
        current.errors.push('network: ' + msg.params.errorText + ' ' + (current.reqs[msg.params.requestId] || ''));
      } else if (msg.method === 'Network.requestWillBeSent') {
        const u = msg.params.request.url;
        current.reqs[msg.params.requestId] = u;
        if (!/^(file:|data:|blob:|about:)/.test(u) && new URL(u).origin !== new URL(toUrl(current.page || pages[0])).origin) current.external.push(u);
      }
    };
    await send('Runtime.enable'); await send('Log.enable'); await send('Network.enable'); await send('Page.enable');
    await send('Emulation.setDeviceMetricsOverride', { width: opt.width, height: opt.height, deviceScaleFactor: 1, mobile: false });
    if (opt.shots) fs.mkdirSync(path.resolve(ROOT, opt.shots), { recursive: true });

    if (opt.walkTour && opt.walkLog) { fs.mkdirSync(path.dirname(path.resolve(opt.walkLog)), { recursive: true }); fs.writeFileSync(opt.walkLog, ''); }
    let walkFinished = false;
    for (let i = 0; i < (opt.walkTour ? 200 : pages.length); i++) {
      const page = opt.walkTour ? pages[0] : pages[i];
      const url = toUrl(page);
      if (!opt.walkTour || i === 0) current = { page, errors: [], warnings: [], external: [], reqs: {} };
      if (i === 0 && opt.fresh && !opt.walkTour) {
        await send('Page.navigate', { url: toUrl('index.html') });
        await sleep(400);
        await send('Runtime.evaluate', { expression: 'try{localStorage.clear();sessionStorage.clear();window.name=""}catch(e){}' });
        current.errors = []; current.external = [];
      }
      if (!opt.walkTour || i === 0) await send('Page.navigate', { url });
      await sleep(opt.wait);
      // Dataset scripts and IndexedDB restoration finish asynchronously. Wait for the product,
      // rather than accepting an empty loading shell as a successful page.
      let productReady = false;
      for (let ready = 0; ready < 100; ready++) {
        const result = await send('Runtime.evaluate', { expression: '!!(window.AIAE?.ctx().sys && document.querySelector(".jp-product"))', returnByValue: true });
        if (result.result.value) { productReady = true; break; }
        await sleep(100);
      }
      if (!productReady) current.errors.push('Japan product did not finish loading');
      if (opt.walkTour) { for (let ready = 0; ready < 60; ready++) { try { const result = await send('Runtime.evaluate', { expression: '!!(document.readyState==="complete"&&!document.querySelector(".jp-loading")&&window.AIAE?.tour?.activeStep()?.id===AIAE.tour.trackSteps()[' + i + ']?.id&&document.querySelector(".s-tour__narration")&&(!document.querySelector("main[data-s1-step]")||(!document.querySelector("dialog[open]")&&document.querySelector(".s-tour-spot")?.hidden===false)))', returnByValue: true }); if (result.result.value) break; } catch (_) { } await sleep(80); } await sleep(120); }
      const evalJson = async expr => {
        const r = await send('Runtime.evaluate', { expression: `(async()=>{try{return JSON.stringify(await (${expr}))}catch(e){return JSON.stringify({evalError:String(e)})}})()`, returnByValue: true, awaitPromise: true });
        try { return JSON.parse(r.result.value); } catch (_) { return r.result.value; }
      };
      const entry = current;
      if (opt.walkTour) {
        entry.page = await evalJson('location.href');
        entry.walk = await evalJson(`(() => {
          const A = window.AIAE, c = A && A.ctx && A.ctx(), list = A && A.tour.trackSteps ? A.tour.trackSteps() : [];
          const active = A && A.tour.activeStep(), expected = list[${i}];
          const targets = active ? [...document.querySelectorAll(active.highlight)].filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; }) : [];
          const targetInContent = !!targets[0]?.closest('.jp-auth-form, main.jp-content');
          const spot = document.querySelector('.s-tour-spot');
          const sidebar = document.querySelector('.jp-sidebar')?.getBoundingClientRect();
          const [x, y, width, height] = ['--x', '--y', '--w', '--h'].map(prop => parseFloat(spot?.style.getPropertyValue(prop)));
          const sidebarOverlap = sidebar && x < sidebar.right && x + width > sidebar.left && y < sidebar.bottom && y + height > sidebar.top;
          const navigationStage = expected?.practice?.kind === 'navigate' && !!targets[0]?.closest('.jp-sidebar');
          const scopedSpotlight = !!spot && !spot.hidden && (navigationStage || targetInContent && !sidebarOverlap);
          const r = targets[0] && targets[0].getBoundingClientRect(), narration = document.querySelector('.s-tour__narration');
          const headers = [...document.querySelectorAll('.s-appbar,.s-sysheader,.s-viewtabs,.s-subhead')].map(el => el.getBoundingClientRect()).filter(r => r.width && r.height && r.top >= 0 && r.top < innerHeight / 2);
          const drawer = targets[0] && targets[0].closest('.p-design-support-drawer');
          const top = drawer ? drawer.querySelector('.p-design-support-drawer__head').getBoundingClientRect().bottom : Math.max(0, ...headers.map(r => r.bottom));
          return { index: ${i}, expectedId: expected && expected.id, id: active && active.id, total: list.length, handoff: !!(expected && expected.handoff), chapter: expected && expected.chapter, view: c && c.view, url: location.href, sys: c && c.sys && c.sys.id || null, ws: c && c.ws && c.ws.id || null, readOnly: !!(A && A.preview), highlight: active && active.highlight, visibleTargets: targets.length, scopedSpotlight, inViewport: !!r && r.bottom > top + 20 && r.top < innerHeight - 40, narration: narration && narration.textContent, readable: !!narration && narration.scrollHeight <= narration.clientHeight + 1, exposedMutationActions: [...document.querySelectorAll('main [data-action]')].filter(el => /(?:^|-)(?:approve|save|sign|execute|propose|submit|record)(?:-|$)/.test(el.dataset.action) && !el.disabled && el.getClientRects().length).map(el => el.dataset.action) };
        })()`);
        const walk = entry.walk || {};
        if (!walk.id || walk.id !== walk.expectedId) entry.errors.push('tour: active step does not match expected registry position');
        if (walk.visibleTargets !== 1 || !walk.inViewport) entry.errors.push('tour: highlight must be unique, visible and in the viewport');
        if (!walk.scopedSpotlight) entry.errors.push('tour: spotlight must target the current workspace control or guided sidebar item');
        if (!walk.readable) entry.errors.push('tour: narration is clipped or absent');
        if (!walk.readOnly) entry.errors.push('tour: walkthrough left read-only preview');
      }
      entry.title = await evalJson('document.title');
      entry.h1 = await evalJson('(document.querySelector("h1")||{}).textContent||""');
      entry.overflowX = await evalJson('document.documentElement.scrollWidth > window.innerWidth + 1');
      entry.selftest = await evalJson('window.AIAE && typeof AIAE.selftest==="function" ? AIAE.selftest() : null');
      if (opt.evalExpr) entry.eval = await evalJson(opt.evalExpr);
      if (opt.shots) {
        const shot = await send('Page.captureScreenshot', { format: 'png' });
        const name = (opt.walkTour ? String(i + 1).padStart(3, '0') + '_' + entry.walk.id + '_' + entry.page : pages[i]).replace(/[^a-z0-9]+/gi, '_').replace(/^_|_$/g, '').slice(0, 90) + `_${opt.width}.png`;
        const out = path.resolve(ROOT, opt.shots, name);
        fs.writeFileSync(out, Buffer.from(shot.data, 'base64'));
        entry.screenshot = path.relative(ROOT, out);
      }
      const st = entry.selftest || {};
      const stProblems = ['errors', 'deadControls', 'badLinks', 'missingTourTarget', 'externalRequests']
        .filter(k => Array.isArray(st[k]) && st[k].length);
      entry.ok = !entry.errors.length && !entry.overflowX && !stProblems.length && !entry.external.length;
      if (opt.walkTour && entry.ok) {
        const last = entry.walk.index === entry.walk.total - 1;
        if (!last) current = { page: '', errors: [], warnings: [], external: [], reqs: {} };
        const clicked = entry.walk.handoff || await evalJson(`(() => { let button;
          const alternate=document.querySelector('#s-tour-panel [data-s1-alternate]');
          if (alternate) alternate.checked=!!AIAE.tour.trackSteps()[${i}+1]?.branch;
          const selector='.s-tour__foot [data-action="${last ? 'tour-close' : 'tour-next'}"]';
          button = document.querySelector(selector); if (!button || button.disabled || !button.getClientRects().length) return false; setTimeout(() => document.querySelector(selector)?.click(), 30); return button.textContent.trim(); })()`);
        entry.walk.clickedLabel = clicked;
        entry.walk.clickedAction = entry.walk.handoff ? 'auto-next' : last ? 'tour-close' : 'tour-next';
        if (entry.walk.handoff) {
          let advanced = false;
          for (let poll = 0; poll < 150; poll++) {
            await sleep(100);
            try {
              const id = await evalJson('window.AIAE?.tour?.activeStep()?.id');
              if (id && id !== entry.walk.id) { advanced = true; break; }
            } catch (_) { /* the handoff is navigating */ }
          }
          if (!advanced) { entry.errors.push('tour: handoff did not automatically continue'); entry.ok = false; }
        }
        if (!clicked) { entry.errors.push('tour: expected navigation control is missing or disabled'); entry.ok = false; }
        if (last && clicked) {
          await sleep(100);
          entry.walk.finished = await evalJson('!document.querySelector(".s-tour__panel")');
          if (!entry.walk.finished) { entry.errors.push('tour: Finish did not close the panel'); entry.ok = false; }
          walkFinished = !!entry.walk.finished;
        }
      }
      entry.ok = entry.ok && !entry.errors.length && !entry.external.length;
      if (!entry.ok) failed = true;
      delete entry.reqs;
      report.push(entry);
      if (opt.walkTour && opt.walkLog) fs.appendFileSync(opt.walkLog, JSON.stringify(entry) + '\n');
      if (opt.walkTour && (!entry.ok || walkFinished)) break;
    }
    if (opt.walkTour && !failed && !walkFinished) { failed = true; report.push({ fatal: 'Tour did not finish within 200 steps' }); }
  } catch (e) {
    failed = true;
    report.push({ fatal: String(e && e.stack || e) });
  } finally {
    try { ws && ws.close(); } catch (_) { }
    chrome.kill();
    await sleep(300);
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch (_) { }
  }
  process.stdout.write(JSON.stringify(report, null, 2) + '\n', function () { process.exit(failed ? 1 : 0); });
})();
