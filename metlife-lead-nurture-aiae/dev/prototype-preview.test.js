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

test('admin dashboard image opens the prototype and feedback returns to the originating project', () => {
  const expression = `(async () => {
    const waitFor = async check => {
      for (let i=0;i<120;i++) {
        const value=check();
        if(value) return value;
        await new Promise(resolve=>setTimeout(resolve,50));
      }
      throw Error('Timed out waiting for '+check);
    };
    const links=document.querySelectorAll('a.prototype-launch[target="_blank"]');
    if (links.length!==1) throw Error('Expected one launch image');
    const link=links[0];
    await waitFor(()=>link.querySelector('img')?.naturalWidth>0);
    const frame=document.createElement('iframe');
    frame.src=link.href;
    document.body.append(frame);
    const preview=frame.contentWindow;
    try {
      await waitFor(()=>preview.document.querySelector('.jp-prototype-review a'));
      preview.document.querySelector('[data-screen="signup"]').click();
      await waitFor(()=>preview.document.querySelector('form[data-kind="signup"]'));
      preview.document.querySelector('.jp-prototype-review a').click();
      const item=await waitFor(()=>preview.document.querySelector('#s-ask .s-ask__document strong'));
      return {label:link.textContent.trim(),project:preview.AIAE.ctx().sys.id,item:item.textContent,requestMode:preview.AIAE.shell.isRequestChanges()};
    } finally {frame.remove();}
  })()`;
  const run=spawnSync(process.execPath,['dev/smoke.js','--port','14846','--fresh','--wait','800','--eval',expression,
    'interactive-prototype.html?sys=in-lead-nurturing&view=prototype&at=design.done&preview=1&freeze=1&coach=0'],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:45000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  assert.deepEqual(JSON.parse(run.stdout)[0].eval,{label:'Launch Admin Lead Management Prototype',project:'in-lead-nurturing',item:'Interactive Prototype',requestMode:true});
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
