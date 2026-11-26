// Run: node --test dev/field-mapping.test.js. Model contracts need no browser or dependencies.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const libraries={},jobs={};let session={userId:'p-owner'};
const clone=x=>x===undefined ? undefined : JSON.parse(JSON.stringify(x));
const A={util:{clone,plural:(n,s)=>n+' '+s},defineContent:(id,key,c)=>libraries[id]=c,content:sys=>libraries[sys.market==='IN'?'in-common':'jp-newsletter'],
  person:id=>['p-owner','p-editor','p-new-owner'].includes(id)?{roles:{workspace:['dataOwner']}}:null,
  store:{get:()=>({session})},requirementsModel:{currentCasesApproval:sys=>sys.casesApproved,currentRequirementsApproval:sys=>sys.casesApproved,sourceChoices:()=>[]},
  lifecycle:{setMilestone:()=>{},artifact:(sys,id)=>(sys.artifacts||[]).find(a=>a.id===id),upsertArtifact:(sys,patch)=>{sys.artifacts=sys.artifacts||[];let a=sys.artifacts.find(a=>a.id===patch.id);if(a)Object.assign(a,patch);else sys.artifacts.push(a=clone(patch));return a;}},
  defineStageInit:()=>{},onCheckpoint:()=>{},defineJob:(id,job)=>jobs[id]=job};
A.model=Object.assign(A.model||{},{stageApprovers:(s,k)=>Object.assign({},s.approvers,s.stageApprovers&&s.stageApprovers[k]),approverIds:(s,r,k)=>[].concat((s.stageApprovers&&s.stageApprovers[k]&&s.stageApprovers[k][r])||(s.approvers&&s.approvers[r])||[])});
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/js/data/data-design.js'),'utf8'),{window:{AIAE:A},console,Date,encodeURIComponent});
const M=A.dataDesignModel;
function project(market='JP') {const sys={id:'saved',workspaceId:'workspace',market,casesApproved:true,approvers:{dataOwner:'p-owner'},gates:{},requirements:{version:1},data:{sourceRecords:{},map:{}}};
  M.sourceList(sys).forEach((src,i)=>{sys.data.sourceRecords[src.id]={id:src.id,projectId:sys.id,version:1,name:src.name,system:src.system,sourceRef:'manual',sourceVersion:'fixture-v1',ownerId:'p-owner',permittedUse:'contract-only',permissionNote:'Documented synthetic test contract',provenance:'manual description',fields:[{name:'actual_'+i,type:'email',meaning:'Actual supplied field',required:false}],history:[],review:{version:1,by:'p-owner',at:1}};});return sys;}
function opts(sys,by='p-owner'){session.userId=by;return M.mappingOptions(sys);}
function prepare(sys){const result=M.refreshMapping(sys,opts(sys),M.mappingRefreshPreview(sys));assert.equal(result.ok,true,result.reason);return result.version;}
function contract(type='email'){return {type,precision:'N/A: no precision constraint',unit:'N/A: text',allowedValues:'Valid email contract',required:'Required for included records',nulls:'hold',empty:'hold',defaultValue:'none',format:'Email',timezone:'N/A: no time',conversion:'unchanged',failure:'Hold invalid records with source and mapping ID',reference:'Approved fixture v1',reason:'Explicit synthetic fixture contract review'};}
function finish(sys){let v=M.mappingVersion(sys), refs=M.scopeFields(v.content);for(const ref of refs){let result=M.saveMappingDecision(sys,{from:ref,to:'lead.email',precedence:refs[0],contract:contract()},'map',opts(sys));assert.equal(result.ok,true,result.reason);}
  for(const target of M.mappingVersion(sys).content.map.required){if(target.field==='lead.email')continue;const type=M.targetField(M.mappingVersion(sys).content,target.field).type;let con=contract(type);con.conversion='hold; no output';let result=M.saveMappingDecision(sys,{to:target.field,contract:con},'hold',opts(sys));assert.equal(result.ok,true,result.reason);}
  assert.deepEqual(Array.from(M.mappingReasons(sys)),[]);}
test('canvas uses actual source fields, stable IDs and project/source versions in Japan and India',()=>{for(const market of ['JP','IN']){const sys=project(market),v=prepare(sys);assert.equal(v.content.map.nodes.length,M.sourceList(sys).length);assert.equal(M.scopeFields(v.content).length,M.sourceList(sys).length);assert.ok(v.content.map.nodes.every(n=>n.fields[0].label.startsWith('actual_') && n.fields[0].sourceVersion===1));assert.equal(v.maps.length,0);assert.equal(M.currentMappingApproval(sys),false);}});
test('unresolved mappings cannot approve, start flow or bypass with legacy helpers',()=>{const sys=project();prepare(sys);assert.equal(M.approveMapping(sys,opts(sys)).ok,false);assert.equal(jobs['data.flow'].canStart(sys),false);for(const action of ['accept','acceptHigh','connect','resolveConflict','decideRequired','completeMapping'])assert.equal(M[action](sys).ok,false);assert.equal(M.approveDesign(sys,'art-data-mapping','p-owner').ok,false);});
test('malformed IDs, contracts, foreign project and unknown/forged actors reject',()=>{const sys=project(),v=prepare(sys),from=M.scopeFields(v.content)[0];assert.equal(M.saveMappingDecision(sys,null,'map',opts(sys)).ok,false);for(const item of [{from:'fake',to:'lead.email',contract:contract()},{id:'fake',from,to:'lead.email',contract:contract()},{from,to:'fake',contract:contract()},{from,to:'lead.email',contract:{}}])assert.equal(M.saveMappingDecision(sys,item,'map',opts(sys)).ok,false);const o=opts(sys);o.projectId='other';assert.equal(M.saveMappingDecision(sys,{from,to:'lead.email',contract:contract()},'map',o).ok,false);session.userId=null;assert.equal(M.refreshMapping(sys,{...o,projectId:sys.id,by:'p-owner'},M.mappingRefreshPreview(sys)).ok,false);});
test('stale concurrent save preserves input and historical snapshots',()=>{const sys=project(),v=prepare(sys),stale=opts(sys),before=JSON.stringify(v),item={from:M.scopeFields(v.content)[0],to:'lead.email',contract:contract()};assert.equal(M.saveMappingDecision(sys,item,'map',opts(sys)).ok,true);assert.equal(M.saveMappingDecision(sys,item,'map',stale).ok,false);assert.equal(JSON.stringify(v),before);assert.equal(item.contract.conversion,'unchanged');});
test('only actual configured Data Owner signs exact version; duplicate and stale signatures reject',()=>{const sys=project();prepare(sys);finish(sys);assert.equal(M.approveMapping(sys,opts(sys,'p-editor')).ok,false);const forged=opts(sys,'p-editor');forged.by='p-owner';assert.equal(M.approveMapping(sys,forged).ok,false);assert.equal(M.approveMapping(sys,opts(sys)).ok,true);assert.equal(M.currentMappingApproval(sys),true);assert.equal(M.approveMapping(sys,opts(sys)).ok,false);assert.equal(jobs['data.flow'].canStart(sys),true);const old=JSON.stringify(M.mappingVersion(sys));assert.equal(M.newMappingDraft(sys,opts(sys)).ok,true);assert.equal(M.currentMappingApproval(sys),false);assert.equal(JSON.stringify(M.mappingVersion(sys,1)),JSON.stringify(sys.data.mapping.versions[0]));assert.ok(old);});
test('upstream change holds release and explicit refresh preserves valid human contracts',()=>{const sys=project();prepare(sys);finish(sys);M.approveMapping(sys,opts(sys));const before=JSON.stringify(sys.data.mapping.versions);sys.requirements.version++;assert.equal(M.currentMappingApproval(sys),false);assert.equal(jobs['data.flow'].canStart(sys),false);const preview=M.mappingRefreshPreview(sys);assert.ok(preview.kept>0);const result=M.refreshMapping(sys,opts(sys),preview);assert.equal(result.ok,true);assert.ok(result.version.maps.every(m=>m.status==='suggested' && m.contract.reason));assert.ok(JSON.stringify(sys.data.mapping.versions).startsWith(before.slice(0,-1)));});
test('source replacement removes invalid fields and records source version; stale preview rejects',()=>{const sys=project(),v=prepare(sys),from=M.scopeFields(v.content)[0];M.saveMappingDecision(sys,{from,to:'lead.email',contract:contract()},'map',opts(sys));const preview=M.mappingRefreshPreview(sys),o=opts(sys),src=M.sourceList(sys)[0],rec=sys.data.sourceRecords[src.id];rec.fields[0].name='replacement';rec.version++;rec.review.version=rec.version;assert.equal(M.refreshMapping(sys,o,preview).ok,false);const next=M.mappingRefreshPreview(sys);assert.equal(next.removed.length,1);assert.equal(M.refreshMapping(sys,opts(sys),next).ok,true);assert.ok(M.scopeFields(M.mappingContent(sys))[0].includes('replacement'));});
test('required, consent and identifier exclusions reject; justified optional exclusions and undo persist',()=>{const sys=project(),v=prepare(sys),from=M.scopeFields(v.content)[0];assert.equal(M.saveMappingDecision(sys,{from,contract:contract()},'exclude',opts(sys)).ok,true);assert.equal(M.mappingVersion(sys).exclusions[from].reviewed,true);assert.equal(M.saveMappingDecision(sys,{from},'undo-exclude',opts(sys)).ok,true);sys.data.sourceRecords[M.sourceList(sys)[0].id].fields[0].required=true;prepare(sys);assert.equal(M.saveMappingDecision(sys,{from,contract:contract()},'exclude',opts(sys)).ok,false);});
test('safe holds never fabricate consent/defaults; pending owner actions remain blocking',()=>{const sys=project(),v=prepare(sys),target=v.content.map.required[0].field;let con=contract(M.targetField(v.content,target).type);assert.equal(M.saveMappingDecision(sys,{to:target,contract:con},'hold',opts(sys)).ok,false);con.conversion='hold; no output';con.defaultValue='true';assert.equal(M.saveMappingDecision(sys,{to:target,contract:con},'hold',opts(sys)).ok,false);con.defaultValue='none';con.pendingOwner='p-owner';con.pendingAction='Supply documented identifier source';assert.equal(M.saveMappingDecision(sys,{to:target,contract:con},'hold',opts(sys)).ok,true);assert.equal(M.mappingVersion(sys).rules[target].reviewed,false);assert.ok(M.mappingReasons(sys).some(r=>r.includes(target)));});
test('supplied scores are unchanged and invalid conversion rejects',()=>{const sys=project(),src=M.sourceList(sys)[0];sys.data.sourceRecords[src.id].fields=[{name:'SCORE',type:'int',meaning:'Existing supplied score'}];const v=prepare(sys),from=M.scopeFields(v.content)[0],con=contract('int');con.conversion='multiply by 2';assert.equal(M.saveMappingDecision(sys,{from,to:'priority_score.score',contract:con},'map',opts(sys)).ok,false);con.conversion='unchanged';assert.equal(M.saveMappingDecision(sys,{from,to:'priority_score.score',contract:con},'map',opts(sys)).ok,true);});
test('duplicate target mappings require an actual common winning source; source holds and changed owner invalidate',()=>{const sys=project();prepare(sys);finish(sys);const first=M.mappingVersion(sys).maps[0];M.saveMappingDecision(sys,{...first,precedence:'invented-source'},'map',opts(sys));assert.ok(M.mappingReasons(sys).some(r=>r.includes('conflicting sources')));finishRepair();function finishRepair(){const v=M.mappingVersion(sys),m=v.maps.find(m=>m.id===first.id),refs=M.scopeFields(v.content);M.saveMappingDecision(sys,{...m,precedence:refs[0]},'map',opts(sys));}assert.equal(M.approveMapping(sys,opts(sys)).ok,true);sys.approvers.dataOwner='p-new-owner';assert.equal(M.currentMappingApproval(sys),false);sys.casesApproved=false;assert.equal(jobs['data.match'].canStart(sys),false);assert.equal(jobs['data.flow'].canStart(sys),false);});
test('project isolation, reload and job retry preserve saved contracts and reviews',()=>{const sys=project(),other=project();other.id='other';const before=JSON.stringify(other);prepare(sys);finish(sys);M.approveMapping(sys,opts(sys));const approved=JSON.stringify(sys.data.mapping);jobs['data.match'].complete(sys);assert.equal(JSON.stringify(sys.data.mapping),approved);assert.equal(M.currentMappingApproval(clone(sys)),true);assert.equal(JSON.stringify(other),before);});

test('open prototype policy allows an unassigned user to approve mapping without changing the owner',()=>{A.prototypeApprovalsOpen=true;try{const s=project();prepare(s);finish(s);const result=M.approveMapping(s,opts(s,'p-editor'));assert.equal(result.ok,true,result.reason);assert.equal(M.currentMappingApproval(s),true);assert.equal(s.approvers.dataOwner,'p-owner');session.userId='p-new-owner';assert.equal(M.currentMappingApproval(s),true);}finally{A.prototypeApprovalsOpen=false;}});


test('prototype source approval accepts unknown metadata without inventing owners or fields, and retains version and permission checks',()=>{
  const sys=project();for(const rec of Object.values(sys.data.sourceRecords)){rec.ownerId=null;rec.permittedUse=null;rec.permissionNote='';rec.fields=[];rec.sourceRef=null;rec.sourceVersion=null;rec.review=null;}
  assert.equal(M.confirmAll(sys,{}).ok,false);
  A.prototypeApprovalsOpen=true;
  try {
    const options={projectId:sys.id,basis:M.mappingBasis(sys),by:'p-editor'},before=JSON.stringify(sys.data.sourceRecords);
    for(const patch of [{projectId:'other'},{basis:'old'},{by:'missing'}]){assert.equal(M.confirmAll(sys,{...options,...patch}).ok,false);assert.equal(JSON.stringify(sys.data.sourceRecords),before);}
    const result=M.confirmAll(sys,options);assert.equal(result.ok,true,JSON.stringify(result));
    assert.ok(Object.values(sys.data.sourceRecords).every(rec=>rec.ownerId===null&&rec.permittedUse===null&&rec.fields.length===0&&rec.review.by==='p-editor'));
    assert.deepEqual(Array.from(M.sourceReadiness(sys)),[]);assert.equal(sys.data.sourceApprovals.length,1);assert.equal(result.review.sources.length,M.sourceList(sys).length);
    const first=Object.values(sys.data.sourceRecords)[0];first.version++;assert.ok(M.sourceReadiness(sys).length>0);
    first.file={kind:'received',name:'supplied.xlsx'};assert.equal(M.confirmAll(sys,{...options,basis:M.mappingBasis(sys)}).ok,false);
    first.file=null;sys.casesApproved=false;assert.equal(M.confirmAll(sys,{...options,basis:M.mappingBasis(sys)}).ok,false);
  } finally {A.prototypeApprovalsOpen=false;}
});


test('prototype mapping review preserves unresolved contracts, records the exact version and generates no-output flow holds',()=>{
 A.prototypeApprovalsOpen=true;
 try {
  const s=project(),v=prepare(s),before=JSON.stringify(v),pending=M.mappingReasons(s);assert.ok(pending.length>0);
  const options=opts(s,'p-editor');assert.equal(M.approveMapping(s,{...options,by:'unknown'}).ok,false);assert.equal(M.approveMapping(s,options).ok,true);
  const review=s.data.mapping.reviews.at(-1);assert.equal(review.policy,'prototype');assert.equal(JSON.stringify(review.snapshot),before);assert.equal(JSON.stringify(M.mappingVersion(s)),before);assert.equal(review.unresolved.length,pending.length);assert.equal(M.currentMappingApproval(s),true);assert.equal(M.approveMapping(s,options).ok,false);
  A.prototypeApprovalsOpen=false;assert.equal(M.currentMappingApproval(s),false);A.prototypeApprovalsOpen=true;
  jobs['data.flow'].complete(s);const flow=M.flowVersion(s);assert.ok(flow.stages.length>0);assert.ok(flow.stages.every(stage=>stage.mode==='hold'&&!stage.outputTargets.length&&!stage.reviewed));
  v.changedWithoutVersion=true;assert.equal(M.currentMappingApproval(s),false);
 }finally{A.prototypeApprovalsOpen=false;}
});
test('prototype mapping refresh appends a version while preserving old snapshots and contract edits',()=>{
 A.prototypeApprovalsOpen=true;
 try{const s=project(),v=prepare(s);v.maps.push({id:'custom',from:M.scopeFields(v.content)[0],to:'lead.email',status:'suggested',contract:{reason:'Preserve this local correction'}});const before=JSON.stringify(v);s.requirements.version++;jobs['data.match'].complete(s);const latest=M.mappingVersion(s);assert.equal(latest.id,v.id+1);assert.equal(JSON.stringify(v),before);assert.equal(latest.maps.find(m=>m.id==='custom').contract.reason,'Preserve this local correction');assert.equal(M.currentMappingApproval(s),false);}finally{A.prototypeApprovalsOpen=false;}
});

test('source checkbox selection is validated atomically and only selected sources enter the mapping',()=>{
 A.prototypeApprovalsOpen=true;
 try {
  const s=project(),all=M.allSources(s),before=JSON.stringify(s),options={projectId:s.id,basis:M.mappingBasis(s),by:'p-editor'};
  for(const ids of [[],['foreign'],[all[0].id,all[0].id]]){assert.equal(M.confirmAll(s,{...options,sourceIds:ids}).ok,false);assert.equal(JSON.stringify(s),before);}
  const excluded=JSON.stringify(M.sourceRecord(s,all[1].id));
  assert.equal(M.confirmAll(s,{...options,sourceIds:[all[0].id]}).ok,true);assert.equal(M.sourceList(s).length,1);assert.equal(M.allSources(s).length,all.length);assert.equal(JSON.stringify(M.sourceRecord(s,all[1].id)),excluded);
  const v=prepare(s);assert.equal(v.content.map.nodes.length,1);assert.equal(v.content.map.nodes[0].fields[0].label,'actual_0');assert.equal(M.sourceList(clone(s)).length,1);
 } finally {A.prototypeApprovalsOpen=false;}
});
