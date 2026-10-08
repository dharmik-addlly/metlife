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
      sidebarSubsteps: document.querySelectorAll('.s-rail__sub').length,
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
  assert.equal(report.eval.sidebarSubsteps, 0);
  assert.equal(report.eval.historySearch, true);
  assert.equal(report.eval.epoch, false);
  assert.equal(report.eval.emptyDate, '');
  assert.equal(report.eval.invalidDate, '');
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
    assert.deepEqual(result.views, ['conversation', 'analysis', 'documents']);
    assert.equal(result.drawers, result.initial ? 1 : 0);
    assert.equal(result.conversationHeaders, 1);
  }
  assert.equal(results[0].initial, true);
  assert.equal(results[1].initial, false);
  assert.equal(results[1].composers, 1);
  assert.equal(results[1].workflowInherited, 'clarify-workflows');
  assert.equal(results[1].measuresInherited, 'clarify-goal');
  assert.equal(results[1].consent, 'pending');
  assert.equal(results[1].dormant, 'pending');
});
