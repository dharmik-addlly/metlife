const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
function smoke(port, expression, pages, wait = 600) {
  expression = `(async()=>{const until=Date.now()+10000;while(!window.AIAE?.booted&&Date.now()<until)await new Promise(resolve=>setTimeout(resolve,25));if(!window.AIAE?.booted)throw Error('Application bootstrap did not finish');return (${expression});})()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--fresh', '--wait', String(wait), '--eval', expression, ...pages], {
    cwd: root, encoding: 'utf8', maxBuffer: 32 * 1024 * 1024, timeout: 240000
  });
  let reports;
  try { reports=JSON.parse(run.stdout); } catch (_) { assert.fail(run.stdout.slice(-4000)+run.stderr); }
  assert.equal(run.status,0,JSON.stringify(reports.filter(r=>!r.ok).map(r=>({page:r.page,errors:r.errors,selftest:r.selftest,eval:r.eval})),null,2)+run.stderr);
  return reports;
}

test('every Demo tour step opens its screen and visible spotlight for a first-time viewer', () => {
  const [index] = smoke(9595, 'AIAE.registry.tourSteps.map(({id,page,params,highlight,title,narration}) => ({id,page,params,highlight,title,narration}))',
    ['index.html?tour=0&demo=1&preview=1&freeze=1'], 400);
  const steps = index.eval;
  assert.ok(steps.length > 0);
  assert.equal(new Set(steps.map(step => step.id)).size, steps.length);
  const ids = steps.map(step => step.id);
  assert.ok(ids.indexOf('T28') < ids.indexOf('T30') && ids.indexOf('T30') < ids.indexOf('T30A'));
  assert.ok(ids.indexOf('T30') < ids.indexOf('T36'));
  assert.match(steps.find(step => step.id === 'T30').narration, /Business Owner.*Technical Lead.*data sources/i);
  const pages = steps.map((step, i) => {
    const query = new URLSearchParams({ ...(step.params || {}), tour: String(i), tourId: step.id, demo: '1', preview: '1', freeze: '1', coach: '0' });
    return `${step.page.replace(/\.html$/, '')}.html?${query}`;
  });
  const reports = smoke(9596, `({step:AIAE.tour.activeStep()?.id, target:AIAE.tour.activeTarget(), view:AIAE.ctx()?.view, h1:document.querySelector('h1')?.textContent?.trim()||''})`, pages, 550);
  const problems = reports.flatMap((report, i) => {
    const found = report.eval?.target?.found;
    if (report.ok && report.eval?.step === steps[i].id && found) return [];
    return [{ step: steps[i].id, page: report.page, expectedTarget: steps[i].highlight, activeStep: report.eval?.step, found, errors: report.errors, selftest: report.selftest }];
  });
  assert.deepEqual(problems, []);
});
