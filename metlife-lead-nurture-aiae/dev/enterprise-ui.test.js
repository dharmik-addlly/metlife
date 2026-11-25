/* Cross-page regressions for the audited interaction changes. Uses isolated browser state. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),fixtureSource=fs.readFileSync(path.join(__dirname,'delivery-experience.test.js'),'utf8');
const fixture=JSON.parse(fixtureSource.slice(fixtureSource.indexOf('const fixture=')+14,fixtureSource.indexOf(';\nfunction browser')));
function browser(page,expression,width,port){
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','844','--wait','650','--eval','(async()=>{'+expression+'})()','http://localhost:5175/'+page+'&coach=0'],{cwd:root,encoding:'utf8',maxBuffer:12e6});
 assert.equal(run.status,0,run.stdout+run.stderr);const row=JSON.parse(run.stdout)[0];assert.deepEqual(row.errors,[]);assert.deepEqual(row.selftest.deadControls,[]);assert.equal(row.overflowX,false);assert.equal(row.eval.evalError,undefined,JSON.stringify(row.eval));return row.eval;
}
for(const width of [1440,390])test('dataset pagination and error links expose every row without changing data ('+width+'px)',()=>{
 const r=browser('synthetic-data.html?sys=jp-newsletter&view=data&at=build.running&u=1',fixture+`
 const v=S.current(sys()),schema=S.schema(sys()),table=schema.tables.find(t=>v.tables[t.id].length===50);const picker=document.querySelector('[data-action=sd-table]');picker.value=table.id;picker.dispatchEvent(new Event('change',{bubbles:true}));
 const snapshot=JSON.stringify(v.tables),first=document.querySelector('.sd-preview tbody tr').textContent;document.querySelector('[data-action=sd-page][data-offset="10"]').click();
 const next=document.querySelector('.sd-preview tbody tr th').textContent==='11',different=first!==document.querySelector('.sd-preview tbody tr').textContent;
 const size=document.querySelector('[data-action=sd-page-size]');size.value='25';size.dispatchEvent(new Event('change',{bubbles:true}));const pageSize=document.querySelectorAll('.sd-preview tbody tr').length===25,unchanged=JSON.stringify(v.tables)===snapshot;
 const pk=table.fields.find(f=>f.key==='pk');v.tables[table.id][42][pk.id]=v.tables[table.id][0][pk.id];S.validate(sys());A.rerender();
 const link=document.querySelector('[data-action=sd-error-row][data-row="43"]');if(link)link.click();
 return {next,different,pageSize,unchanged,errorJump:!!document.getElementById('sd-row-43')&&document.activeElement.id==='sd-row-43',scrollable:document.querySelector('.wf-table-wrap').tabIndex===0};
 `,width,width===1440?9781:9782);for(const [key,value] of Object.entries(r))assert.equal(value,true,key);
});
test('diagram fullscreen reuses its live world, zooms, and returns to the original page',()=>{
 const r=browser('data.html?sys=jp-newsletter&view=model&at=data.model&u=1',`
 const A=AIAE,canvas=document.querySelector('.d-canvas'),world=canvas.querySelector('.d-world'),d=canvas.__diagram,initial=d.state().s;
 document.querySelector('[data-action=diagram-expand]').click();const dialog=document.querySelector('dialog[open]'),moved=dialog.contains(world),maximized=dialog.classList.contains('is-maximized');
 document.querySelector('[data-action=diagram-zoom-in]').click();const zoomed=d.state().s>initial;
 dialog.querySelector('.c-overlay__close').click();await new Promise(r=>setTimeout(r,300));
 return {moved,maximized,zoomed,restored:document.querySelector('[data-erd-host]').contains(world),closed:!document.querySelector('dialog[open]'),sameWorld:canvas.querySelector('.d-world')===world};
 `,390,9783);for(const [key,value] of Object.entries(r))assert.equal(value,true,key);
});
test('Japan mobile navigation exposes reviews and all KPI cards stay in one compact row',()=>{
 const r=browser('prototype.html?sys=jp-newsletter&v=1&at=design.done&u=1&experience=japan',`
 const A=AIAE,J=A.japanPrototype,s=J.state(A.ctx());s.signedIn=true;J.go(A.ctx(),'leads');
 const cards=[...document.querySelectorAll('.jp-kpi')],oneRow=cards.every(e=>Math.abs(e.getBoundingClientRect().top-cards[0].getBoundingClientRect().top)<2);
 const firstLead=document.querySelector('.jp-lead-card'),visibleLead=firstLead.getBoundingClientRect().top<innerHeight;
 const more=document.querySelector('.jp-mobile-more');more.open=true;more.querySelector('[data-screen=reviews]').click();
 const reviews=document.querySelector('#main-title').textContent.includes('review');
 document.querySelector('[data-command=theme]').click();const color=getComputedStyle(document.querySelector('.jp-topbar')).color;
 return {oneRow,visibleLead,reviews:reviews||document.querySelector('#main-title').textContent.includes('Review'),dark:s.ui.theme==='dark',lightForeground:color==='rgb(230, 237, 247)'};
 `,390,9784);for(const [key,value] of Object.entries(r))assert.equal(value,true,key);
});
test('Monaco loads only text sources until an archive is requested',()=>{
 const r=browser('build.html?sys=jp-newsletter&view=build&at=build.running&u=1',fixture+`
 await A.deliveryCode.open(A.ctx());for(let i=0;i<100&&!document.querySelector('[data-editor=monaco]');i++)await new Promise(r=>setTimeout(r,100));
 const files=window.AIAE_DELIVERY_CODE_SOURCES.files;return {monaco:!!document.querySelector('[data-editor=monaco]'),textOnly:files.every(f=>f.kind==='reference-source'&&f.encoding==='utf8'),archiveDeferred:!window.AIAE_DELIVERY_SOURCES,realFolders:!!document.querySelector('[data-directory=frontend]')&&!!document.querySelector('[data-directory=backend]'),smallCatalog:JSON.stringify(window.AIAE_DELIVERY_CODE_SOURCES).length<3*1024*1024};
 `,1440,9785);for(const [key,value] of Object.entries(r))assert.equal(value,true,key);
});

test('following requirement dependencies keeps the change request linked to the visible item',()=>{
 const r=browser('requirements.html?sys=jp-newsletter&view=review&at=requirements.review&u=1',`
 const A=AIAE;A.preview=false;const item=A.requirementsModel.active(A.ctx().sys).find(t=>t.dependencies&&t.dependencies.length);
 document.querySelector('.req-story-tile[data-req="'+item.id+'"]').click();
 const link=document.querySelector('dialog[open] .req-story-dependencies [data-req]'),target=link.dataset.req;link.click();
 const request=document.querySelector('dialog[open] [data-action=req-story-changes]'),current=request.dataset.req===target&&document.querySelector('dialog[open] .c-overlay__title').textContent.includes(target);request.click();await new Promise(r=>setTimeout(r,250));
 return {current,closed:!document.querySelector('dialog[open]'),linked:document.querySelector('.s-ask__document').textContent.includes(target)};
 `,390,9786);for(const [key,value] of Object.entries(r))assert.equal(value,true,key);
});

test('the demo tour never covers a notification dismissal target',()=>{
 const r=browser('systems.html?u=1',`
 AIAE.ui.toast({text:'The requested item is unavailable. Your saved projects are still available below.',duration:10000});await new Promise(r=>setTimeout(r,300));
 const button=document.querySelector('.c-toast__close'),box=button.getBoundingClientRect();
 return {clear:[[box.left+4,box.top+4],[box.right-4,box.top+4],[box.left+4,box.bottom-4],[box.right-4,box.bottom-4]].every(p=>button.contains(document.elementFromPoint(p[0],p[1]))) };
 `,1440,9787);assert.equal(r.clear,true);
});
