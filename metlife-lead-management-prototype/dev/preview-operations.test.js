const test=require('node:test');
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const path=require('node:path');

async function verifyPreviewScreens(){
  const A=window.AIAE,J=A.japanPrototype,go=(screen,id)=>J.go(A.ctx(),screen,id);
  const form=kind=>document.querySelector('form[data-kind="'+kind+'"]');
  async function submit(kind,values){
    const f=form(kind);
    if(!f)throw Error('Missing '+kind);
    for(const [key,value] of Object.entries(values)){
      const input=f.elements.namedItem(key);
      if(input.type==='checkbox')input.checked=value;else input.value=value;
    }
    f.requestSubmit();await A.productLoading.idle();
    const error=f.querySelector('.jp-form-error')?.textContent;
    if(f.isConnected&&error)throw Error(kind+': '+error);
  }
  async function signIn(email){await submit('login',{email,password:'Demo123!'});}
  function change(command,value){
    const el=document.querySelector('select[data-command="'+command+'"]');
    el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}));
  }
  await signIn('admin@example.test');
  const s=J.state(A.ctx());
  change('label-language','ja');const japanese=document.querySelector('.jp-sidebar nav button').textContent.includes('ダッシュボード');
  change('label-language','en');
  document.querySelector('[data-command=notifications]').click();
  const tray=document.querySelector('dialog[open]');
  const notices=!!tray.querySelector('[data-command=notification-open]');
  tray.querySelector('[data-command=notification-read]').click();
  const marked=document.querySelector('[data-command=notifications]').getAttribute('aria-label').includes('0 unread');
  await new Promise(resolve=>setTimeout(resolve,220));
  document.querySelector('.jp-sidebar [data-screen=users]').click();await A.productLoading.idle();
  document.querySelector('[data-command=member-new]').click();
  await submit('member-create',{email:'ops.viewer@example.test',name:'Sample user',role:'Manager',access:'Active',password:'Initial-pass-1'});
  const openMember=()=>document.querySelector('[data-command=member-select][data-id="ops.viewer@example.test"]').click();
  openMember();await submit('member-edit',{name:'Updated viewer',role:'Viewer',access:'Inactive',password:'Changed-pass-2'});
  J.action(A.ctx(),{dataset:{command:'signout'}});
  const tryLogin=async(password)=>{const f=form('login');f.elements.email.value='ops.viewer@example.test';f.elements.password.value=password;f.requestSubmit();await A.productLoading.idle();return !!form('login')?.querySelector('.jp-form-error').textContent;};
  const inactiveBlocked=await tryLogin('Changed-pass-2');
  await signIn('admin@example.test');go('users');openMember();await submit('member-edit',{name:'Updated viewer',role:'Viewer',access:'Active'});
  go('profile');await submit('profile-edit',{name:'Operations administrator'});
  const profile=document.querySelector('main').textContent.includes('Operations administrator');
  go('settings');await submit('runtime',{intake:'manual',scan:'On',seconds:120,limit:10});
  if(form('scenario-demo'))throw Error('Demo generation is still in Settings');
  async function openDemoForm(){
    go('leads');
    document.querySelector('main [data-screen=capture]').click();await A.productLoading.idle();
    const header=document.querySelector('.jp-intake-sheet .jp-page-head'),button=header.querySelector('button[aria-controls="jp-demo-generator"]');
    const buttonBox=button.getBoundingClientRect(),titleBox=header.querySelector('h1').getBoundingClientRect();
    if(buttonBox.top>=titleBox.bottom||buttonBox.left<titleBox.right||Math.abs(header.getBoundingClientRect().right-buttonBox.right)>4)throw Error('Generator button is not at the right of the title');
    const enquiry=form('capture').elements.name;
    enquiry.value='Unsubmitted enquiry';
    button.click();button.click();
    if(form('scenario-demo').checkVisibility()||button.getAttribute('aria-expanded')!=='false'||enquiry.value!=='Unsubmitted enquiry')throw Error('Toggling the generator disturbed the enquiry');
    button.click();
    const demo=form('scenario-demo');
    if(!demo.checkVisibility()||demo.elements.scenario.options.length!==7||
       Array.from(demo.elements.count.options,o=>o.value).join(',')!=='1,2,3,4,5,6,7,8,9,10')throw Error('Missing scenario or batch size');
  }
  await openDemoForm();
  await submit('scenario-demo',{scenario:'S4',count:1});
  const dormant=s.leads[0];
  if(document.querySelector('.jp-register-row')?.dataset.id!==dormant.id)throw Error('Generated lead missing from register');
  go('settings');
  document.querySelector('[data-command=scan-dormant]').click();await A.productLoading.idle();
  const revival=dormant.stage==='Revival review'&&s.rules.scan.eligible>0;
  await openDemoForm();
  await submit('scenario-demo',{scenario:'S1',count:2});
  const leads=s.leads.slice(0,2),manual=leads.every(l=>l.stage==='New');
  go('campaigns');await submit('ops-batch',{scenario:'S1',count:2});
  const batch=s.lastOpsBatch.count===2&&leads.every(l=>l.stage==='Content review');
  go('activity');await submit('activity-query',{query:'ops.viewer@example.test'});
  const activity=document.querySelector('.jp-table tbody').innerText.includes('Access control');
  go('agents');change('agent-range','7');
  const report=s.ui.agentRange==='7'&&document.querySelector('.jp-table').innerText.includes('Leads touched');
  go('leads');change('register-agent','A5');
  const q=document.querySelector('[data-action=jp-search]');q.value=leads[0].email;q.dispatchEvent(new Event('input',{bubbles:true}));
  const matched=document.querySelectorAll('.jp-register-row').length===1&&document.querySelector('.jp-register-row').dataset.id===leads[0].id;
  J.action(A.ctx(),{dataset:{command:'signout'}});await signIn('advisor@example.test');
  go('reviews');await submit('review-query',{query:'S1'});
  const f=form('bulk-content');f.closest('details').open=true;
  const boxes=[...f.querySelectorAll('[name=draft]')].filter(b=>leads.some(l=>JSON.parse(decodeURIComponent(b.value))[0]===l.id));
  boxes.forEach(b=>b.checked=true);
  const stale=leads[0].messages.at(-1),original=stale.subject;
  stale.subject+=' changed';
  f.elements.facts.checked=true;f.elements.note.value='Check stale decision';
  f.requestSubmit();await A.productLoading.idle();
  const guarded=!!f.querySelector('.jp-form-error').textContent&&leads.every(l=>!l.messages.at(-1).approved);
  stale.subject=original;
  await submit('bulk-content',{facts:true,note:'Checked both recipients, draft copy and disclosures.'});
  const bulk=boxes.length===2&&leads.every(l=>l.messages.at(-1).approved)&&leads.every(l=>l.sent===0);
  go('review-detail',dormant.id);
  J.action(A.ctx(),{dataset:{command:'signout'}});const oldPasswordBlocked=await tryLogin('Initial-pass-1');await submit('login',{email:'ops.viewer@example.test',password:'Changed-pass-2'});
  go('users');const restricted=!document.querySelector('[data-screen=users], [data-command=member-new]') && !document.querySelector('.jp-app[data-screen-name=users]');
  go('settings');const access=inactiveBlocked&&oldPasswordBlocked&&restricted&&!form('member-edit')&&!form('runtime');
  return {notices,marked,japanese,guarded,profile,revival,manual,batch,activity,report,matched,bulk,access};
}
for(const width of [1440,390])test('Preview operations and role boundaries at '+width+'px',()=>{
  const r=spawnSync(process.execPath,['dev/smoke.js','--port',String(width===1440?9734:9735),'--width',String(width),'--eval','('+verifyPreviewScreens.toString()+')()','index.html'],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:120000});
  assert.equal(r.status,0,r.stdout+r.stderr);
  const [result]=JSON.parse(r.stdout);
  assert.deepEqual(result.errors,[]);
  assert.deepEqual(result.eval,{notices:true,marked:true,japanese:true,guarded:true,profile:true,revival:true,manual:true,batch:true,activity:true,report:true,matched:true,bulk:true,access:true});
});
