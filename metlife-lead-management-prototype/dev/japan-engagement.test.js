const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');

async function exerciseEngagement() {
  const A = window.AIAE, J = A.japanPrototype;
  const go = (screen,id) => J.go(A.ctx(),screen,id);
  async function submit(kind, values) {
    const form = document.querySelector('form[data-kind="'+kind+'"]');
    if (!form) throw Error('Missing '+kind);
    for (const [key,value] of Object.entries(values)) {
      const el = form.elements.namedItem(key);
      if (el.type==='checkbox') el.checked=value;
      else el.value=value;
    }
    form.requestSubmit();
    await A.productLoading.idle();
    if (form.querySelector('.jp-form-error')?.textContent) throw Error(form.innerText);
  }
  await submit('login',{email:'advisor@example.test',password:'Demo123!'});
  const s=J.state(A.ctx());
  if(s.rules.scoringPolicy!=='supplied')throw Error('New workspaces must use supplied scores');
  go('settings');await submit('settings',{scoringPolicy:'engagement'});
  go('capture');
  await submit('capture',{name:'Akira Test',email:'akira@example.test',phone:'090-0000-0099',age:28,location:'Tokyo',product:'Life',referral:'JP-TEST',ans3:'C',ans4:'No',needs:'Compare life cover.',consent:true});
  const l=s.leads[0];
  const checks={baseline:l.score===.40&&l.stage==='Content review'&&l.personaConfidence===.92,policy:s.rules.scoringPolicy==='engagement'};
  go('review-detail',l.id);
  const first=l.messages.at(-1);
  const ref=A.japanEmailCatalog.find(t=>t.id===first.templateId);
  checks.copy=first.language==='Japanese'&&first.subject===ref.sourceSubject&&first.text===ref.sourceText;
  await submit('review',{facts:true,note:'Recipient, subject and body checked'});
  function act(command, extra={}) {J.action(A.ctx(),{dataset:{command,id:l.id,...extra}});}
  go('lead',l.id);
  act('send');act('send');
  checks.sentOnce=l.sent===1&&first.scoreAtDelivery===.45;
  act('simulate-event',{event:'email_clicked',product:'Life'});
  checks.click=l.score===.65&&l.events.at(-1).clickedLabel==='Life';
  act('cadence');
  checks.early=l.messages.length===1;
  act('advance-cadence');
  document.dispatchEvent(new Event('visibilitychange'));
  checks.timer=l.stage==='Content review'&&l.messages.length===2;
  go('review-detail',l.id);
  await submit('review',{facts:true,note:'Second email checked independently'});
  go('lead',l.id);act('send');
  checks.edge=l.stage==='Score review'&&l.score===.70&&l.sent===2;
  go('reviews');const gate=document.querySelector('[data-command=review-gate][data-id=G5]');
  gate.click();checks.queue=document.querySelector('main').innerText.includes(l.name);
  go('review-detail',l.id);
  await submit('review',{decision:'hold',note:'Continue with the agreed cadence.'});
  act('run');checks.held=l.stage==='Contacted'&&l.score===.70;
  act('simulate-event',{event:'email_delivered'});
  checks.reevaluated=l.stage==='Score review'&&l.score===.72;
  go('review-detail',l.id);
  await submit('review',{decision:'approve',note:'Requested comparison merits advisor review.'});
  checks.promoted=l.stage==='Handoff review'&&l.score===.72&&l.history.filter(e=>e.agent==='G5'&&e.actor?.name==='Aiko Tanaka').length===2;
  go('settings');await submit('settings',{scoringPolicy:'supplied'});
  checks.feedRestored=l.stage==='Awaiting score'&&l.score==null&&l.sent===2&&first.scoreAtDelivery===.45;
  return checks;
}

test('Japan scoring, Japanese copy, cadence, G5 decisions and audit through the live controls',()=>{
  const run=spawnSync(process.execPath,['dev/smoke.js','--port','9753','--eval','('+exerciseEngagement.toString()+')()','index.html'],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:120000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const [report]=JSON.parse(run.stdout);
  assert.deepEqual(report.errors,[]);
  assert.deepEqual(report.eval,{baseline:true,policy:true,copy:true,sentOnce:true,click:true,early:true,timer:true,edge:true,queue:true,held:true,reevaluated:true,promoted:true,feedRestored:true});
});
