/* Page 19 — sample Test walkthrough: read-only reference results, tour targets, drawers, handoff and responsive layout. */
const test = require('node:test'), assert = require('node:assert/strict'), { spawnSync } = require('node:child_process'), fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const app = { defineTourSteps(steps) { this.steps = steps; } };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/data/tour-steps.js'), 'utf8'), { window: { AIAE: app } });
const SYS = ['jp-newsletter', 'in-lead-nurturing'];
function ws(sys) { return sys === 'jp-newsletter' ? 'ws-jp-digital-sales' : 'ws-in-digital-marketing'; }
function browser(pages, expression, width, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width), '--height', '900', '--wait', '900', '--eval', expression, ...pages], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 24 * 1024 * 1024, timeout: 150000 });
  let rs; try { rs = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-2500) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rs.filter(r => !r.ok)) + run.stderr);
  return rs.map(r => r.eval);
}
const q = (o) => new URLSearchParams(o).toString();

test('tour introduces each Test page before its details and ends at the handover link and every target is visible below the sticky headers for Japan and India', () => {
  const steps = app.steps.filter(s => s.chapter === 'Test');
  assert.equal(steps.map(s => s.id).join(), 'T53I,T53,T54,T55,T56I,T56A,T56S,T56EI,T56D,T56,T56H');
  assert.equal(new Set(app.steps.map(step=>step.id)).size, app.steps.length);
  assert.equal(app.steps[app.steps.length - 1].id, 'T56H');
  const pages = [];
  for (const sys of SYS) for (const s of steps) pages.push('test.html?' + q({ ...s.params, sys, ws: ws(sys), tourId: s.id, demo: '1', preview: '1', freeze: '1', u: '1' }));
  const rs = browser(pages, `(async()=>{const until=Date.now()+4000;while(Date.now()<until&&(!window.AIAE?.tour?.activeStep()||!document.querySelector(".s-tour-spot")||document.querySelector(".s-tour-spot").hidden))await new Promise(r=>setTimeout(r,30));const step=AIAE.tour.activeStep(),el=document.querySelector(step.highlight),r=el&&el.getBoundingClientRect(),top=document.querySelector('.s-subhead').getBoundingClientRect().bottom;return {step:step.id,sys:AIAE.ctx().sys.id,visible:!!r&&r.height>40&&r.top>=top-1&&r.top<innerHeight-30,spot:!document.querySelector('.s-tour-spot').hidden,text:document.querySelector('main').textContent,overflow:document.documentElement.scrollWidth>innerWidth};})()`, 1440, 9630);
  rs.forEach((r, i) => {
    const s = steps[i % steps.length];
    assert.equal(r.step, s.id); assert.equal(r.sys, SYS[Math.floor(i / steps.length)]);
    assert.equal(r.visible, true, JSON.stringify({ ...r, text: '' })); assert.equal(r.spot, true); assert.equal(r.overflow, false);
    assert.doesNotMatch(r.text, r.sys === 'jp-newsletter' ? /India/ : /Japan|JST/);
    assert.doesNotMatch(r.text, /Testing agent|Apply fix and re-test|Approve & Release/i);
  });
  steps.forEach(s => assert.ok(!/India/.test(s.narration), 'narration must not name a single market: ' + s.id));
});

test('sample model preserves approved cases, separates the four states and never edits expected results', () => {
  const rs = browser(SYS.map(sys => 'test.html?' + q({ sys, ws: ws(sys), view: 'running', at: 'test.running', preview: '1', freeze: '1', u: '1', coach: '0' })),
    `(()=>{const sys=AIAE.ctx().sys,T=AIAE.testLib,m=AIAE.testReference.build(sys),sc=T.scenarios(sys,T.content(sys));const approved={};sc.forEach(s=>s.cases.forEach(c=>approved[c.id]=c));let diff=0;m.cases.forEach(c=>{const a=approved[c.id];if(!a||a.expected!==c.expected||JSON.stringify(a.steps)!==JSON.stringify(c.steps))diff++;});const sum=r=>r.passed+r.failed+r.blocked+r.unrun;return {sys:sys.id,diff,total:m.total,approved:Object.keys(approved).length,r1:m.counts.run1,r2:m.counts.run2,sum1:sum(m.counts.run1),sum2:sum(m.counts.run2),failId:m.failure.caseRecord.id,f1:m.failure.caseRecord.run1.status,f2:m.failure.caseRecord.run2.status,retested:m.failure.caseRecord.run2.retested,untested:m.untested.every(c=>c.run2.reason&&c.run2.owner&&c.run2.next)};})()`, 1440, 9631);
  rs.forEach(r => {
    assert.equal(r.diff, 0, JSON.stringify(r)); assert.equal(r.total, r.approved); assert.equal(r.sum1, r.total); assert.equal(r.sum2, r.total);
    assert.equal(r.r1.failed, 1); assert.equal(r.r2.failed, 0); assert.ok(r.r1.blocked > 0 && r.r1.unrun > 0); assert.equal(r.r1.blocked, r.r2.blocked); assert.equal(r.r1.unrun, r.r2.unrun);
    assert.match(r.failId, /^TC-SC-06-C$/); assert.equal(r.f1, 'failed'); assert.equal(r.f2, 'passed'); assert.equal(r.retested, true); assert.equal(r.untested, true);
  });
});

test('failed case, filters, run switch and the case drawer work and change no saved state', async () => {
  const pages = SYS.map(sys => 'test.html?' + q({ sys, ws: ws(sys), view: 'running', at: 'test.running', preview: '1', freeze: '1', demo: '1', u: '1', coach: '0', run: '1' }));
  const rs = browser(pages, `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms)),sys0=AIAE.ctx().sys.id,before=JSON.stringify(AIAE.store.get().systems),$=s=>document.querySelector(s),out={};
    out.finding=!!$('[data-tour="failed-case"]');out.failedPill=$('.t19-finding').textContent.includes('Failed');out.expected=$('.t19-lockbox').textContent;out.observedText=$('.t19-observed').textContent;
    $('[data-action="test-status-filter"][data-status-key="blocked"]').click();await wait(250);out.blockedOnly=document.querySelectorAll('.t19-attn__row[data-status="blocked"]').length>0&&!document.querySelector('.t19-finding');
    $('[data-action="test-status-filter"][data-status-key="failed"]').click();await wait(250);out.failedBack=!!$('.t19-finding');
    $('[data-action="test-case-open"]').click();await wait(350);const d=$('dialog.c-sheet[open], .c-sheet');out.drawer=!!$('.t19-drawer')&&$('.t19-drawer').textContent.includes('Expected result')&&$('.t19-drawer').textContent.includes('Run 1')&&$('.t19-drawer').textContent.includes('Run 2');
    document.querySelector('.c-overlay__close, [data-action="close-overlay"]').click();await wait(350);out.closed=!$('.t19-drawer');
    $('[data-action="test-case-open"]').click();await wait(300);document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));const esc=document.querySelector('dialog[open] .t19-drawer');if(esc){const c=document.querySelector('.c-overlay__foot [data-value="secondary"],.c-overlay__foot button');c&&c.click();}await wait(350);out.closedAgain=!$('.t19-drawer');
    $('[data-action="test-run-select"][data-run="2"]').click();await wait(450);out.run2=AIAE.ctx().params.run;out.failedZero=!document.querySelector('.t19-finding[data-status="failed"]');out.retestedRow=document.querySelector('.t19-finding--resolved')?.textContent.includes('Passed on retest');out.sys=AIAE.ctx().sys.id===sys0;out.preview=AIAE.preview;
    out.unchanged=JSON.stringify(AIAE.store.get().systems)===before;out.url=location.search;return out;})()`, 1440, 9632);
  rs.forEach(r => {
    assert.equal(r.finding, true, JSON.stringify(r)); assert.equal(r.failedPill, true); assert.match(r.expected, /Contact is blocked before sending/); assert.match(r.observedText, /sent/);
    assert.equal(r.blockedOnly, true, JSON.stringify(r)); assert.equal(r.failedBack, true); assert.equal(r.drawer, true, JSON.stringify(r)); assert.equal(r.closed, true, JSON.stringify(r));
    assert.equal(r.run2, '2'); assert.equal(r.failedZero, true); assert.equal(r.retestedRow, true); assert.equal(r.sys, true); assert.equal(r.preview, true); assert.equal(r.unchanged, true, JSON.stringify(r));
    assert.match(r.url, /preview=1/); assert.match(r.url, /at=test\.running/);
  });
});

test('evidence review is a sample and saves nothing; the handover link appears on the same report page', () => {
  const pages = SYS.map(sys => 'test.html?' + q({ sys, ws: ws(sys), view: 'evidence', at: 'test.evidence', preview: '1', freeze: '1', demo: '1', u: '1', coach: '0' }));
  const rs = browser(pages, `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms)),sys=AIAE.ctx().sys,before=JSON.stringify(AIAE.store.get().systems),panel=document.querySelector('[data-tour="test-handoff"]'),input=document.querySelector('[data-handover-link]');const out={sys:sys.id,review:document.querySelector('[data-tour="test-review"]').textContent,approveButtons:document.querySelectorAll('[data-action="test-approve-evidence"],[data-action="gate-approve"],[data-action="test-approve-testing"]').length,open:document.querySelectorAll('.t19-attn__row').length,panel:!!panel,after:!!panel&&!!(document.querySelector('[data-tour="test-review"]').compareDocumentPosition(panel)&Node.DOCUMENT_POSITION_FOLLOWING),link:input&&input.value,readonly:input&&input.readOnly,handoverStage:[...document.querySelectorAll('.s-rail__group')].some(e=>/Hand ?over/i.test(e.textContent)),goLiveLinks:[...document.querySelectorAll('a[href]')].filter(a=>/go-live/.test(a.getAttribute('href'))).length,stageText:document.querySelector('.s-subhead').textContent.replace(/\\s+/g,' ')};document.querySelector('[data-action="test-select-handover-link"]').click();await wait(400);out.selected=document.activeElement===input;out.toast=document.body.textContent.includes('Handover link copied')||document.body.textContent.includes('Press Ctrl+C');out.unchanged=JSON.stringify(AIAE.store.get().systems)===before;return out})()`, 1440, 9633);
  rs.forEach((r, i) => {
    assert.equal(r.approveButtons, 0); assert.match(r.review, /no signature, approval or gate change is saved/i); assert.match(r.review, /not counted as passed/i);
    assert.equal(r.panel, true); assert.equal(r.after, true); assert.equal(r.readonly, true); assert.ok(r.open >= 2);
    const u = new URL(r.link, 'http://localhost'); assert.ok(u.pathname.endsWith('test.html'), r.link); assert.equal(u.searchParams.get('sys'), r.sys); assert.equal(u.searchParams.get('view'), 'evidence');
    assert.equal(r.handoverStage, false); assert.equal(r.goLiveLinks, 0); assert.match(r.stageText, /Stage 7 of 7 · Test/); assert.equal(r.selected, true); assert.equal(r.toast, true); assert.equal(r.unchanged, true);
  });
});
test('every view fits desktop, tablet and mobile widths with no horizontal overflow', () => {
  for (const [w, port] of [[1440, 9634], [768, 9635], [390, 9636]]) {
    const pages = [];
    for (const sys of SYS) for (const [view, at] of [['running', 'test.running'], ['final', 'test.fixed'], ['evidence', 'test.evidence']]) pages.push('test.html?' + q({ sys, ws: ws(sys), view, at, preview: '1', freeze: '1', u: '1', coach: '0' }));
    const rs = browser(pages, `({overflow:document.documentElement.scrollWidth>innerWidth,wide:[...document.querySelectorAll('main .t19-panel,main .t19-journey')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).length,panels:document.querySelectorAll('.t19-panel').length})`, w, port);
    rs.forEach(r => { assert.equal(r.overflow, false, w + ' ' + JSON.stringify(r)); assert.equal(r.wide, 0); assert.ok(r.panels >= 2); });
  }
});

test('error, empty and loading states are meaningful and retry restores the sample', () => {
  const [r] = browser(['test.html?' + q({ sys: 'jp-newsletter', ws: 'ws-jp-digital-sales', view: 'running', at: 'test.running', preview: '1', freeze: '1', u: '1', coach: '0', sim: 'error' })],
    `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms));const err=document.querySelector('main').textContent;document.querySelector('[data-action="test-retry-view"]').click();await wait(400);return {err,sim:AIAE.ctx().sim,restored:!!document.querySelector('.t19-summary')};})()`, 1440, 9637);
  assert.match(r.err, /didn.t load/i); assert.ok(!r.sim); assert.equal(r.restored, true);
});

test('Next moves exactly one step, Back returns, and both keep the selected Japan or India project through the Test chapter', () => {
  const ids = app.steps.map(s => s.id), pages = [], expect = [];
  for (const sys of SYS) for (const id of ['T52B', 'T53', 'T56A', 'T56']) {
    const s = app.steps.find(x => x.id === id);
    pages.push('test.html?' + q({ ...s.params, sys, ws: ws(sys), tourId: id, demo: '1', preview: '1', freeze: '1', u: '1' }).replace(/^/, '')); expect.push({ sys, id });
  }
  // T52B is a Build step: open it on its own page, the others on Test.
  pages.forEach((p, i) => { if (expect[i].id === 'T52B') pages[i] = 'build.html?' + p.split('?')[1]; });
  const rs = browser(pages, `(async()=>{const until=Date.now()+4000;while(Date.now()<until&&!document.querySelector('.s-tour [data-action="tour-next"]'))await new Promise(r=>setTimeout(r,30));const out={cur:AIAE.tour.activeStep().id,sys:AIAE.ctx().sys.id};const real=AIAE.nav.go;let seen=null;AIAE.nav.go=(page,params)=>{seen={page,params};};document.querySelector('.s-tour [data-action="tour-next"]').click();out.next=seen&&{page:seen.page,tourId:seen.params.tourId,sys:seen.params.sys,preview:seen.params.preview};seen=null;const back=document.querySelector('.s-tour [data-action="tour-prev"]');if(back&&!back.disabled){back.click();out.prev=seen&&{page:seen.page,tourId:seen.params.tourId,sys:seen.params.sys};}return out;})()`, 1440, 9650);
  rs.forEach((r, i) => {
    const id = expect[i].id, at = ids.indexOf(id);
    assert.equal(r.cur, id, JSON.stringify(r)); assert.equal(r.sys, expect[i].sys);
    assert.equal(r.next.tourId, ids[at + 1], JSON.stringify(r)); assert.equal(r.next.sys === undefined ? expect[i].sys : r.next.sys, expect[i].sys); assert.equal(r.next.preview, '1');
    assert.equal(r.prev.tourId, id, JSON.stringify(r)); // Back after Next returns to the step it came from
  });
  assert.equal(ids[ids.indexOf('T56') + 1], 'T56H'); assert.equal(ids.indexOf('T56H'), ids.length - 1);
});

test('Run 2 result filters exclude passed retests and keep history available in both markets', () => {
  const pages = SYS.map(sys => 'test.html?' + q({sys, ws: ws(sys), view:'running', at:'test.running', preview:'1', freeze:'1', u:'1', coach:'0', run:'2'}));
  const rs = browser(pages, `(async()=>{const before=JSON.stringify(AIAE.store.get().systems),wait=()=>new Promise(r=>setTimeout(r,100)),out={};for(const filter of ['failed','blocked','unrun','all']){document.querySelector('[data-action="test-status-filter"][data-status-key="'+filter+'"]').click();await wait();const box=document.querySelector('.t19-attention');out[filter]={states:[...box.querySelectorAll('li[data-status]')].map(e=>e.dataset.status),text:box.textContent};}document.querySelector('[data-action="test-status-filter"][data-status-key="failed"]').click();await wait();document.querySelector('.t19-attention [data-action="test-run-select"]').click();await wait();out.history=!!document.querySelector('.t19-finding[data-status="failed"]');out.unchanged=before===JSON.stringify(AIAE.store.get().systems);return out;})()`, 1440, 9651);
  rs.forEach(r=>{assert.deepEqual(r.failed.states,[]);assert.match(r.failed.text,/No failed cases in run 2/);assert.ok(r.blocked.states.length>0);assert.ok(r.blocked.states.every(s=>s==='blocked'));assert.ok(r.unrun.states.length>0);assert.ok(r.unrun.states.every(s=>s==='unrun'));assert.ok(r.all.states.includes('passed'));assert.equal(r.history,true);assert.equal(r.unchanged,true);});
});

test('retest timeline and tour distinguish attempted cases from the untested full set', () => {
  const pages=SYS.map(sys=>'test.html?'+q({sys,ws:ws(sys),view:'final',at:'test.fixed',preview:'1',freeze:'1',u:'1',coach:'0'}));
  const rs=browser(pages,`(()=>{const m=AIAE.testReference.build(AIAE.ctx().sys);return {headings:[...document.querySelectorAll('.t19-timeline strong')].map(e=>e.textContent),counts:m.counts,text:document.querySelector('main').textContent};})()`,1440,9652);
  rs.forEach(r=>{const a=r.counts.run1,b=r.counts.run2;assert.ok(r.headings.includes('Run 1 · '+(a.passed+a.failed)+' of '+a.total+' cases attempted'));assert.ok(r.headings.includes('Run 2 · '+(b.passed+b.failed)+' of '+b.total+' cases retested'));assert.doesNotMatch(r.text,/every case is run again|Every approved case re-run|full approved case set was run again/i);assert.match(r.text,/remain untested/);});
  assert.match(app.steps.find(s=>s.id==='T56A').narration,/eligible cases are retested/);
});
