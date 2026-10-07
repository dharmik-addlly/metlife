/* AIAE Lead Nurturing — widgets/erd.js. Owner: package B3.
 * Entity-relationship diagram for the data model (design_visual_system.md §4e) on the shared diagram engine.
 *
 *   var e = AIAE.widgets.erd.render(el, entities, opts)
 *   entities = [{id, title, tech, icon, col:0|1|2, fields:[{id, label, type, pk, fk, pii, prov:{kind:'mapped'|'rule'|'derived'|'system'|'ref'|'none', text, title},
 *                diff:'added'|'changed'|null, diffTitle}]}]
 *   opts = { view:'business'|'technical', relations:[{from:'entity.field', to:'entity.field', card:'many-one'|'zero-one'|'one-one', label}],
 *            id, width, labels:boolean, tour, selected:{entity, field}, detail:SafeHTML (overlay card), onSelect(entityId, fieldId) }
 *   e.diagram · e.destroy()
 * Cards: business title + technical name, PK key / FK link icons, type chips, lock for personal data, amber "No source" chip,
 * provenance in each row's tooltip and in the detail card. Relations are orthogonal, anchored to the exact FK and PK rows,
 * with crow's-foot ends (one = bar, many = three prongs, zero-or-one = circle + bar) and a plain sentence on hover.
 * Classes p-data-erd-*. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  function ui() { return AIAE.ui || {}; }
  function icon(n, o) { return ui().icon ? ui().icon(n, o) : raw(''); }
  function toArr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  function n1(v) { return Math.round(v * 10) / 10; }
  var G = { cardW: 264, gapMin: 64, gapMax: 180, margin: 16, top: 20, head: 52, row: 28, pad: 8, vgap: 28 };
  var TYPE_LABEL = { text: 'text', email: 'email', phone: 'phone', url: 'url', code: 'code', id: 'id', time: 'time', date: 'date', bool: 'yes/no', int: 'number' };

  function layout(entities, width) {
    var avail = Math.max(0, (width || 0) - 34);
    var gap = Math.max(G.gapMin, Math.min(G.gapMax, Math.floor((avail - G.margin * 2 - G.cardW * 3) / 2)));
    var colX = [G.margin, G.margin + G.cardW + gap, G.margin + (G.cardW + gap) * 2];
    var cols = [[], [], []];
    entities.forEach(function (e) { cols[Math.max(0, Math.min(2, e.col || 0))].push(e); });
    var heights = cols.map(function (list) { return list.reduce(function (s, e) { return s + G.head + e.fields.length * G.row + G.pad; }, 0) + Math.max(0, list.length - 1) * G.vgap; });
    var maxH = Math.max.apply(null, heights.concat([200]));
    var pos = {};
    cols.forEach(function (list, ci) {
      var y = G.top + (maxH - heights[ci]) / 2;
      list.forEach(function (e) {
        var hgt = G.head + e.fields.length * G.row + G.pad;
        pos[e.id] = { x: colX[ci], y: Math.round(y), w: G.cardW, h: hgt, col: ci, rows: {} };
        e.fields.forEach(function (f, i) { pos[e.id].rows[f.id] = Math.round(y) + G.head + i * G.row + G.row / 2; });
        y += hgt + G.vgap;
      });
    });
    return { w: colX[2] + G.cardW + G.margin, h: G.top + maxH + G.top + 8, pos: pos, gap: gap, colX: colX };
  }
  function split(ref) { var i = String(ref).indexOf('.'); return { e: String(ref).slice(0, i), f: String(ref).slice(i + 1) }; }

  function relationsSvg(rels, L, opts) {
    var D = W.diagram;
    var parts = [], labels = [];
    var tracks = {};
    var ends = {};
    var prepared = rels.map(function (r) {
      var a = split(r.from), b = split(r.to);
      var pa = L.pos[a.e], pb = L.pos[b.e];
      if (!pa || !pb || pa.rows[a.f] === undefined || pb.rows[b.f] === undefined) return null;
      var right = pa.col < pb.col;                 // child is left of its parent
      var sx = right ? pa.x + pa.w : pa.x, ex = right ? pb.x : pb.x + pb.w;
      if (pa.col === pb.col) { sx = pa.x + pa.w; ex = pb.x + pb.w; }
      return { r: r, a: a, b: b, sx: sx, sy: pa.rows[a.f], ex: ex, ey: pb.rows[b.f], right: right, same: pa.col === pb.col, gapKey: Math.min(pa.col, pb.col) + '-' + (right ? 'r' : 'l') };
    }).filter(Boolean);
    /* spread lines that end on the same row, and give parallel vertical runs their own track */
    prepared.forEach(function (p) { var k = p.b.e + '.' + p.b.f + (p.right ? 'L' : 'R'); (ends[k] = ends[k] || []).push(p); });
    Object.keys(ends).forEach(function (k) {
      var list = ends[k].sort(function (x, y) { return x.sy - y.sy; });
      list.forEach(function (p, i) { p.ey += (i - (list.length - 1) / 2) * Math.min(6, 18 / Math.max(1, list.length)); });
    });
    prepared.forEach(function (p) { (tracks[p.gapKey] = tracks[p.gapKey] || []).push(p); });
    Object.keys(tracks).forEach(function (k) {
      var list = tracks[k].sort(function (x, y) { return Math.abs(x.ey - x.sy) - Math.abs(y.ey - y.sy); });
      list.forEach(function (p, i) { p.track = (i - (list.length - 1) / 2) * 10; });
    });
    prepared.forEach(function (p) {
      var midX;
      if (p.same) midX = Math.max(p.sx, p.ex) + 28;
      else midX = (p.sx + p.ex) / 2 + (p.track || 0);
      var pts = [{ x: p.sx, y: p.sy }, { x: midX, y: p.sy }, { x: midX, y: p.ey }, { x: p.ex, y: p.ey }];
      var d = D.roundedPath(pts, 8);
      var dirS = p.right || p.same ? 1 : -1;           // pointing away from the child card
      var dirE = p.same ? 1 : (p.right ? -1 : 1);      // pointing away from the parent card
      var card = p.r.card || 'many-one';
      var childEnd = card === 'zero-one' ? zeroOne(p.sx, p.sy, dirS) : (card === 'one-one' ? bar(p.sx, p.sy, dirS, 8) : many(p.sx, p.sy, dirS));
      var parentEnd = bar(p.ex, p.ey, dirE, 8) + bar(p.ex, p.ey, dirE, 12);
      var key = p.r.from + '>' + p.r.to;
      parts.push('<g class="p-data-erd-rel" data-rel="' + esc(key) + '"><path class="p-data-erd-rel__under" d="' + esc(d) + '"/><path class="p-data-erd-rel__line" d="' + esc(d) + '"/><path class="p-data-erd-rel__mark" d="' + esc(childEnd + parentEnd) + '"/>' +
        '<path class="p-data-erd-rel__hit" d="' + esc(d) + '" data-node="rel"><title>' + esc(p.r.label || '') + '</title></path></g>');
      if (opts.labels && p.r.label) labels.push(h`<span class="p-data-erd-rlabel" style="--x:${n1(midX)}px;--y:${n1((p.sy + p.ey) / 2)}px">${p.r.label}</span>`);
    });
    return { svg: '<svg class="d-edges p-data-erd-rels" width="' + L.w + '" height="' + L.h + '" viewBox="0 0 ' + L.w + ' ' + L.h + '" aria-hidden="true" focusable="false">' + parts.join('') + '</svg>', labels: labels };
  }
  function bar(x, y, dir, off) { var bx = x + dir * off; return 'M' + n1(bx) + ' ' + n1(y - 6) + ' L' + n1(bx) + ' ' + n1(y + 6) + ' '; }
  function many(x, y, dir) { var px = x + dir * 13; return 'M' + n1(px) + ' ' + n1(y) + ' L' + n1(x) + ' ' + n1(y - 7) + ' M' + n1(px) + ' ' + n1(y) + ' L' + n1(x) + ' ' + n1(y) + ' M' + n1(px) + ' ' + n1(y) + ' L' + n1(x) + ' ' + n1(y + 7) + ' ' + bar(x, y, dir, 17); }
  function zeroOne(x, y, dir) { var cx = x + dir * 18; return bar(x, y, dir, 8) + 'M' + n1(cx + 4) + ' ' + n1(y) + ' A4 4 0 1 0 ' + n1(cx - 4) + ' ' + n1(y) + ' A4 4 0 1 0 ' + n1(cx + 4) + ' ' + n1(y) + ' '; }

  function cardHtml(e, p, view, sel) {
    var tech = view === 'technical';
    return h`<section class="p-data-erd-card" data-entity="${e.id}" data-node style="--x:${p.x}px;--y:${p.y}px;--w:${p.w}px;--h:${p.h}px" aria-label="${e.title} (${e.tech}), ${U.plural(e.fields.length, 'field')}">
      <header class="p-data-erd-card__head">
        <span class="p-data-erd-card__icon" aria-hidden="true">${icon(e.icon || 'table', { size: 16 })}</span>
        <span class="p-data-erd-card__titles">${tech ? h`<span class="p-data-erd-card__title p-data-erd-mono">${e.tech}</span><span class="p-data-erd-card__sub" data-min-px="12">${e.title}</span>` : h`<span class="p-data-erd-card__title">${e.title}</span><span class="p-data-erd-card__sub p-data-erd-mono" data-min-px="12">${e.tech}</span>`}</span>
        <span class="p-data-erd-card__count" data-min-px="12">${e.fields.length}</span>
      </header>
      <div class="p-data-erd-card__rows">${e.fields.map(function (f) {
        var isSel = sel && sel.entity === e.id && sel.field === f.id;
        var none = f.prov && f.prov.kind === 'none';
        var key = f.pk ? icon('key', { size: 13, label: 'Primary key' }) : (f.fk ? icon('link', { size: 13, label: 'Links to ' + f.fk }) : '');
        var tip = (tech ? f.label : f.id) + ' · ' + (TYPE_LABEL[f.type] || f.type) + (f.prov && f.prov.title ? ' · ' + f.prov.title : '') + (f.diffTitle ? ' · ' + f.diffTitle : '');
        var aria = f.label + ' (' + f.id + '), ' + (TYPE_LABEL[f.type] || f.type) + (f.pk ? ', primary key' : '') + (f.fk ? ', links to ' + f.fk : '') + (f.pii ? ', personal data' : '') + (f.prov && f.prov.title ? ', ' + f.prov.title : '') + (f.diff ? ', ' + f.diff : '');
        return h`<div class="${'p-data-erd-row' + (f.diff ? ' is-' + f.diff : '') + (none ? ' is-nosource' : '') + (f.pk ? ' is-pk' : '')}" role="button" tabindex="${isSel ? '0' : '-1'}" data-entity="${e.id}" data-field="${f.id}" data-handled title="${tip}" aria-label="${aria}"${raw(isSel ? ' aria-current="true"' : '')}>
          <span class="p-data-erd-row__key" aria-hidden="true">${f.diff === 'added' ? icon('plus', { size: 13 }) : key}</span>
          <span class="${'p-data-erd-row__label' + (tech ? ' p-data-erd-mono' : '')}">${tech ? f.id : f.label}</span>
          ${f.diff === 'changed' ? h`<span class="p-data-erd-chip is-changed" data-min-px="12">Changed</span>` : ''}
          ${none ? h`<span class="p-data-erd-chip is-warn" data-min-px="12">No source</span>` : h`<span class="p-data-erd-type" data-min-px="12">${TYPE_LABEL[f.type] || f.type}</span>`}
          ${f.pii ? h`<span class="p-data-erd-row__pii" title="Personal data">${icon('lock', { size: 12, label: 'Personal data' })}</span>` : h`<span class="p-data-erd-row__pii" aria-hidden="true"></span>`}
        </div>`;
      })}</div>
    </section>`;
  }

  function render(el, entities, opts) {
    if (!el) return null;
    opts = opts || {};
    entities = toArr(entities);
    if (el.__erd && typeof el.__erd.destroy === 'function') el.__erd.destroy();
    var width = opts.width || el.clientWidth || 1000;
    var L = layout(entities, width);
    var rel = relationsSvg(toArr(opts.relations), L, opts);
    var view = opts.view === 'technical' ? 'technical' : 'business';
    var world = h`${raw(rel.svg)}${entities.map(function (e) { return cardHtml(e, L.pos[e.id], view, opts.selected); })}${rel.labels.length ? h`<div class="p-data-erd-rlabels" aria-hidden="true">${rel.labels}</div>` : ''}`;
    var minScale = opts.minScale || 0.93, pad = 16;
    var fit = Math.max(minScale, Math.min(1, (width - 2 - pad * 2) / L.w));
    var canvasH = Math.max(420, Math.round(L.h * fit + pad * 2));
    el.classList.add('p-data-erd');
    el.innerHTML = String(h`<div class="p-data-erd__canvas" data-view="${view}"${raw(opts.tour ? ' data-tour="' + esc(opts.tour) + '"' : '')} style="--canvas-h:${canvasH}px"></div>`);
    var host = el.querySelector('.p-data-erd__canvas');
    var d = W.diagram.create(host, { width: L.w, height: L.h, minScale: minScale, maxScale: 1.5, padding: pad, fit: true, id: opts.id || null, label: opts.label || 'Data model diagram', content: world });
    host.insertAdjacentHTML('beforeend', String(h`<div class="d-legend d-legend--overlay p-data-erd-legend" role="group" aria-label="Legend">
      <span class="d-legend__item">${icon('key', { size: 12 })}<span>Key</span></span>
      <span class="d-legend__item">${icon('link', { size: 12 })}<span>Link to another record</span></span>
      <span class="d-legend__item">${icon('lock', { size: 12 })}<span>Personal data</span></span>
      <span class="d-legend__item"><span class="p-data-erd-legend__crow" aria-hidden="true">${raw('<svg width="26" height="14" viewBox="0 0 26 14"><path d="M1 7 H25 M12 7 L25 1 M12 7 L25 13 M9 1 V13" /></svg>')}</span><span>Many</span></span>
    </div>`));
    if (opts.detail) host.insertAdjacentHTML('beforeend', String(opts.detail));
    var worldEl = d.world;
    var rows = Array.prototype.slice.call(worldEl.querySelectorAll('.p-data-erd-row'));
    if (rows.length && !worldEl.querySelector('.p-data-erd-row[tabindex="0"]')) rows[0].setAttribute('tabindex', '0');
    function select(row) { if (row && typeof opts.onSelect === 'function') opts.onSelect(row.getAttribute('data-entity'), row.getAttribute('data-field')); }
    function onClick(ev) { var r = ev.target.closest && ev.target.closest('.p-data-erd-row'); if (r) { ev.stopPropagation(); select(r); } }
    function onKey(ev) {
      var r = ev.target.closest && ev.target.closest('.p-data-erd-row');
      if (!r) return;
      var i = rows.indexOf(r);
      var next = null;
      if (ev.key === 'ArrowDown') next = rows[Math.min(rows.length - 1, i + 1)];
      else if (ev.key === 'ArrowUp') next = rows[Math.max(0, i - 1)];
      else if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); ev.stopPropagation(); select(r); return; }
      if (next) {
        ev.preventDefault(); ev.stopPropagation();
        rows.forEach(function (x) { x.setAttribute('tabindex', x === next ? '0' : '-1'); });
        try { next.focus({ preventScroll: true }); } catch (e) { next.focus(); }
        var p = L.pos[next.getAttribute('data-entity')];
        if (p) d.focusRect({ x: p.x, y: p.rows[next.getAttribute('data-field')] - 14, w: p.w, h: 28 });
      }
    }
    function onOver(ev) {
      var g = ev.target.closest && ev.target.closest('.p-data-erd-rel');
      Array.prototype.forEach.call(worldEl.querySelectorAll('.p-data-erd-rel.is-hot'), function (x) { if (x !== g) x.classList.remove('is-hot'); });
      if (g) g.classList.add('is-hot');
    }
    worldEl.addEventListener('click', onClick);
    worldEl.addEventListener('keydown', onKey);
    worldEl.addEventListener('mouseover', onOver);
    var inst = { el: el, diagram: d, layout: L };
    inst.destroy = function () { worldEl.removeEventListener('click', onClick); worldEl.removeEventListener('keydown', onKey); if (d && d.destroy) d.destroy(); };
    el.__erd = inst;
    return inst;
  }

  W.erd = { render: render, layout: layout };
})();
