const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('each input section accepts multiple documents and includes reports and supporting notes', () => {
  const expression = `(async () => {
    const A = window.AIAE;
    const sections = [...document.querySelectorAll('[data-document-section]')];
    const labels = sections.map(section => section.querySelector('h3')?.textContent.trim());
    const inputs = sections.map(section => section.querySelector('input[data-wz-file]'));
    if (sections.length !== 5) return { labels, allMultiple: false, workflows: [], other: [] };
    function upload(section, files) {
      const input = document.querySelector('[data-document-section="' + section + '"] input[data-wz-file]');
      const transfer = new DataTransfer();
      files.forEach(file => transfer.items.add(file));
      input.files = transfer.files;
      input.dispatchEvent(new Event('change', { bubbles: true }));
    }
    upload('workflows', [new File(['Journey A'], 'journey-a.txt'), new File(['Journey B'], 'journey-b.txt')]);
    upload('other', [new File(['Extra A'], 'extra-a.txt'), new File(['Extra B'], 'extra-b.txt')]);
    const until = Date.now() + 5000;
    while (Object.values(A.store.get().session.wizard.docs).some(doc => ['uploading', 'checking'].includes(doc.status))) {
      if (Date.now() > until) throw Error('File processing timed out');
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    const docs = Object.values(A.store.get().session.wizard.docs);
    return {
      labels,
      allMultiple: inputs.length === 5 && inputs.every(input => input && input.multiple),
      workflows: docs.filter(doc => doc.section === 'workflows').map(doc => doc.name).sort(),
      other: docs.filter(doc => doc.section === 'other').map(doc => doc.name).sort()
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--acknowledge-setup', '--port', '9343', '--wait', '700', '--eval', expression,
    'new-system.html?step=start&u=1'],
  { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const result = JSON.parse(run.stdout)[0].eval;
  assert.deepEqual(result.labels, ['Business requirements', 'Customer journeys & messages', 'Data & business rules', 'Reports & supporting notes', 'Other documents']);
  assert.equal(result.allMultiple, true);
  assert.deepEqual(result.workflows, ['journey-a.txt', 'journey-b.txt']);
  assert.deepEqual(result.other, ['extra-a.txt', 'extra-b.txt']);
});
