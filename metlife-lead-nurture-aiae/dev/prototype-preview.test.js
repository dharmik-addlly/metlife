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
    await waitFor(()=>tab('lead-gen'));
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
        const picker=()=>preview.document.querySelector('[data-action="jp-preview-screen"]');
        const feedbackSurface=()=>new URL(preview.document.querySelector('.jp-prototype-review a').href).searchParams.get('surface');
        async function selectScreen(value){
          const select=await waitFor(picker);
          select.value=value;
          select.dispatchEvent(new preview.Event('change',{bubbles:true}));
          await waitFor(()=>picker()?.value===value&&preview.AIAE.japanPrototype.currentScreen(preview.AIAE.ctx())===value);
        }
        if([...picker().options].find(option=>option.value==='lead-gen')?.textContent!=='Lead Gen form')
          throw Error('The configurable form must be listed in the preview picker');
        let leadGenConfigWorks=false;
        if(leadGen){
          if(picker().value!=='lead-gen')throw Error('The picker must reflect a direct Lead Gen launch');
          const settings=preview.document.querySelector('[data-lead-gen-config]');
          const enquiry=()=>preview.document.querySelector('.jp-lead-gen form[data-kind=capture]');
          const fill=(name,value)=>{
            const input=settings.elements[name];
            input.value=value;
            input.dispatchEvent(new preview.Event('input',{bubbles:true}));
          };
          const toggle=(group,value)=>settings.querySelector('[name="'+group+'"][value="'+value+'"]').click();
          if(settings.querySelector('[name=fields][value=type]')||settings.querySelector('input:checked')||
            ['location','gender','product','needs','dob','ans3','ans4','consultationConsent','consent'].some(name=>enquiry().elements[name])||
            enquiry().elements.type)
            throw Error('Optional fields and choices must be off by default');
          enquiry().elements.name.value='Sample Preview Customer';
          toggle('fields','needs');
          if(!enquiry().elements.needs)throw Error('Reason for enquiry did not appear');
          toggle('fields','needs');
          if(enquiry().elements.needs || enquiry().elements.name.value!=='Sample Preview Customer')
            throw Error('Changing fields should update the form and retain the customer input');
          for(const field of ['location','gender','dob','ans3','ans4','consultationConsent'])toggle('fields',field);
          if(!enquiry().elements.dob||enquiry().elements.dob.type!=='date'||enquiry().elements.dob.labels[0].textContent.trim()!=='DOB')
            throw Error('DOB should be a date field with the new label');
          toggle('location','Osaka');
          toggle('gender','Woman');
          if([...enquiry().elements.location.options].filter(option=>option.value).map(option=>option.value).join(',')!=='Osaka'||
            [...enquiry().elements.gender.options].filter(option=>option.value).map(option=>option.value).join(',')!=='Woman')
            throw Error('Customer dropdowns must contain only the selected options');
          fill('source','Campaign');
          fill('bannerCode','BN-0412');
          const form=enquiry();
          if(form.elements.type||!form.elements.email.required||form.elements.dob.disabled||
            !form.elements.ans3||!form.elements.ans4||
            form.elements.source.type!=='hidden'||form.elements.bannerCode.type!=='hidden'||form.elements.referral)
            throw Error('Configured fields and integration settings should render without enquiry type');
          form.elements.email.value='customer-preview@example.test';
          form.elements.phone.value='090-0000-0420';
          form.elements.location.value='Osaka';
          form.elements.gender.value='Woman';
          form.elements.dob.value='1992-12-22';
          form.elements.consultationConsent.checked=true;
          form.requestSubmit();
          await waitFor(()=>preview.document.querySelector('#main-title')?.textContent==='Enquiry submitted');
          const app=preview.AIAE;
          await app.japanStorage.flush();
          await app.japanStorage.load();
          const saved=app.japanStorage.restored?.leads.find(lead=>lead.name==='Sample Preview Customer');
          leadGenConfigWorks=saved?.source==='Campaign'&&saved?.bannerCode==='BN-0412'&&saved?.location==='Osaka'&&saved?.gender==='Woman'&&saved?.birthDate==='1992-12-22'&&saved?.survey.age>0;
          preview.document.querySelector('.jp-lead-gen main a.jp-btn').click();
          await waitFor(enquiry);
          if(enquiry().elements.type||enquiry().elements.bannerCode.value!=='BN-0412'||!enquiry().elements.dob)
            throw Error('The configuration should be reused for a new enquiry');
          const minimal=enquiry();
          minimal.elements.name.value='Minimal Preview Customer';
          minimal.elements.email.value='minimal-preview@example.test';
          minimal.elements.phone.value='090-0000-0421';
          minimal.requestSubmit();
          await waitFor(()=>preview.document.querySelector('#main-title')?.textContent==='Enquiry submitted');
          const currentApp=preview.AIAE;
          const noDob=currentApp.japanPrototype.state(currentApp.ctx()).leads.find(lead=>lead.name==='Minimal Preview Customer');
          await currentApp.japanStorage.flush();
          if(!noDob||noDob.survey.age!==null||noDob.scenario!==null)throw Error('A quote must submit without inferring an age or age-based journey');
          preview.document.querySelector('.jp-lead-gen main a.jp-btn').click();
          await waitFor(enquiry);
          await selectScreen('login');
          if(!preview.document.querySelector('.jp-auth')||feedbackSurface()!=='admin')
            throw Error('The Lead Gen launch must be able to switch to Admin Portal screens and feedback');
          await selectScreen('lead-gen');
          if(!enquiry()||!preview.document.querySelector('[data-lead-gen-config]')||feedbackSurface()!=='lead-gen')
            throw Error('Returning to Lead Gen must restore the form, configuration and feedback link');
        }
        let screenPickerWorks=false;
        if(admin){
          let saves=0;
          const originalSave=preview.AIAE.japanStorage.save;
          preview.AIAE.japanStorage.save=()=>{saves++;};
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
          await selectScreen('lead-gen');
          const form=preview.document.querySelector('.jp-lead-gen form[data-kind=capture]');
          if(!form||form.elements.bannerCode.value!=='BN-0412'||!preview.document.querySelector('[data-lead-gen-config]')||feedbackSurface()!=='lead-gen')
            throw Error('The Admin Portal picker must open the same configured form with Lead Gen feedback');
          await selectScreen('capture');
          if(!preview.document.querySelector('.jp-content fieldset[disabled]')||feedbackSurface()!=='admin'||saves)
            throw Error('Switching back must restore the unsigned Admin Portal screen');
          preview.AIAE.japanStorage.save=originalSave;
          await selectScreen('login');
          const login=preview.document.querySelector('.jp-auth form');
          login.elements.password.value='Demo123!';
          login.requestSubmit();
          await waitFor(()=>preview.document.querySelector('.jp-avatar'));
          await selectScreen('lead-gen');
          await selectScreen('leads');
          screenPickerWorks=picker().value==='leads'&&preview.AIAE.japanPrototype.state(preview.AIAE.ctx()).signedIn;
        }
        preview.document.querySelector('.jp-prototype-review a').click();
        const item=await waitFor(()=>preview.document.querySelector('#s-ask .s-ask__document strong'));
        surfaces.push({leadGen,admin,project:preview.AIAE.ctx().sys.id,tab:preview.document.querySelector('#s-viewtabs [aria-selected=true]').textContent.trim(),
          item:item.textContent,requestMode:preview.AIAE.shell.isRequestChanges(),screenPickerWorks,leadGenConfigWorks});
      } finally {frame.remove();}
    }
    return {tabs,defaultLeadGen,surfaces};
  })()`;
  const run=spawnSync(process.execPath,['dev/smoke.js','--port','14846','--fresh','--wait','800','--eval',expression,
    'interactive-prototype.html?sys=in-lead-nurturing&view=prototype&at=prototype.approved&preview=1&freeze=1&coach=0'],
    {cwd:path.resolve(__dirname,'..'),encoding:'utf8',timeout:65000});
  assert.equal(run.status,0,run.error?.message+' '+run.stdout+run.stderr);
  const feedback={project:'in-lead-nurturing',item:'Interactive preview',requestMode:true};
  assert.deepEqual(JSON.parse(run.stdout)[0].eval,{tabs:['Lead Gen form','Admin Portal'],defaultLeadGen:true,surfaces:[
    {...feedback,tab:'Lead Gen form',leadGen:true,admin:false,screenPickerWorks:false,leadGenConfigWorks:true},
    {...feedback,tab:'Admin Portal',leadGen:false,admin:true,screenPickerWorks:true,leadGenConfigWorks:false}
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
