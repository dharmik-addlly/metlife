/* AIAE Lead Nurturing — widgets/flow-lanes.js. Owner: package A2.
 * Swimlane flow (stages × lanes) with orthogonal connectors routed through the gaps between cells.
 *   var fl = AIAE.widgets.flowLanes.render(el, {
 *     lanes:[{id,label}], stages:[{id,label,n?,meta?}],
 *     cards:[{id?, lane, stage, title, body, tags:[...], tone:'step'|'decision'|'rule'|'data'|'system'|'future', icon, action, data, req:[...]}],
 *     edges:[{from, to, label, kind:'control'|'branch'|'data'}],          // from/to are card ids
 *     orientation:'auto'|'horizontal'|'vertical', breakpoint:1280, label, onCard(card, el) });
 *   fl.refresh() · fl.setOrientation('horizontal'|'vertical'|'auto') · fl.destroy()
 * Horizontal (stages as columns) when the container is ≥ breakpoint wide, otherwise vertical (stages as rows).
 * An accessible list (stages → cards → connections) is rendered for screen readers; the drawing is aria-hidden. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  function ui() { return AIAE.ui || {}; }
  function icon(n, o) { return ui().icon ? ui().icon(n, o) : raw(''); }
  function toArr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  var TONE_ICON = { decision: 'git-branch', rule: 'shield', data: 'database', system: 'plug', future: 'clock', step: null };

  function render(el, spec) {
    if (!el) return null;
    spec = spec || {};
    var lanes = toArr(spec.lanes), stages = toArr(spec.stages);
    var cards = toArr(spec.cards).map(function (c, i) { return Object.assign({ id: c.id || ('c' + i) }, c); });
    var edges = toArr(spec.edges);
    var orient = spec.orientation || 'auto';
    var bp = spec.breakpoint || 1280;
    var inst = { el: el, spec: spec };
    var current = null;
    var ro = null, raf = 0;

    function want() { return orient === 'auto' ? ((el.clientWidth || 0) >= bp ? 'h' : 'v') : (orient === 'horizontal' || orient === 'h' ? 'h' : 'v'); }
    function cardHtml(c) {
      var tone = c.tone || 'step';
      var ic = c.icon || TONE_ICON[tone];
      var inner = h`<span class="d-flcard__head">${ic ? h`<span class="d-flcard__icon" aria-hidden="true">${icon(ic, { size: 14 })}</span>` : ''}<span class="d-flcard__title">${c.title}</span>${tone === 'future' ? ui().tag({ label: 'Future', tone: 'outline' }) : ''}${tone === 'rule' ? h`<span class="d-flcard__kind">Rule</span>` : ''}</span>${c.body ? h`<span class="d-flcard__body">${c.body}</span>` : ''}${(c.tags || c.req) ? h`<span class="d-flcard__tags">${toArr(c.req).map(function (r) { return ui().reqChip(r); })}${toArr(c.tags).map(function (t) { return typeof t === 'string' ? ui().tag({ label: t }) : (U.isSafe(t) ? t : ui().tag(t)); })}</span>` : ''}`;
      var attrs = ' class="d-flcard" data-card="' + esc(c.id) + '" data-tone="' + esc(tone) + '"';
      if (c.action) return raw('<button type="button"' + attrs + ' data-action="' + esc(c.action) + '" data-key="' + esc(c.id) + '">' + String(inner) + '</button>');
      return raw('<div' + attrs + '>' + String(inner) + '</div>');
    }
    function build(o) {
      current = o;
      var horiz = o === 'h';
      var cells = [];
      cells.push(h`<div class="d-lanes__corner" aria-hidden="true">${horiz ? 'Lane' : 'Stage'}</div>`);
      if (horiz) {
        stages.forEach(function (s, si) { cells.push(h`<div class="d-lanes__stage" style="--c:${si + 2};--r:1">${stageHead(s, si)}</div>`); });
        lanes.forEach(function (l, li) {
          cells.push(h`<div class="d-lanes__lane" style="--c:1;--r:${li + 2}">${l.label}</div>`);
          stages.forEach(function (s, si) { cells.push(cell(l, s, si + 2, li + 2)); });
        });
      } else {
        lanes.forEach(function (l, li) { cells.push(h`<div class="d-lanes__lane" style="--c:${li + 2};--r:1">${l.label}</div>`); });
        stages.forEach(function (s, si) {
          cells.push(h`<div class="d-lanes__stage" style="--c:1;--r:${si + 2}">${stageHead(s, si)}</div>`);
          lanes.forEach(function (l, li) { cells.push(cell(l, s, li + 2, si + 2)); });
        });
      }
      var list = h`<div class="sr-only"><h3>${spec.label || 'Lead flow'}, ${stages.length} stages</h3><ol>${stages.map(function (s) {
        var cs = cards.filter(function (c) { return c.stage === s.id; });
        return h`<li>${s.label}: ${cs.length ? cs.map(function (c) { var ln = lanes.filter(function (l) { return l.id === c.lane; })[0]; return (ln ? ln.label + ' — ' : '') + c.title + (c.body ? ' (' + c.body + ')' : ''); }).join('; ') : 'nothing in this stage'}</li>`;
      })}</ol>${edges.length ? h`<h4>Connections</h4><ul>${edges.map(function (e) { var a = cards.filter(function (c) { return c.id === e.from; })[0], b = cards.filter(function (c) { return c.id === e.to; })[0]; return a && b ? h`<li>${a.title} to ${b.title}${e.label ? ': ' + e.label : ''}${e.kind === 'data' ? ' (data)' : ''}</li>` : ''; })}</ul>` : ''}</div>`;
      el.innerHTML = String(h`<div class="d-lanes" data-orient="${o}" role="group" aria-label="${spec.label || 'Lead flow'}"${raw(spec.tour ? ' data-tour="' + esc(spec.tour) + '"' : '')}>
        <div class="d-lanes__grid" aria-hidden="true" style="--stages:${stages.length};--lanes:${lanes.length}">${cells}</div>
        <svg class="d-lanes__edges" aria-hidden="true" focusable="false"></svg>
        <div class="d-lanes__labels" aria-hidden="true"></div>
        ${list}
      </div>`);
      if (spec.onCard) {
        Array.prototype.forEach.call(el.querySelectorAll('.d-flcard'), function (n) {
          var c = cards.filter(function (x) { return x.id === n.getAttribute('data-card'); })[0];
          if (c) spec.onCard(c, n);
        });
      }
      wireHover();
      route();
    }
    function stageHead(s, si) {
      var n = s.n !== undefined ? s.n : null;
      return h`<span class="d-lanes__stagehead">${n ? h`<span class="c-flow-num c-flow-num--20" data-n="${Math.min(n, 6)}">${n}</span>` : h`<span class="d-lanes__stagedot" aria-hidden="true"></span>`}<span class="d-lanes__stagetext"><span class="d-lanes__stagename">${s.label}</span>${s.meta ? h`<span class="d-lanes__stagemeta">${s.meta}</span>` : ''}</span></span>`;
    }
    function cell(l, s, c, r) {
      var cs = cards.filter(function (x) { return x.lane === l.id && x.stage === s.id; });
      return h`<div class="d-lanes__cell" style="--c:${c};--r:${r}" data-lane="${l.id}" data-stage="${s.id}">${cs.map(cardHtml)}</div>`;
    }
    function rectOf(node, base) {
      var r = node.getBoundingClientRect();
      return { l: r.left - base.left, t: r.top - base.top, r: r.right - base.left, b: r.bottom - base.top, cx: r.left - base.left + r.width / 2, cy: r.top - base.top + r.height / 2 };
    }
    function route() {
      var root = el.querySelector('.d-lanes');
      var svgEl = el.querySelector('.d-lanes__edges');
      var labels = el.querySelector('.d-lanes__labels');
      if (!root || !svgEl) return;
      var base = root.getBoundingClientRect();
      var horiz = current === 'h';
      svgEl.setAttribute('width', Math.round(base.width));
      svgEl.setAttribute('height', Math.round(base.height));
      svgEl.setAttribute('viewBox', '0 0 ' + Math.round(base.width) + ' ' + Math.round(base.height));
      var D = W.diagram;
      var gridEl = root.querySelector('.d-lanes__grid');
      var gs = getComputedStyle(gridEl);
      var gapMain = parseFloat(horiz ? gs.columnGap : gs.rowGap) || 48;
      var gapCross = parseFloat(horiz ? gs.rowGap : gs.columnGap) || 16;
      /* Route in abstract coordinates: m = along the flow (y when vertical, x when horizontal), c = across lanes.
       * Edges leave a card from its far end (or its side when another card sits below it in the same cell), run along the
       * channel between stages, use the corridor between lanes to skip stages, and enter the target from its near end
       * (or its side when it is not the first card of its cell). Parallel edges in a channel/corridor are offset 6px apart. */
      function ab(r) { return horiz ? { m0: r.l, m1: r.r, c0: r.t, c1: r.b, mm: r.cx, cm: r.cy } : { m0: r.t, m1: r.b, c0: r.l, c1: r.r, mm: r.cy, cm: r.cx }; }
      function P(m, c) { return horiz ? { x: m, y: c } : { x: c, y: m }; }
      var use = {};
      function track(key, v) { var k = use[key] = (use[key] || 0) + 1; return v + (k === 1 ? 0 : (k % 2 ? -1 : 1) * Math.ceil((k - 1) / 2) * 6); }
      function siblings(node) { var cell = node.closest('.d-lanes__cell'); var list = cell ? Array.prototype.slice.call(cell.querySelectorAll('.d-flcard')) : [node]; return { first: list[0] === node, last: list[list.length - 1] === node }; }
      var paths = [], labelHtml = [];
      edges.forEach(function (e) {
        var an = root.querySelector('[data-card="' + CSS.escape(e.from) + '"]'), bn = root.querySelector('[data-card="' + CSS.escape(e.to) + '"]');
        if (!an || !bn) return;
        var a = ab(rectOf(an, base)), b = ab(rectOf(bn, base));
        var A = ab(rectOf(an.closest('.d-lanes__cell'), base)), B = ab(rectOf(bn.closest('.d-lanes__cell'), base));
        var sa = siblings(an), sb = siblings(bn);
        var pts = [];
        var sameLane = Math.abs(A.c0 - B.c0) < 2;
        var forward = B.m0 > A.m1 - 1;
        var adjacent = forward && B.m0 - A.m1 < gapMain + 4;
        if (sameLane && adjacent && sa.last && sb.first && Math.abs(a.cm - b.cm) < 4) {
          pts = [P(a.m1, a.cm), P(b.m0, b.cm)];
        } else {
          var ch = track('ch' + Math.round(A.m1), A.m1 + gapMain / 2);
          if (sa.last) pts.push(P(a.m1, a.cm), P(ch, a.cm));
          else { var co = track('co' + Math.round(A.c1), A.c1 + gapCross / 2); pts.push(P(a.mm, a.c1), P(a.mm, co), P(ch, co)); }
          if (adjacent) {
            if (sb.first) pts.push(P(ch, b.cm), P(b.m0, b.cm));
            else { var cb = track('co' + Math.round(B.c0), B.c0 - gapCross / 2); pts.push(P(ch, cb), P(b.mm, cb), P(b.mm, b.c0)); }
          } else if (forward) {
            var cr = track('co' + Math.round(B.c0), B.c0 - gapCross / 2);
            if (sb.first) { var ch2 = track('ch' + Math.round(B.m0), B.m0 - gapMain / 2); pts.push(P(ch, cr), P(ch2, cr), P(ch2, b.cm), P(b.m0, b.cm)); }
            else pts.push(P(ch, cr), P(b.mm, cr), P(b.mm, b.c0));
          } else if (Math.abs(A.m0 - B.m0) < 2 && sb.last) {
            pts.push(P(ch, b.cm), P(b.m1, b.cm));                       // same stage: enter from the channel side
          } else {
            var right = B.c0 > A.c0;
            var cc = track('co' + Math.round(right ? B.c0 : B.c1), right ? B.c0 - gapCross / 2 : B.c1 + gapCross / 2);
            pts.push(P(ch, cc), P(b.mm, cc), P(b.mm, right ? b.c0 : b.c1));
          }
        }
        var d = D ? D.roundedPath(pts, 8) : '';
        var kind = e.kind || 'control';
        paths.push(String(D.edge({ d: d, status: kind === 'data' ? 'data' : (kind === 'branch' ? 'branch' : 'control'), marker: kind === 'data' ? null : 'default', arrow: kind !== 'data', id: e.from + '>' + e.to, markerId: 'fl' })));
        if (e.label) {
          var best = 0, bi = 1;
          for (var i = 1; i < pts.length; i++) { var len = Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y); if (len > best) { best = len; bi = i; } }
          var vert = Math.abs(pts[bi].x - pts[bi - 1].x) < 1;
          var m = { x: (pts[bi].x + pts[bi - 1].x) / 2, y: (pts[bi].y + pts[bi - 1].y) / 2 };
          labelHtml.push(String(h`<span class="${vert ? 'd-lanes__elabel is-side' : 'd-lanes__elabel'}" data-edge="${e.from + '>' + e.to}" style="--x:${Math.round(m.x)}px;--y:${Math.round(m.y)}px">${e.label}</span>`));
        }
      });
      svgEl.innerHTML = String(D.markers('fl')) + paths.join('');
      labels.innerHTML = labelHtml.join('');
    }
    function wireHover() {
      var root = el.querySelector('.d-lanes');
      if (!root) return;
      function hot(id, on) {
        root.classList.toggle('is-tracing', on);
        Array.prototype.forEach.call(root.querySelectorAll('.d-edge, .d-lanes__elabel'), function (g) {
          var k = g.getAttribute('data-edge') || '';
          var parts = k.split('>');
          g.classList.toggle('is-hot', on && (parts[0] === id || parts[1] === id));
        });
      }
      root.addEventListener('mouseover', function (ev) { var c = ev.target.closest('.d-flcard'); if (c) hot(c.getAttribute('data-card'), true); });
      root.addEventListener('mouseout', function (ev) { var c = ev.target.closest('.d-flcard'); if (c && !c.contains(ev.relatedTarget)) hot(null, false); });
      root.addEventListener('focusin', function (ev) { var c = ev.target.closest('.d-flcard'); if (c) hot(c.getAttribute('data-card'), true); });
      root.addEventListener('focusout', function () { hot(null, false); });
    }
    function schedule() {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(function () {
        if (!el.isConnected) return;
        var o = want();
        if (o !== current) build(o); else route();
      });
    }
    inst.refresh = schedule;
    inst.setOrientation = function (o) { orient = o || 'auto'; current = null; schedule(); };
    inst.destroy = function () { if (ro) ro.disconnect(); cancelAnimationFrame(raf); };
    if (el.isConnected && el.clientWidth) build(want());
    else requestAnimationFrame(function () { build(want()); });
    if (window.ResizeObserver) {
      var t = 0;
      ro = new ResizeObserver(function () { clearTimeout(t); t = setTimeout(schedule, 50); });
      ro.observe(el);
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(schedule);
    el.__flowLanes = inst;
    return inst;
  }

  W.flowLanes = { render: render };
})();
