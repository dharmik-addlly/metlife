const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {chromium}=require('../docs/aiae/india_prototype/node_modules/playwright-core');
const suite=path.resolve(__dirname,'../docs/aiae/blueprint/Four_Document_Suite_V0.1');
const external='/Users/sahilsingh/Documents/AIAE_master_signoff_document';
const output='/tmp/aiae-deployment-plan';
const documents={repository:path.join(suite,'AIAE_Master_Sign_Off.html'),reviewed:path.join(external,'AIAE_Master_Sign_Off.html'),brd:path.join(suite,'02_AIAE_Business_Requirements.html'),tdd:path.join(suite,'04_AIAE_Technical_Details.html')};
const scenarios=[
 {key:'A',start:'2026-11-16',platformStart:'2026-11-23',platformEnd:'2026-12-04',buildEnd:'2026-12-25',deployStart:'2026-12-28',deployEnd:'2026-12-30',verifyStart:'2026-12-31',handover:'2027-01-01'},
 {key:'B',start:'2026-11-23',platformStart:'2026-11-30',platformEnd:'2026-12-11',buildEnd:'2027-01-01',deployStart:'2027-01-04',deployEnd:'2027-01-06',verifyStart:'2027-01-07',handover:'2027-01-08'},
];
const dependencies=[
 {id:'DEP-01',name:'ARB approval',contact:'Calvin · ARB coordination. ARB makes the approval decision.',evidence:'Record the ARB decision reference, date and applicable conditions.',date:'start',gate:'Development start; services and access'},
 {id:'DEP-02',name:'PostgreSQL and resource access',contact:'Bhagath Irukulla · regional enablement. Database/service owner to be named.',evidence:'Verify the PostgreSQL connection and permitted/denied access.',date:'platformStart',gate:'Platform foundation; DPL-01'},
 {id:'DEP-03',name:'Development-environment provisioning',contact:'Bhagath Irukulla · regional enablement. Provisioning owner to be named.',evidence:'Required resources, identities, permissions and deployment route are available and checked.',date:'platformStart',gate:'Services and access; DPL-01'},
 {id:'DEP-04',name:'Development hosting readiness',contact:'Bhagath Irukulla · regional enablement. Hosting/platform owner to be named.',evidence:'The development installation starts successfully and passes readiness checks.',date:'platformEnd',gate:'Platform foundation complete; DPL-02'},
 {id:'DEP-05',name:'MetIQ access for LLM calls',contact:'Calvin · MetIQ coordination. MetIQ service owner to be named.',evidence:'Provide the approved endpoint, model/deployment route, authentication, permissions and quota. Check success, denied access, timeout and unavailable-service handling.',date:'platformStart',gate:'Platform foundation; requirements-to-code; DPL-01'},
];
const prefix='html body #document:not(#er1):not(#er2):not(#er3):not(#er4):not(#er5):not(#er6):not(#er7):not(#er8):not(#gantt-override):not(#clarity-override):not(#deployment-override):not(#deployment-a):not(#deployment-b):not(#deployment-c)';
const css=`
@page deploymentLandscape {size:A4 landscape;margin:0;}
${prefix} > :is(.deployment-detail-page,.dependency-register-page) {page:deploymentLandscape!important;width:297mm!important;height:210mm!important;min-height:210mm!important;max-height:210mm!important;padding:20mm 17mm 16mm!important;box-sizing:border-box!important;background:#fff!important;overflow:visible!important;}
${prefix} > :is(.deployment-detail-page,.dependency-register-page) {
 & .content {position:static!important;width:auto!important;height:auto!important;min-height:0!important;max-height:none!important;margin:0!important;padding:0!important;overflow:visible!important;}
 & .content, & .content * {font-family:Arial,Helvetica,sans-serif!important;letter-spacing:normal!important;}
 & .content > .deployment-kicker {font-size:8.5pt!important;line-height:1.3!important;letter-spacing:.06em!important;text-transform:uppercase!important;color:#087abd!important;margin:0 0 1.5mm!important;}
 & .content > h1 {font-size:21pt!important;line-height:1.14!important;letter-spacing:-.025em!important;color:#103f59!important;margin:0 0 2mm!important;padding:0!important;border:0!important;}
 & .content > h1::after {display:none!important;}
 & .content p {font-size:9.5pt!important;line-height:1.35!important;margin:0 0 2mm!important;color:#244b61!important;}
 & .content a {color:#0875ad!important;}
 & .ph {position:absolute!important;top:7mm!important;left:17mm!important;right:17mm!important;height:9mm!important;}
 & .pf {position:absolute!important;top:auto!important;bottom:8mm!important;left:17mm!important;right:17mm!important;width:auto!important;height:7mm!important;margin:0!important;}
 & .deployment-legend {display:flex!important;gap:7mm!important;font-size:8.5pt!important;line-height:1.3!important;margin:2mm 0!important;}
 & .deployment-legend span {display:flex!important;align-items:center!important;gap:1.5mm!important;}
 & .deployment-key {display:inline-block!important;width:5mm!important;height:2mm!important;background:#087abd!important;}
 & .deployment-key.dependency {background:#087e79!important;}
 & .deployment-key.freeze {background:#f7dfa5!important;border:1px solid #c59840!important;}
 & .deployment-chart {margin:0!important;}
 & .deployment-chart svg {width:100%!important;height:auto!important;display:block!important;overflow:visible!important;}
 & .deployment-notes {border-top:1px solid #cfdee7!important;margin-top:2mm!important;padding-top:2mm!important;}
 & .deployment-notes p {font-size:9pt!important;line-height:1.35!important;margin-bottom:1.5mm!important;}
 & .deployment-overlap {border-left:.7mm solid #c59840!important;background:#fffcf5!important;padding:2mm 3mm!important;}
 & .deployment-register-table {width:100%!important;table-layout:fixed!important;border-collapse:collapse!important;margin:3mm 0!important;border:0!important;}
 & .deployment-register-table :is(th,td) {text-align:left!important;vertical-align:top!important;font-size:9.3pt!important;line-height:1.32!important;padding:2mm 2.5mm!important;border:0!important;border-bottom:1px solid #cfdee7!important;overflow-wrap:normal!important;background:white!important;color:#244b61!important;}
 & .deployment-register-table thead th {background:#103f59!important;color:#fff!important;font-size:8.8pt!important;}
 & .deployment-register-table tbody th {background:#f0f7fa!important;color:#103f59!important;font-weight:700!important;}
 & .deployment-register-table :is(th,td):nth-child(1) {width:17%!important;}
 & .deployment-register-table :is(th,td):nth-child(2) {width:39%!important;}
 & .deployment-register-table :is(th,td):nth-child(3), & .deployment-register-table :is(th,td):nth-child(4) {width:11%!important;}
 & .deployment-register-table :is(th,td):nth-child(5) {width:22%!important;}
 & .deployment-register-table p {font:inherit!important;margin:0 0 1.5mm!important;}
 & .deployment-register-table p:last-child {margin:0!important;}
 & .deployment-register-table .dependency-id {display:block!important;color:#0875ad!important;font-size:8pt!important;margin-bottom:1mm!important;}
 & .deployment-register-table small {display:block!important;font-size:8.5pt!important;line-height:1.3!important;margin-top:1.5mm!important;color:#486779!important;}
}
${prefix} > .dependency-tracking-page .content > .dependency-register-link {font-size:9.5pt!important;margin-top:3mm!important;}
${prefix} .gantt-toc-range {display:inline-flex!important;gap:1mm!important;white-space:nowrap!important;}
`;

function applyDeploymentPlan({scenarios,dependencies,css}) {
 const q=(s,r=document)=>[...r.querySelectorAll(s)],normal=s=>s.replace(/\s+/g,' ').trim();
 if(document.getElementById('aiae-deployment-plan-style'))throw Error('Deployment plan already applied');
 const before=q('main>section.page'),changes=new Set(),ranges=[];
 for(const row of q('.v24-toc-row')){const refs=q('.ref-page[data-range-reference]',row);if(refs.length===2)ranges.push({refs,start:before[Number(refs[0].textContent)-1]?.id,end:before[Number(refs[1].textContent)-1]?.id});}
 const style=document.createElement('style');style.id='aiae-deployment-plan-style';style.textContent=css;document.head.append(style);
 const date=(s,year=true)=>{const [y,m,d]=s.split('-').map(Number);return `${d} ${['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1]}${year?' '+y:''}`};
 const hasCharts=!!document.getElementById('BRD-GANTT-2026-11-16');
 const registerSource=q('main>section.page').find(p=>p.querySelector('h1')?.textContent==='External tasks and work tracking');
 const linkToRegister=id=>registerSource?'#'+id:'04_AIAE_Technical_Details.html#'+id;
 const linkToDetail=(s,id='')=>(hasCharts?'#':'02_AIAE_Business_Requirements.html#')+(id||'BRD-DEPLOYMENT-'+s.start);
 const basePage=(source,id,cls,part,label)=>{
  const p=document.createElement('section');p.className='page suite-page '+cls;p.id=id;p.dataset.partCode=part;p.dataset.partLabel=label;p.dataset.deploymentAddition='true';
  p.append(source.querySelector('.ph').cloneNode(true),Object.assign(document.createElement('div'),{className:'content suite-copy'}),source.querySelector('.pf').cloneNode(true));return p;
 };
 const taskRows=s=>[
  {id:'DEP-01',name:'ARB approval',detail:'Calvin · coordination',start:s.start,end:s.start,type:'dependency',milestone:true},
  {id:'DEP-02',name:'PostgreSQL + resource access',detail:'Bhagath Irukulla · enablement',start:s.platformStart,end:s.platformStart,type:'dependency',milestone:true},
  {id:'DEP-03',name:'Environment provisioning ready',detail:'Bhagath Irukulla · enablement',start:s.platformStart,end:s.platformStart,type:'dependency',milestone:true},
  {id:'DEP-05',name:'MetIQ LLM access ready',detail:'Calvin · coordination',start:s.platformStart,end:s.platformStart,type:'dependency',milestone:true},
  {id:'DPL-01',name:'Platform deployment + hosting setup',detail:'Needs DEP-01, DEP-02, DEP-03, DEP-05',start:s.platformStart,end:s.platformEnd,type:'engineering'},
  {id:'DEP-04',name:'Development hosting ready',detail:'Bhagath Irukulla · enablement',start:s.platformEnd,end:s.platformEnd,type:'dependency',milestone:true},
  {id:'DPL-02',name:'Generated POC deployment',detail:'Needs POC build + DEP-01/02/03/04/05',start:s.deployStart,end:s.deployEnd,type:'engineering'},
  {id:'DPL-03',name:'Deployment verification',detail:'Startup, access, migrations + smoke checks',start:s.verifyStart,end:s.handover,type:'engineering'},
  {id:'M8',name:'AIAE handover',detail:'Verified package, results + known limits',start:s.handover,end:s.handover,type:'engineering',milestone:true},
 ];
 function chart(s){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),create=(tag,attrs={},text)=>{const e=document.createElementNS(ns,tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,String(v));if(text)e.textContent=text;return e;};
  const tasks=taskRows(s),left=650,right=1395,day=86400000,start=Date.parse(s.start+'T00:00:00Z'),unit=(right-left)/49,header=68,rowHeight=46,freezeY=header+tasks.length*rowHeight,height=freezeY+44;
  const x=s=>left+(Date.parse(s+'T00:00:00Z')-start)/day*unit;
  svg.setAttribute('viewBox',`0 0 1400 ${height}`);svg.setAttribute('role','img');svg.setAttribute('aria-labelledby','deployment-'+s.key+'-title deployment-'+s.key+'-desc');
  svg.append(create('title',{id:'deployment-'+s.key+'-title'},`Scenario ${s.key}: development deployment, dependencies and handover`),create('desc',{id:'deployment-'+s.key+'-desc'},'Proposed dates. All dependency completions are unrecorded. Diamonds mark required-by dates or handover, not completed approvals. The amber band marks the tentative 21–31 December 2026 freeze.'));
  svg.append(create('text',{x:12,y:23,'font-size':15,'font-weight':700,fill:'#486779'},'DEPENDENCY / DEPLOYMENT ACTIVITY'),create('text',{x:425,y:23,'font-size':15,'font-weight':700,fill:'#486779'},'PLANNED DATES'));
  for(let w=0;w<7;w++){const a=new Date(start+w*7*day).toISOString().slice(0,10),z=new Date(start+(w*7+6)*day).toISOString().slice(0,10),xx=left+w*7*unit;svg.append(create('rect',{x:xx,y:0,width:7*unit,height:header,fill:'#e5f1f7'}),create('text',{x:xx+7,y:20,'font-size':16,'font-weight':700,fill:'#103f59'},'W'+(w+1)),create('text',{x:xx+7,y:41,'font-size':15,fill:'#486779'},date(a,false)),create('text',{x:xx+7,y:59,'font-size':14,fill:'#486779'},'– '+date(z,false)));}
  const freezeStart=x('2026-12-21'),freezeWidth=x('2027-01-01')-freezeStart;
  for(const[t,r]of tasks.entries()){
   const y=header+t*rowHeight,g=create('g',{'data-deployment-task':r.id,'data-start':r.start,'data-end':r.end,'data-status':r.type==='dependency'?'Completion not recorded':'Proposed'});
   g.append(create('title',{},`${r.id}: ${r.name}; ${date(r.start)}${r.start===r.end?'':' to '+date(r.end)}; ${r.detail}; ${r.type==='dependency'?'Completion not recorded':'Proposed'}`),create('rect',{x:0,y,width:1400,height:rowHeight,fill:t%2?'#fff':'#f5f9fb'}));
   for(let w=0;w<7;w++)g.append(create('rect',{x:left+(w*7+5)*unit,y,width:2*unit,height:rowHeight,fill:'#e9eef2'}));
   g.append(create('rect',{x:freezeStart,y,width:freezeWidth,height:rowHeight,fill:'#f7dfa5','fill-opacity':'.62'}));
   const label=create('a',{href:r.id.startsWith('DEP-')?linkToRegister(r.id):'#'+('DPL-'+s.key+'-'+r.id)});
   if(!r.id.startsWith('DEP-'))g.id='DPL-'+s.key+'-'+r.id;
   label.append(create('text',{x:12,y:y+19,'font-size':17.5,'font-weight':600,fill:'#103f59'},r.name));
   const crossYear=r.start.slice(0,4)!==r.end.slice(0,4),dates=r.start===r.end?date(r.start):date(r.start,crossYear)+' – '+date(r.end);
   g.append(label,create('text',{x:12,y:y+37,'font-size':13.2,fill:'#486779'},r.id+' · '+r.detail),create('text',{x:425,y:y+28,'font-size':16,fill:'#103f59'},dates));
   const color=r.type==='dependency'?'#087e79':'#087abd',xx=x(r.start),width=(Date.parse(r.end+'T00:00:00Z')-Date.parse(r.start+'T00:00:00Z'))/day*unit+unit;
   if(r.milestone){const cx=xx+unit/2,cy=y+23;g.append(create('path',{d:`M ${cx} ${cy-8} l 8 8 l -8 8 l -8 -8 Z`,fill:color,stroke:'#fff','stroke-width':1.5}));}
   else g.append(create('rect',{x:xx,y:y+13,width,height:20,rx:3,fill:color}));
   g.append(create('line',{x1:0,x2:1400,y1:y+rowHeight,y2:y+rowHeight,stroke:'#cfdee7'}));svg.append(g);
  }
  svg.append(create('rect',{x:0,y:freezeY,width:1400,height:44,fill:'#fffcf5'}),create('text',{x:12,y:freezeY+20,'font-size':17.5,'font-weight':600,fill:'#765019'},'Tentative December code freeze'),create('text',{x:12,y:freezeY+37,'font-size':13.2,fill:'#765019'},'Planning window · schedule impact not established'),create('text',{x:425,y:freezeY+28,'font-size':16,fill:'#765019'},'21 Dec – 31 Dec 2026'),create('rect',{x:freezeStart,y:freezeY+13,width:freezeWidth,height:20,rx:3,fill:'#f7dfa5',stroke:'#c59840'}));
  return svg;
 }
 if(hasCharts)for(const s of scenarios){
  const source=document.getElementById('BRD-GANTT-'+s.start),p=basePage(source,'BRD-DEPLOYMENT-'+s.start,'deployment-detail-page','1','Business Requirements');
  const c=p.querySelector('.content');c.innerHTML=`<p class="deployment-kicker">Business requirements / Scenario ${s.key} / Deployment and dependencies</p><h1>Deployment dates · ${date(s.start)} start</h1><p>Proposed development-environment dates. Diamonds show required-by targets; completion is not recorded. Existing workstream and handover dates are retained.</p><div class="deployment-legend"><span><i class="deployment-key"></i>Deployment / verification</span><span><i class="deployment-key dependency"></i>MetLife dependency target</span><span>◆ Milestone</span><span><i class="deployment-key freeze"></i>Tentative freeze</span></div>`;
  const figure=document.createElement('figure');figure.className='deployment-chart';figure.append(chart(s));c.append(figure);
  const notes=document.createElement('aside');notes.className='deployment-notes';notes.innerHTML=`<p><b>Sequence.</b> DPL-01 establishes the platform installation and hosting. DPL-02 deploys the generated POC after its ${date(s.buildEnd)} build target. DPL-03 checks startup, migrations, permitted/denied access and smoke results before handover.</p><p><b>Delivery responsibility.</b> Addlly Engineering supplies the deployable package and checks; an authorised MetLife deployment owner applies changes. Named execution owners remain to be recorded in the <a href="${linkToRegister('RES-DEPENDENCIES')}">dependency register</a>. MetLife supplies synthetic data before dependent checks.</p><p${s.key==='A'?' class="deployment-overlap"':''}><b>Tentative freeze.</b> ${s.key==='A'?'POC deployment (28–30 Dec) and verification on 31 Dec overlap the tentative freeze. Any resulting schedule change requires a revised forecast.':'Final POC deployment and verification fall after the 21–31 December window. The window remains tentative.'}</p><p><b>Calendar and scope.</b> Monday–Friday; holidays are not excluded. Formal MetLife QA/UAT, acceptance and production release follow handover on a separately agreed schedule.</p>`;
  c.append(notes);source.after(p);changes.add(p.id);
  const note=source.querySelector('.gantt-notes p');note.insertAdjacentHTML('beforeend',` <a href="#${p.id}">Deployment dates and dependencies →</a>`);changes.add(source.id);
  const labels={'MetLife services + access':'DEP-01/02/03/05','AIAE platform foundation':'DEP-02/03/04/05','Requirements-to-code workflow':'DEP-05'};
  for(const g of q('g[data-workstream]',source))if(labels[g.dataset.workstream])g.dataset.dependencies=labels[g.dataset.workstream];
  const toc=document.getElementById('BRD-contents'),entry=toc?.querySelector(`a[href="#${source.id}"]`);
  if(entry){entry.querySelector('.v24-toc-label').textContent=`Scenario ${s.key} · delivery and deployment`;const ref=entry.querySelector('.ref-page'),end=ref.cloneNode(true),wrap=document.createElement('b');wrap.className='gantt-toc-range';end.dataset.target=p.id;ref.replaceWith(wrap);wrap.append(ref,document.createTextNode('–'),end);changes.add(toc.id);}
 }
 if(hasCharts){const p=document.getElementById('BRD-DELIVERY-SCENARIOS'),intro=p.querySelector('.content > h1 + p');intro.textContent='The two scenarios retain the seven-week workstream overlaps. Each landscape chart is followed by dated deployment and dependency detail. Dates are planning targets, not completion or acceptance evidence.';changes.add(p.id);}
 if(registerSource){
  const original=registerSource.querySelector('.content'),tracking=registerSource.cloneNode(false);tracking.id='TDD-DEPENDENCY-TRACKING';tracking.classList.add('dependency-tracking-page');tracking.dataset.deploymentAddition='true';tracking.append(registerSource.querySelector('.ph').cloneNode(true),original,registerSource.querySelector('.pf').cloneNode(true));registerSource.after(tracking);changes.add(tracking.id);
  const aliases=q('[id]',original).filter(e=>e.classList.contains('layout-section-anchor'));aliases.forEach(e=>e.remove());
  registerSource.className='page suite-page dependency-register-page land';const content=document.createElement('div');content.className='content suite-copy';registerSource.querySelector('.pf').before(content);aliases.forEach(e=>content.append(e));
  content.insertAdjacentHTML('beforeend','<p class="deployment-kicker">Technical design / Delivery readiness and handover</p><h1>Delivery dependency register</h1><p>Proposed required-by dates for the two start scenarios. Coordination contacts are listed below; execution owners and deputies remain to be named. No completed approval, working access or readiness result is inferred.</p>');
  const table=document.createElement('table');table.className='deployment-register-table';table.innerHTML=`<thead><tr><th scope="col">Dependency</th><th scope="col">Coordination contact and closure evidence</th><th scope="col">Scenario A<br>16 Nov start</th><th scope="col">Scenario B<br>23 Nov start</th><th scope="col">Status and affected activity</th></tr></thead><tbody></tbody>`;
  for(const d of dependencies){const r=document.createElement('tr');r.id=d.id;r.dataset.dependencyStatus='Completion not recorded';r.innerHTML=`<th scope="row"><span class="dependency-id">${d.id}</span>${d.name}</th><td><p><b>${d.contact}</b></p><p>${d.evidence}</p></td><td><a href="${linkToDetail(scenarios[0])}">${date(scenarios[0][d.date])}</a></td><td><a href="${linkToDetail(scenarios[1])}">${date(scenarios[1][d.date])}</a></td><td>Completion not recorded<small>${d.gate}</small></td>`;table.tBodies[0].append(r);}content.append(table);
  content.insertAdjacentHTML('beforeend','<aside class="deployment-notes"><p><b>ARB sequence.</b> DEP-01 is required before formal development and provisioning. Independent preparation that needs no MetLife resources or access may continue in parallel.</p><p><b>Ownership.</b> Bhagath coordinates regional enablement; this does not assign platform ownership. Record execution owners, deputies, tickets and evidence using the <a href="#TDD-DEPENDENCY-TRACKING">existing tracking rules</a>. Each date links to its scenario Gantt.</p></aside>');
  original.insertAdjacentHTML('beforeend','<p class="dependency-register-link">Use the <a href="#RES-DEPENDENCIES">delivery dependency register</a> for the current named contacts, proposed dates, status and Gantt links.</p><p class="dependency-register-link"><b>Hosting allowance.</b> Initial platform deployment and hosting use a two-week planning window. The discussion estimated approximately 2–3 weeks; a third week requires review of the affected milestone forecast.</p>');changes.add(registerSource.id);
 }
 const final=q('main>section.page'),idPage=new Map();for(const[p,i]of final.map((p,i)=>[p,i])){p.dataset.page=String(i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${final.length}</span>`;for(const e of[p,...q('[id]',p)])idPage.set(e.id,i+1);}
 for(const e of q('.ref-page[data-target]'))if(idPage.has(e.dataset.target))e.textContent=String(idPage.get(e.dataset.target));
 for(const r of ranges)if(r.refs.every(e=>e.isConnected)&&idPage.has(r.start)&&idPage.has(r.end)){r.refs[0].textContent=String(idPage.get(r.start));r.refs[1].textContent=String(idPage.get(r.end));}
 return{beforePages:before.length,pages:final.length,changes:[...changes].map(id=>({id,page:idPage.get(id),title:document.getElementById(id).querySelector('h1')?.textContent})),pageMap:final.map(p=>({id:p.id,page:Number(p.dataset.page)})),retainedTrackingText:normal(originalText(registerSource))};
 function originalText(p){return p?document.getElementById('TDD-DEPENDENCY-TRACKING').querySelector('.content').textContent:'';}
}

async function inspect(page){
 return page.evaluate(()=>{
  const q=(s,r=document)=>[...r.querySelectorAll(s)],pages=q('main>section.page'),errors=[],layout=[];
  for(const p of pages){
   const c=p.querySelector('.content'),f=p.querySelector('.pf').getBoundingClientRect(),pr=p.getBoundingClientRect();
   const nodes=[c,...q('*',c)].filter(e=>!e.closest('svg')&&!['SCRIPT','STYLE'].includes(e.tagName)&&e.getBoundingClientRect().width&&e.getBoundingClientRect().height&&getComputedStyle(e).visibility!=='hidden');
   const bottom=Math.max(...nodes.map(e=>e.getBoundingClientRect().bottom)),clearance=(f.top-bottom)*25.4/96,clipped=nodes.filter(e=>/hidden|clip/.test(getComputedStyle(e).overflow)&&(e.scrollHeight-e.clientHeight>3||e.scrollWidth-e.clientWidth>3));
   const r={id:p.id,page:Number(p.dataset.page),widthMM:pr.width*25.4/96,heightMM:pr.height*25.4/96,clearanceMM:clearance};
   if(p.dataset.deploymentAddition||p.classList.contains('dependency-register-page')||p.classList.contains('gantt-scenario-page'))layout.push(r);
   if(clearance<1||clipped.length||p.scrollWidth-p.clientWidth>2||p.scrollHeight-p.clientHeight>2)errors.push({...r,clipped:clipped.map(e=>e.className)});
  }
  for(const svg of q('.deployment-chart svg'))for(const t of q('text',svg)){const b=t.getBBox(),v=svg.viewBox.baseVal;if(b.x<0||b.y<0||b.x+b.width>v.width||b.y+b.height>v.height)errors.push({svgOverflow:t.textContent});if(Number(t.getAttribute('x'))===12&&b.x+b.width>415)errors.push({columnOverflow:t.textContent,width:b.width});if(Number(t.getAttribute('x'))===425&&b.x+b.width>645)errors.push({columnOverflow:t.textContent});}
  const ids=q('[id]').map(e=>e.id);
  return{pages:pages.length,errors,layout,duplicateIDs:ids.filter((id,i)=>ids.indexOf(id)!==i),brokenLinks:q('a[href^="#"]',document).filter(a=>!document.getElementById(decodeURIComponent(a.getAttribute('href').slice(1)))).map(a=>a.getAttribute('href')),wrongFooters:pages.filter((p,i)=>p.querySelector('.pf').textContent!==`Page ${i+1} of ${pages.length}`).map(p=>p.id),wrongReferences:q('.ref-page[data-target]:not([data-range-reference])').filter(e=>e.textContent!==document.getElementById(e.dataset.target)?.closest('section.page')?.dataset.page).map(e=>e.dataset.target)};
 });
}
function backup(label,file){for(const ext of['html','pdf']){const source=file.replace(/html$/,ext),dest=path.join(output,'before',label+'.'+ext);if(fs.existsSync(source)&&!fs.existsSync(dest))fs.copyFileSync(source,dest);}}
async function exportPage(page,label,file,audit){
 const checks={};for(const media of['screen','print']){await page.emulateMedia({media});checks[media]=await inspect(page);}
 fs.writeFileSync(path.join(output,label+'-validation.json'),JSON.stringify({audit,checks},null,2));
 if(Object.values(checks).some(r=>['errors','duplicateIDs','brokenLinks','wrongFooters','wrongReferences'].some(k=>r[k].length)))throw Error(label+' validation '+JSON.stringify(checks));
 fs.writeFileSync(path.join(output,label+'.html'),await page.content());
 for(const r of checks.print.layout)await page.locator('#'+r.id).screenshot({path:path.join(output,label+'-'+r.id+'.png')});
 await page.pdf({path:path.join(output,label+'.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false,tagged:true,outline:true,timeout:120000});
 console.log(JSON.stringify({label,pages:checks.print.pages,changes:audit.changes,minClearance:Math.min(...checks.print.layout.map(r=>r.clearanceMM))}));
 return{file,audit,checks,htmlSHA256:crypto.createHash('sha256').update(fs.readFileSync(path.join(output,label+'.html'))).digest('hex')};
}
async function main(){
 fs.mkdirSync(path.join(output,'before'),{recursive:true});const report={date:'2026-11-16',version:'0.2',scenarios,dependencies,documents:{}};
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{
  for(const[label,file]of Object.entries(documents)){
   backup(label,file);const p=await browser.newPage({viewport:{width:1300,height:1400},deviceScaleFactor:1.2});await p.goto('file://'+file);await p.evaluate(()=>document.fonts.ready);
   const baseline=await p.evaluate(()=>({ids:[...document.querySelectorAll('[id]')].map(e=>e.id),charts:[...document.querySelectorAll('svg')].map(e=>e.outerHTML),pages:[...document.querySelectorAll('main>section.page')].map(e=>({id:e.id,content:e.querySelector('.content').innerHTML})),records:[...document.querySelectorAll('[data-content-record]')].map(e=>({id:e.dataset.contentRecord,text:e.textContent}))}));
   const audit=await p.evaluate(applyDeploymentPlan,{scenarios,dependencies,css});
   audit.beforePageMap=baseline.pages.map((p,i)=>({id:p.id,page:i+1}));
   audit.integrity=await p.evaluate(({baseline,changes})=>{
    const q=s=>[...document.querySelectorAll(s)],clean=s=>{const c=new DOMParser().parseFromString(s,'text/html');for(const e of c.querySelectorAll('.ref-page'))e.remove();return c.body.innerHTML;};
    const oldCharts=baseline.charts.map(s=>{const d=new DOMParser().parseFromString(s,'text/html');for(const g of d.querySelectorAll('[data-dependencies]'))g.removeAttribute('data-dependencies');return d.querySelector('svg').outerHTML;});
    const oldSVGIDs=baseline.charts.map(s=>new DOMParser().parseFromString(s,'text/html').querySelector('svg').getAttribute('aria-labelledby'));
    const actual=q('svg').filter(e=>oldSVGIDs.includes(e.getAttribute('aria-labelledby'))).map(e=>{const c=e.cloneNode(true);for(const g of c.querySelectorAll('[data-dependencies]'))g.removeAttribute('data-dependencies');return c.outerHTML;});
    return{missingIDs:baseline.ids.filter(id=>!document.getElementById(id)),unexpectedContentChanges:baseline.pages.filter(p=>!changes.some(c=>c.id===p.id)&&clean(p.content)!==clean(document.getElementById(p.id)?.querySelector('.content').innerHTML||'')).map(p=>p.id),changedOriginalRecords:baseline.records.filter(r=>q('[data-content-record]').find(e=>e.dataset.contentRecord===r.id)?.textContent!==r.text),originalSVGsUnchanged:JSON.stringify(oldCharts)===JSON.stringify(actual)};
   },{baseline,changes:audit.changes});
   if(audit.integrity.missingIDs.length||audit.integrity.unexpectedContentChanges.length||audit.integrity.changedOriginalRecords.length||!audit.integrity.originalSVGsUnchanged)throw Error(label+' integrity '+JSON.stringify(audit.integrity));
   report.documents[label]=await exportPage(p,label,file,audit);await p.close();
  }
  // The standalone charts use the same native SVG pages and register as the master.
  for(const s of scenarios){
   const p=await browser.newPage({viewport:{width:1300,height:1400},deviceScaleFactor:1.2});await p.goto('file://'+path.join(output,'repository.html'));
   const audit=await p.evaluate(s=>{
    const q=(x,r=document)=>[...r.querySelectorAll(x)],selected=['BRD-GANTT-'+s.start,'BRD-DEPLOYMENT-'+s.start,document.getElementById('RES-DEPENDENCIES').closest('section.page').id];
    for(const section of q('main>section.page'))if(!selected.includes(section.id))section.remove();
    document.title='AIAE Gantt · '+s.start+' start · Deployment and dependencies';
    const other=s.key==='A'?'2026-11-23':'2026-11-16';
    for(const a of q('a[href^="#"]')){const id=a.getAttribute('href').slice(1);if(!document.getElementById(id)){if(id==='BRD-DEPLOYMENT-'+other)a.setAttribute('href','AIAE_Gantt_Start_'+other+'.html#'+id);else if(id==='TDD-DEPENDENCY-TRACKING')a.setAttribute('href','docs/aiae/blueprint/Four_Document_Suite_V0.1/04_AIAE_Technical_Details.html#'+id);else a.setAttribute('href','docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html#'+id);}}
    const pages=q('main>section.page');pages.forEach((p,i)=>{p.dataset.page=String(i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${pages.length}</span>`});
    for(const script of q('script'))script.remove();
    return{pages:pages.length,changes:pages.map(p=>({id:p.id,page:Number(p.dataset.page),title:p.querySelector('h1').textContent}))};
   },s);
   const label='standalone-'+s.key,file=path.resolve(__dirname,'../AIAE_Gantt_Start_'+s.start+'.html');backup(label,file);report.documents[label]=await exportPage(p,label,file,audit);
   const extLabel='external-'+s.key,extFile=path.join(external,'AIAE_Gantt_Start_'+s.start+'.html');backup(extLabel,extFile);
   await p.evaluate(()=>{for(const a of document.querySelectorAll('a[href^="docs/aiae/blueprint/"]'))a.setAttribute('href','AIAE_Master_Sign_Off.html#'+a.getAttribute('href').split('#')[1]);});
   report.documents[extLabel]=await exportPage(p,extLabel,extFile,audit);await p.close();
  }
 }finally{await browser.close();}
 fs.writeFileSync(path.join(output,'validation.json'),JSON.stringify(report,null,2));
}
module.exports={applyDeploymentPlan,inspect,scenarios,dependencies,css,documents,output};
if(require.main===module)main().catch(e=>{console.error(e);process.exit(1)});
