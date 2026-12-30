const test=require('node:test');
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const path=require('node:path');
const root=path.resolve(__dirname,'..');
function browser(expression,width,pages=['workspace.html?u=1']) {
  const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(14100+width),'--width',String(width),'--height','844','--wait','1000','--eval',expression,...pages],{cwd:root,encoding:'utf8',timeout:90000,maxBuffer:12e6});
  assert.equal(run.status,0,run.stdout+run.stderr);
  return JSON.parse(run.stdout).map(row=>{assert.deepEqual(row.errors,[],row.page);assert.equal(row.overflowX,false,row.page);assert.equal(row.eval.evalError,undefined,JSON.stringify(row.eval));return row.eval;});
}
for(const width of [1440,1024,390])test(`workspace settings matches React layout and keeps local controls usable (${width}px)`,()=>{
  const [r]=browser(`(async()=>{
    const A=AIAE, one=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)];
    const pause=()=>new Promise(resolve=>setTimeout(resolve,250));
    A.store.session().userId='p-admin';A.rerender();
    const footer=one('.p-workspace-pagination').getBoundingClientRect();
    const result={heading:one('h1').textContent,headingCount:all('h1').length,
      tabs:all('.p-workspace-tabs [role=tab]').map(el=>el.textContent),
      columns:all('.p-workspace-table thead th').map(el=>el.textContent),
      footerVisible:footer.bottom<=innerHeight&&footer.top>0,
      pageFits:document.documentElement.scrollHeight<=innerHeight+1,
      info:all('.p-workspace-settings__head button').length,
      refreshSize:one('[data-action=p-workspace-refresh] svg').getBoundingClientRect().width,
      mobileTableScroll:one('.p-workspace-table-scroll').scrollWidth>one('.p-workspace-table-scroll').clientWidth,
      protectedByAdmin:true};
    const next=one('.p-workspace-pagination [aria-label="Next page"]'),box=next.getBoundingClientRect();
    result.nextHit=next.contains(document.elementFromPoint(box.left+box.width/2,box.top+box.height/2));
    next.click();await pause();
    result.nextPage=one('.p-workspace-table tbody tr td').textContent==='11';
    one('.p-workspace-pagination [aria-label="Previous page"]').click();await pause();
    const tabs=one('[role=tablist]');one('[data-tab=people]').focus();
    one('[data-tab=people]').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));await pause();
    result.keyboardRegion=one('#settings-tab-region').getAttribute('aria-selected')==='true'&&document.activeElement.id==='settings-tab-region';
    result.regionLabels=all('.p-workspace-detail-grid dt').map(el=>el.textContent);
    result.regionValues=all('.p-workspace-detail-grid dd').map(el=>el.textContent);
    result.regionFits=one('.p-workspace-settings').getBoundingClientRect().bottom<=innerHeight+1;
    const details=one('.p-workspace-advanced');result.advancedCollapsed=!details.open;
    result.roleOnlyInRoles=!one('[data-action=p-workspace-role-access]');
    one('#settings-tab-region').dispatchEvent(new KeyboardEvent('keydown',{key:'End',bubbles:true}));await pause();
    result.keyboardRoles=one('#settings-tab-roles').getAttribute('aria-selected')==='true'&&document.activeElement.id==='settings-tab-roles';
    const tabBounds=one('.p-workspace-tabs').getBoundingClientRect(),roleBounds=one('#settings-tab-roles').getBoundingClientRect();
    result.roleTabVisible=roleBounds.left>=tabBounds.left-1&&roleBounds.right<=tabBounds.right+1;
    result.rolesScrollable=one('.p-workspace-tabpanel').scrollHeight>one('.p-workspace-tabpanel').clientHeight;
    const before=JSON.stringify(A.store.session().p_wsRoleScreens||{});
    one('[data-action=p-workspace-role-access][data-role=dataOwner]').click();await pause();
    one('dialog [name=screens]').checked=!one('dialog [name=screens]').checked;
    one('dialog [data-value=secondary]').click();await pause();
    result.cancelUnchanged=JSON.stringify(A.store.session().p_wsRoleScreens||{})===before;
    one('[data-action=p-workspace-role-access][data-role=dataOwner]').click();await pause();
    for(const input of all('dialog [name=screens]'))input.checked=input.value==='data.mapping';
    one('dialog [data-value=primary]').click();await pause();
    result.policySaved=A.store.session().p_wsRoleScreens[A.ctx().ws.id].dataOwner.join(',')==='data.mapping';
    one('#settings-tab-roles').focus();one('#settings-tab-roles').dispatchEvent(new KeyboardEvent('keydown',{key:'Home',bubbles:true}));await pause();
    result.keyboardHome=one('#settings-tab-people').getAttribute('aria-selected')==='true'&&document.activeElement.id==='settings-tab-people';
    const trigger=one('[data-action=p-workspace-filter]');trigger.click();
    const search=one('.p-workspace-filter-popover [name=q]');search.value='Kenji';search.dispatchEvent(new Event('input',{bubbles:true}));
    result.searchMatches=all('.p-workspace-table tbody tr').length===1&&one('.p-workspace-table tbody').textContent.includes('Kenji Sato');
    search.value='';search.dispatchEvent(new Event('input',{bubbles:true}));
    const role=one('.p-workspace-filter-popover [name=role]');role.value='viewer';role.dispatchEvent(new Event('change',{bubbles:true}));
    result.roleMatches=all('.p-workspace-table tbody tr').length>0&&all('.p-workspace-table tbody tr').every(row=>row.textContent.includes('Viewer'));
    role.value='';role.dispatchEvent(new Event('change',{bubbles:true}));
    const status=one('.p-workspace-filter-popover [name=status]');status.value='pending';status.dispatchEvent(new Event('change',{bubbles:true}));
    result.noMatches=!!one('.p-workspace-empty')&&one('.p-workspace-empty').textContent.includes('No people match');
    one('[data-action=p-workspace-clear-filters]').click();await pause();
    result.cleared=!one('.p-workspace-empty')&&one('.p-workspace-filter-count').hidden;
    const size=one('#p-workspace-page-size');size.value='20';size.dispatchEvent(new Event('change',{bubbles:true}));
    result.pageSize=all('.p-workspace-table tbody tr').length===A.workspaceAccess.members(A.ctx().session,A.ctx().ws).length;
    A.store.session().userId='u-aiko';A.rerender();
    result.restricted=one('.p-workspace-body').textContent.includes('restricted')&&!one('[data-action=p-workspace-create-user]');
    return result;
  })()`,width);
  assert.equal(r.heading,'Workspace settings');assert.equal(r.headingCount,1);assert.equal(r.info,1);
  assert.deepEqual(r.tabs,['People & access','About this region','Role access']);
  assert.deepEqual(r.columns,['No.','Person','Role','Status','Actions']);
  assert.deepEqual(r.regionLabels,['Workspace','Region','Environment','Status','Your workspace role']);
  assert.deepEqual(r.regionValues,['ws-jp-digital-sales','JP','Local prototype','Active','Regional admin']);
  for(const key of ['nextHit','nextPage','footerVisible','pageFits','keyboardRegion','regionFits','advancedCollapsed','roleOnlyInRoles','roleTabVisible','keyboardRoles','keyboardHome','rolesScrollable','cancelUnchanged','policySaved','searchMatches','roleMatches','noMatches','cleared','pageSize','restricted'])assert.equal(r[key],true,`${width}: ${key}`);
  assert.ok(r.refreshSize>=15,JSON.stringify(r));
  if(width===390)assert.equal(r.mobileTableScroll,true);
});
test('workspace settings retains loading, error and empty states inside its unchanged tabs',()=>{
  const results=browser(`(()=>{AIAE.store.session().userId='p-admin';AIAE.rerender();return {sim:AIAE.ctx().sim,tabs:document.querySelectorAll('.p-workspace-tabs [role=tab]').length,text:document.querySelector('main').textContent,loading:!!document.querySelector('.c-skel-table'),create:!!document.querySelector('[data-action=p-workspace-create-user]')};})()`,1440,['workspace.html?sim=loading&u=1','workspace.html?sim=error&u=1','workspace.html?sim=empty&u=1']);
  results.forEach(r=>assert.equal(r.tabs,3));
  assert.equal(results[0].loading,true);
  assert.match(results[1].text,/People could not be loaded/);
  assert.match(results[2].text,/No people in this workspace yet/);assert.equal(results[2].create,true);
});

test('Role access deep links preserve saved screen access across reloads and market admins need no About disclosure',()=>{
  const rows=browser(`(async()=>{
    const A=AIAE,one=s=>document.querySelector(s);
    A.store.session().userId='p-jp-admin';A.rerender();
    await new Promise(resolve=>setTimeout(resolve,250));
    const bar=one('.p-workspace-tabs').getBoundingClientRect(),item=one('#settings-tab-roles').getBoundingClientRect();
    const result={visible:item.left>=bar.left-1&&item.right<=bar.right+1,selected:one('#settings-tab-roles').getAttribute('aria-selected')==='true',panel:!!one('#settings-panel-roles'),role:!!one('[data-action=p-workspace-role-access][data-role=dataOwner]')};
    if(A.ctx().params.save==='1'){
      one('[data-action=p-workspace-role-access][data-role=dataOwner]').click();
      for(const input of document.querySelectorAll('dialog [name=screens]'))input.checked=input.value==='data.mapping';
      one('dialog [data-value=primary]').click();
      await new Promise(resolve=>setTimeout(resolve,250));
    }
    result.saved=A.workspaceAccess.screenGrants(A.store.session(),A.ctx().ws.id,'dataOwner').join(',')==='data.mapping';
    one('[data-tab=region]').click();
    result.noExtraControls=!one('.p-workspace-advanced')&&!one('[data-action=p-workspace-role-access]');
    return result;
  })()`,390,['workspace.html?tab=roles&save=1&u=1','workspace.html?tab=roles&u=1']);
  rows.forEach(row=>assert.deepEqual(row,{visible:true,selected:true,panel:true,role:true,saved:true,noExtraControls:true}));
});
