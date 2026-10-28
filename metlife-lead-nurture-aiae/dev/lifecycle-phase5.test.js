const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--width', String(width), '--wait', '700', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 12 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    assert.equal(report.eval?.evalError, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}
const ANY = 'context.html?sys=in-lead-nurturing&view=conversation&at=context.questions&u=1';

test('every suggestion names what AIAE noticed and the read-only sources it came from', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.monitoring, sys = A.ctx().sys;
    const libs = ['jp-newsletter', 'jp-consult', 'in-common', 'in-senior-dormant'];
    const recs = [];
    libs.forEach(ref => ((A.registry.content[ref] || {}).monitor || {}).suggestions && recs.push(...A.registry.content[ref].monitor.suggestions));
    const ids = M.connectionCatalog(sys).map(x => x.id);
    return { signals: Object.keys(M.SIGNALS), n: recs.length, all: recs.every(x => M.SIGNALS[x.signal] && x.sources && x.sources.length && x.sources.every(s => ['database','logs','metrics','campaign','sales'].includes(s))),
      labels: Object.values(M.SIGNALS).map(x => x.label), rows: M.evidenceSources(sys, { sources: ['database', 'campaign'] }).map(x => x.id), catalog: ids };
  })()`, [ANY], 9711);
  assert.deepEqual(r.signals, ['journey', 'drift', 'performance']);
  assert.deepEqual(r.labels, ['Journey issue', 'Drift from the approved rules', 'Performance opportunity']);
  assert.ok(r.n >= 4);
  assert.equal(r.all, true);
  assert.deepEqual(r.rows.sort(), ['campaign', 'database']);
});

test('monitoring says the evidence is read-only, and the suggestion card shows signal, evidence, sources, impact and the affected requirements', () => {
  const [overview, card] = browser(`(() => ({
    note: document.querySelector('.p-operations-readonly')?.textContent.replace(/\\s+/g, ' ') || '',
    card: document.querySelector('.p-operations-recbody')?.textContent.replace(/\\s+/g, ' ') || '',
    sources: document.querySelectorAll('.p-operations-sources li').length,
    readOnlyTags: [...document.querySelectorAll('.p-operations-sources .c-tag')].filter(t => /Read-only/.test(t.textContent)).length
  }))()`, [
    'operations.html?sys=in-lead-nurturing&view=overview&at=acceptance.approved&u=1&coach=0',
    'operations.html?sys=in-lead-nurturing&view=health&at=acceptance.approved&rec=REC-01&u=1&coach=0'
  ], 9712);
  assert.match(overview.note, /read-only access/);
  assert.match(overview.note, /cannot change them/);
  assert.match(card.card, /Supporting evidence/);
  assert.match(card.card, /Where the evidence comes from/);
  assert.match(card.card, /Expected impact/);
  assert.match(card.card, /Requirements affected/);
  assert.match(card.card, /Journey issue|Performance opportunity|Drift/);
  assert.ok(card.sources >= 1);
  assert.equal(card.readOnlyTags, card.sources);
});

test('an approved suggestion returns as a new requirement linked to it, numbered after the existing ones', () => {
  const [r] = browser(`(() => {
    const A = AIAE, M = A.model, CK = A.changeKit;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const scoped = M.build(spine, 'change.scope'), approved = M.build(spine, 'change.building');
    const existing = A.content(scoped, 'requirements').items.map(i => i.id);
    const q = CK.linkedRequirements(scoped)[0], a = CK.linkedRequirements(approved)[0];
    const num = id => Number(id.replace('REQ-', ''));
    return { existing: existing.length, id: q.requirement.id, unique: existing.indexOf(q.requirement.id) === -1, next: num(q.requirement.id) === Math.max.apply(null, existing.map(num)) + 1,
      status: q.requirement.status, approvedStatus: a.requirement.status, origin: q.requirement.origin, affects: q.requirement.affects, statement: q.requirement.statement.length > 20, acceptance: /monitoring/.test(q.requirement.acceptance),
      change: q.change.id, version: q.change.workingVersion, baseVersion: q.change.baseVersion };
  })()`, [ANY], 9713);
  assert.ok(r.existing >= 8);
  assert.equal(r.unique, true);
  assert.equal(r.next, true);
  assert.equal(r.status, 'proposed');
  assert.equal(r.approvedStatus, 'approved');
  assert.equal(r.origin.type, 'monitoring');
  assert.match(r.origin.rec, /^REC-/);
  assert.ok(r.affects.length >= 1);
  assert.equal(r.statement, true);
  assert.equal(r.acceptance, true);
  assert.equal(r.change, 'CHG-01');
  assert.ok(r.version > r.baseVersion);
});

test('starting a change from a suggestion goes back to Requirements, where the new requirement waits for its scope', () => {
  const [r] = browser(`(() => {
    const A = AIAE, sys = JSON.parse(JSON.stringify(A.ctx().sys));
    let went = null;
    const ctx = { sys, user: { id: 'p-priya' }, nav: { go: (page, params) => { went = { page, params }; } }, store: { commit(label, fn) { fn({ systems: { [sys.id]: sys } }); } } };
    A.registry.pages.operations.actions['ops-start-change'](ctx, { getAttribute: () => 'REC-01' });
    return { went, requirement: sys.changes[0] && sys.changes[0].requirement && sys.changes[0].requirement.id, rec: sys.monitor.suggestions.filter(s => s.id === 'REC-01')[0] };
  })()`, ['operations.html?sys=in-lead-nurturing&view=health&at=acceptance.approved&u=1&coach=0'], 9714);
  assert.equal(r.went.page, 'requirements');
  assert.equal(r.went.params.view, 'review');
  assert.equal(r.went.params.change, 'CHG-01');
  assert.match(r.requirement, /^REQ-\d+$/);
  assert.equal(r.rec.status, 'in-change');
});

test('Requirements and the change scope both show the linked requirement', () => {
  const results = browser(`(() => {
    const q = document.querySelector('.p-requirements-fromrec .p-requirements-req--linked');
    const link = q && q.querySelector('a.c-btn');
    return {
      page: AIAE.nav.page(),
      linked: document.querySelectorAll('.p-requirements-req--linked').length,
      from: q ? q.dataset.from : null, status: q ? q.querySelector('.c-status, .c-chip, .c-badge')?.textContent.trim() : null,
      cta: link ? link.textContent.trim() : null, href: link ? link.getAttribute('href') : null,
      changeCard: !!document.querySelector('[data-tour="change-requirement"]'),
      changeText: document.querySelector('[data-tour="change-requirement"]')?.textContent.replace(/\\s+/g, ' ') || '',
      cards: document.querySelectorAll('.p-requirements-cards > .p-requirements-req').length
    };
  })()`, [
    'requirements.html?sys=in-lead-nurturing&view=review&at=change.scope&u=1&coach=0',
    'requirements.html?sys=in-lead-nurturing&view=review&at=change.building&u=1&coach=0',
    'change.html?sys=in-lead-nurturing&view=scope&at=change.scope&u=1&coach=0',
    'requirements.html?sys=in-lead-nurturing&view=review&at=acceptance.approved&u=1&coach=0'
  ], 9715);
  const [proposed, approved, change, none] = results;
  assert.equal(proposed.linked, 1);
  assert.match(proposed.from, /^REC-/);
  assert.match(proposed.cta, /Agree the scope with AIAE/);
  assert.match(proposed.href, /change\.html.*view=scope/);
  assert.equal(approved.linked, 1);
  assert.match(approved.cta, /Open the change/);
  assert.equal(change.changeCard, true);
  assert.match(change.changeText, /New requirement/);
  assert.match(change.changeText, /From REC-/);
  assert.equal(none.linked, 0);
  assert.ok(none.cards >= 8);
});

test('a change has no human code review: its PR and CI checks decide, as in the first delivery', () => {
  const [r] = browser(`(() => {
    const text = document.querySelector('main')?.textContent.replace(/\\s+/g, ' ') || '';
    const A = AIAE, M = A.model;
    const sys = M.build(M.spineFor(A.ctx().sys), 'change.ready');
    return { text, send: document.querySelectorAll('[data-action="chg-send-code"],[data-action="chg-approve-code"]').length, code: sys.changes[0].reviews.code,
      done: A.registry.pages.change && true };
  })()`, ['change.html?sys=in-lead-nurturing&view=build-test&at=change.ready&u=1&coach=0'], 9716);
  assert.match(r.text, /PR and CI checks passed automatically/);
  assert.doesNotMatch(r.text, /code review required|Send for code review|Approve code review/);
  assert.equal(r.send, 0);
  assert.equal(r.code, 'approved');
});
