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

test('the active lifecycle stage exposes its real sub-steps without expanding other stages', () => {
  const pages = [
    'context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&u=1',
    'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1',
    'data.html?sys=in-lead-nurturing&view=mapping&at=data.mapping&u=1',
    'design.html?sys=in-lead-nurturing&view=architecture&at=design.done&u=1',
    'plan.html?sys=in-lead-nurturing&view=plan&at=plan.review&u=1',
    'build.html?sys=in-lead-nurturing&view=build&at=build.running&u=1',
    'test.html?sys=in-lead-nurturing&view=results&at=test.fixed&u=1',
    'uat.html?sys=in-lead-nurturing&view=testing&at=uat.testing&u=1',
    'go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.readiness&u=1',
    'operations.html?sys=in-lead-nurturing&view=health&at=golive.done&u=1'
  ];
  const expected = [
    ['Clarification questions', 'Understanding', 'Context package'],
    ['Review & approve'],
    ['Sources', 'Field mapping', 'Lead flow', 'Data model'],
    ['Start design', 'Architecture', 'Prototype & versions'],
    ['Create plan', 'Build plan', 'Tests & approval'],
    ['Sandbox', 'Build', 'Review changes'],
    ['Testing', 'Results', 'Evidence report'],
    ['Release', 'User testing'],
    ['Readiness'],
    ['Connections', 'Overview', 'System health', 'Campaign performance']
  ];
  const results = browser(`(() => ({
    expanded:[...document.querySelectorAll('.s-rail__item[data-expanded="1"]')].map(item => ({
      stage:item.querySelector('.s-rail__label').textContent.trim(),
      labels:[...item.querySelectorAll('.s-rail__sub')].map(link => link.textContent.trim()),
      current:item.querySelector('.s-rail__sub[aria-current="page"]')?.textContent.trim(),
      routes:[...item.querySelectorAll('.s-rail__sub')].map(link => new URL(link.href).searchParams.get('view'))
    }))
  }))()`, pages, 9450);

  results.forEach((result, index) => {
    assert.equal(result.expanded.length, 1, pages[index]);
    assert.deepEqual(result.expanded[0].labels, expected[index], pages[index]);
    assert.ok(result.expanded[0].current, pages[index]);
    assert.equal(result.expanded[0].routes.length, expected[index].length, pages[index]);
    assert.ok(result.expanded[0].routes.every(Boolean), pages[index]);
  });
});

test('Understanding uses one combined analysis loader and replaces it with a detailed summary', () => {
  const results = browser(`(() => ({
    heading:document.querySelector('h1')?.textContent || '',
    loader:document.querySelectorAll('.p-context-analysis-loader').length,
    loaderText:document.querySelector('.p-context-analysis-loader')?.textContent || '',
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
  assert.match(results[0].loaderText, /Analysing all 6 files/i);
  assert.match(results[0].loaderText, /combined understanding/i);
  assert.equal(results[0].fileRows, 0);
  assert.equal(results[0].processLists, 0);

  assert.equal(results[1].loader, 0);
  assert.equal(results[1].packageDocs, 0);
  assert.equal(results[1].understanding, 1);
  assert.ok(results[1].paragraphs >= 4);
});

test('Test keeps failed-scenario review inside Results without an Issues tab or screen', () => {
  const [result] = browser(`(() => ({
    views:AIAE.stages.find(s=>s.key==='test').views.map(v=>v.label),
    filters:[...document.querySelectorAll('#p-test-filter a, #p-test-filter button')].map(x=>x.textContent.trim()),
    failedScenario:!!document.querySelector('#test-issue-review'),
    heading:document.querySelector('h1')?.textContent.trim()
  }))()`, ['test.html?sys=in-lead-nurturing&view=issue&at=test.issue&u=1'], 9452);
  assert.deepEqual(result.views, ['Testing', 'Results', 'Evidence report']);
  assert.ok(result.filters.every(label => !/^Issues\b/i.test(label)));
  assert.equal(result.failedScenario, true);
  assert.equal(result.heading, 'Test results');
});
