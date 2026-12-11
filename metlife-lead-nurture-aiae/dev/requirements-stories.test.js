const confirmedClarifications = require('./confirmed-clarifications');
const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
const context='context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0';
const requirements='requirements.html?sys=jp-newsletter&view=review&speed=instant&coach=0';
function browser(expression,pages,port,width=1440){
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','1000','--wait','650','--eval',expression,...pages],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:12e6});
 assert.equal(run.status,0,run.stdout+run.stderr);const rows=JSON.parse(run.stdout);rows.forEach(r=>{assert.deepEqual(r.errors,[]);assert.deepEqual(r.warnings,[]);assert.equal(r.eval.evalError,undefined,JSON.stringify(r.eval));assert.equal(r.overflowX,false);});return rows.map(r=>r.eval);
}
const approveContext=`const A=AIAE,K=A.contextKit;A.preview=false;A.jobs.stopTimers();const s=A.ctx().sys;A.nav.go=()=>{};${confirmedClarifications}K.approveUnderstanding(s,A.content(s,'context'),A.ctx().user.id);A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));A.rerender();document.querySelector('[data-action=ctx-pkg-approve]').click();await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();`;
const waitForRequirements=`for(let i=0;i<100;i++){if(document.querySelector('.req-story-list'))break;await new Promise(r=>setTimeout(r,50));}A.jobs.stopTimers();`;
test('Context approval automatically generates requirement rows without a repository baseline',()=>{
 const rows=browser(`(async()=>{if(AIAE.ctx().pageKey==='context'){${approveContext}return {approved:s.gates.context.status==='approved',baseline:A.ui.baselineVerified(s)};}const A=AIAE,s=A.ctx().sys;${waitForRequirements}const R=A.requirementsModel,v=R.latestVersion(s);const before=JSON.stringify(R.inputBasis(s));s.repo.baselineVersions=[{number:42,details:{baseRef:'another-base'}}];return {generated:s.jobs['requirements.generate'].status==='done',legacy:v.legacy,basis:JSON.stringify(v.basis)===JSON.stringify(R.inputBasis(s)),noBaselineDependency:before===JSON.stringify(R.inputBasis(s)),stage:A.lifecycle.stage(s,'requirements').status,progress:A.lifecycle.stage(s,'requirements').pct,stories:document.querySelectorAll('.req-story-list [data-action=req-select]').length,detail:document.querySelectorAll('.req-story').length,sections:[...document.querySelectorAll('.req-story-section h4')].map(x=>x.textContent),linked:R.active(s).every(it=>it.ownerId&&(it.sourceRefs.length||it.scopeDecision)&&!it.pending),noOldGate:!document.querySelector('main').textContent.includes('Review repository baseline'),baselineOptional:!A.buildModel.executionReasons(s).includes('Verify the current repository baseline first.')};})()`,[context,requirements],9510);
 assert.deepEqual(rows[0],{approved:true,baseline:false});const r=rows[1];for(const key of ['generated','basis','noBaselineDependency','linked','noOldGate','baselineOptional'])assert.equal(r[key],true,key);assert.equal(r.legacy,false);assert.notEqual(r.stage,'locked');assert.ok(r.progress>=20);assert.equal(r.stories,14);assert.equal(r.detail,0);
});
test('story edits and linked requests persist, and unanswered questions do not block prototype approval',()=>{
 const rows=browser(`(async()=>{if(AIAE.ctx().pageKey==='context'){${approveContext}return true;}const A=AIAE,s=A.ctx().sys;${waitForRequirements}
 document.querySelector('[data-action=req-select][data-req=REQ-02]').click();const selected=document.querySelector('.req-story').dataset.req;
 document.querySelector('dialog[open] [data-action=req-edit]').click();await new Promise(r=>setTimeout(r,100));const form=document.querySelector('[data-form=req-save]');form.querySelector('[name=acceptance]').value='A permitted lead can be contacted.\\nA withdrawn consent prevents a message.';form.requestSubmit();await new Promise(r=>setTimeout(r,100));const criteria=document.querySelectorAll('.req-story-criteria li').length;
 const beforePriorityEdit=A.requirementsModel.latestVersion(s).number;
 document.querySelector('dialog[open] [data-action=req-edit]').click();await new Promise(r=>setTimeout(r,100));
 const priorityForm=document.querySelector('[data-form=req-save]');priorityForm.elements.priority.value='Critical';
 priorityForm.requestSubmit();await new Promise(r=>setTimeout(r,100));
 const editedVersion=A.requirementsModel.latestVersion(s);
 const priorityEditSaved=editedVersion.number===beforePriorityEdit+1&&editedVersion.items.find(x=>x.id==='REQ-02').priority==='Critical';
 document.querySelector('[data-action=req-correction]').click();const conversation=!!document.querySelector('.s-ask__document')&&document.querySelector('#s-ask').textContent.includes('REQ-02');A.shell.openAsk(false);
 A.store.commit('Unanswered decision fixture',state=>{const project=state.systems[s.id];project.requirements.questions.push({id:'fixture-decision',status:'open',answerLabel:null});A.requirementsModel.saveVersion(project,A.ctx().user.id,'Draft with unanswered decision',{refresh:true});});A.rerender();
 const questionsBefore=JSON.stringify(s.requirements.questions),unanswered=s.requirements.questions.every(q=>q.status==='open'&&!q.answerLabel);
 const noQuestionWarning=!document.querySelector('.req-workspace-approval').textContent.includes('Required decision');
 A.prototypeApprovalsOpen=false;const strictStillRequiresAnswers=A.requirementsModel.approvalState(s,null,null).reasons.some(reason=>reason.startsWith('Required decision'));A.prototypeApprovalsOpen=true;
 const transitions=[];A.nav.go=(page,params)=>{const saved=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id];transitions.push({page,persisted:saved.gates.requirements.status==='approved'});};const button=document.querySelector('[data-action=req-approve-version]');const ready=button.getAttribute('aria-disabled')!=='true';button.click();await new Promise(r=>setTimeout(r,100));const g=s.gates.requirements,a=s.requirements.approvals[g.version];
 return {selected,criteria,priorityEditSaved,savedPriority:a&&a.items.find(x=>x.id==='REQ-02').priority,conversation,unanswered,noQuestionWarning,strictStillRequiresAnswers,questionsPreserved:questionsBefore===JSON.stringify(s.requirements.questions)&&questionsBefore===JSON.stringify(a.questions),ready,current:A.requirementsModel.currentRequirementsApproval(s),transitions,version:a&&a.number,signers:a&&Object.values(a.signoffs).map(x=>x.by),savedCriteria:a&&a.items.find(x=>x.id==='REQ-02').acceptance,noDialog:!document.querySelector('dialog[open]')};})()`,[context,requirements],9511);const r=rows[1];assert.equal(r.selected,'REQ-02');assert.equal(r.criteria,2);assert.equal(r.savedPriority,'Critical');for(const key of ['priorityEditSaved','conversation','unanswered','noQuestionWarning','strictStillRequiresAnswers','questionsPreserved','ready','current','noDialog'])assert.equal(r[key],true,key);assert.ok(r.version>1);assert.deepEqual(r.signers,['u-aiko','u-aiko']);assert.deepEqual(r.transitions,[{page:'data',persisted:true}]);assert.match(r.savedCriteria,/\n/);
});
test('requirement details focus on the requirement and acceptance criteria, with tasks kept in planning',()=>{
 const [r]=browser(`(async()=>{const A=AIAE,s=A.ctx().sys;const absentBefore=!document.querySelector('.req-story-tasks');s.plan.versions=[{id:1,tasks:[{id:'TASK-01',title:'Implement sign-in',reqs:['REQ-02']}]}];s.plan.currentId=1;document.querySelector('[data-action=req-select][data-req=REQ-02]').click();const detail=document.querySelector('.req-story');const detailResult={absentBefore,noTasks:!detail.textContent.includes('Implementation tasks')&&!detail.textContent.includes('Tasks will be created')&&!detail.textContent.includes('Implement sign-in'),selected:detail.dataset.req,description:detail.querySelector('.p-requirements-req__statement').textContent.trim().length>0,criteria:detail.querySelectorAll('.req-story-criteria li').length>0,planPreserved:A.planModel.current(s).tasks[0].id==='TASK-01',removed:!document.querySelector('.req-workspace-decisions,.req-workspace-support'),noDecisionPanel:!detail.querySelector('.p-requirements-req__ambiguity'),gridBehindModal:!!document.querySelector('dialog[open] .req-story')&&!document.querySelector('.req-story-list').hidden,overflow:document.documentElement.scrollWidth>innerWidth};document.querySelector('dialog[open] .c-overlay__close').click();await new Promise(r=>setTimeout(r,350));detailResult.backToGrid=!document.querySelector('.req-story')&&!document.querySelector('.req-story-list').hidden;detailResult.focus=document.activeElement.dataset.req==='REQ-02';return detailResult;})()`,['requirements.html?sys=jp-newsletter&view=review&at=requirements.review&u=1&coach=0'],9512,390);
 for(const key of ['absentBefore','noTasks','description','criteria','planPreserved','removed','noDecisionPanel','gridBehindModal','backToGrid','focus'])assert.equal(r[key],true,key);assert.equal(r.selected,'REQ-02');assert.equal(r.overflow,false);
});
test('table Edit opens the chosen requirement and sample edits are isolated',()=>{
 const [result]=browser(`(async()=>{
   const A=AIAE, id='REQ-03', sys=A.ctx().sys;
   const item=A.requirementsModel.findItem(sys,id), original=item.title;
   item.priority='Must';
   A.rerender();
   const row=()=>document.querySelector('.req-story-list table tr[data-key="'+id+'"]');
   row().querySelector('[data-action=req-edit]').click();
   await new Promise(resolve=>setTimeout(resolve,100));
   const form=document.querySelector('dialog[open] [data-form=req-save]');
   const correct=form.dataset.req===id && form.elements.title.value===original;
   const priority=form.elements.priority;
   const options=[...priority.options].map(option=>option.text);
   const initialPriority=priority.value;
   const noRewriteButton=!form.textContent.includes('Ask AIAE to rewrite');
   form.elements.title.value='Check the advisor assignment';
   priority.value='Critical';
   priority.dispatchEvent(new Event('input',{bubbles:true}));
   const diff=form.querySelector('.p-requirements-editor__diff').textContent;
   form.requestSubmit();
   const popup=document.querySelector('dialog[open]');
   const updated=popup.querySelector('.req-story-head h2').textContent===form.elements.title.value;
   popup.querySelector('.c-overlay__close').click();
   await new Promise(resolve=>setTimeout(resolve,400));
   return {correct,updated,options,initialPriority,noRewriteButton,
     priorityDiff:['Priority','High','Critical'].every(label=>diff.includes(label)),
     table:row().querySelector('.req-row-title').textContent,tablePriority:row().cells[2].textContent.trim(),
     focused:document.activeElement===row().querySelector('[data-action=req-edit]'),
     isolated:A.requirementsModel.findItem(sys,id).title===original&&A.requirementsModel.findItem(sys,id).priority==='Must'};
 })()`,['requirements.html?sys=jp-newsletter&view=review&at=requirements.review&u=1&coach=0'],9791);
 assert.deepEqual(result,{correct:true,updated:true,options:['Critical','High','Medium','Low'],initialPriority:'High',
   noRewriteButton:true,priorityDiff:true,table:'Check the advisor assignment',tablePriority:'Critical',focused:true,isolated:true});
});
test('requirements scroll above a full-width footer with reachable review and tour controls',()=>{
 const page='requirements.html?sys=jp-newsletter&view=review&at=requirements.review&u=1&coach=0';
 for(const [width,port] of [[1366,9796],[390,9797]]){
   const [result]=browser(`(async()=>{
     AIAE.preview=false; AIAE.rerender();
     const scroll=document.querySelector('.req-review-content'), footer=document.querySelector('.req-workspace-approval');
     const main=document.querySelector('main').getBoundingClientRect(), before=footer.getBoundingClientRect();
     scroll.scrollTop=scroll.scrollHeight;
     await new Promise(requestAnimationFrame);
     const after=footer.getBoundingClientRect(), last=scroll.querySelector('tbody tr:last-child').getBoundingClientRect();
     const pill=document.querySelector('.s-tour__pill'), launcher=pill.getBoundingClientRect();
     const controls=[...footer.querySelectorAll('button'),pill].filter(el=>el.offsetWidth);
     return {fullWidth:Math.abs(main.left-after.left)<1&&Math.abs(main.right-after.right)<1,
       atBottom:Math.abs(after.bottom-innerHeight)<1&&before.top===after.top,
       tourAbove:!pill.offsetWidth||(launcher.bottom<after.top&&launcher.top>=scroll.getBoundingClientRect().bottom),
       lastRowVisible:scroll.scrollTop>0&&last.top>=scroll.getBoundingClientRect().top&&last.bottom<=after.top,
       reachable:controls.every(el=>{const r=el.getBoundingClientRect();return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));})};
   })()`,[page],port,width);
   assert.deepEqual(result,{fullWidth:true,atBottom:true,tourAbove:true,lastRowVisible:true,reachable:true});
 }
});
test('Edit remains available after approval and reopens the version only after confirmation',()=>{
 const [,result]=browser(`(async()=>{
   if(AIAE.ctx().pageKey==='context'){${approveContext}return true;}
   const A=AIAE,s=A.ctx().sys,R=A.requirementsModel,id='REQ-02';
   ${waitForRequirements}
   A.nav.go=()=>{};
   document.querySelector('[data-action=req-approve-version]').click();
   await new Promise(resolve=>setTimeout(resolve,200));
   const version=R.latestVersion(s).number, approval=JSON.stringify(s.requirements.approvals[version]);
   const approved=R.currentRequirementsApproval(s);
   const action=name=>document.querySelector('.req-story-list [data-req="'+id+'"][data-action="'+name+'"]');
   const rowEdit=!!action('req-edit');
   action('req-select').click();
   const edit=()=>document.querySelector('.req-detail-modal [data-action=req-edit]');
   edit().click();
   const confirm=()=>document.querySelector('dialog[open] [data-value=primary]');
   const warning=confirm().textContent.includes('Clear approvals and edit');
   confirm().closest('dialog').querySelector('[data-value=secondary]').click();
   await new Promise(resolve=>setTimeout(resolve,350));
   const cancelPreserved=R.currentRequirementsApproval(s)&&!document.querySelector('[data-form=req-save]');
   edit().click();
   confirm().click();
   await new Promise(resolve=>setTimeout(resolve,350));
   const form=document.querySelector('[data-form=req-save]');
   form.elements.priority.value='Low';
   form.requestSubmit();
   const next=R.latestVersion(s);
   const saved=next.number===version+1&&next.items.find(item=>item.id===id).priority==='Low';
   const historyPreserved=approval===JSON.stringify(s.requirements.approvals[version]);
   const reopened=!R.currentRequirementsApproval(s)&&s.gates.context.status==='approved';
   document.querySelector('.req-detail-modal .c-overlay__close').click();
   await new Promise(resolve=>setTimeout(resolve,350));
   document.querySelector('[data-action=req-version][data-version="'+version+'"]').click();
   const historicalReadOnly=!action('req-edit');
   return {approved,rowEdit,warning,cancelPreserved,saved,historyPreserved,reopened,historicalReadOnly};
 })()`,[context,requirements],9798);
 for(const [key,value] of Object.entries(result))assert.equal(value,true,key);
});
test('old stale prefills recover into a new draft while preserving edits and historical versions',()=>{
 const rows=browser(`(async()=>{if(AIAE.ctx().pageKey==='context'){${approveContext}A.store.commit('Fixture old requirements draft',state=>{const sys=state.systems[s.id];sys.requirements.items[0].statement='Keep the existing reviewer correction to lead capture.';A.requirementsModel.ensureVersion(sys);sys.requirementsGenerationHold={reasons:['Verify the repository baseline first.']};sys.jobs['requirements.generate']={status:'done',steps:[],progress:100};});return {old:A.requirementsModel.latestVersion(s).number};}const A=AIAE,s=A.ctx().sys;${waitForRequirements}const R=A.requirementsModel,v=R.latestVersion(s);const result={number:v.number,history:s.requirements.versions.length,old:s.requirements.versions[0].items[0].statement,current:v.items[0].statement,hold:s.requirementsGenerationHold,generated:s.jobs['requirements.generate'].status==='done',basis:JSON.stringify(v.basis)===JSON.stringify(R.inputBasis(s))};s.context.facts['changed-input']={value:'A new rule after drafting'};result.changedBlocked=R.approvalState(s,A.ctx().user.id,null).reasons.some(x=>/context|Context|Understanding|inputs/.test(x));return result;})()`,[context,requirements],9513);const r=rows[1];assert.equal(r.number,2);assert.equal(r.history,2);assert.equal(r.old,r.current);assert.match(r.current,/existing reviewer correction/);assert.equal(r.hold,null);assert.equal(r.generated,true);assert.equal(r.basis,true);assert.equal(r.changedBlocked,false);
});
test('a Plan task deep link opens the correct task drawer and links to its requirement',()=>{
 const [task]=browser(`(()=>{
   const card=document.querySelector('.p-plan-task[data-task="T-07"]');
   const drawer=document.querySelector('#s-ask .s-task-review__details');
   const detail=drawer.querySelector('.p-plan-task-detail');
   const link=[...detail.querySelectorAll('.p-plan-task-requirements a')].find(a=>a.textContent.trim()==='REQ-05');
   return {visible:drawer.checkVisibility()&&card.checkVisibility(),phase:card.closest('[data-phase]').dataset.phase,
     title:detail.querySelector('header h3').textContent,cardTitle:card.querySelector('strong').textContent,
     taskId:detail.querySelector('header p').textContent.split(' · ')[0],version:drawer.querySelector('.s-ask__sub').textContent,
     planVersion:document.querySelector('.p-plan-status').textContent.trim().split(' · ')[0],href:link.getAttribute('href')};
 })()`,['plan.html?sys=jp-newsletter&view=plan&task=T-07&at=plan.review&u=1&coach=0'],9514);
 assert.equal(task.visible,true);assert.equal(task.phase,'3');assert.equal(task.taskId,'T-07');
 assert.equal(task.title,task.cardTitle);assert.equal(task.planVersion,'Version 1');assert.equal(task.version,'Implementation Plan · '+task.planVersion);
 const [destination]=browser(`(()=>{
   const ctx=AIAE.ctx(),detail=document.querySelector('dialog[open] .req-story');
   return {page:ctx.pageKey,system:ctx.sys.id,view:ctx.view,requirement:detail?.dataset.req};
 })()`,[task.href],9514);
 assert.deepEqual(destination,{page:'requirements',system:'jp-newsletter',view:'review',requirement:'REQ-05'});
});
test('an approved prototype package with unchanged blank source metadata proceeds without another approval',()=>{
 const approveWithoutMetadata=approveContext.replace('s.context.clarifications.forEach',"s.context.sources=s.context.sources.slice(0,6);s.context.sources.forEach(source=>{delete source.version;delete source.ownerId;delete source.permittedUse;});delete s.context.sourceDetails;s.context.clarifications.forEach");
 const rows=browser(`(async()=>{if(AIAE.ctx().pageKey==='context'){${approveWithoutMetadata}return {approved:s.gates.context.status==='approved',approval:JSON.stringify(s.context.packageApprovals),missing:s.context.sources.every(source=>source.version===undefined&&source.permittedUse===undefined)};}const A=AIAE,s=A.ctx().sys;${waitForRequirements}const R=A.requirementsModel,source=s.context.sources[0];const result={generated:s.jobs['requirements.generate']&&s.jobs['requirements.generate'].status==='done',stories:document.querySelectorAll('.req-story-list [data-action=req-select]').length,approval:JSON.stringify(s.context.packageApprovals),missing:s.context.sources.every(source=>source.version===undefined&&source.permittedUse===undefined),eligible:R.sourceChoices(s).every(source=>source.eligible),ready:R.readiness(s).length===0};source.permittedUse='A changed permission';result.permissionChangeAllowed=!R.sourceChoices(s)[0].eligible&&R.readiness(s).length===0;delete source.permittedUse;source.version='changed-version';result.versionChangeBlocked=!R.sourceChoices(s)[0].eligible;delete source.version;source.status='quarantined';result.heldBlocked=!R.sourceChoices(s)[0].eligible;source.status='read';source.unreadable=true;result.unreadableBlocked=!R.sourceChoices(s)[0].eligible;delete source.unreadable;A.prototypeApprovalsOpen=false;result.strictStillNeedsPermission=!R.sourceChoices(s)[0].eligible;return result;})()`,[context,requirements],9517);
 assert.equal(rows[0].approved,true);assert.equal(rows[0].missing,true);const r=rows[1];for(const key of ['generated','missing','eligible','ready','permissionChangeAllowed','versionChangeBlocked','heldBlocked','unreadableBlocked','strictStillNeedsPermission'])assert.equal(r[key],true,key);assert.equal(r.stories,14);assert.equal(r.approval,rows[0].approval);
});
test('optional repository review is informational and absent from approval queues and board work',()=>{
 const [r]=browser(`(async()=>{const A=AIAE;A.preview=false;const s=A.ctx().sys;s.repo.baselineVersions=[];s.gates.repoBaseline.status='awaiting';s.gates.repoBaseline.signoffs={};const before=JSON.stringify({repo:s.repo,gate:s.gates.repoBaseline});const inbox=A.lifecycle.approvalsInbox(A.store.get(),A.ctx().user);const noQueue=[...inbox.waitingForYou,...inbox.waitingForOthers].every(item=>item.gate!=='repoBaseline');const noBoard=A.boards.snapshot(s).items.every(item=>!/repository baseline/i.test(item.title));A.ui.baselineSheet(A.ctx());const sheet=document.querySelector('.c-baseline');const controls=[...sheet.querySelectorAll('.c-btn__label')].map(x=>x.textContent);const optional=sheet.textContent.includes('optional for this prototype');document.querySelector('[data-action=baseline-dismiss]').click();await new Promise(r=>setTimeout(r,350));return {optional,controls,noQueue,noBoard,verified:A.ui.baselineVerified(s),unchanged:JSON.stringify({repo:s.repo,gate:s.gates.repoBaseline})===before,closed:!document.querySelector('.c-baseline'),noBlock:!A.buildModel.inputReasons(s).includes('Verify the current repository baseline first.')};})()`,['requirements.html?sys=jp-newsletter&view=review&at=requirements.review&u=1&coach=0'],9518);
 for(const key of ['optional','noQueue','noBoard','unchanged','closed','noBlock'])assert.equal(r[key],true,key);assert.equal(r.verified,false);assert.deepEqual(r.controls,['Done']);
});
