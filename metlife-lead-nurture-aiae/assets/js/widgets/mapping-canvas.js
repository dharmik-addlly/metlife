/* AIAE Lead Management — widgets/mapping-canvas.js. Owner: package B3.
 * Visual multi-source field mapping (design_visual_system.md §4b) on the shared diagram engine (pan/zoom/fit).
 *
 *   var m = AIAE.widgets.mapping.render(el, data, opts)
 *   data = { nodes:[{id,title,subtitle,icon,fields:[{ref,id,label,type,pii,state,status,note}],more,moreNote,outOfScope,note,collapsed}],
 *            transforms:[{id,title,rule,req,extra}], targets:[{id,title,tech,icon,fields:[{ref,id,label,tech,type,pii,required,state,status,note}]}],
 *            edges:[{id,from,via:[tId],to,status:'suggested'|'confirmed'|'conflict'|'review',confidence,origin}],
 *            tray:{sources:[{ref,label,system,hint}], targets:[{ref,label,entity,hint}]}, selected:{kind:'mapping'|'field'|'target', id}, dim:{[mapId]:true} }
 *   opts = { id, width, label, tour, trayTour, minScale, inspectorInset, onSelect(kind,id), onConnect(fromRef,toRef), onToggleNode(nodeId),
 *            compatible(fromRef,toRef) → true | 'reason' }
 *   m.diagram (engine instance) · m.focus(kind,id) · m.destroy()
 * Encoding never relies on colour alone: suggested = dashed violet + "AI" badge (confidence on hover), confirmed = solid green,
 * conflict = thicker red + "!" badge; target ports fill or ring to match. Nodes are HTML (real text, focus); edges are one SVG
 * layer under them, aria-hidden. Keyboard: Tab to a field row, ↑/↓ within a lane, → / ← to the connected field, Enter opens it.
 * Drag from a source port (or a "Not mapped yet" chip) to a target port to create a mapping; Esc cancels. Classes p-data-map-*. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  function ui() { return AIAE.ui || {}; }
  function icon(n, o) { return ui().icon ? ui().icon(n, o) : raw(''); }
  function D() { return W.diagram; }
  function toArr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  function n1(v) { return Math.round(v * 10) / 10; }

  var G = { srcW: 268, trW: 248, tgW: 268, gutMin: 88, gutMax: 190, margin: 16, top: 60, gap: 20, head: 48, row: 28, foot: 28, trH: 82, trGap: 18 };
  var TYPE_LABEL = { text: 'text', email: 'email', phone: 'phone', url: 'url', code: 'code', id: 'id', time: 'time', date: 'date', bool: 'yes/no', int: 'number' };
  var STATUS_TEXT = { suggested: 'suggested mapping', confirmed: 'reviewed contract', conflict: 'conflict', review: 'needs review' };
  var RANK = { conflict: 4, review: 3, suggested: 2, confirmed: 1 };

  /* ------------------------------------------------------------ layout */
  function layout(data, width) {
    var avail = Math.max(0, (width || 0) - 32);
    var gut = Math.max(G.gutMin, Math.min(G.gutMax, Math.floor((avail - G.margin * 2 - G.srcW - G.trW - G.tgW) / 2)));
    var X = { src: G.margin, tr: G.margin + G.srcW + gut, tg: G.margin + G.srcW + gut + G.trW + gut };
    var worldW = X.tg + G.tgW + G.margin;
    var pos = { nodes: {}, transforms: {}, targets: {}, ports: {}, rows: {} };
    /* targets in canonical order */
    var y = G.top;
    toArr(data.targets).forEach(function (t) {
      var hgt = G.head + t.fields.length * G.row + 8;
      pos.targets[t.id] = { x: X.tg, y: y, w: G.tgW, h: hgt };
      t.fields.forEach(function (fl, i) {
        var cy = y + G.head + i * G.row + G.row / 2;
        pos.ports[fl.ref] = { x: X.tg, y: cy, side: 'target' };
        pos.rows[fl.ref] = { x: X.tg, y: y + G.head + i * G.row, w: G.tgW, h: G.row };
      });
      y += hgt + G.gap;
    });
    var tgBottom = y;
    /* sources ordered by barycentre of the target ports they reach */
    var edges = toArr(data.edges);
    var order = toArr(data.nodes).map(function (n, i) {
      var ys = [];
      n.fields.forEach(function (fl) { edges.forEach(function (e) { if (e.from === fl.ref && pos.ports[e.to]) ys.push(pos.ports[e.to].y); }); });
      return { n: n, i: i, bc: n.outOfScope ? 1e9 + i : (ys.length ? ys.reduce(function (a, b) { return a + b; }, 0) / ys.length : 1e8 + i) };
    }).sort(function (a, b) { return a.bc - b.bc || a.i - b.i; }).map(function (x) { return x.n; });
    y = G.top;
    order.forEach(function (n) {
      var collapsed = !!n.collapsed;
      var rows = collapsed ? 0 : n.fields.length;
      var hgt = G.head + (collapsed ? G.foot : rows * G.row + (n.more ? G.foot : 0) + (n.note && !collapsed ? G.foot : 0)) + 8;
      pos.nodes[n.id] = { x: X.src, y: y, w: G.srcW, h: hgt, collapsed: collapsed };
      n.fields.forEach(function (fl, i) {
        var off = n.note && !collapsed ? G.foot : 0;
        var cy = collapsed ? y + G.head / 2 : y + G.head + off + i * G.row + G.row / 2;
        pos.ports[fl.ref] = { x: X.src + G.srcW, y: cy, side: 'source', bundled: collapsed };
        if (!collapsed) pos.rows[fl.ref] = { x: X.src, y: y + G.head + off + i * G.row, w: G.srcW, h: G.row };
      });
      y += hgt + G.gap;
    });
    var srcBottom = y;
    /* transforms at the mean height of what they connect, then de-overlapped top-down */
    var want = toArr(data.transforms).map(function (t, i) {
      var ys = [];
      edges.forEach(function (e) {
        if (toArr(e.via).indexOf(t.id) === -1) return;
        if (pos.ports[e.from]) ys.push(pos.ports[e.from].y);
        if (pos.ports[e.to]) ys.push(pos.ports[e.to].y);
      });
      return { t: t, i: i, cy: ys.length ? ys.reduce(function (a, b) { return a + b; }, 0) / ys.length : G.top + 400 + i * 80 };
    }).sort(function (a, b) { return a.cy - b.cy || a.i - b.i; });
    var prev = G.top - G.trGap;
    want.forEach(function (w) {
      var ty = Math.max(w.cy - G.trH / 2, prev + G.trGap);
      pos.transforms[w.t.id] = { x: X.tr, y: ty, w: G.trW, h: G.trH };
      pos.ports[w.t.id + ':in'] = { x: X.tr, y: ty + G.trH / 2 };
      pos.ports[w.t.id + ':out'] = { x: X.tr + G.trW, y: ty + G.trH / 2 };
      prev = ty + G.trH;
    });
    var worldH = Math.max(tgBottom, srcBottom, prev + G.gap) + 24;
    return { X: X, gut: gut, w: worldW, h: worldH, pos: pos };
  }

  /* corridors = vertical gaps between transform nodes (and above / below them) */
  function corridors(L) {
    var list = Object.keys(L.pos.transforms).map(function (k) { return L.pos.transforms[k]; }).sort(function (a, b) { return a.y - b.y; });
    var out = [];
    var top = G.top - 8;
    list.forEach(function (r) { out.push({ y0: top, y1: r.y - 8 }); top = r.y + r.h + 8; });
    out.push({ y0: top, y1: L.h });
    return out.filter(function (c) { return c.y1 - c.y0 >= 10; });
  }
  function crossesTransforms(L, a, b) {
    var rects = Object.keys(L.pos.transforms).map(function (k) { return L.pos.transforms[k]; });
    var c = Math.max(48, 0.45 * Math.abs(b.x - a.x));
    for (var i = 1; i < 24; i++) {
      var t = i / 24, mt = 1 - t;
      var x = mt * mt * mt * a.x + 3 * mt * mt * t * (a.x + c) + 3 * mt * t * t * (b.x - c) + t * t * t * b.x;
      var y = mt * mt * mt * a.y + 3 * mt * mt * t * a.y + 3 * mt * t * t * b.y + t * t * t * b.y;
      for (var j = 0; j < rects.length; j++) {
        var r = rects[j];
        if (x >= r.x - 8 && x <= r.x + r.w + 8 && y >= r.y - 8 && y <= r.y + r.h + 8) return true;
      }
    }
    return false;
  }
  function bez(a, b) { return D().bezier(a, b); }
  function bezPoint(a, b, t) {
    var c = Math.max(48, 0.45 * Math.abs(b.x - a.x)), mt = 1 - t;
    return {
      x: mt * mt * mt * a.x + 3 * mt * mt * t * (a.x + c) + 3 * mt * t * t * (b.x - c) + t * t * t * b.x,
      y: mt * mt * mt * a.y + 3 * mt * mt * t * a.y + 3 * mt * t * t * b.y + t * t * t * b.y
    };
  }
  function worst(list) { var w = null; list.forEach(function (s) { if (!w || (RANK[s] || 0) > (RANK[w] || 0)) w = s; }); return w || 'confirmed'; }

  /* Builds every drawn segment: {key, d, status, maps:[ids], badge:{x,y,kind,text,long}} */
  function segments(data, L) {
    var segs = {};
    var used = {};
    function add(key, d, status, id, badge) {
      var s = segs[key];
      if (!s) { s = segs[key] = { key: key, d: d, statuses: [], maps: [], badge: null }; }
      s.statuses.push(status);
      if (s.maps.indexOf(id) === -1) s.maps.push(id);
      if (badge && (!s.badge || (RANK[status] || 0) > (RANK[s.badgeStatus] || 0))) { s.badge = badge; s.badgeStatus = status; }
    }
    var cors = corridors(L);
    toArr(data.edges).forEach(function (e) {
      var a = L.pos.ports[e.from], b = L.pos.ports[e.to];
      if (!a || !b) return;
      var status = e.status || 'confirmed';
      var badge = status === 'suggested' || status === 'review' ? { kind: 'ai', text: 'AI', long: 'Suggested mapping · review required' } : (status === 'conflict' ? { kind: 'conflict', text: '!', long: '!' } : null);
      var via = toArr(e.via).filter(function (t) { return L.pos.transforms[t]; });
      if (via.length) {
        var tin = L.pos.ports[via[0] + ':in'], tout = L.pos.ports[via[via.length - 1] + ':out'];
        var bp = badge ? Object.assign({}, badge, bezPoint(a, tin, 0.5)) : null;
        add(e.from + '>' + via[0], bez(a, tin), status, e.id, bp);
        add(via[via.length - 1] + '>' + e.to, bez(tout, b), status, e.id, null);
        return;
      }
      if (!crossesTransforms(L, a, b)) {
        add(e.from + '>' + e.to, bez(a, b), status, e.id, badge ? Object.assign({}, badge, bezPoint(a, b, 0.5)) : null);
        return;
      }
      var mid = (a.y + b.y) / 2;
      var best = cors[0], bd = Infinity;
      cors.forEach(function (c) { var cy = Math.max(c.y0 + 6, Math.min(c.y1 - 6, mid)); var dd = Math.abs(cy - mid); if (dd < bd) { bd = dd; best = c; } });
      var k = (used[best.y0] = (used[best.y0] || 0) + 1) - 1;
      var yc = Math.max(best.y0 + 6, Math.min(best.y1 - 6, mid)) + (k % 2 ? -1 : 1) * Math.ceil(k / 2) * 6;
      var p1 = { x: L.X.tr - 10, y: yc }, p2 = { x: L.X.tr + G.trW + 10, y: yc };
      var d = bez(a, p1) + ' L' + n1(p2.x) + ' ' + n1(p2.y) + ' ' + bez(p2, b).replace(/^M[^C]*/, '');
      add(e.from + '>' + e.to, d, status, e.id, badge ? Object.assign({}, badge, { x: (p1.x + p2.x) / 2, y: yc }) : null);
    });
    return Object.keys(segs).map(function (k) { var s = segs[k]; s.status = worst(s.statuses); return s; });
  }

  /* ------------------------------------------------------------ markup */
  function typeChip(t) { return h`<span class="p-data-map-type" data-min-px="12">${TYPE_LABEL[t] || t}</span>`; }
  function lock(pii) { return pii ? h`<span class="p-data-map-pii" title="Personal data">${icon('lock', { size: 12, label: 'Personal data' })}</span>` : ''; }
  function rowName(fl, side, edgesByRef) {
    var maps = edgesByRef[fl.ref] || [];
    var st = fl.state === 'unmapped' ? 'not mapped yet' : (fl.state === 'none' ? 'no source yet' : (fl.state === 'rule' ? 'set by a rule' : (fl.state === 'not-needed' ? 'not needed' : (maps.length ? maps.map(function (m) { return STATUS_TEXT[m.status] || m.status; }).join(', ') : ''))));
    return fl.label + (fl.tech ? ' (' + fl.tech + ')' : ' (' + fl.id + ')') + ', ' + (TYPE_LABEL[fl.type] || fl.type) + (fl.pii ? ', personal data' : '') + (st ? ', ' + st : '') + (side === 'source' && maps.length ? ', ' + maps.length + (maps.length > 1 ? ' mappings' : ' mapping') : '');
  }
  function sourceNode(n, p, edgesByRef, sel) {
    var mapped = n.fields.filter(function (fl) { return fl.state === 'mapped' || fl.state === 'conflict'; }).length;
    var head = h`<div class="p-data-map-node__head">
        <span class="p-data-map-node__icon" aria-hidden="true">${icon(n.icon || 'database', { size: 16 })}</span>
        <button type="button" class="p-data-map-node__titles" data-action="data-mapping-detail-view" data-kind="source" data-id="${n.id}" title="View ${n.title}"><span class="p-data-map-node__title">${n.title}</span><span class="p-data-map-node__sub" data-min-px="12">${n.subtitle}</span></button>
        <button type="button" class="p-data-map-node__toggle" data-node-toggle="${n.id}" data-handled aria-expanded="${p.collapsed ? 'false' : 'true'}" aria-label="${p.collapsed ? 'Show' : 'Hide'} the fields of ${n.title}" title="${p.collapsed ? 'Show fields' : 'Hide fields'}">${icon(p.collapsed ? 'chevron-down' : 'chevron-up', { size: 14 })}</button>
        ${p.collapsed && !n.outOfScope ? raw('<span class="d-port p-data-map-port is-bundle" data-port-ref="' + esc(n.id + '.*') + '" data-side="source" data-status="' + esc(worst(n.fields.map(function (fl) { return fl.status; }).filter(Boolean))) + '" aria-hidden="true"></span>') : ''}
      </div>`;
    var note = n.note && !p.collapsed ? h`<div class="p-data-map-node__note">${icon('alert-triangle', { size: 12 })}<span>${n.note}</span></div>` : '';
    var body;
    if (p.collapsed) {
      body = h`<div class="p-data-map-node__summary">${n.outOfScope ? h`${icon('alert-triangle', { size: 12 })}<span>${n.note || 'Not used in Version 1'} · ${U.plural(n.fields.length, 'field')}</span>` : h`<span>${U.plural(n.fields.length, 'field')} · ${mapped} mapped</span>`}</div>
`;
    } else {
      body = h`${note}${n.fields.map(function (fl, i) {
        var isSel = sel && ((sel.kind === 'field' && sel.id === fl.ref) || (sel.kind === 'mapping' && (edgesByRef[fl.ref] || []).some(function (m) { return m.id === sel.id; })));
        return h`<div class="p-data-map-row" role="button" tabindex="-1" data-ref="${fl.ref}" data-side="source" data-state="${fl.state}" data-handled aria-label="${rowName(fl, 'source', edgesByRef)}"${raw(isSel ? ' aria-current="true"' : '')} title="${fl.label}${fl.note ? ' · ' + fl.note : ''}">
          <span class="p-data-map-row__name">${fl.label||fl.id}</span>${fl.state === 'unmapped' ? h`<span class="p-data-map-row__flag" data-min-px="12">Not mapped</span>` : (fl.state === 'not-needed' ? h`<span class="p-data-map-row__flag is-muted" data-min-px="12">Not needed</span>` : '')}${typeChip(fl.type)}${lock(fl.pii)}
          ${n.outOfScope ? '' : raw('<span class="d-port p-data-map-port" data-port-ref="' + esc(fl.ref) + '" data-side="source" data-status="' + esc(fl.status || (fl.state === 'unmapped' ? 'empty' : 'default')) + '" data-handled title="Drag to a field in the data model to map it"></span>')}
        </div>`;
      })}${n.more ? h`<div class="p-data-map-node__more" title="${n.moreNote || ''}">${icon('more-horizontal', { size: 12 })}<span>${n.more} more ${n.more === 1 ? 'field' : 'fields'} not used in Version 1</span></div>` : ''}`;
    }
    return h`<section class="${'p-data-map-node' + (n.outOfScope ? ' is-out' : '') + (p.collapsed ? ' is-collapsed' : '')}" data-node-id="${n.id}" data-node style="--x:${p.x}px;--y:${p.y}px;--w:${p.w}px;--h:${p.h}px" aria-label="${n.title}, ${U.plural(n.fields.length, 'field')}">${head}<div class="p-data-map-node__body">${body}</div></section>`;
  }
  function targetNode(t, p, edgesByRef, sel) {
    return h`<section class="p-data-map-node p-data-map-node--target" data-node-id="${t.id}" data-node style="--x:${p.x}px;--y:${p.y}px;--w:${p.w}px;--h:${p.h}px" aria-label="${t.title} record, ${U.plural(t.fields.length, 'field')} shown">
      <div class="p-data-map-node__head">
        <span class="p-data-map-node__icon p-data-map-node__icon--target" aria-hidden="true">${icon(t.icon || 'table', { size: 16 })}</span>
        <button type="button" class="p-data-map-node__titles" data-action="data-mapping-detail-view" data-kind="entity" data-id="${t.id}" title="View ${t.title}"><span class="p-data-map-node__title">${t.title}</span><span class="p-data-map-node__sub p-data-map-mono" data-min-px="12">${t.tech}</span></button>
      </div>
      <div class="p-data-map-node__body">${t.fields.map(function (fl, i) {
        var isSel = sel && ((sel.kind === 'target' && sel.id === fl.ref) || (sel.kind === 'mapping' && (edgesByRef[fl.ref] || []).some(function (m) { return m.id === sel.id; })));
        var st = fl.status || (fl.state === 'none' ? 'empty' : (fl.state === 'rule' ? 'rule' : 'default'));
        return h`<div class="p-data-map-row p-data-map-row--target" role="button" tabindex="-1" data-ref="${fl.ref}" data-side="target" data-state="${fl.state}" data-handled aria-label="${rowName(fl, 'target', edgesByRef)}"${raw(isSel ? ' aria-current="true"' : '')} title="${fl.tech || fl.id}${fl.note ? ' · ' + fl.note : ''}">
          ${raw('<span class="d-port p-data-map-port" data-port-ref="' + esc(fl.ref) + '" data-side="target" data-status="' + esc(st) + '" data-handled title="Drop a source field here"></span>')}
          <span class="p-data-map-row__label">${fl.label}${fl.required ? h`<span class="p-data-map-req" title="Required" aria-hidden="true">*</span>` : ''}</span>${fl.state === 'none' ? h`<span class="p-data-map-row__flag is-warn" data-min-px="12">No source</span>` : (fl.state === 'rule' ? h`<span class="p-data-map-row__flag is-rule" data-min-px="12">Rule</span>` : '')}${typeChip(fl.type)}${lock(fl.pii)}
        </div>`;
      })}</div>
    </section>`;
  }
  function transformNode(t, p, sel, edges) {
    var maps = edges.filter(function (e) { return toArr(e.via).indexOf(t.id) !== -1; });
    var status = worst(maps.map(function (e) { return e.status; }));
    var isSel = sel && sel.kind === 'mapping' && maps.some(function (m) { return m.id === sel.id; });
    return h`<button type="button" data-action="data-mapping-detail-view" data-kind="transform" data-id="${t.id}" class="${'p-data-map-tr' + (isSel ? ' is-selected' : '')}" data-node="${t.id}" data-status="${maps.length ? status : 'idle'}" style="--x:${p.x}px;--y:${p.y}px;--w:${p.w}px;--h:${p.h}px" title="${t.title}: ${t.rule}${t.extra ? ' · ' + t.extra : ''}">
      <span class="d-port p-data-map-tport is-in" aria-hidden="true"></span>
      <span class="p-data-map-tr__icon" aria-hidden="true">${icon('workflow', { size: 14 })}</span>
      <span class="p-data-map-tr__text"><span class="p-data-map-tr__title">${t.title}</span><span class="p-data-map-tr__rule" data-min-px="12">${t.rule}</span></span>
      <span class="d-port p-data-map-tport is-out" aria-hidden="true"></span>
    </button>`;
  }
  function badgeSvg(b) {
    if (!b) return '';
    var x = n1(b.x), y = n1(b.y);
    if (b.kind === 'conflict') return '<g class="p-data-map-badge is-conflict" transform="translate(' + x + ' ' + y + ')"><circle r="10"/><text text-anchor="middle" dy="4.5">!</text></g>';
    var lw = Math.max(30, b.long.length * 7.2 + 14);
    return '<g class="p-data-map-badge is-ai" transform="translate(' + x + ' ' + y + ')"><g class="p-data-map-badge__short"><rect x="-15" y="-10" width="30" height="20" rx="10"/><text text-anchor="middle" dy="4.5">' + esc(b.text) + '</text></g><g class="p-data-map-badge__long"><rect x="' + n1(-lw / 2) + '" y="-11" width="' + n1(lw) + '" height="22" rx="11"/><text text-anchor="middle" dy="4.5">' + esc(b.long) + '</text></g></g>';
  }
  function edgesSvg(segs, sel, dim, L) {
    var order = { confirmed: 1, suggested: 2, review: 3, conflict: 4 };
    var sorted = segs.slice().sort(function (a, b) {
      var sa = sel && sel.kind === 'mapping' && a.maps.indexOf(sel.id) !== -1 ? 10 : 0;
      var sb = sel && sel.kind === 'mapping' && b.maps.indexOf(sel.id) !== -1 ? 10 : 0;
      return (order[a.status] || 0) + sa - ((order[b.status] || 0) + sb);
    });
    var anySel = sel && sel.kind === 'mapping';
    var body = sorted.map(function (s) {
      var isSel = anySel && s.maps.indexOf(sel.id) !== -1;
      var isDim = (anySel && !isSel) || s.maps.every(function (id) { return dim && dim[id]; });
      var id = s.maps[0];
      var tip = s.status === 'suggested' ? 'Suggested mapping · click to review' : (s.status === 'conflict' ? 'Conflict · click to resolve' : 'Reviewed contract · click to see details');
      return '<g class="d-edge p-data-map-edge' + (isSel ? ' is-selected' : '') + (isDim ? ' is-dim' : '') + '" data-status="' + esc(s.status) + '" data-maps="' + esc(s.maps.join(' ')) + '"><path class="d-edge__under" d="' + esc(s.d) + '"/><path class="d-edge__line" d="' + esc(s.d) + '"/>' +
        badgeSvg(s.badge) + '<path class="p-data-map-hit" d="' + esc(s.d) + '" data-node="edge" data-edge-hit="' + esc(id) + '"><title>' + esc(tip) + '</title></path></g>';
    }).join('');
    return '<svg class="d-edges p-data-map-edges" width="' + L.w + '" height="' + L.h + '" viewBox="0 0 ' + L.w + ' ' + L.h + '" aria-hidden="true" focusable="false">' + body + '<path class="p-data-map-ghost" d="" hidden/></svg>';
  }
  function trayHtml(data, opts) {
    var src = toArr(data.tray && data.tray.sources), tg = toArr(data.tray && data.tray.targets);
    var total = src.length + tg.length;
    if (!total) {
      return h`<div class="p-data-tray is-empty"${raw(opts.trayTour ? ' data-tour="' + esc(opts.trayTour) + '"' : '')}><span class="p-data-tray__done">${icon('check-circle', { size: 16 })}<span>Everything is mapped or decided.</span></span></div>`;
    }
    return h`<div class="p-data-tray" role="group" aria-label="Not mapped yet"${raw(opts.trayTour ? ' data-tour="' + esc(opts.trayTour) + '"' : '')}>
      <div class="p-data-tray__head"><span class="p-data-tray__title">${icon('inbox', { size: 16 })}<span>Not mapped yet</span><span class="c-count">${total}</span></span><span class="p-data-tray__hint">Drag a chip onto a field, or click it to choose.</span></div>
      <div class="p-data-tray__groups">
        ${src.length ? h`<div class="p-data-tray__group"><span class="p-data-tray__label">Source fields without a target</span><div class="p-data-tray__chips">${src.map(function (c) {
          return h`<button type="button" class="p-data-chip" data-tray-ref="${c.ref}" data-side="source" data-handled title="${c.hint || 'Drag onto a field in the data model'}">${icon('grip', { size: 14 })}<span class="p-data-chip__name">${c.label}</span><span class="p-data-chip__sys">${c.system}</span></button>`;
        })}</div></div>` : ''}
        ${tg.length ? h`<div class="p-data-tray__group"><span class="p-data-tray__label">Required fields without a source</span><div class="p-data-tray__chips">${tg.map(function (c) {
          return h`<button type="button" class="p-data-chip is-required" data-tray-ref="${c.ref}" data-side="target" data-handled title="${c.hint || 'Needs a source or a rule'}">${icon('alert-triangle', { size: 14 })}<span class="p-data-chip__name">${c.label}</span><span class="p-data-chip__sys">${c.entity}</span></button>`;
        })}</div></div>` : ''}
      </div>
    </div>`;
  }
  function legendHtml() {
    return h`<div class="d-legend d-legend--overlay p-data-map-legend" role="group" aria-label="Legend">
      <span class="d-legend__item">${raw('<svg class="d-legend__line" width="28" height="10" viewBox="0 0 28 10" aria-hidden="true"><g class="d-edge" data-status="suggested"><path class="d-edge__line" d="M1 5 H27"/></g></svg>')}<span>Suggested mapping</span></span>
      <span class="d-legend__item">${raw('<svg class="d-legend__line" width="28" height="10" viewBox="0 0 28 10" aria-hidden="true"><g class="d-edge" data-status="confirmed"><path class="d-edge__line" d="M1 5 H27"/></g></svg>')}<span>Confirmed</span></span>
      <span class="d-legend__item">${raw('<svg class="d-legend__line" width="28" height="10" viewBox="0 0 28 10" aria-hidden="true"><g class="d-edge" data-status="conflict"><path class="d-edge__line" d="M1 5 H27"/></g></svg>')}<span>Conflict</span></span>
      <span class="d-legend__item">${icon('lock', { size: 12 })}<span>Personal data</span></span>
    </div>`;
  }

  /* ------------------------------------------------------------ render */
  function render(el, data, opts) {
    if (!el) return null;
    opts = opts || {};
    data = data || {};
    if (el.__mapping && typeof el.__mapping.destroy === 'function') el.__mapping.destroy();
    var width = opts.width || el.clientWidth || 1100;
    var L = layout(data, width);
    var edges = toArr(data.edges);
    var edgesByRef = {};
    edges.forEach(function (e) { (edgesByRef[e.from] = edgesByRef[e.from] || []).push(e); (edgesByRef[e.to] = edgesByRef[e.to] || []).push(e); });
    var sel = data.selected || null;
    var segs = segments(data, L);
    var lanes = h`<div class="p-data-map-lanes" aria-hidden="true">
      <span class="p-data-map-lane" style="--x:${L.X.src}px;--w:${G.srcW}px">${icon('database', { size: 14 })}Sources<span class="p-data-map-lane__n">${toArr(data.nodes).length}</span></span>
      <span class="p-data-map-lane" style="--x:${L.X.tr}px;--w:${G.trW}px">${icon('workflow', { size: 14 })}Conversion rules<span class="p-data-map-lane__n">${toArr(data.transforms).length}</span></span>
      <span class="p-data-map-lane" style="--x:${L.X.tg}px;--w:${G.tgW}px">${icon('table', { size: 14 })}Lead management data model<span class="p-data-map-lane__n">${toArr(data.targets).length}</span></span>
    </div>`;
    var world = h`${lanes}${raw(edgesSvg(segs, sel, data.dim, L))}
      ${toArr(data.transforms).map(function (t) { return L.pos.transforms[t.id] ? transformNode(t, L.pos.transforms[t.id], sel, edges) : ''; })}
      ${toArr(data.nodes).map(function (n) { return sourceNode(n, L.pos.nodes[n.id], edgesByRef, sel); })}
      ${toArr(data.targets).map(function (t) { return targetNode(t, L.pos.targets[t.id], edgesByRef, sel); })}`;

    var minScale = opts.minScale || 0.93;
    var pad = 16;
    var fitScale = Math.max(minScale, Math.min(1, (width - 2 - pad * 2) / L.w));
    var canvasH = Math.max(420, Math.round(L.h * fitScale + pad * 2));
    el.classList.add('p-data-map');
    el.innerHTML = String(h`<div class="p-data-map__canvas"${raw(opts.tour ? ' data-tour="' + esc(opts.tour) + '"' : '')} style="--canvas-h:${canvasH}px"></div>${trayHtml(data, opts)}`);
    var host = el.querySelector('.p-data-map__canvas');
    var d = D().create(host, {
      width: L.w, height: L.h, minScale: minScale, maxScale: 1.5, padding: pad, fit: true, id: opts.id || null,
      label: opts.label || 'Field mapping canvas', content: world
    });
    host.insertAdjacentHTML('beforeend', String(legendHtml()));
    var inst = { el: el, diagram: d, layout: L, data: data };
    var vp = d.viewport, worldEl = d.world;

    /* roving tabindex over field rows */
    var rows = Array.prototype.slice.call(worldEl.querySelectorAll('.p-data-map-row'));
    var first = worldEl.querySelector('.p-data-map-row[aria-current="true"]') || rows[0];
    if (first) first.setAttribute('tabindex', '0');
    function laneRows(side) {
      return rows.filter(function (r) { return r.getAttribute('data-side') === side; })
        .sort(function (a, b) { var pa = L.pos.rows[a.getAttribute('data-ref')], pb = L.pos.rows[b.getAttribute('data-ref')]; return (pa ? pa.y : 0) - (pb ? pb.y : 0); });
    }
    function focusRow(r) {
      if (!r) return;
      rows.forEach(function (x) { x.setAttribute('tabindex', x === r ? '0' : '-1'); });
      try { r.focus({ preventScroll: true }); } catch (e) { r.focus(); }
      var p = L.pos.rows[r.getAttribute('data-ref')];
      if (p) d.focusRect({ x: p.x, y: p.y, w: p.w, h: p.h }, opts.inspectorInset || 0);
      try { r.scrollIntoView({ block: 'nearest' }); } catch (e) { /* old browser */ }
    }
    function rowByRef(ref) { return worldEl.querySelector('.p-data-map-row[data-ref="' + CSS.escape(ref) + '"]'); }
    function onKey(ev) {
      var r = ev.target.closest && ev.target.closest('.p-data-map-row');
      if (!r) return;
      var side = r.getAttribute('data-side'), ref = r.getAttribute('data-ref');
      var list = laneRows(side), i = list.indexOf(r);
      if (ev.key === 'ArrowDown') { ev.preventDefault(); ev.stopPropagation(); focusRow(list[Math.min(list.length - 1, i + 1)]); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); ev.stopPropagation(); focusRow(list[Math.max(0, i - 1)]); }
      else if (ev.key === 'ArrowRight' && side === 'source') { ev.preventDefault(); ev.stopPropagation(); var m = (edgesByRef[ref] || [])[0]; if (m) focusRow(rowByRef(m.to)); }
      else if (ev.key === 'ArrowLeft' && side === 'target') { ev.preventDefault(); ev.stopPropagation(); var m2 = (edgesByRef[ref] || [])[0]; if (m2) focusRow(rowByRef(m2.from)); }
      else if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); ev.stopPropagation(); select(side === 'target' ? 'target' : 'field', ref); }
    }
    function select(kind, id) { if (typeof opts.onSelect === 'function') opts.onSelect(kind, id); }

    /* clicks (rows, edges, collapse toggles, tray chips) */
    var suppressClick = false;
    function onClick(ev) {
      if (suppressClick) { suppressClick = false; ev.preventDefault(); ev.stopPropagation(); return; }
      var t = ev.target;
      var tog = t.closest && t.closest('[data-node-toggle]');
      if (tog) { ev.stopPropagation(); if (typeof opts.onToggleNode === 'function') opts.onToggleNode(tog.getAttribute('data-node-toggle')); return; }
      var hit = t.closest && t.closest('[data-edge-hit]');
      if (hit) {
        ev.stopPropagation();
        var ids = hit.parentElement.getAttribute('data-maps').split(' ');
        if (opts.onSelectConnections) opts.onSelectConnections(ids);
        else select('mapping', ids[0]);
        return;
      }
      var row = t.closest && t.closest('.p-data-map-row');
      if (row) { ev.stopPropagation(); select(row.getAttribute('data-side') === 'target' ? 'target' : 'field', row.getAttribute('data-ref')); return; }
      var chip = t.closest && t.closest('[data-tray-ref]');
      if (chip) { ev.stopPropagation(); select(chip.getAttribute('data-side') === 'target' ? 'target' : 'field', chip.getAttribute('data-tray-ref')); }
    }
    /* hover: show confidence on AI badges, trace the edge */
    function onOver(ev) {
      var g = ev.target.closest && ev.target.closest('.p-data-map-edge');
      Array.prototype.forEach.call(worldEl.querySelectorAll('.p-data-map-edge.is-hot'), function (x) { if (x !== g) x.classList.remove('is-hot'); });
      if (g) g.classList.add('is-hot');
    }

    /* drag to connect */
    var drag = null;
    var ghost = worldEl.querySelector('.p-data-map-ghost');
    function ports(side) { return Array.prototype.slice.call(worldEl.querySelectorAll('.p-data-map-port[data-side="' + side + '"]')); }
    function startConnect(ref, side, ev, chipEl) {
      var otherSide = side === 'source' ? 'target' : 'source';
      drag = { ref: ref, side: side, other: otherSide, x0: ev.clientX, y0: ev.clientY, moved: false, chip: chipEl || null, float: null, id: ev.pointerId };
      ports(otherSide).forEach(function (p) {
        var r = p.getAttribute('data-port-ref');
        var res = side === 'source' ? (opts.compatible ? opts.compatible(ref, r) : true) : (opts.compatible ? opts.compatible(r, ref) : true);
        p.setAttribute('data-drop', res === true ? 'compatible' : 'incompatible');
        if (res !== true && typeof res === 'string') p.setAttribute('title', res);
      });
      el.classList.add('is-connecting');
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
      window.addEventListener('keydown', onEsc, true);
    }
    function endConnect() {
      if (!drag) return;
      ports(drag.other).forEach(function (p) { p.removeAttribute('data-drop'); p.removeAttribute('title'); });
      el.classList.remove('is-connecting');
      if (ghost) { ghost.setAttribute('d', ''); ghost.setAttribute('hidden', ''); }
      if (drag.float) drag.float.remove();
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('keydown', onEsc, true);
      drag = null;
    }
    function onEsc(ev) { if (ev.key === 'Escape' && drag) { ev.preventDefault(); ev.stopPropagation(); suppressClick = drag.moved; endConnect(); } }
    function startPoint() {
      var p = L.pos.ports[drag.ref];
      if (!p && /\.\*$/.test(drag.ref)) { var nid = drag.ref.slice(0, -2); var np = L.pos.nodes[nid]; if (np) p = { x: np.x + np.w, y: np.y + G.head / 2 }; }
      return p;
    }
    function onMove(ev) {
      if (!drag) return;
      if (Math.abs(ev.clientX - drag.x0) + Math.abs(ev.clientY - drag.y0) > 4) drag.moved = true;
      if (!drag.moved) return;
      var wpt = d.toWorld(ev.clientX, ev.clientY);
      var a = startPoint();
      if (drag.chip) {
        if (!drag.float) {
          drag.float = document.createElement('div');
          drag.float.className = 'p-data-chip-float';
          drag.float.textContent = drag.chip.querySelector('.p-data-chip__name') ? drag.chip.querySelector('.p-data-chip__name').textContent : drag.ref;
          document.body.appendChild(drag.float);
        }
        drag.float.style.setProperty('--x', ev.clientX + 12 + 'px');
        drag.float.style.setProperty('--y', ev.clientY + 12 + 'px');
      } else if (ghost && a) {
        ghost.removeAttribute('hidden');
        ghost.setAttribute('d', drag.side === 'source' ? bez(a, wpt) : bez(wpt, a));
      }
      var over = document.elementFromPoint(ev.clientX, ev.clientY);
      var tp = over && over.closest ? (over.closest('.p-data-map-port[data-side="' + drag.other + '"]') || (over.closest('.p-data-map-row[data-side="' + drag.other + '"]') || { querySelector: function () { return null; } }).querySelector('.p-data-map-port')) : null;
      ports(drag.other).forEach(function (p) { p.classList.toggle('is-over', p === tp); });
    }
    function onUp(ev) {
      if (!drag) return;
      var moved = drag.moved;
      var over = document.elementFromPoint(ev.clientX, ev.clientY);
      var tp = null;
      if (over && over.closest) {
        tp = over.closest('.p-data-map-port[data-side="' + drag.other + '"]');
        if (!tp) { var row = over.closest('.p-data-map-row[data-side="' + drag.other + '"]'); if (row) tp = row.querySelector('.p-data-map-port'); }
      }
      var from = drag.side === 'source' ? drag.ref : (tp && tp.getAttribute('data-port-ref'));
      var to = drag.side === 'source' ? (tp && tp.getAttribute('data-port-ref')) : drag.ref;
      var ok = tp && tp.getAttribute('data-drop') === 'compatible';
      var badReason = tp && tp.getAttribute('data-drop') === 'incompatible' ? (tp.getAttribute('title') || 'These fields have different types.') : null;
      suppressClick = moved;
      endConnect();
      if (moved && ok && from && to && !/\.\*$/.test(from) && typeof opts.onConnect === 'function') opts.onConnect(from, to);
      else if (moved && badReason && ui().toast) ui().toast({ tone: 'warning', title: 'Can’t map these fields', text: badReason });
      if (moved) setTimeout(function () { suppressClick = false; }, 0);
    }
    function onDown(ev) {
      if (ev.button !== undefined && ev.button !== 0 && ev.pointerType === 'mouse') return;
      var port = ev.target.closest && ev.target.closest('.p-data-map-port');
      if (port && el.contains(port)) {
        var ref = port.getAttribute('data-port-ref');
        if (/\.\*$/.test(ref)) return;
        ev.preventDefault(); ev.stopPropagation();
        startConnect(ref, port.getAttribute('data-side'), ev, null);
        return;
      }
      var chip = ev.target.closest && ev.target.closest('[data-tray-ref]');
      if (chip && el.contains(chip)) startConnect(chip.getAttribute('data-tray-ref'), chip.getAttribute('data-side'), ev, chip);
    }

    el.addEventListener('pointerdown', onDown, true);
    el.addEventListener('click', onClick);
    worldEl.addEventListener('keydown', onKey);
    worldEl.addEventListener('mouseover', onOver);
    worldEl.addEventListener('mouseleave', function () { Array.prototype.forEach.call(worldEl.querySelectorAll('.p-data-map-edge.is-hot'), function (x) { x.classList.remove('is-hot'); }); });

    inst.focus = function (kind, id) {
      var rect = null;
      if (kind === 'mapping') {
        var e = edges.filter(function (x) { return x.id === id; })[0];
        if (e) { var a = L.pos.ports[e.from], b = L.pos.ports[e.to]; if (a && b) rect = { x: Math.min(a.x, b.x) - G.srcW, y: Math.min(a.y, b.y) - 20, w: Math.abs(b.x - a.x) + G.srcW, h: Math.abs(b.y - a.y) + 40 }; }
      } else if (L.pos.rows[id]) rect = L.pos.rows[id];
      if (rect) d.focusRect(rect, opts.inspectorInset || 0);
      return rect;
    };
    inst.rowRect = function (ref) {
      var r = rowByRef(ref);
      return r ? r.getBoundingClientRect() : null;
    };
    inst.destroy = function () {
      endConnect();
      el.removeEventListener('pointerdown', onDown, true);
      el.removeEventListener('click', onClick);
      if (d && d.destroy) d.destroy();
    };
    el.__mapping = inst;
    return inst;
  }

  W.mapping = { render: render, layout: layout };
})();
