/* AIAE Lead Management — pages/test-cases.js.
 * The "Test cases" view of the Data stage (flow stage 6, after the ER diagram): test and UAT cases, QA Lead + Business Owner gate
 * `testCases`, draft UAT sheet. Loaded by data.html and registered through AIAE.testCasesView, which pages/data.js mounts as its
 * `cases` view. Content and helpers: data/requirements.js (AIAE.requirementsModel). Styles: css/pages/requirements.css (p-reqcases-*). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var RM = AIAE.requirementsModel;

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function hasDraft(ctx) { return !!(ctx.sys.requirements && Array.isArray(ctx.sys.requirements.items)); }
  function ownerChoices(ctx) {
    return Object.keys(AIAE.registry.people || {}).map(function (id) { return AIAE.registry.people[id]; }).filter(function (p) { return p.roles && p.roles[ctx.sys.workspaceId]; });
  }

  /* ------------------------------------------------------------ v2.2 02a: test and UAT cases
   * Drafted by the test design agent after Solution Design is approved. The QA Lead approves the cases and expected results,
   * the Business Owner confirms the outcomes (one gate, two named approvers), and approval locks them. */
  var CASES_GATE = 'testCases';
  var caseUI = { version:null, edit:null };
  var caseDraftListener = false;
  function syncCaseDraft(event) {
    var form=event.target&&event.target.closest&&event.target.closest('form[data-form="req-case-save"]'),edit=caseUI.edit;
    if(!form||!edit)return;
    var item=RM.caseItems({groups:edit.groups}).filter(function(x){return x.testId===edit.id;})[0];if(!item)return;
    var data=new FormData(form);
    item.preconditions=String(data.get('preconditions')||'');item.inputs=String(data.get('inputs')||'');item.expected=String(data.get('expected')||'');
    item.mandatory=data.get('mandatory')===''?null:data.get('mandatory')==='yes';item.applicability=String(data.get('applicability')||'pending');
    item.applicabilityReason=String(data.get('applicabilityReason')||'');item.sourceRefs=data.getAll('source');
    item.testDataRefs=String(data.get('testDataRefs')||'').split(',').map(function(x){return x.trim();}).filter(Boolean);
    item.uatRefs=data.getAll('uatRef');item.pending={ownerId:String(data.get('pendingOwner')||'')||null,action:String(data.get('pendingAction')||'')};
  }
  function casesGate(ctx) { return (ctx.sys.gates && ctx.sys.gates[CASES_GATE]) || { status: 'locked' }; }
  function casesJob(ctx) { return AIAE.jobs.get(ctx.sys, 'requirements.testdesign'); }
  function casesDrafted(ctx) { return !!RM.latestCaseVersion(ctx.sys); }
  function casesLocked(ctx) { return RM.casesLocked(ctx.sys); }
  function startCasesDraft(ctx) {
    if (AIAE.preview || ctx.sim || casesDrafted(ctx) || RM.readiness(ctx.sys).length || !RM.latestVersion(ctx.sys) || RM.latestVersion(ctx.sys).legacy) return;
    if (casesJob(ctx).status !== 'running') AIAE.jobs.start(ctx.sys.id, 'requirements.testdesign');
  }
  function personOf(id) { return AIAE.person(id) || { id: id, name: id || 'Someone' }; }
  function openCaseSheet(ctx, id) {
    var selected=caseUI.version || (RM.latestCaseVersion(ctx.sys)||{}).number;
    var v=(ctx.sys.requirements&&ctx.sys.requirements.cases&&ctx.sys.requirements.cases.versions||[]).filter(function(x){return x.number===selected;})[0];
    if(!v&&AIAE.preview) {v={number:1,groups:RM.draftCaseGroups(ctx.sys)};selected=v.number;}
    var approved=ctx.sys.requirements&&ctx.sys.requirements.cases&&ctx.sys.requirements.cases.approvals&&ctx.sys.requirements.cases.approvals[selected];
    var req=v&&(approved?approved.groups:v.groups).filter(function(x){return x.reqId===id;})[0];
    if (!req) return;
    var groups = req.scenarios, current=RM.latestCaseVersion(ctx.sys)&&selected===RM.latestCaseVersion(ctx.sys).number;
    var cases = ctx.sys.requirements&&ctx.sys.requirements.cases;
    var selectedApproved=!!(cases&&cases.approvals&&cases.approvals[selected]);
    var reviews=selectedApproved?(cases.approvals[selected].reviews||{}):(cases&&cases.reviewsByVersion?cases.reviewsByVersion[selected]||{}:{});
    ui().sheet.open({
      title: req.reqId + ' · ' + req.reqTitle,
      description: 'Case Set Version '+selected+' · '+groups.length+' scenario proposals. Expected results require human review.'+(selectedApproved?' Changes require a new version.':''),
      width: 640, secondary: 'Close',
      body: h`<div class="p-reqcases-scenarios">${groups.map(function (group, groupIndex) {
        return h`<details class="p-reqcases-scenario"${groupIndex === 0 ? ' open' : ''}><summary><span class="p-reqcases-scenario__id">${group.id}</span><strong>${group.title}</strong><span>${group.cases.length} cases ${icon('chevron-down', { size: 16 })}</span></summary>
          <div class="p-reqcases-scenario__cases">${group.cases.map(function (testCase, caseIndex) {
            return h`<details class="p-reqcases-case" data-type="${testCase.caseType}"${groupIndex === 0 && caseIndex === 0 ? ' open' : ''}><summary><span class="p-reqcases-case__labels"><span class="p-reqcases-case__type">${testCase.caseLabel}</span><code class="p-reqcases-case__id">${testCase.testId}</code></span><strong>${testCase.title}</strong>${icon('chevron-down', { size: 16 })}</summary>
              <div class="p-reqcases-case__body"><p><strong>Preconditions:</strong> ${testCase.preconditions||'Not recorded'}</p><p><strong>Inputs:</strong> ${testCase.inputs||'Not recorded'}</p>
              <div class="p-reqcases-case__steps"><h4>Steps</h4>${Array.isArray(testCase.steps)&&testCase.steps.length?h`<ol>${testCase.steps.map(function(step){return h`<li>${step}</li>`;})}</ol>`:h`<p>No action steps recorded for this case version. Review the case in Test Cases.</p>`}</div>
              <div class="p-reqcases-case__expected"><h4>Expected result${selectedApproved ? ' · locked' : ''}</h4><p>${testCase.expected||'Not recorded'}</p></div>
              <p>Mandatory: ${testCase.mandatory===null?'Pending':testCase.mandatory?'Yes':'No'} · Applicability: ${testCase.applicability||'Pending'}</p>
              <p>Source records: ${(testCase.sourceRefs||[]).join(', ')||'Not recorded'} · Test data: ${(testCase.testDataRefs||[]).join(', ')||'Not recorded'} · UAT reference: ${(testCase.uatRefs||[]).join(', ')||'Not linked'}</p>
              <p>Review: ${reviews[testCase.testId]?'Recorded by '+personOf(reviews[testCase.testId].by).name:'Pending'}</p>
              ${current&&!selectedApproved?h`<div class="p-reqcases-case__actions"><button type="button" data-action="req-case-edit" data-case="${testCase.testId}">Edit case</button><button type="button" data-action="req-case-review" data-case="${testCase.testId}">Mark reviewed</button></div>`:''}</div></details>`;
          })}</div></details>`;
      })}</div>`
    });
  }
  function openUatSheet(ctx) {
    var selected=caseUI.version || (RM.latestCaseVersion(ctx.sys)||{}).number;
    var v=(ctx.sys.requirements&&ctx.sys.requirements.cases&&ctx.sys.requirements.cases.versions||[]).filter(function(x){return x.number===selected;})[0];
    var approval=ctx.sys.requirements&&ctx.sys.requirements.cases&&ctx.sys.requirements.cases.approvals&&ctx.sys.requirements.cases.approvals[selected];
    var rows=RM.caseItems(approval||v);
    ui().sheet.open({
      title: 'Draft UAT sheet · Case Set Version '+selected, description: 'Local planning sheet from this saved case set. No execution result is implied.', width: 720, secondary: 'Close',
      body: h`${ui().banner({ tone: 'warning', title: 'Draft — not executed UAT', body: 'MetLife runs its own UAT on the exact candidate in user testing. Nothing in this sheet has been run.' })}
        <div class="p-reqcases-sheet-wrap"><table class="p-reqcases-sheet"><thead><tr><th scope="col">Case</th><th scope="col">Requirement</th><th scope="col">What is checked</th><th scope="col">Expected result</th><th scope="col">UAT reference</th><th scope="col">Result</th></tr></thead>
        <tbody>${rows.map(function (r) { return h`<tr><td><code>${r.testId}</code></td><td>${ui().reqChip(r.reqId)}</td><td>${r.title}</td><td>${r.expected}</td><td>${(r.uatRefs||[]).join(', ')||'Not linked'}</td><td>Not executed</td></tr>`; })}</tbody></table></div>`
    });
  }
  function caseEditor(ctx) {
    var edit=caseUI.edit;if(!edit)return '';
    var item=RM.caseItems({groups:edit.groups}).filter(function(x){return x.testId===edit.id;})[0];if(!item)return '';
    var sources=RM.sourceChoices(ctx.sys), people=ownerChoices(ctx).filter(function(p){return (p.roles[ctx.sys.workspaceId]||[]).some(function(role){return role!=='viewer';});}), uat=RM.caseUatChoices(ctx.sys).filter(function(x){return x.reqId===item.reqId;});
    return h`<section class="p-reqcases-editor" id="case-editor" aria-label="Edit case ${item.testId}"><h2>Edit ${item.testId}</h2>
      <p>Changes create a new case-set version. Earlier expected results stay in history.</p>
      ${edit.error?ui().banner({tone:'warning',title:'Case not saved',body:edit.error}):''}
      <form data-form="req-case-save" novalidate>
        <label>Preconditions<textarea name="preconditions" rows="2">${item.preconditions||''}</textarea></label>
        <label>Inputs and action<textarea name="inputs" rows="2">${item.inputs||''}</textarea></label>
        <label>Expected result<textarea name="expected" rows="3">${item.expected||''}</textarea></label>
        <div class="p-reqcases-editor__pair"><label>Mandatory decision<select name="mandatory"><option value=""${item.mandatory===null?' selected':''}>Pending</option><option value="yes"${item.mandatory===true?' selected':''}>Mandatory</option><option value="no"${item.mandatory===false?' selected':''}>Optional</option></select></label>
        <label>Applicability<select name="applicability"><option value="pending"${item.applicability==='pending'?' selected':''}>Pending</option><option value="applicable"${item.applicability==='applicable'?' selected':''}>Applicable</option><option value="excluded"${item.applicability==='excluded'?' selected':''}>Excluded with reason</option></select></label></div>
        <label>Applicability reason<input name="applicabilityReason" value="${item.applicabilityReason||''}"></label>
        <fieldset><legend>Current source records</legend>${sources.length?sources.map(function(s){return h`<label><input type="checkbox" name="source" value="${s.id}"${(item.sourceRefs||[]).indexOf(s.id)!==-1?' checked':''}> ${s.name} · ${s.eligible?'Permitted':'Unavailable or held'}</label>`;}):h`<p>No permitted source records are available.</p>`}</fieldset>
        <label>Test data references, if recorded · human entered and unverified<input name="testDataRefs" value="${(item.testDataRefs||[]).join(', ')}" placeholder="DATA-001, FIXTURE-LEAD-02"></label>
        <fieldset><legend>Local UAT scenario references for ${item.reqId} · link only where applicable</legend>${uat.length?uat.map(function(ref){return h`<label><input type="checkbox" name="uatRef" value="${ref.id}"${(item.uatRefs||[]).indexOf(ref.id)!==-1?' checked':''}> ${ref.id} · ${ref.title}</label>`;}):h`<p>No local UAT scenario is mapped to this requirement. Keep supplied-pack coverage pending.</p>`}</fieldset>
        <div class="p-reqcases-editor__pair"><label>Pending owner<select name="pendingOwner"><option value="">Not recorded</option>${people.map(function(p){return h`<option value="${p.id}"${item.pending&&item.pending.ownerId===p.id?' selected':''}>${p.name}</option>`;})}</select></label>
        <label>Next action<input name="pendingAction" value="${item.pending&&item.pending.action||''}" placeholder="Ask QA for test records with withdrawn contact permission."></label></div>
        <div class="p-reqcases-editor__actions"><button type="submit" class="c-btn c-btn--primary">Save new version</button><button type="button" class="c-btn c-btn--secondary" data-action="req-case-cancel-edit">Cancel</button></div>
      </form></section>`;
  }
  function casesSubtitle(ctx) {
    if (!ctx.sys) return '';
    return 'Review case inputs and expected results before the named reviewers approve this version.';
  }
  function casesCover(groups, options) {
    options = options || {};
    var items = RM.caseItems({ groups: groups }), scenarios = groups.reduce(function (sum, group) { return sum + group.scenarios.length; }, 0);
    return h`<header class="p-reqcases-cover" data-tour="data-page-intro"><div><span class="p-reqcases-eyebrow">TEST CASES</span><h2>POC Test Specification ${ui().statusChip({ label: options.locked ? 'Locked' : 'Draft', tone: options.locked ? 'success' : 'ai' })}</h2><p>${'Review scenarios, case inputs and expected results. The QA Lead and Business Owner approve the same case-set version before its expected results lock.'}</p></div><dl class="p-reqcases-stats"><div><dt>Requirements</dt><dd>${groups.length}</dd></div><div><dt>Scenarios</dt><dd>${scenarios}</dd></div><div><dt>Cases</dt><dd>${items.length}</dd></div></dl></header>`;
  }
  function casesCoverage(items) {
    return h`<ul class="p-reqcases-coverage" aria-label="Case coverage">${RM.CASE_TYPES.map(function (type) { return h`<li data-type="${type.key}"><strong>${items.filter(function (item) { return item.caseType === type.key; }).length}</strong><span>${type.label}</span></li>`; })}</ul>`;
  }
  function casesListHeading() {
    return h`<div class="p-reqcases-list-heading"><h3>Cases by requirement</h3><p>Open a requirement to read its scenarios, cases and expected results.</p></div>`;
  }
  function casesReferenceLock() {
    return h`<section class="p-reqcases-protection" data-tour="cases-lock" aria-label="Expected-result protection"><span class="p-reqcases-panel-icon">${icon('lock',{size:20})}</span><div><span class="p-reqcases-eyebrow">EXPECTED-RESULT PROTECTION</span><h2>Approved results stay protected</h2><p>Approval locks the expected results for one case-set version. A controlled new draft keeps the earlier record and requires fresh review.</p></div>${ui().statusChip({label:'Awaiting approval',tone:'info'})}</section>`;
  }
  function casesReferenceDecision(ctx) {
    var people=ctx.sys.approvers || {},groups=RM.draftCaseGroups(ctx.sys),items=RM.caseItems({groups:groups});
    return ui().signoffGate(ctx,{id:'cases-signoff',tour:'cases-decision',code:'G6',title:'Approve and lock the POC Test Specification',approvedTitle:'POC Test Specification locked',intro:'The QA Lead and the Business Owner approve the cases and their expected results together. Approving locks them, so a coding agent cannot change a test to make code pass.',version:1,covers:[groups.reduce(function(n,g){return n+g.scenarios.length;},0)+' scenarios and '+items.length+' cases, each written for its scenario','Expected results and the evidence each case must leave','Field mapping holds and their reasons remain attached to affected cases'],checks:[{met:true,label:'Requirements approved'},{met:true,label:'Data model approved'},{met:true,label:'Every scenario has written cases and expected results'}],signers:[{id:'qaLead',role:'QA Lead',personId:people.qaLead,note:'Owns the expected results'},{id:'businessOwner',role:'Business Owner',personId:people.businessOwner,note:'Confirms the outcomes'}],requestHint:'Not right yet? Ask for changes. AIAE revises the cases and both owners approve them again.',continueHref:ctx.nav.href('interactive-prototype',{sys:ctx.sys.id,view:'prototype'}),continueLabel:'Continue to Interactive Prototype',confirmDescription:'You are agreeing that these cases and their expected results are right. After both owners approve they are locked, and a changed test needs a new version.',confirmNote:'Draft SIT, QA and UAT sheets are planning documents. They are not executed results.'});
  }
  function casesReferenceUat() {
    return h`<section class="p-reqcases-uat p-reqcases-uat--reference" data-tour="uat-draft" aria-label="UAT planning"><span class="p-reqcases-panel-icon">${icon('file-text',{size:20})}</span><div class="p-reqcases-uat__text"><span class="p-reqcases-eyebrow">PLANNING TO EXECUTION</span><h2>Prepare a UAT planning sheet</h2><p>A saved case-set version can provide draft planning rows. These planning rows are not executed results and do not replace MetLife’s separate supplied 58-case UAT pack.</p></div>${ui().statusChip({label:'Not executed',tone:'warning'})}</section>`;
  }
  function casesGateBar(ctx) {
    var state=RM.caseApprovalState(ctx.sys,null,null),v=RM.latestCaseVersion(ctx.sys),g=casesGate(ctx),old=caseUI.version&&v&&caseUI.version!==v.number;
    var people=state.people||{}, approved=RM.currentCasesApproval(ctx.sys),blocked=state.reasons.length&&!approved;
    if(AIAE.prototypeApprovalsOpen)return h`<section class="p-reqcases-decision" data-tour="cases-decision"><div class="p-reqcases-decision__head"><div><h2>${approved?'Test cases approved':'Review test cases'}</h2><p>${v?'Version '+v.number:'Prepare a case-set version to review.'}</p></div></div><div class="p-reqcases-decision__actions">${approved?ui().button({label:'Continue to Interactive Prototype',action:'cases-continue-design',variant:'primary'}):h`${ui().button({label:'Request changes',variant:'secondary',action:'cases-request-changes'})}${ui().button({label:'Approve',variant:'approve',action:'cases-approve-version',data:{version:v&&v.number},disabled:!v||!!old||!state.ok||!ctx.user,disabledReason:state.reasons[0]})}`}</div></section>`;

    return h`<section class="p-reqcases-decision" data-tour="cases-decision" aria-label="Case-set decisions"><div class="p-reqcases-decision__head"><div><span class="p-reqcases-eyebrow">CASE-SET DECISION</span><h2>Review and sign off</h2><p>${approved?'Approved Case Set Version '+v.number+' is current. Expected results are locked for this version.':old?'Select the current version to review or approve.':v?'Review the current case set before recording the named decisions.':'Prepare a current case-set version before requesting review.'}</p></div>${ui().statusChip({label:approved?'Approved':old?'Historical version':v?'Review pending':'Not prepared',tone:approved?'success':old?'info':'warning'})}</div>
      ${blocked?h`<details class="p-reqcases-review-items"><summary><span>${icon('alert-triangle',{size:17})}<span><strong>${state.reasons.length} review ${state.reasons.length===1?'item':'items'} to resolve</strong><span>See what needs attention before sign-off.</span></span></span>${icon('chevron-down',{size:16})}</summary><ul>${state.reasons.slice(0,12).map(function(reason){return h`<li>${reason}</li>`;})}</ul>${state.reasons.length>12?h`<p>And ${state.reasons.length-12} more case items.</p>`:''}</details>`:''}
      <div class="p-reqcases-reviewers">${['qaLead','businessOwner'].map(function(role){var sign=g.signoffs&&g.signoffs[role],id=people[role],signed=v&&sign&&sign.version===v.number;return h`<div class="p-reqcases-reviewer"><span class="p-reqcases-reviewer__icon">${icon(role==='qaLead'?'check-square':'user',{size:20})}</span><div class="p-reqcases-reviewer__body"><h3>${role==='qaLead'?'QA Lead':'Business Owner'}</h3><p>${id?personOf(id).name:'Reviewer not assigned'}</p><span class="p-reqcases-reviewer__state">${signed?'Signed for Version '+v.number:v?'Waiting for this version’s decision':'A current case set is required'}</span>
        ${v&&!approved&&!old&&ctx.user&&AIAE.canApproveAs(ctx.user.id,id)&&!sign&&state.ok?ui().button({label:'Sign as '+(role==='qaLead'?'QA Lead':'Business Owner'),variant:'primary',size:'sm',action:'req-cases-sign',data:{role:role,version:v.number}}):''}</div>${ui().statusChip({label:signed?'Recorded':'Pending',tone:signed?'info':'neutral'})}</div>`;})}</div>
      ${v&&!approved&&!old&&state.ok||approved?h`<div class="p-reqcases-decision__actions">${v&&!approved&&!old&&state.ok?ui().button({label:'Request named review',variant:'secondary',size:'sm',action:'req-cases-request'}):''}${approved?ui().button({label:'Continue to Interactive Prototype',variant:'primary',size:'sm',action:'cases-continue-design'}):''}</div>`:''}
    </section>`;
  }
  function renderCases(ctx) {
    if (caseUI.projectId !== ctx.sys.id) { caseUI.projectId=ctx.sys.id; caseUI.version=null; caseUI.edit=null; caseUI.refresh=null; }
    if (ctx.sim === 'loading') return h`<div class="p-reqcases">${ui().skeleton({ kind: 'tiles', count: 4 })}${ui().skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'documents', boxed: true, title: 'No test cases yet', body: 'AIAE drafts the test and UAT cases after Solution Design is approved.' });
    if (ctx.sim === 'error') return ui().errorState({ title: 'The test cases didn’t load', body: 'Your work is saved. Try again.', retryAction: 'cases-retry' });
    var drafted = casesDrafted(ctx);
    if (!drafted) {
      var job = casesJob(ctx);
      var blocked=RM.readiness(ctx.sys),legacy=RM.latestVersion(ctx.sys)&&RM.latestVersion(ctx.sys).legacy;
      if(AIAE.preview){var proposals=RM.draftCaseGroups(ctx.sys);return h`<div class="p-reqcases p-reqcases-document">${casesCover(proposals, { reference: true })}${casesReferenceLock()}${casesCoverage(RM.caseItems({ groups: proposals }))}<section data-tour="cases-list" aria-label="Cases by requirement">${casesListHeading()}<div class="p-reqcases-grid">${proposals.map(function(req){return h`<button type="button" class="p-reqcases-tile" data-action="req-open-cases" data-req="${req.reqId}"><span class="p-reqcases-reqtile__top">${ui().reqChip(req.reqId)}${icon('chevron-right', { size: 18 })}</span><strong>${req.reqTitle}</strong><span>${req.scenarios.length} scenarios · ${RM.caseItems({groups:[req]}).length} proposed cases</span><span class="p-reqcases-casetypes">${RM.CASE_TYPES.map(function (type) { return h`<span data-type="${type.key}">${type.label}</span>`; })}</span></button>`;})}</div></section>${casesReferenceUat()}${casesReferenceDecision(ctx)}</div>`;}
      return h`<div class="p-reqcases p-reqcases-document" aria-live="polite">${casesCover([])}${ui().banner({ tone: blocked.length || legacy || job.status === 'failed' ? 'warning' : 'ai', title: legacy ? 'Earlier case state has an unknown basis' : blocked.length ? 'Case drafting is waiting for current inputs' : job.status === 'failed' ? 'The test cases could not be drafted' : job.status === 'done' ? 'Prepare a current case set' : 'Drafting the test and UAT cases', body: legacy ? 'Save a current requirements version before preparing a case set. Earlier flags do not count as case-set approval.' : blocked[0] || job.error || 'The test design agent proposes cases from current approved requirements and architecture. Human review is still required.' })}
        <div data-tour="cases-list">${!blocked.length&&!legacy&&job.status==='running'?ui().agentCard({ job: job, jobKey: 'requirements.testdesign', agent: 'test-design', title: 'Test and UAT cases', description: 'Seven case types proposed for each scenario', cancelAction: 'req-cases-cancel', retryAction: 'req-cases-retry' }):!blocked.length&&!legacy?ui().button({label:'Prepare current case set',variant:'secondary',action:'req-cases-retry'}):''}</div>
        ${casesGateBar(ctx)}</div>`;
    }
    var g = casesGate(ctx), locked = casesLocked(ctx), latest=RM.latestCaseVersion(ctx.sys), versions=ctx.sys.requirements.cases.versions||[];
    var selected=versions.filter(function(x){return x.number===(caseUI.version||latest.number);})[0]||latest;
    var old=selected.number!==latest.number, stale=JSON.stringify(latest.basis)!==JSON.stringify(RM.caseBasis(ctx.sys));
    var selectedApproved=!!(ctx.sys.requirements.cases.approvals&&ctx.sys.requirements.cases.approvals[selected.number]);
    if(selectedApproved) selected=Object.assign({},selected,{groups:ctx.sys.requirements.cases.approvals[selected.number].groups});
    var items=RM.caseItems(selected), n={cases:items.length,requirements:selected.groups.length,scenarios:selected.groups.reduce(function(sum,x){return sum+x.scenarios.length;},0)};
    var lock;
    if (selectedApproved) {
      var past=ctx.sys.requirements.cases.approvals[selected.number];
      lock = h`<div class="p-reqcases-lock" data-locked="true">${icon('lock', { size: 18 })}<div><strong>Expected results are locked for Version ${selected.number}.</strong>This saved approval is historical if a newer draft exists.${past.by?' Approved by '+personOf(past.by).name+'.':''}</div></div>`;
    } else if (g.status === 'invalidated') {
      lock = ui().banner({ tone: 'warning', title: 'Approval cleared', body: 'The requirements changed, so the QA Lead approves the test and UAT cases again. Expected results are not locked until then.' });
    } else if (g.status === 'changes-requested') {
      lock = ui().banner({ tone: 'ai', title: casesReviseJob(ctx).status === 'running' ? 'AIAE is applying the QA Lead’s changes' : 'Changes requested', body: casesReviseJob(ctx).status === 'running' ? ((casesReviseJob(ctx).steps[casesReviseJob(ctx).stepIndex] || {}).label || 'Working') : 'AIAE prepares revised cases for QA review.' });
    } else {
      lock = h`<div class="p-reqcases-lock" data-locked="false">${icon('unlock', { size: 18 })}<div><strong>Expected results are not locked yet.</strong>The QA Lead approves them and the Business Owner confirms the outcomes. After that, a coding agent cannot change them to pass.</div></div>`;
    }
    var tiles = selected.groups.map(function (req) {
      var groups = req.scenarios;
      return h`<button type="button" class="p-reqcases-tile" data-action="req-open-cases" data-req="${req.reqId}">
        <span class="p-reqcases-reqtile__top">${ui().reqChip(req.reqId)}${icon('chevron-right', { size: 18 })}</span>
        <strong>${req.reqTitle}</strong><span>${U.plural(groups.length, 'scenario')} · ${groups.reduce(function(sum,x){return sum+x.cases.length;},0)} proposed cases${locked ? h` <span class="p-reqcases-tile__lock">${icon('lock', { size: 12 })}Locked</span>` : ''}</span>
        <span class="p-reqcases-casetypes">${RM.CASE_TYPES.map(function (type) { return h`<span data-type="${type.key}">${type.label}</span>`; })}</span>
      </button>`;
    });
    var uat = h`<section class="p-reqcases-uat" data-tour="uat-draft"><div class="p-reqcases-uat__text"><h2>Draft UAT sheet ${ui().statusChip({label:'Not executed',tone:'warning'})}</h2><p>Prepared from selected Case Set Version ${selected.number}. ${n.cases} proposed case rows are planning coverage; the separate supplied 58-case UAT pack is not represented as executed here.</p></div>${ui().button({label:'View draft sheet',variant:'secondary',size:'sm',icon:'file-text',action:'req-open-uat-sheet'})}</section>`;
    return h`<div class="p-reqcases p-reqcases-document">${casesCover(selected.groups, { locked: selectedApproved })}
      <div class="p-reqcases-lock-target" data-tour="cases-lock">${lock}</div>
      ${!selectedApproved&&/Change request recorded/.test(selected.reason||'')?ui().banner({tone:'warning',title:'Case correction still needed',body:'The change request opened a new draft. Its expected results were copied for human correction and need renewed review.'}):''}
      <div class="p-reqcases-version"><strong>Case-set history</strong>${versions.map(function(x){return ui().button({label:'Version '+x.number+(x.number===latest.number?' · Current':' · Historical'),variant:x.number===selected.number?'primary':'secondary',size:'sm',action:'req-case-version',data:{version:x.number}});})}${selected.number>1?ui().button({label:'Compare with previous',variant:'tertiary',size:'sm',action:'req-case-compare'}):''}${locked&&!old?ui().button({label:'Create new draft',variant:'secondary',size:'sm',action:'req-case-new-draft'}):''}<span>${n.requirements} requirements · ${n.scenarios} scenarios · ${n.cases} proposed cases · ${items.filter(function(x){return x.uatRefs&&x.uatRefs.length;}).length} linked to local UAT scenario rows; supplied 58-case pack remains unmapped</span></div>
      ${stale&&!old?ui().banner({tone:'warning',title:'Case set is stale',body:'Requirements approval or inputs changed. Refresh into a new case-set version while retaining recorded edits and history.'}):''}
      ${stale&&!old&&RM.currentRequirementsApproval(ctx.sys)?ui().button({label:'Refresh from approved requirements',variant:'secondary',action:'req-case-refresh'}):''}
      ${caseUI.refresh&&caseUI.refresh.projectId===ctx.sys.id?h`<section class="p-reqcases-editor" aria-label="Refresh preview"><h2>Preview refreshed case set</h2><p>Keep existing cases and human wording for unchanged requirements. Bind a new draft to Requirements Version ${RM.latestVersion(ctx.sys).number}; earlier case sets and reviews remain in history.</p><p>New requirement groups proposed: ${caseUI.refresh.added.join(', ')||'None'}. Removed groups kept in history: ${caseUI.refresh.removed.join(', ')||'None'}. Review every new case before approval.</p><div class="p-reqcases-editor__actions">${ui().button({label:'Create refreshed draft',variant:'primary',action:'req-case-apply-refresh'})}${ui().button({label:'Cancel',variant:'secondary',action:'req-case-cancel-refresh'})}</div></section>`:''}
      ${old?ui().banner({tone:'info',title:'Historical version',body:'Expected results and case decisions here remain as saved.'}):''}
      ${caseEditor(ctx)}
      ${casesCoverage(items)}
      <section data-tour="cases-list" aria-label="Test cases by requirement">${casesListHeading()}<div class="p-reqcases-grid">${tiles}</div></section>
      ${uat}
      ${casesGateBar(ctx)}
    </div>`;
  }
  function casesReviseJob(ctx) { return AIAE.jobs.get(ctx.sys, 'requirements.casesrevise'); }
  function mountCases(ctx) {
    if (!caseDraftListener) {document.addEventListener('input',syncCaseDraft,true);document.addEventListener('change',syncCaseDraft,true);caseDraftListener=true;}
    startCasesDraft(ctx);
    if (!ctx.params.req) return;
    setTimeout(function () {
      openCaseSheet(AIAE.ctx(), ctx.params.req);
      var url = new URL(window.location.href);
      url.searchParams.delete('req');
      history.replaceState(null, '', url.href);
    }, 0);
  }

  var actions = {
    'req-cases-cancel': function (ctx, el) { ctx.jobs.cancel(ctx.sys.id, el.dataset.job); },
    'req-cases-retry': function (ctx) { if (RM.readiness(ctx.sys).length) { ui().toast({tone:'warning',text:RM.readiness(ctx.sys)[0]}); return; } ctx.jobs.start(ctx.sys.id, 'requirements.testdesign'); },
    'req-open-cases': function (ctx, el) { openCaseSheet(ctx, el.dataset.req); },
    'req-open-uat-sheet': function (ctx) { openUatSheet(ctx); },
    'req-case-version': function (ctx, el) { caseUI.version=Number(el.dataset.version); caseUI.edit=null; ctx.rerender(); },
    'req-case-compare': function (ctx) {
      var versions=ctx.sys.requirements&&ctx.sys.requirements.cases&&ctx.sys.requirements.cases.versions||[],v=versions.filter(function(x){return x.number===(caseUI.version||RM.latestCaseVersion(ctx.sys).number);})[0];
      var prev=v&&versions.filter(function(x){return x.number===v.number-1;})[0];if(!v||!prev)return;
      var before=RM.caseItems(prev),after=RM.caseItems(v),changes=after.filter(function(it){var old=before.filter(function(x){return x.testId===it.testId;})[0];return !old||JSON.stringify(old)!==JSON.stringify(it);});
      ui().sheet.open({title:'Case Set Version '+prev.number+' → '+v.number,description:changes.length+' cases changed. Earlier expected results remain saved.',width:640,secondary:'Close',
        body:h`<div class="p-reqcases-compare">${changes.length?changes.map(function(it){var old=before.filter(function(x){return x.testId===it.testId;})[0];return h`<section><h3>${it.testId}</h3><p><strong>Earlier expected:</strong> ${old&&old.expected||'New case'}</p><p><strong>Current expected:</strong> ${it.expected}</p></section>`;}):h`<p>Case content is unchanged; the current input basis or review state changed.</p>`}</div>`});
    },
    'req-case-new-draft': function (ctx) {
      var v=RM.latestCaseVersion(ctx.sys),result=null;if(!v||!RM.currentCasesApproval(ctx.sys)||AIAE.preview)return;
      ctx.store.commit('Create new case-set draft',function(st){var sys=st.systems[ctx.sys.id];if(!RM.currentCasesApproval(sys))return;result=RM.saveCaseVersion(sys,U.clone(v.groups),ctx.user&&ctx.user.id,v.number,RM.caseBasis(sys),{force:true,newDraft:true,reason:'Controlled new draft from approved case set'});});
      if(result&&result.ok){caseUI.version=null;ctx.rerender();ui().toast({tone:'info',text:'New draft created. Previous approved expected results remain in history.'});}
    },
    'req-case-edit': function (ctx, el) {
      var currentSet=RM.latestCaseVersion(ctx.sys), approvals=ctx.sys.requirements&&ctx.sys.requirements.cases&&ctx.sys.requirements.cases.approvals||{};
      if (AIAE.preview || ctx.sim || !currentSet || approvals[currentSet.number] || caseUI.version && caseUI.version !== currentSet.number) return;
      var v=RM.latestCaseVersion(ctx.sys), found=v && RM.caseItems(v).filter(function(x){return x.testId===el.dataset.case;})[0];
      if (!found) return;
      caseUI.edit={id:found.testId, groups:U.clone(v.groups), baseNumber:v.number, baseBasis:RM.caseBasis(ctx.sys), error:null};
      ui().sheet.close(); ctx.rerender();
    },
    'req-case-cancel-edit': function (ctx) { caseUI.edit=null; ctx.rerender(); },
    'req-case-refresh': function (ctx) {
      var v=RM.latestCaseVersion(ctx.sys), basis=RM.caseBasis(ctx.sys);
      if (!v || !RM.currentRequirementsApproval(ctx.sys)) return;
      var current=RM.caseRequirements(ctx.sys),ids=current.map(function(x){return x.id;}),previous=v.groups.map(function(x){return x.reqId;});
      var added=current.filter(function(x){return previous.indexOf(x.id)===-1;}).map(function(x){return x.id;}),removed=previous.filter(function(id){return ids.indexOf(id)===-1;});
      var generated=RM.draftCaseGroups(ctx.sys);
      var groups=v.groups.filter(function(x){return ids.indexOf(x.reqId)!==-1;}).map(function(x){return U.clone(x);}).concat(generated.filter(function(x){return added.indexOf(x.reqId)!==-1;}));
      caseUI.refresh={projectId:ctx.sys.id,baseNumber:v.number,basis:basis,groups:groups,added:added,removed:removed};ctx.rerender();
    },
    'req-case-cancel-refresh': function (ctx) {caseUI.refresh=null;ctx.rerender();},
    'req-case-apply-refresh': function (ctx) {
      var draft=caseUI.refresh,result=null;if(!draft||draft.projectId!==ctx.sys.id)return;
      ctx.store.commit('Refresh case-set basis',function(st){var sys=st.systems[ctx.sys.id];if(!RM.currentRequirementsApproval(sys)||JSON.stringify(draft.basis)!==JSON.stringify(RM.caseBasis(sys)))return;result=RM.saveCaseVersion(sys,draft.groups,ctx.user&&ctx.user.id,draft.baseNumber,draft.basis,{refresh:true,newDraft:true,reason:'Refresh from current approved requirements'});});
      if(result&&result.ok){caseUI.refresh=null;caseUI.version=null;caseUI.edit=null;ctx.rerender();}
      ui().toast(result&&result.ok?{tone:'info',text:'A new case-set version keeps prior edits and needs renewed review.'}:{tone:'warning',text:result&&result.reason||'Inputs changed again. Reopen the refresh preview.'});
    },
    'req-case-review': function (ctx, el) {
      var v=RM.latestCaseVersion(ctx.sys), review=null;
      if (AIAE.preview || caseUI.version && v && caseUI.version!==v.number) return;
      ctx.store.commit('Review case '+el.dataset.case,function(st){review=RM.markCaseReviewed(st.systems[ctx.sys.id],el.dataset.case,ctx.user && ctx.user.id);});
      ui().toast(review ? {tone:'success',text:el.dataset.case+' reviewed for the current case-set version.'} : {tone:'warning',text:'Open the current case set and resolve changed inputs before reviewing.'});
    },
    'req-cases-request': function (ctx) {
      var v=RM.latestCaseVersion(ctx.sys), state=RM.caseApprovalState(ctx.sys,null,null), result=null;
      if (AIAE.preview || caseUI.version && v && caseUI.version!==v.number || !state.ok) {ui().toast({tone:'warning',text:state.reasons[0] || 'Select the current case set.'});return;}
      ctx.store.commit('Request case-set review',function(st){var sys=st.systems[ctx.sys.id];if(RM.caseApprovalState(sys,null,null).ok)result=AIAE.lifecycle.requestApproval(sys,'testCases',{by:ctx.user && ctx.user.id});});
      ui().toast(result && result.ok ? {tone:'info',text:'Review requested for Case Set Version '+v.number+'.'} : {tone:'warning',text:result && result.reason || 'Review request was not recorded.'});
    },
    'cases-request-changes':function(ctx){ui().requestChangesSheet(ctx,'testCases',{topic:'Test cases',version:(RM.latestCaseVersion(ctx.sys)||{}).number});},
    'cases-approve-version':function(ctx,el){if(!AIAE.preview&&(!caseUI.version||caseUI.version===Number(el.dataset.version)))return ui().approveVersion(ctx,'testCases',Number(el.dataset.version));},
    'req-cases-sign': function (ctx, el) {
      var version=Number(el.dataset.version), role=el.dataset.role, state=RM.caseApprovalState(ctx.sys,ctx.user && ctx.user.id,role), result=null;
      if (AIAE.preview || caseUI.version && caseUI.version!==version || !state.ok || !state.current || state.current.number!==version) {ui().toast({tone:'warning',text:state.reasons[0] || 'Select the current case set.'});return;}
      ctx.store.commit('Sign case set as '+role,function(st){result=AIAE.lifecycle.approve(st.systems[ctx.sys.id],'testCases',{by:ctx.user.id,role:role,casesVersion:version});});
      ui().toast(result && result.ok ? {tone:'success',text:result.approved ? 'Both named decisions are recorded. Continue to Interactive Prototype when ready.' : 'Your decision is recorded; the other named reviewer is still pending.'} : {tone:'warning',text:result && result.reason || 'Decision was not recorded.'});
    },
    'cases-continue-design': function (ctx) {
      if (!RM.currentCasesApproval(ctx.sys)) { ui().toast({ tone: 'warning', text: 'Approve and lock the test and UAT cases before the Interactive Prototype.' }); return; }
      window.location.href = ctx.nav.href('interactive-prototype', { sys: ctx.sys.id, view: 'prototype' });
    },
    'cases-retry': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); }
  };
  var forms = {
    'req-case-save': function (ctx, form, data) {
      var edit=caseUI.edit, v=RM.latestCaseVersion(ctx.sys); if(!edit||!v)return;
      var found=RM.caseItems({groups:edit.groups}).filter(function(x){return x.testId===edit.id;})[0];if(!found)return;
      found.preconditions=String(data.preconditions||'').trim();found.inputs=String(data.inputs||'').trim();found.expected=String(data.expected||'').trim();
      found.mandatory=data.mandatory===''?null:data.mandatory==='yes';found.applicability=String(data.applicability||'pending');found.applicabilityReason=String(data.applicabilityReason||'').trim();
      found.sourceRefs=[].map.call(form.querySelectorAll('[name=source]:checked'),function(x){return x.value;});
      found.testDataRefs=String(data.testDataRefs||'').split(',').map(function(x){return x.trim();}).filter(Boolean);
      found.uatRefs=[].map.call(form.querySelectorAll('[name=uatRef]:checked'),function(x){return x.value;});
      found.pending={ownerId:String(data.pendingOwner||'')||null,action:String(data.pendingAction||'').trim()};
      if((!found.preconditions||!found.inputs||!found.expected||found.mandatory===null||found.applicability==='pending'||found.applicability==='excluded'&&!found.applicabilityReason)&&(!found.pending.ownerId||!found.pending.action)){
        edit.error='Record the missing case decision, or name its owner and next action.';ctx.rerender();return;
      }
      var eligible=RM.sourceChoices(ctx.sys).filter(function(s){return s.eligible;}).map(function(s){return s.id;});
      if(found.sourceRefs.some(function(x){return eligible.indexOf(x)===-1;})){edit.error='A selected source is held or unavailable.';ctx.rerender();return;}
      var result=null;ctx.store.commit('Save case '+edit.id,function(st){result=RM.saveCaseVersion(st.systems[ctx.sys.id],edit.groups,ctx.user&&ctx.user.id,edit.baseNumber,edit.baseBasis,{reason:'Edited '+edit.id});});
      if(result&&result.ok){caseUI.edit=null;caseUI.version=null;ctx.rerender();ui().toast({tone:'success',text:'Saved as Case Set Version '+result.current.number+'.'});}
      else{edit.error=result&&result.reason||'The case was not saved.';ctx.rerender();}
    },
  };
  function onLeave() { caseUI.version = null; caseUI.edit = null; caseUI.refresh = null; if (caseDraftListener) { document.removeEventListener('input', syncCaseDraft, true); document.removeEventListener('change', syncCaseDraft, true); caseDraftListener = false; } }

  AIAE.testCasesView = {
    label: 'Test cases',
    title: function () { return 'Test and UAT cases'; },
    subtitle: casesSubtitle,
    status: function (ctx) { return RM.currentCasesApproval(ctx.sys) ? 'done' : 'current'; },
    render: renderCases, mount: mountCases,
    actions: actions, forms: forms, onLeave: onLeave
  };
})();
