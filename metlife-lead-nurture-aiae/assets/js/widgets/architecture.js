/* AIAE Lead Nurturing — widgets/architecture.js. Owner: package B4.
 * Architecture viewer for design.html (design_visual_system.md §4(d)), built on AIAE.widgets.diagram.
 *   AIAE.widgets.architecture.render(el, view, { content, sys, selected, pins:{nodeId:n}, id, nodeAction }) → diagram instance
 *   AIAE.widgets.architecture.layout(view, content, sys) → { w, h, nodes, groups, edges }
 *   AIAE.widgets.architecture.toSvg(view, content, sys) → standalone SVG string (Download of the active view)
 * Views: journey · parts · connections · privacy · environments. Node text is 15/14px so it stays ≥12px at the 0.86 fit floor. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  function D() { return W.diagram; }
  function icon(n, o) { return AIAE.ui && AIAE.ui.icon ? AIAE.ui.icon(n, o) : raw(''); }
  var NW = 200, NH = 112;

  function part(c, id) { return (c.parts || {})[id] || { title: id, sub: '', icon: 'box', reqs: [] }; }
  function nodeOf(c, id, x, y, extra) {
    var p = part(c, id);
    return Object.assign({ id: id, x: x, y: y, w: NW, h: NH, title: p.title, sub: p.sub, icon: p.icon, reqs: p.reqs || [], gap: !!p.gap }, extra || {});
  }
  function R(n) { return { x: n.x + n.w, y: n.y + n.h / 2 }; }
  function L(n) { return { x: n.x, y: n.y + n.h / 2 }; }
  function T(n) { return { x: n.x + n.w / 2, y: n.y }; }
  function B(n) { return { x: n.x + n.w / 2, y: n.y + n.h }; }

  function layoutJourney(c, sys) {
    var flow = (sys && sys.flow) || [];
    var x0 = 168, pitch = 236, nodes = [], edges = [], groups = [];
    var w = x0 + flow.length * pitch + 8, hgt = 664;
    groups.push({ x: 8, y: 16, w: w - 16, h: 156, label: 'Lead flow' });
    groups.push({ x: 8, y: 188, w: w - 16, h: 288, label: 'System parts' });
    groups.push({ x: 8, y: 492, w: w - 16, h: 156, label: 'Data and connected systems' });
    var prev = null;
    flow.forEach(function (f, i) {
      var x = x0 + i * pitch;
      var st = { id: 'stage-' + f.id, stage: f.id, x: x, y: 38, w: NW, h: NH, title: f.label, sub: (c.stageControls || {})[f.id] || '', icon: 'workflow', reqs: (c.stageReqs || {})[f.id] || [], tone: 'stage', n: Math.min(i + 1, 6) };
      nodes.push(st);
      if (prev) edges.push({ from: R(prev), to: L(st), status: 'control' });
      prev = st;
      var parts = (c.journey || {})[f.id] || [];
      var above = st;
      parts.slice(0, 2).forEach(function (pid, k) {
        var n = nodeOf(c, pid, x, 210 + k * 132, { key: pid + '@' + f.id });
        nodes.push(n);
        edges.push({ from: B(above), to: T(n), status: k === 0 ? 'default' : 'muted', axis: 'v' });
        above = n;
      });
      var dId = (c.journeyData || {})[f.id];
      if (dId) {
        var dn = nodeOf(c, dId, x, 514, { key: dId + '@' + f.id });
        nodes.push(dn);
        edges.push({ from: B(above), to: T(dn), status: dn.gap ? 'review' : 'data', arrow: false, axis: 'v' });
      }
    });
    return { w: w, h: hgt, nodes: nodes, edges: edges, groups: groups };
  }
  function layoutParts(c) {
    var x0 = 196, pitch = 224, nodes = [], groups = [], edges = [], max = 0;
    (c.layers || []).forEach(function (l) { max = Math.max(max, l.parts.length); });
    var w = x0 + max * pitch + 8;
    var pos = {};
    (c.layers || []).forEach(function (l, li) {
      var y = 16 + li * 168;
      groups.push({ x: 8, y: y, w: w - 16, h: 152, label: l.label });
      var offset = (max - l.parts.length) * pitch / 2;
      l.parts.forEach(function (pid, k) { var n = nodeOf(c, pid, x0 + offset + k * pitch, y + 20); nodes.push(n); pos[pid] = n; });
    });
    [['signupform', 'ingest'], ['ingest', 'leaddb'], ['consent', 'decisionlog'], ['cadence', 'campaign'], ['handoff', 'salesforce'], ['oracle', 'ingest'], ['forms', 'ingest'], ['cadence', 'messaging'], ['consentstore', 'consent']].forEach(function (pr) {
      var a = pos[pr[0]], b = pos[pr[1]];
      if (!a || !b) return;
      var down = b.y > a.y;
      edges.push({ from: down ? B(a) : T(a), to: down ? T(b) : B(b), status: 'default', axis: 'v' });
    });
    return { w: w, h: 16 + (c.layers || []).length * 168, nodes: nodes, edges: edges, groups: groups };
  }
  function layoutConnections(c) {
    var list = c.connections || [];
    var cx = 560, cy = 320, rx = 400, ry = 230, nodes = [], edges = [];
    var hub = { id: 'hub', x: cx - 130, y: cy - 50, w: 260, h: 100, title: 'Lead nurturing system', sub: c.regionShort || '', icon: 'systems', reqs: [], tone: 'hub' };
    nodes.push(hub);
    list.forEach(function (cn, i) {
      var a = -Math.PI / 2 + i * (2 * Math.PI / list.length);
      var nx = cx + rx * Math.cos(a) - NW / 2, ny = cy + ry * Math.sin(a) - NH / 2;
      var n = nodeOf(c, cn.id, nx, ny);
      nodes.push(n);
      var p1 = { x: cx + 130 * Math.cos(a) * 1.05, y: cy + 50 * Math.sin(a) * 1.1 };
      var p2 = { x: nx + NW / 2 - (NW / 2) * Math.cos(a) * 0.98, y: ny + NH / 2 - (NH / 2) * Math.sin(a) * 1.02 };
      edges.push({ from: p1, to: p2, straight: true, status: n.gap ? 'review' : 'default', label: cn.label });
    });
    return { w: 1120, h: 640, nodes: nodes, edges: edges, groups: [] };
  }
  function layoutPrivacy(c) {
    var pv = c.privacy || {}, nodes = [], edges = [], groups = [];
    groups.push({ x: 24, y: 24, w: 560, h: 340, label: (c.regionShort || 'Region') + ' · personal data stays here', tone: 'region' });
    (pv.inside || []).forEach(function (it, i) {
      nodes.push(nodeOf(c, it.id, 64 + (i % 2) * 256, 64 + Math.floor(i / 2) * 140, { badge: it.badge, key: it.id }));
    });
    (pv.outside || []).forEach(function (it, i) {
      var n = nodeOf(c, it.id, 720, 140 + i * 120, { badge: 'Counts only' });
      nodes.push(n);
      edges.push({ from: { x: 584, y: n.y + NH / 2 }, to: L(n), status: 'default', label: it.label });
    });
    return { w: 960, h: 388, nodes: nodes, edges: edges, groups: groups };
  }
  function layoutEnv(c, sys) {
    var env = c.environments || [], nodes = [], edges = [], prev = null;
    env.forEach(function (e, i) {
      var n = nodeOf(c, e.id, 40 + i * 344, 120);
      nodes.push(n);
      if (prev) edges.push({ from: R(prev), to: L(n), status: 'control', label: env[i].gate });
      prev = n;
    });
    if (sys && sys.market === 'JP') {
      var prod = { id: 'env-prod', x: 40 + env.length * 344 - 120, y: 300, w: 260, h: NH, title: 'Production', sub: 'Not used in the POC (no live customers)', icon: 'lock', reqs: [], tone: 'disabled' };
      nodes.push(prod);
      if (prev) edges.push({ from: B(prev), to: T(prod), status: 'muted', axis: 'v', arrow: false });
    }
    return { w: Math.max(1100, 40 + env.length * 344), h: 420, nodes: nodes, edges: edges, groups: [] };
  }
  function layout(view, c, sys) {
    switch (view) {
      case 'parts': return layoutParts(c);
      case 'connections': return layoutConnections(c);
      case 'privacy': return layoutPrivacy(c);
      case 'environments': return layoutEnv(c, sys);
      default: return layoutJourney(c, sys);
    }
  }
  function edgePath(e) {
    if (e.straight) return 'M' + Math.round(e.from.x) + ' ' + Math.round(e.from.y) + ' L' + Math.round(e.to.x) + ' ' + Math.round(e.to.y);
    return D().orthogonal(e.from, e.to, { axis: e.axis || 'h', radius: 8 });
  }

  function nodeHtml(n, o) {
    var sel = o.selected && (n.id === o.selected);
    var pins = (o.pins || {})[n.id];
    var clickable = n.tone !== 'disabled' && n.id !== 'hub';
    var reqs = (n.reqs || []).slice(0, 3);
    var inner = h`<span class="p-arch-node__head"><span class="p-arch-node__icon" aria-hidden="true">${n.n ? h`<span class="p-arch-node__n">${n.n}</span>` : icon(n.icon || 'box')}</span><span class="p-arch-node__title">${n.title}</span></span>
      ${n.sub ? h`<span class="p-arch-node__sub">${n.sub}</span>` : ''}
      <span class="p-arch-node__foot">${reqs.map(function (r) { return h`<span class="p-arch-node__req">${r}</span>`; })}${n.badge ? h`<span class="p-arch-node__badge">${icon('lock', { size: 12 })}${n.badge}</span>` : ''}${n.gap ? h`<span class="p-arch-node__gap">Gap</span>` : ''}</span>
      ${pins ? h`<span class="p-arch-pin" aria-label="${pins} comment${pins > 1 ? 's' : ''}">${pins}</span>` : ''}`;
    var style = Math.round(n.x) + 'px;--y:' + Math.round(n.y) + 'px;--w:' + n.w + 'px;--h:' + n.h + 'px';
    var cls = 'p-arch-node' + (sel ? ' is-selected' : '') + (n.tone ? ' p-arch-node--' + n.tone : '');
    if (!clickable) return raw('<div class="' + cls + '" style="--x:' + style + '" data-node="' + esc(n.id) + '">' + String(inner) + '</div>');
    return raw('<button type="button" class="' + cls + '" style="--x:' + style + '" data-node="' + esc(n.id) + '" data-action="' + esc(o.nodeAction || 'arch-node') + '" aria-pressed="' + (sel ? 'true' : 'false') + '" aria-label="' + esc(n.title + (reqs.length ? ', meets ' + reqs.join(', ') : '') + '. Show details') + '">' + String(inner) + '</button>');
  }
  function content(view, c, sys, o) {
    var lay = layout(view, c, sys);
    var groups = lay.groups.map(function (g) {
      return raw('<div class="p-arch-group' + (g.tone ? ' p-arch-group--' + g.tone : '') + '" style="--x:' + g.x + 'px;--y:' + g.y + 'px;--w:' + g.w + 'px;--h:' + g.h + 'px"><span class="p-arch-group__label">' + esc(g.label) + '</span></div>');
    });
    var mid = function (e) { return { x: (e.from.x + e.to.x) / 2, y: (e.from.y + e.to.y) / 2 }; };
    var edges = lay.edges.map(function (e) {
      return D().edge({ d: edgePath(e), status: e.status, arrow: e.arrow, label: e.label, at: e.label ? mid(e) : null, markerId: o.markerId || 'arch' });
    }).join('');
    return { lay: lay, html: h`${groups}${D().svg(lay.w, lay.h, raw(edges), { id: o.markerId || 'arch' })}${lay.nodes.map(function (n) { return nodeHtml(n, o); })}` };
  }
  function render(el, view, o) {
    o = o || {};
    var built = content(view, o.content || {}, o.sys, o);
    return D().create(el, { width: built.lay.w, height: built.lay.h, minScale: 0.86, maxScale: 1.6, padding: 24, id: o.id || ('arch-' + view), label: o.label || 'Architecture diagram', content: built.html, fit: true });
  }
  function toSvg(view, c, sys) {
    var lay = layout(view, c, sys);
    var out = ['<svg xmlns="http://www.w3.org/2000/svg" width="' + lay.w + '" height="' + lay.h + '" viewBox="0 0 ' + lay.w + ' ' + lay.h + '" font-family="Segoe UI, Arial, sans-serif">',
      '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M1 1 L9 5 L1 9 Z" fill="#434E5C"/></marker></defs>',
      '<rect width="100%" height="100%" fill="#FAFBFC"/>'];
    lay.groups.forEach(function (g) { out.push('<rect x="' + g.x + '" y="' + g.y + '" width="' + g.w + '" height="' + g.h + '" rx="12" fill="' + (g.tone === 'region' ? '#F4FAFE' : '#F5F7FA') + '" stroke="' + (g.tone === 'region' ? '#0075BE' : '#C5CED9') + '" stroke-dasharray="6 4"/><text x="' + (g.x + 12) + '" y="' + (g.y + 22) + '" font-size="13" font-weight="600" fill="#5B6776">' + esc(g.label) + '</text>'); });
    lay.edges.forEach(function (e) {
      out.push('<path d="' + edgePath(e) + '" fill="none" stroke="#6B7685" stroke-width="1.5"' + (e.status === 'data' || e.status === 'review' ? ' stroke-dasharray="4 3"' : '') + (e.arrow === false ? '' : ' marker-end="url(#a)"') + '/>');
      if (e.label) { var m = { x: (e.from.x + e.to.x) / 2, y: (e.from.y + e.to.y) / 2 }; out.push('<text x="' + Math.round(m.x) + '" y="' + Math.round(m.y - 6) + '" font-size="12" text-anchor="middle" fill="#434E5C">' + esc(e.label) + '</text>'); }
    });
    lay.nodes.forEach(function (n) {
      out.push('<rect x="' + n.x + '" y="' + n.y + '" width="' + n.w + '" height="' + n.h + '" rx="8" fill="#fff" stroke="' + (n.tone === 'stage' ? '#0061A0' : '#C5CED9') + '"/>');
      out.push('<text x="' + (n.x + 12) + '" y="' + (n.y + 24) + '" font-size="14" font-weight="600" fill="#172231">' + esc(n.title) + '</text>');
      if (n.sub) out.push('<text x="' + (n.x + 12) + '" y="' + (n.y + 44) + '" font-size="12" fill="#5B6776">' + esc(n.sub) + '</text>');
      if ((n.reqs || []).length) out.push('<text x="' + (n.x + 12) + '" y="' + (n.y + 70) + '" font-size="12" fill="#0061A0">' + esc(n.reqs.join(' · ')) + '</text>');
    });
    out.push('</svg>');
    return out.join('');
  }
  W.architecture = { render: render, layout: layout, toSvg: toSvg, part: part };
})();
