/* AIAE Lead Nurturing — pages/requirements.js. Owner: package B3.
 * S15 "Check and approve your requirements": generation · document review · inline ambiguities and dependencies · in-document decision.
 * States: normal, sim=loading|empty|error, locked (shell), revising (requirements.revise running), revised (compare),
 * changes requested, approved (banner + Continue to data design + Reopen via editGuard), awaiting another approver, read-only viewer.
 * Views: review (stage 02). Test and UAT cases moved to the Data stage (pages/test-cases.js, flow stage 6).
 * Params: ?req=REQ-02 (highlight + data-tour="req-card"), ?sheet=request-changes (opens the request-changes sheet once).
 * Content and helpers: data/requirements.js (AIAE.requirementsModel). Styles: css/pages/requirements.css (p-requirements-*). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var RM = AIAE.requirementsModel;
  var GATE = 'requirements';

  /* page-load UI state (not persisted) */
  var ui$ = { editing: null, flash: null, sheetDone: false, scrolledTo: null, version: null, filter: 'all' };

  /* ------------------------------------------------------------ helpers */
  var demoRequirementReviews=Object.create(null),demoRequirementAnswers=Object.create(null);
  function demoKey(ctx) {return ctx.sys.id+':'+currentVersion(ctx);}
  function demoReviewed(ctx,it) {var reviews=demoRequirementReviews[demoKey(ctx)]||{};return AIAE.preview && Object.prototype.hasOwnProperty.call(reviews,it.id) ? reviews[it.id] : RM.isReviewed(it);}
  function reviewCounts(ctx) {var counts=RM.counts(ctx.sys);if(!AIAE.preview)return counts;var reviews=demoRequirementReviews[demoKey(ctx)]||{},answers=demoRequirementAnswers[demoKey(ctx)]||{};counts.reviewed=RM.active(ctx.sys).filter(function(it){return demoReviewed(ctx,it);}).length;counts.pending=counts.total-counts.reviewed;counts.open=(slice(ctx).questions||[]).filter(function(q){return q.status!=='answered'&&!answers[q.id];}).length;return counts;}
  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function content(ctx) { return AIAE.content(ctx.sys, 'requirements'); }
  function slice(ctx) { return RM.ensure(ctx.sys, content(ctx)); }
  function gate(ctx) { return (ctx.sys.gates && ctx.sys.gates[GATE]) || { status: 'not-ready' }; }
  function isApproved(ctx) { return gate(ctx).status === 'approved'; }
  function roles(ctx) { return AIAE.model.roleOf(ctx.user, ctx.sys.workspaceId) || []; }
  function viewerOnly(ctx) { var r = roles(ctx); return !r.length || (r.length === 1 && r[0] === 'viewer'); }
  function ownerName(ctx) { var id = AIAE.model.stageApprovers(ctx.sys, 'requirements').businessOwner; var p = AIAE.person(id); return p ? p.name : 'the Business Owner'; }
  function readOnlyReason(ctx) {
    if (viewerOnly(ctx)) return 'You can view this lead management system. ' + ownerName(ctx) + ' (Business Owner) makes changes.';
    if (gate(ctx).status === 'awaiting' && !AIAE.lifecycle.canApprove(ctx.sys, GATE, ctx.user).roleOk) return 'Waiting for approval. Ask the approver to send it back if something needs to change.';
    return null;
  }
  function reviseJob(ctx) { return AIAE.jobs.get(ctx.sys, 'requirements.revise'); }
  function revising(ctx) { return reviseJob(ctx).status === 'running'; }
  function generationJob(ctx) { return AIAE.jobs.get(ctx.sys, 'requirements.generate'); }
  function hasDraft(ctx) { return !!(ctx.sys.requirements && Array.isArray(ctx.sys.requirements.items)); }
  function currentVersion(ctx) { return slice(ctx).version || 1; }
  function selectedVersion(ctx) { var n = Number(ui$.version || currentVersion(ctx)); return (slice(ctx).versions || []).filter(function (v) { return v.number === n; })[0] || null; }
  function olderVersion(ctx) { return !!(ui$.version && Number(ui$.version) !== currentVersion(ctx)); }
  function currentBasis(ctx) { var v = RM.latestVersion && RM.latestVersion(ctx.sys); return !!(v && JSON.stringify(v.basis) === JSON.stringify(RM.inputBasis(ctx.sys))); }
  function approvalCurrent(ctx) { var r = slice(ctx); return !!(isApproved(ctx) && r.approvals && r.approvals[r.version] && currentBasis(ctx) && !RM.readiness(ctx.sys).length); }
  function mutationReady(ctx, captured) {
    if (AIAE.preview || viewerOnly(ctx)) { ui().toast({ tone:'warning', text:'Select the named owner to change requirements.' }); return false; }
    if (approvalCurrent(ctx)) { ui().toast({ tone:'warning', text:'Reopen the approved requirements before changing them.' }); return false; }
    if (olderVersion(ctx)) { ui().toast({ tone: 'warning', text: 'Select the current requirements version before making changes.' }); return false; }
    if (captured && RM.canSaveVersion && !RM.canSaveVersion(ctx.sys, captured.number, captured.basis)) { ui().toast({ tone: 'warning', text: 'Requirements or their approved inputs changed. Your draft is still visible; review the current version before saving.' }); return false; }
    return true;
  }
  function captureVersion(ctx) { return { number: currentVersion(ctx), basis: U.clone(RM.inputBasis(ctx.sys)) }; }
  function saveChange(ctx, label, reason, fn, captured) {
    if (!mutationReady(ctx, captured)) return false;
    var saved = false;
    ctx.store.commit(label, function (state) {
      var sys = state.systems[ctx.sys.id];
      if (!sys || (captured && !RM.canSaveVersion(sys, captured.number, captured.basis))) return;
      RM.ensureVersion(sys);
      fn(sys, RM.ensure(sys, AIAE.content(sys, 'requirements')));
      RM.saveVersion(sys, ctx.user && ctx.user.id, reason || label);
      RM.sync(sys); saved = true;
    });
    if (saved) ui$.version = null;
    else ui().toast({ tone: 'warning', text: 'The current requirements changed. Review the latest version before saving.' });
    return saved;
  }
  function generationPending(ctx) {
    var job = generationJob(ctx);
    if (job.status === 'running' || job.status === 'failed') return true;
    var current = AIAE.CHECKPOINTS.indexOf(ctx.sys.checkpoint);
    return current >= AIAE.CHECKPOINTS.indexOf('context.approved') && current < AIAE.CHECKPOINTS.indexOf('requirements.review') && job.status !== 'done';
  }
  function docCite(c) {
    if (!c) return null;
    if (c.kind) return c;
    if (c.docId && !AIAE.document(c.docId)) return { label: c.label, quote: c.quote };
    return c;
  }
  function cites(list) { return (list || []).map(function (c) { return ui().sourceChip(docCite(c)); }); }
  function flowTag(ctx, kind) {
    var f = RM.flowFor(ctx.sys, kind);
    if (f.n) return ui().tag({ kind: 'flow', n: Math.min(f.n, 6), label: f.label, title: 'Lead flow step ' + f.n + ': ' + f.label });
    return ui().tag({ label: f.label, icon: kind === 'audit' ? 'history' : 'workflow', title: kind === 'audit' ? 'Applies to every step of the lead flow' : f.label });
  }
  function statusChip(it) {
    if (it.status === 'reviewed') return ui().statusChip('reviewed');
    if (it.status === 'changed') return it.pendingReview ? ui().statusChip(it.revisedBy === 'ai' ? { label: 'Revised by AIAE', tone: 'ai', icon: 'sparkles' } : { label: 'Changed by you - needs review', tone: 'warning', icon: 'edit' }) : ui().statusChip({ label: 'Changed', tone: 'warning', icon: 'edit' });
    return ui().statusChip({ label: 'Drafted', tone: 'ai' });
  }
  function dotState(it) { return it.status === 'reviewed' || (it.status === 'changed' && !it.pendingReview) ? 'done' : (it.status === 'changed' ? 'changed' : 'draft'); }
  function targetOptions(ctx) {
    var c = content(ctx);
    var out = RM.active(ctx.sys).map(function (it) { return { value: it.id, label: it.id + ' · ' + it.title }; });
    if ((c.nonFunctional || []).length) out.push({ value: 'Non-functional requirements', label: 'Non-functional requirements' });
    if ((c.measures || []).length) out.push({ value: 'Success measures', label: 'Success measures' });
    if ((c.assumptions || []).length) out.push({ value: 'Assumptions', label: 'Assumptions' });
    return out;
  }
  function wordDiff(a, b) {
    var A = String(a || '').split(/(\s+)/).filter(function (x) { return x !== ''; });
    var B = String(b || '').split(/(\s+)/).filter(function (x) { return x !== ''; });
    if (A.length * B.length > 40000) return [{ t: 'del', v: a }, { t: 'ins', v: b }];
    var n = A.length, m = B.length, i, j;
    var L = [];
    for (i = 0; i <= n; i++) { L.push(new Array(m + 1).fill(0)); }
    for (i = n - 1; i >= 0; i--) for (j = m - 1; j >= 0; j--) L[i][j] = A[i] === B[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    var out = [];
    i = 0; j = 0;
    function push(t, v) { var last = out[out.length - 1]; if (last && last.t === t) last.v += v; else out.push({ t: t, v: v }); }
    while (i < n && j < m) {
      if (A[i] === B[j]) { push('same', A[i]); i++; j++; }
      else if (L[i + 1][j] >= L[i][j + 1]) { push('del', A[i]); i++; }
      else { push('ins', B[j]); j++; }
    }
    while (i < n) push('del', A[i++]);
    while (j < m) push('ins', B[j++]);
    return out;
  }
  function diffHtml(a, b) {
    return wordDiff(a, b).map(function (p) {
      if (p.t === 'del') return h`<del class="p-requirements-diff__del">${p.v}</del>`;
      if (p.t === 'ins') return h`<ins class="p-requirements-diff__ins">${p.v}</ins>`;
      return h`<span>${p.v}</span>`;
    });
  }
  function diffBlock(before, after) {
    var rows = [['Title', 'title'], ['Requirement', 'statement'], ['Acceptance check', 'acceptance']].filter(function (r) { return String(before[r[1]] || '') !== String(after[r[1]] || ''); });
    if (!rows.length) return h`<p class="p-requirements-diff__none">${icon('check', { size: 14 })}<span>No changes yet.</span></p>`;
    return h`<dl class="p-requirements-diff">${rows.map(function (r) { return h`<dt>${r[0]}</dt><dd>${diffHtml(before[r[1]], after[r[1]])}</dd>`; })}</dl>`;
  }

  function requirementQuestion(ctx, id) {
    var def = (content(ctx).questions || []).filter(function (q) { return q.affects === id; })[0] || null;
    if (!def) return null;
    var rec = ((ctx.sys.requirements && ctx.sys.requirements.questions) || []).filter(function (q) { return q.id === def.id; })[0] || null;
    return { definition: def, record: rec || { id: def.id, status: 'open' } };
  }

  function dependencyBlock(ctx, it) {
    var deps = it.dependencies || [];
    return h`<div class="p-requirements-req__dependencies">
      <span class="p-requirements-req__detail-label">${icon('git-branch', { size: 14 })}<span>Needs first</span></span>
      <div class="p-requirements-req__dependency-copy"><div>${deps.length ? deps.map(function (id) {
        var linked = RM.findItem(ctx.sys, id);
        return ui().reqChip(id, { title: linked ? linked.title : id, action: linked ? 'req-goto' : null, data: linked ? { req: id } : null });
      }) : h`<span class="u-subtle">No earlier requirement</span>`}</div><p>${it.dependencyNote || (deps.length ? (deps.length === 1 ? 'This requirement provides' : 'These requirements provide') + ' the data or rule needed before this one can run.' : 'This requirement can run without another requirement being completed first.')}</p></div>
    </div>`;
  }

  function businessReason(ctx, it) {
    var source = (content(ctx).items || []).filter(function (item) { return item.id === it.id; })[0] || {};
    var reasons = {
      capture: 'Creates one trusted lead record before routing, messaging or sales handoff begins.',
      match: 'Prevents the same person from being treated as separate leads in later steps.',
      consent: 'Prevents contact on a channel the lead has not approved and protects do-not-contact choices.',
      routing: 'Ensures each lead follows one relevant journey instead of receiving conflicting messages.',
      nurture: 'Controls when and how often the lead is contacted so the journey stays consistent and compliant.',
      priority: 'Makes lead priority explainable and gives sales a consistent definition of readiness.',
      handoff: 'Ensures sales receives ready leads with enough context to take the next action.',
      audit: 'Provides evidence of which rule and version produced every message, hold or handoff.'
    };
    return it.businessReason || source.businessReason || reasons[it.flowStage] || 'Defines a business rule that the system must apply consistently and that reviewers must be able to verify.';
  }

  function ambiguityBlock(ctx, it, opts) {
    var ambiguity = requirementQuestion(ctx, it.id);
    if (!ambiguity) return '';
    var def = ambiguity.definition, rec = ambiguity.record;
    var resolved = rec.status === 'answered';
    var impact = def.impact || ('This decision changes how ' + it.id + ' behaves. AIAE cannot treat the requirement as complete until the rule is confirmed.');
    return h`<div class="p-requirements-req__ambiguity" data-status="${resolved ? 'resolved' : 'open'}">
      <span class="p-requirements-req__ambiguity-icon" aria-hidden="true">${icon(resolved ? 'check-circle' : 'help-circle', { size: 16 })}</span>
      <div class="p-requirements-req__ambiguity-copy">
        <span class="p-requirements-req__detail-label">${resolved ? 'Decision confirmed' : 'Decision needed: the rule is unclear'}</span>
        <p class="p-requirements-req__ambiguity-question">${def.text}</p>
        ${resolved ? h`<p class="p-requirements-req__ambiguity-answer"><strong>Selected rule:</strong> ${rec.answerLabel}</p>` : ''}
        <p class="p-requirements-req__ambiguity-why"><strong>Why it is unclear:</strong> ${def.why || 'The approved sources do not define one clear rule.'}</p>
        <p class="p-requirements-req__ambiguity-impact"><strong>What this affects:</strong> ${impact}</p>
      </div>
      ${resolved || opts.readOnly || opts.approved ? '' : ui().button({ label: 'Make this decision', icon: 'chat', variant: 'tertiary', size: 'sm', action: 'req-resolve-ambiguity', data: { q: def.id, req: it.id } })}
    </div>`;
  }

  function generationView(ctx) {
    var job = generationJob(ctx);
    var hold = ctx.sys.requirementsGenerationHold;
    if (hold && !hasDraft(ctx)) return ui().errorState({ title:'Requirements need current inputs', body:(hold.reasons || []).join(' ') || 'The approved inputs changed during preparation. Your prior work is safe.', actions:[ui().button({label:'Review repository baseline',variant:'secondary',action:'open-repo-baseline'}),ui().button({label:'Retry from current inputs',variant:'primary',action:'req-retry-generation',disabled:!!RM.readiness(ctx.sys).length,disabledReason:RM.readiness(ctx.sys)[0]})] });
    var blockers=RM.readiness(ctx.sys);
    if (blockers.length) return ui().errorState({title:'Requirements are waiting for approved inputs',body:blockers.join(' '),actions:[ui().button({label:'Review repository baseline',variant:'secondary',action:'open-repo-baseline'}),ui().button({label:'Retry from current inputs',variant:'primary',action:'req-retry-generation',disabled:true,disabledReason:blockers[0]})]});
    if (job.status === 'failed') return ui().errorState({
      title: 'Requirements could not be prepared',
      body: job.error || 'Your approved Context Package is safe. Try preparing the requirements again.',
      actions: [ui().button({ label: 'Try again', icon: 'refresh', variant: 'primary', action: 'req-retry-generation' })]
    });
    var pct = Math.max(0, Math.min(100, Number(job.progress || 0)));
    return h`<section class="p-requirements-generation" aria-live="polite" aria-busy="true">
      <span class="p-requirements-generation__spinner" aria-hidden="true"></span>
      <div class="p-requirements-generation__copy">
        <h2 class="p-requirements-generation__title">Preparing requirements</h2>
        <p>${job.steps.length ? Math.min(job.stepIndex + 1, job.steps.length) + ' of ' + job.steps.length + ' steps' : 'Starting from the approved Context Package'}</p>
      </div>
      <strong class="p-requirements-generation__percent">${pct}%</strong>
    </section>`;
  }

  /* ------------------------------------------------------------ pieces */
  function itemReviewed(ctx, it) {
    if(AIAE.preview)return demoReviewed(ctx,it);
    var r = slice(ctx), version = selectedVersion(ctx);
    if (olderVersion(ctx)) return !!((r.reviewsByVersion || {})[version.number] || {})[it.id];
    var exact = (r.versions || []).length && !(r.versions[r.versions.length - 1] || {}).legacy;
    return RM.isReviewed(it) && (!exact || !!(it.review && it.review.version === r.version && it.review.by && it.review.at));
  }
  function decisionNeeded(ctx, it, questions) {
    return (content(ctx).questions || []).some(function (q) {
      return q.affects === it.id && !(questions || []).some(function (answer) { return answer.id === q.id && answer.status === 'answered' && answer.answerLabel && answer.at && AIAE.person(answer.by) && AIAE.person(answer.by).roles && AIAE.person(answer.by).roles[ctx.sys.workspaceId]; });
    });
  }
  function outline(ctx, items, questions) {
    function link(id, label, tag, state) {
      return h`<li><button type="button" class="p-requirements-outline__link" data-action="req-section-view" data-target="${id}">${tag ? h`<span class="p-requirements-outline__id">${tag}</span>` : ''}<span class="p-requirements-outline__label">${label}</span>${state ? h`<span class="p-requirements-dot" data-state="${state}" aria-label="${state === 'done' ? 'Reviewed' : state === 'warn' ? 'Decision needed' : 'Not reviewed'}"></span>` : ''}</button></li>`;
    }
    return h`<nav class="p-requirements-outline" aria-label="Requirements contents"><p class="p-requirements-outline__title">Contents</p><ol class="p-requirements-outline__list">
      ${link('p-req-sec-summary', 'Scope and outcomes')}
      ${items.map(function (it) { return link('p-req-' + it.id, it.title, it.id, decisionNeeded(ctx, it, questions) ? 'warn' : itemReviewed(ctx, it) ? 'done' : 'draft'); })}
      ${olderVersion(ctx) ? '' : h`${link('p-req-supporting', 'Supporting requirements')}${link('p-req-signoff', 'Approval G2')}`}
      </ol><div class="p-requirements-outline__legend"><span><span class="p-requirements-dot" data-state="done"></span>Reviewed</span><span><span class="p-requirements-dot" data-state="warn"></span>Decision needed</span><span><span class="p-requirements-dot" data-state="draft"></span>Not reviewed</span></div></nav>`;
  }
  function approvalPath(ctx, items, questions, n) {
    var open = items.filter(function (it) { return decisionNeeded(ctx, it, questions); });
    var approvers = Array.from(new Set(['businessOwner','techLead'].flatMap(function(role){return AIAE.model.approverIds(ctx.sys,role,'requirements');})));
    var signed = approvers.filter(function(id){return Object.values(gate(ctx).signoffs||{}).some(function(s){return s.by===id;});}).length;
    var steps = [
      { title: 'Review requirements', status: n.reviewed + ' of ' + n.total + ' reviewed', done: n.reviewed === n.total, target: 'p-req-sec-functional' },
      { title: 'Settle open decisions', status: open.length ? U.plural(open.length, 'decision') + ' still to make' : 'Every decision has a rule', done: !open.length, target: open.length ? 'p-req-' + open[0].id : 'p-req-sec-functional' },
      { title: 'Approve this version', status: signed + ' of ' + approvers.length + ' approvers signed', done: approvalCurrent(ctx), target: 'p-req-signoff' }
    ];
    var current = steps.findIndex(function (step) { return !step.done; });
    return h`<nav class="p-requirements-path" aria-label="Path to approval">${steps.map(function (step, i) { return h`<button type="button" data-action="req-section-view" data-target="${step.target}" data-state="${step.done ? 'done' : i === current ? 'current' : 'open'}"><span class="p-requirements-path__number">${step.done ? icon('check', { size: 16 }) : i + 1}</span><span><strong>${step.title}</strong><span>${step.status}</span></span></button>`; })}</nav>`;
  }
  function summaryCard(ctx) {
    var saved = olderVersion(ctx) ? selectedVersion(ctx) : RM.latestVersion(ctx.sys);
    var c = saved && saved.basis && saved.basis.context || {};
    var questions = c.questionnaire && c.questionnaire.questions || [];
    function answer(id) { var q = questions.filter(function (x) { return x.id === id; })[0]; return q && q.status === 'answered' && !q.unknown && q.answerLabel && q.answerLabel !== 'Not sure' ? q.answerLabel : 'Not recorded'; }
    var summary = (c.areas || []).filter(function (area) { return area.key === 'summary'; })[0];
    var facts = [
      {label:'Goal', value:answer('clarify-goal'), icon:'target', tone:'blue'},
      {label:'Lead sources', value:answer('clarify-sources'), icon:'funnel', tone:'teal'},
      {label:'Contact channels', value:answer('clarify-channels'), icon:'mail', tone:'violet'},
      {label:'Handoff', value:answer('clarify-handoff'), icon:'hand-off', tone:'green'}
    ];
    var docs = c.sources || [];
    var kindIcon = function (name) { return /\.(xlsx?|csv)$/i.test(name) ? 'file-sheet' : /\.pdf$/i.test(name) ? 'file-pdf' : 'file-text'; };
    var pill = c.packageNumber
      ? h`<span class="p-requirements-summary__pill" data-tone="ok">${icon('check-circle', { size: 14 })}<span>Context Package · Version ${c.packageNumber}</span></span>`
      : h`<span class="p-requirements-summary__pill" data-tone="warn">${icon('alert-triangle', { size: 14 })}<span>Approved Context source pending</span></span>`;
    return h`<details class="p-requirements-section p-requirements-summary-wrap" id="p-req-sec-summary" open>
      <summary class="p-requirements-summary-toggle"><span>Scope and outcomes</span>${icon('chevron-down', { size: 14 })}</summary>
      <div class="p-requirements-summary"><div class="p-requirements-summary__head"><div class="p-requirements-summary__title"><span class="p-requirements-summary__mark" aria-hidden="true">${icon('layers', { size: 18 })}</span><div><span class="p-requirements-summary__eyebrow">FROM THE APPROVED CONTEXT</span><h2 class="p-requirements-section__title" id="p-req-sec-summary-h">Scope</h2></div></div>${pill}</div>
      <p class="p-requirements-summary__body">${summary && summary.text || 'No approved Context summary was recorded for this requirements version.'}</p>
      <dl class="p-requirements-summary__facts">${facts.map(function (f) { return h`<div data-tone="${f.tone}"><span class="p-requirements-summary__ficon" aria-hidden="true">${icon(f.icon, { size: 16 })}</span><div><dt>${f.label}</dt><dd${f.value === 'Not recorded' ? U.raw(' class="is-empty"') : ''}>${f.value}</dd></div></div>`; })}</dl>
      <section class="p-requirements-summary__docs" aria-label="Approved source documents"><h3>${icon('file-text', { size: 15 })}<span>Approved source documents</span><em>${docs.length}</em></h3>
        ${docs.length ? h`<ul>${docs.map(function (source) { return h`<li>${source.docId ? ui().sourceChip({ label: source.name, docId: source.docId }) : h`<span class="p-requirements-summary__doc">${icon(kindIcon(source.name), { size: 13 })}<span>${source.name}</span></span>`}</li>`; })}</ul>` : h`<p class="p-requirements-summary__none">Not recorded</p>`}</section></div>
    </details>`;
  }
  /* Reference case proposals are separate from versioned, reviewed case evidence. */
  function linkedChecks(ctx, it) {
    var state=RM.casesState(ctx.sys), groups=RM.caseGroups(ctx.sys,{id:it.id,title:it.title});
    return h`<div class="p-requirements-req__linked"><span class="p-requirements-req__detail-label">Expected case proposals</span><p>${groups.length ? U.plural(groups.length,'draft scenario') + ' linked to this rule' : 'No draft scenario linked yet'}. ${state.current ? 'Current case input: Requirements Version '+state.inputVersion+'.' : 'Case evidence is not current for this requirements version.'}</p></div>`;
  }
  function ownerChoices(ctx) {
    return Object.keys(AIAE.registry.people || {}).map(function (id) { return AIAE.registry.people[id]; }).filter(function (p) { return p.roles && p.roles[ctx.sys.workspaceId]; });
  }
  function evidenceEditor(ctx, it, ro) {
    var sources = RM.sourceChoices(ctx.sys), people = ownerChoices(ctx), refs = it.sourceRefs || [], pending = it.pending || {};
    if (ro) return h`<p class="p-requirements-evidence-note">Owner: ${(AIAE.person(it.ownerId) || {}).name || 'Not recorded'} · Recorded source links: ${refs.length ? refs.map(function (id) { var s = sources.filter(function (x) { return x.id === id; })[0]; return s ? s.name : id + ' (unavailable)'; }).join(', ') : 'Not recorded'}</p>`;
    return h`<details class="p-requirements-evidence"><summary>Owner and source evidence · ${(AIAE.person(it.ownerId) || {}).name || 'Not recorded'} · ${refs.length ? U.plural(refs.length,'source') : 'No source linked'}</summary>
      <form data-form="req-evidence" data-req="${it.id}" data-base-number="${currentVersion(ctx)}" data-base-basis="${JSON.stringify(RM.inputBasis(ctx.sys))}" class="p-requirements-evidence__form">
        <label>Requirement owner<select class="c-select" name="owner"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw(it.ownerId === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select></label>
        <fieldset><legend>Actual approved source records</legend>${sources.length ? sources.map(function (s) { return h`<label class="p-requirements-evidence__check"><input type="checkbox" name="source" value="${s.id}"${raw(refs.indexOf(s.id) !== -1 ? ' checked' : '')}><span>${s.name} · ${s.version || 'version not recorded'} · ${s.eligible ? 'permitted' : 'held or permission not recorded'}</span></label>`; }) : h`<p>No approved source records are available.</p>`}</fieldset>
        <label>Pending input owner<select class="c-select" name="pendingOwner"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw(pending.ownerId === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select></label>
        ${ui().input({ name:'pendingAction', label:'Next action if source or owner is missing', value:pending.action || '' })}
        ${ui().button({ label:'Save owner and evidence', variant:'secondary', size:'sm', type:'submit' })}
      </form>
    </details>`;
  }
  function reqCard(ctx, it, opts) {
    if(AIAE.preview && Object.prototype.hasOwnProperty.call(demoRequirementReviews[demoKey(ctx)]||{},it.id))it=Object.assign({},it,{status:demoReviewed(ctx,it)?'reviewed':'drafted',pendingReview:false});
    var ro = opts.readOnly;
    var approved = opts.approved;
    var editing = ui$.editing && ui$.editing.id === it.id;
    var tourHere = opts.tourId === it.id;
    var flowKey = it.flowStage;
    var reviewed = demoReviewed(ctx,it);
    var acts = [];
    if (!editing) {
      if (!ro && !approved) {
        if (!reviewed) acts.push(ui().button({ label: 'Looks right', icon: 'check', variant: 'secondary', size: 'sm', action: 'req-review', data: { req: it.id } }));
        else if (reviewed) acts.push(h`<span class="p-requirements-req__done">${icon('check-circle', { size: 16 })}<span>${it.status === 'changed' ? 'Changed by you' : 'Reviewed'}</span></span>`, ui().button({ label: 'Undo', variant: 'tertiary', size: 'sm', action: 'req-unreview', data: { req: it.id } }));
      }
      if (it.revisedFrom) acts.push(ui().button({ label: it.revisedBy === 'ai' ? 'Revised: compare' : 'Compare', icon: 'arrow-right-left', variant: it.pendingReview ? 'secondary' : 'tertiary', size: 'sm', action: 'req-compare', data: { req: it.id }, className: it.pendingReview ? 'p-requirements-btn-ai' : '' }));
      if (ro) acts.push(ui().button({ label: 'Suggest a change', icon: 'edit', variant: 'tertiary', size: 'sm', disabled: true, disabledReason: ro }));
      else acts.push(ui().button({ label: 'Suggest a change', icon: 'edit', variant: 'tertiary', size: 'sm', action: 'req-edit', data: { req: it.id } }));
    }
    var menu = !ro && !approved && !editing ? h`<button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm p-requirements-req__more" data-action="req-menu" data-req="${it.id}" aria-haspopup="menu" aria-label="More actions for ${it.id}" title="More actions">${icon('more-horizontal')}</button>` : '';
    var notes = (it.notes || []).map(function (n) {
      return h`<p class="p-requirements-req__note">${icon('message', { size: 14 })}<span>From your answer: <strong>${n.text}</strong></span></p>`;
    });
    var revised = it.pendingReview && it.revisionNote ? h`<p class="p-requirements-req__revnote">${icon('sparkles', { size: 14 })}<span>${it.revisionNote}</span></p>` : '';
    var body = editing ? editor(ctx, it) : h`
      <dl class="p-requirements-req__attributes"><div><dt>Type</dt><dd>${it.type || 'Functional'}</dd></div><div><dt>Priority</dt><dd>${it.priority || 'Must'}</dd></div><div><dt>Exclusions</dt><dd>${(it.exclusions || []).length ? it.exclusions.join('; ') : 'None recorded'}</dd></div></dl>
      <div class="p-requirements-req__rule"><span class="p-requirements-req__detail-label">Business rule</span><p class="p-requirements-req__statement">${it.statement}</p></div>
      <div class="p-requirements-req__reason"><span class="p-requirements-req__detail-label">Why it matters</span><p>${businessReason(ctx, it)}</p></div>
      <div class="p-requirements-req__check"><span class="p-requirements-req__checkicon" aria-hidden="true">${icon('check-square', { size: 16 })}</span><div><span class="p-requirements-req__checklabel">How this will be verified</span><p>${it.acceptance}</p></div></div>
      ${opts.historical ? h`<p class="u-subtle">Open the current version for the latest case status.</p>` : linkedChecks(ctx, it)}
      ${dependencyBlock(ctx, it)}
      ${opts.historical ? '' : ambiguityBlock(ctx, it, opts)}
      ${revised}${notes}${evidenceEditor(ctx, it, ro || approved)}`;
    return h`<article class="${'p-requirements-req' + (ui$.flash === it.id ? ' is-flash' : '') + (editing ? ' is-editing' : '') + (opts.highlight === it.id ? ' is-target' : '')}" id="p-req-${it.id}" data-req="${it.id}" data-status="${dotState(it)}"${raw(tourHere ? ' data-tour="req-card"' : '')} aria-labelledby="p-req-${it.id}-t">
      <header class="p-requirements-req__head">
        <span class="p-requirements-req__id">${it.id}</span>
        <h3 class="p-requirements-req__title" id="p-req-${it.id}-t">${it.title}</h3>
        <span class="p-requirements-req__status">${statusChip(it)}</span>
        ${menu}
      </header>
      ${body}
      <div class="p-requirements-req__meta">${cites(it.cites)}${it.origin === 'copy' ? ui().tag({ label: 'Copy', tone: 'outline' }) : ''}${it.origin === 'user' ? ui().tag({ label: 'Added by you', tone: 'outline' }) : ''}</div>
      ${acts.length ? h`<footer class="p-requirements-req__foot">${acts}</footer>` : ''}
    </article>`;
  }
  function editor(ctx, it) {
    var e = ui$.editing;
    var before = it.revisedFrom && it.revisedBy !== 'ai' ? it.revisedFrom : RM.snapshot(it);
    return h`<form class="p-requirements-editor" data-form="req-save" data-req="${it.id}" novalidate>
      ${e.rewritten ? ui().banner({ tone: 'ai', title: 'Local rewrite preview', body: 'A reference wording or simple local rewrite is shown. Check the meaning before you save.' }) : ''}
      ${ui().input({ name: 'title', label: 'Title', value: e.title, id: 'p-req-edit-title', data: { edit: 'title' } })}
      ${ui().textarea({ name: 'statement', label: 'Requirement', value: e.statement, rows: 3, id: 'p-req-edit-statement', data: { edit: 'statement' } })}
      ${ui().textarea({ name: 'acceptance', label: 'Acceptance check', value: e.acceptance, rows: 2, id: 'p-req-edit-acceptance', help: 'Something a tester can prove with sample leads.', data: { edit: 'acceptance' } })}
      <div class="p-requirements-editor__preview" aria-live="polite">
        <span class="p-requirements-editor__plabel">${icon('arrow-right-left', { size: 14 })}<span>Before and after</span></span>
        <div class="p-requirements-editor__diff" data-diff-for="${it.id}">${diffBlock(before, { title: e.title, statement: e.statement, acceptance: e.acceptance })}</div>
      </div>
      <div class="p-requirements-editor__actions">
        ${ui().button({ label: 'Ask AIAE to rewrite', icon: 'sparkles', variant: 'secondary', size: 'sm', action: 'req-rewrite', data: { req: it.id }, className: 'p-requirements-btn-ai' })}
        <span class="p-requirements-editor__spacer"></span>
        ${ui().button({ label: 'Cancel', variant: 'tertiary', size: 'sm', action: 'req-cancel' })}
        ${ui().button({ label: 'Save change', icon: 'check', variant: 'primary', size: 'sm', type: 'submit' })}
      </div>
    </form>`;
  }
  function supportingDetails(x, kind) {
    var rows = kind === 'nfr'
      ? [['How verified', x.verification], ['Status', x.status]]
      : (kind === 'measure'
        ? [['Target', x.target], ['Calculation', x.calculation]]
        : [['Impact if wrong', x.impact], ['Confirmed by', x.confirmedBy]]);
    rows = rows.filter(function (row) { return !!row[1]; });
    if (!rows.length) return '';
    return h`<dl class="p-requirements-list__details">${rows.map(function (row) {
      return h`<div><dt>${row[0]}</dt><dd>${row[1]}</dd></div>`;
    })}</dl>`;
  }
  function listSection(id, title, items, kind, opts) {
    if (!items || !items.length) return '';
    var description = kind === 'nfr'
      ? 'How the system must operate, with a clear check for each requirement.'
      : (kind === 'measure'
        ? 'How the pilot result will be measured and what success means.'
        : 'Working assumptions that must be confirmed before the affected work is finalized.');
    return h`<section class="p-requirements-section" id="${id}" aria-labelledby="${id}-h">
      <div class="p-requirements-section__head">
        <div><h2 class="p-requirements-section__title" id="${id}-h">${title}<span class="p-requirements-section__count">${items.length}</span></h2><p class="p-requirements-section__intro">${description}</p></div>
        ${opts.readOnly ? '' : ui().button({ label: 'Suggest a change', icon: 'edit', variant: 'tertiary', size: 'sm', action: 'req-section-change', data: { section: title } })}
      </div>
      <ul class="p-requirements-list">${items.map(function (x) {
        return h`<li class="p-requirements-list__item" data-kind="${kind}"><span class="p-requirements-list__icon" data-kind="${kind}" aria-hidden="true">${icon(kind === 'assumption' ? 'alert-triangle' : (kind === 'measure' ? 'target' : 'shield-check'), { size: 16 })}</span><div class="p-requirements-list__text"><div class="p-requirements-list__heading"><span class="p-requirements-list__id">${x.id}</span><span class="p-requirements-list__title">${x.title}</span></div><span class="p-requirements-list__body">${x.text}</span>${supportingDetails(x, kind)}</div></li>`;
      })}</ul>
    </section>`;
  }
  function questionsPanel(ctx, ro) {
    var c = content(ctx);
    var r = slice(ctx);
    var qs = (r.questions || []).map(function(q){var answer=AIAE.preview&&(demoRequirementAnswers[demoKey(ctx)]||{})[q.id];return answer ? Object.assign({},q,{status:'answered',answer:answer,answerLabel:answer}) : q;});
    var open = qs.filter(function (q) { return q.status !== 'answered'; });
    var total = qs.length;
    var resolved = qs.filter(function (q) { return q.status === 'answered'; }).length;
    var current = open[0];
    var head = h`<div class="p-requirements-qpanel__head"><h2 class="p-requirements-rail__title">${icon('help-circle', { size: 16 })}<span>Open questions</span></h2>${total ? h`<span class="p-requirements-qpanel__count">${resolved} of ${total} resolved</span>` : ''}</div>`;
    var body;
    if (!total) body = h`<p class="p-requirements-rail__empty">AIAE has no open questions about these requirements.</p>`;
    else if (current) {
      var qc = RM.questionContent(c, current.id) || {};
      var idx = qs.indexOf(current) + 1;
      var item = RM.findItem(ctx.sys, qc.affects);
      var dots = qs.map(function (q, i) { return h`<span data-s="${q.status !== 'open' ? 'done' : (q === current ? 'current' : 'todo')}"${raw(i < 0 ? '' : '')}></span>`; });
      body = h`<div class="p-requirements-q" data-question="${current.id}">
        <div class="p-requirements-q__meta"><span>Question ${idx} of ${total}</span><span class="c-qdots" aria-hidden="true">${dots}</span></div>
        <p class="p-requirements-q__text" id="p-req-q-${current.id}">${qc.text}</p>
        ${qc.why ? h`<p class="p-requirements-q__why">${qc.why}</p>` : ''}
        <div class="p-requirements-q__affects"><span>Affects</span>${item ? ui().reqChip(item.id, { title: item.title, action: 'req-goto-view', data: { req: item.id } }) : ''}${cites(qc.cites)}</div>
        ${ro ? h`<p class="p-requirements-rail__empty">${ro}</p>` : h`
          <div class="p-requirements-q__replies" role="group" aria-labelledby="p-req-q-${current.id}">${(qc.options || []).map(function (o) {
            return h`<button type="button" class="p-requirements-reply" data-action="req-answer" data-q="${current.id}" data-value="${o.value}">${o.label}</button>`;
          })}</div>
          <form class="p-requirements-q__own" data-form="req-answer-text" data-q="${current.id}" novalidate>
            <label class="sr-only" for="p-req-own-${current.id}">Type your own answer</label>
            <input class="c-input" id="p-req-own-${current.id}" name="answer" type="text" placeholder="Or type your own answer" autocomplete="off">
            <button type="submit" class="c-btn c-btn--secondary c-btn--icon c-btn--sm" aria-label="Send answer" title="Send answer">${icon('send')}</button>
          </form>
          <div class="p-requirements-q__foot">${ui().button({ label: 'Skip for now', variant: 'tertiary', size: 'sm', action: 'req-skip', data: { q: current.id } })}</div>`}
      </div>`;
    } else {
      body = h`<div class="p-requirements-q is-done"><p class="p-requirements-q__done">${icon('check-circle', { size: 16 })}<span>All questions resolved. AIAE updated the requirements they affect.</span></p></div>`;
    }
    var answered = qs.filter(function (q) { return q.status === 'answered' || q.status === 'skipped'; });
    var list = answered.length ? h`<ul class="p-requirements-answers">${answered.map(function (q) {
      var qc = RM.questionContent(c, q.id) || {};
      return h`<li class="p-requirements-answers__item"><span class="p-requirements-answers__q">${qc.text}</span><span class="p-requirements-answers__a">${q.status === 'skipped' ? h`<span class="u-subtle">Skipped for now</span>` : h`${icon('check', { size: 14 })}<span>${q.answerLabel}</span>`}${qc.affects ? ui().reqChip(qc.affects, { action: 'req-goto-view', data: { req: qc.affects } }) : ''}</span>${ro || isApproved(ctx) ? '' : ui().linkButton({ label: q.status === 'skipped' ? 'Answer now' : 'Change', action: 'req-q-reopen', data: { q: q.id }, muted: true })}</li>`;
    })}</ul>` : '';
    return h`<section class="p-requirements-qpanel" data-tour="open-questions" aria-label="Open questions">${head}${body}${list}</section>`;
  }
  function banners(ctx) {
    var g = gate(ctx);
    var r = slice(ctx);
    var job = reviseJob(ctx);
    var out = [];
    if (ctx.sys.requirementsRevisionHold) out.push(ui().banner({ tone:'warning', title:'Revision is held', body:(ctx.sys.requirementsRevisionHold.reasons || []).join(' ') || 'Approved inputs changed. Review the current basis before revising.' }));
    if (approvalCurrent(ctx)) {
      var signoffs = Object.keys(g.signoffs || {}).map(function (role) {
        var s = g.signoffs[role];
        return AIAE.model.roleLabel(role) + ': ' + AIAE.model.personName(s.by);
      });
      out.push(ui().banner({
        tone: 'success', className: 'p-requirements-banner',
        title: 'Approved by ' + (signoffs.join(' · ') || AIAE.model.personName(g.approvedBy)) + ' · Version ' + (g.version || 1) + ' · ' + U.fmtDate(g.approvedAt, ctx.sys.market),
        body: 'These exact requirements were approved. Confirm the data sources next.',
        actions: [ui().button({ label: 'Continue to data sources', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('data', { sys: ctx.sys.id, view: 'sources' }) })]
      }));
    }
    if (job.status === 'running') {
      out.push(h`<div class="p-requirements-revising">${ui().agentCard({ job: job, jobKey: 'requirements.revise', agent: 'discovery', title: 'AIAE is revising your requirements', description: 'From your change request. Your other requirements stay as they are.', cancelAction: 'cancel-job' })}</div>`);
    } else if (job.status === 'failed' && g.status === 'changes-requested') {
      out.push(ui().banner({ tone: 'danger', title: 'The revision stopped before it finished', body: job.error || 'Nothing was changed. Run it again to get the revised draft.', actions: [ui().button({ label: 'Try again', icon: 'refresh', variant: 'secondary', action: 'retry-job', data: { job: 'requirements.revise' } })] }));
    } else if (g.status === 'changes-requested') {
      out.push(ui().banner({ tone: 'warning', title: 'Changes requested', body: 'AIAE will prepare a revised draft. Run the revision to see it here.', actions: [ui().button({ label: 'Revise now', icon: 'sparkles', variant: 'secondary', action: 'start-job', data: { job: 'requirements.revise' } })] }));
    } else if (r.revision && RM.active(ctx.sys).some(function (it) { return it.pendingReview; }) && g.status !== 'approved') {
      var ids = RM.active(ctx.sys).filter(function (it) { return it.pendingReview; }).map(function (it) { return it.id; });
      out.push(ui().banner({
        tone: 'ai', title: 'AIAE revised ' + ids.join(', ') + ' from your change request',
        body: 'Compare what changed, then mark ' + (ids.length > 1 ? 'each one' : 'it') + ' “Looks right”. Nothing else was touched.',
        actions: [ui().button({ label: 'Compare ' + ids[0], icon: 'arrow-right-left', variant: 'secondary', action: 'req-compare', data: { req: ids[0] } })]
      }));
    }
    return out;
  }
  /* ------------------------------------------------- repository baseline (v2.2 01c)
   * Requirements stay locked until the Repository Owner and Technical Lead verify the baseline:
   * reachable repository, development branch, main protection (read-only claim) and component owners. */
  function baselinePending(ctx) {
    var g = ctx.sys.gates || {};
    return !!(g.context && g.context.status === 'approved' && !ui().baselineVerified(ctx.sys));
  }
  function baselinePanel(ctx) {
    return h`<section class="p-requirements-baseline" data-tour="repo-baseline" aria-labelledby="p-req-baseline-h">
      <div class="p-requirements-baseline__card">
        <h2 class="p-requirements-baseline__title" id="p-req-baseline-h">Repository baseline needs review</h2>
        <p>Requirements use the current approved Context Package and verified repository baseline. Review the recorded evidence and named decisions before preparing a draft.</p>
        ${ui().button({ label: 'Review repository baseline', variant: 'primary', icon: 'git-branch', action: 'open-repo-baseline' })}
      </div>
    </section>`;
  }

  function gateBar(ctx, inline) {
    if (AIAE.preview) {
      var counts=reviewCounts(ctx), people=AIAE.model.stageApprovers(ctx.sys, 'requirements');
      return ui().signoffGate(ctx,{id:'p-req-signoff',tour:'decision-bar',code:'G2',title:'Approve requirements',approvedTitle:'Requirements approved',intro:'The assigned approver reviews this exact version. If additional approvers are assigned, every named person must approve before Sources and mapping open.',version:currentVersion(ctx),covers:[counts.total+' requirements, each with the check that proves it',counts.open ? counts.open+' decisions still to make' : 'Every open decision has a rule','The scope baseline: what is in, what is out, what it depends on'],checks:[{met:counts.reviewed===counts.total,label:counts.reviewed+' of '+counts.total+' requirements reviewed'},{met:counts.open===0,label:counts.open ? counts.open+' decisions still to make':'Every open decision has a rule'}],signers:[{id:'businessOwner',role:'Business Owner',personId:people.businessOwner,note:'Owns the scope and outcomes'},{id:'techLead',role:'Technical Owner',personId:people.techLead,note:'Owns what can be built and tested'}],requestHint:'Not right yet? Ask for changes. AIAE revises the requirements and all assigned approvers approve the new version.',continueHref:ctx.nav.href('data',{sys:ctx.sys.id,view:'sources'}),continueLabel:'Continue to Sources and mapping',confirmDescription:'You are agreeing that the requirements and the check for each are right. After all assigned approvers approve, any change needs a new version.'});
    }
    var r = slice(ctx), v = currentVersion(ctx), g = gate(ctx), cap = AIAE.lifecycle.canApprove(ctx.sys,GATE,ctx.user && ctx.user.id), reasons = RM.approvalState(ctx.sys, null, null).reasons.concat(cap.reasons || []);
    var complete = approvalCurrent(ctx), history = r.approvals && r.approvals[v];
    var assigned = AIAE.model.stageApprovers(ctx.sys, 'requirements'), names = { businessOwner: 'Business Owner', techLead: 'Technical Lead' };
    var roles = ['businessOwner','techLead'].filter(function(role,i,list){return list.findIndex(function(r){return assigned[r]===assigned[role];})===i;}).map(function (role) {
      var id = Array.isArray(assigned[role]) ? assigned[role][0] : assigned[role];
      var p = id && AIAE.person(id), signed = g.signoffs && g.signoffs[role];
      var mine = !AIAE.preview && ctx.user && ctx.user.id === id;
      var state = RM.approvalState(ctx.sys, ctx.user && ctx.user.id, role);
      var initials = p ? p.name.split(/\s+/).map(function (w) { return w.charAt(0); }).slice(0, 2).join('').toUpperCase() : '?';
      return h`<div class="p-requirements-role" data-signed="${signed ? 'yes' : 'no'}"><span class="p-requirements-role__avatar" aria-hidden="true">${initials}</span><div><strong>${names[role]}</strong><span>${p ? p.name : 'Not assigned'}${signed ? ' - signed by ' + (AIAE.person(signed.by) || {}).name : ''}</span></div>${signed ? ui().statusChip({ label:'Signed', tone:'success', icon:'check' }) : ui().button({ label:'Sign as ' + names[role], variant:'secondary', size:'sm', action:'req-sign', data:{ role:role, version:v }, disabled:!mine || !state.ok || !cap.ready || olderVersion(ctx), disabledReason:mine ? (state.reasons[0] || (cap.reasons || [])[0] || null) : 'Select the named reviewer' })}</div>`;
    });
    var title = complete ? 'Requirements approved' : 'Approve requirements · Version ' + v;
    /* The raw reason list repeats itself; show it as a short checklist grouped by what the reviewer must do. */
    var uniq = reasons.filter(function (x, i, list) { return list.indexOf(x) === i; });
    var toReview = uniq.filter(function (x) { return /^REQ-\d+ needs review/.test(x); }).map(function (x) { return /^(REQ-\d+)/.exec(x)[1]; });
    var toAnswer = uniq.filter(function (x) { return /^Required decision/.test(x); }).map(function (x) { return (/^Required decision (\S+)/.exec(x) || [])[1] || 'Decision'; });
    var other = uniq.filter(function (x) { return !/^REQ-\d+ needs review/.test(x) && !/^Required decision/.test(x); });
    var counts = RM.counts(ctx.sys), total = counts.total || toReview.length, reviewed = Math.max(0, total - toReview.length);
    var chip = function (label, ic) { return h`<span class="p-requirements-todo__chip">${icon(ic, { size: 12 })}<span>${label}</span></span>`; };
    var todo = !complete && uniq.length ? h`<div class="p-requirements-todo" data-tour="decision-checklist"><div class="p-requirements-todo__head"><div><strong>Before the reviewers can sign</strong><span>${U.plural(toReview.length + toAnswer.length + other.length, 'step')} remain</span></div>${toReview.length || reviewed ? h`<div class="p-requirements-todo__progress" role="img" aria-label="${reviewed} of ${total} requirements reviewed"><span style="--n:${total ? Math.round(reviewed / total * 100) : 0}"></span><em>${reviewed} of ${total} reviewed</em></div>` : ''}</div>
      <div class="p-requirements-todo__grid">
        ${toReview.length ? h`<section data-kind="review"><h3>${icon('list-check', { size: 16 })}<span>Review each requirement</span></h3><div class="p-requirements-todo__chips">${toReview.map(function (id) { return chip(id, 'circle-dashed'); })}</div></section>` : ''}
        ${toAnswer.length ? h`<section data-kind="decision"><h3>${icon('help-circle', { size: 16 })}<span>Record the required decisions</span></h3><div class="p-requirements-todo__chips">${toAnswer.map(function (id) { return chip(id + ' · needs an answer', 'chat'); })}</div></section>` : ''}
        ${other.length ? h`<section data-kind="other"><h3>${icon('alert-triangle', { size: 16 })}<span>Also needed</span></h3><ul>${other.map(function (x) { return h`<li>${x}</li>`; })}</ul></section>` : ''}
      </div></div>` : '';
    return h`<section id="p-req-signoff" class="p-requirements-approval p-requirements-decision" data-tour="decision-bar" aria-label="Requirements decision">
      <div class="p-requirements-decision__head"><div><h2>${title}</h2><p>Business Owner and Technical Lead each decide on the exact current requirements version and approved inputs.</p></div>${complete ? ui().statusChip({ label:'Approved', tone:'success', icon:'check-circle' }) : ui().statusChip({ label:'Draft', tone:'warning' })}</div>
      <div class="p-requirements-approval-covers"><h3>What you are approving</h3><ul><li>${counts.total} requirements, each with its acceptance check.</li><li>${toAnswer.length ? U.plural(toAnswer.length, 'decision') + ' still need a recorded answer before sign-off.' : 'Every required decision has a recorded rule.'}</li><li>The scope and source baseline recorded for this version.</li></ul></div>
      ${todo}
      <div class="p-requirements-decision__roles">${roles}</div>
      <div class="p-requirements-decision__actions">${complete ? ui().button({ label:'Continue to data sources', variant:'primary', iconRight:'arrow-right', href:ctx.nav.href('data',{sys:ctx.sys.id,view:'sources'}) }) : h`${ui().button({ label:'Request review', variant:'secondary', action:'req-request-review', disabled:!!reasons.length || !!(g.requestedAt && g.status === 'awaiting') || olderVersion(ctx), disabledReason:reasons[0] || null })}${ui().button({ label:'Correct requirements', variant:'tertiary', action:'req-correction' })}${reasons.length ? h`<span class="p-requirements-decision__hint">Request review unlocks when every step above is done.</span>` : ''}`}</div>
      ${history && history.signoffs ? h`<p class="u-subtle">Approval recorded for Version ${v}.</p>` : ''}
    </section>`;
  }

  function traceability(ctx) {
    var locked = RM.casesLocked(ctx.sys), caseState = RM.casesState(ctx.sys), current = !!(caseState && caseState.current && caseState.inputVersion === currentVersion(ctx));
    return h`<details class="p-requirements-support p-requirements-trace" data-tour="requirements-traceability"><summary><span>End-to-end traceability</span><span class="u-subtle">Requirement → source → test cases → approval</span>${icon('chevron-down', { size: 14 })}</summary>
      <div class="p-requirements-trace__scroll"><table><thead><tr><th>Requirement</th><th>Source evidence</th><th>Test coverage</th><th>State</th></tr></thead><tbody>${RM.active(ctx.sys).map(function (it) {
        var groups = RM.caseGroups(ctx.sys, { id: it.id, title: it.title });
        var cases = groups.length * RM.CASE_TYPES.length;
        return h`<tr><td>${ui().reqChip(it.id)} ${it.title}</td><td>${(it.sourceRefs || []).length ? (it.sourceRefs || []).map(function (id) { var s=RM.sourceChoices(ctx.sys).filter(function (x) { return x.id===id; })[0]; return s ? s.name : id; }).join('; ') : 'Not recorded · reference citations below'}</td><td>${U.plural(groups.length, 'draft scenario')} · ${U.plural(cases, 'draft case')}</td><td>${!current ? ui().statusChip({ label: 'Out of date', tone: 'warning' }) : locked ? ui().statusChip({ label: 'Cases locked', tone: 'success', icon: 'lock' }) : ui().statusChip({ label: 'Draft coverage', tone: 'ai' })}</td></tr>`;
      })}</tbody></table></div></details>`;
  }

  function changeRoutes(ctx) {
    return h`<section class="p-requirements-change-routes" aria-label="Change routes"><div><strong>Need a change?</strong><span>Correct a requirement here. If the business scope changed, return to Context so dependent approvals are recalculated.</span></div><div>${ui().button({ label: 'Correct requirements', variant: 'secondary', size: 'sm', icon: 'edit', action: 'req-correction' })}${ui().button({ label: 'Change business scope', variant: 'tertiary', size: 'sm', icon: 'layers', action: 'req-scope-change' })}</div></section>`;
  }

  /* ------------------------------------------------------------ views */
  /* An approved improvement returns here as a new requirement, linked to the monitoring suggestion it came from. */
  function monitoringRequirements(ctx) {
    var CK = AIAE.changeKit, list = CK && CK.linkedRequirements ? CK.linkedRequirements(ctx.sys) : [];
    if (!list.length) return '';
    var M = AIAE.monitoring;
    return h`<section class="p-requirements-fromrec" aria-labelledby="p-req-fromrec-h" data-tour="req-from-monitoring">
      <div class="p-requirements-section__head"><div><h2 class="p-requirements-section__title" id="p-req-fromrec-h">Requirements from approved change requests<span class="p-requirements-section__count">${list.length}</span></h2>
        <p class="p-requirements-section__meta">These records have approved change requests. Their recorded origin and status appear below; review each changed version again.</p></div></div>
      ${list.map(function (x) {
        var q = x.requirement, c = x.change, rec = ((AIAE.content(ctx.sys, 'monitor') || {}).suggestions || []).filter(function (r) { return r.id === (q.origin && q.origin.rec); })[0];
        var signal = rec && M ? M.signalOf(rec) : null, done = q.status === 'approved';
        return h`<article class="p-requirements-req p-requirements-req--linked" data-req="${q.id}" data-from="${(q.origin && q.origin.rec) || 'request'}">
          <header class="p-requirements-req__head"><span class="p-requirements-req__id">${ui().reqChip(q.id)}</span><h3 class="p-requirements-req__title">${q.title}</h3>${done ? ui().statusChip('approved') : ui().statusChip({ label: 'Proposed', tone: 'ai' })}</header>
          <div class="p-requirements-req__rule"><span class="p-requirements-req__detail-label">Business rule</span><p class="p-requirements-req__statement">${q.statement}</p></div>
          <div class="p-requirements-req__check"><div><span class="p-requirements-req__checklabel">How this will be verified</span><p>${q.acceptance}</p></div></div>
          <p class="p-requirements-req__origin">${ui().tag({ kind: 'ai', label: q.origin && q.origin.rec ? 'From ' + q.origin.rec : 'From a request' })}${signal ? ui().tag({ label: signal.label, icon: signal.icon }) : ''}${(q.affects || []).map(function (r) { return h`<span class="p-requirements-req__affects">Affects ${ui().reqChip(r)}</span>`; })}<span class="u-subtle">Change ${c.id} · Version ${c.workingVersion}</span></p>
          ${q.origin && q.origin.evidence ? h`<p class="u-subtle">Evidence: ${q.origin.evidence}</p>` : ''}
          <div class="p-requirements-req__actions">${ui().button({ label: done ? 'Open the change' : 'Agree the scope with AIAE', variant: done ? 'secondary' : 'primary', iconRight: 'arrow-right', href: ctx.nav.href('change', { sys: ctx.sys.id, change: c.id, view: 'scope', ask: done ? null : '1' }) })}</div>
        </article>`;
      })}
    </section>`;
  }
  function versionBar(ctx) {
    var r = slice(ctx), versions = r.versions || [], selected = selectedVersion(ctx);
    var number = olderVersion(ctx) && selected ? selected.number : r.version;
    var old = olderVersion(ctx);
    return h`<section class="p-requirements-version" aria-label="Requirements versions">
      <div><strong>Requirements Version ${number}</strong><span>${old ? 'Historical snapshot' : approvalCurrent(ctx) ? 'Current approved version' : currentBasis(ctx) ? 'Current draft' : 'Draft · inputs changed'}</span></div>
      <div class="p-requirements-version__choices">${versions.map(function (v) { return h`<button type="button" class="c-btn c-btn--sm ${number === v.number ? 'c-btn--primary' : 'c-btn--tertiary'}" data-action="req-version" data-version="${v.number}" aria-current="${number === v.number ? 'true' : 'false'}">v${v.number}${v.legacy ? ' · provenance unknown' : ''}</button>`; })}</div>
    </section>`;
  }
  function render(ctx) {
    if (ctx.sim === 'loading') {
      return h`<div class="p-requirements-layout" aria-busy="true">
        <div class="p-requirements-outline is-skel">${ui().skeleton({ kind: 'text', count: 8 })}</div>
        <div class="p-requirements-main">${ui().skeleton({ kind: 'text', count: 3 })}<div class="p-requirements-skelcards">${ui().skeleton({ kind: 'card', count: 3 })}</div></div>
        <aside class="p-requirements-rail">${ui().skeleton({ kind: 'text', count: 5 })}</aside>
      </div>`;
    }
    if (ctx.sim === 'empty') {
      return ui().emptyState({
        illustration: 'documents', boxed: true, title: 'No requirements yet',
        body: 'AIAE drafts your requirements from the approved context package. Approve the context package and they appear here, each with a check that proves it works.',
        actions: [ui().button({ label: 'Open the context package', variant: 'primary', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'documents' }) })]
      });
    }
    if (ctx.sim === 'error') {
      return ui().errorState({ title: 'The requirements didn’t load', body: 'Something went wrong while loading this page. Your reviews and answers are saved. Try again.', retryAction: 'req-retry' });
    }
    if (!ctx.sys.gates.context || ctx.sys.gates.context.status !== 'approved') {
      var cur = ctx.lifecycle.progress(ctx.sys).currentStage;
      return ui().lockedState({
        title: 'Requirements is locked',
        reason: 'It unlocks when the Context package is approved and the repository baseline is verified.',
        href: cur && cur !== 'requirements' ? ctx.nav.stageHref(ctx.sys, cur) : ctx.nav.systemHref(ctx.sys, { view: 'overview' }),
        hrefLabel: cur && cur !== 'requirements' ? 'Go to ' + (ctx.lifecycle.stage(ctx.sys, cur) || {}).label : 'Open system home'
      });
    }
    if (baselinePending(ctx) && !hasDraft(ctx)) return baselinePanel(ctx);
    if (!hasDraft(ctx)) return generationView(ctx);
    var c = content(ctx);
    var history = selectedVersion(ctx);
    var items = olderVersion(ctx) && history ? history.items.filter(function (it) { return !it.removed; }) : RM.active(ctx.sys);
    var ro = olderVersion(ctx) ? 'Select the current version to make changes.' : readOnlyReason(ctx);
    var approved = approvalCurrent(ctx);
    var tourId = ctx.params.req && RM.findItem(ctx.sys, ctx.params.req) ? ctx.params.req : (items[0] && items[0].id);
    var n = olderVersion(ctx) && history ? {total:items.length,reviewed:items.filter(function(it){return !!((slice(ctx).reviewsByVersion || {})[history.number] || {})[it.id];}).length,open:(history.questions||[]).filter(function(q){return q.status!=='answered';}).length} : reviewCounts(ctx);
    var opts = { readOnly: ro, approved: approved, historical:olderVersion(ctx), tourId: tourId, highlight: ctx.params.req || null };
    var questions = olderVersion(ctx) && history ? history.questions || [] : slice(ctx).questions || [];
    var filtered = items.filter(function (it) { return ui$.filter === 'needs' ? decisionNeeded(ctx, it, questions) : ui$.filter === 'reviewed' ? itemReviewed(ctx, it) : ui$.filter === 'unreviewed' ? !itemReviewed(ctx, it) : true; });
    var filters = [['all', 'All', items.length], ['needs', 'Needs decision', items.filter(function (it) { return decisionNeeded(ctx, it, questions); }).length], ['unreviewed', 'Unreviewed', items.filter(function (it) { return !itemReviewed(ctx, it); }).length], ['reviewed', 'Reviewed', items.filter(function (it) { return itemReviewed(ctx, it); }).length]];

    return h`${!olderVersion(ctx) && baselinePending(ctx) ? ui().banner({ tone:'warning', title:'Approved inputs need renewed review', body:'This saved draft remains visible for correction. Generation and approval wait for the current repository baseline.', actions:[ui().button({ label:'Review repository baseline', variant:'secondary', action:'open-repo-baseline' })] }) : ''}${!olderVersion(ctx) && !currentBasis(ctx) ? ui().banner({ tone:'warning', title:'Requirements input basis changed', body:'The saved version is historical. Refresh from the current approved inputs before requesting approval.', actions:[ui().button({ label:'Refresh from current inputs', variant:'secondary', action:'req-refresh-inputs', disabled:!!RM.readiness(ctx.sys).length, disabledReason:RM.readiness(ctx.sys)[0] })] }) : ''}${olderVersion(ctx) ? '' : banners(ctx)}
      <article class="p-requirements-document">
        <header class="p-requirements-cover" data-tour="requirements-page-intro"><div><p class="p-requirements-cover__eyebrow">AIAE Requirements · Approval G2</p><h2>Review &amp; approve requirements</h2><p>${approved ? 'These requirements are approved and locked. Continue to the data sources.' : 'Agree what the system must do and the check that proves each rule. Every assigned approver approves this version before Data opens.'}</p></div>${ui().button({ label: 'Context package', variant: 'tertiary', size: 'sm', icon: 'layers', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'package' }) })}</header>
        ${versionBar(ctx)}
        ${olderVersion(ctx) ? '' : approvalPath(ctx, items, questions, n)}
        <div class="p-requirements-reference-layout"><aside>${outline(ctx, items, questions)}</aside><div class="p-requirements-reference-content">
        ${olderVersion(ctx) ? '' : monitoringRequirements(ctx)}
        ${summaryCard(ctx)}
        <section class="p-requirements-section" id="p-req-sec-functional" aria-labelledby="p-req-sec-functional-h">
          <div class="p-requirements-section__head">
            <div><h2 class="p-requirements-section__title" id="p-req-sec-functional-h">Requirements<span class="p-requirements-section__count">${n.total}</span></h2><p class="p-requirements-section__meta">${n.reviewed} reviewed · ${n.open ? U.plural(n.open, 'decision') + ' needed' : 'No unresolved decisions'}</p>${n.open ? h`<p class="p-requirements-section__explain">A decision is needed when the approved sources do not define one clear rule. Resolve it before approval so AIAE knows exactly what to build and test.</p>` : ''}</div>
            <div class="p-requirements-section__progress">${ui().progressBar(n.total ? n.reviewed / n.total * 100 : 0, { label: 'Requirements reviewed', size: 4 })}<span>${n.reviewed} of ${n.total}</span></div>
          </div>
          <p class="p-requirements-review-hint">Each rule is shown with its acceptance criterion. Mark it “Looks right” when both are correct.</p>
          <div class="p-requirements-filters" role="tablist" aria-label="Filter requirements">${filters.map(function (filter) { return h`<button type="button" role="tab" aria-selected="${String(ui$.filter === filter[0])}" data-action="req-filter" data-filter="${filter[0]}">${filter[1]} <span>${filter[2]}</span></button>`; })}</div>
          <div class="p-requirements-cards">${filtered.map(function (it) { return reqCard(ctx, it, opts); })}${!filtered.length ? h`<div class="p-requirements-filter-empty"><strong>Nothing in this lane.</strong><p>Switch the filter to see the rest of the requirements.</p>${ui().button({ label: 'Show all requirements', variant: 'secondary', size: 'sm', action: 'req-filter', data: { filter: 'all' } })}</div>` : ''}</div>
        </section>
        ${olderVersion(ctx) ? '' : questionsPanel(ctx, ro || (approved ? 'Create a new draft to change approved requirements.' : null))}
        ${olderVersion(ctx) ? '' : h`<details id="p-req-supporting" class="p-requirements-support"><summary><span>Supporting requirements</span><span class="u-subtle">Non-functional, measures and assumptions</span>${icon('chevron-down', { size: 14 })}</summary>
          ${listSection('p-req-sec-nfr', 'Non-functional requirements', c.nonFunctional, 'nfr', opts)}
          ${listSection('p-req-sec-measures', 'Success measures', c.measures, 'measure', opts)}
          ${listSection('p-req-sec-assumptions', 'Assumptions to confirm', c.assumptions, 'assumption', opts)}
        </details>`}
        ${olderVersion(ctx) ? '' : traceability(ctx)}
        ${olderVersion(ctx) ? '' : changeRoutes(ctx)}
        ${olderVersion(ctx) ? '' : gateBar(ctx, true)}
        </div></div>
      </article>`;
  }
  function mount(ctx, el) {
    if (ctx.sim) return;
    /* v2.2 01c: drafting waits until the repository baseline is verified. */
    if (baselinePending(ctx) && !hasDraft(ctx)) return;
    if (ctx.sys.requirementsGenerationHold && !hasDraft(ctx)) return;
    if (generationPending(ctx) || !hasDraft(ctx)) {
      var generate = generationJob(ctx);
      if (generate.status === 'idle' && !RM.readiness(ctx.sys).length) AIAE.jobs.start(ctx.sys.id, 'requirements.generate');
      return;
    }
    /* live before/after preview while editing (the view element persists between renders: bind once) */
    if (!el.__pReqInput) { el.__pReqInput = true; el.addEventListener('input', function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute || !t.getAttribute('data-edit') || !ui$.editing) return;
      ui$.editing[t.getAttribute('data-edit')] = t.value;
      var it = RM.findItem(AIAE.ctx().sys, ui$.editing.id);
      var box = el.querySelector('[data-diff-for="' + CSS.escape(ui$.editing.id) + '"]');
      if (it && box) {
        var before = it.revisedFrom && it.revisedBy !== 'ai' ? it.revisedFrom : RM.snapshot(it);
        box.innerHTML = String(diffBlock(before, { title: ui$.editing.title, statement: ui$.editing.statement, acceptance: ui$.editing.acceptance }));
      }
    }); }
    var target = null;
    if (ui$.flash) target = el.querySelector('#p-req-' + CSS.escape(ui$.flash));
    else if (ctx.params.req && ui$.scrolledTo !== ctx.params.req) { target = el.querySelector('#p-req-' + CSS.escape(ctx.params.req)); ui$.scrolledTo = ctx.params.req; }
    if (target) {
      var flashing = !!ui$.flash;
      setTimeout(function () {
        try { target.scrollIntoView({ block: 'center', behavior: flashing ? 'smooth' : 'auto' }); } catch (e) { target.scrollIntoView(); }
      }, 60);
      if (flashing) setTimeout(function () { ui$.flash = null; target.classList.remove('is-flash'); }, 1800);
    }
    if (ui$.editing) {
      var f = el.querySelector('#p-req-edit-statement');
      if (f && document.activeElement === document.body) { try { f.focus({ preventScroll: true }); } catch (e) { f.focus(); } }
    }
    if (ctx.params.sheet === 'request-changes' && !ui$.sheetDone && !isApproved(ctx) && !readOnlyReason(ctx)) {
      ui$.sheetDone = true;
      setTimeout(function () {
        if (AIAE.shell && AIAE.shell.openAsk) {
          AIAE.shell.openAsk(true, {
            mode: 'request-changes',
            gate: GATE,
            stage: 'requirements',
            title: 'Request changes',
            topic: 'Requirements',
            placeholder: 'Describe what to change in Requirements…',
            initialMessage: 'What changes would you like to request for Requirements? Describe the requirement, acceptance criteria, or rule to adjust below.',
            chips: ['Revise REQ-03 follow-up timing', 'Add bilingual SMS/WhatsApp requirement', 'Update DPDP consent rule', 'Clarify advisor queue SLA']
          });
        } else {
          ui().requestChangesSheet(AIAE.ctx(), GATE, { targets: targetOptions(ctx), prefill: { targets: ctx.params.req ? [ctx.params.req] : [] } });
        }
      }, 120);
    }
  }

  /* ------------------------------------------------------------ actions */
  function commit(ctx, label, fn) {
    ctx.store.commit(label, function (state) {
      var sys = state.systems[ctx.sys.id];
      fn(sys, RM.ensure(sys, AIAE.content(sys, 'requirements')));
      RM.sync(sys);
    });
  }
  function guardEdit(ctx, what) {
    if (!isApproved(ctx)) return Promise.resolve(true);
    return ui().editGuard(ctx, GATE, { what: what, reason: 'Edited ' + what });
  }
  function openEditor(ctx, id) {
    var it = RM.findItem(ctx.sys, id);
    if (!it) return;
    ui$.editing = { id: id, title: it.title, statement: it.statement, acceptance: it.acceptance, rewritten: false, base: captureVersion(ctx) };
    ctx.rerender();
    setTimeout(function () { var f = document.getElementById('p-req-edit-statement'); if (f) { try { f.focus({ preventScroll: true }); } catch (e) { f.focus(); } } }, 30);
  }
  var actions = {
    'req-filter': function (ctx, el) { ui$.filter = el.dataset.filter; ctx.rerender(); var selected = document.querySelector('.p-requirements-filters [aria-selected="true"]'); if (selected) selected.focus(); },
    'req-section-view': function (ctx, el) { var id = el.dataset.target; ui$.filter = 'all'; ctx.rerender(); var target = document.getElementById(id); if (target) { if (target.tagName === 'DETAILS') target.open = true; target.scrollIntoView({ block: 'start', behavior: 'smooth' }); target.setAttribute('tabindex', '-1'); target.focus({ preventScroll: true }); } },
    'req-retry-generation': function (ctx) { var reasons=RM.readiness(ctx.sys); if (reasons.length) { ui().toast({tone:'warning',text:reasons[0]}); return; } ctx.store.commit('Clear requirements generation hold',function(st){delete st.systems[ctx.sys.id].requirementsGenerationHold;});ctx.jobs.start(ctx.sys.id,'requirements.generate'); },
    'req-version': function (ctx, el) { ui$.filter = 'all'; ui$.version = Number(el.dataset.version); ui$.editing = null; ctx.rerender(); },
    'req-refresh-inputs': function (ctx) {
      if (AIAE.preview || olderVersion(ctx) || baselinePending(ctx)) return;
      var blockers=RM.readiness(ctx.sys); if (blockers.length) { ui().toast({tone:'warning',text:blockers[0]}); return; }
      var before = captureVersion(ctx), previous = RM.latestVersion(ctx.sys), after = RM.inputBasis(ctx.sys);
      if (previous && JSON.stringify(previous.basis) === JSON.stringify(after)) return;
      return ui().confirm({ title:'Refresh requirements from current inputs?', body:'Create a new requirements draft linked to the current approved Context Package and repository baseline. Earlier versions and your corrections remain in history. Review each requirement and decision again.', confirmLabel:'Create refreshed draft' }).then(function (ok) {
        if (!ok || !mutationReady(AIAE.ctx(), before)) return;
        var nowBlockers=RM.readiness(AIAE.ctx().sys); if (nowBlockers.length) {ui().toast({tone:'warning',text:nowBlockers[0]});return;}
        AIAE.ctx().store.commit('Refresh requirements input basis', function (st) { var sys=st.systems[ctx.sys.id]; if (!sys || !RM.canSaveVersion(sys,before.number,before.basis)) return; RM.ensureVersion(sys); RM.saveVersion(sys,ctx.user && ctx.user.id,'Refresh from current inputs',{refresh:true}); RM.sync(sys); });
        ui$.version=null;
        ui().toast({ tone:'success', text:'A new draft uses the current approved inputs. Review it before approval.' });
      });
    },
    'req-request-review': function (ctx) {
      if (AIAE.preview || olderVersion(ctx)) return;
      var state=RM.approvalState(ctx.sys,null,null), cap=AIAE.lifecycle.canApprove(ctx.sys,GATE,ctx.user && ctx.user.id);
      if (!state.ok || !cap.ready) { ui().toast({ tone:'warning', text:state.reasons[0] || (cap.reasons || [])[0] || 'Approval is not ready.' }); return; }
      var requested=null;
      ctx.store.commit('Request requirements review',function(st){ var sys=st.systems[ctx.sys.id]; if (!RM.approvalState(sys,null,null).ok) return; requested=AIAE.lifecycle.requestApproval(sys,'requirements',{by:ctx.user && ctx.user.id}); if (requested && requested.ok) { var r=RM.ensure(sys,AIAE.content(sys,'requirements')); r.reviewRequests=r.reviewRequests||[]; r.reviewRequests.push({projectId:sys.id,version:r.version,basis:U.clone(RM.inputBasis(sys)),by:ctx.user && ctx.user.id,at:Date.now()}); } });
      ui().toast(requested && requested.ok ? { tone:'info', text:'Review requested for Requirements Version '+currentVersion(AIAE.ctx())+'.' } : {tone:'warning',text:requested && requested.reason || 'Review request was not recorded.'});
    },
    'req-sign': function (ctx, el) {
      if (AIAE.preview || olderVersion(ctx)) return;
      var role=el.dataset.role, version=Number(el.dataset.version), state=RM.approvalState(ctx.sys,ctx.user && ctx.user.id,role), result=null;
      var cap=AIAE.lifecycle.canApprove(ctx.sys,GATE,ctx.user && ctx.user.id);
      if (!state.ok || !cap.ready || version!==currentVersion(ctx)) { ui().toast({ tone:'warning', text:state.reasons[0] || (cap.reasons || [])[0] || 'Select the current requirements version.' }); return; }
      ctx.store.commit('Sign requirements as '+role,function(st){var sys=st.systems[ctx.sys.id]; result=AIAE.lifecycle.approve(sys,'requirements',{by:ctx.user.id,role:role,requirementsVersion:version});});
      ui().toast(result && result.ok ? { tone:'success', text:result.approved ? 'Both named decisions are recorded. Continue to data sources.' : 'Your decision is recorded. Waiting for the other named reviewer.' } : { tone:'warning', text:result && result.reason || 'Decision was not recorded.' });
    },
    'req-retry': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
    'req-correction': function (ctx) {
      ui().requestChangesSheet(ctx, GATE, { title: 'Correct requirements', topic: 'Requirement correction', targets: targetOptions(ctx), initialMessage: 'Describe the affected requirement and the correction. AIAE revises only the impacted requirements and preserves their IDs and history.' });
    },
    'req-scope-change': function (ctx) {
      ui().requestChangesSheet(ctx, 'context', { title: 'Change business scope', topic: 'Business scope change', initialMessage: 'Describe what changed in the business scope. This returns the work to Context and marks dependent approvals and evidence for renewed review.' });
    },
    'req-review': function (ctx, el) {
      var id = el.dataset.req;
      if(AIAE.preview){var key=demoKey(ctx);demoRequirementReviews[key]=demoRequirementReviews[key]||{};demoRequirementReviews[key][id]=true;ctx.rerender();return;}
      if (!mutationReady(ctx)) return;
      commit(ctx, 'Requirement reviewed', function (sys) { RM.markReviewed(sys,id,ctx.user && ctx.user.id); });
      var n = RM.counts(AIAE.store.sys(ctx.sys.id));
      AIAE.a11y.announce(id + ' marked as reviewed. ' + n.reviewed + ' of ' + n.total + ' reviewed.');
      if (n.pending === 0 && n.open === 0) ui().toast({ tone: 'success', title: 'All ' + n.total + ' requirements reviewed', text: 'You can approve them in the decision bar.' });
    },
    'req-unreview': function (ctx, el) {
      var id = el.dataset.req;
      if(AIAE.preview){var key=demoKey(ctx);demoRequirementReviews[key]=demoRequirementReviews[key]||{};demoRequirementReviews[key][id]=false;ctx.rerender();return;}
      if (!mutationReady(ctx)) return;
      commit(ctx, 'Requirement back to draft', function (sys, r) { var it = RM.findItem(sys, id); if (it) { it.review=null; if (r.reviewsByVersion && r.reviewsByVersion[r.version]) delete r.reviewsByVersion[r.version][id]; if (it.status === 'changed') it.pendingReview = true; else it.status = 'drafted'; } });
    },
    'req-edit': function (ctx, el) {
      var id = el.dataset.req;
      return guardEdit(ctx, id).then(function (ok) { if (ok) openEditor(AIAE.ctx(), id); });
    },
    'req-cancel': function (ctx) { ui$.editing = null; ctx.rerender(); },
    'req-rewrite': function (ctx, el) {
      var id = el.dataset.req;
      var src = (content(ctx).items || []).filter(function (x) { return x.id === id; })[0];
      var it = RM.findItem(ctx.sys, id);
      if (!ui$.editing || !it) return;
      var rw = (src && src.rewrite) || null;
      ui$.editing.statement = rw && rw.statement ? rw.statement : RM.sentence(String(ui$.editing.statement).replace(/\s+/g, ' '));
      ui$.editing.acceptance = rw && rw.acceptance ? rw.acceptance : RM.sentence(ui$.editing.acceptance);
      if (rw && rw.title) ui$.editing.title = rw.title;
      ui$.editing.rewritten = true;
      ctx.rerender();
      AIAE.a11y.announce('Local rewrite preview for ' + id + '. Check the wording before you save.');
    },
    'req-goto-view': function (ctx, el) { return actions['req-goto'](ctx, el); },
    'req-goto': function (ctx, el) {
      var id = el.dataset.req;
      var card = document.getElementById('p-req-' + id);
      if (!card && ui$.filter !== 'all') { ui$.filter = 'all'; ctx.rerender(); card = document.getElementById('p-req-' + id); }
      if (!card) return;
      try { card.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (e) { card.scrollIntoView(); }
      card.classList.remove('is-flash');
      void card.offsetWidth;
      card.classList.add('is-flash');
      setTimeout(function () { card.classList.remove('is-flash'); }, 1800);
    },
    'req-resolve-ambiguity': function (ctx, el) {
      var qid = el.dataset.q;
      commit(ctx, 'Open requirement ambiguity', function (sys, requirements) {
        var q = (requirements.questions || []).filter(function (item) { return item.id === qid && item.status === 'open'; })[0];
        requirements.activeAmbiguity = q ? qid : null;
      });
      if (AIAE.shell && AIAE.shell.openAsk) AIAE.shell.openAsk(true);
    },
    'req-menu': function (ctx, el) {
      var id = el.dataset.req;
      ui().popover(el, ui().menu([
        { label: 'Duplicate', icon: 'copy', action: 'req-duplicate', data: { req: id } },
        { label: 'Remove', icon: 'trash', action: 'req-remove', data: { req: id } }
      ], { label: 'Actions for ' + id }), { label: 'Actions for ' + id, placement: 'bottom-end', pad: false, focusFirst: true });
    },
    'req-duplicate': function (ctx, el) {
      var id = el.dataset.req;
      var newId = null;
      var base = captureVersion(ctx);
      guardEdit(ctx, id).then(function (ok) {
        if (!ok) return;
        saveChange(AIAE.ctx(), 'Duplicate ' + id, 'Duplicate '+id, function (sys, r) {
          var it = RM.findItem(sys, id);
          if (!it) return;
          newId = RM.nextId(sys);
          var copy = U.clone(it);
          copy.id = newId; copy.title = it.title + ' (copy)'; copy.status = 'drafted'; copy.pendingReview = false; copy.revisedFrom = null; copy.revisedBy = null; copy.revisionNote = null; copy.notes = []; copy.origin = 'copy';
          delete copy._base_statement; delete copy._base_acceptance;
          r.items.splice(r.items.indexOf(it) + 1, 0, copy);
        }, base);
        if (newId) { ui$.flash = newId; ui().toast({ tone: 'success', title: newId + ' added', text: 'A copy of ' + id + ' to edit. It needs a review like the others.' }); }
      });
    },
    'req-remove': function (ctx, el) {
      var id = el.dataset.req;
      var it = RM.findItem(ctx.sys, id);
      if (!it) return undefined;
      var base = captureVersion(ctx);
      return ui().confirm({ title: 'Remove ' + id + '?', body: '“' + it.title + '” will no longer be part of this lead management system. You can undo this right after.', confirmLabel: 'Remove requirement', tone: 'danger' }).then(function (ok) {
        if (!ok) return;
        saveChange(AIAE.ctx(), 'Remove ' + id, 'Remove '+id, function (sys) { var x = RM.findItem(sys, id); if (x) x.removed = true; },base);
        ui().toast({ tone: 'info', title: id + ' removed', text: 'It no longer counts toward approval.', action: { label: 'Undo', action: 'req-restore', data: { req: id, version:currentVersion(AIAE.ctx()) } } });
      });
    },
    'req-restore': function (ctx, el) {
      var id = el.dataset.req;
      if (Number(el.dataset.version)!==currentVersion(ctx)) { ui().toast({tone:'warning',text:'Requirements changed since removal. Review the current version before restoring.'}); return; }
      saveChange(ctx, 'Restore ' + id, 'Restore '+id, function (sys) { var x = RM.findItem(sys, id); if (x) x.removed = false; });
      ui$.flash = id;
    },
    'req-compare': function (ctx, el) {
      var id = el.dataset.req;
      var it = RM.findItem(ctx.sys, id);
      if (!it || !it.revisedFrom) return;
      var canReview = it.pendingReview && !readOnlyReason(ctx) && !isApproved(ctx);
      ui().modal.open({
        title: id + ' · what changed', size: 'md',
        description: it.revisedBy === 'ai' ? 'AIAE revised this requirement from your change request. Removed words are struck through; new words are underlined.' : 'Your edit compared with the earlier wording.',
        body: h`<div class="p-requirements-compare">${it.revisionNote ? ui().banner({ tone: 'ai', title: it.revisionNote }) : ''}${diffBlock(it.revisedFrom, RM.snapshot(it))}</div>`,
        primary: canReview ? { label: 'Looks right', icon: 'check' } : null, secondary: canReview ? 'Close' : 'Close',
        onPrimary: function () {
          commit(AIAE.ctx(), 'Revision reviewed', function (sys) { RM.markReviewed(sys,id,AIAE.ctx().user && AIAE.ctx().user.id); });
          return true;
        }
      });
    },
    'req-answer': function (ctx, el) {
      var q = el.dataset.q, v = el.dataset.value;
      if(AIAE.preview){var key=demoKey(ctx),qc=RM.questionContent(content(ctx),q)||{},option=(qc.options||[]).filter(function(o){return o.value===v;})[0];demoRequirementAnswers[key]=demoRequirementAnswers[key]||{};demoRequirementAnswers[key][q]=option ? option.label : v;ctx.rerender();return;}
      var affected = null;
      saveChange(ctx, 'Answer question', 'Answer '+q, function (sys) { var it = RM.answer(sys, AIAE.content(sys, 'requirements'), q, v, null, Date.now(), ctx.user && ctx.user.id); affected = it ? it.id : null; });
      if (affected) { ui$.flash = affected; AIAE.a11y.announce('Answer saved. ' + affected + ' was updated.'); }
    },
    'req-skip': function (ctx, el) {
      var q = el.dataset.q;
      if (!mutationReady(ctx)) return;
      var base=captureVersion(ctx);
      ui().sheet.open({title:'Decide later',description:'Record who will supply this required answer and the next action. Approval remains blocked.',width:480,
        body:h`<div id="p-req-defer"><label>Pending owner<select class="c-select" name="owner"><option value="">Select owner</option>${ownerChoices(ctx).map(function(p){return h`<option value="${p.id}">${p.name}</option>`;})}</select></label>${ui().input({name:'action',label:'Next action',placeholder:'Confirm the rule with the owner'})}</div>`,primary:'Record pending decision',secondary:'Cancel',onPrimary:function(){var f=document.getElementById('p-req-defer');if(!f)return false;var owner=f.querySelector('[name=owner]').value,action=f.querySelector('[name=action]').value.trim();if(!owner||!action||ownerChoices(AIAE.ctx()).every(function(p){return p.id!==owner;}))return false;if(!saveChange(AIAE.ctx(),'Defer question','Defer '+q,function(sys){RM.skip(sys,q,Date.now(),ctx.user && ctx.user.id,owner,action);},base))return false;AIAE.a11y.announce('Required decision remains pending.');return true;}});
    },
    'req-q-reopen': function (ctx, el) {
      var q = el.dataset.q;
      if(AIAE.preview){delete (demoRequirementAnswers[demoKey(ctx)]||{})[q];ctx.rerender();return;}
      var qc = RM.questionContent(content(ctx), q);
      saveChange(ctx, 'Reopen question', 'Reopen '+q, function (sys) {
        RM.reopenQuestion(sys, q);
        var it = qc && RM.findItem(sys, qc.affects);
        if (it) {
          ['statement', 'acceptance'].forEach(function (f) { if (it['_base_' + f] !== undefined) { it[f] = it['_base_' + f]; delete it['_base_' + f]; } });
          it.notes = (it.notes || []).filter(function (n) { return n.q !== q; });
        }
      });
    },
    'req-section-change': function (ctx, el) {
      var sec = el && el.dataset ? el.dataset.section : null;
      if (AIAE.shell && AIAE.shell.openAsk) {
        AIAE.shell.openAsk(true, {
          mode: 'request-changes',
          gate: GATE,
          stage: 'requirements',
          title: 'Request changes',
          topic: sec ? 'Section: ' + sec : 'Requirements',
          placeholder: 'Describe what to change in ' + (sec || 'requirements') + '…',
          initialMessage: 'What changes would you like to request for ' + (sec ? 'section ' + sec : 'requirements') + '? Describe any statement, rule, or acceptance check to adjust.',
          chips: ['Revise REQ-03 follow-up timing', 'Add bilingual SMS/WhatsApp requirement', 'Update DPDP consent rule', 'Clarify advisor queue SLA']
        });
        return;
      }
      ui().requestChangesSheet(ctx, GATE, { targets: targetOptions(ctx), prefill: { targets: [el.dataset.section] } });
    }
  };
  var forms = {
    'req-evidence': function (ctx, form, data) {
      var id=form.getAttribute('data-req'), refs=[].map.call(form.querySelectorAll('[name=source]:checked'),function(x){return x.value;});
      var owner=String(data.owner||''), pendingOwner=String(data.pendingOwner||''), action=String(data.pendingAction||'').trim();
      var base={number:Number(form.getAttribute('data-base-number')),basis:JSON.parse(form.getAttribute('data-base-basis') || 'null')};
      var people=ownerChoices(ctx).map(function(p){return p.id;}), eligible=RM.sourceChoices(ctx.sys).filter(function(s){return s.eligible;}).map(function(s){return s.id;});
      if ((owner && people.indexOf(owner)===-1) || (pendingOwner && people.indexOf(pendingOwner)===-1) || refs.some(function(ref){return eligible.indexOf(ref)===-1;})) { ui().toast({tone:'warning',text:'Choose a current workspace owner and permitted source record.'}); return; }
      if ((!owner || !refs.length) && (!pendingOwner || !action)) { ui().toast({tone:'warning',text:'Record an owner and approved source, or the pending owner and next action.'}); return; }
      if (saveChange(ctx,'Save requirement evidence','Owner and source for '+id,function(sys){var it=RM.findItem(sys,id);if(!it)return;it.ownerId=owner||null;it.sourceRefs=refs;it.pending=it.ownerId && it.sourceRefs.length ? null : {ownerId:pendingOwner||null,action:action||null};},base)) ui().toast({tone:'success',text:'Owner and source decision saved in a new requirements version.'});
    },
    'req-save': function (ctx, form, data) {
      var id = form.getAttribute('data-req');
      var title = String(data.title || '').trim(), statement = String(data.statement || '').trim(), acceptance = String(data.acceptance || '').trim();
      if (!title || !statement || !acceptance) {
        ui().toast({ tone: 'warning', title: 'Fill in every part', text: 'A requirement needs a title, the requirement and an acceptance check.' });
        return;
      }
      var old=RM.findItem(ctx.sys,id), changed=!!(old && (old.title!==title || old.statement!==statement || old.acceptance!==acceptance));
      if (changed && !saveChange(ctx, 'Edit ' + id, 'Edit '+id, function (sys) {
        var it = RM.findItem(sys, id);
        if (!it) return;
        if (!it.revisedFrom || it.revisedBy === 'ai') it.revisedFrom = RM.snapshot(it);
        it.title = title; it.statement = statement; it.acceptance = acceptance;
        it.status = 'changed'; it.pendingReview = false; it.revisedBy = 'user'; it.revisionNote = null;
        delete it._base_statement; delete it._base_acceptance;
      }, ui$.editing && ui$.editing.base)) return;
      ui$.editing = null;
      ui$.flash = id;
      ctx.rerender();
      ui().toast(changed ? { tone: 'success', title: id + ' updated', text: 'Saved as Requirements Version '+currentVersion(AIAE.ctx())+'.' } : { tone: 'info', text: 'Nothing changed in ' + id + '.' });
    },
    'req-answer-text': function (ctx, form, data) {
      var q = form.getAttribute('data-q');
      var text = String(data.answer || '').trim();
      if (!text) { var inp = form.querySelector('input'); if (inp) inp.focus(); return; }
      if(AIAE.preview){var key=demoKey(ctx);demoRequirementAnswers[key]=demoRequirementAnswers[key]||{};demoRequirementAnswers[key][q]=text;ctx.rerender();return;}
      var affected = null;
      saveChange(ctx, 'Answer question', 'Answer '+q, function (sys) { var it = RM.answer(sys, AIAE.content(sys, 'requirements'), q, null, text, Date.now(), ctx.user && ctx.user.id); affected = it ? it.id : null; });
      if (affected) ui$.flash = affected;
    }
  };


  AIAE.page('requirements', {
    stage: 'requirements', requiresSystem: true, layout: 'dashboard', stageLock: false,
    title: function () { return 'Requirements - Review and approval'; },
    subtitle: function (ctx) {
      if (!ctx.sys) return '';
      return 'Review the business rules, expected results, source evidence and required decisions.';
    },
    headerActions: function (ctx) {
      if (!ctx.sys || ctx.sim) return '';
      return h`${ui().statusChip(approvalCurrent(ctx) ? {label:'Approved · Version '+currentVersion(ctx),tone:'success'} : {label:'Draft · Version '+currentVersion(ctx),tone:'warning'})}${ui().button({ label: 'Context package', icon: 'layers', variant: 'tertiary', size: 'sm', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'documents' }) })}`;
    },
    views: {
      review: { label: 'Review & approve', render: render, mount: mount }
    },
    defaultView: function () { return 'review'; },
    actions: actions, forms: forms,
    onLeave: function () { ui$.editing = null; ui$.version = null; }
  });
})();
