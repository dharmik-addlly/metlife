/* Build "What changed": the read-only reference shows a real code diff (and a full-file view) with line numbers, additions and deletions,
 * and never recomputes the supplied priority score. Saved work keeps its guarded inspector. */
const test = require('node:test'), assert = require('node:assert/strict'), { spawnSync } = require('node:child_process'), path = require('node:path'), vm = require('node:vm'), fs = require('node:fs');
const app = { defineTourSteps(steps) { this.steps = steps; } };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/data/tour-steps.js'), 'utf8'), { window: { AIAE: app } });
function browser(pages, expression, width, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port), '--width', String(width), '--height', '900', '--wait', '900', '--eval', expression, ...pages], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 24 * 1024 * 1024, timeout: 200000 });
  let rs; try { rs = JSON.parse(run.stdout); } catch { assert.fail(run.stdout.slice(-2000) + run.stderr); }
  assert.equal(run.status, 0, JSON.stringify(rs.filter(r => !r.ok)) + run.stderr);
  return rs.map(r => r.eval);
}
const MARKETS = [['jp-newsletter', 'ws-jp-digital-sales'], ['in-lead-nurturing', 'ws-in-digital-marketing']];
const url = (sys, ws, extra = '') => `build.html?sys=${sys}&ws=${ws}&view=changes&at=build.review&preview=1&freeze=1&u=1&coach=0${extra}`;

test('the reference diff shows added, modified and deleted files with line-level additions and deletions', () => {
  const rs = browser(MARKETS.map(([s, w]) => url(s, w)), `(()=>{const ops=[...document.querySelectorAll('.b18-file small')].map(e=>e.textContent.split(' ·')[0]);const rows=[...document.querySelectorAll('.b18-diff tbody tr')];return {ops:[...new Set(ops)].sort(),files:document.querySelectorAll('.b18-file').length,add:rows.filter(r=>r.dataset.op==='add').length,del:rows.filter(r=>r.dataset.op==='del').length,nums:[...document.querySelectorAll('.b18-diff__no')].filter(e=>/^\\d+$/.test(e.textContent)).length,highlighted:document.querySelectorAll('.b18-diff .d-tok-k').length,mode:document.querySelector('.b18-code').dataset.codeMode,label:document.querySelector('.b18-codefoot').textContent,manifest:document.querySelectorAll('[data-tour="change-cards"] tbody tr').length}})()`, 1440, 9990);
  rs.forEach(r => { assert.deepEqual(r.ops, ['Added', 'Deleted', 'Modified']); assert.equal(r.files, 6); assert.equal(r.manifest, 6); assert.ok(r.add > 0 && r.del > 0 && r.nums > 0 && r.highlighted > 0, JSON.stringify(r)); assert.equal(r.mode, 'diff'); assert.match(r.label, /Illustrative code · read only · not applied to any repository/); });
});

test('the full-file view, split layout and every file open without console errors, and the deleted and added files render whole', () => {
  const files = ['src/consent/consent_check.py', 'src/contact/send_gate.py', 'src/audit/decision_log.py', 'src/contact/legacy_send.py', 'src/capture/dedupe.py', 'src/handoff/priority.py'];
  const pages = MARKETS.flatMap(([s, w]) => files.flatMap(f => [url(s, w, '&file=' + f), url(s, w, '&file=' + f + '&layout=split'), url(s, w, '&file=' + f + '&code=file')]));
  const rs = browser(pages, `(()=>{const c=document.querySelector('.b18-code'),rows=[...document.querySelectorAll('.b18-code__scroll tr')];return {file:AIAE.ctx().params.file,mode:c.dataset.codeMode,split:!!document.querySelector('.b18-diff--split'),rows:rows.length,add:document.querySelectorAll('.b18-code__scroll [data-op=add]').length,del:document.querySelectorAll('.b18-code__scroll [data-op=del]').length}})()`, 1440, 9991);
  rs.forEach((r, i) => { assert.ok(r.rows > 0, JSON.stringify(r)); if (/decision_log/.test(r.file) && r.mode === 'diff' && !r.split) assert.ok(r.add > 0 && r.del === 0); if (/legacy_send/.test(r.file) && r.mode === 'diff' && !r.split) assert.ok(r.del > 0 && r.add === 0); if (/\bcode=file/.test(pages[i])) assert.equal(r.mode, 'file'); if (/layout=split/.test(pages[i])) assert.equal(r.split, true); });
});

test('toggling Changes / Full file and Unified / Split works and keeps the selected file, application and read-only mode', () => {
  const rs = browser(MARKETS.map(([s, w]) => url(s, w, '&file=src/contact/send_gate.py')), `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms)),before=JSON.stringify(AIAE.store.get().systems),out={};document.querySelector('[data-action="build-candidate-view-mode"][data-value="split"]').click();await wait(400);out.split=!!document.querySelector('.b18-diff--split');document.querySelector('[data-action="build-candidate-view-mode"][data-value="file"]').click();await wait(400);out.file=document.querySelector('.b18-code').dataset.codeMode;out.params=AIAE.ctx().params;out.sys=AIAE.ctx().sys.id;out.preview=AIAE.preview;out.changes=document.querySelectorAll('[data-action="build-candidate-source"],[data-action="build-candidate-patch"],[data-action="build-candidate-review"]').length;out.unchanged=JSON.stringify(AIAE.store.get().systems)===before;return out})()`, 1440, 9992);
  rs.forEach((r, i) => { assert.equal(r.split, true); assert.equal(r.file, 'file'); assert.equal(r.params.file, 'src/contact/send_gate.py'); assert.equal(r.sys, MARKETS[i][0]); assert.equal(r.preview, true); assert.equal(r.changes, 0); assert.equal(r.unchanged, true); });
});

test('the sample code never recomputes or retrains the supplied priority score', () => {
  const [r] = browser([url('jp-newsletter', 'ws-jp-digital-sales')], `(()=>{const c=AIAE.buildModel.reference(AIAE.ctx().sys),all=Object.values(c.files).map(f=>(f.baseline.content||'')+'\\n'+(f.proposal.content||'')).join('\\n');const pr=c.files['src/handoff/priority.py'];return {text:all,priority:pr.proposal.content}})()`, 1440, 9993);
  assert.match(r.priority, /supplied_score/); assert.match(r.priority, /never recomputed/);
  assert.doesNotMatch(r.text, /apply_events|score_history|recalculat|train|fit\(|predict|model\.score/i);
});

test('the Build code tour step points at the visible, populated code diff for both markets', () => {
  const step = app.steps.find(s => s.id === 'T52C');
  assert.ok(step); assert.equal(step.highlight, 'code-editor'); assert.match(step.narration, /diff/i); assert.match(step.narration, /illustrative/i);
  const pages = MARKETS.map(([s, w]) => 'build.html?' + new URLSearchParams({ ...step.params, sys: s, ws: w, tourId: step.id, demo: '1', preview: '1', freeze: '1', u: '1', coach: '0' }));
  const rs = browser(pages, `(async()=>{const until=Date.now()+4000;while(Date.now()<until&&(!window.AIAE?.tour?.activeStep()||!document.querySelector('.s-tour-spot')||document.querySelector('.s-tour-spot').hidden))await new Promise(r=>setTimeout(r,30));const s=AIAE.tour.activeStep(),el=document.querySelector(s.highlight),r=el&&el.getBoundingClientRect(),hdr=[...document.querySelectorAll('.s-appbar,.s-sysheader,.s-viewtabs,.s-subhead')].reduce((m,e)=>{const b=e.getBoundingClientRect();return b.height&&b.top<innerHeight/2?Math.max(m,b.bottom):m},0);return {step:s.id,mode:document.querySelector('.b18-code')?.dataset.codeMode,visible:!!r&&r.height>60&&r.top>=hdr-1&&r.top<innerHeight-30,rows:document.querySelectorAll('.b18-diff tr').length,overflow:document.documentElement.scrollWidth>innerWidth}})()`, 1440, 9994);
  rs.forEach(r => { assert.equal(r.step, 'T52C'); assert.equal(r.visible, true, JSON.stringify(r)); assert.ok(r.rows > 0); assert.equal(r.mode, 'diff'); assert.equal(r.overflow, false); });
});

test('the code view fits tablet and mobile widths without horizontal page overflow', () => {
  for (const [w, port] of [[768, 9995], [390, 9996]]) {
    const rs = browser(MARKETS.flatMap(([s, x]) => [url(s, x, '&file=src/contact/send_gate.py'), url(s, x, '&file=src/contact/send_gate.py&layout=split'), url(s, x, '&file=src/contact/send_gate.py&code=file')]), `({overflow:document.documentElement.scrollWidth>innerWidth,panel:(()=>{const r=document.querySelector('.b18-inspector').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth})()})`, w, port);
    rs.forEach(r => { assert.equal(r.overflow, false, w + JSON.stringify(r)); assert.equal(r.panel, true); });
  }
});

test('the read-only code editor opens on the same files, shows markers and the sample review, and cannot edit or save', () => {
  const rs = browser(MARKETS.map(([s, w]) => url(s, w, '&file=src/consent/consent_check.py')), `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms)),$=s=>document.querySelector(s),before=JSON.stringify(AIAE.store.get().systems),out={};
    const opener=$('[data-action="build-candidate-editor-open"]');opener.focus();opener.click();await wait(500);const d=$('.d-ced');
    out.open=!!d;out.readOnly=d.querySelector('.d-ced__input').readOnly;out.title=d.querySelector('.c-overlay__title').textContent;out.badges=[...d.querySelectorAll('.d-ced__file .d-ced__badge')].map(b=>b.dataset.status).filter(Boolean).sort().join('');out.files=d.querySelectorAll('.d-ced__file').length;
    out.saveHidden=d.querySelector('.d-ced__save').hidden&&d.querySelector('.d-ced__revert').hidden;out.addMarks=d.querySelectorAll('.d-ced__gutter .is-add').length;out.rail=d.querySelector('.d-ced__checks').textContent;out.noAnalysis=!d.querySelector('[data-cedact]')&&!d.querySelector('.d-ced__findings *');
    const ta=d.querySelector('.d-ced__input'),text=ta.value;ta.focus();ta.dispatchEvent(new InputEvent('input',{data:'x',bubbles:true}));ta.dispatchEvent(new KeyboardEvent('keydown',{key:'a',bubbles:true}));out.unchangedText=ta.value===text;
    d.querySelector('.d-ced__file[data-path="src/contact/legacy_send.py"]').click();await wait(250);out.deleted=d.querySelectorAll('.d-ced__gutter .is-del').length>0&&/Deleted|deletion/.test(d.querySelector('.d-ced__checks').textContent);
    d.querySelector('.d-ced__file[data-path="src/audit/decision_log.py"]').click();await wait(250);out.added=d.querySelectorAll('.d-ced__gutter span').length===d.querySelectorAll('.d-ced__gutter .is-add').length;
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await wait(400);out.closedByEscape=!$('.d-ced');
    opener.click();await wait(400);$('.d-ced__back').click();await wait(400);out.closedByButton=!$('.d-ced');out.bodyUnlocked=!document.body.classList.contains('has-ced');
    out.unchanged=JSON.stringify(AIAE.store.get().systems)===before;out.sys=AIAE.ctx().sys.id;return out})()`, 1440, 9997);
  rs.forEach((r, i) => {
    assert.equal(r.open, true, JSON.stringify(r)); assert.equal(r.readOnly, true); assert.equal(r.title, 'Code editor · read only'); assert.equal(r.badges, 'ADMMMM'); assert.equal(r.files, 6);
    assert.equal(r.saveHidden, true); assert.ok(r.addMarks > 0); assert.match(r.rail, /Consent suppression/); assert.equal(r.noAnalysis, true); assert.equal(r.unchangedText, true);
    assert.equal(r.deleted, true); assert.equal(r.added, true); assert.equal(r.closedByEscape, true); assert.equal(r.closedByButton, true); assert.equal(r.bodyUnlocked, true); assert.equal(r.unchanged, true); assert.equal(r.sys, MARKETS[i][0]);
  });
});

test('the legacy editable editor still refuses to open in saved work, and the read-only editor fits narrow screens', () => {
  const [saved] = browser([url('jp-newsletter', 'ws-jp-digital-sales')], `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms));AIAE.preview=false;AIAE.widgets.codeEditor.open(AIAE.ctx(),{});await wait(300);return {opened:!!document.querySelector('.d-ced'),toast:document.body.textContent.includes('cannot write saved code')}})()`, 1440, 9998);
  assert.equal(saved.opened, false); assert.equal(saved.toast, true);
  for (const [w, port] of [[768, 9999], [390, 10000]]) {
    const rs = browser(MARKETS.map(([s, x]) => url(s, x, '&file=src/contact/send_gate.py')), `(async()=>{const wait=ms=>new Promise(r=>setTimeout(r,ms));document.querySelector('[data-action="build-candidate-editor-open"]').click();await wait(500);const d=document.querySelector('.d-ced'),r=d.getBoundingClientRect();return {overflow:document.documentElement.scrollWidth>innerWidth,fits:r.left>=0&&r.right<=innerWidth+1,code:d.querySelector('.d-ced__input').getBoundingClientRect().width>120,back:!!d.querySelector('.d-ced__back')}})()`, w, port);
    rs.forEach(r => { assert.equal(r.overflow, false, w + JSON.stringify(r)); assert.equal(r.fits, true); assert.equal(r.code, true); assert.equal(r.back, true); });
  }
});
