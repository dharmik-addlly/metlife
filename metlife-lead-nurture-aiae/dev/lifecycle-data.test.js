const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const clone=value=>value===undefined?undefined:JSON.parse(JSON.stringify(value));
function setup(){
  const session={userId:'owner'},people={owner:{roles:{ws:['editor']}},qa:{roles:{ws:['editor']}},viewer:{roles:{ws:['viewer']}}};
  const sys={build:{},id:'one',name:'Capture',workspaceId:'ws',archReady:true,casesReady:true,erReady:true,stageApprovers:{prototype:'owner',synthetic:'qa',golive:'owner'},approvers:{},gates:{preview:{status:'ready'},synthetic:{status:'locked'},plan:{status:'locked'},golive:{status:'locked'},uatRelease:{status:'locked'}},requirements:{items:[{id:'R1'}]},design:{contracts:{id:1},signoff:{version:1},versions:[{v:1,features:['preserve-me'],inputBasis:{old:true}}]},test:{final:{status:'idle'},evidence:{status:'idle'}}};
  sys.er={id:1,basis:'er-1',fields:{'auth.id':{ref:'auth.id',decision:'include',type:'integer',key:'pk',nullable:'no'},'auth.email':{ref:'auth.email',decision:'include',type:'email',unique:'yes',nullable:'no'},'lead.id':{ref:'lead.id',decision:'include',type:'integer',key:'pk',nullable:'no'},'lead.owner_id':{ref:'lead.owner_id',decision:'include',type:'integer',key:'fk',references:'auth.id',nullable:'no'},'lead.name':{ref:'lead.name',decision:'include',type:'varchar(30)',nullable:'no'},'lead.active':{ref:'lead.active',decision:'include',type:'boolean',nullable:'no'},'lead.created_at':{ref:'lead.created_at',decision:'include',type:'date',nullable:'no'}},relations:{owner:{from:'lead.owner_id',to:'auth.id',cardinality:'many-one'}}};
  const cases={number:1,groups:[{reqId:'R1',scenarios:[{title:'Capture',cases:[{testId:'TC1',preconditions:'Signed in',steps:['Enter lead','Submit'],inputs:'Example',expected:'Lead saved',applicability:'applicable'}]}]}]};
  const A={util:{clone},person:id=>people[id],store:{get:()=>({session})},content:()=>({prototype:{versions:sys.design.versions}}),dataDesignModel:{modelVersion:s=>s.er,currentModelApproval:s=>s.erReady,lib:()=>({entities:[{id:'auth',title:'Authentication'},{id:'lead',title:'Leads'}]})},design:{current:s=>s.design.contracts,currentSignoff:s=>s.archReady,latest:s=>s.design.versions.at(-1).v,version:(s,id)=>s.design.versions.find(v=>v.v===id),addVersion:(s,c,v)=>s.design.versions.push(clone(v))},requirementsModel:{currentCasesApproval:s=>s.casesReady,latestCaseVersion:()=>cases},planModel:{current:()=>({id:1})},buildModel:{current:()=>({id:'candidate'}),canRelease:s=>!!s.executionReady},testLib:{finalDone:s=>s.test.final.status==='passed'},lifecycle:{invalidate:(s,gate)=>{s.gates[gate].status='invalidated';s.gates.plan.status='invalidated';}}};
  for(const file of ['synthetic-data','workflow'])vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/js/data/'+file+'.js'),'utf8'),{window:{AIAE:A},Date,JSON,Number,Set});
  function dataset(){
    assert.equal(A.syntheticData.generate(sys).ok,true);
    assert.equal(A.syntheticData.validate(sys).ok,true);
    session.userId='qa';
    assert.equal(A.syntheticData.approve(sys,'qa').ok,true);
    session.userId='owner';
  }
  function prototype(){dataset();assert.equal(A.workflow.preparePrototype(sys).ok,true);assert.equal(A.workflow.approvePrototype(sys,'owner').ok,true);}
  return {A,sys,session,cases,S:A.syntheticData,W:A.workflow,dataset,prototype};
}
test('ER generation uses editable 50 business / 4 auth defaults, types, keys and foreign keys',()=>{const {S,sys}=setup();assert.equal(S.defaults(sys).lead.rows,50);assert.equal(S.defaults(sys).auth.rows,4);assert.equal(S.generate(sys).ok,true);const v=S.current(sys);assert.equal(v.tables.auth.length,4);assert.equal(v.tables.lead.length,50);assert.equal(S.validate(sys).ok,true);assert.equal(new Set(v.tables.lead.map(r=>r.id)).size,50);assert.ok(v.tables.lead.every(r=>v.tables.auth.some(a=>a.id===r.owner_id)));const config=S.defaults(sys);config.lead.rows=45;config.auth.rows=3;assert.equal(S.generate(sys,config).ok,true);assert.equal(S.current(sys).tables.lead.length,45);assert.equal(S.validate(sys).ok,true);config.lead.rows=4;assert.equal(S.generate(sys,config).ok,false);});
test('missing upstream decisions and preview cannot generate, validate or sign',()=>{const h=setup(),{A,S,W,sys,session}=h;sys.casesReady=false;assert.equal(S.generate(sys).ok,false);sys.casesReady=true;sys.archReady=false;assert.equal(W.preparePrototype(sys).ok,false);sys.archReady=true;assert.equal(W.preparePrototype(sys).ok,false);h.prototype();session.userId='viewer';assert.equal(S.generate(sys).ok,false);session.userId='owner';A.preview=true;assert.equal(S.generate(sys).ok,false);assert.equal(W.approvePrototype(sys,'owner').ok,false);});
test('upload normalizes CSV types, preserves other tables and requires fresh validation',()=>{const {S,sys,session}=setup();S.generate(sys);S.validate(sys);session.userId='qa';assert.equal(S.approve(sys,'qa').ok,true);const old=JSON.stringify(S.current(sys));const rows=S.parseCSV('id,email\r\n1,"first@example.test"\r\n2,"second@example.test"\r\n3,"third@example.test"\r\n4,"fourth@example.test"');assert.equal(S.importRows(sys,rows,'auth').ok,true);assert.equal(typeof S.current(sys).tables.auth[0].id,'number');assert.equal(S.current(sys).tables.lead.length,50);assert.equal(sys.syntheticData.versions.length,2);assert.equal(JSON.stringify(sys.syntheticData.versions[0]),old);assert.equal(S.approve(sys,'qa').ok,false);assert.equal(S.validate(sys).ok,true);assert.equal(S.approve(sys,'qa').ok,true);assert.equal(sys.syntheticData.approvals.length,2);});
test('validation blocks missing tables, unknown fields, wrong types, duplicate keys and broken relationships',()=>{const {S,sys}=setup();S.generate(sys);const v=S.current(sys),tables=clone(v.tables);tables.lead[1].id=tables.lead[0].id;tables.lead[0].owner_id=999;tables.lead[0].active='yes';tables.lead[0].name='';tables.lead[0].invented='x';delete tables.auth;const result=S.validateRows(S.schema(sys),tables,v.config);assert.equal(result.ok,false);for(const match of ['Supply rows','required','Unknown ER column','boolean','Duplicate primary key','no matching'])assert.ok(result.errors.some(e=>e.message.includes(match)),match);assert.equal(S.importRows(sys,{invented:[]}).ok,false);});
test('dataset approval binds actual reviewer, version, content, configuration, ER and test cases',()=>{const {S,sys,session}=setup();S.generate(sys);assert.equal(S.approve(sys,'qa').ok,false);S.validate(sys);assert.equal(S.approve(sys,'qa').ok,false);session.userId='qa';assert.equal(S.approve(sys,'qa').ok,true);assert.equal(S.currentApproval(sys),true);assert.equal(S.approve(sys,'qa').ok,false);S.current(sys).config.lead.small=true;assert.equal(S.currentApproval(sys),false);assert.equal(S.approve(sys,'qa').ok,false);S.current(sys).config.lead.small=false;assert.equal(S.currentApproval(sys),true);sys.stageApprovers.synthetic='owner';assert.equal(S.currentApproval(sys),false);sys.stageApprovers.synthetic='qa';sys.er.id++;assert.equal(S.currentApproval(sys),false);sys.er.id--;sys.casesReady=false;assert.equal(S.currentApproval(sys),false);});
test('prototype preserves existing features; cases and architecture changes require a new reviewed version',()=>{const {W,sys,cases,dataset,prototype}=setup();prototype();assert.ok(sys.design.versions.at(-1).features.includes('preserve-me'));assert.equal(W.currentPrototypeApproval(sys),true);cases.number++;assert.equal(W.currentPrototypeApproval(sys),false);assert.equal(W.preparePrototype(sys).ok,false);dataset();assert.equal(W.preparePrototype(sys).ok,true);assert.equal(sys.design.versions.length,3);assert.equal(sys.interactivePrototype.approvals.length,1);assert.equal(W.approvePrototype(sys,'owner').ok,true);sys.archReady=false;assert.equal(W.currentPrototypeApproval(sys),false);});
test('earlier signed datasets still match their ER and case version after a preview revision',()=>{
 const h=setup();h.prototype();
 const {S,W,sys}=h, dataset=S.current(sys);
 const oldBasis=JSON.stringify({schema:S.schema(sys),prototype:W.prototypeBasis(sys)});
 dataset.basis=oldBasis;
 sys.syntheticData.approval.basis=oldBasis;
 sys.design.versions.at(-1).features.push('another screen');
 assert.equal(S.basisCurrent(sys,dataset),true);
 assert.equal(S.currentApproval(sys),true);
 assert.equal(S.current(sys).basis,oldBasis);
 h.cases.number++;
 assert.equal(S.currentApproval(sys),false);
});
test('CSV quoting, multiline values and malformed input are handled',()=>{const {S}=setup();assert.equal(S.parseCSV('a,b\r\n1,"a,""quoted""\nvalue"')[0].b,'a,"quoted"\nvalue');for(const value of ['a,a\n1,2','a,b\n1','a,b\n1,"unterminated','a,b\n1,"closed"garbage','__proto__,b\nx,y'])assert.throws(()=>S.parseCSV(value));});
function recordSheet(W,sys){
  sys.deliveryFinal={buildId:1,finishedAt:123};
  const report={id:'upload-1',file:'results.csv',delivery:{key:W.deliveryKey(sys.deliveryFinal)},entries:[{id:'TC1',result:'Passed'}]};
  sys.uatResponses=[report];
  return report;
}
test('business sign-off requires the latest completed upload for this delivery',()=>{
  const {W,sys}=setup();
  sys.executionReady=true;sys.gates.uatRelease.status='approved';sys.test.final.status='passed';sys.test.evidence.status='ready';
  const report=recordSheet(W,sys);
  report.sample=true;assert.equal(W.approveHandover(sys,'owner',report.id).ok,false);
  delete report.sample;report.entries[0].result='Not run';assert.equal(W.approveHandover(sys,'owner',report.id).ok,false);
  report.entries[0].result='Passed';assert.equal(W.approveHandover(sys,'owner',report.id).ok,true);
  assert.equal(W.currentHandoverApproval(sys),true);
  sys.uatResponses.push({...report,id:'upload-2'});
  assert.equal(W.currentHandoverApproval(sys),false);
  assert.equal(W.approveHandover(sys,'owner',report.id).ok,false);
  assert.equal(W.approveHandover(sys,'owner','upload-2').ok,true);
  assert.equal(sys.handover.approvals.length,2);
  sys.deliveryFinal.finishedAt++;assert.equal(W.businessReview(sys).ready,false);
});
test('handover requires actual candidate evidence and leaves the template blank',()=>{const {W,sys}=setup();sys.gates.uatRelease.status='approved';sys.test.final.status='passed';sys.test.evidence.status='ready';assert.equal(W.handoverReady(sys),false);sys.executionReady=true;assert.equal(W.handoverReady(sys),true);const pack=W.handover(sys);assert.equal(pack.targetBranch,'development');assert.equal(pack.businessUat[0].expected,'Lead saved');assert.equal(pack.businessUat[0].actual,'');assert.equal(pack.businessUat[0].result,'');assert.equal(W.approveHandover(sys,'owner').ok,false);assert.equal(W.approveHandover(sys,'owner',recordSheet(W,sys).id).ok,true);assert.equal(W.currentHandoverApproval(sys),true);sys.test.evidence.status='stale';assert.equal(W.currentHandoverApproval(sys),false);});

test('pending prototype requests and open screen comments block preview approval while test data stays ready',()=>{const h=setup();h.prototype();h.sys.design.pending={text:'Change the form'};assert.equal(h.W.currentPrototypeApproval(h.sys),false);assert.equal(h.W.approvePrototype(h.sys,'owner').ok,false);assert.equal(h.S.ready(h.sys),true);h.sys.design.pending=null;h.sys.design.comments=[{targetType:'prototype',text:'Missing field',resolved:false}];assert.equal(h.W.approvePrototype(h.sys,'owner').ok,false);h.sys.design.comments[0].resolved=true;assert.equal(h.W.preparePrototype(h.sys).ok,true);assert.equal(h.W.approvePrototype(h.sys,'owner').ok,true);});


test('combined testing reviewer approves handover; legacy assignments and approval history stay intact',()=>{
 const {W,sys,session}=setup();
 sys.stageApprovers.test='qa';sys.executionReady=true;sys.gates.uatRelease.status='approved';sys.test.final.status='passed';sys.test.evidence.status='ready';
 assert.equal(W.approveHandover(sys,'owner').ok,false);
 session.userId='qa';assert.equal(W.approveHandover(sys,'qa',recordSheet(W,sys).id).ok,true);assert.equal(W.currentHandoverApproval(sys),true);
 assert.equal(sys.stageApprovers.golive,'owner');assert.equal(sys.handover.approvals[0].by,'qa');
 sys.stageApprovers.test='owner';assert.equal(W.currentHandoverApproval(sys),false);assert.equal(sys.handover.approvals.length,1);
});


test('open prototype approvals accept unassigned and viewer users while retaining validation, actor and version checks',()=>{
 const h=setup(),{A,W,S,sys,session}=h;A.prototypeApprovalsOpen=true;sys.stageApprovers.prototype='qa';
 assert.equal(S.generate(sys).ok,true);assert.equal(S.approve(sys,'viewer').ok,false);assert.equal(S.validate(sys).ok,true);assert.equal(S.approve(sys,'owner').ok,true);assert.equal(S.currentApproval(sys),true);assert.equal(sys.syntheticData.approval.by,'owner');
 assert.equal(W.preparePrototype(sys).ok,true);assert.equal(W.approvePrototype(sys,'owner').ok,true);
 session.userId='viewer';assert.equal(S.currentApproval(sys),true);assert.equal(W.currentPrototypeApproval(sys),true);
 sys.executionReady=true;sys.gates.uatRelease.status='approved';sys.test.final.status='passed';sys.test.evidence.status='ready';
 assert.equal(W.approveHandover(sys,'owner').ok,false);A.deliveryBuild={current:()=>({id:1})};assert.equal(W.approveHandover(sys,'viewer',recordSheet(W,sys).id).ok,true);assert.equal(W.currentHandoverApproval(sys),true);assert.equal(sys.handover.approval.by,'viewer');
 sys.deliveryFinal.status='running';assert.equal(W.currentHandoverApproval(sys),false);
});
