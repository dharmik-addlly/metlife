/** Select bounded print typography and cell spacing using the rendered A4 page. */
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('../docs/aiae/india_prototype/node_modules/playwright-core');

(async () => {
  const folder = path.resolve(process.argv[2]);
  const browser = await chromium.launch({headless:true, executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
  const reports = [];
  try {
    for (const name of ['AIAE_Regional_Platform_Blueprint_V0.1.html', 'AIAE_Blueprint_V0.1_Executive_Summary.html']) {
      const page = await browser.newPage({viewport:{width:1100,height:1250}});
      await page.goto(pathToFileURL(path.join(folder,name)).href,{waitUntil:'load'});
      await page.evaluate(() => document.fonts.ready);
      await page.emulateMedia({media:'print'});
      const pages = await page.evaluate(() => {
        const profiles = [
          {name:'expanded',body:11,cell:10.5,line:1.5,padding:3.2,paragraph:3.2},
          {name:'readable',body:10.5,cell:10,line:1.48,padding:2.7,paragraph:3},
          {name:'balanced',body:10,cell:9.5,line:1.45,padding:2.3,paragraph:2.7},
          {name:'light',body:10,cell:9.3,line:1.43,padding:2.3,paragraph:2.6},
        ];
        const mm = 96/25.4;
        const results = [];
        for (const section of document.querySelectorAll('main#document>section.page')) {
          if (section.id === 'baseline-1') continue;
          const content = section.querySelector('.content');
          const footer = section.querySelector('footer');
          const elements = [...content.querySelectorAll('*')].filter(e=>e instanceof HTMLElement && !e.closest('svg'));
          const snapshot = new Map(elements.map(e=>[e,e.getAttribute('style')]));
          const reset = () => snapshot.forEach((style,e)=>style===null ? e.removeAttribute('style') : e.setAttribute('style',style));
          const measure = () => {
            const bottom = Math.max(content.getBoundingClientRect().bottom,...elements.map(e=>e.getBoundingClientRect().bottom));
            const clearance = footer.getBoundingClientRect().top-bottom;
            const clipped = elements.some(e=>/hidden|clip/.test(getComputedStyle(e).overflow) && (e.scrollHeight-e.clientHeight>3 || e.scrollWidth-e.clientWidth>3));
            return {clearance,clipped,overflow:section.scrollHeight-section.clientHeight>3 || section.scrollWidth-section.clientWidth>3};
          };
          const before = measure();
          let choice = null;
          // Dense pages keep their type size; reclaim only surplus spacing.
          const compact = factor => {
            for (const e of elements) {
              const style = getComputedStyle(e);
              const cell = e.matches('td,th');
              const block = e.matches('p,h1,h2,h3,h4,table,figure,section,div,ul,ol');
              if (cell || block) {
                for (const side of ['top','bottom']) {
                  for (const kind of ['margin','padding']) {
                    const key = kind+side[0].toUpperCase()+side.slice(1);
                    const value = parseFloat(style[key]);
                    const minimum = kind==='padding' && cell ? mm : 0;
                    if (value>minimum) e.style.setProperty(kind+'-'+side,Math.max(minimum,value*factor)+'px','important');
                  }
                }
              }
              if (/grid|flex/.test(style.display)) {
                const gap = parseFloat(style.rowGap);
                if (gap>mm) e.style.setProperty('row-gap',Math.max(mm,gap*factor)+'px','important');
              }
            }
          };
          const apply = profile => {
            for (const e of elements) {
              if (e.matches('.story-kicker,.source-caption,.reference-anchor,figcaption') || e.closest('.source-caption,figcaption')) continue;
              const style = getComputedStyle(e);
              const isCell = e.matches('td,th');
              const isText = e.matches('p,li,dt,dd') || (e.matches('span') && !e.children.length && e.textContent.trim().length>18);
              if (isCell || isText) {
                const target = (isCell ? profile.cell : profile.body)*96/72;
                e.style.setProperty('font-size',Math.max(parseFloat(style.fontSize),target)+'px','important');
                const line = parseFloat(style.lineHeight)/parseFloat(style.fontSize);
                e.style.setProperty('line-height',String(Math.max(Number.isFinite(line)?line:1.4,profile.line)),'important');
              }
              if (isCell) {
                if (/^(?:G|R)\d{2}$/.test(e.textContent.trim())) e.style.setProperty('white-space','nowrap','important');
                for (const side of ['top','bottom']) e.style.setProperty('padding-'+side,Math.max(parseFloat(style['padding'+side[0].toUpperCase()+side.slice(1)]),profile.padding*mm)+'px','important');
              }
              if (e.matches('p') && parseFloat(style.marginBottom)>0) e.style.setProperty('margin-bottom',Math.max(parseFloat(style.marginBottom),profile.paragraph*mm)+'px','important');
            }
          };
          if (before.clearance>120) {
            for (const profile of profiles) {
              reset(); apply(profile);
              const candidate = measure();
              if (!candidate.clipped && !candidate.overflow && candidate.clearance>=24 && candidate.clearance<before.clearance && (!choice || candidate.clearance<choice.clearance)) choice={...profile,...candidate};
            }
          }
          reset();
          if (choice) {apply(choice);section.dataset.layout=choice.name;}
          if (!choice && (before.clearance<24 || before.overflow)) {
            for (const factor of [.85,.7,.55]) {
              reset(); compact(factor);
              const candidate=measure();
              if (!candidate.clipped && !candidate.overflow && candidate.clearance>=24) {
                choice={name:'compact-spacing',factor,...candidate};
                section.dataset.layout=choice.name;
                break;
              }
            }
            if (!choice) reset();
          }
          const after = measure();
          results.push({id:section.id,profile:choice?.name || 'original',before:Math.round(before.clearance),after:Math.round(after.clearance)});
        }
        return results;
      });
      fs.writeFileSync(path.join(folder,name),await page.content());
      reports.push({name,pages});
      await page.close();
    }
    fs.writeFileSync(path.join(folder,'layout_balance.json'),JSON.stringify({scope:'Bounded typography and spacing, including spacing-only compression for dense pages; no filler, stretched panels or reduced text sizes.',reports},null,2));
    console.log(JSON.stringify(reports.map(r=>({name:r.name,rebalanced:r.pages.filter(p=>p.profile!=='original').length,remainingLargeGaps:r.pages.filter(p=>p.after>200).length}))));
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
