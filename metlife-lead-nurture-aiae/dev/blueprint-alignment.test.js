const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const read = (name) => fs.readFileSync(path.join(root, name), 'utf8');
const jsFiles = fs.readdirSync(path.join(root, 'assets/js'), { recursive: true })
  .filter((name) => String(name).endsWith('.js'))
  .map((name) => path.join('assets/js', String(name)));
const allJs = () => jsFiles.map(read).join('\n');

test('approval requests remain pending for the named human', () => {
  const model = read('assets/js/model.js');
  const requestBody = model.slice(model.indexOf('function requestApproval'), model.indexOf('function requestChanges'));
  assert.doesNotMatch(requestBody, /AIAE\.jobs\.start/);
  assert.doesNotMatch(requestBody, /simulat(?:e|ed)/i);
  assert.match(requestBody, /status = 'awaiting'/);
});

test('change governance exposes every required decision', () => {
  const page = read('assets/js/pages/change.js');
  for (const label of ['Scope & requirements', 'Design & plan', 'Build & automated tests', 'PR & code review', 'Technical UAT', 'Business UAT', 'Release approval']) {
    assert.match(page, new RegExp(label.replace(/[&]/g, '\\&')));
  }
  assert.match(page, /Only affected reviews repeat/);
  assert.match(page, /linked to Version/);
});

test('regional scope and repository choices are fixed', () => {
  const signIn = read('assets/js/pages/index.js');
  const shell = read('assets/js/shell.js');
  const approvals = read('assets/js/pages/approvals.js');
  const workspaces = read('assets/js/data/workspaces.js');
  const create = read('assets/js/pages/new-system.js');
  const workspace = read('assets/js/pages/workspace.js');
  const system = read('assets/js/pages/system.js');
  assert.doesNotMatch(shell, /Switch workspace/);
  assert.doesNotMatch(shell + approvals, /switch-workspace/);
  assert.match(shell, /Region fixed by your sign-in/);
  assert.doesNotMatch(signIn, /Japan · POC|India · Pilot/);
  assert.doesNotMatch(shell, /Times are shown in Japan \(JST\) or India \(IST\) time/);
  assert.match(workspaces, /name: 'India · Lead Nurturing', shortName: 'Lead Nurturing', department: 'Lead Nurturing'/);
  assert.doesNotMatch(workspaces, /name: 'India · Digital Marketing'/);
  for (const source of [create, workspace, system]) assert.doesNotMatch(source, /GitHub Enterprise/);
  assert.doesNotMatch(create, /lead-nurturing-shared|digital-sales-web/);
  assert.doesNotMatch(workspace, /Invite people|added to an SSO group/);
  assert.match(workspace, /Microsoft Entra ID/);
});

test('every application page cache-busts the shared loader', () => {
  const pages = fs.readdirSync(root).filter((name) => name.endsWith('.html'));
  for (const page of pages) {
    const source = read(page);
    assert.match(source, /<script src="assets\/js\/load\.js\?v=[^"]+"><\/script>/, page);
  }
});

test('monitoring reports observed evidence without invented certainty', () => {
  const opsPage = read('assets/js/pages/operations.js');
  const opsData = read('assets/js/data/ops.js');
  assert.doesNotMatch(opsPage, /All guardrails on/);
  assert.doesNotMatch(opsPage, /statusChip\('healthy'\)/);
  assert.doesNotMatch(opsPage, /confidenceLevel/);
  assert.doesNotMatch(opsData, /confidenceLevel|high confidence|medium confidence/i);
  assert.match(opsPage, /Unknown|Stale|Not configured/);
});

test('pilot content is explicitly provisional and avoids service guarantees', () => {
  const india = read('assets/js/data/india.js');
  assert.match(india, /confirm in discovery/i);
  assert.match(india, /proposed/i);
  assert.doesNotMatch(india, /call centre calls instead/i);
  assert.doesNotMatch(india, /advisor will call you within 30 minutes/i);
  assert.doesNotMatch(india, /call-back happens within 30 minutes/i);
});

test('build uses approved capacity and evidence-led cleanup', () => {
  const buildData = read('assets/js/data/build.js');
  const buildPage = read('assets/js/pages/build.js');
  assert.doesNotMatch(buildData, /expiresDays|expires_in_days/);
  assert.doesNotMatch(buildPage, /expires in .* days/i);
  assert.match(buildPage + buildData, /approved existing capacity/i);
  assert.match(buildPage + buildData, /removed after evidence/i);
});

test('prototype content does not claim approvals or a built-in calculator', () => {
  const prototype = read('assets/js/data/prototype-screens.js');
  assert.doesNotMatch(prototype, /status: 'Approved'/);
  assert.doesNotMatch(prototype, /title: 'Premium calculator'/);
  assert.match(prototype, /external/i);
  assert.match(prototype, /approval required/i);
});

test('UI avoids fixed generation promises and notification promises', () => {
  const source = allJs();
  assert.doesNotMatch(source, /Takes about (?:a|one|two|\d+) minute/i);
  assert.doesNotMatch(source, /You'll get a notification|You’ll get a notification|email notification|Notified by email/i);
});
