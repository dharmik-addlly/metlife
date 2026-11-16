// Check local form events and network containment in a production preview export.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

(async () => {
  const file = path.resolve(process.argv[2]);
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const page = await browser.newPage();
    const requests = [];
    const policyMessages = [];
    page.on('request', request => {
      if (/^https?:/.test(request.url())) requests.push(request.url());
    });
    page.on('console', message => {
      if (message.text().includes('form-action')) policyMessages.push(message.text());
    });
    await page.setContent('<iframe id="production-preview" sandbox="allow-scripts allow-forms"></iframe>');
    await page.locator('#production-preview').evaluate((iframe, html) => iframe.srcdoc = html, fs.readFileSync(file, 'utf8'));
    const outer = page.frameLocator('#production-preview');
    await outer.locator('body').waitFor();
    const frame = await outer.locator('#preview').count() ? outer.frameLocator('#preview') : outer;
    await frame.locator('body').evaluate(body => {
      const form = document.createElement('form');
      form.id = 'containment-check';
      form.style.cssText = 'position:fixed;inset:0;z-index:99999;background:white';
      form.innerHTML = '<button type="submit">Check local form</button><output></output>';
      form.addEventListener('submit', event => {
        event.preventDefault();
        form.querySelector('output').textContent = 'Local handler ran';
      });
      body.append(form);
    });
    await frame.locator('#containment-check button').click();
    assert.equal(await frame.locator('#containment-check output').textContent(), 'Local handler ran');
    await frame.locator('#containment-check').evaluate(form => {
      form.action = 'https://example.invalid/prototype-containment-check';
      form.submit();
    });
    await page.waitForTimeout(150);
    assert.equal(requests.length, 0);
    assert.ok(policyMessages.length, 'CSP must reject the attempted network submission');
    const report = { sandbox: 'allow-scripts allow-forms', local_form_event: 'passed', network_submission: 'blocked_by_csp', external_requests: requests };
    fs.writeFileSync(path.join(path.dirname(file), 'form-containment-report.json'), JSON.stringify(report, null, 2));
    console.log(report);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
