const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const vm = require('node:vm');
const { spawn } = require('node:child_process');
const root = path.resolve(__dirname, '..');
let steps;
const app = { defineTourSteps(value) { steps = value; } };
vm.runInNewContext(fs.readFileSync(path.join(root, 'assets/js/data/tour-steps.js'), 'utf8'), {
  window: { AIAE: app }
});
function tabKey(step) {
  const p = step.params || {};
  const mode = step.page === 'data' ? p.panel || 'diagram'
    : step.page === 'design' && p.view === 'architecture' ? p.kind || 'system'
    : step.page === 'plan' && p.view === 'plan' ? p.tab || 'tasks'
    : step.page === 'context' && p.view === 'analysis' ? p.focus || 'understanding' : step.page==='prototype'?p.jpScreen||p.screen||'app':'';
  return [step.page, p.view || p.step || 'default', mode].join(':');
}

test('Understanding introduction follows processing and shows the completed draft', () => {
  const processing = steps.findIndex(step => step.id === 'T12');
  const introduction = steps.findIndex(step => step.id === 'T12I');
  const details = steps.findIndex(step => step.id === 'T13');
  assert.ok(processing < introduction && introduction < details);
  assert.equal(steps[processing].params.at, 'context.analysing');
  assert.equal(steps[introduction].params.at, 'context.ready');
  assert.equal(steps[introduction].highlight, 'context-page-intro');
  assert.equal(steps[details].params.at, 'context.ready');
});

test('every toured tab starts with its purpose, followed by distinct detail explanations', () => {
  const visited = new Set();
  const titles = new Set();
  steps.forEach((step, index) => {
    const key = tabKey(step);
    if (!visited.has(key)) {
      assert.equal(step.intro, true, `${step.id}: ${key} needs an introduction before its details`);
      visited.add(key);
    }
    assert.ok(step.narration.length > 60, step.id);
    assert.ok(!titles.has(step.title), `Repeated client-facing title: ${step.title}`);
    titles.add(step.title);
    if (index) {
      const previous = steps[index - 1];
      const context = s => [tabKey(s), s.highlight, s.params.demoStage || '',s.params.delivery||'',s.params.jpScreen||'',s.params.screen||'', s.params.node || ''].join('|');
      assert.notEqual(context(previous), context(step), `${step.id} repeats the preceding highlighted area`);
      assert.notEqual(previous.narration, step.narration, step.id);
    }
  });
  assert.equal(steps[0].id, 'T00I');
  assert.equal(steps.at(-1).id, 'T56H');
});

function walk(market, index, folder,track,width=1440) {
  const expected=app.tourStepsFor(track,market.name==='japan'?'JP':'IN');
  const params = new URLSearchParams({ view: 'sign-in', sys: market.sys, tsys: market.sys, ws: market.ws,
    tour: '0', tourId: steps[0].id,track:track, demo: '1', preview: '1', freeze: '1', coach: '0', u: '1' });
  return new Promise((resolve, reject) => {
    const sidebar = `(() => {
      const rail=document.querySelector('.s-rail'),c=AIAE.ctx();
      if(!rail||!c.sys)return null;
      const p=AIAE.lifecycle.progress(c.sys),rows=[...rail.querySelectorAll('a.s-rail__sub[data-stage]')];
      return {overall:p.overallPct,renderedOverall:Number(document.querySelector('.s-mini__pct').textContent.replace('%','')),
        stages:AIAE.aiaeStages().map((s,i)=>({key:s.key,pct:p.stages[s.key].pct,status:p.stages[s.key].status,renderedStatus:rows.filter(a=>a.dataset.stage===s.key).every(a=>a.dataset.status==='done')?'done':null,
          views:p.stages[s.key].tourViews,renderedViews:rows.filter(a=>a.dataset.stage===s.key&&s.views.length>1).map(a=>({view:new URL(a.href).searchParams.get('view'),status:a.dataset.status,check:!!a.querySelector('.s-rail__subicon svg')}))}))};
    })()`;
    const child = spawn(process.execPath, ['dev/smoke.js', '--fresh', '--walk-tour', '--walk-log', path.join(folder, market.name+'-'+track+'-'+width+'.jsonl'),
      '--port', String(Number(process.env.TOUR_WALK_PORT_BASE||9970) + index), '--width', String(width), '--height', '1000', '--wait', '750', '--eval', sidebar, `http://localhost:5175/index.html?${params}`],
    { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
    let stdout = '', stderr = '';
    child.stdout.on('data', chunk => { stdout += chunk; });
    child.stderr.on('data', chunk => { stderr += chunk; });
    child.on('error', reject);
    child.on('close', code => {
      fs.writeFileSync(path.join(folder, market.name+'-'+track+'-'+width+'.json'), stdout);
      let rows;
      try { rows = JSON.parse(stdout); } catch { reject(new Error(stdout.slice(-3000) + stderr)); return; }
      try {
        assert.equal(code, 0, JSON.stringify(rows.filter(row => !row.ok)) + stderr);
        assert.equal(rows.length, expected.length);
        let previous;
        rows.forEach((row, i) => {
          const r = row.walk;
          assert.equal(r.id, expected[i].id);
          assert.equal(r.readOnly, true);
          assert.equal(r.visibleTargets, 1);
          assert.equal(r.inViewport, true);
          assert.equal(r.readable, true);
          if (r.sys) assert.equal(r.sys, market.sys, JSON.stringify(r));
          if (r.ws) assert.equal(r.ws, market.ws, JSON.stringify(r));
          assert.equal(r.clickedAction, expected[i].handoff ? 'auto-next' : i === rows.length - 1 ? 'tour-close' : 'tour-next');
          if(row.eval){
            const p=row.eval;
            assert.equal(p.renderedOverall,p.overall,r.id);
            assert.ok(p.overall>=0&&p.overall<=100,r.id);
            if(previous)assert.ok(p.overall>=previous.overall,`${r.id}: overall progress went backwards`);
            p.stages.forEach((stage,j)=>{
              assert.ok(stage.pct>=0&&stage.pct<=100,r.id);
              if(previous)assert.ok(stage.pct>=previous.stages[j].pct,`${r.id}: ${stage.key} progress went backwards`);
              if(stage.pct===100){assert.equal(stage.status,'done',r.id);assert.equal(stage.renderedStatus,'done',r.id);}
              stage.renderedViews.forEach(v=>{assert.equal(v.status,stage.views[v.view],`${r.id}: ${v.view}`);if(v.status==='done')assert.equal(v.check,true,`${r.id}: ${v.view} needs a checkmark`);});
            });
            previous=p;
          }
        });
        assert.equal(previous.overall,100);
        previous.stages.forEach(s=>assert.equal(s.pct,100,s.key));
        assert.equal(rows.at(-1).walk.finished, true);
        resolve();
      } catch (error) { reject(error); }
    });
  });
}

for(const [trackIndex,track] of ['full','business','technical','qa'].entries())test('actual Next and Finish complete the '+track+' tour in both markets',{concurrency:2,timeout:180000},async t=>{
 const folder=process.env.TOUR_AUDIT_DIR||fs.mkdtempSync(path.join(os.tmpdir(),'metlife-tour-walk-'));fs.mkdirSync(folder,{recursive:true});console.log('Walk evidence: '+folder+' · '+track);
 await Promise.all([{name:'india',sys:'in-lead-nurturing',ws:'ws-in-digital-marketing'},{name:'japan',sys:'jp-newsletter',ws:'ws-jp-digital-sales'}].filter(market=>!process.env.TOUR_WALK_MARKET||market.name===process.env.TOUR_WALK_MARKET).map((market,index)=>t.test(market.name,()=>walk(market,trackIndex*2+index,folder,track,Number(process.env.TOUR_WALK_WIDTH||1440)))));
});
