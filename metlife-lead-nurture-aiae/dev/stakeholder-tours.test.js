/* Four audience tracks share one catalog; walkthrough state never becomes saved execution evidence. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),A={registry:{},defineTourSteps(s){this.registry.tourSteps=s;}};
vm.runInNewContext(fs.readFileSync(path.join(root,'assets/js/data/tour-steps.js'),'utf8'),{window:{AIAE:A}});
const catalog=A.registry.tourSteps,tracks=['full','business','technical','qa'];
function url(id,track='full',market='JP'){const s=catalog.find(s=>s.id===id),sys=market==='JP'?'jp-newsletter':'in-lead-nurturing',ws=market==='JP'?'ws-jp-digital-sales':'ws-in-digital-marketing';return 'http://localhost:5175/'+s.page+'.html?'+new URLSearchParams({...s.params,sys,tsys:sys,ws,tourId:s.id,tour:String(catalog.indexOf(s)),track,demo:'1',preview:'1',freeze:'1',u:'1',coach:'0'});}
function browser(pages,body,{port,width=1440}={}){const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','1000','--wait','700','--eval','(async()=>{const A=AIAE,c=A.ctx();const delay=ms=>new Promise(r=>setTimeout(r,ms));'+body+'})()',...pages],{cwd:root,encoding:'utf8',maxBuffer:40e6,timeout:150000});assert.equal(run.status,0,run.stdout.slice(-6000)+run.stderr);return JSON.parse(run.stdout).map(r=>{assert.deepEqual(r.errors,[]);assert.equal(r.eval?.evalError,undefined,JSON.stringify({page:r.page,eval:r.eval}));return r.eval;});}

test('exactly four distinct stakeholder tracks cover the current lifecycle and Japan application',()=>{
 assert.deepEqual(Array.from(A.tourTracks,t=>t.key),tracks);
 const targets={full:40,business:12,technical:18,qa:15};
 for(const market of ['JP','IN'])for(const track of tracks){const steps=A.tourStepsFor(track,market);assert.equal(steps[0].id,'T00I');assert.equal(steps.at(-1).id,'T56H');assert.ok(steps.every(s=>s.track.includes(track)&&(!s.markets||s.markets.includes(market))));assert.equal(new Set(steps.map(s=>s.title)).size,steps.length);assert.equal(new Set(steps.map(s=>s.id)).size,steps.length);for(const s of steps)assert.ok(s.narration.length>=60,s.id);for(const page of ['requirements','prototype','test'])assert.ok(steps.some(s=>s.page===page),track+' '+page);if(track!=='full')assert.ok(steps.length<A.tourStepsFor('full',market).length);if(market==='JP')assert.equal(steps.length,targets[track],track);}
 const jp=A.tourStepsFor('full','JP');for(const screen of ['login','dashboard','scope','capture','lead','identity','consent','campaigns','agents','handoff','applications','revival','customers','analytics'])assert.ok(jp.some(s=>s.params.jpScreen===screen),screen);for(const gate of ['G1','G2','G3','G4','G5'])assert.ok(jp.find(s=>s.id==='JP-SCOPE').narration.includes(gate),gate);
 const required={business:['T07I','T77I','T22','T28','T40I','JP-LEAD','JP-SCOPE','JP-HANDOFF','JP-APPLICATIONS','JP-ANALYTICS','T56H'],technical:['T11I','T13','T28','T31','T32','T34','T35I','T38II','T43BI','JP-AGENTS','T52BI','T45','T48','T51','T53I','T56EI','T56H'],qa:['T77I','T28','T34','T35I','T30A','T40I','JP-CONSENT','JP-SCOPE','JP-APPLICATIONS','T52BI','T48T','T55','T56EI','T56H']};
 for(const [track,ids] of Object.entries(required)){const actual=A.tourStepsFor(track,'JP');for(const id of ids)assert.ok(actual.some(s=>s.id===id),track+' '+id);}
 assert.ok(!A.tourStepsFor('business','JP').some(s=>['data','design','plan','build'].includes(s.page)));
 assert.ok(!A.tourStepsFor('qa','JP').some(s=>s.id==='T11I'||s.id==='T51'));
 assert.ok(jp.findIndex(s=>s.id==='JP-IDENTITY')<jp.findIndex(s=>s.id==='JP-LEAD'));
 assert.deepEqual(A.tourStepsFor('__proto__','JP').map(s=>s.id),jp.map(s=>s.id));
 assert.ok(catalog.some(s=>s.referenceOnly&&s.id==='JP-G1')); // Individual gates remain available as optional screen references.
 assert.ok(catalog.filter(s=>s.page==='design').every(s=>['infra','ai'].includes(s.params.kind)));assert.ok(!catalog.some(s=>['mapping-buildability','mapping-inspector','mapping-list','data-flow-contracts','protection','it-ticket-content'].includes(s.highlight)));
 for(const kind of ['code','documents','data','evidence','prototype','uat'])assert.ok(catalog.some(s=>s.highlight==='handover-'+kind));
});

for(const width of [1440,390])test('audience selection, chapter jumps, Back and restart preserve track and project ('+width+'px)',()=>{
 const results=browser([url('T38II','technical'),url('JP-CONSENT','qa'),url('T00I','business')],`
 const choices=[...document.querySelectorAll('#s-tour-track option')].map(e=>e.value),track=A.store.get().session.tour.track,list=A.tour.trackSteps(),index=list.findIndex(s=>s.id===A.tour.activeStep()?.id),chapters=[...document.querySelectorAll('#s-tour-chapter option')].map(e=>e.textContent),shown=document.querySelector('.s-tour__ptext').textContent;
 const original={...A.store.get().session.tour};const calls=[];A.nav.go=(page,params)=>calls.push({page,params});
 document.querySelector('[data-action="tour-next"]').click();const next=calls.at(-1);
 const back=document.querySelector('[data-action="tour-prev"]');if(back)back.click();else A.tour.prev();const previous=calls.at(-1);
 A.tour.restart();const restarted=calls.at(-1);Object.assign(A.store.get().session.tour,original);
 const select=document.querySelector('#s-tour-track');select.value='qa';select.dispatchEvent(new Event('change',{bubbles:true}));const switched=calls.at(-1);
 return {choices,track,step:A.tour.activeStep()?.id,shown,expected:index+1+'',length:list.length,next,previous,restarted,switched,chapters,overflow:document.documentElement.scrollWidth>innerWidth};
 `,{port:width===1440?9950:9951,width});
 for(const r of results){assert.deepEqual(r.choices,tracks);assert.equal(r.shown,'Step '+r.expected+' of '+r.length);assert.equal(r.overflow,false);assert.equal(r.next.params.sys||r.next.params.tsys,'jp-newsletter');assert.equal(r.next.params.track,r.track);assert.equal(r.restarted.params.tourId,'T00I');assert.equal(r.restarted.params.track,r.track);assert.equal(r.switched.params.track,'qa');assert.equal(r.switched.params.sys||r.switched.params.tsys,'jp-newsletter');assert.ok(r.chapters.length>5);}
 assert.equal(results[0].switched.params.tourId,'T30A');assert.equal(results[1].track,'qa');assert.equal(results[2].track,'business');
});

test('sample snapshots include authentication, populated evidence and an honest failure state without saved execution',()=>{
 const rs=browser([url('T48','full'),url('T51','technical'),url('T53I','full'),url('T55','qa'),url('T56EI','full'),url('T56H','business')],`
 const d=A.deliveryBuild.sample(c.sys),before=localStorage.getItem(A.store.key),runBefore=JSON.stringify(c.sys.build?.localRun||null),finalBefore=JSON.stringify(c.sys.deliveryFinal||null);const approve=await A.deliveryBuild.final(c.sys);let blocked=false;try{await A.deliveryArtifacts.zip(c.sys);}catch{blocked=true;}
 return {phase:d.phase,tasks:d.run.tasks.length,auth:d.run.tasks.some(t=>t.id==='T-AUTH-02'),states:[...new Set(d.run.tasks.map(t=>t.status))],results:d.final.results.length,failed:d.final.results.filter(r=>r.status==='failed').length,status:d.final.status,note:document.body.innerText.includes('Sample tour state'),noBlockers:!document.body.innerText.includes('Complete all Build tasks first')&&!document.body.innerText.includes('Approve the test evidence first'),failedVisible:document.querySelector('[data-result-status]')?.value==='failed'&&document.querySelector('[data-result-rows]')?.textContent.includes('Illustrative failure'),readOnly:!approve.ok&&blocked&&before===localStorage.getItem(A.store.key)&&runBefore===JSON.stringify(c.sys.build?.localRun||null)&&finalBefore===JSON.stringify(c.sys.deliveryFinal||null)};
 `,{port:9952});
 for(const r of rs){assert.equal(r.auth,true);assert.ok(r.tasks>=18);assert.equal(r.note,true);assert.equal(r.noBlockers,true);assert.equal(r.readOnly,true);}assert.deepEqual(rs[0].states,['completed','in-progress','not-started']);assert.equal(rs[2].status,'running');assert.equal(rs[3].failed,1);assert.equal(rs[3].failedVisible,true);assert.equal(rs[4].status,'passed');assert.equal(rs[4].failed,0);assert.ok(rs[4].results>=41);
});

test('Explore opens real requirement, case, task, code, result and UAT previews and closes back to the guide',()=>{
 const pages=['T28','T30A','T45','T51','T56EI','T56H'].map(id=>url(id,'full'));
 const rs=browser(pages,`
 const id=A.tour.activeStep().id,before=localStorage.getItem(A.store.key);document.querySelector('[data-action="tour-explore"]').click();for(let i=0;i<120&&!document.querySelector('dialog[open]');i++)await delay(40);let d=document.querySelector('dialog[open]');if(id==='T51')for(let i=0;i<120&&!document.querySelector('[data-editor="monaco"]');i++)await delay(60);await delay(200);
 const content=d?.innerText||'',code=!!document.querySelector('[data-editor="monaco"]'),frame=d?.querySelector('iframe');if(frame)for(let i=0;i<80&&!frame.contentDocument?.querySelector('.jp-product');i++)await delay(50);
 const preview=!!d&&((id==='T28'&&content.includes('Acceptance criteria'))||(id==='T30A'&&content.includes('Expected result'))||(id==='T45'&&content.includes('Libraries and tools'))||(id==='T51'&&code)||(id==='T56EI'&&content.includes('Result'))||(id==='T56H'&&content.includes('Actual results, tester and sign-off remain blank')));
 d.querySelector('[data-action="overlay-maximize"]').click();const maximized=d.classList.contains('is-maximized');d.querySelector('[data-action="close-overlay"]').click();await delay(300);return {id,preview,maximized,returned:!document.querySelector('dialog[open]')&&A.tour.activeStep().id===id,readOnly:before===localStorage.getItem(A.store.key),overflow:document.documentElement.scrollWidth>innerWidth};
 `,{port:9953});
 for(const r of rs)for(const key of ['preview','maximized','returned','readOnly'])assert.equal(r[key],true,r.id+' '+key);assert.ok(rs.every(r=>!r.overflow));
});

test('optional handover previews remain accessible without adding tour stops',()=>{
 const [r]=browser([url('T56H','business')],`
 const before=localStorage.getItem(A.store.key),previews=[];
 for(const kind of ['code','documents','data','evidence','prototype','uat']){
  document.querySelector('[data-action="delivery-artifact-preview"][data-kind="'+kind+'"]').click();
  for(let i=0;i<120&&!document.querySelector('dialog[open]');i++)await delay(40);
  const dialog=document.querySelector('dialog[open]');
  if(kind==='code')for(let i=0;i<100&&!dialog.querySelector('[data-editor="monaco"]');i++)await delay(60);
  const frame=dialog.querySelector('iframe');if(frame)for(let i=0;i<80&&!frame.contentDocument?.querySelector('.jp-product');i++)await delay(50);
  previews.push({kind,content:kind==='code'?!!dialog.querySelector('[data-editor="monaco"]'):kind==='documents'?!!dialog.querySelector('[data-preview-document]'):kind==='data'?!!dialog.querySelector('tbody tr'):kind==='evidence'?!!dialog.querySelector('[data-result-rows] tr'):kind==='prototype'?!!frame.contentDocument?.querySelector('.jp-product'):dialog.innerText.includes('Actual results, tester and sign-off remain blank')});
  dialog.querySelector('[data-action="close-overlay"]').click();await delay(250);
 }
 return {previews,count:A.tour.trackSteps().length,active:A.tour.activeStep().id,readOnly:before===localStorage.getItem(A.store.key)};
 `,{port:9954});
 assert.equal(r.count,12);assert.equal(r.active,'T56H');assert.equal(r.readOnly,true);for(const p of r.previews)assert.equal(p.content,true,p.kind);
});

test('old long-tour links resume in the shortened itinerary with a canonical URL',()=>{
 const results=browser([url('JP-G1','business'),url('T56HP','business'),url('T12I','technical')],`
 const active=A.tour.activeStep(),list=A.tour.trackSteps();return {active:active.id,inTrack:list.some(s=>s.id===active.id),count:list.length,url:new URL(location.href).searchParams.get('tourId'),shown:document.querySelector('.s-tour__ptext').textContent};
 `,{port:9955});
 assert.deepEqual(results.map(r=>r.active),['JP-SCOPE','T56H','T13']);
 assert.deepEqual(results.map(r=>r.count),[12,12,18]);
 for(const r of results){assert.equal(r.inTrack,true);assert.equal(r.url,r.active);assert.match(r.shown,new RegExp('of '+r.count+'$'));}
});
