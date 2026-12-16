/* AIAE Lead Management — pages/new-system.js. Owner: package B2.
 * Preparation screen followed by the 3-step create wizard: inputs · approvers · repository (?step=).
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
    { id: 'capture', icon: 'plus', label: 'New lead capture & lead management', desc: { JP: 'Capture new sign-ups and manage them by email.', IN: 'Capture web and campaign leads and manage them by journey.' }, journeys: { JP: ['Email newsletter subscriber'], IN: ['Young professional', 'Life event'] } },
    { id: 'dormant', icon: 'refresh', label: 'Re-engage dormant leads', desc: { JP: 'Slow, respectful revival for leads that went quiet.', IN: 'Recheck consent, then revive quiet and senior leads.' }, journeys: { JP: ['Dormant revival'], IN: ['Senior customer', 'Dormant revival'] } },
    { id: 'fasttrack', icon: 'phone', label: 'Consultation & web-to-call fast-track', desc: { JP: 'Move consultation requests to advisors quickly.', IN: 'Move call-back and face-to-face requests to sales.' }, journeys: { JP: ['Consultation request'], IN: ['Web-to-call', 'Face-to-face consultation'] } },
    { id: 'seminar', icon: 'calendar', label: 'Seminar & event follow-up', desc: { JP: 'Follow up brochure requesters and seminar applicants.', IN: 'Follow up event and seminar sign-ups.' }, journeys: { JP: ['Brochure requester', 'Seminar applicant'], IN: ['Active buyer'] } },
    { id: 'subscriber', icon: 'mail', label: 'Newsletter & quote subscriber lead management', desc: { JP: 'Route newsletter and quote sign-ups into journeys.', IN: 'Manage newsletter and quote subscribers.' }, journeys: { JP: ['Email newsletter subscriber', 'Brochure requester', 'OLB applicant', 'Seminar applicant'], IN: ['Life event'] } }
  ];
  var APPROVAL_STAGES = [
    { key: 'context', label: 'Context', role: 'dataOwner', help: 'Context package and repository baseline.' },
    { key: 'requirements', label: 'Requirements', role: 'businessOwner', help: 'Business scope, feasibility and expected results.' },
    { key: 'data', label: 'Data Design', role: 'dataOwner', help: 'Mappings, data flows and the ER model.' },
    { key: 'design', label: 'Solution Design', role: 'designReviewers', help: 'System, infrastructure and AI architecture.' },
    { key: 'cases', label: 'Test Cases', role: 'qaLead', help: 'Requirement coverage, cases and expected results.' },
    { key: 'synthetic', label: 'Synthetic Data', role: 'qaLead', help: 'Generated test records, ER validation and dataset approval.' },
    { key: 'prototype', label: 'Interactive preview', role: 'businessOwner', help: 'Interactive screens and workflow review.' },
    { key: 'plan', label: 'Build Plan', role: 'designReviewers', help: 'Build tasks, dependencies and estimates.' },
    { key: 'test', label: 'Application Testing & Handover', role: 'qaLead', help: 'Regression, test evidence, the handover pack and Business UAT sheet.' }
  ];
  var INPUT_SECTIONS = [
    { id: 'requirements', label: 'Business requirements', icon: 'file-text', examples: 'BRD, project brief or completed market validation', description: 'Goals, problems to solve, what the system should cover, and agreed requirements. Examples: a BRD, project brief or completed market validation.' },
    { id: 'workflows', label: 'Customer journeys & messages', icon: 'route', examples: 'Process flows, follow-up journeys or approved messages', description: 'Steps from enquiry to sale, customer groups, follow-up timing and approved messages. Examples: journey maps, process diagrams or message templates.' },
    { id: 'data', label: 'Data & business rules', icon: 'database', examples: 'Data sources, lead assignment, consent or approval rules', description: 'Where lead information comes from, what each field means, and rules for assigning leads, contact permission and approvals. Examples: data-source lists, field descriptions or consent rules.' },
    { id: 'reports', label: 'Reports & supporting notes', icon: 'folder', examples: 'Performance reports, meeting notes or existing test cases', description: 'Current results, success measures, meeting decisions and examples of expected behaviour. Examples: performance reports, meeting notes or test cases.' },
    { id: 'other', label: 'Other documents', icon: 'file', examples: 'Additional reference material that does not fit another category', description: 'Add relevant reference documents here when none of the other categories fits. Explain their purpose in the description.' }
  ];
  var PREPARE = {
    deployment: [
      { label: 'Hosting and deployment', detail: 'Ask IT to arrange approved hosting with enough capacity to run the full Lead Management system. Name a MetLife owner to coordinate deployment and launch.' },
      { label: 'Deployment team access', detail: 'Make sure the delivery team can access the code repository, approved software and deployment tools, with permission to install and release the system.' },
      { label: 'Database and file storage', detail: 'Ask IT to set up a secure database for lead information and storage for files, with backups and permission for the system to save and update records.' },
      { label: 'Secure access for users and connected systems', detail: 'Arrange a secure web address and staff sign-in. Ask IT to connect the services the system uses and keep passwords and access details safe.' },
      { label: 'AI service access (MetIQ)', detail: 'Ask IT to connect the Lead Management system to MetIQ, the AI service. Confirm access is approved and the usage allowance supports the expected workload.' },
      { label: 'Lead source and advisor integrations', detail: 'Arrange connections to the tools that supply leads and receive advisor assignments. Use approved test records to check that leads reach advisors and their updates come back.' },
      { label: 'Messaging service accounts', detail: 'For each channel you plan to use, arrange an approved messaging account and sender. Make sure the system can send test messages to approved recipients and check delivery status.' }
    ],
    useful: [
      { label: 'Business requirements and workflows', detail: 'Goals, scope, journeys and expected results.' },
      { label: 'Permitted sources and field mappings', detail: 'Approved test data, source fields and their meanings.' },
      { label: 'Consent and business rules', detail: 'Consent by channel, contact limits and routing decisions.' },
      { label: 'Supplied API contracts', detail: 'Interfaces and data contracts where relevant.' }
    ],
    helpful: [
      { label: 'Meeting notes, call transcripts and chat exports' },
      { label: 'Approved message templates' },
      { label: 'KPIs and baseline' },
      { label: 'Existing test cases and expected outcomes' }
    ]
  };
  var timers = [];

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
  function defaultStageApprovers(ws) {
    var out = {}, defaults = ws.approverDefaults || {};
    APPROVAL_STAGES.forEach(function (stage) {
      var value = defaults[stage.role];
      out[stage.key] = Array.isArray(value) ? value[0] || '' : value || '';
    });
    return out;
  }
  function assignedStages(w) {
    var out = {};
    APPROVAL_STAGES.forEach(function (stage) { out[stage.key] = w.approvalMode === 'single' ? w.singleApprover : (w.stageApprovers || {})[stage.key]; });
    return out;
  }
  function reviewPeople(ctx, w) { return ownerPeople(ctx, w).filter(function (person) { var roles = AIAE.model.roleOf(person,w.workspaceId); return (!person.admin || wsOf(ctx).customMarket) && roles.some(function (role) { return role !== 'viewer'; }); }); }
  function blankWizard(ctx) {
    var ws = wsOf(ctx);
    var tpl = heroTemplate(marketOf(ctx));
    var owner = ctx.user || AIAE.person(ctx.session.userId) || {};
    return {
      market: marketOf(ctx), workspaceId: ws.id, type: 'capture', name: tpl ? tpl.name : '', description: '', nameEdited: !!tpl, template: null, docs: {},
      ownerId: owner.id || ctx.session.userId || null, ownerName: owner.name || '',
      setup: { sources: [], channels: [], scenarios: [], products: [], handoff: '', goal: '', kpis: [], notSure: {}, docs: {}, text: {} },
      approvers: U.clone(ws.approverDefaults || {}),
      approvalMode: ws.customMarket?'single':'stages', stageApprovers: defaultStageApprovers(ws), singleApprover: owner.id || '',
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
    if (tpl?.market !== marketOf(ctx)) tpl = null;
    if (w && (!tpl || w.template === tplId)) {
      if (!w.stageApprovers || APPROVAL_STAGES.some(function(stage){return !w.stageApprovers[stage.key];}) || w.repo.provider !== 'github') {
        AIAE.store.commit('Update setup draft', function () {
          if (!w.stageApprovers) { w.stageApprovers = defaultStageApprovers(wsOf(ctx)); w.approvalMode = 'stages'; w.singleApprover = ctx.session.userId; }
          var defaults=defaultStageApprovers(wsOf(ctx));APPROVAL_STAGES.forEach(function(stage){if(!w.stageApprovers[stage.key])w.stageApprovers[stage.key]=defaults[stage.key];});
          if (w.repo.provider !== 'github') w.repo = { provider: 'github', authMethod: 'pat', status: 'idle', authorized: false, repoName: w.repo.repoName || '', branch: 'main' };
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
    if (/^(brief|brd|regional-brd|validation-request)$/.test(itemId)) return 'requirements';
    if (/^(journeys|diagram|templates)$/.test(itemId)) return 'workflows';
    if (/^(sources|fields|samples|consent)$/.test(itemId)) return 'data';
    if (/^(notes|tests|kpis|validation-approach)$/.test(itemId)) return 'reports';
    return 'other';
  }
  function documentSection(w, itemId) { return (w.docs[itemId] && w.docs[itemId].section) || sectionForItem(itemId); }
  function pendingFiles(w) { return documentIds(w).some(function (id) { return ['uploading', 'checking'].indexOf(w.docs[id].status) !== -1; }); }
  function hasInput(w) { return documentIds(w).some(function (id) { return ['ready', 'described'].indexOf(w.docs[id].status) !== -1; }); }
  function typeDef(id) { return TYPES.filter(function (t) { return t.id === id; })[0] || null; }
  function suggestName(w, L) {
    var m = w.market === 'IN' ? 'India ' : '';
    var t = typeDef(w.type);
    if (!t) return '';
    if (w.market === 'JP' && t.id === 'subscriber') return 'Lead Management';
    var dest = (L.setup.handoff.filter(function (x) { return x.id === w.setup.handoff; })[0] || {}).id;
    var names = {
      capture: m + 'New Lead Capture & Lead Management', dormant: m + 'Dormant Lead Revival', fasttrack: m + 'Consultation Request Fast-Track',
      seminar: m + 'Seminar & Event Follow-up', subscriber: m + 'Newsletter Subscriber Lead Management'
    };
    var base = names[t.id];
    if (t.id !== 'fasttrack' && dest) base += w.market === 'IN' ? ' with Sales Handoff' : ' with Consultation Handoff';
    return base;
  }
  function nameOf(w, L) { return w.nameEdited ? w.name : (suggestName(w, L) || w.name); }
  function ownerPeople(ctx, w) {
    var ws = wsOf(ctx);
    var people = Object.values(AIAE.registry.people).filter(function (p) {
      return p.market === w.market || (p.roles && p.roles[ws.id]) || (ws.customMarket && p.id===ctx.user?.id && p.admin);
    });
    return people.concat(AIAE.workspaceAccess.localUsers(ctx.session).map(function (member) { return member.account.person; })
      .filter(function (person) { return person.workspaceId===ws.id; }));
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
      <span class="c-input-wrap c-input-wrap--icon p-new-system-owner">${ui.icon('user')}<input class="c-input" id="wz-system-owner" name="systemOwner" type="text" placeholder="Aiko Tanaka" list="wz-system-owner-list" value="${ownerValue(ctx, w)}" autocomplete="off" data-action="wz-owner" aria-describedby="wz-system-owner-help"><button type="button" class="p-new-system-owner__open" data-action="wz-owner-open" aria-label="Choose project owner" aria-haspopup="menu" aria-expanded="false" title="Choose from workspace people">${ui.icon('chevron-down', { size: 16 })}</button></span>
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
    out.push({ id: 'nurture', label: chans.length ? chans.map(function (c) { return c.label; }).join(' + ') + ' lead management' : fl.nurture, detail: chans.length ? chans.map(function (c) { return c.provider || c.label; }).join(' · ') : 'Choose your channels' });
    out.push({ id: 'priority', label: fl.priority, detail: 'Rule-based, explained for every change' });
    out.push({ id: 'handoff', label: fl.handoff, detail: dest ? dest.label : 'Choose where ready leads go' });
    return out;
  }
  function repoDefaults(ctx, w) {
    var ws = wsOf(ctx), rd = ws.repoDefaults || {};
    var tplDef = w.template ? AIAE.registry.templates[w.template] : null;
    var slug = tplDef && tplDef.hero ? tplDef.id : (String(nameOf(w, lib(w.market)) || 'system').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 36) || 'system');
    return { org: rd.org || (w.market === 'IN' ? 'pnbmetlife-aiae' : 'metlife-jp-aiae'), devops: rd.project || 'Lead Management', newRepo: 'aiae-' + slug, slug: slug };
  }

  /* ------------------------------------------------------------------ files */
  function readFile(file, done) {
    var ext = String(file.name).split('.').pop().toLowerCase();
    var unreadable = !/^(pdf|doc|docx|xls|xlsx|csv|txt|md|ppt|pptx|vtt)$/.test(ext) || file.size > 20 * 1024 * 1024 || !file.size;
    if (ext === 'docx' && !unreadable && window.JSZip) {
      file.arrayBuffer().then(function (buffer) {
        return window.JSZip.loadAsync(buffer).then(function (zip) {
          var part = zip.file('word/document.xml');
          if (!part || !part._data || part._data.uncompressedSize > 2 * 1024 * 1024) throw new Error('Document text exceeds 2 MB');
          return part.async('string');
        }).then(function (xml) {
          if (xml.length > 2 * 1024 * 1024) throw new Error('Document text exceeds 2 MB');
          var parsed = new DOMParser().parseFromString(xml, 'application/xml');
          if (parsed.querySelector('parsererror')) throw new Error('Invalid document');
          var text = Array.from(parsed.getElementsByTagNameNS('http://schemas.openxmlformats.org/wordprocessingml/2006/main', 'p')).map(function (p) {
            return Array.from(p.getElementsByTagNameNS('http://schemas.openxmlformats.org/wordprocessingml/2006/main', 't')).map(function (t) { return t.textContent; }).join('');
          }).join('\n\n');
          return crypto.subtle.digest('SHA-256', buffer).then(function (hash) {
            var digest = Array.from(new Uint8Array(hash)).map(function (n) { return n.toString(16).padStart(2, '0'); }).join('');
            var known = Object.values(AIAE.registry.documents).find(function (d) { return d.sha256 === digest; });
            done({ text: text.slice(0, 20000), docId: known ? known.id : null, unreadable: !text.trim() });
          });
        });
      }).catch(function () { done({ text: null, unreadable: true }); });
    } else if (/^(txt|md|csv|vtt)$/.test(ext) && !unreadable && typeof FileReader !== 'undefined') {
      var fr = new FileReader();
      fr.onload = function () { done({ text: String(fr.result || '').slice(0, 20000), unreadable: false }); };
      fr.onerror = function () { done({ text: null, unreadable: true }); };
      try { fr.readAsText(file); } catch (e) { done({ text: null, unreadable: true }); }
    } else done({ text: null, unreadable: unreadable, previewUnavailable: !unreadable });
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
        d.docId = res.docId || null;
        d.previewUnavailable = !!res.previewUnavailable;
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
        ${ui.button({ label: 'Continue', variant: 'primary', iconRight: 'arrow-right', action: 'wz-finish', disabled: !w.repo.authorized || busy || status === 'error', disabledReason: status === 'error' ? 'Resolve the sample access error, or connect later.' : 'Use the sample connection first, or connect later.', loading: status === 'checking' || status === 'connected', loadingLabel: 'Connecting sample' })}`;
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
    return h`<div class="p-new-system p-new-system--${cur}${!rail ? ' p-new-system--compact' : ''}">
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
      file.detail = d.status === 'ready' ? (d.docId ? AIAE.document(d.docId).original ? 'Supplied draft reference' : 'Working sample' : d.previewUnavailable ? 'File added · text preview unavailable' : 'Added') : d.status === 'unreadable' ? (d.error || 'Could not read this file') : 'Loading';
    }
    if (d.status === 'ready' && d.text && !d.docId) acts.push(ui.iconButton({ label: 'Preview ' + d.name, icon: 'eye', size: 'sm', action: 'wz-preview', data: { item: id } }));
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
        <h3 id="${inputId}-h">${def.label}<span class="p-new-system-docsection__info" tabindex="0" role="img" aria-label="${def.description}" title="${def.description}">${AIAE.ui.icon('info', { size: 16 })}</span></h3>
        ${sectionIds.length ? h`<span class="p-new-system-docsection__count">${sectionIds.length}</span>` : ''}
        ${fileInput(inputId, 'multiple data-section="' + def.id + '" aria-label="Upload documents for ' + def.label + '" accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md,.ppt,.pptx,.vtt"')}
        ${uploadLabel(inputId, 'Upload documents', { variant: 'tertiary' })}
      </header>
      ${sectionIds.length ? h`<ul class="p-new-system-docs p-new-system-docs--compact">${sectionIds.map(function (id) { return docRow(w, id); })}</ul>` : h`<p class="p-new-system-docsection__empty">No files — ${def.examples}.</p>`}
    </section>`;
  }
  function preparationList(items, icon) {
    return h`<ul class="p-new-system-prep-list">${items.map(function (item) {
      return h`<li>
        ${AIAE.ui.icon(icon, { size: 16 })}
        <div><strong>${item.label}</strong>${item.detail ? h`<p>${item.detail}</p>` : ''}</div>
      </li>`;
    })}</ul>`;
  }

  function viewPrepare(ctx) {
    var ui = ctx.ui;
    return h`<div class="p-new-system p-new-system--prepare" data-tour="prepare-checklist">
      ${section({
        id: 'wz-deployment',
        title: 'What you need to get the system running',
        sub: 'Work with your IT team to have these basics ready for deployment.',
        body: h`<div class="p-new-system-prep-grid">
          ${preparationList(PREPARE.deployment.slice(0, 4), 'check-circle')}
          ${preparationList(PREPARE.deployment.slice(4), 'check-circle')}
        </div>`
      })}
      ${section({
        id: 'wz-preparation-docs',
        title: 'What to bring to setup',
        sub: 'Bring the documents you already have. AIAE will ask about anything it needs to clarify.',
        body: h`<div class="p-new-system-prep-grid p-new-system-prep-docs">
          <div><h3>Most useful</h3>${preparationList(PREPARE.useful, 'file-text')}</div>
          <div><h3>Helpful if available</h3>${preparationList(PREPARE.helpful, 'file-text')}</div>
        </div>`
      })}
      <div class="p-new-system-foot" role="region" aria-label="Preparation actions">
        <div class="p-new-system-foot__inner">
          ${ui.button({ label: 'Back to My projects', variant: 'tertiary', icon: 'arrow-left', href: ctx.nav.href('systems') })}
          <span class="p-new-system-foot__end">${ui.button({ label: 'Acknowledge and continue', variant: 'primary', iconRight: 'arrow-right', action: 'wz-acknowledge' })}</span>
        </div>
      </div>
    </div>`;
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
        ${ui.input({ name: 'name', label: 'Project name', required: true, error: w.tried.start && !name.trim() ? 'Enter a project name.' : '', value: name, action: 'wz-name', placeholder: 'Lead Management' })}
        ${ownerField(ctx, w)}
      </div>
      ${ui.input({ name: 'description', label: 'Description', optional: true, value: w.description || '', action: 'wz-desc', placeholder: 'Follow up on consultation enquiries and pass ready leads to advisors.' })}
    </section>`;
    var checklist = section({ id: 'wz-docs', tour: 'start-checklist', title: 'Documents', className: 'p-new-system-card--checklist',
      sub: 'Add what you have. AIAE will read your documents and ask about anything missing or unclear. You don\'t need a file for every category.',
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
    return AIAE.ui.textarea({ name: 'wz-text-' + key, label: 'Type your answer', optional: true, rows: 2, value: txt, action: 'wz-text', data: { key: key }, placeholder: placeholder, className: 'p-new-system-q__text' });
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
      scenarios: 'Capture an enquiry, confirm contact permission, send follow-ups, then assign an advisor.',
      products: 'For example: term life first, health later',
      handoff: 'For example: Salesforce for sales, call-centre queue for call-backs',
      goal: 'For example: contact 90% of callback requests within one working day'
    } : {
      sources: 'Newsletter sign-up forms, consultation requests and seminar registrations',
      channels: 'Email follow-ups through Adobe Campaign',
      scenarios: 'Capture an enquiry, check contact permission, send follow-ups, then assign an advisor.',
      products: 'Life insurance consultation requests',
      handoff: 'Salesforce advisor queue for consultation requests',
      goal: 'Contact 90% of consultation requests within one working day'
    };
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
    var main = section({ id: 'wz-setup', tour: 'setup-questions', title: 'Your lead management setup', sub: 'Quick answers that follow the discovery questionnaire. For each question, pick chips, type your own answer, or add a document. Answer what you know.', body: h`<div class="p-new-system-qs">${qs}</div>` });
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
    var w = ensure(ctx), ui = AIAE.ui, people = reviewPeople(ctx, w), empty = ctx.sim === 'empty';
    function picker(name, label, value, data) {
      return ui.select({ name: name, label: label, hideLabel: name !== 'singleApprover', value: empty ? '' : value, placeholder: 'Choose an approver',
        options: people.map(function (person) { return { value: person.id, label: person.name }; }),
        action: 'wz-stage-approver', data: data, disabled: empty, required: true,
        error: !empty && w.tried.people && !value ? 'Choose an approver.' : '' });
    }
    var single = w.approvalMode === 'single';
    var choices = single
      ? h`<div class="p-new-system-single-approver">${picker('singleApprover', 'Approver for all stages', w.singleApprover, { stage: 'all' })}
          <p class="c-help">This person handles every required stage review. Each decision is recorded separately.</p></div>`
      : h`<ul class="p-new-system-stage-approvers">${APPROVAL_STAGES.map(function (stage, i) {
          return h`<li><span class="p-new-system-stage-approvers__number" aria-hidden="true">${i + 1}</span>
            <div><strong>${stage.label}</strong><p>${stage.help}</p></div>
            ${picker('approver-' + stage.key, stage.label + ' approver', (w.stageApprovers || {})[stage.key], { stage: stage.key })}</li>`;
        })}</ul>`;
    var main = section({ id: 'wz-people', tour: 'approvers', title: 'Who reviews the work?',
      sub: 'Use a different person for each stage, reuse the same person, or assign one approver to every stage.',
      actions: ui.button({ label: 'Reset defaults', variant: 'tertiary', size: 'sm', icon: 'undo', action: 'wz-approvers-reset', disabled: empty }),
      body: h`${empty ? h`<p class="p-new-system-note" role="status">Unassigned reviewers — simulated state. Saved assignments are unchanged.</p>${ui.button({ label: 'Return to saved reviewers', variant: 'secondary', action: 'wz-retry' })}` : ''}
        <div class="p-new-system-approval-mode">${ui.segmented({ name: 'approval-mode', label: 'Approver assignment', active: single ? 'single' : 'stages', action: 'wz-approval-mode',
          items: [{ key: 'stages', label: 'Assign by stage', disabled: empty }, { key: 'single', label: 'One approver for all', disabled: empty }] })}</div>
        ${choices}
        ${w.tried.people && !validate(w, 'people') ? h`<p class="c-field-error" role="alert">Choose an approver for every stage to continue.</p>` : ''}
        <p class="p-new-system-note">${ui.icon('info', { size: 14 })}<span>Build and CI checks run automatically. Assignment does not approve any work or bypass its required checks.</span></p>` });
    return frame(ctx, w, 'people', main, '');
  }

  /* ------------------------------------------------------------------ step 4: repository */
  function viewRepository(ctx) {
    var sim = simState(ctx, 'repository'); if (sim) return sim;
    var w = ensure(ctx), ui = AIAE.ui, rd = repoDefaults(ctx, w), r = w.repo;
    var status = ctx.sim === 'error' ? 'error' : r.status;
    var authorized = r.authorized && status !== 'error';
    var chip = status === 'error' ? ui.statusChip({ label: 'Simulated access error', tone: 'danger', icon: 'alert-circle' })
      : status === 'checking' ? ui.statusChip({ label: 'Connecting sample', tone: 'ai', spin: true })
      : ui.statusChip({ label: authorized ? 'Sample access ready' : 'Not connected', tone: 'neutral' });
    var owner = r.org || rd.org, repoName = r.repoName || rd.newRepo;
    var auth = authorized
      ? h`<div class="p-new-system-auth-ready">${ui.icon('check-circle', { size: 16 })}<span>Demo PAT connection ready</span>${ui.button({ label: 'Change', variant: 'tertiary', size: 'sm', action: 'wz-github-change' })}</div>`
      : h`${ui.input({ name: 'pat', label: 'Personal access token (PAT)', type: 'password', autocomplete: 'off', required: true, placeholder: 'demo-github-pat', help: 'Use demo-github-pat. Tokens are never saved.' })}
          <p class="c-field-error" id="wz-pat-error" role="alert" hidden></p>
          <div class="p-new-system-pat-actions">${ui.button({ label: 'Use demo token', variant: 'primary', size: 'sm', action: 'wz-demo-pat' })}
          ${ui.button({ label: 'Connect with PAT', variant: 'secondary', type: 'submit' })}</div>`;
    var form = h`<form class="p-new-system-repoform" data-form="wz-github-pat">
      <div class="p-new-system-row2">
        ${ui.input({ name: 'org', label: 'GitHub owner or organisation', placeholder: 'metlife-digital', value: owner, required: true, readonly: authorized, maxlength: 100 })}
        ${ui.input({ name: 'repo', label: 'Repository', placeholder: 'lead-management', value: repoName, required: true, readonly: authorized, maxlength: 100 })}
      </div>
      ${ui.input({ name: 'branch', label: 'Default branch', placeholder: 'main', value: r.branch || 'main', required: true, readonly: authorized })}
      ${auth}
    </form>
    <p class="p-new-system-branchnote">${ui.icon('git-branch', { size: 14 })}<span>Working branch: <span class="p-new-system-mono">aiae/${rd.slug}</span>. Changes go through pull-request review, with no direct writes to main.</span></p>`;
    var permissions = h`<div class="p-new-system-perms"><h3 class="p-new-system-railcard__title">Fine-grained PAT permissions</h3>
      <p class="c-help">Limit access to the selected repository.</p><ul><li>Contents: read and write</li><li>Pull requests: read and write</li><li>Actions: read</li></ul></div>`;
    var error = status === 'error' ? ui.banner({ tone: 'danger', title: 'Repository access error — simulated state', body: 'Saved repository settings are unchanged. Try again or connect later.', actions: [ui.button({ label: 'Try again', size: 'sm', variant: 'secondary', action: 'wz-retry' })] }) : '';
    var provider = h`<div class="p-new-system-repoprovider">${ui.icon('git-branch')}<div><strong>GitHub</strong><span>Personal access token</span></div></div>`;
    var main = section({ id: 'wz-repo', tour: 'repo-card', title: 'Connect your code repository', actions: chip,
      sub: 'Connect a GitHub repository using a personal access token.',
      body: h`<div class="p-new-system-conn">${provider}<p class="c-help">Demo only. Use a sample token; no GitHub request is made.</p></div>${form}${error}${permissions}` });
    return frame(ctx, w, 'repository', main, '');
  }

  /* ------------------------------------------------------------------ validation & finish */
  function validate(w, step) {
    if (step === 'start') return hasInput(w) && !pendingFiles(w) && !!String(nameOf(w, lib(w.market))).trim();
    if (step === 'people') {
      var people = reviewPeople(AIAE.ctx(), w).map(function (person) { return person.id; }), assignments = assignedStages(w);
      return APPROVAL_STAGES.every(function (stage) { return people.indexOf(assignments[stage.key]) !== -1; });
    }
    return true;
  }
  function go(step) { AIAE.nav.setView('', { step: step, view: null, template: null, sim: null }); window.scrollTo(0, 0); }
  function finish(ctx, later) {
    var w = wiz(ctx), workspace = wsOf(ctx);
    if (!w || !ctx.session.signedIn || !AIAE.workspace(workspace.id)) return;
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
      workspaceId:workspace.id, market:workspace.market,
      name: name, shortName: tpl && tpl.name === name ? tpl.shortName : name.replace(/^(Japan|India)\s+/, ''), type: hero && seed ? seed.type : (t.id || 'capture'), typeLabel: hero && seed ? seed.typeLabel : t.label,
      ownerId: w.ownerId || null, ownerName: ownerValue(ctx, w),
      journeys: w.setup.scenarios.slice(), workflows: [],
      products: w.setup.products.slice(), goal: w.setup.goal || (tpl && tpl.goal) || '',
      leadSources: S.sources.filter(function (x) { return w.setup.sources.indexOf(x.id) !== -1; }).map(function (x) { return { id: x.id, label: x.label, system: x.system }; }),
      channels: chans, approvers: U.clone(w.approvers), stageApprovers: assignedStages(w),
      repo: { provider: 'github', authMethod: 'pat', org: w.repo.org || rd.org, project: '', name: w.repo.repoName || rd.newRepo, defaultBranch: w.repo.branch || 'main', workBranch: 'aiae/' + rd.slug },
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
      AIAE.model.audit(s, Date.now(), { type: 'human', id: st.session.userId }, later ? 'skipped sample repository' : 'simulated repository connection', null, later ? 'Repository connection left for later.' : 'Sample GitHub PAT connection: ' + s.repo.org + '/' + s.repo.name + '. No GitHub request was made.');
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
    title: function (ctx, view) { return view === 'prepare' ? 'Prepare before you start' : 'New project'; },
    subtitle: function (ctx, view) {
      return ({
        prepare: 'Review what to arrange and what to bring before setting up your Lead Management system.',
        start: 'Name your project and add the inputs you have.',
        people: '',
        repository: ''
      })[view] || '';
    },
    eyebrow: function () { return ''; },
    resolveView: function (ctx) {
      var requested = ctx.params.view || ctx.params.step;
      if (!STEPS.some(function (step) { return step.key === requested; })) return 'prepare';
      // Tour links open isolated sample steps directly.
      if (AIAE.preview && (ctx.params.tour !== undefined || ctx.params.tourId)) return requested;
      var draft = wiz(ctx);
      return draft && draft.preparationAcknowledged ? requested : 'prepare';
    },
    views: {
      prepare: { label: 'Prepare before you start', render: viewPrepare },
      start: { label: 'What do you have?', render: viewStart, layout: 'form' },
      people: { label: 'People and approvals', render: viewPeople, layout: 'form' },
      repository: { label: 'Code repository', render: viewRepository, layout: 'form' }
    },
    actions: {
      'wz-acknowledge': function (ctx) {
        if (ctx.view !== 'prepare') return;
        ctx.store.commit('Acknowledge preparation', function () {
          ensure(ctx).preparationAcknowledged = true;
        });
        go('start');
        var heading = document.getElementById('s-page-title');
        if (heading) {
          heading.tabIndex = -1;
          heading.focus({ preventScroll: true });
        }
      },
      'wz-noop': function () {},
      'wz-pick': function (ctx, el) { var inp = document.getElementById(el.dataset.input); if (inp) inp.click(); },
      'wz-retry': function () { AIAE.nav.setView('', { sim: null }); },
      'wz-go': function (ctx, el) { go(el.dataset.step); },
      'wz-next': function (ctx, el) {
        if (ctx.view === 'people' && ctx.sim === 'empty') return;
        var w = wiz(ctx); if (!w) return;
        var step = el.dataset.step;
        if (!validate(w, step)) {
          mutate('Check step', function (x) { x.tried[step] = true; });
          requestAnimationFrame(function () {
            var issue = document.querySelector('.p-new-system [aria-invalid="true"]');
            if (!issue && step === 'start' && !hasInput(w)) issue = document.querySelector('[data-action="wz-samples"]');
            if (issue) issue.focus();
          });
          AIAE.ui.toast({ tone: 'info', text: step === 'people' ? 'Choose an approver for every stage.' : !String(nameOf(w, lib(w.market))).trim() ? (step === 'start' ? 'Enter a project name.' : 'Enter a system name.') : pendingFiles(w) ? 'Wait for your files to finish loading.' : 'Upload a document to continue.' });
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
      'wz-approval-mode': function (ctx, el) {
        if (ctx.sim === 'empty') return;
        mutate('Approver assignment mode', function (w) { w.approvalMode = el.dataset.value === 'single' ? 'single' : 'stages'; });
      },
      'wz-stage-approver': function (ctx, el) {
        if (ctx.sim === 'empty') return;
        var w = wiz(ctx);
        if (!w || !reviewPeople(ctx, w).some(function (person) { return person.id === el.value; })) return;
        mutate('Assign stage approver', function (draft) {
          if (el.dataset.stage === 'all') draft.singleApprover = el.value;
          else if (APPROVAL_STAGES.some(function (stage) { return stage.key === el.dataset.stage; })) draft.stageApprovers[el.dataset.stage] = el.value;
        });
      },
      'wz-approvers-reset': function (ctx) {
        if (ctx.sim === 'empty') return;
        mutate('Reset approvers', function (w) { w.stageApprovers = defaultStageApprovers(wsOf(ctx)); w.approvalMode = 'stages'; w.singleApprover = ctx.session.userId; });
      },
      'wz-demo-pat': function () { var input = document.querySelector('input[name="pat"]'); if (input) { input.value = 'demo-github-pat'; input.dispatchEvent(new Event('input', { bubbles: true })); input.focus(); } },
      'wz-github-change': function () { mutate('Change GitHub connection', function (w) { w.repo.authorized = false; w.repo.status = 'idle'; }); },
      'wz-finish': function (ctx, el) {
        var w = wiz(ctx); if (!w) return;
        if (['authorizing', 'checking', 'connected'].indexOf(w.repo.status) !== -1) return;
        if (!validate(w, 'start')) { go('start'); mutate('Check step', function (x) { x.tried.start = true; }); return; }
        if (!validate(w, 'people')) { go('people'); mutate('Check reviewers', function (draft) { draft.tried.people = true; }); return; }
        if (el.dataset.later) { finish(ctx, true); return; }
        if (!w.repo.authorized || w.repo.status === 'error' || ctx.sim === 'error') return;
        mutate('Check access', function (x) { x.repo.status = 'checking'; });
        later(function () { mutate('Connected', function (x) { x.repo.status = 'connected'; }); later(function () { finish(AIAE.ctx(), false); }, 500); }, 1200);
      }
    },
    forms: {
      'wz-github-pat': function (ctx, form, data) {
        var w = wiz(ctx);
        if (!w || ctx.sim === 'error' || w.repo.authorized || !form.reportValidity()) return;
        var org = String(data.org || '').trim(), name = String(data.repo || '').trim(), branch = String(data.branch || '').trim();
        var fields = form.elements, a11y = AIAE.a11y;
        if (!/^[A-Za-z0-9-]+$/.test(org)) return a11y.fieldError(form, fields.org, 'Enter a valid GitHub owner or organisation.');
        if (!/^[A-Za-z0-9_.-]+$/.test(name) || name === '.' || name === '..') {
          return a11y.fieldError(form, fields.repo, 'Enter a valid repository name.');
        }
        if (!branch || /[\s~^:?*\[\]\\]/.test(branch) || branch.indexOf('..') !== -1) {
          return a11y.fieldError(form, fields.branch, 'Enter a valid GitHub branch name.');
        }
        if (data.pat !== 'demo-github-pat') {
          fields.pat.value = '';
          return a11y.fieldError(form, fields.pat, 'Use demo-github-pat for this prototype. Live tokens are not checked.');
        }
        form.elements.pat.value = '';
        mutate('Configure demo GitHub PAT connection', function (draft) { draft.repo = { provider: 'github', authMethod: 'pat', org: org, repoName: name, branch: branch, status: 'idle', authorized: true }; });
      }
    },
    onLeave: function () { timers.forEach(clearTimeout); }
  });
})();
