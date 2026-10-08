import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { createServer as createNetServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const documentHtml = readFileSync(join(root, '02_aiae_monitoring_dataflow.html'));
const chromePath = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const screenshotDir = process.env.AIAE_SCREENSHOT_DIR;

if (!existsSync(chromePath)) {
  console.log('SKIP: Chrome not found; set CHROME_PATH to run browser QA.');
  process.exit(0);
}

const listen = server => new Promise((resolve, reject) => {
  server.once('error', reject);
  server.listen(0, '127.0.0.1', () => resolve(server.address().port));
});
const close = server => new Promise(resolve => server.close(resolve));
const reservePort = async () => {
  const server = createNetServer();
  const port = await listen(server);
  await close(server);
  return port;
};
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

const webServer = createServer((request, response) => {
  if (request.url.startsWith('/02_aiae_monitoring_dataflow.html')) {
    response.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
    response.end(documentHtml);
    return;
  }
  response.writeHead(404);
  response.end();
});

const webPort = await listen(webServer);
const debugPort = await reservePort();
const profile = mkdtempSync(join(tmpdir(), 'aiae-monitoring-chrome-'));
const chrome = spawn(chromePath, [
  '--headless=new',
  `--remote-debugging-port=${debugPort}`,
  `--user-data-dir=${profile}`,
  '--no-first-run',
  '--disable-gpu',
  'about:blank'
], { stdio: 'ignore' });

let ws;
try {
  let targets;
  for (let attempt = 0; attempt < 80; attempt += 1) {
    try {
      targets = await (await fetch(`http://127.0.0.1:${debugPort}/json`)).json();
      break;
    } catch {
      await sleep(100);
    }
  }
  const target = targets?.find(item => item.type === 'page');
  assert(target?.webSocketDebuggerUrl, 'Chrome page target not found');

  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let id = 0;
  const pending = new Map();
  const exceptions = [];
  ws.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const request = pending.get(message.id);
      pending.delete(message.id);
      message.error ? request.reject(new Error(message.error.message)) : request.resolve(message.result);
    }
    if (message.method === 'Runtime.exceptionThrown') {
      exceptions.push(message.params.exceptionDetails.exception?.description || message.params.exceptionDetails.text);
    }
  });

  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const callId = ++id;
    pending.set(callId, { resolve, reject });
    ws.send(JSON.stringify({ id: callId, method, params }));
  });
  const evaluate = async expression => {
    const response = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (response.exceptionDetails) throw new Error(response.exceptionDetails.text);
    return response.result.value;
  };
  const capture = async name => {
    if (!screenshotDir) return;
    const result = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    writeFileSync(join(screenshotDir, name), Buffer.from(result.data, 'base64'));
  };
  const load = async (width, height, query = '') => {
    await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width <= 500 });
    await send('Page.navigate', { url: `http://127.0.0.1:${webPort}/02_aiae_monitoring_dataflow.html${query}` });
    await sleep(500);
    return evaluate(`(() => ({
      steps: document.querySelectorAll('[data-step]').length,
      phases: document.querySelectorAll('.phase').length,
      modes: document.querySelectorAll('[data-view-mode]').length,
      overflow: document.documentElement.scrollWidth > innerWidth,
      clippedTitles: [...document.querySelectorAll('.step-button')].filter(button => {
        const title = button.querySelector('.step-title').getBoundingClientRect();
        const box = button.getBoundingClientRect();
        return title.bottom > box.bottom + 1 || title.right > box.right + 1;
      }).length
    }))()`);
  };

  await send('Page.enable');
  await send('Runtime.enable');

  const desktop = await load(1440, 1000);
  await capture('aiae-monitoring-desktop.png');
  assert.equal(desktop.phases, 12);
  assert(desktop.steps >= 85, `Expected at least 85 steps, received ${desktop.steps}`);
  assert.deepEqual({ modes: desktop.modes, overflow: desktop.overflow, clippedTitles: desktop.clippedTitles }, { modes: 2, overflow: false, clippedTitles: 0 });

  const modalFailures = await evaluate(`(async () => {
    const failures = [];
    for (const button of document.querySelectorAll('[data-step]')) {
      try {
        button.click();
        await new Promise(resolve => setTimeout(resolve, 0));
        if (!document.getElementById('step-modal').open) failures.push(button.dataset.node);
        document.getElementById('step-modal').close();
      } catch (error) {
        failures.push(button.dataset.node + ': ' + error.message);
      }
    }
    return failures;
  })()`);
  assert.deepEqual(modalFailures, []);

  const graphGaps = await evaluate(`(() => {
    const incoming = new Set([...document.querySelectorAll('#edge-lines path')].map(path => path.dataset.to));
    return [...document.querySelectorAll('[data-step]')].map(button => button.dataset.node).filter((step, index) => index > 0 && !incoming.has(step));
  })()`);
  assert.deepEqual(graphGaps, []);

  const focus = await evaluate(`(async () => {
    document.querySelector('[data-view-mode="focus"]').click();
    document.querySelector('[data-phase-link="07"]').click();
    await new Promise(resolve => setTimeout(resolve, 50));
    const selected = [...document.querySelectorAll('.phase')].filter(phase => !phase.hidden).map(phase => phase.dataset.phase);
    document.querySelector('[data-view-mode="all"]').click();
    await new Promise(resolve => setTimeout(resolve, 50));
    return { selected, all: [...document.querySelectorAll('.phase')].filter(phase => !phase.hidden).length };
  })()`);
  assert.deepEqual(focus, { selected: ['07'], all: 12 });

  for (const [width, height] of [[1024, 768], [768, 900], [390, 844], [320, 700]]) {
    const result = await load(width, height);
    if (width === 390) await capture('aiae-monitoring-mobile.png');
    assert(result.steps >= 85);
    assert.equal(result.overflow, false);
    assert.equal(result.clippedTitles, 0);
  }

  await load(390, 844, '?step=evaluateguardrails&view=focus');
  await capture('aiae-monitoring-modal-mobile.png');
  const deepLink = await evaluate(`(async () => {
    const before = {
      open: document.getElementById('step-modal').open,
      title: document.getElementById('modal-title').textContent,
      phases: [...document.querySelectorAll('.phase')].filter(phase => !phase.hidden).map(phase => phase.dataset.phase)
    };
    document.getElementById('step-modal').close();
    await new Promise(resolve => setTimeout(resolve, 100));
    return { ...before, stepAfterClose: new URL(location.href).searchParams.get('step') };
  })()`);
  assert.deepEqual(deepLink, { open: true, title: 'Evaluate guardrails', phases: ['07'], stepAfterClose: null });

  await load(1024, 768);
  const incidentBranch = await evaluate(`(() => {
    document.querySelector('[data-node="classify"]').click();
    document.querySelector('[data-go="createincident"]').click();
    return document.getElementById('modal-title').textContent;
  })()`);
  assert.equal(incidentBranch, 'Create incident');

  const improvementBranch = await evaluate(`(() => {
    document.getElementById('step-modal').close();
    document.querySelector('[data-node="proposaldecision"]').click();
    document.querySelector('[data-go="createchange"]').click();
    return document.getElementById('modal-title').textContent;
  })()`);
  assert.equal(improvementBranch, 'Create managed change');

  await load(1024, 768, '?view=focus&phase=07');
  await send('Emulation.setEmulatedMedia', { media: 'print' });
  const hiddenInPrint = await evaluate(`[...document.querySelectorAll('.phase')].filter(phase => getComputedStyle(phase).display === 'none').length`);
  assert.equal(hiddenInPrint, 0);
  await send('Emulation.setEmulatedMedia', { media: 'screen' });

  assert.deepEqual(exceptions, []);
  console.log(`Browser QA passed: ${desktop.steps} monitoring steps, 12 phases, responsive graph, deep links, branches, print, and 0 runtime exceptions.`);
} finally {
  ws?.close();
  const chromeStopped = new Promise(resolve => chrome.once('exit', resolve));
  chrome.kill('SIGTERM');
  await Promise.race([chromeStopped, sleep(2000)]);
  await close(webServer);
  rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
}
