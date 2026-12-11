const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
let steps;vm.runInNewContext(fs.readFileSync(path.join(root,'assets/js/data/tour-steps.js'),'utf8'),{window:{AIAE:{defineTourSteps(value){steps=value;}}}});
test('sidebar ticks completed tabs and reaches 100 even when sample checkpoints change',()=>{
  const ids=['T14','T30I','T30C','T45I','T56H'];
  const pages=['in-lead-nurturing','jp-newsletter'].flatMap(sys=>ids.map(id=>{const step=steps.find(s=>s.id===id);return `${step.page}.html?${new URLSearchParams({tourId:id,...step.params,sys,ws:sys.startsWith('in-')?'ws-in-digital-marketing':'ws-jp-digital-sales',preview:'1',freeze:'1',coach:'0',u:'1'})}`;}));
  const expr=`(()=>{const sys=AIAE.ctx().sys,before=JSON.stringify(sys),p=AIAE.lifecycle.progress(sys),row=document.querySelector('.s-rail__group[data-active="1"]');AIAE.tour.close();AIAE.rerender();return {id:AIAE.tour.activeStep()?.id,overall:p.overallPct,stagePct:p.stages[AIAE.stageByPage(AIAE.ctx().pageKey).key].pct,design:p.stages.design.status,allDone:AIAE.aiaeStages().every(s=>p.stages[s.key].pct===100&&p.stages[s.key].status==='done'),tabs:[...row.querySelectorAll('a.s-rail__sub[data-stage="'+AIAE.stageByPage(AIAE.ctx().pageKey).key+'"]')].map(a=>({view:new URL(a.href).searchParams.get('view'),status:a.dataset.status,check:!!a.querySelector('svg')})),after:AIAE.lifecycle.progress(sys).overallPct,unchanged:before===JSON.stringify(sys)};})()`;
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9940','--width','1440','--height','1000','--wait','750','--shots','/tmp/metlife-sidebar-QkmFULRU/shots','--eval',expr,...pages],{cwd:root,encoding:'utf8',timeout:90000,maxBuffer:12000000});
  const rows=JSON.parse(run.stdout);fs.writeFileSync('/tmp/metlife-sidebar-QkmFULRU/results.json',JSON.stringify(rows,null,2));
  assert.equal(run.status,0,JSON.stringify(rows.filter(r=>!r.ok)));
  rows.forEach((row,i)=>{const r=row.eval,id=ids[i%ids.length];assert.equal(r.unchanged,true);assert.equal(r.after,r.overall,'Hiding the tour must retain completion');
    if(id==='T14'){const v=r.tabs.find(v=>v.view==='analysis');assert.equal(v.status,'done');assert.equal(v.check,true);}
    if(id==='T30I'||id==='T30C'){assert.ok(r.stagePct>0);for(const view of ['sources','mapping','flow','model']){const v=r.tabs.find(v=>v.view===view);assert.equal(v.status,'done',view);assert.equal(v.check,true,view);}}
    if(id==='T45I')assert.equal(r.design,'done');
    if(id==='T56H'){assert.equal(r.overall,100);assert.equal(r.allDone,true);r.tabs.forEach(v=>{assert.equal(v.status,'done');assert.equal(v.check,true);});}
  });
});
