const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');

test('creation and tour definitions match the simplified product flow', () => {
  const wizard = read('assets/js/pages/new-system.js');
  const core = read('assets/js/core.js');
  const tour = read('assets/js/data/tour-steps.js');

  assert.doesNotMatch(wizard, /key:\s*'setup',\s*label:\s*'Setup'/);
  assert.doesNotMatch(core, /key:\s*'setup',\s*label:\s*'Your lead management setup'/);
  assert.match(wizard, /\{ key: 'start', label: 'Inputs' \}[\s\S]*\{ key: 'people', label: 'Approvers' \}[\s\S]*\{ key: 'repository', label: 'Repository' \}/);
  assert.match(tour, /var included = \[[\s\S]*'T07'[\s\S]*'T10'/);
  const included = tour.match(/var included = \[([\s\S]*?)\];/)[1];
  assert.doesNotMatch(included, /'T08'|'T09'|'T19'/);
  assert.match(included, /'T59'[\s\S]*'T60'[\s\S]*'T61'/);
  assert.match(tour, /delete clean\.actions/);
});

test('key screens expose one clear primary interaction and compact summaries', () => {
  const expression = `(() => {
    const page = AIAE.ctx().pageKey;
    const visible = selector => [...document.querySelectorAll(selector)].filter(el => !el.hidden && el.offsetParent !== null);
    const result = {
      page,
      filesControls: visible('.s-hbtn[data-action="shell-toggle-explorer"]').length,
      askDrawers: visible('#s-ask').length,
      nativeComposers: visible('.p-context-composer textarea, .p-change-chat textarea, .p-design-protochat textarea').length,
      kpis: visible('.c-kpi').length,
      reportIssue: visible('button').filter(el => /report issue/i.test(el.textContent)).length,
      requirementCards: visible('.p-requirements-req').length,
      requirementTotal: page === 'requirements' ? AIAE.requirementsModel.active(AIAE.ctx().sys).length : 0,
      previousAnswers: visible('details.p-context-previous').length,
      setupStep: document.body.textContent.includes('Your lead management setup')
    };
    if (page === 'context') {
      const button = document.querySelector('[data-action="shell-toggle-ask"]');
      if (button) button.click();
      result.askDrawersAfter = visible('#s-ask').length;
      result.nativeComposersAfter = visible('.p-context-composer textarea').length;
    }
    return result;
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--acknowledge-setup', '--port', '9351', '--wait', '800', '--eval', expression,
    'new-system.html?step=people&u=1',
    'context.html?sys=in-lead-nurturing&view=questions&at=context.questions&u=1',
    'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1',
    'test.html?sys=in-lead-nurturing&view=running&at=test.issue&u=1',
    'uat.html?sys=in-lead-nurturing&view=testing&at=uat.testing&u=1',
    'operations.html?sys=in-lead-nurturing&view=overview&at=acceptance.approved&u=1'
  ], { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout).map(r => r.eval);
  for (const report of reports) assert.equal(report.filesControls <= 1, true, report.page);
  assert.equal(reports[0].setupStep, false);
  assert.equal(reports[1].nativeComposers, 0);
  assert.equal(reports[1].askDrawersAfter, 1);
  assert.equal(reports[1].nativeComposersAfter, 0);
  assert.equal(reports[2].requirementCards, reports[2].requirementTotal);
  assert.equal(reports[3].kpis, 0);
  assert.equal(reports[4].reportIssue <= 1, true);
  assert.equal(reports[5].kpis <= 3, true);
});
