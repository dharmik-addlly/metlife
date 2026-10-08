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

test('Understanding counts the displayed findings and keeps source files compact', () => {
  const [result] = browser(`(() => {
    const ctx = AIAE.ctx(), files = document.querySelector('.p-context-gavebar');
    return {stats:document.querySelector('.p-context-stats').textContent,
      findings:document.querySelectorAll('.p-context-fact').length,
      files:ctx.sys.context.sources.length, filesLabel:files.querySelector('summary')?.textContent,
      expandedFiles:files.open, redundantLabels:document.querySelectorAll('.p-context-source-linked').length,
      topics:document.querySelectorAll('details.p-context-topic').length};
  })()`, ['context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&u=1'], 9420);
  assert.match(result.stats, new RegExp(result.findings + '\\s+statements'));
  assert.doesNotMatch(result.stats, /41\s+facts/);
  assert.match(result.filesLabel, new RegExp(String(result.files)));
  assert.equal(result.expandedFiles, false);
  assert.equal(result.redundantLabels, 0);
  assert.ok(result.topics > 0);
});

test('India requirements have distinct rules, current sources and explicit safe outcomes', () => {
  const [result] = browser(`(() => {
    const A = AIAE, ctx = A.ctx(), c = A.content(ctx.sys,'requirements');
    return {rules:c.items.map(r=>({id:r.id,title:r.title,statement:r.statement,acceptance:r.acceptance})),
      supporting:c.nonFunctional.map(r=>r.id),
      draftRows:A.content(ctx.sys,'context').package.find(d=>d.kind==='requirements-draft').sections[0].table.rows,
      questionSources:c.questions.flatMap(q=>q.cites.map(s=>s.docId)),
      marketBadges:document.querySelector('.p-requirements-req__meta').textContent,
      heading:document.querySelector('h1').textContent};
  })()`, ['requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1'], 9421);
  assert.equal(new Set(result.rules.map(r=>r.id)).size, result.rules.length);
  assert.equal(result.supporting.includes('NFR-03'), false);
  assert.equal(result.supporting.includes('NFR-04'), false);
  assert.ok(result.questionSources.every(id=>id.startsWith('doc-inl-')));
  const branch = result.rules.find(r=>r.id==='REQ-08');
  assert.match(branch.acceptance, /consent/i);
  assert.match(branch.acceptance, /no message/i);
  const language = result.rules.find(r=>r.id==='REQ-06');
  assert.match(language.acceptance, /missing|unavailable/i);
  assert.match(language.acceptance, /held|blocked/i);
  assert.doesNotMatch(result.marketBadges, /India.*Pilot/);
  assert.equal(result.heading, 'Review requirements');
  assert.deepEqual(result.draftRows, result.rules.map(r=>[r.id,r.title,r.acceptance]));
});

test('Resolved source conflicts are not repeatedly presented as unanswered', () => {
  const [result] = browser(`(() => {
    const A = AIAE, ctx = A.ctx(), c = A.content(ctx.sys,'context');
    const q = c.questions.find(q=>q.type==='conflict');
    const answer = ctx.sys.context.questions.find(r=>r.id===q.id);
    return {answer:answer.status,conflicts:document.querySelectorAll('.p-context-conflict').length,stats:document.querySelector('.p-context-stats').textContent};
  })()`, ['context.html?sys=in-lead-nurturing&view=analysis&at=context.answered&u=1'], 9422);
  assert.equal(result.answer, 'answered');
  assert.equal(result.conflicts, 0);
  assert.doesNotMatch(result.stats, /1\s+conflict/);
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
