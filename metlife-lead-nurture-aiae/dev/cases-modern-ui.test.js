const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
for(const width of [1440,390])test(`Test Cases search, filtering, details and historical snapshots (${width}px)`,()=>{
 const expression=`(async()=>{
  const A=AIAE,R=A.requirementsModel,ctx=A.ctx(),s=ctx.sys,groups=R.draftCaseGroups(s),all=R.caseItems({groups}),before=JSON.stringify(s),wait=()=>new Promise(r=>setTimeout(r,240));
  const rows=()=>[...document.querySelectorAll('.cases-row')],initial=rows()[0].dataset.case;
  const features=()=>[...document.querySelectorAll('.cases-feature')];
  const grouped=features().length===groups.length&&groups.every((group,index)=>{
    const feature=features()[index];
    const ids=group.scenarios.flatMap(scenario=>scenario.cases.map(item=>item.testId));
    return feature.dataset.feature===group.reqId&&feature.querySelector('.cases-feature-title').textContent===group.reqTitle&&
      [...feature.querySelectorAll('.cases-row')].map(row=>row.dataset.case).join()===ids.join()&&
      feature.querySelector('.cases-feature-count').textContent===ids.length+' cases';
  });
  const heading=feature=>feature.querySelector('[data-action="cases-toggle-feature"]');
  const isOpen=feature=>!document.getElementById(heading(feature).getAttribute('aria-controls')).hidden;
  const startsCollapsed=features().every(feature=>!isOpen(feature));
  heading(features()[0]).click();heading(features()[1]).click();
  const bothOpen=isOpen(features()[0])&&isOpen(features()[1]);
  heading(features()[0]).click();
  const independentFeatures=bothOpen&&!isOpen(features()[0])&&isOpen(features()[1]);
  const clean=!document.querySelector('.p-reqcases-cover,.p-reqcases-coverage,.p-reqcases-protection,.p-reqcases-uat,.p-reqcases-reviewers'),oneDecision=document.querySelectorAll('main [data-action=cases-request-changes]').length===1&&document.querySelectorAll('main [data-action=cases-approve-version]').length===1;
  const bulk=()=>document.querySelector('[data-action=cases-toggle-all]');bulk().click();
  const expandedAll=features().every(isOpen)&&rows().length===all.length&&rows().every(row=>row.getAttribute('aria-expanded')==='true')&&document.querySelectorAll('.cases-panel .test-case-detail').length===all.length;
  bulk().click();const collapsedAll=features().every(feature=>!isOpen(feature))&&rows().every(row=>row.getAttribute('aria-expanded')==='false');
  const search=document.querySelector('[data-cases-search]');search.value=all[13].testId;search.dispatchEvent(new Event('input',{bubbles:true}));const searched=features().length===1&&isOpen(features()[0])&&rows().length===1&&rows()[0].dataset.case===all[13].testId&&document.activeElement!==null;
  search.value='no-case-matches-this';search.dispatchEvent(new Event('input',{bubbles:true}));
  document.querySelector('[data-action=cases-clear-filter]').click();
  const resetBeforeEdits=rows().length===all.length&&search.value===''&&document.activeElement===search;
  const req=document.querySelector('[data-filter=requirement]'),type=document.querySelector('[data-filter=type]');req.value=groups.at(-1).reqId;req.dispatchEvent(new Event('change',{bubbles:true}));type.value='permission';type.dispatchEvent(new Event('change',{bubbles:true}));
  const expected=all.filter(item=>item.reqId===req.value&&item.caseType==='permission');const filtered=features().length===1&&features()[0].dataset.feature===req.value&&isOpen(features()[0])&&rows().length===expected.length&&rows().every(row=>expected.some(item=>item.testId===row.dataset.case));
  const item=all.find(item=>item.testId===rows()[0].dataset.case);rows()[0].click();await wait();const panel=document.querySelector('.cases-panel:not([inert]) .test-case-detail');
  const detail=!!panel&&panel.querySelector('.test-case-expected p').textContent===item.expected&&panel.textContent.includes(item.inputs)&&panel.querySelectorAll('ol li').length===item.steps.length;
  const edit=()=>document.querySelector('[data-action=cases-edit-open]'),del=()=>document.querySelector('[data-action=cases-delete-open]');
  edit().click();let dlg=document.querySelector('dialog[open]');dlg.querySelector('[name=expected]').value='Revised expected result';dlg.querySelector('[type=submit]').click();await wait();
  const edited=document.querySelector('.cases-panel:not([inert]) .test-case-expected p').textContent==='Revised expected result';
  const count=rows().length;del().click();document.querySelector('dialog[open] [data-value=secondary]').click();await wait();const cancelled=rows().length===count;
  del().click();document.querySelector('dialog[open] [type=submit]').click();await wait();const deleted=rows().length===count-1;
  const historyUnchanged=JSON.stringify(s)===before;
  const currentSearch=document.querySelector('[data-cases-search]');currentSearch.value='no-matching-case-xyz';currentSearch.dispatchEvent(new Event('input',{bubbles:true}));const empty=!!document.querySelector('.cases-empty')&&rows().length===0;document.querySelector('[data-action=cases-clear-filter]').click();const cleared=rows().length===all.length-1&&document.querySelector('[data-cases-search]').value==='';
  // Historical reading must use the signed snapshot, never the later draft wording.
  const current=A.util.clone(groups),draft=A.util.clone(groups),signed=A.util.clone(groups);draft[0].scenarios[0].cases[0].expected='Later draft expected result';signed[0].scenarios[0].cases[0].expected='Approved snapshot expected result';
  s.requirements.cases=Object.assign({},s.requirements.cases,{versions:[{number:1,projectId:s.id,groups:current},{number:2,projectId:s.id,groups:draft}],approvals:{1:{groups:signed}}});A.rerender();
  const version=document.querySelector('[data-action=cases-version-view]');version.value='1';version.dispatchEvent(new Event('change',{bubbles:true}));heading(features()[0]).click();rows()[0].click();
  const signedSnapshot=document.querySelector('.cases-panel:not([inert]) .test-case-expected p').textContent==='Approved snapshot expected result';await wait();
  const historicalReadOnly=!!document.querySelector('.cases-approval .c-btn--approve[aria-disabled=true]');document.querySelector('[data-action=cases-request-changes]').click();
  const link=document.querySelector('.s-ask__document'),linkedChanges=!!link&&link.textContent.includes('Version 1')&&link.getAttribute('href').includes('caseSet=1');A.shell.openAsk(false);A.jobs.stopTimers();
  return {grouped,startsCollapsed,independentFeatures,clean,oneDecision,expandedAll,collapsedAll,edited,cancelled,deleted,searched,resetBeforeEdits,filtered,detail,historyUnchanged,empty,cleared,signedSnapshot,historicalReadOnly,linkedChanges};
 })()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(width===1440?9606:9607),'--width',String(width),'--height','1200','--wait','650','--shots','/tmp/metlife-cases-ui','--eval',expression,'cases.html?sys=jp-newsletter&view=cases&at=design.done&u=1&coach=0'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:10e6});
 assert.equal(run.status,0,run.stdout+run.stderr);for(const row of JSON.parse(run.stdout)){assert.deepEqual(row.errors,[]);assert.deepEqual(row.warnings,[]);assert.equal(row.overflowX,false);assert.equal(row.eval.evalError,undefined,JSON.stringify(row.eval));for(const [key,value]of Object.entries(row.eval))assert.equal(value,true,key);}
});
