/* AIAE Lead Nurturing - Go Live handover and monitoring activation. */
(function () {
  'use strict';

  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;

  function ui() { return AIAE.ui; }
  function K() { return AIAE.golive; }
  function G(ctx) { return ctx.sys.golive || {}; }
  function firstId(value) { return Array.isArray(value) ? value[0] : value; }
  function approver(ctx, role) { return firstId(ctx.sys.approvers && ctx.sys.approvers[role]); }
  function personName(id) { var person = id ? AIAE.person(id) : null; return person ? person.name : 'Not assigned'; }
  function version(ctx) { return (ctx.sys.revision && (ctx.sys.revision.live || ctx.sys.revision.working)) || 1; }
  function job(ctx, key) { return ctx.jobs.get(ctx.sys, key); }
  function mutate(ctx, label, fn) {
    var systemId = ctx.sys.id;
    ctx.store.commit(label, function (state) {
      var system = state.systems[systemId];
      if (system) fn(system);
    });
  }

  /* Release documents have no downloadable file in this prototype (the URLs never existed and 404'd),
     so "Open" shows the document in an in-app reader instead of opening a dead tab. */
  function openDocument(ctx, doc) {
    var filled = function (text) { return K().fill(ctx.sys, text); };
    var sections = (doc.sections || []).map(function (s) {
      var lines = filled(s.body).split('\n').filter(function (line) { return line.length; });
      var isList = lines.every(function (line) { return line.indexOf('- ') === 0; });
      return h`<section class="p-golive-reader__sec">
        <h3>${filled(s.title)}</h3>
        ${isList
          ? h`<ul>${lines.map(function (line) { return h`<li>${line.replace('- ', '')}</li>`; })}</ul>`
          : lines.map(function (line) { return h`<p>${line}</p>`; })}
      </section>`;
    });
    ui().sheet.open({
      title: doc.name, description: doc.lead ? filled(doc.lead) : '', width: 640, className: 'p-golive-reader',
      body: h`<div class="p-golive-reader__meta">${ui().personChip(doc.owner, null, { size: 20 })}<span class="u-subtle">${doc.file ? doc.file.name : ''}</span></div>
        ${doc.reviewed ? h`<p class="p-golive-reader__stamp">${ui().icon('check-circle', { size: 14 })}<span>Reviewed</span></p>` : ''}
        ${sections.length ? sections : h`<p class="u-muted">This document has no content yet.</p>`}`,
      secondary: 'Close',
      primary: doc.reviewed ? null : { label: 'Mark reviewed', icon: 'check' },
      onPrimary: function () {
        mutate(ctx, 'Review go live document', function (system) { K().setDocumentReviewed(system, doc.id, true, ctx.user && ctx.user.id, Date.now()); });
        return true;
      }
    });
  }

  function documentRow(ctx, doc) {
    var fileAction = doc.file
      ? h`<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-document-file-action data-action="golive-open-document" data-document="${doc.id}">${ui().icon('file-text', { size: 14 })}<span>Open</span></button>`
      : h`<label class="c-btn c-btn--secondary c-btn--sm p-golive-upload" data-document-file-action>${ui().icon('upload', { size: 14 })}<span>Upload</span><input type="file" data-action="golive-upload-document" data-document="${doc.id}" accept=".pdf,.doc,.docx,.txt"></label>`;
    return h`<div class="p-golive-document" data-golive-document="${doc.id}">
      <span class="p-golive-document__icon" aria-hidden="true">${ui().icon('file-text', { size: 18 })}</span>
      <div class="p-golive-document__name">
        <strong data-document-name>${doc.name}</strong>
        <span data-document-owner>${personName(doc.owner)}</span>
        <small>${doc.file ? doc.file.name : 'File required'}</small>
      </div>
      <div class="p-golive-document__file">${fileAction}</div>
      <label class="p-golive-document__review">
        <input type="checkbox" data-action="golive-toggle-reviewed" data-document="${doc.id}"${doc.reviewed ? U.raw(' checked') : ''}${!doc.file ? U.raw(' disabled') : ''}>
        <span>Reviewed</span>
      </label>
    </div>`;
  }

  function handoverSummary(ctx) {
    var readiness = K().documentReadiness(ctx.sys);
    var owner = approver(ctx, 'deploymentOwner');
    return h`<section class="p-golive-summary" data-golive-summary>
      <span class="p-golive-summary__icon" aria-hidden="true">${ui().icon('package', { size: 22 })}</span>
      <div class="p-golive-summary__body">
        <h2>Handover to MetLife</h2>
        <p>Review the ${readiness.total} release documents. When the Deployment Owner and the QA and UAT lead accept the handover, AIAE's work on this candidate is complete. MetLife then runs SIT, QA and UAT in its own environments using the generated cases and evidence.</p>
      </div>
      <dl class="p-golive-summary__meta">
        <div><dt>Reviewed</dt><dd>${readiness.reviewed} of ${readiness.total}</dd></div>
        <div><dt>Approver</dt><dd>${personName(owner)} · Deployment Owner</dd></div>
      </dl>
    </section>`;
  }

  function documents(ctx) {
    var docs = K().requiredDocuments(ctx.sys);
    var readiness = K().documentReadiness(ctx.sys);
    return h`<section class="p-golive-documents" data-tour="handover-package" aria-labelledby="p-golive-documents-title">
      <header class="p-golive-documents__head">
        <div><h2 id="p-golive-documents-title">Release documents</h2><p>Open each file, check the content, then mark it reviewed.</p></div>
        <span>${readiness.present} of ${readiness.total} files · ${readiness.reviewed} reviewed</span>
      </header>
      <div class="p-golive-documents__body">${docs.map(function (doc) { return documentRow(ctx, doc); })}</div>
    </section>`;
  }

  function preparationLoader(ctx) {
    var current = job(ctx, 'golive.prepare');
    var step = (current.steps || [])[current.stepIndex] || {};
    return h`<section class="p-golive-loader p-golive-release-loader" aria-live="polite" aria-busy="true">
      <span class="p-golive-loader__spinner" aria-hidden="true"></span>
      <div><h2>Preparing the handover documents</h2><p>${step.label || 'Creating the handover documents for review.'}</p></div>
      <strong>${Math.round(current.progress || 0)}%</strong>
    </section>`;
  }

  function activationLoader(ctx, preview) {
    var current = job(ctx, 'golive.release');
    var step = (current.steps || [])[current.stepIndex] || {};
    var progress = preview ? 64 : Math.round(current.progress || 0);
    var label = preview ? 'Preparing the handover package' : (step.label || 'Handing the package over to MetLife.');
    return h`<section class="p-golive-loader p-golive-release-loader" data-tour="golive-activation" aria-live="polite" aria-busy="true">
      <span class="p-golive-loader__spinner" aria-hidden="true"></span>
      <div><h2>Handing over Version ${version(ctx)}</h2><p>${label}</p></div>
      <strong>${progress}%</strong>
    </section>`;
  }

  function success(ctx) {
    var gate = ctx.sys.gates.golive || {};
    return h`<section class="p-golive-complete" data-tour="monitoring-handover">
      <span aria-hidden="true">${ui().icon('check-circle', { size: 28 })}</span>
      <div><p>AIAE work complete</p><h2>Version ${version(ctx)} is handed over to MetLife</h2><span>Accepted by ${Object.keys(gate.signoffs || {}).map(function (r) { return personName(gate.signoffs[r].by); }).join(' and ') || personName(gate.approvedBy)}. MetLife runs SIT and UAT; results return only if a POC fix is needed.</span></div>
      ${ui().button({ label: 'View MetLife validation guidance', variant: 'secondary', iconRight: 'arrow-right', href: ctx.nav.href('enterprise', { sys: ctx.sys.id, view: 'delivery' }) })}
    </section>`;
  }

  function approvalBar(ctx) {
    var readiness = K().documentReadiness(ctx.sys);
    var rows = K().requiredDocuments(ctx.sys);
    return ui().gateBar(ctx, 'golive', {
      readiness: rows.map(function (doc) { return { label: doc.name, ok: !!doc.file && !!doc.reviewed }; }),
      summary: readiness.ready ? 'All ' + readiness.total + ' release documents reviewed' : readiness.reviewed + ' of ' + readiness.total + ' documents reviewed',
      primaryLabel: 'Accept the handover',
      secondaryLabel: 'Request changes',
      tour: 'golive-decision',
      allowReopen: false,
      afterApprove: function (pageCtx, result) {
        if (!result || !result.approved) return;
        if (pageCtx.jobs && pageCtx.jobs.defined('golive.release')) pageCtx.jobs.start(pageCtx.sys.id, 'golive.release');
        if (typeof pageCtx.rerender === 'function') pageCtx.rerender();
      }
    });
  }

  function simView(ctx) {
    if (ctx.sim === 'loading') return ui().skeleton({ kind: 'card', count: 3 });
    if (ctx.sim === 'activation') return activationLoader(ctx, true);
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'documents', boxed: true, title: 'No release documents yet', body: 'The handover package appears after the final test evidence is approved.', actions: [{ label: 'Open user testing', variant: 'primary', href: ctx.nav.stageHref(ctx.sys, 'uat') }] });
    if (ctx.sim === 'error') return ui().errorState({ title: 'The handover documents did not load', body: 'Nothing was changed. Try again.', retryAction: 'golive-retry' });
    return null;
  }

  function render(ctx) {
    var simulated = simView(ctx);
    if (simulated) return simulated;
    var preparing = job(ctx, 'golive.prepare');
    var releasing = job(ctx, 'golive.release');
    var approved = ctx.sys.gates.golive && ctx.sys.gates.golive.status === 'approved';
    if (preparing.status === 'running') return preparationLoader(ctx);
    if (releasing.status === 'running' || (approved && !G(ctx).released)) return activationLoader(ctx, false);
    if (G(ctx).released || releasing.status === 'done') return success(ctx);
    return h`<div class="p-go-live-stack">${handoverSummary(ctx)}${documents(ctx)}</div>${approvalBar(ctx)}`;
  }

  function requestChanges(ctx) {
    var topic = 'Production handover · Version ' + version(ctx);
    var options = {
      mode: 'request-changes', gate: 'golive', stage: 'golive',
      title: 'Request handover changes', topic: topic,
      placeholder: 'Describe what needs to change...',
      initialMessage: 'What should change in the handover documents before approval?',
      chips: ['Update deployment steps', 'Clarify monitoring ownership', 'Update rollback steps', 'Add a support contact']
    };
    if (AIAE.shell && AIAE.shell.openAsk) AIAE.shell.openAsk(true, options);
    else ui().requestChangesSheet(ctx, 'golive', options);
  }

  var actions = {
    'golive-upload-document': function (ctx, element) {
      var file = element.files && element.files[0];
      var documentId = element.getAttribute('data-document');
      if (!file || !documentId) return;
      mutate(ctx, 'Upload go live document', function (system) {
        K().setDocument(system, documentId, { name: file.name, url: 'files/' + encodeURIComponent(file.name) }, ctx.user && ctx.user.id, Date.now());
      });
      element.value = '';
    },
    'golive-open-document': function (ctx, element) {
      var documentId = element.getAttribute('data-document');
      var doc = K().requiredDocuments(ctx.sys).filter(function (d) { return d.id === documentId; })[0];
      if (doc) openDocument(ctx, doc);
    },
    'golive-toggle-reviewed': function (ctx, element) {
      var documentId = element.getAttribute('data-document');
      mutate(ctx, element.checked ? 'Review go live document' : 'Reopen go live document', function (system) {
        K().setDocumentReviewed(system, documentId, element.checked, ctx.user && ctx.user.id, Date.now());
      });
    },
    'gate-approve': function (ctx, element) {
      return ui().approveGate(ctx, (element && element.getAttribute('data-gate')) || 'golive');
    },
    'gate-request-changes': function (ctx, element) {
      if (!element || element.getAttribute('data-gate') === 'golive') return requestChanges(ctx);
      return ui().requestChangesSheet(ctx, element.getAttribute('data-gate'));
    },
    'golive-retry-release': function (ctx) { ctx.jobs.start(ctx.sys.id, 'golive.release'); },
    'golive-retry': function (ctx) { ctx.nav.setView(null, { sim: null }); }
  };

  AIAE.bus.on('job', function (event) {
    if (!event || event.type !== 'done' || event.key !== 'golive.release' || !AIAE.booted || AIAE.nav.page() !== 'go-live') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || ctx.sys.id !== event.sysId) return;
    ui().toast({ tone: 'success', title: 'Handed over to MetLife', text: 'MetLife runs its own checks and deploys Version ' + version(ctx) + ' to UAT.' });
    setTimeout(function () {
      window.location.href = ctx.nav.href('enterprise', { sys: ctx.sys.id, view: 'delivery' });
    }, 350);
  });

  AIAE.page('go-live', {
    stage: 'golive', requiresSystem: true, layout: 'dashboard',
    title: function () { return 'Handover readiness'; },
    subtitle: function () { return 'Review the handover package. Accepting it hands this version over to MetLife.'; },
    views: { readiness: { render: render, mount: function (ctx) {
      /* The package is prepared by itself once the final evidence is approved; opening this page starts it if it has not started. */
      if (AIAE.preview || !ctx.sys || ctx.sim) return;
      var docs = K().documentReadiness(ctx.sys), g = ctx.sys.gates;
      if (docs.present === 0 && g.uatRelease.status === 'approved' && g.golive.status !== 'approved' && job(ctx, 'golive.prepare').status === 'idle') ctx.jobs.start(ctx.sys.id, 'golive.prepare');
    } } },
    defaultView: function () { return 'readiness'; },
    actions: actions
  });
})();
