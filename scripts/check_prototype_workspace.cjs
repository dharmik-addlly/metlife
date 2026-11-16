// Exercise the connected React page with explicit API fixtures and the real saved HTML.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

let browser;
(async () => {
  const root = path.resolve(process.argv[2]);
  const url = process.argv[3] || 'http://127.0.0.1:5181';
  const bundle = JSON.parse(fs.readFileSync(path.join(root, 'prototype.json'), 'utf8'));
  const preview = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const project = '10000000-0000-4000-8000-000000000001';
  const artifact = '20000000-0000-4000-8000-000000000001';
  const conversation = '30000000-0000-4000-8000-000000000001';
  const commands = [];
  const errors = [];
  browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  page.on('pageerror', error => errors.push(error.message));
  await page.route('http://127.0.0.1:8000/api/v1/**', async route => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    let body;
    let contentType = 'application/json';
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-methods': 'GET,POST', 'access-control-allow-headers': '*' } });
    if (request.method() === 'POST') {
      commands.push(request.postDataJSON());
      assert.equal(commands.at(-1).artifact_id, artifact);
      assert.ok(request.headers()['idempotency-key']);
      body = { id: 'fixture-run' };
    } else if (pathname.includes('/agent-runs/')) {
      body = { status: commands.length === 2 ? 'completed' : 'waiting_human', current_message: 'Fixture review recorded' };
    } else if (pathname.endsWith('/prototypes')) {
      body = [{ artifact_id: artifact, conversation_id: conversation, revision: 1,
        current_stage: commands.length === 2 ? 'build' : 'solution_design',
        approvals: ['business_owner', 'technical_owner'].map((role, index) => ({ role, status: commands.length > index ? 'approved' : 'pending' })) }];
    } else if (pathname.endsWith('/preview')) { body = preview; contentType = 'text/html'; }
    else body = bundle;
    await route.fulfill({ status: 200, contentType, body: typeof body === 'string' ? body : JSON.stringify(body), headers: { 'access-control-allow-origin': '*' } });
  });
  await page.goto(`${url}/systems/${project}/prototype`);
  await page.getByText(`${bundle.plan.screens.length} screens · ${bundle.plan.coverage.length} requirements accounted for · Version 1`, { exact: true }).waitFor();
  assert.equal(await page.locator('iframe[title="Clickable prototype preview"]').getAttribute('sandbox'), 'allow-scripts allow-forms');
  const approve = page.getByRole('button', { name: "Record my role's approval", exact: true });
  await approve.click();
  await page.getByText('business owner: approved', { exact: true }).waitFor();
  await approve.click();
  await page.getByText('Approved — ready for Build.', { exact: true }).waitFor();
  await page.reload();
  await page.getByText('Approved — ready for Build.', { exact: true }).waitFor();
  await page.screenshot({ path: path.join(root, 'workspace-review.png'), fullPage: true });
  assert.equal(commands.length, 2);
  assert.deepEqual(errors, []);
  const report = { status: 'passed', mode: 'Mock API fixtures with real generated bundle; backend persistence tested separately', checks: ['Connected UUID route', 'Saved screen inventory', 'Sandboxed preview', 'Exact-artifact review commands', 'Both role decisions', 'Approval survives reload'], javascript_errors: errors };
  fs.writeFileSync(path.join(root, 'workspace-browser-report.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report));
  await browser.close();
})().catch(async error => { console.error(error); if (browser) await browser.close(); process.exitCode = 1; });
