const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
const root=path.resolve(__dirname,'..'),id='token-usage-reference';
for(const [index,width] of [1440,1024,390].entries())test(`sample token usage reconciles and expands without changing saved work (${width}px)`,()=>{
 const expression=`(async()=>{
 const A=AIAE,c=A.ctx(),one=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)],pause=()=>new Promise(resolve=>setTimeout(resolve,150));
 if(c.params.setup){A.model.createSystem({id:'${id}',templateId:'jp-newsletter',overrides:{name:'Token usage reference',description:'A saved project used to check sample usage.'}});return {setup:true};}
 const before=JSON.stringify(c.sys),sample=one('.p-project-token-sample'),metric=key=>Number(one('[data-token-metric='+key+']').dataset.value);
 const metrics=all('[data-token-metric]').map(el=>({key:el.dataset.tokenMetric,value:el.dataset.value,text:el.querySelector('[aria-hidden=true]')?.textContent || el.querySelector('dd').textContent,top:el.getBoundingClientRect().top}));
 const phases=all('[data-token-stage]').map(row=>({key:row.dataset.tokenStage,input:row.dataset.inputTokens,output:row.dataset.outputTokens,total:row.dataset.totalTokens,partial:row.dataset.partial}));
 const shares=all('[data-stage-share]').map(el=>Number(el.dataset.stageShare));
 const result={sample:sample.textContent.includes('Sample data')&&sample.textContent.includes('not measured project usage'),metrics,phases,shares,
  exactAccessible:one('[data-token-metric=total] .sr-only').textContent==='12,671,860 tokens, partial count'&&one('[data-token-metric=total] [title]').title==='12,671,860 tokens, partial count',
  projectSummary:one('.p-project-summary dd').textContent===c.sys.name,
  noCacheCount:one('[data-token-metric=cached]').dataset.value===''&&one('[data-token-metric=cached] dd').textContent==='Not reported',
  noHandoverCount:one('[data-token-stage=handover]').dataset.totalTokens===''&&one('[data-token-stage=handover]').textContent.includes('No recorded usage'),
  partialProject:all('.p-project-token-summary sup').length===3,
  partialBuild:one('[data-token-stage=build]').dataset.partial==='true'&&one('[data-token-stage=build]').querySelectorAll('sup').length===3,
  fourGroups:all('[data-action=p-project-token-details]').length===4,
  pageFits:document.documentElement.scrollHeight<=innerHeight+1,
  tableContained:document.documentElement.scrollWidth<=innerWidth+1,
  mobileTableScroll:one('.p-project-token-table-wrap').scrollWidth>one('.p-project-token-table-wrap').clientWidth,
  closedInitially:all('.p-project-token-details').every(group=>group.hidden),details:[]};
 for(const key of ['requirements','design','validation','build']){
  let button=one('[data-phase='+key+']');const control=button.getAttribute('aria-controls');
  button.focus();button.click();await pause();
  button=one('[data-phase='+key+']');const group=document.getElementById(control),parent=one('[data-token-stage='+key+']'),children=[...group.querySelectorAll('[data-token-step]')];
  result.details.push({key,expanded:button.getAttribute('aria-expanded')==='true'&&!group.hidden,nativeButton:button.tagName==='BUTTON'&&button.type==='button',focus:document.activeElement===button,labels:children.map(row=>row.querySelector('th').textContent),reconciles:children.reduce((sum,row)=>sum+Number(row.dataset.inputTokens),0)===Number(parent.dataset.inputTokens)&&children.reduce((sum,row)=>sum+Number(row.dataset.outputTokens),0)===Number(parent.dataset.outputTokens)&&children.every(row=>Number(row.dataset.totalTokens)===Number(row.dataset.inputTokens)+Number(row.dataset.outputTokens))});
 }
 result.partialChild=all('[data-token-step=build]').filter(row=>row.dataset.partial==='true').map(row=>row.querySelector('th').textContent).join(',')==='Code build';
 result.frozenModel=before===JSON.stringify(c.sys);A.registry.pages.system.views.settings.render(A.ctx());result.pureRender=before===JSON.stringify(c.sys);
 for(const button of all('[data-action=p-project-token-details]')){const phase=button.dataset.phase;one('[data-phase='+phase+']').click();await pause();}
 result.collapsed=all('.p-project-token-details').every(group=>group.hidden)&&all('[data-action=p-project-token-details]').every(button=>button.getAttribute('aria-expanded')==='false');
 result.stillUnchanged=before===JSON.stringify(c.sys);
 return result;
 })()`;
 const pages=['systems.html?u=1&coach=0&setup=1','system.html?sys='+id+'&view=settings&section=token-usage&coach=0'];
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(19201+index),'--width',String(width),'--height','1000','--wait','1000','--eval',expression,...pages],{cwd:root,encoding:'utf8',timeout:90000,maxBuffer:12e6});assert.equal(run.status,0,run.stdout+run.stderr);
 const rows=JSON.parse(run.stdout);rows.forEach(row=>{assert.deepEqual(row.errors,[],row.page);assert.equal(row.overflowX,false,row.page);assert.equal(row.eval?.evalError,undefined,JSON.stringify(row.eval));});assert.equal(rows[0].eval.setup,true);
 const r=rows[1].eval;for(const key of ['sample','exactAccessible','projectSummary','noCacheCount','noHandoverCount','partialProject','partialBuild','fourGroups','pageFits','tableContained','closedInitially','partialChild','frozenModel','pureRender','collapsed','stillUnchanged'])assert.equal(r[key],true,width+': '+key);
 assert.deepEqual(r.metrics.map(metric=>[metric.key,metric.value,metric.text]),[['total','12671860','12.67M*'],['input','12036530','12.04M*'],['cached','','Not reported'],['output','635330','635.33K*']]);
 const recorded=r.phases.filter(phase=>phase.total!=='');assert.equal(recorded.reduce((sum,phase)=>sum+Number(phase.input),0),12036530);assert.equal(recorded.reduce((sum,phase)=>sum+Number(phase.output),0),635330);assert.equal(recorded.reduce((sum,phase)=>sum+Number(phase.total),0),12671860);assert.ok(recorded.every(phase=>Number(phase.total)===Number(phase.input)+Number(phase.output)));
 assert.deepEqual(r.phases.map(phase=>phase.key),['requirements','design','validation','build','handover','conversation']);assert.ok(Math.abs(r.shares.reduce((sum,share)=>sum+share,0)-1)<1e-12);
 r.details.forEach(group=>{assert.equal(group.expanded,true,group.key);assert.equal(group.focus,true,group.key);assert.equal(group.nativeButton,true,group.key);assert.equal(group.reconciles,true,group.key);});assert.deepEqual(r.details.map(group=>group.labels.length),[2,4,3,2]);
 if(width===390){assert.equal(r.mobileTableScroll,true);assert.ok(r.metrics[2].top>r.metrics[0].top);}else assert.equal(r.metrics[3].top,r.metrics[0].top);
});
