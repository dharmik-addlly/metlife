/* The project stages share the existing versioned Requirements, Data, Design and Plan records. */
(function () {
  'use strict';
  var A = window.AIAE, U = A.util;
  function reviewerIds(sys, stage, role) { return [].concat(sys.stageApprovers && (stage === 'golive' && sys.stageApprovers.test || sys.stageApprovers[stage]) || sys.approvers && sys.approvers[role] || []).filter(Boolean); }
  function editor(sys){var p=A.person(A.store.get().session.userId),roles=p&&p.roles&&p.roles[sys.workspaceId]||[];return !!(p && (A.prototypeApprovalsOpen || roles.some(function(r){return r!=='viewer';})));}
  function prototypeHolds(sys){return !A.prototypeApprovalsOpen && !!(sys.design&&sys.design.pending||(sys.design&&sys.design.comments||[]).some(function(c){return c.targetType==='prototype'&&!c.resolved;}));}
  function prototypeReady(sys) { return !!(A.design.currentSignoff(sys) && A.requirementsModel.currentCasesApproval(sys)); }
  function prototypeBasis(sys) {
    return JSON.stringify({ design: A.design.current(sys), signoff: sys.design && sys.design.signoff, cases: A.requirementsModel.latestCaseVersion(sys), prototype: A.design.version(sys, A.design.latest(sys)), comments:(sys.design&&sys.design.comments||[]).filter(function(c){return c.targetType==='prototype';}),pending:sys.design&&sys.design.pending||null,reviewers: reviewerIds(sys, 'prototype', 'businessOwner') });
  }
  function preparePrototype(sys) {
    if (A.preview || !editor(sys) || !prototypeReady(sys) || prototypeHolds(sys)) return { ok: false, reason: 'Approve Solution Design and the current Test Cases first.' };
    var old = sys.interactivePrototype, now = prototypeBasis(sys);
    if (old && old.basis === now) return { ok: true, version: old.version };
    var content = A.content(sys, 'design'), seed = U.clone(A.design.version(sys, A.design.latest(sys)) || (content.prototype.versions || [])[0]);
    if (!seed) return { ok: false, reason: 'No interactive screen specification is available.' };
    delete seed.inputBasis; delete seed.designVersion; seed.v = (A.design.latest(sys) || 0) + 1; seed.title = 'Interactive prototype from reviewed architecture and cases';
    A.design.addVersion(sys, content, seed, Date.now());
    var history = old && old.approvals || [];
    sys.interactivePrototype = { version: seed.v, basis: prototypeBasis(sys), at: Date.now(), by: A.store.get().session.userId, approval: null, approvals: history };
    var gate = sys.gates.preview; if (gate.status === 'approved') A.lifecycle.invalidate(sys, 'preview', 'Interactive prototype changed');
    gate.status = 'ready'; gate.signoffs = {};
    return { ok: true, version: seed.v };
  }
  function currentPrototypeApproval(sys) {
    var p = sys.interactivePrototype, a = p && p.approval;
    if (A.prototypeApprovalsOpen && a && a.policy === 'prototype') return !!(A.person(a.by) && a.version === p.version && a.snapshot === JSON.stringify(A.design.version(sys,p.version)) && sys.gates.preview.status === 'approved');
    return !!(prototypeReady(sys) && !prototypeHolds(sys) && a && a.version === p.version && p.basis === prototypeBasis(sys) && a.basis === p.basis && (A.prototypeApprovalsOpen && A.person(a.by) || reviewerIds(sys, 'prototype', 'businessOwner').indexOf(a.by) >= 0) && sys.gates.preview.status === 'approved');
  }
  function approvePrototype(sys, by) {
    var p = sys.interactivePrototype;
    if (A.preview || !editor(sys) || by !== A.store.get().session.userId || (!A.prototypeApprovalsOpen && reviewerIds(sys, 'prototype', 'businessOwner').indexOf(by) < 0)) return { ok: false, reason: 'Only the assigned Interactive Prototype reviewer can approve.' };
    if (prototypeHolds(sys))return {ok:false,reason:'Finish the requested prototype changes and resolve open prototype comments before approval.'};
    if (!p || !A.prototypeApprovalsOpen && (!prototypeReady(sys) || p.basis !== prototypeBasis(sys))) return { ok: false, reason: 'Prepare and review the current interactive prototype first.' };
    if (currentPrototypeApproval(sys)) return { ok: false, reason: 'This prototype version is already approved.' };
    p.approval = { version: p.version, basis: p.basis, by: by, at: Date.now() };
    if (A.prototypeApprovalsOpen) { p.approval.policy = 'prototype'; p.approval.snapshot = JSON.stringify(A.design.version(sys,p.version)); }
    p.approvals.push(U.clone(p.approval));
    var g = sys.gates.preview; g.status = 'approved'; g.approvedBy = by; g.approvedAt = p.approval.at; g.version = p.version; g.signoffs = { businessOwner: { by: by, at: g.approvedAt, version: p.version } };
    return { ok: true };
  }
  function handover(sys) {
    var version = A.requirementsModel.latestCaseVersion(sys)||(A.preview?{groups:A.requirementsModel.draftCaseGroups(sys)}:null), rows = [];
    (version && version.groups || []).forEach(function (group) { group.scenarios.forEach(function (scenario) { scenario.cases.forEach(function (c) { if (c.applicability !== 'excluded') rows.push({ requirement: group.reqId, scenario: scenario.title, testCase: c.testId, preconditions: c.preconditions, steps: (c.steps || []).join('\n'), inputs: c.inputs, expected: c.expected, actual: '', result: '', tester: '', testedAt: '', notes: '' }); }); }); });
    return { projectId: sys.id, name: sys.name, generatedAt: Date.now(), targetBranch: 'development', context: U.clone(sys.context || {}), prototype: U.clone(A.design.version(sys,A.design.latest(sys))), prototypeDecision: U.clone(sys.interactivePrototype || null), testDataDecision: U.clone(sys.syntheticData && {approval:sys.syntheticData.approval,validation:sys.syntheticData.validation} || null), requirements: U.clone(sys.requirements.items || []), architecture: U.clone(A.design.current(sys)), erModel: U.clone(A.dataDesignModel.modelVersion(sys)), testData: U.clone(A.syntheticData.current(sys)), plan: U.clone(A.planModel.current(sys)), candidate: U.clone(A.buildModel && A.buildModel.current(sys)), evidence: U.clone(sys.test || {}), approvals: U.clone(sys.gates), businessUat: rows };
  }
  function handoverReady(sys) { if(A.prototypeApprovalsOpen){var run=A.deliveryBuild.current(sys),evidence=sys.deliveryFinal;return !!(!A.preview&&run&&evidence&&evidence.buildId===run.id&&evidence.sourceHash===run.sourceHash&&evidence.basis===run.basis&&evidence.status!=='running');} return !!(!A.preview && A.buildModel && A.buildModel.canRelease(sys) && (!sys.build.localRun || A.deliveryBuild.finalPassed(sys)) && sys.gates.uatRelease && sys.gates.uatRelease.status === 'approved' && A.testLib.finalDone(sys) && sys.test.evidence && sys.test.evidence.status === 'ready'); }
  function handoverBasis(sys) {var pack=handover(sys);delete pack.generatedAt;delete pack.approvals;return JSON.stringify({pack:pack,localBuild:sys.build&&sys.build.localRun||null,final:sys.deliveryFinal||null,reviewers:reviewerIds(sys,'golive','deploymentOwner')});}
  function currentHandoverApproval(sys){var a=sys.handover&&sys.handover.approval;return !!(handoverReady(sys)&&a&&(!a.sourceBundleRevision||!window.AIAE_DELIVERY_SOURCES||a.sourceBundleRevision===window.AIAE_DELIVERY_SOURCES.revision)&&a.basis===handoverBasis(sys)&&(A.prototypeApprovalsOpen && A.person(a.by) || reviewerIds(sys,'golive','deploymentOwner').indexOf(a.by)>=0)&&sys.gates.golive.status==='approved');}
  function approveHandover(sys,by){if(A.preview||!editor(sys)||by!==A.store.get().session.userId||(!A.prototypeApprovalsOpen && reviewerIds(sys,'golive','deploymentOwner').indexOf(by)<0))return {ok:false,reason:'Only the assigned Application Testing & Handover reviewer can approve.'};if(!handoverReady(sys))return {ok:false,reason:'Approve the current application test evidence first.'};if(currentHandoverApproval(sys))return {ok:false,reason:'This handover is already approved.'};var record={basis:handoverBasis(sys),by:by,at:Date.now(),sourceBundleRevision:window.AIAE_DELIVERY_SOURCES&&window.AIAE_DELIVERY_SOURCES.revision||null};sys.handover=sys.handover||{approvals:[]};sys.handover.approval=record;sys.handover.approvals.push(U.clone(record));var gate=sys.gates.golive;gate.status='approved';gate.approvedBy=by;gate.approvedAt=record.at;gate.signoffs={deploymentOwner:{by:by,at:record.at},uatTech:{by:by,at:record.at}};return {ok:true};}
  A.workflow = { reviewerIds: reviewerIds, prototypeReady: prototypeReady, prototypeBasis: prototypeBasis, preparePrototype: preparePrototype, currentPrototypeApproval: currentPrototypeApproval, approvePrototype: approvePrototype, handover: handover, handoverReady: handoverReady, handoverBasis: handoverBasis, currentHandoverApproval: currentHandoverApproval, approveHandover: approveHandover };
})();
