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

test('each clarification offers only Answer, Skip and a text box', () => {
  const r = browser(`(() => {
    const form = document.querySelector('[data-form="ctx-clarifications"]'), rows = [...form.querySelectorAll('[data-clarification]')];
    return { count: rows.length, labels: [...rows[0].querySelectorAll('.p-context-clarification__mode span')].map(el => el.textContent),
      oneTextBox: rows.every(row => row.querySelectorAll('textarea').length === 1),
      noExtraControls: !form.querySelector('.c-chipopt, select, input[type="checkbox"]'),
      textVisible: rows.every(row => row.querySelector('textarea').getBoundingClientRect().height > 0),
      status: form.querySelector('[data-clarification-save-status]').textContent,
      submit: form.querySelector('button[type="submit"]').textContent.trim() };
  })()`, initial, 9373);
  assert.equal(r.count, 9);
  assert.deepEqual(r.labels, ['Answer', 'Skip']);
  assert.equal(r.oneTextBox, true);
  assert.equal(r.noExtraControls, true);
  assert.equal(r.textVisible, true);
  assert.equal(r.status, 'Not saved yet');
  assert.match(r.submit, /Save and continue/);
});

test('blank answers fail validation; written answers and skips save with history', () => {
  const r = browser(`(async () => {
    const A = AIAE; A.preview = false;
    const form = () => document.querySelector('[data-form="ctx-clarifications"]');
    form().requestSubmit();
    const rejected = form().querySelectorAll('[data-error="1"]').length === 9 && A.ctx().sys.context.clarifications.every(q => q.status === 'pending');
    const rows = [...form().querySelectorAll('[data-clarification]')];
    rows.forEach((row, i) => { const t = row.querySelector('textarea'); t.value = i === 2 ? 'Email | LINE' : 'Written answer ' + (i + 1); t.dispatchEvent(new Event('input', { bubbles: true })); });
    rows[0].querySelector('input[value="skip"]').click();
    const skipHidesText = getComputedStyle(rows[0].querySelector('.p-context-clarification__answer')).display === 'none';
    const dirty = form().querySelector('[data-clarification-save-status]').textContent;
    A.rerender();
    const draftKept = form().querySelector('[data-clarification] textarea').value === 'Written answer 1';
    const progress = form().querySelector('[data-clarification-progress]').textContent;
    form().requestSubmit(); await new Promise(r => setTimeout(r, 200)); A.jobs.stopTimers();
    const c = A.ctx().sys.context, skipped = c.clarifications[0], q = c.clarifications[2];
    const records = c.clarifications.every(q => !!q.answeredBy && !!q.at);
    const exactText = q.answer === 'Email | LINE' && q.answerLabel === 'Email | LINE' && A.ctx().sys.channels[0].label === 'Email | LINE';
    const version = c.clarificationVersions.length;
    const chat = A.chat.history(A.ctx()).some(m => m.text.includes('Email | LINE'));
    const understanding = A.ctx().view === 'analysis';
    A.nav.setView('conversation'); await new Promise(r => setTimeout(r, 100));
    return { rejected, skipHidesText, dirty, draftKept, progress, records, exactText, version, chat, understanding,
      skipped: skipped.status === 'skipped' && skipped.skippedByChoice && skipped.answer === null,
      saved: document.querySelector('[data-clarification-save-status]').textContent,
      review: [...document.querySelectorAll('[data-form="ctx-clarification-review"] [data-clarification] > fieldset')].every(el => el.disabled) };
  })()`, initial, 9344);
  for (const key of ['rejected', 'skipHidesText', 'draftKept', 'records', 'exactText', 'chat', 'understanding', 'skipped', 'review']) assert.equal(r[key], true, key);
  assert.equal(r.dirty, 'Unsaved changes');
  assert.equal(r.progress, '9 of 9 responses');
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
    document.querySelector('[data-clarification] input[value="answer"]').click();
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

test('unchanged legacy answers retain their structured values, measures and source records', () => {
  const r = browser(`(async () => {
    const A = AIAE; A.preview = false;
    const source = A.ctx().sys.context.sources[0];
    A.ctx().sys.context.clarifications[0].sourceRef = {kind:'file', id:source.id, name:source.name};
    const fields = q => ({answer:q.answer || null, label:q.answerLabel || null, secondary:q.secondaryAnswer || null, secondaryLabel:q.secondaryAnswerLabel || null, source:q.sourceRef || {kind:'person'}});
    const before = JSON.stringify(A.ctx().sys.context.clarifications.map(fields));
    document.querySelector('[data-action="ctx-edit-clarifications"]').click();
    document.querySelector('[data-form="ctx-clarifications"]').requestSubmit();
    await new Promise(r => setTimeout(r, 150)); A.jobs.stopTimers();
    return { retained: before === JSON.stringify(A.ctx().sys.context.clarifications.map(fields)),
      measures: A.ctx().sys.successMeasures.length > 0 };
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
