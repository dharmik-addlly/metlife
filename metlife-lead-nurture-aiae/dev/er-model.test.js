// Dependency-free contracts and approval checks: node dev/er-model.test.js
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const clone=x=>x===undefined ? undefined : JSON.parse(JSON.stringify(x));
const libraries={},jobs={};const session={userId:'owner'};
const A={util:{clone},defineContent:(id,key,c)=>libraries[id]=c,content:s=>libraries[s.market==='IN'?'in-common':'jp-newsletter'],person:id=>['owner','editor','replacement'].includes(id)?{roles:{workspace:['dataOwner']}}:null,
  store:{get:()=>({session})},requirementsModel:{currentCasesApproval:s=>s.casesApproved,currentRequirementsApproval:s=>s.casesApproved,sourceChoices:()=>[]},defineStageInit:()=>{},onCheckpoint:()=>{},defineJob:(id,j)=>jobs[id]=j,
  lifecycle:{setMilestone:()=>{},artifact:(s,id)=>(s.artifacts||[]).find(a=>a.id===id),upsertArtifact:(s,p)=>{s.artifacts=s.artifacts||[];let a=s.artifacts.find(a=>a.id===p.id);if(a)Object.assign(a,p);else s.artifacts.push(a=clone(p));return a;},
    canApprove:(s,key,user)=>({ok:true,roleOk:true,role:'dataOwner',reasons:[],pendingRoles:['dataOwner']}),approve:(s,key,o)=>({ok:true,approved:true,pending:[]})}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/js/data/data-design.js'),'utf8'),{window:{AIAE:A},Date,console,encodeURIComponent});const M=A.dataDesignModel;
function contract(type){return {type,precision:'N/A: fixture text',unit:'N/A: no unit',allowedValues:'Explicit fixture values',required:'Required',nulls:'hold',empty:'hold',defaultValue:'none',format:'Fixture format',timezone:'N/A: no timezone',conversion:'unchanged',failure:'No output; preserve source and mapping ID',reference:'Fixture acceptance rules v1',reason:'Fixture acceptance decision only'};}
function project(market='JP'){const s={id:'fixture',workspaceId:'workspace',market,casesApproved:true,approvers:{dataOwner:'owner'},requirements:{version:1},gates:{},data:{sourceRecords:{},map:{}}};M.sourceList(s).forEach((src,i)=>s.data.sourceRecords[src.id]={id:src.id,projectId:s.id,version:1,name:src.name,system:src.system,sourceRef:'manual',sourceVersion:'fixture-v1',ownerId:'owner',permittedUse:'contract-only',permissionNote:'Fixture permission',provenance:'manual description',fields:[{name:'actual_'+i,type:'email',meaning:'Supplied fixture field'}],review:{version:1,by:'owner',at:1},history:[]});return s;}
function options(s,by='owner'){session.userId=by;return M.flowOptions(s);}
function success(result){assert.equal(result.ok,true,result.reason);return result.version;}
function mapping(s,holds=true){session.userId='owner';success(M.refreshMapping(s,M.mappingOptions(s),M.mappingRefreshPreview(s)));const refs=M.scopeFields(M.mappingVersion(s).content);for(const from of refs){const field=M.sourceField(M.mappingVersion(s).content,from),to=field.sourceField==='SCORE' ? 'priority_score.score' : 'lead.email',existing=M.mappingVersion(s).maps.find(m=>m.from===from && m.to===to);success(M.saveMappingDecision(s,{id:existing?.id,from,to,precedence:to==='lead.email' ? refs.find(ref=>M.sourceField(M.mappingVersion(s).content,ref).sourceField!=='SCORE') : from,contract:contract(to==='lead.email' ? 'email' : 'int')},'map',M.mappingOptions(s)));}
  for(const target of M.mappingVersion(s).content.map.required.filter(r=>r.field!=='lead.email')){const type=M.targetField(M.mappingVersion(s).content,target.field).type,c=contract(type);if(holds){c.conversion='hold; no output';success(M.saveMappingDecision(s,{to:target.field,contract:c},'hold',M.mappingOptions(s)));}else success(M.saveMappingDecision(s,{from:refs[0],to:target.field,contract:c},'map',M.mappingOptions(s)));}success(M.approveMapping(s,M.mappingOptions(s)));}
function prepare(s){session.userId='owner';return success(M.refreshFlow(s,options(s),M.flowRefreshPreview(s)));}
function reviewed(stage){return {...clone(stage),ownerId:'owner',purpose:'Consume approved fixture mapping contracts',constraints:'All original mapping constraints remain binding',ruleRefs:'Fixture approved references',failure:'No output on invalid input; preserve mapping and source reference',reason:'Explicit fixture review',pendingOwner:'',pendingAction:''};}
function finish(s){for(const stage of [...M.flowVersion(s).stages])success(M.saveFlowStage(s,reviewed(stage),options(s)));assert.deepEqual(Array.from(M.flowReasons(s)),[]);}
function flow(s){prepare(s);finish(s);success(M.approveFlow(s,options(s)));}
function mopts(s,by='owner'){session.userId=by;return M.modelOptions(s);}
function schema(s){session.userId='owner';return success(M.refreshModel(s,M.modelOptions(s),M.modelRefreshPreview(s)));}
function fieldOf(s,ref){return M.modelVersion(s).fields[ref];}
function reviewField(s,ref,patch){const f=clone(fieldOf(s,ref));const next={...f,...patch};if(next.protectionClass!=='standard'&&!next.retentionRef)next.retentionRef='Fixture retention record';return M.saveModelContract(s,'field',next,M.modelOptions(s));}
function reviewAll(s){session.userId='owner';const v=M.modelVersion(s);
  for(const t of v.lineage.targets){const f=clone(v.fields[t.ref]);if(!f.source)f.source='Reviewed reference decision';if(f.protectionClass!=='standard'&&!f.retentionRef)f.retentionRef='Fixture retention record';f.reason='Fixture schema review';success(M.saveModelContract(s,'field',f,M.modelOptions(s)));}
  for(const r of v.lineage.relations){const rel=clone(M.modelVersion(s).relations[r.from+'>'+r.to]);rel.uniqueConstraint='none';rel.duplicatePolicy='Keep every record separately; do not merge uncertain identities.';rel.reason='Fixture relationship review';success(M.saveModelContract(s,'relation',rel,M.modelOptions(s)));}
  success(M.saveModelContract(s,'migration',{revision:'r1',parentRevision:'first',affected:'lead, consent',transformation:'Copy reviewed columns only',constraintChecks:'Foreign keys and unique constraints checked on upgrade',recoveryMethod:'Restore the previous schema version',destructive:'no',ownerDecision:'',reason:'Fixture migration record'},M.modelOptions(s)));
  for(const p of v.lineage.protection){const item=clone(M.modelVersion(s).protection[p.id]);item.reference='Fixture compliance reference';item.note='Fixture handling note';item.reason='Fixture protection review';success(M.saveModelContract(s,'protection',item,M.modelOptions(s)));}}
function modelReady(s){session.userId='owner';reviewAll(s);assert.deepEqual(Array.from(M.modelReasons(s)),[]);}

test('a legacy artifact status cannot satisfy ER approval and the ER job stays closed',()=>{const s=project();M.artModel(s,{status:'approved',approvedBy:'unknown'});assert.equal(M.designApproved(s,'art-database-design'),false);assert.equal(M.approveDesign(s,'art-database-design','unknown').ok,false);assert.equal(jobs['data.model'].canStart(s),false);assert.equal(M.refreshModel(s,M.modelOptions(s),M.modelRefreshPreview(s)).ok,false);});

test('Japan and India schema lineages derive from the approved mapping and flow versions',()=>{for(const market of ['JP','IN']){const s=project(market);mapping(s);flow(s);const v=schema(s);assert.equal(v.lineage.mappingVersion,M.mappingVersion(s).id);assert.equal(v.lineage.flowVersion,M.flowVersion(s).id);assert.ok(v.lineage.targets.every(t=>typeof t.ref==='string'));assert.ok(v.lineage.relations.length>0);assert.ok(Object.values(v.fields).every(x=>x.reviewed===false));assert.equal(M.currentModelApproval(s),false);}});

test('only the actual configured Data Owner signs the exact current schema version',()=>{const s=project();mapping(s);flow(s);schema(s);assert.equal(M.approveModel(s,mopts(s,'editor')).ok,false);const forged=mopts(s,'editor');forged.by='owner';assert.equal(M.approveModel(s,forged).ok,false);session.userId=null;assert.equal(M.approveModel(s,{...forged,by:'owner'}).ok,false);modelReady(s);success(M.approveModel(s,M.modelOptions(s)));assert.equal(M.currentModelApproval(s),true);assert.equal(M.approveModel(s,M.modelOptions(s)).ok,false);s.approvers.dataOwner='replacement';assert.equal(M.currentModelApproval(s),false);});

test('every target column needs a reviewed contract before the schema can be released',()=>{const s=project();mapping(s);flow(s);const v=schema(s);assert.ok(M.modelReasons(s).length>0);const proposal=v.lineage.targets.find(t=>!v.fields[t.ref].source);assert.ok(proposal);assert.equal(reviewField(s,proposal.ref,{source:''}).ok,false);assert.equal(reviewField(s,proposal.ref,{source:'Reviewed reference decision',reason:'Fixture review'}).ok,true);});

test('malformed column contracts, unknown references and missing reasons reject at the boundary',()=>{const s=project();mapping(s);flow(s);schema(s);const ref=M.modelVersion(s).lineage.targets[0].ref;
  for(const patch of [{key:'other'},{required:'maybe'},{nullable:'sometimes'},{unique:'perhaps'},{protectionClass:'secret'},{decision:'unknown'},{type:''},{reason:''}])assert.equal(reviewField(s,ref,patch).ok,false);
  assert.equal(reviewField(s,'not.a.column',{}).ok,false);
  const fk=M.modelVersion(s).lineage.targets.find(t=>M.modelVersion(s).fields[t.ref].key==='fk');if(fk){assert.equal(reviewField(s,fk.ref,{references:'missing.column'}).ok,false);assert.equal(reviewField(s,fk.ref,{references:fk.ref}).ok,false);}});

test('held required inputs produce a no-output column that cannot claim a default value',()=>{const s=project();mapping(s);flow(s);const v=schema(s);const held=v.lineage.targets.filter(t=>t.status==='held');assert.ok(held.length);for(const t of held){assert.equal(v.fields[t.ref].decision,'held');assert.equal(v.fields[t.ref].defaultValue,'none');assert.equal(v.fields[t.ref].nullable,'hold');}
  const target=held[0];assert.equal(reviewField(s,target.ref,{defaultValue:'today'}).ok,false);assert.equal(reviewField(s,target.ref,{nullable:'yes'}).ok,false);assert.equal(reviewField(s,target.ref,{source:''}).ok,false);});

test('relationship contracts reject unknown ends, unsupported actions and automatic merges',()=>{const s=project();mapping(s);flow(s);schema(s);const v=M.modelVersion(s);const id=v.lineage.relations[0].from+'>'+v.lineage.relations[0].to;const rel=clone(v.relations[id]);
  assert.equal(M.saveModelContract(s,'relation',{...rel,cardinality:'maybe'},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'relation',{...rel,referentialAction:'drop'},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'relation',{...rel,uniqueConstraint:'missing.column'},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'relation',{...rel,duplicatePolicy:'Merge duplicates automatically'},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'relation',{...rel,duplicatePolicy:'Merge duplicate leads',reason:'Fixture decision'},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'relation',{...rel,from:'not.entity',reason:'Fixture decision'},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'relation',{...rel,uniqueConstraint:'none',duplicatePolicy:'Keep every record separately; do not merge uncertain identities.',reason:'Fixture decision'},M.modelOptions(s)).ok,true);});

test('a destructive referential action needs a destructive migration record and a named owner',()=>{const s=project();mapping(s);flow(s);schema(s);const v=M.modelVersion(s);const id=v.lineage.relations[0].from+'>'+v.lineage.relations[0].to;const rel=clone(v.relations[id]);
  assert.equal(M.saveModelContract(s,'relation',{...rel,referentialAction:'cascade',uniqueConstraint:'none',duplicatePolicy:'Keep every record separately; do not merge uncertain identities.',reason:'Fixture decision'},M.modelOptions(s)).ok,true);
  assert.ok(M.modelReasons(s).some(r=>r.includes('destructive')));
  assert.equal(M.saveModelContract(s,'migration',{revision:'r1',parentRevision:'first',affected:'lead',transformation:'Copy columns',constraintChecks:'Check constraints',recoveryMethod:'Restore previous version',destructive:'no',ownerDecision:'',reason:'Fixture migration record'},M.modelOptions(s)).ok,true);
  assert.ok(M.modelReasons(s).some(r=>r.includes('destructive')));
  assert.equal(M.saveModelContract(s,'migration',{revision:'r1',parentRevision:'first',affected:'lead',transformation:'Copy columns',constraintChecks:'Check constraints',recoveryMethod:'Restore previous version',destructive:'yes',ownerDecision:'unknown-person',reason:'Fixture migration record'},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'migration',{revision:'r1',parentRevision:'first',affected:'lead',transformation:'Copy columns',constraintChecks:'Check constraints',recoveryMethod:'Restore previous version',destructive:'yes',ownerDecision:'owner',reason:'Fixture migration record'},M.modelOptions(s)).ok,true);});

test('the migration record is required and incomplete records block the release',()=>{const s=project();mapping(s);flow(s);schema(s);assert.ok(M.modelReasons(s).some(r=>r.includes('migration')));const partial={revision:'r1',parentRevision:'first',affected:'',transformation:'',constraintChecks:'',recoveryMethod:'',destructive:'no',ownerDecision:'',reason:''};assert.equal(M.saveModelContract(s,'migration',partial,M.modelOptions(s)).ok,false);});

test('protection items need a reference, and a held item needs an owner and an action',()=>{const s=project();mapping(s);flow(s);schema(s);const v=M.modelVersion(s);const p=v.lineage.protection[0];const item=clone(v.protection[p.id]);
  assert.equal(M.saveModelContract(s,'protection',{...item,reference:'',reason:''},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'protection',{...item,decision:'held',pendingOwner:'',pendingAction:''},M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContract(s,'protection',{...item,decision:'held',pendingOwner:'owner',pendingAction:'Confirm the retention record'},M.modelOptions(s)).ok,true);
  assert.equal(M.modelVersion(s).protection[p.id].reviewed,false);
  assert.equal(M.saveModelContract(s,'protection',{...item,reference:'Fixture compliance reference',note:'Fixture note',reason:'Fixture review'},M.modelOptions(s)).ok,true);
  assert.equal(M.modelVersion(s).protection[p.id].reviewed,true);});

test('a visible batch review records every included column decision separately',()=>{const s=project();mapping(s);flow(s);schema(s);const v=M.modelVersion(s);const items=v.lineage.targets.filter(t=>v.fields[t.ref].source).map(t=>{const f={...clone(v.fields[t.ref]),reason:'Fixture batch review'};if(f.protectionClass!=='standard'&&!f.retentionRef)f.retentionRef='Fixture retention record';return f;});
  assert.equal(M.saveModelContracts(s,'field',[],M.modelOptions(s)).ok,false);
  assert.equal(M.saveModelContracts(s,'field',items,M.modelOptions(s)).ok,true);
  assert.ok(items.every(i=>M.modelVersion(s).fields[i.ref].reviewed));
  assert.equal(M.modelVersion(s).fields[items[0].ref].reason,'Fixture batch review');});

test('stale concurrent edits preserve the typed payload and the immutable history',()=>{const s=project();mapping(s);flow(s);schema(s);const before=JSON.stringify(M.modelVersion(s)),stale=M.modelOptions(s);success(M.newModelDraft(s,M.modelOptions(s)));
  const item=clone(M.modelVersion(s).fields[M.modelVersion(s).lineage.targets[0].ref]);item.reason='Typed review text';
  assert.equal(M.saveModelContract(s,'field',item,stale).ok,false);
  assert.equal(item.reason,'Typed review text');
  assert.equal(M.saveModelContract(s,'field',item,{...stale,projectId:'other'}).ok,false);
  assert.ok(s.data.modelContracts.versions.length>1);
  assert.ok(JSON.stringify(M.modelVersion(s,1)).length>0);
  assert.notEqual(JSON.stringify(M.modelVersion(s)),before);});

test('a mapping change holds the schema release until it is refreshed and reviewed again',()=>{const s=project();mapping(s);schema(s);modelReady(s);success(M.approveModel(s,M.modelOptions(s)));assert.equal(M.currentModelApproval(s),true);
  flow(s);assert.equal(M.currentModelApproval(s),true);
  session.userId='owner';success(M.newMappingDraft(s,M.mappingOptions(s)));assert.equal(M.currentModelApproval(s),false);
  assert.ok(M.modelReasons(s).some(r=>r.includes('refresh')));
  const preview=M.modelRefreshPreview(s);assert.equal(M.refreshModel(s,M.modelOptions(s),{...preview,basis:'stale'}).ok,false);
  mapping(s);flow(s);const next=schema(s);assert.ok(Object.values(next.fields).every(f=>f.reviewed===false));assert.equal(M.currentModelApproval(s),false);});

test('the Data stage requires both ER and Business flow approval',()=>{const s=project();mapping(s);schema(s);modelReady(s);
  assert.equal(M.dataStageSignoff(s,'owner','dataOwner').ok,false);
  success(M.approveModel(s,M.modelOptions(s)));
  assert.equal(s.gates.data===undefined||s.gates.data.status!=='approved',true);
  assert.equal(M.dataStageSignoff(s,'owner','dataOwner').ok,false);
  flow(s);
  const sign=M.dataStageSignoff(s,'owner','dataOwner');
  assert.equal(sign.ok,true);
  assert.equal(M.approveModel(s,M.modelOptions(s)).ok,false);});

test('saved flow-linked ER approvals still recognize their original input basis',()=>{
  const s=project();mapping(s);flow(s);schema(s);modelReady(s);
  const version=M.modelVersion(s);
  version.lineage.flowVersion=M.flowVersion(s).id;
  version.basis=M.modelBasis(s,true);
  success(M.approveModel(s,M.modelOptions(s)));
  const stored=JSON.stringify(s.data.modelContracts);
  assert.equal(M.currentModelApproval(clone(s)),true);
  assert.equal(JSON.stringify(s.data.modelContracts),stored);
});

test('reload, isolation and other saved records are unaffected by a schema decision',()=>{const s=project(),other=project('IN');mapping(s);flow(s);schema(s);modelReady(s);const untouched=JSON.stringify(other);const before=JSON.stringify(s.data.modelContracts);
  success(M.approveModel(s,M.modelOptions(s)));
  assert.equal(M.currentModelApproval(clone(s)),true);
  assert.equal(JSON.stringify(other),untouched);
  assert.ok(s.data.modelContracts.versions.length>1);
  assert.ok(before.length>0);
  success(M.newModelDraft(s,M.modelOptions(s)));
  assert.equal(M.currentModelApproval(s),false);
  assert.equal(s.data.modelContracts.reviews.length,1);});

test('the schema job prepares a draft from Field mapping before Business flow approval',()=>{const s=project();mapping(s);assert.equal(jobs['data.model'].canStart(s),true);
  jobs['data.model'].complete(s);
  const v=M.modelVersion(s);
  assert.ok(v);
  assert.ok(Object.values(v.fields).every(f=>f.reviewed===false));
  assert.equal(M.currentModelApproval(s),false);
  assert.equal(M.designApproved(s,'art-database-design'),false);});

test('the schema keeps the supplied score unchanged',()=>{const s=project();const source=M.sourceList(s)[0];s.data.sourceRecords[source.id].fields[0]={name:'SCORE',type:'int',meaning:'Original supplied score'};mapping(s);flow(s);const before=JSON.stringify(M.mappingVersion(s).maps.find(m=>m.sourceField==='SCORE'));schema(s);
  const score=M.modelVersion(s).lineage.targets.find(t=>t.ref==='priority_score.score');
  assert.equal(score.status,'reviewed');
  assert.equal(score.contract.conversion,'unchanged');
  assert.equal(JSON.stringify(M.mappingVersion(s).maps.find(m=>m.sourceField==='SCORE')),before);});

test('open prototype policy allows an unassigned user to approve the current ER model',()=>{A.prototypeApprovalsOpen=true;try{const s=project();mapping(s);flow(s);schema(s);modelReady(s);const result=M.approveModel(s,mopts(s,'editor'));assert.equal(result.ok,true,result.reason);assert.equal(M.currentModelApproval(s),true);session.userId='replacement';assert.equal(M.currentModelApproval(s),true);}finally{A.prototypeApprovalsOpen=false;}});

test('prototype ER approval accepts the current proposal without fabricating field, protection or migration reviews',()=>{
 A.prototypeApprovalsOpen=true;
 try{const s=project();mapping(s);flow(s);const v=schema(s),before=JSON.stringify(v),pending=M.modelReasons(s);assert.ok(pending.length);assert.equal(M.approveModel(s,{...mopts(s,'editor'),by:'unknown'}).ok,false);assert.equal(M.approveModel(s,mopts(s,'editor')).ok,true);assert.equal(M.currentModelApproval(s),true);assert.equal(JSON.stringify(v),before);const review=s.data.modelContracts.reviews.at(-1);assert.equal(JSON.stringify(review.snapshot),before);assert.equal(review.unresolved.length,pending.length);assert.equal(M.approveModel(s,mopts(s,'editor')).ok,false);v.changed=true;assert.equal(M.currentModelApproval(s),false);delete v.changed;assert.equal(M.currentModelApproval(s),true);A.prototypeApprovalsOpen=false;assert.equal(M.currentModelApproval(s),false);}finally{A.prototypeApprovalsOpen=false;}
});
