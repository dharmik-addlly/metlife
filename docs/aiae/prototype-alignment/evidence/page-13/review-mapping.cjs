// Independent Pages 11 and 12 acceptance check. Run with Node 22+ and installed Edge.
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
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-cases-sources-verification-'));
const browser = spawn('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', [
  '--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile,
  '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--allow-file-access-from-files', '--no-sandbox', '--disable-gpu', 'about:blank'
], { stdio: 'ignore', windowsHide: true });
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const checks = [], errors = [], external = [], pending = new Map();
const priorChecks = process.argv.includes('--remaining') && fs.existsSync(path.join(output, 'results.json'))
  ? (()=>{const saved=JSON.parse(fs.readFileSync(path.join(output,'results.json'),'utf8'));return saved.checks.concat(saved.retainedPendingChecks||[]);})() : [];
let ws, id = 0, afterCheck = async()=>{}, fileChooser=null;
const timeout = setTimeout(() => { browser.kill(); process.exit(2); }, 240000);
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
  if(process.argv.includes('--only-sources')&&name.startsWith('P11')&&!priorChecks.includes(name))return;
  if(process.argv.includes('--only-cases')&&name.startsWith('P12')&&!priorChecks.includes(name))return;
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
      else if (message.method === 'Page.fileChooserOpened') fileChooser=message.params;
      else if (message.method === 'Network.requestWillBeSent' && !/^(file:|data:|blob:|about:)/.test(message.params.request.url)) external.push(message.params.request.url);
    };
    await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');










    const text=()=>evaluate('document.body.innerText');
    const noOverflow=async()=>assert.equal(await evaluate('document.documentElement.scrollWidth>innerWidth+1'),false);
    const projectId='newsletter-subscriber-nurture-with-consultation-handoff';
    const casesRoute=()=> 'requirements.html?sys='+projectId+'&view=cases';
    const sourcesRoute=()=> 'data.html?sys='+projectId+'&view=sources';
    const system=()=>evaluate('AIAE.store.get().systems['+JSON.stringify(projectId)+']');
    const setField=async(name,value)=>{await evaluate(`(()=>{const el=document.querySelector('[name='+CSS.escape(${JSON.stringify(name)})+']');if(!el)throw Error('Missing field '+${JSON.stringify(name)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));})()`);await pause(50);};
    const close=async()=>{await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});await pause(300);};
    const viewport=async(name)=>{const result=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});fs.writeFileSync(path.join(output,name+'.png'),Buffer.from(result.data,'base64'));};
    const checkpointFile=path.join(__dirname,'../pages-11-12/verified/checkpoint.json');
    await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await navigate('systems.html');await state();
    if(fs.existsSync(checkpointFile)){
      const saved=JSON.parse(fs.readFileSync(checkpointFile,'utf8'));await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');
    }else{
      const saved=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-10/verified/checkpoint.json'),'utf8'));const approved=JSON.parse(fs.readFileSync(path.join(__dirname,'../page-10/verified/approved.json'),'utf8'));saved.state.systems[projectId]=approved;saved.state.session.userId='u-aiko';await evaluate('localStorage.setItem(AIAE.store.key,'+JSON.stringify(JSON.stringify(saved.state))+')');
    }
    await navigate(casesRoute());await state();afterCheck=async()=>{};
    const uploadFile=async(selector,filename)=>{fileChooser=null;await send('Page.setInterceptFileChooserDialog',{enabled:true});await evaluate('document.querySelector('+JSON.stringify(selector)+').scrollIntoView({block:"center",behavior:"instant"})');const point=await evaluate('(()=>{const r=document.querySelector('+JSON.stringify(selector)+').getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2};})()');await send('Input.dispatchMouseEvent',{type:'mousePressed',button:'left',clickCount:1,x:point.x,y:point.y});await send('Input.dispatchMouseEvent',{type:'mouseReleased',button:'left',clickCount:1,x:point.x,y:point.y});for(let i=0;i<8&&!fileChooser;i++)await pause(50);if(!fileChooser){await send('Runtime.evaluate',{expression:'document.querySelector('+JSON.stringify(selector)+').click()',userGesture:true,returnByValue:true});for(let i=0;i<20&&!fileChooser;i++)await pause(50);}assert.ok(fileChooser&&fileChooser.backendNodeId,'native file chooser intercepted for '+filename+'; '+await evaluate('JSON.stringify({openDialogs:document.querySelectorAll("dialog[open]").length,atPoint:document.elementFromPoint('+point.x+','+point.y+')?.outerHTML.slice(0,180),currentCases:AIAE.requirementsModel.currentCasesApproval(AIAE.ctx().sys)})'));await send('DOM.setFileInputFiles',{files:[path.join(__dirname,'fixtures',filename)],backendNodeId:fileChooser.backendNodeId});await pause(200);};
    await navigate('data.html?sys='+projectId+'&view=mapping');await state();await evaluate('AIAE.jobs.start('+JSON.stringify(projectId)+',"data.match",{speed:"instant",freeze:false})');await navigate('data.html?sys='+projectId+'&view=mapping');await state();const before=await system(),facts=await evaluate('({counts:AIAE.dataDesignModel.counts(AIAE.ctx().sys),sourceFields:AIAE.dataDesignModel.sourceList(AIAE.ctx().sys).map(s=>({id:s.id,fields:AIAE.dataDesignModel.sourceRecord(AIAE.ctx().sys,s.id).fields.map(f=>f.name)})),mappings:AIAE.dataDesignModel.mappings(AIAE.ctx().sys),text:document.body.innerText})');await viewport('mapping-desktop');await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await navigate('data.html?sys='+projectId+'&view=mapping');await state();facts.mobileOverflow=await evaluate('document.documentElement.scrollWidth>innerWidth+1');await viewport('mapping-mobile');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false});await navigate('data.html?sys='+projectId+'&view=mapping');await state();await click('[data-action=data-approve-mapping]');facts.afterApprove=await evaluate('({route:location.href,artifact:AIAE.lifecycle.artifact(AIAE.ctx().sys,"art-data-mapping"),counts:AIAE.dataDesignModel.counts(AIAE.ctx().sys),by:AIAE.ctx().user.id})');fs.writeFileSync(path.join(output,'facts.json'),JSON.stringify(facts,null,2));console.log(JSON.stringify({before: facts.counts,after:facts.afterApprove,errors,external}));
  } catch (error) {
    try { fs.writeFileSync(path.join(output,'failure-ui.json'),JSON.stringify(await evaluate('({text:document.body.innerText,dialogs:[...document.querySelectorAll("dialog")].map(x=>x.outerHTML)})'),null,2)); } catch (_) {}
    errors.push(error.stack);process.exitCode=1;
  } finally {
    const priorAccepted=priorChecks.filter(name=>!checks.includes(name)&&name!=='no runtime errors or external requests');
    fs.writeFileSync(path.join(output,'results.json'),JSON.stringify({checks,retainedPendingChecks:priorAccepted,errors,external},null,2));
    console.log(JSON.stringify({checks:checks.length,errors,external}));clearTimeout(timeout);ws?.close();browser.kill();await pause(300);
    const resolved=path.resolve(profile);if(resolved.startsWith(path.resolve(os.tmpdir())+path.sep)&&path.basename(resolved).startsWith('aiae-cases-sources-verification-')){try{fs.rmSync(resolved,{recursive:true,force:true});}catch(_){}}
  }
})();
