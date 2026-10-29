/** Validate the v2.2 enterprise blueprint and optionally regenerate its PDF. */
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {chromium}=require(path.resolve(__dirname,'../../../india_prototype/node_modules/playwright-core'));
const folder=path.resolve(__dirname,'..');
const blueprint=path.join(folder,'AIAE Lead Nurturing Platform – Regional Pilot Blueprint v2.2.html');
const lifecycle=path.join(folder,'AIAE Complete Delivery Lifecycle Flow v2.2.html');
const checklist=path.resolve(folder,'../../../../MetLife_New_Use_Case_E2E_Checklist_v2.html');
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',args:['--allow-file-access-from-files']});
 const errors=[];
 try{
  const page=await browser.newPage({viewport:{width:1600,height:1200}});
  page.on('pageerror',e=>errors.push(e.message)); page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
  await page.goto(pathToFileURL(blueprint).href,{waitUntil:'load'}); await page.waitForTimeout(700); await page.emulateMedia({media:'print'});
  const result=await page.evaluate(()=>{
   const pages=[...document.querySelectorAll('section.page')],ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
   const duplicateIds=[...new Set(ids.filter((id,i)=>ids.indexOf(id)!==i))];
   const brokenAnchors=[...new Set([...document.querySelectorAll('a[href^="#"]')].map(a=>a.getAttribute('href')).filter(h=>h.length>1&&!document.getElementById(h.slice(1))))];
   const tocMismatches=[...document.querySelectorAll('.toc-entry[href^="#"]')].filter(a=>{const t=document.getElementById(a.hash.slice(1)),c=a.querySelector('.toc-num');return t&&c&&c.textContent.trim()!==String(pages.indexOf(t.closest('section.page'))+1)}).map(a=>a.textContent.trim());
   const overflows=pages.map((p,i)=>({page:i+1,id:p.id,vertical:p.scrollHeight-p.clientHeight,horizontal:p.scrollWidth-p.clientWidth})).filter(x=>x.vertical>3||x.horizontal>3);
   const images=[...document.querySelectorAll('section.page img')],unloadedImages=images.filter(i=>!i.complete||!i.naturalWidth).map(i=>i.getAttribute('src'));
   const actions=[...document.querySelectorAll('.applicability-matrix tbody tr')].map(r=>({n:Number((r.cells[0].textContent.match(/^\s*(\d+)/)||[])[1]),title:r.cells[0].querySelector('b')?.textContent.trim()}));
   const stageCards=[...document.querySelectorAll('.lifecycle-source-host')].flatMap(h=>[...h.shadowRoot.querySelectorAll('.h-stage')].map(s=>s.textContent.replace(/\s+/g,' ').trim()));
   const visibleText=document.body.innerText;
   return {pages:pages.length,sourcePages:document.querySelectorAll('main>section.page').length,duplicateIds,brokenAnchors,tocMismatches,overflows,unloadedImages,actionNumbers:actions.map(a=>a.n),actionTitles:actions.map(a=>a.title),stageCards,hosts:document.querySelectorAll('.lifecycle-source-host').length,shadowHosts:[...document.querySelectorAll('.lifecycle-source-host')].filter(h=>h.shadowRoot).length,agentSpecs:document.querySelectorAll('.agent-name').length,tableCount:document.querySelectorAll('section.page table').length,forbidden:{duplicatePlatformChecklist:!!document.getElementById('platform-checklist-01'),grammar:visibleText.includes('an system'),oldTitle:visibleText.includes('Regional Pilot Blueprint'),oldCostPage:visibleText.includes('Container Dev Environment and VM Cost'),oldSuccessPage:visibleText.includes('How AIAE Will Be Judged')},lastFooter:pages.at(-1)?.querySelector('.pf span:last-child')?.textContent};
  });
  const source=await browser.newPage(); await source.goto(pathToFileURL(lifecycle).href); await source.waitForTimeout(200);
  const sourceCards=await source.locator('#horizontalTrack .h-stage').evaluateAll(es=>es.map(e=>e.textContent.replace(/\s+/g,' ').trim())); await source.close();
  const check=await browser.newPage(); await check.goto(pathToFileURL(checklist).href);
  const sourceActions=await check.evaluate(()=>[...document.querySelectorAll('table')].slice(1).flatMap(t=>[...t.querySelectorAll('tbody tr')]).map(r=>({id:r.cells[0]?.textContent.trim(),title:r.cells[1]?.textContent.replace(/\s+/g,' ').trim()})).filter(x=>/^\d{2}$/.test(x.id))); await check.close();
  result.lifecycle={sourceStages:sourceCards.length,embeddedStages:result.stageCards.length,identical:sourceCards.length===result.stageCards.length&&sourceCards.every((v,i)=>v===result.stageCards[i])};
  result.checklist={sourceActions:sourceActions.length,matrixActions:result.actionNumbers.length,sourceNumbers:sourceActions.map(x=>Number(x.id)),matrixNumbers:result.actionNumbers,complete:sourceActions.length===45&&result.actionNumbers.length===45&&sourceActions.every((x,i)=>Number(x.id)===result.actionNumbers[i])};
  delete result.stageCards;
  result.browserErrors=errors;
  result.hashes={blueprint:sha(blueprint),lifecycle:sha(lifecycle),sourceChecklist:sha(checklist)};
  const failure=result.duplicateIds.length||result.brokenAnchors.length||result.tocMismatches.length||result.overflows.length||result.unloadedImages.length||errors.length||!result.lifecycle.identical||!result.checklist.complete||Object.values(result.forbidden).some(Boolean)||result.hosts!==result.shadowHosts||result.lastFooter!==`Page ${result.pages} of ${result.pages}`;
  if(process.argv.includes('--pdf')){
   await page.pdf({path:blueprint.replace(/\.html$/,'.pdf'),preferCSSPageSize:true,printBackground:true,tagged:true,outline:true}); result.pdfRegenerated=true; result.pdfBytes=fs.statSync(blueprint.replace(/\.html$/,'.pdf')).size;
  }
  const out=path.join(folder,'architecture-verification-v2.2.json');
  fs.writeFileSync(out,JSON.stringify({verifiedAt:new Date().toISOString(),status:failure?'failed':'passed',scope:'Blueprint structure, embedded lifecycle, source-checklist coverage, links, images, print layout and terminology checks. This does not claim implementation, integration, approval or production readiness.',...result},null,2)+'\n');
  console.log(JSON.stringify(result,null,2)); if(failure)process.exitCode=1;
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
