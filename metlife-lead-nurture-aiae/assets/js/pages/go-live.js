/* AIAE Lead Nurturing - Go Live handover and monitoring activation. */
(function () {
  'use strict';

  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;
  var raw = U.raw;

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

  /* ================================================================== Page 20 · sample handover (reference mode only)
   * Renders the read-only sample from AIAE.handoverReference. It records no decision, signature or approval and starts no job;
   * saved projects keep the guarded document review and gate bar above. */
  function isRef() { return !!AIAE.preview && !!AIAE.handoverReference; }
  var refCache = {};
  function RM(ctx) { var k = ctx.sys.id; if (!(k in refCache)) refCache[k] = AIAE.handoverReference.build(ctx.sys); return refCache[k]; }
  function icon(n, s) { return ui().icon(n, { size: s || 14 }); }
  var FLAG = {
    ready: ['check', 'Ready for review'], open: ['alert-triangle', 'Open items'], unavailable: ['circle-dashed', 'Not available'],
    resolved: ['check-circle', 'Resolved'], blocked: ['lock', 'Blocked'], unrun: ['circle-dashed', 'Not run'], failed: ['x', 'Failed'],
    done: ['check', 'Sample · prepared'], current: ['clock', 'Pending review'], outside: ['external', 'Outside AIAE'], blue: ['info', 'Sample']
  };
  function flag(status, text) { return h`<span class="h20-flag" data-status="${status}">${icon(FLAG[status][0], 12)}<span>${text || FLAG[status][1]}</span></span>`; }
  function bar(c) {
    var segs = ['passed', 'failed', 'blocked', 'unrun'].filter(function (k) { return c[k] > 0; });
    return h`<span class="h20-bar" role="img" aria-label="${c.passed + ' passed, ' + c.failed + ' failed, ' + c.blocked + ' blocked, ' + c.unrun + ' not run'}">${segs.map(function (k) { return h`<span data-status="${k}" style="--n:${c[k]}"></span>`; })}</span>`;
  }
  function tourHref(ctx, id, fallbackPage, fallbackParams) {
    var steps = (AIAE.registry && AIAE.registry.tourSteps) || [], i = steps.findIndex(function (s) { return s.id === id; }), s = steps[i];
    if (!s) return ctx.nav.href(fallbackPage, Object.assign({ sys: ctx.sys.id }, fallbackParams));
    return ctx.nav.href(s.page, Object.assign({}, s.params, { sys: ctx.sys.id, ws: ctx.sys.workspaceId, tour: i, tourId: id, preview: '1', freeze: '1', demo: '1', u: '1' }));
  }
  function testHref(ctx) { return tourHref(ctx, 'T56', 'test', { view: 'evidence', at: 'test.evidence', preview: '1', freeze: '1', demo: '1' }); }
  function nextHref(ctx) { return ctx.nav.href('system', {sys:ctx.sys.id,view:'overview'}); }

  function refHead(ctx, m) {
    var ready = m.package.filter(function (p) { return p.status === 'ready'; }).length;
    var openCount = m.open.filter(function (o) { return o.status !== 'resolved'; }).length;
    var stat = function (label, value, tone, small) { return h`<div${tone ? raw(' data-status="' + tone + '"') : ''}><dt>${label}</dt><dd>${value}${small ? h`<span> ${small}</span>` : ''}</dd></div>`; };
    return h`<header class="h20-head"><div class="h20-head__copy"><span class="h20-eyebrow">${icon('package', 15)} HAND OVER / PACKAGE</span><h2>Hand over ${m.candidate.label} to MetLife</h2>
      <p>Check what MetLife receives, what is still open and who reviews it. AIAE's work on this candidate ends at handover; MetLife then tests, accepts and deploys.</p></div>
      <div class="h20-head__actions"><span class="h20-flag" data-status="blue">${icon('info', 12)}<span>Sample package · ${m.candidate.label}</span></span><a class="c-btn c-btn--secondary c-btn--sm" href="${testHref(ctx)}">${icon('flask', 14)}<span>Open Test evidence</span></a></div>
      <dl class="h20-stats">${stat('Approved cases', m.total)}${stat('Attempted', m.attempted, 'passed', 'of ' + m.total)}${stat('Untested', m.untested, m.untested ? 'blocked' : null)}${stat('Open items', openCount, openCount ? 'blocked' : null)}${stat('Package ready', ready, null, 'of ' + m.package.length)}</dl></header>`;
  }
  function refTrack(m) {
    return h`<section class="h20-track" aria-label="Handover stages"><div><span class="h20-eyebrow">SAMPLE WALKTHROUGH</span><strong>Four separate stages, owned by different people</strong>
      <p>Preparing the package is not the same as reviewing it, and neither is MetLife's testing or deployment. Illustrative states only.</p></div>
      <ol>${m.phases.map(function (p, i) { return h`<li data-state="${p.state}"><span class="h20-track__n">${p.state === 'done' ? icon('check', 13) : String(i + 1)}</span><div><strong>${p.label}</strong>${flag(p.state)}<p>${p.note}</p></div></li>`; })}</ol></section>`;
  }
  function refSummary(ctx, m) {
    var f = m.test.failure, c1 = m.counts.run1, c2 = m.counts.run2;
    var col = function (title, c) { return h`<div class="h20-sum__col"><span class="h20-kicker">${title}</span><strong>${c.passed} passed</strong>${bar(c)}<span class="h20-muted">${c.failed} failed · ${c.blocked} blocked · ${c.unrun} not run</span></div>`; };
    return h`<section class="h20-panel h20-sum" aria-labelledby="h20-sum-h"><header class="h20-panel__head"><div><span class="h20-kicker">FROM TEST TO HANDOVER</span><h3 id="h20-sum-h">${m.attempted} of ${m.total} approved cases attempted; ${m.untested} still untested</h3>
      <p>The same sample results as the Test stage. Untested cases are not counted as passed and travel with the package.</p></div>${flag('open', m.untested + ' untested')}</header>
      <div class="h20-sum__body">${col('RUN 1 · ' + m.tested.label.toUpperCase(), c1)}<span class="h20-sum__arrow" aria-hidden="true">${icon('arrow-right', 20)}</span>${col('RUN 2 · ' + m.candidate.label.toUpperCase(), c2)}
        <div class="h20-sum__story"><strong>${f.id} · consent at send time</strong><p>Failed in run 1. Corrected in ${m.candidate.label}. Passed in run 2 with the approved expected result unchanged.</p></div></div></section>`;
  }

  function refPackage(ctx, m) {
    var groups = [], n = { ready: 0, open: 0, unavailable: 0 };
    m.package.forEach(function (p) { n[p.status]++; var g = groups.filter(function (x) { return x.name === p.group; })[0]; if (!g) { g = { name: p.group, items: [] }; groups.push(g); } g.items.push(p); });
    return h`<section class="h20-panel" data-tour="handover-package" aria-labelledby="h20-pkg-h"><header class="h20-panel__head"><div><span class="h20-kicker">HANDOVER PACKAGE</span><h3 id="h20-pkg-h">What MetLife receives for ${m.candidate.label}</h3>
      <p>${n.ready} ready for review · ${n.open} with open items · ${n.unavailable} not available. Every item is sample content that opens in a reader; none is a real download.</p></div>${flag('blue', 'Sample content')}</header>
      ${groups.map(function (g) {
        return h`<div class="h20-group"><h4>${g.name}</h4><ul class="h20-items">${g.items.map(function (p) {
          return h`<li class="h20-item" data-status="${p.status}"><span class="h20-item__icon" aria-hidden="true">${icon(p.icon, 18)}</span>
            <div class="h20-item__main"><strong>${p.name}</strong><p>${p.summary}</p><span class="h20-muted">Receiving: ${p.owner.name} · ${p.availability}</span></div>
            <div class="h20-item__side">${flag(p.status)}<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="golive-item-open" data-kind="package" data-item="${p.id}" aria-label="Inspect ${p.name}">Inspect</button></div></li>`;
        })}</ul></div>`;
      })}
    </section>`;
  }

  function refOpenItems(ctx, m) {
    var filter = ['failed', 'blocked', 'unrun', 'resolved'].indexOf(ctx.params.status) !== -1 ? ctx.params.status : 'all';
    var count = function (k) { return m.open.filter(function (o) { return o.status === k; }).length; };
    var chips = [['all', 'All items', m.open.length], ['failed', 'Failed', 0], ['blocked', 'Blocked', count('blocked')], ['unrun', 'Not run', count('unrun')], ['resolved', 'Resolved', count('resolved')]];
    var list = m.open.filter(function (o) { return filter === 'all' || o.status === filter; });
    var empty = filter === 'failed'
      ? 'No case is failing in the package. ' + m.test.failure.id + ' failed in run 1 and is listed under Resolved with its retest.'
      : 'No items match this filter.';
    return h`<div class="h20-open"><div class="h20-filters" role="group" aria-label="Filter open items">${chips.map(function (c) {
      return h`<button type="button" class="h20-filter" data-action="golive-status-filter" data-status-key="${c[0]}" data-tone="${c[0]}" aria-pressed="${String(filter === c[0])}">${c[1]}<span>${c[2]}</span></button>`;
    })}</div>
      ${list.length ? h`<ul class="h20-oi">${list.map(function (o) {
        return h`<li class="h20-oi__row" data-status="${o.status}">${flag(o.status)}<div class="h20-oi__main"><strong>${o.id} · ${o.title}</strong><p>${o.kind === 'resolved' ? o.resolution : o.reason}</p>
          <p class="h20-muted"><strong>Owner:</strong> ${o.owner} · <strong>Next:</strong> ${o.next}</p></div>
          <button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-action="golive-item-open" data-kind="open" data-item="${o.id}" aria-label="Inspect ${o.id}">Inspect</button></li>`;
      })}</ul>` : h`<div class="h20-empty">${icon('check-circle', 20)}<div><strong>Nothing to show</strong><p>${empty}</p></div>${filter !== 'all' ? h`<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="golive-status-filter" data-status-key="all">Show all items</button>` : ''}</div>`}</div>`;
  }
  function refReview(ctx, m) {
    return h`<section class="h20-panel" data-tour="golive-decision" aria-labelledby="h20-rev-h"><header class="h20-panel__head"><div><span class="h20-kicker">RECIPIENT REVIEW</span><h3 id="h20-rev-h">Open items and who reviews them</h3>
      <p>The named recipients check completeness and every open item. Open items keep their reason, owner and next action; they stay listed until someone resolves them.</p></div>${flag('current', 'Sample · ready for review')}</header>
      <ul class="h20-roles">${m.roles.map(function (r) { return h`<li><strong>${r.title}</strong><span>${r.name}</span><p>${r.duty}</p></li>`; })}</ul>
      ${refOpenItems(ctx, m)}
      <footer class="h20-panel__foot"><div><strong>Sample state: recipient review pending</strong><span>AIAE delivery ends at Hand over. MetLife handles its own QA, UAT, acceptance and deployment outside this prototype. The package is ready for recipient review with unresolved items listed. No receipt, signature, acceptance or gate change is recorded.</span></div>
        <div class="h20-actions"><button type="button" class="c-btn c-btn--secondary" disabled aria-disabled="true" title="Sample only. Recipient review is pending. This sample records no acceptance.">${icon('check', 14)}<span>Accept the handover</span></button>
        <a class="c-btn c-btn--primary" data-tour="handover-next" href="${nextHref(ctx)}">Back to overview ${icon('arrow-right', 16)}</a></div></footer>
    </section>`;
  }
  function refRender(ctx) {
    if (ctx.sim === 'loading') return ui().skeleton({ kind: 'card', count: 3 });
    if (ctx.sim === 'error') return ui().errorState({ title: "The handover package didn't load", body: 'Nothing is saved or changed. Try again.', retryAction: 'golive-retry-view' });
    var m = ctx.sim === 'empty' ? null : RM(ctx);
    if (!m) return ui().emptyState({ illustration: 'documents', boxed: true, title: 'No handover package yet', body: 'The package is built from the approved test evidence. Open the Test stage to see the sample results first.', actions: [{ label: 'Open Test evidence', variant: 'primary', href: testHref(ctx) }] });
    return h`<div class="h20-stack" data-reference-handover="${ctx.params.demoStage || 'package'}">${refHead(ctx, m)}${refTrack(m)}${refSummary(ctx, m)}${refPackage(ctx, m)}${refReview(ctx, m)}</div>`;
  }

  function sections(list) {
    return list.map(function (s) { return h`<section class="h20-drawer__sec"><h3>${s.title}</h3><ul>${s.lines.map(function (l) { return h`<li>${l}</li>`; })}</ul></section>`; });
  }
  function refSheet(ctx, kind, id) {
    var m = RM(ctx); if (!m) return;
    if (kind === 'package') {
      var p = m.package.filter(function (x) { return x.id === id; })[0]; if (!p) return;
      ui().sheet.open({ title: p.name, description: p.summary, width: 640, className: 'h20-sheet',
        body: h`<div class="h20-drawer"><div class="h20-drawer__chips">${flag(p.status)}<span class="h20-muted">Receiving: ${p.owner.name} · ${p.availability}</span></div>
          ${p.status === 'unavailable' ? h`<div class="h20-note">${icon('info', 16)}<span>This item does not exist in the prototype and no download is offered.</span></div>` : h`<div class="h20-note">${icon('info', 16)}<span>Sample content shown in this reader. It is not a downloadable file.</span></div>`}
          ${sections(p.sections)}
          ${p.id === 'results' ? h`<a class="c-btn c-btn--secondary c-btn--sm" href="${testHref(ctx)}">Open Test evidence ${icon('arrow-right', 13)}</a>` : ''}</div>`,
        secondary: 'Close' });
      return;
    }
    var o = m.open.filter(function (x) { return x.id === id; })[0]; if (!o) return;
    ui().sheet.open({ title: o.id + ' · ' + o.title, description: o.kind === 'resolved' ? 'Resolved item' : 'Open item travelling with the package', width: 640, className: 'h20-sheet',
      body: h`<div class="h20-drawer"><div class="h20-drawer__chips">${flag(o.status)}</div>
        <section class="h20-drawer__sec"><h3>${o.kind === 'resolved' ? 'What happened and how it was resolved' : 'Why it is open'}</h3><p>${o.reason}</p>${o.resolution ? h`<p>${o.resolution}</p>` : ''}
          ${o.kind === 'resolved' ? h`<p class="h20-muted"><strong>Run 1:</strong> ${o.run1}</p><p class="h20-muted"><strong>Run 2:</strong> ${o.run2}</p>` : ''}</section>
        <section class="h20-drawer__sec"><h3>Owner and next action</h3><p><strong>Owner:</strong> ${o.owner}</p><p><strong>Next:</strong> ${o.next}</p></section>
        <section class="h20-drawer__sec">${o.kind === 'system-check' ? h`<h3>System check scope</h3><p>${o.title}. Tracked separately from the ${m.total} approved task cases.</p>` : h`<h3>Cases (${o.cases.length})</h3>`}<ul class="h20-cases">${o.cases.map(function (c) { return h`<li><code>${c.testId}</code> <strong>${c.title}</strong><p class="h20-muted">Approved expected result: ${c.expected}</p></li>`; })}</ul></section>
        <a class="c-btn c-btn--secondary c-btn--sm" href="${testHref(ctx)}">Open Test evidence ${icon('arrow-right', 13)}</a></div>`,
      secondary: 'Close' });
  }

  var actions = {
    'golive-item-open': function (ctx, el) { if (isRef()) refSheet(ctx, el.dataset.kind, el.dataset.item); },
    'golive-status-filter': function (ctx, el) { var k = el.dataset.statusKey; ctx.nav.setView('readiness', { status: k === 'all' || ctx.params.status === k ? null : k }); },
    'golive-retry-view': function (ctx) { ctx.nav.setView('readiness', { sim: null }); },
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
    title: function () { return isRef() ? 'Hand over to MetLife' : 'Handover readiness'; },
    subtitle: function () { return isRef() ? 'Sample handover package: contents, open items and who receives it. Nothing is recorded.' : 'Review the handover package. Accepting it hands this version over to MetLife.'; },
    views: { readiness: { render: function (ctx) { return isRef() ? refRender(ctx) : render(ctx); }, mount: function (ctx) {
      /* The package is prepared by itself once the final evidence is approved; opening this page starts it if it has not started. */
      if (AIAE.preview || !ctx.sys || ctx.sim) return;
      var docs = K().documentReadiness(ctx.sys), g = ctx.sys.gates;
      if (docs.present === 0 && g.uatRelease.status === 'approved' && g.golive.status !== 'approved' && job(ctx, 'golive.prepare').status === 'idle') ctx.jobs.start(ctx.sys.id, 'golive.prepare');
    } } },
    defaultView: function () { return 'readiness'; },
    actions: actions
  });
})();
