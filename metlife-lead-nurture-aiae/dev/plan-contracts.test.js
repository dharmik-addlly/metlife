const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
function setup(){const libraries={},jobs={},session={userId:'reviewer'},A={util:{clone:x=>JSON.parse(JSON.stringify(x))},defineContent:(id,key,value)=>{libraries[id]=value;},defineStageInit(){},defineStageView(){},onCheckpoint(){},defineJob:(id,value)=>jobs[id]=value,content:()=>({tasks:[{id:'A',title:'Capture',reqs:['R'],owner:{id:'coding'},estimate:'2 h',deps:[]},{id:'B',title:'Check',reqs:['R'],owner:{id:'review'},estimate:'1 h',deps:['A']}]}),store:{get:()=>({session})},person:id=>['reviewer','other'].includes(id)?{id}:null,syntheticData:{current:s=>s.dataset,currentApproval:s=>s.datasetReady},design:{current:s=>({id:s.design.version}),currentSignoff:s=>s.design.ready,latest:()=>1},requirementsModel:{currentCasesApproval:s=>s.casesReady,latestCaseVersion:s=>s.requirements.cases},lifecycle:{setMilestone(){},artifact:()=>null,upsertArtifact(){}},GATE_ORDER:['plan','budget'],model:{approve:(s,k,o)=>{s.gates.plan.status='approved';return {ok:true,approved:true};}}};vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/js/data/plan.js'),'utf8'),{window:{AIAE:A},Date,Number,JSON});A.lifecycle.approve=A.model.approve;const sys={id:'one',dataset:{id:1},datasetReady:true,design:{version:1,ready:true,signoff:{version:1}},casesReady:true,requirements:{items:[{id:'R'}],cases:{groups:[{reqId:'R',scenarios:[{cases:[{testId:'TC',applicability:'included'}]}]}]}},approvers:{designReviewers:['reviewer']},gates:{plan:{status:'ready'},budget:{status:'approved'}},plan:{}};const M=A.planModel,patch=(files=['src/a.js'],deps=[])=>({owner:'coding',estimate:2,deps,files,baseline:'New files in isolated fixture',interfaces:'Mock contract v1',outputs:'Validated capture module',checks:'Contract and invalid-input checks',reviews:'Code reviewer before integration',testIds:['TC']});return {A,M,sys,jobs,session,patch,libraries};}
test('Plan requires current saved Design and cases; preparation preserves cases and snapshots',()=>{const h=setup();h.sys.design.ready=false;assert.equal(h.M.prepare(h.sys).ok,false);h.sys.design.ready=true;const before=JSON.stringify(h.sys.requirements.cases);assert.equal(h.M.prepare(h.sys).ok,true);const first=JSON.stringify(h.M.current(h.sys));h.M.save(h.sys,'A',h.patch(),h.M.options(h.sys));assert.equal(JSON.stringify(h.sys.plan.versions[0]),first);assert.equal(JSON.stringify(h.sys.requirements.cases),before);assert.equal(h.sys.gates.budget.status,'invalidated');});
test('missing task contracts block approval and arbitrary paths/cases cannot release it',()=>{const h=setup();h.M.prepare(h.sys);assert.ok(h.M.reasons(h.sys).length);assert.equal(h.M.finish(h.sys,h.M.options(h.sys)).ok,false);assert.equal(h.M.save(h.sys,'A',h.patch(['../secret']),h.M.options(h.sys)).ok,false);const p=h.patch();p.testIds=['invented'];h.M.save(h.sys,'A',p,h.M.options(h.sys));assert.ok(h.M.reasons(h.sys).some(s=>s.includes('approved cases')));});
test('shared files must be serialized; cycles and unknown dependencies hold release',()=>{const h=setup();h.M.prepare(h.sys);h.M.save(h.sys,'A',h.patch(),h.M.options(h.sys));h.M.save(h.sys,'B',h.patch(),h.M.options(h.sys));assert.ok(h.M.reasons(h.sys).some(s=>s.includes('shared files')));h.M.save(h.sys,'B',h.patch(['src/a.js'],['A']),h.M.options(h.sys));assert.equal(h.M.reasons(h.sys).length,0);h.M.save(h.sys,'A',h.patch(['src/a.js'],['B']),h.M.options(h.sys));assert.ok(h.M.reasons(h.sys).some(s=>s.includes('cyclic')));});
test('actual reviewer approves exact version; forged, stale, duplicate and preview decisions reject',()=>{const h=setup();h.M.prepare(h.sys);for(const [id,deps] of [['A',[]],['B',['A']]])assert.equal(h.M.save(h.sys,id,h.patch(['src/a.js'],deps),h.M.options(h.sys)).ok,true);const old=h.M.options(h.sys);h.session.userId='other';assert.equal(h.M.finish(h.sys,old).ok,false);h.session.userId='reviewer';assert.equal(h.M.finish(h.sys,old).ok,true);assert.equal(h.M.currentApproval(h.sys),true);assert.equal(h.M.finish(h.sys,old).ok,false);h.sys.design.version++;assert.equal(h.M.currentApproval(h.sys),false);assert.equal(h.M.finish(h.sys,old).ok,false);h.A.preview=true;assert.equal(h.M.prepare(h.sys).ok,false);});
test('Plan jobs bind input identity and reject missing approvals',()=>{const h=setup(),job=h.jobs['plan.planning'];assert.equal(job.canStart(h.sys),true);const before=job.signature(h.sys);h.sys.design.version++;assert.notEqual(job.signature(h.sys),before);h.sys.casesReady=false;assert.equal(job.canStart(h.sys),false);job.complete(h.sys);assert.equal(h.M.current(h.sys),null);});

test('Plan can have a different reviewer from Design', () => {
  const h = setup();
  h.sys.stageApprovers = {design: 'reviewer', plan: 'other'};
  h.M.prepare(h.sys);
  assert.equal(h.M.save(h.sys, 'A', h.patch(), h.M.options(h.sys)).ok, false);
  h.session.userId = 'other';
  for (const [id, deps] of [['A', []], ['B', ['A']]]) {
    assert.equal(h.M.save(h.sys, id, h.patch(['src/a.js'], deps), h.M.options(h.sys)).ok, true);
  }
  assert.equal(h.M.finish(h.sys, h.M.options(h.sys)).approved, true);
  assert.equal(h.M.currentApproval(h.sys), true);
});

test('planning waits for approved ER-based test data and becomes stale when the dataset changes',()=>{const h=setup();h.sys.datasetReady=false;assert.equal(h.M.ready(h.sys),false);assert.equal(h.M.prepare(h.sys).ok,false);h.sys.datasetReady=true;assert.equal(h.M.prepare(h.sys).ok,true);const basis=h.M.options(h.sys).basis;h.sys.dataset.id++;assert.notEqual(h.M.options(h.sys).basis,basis);});

test('open prototype policy allows an unassigned user to approve a complete Plan',()=>{const h=setup();h.A.prototypeApprovalsOpen=true;h.M.prepare(h.sys);for(const [id,deps] of [['A',[]],['B',['A']]])assert.equal(h.M.save(h.sys,id,h.patch(['src/a.js'],deps),h.M.options(h.sys)).ok,true);h.session.userId='other';assert.equal(h.M.finish(h.sys,h.M.options(h.sys)).ok,true);assert.equal(h.sys.plan.approval.by,'other');h.session.userId='reviewer';assert.equal(h.M.currentApproval(h.sys),true);});


test('authentication produces separate registration, sign-in, sign-out and reset tasks linked to its real requirement ID',()=>{
 const h=setup();h.sys.requirements.items.push({id:'REQ-09',flowStage:'authentication'});assert.equal(h.M.prepare(h.sys).ok,true);
 const tasks=h.M.current(h.sys).tasks.filter(t=>t.reqs.includes('REQ-09'));
 assert.equal(tasks.length,4);assert.ok(tasks.some(t=>/registration/.test(t.title)));assert.ok(tasks.some(t=>/sign-in/.test(t.title)));assert.ok(tasks.some(t=>/sign-out/.test(t.title)));assert.ok(tasks.some(t=>/password reset/.test(t.title)));
 assert.ok(tasks.every(t=>t.phase===2&&t.contract.files.length===0&&t.contract.testIds.length===0));
 assert.deepEqual(Array.from(tasks.find(t=>/sign-out/.test(t.title)).deps),['T-AUTH-02']);
 h.M.prepare(h.sys);assert.equal(h.M.current(h.sys).tasks.filter(t=>t.reqs.includes('REQ-09')).length,4);
});

test('prototype Plan approval preserves incomplete task contracts and exact-version checks',()=>{
 const h=setup();h.A.prototypeApprovalsOpen=true;h.M.prepare(h.sys);const before=JSON.stringify(h.M.current(h.sys));h.session.userId='other';assert.equal(h.M.finish(h.sys,h.M.options(h.sys)).ok,true);assert.equal(h.M.currentApproval(h.sys),true);assert.equal(JSON.stringify(h.M.current(h.sys)),before);h.A.prototypeApprovalsOpen=false;assert.equal(h.M.currentApproval(h.sys),false);h.A.prototypeApprovalsOpen=true;h.sys.dataset.id++;assert.equal(h.M.currentApproval(h.sys),false);
});


test('implementation briefs explain each reference task with concrete steps, libraries, outputs and acceptance',()=>{
 const h=setup();
 for(const [market,key]of [['JP','jp-newsletter'],['IN','in-common']]){
  h.sys.market=market;const content=h.libraries[key];
  for(const task of content.tasks){const d=h.M.taskDetails(h.sys,task);assert.equal(d.revision,1);assert.ok(d.scope.length>70,task.id);assert.ok(d.steps.length>=4,task.id);assert.ok(d.steps.every(s=>s.length>35));assert.ok(d.libraries.length);assert.ok(d.libraries.every(l=>l.name&&l.purpose.length>35&&l.source));assert.ok(d.outputs.length>=2);assert.ok(d.acceptance.length>=2);assert.ok(d.codeAreas.length);}
 }
 h.sys.market='JP';const jp=h.libraries['jp-newsletter'].tasks;
 assert.match(h.M.taskDetails(h.sys,jp.find(t=>t.id==='T-06')).steps.join(' '),/LangGraph/);
 assert.match(h.M.taskDetails(h.sys,jp.find(t=>t.id==='T-08')).steps.join(' '),/Never train.*recalculate/);
 assert.doesNotMatch(h.M.taskDetails(h.sys,jp.find(t=>t.id==='T-02')).scope,/500/);
});
test('enriching an older signed plan creates one new draft and preserves edits, contracts, prior snapshot and approval',()=>{
 const h=setup();h.A.prototypeApprovalsOpen=true;h.M.prepare(h.sys);const old=h.M.current(h.sys);
 old.tasks.forEach(t=>delete t.implementation);old.tasks[0].description='Preserve the reviewer-defined intake boundary.';old.tasks[0].contract.outputs='Keep this recorded custom output.';
 assert.equal(h.M.finish(h.sys,h.M.options(h.sys)).ok,true);const snapshot=JSON.stringify(old),decision=JSON.stringify(h.sys.plan.approval);
 assert.equal(h.M.prepare(h.sys).ok,true);const next=h.M.current(h.sys);assert.equal(next.id,2);assert.equal(JSON.stringify(h.sys.plan.versions[0]),snapshot);assert.equal(JSON.stringify(h.sys.plan.approvalHistory[0]),decision);assert.equal(next.tasks[0].description,old.tasks[0].description);assert.equal(next.tasks[0].contract.outputs,old.tasks[0].contract.outputs);assert.equal(h.M.hasTaskDetails(next),true);assert.equal(h.M.currentApproval(h.sys),false);
 h.M.prepare(h.sys);assert.equal(h.sys.plan.versions.length,2);assert.equal(h.M.finish(h.sys,h.M.options(h.sys)).ok,true);
});
