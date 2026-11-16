const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const {chromium} = require('../docs/aiae/india_prototype/node_modules/playwright-core');
const suite = path.resolve(__dirname, '../docs/aiae/blueprint/Four_Document_Suite_V0.1');
const output = '/tmp/aiae-synthetic-scope';
const files = {
  repository: path.join(suite, 'AIAE_Master_Sign_Off.html'),
  reviewed: '/Users/sahilsingh/Documents/AIAE_master_signoff_document/AIAE_Master_Sign_Off.html',
  prd: path.join(suite, '01_AIAE_Product_Requirements.html'),
  tdd: path.join(suite, '04_AIAE_Technical_Details.html'),
  exclusions: path.join(suite, 'AIAE_Out_of_Scope.html'),
};
const policy = {
  excluded: 'Addlly will not create or generate synthetic data.',
  owner: 'MetLife will provide the synthetic datasets required for POC development, testing and the continuous-improvement simulation.',
  included: 'Importing, mapping, validating and using the supplied data remain in scope.',
};

function applySyntheticDataScope(policy) {
  const changes = new Map();
  const record = e => {
    const p = e.closest('section.page');
    changes.set(p.id, {id: p.id, page: Number(p.dataset.page), title: p.querySelector('h1').textContent});
  };
  const scope = document.getElementById('PRD-scope');
  if (scope && !document.getElementById('PRD-synthetic-data-creation')) {
    const row = document.createElement('tr');
    row.id = 'PRD-synthetic-data-creation';
    const heading = document.createElement('th'); heading.scope = 'row'; heading.textContent = 'Synthetic-data creation';
    const body = document.createElement('td'); body.textContent = Object.values(policy).join(' ');
    row.append(heading, body);
    scope.querySelector('tbody').prepend(row); record(row);
  }
  // The standalone register retains its detailed, six-page layout.
  const oos = document.querySelector('section#OOS-PRD-scope');
  // Match the master typography: the older embedded font corrupts PDF search/copy.
  if (oos && !document.getElementById('synthetic-scope-readable-font')) {
    const style = document.createElement('style'); style.id = 'synthetic-scope-readable-font';
    style.textContent = 'html body #document:not(#er1):not(#er2):not(#er3):not(#er4):not(#er5):not(#er6):not(#er7):not(#er8):not(#synthetic-font-override),html body #document:not(#er1):not(#er2):not(#er3):not(#er4):not(#er5):not(#er6):not(#er7):not(#er8):not(#synthetic-font-override) * {font-family:Arial,Helvetica,sans-serif!important}';
    document.head.append(style);
  }
  if (oos && !document.getElementById('OOS-synthetic-data-creation')) {
    const row = document.createElement('tr'); row.id = 'OOS-synthetic-data-creation';
    row.innerHTML = '<th scope="row">Synthetic-data creation</th><td><p><b>Excluded:</b> </p><p class="oos-permitted"><b>MetLife provides:</b> </p><p class="oos-permitted"><b>Included:</b> </p></td>';
    const ps = row.querySelectorAll('p');
    ps[0].append(policy.excluded);
    ps[1].append('Synthetic datasets for POC development, testing and the continuous-improvement simulation.');
    ps[2].append(policy.included);
    oos.querySelector('tbody').prepend(row); record(row);
  }
  const replacements = [
    ['Production data and operations, other markets, regional sharing and platform self-improvement.', 'Synthetic-data creation, production data and operations, other markets, regional sharing and platform self-improvement.'],
    ['Allow synthetic demonstration records for selected journeys;', 'Use MetLife-supplied synthetic demonstration records for selected journeys;'],
    ['Version, source history, permitted fields, rule-based seed if generated, load/reset commands and expected cases. Never derive synthetic records by copying production customers.', 'Record the MetLife-supplied dataset version, source history, permitted fields and generation seed if provided, plus load/reset commands and expected cases. MetLife provides the synthetic data; Addlly does not generate it. Never derive synthetic records by copying production customers.'],
    ['Test Design + Data own synthetic packs;', 'MetLife supplies synthetic packs; Test Design + Data define requirements and validate the supplied packs;'],
    ['MetLife Data/QA supplies an approved example of each pack.', 'MetLife Data/QA supplies the synthetic datasets and an approved example of each pack. Addlly does not generate synthetic data.'],
  ];
  for (const [from, to] of replacements) {
    for (const e of document.querySelectorAll('.content p,.content td,.content dd')) {
      if (e.querySelector('p,td,dd') || !e.textContent.includes(from)) continue;
      const walker = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
      let node, replaced = false;
      while ((node = walker.nextNode())) {
        if (node.textContent.includes(from)) {node.textContent = node.textContent.replace(from, to); replaced = true; break;}
      }
      if (!replaced) throw Error('Replacement crosses markup: ' + from);
      record(e);
    }
  }
  return [...changes.values()];
}

async function main() {
  fs.mkdirSync(path.join(output, 'before'), {recursive: true});
  const browser = await chromium.launch({headless: true, executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
  const report = {date: '2026-11-16', version: '0.2', policy, documents: {}};
  try {
    for (const [label, file] of Object.entries(files)) {
      if (process.argv.length > 2 && !process.argv.slice(2).includes(label)) continue;
      for (const ext of ['html','pdf']) {
        const backup = path.join(output, 'before', label + '.' + ext);
        if (!fs.existsSync(backup)) fs.copyFileSync(file.replace(/html$/,ext), backup);
      }
      const page = await browser.newPage({viewport: {width: 1300,height: 1400},deviceScaleFactor: 1.4});
      await page.goto('file://' + file); await page.evaluate(() => document.fonts.ready);
      const baseline = await page.evaluate(() => ({
        ids: [...document.querySelectorAll('[id]')].map(e=>e.id),
        pages: [...document.querySelectorAll('main>section.page')].map(p=>({id:p.id,html:p.querySelector('.content').innerHTML})),
        charts: [...document.querySelectorAll('svg')].map(e=>e.outerHTML),
      }));
      const changes = await page.evaluate(applySyntheticDataScope, policy);
      if (!changes.length) throw Error('No updates: ' + label);
      const integrity = await page.evaluate(({baseline,changes})=>({
        missingIDs: baseline.ids.filter(id=>!document.getElementById(id)),
        unexpectedChanges: baseline.pages.filter(p=>!changes.some(c=>c.id===p.id)&&p.html!==document.getElementById(p.id)?.querySelector('.content').innerHTML).map(p=>p.id),
        diagramsUnchanged: JSON.stringify(baseline.charts)===JSON.stringify([...document.querySelectorAll('svg')].map(e=>e.outerHTML)),
        pageCountUnchanged: baseline.pages.length===document.querySelectorAll('main>section.page').length,
      }),{baseline,changes});
      if (integrity.missingIDs.length||integrity.unexpectedChanges.length||!integrity.diagramsUnchanged||!integrity.pageCountUnchanged) throw Error(JSON.stringify(integrity));
      const updated = await page.content();
      await page.evaluate(applySyntheticDataScope,policy);
      if (await page.content()!==updated) throw Error('Not idempotent: '+label);
      const media = {};
      for (const mode of ['screen','print']) {
        await page.emulateMedia({media:mode});
        media[mode] = await page.evaluate(changes=> {
          const errors=[],layout=[];
          const targets=document.getElementById('synthetic-scope-readable-font')?[...document.querySelectorAll('main>section.page')].map(p=>({id:p.id})):changes;
          for(const {id} of targets) {
            const p=document.getElementById(id),c=p.querySelector('.content'),footer=p.querySelector('.pf').getBoundingClientRect();
            const nodes=[c,...c.querySelectorAll('*')].filter(e=>!e.closest('svg')&&e.getBoundingClientRect().width&&e.getBoundingClientRect().height&&getComputedStyle(e).visibility!=='hidden');
            const bottom=Math.max(...nodes.map(e=>e.getBoundingClientRect().bottom));
            const clipped=nodes.filter(e=>/hidden|clip/.test(getComputedStyle(e).overflow)&&(e.scrollHeight-e.clientHeight>3||e.scrollWidth-e.clientWidth>3));
            const result={id,page:Number(p.dataset.page),clearanceMM:(footer.top-bottom)*25.4/96};layout.push(result);
            if(bottom>footer.top-3||clipped.length||p.scrollWidth-p.clientWidth>2||p.scrollHeight-p.clientHeight>2)errors.push({...result,clipped:clipped.map(e=>e.tagName)});
          }
          const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
          return {layout,errors,duplicateIDs:ids.filter((id,i)=>ids.indexOf(id)!==i),brokenLinks:[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a=>a.hash)};
        },changes);
      }
      const result={file,pages:baseline.pages.length,changes,integrity,media};
      fs.writeFileSync(path.join(output,label+'-validation.json'),JSON.stringify(result,null,2));
      if(Object.values(media).some(r=>r.errors.length||r.duplicateIDs.length||r.brokenLinks.length)) throw Error(label+' layout '+JSON.stringify(media));
      fs.writeFileSync(path.join(output,label+'.html'),updated);
      for(const {id} of media.print.layout) await page.locator('#'+id).screenshot({path:path.join(output,label+'-'+id+'.png')});
      await page.pdf({path:path.join(output,label+'.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false,tagged:true,outline:true,timeout:120000});
      result.htmlSHA256=crypto.createHash('sha256').update(updated).digest('hex');
      report.documents[label]=result;
      console.log(JSON.stringify({label,pages:result.pages,changes,layout:media.print.layout}));
      await page.close();
    }
  } finally {await browser.close();}
  const reportPath=path.join(output,'validation.json');
  if(process.argv.length>2 && fs.existsSync(reportPath)) report.documents={...JSON.parse(fs.readFileSync(reportPath,'utf8')).documents,...report.documents};
  fs.writeFileSync(reportPath,JSON.stringify(report,null,2));
}
module.exports={applySyntheticDataScope,policy,files,output};
if(require.main===module)main().catch(e=>{console.error(e);process.exit(1)});
