// Review the Planning UI with explicit API fixtures; persistence is tested by backend integration tests.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
let browser;
(async () => {
  const root = path.resolve(process.argv[2]);
  const url = process.argv[3] || 'http://127.0.0.1:5186';
  const bundle = JSON.parse(fs.readFileSync(path.join(root, 'implementation_plan.json'), 'utf8'));
  const project = '10000000-0000-4000-8000-000000000001';
  const artifact = '20000000-0000-4000-8000-000000000001';
  const conversation = '30000000-0000-4000-8000-000000000001';
  const commands = [], errors = [];
  browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  page.on('pageerror', error => errors.push(error.message));
  await page.route('http://127.0.0.1:8000/api/v1/**', async route => {
    const request = route.request(), pathname = new URL(request.url()).pathname;
    const headers = { 'access-control-allow-origin': '*', 'access-control-allow-methods': 'GET,POST', 'access-control-allow-headers': '*' };
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    let body;
    if (request.method() === 'POST') {
      commands.push(request.postDataJSON());
      assert.ok(request.headers()['idempotency-key']);
      if (commands.length === 1) assert.equal(commands[0].action, 'start_planning');
      else {
        assert.equal(commands.at(-1).artifact_id, artifact);
        assert.equal(commands.at(-1).action, 'decide_planning');
      }
      body = { id: 'fixture-run' };
    } else if (pathname.includes('/agent-runs/')) body = { status: commands.length === 3 ? 'completed' : 'waiting_human' };
    else if (pathname.endsWith('/implementation-plans')) body = commands.length ? [{ artifact_id: artifact, conversation_id: conversation, revision: 1,
      current_stage: commands.length === 3 ? 'solution_design' : 'planning',
      approvals: ['business_owner', 'technical_owner'].map((role, i) => ({ role, status: commands.length > i + 1 ? 'approved' : 'pending' })) }] : [];
    else body = bundle;
    await route.fulfill({ status: 200, contentType: 'application/json', headers, body: JSON.stringify(body) });
  });
  await page.goto(`${url}/systems/${project}/planning`);
  await page.getByRole('button', { name: 'Generate implementation plan', exact: true }).click();
  await page.getByText(`${bundle.plan.tasks.length} tasks · ${bundle.plan.coverage.length} requirements · Version 1`, { exact: true }).waitFor();
  const coverage = bundle.plan.coverage.find(c => c.task_ids.length > 1);
  assert.ok(coverage, 'Fixture must demonstrate multiple tasks per requirement');
  await page.locator('summary').filter({ hasText: coverage.requirement_id }).click();
  assert.equal(await page.locator('details[open] article').count(), coverage.task_ids.length);
  for (const id of coverage.task_ids) {
    const task = bundle.plan.tasks.find(t => t.task_id === id);
    await page.getByRole('heading', { name: `${id} · ${task.title}`, exact: true }).waitFor();
  }
  await page.screenshot({ path: path.join(root, 'planning-workspace-desktop.png'), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Mobile horizontal overflow');
  await page.screenshot({ path: path.join(root, 'planning-workspace-mobile.png'), fullPage: true });
  const approve = page.getByRole('button', { name: "Record my role's approval", exact: true });
  await approve.click();
  await page.getByText('business owner: approved', { exact: true }).waitFor();
  assert.equal(await page.getByRole('link', { name: 'Continue to Prototype', exact: true }).count(), 0);
  await approve.click();
  const next = page.getByRole('link', { name: 'Continue to Prototype', exact: true });
  await next.waitFor();
  assert.equal(await next.getAttribute('href'), `/systems/${project}/prototype`);
  await page.reload();
  await next.waitFor();
  assert.equal(commands.length, 3);
  assert.deepEqual(errors, []);
  const report = { status: 'passed', mode: 'Mock API with real Gemini task plan; backend persistence tested separately',
    checks: ['Generate task plan', 'Multiple tasks for one requirement', 'Desktop and mobile without overflow', 'Exact-artifact decisions', 'Both role approvals gate Prototype', 'Approval survives reload'], javascript_errors: errors };
  fs.writeFileSync(path.join(root, 'planning-workspace-browser-report.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report));
  await browser.close();
})().catch(async error => { console.error(error); if (browser) await browser.close(); process.exitCode = 1; });
