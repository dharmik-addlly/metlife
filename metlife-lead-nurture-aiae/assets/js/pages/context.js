/* AIAE Lead Nurturing — pages/context.js. Owner: package B2.
 * Context stage: clarify = dynamic questions generated from the uploaded files, analysis = Understanding (reading timeline →
 * "Here's what I understood" + "What I still need"), questions = Conversation (one question at a time), documents = Context
 * package (6 AIAE documents + the Data Owner gate). Content and the slice live in data/context.js (AIAE.contextKit). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var K = function () { return AIAE.contextKit; };
  function ui() { return AIAE.ui; }
  var page = { understandingTab: null, activeTopic: 0, showAllFacts: false, focusQ: null, panelOpen: null, composeMode: 'answer', clarifyDraft: null, clarifyIntents: {}, clarifyErrors: {}, clarifyEditing: false, clarifyVersion: null, sourceEditing: null, sourceDraft: null, gapEditing: null, sourceError: null, gapError: null, packageVersion: null, packageVersionSys: null, packageEditing: false, packageDraft: null, packageBase: null, packagePreview: null, packageError: null, packageReopened: null, packageReopenError: null, flash: null, flashAt: 0, lastQ: null, timers: [] };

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
  function dataOwner(ctx) { return personName(AIAE.model.stageApprovers(ctx.sys, 'context').dataOwner); }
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
      ${ui.input({ name: 'version', label: 'Recorded version', value: draft.version !== undefined ? draft.version : src.version || '', placeholder: 'Enter supplied version' })}
      <label class="c-label" for="ctx-source-owner">Accountable owner</label><select class="c-select" id="ctx-source-owner" name="ownerId"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw((draft.ownerId !== undefined ? draft.ownerId : src.ownerId) === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>
      ${ui.input({ name: 'permittedUse', label: 'Permitted use', value: draft.permittedUse !== undefined ? draft.permittedUse : src.permittedUse || '', placeholder: 'Enter recorded permitted use' })}
      <p class="u-subtle">If details remain missing, record who will provide them and the next action.</p>
      <label class="c-label" for="ctx-source-pending-owner">Pending input owner</label><select class="c-select" id="ctx-source-pending-owner" name="pendingOwnerId"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw((draft.pendingOwnerId !== undefined ? draft.pendingOwnerId : pending.ownerId) === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>
      ${ui.input({ name: 'pendingAction', label: 'Next action', value: draft.pendingAction !== undefined ? draft.pendingAction : pending.action || '', placeholder: 'How will the missing detail be confirmed?' })}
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
    return answer && answer.status === 'answered' && answer.answer !== 'ask' ? answer : null;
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
  function fileInput(id, attrs) { return h`<input type="file" class="sr-only" id="${id}" data-ctx-file data-handled tabindex="-1" ${raw(attrs)}>`; }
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
  function clarificationPeople(ctx) {
    return Object.keys(AIAE.registry.people || {}).map(function (id) { return AIAE.registry.people[id]; }).filter(function (p) {
      return p.market === ctx.sys.market || (p.roles && p.roles[ctx.sys.workspaceId]);
    });
  }
  function clarificationSourceOptions(ctx) {
    return (ctxSlice(ctx).sources || []).map(function (s) { return { source: s, unavailable: s.status === 'quarantined' || s.status === 'unreadable' || !!s.unreadable }; });
  }
  function currentClarificationText(q) { return q.id === 'clarify-workflows' ? 'Which workflows or lead segments should this project cover?' : q.text; }
  function currentClarificationWhy(q) { return q.id === 'clarify-goal' ? 'AIAE traces requirements and expected business outcomes to this goal.' : q.why; }
  function storedCustom(q, secondary) {
    var value = secondary ? q.secondaryAnswer : q.answer;
    var known = (secondary ? q.secondary.options : q.options || []).map(function (o) { return String(o.value); });
    return String(value || '').split('|').filter(function (v) { return v && known.indexOf(v) === -1; });
  }
  function draftValue(q, suffix, fallback, readOnly) {
    var key = 'clarify-' + q.id + (suffix || '');
    return !readOnly && page.clarifyDraft && Object.prototype.hasOwnProperty.call(page.clarifyDraft, key) ? page.clarifyDraft[key] : fallback;
  }
  function unclearFields(ctx, q, suffix, readOnly) {
    var key = 'clarify-' + q.id + (suffix || ''), rec = suffix ? q.secondaryUnknown : q.unknown;
    var owners = clarificationPeople(ctx), selected = draftValue(q, suffix + '-owner', rec && rec.ownerId || '', readOnly);
    var values = suffix ? clarifyValue(q, '-secondary') : clarifyValue(q);
    return h`<div class="p-context-clarification__unknown" data-unknown-for="${key}">
      <label class="c-label" for="${key}-owner">Input owner</label><select class="c-select" id="${key}-owner" name="${key}-owner"><option value="">Choose a person</option>${owners.map(function (p) { return h`<option value="${p.id}"${raw(selected === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>
      ${ctx.ui.input({ name: key + '-action', label: 'Next action', value: draftValue(q, suffix + '-action', rec && rec.action || '', readOnly), placeholder: 'What will resolve this input?' })}
    </div>`;
  }
  function clarifyValue(q, suffix, readOnly) {
    var key = 'clarify-' + q.id + (suffix || '');
    if (!readOnly && page.clarifyDraft && Object.prototype.hasOwnProperty.call(page.clarifyDraft, key)) return page.clarifyDraft[key];
    if (!suffix && q.status === 'skipped') return [q.skippedByChoice ? '__skip' : '__unsure'];
    if (suffix && q.secondaryUnknown) return ['__unsure'];
    var value = suffix === '-secondary' ? q.secondaryAnswer : q.answer;
    var selected = value ? String(value).split('|') : [];
    return storedCustom(q, !!suffix).length ? selected.filter(function (v) { return storedCustom(q, !!suffix).indexOf(v) === -1; }).concat('__other') : selected;
  }
  function clarifyChoices(q, secondary, ctx) {
    var def = secondary || q;
    var options = (def.options || []).slice();
    if (!secondary && q.id === 'clarify-source') options = clarificationSourceOptions(ctx).map(function (entry) {
      return { value: entry.source.id, label: entry.source.name + (entry.unavailable ? ' · unavailable (' + (entry.source.status === 'quarantined' ? 'quarantined' : 'unreadable') + ')' : ''), disabled: entry.unavailable };
    }).concat([{ value: 'ask-on-conflict', label: 'Ask me whenever sources conflict' }]);
    return options.concat([{ value: '__other', label: 'Other' }, { value: '__unsure', label: 'Not sure' }, { value: '__skip', label: 'Skip' }]);
  }
  function clarificationField(ctx, q, index, readOnly) {
    var ui = ctx.ui, name = 'clarify-' + q.id, err = !readOnly && page.clarifyErrors[q.id];
    function valueFor(suffix) { return clarifyValue(q, suffix, readOnly); }
    function fieldValue(suffix, fallback) { return draftValue(q, suffix, fallback, readOnly); }
    var values = valueFor(), intent = values.indexOf('__skip') !== -1 ? 'Skip' : values.indexOf('__unsure') !== -1 ? 'Not sure' : values.indexOf('__other') !== -1 ? 'Other' : values.length ? 'Sure' : (!readOnly && page.clarifyIntents[q.id]) || '';
    var main = ui.chipSelect({ name: name, label: q.text, hideLabel: true, options: clarifyChoices(q, null, ctx), value: valueFor(), multiple: !!q.multiple, action: 'ctx-clarify-select' });
    var secondary = q.secondary ? h`<div class="p-context-clarification__secondary"><span class="p-context-clarification__sublabel">${q.secondary.label}</span>
      ${ui.chipSelect({ name: name + '-secondary', label: q.secondary.label, hideLabel: true, options: clarifyChoices(q, q.secondary), value: valueFor('-secondary'), multiple: q.secondary.multiple !== false, action: 'ctx-clarify-select' })}
      <div class="p-context-clarification__other">${ui.input({ name: name + '-secondary-other', label: 'Other success measure', value: fieldValue('-secondary-other', storedCustom(q, true).join(', ')), placeholder: 'Type another measure' })}</div>${unclearFields(ctx, q, '-secondary', readOnly)}
    </div>` : '';
    return h`<li class="p-context-clarification" data-clarification="${q.id}"${raw(err ? ' data-error="1"' : '')}>
      <span class="p-context-clarification__num" aria-hidden="true">${index + 1}</span>
      <fieldset class="p-context-clarification__body"${raw(readOnly ? ' disabled' : '')}><div class="p-context-clarification__title"><h3>${currentClarificationText(q)}</h3><span>${q.required ? 'Required' : 'Optional'}</span></div>
        <p>${currentClarificationWhy(q)}</p><div class="ctx-answer-intent" aria-label="Answer approach">${['Sure', 'Skip', 'Not sure', 'Other'].map(function (label) { return h`<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="ctx-answer-intent" data-intent="${label}" aria-pressed="${String(intent === label)}">${label}</button>`; })}</div><div class="ctx-answer-details"${raw(intent !== 'Sure' ? ' hidden' : '')}>${main}</div>
        <div class="p-context-clarification__other">${ui.input({ name: name + '-other', label: 'Other answer', value: fieldValue('-other', storedCustom(q, false).join(', ')), placeholder: 'Type another answer' })}</div>${unclearFields(ctx, q, '', readOnly)}
        ${secondary}<div class="p-context-clarification__source"${raw(readOnly ? ' hidden' : '')}><label class="c-label" for="${name}-source">Source</label><select class="c-select" id="${name}-source" name="${name}-source"><option value="person"${raw(fieldValue('-source', q.sourceRef && q.sourceRef.kind === 'file' ? q.sourceRef.id : 'person') === 'person' ? ' selected' : '')}>My answer</option>${clarificationSourceOptions(ctx).map(function (entry) { var s = entry.source, selected = fieldValue('-source', q.sourceRef && q.sourceRef.kind === 'file' ? q.sourceRef.id : 'person'); return h`<option value="${s.id}"${raw(entry.unavailable ? ' disabled' : '')}${raw(selected === s.id ? ' selected' : '')}>${s.name}${entry.unavailable ? ' · unavailable (' + (s.status === 'quarantined' ? 'quarantined' : 'unreadable') + ')' : ''}</option>`; })}</select></div>${err ? h`<p class="p-context-clarification__error" role="alert">${ui.icon('alert-circle', { size: 14 })}${err}</p>` : ''}
        ${readOnly ? h`<p class="p-context-clarification__meta">Source: ${q.sourceRef ? q.sourceRef.kind === 'file' ? q.sourceRef.name : 'My answer' : 'Not recorded'} · Answered by: ${q.answeredBy && AIAE.person(q.answeredBy) ? AIAE.person(q.answeredBy).name : 'Not recorded'}</p>` : ''}
      </fieldset>
    </li>`;
  }
  function clarificationReviewActions(ctx) {
    var ui = ctx.ui;
    return h`<div class="u-row">${ui.button({ label: 'Edit latest answers', variant: 'secondary', icon: 'edit', action: 'ctx-edit-clarifications' })}${ui.button({ label: 'Review Understanding', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'analysis' }) })}</div>`;
  }
  function viewClarify(ctx, options) {
    options = options || {};
    var ui = ctx.ui, c = ctxSlice(ctx), all = options.questions || c.clarifications || [];
    var footerActions = options.readOnly
      ? clarificationReviewActions(ctx)
      : options.editing
      ? h`<div class="u-row">${ui.button({ label: 'Cancel', variant: 'tertiary', action: 'ctx-cancel-clarification-edit' })}${ui.button({ label: 'Save changes and review Understanding', variant: 'primary', iconRight: 'arrow-right', type: 'submit' })}</div>`
      : ui.button({ label: 'Continue to Understanding', variant: 'primary', iconRight: 'arrow-right', type: 'submit' });
    return h`<div class="p-context-clarify">${heldClarificationNotice(ctx)}
      <form class="p-context-clarifyform" data-form="${options.readOnly ? 'ctx-clarification-review' : 'ctx-clarifications'}" data-tour="clarification-form" novalidate>
        <header class="ctx-reference-cover" data-tour="context-page-intro"><div><span class="p-context-package-doc__eyebrow">AIAE generated context · Clarification</span><h2>${ctx.sys.name}</h2><p>Clarification questions · answers save together and feed Understanding.</p></div><dl class="ctx-reference-stats"><div><dd>${c.sources.filter(function (s) { return !sourceHeld(s); }).length}</dd><dt>Sources</dt></div><div><dd>${all.filter(function (q) { return q.status !== 'pending'; }).length}/${all.length}</dd><dt>Answered</dt></div></dl></header>
        <div class="ctx-clarification-layout"><aside class="ctx-clarification-inputs"><h3>Your inputs</h3><p>Sources used for these questions</p>${inputsStrip(ctx)}</aside><ol class="p-context-clarifications">${all.map(function (q, i) { return clarificationField(ctx, q, i, options.readOnly); })}</ol></div>
        <footer class="p-context-clarifyform__foot"><span>${all.length} questions · ${options.readOnly ? 'saved answers' : 'answers save together'}</span>${footerActions}</footer>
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
    var answered = all.filter(function (q) { return q.status === 'answered'; }).length;
    var unresolved = all.filter(function (q) { return q.status === 'skipped'; }).length + all.filter(function (q) { return !!q.secondaryUnknown; }).length;
    return h`<div class="p-context-clarify" data-clarification-review data-tour="clarification-review">
      <section class="p-context-clarifyreview__head">
        <div class="p-context-clarifyreview__status"><span class="p-context-clarifyreview__icon">${ui.icon('check', { size: 18 })}</span><div><h2>Answered ${answered} · Unresolved ${unresolved}</h2><p>${selected.legacy ? 'Saved answers · version, date and author not recorded.' : 'Questionnaire version ' + selected.number + ' · ' + (selected.at ? U.fmtDate(selected.at, ctx.sys.market) : 'Date not recorded') + ' · ' + (AIAE.person(selected.by) ? AIAE.person(selected.by).name : 'Author not recorded')}${unresolved ? ' · Unresolved inputs remain pending.' : ''}</p></div></div>
        <div class="p-context-clarifyreview__actions">${clarificationReviewActions(ctx)}</div>
      </section>
      ${versions.length > 1 ? h`<div class="p-context-clarifyreview__version"><label class="c-label" for="ctx-clarification-version">Questionnaire version</label><select class="c-select" id="ctx-clarification-version" data-action="ctx-clarification-version">${versions.map(function (v) { return h`<option value="${v.number}"${raw(v.number === selected.number ? ' selected' : '')}>${v.legacy ? 'Previous saved answers' : 'Version ' + v.number}</option>`; })}</select></div>` : ''}
      ${viewClarify(ctx, { readOnly: true, questions: all })}
    </div>`;
  }

  function viewConversation(ctx) {
    if (ctx.sim === 'loading') return h`<div class="p-context-clarify"><p role="status">Loading clarification questions — simulated state</p>${ctx.ui.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'error') return ctx.ui.errorState({ title: 'Clarification loading error — simulated state', body: 'Saved answers and files are unchanged. Try again to return to the conversation.', retryAction: 'ctx-retry-conversation' });
    if (ctx.sim === 'empty') return ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'No clarification inputs — simulated state', body: 'Saved answers and files are unchanged. Return to the conversation to continue.', actions: [ctx.ui.button({ label: 'Return to saved conversation', variant: 'primary', action: 'ctx-retry-conversation' })] });
    if (!ctxSlice(ctx).sources.length) return h`<div class="p-context-clarify">${inputsStrip(ctx)}${ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'A starting input is needed', body: 'Add a project input before answering clarification questions. Source reading remains pending.', actions: [ctx.ui.button({ label: 'Add starting input', variant: 'primary', icon: 'upload', action: 'ctx-pick', data: { input: 'ctx-strip-file' } })] })}</div>`;
    if (pendingClarifications(ctx).length) return viewClarify(ctx);
    if (page.clarifyEditing) return viewClarify(ctx, { editing: true });
    return viewClarificationReview(ctx);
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
    var content2 = h`
      <section class="p-context-analysis-loader" data-tour="analysis-timeline" aria-labelledby="ctx-read-h" aria-live="polite">
        <span class="p-context-analysis-loader__icon" aria-hidden="true">${started ? h`<span class="p-context-analysis-loader__spinner"></span>` : ui.icon('files', { size: 22 })}</span>
        <div class="p-context-analysis-loader__copy" data-tour="context-page-intro">
          <h2 class="p-context-h2" id="ctx-read-h">${started ? 'Processing eligible inputs · sample state' : 'Ready to process eligible inputs · sample state'}</h2>
          <p>${read} read · ${reading} reading · ${eligible.length - read - reading} queued · ${held} held</p>
        </div>
        ${started ? h`<strong class="p-context-analysis-loader__percent">${pct}%</strong>` : ui.button({ label: 'Start analysis', variant: 'primary', icon: 'play', action: 'ctx-start-reading' })}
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
        return h`<li data-gap-id="${f.id}"><strong>${item.topic.title} · ${f.gap ? 'Gap' : 'Decision'}</strong><span>${f.text}</span><span>Source: ${src ? src.name : f.cite && f.cite.docId ? 'Unavailable source' : 'Assumption'}</span>
          <span>Impact: ${rec.impact || 'Not recorded'} · Priority: ${rec.priority || 'Not recorded'}</span><span>Owner: ${understandingOwner(rec.ownerId)} · Treatment: ${rec.treatment || 'Not recorded'} · Next action: ${rec.action || 'Not recorded'}</span>
          ${ui.button({ label: 'Edit pending input', variant: 'tertiary', size: 'sm', action: 'ctx-gap-edit', data: { gap: f.id } })}
          ${page.gapEditing === f.id ? h`<form class="p-context-detail-form" data-form="ctx-gap-save"><input type="hidden" name="gapId" value="${f.id}">${ui.input({ name: 'impact', label: 'Impact', value: rec.impact || '', placeholder: 'What work is affected?' })}
            <label class="c-label" for="ctx-gap-priority">Priority</label><select class="c-select" id="ctx-gap-priority" name="priority"><option value="">Not recorded</option>${['High', 'Medium', 'Low'].map(function (v) { return h`<option value="${v}"${raw(rec.priority === v ? ' selected' : '')}>${v}</option>`; })}</select>
            <label class="c-label" for="ctx-gap-owner">Accountable person</label><select class="c-select" id="ctx-gap-owner" name="ownerId"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw(rec.ownerId === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>
            <label class="c-label" for="ctx-gap-treatment">Treatment</label><select class="c-select" id="ctx-gap-treatment" name="treatment"><option value="">Not recorded</option>${['Follow up', 'Hold'].map(function (v) { return h`<option value="${v}"${raw(rec.treatment === v ? ' selected' : '')}>${v}</option>`; })}</select>
            ${ui.input({ name: 'action', label: 'Next action', value: rec.action || '', placeholder: 'How will this be resolved?' })}${page.gapError ? h`<p class="p-context-detail-error" role="alert">${page.gapError}</p>` : ''}<div class="u-row">${ui.button({ label: 'Save pending input', variant: 'primary', size: 'sm', type: 'submit' })}${ui.button({ label: 'Cancel', variant: 'tertiary', size: 'sm', action: 'ctx-gap-cancel' })}</div></form>` : ''}
        </li>`;
      })}</ul>` : h`<p>No topic gaps or decisions are currently listed.</p>`}</div>
    </section>`;
  }
  function sourceForFact(ctx, f) { var id = f.cite && f.cite.docId; return (ctxSlice(ctx).sources || []).filter(function (s) { return s.id === id || s.docId === id; })[0] || null; }
  function factEvidenceState(ctx, f) {
    if (f.cite && f.cite.docId && sourceHeld(sourceForFact(ctx, f))) return 'Held source';
    if (f.gap || f.conflict && conflictPending(ctx)) return 'Needs review';
    if (!f.cite || f.cite.kind === 'assumption' || !f.cite.docId) return 'Assumption';
    return 'Source-linked draft';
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
      var acts = st === 'open' ? h`${fileInput(inputId, 'data-need="' + it.id + '"')}${pickBtn(ctx, inputId, 'Upload')}${ui.button({ label: 'Describe instead', variant: 'tertiary', size: 'sm', action: 'ctx-need-describe', data: { need: it.id } })}${ui.button({ label: 'I don\'t have this', variant: 'tertiary', size: 'sm', action: 'ctx-need-none', data: { need: it.id } })}`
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
  function combinedUnderstanding(ctx, content) {
    var sys = ctx.sys, c = ctxSlice(ctx), ui = ctx.ui;
    var answered = (c.clarifications || []).filter(function (q) { return q.status === 'answered'; }).length;
    var unresolved = (c.clarifications || []).filter(function (q) { return q.status === 'skipped'; }).length + (c.clarifications || []).filter(function (q) { return !!q.secondaryUnknown; }).length;
    var eligible = (c.sources || []).filter(function (s) { return !sourceHeld(s); }).length, held = (c.sources || []).length - eligible;
    var catMap = { target: 'process', route: 'process', 'hand-off': 'process', database: 'data', table: 'data', mail: 'channel', shield: 'constraint', flask: 'test' };

    var sections = (content.topics || []).map(function (topic, idx) {
      var facts = topic.facts || [];
      var hasConflict = facts.some(function (f) { return f.conflict && conflictPending(ctx); });
      var hasGap      = facts.some(function (f) { return f.gap; });
      var resolved    = facts.some(function (f) { return f.conflict && conflictAnswer(ctx); });
      var states = facts.map(function (f) { return factEvidenceState(ctx, f); });
      var evidenceState = states.indexOf('Held source') !== -1 ? 'Held source' : states.indexOf('Needs review') !== -1 ? 'Needs review' : states.indexOf('Assumption') !== -1 ? 'Assumption' : 'Source-linked draft';

      var stmts = facts.filter(function (f) { return factEvidenceState(ctx, f) !== 'Held source'; }).map(function (f) {
        var saved = c.facts[f.id] || {};
        var dec   = f.conflict && conflictAnswer(ctx);
        return saved.value || (dec && dec.answerLabel) || f.text;
      }).filter(Boolean);
      var citeIds = [];
      facts.forEach(function (f) {
        if (f.cite && f.cite.docId && !sourceHeld(sourceForFact(ctx, f)) && citeIds.indexOf(f.cite.docId) === -1) citeIds.push(f.cite.docId);
      });

      var cat        = catMap[topic.icon] || 'process';
      var synthesis  = stmts.join(' ') || 'No usable statements from the supplied sources yet.';

      var sourcesHtml = citeIds.length
        ? h`<div class="p-context-understanding__sources">${citeIds.map(function (id) { return ui.sourceChip(id); })}</div>`
        : '';

      var callouts = [];
      if (hasConflict) {
        var cf = content.conflict;
        var cfTitle = cf ? cf.title : 'Sources disagree';
        callouts.push(h`<div class="u-callout u-callout--warn"><span class="u-callout__icon">${ui.icon('alert-triangle', { size: 13 })}</span><div><strong>${cfTitle}</strong><p>Record the decision below or review the conversation.</p>${ui.button({ label: 'Review conversation', variant: 'tertiary', size: 'sm', action: 'shell-toggle-ask' })}</div></div>`);
      } else if (resolved) {
        var dec2 = conflictAnswer(ctx);
        callouts.push(h`<div class="u-callout u-callout--ok"><span class="u-callout__icon">${ui.icon('check-circle', { size: 13 })}</span><span>Business answer recorded${dec2 ? ' — ' + dec2.answerLabel : ''} · approval remains pending.</span></div>`);
      }
      if (hasGap) {
        callouts.push(h`<div class="u-callout u-callout--info"><span class="u-callout__icon">${ui.icon('help', { size: 13 })}</span><span>Missing detail · record its impact, owner and next action in Pending inputs and decisions.</span></div>`);
      }

      var drawerId = 'u-ev-' + idx;
      var evRows = facts.map(function (f) {
        var source = f.cite && f.cite.docId ? sourceForFact(ctx, f) : null, unavailable = f.cite && f.cite.docId && sourceHeld(source);
        var src   = f.cite && f.cite.docId ? unavailable ? h`<span class="u-ev-flag u-ev-flag--gap">${source ? source.name + ' · ' + (source.quarantineReason || (source.unreadable || source.status === 'unreadable' ? 'Unreadable' : 'Quarantined')) : 'Source not supplied'} · unavailable</span>` : ui.sourceChip(f.cite.docId) : h`<span class="u-ev-assumption">Assumption</span>`;
        var flags = f.gap ? h`<span class="u-ev-flag u-ev-flag--gap">Gap</span>` : f.conflict ? h`<span class="u-ev-flag u-ev-flag--conflict">Conflict</span>` : '';
        var correction = c.facts[f.id] || {};
        return h`<li class="u-ev-row"><span class="u-ev-quote">Original statement: "${f.text}"</span>${correction.value ? h`<span>Current user correction: "${correction.value}" · ${understandingOwner(correction.by)}${correction.at ? ' · ' + U.fmtDate(correction.at, sys.market) : ''}</span>` : ''}<span class="u-ev-meta">${src}${flags}<span>${factEvidenceState(ctx, f)}</span></span><span class="u-row">${ui.button({ label: 'Correct this', variant: 'tertiary', size: 'sm', icon: 'edit', action: 'ctx-fact-fix', data: { fact: f.id } })}${f.conflict ? ui.button({ label: 'Review conversation', variant: 'tertiary', size: 'sm', action: 'shell-toggle-ask' }) : ''}</span></li>`;
      });
      var drawer = h`<div class="u-drawer" id="${drawerId}" hidden><ul class="u-ev-list">${evRows}</ul></div>`;
      var toggle = h`<button type="button" class="u-drawer-toggle" data-action="ctx-toggle-evidence" data-target="${drawerId}" data-count="${facts.length}" aria-expanded="false"><span class="u-drawer-toggle__icon">${ui.icon('chevron-down', { size: 12 })}</span><span class="u-drawer-toggle__label">Show evidence (${facts.length})</span></button>`;

      return h`<div class="u-topic" data-topic="${idx}"${raw(idx !== Math.min(page.activeTopic, content.topics.length - 1) ? ' hidden' : '')} data-evidence="${evidenceState}">
        <div class="u-topic__left">
          <span class="u-topic__cat u-topic__cat--${cat}">${cat}</span>
          <span class="u-topic__title">${topic.title}</span>
        </div>
        <div class="u-topic__right">
          <span class="u-badge">${evidenceState}</span>
          <p class="u-topic__synthesis">${synthesis}</p>
          ${sourcesHtml}
          ${callouts}
          ${toggle}
          ${drawer}
        </div>
      </div>`;
    });

    var activeIndex = Math.min(page.activeTopic, content.topics.length - 1);
    var pendingTab = page.understandingTab !== null ? page.understandingTab === 'pending' : !!(ctx.params && ctx.params.focus === 'pending');
    var blockers = (content.topics || []).filter(function (t) {
      return t.facts && t.facts.some(function (f) { return f.conflict && conflictPending(ctx); });
    });
    var blockerBanner = blockers.length
      ? h`<div class="u-blocker">${ui.icon('alert-circle', { size: 15 })}<span><strong>${U.plural(blockers.length, 'topic')} need${blockers.length === 1 ? 's' : ''} a decision</strong> — review the evidence before finalizing this topic.</span>${ui.button({ label: 'Review evidence', variant: 'secondary', size: 'sm', action: 'ctx-review-conflict' })}</div>`
      : '';

    var isApproved = (sys.gates && sys.gates.context && sys.gates.context.status === 'approved');
    var readiness = packageBlockers(ctx, content);
    var packageAction = isApproved
      ? ui.button({ label: 'Open Context Package', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('context', { sys: sys.id, view: 'package' }) })
      : ui.button({ label: 'Create Context Package', variant: 'primary', icon: 'sparkles', iconRight: 'arrow-right', action: 'ctx-open-package', disabled: !!readiness.length, disabledReason: readiness.join(' ') });
    var action = h`<span class="c-btn-group">${ui.button({ label: 'Request changes', variant: 'secondary', icon: 'chat', action: 'shell-toggle-ask' })}${packageAction}</span>`;

    return h`<article class="p-context-understanding" data-tour="understanding">
      <header data-tour="context-page-intro">
        <span class="p-context-package-doc__eyebrow">AIAE understanding</span>
        <h2>${sys.name}</h2>
        <p>${content.lead || 'Review what AIAE understood from your sources, including evidence and open decisions.'}</p>
        <dl class="ctx-reference-stats"><div><dd>${content.topics.length}</dd><dt>Topics</dt></div><div><dd>${content.topics.length - blockers.length}</dd><dt>High confidence</dt></div><div><dd>${blockers.length}</dd><dt>Needs review</dt></div></dl>
      </header>
      ${blockerBanner}
      <div class="ctx-reference-tabs" role="tablist" aria-label="Understanding sections">
        <button role="tab" id="ctx-tab-understanding" aria-controls="ctx-panel-understanding" aria-selected="${String(!pendingTab)}" data-action="ctx-understanding-tab" data-tab="understanding">Understanding <span>${content.topics.length}</span></button>
        <button role="tab" id="ctx-tab-pending" aria-controls="ctx-panel-pending" aria-selected="${String(pendingTab)}" data-action="ctx-understanding-tab" data-tab="pending">Pending inputs &amp; decisions</button>
      </div>
      <div class="ctx-reference-layout" role="tabpanel" id="ctx-panel-understanding" aria-labelledby="ctx-tab-understanding"${raw(pendingTab ? ' hidden' : '')}>
        <nav class="ctx-reference-contents" aria-label="Understanding topics"><p>Contents</p>${content.topics.map(function (topic, idx) { return h`<button data-action="ctx-topic-select" data-topic="${idx}"${raw(idx === activeIndex ? ' aria-current="step"' : '')}><span>${idx + 1}</span>${topic.title}</button>`; })}</nav>
        <div class="p-context-understanding__body u-understanding-body"><div class="ctx-reference-pager"><span>Topic ${activeIndex + 1} of ${content.topics.length}</span><div>${ui.button({ label: 'Previous', variant: 'secondary', size: 'sm', action: 'ctx-topic-select', data: { topic: activeIndex - 1 }, disabled: activeIndex === 0 })}${ui.button({ label: 'Next', variant: 'secondary', size: 'sm', action: 'ctx-topic-select', data: { topic: activeIndex + 1 }, disabled: activeIndex === content.topics.length - 1 })}</div></div>${sections}</div>
      </div>
      <div role="tabpanel" id="ctx-panel-pending" aria-labelledby="ctx-tab-pending"${raw(!pendingTab ? ' hidden' : '')}>${understandingGaps(ctx, content)}${sourceDetailsPanel(ctx)}</div>
      <footer>
        <div><strong>Review this understanding.</strong><span>${isApproved ? 'Context Package is approved and locked.' : readiness.length ? readiness.join(' ') : 'Eligible evidence and pending responsibilities are ready for a draft Context Package.'}</span></div>
        ${action}
      </footer>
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
  function packageApprovalBlockers(ctx, version) {
    var reasons = K().packageReadiness(ctx.sys, C(ctx)), reviews = ctxSlice(ctx).packageReviews || {};
    if (!version || version.legacy || version.projectId !== ctx.sys.id || !packageIsCurrent(ctx, version)) reasons.push('Select the latest saved package version.');
    if (version && version.basis && JSON.stringify(version.basis) !== JSON.stringify(K().packageBasis(ctx.sys))) reasons.push('Sources, questionnaire or pending inputs changed after this draft. Create a new version.');
    if (version && (version.areas || []).some(function (a) { return a.pending && (!a.pending.ownerId || !a.pending.action || !clarificationPeople(ctx).some(function (p) { return p.id === a.pending.ownerId; })); })) reasons.push('Pending solution content needs an accountable owner and Next action.');
    if (version && (version.pendingDecisions || []).length) reasons.push('Required decisions remain pending.');
    if (version && !(version.areas || []).every(function (a) { return reviews[a.key] && reviews[a.key].number === version.number; })) reasons.push('Each content area needs a recorded review for this version.');
    var approver = AIAE.model.stageApprovers(ctx.sys, 'context').dataOwner;
    var id = Array.isArray(approver) ? approver[0] : approver;
    if (!ctx.user || !AIAE.lifecycle.canApprove(ctx.sys,'context',ctx.user).roleOk) reasons.push('Only a pending assigned approver can approve this version.');
    if (AIAE.lifecycle && AIAE.lifecycle.canApprove) reasons = reasons.concat(AIAE.lifecycle.canApprove(ctx.sys, 'context', ctx.user).reasons || []);
    return reasons;
  }
  function packageSource(ctx, version, id) { return (version.sources || []).filter(function (s) { return s.id === id; })[0] || null; }
  function packageArea(ctx, version, area) {
    var ui = ctx.ui, body = String(area.text || 'Not recorded').split('\n').filter(Boolean);
    var links = (area.sourceIds || []).map(function (id) { var s = packageSource(ctx, version, id); return s ? h`<span class="p-context-package-sourcelink">${page.packageReopened ? s.name : s.docId ? ui.sourceChip(s.docId) : s.name}${sourceHeld(s) ? ' · held' : ''}</span>` : h`<span class="p-context-package-sourcelink">Unavailable source · ${id}</span>`; });
    var extra = '';
    if (area.key === 'source-register') extra = h`<div class="p-context-regwrap">${ui.table({ compact: true, columns: [{ key: 'name', label: 'Input' }, { key: 'owner', label: 'Owner' }, { key: 'version', label: 'Version' }, { key: 'date', label: 'Added' }, { key: 'perm', label: 'Permitted use' }, { key: 'st', label: 'Status' }], rows: (version.sources || []).map(function (s) { return { name: s.name, owner: s.ownerId && AIAE.person(s.ownerId) ? AIAE.person(s.ownerId).name : 'Not recorded', version: s.version || 'Not recorded', date: s.addedAt ? U.fmtDate(s.addedAt, ctx.sys.market) : 'Not recorded', perm: s.permittedUse || 'Not recorded', st: sourceHeld(s) ? 'Held · ' + (s.quarantineReason || (s.unreadable ? 'Unreadable' : s.status)) : s.status || 'Pending' }; }) })}</div>`;
    if (area.key === 'lead-journey' && (version.flow || []).length) extra = h`<ol class="p-context-package-flow">${version.flow.map(function (step) { return h`<li>${step.label || 'Not recorded'}</li>`; })}</ol>`;
    if (area.key === 'summary' && (version.facts || []).length) {
      var factGroups = [], factIndex = {};
      version.facts.forEach(function (f) { var key = f.topic || 'Other'; if (!(key in factIndex)) { factIndex[key] = factGroups.length; factGroups.push({ topic: key, items: [] }); } factGroups[factIndex[key]].items.push(f); });
      var factTone = function (f) { return f.assumption ? 'assumption' : f.available ? 'source' : 'held'; };
      var factLabel = function (f) { return f.assumption ? 'Assumption' : f.available ? 'Source-linked draft' : 'Unavailable source'; };
      extra = h`<details class="p-context-package-evidence"><summary><span class="p-context-package-evidence__title">Understanding evidence</span><span class="p-context-package-evidence__count">${version.facts.length} statements · ${factGroups.length} topics</span></summary><div class="p-context-package-evidence__groups">${factGroups.map(function (g) { return h`<section class="p-context-package-evidence__group"><h4><span>${g.topic}</span><em>${g.items.length}</em></h4><ul>${g.items.map(function (f) { return h`<li><p>${f.current}</p>${f.correction ? h`<p class="p-context-package-evidence__correction">Original: ${f.original} · user correction by ${f.correction.by && AIAE.person(f.correction.by) ? AIAE.person(f.correction.by).name : 'Unknown'}</p>` : ''}<div class="p-context-package-evidence__meta"><span class="p-context-package-evidence__tag" data-tone="${factTone(f)}">${factLabel(f)}</span>${f.sourceId ? h`<code>${f.sourceId}</code>` : ''}</div></li>`; })}</ul></section>`; })}</div></details>`;
    }
    if (area.key === 'assumptions') extra = h`<div class="p-context-package-pending"><h4>Open questions and responsibilities</h4>${(version.unknowns || []).length ? h`<ul>${version.unknowns.map(function (q) { return h`<li>${q.text} · ${q.ownerId && AIAE.person(q.ownerId) ? AIAE.person(q.ownerId).name : 'Not recorded'} · ${q.action || 'Next action not recorded'}</li>`; })}</ul>` : h`<p>No questionnaire unknowns recorded.</p>`}${(version.pendingDecisions || []).map(function (d) { return h`<p>Pending decision: ${d}</p>`; })}${Object.keys(version.gaps || {}).map(function (id) { var g = version.gaps[id]; return h`<p>Gap ${id}: ${g.impact || 'Impact not recorded'} · ${g.treatment || 'Treatment not recorded'} · ${g.ownerId && AIAE.person(g.ownerId) ? AIAE.person(g.ownerId).name : 'Owner not recorded'} · ${g.action || 'Next action not recorded'}</p>`; })}</div>`;
    return h`<div class="p-context-package-area__content">${body.length ? body.map(function (line) { return h`<p>${line}</p>`; }) : h`<p>Not recorded</p>`}${area.pending ? h`<p class="p-context-package-area__pending">Pending · owner: ${area.pending.ownerId && AIAE.person(area.pending.ownerId) ? AIAE.person(area.pending.ownerId).name : 'Not recorded'} · next action: ${area.pending.action || 'Not recorded'}</p>` : ''}${links.length ? h`<p class="p-context-package-area__links">Sources: ${links}</p>` : ''}${extra}</div>`;
  }
  function packageEditor(ctx, version) {
    var ui = ctx.ui, draft = page.packageDraft, people = clarificationPeople(ctx), eligible = (ctxSlice(ctx).sources || []).filter(function (s) { return !sourceHeld(s); });
    return h`<form class="p-context-package-editor" data-form="ctx-pkg-preview" data-tour="package-editor"><h3>Create draft from Version ${version.number || 'previous'}</h3><p>Changes are previewed before a new package version is saved. The selected version remains unchanged.</p><input type="hidden" name="projectId" value="${ctx.sys.id}"><input type="hidden" name="baseNumber" value="${page.packageBase && page.packageBase.number || 0}">
      ${draft.areas.map(function (area) { return h`<fieldset data-area="${area.key}"><legend>${area.title}</legend>${ui.textarea({ name: 'text-' + area.key, label: 'Content', rows: 4, value: area.text || '' })}<div class="p-context-package-editor__sources"><span class="c-label">Source links</span>${ui.chipSelect({ name: 'links-' + area.key, label: 'Source links for ' + area.title, hideLabel: true, options: eligible.map(function (s) { return { value: s.id, label: s.name }; }), value: area.sourceIds || [], multiple: true })}</div><label class="c-label" for="pkg-owner-${area.key}">Pending input owner</label><select class="c-select" id="pkg-owner-${area.key}" name="owner-${area.key}"><option value="">Not recorded</option>${people.map(function (p) { return h`<option value="${p.id}"${raw(area.pending && area.pending.ownerId === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select>${ui.input({ name: 'action-' + area.key, label: 'Next action if content is pending', value: area.pending && area.pending.action || '' })}</fieldset>`; })}
      <div class="u-row">${ui.button({ label: 'Preview changes', variant: 'primary', type: 'submit' })}${ui.button({ label: 'Cancel', variant: 'tertiary', action: 'ctx-pkg-cancel' })}</div></form>`;
  }
  function packagePreview(ctx) {
    var preview = page.packagePreview, before = page.packageBase, changed = preview.areas.filter(function (a) { var old = (before.areas || []).filter(function (x) { return x.key === a.key; })[0] || {}; return JSON.stringify(old) !== JSON.stringify(a); });
    return h`<section class="p-context-package-preview" role="status"><h3>Review changes before saving</h3><p>${changed.length} content areas changed. Saving creates a new draft version and requires fresh review.</p><ul>${changed.map(function (a) { return h`<li>${a.title}: ${a.text}</li>`; })}</ul><div class="u-row">${ctx.ui.button({ label: 'Save new version', variant: 'primary', action: 'ctx-pkg-apply' })}${ctx.ui.button({ label: 'Back to edit', variant: 'secondary', action: 'ctx-pkg-back-edit' })}${ctx.ui.button({ label: 'Cancel', variant: 'tertiary', action: 'ctx-pkg-cancel' })}</div></section>`;
  }
  function packageDocument(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), sys = ctx.sys, version = currentPackage(ctx), latest = latestPackage(ctx);
    var current = packageIsCurrent(ctx, version), reopened = !!page.packageReopened, reviews = c.packageReviews || {};
    var approval = !reopened && !version.legacy && (c.packageApprovals || {})[version.number] || null;
    var legacyApproved = !reopened && version.legacy && sys.gates && sys.gates.context && sys.gates.context.status === 'approved';
    var approved = !!approval || legacyApproved;
    var approver = AIAE.model.stageApprovers(sys, 'context').dataOwner;
    var approverId = Array.isArray(approver) ? approver[0] : approver;
    var actorIsReviewer = !!(ctx.user && AIAE.lifecycle.canApprove(sys,'context',ctx.user).roleOk);
    var blockers = packageApprovalBlockers(ctx, version);
    var allReviewed = (version.areas || []).every(function (a) { return !!reviews[a.key] && reviews[a.key].number === version.number; });
    var canApprove = current && !reopened && !version.legacy && !approved && !blockers.length;
    var main = (version.areas || []).filter(function (a) { return PACKAGE_MAIN.indexOf(a.key) !== -1; });
    var outline = (version.areas || []).filter(function (a) { return PACKAGE_OUTLINE.indexOf(a.key) !== -1; });
    var toc = main.map(function (a, i) { return h`<li><a href="#ctx-package-${a.key}"><span class="p-context-package-toc__num">${i + 1}</span><span class="p-context-package-toc__label">${a.title}</span></a></li>`; });
    toc.push(h`<li><a href="#ctx-package-solution"><span class="p-context-package-toc__num">5</span><span class="p-context-package-toc__label">Solution outline</span></a></li>`);
    function reviewButton(area) { return current && !reopened && !approved && !version.legacy ? reviews[area.key] && reviews[area.key].number === version.number ? h`<span class="p-context-package-reviewed">Reviewed by ${understandingOwner(reviews[area.key].by)}</span>` : ui.button({ label: 'Mark area reviewed', variant: 'tertiary', size: 'sm', action: 'ctx-pkg-review-area', data: { area: area.key } }) : ''; }
    var sections = main.map(function (a, i) { return h`<section class="p-context-package-section" id="ctx-package-${a.key}"><header class="p-context-package-section__head"><span class="p-context-package-section__num">${String(i + 1).padStart(2, '0')}</span><div><h2>${a.title}</h2></div>${reviewButton(a)}</header><div class="p-context-package-section__body">${packageArea(ctx, version, a)}</div></section>`; });
    sections.push(h`<section class="p-context-package-section" id="ctx-package-solution"><header class="p-context-package-section__head"><span class="p-context-package-section__num">05</span><div><h2>Solution outline</h2><p>Draft areas for the project; unresolved decisions remain pending.</p></div></header><div class="p-context-package-outline">${outline.map(function (a) { return h`<section class="p-context-package-outline__area" data-outline-area="${a.key}"><h3>${a.title}</h3>${packageArea(ctx, version, a)}${reviewButton(a)}</section>`; })}</div></section>`);
    var select = packageVersions(ctx).length > 1 ? h`<label class="c-label" for="ctx-pkg-version">Package version</label><select class="c-select" id="ctx-pkg-version" data-action="ctx-pkg-version">${packageVersions(ctx).map(function (v) { return h`<option value="${v.number}"${raw(v.number === version.number && !reopened ? ' selected' : '')}>Version ${v.number}</option>`; })}</select>` : '';
    var countAnswered = (version.questionnaire && version.questionnaire.questions || []).filter(function (q) { return q.status === 'answered'; }).length;
    var countUnresolved = (version.unknowns || []).length, countHeld = (version.sources || []).filter(sourceHeld).length;
    var baselineReady = !!ui.baselineVerified(sys);
    var approvalCard = AIAE.preview ? ui.signoffGate(ctx, {id:'context-signoff',tour:'context-gate',code:'G1',title:'Approve the Context Package',approvedTitle:'Context Package approved',intro:'The assigned approver accepts the understanding and scope basis before Requirements are generated.',version:version.number || 1,covers:['The business purpose, workflows and agreed scope','The supplied evidence and clarification answers','Pending inputs, their owners and next actions'],checks:[{met:true,label:'Eligible inputs and clarification answers included'},{met:true,label:countUnresolved ? countUnresolved+' pending inputs remain attached to this version':'No unresolved inputs'}],signers:[{id:'dataOwner',role:'Data Owner',personId:AIAE.model.stageApprovers(sys, 'context').dataOwner,note:'Named source owner'},{id:'businessOwner',role:'Business Owner',personId:AIAE.model.stageApprovers(sys, 'context').businessOwner,note:'Business / Product Owner'}],requestHint:'Need a correction? Request changes before approving this version.',continueHref:ctx.nav.href('requirements',{sys:sys.id}),continueLabel:'Continue to Requirements',confirmDescription:'Accept the understanding and scope basis for this Context Package version. A material change requires a new version and renewed approval.'}) : null;
    var signoff = approval ? h`Approved by ${understandingOwner(approval.by)} · ${U.fmtDate(approval.at, sys.market)} · Version ${approval.version}` : legacyApproved && version.reference ? h`Approval recorded · ${sys.gates.context.approvedBy ? understandingOwner(sys.gates.context.approvedBy) : 'the configured Data Owner'}` : legacyApproved ? h`Previous approval record · reviewer ${sys.gates.context.approvedBy ? understandingOwner(sys.gates.context.approvedBy) : 'unknown'} · package content provenance unavailable` : '';
    return h`<div class="p-context-package-page" data-tour="context-package">
      ${reopened ? ui.banner({ tone: 'info', title: 'Reopened export', body: 'This local copy does not change the project or grant approval. Any approval data in the file is an unverified record.' }) : ''}
      ${version.legacy && !version.reference ? ui.banner({ tone: 'warning', title: 'Previous package record', body: 'Historical content version and actor are unavailable. This display uses current project records; edit to create a new version.' }) : ''}
      ${approval || legacyApproved ? h`<div class="u-pkg-approved-banner" data-tour="context-approval-record">${ui.icon('check-circle', { size: 18 })}<div class="u-pkg-approved-banner__body"><strong>${signoff}</strong><p>New edits create a new draft and require renewed approval.</p></div></div>` : ''}
      <div class="p-context-package-toolbar"><div>${select}</div><div class="u-row">${ui.button({ label: 'Export package', variant: 'secondary', action: 'ctx-pkg-export' })}<input type="file" id="ctx-pkg-reopen-file" accept="application/json,.json" hidden data-pkg-reopen>${ui.button({ label: 'Reopen exported package', variant: 'secondary', action: 'ctx-pkg-reopen' })}${reopened ? ui.button({ label: 'Return to saved package', variant: 'tertiary', action: 'ctx-pkg-close-reopen' }) : ''}${current && !reopened ? ui.button({ label: approved ? 'Create new draft' : 'Edit draft', variant: 'primary', action: 'ctx-pkg-edit' }) : ''}</div></div>
      ${page.packageReopenError ? h`<p class="p-context-detail-error" role="alert">${page.packageReopenError}</p>` : ''}
      ${page.packageEditing && page.packageBase && page.packageBase.projectId === sys.id && !reopened ? h`${page.packageError ? h`<p role="alert" class="p-context-detail-error">${page.packageError}</p>` : ''}${page.packagePreview ? packagePreview(ctx) : packageEditor(ctx, version)}` : ''}
      <article class="p-context-package-doc" aria-labelledby="ctx-package-title"><header class="p-context-package-doc__cover" data-tour="context-page-intro"><div class="u-pkg-cover__left"><span class="p-context-package-doc__eyebrow">${version.reference ? 'Context Package · Version 1' : version.legacy ? 'Previous package · provenance unknown' : 'Context Package · Version ' + version.number}</span><h2 id="ctx-package-title">${sys.name}</h2><p class="u-pkg-cover__sub">${(version.sources || []).length - countHeld} eligible inputs · ${countHeld} held · ${countAnswered} answered · ${countUnresolved} unresolved</p></div><div class="u-pkg-cover__right"><dl class="ctx-reference-stats"><div><dd>${(version.sources || []).length}</dd><dt>Sources</dt></div><div><dd>${countAnswered}</dd><dt>Answers</dt></div><div><dd>${countUnresolved}</dd><dt>Open items</dt></div></dl><span class="u-badge">${approved ? 'Approved' : 'Draft'}</span></div></header>
        <div class="p-context-package-doc__layout"><nav class="p-context-package-toc" data-tour="context-contents" aria-label="Table of contents"><h2>Contents</h2><ol>${toc}</ol></nav><div class="p-context-package-doc__content">${sections}</div></div>
        ${approvalCard || h`        <footer class="p-context-package-doc__review u-pkg-footer"><div><strong>${approved ? 'Recorded sign-off' : 'Named review required'}</strong><span>${approved ? signoff : 'Assigned approvers: ' + Array.from(new Set(AIAE.GATES.context.roles.flatMap(function(role){return AIAE.model.approverIds(sys,role,'context');}))).map(understandingOwner).join(', ') + '. Review each area and confirm this exact version.'}</span>${!approved && blockers.length ? h`<p class="p-context-package-blockers">${blockers.join(' ')}</p>` : ''}</div><div class="u-pkg-actions" data-tour="context-gate">${!approved && current && !reopened ? ui.button({ label: 'Request review', variant: 'secondary', action: 'ctx-pkg-request-review' }) : ''}${!approved && current && !reopened ? ui.button({ label: 'Request changes', variant: 'secondary', action: 'ctx-pkg-request-changes' }) : ''}${!approved && current && !reopened && !version.legacy ? ui.button({ label: 'Approve Context Package', variant: 'primary', action: 'ctx-pkg-approve', disabled: !canApprove, disabledReason: blockers.join(' ') }) : ''}${approved && current && !reopened ? ui.button({ label: 'Review repository baseline', variant: 'primary', href: '#p-context-baseline' }) : ''}${approved && current && !reopened && baselineReady ? ui.button({ label: 'Continue to Requirements', variant: 'secondary', href: ctx.nav.stageHref(sys, 'requirements') }) : ''}</div></footer>`}
      </article>${approved && current && !reopened ? baselineBlock(ctx) : ''}
    </div>`;
  }
  function analysisDoneView(ctx) {
    return packageDocument(ctx);
  }
  function viewAnalysis(ctx) {
    if (ctx.sim === 'loading') return h`<div class="p-context-clarify"><p role="status">Loading Understanding — simulated state</p>${ctx.ui.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'error') return ctx.ui.errorState({ title: 'Understanding loading error — simulated state', body: 'Saved answers and sources are unchanged. Try again to return to Understanding.', retryAction: 'ctx-retry-analysis' });
    if (ctx.sim === 'empty') return ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'No Understanding inputs — simulated state', body: 'Saved answers and sources are unchanged.', actions: [ctx.ui.button({ label: 'Return to Understanding', variant: 'primary', action: 'ctx-retry-analysis' })] });
    if (!ctxSlice(ctx).sources.length) return h`<div class="p-context-clarify">${inputsStrip(ctx)}${ctx.ui.emptyState({ illustration: 'documents', boxed: true, title: 'A project input is needed', body: 'Add an input to this project. Source processing remains pending.', actions: [ctx.ui.button({ label: 'Add file to this project', variant: 'primary', icon: 'upload', action: 'ctx-pick', data: { input: 'ctx-strip-file' } })] })}</div>`;
    var inner = readDone(ctx) ? combinedUnderstanding(ctx, C(ctx)) : analysisRunning(ctx);
    var banner = quarantineBanner(ctx);
    return h`${banner}${inner}`;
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
    if (!ctx.sys) return false;
    if (K().packageReadiness(ctx.sys, C(ctx)).length) return false;
    var isApproved = (ctx.sys.gates && ctx.sys.gates.context && ctx.sys.gates.context.status === 'approved');
    if (isApproved) return false;
    var j = job(ctx, 'context.package');
    if (j && j.status === 'running') return true;
    if (j && j.status === 'failed') return false;
    var c = ctxSlice(ctx);
    if ((c.package || []).length) return false;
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
        ${ui.agentCard({ job: j, jobKey: 'context.package', agent: 'discovery', title: 'Discovery agent', description: 'Synthesises verified sources, understanding facts, and journey rules into the executive Context Package', cancelAction: 'cancel-job', retryAction: 'ctx-retry-package' })}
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
          <p>Discovery agent is synthesising approved documents, data sources, lead journeys, and assumptions into the consolidated Context Package.</p>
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
    var c = ctxSlice(ctx);
    if ((c.package || []).length || packageVersions(ctx).length) return packageDocument(ctx);
    var reasons = K().packageReadiness(ctx.sys, C(ctx));
    if (reasons.length) return h`<div class="p-context-clarify" data-tour="context-package">${ctx.ui.banner({ tone: 'warning', title: 'Package drafting is held', body: reasons.join(' ') })}${ctx.ui.button({ label: 'Review Understanding and inputs', variant: 'primary', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'analysis' }) })}</div>`;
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
    return h`<div class="p-context-strip" data-tour="inputs-strip" aria-label="Your inputs"><span class="p-context-strip__label">Your inputs</span>${chips}${fileInput(id, 'multiple')}${pickBtn(ctx, id, 'Add file', { variant: 'ghost', icon: 'plus' })}${trustChip()}</div>`;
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
      items.push(h`<div class="p-context-qwrap">${ui.questionCard({ q: { id: def.id, topic: def.topic, text: def.text, why: def.why, required: def.required, options: def.options, type: def.type, conflict: def.conflict, cites: def.cites, allowOther: true, otherLabel: 'Type your own…' }, index: idx, total: total, answerAction: 'ctx-answer', skipAction: 'ctx-skip', uploadAction: 'ctx-q-upload', tour: 'question-card', expanded: true })}${fileInput(qid, 'data-qid="' + def.id + '"')}</div>`);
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
    var placeholder = cur && page.composeMode === 'answer' ? 'Type your answer…' : 'Ask AIAE about the context…';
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
        <p class="p-context-readerfoot">${ui.personChip(AIAE.model.stageApprovers(ctx.sys, 'context')[role], role, { size: 20 })}</p></div>`,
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
      <div class="p-context-doc__who">${ui.personChip(AIAE.model.stageApprovers(ctx.sys, 'context')[role], role, { size: 20 })}</div>
      <footer class="p-context-doc__foot">${ui.button({ label: 'Open', variant: 'secondary', size: 'sm', icon: 'eye', action: 'ctx-open-doc', data: { doc: d.id }, tour: selected ? 'doc-viewer' : null })}${rec.reviewed || gateApproved ? '' : ui.button({ label: 'Mark reviewed', variant: 'tertiary', size: 'sm', icon: 'check', action: 'ctx-review-doc', data: { doc: d.id } })}${gateApproved ? '' : ui.button({ label: 'Ask AIAE to change', variant: 'tertiary', size: 'sm', icon: 'sparkles', action: 'ctx-change-doc', data: { doc: d.id } })}</footer>
    </article>`;
  }

  /* ================================================================== page */
  function titleFor(ctx, view) {
    if (view === 'conversation') return 'Clarification questions';
    if (view === 'analysis') return 'Understanding';
    if (view === 'package') return packagePending(ctx) ? 'Drafting Context Package' : 'Context package';
    return 'Context package';
  }
  /* The page head already names the stage and the view, so no stage bar: the one useful
   * sentence ("what happens next") is returned as the view subtitle instead. */
  function subFor(ctx, view) {
    var n = filesCount(ctx), m = M(ctx), defs = qDefs(ctx);
    var req = defs.filter(function (d) { return d.required; }).length;
    if (view === 'conversation') return 'Confirm the starting details for your project.';
    if (view === 'analysis') return 'Review the draft understanding, its evidence and pending inputs.';
    if (view === 'package') return 'Review the versioned context, pending inputs and required sign-off.';
    return 'Version ' + (ctx.sys.gates.context.version || 1) + ' · ' + U.plural(n, 'source file');
  }
  function statusOf(ctx, key) {
    var c = ctxSlice(ctx);
    if (key === 'clarify') return pendingClarifications(ctx).length ? 'current' : 'done';
    if (key === 'analysis') return readDone(ctx) ? 'done' : 'current';
    if (key === 'package') return ctx.sys.gates.context.status === 'approved' ? 'done' : ((c.package || []).length ? 'current' : 'available');
    if (key === 'questions') return (c.package || []).length ? 'done' : (c.conversation ? 'current' : 'available');
    return ctx.sys.gates.context.status === 'approved' ? 'done' : ((c.package || []).length ? 'current' : 'available');
  }
  function lockedAnalysis(ctx) {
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
        label: 'Clarification questions', subtitle: function (ctx) { return ctx.sim ? null : subFor(ctx, 'conversation'); }, render: viewConversation, status: function (ctx) { return pendingClarifications(ctx).length ? 'current' : statusOf(ctx, 'questions'); },
        mount: function (ctx, el) {
          if (AIAE.shell && AIAE.shell.isExplorerOpen && AIAE.shell.isExplorerOpen() && !page.explorerClosed) { page.explorerClosed = true; AIAE.shell.openExplorer(false); }
          scrollToQuestion(el);
        },
        update: function (ctx, el) { scrollToQuestion(el); }
      },
      analysis: { label: 'Understanding', subtitle: function (ctx) { return ctx.sim ? null : subFor(ctx, 'analysis'); }, render: viewAnalysis, status: function (ctx) { return statusOf(ctx, 'analysis'); }, locked: lockedAnalysis },
      package: { label: 'Context package', subtitle: function (ctx) { return ctx.sim ? null : subFor(ctx, 'package'); }, render: viewPackage, status: function (ctx) { return statusOf(ctx, 'package'); }, locked: lockedPackage,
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
      'ctx-edit-clarifications': function (ctx) { page.clarifyEditing = true; page.clarifyDraft = null; page.clarifyErrors = {}; ctx.rerender(); window.scrollTo(0, 0); },
      'ctx-cancel-clarification-edit': function (ctx) { page.clarifyEditing = false; page.clarifyDraft = null; page.clarifyErrors = {}; ctx.rerender(); window.scrollTo(0, 0); },
      'ctx-clarification-version': function (ctx, el) { page.clarifyVersion = el.value; ctx.rerender(); },
      'ctx-clarify-select': function (ctx, el) {
        if (!el.checked || el.type !== 'checkbox') return;
        var group = el.closest('.c-chipselect');
        if (!group) return;
        group.querySelectorAll('input').forEach(function (other) {
          if (other !== el && (el.value === '__unsure' || other.value === '__unsure' || el.value === '__skip' || other.value === '__skip')) other.checked = false;
        });
      },
      'ctx-compose-mode': function (ctx, el) { page.composeMode = el.getAttribute('data-key') || el.dataset.key || 'answer'; AIAE.rerender(); },
      'ctx-review-conflict': function (ctx) { var topics = C(ctx).topics; page.activeTopic = topics.findIndex(function (topic) { return topic.facts.some(function (fact) { return fact.conflict; }); }); page.understandingTab = 'understanding'; ctx.rerender(); },
      'ctx-answer-intent': function (ctx, el) {
        var row = el.closest('[data-clarification]'), intent = el.dataset.intent;
        var form = row.closest('form'), data = new FormData(form), draft = {};
        data.forEach(function (value, key) { draft[key] = value; });
        ctxSlice(ctx).clarifications.forEach(function (q) { ['', '-secondary'].forEach(function (suffix) { var key = 'clarify-' + q.id + suffix; draft[key] = data.getAll(key); }); });
        var value = intent === 'Other' ? '__other' : intent === 'Not sure' ? '__unsure' : intent === 'Skip' ? '__skip' : null;
        draft['clarify-' + row.dataset.clarification] = value ? [value] : [];
        page.clarifyDraft = draft; page.clarifyIntents[row.dataset.clarification] = intent;
        ctx.rerender();
      },
      'ctx-understanding-tab': function (ctx, el) { page.understandingTab = el.dataset.tab; ctx.rerender(); var tab = document.getElementById('ctx-tab-' + page.understandingTab); if (tab) tab.focus(); },
      'ctx-topic-select': function (ctx, el) { page.activeTopic = Math.max(0, Math.min(Number(el.dataset.topic), C(ctx).topics.length - 1)); ctx.rerender(); var topic = document.querySelector('.u-topic:not([hidden])'); if (topic) { topic.setAttribute('tabindex', '-1'); topic.focus(); } },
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
          var saved = K().savePackageVersion(sys, candidate);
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
        var version = latestPackage(ctx), approver = AIAE.model.stageApprovers(ctx.sys, 'context').dataOwner;
        var id = Array.isArray(approver) ? approver[0] : approver;
        if (!version || currentPackage(ctx).number !== version.number || page.packageReopened || !id || !AIAE.person(id)) return;
        commitSys(ctx, 'Request Context Package review', function (sys) { sys.context.packageReviewRequest = { version: version.number, by: ctx.user && ctx.user.id || null, to: id, at: Date.now() }; });
        ctx.ui.toast({ tone: 'info', text: 'Review requested from ' + understandingOwner(id) + '. No sign-off was recorded.' });
      },
      'ctx-pkg-export': function (ctx) {
        var version = currentPackage(ctx), approval = page.packageReopened ? version.approval || null : !version.legacy && (ctxSlice(ctx).packageApprovals || {})[version.number] || null;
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
        var st = ctxSlice(ctx).facts[id] || {};
        ctx.ui.sheet.open({
          title: 'Correct this fact', description: 'AIAE keeps the original statement and source. Your correction is a draft input, not an approval.', width: 480,
          body: h`<div class="c-form-stack">${ctx.ui.citation(f.cite && f.cite.docId ? f.cite : { label: 'Assumption' })}${ctx.ui.textarea({ name: 'value', label: 'What it should say', value: st.value || f.text, rows: 3 })}</div>`,
          primary: { label: 'Save correction', icon: 'check' }, secondary: 'Cancel',
          onPrimary: function (data) {
            var v = String(data.value || '').trim();
            if (!v) return false;
            commitSys(AIAE.ctx(), 'Correct fact', function (sys) { sys.context.facts[id] = { status: 'confirmed', value: v === f.text ? null : v, by: ctx.user && ctx.user.id || null, at: Date.now() }; });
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
      'ctx-toggle-evidence': function (ctx, el) {
        var targetId = el.dataset.target;
        var drawer = document.getElementById(targetId);
        if (!drawer) return;
        var count = el.dataset.count || '';
        var countStr = count ? ' (' + count + ')' : '';
        var isOpen = !drawer.hidden;
        if (isOpen) {
          drawer.hidden = true;
          el.setAttribute('aria-expanded', 'false');
          el.classList.remove('is-open');
          var label = el.querySelector('.u-drawer-toggle__label');
          if (label) label.textContent = 'Show evidence' + countStr;
        } else {
          drawer.hidden = false;
          el.setAttribute('aria-expanded', 'true');
          el.classList.add('is-open');
          var label = el.querySelector('.u-drawer-toggle__label');
          if (label) label.textContent = 'Hide evidence' + countStr;
        }
      },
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
        return ui().withApprovalLock(ctx, 'context', function () {
          var version = latestPackage(ctx), gate = ctx.sys && ctx.sys.gates && ctx.sys.gates.context;
          if (ctx.view !== 'package' || !version || !gate || gate.status === 'approved' || page.packageReopened || currentPackage(ctx).number !== version.number || packageApprovalBlockers(ctx, version).length) {
            ui().toast({ tone: 'warning', title: 'Approval is not ready', text: version ? packageApprovalBlockers(ctx, version).join(' ') || 'This version is already approved.' : 'Create and review a package version first.' });
            return false;
          }
          var result;
          commitSys(ctx, 'Approve Context Package version ' + version.number, function (sys) {
            var latest = (sys.context.packageVersions || [])[sys.context.packageVersions.length - 1];
            var reviewer = AIAE.model.stageApprovers(sys, 'context').dataOwner;
            var reviewerId = Array.isArray(reviewer) ? reviewer[0] : reviewer;
            var reviews = sys.context.packageReviews || {};
            if (!latest || latest.number !== version.number || latest.projectId !== sys.id || !ctx.user || !AIAE.lifecycle.canApprove(sys,'context',ctx.user).roleOk || sys.gates.context.status === 'approved' || K().packageReadiness(sys, C(ctx)).length || JSON.stringify(latest.basis) !== JSON.stringify(K().packageBasis(sys)) || !latest.areas.every(function (a) { return reviews[a.key] && reviews[a.key].number === latest.number && (!a.pending || a.pending.ownerId && a.pending.action); }) || (latest.pendingDecisions || []).length) return;
            if (!AIAE.lifecycle || !AIAE.lifecycle.approve) return;
            result = AIAE.lifecycle.approve(sys, 'context', { by: ctx.user.id, role: AIAE.lifecycle.canApprove(sys,'context',ctx.user).role, packageVersion: version.number, requestOthers: false });
            if (!result || !result.ok || !result.approved) return;
            var at = sys.gates.context.approvedAt;
            if (sys.gates.context.signoffs && sys.gates.context.signoffs.dataOwner) sys.gates.context.signoffs.dataOwner.version = version.number;
            var record = { version: version.number, by: ctx.user.id, at: at, role: sys.gates.context.role, signoffs: U.clone(sys.gates.context.signoffs),
              content: U.clone(version), sources: U.clone(version.sources), questionnaire: U.clone(version.questionnaire),
              reviews: U.clone(sys.context.packageReviews || {}) };
            if (!sys.context.packageApprovals) sys.context.packageApprovals = {};
            sys.context.packageApprovals[version.number] = record;
            sys.context.approval = U.clone(record);
            if (AIAE.CHECKPOINTS && sys.checkpoint && AIAE.CHECKPOINTS.indexOf(sys.checkpoint) < AIAE.CHECKPOINTS.indexOf('context.approved')) sys.checkpoint = 'context.approved';
          });
          if (result && result.ok && !result.approved) { ui().toast({tone:'success',text:'Your decision is recorded. Waiting for the remaining assigned approvers.'}); return true; }
          if (!result || !result.ok || !result.approved) { ui().toast({ tone: 'warning', text: result && result.reason || 'Only the pending assigned approvers can approve the ready version.' }); return false; }
          ui().toast({ tone: 'success', title: 'Context Package version ' + version.number + ' approved', text: 'Next: review the repository baseline before Requirements.' });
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
        if (AIAE.shell && AIAE.shell.openAsk) {
          AIAE.shell.openAsk(true, {
            mode: 'request-changes',
            gate: 'context',
            stage: 'context',
            title: 'Request changes',
            topic: 'Context package',
            placeholder: 'Describe what to change in Context package…',
            initialMessage: 'What changes would you like to request for the Context package? Describe any adjustments to source documents, understanding, or assumptions.',
            chips: [
              'Update business goals and KPI targets',
              'Clarify target customer demographics',
              'Update quiet hours assumption',
              'Add marketing campaign constraints'
            ]
          });
          return;
        }
        ctx.ui.requestChangesSheet(ctx, 'context');
      },
      'ctx-review-package': function (ctx) {
        AIAE.ui.toast({ tone: 'info', text: 'Review each content area in the current package version.' });
      },
      'ctx-change-doc': function (ctx, el) {
        AIAE.registry.pages.context.actions['ctx-pkg-edit'](ctx, el);
      }
    },
    forms: {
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
        var people = clarificationPeople(ctx), sources = clarificationSourceOptions(ctx);
        function arr(key) { return data.getAll ? data.getAll(key) : data[key] === undefined || data[key] === null || data[key] === '' ? [] : (Array.isArray(data[key]) ? data[key].slice() : [data[key]]); }
        function read(q, suffix, def) {
          var key = 'clarify-' + q.id + (suffix || ''), values = arr(key);
          var skip = values.indexOf('__skip') !== -1;
          var unsure = values.indexOf('__unsure') !== -1;
          var wantsOther = values.indexOf('__other') !== -1;
          if (unsure && values.length > 1) { errors[q.id] = 'Choose Not sure by itself, or choose a concrete answer.'; values = ['__unsure']; }
          values = values.filter(function (value) { return value !== '__unsure' && value !== '__other' && value !== '__skip'; });
          var custom = String(data[key + '-other'] || '').trim();
          if (wantsOther && custom) values.push(custom);
          if (wantsOther && !custom) errors[q.id] = 'Type the Other answer, or choose a listed option.';
          if (!values.length && !unsure && !skip && def.required) errors[q.id] = suffix ? 'Choose at least one success measure, or select Not sure.' : 'Choose an answer, or select Not sure.';
          var ownerId = String(data[key + '-owner'] || ''), action = String(data[key + '-action'] || '').trim();
          if (unsure && (!people.some(function (p) { return p.id === ownerId; }) || !action)) errors[q.id] = 'Choose an Input owner and add a Next action for Not sure.';
          return { skipped: unsure || skip, skippedByChoice: skip, values: unsure || skip ? [] : values, unknown: unsure ? { ownerId: ownerId, action: action } : null };
        }
        function label(def, values) {
          return values.map(function (value) { var op = (def.options || []).filter(function (x) { return x.value === value; })[0]; return op ? op.label : value; }).join(', ');
        }
        all.forEach(function (q) {
          var main = read(q, '', q), secondary = q.secondary ? read(q, '-secondary', q.secondary) : null;
          if (q.id === 'clarify-source' && main.values.some(function (value) { return sources.some(function (entry) { return entry.source.id === value && entry.unavailable; }); })) errors[q.id] = 'Choose an available source, or select Not sure.';
          var sourceKey = 'clarify-' + q.id + '-source';
          var sourceControl = form.elements.namedItem(sourceKey);
          var choice = String(sourceControl && sourceControl.value || data[sourceKey] || '');
          var chosen = sources.filter(function (entry) { return entry.source.id === choice && !entry.unavailable; })[0];
          if (!Object.prototype.hasOwnProperty.call(data, sourceKey) || (choice !== 'person' && !chosen)) errors[q.id] = 'Choose My answer or an available supplied source.';
          answers[q.id] = { main: main, secondary: secondary, label: label(q, main.values), secondaryLabel: secondary ? label(q.secondary, secondary.values) : null,
            sourceRef: chosen ? { kind: 'file', id: chosen.source.id, name: chosen.source.name, version: chosen.source.version || null } : { kind: 'person' } };
        });
        page.clarifyDraft = U.clone(data);
        all.forEach(function (q) { ['','-secondary'].forEach(function (suffix) { var key = 'clarify-' + q.id + suffix; page.clarifyDraft[key] = arr(key); }); });
        page.clarifyErrors = errors;
        if (Object.keys(errors).length) {
          ctx.ui.toast({ tone: 'warning', text: 'Complete the highlighted clarification questions.' });
          ctx.rerender();
          return;
        }
        if(AIAE.preview){
          demoClarifications[ctx.sys.id]=all.map(function(q){var answer=answers[q.id];return Object.assign({},q,{status:answer.main.skipped?'skipped':'answered',skippedByChoice:answer.main.skippedByChoice,answer:answer.main.values.join('|')||null,answerLabel:answer.main.skipped ? answer.main.skippedByChoice?'Skip':'Not sure':answer.label,unknown:answer.main.unknown,secondaryAnswer:answer.secondary?answer.secondary.values.join('|')||null:null,secondaryAnswerLabel:answer.secondary?answer.secondary.skipped?'Not sure':answer.secondaryLabel:null,secondaryUnknown:answer.secondary?answer.secondary.unknown:null,sourceRef:answer.sourceRef,answeredBy:ctx.user && ctx.user.id,at:Date.now()});});
          page.clarifyDraft=null;page.clarifyErrors={};page.clarifyEditing=false;page.clarifyVersion=null;ctx.rerender();ctx.ui.toast({tone:'success',text:'Clarification answers updated.'});return;
        }
        commitSys(ctx, 'Save clarifications', function (sys) {
          var c = sys.context, now = Date.now(), actor = ctx.session && ctx.session.userId || null;
          if (!c.clarificationVersions) {
            c.clarificationVersions = [];
            if ((c.clarifications || []).some(function (q) { return q.status !== 'pending'; })) c.clarificationVersions.push({ number: 0, at: null, by: null, legacy: true, questions: U.clone(c.clarifications) });
          }
          (sys.context.clarifications || []).forEach(function (q) {
            var answer = answers[q.id];
            if (q.status === 'answered' || q.status === 'skipped') AIAE.chat.recordAnswer(sys, 'context', 'clarification-' + q.id, q.text, q.answerLabel + (q.secondaryAnswerLabel ? '\n' + q.secondaryAnswerLabel : ''), q.at);
            q.text = currentClarificationText(q);
            q.why = currentClarificationWhy(q);
            q.status = answer.main.skipped ? 'skipped' : 'answered';
            q.skippedByChoice = answer.main.skippedByChoice;
            q.answer = answer.main.values.join('|') || null;
            q.answerLabel = answer.main.skipped ? answer.main.skippedByChoice ? 'Skip' : 'Not sure' : answer.label;
            q.unknown = answer.main.unknown;
            q.secondaryAnswer = answer.secondary ? answer.secondary.values.join('|') || null : null;
            q.secondaryAnswerLabel = answer.secondary ? answer.secondary.skipped ? 'Not sure' : answer.secondaryLabel : null;
            q.secondaryUnknown = answer.secondary ? answer.secondary.unknown : null;
            q.sourceRef = answer.sourceRef;
            q.answeredBy = actor;
            q.at = now;
            AIAE.chat.recordAnswer(sys, 'context', 'clarification-' + q.id, q.text, q.answerLabel + (q.secondaryAnswerLabel ? '\n' + q.secondaryAnswerLabel : ''), q.at);
          });
          c.clarificationVersions.push({ number: c.clarificationVersions.length ? c.clarificationVersions[c.clarificationVersions.length - 1].number + 1 : 1, at: now, by: actor, questions: U.clone(c.clarifications) });
          K().applyClarifications(sys, C(ctx));
          sys.context.sources.forEach(function (source) { if (source.status === 'quarantined') return; if (source.unreadable) source.status = 'unreadable'; else if (source.status !== 'unreadable') source.status = 'queued'; });
        });
        page.clarifyDraft = null; page.clarifyErrors = {}; page.clarifyEditing = false; page.clarifyVersion = null;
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
