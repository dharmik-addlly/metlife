const test=require('node:test');
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const path=require('node:path');
const root=path.resolve(__dirname,'..');
function browser(expression,pages,port,width=1440){
  const run=spawnSync(process.execPath,['dev/smoke.js', '--acknowledge-setup','--fresh','--port',String(port),'--width',String(width),'--height','1000','--wait','500','--eval',expression,...pages],{cwd:root,encoding:'utf8',maxBuffer:16e6,timeout:120000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  return JSON.parse(run.stdout).map(row=>{
    assert.deepEqual(row.errors,[],row.page);assert.deepEqual(row.warnings,[],row.page);
    assert.equal(row.overflowX,false,row.page);assert.equal(row.eval?.evalError,undefined,JSON.stringify(row.eval));
    return row.eval;
  });
}
const routes=[
  'index.html?view=sign-in&u=1', 'systems.html?u=1',
  ...['start','people','repository'].map(step=>'new-system.html?step='+step+'&u=1'),
  'context.html?view=conversation&at=setup.created', 'context.html?view=analysis&at=context.ready',
  'context.html?view=package&at=context.documents','requirements.html?view=review&at=requirements.review',
  'data.html?view=sources&at=data.sources','data.html?view=mapping&at=data.mapping',
  'data.html?view=flow&at=data.model','data.html?view=model&at=data.model',
  'design.html?view=architecture&at=design.done','cases.html?view=cases&at=design.done',
  'interactive-prototype.html?view=prototype&at=design.done','synthetic-data.html?view=data&at=plan.ready',
  'plan.html?view=plan&at=plan.ready','build.html?view=build&at=build.review&delivery=built',
  'test.html?view=final&at=test.fixed&delivery=passed','test.html?view=evidence&at=test.evidence&delivery=evidence',
  'test.html?view=handover&at=test.approved&delivery=handover',
  'prototype.html?jpScreen=capture&at=design.done','workspace.html?u=1','approvals.html?u=1'
].map(route=>route+'&sys=jp-newsletter&coach=0&freeze=1');

for(const width of [1440,390])test('context explanations cover the delivery pages and remain read-only ('+width+'px)',()=>{
  const rows=browser(`(async()=>{
    const A=AIAE,root=document.querySelector('#app'),count=root.querySelectorAll('.c-context-help').length;
    A.contextHelp.enhance(root);A.contextHelp.enhance(root);
    const trigger=[...root.querySelectorAll('.c-context-help')].find(el=>el.getBoundingClientRect().height>0);
    const before=JSON.stringify(A.store.get()),sameCount=count===root.querySelectorAll('.c-context-help').length;
    trigger.focus();trigger.click();await new Promise(r=>setTimeout(r,30));
    const panel=document.querySelector('.c-context-help-panel'),bounds=panel.parentElement.getBoundingClientRect();
    const expanded=trigger.getAttribute('aria-expanded')==='true',text=panel.textContent.trim().length>40;
    panel.querySelector('[aria-label="Close explanation"]').click();await new Promise(r=>setTimeout(r,30));
    return {count,sameCount,expanded,text,fits:bounds.left>=0&&bounds.right<=innerWidth&&bounds.top>=0&&bounds.bottom<=innerHeight+1,
      unchanged:before===JSON.stringify(A.store.get()),closed:!document.querySelector('.c-context-help-panel'),
      noNested:[...root.querySelectorAll('.c-context-help')].every(el=>!el.parentElement.closest('button,a,label'))};
  })()`,routes,width===1440?9811:9812,width);
  rows.forEach((row,i)=>{assert.ok(row.count>0,routes[i]);for(const key of ['sameCount','expanded','text','fits','unchanged','closed','noNested'])assert.equal(row[key],true,key+' '+routes[i]);});
});

test('help inside a dialog preserves drafts, does not submit, and Escape closes only the explanation',()=>{
  const rows=browser(`(async()=>{
    const A=AIAE,wait=()=>new Promise(r=>setTimeout(r,40));let submitted=0;
    const modal=A.ui.modal.open({title:'Review task details',body:A.ui.input({id:'help-draft',label:'Description',name:'description',value:'Keep this draft',required:true}),primary:'Save',secondary:'Cancel',onPrimary:()=>{submitted++;return false;}});
    await wait();const d=modal.el,trigger=d.querySelector('.c-context-help-label .c-context-help');
    trigger.focus();trigger.click();await wait();
    const panel=d.querySelector('.c-context-help-panel'),bounds=panel.parentElement.getBoundingClientRect(),fits=bounds.left>=0&&bounds.right<=innerWidth&&bounds.top>=0&&bounds.bottom<=innerHeight+1;
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));await wait();
    const retained=d.open&&d.querySelector('input').value==='Keep this draft'&&!d.querySelector('.c-context-help-panel'),focus=document.activeElement===trigger;
    modal.close();await wait();return {submitted,retained,focus,fits};
  })()`,['plan.html?sys=jp-newsletter&view=plan&at=plan.ready&u=1&coach=0'],9813,390);
  assert.deepEqual(rows[0],{submitted:0,retained:true,focus:true,fits:true});
});

test('the Japan enquiry form has field-specific help and preserves its label associations',()=>{
  const [row]=browser(`(()=>{
    const input=document.querySelector('.jp-field [name="source"]'),label=document.querySelector('label[for="'+input.id+'"]');
    const trigger=label.parentElement.querySelector('.c-context-help');trigger.click();
    const text=document.querySelector('.c-context-help-panel').textContent;
    const associated=[...document.querySelectorAll('.jp-field > .c-context-help-label > label')].every(label=>label.control===label.closest('.jp-field').querySelector('input,select,textarea'));
    return {associated,specific:/enquiry originated/.test(text),fields:document.querySelectorAll('.jp-field .c-context-help').length};
  })()`,['prototype.html?sys=jp-newsletter&jpScreen=capture&at=design.done&u=1&coach=0'],9814);
  assert.equal(row.associated,true);assert.equal(row.specific,true);assert.ok(row.fields>=10);
});
