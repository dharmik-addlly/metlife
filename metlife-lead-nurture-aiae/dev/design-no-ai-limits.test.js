const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
test('AI architecture flows through access notes and review without a limits form',()=>{
 const pages=['jp-newsletter','in-lead-nurturing'].map(sys=>'design.html?'+new URLSearchParams({sys,view:'architecture',kind:'ai',at:'design.done',tourId:'T43AR',preview:'1',freeze:'1',coach:'0',u:'1'}));
 const expression=`(async()=>{
 const before=JSON.stringify(AIAE.ctx().sys),removed=!document.querySelector('.p-limits,[data-tour="ai-limits"],form[data-form="design-ai-limits"]')&&!/AI limits|operating limits/i.test(document.body.textContent);
 const access=!!document.querySelector('[data-action="design-access-open"]'),review=document.querySelector('[data-action="design-review-open"]');review.click();
 const dialog=document.querySelector('dialog[open]'),clearConfirmation=!/AI limits|usage limits/i.test(dialog.textContent);dialog.querySelector('form').requestSubmit();await new Promise(r=>setTimeout(r,250));
 const next=document.querySelector('[data-tour="architecture-review"] a.c-btn--primary');
 return {removed,access,clearConfirmation,reviewed:!!next&&new URL(next.href).searchParams.get('view')==='prototype',unchanged:before===JSON.stringify(AIAE.ctx().sys),missing:AIAE.tour.missingTargets()};
 })()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9962','--width','1440','--height','1000','--wait','900','--eval',expression,...pages],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:60000,maxBuffer:12000000});
 assert.equal(run.status,0,run.stdout+run.stderr);
 for(const row of JSON.parse(run.stdout)){for(const key of ['removed','access','clearConfirmation','reviewed','unchanged'])assert.equal(row.eval[key],true,key+': '+JSON.stringify(row.eval));assert.deepEqual(row.eval.missing,[]);}
});
