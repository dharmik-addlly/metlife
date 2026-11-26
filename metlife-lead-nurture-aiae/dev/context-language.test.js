const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

test('business summaries preserve contact limits, missing evidence, source files and reviewer answers', () => {
  const expression = `(() => {
    const A = AIAE, K = A.contextKit, s = A.ctx().sys;
    const sources = JSON.stringify(s.context.sources), documents = JSON.stringify(A.registry.documents);
    const brief = K.understandingDocument(s, A.content(s, 'context'));
    const section = id => brief.sections.find(item => item.id === id);
    const consent = section('consent').items.map(item => item.text).join(' ');
    const steps = section('journeys').steps.map(item => item.text).join(' ');
    const pack = K.packageDraft(s, A.content(s, 'context'));
    const area = id => pack.areas.find(item => item.key === id).text;
    const answers = ['Ready after an advisor request', 'Two days between later messages', 'Renewal | request for more cover', 'Marketing and Compliance reviewers', 'Increase consultations by 20%', 'Approved permission register'];
    s.context.clarifications.forEach((q,i) => { q.status = 'answered'; q.answer = q.answerLabel = answers[i]; q.freeText = true; });
    const updated = K.understandingDocument(s, A.content(s, 'context'));
    const answerText = JSON.stringify(updated);
    const source = s.context.sources.find(item => item.docId === 'doc-jp-consent');
    source.status = 'quarantined';
    const held = K.understandingDocument(s, A.content(s, 'context'));
    source.status = 'read';
    return {
      permission: consent.includes('OPT_IN = 1') && consent.includes('Do not send if permission is missing or withdrawn'),
      proposedHours: consent.includes('9 pm and 8 am JST') && consent.includes('Compliance still needs to confirm'),
      limits: steps.includes('three follow-up emails') && steps.includes('one day after sign-up') && steps.includes('180 days') && steps.includes('80'),
      noMarketingAssumption: steps.includes('does not by itself give permission for marketing emails'),
      missingConnection: JSON.stringify(section('handoff')).includes('does not currently receive updates from Salesforce'),
      conflictRetained: brief.decisions.some(item => item.id === 'document-conflict'),
      detailedJourney: area('lead-journey').includes('three follow-up emails'),
      noRepeatedJourney: !area('workflows').includes('three follow-up emails'),
      separateRules: !area('rules').includes('OPT_IN = 1') && area('controls').includes('OPT_IN = 1'),
      filesLinked: section('consent').sources.some(item => item.name === 'JP_Consent_Contact_Rules.pdf'),
      originalSources: sources === JSON.stringify(s.context.sources) && documents === JSON.stringify(A.registry.documents),
      answersPreserved: answers.every(answer => answerText.includes(answer)),
      heldExcluded: held.sections.find(item => item.id === 'consent').items.length === 0
    };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', '9781', '--wait', '650', '--eval', expression,
    'context.html?sys=jp-newsletter&view=analysis&at=context.ready&u=1&coach=0'],
    { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const report = JSON.parse(run.stdout)[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval.evalError, undefined, JSON.stringify(report.eval));
  for (const [key, value] of Object.entries(report.eval)) assert.equal(value, true, key);
});
