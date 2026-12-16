/* The project stages share the existing versioned Requirements, Data, Design and Plan records. */
(function () {
  'use strict';
  var A = window.AIAE, U = A.util;
  function reviewerIds(sys, stage, role) { return [].concat(sys.stageApprovers && (stage === 'golive' && sys.stageApprovers.test || sys.stageApprovers[stage]) || sys.approvers && sys.approvers[role] || []).filter(Boolean); }
  function editor(sys){var p=A.person(A.store.get().session.userId),roles=p&&p.roles&&p.roles[sys.workspaceId]||[];return !!(p && (A.prototypeApprovalsOpen || roles.some(function(r){return r!=='viewer';})));}
  function prototypeInputsReady(sys) { return !!(A.design.currentSignoff(sys) && A.requirementsModel.currentCasesApproval(sys)); }
  function prototypeReady(sys) { return prototypeInputsReady(sys) && A.syntheticData.currentApproval(sys); }
  function prototypeBasis(sys) {
    return JSON.stringify({ design: A.design.current(sys), signoff: sys.design && sys.design.signoff, cases: A.requirementsModel.latestCaseVersion(sys), prototype: A.design.version(sys, A.design.latest(sys)), comments:(sys.design&&sys.design.comments||[]).filter(function(c){return c.targetType==='prototype';}),pending:sys.design&&sys.design.pending||null,reviewers: reviewerIds(sys, 'prototype', 'businessOwner') });
  }
  function preparePrototype(sys) {
    if (A.preview || !editor(sys) || !prototypeReady(sys)) return { ok: false, reason: 'Approve Synthetic Data first.' };
    var old = sys.interactivePrototype, now = prototypeBasis(sys);
    if (old && old.basis === now) return { ok: true, version: old.version };
    var content = A.content(sys, 'design'), seed = U.clone((content.prototype.versions || [])[0]);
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
    return !!(prototypeInputsReady(sys) && a && a.version === p.version && p.basis === prototypeBasis(sys) && a.basis === p.basis && (A.prototypeApprovalsOpen && A.person(a.by) || reviewerIds(sys, 'prototype', 'businessOwner').indexOf(a.by) >= 0) && sys.gates.preview.status === 'approved');
  }
  function approvePrototype(sys, by) {
    var p = sys.interactivePrototype;
    if (A.preview || !editor(sys) || by !== A.store.get().session.userId || (!A.prototypeApprovalsOpen && reviewerIds(sys, 'prototype', 'businessOwner').indexOf(by) < 0)) return { ok: false, reason: 'Only the assigned Interactive preview reviewer can approve.' };
    if (!prototypeReady(sys) || !p || p.basis !== prototypeBasis(sys)) return { ok: false, reason: 'Prepare and review the current interactive prototype first.' };
    if (currentPrototypeApproval(sys)) return { ok: false, reason: 'This prototype version is already approved.' };
    p.approval = { version: p.version, basis: p.basis, by: by, at: Date.now() };
    if (A.prototypeApprovalsOpen) { p.approval.policy = 'prototype'; p.approval.snapshot = JSON.stringify(A.design.version(sys,p.version)); }
    p.approvals.push(U.clone(p.approval));
    var g = sys.gates.preview; g.status = 'approved'; g.approvedBy = by; g.approvedAt = p.approval.at; g.version = p.version; g.signoffs = { businessOwner: { by: by, at: g.approvedAt, version: p.version } };
    return { ok: true };
  }
  function businessUat(sys) {
    var version = A.requirementsModel.latestCaseVersion(sys)||(A.preview?{groups:A.requirementsModel.draftCaseGroups(sys)}:null), rows = [];
    (version && version.groups || []).forEach(function (group) { group.scenarios.forEach(function (scenario) { scenario.cases.forEach(function (c) { if (c.applicability !== 'excluded') rows.push({ requirement: group.reqId, scenario: scenario.title, testCase: c.testId, preconditions: c.preconditions, steps: (c.steps || []).join('\n'), inputs: c.inputs, expected: c.expected, actual: '', result: '', tester: '', testedAt: '', notes: '' }); }); }); });
    return rows;
  }
  function handover(sys) {
    return { projectId: sys.id, name: sys.name, generatedAt: Date.now(), targetBranch: 'development', context: U.clone(sys.context || {}), prototype: U.clone(A.design.version(sys,A.design.latest(sys))), prototypeDecision: U.clone(sys.interactivePrototype || null), testDataDecision: U.clone(sys.syntheticData && {approval:sys.syntheticData.approval,validation:sys.syntheticData.validation} || null), requirements: U.clone(sys.requirements.items || []), architecture: U.clone(A.design.current(sys)), erModel: U.clone(A.dataDesignModel.modelVersion(sys)), testData: U.clone(A.syntheticData.current(sys)), plan: U.clone(A.planModel.current(sys)), candidate: U.clone(A.buildModel && A.buildModel.current(sys)), evidence: U.clone(sys.test || {}), approvals: U.clone(sys.gates), businessUat: businessUat(sys) };
  }
  function handoverReady(sys) { if(A.prototypeApprovalsOpen){var run=A.deliveryBuild.current(sys),evidence=sys.deliveryFinal;return !!(!A.preview&&run&&evidence&&evidence.buildId===run.id&&evidence.sourceHash===run.sourceHash&&evidence.basis===run.basis&&evidence.status!=='running');} return !!(!A.preview && A.buildModel && A.buildModel.canRelease(sys) && (!sys.build.localRun || A.deliveryBuild.finalPassed(sys)) && sys.gates.uatRelease && sys.gates.uatRelease.status === 'approved' && A.testLib.finalDone(sys) && sys.test.evidence && sys.test.evidence.status === 'ready'); }
  function handoverBasis(sys) {var pack=handover(sys);delete pack.generatedAt;delete pack.approvals;return JSON.stringify({pack:pack,localBuild:sys.build&&sys.build.localRun||null,final:sys.deliveryFinal||null,reviewers:reviewerIds(sys,'golive','deploymentOwner')});}
  function deliveryKey(final){return 'delivery-'+final.buildId+'-'+final.finishedAt;}
  function businessReview(sys){
    var key=sys.deliveryFinal && deliveryKey(sys.deliveryFinal);
    var report=key && (sys.uatResponses||[]).findLast(function(r){return !r.sample && r.delivery.key===key;});
    var cases=businessUat(sys), entries=new Map((report?.entries||[]).map(function(row){return [row.id,row.result];}));
    var complete=cases.filter(function(row){return ['Passed','Failed','Blocked'].includes(entries.get(row.testCase));}).length;
    return {report:report,total:cases.length,complete:complete,ready:!!report && !!complete && complete===cases.length};
  }
  function currentHandoverApproval(sys){
    var a=sys.handover?.approval;
    if(!a?.reportId || sys.gates.uatRelease.status!=='approved' || sys.gates.golive.status!=='approved' || !handoverReady(sys))return false;
    var review=businessReview(sys);
    return !!(review.ready && review.report.id===a.reportId &&
      (!a.sourceBundleRevision || !window.AIAE_DELIVERY_SOURCES || a.sourceBundleRevision===window.AIAE_DELIVERY_SOURCES.revision) &&
      a.basis===handoverBasis(sys) && (A.prototypeApprovalsOpen && A.person(a.by) || reviewerIds(sys,'golive','deploymentOwner').includes(a.by)));
  }
  function approveHandover(sys,by,reportId){
    if(A.preview||!editor(sys)||by!==A.store.get().session.userId||(!A.prototypeApprovalsOpen && !reviewerIds(sys,'golive','deploymentOwner').includes(by)))return {ok:false,reason:'Only the assigned reviewer can sign off.'};
    if(!handoverReady(sys)||sys.gates.uatRelease.status!=='approved')return {ok:false,reason:'Approve the current application test evidence first.'};
    var review=businessReview(sys);
    if(!review.ready || review.report.id!==reportId)return {ok:false,reason:'Review the latest completed Business UAT sheet before signing off.'};
    if(currentHandoverApproval(sys))return {ok:false,reason:'This delivery has already been signed off.'};
    var record={basis:handoverBasis(sys),by:by,at:Date.now(),reportId:reportId,file:review.report.file,sourceBundleRevision:window.AIAE_DELIVERY_SOURCES?.revision||null};
    sys.handover=sys.handover||{};
    sys.handover.approval=record;
    (sys.handover.approvals ||= []).push(U.clone(record));
    var gate=sys.gates.golive;
    gate.status='approved';gate.approvedBy=by;gate.approvedAt=record.at;
    gate.signoffs={deploymentOwner:{by:by,at:record.at},uatTech:{by:by,at:record.at}};
    return {ok:true};
  }
  A.workflow = { deliveryKey:deliveryKey, businessReview:businessReview, reviewerIds: reviewerIds, prototypeReady: prototypeReady, prototypeBasis: prototypeBasis, preparePrototype: preparePrototype, currentPrototypeApproval: currentPrototypeApproval, approvePrototype: approvePrototype, businessUat: businessUat, handover: handover, handoverReady: handoverReady, handoverBasis: handoverBasis, currentHandoverApproval: currentHandoverApproval, approveHandover: approveHandover };
})();
