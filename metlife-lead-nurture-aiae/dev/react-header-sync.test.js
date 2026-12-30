const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');

const scenarios = [
  ['context','conversation','context.questions','Clarification questions'],
  ['context','analysis','context.ready','Context review'],
  ['requirements','review','requirements.review','Business requirements'],
  ['data','mapping','data.approved','Field mapping'],
  ['data','model','data.approved','ER diagram'],
  ['design','architecture','design.done','Architecture'],
  ['interactive-prototype','prototype','synthetic.approved','Interactive prototype'],
  ['system','audit','context.ready','Audit logs']
];
for (const width of [1440,1024,390]) test(`React page headings and sidebar navigation keep local controls usable (${width}px)`, () => {
  const expression = `(async () => {
    for(let attempt=0;attempt<150&&!document.querySelector('main .s-localtabs');attempt++)await new Promise(resolve=>setTimeout(resolve,40));
    const A=AIAE, ctx=A.ctx();
    const title=document.querySelector('.s-sysheader h1');
    const local=document.querySelector('main .s-localtabs');
    const modes=[...local.querySelectorAll('[role=tab]')].map(el=>el.textContent.trim());
    const active=[...document.querySelectorAll('.s-rail__sub[aria-current=page]')].map(el=>el.textContent.trim());
    const nav=document.querySelector('[data-region=tabs]');
    const result={heading:title?.textContent, h1:document.querySelectorAll('h1').length,
      labelled:document.querySelector('main').getAttribute('aria-labelledby')===title?.id,
      noHeaderTabs:nav.hidden && !nav.querySelector('[role=tab]'),
      noTabGap:document.querySelector('.s-shell').dataset.tabs==='',
      compact:document.querySelector('.s-sysheader').getBoundingClientRect().height<=64,
      active,modes,localWithinContent:!!local.closest('main .s-content'),
      versionControls:document.querySelectorAll('.s-stage-version').length,
      auditExport:ctx.view!=='audit'||[...document.querySelectorAll('.s-subhead button')].some(el=>el.textContent.includes('Export Excel')),
      clarificationForm:ctx.view!=='conversation'||!!document.querySelector('[data-tour=clarification-form]')};
    if(ctx.pageKey==='design') {
      document.querySelector('[data-action=arch-kind-view][data-kind=ai]').click();
      await new Promise(resolve=>setTimeout(resolve,120));
      result.modeAction=document.querySelector('.s-localtabs [aria-selected=true]')?.dataset.kind==='ai';
    }
    if(ctx.pageKey==='interactive-prototype') {
      document.querySelector('#s-viewtabs-admin').click();
      await new Promise(resolve=>setTimeout(resolve,120));
      result.modeAction=document.querySelector('#s-viewtabs-admin')?.getAttribute('aria-selected')==='true';
    }
    document.querySelector('.s-sysheader [data-action=shell-toggle-explorer]').click();
    result.files=A.shell.state().explorer;
    A.shell.openExplorer(false);
    document.querySelector('.s-sysheader [data-action=shell-toggle-ask]').click();
    result.conversation=A.shell.state().ask;
    A.shell.openAsk(false);
    return result;
  })()`;
  const pages=scenarios.map(([page,view,at])=>page+'.html?'+new URLSearchParams({sys:'jp-newsletter',view,at,u:'1',coach:'0'}));
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(13960+width),'--width',String(width),'--height','1000','--wait','700','--eval',expression,...pages],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:120000,maxBuffer:12e6});
  assert.equal(run.status,0,run.stdout+run.stderr);
  JSON.parse(run.stdout).forEach((row,index)=>{
    assert.deepEqual(row.errors,[],row.page);
    assert.equal(row.overflowX,false,row.page);
    const result=row.eval;
    assert.equal(result.evalError,undefined,row.page+': '+JSON.stringify(result));
    assert.equal(result.heading,scenarios[index][3],row.page);
    assert.equal(result.h1,1,row.page);
    for(const key of ['labelled','noHeaderTabs','noTabGap','compact','localWithinContent','auditExport','clarificationForm','files','conversation'])assert.equal(result[key],true,`${row.page}: ${key}`);
    if(['design','interactive-prototype'].includes(scenarios[index][0]))assert.equal(result.modeAction,true,row.page);
    if(scenarios[index][0]==='data')assert.deepEqual(result.active,[scenarios[index][3]],row.page);
    if(scenarios[index][0]==='design')assert.deepEqual(result.modes,['Infrastructure architecture','AI architecture']);
    if(scenarios[index][0]==='interactive-prototype')assert.deepEqual(result.modes,['Lead Gen form','Admin Portal']);
    if(scenarios[index][0]!=='system')assert.equal(result.versionControls,1,row.page);
  });
});
