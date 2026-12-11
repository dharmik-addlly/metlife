const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('workspace settings show only people and access without changing saved defaults', () => {
  const expression = `(async () => {
    const ctx = AIAE.ctx();
    if (ctx.pageKey === 'new-system') {
      AIAE.store.commit('Seed editable workspace defaults', state => {
        const workspaceId = state.session.workspaceId;
        state.session.p_wsSettings = { [workspaceId]: { repoDefaults: { org: 'edited-org', project: 'Edited area' } } };
        state.session.p_wsApprovers = { [workspaceId]: { dataOwner: { person: ctx.user.id, sub: '' } } };
        state.session.wizard = null;
      });
      AIAE.rerender();
      const wizard = AIAE.store.get().session.wizard;
      return { repoOrg: document.querySelector('[name="org"]')?.value, dataOwner: wizard?.approvers?.dataOwner, userId: ctx.user.id };
    }
    ctx.session.userId = 'p-admin';
    AIAE.rerender();
    const actions = document.querySelector('td.p-workspace-member-actions');
    const icons = actions.querySelector('span').getBoundingClientRect();
    const cell = actions.getBoundingClientRect();
    const actionsAligned = getComputedStyle(actions).display === 'table-cell' &&
      Math.abs(icons.top + icons.height / 2 - (cell.top + cell.height / 2)) < 2 &&
      Math.abs(icons.left + icons.width / 2 - (cell.left + cell.width / 2)) < 2;
    document.querySelector('[data-action="p-workspace-create-user"]').click();
    const role = document.querySelector('dialog select[name="role"]');
    const roles = [...role.options].filter(option=>option.value).map(option=>option.value);
    const threeRoles = role.required && !role.multiple && role.value === '' &&
      roles.join(',') === 'dataOwner,technicalOwner,businessOwner';
    document.querySelector('dialog [data-value="secondary"]').click();
    await new Promise(r=>setTimeout(r,230));
    document.querySelector('[data-action="p-workspace-role-access"][data-role="dataOwner"]').click();
    for (const input of document.querySelectorAll('dialog [name=screens]')) input.checked = input.value === 'data.mapping';
    document.querySelector('dialog [data-value="primary"]').click();
    const saved = ctx.session.p_wsRoleScreens[ctx.ws.id].dataOwner.join(',') === 'data.mapping';
    return {
      page: ctx.pageKey,
      heading: document.querySelector('#p-ws-members')?.textContent,
      tabs: document.querySelectorAll('[role="tablist"]').length,
      createUser: !!document.querySelector('[data-action="p-workspace-create-user"]'),
      addPerson: !!document.querySelector('[data-action="p-workspace-add-member"]'),
      editAccess: !!document.querySelector('[data-action="p-workspace-edit-member"]'),
      switchWorkspace: document.body.textContent.includes('Switch workspace'),
      marketSwitcher: !!document.querySelector('[data-action="shell-market-menu"]'),
      actionsAligned,
      threeRoles,
      saved
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9371', '--wait', '600', '--eval', expression,
    'workspace.html?u=1',
    'workspace.html?tab=about&u=1',
    'workspace.html?tab=repos&u=1',
    'workspace.html?tab=approvers&u=1',
    'new-system.html?step=repository&u=1'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout).map(r => r.eval);
  for (const report of reports.slice(0, 4)) {
    assert.deepEqual(report, {
      page: 'workspace',
      heading: 'People & access',
      tabs: 0,
      createUser: true,
      addPerson: false,
      editAccess: true,
      switchWorkspace: false,
      marketSwitcher: true,
      actionsAligned: true,
      threeRoles: true,
      saved: true
    });
  }
  assert.equal(reports[4].repoOrg, 'edited-org');
  assert.equal(reports[4].dataOwner, reports[4].userId);
});


test('an admin can create a user with a password and restrict their project screens', () => {
  const expression = `(async () => {
    const ctx=AIAE.ctx(), one=selector=>document.querySelector(selector);
    const pause=()=>new Promise(resolve=>setTimeout(resolve,250));
    if (ctx.pageKey==='workspace' && ctx.params.setup==='1') {
      ctx.session.userId='p-admin';
      AIAE.rerender();
      one('[data-action="p-workspace-role-access"][data-role="dataOwner"]').click();
      for(const input of document.querySelectorAll('dialog [name="screens"]')) input.checked=['data.mapping','prototype.admin'].includes(input.value);
      one('dialog [data-value="primary"]').click();
      await pause();
      one('[data-action="p-workspace-create-user"]').click();
      const create=one('dialog form');
      const password='TestOnly-Owner93';
      create.elements.name.value='Account Test';
      create.elements.email.value='ISHaan.Verma@example.com';
      create.elements.password.value=password;
      create.elements.role.value='dataOwner';
      create.requestSubmit();
      const duplicateRejected=create.querySelector('[role="alert"]').textContent.includes('already uses this email');
      await pause();
      create.elements.email.value='Account.Test@Example.com';
      create.elements.email.dispatchEvent(new Event('input',{bubbles:true}));
      create.requestSubmit();
      for(let i=0;i<20 && one('dialog[open]');i++) await pause();
      const member=AIAE.workspaceAccess.localUsers(ctx.session)[0];
      return {duplicateRejected,
        created:!!one('tr[data-member="'+member?.userId+'"]') && member.account.person.email==='account.test@example.com',
        passwordHidden:!localStorage.getItem(AIAE.store.key).includes(password) && !JSON.stringify(AIAE.ui.modal.lastData).includes(password)};
    }
    if (ctx.pageKey==='index') {
      const form=one('form[data-form="p-index-login"]');
      AIAE.nav.go=()=>{};
      form.elements.email.value='account.test@example.com';
      form.elements.password.value='Demo123!';
      form.requestSubmit();
      for(let i=0;i<20 && one('#p-index-login-error')?.hidden;i++) await pause();
      const rejectedSharedPassword=one('#p-index-login-error')?.textContent.includes('Invalid email or password');
      const notInDemoAccounts=!one('.p-index-demo').textContent.includes('account.test@example.com');
      form.elements.password.value='TestOnly-Owner93';
      form.requestSubmit();
      for(let i=0;i<20 && AIAE.ctx().user.email!=='account.test@example.com';i++) await pause();
      return {rejectedSharedPassword,notInDemoAccounts,email:AIAE.ctx().user.email};
    }
    if (ctx.pageKey==='workspace') return !!one('[data-action="p-workspace-role-access"],[data-action="p-workspace-create-user"]');
    if (ctx.pageKey==='data') return {view:ctx.view,tabs:[...document.querySelectorAll('#s-viewtabs [role="tab"]')].map(el=>el.textContent.trim()),
      stages:[...new Set([...document.querySelectorAll('.s-rail__sub[data-stage]')].map(el=>el.dataset.stage))].sort(),
      files:!!one('.s-hbtn[data-action="shell-toggle-explorer"]')};
    if (ctx.pageKey==='interactive-prototype') return [...document.querySelectorAll('#s-viewtabs [role="tab"]')].map(el=>el.textContent.trim());
    return ctx.pageKey;
  })()`;
  const project='sys=jp-newsletter&at=design.done&preview=1&coach=0';
  const pages=['workspace.html?u=1&setup=1','index.html','workspace.html','data.html?'+project,
    'interactive-prototype.html?'+project,'data.html?view=sources&'+project,'interactive-prototype.html?surface=lead-gen&'+project,
    'improvements.html?view=business&'+project,'system.html?view=settings&'+project];
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9372','--wait','950','--eval',expression,...pages],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:90000,maxBuffer:8*1024*1024});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const reports=JSON.parse(run.stdout);
  for(const report of reports)assert.deepEqual(report.errors,[],report.page);
  assert.deepEqual(reports.map(r=>r.eval),[{duplicateRejected:true,created:true,passwordHidden:true},
    {rejectedSharedPassword:true,notInDemoAccounts:true,email:'account.test@example.com'},false,{view:'mapping',tabs:['Field mapping'],stages:['data','prototype'],files:false},
    ['Admin Portal'],'systems','systems','systems','systems']);
});
