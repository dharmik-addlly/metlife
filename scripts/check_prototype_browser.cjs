// Browser checks for a saved prototype export. Uses an existing Playwright install.
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

let browser;
(async () => {
  const root = path.resolve(process.argv[2]);
  const bundle = JSON.parse(fs.readFileSync(path.join(root, 'prototype.json'), 'utf8'));
  browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  const external = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => { if (/^https?:/.test(request.url())) external.push(request.url()); });
  const opened = performance.now();
  await page.goto(pathToFileURL(path.join(root, 'index.html')).href);
  await page.frameLocator('#preview').locator('[data-preview-state="normal"]').first().waitFor();
  const previewOpenMs = Math.round(performance.now() - opened);
  const result = [];
  for (const screen of bundle.plan.screens) {
    await page.selectOption('#screens', screen.screen_id);
    let frame = page.frameLocator('#preview');
    await frame.locator('[data-preview-state="normal"]').first().waitFor();
    const texts = [];
    for (const state of ['normal', 'empty', 'loading', 'invalid', 'success', 'error', 'denied']) {
      await frame.locator(`[data-preview-state="${state}"]`).first().click();
      await page.waitForTimeout(100);
      texts.push(await frame.locator('body').evaluate(element => JSON.stringify({
        text: element.innerText,
        fields: [...element.querySelectorAll('input,select,textarea')].map(field => ({ value: field.value, disabled: field.disabled })),
      })));
    }
    await frame.locator('[data-preview-state="normal"]').first().click();
    await page.locator('#desktop').click();
    await page.waitForTimeout(250);
    await page.evaluate(() => scrollTo(0, 0));
    await page.screenshot({ path: path.join(root, `desktop-${screen.screen_id}.png`) });
    await page.locator('#mobile').click();
    await page.waitForTimeout(100);
    const mobileStates = [];
    for (const state of ['normal', 'empty', 'loading', 'invalid', 'success', 'error', 'denied']) {
      await frame.locator(`[data-preview-state="${state}"]`).first().click();
      mobileStates.push(await frame.locator('body').evaluate((_, state) => ({
        state, width: innerWidth, contentWidth: document.documentElement.scrollWidth,
      }), state));
    }
    const mobile = mobileStates.reduce((worst, item) => item.contentWidth > worst.contentWidth ? item : worst);
    await frame.locator('[data-preview-state="normal"]').first().click();
    await page.waitForTimeout(250);
    await page.evaluate(() => scrollTo(0, 0));
    await page.screenshot({ path: path.join(root, `mobile-${screen.screen_id}.png`) });
    await page.locator('#desktop').click();
    const targets = await frame.locator('[data-screen-target]:not(:disabled)').evaluateAll(
      elements => [...new Set(elements.filter(element => element.checkVisibility()).map(element => element.dataset.screenTarget))]
    );
    const navigationChecks = [];
    for (const target of targets) {
      await page.selectOption('#screens', screen.screen_id);
      await frame.locator(`[data-screen-target="${target}"]:not(:disabled)`).first().click();
      await page.waitForTimeout(100);
      navigationChecks.push({ target, passed: (await page.locator('#screens').inputValue()) === target });
    }
    const navigation = navigationChecks.some(check => !check.passed) ? 'failed' : targets.length ? 'passed' : 'no enabled cross-screen action';
    result.push({ screen_id: screen.screen_id, title: screen.title,
      distinct_states: new Set(texts).size, mobile, mobile_states: mobileStates,
      navigation, navigation_checks: navigationChecks });
  }
  const report = { screens: result, preview_open_ms: previewOpenMs, javascript_errors: errors, external_requests: external };
  fs.writeFileSync(path.join(root, 'browser-report.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  await browser.close();
  if (errors.length || external.length || result.some(s => s.distinct_states !== 7 || s.navigation === 'failed' || s.mobile.contentWidth > s.mobile.width + 2)) process.exitCode = 1;
})().catch(async error => { console.error(error); if (browser) await browser.close(); process.exitCode = 1; });
