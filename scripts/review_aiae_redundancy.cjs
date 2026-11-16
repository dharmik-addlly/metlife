const fs = require('fs');
const path = require('path');
const {chromium} = require('../docs/aiae/india_prototype/node_modules/playwright-core');
const {css: clarityCSS} = require('./review_aiae_clarity.cjs');

const suite = path.resolve(__dirname, '../docs/aiae/blueprint/Four_Document_Suite_V0.1');
const external = '/Users/sahilsingh/Documents/AIAE_master_signoff_document';
const output = '/tmp/aiae-redundancy-review/output';
const files = {
  reviewed: path.join(external, 'AIAE_Master_Sign_Off.html'),
  repository: path.join(suite, 'AIAE_Master_Sign_Off.html'),
  prd: path.join(suite, '01_AIAE_Product_Requirements.html'),
  brd: path.join(suite, '02_AIAE_Business_Requirements.html'),
  architecture: path.join(suite, '03_AIAE_Solution_Architecture.html'),
  technical: path.join(suite, '04_AIAE_Technical_Details.html')
};

// Runs in the browser. Existing source snapshots and diagrams are left intact.
function applyRedundancy({canonical, clarityCSS}) {
  const q = (s, r = document) => [...r.querySelectorAll(s)];
  const norm = s => s.replace(/\s+/g, ' ').trim();
  const pages = () => q('main > section.page');
  const pageFor = id => document.getElementById(id)?.closest('section.page');
  const oldPages = pages();
  const alreadyReviewed=!!document.querySelector('meta[name="aiae-redundancy-reviewed"]');
  const oldIDs = q('[id]').map(e => e.id);
  const before = oldPages.map((p, i) => ({page:i+1, id:p.id, title:p.querySelector('.content > h1')?.textContent || '', ids:[p.id,...q('[id]',p).map(e=>e.id)], originalPages:p.dataset.originalPages||'', text:norm(p.querySelector('.content').textContent)}));
  const oldRecords = q('[data-content-record]').map(e => ({id:e.dataset.contentRecord, text:norm(e.textContent), page:e.closest('section.page')?.id}));
  const ranges = q('.ref-page[data-range-reference]').map(e => ({e, id:oldPages[+e.textContent-1]?.id}));
  const changes = [];
  const redirects = new Map();
  const link = (id, label) => `<a href="#${id}">${label}</a>`;
  const ref = (id, label) => `${link(id,label)} <span class="rd-page-reference">p. <span class="ref-page" data-target="${id}"></span></span>`;
  const table = (heads, rows) => `<table class="jp-table"><thead><tr>${heads.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr><th scope="row">${row[0]}</th>${row.slice(1).map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  const note = (title, body) => `<aside class="jp-note"><h2>${title}</h2><p>${body}</p></aside>`;
  const content = (p, title, intro, body) => {
    const c = p.querySelector('.content');
    const kicker = c.querySelector('p')?.textContent || p.dataset.partLabel || '';
    const aliases = q('[id]', c).map(e=>e.id);
    p.className = 'page suite-page jp-page redundancy-page';
    c.innerHTML = `<p class="jp-kicker">${kicker}</p><h1>${title}</h1>${intro?`<p>${intro}</p>`:''}${body}`;
    for (const id of aliases) if (!document.getElementById(id)) addAlias(id,p);
    p.dataset.redundancyReview = 'consolidated';
    changes.push({page:p.id, title, action:'Consolidated repeated detail; retained unique conditions and references'});
  };
  function addAlias(id, p) {
    const a = document.createElement('span');
    a.id=id; a.className='layout-section-anchor'; a.setAttribute('aria-hidden','true');
    p.querySelector('.content').append(a);
  }
  function removePage(p, destination) {
    if (!p) return;
    const target = pageFor(destination);
    if (!target) throw Error('Missing consolidation target: '+destination);
    for (const e of [p,...q('[id]',p)]) redirects.set(e.id,destination);
    target.dataset.originalPages = [...new Set([...(target.dataset.originalPages||'').split(','),...(p.dataset.originalPages||'').split(',')].filter(Boolean))].join(',');
    changes.push({page:p.id, title:p.querySelector('.content > h1')?.textContent, action:'Removed duplicate page', destination});
    p.remove();
  }
  function setCell(pageID, heading, text) {
    const p=pageFor(pageID); if (!p) return;
    const tr=q('tbody > tr',p).find(r=>norm(r.firstElementChild.textContent)===heading);
    if (!tr) throw Error('Missing scope row: '+heading);
    tr.lastElementChild.innerHTML=text;
    p.dataset.redundancyReview='clarified';
    changes.push({page:p.id,action:'Retained appendix-only scope detail in its PRD authority',heading});
  }

  if(!alreadyReviewed){
  // The PRD is the scope authority. Preserve the additional appendix clauses here.
  setCell('PRD-platform-scope','Single sign-on (SSO) / Entra','MetLife handles pilot SSO integration, application registration and access approvals, including sign-in and role validation before pilot use. AIAE supplies setup notes; required POC permissions still apply.');
  setCell('PRD-platform-scope','CAF, networks and enterprise pipelines','MetLife provisions and operates enterprise environments, networks and pipelines. AIAE supplies draft templates/guidance and deploys the approved candidate in development. Authorised MetLife pipelines apply enterprise changes; agents have no enterprise apply/destroy authority.');
  setCell('PRD-scope','Other markets and regional sharing','Japan is the sole POC market. India discovery, localisation, hosting validation and portability tests are excluded. Other markets need separately agreed workflows, data, technology, compliance rules and expected results. Rollout and cross-region sharing of project/customer data, memory, indexes, logs, telemetry or backups require separate scope and activation approval.');
  setCell('PRD-business-scope','Campaign operation','Publishing/activation on search, social, display or organic channels; targeting controls, bids, budgets and schedules; visitor routing to content, landing pages or acquisition journeys; and optimisation of audiences, creative, channel mix or media spend are excluded. Audience design, campaign briefs, content drafting and review remain included.');
  setCell('PRD-business-scope','D2C intake and routing','Direct-to-consumer intake and routing are excluded. Agent-led intake, return to the sharing agent and approved advisor handoff remain included, using permitted test data and approved APIs or mocks when unavailable.');
  const integration=pageFor('PRD-INTEGRATION');
  if(integration){
    const row=q('tbody > tr',integration).find(r=>norm(r.firstElementChild.textContent)==='Existing ML only');
    if(row&&!/unchanged/.test(row.textContent)) row.lastElementChild.append(' Supplied scores remain unchanged.');
  }
  const scopeTargets={'OOS-PRD-platform-scope':'PRD-platform-scope','OOS-PLATFORM-BOUNDARIES':'OOS-PRD-removals','OOS-PRD-scope':'PRD-scope','OOS-PRD-scope-detail':'PRD-INTEGRATION','OOS-PRD-business-scope':'PRD-business-scope'};
  for(const [id,target]of Object.entries(scopeTargets)) if(pageFor(id)&&pageFor(target)) removePage(pageFor(id),target);
  const scopeIndex=pageFor('OOS-appendix');
  if(scopeIndex) content(scopeIndex,'Out-of-Scope Register','Use the PRD records below for exclusions, included alternatives and responsibility boundaries.',table(['Scope record','Covers'],[
    [ref('PRD-platform-scope','Platform exclusions'),'Architecture generation, SSO/Entra, CAF and enterprise provisioning.'],
    [ref('OOS-PRD-removals','Recorded product removals'),'ARB workflow, enterprise approval/evidence administration, and budget/time management; recorded decision and outstanding business agreement.'],
    [ref('PRD-scope','Delivery exclusions'),'Production data and operations, other markets, regional sharing and platform self-improvement.'],
    [ref('PRD-INTEGRATION','Integration boundaries'),'Approved APIs, external database access, unrelated code, supplied scores and existing models.'],
    [ref('PRD-business-scope','Business-feature exclusions'),'Campaign operation, chatbots, D2C, coaching/role-play and win/loss analysis.']
  ])+note('Changing scope','A separate product decision records the reason, owner, business agreement and delivery impact. Required POC controls and in-scope Planned/New features remain applicable.'));

  // Architectural selection and implementation inventory have different jobs.
  const stack=pageFor('SAD-CLI');
  if(stack){
    content(stack,'Technology stack · selection and references','Confirm approved versions, compatibility and access before use. The detailed package and command inventories are maintained in Technical Design.',table(['Layer','Selection and detailed reference'],[
      ['API and workflow','FastAPI/Pydantic, PostgreSQL and LangGraph with PostgreSQL checkpoints. '+ref('TDD-LIB1','Platform core')+'; '+ref('TDD-LIB2','Intake and tools')+'.'],
      ['Code and execution','Repository parsing, change control, bounded retries and process handling. '+ref('TDD-LIB3','Code understanding')+'; '+ref('TDD-LIB4','Execution and adapters')+'.'],
      ['Workspace','React/Vite, diagrams and code review. '+ref('TDD-FE1','Interface')+'; '+ref('TDD-FE2','Build and lint')+'; '+ref('TDD-FE3','Data and content')+'; '+ref('TDD-FE4','Testing and types')+'.'],
      ['Build and delivery',ref('TDD-CLI1','Repository and backend commands')+'; '+ref('TDD-CLI-BUILD','Frontend and container builds')+'; '+ref('TDD-CLI2','Infrastructure and target-project tools')+'. Use locked dependencies and approved execution locations.'],
      ['Hosted services',ref('SAD-STACK-INFRA','Infrastructure responsibilities')+' and '+ref('INFRA-AIAE','component register')+'. MetLife provisions the development environment.']
    ])+note('Execution authority','MetLife retains protected merges and enterprise deployment authority. The selected repository declares its approved compiler, build and tests.'));
    for(const id of ['SAD-STACK-CONTINUED','SAD-FRONTEND','SAD-FRONTEND-CONTINUED','SAD-STACK-CLI']) removePage(pageFor(id),'SAD-CLI');
    const toc=pageFor('SAD-contents');
    if(toc){const a=toc.querySelector('a[href="#SAD-CLI"] .v24-toc-label');if(a)a.textContent='Technology stack and inventory references';}
  }
  const infra=pageFor('SAD-STACK-INFRA');
  if(infra)content(infra,'Infrastructure responsibilities','MetLife-managed development services support two separate runtimes. The component register lists the services to provision.',table(['Boundary','Design responsibility'],[
    ['AIAE platform','Host the workspace, API and workers; persist platform state and checkpoints in PostgreSQL and files in Blob Storage. Keep secrets outside application code.'],
    ['Generated Japan POC','Use restricted build/test jobs and a separate reviewer workload, database, files and permissions. '+ref('INFRA-POC','POC infrastructure and provisioning decisions')+'.'],
    ['Models and diagnostics','Use approved MetIQ routes; LangSmith content traces need separate regional/data approval. Azure Monitor holds development diagnostics. '+ref('SAD-MODELS','Model qualification')+'.'],
    ['Code and deployment','Separate application and infrastructure repositories. Use approved packages, registry and authorised pipelines. '+ref('INFRA-AIAE','Infrastructure component register')+'.'],
    ['Queue decision','Current commands use PostgreSQL. Azure Service Bus is optional and requires an explicit decision before provisioning.']
  ])+note('Development boundary','Production deployment and monitoring are excluded. MetLife confirms hosting, networking, approved versions, capacity, access and service owners before dependent activation.'));

  // Keep one component inventory and move provisioning-only decisions alongside it.
  const infraMain=pageFor('INFRA-AIAE'), infraOps=pageFor('INFRA-OPERATING');
  if(infraMain&&infraOps){
    const rows=[...q('tbody > tr',infraMain),...q('tbody > tr',infraOps)].filter(r=>r.children.length===2).map(r=>[r.children[0].innerHTML,r.children[1].innerHTML]);
    const stackLine=q('p',infraOps).find(p=>p.textContent.startsWith('Application stack:'))?.outerHTML||'';
    content(infraMain,'AIAE infrastructure components','MetLife confirms and provisions the services below for the development environment.',table(['Component','Purpose'],rows)+stackLine);
    removePage(infraOps,'INFRA-AIAE');
  }
  const poc=pageFor('INFRA-POC'), models=pageFor('INFRA-MODELS');
  if(poc&&models){
    const rows=q('tbody > tr',poc).map(r=>[r.children[0].innerHTML,r.children[1].innerHTML]);
    const caption=poc.querySelector('.infra-caption')?.innerHTML||'';
    const decisions=q('.infra-decisions dl > div',models).map(r=>[r.querySelector('dt').textContent,r.querySelector('dd').textContent]);
    content(poc,'Generated POC infrastructure and provisioning','AIAE uses PostgreSQL. Each generated POC has its own approved database; SQLite is permitted for the request.',table(['POC component','Purpose'],rows)+`<p>${caption}</p><h2>MetLife decisions before provisioning</h2>`+table(['Decision','Required confirmation'],decisions)+`<p class="jp-source">${link('SAD-MODELS','MetIQ model options and qualification')} are maintained in Solution Architecture.</p>`);
    removePage(models,'INFRA-POC');
  }
  const modelPage=pageFor('SAD-MODELS');
  if(modelPage&&!modelPage.querySelector('[data-redundancy-model-source]')){
    const p=document.createElement('p');p.className='sa-caption';p.dataset.redundancyModelSource='true';
    p.innerHTML='Model purposes are proposed for AIAE. Official model references checked 11 November 2026: <a href="https://developers.openai.com/api/docs/models">OpenAI</a> and <a href="https://platform.claude.com/docs/en/models/overview">Anthropic</a>.';
    modelPage.querySelector('.content').append(p);
    changes.push({page:modelPage.id,action:'Retained model reference date and sources from consolidated appendix'});
  }
  const infraIndex=pageFor('INFRA-appendix');
  if(infraIndex)content(infraIndex,'Infrastructure Requirements','Supporting infrastructure requirements for Part 3 · Solution Architecture and Infrastructure.',table(['Register','Contents'],[
    [ref('INFRA-AIAE','AIAE infrastructure components'),'Hosting, network, data, secrets, models, diagnostics, code and delivery.'],
    [ref('INFRA-POC','Generated POC infrastructure and provisioning'),'Application runtime, database/storage, separate model access and pending capacity/recovery decisions.'],
    [ref('SAD-MODELS','MetIQ model options and qualification'),'One core model first; optional routes require qualification and approval.']
  ]));

  if(!canonical){
    // These three old pages repeat the new detailed JP requirements.
    const japan=pageFor('ED-34');
    if(japan){
      content(japan,'Japan implementation references','Detailed product behaviour is maintained in the Japan PRD. Use the implementation and test references below when building the selected features.',table(['Feature group','Product authority','Technical reference'],[
        ['Inputs, identity and journeys',link('PRD-JP-INTAKE','JP-01–JP-03')+'; '+link('PRD-JP-ROUTES-1','JP-04')+'; '+link('PRD-JP-ROUTES-2','JP-05–JP-07'),link('TDD-DATA','Field mapping')+'; '+link('RES-CAPABILITIES','Capability contracts')+'.'],
        ['Persona, intent and Japanese content',link('PRD-JP-CONTENT','JP-08–JP-10'),link('RES-AI-PLAN','AI-feature plan')+'; '+link('TDD-JAPAN-UAT','Language and comparison checks')+'.'],
        ['Human reviews',link('PRD-JP-GATES','JP-11–JP-12'),link('RES-CAPABILITIES','Version-bound decisions')+'; '+link('RES-JAPAN','Japan baseline')+'.'],
        ['Contact, revival and next action',link('PRD-JP-CONTACT','JP-13–JP-15')+'; '+link('PRD-JP-REVIVAL','JP-16–JP-18'),link('RES-CONNECTORS','Approved service adapters')+'; '+link('RES-OCASES','Replay checks')+'.'],
        ['Handoff, events and screens',link('PRD-JP-HANDOFF','JP-19–JP-20')+'; '+link('PRD-JP-OPERATIONS','JP-21–JP-23'),link('RES-OUTCOMES','Outcome-event contract')+'; '+link('RES-METRICS','Metrics')+'.'],
        ['Administration, batches and recovery',link('PRD-JP-ADMIN','JP-24–JP-27'),link('TDD-RECOVERY','Recovery proof')+'; '+link('TDD-AUTHZ','Access controls')+'.']
      ])+note('Reference and validation','The local lead_nurturing inventory was reviewed on 12 November 2026. The Japan coverage register records the inspected files and feature mapping. Source code is reference evidence; it does not establish approved Japan policy, connected APIs, passed tests or completed AIAE delivery. '+link('PRD-JP-COVERAGE','JP-29–JP-30 define coverage and original UAT mapping')+'.'));
      removePage(pageFor('ED-35'),'ED-34');removePage(pageFor('ED-36'),'ED-34');
    }
    const api=pageFor('ED-19'), apiNext=pageFor('ED-20');
    if(api&&apiNext){
      const rows=[...q('.ed-record',api),...q('.ed-record',apiNext)].map(r=>[r.querySelector('dt').innerHTML,r.querySelector('dd').innerHTML]);
      rows.push(['Contract examples','Include success, invalid input, denied access, timeout, duplicate and unavailable-service examples. Keep credentials in approved secret references; record permitted data and idempotency.']);
      content(api,'External API contract requirements','The system owner supplies and approves actual endpoints and formats. Missing details hold the affected adapter; use an explicit mock where access is unavailable.',table(['Contract area','Required definition'],rows)+note('Integration boundaries',link('PRD-INTEGRATION','PRD integration requirements')+' govern approved APIs, existing models and code ownership. External data-service APIs must not expose direct SQL, database credentials or arbitrary query endpoints. Internal platform/POC persistence keeps its separately approved database access.'));
      removePage(apiNext,'ED-19');
    }
    const extensions=pageFor('ED-21');
    if(extensions){
      const r=q('.ed-record',extensions).find(r=>r.querySelector('dt').textContent==='Required API definition');
      if(r){r.querySelector('dd').innerHTML='Use the versioned '+link('TDD-EXTERNAL-CONTRACT','external API contract requirements')+' and its required success/failure examples. The connector registry below records the enabled adapter.';changes.push({page:extensions.id,action:'Replaced duplicate contract-field list with its authority'});}
    }
    const handover=pageFor('ED-48'), handoverNext=pageFor('ED-51');
    if(handover&&handoverNext){
      content(handover,'Handover package and receipt','Freeze the checked build and deliver separate AIAE platform and generated-POC manifests. MetLife checks the exact packages and records receipt; formal acceptance is a separate decision.',table(['Package section','Required content'],[
        ['Identity and scope','Package ID/type, system/version, request, exclusions, draft-only parts, repository/tree hash and image digest.'],
        ['Design and data','Requirement, screen flow, ER model, field mapping, migration, test data and review-plan versions.'],
        ['Build and connections','Source, locked dependencies and licences, build scripts, development deployment configuration, approved API schemas/mocks and fixtures.'],
        ['Results','Actual checks, review outcomes, defects, accepted differences, blocked/not-run work and known limits bound to the build.'],
        ['Operations and inventory','Install, configure, start, check, reset, stop, backup/restore and recovery runbooks; service contacts and secret placeholders. For every file: relative path, media type, size and SHA-256. Exclude credentials and unapproved data.']
      ])+note('Independent-operation exercise','Name MetLife repository, administration, service and recovery owners. Supply approved service/licence access so no vendor-only credentials or Addlly-hosted services are needed. In a clean approved development environment, the receiving team verifies hashes, builds, configures, starts, tests, stops and restores the package, reviews a code difference and completes one agreed change without vendor intervention. Record operator, versions, expected/actual results and remaining gaps. Missing files, evidence or dependencies return to AIAE and remain acceptance issues.')+`<p class="jp-source">Development diagnostics cover health, jobs, checks and safe errors. Production monitoring, live KPI feeds, operations and additional regional activation require separate MetLife scope and approval.</p>`);
      removePage(handoverNext,'ED-48');
      const isolation=pageFor('ED-50');if(isolation)isolation.querySelector('.content > h1').textContent='POC isolation';
    }
  } else {
    // Older editions split sections mid-page. Replace only the affected ranges,
    // retaining any unrelated leading material (notably delivery-risk rows).
    const replaceRange=(startTitle,endTitle,markup,{retainPrefix=false}={})=>{
      const ps=pages(),start=ps.findIndex(p=>q('.content h1,.content h2',p).some(h=>norm(h.textContent)===startTitle));
      const end=ps.findIndex((p,i)=>i>start&&norm(p.querySelector('.content > h1')?.textContent||'')===endTitle);
      if(start<0||end<0)throw Error('Consolidation range missing: '+startTitle+' / '+endTitle);
      const range=ps.slice(start,end),first=range[0],c=first.querySelector('.content');
      const heading=q('h1,h2',c).find(h=>norm(h.textContent)===startTitle);
      let block=heading;while(block.parentElement!==c)block=block.parentElement;
      const keep=retainPrefix&&q('h1',c).some(h=>h!==heading&&(h.compareDocumentPosition(heading)&Node.DOCUMENT_POSITION_FOLLOWING));
      const fragment=new DOMParser().parseFromString('<main>'+markup+'</main>','text/html').querySelector('main');
      const replacements=[...fragment.children].map(p=>document.importNode(p,true));
      const insertBefore=keep?ps[start+1]:first;
      for(const p of replacements){p.dataset.originalPages='';p.dataset.originalPage='';insertBefore.before(p);}
      for(const p of range){
        const dest=replacements.find(n=>[n,...q('[id]',n)].some(e=>p.id===e.id))||replacements[0];
        for(const e of [p,...q('[id]',p)])redirects.set(e.id,dest.id);
        if(p===first&&keep){let n=block;while(n){const next=n.nextSibling;n.remove();n=next;}}else p.remove();
      }
      changes.push({page:replacements[0].id,action:'Consolidated repeated section in older pagination',sourcePages:range.map(p=>p.id)});
    };
    if(pageFor('JAPAN-capabilities-1'))replaceRange('Japan capabilities · 1 of 3','Verification · data and generation',canonical.japan);
    if(pageFor('TDD-EXTERNAL-CONTRACT'))replaceRange('External API contract requirements','Mock endpoint and payload examples',canonical.api);
    if(pageFor('TDD-09'))replaceRange('Handover package and receipt','After handover · simulated improvement',canonical.handover,{retainPrefix:true});
  }
  const marker=document.createElement('meta');marker.name='aiae-redundancy-reviewed';marker.content='2026-11-13';document.head.append(marker);
  }

  // Keep old bookmarks usable at the retained authority, without repeated text.
  for(const [id,target]of redirects)if(!document.getElementById(id)&&pageFor(target))addAlias(id,pageFor(target));
  for(const old of before)for(const id of old.ids)if(!document.getElementById(id)){
    const target=redirects.get(old.id);if(!target||!pageFor(target))throw Error('Unmapped bookmark: '+id);
    addAlias(id,pageFor(target));
  }
  // Some references already point at other files in standalone editions.
  // Resolve them locally when possible; otherwise use the appropriate suite part.
  const partFile=id=>/^PRD-|^JP-|^OOS-PRD-removals$/.test(id)?'01_AIAE_Product_Requirements.html':/^SAD-|^RES-CAPABILITIES$|^RES-ALTERNATIVES$/.test(id)?'03_AIAE_Solution_Architecture.html':/^TDD-|^RES-|^JAPAN-/.test(id)?'04_AIAE_Technical_Details.html':'AIAE_Master_Sign_Off.html';
  for(const a of q('a[href*="#"]')){
    const raw=a.getAttribute('href');if(/^(https?:|mailto:)/.test(raw))continue;
    const id=decodeURIComponent(raw.slice(raw.indexOf('#')+1));
    if(document.getElementById(id))a.setAttribute('href','#'+id);
    else if(raw.startsWith('#'))a.setAttribute('href',partFile(id)+'#'+id);
  }
  const final=pages(),idPage=new Map();
  final.forEach((p,i)=>{p.dataset.page=String(i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${final.length}</span>`;for(const e of [p,...q('[id]',p)])idPage.set(e.id,i+1);});
  for(const {e,id}of ranges)if(e.isConnected&&idPage.has(id))e.textContent=idPage.get(id);
  for(const r of q('.ref-page[data-target]'))if(idPage.has(r.dataset.target))r.textContent=idPage.get(r.dataset.target);else r.remove();
  // High-specificity print typography already used by the Japan PRD.
  if(!document.getElementById('aiae-clarity-japan-style')){const s=document.createElement('style');s.id='aiae-clarity-japan-style';s.textContent=clarityCSS;document.head.append(s);}
  let spacing=document.getElementById('aiae-redundancy-style');if(!spacing){spacing=document.createElement('style');spacing.id='aiae-redundancy-style';document.head.append(spacing);}
  const selector='html body #document:not(#er1):not(#er2):not(#er3):not(#er4):not(#er5):not(#er6):not(#er7):not(#er8):not(#gantt-override):not(#clarity-override) > #INFRA-AIAE.redundancy-page.jp-page .content .jp-table';
  const common=selector.slice(0,selector.indexOf(' > '))+' > .redundancy-page.jp-page .content';
  spacing.textContent=selector+' :is(th,td) {padding-top:1.7mm!important;padding-bottom:1.7mm!important;} '+selector+' th:first-child {width:36%!important;} '+selector+' small {display:block!important;margin-top:.4mm!important;font-size:8.5pt!important;line-height:1.25!important;font-weight:400!important;letter-spacing:0!important;} '+common+' :is(.rd-page-reference,.ref-page) {color:#486779!important;font-size:9pt!important;font-weight:400!important;white-space:nowrap!important;}';
  const ids=q('[id]').map(e=>e.id),records=new Map(q('[data-content-record]').map(e=>[e.dataset.contentRecord,norm(e.textContent)]));
  return {beforePages:before.length,pages:final.length,changes,missingIDs:oldIDs.filter(id=>!document.getElementById(id)),duplicateIDs:ids.filter((id,i)=>ids.indexOf(id)!==i),brokenLinks:q('a[href^="#"]').filter(a=>!document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a=>a.hash),pageMap:final.map((p,i)=>({page:i+1,id:p.id,originalPages:p.dataset.originalPages||'',title:p.querySelector('.content > h1')?.textContent||'',part:p.dataset.partCode})),before,removedRecords:oldRecords.filter(r=>!records.has(r.id)),changedRecords:oldRecords.filter(r=>records.has(r.id)&&records.get(r.id)!==r.text).map(r=>({...r,after:records.get(r.id)}))};
}

async function main(){
  fs.mkdirSync(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
  try{
    let canonical;
    for(const [label,file]of Object.entries(files)){
      const p=await browser.newPage({viewport:{width:1200,height:1300}});await p.goto('file://'+file);await p.evaluate(()=>document.fonts.ready);
      const audit=await p.evaluate(applyRedundancy,{canonical:label==='reviewed'?null:canonical,clarityCSS});
      for(const k of ['missingIDs','duplicateIDs','brokenLinks'])if(audit[k].length)throw Error(label+' '+k+': '+JSON.stringify(audit[k]));
      if(label==='reviewed')canonical=await p.evaluate(()=>({
        japan:['ED-34','ED-37','ED-38','ED-39'].map(id=>document.getElementById(id).outerHTML).join('\n'),
        api:['ED-19','ED-21','ED-22'].map(id=>document.getElementById(id).outerHTML).join('\n'),
        handover:['ED-48','ED-49','ED-50'].map(id=>document.getElementById(id).outerHTML).join('\n')
      }));
      fs.writeFileSync(path.join(output,label+'.html'),await p.content());
      fs.writeFileSync(path.join(output,label+'-audit.json'),JSON.stringify(audit,null,2));
      console.log(JSON.stringify({label,before:audit.beforePages,after:audit.pages,changes:audit.changes.length,removedRecords:audit.removedRecords.length}));
      await p.close();
    }
  }finally{await browser.close();}
}
module.exports={applyRedundancy,files,output};
if(require.main===module)main().catch(e=>{console.error(e);process.exit(1)});
