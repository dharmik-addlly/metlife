const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('conversation history unifies old threads and answers without duplicate navigation', () => {
  const expression = `(() => {
    const ctx = AIAE.ctx();
    const sys = ctx.sys;
    sys.threads.context = [{id:'shared-1', role:'user', text:'Keep this answer', at:1000}];
    sys.threads['ask-context'] = [{id:'shared-1', role:'user', text:'Keep this answer', at:1000}, {id:'legacy-2', role:'assistant', text:'Legacy reply', at:1001}];
    sys.threads['design-prototype'] = [{id:'design-3', role:'user', text:'Simplify the prototype', at:2000}];
    const history = AIAE.chat.history(ctx);
    AIAE.chat.openHistory(ctx);
    return {
      duplicates: history.filter(m => m.id === 'shared-1').length,
      legacy: history.some(m => m.id === 'legacy-2'),
      design: history.some(m => m.id === 'design-3'),
      answers: history.some(m => m.source === 'clarification'),
      sidebarSubsteps: document.querySelectorAll('a.s-rail__sub[data-stage="context"]').length,
      conversationButtons: document.querySelectorAll('.s-sysheader [data-action="shell-toggle-ask"]').length,
      historySearch: !!document.querySelector('#conversation-search'),
      epoch: document.body.textContent.includes('1 Jan 1970'),
      emptyDate: AIAE.util.fmtDate(null),
      invalidDate: AIAE.util.fmtDate('bad date')
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9396', '--wait', '600', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=documents&at=context.approved&u=1'
  ], {cwd:path.resolve(__dirname, '..'), encoding:'utf8', maxBuffer:8*1024*1024});
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const report = JSON.parse(run.stdout)[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.duplicates, 1);
  assert.equal(report.eval.legacy, true);
  assert.equal(report.eval.design, true);
  assert.equal(report.eval.answers, true);
  assert.equal(report.eval.sidebarSubsteps, 2);
  assert.equal(report.eval.conversationButtons, 1);
  assert.equal(report.eval.historySearch, true);
  assert.equal(report.eval.epoch, false);
  assert.equal(report.eval.emptyDate, '');
  assert.equal(report.eval.invalidDate, '');
});

test('conversation history is a searchable thread list with transcript drill-in', () => {
  const expression = `(() => {
    const ctx = AIAE.ctx(), sys = ctx.sys, now = Date.now();
    sys.threads = {
      context: [
        {id:'ctx-1', role:'user', text:'Which source is current?', at:now - 10 * 60e3},
        {id:'ctx-2', role:'assistant', text:'The approved BRD is current.', at:now - 9 * 60e3}
      ],
      design: [
        {id:'des-1', role:'user', text:'Explain the consent service.', at:now - 2 * 864e5},
        {id:'des-2', role:'assistant', text:'It checks consent before each message.', at:now - 2 * 864e5 + 1000}
      ]
    };
    sys.context.clarifications = [];
    sys.context.questions = [];
    sys.requirements.questions = [];
    sys.changes = [];
    sys.conversationArchives = [{
      id:'arch-1', title:'Earlier requirements review', stage:'requirements',
      createdAt:now - 10 * 864e5, updatedAt:now - 10 * 864e5,
      messages:[{id:'req-1', role:'user', text:'What remains open?', at:now - 10 * 864e5}]
    }];
    const threads = AIAE.chat.conversations(ctx);
    AIAE.chat.openHistory(ctx);
    const sheet = document.querySelector('.c-sheet');
    const initial = {
      threads: sheet.querySelectorAll('.c-history-thread').length,
      messages: sheet.querySelectorAll('.c-msg').length,
      groups: Array.from(sheet.querySelectorAll('.c-history-group__title')).map(x => x.textContent.trim()),
      search: !!sheet.querySelector('#conversation-search'),
      stages: threads.map(x => x.stage),
      titles: threads.map(x => x.title),
      previews: Array.from(sheet.querySelectorAll('.c-history-thread__preview')).map(x => x.textContent.trim()),
      newConversation: !!sheet.querySelector('[data-action="history-new-conversation"]')
    };
    sheet.querySelector('.c-history-thread').click();
    const detail = {
      transcript: sheet.querySelectorAll('.c-history-detail .c-msg').length,
      back: !!sheet.querySelector('[data-history-back]'),
      title: sheet.querySelector('.c-history-detail__title')?.textContent.trim()
    };
    sheet.querySelector('[data-history-back]').click();
    const search = sheet.querySelector('#conversation-search');
    search.value = 'consent';
    search.dispatchEvent(new Event('input', {bubbles:true}));
    return {
      initial, detail,
      visibleAfterSearch: Array.from(sheet.querySelectorAll('.c-history-thread')).filter(x => !x.hidden).length
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9397', '--wait', '600', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=conversation&at=setup.created&u=1'
  ], {cwd:path.resolve(__dirname, '..'), encoding:'utf8', maxBuffer:8*1024*1024});
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[0].eval;
  assert.equal(result.initial.threads, 3);
  assert.equal(result.initial.messages, 0);
  assert.deepEqual(result.initial.groups, ['Today', 'Previous 7 days', 'Older']);
  assert.equal(result.initial.search, true);
  assert.deepEqual(result.initial.stages, ['context', 'design', 'requirements']);
  assert.equal(result.initial.titles[0], 'Which source is current?');
  assert.equal(result.initial.previews[1], 'It checks consent before each message.');
  assert.equal(result.initial.newConversation, true);
  assert.equal(result.detail.transcript, 2);
  assert.equal(result.detail.back, true);
  assert.equal(result.detail.title, 'Which source is current?');
  assert.equal(result.visibleAfterSearch, 1);
});

test('empty conversation history offers a direct start action', () => {
  const expression = `(() => {
    const ctx = AIAE.ctx(), sys = ctx.sys;
    sys.threads = {};
    sys.sessions = [];
    sys.conversationArchives = [];
    sys.context.clarifications = [];
    sys.context.questions = [];
    sys.requirements.questions = [];
    sys.changes = [];
    AIAE.chat.openHistory(ctx);
    const sheet = document.querySelector('.c-sheet');
    return {
      empty: sheet.querySelector('.c-history-empty')?.textContent.trim(),
      start: !!sheet.querySelector('[data-action="history-new-conversation"]'),
      filtersHidden: sheet.querySelector('.c-history-tools')?.hidden || false
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9398', '--wait', '600', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=conversation&at=setup.created&u=1'
  ], {cwd:path.resolve(__dirname, '..'), encoding:'utf8', maxBuffer:8*1024*1024});
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[0].eval;
  assert.match(result.empty, /No conversations yet/);
  assert.equal(result.start, true);
  assert.equal(result.filtersHidden, true);
});

test('initial questions and follow-ups share one route without repeating known topics', () => {
  const expression = `(() => {
    const ctx = AIAE.ctx(), sys = ctx.sys;
    const stage = AIAE.stages.find(s => s.key === 'context');
    const get = id => sys.context.questions.find(q => q.id === id);
    const initial = !!document.querySelector('[data-form="ctx-clarifications"]');
    AIAE.shell.openAsk(true);
    return {
      view: AIAE.ctx().view,
      views: stage.views.map(v => v.key),
      initial,
      workflowInherited: get('q3').inheritedFrom,
      measuresInherited: get('q12').inheritedFrom,
      consent: get('q4').status,
      dormant: get('q11').status,
      drawers: document.querySelectorAll('#s-ask').length,
      composers: document.querySelectorAll('.p-context-composer textarea').length,
      conversationHeaders: document.querySelectorAll('.s-sysheader [data-action="shell-toggle-ask"]').length
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9378', '--wait', '500', '--eval', expression,
    'context.html?sys=in-lead-nurturing&view=clarify&at=setup.created&u=1',
    'context.html?sys=in-lead-nurturing&view=questions&at=context.questions&u=1'
  ], {cwd:path.resolve(__dirname, '..'), encoding:'utf8', maxBuffer:8*1024*1024});
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const results = JSON.parse(run.stdout).map(r => r.eval);
  for (const result of results) {
    assert.equal(result.view, 'conversation');
    assert.deepEqual(result.views, ['conversation', 'analysis', 'package']);
    assert.equal(result.drawers, 1);
    assert.equal(result.conversationHeaders, 1);
  }
  assert.equal(results[0].initial, true);
  assert.equal(results[1].initial, false);
  assert.equal(results[1].composers, 0);
  assert.equal(results[1].workflowInherited, 'clarify-workflows');
  assert.equal(results[1].measuresInherited, 'clarify-goal');
  assert.equal(results[1].consent, 'pending');
  assert.equal(results[1].dormant, 'pending');
});
