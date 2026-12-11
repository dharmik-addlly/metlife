const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');

async function exerciseSimulator(){
  const A=AIAE,J=A.japanPrototype;
  const panel=()=>document.querySelector('.jp-demo-body:not([hidden])');
  async function click(selector,root=document){
    const button=root?.querySelector(selector);
    if(!button || button.disabled)throw Error('Unavailable '+selector+' at '+panel()?.innerText);
    button.click();await A.productLoading.idle();
  }
  const login=document.querySelector('[data-kind=login]');
  login.elements.email.value='admin@example.test';login.elements.password.value='Demo123!';
  login.requestSubmit();await A.productLoading.idle();
  const s=J.state(A.ctx());
  J.go(A.ctx(),'settings');
  const rules=document.querySelector('form[data-kind=settings]');
  rules.elements.scoringPolicy.value=innerWidth>600?'engagement':'supplied';
  rules.elements.now.value='10:00';rules.requestSubmit();await A.productLoading.idle();
  J.go(A.ctx(),'leads');
  await click('main [data-screen=capture]');
  await click('[data-command=toggle-demo-generator]');
  const batch=document.querySelector('[data-kind=scenario-demo]');
  batch.elements.scenario.value='S3';batch.requestSubmit();await A.productLoading.idle();
  const l=s.leads.find(row=>row.demoBatchId&&row.name==='Emi Mori');
  J.go(A.ctx(),'lead',l.id);await click('[data-command=demo-mode]');
  const trigger=()=>document.querySelector('[data-command=demo-mode]');
  const box=panel().getBoundingClientRect(),anchor=trigger().getBoundingClientRect();
  if(document.querySelector('dialog[open]')||box.left<0||box.right>innerWidth||Math.abs(box.top-anchor.bottom)>10)throw Error('Simulator must open below its trigger within the viewport');
  trigger().click();if(panel()||trigger().getAttribute('aria-expanded')!=='false')throw Error('Trigger did not collapse');
  trigger().click();document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
  if(panel()||document.activeElement!==trigger())throw Error('Escape did not return focus');
  trigger().click();document.querySelector('#main-title').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));
  if(panel())throw Error('Outside click did not close');
  trigger().click();
  if(l.stage==='New')await click('[data-command=demo-step]',panel());
  if(l.stage!=='Consent hold'||panel().querySelector('[data-event=email_opened]'))throw Error('Expected consent hold');
  for(let i=0;i<10&&!l.sent;i++)await click('[data-command=demo-step]',panel());
  const m=l.messages.at(-1);
  if(l.sent!==1||m.status!=='Sent'||m.review.by!=='Demo simulator'||!l.consentSource.includes('Simulated'))throw Error('Missing simulated permission, approval or send');
  await click('[data-event=email_opened]',panel());
  await click('[data-event=email_clicked][data-product=Life]',panel());
  await click('[data-event=consultation_booked]',panel());
  if(l.stage!=='Handoff review'||!l.events.some(e=>e.messageId===m.id&&e.clickedLabel==='Life'))throw Error('Engagement did not reach handoff');
  await click('[data-step=assign]',panel());
  await click('[data-step=first-contact]',panel());
  if(!l.advisor||!l.firstContact)throw Error('Handoff incomplete');
  trigger().click();
  const source=s.leads.find(row=>!row.demoBatchId&&row.stage==='Consent hold'),before=JSON.stringify(source);
  J.go(A.ctx(),'lead',source.id);await click('[data-command=demo-mode]');
  if(panel().querySelector('[data-step=consent]'))throw Error('Source can receive simulated consent');
  await click('[data-command=demo-copy]',panel());
  const copy=s.leads[0];
  if(copy.practiceSource!==source.id||panel()?.dataset.demoLead!==copy.id||JSON.stringify(source)!==before)throw Error('Practice copy failed');
  return true;
}

for(const width of [1440,390])test('Admin simulates a held lead through email and handoff at '+width+'px',()=>{
  const run=spawnSync(process.execPath,['dev/smoke.js','--width',String(width),'--port',String(width===1440?9782:9783),'--eval','('+exerciseSimulator.toString()+')()','index.html'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:120000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const [report]=JSON.parse(run.stdout);
  assert.deepEqual(report.errors,[]);
  assert.equal(report.eval,true,JSON.stringify(report.eval));
});
