const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function smoke(expression, pages, port, extra = []) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', String(port), '--wait', '700', ...extra,
    '--eval', expression, ...pages
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout);
}

test('the projects dashboard restores the sidebar and distinguishes regional and market admins', () => {
  const expression = `(async () => {
    const A=AIAE, state=A.store.get();
    function addPending(id,gate,reviewer) {
      const sys=state.systems[id]||A.model.build(A.registry.systemSeeds[id],'setup.created',{seed:true});
      state.systems[id]=sys;
      sys.gates[gate].status='awaiting';
      sys.gates[gate].requestedAt=Date.now()-86400000;
      sys.stageApprovers={...sys.stageApprovers,[A.GATES[gate].stage]:reviewer};
    }
    addPending('jp-newsletter','preview','u-aiko');
    addPending('in-lead-nurturing','context','p-admin');
    const read=()=>({
      heading:document.querySelector('h1').textContent,
      scope:A.ctx().marketScope.id,
      sidebar:document.querySelector('.s-shell').dataset.sb,
      selector:document.querySelector('.s-system-context__name').textContent,
      marketSwitcher:!!document.querySelector('[data-action="shell-market-menu"]'),
      marketLocked:!!document.querySelector('.s-ws--locked'),
      summary:[...document.querySelectorAll('.p-systems-kpis .c-kpi__label')].map(el=>el.textContent),
      nav:[...document.querySelectorAll('.s-sidebar .s-nav__label')].map(el=>el.textContent),
      projectBadges:[...document.querySelectorAll('.p-systems-card__link .s-project-market')].map(el=>el.textContent),
    });
    A.rerender();
    const local=read();
    state.session.userId='p-admin';
    A.rerender();
    const regional=read();
    document.querySelector('.s-system-context').click();
    const menuBadges=[...document.querySelectorAll('.s-system-option .s-project-market')].map(el=>el.textContent);
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
    document.querySelector('[data-action="shell-market-menu"]').click();
    const markets=[...document.querySelectorAll('[role="menuitem"][href*="systems.html"]')].map(a=>new URL(a.href).searchParams.get('ws'));
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
    document.querySelector('[data-action="shell-new-project-market"]').click();
    const projectMarkets=[...document.querySelectorAll('[role="menuitem"][href*="new-system.html"]')].map(a=>new URL(a.href).searchParams.get('ws'));
    return {local,regional,menuBadges,projectMarkets,markets};
  })()`;
  const [report] = smoke(expression, ['systems.html?u=1&coach=0'],9441,['--fresh']);
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.evalError,undefined);
  const {local,regional,menuBadges,projectMarkets,markets}=report.eval;
  for(const page of [local,regional]){
    assert.equal(page.heading,'Your projects');
    assert.equal(page.selector,'All projects');
    assert.equal(page.sidebar,'full');
    assert.deepEqual(page.summary,['In progress','With outcome data','Waiting for you','Advisor handoffs']);
    assert.deepEqual(page.nav,['Projects','Approvals','Workspace settings']);
  }
  assert.equal(local.scope,'ws-jp-digital-sales');
  assert.equal(local.marketSwitcher,false);
  assert.equal(local.marketLocked,true);
  assert.deepEqual(local.projectBadges,[]);
  assert.equal(regional.scope,'all');
  assert.equal(regional.marketSwitcher,true);
  assert.equal(regional.marketLocked,false);
  assert.ok(regional.projectBadges.includes('IN')&&regional.projectBadges.includes('JP'));
  assert.ok(menuBadges.includes('IN')&&menuBadges.includes('JP'));
  assert.deepEqual(markets.sort(),['BD','KR','all','ws-in-digital-marketing','ws-jp-digital-sales']);
  assert.deepEqual(projectMarkets.sort(),['ws-in-digital-marketing','ws-jp-digital-sales']);
});

test('regional market selection persists and a Japan market admin cannot select India', () => {
  const expression=`(() => {
    const A=AIAE,c=A.ctx();
    if(c.params.account==='regional'||c.params.account==='market') {
      A.store.commit('Set demo test account',state=>{state.session.userId=c.params.account==='regional'?'p-admin':'p-jp-admin';});
      return {seeded:true};
    }
    const market=document.querySelector('.s-ws');
    return {scope:c.marketScope.id,ws:c.ws.id,selector:!!market?.matches('button'),locked:!!market?.matches('.s-ws--locked'),
      createUser:!!document.querySelector('[data-action="p-workspace-create-user"]'),
      title:document.querySelector('h1')?.textContent,
      markets:[...document.querySelectorAll('.p-systems-card .s-project-market')].map(badge=>badge.textContent)};
  })()`;
  const rows=smoke(expression,[
    'systems.html?u=1&coach=0&account=regional',
    'systems.html?ws=ws-in-digital-marketing&coach=0',
    'systems.html?coach=0',
    'systems.html?coach=0&account=market',
    'workspace.html?ws=ws-in-digital-marketing&coach=0'
  ],9444,['--fresh']);
  for(const row of rows)assert.deepEqual(row.errors,[]);
  for(const row of rows.slice(1,3)){
    assert.equal(row.eval.scope,'ws-in-digital-marketing');
    assert.equal(row.eval.selector,true);
    assert.ok(row.eval.markets.every(market=>market==='IN'));
  }
  const market=rows.at(-1).eval;
  assert.equal(market.scope,'ws-jp-digital-sales');
  assert.equal(market.ws,'ws-jp-digital-sales');
  assert.equal(market.selector,false);
  assert.equal(market.locked,true);
  assert.equal(market.createUser,true);
  assert.match(market.title,/Workspace settings/);
});

test('switching projects opens the project overview from lifecycle pages', () => {
  const expression = `(async () => {
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    const seed = AIAE.registry.systemSeeds['jp-seminar'];
    AIAE.store.get().systems['jp-seminar'] = AIAE.model.build(seed, 'setup.created', { seed: true });
    AIAE.rerender();
    let link;
    for(let i=0;i<10&&!link;i++) {
      const button=document.querySelector('[data-action="shell-system-menu"]');
      if(button?.getAttribute('aria-expanded')!=='true')button?.click();
      await wait(60);
      link=document.querySelector('[data-system-option="jp-seminar"]');
    }
    return {
      label: link?.textContent.replace(/\\s+/g, ' ').trim(),
      href: link?.getAttribute('href') || ''
    };
  })()`;
  const report = smoke(expression, [
    'context.html?sys=jp-newsletter&view=conversation&at=context.questions&u=1'
  ], 18032)[0];
  assert.deepEqual(report.errors, []);
  assert.match(report.eval.label, /Brochure.*Seminar/);
  assert.match(report.eval.label, /Context/);
  assert.match(report.eval.href, /system\.html/);
  assert.match(report.eval.href, /sys=jp-seminar/);
  assert.match(report.eval.href, /view=overview/);
});

test('the My projects menu stays compact on mobile', () => {
  const expression = `(() => ({
    selector: !!document.querySelector('.s-system-context'),
    collapseControls: document.querySelectorAll('[data-action="shell-toggle-sidebar-collapse"]').length,
    overflow: document.documentElement.scrollWidth > innerWidth,
    width: document.querySelector('.s-system-context')?.getBoundingClientRect().width || 0
  }))()`;
  const report = smoke(expression, [
    'systems.html?u=1&coach=0'
  ], 9443, ['--width', '390', '--height', '844'])[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.selector, true);
  assert.equal(report.eval.collapseControls, 0);
  assert.equal(report.eval.overflow, false);
  assert.ok(report.eval.width > 0 && report.eval.width <= 180);
});

test('project selection opens overview while explicit Settings and More preserve project tools',()=>{
 const expression=`(async()=>{
   for(let i=0;i<120&&!document.querySelector('.s-system-context');i++)await new Promise(r=>setTimeout(r,40));
   const ctx=AIAE.ctx();
   document.querySelector('.s-system-context').click();
   const links=[...document.querySelectorAll('.s-system-option[data-system-option]:not([data-system-option=all])')].map(el=>({page:new URL(el.href).pathname.split('/').pop(),view:new URL(el.href).searchParams.get('view')}));
   document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
   if(!ctx.sys)return {links};
   const foot=document.querySelector('.s-sidebar__foot a');
   const settings=foot&&{page:new URL(foot.href).pathname.split('/').pop(),view:new URL(foot.href).searchParams.get('view'),section:new URL(foot.href).searchParams.get('section')};
   document.querySelector('[data-action=shell-project-more]').click();
   const menu=[...document.querySelectorAll('[role=menuitem]')].map(el=>el.textContent.trim());
   const repo=[...document.querySelectorAll('[role=menuitem][href]')].find(el=>el.textContent.includes('Code repository'));
   const repository=repo&&new URL(repo.href).searchParams.get('section');
   document.querySelector('[role=menuitem][data-action=shell-toggle-explorer]').click();
   const files=AIAE.shell.state().explorer;AIAE.shell.openExplorer(false);
   return {links,settings,menu,repository,files};
 })()`;
 const rows=smoke(expression,[
 'context.html?sys=jp-newsletter&view=conversation&at=context.questions&u=1&coach=0',
 'system.html?sys=jp-newsletter&view=settings&at=context.ready&u=1&coach=0',
 'workspace.html?u=1&coach=0'
 ],18031,['--fresh']);
 for(const row of rows){
  assert.deepEqual(row.errors,[]);const r=row.eval;assert.equal(r.evalError,undefined,JSON.stringify(r));
  assert.ok(r.links.length>0);assert.ok(r.links.every(link=>link.page==='system.html'&&link.view==='overview'));
  if(r.settings){assert.deepEqual(r.settings,{page:'system.html',view:'settings',section:'general'});
   assert.deepEqual(r.menu,['Progress so far','Project settings','Code repository','Show files','Conversation history','Audit logs','AI recommendations']);assert.equal(r.repository,'repository');assert.equal(r.files,true);}
 }
});
