// Compare every retained page with its source in screen and print layouts.
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const out = path.resolve(__dirname, '..');
const root = path.resolve(__dirname, '../../../../..');
const {chromium} = require(path.join(root, 'docs/aiae/india_prototype/node_modules/playwright-core'));
const name = 'AIAE_Master_Sign_Off';
const reportPath = path.join(out, name + '_Validation.json');

function snapshot() {
  return [...document.querySelectorAll('main#document > section.page')].map(page => {
    const bounds = page.getBoundingClientRect();
    const content = page.querySelector('.content');
    const elements = [content, ...content.querySelectorAll('*')];
    const rects = elements.map(el => {
      const rect = el.getBoundingClientRect();
      const css = getComputedStyle(el);
      const visible = rect.width || rect.height;
      return [el.tagName, visible ? rect.x - bounds.x : 0, visible ? rect.y - bounds.y : 0, rect.width, rect.height,
        css.fontSize, css.lineHeight, css.fontFamily, css.color, css.backgroundColor,
        css.display, css.gridTemplateColumns, css.padding, css.margin];
    });
    return {id: page.id, original: page.dataset.sourceId, source: page.dataset.source,
      width: bounds.width, height: bounds.height, rects};
  });
}

(async () => {
  const report = JSON.parse(fs.readFileSync(reportPath));
  const browser = await chromium.launch({headless: true,
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
  const validation = {layoutDifferences: [], errors: [], checks: {}};
  const screenshots = '/tmp/aiae-master-signoff-review';
  fs.mkdirSync(screenshots, {recursive: true});
  try {
    const master = await browser.newPage({viewport: {width: 1280, height: 1280}});
    master.on('pageerror', error => validation.errors.push(error.message));
    await master.goto(pathToFileURL(path.join(out, name + '.html')).href);
    await master.evaluate(() => document.fonts.ready);
    validation.checks = await master.evaluate(() => {
      const ids = [...document.querySelectorAll('[id]')].map(el => el.id);
      const pages = [...document.querySelectorAll('main > section.page')];
      return {
        cssScopeSupported: typeof CSSScopeRule !== 'undefined',
        duplicates: ids.filter((id, i) => ids.indexOf(id) !== i),
        brokenAnchors: [...document.querySelectorAll('a[href^="#"]')].map(el => el.getAttribute('href')).filter(href => !document.getElementById(href.slice(1))),
        missingImages: [...document.images].filter(el => !el.complete || !el.naturalWidth).map(el => el.id || el.alt),
        localDependencies: [...document.querySelectorAll('[src],link[href],a[href]')].map(el => el.getAttribute('src') || el.getAttribute('href')).filter(value => value && !/^(#|data:|https?:|mailto:)/.test(value)),
        continuousPageNumbers: pages.every((page, i) => page.dataset.page === String(i + 1) && page.querySelectorAll('.pf .page-number').length === 1 && page.querySelector('.pf .page-number').textContent === `Page ${i + 1} of ${pages.length}`),
        contentsRangesCorrect: [...document.querySelectorAll('.suite-toc a, .master-toc > a')].every(link => {
          const label = link.querySelector('b') || link.querySelector('p');
          const range = label.textContent.match(/Pages? (\d+)(?:–(\d+))?/);
          const target = document.getElementById(link.getAttribute('href').slice(1));
          return range && target && Number(range[1]) === Number(target.dataset.page) && Number(range[2] || range[1]) <= pages.length;
        }),
        signoffAtTop: document.querySelectorAll('main > section.page')[1]?.id === 'MASTER-signoff' && document.querySelectorAll('section[id$="-signoff"]').length === 1,
        signoffRecords: document.querySelectorAll('.master-approvals tbody tr').length,
        schemaReferenceRemoved: !document.querySelector('[id^="SCHEMA-"], a[href^="#SCHEMA-"], a[href*="AIAE_Database_Schema.html"], #master-schema-style'),
        agentLedInScope: ['Agent-led channel', 'Agent-led routing'].every(name =>
          document.querySelector(`[data-feature="${name}"]`)?.dataset.pocIncluded === 'true'),
        featureStatusesValid: [...document.querySelectorAll('[data-source="PRD"] [data-feature]')].every(feature =>
          ['Demonstrated in the POC', 'Designed for later production use', 'Previously planned', 'New requirement', 'Removed by product decision', 'Out of scope', 'Pending decision'].includes(feature.dataset.deliveryStatus) &&
          feature.querySelectorAll('.scope-status').length === 1 && !feature.querySelector('.feature-label') &&
          feature.querySelector('.scope-status').textContent === feature.dataset.deliveryStatus),
        removalRecords: [...document.querySelectorAll('[data-source="OOS"] [data-removal-feature]')].map(row => ({feature: row.dataset.removalFeature, fields: row.querySelectorAll('dt').length})),
        singleScopeRegister: !document.getElementById('PRD-scope') && !!document.getElementById('OOS-PRD-scope'),
        singleOperatingProfile: !document.getElementById('SAD-LIMITS') && !!document.getElementById('TDD-PROFILE'),
        chatbotExclusions: document.querySelectorAll('[data-scope-feature="Chatbots and conversational AI"]').length,
        obsoleteSolutionName: /lead[\s\u2010-\u2015-]*nurturing\s+poc/i.test(document.body.innerText),
      };
    });
    const source = await browser.newPage({viewport: {width: 1280, height: 1280}});
    for (const media of ['screen', 'print']) {
      await master.emulateMedia({media});
      await source.emulateMedia({media});
      const combined = await master.evaluate(snapshot);
      for (const filename of Object.keys(report.sources)) {
        await source.goto(pathToFileURL(path.join(out, filename)).href);
        await source.evaluate(() => document.fonts.ready);
        // The master intentionally changes page numbers and contents labels.
        // Consolidated pages are linked to their canonical copy; use the exact
        // retained-page mapping rather than assuming a constant numeric offset.
        const mapping = report.retention.filter(row => row.file === filename);
        const key = combined.find(page => page.id === mapping[0].master_id).source;
        const labels = await master.evaluate(key => [...document.querySelectorAll(`[data-source="${key}"] .suite-toc a b`)].map(el => el.textContent), key);
        await source.evaluate(({mapping, labels, total}) => {
          for (const page of document.querySelectorAll('main > section.page')) {
            const retained = mapping.find(row => row.source_id === page.id);
            if (retained) page.querySelector('.page-number').textContent = `Page ${retained.master_page} of ${total}`;
          }
          [...document.querySelectorAll('.suite-toc a b')].forEach((label, i) => { label.textContent = labels[i]; });
        }, {mapping, labels, total: report.master_pages});
        const baseline = await source.evaluate(snapshot);
        for (const original of baseline) {
          const mapping = report.retention.find(row => row.file === filename && row.source_id === original.id);
          if (!mapping) {
            const omitted = report.consolidated_pages.find(row => row.file === filename && row.source_id === original.id);
            if (!omitted || !combined.some(page => page.id === omitted.canonical_id)) throw new Error(`Unaccounted source page: ${original.id}`);
            continue;
          }
          const retained = combined.find(page => page.id === mapping.master_id);
          const differences = [];
          for (const dimension of ['width', 'height']) {
            if (Math.abs(original[dimension] - retained[dimension]) > 0.2) differences.push(dimension);
          }
          if (original.rects.length !== retained.rects.length) differences.push('element count');
          for (let i = 0; i < original.rects.length; i++) {
            const before = original.rects[i], after = retained.rects[i];
            if (!after) break;
            const fields = before.map((value, j) => typeof value === 'number' ? Math.abs(value - after[j]) > 0.2 : value !== after[j]);
            if (fields.some(Boolean)) differences.push({element: i, before, after});
          }
          if (differences.length) validation.layoutDifferences.push({media, filename, page: original.id,
            count: differences.length, examples: differences.slice(0, 2)});
        }
      }
      console.log(media, 'retained page layout differences:', validation.layoutDifferences.filter(row => row.media === media).length);
    }
    validation.newPageOverflows = await master.evaluate(() => [...document.querySelectorAll('.master-page')].flatMap(page => {
      const box = page.getBoundingClientRect();
      const footer = page.querySelector('.pf').getBoundingClientRect();
      const content = page.querySelector('.content');
      const elements = [...content.querySelectorAll('*')].filter(el => !el.closest('svg'));
      const bottom = Math.max(content.getBoundingClientRect().bottom, ...elements.map(el => el.getBoundingClientRect().bottom));
      const right = Math.max(content.getBoundingClientRect().right, ...elements.map(el => el.getBoundingClientRect().right));
      return bottom > footer.top - 5 || right > box.right + 2 || page.scrollHeight > page.clientHeight + 3 ? [{id: page.id, bottom, footer: footer.top, right, pageRight: box.right}] : [];
    }));
    for (const id of ['MASTER-cover', 'MASTER-contents', 'MASTER-signoff', 'SAD-DIAGRAM', 'TDD-SUMMARY']) {
      await master.locator('#' + id).screenshot({path: path.join(screenshots, id + '.png')});
    }
    await master.emulateMedia({media: 'screen'});
    validation.responsive = [];
    for (const width of [390, 700]) {
      await master.setViewportSize({width, height: 1000});
      const failures = await master.evaluate(() => [...document.querySelectorAll('.master-page')].filter(page => page.scrollWidth > page.clientWidth + 2).map(page => page.id));
      validation.responsive.push({width, newPageOverflows: failures});
    }
    await source.close();
    await master.close();
  } finally {
    await browser.close();
  }
  report.browser = validation;
  fs.writeFileSync(reportPath, JSON.stringify(report, null, 2));
  console.log(JSON.stringify({...validation, layoutDifferences: validation.layoutDifferences.slice(0, 3)}, null, 2));
  if (validation.errors.length || validation.layoutDifferences.length || validation.newPageOverflows.length ||
      validation.checks.duplicates.length || validation.checks.brokenAnchors.length || validation.checks.missingImages.length ||
      validation.checks.localDependencies.length || !validation.checks.cssScopeSupported || !validation.checks.signoffAtTop || validation.checks.signoffRecords !== 4 || !validation.checks.continuousPageNumbers || !validation.checks.contentsRangesCorrect || !validation.checks.schemaReferenceRemoved ||
      !validation.checks.agentLedInScope || !validation.checks.featureStatusesValid || !validation.checks.singleScopeRegister || !validation.checks.singleOperatingProfile || validation.checks.removalRecords.length !== 3 || validation.checks.removalRecords.some(row => row.fields !== 5) || validation.checks.chatbotExclusions !== 1 || validation.checks.obsoleteSolutionName ||
      validation.responsive.some(row => row.newPageOverflows.length)) process.exitCode = 1;
})().catch(error => {console.error(error); process.exitCode = 1;});
