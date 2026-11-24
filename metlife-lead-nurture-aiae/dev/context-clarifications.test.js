const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');

test('dynamic clarifications come before the Context Package', () => {
  const core = fs.readFileSync(path.join(root, 'assets/js/core.js'), 'utf8');
  const create = fs.readFileSync(path.join(root, 'assets/js/pages/new-system.js'), 'utf8');
  const tour = fs.readFileSync(path.join(root, 'assets/js/data/tour-steps.js'), 'utf8');
  assert.match(core, /key: 'conversation', label: 'Clarification questions'[\s\S]*key: 'analysis', label: 'Understanding'[\s\S]*key: 'package', label: 'Context package'/);
  assert.doesNotMatch(core, /key: 'clarify', label: 'Clarifications'|key: 'questions', label: 'Resolve gaps'/);
  assert.match(create, /view: 'conversation'/);
  assert.match(tour, /id: 'T77'[\s\S]*hero\('conversation', 'setup\.created', \{ sys: 'jp-newsletter', ws: JP \}\)[\s\S]*highlight: 'clarification-form'/);
  assert.ok(tour.indexOf("id: 'T77'") < tour.indexOf("id: 'T12'"), 'Clarifications tour step must come before document reading');

  const expression = `(() => {
    const c = AIAE.ctx().sys.context;
    return {
      title: document.querySelector('h1')?.textContent,
      form: !!document.querySelector('form[data-form="ctx-clarifications"][data-tour="clarification-form"]'),
      visibleQuestions: document.querySelectorAll('[data-clarification]').length,
      questionText: [...document.querySelectorAll('[data-clarification] h3')].map(el => el.textContent.trim()),
      everyQuestionHasOther: [...document.querySelectorAll('[data-clarification]')].every(el => !!el.querySelector('input[value="__other"]')),
      submitLabel: document.querySelector('form[data-form="ctx-clarifications"] button[type="submit"]')?.textContent.trim(),
      sourceNames: (c.sources || []).map(s => s.name),
      clarificationCount: (c.clarifications || []).length,
      dynamicNamesShown: (c.sources || []).some(s => document.body.textContent.includes(s.name)),
      understandingLocked: !!document.querySelector('[data-view="analysis"][aria-disabled="true"], [data-view="analysis"].is-locked')
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9373', '--wait', '700', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=clarify&at=setup.created&u=1'
  ], { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[0].eval;
  assert.equal(result.title, 'Clarification questions');
  assert.equal(result.form, true);
  assert.equal(result.clarificationCount, 9);
  assert.equal(result.visibleQuestions, 9);
  assert.equal(result.everyQuestionHasOther, true);
  assert.match(result.submitLabel, /Continue to Understanding/i);
  assert.equal(result.questionText.some(text => /leads and their data/i.test(text)), true);
  assert.equal(result.questionText.some(text => /channels/i.test(text)), true);
  assert.equal(result.questionText.some(text => /workflows|segments/i.test(text)), true);
  assert.equal(result.questionText.some(text => /products/i.test(text)), true);
  assert.equal(result.questionText.some(text => /qualified leads/i.test(text)), true);
  assert.equal(result.questionText.some(text => /main goal/i.test(text)), true);
  assert.equal(result.dynamicNamesShown, true);
});

test('submitting all clarifications updates the system and opens Understanding', () => {
  const expression = `(async () => {
    AIAE.preview = false;
    const form = document.querySelector('form[data-form="ctx-clarifications"]');
    [...form.querySelectorAll('[data-clarification]')].forEach(row => {
      const main = row.querySelector('.ctx-answer-details .c-field input');
      const secondary = row.querySelector('.p-context-clarification__secondary .c-field input');
      if (main) main.checked = true;
      if (secondary) secondary.checked = true;
    });
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    await new Promise(resolve => setTimeout(resolve, 250));
    const ctx = AIAE.ctx(), sys = ctx.sys;
    return {
      view: ctx.view,
      pending: sys.context.clarifications.filter(q => q.status === 'pending').length,
      leadSources: sys.leadSources.length,
      channels: sys.channels.length,
      journeys: sys.journeys.length,
      products: sys.products.length,
      handoff: sys.handoff && sys.handoff.destination,
      goal: sys.goal,
      measures: (sys.successMeasures || []).length,
      job: sys.jobs['context.analysis'] && sys.jobs['context.analysis'].status
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9344', '--wait', '700', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=clarify&at=setup.created&u=1'],
  { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[0].eval;
  assert.equal(result.view, 'analysis');
  assert.equal(result.pending, 0);
  assert.ok(result.leadSources > 0);
  assert.ok(result.channels > 0);
  assert.ok(result.journeys > 0);
  assert.ok(result.products > 0);
  assert.ok(result.handoff);
  assert.ok(result.goal);
  assert.ok(result.measures > 0);
  assert.equal(result.job, 'running');
});

test('answered clarifications remain a question and selected-option review', () => {
  const expression = `(() => {
    AIAE.preview = false;
    const rows = [...document.querySelectorAll('[data-clarification]')];
    const selectedBefore = document.querySelectorAll('[data-clarification] input:checked').length;
    const edit = document.querySelector('[data-action="ctx-edit-clarifications"]');
    const result = {
      review: !!document.querySelector('[data-clarification-review]'),
      cover: !!document.querySelector('.ctx-reference-cover'),
      sidebar: !!document.querySelector('.ctx-clarification-inputs'),
      approachCounts: rows.map(row => row.querySelectorAll('.ctx-answer-intent button').length),
      selectedApproaches: [...document.querySelectorAll('.ctx-answer-intent [aria-pressed="true"]')].map(el => el.textContent.trim()),
      disabledReview: rows.every(row => row.querySelector('fieldset[disabled]')),
      questions: rows.length,
      allHaveOptions: rows.every(row => row.querySelectorAll('.c-chipopt').length >= 3),
      selectedBefore,
      selectedLabels: [...document.querySelectorAll('[data-clarification] input:checked + .c-chipopt__ui')].map(el => el.textContent.trim()),
      chatMessages: document.querySelectorAll('.c-msg').length,
      nextLabel: document.querySelector('[data-clarification-review] a.c-btn')?.textContent.trim(),
      editLabel: edit?.textContent.trim()
    };
    edit?.click();
    result.editForm = !!document.querySelector('form[data-form="ctx-clarifications"]');
    result.selectedAfter = document.querySelectorAll('form[data-form="ctx-clarifications"] input:checked').length;
    result.editLayout = !!document.querySelector('.ctx-reference-cover') && !!document.querySelector('.ctx-clarification-inputs');
    result.editApproaches = [...document.querySelectorAll('.ctx-answer-intent [aria-pressed="true"]')].map(el => el.textContent.trim());
    document.querySelector('[data-intent="Other"]').click();
    document.querySelector('[data-action="ctx-cancel-clarification-edit"]').click();
    result.cancelApproaches = [...document.querySelectorAll('.ctx-answer-intent [aria-pressed="true"]')].map(el => el.textContent.trim());
    result.cancelDisabled = [...document.querySelectorAll('[data-clarification]')].every(row => row.querySelector('fieldset[disabled]'));
    return result;
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9345', '--wait', '700', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=conversation&at=context.answered&u=1'],
  { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[0].eval;
  assert.equal(result.review, true);
  assert.equal(result.cover, true);
  assert.equal(result.sidebar, true);
  assert.equal(result.disabledReview, true);
  assert.equal(result.editLayout, true);
  assert.equal(result.cancelDisabled, true);
  assert.ok(result.approachCounts.every(count => count === 4));
  assert.deepEqual(result.editApproaches, result.selectedApproaches);
  assert.deepEqual(result.cancelApproaches, result.selectedApproaches);
  assert.equal(result.questions, 9);
  assert.equal(result.allHaveOptions, true);
  assert.ok(result.selectedBefore >= 9);
  assert.equal(result.selectedLabels.some(Boolean), true);
  assert.equal(result.chatMessages, 0);
  assert.match(result.nextLabel, /Review Understanding/i);
  assert.match(result.editLabel, /Edit latest answers/i);
  assert.equal(result.editForm, true);
  assert.equal(result.selectedAfter, result.selectedBefore);
});

test('Skip remains an explicit unanswered input when clarification answers save', () => {
  const expression = `(async () => {
    AIAE.preview = false;
    const form = document.querySelector('form[data-form="ctx-clarifications"]');
    [...form.querySelectorAll('[data-clarification]')].forEach(row => {
      row.querySelector('.ctx-answer-details input').checked = true;
      const secondary = row.querySelector('.p-context-clarification__secondary input');
      if (secondary) secondary.checked = true;
    });
    const row = form.querySelector('[data-clarification]');
    const id = row.dataset.clarification;
    row.querySelector('[data-intent="Skip"]').click();
    document.querySelector('form[data-form="ctx-clarifications"]').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    await new Promise(resolve => setTimeout(resolve, 250));
    const q = AIAE.ctx().sys.context.clarifications.find(q => q.id === id);
    return { status: q.status, label: q.answerLabel, answer: q.answer, skip: q.skippedByChoice };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9387', '--wait', '700', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=conversation&at=setup.created&u=1'],
  { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  assert.deepEqual(JSON.parse(run.stdout)[0].eval, {status: 'skipped', label: 'Skip', answer: null, skip: true});
});

test('pending deep link can switch back and topic navigation changes the focused topic', () => {
  const expression = `(() => {
    const visible = () => [...document.querySelectorAll('.u-topic')].filter(el => !el.hidden);
    document.querySelector('[data-tab="understanding"]').click();
    const first = visible()[0].dataset.topic;
    document.querySelector('.ctx-reference-pager [data-topic="1"]').click();
    return { selected: document.querySelector('#ctx-tab-understanding').getAttribute('aria-selected'),
      pendingHidden: document.querySelector('#ctx-panel-pending').hidden,
      first, next: visible()[0].dataset.topic, count: visible().length };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9388', '--wait', '700', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&focus=pending&u=1'],
  { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  assert.deepEqual(JSON.parse(run.stdout)[0].eval, {selected: 'true', pendingHidden: true, first: '0', next: '1', count: 1});
});
