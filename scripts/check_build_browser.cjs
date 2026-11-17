// Exercise generated UI against its real WSGI application inside a network-free container.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {chromium}=require('/tmp/aiae-prototype-browser/node_modules/playwright');
const folder=path.resolve(process.argv[2]||'artifacts/build-quality/initial');
async function command(args,input){return await new Promise((resolve,reject)=>{const child=spawn('docker',args,{stdio:['pipe','pipe','pipe']});let out='',err='';child.stdout.on('data',b=>out+=b);child.stderr.on('data',b=>err+=b);child.on('error',reject);child.on('close',code=>code?reject(Error(err||out)):resolve(out));child.stdin.end(input||'');});}
const bridge=`import sys,json,io,base64,os
sys.path.insert(0,'/project');os.makedirs('/tmp/data',exist_ok=True)
from app import application
r=json.load(sys.stdin);data=base64.b64decode(r['body']);status=[];headers=[]
env={'REQUEST_METHOD':r['method'],'PATH_INFO':r['path'],'QUERY_STRING':r['query'],
'CONTENT_TYPE':r['contentType'],'CONTENT_LENGTH':str(len(data)),'SERVER_NAME':'build.test',
'SERVER_PORT':'80','SERVER_PROTOCOL':'HTTP/1.1','wsgi.url_scheme':'http','wsgi.version':(1,0),
'wsgi.input':io.BytesIO(data),'wsgi.errors':sys.stderr,'wsgi.multithread':False,
'wsgi.multiprocess':False,'wsgi.run_once':False}
def start(s,h,exc_info=None):status.append(int(s.split()[0]));headers.extend(h)
result=application(env,start)
try:payload=b''.join(result)
finally:
 if hasattr(result,'close'):result.close()
print('AIAE_HTTP='+json.dumps({'status':status[0],'headers':dict(headers),'body':base64.b64encode(payload).decode()}))`;
(async()=>{const browser=await chromium.launch({channel:'chrome',headless:true});const reports=[];
try{for(const domain of ['consent','inventory']){
 const bundle=JSON.parse(fs.readFileSync(path.join(folder,domain,'build.json')));
 const source=path.join(folder,domain,'browser-source');fs.mkdirSync(source,{recursive:true});
 for(const file of bundle.project.files){const name=path.join(source,file.path);fs.mkdirSync(path.dirname(name),{recursive:true});fs.writeFileSync(name,file.content);}
 const name='aiae-browser-'+domain+'-'+Date.now();let started=false;
 try{
 await command(['run','-d','--rm','--name',name,'--network=none','--read-only','--memory=256m','--pids-limit=64','--cap-drop=ALL','--security-opt=no-new-privileges','--user=65534:65534','--tmpfs=/tmp:rw,size=67108864','--env=AIAE_DATA_DIR=/tmp/data','--env=PYTHONDONTWRITEBYTECODE=1','--mount',`type=bind,source=${source},target=/project,readonly`,'--workdir=/project',bundle.checks.at(-1).image_id,'python','-c','import time;time.sleep(300)']);started=true;
 const page=await browser.newPage({viewport:{width:1280,height:900}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('http://build.test/**',async route=>{try{
  const req=route.request(),url=new URL(req.url());
  const raw=await command(['exec','-i',name,'python','-I','-c',bridge],JSON.stringify({method:req.method(),path:url.pathname,query:url.search.slice(1),contentType:req.headers()['content-type']||'',body:(req.postDataBuffer()||Buffer.alloc(0)).toString('base64')}));
  const line=raw.split('\n').findLast(s=>s.startsWith('AIAE_HTTP='));const result=JSON.parse(line.slice(10));
  delete result.headers['Content-Length'];delete result.headers['Transfer-Encoding'];
  await route.fulfill({status:result.status,headers:result.headers,body:Buffer.from(result.body,'base64')});
 }catch(e){errors.push(e.message);await route.abort();}});
 await page.goto('http://build.test/');
 await page.getByLabel(/name/i).fill('Quality sample');
 if(domain==='consent')await page.locator('input[type=checkbox]').check();
 else await page.getByLabel(/quantity/i).first().fill('5');
 await page.getByRole('button',{name:domain==='consent'?/create lead/i:/add item/i}).click();
 const row=page.locator('tr').filter({hasText:'Quality sample'});await row.waitFor();
 if(domain==='inventory')await row.locator('input').fill('2');
 await row.getByRole('button',{name:domain==='consent'?/contact/i:/withdraw/i}).click();
 await page.waitForTimeout(700);
 const records=await page.evaluate(async d=>await(await fetch(d==='consent'?'/api/leads':'/api/items')).json(),domain);
 const record=records[domain==='consent'?'leads':'items'].find(r=>r.name==='Quality sample');
 assert.equal(record[domain==='consent'?'contacts':'quantity'],domain==='consent'?1:3);
 await page.screenshot({path:path.join(folder,domain,'application-desktop.png'),fullPage:true});
 await page.getByLabel(/name/i).fill('<img src=x onerror="window.aiaeXss=true">');
 if(domain==='inventory')await page.getByLabel(/quantity/i).first().fill('1');
 await page.getByRole('button',{name:domain==='consent'?/create lead/i:/add item/i}).click();
 await page.waitForTimeout(800);
 const xss=await page.evaluate(()=>Boolean(window.aiaeXss));
 await page.setViewportSize({width:390,height:850});
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);
 await page.screenshot({path:path.join(folder,domain,'application-mobile.png'),fullPage:true});
 reports.push({domain,real_ui_action:'passed',xss_safe:!xss,mobile_overflow:overflow,errors});
 await page.close();
 }finally{if(started)await command(['rm','-f',name]);}
}
 fs.writeFileSync(path.join(folder,'browser-check.json'),JSON.stringify(reports,null,2));console.log(JSON.stringify(reports,null,2));
 assert(reports.every(r=>r.xss_safe&&!r.mobile_overflow&&!r.errors.length),'Generated UI has unresolved defects');
}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
