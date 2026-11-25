const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
function browser(expression,port,preview=false,shots){
 const pages=['ws-jp-digital-sales','ws-in-digital-marketing'].map(ws=>`new-system.html?ws=${ws}&step=repository&u=1&coach=0${preview?'&preview=1&freeze=1&tourId=T11':''}`);
 const args=['dev/smoke.js','--fresh','--port',String(port),'--width','1440','--height','1000','--wait','800','--eval',expression];if(shots)args.push('--shots',shots);
 const run=spawnSync(process.execPath,[...args,...pages],{cwd:root,encoding:'utf8',timeout:60000,maxBuffer:14000000});let rows;try{rows=JSON.parse(run.stdout);}catch{assert.fail(run.stdout.slice(-3000)+run.stderr);}assert.equal(run.status,0,JSON.stringify(rows.filter(r=>!r.ok)));return rows;
}
test('repository setup uses a masked PAT form and GitHub metadata in both tour markets',()=>{
 const rows=browser(`(()=>{const form=document.querySelector('form[data-form="wz-pat-connect"]'),input=form?.querySelector('[name="pat"]'),text=document.querySelector('[data-tour="repo-card"]').innerText;return {form:!!form,masked:input?.type==='password',unbound:!input?.hasAttribute('data-bind'),provider:AIAE.store.get().session.wizard.repo.provider,pat:AIAE.store.get().session.wizard.repo.authMethod,github:text.includes('GitHub'),noSSO:!/SSO|Azure Repos|Azure DevOps project/i.test(text),missing:AIAE.tour.missingTargets()};})()`,9960,true,process.env.PAT_SHOTS);
 rows.forEach(r=>{for(const k of ['form','masked','unbound','github','noSSO'])assert.equal(r.eval[k],true,JSON.stringify(r.eval));assert.equal(r.eval.provider,'github');assert.equal(r.eval.pat,'pat');assert.deepEqual(r.eval.missing,[]);});
});
test('PAT demonstration rejects empty input and connects without saving the token',()=>{
 const rows=browser(`(async()=>{const A=AIAE;let route;A.nav.go=(page,params)=>{route={page,params};};
 const form=()=>document.querySelector('form[data-form="wz-pat-connect"]');form().requestSubmit();
 const emptyRejected=!A.store.get().session.wizard.repo.authorized;
 A.runAction('wz-samples',{dataset:{}});A.rerender();
 document.querySelector('[data-action="wz-pat-demo"]').click();
 const token=form().querySelector('[name="pat"]').value;const demoFilled=!!token;
 form().requestSubmit();const until=Date.now()+4000;while(!A.store.get().session.wizard.repo.authorized&&Date.now()<until)await new Promise(r=>setTimeout(r,50));
 const connected=A.store.get().session.wizard.repo.authorized;const cleared=!document.querySelector('[name="pat"]')?.value;
 const before=Object.keys(A.store.get().systems);A.runAction('wz-finish',{dataset:{}});
 const deadline=Date.now()+5000;let created;while(!created&&Date.now()<deadline){created=Object.values(A.store.get().systems).find(s=>!before.includes(s.id));if(!created)await new Promise(r=>setTimeout(r,50));}A.jobs.stopTimers();
 const state=JSON.stringify(A.store.get()),storage=JSON.stringify(localStorage);return {emptyRejected,demoFilled,connected,cleared,created:!!created,github:created?.repo.provider==='github',pat:created?.repo.authMethod==='pat',url:created?.repo.url?.startsWith('https://github.com/'),tokenNotStored:!!token&&!state.includes(token)&&!storage.includes(token),routed:route?.page==='context'};
 })()`,9961);
 rows.forEach(r=>Object.entries(r.eval).forEach(([k,v])=>assert.equal(v,true,`${k}: ${JSON.stringify(r.eval)}`)));
});
test('GitHub project settings retain PAT metadata without Azure labels',()=>{
 const pages=['jp-newsletter','in-lead-nurturing'].map(sys=>`system.html?sys=${sys}&view=settings&at=context.ready&preview=1&freeze=1&u=1&coach=0`);
 const expression=`(()=>{const sys=AIAE.ctx().sys;sys.repo.provider='github';sys.repo.authMethod='pat';sys.repo.project='';sys.repo.url='https://github.com/'+sys.repo.org+'/'+sys.repo.name;AIAE.rerender();const text=document.querySelector('[data-tour="repo-settings"]').innerText;return {github:text.includes('GitHub'),pat:text.includes('Personal Access Token (PAT)'),noAzure:!/Azure Repos|Azure area/.test(text),url:text.includes(sys.repo.url)};})()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9962','--width','1440','--height','1000','--wait','700','--eval',expression,...pages],{cwd:root,encoding:'utf8',timeout:60000,maxBuffer:12000000});const rows=JSON.parse(run.stdout);assert.equal(run.status,0,JSON.stringify(rows.filter(r=>!r.ok)));rows.forEach(r=>Object.values(r.eval).forEach(v=>assert.equal(v,true,JSON.stringify(r.eval))));
});
test('guided Continue and Connect later advance to Context without saving projects or tokens',()=>{
 const pages=['ws-jp-digital-sales','ws-in-digital-marketing'].flatMap(ws=>['connect','skip','error'].map(mode=>`new-system.html?case=${mode}&ws=${ws}&step=repository&u=1&coach=0&preview=1&freeze=1&tourId=T11${mode==='error'?'&sim=error':''}`));
 const expression=`(async()=>{const A=AIAE,before=Object.keys(A.store.get().systems).join(','),mode=new URL(location.href).searchParams.get('case');let route;A.nav.go=(page,params)=>{route={page,params};};if(mode==='connect'){document.querySelector('[data-action="wz-pat-demo"]').click();document.querySelector('form[data-form="wz-pat-connect"]').requestSubmit();const until=Date.now()+3000;while(Date.now()<until){const button=document.querySelector('.p-new-system-foot .c-btn--primary');if(A.store.get().session.wizard.repo.authorized&&!button.disabled&&button.getAttribute('aria-disabled')!=='true')break;await new Promise(r=>setTimeout(r,50));}document.querySelector('.p-new-system-foot .c-btn--primary').click();}else document.querySelector('.p-new-system-foot [data-later="1"]').click();return {context:route?.page==='context',intro:route?.params.tourId==='T77I',market:route?.params.ws===A.ctx().ws.id,unchanged:before===Object.keys(A.store.get().systems).join(','),tokenless:!JSON.stringify(A.store.get()).includes('demo-pat-not-a-real-token')};})()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9963','--width','1440','--height','1000','--wait','700','--eval',expression,...pages],{cwd:root,encoding:'utf8',timeout:60000,maxBuffer:12000000});const rows=JSON.parse(run.stdout);assert.equal(run.status,0,JSON.stringify(rows.filter(r=>!r.ok)));rows.forEach(r=>Object.entries(r.eval).forEach(([k,v])=>assert.equal(v,true,`${k}: ${JSON.stringify(r.eval)}`)));
});
test('connecting later from GitHub settings clears PATs on confirm and cancel',()=>{
 const pages=['jp-newsletter','in-lead-nurturing'].map(sys=>`system.html?sys=${sys}&view=settings&at=context.ready&u=1&coach=0`);
 const expression=`(async()=>{const A=AIAE,sys=A.ctx().sys;A.preview=false;sys.repo.provider='github';sys.repo.authMethod='pat';sys.repo.status='not-connected';A.rerender();const secret='settings-demo-pat-not-real';A.runAction('p-system-change-repo');let dialog=document.querySelector('dialog[open]');dialog.querySelector('[name="pat"]').value=secret;dialog.querySelector('[data-value="secondary"]').click();await new Promise(r=>setTimeout(r,250));const cancelled=sys.repo.status==='not-connected'&&!JSON.stringify(A.ui.modal.lastData).includes(secret);A.runAction('p-system-change-repo');dialog=document.querySelector('dialog[open]');dialog.querySelector('[name="pat"]').value=secret;dialog.querySelector('form').requestSubmit();await new Promise(r=>setTimeout(r,350));return {cancelled,connected:A.store.sys(sys.id).repo.status==='connected',tokenless:!JSON.stringify(A.store.get()).includes(secret)&&!JSON.stringify(A.ui.modal.lastData).includes(secret)&&!JSON.stringify(localStorage).includes(secret)};})()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9964','--width','1440','--height','1000','--wait','700','--eval',expression,...pages],{cwd:root,encoding:'utf8',timeout:60000,maxBuffer:12000000});const rows=JSON.parse(run.stdout);assert.equal(run.status,0,JSON.stringify(rows.filter(r=>!r.ok)));rows.forEach(r=>Object.entries(r.eval).forEach(([k,v])=>assert.equal(v,true,`${k}: ${JSON.stringify(r.eval)}`)));
});
