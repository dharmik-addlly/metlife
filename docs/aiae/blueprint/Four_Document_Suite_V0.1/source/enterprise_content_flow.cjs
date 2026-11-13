/* Recompose existing semantic topics, preserving content, row metadata and bookmarks. */
const fs=require('fs'),path=require('path');
const {chromium}=require(path.resolve(__dirname,'../../../india_prototype/node_modules/playwright-core'));
const root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{
  const page=await browser.newPage({viewport:{width:1400,height:1200}});
  await page.emulateMedia({media:'print'});
  await page.goto('file://'+path.join(root,'AIAE_Master_Sign_Off.html'));await page.evaluate(()=>document.fonts.ready);
  const report=await page.evaluate(()=>{
   const main=document.querySelector('main'),groups=[];let group=[];
   const chapter=p=>p.dataset.technicalChapter||p.dataset.saChapter;
   const eligible=p=>['3','4'].includes(p.dataset.partCode)&&p.matches('.layout-flow,.enterprise-page')&&!p.matches('.land')&&!p.querySelector('svg,img');
   for(const p of main.querySelectorAll(':scope > section.page')){
    if(!eligible(p)){if(group.length)groups.push(group);group=[];continue;}
    if(group.length&&(group.at(-1).nextElementSibling!==p||chapter(p)!==chapter(group[0])||p.dataset.partCode!==group[0].dataset.partCode)){groups.push(group);group=[];}
    group.push(p);
   }if(group.length)groups.push(group);
   const changes=[];
   const normal=t=>t.replace(/ · continued$/,'').trim();
   for(const sources of groups){
    if(sources[0].dataset.enterpriseReflow==='true')continue;
    const topics=[];
    const anchor=id=>{const e=document.createElement('span');e.className='layout-section-anchor';e.id=id;return e;};
    for(const source of sources){
     const content=source.querySelector('.content'),articles=[...content.querySelectorAll(':scope > .layout-topic')];
     const items=articles.length?articles:[content];let first=true;
     for(const article of items){
      const heading=article.querySelector(articles.length?':scope > .layout-topic-title':':scope > h1');
      if(!heading)continue;
      const title=normal(heading.textContent);
      let topic=topics.at(-1);
      if(!topic||topic.title!==title||article.id){topic={title,ids:[],blocks:[]};topics.push(topic);}
      if(first){topic.blocks.push(anchor(source.id));first=false;}
      if(article!==content&&article.id)topic.ids.push(article.id);
      const children=[...article.children].filter(e=>e!==heading&&!e.matches('.sa-kicker,.td-kicker,.blueprint-page-kicker'));
      for(const original of children){
       const block=original.cloneNode(true),last=topic.blocks.at(-1);
       // Rejoin table fragments of one logical table before measuring new pages.
       if(block.matches('table')&&last?.matches('table')&&block.tBodies.length&&last.tBodies.length&&block.tHead?.textContent===last.tHead?.textContent){
        last.tBodies[0].append(...[...block.tBodies[0].children]);continue;
       }
       if(block.matches('p')&&last?.matches('p')&&block.textContent===last.textContent)continue;
       topic.blocks.push(block);
      }
     }
    }
    // Empty legacy fragments carry bookmarks, never a meaningless chapter heading.
    for(let i=topics.length-1;i>=0;i--){
     const t=topics[i];if(t.blocks.some(b=>!b.matches('.layout-section-anchor')&&b.textContent.trim()))continue;
     const destination=topics[i+1]||topics[i-1];if(destination){destination.blocks.unshift(...t.ids.map(anchor),...t.blocks);topics.splice(i,1);}
    }
    const output=[],emitted=new Set();let current,body,active,activeSource;
    const template=sources[0],prefix=`ER-${template.dataset.partCode}-${chapter(template)}-${template.id}`;
    const fits=()=>{
     const limit=current.querySelector('.pf').getBoundingClientRect().top-19;
     return [...body.querySelectorAll('*')].filter(e=>!e.closest('svg')&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).position!=='absolute').every(e=>{const r=e.getBoundingClientRect();return !r.width||!r.height||r.bottom<=limit;});
    };
    function newPage(){
     current=template.cloneNode(false);current.id=prefix+'-'+(output.length+1);current.classList.add('layout-flow','enterprise-flow-page');
     current.classList.remove('enterprise-page');current.dataset.enterpriseReflow='true';current.removeAttribute('data-source-id');
     current.append(template.querySelector('.ph').cloneNode(true));body=document.createElement('div');body.className='content suite-copy';
     const kicker=template.querySelector('.sa-kicker,.td-kicker');if(kicker)body.append(kicker.cloneNode(true));
     body.append(document.createElement('h1'));current.append(body,template.querySelector('.pf').cloneNode(true));sources[0].before(current);output.push(current);active=null;
    }
    function openTopic(source,continued=false){
     active=document.createElement('article');active.className='layout-topic';
     const title=document.createElement('h2');title.className='layout-topic-title';title.textContent=source.title+(continued?' · continued':'');active.append(title);body.append(active);activeSource=source;
     if(body.querySelectorAll(':scope > .layout-topic').length===1)body.querySelector('h1').textContent=title.textContent;
    }
    function place(nodes,source){
     if(activeSource!==source||!active)openTopic(source,emitted.has(source));
     nodes.forEach(n=>active.append(n));
     if(fits()){if(nodes.some(n=>!n.matches('.layout-section-anchor')))emitted.add(source);return;}
     nodes.forEach(n=>n.remove());
     const empty=[...active.children].every(n=>n.matches('.layout-topic-title,.layout-section-anchor'));
     const carried=empty?[...active.querySelectorAll(':scope > .layout-section-anchor')]:[];
     if(empty)active.remove();
     // A full-height atom cannot be repaired by endlessly adding blank pages.
     if(!body.querySelector('.layout-topic'))throw Error('Atomic block exceeds page: '+source.title);
     newPage();openTopic(source,emitted.has(source));active.append(...carried,...nodes);
     if(!fits())throw Error('Oversized semantic block: '+source.title);
     emitted.add(source);
    }
    newPage();
    try{
     for(const topic of topics){
      openTopic(topic);const pending=topic.ids.map(anchor);let hasContent=false;
      for(let index=0;index<topic.blocks.length;index++){
       const block=topic.blocks[index];
       if(block.matches('p,h2,h3,.layout-section-anchor')){pending.push(block);continue;}
       if(block.matches('table')&&block.tBodies.length){
        const rows=[...block.tBodies[0].children];
        if(!rows.length)continue;
        let fragment=block.cloneNode(true);fragment.tBodies[0].replaceChildren();
        const minimum=Math.min(2,rows.length);fragment.tBodies[0].append(...rows.splice(0,minimum));
        place([...pending,fragment],topic);pending.length=0;hasContent=true;
        while(rows.length){
         const batch=rows.length===2?rows.splice(0,2):[rows.shift()];fragment.tBodies[0].append(...batch);
         if(fits())continue;
         batch.forEach(r=>r.remove());
         if(batch.length===1&&fragment.tBodies[0].children.length>2)batch.unshift(fragment.tBodies[0].lastElementChild);
         // Repeated table headers retain column meaning; no detached title/intro.
         newPage();openTopic(topic,true);fragment=block.cloneNode(true);fragment.removeAttribute('id');
         fragment.querySelectorAll('[id]').forEach(e=>e.removeAttribute('id'));fragment.tBodies[0].replaceChildren(...batch);
         active.append(fragment);if(!fits())throw Error('Oversized row: '+topic.title);
        }
        continue;
       }
       if(block.matches('.enterprise-flow,.td-process')){
        for(const li of [...block.children]){const list=block.cloneNode(false);list.append(li);place([...pending,list],topic);pending.length=0;hasContent=true;}
        continue;
       }
       place([...pending,block],topic);pending.length=0;hasContent=true;
      }
      if(pending.length)place(pending,topic);
     }
     for(const p of sources)p.remove();
     changes.push({sources:sources.map(p=>p.id),result:output.map(p=>p.id),topics:topics.map(t=>t.title)});
    }catch(error){
     for(const p of output)p.remove();
     changes.push({sources:sources.map(p=>p.id),retained:error.message});
    }
   }
   // Actual chapter endpoints, including physical continuations, drive each range.
   for(const [tocId,attribute,rangeClass] of [['TDD-contents','technicalChapter','td-toc-range'],['SAD-contents','saChapter','sa-toc-range']]){
    const toc=document.getElementById(tocId);if(!toc)continue;
    for(const [i,row]of [...toc.querySelectorAll('a.v24-toc-row')].entries()){
     const ch=String(i+1).padStart(2,'0'),pages=[...main.querySelectorAll(':scope > section.page')].filter(p=>p.dataset[attribute]===ch);
     if(!pages.length)continue;
     row.href='#'+pages[0].id;const range=row.querySelector('.'+rangeClass);range.replaceChildren();
     const ref=id=>{const e=document.createElement('span');e.className='ref-page';e.dataset.target=id;return e;};
     range.append(ref(pages[0].id));if(pages.length>1){const dash=document.createElement('span');dash.setAttribute('aria-hidden','true');dash.textContent='–';range.append(dash,ref(pages.at(-1).id));}
    }
   }
   return {pages:main.querySelectorAll(':scope > section.page').length,changes};
  });
  fs.writeFileSync(path.join(root,'AIAE_Master_Sign_Off.html'),await page.content());
  fs.writeFileSync(path.join(root,'AIAE_Enterprise_Flow_Validation.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
