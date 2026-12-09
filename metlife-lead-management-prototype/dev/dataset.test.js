const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const root = path.resolve(__dirname, '..');

test('canonical dataset preserves intake rows, incomplete event links and separate synthetic evidence', () => {
  const data = JSON.parse(fs.readFileSync(path.join(root, 'data/dataset.json'), 'utf8'));
  assert.equal(Object.hasOwn(data.rules, 'scoreMode'), false);
  const leads = new Map(data.leads.map(row => [row.id, row]));
  const sourceScript = /[\u3040-\u30ff\u3400-\u9fff]/;
  assert.equal(leads.size, 4436);
  assert.equal(data.leads.filter(row => row.provenance.kind === 'source-derived').length, 4410);
  const counts = { matched: 0, unmatched: 0, ambiguous: 0 };
  for (const event of data.analytics) {
    counts[event.linkage]++;
    if (event.linkage === 'matched') assert.equal(leads.get(event.lead).sourceKey, event.sourceLeadId);
    else assert.equal(event.lead, null);
  }
  assert.deepEqual(counts, { matched: 1073, unmatched: 29016, ambiguous: 11 });
  for (const lead of data.leads) {
    assert.equal(lead.language, 'English');
    assert.doesNotMatch([lead.name, lead.location, lead.needs,
      ...lead.messages.flatMap(message => [message.subject, message.text])].join(' '), sourceScript);
    if (lead.provenance.kind === 'source-derived') {
      assert.equal(lead.score, null);
      assert.equal(lead.consent, lead.id.startsWith('Q-') && lead.sourceData.OPT_IN === 1);
      assert.ok(lead.provenance.source.row >= 2);
      if (!lead.identity) assert.equal(lead.stage, 'Identity review');
    } else {
      assert.ok(leads.has(lead.provenance.derivedFrom));
      assert.match(lead.scoreSource, /Generated test fixture/);
    }
  }
  assert.equal(data.applications.filter(row => row.outcome === 'Sale').length, 2);
  assert.equal(leads.get('JP-1013').stage, 'Contacted');
  assert.ok(data.leads.every(lead => lead.stage !== 'Priority review'));
  assert.equal(new Set(data.applications.map(row => row.reference).filter(Boolean)).size, 5);
  assert.ok(data.testCases.some(row => row.id === 'CASE-EVENT-BEFORE-INTAKE'));
  assert.ok(data.identityGroups.some(group => group.conflictingNames));
});

test('full register pagination, search, persisted edits, export and reset', () => {
  const expression = `(async () => {
    const A=AIAE,J=A.japanPrototype,s=J.state(A.ctx());
    const mode=new URLSearchParams(location.search).get('check');
    if(mode==='verify'){
      const fixture=s.leads.find(l=>l.id==='JP-1001');
      const supplied=window.AIAE_JAPAN_DATASET.leads.find(l=>l.id===fixture.id);
      const pending=s.leads.find(l=>l.id==='LEGACY-SCORE-TEST');
      const formerReview=s.leads.find(l=>l.id==='JP-1013');
      const formerOverride=s.leads.find(l=>l.id==='JP-1022');
      const imported=s.leads.find(l=>l.id==='C-000001');
      const englishImport=window.AIAE_JAPAN_DATASET.leads.find(l=>l.id===imported.id);
      J.go(A.ctx(),'lead',fixture.id);
      return {
        persisted:s.leads.find(l=>l.id==='Q-003600').consentSource==='CONSENT-PERSIST-001',
        sourceUnchanged:s.leads.find(l=>l.id==='Q-003600').sourceData.OPT_IN===1,
        outerUntouched:localStorage.getItem('aiae.v3in.state')==='keep-existing-workspace',
        scoreModeRemoved:!Object.hasOwn(s.rules,'scoreMode'),
        suppliedScoreRestored:fixture.score===supplied.score&&fixture.scoreSource===supplied.scoreSource&&fixture.scoreDate===supplied.scoreDate,
        simulatedScoreRemoved:pending.score===null&&pending.stage==='Awaiting score'&&
          pending.messages[0].status==='Stopped'&&!pending.messages[0].approved,
        priorityReviewsMigrated:formerReview.stage==='Score review'&&formerReview.score===0.75&&
          formerOverride.stage==='Contacted'&&formerOverride.score===0.55&&
          !Object.hasOwn(formerOverride,'handoffOverride')&&!Object.hasOwn(formerOverride,'priorityDecision')&&s.ui.filter==='All',
        englishLocale:s.ui.language==='en'&&fixture.name===supplied.name&&fixture.language==='English'&&
          imported.location===englishImport.location&&imported.needs===englishImport.needs&&
          imported.sourceData.MEMO===englishImport.sourceData.MEMO,
        legacyDraftDisplayedInEnglish:document.querySelector('.jp-communication').textContent.includes('Coverage options based on your needs')&&
          fixture.messages[0].subject==='ご希望に合わせた保障のご案内'
      };
    }
    if(mode==='reset'){
      J.go(A.ctx(),'settings');
      document.querySelector('[data-command=reset]').click();await A.productLoading.idle();
      document.querySelector('dialog [data-value=primary]').click();await A.productLoading.idle();
      const reset=J.state(A.ctx());
      await A.japanStorage.flush();
      return {reset:reset.leads.find(l=>l.id==='Q-003600').consentSource!=='CONSENT-PERSIST-001',count:reset.leads.length===4436};
    }
    const login=document.querySelector('form[data-kind=login]');
    login.elements.email.value='advisor@example.test';
    login.elements.password.value='Demo123!';
    login.requestSubmit();await A.productLoading.idle();
    localStorage.setItem('aiae.v3in.state','keep-existing-workspace');
    J.go(A.ctx(),'leads');
    const first=document.querySelector('.jp-lead-card').dataset.id;
    const count=document.querySelectorAll('.jp-lead-card').length===25;
    document.querySelector('[data-command=page][data-page="1"]').click();await A.productLoading.idle();
    const paged=document.querySelector('.jp-lead-card').dataset.id!==first;
    const input=document.querySelector('[data-action=jp-search]');input.value='Q-003600';input.dispatchEvent(new Event('input',{bubbles:true}));
    const found=document.querySelectorAll('.jp-lead-card').length===1&&document.querySelector('.jp-lead-card').dataset.id==='Q-003600';
    document.querySelector('.jp-lead-card').click();await A.productLoading.idle();
    const lineage=document.body.textContent.includes('TYecQuoteMst.xlsx')&&document.body.textContent.includes('3601');
    J.go(A.ctx(),'consent','Q-003600');
    const form=document.querySelector('form[data-kind=consent]');form.elements.permission.value='unknown';form.elements.evidence.value='CONSENT-PERSIST-001';form.requestSubmit();await A.productLoading.idle();
    await A.japanStorage.flush();
    J.go(A.ctx(),'settings');
    let blob,filename;const original=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
    URL.createObjectURL=value=>{blob=value;return original(value);};HTMLAnchorElement.prototype.click=function(){filename=this.download;};
    document.querySelector('[data-command=export-workspace]').click();await A.productLoading.idle();
    URL.createObjectURL=original;HTMLAnchorElement.prototype.click=click;
    const exported=JSON.parse(await blob.text());
    const fixture=s.leads.find(l=>l.id==='JP-1001');
    fixture.name=fixture.sourceData.POWN_KLNM+' '+fixture.sourceData.POWN_KFNM;
    fixture.language='Japanese';
    fixture.messages[0].subject='ご希望に合わせた保障のご案内';
    fixture.messages[0].text=fixture.name+'様、ご希望に合わせた保障についてご相談を承ります。';
    const imported=s.leads.find(l=>l.id==='C-000001');
    imported.location=imported.sourceData.PREFECTURE;
    imported.needs=imported.sourceData.MEMO;
    delete s.ui.language;
    Object.assign(fixture,{score:0.99,scoreSource:'Japan POC event scoring · sample configuration',scoreDate:'2026-12-01'});
    s.leads.push({...fixture,id:'LEGACY-SCORE-TEST',stage:'Scheduled',score:0,
      scoreSource:'Japan POC event baseline · sample configuration',
      messages:[{status:'Scheduled',approved:true}]});
    s.rules.scoringPolicy='engagement';
    s.rules.scoreMode='events';
    s.leads.find(l=>l.id==='JP-1013').stage='Priority review';
    Object.assign(s.leads.find(l=>l.id==='JP-1022'),{stage:'Handoff review',handoffOverride:true,priorityDecision:'handoff'});
    s.ui.filter='Priority review';
    A.japanStorage.save(s);
    await A.japanStorage.flush();
    return {count,paged,found,lineage,exported:exported.leads.length===4436&&exported.datasetVersion===s.datasetVersion&&exported.leads.find(l=>l.id==='Q-003600').consentSource==='CONSENT-PERSIST-001',filename:filename==='lead-management-workspace.json'};
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '9898', '--wait', '1800', '--eval', expression,
    'index.html', 'index.html?reset=1&check=verify', 'index.html?check=reset'],
    { cwd: root, encoding: 'utf8', timeout: 90000, maxBuffer: 12e6 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  for (const report of JSON.parse(run.stdout)) {
    assert.equal(report.ok, true, JSON.stringify(report));
    for (const [key, value] of Object.entries(report.eval)) assert.equal(value, true, key + ': ' + JSON.stringify(report));
  }
});
