const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { spawnSync } = require('node:child_process');
const root = path.resolve(__dirname, '..');
function browser(expression, page, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--acknowledge-setup', '--fresh', '--port', String(port), '--wait', '500', '--eval', expression, page],
    { cwd: root, encoding: 'utf8', maxBuffer: 8 * 1024 * 1024, timeout: 60000 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const report = JSON.parse(run.stdout)[0];
  assert.deepEqual(report.errors, []);
  assert.deepEqual(report.warnings, []);
  assert.equal(report.eval.evalError, undefined, JSON.stringify(report.eval));
  return report.eval;
}
const initial = 'context.html?sys=jp-newsletter&view=conversation&at=setup.created&u=1&coach=0';

test('reference originals are byte-identical and every downloadable sample is a valid DOCX', () => {
  const names = ['Asia_Lead_Management_BRD_v0.6_5th Nov_AG.docx', 'Market_Validation_Approach_v0.6_5th Nov_AG.docx', 'Market_Validation_Request_v0.6_5th Nov_AG.docx'];
  const digest = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
  names.forEach(name => assert.equal(digest(path.join(root, 'assets/documents/japan', name)), digest(path.join(root, '..', name))));
  const run = spawnSync('python3', ['-c', `from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as E
files=list(Path('assets/documents/japan').glob('*.docx'))
assert len(files)==9
for file in files:
 with ZipFile(file) as z:
  assert z.testzip() is None
  E.fromstring(z.read('word/document.xml'))
  if '_SAMPLE' in file.name:
   assert 'Working sample for Japan review' in z.read('word/document.xml').decode()
print('9 valid DOCX files')`], { cwd: root, encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr);
});

test('questions cite real sections; requirements, ER records and task dependencies cover the BRD workflow', () => {
  const result = browser(`(() => {
    const A=AIAE, s=A.ctx().sys, c=A.content(s,'context'), data=A.content(s,'data'), plan=A.content(s,'plan');
    const questions=s.context.clarifications, reqs=A.content(s,'requirements').items;
    const citations=questions.flatMap(q=>q.cites).every(c=>A.document(c.docId)?.sections.some(s=>s.id===c.section));
    const fields=new Set(data.entities.flatMap(e=>e.fields.map(f=>e.id+'.'+f.id)));
    const refsValid=data.entities.every(e=>e.fields.every(f=>!f.fk||fields.has(f.fk)));
    const ordered=new Set(); const dag=plan.tasks.every(t=>{const ok=t.deps.every(d=>ordered.has(d));ordered.add(t.id);return ok;});
    const covered=reqs.every(r=>plan.tasks.some(t=>t.reqs.includes(r.id))&&plan.scenarios.some(sc=>sc.req===r.id));
    return {count:questions.length,citations,refsValid,dag,covered,sourceCount:s.context.sources.length,
      originals:s.context.sources.filter(source=>A.document(source.docId)?.original).length,
      proposedOutcomes:['application','policy_outcome','customer','review_decision'].every(id=>data.entities.some(e=>e.id===id)),
      guidance:[...document.querySelectorAll('[data-clarification] textarea')].every(t=>!!document.getElementById(t.getAttribute('aria-describedby'))),
      sequential:[...document.querySelectorAll('.p-context-clarification__num')].every((el,i)=>Number(el.textContent)===i+1)};
  })()`, initial, 9830);
  assert.deepEqual(result, {count:12,citations:true,refsValid:true,dag:true,covered:true,sourceCount:9,originals:3,proposedOutcomes:true,guidance:true,sequential:true});
});

test('upgrading old questions preserves answers, uploaded files and approved document history', () => {
  const result = browser(`(() => {
    const A=AIAE,s=A.ctx().sys,c=s.context;
    const old={id:'clarify-readiness',text:'Old POC question',answer:'Use the approved advisor queue',answerLabel:'Use the approved advisor queue',status:'answered',at:123};
    c.clarifications=[old];c.clarificationVersions=[{number:1,questions:[JSON.parse(JSON.stringify(old))]}];
    c.sources.push({id:'user-file',name:'local-notes.txt',text:'Do not lose my uploaded note',status:'read'});
    const history=JSON.stringify(c.clarificationVersions),upload=JSON.stringify(c.sources.at(-1));
    c.approvedUnderstanding={version:1,document:{summary:'Historical approved scope'}};const approved=JSON.stringify(c.approvedUnderstanding);
    const first=A.contextKit.refreshClarifications(s),second=A.contextKit.refreshClarifications(s);
    return {first,second,history:JSON.stringify(c.clarificationVersions)===history,upload:JSON.stringify(c.sources.find(x=>x.id==='user-file'))===upload,
      approved:JSON.stringify(c.approvedUnderstanding)===approved,notRelabelled:c.clarifications.every(q=>q.status==='pending'&&!q.answer),count:c.clarifications.length};
  })()`, initial, 9831);
  assert.deepEqual(result, {first:true,second:false,history:true,upload:true,approved:true,notRelabelled:true,count:12});
});

test('twelve clarifications use only the Market Validation Request and retain all thirteen earlier answers', () => {
  const result = browser(`(() => {
    const A=AIAE,s=A.ctx().sys,K=A.contextKit,c=s.context;
    const expected=['brd-entry','brd-customer','brd-permission','brd-data','brd-gates','brd-measures','brd-readiness','brd-allocation','brd-follow-up','brd-duplicates','brd-outcome-reporting','brd-process-gaps'];
    const sourceOnly=c.clarifications.every(q=>q.cites.length&&q.cites.every(cite=>cite.docId==='doc-validation-request')&&q.validationRefs.length);
    const noPoc=c.clarifications.every(q=>!/(POC|JP_|80|0–1|three follow-ups)/i.test([q.text,q.why,q.hint].join(' ')));
    const shown=[...document.querySelectorAll('[data-form=ctx-clarifications] [data-clarification]')].map(row=>row.dataset.clarification);
    const questionSource=[...document.querySelectorAll('.ctx-clarification-inputs [data-doc]')].map(el=>el.dataset.doc);
    const ids=['brd-scope','brd-entry','brd-identity','brd-data','brd-permission','brd-contact','brd-qualification','brd-gates','brd-customer','brd-outcomes','brd-dormancy','brd-measures','brd-privacy'];
    c.clarifications=ids.map((id,i)=>({id,text:'Earlier question '+i,answer:'Earlier answer '+i,answerLabel:'Earlier answer '+i,status:'answered',referenceVersion:'japan-brd-20261126-2',at:123}));
    c.clarificationVersions=[{number:3,questions:A.util.clone(c.clarifications)}];
    const history=JSON.stringify(c.clarificationVersions),sources=JSON.stringify(c.sources);
    c.packageQuestions=[{id:'earlier-review',text:'Earlier review feedback',answer:'Keep this feedback',status:'answered'}];
    const feedback=JSON.stringify(c.packageQuestions);
    K.refreshClarifications(s);A.rerender();
    return {sourceOnly,noPoc,shown,questionSource,historyPreserved:history===JSON.stringify(c.clarificationVersions),
      oldAnswers:c.clarificationVersions[0].questions.length,current:c.clarifications.length,clean:c.clarifications.every(q=>q.status==='pending'&&!q.answer),
      stillTwelve:document.querySelectorAll('[data-clarification]').length===12,
      feedbackPreserved:feedback===JSON.stringify(c.packageQuestions),
      sourcesPreserved:sources===JSON.stringify(c.sources),expected};
  })()`, initial, 9852);
  assert.equal(result.sourceOnly,true);assert.equal(result.noPoc,true);
  assert.deepEqual(result.shown,result.expected);assert.deepEqual(result.questionSource,['doc-validation-request']);
  for(const key of ['historyPreserved','clean','stillTwelve','sourcesPreserved','feedbackPreserved'])assert.equal(result[key],true,key);
  assert.equal(result.oldAnswers,13);assert.equal(result.current,12);
});

test('Other documents accepts the supplied BRD, extracts DOCX text, and rejects an oversized expanded document', () => {
  const file = fs.readFileSync(path.join(root, '../Market_Validation_Request_v0.6_5th Nov_AG.docx')).toString('base64');
  const result = browser(`(async () => {
    const A=AIAE;A.preview=false;
    const sections=[...document.querySelectorAll('input[type=file][data-section]')].map(x=>x.dataset.section);
    async function upload(file){const input=document.querySelector('input[type=file][data-section=other]'),dt=new DataTransfer();dt.items.add(file);input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));await new Promise(r=>setTimeout(r,400));}
    const bytes=Uint8Array.from(atob('${file}'),c=>c.charCodeAt(0));
    await upload(new File([bytes],'Market_Validation_Request_v0.6_5th Nov_AG.docx',{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}));
    const files=()=>Object.values(A.store.get().session.wizard.docs);
    const known=files().find(d=>d.docId==='doc-validation-request');
    const zip=new JSZip();zip.file('word/document.xml','x'.repeat(2100000));
    await upload(new File([await zip.generateAsync({type:'uint8array',compression:'DEFLATE'})],'oversized.docx'));
    const blocked=files().find(d=>d.name==='oversized.docx');
    return {sections,known:!!known&&known.status==='ready'&&known.section==='other'&&known.text.includes('Lead entry and identification'),oversize:blocked?.status==='unreadable'};
  })()`, 'new-system.html?step=start&u=1&coach=0', 9832);
  assert.deepEqual(result, {sections:['requirements','workflows','data','reports','other'],known:true,oversize:true});
});

test('recorded answers feed Understanding while missing answers remain explicit and source text stays escaped', () => {
  const result = browser(`(() => {
    const A=AIAE,s=A.ctx().sys;
    s.context.sources.forEach(source=>source.status='read');
    s.context.clarifications.forEach(q=>q.status='skipped');
    const q=s.context.clarifications.find(q=>q.id==='brd-entry');q.status='answered';q.answer=q.answerLabel='Enquiries arrive through organic search and agent-shared forms.';
    const doc=A.contextKit.understandingDocument(s,A.content(s,'context'));
    A.widgets.docViewer.open({id:'safe-source',name:'Source excerpt',original:true,sections:[{id:'s1',title:'Source',body:'Lead Nurturing <img src=x onerror=alert(1)> & original text'}]});
    const body=document.querySelector('.d-doc__body');
    return {answer:doc.summary.includes(q.answer),assumptions:doc.assumptions.length,
      noSkip:!doc.sections.some(s=>s.paragraphs.some(p=>/^(Goal: |Workflows: )?skip$/i.test(p))),
      human:JSON.stringify(doc).includes('human'),sale:JSON.stringify(doc).includes('policy sold'),
      safe:!body.querySelector('img')&&body.textContent.includes('<img')&&body.textContent.includes('Lead Nurturing')};
  })()`, initial, 9833);
  assert.deepEqual(result, {answer:true,assumptions:5,noSkip:true,human:true,sale:true,safe:true});
});

test('Japan assistant replies and source inventory do not reintroduce superseded operating rules', () => {
  const result = browser(`(() => {
    const A=AIAE,ctx=A.ctx(),assistant=A.registry.assistant;
    function reply(stage,key){const intent=assistant[stage].intents.find(i=>i.keywords.includes(key));return typeof intent.reply==='function'?intent.reply(ctx):intent.reply;}
    const consent=reply('common','consent'),timing=reply('common','quiet hour'),score=reply('common','score'),data=reply('data','exist');
    const sources=A.content(ctx.sys,'data').sources;
    return {consent:consent.includes('confirm')&&consent.includes('suppress'),timing:timing.includes('Japan confirmation')&&!timing.includes('documents disagreed'),
      score:score.includes('does not set a universal score of 80')&&score.includes('policy sale'),data:!data.includes('4 of 8')&&data.includes('validation'),
      inventory:sources.filter(s=>s.system==='Local POC workbook').length===4&&sources.every(s=>s.status==='described'&&Object.values(s.discovery).every(d=>d.v==='pending'))};
  })()`, initial, 9836);
  assert.deepEqual(result,{consent:true,timing:true,score:true,data:true,inventory:true});
});
