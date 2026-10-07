/* AIAE Lead Nurturing — widgets/diff-viewer.js. Owner: package B5.
 * AIAE.widgets.diff — code review diff viewer (in-canvas file list, split/unified, syntax highlight, Viewed, comments).
 *
 *   AIAE.widgets.diff.html(files, opts)        → SafeHTML (pages put it straight into their view)
 *   AIAE.widgets.diff.render(el, files, opts)  → renders into el; stand-alone pages get working controls through the
 *                                                 global actions below (pages override them by name to keep state in the store)
 *   AIAE.widgets.diff.stats(file)              → { add, del }
 * files: [{ path, status:'A'|'M', lang:'python'|'tsx', hunks:[{ oldStart, newStart, lines:[' ctx','+add','-del'] }] }]
 * opts:  { mode:'split'|'unified', file, viewed:{path:true}, comments:{ 'path:line':[{by,at,text}] }, commentOpen:'path:line',
 *          note, market }
 * Actions emitted (data-action): diff-file (data-path), diff-mode (data-value), diff-viewed (data-path),
 *   diff-comment-open (data-key), diff-comment-cancel, form diff-comment (fields key, text). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw, esc = U.esc;
  AIAE.widgets = AIAE.widgets || {};

  var KW = {
    python: /\b(def|return|if|elif|else|for|in|not|and|or|is|None|True|False|import|from|as|class|with|lambda|assert|while|pass)\b/g,
    tsx: /\b(export|function|const|let|return|import|from|type|interface|undefined|null|true|false|new|if|else)\b/g
  };
  function icon(n, o) { return AIAE.ui && AIAE.ui.icon ? AIAE.ui.icon(n, o) : ''; }
  /* Tokenise one line: strings and comments first, then keywords/numbers in the remaining code. */
  function highlight(text, lang) {
    var out = '';
    var re = lang === 'python' ? /("""[^]*?"""|"[^"]*"|'[^']*'|#.*$)/g : /("[^"]*"|'[^']*'|`[^`]*`|\/\/.*$)/g;
    var last = 0, m;
    function code(s) {
      var e = esc(s);
      var kw = KW[lang] || KW.python;
      return e.replace(kw, '<span class="d-tok-k">$1</span>').replace(/(^|[^&#\w])(\d+)(?![\w;])/g, '$1<span class="d-tok-n">$2</span>');
    }
    while ((m = re.exec(text))) {
      out += code(text.slice(last, m.index));
      var tok = m[0];
      var cls = /^(#|\/\/)/.test(tok) ? 'd-tok-c' : 'd-tok-s';
      out += '<span class="' + cls + '">' + esc(tok) + '</span>';
      last = m.index + tok.length;
    }
    out += code(text.slice(last));
    return out;
  }
  function stats(file) {
    var add = 0, del = 0;
    (file.hunks || []).forEach(function (hk) { hk.lines.forEach(function (l) { if (l[0] === '+') add++; else if (l[0] === '-') del++; }); });
    return { add: add, del: del };
  }
  /* Rows with old/new line numbers. */
  function rowsOf(hk) {
    var o = hk.oldStart, n = hk.newStart, rows = [];
    hk.lines.forEach(function (l) {
      var t = l[0], text = l.slice(1);
      if (t === '+') rows.push({ type: 'add', newNo: n++, text: text });
      else if (t === '-') rows.push({ type: 'del', oldNo: o++, text: text });
      else rows.push({ type: 'ctx', oldNo: o++, newNo: n++, text: text });
    });
    return rows;
  }
  function splitPairs(rows) {
    var out = [], i = 0;
    while (i < rows.length) {
      if (rows[i].type === 'ctx') { out.push({ left: rows[i], right: rows[i] }); i++; continue; }
      var dels = [], adds = [];
      while (i < rows.length && rows[i].type === 'del') dels.push(rows[i++]);
      while (i < rows.length && rows[i].type === 'add') adds.push(rows[i++]);
      for (var k = 0; k < Math.max(dels.length, adds.length); k++) out.push({ left: dels[k] || null, right: adds[k] || null });
    }
    return out;
  }
  function commentBlock(file, key, opts, colspan) {
    var list = (opts.comments || {})[key] || [];
    var open = opts.commentOpen === key;
    if (!list.length && !open) return '';
    var ui = AIAE.ui;
    var thread = list.map(function (c) {
      var p = AIAE.person(c.by) || { name: c.by || 'Reviewer' };
      return h`<div class="d-diff__comment">${ui.avatar(p, { size: 24, decorative: true })}<div><div class="d-diff__cmeta"><strong>${p.name}</strong><span>${c.at ? U.fmtDateTime(c.at, opts.market || 'JP') : ''}</span></div><p>${c.text}</p></div></div>`;
    });
    var form = open ? h`<form class="d-diff__cform" data-form="diff-comment"><input type="hidden" name="key" value="${key}"><label class="sr-only" for="dc-${key.replace(/[^a-z0-9]/gi, '-')}">Comment on line</label><textarea class="c-textarea" id="dc-${key.replace(/[^a-z0-9]/gi, '-')}" name="text" rows="2" placeholder="Comment for the coding agent" autofocus></textarea><div class="d-diff__cactions">${ui.button({ label: 'Cancel', variant: 'tertiary', size: 'sm', action: 'diff-comment-cancel' })}<button type="submit" class="c-btn c-btn--primary c-btn--sm"><span class="c-btn__label">Add comment</span></button></div></form>` : '';
    return h`<tr class="d-diff__crow"><td colspan="${colspan}"><div class="d-diff__thread">${thread}${form}</div></td></tr>`;
  }
  function num(n, key) {
    if (n === undefined || n === null) return h`<td class="d-diff__num"></td>`;
    return h`<td class="d-diff__num"><button type="button" class="d-diff__lnbtn" data-action="diff-comment-open" data-key="${key}" aria-label="Comment on line ${n}" title="Comment on line ${n}">${n}</button></td>`;
  }
  function cell(row, lang) {
    if (!row) return h`<td class="d-diff__code is-empty"></td>`;
    var mark = row.type === 'add' ? '+' : row.type === 'del' ? '-' : ' ';
    return h`<td class="d-diff__code" data-type="${row.type}"><span class="d-diff__mark" aria-hidden="true">${mark}</span>${raw(highlight(row.text, lang))}</td>`;
  }
  function fileBody(file, opts) {
    var mode = opts.mode === 'unified' || file.status === 'A' ? 'unified' : 'split';
    var body = [];
    (file.hunks || []).forEach(function (hk) {
      var rows = rowsOf(hk);
      var s = { a: 0, d: 0 };
      rows.forEach(function (r) { if (r.type !== 'add') s.d++; if (r.type !== 'del') s.a++; });
      var head = '@@ -' + hk.oldStart + ',' + s.d + ' +' + hk.newStart + ',' + s.a + ' @@';
      body.push(h`<tr class="d-diff__hunk"><td colspan="${mode === 'split' ? 4 : 3}">${head}</td></tr>`);
      if (mode === 'split') {
        splitPairs(rows).forEach(function (p) {
          var key = file.path + ':' + (p.right ? p.right.newNo : 'o' + p.left.oldNo);
          body.push(h`<tr>${num(p.left && p.left.oldNo, file.path + ':o' + (p.left && p.left.oldNo))}${cell(p.left && p.left.type !== 'add' ? p.left : null, file.lang)}${num(p.right && p.right.newNo, key)}${cell(p.right && p.right.type !== 'del' ? p.right : null, file.lang)}</tr>`);
          body.push(commentBlock(file, key, opts, 4));
        });
      } else {
        rows.forEach(function (r) {
          var key = file.path + ':' + (r.newNo !== undefined ? r.newNo : 'o' + r.oldNo);
          body.push(h`<tr><td class="d-diff__num">${r.oldNo || ''}</td>${num(r.newNo, key)}${cell(r, file.lang)}</tr>`);
          body.push(commentBlock(file, key, opts, 3));
        });
      }
    });
    var cols = mode === 'split' ? h`<colgroup><col class="d-diff__ncol"><col><col class="d-diff__ncol"><col></colgroup>` : h`<colgroup><col class="d-diff__ncol"><col class="d-diff__ncol"><col></colgroup>`;
    return h`<table class="d-diff__table" data-mode="${mode}">${cols}<tbody>${body}</tbody></table>`;
  }
  function commentCount(path, opts) {
    var n = 0;
    Object.keys(opts.comments || {}).forEach(function (k) { if (k.indexOf(path + ':') === 0) n += (opts.comments[k] || []).length; });
    return n;
  }
  function html(files, opts) {
    opts = opts || {};
    files = files || [];
    var ui = AIAE.ui;
    var cur = files.filter(function (x) { return x.path === opts.file; })[0] || files[0];
    if (!cur) return ui.emptyState({ icon: 'code', title: 'No changed files yet', body: 'Files appear here after the first build.', boxed: true });
    var viewed = opts.viewed || {};
    var nViewed = files.filter(function (x) { return viewed[x.path]; }).length;
    var tot = files.reduce(function (a, x) { var s = stats(x); a.add += s.add; a.del += s.del; return a; }, { add: 0, del: 0 });
    var list = files.map(function (x) {
      var s = stats(x);
      var name = x.path.split('/').pop(), dir = x.path.slice(0, x.path.length - name.length);
      var cc = commentCount(x.path, opts);
      return h`<li><button type="button" class="d-diff__fileitem${x.path === cur.path ? ' is-active' : ''}" data-action="diff-file" data-path="${x.path}"${raw(x.path === cur.path ? ' aria-current="true"' : '')} title="${x.path}">
        <span class="d-diff__badge" data-status="${x.status}" title="${x.status === 'A' ? 'Added' : 'Modified'}">${x.status}</span>
        <span class="d-diff__fname"><span class="d-diff__fbase">${name}</span><span class="d-diff__fdir">${dir}</span></span>
        <span class="d-diff__fstat"><span class="d-diff__add">+${s.add}</span>${s.del ? h`<span class="d-diff__del">−${s.del}</span>` : ''}</span>
        ${cc ? h`<span class="d-diff__fcount" title="${U.plural(cc, 'comment')}">${icon('comment', { size: 12 })}${cc}</span>` : ''}
        ${viewed[x.path] ? h`<span class="d-diff__fviewed" title="Viewed">${icon('check', { size: 14 })}</span>` : ''}
      </button></li>`;
    });
    var s = stats(cur);
    var mode = opts.mode === 'unified' ? 'unified' : 'split';
    var isViewed = !!viewed[cur.path];
    return h`<div class="d-diff" data-tour="${opts.tour || 'diff'}">
      <nav class="d-diff__files" aria-label="Changed files">
        <div class="d-diff__fileshead"><span>${U.plural(files.length, 'file')} changed</span><span class="d-diff__totals"><span class="d-diff__add">+${tot.add}</span> <span class="d-diff__del">−${tot.del}</span></span></div>
        <div class="d-diff__progress">${ui.progressBar(files.length ? nViewed / files.length * 100 : 0, { size: 4, label: 'Files viewed', autoTone: false })}<span>${nViewed} of ${files.length} viewed</span></div>
        <ul class="d-diff__filelist">${list}</ul>
        ${opts.note ? h`<p class="d-diff__note">${icon('git-pull-request', { size: 14 })}<span>${opts.note}</span></p>` : ''}
      </nav>
      <section class="d-diff__main" aria-label="${cur.path}">
        <header class="d-diff__head">
          <div class="d-diff__path"><span class="d-diff__badge" data-status="${cur.status}">${cur.status}</span><code>${cur.path}</code><span class="d-diff__add">+${s.add}</span>${s.del ? h`<span class="d-diff__del">−${s.del}</span>` : ''}</div>
          <div class="d-diff__tools">
            ${ui.segmented({ name: 'diff-mode', size: 'sm', label: 'Diff layout', active: mode, action: 'diff-mode', items: [{ key: 'split', label: 'Split' }, { key: 'unified', label: 'Unified' }] })}
            <label class="d-diff__viewed"><input type="checkbox" data-action="diff-viewed" data-path="${cur.path}"${raw(isViewed ? ' checked' : '')}><span>Viewed</span></label>
          </div>
        </header>
        <div class="d-diff__scroll" data-preserve-scroll="diff">${fileBody(cur, opts)}</div>
        <p class="d-diff__hint">${icon('comment', { size: 14 })}<span>Select a line number to leave a comment for the coding agent.</span></p>
      </section>
    </div>`;
  }

  /* Stand-alone state (pages override these actions to keep state in the store). */
  var standalone = typeof WeakMap === 'function' ? new WeakMap() : null;
  function render(el, files, opts) {
    if (!el) return;
    opts = Object.assign({ viewed: {}, comments: {} }, opts || {});
    if (standalone) standalone.set(el, { files: files, opts: opts });
    el.setAttribute('data-diff-host', '');
    el.innerHTML = String(html(files, opts));
  }
  function hostOf(el) {
    var host = el && el.closest ? el.closest('[data-diff-host]') : null;
    return host && standalone && standalone.get(host) ? { el: host, st: standalone.get(host) } : null;
  }
  function update(el, patch) {
    var x = hostOf(el);
    if (!x) return;
    Object.assign(x.st.opts, patch);
    render(x.el, x.st.files, x.st.opts);
  }
  var A = AIAE.actions = AIAE.actions || {};
  A['diff-file'] = function (ctx, el) { update(el, { file: el.getAttribute('data-path'), commentOpen: null }); };
  A['diff-mode'] = function (ctx, el) { update(el, { mode: el.getAttribute('data-value') }); };
  A['diff-viewed'] = function (ctx, el) {
    var x = hostOf(el); if (!x) return;
    var v = Object.assign({}, x.st.opts.viewed); v[el.getAttribute('data-path')] = !!el.checked;
    update(el, { viewed: v });
  };
  A['diff-comment-open'] = function (ctx, el) { update(el, { commentOpen: el.getAttribute('data-key') }); };
  A['diff-comment-cancel'] = function (ctx, el) { update(el, { commentOpen: null }); };
  AIAE.forms = AIAE.forms || {};
  AIAE.forms['diff-comment'] = function (ctx, form, data) {
    var x = hostOf(form); if (!x || !String(data.text || '').trim()) return;
    var c = Object.assign({}, x.st.opts.comments);
    c[data.key] = (c[data.key] || []).concat([{ by: (ctx.user && ctx.user.id) || ctx.session.userId, at: Date.now(), text: String(data.text).trim() }]);
    update(form, { comments: c, commentOpen: null });
  };

  AIAE.widgets.diff = { html: html, render: render, stats: stats, highlight: highlight };
})();
