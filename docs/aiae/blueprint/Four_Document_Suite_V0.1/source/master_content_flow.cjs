/* Paginate related reference topics using rendered block and row measurements. */
const fs=require('fs'),path=require('path');
const {chromium}=require(path.resolve(__dirname,'../../../india_prototype/node_modules/playwright-core'));
const ROOT=path.resolve(__dirname,'..');
(async()=>{
const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
try{
const page=await browser.newPage({viewport:{width:1400,height:1200}});
await page.emulateMedia({media:'print'});
  await page.goto('file://'+path.join(ROOT,'AIAE_Master_Sign_Off.html'));await page.evaluate(()=>document.fonts.ready);
const report=await page.evaluate(style=>{
 document.getElementById('master-layout-balance-style').textContent=style;
 const root=document.querySelector('main'),results=[];
 for(const n of document.querySelectorAll('.layout-section-anchor[id$="-contents"]'))n.dataset.customContents='true';
 const pages=[...root.querySelectorAll(':scope > section.page')];
 const protectedPage=p=>!['3','4'].includes(p.dataset.partCode)||!p.querySelector('.sa-kicker,.td-kicker')||p.matches('.layout-flow,.land,.sa-stack-reference')||!!p.querySelector('svg,img,.tech-flow-card,.td-gantt,.tech-gantt');
 const chapter=p=>p.dataset.technicalChapter||p.dataset.saChapter;
 const groups=[];let group=[];
 for(const p of pages){if(protectedPage(p)){if(group.length)groups.push(group);group=[];continue}if(group.length&&(group.at(-1).nextElementSibling!==p||chapter(group[0])!==chapter(p)||group[0].dataset.partCode!==p.dataset.partCode)){groups.push(group);group=[]}group.push(p)}if(group.length)groups.push(group);
 const fits=p=>{const f=p.querySelector('.pf').getBoundingClientRect();return [...p.querySelectorAll('.content,.content *')].filter(x=>!x.closest('svg')&&getComputedStyle(x).position!=='absolute'&&getComputedStyle(x).display!=='none').every(x=>{const r=x.getBoundingClientRect();return !r.width||!r.height||r.bottom<=f.top-24})};
 for(const sources of groups){
  if(sources.length<2)continue;
  const template=sources[0],ch=chapter(template),part=template.dataset.partCode;
  const originalTitle=template.querySelector('.sa-kicker,.td-kicker').textContent.split('·').slice(1).join('·').trim();
  const output=[];let current,body,topic;
  function newPage(){
   current=template.cloneNode(false);current.id=(part==='4'?'TDD':'SAD')+'-layout-'+ch+'-'+sources[0].id+'-'+(output.length+1);current.classList.add('layout-flow');
   current.removeAttribute('data-source-id');current.dataset.layoutComposed='true';
   const ph=template.querySelector('.ph');if(ph)current.append(ph.cloneNode(true));
   body=document.createElement('div');body.className='content suite-copy';
   const kicker=template.querySelector('.sa-kicker,.td-kicker').cloneNode(true);body.append(kicker);
   const h=document.createElement('h1');h.textContent=originalTitle+(output.length?' · continued':'');body.append(h);
   current.append(body,template.querySelector('.pf').cloneNode(true));sources[0].before(current);output.push(current);topic=null;
  }
  function openTopic(source,continued=false){
   topic=document.createElement('article');topic.className='layout-topic';
   if(!continued){topic.id=source.id;topic.dataset.layoutOrigin=source.id}
   const h=document.createElement('h2');h.className='layout-topic-title';h.textContent=source.querySelector('h1').textContent+(continued?' · continued':'');topic.append(h);body.append(topic);
  }
  function appendBlock(block,source){
   topic.append(block);if(fits(current))return;
   block.remove();const empty=topic.children.length===1;
   if(empty)topic.remove();
   newPage();openTopic(source,!empty);topic.append(block);
   if(!fits(current))throw new Error('Oversized atomic block: '+source.id+' '+block.className);
  }
  newPage();
  try{
  for(const source of sources){
   openTopic(source);
   const units=[];
   function flatten(c){for(const el of [...c.children]){
    if(el.matches('.sa-kicker,.td-kicker,h1'))continue;
    if(el.matches('.blueprint-detail,.library-register')){flatten(el);continue}
    const clone=el.cloneNode(true);
    if(clone.matches('table')&&source.id.includes('LIB'))clone.classList.add('layout-library-table');
    if(clone.matches('table')&&source.id.includes('MOCK-API'))clone.classList.add('layout-payload-table');
    if(clone.matches('table')&&source.id==='TDD-DECISIONS')clone.classList.add('layout-decision-table');
    units.push(clone);
   }}flatten(source.querySelector('.content'));
   for(const unit of units){
    if(unit.matches('.td-process')){for(const [step,li] of [...unit.children].entries()){const list=unit.cloneNode(false);list.append(li);list.setAttribute('start',String(step+1));appendBlock(list,source)}continue}
    if(unit.tagName!=='TABLE'||!unit.tBodies.length){appendBlock(unit,source);continue}
    const rows=[...unit.tBodies[0].children];let fragment=null;
    const makeTable=()=>{const t=unit.cloneNode(true);t.tBodies[0].replaceChildren();topic.append(t);return t};
    fragment=makeTable();
    for(let i=0;i<rows.length;i++){
     const row=rows[i];fragment.tBodies[0].append(row);
     if(fits(current))continue;
     row.remove();
     // Move a single orphan row or group heading with the next row.
     const previous=fragment.tBodies[0].children;
     const carry=previous.length===1||previous.length&&previous[previous.length-1].children.length===1?[previous[previous.length-1]]:[];
     for(const r of carry)r.remove();
     if(!fragment.tBodies[0].children.length)fragment.remove();
     const empty=topic.children.length===1;if(empty)topic.remove();
     newPage();openTopic(source,!empty);fragment=makeTable();fragment.tBodies[0].append(...carry,row);
     if(!fits(current))throw new Error('Oversized table row: '+source.id);
    }
   }
  }
  if(output.length<sources.length){for(const p of sources)p.remove();results.push({sources:sources.map(p=>p.id),pages:output.map(p=>p.id),saved:sources.length-output.length});}
  else for(const p of output)p.remove();
  }catch(error){for(const p of output)p.remove();results.push({sources:sources.map(p=>p.id),retained:error.message});}
 }
 return {groups:results,pages:root.querySelectorAll(':scope > section.page').length};
},fs.readFileSync(path.join(__dirname,'master_layout_balance.css'),'utf8'));
fs.writeFileSync(path.join(ROOT,'AIAE_Master_Sign_Off.html'),await page.content());
fs.writeFileSync(path.join(ROOT,'AIAE_Layout_Flow_Changes.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
