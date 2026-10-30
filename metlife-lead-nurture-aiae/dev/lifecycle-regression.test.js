const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--width', String(width), '--wait', '400', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 12 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('approval model enforces readiness, role and idempotent requests through every gate', () => {
  const [result] = browser(`(() => {
    const A = AIAE, L = A.lifecycle, M = A.model;
    const spine = M.spineFor(A.ctx().sys);
    A.jobs.stopTimers();
    const fresh = () => M.build(spine, 'setup.created');
    const unready = fresh(), snapshot = JSON.stringify(unready);
    const owner = M.pickApprover(unready, 'dataOwner');
    const earlyApproval = L.approve(unready, 'context', {by:owner});
    const earlyUnchanged = JSON.stringify(unready) === snapshot;
    const requestSys = fresh(), requestBefore = JSON.stringify(requestSys);
    const earlyRequest = L.requestApproval(requestSys, 'requirements', {by:owner});
    const requestUnchanged = JSON.stringify(requestSys) === requestBefore;
    const stranger = fresh();
    L.milestones(stranger, 'context').forEach(m => L.setMilestone(stranger, 'context', m.id, 1));
    M.refreshGates(stranger);
    const strangerBefore = JSON.stringify(stranger);
    const wrongRole = L.approve(stranger, 'context', {by:'not-an-approver',role:'dataOwner'});
    const roleUnchanged = JSON.stringify(stranger) === strangerBefore;
    const sys = fresh(), transitions = [];
    for (const gate of A.GATE_ORDER) {
      const def = A.GATES[gate];
      L.milestones(sys, def.stage).forEach(m => L.setMilestone(sys, def.stage, m.id, 1));
      if (gate === 'testCases') A.requirementsModel.markDrafted(sys, Date.now());   // 02a needs the drafted cases
      if (gate === 'arb') { const K = A.accessKit; K.registrations(sys).forEach(r => K.setRegistration(sys, r.id, 'not-applicable', sys.approvers.businessOwner)); K.submitSad(sys, sys.approvers.techLead); }   // 04c needs the decisions and the SAD
      if (gate === 'preview') { const K = A.accessKit; K.previewGrants(sys).items.forEach(x => K.setAccess(sys, x.id, 'verified-grant', sys.approvers.prReviewer, Date.now(), { force: true })); K.recordPreview(sys); }   // 06c needs the built preview
      M.refreshGates(sys);
      if (def.auto) {
        /* An automatic gate has no request and no approver: it passes by itself once its checks are complete. */
        const index = A.GATE_ORDER.indexOf(gate), next = A.GATE_ORDER[index+1];
        const asked = L.requestApproval(sys, gate, {by:sys.approvers.businessOwner});
        transitions.push({gate, auto:true, asked:asked.ok, approved:sys.gates[gate].status, nextUnlocked:!next||sys.gates[next].status!=='locked'});
        continue;
      }
      const sent = L.requestApproval(sys, gate, {by:sys.approvers.businessOwner});
      const count = sys.gates[gate].history.length;
      L.requestApproval(sys, gate, {by:sys.approvers.businessOwner});
      const duplicateRequest = sys.gates[gate].history.length !== count;
      const requested = sys.gates[gate].status;
      for (const role of def.roles) L.approve(sys, gate, {by:M.pickApprover(sys,role), role, requestOthers:false});
      const index = A.GATE_ORDER.indexOf(gate), next = A.GATE_ORDER[index+1];
      transitions.push({gate,sent:sent.ok,requested,duplicateRequest,approved:sys.gates[gate].status,nextUnlocked:!next||sys.gates[next].status!=='locked'});
    }
    const released = sys.status, liveVersion = sys.revision.live;
    L.invalidate(sys,'requirements','Changed the agreed scope');
    return {earlyApproval:earlyApproval.ok,earlyUnchanged,earlyRequest:earlyRequest.ok,requestUnchanged,wrongRole:wrongRole.ok,roleUnchanged,transitions,released,liveVersion,
      contextRetained:sys.gates.context.status,requirementsReopened:sys.gates.requirements.status,
      downstreamInvalidated:A.GATE_ORDER.slice(A.GATE_ORDER.indexOf('requirements') + 1).every(k=>A.GATES[k].auto ? sys.gates[k].status==='locked' : sys.gates[k].status==='invalidated'),livePreserved:sys.revision.live===liveVersion};
  })()`, ['context.html?sys=in-lead-nurturing&view=conversation&at=context.questions&u=1'], 9375);
  assert.equal(result.earlyApproval, false);
  assert.equal(result.earlyUnchanged, true);
  assert.equal(result.earlyRequest, false);
  assert.equal(result.requestUnchanged, true);
  assert.equal(result.wrongRole, false);
  assert.equal(result.roleUnchanged, true);
  for (const transition of result.transitions) {
    if (transition.auto) {
      assert.equal(transition.approved, 'approved', transition.gate);
      assert.equal(transition.nextUnlocked, true, transition.gate);
      continue;
    }
    assert.equal(transition.sent, true, transition.gate);
    assert.equal(transition.requested, 'awaiting', transition.gate);
    assert.equal(transition.duplicateRequest, false, transition.gate);
    assert.equal(transition.approved, 'approved', transition.gate);
    assert.equal(transition.nextUnlocked, true, transition.gate);
  }
  assert.equal(result.released, 'in-use');
  assert.equal(result.contextRetained, 'approved');
  assert.equal(result.downstreamInvalidated, true);
  assert.equal(result.livePreserved, true);
});

test('Requirements keeps one answer surface and preserves revised answers in shared history', () => {
  const [result] = browser(`(() => {
    const A = AIAE, ctx = A.ctx(), sys = ctx.sys;
    const own = document.querySelector('.p-requirements-q__own input');
    const ambiguityActions = document.querySelectorAll('[data-action="req-resolve-ambiguity"]').length;
    const header = document.querySelector('.s-sysheader').textContent;
    A.shell.openAsk(true);
    const conversationComposers = document.querySelectorAll('.s-ask textarea').length;
    const copy = JSON.parse(JSON.stringify(sys)), content = A.content(copy,'requirements');
    const q = copy.requirements.questions[0];
    A.requirementsModel.answer(copy,content,q.id,null,'First decision');
    A.requirementsModel.reopenQuestion(copy,q.id);
    A.requirementsModel.answer(copy,content,q.id,null,'Revised decision');
    const answers = A.chat.history({...ctx,sys:copy}).filter(m=>m.stage==='requirements' && m.role==='user').map(m=>m.text);
    return {hasAnswer:!!own,ambiguityActions,hasConversation:header.includes('Conversation'),conversationComposers,answers};
  })()`, ['requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1'], 9377);
  assert.equal(result.hasAnswer, false);
  assert.equal(result.ambiguityActions, 2);
  assert.equal(result.hasConversation, true);
  assert.equal(result.conversationComposers, 1);
  assert.equal(result.answers.filter(x=>x==='First decision').length, 1);
  assert.equal(result.answers.filter(x=>x==='Revised decision').length, 1);
});

test('Go-live checklist stays readable and Plan requirement tiles open in preview', () => {
  const results = browser(`(async () => {
    if (AIAE.ctx().pageKey==='go-live') return {widths:[...document.querySelectorAll('[data-golive-document] .p-golive-document__name')].map(e=>e.getBoundingClientRect().width)};
    const tile = document.querySelector('.p-reqcases-tile');
    const value = tile.dataset.req;
    tile.click();
    await new Promise(r=>setTimeout(r,100));
    return {title:document.querySelector('.c-sheet h2')?.textContent,value,heading:document.querySelector('h1')?.textContent};
  })()`, ['go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.readiness&u=1', 'requirements.html?sys=in-lead-nurturing&view=cases&at=requirements.approved&u=1'], 9568);
  assert.ok(results[0].widths.length > 0);
  assert.ok(results[0].widths.every(width=>width>=200), JSON.stringify(results[0]));
  assert.match(results[1].title, new RegExp(results[1].value));
  assert.equal(results[1].heading, 'Test and UAT cases');
});

test('Design and User testing controls fit narrow screens', () => {
  const results = browser(`(() => ({
    clipped:[...document.querySelectorAll('main h1,main h2,main button,main input,main select')]
      .filter(el=>el.getBoundingClientRect().right>innerWidth+1)
      .map(el=>el.textContent.trim()),
    overflow:document.documentElement.scrollWidth>innerWidth+1
  }))()`, ['design.html?sys=in-lead-nurturing&view=review&at=design.done&u=1', 'uat.html?sys=in-lead-nurturing&view=signoff&at=uat.ready&u=1'], 9379, 390);
  for (const result of results) {
    assert.deepEqual(result.clipped, []);
    assert.equal(result.overflow, false);
  }
});

test('demo lifecycle previews every stage without carrying the Context snapshot', () => {
  const [result] = browser(`(() => {
    const A = AIAE, before = JSON.stringify(A.store.get().systems);
    const links = [...document.querySelectorAll('.s-rail__row')].map(link => {
      const url = new URL(link.href), step = A.registry.tourSteps[Number(url.searchParams.get('tour'))];
      return {label:link.getAttribute('aria-label')||link.getAttribute('title'),disabled:link.getAttribute('aria-disabled'),at:url.searchParams.get('at'),stepPage:step?.page,pathname:url.pathname};
    });
    A.runAction('ctx-finish', {dataset:{}});
    return {links, stages:A.stages.findIndex(s=>s.key==='golive')+2, unchanged:JSON.stringify(A.store.get().systems)===before, stayed:A.ctx().view};
  })()`, ['context.html?sys=in-lead-nurturing&view=questions&preview=1&freeze=1&at=context.questions&u=1&tour=8'], 9376);
  assert.equal(result.links.length, result.stages);
  result.links.forEach((link, index) => {
    assert.notEqual(link.disabled, 'true');
    assert.ok(link.label, JSON.stringify(link));
    if (index > 0) assert.notEqual(link.at, 'context.questions', JSON.stringify(link));
    assert.ok(link.stepPage, JSON.stringify(link));
  });
  assert.equal(result.unchanged, true);
  assert.equal(result.stayed, 'conversation');
});
