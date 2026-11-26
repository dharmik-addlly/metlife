const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const ready = 'context.html?sys=jp-newsletter&view=analysis&at=context.ready&u=1&coach=0';
function browser(expression, page, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width), '--height', '900', '--wait', '650', '--eval', expression, ...(Array.isArray(page) ? page : [page])],
    { cwd: root, encoding: 'utf8', maxBuffer: 12 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout);
  reports.forEach(report => {
    assert.deepEqual(report.warnings, []);
    assert.equal(report.eval.evalError, undefined, JSON.stringify(report.eval));
  });
  return Array.isArray(page) ? reports.map(report => report.eval) : reports[0].eval;
}

test('Understanding follows written answers and actual sources without inheriting unrelated demo claims', () => {
  const r = browser(`(async () => {
    const A = AIAE; A.preview = false;
    A.store.commit('Use actual uploaded brief', state => {
      const s = state.systems[A.ctx().sys.id];
      s.context.sources = [{id:'uploaded-brief',name:'renewal-brief.txt',status:'read',text:'Renewal enquiries use a dedicated inbox and manual advisor handoff.',version:'1',ownerId:A.ctx().user.id,permittedUse:'Design this system'}];
    });
    A.rerender();
    const form = document.querySelector('[data-form="ctx-clarifications"]');
    const answers = {'clarify-goal':'Increase completed renewals by 25%.','clarify-workflows':'Renewal enquiries only.','clarify-channels':'WhatsApp only.','clarify-products':'Renewals | <img src=x onerror=window.injected=1>','clarify-sources':'The renewal enquiries inbox.'};
    [...form.querySelectorAll('[data-clarification]')].forEach(row => {
      const t = row.querySelector('textarea'); t.value = answers[row.dataset.clarification] || 'Confirmed in the renewal brief.';
      t.dispatchEvent(new Event('input',{bubbles:true}));
    });
    form.querySelector('[data-clarification="clarify-handoff"] input[value="skip"]').click();
    form.requestSubmit(); await new Promise(r=>setTimeout(r,120)); A.jobs.stopTimers();
    A.store.commit('Finish input processing', state => {
      const s = state.systems[A.ctx().sys.id];
      A.registry.jobDefs['context.analysis'].complete(s,A.content(s,'context'));
      s.jobs['context.analysis'].status = 'completed';
    });
    A.nav.setView('analysis'); await new Promise(r=>setTimeout(r,100));
    const doc = document.querySelector('.u-document'), text = doc.textContent;
    const c = A.content(A.ctx().sys,'context'), pkg = A.contextKit.packageDraft(A.ctx().sys,c);
    const out = { answersShown:Object.values(answers).every(answer=>text.includes(answer)),
      ownSource:text.includes('dedicated inbox and manual advisor handoff'),
      skipped:doc.querySelector('#understanding-open-questions').textContent.includes('Qualified-lead destination')&&doc.querySelector('#understanding-open-questions').textContent.includes('No answer was supplied.'),
      noDemoClaims:!/(Oracle|T_YEC_QUOTE_MST|Salesforce advisor queue|Adobe Campaign)/.test(text),
      safe:!window.injected && !doc.querySelector('img'),
      sharedSummary:pkg.areas.find(a=>a.key==='summary').text.includes('Increase completed renewals by 25%'),
      userEvidence:pkg.facts.some(f=>f.clarificationId==='clarify-goal'&&f.available&&!f.assumption) };
    A.store.commit('Update saved goal', state => {
      const s=state.systems[A.ctx().sys.id],q=s.context.clarifications.find(q=>q.id==='clarify-goal');
      s.context.facts['answer-'+q.id]={value:'An old correction',basis:q.answerLabel};
      q.answer=q.answerLabel='Reduce renewal follow-up time to two days.'; q.at=Date.now();
    });
    A.rerender();
    out.latestShown=document.querySelector('.u-document').textContent.includes('Reduce renewal follow-up time to two days.');
    out.noStaleCorrection=!document.querySelector('.u-document').textContent.includes('An old correction');
    A.store.commit('Hold the uploaded source',state=>{state.systems[A.ctx().sys.id].context.sources[0].status='quarantined';});
    A.rerender();
    out.heldExcluded=!document.querySelector('.u-document').textContent.includes('dedicated inbox and manual advisor handoff');
    A.nav.setView('package'); await new Promise(r=>setTimeout(r,100));
    out.inputReviewAccessible=document.querySelector('main').textContent.includes('Approve the current overall understanding');
    return out;
  })()`, 'context.html?sys=jp-newsletter&view=conversation&at=setup.created&u=1&coach=0', 9711);
  for (const [key,value] of Object.entries(r)) assert.equal(value,true,key);
});

test('Understanding approval checks the reviewer, retains history and becomes stale when inputs change', () => {
  const r = browser(`(async () => {
    const A=AIAE; A.preview=false; A.prototypeApprovalsOpen=false;
    const actor=A.ctx().user.id, gates=JSON.stringify(A.ctx().sys.gates);
    A.store.commit('Assign another reviewer',state=>{state.systems[A.ctx().sys.id].stageApprovers={context:'other-reviewer'};});
    A.runAction('ctx-understanding-approve',{dataset:{}});
    const denied=!A.ctx().sys.context.understandingApproval;
    A.store.commit('Assign current reviewer',state=>{state.systems[A.ctx().sys.id].stageApprovers.context=actor;});
    A.runAction('ctx-understanding-approve',{dataset:{}});
    const approved=!!A.contextKit.currentUnderstandingApproval(A.ctx().sys,A.content(A.ctx().sys,'context'));
    A.runAction('ctx-understanding-approve',{dataset:{}});
    const noDuplicate=A.ctx().sys.context.understandingApprovals.length===1;
    A.runAction('ctx-understanding-request',{dataset:{}});
    const form=document.querySelector('[data-form="shell-ask-send"]');
    form.querySelector('textarea').value='Use renewal enquiries only; remove the broader acquisition scope.';
    form.requestSubmit(); await new Promise(r=>setTimeout(r,250));
    const requested=A.ctx().sys.context.understandingChangeRequests.at(-1);
    const requestRecorded=!!requested.at&&requested.by===actor&&requested.note.includes('renewal enquiries');
    const approvalCleared=!A.contextKit.currentUnderstandingApproval(A.ctx().sys,A.content(A.ctx().sys,'context'));
    A.store.commit('Revise the answer',state=>{const q=state.systems[A.ctx().sys.id].context.clarifications.find(q=>q.id==='clarify-workflows');q.answer=q.answerLabel='Renewal enquiries only.';});
    A.runAction('ctx-understanding-approve',{dataset:{}});
    const c=A.ctx().sys.context;
    const history=c.understandingApprovals.length===2&&c.understandingApprovals[0].basis.summary!==c.understandingApproval.basis.summary;
    const resolved=!!c.understandingChangeRequests.at(-1).resolvedAt;
    A.store.commit('Change referenced text',state=>{state.systems[A.ctx().sys.id].context.sources[0].text='Updated source contents';});
    const stale=!A.contextKit.currentUnderstandingApproval(A.ctx().sys,A.content(A.ctx().sys,'context'));
    return {denied,approved,noDuplicate,requestRecorded,approvalCleared,history,resolved,stale,gatesUnchanged:gates===JSON.stringify(A.ctx().sys.gates)};
  })()`, ready, 9712);
  for (const [key,value] of Object.entries(r)) assert.equal(value,true,key);
});

test('the detailed document has a working TOC and only the two final actions on desktop and mobile', () => {
  for (const [width,port] of [[1440,9713],[390,9714]]) {
    const r=browser(`(async()=>{
      const doc=document.querySelector('.u-document'),links=[...doc.querySelectorAll('.u-document-toc a')];
      const linked=links.every(a=>!!doc.querySelector(a.getAttribute('href')));
      const target=doc.querySelector(links[2].getAttribute('href')); links[2].click();
      await new Promise(r=>setTimeout(r,150));
      const jumped=Math.abs(target.getBoundingClientRect().top-parseFloat(getComputedStyle(target).scrollMarginTop))<3;
      const actions=[...doc.querySelectorAll('button:not(.c-context-help)')].map(b=>b.textContent.trim());
      const extra=!!doc.querySelector('.ctx-reference-tabs,.ctx-reference-stats,.u-drawer,.ctx-reference-pager');
      return {linked,jumped,actions,extra,overflow:document.documentElement.scrollWidth>innerWidth};
    })()`,ready,port,width);
    assert.equal(r.linked,true);assert.equal(r.jumped,true,String(width));
    assert.deepEqual(r.actions,['Request changes','Approve']);assert.equal(r.extra,false);assert.equal(r.overflow,false);
  }
});


test('preview decisions stay in memory and never change saved work', () => {
  const r = browser(`(async()=>{
    const A=AIAE; A.preview=true;
    const before=JSON.stringify(A.ctx().sys), storage=JSON.stringify(localStorage);
    A.runAction('ctx-understanding-approve',{dataset:{}});
    const approved=document.querySelector('.u-document-decision').textContent.includes('Approved by');
    A.runAction('ctx-understanding-request',{dataset:{}});
    const form=document.querySelector('[data-form="shell-ask-send"]');form.querySelector('textarea').value='Revise the summary';form.requestSubmit();
    await new Promise(r=>setTimeout(r,250));
    return {approved,unchanged:before===JSON.stringify(A.ctx().sys),storageUnchanged:storage===JSON.stringify(localStorage)};
  })()`,ready,9716);
  assert.deepEqual(r,{approved:true,unchanged:true,storageUnchanged:true});
});

test('clear answers stay factual; only missing or unclear answers create working assumptions',()=>{
 const r=browser(`(()=>{const A=AIAE;A.preview=false;const q=A.ctx().sys.context.clarifications;const answers={'clarify-source':'The approved signed brief','clarify-sources':'Renewal inbox','clarify-channels':'Email','clarify-workflows':'Renewal enquiries','clarify-products':'Renewals','clarify-handoff':'Advisor inbox','clarify-goal':'Increase completed renewals by 25%','clarify-status':'Approved reference','clarify-data':'Use the explicitly listed columns'};A.store.commit('Clear brief answers',state=>{const s=state.systems[A.ctx().sys.id];s.context.sources=[{id:'renewal',name:'renewal.txt',status:'read',text:'Renewal enquiries are handled by the advisor inbox.'}];s.context.clarifications.forEach(item=>{item.status='answered';item.answer=item.answerLabel=answers[item.id];});});const s=A.ctx().sys,clear=A.contextKit.understandingDocument(s,A.content(s,'context'));q.find(item=>item.id==='clarify-handoff').answer=q.find(item=>item.id==='clarify-handoff').answerLabel='Not sure';const uncertain=A.contextKit.understandingDocument(s,A.content(s,'context'));q.find(item=>item.id==='clarify-handoff').status='skipped';const skipped=A.contextKit.understandingDocument(s,A.content(s,'context'));return {clear:clear.assumptions.length,uncertain:uncertain.assumptions.map(item=>item.id),skipped:skipped.assumptions.map(item=>item.id),detailed:clear.sections.some(section=>section.id==='journeys'&&section.steps.length===4)};})()`,ready,9721);
 assert.equal(r.clear,0);assert.deepEqual(r.uncertain,['clarify-handoff']);assert.deepEqual(r.skipped,['clarify-handoff']);assert.equal(r.detailed,true);
});

test('Context Package requires approval and carries the exact approved Understanding snapshot',()=>{
 const r=browser(`(()=>{const A=AIAE;A.preview=false;const id=A.ctx().sys.id,actor=A.ctx().user.id;A.store.commit('Assign context reviewer',state=>state.systems[id].stageApprovers={context:actor});const K=A.contextKit,job=A.registry.jobDefs['context.package'],s=A.ctx().sys;const denied=!job.canStart(s);job.complete(s,A.content(s,'context'));const noDraft=!(s.context.packageVersions||[]).length;let approval;A.store.commit('Approve overall brief',state=>approval=K.approveUnderstanding(state.systems[id],A.content(state.systems[id],'context'),actor));const record=s.context.understandingApproval,original=JSON.stringify(record.document);const canDraft=job.canStart(s);A.store.commit('Draft approved context package',state=>job.complete(state.systems[id],A.content(state.systems[id],'context')));const pack=s.context.packageVersions.at(-1),bound=pack.understandingVersion===record.number&&JSON.stringify(pack.understanding.document)===original,summary=pack.areas.find(area=>area.key==='summary').text;const hasWorkflow=pack.areas.find(area=>area.key==='workflows').text.includes('Choose the lead management journey');const history=JSON.stringify(pack);A.store.commit('Revise clarified scope',state=>{const item=state.systems[id].context.clarifications.find(item=>item.id==='clarify-goal');item.answer=item.answerLabel='Increase completed consultations by 20%';});const stale=!K.currentUnderstandingApproval(s,A.content(s,'context'))&&!job.canStart(s);job.complete(s,A.content(s,'context'));return {denied,noDraft,approved:approval.ok,canDraft,bound,detailed:summary.includes('What we are developing')&&summary.includes('People and responsibilities'),hasWorkflow,stale,preserved:JSON.stringify(s.context.packageVersions.at(-1))===history,gateStillPending:s.gates.context.status!=='approved'};})()`,ready,9722);
 for(const [key,value]of Object.entries(r))assert.equal(value,true,key);
});


test('legacy literal skip answers never become the application goal, scope, channel or handoff',()=>{const r=browser(`(()=>{const A=AIAE;A.preview=false;A.store.commit('Legacy placeholder answers',state=>{const s=state.systems[A.ctx().sys.id];s.context.clarifications.forEach(q=>{q.status='answered';q.answer=q.answerLabel='skip';});s.goal='skip';s.journeys=['skip'];s.channels=[{label:'skip'}];s.handoff={destination:'skip'};});A.rerender();const s=A.ctx().sys,K=A.contextKit,brief=K.understandingDocument(s,A.content(s,'context')),body=document.querySelector('.u-document-body').textContent;return {noPlaceholders:!body.includes('scope: skip')&&!body.includes('outcome is: skip')&&!brief.sections.some(section=>section.paragraphs.concat(section.items.map(item=>item.text),section.steps.map(item=>item.text)).some(value=>String(value).trim().toLowerCase()==='skip')),overview:brief.summary.includes('newsletter and quote registrations'),goal:brief.sections.find(section=>section.id==='goal').paragraphs[0].includes('completed consultations'),journey:brief.sections.find(section=>section.id==='journeys').steps.length>=6,assumptions:brief.assumptions.length===9,clearAnswers:A.content(s,'context').understanding.answered===0};})()`,ready,9725);for(const [key,value]of Object.entries(r))assert.equal(value,true,key);});


test('saved skip variants remain unanswered after reload, produce a detailed brief and keep original answer history', () => {
 const results=browser(`(()=>{
  const A=AIAE,K=A.contextKit,resuming=new URL(location.href).searchParams.has('resume');A.preview=false;
  if(!resuming)A.store.commit('Restore legacy placeholder responses',state=>{
   const s=state.systems[A.ctx().sys.id],values=['ski','skip','Skip for now','SKIPPED!','please skip this question','skipping','skip...','skip?','skip'];
   s.context.clarifications.forEach((q,i)=>{q.status='answered';q.answer=q.answerLabel=values[i];});
   s.context.clarificationVersions=[{number:1,by:state.session.userId,questions:A.util.clone(s.context.clarifications)}];
   s.goal='skip';s.journeys=['ski'];s.channels=[{label:'skip'}];s.handoff={destination:'skip'};
   s.context.questions.forEach(q=>{if(q.inheritedFrom){q.status='pending';q.answer=q.answerLabel=null;}});
   K.carryClarifications(s,A.content(s,'context'));
  });
  A.rerender();const s=A.ctx().sys,content=A.content(s,'context'),brief=K.understandingDocument(s,content),body=document.querySelector('.u-document'),history=s.context.clarificationVersions[0];
  return {header:body.querySelector('h2').textContent,overview:brief.sections[0].paragraphs[0],
   noPlaceholders:![...body.querySelectorAll('p')].some(p=>/^(?:Goal: |Workflows: )?(?:ski|skip)[.!?]*$/i.test(p.textContent.trim())),
   documentGoal:brief.sections.find(x=>x.id==='goal').paragraphs[0].includes('completed consultations'),
   detailedJourney:brief.sections.find(x=>x.id==='journeys').steps.length>=6,
   assumptions:brief.assumptions.length,clearAnswers:content.understanding.answered,
   noInheritedPlaceholder:!s.context.questions.some(q=>q.status==='answered'&&q.inheritedFrom&&K.isMissingAnswer(q.answerLabel||q.answer)),
   historyPreserved:history.number===1&&history.questions[0].answer==='ski'&&history.questions[1].answer==='skip',
   activeRevision:new URL(document.querySelector('script[src*="data/understanding.js"]').src).searchParams.get('v')===new URL(document.querySelector('script[src*="load.js"]').src).searchParams.get('v'),
   validInstruction:!K.isMissingAnswer('Skip marketing emails when the customer has unsubscribed.')};
 })()`,[ready,'context.html?sys=jp-newsletter&view=analysis&resume=1&coach=0'],9726);
 results.forEach(r=>{assert.equal(r.header,'Overall understanding');assert.match(r.overview,/newsletter and quote registrations/);assert.equal(r.assumptions,9);assert.equal(r.clearAnswers,0);for(const key of ['noPlaceholders','documentGoal','detailedJourney','noInheritedPlaceholder','historyPreserved','activeRevision','validInstruction'])assert.equal(r[key],true,key);});
});
