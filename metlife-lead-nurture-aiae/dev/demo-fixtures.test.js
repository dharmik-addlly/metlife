/* Guided-demo previews show a complete, healthy sample: no "previous record" warnings or "Not recorded" placeholders on the
 * Context package, Requirements review and Data sources steps, and the sample evidence never leaks into saved work. */
const test = require('node:test'), assert = require('node:assert/strict'), { spawnSync } = require('node:child_process'), path = require('node:path');
function browser(pages, expression, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', '1440', '--height', '900', '--wait', '900', '--eval', expression, ...pages], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 24 * 1024 * 1024, timeout: 200000 });
  let rs; try { rs = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-2000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rs.filter(r => !r.ok)) + run.stderr);
  return rs.map(r => r.eval);
}
const MARKETS = [['jp-newsletter', 'ws-jp-digital-sales'], ['in-lead-nurturing', 'ws-in-digital-marketing']];
const url = (page, sys, ws, view, at, extra = '') => `${page}.html?sys=${sys}&ws=${ws}&view=${view}&at=${at}&preview=1&freeze=1&demo=1&u=1&coach=0${extra}`;
const probe = `(()=>{const t=document.querySelector('main').innerText;return {sys:AIAE.ctx().sys.id,notRecorded:(t.match(/Not recorded/g)||[]).length,warnings:[...document.querySelectorAll('main .c-banner')].filter(e=>/warning|danger/.test(e.className+e.dataset.tone)).map(e=>e.innerText.replace(/\\s+/g,' ').slice(0,90)),previous:/Previous package|Previous approval|provenance unknown|renewed review|basis changed/i.test(t),overflow:document.documentElement.scrollWidth>innerWidth}})()`;

test('Context package, Requirements review and Data sources steps show no previous-record warning or placeholder', () => {
  const pages = MARKETS.flatMap(([sys, ws]) => [
    url('context', sys, ws, 'package', 'context.documents', '&tourId=T20'), url('context', sys, ws, 'package', 'context.approved'),
    url('requirements', sys, ws, 'review', 'requirements.review', '&req=REQ-02&tourId=T28'), url('requirements', sys, ws, 'review', 'requirements.approved', '&tourId=T30'),
    url('data', sys, ws, 'sources', 'data.sources', '&tourId=T31')]);
  const rs = browser(pages, probe, 9880);
  rs.forEach((r, i) => {
    const where = pages[i];
    assert.equal(r.previous, false, where); assert.deepEqual(r.warnings, [], where); assert.equal(r.overflow, false, where);
    /* Two solution-outline areas are still to be drafted in Design; they show as pending with an owner and next action. */
    assert.ok(r.notRecorded <= (/context\.html/.test(where) ? 2 : 0), where + ' ' + r.notRecorded);
  });
});

test('Data sources step records a reference, owner and permitted use for every source and leaves review to the Data Owner', () => {
  const rs = browser(MARKETS.map(([sys, ws]) => url('data', sys, ws, 'sources', 'data.sources', '&tourId=T31')),
    `(()=>{const s=AIAE.ctx().sys,DM=AIAE.dataDesignModel,list=DM.sourceList(s);return {n:list.length,complete:list.every(x=>{const r=DM.sourceRecord(s,x.id);return r.ownerId&&r.sourceRef&&r.sourceVersion&&r.permittedUse&&r.fields.length&&r.review===null&&DM.sourceReasons(s,x.id).length===0;}),blockers:[...document.querySelectorAll('.p-data-src-blockers li')].map(e=>e.textContent),continueDisabled:document.querySelector('[data-action="data-continue-sources"]').disabled,confirmed:document.querySelectorAll('.p-data-src.is-confirmed').length}})()`, 9881);
  rs.forEach(r => {
    assert.ok(r.n >= 3); assert.equal(r.complete, true, JSON.stringify(r)); assert.equal(r.blockers.length, r.n); assert.ok(r.blockers.every(b => /review and confirm this version/.test(b)));
    assert.equal(r.continueDisabled, true); assert.equal(r.confirmed, 0);
  });
});

test('sample evidence stays in the preview: nothing is persisted and ordinary seeded systems keep their honest records', () => {
  const [preview] = browser([url('requirements', 'jp-newsletter', 'ws-jp-digital-sales', 'review', 'requirements.review')],
    `({persisted:!!(function(){try{return localStorage.getItem(AIAE.store.key)}catch(e){return null}})(),gateApproved:Object.keys(AIAE.ctx().sys.gates).filter(k=>AIAE.ctx().sys.gates[k].status==='approved'&&!AIAE.ctx().sys.gates[k].sample),signed:Object.keys(AIAE.ctx().sys.gates).filter(k=>Object.keys(AIAE.ctx().sys.gates[k].signoffs||{}).length&&k!=='repoBaseline')})`, 9882);
  assert.equal(preview.persisted, false); assert.deepEqual(preview.gateApproved, []); assert.deepEqual(preview.signed, []);
  const [saved] = browser(['systems.html?u=1&ws=ws-jp-digital-sales'], `({sample:typeof AIAE.previewFixtures.finish,preview:AIAE.preview,anyVersion:Object.values(AIAE.store.get().systems).some(s=>s.fixture&&s.context&&(s.context.sources||[]).some(x=>x.permittedUse==='Reference sample · requirements and rules only'))})`, 9883);
  assert.equal(saved.sample, 'function'); assert.equal(saved.preview, false); assert.equal(saved.anyVersion, false);
});

test('every demo tour step has a populated, visible spotlight target in both markets', () => {
  const vm = require('node:vm'), fs = require('node:fs');
  const app = { defineTourSteps(steps) { this.steps = steps; } };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/data/tour-steps.js'), 'utf8'), { window: { AIAE: app } });
  const expr = `(async()=>{const until=Date.now()+3500;let s=null;while(Date.now()<until){s=window.AIAE&&AIAE.tour&&AIAE.tour.activeStep&&AIAE.tour.activeStep();if(s&&document.querySelector(s.highlight))break;await new Promise(r=>setTimeout(r,60));}if(!s)return {step:null};const el=document.querySelector(s.highlight),r=el&&el.getBoundingClientRect();return {step:s.id,found:!!el,w:r?r.width:0,h:r?r.height:0}})()`;
  [['jp-newsletter', 'ws-jp-digital-sales', 9884], ['in-lead-nurturing', 'ws-in-digital-marketing', 9885]].forEach(([sys, ws, port]) => {
    const pages = app.steps.map((s, i) => { const p = Object.assign({}, s.params, { tourId: s.id, tour: i, demo: '1', preview: '1', freeze: '1', u: '1', coach: '0' }); if (p.sys) p.sys = sys; p.ws = ws; return s.page + '.html?' + new URLSearchParams(p); });
    const rs = browser(pages, expr, port);
    rs.forEach((r, i) => { assert.equal(r.step, app.steps[i].id, pages[i]); assert.equal(r.found, true, sys + ' ' + app.steps[i].id + ' target missing'); assert.ok(r.w >= 20 && r.h >= 20, sys + ' ' + app.steps[i].id + ' target is not visible'); });
  });
});
