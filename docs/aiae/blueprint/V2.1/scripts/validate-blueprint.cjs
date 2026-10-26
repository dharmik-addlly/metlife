/** Validate the fixed-page blueprint and optionally regenerate its tagged PDF.
 * Run from any directory: node validate-blueprint.cjs [--pdf] [--baseline FILE]
 * Uses the existing India prototype's Playwright installation and local Chrome.
 */
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require(path.resolve(__dirname, '../../../india_prototype/node_modules/playwright-core'));
const folder = path.resolve(__dirname, '..');
const html = path.join(folder, 'AIAE Lead Nurturing Platform – Regional Pilot Blueprint v2.1.html');
const baselineIndex = process.argv.indexOf('--baseline');

async function inspect(page) {
  return page.evaluate(() => {
    const pages = [...document.querySelectorAll('section.page')];
    const ids = [...document.querySelectorAll('[id]')].filter(e => !['SCRIPT', 'STYLE'].includes(e.tagName)).map(e => e.id);
    const issues = [];
    for (const [i, page] of pages.entries()) {
      const n = i + 1, bounds = page.getBoundingClientRect();
      const content = page.querySelector('.content'), footer = page.querySelector('.pf');
      if (footer) {
        if (footer.lastElementChild.textContent !== `Page ${n} of ${pages.length}`) issues.push({ page: n, problem: 'Footer number' });
        if (content.getBoundingClientRect().bottom > footer.getBoundingClientRect().top - 8) issues.push({ page: n, problem: 'Footer clearance' });
      }
      if (page.scrollHeight > page.clientHeight + 2) issues.push({ page: n, problem: 'Page clipping' });
      for (const element of content.querySelectorAll('h1,h2,h3,h4,p,td,th,figure,.note,.card')) {
        const rect = element.getBoundingClientRect();
        if (!rect.width || !rect.height) continue;
        if (rect.right > bounds.right + 2 || rect.left < bounds.left - 2 || rect.bottom > bounds.bottom + 2) issues.push({ page: n, problem: 'Element outside page', element: element.tagName });
        if (element.scrollWidth > element.clientWidth + 3 && !element.querySelector('svg')) issues.push({ page: n, problem: 'Horizontal text overflow', text: element.textContent.slice(0,65) });
      }
    }
    const brokenAnchors = [...document.querySelectorAll('a[href^="#"]')].filter(a => !document.getElementById(a.hash.slice(1))).map(a => a.hash);
    const pageNumberFor = element => {
      const owner = element?.closest('.page');
      return owner ? String(pages.indexOf(owner) + 1) : undefined;
    };
    const tocMismatches = [...document.querySelectorAll('.toc-entry')].filter(a => a.querySelector('.toc-num').textContent !== pageNumberFor(document.getElementById(a.hash.slice(1)))).map(a => a.textContent.trim());
    const agentIndexMismatches = [...document.querySelectorAll('.agent-index tbody tr')].filter(r => r.lastElementChild.textContent !== pageNumberFor(document.getElementById(r.querySelector('a').hash.slice(1)))).map(r => r.textContent);
    const images = [...document.querySelectorAll('.page img')];
    const unloadedImages = images.filter(i => !i.complete || !i.naturalWidth).map(i => i.getAttribute('src'));
    const contents = pages.map(p => p.querySelector('.content').textContent);
    const pageKeys = pages.map(p => p.dataset.page);
    const consistencyIssues = [];
    if(new Set(pageKeys).size !== pageKeys.length) consistencyIssues.push('Duplicate stable page key');
    const text = contents.join(' ');
    for(const phrase of ['Dev Environment Environment', 'AIAE agents will not create, change or delete MetLife cloud resources.', 'No lead data, secrets or model keys are stored on the user']) {
      if(text.includes(phrase)) consistencyIssues.push('Obsolete wording: '+phrase);
    }
    for(const id of ['post-merge-recovery','approval-authority','india-kpi-contract','india-uat-complete']) {
      if(!document.getElementById(id)) consistencyIssues.push('Missing authoritative section: '+id);
    }
    for(let n=1;n<=10;n++) if(!text.includes('D'+String(n).padStart(2,'0')+' ·')) consistencyIssues.push('Missing decision closure definition: D'+n);
    for(const id of ['U-08','U-09','U-10']) if(!text.includes(id)) consistencyIssues.push('Missing recovery acceptance case: '+id);
    return {
      pages: pages.length, tocEntries: document.querySelectorAll('.toc-entry').length,
      agentSpecifications: document.querySelectorAll('.agent-name').length,
      approvalRegisterRows: document.querySelectorAll('#gap-agent-register1 .registry-table tbody tr, #gap-agent-register2 .registry-table tbody tr').length,
      tableCount: document.querySelectorAll('.page table').length,
      tableRows: document.querySelectorAll('.page tbody tr').length,
      issues, consistencyIssues, duplicateIds: [...new Set(ids.filter((id,i) => ids.indexOf(id) !== i))],
      brokenAnchors, tocMismatches, agentIndexMismatches, unloadedImages,
      ids, agentNames: [...document.querySelectorAll('.agent-name')].map(e => e.textContent),
      gapIds: [...new Set(contents.join(' ').match(/GAP-\d+/g) || [])].sort(),
      localLinks: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => !/^(#|https?:|javascript:)/.test(h))
    };
  });
}

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1400, height: 1300 } });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(pathToFileURL(html).href);
    await page.emulateMedia({ media: 'print' });
    const result = await inspect(page);
    const lifecycleSource = path.join(folder, 'AIAE Complete Delivery Lifecycle Flow v2.1.html');
    const copiedStages = await page.evaluate(() => [...document.querySelectorAll('.lifecycle-source-host')].flatMap(host => [...host.shadowRoot.querySelectorAll('.h-stage')].map(stage => stage.outerHTML)));
    if (copiedStages.length) {
      const sourcePage = await browser.newPage();
      await sourcePage.goto(pathToFileURL(lifecycleSource).href);
      const sourceStages = await sourcePage.locator('#horizontalTrack .h-stage').evaluateAll(stages => stages.map(stage => stage.outerHTML));
      result.lifecycleSourceCopy = {
        stages: copiedStages.length,
        identicalMarkup: copiedStages.length === sourceStages.length && copiedStages.every((stage, index) => stage === sourceStages[index]),
        textOverflow: await page.evaluate(() => [...document.querySelectorAll('.lifecycle-source-host')].flatMap(host => [...host.shadowRoot.querySelectorAll('.human-gate,.artifact,.mini-flow,.flow-item')].filter(el => el.scrollWidth > el.clientWidth + 2).map(el => el.textContent)))
      };
      await sourcePage.close();
    }
    result.browserErrors = errors;
    result.brokenFiles = result.localLinks.filter(h => !fs.existsSync(path.resolve(folder, decodeURIComponent(h.split('#')[0]))));
    delete result.localLinks;
    const gapIndexFile = path.join(folder, 'gap-response-index-v2.1.html');
    result.gapIndexRows = 0;
    result.gapIndexBadPages = [];
    if (fs.existsSync(gapIndexFile)) {
      const gapIndex = fs.readFileSync(gapIndexFile, 'utf8');
      result.gapIndexRows = (gapIndex.match(/<tr data-severity=/g) || []).length;
      result.gapIndexBadPages = [...gapIndex.matchAll(/\.pdf#page=(\d+)/g)]
        .map(match => +match[1]).filter(number => number < 1 || number > result.pages);
    }
    if (baselineIndex !== -1) {
      const old = await browser.newPage();
      await old.goto(pathToFileURL(path.resolve(process.argv[baselineIndex + 1])).href);
      const prior = await inspect(old);
      result.preservation = {
        previousPages: prior.pages, currentPages: result.pages,
        previousTables: prior.tableCount, currentTables: result.tableCount,
        previousTableRows: prior.tableRows, currentTableRows: result.tableRows,
        removedIds: prior.ids.filter(id => !result.ids.includes(id) && !['app-f','app-g','sources'].includes(id)),
        intentionalRemovedIds: prior.ids.filter(id => ['app-f','app-g','sources'].includes(id) && !result.ids.includes(id)),
        missingAgentNames: prior.agentNames.filter(name => !result.agentNames.includes(name.replace("Dev Environment Environment Agent", "Dev Environment Agent"))),
        missingGapIds: prior.gapIds.filter(id => !result.gapIds.includes(id))
      };
      await old.close();
    }
    delete result.ids; delete result.agentNames;
    const failed = ['issues','consistencyIssues','duplicateIds','brokenAnchors','tocMismatches','agentIndexMismatches','unloadedImages','browserErrors','brokenFiles'].some(k => result[k].length) ||
      result.gapIndexRows !== 70 || result.gapIndexBadPages.length > 0 || result.approvalRegisterRows !== 28 ||
      result.lifecycleSourceCopy && (!result.lifecycleSourceCopy.identicalMarkup || result.lifecycleSourceCopy.textOverflow.length > 0) ||
      result.preservation && ['removedIds','missingAgentNames','missingGapIds'].some(k => result.preservation[k].length);
    if (failed) { console.log(JSON.stringify(result, null, 2)); process.exitCode = 1; return; }
    if (process.argv.includes('--pdf')) {
      await page.pdf({ path: html.replace(/\.html$/, '.pdf'), preferCSSPageSize: true, printBackground: true, tagged: true, outline: true });
      result.pdfRegenerated = true;
    }
    await page.emulateMedia({ media: 'screen' });
    await page.locator('#reader-page').fill('43');
    await page.locator('#reader-page').press('Enter');
    await page.waitForFunction(() => Math.abs(document.querySelectorAll('section.page')[42].getBoundingClientRect().top) < 4);
    await page.locator('.reader-tools a').first().click();
    await page.waitForFunction(() => Math.abs(document.querySelector('[data-page="2"]').getBoundingClientRect().top) < 4);
    await page.locator('.reader-tools a').nth(1).click();
    await page.waitForFunction(() => Math.abs(document.querySelector('[data-page="3"]').getBoundingClientRect().top) < 4);
    result.readerNavigation = 'Page jump, contents and appendix links passed';
    await page.setViewportSize({width:390,height:844});
    result.mobileHorizontalOverflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 2);
    if (result.mobileHorizontalOverflow) process.exitCode = 1;
    const validationFile = path.join(folder, 'validation-v2.1.json');
    const validation = JSON.parse(fs.readFileSync(validationFile, 'utf8'));
    const reviewDate = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
    validation.pages = result.pages;
    validation.contentsReview.entries = result.tocEntries;
    validation.contentsReview.visualReview = `Two-page contents: main chapters on page 2; appendix groups and evidence subsections on page 3. All ${result.tocEntries} links and page numbers verified.`;
    validation.contentsReview.numbering = 'Chapters 1–10 and Appendices A–F. The AIAE–Copilot comparison is Section 1.4; Appendix E retains E.1–E.19 and Appendix F is the glossary.';
    validation.designPolishReview = { date: reviewDate, ...result,
      coverageNote: 'The existing gap decisions and pending evidence lists are preserved. Styling and wording changes do not close implementation or approval gaps.' };
    validation.currentEdition = {
      version: '2.1 stakeholder edition', date: reviewDate,
      pages: result.pages, previousPages: result.preservation?.previousPages,
      pageChange: result.preservation ? result.pages - result.preservation.previousPages : undefined,
      tocEntries: result.tocEntries, agentSpecifications: result.agentSpecifications,
      tableRows: result.tableRows, brokenLinks: result.brokenAnchors.length,
      layoutIssues: result.issues.length,
      scopePages: '9–14: six dedicated AIAE and India scope pages',
      openingComparison: 'Pages 5–7 compare AIAE with coding Copilot; page 8 defines Japan POC validation and selective India reuse',
      approvalAndReadiness: 'Current decisions and evidence still require MetLife owner confirmation',
      priorReviewSections: 'Earlier review objects are historical records; their original page numbers and PDF counts are superseded by this currentEdition entry.'
    };
    validation.currentEdition.gapIndex = `${result.gapIndexRows} original tracker gaps linked to current blueprint pages; status does not imply delivery completion.`;
    fs.writeFileSync(validationFile, JSON.stringify(validation, null, 2) + '\n');
    console.log(JSON.stringify(result, null, 2));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
