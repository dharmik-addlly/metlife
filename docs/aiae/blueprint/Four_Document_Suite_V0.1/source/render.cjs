const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'../../../../..');
const out=path.resolve(__dirname,'..');
const {chromium}=require(path.join(root,'docs/aiae/india_prototype/node_modules/playwright-core'));
const manifest=JSON.parse(fs.readFileSync(path.join(out,'source_manifest.json')));
const selection=process.argv.find(x=>x.startsWith('--documents='))?.split('=')[1].split(',');
const entries={...manifest.documents,BPU:{file:'AIAE_Blueprint_Implementation_Update'}};
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 const reports=[];
 try {
  for(const [key,doc] of Object.entries(entries).filter(([key])=>!selection||selection.includes(key))) {
   const page=await browser.newPage({viewport:{width:1100,height:1280}});
   const errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.goto(pathToFileURL(path.join(out,doc.file+'.html')).href,{waitUntil:'load'});
   await page.evaluate(()=>document.fonts.ready);await page.emulateMedia({media:'print'});
   const result=await page.evaluate(()=>{
    const pages=[...document.querySelectorAll('main>section.page')];
    const ids=[...document.querySelectorAll('[id]')].map(x=>x.id);
    return {
     pages:pages.length,
     duplicates:ids.filter((id,i)=>ids.indexOf(id)!==i),
     brokenAnchors:[...document.querySelectorAll('a[href^="#"]')].map(a=>a.getAttribute('href')).filter(h=>!document.getElementById(h.slice(1))),
     badImages:[...document.images].filter(x=>!x.complete||!x.naturalWidth).map(x=>x.src.slice(0,100)),
     localLinks:[...document.querySelectorAll('a[href]')].map(a=>a.getAttribute('href')).filter(h=>!/^#|^https?:|^mailto:|^javascript:/.test(h)),
     layout:pages.map((p,i)=>{
      const box=p.getBoundingClientRect(),c=p.querySelector('.content')||p,f=p.querySelector('.pf')?.getBoundingClientRect();
      const kids=[...c.querySelectorAll('*')].filter(e=>!e.closest('svg')&&!['STYLE','SCRIPT'].includes(e.tagName));
      const bottom=Math.max(c.getBoundingClientRect().bottom,...kids.map(x=>x.getBoundingClientRect().bottom));
      const right=Math.max(c.getBoundingClientRect().right,...kids.map(x=>x.getBoundingClientRect().right));
      return {page:i+1,id:p.id,width:box.width,height:box.height,overflowY:p.scrollHeight-p.clientHeight,overflowX:p.scrollWidth-p.clientWidth,footerOverlap:f?Math.max(0,bottom-f.top+5):0,rightOverflow:Math.max(0,right-box.right),clearance:f?f.top-bottom:null};
     }),
     clipped:[...document.querySelectorAll('.content *')].filter(e=>e instanceof HTMLElement&&/hidden|clip/.test(getComputedStyle(e).overflow)&&(e.scrollHeight-e.clientHeight>3||e.scrollWidth-e.clientWidth>3)).map(e=>({id:e.closest('.page').id,tag:e.tagName,classes:e.className,y:e.scrollHeight-e.clientHeight,x:e.scrollWidth-e.clientWidth})),
    };
   });
   result.document=key;result.file=doc.file;result.errors=errors;
   result.badLocalLinks=result.localLinks.filter(h=>!fs.existsSync(path.resolve(out,decodeURIComponent(h.split('#')[0]))));
   result.overflows=result.layout.filter(x=>x.overflowY>3||x.overflowX>3||x.footerOverlap>1||x.rightOverflow>2);
   delete result.localLinks;
   reports.push(result);
   console.log(key,JSON.stringify({pages:result.pages,overflows:result.overflows,clipped:result.clipped,duplicates:result.duplicates,badLinks:result.badLocalLinks}));
   if(!process.argv.includes('--check-only')) {
    await page.pdf({path:path.join(out,doc.file+'.pdf'),printBackground:true,preferCSSPageSize:true,tagged:true,outline:true});
    console.log('PDF',doc.file);
   }
   const review='/tmp/aiae-four-doc-review';fs.mkdirSync(review,{recursive:true});
   await page.locator('section.page').first().screenshot({path:path.join(review,key+'-cover.png')});
   if(key!=='BPU')await page.locator('#'+key+'-01').screenshot({path:path.join(review,key+'-summary.png')});
   await page.close();
  }
 }finally{await browser.close();}
 const reportPath=path.join(out,'layout_validation.json');
 const previous=selection&&fs.existsSync(reportPath)?JSON.parse(fs.readFileSync(reportPath)):[];
 const merged=[...previous.filter(x=>!reports.some(r=>r.document===x.document)),...reports];
 fs.writeFileSync(reportPath,JSON.stringify(merged,null,2));
 if(reports.some(r=>r.overflows.length||r.clipped.length||r.duplicates.length||r.badLocalLinks.length||r.brokenAnchors.length||r.badImages.length||r.errors.length))process.exitCode=1;
})().catch(e=>{console.error(e);process.exit(1)});
