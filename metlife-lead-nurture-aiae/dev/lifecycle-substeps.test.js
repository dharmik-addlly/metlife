const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--width', String(width), '--wait', '400', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('lifecycle groups link to each stage without duplicating single-view stages', () => {
  const cases = [
    ['context', 'context', 'analysis', 'context.ready', ['conversation', 'analysis']],
    ['requirements', 'requirements', 'review', 'requirements.review', []],
    ['data', 'data', 'mapping', 'data.mapping', ['sources', 'mapping', 'flow', 'model']],
    ['design', 'design', 'architecture', 'design.done', []],
    ['cases', 'cases', 'cases', 'data.approved', []],
    ['prototype', 'interactive-prototype', 'prototype', 'prototype.approved', []],
    ['synthetic', 'synthetic-data', 'data', 'synthetic.review', []],
    ['plan', 'plan', 'plan', 'plan.review', []],
    ['build', 'build', 'build', 'build.running', []],
    ['test', 'test', 'final', 'test.evidence', ['final', 'handover']]
  ];
  const pages = cases.map(([,page,view,at]) => page+'.html?'+new URLSearchParams({sys:'jp-newsletter',view,at,u:'1',coach:'0'}));
  const results = browser(`(async()=>{
    for(let i=0;i<150&&!window.AIAE?.booted;i++)await new Promise(r=>setTimeout(r,40));
    const link=document.querySelector('.s-rail__sub[aria-current="page"]');
    const routes=[...document.querySelectorAll('a.s-rail__sub[data-stage="'+link.dataset.stage+'"]')];
    return {stage:link.dataset.stage,parent:new URL(link.href).pathname.split('/').pop(),
      count:routes.length, routes:routes.length>1?routes.map(item=>new URL(item.href).searchParams.get('view')):[]};
  })()`, pages, 9450);
  results.forEach((result,i)=>{
    const [stage,page,,,routes]=cases[i];
    assert.deepEqual(result,{stage,parent:page+'.html',count:routes.length||1,routes},pages[i]);
  });
});

test('Understanding uses one combined analysis loader and replaces it with a detailed summary', () => {
  const results = browser(`(() => ({
    heading:document.querySelector('h1')?.textContent || '',
    loader:document.querySelectorAll('.p-context-analysis-loader').length,
    loaderText:document.querySelector('.p-context-analysis-loader')?.textContent || '',
    animatedRing:document.querySelectorAll('.p-context-analysis-loader__spinner').length,
    percent:document.querySelector('.p-context-analysis-loader__percent')?.textContent.trim() || '',
    extraSections:document.querySelectorAll('.p-context-analysis-loader__progress,.p-context-analysis-loader__note,.p-context-analysis-loader__file,.p-context-analysis-loader__steps').length,
    fileRows:document.querySelectorAll('.p-context-readrow').length,
    processLists:document.querySelectorAll('.p-context-after').length,
    packageDocs:document.querySelectorAll('.p-context-package-doc').length,
    understanding:document.querySelectorAll('.p-context-understanding').length,
    paragraphs:document.querySelectorAll('.p-context-understanding p').length,
    sections:document.querySelectorAll('.p-context-package-section').length,
    toc:document.querySelectorAll('.p-context-package-toc a').length,
    goal:AIAE.ctx().sys.goal,
    handoff:AIAE.ctx().sys.handoff?.destination
  }))()`, [
    'context.html?sys=in-lead-nurturing&view=analysis&at=context.analysing&u=1',
    'context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&u=1'
  ], 9451);

  assert.equal(results[0].loader, 1);
  assert.equal(results[0].heading, 'Understanding');
  assert.match(results[0].loaderText, /Analysing your files/i);
  assert.match(results[0].loaderText, /\d+ of 6 files read/i);
  assert.equal(results[0].animatedRing, 1);
  assert.match(results[0].percent, /^\d+%$/);
  assert.equal(results[0].extraSections, 0);
  assert.equal(results[0].fileRows, 0);
  assert.equal(results[0].processLists, 0);

  assert.equal(results[1].loader, 0);
  assert.equal(results[1].packageDocs, 0);
  assert.equal(results[1].understanding, 1);
  assert.ok(results[1].paragraphs >= 4);
});

test('Test keeps failed-scenario review inside Testing without Results or Issues screens', () => {
  const [result] = browser(`(() => {
    const sys=AIAE.ctx().sys;
    const scenarios=AIAE.testLib.scenarios(sys);
    return {
      views:AIAE.stages.find(s=>s.key==='test').views.map(v=>v.label),
      filters:[...document.querySelectorAll('#p-test-filter a, #p-test-filter button')].map(x=>x.textContent.trim()),
      failedScenario:scenarios.some(s=>s.cases.some(c=>AIAE.testLib.caseResult(sys,s,c).outcome==='failed')),
      heading:document.querySelector('h1')?.textContent.trim()
    };
  })()`, ['test.html?sys=in-lead-nurturing&view=running&at=test.issue&u=1'], 9452);
  assert.deepEqual(result.views, ['Task tests', 'Final system testing', 'Evidence report']);
  assert.ok(result.filters.every(label => !/^Issues\b/i.test(label)));
  assert.equal(result.failedScenario, true);
  assert.match(result.heading, /^Task tests/);
});
