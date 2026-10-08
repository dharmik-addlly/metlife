const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('workspace configuration is editable while region identity stays locked', () => {
  const expression = `(() => {
    const ctx = AIAE.ctx();
    if (ctx.pageKey === 'new-system') {
      AIAE.store.commit('Seed editable workspace defaults', state => {
        state.session.p_wsSettings = { 'ws-in-digital-marketing': { repoDefaults: { org: 'edited-org', project: 'Edited area' } } };
        state.session.p_wsApprovers = { 'ws-in-digital-marketing': { dataOwner: { person: 'p-priya', sub: '' } } };
        state.session.wizard = null;
      });
      AIAE.rerender();
      const wizard = AIAE.store.get().session.wizard;
      return { repoOrg: document.querySelector('[name="org"]')?.value, dataOwner: wizard?.approvers?.dataOwner };
    }
    return {
      page: ctx.pageKey,
      editAbout: !!document.querySelector('[data-action="p-workspace-edit-about"]'),
      editRepo: !!document.querySelector('[data-action="p-workspace-edit-repo"]'),
      changeApprover: !!document.querySelector('[data-action="p-workspace-edit-role"]'),
      switchWorkspace: document.body.textContent.includes('Switch workspace'),
      regionLocked: document.body.textContent.includes('Region is fixed') || document.body.textContent.includes('India workspace')
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9371', '--wait', '600', '--eval', expression,
    'workspace.html?tab=about&u=1',
    'workspace.html?tab=repos&u=1',
    'workspace.html?tab=approvers&u=1',
    'new-system.html?step=repository&u=1'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout).map(r => r.eval);
  assert.equal(reports[0].editAbout, true);
  assert.equal(reports[1].editRepo, true);
  assert.equal(reports[2].changeApprover, true);
  for (const report of reports.slice(0, 3)) assert.equal(report.switchWorkspace, false);
  assert.equal(reports[0].regionLocked, true);
  assert.equal(reports[3].repoOrg, 'edited-org');
  assert.equal(reports[3].dataOwner, 'p-priya');
});
