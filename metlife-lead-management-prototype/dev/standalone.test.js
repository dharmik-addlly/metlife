const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function run(args) {
  const result = spawnSync(process.execPath, ['dev/smoke.js', ...args], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', timeout: 120000, maxBuffer: 16e6
  });
  assert.equal(result.status, 0, result.stdout + result.stderr);
  return JSON.parse(result.stdout);
}

test('Generate batches of one to ten leads from New enquiry', () => {
  const expression = `(async () => {
    const A=AIAE, J=A.japanPrototype;
    const login=document.querySelector('form[data-kind=login]');
    login.elements.email.value='advisor@example.test';
    login.elements.password.value='Demo123!';
    login.requestSubmit();await A.productLoading.idle();
    document.querySelector('.jp-sidebar [data-screen=leads]').click();await A.productLoading.idle();
    const state=J.state(A.ctx()), initial=state.leads.length, original=JSON.stringify(state.leads);
    const header=document.querySelector('.jp-page-head');
    if(header.querySelector('select')||header.innerText.includes('Create & simulate'))throw Error('Obsolete register controls');
    const form=()=>document.querySelector('form[data-kind=scenario-demo]');
    const openGenerator=async()=>{
      document.querySelector('main [data-screen=capture]').click();await A.productLoading.idle();
      document.querySelector('[data-command=toggle-demo-generator]').click();
    };
    await openGenerator();
    const options=Array.from(form().elements.count.options, option=>Number(option.value));
    for(const count of [0,11,1.5]) J.submit(A.ctx(),form(),{count,scenario:'S4'});
    const rejects=state.leads.length===initial;
    for(const count of [1,10]){
      if(!form())await openGenerator();
      form().elements.scenario.value='S4';
      form().elements.count.value=String(count);
      form().querySelector('button[type=submit]').click();await A.productLoading.idle();
      if(state.leads.length!==initial+(count===1?1:11))throw Error('Wrong batch size');
    }
    const batch=state.leads.slice(0,10);
    return {options,rejects,originalIntact:original===JSON.stringify(state.leads.slice(11)),
      unique:new Set(state.leads.slice(0,11).map(lead=>lead.id)).size===11,
      sameBatch:batch.every(lead=>lead.demoBatchId===batch[0].demoBatchId&&lead.history.some(e=>e.text.includes(lead.demoBatchId))),
      newBatch:batch[0].demoBatchId!==state.leads[10].demoBatchId,
      routed:batch.every(lead=>lead.scenario==='S4'),
      visible:document.querySelector('.jp-register-row').dataset.id===batch[0].id};
  })()`;
  const [report]=run(['--port','9861','--eval',expression,'index.html']);
  assert.equal(report.ok,true,JSON.stringify(report));
  assert.deepEqual(report.eval,{options:[1,2,3,4,5,6,7,8,9,10],rejects:true,originalIntact:true,unique:true,sameBatch:true,newBatch:true,routed:true,visible:true});
});

test('Direct sign-in keeps the demo guide closed, including with stale tour parameters', () => {
  const expression = `(async () => {
    const guide = AIAE.tour;
    const panel = () => document.querySelector('.s-tour__panel');
    const form = document.querySelector('form[data-kind=login]');
    const reviewBar = () => document.querySelector('.jp-prototype-review');
    const closedBeforeSignIn = !guide.isOpen() && !guide.activeStep() && !panel() && !reviewBar();
    form.elements.email.value = 'advisor@example.test';
    form.elements.password.value = 'Demo123!';
    form.requestSubmit();await AIAE.productLoading.idle();
    const p = AIAE.ctx().params;
    return closedBeforeSignIn && !reviewBar() && p.jpScreen === 'dashboard' &&
      !p.demo && !p.tourId && !guide.isOpen() && !panel() &&
      document.querySelector('.s-tour__pill').checkVisibility();
  })()`;
  const reports = run(['--port', '9894', '--eval', expression, 'index.html', 'index.html?demo=1',
    'index.html?tourId=JP-LEAD&tour=5&jpScreen=login&demo=1']);
  assert.equal(reports.length, 3);
  for (const report of reports) {
    assert.equal(report.ok, true, JSON.stringify(report));
    assert.equal(report.eval, true, JSON.stringify(report));
  }
});

test('Workspace sign-in and assigned reviewer permissions protect decisions', () => {
  const expression = `(async () => {
    const A = AIAE, J = A.japanPrototype, s = J.state(A.ctx());
    const go = (screen, id) => J.go(A.ctx(), screen, id);
    const reviewForms = () => document.querySelectorAll('form[data-kind=review], form[data-kind=campaign-approve], form[data-kind=allocate]');
    const results = {};
    if (A.ctx().params.demo === '1') {
      results.guidedReadOnly = !s.signedIn && document.querySelector('main h1').textContent.includes('Human reviews') &&
        reviewForms().length === 0 && document.body.textContent.includes('Assigned reviewer · Aiko Tanaka');
      return results;
    }
    results.signedOutDirectRoute = !s.signedIn && !!document.querySelector('form[data-kind=login]') &&
      !document.querySelector('.jp-sidebar') && reviewForms().length === 0;
    const signIn = async email => {
      const form = document.querySelector('form[data-kind=login]');
      form.elements.email.value = email;
      form.elements.password.value = 'Demo123!';
      form.requestSubmit();await AIAE.productLoading.idle();
    };
    const signOut = async () => {document.querySelector('.jp-topbar [data-command=signout]').click();await A.productLoading.idle();};
    const lead = s.leads.find(row => row.id === 'JP-1001');
    const decision = {lead:lead.id, decision:'approve', facts:true, message:'Reviewed sample content', note:'Access regression'};
    await signIn('advisor@example.test');
    go('reviews', lead.id);
    const validForm = [...document.querySelectorAll('form[data-kind=review]')].find(form => form.elements.lead.value === lead.id);
    results.assignedFormVisible = !!validForm && document.body.textContent.includes('Assigned reviewer · Aiko Tanaka');
    await signOut();
    J.submit(A.ctx(), validForm, decision);
    results.signedOutDecisionDenied = lead.stage === 'Content review' && !lead.messages.at(-1).approved;
    for (const [role, email] of [
      ['Viewer', 'viewer@example.test'], ['UnassignedReviewer', 'reviewer@example.test'],
      ['Manager', 'manager@example.test'], ['Admin', 'admin@example.test']
    ]) {
      await signIn(email);
      go('reviews', lead.id);
      const reviewHidden = reviewForms().length === 0;
      J.submit(A.ctx(), validForm, decision);
      go('handoff', 'JP-1002');
      results[role] = s.signedIn && reviewHidden && reviewForms().length === 0 &&
        lead.stage === 'Content review' && !lead.messages.at(-1).approved;
      await signOut();
    }
    go('signup');
    results.publicSignupRemoved = !!document.querySelector('form[data-kind=login]') && !document.querySelector('[data-kind=signup],[data-screen=signup]');
    go('users');
    results.usersRequiresLogin = !!document.querySelector('form[data-kind=login]') && !document.querySelector('[data-kind=member-create]');
    await signIn('advisor@example.test');
    go('reviews', lead.id);
    const approved = [...document.querySelectorAll('form[data-kind=review]')].find(form => form.elements.lead.value === lead.id);
    approved.elements.facts.checked = true;
    approved.elements.message.value = decision.message;
    approved.elements.note.value = decision.note;
    approved.requestSubmit();await AIAE.productLoading.idle();
    results.approvalAttributed = lead.messages.at(-1).review?.decision === 'Approved' &&
      lead.history.some(row => row.agent === 'G1' && row.actor?.email === 'advisor@example.test');
    await signOut();
    go('reviews', lead.id);
    results.signOutRevokesAccess = !s.signedIn && !!document.querySelector('form[data-kind=login]') && reviewForms().length === 0;
    return results;
  })()`;
  const reports = run(['--port', '9896', '--eval', expression,
    'index.html?jpScreen=reviews&u=1', 'index.html?jpScreen=reviews&tourId=JP-REVIEWS&demo=1']);
  assert.equal(reports.length, 2);
  for (const report of reports) {
    assert.equal(report.ok, true, JSON.stringify(report));
    assert.ok(Object.keys(report.eval).length);
    for (const [key, value] of Object.entries(report.eval)) assert.equal(value, true, key + ': ' + JSON.stringify(report));
  }
});

for (const width of [1440, 390]) {
  test(`Japan-only entry and demo controls (${width}px)`, () => {
    const expression = `(async () => {
      const A = AIAE, J = A.japanPrototype, wait = () => new Promise(r => setTimeout(r, 120));
      const result = {
        japan: A.ctx().sys.market === 'JP' && A.ctx().params.v === '2',
        memory: A.store.backend === 'memory',
        noIndia: !document.body.textContent.includes('India') && !document.querySelector('.pp-page'),
        neutralBrand: !/\\bJapan\\b/i.test(document.title + ' ' + document.body.innerText),
        local: performance.getEntriesByType('resource').every(r => !r.name.startsWith('file:') || r.name.startsWith(new URL('.', location.href).href)),
        scripts: AIAE_LOAD.failed.length === 0 && AIAE_LOAD.loaded.length === AIAE_LOAD.files.length,
        launcher: !!document.querySelector('.s-tour__pill')?.checkVisibility()
      };
      document.querySelector('.s-tour__pill').click();
      await wait();
      result.walkthroughChoice = !!document.querySelector('[data-tour-choices] [data-track=s1]');
      document.querySelector('[data-action=tour-start][data-track=s1]').click();
      await wait();
      result.s1StartsFromChooser = A.tour.activeStep().id === 'JP-S1-origin' &&
        J.state(A.ctx()).s1Replay?.id === 'origin' && !J.state(A.ctx()).signedIn;
      A.tour.choose();
      document.querySelector('[data-action=tour-start][data-track=full]').click();
      await wait();
      result.start = A.tour.activeStep().id === 'JP-LOGIN' && A.tour.isOpen() && !document.querySelector('[data-tour-choices]');
      J.state(A.ctx()).leads[0].needs = 'Keep sample edits while navigating the demo';
      document.querySelector('[data-action="tour-next"]').click();
      await wait();
      result.next = A.tour.activeStep().id === 'JP-SIGNUP' && A.ctx().params.jpScreen === 'login';
      document.querySelector('[data-action="tour-prev"]').click();
      await wait();
      result.back = A.tour.activeStep().id === 'JP-LOGIN';
      const chapter = document.querySelector('[data-action="tour-chapter"]');
      chapter.value = chapter.options[1].value;
      chapter.dispatchEvent(new Event('change', {bubbles:true}));
      await wait();
      result.chapter = A.tour.activeStep().id === 'JP-CAPTURE';
      document.querySelector('[data-action="tour-close"]').click();
      result.hide = !A.tour.isOpen() && !A.ctx().params.demo;
      document.querySelector('.s-tour__pill').click();
      result.resume = A.tour.isOpen() && A.tour.activeStep().id === 'JP-CAPTURE' && A.ctx().params.demo === '1';
      document.activeElement.blur();
      document.dispatchEvent(new KeyboardEvent('keydown', {key:'PageDown',bubbles:true}));
      await wait();
      result.keyboard = A.tour.activeStep().id === 'JP-LEADS';
      document.querySelector('[data-action="tour-menu"]').click();
      document.querySelector('[data-action="tour-restart"]').click();
      await wait();
      result.restart = A.tour.activeStep().id === 'JP-LOGIN';
      result.preserved = J.state(A.ctx()).leads[0].needs === 'Keep sample edits while navigating the demo';
      result.target = A.tour.activeTarget().found && A.tour.activeTarget().onPage;
      result.readable = !!document.querySelector('.s-tour__narration')?.checkVisibility();
      return result;
    })()`;
    const reports = run(['--port', String(width === 1440 ? 9890 : 9891), '--width', String(width),
      '--wait', '900', '--eval', expression, 'index.html', 'index.html?sys=in-lead-nurturing&screen=signup']);
    for (const report of reports) {
      assert.equal(report.ok, true, JSON.stringify(report));
      for (const [key, value] of Object.entries(report.eval)) assert.equal(value, true, key + ': ' + JSON.stringify(report));
    }
  });

  test(`all 33 lead management demo steps, highlights and Finish (${width}px)`, () => {
    const reports = run(['--port', String(width === 1440 ? 9892 : 9893), '--width', String(width),
      '--wait', '180', '--walk-tour', 'index.html?tourId=JP-LOGIN&tour=0&jpScreen=login&demo=1']);
    assert.equal(reports.length, 33);
    for (const report of reports) {
      assert.equal(report.ok, true, JSON.stringify(report));
      assert.match(report.walk.id, /^JP-/);
      assert.notEqual(report.walk.id, 'JP-G5');
      assert.equal(report.walk.sys, 'jp-newsletter');
    }
    assert.equal(reports.at(-1).walk.finished, true);
  });

  test(`S1 action-driven quote journey through G4 acceptance (${width}px)`, () => {
    const expression = `(async () => {
      const c = AIAE.ctx(), J = AIAE.japanPrototype, workspace = J.state(c), lead = workspace.leads[0];
      const regular = J.state(Object.assign({}, c, {params:{}}));
      return {
        id:workspace.s1Replay?.id, stage:lead?.stage, score:lead?.score, sent:lead?.sent,
        count:workspace.leads.length, source:lead?.source, firstContact:lead?.firstContact,
        actionAgents:workspace.s1Replay?.activity.map(entry => entry.agent),
        quoteName:document.querySelector('input[name=name]')?.value,
        quoteAge:document.querySelector('input[name=age]')?.value,
        lastStatus:lead?.messages.at(-1)?.status, approved:lead?.messages.at(-1)?.approved,
        drafts:lead?.messages.length, events:lead?.events.map(e=>e.type), advisor:lead?.advisor,
        floatingGuide:!!document.querySelector('#s-tour .s-tour__foot button:last-child') && !!document.querySelector('#s-tour .s-tour__panel')?.getClientRects().length && !document.querySelector('main .jp-s1-journey'),
        isolated:!document.querySelector('main form[data-form=jp-form]') &&
          !regular.leads.some(row=>row.id===lead?.id)
      };
    })()`;
    const reports = run(['--port', String(width === 1440 ? 9897 : 9899), '--width', String(width),
      '--wait', '180', '--walk-tour', '--eval', expression,
      'index.html?walkthrough=s1&tourId=JP-S1-origin&jpScreen=dashboard&s1Step=origin&demo=1']);
    assert.equal(reports.length, 57);
    for (const report of reports) assert.ok(report.ok && report.walk.scopedSpotlight && report.eval.floatingGuide && report.eval.isolated);
    const steps = Object.fromEntries(reports.map(report => [report.eval.id, report.eval]));
    assert.equal(steps.origin.count, 0);
    assert.equal(steps.origin.quoteName, 'Maya Sato');
    assert.equal(steps.origin.quoteAge, '28');
    assert.ok(reports.slice(0,-1).every(report => report.walk.clickedLabel === 'Next'));
    assert.equal(steps.capture.count, 1);
    assert.equal(steps.capture.source, 'Quote form');
    assert.deepEqual(steps.capture.actionAgents, ['A0']);
    assert.deepEqual(steps.persona.actionAgents, ['A2','A8']);
    assert.equal(steps.draft.stage, 'Content review');
    assert.equal(steps.approval.stage, 'Scheduled');
    assert.equal(steps.identity.stage, 'Identity review');
    assert.equal(steps['score-missing'].score, null);
    assert.equal(steps.changes.approved, false);
    assert.equal(steps.rejected.approved, false);
    assert.equal(steps.withdrawal.lastStatus, 'Stopped');
    assert.equal(steps.quiet.lastStatus, 'Held');
    assert.equal(steps.failure.sent, 0);
    assert.deepEqual(steps.open.events, ['email_opened']);
    assert.deepEqual(steps.click.events, ['email_clicked','email_opened']);
    assert.equal(steps.open.score, steps.click.score);
    assert.equal(steps.bounce.stage, 'Delivery hold');
    assert.equal(steps['cadence-wait'].drafts, 1);
    assert.equal(steps['cadence-due'].drafts, 2);
    assert.equal(steps['cadence-due'].approved, false);
    assert.equal(steps['email2-approved'].sent, 1);
    assert.equal(steps['email2-sent'].sent, 2);
    assert.equal(steps['email2-sent'].score, .45);
    assert.equal(steps.below.stage, 'Contacted');
    assert.equal(steps.cap.stage, 'Dormant');
    assert.equal(steps.threshold.stage, 'Handoff review');
    assert.equal(steps.above.stage, 'Handoff review');
    assert.equal(steps['handoff-declined'].advisor, null);
    assert.equal(steps.assigned.firstContact, undefined);
    assert.equal(steps.accepted.firstContact, '2026-12-03T09:00:00+09:00');
    assert.equal(steps.accepted.stage, 'Advisor assigned');
    assert.equal(steps.accepted.advisor, 'advisor-tokyo');
    assert.equal(steps.accepted.score, .80);
    assert.equal(steps.accepted.sent, 2);
    assert.equal(reports.at(-1).walk.finished, true);
  });
}

for (const width of [1440, 390]) {
  test(`Lead Journey sidebar actions, form practice and isolated results (${width}px)`, () => {
    const expression = `(async () => {
      const A=AIAE,J=A.japanPrototype,tour=A.tour;
      const wait=async()=>{await A.productLoading.idle();await new Promise(resolve=>setTimeout(resolve,100));};
      const result={};
      const current=()=>tour.steps().find(step=>step.id===tour.activeStep()?.id);
      const clickTarget=async()=>{document.querySelector(tour.activeStep().highlight).click();await wait();};
      const next=async()=>{tour.next();await wait();};
      const field=name=>document.querySelector('[data-s1-form] [name="'+name+'"]');
      const set=(name,value)=>{const input=field(name);input.value=value;input.dispatchEvent(new Event('input',{bubbles:true}));};
      const jump=async(id,kind)=>{tour.goto(tour.steps().findIndex(s=>s.params.s1Step===id&&s.practice?.kind===kind));await wait();};
      const regular=J.state(Object.assign({},A.ctx(),{params:{}}));
      const original=JSON.stringify(regular);
      result.sidebar=current().practice.kind==='navigate'&&!!document.querySelector(tour.activeStep().highlight).closest('.jp-sidebar');
      await clickTarget();
      result.leadRegister=A.ctx().params.jpScreen==='leads';
      await clickTarget();
      await next();
      result.editable=current().practice.kind==='fill'&&!field('name').closest('[inert]');
      set('name','');
      const before=tour.activeStep().id;
      await next();
      result.requiredFieldBlocks=tour.activeStep().id===before&&!field('name').checkValidity();
      set('name','Maya Practice');set('email','maya.practice@example.test');
      await next();tour.prev();await wait();
      result.backKeepsEntries=field('name').value==='Maya Practice';
      await next();await next();
      set('age','35');const ageStage=tour.activeStep().id;await next();
      result.routeGuidance=tour.activeStep().id===ageStage&&field('age').validationMessage.includes('28');
      set('age','28');await next();await next();
      await clickTarget();
      let lead=J.state(A.ctx()).leads[0];
      result.createdFromEntries=lead.name==='Maya Practice'&&lead.email==='maya.practice@example.test'&&!lead.consent;
      await jump('identity','inspect');
      result.alternateUsesEnteredIdentity=J.state(A.ctx()).leads[0].stage==='Identity review';
      await jump('consent-hold','navigate');
      await clickTarget();await clickTarget();await clickTarget();await next();
      set('evidence','PRACTICE-CONSENT-01');await next();await clickTarget();
      lead=J.state(A.ctx()).leads[0];
      result.savedConsent=lead.consent&&JSON.stringify(lead).includes('PRACTICE-CONSENT-01');
      await jump('persona','navigate');await clickTarget();await next();
      set('note','Confirmed the survey during guided practice.');await next();await clickTarget();
      result.savedReview=J.state(A.ctx()).leads[0].history.some(row=>row.text.includes('Confirmed the survey during guided practice.'));
      result.workspaceUntouched=JSON.stringify(regular)===original;
      tour.close();tour.open();await wait();
      result.resume=current().params.s1Step==='draft';
      tour.restart();await wait();
      result.restart=tour.activeStep().id==='JP-S1-origin'&&Object.keys(A.japanS1Tour.entries).length===0;
      return result;
    })()`;
    const reports=run(['--port',String(width===1440?9886:9887),'--width',String(width),'--eval',expression,
      'index.html?walkthrough=s1&tourId=JP-S1-origin&jpScreen=dashboard&s1Step=origin&demo=1']);
    assert.equal(reports.length,1);
    assert.equal(reports[0].ok,true,JSON.stringify(reports[0]));
    assert.ok(!reports[0].eval.evalError,JSON.stringify(reports[0].eval));
    for(const [key,value] of Object.entries(reports[0].eval))assert.equal(value,true,key);
  });
}

test('Existing customer tour carries a practice brief through handoff and outcome', () => {
  const expression = `(async () => {
    const A=AIAE, J=A.japanPrototype;
    const normal=J.state(Object.assign({},A.ctx(),{params:{}}));
    const before=JSON.stringify(normal.journeys);
    const submit=async kind=>{
      document.querySelector('form[data-kind="'+kind+'"]').requestSubmit();
      await A.productLoading.idle();
    };
    const intent=document.querySelector('form[data-kind=customer]');
    intent.elements.journey.value='Renewal';
    intent.elements.note.value='Call after work to discuss renewal.';
    await submit('customer');
    const brief=A.tour.activeStep().id==='JP-CUSTOMER-BRIEF' &&
      document.querySelector('[data-tour=customer-brief]').textContent.includes('Call after work');
    A.tour.next();
    await submit('customer-handoff');
    const inbox=document.querySelector('[data-tour=customer-inbox]');
    const received=A.tour.activeStep().id==='JP-CUSTOMER-INBOX' && inbox.textContent.includes('Call after work');
    inbox.querySelector('[name=note]').value='Renewal call agreed for Monday.';
    await submit('customer-outcome');
    return {brief,received,completed:document.querySelector('[data-tour=customer-inbox]').textContent.includes('Renewal call agreed for Monday.'),isolated:JSON.stringify(normal.journeys)===before};
  })()`;
  const [report]=run(['--port','9722','--wait','950','--eval',expression,
    'index.html?tourId=JP-CUSTOMER-INTENT&jpScreen=customers&demo=1']);
  assert.deepEqual(report.eval,{brief:true,received:true,completed:true,isolated:true});
});

for (const width of [1440,390]) {
  test(`Stakeholder walkthrough preserves evidence through all four cases (${width}px)`, () => {
    const expression = `(() => {
      const A=AIAE, c=A.ctx(), workspace=A.japanPrototype.state(c), l=workspace.leads[0];
      const ordinary=A.japanPrototype.state(Object.assign({},c,{params:{}}));
      return {stage:l?.stage,score:l?.score,sent:l?.sent,advisor:l?.advisor,
        source:l?.source,approval:l?.revivalApproved,segment:l?.revivalSegment,
        gates:l?.history.filter(e=>/^G[1-4]/.test(e.agent)).map(e=>[e.agent,e.actor?.name]),
        outcome:workspace.applications.at(-1)?.outcome,
        untouched:ordinary.leads.find(row=>row.id==='JP-1004').stage==='Dormant'};
    })()`;
    const reports=run(['--port',width===1440?'9821':'9822','--width',String(width),
      '--wait','950','--walk-tour','--eval',expression,
      'index.html?walkthrough=stakeholder&tourId=JP-CUSTOMERS&jpScreen=customers&demo=1']);
    assert.equal(reports.length,38);
    assert.ok(reports.every(r=>r.ok && r.walk.scopedSpotlight && r.eval.untouched));
    const at=Object.fromEntries(reports.map(r=>[r.walk.id,r.eval]));
    assert.equal(at['JP-BRD-return'].score,.82);
    assert.equal(at['JP-BRD-return'].stage,'Handoff review');
    assert.equal(at['JP-BRD-assigned'].advisor,'advisor-tokyo');
    assert.equal(at['JP-BRD-complete'].outcome,'Pending');
    assert.equal(at['JP-WALK-S1-assigned'].advisor,'advisor-tokyo');
    assert.equal(at['JP-S4-request'].stage,'Revival review');
    assert.equal(at['JP-S4-content'].stage,'Content review');
    assert.equal(at['JP-S4-scheduled'].sent,0);
    assert.equal(at['JP-S4-sent'].sent,1);
    assert.equal(at['JP-S4-booking'].stage,'Handoff review');
    assert.equal(at['JP-S4-booking'].score,1.01);
    assert.equal(at['JP-WALK-S1-click'].score,.65);
    assert.equal(at['JP-WALK-S1-email2-sent'].stage,'Score review');
    assert.equal(at['JP-WALK-S1-threshold'].score,.70);
    assert.equal(at['JP-S4-assigned'].advisor,'advisor-tokyo');
    const result=at['JP-S4-outcome'];
    assert.equal(result.outcome,'Not ready');
    assert.equal(result.segment,'P2');
    assert.deepEqual(result.gates,[['G4 / LM1','Aiko Tanaka'],['G1','Aiko Tanaka'],['G3','Aiko Tanaka']]);
    assert.equal(reports.at(-1).walk.finished,true);
  });
}

test('Revival rechecks eligibility at request, review and delivery', () => {
  const expression=`(async()=>{
    const A=AIAE,J=A.japanPrototype,login=document.querySelector('form[data-kind=login]');
    login.elements.email.value='advisor@example.test';login.elements.password.value='Demo123!';
    login.requestSubmit();await A.productLoading.idle();
    const s=J.state(A.ctx()),l=s.leads.find(row=>row.id==='JP-1004');
    function form(kind){return [...document.querySelectorAll('form[data-kind="'+kind+'"]')].find(f=>f.elements.lead?.value===l.id);}
    function submit(f,values){
      for(const [key,value] of Object.entries(values)){
        const el=f.elements.namedItem(key);
        if(el){if(el.type==='checkbox')el.checked=!!value;else el.value=value;}
      }
      return J.submit(A.ctx(),f,{...Object.fromEntries(new FormData(f)),...values});
    }
    function attempt(){
      J.go(A.ctx(),'revival',l.id);
      const f=form('revival');
      submit(f,{lead:l.id,next:'nurture',date:'',reason:'Customer asked to revisit the illustration.',segment:'P2'});
      return f.querySelector('.jp-form-error').textContent;
    }
    const reasons=[];
    l.cooldown_flag=true;reasons.push(attempt());l.cooldown_flag=false;
    l.lastActiveAt=new Date().toISOString();reasons.push(attempt());
    l.lastActiveAt=new Date(Date.now()-180*86400000).toISOString();
    l.events=[{type:'consultation_booked',at:l.lastActiveAt}];reasons.push(attempt());l.events=[];
    l.suppressed=true;reasons.push(attempt());l.suppressed=false;
    const untouched=l.stage==='Dormant' && l.messages.length===0;
    attempt();J.go(A.ctx(),'review-detail',l.id);
    const stage=l.stage,review={lead:l.id,decision:'approve',note:'Checked source and permission.'};
    l.cooldown_flag=true;const before=form('review');submit(before,review);
    const reviewBlocked=before.querySelector('.jp-form-error').textContent.includes('cooldown')&&!l.revivalApproved;
    l.cooldown_flag=false;submit(form('review'),review);
    const g1=form('review'),original=l.messages.at(-1).subject;
    submit(g1,{...review,facts:true,subject:'Your requested illustration',message:'May we review the options with you?'});
    const m=l.messages.at(-1),edited=m.subject==='Your requested illustration'&&m.originalSubject===original&&m.approved;
    l.cooldown_flag=true;J.go(A.ctx(),'lead',l.id);J.action(A.ctx(),{dataset:{command:'send',id:l.id}});
    return {reasons,untouched,stage,reviewBlocked,edited,releaseBlocked:m.status==='Stopped'&&l.sent===0};
  })()`;
  const [report]=run(['--port','9823','--wait','950','--eval',expression,'index.html']);
  const result=report.eval;
  assert.deepEqual(result.reasons.map((reason,i)=>reason.includes(['cooldown','inactivity','consultation','suppressed'][i])),[true,true,true,true]);
  assert.equal(result.stage,'Revival review');
  assert.ok(result.untouched && result.reviewBlocked && result.edited && result.releaseBlocked,JSON.stringify(result));
});

test('Japan register selection and gate filters operate on the displayed records', () => {
  const expression=`(async()=>{
    const A=AIAE,J=A.japanPrototype,login=document.querySelector('form[data-kind=login]');
    login.elements.email.value='advisor@example.test';login.elements.password.value='Demo123!';
    login.requestSubmit();await A.productLoading.idle();
    J.go(A.ctx(),'leads');
    const s=J.state(A.ctx());
    document.querySelector('[data-command=register-group][data-id=Dormant]').click();await A.productLoading.idle();
    const search=document.querySelector('[data-action=jp-search]');
    search.value='JP-1004';search.dispatchEvent(new Event('input',{bubbles:true}));
    const filtered=document.querySelectorAll('.jp-register-row').length===1&&document.querySelector('.jp-register-row').dataset.id==='JP-1004';
    document.querySelector('[data-register-select="JP-1004"]').click();await A.productLoading.idle();
    const run=document.querySelector('[data-command=run-selected]'),selected=!run.disabled&&run.textContent.includes('(1)');
    run.click();await A.productLoading.idle();
    const cleared=s.ui.batchSelection.length===0&&document.querySelector('[data-command=run-selected]').disabled;
    J.go(A.ctx(),'reviews');
    const button=(cmd,id)=>document.querySelector('[data-command="'+cmd+'"][data-id="'+id+'"]');
    button('review-gate','G3').click();await A.productLoading.idle();
    const pending=[...document.querySelectorAll('.jp-queue-gate')].map(el=>el.textContent);
    button('review-queue','resolved').click();await A.productLoading.idle();
    button('review-gate','G1').click();await A.productLoading.idle();
    const recorded=[...document.querySelectorAll('.jp-list-row strong')].map(el=>el.textContent);
    return {filtered,selected,cleared,gates:pending.length>0&&pending.every(g=>g==='G3'),
      decisions:recorded.length>0&&recorded.every(g=>g.startsWith('G1')),
      active:button('review-gate','G1').getAttribute('aria-pressed')==='true'};
  })()`;
  const [report]=run(['--port','9834','--wait','950','--eval',expression,'index.html']);
  assert.deepEqual(report.eval,{filtered:true,selected:true,cleared:true,gates:true,decisions:true,active:true});
});
