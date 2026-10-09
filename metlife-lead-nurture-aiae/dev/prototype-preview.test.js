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
        overrides: { name: 'India Lead Nurturing System 2' }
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
