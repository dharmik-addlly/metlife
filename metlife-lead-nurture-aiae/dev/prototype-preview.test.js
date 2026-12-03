const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('prototype review embeds the application without resuming a saved workspace tour', () => {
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
    const handover = AIAE.ctx().pageKey === 'test';
    const frame = document.querySelector('.wf-prototype-frame');
    const before = JSON.stringify(AIAE.ctx().session.tour);
    if (frame) for (let i=0;i<50&&!frame.contentDocument?.querySelector(application);i++) await delay(100);
    const inline = frame && inspect(frame.contentWindow);
    const control = handover ? '[data-action="delivery-artifact-preview"][data-kind="prototype"]' : '[data-action="wf-prototype-expand"]';
    document.querySelector(control).click();
    let expanded;
    for (let i=0;i<50;i++) {
      expanded = document.querySelector('dialog iframe');
      if (expanded?.contentWindow?.AIAE?.ctx().sys && expanded.contentDocument.querySelector(application)) break;
      await delay(100);
    }
    const popup = inspect(expanded.contentWindow);
    const w = expanded.contentWindow;
    const standalone = !handover && new URL(w.location.href).pathname.endsWith('/metlife-lead-management-prototype/index.html');
    let hasScreen = false;
    let screen;
    if (standalone) {
      const signUp = w.document.querySelector('[data-screen="signup"]');
      screen = 'signup';
      hasScreen = !!signUp;
      if (signUp) signUp.click();
    } else {
      const picker = w.document.querySelector('[data-action="jp-pick"], #p-proto-screen-sel');
      screen = picker.id === 'p-proto-screen-sel' ? 'campaign-dashboard' : 'campaigns';
      hasScreen = Array.from(picker.options).some(option => option.value === screen);
      picker.value = screen;
      picker.dispatchEvent(new w.Event('change',{bubbles:true}));
    }
    await delay(150);
    const link = handover ? expanded.closest('dialog').querySelector('a[target="_blank"]') : frame.closest('section').querySelector('a[target="_blank"]');
    const sameLink = link.href === expanded.src && (!frame || frame.src === expanded.src);
    const reviewVersion = frame ? frame.closest('section').querySelector('h2').textContent.match(/v([0-9]+)/)[1] : popup.version;
    return {inline,popup,reviewVersion,sameLink,standalonePreview:!frame||standalone&&!!frame.contentDocument.querySelector('.jp-auth'),changedScreen:hasScreen && (w.AIAE.ctx().params.jpScreen || w.AIAE.ctx().params.screen) === screen,
      stillApplication:inspect(w).page === 'prototype', parentUnchanged:before===JSON.stringify(AIAE.ctx().session.tour)};
  })()`;
  const pages = ['systems.html?u=1'];
  for (const sys of ['jp-newsletter','in-lead-nurturing']) {
    for (const track of ['full','business','qa']) {
      pages.push('interactive-prototype.html?sys='+sys+'&view=prototype&at=design.done&tourId=T40I&track='+track+'&demo=1&preview=1&freeze=1');
    }
  }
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
    for (const app of [r.inline,r.popup].filter(Boolean).concat(r.popup ? [] : [r])) {
      assert.deepEqual(app,{page:'prototype',app:true,tour:false,version},report.page);
    }
    if (r.popup) for (const key of ['sameLink','standalonePreview','changedScreen','stillApplication','parentUnchanged']) assert.equal(r[key],true,key+': '+JSON.stringify(report));
  }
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
      changeAction: document.querySelectorAll('[data-action="proto-open-change"]').length,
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
    `({market:AIAE.ctx().sys.market,picker:document.querySelector('#p-proto-screen-sel')?.value,fields:document.querySelectorAll('.pp-input').length,cards:document.querySelectorAll('.pp-tpl').length,approval:!!document.querySelector('[data-action="proto-approve-btn"]'),changeDisabled:document.querySelector('[data-action="proto-open-change"]')?.disabled})`,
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
    assert.equal(result.changeDisabled, true);
  }
});
