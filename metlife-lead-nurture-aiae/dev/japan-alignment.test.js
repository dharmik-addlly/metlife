const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
function runtime(){const A={};vm.runInNewContext(fs.readFileSync(path.join(root,'assets/js/data/delivery-runtime.js'),'utf8'),{window:{AIAE:A}});return A.deliveryRuntime;}
const manifest=[['auth'],['data'],['intake','identity'],['consent'],['routing'],['cadence'],['scoring'],['allocation'],['outcomes'],['reviews','audit'],['analytics'],['workspace'],['evidence','integration'],['handover']].map((checkSuites,i)=>({id:'TASK-'+(i+1),checkSuites}));
function input(){return {tasks:manifest,scope:'browser-prototype',planVersion:1,datasetVersion:1,sourceHash:'source-1',productionChecks:'not-run',validation:{ok:true},schema:{tables:[{id:'lead'}]},dataset:{lead:[{id:'example'}]},uat:[{actual:'',result:''}],targetBranch:'development'};}

test('capability-mapped checks execute for every Japan task and catch broken authentication and consent',()=>{
 const R=runtime(),D=R.domain(),checks=R.checks(D,input());
 for(const task of manifest){assert.ok(checks[task.id].length,task.id);for(const item of checks[task.id])assert.doesNotThrow(()=>item.run(),task.id+': '+item.name);}
 assert.ok(checks['TASK-1'].some(c=>/Protected sessions/.test(c.name)));assert.equal(checks['TASK-1'].some(c=>/Sandbox/.test(c.name)),false);
 assert.ok(checks['TASK-9'].some(c=>/Policy outcome/.test(c.name)));assert.ok(checks['TASK-11'].some(c=>/Funnel counts/.test(c.name)));
 const brokenAuth=R.domain();brokenAuth.access=()=>true;
 assert.ok(R.checks(brokenAuth,input())['TASK-1'].some(c=>{try{c.run();return false;}catch{return true;}}));
 const brokenConsent=R.domain();brokenConsent.permit=()=>true;
 assert.ok(R.checks(brokenConsent,input())['TASK-4'].some(c=>{try{c.run();return false;}catch{return true;}}));
});

test('Japan score scale, event replay and supplied-score contract remain distinct',()=>{
 const D=runtime().domain(),l={score:0.2};assert.equal(D.score(l,{id:'open',type:'email_opened'},'events',{email_opened:0.18}),0.38);
 assert.equal(D.score(l,{id:'open',type:'email_opened'},'events',{email_opened:0.18}),0.38);
 assert.equal(D.score(l,{id:'click',type:'email_clicked'},'supplied',{email_clicked:0.2}),0.38);
 assert.throws(()=>D.priority(l,80),/0–1/);assert.throws(()=>D.priority({score:86},0.8),/0–1/);
 assert.equal(D.priority({score:0.86},0.8),'Handoff');
});

test('authoritative outcome replay cannot overwrite lead attribution or count a handoff as a sale',()=>{
 const D=runtime().domain(),s=D.workspace(),lead={id:'lead',source:'Quote',referral:'AG-JP-1'};
 const a=D.outcome(s,lead,{id:'APP-1',outcome:'Pending',source:'fake',referral:'fake'},'app-event');
 assert.equal(a.source,'Quote');assert.equal(a.referral,'AG-JP-1');assert.equal(D.report(s).sales,0);
 D.outcome(s,lead,{id:'APP-1',outcome:'Pending'},'app-event');assert.equal(s.applications.length,1);
 assert.throws(()=>D.outcome(s,lead,{id:'APP-2',outcome:'Sale',identity:'Pending',policy:''},'sale-event'));
});

test('an unmapped task fails explicitly instead of inheriting checks from its ID',async()=>{
 const R=runtime(),messages=[],context={self:{postMessage:m=>messages.push(m)},performance};
 vm.runInNewContext(R.workerSource(R.domain.toString(),R.checks.toString()),context);
 await context.self.onmessage({data:{...input(),task:'T-01',tasks:[{id:'T-01',checkSuites:[]}]}});
 assert.equal(messages[0].results[0].status,'failed');assert.equal(messages[0].results[0].name,'No mapped checks');
});

test('handover bundle contains the exact current prototype files and distinguishes reference source',()=>{
 const window={};vm.runInNewContext(fs.readFileSync(path.join(root,'assets/bundles/delivery-sources.js'),'utf8'),{window});
 const catalog=window.AIAE_DELIVERY_SOURCES,prototype=catalog.files.filter(f=>f.kind==='prototype');assert.ok(prototype.length>50);
 for(const file of prototype){const relative=file.path==='prototype/index.html'?'prototype.html':file.path.slice('prototype/'.length);const bytes=fs.readFileSync(path.join(root,relative));assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),file.hash,file.path);}
 assert.match(catalog.scope,/separately identified reference application/);
 const architecture=prototype.find(f=>f.path.endsWith('/widgets/architecture.js')).content;
 assert.ok(architecture.includes('G1 · Content compliance')&&architecture.includes('A0 · Enquiry intake'));
 assert.ok(!catalog.files.some(f=>f.path.split('/').some(p=>p.startsWith('.env'))));
});
