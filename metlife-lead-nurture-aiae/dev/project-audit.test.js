const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

for (const width of [1440,390]) test(`project audit logs and Excel export (${width}px)`, () => {
  const id = 'audit-test-project';
  const pages = ['systems.html?u=1&coach=0&create=1', ...['audit','settings','audit'].map((view,i) =>
    'system.html?sys='+id+'&view='+view+'&coach=0'+(i===0?'&initial=1':''))];
  const expression = `(async () => {
    const A = AIAE, ctx = A.ctx(), id = '${id}';
    const wait = () => new Promise(resolve => setTimeout(resolve,140));
    if (ctx.pageKey === 'systems') {
      A.model.createSystem({id,templateId:'jp-newsletter',overrides:{name:'Audit test project'}});
      A.model.createSystem({id:'another-audit-test-project',templateId:'jp-newsletter',overrides:{name:'Other project'}});
      return {created:!!A.store.sys(id)};
    }
    if (ctx.view === 'settings') {
      const sys = ctx.sys, auditCount = sys.audit.length;
      document.querySelector('[data-action=shell-sys-menu]').click();
      const link = [...document.querySelectorAll('[role=menuitem]')].find(el=>el.textContent.trim()==='Audit logs');
      const menuOpensAudit = link && new URL(link.href).searchParams.get('view')==='audit' && new URL(link.href).searchParams.get('sys')===id;
      const tabs=[...document.querySelectorAll('#s-viewtabs [role=tab]')];
      const auditTab=tabs.at(-1);
      const tabOpensAudit=tabs.map(tab=>tab.textContent.trim()).join(',')==='Overview,Settings,Audit logs'&&new URL(auditTab.href).searchParams.get('view')==='audit';
      A.ui.closeOverlay();
      const form = () => document.querySelector('[data-form=p-system-general]');
      form().querySelector('[name=name]').value='Audit test project updated';
      form().requestSubmit(); await wait();
      form().requestSubmit(); await wait();
      const changes = sys.audit.filter(entry=>entry.action==='Edit system details');
      const previewCount = sys.audit.length;
      A.preview = true;
      A.store.commit('Sample edit',state=>{state.systems[id].name='Sample only';});
      A.preview = false;
      return {menuOpensAudit,tabOpensAudit,recorded:changes.length===1&&sys.audit.length===auditCount+1,
        person:changes[0]?.actor.name===ctx.user.name,screen:changes[0]?.screen.label==='System settings',
        timestamp:Number.isFinite(changes[0]?.at),demoKeptSeparate:A.store.sys(id).audit.length===previewCount&&A.store.sys(id).name==='Audit test project updated',
        separateProjects:!A.store.sys('another-audit-test-project').audit.some(e=>e.action==='Edit system details')};
    }
    if (new URL(location.href).searchParams.has('initial')) {
      const table=document.querySelector('[data-project-audit]');
      return {noInventedEdits:!!table&&!table.textContent.includes('Edit system details'),
        auditTabSelected:document.querySelector('#s-viewtabs-audit')?.getAttribute('aria-selected')==='true'};
    }
    const visible = [...document.querySelectorAll('[data-project-audit] tbody tr')].map(tr=>[...tr.cells].map(td=>td.textContent.trim()));
    const button=document.querySelector('[data-action=p-system-audit-export]');
    const click=HTMLAnchorElement.prototype.click;
    let download;
    HTMLAnchorElement.prototype.click=function(){
      if(!this.download)return click.apply(this,arguments);
      download={name:this.download,blob:fetch(this.href).then(r=>r.arrayBuffer())};
    };
    button.click();
    for(let i=0;i<40&&!download;i++)await wait();
    HTMLAnchorElement.prototype.click=click;
    const book=download&&XLSX.read(await download.blob), sheet=book&&book.Sheets['Audit logs'];
    const contents=sheet&&XLSX.utils.sheet_to_json(sheet,{header:1});
    const roleSession = {...ctx.session,p_wsRoleScreens:{[ctx.ws.id]:{businessOwner:['project.audit'],technicalOwner:['project.audit'],dataOwner:['project.audit']}}};
    const restricted={...ctx,user:A.person('u-aiko'),session:roleSession,regionalAdmin:false};
    return {written:visible[0][3]==='Edit system details'&&visible[0][1]===ctx.user.name&&visible[0][2]==='System settings'&&/^\\d{4}-\\d{2}-\\d{2} /.test(visible[0][0]),
      workbook:download?.name===id+'-audit-logs.xlsx'&&JSON.stringify(contents)===JSON.stringify([['Timestamp (UTC)','Changed by','Screen','Change'],...visible]),
      respectsRole:!A.projectAudit.rows(restricted).some(e=>e.action==='Edit system details')};
  })()`;
  const result = spawnSync(process.execPath, ['dev/smoke.js','--fresh','--port',String(width===1440?14993:14994),'--width',String(width),
    '--wait','650','--eval',expression,...pages],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:8e6});
  assert.equal(result.status,0,result.stdout+result.stderr);
  const records = JSON.parse(result.stdout);
  for (const row of records) {
    assert.deepEqual(row.errors,[]);
    assert.equal(row.overflowX,false);
    assert.equal(row.eval?.evalError,undefined,JSON.stringify(row.eval));
    assert.ok(Object.keys(row.eval).length);
    for (const value of Object.values(row.eval)) assert.equal(value,true,JSON.stringify(row.eval));
  }
});
