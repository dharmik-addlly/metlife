/* AIAE Lead Nurturing — pages/requirements.js. Owner: package B3.
 * S15 "Check and approve your requirements": generation · document review · inline ambiguities and dependencies · in-document decision.
 * States: normal, sim=loading|empty|error, locked (shell), revising (requirements.revise running), revised (compare),
 * changes requested, approved (banner + Continue to data design + Reopen via editGuard), awaiting another approver, read-only viewer.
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
  var ui$ = { editing: null, flash: null, sheetDone: false, scrolledTo: null };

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
    if (it.status === 'changed') return it.pendingReview ? ui().statusChip({ label: 'Revised by AIAE', tone: 'ai', icon: 'sparkles' }) : ui().statusChip({ label: 'Changed', tone: 'warning', icon: 'edit' });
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
    if (job.status === 'failed') return ui().errorState({
      title: 'Requirements could not be prepared',
      body: job.error || 'Your approved Context Package is safe. Try preparing the requirements again.',
      actions: [ui().button({ label: 'Try again', icon: 'refresh', variant: 'primary', action: 'retry-job', data: { job: 'requirements.generate' } })]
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
    var c = content(ctx);
    var s = c.summary || {};
    var facts = (s.facts || []).map(function (f) { return f.label === 'Goal' && ctx.sys.goal ? { label: f.label, value: ctx.sys.goal } : f; });
    return h`<details class="p-requirements-section p-requirements-summary-wrap" id="p-req-sec-summary" open>
      <summary class="p-requirements-summary-toggle"><span>Scope summary</span>${icon('chevron-down', { size: 14 })}</summary>
      <div class="p-requirements-summary">
        <div class="p-requirements-summary__head">
          <h2 class="p-requirements-section__title" id="p-req-sec-summary-h">Scope</h2>
          ${ui().tag({ kind: 'ai', label: 'Drafted by AIAE' })}
        </div>
        <p class="p-requirements-summary__body">${s.body}</p>
        <dl class="p-requirements-summary__facts">${facts.map(function (f) { return h`<div><dt>${f.label}</dt><dd>${f.value}</dd></div>`; })}</dl>
        <div class="p-requirements-cites"><span class="p-requirements-cites__label">Built from</span>${cites(s.cites)}</div>
      </div>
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
      <div class="p-requirements-req__rule"><span class="p-requirements-req__detail-label">Business rule</span><p class="p-requirements-req__statement">${it.statement}</p></div>
      <div class="p-requirements-req__reason"><span class="p-requirements-req__detail-label">Why it matters</span><p>${businessReason(ctx, it)}</p></div>
      <div class="p-requirements-req__check"><span class="p-requirements-req__checkicon" aria-hidden="true">${icon('check-square', { size: 16 })}</span><div><span class="p-requirements-req__checklabel">How this will be verified</span><p>${it.acceptance}</p></div></div>
      ${dependencyBlock(ctx, it)}
      ${ambiguityBlock(ctx, it, opts)}
      ${revised}${notes}`;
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
      ${e.rewritten ? ui().banner({ tone: 'ai', title: 'Rewritten by AIAE', body: 'Plainer wording with the same meaning. Check it before you save.' }) : ''}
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
    var open = qs.filter(function (q) { return q.status === 'open'; });
    var total = qs.length;
    var resolved = total - open.length;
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
    var answered = qs.filter(function (q) { return q.status !== 'open'; });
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
    if (g.status === 'approved') {
      out.push(ui().banner({
        tone: 'success', className: 'p-requirements-banner',
        title: 'Approved by ' + AIAE.model.personName(g.approvedBy) + ' · Version ' + (g.version || 1) + ' · ' + U.fmtDate(g.approvedAt, ctx.sys.market),
        body: 'These requirements are locked. Data design is unlocked, so AIAE can map your lead data next.',
        actions: [ui().button({ label: 'Continue to data design', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(ctx.sys, 'data') })]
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
  function gateBar(ctx, inline) {
    var n = RM.counts(ctx.sys);
    var c = content(ctx);
    var summary = n.pending === 0 && n.open === 0
      ? 'Ready for approval · approving unlocks data design'
      : n.reviewed + ' of ' + U.plural(n.total, 'requirement') + ' reviewed' + (n.open ? ' · ' + U.plural(n.open, 'open question') : '');
    return ui().gateBar(ctx, GATE, {
      inline: !!inline,
      className: inline ? 'p-requirements-approval' : '',
      summary: summary,
      primaryLabel: 'Approve & continue to Data',
      secondaryLabel: 'Request changes',
      directApprove: true,
      afterApprove: function (approvalCtx, result) {
        if (!result || !result.approved) return;
        AIAE.jobs.start(approvalCtx.sys.id, 'data.prepare');
        setTimeout(function () {
          window.location.href = approvalCtx.nav.href('data', { sys: approvalCtx.sys.id, view: 'sources' });
        }, 180);
      },
      readiness: [
        { label: n.pending === 0 ? 'All ' + n.total + ' requirements reviewed' : n.reviewed + ' of ' + n.total + ' requirements reviewed', ok: n.pending === 0 },
        { label: n.open === 0 ? 'Open questions resolved' : U.plural(n.open, 'open question') + ' to resolve', ok: n.open === 0 }
      ],
      approveConfirm: {
        body: 'Check that the ' + n.total + ' requirements and their acceptance checks are right. After you approve, any change needs a new approval.',
        startsNext: [c.approvesUnlock || 'Data design unlocks.']
      },
      targets: targetOptions(ctx),
      tour: 'decision-bar'
    });
  }

  /* ------------------------------------------------------------ views */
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
    if (generationPending(ctx) || !hasDraft(ctx)) return generationView(ctx);
    var c = content(ctx);
    var items = RM.active(ctx.sys);
    var ro = readOnlyReason(ctx);
    var approved = isApproved(ctx);
    var tourId = ctx.params.req && RM.findItem(ctx.sys, ctx.params.req) ? ctx.params.req : (items[0] && items[0].id);
    var n = RM.counts(ctx.sys);
    var opts = { readOnly: ro, approved: approved, tourId: tourId, highlight: ctx.params.req || null };
    return h`${banners(ctx)}
      <article class="p-requirements-document">
        ${summaryCard(ctx)}
        <section class="p-requirements-section" id="p-req-sec-functional" aria-labelledby="p-req-sec-functional-h">
          <div class="p-requirements-section__head">
            <div><h2 class="p-requirements-section__title" id="p-req-sec-functional-h">Requirements<span class="p-requirements-section__count">${n.total}</span></h2><p class="p-requirements-section__meta">${n.reviewed} reviewed · ${n.open ? U.plural(n.open, 'decision') + ' needed' : 'No unresolved decisions'}</p>${n.open ? h`<p class="p-requirements-section__explain">A decision is needed when the approved sources do not define one clear rule. Resolve it before approval so AIAE knows exactly what to build and test.</p>` : ''}</div>
            <div class="p-requirements-section__progress">${ui().progressBar(n.total ? n.reviewed / n.total * 100 : 0, { label: 'Requirements reviewed', size: 4 })}<span>${n.reviewed} of ${n.total}</span></div>
          </div>
          <div class="p-requirements-cards">${items.map(function (it) { return reqCard(ctx, it, opts); })}</div>
        </section>
        <details class="p-requirements-support"><summary><span>Supporting requirements</span><span class="u-subtle">Non-functional, measures and assumptions</span>${icon('chevron-down', { size: 14 })}</summary>
          ${listSection('p-req-sec-nfr', 'Non-functional requirements', c.nonFunctional, 'nfr', opts)}
          ${listSection('p-req-sec-measures', 'Success measures', c.measures, 'measure', opts)}
          ${listSection('p-req-sec-assumptions', 'Assumptions to confirm', c.assumptions, 'assumption', opts)}
        </details>
        ${gateBar(ctx, true)}
      </article>`;
  }
  function mount(ctx, el) {
    if (ctx.sim) return;
    if (generationPending(ctx) || !hasDraft(ctx)) {
      var generate = generationJob(ctx);
      if (generate.status === 'idle') AIAE.jobs.start(ctx.sys.id, 'requirements.generate');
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
    ui$.editing = { id: id, title: it.title, statement: it.statement, acceptance: it.acceptance, rewritten: false };
    ctx.rerender();
    setTimeout(function () { var f = document.getElementById('p-req-edit-statement'); if (f) { try { f.focus({ preventScroll: true }); } catch (e) { f.focus(); } } }, 30);
  }
  var actions = {
    'req-retry': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
    'req-review': function (ctx, el) {
      var id = el.dataset.req;
      commit(ctx, 'Requirement reviewed', function (sys) { var it = RM.findItem(sys, id); if (it) { it.status = it.status === 'changed' ? 'changed' : 'reviewed'; it.pendingReview = false; } });
      var n = RM.counts(AIAE.store.sys(ctx.sys.id));
      AIAE.a11y.announce(id + ' marked as reviewed. ' + n.reviewed + ' of ' + n.total + ' reviewed.');
      if (n.pending === 0 && n.open === 0) ui().toast({ tone: 'success', title: 'All ' + n.total + ' requirements reviewed', text: 'You can approve them in the decision bar.' });
    },
    'req-unreview': function (ctx, el) {
      var id = el.dataset.req;
      commit(ctx, 'Requirement back to draft', function (sys) { var it = RM.findItem(sys, id); if (it) { if (it.status === 'changed') it.pendingReview = true; else it.status = 'drafted'; } });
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
      AIAE.a11y.announce('AIAE rewrote ' + id + '. Check the wording before you save.');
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
      guardEdit(ctx, id).then(function (ok) {
        if (!ok) return;
        commit(AIAE.ctx(), 'Duplicate ' + id, function (sys, r) {
          var it = RM.findItem(sys, id);
          if (!it) return;
          newId = RM.nextId(sys);
          var copy = U.clone(it);
          copy.id = newId; copy.title = it.title + ' (copy)'; copy.status = 'drafted'; copy.pendingReview = false; copy.revisedFrom = null; copy.revisedBy = null; copy.revisionNote = null; copy.notes = []; copy.origin = 'copy';
          delete copy._base_statement; delete copy._base_acceptance;
          r.items.splice(r.items.indexOf(it) + 1, 0, copy);
        });
        if (newId) { ui$.flash = newId; ui().toast({ tone: 'success', title: newId + ' added', text: 'A copy of ' + id + ' to edit. It needs a review like the others.' }); }
      });
    },
    'req-remove': function (ctx, el) {
      var id = el.dataset.req;
      var it = RM.findItem(ctx.sys, id);
      if (!it) return undefined;
      return ui().confirm({ title: 'Remove ' + id + '?', body: '“' + it.title + '” will no longer be part of this lead nurturing system. You can undo this right after.', confirmLabel: 'Remove requirement', tone: 'danger' }).then(function (ok) {
        if (!ok) return;
        commit(AIAE.ctx(), 'Remove ' + id, function (sys) { var x = RM.findItem(sys, id); if (x) x.removed = true; });
        ui().toast({ tone: 'info', title: id + ' removed', text: 'It no longer counts toward approval.', action: { label: 'Undo', action: 'req-restore', data: { req: id } } });
      });
    },
    'req-restore': function (ctx, el) {
      var id = el.dataset.req;
      commit(ctx, 'Restore ' + id, function (sys) { var x = RM.findItem(sys, id); if (x) x.removed = false; });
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
          commit(AIAE.ctx(), 'Revision reviewed', function (sys) { var x = RM.findItem(sys, id); if (x) x.pendingReview = false; });
          return true;
        }
      });
    },
    'req-answer': function (ctx, el) {
      var q = el.dataset.q, v = el.dataset.value;
      var affected = null;
      commit(ctx, 'Answer question', function (sys) { var it = RM.answer(sys, AIAE.content(sys, 'requirements'), q, v, null); affected = it ? it.id : null; });
      if (affected) { ui$.flash = affected; AIAE.a11y.announce('Answer saved. ' + affected + ' was updated.'); }
    },
    'req-skip': function (ctx, el) {
      var q = el.dataset.q;
      commit(ctx, 'Skip question', function (sys) { RM.skip(sys, q); });
      AIAE.a11y.announce('Question skipped. You can answer it later.');
    },
    'req-q-reopen': function (ctx, el) {
      var q = el.dataset.q;
      var qc = RM.questionContent(content(ctx), q);
      commit(ctx, 'Reopen question', function (sys) {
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
    'req-save': function (ctx, form, data) {
      var id = form.getAttribute('data-req');
      var title = String(data.title || '').trim(), statement = String(data.statement || '').trim(), acceptance = String(data.acceptance || '').trim();
      if (!title || !statement || !acceptance) {
        ui().toast({ tone: 'warning', title: 'Fill in every part', text: 'A requirement needs a title, the requirement and an acceptance check.' });
        return;
      }
      var changed = false;
      commit(ctx, 'Edit ' + id, function (sys) {
        var it = RM.findItem(sys, id);
        if (!it) return;
        changed = it.title !== title || it.statement !== statement || it.acceptance !== acceptance;
        if (!changed) return;
        if (!it.revisedFrom || it.revisedBy === 'ai') it.revisedFrom = RM.snapshot(it);
        it.title = title; it.statement = statement; it.acceptance = acceptance;
        it.status = 'changed'; it.pendingReview = false; it.revisedBy = 'user'; it.revisionNote = null;
        delete it._base_statement; delete it._base_acceptance;
      });
      ui$.editing = null;
      ui$.flash = id;
      ctx.rerender();
      ui().toast(changed ? { tone: 'success', title: id + ' updated', text: 'Your change is saved in the Version 1 draft.' } : { tone: 'info', text: 'Nothing changed in ' + id + '.' });
    },
    'req-answer-text': function (ctx, form, data) {
      var q = form.getAttribute('data-q');
      var text = String(data.answer || '').trim();
      if (!text) { var inp = form.querySelector('input'); if (inp) inp.focus(); return; }
      var affected = null;
      commit(ctx, 'Answer question', function (sys) { var it = RM.answer(sys, AIAE.content(sys, 'requirements'), q, null, text); affected = it ? it.id : null; });
      if (affected) ui$.flash = affected;
    }
  };

  AIAE.page('requirements', {
    stage: 'requirements', requiresSystem: true, layout: 'dashboard',
    title: function () { return 'Review requirements'; },
    subtitle: function (ctx) {
      if (!ctx.sys) return '';
      if (generationPending(ctx)) return 'Preparing requirements from the approved Context Package.';
      var n = RM.counts(ctx.sys);
      if (isApproved(ctx)) return 'These ' + n.total + ' requirements are approved and locked. Data design is unlocked.';
      return n.total + ' draft requirements. Approval unlocks Data.';
    },
    headerActions: function (ctx) {
      if (!ctx.sys || ctx.sim) return '';
      var art = AIAE.lifecycle.artifact(ctx.sys, 'art-requirements');
      return h`${art ? ui().statusChip(art.status === 'approved' ? 'approved' : { label: 'Draft · Version ' + (art.version || 1), tone: 'ai' }) : ''}${ui().button({ label: 'Context package', icon: 'layers', variant: 'tertiary', size: 'sm', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'documents' }) })}`;
    },
    views: { review: { label: 'Review & approve', render: render, mount: mount } },
    defaultView: function () { return 'review'; },
    actions: actions, forms: forms,
    onLeave: function () { ui$.editing = null; }
  });
})();
