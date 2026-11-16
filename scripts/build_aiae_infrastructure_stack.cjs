const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const {chromium} = require('../docs/aiae/india_prototype/node_modules/playwright-core');
const {css:readingCSS} = require('./review_aiae_clarity.cjs');

const suite = path.resolve(__dirname,'../docs/aiae/blueprint/Four_Document_Suite_V0.1');
const master = path.join(suite,'AIAE_Master_Sign_Off.html');
const basename = 'AIAE_Infrastructure_and_Technology_Stack';
const review = '/tmp/aiae-infra-stack-review';
const table = (head,rows) => `<table class="jp-table"><thead><tr>${head.map(t=>`<th scope="col">${t}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr><th scope="row">${row[0]}</th>${row.slice(1).map(t=>`<td>${t}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
const note = (title,text) => `<aside class="jp-note"><h2>${title}</h2><p>${text}</p></aside>`;
const state = (name,status) => `${name}<span class="guide-state">${status}</span>`;
const sections = [
 {id:'IS-HOSTING',title:'Hosting, network and data',intro:'MetLife provisions one approved development environment. Keep the AIAE platform and generated Japan application separate within it.',sources:['SAD-REGIONAL','INFRA-AIAE','INFRA-POC','TDD-SANDBOX'],body:table(['Required component','What it provides'],[
  ['Azure Kubernetes Service (AKS)','Hosts the AIAE workspace, API and workers. Use isolated Jobs for generated-code builds/tests and a restricted workload for the reviewer-facing Japan POC.'],
  ['VNet, private endpoints and ingress','Approved network boundary, service routes, DNS and HTTPS/TLS. Confirm the ingress choice. Deny unapproved destinations; permit required development APIs or explicit mocks.'],
  ['Azure Database for PostgreSQL · Flexible Server','Platform records, run history and workflow checkpoints. Confirm the approved database, account permissions and connection limits.'],
  ['Azure Blob Storage','Source files, generated artifacts and handover packages. Give the Japan POC its own permitted storage area.'],
  ['Azure Key Vault','Secrets and certificates outside code, prompts and browser storage. Use separate platform and POC identities and grants.'],
  [state('Japan POC database and disk','Choice requires approval'),'Own database and persistence. SQLite with an Azure Disk persistent volume is permitted for an approved single-instance POC; it does not replace the platform PostgreSQL database.']
 ])+note('Runtime separation','The generated application receives no platform administration rights or inherited platform database credentials. Use non-root containers, read-only inputs/root filesystem and restricted jobs without host or Docker-socket mounts. Keep project data, files, logs, backups and secrets within the approved regional boundary.')},
 {id:'IS-SERVICES',title:'Models, build and diagnostics',intro:'These services support development and controlled delivery. Optional services need an explicit decision before provisioning.',sources:['INFRA-AIAE','SAD-STACK-INFRA','SAD-METLIFE-DELIVERY','RES-STACK'],body:table(['Service','Requirement and purpose'],[
  [state('MetIQ','Required for model-backed work'),'Approved model access for requirements, planning, coding and review. The generated POC needs a separate consumer grant if its selected feature uses AI.'],
  [state('Two approved Git repositories','Required'),'Separate application source from infrastructure templates. Provide permitted clone, push, branch and review access; MetLife retains protected merges.'],
  [state('Azure DevOps Pipelines','Required delivery route'),'Authorised builds, checks and development deployment. Map both repositories to approved pipelines and identities.'],
  [state('JFrog Artifactory','Approved package route'),'Supply approved dependencies and build packages. Lock the tested package and tool versions.'],
  [state('Azure Container Registry (ACR)','Required container registry'),'Store identified platform and generated-POC images. Deploy the approved immutable image digest.'],
  [state('Azure Monitor','Development diagnostics'),'Application Insights / Log Analytics collect safe development logs and metrics. Production monitoring and live business KPI feeds are excluded.'],
  [state('LangSmith / OpenTelemetry','Approval pending'),'LangSmith content traces require regional/data approval and an agreed hosting route. OpenTelemetry collector approval is also pending. Without approval, retain safe version IDs and metrics in the approved diagnostic store.'],
  [state('Azure Service Bus','Optional · decision pending'),'Current durable commands use PostgreSQL. Provision a separate queue only after its purpose and coordination with the database are agreed.']
 ])+note('MetLife execution authority','MetLife provisions enterprise resources and applies infrastructure changes through authorised pipelines. AIAE supplies configuration, migrations, templates and checks.')},
 {id:'IS-SOFTWARE',title:'Application technology stack',intro:'This is the platform baseline from the master blueprint. Confirm compatible versions and package approval before the dependent build.',sources:['RES-STACK','SAD-CLI','TDD-LIB1','TDD-LIB2','TDD-LIB3','TDD-LIB4','TDD-FE1','TDD-FE2','TDD-FE3','TDD-FE4'],body:table(['Platform layer','Technology and role'],[
  ['Backend API','Python, FastAPI and Pydantic for service APIs and validated data; Uvicorn runs the application. Use approved HTTP/OpenAPI contracts and saved-event streaming where required.'],
  ['Frontend workspace','React, React DOM and Vite; Tailwind CSS for styling. TypeScript remains subject to the selected, approved frontend toolchain.'],
  ['Workflow and saved state','LangGraph with PostgreSQL checkpoint support for resumable workflow and human waits. Use compatible LangChain components only where selected.'],
  ['Database and migrations','PostgreSQL with SQLAlchemy/asyncpg; Alembic for schema revisions. psycopg supports checkpoint and database utilities.'],
  ['Approved integrations','MetIQ adapter for models; HTTPX for approved API calls/checks; Blob Storage for files. Keep credentials behind server-side service adapters.'],
  ['Document and code handling','Approved PDF, Word, PowerPoint and spreadsheet parsers; Tree-sitter and repository/diff tools for code understanding. Use the detailed backend inventory for the full package list.'],
  ['Interface and verification','Monaco for code display, XYFlow for diagrams and Recharts for agreed reporting. Ruff/ESLint, Vitest, Testing Library, Playwright and accessibility checks support the selected tests.']
 ])+note('Generated application','Its stack, ER model, field mappings and database follow the approved request. SQLite is permitted only where approved. A vector database is not mandatory without an agreed retrieval need.')},
 {id:'IS-TOOLS',title:'Developer tools and access',intro:'Use approved installations and execution locations. P0 identifies core development/build tools; P1 identifies infrastructure/Azure pipeline tools. Local container use needs MetLife VDI/Docker permission.',sources:['TDD-CLI1','TDD-CLI-BUILD','TDD-CLI2','SAD-METLIFE-SETUP','SAD-ACCESS','TDD-08','PRD-platform-scope'],body:table(['Tool / capability','Where and why it is needed'],[
  [state('git and rg','P0 · required'),'Analysis worker and pipeline: repository worktrees, branches, diffs, commits and search. Git alone does not submit or approve a pull request.'],
  [state('Python and uv','P0 · required'),'Backend and pipeline: services, migrations and checks. The master lists python3.14; confirm an available approved interpreter. Install the locked environment with <code>uv sync --locked</code>.'],
  [state('Node.js and npm','P0 · required'),'Frontend build stage: Vite and declared build/lint/test scripts. Confirm the approved Node version and install locked dependencies with <code>npm ci</code>.'],
  [state('Docker / buildx','P0 · container builds'),'Authorised pipeline build stage: create images using pinned dependencies and base images. A local Docker socket is not a generated-code execution boundary.'],
  [state('Terraform','P1 · infrastructure repository'),'Dedicated infrastructure pipeline: format, validate and plan. Only authorised MetLife pipelines apply enterprise changes; agents have no apply/destroy authority.'],
  [state('Azure CLI · az','P1 · Azure pipeline tasks'),'Dedicated authorised pipeline stages. MetLife configures workload identity federation and restricted permissions.'],
  [state('Target-project toolchain','Conditional · selected repository'),'Approved compiler, package manager, linter and tests inside the isolated target-project job. Approve its image and dependencies first.']
 ])+note('Access to request','VDI and software access; both repositories; package/image routes; PostgreSQL and Blob; MetIQ consumer credentials; pipeline and registry permissions. Confirm applicable APIM, CyberArk and Tool Broker routes rather than assuming they are already available.')+'<p>POC user accounts and roles need MetLife approval. Enterprise SSO integration is excluded from this build.</p>'},
 {id:'IS-MODELS',title:'Model access and qualification',intro:'Start with one qualified core model through MetIQ. The options below are proposals copied from the master; availability and approval remain unconfirmed.',sources:['SAD-MODELS','SAD-ACCESS','RES-AI-PLAN'],body:table(['Route','Options in the master','Use'],[
  ['Core · start here','GPT-6.1 Sol<br>or Claude Sonnet 5.5','Context, requirements, screen/data design, plans, code and development tests.'],
  ['Complex · optional','GPT-6 Astra<br>or Claude Opus 5.5','Difficult changes or defects when the core model cannot meet the agreed cases.'],
  ['Light · optional','GPT-6 Luna<br>or Claude Haiku 5.5','Extraction, classification, labels and summaries; retain the required review of material decisions.']
 ])+'<h2>Confirm before enabling the route</h2>'+table(['MetLife supplies','AIAE verifies'],[
  ['Deployment and permitted use','Deployment ID/version, endpoint, region, permitted data and supported API features.'],
  ['Consumer access','Named owner, required groups, certificate/token route, expiry and revocation. A generated POC needs its own grant.'],
  ['Limits and checks','Quotas and context/output limits; Japanese/English examples, structured output and tools where needed; denied, expired, throttled, timeout and invalid-output cases.']
 ])+note('Model boundary','Use the approved route and versioned prompt/schema configuration. No public-provider fallback, new score-model creation or training, or mutation of supplied legacy scores. Model-backed work waits for working approved access.')},
 {id:'IS-CAPACITY',title:'Capacity and operating limits',intro:'The master proposes poc-default-v1. These per-job and service limits need owner approval and verification; they are not total AKS cluster sizing or an approved service-level commitment.',sources:['TDD-PROFILE','TDD-PROFILE-RECOVERY','TDD-EXECUTION-LIFECYCLE','INFRA-POC'],body:table(['Control','Proposed baseline in the master'],[
  ['Concurrency','2 active build jobs/project; 4/region; 100 queued runs/region; 2 active model calls/worker.'],
  ['Build/test job','Request 1 CPU / 2 GiB; limit 2 CPU / 4 GiB; 4 GiB writable disk; 128 processes; 10 MiB retained output.'],
  ['Time and retry','120 s/model call; 600 s/tool command; 30 min active run; 15 s cancellation grace. At most 2 transient retries; do not automatically retry denial or conflict.'],
  ['Inputs and model context','25 files/request; 25 MiB/file; 100 MiB compressed total; 200 MiB extracted; 60 s parsing deadline. Model input/output: 100,000 / 16,000 tokens, or the lower qualified MetIQ limit.'],
  ['Database connections','API pool 10 + 5 overflow; worker 5 + 2; one migration connection; regional total ≤50.'],
  ['Blob allowance','10 GiB/project; 2 concurrent uploads; warn at 80% and reject new writes at 100%.'],
  ['Recovery','Proposed RPO 24 h and RTO 4 h; verify matching PostgreSQL/Blob recovery. MetLife confirms database, Blob and POC-disk recovery targets.'],
  ['Technical retention','Proposed diagnostics 30 days, development-check evidence 90 days and backups 7 days. Records owners approve each class; holds override purge. These values do not define audit/UAT retention.']
 ])+note('Sizing still to confirm','MetLife selects the region, compute/node and storage sizes, quotas, expected workload, backup arrangement and restore owners. Approve the profile before activation and use lower provider limits where applicable.')},
 {id:'IS-READINESS',title:'Setup and readiness checks',intro:'Work can proceed independently where its own dependencies are ready. A submitted ticket alone does not prove usable access.',sources:['SAD-METLIFE-SETUP','SAD-METLIFE-DELIVERY','SAD-ACCESS','SAD-REGIONAL','TDD-SETUP-READINESS','TDD-09'],body:'<ol class="jp-flow"><li><b>Confirm</b><span>Owners, services and permitted use</span></li><li><b>Provision</b><span>MetLife access and resources</span></li><li><b>Verify</b><span>Allowed and denied cases</span></li><li><b>Record</b><span>Versions, results and open items</span></li></ol>'+table(['Responsibility','Ready when'],[
  ['MetLife Architecture / Platform','Hosting, region, topology, service owners and applicable registration/governance are recorded. Calvin coordinates architecture/service decisions; MetLife names the technical owner and DPC/funding route.'],
  ['Workplace / Engineering','Approved VDI/toolchain and repository access work; clone, permitted push, package install and build checks succeed.'],
  ['MetIQ / Identity / service owners','Consumer access, approved model/API contracts and permitted test data are available. Allowed calls succeed; denied, expired and revoked access fail correctly.'],
  ['Cloud / Network / Data','Database, Blob, secrets, DNS/TLS, network rules, isolation, backup/retention and named restore owners are confirmed. Capacity decisions and profile approval are recorded.'],
  ['DevSecOps / AIAE Engineering','Approved pipeline/registry route builds and deploys the identified candidate. Generated-code identity, filesystem, network, resource and cancellation checks pass before use.'],
  ['MetLife receiving team','Separate platform and POC packages include source, pinned dependencies, setup, migrations, fixtures, actual results and known limits. The team can build, start, test and recover without vendor-only access.']
 ])+note('Delivery boundary','This guide covers the Japan POC in development. Approved supplied APIs are included; use explicit mocks when unavailable. Production data, live customer contact, production release/monitoring and other-market installations remain outside scope. MetLife retains formal QA/UAT and acceptance.')}
];

async function main(){
 fs.mkdirSync(review,{recursive:true});
 const masterBytes=fs.readFileSync(master);
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{
  const p=await browser.newPage({viewport:{width:1200,height:1300},deviceScaleFactor:1.4});
  await p.goto('file://'+master);
  const build=await p.evaluate(({sections,readingCSS})=>{
   const master=document,cover=master.getElementById('SAD-cover'),template=master.getElementById('PRD-JP-OVERVIEW');
   const d=document.implementation.createHTMLDocument('AIAE · Infrastructure and Technology Stack · V0.2');
   d.head.innerHTML=master.head.innerHTML;d.title='AIAE · Infrastructure and Technology Stack · V0.2';
   d.querySelectorAll('script,meta[name="aiae-redundancy-reviewed"]').forEach(e=>e.remove());
   for(const a of master.body.attributes)d.body.setAttribute(a.name,a.value);
   const m=d.createElement('main');m.id='document';d.body.append(m);
   const root='html body #document:not(#er1):not(#er2):not(#er3):not(#er4):not(#er5):not(#er6):not(#er7):not(#er8):not(#gantt-override):not(#clarity-override)';
   const style=d.createElement('style');style.textContent=readingCSS+`
    ${root} > .infra-guide .ph span::before, ${root} > .infra-guide .ph span::after {content:none!important;}
    ${root} > .infra-guide .ph span {font:600 9pt/1.3 Arial,sans-serif!important;color:#285c78!important;letter-spacing:.035em!important;}
    ${root} > .infra-guide .guide-state {display:block!important;font-size:8.2pt!important;line-height:1.3!important;font-weight:400!important;color:#486779!important;margin-top:1mm!important;}
    ${root} > .infra-guide .guide-sources {font-size:8.5pt!important;line-height:1.4!important;color:#486779!important;margin-top:4mm!important;}
    ${root} > #IS-CONTENTS .jp-table th:first-child {width:88%!important;}
    ${root} > #IS-CONTENTS .jp-table td {text-align:right!important;}
    ${root} > #IS-CONTENTS .ref-page {font-size:10pt!important;color:#103f59!important;}
    ${root} > #IS-COVER .publication-type h2 {font-size:25pt!important;line-height:1.16!important;}
    ${root} > #IS-CAPACITY .jp-table :is(th,td), ${root} > #IS-SERVICES .jp-table :is(th,td) {padding-top:2.1mm!important;padding-bottom:2.1mm!important;}
   `;d.head.append(style);
   const page=(id,title,intro,body)=>{
    const p=d.createElement('section');p.className='page suite-page jp-page infra-guide';p.id=id;
    p.dataset.partLabel='Infrastructure and Technology Stack';
    p.append(d.importNode(template.querySelector('.ph'),true));p.querySelector('.ph span').textContent='Infrastructure and technology · Supporting guide';
    const c=d.createElement('div');c.className='content';c.innerHTML=`<p class="jp-kicker">AIAE Lead Management POC / Infrastructure and technology</p><h1>${title}</h1><p>${intro}</p>${body}`;
    p.append(c,d.importNode(template.querySelector('.pf'),true));m.append(p);return p;
   };
   const c=d.importNode(cover,true);c.id='IS-COVER';c.classList.add('infra-guide');
   for(const key of ['partCode','source','sourceId','page'])delete c.dataset[key];
   c.dataset.partLabel='Infrastructure and Technology Stack';
   c.querySelector('.publication-type h2').textContent='Infrastructure and Technology Stack';
   c.querySelector('.publication-owner').innerHTML='Supporting guide to the <strong>master blueprint · V0.2</strong>';
   c.querySelector('.publication-purpose').textContent='The services, software, tools and access needed to build, test and hand over AIAE and the generated Japan POC in development.';
   c.querySelector('.publication-path > p').textContent='What MetLife provides. What AIAE uses. What must work before use.';
   c.querySelector('.publication-path ol').innerHTML='<li><span>01</span><b>Infrastructure</b><small>Hosting, data and approved services</small></li><li><span>02</span><b>Technology</b><small>Application stack and delivery tools</small></li><li><span>03</span><b>Readiness</b><small>Owners, access and verified setup</small></li>';
   c.querySelectorAll('.publication-meta b')[1].textContent='16 November 2026';
   c.querySelector('.ph span').textContent='Infrastructure and technology · Supporting guide';
   m.append(c);
   const toc=sections.map((s,i)=>`<tr><th scope="row"><a href="#${s.id}">${String(i+1).padStart(2,'0')} · ${s.title}</a></th><td><span class="ref-page" data-target="${s.id}">${i+3}</span></td></tr>`).join('');
   page('IS-CONTENTS','Purpose and contents','A concise setup guide drawn from the current master sign-off document. It summarises the existing requirements; the linked master sections retain the detailed specifications.',`<table class="jp-table"><thead><tr><th scope="col">Section</th><th scope="col">Page</th></tr></thead><tbody>${toc}</tbody></table><aside class="jp-note"><h2>How to read the requirements</h2><p>Required services support the selected POC. Optional or conditional items are labelled. Model choices, package versions and operating limits remain subject to MetLife approval where stated; this guide does not record them as provisioned or tested.</p></aside><p><a href="AIAE_Master_Sign_Off.html">Open the master sign-off document</a> for the four sign-off parts and complete source requirements.</p>`);
   const sources=[];
   for(const s of sections){
    let refs=s.sources.map(id=>{
     const target=master.getElementById(id)?.closest('section.page');if(!target)throw Error('Missing master source '+id);
     const labels={'TDD-SANDBOX':'Isolated build and test runtime','RES-AI-PLAN':'Mandatory AI-feature plan'};
     const n=target.dataset.page,title=labels[id]||target.querySelector('.content>h1')?.textContent||id;
     sources.push({section:s.id,target:id,masterPage:+n,title});
     return `<a href="AIAE_Master_Sign_Off.html#${id}">${title} (p. ${n})</a>`;
    });
    if(s.id==='IS-SOFTWARE')refs=[['RES-STACK','Stack decisions'],['TDD-LIB1','Backend libraries','TDD-LIB4'],['TDD-FE1','Frontend libraries','TDD-FE4']].map(([id,label,end])=>{
      const start=master.getElementById(id).closest('section.page').dataset.page;
      const range=end?`pp. ${start}–${master.getElementById(end).closest('section.page').dataset.page}`:`p. ${start}`;
      return `<a href="AIAE_Master_Sign_Off.html#${id}">${label} (${range})</a>`;
    });
    page(s.id,s.title,s.intro,s.body+`<p class="guide-sources"><b>Master references:</b> ${refs.join(' · ')}</p>`);
   }
   const ps=[...m.children];ps.forEach((p,i)=>{p.dataset.page=String(i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${ps.length}</span>`;});
   return {html:'<!DOCTYPE html>'+d.documentElement.outerHTML,sources,pages:ps.length};
  },{sections,readingCSS});
  const html=path.join(suite,basename+'.html');fs.writeFileSync(html,build.html);
  await p.goto('file://'+html);await p.evaluate(()=>document.fonts.ready);
  const result={pages:build.pages,masterSHA256:crypto.createHash('sha256').update(masterBytes).digest('hex'),sources:build.sources,checks:{}};
  for(const media of ['screen','print']){
   await p.emulateMedia({media});
   const checks=await p.evaluate(()=>{
    const q=(s,r=document)=>[...r.querySelectorAll(s)],ps=q('main>section.page'),errors=[];
    for(const [i,p]of ps.entries()){
     const c=p.querySelector('.content'),nodes=[c,...q('*',c)].filter(e=>!e.closest('svg')&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden'&&e.getBoundingClientRect().width&&e.getBoundingClientRect().height);
     const footer=p.querySelector('.pf').getBoundingClientRect(),bottom=Math.max(...nodes.map(e=>e.getBoundingClientRect().bottom));
     const clipped=nodes.filter(e=>/hidden|clip/.test(getComputedStyle(e).overflow)&&(e.scrollHeight-e.clientHeight>3||e.scrollWidth-e.clientWidth>3));
     if(bottom>footer.top-8||clipped.length||p.scrollHeight-p.clientHeight>2||p.scrollWidth-p.clientWidth>2)errors.push({page:i+1,id:p.id,clearanceMM:(footer.top-bottom)*25.4/96,clipped:clipped.map(e=>e.tagName)});
     if(p.querySelector('.pf').textContent!==`Page ${i+1} of ${ps.length}`)errors.push({page:i+1,error:'Incorrect footer'});
    }
    const ids=q('[id]').map(e=>e.id);
    return{pages:ps.length,errors,duplicateIDs:ids.filter((id,i)=>ids.indexOf(id)!==i),brokenLinks:q('a[href^="#"]').filter(a=>!document.getElementById(a.hash.slice(1))).map(a=>a.hash),badImages:q('img').filter(e=>!e.complete||!e.naturalWidth).map(e=>e.src)};
   });result.checks[media]=checks;
  }
  fs.writeFileSync(path.join(suite,basename+'_Validation.json'),JSON.stringify(result,null,2));
  if(Object.values(result.checks).some(r=>['errors','duplicateIDs','brokenLinks','badImages'].some(k=>r[k].length)))throw Error(JSON.stringify(result.checks));
  await p.pdf({path:path.join(suite,basename+'.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false,tagged:true,outline:true});
  for(const id of ['IS-COVER','IS-CONTENTS',...sections.map(s=>s.id)])await p.locator('#'+id).screenshot({path:path.join(review,id+'.png')});
  if(!masterBytes.equals(fs.readFileSync(master)))throw Error('Master changed unexpectedly');
  console.log(JSON.stringify({html,pdf:path.join(suite,basename+'.pdf'),pages:result.pages,checks:result.checks},null,2));
 }finally{await browser.close();}
}
if(require.main===module)main().catch(e=>{console.error(e);process.exit(1)});
