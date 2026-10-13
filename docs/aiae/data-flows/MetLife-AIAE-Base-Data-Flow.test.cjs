const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('../india_prototype/node_modules/playwright-core');

const url = new URL('./MetLife-AIAE-Base-Data-Flow.html', `file://${path.resolve(__dirname)}/`).href;
let browser;

before(async () => {
  browser = await chromium.launch({ channel: 'chrome', headless: true });
});

after(async () => {
  await browser.close();
});

test('uses a compact side panel with simple input and output wording', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);

  const panel = page.locator('#flow-side-panel');
  assert.deepEqual(await panel.locator('.side-row > b').allTextContents(), ['Input', 'Output', 'Data fields']);
  assert.equal(await panel.locator('.side-row').nth(0).getAttribute('data-panel-section'), 'input');
  assert.equal(await panel.locator('.side-row').nth(1).getAttribute('data-panel-section'), 'output');
  assert.equal(await panel.locator('.side-row').nth(2).getAttribute('data-panel-section'), 'fields');

  const boxes = await panel.locator('.side-row').evaluateAll(rows => rows.map(row => {
    const rect = row.getBoundingClientRect();
    return { top: Math.round(rect.top), height: Math.round(rect.height) };
  }));
  assert.equal(boxes[0].top, boxes[1].top);
  assert.ok(boxes[0].height < 150);
  assert.ok(boxes[1].height < 150);
  assert.ok(boxes[2].top >= boxes[0].top + boxes[0].height - 1);

  assert.equal(await panel.locator('[data-panel-section="input"] p').innerText(), 'Your company email and sign-in.');
  assert.equal(await panel.locator('[data-panel-section="output"] p').innerText(), 'You are signed in and can continue.');
  assert.deepEqual(await panel.locator('.field-list li').allTextContents(), [
    'User', 'Sign-in session', 'Company sign-in', 'Sign-in result',
  ]);
  const fieldHeights = await panel.locator('.field-list li').evaluateAll(items =>
    items.map(item => Math.round(item.getBoundingClientRect().height))
  );
  assert.ok(fieldHeights.every(height => height <= 64), `Data field tiles are too tall: ${fieldHeights}`);
  await page.close();
});

test('keeps compact panel sections readable across every step and on mobile', async () => {
  for (const viewport of [{ width: 1440, height: 1000 }, { width: 390, height: 844 }]) {
    const page = await browser.newPage({ viewport });
    await page.goto(url);
    const failures = await page.evaluate(() => {
      const failures = [];
      for (let index = 0; index < window.aiaeBaseFlow.tour.length; index++) {
        window.aiaeBaseFlow.goToStep(index);
        const panel = document.querySelector('#flow-side-panel');
        if (panel.scrollWidth > panel.clientWidth + 2) failures.push(`Step ${index + 1}: panel overflow`);
        for (const row of panel.querySelectorAll('.side-row')) {
          if (row.scrollWidth > row.clientWidth + 2) failures.push(`Step ${index + 1}: row overflow`);
        }
      }
      return failures;
    });
    assert.deepEqual(failures, [], `${viewport.width}px viewport`);
    await page.close();
  }
});

test('uses the available desktop height and places navigation directly after the side-panel information', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  const layout = await page.evaluate(() => {
    const shell = document.querySelector('.guided-shell').getBoundingClientRect();
    const panel = document.querySelector('#flow-side-panel').getBoundingClientRect();
    const fields = document.querySelector('[data-panel-section="fields"]').getBoundingClientRect();
    const controls = document.querySelector('#flow-side-panel .guided-controls').getBoundingClientRect();
    const cards = [...document.querySelectorAll('#flow-workspace .work-card')].map(card => card.getBoundingClientRect().height);
    return {
      shellHeight: Math.round(shell.height),
      panelBottomGap: Math.round(shell.bottom - panel.bottom),
      controlBottomGap: Math.round(panel.bottom - controls.bottom),
      controlGap: Math.round(controls.top - fields.bottom),
      cardHeights: cards.map(Math.round),
    };
  });
  assert.ok(layout.shellHeight >= 610 && layout.shellHeight <= 670, `Shell height is not balanced: ${layout.shellHeight}px`);
  assert.ok(Math.abs(layout.panelBottomGap) <= 2, `Side panel ends ${layout.panelBottomGap}px before the shell`);
  assert.ok(Math.abs(layout.controlBottomGap) <= 2, `Controls end ${layout.controlBottomGap}px before the panel`);
  assert.ok(layout.controlGap <= 2, `Navigation gap is ${layout.controlGap}px`);
  assert.ok(layout.cardHeights.every(height => height < 150), `Oversized lower cards: ${layout.cardHeights}`);
  await page.close();
});

test('removes repeated input/output from the center flow and records ownership correctly', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  const flow = page.locator('#flow-workspace .work-flow');
  assert.deepEqual(await flow.locator('.work-flow-node > span').allTextContents(), ['Owner', 'Current activity', 'Next handoff']);
  assert.doesNotMatch(await flow.innerText(), /Provided to this step|Recorded result/i);
  assert.match(await page.locator('#flow-workspace .agent-preview').innerText(), /AIAE Platform records this step and its version/i);
  assert.doesNotMatch(await page.locator('#flow-workspace .agent-preview').innerText(), /User \+ Company Identity saves/i);
  await page.close();
});

test('provides visible controls for moving through the horizontal step rail', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  const rail = page.locator('#flow-rail');
  assert.equal(await page.locator('[data-rail-scroll="prev"]').count(), 1);
  assert.equal(await page.locator('[data-rail-scroll="next"]').count(), 1);
  assert.equal(await page.locator('[data-rail-scroll="prev"]').isDisabled(), true);
  assert.equal(await page.locator('[data-rail-scroll="next"]').isDisabled(), false);
  const clippedSteps = await rail.evaluate(element => {
    const railRect = element.getBoundingClientRect();
    return [...element.querySelectorAll('.rail-step')]
      .map((step, index) => {
        const rect = step.getBoundingClientRect();
        const visible = Math.max(0, Math.min(rect.right, railRect.right) - Math.max(rect.left, railRect.left));
        return { step: index + 1, visible: Math.round(visible), width: Math.round(rect.width) };
      })
      .filter(item => item.visible > 2 && item.visible < item.width - 2);
  });
  assert.deepEqual(clippedSteps, [], `Partially visible rail steps: ${JSON.stringify(clippedSteps)}`);
  const before = await rail.evaluate(element => element.scrollLeft);
  await page.locator('[data-rail-scroll="next"]').click();
  await page.waitForTimeout(300);
  const after = await rail.evaluate(element => element.scrollLeft);
  assert.ok(after > before, `Rail did not move: ${before} -> ${after}`);
  assert.equal(await page.locator('[data-rail-scroll="prev"]').isDisabled(), false);
  await page.close();
});

test('covers data protection, traceability, correction paths and the final production record', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);

  const traceLifecycle = await page.evaluate(() => {
    const missing = [];
    const unexpected = [];
    for (let index = 0; index < window.aiaeBaseFlow.tour.length; index++) {
      window.aiaeBaseFlow.goToStep(index);
      const fields = [...document.querySelectorAll('.field-list li')].map(item => item.textContent.trim());
      if (index < 2 && fields.includes('Journey trace ID')) unexpected.push(index + 1);
      if (index >= 2 && !fields.includes('Journey trace ID')) missing.push(index + 1);
    }
    return { missing, unexpected };
  });
  assert.deepEqual(traceLifecycle.unexpected, [], `Trace starts before work is selected: ${traceLifecycle.unexpected}`);
  assert.deepEqual(traceLifecycle.missing, [], `Delivery steps without traceability: ${traceLifecycle.missing}`);

  await page.evaluate(() => window.aiaeBaseFlow.goToStep(16));
  const protectionFields = await page.locator('.field-list li').allTextContents();
  for (const field of ['Data classification', 'Permitted use', 'Storage region', 'Masking rule', 'Retention rule', 'Deletion rule']) {
    assert.ok(protectionFields.includes(field), `Missing data protection field: ${field}`);
  }

  await page.evaluate(() => window.aiaeBaseFlow.goToStep(33));
  assert.match(await page.locator('#flow-workspace .recovery-note').innerText(), /return.*correction.*rerun/i);

  await page.evaluate(() => window.aiaeBaseFlow.goToStep(42));
  const handoverFields = await page.locator('.field-list li').allTextContents();
  for (const field of ['Deployment status', 'Live version', 'Health check', 'Rollback status', 'Monitoring connection ID']) {
    assert.ok(handoverFields.includes(field), `Missing final production field: ${field}`);
  }
  assert.match(await page.locator('[data-panel-section="output"] p').innerText(), /live version.*health check.*operations ownership/i);

  await page.close();
});
