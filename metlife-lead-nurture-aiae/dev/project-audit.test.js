const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

for (const width of [1440,390]) test(`project audit logs and Excel export (${width}px)`, () => {
  const id = 'audit-test-project';
  const pages = ['systems.html?u=1&coach=0&create=1', ...['audit','settings','audit'].map((view,i) =>
    'system.html?sys='+id+'&view='+view+'&coach=0'+(i===0?'&initial=1':''))];
  const expression = `(async () => {
    for(let i=0;i<120&&!window.AIAE?.booted;i++)await new Promise(resolve=>setTimeout(resolve,40));
    const A = AIAE, ctx = A.ctx(), id = '${id}';
    const wait = () => new Promise(resolve => setTimeout(resolve,140));
    if (ctx.pageKey === 'systems') {
      A.model.createSystem({id,templateId:'jp-newsletter',overrides:{name:'Audit test project'}});
      A.model.createSystem({id:'another-audit-test-project',templateId:'jp-newsletter',overrides:{name:'Other project'}});
      return {created:!!A.store.sys(id)};
    }
    if (ctx.view === 'settings') {
      const sys = ctx.sys, auditCount = sys.audit.length;
      const tabs=[...document.querySelectorAll('#s-viewtabs [role=tab]')];
      const auditTab=tabs.find(tab=>tab.textContent.trim()==='Audit logs');
      const auditTarget=new URL(auditTab.href).searchParams;
      const tabOpensAudit=tabs.map(tab=>tab.textContent.trim()).join(',')==='Overview,Settings,AI recommendations,Audit logs'&&auditTarget.get('view')==='audit'&&auditTarget.get('sys')===id;
      const form = () => document.querySelector('[data-form=p-system-general]');
      form().querySelector('[name=name]').value='Audit test project updated';
      form().requestSubmit(); await wait();
      form().requestSubmit(); await wait();
      const changes = sys.audit.filter(entry=>entry.action==='Edit system details');
      const previewCount = sys.audit.length;
      A.preview = true;
      A.store.commit('Sample edit',state=>{state.systems[id].name='Sample only';});
      A.preview = false;
      return {tabOpensAudit,recorded:changes.length===1&&sys.audit.length===auditCount+1,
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


test('My Projects shows scoped AI recommendations below the project cards', () => {
  const id = 'owned-log-project';
  const pages = [
    'systems.html?ws=ws-jp-digital-sales&u=1&coach=0&create=1',
    'system.html?sys='+id+'&view=logs&coach=0',
    'systems.html?ws=ws-jp-digital-sales&coach=0'
  ];
  const expression = `(async () => {
    for(let i=0;i<120&&!window.AIAE?.booted;i++)await new Promise(resolve=>setTimeout(resolve,40));
    const A=AIAE, ctx=A.ctx(), id='owned-log-project';
    if (ctx.params.create) {
      A.model.createSystem({id,templateId:'jp-newsletter',overrides:{name:'My Japan project'}});
      A.model.createSystem({id:'other-creator-logs',templateId:'jp-newsletter',overrides:{name:'Another creator'}});
      A.model.createSystem({id:'other-market-logs',templateId:'jp-newsletter',overrides:{name:'My India project'}});
      A.store.commit('Seed test logs',state=>{
        const other=state.systems['other-creator-logs'], india=state.systems['other-market-logs'];
        other.createdBy='p-priya';
        india.workspaceId='ws-in-digital-marketing';
        for (const project of [other,india]) project.improvements={
          logs:[],reports:[{id:'hidden-report',category:'technical',at:Date.now(),suggestions:[{title:'Hidden recommendation',proposal:'Hidden evidence'}]}]
        };
      });
      return {created:A.store.sys(id).createdBy===ctx.user.id};
    }
    if (ctx.pageKey==='system') {
      const form=document.querySelector('[data-form=imp-import]');
      const tab=document.querySelector('#s-viewtabs-logs');
      const file=new DataTransfer();
      file.items.add(new File(['ERROR request timeout'],'my-japan.log'));
      form.elements.file.files=file.files;
      form.requestSubmit();
      for(let i=0;i<80&&!document.querySelector('[data-tour=improvement-artifact]');i++)await new Promise(resolve=>setTimeout(resolve,40));
      return {tab:tab?.getAttribute('aria-selected')==='true'&&tab.textContent.trim()==='AI recommendations',
        heading:document.querySelector('#s-page-title')?.textContent.trim()==='AI recommendations',
        description:document.querySelector('.wf-heading p')?.textContent.trim()==='Upload logs from this project to get recommendations from AIAE.',
        noSidebar:!document.querySelector('nav[aria-label=Improvements]'),
        uploaded:A.ctx().sys.improvements?.logs[0]?.title==='my-japan.log',
        recommendation:!!document.querySelector('[data-tour=improvement-artifact]')};
    }
    const section=document.querySelector('[aria-labelledby=portfolio-recommendations]');
    const cards=document.querySelector('.p-project-list');
    const links=[...section.querySelectorAll('a')].map(link=>new URL(link.href).searchParams);
    return {
      market:ctx.marketScope.id==='ws-jp-digital-sales',
      belowProjects:cards.nextElementSibling===section,
      recommendationsOnly:section.textContent.includes('Improve recovery from service failures')&&
        !/Hidden recommendation|Audit logs|my-japan\.log/.test(section.textContent),
      scopedLinks:links.length===1&&links[0].get('sys')===id&&links[0].get('view')==='logs'&&
        links[0].get('report')===A.store.sys(id).improvements.reports[0].id,
      noTabs:!document.querySelector('#s-viewtabs [role=tab]')
    };
  })()`;
  const result=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','14995','--width','390','--wait','800','--eval',expression,...pages],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:8e6});
  assert.equal(result.status,0,result.stdout+result.stderr);
  for (const row of JSON.parse(result.stdout)) {
    assert.deepEqual(row.errors,[]);
    assert.equal(row.overflowX,false);
    assert.ok(Object.keys(row.eval).length);
    for (const value of Object.values(row.eval)) assert.equal(value,true,JSON.stringify(row.eval));
  }
});
