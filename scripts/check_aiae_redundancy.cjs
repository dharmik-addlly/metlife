const fs=require('fs'),path=require('path'),{chromium}=require('../docs/aiae/india_prototype/node_modules/playwright-core');
const root='/tmp/aiae-redundancy-review/output';
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});try{
 for(const label of ['reviewed','repository','prd','brd','architecture','technical']){
   const p=await browser.newPage({viewport:{width:1200,height:1300},deviceScaleFactor:1.4});await p.goto('file://'+path.join(root,label+'.html'));const result={};
   for(const media of ['screen','print']){
     await p.emulateMedia({media});await p.evaluate(()=>document.fonts.ready);
     result[media]=await p.evaluate(()=>{
       const q=(s,r=document)=>[...r.querySelectorAll(s)],pages=q('main>section.page'),errors=[];
       for(const [i,page]of pages.entries()){
         const c=page.querySelector('.content'),footer=page.querySelector('.pf').getBoundingClientRect();
         const nodes=[c,...q('*',c)].filter(e=>!e.closest('svg')&&!['STYLE','SCRIPT'].includes(e.tagName)&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden'&&e.getBoundingClientRect().width&&e.getBoundingClientRect().height);
         const bottom=Math.max(...nodes.map(e=>e.getBoundingClientRect().bottom)),clipped=nodes.filter(e=>/hidden|clip/.test(getComputedStyle(e).overflow)&&(e.scrollHeight-e.clientHeight>3||e.scrollWidth-e.clientWidth>3));
         const horizontal=nodes.filter(e=>e.getBoundingClientRect().right>page.getBoundingClientRect().right+2||e.getBoundingClientRect().left<page.getBoundingClientRect().left-2);
         if(bottom>footer.top-3||clipped.length||horizontal.length||page.scrollWidth-page.clientWidth>2||page.scrollHeight-page.clientHeight>2)errors.push({page:i+1,id:page.id,title:c.querySelector('h1')?.textContent,clearanceMM:Math.round((footer.top-bottom)*25.4/96*10)/10,clipped:clipped.map(e=>({tag:e.tagName,cls:e.className,dx:e.scrollWidth-e.clientWidth,dy:e.scrollHeight-e.clientHeight})),horizontal:horizontal.map(e=>e.tagName),overflowY:page.scrollHeight-page.clientHeight,overflowX:page.scrollWidth-page.clientWidth});
       }
       const ids=q('[id]').map(e=>e.id),retiredScopeContent=pages.filter(p=>/\bG5\b|near.threshold|edge review|reference settings/i.test(p.querySelector('.content').textContent)||p.id==='PRD-JP-SETTINGS').map(p=>p.id);
       return {pages:pages.length,errors,retiredScopeContent,duplicateIDs:ids.filter((id,i)=>ids.indexOf(id)!==i),brokenLinks:q('a[href^="#"]').filter(a=>!document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a=>a.hash),badFooters:pages.filter((p,i)=>p.querySelector('.pf').textContent!==`Page ${i+1} of ${pages.length}`).map(p=>p.id),badReferences:q('.ref-page[data-target]').filter(e=>{const target=document.getElementById(e.dataset.target)?.closest('section.page');return !target||e.textContent!==target.dataset.page;}).map(e=>({target:e.dataset.target,text:e.textContent})),unloadedImages:q('img').filter(e=>!e.complete||!e.naturalWidth).map(e=>e.src.slice(0,100))};
     });
   }
   fs.writeFileSync(path.join(root,label+'-render.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({label,...Object.fromEntries(Object.entries(result).map(([k,v])=>[k,v]))}));
   for(const id of ['SAD-CLI','SAD-STACK-INFRA','INFRA-appendix','INFRA-AIAE','INFRA-POC','OOS-appendix','PRD-platform-scope','PRD-scope','PRD-business-scope','ED-19','ED-21','ED-34','ED-48','SAD-contents','TDD-contents','SAD-MODELS','PRD-contents','PRD-JP-OVERVIEW','PRD-JP-INTAKE','PRD-JP-ROUTES-1','PRD-JP-ROUTES-2','PRD-JP-CONTENT','PRD-JP-GATES','PRD-JP-CONTACT','PRD-JP-REVIVAL','PRD-JP-HANDOFF','PRD-JP-OPERATIONS','PRD-JP-ADMIN','PRD-JP-COVERAGE'])if(await p.locator('#'+id).count())await p.locator('#'+id).screenshot({path:path.join(root,label+'-'+id+'.png')});
   await p.close();
 }
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exit(1)});
