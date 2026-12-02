/* AIAE Lead Management — widgets/code-editor.js.
 * The code editor on the review screen: a file explorer, an editable code pane and the AI review rail.
 *
 * The editor works on one working copy of the code: the code AIAE generated (base) and what is on the
 * branch now (current). After a save AIAE re-checks that copy against the approved requirements and the
 * scenario checks, and asks about anything that no longer matches. The reviewer's decision and AIAE's own
 * fix are applied to the same copy, so the code the reviewer wrote and the code AIAE generated end up in
 * one file that passes the same checks.
 *
 *   AIAE.widgets.codeEditor.open(ctx, { path })              → opens the code editor overlay
 *   AIAE.widgets.codeEditor.seedDemo(ctx, 'break-consent')   → demo: a reviewer change that breaks REQ-02
 *   AIAE.widgets.codeEditor.seedDemo(ctx, 'applied')         → demo: the same change after AIAE's fix
 *   AIAE.widgets.codeEditor.open(ctx, { readOnly: true, files, path, railHtml, crumb })
 *                                                              → read-only view of supplied files (illustrative or recorded); no edit, save or analysis
 */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  function ui() { return AIAE.ui || {}; }
  function icon(n, o) { return ui().icon ? ui().icon(n, o) : raw(''); }
  function analyzer() { return AIAE.buildAnalyzer; }

  /* ---------------------------------------------------------------- working copy */
  function codeOf(ctx) { return (ctx.sys && ctx.sys.build && ctx.sys.build.code) || null; }
  function storeFiles(ctx) { var c = codeOf(ctx); return (c && c.files) || {}; }
  function copyFiles(ctx) {
    var out = {}, src = storeFiles(ctx);
    Object.keys(src).forEach(function (p) {
      var f = src[p];
      out[p] = { old: f.old || '', base: f.base || '', current: f.current || '', status: f.status, lang: f.lang, byUser: !!f.byUser, byAiae: !!f.byAiae };
    });
    return out;
  }
  function pathsOf(files) { return Object.keys(files).sort(); }
  function authorOf(f) {
    if (f.byUser && f.byAiae) return { label: 'Changed by you and AIAE', cls: 'both' };
    if (f.byUser) return { label: 'Changed by you', cls: 'user' };
    return { label: 'Written by AIAE', cls: 'aiae' };
  }
  /* The file tree: folders first, then files, both alphabetical. */
  function treeOf(files) {
    var root = { name: '', type: 'dir', children: [] };
    pathsOf(files).forEach(function (p) {
      var parts = p.split('/'), node = root, i, j, next;
      for (i = 0; i < parts.length - 1; i++) {
        next = null;
        for (j = 0; j < node.children.length; j++) if (node.children[j].name === parts[i]) next = node.children[j];
        if (!next) { next = { name: parts[i], type: 'dir', children: [] }; node.children.push(next); }
        node = next;
      }
      node.children.push({ name: parts[parts.length - 1], type: 'file', path: p });
    });
    function sort(node) {
      node.children.sort(function (a, b) {
        if (a.type !== b.type) return a.type === 'dir' ? -1 : 1;
        return a.name < b.name ? -1 : a.name > b.name ? 1 : 0;
      });
      node.children.forEach(function (c) { if (c.type === 'dir') sort(c); });
    }
    sort(root);
    return root;
  }
  function treeHtml(node, S, depth) {
    if (!node.children.length) return '';
    return h`<ul class="d-ced__treelist" role="${depth === 0 ? 'tree' : 'group'}">${node.children.map(function (c) {
      if (c.type === 'dir') return h`<li role="treeitem" aria-expanded="true"><span class="d-ced__folder">${icon('folder', { size: 14 })}<span>${c.name}</span></span>${treeHtml(c, S, depth + 1)}</li>`;
      var f = S.files[c.path], a = authorOf(f);
      return h`<li role="treeitem" aria-selected="${c.path === S.active ? 'true' : 'false'}">
        <button type="button" class="d-ced__file${c.path === S.active ? ' is-active' : ''}" data-path="${c.path}" data-handled>
          <span class="d-ced__badge" data-status="${f.status}" title="${f.status === 'A' ? 'Added' : f.status === 'D' ? 'Deleted' : 'Modified'}">${f.status}</span>
          <span class="d-ced__fname">${c.name}</span>
          ${a.cls === 'user' || a.cls === 'both' ? h`<span class="d-ced__dot" data-by="${a.cls}" title="${a.label}"></span>` : ''}
        </button></li>`;
    })}</ul>`;
  }

  /* ---------------------------------------------------------------- demo state */
  /* The reviewer version used in the demo: their own structure, but the do-not-contact check is gone. */
  var REVIEWER_CONSENT = [
    '"""Consent per channel, opt-out and do-not-contact (REQ-02)."""',
    '',
    '',
    'def can_contact(lead, channel: str) -> bool:',
    '    # Reviewer change: the opt-out is checked first',
    '    if lead.opted_out:',
    '        record(lead.id, "hold", rule="REQ-02 opt-out")',
    '        return False',
    '    allowed = lead.consent.get(channel) is True',
    '    if not allowed:',
    '        record(lead.id, "hold", rule="REQ-02 consent", channel=channel)',
    '    return allowed'
  ].join('\n');
  function applyFixTo(text, id) {
    var a = analyzer();
    if (!a) return null;
    return a.fix(id, text);
  }

  /* ---------------------------------------------------------------- open
   * The editor is a plain overlay (not a native dialog) so the demo tour panel and the
   * spotlight stay on top of it while the presenter walks through the flow. */
  /* Files supplied for the read-only view: { path, old, current, status:'A'|'M'|'D', lang }. */
  function suppliedFiles(list) {
    var out = {};
    (list || []).forEach(function (f) { out[f.path] = { old: f.old || '', base: f.old || '', current: f.current || '', status: f.status || 'M', lang: f.lang || 'python', byUser: false, byAiae: false }; });
    return out;
  }
  function open(ctx, opts) {
    opts = opts || {};
    if (!AIAE.preview && !opts.readOnly) { ui().toast({ tone: 'info', text: 'Use the Build candidate source and proposal inspector. The legacy simulated editor cannot write saved code.' }); return; }
    var files = opts.readOnly ? suppliedFiles(opts.files) : copyFiles(ctx);
    var list = pathsOf(files);
    if (!list.length) {
      ui().toast({ tone: 'info', text: 'There is no editable code for this lead management system yet.' });
      return null;
    }
    var S = {
      ctx: ctx, sysId: ctx.sys.id, files: files, paths: list,
      active: opts.path && files[opts.path] ? opts.path : list[0],
      dirty: false, decisions: {}, findings: [], checks: null, el: null, closed: false,
      readOnly: !!opts.readOnly, railHtml: opts.railHtml || null, crumb: opts.crumb || null
    };
    if (!S.readOnly) compute(S);
    var root = document.getElementById('overlays') || document.body;
    var back = document.createElement('div');
    back.className = 'd-ced__backdrop';
    back.setAttribute('data-ced-close', '');
    back.setAttribute('data-handled', '');
    var panel = document.createElement('div');
    panel.className = 'd-ced';
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-modal', 'true');
    panel.setAttribute('aria-label', opts.readOnly ? 'Code editor' : 'Edit code');
    panel.setAttribute('data-tour', opts.tour || 'code-editor');
    panel.setAttribute('tabindex', '-1');
    root.appendChild(back);
    root.appendChild(panel);
    S.panel = panel;
    S.back = back;
    S.restore = AIAE.a11y ? AIAE.a11y.rememberFocus() : null;
    S.onKey = function (ev) {
      if (ev.key !== 'Escape' || document.querySelector('dialog[open]')) return;
      ev.preventDefault();
      leave(S);
    };
    document.body.classList.add('has-ced');
    document.addEventListener('keydown', S.onKey, true);
    mount(panel, S);
    return { close: function () { close(S); } };
  }
  /* Back to the review screen. Unsaved edits are not checked yet, so ask before they are lost
     (the tour preview never saves, so it just goes back). */
  function leave(S) {
    if (S.closed) return;
    if (S.dirty && !AIAE.preview) {
      if (S.leaving) return;
      S.leaving = true;
      ui().confirm({
        title: 'Go back without saving?', tone: 'danger',
        body: 'You changed code that AIAE has not checked yet. If you go back now, those changes are lost.',
        confirmLabel: 'Discard and go back', cancelLabel: 'Keep editing'
      }).then(function (ok) { S.leaving = false; if (ok) close(S); });
      return;
    }
    close(S);
  }
  function close(S) {
    if (S.closed) return;
    S.closed = true;
    document.body.classList.remove('has-ced');
    stopSim(S);
    if (S.release) S.release();
    if (S.onKey) document.removeEventListener('keydown', S.onKey, true);
    if (S.bus) S.bus();
    S.bus = null;
    if (S.panel && S.panel.parentNode) S.panel.parentNode.removeChild(S.panel);
    if (S.back && S.back.parentNode) S.back.parentNode.removeChild(S.back);
    if (S.restore && AIAE.a11y) AIAE.a11y.restoreFocus(S.restore);
  }

  /* ---------------------------------------------------------------- mount */
  function mount(d, S) {
    S.el = d;
    var sys = S.ctx.sys || {};
    d.innerHTML = String(h`<div class="c-overlay__head d-ced__bar">
        <button type="button" class="c-btn c-btn--secondary d-ced__back" data-ced-close data-handled title="Back to review (Esc)">${icon('arrow-left', { size: 16 })}<span>Back to review</span></button>
        <div class="c-overlay__headtext d-ced__titles">
          <p class="d-ced__crumb">${sys.shortName || sys.name || 'System'} \u00b7 Build \u00b7 Review &amp; approve</p>
          <h2 class="c-overlay__title">Edit code</h2>
        </div>
        <p class="c-overlay__desc d-ced__desc">Your changes are shown in the diff and re-checked by AIAE.</p>
      </div>
      <div class="c-overlay__form">
        <div class="c-overlay__body">
          <div class="d-ced__grid">
            <nav class="d-ced__explorer" aria-label="Changed files">
              <div class="d-ced__exhead"><span>Explorer</span><span class="d-ced__excount"></span></div>
              <div class="d-ced__tree"></div>
              <div class="d-ced__exfoot"></div>
            </nav>
            <section class="d-ced__main" aria-label="Code">
              <header class="d-ced__head">
                <span class="d-ced__badge" data-status="A"></span>
                <code class="d-ced__path"></code>
                <span class="d-ced__by"></span>
              </header>
              <div class="d-ced__editor">
                <div class="d-ced__gutter" aria-hidden="true"></div>
                <div class="d-ced__code">
                  <pre class="d-ced__hl" aria-hidden="true"><code></code></pre>
                  <textarea class="d-ced__input" spellcheck="false" autocomplete="off" autocapitalize="off" autocorrect="off" aria-label="Code"></textarea>
                </div>
              </div>
              <div class="d-ced__statusbar">
                <span class="d-ced__pos">Ln 1, Col 1</span>
                <span class="d-ced__lang"></span>
                <span>Spaces: 4</span>
                <span>UTF-8</span>
                <span class="d-ced__savestate"></span>
              </div>
            </section>
            <aside class="d-ced__rail" aria-label="AIAE code review" data-tour="ai-review">
              <div class="d-ced__railhead">
                <span class="d-ced__railtitle">${icon('sparkles', { size: 16 })}<span>AIAE code review</span></span>
                <span class="d-ced__railstate"></span>
              </div>
              <div class="d-ced__checks" data-tour="ai-checks"></div>
              <div class="d-ced__sim"></div>
              <div class="d-ced__findings"></div>
              <div class="d-ced__rules"></div>
              <div class="d-ced__demo"></div>
            </aside>
          </div>
        </div>
        <div class="c-overlay__foot">
          <span class="d-ced__footstatus"></span>
          <button type="button" class="c-btn c-btn--tertiary d-ced__revert" data-handled>Revert</button>
          <button type="button" class="c-btn c-btn--primary d-ced__save" data-handled>Save changes</button>
        </div>
      </div>`);

    var ta = d.querySelector('.d-ced__input');
    if (S.readOnly) {
      d.classList.add('is-readonly');
      ta.readOnly = true; ta.setAttribute('aria-readonly', 'true'); ta.setAttribute('aria-label', 'Code file');
      d.querySelector('.c-overlay__title').textContent = 'Code editor';
      d.querySelector('.d-ced__crumb').textContent = (sys.shortName || sys.name || 'System') + ' \u00b7 Build \u00b7 ' + (S.crumb || 'What changed');
      d.querySelector('.d-ced__desc').textContent = 'Inspect the proposed file and its linked review.';
      var backLabels = d.querySelectorAll('.d-ced__back span'); backLabels[backLabels.length - 1].textContent = 'Back to code changes';
      d.querySelector('.d-ced__railtitle span').textContent = 'Sample review';
      d.querySelector('.d-ced__save').hidden = true;
      d.querySelector('.d-ced__revert').hidden = true;
    } else {
    ta.addEventListener('input', function () { onInput(S); });
    ta.addEventListener('keydown', function (ev) { onKey(S, ev); });
    ta.addEventListener('keyup', function () { position(S); });
    ta.addEventListener('click', function () { position(S); });
    }
    ta.addEventListener('keyup', function () { position(S); });
    ta.addEventListener('click', function () { position(S); });
    ta.addEventListener('scroll', function () { syncScroll(S); });

    d.querySelector('.d-ced__tree').addEventListener('click', function (ev) {
      var b = ev.target.closest('.d-ced__file');
      if (!b || !d.contains(b)) return;
      ev.preventDefault();
      setActive(S, b.getAttribute('data-path'));
    });
    d.addEventListener('click', function (ev) {
      var b = ev.target.closest('[data-cedact]');
      if (!b || !d.contains(b)) return;
      ev.preventDefault();
      var act = b.getAttribute('data-cedact'), id = b.getAttribute('data-fid');
      if (act === 'fix') applyFix(S, id);
      else if (act === 'keep') openKeep(S, id, b);
      else if (act === 'keepconfirm') confirmKeep(S, id);
      else if (act === 'rule') showRule(S, id);
      else if (act === 'keepecancel') closeKeep(S, id);
      else if (act === 'savecheck') save(S);
      else if (act === 'demo') simulate(S);
    });
    d.querySelector('.d-ced__save').addEventListener('click', function () { save(S); });
    d.querySelector('.d-ced__revert').addEventListener('click', function () { revert(S); });
    d.addEventListener('click', function (ev) {
      var b = ev.target.closest('[data-ced-close]');
      if (!b || !d.contains(b)) return;
      ev.preventDefault();
      leave(S);
    });

    S.bus = AIAE.bus.on('job', function (p) {
      if (!p || p.sysId !== S.sysId || p.key !== 'build.analyze') return;
      if (p.type === 'done') compute(S);
      renderRail(S);
    });
    renderAll(S);
    S.release = AIAE.a11y ? AIAE.a11y.trapFocus(d, { initial: d.querySelector('.d-ced__input') }) : null;
    setTimeout(function () { var t = d.querySelector('.d-ced__input'); if (t) t.focus(); }, 40);
  }

  /* ---------------------------------------------------------------- rendering */
  function renderAll(S) {
    renderExplorer(S);
    renderCode(S);
    renderRail(S);
    renderStatus(S);
  }
  function renderExplorer(S) {
    var root = treeOf(S.files);
    var box = S.el.querySelector('.d-ced__tree');
    box.innerHTML = String(treeHtml(root, S, 0));
    var nAdd = 0, nMod = 0, nDel = 0;
    S.paths.forEach(function (p) { var st = S.files[p].status; if (st === 'A') nAdd++; else if (st === 'D') nDel++; else nMod++; });
    S.el.querySelector('.d-ced__excount').textContent = S.paths.length + ' files';
    S.el.querySelector('.d-ced__exfoot').textContent = nAdd + ' added · ' + nMod + ' modified' + (nDel ? ' · ' + nDel + ' deleted' : '');
  }
  function renderCode(S) {
    var f = S.files[S.active];
    if (!f) return;
    var ta = S.el.querySelector('.d-ced__input');
    if (ta.value !== f.current) ta.value = f.current;
    var a = authorOf(f);
    S.el.querySelector('.d-ced__path').textContent = S.active;
    var badge = S.el.querySelector('.d-ced__head .d-ced__badge');
    badge.textContent = f.status;
    badge.setAttribute('data-status', f.status);
    var by = S.el.querySelector('.d-ced__by');
    by.textContent = S.readOnly ? 'Proposed change' : a.label;
    by.setAttribute('data-by', S.readOnly ? 'ref' : a.cls);
    S.el.querySelector('.d-ced__lang').textContent = f.lang === 'tsx' ? 'TSX' : 'Python';
    paint(S, f.current);
    position(S);
  }
  function paint(S, text) {
    var f = S.files[S.active] || { lang: 'python' };
    var code = S.el.querySelector('.d-ced__hl code');
    var html = (W.diff && W.diff.highlight) ? W.diff.highlight(text, f.lang) : esc(text);
    code.innerHTML = html + (/\n$/.test(text) ? '\n' : '');
    var lines = text.split('\n').length, out = [], i, marks = S.readOnly ? lineMarks(f, lines) : null;
    for (i = 1; i <= lines; i++) out.push('<span' + (marks && marks[i] ? ' class="is-' + marks[i] + '"' : '') + '>' + i + '</span>');
    S.el.querySelector('.d-ced__gutter').innerHTML = out.join('');
  }
  /* Read-only view: which lines of the proposed file were added (green) or belong to a file proposed for deletion (red). */
  function lineMarks(f, count) {
    var marks = {}, i;
    if (f.status === 'A') { for (i = 1; i <= count; i++) marks[i] = 'add'; return marks; }
    if (f.status === 'D') { for (i = 1; i <= count; i++) marks[i] = 'del'; return marks; }
    var ops = W.diff && W.diff.ops ? W.diff.ops(f.old, f.current) : null;
    (ops || []).forEach(function (op) { if (op.t === 'add' && op.b >= 0) marks[op.b + 1] = 'add'; });
    return marks;
  }
  function position(S) {
    var ta = S.el.querySelector('.d-ced__input');
    if (!ta) return;
    var upto = ta.value.slice(0, ta.selectionStart || 0);
    var lines = upto.split('\n');
    S.el.querySelector('.d-ced__pos').textContent = 'Ln ' + lines.length + ', Col ' + (lines[lines.length - 1].length + 1);
  }
  function syncScroll(S) {
    var ta = S.el.querySelector('.d-ced__input');
    var pre = S.el.querySelector('.d-ced__hl');
    var gut = S.el.querySelector('.d-ced__gutter');
    pre.scrollTop = ta.scrollTop; pre.scrollLeft = ta.scrollLeft;
    gut.scrollTop = ta.scrollTop;
  }
  function renderStatus(S) {
    if (S.readOnly) {
      var rs = S.el.querySelector('.d-ced__savestate'); rs.textContent = 'Proposed file'; rs.setAttribute('data-state', 'saved');
      S.el.querySelector('.d-ced__footstatus').textContent = 'Green line numbers mark added lines. Review the proposed change before approval.';
      return;
    }
    var state = S.dirty ? { label: 'Unsaved changes', cls: 'dirty' } : { label: 'Saved', cls: 'saved' };
    S.el.querySelector('.d-ced__savestate').textContent = state.label;
    S.el.querySelector('.d-ced__savestate').setAttribute('data-state', state.cls);
    S.el.querySelector('.d-ced__save').disabled = !S.dirty;
    S.el.querySelector('.d-ced__revert').disabled = !S.dirty && !changed(S, S.active);
    var foot = S.el.querySelector('.d-ced__footstatus');
    if (AIAE.preview) foot.textContent = 'Demo tour: changes stay on this screen and are not saved.';
    else if (S.dirty) foot.textContent = 'Unsaved changes. Saving starts the AIAE check.';
    else foot.textContent = 'Saved. Everything you save is shown in the diff and re-checked by AIAE.';
  }
  function changed(S, path) {
    var f = S.files[path];
    return !!f && (f.byUser || f.byAiae);
  }

  /* The rail has four states: unsaved changes, AIAE is checking, AIAE asks about something,
   * and everything is in order. Every state says what happens next. */
  function analysisSteps(S) {
    var def = (AIAE.registry && AIAE.registry.jobDefs) ? AIAE.registry.jobDefs['build.analyze'] : null;
    if (!def) return [];
    var steps = typeof def.steps === 'function' ? def.steps(S.ctx.sys, AIAE.content(S.ctx.sys, 'build')) : def.steps;
    return (steps || []).map(function (s) { return { label: s.label, detail: s.detail || '' }; });
  }
  /* What AIAE is doing right now: the running job in the live prototype, a short simulation in
   * the demo tour (where the simulated jobs are frozen). */
  function analysisState(S) {
    var job = AIAE.jobs && AIAE.jobs.get ? AIAE.jobs.get(AIAE.store.sys(S.sysId), 'build.analyze') : null;
    if (job && job.status === 'running') {
      return {
        running: true,
        steps: (job.steps || []).map(function (s) { return { label: s.label, detail: s.detail || '', status: s.status }; }),
        progress: job.progress || 0
      };
    }
    if (S.sim) {
      return { running: true, steps: S.sim.steps, progress: S.sim.progress };
    }
    return { running: false, steps: [] };
  }
  /* Read-only view: the rail shows the sample review supplied by the page. No analysis, question or fix is offered. */
  function renderRefRail(S) {
    var state = S.el.querySelector('.d-ced__railstate');
    state.textContent = 'Sample'; state.setAttribute('data-state', 'idle');
    var f = S.files[S.active] || {};
    S.el.querySelector('.d-ced__checks').innerHTML = String(S.railHtml ? S.railHtml(S.active, f) : '');
    ['.d-ced__sim', '.d-ced__findings', '.d-ced__rules', '.d-ced__demo'].forEach(function (sel) { var el = S.el.querySelector(sel); if (el) el.innerHTML = ''; });
  }
  function renderRail(S) {
    if (S.readOnly) { renderRefRail(S); return; }
    var an = analysisState(S);
    var findings = S.findings || [];
    var open = findings.filter(function (f) { return f.state !== 'applied'; });
    var checks = S.checks || null;

    var label, tone;
    if (an.running) { label = 'Checking…'; tone = 'running'; }
    else if (S.dirty) { label = 'Not checked yet'; tone = 'open'; }
    else if (open.length) { label = U.plural(open.length, 'item') + ' to review'; tone = 'open'; }
    else if (checks) { label = 'All clear'; tone = 'done'; }
    else { label = 'Ready to check'; tone = 'idle'; }
    var state = S.el.querySelector('.d-ced__railstate');
    state.textContent = label;
    state.setAttribute('data-state', tone);

    /* 1. the checks */
    var checkHtml = '';
    if (S.dirty && !an.running) {
      checkHtml = h`<div class="d-ced__checkline" data-state="idle">${icon('shield-check', { size: 16 })}<span>9 scenario checks run again when you save</span></div>`;
    } else if (checks && !an.running) {
      checkHtml = h`<div class="d-ced__checkline" data-state="${checks.failing.length ? 'fail' : 'pass'}">
        ${icon(checks.failing.length ? 'alert-triangle' : 'check-circle', { size: 16 })}
        <span>${checks.pass} of ${checks.total} scenario checks pass</span></div>
        ${checks.failing.length ? h`<p class="d-ced__checkdetail">${checks.failing.map(function (sc) { return h`<span class="c-tag" data-kind="status" data-tone="danger">${sc}</span>`; })}</p>` : ''}
        ${checks.accepted.length ? h`<p class="d-ced__checkdetail">${checks.accepted.map(function (sc) { return h`<span class="c-tag" data-kind="status" data-tone="warning">${sc} · accepted by the reviewer</span>`; })}</p>` : ''}`;
    } else if (!checks && !an.running) {
      checkHtml = h`<div class="d-ced__checkline" data-state="idle">${icon('shield-check', { size: 16 })}<span>9 scenario checks are ready to run</span></div>`;
    }    S.el.querySelector('.d-ced__checks').innerHTML = String(checkHtml);

    /* 2. the simulation */
    var simHtml = '';
    if (an.running) {
      simHtml = h`<div class="d-ced__sim" data-tour="ai-analysis">
        <div class="d-ced__simhead">${ui().spinner({ ai: true, size: 16 })}<span>AIAE is re-checking the code</span></div>
        ${ui().progressBar(an.progress || 0, { tone: 'ai', label: 'AIAE code review', autoTone: false })}
        <ol class="d-ced__simsteps">${an.steps.map(function (s) {
          var st = s.status || 'waiting';
          var mark = st === 'done' ? icon('check', { size: 14 }) : st === 'running' ? ui().spinner({ ai: true, size: 14 }) : icon('circle-dashed', { size: 14 });
          return h`<li data-status="${st}">${mark}<span>${s.label}</span></li>`;
        })}</ol>
      </div>`;
    }
    S.el.querySelector('.d-ced__sim').innerHTML = String(simHtml);

    /* 3. what AIAE found, and the decision */
    var box = S.el.querySelector('.d-ced__findings');
    if (an.running) {
      box.innerHTML = String(h`<div class="d-ced__waiting">
        <p class="d-ced__waitingtext">${icon('clock', { size: 16 })}<span>AIAE is still checking. Your question and anything that needs a decision will appear here when the check is done.</span></p>
      </div>`);
    } else if (S.dirty) {
      box.innerHTML = String(h`<div class="d-ced__waiting">
        <p class="d-ced__waitingtext">${icon('edit', { size: 16 })}<span>You have unsaved changes in this file. Save them and AIAE re-checks the code against the approved requirements.</span></p>
        <button type="button" class="c-btn c-btn--primary c-btn--sm" data-cedact="savecheck" data-handled>${icon('save', { size: 14 })}<span class="c-btn__label">Save changes and check the code</span></button>
      </div>`);
    } else if (findings.length) {
      var said = open.length
        ? 'I re-checked the code against the approved requirements and the scenario checks. ' + U.plural(open.length, 'thing') + ' needs your decision.'
        : 'I applied the fix you agreed with. The file and the checks are back in sync.';
      box.innerHTML = String(h`<div class="d-ced__said">${icon('bot', { size: 16 })}<span>${said}</span></div>
        <ul class="d-ced__findlist">${findings.map(findingCard)}</ul>`);
    } else {
      box.innerHTML = String(h`<div class="d-ced__clear">
        <p class="d-ced__cleartitle">${icon('check-circle', { size: 18 })}<span>Nothing to change</span></p>
        <p class="d-ced__clearbody">The code matches the approved requirements and the scenario checks pass. Change a file and save it, and I check it again.</p>
      </div>`);
    }

    /* 4. what AIAE checks, and the demo */
    S.el.querySelector('.d-ced__rules').innerHTML = String(rulesPanel(S));
    S.el.querySelector('.d-ced__demo').innerHTML = String(h`<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-cedact="demo" data-handled>${icon('flask', { size: 14 })}<span class="c-btn__label">Try a reviewer change (demo)</span></button>`);
  }
  /* The rules AIAE applies, so the reviewer can see what the check covers. */
  function rulesPanel(S) {
    var a = analyzer();
    if (!a) return '';
    var open = {};
    (S.findings || []).forEach(function (f) { open[f.id] = true; });
    return h`<details class="d-ced__ruleslist" open>
      <summary>${icon('shield-check', { size: 14 })}<span>What AIAE checks</span></summary>
      <ul>${a.rules.map(function (r) {
        return h`<li data-hit="${open[r.id] ? 'yes' : 'no'}">
          <span class="d-ced__rulereq">${r.req}</span>
          <span class="d-ced__ruletitle">${r.title}</span>
          ${(r.scenarios || []).length ? h`<span class="d-ced__rulesc">${r.scenarios.join(', ')}</span>` : ''}
        </li>`;
      })}</ul>
    </details>`;
  }
  function findingCard(f) {
    var kept = f.state === 'kept';
    var tone = f.severity === 'blocker' ? 'danger' : f.severity === 'should' ? 'warning' : 'info';
    var label = f.severity === 'blocker' ? 'Must be fixed' : f.severity === 'should' ? 'Should be fixed' : 'Worth a look';
    return h`<li class="d-ced__finding" data-severity="${f.severity}" data-tour="ai-finding">
      <div class="d-ced__fhead">
        <span class="c-status" data-tone="${tone}">${label}</span>
        ${f.req ? ui().reqChip(f.req) : ''}
        <span class="d-ced__floc"><code>${f.path}:${f.line}</code></span>
      </div>
      <h4 class="d-ced__ftitle">${f.title}</h4>
      <p class="d-ced__fdetail">${f.detail}</p>
      <p class="d-ced__fquestion">${f.question}</p>
      ${kept ? h`<div class="d-ced__fkept">${icon('info', { size: 14 })}<span>You kept your version${f.decision && f.decision.note ? ': ' + f.decision.note : '.'} The code still breaks this rule, so approval is blocked until a compliance override is recorded.</span></div>` : ''}
      <div class="d-ced__facts">
        <button type="button" class="c-btn c-btn--primary c-btn--sm" data-cedact="fix" data-fid="${f.id}" data-handled>${icon('sparkles', { size: 14 })}<span class="c-btn__label">Let AIAE fix it</span></button>
        <button type="button" class="c-btn c-btn--secondary c-btn--sm" data-cedact="keep" data-fid="${f.id}" data-handled>Keep my version</button>
        <button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-cedact="rule" data-fid="${f.id}" data-handled>Show the rule</button>
      </div>
      <div class="d-ced__keepform" data-fid="${f.id}" hidden>
        <label class="c-label" for="ced-keep-${f.id}">Why is your version safe?</label>
        <textarea class="c-textarea" id="ced-keep-${f.id}" rows="2" aria-describedby="ced-keep-help-${f.id}" placeholder="The caller checks contact permission before this function runs."></textarea>
        <p id="ced-keep-help-${f.id}" class="u-subtle">This is recorded in the decision log and blocks approval until Compliance accepts it.</p><div class="d-ced__keepactions">
          <button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-cedact="keepecancel" data-fid="${f.id}" data-handled>Cancel</button>
          <button type="button" class="c-btn c-btn--primary c-btn--sm" data-cedact="keepconfirm" data-fid="${f.id}" data-handled>Record my reason</button>
        </div>
      </div>
    </li>`;
  }

  /* ---------------------------------------------------------------- editing */
  function onInput(S) {
    var f = S.files[S.active];
    if (!f) return;
    f.current = S.el.querySelector('.d-ced__input').value;
    f.byUser = true;
    S.dirty = true;
    paint(S, f.current);
    renderStatus(S);
    renderRail(S);
  }
  function onKey(S, ev) {
    var ta = S.el.querySelector('.d-ced__input');
    if (ev.key === 'Tab') {
      ev.preventDefault();
      var start = ta.selectionStart, end = ta.selectionEnd;
      ta.value = ta.value.slice(0, start) + '    ' + ta.value.slice(end);
      ta.selectionStart = ta.selectionEnd = start + 4;
      onInput(S);
      return;
    }
    if ((ev.ctrlKey || ev.metaKey) && (ev.key === 's' || ev.key === 'S')) {
      ev.preventDefault();
      save(S);
    }
  }
  function setActive(S, path) {
    if (!S.files[path]) return;
    S.active = path;
    renderExplorer(S);
    renderCode(S);
    renderStatus(S);
    if (S.readOnly) renderRail(S);
  }
  function save(S) {
    if (!S.dirty) return;
    publish(S);
    S.dirty = false;
    renderAll(S);
    ui().toast({ tone: 'success', title: 'Change saved', text: 'AIAE is re-checking the code now.' });
    startAnalysis(S);
  }
  function revert(S) {
    var f = S.files[S.active];
    if (!f) return;
    f.current = f.base;
    f.byUser = false;
    f.byAiae = false;
    S.dirty = false;
    compute(S);
    publish(S);
    renderAll(S);
    ui().toast({ tone: 'info', title: 'Change reverted', text: 'The file is back to the code AIAE generated.' });
    startAnalysis(S);
  }
  function compute(S) {
    var a = analyzer();
    if (!a) { S.findings = []; S.checks = null; return; }
    var found = a.run(S.files);
    found.forEach(function (f) {
      var d = S.decisions[f.id];
      if (d && d.choice === 'kept') { f.state = 'kept'; f.decision = d; }
    });
    S.findings = found;
    S.checks = a.checks(found);
  }
  /* Write the working copy back to the system so the diff behind shows the same code. */
  function publish(S) {
    if (AIAE.preview) {
      /* The demo tour is read-only: the copy is kept in memory for the walkthrough. */
      var sys = AIAE.store.sys(S.sysId);
      if (!sys || !sys.build.code) return;
      var code = sys.build.code;
      S.paths.forEach(function (p) {
        var f = code.files[p], m = S.files[p];
        if (!f) return;
        f.current = m.current; f.byUser = m.byUser; f.byAiae = m.byAiae;
      });
      code.findings = S.findings;
      code.checks = S.checks;
      if (AIAE.rerender) AIAE.rerender();
      return;
    }
    AIAE.store.commit('Code change', function (state) {
      var sys = state.systems[S.sysId];
      if (!sys || !sys.build.code) return;
      var code = sys.build.code;
      S.paths.forEach(function (p) {
        var f = code.files[p], m = S.files[p];
        if (!f) return;
        f.current = m.current; f.byUser = m.byUser; f.byAiae = m.byAiae;
      });
      code.findings = S.findings;
      code.checks = S.checks;
      code.decisions = Object.keys(S.decisions).map(function (k) { return S.decisions[k]; });
      var a = analyzer();
      if (a) a.apply(sys);
    });
  }
  function startAnalysis(S) {
    stopSim(S);
    if (AIAE.preview) {
      /* The demo tour runs with the simulated jobs frozen, so the check is played out here. */
      var steps = analysisSteps(S);
      if (!steps.length) { compute(S); renderRail(S); return; }
      var sim = { steps: [], progress: 0, i: 0 };
      steps.forEach(function (s) { sim.steps.push({ label: s.label, detail: s.detail || '', status: 'waiting' }); });
      sim.steps[0].status = 'running';
      S.sim = sim;
      renderRail(S);
      S.simTimer = setInterval(function () { advanceSim(S); }, 900);
      return;
    }
    if (AIAE.jobs && AIAE.jobs.start) AIAE.jobs.start(S.sysId, 'build.analyze');
    renderRail(S);
  }
  function advanceSim(S) {
    var sim = S.sim;
    if (!sim) return;
    if (sim.i < sim.steps.length) {
      sim.steps[sim.i].status = 'done';
      sim.i += 1;
      if (sim.i < sim.steps.length) sim.steps[sim.i].status = 'running';
      sim.progress = Math.round(sim.i / sim.steps.length * 100);
      renderRail(S);
      return;
    }
    stopSim(S);
    compute(S);
    publish(S);
    renderAll(S);
  }
  function stopSim(S) {
    if (S.simTimer) { clearInterval(S.simTimer); S.simTimer = null; }
    S.sim = null;
  }

  /* ---------------------------------------------------------------- decisions */
  function applyFix(S, id) {
    var f = null, path = '';
    S.findings.forEach(function (x) { if (x.id === id) { f = x; path = x.path; } });
    if (!f) return;
    var next = applyFixTo(S.files[path].current, id);
    if (next === null) {
      ui().toast({ tone: 'warning', title: 'AIAE cannot apply this fix', text: 'Make the change yourself, or ask AIAE to redo the file.' });
      return;
    }
    S.files[path].current = next;
    S.files[path].byAiae = true;
    S.decisions[id] = { findingId: id, path: path, choice: 'aiae-fix', by: 'AIAE', at: Date.now(), note: 'AIAE applied the fix' };
    compute(S);
    /* If the rule still fires after the fix, AIAE could not resolve it on its own. */
    var still = S.findings.filter(function (x) { return x.id === id && x.state === 'open'; });
    publish(S);
    renderAll(S);
    if (still.length) {
      ui().toast({ tone: 'warning', title: 'AIAE could not resolve this on its own', text: 'Make the change yourself, or ask AIAE to redo the file.' });
      return;
    }
    ui().toast({ tone: 'success', title: 'AIAE applied the fix', text: 'The file and the scenario checks are back in sync.' });
  }
  function openKeep(S, id, btn) {
    var card = btn.closest('.d-ced__finding');
    if (!card) return;
    var form = card.querySelector('.d-ced__keepform');
    if (!form) return;
    form.hidden = false;
    var ta = form.querySelector('textarea');
    if (ta) ta.focus();
  }
  function closeKeep(S, id) {
    var box = S.el.querySelector('.d-ced__keepform[data-fid="' + id + '"]');
    if (box) box.hidden = true;
  }
  function confirmKeep(S, id) {
    var box = S.el.querySelector('.d-ced__keepform[data-fid="' + id + '"]');
    var ta = box ? box.querySelector('textarea') : null;
    keepMine(S, id, ta ? ta.value.replace(/\s+$/, '').trim() : '');
  }
  function keepMine(S, id, note) {
    if (!note) {
      ui().toast({ tone: 'warning', text: 'Write why your version is safe. It is recorded in the decision log.' });
      return;
    }
    var by = (S.ctx.user && S.ctx.user.id) || 'reviewer';
    S.decisions[id] = { findingId: id, path: (S.findings.filter(function (f) { return f.id === id; })[0] || {}).path, choice: 'kept', by: by, at: Date.now(), note: note };
    compute(S);
    publish(S);
    renderRail(S);
    renderStatus(S);
    ui().toast({ tone: 'info', title: 'Your version is kept', text: 'The rule is still broken, so approval stays blocked until Compliance accepts it.' });
  }
  function showRule(S, id) {
    var rule = null;
    var a = analyzer();
    if (a) a.rules.forEach(function (r) { if (r.id === id) rule = r; });
    if (!rule) return;
    var test = AIAE.content(S.ctx.sys, 'test') || {};
    var reqTitle = (test.reqTitles || {})[rule.req] || rule.req;
    var scenarios = (test.scenarios || []).filter(function (s) { return (rule.scenarios || []).indexOf(s.id) !== -1; });
    ui().modal.open({
      title: 'The rule behind this finding', size: 'md', icon: 'book',
      body: h`<p>${rule.detail}</p>
        <dl class="d-ced__rule">
          <dt>Requirement</dt>
          <dd>${ui().reqChip(rule.req)} <span>${reqTitle}</span></dd>
          ${scenarios.length ? h`<dt>Scenarios</dt><dd>${scenarios.map(function (s) { return h`<p><strong>${s.id}</strong> ${s.question}</p>`; })}</dd>` : ''}
        </dl>`,
      secondary: 'Close'
    });
  }
  /* The demo: a reviewer change that breaks an approved rule, so AIAE has something to ask about. */
  function simulate(S) {
    var path = 'src/consent/consent_check.py';
    if (!S.files[path]) return;
    S.files[path].current = REVIEWER_CONSENT;
    S.files[path].byUser = true;
    S.dirty = false;              /* the demo stands for a change the reviewer already saved */
    compute(S);
    publish(S);
    renderAll(S);
    ui().toast({ tone: 'info', title: 'Reviewer change simulated', text: 'AIAE is re-checking the code now.' });
    startAnalysis(S);
  }

  /* ---------------------------------------------------------------- tour seed */
  /* The demo tour is read-only, so the demo state is prepared in memory before the editor opens. */
  function seedDemo(ctx, mode) {
    if(!AIAE.preview)return null;
    var files = storeFiles(ctx);
    var path = 'src/consent/consent_check.py';
    var f = files[path];
    if (!f) return null;
    f.current = REVIEWER_CONSENT;
    f.byUser = true;
    if (mode === 'applied') {
      var next = applyFixTo(f.current, 'consent-dnc');
      if (next !== null) { f.current = next; f.byAiae = true; }
    }
    var a = analyzer();
    if (a) a.apply(ctx.sys);
    if (AIAE.rerender) AIAE.rerender();
    return path;
  }

  W.codeEditor = { open: open, seedDemo: seedDemo, simulate: simulate };
})();
