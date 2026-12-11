/* Run with: node --test dev/audience-navigation.test.js (Chrome or Edge required). */
const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const {spawnSync} = require('node:child_process');
const root = path.resolve(__dirname, '..');
const A = {registry:{}, defineTourSteps(steps){this.registry.tourSteps=steps;}};
vm.runInNewContext(fs.readFileSync(path.join(root,'assets/js/data/tour-steps.js'),'utf8'), {window:{AIAE:A}});
function route(step, track, market='JP') {
  const sys = market==='JP'?'jp-newsletter':'in-lead-nurturing';
  return step.page+'.html?'+new URLSearchParams({...step.params, sys, tsys:sys,
    ws:market==='JP'?'ws-jp-digital-sales':'ws-in-digital-marketing', track, tourId:step.id,
    tour:A.registry.tourSteps.indexOf(step), demo:'1', preview:'1', freeze:'1', u:'1', coach:'0'});
}
function browser(pages, expression, port, width=1440) {
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','1000','--wait','900','--eval',expression,...pages],
    {cwd:root,encoding:'utf8',maxBuffer:40e6,timeout:240000});
  assert.ok(run.stdout.trim(), 'Browser returned no report: '+run.stderr);
  const rows=JSON.parse(run.stdout);
  assert.equal(run.status,0,JSON.stringify(rows.filter(r=>!r.ok)));
  for(const row of rows) assert.equal(row.eval?.evalError,undefined,JSON.stringify(row));
  return rows.map(r=>r.eval);
}
const inspect=`(() => {
  const A=AIAE,c=A.ctx(),visible=el=>el.getClientRects().length>0;
  return {page:c.pageKey,view:c.view,track:A.tour.audience(c),step:A.tour.activeStep()?.id,
    rail:[...new Set([...document.querySelectorAll('.s-rail__sub[data-stage]')].map(e=>e.dataset.stage))],
    tabs:[...document.querySelectorAll('a.s-rail__sub[data-stage]')]
      .filter(e=>{const stage=A.stage(e.dataset.stage);return stage.page===c.pageKey&&stage.views.length>1;})
      .map(e=>new URL(e.href).searchParams.get('view')),
    artifacts:[...new Set([...document.querySelectorAll('.delivery-artifacts [data-kind]')].map(e=>e.dataset.kind))],
    forbidden:[...document.querySelectorAll('a[href]')].filter(visible).filter(e=>{
      const u=new URL(e.href),page=u.pathname.split('/').pop().replace('.html','');
      return u.origin===location.origin&&(A.PAGES[page]||A.stageByPage(page))&&!A.tour.allows(page,Object.fromEntries(u.searchParams),c);
    }).map(e=>e.textContent.trim()),
    screens:[...document.querySelectorAll('[data-action="jp-pick"] option, [data-action="proto-switch-screen"] option')].map(e=>e.value)};
})()`;

test('audience release refreshes the script cache key on every entry page',()=>{
  const loader=fs.readFileSync(path.join(root,'assets/js/load.js'),'utf8');
  const revision=loader.match(/var revision = '([^']+)'/)[1];
  assert.notEqual(revision,'20261126-73','Do not reuse the pre-audience-navigation cache key');
  for(const page of fs.readdirSync(root).filter(name=>name.endsWith('.html'))){
    const html=fs.readFileSync(path.join(root,page),'utf8');
    assert.equal(html.match(/assets\/js\/load\.js\?v=([^"']+)/)?.[1],revision,page);
  }
});

test('Business prototype step shows only its four lifecycle stages with the guide closed',()=>{
  const [r]=browser([route(A.registry.tourSteps.find(s=>s.id==='T40I'),'business')],
    `(() => {AIAE.tour.close(); return ${inspect};})()`,9975);
  assert.equal(r.step,'T40I');
  assert.equal(r.track,'business');
  assert.deepEqual(r.rail,['context','requirements','prototype','test']);
  assert.deepEqual(r.tabs,[]);
  assert.deepEqual(r.forbidden,[]);
});

for (const width of [1440,390]) test('demo launch asks once, then starts the chosen audience ('+width+'px)',()=>{
  const tracks=['full','business','technical','qa'];
  const pages=tracks.map(track=>'index.html?preview=1&choice='+track+'&ws=ws-in-digital-marketing&tsys=in-lead-nurturing');
  const rows=browser(pages,`(async()=>{
    const A=AIAE,delay=ms=>new Promise(r=>setTimeout(r,ms)),track=new URL(location.href).searchParams.get('choice');
    document.querySelector('.s-tour__pill').click();
    const choices=[...document.querySelectorAll('[data-tour-choices] [data-track]')].map(e=>e.dataset.track);
    const before={active:A.tour.activeStep(),panel:!!document.querySelector('.s-tour__panel [data-tour-choices]'),modal:!!document.querySelector('dialog[open]'),controls:!!document.querySelector('.s-tour__foot, #s-tour-chapter'),descriptions:document.querySelectorAll('.s-tour__choice > span').length};
    document.querySelector('.s-tour [data-action="tour-close"]').click();await delay(250);
    const cancelled=!A.tour.activeStep()&&!document.querySelector('.s-tour__panel');
    document.querySelector('.s-tour__pill').click();
    let started;A.nav.go=(page,params)=>{started={page,params};};
    document.querySelector('[data-action="tour-start"][data-track="'+track+'"]').click();await delay(250);
    A.tour.open();
    const walkthrough=!!document.querySelector('.s-tour__panel')&&!document.querySelector('#s-tour-track');
    A.tour.close();A.tour.open();
    return {choices,before,cancelled,started,walkthrough,resumed:!document.querySelector('dialog[open]')&&A.tour.activeStep().id==='T00I'};
  })()`,width===1440?9976:9977,width);
  rows.forEach((r,i)=>{
    assert.deepEqual(r.choices,tracks);assert.deepEqual(r.before,{active:null,panel:true,modal:false,controls:false,descriptions:4});
    assert.equal(r.cancelled,true);assert.equal(r.walkthrough,true);assert.equal(r.resumed,true);
    assert.equal(r.started.page,'index');assert.equal(r.started.params.tourId,'T00I');
    assert.equal(r.started.params.track,tracks[i]);assert.equal(r.started.params.tsys,'in-lead-nurturing');
  });
});

test('finishing a demo makes the next launch ask for a new choice',()=>{
  const [r]=browser([route(A.registry.tourSteps.find(s=>s.id==='T56H'),'business')],`(() => {
    document.querySelector('.s-tour__foot [data-finish="1"]').click();
    const finished=!AIAE.tour.activeStep()&&!AIAE.tour.isOpen();
    document.querySelector('.s-tour__pill').click();
    return {finished,chooser:!!document.querySelector('[data-tour-choices]'),panel:!!document.querySelector('.s-tour__panel')};
  })()`,9978);
  assert.deepEqual(r,{finished:true,chooser:true,panel:true});
});

test('the inline chooser stays expanded and Escape preserves the current walkthrough',()=>{
  const [r]=browser([route(A.registry.tourSteps.find(s=>s.id==='T40I'),'business')],`(() => {
    AIAE.store.get().session.tour.size='mini';
    AIAE.tour.choose();
    const expanded=document.querySelector('#s-tour').dataset.mini==='0';
    const choices=[...document.querySelectorAll('.s-tour__choice')].filter(e=>e.getClientRects().length).length;
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
    const closed=!AIAE.tour.isOpen();AIAE.tour.open();
    return {expanded,choices,closed,step:AIAE.tour.activeStep()?.id,chooser:!!document.querySelector('[data-tour-choices]')};
  })()`,9981);
  assert.deepEqual(r,{expanded:true,choices:4,closed:true,step:'T40I',chooser:false});
});

test('plain index offers every demo despite a saved unfinished tour, while explicit tour links resume',()=>{
  const seeds=[['business','T00I'],['technical','T38II'],['qa','T56H']];
  const pages=seeds.flatMap(([track,id])=>['index.html?seedTrack='+track+'&seedStep='+id,'index.html']);
  pages.push(route(A.registry.tourSteps.find(s=>s.id==='T00I'),'business'));
  pages.push(route(A.registry.tourSteps.find(s=>s.id==='T40I'),'business'));
  const rows=browser(pages,`(() => {
    const A=AIAE,p=A.ctx().params,st=A.store.get();
    if(p.seedTrack){
      if(!st.systems['jp-newsletter'])st.systems['jp-newsletter']=A.model.build(A.registry.systemSeeds['jp-newsletter'],'setup.created',{seed:true});
      Object.assign(st.session.tour,{active:true,open:p.seedTrack==='technical',track:p.seedTrack,stepId:p.seedStep,index:A.registry.tourSteps.findIndex(s=>s.id===p.seedStep)});
      st.systems['jp-newsletter'].name='Saved project survives tour selection';
      A.store.persist();return {seeded:true};
    }
    if(p.tourId)return {active:A.tour.activeStep()?.id,track:A.tour.audience(),rail:[...new Set([...document.querySelectorAll('.s-rail__sub[data-stage]')].map(e=>e.dataset.stage))]};
    const before={label:document.querySelector('.s-tour__pill').textContent.trim(),active:A.tour.activeStep(),panel:!!document.querySelector('.s-tour__panel'),name:st.systems['jp-newsletter'].name};
    document.querySelector('.s-tour__pill').click();
    return {...before,choices:[...document.querySelectorAll('[data-tour-choices] [data-track]')].map(e=>e.dataset.track)};
  })()`,9980);
  for(const i of [1,3,5])assert.deepEqual(rows[i],{label:'Demo Tour',active:null,panel:false,name:'Saved project survives tour selection',choices:['full','business','technical','qa']});
  assert.equal(rows[6].active,'T00I');assert.equal(rows[6].track,'business');
  assert.equal(rows[7].active,'T40I');assert.deepEqual(rows[7].rail,['context','requirements','prototype','test']);
});

test('every downstream handoff waits for its own signoff in both markets',()=>{
  const cases=[];
  for(const market of ['JP','IN'])for(const track of ['business','technical','qa'])for(const step of A.tourStepsFor(track,market))if(step.afterApproval){
    const list=A.tourStepsFor(track,market),review=list[list.indexOf(step)-1];
    assert.equal(review.id,step.approvalStep,step.id+' must follow its signoff screen');
    for(const control of ['tour','page'])cases.push({step,review,track,market,control});
  }
  const rows=browser(cases.map(c=>route(c.review,c.track,c.market)+'&approvalControl='+c.control),`(async()=>{
    const A=AIAE,list=A.tour.trackSteps(),review=list.find(s=>s.id===A.tour.activeStep().id),handoff=list[list.indexOf(review)+1];
    const before=localStorage.getItem(A.store.key),calls=[],events=[],original=A.ui.advanceAfterApproval;
    A.ui.advanceAfterApproval=(ctx,gate)=>{events.push(gate);return original(ctx,gate);};
    A.nav.go=(page,params)=>calls.push({page,params});
    const action=document.querySelector('main [data-action="'+handoff.approvalAction+'"]'),button=document.querySelector('.s-tour__foot [data-action="tour-next"]');
    const beforeState={popup:!!document.querySelector('[data-tour="team-handoff"]'),disabled:action?.disabled,action:!!action,label:button.textContent.trim(),gate:A.ctx().sys.gates[handoff.afterApproval].status};
    const target=document.querySelector(A.tour.activeStep().highlight);
    beforeState.highlighted=!!target&&target.contains(action);
    (new URL(location.href).searchParams.get('approvalControl')==='tour'?button:action)?.click();
    for(let i=0;i<40&&!calls.length;i++)await new Promise(r=>setTimeout(r,50));
    return {beforeState,events,calls,readOnly:before===localStorage.getItem(A.store.key)};
  })()`,9891);
  rows.forEach((r,i)=>{const c=cases[i];assert.equal(r.beforeState.popup,false,c.step.id);assert.equal(r.beforeState.highlighted,true,c.step.id);assert.equal(r.beforeState.action,true,c.step.id);assert.equal(r.beforeState.disabled,false,c.step.id);assert.notEqual(r.beforeState.gate,'approved',c.step.id);assert.equal(r.beforeState.label,'Next');assert.deepEqual(r.events,[c.step.afterApproval],c.step.id);assert.equal(r.calls.length,1,c.step.id);assert.equal(r.calls[0].params.tourId,c.step.id);assert.equal(r.calls[0].params.at,c.step.params.at);assert.equal(r.readOnly,true);});
  const unique=cases.filter(c=>c.control==='tour');
  const approved=browser(unique.map(c=>route(c.step,c.track,c.market)),`(()=>{const A=AIAE,s=A.tour.trackSteps().find(s=>s.id===A.tour.activeStep()?.id);return {id:s?.id,popup:!!document.querySelector('dialog[open] [data-tour="team-handoff"]'),gate:s?.afterApproval&&A.ctx().sys.gates[s.afterApproval].status,approve:!!document.querySelector('main [data-action="'+s?.approvalAction+'"]')};})()`,9892);
  approved.forEach((r,i)=>{assert.equal(r.id,unique[i].step.id);assert.equal(r.popup,true,r.id);assert.equal(r.gate,'approved',r.id);assert.equal(r.approve,false,r.id);});
  const stale=browser(unique.map(c=>route({...c.step,params:{...c.step.params,at:c.review.params.at}},c.track,c.market)),`(async()=>{
    for(let i=0;i<60&&(!window.AIAE?.booted||AIAE.tour.activeStep()?.id?.startsWith('TEAM-'));i++)await new Promise(r=>setTimeout(r,50));
    return {id:AIAE.tour.activeStep()?.id,popup:!!document.querySelector('[data-tour="team-handoff"]')};
  })()`,9896);
  stale.forEach((r,i)=>{assert.equal(r.id,unique[i].review.id);assert.equal(r.popup,false,r.id);});
});

test('Business design handoff follows an explicit requirements demo approval',()=>{
  const review=A.registry.tourSteps.find(s=>s.id==='T28');
  const pages=['JP','IN'].flatMap(market=>['tour','page'].map(control=>route(review,'business',market)+'&approvalControl='+control));
  const rows=browser(pages,`(async()=>{
    const A=AIAE,before=localStorage.getItem(A.store.key),calls=[],events=[];
    A.nav.go=(page,params)=>{events.push('navigate');calls.push({page,params});};
    const original=A.actions['signoff-approve'];
    A.actions['signoff-approve']=function(c,el){events.push('approve');return original(c,el);};
    const button=document.querySelector('.s-tour__foot [data-action="tour-next"]');
    const label=button.textContent.trim(),draft=A.ctx().sys.gates.requirements.status!=='approved';
    await new Promise(r=>setTimeout(r,600));
    const premature=!!document.querySelector('[data-tour="team-handoff"]')||calls.length>0;
    (new URL(location.href).searchParams.get('approvalControl')==='tour'?button:document.querySelector('main [data-action="signoff-approve"]')).click();
    for(let i=0;i<60&&!calls.length;i++)await new Promise(r=>setTimeout(r,50));
    return {label,draft,premature,events,calls,readOnly:before===localStorage.getItem(A.store.key)};
  })()`,9994);
  rows.forEach(r=>{
    assert.equal(r.label,'Next');assert.equal(r.draft,true);assert.equal(r.premature,false);
    assert.deepEqual(r.events,['approve','navigate']);assert.equal(r.calls.length,1);
    assert.equal(r.calls[0].params.tourId,'TEAM-BUSINESS-DESIGN');assert.equal(r.calls[0].params.at,'requirements.approved');assert.equal(r.readOnly,true);
  });
  const handoff=A.registry.tourSteps.find(s=>s.id==='TEAM-BUSINESS-DESIGN');
  const approved=browser(['JP','IN'].map(market=>route(handoff,'business',market)),`(()=>({
    popup:!!document.querySelector('dialog[open] [data-tour="team-handoff"]'),
    gate:AIAE.ctx().sys.gates.requirements.status,
    header:[...document.querySelectorAll('main .c-status')].map(el=>el.textContent).join(' '),
    decision:document.querySelector('[data-tour="decision-bar"]').textContent,
    approveButtons:document.querySelectorAll('main [data-action="signoff-approve"]').length
  }))()`,9995);
  approved.forEach(r=>{assert.equal(r.popup,true);assert.equal(r.gate,'approved');assert.ok(r.header.includes('Approved'));assert.ok(r.decision.includes('Approved'));assert.equal(r.approveButtons,0);});
  const [stale]=browser([route(handoff,'business').replace('at=requirements.approved','at=requirements.review')],`(async()=>{
    for(let i=0;i<60&&AIAE.tour.activeStep()?.id!=='T28';i++)await new Promise(r=>setTimeout(r,50));
    return {id:AIAE.tour.activeStep()?.id,popup:!!document.querySelector('[data-tour="team-handoff"]'),gate:AIAE.ctx().sys.gates.requirements.status};
  })()`,9998);
  assert.equal(stale.id,'T28');assert.equal(stale.popup,false);assert.notEqual(stale.gate,'approved');
});

for(const width of [1440,390])test('team handoff popups list all stages and can pause and reopen ('+width+'px)',()=>{
  const cases=[];
  for(const market of ['JP','IN'])for(const track of ['business','technical','qa']){
    A.tourStepsFor(track,market).forEach(step=>{if(step.handoff)cases.push({step,track,market});});
  }
  const rows=browser(cases.map(c=>route(c.step,c.track,c.market)),`(async () => {
    const A=AIAE,c=A.ctx(),id=A.tour.activeStep().id,before=localStorage.getItem(A.store.key);
    const host=document.querySelector('dialog[open] [data-tour="team-handoff"]');
    const bars=[...host.querySelectorAll('[role="progressbar"]')].map(e=>({label:e.getAttribute('aria-label'),text:e.getAttribute('aria-valuetext'),value:Number(e.getAttribute('aria-valuenow'))}));
    const calls=[];A.nav.go=(page,params)=>calls.push({page,params});
    host.closest('dialog').querySelector('.c-overlay__close').click();
    await new Promise(r=>setTimeout(r,250));
    const paused=!A.tour.isOpen()&&!document.querySelector('dialog[open] [data-tour="team-handoff"]');
    A.tour.open();
    const reopened=[...document.querySelectorAll('dialog[open] [data-tour="team-handoff"] [role="progressbar"]')].map(e=>Number(e.getAttribute('aria-valuenow')));
    A.tour.close();
    return {id,bars,paused,reopened,calls,readOnly:A.preview&&before===localStorage.getItem(A.store.key),
      panelHidden:!document.querySelector('.s-tour__panel'),spotHidden:document.querySelector('.s-tour-spot').hidden,
      rail:[...new Set([...document.querySelectorAll('.s-rail__sub[data-stage]')].map(e=>e.dataset.stage))]};
  })()`,width===1440?9984:9985,width);
  rows.forEach((r,i)=>{
    const c=cases[i];assert.equal(r.id,c.step.id);assert.equal(r.bars.length,c.step.work.length);
    r.bars.forEach((bar,j)=>{assert.equal(bar.label,c.step.work[j].label);assert.ok(bar.text.includes(c.step.work[j].team+' and AIAE'));assert.ok(bar.value>=0&&bar.value<=100);if(j)assert.equal(bar.value,0);});
    assert.deepEqual(r.reopened,Array(c.step.work.length).fill(0));assert.deepEqual(r.calls,[]);
    for(const key of ['readOnly','paused','panelHidden','spotHidden'])assert.equal(r[key],true,c.step.id+' '+key);
    if(c.track==='business'&&r.rail.length)assert.deepEqual(r.rail,['context','requirements','prototype','test']);
  });
  assert.equal(A.tourStepsFor('full','JP').some(s=>s.handoff),false);
});

for(const width of [1440,390])test('handoff bars finish sequentially and advance once to the next owned stage ('+width+'px)',()=>{
  const cases=[{id:'TEAM-BUSINESS-DESIGN',market:'JP'},{id:'TEAM-BUSINESS-DELIVERY',market:'IN'}].map(c=>{
    const list=A.tourStepsFor('business',c.market),step=list.find(s=>s.id===c.id);
    return {...c,step,next:list[list.indexOf(step)+1].id};
  });
  const rows=browser(cases.map(c=>route(c.step,'business',c.market)),`(async () => {
    const A=AIAE,before=localStorage.getItem(A.store.key),calls=[];A.nav.go=(page,params)=>calls.push({page,params});
    A.tour.close();await new Promise(r=>setTimeout(r,250));A.tour.open();
    const host=document.querySelector('dialog[open] [data-tour="team-handoff"]'),bars=[...host.querySelectorAll('[role="progressbar"]')];
    const samples=[],started=performance.now();
    while(!calls.length&&performance.now()-started<12000){samples.push(bars.map(e=>Number(e.getAttribute('aria-valuenow'))));await new Promise(r=>setTimeout(r,50));}
    await new Promise(r=>setTimeout(r,300));
    return {samples,calls,closed:!host.isConnected,readOnly:before===localStorage.getItem(A.store.key)};
  })()`,width===1440?9986:9987,width);
  rows.forEach((r,i)=>{
    const c=cases[i],count=c.step.work.length;
    assert.deepEqual(r.samples[0],Array(count).fill(0));assert.deepEqual(r.samples.at(-1),Array(count).fill(100));
    r.samples.forEach((values,n)=>values.forEach((value,j)=>{assert.ok(value>=0&&value<=100);if(n)assert.ok(value>=r.samples[n-1][j]);if(value>0&&j)assert.equal(values[j-1],100);}));
    for(let j=0;j<count;j++)assert.ok(r.samples.some(values=>values[j]>0&&values[j]<100),'stage '+j+' animates');
    assert.equal(r.calls.length,1);assert.equal(r.calls[0].params.tourId,c.next);assert.equal(r.calls[0].params.track,'business');
    assert.equal(r.calls[0].params.sys,c.market==='JP'?'jp-newsletter':'in-lead-nurturing');
    assert.equal(r.closed,true);assert.equal(r.readOnly,true);
  });
});

test('pausing a handoff prevents later automatic navigation',()=>{
  const step=A.tourStepsFor('business','JP').find(s=>s.id==='TEAM-BUSINESS-SETUP');
  const [r]=browser([route(step,'business')],`(async()=>{
    const A=AIAE,calls=[];A.nav.go=(page,params)=>calls.push({page,params});
    document.querySelector('dialog[open] [data-action="overlay-resolve"]').click();
    await new Promise(r=>setTimeout(r,3300));
    return {calls,open:A.tour.isOpen(),id:A.tour.activeStep().id};
  })()`,9988);
  assert.deepEqual(r.calls,[]);assert.equal(r.open,false);assert.equal(r.id,step.id);
});

test('every owner tour stop opens with only owned navigation in both markets',()=>{
  const cases=[];
  for(const market of ['JP','IN']) for(const track of ['business','technical','qa'])
    for(const step of A.tourStepsFor(track,market)) cases.push({step,track,market});
  const results=browser(cases.map(c=>route(c.step,c.track,c.market)),inspect,9970);
  results.forEach((r,i)=>{
    const c=cases[i];
    assert.equal(r.page,c.step.page,JSON.stringify({c,r}));
    assert.equal(r.step,c.step.id,JSON.stringify({c,r}));
    assert.equal(r.track,c.track);
    assert.deepEqual(r.forbidden,[]);
    if(c.track==='business'&&r.rail.length) assert.deepEqual(r.rail,['context','requirements','prototype','test']);
    if(c.track==='qa'&&r.page==='data') assert.deepEqual(r.tabs,['flow','model']);
    if(c.track==='business'&&r.page==='test') assert.deepEqual(r.artifacts,['documents','prototype','uat']);
    if(c.track==='qa'&&r.page==='test'&&r.view==='handover') assert.deepEqual(r.artifacts,['data','evidence','prototype','uat']);
    if(c.market==='JP'&&c.track==='technical'&&r.page==='prototype') assert.deepEqual(r.screens,['agents']);
  });
});

test('direct links, closed guides, full-tour restoration and mobile navigation retain ownership',()=>{
  const pages=[
    'build.html?sys=jp-newsletter&view=build&track=business&preview=1&at=build.review&freeze=1',
    'data.html?sys=in-lead-nurturing&view=sources&track=qa&preview=1&at=data.model&freeze=1',
    route(A.registry.tourSteps.find(s=>s.id==='T56H'),'business'),
    route(A.registry.tourSteps.find(s=>s.id==='T56H'),'full'),
    route(A.registry.tourSteps.find(s=>s.id==='T35I'),'qa')
  ];
  const rows=browser(pages,`(() => {AIAE.tour.close(); return ${inspect};})()`,9971,390);
  assert.equal(rows[0].page,'context');
  assert.equal(rows[0].track,'business');
  assert.equal(rows[1].page,'data');
  assert.equal(rows[1].view,'flow');
  assert.deepEqual(rows[2].artifacts,['documents','prototype','uat']);
  assert.equal(rows[3].artifacts.length,6);
  assert.ok(rows[3].rail.includes('build'));
  for(const row of rows) assert.deepEqual(row.forbidden,[]);
});

test('switching audience refreshes an inactive guide and its embedded preview',()=>{
  const [r]=browser([route(A.registry.tourSteps.find(s=>s.id==='T56H'),'business')],`(async()=>{
    const A=AIAE,delay=ms=>new Promise(r=>setTimeout(r,ms));
    A.store.get().session.tour.active=false;
    A.tour.setTrack('full');
    const full=[...document.querySelectorAll('.delivery-artifacts [data-kind]')].map(e=>e.dataset.kind);
    A.tour.setTrack('qa');
    const qa=[...document.querySelectorAll('.delivery-artifacts [data-kind]')].map(e=>e.dataset.kind);
    document.querySelector('[data-action="delivery-artifact-preview"][data-kind="prototype"]').click();
    const frame=document.querySelector('dialog iframe');
    for(let i=0;i<100&&!frame?.contentDocument?.querySelector('.jp-product');i++)await delay(80);
    const screens=[...frame.contentDocument.querySelectorAll('[data-action="jp-pick"] option')].map(e=>e.value);
    document.querySelector('dialog [data-action="close-overlay"]').click();
    const menu=document.querySelector('[data-action="shell-sys-menu"]');menu.click();
    const unwanted=[...document.querySelectorAll('.c-menu a[href]')].filter(e=>e.getClientRects().length&&/settings/.test(new URL(e.href).searchParams.get('view')||'')).length;
    return {full,qa,screens,track:new URL(frame.src).searchParams.get('track'),unwanted};
  })()`,9972);
  assert.equal(r.full.length,6);
  assert.deepEqual(r.qa,['data','evidence','prototype','uat']);
  assert.deepEqual(r.screens,['consent','applications','scope']);
  assert.equal(r.track,'qa');
  assert.equal(r.unwanted,0);
});
