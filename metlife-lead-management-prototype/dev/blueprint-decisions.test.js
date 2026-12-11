const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');

async function exerciseDecisions(){
  const A=window.AIAE,J=A.japanPrototype;
  const go=(screen,id)=>J.go(A.ctx(),screen,id);
  async function submit(kind,values,root=document){
    const f=root.querySelector('form[data-kind="'+kind+'"]');
    if(!f)throw Error('Missing '+kind);
    for(const [key,value] of Object.entries(values)){
      const input=f.elements.namedItem(key);
      if(input.type==='checkbox')input.checked=value;else input.value=value;
    }
    f.requestSubmit();await A.productLoading.idle();
    const error=f.querySelector('.jp-form-error').textContent;
    if(error)throw Error(error);
  }
  await submit('login',{email:'advisor@example.test',password:'Demo123!'});
  const s=J.state(A.ctx());go('capture');
  await submit('capture',{name:'Test referral',email:'referral-test@example.test',phone:'090-0000-0099',age:28,location:'Tokyo',product:'Life',source:'Advisor referral',referral:'AG-JP-014',ans3:'C',ans4:'No',needs:'Compare cover',consent:true});
  const lead=s.leads[0];
  async function receive(value,reference){
    go('lead',lead.id);document.querySelector('[data-command=demo-mode]').click();
    document.querySelector('.jp-demo-score').open=true;
    await submit('demo-score',{score:value,reference},document.querySelector('[data-demo-lead]'));
    await new Promise(r=>setTimeout(r,230));
  }
  await receive(.78,'Source fixture 01');
  go('reviews');const queued=document.querySelector('main').innerText.includes('Source fixture 01');
  go('review-detail',lead.id);
  await submit('verify-score',{decision:'return',note:'Incorrect row.'});
  const held=lead.score==null&&lead.scoreStatus==='disputed'&&!lead.messages.length;
  await receive(.82,'Source fixture 02');go('review-detail',lead.id);
  await submit('verify-score',{decision:'accept',note:'Matched quote and source row.'});
  await submit('review',{scenario:'S1',note:'Persona confirmed.'});
  go('handoff',lead.id);
  const restricted=!document.querySelector('[name=advisor]')&&document.querySelector('main').innerText.includes('currently ineligible');
  await submit('allocate',{decision:'hold',note:'Tokyo location does not match Osaka sharing advisor.'});
  const holdOwner=lead.stage==='Allocation hold'&&!lead.advisor&&lead.score===.82&&lead.verifiedScore.reviewer==='Aiko Tanaka';
  go('applications','JP-1016');
  await submit('application-followup',{note:'Request the outstanding identity document.'});
  const app=s.applications.find(a=>a.lead==='JP-1016');
  const owned=app.followUp.owner==='advisor-tokyo'&&app.followUp.status==='Open'&&app.followUp.dueAt;
  await submit('complete-followup',{note:'Document requested.'});
  const separate=app.followUp.status==='Completed'&&app.outcome==='Pending';
  go('customers','JP-1009');
  await submit('servicing-signal',{type:'cost',reference:'SVC-427',note:'Customer asked to review premiums.'});
  const recommendation=document.querySelector('[data-tour=customer-intent]').innerText.includes('Suggested conversation · Retention');
  await submit('customer',{journey:'Retention',note:'Discuss the premium concern.'});
  const journey=s.journeys.at(-1);
  const preserved=journey.evidence.includes('SVC-427')&&journey.evidence.includes('review premiums');
  const brief=[...document.querySelectorAll('form[data-kind=customer-handoff]')].find(f=>f.elements.caseId.value===journey.id);
  await submit('customer-handoff',{decision:'accept',advisor:'advisor-tokyo',note:'Servicing purpose confirmed.'},brief.parentElement);
  const sales=s.applications.filter(a=>a.outcome==='Sale').length;
  go('handoff',journey.lead);await submit('customer-outcome',{resultType:'Retention confirmed',note:'Customer confirmed continuation.'});
  const outcome=journey.resultType==='Retention confirmed'&&journey.outcome==='Complete'&&sales===s.applications.filter(a=>a.outcome==='Sale').length;
  return {queued,held,restricted,holdOwner,owned:!!owned,separate,recommendation,preserved,outcome};
}
test('Source correction, referral ownership, delayed follow-up and servicing outcome',()=>{
  const run=spawnSync(process.execPath,['dev/smoke.js','--port','9728','--eval','('+exerciseDecisions.toString()+')()','index.html'],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:120000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const [report]=JSON.parse(run.stdout);assert.deepEqual(report.errors,[]);
  assert.deepEqual(report.eval,{queued:true,held:true,restricted:true,holdOwner:true,owned:true,separate:true,recommendation:true,preserved:true,outcome:true});
});
