/* AIAE Lead Nurturing — pages/new-system.js. Owner: package B2.
 * The 3-step create wizard: inputs · approvers · repository (?step=).
 * The draft lives in session.wizard (autosaved on every change). Finishing creates the system with
 * AIAE.model.createSystem (the market's hero template: India 'in-lead-nurturing', Japan 'jp-newsletter' → same id), starts the context.analysis job and opens
 * context.html?view=clarify. Files are read locally with FileReader for a text preview; nothing is sent anywhere. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var STEPS = [
    { key: 'start', label: 'Inputs' }, { key: 'people', label: 'Approvers' },
    { key: 'repository', label: 'Repository' }
  ];
  var TYPES = [
    { id: 'capture', icon: 'plus', label: 'Lead management system for new lead capture', desc: { JP: 'Capture new sign-ups and follow up with them by email through the lead management system.', IN: 'Capture web and campaign leads and follow up with them by journey through the lead management system.' }, journeys: { JP: ['Email newsletter subscriber'], IN: ['Young professional', 'Life event'] } },
    { id: 'dormant', icon: 'refresh', label: 'Re-engage dormant leads', desc: { JP: 'Slow, respectful revival for leads that went quiet.', IN: 'Recheck consent, then revive quiet and senior leads.' }, journeys: { JP: ['Dormant revival'], IN: ['Senior customer', 'Dormant revival'] } },
    { id: 'fasttrack', icon: 'phone', label: 'Consultation & web-to-call fast-track', desc: { JP: 'Move consultation requests to advisors quickly.', IN: 'Move call-back and face-to-face requests to sales.' }, journeys: { JP: ['Consultation request'], IN: ['Web-to-call', 'Face-to-face consultation'] } },
    { id: 'seminar', icon: 'calendar', label: 'Seminar & event follow-up', desc: { JP: 'Follow up brochure requesters and seminar applicants.', IN: 'Follow up event and seminar sign-ups.' }, journeys: { JP: ['Brochure requester', 'Seminar applicant'], IN: ['Active buyer'] } },
    { id: 'subscriber', icon: 'mail', label: 'Newsletter & quote subscriber lead management system', desc: { JP: 'Route newsletter and quote sign-ups into journeys.', IN: 'Use the lead management system to follow up with newsletter and quote subscribers.' }, journeys: { JP: ['Email newsletter subscriber', 'Brochure requester', 'OLB applicant', 'Seminar applicant'], IN: ['Life event'] } }
  ];
  var INPUT_SECTIONS = [
    { id: 'requirements', label: 'Requirements & notes', icon: 'file-text' },
    { id: 'workflows', label: 'Workflows & messages', icon: 'route' },
    { id: 'data', label: 'Data & rules', icon: 'database' },
    { id: 'other', label: 'Other', icon: 'folder' }
  ];
  var timers = [];
  var patError = '';

  /* ------------------------------------------------------------------ state */
  function wsOf(ctx) {
    var base = AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {};
    var out = U.clone(base);
    var settings = ((ctx.session.p_wsSettings || {})[base.id]) || {};
    var approvers = ((ctx.session.p_wsApprovers || {})[base.id]) || {};
    out.repoDefaults = Object.assign({}, base.repoDefaults || {}, settings.repoDefaults || {});
    out.approverDefaults = Object.assign({}, base.approverDefaults || {});
    Object.keys(approvers).forEach(function (role) {
      if (approvers[role] && approvers[role].person) out.approverDefaults[role] = approvers[role].person;
    });
    return out;
  }
  function marketOf(ctx) { return wsOf(ctx).market || 'JP'; }
  function lib(market) { var t = heroTemplate(market); return AIAE.content({ id: '__wizard', market: market, contentRef: t ? t.contentRef : null }, 'context'); }
  /* The regional template supplies available labels, not a new system's scope. */
  function heroTemplate(market) {
    var reg = AIAE.registry.templates;
    var id = Object.keys(reg).filter(function (k) { return reg[k].hero && reg[k].market === market; })[0];
    return id ? reg[id] : null;
  }
  function blankWizard(ctx) {
    var ws = wsOf(ctx);
    var tpl = heroTemplate(marketOf(ctx));
    var owner = ctx.user || AIAE.person(ctx.session.userId) || {};
    return {
      market: marketOf(ctx), workspaceId: ws.id, type: 'capture', name: tpl ? tpl.name : '', description: '', nameEdited: !!tpl, template: null, docs: {},
      ownerId: owner.id || ctx.session.userId || null, ownerName: owner.name || '',
      setup: { sources: [], channels: [], scenarios: [], products: [], handoff: '', goal: '', kpis: [], notSure: {}, docs: {}, text: {} },
      defaultApproverId: (ws.approverDefaults || {}).businessOwner || ctx.session.userId,
      approvers: AIAE.model.singleApprovers(ws.id, (ws.approverDefaults || {}).businessOwner || ctx.session.userId), stageApprovers: {},
      repo: { provider: 'github', authMethod: 'pat', status: 'idle', authorized: false, repoName: '', branch: 'main' },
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
    if (w && (!tpl || w.template === tplId)) {
      if (!w.repo || w.repo.provider !== 'github' || w.repo.authMethod !== 'pat') {
        mutate('Use GitHub PAT connection', function (draft) {
          var previous = draft.repo || {};
          draft.repo = { provider: 'github', authMethod: 'pat', status: 'idle', authorized: false, repoName: previous.repoName || '', branch: previous.branch || 'main' };
        });
      }
      return w;
    }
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
    w.docs[itemId] = { status: 'ready', docId: docId, name: d.name, bytes: d.bytes, section: sectionForItem(itemId) };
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
  function documentIds(w) { return Object.keys(w.docs).filter(function (id) { return ['ready', 'described', 'uploading', 'checking', 'unreadable'].indexOf(w.docs[id].status) !== -1; }); }
  function sectionForItem(itemId) {
    if (/^(brief|brd|notes|transcripts|chats)$/.test(itemId)) return 'requirements';
    if (/^(journeys|diagram|templates)$/.test(itemId)) return 'workflows';
    if (/^(sources|fields|samples|consent|tests|kpis)$/.test(itemId)) return 'data';
    return 'other';
  }
  function documentSection(w, itemId) { return (w.docs[itemId] && w.docs[itemId].section) || sectionForItem(itemId); }
  function pendingFiles(w) { return documentIds(w).some(function (id) { return ['uploading', 'checking'].indexOf(w.docs[id].status) !== -1; }); }
  function hasInput(w) { return documentIds(w).some(function (id) { return ['ready', 'described'].indexOf(w.docs[id].status) !== -1; }); }
  function typeDef(id) { return TYPES.filter(function (t) { return t.id === id; })[0] || null; }
  function suggestName(w, L) {
    var m = w.market === 'IN' ? 'India' : 'Japan';
    var t = typeDef(w.type);
    if (!t) return '';
    var dest = (L.setup.handoff.filter(function (x) { return x.id === w.setup.handoff; })[0] || {}).id;
    var names = {
      capture: m + ' Lead Management System for New Lead Capture', dormant: m + ' Dormant Lead Revival', fasttrack: m + ' Consultation Request Fast-Track',
      seminar: m + ' Seminar & Event Follow-up', subscriber: m + ' Newsletter Subscriber Lead Management System'
    };
    var base = names[t.id];
    if (t.id !== 'fasttrack' && dest) base += w.market === 'IN' ? ' with Sales Handoff' : ' with Consultation Handoff';
    return base;
  }
  function nameOf(w, L) { return w.nameEdited ? w.name : (suggestName(w, L) || w.name); }
  function ownerPeople(ctx, w) {
    var ws = wsOf(ctx);
    return Object.keys(AIAE.registry.people || {}).map(function (id) { return AIAE.registry.people[id]; }).filter(function (p) {
      return p.market === w.market || (p.roles && p.roles[ws.id]);
    });
  }
  function ownerValue(ctx, w) {
    if (w.ownerName) return w.ownerName;
    var p = w.ownerId && AIAE.person(w.ownerId);
    return p ? p.name : ((ctx.user || {}).name || '');
  }
  function ownerField(ctx, w) {
    var ui = AIAE.ui;
    var people = ownerPeople(ctx, w);
    return h`<div class="c-field"><label class="c-label" for="wz-system-owner">Project owner</label>
      <span class="c-input-wrap c-input-wrap--icon p-new-system-owner">${ui.icon('user')}<input class="c-input" id="wz-system-owner" name="systemOwner" type="text" list="wz-system-owner-list" value="${ownerValue(ctx, w)}" autocomplete="off" data-action="wz-owner" aria-describedby="wz-system-owner-help"><button type="button" class="p-new-system-owner__open" data-action="wz-owner-open" aria-label="Choose project owner" aria-haspopup="menu" aria-expanded="false" title="Choose from workspace people">${ui.icon('chevron-down', { size: 16 })}</button></span>
      <datalist id="wz-system-owner-list">${people.map(function (p) { return h`<option value="${p.name}">${p.roleLabel || p.title || ''}</option>`; })}</datalist>
      <span class="c-help" id="wz-system-owner-help">Type a name or choose a person from this workspace.</span>
    </div>`;
  }
  function flowOf(w, L) {
    var S = L.setup, fl = S.flowLabels;
    var srcs = S.sources.filter(function (s) { return w.setup.sources.indexOf(s.id) !== -1 && s.flow === 'capture'; });
    var chans = S.channels.filter(function (c) { return w.setup.channels.indexOf(c.id) !== -1 && c.tier !== 'future'; });
    var dest = S.handoff.filter(function (x) { return x.id === w.setup.handoff; })[0];
    var out = [];
    out.push({ id: 'capture', label: srcs.length === 1 ? srcs[0].label + ' sign-up' : fl.capture, detail: srcs.length ? srcs.map(function (s) { return s.system; }).join(' · ') : 'Choose your data sources' });
    out.push({ id: 'consent', label: fl.consent, detail: w.market === 'IN' ? 'Per channel, before every message' : 'Email only when OPT_IN is 1' });
    if (w.setup.scenarios.length) out.push({ id: 'routing', label: fl.routing, detail: U.plural(w.setup.scenarios.length, w.market === 'IN' ? 'workflow' : 'journey') + ': ' + w.setup.scenarios.slice(0, 2).join(', ') + (w.setup.scenarios.length > 2 ? '…' : '') });
    out.push({ id: 'nurture', label: chans.length ? chans.map(function (c) { return c.label; }).join(' + ') + ' lead management system' : fl.nurture, detail: chans.length ? chans.map(function (c) { return c.provider || c.label; }).join(' · ') : 'Choose your channels' });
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
    var unreadable = !/^(pdf|doc|docx|xls|xlsx|csv|txt|md|ppt|pptx|vtt)$/.test(ext) || file.size > 20 * 1024 * 1024 || !file.size;
    if (/^(txt|md|csv|vtt)$/.test(ext) && !unreadable && typeof FileReader !== 'undefined') {
      var fr = new FileReader();
      fr.onload = function () { done({ text: String(fr.result || '').slice(0, 20000), unreadable: false }); };
      fr.onerror = function () { done({ text: null, unreadable: true }); };
      try { fr.readAsText(file); } catch (e) { done({ text: null, unreadable: true }); }
    } else done({ text: null, unreadable: unreadable });
  }
  function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function uploadItem(itemId, file, sectionId) {
    mutate('Upload ' + file.name, function (w) { w.docs[itemId] = { status: 'uploading', name: file.name, bytes: file.size, progress: 40, section: sectionId || 'other' }; });
    readFile(file, function (res) {
      mutate('Add ' + file.name, function (w) {
        var d = w.docs[itemId];
        if (!d || d.name !== file.name) return;
        d.status = res.unreadable ? 'unreadable' : 'ready';
        d.text = res.text;
        d.unreadable = res.unreadable;
        d.error = !file.size ? 'Empty file' : file.size > 20 * 1024 * 1024 ? 'Exceeds 20 MB' : 'Unsupported or unreadable file';
      });
      if (AIAE.a11y) AIAE.a11y.announce(file.name + (res.unreadable ? ' could not be read' : ' added'));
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
    if (AIAE.preview) return;
    var key = t.getAttribute('data-setup');
    var sectionId = t.getAttribute('data-section') || 'other';
    files.forEach(function (f) { if (key) uploadSetup(key, f); else uploadItem(U.uid('upload'), f, sectionId); });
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
    var saved = w.savedAt ? 'Draft saved' : 'Autosave on';
    var primary;
    if (cur === 'repository') {
      var status = ctx.sim === 'error' ? 'error' : w.repo.status;
      var busy = status === 'checking' || status === 'authorizing' || status === 'connected';
      primary = h`${ui.button({ label: 'Connect later', variant: 'tertiary', action: 'wz-finish', data: { later: '1' }, disabled: busy })}
        ${ui.button({ label: 'Continue', variant: 'primary', iconRight: 'arrow-right', action: 'wz-finish', disabled: !w.repo.authorized || busy || status === 'error', disabledReason: status === 'error' ? 'Resolve the sample access error, or connect later.' : 'Connect GitHub with a personal access token, or connect later.', loading: status === 'checking' || status === 'connected', loadingLabel: 'Connecting sample' })}`;
    }
    else primary = ui.button({ label: 'Continue', variant: 'primary', iconRight: 'arrow-right', action: 'wz-next', data: { step: cur }, disabled: cur === 'people' && ctx.sim === 'empty', disabledReason: 'Return to saved reviewers to continue.' });
    return h`<div class="p-new-system-foot" role="region" aria-label="Wizard actions">
      <div class="p-new-system-foot__inner">
        ${back}
        <span class="p-new-system-saved" aria-live="polite">${ui.icon('check-circle', { size: 14 })}<span>${saved}</span></span>
        <span class="p-new-system-foot__end">${primary || ''}</span>
      </div>
    </div>`;
  }
  function frame(ctx, w, cur, main, rail) {
    return h`<div class="p-new-system p-new-system--${cur}${cur === 'start' || cur === 'people' ? ' p-new-system--compact' : ''}">
      ${stepper(ctx, cur, w)}
      <div class="p-new-system-grid">
        <div class="p-new-system-main${cur === 'start' || cur === 'people' || cur === 'repository' ? ' p-new-system-formcard' : ''}">${main}</div>
        ${rail ? h`<aside class="p-new-system-rail" aria-label="Summary">${rail}</aside>` : ''}
      </div>
      ${footer(ctx, w, cur)}
    </div>`;
  }
  function section(o) {
    return h`<section class="${'p-new-system-card' + (o.className ? ' ' + o.className : '')}"${raw(o.tour ? ' data-tour="' + U.esc(o.tour) + '"' : '')} aria-labelledby="${o.id}-h">
      <header class="p-new-system-card__head"${raw(o.id === 'wz-people' || o.id === 'wz-repo' ? ' data-tour="setup-page-intro"' : '')}><div><h2 class="p-new-system-card__title" id="${o.id}-h">${o.title}</h2>${o.sub ? h`<p class="p-new-system-card__sub">${o.sub}</p>` : ''}</div>${o.actions || ''}</header>
      ${o.body}
    </section>`;
  }
  function simState(ctx, cur) {
    var ui = AIAE.ui;
    if (ctx.sim === 'loading') return h`<div class="p-new-system">${stepper(ctx, cur, null)}<div class="p-new-system-grid"><div class="p-new-system-main">${cur === 'start' ? h`<p role="status">Loading project inputs — simulated state</p>` : cur === 'people' ? h`<p role="status">Loading reviewers — simulated state</p>` : cur === 'repository' ? h`<p role="status">Loading repository settings — simulated state</p>` : ''}${ui.skeleton({ kind: 'card', count: 2 })}${ui.skeleton({ kind: 'text', count: 5 })}</div><aside class="p-new-system-rail">${ui.skeleton({ kind: 'text', count: 4 })}</aside></div></div>`;
    if (ctx.sim === 'error' && cur !== 'repository') return h`<div class="p-new-system">${stepper(ctx, cur, null)}${ui.errorState(cur === 'start' ? { title: 'Draft loading error — simulated state', body: 'This state does not change your saved draft. Try again to reopen project inputs.', retryAction: 'wz-retry' } : cur === 'people' ? { title: 'Reviewer loading error — simulated state', body: 'This state does not change saved assignments. Try again to reopen reviewers and contacts.', retryAction: 'wz-retry' } : { title: 'Your draft didn\'t load', body: 'AIAE could not open this step. Your draft is saved in this browser. Try again.', retryAction: 'wz-retry' })}</div>`;
    return null;
  }

  /* ------------------------------------------------------------------ step 1: start */
  function docRow(w, id) {
    var ui = AIAE.ui, d = w.docs[id], acts = [];
    var file = { id: id, name: d.name || 'Saved note', bytes: d.bytes, progress: d.progress };
    if (d.status === 'described') {
      file.description = d.text;
      file.icon = 'file-text';
    } else {
      file.detail = d.status === 'ready' ? (d.docId ? 'Sample' : 'Added') : d.status === 'unreadable' ? (d.error || 'Could not read this file') : 'Loading';
    }
    if (d.status === 'ready' && d.text) acts.push(ui.iconButton({ label: 'Preview ' + d.name, icon: 'eye', size: 'sm', action: 'wz-preview', data: { item: id } }));
    if (d.status === 'ready' && d.docId) acts.push(ui.iconButton({ label: 'Preview ' + d.name, icon: 'eye', size: 'sm', action: 'open-cite', data: { doc: d.docId } }));
    acts.push(ui.iconButton({ label: 'Remove ' + (d.name || 'note'), icon: 'trash', size: 'sm', action: 'wz-clear', data: { item: id } }));
    return h`<li class="p-new-system-docrow" data-state="${d.status}">${ui.fileRow({ file: file, status: d.status, actions: acts })}</li>`;
  }
  function documentSectionView(w, def, ids) {
    var sectionIds = ids.filter(function (id) { return documentSection(w, id) === def.id; });
    var inputId = 'wz-documents-' + def.id;
    return h`<section class="p-new-system-docsection" data-document-section="${def.id}" aria-labelledby="${inputId}-h">
      <header class="p-new-system-docsection__head">
        <span class="p-new-system-docsection__icon" aria-hidden="true">${AIAE.ui.icon(def.icon, { size: 16 })}</span>
        <h3 id="${inputId}-h">${def.label}</h3>
        ${sectionIds.length ? h`<span class="p-new-system-docsection__count">${sectionIds.length}</span>` : ''}
        ${fileInput(inputId, 'multiple data-section="' + def.id + '" aria-label="Upload documents for ' + def.label + '" accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md,.ppt,.pptx,.vtt"')}
        ${uploadLabel(inputId, 'Upload documents', { variant: 'tertiary' })}
      </header>
      ${sectionIds.length ? h`<ul class="p-new-system-docs p-new-system-docs--compact">${sectionIds.map(function (id) { return docRow(w, id); })}</ul>` : h`<p class="p-new-system-docsection__empty">No files</p>`}
    </section>`;
  }
  function viewStart(ctx) {
    var sim = simState(ctx, 'start'); if (sim) return sim;
    var w = ensure(ctx), ui = AIAE.ui, L = lib(w.market);
    var empty = ctx.sim === 'empty';
    var ids = empty ? [] : documentIds(w);
    var errDocs = w.tried.start && !hasInput(w) && !empty;
    var name = nameOf(w, L);
    var basics = h`<section class="p-new-system-basics" data-tour="setup-page-intro" aria-label="Project details">
      <div class="p-new-system-row2">
        ${ui.input({ name: 'name', label: 'Project name', value: name, action: 'wz-name', placeholder: 'Project name' })}
        ${ownerField(ctx, w)}
      </div>
      ${ui.input({ name: 'description', label: h`Description <span aria-hidden="true">*</span>`, optional: true, value: w.description || '', action: 'wz-desc', placeholder: 'Purpose of this project' })}
    </section>`;
    var checklist = section({ id: 'wz-docs', tour: 'start-checklist', title: 'Documents', className: 'p-new-system-card--checklist',
      sub: 'Add permitted requirements, workflows, approved test data, rules or supplied API contracts. Start with what you have; unresolved required inputs hold the affected work.',
      actions: ui.button({ label: 'Use samples', variant: 'tertiary', size: 'sm', icon: 'flask', action: 'wz-samples' }),
      body: h`${errDocs ? ui.banner({ tone: 'info', title: 'Upload a document to continue' }) : ''}
        ${ids.length ? h`<p class="p-new-system-filehint">${U.plural(ids.length, 'item')} added</p>` : ''}
        <div class="p-new-system-docsections">${INPUT_SECTIONS.map(function (def) { return documentSectionView(w, def, ids); })}</div>
        <p class="p-new-system-filehint">PDF, Word, Excel, PowerPoint, CSV or text &middot; 20 MB per file. Files stay in this browser. Text files can be previewed; other formats are listed without content extraction.</p>` });
    return frame(ctx, w, 'start', h`${basics}${checklist}`, '');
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
      scenarios: 'Describe your workflow, or leave it for the context conversation',
      products: 'For example: term life first, health later',
      handoff: 'For example: Salesforce for sales, call-centre queue for call-backs',
      goal: 'For example: confirm a suitable call-back response target'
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
      question({ n: 3, title: 'What workflow do you need?', help: 'Optional', body: '', notSure: notSure(ww, 'scenarios'), addDoc: addDoc(ww, 'scenarios', 'Upload workflow'), text: freeText(ww, 'scenarios', ph.scenarios) }),
      question({ n: 4, title: 'Which products are in scope?', help: 'Messages follow approved product details only.', body: chip('products', S.products, s.products), notSure: notSure(ww, 'products'), addDoc: addDoc(ww, 'products'), text: freeText(ww, 'products', ph.products) }),
      question({ n: 5, title: 'Where do ready leads go?', help: 'The handoff destination receives a summary for each ready lead.', body: chip('handoff', S.handoff.map(function (x) { return { value: x.id, label: x.label }; }), s.handoff ? [s.handoff] : [], false), notSure: notSure(ww, 'handoff'), addDoc: addDoc(ww, 'handoff'), text: freeText(ww, 'handoff', ph.handoff) }),
      question({ n: 6, title: 'What is the main goal, and how will you measure it?', help: 'AIAE turns the goal into success measures and monitoring.', body: h`${chip('goal', S.goals, s.goal ? [s.goal] : [], false)}<p class="p-new-system-q__sub">Measures</p>${chip('kpis', S.kpis, s.kpis)}`, notSure: notSure(ww, 'goal'), addDoc: addDoc(ww, 'goal'), text: freeText(ww, 'goal', ph.goal) })
    ];
    var main = section({ id: 'wz-setup', tour: 'setup-questions', title: 'Your lead management system setup', sub: 'Quick answers that follow the discovery questionnaire. For each question, pick chips, type your own answer, or add a document. Answer what you know.', body: h`<div class="p-new-system-qs">${qs}</div>` });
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
    var w = ctx.sim === 'empty' ? (wiz(ctx) || blankWizard(ctx)) : ensure(ctx), ui = AIAE.ui;
    var main = section({ id: 'wz-people', tour: 'approvers', title: 'Approvers', sub: 'One default approver covers every stage. Stage assignments are optional and apply only to that stage.', body: h`${ui.approvalConfiguration(ctx, w, true)}<p class="p-new-system-note">${ui.icon('shield-check', { size: 14 })}<span>Assigning an approver does not approve any work. Review checks and version-specific decisions still apply.</span></p>` });
    return frame(ctx, w, 'people', main, '');
  }

  /* ------------------------------------------------------------------ step 4: repository */
  function viewRepository(ctx) {
    var sim = simState(ctx, 'repository'); if (sim) return sim;
    var w = ensure(ctx), ui = AIAE.ui, rd = repoDefaults(ctx, w), r = w.repo;
    var status = ctx.sim === 'error' ? 'error' : r.status;
    var authorized = r.authorized && status !== 'error';
    var chip = status === 'error' ? ui.statusChip({ label: 'Simulated access error', tone: 'danger', icon: 'alert-circle' })
      : status === 'checking' || status === 'authorizing' ? ui.statusChip({ label: 'Connecting sample', tone: 'ai', spin: true })
      : ui.statusChip({ label: authorized ? 'Demo connection ready' : 'Not connected', tone: authorized ? 'success' : 'neutral' });
    var repoUrl = 'https://github.com/' + rd.org + '/' + (r.repoName || rd.newRepo);
    var auth = authorized
      ? h`<div class="p-new-system-pat-ready">${ui.icon('check-circle', { size: 18 })}<div><strong>GitHub connection ready</strong><p>Personal Access Token supplied for this demo. Continue to the next step.</p></div></div>`
      : h`<form class="p-new-system-pat" data-form="wz-pat-connect" novalidate>
          <div class="p-new-system-pat__heading"><label class="c-label" for="wz-github-pat">Personal access token (PAT)</label><button type="button" class="c-link-btn" data-action="wz-pat-demo"${raw(status === 'authorizing' || status === 'error' ? ' disabled' : '')}>Use demo token</button></div>
          <div class="p-new-system-pat__row"><div class="p-new-system-pat__field"><input class="c-input" id="wz-github-pat" name="pat" type="password" autocomplete="off" spellcheck="false" placeholder="Enter your GitHub personal access token" required aria-invalid="${String(!!patError)}" aria-describedby="wz-pat-help${patError ? ' wz-pat-error' : ''}"${raw(status === 'authorizing' || status === 'error' ? ' disabled' : '')}><button type="button" class="p-new-system-pat__toggle" data-action="wz-pat-toggle" aria-controls="wz-github-pat" aria-label="Show token" aria-pressed="false"${raw(status === 'authorizing' || status === 'error' ? ' disabled' : '')}>Show</button></div>${ui.button({label:'Connect GitHub',type:'submit',variant:'primary',icon:'key',loading:status==='authorizing',loadingLabel:'Connecting sample',disabled:status==='error'})}</div>
          ${patError ? h`<p class="p-new-system-pat__error" id="wz-pat-error" role="alert">${patError}</p>` : ''}
          <p class="p-new-system-pat__help" id="wz-pat-help">Demo connection; no GitHub request is made. The token is not saved.</p>
        </form>`;
    var form = h`<div class="p-new-system-repoform">
      <div class="p-new-system-row2">
        ${ui.input({ name: 'org', label: 'GitHub organization or owner', value: rd.org, readonly: true })}
        ${ui.select({ name: 'repo', label: 'Repository', value: r.repoName || rd.newRepo, options: [{ value: r.repoName || rd.newRepo, label: r.repoName || rd.newRepo }], action: 'wz-repo', disabled: !authorized, help: 'Dedicated repository for this project.' })}
      </div>
      <div class="p-new-system-row2">
        ${ui.input({ name: 'url', label: 'GitHub repository URL', value: repoUrl, readonly: true })}
        ${ui.input({ name: 'branch', label: 'Default branch', value: r.branch || 'main', readonly: true })}
      </div>
      <p class="p-new-system-branchnote">${ui.icon('git-branch', { size: 14 })}<span>Working branch: <span class="p-new-system-mono">aiae/${rd.slug}</span>. Changes go through pull-request review, with no direct writes to main.</span></p>
    </div>`;
    var permissions = h`<div class="p-new-system-perms"><h3 class="p-new-system-railcard__title">Proposed permissions</h3><ul><li>Read code</li><li>Create branches under aiae/*</li><li>Open pull requests for human review</li><li>Read build and test results</li></ul></div>`;
    var error = status === 'error' ? ui.banner({ tone: 'danger', title: 'Repository access error — simulated state', body: 'Saved repository settings are unchanged. Try again or connect later.', actions: [ui.button({ label: 'Try again', size: 'sm', variant: 'secondary', action: 'wz-retry' }), ui.button({ label: 'Access guidance', size: 'sm', variant: 'secondary', icon: 'info', action: 'wz-request-access' })] }) : '';
    var provider = h`<div class="p-new-system-repoprovider">${ui.icon('git-branch')}<div><strong>GitHub</strong><span>Personal Access Token</span></div></div>`;
    var main = section({ id: 'wz-repo', tour: 'repo-card', title: 'Connect your code repository', actions: chip,
      sub: 'The repository holds this project\'s code. AIAE prepares changes on a separate branch for human review.',
      body: h`<div class="p-new-system-conn">${provider}</div>${auth}${form}${error}${permissions}` });
    var docs = documentIds(w).filter(function (id) { return w.docs[id].status === 'ready'; }).length;
    var rail = h`<section class="p-new-system-railcard"><h2 class="p-new-system-railcard__title">What happens next</h2>
      ${ui.timeline([
        { label: 'Conversation', detail: 'Confirm the starting details and resolve questions.', status: 'current' },
        { label: 'Review documents', detail: 'Review available documents and confirm what can be used.' },
        { label: 'Review the context package', detail: 'The assigned reviewer confirms the context and unresolved inputs before the next stage.' },
        { label: 'Verify the repository baseline', detail: 'Assigned reviewers verify the repository, base version and permitted changes. Requirements remain locked until the required baseline review passes.' }
      ])}</section>
      <section class="p-new-system-railcard"><h2 class="p-new-system-railcard__title">Your project</h2>
        ${ui.dl([{ label: 'Name', value: nameOf(w, lib(w.market)) }, { label: 'Project owner', value: ownerValue(ctx, w) || 'Not assigned' }, { label: 'Documents', value: String(docs) }], { stacked: true })}
      </section>`;
    return frame(ctx, w, 'repository', main, rail);
  }

  /* ------------------------------------------------------------------ validation & finish */
  function validate(w, step) {
    if (step === 'start') return hasInput(w) && !pendingFiles(w) && !!String(nameOf(w, lib(w.market))).trim();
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
    documentIds(w).forEach(function (id) {
      var d = w.docs[id];
      if (d.status === 'ready' || d.status === 'unreadable') docs.push({ itemId: id, section: documentSection(w, id), docId: d.docId || null, name: d.name, bytes: d.bytes, text: d.text || null, unreadable: d.status === 'unreadable' });
      else if (d.status === 'described') docs.push({ itemId: id, label: d.label || 'Saved note', described: d.text });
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
      ownerId: w.ownerId || null, ownerName: ownerValue(ctx, w),
      journeys: w.setup.scenarios.slice(), workflows: [],
      products: w.setup.products.slice(), goal: w.setup.goal || (tpl && tpl.goal) || '',
      leadSources: S.sources.filter(function (x) { return w.setup.sources.indexOf(x.id) !== -1; }).map(function (x) { return { id: x.id, label: x.label, system: x.system }; }),
      channels: chans, approvers: U.clone(w.approvers), defaultApproverId: w.defaultApproverId, stageApprovers: U.clone(w.stageApprovers || {}),
      repo: { provider: 'github', authMethod: 'pat', org: rd.org, project: '', name: w.repo.repoName || rd.newRepo, url: 'https://github.com/' + rd.org + '/' + (w.repo.repoName || rd.newRepo), defaultBranch: w.repo.branch || 'main', workBranch: 'aiae/' + rd.slug },
      intake: { docs: docs, setup: U.clone(w.setup) }
    };
    if (w.description) overrides.description = w.description;
    if (hero && seed && seed.workflows) {
      var picked = overrides.journeys;
      overrides.workflows = seed.workflows.filter(function (f) { return picked.indexOf(f.label) !== -1; });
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
      AIAE.model.audit(s, Date.now(), { type: 'human', id: st.session.userId }, later ? 'skipped sample repository' : 'simulated repository connection', null, later ? 'Repository connection left for later.' : 'Demo GitHub PAT connection: ' + s.repo.org + '/' + s.repo.name + '. No GitHub request was made.');
      st.session.wizard = null;
      st.session.flash = later
        ? { tone: 'success', title: 'Project created', text: 'Review the starting information and clarify missing inputs. Connect the repository from project settings; required baseline review remains pending.' }
        : { tone: 'success', title: 'Project created', text: 'Review the starting information and clarify missing inputs. The repository connection is simulated; required baseline review remains pending.' };
    });
    AIAE.nav.go('context', { sys: sys.id, view: 'conversation' });
  }

  /* ------------------------------------------------------------------ page */
  AIAE.page('new-system', {
    requiresSystem: false, layout: 'form', tabs: false,
    title: function () { return 'New project'; },
    subtitle: function (ctx, view) {
      return ({
        start: 'Name your project and add the inputs you have.',
        people: '',
        repository: ''
      })[view] || '';
    },
    eyebrow: function () { return ''; },
    defaultView: function () { return 'start'; },
    views: {
      start: { label: 'What do you have?', render: viewStart, layout: 'form' },
      people: { label: 'People and approvals', render: viewPeople, layout: 'form' },
      repository: { label: 'Code repository', render: viewRepository, layout: 'form' }
    },
    actions: {
      'wz-noop': function () {},
      'wz-pick': function (ctx, el) { var inp = document.getElementById(el.dataset.input); if (inp) inp.click(); },
      'wz-retry': function () { patError = ''; AIAE.nav.setView('', { sim: null }); },
      'wz-go': function (ctx, el) { go(el.dataset.step); },
      'wz-next': function (ctx, el) {
        if (ctx.view === 'people' && ctx.sim === 'empty') return;
        var w = wiz(ctx); if (!w) return;
        var step = el.dataset.step;
        if (!validate(w, step)) {
          mutate('Check step', function (x) { x.tried[step] = true; });
          AIAE.ui.toast({ tone: 'info', text: !String(nameOf(w, lib(w.market))).trim() ? (step === 'start' ? 'Enter a project name.' : 'Enter a system name.') : pendingFiles(w) ? 'Wait for your files to finish loading.' : 'Upload a document to continue.' });
          return;
        }
        var idx = STEPS.map(function (s) { return s.key; }).indexOf(step);
        mutate('Continue', function (x) { x.reached = Math.max(x.reached || 0, idx + 1); });
        go(STEPS[idx + 1].key);
      },
      'wz-save': function () { mutate('Save draft', function () {}); AIAE.ui.toast({ tone: 'success', title: 'Draft saved', text: 'It stays in this browser until you finish or reset the demo.' }); },
      'wz-type': function (ctx, el) { mutate('Choose type', function (w) { w.type = el.dataset.type; }); },
      'wz-desc': function (ctx, el) { var v = String(el.value || '').trim(); mutate('Description', function (w) { w.description = v; }); },
      'wz-owner': function (ctx, el) {
        var v = String(el.value || '').trim();
        mutate('System owner', function (w) {
          var match = ownerPeople(ctx, w).filter(function (p) { return p.name.toLowerCase() === v.toLowerCase(); })[0];
          w.ownerId = match ? match.id : null;
          w.ownerName = v;
        });
      },
      'wz-owner-open': function (ctx, el) {
        var w = wiz(ctx); if (!w) return;
        var current = w.ownerId;
        AIAE.ui.popover(el, AIAE.ui.menu(ownerPeople(ctx, w).map(function (p) {
          return { label: p.name, meta: p.roleLabel || p.title || '', active: p.id === current, action: 'wz-owner-pick', data: { owner: p.id } };
        }), { label: 'Choose project owner' }), { label: 'Choose project owner', placement: 'bottom-end', pad: false, focusFirst: true });
      },
      'wz-owner-pick': function (ctx, el) {
        var id = el.dataset.owner, p = AIAE.person(id); if (!p) return;
        mutate('System owner', function (w) { w.ownerId = p.id; w.ownerName = p.name; });
      },
      'wz-text': function (ctx, el) { var v = String(el.value || ''); var k = el.dataset.key; mutate('Answer ' + k, function (w) { w.setup.text = w.setup.text || {}; w.setup.text[k] = v; if (v.trim()) w.setup.notSure[k] = false; }); },
      'wz-name': function (ctx, el) { var v = String(el.value || '').trim(); mutate('Name', function (w) { w.name = v; w.nameEdited = !!v; }); },
      'wz-samples': function (ctx) {
        mutate('Use sample documents', function (w) {
          var L = lib(w.market);
          Object.keys(L.sampleDocs).forEach(function (key) {
            var docId = L.sampleDocs[key];
            if (Object.keys(w.docs).some(function (id) { return w.docs[id].docId === docId; })) return;
            var d = AIAE.document(docId);
            if (d) w.docs[U.uid('sample')] = { status: 'ready', docId: docId, name: d.name, bytes: d.bytes, section: sectionForItem(key) };
          });
        });
        if (AIAE.a11y) AIAE.a11y.announce('Sample documents added');
      },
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
      'wz-approval-config': function (ctx, el) {
        if (ctx.sim === 'empty') return;
        var form = el.closest('.c-approval-config'), data = {};
        form.querySelectorAll('select[name]').forEach(function (input) { data[input.name] = input.value; });
        var error;
        mutate('Configure stage approvers', function (w) { error = AIAE.model.saveApprovalConfiguration(w, data); });
        if (error) ctx.ui.toast({ tone: 'warning', text: error });
      },
      'wz-pat-demo': function () { var input = document.getElementById('wz-github-pat'); if (input && !input.disabled) { input.value = 'demo-pat-not-a-real-token'; input.focus(); } },
      'wz-pat-toggle': function (ctx, el) { var input = document.getElementById('wz-github-pat'); if (!input) return; var show = input.type === 'password'; input.type = show ? 'text' : 'password'; el.textContent = show ? 'Hide' : 'Show'; el.setAttribute('aria-label', show ? 'Hide token' : 'Show token'); el.setAttribute('aria-pressed', String(show)); },
      'wz-repo': function (ctx, el) { var v = el.value; mutate('Repository', function (w) { w.repo.repoName = v; }); },
      'wz-request-access': function () { AIAE.ui.modal.open({ title: 'GitHub repository access', size: 'sm', body: h`<p>Contact your GitHub organization or repository owner for access and an approved Personal Access Token. AIAE does not grant repository membership. Use the demo token to explore this prototype, or connect later from project settings.</p>`, primary: 'Close' }); },
      'wz-finish': function (ctx, el) {
        var w = wiz(ctx); if (!w) return;
        if (['authorizing', 'checking', 'connected'].indexOf(w.repo.status) !== -1) return;
        if (AIAE.preview) {
          var skip = !!(el && el.dataset && el.dataset.later);
          if (!skip && (!w.repo.authorized || w.repo.status === 'error' || ctx.sim === 'error')) return;
          var token = document.getElementById('wz-github-pat');
          if (token) token.value = '';
          patError = '';
          var intro = (AIAE.registry.tourSteps || []).findIndex(function (step) { return step.id === 'T77I'; });
          if (intro >= 0 && AIAE.tour && AIAE.tour.activeStep && AIAE.tour.activeStep()) {
            AIAE.tour.goto(intro);
          } else {
            var params = ctx.params || {}, sample = w.market === 'IN' ? 'in-lead-nurturing' : 'jp-newsletter';
            var selected = ctx.sys && ctx.sys.id || params.tsys || params.sys || sample;
            var project = AIAE.store.sys(selected);
            if (project && project.market !== w.market) selected = sample;
            ctx.nav.go('context', {sys:selected,ws:w.workspaceId,view:'conversation',at:'setup.created',preview:'1',freeze:'1',tour:null,tourId:null,tsys:null,sim:null,step:null});
          }
          return;
        }
        if (!validate(w, 'start')) { go('start'); mutate('Check step', function (x) { x.tried.start = true; }); return; }
        if (el.dataset.later) { finish(ctx, true); return; }
        if (!w.repo.authorized || w.repo.status === 'error' || ctx.sim === 'error') return;
        mutate('Check access', function (x) { x.repo.status = 'checking'; });
        later(function () { mutate('Connected', function (x) { x.repo.status = 'connected'; }); later(function () { finish(AIAE.ctx(), false); }, 500); }, 1200);
      }
    },
    forms: {
      'wz-pat-connect': function (ctx, form, data) {
        var supplied = !!String(data.pat || '').trim();
        delete data.pat;
        var input = form.querySelector('[name="pat"]');
        if (input) input.value = '';
        var w = wiz(ctx);
        if (!w || ctx.sim === 'error' || w.repo.status === 'authorizing' || w.repo.authorized) return;
        if (!supplied) { patError = 'Enter a personal access token or use the demo token.'; ctx.rerender(); var field = document.getElementById('wz-github-pat'); if (field) field.focus(); return; }
        patError = '';
        mutate('Start GitHub demo connection', function (draft) { draft.repo.provider = 'github'; draft.repo.authMethod = 'pat'; draft.repo.status = 'authorizing'; draft.repo.authorized = false; });
        later(function () { mutate('GitHub demo connection ready', function (draft) { draft.repo.status = 'idle'; draft.repo.authorized = true; }); }, 600);
      }
    },
    onLeave: function () { timers.forEach(clearTimeout); patError = ''; }
  });
})();
