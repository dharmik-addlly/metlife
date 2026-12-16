const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--acknowledge-setup', '--fresh', '--port', String(port), '--width', String(width),
    '--wait', '650', '--eval', expression, ...pages], {cwd: path.resolve(__dirname, '..'), encoding: 'utf8', timeout: 60000, maxBuffer: 12 * 1024 * 1024});
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => report.eval);
}

test('stage assignments support different reviewers, reuse, one approver for all and saved drafts', () => {
  const [result, restored] = browser(`(async () => {
    const A = AIAE, wait = () => new Promise(resolve => setTimeout(resolve, 100));
    if (new URL(location.href).searchParams.has('restore')) {
      const created = Object.values(A.store.get().systems).find(sys => sys.stageApprovers);
      return {assignments: created?.stageApprovers, provider: created?.repo.provider};
    }
    const selectors = document.querySelectorAll('[data-action="wz-stage-approver"]');
    const defaults = {...A.store.get().session.wizard.stageApprovers};
    const select = (stage, id) => {const field = document.querySelector('[data-stage="'+stage+'"]'); field.value = id; field.dispatchEvent(new Event('change', {bubbles:true}));};
    select('design', 'p-yuki'); await wait();
    select('plan', 'p-ren'); await wait();
    const different = {...A.store.get().session.wizard.stageApprovers};
    document.querySelector('[data-action="wz-approval-mode"][data-value="single"]').click(); await wait();
    select('all', 'u-aiko'); await wait();
    const singleCount = document.querySelectorAll('[data-action="wz-stage-approver"]').length;
    document.querySelector('[data-action="wz-approval-mode"][data-value="stages"]').click(); await wait();
    const restoredDraft = {...A.store.get().session.wizard.stageApprovers};
    document.querySelector('[data-action="wz-approval-mode"][data-value="single"]').click(); await wait();
    A.runAction('wz-samples', {dataset:{}});
    const before = Object.keys(A.store.get().systems);
    A.nav.go = () => {};
    A.runAction('wz-finish', {dataset:{later:'1'}});
    A.jobs.stopTimers();
    const sys = Object.values(A.store.get().systems).find(item => !before.includes(item.id));
    const allAssigned = {...sys.stageApprovers};
    const noApprovals = Object.values(sys.gates).every(gate => gate.status !== 'approved');
    sys.stageApprovers = {context:'p-kenji',requirements:'p-haruto',data:'p-haruto',design:'p-yuki',cases:'p-haruto',prototype:'u-aiko',synthetic:'p-daichi',plan:'p-ren',test:'p-daichi',golive:'u-aiko'};
    A.prototypeApprovalsOpen = false;
    const contextOldActor = A.lifecycle.canApprove(sys, 'context', 'u-aiko').roleOk;
    const contextNewActor = A.lifecycle.canApprove(sys, 'context', 'p-kenji').roleOk;
    const requirementsOldActor = A.lifecycle.canApprove(sys, 'requirements', 'u-aiko').roleOk;
    const requirementsNewActor = A.lifecycle.canApprove(sys, 'requirements', 'p-haruto').roleOk;
    const dataOwner = JSON.parse(A.dataDesignModel.mappingBasis(sys)).dataOwner;
    const casesPeople = A.requirementsModel.caseApprovalState(sys, null, null).people;
    const baseline = A.lifecycle.baselineAssignee(sys, 'prReviewer');
    const byStage = A.model.approverIds(sys, 'designReviewers', 'plan');
    const reqGuard = A.requirementsModel.approvalState(sys, 'u-aiko', 'businessOwner').reasons.some(text => /Only the current named reviewer/.test(text));
    sys.stageApprovers = {...allAssigned, golive:"u-aiko"};
    sys.gates.context.status = 'approved';
    sys.gates.context.approvedBy = 'u-aiko';
    sys.context.packageApprovals = {1:{version:1,by:'u-aiko',content:{areas:[]}}};
    await new Promise((resolve, reject) => {
      const script = document.createElement('script'); script.src = 'assets/js/pages/system.js';
      script.onload = resolve; script.onerror = reject; document.head.appendChild(script);
    });
    const settings = A.registry.pages.system.forms['p-system-people'];
    const settingsCtx = {...A.ctx(), sys};
    const settingsData = Object.fromEntries(Object.keys(allAssigned).map(stage => ['stage-'+stage, allAssigned[stage]]));
    settings(settingsCtx, null, {...settingsData, 'stage-context':''});
    const invalidEditRejected = sys.stageApprovers.context === 'u-aiko';
    settings(settingsCtx, null, {...settingsData, 'stage-context':'p-kenji'});
    const settingsUpdated = sys.stageApprovers.context === 'p-kenji' && sys.gates.context.status !== 'approved' &&
      !Object.keys(sys.context.packageApprovals).length && sys.context.packageApprovalHistory[0].by === 'u-aiko';
    const legacyAssignment = sys.stageApprovers.golive;
    A.store.commit('Restore created assignments', () => { sys.stageApprovers = allAssigned; });
    return {count:selectors.length,defaults,different,restoredDraft,singleCount,allAssigned,noApprovals,
      contextOldActor,contextNewActor,requirementsOldActor,requirementsNewActor,dataOwner,casesPeople,baseline,byStage,reqGuard,invalidEditRejected,settingsUpdated,legacyAssignment};
  })()`, ['new-system.html?step=people&coach=0&u=1', 'systems.html?restore=1&coach=0'], 9589);
  assert.ok(!result.evalError, JSON.stringify(result));
  assert.equal(result.count, 9);
  assert.equal(result.singleCount, 1);
  assert.equal(result.different.design, 'p-yuki');
  assert.equal(result.different.plan, 'p-ren');
  assert.deepEqual(result.restoredDraft, result.different);
  assert.equal(Object.keys(result.allAssigned).length, 9);
  assert.ok(Object.values(result.allAssigned).every(id => id === 'u-aiko'));
  assert.equal(result.noApprovals, true);
  assert.equal(result.contextOldActor, false);
  assert.equal(result.contextNewActor, true);
  assert.equal(result.requirementsOldActor, false);
  assert.equal(result.requirementsNewActor, true);
  assert.equal(result.dataOwner, 'p-haruto');
  assert.deepEqual(result.casesPeople, {qaLead:'p-haruto',businessOwner:'p-haruto'});
  assert.equal(result.baseline, 'p-kenji');
  assert.deepEqual(result.byStage, ['p-ren']);
  assert.equal(result.reqGuard, true);
  assert.equal(result.invalidEditRejected, true);
  assert.equal(result.settingsUpdated, true);
  assert.equal(result.legacyAssignment, "u-aiko");
  assert.deepEqual(restored.assignments, result.allAssigned);
  assert.equal(restored.provider, 'github');
});

test('PAT form rejects live secrets, saves GitHub metadata and never persists tokens', () => {
  const [result] = browser(`(async () => {
    const wait = () => new Promise(resolve => setTimeout(resolve,100));
    const form = () => document.querySelector('form[data-form="wz-github-pat"]');
    const type = form().elements.pat.type;
    const noSSO = !/SSO|Azure Repos|Azure DevOps/.test(document.querySelector('main').textContent);
    form().elements.pat.value = 'live-token-must-not-be-saved'; form().requestSubmit();
    const rejected = !AIAE.store.get().session.wizard.repo.authorized && !document.querySelector('#wz-pat-error').hidden && form().elements.pat.value === '';
    form().elements.org.value = 'sample-owner'; form().elements.repo.value = 'sample-app'; form().elements.branch.value = 'develop';
    document.querySelector('[data-action="wz-demo-pat"]').click(); form().requestSubmit(); await wait();
    const saved = {...AIAE.store.get().session.wizard.repo};
    const ready = !document.querySelector('.p-new-system-foot .c-btn--primary').disabled;
    const secretsStored = /demo-github-pat|live-token-must-not-be-saved/.test(JSON.stringify(AIAE.store.get())+JSON.stringify(localStorage)+window.name);
    document.querySelector('[data-action="wz-github-change"]').click(); await wait();
    const change = !AIAE.store.get().session.wizard.repo.authorized && form().elements.pat.value === '';
    return {type,noSSO,rejected,saved,ready,secretsStored,change};
  })()`, ['new-system.html?step=repository&coach=0&u=1'], 9590);
  assert.equal(result.type, 'password');
  assert.equal(result.noSSO, true);
  assert.equal(result.rejected, true);
  assert.deepEqual(result.saved, {provider:'github',authMethod:'pat',org:'sample-owner',repoName:'sample-app',branch:'develop',status:'idle',authorized:true});
  assert.equal(result.ready, true);
  assert.equal(result.secretsStored, false);
  assert.equal(result.change, true);
});
