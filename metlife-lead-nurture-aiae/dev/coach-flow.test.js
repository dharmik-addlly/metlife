'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('first-time systems guide advances through visible tips and finishes', () => {
  const expression = `(() => {
    AIAE.ui.coach.show('systems', { force: true });
    const read = () => ({
      count: document.querySelector('.c-coach__count')?.textContent.trim() || null,
      title: document.querySelector('.c-coach__title')?.textContent.trim() || null,
      action: document.querySelector('.c-coach__foot [data-action="coach-next"]')?.textContent.trim() || null
    });
    const first = read();
    document.querySelector('.c-coach [data-action="coach-next"]').click();
    const second = read();
    document.querySelector('.c-coach [data-action="coach-next"]').click();
    return { first, second, finished: !document.querySelector('.c-coach'), seen: AIAE.ui.coach.isSeen('systems') };
  })()`;
  const result = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', '9477', '--fresh', '--wait', '1200', '--eval', expression,
    'systems.html?firstrun=1&u=1'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 4 * 1024 * 1024 });
  assert.equal(result.status, 0, result.stdout + result.stderr);
  const observed = JSON.parse(result.stdout)[0].eval;
  assert.deepEqual(observed.first, { count: '1 of 2', title: 'Your lead-management systems', action: 'Next' });
  assert.deepEqual(observed.second, { count: '2 of 2', title: 'Help when you need it', action: 'Done' });
  assert.equal(observed.finished, true);
  assert.equal(observed.seen, true);
});
