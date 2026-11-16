// Independent Page 01 acceptance check. Run with Node 22+ and installed Edge.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { spawn } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '../../../../..');
const app = path.join(root, 'metlife-lead-nurture-aiae');
const fitOnly = process.argv.includes('--fit');
const scrollbarOnly = fitOnly || process.argv.includes('--scrollbar');
const output = path.join(__dirname, fitOnly ? 'viewport-fit-correction' : scrollbarOnly ? 'scrollbar-correction' : 'verified');
fs.mkdirSync(output, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-entry-verification-'));
const browser = spawn('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', [
  '--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile,
  '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--allow-file-access-from-files', '--no-sandbox', '--disable-gpu', 'about:blank'
], { stdio: 'ignore', windowsHide: true });
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const checks = [], errors = [], external = [], pending = new Map();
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
async function check(name, run) { await run(); checks.push(name); console.log('PASS ' + name); }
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
    if (scrollbarOnly) {
      await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
      for (const [width,height] of [[1440,900],[1366,768],[1280,650],[390,560]]) {
        await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
        await navigate('index.html'); await state();
        await check(`${fitOnly ? 'actual desktop fit/mobile reachability' : 'entry scrollbar hidden, no clipping and keyboard access'} at ${width}x${height}`, async()=>{
          assert.equal(await evaluate('getComputedStyle(document.documentElement).scrollbarWidth'), fitOnly ? 'thin' : 'none');
          if(!fitOnly || width>860)assert.equal(await evaluate('innerWidth-document.documentElement.clientWidth'),0);
          assert.equal(await evaluate('document.documentElement.scrollWidth > innerWidth+1'),false);
          assert.ok(!['hidden','clip'].includes(await evaluate('getComputedStyle(document.documentElement).overflowY')));
          if(fitOnly){
            const text=await evaluate('document.body.innerText');
            assert.ok(text.includes('Project: Japan lead-management POC'));
            assert.doesNotMatch(text,/\bexample\b/i);
            assert.match(text,/does not authenticate users or verify permissions/);
            const tour=await evaluate('JSON.stringify(AIAE.registry.tourSteps.filter(s=>s.id==="T01"||s.id==="T02"))');
            assert.doesNotMatch(tour,/\bexamples?\b/i);
          }
          const tall=await evaluate('document.documentElement.scrollHeight > innerHeight+1');
          await evaluate('document.activeElement.blur();window.scrollTo(0,0)');
          if(fitOnly && width>860){
            assert.equal(tall,false,'desktop content must fit, not merely hide overflow');
            const bounds=await evaluate('Array.from(document.querySelectorAll(".p-index-brand__top,.p-index-brand__title,.p-index-brand__lede,.p-index-step,.p-index-brand__foot,.p-index-card,.p-index-foot")).map(e=>({class:e.className,top:e.getBoundingClientRect().top,bottom:e.getBoundingClientRect().bottom}))');
            assert.ok(bounds.every(b=>b.top>=-1&&b.bottom<=height+1),JSON.stringify(bounds));
            await send('Input.dispatchKeyEvent',{type:'keyDown',key:'PageDown',code:'PageDown',windowsVirtualKeyCode:34});
            await send('Input.dispatchKeyEvent',{type:'keyUp',key:'PageDown',code:'PageDown',windowsVirtualKeyCode:34});
            await send('Input.dispatchMouseEvent',{type:'mouseWheel',x:width/2,y:height/2,deltaX:0,deltaY:500});
            await pause(300);assert.equal(await evaluate('scrollY'),0);
            console.log(JSON.stringify({viewport:[width,height],document:await evaluate('({clientHeight:document.documentElement.clientHeight,scrollHeight:document.documentElement.scrollHeight,clientWidth:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth})')}));
          }
          if(tall){
            await send('Input.dispatchKeyEvent',{type:'keyDown',key:'PageDown',code:'PageDown',windowsVirtualKeyCode:34});
            await send('Input.dispatchKeyEvent',{type:'keyUp',key:'PageDown',code:'PageDown',windowsVirtualKeyCode:34});
            await pause(300);assert.ok(await evaluate('scrollY>0'));
            await evaluate('window.scrollTo(0,document.documentElement.scrollHeight)');await pause(100);
          }
          assert.ok(await evaluate('document.querySelector(".p-index-foot").getBoundingClientRect().bottom <= innerHeight+1'));
          await evaluate('document.querySelector(".p-index-sso").focus()');
          assert.ok(await evaluate('(()=>{const r=document.activeElement.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight})()'));
          await shot(`entry-${width}x${height}`);
        });
      }
      await check('entry account and guidance dialogs retain keyboard access',async()=>{
        await click('[data-account="other"]');
        assert.match(await evaluate('document.querySelector("#overlays").innerText'),/Aiko Tanaka/);
        await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
        await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
        assert.equal(await evaluate('!!document.activeElement.closest("#overlays")'),true);
        await shot('account-dialog-mobile');
        await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await pause(200);
        await click('[data-action="p-index-request"]');assert.match(await evaluate('document.querySelector("#overlays").innerText'),/MetLife/);
        await shot('guidance-dialog-mobile');await evaluate('AIAE.ctx().ui.modal.close()');
      });
      await check('other-page document scrollbar styling is unchanged',async()=>{
        await navigate('systems.html');await state();
        assert.equal(await evaluate('getComputedStyle(document.documentElement).scrollbarWidth'),'thin');
      });
      assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
      return;
    }
    await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await navigate('index.html?reset=1');
    await check('market-neutral platform copy and separately identified Japan project', async () => {
      const text = await evaluate('document.body.innerText');
      assert.ok(text.includes('Generate and review lead-management applications across markets with AI assistance and human approval.'));
      assert.ok(text.includes('Explore the platform with sample data, from business requirements to development checks and handover.'));
      assert.ok(text.includes('Project: Japan lead-management POC'));
      assert.doesNotMatch(text,/\bexample\b/i);
      assert.ok(text.includes('Describe your requirements'));
      assert.ok(!/approve and monitor|Create, change and monitor|Workspace access valid|role checked|Production sign-in will/.test(text));
      assert.equal(await evaluate('document.title'), 'Sign in · AIAE Lead Management');
      assert.equal(await evaluate('document.documentElement.scrollWidth > innerWidth+1'), false);
      await shot('entry-desktop');
    });
    await check('sample account picker, keyboard containment, Escape and focus return', async () => {
      await click('[data-account="other"]');
      const text = await evaluate('document.querySelector("#overlays").innerText');
      assert.match(text, /Aiko Tanaka/); assert.match(text, /Administrator/);
      await shot('account-picker');
      await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
      await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
      assert.equal(await evaluate('!!document.activeElement.closest("#overlays")'), true);
      await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
      await pause(200);
      assert.equal(await evaluate('document.querySelector("#overlays").innerText.trim()'), '');
      assert.equal(await evaluate('document.activeElement.dataset.account'), 'other');
    });
    await check('access guidance describes MetLife ownership', async () => {
      await click('[data-action="p-index-request"]');
      const text = await evaluate('document.querySelector("#overlays").innerText');
      assert.match(text, /MetLife/); assert.match(text, /identity|Entra/i);
      await shot('access-guidance');
      await evaluate('AIAE.ctx().ui.modal.close()'); await pause(150);
    });
    await check('double-click sample entry reaches Japan as Aiko and survives reload', async () => {
      await evaluate('document.querySelector(".p-index-sso").click(); document.querySelector(".p-index-sso")?.click()');
      await pause(1600);
      const entered = await state();
      assert.equal(entered.page, 'systems'); assert.equal(entered.session.workspaceId, 'ws-jp-digital-sales'); assert.equal(entered.session.userId, 'u-aiko');
      await send('Page.reload'); await pause(700);
      assert.equal((await state()).session.workspaceId, 'ws-jp-digital-sales');
    });
    await check('original India session and stored system data survive entry', async () => {
      const fixture = JSON.parse(fs.readFileSync(path.join(__dirname, 'baseline-session.json'), 'utf8').replace(/^\uFEFF/, ''))[0].eval;
      assert.equal(fixture.verificationMarker, 'preserve-original-page01-session');
      await evaluate(`localStorage.setItem(AIAE.store.key,${JSON.stringify(JSON.stringify(fixture))})`);
      await navigate('index.html');
      assert.equal((await state()).marker, fixture.verificationMarker);
      assert.deepEqual(await evaluate('AIAE.store.get().systems'), fixture.systems);
      await click('.p-index-sso'); await pause(1500);
      assert.equal((await state()).session.workspaceId, 'ws-jp-digital-sales');
      assert.equal((await state()).marker, fixture.verificationMarker);
      assert.deepEqual(await evaluate('AIAE.store.get().systems'), fixture.systems);
    });
    await check('explicit India and Japan application deep links retain their context', async () => {
      for (const [sys, workspace] of [['in-lead-nurturing','ws-in-digital-marketing'],['jp-newsletter','ws-jp-digital-sales']]) {
        await navigate('system.html?sys=' + sys + '&at=setup.created&u=1');
        const value = await state();
        assert.equal(value.session.workspaceId, workspace, sys);
        assert.equal(value.page, 'system', sys);
        assert.equal(await evaluate('AIAE.ctx().sys.id'), sys);
      }
    });
    await check('read-only administrator sample keeps its existing route in Japan context', async () => {
      await navigate('index.html'); await click('[data-account="other"]');
      await click('[data-user="p-admin"]'); await pause(1500);
      const value = await state(); assert.equal(value.page, 'admin'); assert.equal(value.session.userId, 'p-admin'); assert.equal(value.session.workspaceId, 'ws-jp-digital-sales');
    });
    await check('missing-access simulation holds both entry actions while guidance works', async () => {
      await navigate('index.html?sim=not-provisioned');
      const before = (await state()).session;
      await shot('not-provisioned');
      await evaluate('document.querySelector(".p-index-sso")?.click(); AIAE.registry.pages.index.actions["p-index-sso"](AIAE.ctx(),null)'); await pause(1400);
      assert.equal((await state()).page, 'index');
      assert.deepEqual((await state()).session, before);
      await evaluate('document.querySelector("[data-account=other]")?.click(); AIAE.registry.pages.index.actions["p-index-account"](AIAE.ctx(),{getAttribute:()=>"p-admin"})'); await pause(150);
      assert.equal(await evaluate('document.querySelector("#overlays").innerText.trim()'), '');
      await click('[data-action="p-index-request"]');
      assert.match(await evaluate('document.querySelector("#overlays").innerText'), /MetLife/);
    });
    await check('simulated failure/session states and retries remain usable', async () => {
      for (const sim of ['error','expired','signedout','redirecting']) {
        await navigate('index.html?sim=' + sim); await shot(sim);
        assert.match(await evaluate('document.body.innerText'), /simulat|sample|demo/i);
        assert.equal(await evaluate('document.documentElement.scrollWidth > innerWidth+1'), false);
        if (sim === 'error' || sim === 'expired') {
          await click('.p-index-alert [data-action="p-index-sso"]'); await pause(1500);
          assert.equal((await state()).page, 'systems'); assert.equal((await state()).session.workspaceId, 'ws-jp-digital-sales');
        }
      }
    });
    await check('mobile layout and reduced-motion entry', async () => {
      await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
      await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
      await navigate('index.html');
      assert.equal(await evaluate('document.documentElement.scrollWidth > innerWidth+1'), false);
      assert.equal(await evaluate('matchMedia("(prefers-reduced-motion: reduce)").matches'), true);
      await shot('entry-mobile');
      await click('.p-index-sso'); await pause(700);
      assert.equal((await state()).page, 'systems');
    });
    assert.deepEqual(errors, []); assert.deepEqual(external, []);
    checks.push('no runtime errors or external network requests');
  } catch (error) {
    errors.push(error.stack); process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify({ checks, errors, external }, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, external }));
    clearTimeout(timeout); ws?.close(); browser.kill(); await pause(300);
    const resolved = path.resolve(profile);
    if (resolved.startsWith(path.resolve(os.tmpdir()) + path.sep) && path.basename(resolved).startsWith('aiae-entry-verification-')) {
      try { fs.rmSync(resolved, { recursive: true, force: true }); } catch (_) {}
    }
  }
})();
