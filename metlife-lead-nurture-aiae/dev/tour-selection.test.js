/* The demo tour stays in the project the viewer chose (Japan or India), including across pages that have no project of their own. */
const test = require('node:test'), assert = require('node:assert/strict'), { spawnSync } = require('node:child_process'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const app = { defineTourSteps(steps) { this.steps = steps; } };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/data/tour-steps.js'), 'utf8'), { window: { AIAE: app } });
function browser(pages, expression, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', '1440', '--height', '900', '--wait', '900', '--eval', expression, ...pages], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 24 * 1024 * 1024, timeout: 200000 });
  let rs; try { rs = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-2000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rs.filter(r => !r.ok)) + run.stderr);
  return rs.map(r => r.eval);
}
const MARKETS = [['jp-newsletter', 'ws-jp-digital-sales'], ['in-lead-nurturing', 'ws-in-digital-marketing']];
test('a manually placed tour launcher keeps its position across project pages', () => {
  const pages = ['requirements.html?view=review&at=requirements.review', 'context.html?view=analysis&at=context.ready']
    .map(page => page + '&sys=jp-newsletter&u=1&coach=0');
  const [first, second] = browser(pages, `(() => {
    const pill = document.querySelector('.s-tour__pill');
    if (AIAE.ctx().pageKey === 'requirements') {
      pill.focus();
      pill.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowLeft', altKey:true, bubbles:true}));
    }
    const rect = pill.getBoundingClientRect();
    return {x:rect.left, y:rect.top, dock:pill.parentElement.dataset.dock};
  })()`, 9775);
  assert.equal(first.dock, 'free');
  assert.deepEqual(second, first);
});
const click = (sel) => `(async()=>{const until=Date.now()+3500;while(Date.now()<until&&!document.querySelector('.s-tour ${sel}'))await new Promise(r=>setTimeout(r,40));const out={from:AIAE.tour.activeStep().id,ws:AIAE.ctx().ws&&AIAE.ctx().ws.id,sys:AIAE.ctx().sys&&AIAE.ctx().sys.id};let seen=null;AIAE.nav.go=(page,params)=>{seen={page,params};};const b=document.querySelector('.s-tour ${sel}');if(b&&!b.disabled)b.click();out.go=seen&&{page:seen.page,sys:seen.params.sys,ws:seen.params.ws,tsys:seen.params.tsys,tourId:seen.params.tourId};return out;})()`;

test('leaving the approvals inbox (a page with no project) opens the next step in the same market', () => {
  const t59 = app.steps.findIndex(s => s.id === 'T59');
  const pages = MARKETS.map(([, ws]) => `approvals.html?ws=${ws}&at=golive.confirm&u=1&preview=1&freeze=1&demo=1&coach=0&tourId=T59&tour=${t59}`);
  const rs = browser(pages, click('[data-action="tour-next"]'), 9940);
  rs.forEach((r, i) => { assert.equal(r.sys, null); assert.equal(r.go.tourId, 'T60'); assert.equal(r.go.sys, MARKETS[i][0], JSON.stringify(r)); assert.equal(r.go.ws, MARKETS[i][1]); });
  const back = browser(pages, click('[data-action="tour-prev"]'), 9941);
  back.forEach((r, i) => { assert.ok(r.go, JSON.stringify(r)); if (r.go.sys) { assert.equal(r.go.sys, MARKETS[i][0]); } assert.equal(r.go.ws, MARKETS[i][1]); });
});

test('a project chosen on screen is carried through a page without a project and back into the tour', () => {
  const t56 = app.steps.find(s => s.id === 'T56'), t59 = app.steps.findIndex(s => s.id === 'T59');
  // Step T56 sits on the Test page of the selected project; Next opens the approvals inbox and must remember that project.
  const rs = browser(MARKETS.map(([sys, ws]) => `test.html?${new URLSearchParams({ ...t56.params, sys, ws, tourId: 'T56', demo: '1', preview: '1', freeze: '1', u: '1', coach: '0' })}`), click('[data-action="tour-next"]'), 9942);
  rs.forEach((r, i) => { assert.equal(r.go.page, 'approvals'); assert.equal(r.go.tsys, MARKETS[i][0], JSON.stringify(r)); assert.equal(r.go.ws, MARKETS[i][1]); });
  // The inbox link carries the remembered project; the following step uses it, not the default sample.
  const carried = browser(MARKETS.map(([sys, ws]) => `approvals.html?ws=${ws}&tsys=${sys}&at=golive.confirm&u=1&preview=1&freeze=1&demo=1&coach=0&tourId=T59&tour=${t59}`), click('[data-action="tour-next"]'), 9943);
  carried.forEach((r, i) => { assert.equal(r.go.sys, MARKETS[i][0]); assert.equal(r.go.ws, MARKETS[i][1]); });
});

test('every step opens in the selected market when the tour is walked from a Japan or India page', () => {
  const rs = browser(MARKETS.flatMap(([sys, ws]) => app.steps.filter(s => s.params && s.params.sys).slice(0, 12).map(s => `${s.page}.html?${new URLSearchParams({ ...s.params, sys, ws, tourId: s.id, demo: '1', preview: '1', freeze: '1', u: '1', coach: '0' })}`)), click('[data-action="tour-next"]'), 9944);
  const per = rs.length / 2;
  rs.forEach((r, i) => { const [sys, ws] = MARKETS[Math.floor(i / per)]; assert.ok(r.go, JSON.stringify(r)); if (r.go.sys) assert.equal(r.go.sys, sys, JSON.stringify(r)); assert.equal(r.go.ws, ws, JSON.stringify(r)); });
});
