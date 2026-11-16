const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {chromium}=require('../docs/aiae/india_prototype/node_modules/playwright-core');
const {applyRedundancy,files,output}=require('./review_aiae_redundancy.cjs');
const {css:clarityCSS}=require('./review_aiae_clarity.cjs');
const backup='/Users/sahilsingh/Documents/AIAE_master_signoff_document/source';
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');

async function main(){
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{
  const docs={};
  for(const label of Object.keys(files)){
   const p=await browser.newPage();
   const extract=()=>p.evaluate(()=>{
    const q=(s,r=document)=>[...r.querySelectorAll(s)],norm=s=>s.replace(/\s+/g,' ').trim();
    return {ids:q('[id]').map(e=>e.id),links:q('a[href*="#"]').map(a=>a.getAttribute('href')),svg:q('main .content svg').map(e=>e.outerHTML),pages:q('main>section.page').map(p=>{const c=p.querySelector('.content').cloneNode(true);q('.ref-page',c).forEach(e=>e.remove());return{id:p.id,title:c.querySelector('h1')?.textContent||'',text:norm(c.textContent),requirements:q('[id]',p).map(e=>e.id).filter(id=>/^JP-\d\d$|^P\d\d$|^FR-/.test(id))};})};
   });
   await p.goto('file://'+path.join(backup,'before_redundancy_'+label+'.html'));const before=await extract();
   await p.goto('file://'+path.join(output,label+'.html'));const after=await extract();
   const html=await p.content(),repeat=await p.evaluate(applyRedundancy,{canonical:null,clarityCSS}),repeatHTML=await p.content();
   if(repeat.changes.length||repeatHTML!==html)throw Error(label+' is not idempotent');
   docs[label]={before,after,idempotent:true};await p.close();
  }
  const names=Object.fromEntries(Object.entries(files).map(([label,file])=>[path.basename(file),label==='reviewed'?'repository':label]));
  const report={reviewDate:'2026-11-13',scope:'Complete blueprint, both masters and all four standalone parts',groups:[
   {group:'Scope exclusions',sources:['OOS-PRD-platform-scope','OOS-PLATFORM-BOUNDARIES','OOS-PRD-scope','OOS-PRD-scope-detail','OOS-PRD-business-scope'],authority:['PRD-platform-scope','OOS-PRD-removals','PRD-scope','PRD-INTEGRATION','PRD-business-scope'],treatment:'Removed five repeated appendix pages. Preserved SSO pilot checks, enterprise execution authority, India/other-market boundaries and campaign/D2C details in the PRD; retained an appendix index.'},
   {group:'Package and command inventories',sources:['SAD-CLI','SAD-STACK-CONTINUED','SAD-FRONTEND','SAD-FRONTEND-CONTINUED','SAD-STACK-CLI'],authority:['TDD-LIB1','TDD-LIB2','TDD-LIB3','TDD-LIB4','TDD-FE1','TDD-FE2','TDD-FE3','TDD-FE4','TDD-CLI1','TDD-CLI-BUILD','TDD-CLI2'],treatment:'Retained the detailed Technical Design inventories and replaced the repeated architecture lists with a selection/reference view.'},
   {group:'Infrastructure and model options',sources:['SAD-STACK-INFRA','INFRA-AIAE','INFRA-OPERATING','INFRA-POC','INFRA-MODELS'],authority:['SAD-STACK-INFRA','INFRA-AIAE','INFRA-POC','SAD-MODELS'],treatment:'Kept architecture responsibilities, one component register, POC provisioning decisions and one model-options table. Preserved official reference date and links.'},
   {group:'Japan feature inventory',sources:['ED-34','ED-35','ED-36'],authority:['PRD-JP-INTAKE','PRD-JP-ROUTES-1','PRD-JP-ROUTES-2','PRD-JP-CONTENT','PRD-JP-GATES','PRD-JP-CONTACT','PRD-JP-REVIVAL','PRD-JP-HANDOFF','PRD-JP-OPERATIONS','PRD-JP-ADMIN','PRD-JP-COVERAGE'],treatment:'Replaced the older feature descriptions with an implementation-to-PRD map. Preserved all 29 active JP requirements, the source-review date, original UAT treatment and unique technical test criteria.'},
   {group:'API contract fields',sources:['ED-19','ED-20','ED-21'],authority:['TDD-EXTERNAL-CONTRACT','PRD-INTEGRATION','RES-CONNECTORS'],treatment:'Combined the contract fields and evidence rules, retained all example/failure cases and arbitrary-query prohibition, and replaced the repeated extension field list with a reference.'},
   {group:'Handover checklist',sources:['ED-48','ED-51'],authority:['TDD-09'],treatment:'Merged package contents, owners/licences, independent operation and receipt evidence. Retained isolation, correction/support terms and the distinction between receipt and acceptance.'}
  ],intentionallyRetained:['Executive and part summaries needed for standalone reading','Product requirement and acceptance evidence pairs','Architectural contracts versus implementation detail','Agent responsibility matrix versus detailed execution flows','Independent test criteria and traceability','Controls repeated at the action they protect'],documents:{}};
  const masterIDs=new Set(docs.reviewed.after.ids);
  for(const group of report.groups)for(const id of group.authority)if(!masterIDs.has(id))throw Error('Missing authority '+id);
  for(const [label,{before,after,idempotent}]of Object.entries(docs)){
   const errors=[],ids=new Set(after.ids);
   for(const id of before.ids)if(!ids.has(id))errors.push('Lost bookmark '+id);
   for(const p of before.pages)for(const id of p.requirements)if(!ids.has(id))errors.push('Lost requirement '+id);
   if(JSON.stringify(before.svg.map(sha).sort())!==JSON.stringify(after.svg.map(sha).sort()))errors.push('Native diagram changed');
   for(const raw of after.links){
    if(/^(?:https?:|mailto:)/.test(raw))continue;
    const i=raw.indexOf('#'),file=raw.slice(0,i),id=decodeURIComponent(raw.slice(i+1));
    const target=file?docs[names[path.basename(file)]]?.after:after;
    if(target&&!target.ids.includes(id))errors.push('Broken cross-part link '+raw);
   }
   const changed=before.pages.filter(p=>{const n=after.pages.find(n=>n.id===p.id);return n&&n.text!==p.text;}).map(p=>({id:p.id,title:p.title}));
   const removed=before.pages.filter(p=>!after.pages.some(n=>n.id===p.id)).map(p=>({id:p.id,title:p.title}));
   // Numeric values unique to the old text must not disappear through consolidation.
   const oldText=before.pages.map(p=>p.text).join(' '),newText=after.pages.map(p=>p.text).join(' ');
   const numeric=new Set(oldText.match(/\b\d+(?:\.\d+)?\b/g)||[]);
   const missingNumbers=[...numeric].filter(n=>!new RegExp('\\b'+n.replaceAll('.','\\.')+'\\b').test(newText));
   if(missingNumbers.length)errors.push('Lost numeric tokens '+missingNumbers.join(', '));
   report.documents[label]={beforePages:before.pages.length,pages:after.pages.length,removedPages:removed,changedPages:changed,beforeWords:oldText.split(/\s+/).length,words:newText.split(/\s+/).length,nativeDiagramsUnchanged:true,bookmarksPreserved:before.ids.length,requirementsPreserved:before.pages.flatMap(p=>p.requirements),idempotent,missingNumericTokens:missingNumbers,errors};
  }
  // Every old source-record removal must belong to a reviewed consolidation group.
  const audit=JSON.parse(fs.readFileSync(path.join(output,'reviewed-audit.json'),'utf8'));
  const sourceMap=new Map(report.groups.flatMap(g=>g.sources.map(id=>[id,g])));
  sourceMap.set('OOS-appendix',report.groups[0]);sourceMap.set('INFRA-appendix',report.groups[2]);
  report.sourceRecordMappings=audit.removedRecords.map(r=>{
   const group=sourceMap.get(r.page);if(!group)throw Error('Unreviewed removed content record '+JSON.stringify(r));
   return {...r,consolidation:group.group,retainedAuthority:group.authority};
  });
  report.changedSourceRecords=audit.changedRecords;
  fs.writeFileSync(path.join(output,'redundancy-validation.json'),JSON.stringify(report,null,2));
  for(const [label,r]of Object.entries(report.documents))console.log(JSON.stringify({label,pages:r.pages,wordsRemoved:r.beforeWords-r.words,errors:r.errors}));
  if(Object.values(report.documents).some(r=>r.errors.length))throw Error('Content/link preservation failed');
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exit(1)});
