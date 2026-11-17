/* The demo Context Package (tour step "The Context Package") is a proper reference version, not a "previous record" warning. */
const test = require('node:test'), assert = require('node:assert/strict'), { spawnSync } = require('node:child_process'), path = require('node:path');
function browser(pages, expression, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', '1440', '--height', '900', '--wait', '900', '--eval', expression, ...pages], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 24 * 1024 * 1024, timeout: 150000 });
  let rs; try { rs = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-2000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rs.filter(r => !r.ok)) + run.stderr);
  return rs.map(r => r.eval);
}
test('reference Context Package shows a proper cover and no previous-record warning for Japan and India', () => {
  const pages = [['jp-newsletter', 'ws-jp-digital-sales'], ['in-lead-nurturing', 'ws-in-digital-marketing']].flatMap(([sys, ws]) => ['context.documents', 'context.approved'].map(at => `context.html?sys=${sys}&ws=${ws}&view=package&at=${at}&preview=1&freeze=1&demo=1&u=1&coach=0&tourId=T20`));
  const rs = browser(pages, `({sys:AIAE.ctx().sys.id,text:document.querySelector('main').innerText,eyebrow:document.querySelector('.p-context-package-doc__eyebrow')?.textContent,buttons:document.querySelectorAll('.p-context-package-toolbar .c-btn').length,saved:(AIAE.ctx().sys.context.packageVersions||[]).length,overflow:document.documentElement.scrollWidth>innerWidth})`, 9820);
  rs.forEach(r => {
    assert.doesNotMatch(r.text, /Previous package record|provenance unknown|Previous approval record/i, JSON.stringify(r.eyebrow));
    assert.equal(r.eyebrow, 'Context Package · Reference version'); assert.ok(r.buttons >= 2); assert.equal(r.overflow, false);
  });
});
