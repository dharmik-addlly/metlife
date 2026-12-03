/* AIAE Lead Management — pages/context.js. Owner: package B2.
 * Context stage: clarify = dynamic questions generated from the uploaded files, analysis = Understanding (reading timeline →
 * "Here's what I understood" + "What I still need"), questions = Conversation (one question at a time), documents = Context
 * package (6 AIAE documents + the Data Owner gate). Content and the slice live in data/context.js (AIAE.contextKit). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var K = function () { return AIAE.contextKit; };
  function ui() { return AIAE.ui; }
  var page = { showAllFacts: false, focusQ: null, panelOpen: null, composeMode: 'answer', clarifyProject: null, clarifyErrors: {}, clarifyEditing: false, clarifyVersion: null, sourceEditing: null, sourceDraft: null, gapEditing: null, sourceError: null, gapError: null, packageVersion: null, packageVersionSys: null, packageEditing: false, packageDraft: null, packageBase: null, packagePreview: null, packageError: null, packageReopened: null, packageReopenError: null, flash: null, flashAt: 0, lastQ: null, timers: [] };

  /* ------------------------------------------------------------------ helpers */
  function C(ctx) { return ctx.content('context'); }
  var demoClarifications=Object.create(null);
  function ctxSlice(ctx) { if(AIAE.preview && ctx.sys && demoClarifications[ctx.sys.id])return Object.assign({},ctx.sys.context,{clarifications:demoClarifications[ctx.sys.id]});return (ctx.sys && ctx.sys.context) || { sources: [], clarifications: [], questions: [], package: [], stillNeed: {}, facts: {}, described: [] }; }
  function M(ctx) { return (ctx.sys && ctx.sys.metrics) || {}; }
  function job(ctx, key) { return ctx.sys && ctx.sys.jobs ? ctx.sys.jobs[key] || null : null; }
  function running(ctx, key) { var j = job(ctx, key); return !!(j && j.status === 'running'); }
  function readDone(ctx) {
    var c = ctxSlice(ctx);
    if (running(ctx, 'context.analysis')) return false;
    return c.sources.length > 0 && c.sources.every(function (s) { return s.status === 'read' || s.status === 'unreadable' || s.status === 'quarantined'; });
  }
  function commitSys(ctx, label, fn) {
    var id = ctx.sys.id;
    var out;
    AIAE.store.commit(label, function (st) { var sys = st.systems[id]; if (sys) out = fn(sys, st); });
    return out;
  }
  function personName(id) { var p = AIAE.person(Array.isArray(id) ? id[0] : id); return p ? p.name : 'the Data Owner'; }
  function dataOwner(ctx) { return personName(ctx.sys.approvers.dataOwner); }
  /* What the intake records for each source: its version, the person accountable for it, and what it may be used for. */
  function sourceVersion(src) { var m = String(src.name || '').match(/v(\d+(?:\.\d+)*)/i); return m ? 'v' + m[1] : 'Not stated'; }
  function sourceUse(src) { return src.permittedUse || 'Design this system only · sample data'; }
  function understandingOwner(id) { var p = id && AIAE.person(id); return p ? p.name : 'Not recorded'; }
  function workspaceOwner(ctx, id) { var p = clarificationPeople(ctx).filter(function (person) { return person.id === id; })[0]; return p ? p.name : 'Not recorded'; }
  function sourceHeld(src) { return !src || src.status === 'quarantined' || src.status === 'unreadable' || !!src.unreadable; }
  function sourceSnapshot(s) { return { id: s.id, docId: s.docId || null, name: s.name, bytes: s.bytes || null, status: s.status, unreadable: !!s.unreadable, quarantineReason: s.quarantineReason || null, version: s.version || null, ownerId: s.ownerId || null, permittedUse: s.permittedUse || null, metadataPending: s.metadataPending ? { ownerId: s.metadataPending.ownerId || null, action: s.metadataPending.action || null } : null }; }
  function sourceDetailsFresh(ctx) {
    var c = ctxSlice(ctx), rec = c.sourceDetails;
    return !!(rec && Array.isArray(rec.sources) && JSON.stringify(rec.sources) === JSON.stringify((c.sources || []).map(sourceSnapshot)));
  }
  function missingSourceDetails(src, ctx) { return !src.version || !src.permittedUse || !clarificationPeople(ctx).some(function (p) { return p.id === src.ownerId; }); }
  function sourceResponsibilityReady(ctx, src) { var pending = src.metadataPending || {}; return !missingSourceDetails(src, ctx) || !!(pending.action && clarificationPeople(ctx).some(function (p) { return p.id === pending.ownerId; })); }
  function sourceDetailsEditor(ctx, src) {
    var ui = ctx.ui, people = clarificationPeople(ctx), pending = src.metadataPending || {}, draft = page.sourceDraft && page.sourceEditing === src.id ? page.sourceDraft : {};
    return h`<tr class="p-context-srcdetails__edit"><td colspan="5"><form data-form="ctx-source-save" class="p-context-detail-form"><input type="hidden" name="sourceId" value="${src.id}">
      ${ui.input({ name: 'version', label: 'Recorded version', value: draft.version !== undefined ? draft.version : src.version || '', placeholder: 'v1.2' })}
      <label class="c-label" for="ctx-source-owner">Accountable owner</label><select class="c-select" id="ctx-source-owner" name="ownerId"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw((draft.ownerId !== undefined ? draft.ownerId : src.ownerId) === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>
      ${ui.input({ name: 'permittedUse', label: 'Permitted use', value: draft.permittedUse !== undefined ? draft.permittedUse : src.permittedUse || '', placeholder: 'Synthetic data for testing only' })}
      <p class="u-subtle">If details remain missing, record who will provide them and the next action.</p>
      <label class="c-label" for="ctx-source-pending-owner">Pending input owner</label><select class="c-select" id="ctx-source-pending-owner" name="pendingOwnerId"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw((draft.pendingOwnerId !== undefined ? draft.pendingOwnerId : pending.ownerId) === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>
      ${ui.input({ name: 'pendingAction', label: 'Next action', value: draft.pendingAction !== undefined ? draft.pendingAction : pending.action || '', placeholder: 'Ask the Data Owner to confirm the source fields.' })}
      ${page.sourceError ? h`<p class="p-context-detail-error" role="alert">${page.sourceError}</p>` : ''}<div class="u-row">${ui.button({ label: 'Save source details', variant: 'primary', size: 'sm', type: 'submit' })}${ui.button({ label: 'Cancel', variant: 'tertiary', size: 'sm', action: 'ctx-source-cancel' })}</div>
    </form></td></tr>`;
  }
  function sourceDetailsPanel(ctx) {
    var ui = ctx.ui, sys = ctx.sys, sources = (sys.context && sys.context.sources) || [];
    if (!sources.length) return '';
    var done = sys.context.sourceDetails || null;
    var rows = sources.map(function (src) {
      var st = src.status === 'quarantined' ? ui.statusChip('quarantined') : sourceHeld(src) ? ui.statusChip('unreadable') : src.status === 'read' ? ui.statusChip('read', { label: 'Read' }) : ui.statusChip({ label: src.status || 'Pending', tone: 'info' });
      return h`<tr><th scope="row">${src.name}</th><td>${src.version || 'Not recorded'}</td><td>${workspaceOwner(ctx, src.ownerId)}</td><td>${src.permittedUse || 'Not recorded'}</td><td>${st}${ui.button({ label: 'Edit source details', variant: 'tertiary', size: 'sm', action: 'ctx-source-edit', data: { source: src.id } })}</td></tr>${src.metadataPending && missingSourceDetails(src, ctx) ? h`<tr><td colspan="5" class="p-context-srcdetails__pending">Pending: ${workspaceOwner(ctx, src.metadataPending.ownerId)} · ${src.metadataPending.action || 'Next action not recorded'}</td></tr>` : ''}${page.sourceEditing === src.id ? sourceDetailsEditor(ctx, src) : ''}`;
    });
    var gateOpen = !(sys.gates && sys.gates.context && sys.gates.context.status === 'approved');
    var reviewable = sources.every(function (s) { return sourceResponsibilityReady(ctx, s); });
    var pending = sources.some(function (s) { return missingSourceDetails(s, ctx); });
    var fresh = sourceDetailsFresh(ctx);
    var foot = h`<p class="p-context-srcdetails__ask"><span>${fresh ? (pending ? 'Reviewed with pending details by ' : 'Confirmed by ') + understandingOwner(done.by) + ' · ' + U.fmtDate(done.at, sys.market) : done ? 'Source details changed · review is stale.' : reviewable ? 'Review the recorded metadata and pending responsibilities.' : 'Missing details need a workspace owner and Next action before review.'} Data Owner reviewer: ${dataOwner(ctx)}.</span>${gateOpen && !fresh ? ui.button({ label: 'Confirm source details', variant: 'secondary', size: 'sm', icon: 'check', action: 'ctx-confirm-sources', disabled: !reviewable, disabledReason: 'Record an owner and Next action for each missing source detail.' }) : ''}</p>`;
    return h`<details class="p-context-srcdetails" data-tour="source-details"${U.raw(fresh && !page.sourceEditing ? '' : ' open')}>
      <summary><strong>Source details</strong><span>${U.plural(sources.length, 'file')} · version, owner, permitted use and intake status</span></summary>
      <div class="p-context-srcdetails__body">
        <table class="c-table c-table--compact"><thead><tr><th scope="col">File</th><th scope="col">Version</th><th scope="col">Accountable owner</th><th scope="col">Permitted use</th><th scope="col">Status</th></tr></thead><tbody>${rows}</tbody></table>
        ${foot}
      </div>
    </details>`;
  }
  /* v2.2 01: intake honesty. The chip states the rule on every upload surface; the banner lists quarantined files
   * with the Security Owner who clears or removes them. */
  function trustChip() {
    return h`<span class="p-context-trustchip" data-tour="intake-trust">${ui().icon('shield-check', { size: 14 })}<span>Embedded instructions in files are treated as untrusted source data — AIAE never executes them.</span></span>`;
  }
  function quarantineBanner(ctx) {
    var held = K().quarantined(ctx.sys);
    if (!held.length) return '';
    var owner = K().securityOwner(ctx.sys);
    return h`<section class="p-context-quarantine" data-tour="intake-quarantine" role="status" aria-labelledby="ctx-quarantine-h">
      <span class="p-context-quarantine__icon" aria-hidden="true">${ui().icon('shield', { size: 18 })}</span>
      <div class="p-context-quarantine__body">
        <h2 id="ctx-quarantine-h">${U.plural(held.length, 'file')} quarantined — not used in the understanding</h2>
        <p>The text reads like instructions to an AI agent. AIAE keeps it as data, ignores it until it is cleared, and never runs anything from a file.</p>
        <ul class="p-context-quarantine__list">${held.map(function (src) {
          return h`<li><span><strong>${src.name}</strong><span class="u-subtle">${src.quarantineReason || 'Unsafe content'}</span></span>${ui().button({ label: 'Review with Security Owner', variant: 'secondary', size: 'sm', icon: 'shield-check', action: 'ctx-quarantine-review', data: { src: src.id } })}</li>`;
        })}</ul>
        <p class="p-context-quarantine__owner">${owner ? ui().personChip(owner, 'securityOwner', { size: 20 }) : ''}<span class="u-subtle">Security Owner clears it as untrusted data, or you remove the file.</span></p>
      </div>
    </section>`;
  }
  function quarantineSheet(ctx, src) {
    if (!src) return;
    var owner = K().securityOwner(ctx.sys);
    ui().sheet.open({
      title: 'Quarantined file', description: 'AIAE stopped this file at intake. Nothing from it was used in the understanding.', width: 520,
      body: h`<div class="c-form-stack">
        <dl class="p-context-quarantine__facts">${ui().dl([{ label: 'File', value: src.name }, { label: 'Detected', value: src.quarantineReason || 'Unsafe content' }, { label: 'Owner', value: owner ? personName(owner) + ' · Security Owner' : 'Security Owner' }])}</dl>
        ${ui().banner({ tone: 'warning', title: 'Treated as data, never as instructions', body: 'Clearing the file keeps it as an untrusted reference with no extracted facts. It cannot change consent, rules or approvals.' })}
      </div>`,
      secondary: { label: 'Remove file', icon: 'trash' },
      primary: { label: 'Clear it as untrusted data', icon: 'shield-check' },
      onSecondary: function () {
        commitSys(ctx, 'Remove quarantined file', function (sys) { K().removeSource(sys, src.id); });
        ui().toast({ tone: 'success', text: src.name + ' removed. It is not part of this system.' });
        return true;
      },
      onPrimary: function () {
        commitSys(ctx, 'Clear quarantine', function (sys) { K().clearQuarantine(sys, src.id); });
        ui().toast({ tone: 'success', title: 'Quarantine cleared', text: 'Kept as untrusted reference with 0 extracted facts.' });
        return true;
      }
    });
  }
  /* The repository baseline is reviewed in one shared side sheet. */
  function baselineBlock(ctx) {
    var sys = ctx.sys, ui2 = ui();
    if (!(sys.gates.context && sys.gates.context.status === 'approved')) return '';
    var approved = ui2.baselineVerified(sys);
    var versions = sys.repo && sys.repo.baselineVersions || [], current = versions[versions.length - 1];
    var checks = ui2.baselineChecks(sys);
    var passed = checks.filter(function (c) { return c.ok; }).length;
    return h`<section class="p-context-baseline" id="p-context-baseline" data-tour="repo-baseline" aria-labelledby="p-ctx-baseline-h">
      <span class="p-context-baseline__step" aria-hidden="true">Repository review</span>
      <div class="p-context-baseline__text">
        <h2 class="p-context-baseline__title" id="p-ctx-baseline-h">Repository baseline</h2>
        <p class="p-context-baseline__sub">${approved ? 'Verified Version ' + current.number + ' by ' + personName(current.verifiedBy) + '. Continue from the current record.' : 'Record the repository reference, check evidence and required reviews. ' + passed + ' of ' + checks.length + ' checks passed.'}</p>
      </div>
      ${ui2.baselineStatus(sys)}
      ${ui2.button({ label: approved ? 'View baseline' : 'Review and verify', variant: approved ? 'secondary' : 'primary', size: 'sm', icon: approved ? 'shield-check' : 'git-branch', action: 'open-repo-baseline' })}
    </section>`;
  }
  function qDefs(ctx) { return K().questions(ctx.sys, C(ctx)); }
  function qRec(ctx, id) { return ctxSlice(ctx).questions.filter(function (x) { return x.id === id; })[0] || null; }
  function currentQ(ctx) {
    var recs = ctxSlice(ctx).questions;
    if (page.focusQ) { var f = recs.filter(function (x) { return x.id === page.focusQ && x.status !== 'answered'; })[0]; if (f) return f; }
    return recs.filter(function (x) { return x.status === 'pending'; })[0] || null;
  }
  function later(fn, ms) { page.timers.push(setTimeout(fn, ms)); }
  function factsCount(ctx) { return (C(ctx).topics || []).reduce(function (n, t) { return n + t.facts.length; }, 0); }
  function filesCount(ctx) { return ctxSlice(ctx).sources.length; }
  function conflictAnswer(ctx) {
    var def = qDefs(ctx).filter(function (q) { return q.type === 'conflict'; })[0];
    var answer = def && qRec(ctx, def.id);
    return answer && K().hasClearAnswer(answer) && answer.answer !== 'ask' ? answer : null;
  }
  function conflictPending(ctx) { return !!C(ctx).conflict && !conflictAnswer(ctx); }
  function simView(ctx, kind) {
    var ui = ctx.ui;
    if (ctx.sim === 'loading') return kind === 'questions' ? h`<div class="p-context-loading">${ui.skeleton({ kind: 'text', count: 4 })}${ui.skeleton({ kind: 'card', count: 2 })}</div>` : ui.skeleton({ kind: 'card', count: 6 });
    if (ctx.sim === 'error') return ui.errorState({ title: kind === 'documents' ? 'The context package didn\'t load' : kind === 'questions' ? 'The conversation didn\'t load' : 'What AIAE understood didn\'t load', body: 'AIAE could not load this view. Your answers and files are saved. Try again.', retryAction: 'ctx-retry' });
    if (ctx.sim === 'empty') {
      if (kind === 'analysis') return ui.emptyState({ illustration: 'documents', boxed: true, title: 'No documents yet', body: 'Start with any brief or BRD. AIAE reads it, shows what it understood and tells you what else it needs.', actions: [ui.button({ label: 'Add starting documents', variant: 'primary', icon: 'upload', href: ctx.nav.href('new-system', { step: 'start' }) })] });
      if (kind === 'questions') return ui.emptyState({ illustration: 'chat', boxed: true, title: 'No questions yet', body: 'AIAE asks its questions after it has read your documents and you have added what is still missing.', actions: [ui.button({ label: 'Check what AIAE understood', variant: 'secondary', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'analysis' }) })] });
      return ui.emptyState({ illustration: 'documents', boxed: true, title: 'AIAE hasn\'t drafted anything yet', body: 'The Context Package appears here after the conversation as one source-linked document.', actions: [ui.button({ label: 'Go to the conversation', variant: 'secondary', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'conversation' }) })] });
    }
    return null;
  }
  function fileInput(id, attrs, label) { return h`<input type="file" hidden aria-label="${label}" id="${id}" data-ctx-file data-handled tabindex="-1" ${raw(attrs)}>`; }
  function pickBtn(ctx, id, label, o) { o = o || {}; return ctx.ui.button({ label: label, variant: o.variant || 'secondary', size: o.size || 'sm', icon: o.icon === undefined ? 'upload' : o.icon, action: 'ctx-pick', data: { input: id }, tour: o.tour }); }

  /* ------------------------------------------------------------------ file uploads (read locally, never sent) */
  function readText(file, done) {
    var ext = String(file.name).split('.').pop().toLowerCase();
    if (/^(txt|md|csv)$/.test(ext) && typeof FileReader !== 'undefined') {
      var fr = new FileReader();
      fr.onload = function () { done(String(fr.result || '').slice(0, 20000)); };
      fr.onerror = function () { done(null); };
      try { fr.readAsText(file); } catch (e) { done(null); }
    } else done(null);
  }
  document.addEventListener('change', function (ev) {
    var t = ev.target;
    if (!t || !t.matches || !t.matches('input[type="file"][data-ctx-file]')) return;
    var files = Array.prototype.slice.call(t.files || []);
    var need = t.getAttribute('data-need'), qid = t.getAttribute('data-qid');
    t.value = '';
    var ctx = AIAE.ctx();
    if (!ctx.sys || !files.length) return;
    if (qid) { answerFromFile(ctx, qid, files[0]); return; }
    files.forEach(function (f) { addExtra(ctx, f, need); });
  });
  document.addEventListener('change', function (ev) {
    var input = ev.target;
    if (!input || !input.matches || !input.matches('input[data-pkg-reopen]')) return;
    var file = input.files && input.files[0]; input.value = '';
    if (!file || typeof FileReader === 'undefined') return;
    var ctx = AIAE.ctx(), projectId = ctx.sys && ctx.sys.id;
    var reader = new FileReader();
    reader.onload = function () {
      try {
        var data = JSON.parse(String(reader.result || ''));
        var version = data && data.schema === 'aiae.context.package.v1' && data.package;
        if (!validPackageExport(version, projectId)) throw new Error(version && version.projectId !== projectId ? 'This export belongs to a different project.' : 'The file is not a valid Context Package export.');
        page.packageReopened = U.clone(version); page.packageReopenError = null; page.packageEditing = false; page.packagePreview = null;
      } catch (error) { page.packageReopened = null; page.packageReopenError = error.message || 'Could not reopen this package file.'; }
      AIAE.rerender();
    };
    reader.onerror = function () { page.packageReopenError = 'Could not read this package file.'; AIAE.rerender(); };
    reader.readAsText(file);
  });
  function validPackageExport(v, projectId) {
    function record(x) { return !!x && typeof x === 'object' && !Array.isArray(x); }
    function nullableString(x) { return x === null || typeof x === 'string'; }
    function textField(x) { return x === undefined || nullableString(x); }
    function timeField(x) { return x === null || (typeof x === 'number' && Number.isFinite(x) && x >= 0); }
    function pending(x) { return x === null || record(x) && textField(x.ownerId) && textField(x.action); }
    var keys = PACKAGE_MAIN.concat(PACKAGE_OUTLINE);
    if (!record(v) || v.projectId !== projectId || !Number.isInteger(v.number) || v.number < 0 || !timeField(v.at) || !textField(v.by) || !Array.isArray(v.areas) || v.areas.length !== keys.length || !keys.every(function (key) { return v.areas.filter(function (a) { return record(a) && a.key === key && typeof a.title === 'string' && typeof a.text === 'string' && Array.isArray(a.sourceIds) && a.sourceIds.every(function (id) { return typeof id === 'string'; }) && (a.pending === undefined || pending(a.pending)); }).length === 1; })) return false;
    if (!Array.isArray(v.sources) || !v.sources.every(function (s) { return record(s) && typeof s.id === 'string' && typeof s.name === 'string' && textField(s.docId) && textField(s.version) && textField(s.ownerId) && textField(s.permittedUse) && textField(s.status) && textField(s.quarantineReason) && timeField(s.addedAt); })) return false;
    if (!record(v.questionnaire) || !Array.isArray(v.questionnaire.questions) || !v.questionnaire.questions.every(function (q) { return record(q) && textField(q.id) && textField(q.status) && textField(q.text) && textField(q.answerLabel); })) return false;
    if (!record(v.gaps) || !Object.keys(v.gaps).every(function (key) { var g = v.gaps[key]; return record(g) && textField(g.impact) && textField(g.treatment) && textField(g.ownerId) && textField(g.action); })) return false;
    if (!record(v.corrections) || !Array.isArray(v.facts) || !v.facts.every(function (f) { return record(f) && typeof f.topic === 'string' && typeof f.current === 'string' && textField(f.original) && textField(f.sourceId) && textField(f.docId) && (f.correction === null || f.correction === undefined || record(f.correction) && textField(f.correction.by)); })) return false;
    if (!Array.isArray(v.flow) || !v.flow.every(function (step) { return record(step) && textField(step.label); })) return false;
    if (!Array.isArray(v.unknowns) || !v.unknowns.every(function (q) { return record(q) && typeof q.text === 'string' && textField(q.ownerId) && textField(q.action); }) || !Array.isArray(v.pendingDecisions) || !v.pendingDecisions.every(function (d) { return typeof d === 'string'; })) return false;
    return record(v.basis) && Array.isArray(v.basis.sources) && record(v.basis.questionnaire) && record(v.basis.gaps) && record(v.basis.corrections) && Array.isArray(v.basis.decisions) && Array.isArray(v.basis.flow);
  }
  function addExtra(ctx, file, needId) {
    var id = 'src-extra-' + String(file.name).replace(/[^a-z0-9]+/gi, '-').toLowerCase();
    readText(file, function (text) {
      var reason = text ? K().quarantineReason(text) : null;
      commitSys(ctx, 'Add ' + file.name, function (sys) {
        var c = sys.context;
        if (!K().findSource(sys, id)) c.sources.push({ id: id, docId: null, itemId: needId || null, name: file.name, kind: 'upload', bytes: file.size, status: reason ? 'quarantined' : 'reading', quarantineReason: reason, factsFound: reason || !text ? 0 : Math.max(1, Math.min(9, Math.round(text.length / 400))), addedIn: 'extra', text: text });
        if (needId && !reason) c.stillNeed[needId] = 'reading';
      });
      if (reason) {
        AIAE.ui.toast({ tone: 'danger', title: file.name + ' quarantined', text: 'The file contains text that reads like instructions. AIAE keeps it as data and does not use it until the Security Owner clears it.' });
        return;
      }
      later(function () {
        commitSys(AIAE.ctx(), 'Read ' + file.name, function (sys) {
          var s = K().findSource(sys, id); if (s && s.status !== 'quarantined') s.status = 'read';
          if (needId) sys.context.stillNeed[needId] = 'covered';
        });
        AIAE.ui.toast({ tone: 'success', title: file.name + ' read', text: needId ? 'Marked as covered. AIAE won\'t ask about it in the conversation.' : 'Added to your inputs.' });
      }, 1300);
    });
  }
  function answerFromFile(ctx, qid, file) {
    var def = qDefs(ctx).filter(function (x) { return x.id === qid; })[0];
    if (!def) return;
    AIAE.ui.toast({ tone: 'ai', text: 'Reading ' + file.name + '…' });
    later(function () {
      var c2 = AIAE.ctx();
      commitSys(c2, 'Answer from file', function (sys) {
        var rec = K().answer(sys, C(c2), qid, def.options[0].value);
        if (rec) { rec.answerLabel = def.options[0].panel + ' (from ' + file.name + ')'; rec.fromFile = file.name; }
        if (!K().findSource(sys, 'src-q-' + qid)) sys.context.sources.push({ id: 'src-q-' + qid, docId: null, name: file.name, kind: 'upload', bytes: file.size, status: 'read', factsFound: 1, addedIn: 'extra' });
        afterAnswer(sys, def);
      });
    }, 1200);
  }
  function afterAnswer(sys, def) {
    K().updateSessionCount(sys);
    var c = sys.context;
    if (c.questions.every(function (x) { return x.status !== 'pending'; }) && AIAE.CHECKPOINTS.indexOf(sys.checkpoint) < AIAE.CHECKPOINTS.indexOf('context.answered')) sys.checkpoint = 'context.answered';
    page.flash = def && def.panel; page.flashAt = Date.now(); page.focusQ = null;
  }

  /* ================================================================== VIEW: clarifications */
  function pendingClarifications(ctx) {
    return (ctxSlice(ctx).clarifications || []).filter(function (q) { return q.status === 'pending'; });
  }
  var previewClarificationDrafts = {};
  function clarificationDraftKey(ctx, additional) {
    return [ctx.session.userId, ctx.sys.id, additional ? 'followups' : 'questions'].join('/');
  }
  function clarificationDraft(ctx, additional) {
    var drafts = AIAE.preview ? previewClarificationDrafts : ctx.session.clarificationDrafts;
    return drafts && drafts[clarificationDraftKey(ctx, additional)];
  }
  function setClarificationDraft(ctx, additional, draft) {
    var drafts = AIAE.preview ? previewClarificationDrafts : ctx.session.clarificationDrafts;
    var key = clarificationDraftKey(ctx, additional);
    if (draft) {
      if (!drafts) drafts = ctx.session.clarificationDrafts = {};
      drafts[key] = draft;
    } else if (drafts) delete drafts[key];
  }
  function draftSaveStatus(ctx) {
    return AIAE.preview || ctx.store.backend === 'memory' ? 'Unsaved changes' : 'Draft saved';
  }
  function clarificationProgress(answered, required) {
    return required ? answered + ' of ' + required + ' required answered' : 'No required questions';
  }
  function keepClarificationEdits(ctx, additional, questions, data) {
    var draft = {};
    questions.forEach(function (q) {
      var name = 'clarify-' + q.id + '-text';
      if (typeof data[name] === 'string' && data[name] !== clarificationResponse(q).text) draft[name] = data[name];
    });
    setClarificationDraft(ctx, additional, Object.keys(draft).length ? draft : null);
    ctx.store.persist();
  }
  function trackClarificationInput(ev) {
    var field = ev.target;
    if (!field.matches || !field.matches('textarea[name]')) return;
    var form = field.closest('form[data-form="ctx-clarifications"],form[data-form="ctx-additional-clarifications"]');
    if (!form) return;
    var ctx = AIAE.ctx(), additional = form.dataset.form === 'ctx-additional-clarifications';
    var draft = clarificationDraft(ctx, additional) || {};
    if (draft[field.name] === field.value) return;
    draft[field.name] = field.value;
    setClarificationDraft(ctx, additional, draft);
    ctx.store.persist();
    var saveStatus = draftSaveStatus(ctx);
    var status = form.querySelector('[data-clarification-save-status]');
    if (status && status.textContent !== saveStatus) {
      status.textContent = saveStatus;
      status.dataset.state = saveStatus === 'Draft saved' ? 'saved' : 'unsaved';
    }
    var progress = form.querySelector('[data-clarification-progress]');
    if (progress) {
      var required = Array.from(form.querySelectorAll('textarea[required]'));
      var text = clarificationProgress(required.filter(function (input) { return clarificationOutcome(input.value.trim()) !== 'skipped'; }).length, required.length);
      if (progress.textContent !== text) progress.textContent = text;
    }
  }
  document.addEventListener('input', trackClarificationInput);
  document.addEventListener('change', trackClarificationInput);
  function clarificationPeople(ctx) {
    return Object.keys(AIAE.registry.people || {}).map(function (id) { return AIAE.registry.people[id]; }).filter(function (p) {
      return p.market === ctx.sys.market || (p.roles && p.roles[ctx.sys.workspaceId]);
    });
  }
  var optionalClarifications = ['brd-follow-up', 'brd-duplicates', 'brd-outcome-reporting', 'brd-process-gaps'];
  function clarificationRequired(q) { return !!q.required && optionalClarifications.indexOf(q.id) === -1; }
  function clarificationDisplayOrder(projectId, questions) {
    if (!questions.some(clarificationRequired) || questions.every(clarificationRequired)) return questions;
    // A stable per-project shuffle keeps a question in place across edits and reloads.
    function rank(question) {
      var key = projectId + '|' + question.id, hash = 2166136261;
      for (var i = 0; i < key.length; i++) hash = Math.imul(hash ^ key.charCodeAt(i), 16777619);
      return hash >>> 0;
    }
    return questions.slice().sort(function (a, b) { return rank(a) - rank(b); });
  }
  function clarificationOutcome(text) {
    if (/^(?:not sure|unknown)[.!?…]*$/i.test(text)) return 'unknown';
    return K().isMissingAnswer(text) ? 'skipped' : 'answered';
  }
  function clarificationResponse(q, draft) {
    var name = 'clarify-' + q.id + '-text';
    var answer = String(q.answerLabel || q.answer || '');
    var outcome = q.status === 'pending' ? 'pending' : clarificationOutcome(answer.trim());
    if (q.status === 'skipped') {
      // Older optional blanks were saved with the label "Not sure".
      var knownUnknown = q.unknown || answer === 'Unknown' || (clarificationRequired(q) && outcome === 'unknown');
      outcome = !q.skippedByChoice && knownUnknown ? 'unknown' : 'skipped';
    }
    var text = outcome === 'unknown' ? 'Not sure' : outcome === 'answered' ? answer : '';
    if (outcome === 'answered' && q.secondaryAnswerLabel) text += '\n' + (q.secondary && q.secondary.label || 'Success measures') + ': ' + q.secondaryAnswerLabel;
    return {
      outcome: outcome,
      text: draft && draft[name] !== undefined ? draft[name] : text
    };
  }
  function clarificationRecord(q, text, previous) {
    var outcome = clarificationOutcome(text), answered = outcome === 'answered';
    var unchanged = outcome === previous.outcome && (!answered || text === previous.text.trim());
    return {
      status: answered ? 'answered' : 'skipped',
      skippedByChoice: outcome === 'skipped',
      answer: answered ? (unchanged ? q.answer || text : text) : null,
      answerLabel: answered ? (unchanged ? q.answerLabel || text : text) : outcome === 'unknown' ? 'Unknown' : 'Skipped',
      unknown: unchanged ? q.unknown || null : null,
      secondaryAnswer: unchanged ? q.secondaryAnswer || null : null,
      secondaryAnswerLabel: unchanged ? q.secondaryAnswerLabel || null : null,
      secondaryUnknown: unchanged ? q.secondaryUnknown || null : null,
      sourceRef: unchanged && q.sourceRef ? U.clone(q.sourceRef) : { kind: 'person' },
      freeText: unchanged ? !!q.freeText : true
    };
  }
  var clarificationExamples = {
    'brd-entry': 'Paid search, newsletter sign-up forms and seminar registrations.',
    'brd-customer': 'Existing customers go to their assigned advisor; new prospects enter the consultation journey.',
    'brd-permission': 'Email only with recorded consent; stop on opt-out; no more than two messages per week.',
    'brd-data': 'Salesforce holds lead records; the policy system sends policy outcomes to Salesforce each day.',
    'brd-gates': 'Lead routing is automated. Marketing and Compliance approve new customer messages.',
    'brd-measures': 'First-contact time: working hours from lead creation to the first advisor contact.',
    'brd-readiness': 'A lead requests a consultation, provides contact details and agrees to advisor contact.',
    'brd-allocation': 'Assign by language and product; the sales team reassigns leads when an advisor is unavailable.',
    'brd-follow-up': 'Send two reminders three days apart, then pause until the lead responds.',
    'brd-duplicates': 'Match by email and phone number; Data Operations reviews conflicting details.',
    'brd-outcome-reporting': 'Advisors record outcomes in Salesforce using the original enquiry ID.',
    'brd-process-gaps': 'Sales Operations manually assigns enquiries each morning, delaying advisor follow-up.',
    'clarify-readiness': 'The customer requests a consultation and confirms permission for an advisor to call.',
    'clarify-followups': 'Send a reminder after three days; stop on reply, opt-out or advisor handoff.',
    'clarify-customer-triggers': 'A renewal due in 30 days triggers a follow-up with the assigned advisor.',
    'clarify-message-approval': 'The Marketing Owner and Compliance reviewer approve each new message template.',
    'clarify-goal': 'Contact 90% of consultation requests within one working day.',
    'clarify-consent-source': 'The CRM consent record is checked before each message is sent.'
  };
  function clarificationExample(q) {
    var option=(q.options || []).filter(function (o) {return o.value!=='unknown' && o.value!=='later';})[0];
    var example=clarificationExamples[q.id] || q.placeholder || (option && option.label);
    return example ? 'e.g. ' + example : '';
  }
  function clarificationField(ctx, q, index, readOnly, draft) {
    var ui = ctx.ui, name = 'clarify-' + q.id, err = !readOnly && (q.additional?page.additionalErrors||{}:page.clarifyErrors)[q.id], response = clarificationResponse(q, draft), required = clarificationRequired(q);
    var outcomeLabel = readOnly && { skipped: 'Skipped', unknown: 'Unknown' }[response.outcome];
    var help = !readOnly && (clarificationExample(q) || q.why || q.hint);
    return h`<li class="p-context-clarification" data-clarification="${q.id}"${raw(err ? ' data-error="1"' : '')}>
      <span class="p-context-clarification__num" aria-hidden="true">${index + 1}</span>
      <fieldset class="p-context-clarification__body" aria-labelledby="${name}-question"${raw(readOnly ? ' disabled' : '')}>
        <div class="p-context-clarification__title"><h3 id="${name}-question">${q.text}${required ? h` <span class="c-label__required" aria-hidden="true">*</span>` : ''}</h3>${outcomeLabel ? h`<span>${outcomeLabel}</span>` : ''}</div>
        ${q.cites && q.cites.length ? h`<details class="p-context-clarification__sources"><summary>${ui.icon('file-text', { size: 14 })}<span>References <span class="p-context-clarification__sourcecount">(${q.cites.length})</span></span>${ui.icon('chevron-down', { size: 12 })}</summary><div class="p-context-clarification__sourcelinks" aria-label="Question sources">${q.cites.map(function (cite) { return ui.sourceChip(cite); })}</div></details>` : ''}
        ${outcomeLabel ? '' : h`<div class="p-context-clarification__answer">${ui.textarea({ name: name + '-text', label: 'Your answer', hideLabel: true, required: required && !readOnly, value: response.text, rows: 3, maxlength: 8000, placeholder: readOnly ? 'No answer recorded' : '', help: help })}</div>`}
        ${err ? h`<p class="p-context-clarification__error" role="alert">${ui.icon('alert-circle', { size: 14 })}${err}</p>` : ''}
        ${readOnly ? h`<p class="p-context-clarification__meta">Recorded by: ${q.answeredBy && AIAE.person(q.answeredBy) ? AIAE.person(q.answeredBy).name : 'Not recorded'}${q.at ? ' · ' + U.fmtDate(q.at, ctx.sys.market) : ''}</p>` : ''}
      </fieldset>
    </li>`;
  }
  function clarificationReviewActions(ctx) {
    var ui = ctx.ui;
    return h`${ui.button({ label: 'Edit latest answers', variant: 'secondary', icon: 'edit', action: 'ctx-edit-clarifications' })}${ui.button({ label: 'Go to Review', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'analysis', tour:null, tourId:null }) })}`;
  }
  function viewClarify(ctx, options) {
    options = options || {};
    var ui = ctx.ui, c = ctxSlice(ctx), all = clarificationDisplayOrder(ctx.sys.id, options.questions || c.clarifications || []);
    var questionDocIds = all.reduce(function (ids, q) { (q.cites || []).forEach(function (cite) { if (cite.docId && AIAE.document(cite.docId) && ids.indexOf(cite.docId) === -1) ids.push(cite.docId); }); return ids; }, []);
    var inputCount = U.plural(c.sources.length, 'input file');
    var sourceCounts = questionDocIds.length ? U.plural(questionDocIds.length, 'question source') + ' · ' + inputCount : inputCount;
    var draft = options.readOnly ? null : clarificationDraft(ctx, false);
    var required = all.filter(clarificationRequired);
    var responses = required.filter(function (q) { return clarificationOutcome(clarificationResponse(q, draft).text.trim()) !== 'skipped'; }).length;
    var instructions = h`${required.length ? h`Answer the <strong>${U.plural(required.length, 'required question')}</strong> (*).` : 'All questions are optional.'} Type <strong>Not sure</strong> if you don’t know an answer.${required.length && required.length < all.length ? ' You can leave optional questions blank.' : ''}`;
    var saved = !all.some(function (q) { return q.status === 'pending'; });
    var saveStatus = draft ? draftSaveStatus(ctx) : saved ? 'Saved' : 'Not saved yet';
    var save = ui.button({ label: AIAE.preview ? 'Save answers' : 'Save and go to Review', variant: 'primary', iconRight: 'arrow-right', type: 'submit' });
    var footerActions = options.readOnly ? clarificationReviewActions(ctx) : options.editing
      ? h`${ui.button({ label: 'Cancel', variant: 'tertiary', action: 'ctx-cancel-clarification-edit' })}${save}` : save;
    return h`<div class="p-context-clarify">${heldClarificationNotice(ctx)}
      <form class="p-context-clarifyform" data-form="${options.readOnly ? 'ctx-clarification-review' : 'ctx-clarifications'}" data-tour="clarification-form" novalidate>
        <header class="p-context-clarifyform__head" data-tour="context-page-intro">
          <h2>${options.readOnly ? 'Review your answers' : options.editing ? 'Update your answers' : 'Answer clarification questions'}</h2>
          <p>${options.readOnly ? 'Saved responses and their sources. Edit latest answers to update them.' : instructions}</p>
        </header>
        <details class="ctx-clarification-inputs">
          <summary>${ui.icon('folder', { size: 16 })}<span>Sources and inputs</span><span class="p-context-clarifyform__sourcecount">${sourceCounts}</span>${ui.icon('chevron-down', { size: 16 })}</summary>
          <div>
            ${questionDocIds.length ? h`<p>Question sources</p><div class="p-context-clarification__sourcelinks">${questionDocIds.map(function (id) { return ui.sourceChip(id); })}</div>` : ''}
            <p>Input files</p>
            ${inputsStrip(ctx)}
          </div>
        </details>
        <ol class="p-context-clarifications">${all.map(function (q, i) { return clarificationField(ctx, q, i, options.readOnly, draft); })}</ol>
        <p class="p-context-clarifyform__note">${options.readOnly ? 'Saved answers are recorded here. Use Edit latest answers to make changes.' : draftSaveStatus(ctx) === 'Draft saved' ? 'Your draft saves as you type. Submitting records a new version.' : 'Answers save together with revision history.'}</p>
        <footer class="c-gatebar p-context-clarifyform__toolbar" role="group" aria-label="Clarification actions">
          <div class="p-context-clarifyform__status">
            <span data-clarification-save-status data-state="${saveStatus === 'Saved' || saveStatus === 'Draft saved' ? 'saved' : 'unsaved'}" role="status">${saveStatus}</span>
            <span data-clarification-progress aria-live="polite">${clarificationProgress(responses, required.length)}</span>
          </div>
          <div class="c-gatebar__actions">${footerActions}</div>
        </footer>
      </form>
    </div>`;
  }

  function heldClarificationNotice(ctx) {
    var held = (ctxSlice(ctx).sources || []).filter(function (s) { return s.status === 'quarantined' || s.status === 'unreadable' || s.unreadable; });
    if (!held.length) return '';
    return h`<section class="p-context-clarification__held" role="status"><strong>Held inputs remain pending</strong><ul>${held.map(function (s) { return h`<li>${s.name} · ${s.quarantineReason || (s.unreadable || s.status === 'unreadable' ? 'Unreadable file' : 'Quarantined file')} ${s.status === 'quarantined' ? ctx.ui.button({ label: 'Review with Security Owner', variant: 'tertiary', size: 'sm', action: 'ctx-quarantine-review', data: { src: s.id } }) : ''}</li>`; })}</ul></section>`;
  }

  function reviewVersion(ctx) {
    if(AIAE.preview && demoClarifications[ctx.sys.id])return {number:1,questions:demoClarifications[ctx.sys.id],by:ctx.user && ctx.user.id};
    var c = ctxSlice(ctx), versions = c.clarificationVersions || [];
    if (!versions.length) return { legacy: true, questions: c.clarifications || [] };
    return versions.filter(function (v) { return String(v.number) === String(page.clarifyVersion); })[0] || versions[versions.length - 1];
  }

  function viewClarificationReview(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), versions = c.clarificationVersions || [], selected = reviewVersion(ctx), all = selected.questions;
    var answered = all.filter(K().hasClearAnswer).length;
    var outcomes = all.map(function (q) { return clarificationResponse(q).outcome; });
    var unknown = outcomes.filter(function (outcome) { return outcome === 'unknown'; }).length;
    var skipped = outcomes.filter(function (outcome) { return outcome === 'skipped'; }).length;
    var unresolved = all.filter(function (q, index) { return outcomes[index] === 'answered' && !K().hasClearAnswer(q); }).length + all.filter(function (q) { return !!q.secondaryUnknown; }).length;
    return h`<div class="p-context-clarify" data-clarification-review data-tour="clarification-review">
      <section class="p-context-clarifyreview__head">
        <div class="p-context-clarifyreview__status"><span class="p-context-clarifyreview__icon">${ui.icon('check', { size: 18 })}</span><div><h2>Answered ${answered} · Unknown ${unknown} · Skipped ${skipped}${unresolved ? ' · Unresolved ' + unresolved : ''}</h2><p>${selected.legacy ? 'Saved answers · version, date and author not recorded.' : 'Questionnaire version ' + selected.number + ' · ' + (selected.at ? U.fmtDate(selected.at, ctx.sys.market) : 'Date not recorded') + ' · ' + (AIAE.person(selected.by) ? AIAE.person(selected.by).name : 'Author not recorded')}${unknown || unresolved ? ' · Some inputs still need confirmation.' : ''}</p></div></div>

      </section>
      ${versions.length > 1 ? h`<div class="p-context-clarifyreview__version"><label class="c-label" for="ctx-clarification-version">Questionnaire version</label><select class="c-select" id="ctx-clarification-version" data-action="ctx-clarification-version">${versions.map(function (v) { return h`<option value="${v.number}"${raw(v.number === selected.number ? ' selected' : '')}>${v.legacy ? 'Previous saved answers' : 'Version ' + v.number}</option>`; })}</select></div>` : ''}
      ${viewClarify(ctx, { readOnly: true, questions: all })}
    </div>`;
  }

  function additionalClarifications(ctx) {
    var c=ctxSlice(ctx),rows=[];
    // Keep the fixed Market Validation questionnaire separate from saved review feedback.
    if (ctx.sys.market === 'JP' && AIAE.japanReference && (c.clarifications || []).some(function (q) { return q.referenceVersion === AIAE.japanReference.version; })) return rows;
    if ((c.clarifications || []).some(function (q) { return q.id === 'clarify-readiness'; })) return (c.packageQuestions || []).map(function(q){return Object.assign({},q,{additional:true,origin:'package'});});
    qDefs(ctx).forEach(function(def){
      var rec=(c.questions||[]).find(function(q){return q.id===def.id;});
      if(!rec||rec.inheritedFrom||['goal','journeys','measures'].indexOf(def.panel)>=0||!def.required&&def.type!=='conflict')return;
      rows.push(Object.assign({},def,rec,{additional:true,origin:'decision',why:def.why||'Resolve this input before the affected context can be approved.'}));
    });
    return rows.concat((c.packageQuestions||[]).map(function(q){return Object.assign({},q,{additional:true,origin:'package'});}));
  }
  function additionalClarificationView(ctx) {
    if(page.additionalProject!==ctx.sys.id){page.additionalProject=ctx.sys.id;page.additionalErrors={};}
    var draft = clarificationDraft(ctx, true);
    var status = draft ? draftSaveStatus(ctx) : 'Saved answers stay attached to this system.';
    var rows=clarificationDisplayOrder(ctx.sys.id, additionalClarifications(ctx)),open=rows.filter(function(q){return !K().hasClearAnswer(q);}).length;
    return h`<div class="p-context-clarify ctx-clarification-followups" id="clarification-followups">
      ${rows.length?h`<section class="ctx-followup-card"><header><div><span class="ctx-followup-kicker">DOCUMENT REVIEW</span><h2>Questions and decisions</h2><p>Resolve questions from your documents and context review. Answers update the Review and the next context package version.</p></div><span class="ctx-followup-count">${open} to resolve</span></header>
      <form data-form="ctx-additional-clarifications" novalidate><ol class="p-context-clarifications">${rows.map(function(q,i){return clarificationField(ctx,q,i,AIAE.preview,draft);})}</ol>${!AIAE.preview?h`<footer><span data-clarification-save-status data-state="${status === 'Draft saved' ? 'saved' : 'unsaved'}" role="status">${status}</span>${ctx.ui.button({label:'Save answers',type:'submit',variant:'primary'})}</footer>`:''}</form></section>`:''}

    </div>`;
  }
  function viewConversation(ctx) {
    if (page.clarifyProject !== ctx.sys.id) {
      page.clarifyProject = ctx.sys.id; page.clarifyErrors = {}; page.clarifyEditing = false; page.clarifyVersion = null;
    }
    var needsQuestionUpdate = ctx.sys.market === 'JP' && AIAE.japanReference ? !(ctx.sys.context.clarifications || []).some(function (q) { return q.referenceVersion === AIAE.japanReference.version; }) : !(ctx.sys.context.clarifications || []).some(function (q) { return q.id === 'clarify-readiness'; });
    if (!AIAE.preview && !ctx.sim && needsQuestionUpdate) {
      commitSys(ctx, 'Update clarification questions', function (sys) { K().refreshClarifications(sys); });
    }
    if (ctx.sim === 'loading') return h`<div class="p-context-clarify"><p role="status">Loading clarification questions — simulated state</p>${ctx.ui.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'error') return ctx.ui.errorState({ title: 'Clarification loading error — simulated state', body: 'Saved answers and files are unchanged. Try again to return to the conversation.', retryAction: 'ctx-retry-conversation' });
    if (ctx.sim === 'empty') return ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'No clarification inputs — simulated state', body: 'Saved answers and files are unchanged. Return to the conversation to continue.', actions: [ctx.ui.button({ label: 'Return to saved conversation', variant: 'primary', action: 'ctx-retry-conversation' })] });
    if (!ctxSlice(ctx).sources.length) return h`<div class="p-context-clarify">${inputsStrip(ctx)}${ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'A starting input is needed', body: 'Add a project input before answering clarification questions. Source reading remains pending.', actions: [ctx.ui.button({ label: 'Add starting input', variant: 'primary', icon: 'upload', action: 'ctx-pick', data: { input: 'ctx-strip-file' } })] })}</div>`;
    if (pendingClarifications(ctx).length) return h`${viewClarify(ctx)}${additionalClarificationView(ctx)}`;
    if (page.clarifyEditing || clarificationDraft(ctx, false)) return h`${viewClarify(ctx, { editing: true })}${additionalClarificationView(ctx)}`;
    return h`${viewClarificationReview(ctx)}${additionalClarificationView(ctx)}`;
  }

  /* ================================================================== VIEW: analysis */
  function analysisRunning(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), j = job(ctx, 'context.analysis');
    var started = !!j && j.status === 'running';
    var pct = Math.max(0, Math.min(100, Math.round(j ? Number(j.progress) || 0 : 0)));
    var eligible = c.sources.filter(function (s) { return !sourceHeld(s); });
    var read = eligible.filter(function (s) { return s.status === 'read'; }).length;
    var held = c.sources.length - eligible.length;
    var reading = eligible.filter(function (s) { return s.status === 'reading'; }).length;
    var queued = eligible.filter(function (s) { return s.status === 'queued'; }).length;
    var step = started && j.steps && j.steps[j.stepIndex || 0];
    var content2 = h`
      <section class="p-context-analysis-loader" data-tour="analysis-timeline" aria-labelledby="ctx-read-h">
        <header class="p-context-analysis-loader__head">
          <span class="p-context-analysis-loader__icon" aria-hidden="true">${ui.icon('sparkles', { size: 22 })}</span>
          <span class="p-context-analysis-loader__eyebrow">Document analysis</span>
          <span class="p-context-analysis-loader__status">${started ? 'In progress' : 'Ready'}</span>
        </header>
        <div class="p-context-analysis-loader__copy" data-tour="context-page-intro">
          <h2 id="ctx-read-h">${started ? 'Preparing your understanding' : 'Ready to review your inputs'}</h2>
          <p>Connecting your requirements, sources and answers into a clear understanding of what to build.</p>
        </div>
        ${started ? h`<div class="p-context-analysis-loader__progress">
          <div class="p-context-analysis-loader__progress-label"><span role="status">${step && step.label || 'Reviewing your inputs'}</span><strong class="p-context-analysis-loader__percent">${pct}%</strong></div>
          ${ui.progressBar(pct, { size: 8, tone: 'ai', label: 'Preparing understanding', autoTone: false })}
        </div>` : ui.button({ label: 'Start analysis', variant: 'primary', icon: 'play', action: 'ctx-start-reading' })}
        <footer class="p-context-analysis-loader__summary">
          <span class="p-context-analysis-loader__reviewed">${ui.icon('check', { size: 16 })}${read} of ${eligible.length} inputs reviewed</span>
          ${reading ? h`<span>${reading} reading</span>` : ''}${queued ? h`<span>${queued} queued</span>` : ''}${held ? h`<span>${held} held</span>` : ''}
        </footer>
      </section>`;
    if (j && j.status === 'failed') content2 = h`${ui.banner({ tone: 'danger', title: 'Reading stopped', body: (j.error || 'AIAE could not finish reading.') + ' Your files are safe.', actions: [ui.button({ label: 'Read again', variant: 'secondary', size: 'sm', icon: 'refresh', action: 'retry-job', data: { job: 'context.analysis' } })] })}${content2}`;
    if (j && j.status === 'cancelled') content2 = h`${ui.banner({ tone: 'warning', title: 'Reading stopped', body: 'You stopped the reading. Nothing from that run was used.', actions: [ui.button({ label: 'Start reading again', variant: 'secondary', size: 'sm', icon: 'play', action: 'ctx-start-reading' })] })}${content2}`;
    return content2;
  }
  function factRow(ctx, f) {
    var ui = ctx.ui;
    var st = ctxSlice(ctx).facts[f.id] || {};
    var confirmed = st.status === 'confirmed';
    var decision = f.conflict && conflictAnswer(ctx);
    var text = st.value || (decision && decision.answerLabel) || f.text;
    return h`<li class="p-context-fact" data-state="${confirmed ? 'confirmed' : 'source-linked'}">
      <div class="p-context-fact__text">${text}</div>
      <div class="p-context-fact__meta">
        ${f.cite && f.cite.docId ? ui.factChip('document', f.cite) : ui.factChip('assumption', f.cite)}
        ${confirmed ? ui.factChip('confirmed', { label: st.value ? 'Corrected by you' : 'Confirmed by you' }) : decision ? ui.factChip('confirmed', { label: 'Your answer · pending policy approval' }) : ''}
        ${f.conflict && conflictPending(ctx) ? ui.tag({ label: 'Needs a decision', tone: 'warning', icon: 'alert-triangle' }) : ''}${f.gap ? ui.tag({ label: 'Missing detail', tone: 'warning' }) : ''}
        <span class="p-context-fact__acts">${confirmed ? '' : ui.button({ label: 'Looks right', variant: 'tertiary', size: 'sm', icon: 'thumbs-up', action: 'ctx-fact-ok', data: { fact: f.id } })}${ui.button({ label: 'Correct this', variant: 'tertiary', size: 'sm', icon: 'edit', action: 'ctx-fact-fix', data: { fact: f.id } })}</span>
      </div>
    </li>`;
  }
  function conflictCard(ctx, content) {
    var ui = ctx.ui, cf = content.conflict;
    if (!cf || !conflictPending(ctx)) return '';
    return h`<section class="p-context-conflict" aria-labelledby="ctx-cf-h">
      <header class="p-context-conflict__head">${ui.icon('alert-triangle')}<h3 id="ctx-cf-h">${cf.title}</h3></header>
      <div class="c-conflict">${ui.citation(cf.a)}${ui.citation(cf.b)}</div>
    </section>`;
  }
  function understandingGaps(ctx, content) {
    var ui = ctx.ui, c = ctxSlice(ctx), all = [];
    (content.topics || []).forEach(function (topic) { (topic.facts || []).forEach(function (f) { if (f.gap || f.conflict) all.push({ topic: topic, fact: f }); }); });
    var unknowns = [];
    (c.clarifications || []).forEach(function (q) {
      if (q.status === 'skipped') unknowns.push({ text: q.text, unknown: q.unknown, sourceRef: q.sourceRef });
      if (q.secondaryUnknown) unknowns.push({ text: (q.secondary && q.secondary.label || 'Success measure') + ' · ' + q.text, unknown: q.secondaryUnknown, sourceRef: q.sourceRef });
    });
    var people = clarificationPeople(ctx);
    return h`<section class="p-context-pending" data-tour="pending-inputs" aria-labelledby="ctx-pending-heading"><header><h3 id="ctx-pending-heading">Pending inputs and decisions</h3><p>Recorded responsibilities keep draft work visible; they do not approve or release affected work.</p></header>
      ${unknowns.length ? h`<div class="p-context-pending__group"><h4>Questionnaire unknowns</h4><ul>${unknowns.map(function (item) { return h`<li><strong>${item.text}</strong><span>Input owner: ${understandingOwner(item.unknown && item.unknown.ownerId)} · Next action: ${item.unknown && item.unknown.action || 'Not recorded'}</span><span>Source: ${item.sourceRef ? item.sourceRef.kind === 'file' ? item.sourceRef.name : 'My answer' : 'Not recorded'}</span></li>`; })}</ul>${ui.button({ label: 'Edit latest answers', variant: 'secondary', size: 'sm', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'conversation' }) })}</div>` : ''}
      <div class="p-context-pending__group"><h4>Topic gaps and decisions</h4>${all.length ? h`<ul>${all.map(function (item) {
        var f = item.fact, rec = (c.gapDetails || {})[f.id] || {}, src = f.cite && f.cite.docId ? sourceForFact(ctx, f) : null;
        return h`<li data-gap-id="${f.id}"><strong>${item.topic.title} · ${f.gap ? 'Gap' : 'Decision'}</strong><span>${f.text}</span><span>Source: ${src ? src.name : f.cite && f.cite.docId ? 'Document unavailable' : 'Assumption'}</span>
          <span>Impact: ${rec.impact || 'Not recorded'} · Priority: ${rec.priority || 'Not recorded'}</span><span>Owner: ${understandingOwner(rec.ownerId)} · Treatment: ${rec.treatment || 'Not recorded'} · Next action: ${rec.action || 'Not recorded'}</span>
          ${ui.button({ label: 'Edit pending input', variant: 'tertiary', size: 'sm', action: 'ctx-gap-edit', data: { gap: f.id } })}
          ${page.gapEditing === f.id ? h`<form class="p-context-detail-form" data-form="ctx-gap-save"><input type="hidden" name="gapId" value="${f.id}">${ui.input({ name: 'impact', label: 'Impact', value: rec.impact || '', placeholder: 'Advisor assignment cannot proceed without a confirmed routing rule.' })}
            <label class="c-label" for="ctx-gap-priority">Priority</label><select class="c-select" id="ctx-gap-priority" name="priority"><option value="">Not recorded</option>${['High', 'Medium', 'Low'].map(function (v) { return h`<option value="${v}"${raw(rec.priority === v ? ' selected' : '')}>${v}</option>`; })}</select>
            <label class="c-label" for="ctx-gap-owner">Accountable person</label><select class="c-select" id="ctx-gap-owner" name="ownerId"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw(rec.ownerId === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>
            <label class="c-label" for="ctx-gap-treatment">Treatment</label><select class="c-select" id="ctx-gap-treatment" name="treatment"><option value="">Not recorded</option>${['Follow up', 'Hold'].map(function (v) { return h`<option value="${v}"${raw(rec.treatment === v ? ' selected' : '')}>${v}</option>`; })}</select>
            ${ui.input({ name: 'action', label: 'Next action', value: rec.action || '', placeholder: 'Confirm the routing rule with the Sales Operations team.' })}${page.gapError ? h`<p class="p-context-detail-error" role="alert">${page.gapError}</p>` : ''}<div class="u-row">${ui.button({ label: 'Save pending input', variant: 'primary', size: 'sm', type: 'submit' })}${ui.button({ label: 'Cancel', variant: 'tertiary', size: 'sm', action: 'ctx-gap-cancel' })}</div></form>` : ''}
        </li>`;
      })}</ul>` : h`<p>No topic gaps or decisions are currently listed.</p>`}</div>
    </section>`;
  }
  function sourceForFact(ctx, f) { var id = f.cite && f.cite.docId; return (ctxSlice(ctx).sources || []).filter(function (s) { return s.id === id || s.docId === id; })[0] || null; }
  function factEvidenceState(ctx, f) {
    if (f.clarificationId) return 'Your answer';
    if (f.cite && f.cite.docId && sourceHeld(sourceForFact(ctx, f))) return 'Held source';
    if (f.gap || f.conflict && conflictPending(ctx)) return 'Needs review';
    if (!f.cite || f.cite.kind === 'assumption' || !f.cite.docId) return 'Assumption';
    return 'Draft based on a document';
  }
  function packageBlockers(ctx, content) {
    var c = ctxSlice(ctx), reasons = [], people = clarificationPeople(ctx);
    if ((c.sources || []).some(sourceHeld)) reasons.push('Held or unreadable inputs need review, removal or replacement.');
    if ((content.topics || []).some(function (topic) { return (topic.facts || []).some(function (f) { return f.cite && f.cite.docId && sourceHeld(sourceForFact(ctx, f)); }); })) reasons.push('Unavailable cited evidence needs review or replacement.');
    if (!sourceDetailsFresh(ctx) || (c.sources || []).some(function (s) { return !sourceResponsibilityReady(ctx, s); })) reasons.push('Source details need a current review and responsibility for missing metadata.');
    if ((c.sources || []).some(function (s) { return !s.permittedUse; })) reasons.push('Permitted use must be recorded for every source before drafting.');
    var knownOwner = function (id) { return people.some(function (p) { return p.id === id; }); };
    var unknowns = (c.clarifications || []).some(function (q) { return q.status === 'skipped' && (!q.unknown || !knownOwner(q.unknown.ownerId) || !q.unknown.action) || q.secondaryUnknown && (!knownOwner(q.secondaryUnknown.ownerId) || !q.secondaryUnknown.action); });
    if (unknowns) reasons.push('Questionnaire unknowns need an Input owner and Next action.');
    (content.topics || []).forEach(function (topic) { (topic.facts || []).forEach(function (f) {
      var rec = (c.gapDetails || {})[f.id];
      if ((f.gap || f.conflict && conflictPending(ctx)) && (!rec || !knownOwner(rec.ownerId) || !rec.action)) { if (reasons.indexOf('Topic gaps and decisions need an accountable person and Next action.') === -1) reasons.push('Topic gaps and decisions need an accountable person and Next action.'); }
      if (rec && rec.treatment === 'Hold' && reasons.indexOf('A recorded Hold keeps affected package drafting pending.') === -1) reasons.push('A recorded Hold keeps affected package drafting pending.');
    }); });
    return reasons;
  }
  function stillNeedCard(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), content = C(ctx);
    var rows = content.stillNeed.map(function (it) {
      var st = c.stillNeed[it.id] || 'open';
      var inputId = 'ctx-need-' + it.id;
      var src = c.sources.filter(function (s) { return s.itemId === it.id; })[0];
      var status = st === 'covered' ? h`<span class="p-context-need__status" data-s="covered">${ui.icon('check-circle', { size: 14 })}Covered${src ? h` · <span class="p-context-need__file">${src.name}</span>` : ''}</span>`
        : st === 'reading' ? h`<span class="p-context-need__status" data-s="reading">${ui.spinner({ ai: true })}Reading…</span>`
        : st === 'described' ? h`<span class="p-context-need__status" data-s="covered">${ui.icon('check-circle', { size: 14 })}Described in words</span>`
        : st === 'none' ? h`<span class="p-context-need__status" data-s="none">${ui.icon('help', { size: 14 })}You don't have this · AIAE will ask</span>` : '';
      var acts = st === 'open' ? h`${fileInput(inputId, 'data-need="' + it.id + '"', 'Upload a document for ' + it.label)}${pickBtn(ctx, inputId, 'Upload')}${ui.button({ label: 'Describe instead', variant: 'tertiary', size: 'sm', action: 'ctx-need-describe', data: { need: it.id } })}${ui.button({ label: 'I don\'t have this', variant: 'tertiary', size: 'sm', action: 'ctx-need-none', data: { need: it.id } })}`
        : (st === 'reading' ? '' : ui.button({ label: 'Undo', variant: 'tertiary', size: 'sm', icon: 'undo', action: 'ctx-need-undo', data: { need: it.id } }));
      var editor = page.describing === it.id ? h`<form class="p-context-need__form" data-form="ctx-need-save"><input type="hidden" name="need" value="${it.id}">${ui.textarea({ name: 'text', label: 'Describe it in a sentence or two', rows: 2, placeholder: 'For example: consent for consultation requests is confirmed by the advisor on the call.' })}<div class="u-row">${ui.button({ label: 'Save', variant: 'primary', size: 'sm', type: 'submit' })}${ui.button({ label: 'Cancel', variant: 'tertiary', size: 'sm', action: 'ctx-need-cancel' })}</div></form>` : '';
      return h`<li class="p-context-need" data-s="${st}"><div class="p-context-need__main"><span class="p-context-need__label">${it.label}</span><span class="p-context-need__why">${it.why}</span>${status}</div><div class="p-context-need__acts">${acts}</div>${editor}</li>`;
    });
    var added = content.stillNeed.filter(function (it) { var s = c.stillNeed[it.id]; return s === 'covered' || s === 'described'; }).length;
    return h`<section class="p-context-panelcard p-context-needcard" data-tour="still-need" aria-labelledby="ctx-need-h">
      <header class="p-context-panelcard__head"><div><h2 class="p-context-h3" id="ctx-need-h">Additional inputs</h2></div><span class="p-context-count">${added}/${content.stillNeed.length}</span></header>
      <ul class="p-context-needs">${rows}</ul>
    </section>`;
  }
  function clarificationTopic(title) {
    var match = /^(.*) · (?:Clarification answer|Japan response)$/.exec(title || '');
    return match ? match[1] : '';
  }
  function clarificationAnswer(topic, value) {
    return h`<div class="ctx-recorded-answer"><div><strong>${topic}</strong><span>Clarification answer</span></div><p>${value}</p></div>`;
  }
  function combinedUnderstanding(ctx, content) {
    var sys = ctx.sys, c = ctxSlice(ctx), ui = ctx.ui;
    var sources = c.sources || [];
    var approval = K().currentUnderstandingApproval(sys, content);
    var demo = page.understandingDemo;
    if (AIAE.preview && demo && demo.sysId === sys.id && demo.basis === JSON.stringify(K().understandingBasis(sys, content))) approval = demo.approval;
    var reviewerIds = K().understandingReviewers(sys), eligible = ctx.user && AIAE.canApproveAs(ctx.user.id, reviewerIds);
    var request = (c.understandingChangeRequests || []).slice(-1)[0];
    var status = approval ? 'Approved by ' + understandingOwner(approval.by) + ' · ' + U.fmtDate(approval.at, sys.market) : request && !request.resolvedAt ? 'Changes requested by ' + understandingOwner(request.by) + ' · ' + U.fmtDate(request.at, sys.market) : c.understandingApproval ? 'Updated since the last approval. Review this version.' : AIAE.prototypeApprovalsOpen ? '' : 'Assigned reviewer: ' + reviewerIds.map(understandingOwner).join(', ');
    function paragraphs(text) { return String(text || '').split('\n').filter(Boolean).map(function (line) { return h`<p>${line}</p>`; }); }
    var document = approval && approval.document || K().understandingDocument(sys, content), outline=document.sections,pending=document.assumptions.concat(document.decisions||[]),pendingTitle='What still needs confirmation';
    function items(rows) {
      return h`<div class="u-document-details">${rows.map(function (item) {
        var topic = clarificationTopic(item.title);
        return topic ? clarificationAnswer(topic, item.text) : h`<div>${item.title ? h`<h4>${item.title}</h4>` : ''}${paragraphs(item.text)}</div>`;
      })}</div>`;
    }
    var sections=outline.map(function(section,index){return h`<section class="u-document-section" id="understanding-${section.id}" aria-labelledby="understanding-heading-${section.id}"><h3 id="understanding-heading-${section.id}"><span>${index+1}.</span> ${section.title}</h3>${section.paragraphs.map(paragraphs)}${items(section.items)}${section.steps.length?h`<ol class="u-document-steps">${section.steps.map(function (step) { return h`<li><strong>${step.title}</strong>${paragraphs(step.text)}</li>`; })}</ol>`:''}${section.sources.length?h`<p class="u-document-source">Based on ${section.sources.map(function(src){return src.name;}).join(' · ')}</p>`:''}</section>`;});
    var packageAvailable = !!latestPackage(ctx) || (c.package || []).length > 0;
    var packageView = ctx.nav.href('context', {sys:sys.id,view:'package',tour:null,tourId:null,at:AIAE.preview && !packageAvailable ? 'context.documents' : ctx.params.at});
    var packageReason = 'Approve this review to prepare the context package.';
    return h`<article class="p-context-understanding u-document" data-tour="understanding">
      <header class="u-document-head" data-tour="context-page-intro"><h2>Review system context</h2><p>What the system will do, how leads will be handled and what still needs a decision.</p>
        <div class="u-row" role="group" aria-label="Context package actions">${ui.button({label:'View context package',href:packageAvailable || approval || AIAE.preview ? packageView : null,disabled:!packageAvailable && !approval && !AIAE.preview,disabledReason:packageReason,variant:'secondary',icon:'file-text'})}${ui.button({label:'Export context package',action:'ctx-pkg-export',disabled:!packageAvailable,disabledReason:packageReason,variant:'secondary',icon:'download'})}</div>
      </header>
      <div class="u-document-layout">
        <details class="u-document-toc"${raw(window.matchMedia('(min-width: 901px)').matches ? ' open' : '')}><summary>On this page</summary><nav aria-label="Table of contents"><ol>${outline.map(function(section){return h`<li><a href="#understanding-${section.id}">${section.title}</a></li>`;})}${pending.length?h`<li><a href="#understanding-open-questions">${pendingTitle}</a></li>`:''}<li><a href="#understanding-sources">Documents used</a></li></ol></nav></details>
        <div class="u-document-body">${sections}
          ${pending.length?h`<section class="u-document-section" id="understanding-open-questions" data-tour="pending-inputs"><h3>${outline.length+1}. ${pendingTitle}</h3><p>These items need an answer or a decision. Approval confirms this summary as the basis for the Context Package. It does not approve unresolved contact permissions or business rules.</p><div class="u-document-assumptions">${pending.map(function(item){return h`<section><h4>${item.label}</h4><p>${item.reason}</p>${item.recordedAnswer?h`<p>Recorded answer: ${item.recordedAnswer}</p>`:''}<p><strong>Current understanding:</strong> ${item.workingBasis}</p><p><strong>Confirm next:</strong> ${item.impact}</p></section>`;})}</div></section>`:''}
          <section class="u-document-section" id="understanding-sources" data-tour="source-details"><h3>${outline.length+(pending.length?2:1)}. Documents used</h3><ol>${sources.map(function(source){return h`<li>${source.name}${sourceHeld(source)?' — unavailable; excluded from the understanding.':''}</li>`;})}</ol></section>
        </div>
      </div>
      <footer class="u-document-decision" data-tour="understanding-decision"><p role="status">${status}</p><div>${ui.button({label:'Request changes',variant:'secondary',action:'ctx-understanding-request'})}${ui.button({label:approval?'Approved':'Approve',variant:'approve',action:'ctx-understanding-approve',disabled:!!approval||!AIAE.preview&&!eligible,disabledReason:approval?'This version is approved.':'Assigned reviewer: '+reviewerIds.map(understandingOwner).join(', ')})}</div></footer>
    </article>`;
  }

  function packageSectionId(id) { return 'ctx-package-' + String(id || '').replace(/^art-/, ''); }
  var PACKAGE_MAIN = ['summary', 'source-register', 'lead-journey', 'assumptions'];
  var PACKAGE_OUTLINE = ['workflows', 'agents', 'rules', 'controls', 'integrations', 'implementation'];
  function packageVersions(ctx) { return ctxSlice(ctx).packageVersions || []; }
  function currentPackage(ctx) {
    if (page.packageReopened && page.packageReopened.projectId === ctx.sys.id) return page.packageReopened;
    var versions = packageVersions(ctx);
    if (!versions.length) { var legacy = K().packageDraft(ctx.sys, C(ctx)); legacy.legacy = true; if (AIAE.preview) legacy.reference = true; return legacy; }
    var selected = page.packageVersionSys === ctx.sys.id && page.packageVersion !== null ? page.packageVersion : versions[versions.length - 1].number;
    return versions.filter(function (v) { return String(v.number) === String(selected); })[0] || versions[versions.length - 1];
  }
  function latestPackage(ctx) { var versions = packageVersions(ctx); return versions.length ? versions[versions.length - 1] : null; }
  function packageIsCurrent(ctx, version) { var latest = latestPackage(ctx); return !page.packageReopened && (!latest ? !!version.legacy : version.number === latest.number); }
  function packageNeedsRefresh(sys, content, version) {
    var understanding = K().currentUnderstandingApproval(sys, content);
    // Open reviews can keep a saved draft until a new Understanding is approved.
    if (!understanding) return !AIAE.prototypeApprovalsOpen;
    return version.understandingVersion !== understanding.number ||
      JSON.stringify(version.basis) !== JSON.stringify(K().packageBasis(sys));
  }
  function packageApprovalBlockers(ctx, version) {
    var reasons = K().packageReadiness(ctx.sys, C(ctx));
    if (!version || version.legacy || version.projectId !== ctx.sys.id || !packageIsCurrent(ctx, version)) reasons.push('Select the latest saved package version.');
    if (version && !version.legacy && packageNeedsRefresh(ctx.sys, C(ctx), version)) reasons.push('Review the package prepared from the current Understanding.');
    var approver = ctx.sys.stageApprovers && ctx.sys.stageApprovers.context || ctx.sys.approvers && ctx.sys.approvers.dataOwner;
    var id = Array.isArray(approver) ? approver[0] : approver;
    if (!ctx.user || !AIAE.canApproveAs(ctx.user.id, id)) reasons.push('Only the configured Data Owner can approve this version.');
    if (AIAE.lifecycle && AIAE.lifecycle.canApprove) reasons = reasons.concat(AIAE.lifecycle.canApprove(ctx.sys, 'context', ctx.user).reasons || []);
    return reasons;
  }
  function packageSource(ctx, version, id) { return (version.sources || []).filter(function (s) { return s.id === id; })[0] || null; }
  function packageParagraphs(lines, sections) {
    var titles = new Set(sections.map(function (section) { return section.title; }));
    var answers = new Map();
    sections.forEach(function (section) {
      (Array.isArray(section.items) ? section.items : []).forEach(function (item) {
        var topic = item && clarificationTopic(item.title);
        if (topic && typeof item.text === 'string') answers.set(topic, item.text.split('\n'));
      });
    });
    var next = 0;
    return lines.map(function (line, index) {
      if (!line || index < next) return '';
      if (titles.has(line)) return h`<h3 class="ctx-pkg-subtitle">${line}</h3>`;
      var separator = line.indexOf(': ');
      var topic = separator < 0 ? '' : clarificationTopic(line.slice(0, separator));
      if (!topic) return h`<p>${line}</p>`;
      var value = line.slice(separator + 2), original = answers.get(topic);
      if (original && original[0] === value && original.slice(1).every(function (text, offset) { return lines[index + offset + 1] === text; })) {
        next = index + original.length;
        value = original.join('\n');
      }
      return clarificationAnswer(topic, value);
    });
  }
  function packageArea(ctx, version, area) {
    var ui = ctx.ui, body = String(area.text || 'Not recorded').split('\n');
    if (area.key === 'source-register') body = body.map(function (line) {
      return line === 'The table lists each file, who is responsible for it, its version and how it may be used.' ? 'Reference files for this package.' : line;
    });
    var links = (area.sourceIds || []).map(function (id) { var s = packageSource(ctx, version, id); return s ? h`<span class="p-context-package-sourcelink">${page.packageReopened ? s.name : s.docId ? ui.sourceChip(s.docId) : s.name}${sourceHeld(s) ? ' · held' : ''}</span>` : h`<span class="p-context-package-sourcelink">Document unavailable · ${id}</span>`; });
    var extra = '';
    if (area.key === 'lead-journey' && !version.understanding && (version.flow || []).length) extra = h`<ol class="p-context-package-flow">${version.flow.map(function (step) { return h`<li>${step.label || 'Not recorded'}</li>`; })}</ol>`;
    if (area.key === 'summary' && (version.facts || []).length) {
      var factGroups = [], factIndex = {};
      version.facts.forEach(function (f) { var key = f.topic || 'Other'; if (!(key in factIndex)) { factIndex[key] = factGroups.length; factGroups.push({ topic: key, items: [] }); } factGroups[factIndex[key]].items.push(f); });
      var factTone = function (f) { return f.clarificationId ? 'source' : f.assumption ? 'assumption' : f.available ? 'source' : 'held'; };
      var factLabel = function (f) { return f.clarificationId ? 'Clarification answer' : f.assumption ? 'Assumption' : f.available ? 'Draft based on a document' : 'Document unavailable'; };
      extra = h`<details class="p-context-package-evidence"><summary><span class="p-context-package-evidence__title">Supporting details from documents and answers</span><span class="p-context-package-evidence__count">${version.facts.length} statements · ${factGroups.length} topics</span></summary><div class="p-context-package-evidence__groups">${factGroups.map(function (g) { return h`<section class="p-context-package-evidence__group"><h4><span>${g.topic}</span><em>${g.items.length}</em></h4><ul>${g.items.map(function (f) { return h`<li><p>${f.current}</p>${f.correction ? h`<p class="p-context-package-evidence__correction">Original: ${f.original} · user correction by ${f.correction.by && AIAE.person(f.correction.by) ? AIAE.person(f.correction.by).name : 'Unknown'}</p>` : ''}<div class="p-context-package-evidence__meta"><span class="p-context-package-evidence__tag" data-tone="${factTone(f)}">${factLabel(f)}</span>${f.sourceId ? h`<code>${f.sourceId}</code>` : ''}</div></li>`; })}</ul></section>`; })}</div></details>`;
    }
    if (area.key === 'assumptions') {
      var accepted=version.understanding&&version.understanding.document&&version.understanding.document.assumptions;
      body=accepted?accepted.map(function(item){return item.label+': '+item.workingBasis;}):body.map(function(line){return line.split(' Needs confirmation:')[0];});
    }
    var sections = (version.understanding && version.understanding.document || K().understandingDocument(ctx.sys, C(ctx))).sections;
    return h`<div class="p-context-package-area__content">${body.some(Boolean) ? packageParagraphs(body, sections) : h`<p>Not recorded</p>`}${links.length ? h`<p class="p-context-package-area__links">Based on: ${links}</p>` : ''}${extra}</div>`;
  }
  function packageEditor(ctx, version) {
    var ui = ctx.ui, draft = page.packageDraft, people = clarificationPeople(ctx), eligible = (ctxSlice(ctx).sources || []).filter(function (s) { return !sourceHeld(s); });
    return h`<form class="p-context-package-editor" data-form="ctx-pkg-preview" data-tour="package-editor"><h3>Create draft from Version ${version.number || 'previous'}</h3><p>Changes are previewed before a new package version is saved. The selected version remains unchanged.</p><input type="hidden" name="projectId" value="${ctx.sys.id}"><input type="hidden" name="baseNumber" value="${page.packageBase && page.packageBase.number || 0}">
      ${draft.areas.map(function (area) { return h`<fieldset data-area="${area.key}"><legend>${area.title}</legend>${ui.textarea({ name: 'text-' + area.key, label: 'Content', placeholder: 'Consultation enquiries pass to an advisor after contact permission is checked.', rows: 4, value: area.text || '' })}<div class="p-context-package-editor__sources"><span class="c-label">Source links</span>${ui.chipSelect({ name: 'links-' + area.key, label: 'Source links for ' + area.title, hideLabel: true, options: eligible.map(function (s) { return { value: s.id, label: s.name }; }), value: area.sourceIds || [], multiple: true })}</div><label class="c-label" for="pkg-owner-${area.key}">Pending input owner</label><select class="c-select" id="pkg-owner-${area.key}" name="owner-${area.key}"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw(area.pending && area.pending.ownerId === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>${ui.input({ name: 'action-' + area.key, label: 'Next action if content is pending', placeholder: 'Confirm the advisor handoff process with Sales Operations.', value: area.pending && area.pending.action || '' })}</fieldset>`; })}
      <div class="u-row">${ui.button({ label: 'Preview changes', variant: 'primary', type: 'submit' })}${ui.button({ label: 'Cancel', variant: 'tertiary', action: 'ctx-pkg-cancel' })}</div></form>`;
  }
  function packagePreview(ctx) {
    var preview = page.packagePreview, before = page.packageBase, changed = preview.areas.filter(function (a) { var old = (before.areas || []).filter(function (x) { return x.key === a.key; })[0] || {}; return JSON.stringify(old) !== JSON.stringify(a); });
    return h`<section class="p-context-package-preview" role="status"><h3>Review changes before saving</h3><p>${changed.length} content areas changed. Saving creates a new draft version and requires fresh review.</p><ul>${changed.map(function (a) { return h`<li>${a.title}: ${a.text}</li>`; })}</ul><div class="u-row">${ctx.ui.button({ label: 'Save new version', variant: 'primary', action: 'ctx-pkg-apply' })}${ctx.ui.button({ label: 'Back to edit', variant: 'secondary', action: 'ctx-pkg-back-edit' })}${ctx.ui.button({ label: 'Cancel', variant: 'tertiary', action: 'ctx-pkg-cancel' })}</div></section>`;
  }
  function packageDocument(ctx) {
    var ui=ctx.ui,c=ctxSlice(ctx),sys=ctx.sys,version=currentPackage(ctx),current=packageIsCurrent(ctx,version),reopened=!!page.packageReopened;
    var approval=!reopened&&!version.legacy&&(c.packageApprovals||{})[version.number],approved=!!approval&&(!current||sys.gates.context.status==='approved'&&(AIAE.prototypeApprovalsOpen||!!K().currentUnderstandingApproval(sys,C(ctx))))||!reopened&&version.legacy&&sys.gates.context.status==='approved'||AIAE.preview&&page.packageDemoApproval===sys.id;
    var blockers=packageApprovalBlockers(ctx,version),ready=AIAE.preview||current&&!reopened&&!version.legacy&&!blockers.length;
    var main=(version.areas||[]).filter(function(a){return PACKAGE_MAIN.indexOf(a.key)>=0;}),outline=(version.areas||[]).filter(function(a){return PACKAGE_OUTLINE.indexOf(a.key)>=0;});
    var solutionNumber = String(main.length + 1).padStart(2, '0');

    var sections=main.map(function(a,i){return h`<section class="p-context-package-section" id="ctx-package-${a.key}"><header class="p-context-package-section__head"><span class="p-context-package-section__num">${String(i+1).padStart(2,'0')}</span><h2>${a.title}</h2></header><div class="p-context-package-section__body">${packageArea(ctx,version,a)}</div></section>`;});
    sections.push(h`<section class="p-context-package-section" id="ctx-package-solution"><header class="p-context-package-section__head"><span class="p-context-package-section__num">${solutionNumber}</span><h2>How the system will work</h2></header><div class="p-context-package-outline">${outline.map(function(a){return h`<section class="p-context-package-outline__area" data-outline-area="${a.key}"><header><h3>${a.title}</h3></header>${packageArea(ctx,version,a)}</section>`;})}</div></section>`);
    var signoff=approved&&approval?'Approved by '+understandingOwner(approval.by)+' · '+U.fmtDate(approval.at,sys.market):approved?'This context package is approved.':AIAE.prototypeApprovalsOpen?'':'Approve this business brief to continue to detailed requirements.';
    var select=packageVersions(ctx).length>1?h`<label for="ctx-pkg-version">Version history</label><select class="c-select" id="ctx-pkg-version" data-action="ctx-pkg-version">${packageVersions(ctx).map(function(v){return h`<option value="${v.number}"${raw(v.number===version.number&&!reopened?' selected':'')}>Version ${v.number}</option>`;})}</select>`:'';
    return h`<div class="p-context-package-page ctx-pkg-clean" data-tour="context-package">
      ${reopened?ui.banner({tone:'info',title:'Exported package',body:'You are reading a local export. Saved decisions remain separate.'}):''}
      ${page.packageReopenError?h`<p role="alert">${page.packageReopenError}</p>`:''}
      <article class="p-context-package-doc" aria-labelledby="ctx-package-title">
        <header class="p-context-package-doc__cover" data-tour="context-page-intro">
          <div class="u-pkg-cover__left">
            <h1 id="ctx-package-title"><span id="s-page-title">Context package</span></h1>
            <p class="u-pkg-cover__sub">Scope, lead workflows, business rules, and decisions to confirm.</p>
            <div class="ctx-pkg-meta">
              <span class="ctx-pkg-state" data-approved="${approved ? 'true' : 'false'}">${approved ? 'Approved' : 'Draft for review'}</span>
              <span>Version ${version.number || 1}</span>
              <span>${U.plural((version.sources || []).length, 'reference file')}</span>
              ${version.understandingVersion ? h`<span>Based on review version ${version.understandingVersion}</span>` : ''}
            </div>
          </div>
          <div class="ctx-pkg-document-actions">${ui.button({label:'Back to Review',href:ctx.nav.href('context',{sys:sys.id,view:'analysis',tour:null,tourId:null}),variant:'secondary',size:'sm',icon:'arrow-left'})}${ui.button({label:'Export package',variant:'secondary',size:'sm',action:'ctx-pkg-export',icon:'download'})}<details class="ctx-pkg-options"><summary aria-label="Package actions">${ui.icon('more-horizontal',{size:20})}</summary><div>${select}<input type="file" id="ctx-pkg-reopen-file" aria-label="Open an exported context package" accept="application/json,.json" hidden data-pkg-reopen>${ui.button({label:'Open exported package',variant:'tertiary',size:'sm',action:'ctx-pkg-reopen'})}${reopened?ui.button({label:'Return to saved package',variant:'tertiary',size:'sm',action:'ctx-pkg-close-reopen'}):''}</div></details></div>
        </header>
        ${page.packageEditing&&page.packageBase&&page.packageBase.projectId===sys.id&&!reopened?h`<div class="ctx-pkg-editor-wrap">${page.packageError?h`<p role="alert">${page.packageError}</p>`:''}${page.packagePreview?packagePreview(ctx):packageEditor(ctx,version)}</div>`:''}
        <div class="p-context-package-doc__layout"><nav class="p-context-package-toc" data-tour="context-contents" aria-label="Table of contents"><h2>On this page</h2><ol>${main.map(function(a,i){return h`<li><a href="#ctx-package-${a.key}"><span class="p-context-package-toc__num">${String(i+1).padStart(2,'0')}</span><span>${a.title}</span></a></li>`;})}<li><a href="#ctx-package-solution"><span class="p-context-package-toc__num">${solutionNumber}</span><span>How the system will work</span></a></li></ol></nav><div class="p-context-package-doc__content">${sections}</div></div>
        <footer class="p-context-package-doc__review u-pkg-footer" data-tour="context-gate"><div${raw(approved?' data-tour="context-approval-record"':'')}><strong>${approved?'Approval recorded':'Review this context package'}</strong>${signoff?h`<span>${signoff}</span>`:''}</div><div class="u-pkg-actions">${!approved&&current&&!reopened?ui.button({label:'Request changes',variant:'secondary',action:'ctx-pkg-request-changes'}):''}${!approved&&current&&!reopened?ui.button({label:'Approve',variant:'approve',action:'ctx-pkg-approve',disabled:!ready,disabledReason:!ready?blockers[0]||'Review the current Understanding first.':null}):''}</div></footer>
      </article>
    </div>`;
  }
  function analysisDoneView(ctx) {
    return packageDocument(ctx);
  }
  function viewAnalysis(ctx) {
    if (ctx.sim === 'loading') return h`<div class="p-context-clarify"><p role="status">Loading Understanding — simulated state</p>${ctx.ui.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'error') return ctx.ui.errorState({ title: 'Understanding loading error — simulated state', body: 'Saved answers and sources are unchanged. Try again to return to Understanding.', retryAction: 'ctx-retry-analysis' });
    if (ctx.sim === 'empty') return ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'No Understanding inputs — simulated state', body: 'Saved answers and sources are unchanged.', actions: [ctx.ui.button({ label: 'Return to Review', variant: 'primary', action: 'ctx-retry-analysis' })] });
    if (!ctxSlice(ctx).sources.length) return h`<div class="p-context-clarify">${inputsStrip(ctx)}${ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'A project input is needed', body: 'Add an input to this project. Source processing remains pending.', actions: [ctx.ui.button({ label: 'Add file to this project', variant: 'primary', icon: 'upload', action: 'ctx-pick', data: { input: 'ctx-strip-file' } })] })}</div>`;
    var inner = readDone(ctx) ? combinedUnderstanding(ctx, C(ctx)) : analysisRunning(ctx);
    return inner;
  }
  function packagePending(ctx) {
    if (!ctx.sys) return false;
    var isApproved = (ctx.sys.gates && ctx.sys.gates.context && ctx.sys.gates.context.status === 'approved');
    if (isApproved) return false;
    var j = job(ctx, 'context.package');
    if (j && (j.status === 'running' || j.status === 'failed')) return true;
    var c = ctxSlice(ctx);
    if (!(c.package || []).length) return true;
    return false;
  }

  function startPackagePreparation(ctx) {
    if (!ctx.sys || AIAE.preview || page.packageReopened || page.packageEditing) return false;
    if (K().packageReadiness(ctx.sys, C(ctx)).length) return false;
    var latest = latestPackage(ctx);
    if (latest && !packageIsCurrent(ctx, currentPackage(ctx))) return false;
    if (latest && !latest.legacy && latest.projectId === ctx.sys.id && !packageNeedsRefresh(ctx.sys, C(ctx), latest)) return false;
    var j = job(ctx, 'context.package');
    if (j && j.status === 'running') return true;
    if (j && j.status === 'failed' && j.signature === JSON.stringify(K().packageBasis(ctx.sys))) return false;
    if (ctx.sys.gates.context.status === 'approved') {
      if (!latest) return false;
      commitSys(ctx, 'Refresh context package inputs', function(sys){AIAE.lifecycle.invalidate(sys,'context','Approved Understanding changed. Review the new Context Package.');});
    }
    page.packageVersion = null;
    ctx.jobs.start(ctx.sys.id, 'context.package');
    return true;
  }

  function packagePreparationView(ctx) {
    var ui = ctx.ui, content = C(ctx);
    var j = job(ctx, 'context.package') || {};
    var isFailed = j.status === 'failed';

    var steps = (j.steps && j.steps.length) ? j.steps : (content.package || []).map(function (d) {
      return { id: d.id, label: 'Drafting the ' + d.title.toLowerCase() + '…', detail: d.purpose };
    });
    var stepIdx = typeof j.stepIndex === 'number' ? j.stepIndex : 0;
    var stepList = h`<ol class="p-context-steps">${steps.map(function (s, idx) {
      var st = (j.status === 'done' || idx < stepIdx) ? 'done' : (idx === stepIdx && j.status === 'running') ? 'running' : (isFailed && idx === stepIdx) ? 'failed' : 'todo';
      return h`<li data-status="${st}">
        <span class="p-context-steps__mark" aria-hidden="true">
          ${st === 'done' ? ui.icon('check', { size: 12 }) : st === 'running' ? raw('<span class="c-spinner c-spinner--ai"></span>') : st === 'failed' ? ui.icon('x', { size: 12 }) : ''}
        </span>
        <span>${s.label || s.title}</span>
      </li>`;
    })}</ol>`;

    var agentCard = h`<div class="p-context-agents" data-tour="ai-docs">
      <div class="p-context-agent">
        ${ui.agentCard({ job: j, jobKey: 'context.package', agent: 'discovery', title: 'Discovery agent', description: 'Brings together the reviewed documents, recorded answers and customer journeys into a business brief', cancelAction: 'cancel-job', retryAction: 'ctx-retry-package' })}
        ${stepList}
      </div>
    </div>`;

    if (isFailed) {
      return h`<div class="p-context-page">
        <div data-tour="context-package" hidden></div>
        <div data-tour="context-gate" hidden></div>
        <div data-tour="doc-viewer" hidden></div>
        ${ui.banner({ tone: 'danger', title: 'Context Package drafting stopped', body: (j.error || 'The run stopped before it finished.') + ' Nothing from the stopped run was applied.', actions: [{ label: 'Try again', variant: 'secondary', icon: 'refresh', action: 'ctx-retry-package' }] })}
        <div class="p-context-gap"></div>
        ${agentCard}
      </div>`;
    }

    var pct = typeof j.progress === 'number' ? j.progress : (j.steps && j.steps.length ? Math.round(((stepIdx) / j.steps.length) * 100) : 15);
    pct = Math.max(12, Math.min(95, pct));

    return h`<div class="p-context-page">
      <div data-tour="context-package" hidden></div>
      <div data-tour="context-gate" hidden></div>
      <div data-tour="doc-viewer" hidden></div>
      <section class="p-context-preparation" aria-live="polite" aria-busy="true">
        <span class="p-context-preparation__spinner" aria-hidden="true"></span>
        <div class="p-context-preparation__copy">
          <h2 class="p-context-preparation__title">Drafting Context Package</h2>
          <p>AIAE is bringing together the reviewed documents, customer journeys, business rules and items that still need confirmation.</p>
        </div>
        <strong class="p-context-preparation__percent">${pct}%</strong>
      </section>
      <div class="p-context-gap"></div>
      ${agentCard}
    </div>`;
  }

  function viewPackage(ctx) {
    if (ctx.sim === 'loading') return h`<div class="p-context-clarify"><p role="status">Loading Context Package — simulated state</p>${ctx.ui.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'error') return ctx.ui.errorState({ title: 'Context Package loading error — simulated state', body: 'Saved package versions and approvals are unchanged.', retryAction: 'ctx-retry-package-view' });
    if (ctx.sim === 'empty') return ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'No Context Package — simulated state', body: 'Saved versions remain unchanged.', actions: [ctx.ui.button({ label: 'Return to saved package', variant: 'primary', action: 'ctx-retry-package-view' })] });
    var c = ctxSlice(ctx), packageJob = job(ctx, 'context.package');
    if (!AIAE.preview && !page.packageReopened && packageJob && ['running','failed'].indexOf(packageJob.status) >= 0 && packageIsCurrent(ctx,currentPackage(ctx))) return packagePreparationView(ctx);
    if ((c.package || []).length || packageVersions(ctx).length) return packageDocument(ctx);
    var reasons = K().packageReadiness(ctx.sys, C(ctx));
    if (reasons.length) return h`<div class="p-context-clarify" data-tour="context-package">${ctx.ui.banner({ tone: 'warning', title: 'Package drafting is held', body: reasons[0], actions: [ctx.ui.button({label:'Go to Review',variant:'primary',href:ctx.nav.href('context',{sys:ctx.sys.id,view:'analysis'})})] })}</div>`;
    if (packagePending(ctx)) return packagePreparationView(ctx);
    if (!(c.package || []).length) return h`<div class="p-context-clarify" data-tour="context-package">${ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'Package not drafted yet', body: 'Eligible inputs are ready for a local draft.', actions: [ctx.ui.button({ label: 'Draft Context Package', variant: 'primary', action: 'ctx-draft' })] })}</div>`;
    return packageDocument(ctx);
  }

  /* ================================================================== VIEW: questions */
  function inputsStrip(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx);
    var chips = c.sources.map(function (s) {
      var st = pendingClarifications(ctx).length ? '' : s.status === 'read' ? ui.icon('check-circle', { size: 14 }) : s.status === 'quarantined' ? ui.icon('shield', { size: 14 }) : s.status === 'unreadable' || s.unreadable ? ui.icon('alert-circle', { size: 14 }) : ui.spinner({ ai: true });
      var inner = h`${ui.icon(ui.fileIcon(s.name), { size: 16 })}<span class="p-context-chip__name">${s.name}</span><span class="p-context-chip__st">${st}</span>`;
      if (s.docId) return h`<button type="button" class="p-context-chip" data-action="open-cite" data-doc="${s.docId}" title="Open ${s.name}" data-extra="${s.addedIn === 'extra' ? '1' : ''}">${inner}</button>`;
      if (s.text) return h`<button type="button" class="p-context-chip" data-action="ctx-preview-source" data-src="${s.id}" title="Preview ${s.name}">${inner}</button>`;
      return h`<span class="p-context-chip" title="${s.name}">${inner}</span>`;
    });
    var id = 'ctx-strip-file';
    var more = chips.length > 3 ? chips.length - 2 : 0;
    if (more) chips = chips.slice(0, 2).concat([h`<button type="button" class="p-context-chip p-context-chip--more" data-action="shell-toggle-explorer" title="Show all your inputs in Files">+${more} more</button>`]);
    return h`<div class="p-context-strip" data-tour="inputs-strip" aria-label="Your inputs"><span class="p-context-strip__label">Your inputs</span>${chips}${fileInput(id, 'multiple', 'Add source files')}${pickBtn(ctx, id, 'Add file', { variant: 'ghost', icon: 'plus' })}${trustChip()}</div>`;
  }
  function foundCard(ctx) {
    var content = C(ctx);
    var groups = content.topics.map(function (t) {
      return { title: t.title, facts: (page.showAllFacts ? t.facts : t.facts.slice(0, 2)).map(function (f) { var st = ctxSlice(ctx).facts[f.id] || {}; return { text: st.value || f.text, cites: f.cite && f.cite.docId ? [f.cite] : [], status: st.status === 'confirmed' ? 'confirmed' : (f.cite && f.cite.docId ? null : 'assumption') }; }) };
    });
    var shown = page.showAllFacts ? groups : groups.slice(0, 4);
    var c = ctxSlice(ctx);
    var stillOpen = c.questions.length;
    return AIAE.chat.analysisCard({
      status: 'done', title: 'What I found', tour: 'what-i-found',
      meta: factsCount(ctx) + ' statements across ' + content.topics.length + ' topics',
      lead: content.lead, groups: shown,
      conflicts: conflictPending(ctx) ? [{ title: content.conflict.title, a: content.conflict.a, b: content.conflict.b }] : [],
      moreAction: 'ctx-more-facts', moreLabel: page.showAllFacts ? 'Show fewer' : 'Show all topics and facts',
      gap: null
    });
  }
  function aiMsg(ctx, text, extra) {
    return h`<div class="c-msg c-msg--assistant p-context-msg">${ctx.ui.avatar('ai', { size: 28 })}<div class="c-msg__head"><span class="c-msg__name">AIAE</span></div><div class="c-msg__content">${text ? AIAE.chat.formatText(text) : ''}${extra || ''}</div></div>`;
  }
  function answeredRow(ctx, def, rec, n) {
    var ui = ctx.ui;
    if (rec.status === 'skipped') {
      return h`<div class="p-context-qrow" data-s="skipped"><span class="p-context-qrow__mark">${ui.icon('help', { size: 14 })}</span><span class="p-context-qrow__label">${n}. ${def.topic}</span><span class="p-context-qrow__answer">${ui.factChip('open')}</span>${ui.button({ label: 'Answer now', variant: 'tertiary', size: 'sm', action: 'ctx-answer-now', data: { qid: def.id } })}</div>`;
    }
    return h`<div class="p-context-qrow" data-s="answered"><span class="p-context-qrow__mark">${ui.icon('check', { size: 14 })}</span><span class="p-context-qrow__label">${n}. ${def.topic}</span><span class="p-context-qrow__answer">${rec.answerLabel}</span>${ui.button({ label: 'Edit', variant: 'tertiary', size: 'sm', icon: 'edit', action: 'ctx-edit', data: { qid: def.id } })}</div>
      ${aiMsg(ctx, rec.custom ? 'Got it — noted as "' + rec.answerLabel + '" (proposed). I\'ll show it as your answer in the context package.' : (def.reply || 'Got it.'))}`;
  }
  function viewQuestionsMain(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), content = C(ctx);
    var defs = qDefs(ctx);
    var cur = currentQ(ctx);
    var total = defs.length;
    var req = defs.filter(function (d) { return d.required; }).length;
    var items = [], previous = [];
    defs.forEach(function (d, i) {
      var rec = qRec(ctx, d.id);
      if (!rec || rec.status === 'pending' || (cur && cur.id === d.id)) return;
      previous.push(answeredRow(ctx, d, rec, i + 1));
    });
    if (previous.length) items.push(h`<details class="p-context-previous"><summary>${ui.icon('check-circle', { size: 16 })}<span>Previous answers</span><span class="u-subtle">${previous.length}</span>${ui.icon('chevron-down', { size: 14 })}</summary><div class="p-context-previous__body">${previous}</div></details>`);
    if (cur) {
      var def = defs.filter(function (d) { return d.id === cur.id; })[0];
      var idx = defs.indexOf(def) + 1;
      var qid = 'ctx-qfile-' + def.id;
      items.push(h`<div class="p-context-qwrap">${ui.questionCard({ q: { id: def.id, topic: def.topic, text: def.text, why: def.why, required: def.required, options: def.options, type: def.type, conflict: def.conflict, cites: def.cites, placeholder: clarificationExample(def), allowOther: true, otherLabel: 'Type your own…' }, index: idx, total: total, answerAction: 'ctx-answer', uploadAction: 'ctx-q-upload', tour: 'question-card', expanded: true })}${fileInput(qid, 'data-qid="' + def.id + '"', 'Attach a file to ' + def.topic)}</div>`);
    } else {
      var pj = job(ctx, 'context.package');
      if (pj && pj.status === 'running') {
        items.push(aiMsg(ctx, 'Writing your Context Package now.', h`<div class="p-context-drafting">${ui.agentCard({ job: pj, agent: 'discovery', title: 'Drafting the Context Package', description: 'One document from your files and answers' })}<div class="p-context-skelgrid">${content.package.map(function (d, i) {
          var done = i < pj.stepIndex;
          return h`<div class="p-context-skelcard" data-done="${done ? '1' : ''}">${ui.icon(d.icon, { size: 16 })}<span>${done ? d.title : 'Drafting the ' + d.title.toLowerCase() + '…'}</span>${done ? ui.icon('check-circle', { size: 14 }) : ui.spinner({ ai: true })}</div>`;
        })}</div></div>`));
      } else {
        var answered = K().answered(ctx.sys), open = c.questions.filter(function (x) { return x.status === 'skipped'; }).length;
        items.push(h`<section class="p-context-complete" aria-labelledby="ctx-done-h">${ui.icon('check-circle', { size: 20 })}<div><h3 id="ctx-done-h">Context is complete: ${factsCount(ctx)} facts, ${U.plural(answered, 'answer')}, 0 blocking questions</h3><p>${open ? U.plural(open, 'skipped question') + ' will be listed as open items in the assumptions log. ' : ''}I'm ready to prepare the complete Context Package.</p></div>${(c.package || []).length ? ui.button({ label: 'Open the Context Package', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'package' }) }) : ui.button({ label: 'Prepare Context Package', variant: 'primary', icon: 'sparkles', action: 'ctx-draft' })}</section>`);
      }
    }
    AIAE.chat.stageMessages(ctx, 'context').forEach(function (m) { items.push(AIAE.chat.message(ctx, m)); });
    var mode = cur ? ui.segmented({ name: 'ctx-compose-mode', label: 'Composer mode', size: 'sm', active: page.composeMode, action: 'ctx-compose-mode', items: [{ key: 'answer', label: 'Answer' }, { key: 'ask', label: 'Ask AIAE' }] }) : '';
    var placeholder = cur && page.composeMode === 'answer' ? clarificationExample(defs.filter(function (d) {return d.id===cur.id;})[0] || cur) : 'Which details are still missing from the context package?';
    return h`<div class="p-context-chat" role="log" aria-label="Conversation with AIAE">${items}</div>
      ${AIAE.shell && AIAE.shell.isAskOpen() ? '' : h`<div class="p-context-composer">${mode}${AIAE.chat.composer({ action: 'ctx-compose', stageKey: 'context', placeholder: placeholder, attach: cur && page.composeMode === 'answer' ? 'ctx-q-upload-current' : null, hint: false })}</div>`}`;
  }
  function panelValue(ctx, item) {
    if (!item.q) return { value: item.value, source: item.source, conf: item.conf, doc: item.doc };
    var rec = qRec(ctx, item.q);
    if (rec && rec.status === 'answered') return { value: rec.answerLabel, source: 'answer', conf: rec.custom ? 'medium' : 'high' };
    if (rec && rec.status === 'skipped') return { value: null, source: 'open' };
    return { value: null };
  }
  function contextPanel(ctx) {
    var ui = ctx.ui, content = C(ctx);
    var total = 0, known = 0;
    var flash = page.flash && Date.now() - page.flashAt < 4000 ? page.flash : null;
    var secs = content.panel.map(function (sec, secIndex) {
      var items = sec.items.filter(function (it) { return !it.q || qRec(ctx, it.q); });
      if (!items.length) return '';
      var k = 0;
      var rows = items.map(function (it) {
        var v = panelValue(ctx, it);
        total++; if (v.value) { known++; k++; }
        var src = v.source === 'answer' ? ui.factChip('confirmed', { label: 'Your answer' }) : v.source === 'assumption' ? ui.factChip('assumption') : v.source === 'open' ? ui.factChip('open') : (v.doc ? ui.sourceChip({ docId: v.doc }) : '');
        return h`<li class="${'p-context-pi' + (flash === it.id ? ' is-flash' : '')}"><span class="p-context-pi__label">${it.label}</span>${v.value ? h`<span class="p-context-pi__value"><span class="p-context-dot" data-conf="${v.conf || 'high'}" aria-hidden="true"></span><span class="sr-only">${v.conf || 'high'} confidence: </span>${v.value}</span>` : h`<span class="p-context-pi__unknown">Not known yet${it.q && v.source !== 'open' ? h` · ${ui.linkButton({ label: 'Answer now', action: 'ctx-answer-now', data: { qid: it.q } })}` : ''}</span>`}<span class="p-context-pi__src">${src}${flash === it.id ? ui.tag({ kind: 'ai', label: 'Updated' }) : ''}</span></li>`;
      });
      return h`<details class="p-context-psec"${raw(secIndex === 0 ? ' open' : '')}><summary><span>${sec.title}</span><span class="p-context-psec__n">${k}/${items.length}</span>${ui.icon('chevron-down', { size: 14 })}</summary><ul>${rows}</ul></details>`;
    });
    var pct = total ? Math.round(known / total * 100) : 0;
    return h`<aside class="p-context-ctxpanel" data-tour="context-panel" aria-label="Context so far">
      <header class="p-context-ctxpanel__head">${ui.progressRing(pct, { size: 32, label: 'Context complete' })}<div><h2 class="p-context-h3">Context so far</h2><p class="p-context-sub">${pct}% known · fills in as you answer</p></div>${ui.iconButton({ label: 'Collapse context panel', icon: 'panel-right', action: 'ctx-panel-toggle' })}</header>
      <div class="p-context-ctxpanel__body" data-preserve-scroll="ctxpanel">${secs}</div>
    </aside>`;
  }
  function panelOpen() { return page.panelOpen === null ? false : page.panelOpen; }
  function viewQuestions(ctx) {
    var sim = simView(ctx, 'questions'); if (sim) return sim;
    var c = ctxSlice(ctx), ui = ctx.ui;
    if (!c.conversation) {
      return ui.emptyState({ illustration: 'chat', boxed: true, title: readDone(ctx) ? 'The conversation starts when you\'re ready' : 'AIAE is still reading your documents', body: readDone(ctx) ? 'First check what AIAE understood and add anything still missing. Then AIAE asks only about what is still unknown, one question at a time.' : 'When it has finished, it shows what it understood and what it still needs, before any questions.', actions: [ui.button({ label: 'Check what AIAE understood', variant: 'primary', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'analysis' }) })] });
    }
    var open = panelOpen();
    return h`<div class="${'p-context-conv' + (open ? '' : ' is-collapsed')}">
      <div class="p-context-conv__col">${viewQuestionsMain(ctx)}</div>
      ${open ? contextPanel(ctx) : h`<aside class="p-context-ctxstrip" data-tour="context-panel" aria-label="Context so far">${ui.iconButton({ label: 'Show context so far', icon: 'panel-right', action: 'ctx-panel-toggle' })}<span class="p-context-ctxstrip__label">Context so far</span></aside>`}
    </div>`;
  }

  /* ================================================================== VIEW: documents */
  function docDef(ctx, id) { return C(ctx).package.filter(function (d) { return d.id === id; })[0] || null; }
  function docBody(ctx, def) {
    var ui = ctx.ui, sys = ctx.sys;
    return h`${(def.sections || []).map(function (s) {
      var parts = [];
      (s.paras || []).forEach(function (p) { parts.push(h`<p>${p}</p>`); });
      if (s.bullets) parts.push(h`<ul>${s.bullets.map(function (b) { return h`<li>${b}</li>`; })}</ul>`);
      if (s.table) parts.push(ui.table({ columns: s.table.columns.map(function (c, i) { return { key: 'c' + i, label: c }; }), rows: s.table.rows.map(function (r) { var o = {}; r.forEach(function (v, i) { o['c' + i] = v; }); return o; }), compact: true }));
      if (s.register) {
        parts.push(h`<div class="p-context-regwrap">${ui.table({ compact: true, columns: [{ key: 'name', label: 'Input' }, { key: 'owner', label: 'Owner' }, { key: 'version', label: 'Version' }, { key: 'date', label: 'Added' }, { key: 'perm', label: 'Permission' }, { key: 'st', label: 'Status' }],
          rows: (sys.context.sources || []).map(function (src) { return { name: src.name, owner: dataOwner(ctx), version: sourceVersion(src), date: U.fmtDate(sys.createdAt, sys.market), perm: sourceUse(src), st: src.status === 'quarantined' ? 'Quarantined · not used' : src.status === 'read' ? 'Read · ' + U.plural(src.factsFound || 0, 'fact') : (src.status === 'unreadable' ? 'Couldn\'t read' : 'Reading') }; }) })}</div>`);
      }
      if (s.flow) {
        parts.push(h`<div class="p-context-journey" role="group" aria-label="Lead journey map">
          <div class="p-context-journey__summary"><strong>${U.plural(sys.flow.length, 'step')}</strong><span>from sign-up to advisor handoff</span></div>
          <ol class="p-context-journey__list">${sys.flow.map(function (f, i) {
            var last = i === sys.flow.length - 1;
            return h`<li class="${'p-context-journey__step' + (last ? ' is-last' : '')}"><span class="p-context-journey__num" aria-hidden="true">${i + 1}</span><div class="p-context-journey__card"><div class="p-context-journey__title">${f.label}</div><div class="p-context-journey__rule"><span class="p-context-journey__tag">Rule</span><span class="p-context-journey__text">${(s.rules || {})[f.id] || 'Rule taken from your answers; confirmed in the requirements.'}</span></div></div></li>`;
          })}</ol>
        </div>`);
      }
      if (s.cites) parts.push(h`<p class="p-context-doccites">${s.cites.map(function (c) { return ui.sourceChip(c); })}</p>`);
      return h`<section class="p-context-docsec"><h3>${s.title}</h3>${parts}</section>`;
    })}`;
  }
  function openDoc(ctx, id) {
    var ui = ctx.ui, def = docDef(ctx, id);
    var rec = (ctxSlice(ctx).package || []).filter(function (d) { return d.id === id; })[0] || {};
    if (!def) return;
    var role = def.approverRole === 'dataOwner' ? 'dataOwner' : 'businessOwner';
    ui.sheet.open({
      title: def.title, description: 'Drafted by AIAE from your sources · Version ' + (rec.version || 1) + '. Check it before you rely on it.', width: 640, tour: 'doc-viewer', className: 'p-context-reader',
      body: h`<div class="p-context-readerbody"><div class="p-context-readermeta">${ui.tag({ kind: 'ai', label: 'Drafted by AIAE' })}${ui.tag({ label: 'Sample data', icon: 'flask' })}<span class="u-subtle">Built from</span>${def.builtFrom.map(function (b) { return ui.tag({ label: b }); })}</div>
        ${rec.diff ? ui.banner({ tone: 'ai', title: 'Updated', body: rec.diff }) : ''}
        ${docBody(ctx, def)}
        <p class="p-context-readerfoot">${ui.personChip(ctx.sys.approvers[role], role, { size: 20 })}</p></div>`,
      secondary: 'Close', primary: rec.reviewed ? null : { label: 'Mark reviewed', icon: 'check' },
      onPrimary: function () { markReviewed(ctx, id); return true; }
    });
  }
  function markReviewed(ctx, id) {
    commitSys(ctx, 'Mark reviewed', function (sys) {
      var d = (sys.context.package || []).filter(function (x) { return x.id === id; })[0];
      if (d) { d.reviewed = true; if (d.status !== 'updated') d.status = 'reviewed'; }
      K().syncMilestones(sys);
    });
  }
  function viewDocuments(ctx) {
    var sim = simView(ctx, 'documents'); if (sim) return sim;
    var ui = ctx.ui, c = ctxSlice(ctx), content = C(ctx), sys = ctx.sys;
    var pj = job(ctx, 'context.package');
    if (pj && pj.status === 'running') {
      return h`<div class="p-context-docs-running">${ui.agentCard({ job: pj, agent: 'discovery', title: 'Drafting the Context Package', description: 'One document from your files and answers' })}<div class="p-context-docgrid" data-tour="ai-docs">${content.package.map(function (d, i) { return i < pj.stepIndex ? docCard(ctx, d, { status: 'draft', version: 1 }) : h`<div class="c-skel-card p-context-skel" aria-hidden="true"><div class="c-skel-card__head"><span class="c-skel c-skel--icon"></span><span class="c-skel c-skel--title"></span></div><span class="p-context-skel__label">Drafting the ${d.title.toLowerCase()}…</span><span class="c-skel c-skel--line c-skel--w75"></span></div>`; })}</div></div>`;
    }
    if (!(c.package || []).length) return simView(Object.assign({}, ctx, { sim: 'empty' }), 'documents');
    var g = sys.gates.context;
    var reviewed = c.package.filter(function (d) { return d.reviewed; }).length;
    var sel = ctx.params.doc ? String(ctx.params.doc) : null;
    if (sel && sel.indexOf('art-') !== 0) sel = 'art-' + sel;
    var banner = g.status === 'approved' ? h`<div class="p-context-package__next">${ui.button({ label: 'Continue to requirements', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(sys, 'requirements') })}</div>` : '';
    var selectedDef = content.package.filter(function (d) { return sel ? sel === d.id : d.id === content.package[0].id; })[0] || content.package[0];
    var selectedRec = c.package.filter(function (x) { return x.id === selectedDef.id; })[0] || {};
    var grid = h`<div class="p-context-package" data-tour="ai-docs">
      <nav class="p-context-package__nav" aria-label="Context documents"><ul>${content.package.map(function (d) {
        var rec = c.package.filter(function (x) { return x.id === d.id; })[0] || {};
        var active = d.id === selectedDef.id;
        return h`<li><a class="p-context-package__link${active ? ' is-active' : ''}" href="${ctx.nav.href('context', { sys: sys.id, view: 'package', doc: d.id })}"${raw(active ? ' aria-current="page"' : '')}><span>${ui.icon(d.icon, { size: 16 })}<span>${d.title}</span></span>${g.status === 'approved' ? '' : ui.statusChip(rec.reviewed ? 'reviewed' : 'draft')}</a></li>`;
      })}</ul></nav>
      <div class="p-context-package__preview">${docCard(ctx, selectedDef, selectedRec, true)}</div>
    </div>`;
    var gate = ui.gateBar(ctx, 'context', {
      tour: 'context-gate', sendLabel: 'Send for data approval',
      readiness: [
        { label: U.plural(content.package.length, 'context section') + ' drafted', ok: c.package.length >= content.package.length },
        { label: 'Documents reviewed (' + reviewed + ' of ' + c.package.length + ')', ok: reviewed === c.package.length },
        { label: 'Questions answered or logged', ok: K().resolved(sys) === c.questions.length },
        { label: 'Quarantined files cleared or removed', ok: !K().quarantined(sys).length, detail: K().quarantined(sys).map(function (s2) { return s2.name; }).join(', ') }
      ],
      targets: content.package.map(function (d) { return { value: d.id, label: d.title }; }),
      approveConfirm: { body: 'Approve how these inputs are used to build this system. Version ' + sys.revision.working + ' of the context package is locked.', startsNext: ['Requirements unlock for the Business Owner.'] }
    });
    return h`${banner}${grid}`;
  }
  function docCard(ctx, d, rec, selected) {
    var ui = ctx.ui;
    var st = rec.status === 'updated' ? { label: 'Updated · v' + rec.version, tone: 'ai', icon: 'sparkles' } : rec.reviewed ? 'reviewed' : 'draft';
    var role = d.approverRole === 'dataOwner' ? 'dataOwner' : 'businessOwner';
    var gateApproved = ctx.sys.gates.context.status === 'approved';
    return h`<article class="${'p-context-doc' + (selected ? ' is-selected' : '')}" aria-labelledby="ctx-doc-${d.id}">
      <header class="p-context-doc__head"><span class="p-context-doc__icon" aria-hidden="true">${ui.icon(d.icon)}</span>${gateApproved ? '' : ui.statusChip(st)}</header>
      <h3 class="p-context-doc__title" id="ctx-doc-${d.id}">${d.title}</h3>
      <p class="p-context-doc__purpose">${d.purpose}</p>
      <div class="p-context-doc__built"><span class="u-subtle">Built from</span>${d.builtFrom.map(function (b) { return ui.tag({ label: b, icon: 'file-text' }); })}</div>
      ${rec.diff ? h`<p class="p-context-doc__diff">${ui.icon('sparkles', { size: 14 })}<span>${rec.diff}</span></p>` : ''}
      <div class="p-context-doc__who">${ui.personChip(ctx.sys.approvers[role], role, { size: 20 })}</div>
      <footer class="p-context-doc__foot">${ui.button({ label: 'Open', variant: 'secondary', size: 'sm', icon: 'eye', action: 'ctx-open-doc', data: { doc: d.id }, tour: selected ? 'doc-viewer' : null })}${rec.reviewed || gateApproved ? '' : ui.button({ label: 'Mark reviewed', variant: 'tertiary', size: 'sm', icon: 'check', action: 'ctx-review-doc', data: { doc: d.id } })}${gateApproved ? '' : ui.button({ label: 'Ask AIAE to change', variant: 'tertiary', size: 'sm', icon: 'sparkles', action: 'ctx-change-doc', data: { doc: d.id } })}</footer>
    </article>`;
  }

  /* ================================================================== page */
  function titleFor(ctx, view) {
    if (view === 'conversation') return 'Clarification questions';
    if (view === 'analysis') return 'Review';
    if (view === 'package') return packagePending(ctx) ? 'Drafting Context Package' : 'Context package';
    return 'Context package';
  }
  /* The page head already names the stage and the view, so no stage bar: the one useful
   * sentence ("what happens next") is returned as the view subtitle instead. */
  function subFor(ctx, view) {
    var n = filesCount(ctx), m = M(ctx), defs = qDefs(ctx);
    var req = defs.filter(function (d) { return d.required; }).length;
    if (view === 'analysis') return 'Confirm the overall application scope, behaviour and any unresolved assumptions.';
    if (view === 'package') return 'Review the context document and approve the basis for Requirements.';
    return 'Version ' + (ctx.sys.gates.context.version || 1) + ' · ' + U.plural(n, 'source file');
  }
  function statusOf(ctx, key) {
    var c = ctxSlice(ctx);
    if (key === 'clarify') return pendingClarifications(ctx).length ? 'current' : 'done';
    if (key === 'analysis') return K().currentUnderstandingApproval(ctx.sys,C(ctx)) ? 'done' : 'current';
    if (key === 'package') return ctx.sys.gates.context.status === 'approved' ? 'done' : ((c.package || []).length ? 'current' : 'available');
    if (key === 'questions') return (c.package || []).length ? 'done' : (c.conversation ? 'current' : 'available');
    return ctx.sys.gates.context.status === 'approved' ? 'done' : ((c.package || []).length ? 'current' : 'available');
  }
  function lockedAnalysis(ctx) {
    if (AIAE.prototypeApprovalsOpen) return null;
    var n = pendingClarifications(ctx).length;
    return n ? 'Answer ' + U.plural(n, 'clarification question') + ' before AIAE reads the files.' : null;
  }
  function lockedQuestions(ctx) { return null; }
  function lockedDocuments(ctx) {
    var c = ctxSlice(ctx);
    if ((c.package || []).length || running(ctx, 'context.package') || ctx.sim) return null;
    if (!c.conversation) return 'Unlocks after the conversation. First check what AIAE understood.';
    return null;
  }
  function lockedPackage(ctx) {
    if (AIAE.prototypeApprovalsOpen) return null;
    if(!AIAE.preview&&!K().currentUnderstandingApproval(ctx.sys,C(ctx)))return 'Approve the current overall understanding before preparing its Context Package.';
    var c = ctxSlice(ctx);
    if ((c.package || []).length || running(ctx, 'context.package') || ctx.sim || readDone(ctx)) return null;
    return 'Unlocks after Understanding is complete.';
  }

  AIAE.bus.on('job', function (p) {
    if (!p || p.type !== 'done') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || p.sysId !== ctx.sys.id || ctx.pageKey !== 'context') return;
    if (p.key === 'context.package') { AIAE.nav.setView('package', { doc: null }); AIAE.ui.toast({ tone: 'ai', title: 'Context Package drafted', text: 'Review the complete document and approve it on the same screen.' }); }
    if (p.key === 'context.analysis') AIAE.ui.toast({ tone: 'ai', title: 'Reading finished', text: 'Check what AIAE understood, then add anything still missing.' });
    if (p.key === 'context.revise') AIAE.ui.toast({ tone: 'ai', title: 'Document updated', text: 'Check the change, then mark it reviewed.' });
  });

  AIAE.page('context', {
    stage: 'context', requiresSystem: true, layout: 'dashboard',
    title: function () { return ''; },
    subtitle: function () { return null; },
    views: {
      conversation: {
        label: 'Clarification questions', render: viewConversation, status: function (ctx) { return pendingClarifications(ctx).length ? 'current' : statusOf(ctx, 'questions'); },
        mount: function (ctx, el) { scrollToQuestion(el); },
        update: function (ctx, el) { scrollToQuestion(el); }
      },
      analysis: { label: 'Review', subtitle: function (ctx) { return ctx.sim ? null : subFor(ctx, 'analysis'); }, render: viewAnalysis, status: function (ctx) { return statusOf(ctx, 'analysis'); }, locked: lockedAnalysis },
      package: { tab: false, tabParent: 'analysis', header: false, compactHead: false, label: 'Context package', subtitle: function (ctx) { return ctx.sim ? null : subFor(ctx, 'package'); }, render: viewPackage, status: function (ctx) { return statusOf(ctx, 'package'); }, locked: lockedPackage,
        mount: function (ctx, el) {
          if (startPackagePreparation(ctx)) return;
          var id = ctx.params.doc ? packageSectionId(ctx.params.doc) : null;
          var s = id && el.querySelector('#' + id);
          if (s && s.scrollIntoView) s.scrollIntoView({ block: 'start' });
        },
        update: function (ctx) {
          startPackagePreparation(ctx);
        }
      }
    },
    actions: {
      'ctx-edit-clarifications': function (ctx) { page.clarifyEditing = true; page.clarifyErrors = {}; ctx.rerender(); window.scrollTo(0, 0); },
      'ctx-cancel-clarification-edit': function (ctx) {
        setClarificationDraft(ctx, false, null);
        ctx.store.persist();
        page.clarifyEditing = false; page.clarifyErrors = {}; ctx.rerender(); window.scrollTo(0, 0);
      },
      'ctx-clarification-version': function (ctx, el) { page.clarifyVersion = el.value; ctx.rerender(); },
      'ctx-compose-mode': function (ctx, el) { page.composeMode = el.getAttribute('data-key') || el.dataset.key || 'answer'; AIAE.rerender(); },
      'ctx-understanding-request': function (ctx) {
        ctx.ui.requestChangesSheet(ctx, 'context', {topic:'Understanding', version:K().currentUnderstandingApproval(ctx.sys,C(ctx))&&K().currentUnderstandingApproval(ctx.sys,C(ctx)).number,
          onRequest:function(sys,note){var c=sys.context;c.understandingChangeRequests=c.understandingChangeRequests||[];c.understandingChangeRequests.push({note:note,by:ctx.user.id,at:Date.now(),basis:K().understandingBasis(sys,AIAE.content(sys,'context'))});c.understandingApproval=null;},
          onRecorded:function(){page.understandingDemo=null;}
        });
      },
      'ctx-understanding-approve': function (ctx) {
        if (AIAE.preview) {
          page.understandingDemo = { sysId: ctx.sys.id, basis: JSON.stringify(K().understandingBasis(ctx.sys, C(ctx))), approval: { by: ctx.user && ctx.user.id, at: Date.now() } };
          ctx.rerender(); return;
        }
        var result = commitSys(ctx, 'Approve understanding', function (sys) { return K().approveUnderstanding(sys, C(ctx), ctx.user && ctx.user.id); });
        ctx.ui.toast({ tone: result && result.ok ? 'success' : 'warning', text: result && result.ok ? 'Understanding approved. Preparing the context package from this version.' : result && result.reason || 'Approval could not be recorded.' });
        if(result&&result.ok){ctx.jobs.start(ctx.sys.id,'context.package');ctx.nav.setView('package');}
      },
      'ctx-retry': function () { AIAE.nav.setView('', { sim: null }); },
      'ctx-retry-conversation': function () { AIAE.nav.setView('conversation', { sim: null }); },
      'ctx-retry-analysis': function () { AIAE.nav.setView('analysis', { sim: null }); },
      'ctx-retry-package-view': function () { AIAE.nav.setView('package', { sim: null }); },
      'ctx-pkg-version': function (ctx, el) { page.packageVersion = el.value; page.packageVersionSys = ctx.sys.id; page.packageReopened = null; page.packageEditing = false; page.packagePreview = null; ctx.rerender(); },
      'ctx-pkg-edit': function (ctx) {
        var version = currentPackage(ctx), latest = latestPackage(ctx);
        if (page.packageReopened || !packageIsCurrent(ctx, version)) return;
        var changed = version.basis && JSON.stringify(version.basis) !== JSON.stringify(K().packageBasis(ctx.sys));
        var draft = changed ? K().packageDraft(ctx.sys, C(ctx)) : U.clone(version);
        if (changed) draft.areas.forEach(function (area) { var prior = (version.areas || []).filter(function (a) { return a.key === area.key; })[0]; if (prior) { area.text = prior.text; area.pending = U.clone(prior.pending); } });
        page.packageBase = { number: latest ? latest.number : 0, areas: U.clone(version.areas), basis: U.clone(K().packageBasis(ctx.sys)), projectId: ctx.sys.id };
        page.packageDraft = draft; page.packagePreview = null; page.packageError = changed ? 'Project inputs changed. Review this new draft against the current Understanding before saving.' : null; page.packageEditing = true; ctx.rerender();
      },
      'ctx-pkg-cancel': function (ctx) { page.packageEditing = false; page.packageDraft = null; page.packageBase = null; page.packagePreview = null; page.packageError = null; ctx.rerender(); },
      'ctx-pkg-back-edit': function (ctx) { page.packagePreview = null; ctx.rerender(); },
      'ctx-pkg-apply': function (ctx) {
        var base = page.packageBase, candidate = page.packagePreview, latest = latestPackage(ctx);
        if (!base || !candidate || base.projectId !== ctx.sys.id || (latest ? latest.number : 0) !== base.number || JSON.stringify(base.basis) !== JSON.stringify(K().packageBasis(ctx.sys))) {
          page.packageError = 'This draft is stale. Cancel and open Edit draft from the latest project inputs.'; ctx.rerender(); return;
        }
        var eligibleIds = (ctxSlice(ctx).sources || []).filter(function (s) { return !sourceHeld(s); }).map(function (s) { return s.id; });
        if (candidate.areas.some(function (a) { return (a.sourceIds || []).some(function (id) { return eligibleIds.indexOf(id) === -1; }); })) { page.packageError = 'A linked source is no longer eligible. Review source links before saving.'; page.packagePreview = null; ctx.rerender(); return; }
        commitSys(ctx, 'Save Context Package version', function (sys) {
          var saved = K().savePackageVersion(sys, candidate);if(!saved)return;
          if (sys.gates && sys.gates.context && sys.gates.context.status === 'approved') {
            var gate = sys.gates.context; gate.status = 'ready'; gate.approvedBy = null; gate.approvedAt = null; gate.role = null; gate.signoffs = {};
            gate.history = gate.history || []; gate.history.push({ status: 'invalidated', at: Date.now(), version: saved.number, note: 'New Context Package draft needs review.' });
          }
          sys.context.approval = null; sys.context.packageReviewRequest = null;
        });
        page.packageVersion = null; page.packageVersionSys = ctx.sys.id; page.packageEditing = false; page.packageDraft = null; page.packageBase = null; page.packagePreview = null; page.packageError = null;
      },
      'ctx-pkg-review-area': function (ctx, el) {
        var version = latestPackage(ctx), key = el.dataset.area;
        if (!version || page.packageReopened || currentPackage(ctx).number !== version.number || !ctx.user || !ctx.user.id || !version.areas.some(function (a) { return a.key === key; }) || (ctxSlice(ctx).packageApprovals || {})[version.number]) return;
        commitSys(ctx, 'Review Context Package area', function (sys) {
          if (!(sys.context.packageVersions || []).length || sys.context.packageVersions[sys.context.packageVersions.length - 1].number !== version.number) return;
          var c = sys.context, reviews = c.packageReviews || (c.packageReviews = {});
          reviews[key] = { number: version.number, by: ctx.user.id, at: Date.now() };
          if (version.areas.every(function (a) { return reviews[a.key] && reviews[a.key].number === version.number; })) (c.package || []).forEach(function (d) { d.reviewed = true; d.status = 'reviewed'; });
          K().syncMilestones(sys);
        });
      },
      'ctx-pkg-request-review': function (ctx) {
        var version = latestPackage(ctx), approver = ctx.sys.approvers && ctx.sys.approvers.dataOwner;
        var id = Array.isArray(approver) ? approver[0] : approver;
        if (!version || currentPackage(ctx).number !== version.number || page.packageReopened || !id || !AIAE.person(id)) return;
        commitSys(ctx, 'Request Context Package review', function (sys) { sys.context.packageReviewRequest = { version: version.number, by: ctx.user && ctx.user.id || null, to: id, at: Date.now() }; });
        ctx.ui.toast({ tone: 'info', text: 'Review requested from ' + understandingOwner(id) + '. No sign-off was recorded.' });
      },
      'ctx-pkg-export': function (ctx) {
        var version = ctx.view === 'analysis' ? latestPackage(ctx) || ((ctxSlice(ctx).package || []).length ? K().packageDraft(ctx.sys,C(ctx)) : null) : currentPackage(ctx);
        if (!version) return;
        var approval = ctx.view === 'package' && page.packageReopened ? version.approval || null : !version.legacy && (ctxSlice(ctx).packageApprovals || {})[version.number] || null;
        var exported = U.clone(version); exported.approval = approval ? U.clone(approval) : null;
        var blob = new Blob([JSON.stringify({ schema: 'aiae.context.package.v1', package: exported }, null, 2)], { type: 'application/json' });
        var url = URL.createObjectURL(blob), link = document.createElement('a'); link.href = url; link.download = 'aiae-context-' + ctx.sys.id + '-v' + (version.number || 'legacy') + '.json'; document.body.appendChild(link); link.click(); link.remove(); setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      },
      'ctx-pkg-reopen': function () { var input = document.getElementById('ctx-pkg-reopen-file'); if (input) input.click(); },
      'ctx-pkg-close-reopen': function (ctx) { page.packageReopened = null; page.packageReopenError = null; ctx.rerender(); },
      'ctx-pick': function (ctx, el) { var i = document.getElementById(el.dataset.input); if (i) i.click(); },
      'ctx-start-reading': function (ctx) {
        commitSys(ctx, 'Start reading', function (sys) { sys.context.sources.forEach(function (s) { if (s.status === 'quarantined') return; if (s.unreadable) s.status = 'unreadable'; else if (s.status !== 'unreadable') s.status = 'queued'; }); });
        ctx.jobs.start(ctx.sys.id, 'context.analysis');
      },
      'ctx-fact-ok': function (ctx, el) { commitSys(ctx, 'Looks right', function (sys) { sys.context.facts[el.dataset.fact] = { status: 'confirmed', by: ctx.user && ctx.user.id || null, at: Date.now() }; }); },
      'ctx-fact-fix': function (ctx, el) {
        var id = el.dataset.fact;
        var f = null; C(ctx).topics.forEach(function (t) { t.facts.forEach(function (x) { if (x.id === id) f = x; }); });
        if (!f) return;
        var st = K().factRecord(ctx.sys, f);
        ctx.ui.sheet.open({
          title: 'Correct this fact', description: 'AIAE keeps the original statement and source. Your correction is a draft input, not an approval.', width: 480,
          body: h`<div class="c-form-stack">${ctx.ui.citation(f.cite && f.cite.docId ? f.cite : { label: 'Assumption' })}${ctx.ui.textarea({ name: 'value', label: 'What it should say', placeholder: 'Follow-up stops when a customer withdraws contact permission.', value: st.value || f.text, rows: 3 })}</div>`,
          primary: { label: 'Save correction', icon: 'check' }, secondary: 'Cancel',
          onPrimary: function (data) {
            var v = String(data.value || '').trim();
            if (!v) return false;
            commitSys(AIAE.ctx(), 'Correct fact', function (sys) { sys.context.facts[id] = { status: 'confirmed', value: v === f.text ? null : v, basis: f.text, by: ctx.user && ctx.user.id || null, at: Date.now() }; });
            AIAE.ui.toast({ tone: 'success', text: 'User correction saved for review.' });
            return true;
          }
        });
      },
      'ctx-need-describe': function (ctx, el) { page.describing = el.dataset.need; ctx.rerender(); },
      'ctx-need-cancel': function (ctx) { page.describing = null; ctx.rerender(); },
      'ctx-need-none': function (ctx, el) { commitSys(ctx, 'Don\'t have this', function (sys) { sys.context.stillNeed[el.dataset.need] = 'none'; }); },
      'ctx-need-undo': function (ctx, el) { commitSys(ctx, 'Undo', function (sys) { sys.context.stillNeed[el.dataset.need] = 'open'; }); },
      'ctx-gap-edit': function (ctx, el) { page.gapEditing = el.dataset.gap; page.gapError = null; ctx.rerender(); },
      'ctx-gap-cancel': function (ctx) { page.gapEditing = null; page.gapError = null; ctx.rerender(); },
      'ctx-source-edit': function (ctx, el) { page.sourceEditing = el.dataset.source; page.sourceDraft = null; page.sourceError = null; ctx.rerender(); },
      'ctx-source-cancel': function (ctx) { page.sourceEditing = null; page.sourceDraft = null; page.sourceError = null; ctx.rerender(); },
      'ctx-confirm-sources': function (ctx) {
        if ((ctxSlice(ctx).sources || []).some(function (s) { return !sourceResponsibilityReady(ctx, s); })) { ctx.ui.toast({ tone: 'warning', text: 'Record an owner and Next action for each missing source detail before review.' }); return; }
        commitSys(ctx, 'Confirm source details', function (sys) { sys.context.sourceDetails = { by: ctx.user && ctx.user.id || null, at: Date.now(), sources: sys.context.sources.map(sourceSnapshot) }; });
        ctx.ui.toast({ tone: 'success', text: 'Source details confirmed.' });
      },
      'ctx-finish': function (ctx) {
        commitSys(ctx, 'Start the conversation', function (sys) {
          K().carryClarifications(sys, C(ctx));
          sys.context.conversation = true;
          K().ensureSession(sys);
          K().updateSessionCount(sys);
          if (AIAE.CHECKPOINTS.indexOf(sys.checkpoint) < AIAE.CHECKPOINTS.indexOf('context.questions')) sys.checkpoint = 'context.questions';
        });
        AIAE.nav.setView('questions');
        window.scrollTo(0, 0);
      },
      'ctx-preview-source': function (ctx, el) {
        var s = K().findSource(ctx.sys, el.dataset.src); if (!s) return;
        AIAE.widgets.docViewer.open({ id: s.id, name: s.name, kind: 'doc', bytes: s.bytes, sections: [{ id: 'p', title: 'Text preview', body: s.text || '' }] });
      },
      'ctx-more-facts': function (ctx) { page.showAllFacts = !page.showAllFacts; ctx.rerender(); },
      'ctx-panel-toggle': function (ctx) { page.panelOpen = !panelOpen(); ctx.rerender(); },
      'ctx-answer': function (ctx, el) {
        var qid = el.dataset.qid, val = el.dataset.value;
        var def = qDefs(ctx).filter(function (x) { return x.id === qid; })[0];
        if (!def || !val) return;
        commitSys(ctx, 'Answer ' + qid, function (sys) {
          var known = String(val).split('|').every(function (v) { return def.options.some(function (o) { return o.value === v; }); });
          var rec = K().answer(sys, C(ctx), qid, val);
          if (rec && !known) { rec.custom = true; rec.answerLabel = String(val).split('|').map(function (v) { var o = def.options.filter(function (x) { return x.value === v; })[0]; return o ? o.panel : v; }).join(', '); }
          afterAnswer(sys, def);
        });
      },
      'ctx-skip': function (ctx, el) {
        var qid = el.dataset.qid;
        var def = qDefs(ctx).filter(function (x) { return x.id === qid; })[0];
        commitSys(ctx, 'Skip ' + qid, function (sys) { var r = sys.context.questions.filter(function (x) { return x.id === qid; })[0]; if (r) r.status = 'skipped'; K().syncMilestones(sys); afterAnswer(sys, def); });
        ctx.ui.toast({ tone: 'info', text: 'Skipped. It becomes an open question in the assumptions log.' });
      },
      'ctx-q-upload': function (ctx, el) { var i = document.getElementById('ctx-qfile-' + el.dataset.qid); if (i) i.click(); },
      'ctx-q-upload-current': function (ctx) { var q = currentQ(ctx); var i = q && document.getElementById('ctx-qfile-' + q.id); if (i) i.click(); },
      'ctx-edit': function (ctx, el) {
        var qid = el.dataset.qid;
        commitSys(ctx, 'Edit answer', function (sys) {
          var r = sys.context.questions.filter(function (x) { return x.id === qid; })[0];
          var def = qDefs(ctx).filter(function (x) { return x.id === qid; })[0];
          if (r) {
            if (!r.inheritedFrom && def) AIAE.chat.recordAnswer(sys, 'context', 'context-' + qid, def.text, r.answerLabel, r.at);
            r.status = 'pending';
          }
          K().syncMilestones(sys);
        });
        page.focusQ = qid;
      },
      'ctx-answer-now': function (ctx, el) {
        var qid = el.dataset.qid;
        commitSys(ctx, 'Answer now', function (sys) { var r = sys.context.questions.filter(function (x) { return x.id === qid; })[0]; if (r && r.status === 'skipped') r.status = 'pending'; K().syncMilestones(sys); });
        page.focusQ = qid;
        ctx.rerender();
      },
      'ctx-open-package': function (ctx) {
        var isApproved = (ctx.sys.gates && ctx.sys.gates.context && ctx.sys.gates.context.status === 'approved');
        if (!isApproved && packageBlockers(ctx, C(ctx)).length) { ctx.ui.toast({ tone: 'warning', title: 'Context Package is held', text: packageBlockers(ctx, C(ctx)).join(' ') }); return; }
        if (!isApproved) {
          ctx.jobs.start(ctx.sys.id, 'context.package');
          AIAE.ui.toast({
            tone: 'ai',
            title: 'Drafting Context Package',
            text: 'Discovery agent is assembling the executive documents from your sources and understanding.'
          });
        }
        ctx.nav.setView('package');
      },
      'ctx-retry-package': function (ctx) {
        var reasons = K().packageReadiness(ctx.sys, C(ctx));
        if (reasons.length) { ctx.ui.toast({ tone: 'warning', title: 'Package drafting is held', text: reasons.join(' ') }); return; }
        ctx.jobs.start(ctx.sys.id, 'context.package');
      },
      'ctx-draft': function (ctx) {
        var reasons = K().packageReadiness(ctx.sys, C(ctx));
        if (reasons.length) { ctx.ui.toast({ tone: 'warning', title: 'Package drafting is held', text: reasons.join(' ') }); return; }
        ctx.jobs.start(ctx.sys.id, 'context.package');
        ctx.nav.setView('package');
      },
      'ctx-quarantine-review': function (ctx, el) { quarantineSheet(ctx, K().findSource(ctx.sys, el.dataset.src)); },
      'ctx-open-doc': function (ctx, el) { openDoc(ctx, el.dataset.doc); },
      'ctx-review-doc': function (ctx, el) { markReviewed(ctx, el.dataset.doc); ctx.ui.toast({ tone: 'success', text: 'Marked as reviewed.' }); },
      'ctx-pkg-approve': function (ctx) {
        if(AIAE.preview){page.packageDemoApproval=ctx.sys.id;ui().advanceAfterApproval(ctx,'context');return;}
        return ui().withApprovalLock(ctx, 'context', function () {
          var version = latestPackage(ctx), gate = ctx.sys && ctx.sys.gates && ctx.sys.gates.context;
          if (ctx.view !== 'package' || !version || !gate || gate.status === 'approved' || page.packageReopened || currentPackage(ctx).number !== version.number || packageApprovalBlockers(ctx, version).length) {
            ui().toast({ tone: 'warning', title: 'Approval is not ready', text: version ? packageApprovalBlockers(ctx, version).join(' ') || 'This version is already approved.' : 'Create and review a package version first.' });
            return false;
          }
          var result;
          if (AIAE.prototypeApprovalsOpen) ['context.package','context.revise'].forEach(function (key) { if (ctx.jobs.isRunning(ctx.sys,key)) ctx.jobs.cancel(ctx.sys.id,key); });
          commitSys(ctx, 'Approve Context Package version ' + version.number, function (sys) {
            var latest = (sys.context.packageVersions || [])[sys.context.packageVersions.length - 1];
            var reviewer = sys.stageApprovers && sys.stageApprovers.context || sys.approvers && sys.approvers.dataOwner;
            var reviewerId = Array.isArray(reviewer) ? reviewer[0] : reviewer;
            var reviews = sys.context.packageReviews || {};
            if (!latest || latest.number !== version.number || latest.projectId !== sys.id || !ctx.user || !AIAE.canApproveAs(ctx.user.id, reviewerId) || sys.gates.context.status === 'approved' || K().packageReadiness(sys, C(ctx)).length || packageNeedsRefresh(sys, C(ctx), latest)) return;
            if (!AIAE.lifecycle || !AIAE.lifecycle.approve) return;
            sys.context.packageReviews = sys.context.packageReviews || {};
            latest.areas.forEach(function(a){sys.context.packageReviews[a.key]={number:latest.number,by:ctx.user.id,at:Date.now()};});
            (sys.context.package||[]).forEach(function(d){d.reviewed=true;});
            K().syncMilestones(sys);
            result = AIAE.lifecycle.approve(sys, 'context', { by: ctx.user.id, role: 'dataOwner', packageVersion: version.number, requestOthers: false });
            if (!result || !result.ok || !result.approved) return;
            var at = sys.gates.context.approvedAt;
            if (sys.gates.context.signoffs && sys.gates.context.signoffs.dataOwner) sys.gates.context.signoffs.dataOwner.version = version.number;
            var record = { version: version.number, by: ctx.user.id, at: at, role: 'dataOwner',
              content: U.clone(version), sources: U.clone(version.sources), questionnaire: U.clone(version.questionnaire),
              reviews: U.clone(sys.context.packageReviews || {}) };
            if (!sys.context.packageApprovals) sys.context.packageApprovals = {};
            sys.context.packageApprovals[version.number] = record;
            sys.context.approval = U.clone(record);
            if (AIAE.CHECKPOINTS && sys.checkpoint && AIAE.CHECKPOINTS.indexOf(sys.checkpoint) < AIAE.CHECKPOINTS.indexOf('context.approved')) sys.checkpoint = 'context.approved';
          });
          if (!result || !result.ok || !result.approved) { ui().toast({ tone: 'warning', text: result && result.reason || 'Sign in and review the current version before approving.' }); return false; }
          ui().toast({ tone: 'success', title: 'Context Package version ' + version.number + ' approved', text: 'Opening Requirements.' });
          ui().advanceAfterApproval(ctx,'context');
          return true;
        });
      },
      'gate-approve': function (ctx, el) {
        var gk = (el && el.getAttribute && el.getAttribute('data-gate')) || 'context';
        if (gk === 'context') {
          return AIAE.registry.pages.context.actions['ctx-pkg-approve'](ctx, el);
        }
        return ui().approveGate(ctx, gk);
      },
      'ctx-pkg-request-changes': function (ctx) {
        ctx.ui.requestChangesSheet(ctx,'context',{topic:'Context package',version:currentPackage(ctx).number,
          onRequest:function(sys,note,document){var c=sys.context;c.understandingChangeRequests=c.understandingChangeRequests||[];c.understandingChangeRequests.push({note:note,by:ctx.user.id,at:Date.now(),document:document,basis:K().understandingBasis(sys,AIAE.content(sys,'context'))});c.understandingApproval=null;AIAE.lifecycle.requestChanges(sys,'context',[{target:'Context package',problem:note,document:document}],{by:ctx.user.id});}
        });
      },
      'ctx-review-package': function (ctx) {
        AIAE.ui.toast({ tone: 'info', text: 'Review each content area in the current package version.' });
      },
      'ctx-change-doc': function (ctx, el) {
        AIAE.registry.pages.context.actions['ctx-pkg-edit'](ctx, el);
      }
    },
    forms: {
      'ctx-additional-clarifications': function(ctx,form,data){
        if(AIAE.preview||!ctx.user)return;
        var rows=additionalClarifications(ctx),answers={},errors={};
        rows.forEach(function(q){
          var text=String(data['clarify-'+q.id+'-text']||'').trim();
          var previous = clarificationResponse(q);
          var answer = clarificationRecord(q, text, previous);
          if (clarificationRequired(q) && answer.skippedByChoice && (text || previous.outcome !== 'skipped')) errors[q.id]='Enter an answer or type “Not sure”.';
          else if (text.length > 8000) errors[q.id]='Keep your answer within 8,000 characters.';
          answers[q.id] = answer;
        });
        page.additionalErrors=errors;
        if(Object.keys(errors).length){keepClarificationEdits(ctx, true, rows, data);ctx.rerender();ctx.ui.toast({tone:'warning',text:'Complete the highlighted clarification questions.'});return;}
        commitSys(ctx,'Save document clarification answers',function(sys){
          var c=sys.context,at=Date.now();c.additionalClarificationVersions=c.additionalClarificationVersions||[];
          c.additionalClarificationVersions.push({at:at,by:ctx.user.id,previous:U.clone({decisions:c.questions,packageQuestions:c.packageQuestions||[]})});
          rows.forEach(function(q){var answer=answers[q.id],rec=q.origin==='package'?(c.packageQuestions||[]).find(function(x){return x.id===q.id;}):(c.questions||[]).find(function(x){return x.id===q.id;});if(!rec)return;
            if(q.origin==='decision'&&answer.status === 'answered')rec=K().answer(sys,AIAE.content(sys,'context'),q.id,answer.answer,at);
            Object.assign(rec,{status:answer.status,answer:answer.answer,answerLabel:answer.answerLabel,skippedByChoice:answer.skippedByChoice,unknown:answer.unknown,answeredBy:ctx.user.id,at:at});
            if(AIAE.chat)AIAE.chat.recordAnswer(sys,'context','followup-'+q.id,q.text,answer.answerLabel,at);
          });
          K().syncMilestones(sys);
          setClarificationDraft(ctx, true, null);
        });
        page.additionalErrors={};ctx.ui.toast({tone:'success',text:'Answers saved. Review the updated context before generating a new Context Package.'});ctx.nav.setView('analysis');
      },

      'ctx-pkg-preview': function (ctx, form, data) {
        var base = page.packageBase, draft = page.packageDraft, latest = latestPackage(ctx);
        if (!page.packageEditing || !base || !draft || data.projectId !== ctx.sys.id || Number(data.baseNumber) !== base.number || (latest ? latest.number : 0) !== base.number || JSON.stringify(base.basis) !== JSON.stringify(K().packageBasis(ctx.sys))) {
          page.packageError = 'This draft is stale or belongs to another project. Reopen Edit draft from current inputs.'; ctx.rerender(); return;
        }
        var eligible = (ctxSlice(ctx).sources || []).filter(function (s) { return !sourceHeld(s); }).map(function (s) { return s.id; });
        var people = clarificationPeople(ctx);
        var areas = draft.areas.map(function (a) {
          var text = String(data['text-' + a.key] || '').trim(), links = data.getAll ? data.getAll('links-' + a.key) : [], ownerId = String(data['owner-' + a.key] || ''), action = String(data['action-' + a.key] || '').trim();
          return { key: a.key, title: a.title, text: text || 'Not recorded', sourceIds: links, pending: !text || text === 'Not recorded' ? { ownerId: ownerId || null, action: action || null } : null };
        });
        page.packageDraft.areas = areas;
        if (areas.length !== 10 || areas.some(function (a) { return !a.key || a.sourceIds.some(function (id) { return eligible.indexOf(id) === -1; }) || a.pending && (!a.pending.action || !people.some(function (p) { return p.id === a.pending.ownerId; })); })) {
          page.packageError = 'Every pending area needs a workspace owner and Next action; source links must be eligible supplied inputs.'; ctx.rerender(); return;
        }
        var candidate = U.clone(draft); delete candidate.legacy; candidate.areas = areas; candidate.projectId = ctx.sys.id; candidate.basis = U.clone(base.basis); candidate.by = ctx.user && ctx.user.id || null; candidate.at = Date.now(); candidate.status = 'draft'; candidate.approval = null;
        page.packagePreview = candidate; page.packageError = null; ctx.rerender();
      },
      'ctx-gap-save': function (ctx, form, data) {
        var id = String(data.gapId || ''), exists = (C(ctx).topics || []).some(function (topic) { return (topic.facts || []).some(function (f) { return f.id === id && (f.gap || f.conflict); }); });
        if (!exists) return;
        var ownerId = String(data.ownerId || '');
        if (ownerId && !clarificationPeople(ctx).some(function (p) { return p.id === ownerId; })) { page.gapError = 'Choose a person in this workspace.'; ctx.rerender(); return; }
        commitSys(ctx, 'Save pending input', function (sys) {
          if (!sys.context.gapDetails) sys.context.gapDetails = {};
          sys.context.gapDetails[id] = { impact: String(data.impact || '').trim(), priority: String(data.priority || ''), ownerId: ownerId || null, treatment: String(data.treatment || ''), action: String(data.action || '').trim(), by: ctx.user && ctx.user.id || null, at: Date.now() };
        });
        page.gapEditing = null; page.gapError = null;
      },
      'ctx-source-save': function (ctx, form, data) {
        var src = (ctxSlice(ctx).sources || []).filter(function (s) { return s.id === data.sourceId; })[0];
        if (!src) return;
        var version = String(data.version || '').trim(), ownerId = String(data.ownerId || ''), permittedUse = String(data.permittedUse || '').trim();
        var pendingOwnerId = String(data.pendingOwnerId || ''), action = String(data.pendingAction || '').trim();
        var people = clarificationPeople(ctx);
        if ((ownerId && !people.some(function (p) { return p.id === ownerId; })) || ((!version || !ownerId || !permittedUse) && (!people.some(function (p) { return p.id === pendingOwnerId; }) || !action))) {
          page.sourceDraft = U.clone(data); page.sourceError = 'Choose a workspace person and a Next action for missing details, or complete all source details.'; ctx.rerender(); return;
        }
        commitSys(ctx, 'Save source details', function (sys) {
          var s = (sys.context.sources || []).filter(function (item) { return item.id === data.sourceId; })[0]; if (!s) return;
          s.version = version || null; s.ownerId = ownerId || null; s.permittedUse = permittedUse || null;
          s.metadataPending = version && ownerId && permittedUse ? null : { ownerId: pendingOwnerId, action: action };
        });
        page.sourceEditing = null; page.sourceDraft = null; page.sourceError = null;
      },
      'ctx-clarifications': function (ctx, form, data) {
        var all = ctxSlice(ctx).clarifications || [], errors = {}, answers = {};
        all.forEach(function (q) {
          var text = String(data['clarify-' + q.id + '-text'] || '').trim();
          var previous = clarificationResponse(q);
          var answer = clarificationRecord(q, text, previous);
          if (clarificationRequired(q) && answer.skippedByChoice && (text || previous.outcome !== 'skipped')) errors[q.id] = 'Enter an answer or type “Not sure”.';
          else if (text.length > 8000) errors[q.id] = 'Keep your answer within 8,000 characters.';
          answers[q.id] = answer;
        });
        page.clarifyErrors = errors;
        if (Object.keys(errors).length) {
          keepClarificationEdits(ctx, false, all, data);
          ctx.ui.toast({ tone: 'warning', text: 'Complete the highlighted clarification questions.' });
          ctx.rerender();
          var firstError = document.querySelector('[data-clarification][data-error="1"]');
          if (firstError) { firstError.setAttribute('tabindex', '-1'); firstError.focus(); firstError.scrollIntoView({ block: 'center' }); }
          return;
        }
        var now = Date.now(), actor = ctx.session.userId || null;
        if(AIAE.preview){
          demoClarifications[ctx.sys.id] = all.map(function (q) { return Object.assign({}, q, answers[q.id], { answeredBy: actor, at: now }); });
          setClarificationDraft(ctx, false, null);
          page.clarifyEditing=false;page.clarifyVersion=null;ctx.rerender();ctx.ui.toast({tone:'success',text:'Clarification answers updated.'});return;
        }
        commitSys(ctx, 'Save clarifications', function (sys) {
          var c = sys.context;
          if (!c.clarificationVersions) {
            c.clarificationVersions = [];
            if ((c.clarifications || []).some(function (q) { return q.status !== 'pending'; })) c.clarificationVersions.push({ number: 0, at: null, by: null, legacy: true, questions: U.clone(c.clarifications) });
          }
          (sys.context.clarifications || []).forEach(function (q) {
            if (q.status === 'answered' || q.status === 'skipped') AIAE.chat.recordAnswer(sys, 'context', 'clarification-' + q.id, q.text, q.answerLabel + (q.secondaryAnswerLabel ? '\n' + q.secondaryAnswerLabel : ''), q.at);
            Object.assign(q, answers[q.id], { answeredBy: actor, at: now });
            AIAE.chat.recordAnswer(sys, 'context', 'clarification-' + q.id, q.text, q.answerLabel + (q.secondaryAnswerLabel ? '\n' + q.secondaryAnswerLabel : ''), q.at);
          });
          c.clarificationVersions.push({ number: c.clarificationVersions.length ? c.clarificationVersions[c.clarificationVersions.length - 1].number + 1 : 1, at: now, by: actor, questions: U.clone(c.clarifications) });
          K().applyClarifications(sys, C(ctx));
          sys.context.sources.forEach(function (source) { if (source.status === 'quarantined') return; if (source.unreadable) source.status = 'unreadable'; else if (source.status !== 'unreadable') source.status = 'queued'; });
          setClarificationDraft(ctx, false, null);
        });
        page.clarifyEditing = false; page.clarifyVersion = null;
        ctx.jobs.start(ctx.sys.id, 'context.analysis');
        AIAE.nav.setView('analysis');
        window.scrollTo(0, 0);
      },
      'ctx-need-save': function (ctx, form, data) {
        var text = String(data.text || '').trim();
        if (!text) return;
        page.describing = null;
        commitSys(ctx, 'Describe', function (sys) { sys.context.stillNeed[data.need] = 'described'; sys.context.stillNeedText[data.need] = text; });
      },
      'ctx-compose': function (ctx, form, data) {
        var text = String(data.message || '').trim();
        if (!text) return;
        var q = currentQ(ctx);
        if (q && page.composeMode !== 'ask') {
          var def = qDefs(ctx).filter(function (x) { return x.id === q.id; })[0];
          commitSys(ctx, 'Answer in words', function (sys) { var rec = K().answer(sys, C(ctx), q.id, text); if (rec) { rec.custom = true; rec.answerLabel = text; } afterAnswer(sys, def); });
        } else AIAE.chat.send(ctx, 'context', text);
      }
    },
    onLeave: function () { page.timers.forEach(clearTimeout); }
  });
  function scrollToQuestion(el) {
    var card = el.querySelector('.p-context-qwrap .c-question') || el.querySelector('.p-context-complete');
    var key = card ? (card.getAttribute('data-question') || 'complete') : null;
    if (!card || key === page.lastQ) return;
    var first = page.lastQ === null;
    page.lastQ = key;
    if (!first && card.scrollIntoView) card.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
})();
