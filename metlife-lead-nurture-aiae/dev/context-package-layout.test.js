const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
const root=path.resolve(__dirname,'..');
function browser(expression,pages,port,width=1440){const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--height','900','--wait','650','--shots','/tmp/metlife-context-package-verified','--eval',expression,...pages],{cwd:root,encoding:'utf8',maxBuffer:16e6});assert.equal(run.status,0,run.stdout+run.stderr);return JSON.parse(run.stdout).map(r=>{assert.equal(r.eval.evalError,undefined,JSON.stringify(r.eval));assert.equal(r.overflowX,false);return r.eval;});}
const packagePage=sys=>'context.html?sys='+sys+'&view=package&at=context.documents&u=1&coach=0';
test('Review opens and exports the package, with both decision bars visible before scrolling',()=>{
 const expression=`(async()=>{
  const tabs=[...document.querySelectorAll('.s-viewtabs [role=tab]')].map(el=>el.textContent.trim());
  const active=document.querySelector('.s-viewtabs [aria-selected=true]')?.textContent.trim();
  const footer=document.querySelector('.u-document-decision, .p-context-package-doc__review');
  const approve=footer.querySelector('[data-action$="-approve"]');
  const bounds=()=>{const r=approve.getBoundingClientRect(),hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return r.top>=0&&r.bottom<=innerHeight&&approve.contains(hit) || {top:r.top,bottom:r.bottom,hit:hit?.outerHTML.slice(0,120),position:getComputedStyle(footer).position};};
  const initiallyVisible=bounds();
  window.scrollBy(0,400);await new Promise(resolve=>requestAnimationFrame(resolve));
  const staysVisible=bounds();
  if(AIAE.ctx().view==='package') return {tabs,active,initiallyVisible,staysVisible,back:new URL([...document.querySelectorAll('.ctx-pkg-document-actions a')].find(el=>el.textContent.includes('Back to Review')).href).searchParams.get('view')};
  const actions=document.querySelector('[aria-label="Context package actions"]');
  const link=new URL(actions.querySelector('a').href);
  const exportButton=actions.querySelector('[data-action="ctx-pkg-export"]');
  let exportBlob,download;
  const create=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
  URL.createObjectURL=blob=>{exportBlob=blob;return create(blob);};
  HTMLAnchorElement.prototype.click=function(){download=this.download;};
  try{exportButton.click();}finally{URL.createObjectURL=create;HTMLAnchorElement.prototype.click=click;}
  const pack=JSON.parse(await exportBlob.text());
  return {tabs,active,initiallyVisible,staysVisible,packageView:link.searchParams.get('view'),download,project:pack.package.projectId,schema:pack.schema};
 })()`;
 for(const [width,port] of [[1440,9762],[390,9763]]) {
  const pack=packagePage('jp-newsletter'),[review,opened]=browser(expression,[pack.replace('view=package','view=analysis'),pack],port,width);
  for(const result of [review,opened]) {
   assert.deepEqual(result.tabs,['Clarification questions','Review']);
   assert.equal(result.active,'Review');
   assert.equal(result.initiallyVisible,true,JSON.stringify(result));
   assert.equal(result.staysVisible,true,JSON.stringify(result));
  }
  assert.equal(review.packageView,'package');
  assert.match(review.download,/^aiae-context-jp-newsletter-v.+\.json$/);
  assert.equal(review.project,'jp-newsletter');
  assert.equal(review.schema,'aiae.context.package.v1');
  assert.equal(opened.back,'analysis');
 }
});
test('Context Package is a document with TOC and final decisions, without question forms, input review, counters or repository review',()=>{
 for(const [width,port]of [[1440,9742],[390,9743]]){
  const rs=browser(`(()=>{const main=document.querySelector('main'),doc=main.querySelector('.ctx-pkg-clean');return {document:!!doc,links:[...doc.querySelectorAll('.p-context-package-toc a')].every(a=>!!doc.querySelector(a.getAttribute('href'))),noQuestions:!main.querySelector('textarea,.p-context-package-pending,.p-context-package-input-review,.ctx-reference-stats,#p-context-baseline'),noOpenCounts:!main.textContent.includes('Open items'),title:doc.querySelector('#ctx-package-title').textContent,actions:[...doc.querySelectorAll('.u-pkg-actions button')].map(b=>b.textContent.trim()).filter(Boolean),brand:document.title.includes('AIAE Lead Management')};})()`,['jp-newsletter','in-lead-nurturing'].map(packagePage),port,width);
  rs.forEach(r=>{for(const key of ['document','links','noQuestions','noOpenCounts','brand'])assert.equal(r[key],true,key);assert.equal(r.title,'Context package');assert.deepEqual(r.actions,['Request changes','Approve']);});
 }
});
test('Context Package formats clarification answers from new and saved versions consistently', () => {
  const [result] = browser(`(() => {
    const A = AIAE, ctx = A.ctx(), sys = ctx.sys;
    const question = sys.context.clarifications.find(item => item.id === 'brd-data');
    const answer = 'Salesforce holds lead records.\\n\\nPolicy outcomes are synced daily.';
    Object.assign(question, { status: 'answered', answer, answerLabel: answer });
    const content = ctx.content('context');
    const version = A.contextKit.packageDraft(sys, content);
    const documentSnapshot = A.contextKit.understandingDocument(sys, content);
    version.understanding = { document: documentSnapshot };
    sys.context.packageVersions = [version];
    const readAnswer = () => {
      const card = document.querySelector('[data-outline-area="integrations"] .ctx-recorded-answer');
      return [card.querySelector('strong').textContent, card.querySelector('span').textContent, card.querySelector('p').textContent];
    };
    A.rerender();
    const created = readAnswer();
    const integration = version.areas.find(area => area.key === 'integrations');
    integration.text = integration.text.replace('· Clarification answer:', '· Japan response:');
    documentSnapshot.sections.find(section => section.id === 'data').items[0].title = 'Systems and connections · Japan response';
    const saved = JSON.stringify(version);
    A.rerender();
    const nav = [...document.querySelectorAll('.p-context-package-toc a')];
    return {
      created, legacy: readAnswer(), savedPreserved: JSON.stringify(version) === saved,
      numbersMatch: nav.every(link => link.querySelector('.p-context-package-toc__num').textContent ===
        document.querySelector(link.hash + ' .p-context-package-section__num').textContent),
      subtitle: document.querySelector('.u-pkg-cover__sub').textContent
    };
  })()`, [packagePage('jp-newsletter')], 9626);
  const expected = ['Systems and connections', 'Clarification answer', 'Salesforce holds lead records.\n\nPolicy outcomes are synced daily.'];
  assert.deepEqual(result.created, expected);
  assert.deepEqual(result.legacy, expected);
  assert.equal(result.savedPreserved, true);
  assert.equal(result.numbersMatch, true);
  assert.equal(result.subtitle, 'Scope, lead workflows, business rules, and decisions to confirm.');
});
test('package change requests open Conversation, record document links and preserve the saved package',()=>{
 const [r]=browser(`(async()=>{const A=AIAE,K=A.contextKit;A.preview=false;const actor=A.ctx().user.id,s=A.ctx().sys;
  s.context.clarifications.forEach(q=>{q.status='skipped';q.answer=q.answerLabel=null;});K.approveUnderstanding(s,A.content(s,'context'),actor);A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));A.rerender();
  const before=JSON.stringify(s.context.packageVersions),view=A.ctx().view;
  document.querySelector('[data-action=ctx-pkg-request-changes]').click();const form=document.querySelector('[data-form=shell-ask-send]'),link=document.querySelector('.s-ask__document');
  const opened=!!form&&!document.querySelector('dialog[open]')&&link.textContent.includes('Context package');form.querySelector('textarea').value='Use the Tokyo specialist queue with the survey summary.';form.requestSubmit();await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();
  const request=s.threads.context.filter(m=>m.kind==='change-request').at(-1);
  return {opened,samePage:A.ctx().view===view,recorded:request.by===actor&&!!request.at&&request.text.includes('Tokyo specialist queue'),linked:request.document.title==='Context package'&&request.document.href.includes('view=package'),shown:document.querySelector('#s-ask').textContent.includes('Tokyo specialist queue'),unchanged:JSON.stringify(s.context.packageVersions)===before,reviewRequired:!K.currentUnderstandingApproval(s,A.content(s,'context'))};})()`,[packagePage('jp-newsletter')],9744);
 for(const [key,value]of Object.entries(r))assert.equal(value,true,key);
});
test('the wording release preserves older saved systems and answer history while retaining existing route IDs',()=>{
 const pages=['context.html?sys=jp-newsletter&view=analysis&at=context.ready&u=1&coach=0','context.html?sys=jp-newsletter&view=analysis&restore=1&coach=0'];
 const rs=browser(`(()=>{const A=AIAE;A.preview=false;const restoring=new URL(location.href).searchParams.has('restore');if(!restoring){A.store.commit('Keep existing terminology record',state=>{const s=state.systems[A.ctx().sys.id];s.name='Existing Lead Nurturing System';s.shortName='Saved Lead Nurturing';s.context.savedAnswerHistory={text:'Original wording and response',by:state.session.userId};});const saved=JSON.parse(JSON.stringify(A.store.get()));saved.seedVersion='2026-10-05-india1.55hwaj';localStorage.setItem(A.store.key,JSON.stringify(saved));window.name='';A.rerender();}
  const s=A.ctx().sys;return {saved:s.context.savedAnswerHistory.text,preservedName:s.name,visible:document.body.textContent.includes('Existing Lead Management System'),title:document.title.includes('Saved Lead Management'),route:A.nav.href('context',{sys:'in-lead-nurturing'}).includes('sys=in-lead-nurturing'),id:A.util.esc('in-lead-nurturing'),upgraded:A.store.seedVersion()!=='2026-10-05-india1.55hwaj',count:Object.keys(A.store.get().systems).length};})()`,pages,9745);
 rs.forEach(r=>{assert.equal(r.saved,'Original wording and response');assert.equal(r.preservedName,'Existing Lead Nurturing System');assert.equal(r.visible,true);assert.equal(r.title,true);assert.equal(r.route,true);assert.equal(r.id,'in-lead-nurturing');assert.equal(r.upgraded,true);});assert.equal(rs[0].count,rs[1].count);
});

test('one final Context Package approval records the signer and reviewed version without metadata or section checklists',()=>{
 const [r]=browser(`(async()=>{const A=AIAE,K=A.contextKit;A.preview=false;const s=A.ctx().sys,actor=A.ctx().user.id;A.nav.go=()=>{};s.stageApprovers={context:'p-kenji'};
  s.context.clarifications.forEach(q=>{q.status='skipped';q.answer=q.answerLabel=null;q.unknown=null;});s.context.sourceDetails=null;s.context.gapDetails={};
  K.approveUnderstanding(s,A.content(s,'context'),actor);A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));A.rerender();
  const version=s.context.packageVersions.at(-1),snapshot=JSON.stringify(version),button=document.querySelector('[data-action=ctx-pkg-approve]'),enabled=!button.disabled;
  button.click();await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();const record=s.context.packageApprovals[version.number];
  const out={enabled,approved:s.gates.context.status==='approved',signer:record.by===actor,version:record.version===version.number,preserved:snapshot===JSON.stringify(version),reviewed:version.areas.every(area=>record.reviews[area.key].by===actor),assignment:s.stageApprovers.context==='p-kenji',noChecklist:!document.querySelector('.ctx-pkg-review,.p-context-package-input-review')};
  s.context.sources[0].text='New source revision';out.staleBlocked=!K.currentUnderstandingApproval(s,A.content(s,'context'))&&!A.lifecycle.canApprove(s,'context',actor).ok;return out;
 })()`,[packagePage('jp-newsletter')],9753);
 for(const [key,value]of Object.entries(r))assert.equal(value,true,key);
});

test('legacy and outdated packages recover to an approvable saved version without losing history',()=>{
 const [r]=browser(`(async()=>{const A=AIAE,K=A.contextKit;A.preview=false;const s=A.ctx().sys,actor=A.ctx().user.id,content=()=>A.content(s,'context');A.nav.go=()=>{};
  s.context.clarifications.forEach(q=>{q.status='skipped';q.answer=q.answerLabel=null;});K.approveUnderstanding(s,content(),actor);A.registry.jobDefs['context.package'].complete(s,content());
  s.context.packageVersions=[];Object.keys(s.milestones.context).forEach(k=>s.milestones.context[k]=0);
  const originalStart=A.jobs.start;A.jobs.start=(id,key)=>originalStart(id,key,{speed:'instant',freeze:false});
  A.nav.setView('package');await new Promise(r=>setTimeout(r,200));
  const legacy=s.context.packageVersions.at(-1),legacyRecovered=!!legacy&&legacy.projectId===s.id;legacy.legacy=true;A.rerender();await new Promise(r=>setTimeout(r,200));
  const first=s.context.packageVersions.at(-1),linkedRecovery=first.number===legacy.number+1&&!first.legacy,snapshot=JSON.stringify(first);
  const answer=s.context.clarifications[0];answer.status='answered';answer.answer=answer.answerLabel='Use the signed requirements brief as the source of truth.';K.approveUnderstanding(s,content(),actor);A.rerender();await new Promise(r=>setTimeout(r,200));
  const latest=s.context.packageVersions.at(-1),button=document.querySelector('[data-action=ctx-pkg-approve]'),enabled=!!button&&button.getAttribute('aria-disabled')!=='true';
  button.click();await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();
  const footer=document.querySelector('[data-tour=context-gate]');
  return {legacyRecovered,linkedRecovery,refreshed:latest.number===first.number+1,history:JSON.stringify(s.context.packageVersions.find(v=>v.number===first.number))===snapshot,enabled,approved:s.gates.context.status==='approved',signer:s.context.packageApprovals[latest.number].by===actor,noMessages:!footer.textContent.includes('Any signed-in user')&&!footer.textContent.includes('Input questions and missing details')};
 })()`,['context.html?sys=jp-newsletter&view=analysis&at=context.ready&u=1&coach=0'],9760);
 for(const [key,value]of Object.entries(r))assert.equal(value,true,key);
});

test('presentation updates retain the approved Understanding snapshot while real input changes require review',()=>{
 const [r]=browser(`(()=>{const A=AIAE,K=A.contextKit;A.preview=false;const s=A.ctx().sys,content=A.content(s,'context');s.context.clarifications.forEach(q=>{q.status='skipped';q.answer=q.answerLabel=null;});K.approveUnderstanding(s,content,A.ctx().user.id);
  const record=s.context.understandingApproval,snapshot=JSON.stringify(record.document),original=K.understandingDocument;K.understandingDocument=(...args)=>{const doc=A.util.clone(original(...args));doc.summary='Updated presentation';return doc;};
  const retained=K.currentUnderstandingApproval(s,content)===record;A.rerender();const shown=document.querySelector('.u-document').textContent;
  s.context.sources[0].text='Changed source contents';return {retained,preserved:JSON.stringify(record.document)===snapshot,originalShown:shown.includes(record.document.summary),changedInputsBlocked:!K.currentUnderstandingApproval(s,A.content(s,'context'))};
 })()`,['context.html?sys=jp-newsletter&view=analysis&at=context.ready&u=1&coach=0'],9761);
 for(const [key,value]of Object.entries(r))assert.equal(value,true,key);
});
