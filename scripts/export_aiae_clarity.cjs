const fs=require('fs'),path=require('path'),{chromium}=require('../docs/aiae/india_prototype/node_modules/playwright-core');
const output='/tmp/aiae-clarity-review/output';
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});try{
 for(const label of ['reviewed','repository','prd','brd','architecture','technical']){
   const checks=JSON.parse(fs.readFileSync(path.join(output,label+'-render.json'),'utf8'));
   if(Object.values(checks).some(r=>Object.values(r).some(v=>Array.isArray(v)&&v.length)))throw Error(label+' has unresolved render errors.');
   const p=await browser.newPage({viewport:{width:1200,height:1300},deviceScaleFactor:1.4});await p.goto('file://'+path.join(output,label+'.html'));await p.emulateMedia({media:'print'});await p.evaluate(()=>document.fonts.ready);
   await p.pdf({path:path.join(output,label+'.pdf'),preferCSSPageSize:true,printBackground:true,tagged:true,outline:true,displayHeaderFooter:false,timeout:120000});
   if(label==='reviewed'){
     const audit=JSON.parse(fs.readFileSync(path.join(output,'reviewed-audit.json'),'utf8'));
     const changedIDs=new Set(audit.changes.flatMap(c=>c.pages));
     const changed=audit.pageMap.filter(p=>changedIDs.has(p.id));
     for(const item of changed)await p.locator('#'+item.id).screenshot({path:path.join(output,'changed-'+item.page+'.png')});
     const original160=audit.pageMap.find(p=>p.originalPages.split(',').includes('160'));
     if(original160)await p.pdf({path:path.join(output,'original-page-160.pdf'),pageRanges:String(original160.page),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false});
   }
   if(label==='technical')await p.locator('#RES-STACK').screenshot({path:path.join(output,'technical-stack.png')});
   console.log(JSON.stringify({label,pages:checks.print.pages,pdf:path.join(output,label+'.pdf')}));await p.close();
 }
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exit(1)});
