/* Apply Pris's supplied review to the current master; preserve prior edits and stable anchors. */
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {chromium}=require('../docs/aiae/india_prototype/node_modules/playwright-core');
const suite=path.resolve(__dirname,'../docs/aiae/blueprint/Four_Document_Suite_V0.1');
const work='/tmp/aiae-pris-amendments';
const files=['AIAE_Master_Sign_Off','02_AIAE_Business_Requirements','01_AIAE_Product_Requirements','03_AIAE_Solution_Architecture','04_AIAE_Technical_Details','AIAE_Infrastructure_Requirements','AIAE_Out_of_Scope'];
function amend(){
 const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
 const get=id=>document.getElementById(id), page=id=>get(id)?.closest('section.page');
 if(get('pris-review-amendments'))throw Error('Amendments already present; use the current document rather than reapplying.');
 const before=$$('main>section.page').map(p=>({id:p.id,page:Number(p.dataset.page),html:p.querySelector('.content')?.innerHTML}));
 const set=(id,selector,text)=>{const p=get(id);if(p){const el=p.querySelector(selector);if(!el)throw Error(id+' missing '+selector);el.textContent=text;}};
 const exact=(oldText,newText)=>{let count=0;for(const el of $$('.content p,.content td,.content th,.content h1,.content h2,.content h3,.content strong,.content b,.content span,.content small,.content dd')){if(el.textContent.trim()===oldText&&!el.querySelector('p,td,th')){el.textContent=newText;count++;}}return count;};
 const replace=(from,to)=>{const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT,{acceptNode:n=>n.parentElement.closest('style,script')?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});let n;while(n=w.nextNode())n.textContent=n.textContent.replace(from,to);};
 const row=(id,heading,newHeading,text)=>{const tr=[...(get(id)?.querySelectorAll('tbody tr')||[])].find(r=>r.firstElementChild.textContent.trim()===heading);if(!tr)throw Error('Missing row '+id+' / '+heading);tr.firstElementChild.textContent=newHeading;tr.lastElementChild.textContent=text;};
 const note=(id,heading,text)=>{const p=get(id);if(!p)return;const n=document.createElement('aside');n.className='pris-note';const b=document.createElement('b'),t=document.createElement('p');b.textContent=heading;t.textContent=text;n.append(b,t);p.querySelector('.content').append(n);};
 const purpose='AIAE core platform capabilities are market agnostic. Market-specific business requirements, workflows, rules, integrations and governance controls are supplied through configurable context rather than hard-coded into the AIAE core. The POC Dataset is used as the reference dataset to generate the Validation Output for simulated validation.';
 const agree='Expected results and pass thresholds against agreed business test criteria and AIAE platform test criteria, including usability, output and build time where agreed; permitted differences and simulation criteria.';
 const india='The POC Dataset is the current validation input. India data may be included for additional simulated validation if it becomes available within a timeframe Addlly can accommodate without impacting delivery, subject to agreement (TBD). This does not commit to another market rollout or permit cross-region data sharing.';
 const governance='The approved BRD is the single source of truth for business requirements, rules, journeys, business-feature exclusions and functional acceptance. The PRD defines AIAE platform capabilities supporting that framework and must not override it.';
 // Preserve technical anchors while physically moving the business requirements out of the PRD.
 const moved=$$('main>section[id^="PRD-JP-"]');
 for(const id of ['PRD-RULES','PRD-business-scope'])if(get(id))moved.push(get(id));
 for(const p of moved){
  get('BRD-glossary').before(p);p.dataset.partCode='1';p.dataset.partLabel='Business Requirements';p.dataset.businessAuthority='BRD';p.dataset.movedFrom='PRD';delete p.dataset.prdSection;
  p.querySelector('.ph span').textContent='01 / Business Requirements · Review draft';
  const kicker=p.querySelector('.jp-kicker,.prd-section-kicker');if(kicker)kicker.textContent=p.id==='PRD-RULES'?'Business requirements / Business rules':p.id==='PRD-business-scope'?'Business requirements / Business-feature exclusions':'Business requirements / POC Dataset reference and acceptance';
 }
 for(const id of ['PRD-platform-scope','OOS-PRD-removals']){const p=get(id);get('PRD-INTEGRATION').before(p);p.dataset.prdSection='03';const k=p.querySelector('.prd-section-kicker');if(k)k.textContent='Product requirements / 03 · Platform scope and exclusions';}
 const numbering={'PRD-INTEGRATION':['04','External integrations and dependencies'],'PRD-ACCEPTANCE':['05','Acceptance, quality and handover'],'PRD-QUALITY':['05','Acceptance, quality and handover'],'PRD-scope':['06','Exclusions, product decisions and future scope'],'PRD-glossary':['07','Glossary and definitions']};
 for(const [id,[num,label]]of Object.entries(numbering)){const p=get(id);p.dataset.prdSection=num;const k=p.querySelector('.prd-section-kicker');if(k)k.textContent=`Product requirements / ${num} · ${label}`;}
 // Name and output terminology, including SVG text nodes; data-source code references remain intact.
 replace(/AI[- ]First Adaptive Engineering/gi,'AI-First Agent Engineering');
 replace(/AIAE Lead Management POC/g,'AIAE Engineering Platform POC');
 const phrases=[
 [/generated Japan Lead Nurturing POC/gi,'Validation Output'],[/generated Japan application/gi,'Validation Output'],[/generated Japan POC/gi,'Validation Output'],[/generated Japan Lead Nurturing/gi,'Validation Output'],[/Japan Lead Nurturing POC/g,'POC Dataset reference'],[/Japan Lead Nurturing/g,'POC Dataset reference'],[/Japan lead-management POC/gi,'Validation Output'],[/Japan lead management/gi,'simulated regional E2E Lead Management'],[/Japan POC/gi,'POC Dataset'],[/Japan application/gi,'Validation Output'],[/Japan validation/gi,'simulated validation'],[/Japan improvement simulation/gi,'post-handover improvement simulation'],[/Japan baseline/gi,'POC Dataset baseline'],[/Japan reference \/ candidate/gi,'POC Dataset / Validation Output'],[/Japan reference assets/gi,'POC Dataset reference assets'],[/Japan reference/gi,'POC Dataset reference'],[/Japan requirements/gi,'business requirements in the BRD'],[/Japan nurturing requirements/gi,'BRD business requirements'],[/Japan lead-nurturing requirements/gi,'BRD business requirements'],[/Japan nurturing reference/gi,'POC Dataset reference'],[/Japan business baseline/gi,'BRD business acceptance framework'],[/Japan UAT baseline/gi,'BRD functional acceptance framework'],[/Japan UAT mapping/gi,'BRD acceptance mapping'],[/initial Japan validation/gi,'initial simulated validation'],[/Japan test-data business-process simulation/gi,'business-process simulation using the POC Dataset'],[/Japan test data/gi,'POC Dataset test data'],[/Japan business and technical result packs/gi,'POC Dataset business and technical result packs'],[/Japan business and technical results/gi,'versioned business and technical results'],[/Japan business outcomes/gi,'simulated business outcomes'],[/selected Japan journeys/gi,'selected BRD journeys'],[/Japan-only/gi,'POC Dataset-based'],[/JAPAN VALIDATION/g,'SIMULATED VALIDATION']
 ];for(const [from,to]of phrases)replace(from,to);
 // Executive summary: unambiguous platform/input/output construct.
 set('MASTER-cover','.publication-purpose','Build the market-agnostic AI-First Agent Engineering platform to generate a simulated regional E2E Lead Management solution (Validation Output). Use the existing Japan POC dataset (POC Dataset) solely as input for simulated validation. Four parts share one sign-off page.');
 set('MASTER-executive-overview','.executive-definition-copy p','It coordinates discovery, planning, generation, checks and named human review. Configurable context supplies market-specific business requirements and controls; the existing Japan dataset is the POC Dataset, not a POC market.');
 const pair=$$('#MASTER-executive-overview .executive-pair article');
 pair[0].querySelector('h3').textContent='AI-First Agent Engineering';pair[0].querySelector('p').textContent='Market-agnostic core; business requirements and governance come through configurable context.';
 pair[1].querySelector('h3').textContent='Validation Output';pair[1].querySelector('p').textContent='A simulated regional E2E Lead Management solution generated using the POC Dataset as validation input.';
 set('MASTER-executive-overview','.executive-subhead:last-of-type','02 Simulated validation sequence');
 const steps=$$('#MASTER-executive-overview .executive-steps article p');
 steps[0].textContent='MetLife supplies the POC Dataset and agrees the BRD business criteria, platform criteria, permitted data and API formats.';
 steps[1].textContent='AIAE generates the Validation Output with a usable interface, code, automated checks and development deployment using approved APIs or mocks.';
 steps[2].textContent='Business UAT accepts the BRD test cases and functionality. Priscilla reviews usability and technical output; platform criteria are checked separately.';
 set('MASTER-executive-overview','.executive-outcome p','Validate both the AIAE platform and its Validation Output through separate agreed criteria. After review and handover, uploaded simulated business/technical results can support human-reviewed improvements to the Validation Output.');
 set('MASTER-responsibility-overview','.executive-agreement p',agree);
 const stages=$$('#MASTER-responsibility-overview .aiae-stage-grid article p');
 stages[0].textContent='Agree BRD requirements, the POC Dataset, business/platform test criteria and permitted API contracts.';
 stages[4].textContent='Run development and platform checks. Business UAT accepts the BRD test cases/functionality; Priscilla reviews usability and technical output.';
 set('MASTER-responsibility-overview','.improvement-boundary p','Use approved non-production POC Dataset inputs and simulated outcomes. Recommendations change the Validation Output only after human approval; AIAE agents, models and guardrails do not change automatically.');
 const execNotes=$$('#MASTER-responsibility-overview .executive-outcome p');if(execNotes.length)execNotes.at(-1).textContent='Simulated validation in development with approved APIs or mocks. Optional India data is subject to timely availability and no delivery impact; no production rollout is committed.';
 // PRD purpose uses the exact paragraph requested in the email.
 set('PRD-summary','.prd-purpose p','Validate the market-agnostic AIAE platform by generating a simulated regional E2E Lead Management Validation Output.');
 const flow=$$('#PRD-summary .prd-flow li');flow[0].querySelector('b').textContent='POC Dataset + BRD';flow[0].querySelector('p').textContent='Reference inputs and approved business criteria.';flow[1].querySelector('p').textContent='Generate and check the Validation Output.';flow[2].querySelector('p').textContent='Separate platform review and business UAT.';
 const summary=get('PRD-summary');
 row('PRD-summary','AIAE platform','AIAE platform',purpose);
 row('PRD-summary','Validation Output','Validation Output','Runnable simulated regional E2E Lead Management solution with the approved interface and BRD-defined behaviour.');
 row('PRD-summary','Validation evidence','Validation evidence','Separate platform test results and BRD functional acceptance evidence, with exact input/output versions, code differences and recorded decisions.');
 const boundary=summary.querySelector('.prd-scope-note p');boundary.textContent='Simulated validation in a controlled development environment using approved non-production inputs and supplied APIs or mocks. Market-specific behaviour is configured. The approved BRD governs business scope.';
 set('PRD-02','.prd-stage-intro, .prd-intro, p.prd-catalogue-note','Platform capabilities below support the approved BRD business stages. Final journey-flow confirmation follows the prototype/V1 demo; business requirements and acceptance remain in the BRD.');
 // Business reference inventory is retained, but no longer a parallel PRD authority.
 set('PRD-JP-OVERVIEW','h1','POC Dataset · business reference and journeys');
 set('PRD-JP-OVERVIEW','.jp-intro, .intro, .content > h1 + p','The Japan-origin POC Dataset supplies reference examples for simulated regional E2E Lead Management validation. Business owners reconcile these examples, journeys and expected cases into the approved BRD acceptance framework; they are configurable context, not hard-coded AIAE features.');
 exact('In scope · Requirements, not a claim of completed delivery','BRD reference inventory · Subject to agreed applicability and business acceptance');
 replace(/New JP IDs are product requirements, not replacements for original UAT IDs\./g,'JP IDs are retained BRD reference identifiers, not a separate PRD requirement set or replacements for approved business case IDs.');
 replace(/PRD requirements/g,'BRD reference IDs');
 exact('Japan coverage and acceptance','POC Dataset coverage and business acceptance');
 const coverage=get('PRD-JP-COVERAGE');
 coverage.querySelectorAll('.jp-requirement').forEach(r=>{if(r.id==='JP-30'){r.querySelector('h2').textContent='BRD acceptance cases and permitted differences';const ps=[...r.querySelectorAll('p')];ps[0].textContent='Use the functional acceptance framework defined in the approved BRD. Map selected POC Dataset reference cases to business requirements, fixture and candidate versions, expected/actual results, reviewer, defect and evidence. Preserve original source IDs where applicable.';ps.at(-1).innerHTML='<b>Acceptance:</b> Account for every BRD-approved business case as passed, failed or untested, with applicability and reasons for permitted differences. The source dataset’s case count does not determine platform acceptance.';}});
 const coverageNote=[...coverage.querySelectorAll('.jp-note')].find(n=>n.textContent.includes('Baseline still required'));if(coverageNote)coverageNote.querySelector('p').textContent='Business/QA approve the functional acceptance framework, selected source examples, expected results, thresholds and permitted differences before business UAT. Preserve source identifiers and provenance. Priscilla separately reviews usability and technical output; no dedicated Japan reviewer is assumed.';
 set('PRD-RULES','h1','Business rules and acceptance decisions');
 set('PRD-RULES','.prd-scope-note p, .prd-handover p','Business owns the rule set, expected cases and business UAT acceptance in this BRD. Priscilla reviews usability and technical output. Unresolved rules have an owner and next action; dependent checks remain untested until resolved.');
 note('PRD-RULES','Platform support is specified in PRD Section 03','The platform must accept versioned rules and expected cases through context, validate missing/contradictory inputs, enforce configured human gates and retain traceable outcomes. Rule values and business decisions remain BRD-owned.');
 // Acceptance responsibilities are explicitly separated.
 set('PRD-ACCEPTANCE','.prd-catalogue-note',agree);
 row('PRD-ACCEPTANCE','AIAE platform','AIAE platform','Demonstrate the agreed platform criteria: context/version protection, project isolation, configured human gates, generation, code changes, recovery and independent handover. Priscilla reviews/approves usability and technical output; measure build time where agreed.');
 row('PRD-ACCEPTANCE','Validation Output','Validation Output','Assess business functionality and test cases against the functional acceptance framework defined in the approved BRD. Business UAT acceptance provides approval of those cases and functionality; source case counts do not set PRD acceptance.');
 set('PRD-ACCEPTANCE','.prd-handover p','Business UAT accepts the test cases and business functionality under the approved BRD. Priscilla separately reviews/approves usability and technical output. Record each decision, tested version, evidence and date. Untested is not passed; permitted differences and failed-case treatment must be agreed.');
 set('PRD-ACCEPTANCE','.prd-boundary-note','Business functionality and AIAE platform capabilities have separate criteria and approval records. No dedicated Japan reviewer is assumed.');
 row('PRD-QUALITY','Usability and Japanese output','Usability and technical output','Priscilla reviews/approves usability and technical output against agreed tasks and output criteria. Business UAT accepts business functionality and test cases under the approved BRD; language-specific examples are included only as agreed business criteria.');
 row('PRD-scope','Other markets and regional sharing','Validation inputs and regional sharing',india+' Any rollout and cross-region sharing of project/customer data, memory, indexes, logs, telemetry or backups requires separate authorisation.');
 const future=[...get('PRD-scope').querySelectorAll('aside p')].at(-1);if(future)future.textContent='Additional India validation data may be considered on the no-delivery-impact basis above. Production operation, market rollout and improvement from live outcomes remain separate scope decisions; no future delivery date is committed.';
 // Source-of-truth and reviewer consistency in business pages.
 set('BRD-REGIONAL','h1','Agree the POC Dataset and business framework');
 row('BRD-REGIONAL','Cleaned business requirements in the BRD','Approved BRD requirements','Version, business owner, selected E2E journeys, rules, expected behaviour and acceptance criteria. The BRD is the business authority.');
 row('BRD-REGIONAL','Existing POC Dataset reference','POC Dataset','Existing Japan POC dataset, source/version and permitted test records. It is input for simulated validation, not a POC market or a requirement to recreate the existing application.');
 row('BRD-REGIONAL','All 58 original UAT cases','Business acceptance framework','Business/QA approve the selected cases, applicability, expected results and thresholds in this BRD. Preserve original POC Dataset case IDs where used; no fixed source-pack count defines acceptance.');
 row('BRD-REGIONAL','Comparison decisions','Separate validation decisions','Business UAT accepts test cases and business functionality. Priscilla reviews usability and technical output. Agree permitted differences, simulation criteria and build-time measurement where applicable; no dedicated Japan reviewer is assumed.');
 set('BRD-REGIONAL','.bc-note p, .note p, .enterprise-note p','Agnisha coordinates Business/QA approval of the BRD framework and POC Dataset applicability. Priscilla reviews usability and technical output. Record actual input versions, decisions, evidence and dates; missing inputs hold the affected work.');
 set('BRD-JAPAN-VALIDATION','h1','Validate the platform and Validation Output');
 set('BRD-JAPAN-VALIDATION','.bc-intro','Use the POC Dataset solely as input to generate the simulated regional E2E Lead Management Validation Output. Assess business functionality against the approved BRD framework and platform capability against separate AIAE criteria.');
 const validationPair=$$('#BRD-JAPAN-VALIDATION .bc-validation-pair > *');
 for(const node of validationPair){const label=node.querySelector('small');if(label)label.textContent=label.textContent.includes('REFERENCE')?'POC DATASET':'VALIDATION OUTPUT';}
 const caseCount=get('BRD-JAPAN-VALIDATION').querySelector('.bc-case-count,.bc-uat-count,.bc-validation-count');if(caseCount){caseCount.innerHTML='<b>BRD</b><span>approved business cases<br>all accounted for</span>';}
 exact('original UAT cases','BRD-approved business cases');exact('58','BRD');
 // One source of business truth, including platform-support rule requirements.
 exact('Focus of this POC','POC construct');
 const replacements=[
 ['Validate AIAE by generating the agreed POC Dataset reference. The full lead-management journey is business context; capabilities beyond the agreed nurturing baseline require separate scope approval.','Validate the market-agnostic AIAE platform by generating simulated regional E2E Lead Management. The POC Dataset is the validation input; the approved BRD defines business functionality, journeys and acceptance.'],
 ['Business context: the full lead-management journey. This POC validates POC Dataset reference; other stages are included only where required by the agreed nurturing baseline.','The BRD defines the regional E2E Lead Management business capabilities used for simulated validation. Market-specific rules and journeys are supplied through context; the POC Dataset is reference input.'],
 ['Use reusable contracts for the agreed POC Dataset reference request. The eleven business stages provide context; design patterns below do not commit this POC to full lead-management delivery.','Use reusable platform contracts to generate the simulated regional E2E Lead Management Validation Output. Business requirements, workflows, rules and governance are configurable context from the approved BRD.'],
 ['Use the current PRD labels and exclusions. Design entries do not prove implementation. Japan is the sole POC market; further market validation and delivery require separate scope.','The BRD owns business requirements and acceptance; the PRD owns supporting platform capabilities and exclusions. The POC Dataset is the current validation input. Optional India validation data is subject to timely availability, agreement and no delivery impact; no market rollout is committed.'],
 ['The BRD provides full lead-management business context. This validation delivers the agreed POC Dataset reference baseline and supporting interfaces. Other lifecycle capabilities need separate scope approval.','The approved BRD defines simulated regional E2E Lead Management functionality and acceptance. AIAE core capabilities remain market agnostic; market-specific context configures the Validation Output.'],
 ['Validate the AIAE engineering platform by generating POC Dataset reference from agreed nurturing requirements. Keep platform services separate from the application runtime, data and credentials in the approved development environment.','Validate the market-agnostic AIAE platform by generating the Validation Output using the POC Dataset. Keep platform services separate from the simulated application runtime, data and credentials in the approved development environment.'],
 ['AIAE Delivery + MetLife business/product owners: review all four parts; confirm the POC Dataset reference validation scope, exclusions and review plan. Full lead management requires separate approval.','AIAE Delivery + MetLife business/product owners: review all four parts; confirm the market-agnostic platform, simulated regional E2E Validation Output, POC Dataset, BRD acceptance framework, exclusions and separate validation owners.'],
 ['Scope control. The BRD defines business needs; the PRD defines delivery scope and status. Technical Design implements that scope. Design proposals and unresolved inputs require confirmation before related work proceeds; planned checks are not evidence of completed delivery.',governance+' Architecture and Technical Design implement those contracts. Design proposals and planned checks do not prove completed delivery.'],
 ['A requirement already stated in the BRD or PRD. The BRD defines business needs; the PRD defines delivery scope and status. Technical designs implement that scope and cannot expand it. Record unresolved decisions explicitly.',governance+' Technical designs implement this scope; unresolved decisions remain explicit.'],
 ['Use the detailed Japan PRD requirements, capability matrix and inspected lead_nurturing source to define the validation baseline. Local code is a reference snapshot, not approved Japan policy or proof of successful execution.','Use the approved BRD functional acceptance framework and POC Dataset examples to define simulated business validation. Local reference code supplies provenance only; it does not define AIAE core logic or override the BRD.'],
 ['Use the cleaned business requirements in the BRD and agreed 58-case UAT pack. The PRD success criteria and time-to-build comparison decision must be agreed before MetLife UAT starts.','Use the approved BRD functional acceptance framework and versioned POC Dataset. Agree business and AIAE platform criteria separately, including usability, output, simulation and build time where agreed, before UAT.'],
 ['Use the agreed requirements, supplied scores and approved test data. Account for all 58 UAT cases as passed, failed or untested; agree the PRD success criteria before UAT. No platform self-improvement, model training, score updates or live business monitoring.','Use the agreed BRD framework, supplied scores and POC Dataset. Account for approved business cases and separate platform checks as passed, failed or untested. No platform self-improvement, model training, score updates or live business monitoring.'],
 ['These milestones cover the AIAE engineering platform and Validation Output, development checks, corrections and handover. Use the selected scenario’s workstream windows; retain the stated exit evidence.','These milestones cover the market-agnostic AIAE platform and simulated regional E2E Validation Output, development checks, corrections and handover. Use the selected scenario’s windows and retain the stated evidence.'],
 ];for(const [a,b]of replacements)replace(a,b);
 // Remaining test-pack references are governed by the BRD, not the historical pack size.
 replace(/all 58 original case dispositions/g,'all BRD-approved business case dispositions');
 replace(/all 58 original UAT cases/gi,'all BRD-approved business cases');
 replace(/the referenced 58-case pack/gi,'the BRD-approved case framework');
 replace(/the referenced 58-case UAT pack/gi,'the BRD functional acceptance framework');
 replace(/(?:the |an |all )?58-case UAT (?:pack|register|review)/gi,'the BRD functional acceptance framework');
 replace(/the original 58-case pack/gi,'the BRD-approved business case set');
 replace(/the 58-case (?:register|report)/gi,'the BRD business-case register');
 replace(/the 58-case pack/gi,'the BRD-approved business case set');
 replace(/Passed \+ failed \+ untested = 58/gi,'Passed + failed + untested = all BRD-approved cases');
 replace(/58-case UAT register/g,'BRD functional acceptance register');
 replace(/58 UAT cases/g,'BRD-approved business cases');
 replace(/58 original UAT cases/g,'BRD-approved business cases');
 replace(/58 UAT/g,'BRD business');
 replace(/qualified Japanese reviewer and deputy/gi,'BRD business acceptance owner');
 replace(/A qualified Japanese reviewer checks/gi,'Business UAT checks');
 replace(/Named Japanese reviewer\/deputy/gi,'Priscilla for usability/technical output and Business UAT for business functionality');
 replace(/Named native reviewer and deputy approve the set and rubric before comparison\./gi,'Business UAT approves applicable business cases; Priscilla reviews usability and technical output against agreed criteria. No dedicated Japan reviewer is assumed.');
 replace(/Japanese reviewer and consent\/score mapping/gi,'separate business/platform acceptance owners and consent/score mapping');
 replace(/PRD success criteria/gi,'agreed platform criteria and BRD business acceptance criteria');
 replace(/agreed Japan features and behaviour/gi,'BRD-approved business features and behaviour');
 replace(/agreed nurturing outcomes/gi,'BRD-approved business outcomes');
 replace(/agree(?:d)? nurturing requirements/gi,'approved BRD business requirements');
 replace(/Japan only\./gi,'Market-agnostic platform; simulated validation using the POC Dataset.');
 replace(/Japan is the sole POC market\./g,'The POC Dataset is the current validation input; AIAE core capabilities are market agnostic.');
 replace(/Japan POC scope stays unchanged/g,'Validation data and deployment scope');
 replace(/POC Dataset scope stays unchanged/g,'Validation data and deployment scope');
 replace(/Japan Business \+ QA/g,'Business + QA');
 replace(/Japan Business and QA/g,'Business and QA');
 replace(/Japan parity and UAT baseline/gi,'BRD acceptance and simulated validation');
 replace(/quality checks and Japan validation/gi,'quality checks and simulated validation');
 replace(/Business context and nurturing scope/g,'Business context and platform scope');
 replace(/JP IDs are product requirements/g,'JP IDs are BRD reference identifiers');
 // Refresh glossaries, preserving existing terms where they remain useful examples.
 for(const id of ['BRD-glossary','PRD-glossary']){
  const p=get(id);if(!p)continue;
  for(const tr of p.querySelectorAll('tbody tr')){
   const term=tr.firstElementChild.textContent.trim();
   if(/POC Dataset.*Validation Output|Japan baseline|POC Dataset baseline/.test(term)){tr.firstElementChild.textContent='POC Dataset / Validation Output';tr.lastElementChild.textContent='POC Dataset: existing Japan POC dataset used solely as validation input. Validation Output: AIAE-generated simulated regional E2E Lead Management solution.';}
   if(term.startsWith('UAT '))tr.lastElementChild.textContent='Business acceptance of test cases and functionality against the approved BRD framework. AIAE platform validation and Priscilla’s usability/technical-output review are recorded separately.';
   if(term==='Lead nurturing')tr.lastElementChild.textContent='Permitted follow-up, engagement and revival within the broader E2E Lead Management journey. Dataset examples are configurable business context, not the platform’s market or scope definition.';
  }
 }
 // Confirmed platform exclusions belong in Section 03; no invented business acceptance date.
 set('OOS-PRD-removals','h1','Platform exclusions · recorded decisions');
 const removalNote=[...get('OOS-PRD-removals').querySelectorAll('aside')].at(-1);if(removalNote){removalNote.querySelector('b').textContent='Governance split';removalNote.querySelector('p').textContent='These are platform exclusions under PRD Section 03. Business-feature exclusions remain in the BRD. Required POC human gates, audit history and evidence remain included. Development may proceed; revised-document final sign-off is pending.';}
 // Traceable amendment notice on the existing sign-off page (no inserted front-matter pages).
 const signoff=get('MASTER-signoff');
 const notice=document.createElement('aside');notice.id='pris-review-amendments';notice.className='pris-note';notice.innerHTML='<b>PRD review disposition · amendments incorporated 17 November 2026</b><p>Pris’s supplied email refers to the 13 November master: development may proceed in parallel with these amendments. Final sign-off on this revised version remains pending; no email approval date is inferred.</p><p>Changes: AI-First Agent Engineering naming; market-agnostic POC Dataset → Validation Output construct; business content moved to BRD; separate platform/business acceptance; conditional India validation input.</p><p class="pris-review-links">Review <a href="#MASTER-executive-overview">summary pp. <span class="ref-page" data-target="MASTER-executive-overview"></span>–<span class="ref-page" data-target="MASTER-responsibility-overview"></span></a>, <a href="#BRD-REGIONAL">BRD framework p. <span class="ref-page" data-target="BRD-REGIONAL"></span></a>, <a href="#PRD-JP-OVERVIEW">moved business content pp. <span class="ref-page" data-target="PRD-JP-OVERVIEW"></span>–<span class="ref-page" data-target="PRD-business-scope"></span></a>, and <a href="#PRD-summary">revised PRD pp. <span class="ref-page" data-target="PRD-summary"></span>–<span class="ref-page" data-target="PRD-glossary"></span></a>.</p>';
 signoff.querySelector('.content').append(notice);
 signoff.querySelector('#PRD-signoff [data-label="Decision"]').textContent='Final sign-off pending';
 signoff.querySelector('.master-lead').textContent='Record final sign-off for this revised version. Development may proceed under Pris’s PRD review disposition below.';
 // Preserve version 0.2, identifying the date as a revision rather than inventing approval.
 for(const p of $$('.cover,.publication-cover,#MASTER-cover')){const bs=[...p.querySelectorAll('.publication-meta b')];for(const b of bs)if(/November 2026/.test(b.textContent))b.textContent='17 November 2026';}
 // Final wording pass also handles sentences split by editorial inline spans.
 const block=(id,starts,text)=>{const p=get(id);if(!p)return;const el=[...p.querySelectorAll('.content p,.content td,.content h2,.content h3,.content span,.content b,.content dd')].find(n=>n.textContent.trim().startsWith(starts)&&!n.querySelector('p,td'));if(!el)throw Error('Missing block '+id+' '+starts);el.textContent=text;};
 block('TDD-SUMMARY','Build the AIAE engineering platform','Build the market-agnostic AI-First Agent Engineering platform and use the POC Dataset solely as input to generate the simulated regional E2E Lead Management Validation Output. Validate business functionality against the approved BRD and platform capability against separate agreed criteria.');
 block('TDD-SUMMARY','Scope control.',governance+' Architecture and Technical Design implement those contracts. Planned checks do not prove completed delivery.');
 block('ED-37','Use the detailed','Use the approved BRD functional acceptance framework and POC Dataset examples for simulated business validation. The examples below are configurable business context, not hard-coded AIAE core logic. Local reference code records provenance only and cannot override the BRD.');
 block('ED-38','Proposed 30 Japanese','Language-specific draft/brief examples, sample size and rubric are agreed through the BRD business acceptance framework where applicable. Business UAT accepts business functionality and test cases; Priscilla reviews usability and technical output. A dedicated Japan reviewer is not a dependency.');
 block('ED-38','Import the original case IDs','Import BRD-approved business case IDs and preserve source IDs where applicable. Map each to the requirement, fixture, candidate, expected/actual result, reviewer, defect and evidence. Initialise unexecuted cases as untested; account for every approved case with reasons.');
 block('ED-38','Agnisha and MetLife QA','Business/QA approve the BRD functional acceptance framework, POC Dataset applicability, expected results and thresholds before business UAT. Priscilla separately reviews usability and technical output. Record actual evidence and decision dates; no acceptance result is asserted.');
 block('ED-38','All mandatory cases pass','Apply BRD-agreed mandatory cases and thresholds; safety/critical failures block readiness. Preserve permitted differences and unresolved outcomes with an owner and rationale. Source-pack size and parity with the existing Japan application do not define acceptance.');
 block('RES-ALTERNATIVES','Use approved business requirements','Use only approved POC Dataset examples as validation input. Keep market-specific rules, workflows and governance in BRD-owned configurable context. Do not import the existing Japan application for recreation or maintenance; approved legacy services connect through authorised APIs.');
 block('PRD-QUALITY','Agree any recovery-time','Agree recovery-time/data-loss targets and whether build time will be measured against an agreed comparable engineering baseline. If measured, record matching scope, start/stop points, human effort and excluded waiting time. The POC Dataset is an input, not a build-time benchmark.');
 block('BRD-MEASUREMENT','Time:','Time: Accepted requirements to development-ready Validation Output. Separate active work, queues, reviews and service waits. Agree whether build time is measured, the comparable engineering baseline, start/stop rules and exclusions before UAT.');
 set('PRD-JP-OVERVIEW','.jp-status','BRD reference inventory · Applicability and business acceptance must be agreed');
 block('PRD-RULES','Agnisha coordinates','Agnisha coordinates confirmation with the designated business owners. Store agreed rule values, examples, owner and version in the BRD and configurable context. Japan-origin dataset examples do not determine platform defaults.');
 const bp=get('BRD-JAPAN-VALIDATION');
 for(const el of [...bp.querySelectorAll('small,b,strong,p')]){if(el.textContent.trim()==='REFERENCE')el.textContent='POC DATASET';if(el.textContent.trim()==='CANDIDATE')el.textContent='VALIDATION OUTPUT';if(el.textContent.trim()==='Existing POC Dataset reference')el.textContent='POC Dataset';if(el.textContent.trim()==='AIAE-generated application')el.textContent='Validation Output';if(el.textContent.trim()==='original UAT cases')el.textContent='approved business cases';}
 const quoteRow=summary.querySelector('tbody tr');quoteRow.lastElementChild.textContent='Discovery, context, projects/versions, generation, review and controlled change capabilities; market-specific behaviour is supplied through configurable context.';
 const marketParagraph=document.createElement('p');marketParagraph.className='pris-market-principle';marketParagraph.textContent=purpose;summary.querySelector('.prd-purpose').after(marketParagraph);
 note('PRD-06','Platform support for BRD-owned rules','Accept versioned rules, workflows, integrations, expected cases and governance through validated context. Flag missing/conflicting inputs; enforce named human gates and trace outcomes. Business rule values and functional acceptance remain in the approved BRD.');
 // Retain early sections' approved scope while making all platform requirements subordinate to BRD business decisions.
 for(const id of ['PRD-03','PRD-QUALIFICATION','PRD-04','PRD-06']){const p=get(id),intro=p.querySelector('.prd-stage-intro,.prd-intro,p.prd-catalogue-note');if(intro&&!intro.textContent.includes('approved BRD'))intro.textContent+=' Configure the business behaviour from the approved BRD; these are platform support capabilities.';}
 replace(/detailed Japan BRD reference IDs/g,'BRD business reference IDs');
 replace(/simulated simulated validation/gi,'simulated validation');
 replace(/Japan nurturing/gi,'POC Dataset');
 replace(/the BRD functional acceptance framework(?=\s*$)/g,'BRD functional acceptance framework');
 // Compact the amended purpose pages through shorter repeated copy and normal table spacing.
 row('PRD-summary','AIAE platform','AIAE platform','Discovery, saved context/versions, generation, review and controlled changes.');
 row('PRD-summary','Validation Output','Validation Output','Simulated regional E2E Lead Management solution, with BRD-defined behaviour.');
 row('PRD-summary','Validation evidence','Validation evidence','Separate business/platform checks, exact versions, differences and decisions.');
 row('PRD-summary','Independent operation','Independent operation','Versioned code, setup, operating guidance and handover; later simulated improvement.');
 summary.querySelector('.prd-scope-note p').textContent='Simulated validation in development with approved non-production inputs and APIs or mocks. The BRD governs business scope.';
 summary.querySelectorAll('.prd-scope-note p')[1].textContent='Record missing inputs/tools, the owner and next action. Keep blocked checks untested; preserve the prior saved version.';
 for(const cell of summary.querySelectorAll('table th,table td')){cell.style.setProperty('padding','2mm','important');cell.style.setProperty('font-size','10pt','important');cell.style.setProperty('line-height','1.4','important');}
 block('TDD-SUMMARY','Build the market-agnostic','Build the market-agnostic AIAE platform. Use the POC Dataset solely as input to generate a simulated regional E2E Lead Management Validation Output; check business and platform criteria separately.');
 block('TDD-SUMMARY','The approved BRD is the single','The BRD owns business requirements, rules, journeys, exclusions and functional acceptance. The PRD owns supporting platform capabilities. Architecture and Technical Design implement these contracts; planned checks do not prove delivery.');
 block('SAD-SCOPE','The BRD owns business requirements','BRD: business requirements and acceptance. PRD: supporting platform scope. POC Dataset: current validation input. Optional India data requires agreement and no delivery impact; no market rollout is committed.');
 row('TDD-SUMMARY','AIAE','AIAE','Clarify the approved request, generate the Validation Output, preserve versions and run development checks.');
 row('TDD-SUMMARY','MetLife','MetLife','Supply business inputs, approved services and reviewers. Own business UAT and formal acceptance; Priscilla reviews usability and technical output.');
 get('TDD-SUMMARY').querySelector('.te-outcomes').style.setProperty('margin','2mm 0','important');
 get('TDD-SUMMARY').querySelector('.te-path').style.setProperty('margin','2mm 0','important');
 get('TDD-SUMMARY').querySelector('.te-lead').style.setProperty('margin-bottom','2mm','important');
 get('TDD-SUMMARY').querySelector('.te-boundary').textContent='The BRD owns business requirements, rules, journeys, exclusions and functional acceptance. The PRD owns supporting platform capabilities. Architecture and Technical Design implement these contracts; planned checks do not prove delivery.';
 document.title='AIAE · Master Sign-Off Document · V0.2 · PRD review amendments 17 November 2026';
 const valCards=[...get('BRD-JAPAN-VALIDATION').querySelectorAll('.bc-validation-pair article')];
 valCards[0].querySelector('span').textContent='POC Dataset';valCards[0].querySelector('h2').textContent='POC Dataset';valCards[0].querySelector('p').textContent='Japan-origin input for simulated validation';
 valCards[1].querySelector('span').textContent='Validation Output';valCards[1].querySelector('h2').textContent='Validation Output';valCards[1].querySelector('p').textContent='Simulated regional E2E Lead Management generated by AIAE';
 get('BRD-JAPAN-VALIDATION').querySelector('.bc-validation-evidence > div > span').innerHTML='approved business cases<br>all accounted for';
 set('BRD-ASSESSMENT','h1','POC Dataset · source business process');
 for(const tr of get('PRD-glossary').querySelectorAll('tbody tr')){if(tr.firstElementChild.textContent==='UAT')tr.lastElementChild.textContent='Business acceptance of test cases and functionality under the approved BRD framework. Platform validation is recorded separately.';if(tr.firstElementChild.textContent==='Improvement simulation')tr.lastElementChild.textContent='Post-handover upload of versioned simulated results, recommendations, human decision and approved Validation Output replay; no AIAE platform modification.';}
 get('MASTER-executive-overview').querySelector('.executive-subhead:last-of-type').innerHTML='<span>02</span> Simulated validation sequence';
 const style=document.createElement('style');style.id='pris-amendment-layout';style.textContent=`
 html body #document #MASTER-signoff .pris-note{padding:3mm 4mm;margin:4mm 0;font:9.5pt/1.45 Arial,sans-serif;background:#edf6fa;border-left:1mm solid #168a87}
 html body #document #MASTER-signoff .pris-note p{margin:1.5mm 0 0!important;font-size:9.5pt!important;line-height:1.45!important}
 html body #document .pris-note{padding:3mm 4mm;border-left:1mm solid #168a87;background:#edf6fa;margin:3mm 0;font-size:9.5pt}
 html body #document .pris-note p{margin:1mm 0 0}
 html body #document #PRD-summary .reference-scope-table :is(th,td){font-size:10pt!important;line-height:1.35!important;padding:1.8mm!important}
 html body #document #PRD-summary .prd-flow{margin:2mm 0!important} html body #document #PRD-summary .pris-market-principle{font-size:10pt!important;line-height:1.4!important;margin:2mm 0 3mm!important}
 html body #document #PRD-summary .prd-scope-note{margin:3mm 0!important;padding:3mm!important}
 html body #document #SAD-SCOPE .sad-cards p{font-size:9.5pt!important;line-height:1.4!important} html body #document [data-moved-from="PRD"] .jp-kicker{color:#087abd}
 `;document.head.append(style);
 // Rebuild BRD navigation so the transferred content has an authoritative home.
 const brdContents=get('BRD-contents'),col=brdContents.querySelector('.v24-toc-grid');
 const entries=$$('main>section.page').filter(p=>p.dataset.partCode==='1'&&!p.id.endsWith('cover')&&!p.dataset.partContents&&!p.dataset.continuationOf);
 col.innerHTML='';col.classList.remove('toc-single-column');
 for(const batch of [entries.slice(0,Math.ceil(entries.length/2)),entries.slice(Math.ceil(entries.length/2))]){const c=document.createElement('div');c.className='v24-toc-column';c.innerHTML='<div class="toc-column-label"><span>Section</span><span>Page</span></div>';for(const p of batch){const a=document.createElement('a');a.className='v24-toc-row';a.href='#'+p.id;const label=document.createElement('span');label.className='v24-toc-label';label.textContent=p.querySelector('h1').textContent;a.append(label);a.insertAdjacentHTML('beforeend',`<span class="v24-toc-dots" aria-hidden="true"></span><b class="ref-page" data-target="${p.id}"></b>`);c.append(a)}col.append(c)}
 const prdSections=[['01','Purpose and scope','PRD-summary','PRD-summary'],['02','AIAE features','PRD-01','PRD-DELIVERY-FEATURES'],['03','Platform support for BRD stages and exclusions','PRD-02','OOS-PRD-removals'],['04','External integrations and dependencies','PRD-INTEGRATION','PRD-INTEGRATION'],['05','Acceptance, quality and handover','PRD-ACCEPTANCE','PRD-QUALITY'],['06','Exclusions, product decisions and future scope','PRD-scope','PRD-scope'],['07','Glossary and definitions','PRD-glossary','PRD-glossary']];
 const toc=get('PRD-contents').querySelector('.v24-toc-column');toc.innerHTML='<div class="toc-column-label"><span>Section</span><span>Page</span></div>';
 for(const [num,label,start,end]of prdSections){const a=document.createElement('a');a.className='v24-toc-row';a.href='#'+start;a.innerHTML=`<span class="v24-toc-label"><span aria-hidden="true" class="prd-toc-index">${num}</span>${label}</span><span aria-hidden="true" class="v24-toc-dots"></span><b class="prd-toc-range"><span class="ref-page" data-target="${start}"></span>${start===end?'':`<span aria-hidden="true">–</span><span class="ref-page" data-target="${end}"></span>`}</b>`;toc.append(a)}
 const prdNote=get('PRD-contents').querySelector('.v24-full-contents');prdNote.innerHTML='<a href="#PRD-JP-OVERVIEW">Business reference, journeys and cases → BRD</a> · <a href="#MASTER-contents">Blueprint contents</a>';
 // Appendix points at current authority using live page references rather than stale literals.
 const oos=get('OOS-appendix');oos.querySelector('.content p:not([class*="kicker"])').textContent='Use BRD records for business scope and functional acceptance; use PRD Section 03 for platform exclusions. Links below identify the authoritative records.';
 const links=[['Platform exclusions','PRD-platform-scope'],['Recorded product removals','OOS-PRD-removals'],['Delivery exclusions','PRD-scope'],['Integration boundaries','PRD-INTEGRATION'],['Business-feature exclusions','PRD-business-scope']];
 for(const [label,id]of links){const tr=[...oos.querySelectorAll('tbody tr')].find(r=>r.firstElementChild.textContent.startsWith(label));if(tr){tr.firstElementChild.innerHTML=`<a href="#${id}">${label} p. <span class="ref-page" data-target="${id}"></span></a>`;if(label==='Business-feature exclusions')tr.lastElementChild.textContent='BRD-owned campaign operation, chatbots, D2C, coaching/role-play and win/loss boundaries.';if(label==='Delivery exclusions')tr.lastElementChild.textContent='Supplied POC Dataset, conditional India validation data, production boundaries, regional sharing and platform self-improvement.';if(label==='Recorded product removals')tr.lastElementChild.textContent='PRD Section 03: ARB workflow, enterprise approval/evidence administration and budget/time management; required POC gates remain included.';}}
 // Synchronise chapter contents labels after heading changes.
 for(const a of $$('.v24-toc-row[href^="#"]')){const target=get(a.hash.slice(1)),label=a.querySelector('.v24-toc-label');if(!target||!label||a.closest('#PRD-contents,#MASTER-contents'))continue;if(a.closest('#SAD-contents,#TDD-contents'))continue;if(target.querySelector('h1'))label.textContent=target.querySelector('h1').textContent;}
 for(const a of $$('#SAD-contents .v24-toc-row,#TDD-contents .v24-toc-row')){const target=get(a.hash.slice(1));const label=a.querySelector('.v24-toc-label');if(target&&label&&target.querySelector('h1')){const heading=target.querySelector('h1').textContent;const number=label.querySelector('.prd-toc-index');if(!number&& !a.querySelector('.ref-page[data-range-reference]'))label.textContent=heading;}}
 const pages=$$('main>section.page'),numbers=new Map();pages.forEach((p,i)=>{p.dataset.page=i+1;for(const el of [p,...p.querySelectorAll('[id]')])numbers.set(el.id,i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${pages.length}</span>`;});
 for(const ref of $$('.ref-page')){if(!numbers.has(ref.dataset.target))throw Error('Unresolved ref '+ref.dataset.target);ref.textContent=numbers.get(ref.dataset.target);}
 const changes=pages.filter(p=>before.find(b=>b.id===p.id)?.html!==p.querySelector('.content')?.innerHTML).map(p=>({id:p.id,oldPage:before.find(b=>b.id===p.id)?.page,page:Number(p.dataset.page),title:p.querySelector('h1')?.textContent,movedFrom:p.dataset.movedFrom||null}));
 return {pages:pages.length,moved:moved.map(p=>p.id),changes,governance,purpose,india};
}
async function publish(browser,result){
 const stage=path.join(work,'staged');fs.mkdirSync(stage,{recursive:true});
 const page=await browser.newPage({viewport:{width:1280,height:1300},deviceScaleFactor:1});
 const report={revisionDate:'2026-11-17',reviewBaseline:'13 November master, as referenced in the supplied email; email date not asserted',version:'0.2',approval:'Development may proceed; revised-document final sign-off pending',movedBusinessPages:result.moved,changedMasterPages:result.changes,documents:{}};
 await page.goto('file://'+path.join(work,'master-stage.html'));await page.evaluate(()=>document.fonts.ready);
 const masterHTML=await page.content();
 // Standalone documents use the authoritative current master content and styling.
 const parts=[['02_AIAE_Business_Requirements','1','Business Requirements'],['01_AIAE_Product_Requirements','2','Product Requirements'],['03_AIAE_Solution_Architecture','3','Solution Architecture and Infrastructure'],['04_AIAE_Technical_Details','4','Technical Design'],['AIAE_Infrastructure_Requirements','A','Infrastructure Requirements']];
 fs.writeFileSync(path.join(stage,files[0]+'.html'),masterHTML);
 for(const [name,code,label]of parts){
  await page.setContent(masterHTML);const html=await page.evaluate(({code,label})=>{
   const all=[...document.querySelectorAll('main>section.page')];const masterNumbers=new Map();for(const p of all)for(const e of [p,...p.querySelectorAll('[id]')])masterNumbers.set(e.id,+p.dataset.page);
   for(const p of all)if(p.dataset.partCode!==code)p.remove();
   const own=[...document.querySelectorAll('main>section.page')],localNumbers=new Map();own.forEach((p,i)=>{p.dataset.masterPage=p.dataset.page;p.dataset.page=i+1;for(const e of [p,...p.querySelectorAll('[id]')])localNumbers.set(e.id,i+1);p.querySelector('.pf').innerHTML=`<span class="page-number">Page ${i+1} of ${own.length}</span>`;});
   for(const a of document.querySelectorAll('a[href^="#"]')){const target=a.getAttribute('href').slice(1);if(!document.getElementById(target)){a.setAttribute('href','AIAE_Master_Sign_Off.html#'+target);a.title='Cross-part reference in the master sign-off';}}
   for(const e of document.querySelectorAll('.ref-page')){const id=e.dataset.target;if(localNumbers.has(id))e.textContent=localNumbers.get(id);else{e.textContent=masterNumbers.get(id);e.title='Page '+masterNumbers.get(id)+' in the master sign-off';e.dataset.referenceDocument='AIAE_Master_Sign_Off.html';}}
   document.title=`AIAE · ${label} · V0.2 · Revised 17 November 2026`;
   const c=document.querySelector('[data-part-contents] .v24-full-contents');if(c)c.insertAdjacentHTML('beforeend','<br><small>Cross-part page references refer to the master sign-off. Revised 17 November 2026.</small>');
   return '<!DOCTYPE html>\n'+document.documentElement.outerHTML;
  },{code,label});fs.writeFileSync(path.join(stage,name+'.html'),html);
 }
 // The detailed exclusion register is retained as an index, with BRD/PRD authority explicit.
 await page.goto('file://'+path.join(suite,'AIAE_Out_of_Scope.html'));
 await page.evaluate(india=>{
  const get=id=>document.getElementById(id);
  const scope=get('OOS-PRD-scope');scope.querySelector('.content > p:not([class*="kicker"])').textContent='These boundaries apply to simulated validation using the POC Dataset in development. AIAE core platform capabilities are market agnostic.';
  const tr=[...scope.querySelectorAll('tbody tr')].find(r=>r.firstElementChild.textContent==='Additional market requirements');tr.firstElementChild.textContent='Validation datasets and delivery scope';tr.lastElementChild.innerHTML='<p></p><p class="oos-permitted"><b>Deployment boundary:</b> Market rollout and new regional installations require separate approval; optional validation data does not authorise cross-region sharing.</p>';tr.lastElementChild.firstElementChild.textContent=india;
  const p=get('OOS-PLATFORM-BOUNDARIES');p.querySelector('.content > p:not([class*="kicker"])').innerHTML='Platform exclusions are owned by <a href="AIAE_Master_Sign_Off.html#PRD-platform-scope">PRD Section 03</a>, including ARB workflow, enterprise evidence administration and budget/time management. Required POC gates and traceability remain included.';
  const b=get('OOS-PRD-business-scope');b.querySelector('.content > p:not([class*="kicker"])').innerHTML='The <a href="AIAE_Master_Sign_Off.html#PRD-business-scope">approved BRD business-feature exclusions</a> are the sole authority. This page is an index, not a separate requirement set.';
  const body=b.querySelector('tbody');body.innerHTML='';for(const label of ['Campaign operation and optimisation','Chatbots and conversational AI','D2C intake and routing','Advisor coaching and role-play','Sales win/loss analysis']){const r=document.createElement('tr');const h=document.createElement('th');h.scope='row';h.textContent=label;const d=document.createElement('td');d.innerHTML='<a href="AIAE_Master_Sign_Off.html#PRD-business-scope">See BRD business-feature exclusions and included alternatives.</a>';r.append(h,d);body.append(r)}
  const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=walker.nextNode()){if(n.parentElement.closest('script,style'))continue;n.textContent=n.textContent.replace(/AI[- ]First Adaptive Engineering/gi,'AI-First Agent Engineering').replace(/approved Japan business and technical results/gi,'approved simulated business and technical results linked to the POC Dataset and Validation Output').replace(/approved Japan fixtures/gi,'approved POC Dataset fixtures').replace(/Additional-market validation and new regional installations require separate scope and activation approval\./g,'Optional India validation data follows the agreed timing/no-delivery-impact condition. Market rollout and new regional installations require separate scope and activation approval.');}
  get('OOS-appendix').querySelector('.content > p:not([class*="kicker"])').textContent='Index of POC exclusions and responsibility boundaries. Business authority: approved BRD. Platform authority: PRD Section 03. Revised 17 November 2026.';
  document.title='AIAE · Out-of-Scope Register · V0.2 · Revised 17 November 2026';
 },result.india);
 fs.writeFileSync(path.join(stage,'AIAE_Out_of_Scope.html'),await page.content());
 // Validate all staged artifacts before replacing any published document.
 for(const name of files){
  await page.goto('file://'+path.join(stage,name+'.html'));await page.evaluate(()=>document.fonts.ready);
  const checks=await page.evaluate(()=>{
   const ids=[...document.querySelectorAll('[id]')].map(e=>e.id),pages=[...document.querySelectorAll('main>section.page')],map=new Map();pages.forEach((p,i)=>{for(const e of [p,...p.querySelectorAll('[id]')])map.set(e.id,i+1);});
   return{pages:pages.length,brokenAnchors:[...document.querySelectorAll('a[href^="#"]')].map(a=>a.getAttribute('href')).filter(h=>!document.getElementById(decodeURIComponent(h.slice(1)))),duplicateIDs:ids.filter((id,i)=>ids.indexOf(id)!==i),missingImages:[...document.images].filter(i=>!i.complete||!i.naturalWidth).map(i=>i.alt),badFooters:pages.filter((p,i)=>p.querySelector('.pf').textContent!==`Page ${i+1} of ${pages.length}`).map(p=>p.id),incorrectReferences:[...document.querySelectorAll('.ref-page')].filter(e=>!e.dataset.referenceDocument&&Number(e.textContent)!==map.get(e.dataset.target)).map(e=>e.dataset.target),obsoleteTerms:/AI[- ]First Adaptive Engineering|Japan is the sole POC market|Japan only\.|58.case UAT|58 original UAT|original 58 case|qualified Japanese reviewer|Named native reviewer/i.test(document.body.innerText)};
  });
  const media={};for(const mode of ['screen','print']){await page.emulateMedia({media:mode});media[mode]=await page.evaluate(()=>[...document.querySelectorAll('main>section.page')].flatMap(p=>{const r=p.getBoundingClientRect(),f=p.querySelector('.pf').getBoundingClientRect();const elements=[...p.querySelectorAll('.content,.content *')].filter(e=>!e.closest('svg')&&getComputedStyle(e).position!=='absolute'&&getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().height);const bottom=Math.max(...elements.map(e=>e.getBoundingClientRect().bottom)),right=Math.max(...elements.map(e=>e.getBoundingClientRect().right));return bottom>f.top-3||right>r.right+2?[{id:p.id,page:+p.dataset.page,clearance:f.top-bottom,right:right-r.right}]:[]}));}
  report.documents[name]={...checks,layout:media};
  fs.writeFileSync(path.join(work,'publish-validation.json'),JSON.stringify(report,null,2));
  if(checks.brokenAnchors.length||checks.duplicateIDs.length||checks.missingImages.length||checks.badFooters.length||checks.incorrectReferences.length||checks.obsoleteTerms||media.screen.length||media.print.length)throw Error(name+' failed validation: '+JSON.stringify(report.documents[name]));
  await page.pdf({path:path.join(stage,name+'.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false,tagged:true,outline:true,timeout:120000});
  console.log('Validated and rendered',name,checks.pages,'pages');
 }
 // Check requested governance/content and preserve all stable master IDs and feature records.
 await page.goto('file://'+path.join(stage,files[0]+'.html'));
 const content=await page.evaluate(()=>{
  const p=id=>document.getElementById(id),t=id=>p(id).textContent;
  const moved=[...document.querySelectorAll('[data-moved-from="PRD"]')];
  return{masterPages:document.querySelectorAll('main>section.page').length,movedBusinessPages:moved.length,movedIntoBRD:moved.every(p=>p.dataset.partCode==='1'&&p.dataset.businessAuthority==='BRD'),noBusinessSectionsInPRD:![...document.querySelectorAll('main>section.page[data-part-code="2"]')].some(p=>p.dataset.prdSection==='07'&&p.id!=='PRD-glossary'||p.id.startsWith('PRD-JP-')||['PRD-RULES','PRD-business-scope'].includes(p.id)),platformExclusionsIn03:['PRD-platform-scope','OOS-PRD-removals'].every(id=>p(id).dataset.prdSection==='03'),exactMarketAgnosticParagraph:t('PRD-summary').includes('AIAE core platform capabilities are market agnostic. Market-specific business requirements, workflows, rules, integrations and governance controls are supplied through configurable context rather than hard-coded into the AIAE core. The POC Dataset is used as the reference dataset to generate the Validation Output for simulated validation.'),businessFramework:t('PRD-ACCEPTANCE').includes('functional acceptance framework defined in the approved BRD'),priscillaReview:t('PRD-QUALITY').includes('Priscilla reviews/approves usability and technical output'),indiaCondition:t('PRD-scope').includes('India data may be included')&&t('PRD-scope').includes('without impacting delivery'),signoffPending:t('MASTER-signoff').includes('Final sign-off on this revised version remains pending'),emailApprovalDateNotInvented:t('MASTER-signoff').includes('no email approval date is inferred'),pageMap:[...document.querySelectorAll('main>section.page')].map(p=>({id:p.id,page:+p.dataset.page,title:p.querySelector('h1')?.textContent}))};
 });
 for(const [key,value]of Object.entries(content))if(typeof value==='boolean'&&!value)throw Error('Content check failed: '+key);
 report.content=content;
 const baseline=await browser.newPage();await baseline.goto('file://'+path.join(work,'before',files[0]+'.html'));
 const before=await baseline.evaluate(()=>({ids:[...document.querySelectorAll('[id]')].map(e=>e.id),approved02:['PRD-01','PRD-BUILD-FEATURES','PRD-DELIVERY-FEATURES'].map(id=>document.getElementById(id).querySelector('.content').textContent),featureIDs:[...document.querySelectorAll('[data-feature]')].map(e=>e.dataset.feature),gantt:[...document.querySelectorAll('.aiae-gantt,.td-gantt,.tech-gantt')].map(e=>e.outerHTML)}));
 const preservation=await page.evaluate(before=>({missingStableIDs:before.ids.filter(id=>!document.getElementById(id)),approvedSection02FunctionalityPreserved:JSON.stringify(before.approved02.map(t=>t.replace(/Japan reference/g,'POC Dataset reference')))===JSON.stringify(['PRD-01','PRD-BUILD-FEATURES','PRD-DELIVERY-FEATURES'].map(id=>document.getElementById(id).querySelector('.content').textContent)),featureRecordsPreserved:JSON.stringify(before.featureIDs)===JSON.stringify([...document.querySelectorAll('[data-feature]')].map(e=>e.dataset.feature)),ganttPreserved:JSON.stringify(before.gantt)===JSON.stringify([...document.querySelectorAll('.aiae-gantt,.td-gantt,.tech-gantt')].map(e=>e.outerHTML))}),before);
 if(preservation.missingStableIDs.length||!preservation.approvedSection02FunctionalityPreserved||!preservation.featureRecordsPreserved||!preservation.ganttPreserved)throw Error('Preservation failed '+JSON.stringify(preservation));report.preservation=preservation;
 await baseline.close();
 // Review screenshots stay outside the workspace deliverables.
 await page.emulateMedia({media:'print'});for(const id of ['MASTER-signoff','MASTER-executive-overview','MASTER-responsibility-overview','BRD-contents','BRD-REGIONAL','BRD-JAPAN-VALIDATION','PRD-JP-OVERVIEW','PRD-RULES','PRD-contents','PRD-summary','PRD-platform-scope','PRD-ACCEPTANCE','PRD-scope','TDD-SUMMARY','ED-38'])await page.locator('#'+id).screenshot({path:path.join(work,id+'-final.png')});
 await page.close();
 for(const name of files)for(const ext of ['html','pdf']){const src=path.join(stage,name+'.'+ext);fs.copyFileSync(src,path.join(suite,name+'.'+ext));}
 report.sha256=Object.fromEntries(files.map(name=>[name,crypto.createHash('sha256').update(fs.readFileSync(path.join(suite,name+'.html'))).digest('hex')]));
 fs.writeFileSync(path.join(suite,'AIAE_Pris_Review_Amendments_Validation.json'),JSON.stringify(report,null,2)+'\n');
 console.log('Published all seven HTML/PDF pairs and amendment validation report.');
}

async function main(){
 fs.mkdirSync(path.join(work,'before'),{recursive:true});
 for(const name of files)for(const ext of ['html','pdf']){const p=path.join(suite,name+'.'+ext),backup=path.join(work,'before',name+'.'+ext);if(fs.existsSync(p)&&!fs.existsSync(backup))fs.copyFileSync(p,backup);}
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{const p=await browser.newPage({viewport:{width:1280,height:1300}});await p.goto('file://'+path.join(suite,files[0]+'.html'));await p.evaluate(()=>document.fonts.ready);const result=await p.evaluate(amend);fs.writeFileSync(path.join(work,'master-stage.html'),await p.content());fs.writeFileSync(path.join(work,'amendment-result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({pages:result.pages,moved:result.moved.length,changed:result.changes.length}));await p.close();await publish(browser,result);}finally{await browser.close();}
}
module.exports={amend,files,suite,work};if(require.main===module)main().catch(e=>{console.error(e);process.exit(1)});
