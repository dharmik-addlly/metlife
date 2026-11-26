const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--wait', '500', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('reference Plan remains read only and starts no generation jobs',()=>{
 const [r]=browser(`({tasks:document.querySelectorAll('.p-plan-task').length,edits:document.querySelectorAll('[data-action="plan-task-edit"]').length,approval:document.querySelectorAll('[data-action="plan-approve"]').length,current:AIAE.planModel.current(AIAE.ctx().sys),running:AIAE.jobs.isRunning(AIAE.ctx().sys,'plan.planning')})`,['plan.html?sys=jp-newsletter&view=plan&at=plan.review&preview=1&freeze=1&u=1'],9571);
 assert.ok(r.tasks>0);assert.equal(r.edits,0);assert.equal(r.approval,0);assert.equal(r.current,null);assert.equal(r.running,false);
});
test('saved Plan does not generate without current Design approval',()=>{
 const [r]=browser(`(()=>{AIAE.preview=false;AIAE.jobs.startGroup(AIAE.ctx().sys.id,['plan.planning']);return {current:AIAE.planModel.current(AIAE.ctx().sys),ready:!!AIAE.planModel.ready(AIAE.ctx().sys),running:AIAE.jobs.isRunning(AIAE.ctx().sys,'plan.planning')};})()`,['plan.html?sys=jp-newsletter&view=plan&at=plan.ready&preview=1&freeze=1&u=1'],9572);
 assert.equal(r.current,null);assert.equal(!!r.ready,false);assert.equal(r.running,false);
});
test('legacy reference route shows only the implementation plan',()=>{
 const [r]=browser(`({text:document.querySelector('main').textContent,links:[...document.querySelectorAll('main a')].map(a=>a.getAttribute('href')),agents:document.querySelectorAll('.p-plan-agent').length})`,['plan.html?sys=jp-newsletter&view=tests&at=plan.review&preview=1&freeze=1&u=1'],9573);
 assert.match(r.text,/Implementation Plan/);assert.doesNotMatch(r.text,/Test scenarios/);assert.equal(r.links.some(href=>/data\.html.*view=cases/.test(href)),false);assert.equal(r.agents,0);
});
