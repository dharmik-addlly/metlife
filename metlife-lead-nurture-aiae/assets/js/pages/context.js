/* AIAE Lead Nurturing — pages/context.js. Owner: package B2.
 * Context stage: clarify = dynamic questions generated from the uploaded files, analysis = Understanding (reading timeline →
 * "Here's what I understood" + "What I still need"), questions = Conversation (one question at a time), documents = Context
 * package (6 AIAE documents + the Data Owner gate). Content and the slice live in data/context.js (AIAE.contextKit). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var K = function () { return AIAE.contextKit; };
  var page = { showAllFacts: false, focusQ: null, panelOpen: null, composeMode: 'answer', clarifyDraft: null, clarifyErrors: {}, flash: null, flashAt: 0, lastQ: null, timers: [] };

  /* ------------------------------------------------------------------ helpers */
  function C(ctx) { return ctx.content('context'); }
  function ctxSlice(ctx) { return (ctx.sys && ctx.sys.context) || { sources: [], clarifications: [], questions: [], package: [], stillNeed: {}, facts: {}, described: [] }; }
  function M(ctx) { return (ctx.sys && ctx.sys.metrics) || {}; }
  function job(ctx, key) { return ctx.sys && ctx.sys.jobs ? ctx.sys.jobs[key] || null : null; }
  function running(ctx, key) { var j = job(ctx, key); return !!(j && j.status === 'running'); }
  function readDone(ctx) {
    var c = ctxSlice(ctx);
    if (running(ctx, 'context.analysis')) return false;
    return c.sources.length > 0 && c.sources.every(function (s) { return s.status === 'read' || s.status === 'unreadable'; });
  }
  function commitSys(ctx, label, fn) {
    var id = ctx.sys.id;
    var out;
    AIAE.store.commit(label, function (st) { var sys = st.systems[id]; if (sys) out = fn(sys, st); });
    return out;
  }
  function personName(id) { var p = AIAE.person(Array.isArray(id) ? id[0] : id); return p ? p.name : 'the Data Owner'; }
  function dataOwner(ctx) { return personName(ctx.sys.approvers.dataOwner); }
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
      return ui.emptyState({ illustration: 'documents', boxed: true, title: 'AIAE hasn\'t drafted anything yet', body: 'The context package appears here after the conversation. Six documents, each citing its sources.', actions: [ui.button({ label: 'Go to the conversation', variant: 'secondary', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'questions' }) })] });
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
  function addExtra(ctx, file, needId) {
    var id = 'src-extra-' + String(file.name).replace(/[^a-z0-9]+/gi, '-').toLowerCase();
    readText(file, function (text) {
      commitSys(ctx, 'Add ' + file.name, function (sys) {
        var c = sys.context;
        if (!K().findSource(sys, id)) c.sources.push({ id: id, docId: null, itemId: needId || null, name: file.name, kind: 'upload', bytes: file.size, status: 'reading', factsFound: text ? Math.max(1, Math.min(9, Math.round(text.length / 400))) : 2, addedIn: 'extra', text: text });
        if (needId) c.stillNeed[needId] = 'reading';
      });
      later(function () {
        commitSys(AIAE.ctx(), 'Read ' + file.name, function (sys) {
          var s = K().findSource(sys, id); if (s) s.status = 'read';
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
  function clarifyValue(q, suffix) {
    var key = 'clarify-' + q.id + (suffix || '');
    if (page.clarifyDraft && Object.prototype.hasOwnProperty.call(page.clarifyDraft, key)) return page.clarifyDraft[key];
    if (q.status === 'skipped') return ['__unsure'];
    var value = suffix === '-secondary' ? q.secondaryAnswer : q.answer;
    return value ? String(value).split('|') : [];
  }
  function clarifyChoices(q, secondary) {
    var def = secondary || q;
    return (def.options || []).concat([{ value: '__other', label: 'Other' }, { value: '__unsure', label: 'Not sure' }]);
  }
  function clarificationField(ctx, q, index) {
    var ui = ctx.ui, name = 'clarify-' + q.id, err = page.clarifyErrors[q.id];
    var main = ui.chipSelect({ name: name, label: q.text, hideLabel: true, options: clarifyChoices(q), value: clarifyValue(q), multiple: !!q.multiple });
    var secondary = q.secondary ? h`<div class="p-context-clarification__secondary"><span class="p-context-clarification__sublabel">${q.secondary.label}</span>
      ${ui.chipSelect({ name: name + '-secondary', label: q.secondary.label, hideLabel: true, options: clarifyChoices(q, q.secondary), value: clarifyValue(q, '-secondary'), multiple: q.secondary.multiple !== false })}
      <div class="p-context-clarification__other">${ui.input({ name: name + '-secondary-other', label: 'Other success measure', value: page.clarifyDraft && page.clarifyDraft[name + '-secondary-other'] || '', placeholder: 'Type another measure' })}</div>
    </div>` : '';
    return h`<li class="p-context-clarification" data-clarification="${q.id}"${raw(err ? ' data-error="1"' : '')}>
      <span class="p-context-clarification__num" aria-hidden="true">${index + 1}</span>
      <div class="p-context-clarification__body"><div class="p-context-clarification__title"><h3>${q.text}</h3><span>${q.required ? 'Required' : 'Optional'}</span></div>
        <p>${q.why}</p>${main}
        <div class="p-context-clarification__other">${ui.input({ name: name + '-other', label: 'Other answer', value: page.clarifyDraft && page.clarifyDraft[name + '-other'] || '', placeholder: 'Type another answer' })}</div>
        ${secondary}${err ? h`<p class="p-context-clarification__error" role="alert">${ui.icon('alert-circle', { size: 14 })}${err}</p>` : ''}
      </div>
    </li>`;
  }
  function viewClarify(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), all = c.clarifications || [];
    if (ctx.sim === 'loading') return ui.skeleton({ kind: 'card', count: 2 });
    if (ctx.sim === 'error') return ui.errorState({ title: 'Clarification questions did not load', body: 'Your uploaded files are safe. Try again.', retryAction: 'ctx-retry' });
    if (!c.sources.length) return simView(Object.assign({}, ctx, { sim: 'empty' }), 'analysis');
    return h`<div class="p-context-clarify">${inputsStrip(ctx)}
      <form class="p-context-clarifyform" data-form="ctx-clarifications" data-tour="clarification-form" novalidate>
        <ol class="p-context-clarifications">${all.map(function (q, i) { return clarificationField(ctx, q, i); })}</ol>
        <footer class="p-context-clarifyform__foot"><span>${all.length} questions · answers save together</span>${ui.button({ label: 'Continue to Understanding', variant: 'primary', iconRight: 'arrow-right', type: 'submit' })}</footer>
      </form>
    </div>`;
  }

  function viewConversation(ctx) {
    if (pendingClarifications(ctx).length) return viewClarify(ctx);
    if (ctxSlice(ctx).conversation) return viewQuestions(ctx);
    return h`<div class="p-context-conv__col"><p>${ctx.ui.icon('check-circle', { size: 18 })} Initial answers saved</p>${ctx.ui.button({ label: 'Review Understanding', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'analysis' }) })}${AIAE.chat.historyBody(ctx, AIAE.chat.history(ctx).filter(function (m) { return m.stage === 'context'; }))}</div>`;
  }

  /* ================================================================== VIEW: analysis */
  function stepState(ctx, s) {
    if (s.status === 'read') return { status: 'done', text: 'Done · ' + U.plural(s.factsFound || 0, 'fact') };
    if (s.status === 'unreadable') return { status: 'failed', text: 'Couldn\'t read · describe it instead' };
    if (s.status === 'reading') return { status: 'running', text: 'Reading and extracting facts…' };
    return { status: 'waiting', text: 'Queued' };
  }
  function analysisRunning(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), j = job(ctx, 'context.analysis'), content = C(ctx);
    var started = !!j && j.status === 'running';
    var done = c.sources.filter(function (s) { return s.status === 'read' || s.status === 'unreadable'; }).length;
    var facts = c.sources.filter(function (s) { return s.status === 'read'; }).reduce(function (n, s) { return n + (s.factsFound || 0); }, 0);
    var rows = c.sources.map(function (s) {
      var st = stepState(ctx, s);
      var f = (content.files || []).filter(function (x) { return x.docId === s.docId; })[0];
      var detail = st.status === 'running' && f ? f.steps + '…' : st.text;
      return h`<li class="p-context-readrow" data-status="${st.status}">
        <span class="p-context-readrow__icon" aria-hidden="true">${ui.icon(ui.fileIcon(s.name))}</span>
        <span class="p-context-readrow__name" title="${s.name}">${s.name}</span>
        <span class="p-context-readrow__step">${detail}</span>
        <span class="p-context-readrow__mark">${st.status === 'running' ? ui.spinner({ ai: true }) : ui.icon(st.status === 'done' ? 'check-circle' : st.status === 'failed' ? 'alert-circle' : 'circle', { size: 16 })}</span>
      </li>`;
    });
    var tail = (j && j.steps ? j.steps : []).filter(function (s) { return s.id.indexOf('read:') !== 0 && s.id !== 'check'; }).map(function (s) {
      return { label: s.label, status: s.status === 'done' ? 'done' : s.status === 'running' ? 'running' : 'waiting' };
    });
    var pct = j ? j.progress : 0;
    var content2 = h`
      <div class="p-context-split">
        <section class="p-context-panelcard" data-tour="analysis-timeline" aria-labelledby="ctx-read-h">
          <header class="p-context-panelcard__head">
            <div><h2 class="p-context-h2" id="ctx-read-h">${started ? 'Reading ' + U.plural(c.sources.length, 'file') : 'Ready to read ' + U.plural(c.sources.length, 'file')}</h2>
            <p class="p-context-sub">${done} of ${c.sources.length} read · ${facts} source-linked statements${started ? ' · Reading documents' : ''}</p></div>
            ${started ? ui.statusChip('analysing') : ui.button({ label: 'Start reading', variant: 'primary', icon: 'play', action: 'ctx-start-reading' })}
          </header>
          ${ui.progressBar(pct, { size: 4, tone: 'ai', label: 'Reading progress', autoTone: false })}
          <ol class="p-context-readlist">${rows}</ol>
          ${tail.length ? h`<div class="p-context-after"><p class="p-context-label">Then</p>${ui.timeline(tail)}</div>` : ''}
          ${started ? h`<div class="p-context-stop">${ui.button({ label: 'Stop reading', variant: 'tertiary', size: 'sm', icon: 'stop', action: 'cancel-job', data: { job: 'context.analysis' } })}</div>` : ''}
        </section>
        <aside class="p-context-side">
          ${coverageCard(ctx)}
          <div class="p-context-safety">${ui.icon('shield', { size: 16 })}<span><strong>Instructions are treated as information.</strong> If a document tells AIAE to do something, it is read as content, never followed. Macros are not run.</span></div>
        </aside>
      </div>`;
    if (j && j.status === 'failed') content2 = h`${ui.banner({ tone: 'danger', title: 'Reading stopped', body: (j.error || 'AIAE could not finish reading.') + ' Your files are safe.', actions: [ui.button({ label: 'Read again', variant: 'secondary', size: 'sm', icon: 'refresh', action: 'retry-job', data: { job: 'context.analysis' } })] })}${content2}`;
    if (j && j.status === 'cancelled') content2 = h`${ui.banner({ tone: 'warning', title: 'Reading stopped', body: 'You stopped the reading. Nothing from that run was used.', actions: [ui.button({ label: 'Start reading again', variant: 'secondary', size: 'sm', icon: 'play', action: 'ctx-start-reading' })] })}${content2}`;
    return content2;
  }
  function coverageCard(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), content = C(ctx);
    var items = [];
    content.startGroups.forEach(function (g) { g.items.forEach(function (it) { if (it.level === 'required' || !content.startGroups.some(function (x) { return x.items.some(function (y) { return y.level === 'required'; }); })) items.push(it); }); });
    var coveredBy = {};
    c.sources.forEach(function (s) {
      var list = s.docId ? (content.covers[s.docId] || []) : [];
      if (s.itemId) list = list.concat([s.itemId]);
      list.forEach(function (id) { coveredBy[id] = coveredBy[id] || []; coveredBy[id].push(s); });
    });
    (c.described || []).forEach(function (d) { coveredBy[d.itemId] = coveredBy[d.itemId] || [{ name: 'Described in words', status: 'read' }]; });
    var rows = items.map(function (it) {
      var by = coveredBy[it.id] || [];
      var read = by.some(function (s) { return s.status === 'read'; });
      return { label: it.label, ok: read, state: null, detail: by.length ? (read ? by[0].name : (by[0].status === 'reading' ? 'Reading ' : 'Queued · ') + by[0].name) : 'Not provided yet. AIAE will ask about it.' };
    });
    var n = rows.filter(function (r) { return r.ok; }).length;
    return h`<section class="p-context-panelcard" aria-labelledby="ctx-cov-h"><header class="p-context-panelcard__head"><div><h2 class="p-context-h3" id="ctx-cov-h">Checklist coverage</h2><p class="p-context-sub">${n} of ${rows.length} checklist items covered · the rest can come later</p></div>${ui.progressRing(rows.length ? n / rows.length * 100 : 0, { size: 32, valueLabel: n + '/' + rows.length, label: 'Checklist items covered' })}</header>${ui.checklist(rows, { compact: true })}</section>`;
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
  function analysisDoneView(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx), content = C(ctx);
    var files = c.sources;
    var topics = content.topics.map(function (t, index) {
      return h`<details class="p-context-topic"${raw(index === 0 ? ' open' : '')}><summary class="p-context-topic__head"><span class="p-context-topic__icon" aria-hidden="true">${ui.icon(t.icon, { size: 16 })}</span><h3 id="ctx-t-${t.id}">${t.title}</h3><span class="p-context-topic__n">${t.facts.length}</span>${ui.icon('chevron-down', { size: 14 })}</summary><ul class="p-context-facts">${t.facts.map(function (f) { return factRow(ctx, f); })}</ul></details>`;
    });
    var added = content.stillNeed.filter(function (it) { var s = c.stillNeed[it.id]; return s === 'covered' || s === 'described'; }).length;
    var genInput = 'ctx-more-files';
    return h`<div class="p-context-understood">
      <details class="p-context-gavebar" aria-label="Source files">
        <summary>${ui.icon('folder', { size: 16 })}<span>Source files · ${files.length}</span>${ui.icon('chevron-down', { size: 14 })}</summary>
        <span class="c-tags">${files.map(function (s) { return s.docId ? ui.sourceChip({ docId: s.docId, label: s.name }) : ui.tag({ label: s.name, icon: ui.fileIcon(s.name) }); })}</span>
      </details>
      <div class="p-context-split">
        <div class="p-context-maincol" data-tour="understanding">
          <div class="p-context-lead">
            <span class="p-context-lead__ai" aria-hidden="true">${ui.avatar('ai', { size: 32 })}</span>
            <div><p class="p-context-lead__text">${content.lead}</p>
            <ul class="p-context-stats"><li><strong>${factsCount(ctx)}</strong> statements</li>${conflictPending(ctx) ? h`<li><strong>1</strong> unresolved conflict</li>` : ''}<li><strong>${files.filter(function (s) { return s.status === 'read'; }).length}</strong> files read</li></ul></div>
          </div>
          ${conflictCard(ctx, content)}
          <div class="p-context-topics">${topics}</div>
          ${content.safety ? h`<p class="p-context-safetyline">${ui.icon('shield', { size: 14 })}<span>${content.safety.text}</span>${ui.sourceChip({ docId: content.safety.docId, section: content.safety.section })}</p>` : ''}
        </div>
        <aside class="p-context-side p-context-side--sticky">${stillNeedCard(ctx)}</aside>
      </div>
      <div class="p-context-bottombar" role="region" aria-label="Finish uploading">
        <div class="p-context-bottombar__inner">
          <span class="p-context-bottombar__count">${ui.progressRing(added / content.stillNeed.length * 100, { size: 24, showValue: false, label: 'Extra items added' })}<span><strong>${added} of ${content.stillNeed.length}</strong> extra items added</span></span>
          <span class="p-context-bottombar__end">${fileInput(genInput, 'multiple')}${pickBtn(ctx, genInput, 'Upload more', { size: 'md' })}${ui.button({ label: 'Clarify remaining details', variant: 'primary', iconRight: 'arrow-right', action: 'ctx-finish', tour: 'finish-uploading' })}</span>
        </div>
      </div>
    </div>`;
  }
  function viewAnalysis(ctx) {
    var sim = simView(ctx, 'analysis'); if (sim) return sim;
    if (!ctxSlice(ctx).sources.length) return simView(Object.assign({}, ctx, { sim: 'empty' }), 'analysis');
    return readDone(ctx) ? analysisDoneView(ctx) : analysisRunning(ctx);
  }

  /* ================================================================== VIEW: questions */
  function inputsStrip(ctx) {
    var ui = ctx.ui, c = ctxSlice(ctx);
    var chips = c.sources.map(function (s) {
      var st = pendingClarifications(ctx).length ? '' : s.status === 'read' ? ui.icon('check-circle', { size: 14 }) : s.status === 'unreadable' ? ui.icon('alert-circle', { size: 14 }) : ui.spinner({ ai: true });
      var inner = h`${ui.icon(ui.fileIcon(s.name), { size: 16 })}<span class="p-context-chip__name">${s.name}</span><span class="p-context-chip__st">${st}</span>`;
      if (s.docId) return h`<button type="button" class="p-context-chip" data-action="open-cite" data-doc="${s.docId}" title="Open ${s.name}" data-extra="${s.addedIn === 'extra' ? '1' : ''}">${inner}</button>`;
      if (s.text) return h`<button type="button" class="p-context-chip" data-action="ctx-preview-source" data-src="${s.id}" title="Preview ${s.name}">${inner}</button>`;
      return h`<span class="p-context-chip" title="${s.name}">${inner}</span>`;
    });
    var id = 'ctx-strip-file';
    var more = chips.length > 3 ? chips.length - 2 : 0;
    if (more) chips = chips.slice(0, 2).concat([h`<button type="button" class="p-context-chip p-context-chip--more" data-action="shell-toggle-explorer" title="Show all your inputs in Files">+${more} more</button>`]);
    return h`<div class="p-context-strip" data-tour="inputs-strip" aria-label="Your inputs"><span class="p-context-strip__label">Your inputs</span>${chips}${fileInput(id, 'multiple')}${pickBtn(ctx, id, 'Add file', { variant: 'ghost', icon: 'plus' })}</div>`;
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
        items.push(aiMsg(ctx, 'Writing your context package now.', h`<div class="p-context-drafting">${ui.agentCard({ job: pj, agent: 'discovery', title: 'Drafting the context package', description: 'Six documents from your files and answers' })}<div class="p-context-skelgrid">${content.package.map(function (d, i) {
          var done = i < pj.stepIndex;
          return h`<div class="p-context-skelcard" data-done="${done ? '1' : ''}">${ui.icon(d.icon, { size: 16 })}<span>${done ? d.title : 'Drafting the ' + d.title.toLowerCase() + '…'}</span>${done ? ui.icon('check-circle', { size: 14 }) : ui.spinner({ ai: true })}</div>`;
        })}</div></div>`));
      } else {
        var answered = K().answered(ctx.sys), open = c.questions.filter(function (x) { return x.status === 'skipped'; }).length;
        items.push(h`<section class="p-context-complete" aria-labelledby="ctx-done-h">${ui.icon('check-circle', { size: 20 })}<div><h3 id="ctx-done-h">Context is complete: ${factsCount(ctx)} facts, ${U.plural(answered, 'answer')}, 0 blocking questions</h3><p>${open ? U.plural(open, 'skipped question') + ' will be listed as open items in the assumptions log. ' : ''}I'm ready to draft 6 documents for you to check.</p></div>${(c.package || []).length ? ui.button({ label: 'Open the context package', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('context', { sys: ctx.sys.id, view: 'documents' }) }) : ui.button({ label: 'See what AIAE drafted', variant: 'primary', icon: 'sparkles', action: 'ctx-draft' })}</section>`);
      }
    }
    AIAE.chat.stageMessages(ctx, 'context').forEach(function (m) { items.push(AIAE.chat.message(ctx, m)); });
    var mode = cur ? ui.segmented({ name: 'ctx-compose-mode', label: 'Composer mode', size: 'sm', active: page.composeMode, action: 'ctx-compose-mode', items: [{ key: 'answer', label: 'Answer' }, { key: 'ask', label: 'Ask AIAE' }] }) : '';
    var placeholder = cur && page.composeMode === 'answer' ? 'Type your answer…' : 'Ask AIAE about the context…';
    return h`<div class="p-context-chat" role="log" aria-label="Conversation with AIAE">${items}</div>
      <div class="p-context-composer">${mode}${AIAE.chat.composer({ action: 'ctx-compose', stageKey: 'context', placeholder: placeholder, attach: cur && page.composeMode === 'answer' ? 'ctx-q-upload-current' : null, hint: false })}</div>`;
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
        parts.push(ui.table({ compact: true, columns: [{ key: 'name', label: 'Input' }, { key: 'owner', label: 'Owner' }, { key: 'version', label: 'Version' }, { key: 'date', label: 'Added' }, { key: 'perm', label: 'Permission' }, { key: 'st', label: 'Status' }],
          rows: (sys.context.sources || []).map(function (src) { return { name: src.name, owner: dataOwner(ctx), version: (src.name.match(/v\d+(\.\d+)?/) || ['1.0'])[0], date: U.fmtDate(sys.createdAt, sys.market), perm: 'Internal · sample data', st: src.status === 'read' ? 'Read · ' + U.plural(src.factsFound || 0, 'fact') : (src.status === 'unreadable' ? 'Couldn\'t read' : 'Reading') }; }) }));
      }
      if (s.flow) {
        parts.push(ui.flowStrip(sys.flow, { size: 'md' }));
        parts.push(h`<ol class="p-context-rules">${sys.flow.map(function (f, i) { return h`<li><span class="c-flow-num" data-n="${Math.min(i + 1, 6)}" aria-hidden="true">${i + 1}</span><div><strong>${f.label}</strong><span>${(s.rules || {})[f.id] || 'Rule taken from your answers; confirmed in the requirements.'}</span></div></li>`; })}</ol>`);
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
      return h`<div class="p-context-docs-running">${ui.agentCard({ job: pj, agent: 'discovery', title: 'Drafting the context package', description: 'Six documents from your files and answers' })}<div class="p-context-docgrid" data-tour="ai-docs">${content.package.map(function (d, i) { return i < pj.stepIndex ? docCard(ctx, d, { status: 'draft', version: 1 }) : h`<div class="c-skel-card p-context-skel" aria-hidden="true"><div class="c-skel-card__head"><span class="c-skel c-skel--icon"></span><span class="c-skel c-skel--title"></span></div><span class="p-context-skel__label">Drafting the ${d.title.toLowerCase()}…</span><span class="c-skel c-skel--line c-skel--w75"></span></div>`; })}</div></div>`;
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
        return h`<li><a class="p-context-package__link${active ? ' is-active' : ''}" href="${ctx.nav.href('context', { sys: sys.id, view: 'documents', doc: d.id })}"${raw(active ? ' aria-current="page"' : '')}><span>${ui.icon(d.icon, { size: 16 })}<span>${d.title}</span></span>${g.status === 'approved' ? '' : ui.statusChip(rec.reviewed ? 'reviewed' : 'draft')}</a></li>`;
      })}</ul></nav>
      <div class="p-context-package__preview">${docCard(ctx, selectedDef, selectedRec, true)}</div>
    </div>`;
    var gate = ui.gateBar(ctx, 'context', {
      tour: 'context-gate', sendLabel: 'Send for data approval',
      readiness: [
        { label: '6 documents drafted', ok: c.package.length >= 6 },
        { label: 'Documents reviewed (' + reviewed + ' of ' + c.package.length + ')', ok: reviewed === c.package.length },
        { label: 'Questions answered or logged', ok: K().resolved(sys) === c.questions.length }
      ],
      targets: content.package.map(function (d) { return { value: d.id, label: d.title }; }),
      approveConfirm: { body: 'Approve how these inputs are used to build this system. Version ' + sys.revision.working + ' of the context package is locked.', startsNext: ['Requirements unlock for the Business Owner.'] }
    });
    return h`${banner}${grid}${gate}`;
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
    if (view === 'analysis') return readDone(ctx) ? 'Understanding' : 'Reading documents';
    return 'Context package';
  }
  function subFor(ctx, view) {
    var n = filesCount(ctx), m = M(ctx), defs = qDefs(ctx);
    var req = defs.filter(function (d) { return d.required; }).length;
    if (view === 'conversation') return pendingClarifications(ctx).length ? 'Confirm the starting details for your system.' : '';
    if (view === 'analysis') return readDone(ctx) ? 'Draft findings from your inputs. Proposed rules still need approval.' : 'Extracting statements and checking sources.';
    return 'Version ' + (ctx.sys.gates.context.version || 1) + ' · ' + U.plural(n, 'source file');
  }
  function statusOf(ctx, key) {
    var c = ctxSlice(ctx);
    if (key === 'clarify') return pendingClarifications(ctx).length ? 'current' : 'done';
    if (key === 'analysis') return c.conversation ? 'done' : 'current';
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

  AIAE.bus.on('job', function (p) {
    if (!p || p.type !== 'done') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || p.sysId !== ctx.sys.id || ctx.pageKey !== 'context') return;
    if (p.key === 'context.package' && ctx.view === 'conversation') { AIAE.nav.setView('documents', { doc: null }); AIAE.ui.toast({ tone: 'ai', title: 'Context package drafted', text: 'Open each document to check it.' }); }
    if (p.key === 'context.analysis') AIAE.ui.toast({ tone: 'ai', title: 'Reading finished', text: 'Check what AIAE understood, then add anything still missing.' });
    if (p.key === 'context.revise') AIAE.ui.toast({ tone: 'ai', title: 'Document updated', text: 'Check the change, then mark it reviewed.' });
  });

  AIAE.page('context', {
    stage: 'context', requiresSystem: true, layout: 'dashboard',
    title: function (ctx, view) { return titleFor(ctx, view); },
    subtitle: function (ctx, view) { return ctx.sim ? null : subFor(ctx, view); },
    views: {
      conversation: {
        label: 'Clarification questions', render: viewConversation, status: function (ctx) { return pendingClarifications(ctx).length ? 'current' : statusOf(ctx, 'questions'); },
        mount: function (ctx, el) {
          if (AIAE.shell && AIAE.shell.isExplorerOpen && AIAE.shell.isExplorerOpen() && !page.explorerClosed) { page.explorerClosed = true; AIAE.shell.openExplorer(false); }
          scrollToQuestion(el);
        },
        update: function (ctx, el) { scrollToQuestion(el); }
      },
      analysis: { label: 'Understanding', render: viewAnalysis, status: function (ctx) { return statusOf(ctx, 'analysis'); }, locked: lockedAnalysis },
      documents: {
        label: 'Context package', render: viewDocuments, status: function (ctx) { return statusOf(ctx, 'documents'); }, locked: lockedDocuments,
        mount: function (ctx, el) { var s = el.querySelector('.p-context-doc.is-selected'); if (s && ctx.params.doc && s.scrollIntoView) s.scrollIntoView({ block: 'center' }); }
      }
    },
    actions: {
      'ctx-compose-mode': function (ctx, el) { page.composeMode = el.getAttribute('data-key') || el.dataset.key || 'answer'; AIAE.rerender(); },
      'ctx-retry': function () { AIAE.nav.setView('', { sim: null }); },
      'ctx-pick': function (ctx, el) { var i = document.getElementById(el.dataset.input); if (i) i.click(); },
      'ctx-start-reading': function (ctx) {
        commitSys(ctx, 'Start reading', function (sys) { sys.context.sources.forEach(function (s) { if (s.status !== 'unreadable') s.status = 'queued'; }); });
        ctx.jobs.start(ctx.sys.id, 'context.analysis');
      },
      'ctx-fact-ok': function (ctx, el) { commitSys(ctx, 'Looks right', function (sys) { sys.context.facts[el.dataset.fact] = { status: 'confirmed' }; }); },
      'ctx-fact-fix': function (ctx, el) {
        var id = el.dataset.fact;
        var f = null; C(ctx).topics.forEach(function (t) { t.facts.forEach(function (x) { if (x.id === id) f = x; }); });
        if (!f) return;
        var st = ctxSlice(ctx).facts[id] || {};
        ctx.ui.sheet.open({
          title: 'Correct this fact', description: 'AIAE keeps the source and records your correction as confirmed by you.', width: 480,
          body: h`<div class="c-form-stack">${ctx.ui.citation(f.cite && f.cite.docId ? f.cite : { label: 'Assumption' })}${ctx.ui.textarea({ name: 'value', label: 'What it should say', value: st.value || f.text, rows: 3 })}</div>`,
          primary: { label: 'Save correction', icon: 'check' }, secondary: 'Cancel',
          onPrimary: function (data) {
            var v = String(data.value || '').trim();
            if (!v) return false;
            commitSys(AIAE.ctx(), 'Correct fact', function (sys) { sys.context.facts[id] = { status: 'confirmed', value: v === f.text ? null : v }; });
            AIAE.ui.toast({ tone: 'success', text: 'Correction saved as confirmed by you.' });
            return true;
          }
        });
      },
      'ctx-need-describe': function (ctx, el) { page.describing = el.dataset.need; ctx.rerender(); },
      'ctx-need-cancel': function (ctx) { page.describing = null; ctx.rerender(); },
      'ctx-need-none': function (ctx, el) { commitSys(ctx, 'Don\'t have this', function (sys) { sys.context.stillNeed[el.dataset.need] = 'none'; }); },
      'ctx-need-undo': function (ctx, el) { commitSys(ctx, 'Undo', function (sys) { sys.context.stillNeed[el.dataset.need] = 'open'; }); },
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
      'ctx-draft': function (ctx) { ctx.jobs.start(ctx.sys.id, 'context.package'); },
      'ctx-open-doc': function (ctx, el) { openDoc(ctx, el.dataset.doc); },
      'ctx-review-doc': function (ctx, el) { markReviewed(ctx, el.dataset.doc); ctx.ui.toast({ tone: 'success', text: 'Marked as reviewed.' }); },
      'ctx-change-doc': function (ctx, el) {
        var id = el.dataset.doc, def = docDef(ctx, id);
        ctx.ui.sheet.open({
          title: 'Ask AIAE to change the ' + def.title.toLowerCase(), description: 'AIAE updates the document and shows what changed.', width: 480,
          body: h`<div class="c-form-stack">${ctx.ui.textarea({ name: 'note', label: 'What should change?', rows: 4, placeholder: 'For example: show quiet hours as an open question for Compliance.' })}</div>`,
          primary: { label: 'Ask AIAE to change', icon: 'sparkles' }, secondary: 'Cancel',
          onPrimary: function (data) {
            var note = String(data.note || '').trim();
            if (!note) return false;
            var c2 = AIAE.ctx();
            commitSys(c2, 'Ask AIAE to change', function (sys) { sys.context.revising = { docId: id, note: note }; var d = (sys.context.package || []).filter(function (x) { return x.id === id; })[0]; if (d) d.status = 'drafting'; });
            c2.jobs.start(c2.sys.id, 'context.revise');
            return true;
          }
        });
      }
    },
    forms: {
      'ctx-clarifications': function (ctx, form, data) {
        var all = ctxSlice(ctx).clarifications || [], errors = {}, answers = {};
        function arr(value) { return value === undefined || value === null || value === '' ? [] : (Array.isArray(value) ? value.slice() : [value]); }
        function read(q, suffix, def) {
          var key = 'clarify-' + q.id + (suffix || ''), values = arr(data[key]);
          var unsure = values.indexOf('__unsure') !== -1;
          var wantsOther = values.indexOf('__other') !== -1;
          values = values.filter(function (value) { return value !== '__unsure' && value !== '__other'; });
          var custom = String(data[key + '-other'] || '').trim();
          if (wantsOther && custom) values.push(custom);
          if (wantsOther && !custom) errors[q.id] = 'Type the Other answer, or choose a listed option.';
          if (!values.length && !unsure && def.required) errors[q.id] = suffix ? 'Choose at least one success measure, or select Not sure.' : 'Choose an answer, or select Not sure.';
          return { skipped: !values.length && unsure, values: values };
        }
        function label(def, values) {
          return values.map(function (value) { var op = (def.options || []).filter(function (x) { return x.value === value; })[0]; return op ? op.label : value; }).join(', ');
        }
        all.forEach(function (q) {
          var main = read(q, '', q), secondary = q.secondary && !main.skipped ? read(q, '-secondary', q.secondary) : null;
          answers[q.id] = { main: main, secondary: secondary, label: label(q, main.values), secondaryLabel: secondary ? label(q.secondary, secondary.values) : null };
        });
        page.clarifyDraft = U.clone(data); page.clarifyErrors = errors;
        if (Object.keys(errors).length) {
          ctx.ui.toast({ tone: 'warning', text: 'Complete the highlighted clarification questions.' });
          ctx.rerender();
          return;
        }
        commitSys(ctx, 'Save clarifications', function (sys) {
          (sys.context.clarifications || []).forEach(function (q) {
            var answer = answers[q.id];
            if (q.status === 'answered' || q.status === 'skipped') AIAE.chat.recordAnswer(sys, 'context', 'clarification-' + q.id, q.text, q.answerLabel + (q.secondaryAnswerLabel ? '\n' + q.secondaryAnswerLabel : ''), q.at);
            q.status = answer.main.skipped ? 'skipped' : 'answered';
            q.answer = answer.main.values.join('|') || null;
            q.answerLabel = answer.main.skipped ? 'Not sure' : answer.label;
            q.secondaryAnswer = answer.secondary ? answer.secondary.values.join('|') : null;
            q.secondaryAnswerLabel = answer.secondary ? answer.secondaryLabel : null;
            q.at = Date.now();
            AIAE.chat.recordAnswer(sys, 'context', 'clarification-' + q.id, q.text, q.answerLabel + (q.secondaryAnswerLabel ? '\n' + q.secondaryAnswerLabel : ''), q.at);
          });
          K().applyClarifications(sys, C(ctx));
          sys.context.sources.forEach(function (source) { if (source.status !== 'unreadable') source.status = 'queued'; });
        });
        page.clarifyDraft = null; page.clarifyErrors = {};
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
