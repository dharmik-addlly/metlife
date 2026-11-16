/* Embed the two supplied planning scenarios, keeping the charts as selectable SVG. */
const fs=require('fs'),path=require('path'),{chromium}=require('../docs/aiae/india_prototype/node_modules/playwright-core');
const workspace=path.resolve(__dirname,'..'),reviewed='/Users/sahilsingh/Documents/AIAE_master_signoff_document';
const suite=path.join(workspace,'docs/aiae/blueprint/Four_Document_Suite_V0.1'),out='/tmp/aiae-gantt-integration';
const documents=[['reviewed',path.join(reviewed,'AIAE_Master_Sign_Off.html')],['repository',path.join(suite,'AIAE_Master_Sign_Off.html')],['brd',path.join(suite,'02_AIAE_Business_Requirements.html')]];
const firstChart=fs.existsSync(path.join(workspace,'AIAE_Gantt_Start_2026-11-16 (1).html'))?'AIAE_Gantt_Start_2026-11-16 (1).html':'AIAE_Gantt_Start_2026-11-16.html';
const charts=[firstChart,'AIAE_Gantt_Start_2026-11-23.html'].map(file=>({file,html:fs.readFileSync(path.join(workspace,file),'utf8')}));
const prefix='html body #document:not(#er1):not(#er2):not(#er3):not(#er4):not(#er5):not(#er6):not(#er7):not(#er8):not(#gantt-override)';
const css=`
@page ganttScenario {size:A4 landscape;margin:0;}
${prefix} > .gantt-scenario-page {page:ganttScenario!important;width:297mm!important;height:210mm!important;min-height:210mm!important;max-height:210mm!important;padding:18mm 17mm 15mm!important;box-sizing:border-box!important;background:#fff!important;overflow:visible!important;}
${prefix} > :is(.gantt-scenario-page,.gantt-summary-page,.gantt-milestone-detail) {
 & .content {position:static!important;width:auto!important;height:auto!important;min-height:0!important;max-height:none!important;margin:0!important;padding:4mm 0 0!important;overflow:visible!important;font:10pt/1.4 Inter,"Segoe UI",Arial,sans-serif!important;color:#244b61!important;}
 & .content > .gantt-kicker {font-size:8.5pt!important;line-height:1.3!important;letter-spacing:.06em!important;text-transform:uppercase!important;color:#087abd!important;margin:0 0 2mm!important;padding:0!important;}
 & .content > h1 {font-size:22pt!important;line-height:1.14!important;letter-spacing:-.025em!important;color:#103f59!important;margin:0 0 3mm!important;padding:0!important;border:0!important;}
 & .content > h1::after {display:none!important;}
 & .content p {font-size:10pt!important;line-height:1.4!important;margin:0 0 3mm!important;color:#244b61!important;}
 & .content a {color:#0875ad!important;}
 & .ph {position:absolute!important;top:7mm!important;left:17mm!important;right:17mm!important;height:9mm!important;}
 & .pf {position:absolute!important;top:auto!important;bottom:14mm!important;left:17mm!important;right:17mm!important;height:7mm!important;}
}
${prefix} > .gantt-scenario-page {
 & .content > h1 {font-size:20pt!important;margin-bottom:2mm!important;}
 & .content > .intro {font-size:9pt!important;line-height:1.3!important;margin:0 0 2.5mm!important;}
 & .gantt-facts {display:grid!important;grid-template-columns:1fr 1fr 1fr!important;gap:5mm!important;margin:0 0 2mm!important;padding:2mm 0!important;border-block:1px solid #cfdee7!important;}
 & .gantt-facts small {display:block!important;font-size:8.2pt!important;line-height:1.25!important;color:#486779!important;margin:0 0 .5mm!important;}
 & .gantt-facts strong {display:block!important;font-size:12pt!important;line-height:1.2!important;color:#103f59!important;}
 & .gantt-legend {display:flex!important;gap:7mm!important;align-items:center!important;margin:0 0 1.5mm!important;font-size:8.5pt!important;line-height:1.25!important;}
 & .gantt-legend > span {display:flex;align-items:center;gap:1.7mm;}
 & .gantt-legend .key {display:inline-block;width:5mm;height:2.2mm;background:#087abd;}
 & .gantt-legend .dependency {background:#087e79;}
 & .gantt-legend .milestone {width:2.2mm;background:#103f59;transform:rotate(45deg);}
 & .gantt-legend .weekend {background:#e9eef2;border:1px solid #cad5dd;}
 & .gantt-chart {margin:0!important;padding:0!important;overflow:visible!important;}
 & .gantt-chart svg {display:block!important;width:100%!important;min-width:0!important;max-width:100%!important;height:auto!important;font-family:Inter,"Segoe UI",Arial,sans-serif!important;}
 & .gantt-notes {margin:1mm 0 0!important;padding:1.5mm 0 0!important;border-top:1px solid #cfdee7!important;}
 & .gantt-notes p {font-size:8.5pt!important;line-height:1.3!important;margin:0 0 1mm!important;}
 & .pf {bottom:8mm!important;}
}
${prefix} > :is(.gantt-summary-page,.gantt-milestone-detail) {page:portrait!important;width:210mm!important;height:297mm!important;min-height:297mm!important;max-height:297mm!important;padding:25mm 17mm 20mm!important;box-sizing:border-box!important;background:#fff!important;overflow:visible!important;}
${prefix} > .gantt-summary-page {
 & .scenario-table {width:100%!important;table-layout:fixed!important;border-collapse:collapse!important;margin:4mm 0!important;background:#fff!important;border:0!important;}
 & .scenario-table :is(th,td) {font-size:10pt!important;line-height:1.4!important;vertical-align:top!important;text-align:left!important;padding:3mm 2.5mm!important;background:#fff!important;color:#244b61!important;border:0!important;border-bottom:1px solid #d4e2e9!important;overflow-wrap:normal!important;}
 & .scenario-table thead th {font-size:9pt!important;color:#fff!important;background:#103f59!important;}
 & .scenario-table :is(th,td):first-child {width:53%!important;}
 & .scenario-table :is(th,td):not(:first-child) {width:23.5%!important;}
 & .scenario-table tbody th {font-weight:600!important;color:#103f59!important;}
 & .scenario-table tbody td:last-child {background:#f1f7f4!important;}
 & .scenario-table small {display:block!important;font-size:8.5pt!important;line-height:1.3!important;color:#486779!important;margin-top:1mm!important;}
 & .scenario-table thead small {color:#fff!important;}
 & .scenario-table .handover :is(th,td) {border-top:1px solid #8fb4a7!important;font-weight:700!important;}
 & .gantt-summary-note {margin:4mm 0!important;padding:3mm 3.5mm!important;border-left:.7mm solid #087abd!important;background:#f0f7fa!important;}
 & .gantt-summary-note p {font-size:9.5pt!important;margin:0 0 2mm!important;}
 & .gantt-summary-note p:last-child {margin:0!important;}
}
${prefix} > .gantt-milestone-detail {
 & .ed-rail {display:flex!important;flex-direction:column!important;gap:0!important;list-style:none!important;margin:4mm 0!important;padding:0!important;}
 & .ed-rail > li {display:grid!important;grid-template-columns:8mm minmax(0,1fr)!important;gap:3.5mm!important;position:relative!important;padding:0 0 4mm!important;margin:0!important;background:none!important;border:0!important;}
 & .ed-rail > li::before {content:''!important;position:absolute;left:3.85mm;top:8mm;bottom:0;width:.35mm;background:#c7dce6;}
 & .ed-rail > li:last-child::before {display:none!important;}
 & .ed-step-number {display:grid!important;place-items:center!important;width:8mm!important;height:8mm!important;font-size:9pt!important;font-weight:700!important;color:#087abd!important;background:#e7f2f8!important;border-radius:50%!important;}
 & .ed-step-copy {padding:1mm 0 0!important;}
 & .ed-step-copy h3 {font-size:11.5pt!important;line-height:1.25!important;margin:0 0 1.5mm!important;color:#103f59!important;}
 & .ed-step-body {font-size:10pt!important;line-height:1.43!important;color:#244b61!important;}
 & .ed-step-body :is(span,p,div) {font:inherit!important;color:inherit!important;letter-spacing:normal!important;}
 & .suite-note > b {color:#103f59!important;}
 & .ed-clause {font:inherit!important;color:inherit!important;display:block;margin-top:1.5mm;}
 & :is(.suite-note,.blueprint-card-group) {margin:3mm 0!important;}
 & .suite-note {padding:3mm!important;border:0!important;border-left:.7mm solid #087abd!important;background:#f0f7fa!important;}
 & .suite-note p {font-size:9.5pt!important;margin:1mm 0 0!important;}
 & .blueprint-card-group {display:grid!important;grid-template-columns:1fr 1fr!important;gap:4mm!important;}
 & .blueprint-content-card {padding:3mm!important;border:0!important;border-top:.6mm solid #b5d1e1!important;background:#f5f9fb!important;border-radius:0!important;box-shadow:none!important;}
 & .blueprint-content-card h2 {font-size:11pt!important;margin:0 0 2mm!important;color:#103f59!important;}
 & .blueprint-content-card p {font-size:9.7pt!important;margin:0!important;}
}
${prefix} > #BRD-contents .gantt-toc-range {display:inline-flex!important;align-items:baseline!important;justify-content:flex-end!important;gap:1mm!important;white-space:nowrap!important;}
${prefix} > #BRD-contents .gantt-toc-range .ref-page {display:inline!important;width:auto!important;}
${prefix} > #BRD-contents .v24-toc-row {padding-top:1.7mm!important;padding-bottom:1.7mm!important;font-size:10pt!important;line-height:1.35!important;}
@media print {${prefix} > .page {box-shadow:none!important;}}
`;
async function integrate({charts,css,detailMarkup}){
 const q=(s,r=document)=>[...r.querySelectorAll(s)],normal=s=>s.replace(/\s+/g,' ').trim(),make=(tag,cls,html)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(html)e.innerHTML=html;return e};
 const scheduleIDs=new Set(['TDD-GANTT','TDD-MILESTONES','TDD-MILESTONES-2','TDD-SETUP-READINESS','RES-DELIVERY','TDD-DELIVERY-EXIT']);
 const contentText=p=>{const e=p.querySelector('.content').cloneNode(true);q('.ref-page',e).forEach(r=>r.remove());return normal(e.textContent)};
 const beforePages=q('main>section.page'),beforeIDs=q('[id]').map(e=>e.id),beforeLinks=q('a[href]').map(e=>e.getAttribute('href'));
 const beforeText=new Map(beforePages.filter(p=>!p.id.endsWith('contents')&&!scheduleIDs.has(p.id)&&!p.dataset.ganttIntegration).map(p=>[p.id,contentText(p)]));
 const ranges=q('.v24-toc-row').flatMap(a=>{const refs=q('.ref-page[data-range-reference]',a);return refs.length===2?[{refs,start:beforePages[Number(refs[0].textContent)-1]?.id,end:beforePages[Number(refs[1].textContent)-1]?.id}]:[]});
 const recorded=q('[data-content-record]').map(e=>({id:e.dataset.contentRecord,page:e.closest('section.page')?.id,text:normal(e.textContent)}));
 const notes=[];const old=document.getElementById('TDD-GANTT');const oldIDs=old?q('[id]',old).map(e=>e.id):[];if(old)old.remove();
 for(const p of q('[data-gantt-integration="new"]'))p.remove();document.getElementById('gantt-scenario-integration-styles')?.remove();
 const style=make('style');style.id='gantt-scenario-integration-styles';style.textContent=css;document.head.append(style);
 const anchor=document.getElementById('BRD-glossary'),template=document.getElementById('BRD-05');if(!anchor||!template)throw Error('BRD insertion point missing');
 function page(id,land=false){const p=make('section','page regional-edition suite-page blueprint-unified-page '+(land?'gantt-scenario-page land':'gantt-summary-page'));p.id=id;p.dataset.partCode='1';p.dataset.partLabel='Business Requirements';p.dataset.source='BRD';p.dataset.ganttIntegration='new';p.append(template.querySelector('.ph').cloneNode(true),make('div','content suite-copy'),template.querySelector('.pf').cloneNode(true));anchor.before(p);return p}
 const docs=charts.map(x=>new DOMParser().parseFromString(x.html,'text/html'));
 const data=docs.map(d=>q('g[data-workstream]',d).map(g=>({name:g.dataset.workstream,start:g.dataset.start,end:g.dataset.end,weeks:g.dataset.sourceWeeks})));if(data.some(d=>d.length!==12))throw Error('Expected 12 workstreams in each supplied chart');
 const date=s=>{const [y,m,d]=s.split('-').map(Number);return `${d} ${['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1]} ${y}`};
 const summary=page('BRD-DELIVERY-SCENARIOS'),c=summary.querySelector('.content');summary.dataset.originalPages='178';c.innerHTML='<p class="gantt-kicker">Business requirements / Delivery milestones</p><h1>Delivery milestones · two start scenarios</h1><p>The supplied charts retain the same seven-week workstream overlaps. Dates below are planned starts and workstream completions; they do not indicate completed work or accepted milestones.</p>';
 const alias=make('span','layout-section-anchor');alias.id='TDD-GANTT';c.append(alias);for(const id of oldIDs)if(!document.getElementById(id)){const a=make('span','layout-section-anchor');a.id=id;c.append(a)}
 const table=make('table','scenario-table','<thead><tr><th scope="col">Milestone / planned completion</th><th scope="col">Scenario A<small>16 Nov start</small></th><th scope="col">Scenario B<small>23 Nov start</small></th></tr></thead><tbody></tbody>');
 const groups=[{label:'Development starts',week:'Start W1',source:0,start:true},{label:'Blueprint review + scope; AIAE platform prototype',week:'End W1',source:1},{label:'MetLife services + access; AIAE platform foundation',week:'End W3',source:3},{label:'Requirements-to-code workflow',week:'End W4',source:4},{label:'Generated POC build; guardrails + evaluators; configured reviews + returned results; development checks + evidence',week:'End W6',source:5},{label:'Controlled change + corrections; regression + KT + handover pack',week:'End W7',source:9},{label:'AIAE handover',week:'End W7 · milestone',source:11}];
 for(const [i,g]of groups.entries()){const row=make('tr',i===6?'handover':'');row.innerHTML=`<th scope="row">${g.label}<small>${g.week}</small></th><td>${date(data[0][g.source][g.start?'start':'end'])}</td><td>${date(data[1][g.source][g.start?'start':'end'])}</td>`;table.tBodies[0].append(row)}c.append(table);
 c.insertAdjacentHTML('beforeend','<aside class="gantt-summary-note"><p><b>Delivery conditions.</b> Overlap requires the stated inputs, access and people. Readiness checks still apply. MetLife formal QA/UAT, acceptance and release follow handover on a separately agreed schedule.</p><p><b>Calendar basis.</b> Monday–Friday workweeks; holidays are not excluded. Milestone exit criteria and evidence remain applicable under either scenario.</p></aside>');
 for(const [i,d]of docs.entries()){const p=page(i?'BRD-GANTT-2026-11-23':'BRD-GANTT-2026-11-16',true),copy=p.querySelector('.content'),source=d.querySelector('.aiae-gantt');const header=source.querySelector('header');for(const e of [...header.children]){const n=e.cloneNode(true);if(n.classList.contains('eyebrow')){n.className='gantt-kicker';n.textContent=`Business requirements / Delivery planning / Scenario ${i?'B':'A'}`}copy.append(n)}for(const [selector,cls]of [['.facts','gantt-facts'],['.legend','gantt-legend'],['.chart-scroll','gantt-chart'],['.notes','gantt-notes']]){const node=source.querySelector(selector).cloneNode(true);node.className=cls;copy.append(node)}
  p.dataset.originalPages='178';const svg=p.querySelector('svg');q('text[font-size]',svg).forEach(t=>{const f=Number(t.getAttribute('font-size'));t.setAttribute('font-size',String(f===13.5?17:f===13?17:f===12?16:15));t.style.setProperty('fill',t.getAttribute('fill'),'important')});
  p.querySelector('.intro').append(document.createTextNode(' · Monday–Friday; holidays not excluded.'));
 }
 // Move the existing M0–M8 exit criteria into the BRD, preserving evidence and responsibilities.
 for(const [i,markup]of detailMarkup.entries()){const id=i?'TDD-MILESTONES-2':'TDD-MILESTONES';let p=document.getElementById(id);if(!p){const parsed=new DOMParser().parseFromString(markup,'text/html');p=document.importNode(parsed.querySelector('section.page'),true)}p.classList.remove('ed-page','tdd-page','td-page');p.classList.add('gantt-milestone-detail');p.dataset.partCode='1';p.dataset.partLabel='Business Requirements';p.dataset.source='BRD';p.dataset.ganttIntegration='detail';delete p.dataset.technicalChapter;p.querySelector('.ph > span').textContent='01 / Business Requirements · Review draft';const c=p.querySelector('.content'),k=c.querySelector(':scope>p');k.className='gantt-kicker';k.textContent='Business requirements / Milestone exit criteria';c.querySelector('h1').textContent=i?'Milestone exit criteria · delivery':'Milestone exit criteria · foundation';
  const lead=c.querySelector(':scope>h1').nextElementSibling;lead.textContent=i?'These milestones cover the generated AIAE Lead Management POC, development checks, corrections and handover. Use the selected scenario’s workstream windows; retain the stated exit evidence.':'The AIAE platform prototype is the first engineering target, followed by the platform foundation and generated POC. Close each milestone with its stated evidence. Proposed start dates are shown in the two scenarios; no actual development-start evidence is recorded here.';
  for(const table of q('.content table',p)){const rows=q('tbody>tr',table);if(!rows.every(r=>r.cells.length===2))continue;const list=make('ol','ed-rail ed-milestone-flow');if(table.id)list.id=table.id;list.setAttribute('aria-label','Milestone / exit evidence and lead responsibility');for(const [j,row]of rows.entries()){const li=make('li'),num=make('span','ed-step-number',String(j+1).padStart(2,'0')),copy=make('div','ed-step-copy'),h=make('h3','',row.cells[0].innerHTML),body=make('div','ed-step-body',row.cells[1].innerHTML);copy.append(h,body);li.append(num,copy);list.append(li)}table.replaceWith(list)}const labels=q('.ed-step-copy>h3',p);if(labels.length!==(i?5:4))throw Error('Expected M0–M8 milestone labels');for(const h of labels)h.textContent=h.textContent.replace(/\s*\d{1,2}\s+(?:November|December)(?:\s+2026)?\s*$/,'').trim();anchor.before(p);
 }
 // Replace references to the withdrawn fixed-date schedule; retain the actual delivery controls.
 const replaceText=(id,from,to)=>{const root=document.getElementById(id);if(!root)return;const walker=document.createTreeWalker(root.querySelector('.content'),NodeFilter.SHOW_TEXT);while(walker.nextNode())if(walker.currentNode.textContent.includes(from)){walker.currentNode.textContent=walker.currentNode.textContent.replace(from,to);notes.push({id,from,to})}};
 replaceText('TDD-SETUP-READINESS','Pre-development · AIAE handover target 31 December 2026.','Pre-development · proposed AIAE handover: 1 January 2027 (Scenario A) or 8 January 2027 (Scenario B).');
 replaceText('RES-DELIVERY','Package receipt on 31 December 2026','Package receipt on the selected scenario’s handover date');
 replaceText('RES-DELIVERY','Delivery coordinator obtains named primary/deputy availability for 24, 27, 29, 30 and 31 December.','Delivery coordinator obtains named primary/deputy availability for the build, check, correction, readiness and handover windows in the selected scenario.');
 replaceText('RES-DELIVERY','By proposed 18 December review','Review window availability');replaceText('RES-DELIVERY','M4–M6 · 24–29 December','M4–M6 · build, checks and corrections');replaceText('TDD-DELIVERY-EXIT','M7 · 30 December','M7 · readiness and transfer');replaceText('TDD-DELIVERY-EXIT','M8 · 31 December','M8 · handover');
 const toc=document.getElementById('BRD-contents'),reference=toc.querySelector('a[href="#BRD-glossary"]');for(const a of q('[data-gantt-toc]',toc))a.remove();
 for(const [id,title,end]of [['BRD-DELIVERY-SCENARIOS','Delivery milestones · scenario comparison'],['BRD-GANTT-2026-11-16','Scenario A · 16 November start'],['BRD-GANTT-2026-11-23','Scenario B · 23 November start'],['TDD-MILESTONES','Milestone exit criteria','TDD-MILESTONES-2']]){const a=reference.cloneNode(true);a.dataset.ganttToc='true';a.href='#'+id;a.querySelector('.v24-toc-label').textContent=title;const ref=a.querySelector('.ref-page');ref.dataset.target=id;if(end){const e=ref.cloneNode(true),wrap=make('b','gantt-toc-range');e.dataset.target=end;ref.replaceWith(wrap);wrap.append(ref,document.createTextNode('–'),e)}reference.before(a)}
 const final=q('main>section.page'),idPage=new Map;final.forEach((p,i)=>{p.dataset.page=String(i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${final.length}</span>`;for(const e of [p,...q('[id]',p)])idPage.set(e.id,i+1)});
 for(const e of q('.ref-page[data-target]'))if(idPage.has(e.dataset.target))e.textContent=String(idPage.get(e.dataset.target));for(const range of ranges)if(range.refs.every(e=>e.isConnected)&&idPage.has(range.start)&&idPage.has(range.end)){range.refs[0].textContent=String(idPage.get(range.start));range.refs[1].textContent=String(idPage.get(range.end))}
 const contentErrors=[...beforeText].filter(([id,text])=>(!document.getElementById(id)||contentText(document.getElementById(id))!==text)).map(([id])=>id);
 const missingIDs=beforeIDs.filter(id=>!document.getElementById(id)),missingLinks=beforeLinks.filter(href=>!q('a[href]').some(a=>a.getAttribute('href')===href));
 const ids=q('[id]').map(e=>e.id),duplicates=ids.filter((id,i)=>ids.indexOf(id)!==i),brokenLinks=q('a[href^="#"]').filter(a=>!document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a=>a.hash);
 const chartErrors=[];for(const [i,d]of docs.entries()){const actual=document.getElementById(i?'BRD-GANTT-2026-11-23':'BRD-GANTT-2026-11-16');const signature=root=>q('g[data-workstream]',root).map(g=>({name:g.dataset.workstream,start:g.dataset.start,end:g.dataset.end,weeks:g.dataset.sourceWeeks,text:normal(g.textContent),bars:q('rect,path',g).map(e=>e.outerHTML)}));if(JSON.stringify(signature(d))!==JSON.stringify(signature(actual)))chartErrors.push(i);for(const cls of ['fact'])if(q('.'+cls,d).map(x=>normal(x.textContent)).join('|')!==q('.'+cls,actual).map(x=>normal(x.textContent)).join('|'))chartErrors.push(i+' facts');}
 const scheduleChanges=recorded.flatMap(r=>{const e=document.querySelector('[data-content-record="'+r.id+'"]');return e&&normal(e.textContent)===r.text?[]:[{...r,status:e?'updated schedule wording':'withdrawn schedule',after:e?normal(e.textContent):null}]});const unexpectedRecords=scheduleChanges.filter(r=>!scheduleIDs.has(r.page));
 const staleDates=[];for(const p of final)if(/31\s*Dec(?:ember)?/.test(p.querySelector('.content').textContent))staleDates.push(p.id);
 return{pages:final.length,contentErrors,missingIDs,missingLinks,duplicates,brokenLinks,chartErrors,unexpectedRecords,staleDates,scheduleChanges,notes,positions:final.filter(p=>p.dataset.ganttIntegration).map(p=>({id:p.id,page:Number(p.dataset.page),land:p.classList.contains('gantt-scenario-page')})),pageMap:final.map(p=>({id:p.id,page:Number(p.dataset.page),origins:p.dataset.originalPages||''}))};
}
async function syncTechnical({beforeMarkup,afterMarkup}){
 if(document.querySelector('.gantt-technical-reference')){const pages=[...document.querySelectorAll('main>section.page')];return{pages:pages.length,missingIDs:[],contentErrors:[],staleDates:pages.filter(p=>/31\s*Dec(?:ember)?/.test(p.querySelector('.content').textContent)).map(p=>p.id),positions:[],pageMap:pages.map(p=>({id:p.id,page:Number(p.dataset.page)})),changes:[]};}
 const q=(s,r=document)=>[...r.querySelectorAll(s)],normal=s=>s.replace(/\s+/g,' ').trim(),originalPages=q('main>section.page'),ids=q('[id]').map(e=>e.id),changes=[];
 const contentErrors=[];
 for(const id of ['TDD-SETUP-READINESS','RES-DELIVERY','TDD-DELIVERY-EXIT']){const current=document.getElementById(id),before=new DOMParser().parseFromString(beforeMarkup[id],'text/html').querySelector('.content'),after=new DOMParser().parseFromString(afterMarkup[id],'text/html').querySelector('.content');if(!current||normal(current.querySelector('.content').textContent)!==normal(before.textContent))throw Error('Technical source differs from master: '+id);current.querySelector('.content').replaceWith(document.importNode(after,true));changes.push(id)}
 const target=document.getElementById('TDD-SETUP-READINESS').querySelector('.content');
 for(const id of ['TDD-GANTT','TDD-MILESTONES','TDD-MILESTONES-2']){const old=document.getElementById(id);if(!old)continue;for(const e of [old,...q('[id]',old)]){const a=document.createElement('span');a.id=e.id;a.className='layout-section-anchor';target.append(a)}old.remove()}
 const note=document.createElement('aside');note.className='enterprise-note enterprise-blue gantt-technical-reference';note.innerHTML='<strong>Delivery planning is in the BRD</strong><p>Use the <a href="02_AIAE_Business_Requirements.html#BRD-DELIVERY-SCENARIOS">two delivery scenarios and landscape Gantt charts</a>, and the <a href="02_AIAE_Business_Requirements.html#TDD-MILESTONES">M0–M8 milestone exit criteria</a> in Business Requirements.</p>';target.append(note);
 const style=document.createElement('style');style.id='gantt-technical-reference-style';style.textContent='html body #document .gantt-technical-reference{margin-top:4mm!important;padding:3mm!important}html body #document .gantt-technical-reference p{font-size:10pt!important;line-height:1.4!important;margin:1.5mm 0 0!important}';document.head.append(style);
 const pages=q('main>section.page'),idPage=new Map;pages.forEach((p,i)=>{p.dataset.page=String(i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${pages.length}</span>`;for(const e of [p,...q('[id]',p)])idPage.set(e.id,i+1)});for(const e of q('.ref-page[data-target]'))if(idPage.has(e.dataset.target))e.textContent=String(idPage.get(e.dataset.target));
 const missingIDs=ids.filter(id=>!document.getElementById(id)),staleDates=pages.filter(p=>/31\s*Dec(?:ember)?/.test(p.querySelector('.content').textContent)).map(p=>p.id);
 for(const p of originalPages){if(['TDD-GANTT','TDD-MILESTONES','TDD-MILESTONES-2',...changes].includes(p.id)||p.id.endsWith('contents'))continue;const old=p.querySelector('.content');if(!old?.isConnected)contentErrors.push(p.id)}
 return{pages:pages.length,missingIDs,staleDates,contentErrors,positions:[],pageMap:pages.map(p=>({id:p.id,page:Number(p.dataset.page)})),changes};
}
async function main(){fs.mkdirSync(out,{recursive:true});const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});try{
 const canonical=await browser.newPage();const canonicalBackup=path.join(reviewed,'source/before_gantt_reviewed.html');if(!fs.existsSync(canonicalBackup))fs.copyFileSync(documents[0][1],canonicalBackup);await canonical.goto('file://'+canonicalBackup);const detailMarkup=await canonical.locator('#TDD-MILESTONES,#TDD-MILESTONES-2').evaluateAll(es=>es.map(e=>e.outerHTML));if(detailMarkup.length!==2)throw Error('Canonical milestone criteria missing');await canonical.close();
 for(const [label,file]of documents){const backup=path.join(reviewed,'source/before_gantt_'+label+'.html');if(!fs.existsSync(backup))fs.copyFileSync(file,backup);const page=await browser.newPage({viewport:{width:1200,height:1300},deviceScaleFactor:1.5});await page.goto('file://'+file);await page.emulateMedia({media:'print'});await page.evaluate(()=>document.fonts.ready);const result=await page.evaluate(integrate,{charts,css,detailMarkup});for(const key of ['contentErrors','missingIDs','missingLinks','duplicates','brokenLinks','chartErrors','unexpectedRecords','staleDates'])if(result[key].length)throw Error(label+' '+key+': '+JSON.stringify(result[key]).slice(0,1000));const freezeTools=require('./add_aiae_tentative_freeze.cjs');result.tentativeFreeze=await page.evaluate(freezeTools.applyTentativeFreeze,{freeze:freezeTools.freeze,css:freezeTools.css});fs.writeFileSync(path.join(out,label+'.html'),await page.content());fs.writeFileSync(path.join(out,label+'-validation.json'),JSON.stringify(result,null,2));for(const id of ['BRD-contents','BRD-DELIVERY-SCENARIOS','BRD-GANTT-2026-11-16','BRD-GANTT-2026-11-23','TDD-MILESTONES','TDD-MILESTONES-2','TDD-SETUP-READINESS','RES-DELIVERY','TDD-DELIVERY-EXIT']){const loc=page.locator('#'+id);if(await loc.count())await loc.screenshot({path:path.join(out,label+'-'+id+'.png')});}await page.pdf({path:path.join(out,label+'.pdf'),preferCSSPageSize:true,printBackground:true,tagged:true,outline:true,displayHeaderFooter:false,timeout:120000});console.log(JSON.stringify({label,pages:result.pages,positions:result.positions,scheduleChanges:result.scheduleChanges.length}));await page.close();}
 const technicalFile=path.join(suite,'04_AIAE_Technical_Details.html'),backup=path.join(reviewed,'source/before_gantt_technical.html');if(!fs.existsSync(backup))fs.copyFileSync(technicalFile,backup);const page=await browser.newPage({viewport:{width:1200,height:1300},deviceScaleFactor:1.5}),compare=await browser.newPage();const beforeMarkup={},afterMarkup={};for(const [file,store]of [[path.join(reviewed,'source/before_gantt_repository.html'),beforeMarkup],[path.join(out,'repository.html'),afterMarkup]]){await compare.goto('file://'+file);for(const id of ['TDD-SETUP-READINESS','RES-DELIVERY','TDD-DELIVERY-EXIT'])store[id]=await compare.locator('#'+id).evaluate(e=>e.outerHTML)}await compare.close();await page.goto('file://'+technicalFile);await page.emulateMedia({media:'print'});await page.evaluate(()=>document.fonts.ready);const result=await page.evaluate(syncTechnical,{beforeMarkup,afterMarkup});if(result.missingIDs.length||result.staleDates.length||result.contentErrors.length)throw Error('Technical schedule synchronization failed');fs.writeFileSync(path.join(out,'technical.html'),await page.content());fs.writeFileSync(path.join(out,'technical-validation.json'),JSON.stringify(result,null,2));for(const id of ['TDD-SETUP-READINESS','RES-DELIVERY','TDD-DELIVERY-EXIT'])await page.locator('#'+id).screenshot({path:path.join(out,'technical-'+id+'.png')});await page.pdf({path:path.join(out,'technical.pdf'),preferCSSPageSize:true,printBackground:true,tagged:true,outline:true,displayHeaderFooter:false,timeout:120000});console.log(JSON.stringify({label:'technical',pages:result.pages}));await page.close();
 }finally{await browser.close()}}
module.exports={integrate,css,charts};
if(require.main===module)main().catch(e=>{console.error(e);process.exit(1)});
