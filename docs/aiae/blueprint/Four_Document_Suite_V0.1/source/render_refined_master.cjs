// Paginate at existing semantic boundaries, rebuild every page reference, then render.
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const suite=path.resolve(__dirname,'..');
const root=path.resolve(suite,'../../../..');
const {chromium}=require(path.join(root,'docs/aiae/india_prototype/node_modules/playwright-core'));
const dir=path.join(suite,'Final_V0.2');
const name='AIAE_Master_Blueprint_V0.2_Refined';

(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try {
 const page=await browser.newPage({viewport:{width:1400,height:1200}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(path.join(dir,name+'.html')).href);
 await page.evaluate(()=>document.fonts.ready);
 await page.emulateMedia({media:'print'});
 const pagination=await page.evaluate(()=>{
  const all=()=>[...document.querySelectorAll('main > section.page')];
  function bottom(p){return Math.max(...[...p.querySelectorAll('.content,.content *')].filter(e=>!e.closest('svg')&&getComputedStyle(e).position!=='absolute'&&getComputedStyle(e).display!=='none').map(e=>e.getBoundingClientRect()).filter(r=>r.width&&r.height).map(r=>r.bottom));}
  function overflow(p){return bottom(p)>p.querySelector('.pf').getBoundingClientRect().top-10;}
  const tightened=[];const splits=[];
  for(const p of all())if(overflow(p)){p.classList.add('layout-tight');tightened.push(p.id);}
  function cleanClone(e,deep=false){const n=e.cloneNode(deep);n.removeAttribute('id');n.querySelectorAll('[id]').forEach(e=>e.removeAttribute('id'));return n;}
  function splitContainer(el,y){
    if(el.tagName==='TABLE'){
      const bodies=[...el.tBodies];
      const rows=bodies.flatMap(b=>[...b.rows]);
      if(rows.length<2)return null;
      let at=1;
      for(let i=1;i<rows.length;i++)if(Math.abs(rows[i].getBoundingClientRect().top-y)<Math.abs(rows[at].getBoundingClientRect().top-y))at=i;
      const tail=cleanClone(el);for(const c of el.children)if(['THEAD','COLGROUP'].includes(c.tagName))tail.append(cleanClone(c,true));
      const body=document.createElement('tbody');tail.append(body);rows.slice(at).forEach(r=>body.append(r));
      // Repeat any table group heading necessary to interpret continuation rows.
      if(rows[at].querySelector('td')&&at>0){const group=rows.slice(0,at).reverse().find(r=>r.querySelector('th[colspan]'));if(group)body.prepend(cleanClone(group,true));}
      return tail;
    }
    const children=[...el.children];if(!children.length)return null;
    const large=children.find(c=>{const r=c.getBoundingClientRect();return r.top<y&&r.bottom>y&&r.height>160&&!['SVG','FIGURE','P','LI','ARTICLE'].includes(c.tagName.toUpperCase());});
    if(large){const remainder=splitContainer(large,y);if(remainder){const tail=cleanClone(el);tail.append(remainder);let n=large.nextElementSibling;while(n){let next=n.nextElementSibling;tail.append(n);n=next;}return tail;}}
    if(children.length<2)return null;
    const starts=children.map(c=>c.getBoundingClientRect().top);let at=1;
    for(let i=1;i<children.length;i++)if(Math.abs(starts[i]-y)<Math.abs(starts[at]-y))at=i;
    if(at>1&&/^H[2-6]$/.test(children[at-1].tagName))at--;
    const tail=cleanClone(el);children.slice(at).forEach(c=>tail.append(c));return tail;
  }
  let sequence=0;
  for(let pass=0;pass<5;pass++){
    const bad=all().filter(overflow);if(!bad.length)break;
    for(const p of bad){
      if(p.id==='SAD-DIAGRAM')throw Error('Architecture plate overflow requires explicit correction');
      const c=p.querySelector('.content');const heading=c.querySelector('h1');
      const body=document.createElement('div');body.className='pagination-body';
      [...c.children].filter(e=>e!==heading&&!e.classList.contains('refinement-eyebrow')).forEach(e=>body.append(e));c.append(body);
      const bounds=body.getBoundingClientRect();const y=bounds.top+(bottom(p)-bounds.top)*.53;
      const tail=splitContainer(body,y);if(!tail)throw Error('Cannot split '+p.id);
      const cont=p.cloneNode(false);cont.id=p.id+'-continued-'+(++sequence);cont.dataset.continuationOf=p.dataset.continuationOf||p.id;
      cont.append(p.querySelector('.ph').cloneNode(true));
      const nc=c.cloneNode(false);const eyebrow=c.querySelector('.refinement-eyebrow');if(eyebrow)nc.append(eyebrow.cloneNode(true));
      const nh=heading.cloneNode(true);nh.textContent=heading.textContent.replace(/ · continued$/,'')+' · continued';nc.append(nh);
      [...tail.children].forEach(e=>nc.append(e));cont.append(nc);cont.append(p.querySelector('.pf').cloneNode(true));p.after(cont);
      [...body.children].forEach(e=>c.insertBefore(e,body));body.remove();
      splits.push({section:cont.dataset.continuationOf,continuation:cont.id});
    }
  }
  if(all().some(overflow))throw Error('Unresolved print overflow: '+all().filter(overflow).map(p=>p.id));
  const pages=all(),numbers=new Map(pages.map((p,i)=>[p.id,i+1]));
  function targetPage(id){return document.getElementById(id)?.closest('section.page');}
  function pageNum(id){const p=targetPage(id);return p?numbers.get(p.id):null;}
  function lastNum(id){const matching=pages.filter(p=>p.id===id||p.dataset.continuationOf===id);return matching.length?numbers.get(matching.at(-1).id):pageNum(id);}
  pages.forEach((p,i)=>{p.dataset.page=i+1;p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${pages.length}</span>`;});
  for(const e of document.querySelectorAll('.ref-page'))e.textContent=pageNum(e.dataset.target);
  // Contents ranges are calculated from current order, including all continuation pages.
  for(const nav of document.querySelectorAll('.suite-toc')){
    const anchors=[...nav.querySelectorAll(':scope > a')].filter(a=>targetPage(a.hash.slice(1)));
    anchors.forEach((a,i)=>{
      const target=targetPage(a.hash.slice(1));const start=pageNum(target.id);
      const next=anchors[i+1]?pageNum(anchors[i+1].hash.slice(1)):null;
      const inPart=pages.filter(p=>p.dataset.partCode===target.dataset.partCode);
      const end=next&&next>start?next-1:numbers.get(inPart.at(-1).id);
      const label=a.querySelector('b');if(label)label.textContent=end>start?`Pages ${start}–${end} →`:`Page ${start} →`;
    });
  }
  for(const a of document.querySelectorAll('.master-toc > a')){
    const p=targetPage(a.hash.slice(1));if(!p)continue;
    const same=pages.filter(n=>n.dataset.partCode===p.dataset.partCode);
    const start=numbers.get(same[0].id),end=numbers.get(same.at(-1).id);
    const detail=a.querySelector('p');detail.textContent=detail.textContent.replace(/\s*·\s*(?:\d+ retained pages\s*·\s*)?Pages? \d+(?:–\d+)?/g,'')+` · Pages ${start}–${end}`;
  }
  const japan=document.querySelector('#MASTER-contents a[href="#JAPAN-capabilities-1"]');
  if(japan)japan.textContent=`Technical Design: Japan POC capability matrix · Pages ${pageNum('JAPAN-capabilities-1')}–${lastNum('JAPAN-capabilities-3')} →`;
  // No source-local HTML navigation or removed-register targets may survive.
  return{pages:pages.length,tightened,splits,page_map:pages.map(p=>({id:p.id,page:numbers.get(p.id),section:p.dataset.section,part:p.dataset.partLabel,title:p.querySelector('h1')?.textContent}))};
 });
 const html=await page.content();fs.writeFileSync(path.join(dir,name+'.html'),'<!DOCTYPE html>\n'+html.replace(/^<!DOCTYPE html>\s*/i,''));
 // Reopen the saved artifact so exported PDF and diagnostics test the delivered HTML.
 await page.reload();await page.evaluate(()=>document.fonts.ready);
 const checks=await page.evaluate(()=>{
  const pages=[...document.querySelectorAll('main > section.page')];const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
  const broken=[...document.querySelectorAll('a[href^="#"]')].filter(a=>a.hash.length>1&&!document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a=>a.hash);
  return{duplicate_ids:ids.filter((id,i)=>ids.indexOf(id)!==i),broken_anchors:broken,missing_images:[...document.images].filter(i=>!i.complete||!i.naturalWidth).length,continuous_numbers:pages.every((p,i)=>p.querySelector('.pf').textContent===`Page ${i+1} of ${pages.length}`),removed_register_pages:pages.filter(p=>p.id.startsWith('RES-REGISTER-')).length,signoff_versions:[...document.querySelectorAll('[data-label="Version"]')].map(e=>e.textContent),signoff_decisions:[...document.querySelectorAll('[data-label="Decision"]')].map(e=>e.textContent)};
 });
 const geometry={};
 for(const media of ['print','screen']){
  await page.emulateMedia({media});
  geometry[media]=await page.evaluate(()=>[...document.querySelectorAll('main > section.page')].flatMap(p=>{
   const r=p.getBoundingClientRect(),f=p.querySelector('.pf').getBoundingClientRect(),n=p.querySelector('.page-number').getBoundingClientRect();
   const rs=[...p.querySelectorAll('.content,.content *')].filter(e=>!e.closest('svg')&&getComputedStyle(e).position!=='absolute'&&getComputedStyle(e).display!=='none').map(e=>e.getBoundingClientRect()).filter(r=>r.width&&r.height);
   const max=Math.max(...rs.map(r=>r.bottom)),right=Math.max(...rs.map(r=>r.right));
   return max>f.top-3||right>r.right+2||p.scrollHeight>p.clientHeight+3||Math.abs(n.left+n.right-f.left-f.right)>2?[{id:p.id,overFooter:Math.round(max-f.top),overRight:Math.round(right-r.right),scroll:p.scrollHeight-p.clientHeight}]:[];
  }));
 }
 const responsive={};
 for(const width of [390,700]){await page.setViewportSize({width,height:1000});responsive[width]=await page.evaluate(()=>[...document.querySelectorAll('main > section.page')].filter(p=>p.scrollWidth>p.clientWidth+2).map(p=>p.id));}
 await page.setViewportSize({width:1400,height:1200});await page.emulateMedia({media:'print'});
 await page.pdf({path:path.join(dir,name+'.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false});
 const report={pagination,checks,geometry,responsive,errors};fs.writeFileSync(path.join(dir,'review/Final_Validation.json'),JSON.stringify(report,null,2));
 console.log(JSON.stringify({pages:pagination.pages,continuations:pagination.splits.length,checks,geometry,responsive,errors},null,2));
 if(checks.duplicate_ids.length||checks.broken_anchors.length||checks.missing_images||!checks.continuous_numbers||geometry.print.length||geometry.screen.length||Object.values(responsive).some(a=>a.length)||errors.length)process.exitCode=1;
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
