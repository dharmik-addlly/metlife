const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const root = path.resolve(__dirname, '..');
let steps;
vm.runInNewContext(fs.readFileSync(path.join(root, 'assets/js/data/tour-steps.js'), 'utf8'), {window:{AIAE:{defineTourSteps(value){steps=value;}}}});
const approvalIds = ['T22','T30','T33G','T34G','T35G','T30B','T43E','T47A','T52F'];
function run(pages, expression, port, screenshots) {
  const args=['dev/smoke.js','--fresh','--port',String(port),'--width','1440','--height','1000','--wait','800','--eval',expression];
  if(screenshots) args.push('--shots',screenshots);
  const child=spawnSync(process.execPath,[...args,...pages],{cwd:root,encoding:'utf8',timeout:180000,maxBuffer:20000000});
  let rows;
  try { rows=JSON.parse(child.stdout); } catch { assert.fail(child.stdout.slice(-3000)+child.stderr); }
  assert.equal(child.status,0,JSON.stringify(rows.filter(row=>!row.ok)));
  return rows;
}
function url(step,sys){return `${step.page}.html?${new URLSearchParams({...step.params,sys,ws:sys==='jp-newsletter'?'ws-jp-digital-sales':'ws-in-digital-marketing',tourId:step.id,preview:'1',freeze:'1',coach:'0',u:'1'})}`;}
test('review footers show only Request changes and Approve in both markets',()=>{
  const pages=['in-lead-nurturing','jp-newsletter'].flatMap(sys=>approvalIds.map(id=>url(steps.find(s=>s.id===id),sys)));
  const rows=run(pages,`(async() => {const card=document.querySelector('.c-signoff,[data-tour=context-gate],.wf-decision');if(card){card.scrollIntoView({block:'center'});await new Promise(r=>setTimeout(r,150));}return {id:AIAE.tour.activeStep()?.id,card:!!card,actions:card?[...card.querySelectorAll('button')].map(b=>(b.querySelector('.c-btn__label')||b).textContent.trim()):[],normal:!/(?:read.only tour|read.only reference|reference preview|reference · read only|read.only view)/i.test(document.body.innerText),missing:AIAE.tour.missingTargets()};})()`,9920,process.env.APPROVAL_SHOTS);
  rows.forEach(row=>{assert.equal(row.eval.card,true,row.page+' '+JSON.stringify(row.eval));assert.deepEqual(row.eval.actions,['Request changes','Approve'],JSON.stringify(row.eval));assert.equal(row.eval.normal,true,JSON.stringify(row.eval));assert.deepEqual(row.eval.missing,[]);});
  if(process.env.APPROVAL_EVIDENCE)fs.writeFileSync(process.env.APPROVAL_EVIDENCE,JSON.stringify(rows,null,2));
});
test('one approval and Conversation change requests update the demonstration without changing saved work',()=>{
 const step=steps.find(s=>s.id==='T47A');
 const rows=run(['in-lead-nurturing','jp-newsletter'].map(sys=>url(step,sys)),`(async()=>{
  const before=JSON.stringify(AIAE.ctx().sys),storage=JSON.stringify(localStorage),card=()=>document.querySelector('.c-signoff');const transitions=[];AIAE.nav.go=(page,params)=>transitions.push({page,params});
  card().querySelector('[data-action=demo-approval-request-open]').click();
  const form=document.querySelector('[data-form=shell-ask-send]'),linked=!!document.querySelector('.s-ask__document');form.querySelector('textarea').value='Clarify the dependency order before approval.';form.requestSubmit();await new Promise(r=>setTimeout(r,100));
  const shown=document.querySelector('#s-ask').textContent.includes('Clarify the dependency order'),noDialog=!document.querySelector('dialog[open]');AIAE.shell.openAsk(false);
  card().querySelector('[data-action=signoff-approve]').click();await new Promise(r=>setTimeout(r,100));
  return {linked,shown,noDialog,approved:card().textContent.includes('Approval recorded'),advanced:transitions.some(t=>t.page==='build'),noContinue:!card().querySelector('a.c-btn--primary'),unchanged:before===JSON.stringify(AIAE.ctx().sys),storageUnchanged:storage===JSON.stringify(localStorage)};
 })()`,9921);rows.forEach(row=>Object.entries(row.eval).forEach(([key,value])=>assert.equal(value,true,key+': '+JSON.stringify(row.eval))));
});

test('Data review details enable each joint approval without changing saved contracts',()=>{
  const pages=['in-lead-nurturing','jp-newsletter'].flatMap(sys=>['T33G','T34G','T35G'].map(id=>url(steps.find(s=>s.id===id),sys)));
  const rows=run(pages,`(async()=>{
    const before=JSON.stringify(AIAE.ctx().sys),storage=JSON.stringify(localStorage);AIAE.nav.go=()=>{};AIAE.nav.setView=()=>{};
    let reviews=0;
    while(document.querySelector('[data-action="data-demo-review-open"]')&&reviews<10){
      document.querySelector('[data-action="data-demo-review-open"]').click();
      const dialog=document.querySelector('dialog[open]');
      if(!dialog)return {dialog:false};
      dialog.querySelector('#data-demo-review-note').value='Reviewed the supplied details; agreed field decisions and documented hold paths are retained for this version.';
      dialog.querySelector('form').requestSubmit();
      await new Promise(r=>setTimeout(r,250));reviews++;
    }
    const card=()=>document.querySelector('.c-signoff');
    const ready=!!card().querySelector('[data-action=signoff-approve]:not([disabled])');
    card().querySelector('[data-action=signoff-approve]').click();await new Promise(r=>setTimeout(r,100));
    return {reviewed:reviews>0,ready,approved:card().textContent.includes('Approval recorded'),noContinue:!card().querySelector('a.c-btn--primary'),unchanged:before===JSON.stringify(AIAE.ctx().sys),storageUnchanged:storage===JSON.stringify(localStorage)};
  })()`,9922);
  rows.forEach(row=>Object.entries(row.eval).forEach(([key,value])=>assert.equal(value,true,`${key}: ${JSON.stringify(row.eval)}`)));
});

test('requirement reviews and decisions enable approval without changing saved requirements',()=>{
  const step=steps.find(s=>s.id==='T30');
  const rows=run(['in-lead-nurturing','jp-newsletter'].map(sys=>url(step,sys)),`(async()=>{
    const before=JSON.stringify(AIAE.ctx().sys),storage=JSON.stringify(localStorage);
    let reviewed=0;
    while(document.querySelector('[data-action="req-review"]')&&reviewed<50){document.querySelector('[data-action="req-review"]').click();await new Promise(r=>setTimeout(r,10));reviewed++;}
    let answered=0;
    while(document.querySelector('[data-action="req-answer"]')&&answered<30){document.querySelector('[data-action="req-answer"]').click();await new Promise(r=>setTimeout(r,10));answered++;}
    const card=document.querySelector('.c-signoff');
    return {ready:!!card.querySelector('[data-action=signoff-approve]:not([disabled])'),unchanged:before===JSON.stringify(AIAE.ctx().sys),storageUnchanged:storage===JSON.stringify(localStorage)};
  })()`,9923);
  rows.forEach(row=>Object.entries(row.eval).forEach(([key,value])=>assert.equal(value,true,`${key}: ${JSON.stringify(row.eval)}`)));
});

test('clarification answers can be edited and saved during the demonstration',()=>{
  const step=steps.find(s=>s.id==='T15');
  const rows=run(['in-lead-nurturing','jp-newsletter'].map(sys=>url(step,sys)),`(async()=>{
    const before=JSON.stringify(AIAE.ctx().sys),storage=JSON.stringify(localStorage);
    document.querySelector('[data-action="ctx-edit-clarifications"]').click();
    const editing=!!document.querySelector('form[data-form="ctx-clarifications"]');
    document.querySelector('[data-clarification] input[value="answer"]').click();
    const form=document.querySelector('form[data-form="ctx-clarifications"]'),row=form.querySelector('[data-clarification]');
    row.querySelector('textarea').value='Use the approved source snapshot for this version.';
    form.requestSubmit();await new Promise(r=>setTimeout(r,50));
    return {editing,saved:!!document.querySelector('[data-tour="clarification-review"]'),answerShown:[...document.querySelectorAll('[data-tour="clarification-review"] textarea')].some(input=>input.value==='Use the approved source snapshot for this version.'),errors:[...document.querySelectorAll('.p-context-clarification__error')].map(e=>e.textContent),unchanged:before===JSON.stringify(AIAE.ctx().sys),storageUnchanged:storage===JSON.stringify(localStorage)};
  })()`,9924);
  rows.forEach(row=>{assert.deepEqual(row.eval.errors,[],JSON.stringify(row.eval));for(const key of ['editing','saved','answerShown','unchanged','storageUnchanged'])assert.equal(row.eval[key],true,`${key}: ${JSON.stringify(row.eval)}`);});
});
