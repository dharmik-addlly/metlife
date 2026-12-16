const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('multiple intake documents survive adding, removing, samples and system creation', () => {
  const expression = `(async () => {
    const A = window.AIAE;
    const input = document.querySelector('input[data-wz-file]');
    if (!input.multiple) return { multiple: false };
    const ownerInput = document.querySelector('input[name=systemOwner]');
    const owner = ownerInput.value;
    const expectedOwner = A.ctx().user.name;
    const ownerList = document.getElementById(ownerInput.getAttribute('list'));
    const ownerChoices = [...ownerList.options].map(o => o.value);
    ownerInput.value = 'Meera Kapoor';
    ownerInput.dispatchEvent(new Event('change', { bubbles: true }));
    A.store.commit('Existing draft', state => {
      state.session.wizard.docs.brd = { status: 'ready', name: 'existing.pdf', bytes: 10 };
    });
    A.rerender();
    function select(files) {
      const transfer = new DataTransfer();
      files.forEach(f => transfer.items.add(f));
      const el = document.querySelector('input[data-wz-file]');
      el.files = transfer.files;
      el.dispatchEvent(new Event('change', { bubbles: true }));
    }
    async function ready() {
      const until = Date.now() + 5000;
      while (Object.values(A.store.get().session.wizard.docs).some(d => ['uploading', 'checking'].includes(d.status))) {
        if (Date.now() > until) throw Error('File processing timed out');
        await new Promise(r => setTimeout(r, 50));
      }
      A.rerender();
    }
    select([new File(['First workflow'], 'notes.txt'), new File(['Second workflow'], 'notes.txt')]);
    A.runAction('wz-next', { dataset: { step: 'start' } });
    const pendingBlocked = new URL(location.href).searchParams.get('step') === 'start';
    await ready();
    const uploaded = Object.entries(A.store.get().session.wizard.docs).filter(([id]) => id !== 'brd');
    const bothTexts = uploaded.map(([,d]) => d.text).sort();
    A.runAction('wz-clear', { dataset: { item: uploaded[0][0] } });
    select([new File(['More detail'], 'additional.txt')]);
    await ready();
    const previewId = Object.keys(A.store.get().session.wizard.docs).find(id => A.store.get().session.wizard.docs[id].name === 'additional.txt');
    A.runAction('wz-preview', { dataset: { item: previewId } });
    const previewWorks = document.body.textContent.includes('More detail');
    A.runAction('wz-samples', { dataset: {} });
    const countOnce = Object.keys(A.store.get().session.wizard.docs).length;
    A.runAction('wz-samples', { dataset: {} });
    const docs = A.store.get().session.wizard.docs;
    const samplesIdempotent = Object.keys(docs).length === countOnce;
    const existingPreserved = docs.brd.name === 'existing.pdf';
    const before = Object.keys(A.store.get().systems);
    A.runAction('wz-finish', { dataset: { later: '1' } });
    A.jobs.stopTimers();
    const sys = Object.values(A.store.get().systems).find(s => !before.includes(s.id));
    return { multiple: true, owner, expectedOwner, ownerChoices, pendingBlocked, bothTexts, previewWorks,
      samplesIdempotent, existingPreserved, count: sys.intake.docs.length,
      sources: sys.context.sources.map(s => s.name), creatorSaved: sys.createdBy === A.ctx().session.userId,
      ownerSaved: sys.ownerName === 'Meera Kapoor' && !sys.ownerId };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--acknowledge-setup', '--port', '9339', '--wait', '700', '--eval', expression,
    'new-system.html?step=start&u=1'],
    { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[0].eval;
  assert.equal(result.multiple, true, JSON.stringify(result));
  assert.equal(result.owner, result.expectedOwner);
  assert.ok(result.ownerChoices.includes('Priya Sharma'));
  assert.ok(result.ownerChoices.includes('Arjun Mehta'));
  assert.equal(result.pendingBlocked, true);
  assert.deepEqual(result.bothTexts, ['First workflow', 'Second workflow']);
  assert.equal(result.previewWorks, true);
  assert.equal(result.samplesIdempotent, true);
  assert.equal(result.existingPreserved, true);
  assert.equal(result.count, 9);
  assert.equal(result.sources.length, 9);
  for (const name of ['existing.pdf', 'notes.txt', 'additional.txt']) assert.ok(result.sources.includes(name));
  assert.equal(result.creatorSaved, true);
  assert.equal(result.ownerSaved, true);
});
