const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');

test('sidebar sections toggle independently and remember choices across navigation and reload', () => {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '13946', '--wait', '650', '--eval', `(async () => {
    for(let i=0;i<150&&!window.AIAE?.booted;i++)await new Promise(r=>setTimeout(r,40));
    const wait = () => new Promise(resolve => setTimeout(resolve, 100));
    const button = group => document.querySelector('.s-rail__group-toggle[data-group="'+group+'"]');
    const panel = group => document.getElementById('s-rail-group-'+group);
    const expanded = group => button(group).getAttribute('aria-expanded') === 'true' && !panel(group).hidden;
    const names = [...document.querySelectorAll('.s-rail__group-toggle .s-rail__label')].map(label => label.textContent);
    if (AIAE.ctx().pageKey === 'context') {
      const initial = expanded('requirements') && expanded('design');
      button('design').click(); await wait();
      const independent = !expanded('design') && expanded('requirements') && expanded('handover');
      button('testing').click(); await wait();
      document.querySelector('#s-rail-group-requirements [data-action="shell-toggle-explorer"]').click(); await wait();
      return {names,initial,independent,closed:!expanded('testing'),inputs:AIAE.shell.state().explorer};
    }
    const retained = !expanded('design') && !expanded('testing') && expanded('requirements');
    button('design').click(); await wait();
    return {names,retained,reopened:expanded('design'),active:document.querySelector('.s-rail__sub[aria-current="page"]').textContent.trim()};
  })()`,
    'context.html?sys=jp-newsletter&at=context.ready&u=1&coach=0',
    'requirements.html?sys=jp-newsletter&at=requirements.review&u=1&coach=0'
  ], {cwd:path.resolve(__dirname, '..'), encoding:'utf8', timeout:60000, maxBuffer:8e6});
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout);
  for (const report of reports) assert.deepEqual(report.errors, []);
  const names = ['Requirements','Design','Validation','Build','Handover'];
  assert.deepEqual(reports.map(r => r.eval), [
    {names,initial:true,independent:true,closed:true,inputs:true},
    {names,retained:true,reopened:true,active:'Business requirements'}
  ]);
});
