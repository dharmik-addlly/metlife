const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
test('Prototype review opens on a complete gallery before coverage, feedback and approval',()=>{
  const pages=['in-lead-nurturing','jp-newsletter'].flatMap(sys=>['gallery','coverage','feedback'].map(shot=>`design.html?shot=${shot}&sys=${sys}&view=prototype&at=design.done&preview=1&freeze=1&coach=0&u=1`));
  const expression=`(async()=>{
    const q=s=>document.querySelector(s),rect=s=>q(s)?.getBoundingClientRect();
    const gallery=q('.p-proto-tiles-grid'),coverage=q('[data-tour="coverage-matrix"]'),feedback=q('[data-tour="prototype-chat"]'),approval=q('[data-tour="design-gate"]'),rail=q('.p-design-review-rail');
    const follows=(a,b)=>!!(a&&b&&(a.compareDocumentPosition(b)&Node.DOCUMENT_POSITION_FOLLOWING));
    const c=rect('[data-tour="coverage-matrix"]'),r=rect('.p-design-review-rail');
    const tab=[...document.querySelectorAll('.s-viewtabs a')].find(a=>new URL(a.href).searchParams.get('view')==='prototype');
    const result={screens:gallery?.querySelectorAll('.p-proto-tile').length,columns:gallery&&getComputedStyle(gallery).gridTemplateColumns.split(' ').length,unclipped:gallery&&getComputedStyle(gallery).maxHeight==='none',galleryVisible:rect('.p-proto-tiles-grid')?.top<innerHeight,order:follows(gallery,coverage)&&follows(coverage,feedback)&&follows(feedback,approval),coverageAlongsideRail:!!c&&!!r&&Math.abs(c.top-r.top)<12&&c.right<=r.left+2,tabStartsAtGallery:!!tab&&!/T41/.test(tab.href),approvalSigners:approval?.querySelectorAll('.c-signoff__signers li').length,previewLinks:gallery?.querySelectorAll('[data-prototype-preview]').length};
    const shot=new URL(location.href).searchParams.get('shot');
    result.commentsWork=true;result.unchanged=true;
    if(shot==='feedback'){
      const before=JSON.stringify(AIAE.ctx().sys),form=q('form[data-form="design-add-comment"]');
      form.querySelector('[name="text"]').value='Review the confirmation wording on this screen.';form.requestSubmit();await new Promise(r=>setTimeout(r,100));
      const added=q('.p-design-review-comments')?.textContent.includes('Review the confirmation wording');
      q('[data-action="review-resolve"]').click();await new Promise(r=>setTimeout(r,100));
      result.commentsWork=added&&q('.p-design-review-comments')?.textContent.includes('Resolved');result.unchanged=before===JSON.stringify(AIAE.ctx().sys);
    }
    const target=shot==='coverage'?q('[data-tour="coverage-matrix"]'):shot==='feedback'?q('[data-tour="prototype-chat"]'):null;
    if(target){const headers=[...document.querySelectorAll('.s-appbar,.s-sysheader,.s-viewtabs,.s-subhead')].map(e=>e.getBoundingClientRect()).filter(r=>r.height&&r.top>=0&&r.top<innerHeight/2);const offset=Math.max(0,...headers.map(r=>r.bottom))+20;window.scrollTo(0,Math.max(0,scrollY+target.getBoundingClientRect().top-offset));}await new Promise(r=>setTimeout(r,100));
    return result;
  })()`;
  const args=['dev/smoke.js','--fresh','--port','9930','--width','1440','--height','1000','--wait','800','--eval',expression];
  if(process.env.PROTOTYPE_SHOTS)args.push('--shots',process.env.PROTOTYPE_SHOTS);
  const run=spawnSync(process.execPath,[...args,...pages],{cwd:root,encoding:'utf8',timeout:90000,maxBuffer:12000000});
  let rows;try{rows=JSON.parse(run.stdout);}catch{assert.fail(run.stdout.slice(-2500)+run.stderr);}
  if(process.env.PROTOTYPE_EVIDENCE)fs.writeFileSync(process.env.PROTOTYPE_EVIDENCE,JSON.stringify(rows,null,2));
  assert.equal(run.status,0,JSON.stringify(rows.filter(row=>!row.ok)));
  rows.forEach(row=>{const e=row.eval;const expected=row.page.includes('in-lead-nurturing')?10:9;assert.equal(e.screens,expected,JSON.stringify(e));assert.equal(e.columns,3);assert.equal(e.previewLinks,e.screens);assert.equal(e.approvalSigners,1);for(const key of ['unclipped','galleryVisible','order','coverageAlongsideRail','tabStartsAtGallery','commentsWork','unchanged'])assert.equal(e[key],true,`${key}: ${JSON.stringify(e)}`);});
});
