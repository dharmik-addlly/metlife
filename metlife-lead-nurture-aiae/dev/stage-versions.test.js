const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

const pages = [
  ['context','analysis','context.ready'],
  ['context','conversation','setup.created'],
  ['context','package','context.documents'],
  ['requirements','review','requirements.review'],
  ['data','mapping','data.mapping'],
  ['data','flow','data.mapping'],
  ['data','model','data.model'],
  ['design','architecture','design.done'],
  ['cases','cases','design.done'],
  ['interactive-prototype','prototype','synthetic.approved'],
  ['synthetic-data','data','synthetic.review'],
  ['plan','plan','plan.review'],
  ['build','build','build.review&delivery=built'],
  ['test','final','test.evidence&delivery=evidence'],
  ['test','handover','test.evidence&delivery=handover'],
  ['test','uat-responses','test.evidence&delivery=handover']
].map(([page, view, at]) => page + '.html?sys=jp-newsletter&view=' + view + '&at=' + at + '&u=1&coach=0');

function smoke(expression, port, width, targets) {
  const run = spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--wait','850','--eval',expression,...targets],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:10*1024*1024,timeout:120000});
  assert.equal(run.status,0,run.stderr+run.stdout);
  return JSON.parse(run.stdout);
}

test('lifecycle versions share the stage description row', () => {
  const reports = smoke(`(async () => {
    for (let attempt = 0; attempt < 80 && !window.AIAE?.booted; attempt++) {
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    const picker = document.querySelector('main select.s-stage-version');
    const header = document.querySelector('.s-sysheader__name');
    const row = document.querySelector('main .s-stage-description');
    const description = row?.querySelector('p');
    const a = picker?.getBoundingClientRect(), b = row?.getBoundingClientRect(), c = description?.getBoundingClientRect();
    const footer=document.querySelector('main .c-review-footer:has(.c-btn--approve)');
    const footerStyle=footer && getComputedStyle(footer);
    const main=document.querySelector('main').getBoundingClientRect(), foot=footer?.getBoundingClientRect();
    const visible = selector => [...document.querySelectorAll('main ' + selector)].filter(el=>el.checkVisibility()&&!el.closest('.sr-only'));
    const headingTexts=[...visible('h1'),...visible('h2')].map(el=>el.textContent.trim().toLowerCase());
    const stageNames=['context review','business flow','infrastructure architecture','ai architecture',
      'synthetic data','implementation plan','build','application testing','handover','uat responses'];
    const repeatedTitles=visible('h1').map(el=>el.textContent.trim().toLowerCase()).filter(title=>headingTexts.filter(text=>text===title).length>1);
    return {description:description?.textContent.trim(),label:picker?.getAttribute('aria-label'),text:picker?.selectedOptions[0]?.textContent,
      insideStage:!!row?.closest('.s-content'),actionHeading:header?.textContent.trim()!==AIAE.ctx().sys.name,
      alignedRight:!picker || !!(a?.width && Math.abs(a.right-b.right)<2 && (!c || c.left<a.left && c.top<a.bottom)),
      descriptionPosition:row && getComputedStyle(row.parentElement).position,
      sharedFooter:!footer || (footerStyle.borderRadius==='0px' && footerStyle.paddingBlock==='16px' &&
        Math.abs(foot.left-main.left)<2 && Math.abs(foot.right-main.right)<2 && Math.abs(foot.bottom-innerHeight)<2),
      repeatedTitles,
      repeatedStageNames:headingTexts.filter(title=>stageNames.includes(title)),
      introHelp:!!row?.querySelector('.c-context-help'),
      redundantRequirementsControls:AIAE.ctx().pageKey==='requirements'&&(
        !!row.querySelector('a[href*="context.html"]')||/\\bDraft\\b/.test(row.textContent)||!!document.querySelector('.s-viewtabs [role=tab]')),
      total:document.querySelectorAll('.s-stage-version').length};
  })()`,9766,1440,pages);
  for (const report of reports) {
    assert.deepEqual(report.errors,[],report.page);
    assert.match(report.eval.label,/ version$/,JSON.stringify({page:report.page,evaluation:report.eval}));
    assert.match(report.eval.text,/^Version \d+ \(latest\)$|^No saved version$/);
    assert.match(report.eval.description, /[.!?]$/, report.page);
    assert.equal(report.eval.insideStage,true);
    assert.equal(report.eval.actionHeading,true);
    assert.equal(report.eval.alignedRight,true,report.page);
    assert.equal(report.eval.descriptionPosition,'static',report.page);
    assert.equal(report.eval.sharedFooter,true,report.page);
    assert.deepEqual(report.eval.repeatedTitles,[],report.page);
    assert.deepEqual(report.eval.repeatedStageNames,[],report.page);
    assert.equal(report.eval.introHelp,false,report.page);
    assert.equal(report.eval.redundantRequirementsControls,false,report.page);
    assert.equal(report.eval.total,1);
  }
});

test('Context Review opens a saved read-only version and returns to the live review on mobile', () => {
  const [report] = smoke(`(() => {
    const A=AIAE, ctx=A.ctx(), sys=ctx.sys;
    const liveDraft=A.contextKit.packageDraft(sys,ctx.content('context'));
    const archived={number:1,areas:[{title:'Earlier business scope',text:'Advisors received only newsletter leads.'}]};
    sys.context.packageVersions=[archived,{...liveDraft,number:2}];
    A.rerender();
    const pick=()=>document.querySelector('.s-stage-version');
    const choose=value=>{const el=pick();el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}));};
    const before=JSON.stringify(sys);
    const live=pick().selectedOptions[0].textContent;
    choose('package:1');
    const snapshot=document.querySelector('.s-stage-snapshot');
    const readOnly=!!snapshot && snapshot.textContent.includes('Advisors received only newsletter leads.') &&
      !document.querySelector('[data-action="ctx-pkg-approve"]');
    const selected=pick().selectedOptions[0].textContent;
    const useButton=document.querySelector('[data-action=shell-use-stage-version]');
    const blue=useButton?.classList.contains('c-btn--primary')&&useButton.textContent.trim()==='Use this Version';
    choose('package:2');
    return {live,selected,readOnly,blue,restored:!document.querySelector('.s-stage-snapshot') && !!document.querySelector('.p-context-package-doc'),
      unchanged:before===JSON.stringify(sys),fits:document.documentElement.scrollWidth<=innerWidth+1};
  })()`,9769,390,[pages[0]]);
  assert.deepEqual(report.errors,[]);
  assert.deepEqual(report.eval,{live:'Version 2 (latest)',selected:'Version 1',readOnly:true,blue:true,restored:true,unchanged:true,fits:true});
});

test('Use this Version brings a previous requirement forward as a new review draft', () => {
  const [report] = smoke(`(async () => {
    const A=AIAE, R=A.requirementsModel, sys=A.ctx().sys, id=sys.id;
    A.preview=false;
    A.jobs.stopTimers();
    const requirement=R.active(sys)[0], original=requirement.title, reqId=requirement.id;
    const earlier=R.saveVersion(sys,A.ctx().user.id,'Original version',{refresh:true});
    requirement.title='Changed title in a later draft';
    const later=R.saveVersion(sys,A.ctx().user.id,'Later version',{refresh:true});
    A.rerender();
    const pick=document.querySelector('main .s-stage-version');
    pick.value=String(earlier.number);
    pick.dispatchEvent(new Event('change',{bubbles:true}));
    document.querySelector('[data-action=shell-use-stage-version]').click();
    document.querySelector('dialog[open] [data-value=primary]').click();
    await new Promise(resolve=>setTimeout(resolve,350));
    const current=A.store.sys(id), version=R.latestVersion(current);
    return {restored:R.findItem(current,reqId).title===original, newVersion:version.number===later.number+1,
      laterPreserved:current.requirements.versions.find(v=>v.number===later.number).items.find(item=>item.id===reqId).title==='Changed title in a later draft',
      latestSelected:document.querySelector('main .s-stage-version').value===String(version.number),
      approve:!!document.querySelector('[data-action=req-approve-version]')};
  })()`,9770,1440,[pages[3]]);
  assert.deepEqual(report.errors,[]);
  assert.deepEqual(report.eval,{restored:true,newVersion:true,laterPreserved:true,latestSelected:true,approve:true});
});
