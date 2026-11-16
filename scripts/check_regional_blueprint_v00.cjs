/** Check publication scope, navigation, retained contracts and print layout. */
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { execFileSync } = require('node:child_process');
const { chromium } = require('../docs/aiae/india_prototype/node_modules/playwright-core');
const edition = process.argv.includes('--v01') ? '0.1' : '0.0';
const folder = path.resolve(__dirname, `../docs/aiae/blueprint/V${edition}`);
const files = [`AIAE_Regional_Platform_Blueprint_V${edition}.html`, `AIAE_Blueprint_V${edition}_Executive_Summary.html`];
const preview = `/tmp/aiae-regional-v${edition.replace('.','')}-review`;
fs.mkdirSync(preview, { recursive: true });

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' });
  const reports = [];
  try {
    for (const name of files) {
      const page = await browser.newPage({ viewport: { width: 1100, height: 1250 } });
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(pathToFileURL(path.join(folder, name)).href, { waitUntil: 'load' });
      await page.evaluate(() => document.fonts.ready);
      await page.emulateMedia({ media: 'print' });
      const report = await page.evaluate(() => {
        const pages = [...document.querySelectorAll('main#document > section.page')];
        const ids = [...document.querySelectorAll('[id]')].map(e => e.id);
        return {
          pages: pages.length,
          duplicateIds: ids.filter((id, n) => ids.indexOf(id) !== n),
          brokenAnchors: [...document.querySelectorAll('a[href^="#"]')].map(e => e.getAttribute('href')).filter(h => !document.getElementById(h.slice(1))),
          badToc: [...document.querySelectorAll('.toc-entry[href^="#"]')].filter(a => a.querySelector('.toc-num')?.textContent !== String(pages.indexOf(document.getElementById(a.hash.slice(1)).closest('section.page')) + 1)).map(a => a.textContent),
          badTocTitles: [...document.querySelectorAll('.toc-entry[href^="#"]')].filter(a => {
            const target=document.getElementById(a.hash.slice(1));
            const section=target.closest('section.page');
            const heading=target.matches('h1,h2,h3,h4') ? target : target.id==='baseline-14' ? [...section.querySelectorAll('h2')].find(h=>h.textContent.startsWith('4.3.1 ')) : section.querySelector('.content h1,.content h2,.content h3');
            const normalize=s=>s.replace(/\s+/g,' ').trim();
            return normalize(a.querySelector('span').textContent)!==normalize(heading?.textContent||'');
          }).map(a=>a.textContent),
          badPageReferences: [...document.querySelectorAll('[data-page-ref]')].filter(e => e.textContent !== String(pages.indexOf(document.getElementById(e.dataset.pageRef)?.closest('section.page'))+1)).map(e=>e.dataset.pageRef),
          badImages: [...document.querySelectorAll('section.page img')].filter(e => !e.complete || !e.naturalWidth).map(e => e.id),
          links: [...document.querySelectorAll('a[href]')].map(e => e.getAttribute('href')),
          layout: pages.map((p, i) => {
            const c = p.querySelector('.content').getBoundingClientRect();
            const f = p.querySelector('.pf')?.getBoundingClientRect();
            const descendants = [...p.querySelectorAll('.content *')].filter(e => !['STYLE', 'SCRIPT', 'svg', 'title', 'defs'].includes(e.tagName) && !e.closest('svg'));
            const bottom = Math.max(c.bottom, ...descendants.map(e => e.getBoundingClientRect().bottom));
            const box = p.getBoundingClientRect();
            return { page: i + 1, id: p.id, width: box.width, height: box.height, vertical: p.scrollHeight - p.clientHeight, horizontal: p.scrollWidth - p.clientWidth, footerOverlap: f ? Math.max(0, bottom - f.top + 5) : 0, clearance: f ? f.top - bottom : null };
          }),
          clipped: [...document.querySelectorAll('.content *')].filter(e => e instanceof HTMLElement && /hidden|clip/.test(getComputedStyle(e).overflow) && (e.scrollHeight-e.clientHeight>3 || e.scrollWidth-e.clientWidth>3)).map(e => ({page:e.closest('.page').id,tag:e.tagName,classes:e.className,vertical:e.scrollHeight-e.clientHeight,horizontal:e.scrollWidth-e.clientWidth})),
          inconsistentFonts: [...document.querySelectorAll('.content h1,.content h2,.content h3,.content p,.content td')].filter(e => !getComputedStyle(e).fontFamily.startsWith('Inter')).map(e => e.closest('.page').id),
          feedback: {
            elevenStages: document.querySelectorAll('#regional-business-process tbody tr, #regional-business-process [data-business-stage]').length === 11,
            contextFields: document.querySelectorAll('#regional-context-package tbody tr, #regional-context-package [data-context-field]').length === 9,
            businessProblem: ['AIAE will turn MetLife’s requirements into a working POC.', 'MetLife’s approved business context, processes, rules and scope boundaries', 'Fragmented lead capture', 'Inconsistent qualification and follow-up', 'more consistent lead management across Asia', 'timely follow-up and clearer visibility from lead to policy', 'AI-first Adaptive Engineering', 'Clarify gaps', 'Context Package', 'Designs, code and test cases', 'Human review and approval', 'Validate AIAE through the Japan POC', 'AIAE recreates', 'The agreed Japan email-led lead-nurturing application', 'MetLife evaluates', 'Leads formal validation of the application and test evidence against the approved reference', 'MetLife decides', 'Records acceptance or required changes', 'Synthetic or approved sample data', 'Handover for MetLife review', 'Generated code · test evidence · engineering artefacts', 'production systems and data pipeline integration', 'production infrastructure provisioning', 'production deployment'].every(t => document.getElementById('baseline-3').innerText.replace(/\s+/g,' ').includes(t)) && document.querySelectorAll('#baseline-3 .exec-flow>li').length === 4 && document.querySelectorAll('#baseline-3 .exec-validation-flow>li').length === 3,
            distinctStates: ['Dormant prospect', 'Lapsed policyholder', 'Agent-led lead'].every(t=>document.body.innerText.includes(t)),
            workedExample: document.querySelectorAll('#regional-worked-example .business-steps li, #regional-worked-example [data-build-step]').length === 5 && document.querySelectorAll('#regional-worked-proof tbody tr').length === 7,
            humanReview: (document.body.innerText.includes('What MetLife receives') && document.body.innerText.includes('MetLife leads formal validation and decides acceptance.')) || document.body.innerText.includes('7 · Present the exact result for review'),
            boundedReference: document.body.innerText.includes('Only behavior in the approved Japan scope becomes part of this POC') || document.body.innerText.includes('behavior belongs to the approved Japan baseline'),
          },
          roles: document.querySelectorAll('.agent-name').length,
          text: document.body.innerText,
          lastFooter: pages.at(-1).querySelector('.pf span:last-child')?.textContent,
        };
      });
      report.name = name;
      report.errors = errors;
      report.actualFontErrors = [];
      if (edition === '0.1') {
        const session = await page.context().newCDPSession(page);
        await session.send('DOM.enable');
        await session.send('CSS.enable');
        const { root } = await session.send('DOM.getDocument');
        for (const item of report.layout) {
          const { nodeId } = await session.send('DOM.querySelector', { nodeId: root.nodeId, selector: `#${item.id} .content h1, #${item.id} .content h2` });
          if (!nodeId) continue;
          const { fonts } = await session.send('CSS.getPlatformFontsForNode', { nodeId });
          if (!fonts.some(font => font.isCustomFont && font.familyName.startsWith('Inter'))) report.actualFontErrors.push({page:item.page,fonts});
        }
        await session.detach();
      }
      report.localLinkErrors = report.links.filter(h => !/^(?:#|https?:|mailto:|javascript:)/.test(h)).filter(h => !fs.existsSync(path.resolve(folder, decodeURIComponent(h.split('#')[0]))));
      report.banned = report.text.match(/\b(?:India|PMLI|PSF|BRV|Hindi|Aadhaar|IFSC)\b/gi) || [];
      report.overflows = report.layout.filter(x => x.vertical > 3 || x.horizontal > 3 || x.footerOverlap > 1);
      report.nonA4 = report.layout.filter(x => Math.abs(x.width-793.7)>1 || Math.abs(x.height-1122.52)>1);
      if (name.startsWith('AIAE_Regional')) {
        const controlIds = ['G01', 'G19', 'R01', 'R08', 'J-01', 'J-05'];
        report.contracts = { roles: report.roles === 28, controls: controlIds.every(id => report.text.includes(id)), regionalIsolation: report.text.includes('No cross-region data path'), formalAcceptance: report.text.includes('final POC acceptance'), evaluation: report.text.includes((edition==='0.1'?'4.17':'4.18')+' How agent quality is evaluated'), coding: report.text.includes('4.4.3 Coding execution and recovery') };
        report.contracts.gantt = await page.locator('.regional-gantt').count() === 1;
        report.contracts.businessControls = report.text.includes('No bank-partner purpose or proposed contact-hour value is a universal MetLife rule');
        if (edition === '0.1') {
          report.contracts.executiveBeforeContents = await page.evaluate(() => {
            const ids=[...document.querySelectorAll('main#document>section.page')].map(p=>p.id);
            return ids.indexOf('baseline-3')<ids.indexOf('baseline-2') && ids[1]==='document-version-record';
          });
          report.contracts.evidenceSectionOrder = await page.evaluate(() => {
            const numbers = [...document.querySelectorAll('main#document .content h1, main#document .content h2, main#document .content h3')]
              .map(h => h.textContent.trim().match(/^E\.(\d+)\s/)).filter(Boolean).map(m => Number(m[1]));
            const unique = [...new Set(numbers)];
            return unique.length === 16 && unique.every((n, i) => n === i + 1)
              && numbers.every((n, i) => !i || n >= numbers[i - 1]);
          });
          report.contracts.contentsCoverageAndOrder = await page.evaluate(() => {
            const pages=[...document.querySelectorAll('main#document>section.page')];
            const targets=[...document.querySelectorAll('.toc-entry')].map(a=>document.getElementById(a.hash.slice(1)).closest('section.page'));
            return pages.filter(p=>!['baseline-1','document-version-record','baseline-2','appendix-navigation','appendix-contents'].includes(p.id)&&!p.querySelector('.agent-name')).every(p=>targets.includes(p))
              && targets.every((p,i)=>!i||pages.indexOf(p)>=pages.indexOf(targets[i-1]));
          });
          report.contracts.contentsHeadingCoverage = await page.evaluate(()=>{
            const front=new Set(['baseline-1','document-version-record','baseline-2','appendix-navigation','appendix-contents']);
            const normalize=s=>s.replace(/\s+/g,' ').trim();
            const labels=new Set([...document.querySelectorAll('.toc-entry>span:first-child')].map(e=>normalize(e.textContent)));
            return [...document.querySelectorAll('main#document>section.page')].filter(p=>!front.has(p.id)&&!p.querySelector('.agent-name')).every(p=>[...p.querySelectorAll('.content h1,.content h2,.content h3,.content h4')].filter(h=>/^(?:\d+|[B-H])\.\d+(?:\.\d+)*[a-z]? /.test(normalize(h.textContent))).every(h=>labels.has(normalize(h.textContent))))
              && [...document.querySelectorAll('.toc-entry>span:first-child')].every(e=>parseFloat(getComputedStyle(e).fontSize)>=12.6);
          });
          report.contracts.coverBusinessContext = await page.locator('#baseline-1 .cover-explain').innerText().then(t=>t==='AIAE uses MetLife’s approved lead management business context, end-to-end processes, business rules and scope boundaries to guide development. It turns approved requirements into a working POC through design, code generation, review and testing, with human oversight.');
          report.contracts.coverTextFits = await page.evaluate(()=>{
            const box=selector=>document.querySelector('#baseline-1 '+selector).getBoundingClientRect();
            const text=box('.cover-explain'),flow=box('.cover-path'),validation=box('.cover-validation'),meta=box('.cover-meta');
            const lastParagraph=box('.cover-validation p:last-child');
            return text.bottom+16<=flow.top && flow.bottom+16<=validation.top && lastParagraph.bottom+16<=meta.top;
          });
          report.contracts.twoPackages = ['A · AIAE platform release and operating pack','B · The application generated through the approved AIAE platform','6.3 What must pass at handoff'].every(t=>report.text.includes(t));
          report.contracts.japanInputAndResult = ['Decision J0 · input baseline','Decision J1','9.1 Capability and evidence status'].every(t=>report.text.includes(t));
          report.contracts.currentPlatformControls = !(await page.locator('#v22-agentops').innerText()).includes('FUTURE SCOPE');
          report.contracts.platformControlRecords = ['Version and ownership','Permissions and limits','Evaluation before change','Run evidence','Alert and recovery'].every(label=>report.text.includes(label));
          report.contracts.enterpriseAccessBoundaries = await page.evaluate(() => {
            const txt = id => document.getElementById(id).innerText;
            const controls = txt('metlife-identity-boundary');
            const decisions = txt('enterprise-integration-decisions');
            const audit = txt('enterprise-audit-chain');
            return document.querySelectorAll('#metlife-identity-boundary tbody tr').length === 6
              && document.querySelectorAll('#enterprise-environment-readiness .enterprise-checks li').length === 9
              && ['DEV','QA','PROD','All environments'].every(t=>txt('enterprise-environment-readiness').includes(t))
              && ['IAM-01','IAM-02','API-01','AUD-01','PAM-01','OPS-01','All six decisions remain OPEN'].every(t=>decisions.includes(t))
              && ['Microsoft Entra ID','APIM manages API authentication and access tokens','Permanent developer access must not be used','CyberArk','must not store developer passwords'].every(t=>controls.includes(t))
              && ['not assumed to sit behind APIM','Azure Boards','ITSM'].every(t=>txt('workflow-boundaries-page').includes(t))
              && ['AIAE run ID','Task / change ID','Initiating developer','AIAE or functional identity','APIM request ID','GitHub / JFrog / system action','Approval ID','CyberArk session ID'].every(t=>audit.includes(t))
              && ['APIM','CyberArk'].every(t=>txt('baseline-9').includes(t))
              && txt('agent-handoffs-detail').includes('No direct AIAE QA access is assumed');
          });
          const enterpriseDiagram = fs.readFileSync(path.join(folder, 'assets/AIAE_Regional_Architecture_Detail.svg'), 'utf8');
          report.contracts.enterpriseArchitecture = ['data-enterprise-boundary="APIM"','data-enterprise-boundary="CyberArk"','not assumed behind APIM','automation requires approval'].every(t=>enterpriseDiagram.includes(t));
          report.contracts.allGuardrails = Array.from({length:19},(_,i)=>`G${String(i+1).padStart(2,'0')}`).every(id=>report.text.includes(id)) && Array.from({length:8},(_,i)=>`R${String(i+1).padStart(2,'0')}`).every(id=>report.text.includes(id));
          report.contracts.syntheticSafeguard = report.text.includes('Never copy actual customer records to create synthetic datasets');
          report.contracts.qualifiedModelRoutes = !/GPT-\d/.test(await page.locator('#generated-stack, #gap-agent-register1, #gap-agent-register2, #agent-task-budgets, #agent-task-budgets-operations').allTextContents().then(texts=>texts.join(' ')));
          report.contracts.currentFormalBoundary = !(await page.locator('#lifecycle-metlife-validation').innerText()).includes('Build, secure and integrate');
          report.contracts.consolidatedEvidence = await page.locator('section#readiness-validation, section#readiness-evidence').count() === 0;
          report.contracts.controlStatus = ['Documented baseline','Required design','Implemented and evidenced','Recommended'].every(value=>report.text.includes(value));
          report.contracts.agentDiagramDeduplication = await page.locator('.agent-profile.linear-role').count() === 24 && await page.locator('.agent-profile .agent-fig').count() === 4;
        }
      } else {
        report.contracts = { sixPageSummary: report.pages === 6 };
      }
      const pdfPath = path.join(folder, name.replace(/\.html$/, '.pdf'));
      await page.pdf({ path: pdfPath, printBackground: true, preferCSSPageSize: true, tagged: true, outline: true });
      if (edition === '0.1') report.renderedPdf = JSON.parse(execFileSync('python3', [path.join(__dirname, 'finalize_blueprint_pdf.py'), pdfPath], {encoding:'utf8'}));
      const pdfText = fs.readFileSync(pdfPath).toString('latin1');
      report.pdfPages = (pdfText.match(/\/Type\s*\/Page\b/g)||[]).length;
      report.pdfSizes = [...new Set((pdfText.match(/\/MediaBox\s*\[[^\]]+\]/g)||[]))];
      await page.emulateMedia({ media: 'screen', reducedMotion: 'reduce' });
      if (edition === '0.1' && name.startsWith('AIAE_Regional')) {
        await page.locator('#reader-page').fill(String(report.pages));
        await page.locator('#reader-page').press('Enter');
        await page.waitForFunction(() => {const last=[...document.querySelectorAll('main#document>.page')].at(-1);const box=last.getBoundingClientRect();return box.top>=-1&&box.top<150;});
        report.contracts.pageJump = true;
        if (name.startsWith('AIAE_Regional')) {
          await page.evaluate(() => { location.hash = 'readiness-validation'; });
          await page.waitForFunction(() => {const box=document.getElementById('japan-acceptance-evidence').getBoundingClientRect();return box.top>=-1&&box.top<150;});
          report.contracts.consolidatedAnchorNavigation = true;
        }
      }
      await page.addStyleTag({ content: '.reader-tools{visibility:hidden!important}' });
      for (const id of name.startsWith('AIAE_Regional') ? ['baseline-1', 'baseline-3', 'baseline-9', 'baseline-25', 'regional-business-process', 'regional-context-package', 'regional-worked-example', 'regional-worked-proof', 'v22-readiness', 'regional-coding-approach', 'runtime-controls', 'regional-evaluation', 'v23-checklist1'] : ['baseline-3', 'regional-business-process', 'regional-context-package', 'regional-worked-example', 'regional-worked-proof', 'v22-readiness']) {
        await page.locator('#' + id).screenshot({ path: path.join(preview, name.slice(0, 12) + '-' + id + '.png') });
      }
      if(process.argv.includes('--review-all') && name.startsWith('AIAE_Regional')) {
        const thumbs = await browser.newPage({viewport:{width:1000,height:1200},deviceScaleFactor:.4});
        await thumbs.goto(pathToFileURL(path.join(folder,name)).href,{waitUntil:'load'});
        await thumbs.addStyleTag({content:'.reader-tools{visibility:hidden!important}'});
        for(let n=0;n<report.pages;n++) await thumbs.locator('main#document>.page').nth(n).screenshot({path:path.join(preview,`thumb-${String(n+1).padStart(3,'0')}.png`)});
        await thumbs.close();
        const contact = await browser.newPage({viewport:{width:1340,height:1470}});
        for(let start=0;start<report.pages;start+=12) {
          const markup = '<style>body{margin:0;padding:10px;background:#dce6eb;font:13px Arial}.grid{display:grid;grid-template-columns:repeat(4,318px);gap:12px}.grid div{color:#103f59}.grid img{display:block;width:318px;height:449px;background:white}</style><div class="grid">'+Array.from({length:Math.min(12,report.pages-start)},(_,j)=>`<div>Page ${start+j+1}<img src="thumb-${String(start+j+1).padStart(3,'0')}.png"></div>`).join('')+'</div>';
          const contactFile=path.join(preview,'contact.html');fs.writeFileSync(contactFile,markup);
          await contact.goto(pathToFileURL(contactFile).href,{waitUntil:'load'});
          await contact.screenshot({path:path.join(preview,`contact-${String(start/12+1).padStart(2,'0')}.png`),fullPage:true});
        }
        await contact.close();
      }
      delete report.text;
      delete report.links;
      reports.push(report);
      await page.close();
    }
    const guide = fs.readFileSync(path.join(folder, 'AIAE_Agent_Guardrails_and_Evaluation_Guide.html'), 'utf8');
    const evaluatorIds = new Set(guide.match(/\b(?:D[1-6]|\d{2})-[REJ]\d{2}\b/g) || []);
    const passed = reports.every(r => !r.errors.length && !r.actualFontErrors.length && !r.banned.length && !r.duplicateIds.length && !r.brokenAnchors.length && !r.badToc.length && (edition!=='0.1'||!r.badTocTitles.length) && !r.badPageReferences.length && !r.badImages.length && !r.localLinkErrors.length && !r.overflows.length && !r.nonA4.length && !r.clipped.length && !r.inconsistentFonts.length && r.pdfPages===r.pages && Object.values(r.feedback).every(Boolean) && Object.values(r.contracts).every(Boolean)) && evaluatorIds.size === 317;
    const result = { status: passed ? 'passed' : 'failed', uniqueEvaluatorIds: evaluatorIds.size, scope: 'Publication content, retained contracts, navigation, images and print layout only; no implementation or acceptance claim.', reports };
    fs.writeFileSync(path.join(folder, 'publication_validation.json'), JSON.stringify(result, null, 2));
    console.log(JSON.stringify({ status: result.status, uniqueEvaluatorIds: evaluatorIds.size, reports: reports.map(({ layout, ...r }) => r) }, null, 2));
    if (!passed) process.exitCode = 1;
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
