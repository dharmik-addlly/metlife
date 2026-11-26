const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('a completed prototype opens every screen for a newly created system', () => {
  const expression = `(() => {
    if (AIAE.ctx().pageKey === 'systems') {
      const id = 'lead-nurturing-system-2';
      const created = AIAE.model.createSystem({
        id,
        templateId: 'in-lead-nurturing',
        overrides: { name: 'India Lead Management System 2' }
      });
      return { created: created.id };
    }
    return {
      screen: AIAE.ctx().params.screen,
      title: document.querySelector('h1')?.textContent.trim(),
      changeAction: document.querySelectorAll('[data-action="proto-open-change"]').length,
      error: /This view didn't load/.test(document.body.textContent)
    };
  })()`;
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', '9490', '--fresh', '--wait', '700', '--eval', expression,
    'systems.html?u=1',
    'prototype.html?sys=lead-nurturing-system-2&v=1&screen=thanks&at=design.done'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 12 * 1024 * 1024 });

  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[1].eval;
  assert.equal(result.screen, 'thanks');
  assert.match(result.title, /Thank you/i);
  assert.equal(result.changeAction, 1);
  assert.equal(result.error, false);
});

// Verify rendered content as well as the tour target: an empty container can still be highlighted.
test('market-specific prototype links render populated content and a matching picker', () => {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', '9491', '--fresh', '--wait', '700', '--eval',
    `({market:AIAE.ctx().sys.market,picker:document.querySelector('#p-proto-screen-sel')?.value,fields:document.querySelectorAll('.pp-input').length,cards:document.querySelectorAll('.pp-tpl').length,approval:!!document.querySelector('[data-action="proto-approve-btn"]'),changeDisabled:document.querySelector('[data-action="proto-open-change"]')?.disabled})`,
    ...['jp-consult', 'in-lead-nurturing'].map(sys => 'prototype.html?sys=' + sys + '&v=3&screen=message-templates&at=design.done&preview=1&freeze=1')
  ], { cwd:path.resolve(__dirname, '..'), encoding:'utf8', maxBuffer:12 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const [jp, india] = JSON.parse(run.stdout).map(r => r.eval);
  assert.equal(jp.picker, 'signup');
  assert.ok(jp.fields >= 2);
  assert.equal(jp.cards, 0);
  assert.equal(india.picker, 'message-templates');
  assert.ok(india.cards > 0);
  for (const result of [jp, india]) {
    assert.equal(result.approval, false);
    assert.equal(result.changeDisabled, true);
  }
});
