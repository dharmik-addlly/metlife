/* Measure actual browser layout before accepting any consolidation. */
const fs=require('fs'),path=require('path');
const {chromium}=require(path.resolve(__dirname,'../../../india_prototype/node_modules/playwright-core'));
const ROOT=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{
  const page=await browser.newPage({viewport:{width:1400,height:1200}});
  await page.emulateMedia({media:'print'});
  await page.goto('file://'+path.join(ROOT,'AIAE_Master_Sign_Off.html'));await page.evaluate(()=>document.fonts.ready);
  const style=fs.readFileSync(path.join(__dirname,'master_layout_balance.css'),'utf8');
  const result=await page.evaluate(({style})=>{
   const oldStyle=document.getElementById('master-layout-balance-style');if(oldStyle)oldStyle.remove();
   const css=document.createElement('style');css.id='master-layout-balance-style';css.textContent=style;document.head.append(css);
   const report={before:document.querySelectorAll('main > section.page').length,merged:[],retainedSeparate:[],tableReflows:[],appendixIndexes:[]};
   const root=document.querySelector('main'),find=id=>root.querySelector(':scope > section.page#'+id);
   const norm=x=>x.textContent.replace(/\s+/g,' ').trim();
   const fits=p=>{
    const footer=p.querySelector('.pf').getBoundingClientRect(),pr=p.getBoundingClientRect();
    const boxes=[...p.querySelectorAll('.content,.content *')].filter(x=>!x.closest('svg')&&getComputedStyle(x).display!=='none'&&getComputedStyle(x).position!=='absolute').map(x=>x.getBoundingClientRect()).filter(x=>x.width&&x.height);
    return Math.max(...boxes.map(x=>x.bottom))<=footer.top-25&&Math.max(...boxes.map(x=>x.right))<=pr.right-10;
   };
   const anchor=(id,container)=>{const span=document.createElement('span');span.id=id;span.className='layout-section-anchor';span.dataset.layoutOrigin=id;container.prepend(span)};
   // Name/Purpose inventories use the same rows and readable type, distributed
   // evenly rather than leaving a third page with only a handful of entries.
   function repackStack(ids,newId,title,subtitle,firstCount){
    const originals=ids.map(find);if(originals.some(x=>!x))return;
    const rows=originals.flatMap((p,i)=>[...p.querySelectorAll('tbody > tr')].map((r,j)=>{const row=r.cloneNode(true);if(i>0&&j===0)anchor(p.id,row.firstElementChild);return row}));
    const a=originals[0].cloneNode(true),b=originals[0].cloneNode(true);b.id=newId;
    a.classList.add('balanced-stack');b.classList.add('balanced-stack');
    for(const [p,index]of [[a,0],[b,1]]){
      for(const n of [...p.querySelectorAll('[id]')])n.removeAttribute('id');
      p.querySelector('h1').textContent=title+(index?' · continued':'');
      const sub=p.querySelector('.content > h2');if(sub)sub.textContent=subtitle;
      if(index)for(const n of [...p.querySelectorAll('.content > p:not(.sa-kicker)')])n.remove();
      p.querySelector('tbody').replaceChildren(...(index?rows.slice(firstCount):rows.slice(0,firstCount)));
    }
    originals[0].before(a,b);for(const p of originals)p.remove();
    if(fits(a)&&fits(b))report.tableReflows.push({from:ids,to:[a.id,b.id],rows:rows.length});
    else{a.before(...originals);a.remove();b.remove();report.retainedSeparate.push({ids,reason:'Readable row layout needs separate pages'});}
   }
   repackStack(['SAD-CLI','SAD-STACK','SAD-STACK-CODE'],'SAD-STACK-CONTINUED','Technology stack · Backend','Backend libraries and tools',18);
   repackStack(['SAD-FRONTEND','SAD-FRONTEND-DATA','SAD-FRONTEND-TESTS'],'SAD-FRONTEND-CONTINUED','Technology stack · Frontend','Interface, data, build and testing',18);

   // Remove the repeated component column; retain its wording next to the tool
   // so all infrastructure needs remain visible in a two-column table.
   for(const pid of ['INFRA-AIAE','INFRA-POC']){
    const p=find(pid);if(!p||p.dataset.layoutInfra==='true')continue;
    const table=p.querySelector('table');if(!table||table.querySelectorAll('thead th').length!==3)continue;
    const heads=[...table.querySelectorAll('thead th')];heads[0].textContent='Name';heads[1].textContent='Purpose';heads[2].remove();
    for(const row of table.querySelectorAll('tbody tr')){
      const cells=[...row.children];if(cells.length===1){cells[0].colSpan=2;continue}
      const component=norm(cells[0]),name=cells[1].innerHTML,purpose=cells[2].innerHTML;
      cells[0].innerHTML=name;cells[0].dataset.component=component;
      const label=document.createElement('b');label.className='layout-component-purpose';label.textContent=component+': ';
      cells[1].replaceChildren(label);cells[1].insertAdjacentHTML('beforeend',purpose);cells[2].remove();
    }
    table.classList.add('infra-components');p.classList.add('layout-infra-table');p.dataset.layoutInfra='true';
   }

   // Fold short appendix indexes into their divider, rather than using two
   // almost-empty pages before the actual appendix begins.
   for(const [cid,tid]of [['INFRA-appendix','INFRA-contents'],['OOS-appendix','OOS-contents']]){
    const cover=find(cid),toc=find(tid);if(!cover||!toc)continue;
    const c=cover.querySelector('.content'),nav=toc.querySelector('nav');
    for(const el of [...c.querySelectorAll('.master-note,.master-links')])el.remove();
    anchor(tid,nav);c.append(nav);cover.classList.add('layout-appendix-index');cover.dataset.customContents='true';toc.remove();
    report.appendixIndexes.push({cover:cid,contents:tid});
   }

   function merge(aId,bId){
    const a=find(aId),b=find(bId);if(!a||!b||a.nextElementSibling!==b||a.dataset.partCode!==b.dataset.partCode)return;
    if(a.dataset.technicalChapter&&a.dataset.technicalChapter!==b.dataset.technicalChapter)return;
    const originalA=a.cloneNode(true),originalB=b.cloneNode(true),c=a.querySelector('.content'),d=b.querySelector('.content');
    const title=d.querySelector('h1')?.textContent||'';
    const headings=c.querySelectorAll('h1');if(headings.length!==1)return;
    // Duplicated setup/continuation wording is retained once.
    const existing=new Set([...c.querySelectorAll('p')].map(norm));
    for(const p of [...d.querySelectorAll('p')])if(existing.has(norm(p))||norm(p).startsWith('Continued.'))p.remove();
    for(const p of [...d.querySelectorAll('.td-kicker,.sa-kicker,.blueprint-page-kicker')])p.remove();
    const heading=d.querySelector('h1');if(heading)heading.remove();
    const first=d.querySelector('table'),last=[...c.querySelectorAll('table')].at(-1);
    let combined=false;
    if(first&&last&&norm(first.tHead)===norm(last.tHead)){
      const rows=[...first.querySelectorAll('tbody > tr')];
      if(rows.length){anchor(bId,rows[0].firstElementChild);last.tBodies[0].append(...rows);first.remove();combined=true;}
    }
    if(!combined){const h=document.createElement('h2');h.className='layout-merged-heading';h.textContent=title;h.id=bId;h.dataset.layoutOrigin=bId;c.append(h);}
    for(const child of [...d.children]){
      if(!norm(child)&&!child.querySelector('svg,img,[id]'))continue;
      c.append(child);
    }
    b.remove();a.classList.add('balanced-compact');
    // A full page still keeps a visible margin above the footer.
    if(fits(a)&&norm(c).split(/\s+/).length<=440){report.merged.push({into:aId,from:bId,tableCombined:combined});}
    else{a.before(originalA,originalB);a.remove();report.retainedSeparate.push({ids:[aId,bId],reason:'Combined content would crowd the page'});}
   }
   const pairs=[
    ['TDD-SUMMARY','TDD-SETUP-READINESS'],['TDD-ORCHESTRATION','TDD-HOLD-ROUTING'],
    ['TDD-STAGE-CONTRACT','TDD-STAGE-BUILD-HANDOVER'],['TDD-SCHEMA','TDD-SCHEMA-EXECUTION'],
    ['TDD-MODEL','TDD-MODEL-QUALIFICATION'],['TDD-EXTERNAL-CONTRACT','TDD-API-BOUNDARIES'],
    ['TDD-MOCK-APIS','TDD-MOCK-API-RESULTS'],['TDD-SANDBOX','TDD-EXECUTION-LIFECYCLE'],
    ['TDD-PERMISSIONS','TDD-ENGINEERING-PERMISSIONS'],['TDD-THREATS','TDD-THREATS-EXECUTION'],
    ['RES-JAPAN','TDD-JAPAN-UAT'],['TDD-BENCHMARK','TDD-BENCHMARK-RECOVERY'],
    ['TDD-PROFILE','TDD-PROFILE-RECOVERY'],['TDD-RETENTION-CLASSES','TDD-RETENTION-EVIDENCE'],
    ['RES-DATA','TDD-DATA-LIFECYCLE'],['RES-DELIVERY','TDD-DELIVERY-EXIT'],
    ['TDD-DEPENDENCIES','TDD-DEPENDENCIES-RUNTIME'],['TDD-DEPENDENCIES-DELIVERY','TDD-DEPENDENCIES-OPERATING'],
    ['RES-OCASES','TDD-REPLAY-CASES-2'],['TDD-SIMULATION-CASES','TDD-SIMULATION-CASES-2'],
    ['TDD-CHANGE-CASES','TDD-CHANGE-CASES-2'],['TDD-CLI1','TDD-CLI-BUILD'],
    ['TDD-TRACE-PLATFORM-1','TDD-TRACE-PLATFORM-2'],['TDD-TRACE-PLATFORM-3','TDD-TRACE-PLATFORM-4'],
    ['TDD-TRACE-PLATFORM-3','TDD-TRACE-PLATFORM-5'],
    ['SAD-GUARDRAILS-BUILD','SAD-GUARDRAILS-HANDOVER'],['SAD-POC-GUARDS','SAD-POC-GUARDS-REVIEW'],
    ['SAD-EVALUATOR-STAGES','SAD-CHECK-EXAMPLE']
   ];
   for(const pair of pairs)merge(...pair);
   report.after=document.querySelectorAll('main > section.page').length;
   return report;
  },{style});
  const html=await page.content();fs.writeFileSync(path.join(ROOT,'AIAE_Master_Sign_Off.html'),html);
  fs.writeFileSync(path.join(ROOT,'AIAE_Layout_Rebalance_Changes.json'),JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result,null,2));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
