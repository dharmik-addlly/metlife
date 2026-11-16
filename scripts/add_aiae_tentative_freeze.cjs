const fs=require('fs'),path=require('path');
const {chromium}=require('../docs/aiae/india_prototype/node_modules/playwright-core');
const suite=path.resolve(__dirname,'../docs/aiae/blueprint/Four_Document_Suite_V0.1');
const external='/Users/sahilsingh/Documents/AIAE_master_signoff_document';
const output='/tmp/aiae-tentative-freeze';
const files={repository:path.join(suite,'AIAE_Master_Sign_Off.html'),reviewed:path.join(external,'AIAE_Master_Sign_Off.html'),brd:path.join(suite,'02_AIAE_Business_Requirements.html')};
const freeze={start:'2026-12-21',end:'2026-12-31',label:'Tentative code freeze',heading:'Tentative December code freeze: 21–31 December 2026',copy:'The delivery plan includes this tentative window for planning purposes.'};
const prefix='html body #document:not(#er1):not(#er2):not(#er3):not(#er4):not(#er5):not(#er6):not(#er7):not(#er8):not(#gantt-override):not(#clarity-override)';
const css=`
${prefix} > .gantt-scenario-page {
 & .content {padding-top:1.5mm!important;}
 & .content > .gantt-kicker {margin-bottom:1mm!important;}
 & .content > h1 {font-size:19pt!important;margin-bottom:1mm!important;}
 & .content > .intro {margin-bottom:1mm!important;}
 & .gantt-facts {margin-bottom:1mm!important;padding-top:.5mm!important;padding-bottom:.5mm!important;}
 & .gantt-legend {margin-bottom:1mm!important;gap:6mm!important;}
 & .gantt-legend .key.freeze {background:#f7dfa5!important;border:1px solid #c59840!important;}
 & .gantt-notes {margin-top:.5mm!important;padding-top:1mm!important;}
 & .gantt-notes [data-tentative-freeze-note] {color:#765019!important;}
}
${prefix} > .gantt-summary-page [data-tentative-freeze-note] > b {color:#765019!important;}
`;

// Browser-side postprocessor; no approval, restriction or schedule shift is added.
function applyTentativeFreeze({freeze,css}){
 const q=(s,r=document)=>[...r.querySelectorAll(s)];
 const note=()=>{const p=document.createElement('p');p.dataset.tentativeFreezeNote='true';const b=document.createElement('b');b.textContent=freeze.heading+'.';p.append(b,document.createTextNode(' '+freeze.copy));return p;};
 const summary=document.getElementById('BRD-DELIVERY-SCENARIOS');
 if(!summary)throw Error('Delivery summary missing');
 let style=document.getElementById('aiae-tentative-freeze-style');if(!style){style=document.createElement('style');style.id='aiae-tentative-freeze-style';document.head.append(style);}style.textContent=css;
 q('[data-tentative-freeze-note]',summary).forEach(e=>e.remove());
 const summaryNotes=summary.querySelector('.gantt-summary-note');
 if(!summaryNotes)throw Error('Delivery summary notes missing');
 summaryNotes.prepend(note());
 const changes=[{id:summary.id,page:Number(summary.dataset.page),addition:freeze.heading+'. '+freeze.copy}];
 const svgElement=(tag,attrs,text)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v]of Object.entries(attrs))e.setAttribute(k,String(v));if(text)e.textContent=text;return e;};
 for(const id of ['BRD-GANTT-2026-11-16','BRD-GANTT-2026-11-23']){
  const page=document.getElementById(id),svg=page?.querySelector('.gantt-chart svg');if(!svg)throw Error('Scenario chart missing: '+id);
  q('[data-tentative-freeze-svg]',svg).forEach(e=>e.remove());
  q('[data-tentative-freeze-legend],[data-tentative-freeze-note]',page).forEach(e=>e.remove());
  const groups=q('g[data-workstream]',svg),headers=q(':scope > rect',svg).filter(e=>Number(e.getAttribute('y')||0)===0&&Number(e.getAttribute('height'))===78);
  if(groups.length!==12||headers.length<7)throw Error('Unexpected chart layout: '+id);
  const left=Math.min(...headers.map(e=>Number(e.getAttribute('x'))));
  const right=Math.max(...headers.map(e=>Number(e.getAttribute('x'))+Number(e.getAttribute('width'))));
  const dayWidth=(right-left)/(headers.length*7),day=86400000;
  const start=Date.parse(groups[0].dataset.start+'T00:00:00Z');
  const x=left+(Date.parse(freeze.start+'T00:00:00Z')-start)/day*dayWidth;
  const width=((Date.parse(freeze.end+'T00:00:00Z')-Date.parse(freeze.start+'T00:00:00Z'))/day+1)*dayWidth;
  if(x<left||x+width>right)throw Error('Freeze window outside chart');
  const round=n=>Number(n.toFixed(3));
  // Insert above each row background and below its original labels and task bar.
  for(const g of groups){
   const row=q(':scope > rect',g).find(e=>Number(e.getAttribute('x'))===0&&Number(e.getAttribute('width'))===1400);
   if(!row)throw Error('Workstream background missing');
   const overlay=svgElement('rect',{'data-tentative-freeze-svg':'band',x:round(x),y:row.getAttribute('y'),width:round(width),height:row.getAttribute('height'),fill:'#f7dfa5','fill-opacity':'.62','pointer-events':'none'});
   g.insertBefore(overlay,g.querySelector('text'));
  }
  svg.setAttribute('viewBox','0 0 1400 640');
  const row=svgElement('g',{'data-tentative-freeze-svg':'row','data-planning-constraint':'december-code-freeze','data-start':freeze.start,'data-end':freeze.end,'data-status':'tentative'});
  row.append(svgElement('title',{},'December code freeze: 21–31 December 2026; tentative planning window.'),
   svgElement('rect',{x:0,y:594,width:1400,height:43,fill:'#fffcf5'}),
   svgElement('text',{x:12,y:612,'font-size':17,'font-weight':600,fill:'#765019'},'December code freeze'),
   svgElement('text',{x:12,y:629,'font-size':15,fill:'#765019'},'Tentative'),
   svgElement('text',{x:330,y:620,'font-size':16,fill:'#765019'},'21 Dec – 31 Dec 2026'),
   svgElement('rect',{x:round(x),y:606,width:round(width),height:23,rx:4,fill:'#f7dfa5',stroke:'#c59840','stroke-width':1}),
   svgElement('text',{x:round(x+width/2),y:622,'font-size':15,'font-weight':600,'text-anchor':'middle',fill:'#765019'},freeze.label),
   svgElement('line',{x1:0,x2:1400,y1:637,y2:637,stroke:'#dbe5ec'}));
  svg.append(row);
  const boundaries=svgElement('g',{'data-tentative-freeze-svg':'boundaries','pointer-events':'none'});
  for(const edge of [x,x+width])boundaries.append(svgElement('line',{x1:round(edge),x2:round(edge),y1:78,y2:637,stroke:'#c59840','stroke-width':1,'stroke-dasharray':'4 4',opacity:'.75'}));
  svg.append(boundaries);
  const descID=id+'-freeze-description',desc=svgElement('desc',{id:descID,'data-tentative-freeze-svg':'description'},freeze.heading+'. '+freeze.copy);
  svg.append(desc);svg.setAttribute('aria-describedby',descID);
  const legend=document.createElement('span');legend.dataset.tentativeFreezeLegend='true';legend.innerHTML='<i class="key freeze" aria-hidden="true"></i>';legend.append(document.createTextNode(freeze.label));page.querySelector('.gantt-legend').append(legend);
  page.querySelector('.gantt-notes').append(note());
  changes.push({id,page:Number(page.dataset.page),start:freeze.start,end:freeze.end,status:'Tentative',x:round(x),width:round(width),dayWidth:round(dayWidth),timelineLeft:left,timelineRight:right});
 }
 return {changes,pages:q('main>section.page').length};
}

async function main(){
 fs.mkdirSync(path.join(output,'before'),{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
 try{for(const [label,file]of Object.entries(files)){
  for(const ext of ['html','pdf']){const src=file.replace(/html$/,ext),backup=path.join(output,'before',label+'.'+ext);if(!fs.existsSync(backup))fs.copyFileSync(src,backup);}
  const p=await browser.newPage({viewport:{width:1300,height:1400},deviceScaleFactor:1.4});await p.goto('file://'+file);await p.evaluate(()=>document.fonts.ready);
  const baseline=await p.evaluate(()=>{
   const q=(s,r=document)=>[...r.querySelectorAll(s)],clean=e=>{const c=e.cloneNode(true);q('[data-tentative-freeze-svg],[data-tentative-freeze-note],[data-tentative-freeze-legend]',c).forEach(n=>n.remove());return c;};return{ids:q('[id]').map(e=>e.id),pages:q('main>section.page').map(p=>({id:p.id,html:clean(p.querySelector('.content')).innerHTML})),workstreams:q('g[data-workstream]').map(g=>clean(g).outerHTML)};
  });
  const audit=await p.evaluate(applyTentativeFreeze,{freeze,css});
  const integrity=await p.evaluate(({baseline})=>{
   const q=(s,r=document)=>[...r.querySelectorAll(s)],expected=new Set(['BRD-DELIVERY-SCENARIOS','BRD-GANTT-2026-11-16','BRD-GANTT-2026-11-23']);
   const actual=q('g[data-workstream]').map(g=>{const c=g.cloneNode(true);q('[data-tentative-freeze-svg]',c).forEach(e=>e.remove());return c.outerHTML;});
   return{missingIDs:baseline.ids.filter(id=>!document.getElementById(id)),unexpectedChanges:baseline.pages.filter(p=>!expected.has(p.id)&&p.html!==document.getElementById(p.id)?.querySelector('.content').innerHTML).map(p=>p.id),workstreamsUnchanged:JSON.stringify(actual)===JSON.stringify(baseline.workstreams),originalTextPreserved:baseline.pages.filter(p=>expected.has(p.id)).every(p=>{const old=new DOMParser().parseFromString(p.html,'text/html').body,current=document.getElementById(p.id).querySelector('.content').cloneNode(true);q('[data-tentative-freeze-svg],[data-tentative-freeze-note],[data-tentative-freeze-legend]',current).forEach(e=>e.remove());return old.textContent.replace(/\s+/g,' ').trim()===current.textContent.replace(/\s+/g,' ').trim();})};
  },{baseline});
  if(integrity.missingIDs.length||integrity.unexpectedChanges.length||!integrity.workstreamsUnchanged||!integrity.originalTextPreserved)throw Error(label+' content integrity: '+JSON.stringify(integrity));
  const html=await p.content();await p.evaluate(applyTentativeFreeze,{freeze,css});if(await p.content()!==html)throw Error('Freeze update is not idempotent');
  const validation={...audit,integrity,media:{}};
  for(const media of ['screen','print']){
   await p.emulateMedia({media});
   validation.media[media]=await p.evaluate(()=>{
    const q=(s,r=document)=>[...r.querySelectorAll(s)],pages=q('main>section.page'),ids=q('[id]').map(e=>e.id),errors=[],layout=[];
    for(const [i,p]of pages.entries()){
     const c=p.querySelector('.content'),nodes=[c,...q('*',c)].filter(e=>!e.closest('svg')&&!['SCRIPT','STYLE'].includes(e.tagName)&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden'&&e.getBoundingClientRect().width&&e.getBoundingClientRect().height),footer=p.querySelector('.pf').getBoundingClientRect(),bottom=Math.max(...nodes.map(e=>e.getBoundingClientRect().bottom));
     const clipped=nodes.filter(e=>/hidden|clip/.test(getComputedStyle(e).overflow)&&(e.scrollHeight-e.clientHeight>3||e.scrollWidth-e.clientWidth>3));
     if(bottom>footer.top-3||clipped.length||p.scrollWidth-p.clientWidth>2||p.scrollHeight-p.clientHeight>2)errors.push({id:p.id,page:i+1,clearanceMM:(footer.top-bottom)*25.4/96,clipped:clipped.map(e=>e.tagName)});
     if(['BRD-DELIVERY-SCENARIOS','BRD-GANTT-2026-11-16','BRD-GANTT-2026-11-23'].includes(p.id))layout.push({id:p.id,page:i+1,clearanceMM:(footer.top-bottom)*25.4/96});
    }
    const svgErrors=[];for(const svg of q('.gantt-chart svg'))for(const t of q('text',svg)){const b=t.getBBox();if(b.x<0||b.y<0||b.x+b.width>1400||b.y+b.height>640)svgErrors.push(t.textContent);if(t.closest('g[data-planning-constraint]')&&Number(t.getAttribute('x'))===330&&b.x+b.width>505)svgErrors.push('Date column: '+t.textContent);}
    return{pages:pages.length,errors,svgErrors,layout,duplicateIDs:ids.filter((id,i)=>ids.indexOf(id)!==i),brokenLinks:q('a[href^="#"]').filter(a=>!document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a=>a.hash),badFooters:pages.filter((p,i)=>p.querySelector('.pf').textContent!==`Page ${i+1} of ${pages.length}`).map(p=>p.id),badReferences:q('.ref-page[data-target]').filter(e=>e.textContent!==document.getElementById(e.dataset.target)?.closest('section.page')?.dataset.page).map(e=>e.dataset.target)};
   });
  }
  fs.writeFileSync(path.join(output,label+'-validation.json'),JSON.stringify(validation,null,2));
  if(Object.values(validation.media).some(r=>['errors','svgErrors','duplicateIDs','brokenLinks','badFooters','badReferences'].some(k=>r[k].length)))throw Error(label+' layout: '+JSON.stringify(validation.media));
  fs.writeFileSync(path.join(output,label+'.html'),await p.content());
  for(const item of audit.changes)await p.locator('#'+item.id).screenshot({path:path.join(output,label+'-'+item.id+'.png')});
  await p.pdf({path:path.join(output,label+'.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false,tagged:true,outline:true,timeout:120000});
  console.log(JSON.stringify({label,pages:audit.pages,changes:audit.changes,checks:validation.media}));await p.close();
 }}finally{await browser.close();}
}
module.exports={applyTentativeFreeze,freeze,css,files,output};
if(require.main===module)main().catch(e=>{console.error(e);process.exit(1)});
