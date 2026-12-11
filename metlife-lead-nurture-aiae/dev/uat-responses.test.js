const test=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const {spawnSync}=require('node:child_process');
const fs=require('node:fs');
const vm=require('node:vm');

test('UAT upload respects the open prototype policy and screen access',()=>{
  const user={id:'project-user'},member={userId:user.id,screenRoles:['technicalOwner']};
  const app={util:{},preview:false,prototypeApprovalsOpen:true,person:id=>id===user.id?user:null,
    stage:()=>({key:'test'}),workspaceAccess:{canView:()=>true,members:()=>[member]}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/js/data/uat-responses.js'),'utf8'),{window:{AIAE:app}});
  const ctx={session:{signedIn:true},sys:{approvers:{businessOwner:'other-user'}},ws:{id:'workspace'},user};
  assert.equal(app.uatResponses.canWrite(ctx),true,'a signed-in prototype user can upload');
  assert.equal(app.uatResponses.canWrite({...ctx,session:{signedIn:false}}),false);
  app.preview=true;assert.equal(app.uatResponses.canWrite(ctx),false);app.preview=false;
  app.workspaceAccess.canView=()=>false;assert.equal(app.uatResponses.canWrite(ctx),false);
  app.workspaceAccess.canView=()=>true;app.prototypeApprovalsOpen=false;
  assert.equal(app.uatResponses.canWrite(ctx),false);
  ctx.sys.approvers.businessOwner=user.id;assert.equal(app.uatResponses.canWrite(ctx),true);
});

for(const width of [1440,390])test(`signed-in prototype users can upload UAT and file a linked lifecycle draft (${width}px)`,()=>{
  const expression=`(async()=>{
    const app=AIAE, before=app.ctx(), M=app.uatResponses;
    const wait=async(predicate)=>{for(let i=0;i<100;i++){if(predicate())return true;await new Promise(r=>setTimeout(r,30));}return false;};
    const tab=[...document.querySelectorAll('[role=tab]')].find(el=>el.textContent.trim()==='UAT responses');
    const uatTab=tab?.getAttribute('aria-selected')==='true';
    app.preview=false;app.jobs.stopTimers();
    const sys=before.sys, version=app.requirementsModel.ensureVersion(sys).number;
    // Reproduce a signed-in project user who is not a business/product owner.
    sys.approvers.businessOwner='p-mika';sys.approvers.productOwner='p-mika';sys.productOwnerId='p-mika';
    before.session.p_wsMembers={...before.session.p_wsMembers,[before.ws.id]:app.workspaceAccess.members(before.session,before.ws).map(member=>member.userId===before.user.id?{...member,roles:['designReviewer'],screenRoles:['technicalOwner']}:member)};
    const final={buildId:'uat-build-1',finishedAt:Date.now()-86400000};
    const cases=[{testCase:'TC-UAT-1',requirement:'REQ-01',scenario:'Repeat lead submission',expected:'Keep one lead.'},{testCase:'TC-UAT-2',requirement:'REQ-01',scenario:'Valid enquiry',expected:'Save the enquiry.'}];
    sys.handover={approval:{at:Date.now(),basis:JSON.stringify({pack:{businessUat:cases},final})}};
    // This fixture has a handover snapshot but no executable candidate to review.
    const currentApproval=app.workflow.currentHandoverApproval;
    app.workflow.currentHandoverApproval=project=>project.id===sys.id&&project.gates.golive.status==='approved'||currentApproval(project);
    app.model.refreshGates(sys);
    sys.gates.requirements.status='approved';sys.gates.golive.status='approved';
    app.model.refreshGates(sys);
    app.rerender();
    if(!document.querySelector('#uat-response-file'))return {uploadVisible:false};
    const gates=JSON.stringify(sys.gates);
    const setFile=(name,content)=>{
      const transfer=new DataTransfer();transfer.items.add(new File([content],name));
      document.querySelector('#uat-response-file').files=transfer.files;
      document.querySelector('[data-form=uat-response-upload]').requestSubmit();
    };
    setFile('different-project.csv','testCase,result\\nTC-MISSING,Passed');
    const invalid=await wait(()=>document.querySelector('[data-uat-error]').textContent.includes('Row 2'));
    const invalidRejected=invalid&&M.reports(sys).length===0;
    const csv='testCase,result,actual,tester,testedAt,notes\\nTC-UAT-1,Fail,Two leads were saved,Business tester,2026-12-11,Check repeated submission.\\nTC-UAT-2,Passed,Enquiry saved,Business tester,2026-12-11,';
    setFile('business-results.csv',csv);
    const uploaded=await wait(()=>document.querySelector('.uat-response-table tbody')?.textContent.includes('Two leads were saved'));
    const report=M.reports(sys)[0];
    const uploadKeptApprovals=JSON.stringify(sys.gates)===gates&&app.requirementsModel.ensureVersion(sys).number===version;
    const recorded=report.entries.length===2&&report.entries[0].result==='Failed'&&report.entries[1].result==='Passed'&&report.by==='u-aiko'&&report.entries[0].tester==='Business tester';
    const workbook=XLSX.utils.book_new();XLSX.utils.book_append_sheet(workbook,XLSX.utils.aoa_to_sheet([['Test Case ID','Result','Notes'],['TC-UAT-1','Blocked','Test account unavailable.']]),'Business UAT');
    const xlsx=await M.read(new File([XLSX.write(workbook,{type:'array',bookType:'xlsx'})],'retest.xlsx'));
    const excel=M.parse(xlsx,cases)[0].result==='Blocked';
    document.querySelector('[data-action=uat-response-follow-up][data-case=TC-UAT-1]').click();
    const dialog=document.querySelector('dialog[open]');
    const defaultsToBug=dialog.querySelector('[name=kind]').value==='bug';
    dialog.querySelector('[name=request]').value='Prevent duplicate leads on repeated form submissions.';
    dialog.querySelector('[name=expected]').value='A repeated submission keeps a single lead.';
    dialog.querySelector('[data-value=primary]').click();
    const linked=await wait(()=>document.querySelector('.uat-response-table a[href*="requirements.html"]'));
    const follow=report.requests['TC-UAT-1'], item=follow&&app.requirementsModel.findItem(sys,follow.requirementId);
    const draft=follow.type==='bug'&&follow.requirementsVersion===version+1&&item.uatOrigin.reportId===report.id&&item.uatOrigin.caseId==='TC-UAT-1'&&item.dependencies.includes('REQ-01')&&item.status==='drafted'&&sys.gates.requirements.status!=='approved';
    const current=app.ctx(), duplicate=M.start(current,report.id,'TC-UAT-1','bug','Again','Do not duplicate');
    const reporterKept=JSON.stringify(JSON.parse(localStorage.getItem(app.store.key)).systems[sys.id].uatResponses)===JSON.stringify(M.reports(sys));
    const signedOutDenied=!M.canWrite({...current,session:{...current.session,signedIn:false}});
    const screenDenied=!M.canWrite({...current,session:{...current.session,p_wsRoleScreens:{...current.session.p_wsRoleScreens,[current.ws.id]:{technicalOwner:['test.final']}}}});
    app.preview=true;const previewDenied=!M.canWrite(current);app.preview=false;
    app.prototypeApprovalsOpen=false;
    const strictRoleDenied=!M.canWrite(current);
    const strictOwnerAllowed=M.canWrite({...current,sys:{...sys,approvers:{...sys.approvers,businessOwner:current.user.id}}});
    app.prototypeApprovalsOpen=true;
    const oldPackKept=JSON.parse(sys.handover.approval.basis).pack.businessUat.length===2;
    const noDuplicate=duplicate===follow&&app.requirementsModel.ensureVersion(sys).number===version+1;
    const change=M.start(current,report.id,'TC-UAT-2','change','Show the enquiry reference after saving.','The confirmation displays the reference.');
    const changeDraft=change.type==='change'&&change.requirementsVersion===version+2&&app.requirementsModel.findItem(sys,change.requirementId).uatOrigin.type==='change';
    return {uatTab,invalidRejected,uploaded,uploadKeptApprovals,recorded,excel,defaultsToBug,linked,draft,reporterKept,signedOutDenied,screenDenied,previewDenied,strictRoleDenied,strictOwnerAllowed,oldPackKept,noDuplicate,changeDraft};
  })()`;
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(width===1440?14981:14982),'--width',String(width),'--wait','750','--eval',expression,
    'test.html?sys=jp-newsletter&view=uat-responses&at=test.evidence&u=1&coach=0'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:8e6});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const [report]=JSON.parse(run.stdout);
  assert.deepEqual(report.errors,[]);
  assert.equal(report.overflowX,false);
  assert.equal(report.eval?.evalError,undefined,JSON.stringify(report.eval));
  for(const [key,value] of Object.entries(report.eval))assert.equal(value,true,key);
});
