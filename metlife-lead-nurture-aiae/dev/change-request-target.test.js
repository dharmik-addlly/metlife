const confirmedClarifications = require('./confirmed-clarifications');
const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const context = 'context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0';
const page = 'requirements.html?sys=jp-newsletter&view=review&speed=instant&coach=0';
const prepare = `if(AIAE.ctx().pageKey==='context'){
  const A=AIAE,K=A.contextKit;A.preview=false;A.jobs.stopTimers();const s=A.ctx().sys;A.nav.go=()=>{};
  ${confirmedClarifications}
  K.approveUnderstanding(s,A.content(s,'context'),A.ctx().user.id);A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));A.rerender();
  document.querySelector('[data-action=ctx-pkg-approve]').click();await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();return {approved:s.gates.context.status==='approved'};
}
for(let i=0;i<100&&!document.querySelector('.req-story-list');i++)await new Promise(r=>setTimeout(r,25));`;

function browser(expression, port, width = 1440, pages = [context, page]) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width), '--height', '900', '--wait', '650', '--shots', '/tmp/metlife-change-request-verified', '--eval', expression, ...pages], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 12e6 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(row => {
    assert.deepEqual(row.errors, []);
    assert.deepEqual(row.warnings, []);
    assert.equal(row.overflowX, false);
    assert.equal(row.eval.evalError, undefined, JSON.stringify(row.eval));
    return row.eval;
  });
}
for (const width of [1440, 390]) test(`linked request target stays beside the composer and drafts follow the selected item (${width}px)`, () => {
  const rows = browser(`(async()=>{${prepare}
    const A=AIAE;A.preview=false;A.jobs.stopTimers();const s=A.ctx().sys;
    const item=A.requirementsModel.findItem(s,'REQ-02'),version=A.requirementsModel.latestVersion(s).number;
    s.threads.requirements=Array.from({length:30},(_,i)=>({id:'prior-'+i,role:i%2?'user':'assistant',at:Date.now()-60000,text:'Previous clarification '+i}));
    function open(id){document.querySelector('[data-action=req-select][data-req="'+id+'"]').click();document.querySelector('[data-action=shell-task-conversation]').click();}
    function draft(value){const input=document.querySelector('#s-ask-input');input.value=value;input.dispatchEvent(new Event('input',{bubbles:true}));}
    open('REQ-02');await new Promise(r=>setTimeout(r,100));
    const link=document.querySelector('.s-ask__document'),input=document.querySelector('#s-ask-input'),box=link.getBoundingClientRect(),inputBox=input.getBoundingClientRect(),body=document.querySelector('.s-ask__conversation-body');
    const visible=box.top>=0&&box.bottom<=inputBox.top&&inputBox.bottom<=innerHeight;
    const removedSections=!document.querySelector('.req-workspace-support,.req-workspace-decisions');
    const main=document.querySelector('main');
    const singleAction=[...main.querySelectorAll('.c-btn__label')].filter(x=>x.textContent==='Request changes').length===1&&!main.querySelector('[data-action=req-story-changes],[data-action=req-section-change]');
    const result={visible,singleAction,removedSections,pinned:!!link.closest('.s-ask__foot')&&!!body.closest('.s-task-review--split'),heading:document.querySelector('.s-task-review__conversation .s-ask__title').textContent,fullTitle:link.textContent.includes(item.title)&&link.textContent.includes(item.id),version:link.textContent.includes('Version '+version),href:link.getAttribute('href'),label:input.getAttribute('aria-label')||document.querySelector('label[for=s-ask-input]')?.textContent};
    draft('Clarify consent withdrawal before sending email.');A.shell.openAsk(false);open('REQ-03');result.otherDraftEmpty=document.querySelector('#s-ask-input').value==='';
    A.shell.openAsk(false);open('REQ-02');result.draftRestored=document.querySelector('#s-ask-input').value==='Clarify consent withdrawal before sending email.';
    document.querySelector('[data-form=shell-ask-send]').requestSubmit();await new Promise(r=>setTimeout(r,100));
    const request=s.threads.requirements.find(m=>m.kind==='change-request'),recorded=document.querySelector('[data-msg="'+request.id+'"] .c-msg__document');
    result.recorded=request.document.title===item.id+' · '+item.title&&request.document.targetId===item.id&&request.document.version===version&&request.document.stage==='requirements'&&request.by===A.ctx().user.id&&!!request.at;
    result.shown=!!recorded&&recorded.getAttribute('href')===request.document.href&&recorded.textContent.includes(item.title)&&recorded.textContent.includes('Version '+version);
    result.persisted=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id].threads.requirements.some(m=>m.id===request.id&&m.document.targetId==='REQ-02');
    A.shell.openAsk(true);result.normalMode=!A.shell.isRequestChanges()&&!!document.querySelector('.s-ask__document [data-action=shell-remove-ask-item]')&&document.querySelector('#s-ask-input').value==='';
    // Leave the resulting request visible for screenshot inspection.
    open('REQ-02');await new Promise(r=>setTimeout(r,100));return result;
  })()`, width === 1440 ? 9563 : 9564, width);
  assert.equal(rows[0].approved, true);const r=rows.at(-1);
  for (const key of ['visible', 'singleAction', 'removedSections', 'pinned', 'fullTitle', 'version', 'otherDraftEmpty', 'draftRestored', 'recorded', 'shown', 'persisted', 'normalMode']) assert.equal(r[key], true, key);
  assert.equal(r.heading, 'Conversation');
  assert.match(r.href, /req=REQ-02/);
  assert.match(r.label, /REQ-02/);
});
test('document links survive reload and remain attached to requests in conversation history', () => {
  const rows = browser(`(async()=>{${prepare}
    const A=AIAE;A.preview=false;A.jobs.stopTimers();const s=A.ctx().sys;
    if(!new URL(location.href).searchParams.has('restore')){
      document.querySelector('[data-action=req-select][data-req=REQ-02]').click();document.querySelector('[data-action=shell-task-conversation]').click();
      document.querySelector('#s-ask-input').value='Explain how withdrawn consent blocks future contact.';document.querySelector('[data-form=shell-ask-send]').requestSubmit();await new Promise(r=>setTimeout(r,100));
      window.name='';return {saved:s.threads.requirements.some(m=>m.kind==='change-request')};
    }
    const request=s.threads.requirements.find(m=>m.kind==='change-request');A.chat.startNewConversation(A.ctx(),'requirements');
    const archived=A.chat.conversations(A.ctx()).find(t=>t.messages.some(m=>m.id===request.id));A.chat.openHistory(A.ctx());
    document.querySelector('[data-history-thread="'+archived.id+'"]').click();
    await new Promise(r=>setTimeout(r,350));
    const link=document.querySelector('.c-history-detail [data-msg="'+request.id+'"] .c-msg__document');
    return {restored:request.document.targetId==='REQ-02',visible:!!link&&link.textContent.includes(request.document.title),linked:link&&link.getAttribute('href')===request.document.href,readOnly:!document.querySelector('.c-history-detail [data-action*=approve]')};
  })()`, 9565, 1440, [context, page, 'requirements.html?sys=jp-newsletter&view=review&restore=1&coach=0']);
  assert.equal(rows[0].approved, true);assert.equal(rows[1].saved, true);
  for (const [key, value] of Object.entries(rows[2])) assert.equal(value, true, key);
});

for(const width of [1440,390])test('Conversation item can be removed without closing the drawer ('+width+'px)',()=>{
  const [r]=browser(`(async()=>{
    const A=AIAE;A.preview=false;const s=A.ctx().sys;
    const click=selector=>{const el=document.querySelector(selector);if(!el)throw Error('Missing '+selector+' on '+location.pathname+' / '+A.ctx().view);el.click();};
    s.syntheticData={versions:[],currentId:2};
    click('[data-action=shell-toggle-ask]');
    const card=document.querySelector('.s-ask__foot .s-ask__document');
    const label=card.textContent,remove=card.querySelector('button');
    const input=document.querySelector('#s-ask-input');input.value='Which records need review?';input.dispatchEvent(new Event('input',{bubbles:true}));
    remove.click();A.rerender();
    const stayedOpen=A.shell.isAskOpen()&&!document.querySelector('.s-ask__document')&&document.querySelector('#s-ask-input').value===input.value;
    document.querySelector('[data-form=shell-ask-send]').requestSubmit();
    const unlinked=!s.threads.synthetic.at(-1).document;
    A.shell.openAsk(false);A.shell.openAsk(true);
    A.shell.askSend(A.ctx(),'synthetic','What comes next?');
    const linked=s.threads.synthetic.at(-1).document;
    A.shell.openAsk(false);A.runAction('sd-request-changes');
    const requestLink=!!document.querySelector('a.s-ask__document[href]')&&!document.querySelector('[data-action=shell-remove-ask-item]');
    return {label,stayedOpen,unlinked,linked:linked?.version===2&&linked?.stage==='synthetic',requestLink};
  })()`,width===1440?9596:9597,width,['synthetic-data.html?sys=jp-newsletter&view=data&at=synthetic.review&u=1&coach=0']);
  assert.match(r.label,/Synthetic Test Data/);assert.match(r.label,/Version 2/);
  for(const k of ['stayedOpen','unlinked','linked','requestLink'])assert.equal(r[k],true,k);
});
