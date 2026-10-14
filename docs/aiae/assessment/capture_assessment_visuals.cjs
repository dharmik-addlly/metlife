const { chromium } = require('../india_prototype/node_modules/playwright-core');
const path = require('path');

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  });
  const page = await browser.newPage({ viewport: { width: 1700, height: 1000 }, deviceScaleFactor: 4 });
  const html = 'file://' + path.resolve(__dirname, 'assessment-visuals.html');
  await page.goto(html, { waitUntil: 'load' });
  const targets = [
    ['#document-header', 'document-header.png'],
    ['#progress', 'capability-current-progress.png'],
    ['#overlap', 'pmli-japan-aiae-overlap.png'],
    ['#overlap-portrait', 'pmli-japan-aiae-overlap-portrait.png'],
    ['#reuse-detail', 'japan-to-india-reuse.png'],
    ['#reuse-detail-portrait', 'japan-to-india-reuse-portrait.png'],
    ['#ownership', 'operating-model-ownership.png'],
    ['#acceptance', 'pilot-acceptance-path.png'],
  ];
  for (const [selector, name] of targets) {
    await page.locator(selector).screenshot({ path: path.resolve(__dirname, 'assets', name) });
  }
  await browser.close();
})();
