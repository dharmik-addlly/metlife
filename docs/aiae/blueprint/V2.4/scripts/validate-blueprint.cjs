/** Validate the complete v2.4 stakeholder blueprint package and optionally regenerate PDFs. */
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {chromium}=require(path.resolve(__dirname,'../../../india_prototype/node_modules/playwright-core'));
const folder=path.resolve(__dirname,'..');
const mainName='AIAE Lead Nurturing Pilot – POC Generation Blueprint v2.4.html';
const lifecycleName='AIAE Complete POC Generation and Handoff Lifecycle v2.4.html';
const files=[
 {name:mainName,role:'stakeholder-blueprint',pages:153},
 {name:lifecycleName,role:'lifecycle-source'}
].map(x=>({...x,file:path.join(folder,x.name)}));
const checklist=path.resolve(folder,'../../../../MetLife_New_Use_Case_E2E_Checklist_v3.html');
const stageOrder=['00','00a','01','01c','02','02a','03','04','M1','M2','05','06','06a','06b','07','08','09','M3','M4','M5'];
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const bools=o=>Object.values(o).every(Boolean);
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',args:['--allow-file-access-from-files']});
 const browserErrors=[]; const documents={};
 try{
  for(const item of files){
   const page=await browser.newPage({viewport:{width:1600,height:1200}});
   page.on('pageerror',e=>browserErrors.push(`${item.name}: ${e.message}`));
   page.on('console',m=>{if(m.type()==='error')browserErrors.push(`${item.name}: ${m.text()}`)});
   await page.goto(pathToFileURL(item.file).href,{waitUntil:'load'}); await page.waitForTimeout(250); await page.emulateMedia({media:'print'});
   await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
   documents[item.role]=await page.evaluate(()=>{
    const pages=[...document.querySelectorAll('section.page')];
    const ids=[...document.querySelectorAll('[id]')].map(x=>x.id);
    const duplicateIds=[...new Set(ids.filter((id,i)=>ids.indexOf(id)!==i))];
    const brokenAnchors=[...new Set([...document.querySelectorAll('a[href^="#"]')].map(a=>a.getAttribute('href')).filter(h=>h.length>1&&!document.getElementById(h.slice(1))))];
    const tocMismatches=[...document.querySelectorAll('.toc-entry[href^="#"]')].filter(a=>{const target=document.getElementById(a.hash.slice(1));const cell=a.querySelector('.toc-num');return target&&cell&&cell.textContent.trim()!==String(pages.indexOf(target.closest('section.page'))+1)}).map(a=>a.textContent.trim());
    const overflows=pages.map((p,i)=>({page:i+1,id:p.id,vertical:p.scrollHeight-p.clientHeight,horizontal:p.scrollWidth-p.clientWidth})).filter(x=>x.vertical>3||x.horizontal>3);
    const unloadedImages=[...document.querySelectorAll('section.page img')].filter(x=>!x.complete||!x.naturalWidth).map(x=>x.getAttribute('src'));
    const actions=[...document.querySelectorAll('.applicability-matrix tbody tr')].map(r=>({n:Number((r.cells[0].textContent.match(/^\s*(\d+)/)||[])[1]),title:r.cells[0].querySelector('b')?.textContent.replace(/^\s*\d+\s*·\s*/,'').trim(),owner:r.dataset.sourceOwner||'',dependency:r.dataset.sourceDependency||''}));
    const links=[...document.querySelectorAll('a[href]')].map(a=>a.getAttribute('href'));
    const headings=[...document.querySelectorAll('section.page .content h1,section.page .content h2,section.page .content h3,section.page .content h4')];
    const body=[...document.querySelectorAll('section.page .content p,section.page .content li,section.page .content td,section.page .content th')];
    return {sections:Object.fromEntries(pages.map(p=>[p.id,p.innerText])),checklistActions:[...document.querySelectorAll('[data-checklist-action]')].map(e=>Number(e.dataset.checklistAction)),pages:pages.length,directPages:document.querySelectorAll('main#document>section.page').length,ids,duplicateIds,brokenAnchors,tocMismatches,overflows,unloadedImages,links,text:document.body.innerText,actions,agentSpecs:document.querySelectorAll('.agent-name').length,lastFooter:pages.at(-1)?.querySelector('.pf span:last-child')?.textContent||'',typography:{family:headings.concat(body).every(e=>getComputedStyle(e).fontFamily.startsWith('Inter')),hierarchy:headings.every(e=>Number.parseInt(getComputedStyle(e).fontWeight,10)>=700)},companionLinks:[...document.querySelectorAll('.companion-index-grid a')].map(a=>a.getAttribute('href'))};
   });
   if(process.argv.includes('--pdf')&&item.pages){
    const pdf=item.file.replace(/\.html$/,'.pdf');
    await page.pdf({path:pdf,preferCSSPageSize:true,printBackground:true,tagged:true,outline:true});
    documents[item.role].pdf={file:path.basename(pdf),bytes:fs.statSync(pdf).size};
   }
   await page.close();
  }
  const main=documents['stakeholder-blueprint'];
  const lifecycle=documents['lifecycle-source'];
  const readiness=main;
  const catalogue=main;
  const combined=Object.values(documents).map(x=>x.text).join('\n');
  const packageIds=new Map(files.map(x=>[path.resolve(x.file),new Set(documents[x.role].ids)]));
  const localLinkErrors=[];
  for(const item of files.filter(x=>x.pages)){
   for(const href of documents[item.role].links){
    if(!href||href.startsWith('#')||/^(?:https?:|mailto:|javascript:)/i.test(href))continue;
    const [rawFile,hash='']=href.split('#');
    const target=path.resolve(path.dirname(item.file),decodeURIComponent(rawFile));
    if(!fs.existsSync(target)){localLinkErrors.push(`${item.name}: missing ${href}`);continue}
    if(hash&&packageIds.has(target)&&!packageIds.get(target).has(decodeURIComponent(hash)))localLinkErrors.push(`${item.name}: missing fragment ${href}`);
   }
  }
  const layout={};
  for(const item of files.filter(x=>x.pages)){
   const d=documents[item.role];
   layout[item.role]={expectedPages:item.pages,pages:d.pages,directPages:d.directPages,duplicateIds:d.duplicateIds,brokenAnchors:d.brokenAnchors,tocMismatches:d.tocMismatches,overflows:d.overflows,unloadedImages:d.unloadedImages,lastFooter:d.lastFooter,typography:d.typography,valid:d.pages===item.pages&&d.directPages===item.pages&&!d.duplicateIds.length&&!d.brokenAnchors.length&&!d.tocMismatches.length&&!d.overflows.length&&!d.unloadedImages.length&&d.lastFooter===`Page ${d.pages} of ${d.pages}`&&bools(d.typography)};
  }
  const check=await browser.newPage(); await check.goto(pathToFileURL(checklist).href);
  const sourceActions=await check.evaluate(()=>[...document.querySelectorAll('.ws-table tbody tr')].map(r=>{const who=r.querySelector('.who')?.textContent.replace(/\s+/g,' ').trim()||'';return{n:Number(r.cells[0]?.textContent.trim()),title:r.querySelector('.act .t')?.textContent.replace(/\s+/g,' ').trim(),owner:who.replace(/\s*Needs\s+.+$/,'').trim(),dependency:(who.match(/Needs\s+(.+)/)||[])[1]?.trim()||''}}).filter(x=>x.n)); await check.close();
  const summaryRanges=['01–07','08–20','21–31','32–41','42–44','45–52','53–56'];
  const actionExact=sourceActions.length===56&&summaryRanges.every(x=>main.text.includes(x))&&main.text.includes('MetLife New Use Case E2E Checklist v3');
  const policy={
   lifecycleOrder:JSON.stringify(lifecycle.ids.filter(id=>id.startsWith('step-')))===JSON.stringify(stageOrder.map(id=>'step-'+id)),
   parallelReadiness:lifecycle.text.includes('Both branches meet here')&&lifecycle.text.includes('Can continue:')&&lifecycle.text.includes('Pause:'),
   intakeHasNoApproval:lifecycle.text.includes('No business approval occurs at intake'),
   contextAcceptedBeforeBrd:lifecycle.text.includes('Understanding and scope basis accepted for BRD generation?'),
   formalBrdApproval:lifecycle.text.includes('Formal POC scope, requirements and BRD approved?'),
   platformBaseline:lifecycle.text.includes('applicable AIAE platform-readiness baseline'),
   exactEnablers:lifecycle.text.includes('Select the Azure DevOps agent route')&&lifecycle.text.includes('Select the separate application development environment'),
   verifiedBuildAccess:lifecycle.text.includes('Verify both GitHub repositories, their CAF mapping to the named Azure Pipeline'),
   handoffPr:lifecycle.text.includes('Open or update the development-to-main handoff pull request'),
   noMainMerge:lifecycle.text.includes('AIAE does not merge it or write directly to main'),
   metlifeMerge:lifecycle.text.includes('Review and merge or decline the development-to-main handoff pull request'),
   metlifeSitQa:lifecycle.text.includes('MetLife QA and technical teams lead'),
   metlifeUat:lifecycle.text.includes('MetLife business users and QA lead checklist v3 actions 53–56'),
   draftCasesOnly:lifecycle.text.includes('AIAE supplies draft cases only'),
   correctionLoop:lifecycle.text.includes('raises an updated PR')&&lifecycle.text.includes('Stage 06'),
   acceptanceAfterUat:lifecycle.text.includes('final POC acceptance only after all required UAT cases pass'),
   governance:lifecycle.text.includes('PEGA AI Lifecycle, RUAI, PRA and AI ARB'),
   actionRanges:['actions 01–07','actions 08–31','actions 32–41','actions 42–44','actions 53–56'].every(x=>lifecycle.text.toLowerCase().includes(x)),
   excludedChecklistWork:lifecycle.checklistActions.every(n=>n<45||n>52),
   pocChecklistCoverage:JSON.stringify([...lifecycle.checklistActions].sort((a,b)=>a-b))===JSON.stringify(Array.from({length:56},(_,i)=>i+1).filter(n=>n<45||n>52)),
   pipelineAgent:lifecycle.text.includes('Use the Azure DevOps agent for code execution'),
   separateRuntime:lifecycle.text.includes('separate application development environment'),
   federatedIdentity:lifecycle.text.includes('workload-identity federation'),
   separatedIdentities:lifecycle.text.includes('separate federated plan, apply and test identities'),
   terraformApproval:lifecycle.text.includes('required human and service-connection checks'),
   executionEvidence:lifecycle.text.includes('Terraform plan hash'),
   architectureComplementary:lifecycle.text.includes('complementary input')&&main.text.includes('complementary inputs to the MetLife Solution Architect'),
   solutionArchitectOwnsArb:lifecycle.text.includes('MetLife Solution Architect manually completes')&&main.text.includes('manually owns the authoritative Solution Architecture Diagram, ARB documents'),
   separateApplicationAndInfraRepos:lifecycle.text.includes('one application repository and one separate Terraform infrastructure-as-code repository')&&main.text.includes('one application repository and one Terraform infrastructure-as-code repository'),
   cafRepositoryMapping:lifecycle.text.includes('MetLife CAF team maps both')&&main.text.includes('MetLife CAF team maps both')
  };
  const navigation={
   pageNumbers:main.lastFooter===`Page ${main.pages} of ${main.pages}`,
   appendixNavigation:main.ids.includes('appendix-navigation'),
   executiveSummary:main.ids.includes('s1'),
   scope:main.ids.includes('scope-catalogue'),
   architecture:main.ids.includes('s2'),
   lifecycleSummary:main.ids.includes('agent-handoffs-detail'),
   agentSummary:main.ids.includes('baseline-29'),
   testSummary:main.ids.includes('baseline-63'),
   checklistSummary:main.ids.includes('v23-checklist1'),
   glossary:main.ids.includes('app-f-glossary')
  };
  const terminology={
   aiaeDefinition:combined.includes('AI-First Adaptive Engineering')&&combined.includes('A governed platform that turns approved project inputs into a traceable, development-tested POC candidate.'),
   regionalPilot:main.text.includes('Regional Pilot Blueprint'),
   noSandbox:![/\bsandbox\b/i,/\bRUBI(?: bot)?\b/i,/\bAARB\b/i,/\bIndia POC\b/i].some(r=>r.test(combined)),
   noOldChecklist:!combined.includes('45 source actions')&&!combined.includes('01–45'),
   noProductionClaim:!combined.includes('Possible later MetLife process')
  };
  const conflictAudit={
   indiaSystemNaming:!main.text.includes('India lead-nurturing POC')&&!main.text.includes('India PSF, BRV and dormant-revival POC'),
   developmentRunTerminology:!['deploy the exact digest','Deploy only after the exact image','deployed digest','Deploy AKS / ACA dev','deploys to the permitted dev environment'].some(x=>main.text.includes(x)),
   strictUatAcceptance:main.text.includes('approve only after every required case passes')&&main.text.includes('final POC acceptance follows required UAT passes'),
   metlifeUatAuthority:main.text.includes('AIAE supplies draft cases; it does not execute or approve UAT.'),
   metlifeQaCaseApproval:main.text.includes('MetLife QA approves the final sheet before execution'),
   mainMergeAuthority:main.text.includes('AIAE cannot merge to main')&&main.text.includes('MetLife owns the merge'),
   intakeApprovalBoundary:main.text.includes('Intake records material without approving it.'),
   verifiedAccessBoundary:main.text.includes('A submitted ticket is not working access.'),
   mandatoryCasesCannotBeWaived:main.sections['runtime-controls'].includes('Non-blocking limitations cannot waive a required case')&&!main.text.includes('until it passes or an authorized limitation is accepted'),
   enablementBeforeDependentWork:main.sections['delivery-readiness'].includes('M1/M2 approvals and access precede dependent work')&&!main.sections['delivery-readiness'].includes('AIAE candidate + open PR\nMetLife governance'),
   pocExclusionsInReadiness:['baseline-23','v22-schedule'].every(id=>/New SSO, DNS and network setup are (?:excluded|outside)/.test(main.sections[id])),
   handoffDecisionOwners:main.sections['baseline-15'].includes('Business Product Owner + Technical Reviewer decide handoff')&&lifecycle.text.includes('Business Product Owner and the assigned AIAE Technical Reviewer decide handoff readiness'),
   reviewerRoleDefined:main.sections['baseline-22'].includes('AIAE Technical Reviewer means the assigned Engineering Technical Lead'),
   correctionApprovalRequired:main.sections['delivery-readiness'].includes('recorded and approved by MetLife')&&main.sections['baseline-23'].includes('approves any applicable POC correction')
  };
  const gapEvidence={
   outcomeCharter:combined.includes('signed Outcome Validation Charter')&&combined.includes('Positive, Neutral, Harmful or Inconclusive')&&combined.includes('≥80% precision and recall on independently labelled episodes')&&combined.includes('zero accepted unsafe proposals'),
   language:combined.includes('an unlisted language is unsupported')&&combined.includes('Language activation record'),
   modelRoutes:combined.includes('Per-role activation manifest')&&combined.includes('exact MetIQ deployment and fallback IDs'),
   approvals:combined.includes('signed Gate Roster entry')&&combined.includes('silence and an expired target are never approval'),
   kpis:combined.includes('required KPI catalogue for the POC')&&combined.includes('numerator/denominator'),
   goldenPath:combined.includes('Golden-path system package')&&combined.includes('LangChain is optional behind an approved LangGraph node'),
   observability:combined.includes('Fallback: Azure AI Foundry evaluation with Azure Monitor and Application Insights')&&combined.includes('the agent route is not activated'),
   schedule:combined.includes('The 15–31 December window is unavailable by default')&&combined.includes('confirmed primary or deputy coverage'),
   agentEvidence:combined.includes('prompt version/digest')&&combined.includes('allowed tool actions')&&combined.includes('evaluation-set version/result/threshold'),
   marketIds:combined.includes('Market Identifier Pattern Pack')&&combined.includes('No signed pack means quarantine or deny processing')
  };
  const counts={mainPages:main.pages,packagePages:files.filter(x=>x.pages).reduce((n,x)=>n+documents[x.role].pages,0),agentSpecs:catalogue.agentSpecs,readinessActions:sourceActions.length,lifecycleStages:stageOrder.filter(x=>lifecycle.ids.includes(`step-${x}`)).length};
  const hashes=Object.fromEntries(files.map(x=>[x.role,sha(x.file)])); hashes.sourceChecklist=sha(checklist);
  const failed=!Object.values(layout).every(x=>x.valid)||localLinkErrors.length||browserErrors.length||!bools(policy)||!bools(navigation)||!bools(terminology)||!bools(conflictAudit)||!bools(gapEvidence)||!actionExact||counts.agentSpecs!==28||counts.lifecycleStages!==stageOrder.length;
  const result={status:failed?'failed':'passed',counts,layout,localLinkErrors,browserErrors,navigation,policy,terminology,conflictAudit,gapEvidence,checklist:{sourceActions:sourceActions.length,blueprintSummaryRanges:summaryRanges.length,exact:actionExact},hashes};
  const out=path.join(folder,'architecture-verification-v2.4.json');
  fs.writeFileSync(out,JSON.stringify({verifiedAt:new Date().toISOString(),scope:'Stakeholder blueprint and lifecycle source, checklist-v3 applicability, navigation, links, images, print layout and terminology. This does not claim implementation, integration, approval or production readiness.',...result},null,2)+'\n');
  console.log(JSON.stringify(result,null,2)); if(failed)process.exitCode=1;
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
