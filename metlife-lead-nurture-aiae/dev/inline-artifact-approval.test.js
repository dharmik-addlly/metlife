const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--width', String(width), '--wait', '450', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('Context presents one complete package document with its review and approval', () => {
  const [result] = browser(`(() => ({
    view:AIAE.ctx().view,
    stageViews:AIAE.stage('context').views.map(v=>v.key),
    title:document.querySelector('h1')?.textContent.trim(),
    packageDocs:document.querySelectorAll('.p-context-package-doc').length,
    toc:[...document.querySelectorAll('.p-context-package-toc__label')].map(a=>a.textContent.trim()),
    expected:AIAE.content(AIAE.ctx().sys,'context').package.map(d=>d.title),
    sections:[...document.querySelectorAll('.p-context-package-section')].map(s=>s.querySelector('h2')?.textContent.trim()),
    gate:document.querySelectorAll('[data-action="ctx-pkg-approve"]').length,
    review:document.querySelectorAll('.p-context-package-doc__review .c-btn').length,
    legacyCards:document.querySelectorAll('.p-context-topic,.p-context-needcard,.p-context-bottombar,.p-context-docgrid').length,
    body:document.querySelector('main').textContent
  }))()`, ['context.html?sys=in-lead-nurturing&view=package&at=context.documents&u=1'], 9560);

  assert.equal(result.view, 'package');
  assert.deepEqual(result.stageViews, ['conversation', 'analysis', 'package']);
  assert.equal(result.title, 'Context package');
  assert.equal(result.packageDocs, 1);
  assert.deepEqual(result.toc, result.expected);
  assert.deepEqual(result.sections, result.expected);
  assert.equal(result.gate, 1);
  assert.equal(result.review, 2);
  assert.equal(result.legacyCards, 0);
  assert.doesNotMatch(result.body, /Additional inputs|Upload more|Describe instead/);
});

test('Design reviews architecture and approves the selected prototype without a duplicate review tab', () => {
  const results = browser(`(() => ({
    view:AIAE.ctx().view,
    stageViews:AIAE.stage('design').views.map(v=>v.key),
    architectureReview:document.querySelectorAll('[data-action="design-approve-arch"],[data-action="design-review-architecture"]').length,
    prototypeReview:document.querySelectorAll('[data-action="design-approve-stage"],[data-action="design-review-prototype"]').length,
    gate:document.querySelectorAll('[data-tour="design-gate"]').length,
    duplicateReview:document.querySelectorAll('.p-design-review').length
  }))()`, [
    'design.html?sys=in-lead-nurturing&view=architecture&at=design.done&u=1',
    'design.html?sys=in-lead-nurturing&view=review&at=design.done&u=1'
  ], 9561);

  assert.deepEqual(results[0].stageViews, ['architecture', 'prototype', 'governance', 'preview']);
  assert.equal(results[0].architectureReview, 1);
  assert.equal(results[0].gate, 0);
  assert.equal(results[1].view, 'prototype');
  assert.equal(results[1].prototypeReview, 1);
  assert.equal(results[1].gate, 1);
  assert.equal(results[1].duplicateReview, 0);
});

test('the lifecycle keeps every remaining approval on the artifact it governs', () => {
  const pages = [
    'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1',
    'data.html?sys=in-lead-nurturing&view=model&at=data.model&u=1',
    'plan.html?sys=in-lead-nurturing&view=tests&at=plan.review&u=1',
    'build.html?sys=in-lead-nurturing&view=changes&at=build.review&u=1',
    'test.html?sys=in-lead-nurturing&view=evidence&at=test.evidence&u=1',
    'uat.html?sys=in-lead-nurturing&view=testing&at=uat.ready&u=1',
    'go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.readiness&u=1'
  ];
  const results = browser(`(() => ({gate:document.querySelectorAll('.c-gatebar,[data-tour="decision-bar"],[data-tour$="-gate"]').length, view:AIAE.ctx().view}))()`, pages, 9562);
  results.forEach((result, index) => assert.ok(result.gate > 0, pages[index] + ' has no inline approval'));
});
