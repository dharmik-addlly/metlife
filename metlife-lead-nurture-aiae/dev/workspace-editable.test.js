const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('Admin Settings offers default roles and preserves workspace approval defaults', () => {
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
      document.querySelector('[data-action="wz-acknowledge"]').click();
      AIAE.nav.setView('', { step: 'repository' });
      const wizard = AIAE.store.get().session.wizard;
      return { repoOrg: document.querySelector('[name="org"]')?.value, dataOwner: wizard?.approvers?.dataOwner, userId: ctx.user.id };
    }
    ctx.session.userId = 'p-admin';
    AIAE.rerender();
    document.querySelector('[data-tab=people]').click();
    const actions = document.querySelector('td.p-workspace-member-actions');
    const icons = actions.querySelector('span').getBoundingClientRect();
    const cell = actions.getBoundingClientRect();
    const actionsAligned = getComputedStyle(actions).display === 'table-cell' &&
      Math.abs(icons.top + icons.height / 2 - (cell.top + cell.height / 2)) < 2 &&
      Math.abs(icons.left + icons.width / 2 - (cell.left + cell.width / 2)) < 2;
    document.querySelector('[data-action="p-workspace-create-user"]').click();
    const role = document.querySelector('dialog select[name="role"]');
    const roles = [...role.options].filter(option=>option.value).map(option=>option.value);
    const defaultRoles = role.required && !role.multiple && role.value === '' &&
      ['marketAdmin','dataOwner','technicalOwner','businessOwner','productOwner','qaLead','securityOwner','prReviewer','deploymentOwner','viewer',
        'businessAnalyst','businessDevelopmentExecutive'].every(value=>roles.includes(value)) &&
      !roles.includes('uatBiz') && !roles.includes('uatTech');
    document.querySelector('dialog [data-value="secondary"]').click();
    await new Promise(r=>setTimeout(r,230));
    document.querySelector('[data-tab=roles]').click();
    document.querySelector('[data-action="p-workspace-role-access"][data-role="dataOwner"]').click();
    for (const input of document.querySelectorAll('dialog [name=screens]')) input.checked = input.value === 'data.mapping';
    document.querySelector('dialog [data-value="primary"]').click();
    const saved = ctx.session.p_wsRoleScreens[ctx.ws.id].dataOwner.join(',') === 'data.mapping';
    document.querySelector('[data-tab=people]').click();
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
      defaultRoles,
      formerUatAccess: JSON.stringify(AIAE.workspaceAccess.ownerRoles({screenRoles:['uatBiz','uatTech']}))==='["businessAnalyst","qaLead"]' &&
        AIAE.workspaceAccess.screenGrants({p_wsRoleScreens:{[ctx.ws.id]:{uatBiz:['requirements.review']}}},ctx.ws.id,'businessAnalyst').join(',')==='requirements.review',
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
      heading: 'People',
      tabs: 1,
      createUser: true,
      addPerson: false,
      editAccess: true,
      switchWorkspace: false,
      marketSwitcher: true,
      actionsAligned: true,
      defaultRoles: true,
      formerUatAccess: true,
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
      one('[data-tab=roles]').click();
      one('[data-action="p-workspace-role-access"][data-role="dataOwner"]').click();
      for(const input of document.querySelectorAll('dialog [name="screens"]')) input.checked=['data.mapping','prototype.admin'].includes(input.value);
      one('dialog [data-value="primary"]').click();
      await pause();
      one('[data-tab=people]').click();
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
  const project='sys=jp-newsletter&at=prototype.approved&preview=1&coach=0';
  const pages=['workspace.html?u=1&setup=1','index.html','workspace.html','data.html?'+project,
    'interactive-prototype.html?'+project,'data.html?view=sources&'+project,'interactive-prototype.html?surface=lead-gen&'+project,
    'improvements.html?view=business&'+project,'system.html?view=settings&'+project];
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9372','--wait','950','--eval',expression,...pages],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:90000,maxBuffer:8*1024*1024});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const reports=JSON.parse(run.stdout);
  for(const report of reports)assert.deepEqual(report.errors,[],report.page);
  assert.deepEqual(reports.map(r=>r.eval),[{duplicateRejected:true,created:true,passwordHidden:true},
    {rejectedSharedPassword:true,notInDemoAccounts:true,email:'account.test@example.com'},false,{view:'mapping',tabs:[],stages:['data','prototype'],files:false},
    ['Admin Portal'],{view:'mapping',tabs:[],stages:['data','prototype'],files:false},'systems','systems','systems']);
});


test('only regional admins create markets and projects stay in their assigned market', () => {
  const expression = `(async () => {
    const A=AIAE, ctx=A.ctx(), one=selector=>document.querySelector(selector);
    const wait=async check=>{
      for(let i=0;i<110;i++){
        const value=check();
        if(value)return value;
        await new Promise(resolve=>setTimeout(resolve,40));
      }
      throw Error('Timed out: '+check);
    };
    if(ctx.params.adminSetup==='1'){
      A.store.commit('Select regional test account',st=>{st.session.userId='p-admin';});
      A.rerender();
      one('[data-tab=region]').click();
      one('.p-workspace-advanced').open=true;
      one('[data-action=p-workspace-create-market]').click();
      const form=await wait(()=>one('dialog[open] form'));
      const navigate=A.nav.go;
      let target;
      A.nav.go=(page,params)=>{target={page,params};};
      form.elements.name.value='Singapore';
      form.elements.code.value='JP';
      form.requestSubmit();
      const duplicate=await wait(()=>form.querySelector('[role=alert]')?.textContent.includes('already in use'));
      form.elements.code.value='sg';
      form.elements.code.dispatchEvent(new Event('input',{bubbles:true}));
      form.elements.timeZone.value='Asia/Singapore';
      form.requestSubmit();
      await wait(()=>target);
      A.nav.go=navigate;
      return {duplicate,created:target.page==='workspace'&&target.params.ws==='ws-market-sg'&&A.workspace('ws-market-sg').market==='SG'};
    }
    if(ctx.pageKey==='workspace'&&ctx.params.checkMarket==='1'){
      const wid='ws-market-sg';
      const persisted=ctx.ws.id===wid&&A.market('SG').tz==='Asia/Singapore';
      one('[data-tab=roles]').click();
      one('[data-action=p-workspace-role-access][data-role=qaLead]').click();
      const form=await wait(()=>one('dialog[open] form'));
      const defaults=[...form.querySelectorAll('[name=screens]:checked')].map(input=>input.value);
      for(const input of form.querySelectorAll('[name=screens]'))input.checked=input.value==='cases.cases';
      form.requestSubmit();
      return {persisted,defaults:defaults.includes('cases.cases')&&!defaults.includes('project.settings'),
        overridden:A.workspaceAccess.screenGrants(ctx.session,wid,'qaLead').join(',')==='cases.cases'};
    }
    if(ctx.pageKey==='new-system'&&ctx.params.createProject==='1'){
      one('[data-action=wz-acknowledge]').click();
      await wait(()=>A.ctx().session.wizard?.preparationAcknowledged);
      const current=A.ctx(), draft=current.session.wizard;
      A.store.commit('Set project inputs',()=>{
        draft.name='Singapore Lead Intake';
        draft.nameEdited=true;
        draft.docs.example={status:'described',text:'Collect enquiries for advisor follow-up.'};
      });
      let target;
      A.nav.go=(page,params)=>{target={page,params};};
      A.runAction('wz-finish',{dataset:{later:'1'}});
      const project=target&&A.store.sys(target.params.sys);
      return {workspace:draft.workspaceId==='ws-market-sg',creator:project?.createdBy==='p-admin',
        created:project?.market==='SG'&&project?.workspaceId==='ws-market-sg',linked:target?.page==='context'};
    }
    if(ctx.pageKey==='context') return {market:ctx.sys.market==='SG',workspace:ctx.sys.workspaceId==='ws-market-sg',loaded:!document.body.textContent.includes("This view didn't load")};
    if(ctx.params.marketAdmin==='1'){
      A.store.commit('Select market test account',st=>{st.session.userId='p-jp-admin';st.session.workspaceId='ws-jp-digital-sales';});
      A.rerender();
      A.runAction('p-workspace-create-market',{dataset:{}});
      return {locked:!!one('.s-ws--locked'),access:!!one('[data-action=p-workspace-create-user]'),
        noMarketCreation:!one('[data-action=p-workspace-create-market], dialog[open]')};
    }
    if(ctx.pageKey==='new-system'){
      one('[data-action=wz-acknowledge]').click();
      const draft=await wait(()=>A.ctx().session.wizard?.preparationAcknowledged&&A.ctx().session.wizard);
      return {locked:draft.workspaceId==='ws-jp-digital-sales'&&draft.market==='JP',noMarketCreation:!one('[data-action=p-workspace-create-market]')};
    }
    return {locked:ctx.marketScope.id==='ws-jp-digital-sales'&&!!one('.s-ws--locked'),
      ownsProjectWizard:A.nav.href('new-system',{ws:ctx.marketScope.id}).includes('ws=ws-jp-digital-sales'),
      noSwitcher:!one('[data-action=shell-market-menu]')};
  })()`;
  const pages=[
    'workspace.html?u=1&coach=0&adminSetup=1',
    'workspace.html?ws=ws-market-sg&checkMarket=1&coach=0',
    'new-system.html?ws=ws-market-sg&createProject=1&coach=0',
    'context.html?sys=singapore-lead-intake&coach=0',
    'workspace.html?ws=ws-market-sg&marketAdmin=1&coach=0',
    'systems.html?ws=ws-market-sg&coach=0',
    'new-system.html?ws=ws-market-sg&coach=0'
  ];
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9378','--wait','800','--eval',expression,...pages],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:65000,maxBuffer:8e6});
  assert.equal(run.status,0,run.error?.message+' '+run.stdout+run.stderr);
  for(const row of JSON.parse(run.stdout)){
    assert.deepEqual(row.errors,[],row.page);
    assert.equal(row.overflowX,false,row.page);
    assert.ok(Object.keys(row.eval).length);
    for(const result of Object.values(row.eval))assert.equal(result,true,row.page+' '+JSON.stringify(row.eval));
  }
});
