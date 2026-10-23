/** Copy the approved standalone flow verbatim into printable blueprint pages.
 * Run after editing the standalone HTML, then run validate-blueprint.cjs --pdf.
 * Shadow DOM keeps the source design independent of blueprint stylesheet overrides.
 */
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {chromium}=require(path.resolve(__dirname,'../../../india_prototype/node_modules/playwright-core'));
const folder=path.resolve(__dirname,'..');
const source=path.join(folder,'AIAE Complete Delivery Lifecycle Flow v2.1.html');
const target=path.join(folder,'AIAE Lead Nurturing Platform – Regional Pilot Blueprint v2.1.html');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1400,height:900}});
  await page.goto(pathToFileURL(source).href);
  const snapshot=await page.evaluate(()=>({css:document.querySelector('style').textContent,legend:document.querySelector('.legend').outerHTML,cards:[...document.querySelectorAll('#horizontalTrack .h-stage')].map(e=>e.outerHTML),final:document.querySelector('.final-outcome').outerHTML}));
  if(snapshot.cards.length!==17)throw Error('Expected the complete 17-stage source flow');
  snapshot.sha256=crypto.createHash('sha256').update(fs.readFileSync(source)).digest('hex');
  // Only page framing changes; stage markup, wording, colours and typography are copied as-is.
  snapshot.css=snapshot.css.replace(':root{',':host{').replace('body{',':host{').replace(/^@media print\{.*$/m,'');
  const payload=JSON.stringify(snapshot).replaceAll('</','<\\/');
  const block=`<style id="exact-lifecycle-page-style">
.page.lifecycle-exact-page .content{margin:0!important;padding:0!important;height:auto!important;max-height:none!important}
.lifecycle-exact-title{font:700 16pt/1.15 "Segoe UI",Arial,sans-serif!important;margin:0 0 2mm!important;color:#103f59}
.lifecycle-exact-caption{font:9pt/1.25 "Segoe UI",Arial,sans-serif!important;margin:0 0 2mm!important;color:#55717f}
.lifecycle-source-host{display:block;width:100%;margin:0}
.lifecycle-exact-page .pf>span:first-child{max-width:70%;font-size:7pt}
</style>
<script id="exact-lifecycle-flow">(()=>{
const snapshot=${payload};
document.querySelectorAll('section[data-page^="33b-flow"]').forEach(page=>page.remove());
const first=document.querySelector('section[data-page="33b"]');
const header=first.querySelector('.ph').outerHTML,footer=first.querySelector('.pf').outerHTML;
const groups=[];for(let i=0;i<snapshot.cards.length;i+=3)groups.push(snapshot.cards.slice(i,i+3));
let previous=first;
groups.forEach((cards,index)=>{
 const page=index===0?first:document.createElement('section');page.className='page land lifecycle-exact-page';
 if(index)page.dataset.page='33b-flow'+(index+1);
 const start=index*3+1,end=Math.min(start+2,17);
 page.innerHTML=header+'<div class="content"><h2 class="lifecycle-exact-title">4.3.2 Complete delivery lifecycle · '+(index+1)+' of '+groups.length+'</h2><p class="lifecycle-exact-caption">Stages '+String(start).padStart(2,'0')+'–'+String(end).padStart(2,'0')+' · '+(index===0?'Start here; follow the connected flow across these six pages.':'Continued from the previous page.')+'</p><div class="lifecycle-source-host"></div></div>'+footer;
 if(index)previous.after(page);previous=page;
 const host=page.querySelector('.lifecycle-source-host');host.dataset.sourceHash=snapshot.sha256;
 const root=host.attachShadow({mode:'open'});
 root.innerHTML='<style>'+snapshot.css+'\\n:host{display:block;background:white;font-size:16px;line-height:normal}.legend{margin:0 0 8px;padding:6px 10px}.horizontal-track{grid-template-columns:repeat('+cards.length+',260px);justify-content:center;gap:12px}.final-outcome{margin:10px 0 0;font-size:11px;padding:7px}.page-continue{margin:9px 0 0;color:#55717f;text-align:right;font:600 11px Arial,sans-serif}</style>'+snapshot.legend+'<div class="horizontal-track">'+cards.join('')+'</div>'+(index===groups.length-1?snapshot.final:'<p class="page-continue">Continue → stage '+String(end+1).padStart(2,'0')+' on the next page</p>');
 page.querySelector('.pf>span:first-child').textContent='4.3.2 · Complete delivery lifecycle · stages '+start+'–'+end;
});
})();</script>`;
  let html=fs.readFileSync(target,'utf8');
  html=html.replace(/<style id="exact-lifecycle-page-style">[\s\S]*?<script id="exact-lifecycle-flow">[\s\S]*?<\/script>\n?/,'');
  const marker='<script id="final-page-numbering">';if(!html.includes(marker))throw Error('Missing page-numbering marker');
  fs.writeFileSync(target,html.replace(marker,block+'\n'+marker));
  console.log('Embedded all 17 unchanged source stages across 6 landscape pages. Source SHA256: '+snapshot.sha256);
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
