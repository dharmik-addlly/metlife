// Export the document's vector diagrams without changing their content.
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const out=path.resolve(__dirname,'..');
const root=path.resolve(out,'../../../..');
const {chromium}=require(path.join(root,'docs/aiae/india_prototype/node_modules/playwright-core'));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try {
  const source=await browser.newPage();
  await source.goto(pathToFileURL(path.join(out,'03_AIAE_Solution_Architecture.html')).href);
  const views=[['SAD-REGIONAL','AIAE_Regional_Deployment','AIAE · regional deployment'],['SAD-WORK','AIAE_MetLife_Review_Flow','AIAE within MetLife’s AI SDLC'],['SAD-DB-CORE','AIAE_Platform_Core_ER','AIAE core schema · projects and source data'],['SAD-DB-RUNS','AIAE_Platform_Execution_ER','AIAE core schema · runs, checks and handover'],['SAD-AGENTS','AIAE_AI_Agent_Workflow','AIAE · AI-agent workflow'],['SAD-POC','AIAE_Generated_POC_Architecture','Generated lead-management POC'],['SAD-INFRA','AIAE_Infrastructure_Components','AIAE · infrastructure components']];
  for(const [id,name,title] of (process.argv.includes('--detail-only')?[]:process.argv.includes('--schema-only')?views.filter(v=>['SAD-DB-CORE','SAD-DB-RUNS'].includes(v[0])):views)){
   const vector=await source.locator('#'+id+' svg').evaluate(e=>e.outerHTML);
   const page=await browser.newPage({viewport:{width:1400,height:1800},deviceScaleFactor:2});
   const legend=id==='SAD-REGIONAL'?'Solid line: approved installation. Dashed line: additional installation requiring separate scope and activation. Regional runtime data stays separate.':id.startsWith('SAD-DB')?'PK: primary key · FK: foreign key · 1 : N: one parent may have many children · *: optional reference. Selected physical relationships only.':'Blue: AIAE / engineering · Teal: generated POC / business interface · Amber: human decisions / external dependencies';
   await page.setContent('<!doctype html><html><head><meta charset="utf-8"><style>body{margin:0;background:#fff;color:#103f59;font-family:Arial,sans-serif}.export{padding:36px 44px;width:1312px}h1{font-size:32px;margin:0 0 12px}p{font-size:18px;line-height:1.5;margin:0 0 24px;color:#345a70}svg{display:block;width:100%;height:auto}.key{border-top:2px solid #d8e7ee;margin:24px 0 0;padding-top:18px;font-size:17px}</style></head><body><main class="export"><h1>'+title+'</h1><p>Solution architecture · current POC design · connections and controls require verification</p>'+vector+'<p class="key">'+legend+'</p></main></body></html>');
   await page.locator('.export').screenshot({path:path.join(out,'assets',name+'.png')});
   const standalone=vector.replace('<svg ','<svg xmlns="http://www.w3.org/2000/svg" ');
   fs.writeFileSync(path.join(out,'assets',name+'.svg'),standalone);
   console.log(name+'.png');await page.close();
  }
  const sourceDiagrams=process.argv.includes('--schema-only')?[]:process.argv.includes('--detail-only')?['AIAE_Current_Detailed_Architecture']:['AIAE_Regional_Architecture_Detail','AIAE_Current_Detailed_Architecture'];
  for(const name of sourceDiagrams){
   const original=await browser.newPage({viewport:{width:3000,height:1860},deviceScaleFactor:name==='AIAE_Current_Detailed_Architecture'?2:1});
   await original.goto(pathToFileURL(path.join(out,'assets',name+'.svg')).href);
   await original.evaluate(()=>document.fonts.ready);
   await original.locator('svg').screenshot({path:path.join(out,'assets',name+'.png')});
   console.log(name+'.png');await original.close();
  }
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
