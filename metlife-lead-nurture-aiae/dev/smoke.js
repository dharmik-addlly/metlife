#!/usr/bin/env node
/*
 * Headless smoke tester for the AIAE prototype. Zero dependencies (Node >= 22 + Chrome/Edge).
 * Opens pages over file:// (proves double-click works), collects console errors, uncaught
 * exceptions and failed requests, runs AIAE.selftest() when present, and can save screenshots.
 *
 * Usage:
 *   node dev/smoke.js [--port 9300] [--width 1440] [--height 900] [--shots dev/shots] [--wait 1200]
 *                     [--full-page] [--hover selector] [--fresh] [--eval "js expr"]
 *                     [--walk-tour --walk-log PATH] <page-or-url> [<page-or-url> ...]
 *   Pages are relative to the prototype root, e.g. "index.html" or "context.html?sys=jp-newsletter&view=questions".
 *   --acknowledge-setup opens the requested setup step after accepting preparation
 *   --fresh   clears localStorage before the first page (i.e. first-run state)
 *   --eval    extra expression evaluated on every page; its JSON result is printed
 *   --hover   move the mouse over a matching element before taking a screenshot
 *   --walk-tour follows actual Next/Finish buttons from one initial URL (max 200 steps)
 *   --walk-log writes each completed walk step as JSONL; stdout remains the final JSON array
 * Exit code 1 if any page has errors.
 * Use --port 0 to let Chrome choose a free port (each run gets its own profile).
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
  else if (a === '--full-page') opt.fullPage = true;
  else if (a === '--hover') opt.hover = args[++i];
  else if (a === '--wait') opt.wait = Number(args[++i]);
  else if (a === '--fresh') opt.fresh = true;
  else if (a === '--acknowledge-setup') opt.acknowledgeSetup = true;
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

async function getWsUrl(port, profile) {
  for (let i = 0; i < 60; i++) {
    try {
      if (port === 0) port = Number(fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0]);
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
  ], { stdio: 'ignore' });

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
    ws = new WebSocket(await getWsUrl(opt.port, profile));
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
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
      if (opt.walkTour) {
        // A scheduled Next click may update the previous document before its
        // navigation starts. Wait for the destination's own boot and URL, then
        // require two stable samples before inspecting or advancing that step.
        const deadline = Date.now() + 15000;
        let ready = false, lastReadyDocument = null, lastStatus = null;
        while (Date.now() < deadline) {
          try {
            const result = await send('Runtime.evaluate', { expression: `(() => {
              const A = window.AIAE, loader = window.AIAE_LOAD;
              const active = A?.tour?.activeStep(), expected = A?.tour?.trackSteps?.()[${i}];
              const arrived = new URL(location.href).searchParams.get('tourId') === expected?.id;
              const booted = !!(A?.booted && loader?.loaded.includes('boot.js'));
              return {ready:document.readyState === 'complete' && booted && arrived &&
                !!expected && active?.id === expected.id && !!document.querySelector('.s-tour__narration'),
                url:location.href, document:performance.timeOrigin, booted,
                expected:expected?.id, active:active?.id, failed:loader?.failed};
            })()`, returnByValue: true });
            lastStatus = result.result.value;
            const identity = lastStatus?.ready && lastStatus.url + ':' + lastStatus.document;
            if (identity && identity === lastReadyDocument) { ready = true; break; }
            lastReadyDocument = identity || null;
          } catch (_) { lastReadyDocument = null; /* navigation replaced the execution context */ }
          await sleep(100);
        }
        if (!ready) {
          current.page = lastStatus?.url || current.page;
          current.errors.push('tour: destination did not finish booting at expected step ' + i + ' within 15s: ' + JSON.stringify(lastStatus));
          current.ok = false;
          delete current.reqs;
          report.push(current);
          if (opt.walkLog) fs.appendFileSync(opt.walkLog, JSON.stringify(current) + '\n');
          failed = true;
          break;
        }
        await sleep(120);
      }
      const evalJson = async expr => {
        const r = await send('Runtime.evaluate', { expression: `(async()=>{try{return JSON.stringify(await (${expr}))}catch(e){return JSON.stringify({evalError:String(e)})}})()`, returnByValue: true, awaitPromise: true });
        try { return JSON.parse(r.result.value); } catch (_) { return r.result.value; }
      };
      const entry = current;
      if (opt.acknowledgeSetup && new URL(url).pathname.endsWith('/new-system.html')) {
        const setup = await evalJson(`(async () => {
          for (let attempt = 0; attempt < 80 && !window.AIAE?.booted; attempt++) {
            await new Promise(resolve => setTimeout(resolve, 50));
          }
          const A = window.AIAE;
          if (!A?.booted || A.ctx().pageKey !== 'new-system') throw new Error('Project setup did not load');
          const { params } = A.ctx();
          if (!['start', 'people', 'repository'].includes(params.step)) return;
          document.querySelector('[data-action="wz-acknowledge"]')?.click();
          A.nav.setView('', { step: params.step, sim: params.sim });
          if (A.ctx().view !== params.step) throw new Error('Could not open the requested project setup step');
        })()`);
        if (setup?.evalError) entry.errors.push(setup.evalError);
      }
      if (opt.walkTour) {
        entry.page = await evalJson('location.href');
        entry.walk = await evalJson(`(() => {
          const A = window.AIAE, c = A && A.ctx && A.ctx(), list = A && A.tour.trackSteps ? A.tour.trackSteps() : [];
          const active = A && A.tour.activeStep(), expected = list[${i}];
          const targets = active ? [...document.querySelectorAll(active.highlight)].filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; }) : [];
          const r = targets[0] && targets[0].getBoundingClientRect(), narration = document.querySelector('.s-tour__narration');
          const headers = [...document.querySelectorAll('.s-appbar,.s-sysheader,.s-viewtabs')].map(el => el.getBoundingClientRect()).filter(r => r.width && r.height && r.top >= 0 && r.top < innerHeight / 2);
          const drawer = targets[0] && targets[0].closest('.p-design-support-drawer');
          const top = drawer ? drawer.querySelector('.p-design-support-drawer__head').getBoundingClientRect().bottom : Math.max(0, ...headers.map(r => r.bottom));
          return { index: ${i}, expectedId: expected && expected.id, id: active && active.id, total: list.length, handoff: !!(expected && expected.handoff), chapter: expected && expected.chapter, view: c && c.view, url: location.href, sys: c && c.sys && c.sys.id || null, ws: c && c.ws && c.ws.id || null, readOnly: !!(A && A.preview), highlight: active && active.highlight, visibleTargets: targets.length, inViewport: !!r && r.bottom > top + 20 && r.top < innerHeight - 40, narration: narration && narration.textContent, readable: !!narration && narration.scrollHeight <= narration.clientHeight + 1, exposedMutationActions: [...document.querySelectorAll('main [data-action]')].filter(el => /(?:^|-)(?:approve|save|sign|execute|propose|submit|record)(?:-|$)/.test(el.dataset.action) && !el.disabled && el.getClientRects().length).map(el => el.dataset.action) };
        })()`);
        const walk = entry.walk || {};
        if (!walk.id || walk.id !== walk.expectedId) entry.errors.push('tour: active step does not match expected registry position');
        if (walk.visibleTargets !== 1 || !walk.inViewport) entry.errors.push('tour: highlight must be unique, visible and in the viewport');
        if (!walk.readable) entry.errors.push('tour: narration is clipped or absent');
        if (!walk.readOnly) entry.errors.push('tour: walkthrough left read-only preview');
      }
      entry.title = await evalJson('document.title');
      entry.h1 = await evalJson('(document.querySelector("h1")||{}).textContent||""');
      entry.overflowX = await evalJson('document.documentElement.scrollWidth > window.innerWidth + 1');
      entry.selftest = await evalJson('window.AIAE && typeof AIAE.selftest==="function" ? AIAE.selftest() : null');
      const hover = opt.shots && opt.hover && await evalJson(`(() => {
        const element = document.querySelector(${JSON.stringify(opt.hover)});
        if (!element) return null;
        const rect = element.getBoundingClientRect();
        const left = Math.max(0, rect.left);
        const right = Math.min(innerWidth, rect.right);
        const top = Math.max(0, rect.top);
        const bottom = Math.min(innerHeight, rect.bottom);
        if (left >= right || top >= bottom) return null;
        const x = (left + right) / 2;
        for (const fraction of [0.5, 0.25, 0.75]) {
          const y = top + (bottom - top) * fraction;
          if (element.contains(document.elementFromPoint(x, y))) return { x, y };
        }
        return null;
      })()`);
      if (hover) {
        await send('Input.dispatchMouseEvent', { type: 'mouseMoved', ...hover });
        await sleep(200);
      }
      if (opt.evalExpr) entry.eval = await evalJson(opt.evalExpr);
      if (opt.shots) {
        const capture = { format: 'png' };
        if (opt.fullPage) {
          const { cssContentSize } = await send('Page.getLayoutMetrics');
          capture.captureBeyondViewport = true;
          capture.clip = { x: 0, y: 0, width: opt.width, height: Math.ceil(cssContentSize.height), scale: 1 };
        }
        const shot = await send('Page.captureScreenshot', capture);
        const name = (opt.walkTour ? String(i + 1).padStart(3, '0') + '_' + entry.walk.id + '_' + entry.page : pages[i]).replace(/[^a-z0-9]+/gi, '_').replace(/^_|_$/g, '').slice(0, 90) + `_${opt.width}.png`;
        const out = path.resolve(ROOT, opt.shots, name);
        fs.writeFileSync(out, Buffer.from(shot.data, 'base64'));
        entry.screenshot = path.relative(ROOT, out);
      }
      if (hover) await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 0, y: 0 });
      const st = entry.selftest || {};
      const stProblems = ['errors', 'deadControls', 'badLinks', 'missingTourTarget', 'externalRequests']
        .filter(k => Array.isArray(st[k]) && st[k].length);
      entry.ok = !entry.errors.length && !entry.overflowX && !stProblems.length && !entry.external.length;
      if (opt.walkTour && entry.ok) {
        const last = entry.walk.index === entry.walk.total - 1;
        if (!last) current = { page: '', errors: [], warnings: [], external: [], reqs: {} };
        const clicked = entry.walk.handoff || await evalJson(`(() => { const button = document.querySelector('.s-tour__foot [data-action="${last ? 'tour-close' : 'tour-next'}"]'); if (!button || button.disabled) return false; setTimeout(() => button.click(), 30); return true; })()`);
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
    try { ws && ws.close(); } catch (_) {}
    chrome.kill();
    await sleep(300);
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch (_) {}
  }
  process.stdout.write(JSON.stringify(report, null, 2) + '\n', function () { process.exit(failed ? 1 : 0); });
})();
