const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const root = path.resolve(__dirname, '..');

function browser(expression, page, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width), '--height', '900', '--wait', '600', '--eval', expression, page],
    { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const report = JSON.parse(run.stdout)[0];
  assert.deepEqual(report.warnings, []);
  assert.equal(report.eval.evalError, undefined, JSON.stringify(report.eval));
  return report.eval;
}
const initial = 'context.html?sys=jp-newsletter&view=conversation&at=setup.created&u=1&coach=0';
const answered = 'context.html?sys=jp-newsletter&view=conversation&at=context.answered&u=1&coach=0';

test('important clarifications are marked and every question has one text box', () => {
  const r = browser(`(() => {
    const form = document.querySelector('[data-form="ctx-clarifications"]'), rows = [...form.querySelectorAll('[data-clarification]')];
    return { count: rows.length, total: document.querySelectorAll('[data-clarification]').length,
      questions: rows.map(row => row.querySelector('h3').firstChild.textContent.trim()), descriptions: rows.map(row => row.querySelector('fieldset > p').textContent),
      ids: rows.map(row => row.dataset.clarification),
      marked: rows.filter(row => row.querySelector('h3 .c-label__required')).map(row => row.dataset.clarification),
      required: rows.filter(row => row.querySelector('textarea').required).map(row => row.dataset.clarification),
      oneTextBox: rows.every(row => row.querySelectorAll('textarea').length === 1),
      examples: rows.map(row => row.querySelector('textarea').placeholder),
      blankAnswers: rows.every(row => row.querySelector('textarea').value === ''),
      noExtraControls: !form.querySelector('.c-chipopt, select, input[type="checkbox"], input[type="radio"]'),
      textVisible: rows.every(row => row.querySelector('textarea').getBoundingClientRect().height > 0),
      status: form.querySelector('[data-clarification-save-status]').textContent,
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
  assert.ok(r.descriptions.every(text => !/JP_.*\.(pptx|docx|pdf|xlsx)/.test(text)));
  assert.deepEqual(new Set(r.marked), new Set(['brd-entry','brd-customer','brd-permission','brd-data','brd-gates','brd-measures','brd-readiness','brd-allocation']));
  const flags = r.ids.map(id => r.required.includes(id));
  assert.ok(flags.filter((required, i) => i > 0 && required !== flags[i - 1]).length >= 3);
  assert.deepEqual(r.required, r.marked);
  assert.equal(r.oneTextBox, true);
  assert.equal(r.noExtraControls, true);
  assert.equal(r.textVisible, true);
  assert.equal(r.status, 'Not saved yet');
  assert.match(r.submit, /Save and continue/);
});

test('blank required answers fail validation and optional blanks save as unresolved', () => {
  const r = browser(`(async () => {
    const A = AIAE; A.preview = false;
    const form = () => document.querySelector('[data-form="ctx-clarifications"]');
    form().requestSubmit();
    const rejected = form().querySelectorAll('[data-error="1"]').length === 8 && A.ctx().sys.context.clarifications.every(q => q.status === 'pending');
    const previousScope = JSON.stringify({channels:A.ctx().sys.channels,journeys:A.ctx().sys.journeys,handoff:A.ctx().sys.handoff});
    const rows = [...form().querySelectorAll('[data-clarification]')];
    rows.forEach(row => { const t = row.querySelector('textarea'), id = row.dataset.clarification; t.value = id === 'brd-permission' ? 'Renewal | request for more cover' : id === 'brd-data' ? 'Not sure' : t.required ? 'Written answer for ' + id : ''; t.dispatchEvent(new Event('input', { bubbles: true })); });
    const dirty = form().querySelector('[data-clarification-save-status]').textContent;
    A.rerender();
    const draftKept = form().querySelector('[data-clarification="brd-entry"] textarea').value === 'Written answer for brd-entry';
    const progress = form().querySelector('[data-clarification-progress]').textContent;
    form().requestSubmit(); await new Promise(r => setTimeout(r, 200)); A.jobs.stopTimers();
    const c = A.ctx().sys.context, skipped = c.clarifications[8], q = c.clarifications[2];
    const records = c.clarifications.every(q => !!q.answeredBy && !!q.at);
    const exactText = q.answer === 'Renewal | request for more cover' && q.answerLabel === 'Renewal | request for more cover';
    const scopePreserved = previousScope === JSON.stringify({channels:A.ctx().sys.channels,journeys:A.ctx().sys.journeys,handoff:A.ctx().sys.handoff});
    const brief = A.contextKit.understandingDocument(A.ctx().sys, A.ctx().content('context'));
    const answerIncluded = JSON.stringify(brief).includes('Renewal | request for more cover');
    const version = c.clarificationVersions.length;
    const chat = A.chat.history(A.ctx()).some(m => m.text.includes('Renewal | request for more cover'));
    const understanding = A.ctx().view === 'analysis';
    A.nav.setView('conversation'); await new Promise(r => setTimeout(r, 100));
    const reviewIds = [...document.querySelectorAll('[data-clarification]')].map(row => row.dataset.clarification);
    return { rejected, stableOrder: JSON.stringify(reviewIds) === JSON.stringify(rows.map(row => row.dataset.clarification)), unknown: !A.contextKit.hasClearAnswer(c.clarifications[3]), dirty, draftKept, progress, records, exactText, scopePreserved, answerIncluded, version, chat, understanding,
      skipped: skipped.status === 'skipped' && !skipped.skippedByChoice && skipped.answer === null,
      saved: document.querySelector('[data-clarification-save-status]').textContent,
      review: [...document.querySelectorAll('[data-form="ctx-clarification-review"] [data-clarification] > fieldset')].every(el => el.disabled) };
  })()`, initial, 9344);
  for (const key of ['rejected', 'stableOrder', 'unknown', 'draftKept', 'records', 'exactText', 'scopePreserved', 'answerIncluded', 'chat', 'understanding', 'skipped', 'review']) assert.equal(r[key], true, key);
  assert.equal(r.dirty, 'Unsaved changes');
  assert.equal(r.progress, '8 of 12 responses');
  assert.equal(r.version, 1);
  assert.equal(r.saved, 'Saved');
});

test('saved answers can be edited or cancelled without losing older revisions', () => {
  const r = browser(`(async () => {
    const A = AIAE; A.preview = false;
    const original = A.ctx().sys.context.clarifications[0].answerLabel;
    document.querySelector('[data-action="ctx-edit-clarifications"]').click();
    let t = document.querySelector('[data-clarification] textarea');
    const before = t.value;
    t.value = 'Discard this edit'; t.dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('[data-action="ctx-cancel-clarification-edit"]').click();
    const cancelled = document.querySelector('[data-clarification] textarea').value === before;
    document.querySelector('[data-action="ctx-edit-clarifications"]').click();
    t = document.querySelector('[data-clarification] textarea');
    t.value = 'Use the approved business brief'; t.dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('[data-form="ctx-clarifications"]').requestSubmit();
    await new Promise(r => setTimeout(r, 150)); A.jobs.stopTimers();
    const c = A.ctx().sys.context;
    return { cancelled, value: c.clarifications[0].answerLabel, freeText: c.clarifications[0].freeText,
      originalPreserved: c.clarificationVersions[0].questions[0].answerLabel === original,
      latestVersion: c.clarificationVersions.at(-1).questions[0].answerLabel === 'Use the approved business brief' };
  })()`, answered, 9345);
  assert.equal(r.cancelled, true);
  assert.equal(r.value, 'Use the approved business brief');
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
    A.ctx().sys.context.clarifications.forEach((q,i) => { q.status='answered'; q.answer='legacy-value-'+i; q.answerLabel='Recorded response '+(i+1); });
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

test('clarification save stays visible while scrolling on desktop and mobile', () => {
  for (const [width, port] of [[1440, 9696], [390, 9697]]) {
    const r = browser(`(async () => {
      window.scrollTo(0, 1000); await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const bar = document.querySelector('.p-context-clarifyform__toolbar'), rect = bar.querySelector('button[type="submit"]').getBoundingClientRect();
      return { overflow: document.documentElement.scrollWidth > innerWidth, sticky: getComputedStyle(bar).position,
        visible: rect.top >= 0 && rect.bottom <= innerHeight };
    })()`, initial, port, width);
    assert.deepEqual(r, {overflow:false, sticky:'sticky', visible:true});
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
