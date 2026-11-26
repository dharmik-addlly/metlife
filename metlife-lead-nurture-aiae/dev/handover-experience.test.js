/* Hand over is no longer a separate stage: once final testing is done and the evidence report is ready, the same Test page shows a
 * handover link. These checks cover the link, the final tour step, the retired Hand over route and both markets. */
const test = require('node:test'), assert = require('node:assert/strict'), { spawnSync } = require('node:child_process'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const app = { defineTourSteps(steps) { this.steps = steps; } };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/data/tour-steps.js'), 'utf8'), { window: { AIAE: app } });
function browser(pages, expression, width, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width), '--height', '900', '--wait', '900', '--eval', expression, ...pages], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 24 * 1024 * 1024, timeout: 200000 });
  let rs; try { rs = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-2000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rs.filter(r => !r.ok)) + run.stderr);
  return rs.map(r => r.eval);
}
const MARKETS = [['jp-newsletter', 'ws-jp-digital-sales'], ['in-lead-nurturing', 'ws-in-digital-marketing']];
const q = (o) => new URLSearchParams(o).toString();
const evidence = (sys, ws, extra = {}) => 'test.html?' + q({ sys, ws, view: 'evidence', at: 'test.evidence', preview: '1', freeze: '1', demo: '1', u: '1', coach: '0', ...extra });

test('the tour has no Hand over chapter and ends on the combined stage handover tab', () => {
  assert.equal(new Set(app.steps.map(step=>step.id)).size, app.steps.length);
  assert.equal(app.steps.filter(s => s.chapter === 'Handover' || s.page === 'go-live' || s.page === 'approvals').length, 0);
  const last = app.steps[app.steps.length - 1];
  assert.equal(last.id, 'T56H'); assert.equal(last.chapter, 'Test'); assert.equal(last.highlight, 'handover-package'); assert.equal(last.params.view, 'handover'); assert.match(last.narration, /same stage/i);
  assert.match(last.narration, /Business UAT sheet/i);
});

test('the handover link panel appears after the evidence report and review, with a working, copyable link', () => {
  const rs = browser(MARKETS.map(([s, w]) => evidence(s, w)), `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms)),sys=AIAE.ctx().sys,before=JSON.stringify(AIAE.store.get().systems),panel=document.querySelector('[data-tour="test-handoff"]'),input=document.querySelector('[data-handover-link]'),review=document.querySelector('[data-tour="test-review"]');
    const out={sys:sys.id,panel:!!panel,afterReview:!!(review.compareDocumentPosition(panel)&Node.DOCUMENT_POSITION_FOLLOWING),link:input.value,readonly:input.readOnly,label:!!document.querySelector('label[for="'+input.id+'"]'),open:document.querySelector('.t19-linkrow a').getAttribute('href'),text:panel.textContent};
    document.querySelector('[data-action="test-select-handover-link"]').click();await wait(400);out.selected=document.activeElement===input&&input.selectionEnd-input.selectionStart===input.value.length;out.unchanged=JSON.stringify(AIAE.store.get().systems)===before;return out})()`, 1440, 10100);
  rs.forEach((r, i) => {
    assert.match(r.text,/Sample evidence.*not executed/); assert.match(r.text,/No actual tests ran/); assert.doesNotMatch(r.text,/Final testing is done/);
    assert.equal(r.panel, true); assert.equal(r.afterReview, true); assert.equal(r.readonly, true); assert.equal(r.label, true);
    const u = new URL(r.link, 'http://localhost'); assert.ok(u.pathname.endsWith('test.html')); assert.equal(u.searchParams.get('sys'), MARKETS[i][0]); assert.equal(u.searchParams.get('view'), 'handover');
    assert.equal(new URL(r.open, 'http://localhost').searchParams.get('sys'), MARKETS[i][0]);
    assert.equal(r.selected, true); assert.equal(r.unchanged, true);
  });
});

test('handover is a tab in the combined stage and legacy links redirect without losing the project', () => {
  const pages = MARKETS.flatMap(([s, w]) => [evidence(s, w), `go-live.html?${q({ sys: s, ws: w, view: 'readiness', at: 'test.evidence', preview: '1', freeze: '1', u: '1', coach: '0' })}`]);
  const rs = browser(pages, `(()=>{const t=document.body.innerText;return {page:AIAE.ctx().pageKey,stages:AIAE.aiaeStages().map(s=>s.key).join(),view:AIAE.ctx().view,sys:AIAE.ctx().sys.id,hasHandover:!!document.querySelector('[data-tour=handover-package]'),links:[...document.querySelectorAll('a[href]')].filter(a=>/go-live\\.html/.test(a.getAttribute('href'))).length,accept:/Accept the handover|Release documents|Handover readiness/.test(t),notice:/Handover now starts from the evidence report/.test(t)}})()`, 1440, 10101);
  rs.forEach(r => {
    assert.equal(r.stages, 'context,requirements,data,design,cases,prototype,synthetic,plan,build,test'); assert.equal(r.links, 0); assert.equal(r.accept, false);
    assert.equal(r.page, 'test');
    if (r.view === 'handover') assert.equal(r.hasHandover, true);
  });
});

test('the last tour step shows the handover pack, and Finish closes the tour in the same market', () => {
  const last = app.steps[app.steps.length - 1];
  const pages = MARKETS.map(([s, w]) => 'test.html?' + q({ ...last.params, sys: s, ws: w, tourId: last.id, tour: app.steps.length - 1, demo: '1', preview: '1', freeze: '1', u: '1', coach: '0' }));
  const rs = browser(pages, `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms));const until=Date.now()+4000;while(Date.now()<until&&(!window.AIAE?.tour?.activeStep()||!document.querySelector('.s-tour-spot')||document.querySelector('.s-tour-spot').hidden))await wait(30);const step=AIAE.tour.activeStep(),el=document.querySelector(step.highlight),r=el&&el.getBoundingClientRect();
    const out={step:step.id,visible:!!r&&r.height>80&&r.top<innerHeight-30,next:!!document.querySelector('.s-tour [data-action="tour-next"]'),overflow:document.documentElement.scrollWidth>innerWidth,sys:AIAE.ctx().sys.id};
    const fin=[...document.querySelectorAll('.s-tour [data-action="tour-close"]')].find(e=>/Finish/.test(e.textContent));out.finish=!!fin;if(fin){fin.click();await wait(300);out.closed=!AIAE.tour.isOpen();out.stillSys=AIAE.ctx().sys.id}return out})()`, 1440, 10102);
  rs.forEach((r, i) => { assert.equal(r.step, 'T56H'); assert.equal(r.visible, true, JSON.stringify(r)); assert.equal(r.next, false); assert.equal(r.finish, true); assert.equal(r.overflow, false); assert.equal(r.closed, true); assert.equal(r.sys, MARKETS[i][0]); assert.equal(r.stillSys, MARKETS[i][0]); });
});

test('layout fits desktop, tablet and mobile for the handover link in both markets', () => {
  for (const [w, port] of [[1440, 10103], [768, 10104], [390, 10105]]) {
    const rs = browser(MARKETS.map(([s, x]) => evidence(s, x)), `(()=>{const p=document.querySelector('.t19-handoverlink').getBoundingClientRect(),i=document.querySelector('[data-handover-link]').getBoundingClientRect();return {overflow:document.documentElement.scrollWidth>innerWidth,fits:p.left>=0&&p.right<=innerWidth+1,input:i.width>=140}})()`, w, port);
    rs.forEach(r => { assert.equal(r.overflow, false, w + JSON.stringify(r)); assert.equal(r.fits, true); assert.equal(r.input, true); });
  }
});


test('the combined stage stays open after evidence approval and completes only after handover approval',()=>{
 const [r]=browser([evidence(...MARKETS[0])],`(()=>{
  const A=AIAE,s=A.util.clone(A.ctx().sys);A.preview=false;
  Object.values(s.gates).forEach(g=>g.status='approved');s.gates.golive.status='ready';
  const before=A.lifecycle.stage(s,'test'),best=A.nav.bestView(s,'test'),next=A.lifecycle.nextStep(s,A.ctx().user);
  s.gates.golive.status='approved';const after=A.lifecycle.stage(s,'test');
  return {before:{status:before.status,pct:before.pct},after:{status:after.status,pct:after.pct},best,next:next.href};
 })()`,1440,10106);
 assert.deepEqual(r.before,{status:'current',pct:90});assert.deepEqual(r.after,{status:'done',pct:100});assert.equal(r.best,'handover');assert.match(r.next,/test.html.*view=handover/);
});

test('the handover tab fits desktop and mobile and blocks exports and decisions without real test evidence',()=>{
 for(const [width,port] of [[1440,10107],[390,10108]]){
  const rs=browser(MARKETS.map(([s,w])=>evidence(s,w,{view:'handover'})),`(()=>({
   hasPack:!!document.querySelector('[data-tour=handover-package]'),
   hasUat:document.querySelector('main').textContent.includes('Business UAT sheet'),
   disabled:[...document.querySelectorAll('.wf-page button')].every(b=>b.disabled||b.getAttribute('aria-disabled')==='true'),
   tabs:AIAE.stage('test').views.map(v=>v.key),overflow:document.documentElement.scrollWidth>innerWidth
  }))()`,width,port);
  rs.forEach(r=>{assert.equal(r.hasPack,true);assert.equal(r.hasUat,true);assert.equal(r.disabled,true);assert.equal(r.overflow,false);assert.deepEqual(r.tabs,['running','final','evidence','handover']);});
 }
});
