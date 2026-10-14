const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const assert = require('node:assert/strict');

const htmlPath = path.join(__dirname, 'MetLife-AIAE-India-Capability-Fitment-Pilot-Readiness.html');

function source() {
  return fs.readFileSync(htmlPath, 'utf8');
}

test('assessment provides the complete stakeholder decision structure', () => {
  const html = source();
  for (const heading of [
    'Executive decision view',
    'Capability coverage and current progress',
    'India fitment and reuse',
    'Dependencies and responsibilities',
    'Pilot acceptance',
    'Actions and decisions',
    'Evidence used'
  ]) {
    assert.match(html, new RegExp(heading, 'i'), `missing section: ${heading}`);
  }
});

test('assessment states the evidence boundary and India scope clearly', () => {
  const html = source();
  assert.match(html, /Demonstrated with sample data/i);
  assert.match(html, /not evidence of production integration/i);
  assert.match(html, /PSF/i);
  assert.match(html, /BRV/i);
  assert.match(html, /eCommerce[^<]{0,100}out of scope/i);
  assert.match(html, /Do not authorize a live pilot yet/i);
});

test('assessment uses simple maturity and readiness language', () => {
  const html = source();
  for (const level of ['Concept', 'Documented', 'Demonstrated', 'Pilot-ready', 'Production-ready']) {
    assert.match(html, new RegExp(`>${level}<`, 'i'), `missing maturity level: ${level}`);
  }
  for (const status of ['Complete', 'In progress', 'Not started', 'Owner confirmation required']) {
    assert.match(html, new RegExp(status, 'i'), `missing status language: ${status}`);
  }
});

test('assessment contains traceable evidence and avoids invented completion', () => {
  const html = source();
  assert.match(html, /144 of 145/i);
  assert.match(html, /18-page/i);
  assert.match(html, /52-step/i);
  assert.match(html, /Technical Data Architecture/i);
  assert.doesNotMatch(html, /India pilot is approved/i);
  assert.doesNotMatch(html, /production integrations are complete/i);
});

test('assessment reports each requested current activity directly', () => {
  const html = source();
  assert.match(html, /Current activity status/i);
  for (const activity of [
    'Prototype development',
    'India discovery',
    'Questionnaire review',
    'Gap assessment',
    'India architecture mapping'
  ]) {
    assert.match(html, new RegExp(activity, 'i'), `missing activity: ${activity}`);
  }
});

test('assessment is printable, responsive and has an embedded MetLife logo', () => {
  const html = source();
  assert.match(html, /data:image\/png;base64,/i);
  assert.match(html, /@media print/i);
  assert.match(html, /@media \(max-width:/i);
  assert.match(html, /<table/g);
});
