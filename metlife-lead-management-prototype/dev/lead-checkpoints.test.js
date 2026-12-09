const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');

async function exerciseJourney() {
  const A = window.AIAE, J = A.japanPrototype;
  const go = (screen,id) => J.go(A.ctx(),screen,id);
  const one = selector => document.querySelector(selector);
  const idle = () => A.productLoading.idle();
  async function click(selector) {
    const el = one(selector);
    if (!el || el.disabled) throw Error('Unavailable control '+selector);
    el.click();
    await idle();
  }
  async function submit(kind,values,scope=document) {
    const form = scope.querySelector('form[data-kind="'+kind+'"]');
    if (!form) throw Error('Missing form '+kind);
    for (const [name,value] of Object.entries(values)) {
      const input = form.elements.namedItem(name);
      if (input.type==='checkbox') input.checked=value;
      else input.value=value;
    }
    form.requestSubmit();
    await idle();
    const error=form.querySelector('.jp-form-error').textContent;
    if(error) throw Error(kind+' '+error);
  }
  await submit('login',{email:'advisor@example.test',password:'Demo123!'});
  const state = J.state(A.ctx());
  const nav = one('.jp-sidebar');
  if (innerWidth<1024) await click('[data-command=nav-open]');
  const navLabels=Array.from(nav.querySelectorAll('nav button'),button=>button.getAttribute('aria-label'));
  const visible=nav.checkVisibility(), light=getComputedStyle(nav).backgroundColor;
  await click('.jp-sidebar [data-screen=campaigns]');
  await click('main [data-screen=email-library]');
  await click('[data-command=theme]');
  const dark=getComputedStyle(one('.jp-sidebar')).backgroundColor;
  const refCount=one('.jp-template-library').children.length;
  await click('[data-screen=email-library][data-id=new]');
  await submit('template-edit',{name:'Young professional follow-up',scenario:'S1',number:2,subject:'Second email for {{name}}',text:'Hello {{name}}, would you like to discuss {{product}}?'});
  const template=state.emailTemplates[0];
  go('settings');
  await submit('settings',{scoringPolicy:'supplied'});
  const scenario=one('input[name=scenario][value=S1]').closest('details');
  scenario.open=true;
  await submit('scenario-rules',{days:2,limit:2},scenario);
  go('capture');
  await submit('capture',{name:'Test Maya',email:'test-maya@example.test',phone:'090-0000-2099',location:'Tokyo',product:'Life',source:'Campaign',referral:'AG-TEST',age:28,ans3:'C',ans4:'No',needs:'Review affordable cover',consent:true});
  const lead=state.leads[0];
  go('lead',lead.id);
  const journeyVisible=!!one('.jp-journey-checkpoint');
  async function score(value,reference) {
    await click('[data-command=demo-mode]');
    await submit('demo-score',{score:value,reference},one('dialog[open]'));
    await new Promise(resolve=>setTimeout(resolve,220));
  }
  await score(.45,'Test feed 1');
  await submit('verify-score',{decision:'accept',note:'Verified the original extract.'});
  go('review-detail',lead.id);
  await submit('review',{scenario:'S1',note:'Persona confirmed'});
  const first=lead.messages[0];
  await submit('review',{facts:true,note:'First message checked'});
  go('lead',lead.id);
  await click('[data-command=send]');
  const waitEnforced=one('[data-command=cadence]').disabled;
  J.action(A.ctx(),{dataset:{command:'cadence',id:lead.id}});
  const tooEarly=lead.messages.length===1;
  await click('[data-command=advance-cadence]');
  await click('[data-command=cadence]');
  const second=lead.messages[1], independent=second.status==='Draft'&&!second.approved;
  go('review-detail',lead.id);
  await submit('draft-source',{source:'new'});
  const compose=second.origin==='New copy'&&!second.templateId;
  await submit('draft-source',{source:template.id});
  const personalized=second.subject==='Second email for Test Maya'&&second.text.includes('Life');
  go('email-library',template.id);
  await submit('template-edit',{availability:'Archived',subject:'Revised subject'});
  const snapshot=second.templateRevision===1&&second.subject==='Second email for Test Maya'&&template.revision===2&&!template.active;
  go('review-detail',lead.id);
  await submit('review',{facts:true,note:'Second message checked independently'});
  go('lead',lead.id);
  await click('[data-command=send]');
  await score(.80,'Test feed 2');
  const result={visible,light,dark,navLabels,refCount,journeyVisible,waitEnforced,tooEarly,independent,compose,personalized,snapshot,
    firstFromLibrary:first.templateId==='S1_young_prof_email1',sent:lead.sent,stage:lead.stage,score:second.lastScore?.value,
    handoff:!!one('.jp-status-copy [data-screen=handoff]'),noFollowup:!one('[data-command=cadence]')};
  return result;
}

for(const width of [1440,390])test('Lead checkpoints, template revisions and navigation at '+width+'px',()=>{
  const expression='('+exerciseJourney.toString()+')()';
  const run=spawnSync(process.execPath,['dev/smoke.js','--width',String(width),'--port',String(width===1440?9732:9733),'--eval',expression,'index.html'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:120000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const [report]=JSON.parse(run.stdout);
  assert.deepEqual(report.errors,[]);
  assert.deepEqual(report.eval,{visible:true,light:'rgb(255, 255, 255)',dark:'rgb(22, 22, 24)',navLabels:['Dashboard','Leads','Agents','Campaigns','Human reviews','Analytics','Settings'],
    refCount:30,journeyVisible:true,waitEnforced:true,tooEarly:true,independent:true,compose:true,personalized:true,snapshot:true,firstFromLibrary:true,sent:2,stage:'Handoff review',score:.8,handoff:true,noFollowup:true});
});
