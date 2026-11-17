const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

const root = path.resolve(__dirname, '..');

test('case-review tour steps highlight real reference sections without inventing approval', () => {
  const steps = [
    ['T30A', 'requirements.approved', 'cases-list'],
    ['T30B', 'requirements.approved', 'cases-decision'],
    ['T30C', 'data.sources', 'cases-lock'],
    ['T30D', 'data.sources', 'uat-draft']
  ];
  const pages = steps.map(([id, checkpoint]) => 'requirements.html?' + new URLSearchParams({
    sys: 'jp-newsletter', ws: 'ws-jp-digital-sales', view: 'cases', at: checkpoint,
    tourId: id, demo: '1', preview: '1', freeze: '1', coach: '0', u: '1'
  }));
  const expression = `({
    step: AIAE.tour.activeStep()?.id,
    target: AIAE.tour.activeTarget(),
    spotlight: !!document.querySelector('.s-tour-spot:not([hidden])'),
    missing: !!document.querySelector('.s-tour__missing'),
    currentCaseVersion: AIAE.requirementsModel.latestCaseVersion(AIAE.ctx().sys)?.number || null,
    approved: AIAE.requirementsModel.currentCasesApproval(AIAE.ctx().sys),
    approvedLock: !!document.querySelector('.p-reqcases-lock[data-locked="true"]')
  })`;
  const result = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9631', '--fresh', '--wait', '900', '--eval', expression, ...pages], {
    cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024, timeout: 90000
  });
  assert.equal(result.status, 0, result.stdout + result.stderr);
  const reports = JSON.parse(result.stdout);
  assert.equal(reports.length, steps.length);
  reports.forEach((report, i) => {
    const actual = report.eval;
    assert.equal(actual.step, steps[i][0]);
    assert.equal(actual.target.key, steps[i][2]);
    assert.equal(actual.target.found, true, steps[i][0] + ' must have a rendered target');
    assert.equal(actual.spotlight, true, steps[i][0] + ' must display the spotlight');
    assert.equal(actual.missing, false);
    assert.equal(actual.currentCaseVersion, null);
    assert.equal(actual.approved, false);
    assert.equal(actual.approvedLock, false);
  });
});
