// Local Design contracts using production Data-version readers and explicit upstream-approval stubs.
// Run: node --test dev/design-architecture.test.js
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const clone=x=>x===undefined?undefined:JSON.parse(JSON.stringify(x));
function harness(){
 const libraries={},jobs={},hooks={},session={userId:'reviewer'};
 const A={util:{clone,uid:()=>String(Math.random()),plural:(n,s)=>n+' '+s},person:id=>['reviewer','editor','replacement'].includes(id)?{roles:{workspace:['editor']}}:null,
 defineContent:(id,key,c)=>{var market=libraries[id]||(libraries[id]={});market[key]=Object.assign({},market[key]||{},c);},content:(s,key)=>libraries[s.market==='IN'?'in-common':'jp-newsletter'][key],
 defineStageInit:()=>{},onCheckpoint:(id,fn)=>hooks[id]=fn,defineJob:(id,j)=>jobs[id]=j,bus:{on:()=>{}},store:{get:()=>({session})},
 requirementsModel:{currentRequirementsApproval:s=>s.ready,currentCasesApproval:s=>s.ready,latestCaseVersion:s=>s.requirements.cases.versions.at(-1)},
 lifecycle:{artifact:(s,id)=>s.artifacts.find(a=>a.id===id),upsertArtifact:(s,p)=>{let a=s.artifacts.find(a=>a.id===p.id);if(a)Object.assign(a,p);else s.artifacts.push(a=clone(p));return a;},setMilestone:(s,stage,id,value)=>{(s.milestones[stage]||(s.milestones[stage]={}))[id]=value;},startSession:()=>{},endSession:()=>{},updateSession:()=>{}},accessKit:{limits:s=>s.design.aiLimits||{}}};
 const sandbox={window:{AIAE:A},console,Date,encodeURIComponent};
 for(const file of ['data/data-design.js','data/design.js','data/prototype-screens.js'])vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/js',file),'utf8'),sandbox);
 // Approval plumbing is independently covered by Data tests. These stubs isolate Design prerequisites.
 for(const key of ['currentMappingApproval','currentFlowApproval','currentModelApproval'])A.dataDesignModel[key]=s=>s.ready;
 function project(market='JP'){return {id:'saved',market,workspaceId:'workspace',ready:true,approvers:{designReviewers:['reviewer']},artifacts:[],milestones:{},gates:{data:{status:'approved'},design:{status:'ready'}},design:{versions:[],comments:[]},requirements:{version:3,items:[{id:'REQ-01',title:'Capture',status:'confirmed'}],approvals:{3:{by:'owner'}},cases:{versions:[{number:4,groups:[{reqId:'REQ-01',scenarios:[{cases:[{testId:'TC-REAL',applicability:'included'}]}]}]}]}},data:{mapping:{currentId:7,versions:[{id:7,maps:[{id:'MAP-REAL',from:'source.email',to:'lead.email',contract:{conversion:'unchanged'}}],exclusions:{'source.extra':{reason:'Excluded'}},rules:{'consent.email':{reason:'No output'}}}],reviews:[{version:7,by:'owner'}]},flowContracts:{currentId:8,versions:[{id:8,stages:[{id:'STEP-REAL',title:'Hold',mode:'hold',dependsOn:[]}]}],reviews:[{version:8,by:'owner'}]},modelContracts:{currentId:9,versions:[{id:9,fields:{'lead.email':{decision:'included'}},relations:{},protection:{private:{reviewed:true}}}],reviews:[{version:9,by:'owner'}]}}};}
 function link(s){const D=A.design;return D.saveCoverage(s,{req:'REQ-01',part:'ingest',screen:'signup',testIds:['TC-REAL'],reason:'Maps the supplied field to the sign-up screen and its approved capture case.'},D.options(s));}
 function reviewed(s){const D=A.design;assert.equal(D.prepare(s).ok,true);assert.equal(link(s).ok,true);s.design.aiLimits={tokensPerDay:2000,costCeilingPerDay:50,timeoutSec:30,maxRetries:2,failurePolicy:'Hold; no output; bounded retry.',modelContractRef:'Mock-only approved interface fixture',connectionMode:'mock'};for(const k of ['system','ai','prototype']){const r=D.review(s,k,D.latest(s),D.options(s));assert.equal(r.ok,true,r.reason);}}
 return {A,D:A.design,jobs,hooks,session,project,link,reviewed};
}
test('production Data shapes retain lineage and all prototype/region content for Japan and India',()=>{const h=harness();for(const market of ['JP','IN']){const s=h.project(market);assert.equal(h.D.prepare(s).ok,true);const v=h.D.current(s);assert.equal(v.inputBasis.mappingVersion,7);assert.equal(v.inputBasis.flowVersion,8);assert.equal(v.inputBasis.erVersion,9);assert.equal(v.content.lineage.mapping.maps[0].id,'MAP-REAL');assert.ok(v.content.lineage.mapping.rules['consent.email']);assert.equal(v.content.lineage.er.fields['lead.email'].decision,'included');assert.ok(v.content.prototype.screens.length>=9);assert.ok(v.content.region.includes(market==='JP'?'Japan':'India'));}});
test('Architecture can be prepared before Business flow and retains its input versions after flow approval',()=>{
 const h=harness(),s=h.project();
 s.gates.data.status='not-ready';
 h.A.dataDesignModel.currentFlowApproval=()=>false;
 const prepared=h.D.prepare(s);
 assert.equal(prepared.ok,true);
 assert.equal(prepared.version.inputBasis.flowVersion,null);
 assert.equal(prepared.version.content.lineage.flow,null);
 s.gates.data.status='approved';
 h.A.dataDesignModel.currentFlowApproval=()=>true;
 assert.equal(h.D.prepare(s).version.id,prepared.version.id);
});
test('prepare jobs run only for approved saved inputs and checkpoints never forge history',()=>{const h=harness(),s=h.project();s.ready=false;assert.equal(h.jobs['design.architecture'].canStart(s),false);assert.equal(h.D.prepare(s).ok,false);s.ready=true;assert.equal(h.jobs['design.architecture'].canStart(s),true);h.jobs['design.architecture'].onStep(s,{},0);h.jobs['design.architecture'].complete(s);assert.ok(h.D.current(s));const before=JSON.stringify(s);h.hooks['design.done'](s,h.A.content(s,'design'));assert.equal(JSON.stringify(s),before);h.A.preview=true;assert.equal(h.jobs['design.prototype'].canStart(s),false);});
test('coverage rejects invented IDs, records actual cases immutably, and rejects stale save',()=>{const h=harness(),s=h.project(),D=h.D;D.prepare(s);const first=JSON.stringify(D.current(s)),stale=D.options(s);assert.equal(D.reasons(s).length,1);assert.equal(D.saveCoverage(s,{req:'REQ-01',part:'fake',screen:'signup',testIds:['fake'],reason:'invented'},stale).ok,false);assert.equal(h.link(s).ok,true);assert.equal(JSON.stringify(s.design.contracts.versions[0]),first);assert.equal(D.coverage(s)[0].covered,true);assert.equal(D.saveCoverage(s,{req:'REQ-01'},stale).ok,false);s.requirements.items.push({id:'REQ-NEW',title:'New'});assert.equal(D.coverage(s).find(r=>r.req==='REQ-NEW').covered,false);});
test('named actual reviewer signs separately; unknown, forged and duplicate decisions reject',()=>{const h=harness(),s=h.project(),D=h.D;D.prepare(s);h.link(s);h.session.userId='editor';assert.equal(D.review(s,'system',1,D.options(s)).ok,false);const forged=D.options(s);forged.by='reviewer';assert.equal(D.review(s,'system',1,forged).ok,false);h.session.userId='reviewer';h.reviewed(s);assert.notEqual(s.gates.design.status,'approved');assert.equal(D.finish(s,D.options(s)).ok,true);assert.equal(D.currentSignoff(s),true);assert.equal(s.gates.design.approvedBy,'reviewer');assert.equal(D.finish(s,D.options(s)).ok,false);assert.equal(D.review(s,'system',1,D.options(s)).ok,false);});
test('input/owner changes invalidate review; refresh and reopen preserve previous versions',()=>{const h=harness(),s=h.project(),D=h.D;h.reviewed(s);D.finish(s,D.options(s));const before=JSON.stringify(s.design.contracts.versions);s.data.mapping.reviews[0].at=123;assert.equal(D.currentSignoff(s),false);assert.equal(D.review(s,'system',1,D.options(s)).ok,false);assert.equal(D.prepare(s).ok,true);assert.ok(JSON.stringify(s.design.contracts.versions).startsWith(before.slice(0,-1)));assert.equal(D.currentReview(s,'system'),false);const v=JSON.stringify(D.current(s));assert.equal(D.reopen(s,D.options(s)).ok,true);assert.equal(JSON.stringify(s.design.contracts.versions.at(-2)),v);});
test('AI route checks distinguish mock, untested and connected and bind settings to review',()=>{const h=harness(),s=h.project(),D=h.D;h.reviewed(s);assert.equal(D.currentReview(s,'ai'),true);s.design.aiLimits.maxRetries=Infinity;assert.equal(D.currentReview(s,'ai'),false);assert.equal(D.validateAILimits(s.design.aiLimits).valid,false);s.design.aiLimits.maxRetries=1.5;assert.equal(D.validateAILimits(s.design.aiLimits).valid,false);s.design.aiLimits.maxRetries=2;s.design.aiLimits.connectionMode='connected';assert.equal(D.validateAILimits(s.design.aiLimits).valid,false);for(const k of ['consumerRef','certificateRef','credentialRef','accessEvidenceRef'])s.design.aiLimits[k]='approved reference';assert.equal(D.validateAILimits(s.design.aiLimits).valid,true);});
test('prototype revisions preserve architecture approval; unresolved architecture comments block it',()=>{const h=harness(),s=h.project(),D=h.D;h.reviewed(s);D.finish(s,D.options(s));const old=JSON.stringify(D.versions(s)[0]);D.addVersion(s,h.A.content(s,'design'),{v:2,title:'Scoped change',features:['custom']},Date.now());assert.equal(D.currentSignoff(s),true);assert.equal(JSON.stringify(D.versions(s)[0]),old);assert.equal(D.review(s,'prototype',1,D.options(s)).ok,false);s.design.comments.push({text:'Needs revision',resolved:false});assert.equal(D.finish(s,D.options(s)).ok,false);});

test('demo identity cannot substitute for the configured reviewer; missing options reject safely',()=>{const h=harness(),s=h.project(),D=h.D;h.reviewed(s);h.A.model={isDemoUser:id=>id==='editor'};h.session.userId='editor';assert.equal(D.review(s,'system',1,D.options(s)).ok,false);assert.equal(D.finish(s,D.options(s)).ok,false);assert.doesNotThrow(()=>assert.equal(D.finish(s).ok,false));assert.doesNotThrow(()=>assert.equal(D.review(s,'system',1).ok,false));h.session.userId='reviewer';assert.equal(D.finish(s,D.options(s)).ok,true);assert.equal(D.currentSignoff(s),true);s.design.contracts.reviews[0].by='editor';assert.equal(D.currentReview(s,'system'),false);assert.equal(D.currentSignoff(s),false);});

test('Design uses the stage assignment instead of the legacy role default', () => {
  const h = harness(), sys = h.project();
  sys.stageApprovers = {design: 'replacement', plan: 'reviewer'};
  h.session.userId = 'replacement';
  h.reviewed(sys);
  h.session.userId = 'reviewer';
  assert.equal(h.D.finish(sys, h.D.options(sys)).ok, false);
  h.session.userId = 'replacement';
  assert.equal(h.D.finish(sys, h.D.options(sys)).ok, true);
  assert.equal(h.D.currentSignoff(sys), true);
  sys.stageApprovers.design = 'reviewer';
  assert.equal(h.D.currentSignoff(sys), false);
});


test('architecture approval precedes test cases and has no case-approval dependency',()=>{const h=harness(),sys=h.project();h.A.requirementsModel.currentCasesApproval=()=>{throw Error('Architecture must not wait for Test Cases');};h.A.requirementsModel.latestCaseVersion=()=>null;assert.equal(h.D.prepare(sys).ok,true);assert.equal(h.D.saveCoverage(sys,{req:'REQ-01',part:'ingest',screen:'signup',testIds:[],reason:'Capture is implemented by the intake component.'},h.D.options(sys)).ok,true);sys.design.aiLimits={tokensPerDay:2000,costCeilingPerDay:50,timeoutSec:30,maxRetries:2,failurePolicy:'Hold on failure',modelContractRef:'Mock-only interface',connectionMode:'mock'};for(const kind of ['system','ai'])assert.equal(h.D.review(sys,kind,1,h.D.options(sys)).ok,true);assert.equal(h.D.finish(sys,h.D.options(sys)).ok,true);});


test('open prototype policy accepts an unassigned reviewer and retains sign-off when the signed-in user changes',()=>{const h=harness(),s=h.project();h.A.prototypeApprovalsOpen=true;h.session.userId='editor';h.reviewed(s);assert.equal(h.D.finish(s,h.D.options(s)).ok,true);assert.equal(s.design.signoff.by,'editor');h.session.userId='replacement';assert.equal(h.D.currentSignoff(s),true);s.ready=false;assert.equal(h.D.currentSignoff(s),true);h.D.current(s).content.parts.ingest.what='Changed reviewed content';assert.equal(h.D.currentSignoff(s),false);});

test('prototype Solution Design approves the whole current draft without fabricating component reviews',()=>{
 const h=harness(),s=h.project();h.A.prototypeApprovalsOpen=true;h.session.userId='editor';assert.equal(h.D.prepare(s).ok,true);const before=JSON.stringify(h.D.current(s)),reviews=JSON.stringify(s.design.contracts.reviews);assert.equal(h.D.finish(s,h.D.options(s)).ok,true);assert.equal(h.D.currentSignoff(s),true);assert.equal(s.design.signoff.policy,'prototype');assert.equal(s.design.signoff.reviewedOutputs.length,0);assert.equal(JSON.stringify(s.design.contracts.reviews),reviews);assert.equal(JSON.stringify(h.D.current(s)),before);h.A.prototypeApprovalsOpen=false;assert.equal(h.D.currentSignoff(s),false);h.A.prototypeApprovalsOpen=true;s.ready=false;assert.equal(h.D.currentSignoff(s),true);
});
