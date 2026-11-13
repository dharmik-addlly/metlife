const fs=require('fs'),path=require('path');
const {chromium}=require('../docs/aiae/india_prototype/node_modules/playwright-core');
const edits=require('./aiae_clarity_edits.cjs'),{pages:japanPages}=require('./aiae_japan_prd_content.cjs');
const workspace=path.resolve(__dirname,'..'),suite=path.join(workspace,'docs/aiae/blueprint/Four_Document_Suite_V0.1');
const reviewed='/Users/sahilsingh/Documents/AIAE_master_signoff_document';
const output='/tmp/aiae-clarity-review/output';
const prefix='html body #document:not(#er1):not(#er2):not(#er3):not(#er4):not(#er5):not(#er6):not(#er7):not(#er8):not(#gantt-override):not(#clarity-override)';
const css=`
/* Use the existing Arial fallback consistently; the embedded Inter font corrupts PDF copy/search. */
${prefix} .page * {font-family:Arial,"Hiragino Kaku Gothic ProN","Yu Gothic",sans-serif!important;font-variant-numeric:normal!important;font-feature-settings:normal!important;}
${prefix} .page :is(code,pre,kbd,samp), ${prefix} .page :is(code,pre,kbd,samp) * {font-family:"SFMono-Regular",Consolas,"Liberation Mono",monospace!important;}
${prefix} > .jp-page {page:portrait!important;width:210mm!important;height:297mm!important;min-height:297mm!important;max-height:297mm!important;padding:25mm 17mm 20mm!important;box-sizing:border-box!important;overflow:visible!important;background:#fff!important;}
${prefix} > .jp-page {
 & .content {display:block!important;position:static!important;width:auto!important;height:auto!important;min-height:0!important;max-height:none!important;margin:0!important;padding:6mm 0 0!important;overflow:visible!important;font:10pt/1.43 Inter,"Segoe UI",Arial,sans-serif!important;color:#244b61!important;}
 & .content > .jp-kicker {font-size:8.5pt!important;line-height:1.3!important;letter-spacing:.055em!important;text-transform:uppercase!important;color:#087abd!important;margin:0 0 3mm!important;}
 & .content > h1 {font-size:22pt!important;line-height:1.14!important;letter-spacing:-.025em!important;color:#103f59!important;margin:0 0 4mm!important;padding:0!important;border:0!important;}
 & .content > h1::after {display:none!important;}
 & .content p {font-size:10pt!important;line-height:1.43!important;margin:0 0 3mm!important;padding:0!important;color:#244b61!important;}
 & .content h2 {font-size:11.3pt!important;line-height:1.3!important;color:#103f59!important;letter-spacing:0!important;border:0!important;background:none!important;padding:0!important;margin:0 0 1.7mm!important;}
 & .jp-status {font-size:9pt!important;color:#23755b!important;margin:0 0 4mm!important;}
 & .jp-requirements {margin:4mm 0!important;border-top:1px solid #b9d2e2!important;}
 & .jp-requirement {display:grid!important;grid-template-columns:40mm minmax(0,1fr)!important;gap:4mm!important;padding:4mm 0!important;border-bottom:1px solid #d4e2e9!important;break-inside:avoid!important;}
 & .jp-id {display:block!important;color:#087abd!important;font-size:8.5pt!important;font-weight:600!important;letter-spacing:.03em!important;margin:0 0 1.3mm!important;}
 & .jp-requirement p {margin:0 0 2mm!important;}
 & .jp-requirement p:last-child {margin:0!important;}
 & .jp-check {font-size:9.7pt!important;color:#3b5e55!important;}
 & .jp-check > b {color:#23755b!important;font-weight:600!important;}
 & .jp-term {white-space:nowrap!important;}
 & .jp-note {display:block!important;margin:4mm 0!important;padding:3mm 3.5mm!important;border:0!important;border-left:.65mm solid #087abd!important;border-radius:0!important;background:#f1f7fa!important;box-shadow:none!important;break-inside:avoid!important;}
 & .jp-note h2 {font-size:10.5pt!important;}
 & .jp-note p {font-size:9.7pt!important;line-height:1.4!important;margin:0!important;}
 & .jp-table {width:100%!important;table-layout:fixed!important;border-collapse:collapse!important;margin:4mm 0!important;border:0!important;border-radius:0!important;overflow:visible!important;background:#fff!important;box-shadow:none!important;}
 & .jp-table tr {border:0!important;border-radius:0!important;box-shadow:none!important;background:none!important;}
 & .jp-table tr::before, & .jp-table tr::after {display:none!important;content:none!important;}
 & .jp-table :is(th,td) {width:auto!important;text-align:left!important;vertical-align:top!important;border:0!important;border-bottom:1px solid #d4e2e9!important;border-radius:0!important;box-shadow:none!important;padding:2.5mm 2.7mm!important;background:#fff!important;font-size:10pt!important;line-height:1.4!important;color:#244b61!important;overflow-wrap:normal!important;}
 & .jp-table th:first-child {width:28%!important;}
 & .jp-table thead th {background:#103f59!important;color:#fff!important;font-size:8.8pt!important;font-weight:600!important;line-height:1.3!important;letter-spacing:.02em!important;}
 & .jp-table tbody th {font-weight:600!important;color:#103f59!important;background:#f3f7fa!important;}
 & .jp-flow {display:grid!important;grid-template-columns:repeat(4,minmax(0,1fr))!important;gap:5mm!important;list-style:none!important;padding:0!important;margin:5mm 0!important;counter-reset:jp-step;}
 & .jp-flow li {display:block!important;position:relative!important;margin:0!important;padding:3mm 0!important;border:0!important;border-top:.7mm solid #a3c5d9!important;background:none!important;}
 & .jp-flow li:not(:last-child)::after {content:'→'!important;position:absolute;right:-4mm;top:3mm;font-size:12pt;color:#6c91a5;}
 & .jp-flow b {display:block!important;font-size:11pt!important;color:#103f59!important;margin-bottom:1.5mm!important;}
 & .jp-flow span {font-size:9.5pt!important;line-height:1.35!important;display:block!important;}
 & .content > .jp-source {font-size:8.8pt!important;line-height:1.4!important;color:#486779!important;}
 & .ph {position:absolute!important;top:8mm!important;left:17mm!important;right:17mm!important;height:9mm!important;}
 & .pf {position:absolute!important;top:auto!important;bottom:14mm!important;left:17mm!important;right:17mm!important;height:7mm!important;}
}
${prefix} > #PRD-JP-ROUTES-1 .jp-table th:first-child {width:24%!important;}
${prefix} > #PRD-JP-GATES .jp-table th:first-child {width:25%!important;}
${prefix} > #PRD-contents .v24-toc-row {padding-top:3mm!important;padding-bottom:3mm!important;}
${prefix} > #PRD-JP-GATES .jp-requirement {padding:3mm 0!important;}
${prefix} > #PRD-JP-COVERAGE .jp-requirement {padding:3mm 0!important;}
${prefix} > #PRD-JP-COVERAGE .jp-table :is(th,td):first-child {width:27%!important;}
${prefix} > #PRD-JP-COVERAGE .jp-table :is(th,td):nth-child(2) {width:20%!important;}
${prefix} > #PRD-JP-COVERAGE .jp-table :is(th,td):last-child {width:53%!important;}
${prefix} > #RES-STACK:not(.ed-page) .content > p {margin-bottom:2.5mm!important;}
${prefix} > #RES-STACK:not(.ed-page) .content :is(th,td) {padding-top:2.1mm!important;padding-bottom:2.1mm!important;}
${prefix} > .clarity-application-controls .content :is(th,td) {padding-top:1.7mm!important;padding-bottom:1.7mm!important;}
@media print {${prefix} > .jp-page {box-shadow:none!important;}}
`;

async function applyClarity({edits,japanPages,css,prdMarkup,editorialCSS}){
 const q=(s,r=document)=>[...r.querySelectorAll(s)],normal=s=>s.replace(/\s+/g,' ').trim();
 const original=q('main>section.page'),oldIDs=q('[id]').map(e=>e.id);
 const oldText=new Map(original.map(p=>[p.id,normal(p.querySelector('.content').textContent)]));
 const oldRanges=q('.v24-toc-row').flatMap(a=>{const refs=q('.ref-page[data-range-reference]',a);return refs.length===2?[{refs,start:original[+refs[0].textContent-1]?.id,end:original[+refs[1].textContent-1]?.id}]:[]});
 const changes=[];
 if(prdMarkup){
   const oldPRD=original.filter(p=>p.dataset.partCode==='2'),template=oldPRD[0];
   if(!template)throw Error('PRD part missing');
   const fragment=new DOMParser().parseFromString('<main>'+prdMarkup+'</main>','text/html').querySelector('main');
   for(const p of [...fragment.children])template.before(document.importNode(p,true));
   oldPRD.forEach(p=>p.remove());
   if(!document.getElementById('enterprise-complete-editorial')){const s=document.createElement('style');s.id='enterprise-complete-editorial';s.textContent=editorialCSS;document.head.append(s);}
 }
 for(const edit of edits){
   const found=[];
   for(const p of q('main>section.page')){const walker=document.createTreeWalker(p.querySelector('.content'),NodeFilter.SHOW_TEXT);while(walker.nextNode()){const n=walker.currentNode;if(n.parentElement.closest('script,style,code,svg'))continue;if(n.textContent.includes(edit.from)&&!n.textContent.includes(edit.to)){n.textContent=n.textContent.split(edit.from).join(edit.to);found.push(p.id);}}}
   if(found.length)changes.push({...edit,pages:[...new Set(found)]});
 }
 const stack=document.getElementById('RES-STACK');
 if(stack&&!stack.classList.contains('ed-page')){
   const t=stack.querySelector('table'),dl=document.createElement('dl');dl.className='ed-records';dl.setAttribute('aria-label','Technology choice and required confirmation');
   if(t){for(const row of q('tbody>tr',t)){const cells=[...row.children],r=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');r.className='ed-record';dt.innerHTML=cells[0].innerHTML;dd.innerHTML=cells[1].innerHTML;r.append(dt,dd);dl.append(r);}t.replaceWith(dl);stack.classList.add('ed-page');changes.push({from:'Two-column stack table',to:'Technology decision register',reason:'Widen long specifications and remove print overflow without reducing text size.',pages:[stack.id]});}
   if(!document.getElementById('enterprise-complete-editorial')){const s=document.createElement('style');s.id='enterprise-complete-editorial';s.textContent=editorialCSS;document.head.append(s);}
 }
 const replaceLabel=(id,from,to)=>{const p=document.getElementById(id)?.closest('section.page');if(!p)return;const nodes=q('h1,h2,h3,b,strong,span',p.querySelector('.content'));const e=nodes.find(e=>!e.children.length&&normal(e.textContent)===from);if(e){e.textContent=to;changes.push({from,to,reason:'Clarify a process label.',pages:[p.id]});}};
 replaceLabel('TDD-REVIEWS','Bind','Link');
 replaceLabel('TDD-EVENTS','check and resolve','Confirm status');
 const japanContinuation=document.getElementById('TDD-JAPAN-UAT')?.closest('section.page');
 if(japanContinuation?.querySelector('.content>h1')?.textContent==='Japan parity and UAT baseline'){
   const h=q('.content>h2',japanContinuation).find(e=>e.textContent==='Japan language, comparability and UAT cases');
   if(h){const link=document.createElement('p');link.className='sa-caption';link.innerHTML='<a href="#TDD-JAPAN-UAT-NEXT">Continue: Japanese language, model comparison and UAT cases →</a>';h.replaceWith(link);const next=japanContinuation.nextElementSibling;if(next){const alias=document.createElement('span');alias.className='layout-section-anchor';alias.id='TDD-JAPAN-UAT-NEXT';next.querySelector('.content').append(alias);}changes.push({from:'Japan language, comparability and UAT cases',to:'Continue: Japanese language, model comparison and UAT cases →',reason:'Replace a stranded heading with a link to the continued section.',pages:[japanContinuation.id]});}
 }
 // These IDs are stable aliases in both the original and repaginated editions.
 for(const p of q('main>section.page')){
   const heading=p.querySelector('.content>h1')?.textContent;
   if(heading==='Generated POC · permission and content'&&!p.classList.contains('ed-page'))p.classList.add('clarity-application-controls');
   if(['Run queue and worker flow','Saved events and reconnect behaviour'].includes(heading)){
     const e=q('*',p.querySelector('.content')).find(e=>!e.children.length&&normal(e.textContent)==='check and resolve');
     if(e){e.textContent=heading.startsWith('Run queue')?'Verify outcome':'Confirm status';changes.push({from:'check and resolve',to:e.textContent,reason:'Use a short, specific process label.',pages:[p.id]});}
   }
   if(heading==='Development environment monitoring'){
     const e=q('.content thead th',p).find(e=>normal(e.textContent)==='Metric and alert');if(e){e.textContent='Proposed metric and alert';changes.push({from:'Metric and alert',to:e.textContent,reason:'Identify numerical alert targets as proposals.',pages:[p.id]});}
   }
   if(['From a request to a POC','Unavailable tools and human changes','Failed checks and returned findings'].includes(heading)){
     const e=q('.content p',p).find(e=>normal(e.textContent)==='Illustrative flow · Apply the request’s agreed rules and reviewers. Not a test result.');
     if(e){e.textContent='Illustrative engineering examples · Their S1–S6 labels are separate from Japan journey codes. Apply the agreed rules and reviewers; these are not test results.';changes.push({from:'Illustrative flow',to:e.textContent,reason:'Avoid confusing engineering example labels with Japan journey IDs.',pages:[p.id]});}
   }
 }
 // Add the Japan section once, retaining original stage requirements and their identifiers.
 if(document.getElementById('PRD-INTEGRATION')&&!document.getElementById('PRD-JP-OVERVIEW')){
   const template=document.getElementById('PRD-INTEGRATION'),anchor=template;
   for(const item of japanPages){
     const p=document.createElement('section');p.className='page suite-page prd-page jp-page';p.id=item.id;p.dataset.partCode='2';p.dataset.partLabel='Product Requirements';p.dataset.prdSection='04';p.dataset.clarityAddition='japan';
     p.append(template.querySelector('.ph').cloneNode(true));
     const c=document.createElement('div');c.className='content';c.innerHTML='<p class="jp-kicker">Product requirements / 04 · Japan POC features and journeys</p><h1>'+item.title+'</h1><p>'+item.intro+'</p>'+item.body;
     const walker=document.createTreeWalker(c,NodeFilter.SHOW_TEXT),textNodes=[];while(walker.nextNode())textNodes.push(walker.currentNode);
     for(const text of textNodes){const parts=text.textContent.split(/(最敬語|丁寧語|敬語|はい|イエス)/);if(parts.length===1)continue;const f=document.createDocumentFragment();parts.forEach((part,i)=>{if(i%2){const span=document.createElement('span');span.className='jp-term';span.textContent=part;f.append(span);}else f.append(document.createTextNode(part));});text.replaceWith(f);}
     p.append(c,template.querySelector('.pf').cloneNode(true));anchor.before(p);
   }
   const targets={'JP-04':'PRD-JP-ROUTES-1','JP-11':'PRD-JP-GATES','JP-27':'PRD-JP-ADMIN','JP-29':'PRD-JP-COVERAGE'};
   for(const [id,target]of Object.entries(targets)){const a=document.createElement('span');a.id=id;a.className='layout-section-anchor';document.getElementById(target).querySelector('.content').append(a);}
 }
 // Explicit product removals: retire the settings page and the fifth Japan gate.
 const retiredIDs=new Set(['PRD-JP-SETTINGS','JP-28']);
 const settings=document.getElementById('PRD-JP-SETTINGS');
 if(settings){settings.remove();changes.push({from:'Reference settings page (JP-28)',to:'Removed',reason:'Explicit user request.',pages:['PRD-JP-SETTINGS']});}
 for(const row of q('#PRD-JP-GATES tbody>tr'))if(/^G5\b/.test(normal(row.firstElementChild.textContent))){row.remove();changes.push({from:'Fifth Japan review gate',to:'Removed',reason:'Explicit user request.',pages:['PRD-JP-GATES']});}
 if(document.getElementById('PRD-contents')){
   const toc=document.getElementById('PRD-contents'),ref=toc.querySelector('a[href="#PRD-INTEGRATION"]');
   if(!toc.querySelector('a[href="#PRD-JP-OVERVIEW"]')){
     const a=ref.cloneNode(true);a.href='#PRD-JP-OVERVIEW';a.dataset.clarityToc='japan';a.querySelector('.v24-toc-label').innerHTML='<span aria-hidden="true" class="prd-toc-index">04</span>Japan POC features and journeys';a.querySelector('.prd-toc-range').innerHTML='<span class="ref-page" data-target="PRD-JP-OVERVIEW"></span><span aria-hidden="true">–</span><span class="ref-page" data-target="PRD-JP-COVERAGE"></span>';ref.before(a);
   }
   q('.prd-toc-index',toc).forEach((e,i)=>e.textContent=String(i+1).padStart(2,'0'));
   const groups={'PRD-INTEGRATION':['05','External integrations and dependencies'],'PRD-ACCEPTANCE':['06','Acceptance, quality and handover'],'PRD-QUALITY':['06','Acceptance, quality and handover'],'PRD-RULES':['07','Business rules'],'PRD-platform-scope':['08','Exclusions, product decisions and future scope'],'PRD-scope':['08','Exclusions, product decisions and future scope'],'PRD-business-scope':['08','Exclusions, product decisions and future scope'],'OOS-PRD-removals':['08','Exclusions, product decisions and future scope'],'PRD-glossary':['09','Glossary and definitions']};
   for(const [id,[number,label]]of Object.entries(groups)){const p=document.getElementById(id);if(!p)continue;p.dataset.prdSection=number;const k=p.querySelector('.prd-section-kicker');if(k)k.textContent=`Product requirements / ${number} · ${label}`;}
 }
 let style=document.getElementById('aiae-clarity-japan-style');if(!style){style=document.createElement('style');style.id='aiae-clarity-japan-style';document.head.append(style);}style.textContent=css;
 // Preserve earlier bookmarks when exporting the more readable PRD layout.
 const missingBefore=oldIDs.filter(id=>!document.getElementById(id));
 if(prdMarkup)for(const id of missingBefore.filter(id=>!retiredIDs.has(id))){const a=document.createElement('span');a.id=id;a.className='layout-section-anchor';document.getElementById('PRD-contents').querySelector('.content').append(a);}
 const final=q('main>section.page'),idPage=new Map;
 final.forEach((p,i)=>{p.dataset.page=String(i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${final.length}</span>`;for(const e of [p,...q('[id]',p)])idPage.set(e.id,i+1);});
 for(const range of oldRanges)if(range.refs.every(e=>e.isConnected)&&idPage.has(range.start)&&idPage.has(range.end)){range.refs[0].textContent=String(idPage.get(range.start));range.refs[1].textContent=String(idPage.get(range.end));}
 for(const r of q('.ref-page[data-target]'))if(idPage.has(r.dataset.target))r.textContent=String(idPage.get(r.dataset.target));
 const ids=q('[id]').map(e=>e.id),required=Array.from({length:30},(_,i)=>'JP-'+String(i+1).padStart(2,'0')).filter(id=>id!=='JP-28');
 return {pages:final.length,changes,retiredIDs:[...retiredIDs],missingIDs:oldIDs.filter(id=>!retiredIDs.has(id)&&!document.getElementById(id)),duplicates:ids.filter((x,i)=>ids.indexOf(x)!==i),brokenLinks:q('a[href^="#"]').filter(a=>!document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a=>a.hash),missingJapanRequirements:document.getElementById('PRD-INTEGRATION')?required.filter(id=>!document.getElementById(id)):[],pageMap:final.map((p,i)=>({page:i+1,id:p.id,originalPages:p.dataset.originalPages||'',title:p.querySelector('.content>h1')?.textContent})),audit:final.map((p,i)=>({page:i+1,id:p.id,title:p.querySelector('.content>h1')?.textContent,review:'Language, scope and information clarity',action:p.dataset.clarityAddition?'Added Japan detail':normal(p.querySelector('.content').textContent)!==oldText.get(p.id)?'Updated wording, references or structure':'Retained after review'}))};
}

async function main(){
 fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{
   let prdMarkup='';
   const legacyPage=await browser.newPage();await legacyPage.goto('file://'+path.join(suite,'01_AIAE_Product_Requirements.html'));
   const legacyPRDIDs=await legacyPage.locator('[id]').evaluateAll(es=>es.map(e=>e.id));await legacyPage.close();
   const documents=[['reviewed',path.join(reviewed,'AIAE_Master_Sign_Off.html')],['repository',path.join(suite,'AIAE_Master_Sign_Off.html')],['brd',path.join(suite,'02_AIAE_Business_Requirements.html')],['architecture',path.join(suite,'03_AIAE_Solution_Architecture.html')],['technical',path.join(suite,'04_AIAE_Technical_Details.html')]];
   for(const [label,file]of documents){
     const backup=path.join(reviewed,'source/before_clarity_'+label+'.html');if(!fs.existsSync(backup))fs.copyFileSync(file,backup);
     const p=await browser.newPage({viewport:{width:1200,height:1300},deviceScaleFactor:1.4});await p.goto('file://'+file);await p.emulateMedia({media:'print'});await p.evaluate(()=>document.fonts.ready);
     const result=await p.evaluate(applyClarity,{edits,japanPages,css,prdMarkup:label==='repository'?prdMarkup:null,editorialCSS:fs.readFileSync(path.join(reviewed,'source/editorial.css'),'utf8')});
     for(const k of ['missingIDs','duplicates','brokenLinks','missingJapanRequirements'])if(result[k].length)throw Error(label+' '+k+': '+JSON.stringify(result[k]));
     fs.writeFileSync(path.join(output,label+'.html'),await p.content());fs.writeFileSync(path.join(output,label+'-audit.json'),JSON.stringify(result,null,2));
     if(label==='reviewed'){
       prdMarkup=await p.locator('main>section.page[data-part-code="2"]').evaluateAll(es=>es.map(e=>e.outerHTML).join('\n'));
       const standalone=await p.evaluate(()=>{const d=document.implementation.createHTMLDocument('AIAE Lead Management POC · Product Requirements · V0.2');d.head.innerHTML=document.head.innerHTML;d.title='AIAE Lead Management POC · Product Requirements · V0.2';for(const a of document.body.attributes)d.body.setAttribute(a.name,a.value);const m=document.createElement('main');for(const a of document.querySelector('main').attributes)m.setAttribute(a.name,a.value);d.body.append(m);for(const p of document.querySelectorAll('main>section.page[data-part-code="2"]'))m.append(p.cloneNode(true));return '<!DOCTYPE html>'+d.documentElement.outerHTML;});
       fs.writeFileSync(path.join(output,'prd.html'),standalone);
     }
     console.log(JSON.stringify({label,pages:result.pages,edits:result.changes.length,changedPages:new Set(result.changes.flatMap(x=>x.pages)).size}));await p.close();
   }
   // Localise the PRD's cross-part references and restore legacy standalone bookmarks.
   const p=await browser.newPage();await p.goto('file://'+path.join(output,'prd.html'));
   const report=await p.evaluate(({legacy})=>{
     const pages=[...document.querySelectorAll('main>section.page')],idPage=new Map;pages.forEach((p,i)=>{p.dataset.page=String(i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${pages.length}</span>`;for(const e of [p,...p.querySelectorAll('[id]')])idPage.set(e.id,i+1);});
     for(const id of legacy)if(!document.getElementById(id)){const a=document.createElement('span');a.id=id;a.className='layout-section-anchor';document.getElementById('PRD-contents').querySelector('.content').append(a);idPage.set(id,2);}
     for(const a of document.querySelectorAll('a[href^="#"]')){const id=decodeURIComponent(a.hash.slice(1));if(!document.getElementById(id)){a.href='AIAE_Master_Sign_Off.html#'+id;const e=a.nextElementSibling;if(e?.classList.contains('ref-page'))e.remove();}}
     document.querySelector('#PRD-contents .v24-full-contents')?.remove();
     for(const r of document.querySelectorAll('.ref-page[data-target]'))if(idPage.has(r.dataset.target))r.textContent=String(idPage.get(r.dataset.target));else r.remove();
     return {pages:pages.length,missingIDs:legacy.filter(id=>!document.getElementById(id)),brokenLinks:[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a=>a.hash)};
   },{legacy:legacyPRDIDs.filter(id=>!['document','PRD-JP-SETTINGS','JP-28'].includes(id))});
   fs.writeFileSync(path.join(output,'prd.html'),await p.content());fs.writeFileSync(path.join(output,'prd-audit.json'),JSON.stringify(report,null,2));await p.close();console.log(JSON.stringify({label:'prd',...report}));
 }finally{await browser.close();}
}
module.exports={applyClarity,css,edits,japanPages};
if(require.main===module)main().catch(e=>{console.error(e);process.exit(1)});
