/* AIAE Lead Nurturing — pages/data.js. Owner: package B3.
 * S16–S19 data design: sources (source grid + data discovery) · mapping (canvas, inspector, "Not mapped yet" tray) ·
 * flow (one lead end to end, flow-lanes) · model (ERD + data protection). Gate 'data'.
 * Params: ?item=MAP-CONSENT (or a field ref) opens the mapping inspector. Content/helpers: data/data-design.js
 * (AIAE.dataDesignModel). Widgets: widgets/mapping-canvas.js, widgets/erd.js, widgets/flow-lanes.js. Styles: css/pages/data.css (p-data-*). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var DM = AIAE.dataDesignModel;
  var GATE = 'data';

  /* page-load UI state (not persisted) */
  var ui$ = { sel: null, selFromParam: null, erdView: 'business', erdSel: null, collapsed: {} };

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function lib(ctx) { return DM.lib(ctx.sys); }
  function slice(ctx) { return DM.state(ctx.sys); }
  function gate(ctx) { return (ctx.sys.gates && ctx.sys.gates[GATE]) || { status: 'not-ready' }; }
  function approved(ctx) { return gate(ctx).status === 'approved'; }
  function arr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  function person(id) { var p = AIAE.person(id); return p ? p.name : ''; }
  function commit(ctx, label, fn) {
    ctx.store.commit(label, function (state) {
      var sys = state.systems[ctx.sys.id];
      fn(sys, DM.lib(sys));
      DM.sync(sys);
    });
  }
  function matchRunning(ctx) { var j = AIAE.jobs && AIAE.jobs.get(ctx.sys, 'data.match'); return j && j.status === 'running'; }

  /* ------------------------------------------------------------ shared states */
  function simState(ctx, title) {
    if (ctx.sim === 'loading') return h`<div class="p-data-skel" aria-busy="true">${ui().skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'sources', boxed: true, title: 'No data sources yet', body: 'Add the systems your leads come from. AIAE reads their field lists and matches them to the lead nurturing data model.', actions: [ui().button({ label: 'Back to requirements', variant: 'primary', href: ctx.nav.href('requirements', { sys: ctx.sys.id }) })] });
    if (ctx.sim === 'error') return ui().errorState({ title: title + ' didn’t load', body: 'Something went wrong while loading this page. Your decisions are saved. Try again.', retryAction: 'data-retry' });
    return null;
  }

  /* ------------------------------------------------------------ gate bar */
  function gateBar(ctx) {
    var n = DM.counts(ctx.sys);
    var ready = n.sourcesConfirmed === n.sourcesTotal && n.done && n.protectionChecked === n.protectionTotal;
    var summary = ready ? 'Ready for approval · approving unlocks design'
      : n.mapped + ' of ' + n.total + ' fields mapped' + (n.conflicts ? ' · ' + U.plural(n.conflicts, 'conflict') : '') + (n.unmapped ? ' · ' + n.unmapped + ' not mapped yet' : '');
    return ui().gateBar(ctx, GATE, {
      summary: summary,
      readiness: [
        { label: n.sourcesConfirmed + ' of ' + n.sourcesTotal + ' sources confirmed', ok: n.sourcesConfirmed === n.sourcesTotal },
        { label: n.unmapped === 0 && n.requiredOpen === 0 ? 'Every field mapped or decided' : (n.unmapped + n.requiredOpen) + ' fields still need a decision', ok: n.matched && n.unmapped === 0 && n.requiredOpen === 0 },
        { label: n.conflicts === 0 ? 'No conflicts' : U.plural(n.conflicts, 'conflict') + ' to resolve', ok: n.matched && n.conflicts === 0 },
        { label: n.protectionChecked + ' of ' + n.protectionTotal + ' data protection items checked', ok: n.protectionChecked === n.protectionTotal }
      ],
      approveConfirm: {
        body: 'Check the sources, the field mapping and the data model. After you approve, any change needs a new approval.',
        startsNext: [lib(ctx).approvesUnlock || 'Design unlocks.']
      },
      tour: 'decision-bar'
    });
  }

  /* ------------------------------------------------------------ sources view */
  var DISC_COLS = [['exists', 'Exists'], ['access', 'Access'], ['sample', 'Sample data'], ['consent', 'Consent'], ['linked', 'Linked to a lead']];
  var DISC_TONE = { yes: ['success', 'check-circle', 'Yes'], partly: ['warning', 'alert-triangle', 'Partly'], pending: ['info', 'clock', 'Pending'], no: ['danger', 'x-circle', 'No'], na: ['neutral', null, 'Not needed'] };
  function sourceCard(ctx, src, ro) {
    var s = slice(ctx).sources[src.id] || {};
    var conf = s.status === 'confirmed' || src.added;
    var dirLabel = src.direction === 'out' ? 'Destination' : 'Source';
    return h`<article class="${'p-data-src' + (conf ? ' is-confirmed' : '')}" data-src="${src.id}" aria-labelledby="p-data-src-${src.id}">
      <header class="p-data-src__head">
        <span class="p-data-src__icon" data-dir="${src.direction || 'in'}" aria-hidden="true">${icon(src.icon || 'database', { size: 18 })}</span>
        <div class="p-data-src__titles"><h3 class="p-data-src__title" id="p-data-src-${src.id}">${src.name}</h3><span class="p-data-src__sys">${src.system}${src.table ? ' · ' + src.table : ''}</span></div>
        ${conf ? ui().statusChip({ label: 'Confirmed', tone: 'success', icon: 'check' }) : ui().statusChip({ label: 'Found by AIAE', tone: 'ai', icon: 'sparkles' })}
      </header>
      <dl class="p-data-src__facts">
        <div><dt>Role</dt><dd>${dirLabel}</dd></div>
        <div><dt>Fields</dt><dd>${(src.fieldCount || 0) + ' ' + (src.fieldLabel || 'fields')}</dd></div>
        <div><dt>Owner</dt><dd>${person(src.owner) || 'Not set'}</dd></div>
      </dl>
      ${src.gap ? h`<p class="p-data-src__gap">${icon('alert-triangle', { size: 14 })}<span>${src.gap}</span></p>` : ''}
      <footer class="p-data-src__foot">
        ${src.cite ? ui().sourceChip(src.cite.docId && !AIAE.document(src.cite.docId) ? { label: src.cite.label } : src.cite) : ''}
        <span class="p-data-src__spacer"></span>
        ${ro ? '' : (conf ? ui().button({ label: 'Undo', variant: 'tertiary', size: 'sm', action: 'data-src-unconfirm', data: { src: src.id } }) : ui().button({ label: 'Confirm', icon: 'check', variant: 'secondary', size: 'sm', action: 'data-src-confirm', data: { src: src.id } }))}
      </footer>
    </article>`;
  }
  function discoveryPanel(ctx) {
    var c = lib(ctx);
    var srcs = arr(c.sources);
    return h`<section class="p-data-panel p-data-disc" data-tour="discovery-panel" aria-labelledby="p-data-disc-h">
      <div class="p-data-panel__head"><h2 class="p-data-panel__title" id="p-data-disc-h">Data discovery</h2>${ui().tag({ kind: 'ai', label: 'Checked by AIAE' })}</div>
      <p class="p-data-panel__lead">What exists, what we can reach and what is linked to a lead. Gaps are listed, not hidden.</p>
      <div class="p-data-disc__scroll"><table class="p-data-disc__table">
        <thead><tr><th scope="col">Source</th>${DISC_COLS.map(function (col) { return h`<th scope="col">${col[1]}</th>`; })}</tr></thead>
        <tbody>${srcs.map(function (src) {
          var dd = src.discovery || {};
          return h`<tr><th scope="row">${src.system}</th>${DISC_COLS.map(function (col) {
            var v = dd[col[0]] || { v: 'na' };
            var t = DISC_TONE[v.v] || DISC_TONE.na;
            return h`<td><span class="p-data-disc__cell" data-tone="${t[0]}">${t[1] ? icon(t[1], { size: 13 }) : raw('<span class="p-data-disc__dash" aria-hidden="true"></span>')}<span>${t[2]}</span></span>${v.note ? h`<span class="p-data-disc__note">${v.note}</span>` : ''}</td>`;
          })}</tr>`;
        })}</tbody>
      </table></div>
      <div class="p-data-disc__facts">${arr(c.discoveryFacts).map(function (f) {
        return h`<div class="p-data-fact" data-tone="${f.tone || 'info'}"><span class="p-data-fact__icon" aria-hidden="true">${icon(f.icon || 'info', { size: 16 })}</span><div><p class="p-data-fact__title">${f.title}</p><p class="p-data-fact__body">${f.body}</p></div></div>`;
      })}</div>
    </section>`;
  }
  function renderSources(ctx) {
    var s0 = simState(ctx, 'The data sources'); if (s0) return s0;
    var c = lib(ctx);
    var n = DM.counts(ctx.sys);
    var ro = approved(ctx);
    var srcs = arr(c.sources).concat(slice(ctx).added.map(function (a) { return Object.assign({ added: true, system: a.system || a.name }, a); }));
    return h`<div class="p-data-sources">
      <section class="p-data-panel" aria-labelledby="p-data-src-h">
        <div class="p-data-panel__head">
          <h2 class="p-data-panel__title" id="p-data-src-h">Where lead data comes from and goes<span class="p-data-count">${srcs.length}</span></h2>
          <div class="p-data-panel__progress">${ui().progressBar(n.sourcesTotal ? n.sourcesConfirmed / n.sourcesTotal * 100 : 0, { label: 'Sources confirmed', size: 4 })}<span>${n.sourcesConfirmed} of ${n.sourcesTotal} confirmed</span></div>
          ${ro || n.sourcesConfirmed === n.sourcesTotal ? '' : ui().button({ label: 'Confirm all', icon: 'check', variant: 'secondary', size: 'sm', action: 'data-src-confirm-all' })}
        </div>
        <div class="p-data-src-grid" data-tour="source-grid">${srcs.map(function (src) { return sourceCard(ctx, src, ro); })}</div>
      </section>
      ${discoveryPanel(ctx)}
      <div class="p-data-next">${ui().button({ label: n.matched ? 'Open the field mapping' : 'Match fields', icon: 'arrow-right', variant: n.sourcesConfirmed === n.sourcesTotal ? 'primary' : 'secondary', href: ctx.nav.href('data', { sys: ctx.sys.id, view: 'mapping' }) })}</div>
      ${gateBar(ctx)}
    </div>`;
  }

  /* ------------------------------------------------------------ mapping view */
  function mapData(ctx) {
    var c = lib(ctx), s = slice(ctx);
    var maps = DM.mappings(ctx.sys, c);
    var fs = DM.fieldStates(ctx.sys, c);
    var reqOpen = DM.requiredOpen(ctx.sys, c);
    var reqAll = arr(c.map && c.map.required);
    var nodes = arr(c.map && c.map.nodes).map(function (n) {
      return {
        id: n.id, title: n.title, subtitle: n.subtitle, icon: n.icon, outOfScope: n.outOfScope, note: n.note, more: n.more, moreNote: n.moreNote,
        collapsed: !!ui$.collapsed[n.id],
        fields: arr(n.fields).map(function (f) {
          var ref = n.id + '.' + f.id, x = fs[ref] || {};
          return { ref: ref, id: f.id, label: f.label, type: f.type, pii: f.pii, state: x.state || 'mapped', status: x.mapping ? x.mapping.status : null, note: s.notNeeded[ref] || '' };
        })
      };
    });
    var order = (c.map && c.map.targetOrder) || arr(c.entities).map(function (e) { return e.id; });
    var targets = order.map(function (id) { return DM.entityOf(c, id); }).filter(Boolean).map(function (e) {
      var fields = arr(e.fields).filter(function (f) {
        var ref = e.id + '.' + f.id;
        return maps.some(function (m) { return m.to === ref; }) || reqAll.some(function (r) { return r.field === ref; }) || (!f.prov && !f.pk);
      }).map(function (f) {
        var ref = e.id + '.' + f.id;
        var mine = maps.filter(function (m) { return m.to === ref; });
        var open = reqOpen.some(function (r) { return r.field === ref; });
        var rule = !!s.required[ref];
        var worst = null;
        mine.forEach(function (m) { if (!worst || ({ conflict: 3, suggested: 2, review: 2, confirmed: 1 }[m.status] || 0) > ({ conflict: 3, suggested: 2, review: 2, confirmed: 1 }[worst] || 0)) worst = m.status; });
        return { ref: ref, id: f.id, label: f.label, tech: e.id + '.' + f.id, type: f.type, pii: f.pii, required: f.required, state: mine.length ? 'mapped' : (open ? 'none' : (rule ? 'rule' : 'default')), status: worst };
      });
      return { id: e.id, title: e.title, tech: e.tech || e.id, icon: e.icon, fields: fields };
    }).filter(function (t) { return t.fields.length; });
    var tray = {
      sources: Object.keys(fs).filter(function (r) { return fs[r].state === 'unmapped'; }).map(function (r) {
        var sp = DM.splitRef(r), node = DM.nodeOf(c, sp.node), u = arr(c.map.unmapped).filter(function (x) { return x.field === r; })[0];
        return { ref: r, label: sp.field, system: node ? node.title : sp.node, hint: u ? u.why : '' };
      }),
      targets: reqOpen.map(function (r) { var sp = DM.splitRef(r.field), e = DM.entityOf(c, sp.node), f = DM.targetField(c, r.field); return { ref: r.field, label: f ? f.label : sp.field, entity: e ? e.title : sp.node, hint: r.why }; })
    };
    return {
      nodes: nodes, transforms: arr(c.map && c.map.transforms), targets: targets,
      edges: maps.map(function (m) { return { id: m.id, from: m.from, via: m.via, to: m.to, status: m.status, confidence: m.confidence, origin: m.origin }; }),
      tray: tray, selected: ui$.sel
    };
  }
  function currentSel(ctx) {
    if (ctx.params.item && ui$.selFromParam !== ctx.params.item) {
      ui$.selFromParam = ctx.params.item;
      var id = ctx.params.item;
      if (DM.byId(ctx.sys, id)) ui$.sel = { kind: 'mapping', id: id };
      else if (DM.sourceField(lib(ctx), id)) ui$.sel = { kind: 'field', id: id };
      else if (DM.targetField(lib(ctx), id)) ui$.sel = { kind: 'target', id: id };
    }
    return ui$.sel;
  }
  function samplesTable(rows, a, b) {
    if (!rows || !rows.length) return '';
    return h`<table class="p-data-insp__samples"><thead><tr><th scope="col">${a}</th><th scope="col">${b}</th></tr></thead><tbody>${rows.map(function (r) { return h`<tr><td>${r[0] || '(empty)'}</td><td>${r[1] || '(empty)'}</td></tr>`; })}</tbody></table>`;
  }
  function inspector(ctx) {
    var sel = currentSel(ctx);
    if (!sel) return '';
    var c = lib(ctx), ro = approved(ctx);
    var title = '', sub = '', body = [], foot = [];
    if (sel.kind === 'mapping') {
      var m = DM.byId(ctx.sys, sel.id);
      if (!m) return '';
      var tr = (m.via || []).map(function (t) { return DM.transformOf(c, t); }).filter(Boolean);
      title = DM.refLabel(c, m.from).split('.').pop() + ' → ' + DM.refLabel(c, m.to);
      sub = m.id;
      var chip = m.status === 'conflict' ? ui().statusChip({ label: 'Conflict', tone: 'danger', icon: 'alert-triangle' }) : (m.status === 'suggested' ? ui().statusChip({ label: 'AI suggestion · ' + m.confidence + '%', tone: 'ai', icon: 'sparkles' }) : ui().statusChip({ label: 'Confirmed', tone: 'success', icon: 'check' }));
      body.push(h`<div class="p-data-insp__row">${chip}${(m.usedIn || []).map(function (u) { return ui().tag({ label: 'Used in ' + u, tone: 'outline' }); })}</div>`);
      body.push(h`<dl class="p-data-insp__dl"><div><dt>From</dt><dd class="p-data-mono">${DM.refLabel(c, m.from)}</dd></div><div><dt>To</dt><dd>${DM.refLabel(c, m.to)}</dd></div>${tr.length ? h`<div><dt>Conversion rule</dt><dd>${tr.map(function (t) { return h`<span class="p-data-insp__rule">${t.title}: ${t.rule}${t.req ? ' (' + t.req + ')' : ''}</span>`; })}</dd></div>` : ''}</dl>`);
      if (m.issue) body.push(h`<div class="p-data-fact" data-tone="danger"><span class="p-data-fact__icon" aria-hidden="true">${icon('alert-triangle', { size: 16 })}</span><div><p class="p-data-fact__title">Why this is a conflict</p><p class="p-data-fact__body">${m.issue}</p></div></div>`);
      else if (m.rationale) body.push(h`<p class="p-data-insp__why">${icon('sparkles', { size: 14 })}<span>${m.rationale}</span></p>`);
      if (m.codes) body.push(h`<div><p class="p-data-insp__label">How the values line up</p>${samplesTable(m.codes, 'Source value', 'Result')}</div>`);
      if (m.samples) body.push(h`<div><p class="p-data-insp__label">Sample records</p>${samplesTable(m.samples, 'Source', 'Lands as')}</div>`);
      if (m.status === 'conflict' && m.precedence && !ro) {
        body.push(h`<div class="p-data-insp__choices" role="group" aria-label="Which source wins"><p class="p-data-insp__label">Which source wins?</p>${m.precedence.map(function (p, i) {
          return h`<button type="button" class="${'p-data-choice' + (i === 0 ? ' is-recommended' : '')}" data-action="data-resolve" data-map="${m.id}" data-precedence="${p.value}"><span class="p-data-choice__label">${p.label}</span><span class="p-data-choice__help">${p.help}</span></button>`;
        })}${m.rule ? h`<p class="p-data-insp__note">${icon('shield', { size: 14 })}<span>${m.rule}</span></p>` : ''}</div>`);
      }
      if (!ro) {
        if (m.status === 'suggested') foot.push(ui().button({ label: 'Remove', variant: 'tertiary', size: 'sm', action: 'data-map-remove', data: { map: m.id } }), ui().button({ label: 'Accept', icon: 'check', variant: 'primary', size: 'sm', action: 'data-map-accept', data: { map: m.id } }));
        else if (m.status === 'confirmed') foot.push(ui().button({ label: 'Remove mapping', variant: 'tertiary', size: 'sm', action: 'data-map-remove', data: { map: m.id } }));
      }
    } else if (sel.kind === 'field') {
      var f = DM.sourceField(c, sel.id);
      if (!f) return '';
      var st = DM.fieldStates(ctx.sys, c)[sel.id] || {};
      var u = arr(c.map.unmapped).filter(function (x) { return x.field === sel.id; })[0];
      title = f.label; sub = DM.refLabel(c, sel.id);
      body.push(h`<dl class="p-data-insp__dl"><div><dt>Type</dt><dd>${f.type}${f.pii ? ' · personal data' : ''}</dd></div><div><dt>Status</dt><dd>${st.state === 'unmapped' ? 'Not mapped yet' : (st.state === 'not-needed' ? 'Not needed' : (st.all || []).length + ' mapping' + ((st.all || []).length === 1 ? '' : 's'))}</dd></div></dl>`);
      if (f.samples) body.push(h`<div><p class="p-data-insp__label">Sample values</p><ul class="p-data-insp__vals">${f.samples.map(function (v) { return h`<li class="p-data-mono">${v || '(empty)'}</li>`; })}</ul></div>`);
      (st.all || []).forEach(function (mm) { body.push(h`<button type="button" class="p-data-insp__link" data-action="data-select" data-kind="mapping" data-id="${mm.id}">${icon('arrow-right', { size: 14 })}<span>${DM.refLabel(c, mm.to)}</span></button>`); });
      if (st.state === 'unmapped' && u) {
        body.push(h`<p class="p-data-insp__why">${icon('sparkles', { size: 14 })}<span>${u.why}</span></p>`);
        if (!ro) foot.push(ui().button({ label: 'Not needed', variant: 'tertiary', size: 'sm', action: 'data-not-needed', data: { ref: sel.id } }), u.suggest ? ui().button({ label: 'Map to ' + DM.refLabel(c, u.suggest) + ' (' + u.confidence + '%)', icon: 'check', variant: 'primary', size: 'sm', action: 'data-connect', data: { from: sel.id, to: u.suggest } }) : '');
      } else if (st.state === 'not-needed' && !ro) foot.push(ui().button({ label: 'Undo not needed', variant: 'tertiary', size: 'sm', action: 'data-undo-not-needed', data: { ref: sel.id } }));
    } else {
      var tf = DM.targetField(c, sel.id);
      if (!tf) return '';
      var r = arr(c.map.required).filter(function (x) { return x.field === sel.id; })[0];
      var prov = DM.provenance(ctx.sys, DM.splitRef(sel.id).node, DM.splitRef(sel.id).field, c);
      title = tf.label; sub = DM.refLabel(c, sel.id);
      body.push(h`<dl class="p-data-insp__dl"><div><dt>Type</dt><dd>${tf.type}${tf.required ? ' · required' : ''}</dd></div><div><dt>Gets its value from</dt><dd>${prov.kind === 'mapped' ? prov.refs.map(function (x) { return DM.refLabel(c, x); }).join(', ') : (prov.note || 'No source yet')}</dd></div></dl>`);
      if (r && prov.kind === 'none') {
        body.push(h`<div class="p-data-fact" data-tone="warning"><span class="p-data-fact__icon" aria-hidden="true">${icon('alert-triangle', { size: 16 })}</span><div><p class="p-data-fact__title">Required, with no source</p><p class="p-data-fact__body">${r.why}</p></div></div>`);
        if (!ro) foot.push(ui().button({ label: r.ruleLabel || 'Apply a rule', icon: 'shield', variant: 'primary', size: 'sm', action: 'data-required-rule', data: { ref: sel.id } }));
      } else if (r && prov.kind === 'rule' && !ro) foot.push(ui().button({ label: 'Undo rule', variant: 'tertiary', size: 'sm', action: 'data-required-undo', data: { ref: sel.id } }));
    }
    return h`<aside class="d-inspector p-data-insp" data-tour="mapping-inspector" aria-label="Mapping details">
      <div class="d-inspector__head"><div class="d-inspector__titles"><h2 class="d-inspector__title">${title}</h2><span class="d-inspector__sub p-data-mono">${sub}</span></div>
        <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="data-select-clear" aria-label="Close details" title="Close">${icon('x')}</button></div>
      <div class="d-inspector__body">${body}</div>
      ${foot.length ? h`<div class="d-inspector__foot">${foot}</div>` : ''}
    </aside>`;
  }
  function mapToolbar(ctx) {
    var n = DM.counts(ctx.sys);
    var ro = approved(ctx);
    return h`<div class="p-data-toolbar">
      <div class="p-data-stats" role="list">
        <span class="p-data-stat" role="listitem" data-tone="success">${icon('check-circle', { size: 14 })}<strong>${n.mapped}</strong><span>of ${n.total} mapped</span></span>
        <span class="p-data-stat" role="listitem" data-tone="ai">${icon('sparkles', { size: 14 })}<strong>${n.suggested}</strong><span>AI suggestions</span></span>
        <span class="p-data-stat" role="listitem" data-tone="${n.conflicts ? 'danger' : 'neutral'}">${icon('alert-triangle', { size: 14 })}<strong>${n.conflicts}</strong><span>${n.conflicts === 1 ? 'conflict' : 'conflicts'}</span></span>
        <span class="p-data-stat" role="listitem" data-tone="${n.unmapped + n.requiredOpen ? 'warning' : 'neutral'}">${icon('inbox', { size: 14 })}<strong>${n.unmapped + n.requiredOpen}</strong><span>need a decision</span></span>
      </div>
      <span class="p-data-toolbar__spacer"></span>
      ${n.conflicts ? ui().button({ label: 'Resolve the conflict', icon: 'alert-triangle', variant: 'tertiary', size: 'sm', action: 'data-next-conflict' }) : ''}
      ${!ro && n.highConf ? ui().button({ label: 'Accept all ≥90% (' + n.highConf + ')', icon: 'check', variant: 'secondary', size: 'sm', action: 'data-accept-high' }) : ''}
    </div>`;
  }
  function renderMapping(ctx) {
    var s0 = simState(ctx, 'The field mapping'); if (s0) return s0;
    if (!slice(ctx).matched) {
      return h`<div class="p-data-match">${matchRunning(ctx) ? ui().agentCard({ job: AIAE.jobs.get(ctx.sys, 'data.match'), sys: ctx.sys }) : ui().emptyState({ illustration: 'sources', boxed: true, title: 'Match your fields', body: 'AIAE compares the field lists of your sources with the lead nurturing data model and suggests a mapping for each field.', actions: [ui().button({ label: 'Match fields', icon: 'sparkles', variant: 'primary', action: 'data-match' })] })}</div>${gateBar(ctx)}`;
    }
    var c = lib(ctx);
    return h`<div class="p-data-mapping">
      ${mapToolbar(ctx)}
      <div class="p-data-map-host" data-map-host></div>
      ${ui().whatToCheck((c.whatToCheck && c.whatToCheck.mapping) || [], { className: 'p-data-wtc' })}
      ${gateBar(ctx)}
    </div>`;
  }
  function mountMapping(ctx, el) {
    var host = el.querySelector('[data-map-host]');
    if (!host || !AIAE.widgets.mapping) return;
    var data = mapData(ctx);
    var insp = inspector(ctx);
    var sig = JSON.stringify(data) + '|' + String(insp) + '|' + host.clientWidth;
    if (host.__sig === sig && host.__mapping) return;
    host.__sig = sig;
    var m = AIAE.widgets.mapping.render(host, data, {
      id: 'p-data-map-' + ctx.sys.id, label: 'Field mapping: sources to the lead nurturing data model', tour: 'mapping-canvas', trayTour: 'unmapped-tray',
      inspectorInset: insp ? 380 : 0,
      compatible: function (a, b) { return DM.compatible(lib(AIAE.ctx()), a, b) ? true : 'Different kind of value'; },
      onSelect: function (kind, id) { ui$.sel = { kind: kind, id: id }; AIAE.ctx().rerender(); },
      onToggleNode: function (id) { ui$.collapsed[id] = !ui$.collapsed[id]; AIAE.ctx().rerender(); },
      onConnect: function (from, to) {
        var cx = AIAE.ctx(); var made = null;
        commit(cx, 'Mapping drawn', function (sys) { made = DM.connect(sys, from, to); });
        if (made) { ui$.sel = { kind: 'mapping', id: made.id }; ui().toast({ tone: 'success', text: 'Mapped ' + from.split('.').pop() + ' to ' + DM.refLabel(lib(cx), to) + '.' }); }
      }
    });
    host.__mapping = m;
    var canvas = host.querySelector('.p-data-map__canvas');
    if (insp && canvas) {
      canvas.insertAdjacentHTML('beforeend', String(insp));
      if (m && m.focus && ui$.sel) { try { m.focus(ui$.sel.kind, ui$.sel.id); } catch (e) { /* not on canvas */ } }
    }
  }

  /* ------------------------------------------------------------ flow view */
  var STAGE_LABEL = { capture: 'Capture', match: 'Match', consent: 'Consent check', routing: 'Journey', nurture: 'Nurture', priority: 'Priority', handoff: 'Handoff' };
  function flowSpec(ctx) {
    var fl = lib(ctx).flow || {};
    var keys = Object.keys(fl.stages || {});
    var cards = [], edges = [], prevSys = null;
    keys.forEach(function (k, si) {
      var stg = fl.stages[k];
      var ids = { src: [], sys: [], dst: [] };
      arr(stg.cards).forEach(function (cd, i) {
        var id = k + '-' + i;
        ids[cd.lane] = ids[cd.lane] || [];
        ids[cd.lane].push(id);
        cards.push({ id: id, lane: cd.lane, stage: k, title: cd.title, body: cd.body, tone: cd.tone || 'step', req: cd.req, tags: [] });
      });
      ids.src.forEach(function (a) { if (ids.sys[0]) edges.push({ from: a, to: ids.sys[0], kind: 'data' }); });
      if (ids.sys[0] && prevSys) edges.push({ from: prevSys, to: ids.sys[0], kind: 'control', label: k === 'routing' && fl.stages.consent ? (fl.stages.consent.edgeLabel || '') : '' });
      ids.dst.forEach(function (b) { if (ids.sys[0]) edges.push({ from: ids.sys[0], to: b, kind: 'data' }); });
      if (ids.sys.length) prevSys = ids.sys[ids.sys.length - 1];
      void si;
    });
    return { lanes: arr(fl.lanes), stages: keys.map(function (k, i) { return { id: k, label: STAGE_LABEL[k] || k, n: i + 1 }; }), cards: cards, edges: edges, keys: keys, fl: fl };
  }
  function renderFlow(ctx) {
    var s0 = simState(ctx, 'The lead flow'); if (s0) return s0;
    var c = lib(ctx);
    var sp = flowSpec(ctx);
    return h`<div class="p-data-flow">
      <section class="p-data-panel p-data-flow__panel" aria-labelledby="p-data-flow-h">
        <div class="p-data-panel__head"><h2 class="p-data-panel__title" id="p-data-flow-h">One lead, end to end</h2>${ui().marketTag(ctx.sys.market)}</div>
        <p class="p-data-panel__lead">Which data each step of the lead flow reads and writes. ${sp.fl.everyStep || ''}</p>
        <div class="p-data-flow__host" data-flow-host data-tour="lead-flow"></div>
      </section>
      <section class="p-data-steps" aria-label="Data used by each step">${sp.keys.map(function (k, i) {
        var stg = sp.fl.stages[k];
        return h`<article class="p-data-step">
          <header class="p-data-step__head"><span class="p-data-step__n">${i + 1}</span><h3 class="p-data-step__title">${STAGE_LABEL[k] || k}</h3></header>
          <p class="p-data-step__does">${stg.does}</p>
          <dl class="p-data-step__io">
            <div><dt>Reads</dt><dd>${arr(stg.reads).map(function (r) { return h`<span class="p-data-ref">${DM.refLabel(c, r)}</span>`; })}</dd></div>
            <div><dt>Writes</dt><dd>${arr(stg.writes).map(function (r) { return h`<span class="p-data-ref is-target">${DM.refLabel(c, r)}</span>`; })}</dd></div>
          </dl>
          ${arr(stg.rules).length ? h`<ul class="p-data-step__rules">${stg.rules.map(function (r) { return h`<li>${icon('shield', { size: 12 })}<span>${r}</span></li>`; })}</ul>` : ''}
        </article>`;
      })}</section>
      ${gateBar(ctx)}
    </div>`;
  }
  function mountFlow(ctx, el) {
    var host = el.querySelector('[data-flow-host]');
    if (!host || !AIAE.widgets.flowLanes) return;
    var sp = flowSpec(ctx);
    var sig = JSON.stringify([sp.cards, sp.edges]) + host.clientWidth;
    if (host.__sig === sig) return;
    host.__sig = sig;
    if (host.__fl && host.__fl.destroy) host.__fl.destroy();
    host.__fl = AIAE.widgets.flowLanes.render(host, { lanes: sp.lanes, stages: sp.stages, cards: sp.cards, edges: sp.edges, orientation: 'auto', breakpoint: 960, label: 'Lead flow with data sources and destinations' });
  }

  /* ------------------------------------------------------------ model view */
  var PROV_TITLE = { mapped: 'From ', rule: 'Set by a rule: ', derived: 'Worked out: ', system: 'Set by the system', ref: 'Reference list: ', none: 'No source yet' };
  function entities(ctx) {
    var c = lib(ctx), s = slice(ctx);
    var rev = s.revision;
    return arr(c.entities).map(function (e) {
      var fields = arr(e.fields).map(function (f) {
        var p = DM.provenance(ctx.sys, e.id, f.id, c);
        var text = p.kind === 'mapped' ? p.refs.map(function (r) { return DM.refLabel(c, r); }).join(', ') : (p.note || '');
        var ch = rev && arr(rev.changed).filter(function (x) { return x.entity === e.id && x.field === f.id; })[0];
        return { id: f.id, label: f.label, type: f.type, pk: f.pk, fk: f.fk, pii: f.pii, prov: { kind: p.kind, text: text, title: (PROV_TITLE[p.kind] || '') + (p.kind === 'system' || p.kind === 'none' ? '' : text) }, diff: ch ? 'changed' : null, diffTitle: ch ? ch.before + ' → ' + ch.after : null };
      });
      if (rev) arr(rev.added).filter(function (a) { return a.entity === e.id; }).forEach(function (a) {
        var i = fields.map(function (x) { return x.id; }).indexOf(a.after);
        fields.splice(i + 1, 0, { id: a.field.id, label: a.field.label, type: a.field.type, prov: { kind: 'derived', text: a.field.provNote || '', title: a.field.provNote || '' }, diff: 'added', diffTitle: 'Added in this revision' });
      });
      return { id: e.id, title: e.title, tech: e.tech || e.id, icon: e.icon, col: e.col, fields: fields };
    });
  }
  function protectionPanel(ctx) {
    var c = lib(ctx), s = slice(ctx), n = DM.counts(ctx.sys), ro = approved(ctx);
    return h`<section class="p-data-panel p-data-prot" data-tour="protection" aria-labelledby="p-data-prot-h">
      <div class="p-data-panel__head"><h2 class="p-data-panel__title" id="p-data-prot-h">Data protection</h2>${ui().marketTag(ctx.sys.market)}<span class="p-data-prot__count">${n.protectionChecked} of ${n.protectionTotal} checked</span></div>
      <ul class="p-data-prot__list">${arr(c.protection).map(function (p) {
        var on = !!s.protection[p.id];
        return h`<li class="${'p-data-prot__item' + (on ? ' is-on' : '')}">
          <span class="p-data-prot__icon" aria-hidden="true">${icon(p.icon || 'shield', { size: 16 })}</span>
          <div class="p-data-prot__text"><p class="p-data-prot__title">${p.title}</p><p class="p-data-prot__detail">${p.detail}</p></div>
          ${ro ? (on ? ui().statusChip({ label: 'Checked', tone: 'success', icon: 'check' }) : '') : ui().button({ label: on ? 'Checked' : 'Mark checked', icon: on ? 'check' : null, variant: on ? 'tertiary' : 'secondary', size: 'sm', action: 'data-protect', data: { prot: p.id, on: on ? '0' : '1' }, className: on ? 'p-data-prot__btn is-on' : 'p-data-prot__btn' })}
        </li>`;
      })}</ul>
      ${c.complianceNote ? h`<p class="p-data-prot__note">${icon('info', { size: 14 })}<span>${c.complianceNote}</span></p>` : ''}
    </section>`;
  }
  function erdDetail(ctx) {
    if (!ui$.erdSel) return '';
    var c = lib(ctx);
    var e = DM.entityOf(c, ui$.erdSel.entity), f = e && DM.targetField(c, ui$.erdSel.entity + '.' + ui$.erdSel.field);
    if (!f) return '';
    var p = DM.provenance(ctx.sys, e.id, f.id, c);
    var where = p.kind === 'mapped' ? p.refs.map(function (r) { return DM.refLabel(c, r); }).join(', ') : (p.note || 'No source yet');
    return h`<aside class="p-data-erd-detail" aria-label="Field details">
      <div class="p-data-erd-detail__head"><div><p class="p-data-erd-detail__title">${e.title} · ${f.label}</p><p class="p-data-erd-detail__sub p-data-mono">${e.id}.${f.id}</p></div>
      <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="data-erd-clear" aria-label="Close field details" title="Close">${icon('x')}</button></div>
      <dl class="p-data-insp__dl"><div><dt>Type</dt><dd>${f.type}${f.pk ? ' · key' : ''}${f.pii ? ' · personal data' : ''}</dd></div><div><dt>Gets its value from</dt><dd>${where}</dd></div></dl>
    </aside>`;
  }
  function renderModel(ctx) {
    var s0 = simState(ctx, 'The data model'); if (s0) return s0;
    var c = lib(ctx), s = slice(ctx);
    return h`<div class="p-data-model">
      ${s.revision ? ui().banner({ tone: 'ai', title: 'Revised by AIAE', body: s.revision.note }) : ''}
      <div class="p-data-toolbar">
        <div class="p-data-seg" role="group" aria-label="Names shown">
          ${ui().button({ label: 'Business names', variant: ui$.erdView === 'business' ? 'secondary' : 'tertiary', size: 'sm', action: 'data-erd-view', data: { v: 'business' }, className: ui$.erdView === 'business' ? 'is-active' : '' })}
          ${ui().button({ label: 'Technical names', variant: ui$.erdView === 'technical' ? 'secondary' : 'tertiary', size: 'sm', action: 'data-erd-view', data: { v: 'technical' }, className: ui$.erdView === 'technical' ? 'is-active' : '' })}
        </div>
        <span class="p-data-toolbar__spacer"></span>
        <span class="p-data-toolbar__meta">${U.plural(arr(c.entities).length, 'record')} · ${U.plural(arr(c.relations).length, 'link')}</span>
      </div>
      <div class="p-data-model__grid">
        <div class="p-data-erd-host" data-erd-host></div>
        <div class="p-data-model__rail">${protectionPanel(ctx)}${ui().whatToCheck((c.whatToCheck && c.whatToCheck.model) || [], { className: 'p-data-wtc' })}</div>
      </div>
      ${gateBar(ctx)}
    </div>`;
  }
  function mountModel(ctx, el) {
    var host = el.querySelector('[data-erd-host]');
    if (!host || !AIAE.widgets.erd) return;
    var ents = entities(ctx), det = erdDetail(ctx);
    var sig = JSON.stringify(ents) + ui$.erdView + String(det) + host.clientWidth;
    if (host.__sig === sig) return;
    host.__sig = sig;
    AIAE.widgets.erd.render(host, ents, {
      view: ui$.erdView, relations: arr(lib(ctx).relations), id: 'p-data-erd-' + ctx.sys.id, tour: 'erd', labels: false,
      selected: ui$.erdSel, detail: det || null,
      onSelect: function (entity, field) { ui$.erdSel = { entity: entity, field: field }; AIAE.ctx().rerender(); }
    });
  }

  /* ------------------------------------------------------------ actions */
  function after(ctx, msg) { if (msg) ui().toast({ tone: 'success', text: msg }); }
  var actions = {
    'data-retry': function (ctx) { window.location.reload(); },
    'data-src-confirm': function (ctx, el) { commit(ctx, 'Source confirmed', function (sys) { DM.confirmSource(sys, el.dataset.src); }); },
    'data-src-unconfirm': function (ctx, el) { commit(ctx, 'Source unconfirmed', function (sys) { DM.unconfirmSource(sys, el.dataset.src); }); },
    'data-src-confirm-all': function (ctx) { commit(ctx, 'All sources confirmed', function (sys) { DM.confirmAll(sys); }); after(ctx, 'All sources confirmed.'); },
    'data-match': function (ctx) { if (AIAE.jobs && AIAE.jobs.start) AIAE.jobs.start(ctx.sys.id, 'data.match'); else commit(ctx, 'Fields matched', function (sys) { DM.state(sys).matched = true; }); },
    'data-select': function (ctx, el) { ui$.sel = { kind: el.dataset.kind, id: el.dataset.id }; ctx.rerender(); },
    'data-select-clear': function (ctx) { ui$.sel = null; ctx.rerender(); },
    'data-map-accept': function (ctx, el) { commit(ctx, 'Mapping accepted', function (sys) { DM.accept(sys, el.dataset.map); }); after(ctx, 'Mapping accepted.'); },
    'data-map-remove': function (ctx, el) { var id = el.dataset.map; commit(ctx, 'Mapping removed', function (sys) { DM.remove(sys, id); }); ui$.sel = null; after(ctx, 'Mapping removed.'); },
    'data-accept-high': function (ctx) { var ids = []; commit(ctx, 'High-confidence mappings accepted', function (sys) { ids = DM.acceptHigh(sys); }); after(ctx, U.plural(ids.length, 'mapping') + ' accepted.'); },
    'data-resolve': function (ctx, el) { commit(ctx, 'Conflict resolved', function (sys) { DM.resolveConflict(sys, el.dataset.map, el.dataset.precedence); }); after(ctx, 'Conflict resolved.'); },
    'data-next-conflict': function (ctx) { var m = DM.mappings(ctx.sys).filter(function (x) { return x.status === 'conflict'; })[0]; if (m) { ui$.sel = { kind: 'mapping', id: m.id }; ctx.rerender(); } },
    'data-connect': function (ctx, el) { var made = null; commit(ctx, 'Mapping added', function (sys) { made = DM.connect(sys, el.dataset.from, el.dataset.to); }); if (made) ui$.sel = { kind: 'mapping', id: made.id }; after(ctx, 'Mapping added.'); },
    'data-not-needed': function (ctx, el) { commit(ctx, 'Marked not needed', function (sys) { DM.markNotNeeded(sys, el.dataset.ref); }); ui$.sel = null; },
    'data-undo-not-needed': function (ctx, el) { commit(ctx, 'Undo not needed', function (sys) { DM.undoNotNeeded(sys, el.dataset.ref); }); },
    'data-required-rule': function (ctx, el) { commit(ctx, 'Rule applied', function (sys) { DM.decideRequired(sys, el.dataset.ref, 'rule'); }); after(ctx, 'Rule applied.'); },
    'data-required-undo': function (ctx, el) { commit(ctx, 'Rule undone', function (sys) { DM.undoRequired(sys, el.dataset.ref); }); },
    'data-protect': function (ctx, el) { commit(ctx, 'Data protection item', function (sys) { DM.setProtection(sys, el.dataset.prot, el.dataset.on === '1'); }); },
    'data-erd-view': function (ctx, el) { ui$.erdView = el.dataset.v === 'technical' ? 'technical' : 'business'; ctx.rerender(); },
    'data-erd-clear': function (ctx) { ui$.erdSel = null; ctx.rerender(); }
  };

  function viewStatus(key) {
    return function (ctx) {
      var n = DM.counts(ctx.sys);
      if (key === 'sources') return n.sourcesConfirmed === n.sourcesTotal ? 'done' : 'current';
      if (key === 'mapping') return n.done ? 'done' : 'available';
      if (key === 'model') return n.protectionChecked === n.protectionTotal ? 'done' : 'available';
      return 'available';
    };
  }

  AIAE.page('data', {
    stage: 'data', requiresSystem: true, layout: 'dashboard',
    title: function (ctx, view) {
      return { sources: 'Confirm your data sources', mapping: 'Map your fields', flow: 'See the data in your lead flow', model: 'Check the data model' }[view] || 'Data design';
    },
    subtitle: function (ctx, view) {
      if (!ctx.sys) return '';
      var n = DM.counts(ctx.sys);
      if (approved(ctx)) return 'The data design is approved and locked. Design is unlocked.';
      if (view === 'sources') return 'AIAE found ' + U.plural(n.sourcesTotal, 'system') + ' from your documents. Confirm what really exists before mapping.';
      if (view === 'mapping') return n.mapped + ' of ' + n.total + ' fields mapped. Check the AI suggestions, resolve the conflict and decide what is left.';
      if (view === 'flow') return 'Follow one lead from the form to sales and see which data each step uses.';
      return 'Every field has a source, a rule or a clear reason. Confirm the data protection items with Compliance.';
    },
    headerActions: function (ctx) {
      if (!ctx.sys || ctx.sim) return '';
      var art = AIAE.lifecycle.artifact(ctx.sys, 'art-data-mapping');
      return art ? ui().statusChip(art.status === 'approved' ? 'approved' : { label: 'Draft · Version ' + (art.version || 1), tone: 'ai' }) : '';
    },
    views: {
      sources: { label: 'Sources', layout: 'dashboard', render: renderSources, status: viewStatus('sources') },
      mapping: { label: 'Mapping', layout: 'canvas', render: renderMapping, mount: mountMapping, update: mountMapping, status: viewStatus('mapping') },
      flow: { label: 'Lead flow', layout: 'canvas', render: renderFlow, mount: mountFlow, update: mountFlow, status: viewStatus('flow') },
      model: { label: 'Data model', layout: 'canvas', render: renderModel, mount: mountModel, update: mountModel, status: viewStatus('model') }
    },
    defaultView: function (ctx) {
      if (!ctx.sys) return 'sources';
      var n = DM.counts(ctx.sys);
      if (n.sourcesConfirmed < n.sourcesTotal) return 'sources';
      if (!n.done) return 'mapping';
      return 'model';
    },
    actions: actions,
    onLeave: function () { ui$.sel = null; ui$.erdSel = null; }
  });
})();
