const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--wait', '400', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 12 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('Context Package keeps context evidence in one document without duplicating later stages', () => {
  const [result] = browser(`(() => {
    const ctx = AIAE.ctx(), doc = document.querySelector('.p-context-package-doc');
    const names = ctx.sys.context.sources.map(s=>s.name);
    return {documents:document.querySelectorAll('.p-context-package-doc').length,
      sections:document.querySelectorAll('.p-context-package-section').length,
      toc:document.querySelectorAll('.p-context-package-toc__label').length,
      files:names.length, allSourcesShown:names.every(name=>doc.textContent.includes(name)),
      legacyTopics:document.querySelectorAll('details.p-context-topic,.p-context-fact,.p-context-gavebar').length,
      body:doc.textContent};
  })()`, ['context.html?sys=in-lead-nurturing&view=package&at=context.documents&u=1'], 9420);
  assert.equal(result.documents, 1);
  assert.equal(result.sections, 4);
  assert.equal(result.toc, 4);
  assert.ok(result.files > 0);
  assert.equal(result.allSourcesShown, true);
  assert.equal(result.legacyTopics, 0);
  assert.doesNotMatch(result.body, /Requirements draft|Data mapping draft/);
});

test('Understanding is a detailed readable summary before the Context Package', () => {
  const [result] = browser(`(() => ({
    title:document.querySelector('h1')?.textContent.trim(),
    paragraphs:document.querySelectorAll('.p-context-understanding p').length,
    packageDocs:document.querySelectorAll('.p-context-package-doc').length,
    actions:Array.from(document.querySelectorAll('.p-context-understanding footer .c-btn')).map(x=>x.textContent.trim()),
    body:document.querySelector('main').textContent
  }))()`, ['context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&u=1'], 9424);
  assert.equal(result.title, 'Understanding');
  assert.ok(result.paragraphs >= 4);
  assert.equal(result.packageDocs, 0);
  assert.deepEqual(result.actions, ['Request changes', 'Create Context Package']);
  assert.doesNotMatch(result.body, /Answer remaining questions/);
  assert.doesNotMatch(result.body, /Requirements draft|Data mapping draft/);
});

test('India requirements have distinct rules, current sources and explicit safe outcomes', () => {
  const [result] = browser(`(() => {
    const A = AIAE, ctx = A.ctx(), c = A.content(ctx.sys,'requirements');
    return {rules:c.items.map(r=>({id:r.id,title:r.title,statement:r.statement,acceptance:r.acceptance})),
      supporting:c.nonFunctional.map(r=>({id:r.id,verification:r.verification,status:r.status})),
      questionSources:c.questions.flatMap(q=>q.cites.map(s=>s.docId)),
      marketBadges:document.querySelector('.p-requirements-req__meta').textContent,
      heading:document.querySelector('h1').textContent};
  })()`, ['requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1'], 9421);
  assert.equal(new Set(result.rules.map(r=>r.id)).size, result.rules.length);
  assert.deepEqual(result.supporting.map(r=>r.id), ['NFR-01', 'NFR-02', 'NFR-03', 'NFR-04']);
  assert.ok(result.supporting.every(r=>r.verification && r.status));
  assert.ok(result.questionSources.every(id=>id.startsWith('doc-inl-')));
  const branch = result.rules.find(r=>r.id==='REQ-08');
  assert.match(branch.acceptance, /consent/i);
  assert.match(branch.acceptance, /no message/i);
  const language = result.rules.find(r=>r.id==='REQ-06');
  assert.match(language.acceptance, /missing|unavailable/i);
  assert.match(language.acceptance, /held|blocked/i);
  assert.doesNotMatch(result.marketBadges, /India.*Pilot/);
  assert.equal(result.heading, 'Review requirements');
});

test('Resolved source conflicts are not repeatedly presented as unanswered', () => {
  const [result] = browser(`(() => {
    const A = AIAE, ctx = A.ctx(), c = A.content(ctx.sys,'context');
    const q = c.questions.find(q=>q.type==='conflict');
    const answer = ctx.sys.context.questions.find(r=>r.id===q.id);
    const summary = document.querySelector('.p-context-understanding')?.textContent || '';
    return {answerStatus:answer && answer.status,conflicts:document.querySelectorAll('.p-context-conflict').length,summary};
  })()`, ['context.html?sys=in-lead-nurturing&view=analysis&at=context.answered&u=1'], 9422);
  assert.equal(result.answerStatus, 'answered');
  assert.equal(result.conflicts, 0);
  assert.doesNotMatch(result.summary, /unresolved conflict/i);
  assert.ok(result.summary.trim().length > 200);
});

test('Clarification questions have a separate shared Conversation without losing form answers', () => {
  const [result] = browser(`(() => {
    const heading = document.querySelector('h1').textContent;
    const input = document.querySelector('[data-form="ctx-clarifications"] input[type="checkbox"], [data-form="ctx-clarifications"] input[type="radio"]');
    input.click();
    const name = input.name, value = input.value;
    const header = document.querySelector('.s-sysheader');
    const button = header.querySelector('[data-action="shell-toggle-ask"]');
    if (button) button.click();
    const open = !!document.querySelector('#s-ask');
    const composers = document.querySelectorAll('textarea[data-composer]').length;
    const search = !!document.querySelector('#s-ask [data-action="conversation-history"]');
    AIAE.shell.openAsk(false);
    const retained = [...document.querySelectorAll('[data-form="ctx-clarifications"] input')].some(el=>el.name===name && el.value===value && el.checked);
    return {heading,button:button?.textContent.trim(),open,composers,search,retained};
  })()`, ['context.html?sys=in-lead-nurturing&view=conversation&at=setup.created&u=1'], 9423);
  assert.equal(result.heading, 'Clarification questions');
  assert.equal(result.button, 'Conversation');
  assert.equal(result.open, true);
  assert.equal(result.composers, 1);
  assert.equal(result.search, true);
  assert.equal(result.retained, true);
});

test('Conversation replies use the same stage data as Understanding', () => {
  const results = browser(`(() => {
    const A = AIAE, ctx=A.ctx();
    return {greeting:A.chat.greeting(ctx,'context'),reply:A.chat.reply(ctx,'context','What did you find in my files?').text,
      statements:A.content(ctx.sys,'context').topics.reduce((n,t)=>n+t.facts.length,0)};
  })()`, ['context.html?sys=in-lead-nurturing&view=conversation&at=setup.created&u=1', 'context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&u=1'], 9425);
  assert.doesNotMatch(results[0].greeting, /reading.*now|verified/i);
  assert.doesNotMatch(results[0].reply, /I read|41 facts/);
  assert.match(results[1].reply, new RegExp(results[1].statements+' statements'));
});
