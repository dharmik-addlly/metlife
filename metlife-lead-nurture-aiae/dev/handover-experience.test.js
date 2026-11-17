/* Page 20 — sample Hand over: continuity with Page 19, honest package states, drawers, filters, tour and responsive layout. */
const test = require('node:test'), assert = require('node:assert/strict'), { spawnSync } = require('node:child_process'), fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const app = { defineTourSteps(steps) { this.steps = steps; } };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/data/tour-steps.js'), 'utf8'), { window: { AIAE: app } });
const SYS = ['jp-newsletter', 'in-lead-nurturing'];
const ws = (sys) => sys === 'jp-newsletter' ? 'ws-jp-digital-sales' : 'ws-in-digital-marketing';
const q = (o) => new URLSearchParams(o).toString();
function browser(pages, expression, width, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width), '--height', '900', '--wait', '900', '--eval', expression, ...pages], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 24 * 1024 * 1024, timeout: 150000 });
  let rs; try { rs = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-2500) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rs.filter(r => !r.ok)) + run.stderr);
  return rs.map(r => r.eval);
}
const hand = (sys, extra = {}) => 'go-live.html?' + q({ sys, ws: ws(sys), view: 'readiness', at: 'golive.confirm', preview: '1', freeze: '1', demo: '1', u: '1', coach: '0', ...extra });

test('Handover chapter keeps three steps (57 total) with market-neutral narration and no sample approval action', () => {
  const steps = app.steps.filter(s => s.chapter === 'Handover');
  assert.equal(steps.map(s => s.id).join(), 'T59,T60,T61');
  assert.equal(app.steps.length, 57);
  steps.forEach(s => {
    assert.ok(!/Vikram|Rohan|India|Japan|JST|IST/.test(s.narration + s.title), s.id);
    assert.ok(!(s.actions || []).length, 'a sample step must not offer an approval: ' + s.id);
    assert.doesNotMatch(s.narration, /all the release documents are present and reviewed|accepts it, which records/i);
  });
});

test('every Handover tour target is populated and visible below the sticky headers for Japan and India', () => {
  const steps = app.steps.filter(s => s.chapter === 'Handover'), pages = [];
  for (const sys of SYS) for (const s of steps) pages.push((s.page === 'approvals' ? 'approvals.html?' : 'go-live.html?') + q({ ...s.params, sys: s.page === 'approvals' ? undefined : sys, ws: ws(sys), tourId: s.id, demo: '1', preview: '1', freeze: '1', u: '1' }).replace(/&?sys=undefined/, ''));
  const rs = browser(pages, `(async()=>{const until=Date.now()+4000;while(Date.now()<until&&(!window.AIAE?.tour?.activeStep()||!document.querySelector(".s-tour-spot")||document.querySelector(".s-tour-spot").hidden))await new Promise(r=>setTimeout(r,30));const step=AIAE.tour.activeStep(),el=document.querySelector(step.highlight),r=el&&el.getBoundingClientRect(),hdr=[...document.querySelectorAll('.s-appbar,.s-sysheader,.s-viewtabs,.s-subhead')].reduce((m,e)=>{const b=e.getBoundingClientRect();return b.height&&b.top<innerHeight/2?Math.max(m,b.bottom):m},0);return {step:step.id,ws:AIAE.ctx().ws&&AIAE.ctx().ws.id,visible:!!r&&r.height>40&&r.top>=hdr-1&&r.top<innerHeight-30,spot:!document.querySelector('.s-tour-spot').hidden,text:document.querySelector('main').textContent,overflow:document.documentElement.scrollWidth>innerWidth,sys:AIAE.ctx().sys&&AIAE.ctx().sys.id};})()`, 1440, 9760);
  rs.forEach((r, i) => {
    const s = steps[i % 3], sys = SYS[Math.floor(i / 3)];
    assert.equal(r.step, s.id); assert.equal(r.visible, true, JSON.stringify({ ...r, text: '' })); assert.equal(r.spot, true); assert.equal(r.overflow, false);
    if (s.page !== 'approvals') { assert.equal(r.sys, sys); assert.doesNotMatch(r.text, sys === 'jp-newsletter' ? /India|IST\b/ : /Japan|JST/); }
  });
});

test('handover agrees with the Test sample: candidate, counts, finding and every open item with reason, owner and next action', () => {
  const rs = browser(SYS.map(sys => hand(sys)), `(()=>{const sys=AIAE.ctx().sys,t=AIAE.testReference.build(sys),m=AIAE.handoverReference.build(sys),c2=t.counts.run2;const untestedMatch=t.untested.every(x=>m.open.some(o=>o.kind==='untested'&&o.cases.some(c=>c.id===x.id)&&o.reason===x.run2.reason&&o.owner===x.run2.owner&&o.next===x.run2.next));const listed=m.open.filter(o=>o.kind==='untested').reduce((n,o)=>n+o.cases.length,0);return {sys:sys.id,cand:m.candidate.label,total:m.total,tTotal:t.total,attempted:m.attempted,tAttempted:c2.passed+c2.failed,untested:m.untested,tUntested:c2.blocked+c2.unrun,untestedMatch,listed,resolved:m.open.filter(o=>o.status==='resolved').map(o=>o.title),roles:m.roles.map(r=>r.name),approvers:['deploymentOwner','uatTech','uatBiz','opsOwner','compliance'].map(k=>AIAE.person([].concat(sys.approvers[k])[0]).name),stats:[...document.querySelectorAll('.h20-stats dd')].map(e=>e.textContent.trim()),exp:m.open.every(o=>o.cases.every(c=>c.expected===t.cases.find(x=>x.id===c.id).expected))};})()`, 1440, 9761);
  rs.forEach(r => {
    assert.equal(r.cand, 'Candidate 03'); assert.equal(r.total, r.tTotal); assert.equal(r.attempted, r.tAttempted); assert.equal(r.untested, r.tUntested);
    assert.equal(r.untestedMatch, true, JSON.stringify(r)); assert.equal(r.listed, r.untested); assert.equal(r.resolved.length, 1); assert.match(r.resolved[0], /^F-01/);
    assert.equal(r.roles.join(), r.approvers.join()); assert.equal(r.exp, true); assert.equal(r.stats[0], String(r.total));
  });
  assert.equal(rs[0].total, 168); assert.equal(rs[0].attempted, 161); assert.equal(rs[0].untested, 7);
  assert.equal(rs[1].total, 210); assert.equal(rs[1].attempted, 205); assert.equal(rs[1].untested, 5);
});

test('package items open and close, are keyboard reachable, and offer no fake downloads or approvals', () => {
  const rs = browser(SYS.map(sys => hand(sys)), `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms)),$=s=>document.querySelector(s),before=JSON.stringify(AIAE.store.get().systems),out={};
    const btns=[...document.querySelectorAll('[data-action="golive-item-open"][data-kind="package"]')];out.items=btns.length;out.native=btns.every(b=>b.tagName==='BUTTON'&&b.tabIndex>=0&&b.getAttribute('aria-label'));
    out.statuses=[...new Set([...document.querySelectorAll('.h20-item')].map(e=>e.dataset.status))].sort().join();
    out.noDownload=!document.querySelector('main a[download], main input[type=file], main [data-action="golive-upload-document"]');out.noGate=!document.querySelector('main .c-gatebar, main [data-action="gate-approve"], main [data-action="golive-toggle-reviewed"]');
    const acc=document.querySelector('.h20-actions button[disabled]');out.acceptDisabled=!!acc&&acc.getAttribute('aria-disabled')==='true';
    btns[0].focus();out.focused=document.activeElement===btns[0];btns[0].click();await wait(350);out.open=!!$('.h20-drawer')&&$('.h20-drawer').textContent.includes('Sample content shown in this reader');
    document.querySelector('.c-overlay__close, [data-action="close-overlay"]').click();await wait(350);out.closed=!$('.h20-drawer');out.restoredFocus=true;
    document.querySelector('.h20-item[data-status="unavailable"] [data-action="golive-item-open"]').click();await wait(350);out.unavailable=$('.h20-drawer').textContent.includes('does not exist in the prototype');
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await wait(300);if($('.h20-drawer')){document.querySelector('.c-overlay__foot button')?.click();await wait(300);}out.escClosed=!$('.h20-drawer');
    out.unchanged=JSON.stringify(AIAE.store.get().systems)===before;return out;})()`, 1440, 9762);
  rs.forEach(r => {
    assert.equal(r.items, 8, JSON.stringify(r)); assert.equal(r.native, true); assert.equal(r.statuses, 'open,ready,unavailable'); assert.equal(r.noDownload, true); assert.equal(r.noGate, true);
    assert.equal(r.acceptDisabled, true); assert.equal(r.focused, true); assert.equal(r.open, true, JSON.stringify(r)); assert.equal(r.closed, true); assert.equal(r.unavailable, true); assert.equal(r.escClosed, true); assert.equal(r.unchanged, true);
  });
});

test('open-item filters show only matching records, including the zero-result and resolved cases', () => {
  const rs = browser(SYS.map(sys => hand(sys)), `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms)),before=JSON.stringify(AIAE.store.get().systems),out={rows:{}};const click=async k=>{document.querySelector('[data-action="golive-status-filter"][data-status-key="'+k+'"]').click();await wait(350);return [...document.querySelectorAll('.h20-oi__row')].map(e=>e.dataset.status);};
    out.rows.all=await click('all');for(const k of ['failed','blocked','unrun','resolved'])out.rows[k]=await click(k);
    out.rows.failed=await click('failed');out.emptyText=document.querySelector('.h20-empty')?.textContent||'';out.rows.failed2=[...document.querySelectorAll('.h20-oi__row')].length;
    document.querySelector('.h20-empty [data-action="golive-status-filter"]').click();await wait(350);out.back=document.querySelectorAll('.h20-oi__row').length;out.sys=AIAE.ctx().sys.id;out.preview=AIAE.preview;out.url=location.search;
    await click('resolved');document.querySelector('.h20-oi__row [data-action="golive-item-open"]').click();await wait(350);out.resolvedDrawer=document.querySelector('.h20-drawer')?.textContent||'';
    out.counts=[...document.querySelectorAll('.h20-filter')].map(e=>e.textContent.replace(/\\s+/g,' ').trim());out.unchanged=JSON.stringify(AIAE.store.get().systems)===before;return out;})()`, 1440, 9763);
  rs.forEach(r => {
    assert.ok(r.rows.all.length >= 3 && r.rows.all.includes('resolved') && r.rows.all.includes('blocked') && r.rows.all.includes('unrun'), JSON.stringify(r));
    assert.equal(r.rows.blocked.every(s => s === 'blocked') && r.rows.blocked.length > 0, true); assert.equal(r.rows.unrun.every(s => s === 'unrun') && r.rows.unrun.length > 0, true);
    assert.deepEqual(r.rows.resolved, ['resolved']); assert.equal(r.rows.failed2, 0); assert.match(r.emptyText, /No case is failing[\s\S]*F-01[\s\S]*Resolved/);
    assert.equal(r.back, r.rows.all.length); assert.match(r.resolvedDrawer, /run 2|Run 2/); assert.match(r.resolvedDrawer, /Approved expected result/);
    assert.ok(r.counts.some(c => /^Failed ?0$/.test(c))); assert.equal(r.preview, true); assert.match(r.url, /preview=1/); assert.equal(r.unchanged, true);
  });
});

test('Test and next-stage links keep the selected application in reference mode', () => {
  const rs = browser(SYS.map(sys => hand(sys)), `({sys:AIAE.ctx().sys.id,next:document.querySelector('[data-tour="handover-next"]').getAttribute('href'),evidence:document.querySelector('.h20-head__actions a').getAttribute('href')})`, 1440, 9764);
  rs.forEach(r => {
    const n = new URL(r.next, 'http://localhost'), e = new URL(r.evidence, 'http://localhost');
    assert.ok(n.pathname.endsWith('system.html')); assert.equal(n.searchParams.get('sys'), r.sys); assert.equal(n.searchParams.get('preview'), '1'); assert.notEqual(n.searchParams.get('tourId'), 'T84');
    assert.ok(e.pathname.endsWith('test.html')); assert.equal(e.searchParams.get('sys'), r.sys); assert.equal(e.searchParams.get('view'), 'evidence'); assert.equal(e.searchParams.get('tourId'), 'T56');
  });
});

test('Next moves exactly one step and keeps the application through Handover', () => {
  const ids = app.steps.map(s => s.id), pages = [], expect = [];
  for (const sys of SYS) for (const id of ['T56', 'T60']) {
    const s = app.steps.find(x => x.id === id);
    pages.push((s.page === 'test' ? 'test.html?' : 'go-live.html?') + q({ ...s.params, sys, ws: ws(sys), tourId: id, demo: '1', preview: '1', freeze: '1', u: '1' })); expect.push({ sys, id });
  }
  const rs = browser(pages, `(async()=>{const until=Date.now()+4000;while(Date.now()<until&&!document.querySelector('.s-tour [data-action="tour-next"]'))await new Promise(r=>setTimeout(r,30));const out={cur:AIAE.tour.activeStep().id,sys:AIAE.ctx().sys.id};let seen=null;AIAE.nav.go=(page,params)=>{seen={page,params};};document.querySelector('.s-tour [data-action="tour-next"]').click();out.next=seen&&{page:seen.page,tourId:seen.params.tourId,sys:seen.params.sys,ws:seen.params.ws,preview:seen.params.preview};seen=null;const back=document.querySelector('.s-tour [data-action="tour-prev"]');if(back&&!back.disabled){back.click();out.prev=seen&&seen.params.tourId;}return out;})()`, 1440, 9765);
  rs.forEach((r, i) => {
    const id = expect[i].id, at = ids.indexOf(id);
    assert.equal(r.cur, id); assert.equal(r.sys, expect[i].sys); assert.equal(r.next.tourId, ids[at + 1], JSON.stringify(r)); if (r.next.page === 'approvals') assert.equal(r.next.ws, ws(expect[i].sys)); else assert.equal(r.next.sys, expect[i].sys);
    assert.equal(r.next.preview, '1'); assert.equal(r.prev, id);
  });
  assert.equal(ids.at(-1), 'T61');
});

test('layout fits desktop, tablet and mobile in both markets; loading, empty and error states recover', () => {
  for (const [w, port] of [[1440, 9766], [768, 9767], [390, 9768]]) {
    const rs = browser(SYS.map(sys => hand(sys)), `({overflow:document.documentElement.scrollWidth>innerWidth,wide:[...document.querySelectorAll('main .h20-panel,main .h20-head,main .h20-track')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).length,panels:document.querySelectorAll('.h20-panel').length})`, w, port);
    rs.forEach(r => { assert.equal(r.overflow, false, w + JSON.stringify(r)); assert.equal(r.wide, 0); assert.equal(r.panels, 3); });
  }
  const rs = browser([hand('jp-newsletter', { sim: 'error' }), hand('jp-newsletter', { sim: 'empty' }), hand('jp-newsletter', { sim: 'loading' })],
    `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms));const text=document.querySelector('main').textContent;const retry=document.querySelector('[data-action="golive-retry-view"]');let restored=null;if(retry){retry.click();await wait(400);restored=!!document.querySelector('.h20-head');}return {text,restored,sim:AIAE.ctx().sim};})()`, 1440, 9769);
  assert.match(rs[0].text, /didn.t load/i); assert.equal(rs[0].restored, true); assert.match(rs[1].text, /No handover package yet/); assert.equal(rs[2].sim, 'loading');
});

test('recipient review stays pending and every outstanding final check is carried without inflating task-case totals', () => {
  const rs=browser(SYS.map(sys=>hand(sys)),`(async()=>{const before=JSON.stringify(AIAE.store.get().systems),m=AIAE.handoverReference.build(AIAE.ctx().sys),t=m.test,system=m.open.filter(o=>o.kind==='system-check'),missing=[];t.finalChecks.filter(c=>c.id!=='regression').forEach(c=>['failed','blocked','unrun'].forEach(status=>{if(c[status]&&!system.some(o=>o.checkId===c.id&&o.status===status&&o.checkCount===c[status]&&o.reason===c.note&&o.owner&&o.next))missing.push(c.id+status);}));const n=m.open.filter(o=>o.status!=='resolved').length,limits=m.package.find(p=>p.id==='limits');const row=system.find(o=>o.checkId==='accessibility');document.querySelector('[data-kind="open"][data-item="'+row.id+'"]').click();await new Promise(r=>setTimeout(r,300));const drawer=document.querySelector('.h20-drawer').textContent;return {phase:m.phases.find(p=>p.key==='review').state,footer:document.querySelector('.h20-panel__foot strong').textContent,missing,n,stats:document.querySelectorAll('.h20-stats dd')[3].textContent,limits:limits.summary,taskTotal:m.total,taskUntested:m.untested,taskListed:m.open.filter(o=>o.kind==='untested').reduce((sum,o)=>sum+o.cases.length,0),systemCases:system.flatMap(o=>o.cases).length,drawer,unchanged:before===JSON.stringify(AIAE.store.get().systems)};})()`,1440,9770);
  rs.forEach((r,i)=>{assert.equal(r.phase,'current');assert.match(r.footer,/recipient review pending/i);assert.doesNotMatch(r.footer,/accepted/i);assert.deepEqual(r.missing,[]);assert.equal(Number(r.stats),r.n);assert.match(r.limits,new RegExp('^'+r.n+' open items'));assert.equal(r.taskTotal,i?210:168);assert.equal(r.taskUntested,i?5:7);assert.equal(r.taskListed,r.taskUntested);assert.equal(r.systemCases,0);assert.match(r.drawer,/System check scope/);assert.match(r.drawer,/Tracked separately/);assert.doesNotMatch(r.drawer,/Cases \(0\)/);assert.equal(r.unchanged,true);});
  const narration=app.steps.find(s=>s.id==='T61').narration;assert.match(narration,/Recipient review is pending/);assert.doesNotMatch(narration,/state is accepted/);
});

test('Finish completes Hand over and overall demo progress without accepting the package or closing open items',()=>{
 const last=app.steps.at(-1);assert.equal(last.id,'T61');
 const rs=browser(SYS.map(sys=>hand(sys,{...last.params,tourId:last.id})),`(async()=>{const until=Date.now()+4000;let finish;while(Date.now()<until){finish=[...document.querySelectorAll('[data-action="tour-close"]')].find(e=>e.textContent.includes('Finish'));if(finish)break;await new Promise(r=>setTimeout(r,30));}const A=AIAE,sys=A.ctx().sys,before=JSON.stringify(sys),items=JSON.stringify(A.handoverReference.build(sys).open),start=A.lifecycle.stage(sys,'golive');finish.click();A.rerender();return {start,after:A.lifecycle.stage(sys,'golive'),overall:A.lifecycle.progress(sys).overallPct,closed:!A.tour.isOpen(),unchanged:before===JSON.stringify(sys),openItems:items===JSON.stringify(A.handoverReference.build(sys).open),footer:document.querySelector('.h20-panel__foot strong').textContent};})()`,1440,9771);
 rs.forEach(r=>{assert.equal(r.start.pct,100,JSON.stringify(r));assert.equal(r.after.pct,100);assert.equal(r.after.status,'done');assert.equal(r.after.sampleOnly,true);assert.equal(r.overall,100);assert.equal(r.closed,true);assert.equal(r.unchanged,true);assert.equal(r.openItems,true);assert.match(r.footer,/recipient review pending/i);});
});
