const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

const pages = [
  ['context','analysis','context.ready'],
  ['context','conversation','setup.created'],
  ['context','package','context.documents'],
  ['requirements','review','requirements.review'],
  ['data','sources','data.sources'],
  ['data','mapping','data.mapping'],
  ['data','flow','data.mapping'],
  ['data','model','data.model'],
  ['design','architecture','design.done'],
  ['cases','cases','design.done'],
  ['interactive-prototype','prototype','design.done'],
  ['synthetic-data','data','synthetic.review'],
  ['plan','plan','plan.review'],
  ['build','build','build.review&delivery=built'],
  ['test','final','test.evidence&delivery=evidence'],
  ['test','handover','test.evidence&delivery=handover']
].map(([page, view, at]) => page + '.html?sys=jp-newsletter&view=' + view + '&at=' + at + '&u=1&coach=0');

function smoke(expression, port, width, targets) {
  const run = spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(port),'--width',String(width),'--wait','850','--eval',expression,...targets],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:10*1024*1024,timeout:120000});
  assert.equal(run.status,0,run.stderr+run.stdout);
  return JSON.parse(run.stdout);
}

test('every lifecycle page shows its stage version next to the project actions', () => {
  const reports = smoke(`(() => {
    const picker = document.querySelector('.s-sysheader select.s-stage-version');
    const files = document.querySelector('.s-sysheader [data-action="shell-toggle-explorer"]');
    return {label:picker?.getAttribute('aria-label'),text:picker?.selectedOptions[0]?.textContent,
      beforeFiles:!!(picker?.compareDocumentPosition(files) & Node.DOCUMENT_POSITION_FOLLOWING),
      total:document.querySelectorAll('.s-stage-version').length};
  })()`,9766,1440,pages);
  for (const report of reports) {
    assert.deepEqual(report.errors,[],report.page);
    assert.match(report.eval.label,/ version$/);
    assert.match(report.eval.text,/^Version \d+ \(latest\)$|^No saved version$/);
    assert.equal(report.eval.beforeFiles,true);
    assert.equal(report.eval.total,1);
  }
  assert.equal(reports[0].eval.text,'Version 1 (latest)');
});

test('Context Review opens a saved read-only version and returns to the live review on mobile', () => {
  const [report] = smoke(`(() => {
    const A=AIAE, ctx=A.ctx(), sys=ctx.sys;
    const archived={number:1,document:{sections:[{title:'Earlier business scope',paragraphs:['Advisors received only newsletter leads.']}]}};
    sys.context.understandingApprovals=[archived];
    A.rerender();
    const pick=()=>document.querySelector('.s-stage-version');
    const choose=value=>{const el=pick();el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}));};
    const before=JSON.stringify(sys);
    const live=pick().selectedOptions[0].textContent;
    choose('context-review:1');
    const snapshot=document.querySelector('.s-stage-snapshot');
    const readOnly=!!snapshot && snapshot.textContent.includes('Advisors received only newsletter leads.') &&
      !document.querySelector('[data-action="ctx-understanding-approve"]');
    const selected=pick().selectedOptions[0].textContent;
    choose('context-review:2');
    return {live,selected,readOnly,restored:!document.querySelector('.s-stage-snapshot') && !!document.querySelector('.u-document'),
      unchanged:before===JSON.stringify(sys),fits:document.documentElement.scrollWidth<=innerWidth+1};
  })()`,9769,390,[pages[0]]);
  assert.deepEqual(report.errors,[]);
  assert.deepEqual(report.eval,{live:'Version 2 (latest)',selected:'Version 1',readOnly:true,restored:true,unchanged:true,fits:true});
});
