/* Four audience tracks share one catalog; walkthrough state never becomes saved execution evidence. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),A={registry:{},defineTourSteps(s){this.registry.tourSteps=s;}};
vm.runInNewContext(fs.readFileSync(path.join(root,'assets/js/data/tour-steps.js'),'utf8'),{window:{AIAE:A}});
const catalog=A.registry.tourSteps,tracks=['full','business','technical','qa'];
function url(id,track='full',market='JP'){const s=catalog.find(s=>s.id===id),sys=market==='JP'?'jp-newsletter':'in-lead-nurturing',ws=market==='JP'?'ws-jp-digital-sales':'ws-in-digital-marketing';return s.page+'.html?'+new URLSearchParams({...s.params,sys,tsys:sys,ws,tourId:s.id,tour:String(catalog.indexOf(s)),track,demo:'1',preview:'1',freeze:'1',u:'1',coach:'0'});}
function browser(pages,body,{port,width=1440}={}){const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','1000','--wait','700','--eval','(async()=>{const delay=ms=>new Promise(r=>setTimeout(r,ms));const ready=()=>window.AIAE?.booted&&new URL(location.href).searchParams.get("tourId")===window.AIAE.tour?.activeStep()?.id;for(let i=0;i<200&&!ready();i++)await delay(50);if(!ready())throw new Error("Tour did not finish loading its canonical route");const A=AIAE,c=A.ctx();'+body+'})()',...pages],{cwd:root,encoding:'utf8',maxBuffer:40e6,timeout:150000});assert.equal(run.status,0,run.stdout.slice(-6000)+run.stderr);return JSON.parse(run.stdout).map(r=>{assert.deepEqual(r.errors,[]);assert.equal(r.eval?.evalError,undefined,JSON.stringify({page:r.page,eval:r.eval}));return r.eval;});}

test('four stakeholder tracks cover the lifecycle and Full demo uses an interactive preview',()=>{
 assert.deepEqual(Array.from(A.tourTracks,t=>t.key),tracks);
 const targets={full:27,business:12,technical:19,qa:16};
 for(const market of ['JP','IN'])for(const track of tracks){const steps=A.tourStepsFor(track,market);assert.equal(steps[0].id,'T00I');assert.equal(steps.at(-1).id,'T56H');assert.ok(steps.every(s=>s.track.includes(track)&&(!s.markets||s.markets.includes(market))));assert.equal(new Set(steps.map(s=>s.title)).size,steps.length);assert.equal(new Set(steps.map(s=>s.id)).size,steps.length);for(const s of steps)assert.ok(s.narration.length>=60,s.id);assert.ok(steps.every(s=>s.page!=='prototype'),track+' has a guided application screen');for(const page of ['requirements','test'])assert.ok(steps.some(s=>s.page===page),track+' '+page);if(track!=='full')assert.ok(steps.length<A.tourStepsFor('full',market).length);assert.equal(steps.length,targets[track],track+' '+market);}
 const jp=A.tourStepsFor('full','JP');
 for(const market of ['JP','IN']) {
  const full=A.tourStepsFor('full',market);
  assert.equal(full.length,27);
  assert.deepEqual(Array.from(full.slice(16,20),s=>s.id),['T40I','T43C','T43E','T52BI']);
 }
 const required={business:['T07I','T77I','T22','T28','T40I','T43C','T43E','T56H'],technical:['T11I','T13','T28','T31','T32','T34','T35I','T38II','T43BI','TEAM-TECHNICAL-REVIEW','T52BI','T45','T48','T51','T53I','T56EI','T56H'],qa:['T77I','T28','T34','T35I','T30A','T40I','T43C','T52BI','T48T','T55','T56EI','T56H']};
 for(const [track,ids] of Object.entries(required)){const actual=A.tourStepsFor(track,'JP');for(const id of ids)assert.ok(actual.some(s=>s.id===id),track+' '+id);}
 assert.ok(!A.tourStepsFor('business','JP').some(s=>['data','design','plan','build'].includes(s.page)));
 assert.ok(!A.tourStepsFor('qa','JP').some(s=>s.id==='T11I'||s.id==='T51'));
 assert.deepEqual(A.tourStepsFor('__proto__','JP').map(s=>s.id),jp.map(s=>s.id));
 assert.ok(catalog.some(s=>s.referenceOnly&&s.id==='JP-G1')); // Individual gates remain available as optional screen references.
 assert.ok(catalog.filter(s=>s.page==='design').every(s=>['infra','ai'].includes(s.params.kind)));assert.ok(!catalog.some(s=>['mapping-buildability','mapping-inspector','mapping-list','data-flow-contracts','protection','it-ticket-content'].includes(s.highlight)));
 for(const kind of ['code','documents','data','evidence','prototype','uat'])assert.ok(catalog.some(s=>s.highlight==='handover-'+kind));
});

for(const width of [1440,390])test('audience selection, chapter jumps, Back and restart preserve track and project ('+width+'px)',()=>{
 const results=browser([url('T38II','technical'),url('T40I','qa'),url('T00I','business')],`
 const noDropdown=!document.querySelector('#s-tour-track'),track=A.store.get().session.tour.track,list=A.tour.trackSteps(),index=list.findIndex(s=>s.id===A.tour.activeStep()?.id),chapters=[...document.querySelectorAll('#s-tour-chapter option')].map(e=>e.textContent),shown=document.querySelector('.s-tour__ptext').textContent;
 const original={...A.store.get().session.tour};const calls=[];A.nav.go=(page,params)=>calls.push({page,params});
 document.querySelector('[data-action="tour-next"]').click();const next=calls.at(-1);
 const back=document.querySelector('[data-action="tour-prev"]');if(back)back.click();else A.tour.prev();const previous=calls.at(-1);
 A.tour.restart();const restarted=calls.at(-1);Object.assign(A.store.get().session.tour,original);
 document.querySelector('[data-action="tour-menu"]').click();document.querySelector('[data-action="tour-choose"]').click();const choices=[...document.querySelectorAll('[data-tour-choices] [data-track]')].map(e=>e.dataset.track);document.querySelector('[data-action="tour-start"][data-track="qa"]').click();const switched=calls.at(-1);
 return {choices,noDropdown,track,step:A.tour.activeStep()?.id,shown,expected:index+1+'',length:list.length,next,previous,restarted,switched,chapters,overflow:document.documentElement.scrollWidth>innerWidth};
 `,{port:width===1440?9880:9881,width});
 for(const r of results){assert.deepEqual(r.choices,tracks);assert.equal(r.noDropdown,true);assert.equal(r.shown,'Step '+r.expected+' of '+r.length);assert.equal(r.overflow,false);assert.equal(r.next.params.sys||r.next.params.tsys,'jp-newsletter');assert.equal(r.next.params.track,r.track);assert.equal(r.restarted.params.tourId,'T00I');assert.equal(r.restarted.params.track,r.track);assert.equal(r.switched.params.track,'qa');assert.equal(r.switched.params.sys||r.switched.params.tsys,'jp-newsletter');assert.ok(r.chapters.length>5);}
 assert.equal(results[0].switched.params.tourId,'T00I');assert.equal(results[1].track,'qa');assert.equal(results[2].track,'business');
});

test('sample snapshots include authentication, populated evidence and an honest failure state without saved execution',()=>{
 const rs=browser([url('T48','full'),url('T51','technical'),url('T53I','full'),url('T55','qa'),url('T56EI','full'),url('T56H','business')],`
 const d=A.deliveryBuild.sample(c.sys),before=localStorage.getItem(A.store.key),runBefore=JSON.stringify(c.sys.build?.localRun||null),finalBefore=JSON.stringify(c.sys.deliveryFinal||null);const approve=await A.deliveryBuild.final(c.sys);let blocked=false;try{await A.deliveryArtifacts.zip(c.sys);}catch{blocked=true;}
 return {phase:d.phase,tasks:d.run.tasks.length,auth:d.run.tasks.some(t=>t.id==='T-AUTH-02'),states:[...new Set(d.run.tasks.map(t=>t.status))],results:d.final.results.length,failed:d.final.results.filter(r=>r.status==='failed').length,status:d.final.status,note:document.body.innerText.includes('Sample tour state'),noBlockers:!document.body.innerText.includes('Complete all Build tasks first')&&!document.body.innerText.includes('Approve the test evidence first'),failedVisible:document.querySelector('[data-result-status]')?.value==='failed'&&document.querySelector('[data-result-rows]')?.textContent.includes('Illustrative failure'),readOnly:!approve.ok&&blocked&&before===localStorage.getItem(A.store.key)&&runBefore===JSON.stringify(c.sys.build?.localRun||null)&&finalBefore===JSON.stringify(c.sys.deliveryFinal||null)};
 `,{port:9882});
 for(const r of rs){assert.equal(r.auth,true);assert.ok(r.tasks>=18);assert.equal(r.note,true);assert.equal(r.noBlockers,true);assert.equal(r.readOnly,true);}assert.deepEqual(rs[0].states,['completed','in-progress','not-started']);assert.equal(rs[2].status,'running');assert.equal(rs[3].failed,1);assert.equal(rs[3].failedVisible,true);assert.equal(rs[4].status,'passed');assert.equal(rs[4].failed,0);assert.ok(rs[4].results>=41);
});

test('Explore opens real requirement, case, task, code, result and UAT previews and closes back to the guide',()=>{
 const pages=['T28','T30A','T45','T51','T56EI','T56H'].map(id=>url(id,'full'));
 const rs=browser(pages,`
 const id=A.tour.activeStep().id,before=localStorage.getItem(A.store.key);document.querySelector('[data-action="tour-explore"]').click();for(let i=0;i<120&&!document.querySelector('dialog[open]');i++)await delay(40);let d=document.querySelector('dialog[open]');if(id==='T51')for(let i=0;i<120&&!document.querySelector('[data-editor="monaco"]');i++)await delay(60);await delay(200);
 const content=d?.innerText||'',code=!!document.querySelector('[data-editor="monaco"]'),frame=d?.querySelector('iframe');if(frame)for(let i=0;i<80&&!frame.contentDocument?.querySelector('.jp-product');i++)await delay(50);
 const preview=!!d&&((id==='T28'&&content.includes('Acceptance criteria'))||(id==='T30A'&&content.includes('Expected result'))||(id==='T45'&&content.includes('Libraries and tools'))||(id==='T51'&&code)||(id==='T56EI'&&content.includes('Result'))||(id==='T56H'&&content.includes('Actual results, tester and sign-off remain blank')));
 d.querySelector('[data-action="overlay-maximize"]').click();const maximized=d.classList.contains('is-maximized');d.querySelector('[data-action="close-overlay"]').click();await delay(300);return {id,preview,maximized,returned:!document.querySelector('dialog[open]')&&A.tour.activeStep().id===id,readOnly:before===localStorage.getItem(A.store.key),overflow:document.documentElement.scrollWidth>innerWidth};
 `,{port:9883});
 for(const r of rs)for(const key of ['preview','maximized','returned','readOnly'])assert.equal(r[key],true,r.id+' '+key);assert.ok(rs.every(r=>!r.overflow));
});

test('full tour keeps every optional handover preview without adding tour stops',()=>{
 const [r]=browser([url('T56H','full')],`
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
 `,{port:9884});
 assert.equal(r.count,27);assert.equal(r.active,'T56H');assert.equal(r.readOnly,true);for(const p of r.previews)assert.equal(p.content,true,p.kind);
});

test('old long-tour links resume in the shortened itinerary with a canonical URL',()=>{
 const results=browser([url('JP-G1','business'),url('T56HP','business'),url('T12I','technical'),url('JP-DASHBOARD','full'),url('IN-APP-4','qa','IN'),url('JP-AGENTS','technical')],`
 const active=A.tour.activeStep(),list=A.tour.trackSteps();return {active:active.id,inTrack:list.some(s=>s.id===active.id),count:list.length,url:new URL(location.href).searchParams.get('tourId'),shown:document.querySelector('.s-tour__ptext').textContent};
 `,{port:9885});
 assert.deepEqual(results.map(r=>r.active),['T40I','T56H','T13','T40I','T40I','T52BI']);
 assert.deepEqual(results.map(r=>r.count),[12,12,19,27,16,19]);
 for(const r of results){assert.equal(r.inTrack,true);assert.equal(r.url,r.active);assert.match(r.shown,new RegExp('of '+r.count+'$'));}
});

for(const width of [1440,390])test('prototype change-request tour reuses AIAE chat without changing saved work ('+width+'px)',()=>{
 const cases=['JP','IN'].flatMap(market=>['full','business','qa'].map(track=>({market,track})));
 const rows=browser(cases.map(c=>url('T43C',c.track,c.market)),`
 const before=localStorage.getItem(A.store.key),gates=JSON.stringify(c.sys.gates),threads=JSON.stringify(c.sys.threads);
 const list=A.tour.trackSteps(),next=list[list.findIndex(s=>s.id==='T43C')+1].id;
 const host=document.querySelector('[data-tour="request-sheet"]'),link=host.querySelector('.s-ask__document'),linked=new URL(link.href);
 const initial={version:document.querySelector('.wf-card-head h2').textContent.match(/v(\\d+)/)[1],id:A.tour.activeStep().id,mode:A.shell.isRequestChanges(),title:link.textContent,sys:linked.searchParams.get('sys'),page:linked.pathname.split('/').pop(),target:A.tour.activeTarget().found};
 const controls=[host.querySelector('[name="message"]'),document.querySelector('.s-tour__foot [data-action="tour-next"]')];
 initial.interactive=controls.every(el=>{const r=el.getBoundingClientRect();return el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));});
 const demoMessages=[...host.querySelectorAll('[data-msg^="prototype-"]')].map(el=>el.dataset.msg);
 const comparisons=[];
 for(const title of ['Original lead list','Revised lead list · Sample']){
  const button=[...document.querySelectorAll('#s-ask [data-action="wf-prototype-expand"]')].find(el=>el.dataset.title===title);
  button.scrollIntoView({block:'center'});
  button.click();
  const dialog=[...document.querySelectorAll('dialog[open]')].find(el=>el.querySelector('.c-overlay__title')?.textContent===title);
  const frame=dialog.querySelector('iframe');
  for(let i=0;i<100&&!frame.contentDocument?.querySelector('.jp-lead-card,.pp-leadrow');i++)await delay(50);
  const doc=frame.contentDocument;
  const lead=doc.querySelector('.jp-lead-card,.pp-leadrow'),reminder=doc.querySelector('[data-sample-revision]');
  comparisons.push({lead:!!lead,reminder:reminder?.textContent,above:!!(reminder&&lead&&reminder.compareDocumentPosition(lead)&4),noTour:!doc.querySelector('.s-tour')});
  dialog.querySelector('[data-action="close-overlay"]').click();
  for(let i=0;i<30&&dialog.isConnected;i++)await delay(30);
 }
 const message='Show consent status beside each lead.';
 const input=document.querySelector('#s-ask [name="message"]');input.value=message;input.dispatchEvent(new Event('input',{bubbles:true}));input.closest('form').requestSubmit();await delay(150);
 const sent=document.querySelector('[data-tour="request-sheet"]').textContent;
 document.querySelector('[data-action="shell-close-ask"]').click();A.tour.close();A.tour.open();await delay(150);
 const reopened=!!document.querySelector('[data-tour="request-sheet"]'),calls=[];A.nav.go=(page,params)=>calls.push({page,params});A.tour.next();
 return {initial,reopened,sent,call:calls[0],next,demoMessages,comparisons,unchanged:before===localStorage.getItem(A.store.key)&&gates===JSON.stringify(c.sys.gates)&&threads===JSON.stringify(c.sys.threads)};
 `,{port:width===1440?9850:9851,width});
 rows.forEach((r,i)=>{assert.equal(r.initial.id,'T43C');assert.equal(r.initial.mode,true);assert.equal(r.initial.target,true);assert.ok(r.initial.title.includes('Interactive prototype'));assert.ok(r.initial.title.includes('Version '+r.initial.version));assert.equal(r.initial.interactive,true);assert.equal(r.initial.page,'interactive-prototype.html');assert.equal(r.initial.sys,cases[i].market==='JP'?'jp-newsletter':'in-lead-nurturing');assert.ok(r.sent.includes('Show consent status beside each lead.'));assert.ok(r.sent.includes('Your change request is recorded'));assert.equal(r.reopened,true);assert.equal(r.unchanged,true);assert.equal(r.call.params.tourId,r.next);assert.equal(r.next,cases[i].track==='qa'?'T52BI':'T43E');});
 for (const row of rows) {
  assert.deepEqual(row.demoMessages,['prototype-request','prototype-question','prototype-feedback','prototype-revision']);
  assert.deepEqual(row.comparisons,[{lead:true,above:false,noTour:true},{lead:true,reminder:'Check contact permission before reaching out to a lead.',above:true,noTour:true}]);
 }
 assert.equal(A.tourStepsFor('technical','JP').some(s=>s.id==='T43C'),false);
});
