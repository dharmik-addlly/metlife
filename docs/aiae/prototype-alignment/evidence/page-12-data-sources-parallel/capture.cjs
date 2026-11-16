// Read-only, isolated Edge capture of the existing Data Sources page.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const out = __dirname;
const app = path.resolve(out, '../../../../../metlife-lead-nurture-aiae');
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-data-sources-audit-'));
const edge = spawn('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', ['--headless=new','--remote-debugging-port=0','--user-data-dir='+profile,'--no-first-run','--disable-extensions','--allow-file-access-from-files','--no-sandbox','--disable-gpu','about:blank'], {stdio:'ignore',windowsHide:true});
const pause = ms => new Promise(r=>setTimeout(r,ms));
let ws, seq=0; const pending=new Map(); const errors=[];
const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}));});
const evalJS=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;};
const goto=async url=>{await send('Page.navigate',{url});await pause(900);await evalJS('document.fonts.ready.then(()=>true)');};
const shot=async name=>{const r=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});fs.writeFileSync(path.join(out,name+'.png'),Buffer.from(r.data,'base64'));};
(async()=>{try{
  let port;for(let i=0;i<100;i++){try{port=Number(fs.readFileSync(path.join(profile,'DevToolsActivePort'),'utf8').split('\n')[0]);}catch{}if(port)break;await pause(100);}if(!port)throw Error('No Edge CDP port');
  const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result);}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text);};
  await send('Page.enable');await send('Runtime.enable');
  const url=pathToFileURL(path.join(app,'data.html')).href+'?sys=jp-newsletter&ws=ws-jp-digital-sales&view=sources&at=data.sources&u=1&freeze=1&coach=0';
  for(const [name,width,height,mobile] of [['desktop',1440,900,false],['mobile',390,844,true]]){
    await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile});await goto(url);
    const state=await evalJS(`({url:location.href, title:document.title, heading:document.querySelector('h1')?.innerText, body:document.body.innerText.slice(0,6000), cards:[...document.querySelectorAll('[data-src]')].map(x=>({id:x.dataset.src,text:x.innerText.slice(0,500)})), actions:[...document.querySelectorAll('[data-action]')].filter(x=>x.offsetParent).map(x=>({action:x.dataset.action,text:x.innerText.trim()})).filter(x=>/data-|approve/.test(x.action)), overflow:document.documentElement.scrollWidth-innerWidth, checkpoint:window.AIAE?.ctx?.()?.sys?.checkpoint, error:document.querySelector('[role=alert]')?.innerText})`);
    fs.writeFileSync(path.join(out,name+'.json'),JSON.stringify(state,null,2));await shot(name);
  }
  fs.writeFileSync(path.join(out,'browser-errors.json'),JSON.stringify(errors,null,2));
}finally{edge.kill();ws?.close();}})().catch(e=>{console.error(e.stack);process.exitCode=1;});
