const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');

test('sidebar sections toggle independently and remember choices across navigation and reload', () => {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '13946', '--wait', '650', '--eval', `(() => {
    const button = stage => document.querySelector('.s-rail__toggle[data-stage="'+stage+'"]');
    const open = stage => button(stage).getAttribute('aria-expanded') === 'true';
    const toggle = stage => button(stage).click();
    if (AIAE.ctx().pageKey === 'context') {
      const initial = open('context');
      toggle('data'); toggle('design'); toggle('context'); AIAE.rerender();
      return {initial, independent:open('data') && open('design'), collapsed:!open('context'), current:document.querySelector('.s-rail__item[data-active="1"]').dataset.stage};
    }
    const retained = !open('context') && open('data') && open('design');
    if (!AIAE.ctx().params.verify) {
      const initial = open('requirements'); toggle('requirements');
      return {retained, initial, collapsed:!open('requirements'), siblings:open('data') && open('design')};
    }
    return {retained, collapsed:!open('requirements'), activeLinks:document.querySelectorAll('.s-rail__sub[aria-current="page"]').length};
  })()`,
    'context.html?sys=jp-newsletter&at=context.ready&u=1&coach=0',
    'requirements.html?sys=jp-newsletter&at=requirements.review&u=1&coach=0',
    'requirements.html?sys=jp-newsletter&at=requirements.review&u=1&coach=0&verify=1'
  ], {cwd:path.resolve(__dirname, '..'), encoding:'utf8', timeout:60000, maxBuffer:8e6});
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout);
  for (const report of reports) assert.deepEqual(report.errors, []);
  assert.deepEqual(reports.map(r => r.eval), [
    {initial:true, independent:true, collapsed:true, current:'context'},
    {retained:true, initial:true, collapsed:true, siblings:true},
    {retained:true, collapsed:true, activeLinks:0}
  ]);
});
