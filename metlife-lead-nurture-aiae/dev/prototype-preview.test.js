const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('handover previews stay independent of the workspace tour', () => {
  const expression = `(async () => {
    const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
    if (AIAE.ctx().pageKey === 'systems') {
      Object.assign(AIAE.ctx().session.tour, {active:true, open:true, track:'full', stepId:'T07I'});
      AIAE.store.persist();
      return {seeded:true};
    }
    const application = '[data-tour="prototype-app"], .jp-product';
    function inspect(win) {
      return {page:win.AIAE.ctx().pageKey, app:!!win.document.querySelector(application),
        tour:!!win.document.querySelector('.s-tour__panel')?.checkVisibility(), version:win.AIAE.ctx().params.v};
    }
    if (AIAE.ctx().pageKey === 'prototype') return inspect(window);
    const before = JSON.stringify(AIAE.ctx().session.tour);
    document.querySelector('[data-action="delivery-artifact-preview"][data-kind="prototype"]').click();
    let expanded;
    for (let i=0;i<50;i++) {
      expanded = document.querySelector('dialog iframe');
      if (expanded?.contentWindow?.AIAE?.ctx().sys && expanded.contentDocument.querySelector(application)) break;
      await delay(100);
    }
    const popup = inspect(expanded.contentWindow);
    const w = expanded.contentWindow;
    const picker = w.document.querySelector('[data-action="jp-pick"], #p-proto-screen-sel');
    const screen = picker.id === 'p-proto-screen-sel' ? 'campaign-dashboard' : 'campaigns';
    const hasScreen = Array.from(picker.options).some(option => option.value === screen);
    picker.value = screen;
    picker.dispatchEvent(new w.Event('change',{bubbles:true}));
    await delay(150);
    const link = expanded.closest('dialog').querySelector('a[target="_blank"]');
    return {popup,reviewVersion:popup.version,sameLink:link.href===expanded.src,changedScreen:hasScreen && (w.AIAE.ctx().params.jpScreen || w.AIAE.ctx().params.screen) === screen,
      stillApplication:inspect(w).page === 'prototype', parentUnchanged:before===JSON.stringify(AIAE.ctx().session.tour)};
  })()`;
  const pages = ['systems.html?u=1'];
  for (const sys of ['jp-newsletter','in-lead-nurturing']) {
    pages.push('test.html?sys='+sys+'&view=handover&at=test.evidence&delivery=handover&track=technical&tourId=T56H&demo=1&preview=1&freeze=1');
    pages.push('prototype.html?sys='+sys+'&v=2&embed=1&at=design.done&track=qa&preview=1&freeze=1');
  }
  const run = spawnSync(process.execPath, ['dev/smoke.js','--fresh','--port','14845','--wait','1000','--eval',expression,...pages],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:12*1024*1024,timeout:120000});
  assert.equal(run.status,0,run.error?.message+'\n'+run.stdout+run.stderr);
  for (const report of JSON.parse(run.stdout).slice(1)) {
    const r=report.eval;
    assert.ok(r,JSON.stringify(report));
    const version = r.reviewVersion || '2';
    assert.match(version,/^\d+$/);
    for (const app of [r.popup || r]) {
      assert.deepEqual(app,{page:'prototype',app:true,tour:false,version},report.page);
    }
    if (r.popup) for (const key of ['sameLink','changedScreen','stillApplication','parentUnchanged']) assert.equal(r[key],true,key+': '+JSON.stringify(report));
  }
});

test('both preview tabs launch their own surface and return feedback to the selected tab', () => {
  const expression = `(async () => {
    const waitFor = async check => {
      for (let i=0;i<120;i++) {
        const value=check();
        if(value) return value;
        await new Promise(resolve=>setTimeout(resolve,50));
      }
      throw Error('Timed out waiting for '+check);
    };
    const tab = key => document.querySelector('#s-viewtabs-'+key);
    const tabs=[...document.querySelectorAll('#s-viewtabs [role=tab]')].map(el=>el.textContent.trim());
    const defaultLeadGen=tab('lead-gen').getAttribute('aria-selected')==='true';
    const surfaces=[];
    for(const surface of ['lead-gen','admin']){
      tab(surface).click();
      await waitFor(()=>tab(surface).getAttribute('aria-selected')==='true');
      const link = document.querySelector('a.prototype-launch[target="_blank"]');
      await waitFor(()=>link.querySelector('img')?.naturalWidth>0);
      const frame=document.createElement('iframe');
      frame.src=link.href;
      document.body.append(frame);
      const preview=frame.contentWindow;
      try {
        await waitFor(()=>preview.document.querySelector('.jp-prototype-review a'));
        const controls=preview.document.querySelector('.jp-prototype-review');
        const content=preview.document.querySelector('.jp-product');
        if(controls.getBoundingClientRect().bottom>content.getBoundingClientRect().top+1)throw Error('Preview controls must appear above the content');
        const leadGen=!!preview.document.querySelector('.jp-lead-gen form');
        const admin=!!preview.document.querySelector('.jp-auth');
        let screenPickerWorks=false;
        if(admin){
          let saves=0;
          const originalSave=preview.AIAE.japanStorage.save;
          preview.AIAE.japanStorage.save=()=>{saves++;};
          async function selectScreen(value){
            const picker=await waitFor(()=>preview.document.querySelector('[data-action="jp-preview-screen"]'));
            picker.value=value;
            picker.dispatchEvent(new preview.Event('change',{bubbles:true}));
            await waitFor(()=>preview.AIAE.japanPrototype.currentScreen(preview.AIAE.ctx())===value);
          }
          await selectScreen('leads');
          const ctx=preview.AIAE.ctx(),sampleState=preview.AIAE.japanPrototype.state(ctx);
          if(!sampleState.screenPreview||sampleState.signedIn||preview.AIAE.tour.isGuidedStep(ctx))throw Error('Picker did not open an unsigned, unguided sample preview');
          preview.scrollTo({top:450,behavior:'instant'});
          await waitFor(()=>preview.scrollY>0);
          const sticky=preview.document.querySelector('.jp-prototype-review').getBoundingClientRect();
          const topbar=preview.document.querySelector('.jp-topbar').getBoundingClientRect();
          if(Math.abs(sticky.top)>1||Math.abs(topbar.top-sticky.bottom)>1)throw Error('Preview controls and portal header must stay visible without overlap');
          await selectScreen('capture');
          if(preview.document.querySelector('.jp-content form[data-kind="capture"]')||!preview.document.querySelector('.jp-content fieldset[disabled]')||saves)throw Error('Unsigned preview can change saved sample records');
          preview.AIAE.japanStorage.save=originalSave;
          await selectScreen('login');
          const login=preview.document.querySelector('.jp-auth form');
          login.elements.password.value='Demo123!';
          login.requestSubmit();
          await waitFor(()=>preview.document.querySelector('.jp-avatar'));
          await selectScreen('leads');
          screenPickerWorks=preview.document.querySelector('[data-action="jp-preview-screen"]').value==='leads';
        }
        preview.document.querySelector('.jp-prototype-review a').click();
        const item=await waitFor(()=>preview.document.querySelector('#s-ask .s-ask__document strong'));
        surfaces.push({leadGen,admin,project:preview.AIAE.ctx().sys.id,tab:preview.document.querySelector('#s-viewtabs [aria-selected=true]').textContent.trim(),
          item:item.textContent,requestMode:preview.AIAE.shell.isRequestChanges(),screenPickerWorks});
      } finally {frame.remove();}
    }
    return {tabs,defaultLeadGen,surfaces};
  })()`;
  const run=spawnSync(process.execPath,['dev/smoke.js','--port','14846','--fresh','--wait','800','--eval',expression,
    'interactive-prototype.html?sys=in-lead-nurturing&view=prototype&at=design.done&preview=1&freeze=1&coach=0'],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:45000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const feedback={project:'in-lead-nurturing',item:'Interactive preview',requestMode:true};
  assert.deepEqual(JSON.parse(run.stdout)[0].eval,{tabs:['Lead Gen form','Admin Portal'],defaultLeadGen:true,surfaces:[
    {...feedback,tab:'Lead Gen form',leadGen:true,admin:false,screenPickerWorks:false},
    {...feedback,tab:'Admin Portal',leadGen:false,admin:true,screenPickerWorks:true}
  ]});
});

test('a completed prototype opens every screen for a newly created system', () => {
  const expression = `(() => {
    if (AIAE.ctx().pageKey === 'systems') {
      const id = 'lead-nurturing-system-2';
      const created = AIAE.model.createSystem({
        id,
        templateId: 'in-lead-nurturing',
        overrides: { name: 'India Lead Management System 2' }
      });
      return { created: created.id };
    }
    return {
      screen: AIAE.ctx().params.screen,
      title: document.querySelector('h1')?.textContent.trim(),
      changeAction: document.querySelectorAll('a[href*="requestChanges=1"]').length,
      error: /This view didn't load/.test(document.body.textContent)
    };
  })()`;
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', '9490', '--fresh', '--wait', '700', '--eval', expression,
    'systems.html?u=1',
    'prototype.html?sys=lead-nurturing-system-2&v=1&screen=thanks&at=design.done'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 12 * 1024 * 1024 });

  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[1].eval;
  assert.equal(result.screen, 'thanks');
  assert.match(result.title, /Thank you/i);
  assert.equal(result.changeAction, 1);
  assert.equal(result.error, false);
});

// Verify rendered content as well as the tour target: an empty container can still be highlighted.
test('market-specific prototype links render populated content and a matching picker', () => {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', '9491', '--fresh', '--wait', '700', '--eval',
    `({market:AIAE.ctx().sys.market,picker:document.querySelector('#p-proto-screen-sel')?.value,fields:document.querySelectorAll('.pp-input').length,cards:document.querySelectorAll('.pp-tpl').length,approval:!!document.querySelector('[data-action="proto-approve-btn"]'),changeLink:!!document.querySelector('a[href*="requestChanges=1"]')})`,
    ...['jp-consult', 'in-lead-nurturing'].map(sys => 'prototype.html?sys=' + sys + '&v=3&screen=message-templates&at=design.done&preview=1&freeze=1')
  ], { cwd:path.resolve(__dirname, '..'), encoding:'utf8', maxBuffer:12 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const [jp, india] = JSON.parse(run.stdout).map(r => r.eval);
  assert.equal(jp.picker, 'signup');
  assert.ok(jp.fields >= 2);
  assert.equal(jp.cards, 0);
  assert.equal(india.picker, 'message-templates');
  assert.ok(india.cards > 0);
  for (const result of [jp, india]) {
    assert.equal(result.approval, false);
    assert.equal(result.changeLink, true);
  }
});
