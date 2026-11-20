const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');

function smoke(port, expression, ...pages) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', String(port), '--wait', '900', '--eval', expression, ...pages
  ], { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => report.eval);
}

test('context approval starts persisted requirement generation before review', () => {
  const context = read('assets/js/pages/context.js');
  const requirements = read('assets/js/data/requirements.js');

  assert.match(context, /jobs\.start\([^\n]*'requirements\.generate'/);
  assert.match(requirements, /defineJob\('requirements\.generate'/);
  assert.match(requirements, /checkpoint\s*=\s*'requirements\.review'|sys\.checkpoint\s*=\s*'requirements\.review'/);
});

test('requirements wait for the repository baseline before generation is shown', () => {
  const [result] = smoke(9461, `(() => ({
    baselinePanel: !!document.querySelector('[data-tour="repo-baseline"]'),
    baselineBar: (function () { var b = document.querySelector('.c-gatebar[data-gate="repoBaseline"]'); return b ? b.getAttribute('data-status') : null; })(),
    loader: !!document.querySelector('.p-requirements-generation'),
    pageHeading: (document.querySelector('.s-subhead, .s-pagehead') || {}).textContent || '',
    cards: document.querySelectorAll('.p-requirements-req').length,
    checkpoint: AIAE.ctx().sys.checkpoint
  }))()`, 'requirements.html?sys=in-lead-nurturing&view=review&at=context.approved&freeze=1&u=1');

  assert.equal(result.baselinePanel, true);
  assert.equal(result.baselineBar, 'ready');
  assert.equal(result.loader, false);
  assert.match(result.pageHeading, /baseline must be verified/i);
  assert.equal(result.cards, 0);
  assert.equal(result.checkpoint, 'context.approved');
});

test('requirements show the compact loader once the baseline is verified', () => {
  const [result] = smoke(9463, `(async () => {
    const A = AIAE, M = A.model, L = A.lifecycle;
    A.jobs.stopTimers();
    A.preview = false;
    const url = new URL(location.href); ['at', 'preview', 'freeze'].forEach(k => url.searchParams.delete(k));
    history.replaceState(null, '', url.href);
    const sys = M.createSystem({ commit: false, templateId: 'in-lead-nurturing', overrides: { name: 'Loader check' } });
    sys.id = 'in-lead-nurturing';
    L.milestones(sys, 'context').forEach(m => L.setMilestone(sys, 'context', m.id, 1));
    M.refreshGates(sys);
    L.approve(sys, 'context', { by: sys.approvers.dataOwner, role: 'dataOwner' });
    M.refreshGates(sys);
    sys.checkpoint = 'context.approved';
    A.store.commit('install', st => { st.systems['in-lead-nurturing'] = sys; });
    A.ctx().rerender();
    await new Promise(r => setTimeout(r, 120));
    const beforeVerify = !!document.querySelector('[data-tour="repo-baseline"]');
    const stored = A.store.get().systems['in-lead-nurturing'];
    stored.repo.status = 'connected';
    stored.repo.connectedAt = Date.now();
    M.refreshGates(stored);
    L.approveAsPersonas(stored, 'repoBaseline');
    M.refreshGates(stored);
    A.ctx().rerender();
    await new Promise(r => setTimeout(r, 60));
    A.jobs.stopTimers();
    await new Promise(r => setTimeout(r, 60));
    return {
      beforeVerify,
      baseline: stored.gates.repoBaseline.status,
      requirements: stored.gates.requirements.status,
      loader: !!document.querySelector('.p-requirements-generation'),
      title: (document.querySelector('.p-requirements-generation__title') || {}).textContent || '',
      cards: document.querySelectorAll('.p-requirements-req').length
    };
  })()`, 'requirements.html?sys=in-lead-nurturing&view=review&at=context.approved&u=1');

  assert.equal(result.beforeVerify, true);
  assert.equal(result.baseline, 'approved');
  assert.notEqual(result.requirements, 'locked');
  assert.equal(result.loader, true);
  assert.match(result.title, /Preparing requirements/i);
  assert.equal(result.cards, 0);
});

test('requirements review is one reading column with inline dependencies and ambiguities', () => {
  const [result] = smoke(9462, `(() => {
    const ctx = AIAE.ctx();
    const active = AIAE.requirementsModel.active(ctx.sys);
    const bar = document.querySelector('.c-gatebar');
    return {
      expected: active.length,
      cards: document.querySelectorAll('.p-requirements-req').length,
      outline: document.querySelectorAll('.p-requirements-outline').length,
      rail: document.querySelectorAll('.p-requirements-rail').length,
      openQuestionsPanel: document.body.textContent.includes('Open questions'),
      dependencies: document.querySelectorAll('.p-requirements-req__dependencies').length,
      ambiguities: document.querySelectorAll('.p-requirements-req__ambiguity').length,
      ambiguityReasons: document.querySelectorAll('.p-requirements-req__ambiguity-why').length,
      ambiguityImpacts: document.querySelectorAll('.p-requirements-req__ambiguity-impact').length,
      businessRules: document.querySelectorAll('.p-requirements-req__rule').length,
      businessReasons: document.querySelectorAll('.p-requirements-req__reason').length,
      nonFunctionalDetails: document.querySelectorAll('.p-requirements-list__item[data-kind="nfr"] .p-requirements-list__details').length,
      measureDetails: document.querySelectorAll('.p-requirements-list__item[data-kind="measure"] .p-requirements-list__details').length,
      assumptionDetails: document.querySelectorAll('.p-requirements-list__item[data-kind="assumption"] .p-requirements-list__details').length,
      supportingLabels: [...document.querySelectorAll('.p-requirements-list__details dt')].map(el => el.textContent.trim()),
      verificationLabels: [...document.querySelectorAll('.p-requirements-req__checklabel')].map(el => el.textContent.trim()),
      sectionExplanation: (document.querySelector('.p-requirements-section__explain') || {}).textContent || '',
      resolveActions: document.querySelectorAll('[data-action="req-resolve-ambiguity"]').length,
      gateDisplay: bar ? getComputedStyle(bar).display : 'missing',
      inlineDecision: !!document.querySelector('.p-requirements-document > .c-gatebar.c-gatebar--static'),
      stickyDecisions: document.querySelectorAll('.c-gatebar:not(.c-gatebar--static)').length,
      decisionLabels: bar ? [...bar.querySelectorAll('.c-btn__label')].map(label => label.textContent.trim()) : []
    };
  })()`, 'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1');

  assert.equal(result.cards, result.expected);
  assert.equal(result.outline, 0);
  assert.equal(result.rail, 0);
  assert.equal(result.openQuestionsPanel, false);
  assert.equal(result.dependencies, result.expected);
  assert.equal(result.ambiguities, 2);
  assert.equal(result.ambiguityReasons, 2);
  assert.equal(result.ambiguityImpacts, 2);
  assert.equal(result.businessRules, result.expected);
  assert.equal(result.businessReasons, result.expected);
  assert.ok(result.nonFunctionalDetails >= 4);
  assert.ok(result.measureDetails >= 3);
  assert.ok(result.assumptionDetails >= 3);
  assert.ok(['How verified', 'Target', 'Calculation', 'Impact if wrong', 'Confirmed by'].every(label => result.supportingLabels.includes(label)));
  assert.ok(result.verificationLabels.every(label => label === 'How this will be verified'));
  assert.match(result.sectionExplanation, /approved sources do not define one clear rule/i);
  assert.equal(result.resolveActions, 2);
  assert.notEqual(result.gateDisplay, 'none');
  assert.notEqual(result.gateDisplay, 'missing');
  assert.equal(result.inlineDecision, true);
  assert.equal(result.stickyDecisions, 0);
  assert.deepEqual(result.decisionLabels, ['Correct requirements', 'Approve & continue to test cases']);
});

test('requirement decisions remain visible and ambiguities move into the shared conversation', () => {
  const page = read('assets/js/pages/requirements.js');
  const assistant = read('assets/js/data/assistant.js');

  assert.match(page, /primaryLabel:\s*'Approve & continue to test cases'/);
  assert.match(page, /secondaryLabel:\s*'Correct requirements'/);
  assert.match(page, /'req-resolve-ambiguity'/);
  assert.match(page, /openAsk\(true\)/);
  assert.doesNotMatch(assistant, /Open questions in the side panel/);
});

test('requirements records the Business Owner sign-off and waits for the Technical Lead', () => {
  const [result] = smoke(9466, `(async () => {
    const ctx = AIAE.ctx();
    history.replaceState(null, '', 'requirements.html?sys=' + ctx.sys.id + '&view=review&u=1&returning=1&coach=0');
    AIAE.preview = false;
    ctx.sys.fixture = false;
    ctx.sys.gates.requirements.sample = false;
    AIAE.requirementsModel.markAllReviewed(ctx.sys, AIAE.content(ctx.sys, 'requirements'));
    AIAE.model.refreshGates(ctx.sys);
    ctx.rerender();
    await new Promise(resolve => setTimeout(resolve, 40));
    const approve = document.querySelector('[data-action="gate-approve"][data-gate="requirements"]');
    if (approve) approve.click();
    await new Promise(resolve => setTimeout(resolve, 80));
    const sys = AIAE.store.sys(ctx.sys.id);
    return {
      foundButton: !!approve,
      modal: !!document.querySelector('.c-modal'),
      gate: sys.gates.requirements.status,
      signoffs: Object.keys(sys.gates.requirements.signoffs || {}),
      prepareJob: ((sys.jobs || {})['data.prepare'] || {}).status || 'missing'
    };
  })()`, 'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1&returning=1&coach=0');

  assert.equal(result.foundButton, true);
  assert.equal(result.modal, false);
  assert.equal(result.gate, 'awaiting');
  assert.deepEqual(result.signoffs, ['businessOwner']);
  assert.notEqual(result.prepareJob, 'running');
});

test('Data opens after requirements approval and the test cases stay locked until the data design is approved', () => {
  const [result] = smoke(9467, `(() => ({
    text: document.body.textContent,
    testCases: AIAE.ctx().sys.gates.testCases.status,
    data: AIAE.ctx().sys.gates.data.status,
    hasCasesTab: [...document.querySelectorAll('.s-viewtabs a, .s-viewtabs button, [role="tab"]')].some(el => /Test cases/i.test(el.textContent))
  }))()`, 'data.html?sys=in-lead-nurturing&view=sources&at=requirements.approved&freeze=1&u=1&returning=1&coach=0');

  assert.doesNotMatch(result.text, /waiting for approved (requirements|test cases)/i);
  assert.notEqual(result.testCases, 'approved');
  assert.notEqual(result.data, 'approved');
  assert.equal(result.hasCasesTab, true);
});

test('an ambiguity is answered from the shared conversation and remains in its history', () => {
  const [result] = smoke(9463, `(async () => {
    AIAE.preview = false;
    const resolve = document.querySelector('[data-action="req-resolve-ambiguity"]');
    resolve.click();
    await new Promise(done => setTimeout(done, 120));
    const question = AIAE.content(AIAE.ctx().sys, 'requirements').questions[0].text;
    const drawer = document.querySelector('#s-ask');
    const option = drawer && drawer.querySelector('[data-action="shell-ask-chip"]');
    const openedWithQuestion = !!drawer && drawer.textContent.includes(question);
    if (option) option.click();
    await new Promise(done => setTimeout(done, 750));
    const ctx = AIAE.ctx();
    const answer = ctx.sys.requirements.questions[0];
    return {
      openedWithQuestion,
      hadOptions: !!option,
      status: answer.status,
      answer: answer.answerLabel,
      historyHasQuestion: AIAE.chat.stageMessages(ctx, 'requirements').some(message => message.text === question),
      openAmbiguities: AIAE.requirementsModel.counts(ctx.sys).open
    };
  })()`, 'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1');

  assert.equal(result.openedWithQuestion, true);
  assert.equal(result.hadOptions, true);
  assert.equal(result.status, 'answered');
  assert.ok(result.answer);
  assert.equal(result.historyHasQuestion, true);
  assert.equal(result.openAmbiguities, 1);
});

test('the mobile demo control does not cover the requirement decision footer', () => {
  const expression = `(() => {
    const pill = document.querySelector('.s-tour__pill');
    const mobileEntry = document.querySelector('.s-tour-mobile');
    const tour = pill.getBoundingClientRect();
    const decision = document.querySelector('.c-gatebar').getBoundingClientRect();
    return {
      overlaps: tour.bottom > decision.top && tour.top < decision.bottom,
      tourOpen: document.querySelector('.s-tour').dataset.open,
      pillDisplay: getComputedStyle(pill).display,
      mobileEntryDisplay: mobileEntry ? getComputedStyle(mobileEntry).display : 'missing',
      mobileEntryExpanded: mobileEntry ? mobileEntry.getAttribute('aria-expanded') : null,
      panelDisplay: getComputedStyle(document.querySelector('.s-tour__panel')).display
    };
  })()`;
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', '9464', '--width', '390', '--height', '844', '--wait', '900', '--eval', expression,
    'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&preview=1&freeze=1&demo=1&tour=27&u=1'
  ], { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const [result] = JSON.parse(run.stdout);
  assert.equal(result.eval.overlaps, false);
  assert.equal(result.eval.tourOpen, '1');
  assert.equal(result.eval.pillDisplay, 'none');
  assert.notEqual(result.eval.mobileEntryDisplay, 'none');
  assert.notEqual(result.eval.mobileEntryDisplay, 'missing');
  assert.equal(result.eval.mobileEntryExpanded, 'true');
  assert.notEqual(result.eval.panelDisplay, 'none');
});
