const confirmedClarifications = require('./confirmed-clarifications');
const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
const pages=['context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0','requirements.html?sys=jp-newsletter&view=review&speed=instant&coach=0','data.html?sys=jp-newsletter&view=sources&speed=instant&coach=0','design.html?sys=jp-newsletter&view=architecture&speed=fast&coach=0','data.html?sys=jp-newsletter&view=flow&speed=instant&coach=0','cases.html?sys=jp-newsletter&view=cases&speed=instant&coach=0','synthetic-data.html?sys=jp-newsletter&view=data&speed=instant&coach=0','interactive-prototype.html?sys=jp-newsletter&view=prototype&speed=instant&coach=0','plan.html?sys=jp-newsletter&view=plan&speed=instant&coach=0'];
for(const width of [1440,390])test(`selected sources and the mapping views can be approved with unknown metadata (${width}px)`,()=>{
 const expression=`(async()=>{
  for(let i=0;i<150&&(!window.AIAE?.booted||!AIAE.ctx().sys);i++)await new Promise(r=>setTimeout(r,40));
  const A=AIAE;A.preview=false;const s=A.ctx().sys;A.nav.go=()=>{};
  const savedProject=()=>JSON.parse(A.store._backends[A.store.backend].read()).systems[s.id];
  const waitForApproval=async ready=>{
    for(let i=0;i<100&&(!ready()||document.querySelector('.c-stage-loading--overlay'));i++)
      await new Promise(resolve=>setTimeout(resolve,40));
  };
  if(A.ctx().pageKey==='synthetic-data'){
   const S=A.syntheticData;
   for(let i=0;i<150&&!document.querySelector('.sd-preview');i++)await new Promise(r=>setTimeout(r,30));
   const generated=S.current(s)?.origin==='generated'&&s.syntheticData.validation.ok;
   const previewStillLocked=!A.workflow.prototypeReady(s)&&s.gates.preview.status!=='approved';
   let approvedBeforePreview=false;
   A.nav.go=(page,params)=>{approvedBeforePreview=page==='interactive-prototype'&&params.sys===s.id&&params.view==='prototype'&&savedProject().gates.synthetic.status==='approved';};
   document.querySelector('[data-action=sd-approve]').click();await waitForApproval(()=>approvedBeforePreview);
   A.jobs.stopTimers();return {generated,previewStillLocked,approvedBeforePreview,currentDataset:S.currentApproval(s)};
  }
  if(A.ctx().pageKey==='plan'){
   for(let i=0;i<150&&!document.querySelector('.p-plan-table');i++)await new Promise(r=>setTimeout(r,30));
   const planned=A.planModel.current(s)?.tasks.length>0,tableVisible=!!document.querySelector('.p-plan-table');
   if(!planned||!tableVisible)throw Error('Build Plan did not render: '+document.querySelector('main')?.textContent.trim().slice(0,350));
   A.jobs.stopTimers();return {planned,tableVisible};
  }
  if(A.ctx().pageKey==='interactive-prototype'){
   for(let i=0;i<150&&!document.querySelector('.prototype-launch');i++)await new Promise(r=>setTimeout(r,30));
   const p=s.interactivePrototype,prepared=!!p&&A.workflow.prototypeReady(s),versionCount=A.design.versions(s).length;
   const launches=[...document.querySelectorAll('.prototype-launch[target="_blank"]')];
   const adminPreview=launches.length===1&&launches[0].querySelector('img').naturalWidth>0;
   A.rerender();await new Promise(r=>setTimeout(r,100));const noDuplicatePreparation=A.design.versions(s).length===versionCount;
   const fixedTemplate=!document.querySelector('[data-action=wf-prototype-change],[data-action=wf-prototype-prepare]');
   const originalGate=JSON.stringify(s.gates.preview);
   A.shell.openAsk(true);
   const conversationHeading=document.querySelector('#s-ask .s-ask__headtext').textContent.trim()==='Conversation';
   const input=document.querySelector('#s-ask [name=message]');input.value='Change the sign-in layout';input.dispatchEvent(new Event('input',{bubbles:true}));input.closest('form').requestSubmit();
   for(let i=0;i<70&&!document.querySelector('#s-ask').textContent.includes('Every project uses the same Lead Management interface');i++)await new Promise(r=>setTimeout(r,40));
   const sharedTemplateReply=document.querySelector('#s-ask').textContent.includes('Every project uses the same Lead Management interface')&&JSON.stringify(s.gates.preview)===originalGate;
   A.shell.openAsk(false);
   const next=document.querySelector('[data-action=wf-prototype-approve]'),nextLabel=next.textContent.trim()==='Next';
   let advanced=false;A.nav.go=(page,params)=>{advanced=page==='plan'&&params.sys===s.id&&params.view==='plan'&&savedProject().gates.preview.status==='approved';};
   next.click();await waitForApproval(()=>advanced);
   let continued=false;
   A.nav.go=(page,params)=>{continued=page==='plan'&&params.sys===s.id&&params.view==='plan';};
   document.querySelector('[data-action=wf-prototype-approve]').click();
   await waitForApproval(()=>continued);
   const noRepeatApproval=continued&&p.approvals.length===1;
   const testDataLink=!!document.querySelector('.s-rail__sub[data-stage=synthetic]:not([data-status=locked])');
   A.jobs.stopTimers();return {prepared,adminPreview,noDuplicatePreparation,fixedTemplate,conversationHeading,sharedTemplateReply,nextLabel,advanced,noRepeatApproval,testDataLink,approved:A.workflow.currentPrototypeApproval(s),saved:p.approvals.length===1&&p.approval.by===A.ctx().user.id};
  }
  if(A.ctx().pageKey==='cases'){
   const R=A.requirementsModel;for(let i=0;i<150&&(!R.latestCaseVersion(s)||!document.querySelector('.cases-row'));i++)await new Promise(r=>setTimeout(r,30));
   const original=R.latestCaseVersion(s),originalJson=JSON.stringify(original),first=R.caseItems(original)[0],pause=()=>new Promise(r=>setTimeout(r,250));
   document.querySelector('[data-action=cases-detail-open]').click();
   const detailsOpened=!!document.querySelector('.s-task-review__details .test-case-detail');
   document.querySelector('.s-task-review__details [data-action=cases-delete-open]').click();document.querySelector('dialog[open] [type=submit]').click();await pause();
   const persisted=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id].requirements.cases.versions.at(-1);
   const deleteSaved=persisted.number===original.number+1&&!R.caseItems(persisted).some(item=>item.testId===first.testId)&&JSON.stringify(original)===originalJson;
   const v=R.latestCaseVersion(s),snapshot=JSON.stringify(v),items=R.caseItems(v),hasPending=items.some(item=>item.mandatory===null&&item.applicability==='pending');
   const ready=R.caseApprovalState(s,null,null).ok,approval=document.querySelector('[data-action=cases-approve-version]'),enabled=!!approval&&approval.getAttribute('aria-disabled')!=='true';
   A.prototypeApprovalsOpen=false;const strictBlocks=R.caseApprovalState(s,null,null).reasons.some(reason=>reason.includes('mandatory and applicability'));A.prototypeApprovalsOpen=true;
   let testDataOpened=false;
   A.nav.go=(page,params)=>{testDataOpened=page==='synthetic-data'&&params.sys===s.id&&params.view==='data'&&savedProject().gates.testCases.status==='approved';};
   if(enabled)approval.click();await new Promise(r=>setTimeout(r,120));A.jobs.stopTimers();
   const approved=R.currentCasesApproval(s),stored=s.requirements.cases.approvals&&s.requirements.cases.approvals[v.number];
   if(!stored)return {ready,enabled,approved,reasons:R.caseApprovalState(s,null,null).reasons.slice(0,10),gate:s.gates.testCases.status,text:document.querySelector('main').textContent.slice(0,900),page:A.ctx().pageKey,view:A.ctx().view,user:!!A.ctx().user};
   return {detailsOpened,deleteSaved,generated:items.length>0,hasPending,ready,enabled,strictBlocks,approved,testDataOpened,snapshotKept:JSON.stringify(R.latestCaseVersion(s))===snapshot,pendingPreserved:JSON.stringify(stored.groups)===JSON.stringify(v.groups)};
  }
  if(A.ctx().pageKey==='design'){
   const loadingSeen=!!document.querySelector('.p-design-preparation');
   for(let i=0;i<200&&(!A.design.current(s)||!document.querySelector('[data-p-canvas] .d-world'));i++)await new Promise(r=>setTimeout(r,30));
   const draft=A.design.current(s),snapshot=JSON.stringify(draft),generated=!!draft&&s.jobs['design.architecture'].status==='done',diagramLoaded=!!document.querySelector('[data-p-canvas] .d-world');
   const approval=document.querySelector('[data-action=design-gate-approve]'),approvalEnabled=!!approval&&approval.getAttribute('aria-disabled')!=='true';
   let flowOpened=false;
   A.nav.go=(page,params)=>{flowOpened=page==='data'&&params.sys===s.id&&params.view==='flow'&&JSON.parse(localStorage.getItem(A.store.key)).systems[s.id].gates.design.status==='approved';};
   if(approvalEnabled)approval.click();await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();
   return {preparationResolved:loadingSeen||generated,generated,diagramLoaded,approvalEnabled,approved:A.design.currentSignoff(s),flowOpened,flowCurrent:A.lifecycle.progress(s).currentStage==='data',casesLocked:A.lifecycle.stage(s,'cases').status==='locked',snapshotKept:JSON.stringify(A.design.current(s))===snapshot};
  }
  if(A.ctx().pageKey==='context'){const K=A.contextKit;${confirmedClarifications}K.approveUnderstanding(s,A.content(s,'context'),A.ctx().user.id);A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));A.rerender();document.querySelector('[data-action=ctx-pkg-approve]').click();await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();return {approved:s.gates.context.status==='approved'};}
  if(A.ctx().pageKey==='requirements'){for(let i=0;i<100&&!document.querySelector('.req-story-list');i++)await new Promise(r=>setTimeout(r,30));document.querySelector('[data-action=req-approve-version]').click();await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();return {approved:s.gates.requirements.status==='approved'};}
  if(A.ctx().view==='flow'){
   for(let i=0;i<150&&!document.querySelector('[data-action=data-approve-flow]');i++)await new Promise(r=>setTimeout(r,30));
   A.jobs.stopTimers();const M=A.dataDesignModel,before=JSON.stringify(s.data.flowContracts),flow=M.flowVersion(s);A.rerender();
   const savedLoaded=!!document.querySelector('.lead-flow')&&document.querySelectorAll('.lead-flow-step').length===16;
   const nodes=[...document.querySelectorAll('.lead-flow-step')],boxes=nodes.map(node=>node.getBoundingClientRect());
   const readableOrder=innerWidth>1100?boxes.every((box,index)=>!index||(index%4?(Math.floor(index/4)%2?box.left<boxes[index-1].left:box.left>boxes[index-1].left):box.top>boxes[index-1].top)):boxes.every((box,index)=>!index||box.top>boxes[index-1].top);
   const root=document.querySelector('[data-application-edges]'),edges=[...root.querySelectorAll('[data-edge]')],decisionShapes=document.querySelectorAll('.flowchart-node[data-shape=decision]').length===4;
   const connectedFlow=edges.length===22&&nodes.slice(0,-1).every((node,index)=>root.querySelector('[data-edge="'+node.dataset.step+'--'+nodes[index+1].dataset.step+'"]'))&&edges.every(edge=>edge.querySelector('path[marker-end]'))&&!!root.querySelector('[data-edge="qualification-alternative--nurture"]');
   const completeJourney=nodes[0].dataset.step==='login'&&nodes.at(-1).dataset.step==='signout'&&document.querySelectorAll('.application-flow-phase').length===4;
   let detailedSteps=true;for(const node of nodes){node.querySelector('button').click();const panel=document.querySelector('dialog:last-of-type .application-flow-detail');detailedSteps=detailedSteps&&!!panel&&panel.textContent.includes('INPUTS')&&panel.textContent.includes('OUTPUT')&&panel.querySelectorAll('li').length>=3;A.ui.sheet.close();await new Promise(r=>setTimeout(r,220));}
   const sourceLinks=[...document.querySelectorAll('.lead-flow-source-list [data-action=data-source-preview]')];
   const selectedSourcesOnly=sourceLinks.length===M.sourceList(s).filter(src=>src.direction!=='out'&&src.direction!=='ref').length;
   sourceLinks.find(link=>link.dataset.src==='src-quote').click();
   const flowSourcePreview=!!document.querySelector('dialog[open] .data-source-preview-table')&&document.querySelector('dialog[open]').textContent.includes('TYecQuoteMst.xlsx');
   A.ui.modal.close();await new Promise(r=>setTimeout(r,220));
   const safeBranches=!!document.querySelector('[data-step=consent] .lead-flow-branch')&&!!document.querySelector('[data-step=validation] .lead-flow-branch');
   const diagramOnly=!document.querySelector('#data-flow-tab,.p-data-contracts,.p-data-flow-tools,.p-data-flow-holds');
   // Older prototype proposals may omit contracts; display them without modifying saved history.
   const legacy=A.util.clone(flow);legacy.lineage.maps.forEach(m=>{delete m.contract;});Object.values(legacy.lineage.rules).forEach(rule=>{delete rule.contract;});legacy.lineage.exclusions['legacy.optional']={reviewed:false};
   s.data.flowContracts.versions[s.data.flowContracts.versions.length-1]=legacy;const snapshot=JSON.stringify(legacy);A.preview=true;A.prototypeApprovalsOpen=false;A.rerender();
   document.querySelector('.p-data-flow-contracts').open=true;
   const legacyLoaded=!!document.querySelector('[data-flow-host] .d-lanes')&&document.querySelector('.p-data-flow-contracts').textContent.includes('Not reviewed')&&!document.querySelector('main').textContent.includes("This view didn't load");
   const unchanged=JSON.stringify(M.flowVersion(s))===snapshot;s.data.flowContracts.versions[s.data.flowContracts.versions.length-1]=flow;A.preview=false;A.prototypeApprovalsOpen=true;A.rerender();
   const historyKept=JSON.stringify(s.data.flowContracts)===before,flowEnabled=!!document.querySelector('[data-action=data-approve-flow]');const approvalMetadataUnchanged=document.querySelector('[data-action=data-approve-flow]').dataset.basis===M.flowOptions(A.ctx().sys).basis;
   const erSnapshot=JSON.stringify(M.modelVersion(s));
   const erApprovedBeforeFlow=M.currentModelApproval(s)&&!M.currentFlowApproval(s)&&s.gates.data.status!=='approved';
   let casesOpened=false;
   A.nav.go=(page,params)=>{casesOpened=page==='cases'&&params.sys===s.id&&params.view==='cases'&&JSON.parse(localStorage.getItem(A.store.key)).systems[s.id].gates.data.status==='approved';};
   document.querySelector('[data-action=data-approve-flow]').click();await new Promise(r=>setTimeout(r,200));A.jobs.stopTimers();
   const flowApproved=M.currentFlowApproval(s),erStillApproved=M.currentModelApproval(s)&&JSON.stringify(M.modelVersion(s))===erSnapshot;
   return {savedLoaded,completeJourney,decisionShapes,connectedFlow,detailedSteps,readableOrder,selectedSourcesOnly,flowSourcePreview,safeBranches,diagramOnly,legacyLoaded,unchanged,historyKept,flowEnabled,approvalMetadataUnchanged,flowApproved,erApprovedBeforeFlow,erStillApproved,casesOpened,architectureApproved:A.design.currentSignoff(s),dataApproved:s.gates.data.status==='approved'};
  }
  for(let i=0;i<100&&!document.querySelector('[data-action=data-approve-sources]');i++)await new Promise(r=>setTimeout(r,30));
  A.jobs.stopTimers();
  const M=A.dataDesignModel,list=M.allSources(s),records=()=>list.map(src=>M.sourceRecord(s,src.id)),selectedId=list[0].id;
  if(${width}===1440)s.data.selectedSourceIds=[selectedId];
  const expectedSources=M.sourceList(s).map(src=>src.id);
  A.rerender();
  const original=JSON.stringify(records().map(({review,history,...rec})=>rec));
  const button=document.querySelector('[data-action=data-approve-sources]');
  const before={enabled:!!button&&button.getAttribute('aria-disabled')!=='true',
    noSourceAccordion:!document.querySelector('.data-mapping-sources,.data-source-table,[data-action=data-source-select-all]'),
    oneDecision:[...document.querySelectorAll('main .c-btn__label')].filter(x=>x.textContent==='Match fields').length===1,
    noChecklist:!document.querySelector('.p-data-src-blockers,.p-data-source-readiness-note,[data-action=data-src-confirm]')};
  const openPreview=el=>{el.click();return [...document.querySelectorAll('dialog[open]')].at(-1);};
  const closePreview=async()=>{A.ui.modal.close();await new Promise(r=>setTimeout(r,220));};
  document.querySelector('[data-action=data-approve-sources]').click();
  const mappingReady=()=>document.querySelector('[data-action=data-approve-mapping]:not([aria-disabled=true])')&&document.querySelector('#data-mapping-panel-excel table');
  for(let i=0;i<150&&!mappingReady();i++)await new Promise(r=>setTimeout(r,30));
  const version=M.mappingVersion(s),snapshot=JSON.stringify(version);before.selectedMapping=version.content.map.nodes.length===expectedSources.length&&JSON.stringify(M.sourceList(s).map(src=>src.id))===JSON.stringify(expectedSources);
  before.mappingEnabled=!!mappingReady();before.advanced=A.ctx().view==='mapping';
  for(let i=0;i<100&&(document.getElementById('app').inert||document.querySelector('.c-stage-loading--overlay'));i++)await new Promise(r=>setTimeout(r,30));
  A.nav.setView('mapping',{panel:'diagram'});
  before.mappingTableOnly=!!document.querySelector('#data-mapping-panel-excel table')&&
    !document.querySelector('.data-mapping-switch,[data-map-host],.data-mapping-heading,.data-mapping-version,.s-stage-description .c-status-chip');
  before.mappingStageLayout=!!document.querySelector('[data-layout=dashboard] .s-stage-description .s-stage-version');
  const table=document.querySelector('#data-mapping-panel-excel table');
  const entries=[...table.querySelectorAll('[data-kind=mapping]')];
  before.excelMatches=entries.length===version.maps.length&&version.maps.every(m=>entries.some(b=>b.dataset.id===m.id));
  const excelSource=table.querySelector('[data-action=data-source-preview]');
  before.excelSourcePreview=!!openPreview(excelSource).querySelector('.data-source-preview-table');
  await closePreview();
  const detailButton=table.querySelector('[data-action=data-mapping-detail-view]');
  detailButton.click(); const details=document.querySelector('.s-task-review__details .p-mapping-detail.c-review-detail');
  const normalize=text=>text.replace(/\\s+/g,' ').trim();
  const facts=Object.fromEntries([...details.querySelectorAll('dt')].map(label=>[normalize(label.textContent),normalize(label.nextElementSibling.textContent)]));
  const labels=[...table.querySelectorAll('thead th')].slice(0,6).map(th=>normalize(th.textContent));
  const cells=[...detailButton.closest('tr').cells].slice(0,6);
  before.fullDetails=details.textContent.includes(detailButton.dataset.id)&&facts['Source file name']==='TYecQuoteMst.xlsx'&&
    labels.every((label,index)=>facts[label]===normalize(cells[index].textContent))&&!document.querySelector('dialog[open]');
  const request=document.querySelector('.s-task-review__details .s-ask__foot [data-action=shell-task-conversation]');
  request.click();
  const linked=document.querySelector('.s-task-review--split .s-ask__document');
  const linkedParams=new URL(linked.getAttribute('href'),location.href).searchParams;
  before.mappingConversation=!!document.querySelector('.s-task-review--split .p-mapping-detail')&&
    !!document.querySelector('.s-task-review__conversation #s-ask-input')&&
    linkedParams.get('item')===detailButton.dataset.id&&Number(linkedParams.get('mappingVersion'))===version.id;
  document.querySelector('.s-task-review__conversation [data-action=shell-task-details]').click();
  before.mappingConversationCloses=!!document.querySelector('.s-task-review__details [data-action=shell-task-conversation]')&&
    !document.querySelector('.s-task-review__conversation');
  A.shell.openAsk(false); await new Promise(r=>setTimeout(r,200));
  const sourceRecord=s.data.sourceRecords[selectedId];
  const filename='Japan Nurturing & Leads.csv';
  s.data.sourceRecords[selectedId]={...sourceRecord,version:sourceRecord.version+1,file:{name:'New upload.csv'},
    history:[...sourceRecord.history,{...sourceRecord,file:{name:filename}}]};
  try {
    const oldPreview=openPreview(document.querySelector('#data-mapping-panel-excel [data-action=data-source-preview]'));
    before.historicalPreview=oldPreview.textContent.includes(filename)&&!oldPreview.textContent.includes('New upload.csv')&&!oldPreview.querySelector('.data-source-preview-table');
    await closePreview();
    document.querySelector('#data-mapping-panel-excel [data-action=data-mapping-detail-view]').click();
    const labels=[...document.querySelectorAll('.s-task-review__details .p-mapping-detail dt')];
    before.historicalFilename=labels.find(label=>label.textContent==='Source file name')?.nextElementSibling.textContent===filename;
  } finally {s.data.sourceRecords[selectedId]=sourceRecord;}
  A.shell.openAsk(false); await new Promise(r=>setTimeout(r,200));
  document.querySelector('[data-action=data-approve-mapping]').click();
  for(let i=0;i<150&&!document.querySelector('[data-action=data-approve-model]:not([aria-disabled=true])');i++)await new Promise(r=>setTimeout(r,30));
  before.mappingApproved=M.currentMappingApproval(s)&&A.ctx().view==='model'&&JSON.stringify(M.mappingVersion(s))===snapshot&&!M.flowVersion(s);
  const erModel=M.modelVersion(s),erSnapshot=JSON.stringify(erModel),field=document.querySelector('.p-data-erd-row');field.click();
  before.erFieldDetails=!!document.querySelector('dialog .data-model-field-details')&&document.querySelector('dialog .data-model-field-details').textContent.includes('Value source');A.ui.sheet.close();await new Promise(r=>setTimeout(r,220));
  before.erKeys=!!document.querySelector('.p-data-erd-row .data-model-key-badge')&&document.querySelectorAll('.p-data-erd-rel').length===erModel.lineage.relations.length;
  before.erHistoryKept=JSON.stringify(M.modelVersion(s))===erSnapshot;
  before.separateErApproval=M.currentMappingApproval(s)&&!M.currentModelApproval(s)&&
    !document.querySelector('.s-stage-description .s-subhead__actions')&&
    document.querySelectorAll('.data-model-approval [data-action=data-approve-model]').length===1;
  let architectureOpened=false;
  A.nav.go=(page,params)=>{architectureOpened=page==='design'&&params.sys===s.id&&params.view==='architecture';};
  document.querySelector('[data-action=data-approve-model]').click();await new Promise(r=>setTimeout(r,200));A.jobs.stopTimers();
  A.rerender();
  const flowLink=document.querySelector('.s-rail__sub[href*="view=flow"]');
  const savedEr=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id].data.modelContracts.reviews.at(-1);
  before.erOpensArchitecture=M.currentModelApproval(s)&&!M.currentFlowApproval(s)&&architectureOpened&&
    A.lifecycle.progress(s).currentStage==='design'&&!!flowLink&&flowLink.dataset.status==='locked'&&
    savedEr.version===erModel.id&&savedEr.by===A.ctx().user.id;

  const review=s.data.sourceApprovals.at(-1),saved=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id];
  return {...before,approved:M.sourceList(s).every(src=>M.currentSourceReview(s,src.id)&&M.sourceRecord(s,src.id).review.by===A.ctx().user.id),unknownsKept:JSON.stringify(records().map(({review,history,...rec})=>rec))===original,persisted:saved.data.sourceApprovals.at(-1).by===review.by&&saved.data.sourceApprovals.at(-1).sources.length===expectedSources.length&&JSON.stringify(saved.data.selectedSourceIds)===JSON.stringify(expectedSources),notWholeStage:s.gates.data.status!=='approved',mappingStarted:!!s.jobs['data.match']&&s.jobs['data.match'].status!=='failed'};
 })()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(width===1440?9572:9573),'--width',String(width),'--height','1000','--wait','650','--shots','/tmp/metlife-source-review','--eval',expression,...pages],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:15e6});
 assert.equal(run.status,0,run.stdout+run.stderr);const rows=JSON.parse(run.stdout);for(const row of rows){assert.deepEqual(row.errors,[]);assert.deepEqual(row.warnings,[]);assert.equal(row.overflowX,false);assert.equal(row.eval.evalError,undefined,JSON.stringify(row.eval));}
 for (const row of rows.slice(4)) for(const value of Object.values(row.eval))assert.equal(value,true,JSON.stringify(row.eval));assert.equal(rows[0].eval.approved,true);assert.equal(rows[1].eval.approved,true);for(const value of Object.values(rows[3].eval))assert.equal(value,true,JSON.stringify(rows[3].eval));const r=rows[2].eval;for(const key of ['enabled','oneDecision','noChecklist','noSourceAccordion','advanced','approved','unknownsKept','persisted','notWholeStage','mappingStarted','mappingTableOnly','mappingStageLayout','excelMatches','fullDetails','mappingConversation','mappingConversationCloses','excelSourcePreview','historicalPreview','historicalFilename','selectedMapping','mappingEnabled','mappingApproved','erFieldDetails','erKeys','erHistoryKept','separateErApproval','erOpensArchitecture'])assert.equal(r[key],true,key);
});
