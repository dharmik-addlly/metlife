/* AIAE Lead Nurturing — pages/requirements.js. Owner: package B3.
 * S15 "Check and approve your requirements": generation · document review · inline ambiguities and dependencies · in-document decision.
 * States: normal, sim=loading|empty|error, locked (shell), revising (requirements.revise running), revised (compare),
 * changes requested, approved (banner + Continue to data design + Reopen via editGuard), awaiting another approver, read-only viewer.
 * Views: review (stage 02) and cases (v2.2 stage 02a: test and UAT cases, QA Lead gate `testCases`, draft UAT sheet).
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
  var ui$ = { editing: null, flash: null, sheetDone: false, scrolledTo: null, version: null };

  /* ------------------------------------------------------------ helpers */
  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function content(ctx) { return AIAE.content(ctx.sys, 'requirements'); }
  function slice(ctx) { return RM.ensure(ctx.sys, content(ctx)); }
  function gate(ctx) { return (ctx.sys.gates && ctx.sys.gates[GATE]) || { status: 'not-ready' }; }
  function isApproved(ctx) { return gate(ctx).status === 'approved'; }
  function roles(ctx) { return AIAE.model.roleOf(ctx.user, ctx.sys.workspaceId) || []; }
  function viewerOnly(ctx) { var r = roles(ctx); return !r.length || (r.length === 1 && r[0] === 'viewer'); }
  function ownerName(ctx) { var id = ctx.sys.approvers && ctx.sys.approvers.businessOwner; var p = AIAE.person(id); return p ? p.name : 'the Business Owner'; }
  function readOnlyReason(ctx) {
    if (viewerOnly(ctx)) return 'You can view this lead nurturing system. ' + ownerName(ctx) + ' (Business Owner) makes changes.';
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
    if (AIAE.preview || viewerOnly(ctx)) { ui().toast({ tone:'warning', text:'This preview or viewer cannot change requirements.' }); return false; }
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
  function outline(ctx) {
    var c = content(ctx);
    var items = RM.active(ctx.sys);
    var n = RM.counts(ctx.sys);
    function link(id, label, meta, state) {
      return h`<li><a class="p-requirements-outline__link" href="#${id}"><span class="p-requirements-dot" data-state="${state}" aria-hidden="true"></span><span class="p-requirements-outline__label">${label}</span>${meta ? h`<span class="p-requirements-outline__meta">${meta}</span>` : ''}</a></li>`;
    }
    return h`<nav class="p-requirements-outline" aria-label="Requirements outline">
      <p class="p-requirements-outline__title">On this page</p>
      <ol class="p-requirements-outline__list">
        ${link('p-req-sec-summary', 'Scope summary', '', 'info')}
        <li><a class="p-requirements-outline__link" href="#p-req-sec-functional"><span class="p-requirements-dot" data-state="${n.reviewed === n.total ? 'done' : 'draft'}" aria-hidden="true"></span><span class="p-requirements-outline__label">Functional</span><span class="p-requirements-outline__meta">${n.reviewed}/${n.total}</span></a>
          <ol class="p-requirements-outline__sub">${items.map(function (it) {
            return h`<li><a class="p-requirements-outline__link is-sub${ctx.params.req === it.id ? ' is-active' : ''}" href="${ctx.nav.href('requirements', { sys: ctx.sys.id, view: 'review', req: it.id })}" title="${it.title}"><span class="p-requirements-dot" data-state="${dotState(it)}" aria-hidden="true"></span><span class="p-requirements-outline__id">${it.id}</span><span class="p-requirements-outline__label">${it.title}</span><span class="sr-only">, ${dotState(it) === 'done' ? 'reviewed' : (dotState(it) === 'changed' ? 'revised, needs a look' : 'drafted')}</span></a></li>`;
          })}</ol></li>
        ${(c.nonFunctional || []).length ? link('p-req-sec-nfr', 'Non-functional', String(c.nonFunctional.length), 'info') : ''}
        ${(c.measures || []).length ? link('p-req-sec-measures', 'Success measures', String(c.measures.length), 'info') : ''}
        ${(c.assumptions || []).length ? link('p-req-sec-assumptions', 'Assumptions', String(c.assumptions.length), 'warn') : ''}
      </ol>
      <div class="p-requirements-outline__legend" aria-hidden="true">
        <span><span class="p-requirements-dot" data-state="draft"></span>Drafted by AIAE</span>
        <span><span class="p-requirements-dot" data-state="done"></span>Reviewed</span>
        <span><span class="p-requirements-dot" data-state="changed"></span>Revised</span>
      </div>
    </nav>`;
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
      <summary class="p-requirements-summary-toggle"><span>Scope summary</span>${icon('chevron-down', { size: 14 })}</summary>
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
    var ro = opts.readOnly;
    var approved = opts.approved;
    var editing = ui$.editing && ui$.editing.id === it.id;
    var tourHere = opts.tourId === it.id;
    var flowKey = it.flowStage;
    var reviewed = RM.isReviewed(it);
    var acts = [];
    if (!editing) {
      if (!ro && !approved) {
        if (it.status === 'drafted' || it.pendingReview) acts.push(ui().button({ label: 'Looks right', icon: 'check', variant: 'secondary', size: 'sm', action: 'req-review', data: { req: it.id } }));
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
      ${opts.historical ? h`<p class="u-subtle">Case evidence for this historical version is read-only; open the current version for case status.</p>` : linkedChecks(ctx, it)}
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
    var qs = r.questions || [];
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
        <div class="p-requirements-q__affects"><span>Affects</span>${item ? ui().reqChip(item.id, { title: item.title, action: 'req-goto', data: { req: item.id } }) : ''}${cites(qc.cites)}</div>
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
      return h`<li class="p-requirements-answers__item"><span class="p-requirements-answers__q">${qc.text}</span><span class="p-requirements-answers__a">${q.status === 'skipped' ? h`<span class="u-subtle">Skipped for now</span>` : h`${icon('check', { size: 14 })}<span>${q.answerLabel}</span>`}${qc.affects ? ui().reqChip(qc.affects, { action: 'req-goto', data: { req: qc.affects } }) : ''}</span>${ro || isApproved(ctx) ? '' : ui().linkButton({ label: q.status === 'skipped' ? 'Answer now' : 'Change', action: 'req-q-reopen', data: { q: q.id }, muted: true })}</li>`;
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
        body: 'These exact requirements were approved. Review the current test and UAT case draft next.',
        actions: [ui().button({ label: 'Continue to test cases', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('requirements', { sys: ctx.sys.id, view: 'cases' }) })]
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
    var r = slice(ctx), v = currentVersion(ctx), g = gate(ctx), cap = AIAE.lifecycle.canApprove(ctx.sys,GATE,ctx.user && ctx.user.id), reasons = RM.approvalState(ctx.sys, null, null).reasons.concat(cap.reasons || []);
    var complete = approvalCurrent(ctx), history = r.approvals && r.approvals[v];
    var assigned = ctx.sys.approvers || {}, names = { businessOwner: 'Business Owner', techLead: 'Technical Lead' };
    var roles = ['businessOwner','techLead'].map(function (role) {
      var id = Array.isArray(assigned[role]) ? assigned[role][0] : assigned[role];
      var p = id && AIAE.person(id), signed = g.signoffs && g.signoffs[role];
      var mine = !AIAE.preview && ctx.user && ctx.user.id === id;
      var state = RM.approvalState(ctx.sys, ctx.user && ctx.user.id, role);
      var initials = p ? p.name.split(/\s+/).map(function (w) { return w.charAt(0); }).slice(0, 2).join('').toUpperCase() : '?';
      return h`<div class="p-requirements-role" data-signed="${signed ? 'yes' : 'no'}"><span class="p-requirements-role__avatar" aria-hidden="true">${initials}</span><div><strong>${names[role]}</strong><span>${p ? p.name : 'Not assigned'}${signed ? ' - signed by ' + (AIAE.person(signed.by) || {}).name : ''}</span></div>${signed ? ui().statusChip({ label:'Signed', tone:'success', icon:'check' }) : ui().button({ label:'Sign as ' + names[role], variant:'secondary', size:'sm', action:'req-sign', data:{ role:role, version:v }, disabled:!mine || !state.ok || !cap.ready || olderVersion(ctx), disabledReason:mine ? (state.reasons[0] || (cap.reasons || [])[0] || null) : 'Select the named reviewer' })}</div>`;
    });
    var title = complete ? 'Requirements Version ' + v + ' approved' : g.status === 'awaiting' ? 'Waiting for the remaining named reviewer' : 'Requirements Version ' + v + ' needs review';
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
    return h`<section class="p-requirements-approval p-requirements-decision" data-tour="decision-bar" aria-label="Requirements decision">
      <div class="p-requirements-decision__head"><div><h2>${title}</h2><p>Business Owner and Technical Lead each decide on the exact current requirements version and approved inputs.</p></div>${complete ? ui().statusChip({ label:'Approved', tone:'success', icon:'check-circle' }) : ui().statusChip({ label:'Draft', tone:'warning' })}</div>
      ${todo}
      <div class="p-requirements-decision__roles">${roles}</div>
      <div class="p-requirements-decision__actions">${complete ? ui().button({ label:'Continue to test cases', variant:'primary', iconRight:'arrow-right', href:ctx.nav.href('requirements',{sys:ctx.sys.id,view:'cases'}) }) : h`${ui().button({ label:'Request review', variant:'secondary', action:'req-request-review', disabled:!!reasons.length || !!(g.requestedAt && g.status === 'awaiting') || olderVersion(ctx), disabledReason:reasons[0] || null })}${ui().button({ label:'Correct requirements', variant:'tertiary', action:'req-correction' })}${reasons.length ? h`<span class="p-requirements-decision__hint">Request review unlocks when every step above is done.</span>` : ''}`}</div>
      ${history && history.signoffs ? h`<p class="u-subtle">Approval recorded for Version ${v}.</p>` : ''}
    </section>`;
  }

  function traceability(ctx) {
    var locked = casesLocked(ctx), caseState = RM.casesState(ctx.sys), current = !!(caseState && caseState.current && caseState.inputVersion === currentVersion(ctx));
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
      <div><strong>Requirements Version ${number}</strong><span>${old ? 'Historical snapshot · read-only' : approvalCurrent(ctx) ? 'Current approved version' : currentBasis(ctx) ? 'Current draft' : 'Draft · inputs changed'}</span></div>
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
    var ro = olderVersion(ctx) ? 'Historical version is read-only.' : readOnlyReason(ctx);
    var approved = approvalCurrent(ctx);
    var tourId = ctx.params.req && RM.findItem(ctx.sys, ctx.params.req) ? ctx.params.req : (items[0] && items[0].id);
    var n = olderVersion(ctx) && history ? {total:items.length,reviewed:items.filter(function(it){return !!((slice(ctx).reviewsByVersion || {})[history.number] || {})[it.id];}).length,open:(history.questions||[]).filter(function(q){return q.status!=='answered';}).length} : RM.counts(ctx.sys);
    var opts = { readOnly: ro, approved: approved, historical:olderVersion(ctx), tourId: tourId, highlight: ctx.params.req || null };
    return h`${!olderVersion(ctx) && baselinePending(ctx) ? ui().banner({ tone:'warning', title:'Approved inputs need renewed review', body:'This saved draft remains visible for correction. Generation and approval wait for the current repository baseline.', actions:[ui().button({ label:'Review repository baseline', variant:'secondary', action:'open-repo-baseline' })] }) : ''}${!olderVersion(ctx) && !currentBasis(ctx) ? ui().banner({ tone:'warning', title:'Requirements input basis changed', body:'The saved version is historical. Refresh from the current approved inputs before requesting approval.', actions:[ui().button({ label:'Refresh from current inputs', variant:'secondary', action:'req-refresh-inputs', disabled:!!RM.readiness(ctx.sys).length, disabledReason:RM.readiness(ctx.sys)[0] })] }) : ''}${olderVersion(ctx) ? '' : banners(ctx)}
      <article class="p-requirements-document">
        ${versionBar(ctx)}
        ${olderVersion(ctx) ? '' : monitoringRequirements(ctx)}
        ${summaryCard(ctx)}
        <section class="p-requirements-section" id="p-req-sec-functional" aria-labelledby="p-req-sec-functional-h">
          <div class="p-requirements-section__head">
            <div><h2 class="p-requirements-section__title" id="p-req-sec-functional-h">Requirements<span class="p-requirements-section__count">${n.total}</span></h2><p class="p-requirements-section__meta">${n.reviewed} reviewed · ${n.open ? U.plural(n.open, 'decision') + ' needed' : 'No unresolved decisions'}</p>${n.open ? h`<p class="p-requirements-section__explain">A decision is needed when the approved sources do not define one clear rule. Resolve it before approval so AIAE knows exactly what to build and test.</p>` : ''}</div>
            <div class="p-requirements-section__progress">${ui().progressBar(n.total ? n.reviewed / n.total * 100 : 0, { label: 'Requirements reviewed', size: 4 })}<span>${n.reviewed} of ${n.total}</span></div>
          </div>
          <div class="p-requirements-cards">${items.map(function (it) { return reqCard(ctx, it, opts); })}</div>
        </section>
        ${olderVersion(ctx) ? '' : questionsPanel(ctx, ro || (approved ? 'Approved requirements are read-only.' : null))}
        ${olderVersion(ctx) ? '' : h`<details class="p-requirements-support"><summary><span>Supporting requirements</span><span class="u-subtle">Non-functional, measures and assumptions</span>${icon('chevron-down', { size: 14 })}</summary>
          ${listSection('p-req-sec-nfr', 'Non-functional requirements', c.nonFunctional, 'nfr', opts)}
          ${listSection('p-req-sec-measures', 'Success measures', c.measures, 'measure', opts)}
          ${listSection('p-req-sec-assumptions', 'Assumptions to confirm', c.assumptions, 'assumption', opts)}
        </details>`}
        ${olderVersion(ctx) ? '' : casesTeaser(ctx)}
        ${olderVersion(ctx) ? '' : traceability(ctx)}
        ${olderVersion(ctx) ? '' : changeRoutes(ctx)}
        ${olderVersion(ctx) ? '' : gateBar(ctx, true)}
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
    startCasesDraft(ctx);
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
    'req-retry-generation': function (ctx) { var reasons=RM.readiness(ctx.sys); if (reasons.length) { ui().toast({tone:'warning',text:reasons[0]}); return; } ctx.store.commit('Clear requirements generation hold',function(st){delete st.systems[ctx.sys.id].requirementsGenerationHold;});ctx.jobs.start(ctx.sys.id,'requirements.generate'); },
    'req-version': function (ctx, el) { ui$.version = Number(el.dataset.version); ui$.editing = null; ctx.rerender(); },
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
      ui().toast(result && result.ok ? { tone:'success', text:result.approved ? 'Both named decisions are recorded. Continue to test cases.' : 'Your decision is recorded. Waiting for the other named reviewer.' } : { tone:'warning', text:result && result.reason || 'Decision was not recorded.' });
    },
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
    'req-cases-sign': function (ctx, el) {
      var version=Number(el.dataset.version), role=el.dataset.role, state=RM.caseApprovalState(ctx.sys,ctx.user && ctx.user.id,role), result=null;
      if (AIAE.preview || caseUI.version && caseUI.version!==version || !state.ok || !state.current || state.current.number!==version) {ui().toast({tone:'warning',text:state.reasons[0] || 'Select the current case set.'});return;}
      ctx.store.commit('Sign case set as '+role,function(st){result=AIAE.lifecycle.approve(st.systems[ctx.sys.id],'testCases',{by:ctx.user.id,role:role,casesVersion:version});});
      ui().toast(result && result.ok ? {tone:'success',text:result.approved ? 'Both named decisions are recorded. Continue to Data sources when ready.' : 'Your decision is recorded; the other named reviewer is still pending.'} : {tone:'warning',text:result && result.reason || 'Decision was not recorded.'});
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
      if (!mutationReady(ctx)) return;
      commit(ctx, 'Requirement reviewed', function (sys) { RM.markReviewed(sys,id,ctx.user && ctx.user.id); });
      var n = RM.counts(AIAE.store.sys(ctx.sys.id));
      AIAE.a11y.announce(id + ' marked as reviewed. ' + n.reviewed + ' of ' + n.total + ' reviewed.');
      if (n.pending === 0 && n.open === 0) ui().toast({ tone: 'success', title: 'All ' + n.total + ' requirements reviewed', text: 'You can approve them in the decision bar.' });
    },
    'req-unreview': function (ctx, el) {
      var id = el.dataset.req;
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
    'req-goto': function (ctx, el) {
      var id = el.dataset.req;
      var card = document.getElementById('p-req-' + id);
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
      return ui().confirm({ title: 'Remove ' + id + '?', body: '“' + it.title + '” will no longer be part of this lead nurturing system. You can undo this right after.', confirmLabel: 'Remove requirement', tone: 'danger' }).then(function (ok) {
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
      var affected = null;
      saveChange(ctx, 'Answer question', 'Answer '+q, function (sys) { var it = RM.answer(sys, AIAE.content(sys, 'requirements'), q, null, text, Date.now(), ctx.user && ctx.user.id); affected = it ? it.id : null; });
      if (affected) ui$.flash = affected;
    }
  };


  /* ------------------------------------------------------------ v2.2 02a: test and UAT cases
   * Drafted by the test design agent as soon as the requirements draft is ready. The QA Lead approves the cases and expected results,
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
  function casesTeaser(ctx) {
    var saved=RM.latestCaseVersion(ctx.sys), n=saved?{scenarios:saved.groups.reduce(function(sum,x){return sum+x.scenarios.length;},0),cases:RM.caseItems(saved).length}:RM.caseCounts(ctx.sys), state = RM.casesState(ctx.sys), drafted = !!saved;
    var line = !drafted ? 'Current case-set preparation is pending.' : !state.current ? 'Case set needs a refreshed input basis.' : RM.currentCasesApproval(ctx.sys) ? 'Expected results are locked for the current approved case set.' : 'Proposed cases need human review and named approval.';
    return h`<section class="p-requirements-section" aria-label="Test and UAT cases">
      <div class="p-requirements-section__head"><div><h2 class="p-requirements-section__title">Test and UAT cases${drafted ? h`<span class="p-requirements-section__count">${n.cases}</span>` : ''}</h2>
        <p class="p-requirements-section__meta">${drafted ? U.plural(n.scenarios, 'draft scenario') + ' · ' + U.plural(n.cases, 'draft case') + ' · ' : ''}${line}</p></div>
        ${approvalCurrent(ctx) ? ui().button({ label: 'View test cases', variant: 'secondary', size: 'sm', iconRight: 'arrow-right', href: ctx.nav.href('requirements', { sys: ctx.sys.id, view: 'cases' }) }) : ''}</div>
    </section>`;
  }
  function openCaseSheet(ctx, id) {
    var selected=caseUI.version || (RM.latestCaseVersion(ctx.sys)||{}).number;
    var v=(ctx.sys.requirements&&ctx.sys.requirements.cases&&ctx.sys.requirements.cases.versions||[]).filter(function(x){return x.number===selected;})[0];
    if(!v&&AIAE.preview) {v={number:'Reference preview',groups:RM.draftCaseGroups(ctx.sys)};selected=v.number;}
    var approved=ctx.sys.requirements&&ctx.sys.requirements.cases&&ctx.sys.requirements.cases.approvals&&ctx.sys.requirements.cases.approvals[selected];
    var req=v&&(approved?approved.groups:v.groups).filter(function(x){return x.reqId===id;})[0];
    if (!req) return;
    var groups = req.scenarios, current=RM.latestCaseVersion(ctx.sys)&&selected===RM.latestCaseVersion(ctx.sys).number;
    var cases = ctx.sys.requirements&&ctx.sys.requirements.cases;
    var selectedApproved=!!(cases&&cases.approvals&&cases.approvals[selected]);
    var reviews=selectedApproved?(cases.approvals[selected].reviews||{}):(cases&&cases.reviewsByVersion?cases.reviewsByVersion[selected]||{}:{});
    ui().sheet.open({
      title: req.reqId + ' · ' + req.reqTitle,
      description: 'Case Set Version '+selected+' · '+groups.length+' scenario proposals. Expected results require human review.'+(selectedApproved?' This approved version is read-only.':''),
      width: 640, secondary: 'Close',
      body: h`<div class="p-reqcases-scenarios">${groups.map(function (group, groupIndex) {
        return h`<details class="p-reqcases-scenario"${groupIndex === 0 ? ' open' : ''}><summary><span class="p-reqcases-scenario__id">${group.id}</span><strong>${group.title}</strong><span>${group.cases.length} cases ${icon('chevron-down', { size: 16 })}</span></summary>
          <div class="p-reqcases-scenario__cases">${group.cases.map(function (testCase, caseIndex) {
            return h`<details class="p-reqcases-case" data-type="${testCase.caseType}"${groupIndex === 0 && caseIndex === 0 ? ' open' : ''}><summary><span class="p-reqcases-case__labels"><span class="p-reqcases-case__type">${testCase.caseLabel}</span><code class="p-reqcases-case__id">${testCase.testId}</code></span><strong>${testCase.title}</strong>${icon('chevron-down', { size: 16 })}</summary>
              <div class="p-reqcases-case__body"><p><strong>Preconditions:</strong> ${testCase.preconditions||'Not recorded'}</p><p><strong>Inputs:</strong> ${testCase.inputs||'Not recorded'}</p>
              <div class="p-reqcases-case__steps"><h4>Steps</h4>${Array.isArray(testCase.steps)&&testCase.steps.length?h`<ol>${testCase.steps.map(function(step){return h`<li>${step}</li>`;})}</ol>`:h`<p>No action steps recorded for this case version. Review the case on Requirements.</p>`}</div>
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
        <label>Test data references, if recorded · human entered and unverified<input name="testDataRefs" value="${(item.testDataRefs||[]).join(', ')}" placeholder="Record dataset or fixture IDs to verify later"></label>
        <fieldset><legend>Local UAT scenario references for ${item.reqId} · link only where applicable</legend>${uat.length?uat.map(function(ref){return h`<label><input type="checkbox" name="uatRef" value="${ref.id}"${(item.uatRefs||[]).indexOf(ref.id)!==-1?' checked':''}> ${ref.id} · ${ref.title}</label>`;}):h`<p>No local UAT scenario is mapped to this requirement. Keep supplied-pack coverage pending.</p>`}</fieldset>
        <div class="p-reqcases-editor__pair"><label>Pending owner<select name="pendingOwner"><option value="">Not recorded</option>${people.map(function(p){return h`<option value="${p.id}"${item.pending&&item.pending.ownerId===p.id?' selected':''}>${p.name}</option>`;})}</select></label>
        <label>Next action<input name="pendingAction" value="${item.pending&&item.pending.action||''}" placeholder="Confirm missing source or test data"></label></div>
        <div class="p-reqcases-editor__actions"><button type="submit" class="c-btn c-btn--primary">Save new version</button><button type="button" class="c-btn c-btn--secondary" data-action="req-case-cancel-edit">Cancel</button></div>
      </form></section>`;
  }
  function casesSubtitle(ctx) {
    if (!ctx.sys) return '';
    return 'Review case inputs and expected results before the named reviewers approve this version.';
  }
  function casesReferenceLock() {
    return h`<section class="p-reqcases-protection" data-tour="cases-lock" aria-label="Expected-result protection"><span class="p-reqcases-panel-icon">${icon('lock',{size:20})}</span><div><span class="p-reqcases-eyebrow">EXPECTED-RESULT PROTECTION</span><h2>Approved results stay protected</h2><p>In saved work, approval locks the expected results for one case-set version. A controlled new draft keeps the earlier record and requires fresh review.</p></div>${ui().statusChip({label:'No saved approval',tone:'info'})}</section>`;
  }
  function casesReferenceDecision() {
    return h`<section class="p-reqcases-decision p-reqcases-decision--reference" data-tour="cases-decision" aria-label="Reference case-set review"><div class="p-reqcases-decision__head"><div><span class="p-reqcases-eyebrow">NAMED HUMAN REVIEW</span><h2>Two reviews. One agreed version.</h2><p>In saved work, both reviewers approve the same current case set before Data sources can continue.</p></div>${ui().statusChip({label:'Reference only',tone:'info'})}</div><div class="p-reqcases-reviewers"><div class="p-reqcases-reviewer"><span class="p-reqcases-reviewer__icon">${icon('check-square',{size:20})}</span><div class="p-reqcases-reviewer__body"><h3>QA Lead</h3><p>Reviews case coverage and expected results.</p><span class="p-reqcases-reviewer__state">Named sign-off required in saved work</span></div></div><div class="p-reqcases-reviewer"><span class="p-reqcases-reviewer__icon">${icon('user',{size:20})}</span><div class="p-reqcases-reviewer__body"><h3>Business Owner</h3><p>Confirms the expected business outcomes.</p><span class="p-reqcases-reviewer__state">Named sign-off required in saved work</span></div></div></div><p class="p-reqcases-reference-note">${icon('info',{size:14})}<span>This preview has no current saved case-set version or sign-off.</span></p></section>`;
  }
  function casesReferenceUat() {
    return h`<section class="p-reqcases-uat p-reqcases-uat--reference" data-tour="uat-draft" aria-label="UAT planning reference"><span class="p-reqcases-panel-icon">${icon('file-text',{size:20})}</span><div class="p-reqcases-uat__text"><span class="p-reqcases-eyebrow">PLANNING TO EXECUTION</span><h2>Prepare a UAT planning sheet</h2><p>A saved case-set version can provide draft planning rows. These reference proposals are not executed results and do not replace MetLife’s separate supplied 58-case UAT pack.</p></div>${ui().statusChip({label:'Not executed',tone:'warning'})}</section>`;
  }
  function casesGateBar(ctx) {
    var state=RM.caseApprovalState(ctx.sys,null,null),v=RM.latestCaseVersion(ctx.sys),g=casesGate(ctx),old=caseUI.version&&v&&caseUI.version!==v.number;
    var people=state.people||{}, approved=RM.currentCasesApproval(ctx.sys),blocked=state.reasons.length&&!approved;
    return h`<section class="p-reqcases-decision" data-tour="cases-decision" aria-label="Case-set decisions"><div class="p-reqcases-decision__head"><div><span class="p-reqcases-eyebrow">CASE-SET DECISION</span><h2>Review and sign off</h2><p>${approved?'Approved Case Set Version '+v.number+' is current. Expected results are locked for this version.':old?'Historical versions are read-only. Select the current version to review or sign.':v?'Review the current case set before recording the named decisions.':'Prepare a current case-set version before requesting review.'}</p></div>${ui().statusChip({label:approved?'Approved':old?'Historical version':v?'Review pending':'Not prepared',tone:approved?'success':old?'info':'warning'})}</div>
      ${blocked?h`<details class="p-reqcases-review-items"><summary><span>${icon('alert-triangle',{size:17})}<span><strong>${state.reasons.length} review ${state.reasons.length===1?'item':'items'} to resolve</strong><span>See what needs attention before sign-off.</span></span></span>${icon('chevron-down',{size:16})}</summary><ul>${state.reasons.slice(0,12).map(function(reason){return h`<li>${reason}</li>`;})}</ul>${state.reasons.length>12?h`<p>And ${state.reasons.length-12} more case items.</p>`:''}</details>`:''}
      <div class="p-reqcases-reviewers">${['qaLead','businessOwner'].map(function(role){var sign=g.signoffs&&g.signoffs[role],id=people[role],signed=v&&sign&&sign.version===v.number;return h`<div class="p-reqcases-reviewer"><span class="p-reqcases-reviewer__icon">${icon(role==='qaLead'?'check-square':'user',{size:20})}</span><div class="p-reqcases-reviewer__body"><h3>${role==='qaLead'?'QA Lead':'Business Owner'}</h3><p>${id?personOf(id).name:'Reviewer not assigned'}</p><span class="p-reqcases-reviewer__state">${signed?'Signed for Version '+v.number:v?'Waiting for this version’s decision':'A current case set is required'}</span>
        ${v&&!approved&&!old&&ctx.user&&ctx.user.id===id&&!sign&&state.ok?ui().button({label:'Sign as '+(role==='qaLead'?'QA Lead':'Business Owner'),variant:'primary',size:'sm',action:'req-cases-sign',data:{role:role,version:v.number}}):''}</div>${ui().statusChip({label:signed?'Recorded':'Pending',tone:signed?'info':'neutral'})}</div>`;})}</div>
      ${v&&!approved&&!old&&state.ok||approved?h`<div class="p-reqcases-decision__actions">${v&&!approved&&!old&&state.ok?ui().button({label:'Request named review',variant:'secondary',size:'sm',action:'req-cases-request'}):''}${approved?ui().button({label:'Continue to Data sources',variant:'primary',size:'sm',href:ctx.nav.stageHref(ctx.sys,'data')}):''}</div>`:''}
    </section>`;
  }
  function renderCases(ctx) {
    if (caseUI.projectId !== ctx.sys.id) { caseUI.projectId=ctx.sys.id; caseUI.version=null; caseUI.edit=null; caseUI.refresh=null; }
    if (ctx.sim === 'loading') return h`<div class="p-reqcases">${ui().skeleton({ kind: 'tiles', count: 4 })}${ui().skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'documents', boxed: true, title: 'No test cases yet', body: 'AIAE drafts the test and UAT cases as soon as the requirements draft is ready.' });
    if (ctx.sim === 'error') return ui().errorState({ title: 'The test cases didn’t load', body: 'Your work is saved. Try again.', retryAction: 'req-retry' });
    var drafted = casesDrafted(ctx);
    if (!drafted) {
      var job = casesJob(ctx);
      var blocked=RM.readiness(ctx.sys),legacy=RM.latestVersion(ctx.sys)&&RM.latestVersion(ctx.sys).legacy;
      if(AIAE.preview){var proposals=RM.draftCaseGroups(ctx.sys);return h`<div class="p-reqcases">${ui().banner({tone:'info',title:'Reference case proposals · Read only',body:'In this preview the proposals are shown for explanation. They are not a saved current case-set version or approval.'})}${casesReferenceLock()}<section data-tour="cases-list" aria-label="Reference cases by requirement"><div class="p-reqcases-grid">${proposals.map(function(req){return h`<button type="button" class="p-reqcases-tile" data-action="req-open-cases" data-req="${req.reqId}">${ui().reqChip(req.reqId)}<strong>${req.reqTitle}</strong><span>${req.scenarios.length} scenarios · ${RM.caseItems({groups:[req]}).length} proposed cases</span></button>`;})}</div></section>${casesReferenceDecision()}${casesReferenceUat()}</div>`;}
      return h`<div class="p-reqcases" aria-live="polite">${ui().banner({ tone: blocked.length || legacy || job.status === 'failed' ? 'warning' : 'ai', title: legacy ? 'Earlier case state has an unknown basis' : blocked.length ? 'Case drafting is waiting for current inputs' : job.status === 'failed' ? 'The test cases could not be drafted' : job.status === 'done' ? 'Prepare a current case set' : 'Drafting the test and UAT cases', body: legacy ? 'Save a current requirements version before preparing a case set. Earlier flags do not count as case-set approval.' : blocked[0] || job.error || 'The test design agent proposes cases from the current requirements draft. Human review is still required.' })}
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
    return h`<div class="p-reqcases">
      <div class="p-reqcases-lock-target" data-tour="cases-lock">${lock}</div>
      ${!selectedApproved&&/Change request recorded/.test(selected.reason||'')?ui().banner({tone:'warning',title:'Case correction still needed',body:'The change request opened a new draft. Its expected results were copied for human correction and need renewed review.'}):''}
      <div class="p-reqcases-version"><strong>Case-set history</strong>${versions.map(function(x){return ui().button({label:'Version '+x.number+(x.number===latest.number?' · Current':' · Historical'),variant:x.number===selected.number?'primary':'secondary',size:'sm',action:'req-case-version',data:{version:x.number}});})}${selected.number>1?ui().button({label:'Compare with previous',variant:'tertiary',size:'sm',action:'req-case-compare'}):''}${locked&&!old?ui().button({label:'Create new draft',variant:'secondary',size:'sm',action:'req-case-new-draft'}):''}<span>${n.requirements} requirements · ${n.scenarios} scenarios · ${n.cases} proposed cases · ${items.filter(function(x){return x.uatRefs&&x.uatRefs.length;}).length} linked to local UAT scenario rows; supplied 58-case pack remains unmapped</span></div>
      ${stale&&!old?ui().banner({tone:'warning',title:'Case set is stale',body:'Requirements approval or inputs changed. Refresh into a new case-set version while retaining recorded edits and history.'}):''}
      ${stale&&!old&&RM.currentRequirementsApproval(ctx.sys)?ui().button({label:'Refresh from approved requirements',variant:'secondary',action:'req-case-refresh'}):''}
      ${caseUI.refresh&&caseUI.refresh.projectId===ctx.sys.id?h`<section class="p-reqcases-editor" aria-label="Refresh preview"><h2>Preview refreshed case set</h2><p>Keep existing cases and human wording for unchanged requirements. Bind a new draft to Requirements Version ${RM.latestVersion(ctx.sys).number}; earlier case sets and reviews remain in history.</p><p>New requirement groups proposed: ${caseUI.refresh.added.join(', ')||'None'}. Removed groups kept in history: ${caseUI.refresh.removed.join(', ')||'None'}. Review every new case before approval.</p><div class="p-reqcases-editor__actions">${ui().button({label:'Create refreshed draft',variant:'primary',action:'req-case-apply-refresh'})}${ui().button({label:'Cancel',variant:'secondary',action:'req-case-cancel-refresh'})}</div></section>`:''}
      ${old?ui().banner({tone:'info',title:'Historical version · Read only',body:'Expected results and case decisions here remain as saved.'}):''}
      ${caseEditor(ctx)}
      <ul class="p-reqcases-coverage" aria-label="Case types">${RM.CASE_TYPES.map(function(x){return h`<li><strong>${items.filter(function(it){return it.caseType===x.key;}).length}</strong><span>${x.label}</span></li>`;})}</ul>
      <section data-tour="cases-list" aria-label="Test cases by requirement"><div class="p-reqcases-grid">${tiles}</div></section>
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

  AIAE.page('requirements', {
    stage: 'requirements', requiresSystem: true, layout: 'dashboard', stageLock: false,
    title: function (ctx, view) { return view === 'cases' ? 'Test and UAT cases' : 'Requirements - Review and approval'; },
    subtitle: function (ctx, view) {
      if (!ctx.sys) return '';
      if (view === 'cases') return casesSubtitle(ctx);
      return 'Review the business rules, expected results, source evidence and required decisions.';
    },
    headerActions: function (ctx) {
      if (!ctx.sys || ctx.sim) return '';
      if (ctx.view === 'cases') return '';
      return h`${ui().statusChip(approvalCurrent(ctx) ? {label:'Approved · Version '+currentVersion(ctx),tone:'success'} : {label:'Draft · Version '+currentVersion(ctx),tone:'warning'})}${ui().button({ label: 'Context package', icon: 'layers', variant: 'tertiary', size: 'sm', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'documents' }) })}`;
    },
    views: {
      review: { label: 'Review & approve', render: render, mount: mount },
      cases: {
        label: 'Test cases',
        title: function () { return 'Test and UAT cases'; },
        subtitle: casesSubtitle,
        status: function (ctx) { return RM.currentCasesApproval(ctx.sys) ? 'done' : 'current'; },
        locked: function (ctx) {
          if (ctx.sim || !ctx.sys) return null;
          if (AIAE.preview) return null;
          if (!ctx.sys.gates.context || ctx.sys.gates.context.status !== 'approved' || baselinePending(ctx)) return 'Test cases are drafted once the requirements draft is ready.';
          return hasDraft(ctx) ? null : 'Test cases are drafted once the requirements draft is ready.';
        },
        render: renderCases, mount: mountCases
      }
    },
    defaultView: function () { return 'review'; },
    actions: actions, forms: forms,
    onLeave: function () { ui$.editing = null; ui$.version = null; caseUI.version=null; caseUI.edit=null; caseUI.refresh=null; if(caseDraftListener){document.removeEventListener('input',syncCaseDraft,true);document.removeEventListener('change',syncCaseDraft,true);caseDraftListener=false;} }
  });
})();
