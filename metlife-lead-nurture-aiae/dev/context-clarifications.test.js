const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const root = path.resolve(__dirname, '..');

function browser(expression, page, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width), '--height', '900', '--wait', '600', '--eval', expression, ...[].concat(page)],
    { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const results = JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.warnings, []);
    assert.equal(report.eval.evalError, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
  return Array.isArray(page) ? results : results[0];
}
const initial = 'context.html?sys=jp-newsletter&view=conversation&at=setup.created&u=1&coach=0';
const answered = 'context.html?sys=jp-newsletter&view=conversation&at=context.answered&u=1&coach=0';

test('important clarifications are marked and every question has one text box', () => {
  const r = browser(`(() => {
    AIAE.preview = false; AIAE.rerender();
    const form = document.querySelector('[data-form="ctx-clarifications"]'), rows = [...form.querySelectorAll('[data-clarification]')];
    return { count: rows.length, total: document.querySelectorAll('[data-clarification]').length,
      questions: rows.map(row => row.querySelector('h3').firstChild.textContent.trim()),
      ids: rows.map(row => row.dataset.clarification),
      marked: rows.filter(row => row.querySelector('h3 .c-label__required')).map(row => row.dataset.clarification),
      required: rows.filter(row => row.querySelector('textarea').required).map(row => row.dataset.clarification),
      oneTextBox: rows.every(row => row.querySelectorAll('textarea').length === 1),
      examples: rows.map(row => row.querySelector('textarea').placeholder),
      inlineExamples: rows.every(row => !row.querySelector('.c-help') && row.querySelector('textarea:placeholder-shown')),
      blankAnswers: rows.every(row => row.querySelector('textarea').value === ''),
      noExtraControls: !form.querySelector('.c-chipopt, select, input[type="checkbox"], input[type="radio"]'),
      textVisible: rows.every(row => row.querySelector('textarea').getBoundingClientRect().height > 0),
      status: form.querySelector('[data-clarification-save-status]').textContent,
      progress: form.querySelector('[data-clarification-progress]').textContent,
      stage: document.querySelector('.s-subhead :is(.s-subhead__sub, .s-subhead__stage)')?.textContent,
      stageDescriptions: document.querySelectorAll('.s-subhead :is(.s-subhead__sub, .s-subhead__stage)').length,
      submit: form.querySelector('button[type="submit"]').textContent.trim() };
  })()`, initial, 9373);
  assert.equal(r.count, 12);
  assert.equal(r.total, 12);
  assert.equal(r.blankAnswers, true);
  assert.equal(new Set(r.examples).size, 12);
  assert.ok(r.examples.every(text => text.startsWith('e.g. ') && !/type your|enter your/i.test(text)));
  assert.match(r.examples[r.ids.indexOf('brd-entry')], /Paid search/);
  assert.match(r.examples[r.ids.indexOf('brd-duplicates')], /email and phone number/);
  assert.equal(r.questions.length, 12);
  assert.equal(r.questions[r.ids.indexOf('brd-entry')], 'Which digital channels do you use to acquire leads today?');
  assert.ok(r.questions.some(text => text.includes('automation')));
  assert.equal(r.inlineExamples, true);
  assert.deepEqual(new Set(r.marked), new Set(['brd-entry','brd-customer','brd-permission','brd-data','brd-gates','brd-measures','brd-readiness','brd-allocation']));
  const flags = r.ids.map(id => r.required.includes(id));
  assert.ok(flags.filter((required, i) => i > 0 && required !== flags[i - 1]).length >= 3);
  assert.deepEqual(r.required, r.marked);
  assert.equal(r.oneTextBox, true);
  assert.equal(r.noExtraControls, true);
  assert.equal(r.textVisible, true);
  assert.equal(r.status, 'Not saved yet');
  assert.equal(r.progress, '0 of 8 required answered');
  assert.equal(r.stage, 'Fill in missing details about how you capture and follow up with leads so AIAE can prepare the context for review.');
  assert.equal(r.stageDescriptions, 1);
  assert.equal(r.submit, 'Check answers');
});

test('sample clarification answers fill blank fields and follow normal validation', () => {
  const runs = browser(`(async () => {
    const A = AIAE;
    const local = A.ctx().params.local === '1';
    if (local) { A.preview = false; A.rerender(); }
    const { sys } = A.ctx();
    const snapshot = () => JSON.stringify([sys.context.clarifications, sys.context.clarificationVersions]);
    const before = snapshot();
    const form = () => document.querySelector('[data-form="ctx-clarifications"]');
    const entry = () => form().querySelector('textarea[name="clarify-brd-entry-text"]');
    const button = () => form().querySelector('[data-action="ctx-use-sample-answers"]');
    const authoredAnswer = 'Partner referrals and online consultations.';
    entry().value = authoredAnswer;
    entry().dispatchEvent(new Event('input', { bubbles: true }));
    const fits = button().getBoundingClientRect().right <= innerWidth && document.documentElement.scrollWidth <= innerWidth;
    button().click();
    const sample = form().querySelector('textarea[name="clarify-brd-permission-text"]');
    const filled = [...form().querySelectorAll('textarea')].every(field => field.value.trim());
    const sampleMatches = sample.value === sample.placeholder.slice(5);
    const keptAnswer = entry().value === authoredAnswer;
    const onlyDraft = snapshot() === before;
    const progress = form().querySelector('[data-clarification-progress]').textContent;
    form().requestSubmit();
    await new Promise(resolve => setTimeout(resolve, 100));
    A.jobs.stopTimers();
    const submitted = local
      ? A.ctx().view === 'analysis' && sys.context.clarificationVersions.length === 1
      : !!document.querySelector('[data-form="ctx-clarification-review"]') && snapshot() === before;
    return { fits, filled, sampleMatches, keptAnswer, onlyDraft, progress, submitted };
  })()`, [initial + '&local=1', initial], 9636, 390);
  for (const run of runs) assert.deepEqual(run, {
    fits: true, filled: true, sampleMatches: true, keptAnswer: true, onlyDraft: true,
    progress: '8 of 8 required answered', submitted: true
  });
});

test('AIAE asks successive follow-ups and blocks Review until required answers are clear', () => {
  const r = browser(`(async () => {
    const A=AIAE;
    A.preview=false;
    const ctx=()=>A.ctx(), form=()=>document.querySelector('[data-form="ctx-clarifications"]');
    const row=id=>form().querySelector('[data-clarification="'+id+'"]');
    const set=(id,value)=>{
      const input=row(id).querySelector('textarea');
      input.value=value;
      input.dispatchEvent(new Event('input',{bubbles:true}));
    };
    form().requestSubmit();
    const missing=form().querySelectorAll('[data-error="1"]').length===8;
    for (const item of form().querySelectorAll('[data-clarification]')) if (item.querySelector('textarea').required)
      set(item.dataset.clarification,item.querySelector('textarea').placeholder.slice(5));
    set('brd-data','Not sure');
    set('brd-permission','Email');
    form().requestSubmit();
    const asksForConsent=row('brd-permission').querySelector('[role="alert"]').textContent.includes('permission recorded');
    const asksForSystems=row('brd-data').querySelector('[role="alert"]').textContent.includes('Name the systems');
    const draftRetained=row('brd-data').querySelector('textarea').value==='Not sure';
    const firstProgress=form().querySelector('[data-clarification-progress]').textContent;
    const sys=ctx().sys, content=ctx().content('context'), K=A.contextKit;
    const blockedApprovals=!K.approveUnderstanding(sys,content,ctx().user.id).ok && !A.lifecycle.canApprove(sys,'context',ctx().user).ok &&
      !A.registry.jobDefs['context.package'].canStart(sys);
    A.nav.setView('analysis');
    const directReviewBlocked=!!document.querySelector('.c-empty[data-tone="locked"]') && !document.querySelector('[data-tour="understanding"]');
    A.nav.setView('conversation');
    set('brd-data','Salesforce stores lead records and receives recorded outcomes from the policy system daily.');
    set('brd-permission','Email only when Salesforce records consent.');
    form().requestSubmit();
    const asksForLimits=row('brd-permission').querySelector('[role="alert"]').textContent.includes('What contact limits apply');
    const held=ctx().view==='conversation' && !sys.context.clarificationVersions?.length;
    const accepted='Email only when Salesforce records consent; stop on withdrawal and send at most two emails per week.';
    set('brd-permission',accepted);
    form().requestSubmit();
    await new Promise(resolve=>setTimeout(resolve,150)); A.jobs.stopTimers();
    const finalAnswer=sys.context.clarifications.find(q=>q.id==='brd-permission').answer;
    const optionalOmitted=sys.context.clarifications.filter(q=>q.status==='skipped').length===4;
    const advances=ctx().view==='analysis' && sys.context.clarificationVersions.length===1 && !K.clarificationsOpen(sys,content).length;
    return {missing,asksForConsent,asksForSystems,draftRetained,firstProgress,blockedApprovals,directReviewBlocked,asksForLimits,held,optionalOmitted,advances,exactAnswer:finalAnswer===accepted};
  })()`, initial, 9344);
  assert.equal(r.firstProgress,'6 of 8 required answered');
  for (const [key,value] of Object.entries(r)) if (key!=='firstProgress') assert.equal(value,true,key);
});

test('partial clarification drafts survive reload and clear after submission', () => {
  const live = 'context.html?sys=jp-newsletter&view=conversation&coach=0';
  const [before, resumed, after] = browser(`(() => {
    const A = AIAE;
    const form = document.querySelector('[data-form="ctx-clarifications"]');
    const text = id => form.querySelector('[data-clarification="' + id + '"] textarea');
    const enter = (field, value) => { field.value = value; field.dispatchEvent(new Event('input', { bubbles: true })); };
    if (A.ctx().params.draftTest === 'start') {
      A.preview = false;
      enter(text('brd-entry'), 'Newsletter sign-ups');
      enter(text('brd-follow-up'), 'Follow up after three days');
      form.requestSubmit();
      return { progress: document.querySelector('[data-clarification-progress]').textContent, versions: (A.ctx().sys.context.clarificationVersions || []).length };
    }
    if (A.ctx().params.draftTest === 'resume') {
      const result = { required: text('brd-entry').value, optional: text('brd-follow-up').value,
        status: form.querySelector('[data-clarification-save-status]').textContent };
      form.querySelectorAll('textarea[required]').forEach(field => { if (!field.value) enter(field, field.placeholder.slice(5)); });
      form.requestSubmit();
      A.jobs.stopTimers();
      return { ...result, view: A.ctx().view, versions: A.ctx().sys.context.clarificationVersions.length };
    }
    return { saved: document.querySelector('[data-form="ctx-clarification-review"] [data-clarification="brd-entry"] textarea').value,
      drafts: Object.keys(A.ctx().session.clarificationDrafts || {}).length };
  })()`, [initial + '&draftTest=start', live + '&draftTest=resume', live], 9615);
  assert.deepEqual(before, { progress: '1 of 8 required answered', versions: 0 });
  assert.deepEqual(resumed, { required: 'Newsletter sign-ups', optional: 'Follow up after three days', status: 'Draft saved', view: 'analysis', versions: 1 });
  assert.deepEqual(after, { saved: 'Newsletter sign-ups', drafts: 0 });
});

test('saved answers can be edited or cancelled without losing older revisions', () => {
  const r = browser(`(async () => {
    const A = AIAE; A.preview = false;
    const c0=A.ctx().sys.context;
    const permission=c0.clarifications.find(q=>q.id==='brd-permission');
    permission.answer=permission.answerLabel='Email only with recorded consent; stop when consent is withdrawn.';
    c0.clarifications.forEach(q=>{ if(!q.answerLabel){q.status='answered';q.answer=q.answerLabel=q.id==='brd-data'?'Salesforce and the policy system sync daily.':q.hint;} });
    A.rerender();
    const original = c0.clarifications[0].answerLabel;
    const row = () => document.querySelector('[data-clarification="brd-entry"]');
    const before = row().textContent;
    document.querySelector('[data-action="ctx-edit-clarifications"]').click();
    let t = row().querySelector('textarea');
    t.value = 'Discard this edit'; t.dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('[data-action="ctx-cancel-clarification-edit"]').click();
    const cancelled = row().textContent === before && !Object.keys(A.ctx().session.clarificationDrafts || {}).length;
    document.querySelector('[data-action="ctx-edit-clarifications"]').click();
    t = row().querySelector('textarea');
    t.value = 'Paid search and adviser referral forms'; t.dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('[data-form="ctx-clarifications"]').requestSubmit();
    await new Promise(r => setTimeout(r, 150)); A.jobs.stopTimers();
    const c = A.ctx().sys.context;
    return { cancelled, value: c.clarifications[0].answerLabel, freeText: c.clarifications[0].freeText,
      originalPreserved: c.clarificationVersions[0].questions[0].answerLabel === original,
      latestVersion: c.clarificationVersions.at(-1).questions[0].answerLabel === 'Paid search and adviser referral forms' };
  })()`, answered, 9345);
  assert.equal(r.cancelled, true);
  assert.equal(r.value, 'Paid search and adviser referral forms');
  assert.equal(r.freeText, true);
  assert.equal(r.originalPreserved, true);
  assert.equal(r.latestVersion, true);
});

test('existing questionnaires are replaced without relabelling or losing saved answers', () => {
  const r = browser(`(() => {
    const A = AIAE; A.preview = false;
    const c = A.ctx().sys.context;
    const oldQuestion = {id:'clarify-handoff',text:'Where should qualified leads go?',why:'Choose a destination.',topic:'Qualified lead handoff',status:'answered',answer:'salesforce',answerLabel:'Salesforce advisor queue',at:123,answeredBy:'u-aiko'};
    c.clarifications = [oldQuestion];
    c.clarificationVersions = [{number:1,at:123,by:'u-aiko',questions:[JSON.parse(JSON.stringify(oldQuestion))]}];
    const original = JSON.stringify(c.clarificationVersions);
    const sources = JSON.stringify(c.sources);
    A.rerender();
    const updated = A.ctx().sys.context;
    const versionsPreserved = JSON.stringify(updated.clarificationVersions) === original;
    const cleanQuestions = updated.clarifications.length === 12 && updated.clarifications.every(q => q.status === 'pending' && !q.answer);
    const count = document.querySelectorAll('[data-clarification]').length;
    A.rerender();
    return {versionsPreserved,cleanQuestions,count,sourcesPreserved:JSON.parse(sources).every(source=>updated.sources.some(next=>next.id===source.id)),
      idempotent:JSON.stringify(updated.clarificationVersions)===original};
  })()`, initial, 9391);
  assert.deepEqual(r, {versionsPreserved:true,cleanQuestions:true,count:12,sourcesPreserved:true,idempotent:true});
});

test('unchanged legacy answers retain their structured values, measures and source records', () => {
  const r = browser(`(async () => {
    const A = AIAE; A.preview = false;
    A.ctx().sys.successMeasures = ['Policy-sale conversion'];
    A.ctx().sys.context.clarifications.forEach((q,i) => { q.status='answered'; q.answer='legacy-value-'+i; q.answerLabel=q.id==='brd-permission'?'Email with recorded consent; stop on withdrawal.':q.id==='brd-data'?'Salesforce and the policy system sync daily.':'Recorded response '+(i+1); });
    const source = A.ctx().sys.context.sources[0];
    A.ctx().sys.context.clarifications[0].sourceRef = {kind:'file', id:source.id, name:source.name};
    const fields = q => ({answer:q.answer || null, label:q.answerLabel || null, secondary:q.secondaryAnswer || null, secondaryLabel:q.secondaryAnswerLabel || null, source:q.sourceRef || {kind:'person'}});
    const before = JSON.stringify(A.ctx().sys.context.clarifications.map(fields));
    document.querySelector('[data-action="ctx-edit-clarifications"]').click();
    document.querySelector('[data-form="ctx-clarifications"]').requestSubmit();
    await new Promise(r => setTimeout(r, 150)); A.jobs.stopTimers();
    return { retained: before === JSON.stringify(A.ctx().sys.context.clarifications.map(fields)),
      measures: JSON.stringify(A.ctx().sys.successMeasures) === JSON.stringify(['Policy-sale conversion']) };
  })()`, answered, 9387);
  assert.equal(r.retained, true);
  assert.equal(r.measures, true);
});

test('Understanding uses a table of contents for its detailed sections', () => {
  const r = browser(`(() => {
    const links = [...document.querySelectorAll('.u-document-toc a')];
    return { sections: document.querySelectorAll('.u-document-section').length,
      linked: links.every(link => !!document.querySelector(link.getAttribute('href'))),
      extraTabs: document.querySelectorAll('.ctx-reference-tabs').length };
  })()`, 'context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&u=1', 9388);
  assert.ok(r.sections >= 7);
  assert.equal(r.linked, true);
  assert.equal(r.extraTabs, 0);
});

test('clarification description and version scroll while actions stay pinned on desktop and mobile', () => {
  for (const [width, port] of [[1440, 9696], [390, 9697]]) {
    const r = browser(`(async () => {
      const bar = document.querySelector('.p-context-clarifyform__toolbar');
      const atBottom = () => Math.abs(bar.getBoundingClientRect().bottom - innerHeight) < 2;
      const initial = atBottom();
      const description = document.querySelector('.s-stage-description');
      const version = description.querySelector('.s-stage-version');
      const versionInitiallyVisible = version.getBoundingClientRect().top >= 0;
      window.scrollTo(0, 1000); await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const rect = bar.querySelector('button[type="submit"]').getBoundingClientRect();
      return { overflow: document.documentElement.scrollWidth > innerWidth, sticky: getComputedStyle(bar).position,
        initial, scrolled: atBottom(), visible: rect.top >= 0 && rect.bottom <= innerHeight,
        versionInitiallyVisible, descriptionScrolledAway: description.getBoundingClientRect().bottom < 0 };
    })()`, initial, port, width);
    assert.deepEqual(r, {overflow:false, sticky:'sticky', initial:true, scrolled:true, visible:true,
      versionInitiallyVisible:true, descriptionScrolledAway:true});
  }
});


test('six-question upgrades preserve answers and add six pending questions that feed Understanding',()=>{
 const r=browser(`(()=>{
  const A=AIAE,s=A.ctx().sys,c=s.context,K=A.contextKit;
  const old=c.clarifications.slice(0,6).map((q,i)=>({...q,referenceVersion:'japan-brd-20261126-3',status:i===1?'skipped':'answered',answer:i===1?null:'Saved answer '+i,answerLabel:i===1?null:'Saved answer '+i,skippedByChoice:i===1,answeredBy:'u-aiko',at:123}));
  c.clarifications=A.util.clone(old);c.clarificationVersions=[{number:1,at:123,questions:A.util.clone(old)}];
  const history=JSON.stringify(c.clarificationVersions),gates=JSON.stringify(s.gates),sources=JSON.stringify(c.sources);
  const first=K.refreshClarifications(s),answers=c.clarifications.slice(0,6).every((q,i)=>['status','answer','answerLabel','skippedByChoice','answeredBy','at'].every(k=>JSON.stringify(q[k])===JSON.stringify(old[i][k])));
  const extra=c.clarifications.slice(6),pending=extra.length===6&&extra.every(q=>q.status==='pending'&&!q.answer),second=K.refreshClarifications(s);
  extra.forEach((q,i)=>{q.status='answered';q.answer=q.answerLabel='Current process detail '+i;});
  const brief=K.understandingDocument(s,A.content(s,'context'));
  const sections=['handoff','users','channels','data','handoff','goal'];
  const included=extra.every((q,i)=>brief.sections.find(section=>section.id===sections[i]).items.some(item=>item.text==='Current process detail '+i));
  return {count:c.clarifications.length,first,second,answers,pending,included,history:history===JSON.stringify(c.clarificationVersions),gates:gates===JSON.stringify(s.gates),sources:sources===JSON.stringify(c.sources)};
 })()`,initial,9840);
 assert.deepEqual(r,{count:12,first:true,second:false,answers:true,pending:true,included:true,history:true,gates:true,sources:true});
});
