// Browser-level verification of every page, plus PDF and representative previews.
import { spawn } from 'node:child_process';
import { mkdtemp, mkdir, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const input = resolve(process.argv[2] || 'docs/aiae/blueprint/V0.0/AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0.0.html');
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

  for(let i=0;i<160;i++){if(await evaluate('window.blueprintReady===true'))break;await new Promise(r=>setTimeout(r,100));}
  const audit=await evaluate(`(()=>{
    const pages=[...document.querySelectorAll('.page.v00')];const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
    return {ready:window.blueprintReady,pages:pages.length,duplicateIds:ids.filter((x,i)=>ids.indexOf(x)!==i),brokenLinks:[...document.querySelectorAll('a[href^="#"]')].map(e=>e.getAttribute('href')).filter(h=>!document.getElementById(h.slice(1))),images:[...document.images].map(e=>({loaded:e.complete&&e.naturalWidth>0})),evaluators:[...document.querySelectorAll('.eval-id')].map(e=>e.textContent),layout:pages.map((e,i)=>{const c=e.querySelector('.content').getBoundingClientRect(),f=e.querySelector('.pf').getBoundingClientRect();return {page:i+1,id:e.id,height:c.height,clearance:f.top-c.bottom,overflow:Math.max(0,c.bottom-f.top+10),horizontal:e.scrollWidth-e.clientWidth,words:e.querySelector('.content').innerText.split(/\\s+/).length}})};
  })()`);
  await writeFile(join(output,'audit.json'),JSON.stringify(audit,null,2));
  const pdf=await call('Page.printToPDF',{printBackground:true,displayHeaderFooter:false,preferCSSPageSize:true});
  await writeFile(join(output,'blueprint.pdf'),Buffer.from(pdf.data,'base64'));
  const snapshot=await evaluate('document.documentElement.outerHTML');await writeFile(join(output,'rendered.html'),'<!doctype html>'+snapshot);
  console.log(JSON.stringify({pages:audit.pages,ready:audit.ready,evaluators:audit.evaluators.length,overflows:audit.layout.filter(x=>x.overflow>0||x.horizontal>1),sparse:audit.layout.filter(x=>x.clearance>310),brokenLinks:audit.brokenLinks,duplicateIds:audit.duplicateIds,images:audit.images,output}));
  if(!audit.ready||audit.layout.some(x=>x.overflow>0||x.horizontal>1)||audit.brokenLinks.length||audit.duplicateIds.length)process.exitCode=1;
} finally {if(socket)socket.close();browser.kill();}
