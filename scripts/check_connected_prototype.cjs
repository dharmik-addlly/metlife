// Audit a generated single-application HTML export without changing its saved data.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

(async () => {
  const root = path.resolve(process.argv[2]);
  const bundle = JSON.parse(fs.readFileSync(path.join(root, 'prototype.json'), 'utf8'));
  assert.ok(bundle.application || !bundle.plan.screens.length, 'Expected connected HTML or justified no-UI coverage');
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const report = { screens: [], javascript_errors: [], external_requests: [] };
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    page.on('pageerror', error => report.javascript_errors.push(error.message));
    page.on('request', request => {
      if (/^https?:/.test(request.url())) report.external_requests.push(request.url());
    });
    const opened = performance.now();
    await page.goto(pathToFileURL(path.join(root, 'index.html')).href);
    if (!bundle.plan.screens.length) {
      assert.equal(bundle.application, null);
      assert.ok(bundle.plan.coverage.every(c => c.disposition !== 'screens' && c.screen_ids.length === 0));
      assert.equal(await page.locator('[data-screen-id], iframe').count(), 0);
      assert.equal(await page.getByRole('heading', { name: 'No user interface required', exact: true }).count(), 1);
      assert.deepEqual(report.javascript_errors, []);
      assert.deepEqual(report.external_requests, []);
      report.status = 'passed'; report.headless = true;
      fs.writeFileSync(path.join(root, 'browser-report.json'), JSON.stringify(report, null, 2));
      console.log(JSON.stringify(report));
      return;
    }
    await page.waitForFunction(() => typeof window.prototypePreview?.currentScreen === 'function');
    report.preview_open_ms = Math.round(performance.now() - opened);
    report.nested_iframes = await page.locator('iframe').count();
    report.review_tools_hidden = await page.locator('[data-preview-tools]').evaluate(element => element.hidden);
    const navigate = id => page.evaluate(id => window.prototypePreview.navigate(id), id);
    const setState = state => page.evaluate(state => window.prototypePreview.setState(state), state);
    const states = ['normal', 'empty', 'loading', 'invalid', 'success', 'error', 'denied'];
    for (const screen of bundle.plan.screens) {
      await page.setViewportSize({ width: 1440, height: 1000 });
      await navigate(screen.screen_id);
      await setState('normal');
      const active = await page.evaluate(() => window.prototypePreview.currentScreen());
      const visible = await page.locator(`[data-screen-id="${screen.screen_id}"]`).isVisible();
      await page.locator('[data-preview-tools]').evaluate(element => element.hidden = false);
      const snapshots = [];
      for (const state of states) {
        await page.locator(`[data-preview-state="${state}"]`).first().click();
        await page.waitForTimeout(60);
        snapshots.push(await page.locator('body').evaluate(element => JSON.stringify({
          text: element.innerText,
          fields: [...element.querySelectorAll('input,select,textarea')].map(field => ({ value: field.value, disabled: field.disabled })),
        })));
      }
      await setState('normal');
      await page.locator('[data-preview-tools]').evaluate(element => element.hidden = true);
      await page.waitForTimeout(200);
      await page.evaluate(() => scrollTo(0, 0));
      await page.screenshot({ path: path.join(root, `desktop-${screen.screen_id}.png`) });
      const targets = await page.locator('[data-screen-target]:not(:disabled)').evaluateAll(elements => [...new Set(elements.filter(e => e.checkVisibility()).map(e => e.dataset.screenTarget))]);
      const navigation = [];
      for (const target of targets) {
        await navigate(screen.screen_id);
        const link = page.locator(`[data-screen-target="${target}"]:not(:disabled)`).filter({ visible: true }).first();
        if (await link.evaluate(element => element.type === 'submit')) {
          navigation.push({ target, passed: null, deferred: 'Submit gate needs fixture data; checked in requirement-specific audit' });
          continue;
        }
        await link.click();
        navigation.push({ target, passed: await page.evaluate(target => window.prototypePreview.currentScreen() === target, target) });
      }
      await navigate(screen.screen_id);
      await page.setViewportSize({ width: 390, height: 844 });
      const mobile = [];
      for (const state of states) {
        await setState(state);
        mobile.push(await page.evaluate(state => ({
          state, width: innerWidth, contentWidth: document.documentElement.scrollWidth,
          clippedControls: [...document.querySelectorAll('button,input,select,textarea,a')].filter(element => {
            if (!element.checkVisibility()) return false;
            const rect = element.getBoundingClientRect();
            if (rect.left >= -2 && rect.right <= innerWidth + 2) return false;
            for (let parent = element.parentElement; parent; parent = parent.parentElement) {
              const localScroller = parent.matches('nav,[role="tablist"]') || parent.firstElementChild?.tagName === 'TABLE';
              if (localScroller && ['auto', 'scroll'].includes(getComputedStyle(parent).overflowX)) return false;
            }
            return true;
          }).map(element => element.textContent?.trim().slice(0, 80) || element.id || element.tagName),
          compressedFields: [...document.querySelectorAll('select,textarea,input:not([type="checkbox"]):not([type="radio"]):not([type="range"]):not([type="color"]):not([type="hidden"])')]
            .filter(element => element.checkVisibility() && element.getBoundingClientRect().width < 64)
            .map(element => element.id || element.tagName),
        }), state));
      }
      await setState('normal');
      await page.waitForTimeout(250);
      await page.evaluate(() => scrollTo(0, 0));
      await page.screenshot({ path: path.join(root, `mobile-${screen.screen_id}.png`) });
      report.screens.push({ screen_id: screen.screen_id, title: screen.title, active: active === screen.screen_id && visible, distinct_states: new Set(snapshots).size, navigation, mobile });
    }
    await page.setViewportSize({ width: 1440, height: 1000 });
    report.draft_preservation = 'No editable text field in this application';
    for (const screen of bundle.plan.screens) {
      await navigate(screen.screen_id);
      await setState('normal');
      const input = page.locator(`[data-screen-id="${screen.screen_id}"] input:not(:disabled):not([readonly]):is([type="text"],[type="search"],:not([type])), [data-screen-id="${screen.screen_id}"] textarea:not(:disabled):not([readonly])`).filter({ visible: true }).first();
      if (!await input.count()) continue;
      await input.fill('Prototype draft check');
      await input.press('Tab');
      const other = bundle.plan.screens.find(item => item.screen_id !== screen.screen_id);
      if (other) await navigate(other.screen_id);
      await navigate(screen.screen_id);
      const navigationRetained = await input.inputValue() === 'Prototype draft check';
      await setState('denied');
      await setState('normal');
      report.draft_preservation = { screen_id: screen.screen_id, navigation: navigationRetained, after_denied: await input.inputValue() === 'Prototype draft check' };
      report.draft_preservation.probes = [];
      for (const state of states) {
        await setState(state); await setState('normal');
        report.draft_preservation.probes.push({ state, preserved: await input.inputValue() === 'Prototype draft check' });
      }
      break;
    }
    const failures = report.screens.filter(screen => !screen.active || screen.distinct_states !== 7 || screen.navigation.some(link => link.passed === false) || screen.mobile.some(state => state.contentWidth > state.width + 2 || state.clippedControls.length || state.compressedFields.length));
    if (report.draft_preservation.probes?.some(probe => !probe.preserved)) failures.push('Probe erased draft');
    report.status = failures.length || report.javascript_errors.length || report.external_requests.length || report.nested_iframes || !report.review_tools_hidden || (typeof report.draft_preservation === 'object' && (!report.draft_preservation.navigation || !report.draft_preservation.after_denied)) ? 'failed' : 'passed';
    fs.writeFileSync(path.join(root, 'browser-report.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report));
    assert.equal(report.status, 'passed');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
