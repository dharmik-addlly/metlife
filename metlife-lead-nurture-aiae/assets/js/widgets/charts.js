/* AIAE Lead Management — widgets/charts.js. Owner: package A2.
 * Inline SVG/HTML charts, no libraries. Text is HTML (never scaled), so it stays ≥12px at any width.
 * Every chart has a text summary (aria-label) and a "View as table" fallback. Colours come from --series-* / --flow-* tokens.
 *   AIAE.widgets.charts.sparkline(values, {width, height, currentFrom, area, label})              → SafeHTML <svg>
 *   AIAE.widgets.charts.line({title, labels, series:[{label, values, tone}], unit, yMax, yMin, threshold:{value,label},
 *                             window:{from,to,label}, tz, xTitle, height, xEvery, summary, table})            → SafeHTML
 *   AIAE.widgets.charts.bars({title, items:[{label, value, display, tone}], orientation:'horizontal'|'vertical', max, unit,
 *                             band:{from,to,label}, labelEvery, summary, table})                             → SafeHTML
 *   AIAE.widgets.charts.funnel({title, stages:[{label, value, prev}], dropText, prevLabel, summary, table}) → SafeHTML
 *   AIAE.widgets.charts.ring(pct, {size, label, tone})                                                     → SafeHTML
 *   helpers: scaleLinear(domain, range), niceTicks(min, max, n), fmt(n, {compact, unit}) */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  function ui() { return AIAE.ui || {}; }
  function toArr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  function icon(n, o) { return ui().icon ? ui().icon(n, o) : raw(''); }

  function scaleLinear(d, r) {
    var d0 = d[0], d1 = d[1], r0 = r[0], r1 = r[1];
    return function (v) { return d1 === d0 ? r0 : r0 + (v - d0) / (d1 - d0) * (r1 - r0); };
  }
  function niceTicks(min, max, n) {
    n = n || 5;
    if (min === max) { max = min + 1; }
    var span = max - min;
    var step = Math.pow(10, Math.floor(Math.log10(span / n)));
    var err = span / n / step;
    if (err >= 7.5) step *= 10; else if (err >= 3.5) step *= 5; else if (err >= 1.5) step *= 2;
    var start = Math.floor(min / step) * step, end = Math.ceil(max / step) * step;
    var out = [];
    for (var v = start; v <= end + step / 2; v += step) out.push(Math.round(v * 1e6) / 1e6);
    return out;
  }
  var nf = (function () { try { return new Intl.NumberFormat('en-GB'); } catch (e) { return null; } })();
  var nfc = (function () { try { return new Intl.NumberFormat('en-GB', { notation: 'compact', maximumFractionDigits: 1 }); } catch (e) { return null; } })();
  function fmt(n, o) {
    o = o || {};
    if (n === null || n === undefined || isNaN(n)) return '—';
    var s = o.compact && nfc ? nfc.format(n) : (nf ? nf.format(n) : String(n));
    return o.unit ? s + (o.unit === '%' ? '%' : ' ' + o.unit) : s;
  }
  function pct(v, d) { return (Math.round(v * 10) / 10) + '%'; }
  var TONES = { 'series-1': 1, 'series-2': 1, 'series-3': 1, 'series-4': 1, 'series-5': 1, primary: 1, ai: 1, success: 1, warning: 1, danger: 1, muted: 1 };
  function tone(t, i) { return TONES[t] ? t : 'series-' + ((i || 0) % 5 + 1); }

  function tableFallback(caption, columns, rows) {
    if (!ui().table) return '';
    return h`<details class="d-chart__table"><summary>${icon('table', { size: 14 })}<span>View as table</span></summary>${ui().table({ caption: caption, captionHidden: true, columns: columns, rows: rows, compact: true })}</details>`;
  }

  /* ------------------------------------------------------------ sparkline */
  function sparkline(values, o) {
    o = o || {};
    var v = toArr(values).map(Number);
    var w = o.width || 80, hgt = o.height || 24;
    if (v.length < 2) return raw('');
    var min = Math.min.apply(null, v), max = Math.max.apply(null, v);
    if (min === max) { min -= 1; max += 1; }
    var pts = v.map(function (x, i) { return [4 + i * (w - 8) / (v.length - 1), hgt - 4 - (x - min) / (max - min) * (hgt - 8)]; });
    function path(a) { return a.map(function (p, i) { return (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join(' '); }
    var cf = o.currentFrom !== undefined ? Math.max(0, Math.min(v.length - 1, o.currentFrom)) : 0;
    var hist = cf > 0 ? path(pts.slice(0, cf + 1)) : '';
    var cur = path(pts.slice(cf));
    var last = pts[pts.length - 1];
    var area = o.area ? 'M' + pts[cf][0].toFixed(1) + ' ' + (hgt - 2) + ' ' + cur.replace(/^M/, 'L') + ' L' + last[0].toFixed(1) + ' ' + (hgt - 2) + ' Z' : '';
    return raw('<svg class="d-spark" width="' + w + '" height="' + hgt + '" viewBox="0 0 ' + w + ' ' + hgt + '" aria-hidden="true" focusable="false">' +
      (area ? '<path class="d-spark__area" d="' + area + '"/>' : '') +
      (hist ? '<path class="d-spark__hist" d="' + hist + '"/>' : '') +
      '<path class="d-spark__line" d="' + cur + '"/>' +
      '<circle class="d-spark__end" cx="' + last[0].toFixed(1) + '" cy="' + last[1].toFixed(1) + '" r="3"/></svg>');
  }

  /* ------------------------------------------------------------ line chart */
  function line(o) {
    o = o || {};
    var labels = toArr(o.labels);
    var series = toArr(o.series).map(function (s, i) { return { label: s.label, values: toArr(s.values).map(Number), tone: tone(s.tone, i) }; });
    var n = Math.max(labels.length, series.reduce(function (m, s) { return Math.max(m, s.values.length); }, 0));
    var all = [];
    series.forEach(function (s) { all = all.concat(s.values.filter(function (x) { return !isNaN(x); })); });
    if (o.threshold) all.push(o.threshold.value);
    var yMin = o.yMin !== undefined ? o.yMin : Math.min(0, Math.min.apply(null, all.length ? all : [0]));
    var maxV = Math.max.apply(null, all.length ? all : [1]);
    var ticks = niceTicks(yMin, o.yMax !== undefined ? o.yMax : maxV * 1.08, o.ticks || 4);
    var lo = ticks[0], hi = ticks[ticks.length - 1];
    var sx = scaleLinear([0, Math.max(1, n - 1)], [0, 1000]);
    var sy = scaleLinear([lo, hi], [100, 0]);
    var py = scaleLinear([lo, hi], [0, 100]);
    var unit = o.unit || '';
    var height = o.height || 240;
    var paths = series.map(function (s) {
      var d = s.values.map(function (v, i) { return (i ? 'L' : 'M') + sx(i).toFixed(2) + ' ' + sy(v).toFixed(2); }).join(' ');
      return '<path class="d-line" data-tone="' + s.tone + '" d="' + d + '" vector-effect="non-scaling-stroke"/>';
    }).join('');
    var grid = ticks.map(function (t) { return h`<span class="d-chart__grid" style="--p:${py(t).toFixed(2)}%"></span>`; });
    var yt = ticks.map(function (t) { return h`<span class="d-chart__ytick" style="--p:${py(t).toFixed(2)}%">${fmt(t)}</span>`; });
    var every = o.xEvery || Math.max(1, Math.ceil(n / 6));
    var xt = labels.map(function (l, i) { return i % every === 0 || i === n - 1 && (n - 1) % every > every / 2 ? h`<span class="d-chart__xtick" style="--x:${(sx(i) / 10).toFixed(2)}%">${l}</span>` : ''; });
    var win = o.window ? h`<span class="d-chart__window" style="--x:${(sx(o.window.from) / 10).toFixed(2)}%;--w:${((sx(o.window.to) - sx(o.window.from)) / 10).toFixed(2)}%"><span class="d-chart__window-label">${o.window.label || ''}</span></span>` : '';
    var thr = o.threshold ? h`<span class="d-chart__threshold" style="--p:${py(o.threshold.value).toFixed(2)}%"><span class="d-chart__threshold-label">${o.threshold.label || ('Limit ' + fmt(o.threshold.value, { unit: unit }))}</span></span>` : '';
    var dots = [];
    series.forEach(function (s, si) {
      s.values.forEach(function (v, i) {
        var breach = o.threshold && v > o.threshold.value;
        if (breach || (i === s.values.length - 1 && si === 0)) dots.push(h`<span class="${breach ? 'd-chart__dot is-breach' : 'd-chart__dot'}" data-tone="${s.tone}" style="--x:${(sx(i) / 10).toFixed(2)}%;--p:${py(v).toFixed(2)}%"></span>`);
      });
    });
    var lastV = series[0] ? series[0].values[series[0].values.length - 1] : null;
    var breaches = o.threshold && series[0] ? series[0].values.filter(function (v) { return v > o.threshold.value; }).length : 0;
    var summary = o.summary || ((o.title || 'Line chart') + '. ' + (series[0] ? 'Latest ' + series[0].label + ' ' + fmt(lastV, { unit: unit }) + '.' : '') + (o.threshold ? ' ' + breaches + ' of ' + n + ' points above the ' + fmt(o.threshold.value, { unit: unit }) + ' limit.' : ''));
    var data = { labels: labels, unit: unit, tz: o.tz || '', threshold: o.threshold ? o.threshold.value : null, series: series.map(function (s) { return { label: s.label, values: s.values }; }) };
    var legend = series.length > 1 ? h`<span class="d-chart__legend">${series.map(function (s) { return h`<span class="d-chart__key"><span class="d-chart__swatch" data-tone="${s.tone}"></span>${s.label}</span>`; })}</span>` : '';
    var cols = [{ key: 'x', label: o.xTitle || 'Time' }].concat(series.map(function (s, i) { return { key: 's' + i, label: s.label + (unit ? ' (' + unit + ')' : ''), align: 'right' }; }));
    var rows = labels.map(function (l, i) { var r = { x: l }; series.forEach(function (s, si) { r['s' + si] = fmt(s.values[i]); }); return r; });
    return h`<figure class="d-chart d-chart--line" data-chart="${JSON.stringify(data)}">
      ${o.title || legend ? h`<figcaption class="d-chart__head">${o.title ? h`<span class="d-chart__title">${o.title}</span>` : ''}${legend}</figcaption>` : ''}
      <div class="d-chart__frame" style="--h:${height}px">
        <div class="d-chart__yaxis" aria-hidden="true">${yt}</div>
        <div class="d-chart__plot" role="img" aria-label="${summary}" tabindex="0">
          ${grid}${win}${thr}
          <svg class="d-chart__svg" viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">${raw(paths)}</svg>
          ${dots}
          <span class="d-chart__cross" hidden></span>
        </div>
        <div class="d-chart__xaxis" aria-hidden="true">${xt}</div>
      </div>
      ${o.xTitle || o.tz ? h`<div class="d-chart__xtitle" aria-hidden="true">${o.xTitle || ('Time (' + o.tz + ')')}</div>` : ''}
      ${o.table === false ? '' : tableFallback(o.title || 'Chart data', cols, rows)}
    </figure>`;
  }

  /* ------------------------------------------------------------ bars */
  function bars(o) {
    o = o || {};
    var items = toArr(o.items).map(function (it, i) { return { label: it.label, value: Number(it.value) || 0, display: it.display, tone: it.tone ? tone(it.tone, i) : (o.tone || 'series-1'), hint: it.hint }; });
    var max = o.max || Math.max.apply(null, items.map(function (i) { return i.value; }).concat([1]));
    var unit = o.unit || '';
    var summary = o.summary || ((o.title ? o.title + ': ' : '') + items.map(function (i) { return i.label + ' ' + (i.display || fmt(i.value, { unit: unit })); }).join(', '));
    var cols = [{ key: 'label', label: o.labelTitle || 'Item' }, { key: 'value', label: o.valueTitle || ('Value' + (unit ? ' (' + unit + ')' : '')), align: 'right' }];
    var rows = items.map(function (i) { return { label: i.label, value: i.display || fmt(i.value) }; });
    var head = o.title ? h`<figcaption class="d-chart__head"><span class="d-chart__title">${o.title}</span></figcaption>` : '';
    if (o.orientation === 'vertical') {
      var every = o.labelEvery || Math.max(1, Math.ceil(items.length / 8));
      var band = o.band ? h`<span class="d-vbars__band" style="--x:${(o.band.from / items.length * 100).toFixed(2)}%;--w:${((o.band.to - o.band.from) / items.length * 100).toFixed(2)}%"><span class="d-chart__window-label">${o.band.label || ''}</span></span>` : '';
      return h`<figure class="d-chart d-chart--vbars">${head}
        <div class="d-vbars" role="img" aria-label="${summary}" style="--h:${o.height || 160}px">${band}${items.map(function (it, i) {
          return h`<span class="d-vbars__col" title="${it.label}: ${it.display || fmt(it.value, { unit: unit })}"><span class="d-vbars__bar" data-tone="${it.tone}" style="--p:${(it.value / max * 100).toFixed(2)}%"></span></span>`;
        })}</div>
        <div class="d-vbars__labels" aria-hidden="true">${items.map(function (it, i) { return h`<span>${i % every === 0 ? it.label : ''}</span>`; })}</div>
        ${o.table === false ? '' : tableFallback(o.title || 'Chart data', cols, rows)}
      </figure>`;
    }
    return h`<figure class="d-chart d-chart--hbars">${head}
      <div class="d-hbars" role="img" aria-label="${summary}" style="--label-w:${o.labelWidth || 160}px">${items.map(function (it) {
        return h`<div class="d-hbars__row"><span class="d-hbars__label" title="${it.label}">${it.label}</span><span class="d-hbars__track"><span class="d-hbars__bar" data-tone="${it.tone}" style="--w:${Math.max(0.5, it.value / max * 100).toFixed(2)}%"></span><span class="d-hbars__value">${it.display || fmt(it.value, { unit: unit })}</span></span></div>`;
      })}</div>
      ${o.table === false ? '' : tableFallback(o.title || 'Chart data', cols, rows)}
    </figure>`;
  }

  /* ------------------------------------------------------------ funnel (horizontal bars, not trapezoids) */
  function funnel(o) {
    o = o || {};
    var st = toArr(o.stages).map(function (s) { return { label: s.label, value: Number(s.value) || 0, prev: s.prev !== undefined ? Number(s.prev) : null }; });
    if (!st.length) return raw('');
    var max = Math.max.apply(null, st.map(function (s) { return Math.max(s.value, s.prev || 0); }));
    var worst = -1, worstConv = 2;
    var convs = st.map(function (s, i) { if (!i) return null; var c = st[i - 1].value ? s.value / st[i - 1].value : 0; if (c < worstConv) { worstConv = c; worst = i; } return c; });
    var dropText = o.dropText || (worst > 0 ? 'Biggest drop: ' + Math.round((1 - worstConv) * 100) + '% of ' + st[worst - 1].label.toLowerCase() + ' do not reach ' + st[worst].label.toLowerCase() : '');
    var summary = o.summary || ((o.title ? o.title + ': ' : '') + st.map(function (s) { return s.label + ' ' + fmt(s.value); }).join(', ') + '. ' + dropText + '.');
    var cols = [{ key: 'label', label: 'Stage' }, { key: 'value', label: 'Leads', align: 'right' }, { key: 'conv', label: 'From previous', align: 'right' }].concat(st.some(function (s) { return s.prev !== null; }) ? [{ key: 'prev', label: o.prevLabel || 'Previous period', align: 'right' }] : []);
    var rows = st.map(function (s, i) { return { label: s.label, value: fmt(s.value), conv: i ? pct(convs[i] * 100) : '—', prev: s.prev !== null ? fmt(s.prev) : '—' }; });
    return h`<figure class="d-chart d-chart--funnel">
      ${o.title ? h`<figcaption class="d-chart__head"><span class="d-chart__title">${o.title}</span>${st.some(function (s) { return s.prev !== null; }) ? h`<span class="d-chart__legend"><span class="d-chart__key"><span class="d-funnel__tickkey"></span>${o.prevLabel || 'Previous period'}</span></span>` : ''}</figcaption>` : ''}
      <ol class="d-funnel" role="img" aria-label="${summary}">${st.map(function (s, i) {
        var conv = i ? h`<li class="d-funnel__conv" aria-hidden="true"><span class="${i === worst ? 'is-worst' : ''}">${icon('arrow-down', { size: 12 })}${pct(convs[i] * 100)}</span></li>` : '';
        return h`${conv}<li class="d-funnel__row"><span class="d-funnel__label"><span class="d-funnel__name">${s.label}</span><span class="d-funnel__count">${fmt(s.value)}</span></span><span class="d-funnel__track"><span class="d-funnel__bar" data-n="${Math.min(i + 1, 6)}" style="--w:${Math.max(0.5, s.value / max * 100).toFixed(2)}%"></span>${s.prev !== null ? h`<span class="d-funnel__prev" style="--w:${(s.prev / max * 100).toFixed(2)}%" title="Previous period: ${fmt(s.prev)}"></span>` : ''}</span></li>`;
      })}</ol>
      ${dropText ? h`<p class="d-funnel__drop">${icon('alert-triangle', { size: 14 })}<span>${dropText}</span></p>` : ''}
      ${o.table === false ? '' : tableFallback(o.title || 'Funnel data', cols, rows)}
    </figure>`;
  }

  function ring(p, o) {
    o = o || {};
    return ui().progressRing ? ui().progressRing(p, { size: o.size || 64, label: o.label, tone: o.tone, valueLabel: o.valueLabel, checkAtFull: false }) : raw('');
  }

  /* ------------------------------------------------------------ interaction: crosshair + shared tooltip + keyboard */
  var tip = null;
  function tooltip() {
    if (tip && tip.isConnected) return tip;
    tip = document.createElement('div');
    tip.className = 'd-tooltip';
    tip.setAttribute('role', 'presentation');
    tip.hidden = true;
    document.body.appendChild(tip);
    return tip;
  }
  function chartData(plot) {
    var fig = plot.closest('.d-chart');
    if (!fig) return null;
    if (fig.__data) return fig.__data;
    try { fig.__data = JSON.parse(fig.getAttribute('data-chart') || 'null'); } catch (e) { fig.__data = null; }
    return fig.__data;
  }
  function showAt(plot, idx, clientX, clientY, announce) {
    var d = chartData(plot);
    if (!d || !d.series || !d.series.length) return;
    var n = Math.max(d.labels.length, d.series[0].values.length);
    idx = Math.max(0, Math.min(n - 1, idx));
    plot.__idx = idx;
    var cross = plot.querySelector('.d-chart__cross');
    var x = n > 1 ? idx / (n - 1) * 100 : 0;
    if (cross) { cross.hidden = false; cross.style.setProperty('--x', x.toFixed(2) + '%'); }
    var t = tooltip();
    var lbl = (d.labels[idx] || '') + (d.tz && String(d.labels[idx] || '').indexOf(d.tz) === -1 ? ' ' + d.tz : '');
    var lines = d.series.map(function (s) {
      var v = s.values[idx];
      var over = d.threshold !== null && v > d.threshold;
      return h`<div class="d-tooltip__row"><span>${s.label}</span><strong>${fmt(v, { unit: d.unit })}</strong></div>${over ? h`<div class="d-tooltip__warn">Above the ${fmt(d.threshold, { unit: d.unit })} limit</div>` : ''}`;
    });
    t.innerHTML = String(h`<div class="d-tooltip__title">${lbl}</div>${lines}`);
    t.hidden = false;
    var r = plot.getBoundingClientRect();
    var px = clientX !== undefined ? clientX : r.left + r.width * x / 100;
    var py = clientY !== undefined ? clientY : r.top + 12;
    var tw = t.offsetWidth, th = t.offsetHeight;
    var left = px + 14; if (left + tw > window.innerWidth - 8) left = px - tw - 14;
    var top = py - th - 10; if (top < 8) top = py + 16;
    t.style.setProperty('--x', Math.round(left) + 'px');
    t.style.setProperty('--y', Math.round(top) + 'px');
    if (announce && AIAE.a11y) {
      var s0 = d.series[0], v0 = s0.values[idx];
      AIAE.a11y.announce(lbl + ', ' + s0.label + ' ' + fmt(v0, { unit: d.unit }) + (d.threshold !== null ? (v0 > d.threshold ? ', above the ' : ', within the ') + fmt(d.threshold, { unit: d.unit }) + ' limit' : ''));
    }
  }
  function hideTip(plot) {
    if (tip) tip.hidden = true;
    var cross = plot && plot.querySelector('.d-chart__cross');
    if (cross) cross.hidden = true;
  }
  function idxFromEvent(plot, ev) {
    var d = chartData(plot);
    if (!d) return 0;
    var n = Math.max(d.labels.length, d.series[0] ? d.series[0].values.length : 0);
    var r = plot.getBoundingClientRect();
    return Math.round((ev.clientX - r.left) / Math.max(1, r.width) * (n - 1));
  }
  var hoverPlot = null;
  document.addEventListener('mousemove', function (ev) {
    var plot = ev.target && ev.target.closest ? ev.target.closest('.d-chart--line .d-chart__plot') : null;
    if (plot) { hoverPlot = plot; showAt(plot, idxFromEvent(plot, ev), ev.clientX, ev.clientY, false); }
    else if (hoverPlot) { if (document.activeElement !== hoverPlot) hideTip(hoverPlot); hoverPlot = null; }
  });
  document.addEventListener('keydown', function (ev) {
    var plot = ev.target;
    if (!plot || !plot.classList || !plot.classList.contains('d-chart__plot')) return;
    var cur = plot.__idx === undefined ? -1 : plot.__idx;
    if (ev.key === 'ArrowRight') { ev.preventDefault(); showAt(plot, cur + 1, undefined, undefined, true); }
    else if (ev.key === 'ArrowLeft') { ev.preventDefault(); showAt(plot, cur < 0 ? 0 : cur - 1, undefined, undefined, true); }
    else if (ev.key === 'Home') { ev.preventDefault(); showAt(plot, 0, undefined, undefined, true); }
    else if (ev.key === 'End') { ev.preventDefault(); showAt(plot, 1e9, undefined, undefined, true); }
    else if (ev.key === 'Escape') { hideTip(plot); }
  });
  document.addEventListener('focusout', function (ev) { if (ev.target && ev.target.classList && ev.target.classList.contains('d-chart__plot')) hideTip(ev.target); });

  W.charts = { sparkline: sparkline, line: line, bars: bars, funnel: funnel, ring: ring, scaleLinear: scaleLinear, niceTicks: niceTicks, fmt: fmt };
})();
