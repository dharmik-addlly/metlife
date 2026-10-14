const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../india_prototype/node_modules/playwright-core');

const root = __dirname;
const htmlUrl = new URL(
  './MetLife-AIAE-Technical-Data-Architecture.html',
  `file://${path.resolve(root)}/`,
).href;
const outputDirectory = path.join(root, 'visuals');

const views = [
  { key: 'data-flow', tab: 'dfd', fit: '[data-dfd-fit]' },
  { key: 'agent-flow', tab: 'agents', fit: '[data-agent-fit]' },
  { key: 'er-diagram', tab: 'erd', fit: '[data-erd-fit]' },
  { key: 'processing-flow', tab: 'processing', fit: '[data-process-fit]' },
  { key: 'storage-outputs', tab: 'storage' },
];

(async () => {
  fs.mkdirSync(outputDirectory, { recursive: true });
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({
    viewport: { width: 1920, height: 1200 },
    deviceScaleFactor: 2,
  });
  await page.goto(htmlUrl);

  for (const view of views) {
    await page.locator(`[data-view="${view.tab}"]`).click();
    if (view.fit) await page.locator(view.fit).click();
    await page.waitForTimeout(100);
    await page.locator('.architecture-shell').screenshot({
      path: path.join(outputDirectory, `${view.key}.png`),
      animations: 'disabled',
    });
  }

  await browser.close();
  process.stdout.write(`${views.length} views captured in ${outputDirectory}\n`);
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
