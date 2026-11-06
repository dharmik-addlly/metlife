// Browser-level verification of every page, plus PDF and representative previews.
import { spawn } from 'node:child_process';
import { mkdtemp, mkdir, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const input = resolve(process.argv[2] || 'docs/aiae/blueprint/V0.1/AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0.1.html');
const output = process.argv[3] || await mkdtemp(join(tmpdir(), 'aiae-layout-check-'));
await mkdir(output, { recursive: true });
const profile = await mkdtemp(join(tmpdir(), 'aiae-layout-browser-'));
const browser = spawn(process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', [
  '--headless', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--hide-scrollbars', '--remote-debugging-port=0', '--user-data-dir=' + profile,
], { stdio: ['ignore', 'ignore', 'pipe'] });
let socket;
try {
  const endpoint = await new Promise((resolveEndpoint, reject) => {
    let stderr = '';
    const timer = setTimeout(() => reject(new Error('Browser launch timed out')), 20000);
    browser.stderr.on('data', data => {
      stderr += data;
      const match = stderr.match(/DevTools listening on (ws:\/\/\S+)/);
      if (match) { clearTimeout(timer); resolveEndpoint(match[1]); }
    });
    browser.once('error', reject);
    browser.once('exit', code => { clearTimeout(timer); reject(new Error('Browser exited: ' + code)); });
  });
  socket = new WebSocket(endpoint);
  await new Promise((done, reject) => { socket.onopen = done; socket.onerror = reject; });
  let next = 0;
  const pending = new Map();
  socket.onmessage = message => {
    const response = JSON.parse(message.data);
    const waiter = pending.get(response.id);
    if (!waiter) return;
    pending.delete(response.id);
    response.error ? waiter.reject(new Error(JSON.stringify(response.error))) : waiter.resolve(response.result);
  };
  const send = (method, params = {}, sessionId) => new Promise((resolveCall, reject) => {
    const id = ++next;
    pending.set(id, { resolve: resolveCall, reject });
    socket.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
  });
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const call = (method, params) => send(method, params, sessionId);
  const evaluate = async expression => {
    const result = await call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride', { width: 1024, height: 1280, deviceScaleFactor: 1, mobile: false });
  await call('Page.navigate', { url: pathToFileURL(input).href });
  for (let i = 0; i < 120; i++) {
    if (await evaluate('document.readyState === "complete" && typeof fitReportPages === "function"')) break;
    await new Promise(done => setTimeout(done, 250));
  }
  const audit = await evaluate(String.raw`(async () => {
    document.querySelectorAll('.sheet').forEach(el => el.style.contentVisibility='visible');
    await document.fonts.ready;
    await Promise.all([...document.images].map(img=>img.complete?Promise.resolve():new Promise(done=>{img.onload=done;img.onerror=done;})));
    fitReportPages();
    return {
      pages: document.querySelectorAll('.sheet').length,
      evaluatorIds: new Set(document.body.innerText.match(/\b(?:D[1-6]|\d{2})-[REJ]\d{2}\b/g)||[]).size,
      layout: window.blueprintLayout,
      images: [...document.images].map(img=>({loaded:img.complete&&img.naturalWidth>0,width:img.naturalWidth})),
      removedPanels: document.querySelectorAll('.revision[data-page="2"],.revision[data-page="4"]').length,
      crowded: [...document.querySelectorAll('.report-flow .table-region,.report-flow .content-card,.report-flow .visual-panel,.report-flow .journey-card,.report-flow .rail-step,.report-flow .comparison-card')].map(el=>({page:el.closest('.sheet').id,kind:el.className,overflow:el.classList.contains('rail-step')?Math.max(0,...[...el.children].map(child=>child.getBoundingClientRect().bottom-el.getBoundingClientRect().bottom+parseFloat(getComputedStyle(el).paddingBottom))):el.scrollHeight-el.clientHeight})).filter(row=>row.overflow>3),
      brokenLinks: [...document.querySelectorAll('a[href^="#"]')].map(link=>link.getAttribute('href')).filter(href=>!document.getElementById(href.slice(1))),
      horizontal: [...document.querySelectorAll('.report-main')].map(main=>({page:main.closest('.sheet').id,overflow:main.scrollWidth-main.clientWidth})).filter(row=>row.overflow>2)
    };
  })()`);
  await writeFile(join(output, 'audit.json'), JSON.stringify(audit, null, 2));
  console.log(JSON.stringify({ output, pages: audit.pages, evaluatorIds: audit.evaluatorIds, overflow: audit.layout.filter(row => row.overflow > 1), horizontal: audit.horizontal, crowded: audit.crowded, brokenLinks: audit.brokenLinks, brokenImages: audit.images.filter(img => !img.loaded).length }));
  for (const n of [1, 2, 3, 5, 6, 7, 10, 11, 13, 19, 21, 23, 28, 30, 32, 33, 35, 41, 42, 44, 45, 51, 55, 61, 70, 71, 74, 79, 81, 82, 83, 87, 88, 98, 118, 120, 121, 131, 148, 154, 156, 192]) {
    const box = await evaluate(`(() => {const r=document.getElementById('page-${n}').getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1};})()`);
    const screenshot = await call('Page.captureScreenshot', { format: 'png', clip: box, captureBeyondViewport: true });
    await writeFile(join(output, 'page-' + String(n).padStart(3, '0') + '.png'), Buffer.from(screenshot.data, 'base64'));
  }
  const pdf = await call('Page.printToPDF', { printBackground: true, displayHeaderFooter: false, preferCSSPageSize: true });
  await writeFile(join(output, 'blueprint.pdf'), Buffer.from(pdf.data, 'base64'));
  if (audit.pages !== 192 || audit.evaluatorIds !== 317 || audit.removedPanels || audit.layout.some(row=>row.overflow>1) || audit.horizontal.length || audit.crowded.length || audit.brokenLinks.length || audit.images.some(img=>!img.loaded)) process.exitCode = 1;
} finally {
  if (socket) socket.close();
  browser.kill();
}
