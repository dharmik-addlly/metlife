/* AIAE Lead Management — widgets/diagram.js. Owner: package A2.
 * Shared diagram engine for the mapping canvas, lead-flow lanes, architecture viewer and ERD.
 *   var d = AIAE.widgets.diagram.create(el, { width, height, minScale:.75, maxScale:1.5, summaryScale:.92, padding:24,
 *                                             id, label, content, controls:true, fit:true, wheel:'zoom'|'pan', onChange(state) });
 *   d.world        → the transformed element; put HTML nodes and one SVG edge layer (diagram.svg) inside it
 *   d.zoomIn() d.zoomOut() d.setScale(s, cx, cy) d.fit() d.reset() d.panBy(dx, dy) d.center(x, y) d.focusRect({x,y,w,h})
 *   d.state() → {x, y, s}   d.refresh() (re-applies the min-text guard)   d.destroy()
 * Keyboard (canvas focused): + / − / 0 (fit), arrows pan 40px (Shift: 80px). Space+drag or background drag pans. Ctrl/⌘+wheel zooms.
 * Minimum-text guard: elements with data-min-px="<font px>" hide when font × scale < 12; the canvas gets data-zoom="summary"
 * below summaryScale so CSS can switch nodes to header-only mode.
 * Geometry helpers (strings, world coordinates):
 *   bezier(from, to, {c}) · orthogonal(from, to, {radius, axis:'h'|'v', mid}) · roundedPath(points, radius) · midpoint(points)
 *   svg(width, height, inner, {id}) → <svg> layer with marker defs · markers(id) · edge({d, status, id, label, at, selected, dim})
 *   port({x, y, status, id, label}) · node({x, y, w, h, title, subtitle, icon, status, id, selected, body, tone}) · legend(items) · inspector({...}) */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  var actions = AIAE.actions = AIAE.actions || {};
  var saved = {};
  function ui() { return AIAE.ui || {}; }
  function icon(n, o) { return ui().icon ? ui().icon(n, o) : raw(''); }
  function clamp(n, a, b) { return Math.max(a, Math.min(b, n)); }
  function toArr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }

  function create(el, opts) {
    var o = Object.assign({ width: 1200, height: 800, minScale: 0.75, maxScale: 1.5, summaryScale: null, padding: 24, controls: true, fit: true, wheel: 'zoom', label: 'Diagram canvas', minText: 12 }, opts || {});
    if (!el) throw new Error('diagram.create needs an element');
    o.minScale = Math.min(o.minScale, 0.18);
    el.classList.add('d-canvas');
    var helpId = U.uid('diagram-help');
    el.innerHTML = String(h`<div class="d-canvas__viewport" tabindex="0" role="group" aria-roledescription="canvas" aria-label="${o.label}" aria-describedby="${helpId}"><div class="d-world" style="--world-w:${o.width}px;--world-h:${o.height}px"></div></div>${o.controls ? h`<p class="sr-only" id="${helpId}">Use plus or minus to zoom, 0 to fit, and arrow keys to pan. Tab to inspect diagram items.</p><div class="d-zoom" role="group" aria-label="Diagram controls"><button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-action="diagram-fit" title="Fit diagram (0)">${icon('fit')}<span>Fit</span></button>
      <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="diagram-zoom-out" aria-label="Zoom out" title="Zoom out (−)">${icon('zoom-out')}</button>
      <button type="button" class="d-zoom__pct" data-action="diagram-zoom-reset" title="Reset to 100%" aria-label="Zoom level, reset to 100%">100%</button>
      <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="diagram-zoom-in" aria-label="Zoom in" title="Zoom in (+)">${icon('zoom-in')}</button>
      <span class="d-zoom__sep" aria-hidden="true"></span>
      <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="diagram-expand" aria-label="Open fullscreen diagram" title="Fullscreen">${icon('maximize')}</button>
    </div>` : ''}`);
    var vp = el.querySelector('.d-canvas__viewport');
    var world = el.querySelector('.d-world');
    if (o.content !== undefined) world.innerHTML = String(o.content);
    var st = o.id && saved[o.id] ? Object.assign({}, saved[o.id]) : { x: 0, y: 0, s: 1, user: false };
    var space = false, drag = null;
    var inst = { el: el, viewport: vp, world: world, opts: o };

    function apply() {
      world.style.setProperty('--tx', Math.round(st.x) + 'px');
      world.style.setProperty('--ty', Math.round(st.y) + 'px');
      world.style.setProperty('--s', st.s.toFixed(4));
      vp.style.setProperty('--d-scale', st.s.toFixed(4));
      var pctEl = el.querySelector('.d-zoom__pct');
      if (pctEl) pctEl.textContent = Math.round(st.s * 100) + '%';
      var zo = el.querySelector('[data-action="diagram-zoom-out"]'), zi = el.querySelector('[data-action="diagram-zoom-in"]');
      if (zo) zo.toggleAttribute('disabled', st.s <= o.minScale + 0.001);
      if (zi) zi.toggleAttribute('disabled', st.s >= o.maxScale - 0.001);
      guard();
      if (o.id) saved[o.id] = Object.assign({}, st);
      if (typeof o.onChange === 'function') o.onChange({ x: st.x, y: st.y, s: st.s });
    }
    function guard() {
      el.dataset.overview = st.s < 0.75 ? 'true' : 'false';
      if (o.summaryScale) el.setAttribute('data-zoom', st.s < o.summaryScale ? 'summary' : 'detail');
      Array.prototype.forEach.call(world.querySelectorAll('[data-min-px]'), function (n) {
        var px = Number(n.getAttribute('data-min-px')) || 12;
        n.classList.toggle('d-text-hidden', !n.classList.contains('d-edge__badge') && px * st.s < o.minText - 0.01);
      });
    }
    function size() { return { w: vp.clientWidth || 1, h: vp.clientHeight || 1 }; }
    function clampPan() {
      var v = size(), m = 80;
      st.x = clamp(st.x, Math.min(m - o.width * st.s, v.w - o.width * st.s - o.padding), Math.max(v.w - m, o.padding));
      st.y = clamp(st.y, Math.min(m - o.height * st.s, v.h - o.height * st.s - o.padding), Math.max(v.h - m, o.padding));
    }
    inst.setScale = function (s, cx, cy, user) {
      var v = size();
      s = clamp(s, o.minScale, o.maxScale);
      if (cx === undefined) { cx = v.w / 2; cy = v.h / 2; }
      st.x = cx - (cx - st.x) * (s / st.s);
      st.y = cy - (cy - st.y) * (s / st.s);
      st.s = s;
      if (user !== false) st.user = true;
      clampPan(); apply();
    };
    inst.zoomIn = function () { inst.setScale(Math.round((st.s + 0.1) * 10) / 10); };
    inst.zoomOut = function () { inst.setScale(Math.round((st.s - 0.1) * 10) / 10); };
    inst.reset = function () { inst.setScale(1); };
    inst.expand = function () {
      if (el.closest('dialog')) return;
      var placeholder = document.createComment('diagram position');
      el.before(placeholder);
      var overlay = ui().modal.open({ title:o.label, size:'lg', className:'d-fullscreen-modal', secondary:'Close', onOpen:function (dialog) { dialog.classList.add('is-maximized'); dialog.querySelector('.c-overlay__body').appendChild(el); } });
      requestAnimationFrame(function () { inst.fit(false); vp.focus(); });
      overlay.then(function () { placeholder.replaceWith(el); requestAnimationFrame(function () { if (el.isConnected) { inst.fit(false); vp.focus(); } }); });
    };
    inst.fit = function (user) {
      var v = size();
      var s = clamp(Math.min((v.w - o.padding * 2) / o.width, (v.h - o.padding * 2) / o.height), o.minScale, Math.min(1, o.maxScale));
      st.s = s;
      st.x = o.width * s <= v.w - o.padding * 2 ? (v.w - o.width * s) / 2 : o.padding;
      st.y = o.height * s <= v.h - o.padding * 2 ? (v.h - o.height * s) / 2 : o.padding;
      st.user = !!user;
      apply();
    };
    inst.panBy = function (dx, dy) { st.x += dx; st.y += dy; st.user = true; clampPan(); apply(); };
    inst.center = function (x, y) { var v = size(); st.x = v.w / 2 - x * st.s; st.y = v.h / 2 - y * st.s; st.user = true; clampPan(); apply(); };
    inst.focusRect = function (r, rightInset) {
      var v = size(); var avail = v.w - (rightInset || 0);
      var sx = r.x * st.s + st.x, sy = r.y * st.s + st.y, sw = r.w * st.s, sh = r.h * st.s;
      if (sx < 16) st.x += 16 - sx; else if (sx + sw > avail - 16) st.x -= sx + sw - (avail - 16);
      if (sy < 16) st.y += 16 - sy; else if (sy + sh > v.h - 16) st.y -= sy + sh - (v.h - 16);
      clampPan(); apply();
    };
    inst.state = function () { return { x: st.x, y: st.y, s: st.s }; };
    inst.toWorld = function (clientX, clientY) { var r = vp.getBoundingClientRect(); return { x: (clientX - r.left - st.x) / st.s, y: (clientY - r.top - st.y) / st.s }; };
    inst.refresh = function () { guard(); };

    function isInteractive(t) { return !!(t.closest && t.closest('button, a, input, select, textarea, label, [data-node], [data-port], .d-inspector, [contenteditable="true"]')); }
    function onDown(ev) {
      if (ev.button !== 0 && ev.pointerType === 'mouse') return;
      if (!space && isInteractive(ev.target)) return;
      drag = { x: ev.clientX, y: ev.clientY, sx: st.x, sy: st.y, id: ev.pointerId, moved: false };
      try { vp.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
      vp.classList.add('is-panning');
    }
    function onMove(ev) {
      if (!drag || ev.pointerId !== drag.id) return;
      var dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 2) drag.moved = true;
      st.x = drag.sx + dx; st.y = drag.sy + dy; st.user = true;
      clampPan(); apply();
    }
    function onUp(ev) {
      if (!drag) return;
      try { vp.releasePointerCapture(drag.id); } catch (e) { /* ignore */ }
      drag = null;
      vp.classList.remove('is-panning');
    }
    function onWheel(ev) {
      if (ev.ctrlKey || ev.metaKey || o.wheel === 'zoom-always') {
        ev.preventDefault();
        var r = vp.getBoundingClientRect();
        inst.setScale(st.s * Math.exp(-ev.deltaY * 0.0015), ev.clientX - r.left, ev.clientY - r.top);
      } else if (o.wheel === 'pan') {
        ev.preventDefault();
        inst.panBy(-ev.deltaX, -ev.deltaY);
      }
    }
    function onKey(ev) {
      if (ev.target !== vp) {
        if (ev.key === ' ' && !isInteractive(ev.target)) space = true;
        return;
      }
      var step = ev.shiftKey ? 80 : 40;
      switch (ev.key) {
        case '+': case '=': ev.preventDefault(); inst.zoomIn(); break;
        case '-': case '_': ev.preventDefault(); inst.zoomOut(); break;
        case '0': ev.preventDefault(); inst.fit(true); break;
        case 'ArrowLeft': ev.preventDefault(); inst.panBy(step, 0); break;
        case 'ArrowRight': ev.preventDefault(); inst.panBy(-step, 0); break;
        case 'ArrowUp': ev.preventDefault(); inst.panBy(0, step); break;
        case 'ArrowDown': ev.preventDefault(); inst.panBy(0, -step); break;
        case ' ': ev.preventDefault(); space = true; vp.classList.add('is-space'); break;
        default: break;
      }
    }
    function onKeyUp(ev) { if (ev.key === ' ') { space = false; vp.classList.remove('is-space'); } }
    function onClick(ev) {
      var b = ev.target.closest('[data-action^="diagram-"]');
      if (!b || !el.contains(b)) return;
      ev.stopPropagation();
      var a = b.getAttribute('data-action');
      if (a === 'diagram-zoom-in') inst.zoomIn();
      else if (a === 'diagram-zoom-out') inst.zoomOut();
      else if (a === 'diagram-zoom-reset') inst.reset();
      else if (a === 'diagram-fit') inst.fit(true);
      else if (a === 'diagram-expand') inst.expand();
    }
    function onFocus(ev) {
      if (!world.contains(ev.target)) return;
      var r=ev.target.getBoundingClientRect(),v=vp.getBoundingClientRect();
      inst.focusRect({x:(r.left-v.left-st.x)/st.s,y:(r.top-v.top-st.y)/st.s,w:r.width/st.s,h:r.height/st.s});
    }
    vp.addEventListener('focusin', onFocus);
    vp.addEventListener('pointerdown', onDown);
    vp.addEventListener('pointermove', onMove);
    vp.addEventListener('pointerup', onUp);
    vp.addEventListener('pointercancel', onUp);
    vp.addEventListener('wheel', onWheel, { passive: false });
    el.addEventListener('keydown', onKey);
    el.addEventListener('keyup', onKeyUp);
    el.addEventListener('click', onClick);
    var ro = window.ResizeObserver ? new ResizeObserver(function () { requestAnimationFrame(function () { if (!el.isConnected) return; if (!st.user && o.fit) inst.fit(false); else { clampPan(); apply(); } }); }) : null;
    if (ro) ro.observe(vp);
    inst.destroy = function () {
      if (ro) ro.disconnect();
      vp.removeEventListener('focusin', onFocus);
      vp.removeEventListener('pointerdown', onDown); vp.removeEventListener('pointermove', onMove);
      vp.removeEventListener('pointerup', onUp); vp.removeEventListener('pointercancel', onUp);
      vp.removeEventListener('wheel', onWheel); el.removeEventListener('keydown', onKey); el.removeEventListener('keyup', onKeyUp);
      el.removeEventListener('click', onClick);
    };
    el.__diagram = inst;
    if (st.user) apply();
    else if (o.fit) { apply(); requestAnimationFrame(function () { inst.fit(false); }); }
    else apply();
    return inst;
  }
  function instFrom(el) { var c = el && el.closest && el.closest('.d-canvas'); return c && c.__diagram; }
  actions['diagram-zoom-in'] = function (ctx, el) { var d = instFrom(el); if (d) d.zoomIn(); };
  actions['diagram-zoom-out'] = function (ctx, el) { var d = instFrom(el); if (d) d.zoomOut(); };
  actions['diagram-zoom-reset'] = function (ctx, el) { var d = instFrom(el); if (d) d.reset(); };
  actions['diagram-expand'] = function (ctx, el) { var d = instFrom(el); if (d) d.expand(); };
  actions['diagram-fit'] = function (ctx, el) { var d = instFrom(el); if (d) d.fit(true); };

  /* ------------------------------------------------------------ geometry */
  function n2(v) { return Math.round(v * 10) / 10; }
  function bezier(a, b, o) {
    o = o || {};
    var c = o.c !== undefined ? o.c : Math.max(48, 0.45 * Math.abs(b.x - a.x));
    return 'M' + n2(a.x) + ' ' + n2(a.y) + ' C' + n2(a.x + c) + ' ' + n2(a.y) + ', ' + n2(b.x - c) + ' ' + n2(b.y) + ', ' + n2(b.x) + ' ' + n2(b.y);
  }
  function roundedPath(pts, r) {
    r = r === undefined ? 8 : r;
    pts = pts.filter(function (p, i) { return i === 0 || p.x !== pts[i - 1].x || p.y !== pts[i - 1].y; });
    if (pts.length < 2) return '';
    var d = 'M' + n2(pts[0].x) + ' ' + n2(pts[0].y);
    for (var i = 1; i < pts.length - 1; i++) {
      var p0 = pts[i - 1], p = pts[i], p1 = pts[i + 1];
      var l1 = Math.hypot(p.x - p0.x, p.y - p0.y), l2 = Math.hypot(p1.x - p.x, p1.y - p.y);
      var d1 = Math.min(r, l1 / 2), d2 = Math.min(r, l2 / 2);
      var ax = p.x - (p.x - p0.x) / (l1 || 1) * d1, ay = p.y - (p.y - p0.y) / (l1 || 1) * d1;
      var bx = p.x + (p1.x - p.x) / (l2 || 1) * d2, by = p.y + (p1.y - p.y) / (l2 || 1) * d2;
      d += ' L' + n2(ax) + ' ' + n2(ay) + ' Q' + n2(p.x) + ' ' + n2(p.y) + ' ' + n2(bx) + ' ' + n2(by);
    }
    var last = pts[pts.length - 1];
    return d + ' L' + n2(last.x) + ' ' + n2(last.y);
  }
  function orthogonalPoints(a, b, o) {
    o = o || {};
    if (o.axis === 'v') {
      var my = o.mid !== undefined ? o.mid : (a.y + b.y) / 2;
      return [a, { x: a.x, y: my }, { x: b.x, y: my }, b];
    }
    var mx = o.mid !== undefined ? o.mid : (a.x + b.x) / 2;
    return [a, { x: mx, y: a.y }, { x: mx, y: b.y }, b];
  }
  function orthogonal(a, b, o) { o = o || {}; return roundedPath(orthogonalPoints(a, b, o), o.radius === undefined ? 8 : o.radius); }
  function midpoint(pts) {
    var best = null, bl = -1;
    for (var i = 1; i < pts.length; i++) {
      var l = Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y);
      if (l > bl) { bl = l; best = { x: (pts[i].x + pts[i - 1].x) / 2, y: (pts[i].y + pts[i - 1].y) / 2 }; }
    }
    return best || pts[0];
  }

  /* ------------------------------------------------------------ markup helpers */
  var MARKERS = ['default', 'muted', 'ai', 'success', 'warning', 'danger', 'primary'];
  function markers(id) {
    id = id || 'd';
    return raw('<defs>' + MARKERS.map(function (m) {
      return '<marker id="' + esc(id) + '-arrow-' + m + '" class="d-marker" data-status="' + m + '" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9 Z"/></marker>';
    }).join('') + '</defs>');
  }
  function svg(w, hgt, inner, o) {
    o = o || {};
    return raw('<svg class="' + esc('d-edges ' + (o.className || '')) + '" width="' + w + '" height="' + hgt + '" viewBox="0 0 ' + w + ' ' + hgt + '" aria-hidden="true" focusable="false">' + String(markers(o.id || 'd')) + String(inner || '') + '</svg>');
  }
  var STATUS_MARKER = { suggested: 'ai', confirmed: 'success', review: 'warning', conflict: 'danger', default: 'default', control: 'default', data: null, muted: 'muted', selected: 'primary' };
  function edge(o) {
    o = o || {};
    var status = o.status || 'default';
    var mk = o.arrow === false ? null : (o.marker || STATUS_MARKER[status]);
    var markerAttr = mk ? ' marker-end="url(#' + esc((o.markerId || 'd') + '-arrow-' + mk) + ')"' : '';
    var badge = '';
    if (o.label && o.at) {
      var txt = String(o.label);
      var bw = Math.max(24, txt.length * 7.4 + 14);
      badge = '<g class="d-edge__badge" transform="translate(' + n2(o.at.x) + ' ' + n2(o.at.y) + ')" data-min-px="13"><rect x="' + n2(-bw / 2) + '" y="-11" width="' + n2(bw) + '" height="22" rx="11"/><text text-anchor="middle" dy="4.5">' + esc(txt) + '</text></g>';
    }
    return raw('<g class="' + esc('d-edge' + (o.selected ? ' is-selected' : '') + (o.dim ? ' is-dim' : '')) + '" data-status="' + esc(status) + '"' + (o.id ? ' data-edge="' + esc(o.id) + '"' : '') + '><path class="d-edge__under" d="' + esc(o.d) + '"/><path class="d-edge__line" d="' + esc(o.d) + '"' + markerAttr + '/>' + badge + '</g>');
  }
  function port(o) {
    o = o || {};
    return h`<span class="d-port" data-port="${o.id || ''}" data-status="${o.status || 'default'}" style="--x:${n2(o.x)}px;--y:${n2(o.y)}px"${raw(o.label ? ' role="img" aria-label="' + esc(o.label) + '"' : ' aria-hidden="true"')}></span>`;
  }
  function node(o) {
    o = o || {};
    var tag = o.action || o.href ? (o.href ? 'a' : 'button') : 'div';
    var attrsStr = ' class="' + esc('d-node' + (o.selected ? ' is-selected' : '') + (o.className ? ' ' + o.className : '')) + '" data-node="' + esc(o.id || '') + '"' +
      (o.status ? ' data-status="' + esc(o.status) + '"' : '') + (o.tone ? ' data-tone="' + esc(o.tone) + '"' : '') +
      ' style="--x:' + n2(o.x || 0) + 'px;--y:' + n2(o.y || 0) + 'px;--w:' + n2(o.w || 168) + 'px;' + (o.h ? '--h:' + n2(o.h) + 'px' : '') + '"' +
      (tag === 'a' ? ' href="' + esc(o.href) + '"' : '') + (tag === 'button' ? ' type="button" data-action="' + esc(o.action) + '"' : '') +
      (o.selected ? ' aria-pressed="true"' : (tag === 'button' ? ' aria-pressed="false"' : '')) + (o.tour ? ' data-tour="' + esc(o.tour) + '"' : '');
    var inner = h`<span class="d-node__head">${o.icon ? h`<span class="d-node__icon" aria-hidden="true">${icon(o.icon)}</span>` : ''}<span class="d-node__titles"><span class="d-node__title">${o.title}</span>${o.subtitle ? h`<span class="d-node__subtitle" data-min-px="12">${o.subtitle}</span>` : ''}</span>${o.badge ? h`<span class="d-node__badge" data-min-px="12">${o.badge}</span>` : ''}</span>${o.body ? h`<span class="d-node__body">${o.body}</span>` : ''}`;
    return raw('<' + tag + attrsStr + '>' + String(inner) + '</' + tag + '>');
  }
  function legend(items, o) {
    o = o || {};
    return h`<div class="${'d-legend' + (o.className ? ' ' + o.className : '')}" aria-label="${o.label || 'Legend'}" role="group">${toArr(items).map(function (it) {
      var sample = it.swatch ? h`<span class="d-legend__swatch" data-tone="${it.swatch}"></span>` : raw('<svg class="d-legend__line" width="28" height="10" viewBox="0 0 28 10" aria-hidden="true"><g class="d-edge" data-status="' + esc(it.status || 'default') + '"><path class="d-edge__line" d="M1 5 H27"/></g></svg>');
      return h`<span class="d-legend__item">${sample}<span>${it.label}</span></span>`;
    })}</div>`;
  }
  function inspector(o) {
    o = o || {};
    return h`<aside class="d-inspector" aria-labelledby="${o.id || 'insp'}-title"${raw(o.tour ? ' data-tour="' + esc(o.tour) + '"' : '')}>
      <div class="d-inspector__head"><div class="d-inspector__titles"><h2 class="d-inspector__title" id="${o.id || 'insp'}-title">${o.title}</h2>${o.subtitle ? h`<span class="d-inspector__sub">${o.subtitle}</span>` : ''}</div>${o.status ? ui().statusChip(o.status) : ''}${o.closeAction ? h`<button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="${o.closeAction}" aria-label="Close panel" title="Close">${icon('x')}</button>` : ''}</div>
      <div class="d-inspector__body">${o.body || ''}</div>
      ${o.footer ? h`<div class="d-inspector__foot">${o.footer}</div>` : ''}
    </aside>`;
  }

  W.diagram = {
    create: create, bezier: bezier, orthogonal: orthogonal, orthogonalPoints: orthogonalPoints, roundedPath: roundedPath, midpoint: midpoint,
    markers: markers, svg: svg, edge: edge, port: port, node: node, legend: legend, inspector: inspector,
    get: function (el) { return el && el.__diagram; }
  };
})();
