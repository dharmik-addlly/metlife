/* AIAE Lead Nurturing — pages/new-system.js. Owner: package B2.
 * The 4-step create wizard (FEEDBACK_ROUND2 §B): start · setup · people · repository (?step=).
 * The draft lives in session.wizard (autosaved on every change). Finishing creates the system with
 * AIAE.model.createSystem (the market's hero template: India 'in-lead-nurturing', Japan 'jp-newsletter' → same id), starts the context.analysis job and opens
 * context.html?view=analysis. Files are read locally with FileReader for a text preview; nothing is sent anywhere. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var STEPS = [
    { key: 'start', label: 'What do you have?' }, { key: 'setup', label: 'Lead nurturing setup' },
    { key: 'people', label: 'People and approvals' }, { key: 'repository', label: 'Code repository' }
  ];
  var TYPES = [
    { id: 'capture', icon: 'plus', label: 'New lead capture & nurture', desc: { JP: 'Capture new sign-ups and nurture them by email.', IN: 'Capture web and campaign leads and nurture them by journey.' }, journeys: { JP: ['Email newsletter subscriber'], IN: ['Young professional', 'Life event'] } },
    { id: 'dormant', icon: 'refresh', label: 'Re-engage dormant leads', desc: { JP: 'Slow, respectful revival for leads that went quiet.', IN: 'Recheck consent, then revive quiet and senior leads.' }, journeys: { JP: ['Dormant revival'], IN: ['Senior customer', 'Dormant revival'] } },
    { id: 'fasttrack', icon: 'phone', label: 'Consultation & web-to-call fast-track', desc: { JP: 'Move consultation requests to advisors quickly.', IN: 'Move call-back and face-to-face requests to sales.' }, journeys: { JP: ['Consultation request'], IN: ['Web-to-call', 'Face-to-face consultation'] } },
    { id: 'seminar', icon: 'calendar', label: 'Seminar & event follow-up', desc: { JP: 'Follow up brochure requesters and seminar applicants.', IN: 'Follow up event and seminar sign-ups.' }, journeys: { JP: ['Brochure requester', 'Seminar applicant'], IN: ['Active buyer'] } },
    { id: 'subscriber', icon: 'mail', label: 'Newsletter & quote subscriber nurture', desc: { JP: 'Route newsletter and quote sign-ups into journeys.', IN: 'Nurture newsletter and quote subscribers.' }, journeys: { JP: ['Email newsletter subscriber', 'Brochure requester', 'OLB applicant', 'Seminar applicant'], IN: ['Life event'] } }
  ];
  var ROLES = [
    ['businessOwner', 'Approves requirements, rules and expected results'], ['dataOwner', 'Approves how your inputs and data are used'],
    ['designReviewers', 'Review the design and the build plan'], ['securityOwner', 'Checks security in the design'],
    ['prReviewer', 'Reviews code changes'], ['uatTech', 'Signs off technical user testing'], ['uatBiz', 'Signs off business user testing'],
    ['deploymentOwner', 'Approves the hand-over or release'], ['opsOwner', 'Runs the system after release']
  ];
  var timers = [];

  /* ------------------------------------------------------------------ state */
  function wsOf(ctx) { return AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {}; }
  function marketOf(ctx) { return wsOf(ctx).market || 'JP'; }
  function lib(market) { var t = heroTemplate(market); return AIAE.content({ id: '__wizard', market: market, contentRef: t ? t.contentRef : null }, 'context'); }
  /* FEEDBACK_ROUND3 §5: no system-type cards and no market selector. The workspace sets the market, and the system is
   * always created for the first time from the market's hero template (it holds every workflow). */
  function heroTemplate(market) {
    var reg = AIAE.registry.templates;
    var id = Object.keys(reg).filter(function (k) { return reg[k].hero && reg[k].market === market; })[0];
    return id ? reg[id] : null;
  }
  function blankWizard(ctx) {
    var ws = wsOf(ctx);
    var tpl = heroTemplate(marketOf(ctx));
    return {
      market: marketOf(ctx), workspaceId: ws.id, type: tpl ? tpl.systemType : 'capture', name: tpl ? tpl.name : '', description: '', nameEdited: !!tpl, template: tpl ? tpl.id : null, docs: {},
      setup: tpl ? { sources: (tpl.sourceIds || []).slice(), channels: (tpl.channelIds || ['email']).slice(), scenarios: (tpl.scenarios || []).slice(), products: (tpl.products || []).slice(), handoff: tpl.handoffId || '', goal: tpl.goal || '', kpis: (tpl.kpis || []).slice(), notSure: {}, docs: {}, text: {} }
        : { sources: [], channels: ['email'], scenarios: [], products: [], handoff: '', goal: '', kpis: [], notSure: {}, docs: {}, text: {} },
      approvers: U.clone(ws.approverDefaults || {}),
      repo: { provider: 'azure-repos', status: 'idle', authorized: false, repoName: '', branch: 'main' },
      tried: {}, savedAt: null
    };
  }
  function wiz(ctx) {
    var w = ctx.session.wizard;
    if (!w || w.workspaceId !== wsOf(ctx).id) return null;
    return w;
  }
  function ensure(ctx) {
    var tplId = ctx.params.template;
    var w = wiz(ctx);
    var tpl = tplId ? AIAE.registry.templates[tplId] : null;
    if (w && (!tpl || w.template === tplId)) return w;
    AIAE.store.commit('Start wizard', function (st) {
      var nw = blankWizard(ctx);
      if (tpl && tpl.market === nw.market) applyTemplate(nw, tpl);
      st.session.wizard = nw;
    });
    return ctx.session.wizard || AIAE.store.get().session.wizard;
  }
  function applyTemplate(w, tpl) {
    var L = lib(w.market);
    w.template = tpl.id;
    w.type = tpl.systemType;
    w.name = tpl.name; w.nameEdited = true;
    w.setup.sources = (tpl.sourceIds || []).slice();
    w.setup.channels = (tpl.channelIds || ['email']).slice();
    w.setup.scenarios = (tpl.scenarios || []).slice();
    w.setup.products = (tpl.products || []).slice();
    w.setup.handoff = tpl.handoffId || '';
    w.setup.goal = tpl.goal || '';
    w.setup.kpis = (tpl.kpis || []).slice();
    Object.keys(tpl.docs || {}).forEach(function (item) { setSampleDoc(w, L, item, tpl.docs[item]); });
  }
  function setSampleDoc(w, L, itemId, docId) {
    var d = AIAE.document(docId);
    if (!d) return;
    w.docs[itemId] = { status: 'ready', docId: docId, name: d.name, bytes: d.bytes };
    (L.covers[docId] || []).forEach(function (other) {
      if (other !== itemId && !w.docs[other]) w.docs[other] = { status: 'covered', by: d.name };
    });
  }
  function mutate(label, fn) {
    AIAE.store.commit(label, function (st) {
      var w = st.session.wizard;
      if (!w) return;
      fn(w, st);
      w.savedAt = Date.now();
    });
  }

  /* ------------------------------------------------------------------ derived */
  function allItems(L) { var out = []; L.startGroups.forEach(function (g) { g.items.forEach(function (it) { out.push(it); }); }); return out; }
  function hasInput(w) { return Object.keys(w.docs).some(function (k) { var d = w.docs[k]; return d.status === 'ready' || d.status === 'described' || d.status === 'checking' || d.status === 'uploading'; }); }
  function covered(d) { return !!d && (d.status === 'ready' || d.status === 'described' || d.status === 'covered'); }
  function addedCount(w, L) {
    var all = allItems(L);
    return { total: all.length, done: all.filter(function (it) { return covered(w.docs[it.id]); }).length };
  }
  function typeDef(id) { return TYPES.filter(function (t) { return t.id === id; })[0] || null; }
  function suggestName(w, L) {
    var m = w.market === 'IN' ? 'India' : 'Japan';
    var t = typeDef(w.type);
    if (!t) return '';
    var dest = (L.setup.handoff.filter(function (x) { return x.id === w.setup.handoff; })[0] || {}).id;
    var names = {
      capture: m + ' New Lead Capture & Nurture', dormant: m + ' Dormant Lead Revival', fasttrack: m + ' Consultation Request Fast-Track',
      seminar: m + ' Seminar & Event Follow-up', subscriber: m + ' Newsletter Subscriber Nurture'
    };
    var base = names[t.id];
    if (t.id !== 'fasttrack' && dest) base += w.market === 'IN' ? ' with Sales Handoff' : ' with Consultation Handoff';
    return base;
  }
  function nameOf(w, L) { return w.nameEdited ? w.name : (suggestName(w, L) || w.name); }
  function flowOf(w, L) {
    var S = L.setup, fl = S.flowLabels;
    var srcs = S.sources.filter(function (s) { return w.setup.sources.indexOf(s.id) !== -1 && s.flow === 'capture'; });
    var chans = S.channels.filter(function (c) { return w.setup.channels.indexOf(c.id) !== -1 && c.tier !== 'future'; });
    var dest = S.handoff.filter(function (x) { return x.id === w.setup.handoff; })[0];
    var out = [];
    out.push({ id: 'capture', label: srcs.length === 1 ? srcs[0].label + ' sign-up' : fl.capture, detail: srcs.length ? srcs.map(function (s) { return s.system; }).join(' · ') : 'Choose your data sources' });
    out.push({ id: 'consent', label: fl.consent, detail: w.market === 'IN' ? 'Per channel, before every message' : 'Email only when OPT_IN is 1' });
    if (w.setup.scenarios.length) out.push({ id: 'routing', label: fl.routing, detail: U.plural(w.setup.scenarios.length, w.market === 'IN' ? 'workflow' : 'journey') + ': ' + w.setup.scenarios.slice(0, 2).join(', ') + (w.setup.scenarios.length > 2 ? '…' : '') });
    out.push({ id: 'nurture', label: chans.length ? chans.map(function (c) { return c.label; }).join(' + ') + ' nurture' : fl.nurture, detail: chans.length ? chans.map(function (c) { return c.provider || c.label; }).join(' · ') : 'Choose your channels' });
    out.push({ id: 'priority', label: fl.priority, detail: 'Rule-based, explained for every change' });
    out.push({ id: 'handoff', label: fl.handoff, detail: dest ? dest.label : 'Choose where ready leads go' });
    return out;
  }
  function repoDefaults(ctx, w) {
    var ws = wsOf(ctx), rd = ws.repoDefaults || {};
    var tplDef = w.template ? AIAE.registry.templates[w.template] : null;
    var slug = tplDef && tplDef.hero ? tplDef.id : (String(nameOf(w, lib(w.market)) || 'system').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 36) || 'system');
    return { org: rd.org || (w.market === 'IN' ? 'pnbmetlife-aiae' : 'metlife-jp-aiae'), devops: rd.project || 'Lead Nurturing', newRepo: 'aiae-' + slug, slug: slug };
  }

  /* ------------------------------------------------------------------ files */
  function readFile(file, done) {
    var ext = String(file.name).split('.').pop().toLowerCase();
    var unreadable = /^(png|jpe?g|gif|mp3|mp4|wav|m4a|zip|exe)$/.test(ext) || file.size > 20 * 1024 * 1024;
    if (/^(txt|md|csv)$/.test(ext) && !unreadable && typeof FileReader !== 'undefined') {
      var fr = new FileReader();
      fr.onload = function () { done({ text: String(fr.result || '').slice(0, 20000), unreadable: false }); };
      fr.onerror = function () { done({ text: null, unreadable: true }); };
      try { fr.readAsText(file); } catch (e) { done({ text: null, unreadable: true }); }
    } else done({ text: null, unreadable: unreadable });
  }
  function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function uploadItem(itemId, file) {
    mutate('Upload ' + file.name, function (w) { w.docs[itemId] = { status: 'uploading', name: file.name, bytes: file.size, progress: 40 }; });
    readFile(file, function (res) {
      later(function () {
        mutate('Check ' + file.name, function (w) { var d = w.docs[itemId]; if (d && d.name === file.name) { d.status = 'checking'; d.text = res.text; } });
        later(function () {
          mutate('Read ' + file.name, function (w) {
            var d = w.docs[itemId];
            if (!d || d.name !== file.name) return;
            d.status = res.unreadable ? 'unreadable' : 'ready';
            d.unreadable = res.unreadable;
          });
          if (AIAE.a11y) AIAE.a11y.announce(file.name + (res.unreadable ? ' could not be read' : ' is ready'));
        }, 900);
      }, 600);
    });
  }
  function uploadSetup(key, file) {
    mutate('Add ' + file.name, function (w) {
      var list = w.setup.docs[key] = w.setup.docs[key] || [];
      if (list.indexOf(file.name) === -1) list.push(file.name);
    });
    AIAE.ui.toast({ tone: 'success', text: file.name + ' added. AIAE reads it with your other documents.' });
  }
  document.addEventListener('change', function (ev) {
    var t = ev.target;
    if (!t || !t.matches || !t.matches('input[type="file"][data-wz-file]')) return;
    var files = Array.prototype.slice.call(t.files || []);
    var item = t.getAttribute('data-item'), key = t.getAttribute('data-setup');
    files.forEach(function (f, i) { if (item && i === 0) uploadItem(item, f); else if (key) uploadSetup(key, f); });
    t.value = '';
  });
  function fileInput(id, attrs) {
    return h`<input type="file" class="sr-only" id="${id}" data-wz-file data-handled ${raw(attrs)} tabindex="-1">`;
  }
  function uploadLabel(id, label, o) {
    o = o || {};
    return AIAE.ui.button({ label: label, variant: o.variant || 'secondary', size: 'sm', icon: 'upload', action: 'wz-pick', data: { input: id } });
  }

  /* ------------------------------------------------------------------ shared chrome */
  function stepper(ctx, cur, w) {
    var idx = STEPS.map(function (s) { return s.key; }).indexOf(cur);
    var maxReached = w ? (w.reached || 0) : 0;
    return AIAE.ui.stepper({
      variant: 'wizard', label: 'Create steps',
      steps: STEPS.map(function (s, i) {
        var st = i < idx ? 'done' : i === idx ? 'current' : 'upcoming';
        return { key: s.key, label: s.label, status: st, href: i < idx || i <= maxReached ? ctx.nav.href('new-system', { step: s.key }) : null };
      })
    });
  }
  function footer(ctx, w, cur) {
    var idx = STEPS.map(function (s) { return s.key; }).indexOf(cur);
    var ui = AIAE.ui;
    var back = idx === 0 ? ui.button({ label: 'Cancel', variant: 'tertiary', href: ctx.nav.href('systems', {}) }) : ui.button({ label: 'Back', variant: 'secondary', icon: 'arrow-left', action: 'wz-go', data: { step: STEPS[idx - 1].key } });
    var saved = w.savedAt ? 'Draft saved ' + U.relTime(w.savedAt) : 'Changes save automatically';
    var primary;
    if (cur === 'repository') primary = '';
    else primary = ui.button({ label: 'Continue', variant: 'primary', iconRight: 'arrow-right', action: 'wz-next', data: { step: cur } });
    return h`<div class="p-new-system-foot" role="region" aria-label="Wizard actions">
      <div class="p-new-system-foot__inner">
        ${back}
        <span class="p-new-system-saved" aria-live="polite">${ui.icon('check-circle', { size: 14 })}<span>${saved}</span></span>
        <span class="p-new-system-foot__end">${ui.button({ label: 'Save draft', variant: 'tertiary', icon: 'save', action: 'wz-save' })}${primary || ''}</span>
      </div>
    </div>`;
  }
  function frame(ctx, w, cur, main, rail) {
    return h`<div class="p-new-system">
      ${stepper(ctx, cur, w)}
      <div class="p-new-system-grid">
        <div class="p-new-system-main">${main}</div>
        <aside class="p-new-system-rail" aria-label="Summary">${rail}</aside>
      </div>
      ${footer(ctx, w, cur)}
    </div>`;
  }
  function section(o) {
    return h`<section class="${'p-new-system-card' + (o.className ? ' ' + o.className : '')}"${raw(o.tour ? ' data-tour="' + U.esc(o.tour) + '"' : '')} aria-labelledby="${o.id}-h">
      <header class="p-new-system-card__head"><div><h2 class="p-new-system-card__title" id="${o.id}-h">${o.title}</h2>${o.sub ? h`<p class="p-new-system-card__sub">${o.sub}</p>` : ''}</div>${o.actions || ''}</header>
      ${o.body}
    </section>`;
  }
  function simState(ctx, cur) {
    var ui = AIAE.ui;
    if (ctx.sim === 'loading') return h`<div class="p-new-system">${stepper(ctx, cur, null)}<div class="p-new-system-grid"><div class="p-new-system-main">${ui.skeleton({ kind: 'card', count: 2 })}${ui.skeleton({ kind: 'text', count: 5 })}</div><aside class="p-new-system-rail">${ui.skeleton({ kind: 'text', count: 4 })}</aside></div></div>`;
    if (ctx.sim === 'error' && cur !== 'repository') return h`<div class="p-new-system">${stepper(ctx, cur, null)}${ui.errorState({ title: 'Your draft didn\'t load', body: 'AIAE could not open this step. Your draft is saved in this browser. Try again.', retryAction: 'wz-retry' })}</div>`;
    return null;
  }

  /* ------------------------------------------------------------------ step 1: start */
  function docRow(ctx, w, it) {
    var ui = AIAE.ui;
    var d = w.docs[it.id] || { status: 'missing' };
    var id = 'wz-file-' + it.id;
    var acts = [];
    var status = d.status;
    var file = { id: it.id, label: it.label, description: it.why, icon: it.icon };
    if (status === 'ready' || status === 'uploading' || status === 'checking' || status === 'unreadable') {
      file = { id: it.id, name: d.name, bytes: d.bytes, progress: d.progress, detail: status === 'ready' ? (d.docId ? 'Ready · sample document' : (d.text ? 'Ready · text preview available' : 'Ready')) : status === 'checking' ? 'Checking type and permission…' : status === 'unreadable' ? 'Couldn\'t read this file type. Describe it instead.' : null, category: it.label };
      if (status === 'ready' && d.text) acts.push(ui.button({ label: 'Preview', variant: 'tertiary', size: 'sm', icon: 'eye', action: 'wz-preview', data: { item: it.id } }));
      if (status === 'ready' && d.docId) acts.push(ui.button({ label: 'Preview', variant: 'tertiary', size: 'sm', icon: 'eye', action: 'open-cite', data: { doc: d.docId } }));
      if (status === 'unreadable') acts.push(ui.button({ label: 'Describe instead', variant: 'secondary', size: 'sm', action: 'wz-describe', data: { item: it.id } }));
      if (status !== 'uploading' && status !== 'checking') acts.push(ui.iconButton({ label: 'Remove ' + d.name, icon: 'trash', size: 'sm', action: 'wz-clear', data: { item: it.id } }));
    } else if (status === 'covered') {
      file = { id: it.id, name: it.label, meta: 'Covered by ' + d.by, icon: it.icon };
      status = 'ready-covered';
      acts.push(fileInput(id, 'data-item="' + it.id + '" accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md,.pptx"'));
      acts.push(uploadLabel(id, 'Add a file', { variant: 'tertiary' }));
    } else if (status === 'described' && !w.editing) {
      file = { id: it.id, label: it.label, description: '"' + String(d.text).slice(0, 110) + (String(d.text).length > 110 ? '…' : '') + '"', icon: it.icon };
      acts.push(ui.button({ label: 'Edit', variant: 'tertiary', size: 'sm', icon: 'edit', action: 'wz-describe', data: { item: it.id } }));
      acts.push(ui.iconButton({ label: 'Clear description', icon: 'x', size: 'sm', action: 'wz-clear', data: { item: it.id } }));
    } else if (status === 'skipped') {
      file = { id: it.id, label: it.label, description: 'You can add this later. AIAE will ask about it in the conversation.', icon: it.icon };
      acts.push(ui.button({ label: 'Undo', variant: 'tertiary', size: 'sm', icon: 'undo', action: 'wz-clear', data: { item: it.id } }));
    } else {
      status = 'missing';
      acts.push(fileInput(id, 'data-item="' + it.id + '" accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md,.pptx,.vtt"'));
      acts.push(uploadLabel(id, 'Upload'));
      acts.push(ui.button({ label: 'Describe', variant: 'tertiary', size: 'sm', action: 'wz-describe', data: { item: it.id } }));
    }
    var rowStatus = status === 'ready-covered' ? 'confirmed' : (status === 'described' ? 'described' : status === 'skipped' ? 'skipped' : status);
    var badge = '';
    var editor = w.describing === it.id ? h`<form class="p-new-system-describe" data-form="wz-describe-save"><input type="hidden" name="item" value="${it.id}">
        ${ui.textarea({ name: 'text', label: 'Describe ' + it.label.toLowerCase() + ' in your own words', value: d.status === 'described' ? d.text : '', rows: 3, placeholder: w.market === 'IN' ? 'For example: leads come from the website term-plan form and Google campaign forms; consent is stored per channel.' : 'For example: leads come from the newsletter form and the quote form; consent is the OPT_IN flag.' })}
        <div class="u-row">${ui.button({ label: 'Save description', variant: 'primary', size: 'sm', type: 'submit' })}${ui.button({ label: 'Cancel', variant: 'tertiary', size: 'sm', action: 'wz-describe-cancel' })}</div></form>` : '';
    return h`<li class="p-new-system-docrow" data-state="${status}">${ui.fileRow({ file: file, status: rowStatus, actions: acts })}${badge}${editor}</li>`;
  }
  function viewStart(ctx) {
    var sim = simState(ctx, 'start'); if (sim) return sim;
    var w = ensure(ctx), ui = AIAE.ui, L = lib(w.market);
    var ws = wsOf(ctx);
    var empty = ctx.sim === 'empty';
    var errDocs = w.tried.start && !hasInput(w) && !empty;
    var name = nameOf(w, L);
    var basics = section({ id: 'wz-basics', title: 'Name your system', sub: 'One lead nurturing system holds all your workflows. When you add workflows later, each addition becomes a new version.', body: h`
      <div class="p-new-system-row2">
        <div class="p-new-system-field">${ui.input({ name: 'name', label: 'System name', value: name, action: 'wz-name', placeholder: 'For example: India Lead Nurturing System', help: 'You can change it later in System settings.' })}</div>
        <div class="p-new-system-field">${ui.input({ name: 'description', label: 'Short description', optional: true, value: w.description || '', action: 'wz-desc', placeholder: 'What the system is for, in one line' })}</div>
      </div>
      <p class="p-new-system-wsnote">${ui.icon('globe', { size: 14 })}<span>Created in <strong>${ws.name}</strong>${w.market === 'IN' ? ' · times in IST · English and Hindi' : ' · times in JST'}</span></p>` });
    var groups = L.startGroups.map(function (g) {
      return h`<div class="p-new-system-group"><h3 class="p-new-system-group__title">${g.label}</h3><ul class="p-new-system-docs p-new-system-docs--compact">${g.items.map(function (it) { return docRow(ctx, empty ? Object.assign({}, w, { docs: {} }) : w, it); })}</ul></div>`;
    });
    var checklist = section({ id: 'wz-docs', tour: 'start-checklist', title: 'What do you have?', className: 'p-new-system-card--checklist',
      sub: 'Add whatever you already have, all of it or only some. Anything you leave out can be added later, and AIAE asks about it in the conversation.',
      actions: ui.button({ label: 'Use sample documents', variant: 'secondary', size: 'sm', icon: 'sparkles', action: 'wz-samples' }),
      body: h`${errDocs ? ui.banner({ tone: 'info', title: 'Add one document or a short description to start', body: 'AIAE needs something to read first. Upload a file, describe an item in a sentence, or use the sample documents. Everything else can come later.' }) : ''}${groups}` });
    var ac = addedCount(empty ? { docs: {} } : w, L);
    var rail = h`
      <div class="p-new-system-railcard">
        <h2 class="p-new-system-railcard__title">What AIAE will do with these</h2>
        <ol class="p-new-system-steps">
          <li>${ui.icon('file-search', { size: 16 })}<span><strong>Read</strong> each file and pick out the facts a lead nurturing system needs.</span></li>
          <li>${ui.icon('check-circle', { size: 16 })}<span><strong>Confirm</strong> what it understood, with a source for every fact.</span></li>
          <li>${ui.icon('chat', { size: 16 })}<span><strong>Ask</strong> about anything else, one question at a time.</span></li>
        </ol>
      </div>
      <div class="p-new-system-railcard">
        <div class="p-new-system-ready"><span class="p-new-system-ready__count u-tabular">${ac.done}</span><div><strong>${ac.done === 1 ? '1 item added' : ac.done + ' items added'}</strong><span>Add the rest now or later. Nothing here blocks you.</span></div></div>
      </div>
      <p class="p-new-system-note">${ui.icon('info', { size: 14 })}<span>Files are read in this browser only and use sample data.</span></p>`;
    return frame(ctx, w, 'start', h`${basics}${checklist}`, rail);
  }

  /* ------------------------------------------------------------------ step 2: setup */
  function notSure(w, key) {
    var on = !!w.setup.notSure[key];
    return h`<button type="button" class="p-new-system-notsure" aria-pressed="${on ? 'true' : 'false'}" data-action="wz-notsure" data-key="${key}">${AIAE.ui.icon(on ? 'check-square' : 'square', { size: 14 })}<span>Not sure — AIAE will ask</span></button>`;
  }
  function addDoc(w, key, label) {
    var id = 'wz-setup-' + key;
    var list = w.setup.docs[key] || [];
    return h`<div class="p-new-system-adddoc">${fileInput(id, 'data-setup="' + key + '" accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md,.pptx"')}${uploadLabel(id, label || 'Add a document for this', { variant: 'tertiary' })}${list.map(function (n) { return AIAE.ui.tag({ label: n, icon: AIAE.ui.fileIcon(n) }); })}</div>`;
  }
  /* FEEDBACK_ROUND3 §7: every question also takes a free-text answer, alongside the chips and the document upload. */
  function freeText(w, key, placeholder) {
    var txt = (w.setup.text || {})[key] || '';
    return AIAE.ui.textarea({ name: 'wz-text-' + key, label: 'Type your answer', optional: true, rows: 2, value: txt, action: 'wz-text', data: { key: key }, placeholder: placeholder || 'Add details in your own words', className: 'p-new-system-q__text' });
  }
  function question(o) {
    return h`<div class="p-new-system-q"${raw(o.tour ? ' data-tour="' + o.tour + '"' : '')}><div class="p-new-system-q__head"><span class="p-new-system-q__num">${o.n}</span><div><h3 class="p-new-system-q__title">${o.title}</h3><p class="p-new-system-q__help">${o.help}</p></div></div><div class="p-new-system-q__body">${o.body}${o.text || ''}</div><div class="p-new-system-q__foot">${o.notSure}${o.addDoc}</div></div>`;
  }
  function viewSetup(ctx) {
    var sim = simState(ctx, 'setup'); if (sim) return sim;
    var w = ensure(ctx), ui = AIAE.ui, L = lib(w.market), S = L.setup;
    var s = ctx.sim === 'empty' ? { sources: [], channels: [], scenarios: [], products: [], handoff: '', goal: '', kpis: [], notSure: {}, docs: {}, text: {} } : w.setup;
    var IN = w.market === 'IN';
    var ph = IN ? {
      sources: 'For example: the term-plan landing page form, Google and Meta campaign forms, and the call-back form',
      channels: 'For example: WhatsApp for reminders, email for longer explainers',
      scenarios: 'For example: start with young professional and web-to-call; add dormant revival in version 2',
      products: 'For example: term life first, health later',
      handoff: 'For example: Salesforce for sales, call-centre queue for call-backs',
      goal: 'For example: more call-backs completed within 30 minutes'
    } : {};
    var ww = Object.assign({}, w, { setup: s });
    var chip = function (name, opts, val, multi, tour) { return ui.chipSelect({ name: name, label: name, hideLabel: true, options: opts, value: val, multiple: multi !== false, action: 'wz-setup', data: { key: name }, tour: tour }); };
    var selectedSources = S.sources.filter(function (x) { return s.sources.indexOf(x.id) !== -1 && x.id !== 'other'; });
    var fieldLists = selectedSources.length ? h`<ul class="p-new-system-fieldlists">${selectedSources.map(function (x) {
      var id = 'wz-fl-' + x.id, list = s.docs['fields-' + x.id] || [];
      return h`<li><span class="p-new-system-fieldlists__name">${ui.icon('database', { size: 14 })}${x.label} <span class="u-subtle">${x.system}</span></span>${list.length ? ui.tag({ label: list[0], icon: 'file-sheet' }) : h`${fileInput(id, 'data-setup="fields-' + x.id + '" accept=".csv,.xlsx,.xls,.txt"')}${uploadLabel(id, 'Upload field list', { variant: 'tertiary' })}`}</li>`;
    })}</ul>` : '';
    var qs = [
      question({ n: 1, title: 'Where do your leads and their data come from?', help: 'Each source becomes a node on the data mapping canvas.', body: h`${chip('sources', S.sources.map(function (x) { return { value: x.id, label: x.label, title: x.system }; }), s.sources)}${fieldLists}`, notSure: notSure(ww, 'sources'), addDoc: addDoc(ww, 'sources'), text: freeText(ww, 'sources', ph.sources) }),
      question({ n: 2, tour: 'channel-chips', title: 'Which channels will reach your leads?', help: w.market === 'IN' ? 'WhatsApp is template messages only. Each channel needs consent and approved wording.' : 'The Japan POC sends email through Adobe Campaign. LINE and SMS are planned for later.', body: chip('channels', S.channels.map(function (c) { return { value: c.id, label: c.label + (c.provider && c.tier !== 'future' ? ' · ' + c.provider : ''), tier: c.tier }; }), s.channels), notSure: notSure(ww, 'channels'), addDoc: addDoc(ww, 'channels'), text: freeText(ww, 'channels', ph.channels) }),
      question({ n: 3, title: IN ? 'Which workflows should the system include?' : 'Which scenarios and journeys should it cover?', help: IN ? 'Each workflow is a journey inside the one system. Pick some now; adding more later creates a new version.' : 'Prospect types from your survey routing.', body: chip('scenarios', S.scenarios, s.scenarios), notSure: notSure(ww, 'scenarios'), addDoc: addDoc(ww, 'scenarios', 'Upload scenario document'), text: freeText(ww, 'scenarios', ph.scenarios) }),
      question({ n: 4, title: 'Which products are in scope?', help: 'Messages follow approved product details only.', body: chip('products', S.products, s.products), notSure: notSure(ww, 'products'), addDoc: addDoc(ww, 'products'), text: freeText(ww, 'products', ph.products) }),
      question({ n: 5, title: 'Where do ready leads go?', help: 'The handoff destination receives a summary for each ready lead.', body: chip('handoff', S.handoff.map(function (x) { return { value: x.id, label: x.label }; }), s.handoff ? [s.handoff] : [], false), notSure: notSure(ww, 'handoff'), addDoc: addDoc(ww, 'handoff'), text: freeText(ww, 'handoff', ph.handoff) }),
      question({ n: 6, title: 'What is the main goal, and how will you measure it?', help: 'AIAE turns the goal into success measures and monitoring.', body: h`${chip('goal', S.goals, s.goal ? [s.goal] : [], false)}<p class="p-new-system-q__sub">Measures</p>${chip('kpis', S.kpis, s.kpis)}`, notSure: notSure(ww, 'goal'), addDoc: addDoc(ww, 'goal'), text: freeText(ww, 'goal', ph.goal) })
    ];
    var main = section({ id: 'wz-setup', tour: 'setup-questions', title: 'Your lead nurturing setup', sub: 'Quick answers that follow the discovery questionnaire. For each question, pick chips, type your own answer, or add a document. Answer what you know.', body: h`<div class="p-new-system-qs">${qs}</div>` });
    var flow = flowOf(ww, L);
    var rail = h`<div class="p-new-system-railcard" data-tour="flow-preview">
        <h2 class="p-new-system-railcard__title">Your lead flow</h2>
        <p class="p-new-system-railcard__sub">Updates as you answer.</p>
        ${ui.flowStrip(flow, { caption: U.plural(flow.length, 'step') })}
        <ol class="p-new-system-flow">${flow.map(function (f, i) { return h`<li><span class="c-flow-num" data-n="${Math.min(i + 1, 6)}" aria-hidden="true">${i + 1}</span><span class="p-new-system-flow__text"><span class="p-new-system-flow__label">${f.label}</span><span class="p-new-system-flow__detail">${f.detail}</span></span></li>`; })}</ol>
      </div>
      <p class="p-new-system-note">${ui.icon('info', { size: 14 })}<span>No starting rules here. AIAE asks about quiet hours and follow-ups later, with evidence from your documents.</span></p>`;
    return frame(ctx, w, 'setup', main, rail);
  }

  /* ------------------------------------------------------------------ step 3: people */
  function viewPeople(ctx) {
    var sim = simState(ctx, 'people'); if (sim) return sim;
    var w = ensure(ctx), ui = AIAE.ui;
    var ws = wsOf(ctx), def = ws.approverDefaults || {};
    var people = Object.keys(AIAE.registry.people).map(function (k) { return AIAE.registry.people[k]; }).filter(function (p) { return p.market === w.market || (p.roles && p.roles[ws.id]); });
    var rows = ROLES.map(function (r) {
      var key = r[0], val = w.approvers[key], d = def[key];
      var ids = Array.isArray(val) ? val : [val];
      var dids = Array.isArray(d) ? d : [d];
      return h`<li class="p-new-system-person">${ids.map(function (id, i) {
        var changed = ctx.sim !== 'empty' && id !== dids[i];
        return h`<div class="p-new-system-person__pick">${ui.peoplePicker({ name: 'ap-' + key + '-' + i, label: ui.roleLabel(key) + (ids.length > 1 ? ' ' + (i + 1) : ''), value: id, people: people, action: 'wz-approver', data: { role: key, idx: i } })}${changed ? h`<span class="p-new-system-changed">${ui.icon('edit', { size: 12 })}Changed from default</span>` : ''}</div>`;
      })}<p class="p-new-system-person__why">${r[1]}</p></li>`;
    });
    var main = section({ id: 'wz-people', tour: 'approvers', title: 'People and approvals', sub: 'These named people approve each step. They are filled in from your workspace; change them only if this system needs different people.', actions: ui.button({ label: 'Reset to workspace defaults', variant: 'tertiary', size: 'sm', icon: 'undo', action: 'wz-approvers-reset' }), body: h`<ul class="p-new-system-people">${rows}</ul>` });
    var rail = h`<div class="p-new-system-railcard"><h2 class="p-new-system-railcard__title">An AI never approves</h2><p class="p-new-system-railcard__sub">Every decision is recorded with the person, their role and the version they approved.</p>
      <ul class="p-new-system-gates">${[['Context package', 'dataOwner'], ['Requirements', 'businessOwner'], ['Design and plan', 'designReviewers'], ['Hand-over / release', 'deploymentOwner']].map(function (g) { var id = w.approvers[g[1]]; id = Array.isArray(id) ? id[id.length - 1] : id; return h`<li><span>${g[0]}</span>${ui.personChip(id, null, { size: 20 })}</li>`; })}</ul></div>
      <p class="p-new-system-note">${ui.icon('users', { size: 14 })}<span>Access comes from SSO groups in Workspace settings.</span></p>`;
    return frame(ctx, w, 'people', main, rail);
  }

  /* ------------------------------------------------------------------ step 4: repository */
  function viewRepository(ctx) {
    var sim = simState(ctx, 'repository'); if (sim) return sim;
    var w = ensure(ctx), ui = AIAE.ui;
    var rd = repoDefaults(ctx, w);
    var r = w.repo;
    var status = ctx.sim === 'error' ? 'error' : r.status;
    var authorized = r.authorized || status === 'error';
    var repoName = r.repoName || rd.newRepo;
    var tiles = h`<div class="p-new-system-providers" role="radiogroup" aria-label="Repository provider">
      <button type="button" class="p-new-system-provider" role="radio" aria-checked="true" data-action="wz-noop"><span class="p-new-system-provider__logo" aria-hidden="true">${ui.icon('git-branch')}</span><span><strong>Azure Repos</strong><span>Enabled for this instance</span></span>${ui.icon('check-circle', { size: 16 })}</button>
      <button type="button" class="p-new-system-provider" role="radio" aria-checked="false" aria-disabled="true" data-action="disabled-reason" data-reason="Not enabled for this instance. Your Platform Owner can turn it on."><span class="p-new-system-provider__logo" aria-hidden="true">${ui.icon('git-pull-request')}</span><span><strong>GitHub Enterprise</strong><span>Not enabled for this instance</span></span></button>
    </div>`;
    var chip = status === 'connected' ? ui.statusChip('connected') : status === 'checking' ? ui.statusChip({ label: 'Checking access…', tone: 'ai', spin: true }) : status === 'error' ? ui.statusChip({ label: 'No access', tone: 'danger', icon: 'alert-circle' }) : ui.statusChip('not-connected');
    var auth = authorized
      ? h`<div class="p-new-system-auth is-done">${ui.icon('check-circle', { size: 16 })}<span>Signed in with MetLife SSO as <strong>${(ctx.user || {}).name || 'you'}</strong> · organisation <span class="p-new-system-mono">${rd.org}</span></span></div>`
      : h`<div class="p-new-system-auth">${ui.button({ label: r.status === 'authorizing' ? 'Signing in…' : 'Authorize with MetLife SSO', variant: 'secondary', icon: 'key', action: 'wz-authorize', loading: r.status === 'authorizing' })}<span class="u-subtle">AIAE uses your SSO session; no passwords are stored.</span></div>`;
    var options = [{ value: rd.newRepo, label: 'Create new repository ' + rd.newRepo }, { value: 'lead-nurturing-shared', label: 'lead-nurturing-shared (existing)' }, { value: 'digital-sales-web', label: 'digital-sales-web (existing)' }];
    var form = h`<div class="p-new-system-repoform"${raw(authorized ? '' : ' aria-disabled="true"')}>
      <div class="p-new-system-row2">
        ${ui.input({ name: 'org', label: 'Organisation', value: rd.org, readonly: true, mono: true })}
        ${ui.input({ name: 'devops', label: 'Azure DevOps project', value: rd.devops, readonly: true })}
      </div>
      <div class="p-new-system-row2">
        ${ui.select({ name: 'repo', label: 'Repository', value: repoName, options: options, action: 'wz-repo', disabled: !authorized, help: authorized ? 'Search or create. A new repository gets a protected main branch.' : 'Authorize first to list repositories.' })}
        ${ui.select({ name: 'branch', label: 'Default branch', value: 'main', options: ['main'], disabled: !authorized })}
      </div>
      <p class="p-new-system-branchnote">${ui.icon('git-branch', { size: 14 })}<span>AIAE works on its own branch <span class="p-new-system-mono">aiae/${rd.slug}</span> and sends every change for review. It never pushes to main.</span></p>
    </div>`;
    var perms = ui.checklist([
      { label: 'Read code', ok: true }, { label: 'Create branches (aiae/*)', ok: true }, { label: 'Open pull requests for review', ok: true }, { label: 'Read build and test results', ok: true }
    ], { compact: true, label: 'Permissions AIAE will use' });
    var errBox = status === 'error' ? ui.banner({ tone: 'danger', title: 'No access to this repository', body: 'Your SSO account is not in the repository\'s contributors group, so AIAE cannot create its branch. Ask the repository admin for access, or choose another repository.', actions: [ui.button({ label: 'Request access', variant: 'secondary', size: 'sm', icon: 'send', action: 'wz-request-access' })] }) : '';
    var card = section({ id: 'wz-repo', tour: 'repo-card', title: 'Connect your code repository', sub: 'AIAE keeps this system\'s code here, works on its own branch and sends every change to your team for review.', actions: chip, body: h`
      ${tiles}${auth}${form}
      <div class="p-new-system-perms"><h3 class="p-new-system-group__title">Permissions AIAE will use</h3>${perms}</div>
      ${errBox}
      <div class="p-new-system-repoactions">
        ${ui.button({ label: 'Connect later', variant: 'tertiary', action: 'wz-finish', data: { later: '1' } })}
        ${ui.button({ label: 'Connect and let AIAE read your documents', variant: 'primary', iconRight: 'arrow-right', action: 'wz-finish', disabled: !authorized || status === 'checking' || status === 'error', disabledReason: status === 'error' ? 'Request access or choose another repository first.' : 'Authorize with MetLife SSO first.', loading: status === 'checking', loadingLabel: 'Checking access…' })}
      </div>` });
    var L = lib(w.market);
    var docs = Object.keys(w.docs).filter(function (k) { return w.docs[k].status === 'ready'; }).length;
    var rail = h`<div class="p-new-system-railcard"><h2 class="p-new-system-railcard__title">What happens next</h2>
      ${ui.timeline([
        { label: 'AIAE reads your ' + U.plural(docs, 'document'), detail: 'You see each file being read, with the facts it found.', status: 'current' },
        { label: 'It confirms what it understood', detail: 'Verified facts, conflicts and what is still missing.' },
        { label: 'You chat to fill the gaps', detail: 'One question at a time.' },
        { label: 'It drafts the context package', detail: 'The Data Owner approves it.' }
      ])}</div>
      <div class="p-new-system-railcard p-new-system-summary"><h2 class="p-new-system-railcard__title">Your system</h2>
        ${ui.dl([{ label: 'Name', value: nameOf(w, L) }, { label: 'Market', value: w.market === 'IN' ? 'India · Pilot' : 'Japan · POC' }, { label: w.market === 'IN' ? 'Workflows' : 'Journeys', value: w.setup.scenarios.length ? String(w.setup.scenarios.length) : null }, { label: 'Documents', value: docs ? String(docs) : null }], { stacked: true })}
      </div>`;
    return frame(ctx, w, 'repository', card, rail);
  }

  /* ------------------------------------------------------------------ validation & finish */
  function validate(w, step) {
    if (step === 'start') return hasInput(w) && !!String(nameOf(w, lib(w.market))).trim();
    return true;
  }
  function go(step) { AIAE.nav.setView('', { step: step, view: null, template: null, sim: null }); window.scrollTo(0, 0); }
  function finish(ctx, later) {
    var w = wiz(ctx);
    if (!w) return;
    var L = lib(w.market), S = L.setup;
    var tpl = w.template ? AIAE.registry.templates[w.template] : null;
    var rd = repoDefaults(ctx, w);
    var docs = [];
    allItems(L).forEach(function (it) {
      var d = w.docs[it.id];
      if (!d) return;
      if (d.status === 'ready' || d.status === 'unreadable') docs.push({ itemId: it.id, docId: d.docId || null, name: d.name, bytes: d.bytes, text: d.text || null, unreadable: d.status === 'unreadable' });
      else if (d.status === 'described') docs.push({ itemId: it.id, label: it.label, described: d.text });
    });
    var chans = S.channels.filter(function (c) { return w.setup.channels.indexOf(c.id) !== -1; }).map(function (c) { return { id: c.id, label: c.label, provider: c.provider, tier: c.tier }; });
    if (w.market === 'JP') S.channels.forEach(function (c) { if (c.tier === 'future' && !chans.some(function (x) { return x.id === c.id; })) chans.push({ id: c.id, label: c.label, provider: null, tier: 'future', note: 'Future' }); });
    var dest = S.handoff.filter(function (x) { return x.id === w.setup.handoff; })[0];
    var name = nameOf(w, L);
    var t = typeDef(w.type) || {};
    var hero = !!(tpl && tpl.hero);
    var seed = hero ? AIAE.registry.systemSeeds[tpl.id] : null;
    var overrides = {
      name: name, shortName: tpl && tpl.name === name ? tpl.shortName : name.replace(/^(Japan|India)\s+/, ''), type: hero && seed ? seed.type : (t.id || 'capture'), typeLabel: hero && seed ? seed.typeLabel : t.label,
      journeys: w.setup.scenarios.length ? w.setup.scenarios.slice() : (t.journeys ? t.journeys[w.market] : []),
      products: w.setup.products.slice(), goal: w.setup.goal || (tpl && tpl.goal) || '',
      leadSources: S.sources.filter(function (x) { return w.setup.sources.indexOf(x.id) !== -1; }).map(function (x) { return { id: x.id, label: x.label, system: x.system }; }),
      channels: chans, approvers: U.clone(w.approvers),
      repo: { org: rd.org, project: rd.devops, name: w.repo.repoName || rd.newRepo, workBranch: 'aiae/' + rd.slug },
      intake: { docs: docs, setup: U.clone(w.setup) }
    };
    if (w.description) overrides.description = w.description;
    if (hero && seed && seed.workflows) {
      var picked = overrides.journeys;
      overrides.workflows = seed.workflows.filter(function (f) { return picked.indexOf(f.label) !== -1; });
      if (!overrides.workflows.length) { overrides.workflows = U.clone(seed.workflows); overrides.journeys = seed.journeys.slice(); }
    }
    if (dest) overrides.handoff = { destination: dest.destination, fields: hero && seed ? seed.handoff.fields.slice() : [] };
    if (!hero) {
      overrides.flow = flowOf(w, L).map(function (f) { return { id: f.id, label: f.label }; });
      var nq = L.questions.length;
      var facts = docs.reduce(function (n, d) { var f = L.files.filter(function (x) { return x.docId === d.docId; })[0]; return n + (d.described ? 0 : (f ? f.facts : 3)); }, 0);
      overrides.metrics = { files: docs.filter(function (d) { return !d.described; }).length, facts: facts, conflicts: 1, gaps: 2, questions: nq, questionsRequired: L.questions.filter(function (x) { return x.required; }).length, questionsOptional: L.questions.filter(function (x) { return !x.required; }).length, aiDocuments: 6 };
    }
    var opts = { templateId: tpl ? tpl.id : null, overrides: overrides };
    if (hero) opts.id = tpl.id;
    var sys = AIAE.model.createSystem(opts);
    AIAE.store.commit('Connect repository', function (st) {
      var s = st.systems[sys.id];
      if (!later) { s.repo.status = 'connected'; s.repo.connectedAt = Date.now(); }
      AIAE.model.audit(s, Date.now(), { type: 'human', id: st.session.userId }, later ? 'skipped repository' : 'connected repository', null, later ? 'Repository connection left for later.' : 'Connected Azure Repos ' + s.repo.org + '/' + s.repo.name + '.');
      st.session.wizard = null;
      st.session.flash = { tone: 'success', title: 'Lead nurturing system created', text: 'AIAE is reading your documents now.' };
    });
    AIAE.jobs.start(sys.id, 'context.analysis');
    AIAE.nav.go('context', { sys: sys.id, view: 'analysis' });
  }

  /* ------------------------------------------------------------------ page */
  AIAE.page('new-system', {
    requiresSystem: false, layout: 'form', tabs: false,
    title: function () { return 'New lead nurturing system'; },
    subtitle: function (ctx, view) {
      return ({
        start: 'Tell AIAE what kind of system you need and add what you already have. Next, you answer a few setup questions.',
        setup: 'Where leads come from, how you reach them and where ready leads go. The preview draws your lead flow.',
        people: 'Named people approve every step. Next, you connect the code repository.',
        repository: 'The last step. After connecting, AIAE reads your documents and shows what it understood.'
      })[view] || '';
    },
    eyebrow: function (ctx, view) { var i = STEPS.map(function (s) { return s.key; }).indexOf(view); return 'Step ' + (i + 1) + ' of 4 · ' + (STEPS[i] || STEPS[0]).label; },
    defaultView: function () { return 'start'; },
    views: {
      start: { label: 'What do you have?', render: viewStart, layout: 'form' },
      setup: { label: 'Lead nurturing setup', render: viewSetup, layout: 'form' },
      people: { label: 'People and approvals', render: viewPeople, layout: 'form' },
      repository: { label: 'Code repository', render: viewRepository, layout: 'form' }
    },
    actions: {
      'wz-noop': function () {},
      'wz-pick': function (ctx, el) { var inp = document.getElementById(el.dataset.input); if (inp) inp.click(); },
      'wz-retry': function () { AIAE.nav.setView('', { sim: null }); },
      'wz-go': function (ctx, el) { go(el.dataset.step); },
      'wz-next': function (ctx, el) {
        var w = wiz(ctx); if (!w) return;
        var step = el.dataset.step;
        if (!validate(w, step)) {
          mutate('Check step', function (x) { x.tried[step] = true; });
          AIAE.ui.toast({ tone: 'info', title: 'One more thing', text: !String(nameOf(w, lib(w.market))).trim() ? 'Give your system a name.' : 'Add one document or a short description so AIAE has something to read.' });
          return;
        }
        var idx = STEPS.map(function (s) { return s.key; }).indexOf(step);
        mutate('Continue', function (x) { x.reached = Math.max(x.reached || 0, idx + 1); });
        go(STEPS[idx + 1].key);
      },
      'wz-save': function () { mutate('Save draft', function () {}); AIAE.ui.toast({ tone: 'success', title: 'Draft saved', text: 'It stays in this browser until you finish or reset the demo.' }); },
      'wz-type': function (ctx, el) { mutate('Choose type', function (w) { w.type = el.dataset.type; if (!w.setup.scenarios.length) { var t = typeDef(w.type); w.setup.scenarios = t.journeys[w.market].slice(); } }); },
      'wz-desc': function (ctx, el) { var v = String(el.value || '').trim(); mutate('Description', function (w) { w.description = v; }); },
      'wz-text': function (ctx, el) { var v = String(el.value || ''); var k = el.dataset.key; mutate('Answer ' + k, function (w) { w.setup.text = w.setup.text || {}; w.setup.text[k] = v; if (v.trim()) w.setup.notSure[k] = false; }); },
      'wz-name': function (ctx, el) { var v = String(el.value || '').trim(); mutate('Name', function (w) { w.name = v; w.nameEdited = !!v; }); },
      'wz-samples': function (ctx) {
        mutate('Use sample documents', function (w) { var L = lib(w.market); Object.keys(L.sampleDocs).forEach(function (k) { setSampleDoc(w, L, k, L.sampleDocs[k]); }); });
        AIAE.ui.toast({ tone: 'success', text: 'Sample documents added. They contain fictional sample content only.' });
      },
      'wz-describe': function (ctx, el) { mutate('Describe', function (w) { w.describing = el.dataset.item; }); },
      'wz-describe-cancel': function () { mutate('Cancel describe', function (w) { w.describing = null; }); },
      'wz-skip': function (ctx, el) { mutate('Skip', function (w) { w.docs[el.dataset.item] = { status: 'skipped' }; }); },
      'wz-clear': function (ctx, el) { mutate('Clear', function (w) { delete w.docs[el.dataset.item]; }); },
      'wz-preview': function (ctx, el) {
        var w = wiz(ctx); var d = w && w.docs[el.dataset.item]; if (!d) return;
        AIAE.widgets.docViewer.open({ id: 'preview', name: d.name, kind: 'doc', bytes: d.bytes, sections: [{ id: 'p', title: 'Text preview', body: d.text || '' }] });
      },
      'wz-setup': function (ctx, el) {
        var key = el.dataset.key, val = el.value, on = el.checked;
        mutate('Setup ' + key, function (w) {
          var s = w.setup;
          if (key === 'handoff' || key === 'goal') s[key] = on ? val : '';
          else { var list = s[key]; var i = list.indexOf(val); if (on && i === -1) list.push(val); if (!on && i !== -1) list.splice(i, 1); }
          s.notSure[key === 'kpis' ? 'goal' : key] = false;
        });
      },
      'wz-notsure': function (ctx, el) { mutate('Not sure', function (w) { var k = el.dataset.key; w.setup.notSure[k] = !w.setup.notSure[k]; }); },
      'wz-approver': function (ctx, el) {
        var role = el.dataset.role, idx = Number(el.dataset.idx) || 0, v = el.value;
        mutate('Approver', function (w) { if (Array.isArray(w.approvers[role])) w.approvers[role][idx] = v; else w.approvers[role] = v; });
      },
      'wz-approvers-reset': function (ctx) { var d = U.clone(wsOf(ctx).approverDefaults || {}); mutate('Reset approvers', function (w) { w.approvers = d; }); },
      'wz-authorize': function () {
        mutate('Authorize', function (w) { w.repo.status = 'authorizing'; });
        later(function () { mutate('Authorized', function (w) { w.repo.status = 'idle'; w.repo.authorized = true; }); }, 1100);
      },
      'wz-repo': function (ctx, el) { var v = el.value; mutate('Repository', function (w) { w.repo.repoName = v; }); },
      'wz-request-access': function () { AIAE.ui.toast({ tone: 'success', title: 'Access requested', text: 'The repository admin gets your request. You can connect later from System settings.' }); },
      'wz-finish': function (ctx, el) {
        var w = wiz(ctx); if (!w) return;
        if (!validate(w, 'start')) { go('start'); mutate('Check step', function (x) { x.tried.start = true; }); return; }
        if (el.dataset.later) { finish(ctx, true); return; }
        mutate('Check access', function (x) { x.repo.status = 'checking'; });
        later(function () { mutate('Connected', function (x) { x.repo.status = 'connected'; }); later(function () { finish(AIAE.ctx(), false); }, 500); }, 1200);
      }
    },
    forms: {
      'wz-describe-save': function (ctx, form, data) {
        var text = String(data.text || '').trim();
        if (!text) { AIAE.ui.toast({ tone: 'warning', text: 'Write a sentence or two, or cancel.' }); return; }
        mutate('Describe ' + data.item, function (w) { w.docs[data.item] = { status: 'described', text: text }; w.describing = null; });
      }
    },
    onLeave: function () { timers.forEach(clearTimeout); }
  });
})();
