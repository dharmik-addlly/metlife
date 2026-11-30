/* AIAE Lead Management — widgets/doc-viewer.js. Owner: package A2.
 * Opens a source document or an AIAE-drafted document in a 640px side sheet.
 *   AIAE.widgets.docViewer.open(docRefOrDoc, { section, cite:{quote}, tour })  → the sheet promise (with .el and .close())
 *   docRefOrDoc: document id | cite {docId|doc, section, quote} | document object
 * Document shape (AIAE.document(id)): { id, name, short?, kind, bytes?, market?, ai?, builtFrom?:[docId|label], updatedAt?, sections:[{id, title, body}] }
 * Section bodies are plain text: blank line = new paragraph, lines starting "- " = bullet list. The cited quote is highlighted. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  var actions = AIAE.actions = AIAE.actions || {};
  function ui() { return AIAE.ui || {}; }
  function icon(n, o) { return ui().icon ? ui().icon(n, o) : raw(''); }
  function toArr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }

  var KIND = {
    brd: 'Business requirements', requirements: 'Requirements', spreadsheet: 'Spreadsheet', sheet: 'Spreadsheet', pdf: 'PDF document',
    transcript: 'Meeting notes', notes: 'Meeting notes', policy: 'Policy', dictionary: 'Data dictionary', tests: 'Test cases',
    templates: 'Templates', diagram: 'Diagram', ai: 'Drafted by AIAE', doc: 'Document'
  };
  function resolve(ref) {
    if (!ref) return { doc: null };
    if (typeof ref === 'string') return { doc: AIAE.document ? AIAE.document(ref) : null, id: ref };
    if (ref.sections) return { doc: ref, id: ref.id };
    var id = ref.docId || ref.doc || ref.id;
    return { doc: id && AIAE.document ? AIAE.document(id) : null, id: id, section: ref.section, quote: ref.quote };
  }
  /* escape + highlight the quote + paragraphs/bullets */
  function sourceEscape(text) { return String(text || '').replace(/[&<>"']/g, function (ch) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]; }); }
  function bodyHtml(text, quote, original) {
    var escapeText = original ? sourceEscape : esc;
    var s = escapeText(String(text || '').replace(/\r/g, ''));
    var found = false;
    if (quote) {
      var q = escapeText(String(quote).trim());
      var idx = q ? s.toLowerCase().indexOf(q.toLowerCase()) : -1;
      if (idx !== -1) { s = s.slice(0, idx) + '\u0001' + s.slice(idx, idx + q.length) + '\u0002' + s.slice(idx + q.length); found = true; }
    }
    var out = s.split(/\n{2,}/).map(function (b) {
      var lines = b.split('\n').filter(function (l) { return l.trim(); });
      if (!lines.length) return '';
      if (lines.every(function (l) { return /^\s*[-•]\s+/.test(l); })) return '<ul>' + lines.map(function (l) { return '<li>' + l.replace(/^\s*[-•]\s+/, '') + '</li>'; }).join('') + '</ul>';
      return '<p>' + lines.join('<br>') + '</p>';
    }).join('');
    out = out.replace(/\u0001/g, '<mark class="d-cite-mark" id="d-cite-current">').replace(/\u0002/g, '</mark>');
    return { html: raw(out), found: found };
  }

  function open(ref, o) {
    o = o || {};
    var r = resolve(ref);
    var doc = r.doc;
    var sectionId = o.section || r.section;
    var quote = (o.cite && o.cite.quote) || r.quote;
    if (!doc) {
      return ui().sheet.open({
        title: 'Document not available', width: 640, tour: o.tour || 'doc-viewer', secondary: 'Close',
        body: ui().errorState({ compact: true, boxed: false, title: "This document isn't available", body: 'It may have been removed from this system, or it has not been added yet. Close this panel and choose another source.' })
      });
    }
    var sections = toArr(doc.sections);
    var anyFound = false;
    var secHtml = sections.map(function (s, i) {
      var b = bodyHtml(s.body || s.text, (sectionId ? s.id === sectionId : true) ? quote : null, doc.original);
      if (b.found) anyFound = true;
      var cited = sectionId ? s.id === sectionId : b.found;
      return h`<section class="${cited ? 'd-doc__section is-cited' : 'd-doc__section'}" id="docsec-${s.id || i}" aria-labelledby="docsec-${s.id || i}-h"><h3 class="d-doc__h" id="docsec-${s.id || i}-h" tabindex="-1">${doc.original ? raw(sourceEscape(s.title)) : s.title}</h3>${b.html}</section>`;
    });
    if (!sections.length && doc.text) secHtml = [h`<section class="d-doc__section">${bodyHtml(doc.text, quote).html}</section>`];
    var ai = doc.ai || doc.kind === 'ai';
    var kindLabel = KIND[doc.kind] || (doc.kind ? String(doc.kind).replace(/^./, function (c) { return c.toUpperCase(); }) : 'Document');
    var meta = [doc.bytes && ui().fmtBytes ? ui().fmtBytes(doc.bytes) : null, sections.length ? U.plural(sections.length, 'section') : null, doc.updatedAt ? 'Updated ' + U.relTime(doc.updatedAt) : null].filter(Boolean).join(' · ');
    var built = toArr(doc.builtFrom);
    var nav = sections.length > 1 ? h`<nav class="d-doc__nav" aria-label="Sections"><ol>${sections.map(function (s, i) {
      var active = sectionId ? s.id === sectionId : i === 0;
      return h`<li><button type="button" class="${active ? 'd-doc__navlink is-active' : 'd-doc__navlink'}" data-action="doc-section" data-section="docsec-${s.id || i}"${raw(active ? ' aria-current="true"' : '')}>${s.title}</button></li>`;
    })}</ol></nav>` : '';
    var body = h`<div class="d-doc">
      <div class="d-doc__meta">
        <span class="u-row">${ai ? ui().tag({ kind: 'ai', label: 'Drafted by AIAE' }) : ui().tag({ label: kindLabel, icon: ui().fileIcon ? ui().fileIcon(doc.name) : 'file' })}${doc.market && ui().marketTag ? ui().marketTag(doc.market, { sub: false }) : ''}${ui().tag({ label: doc.original ? 'Supplied draft reference' : doc.derived ? 'Working sample' : doc.legacy ? 'Legacy sample · superseded' : 'Sample data', icon: doc.original ? 'file-text' : 'flask' })}</span>
        ${doc.notice ? h`<p>${doc.notice}</p>` : ''}
        ${doc.download ? h`<a class="c-btn c-btn--secondary" href="${encodeURI(doc.download)}" download="${doc.name}">${icon('download', { size: 16 })}Download DOCX</a>` : ''}
        ${meta ? h`<span class="d-doc__metatext">${meta}</span>` : ''}
        ${built.length ? h`<div class="d-doc__built"><span class="d-doc__builtlabel">Built from</span><span class="c-tags">${built.map(function (b) { return ui().sourceChip(b); })}</span></div>` : ''}
        ${quote ? h`<div class="d-doc__citebar">${icon('link', { size: 14 })}<span>${anyFound ? 'The cited passage is highlighted below.' : 'The cited passage is in the highlighted section.'}</span></div>` : ''}
      </div>
      <div class="${nav ? 'd-doc__layout' : 'd-doc__layout d-doc__layout--single'}">${nav}<article class="d-doc__body" aria-label="${doc.name}">${secHtml}</article></div>
    </div>`;
    var sheet = ui().sheet.open({
      title: doc.name, description: ai ? 'Drafted by AIAE from your sources. Check it before you rely on it.' : 'Source document', body: body, width: 640,
      secondary: 'Close', tour: o.tour || 'doc-viewer', className: 'd-docsheet',
      onOpen: function (d) {
        d.addEventListener('click', function (ev) {
          var b = ev.target.closest('[data-action="doc-section"]');
          if (!b) return;
          ev.stopPropagation();
          goSection(d, b.getAttribute('data-section'));
        });
        setTimeout(function () {
          var target = d.querySelector('#d-cite-current') || (sectionId ? d.querySelector('#docsec-' + CSS.escape(sectionId)) : null);
          if (target) {
            var scroller = d.querySelector('.c-overlay__body');
            if (scroller) scroller.scrollTop = Math.max(0, target.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop - 96);
          }
        }, 60);
      }
    });
    return sheet;
  }
  function goSection(d, id) {
    var sec = d.querySelector('#' + CSS.escape(id));
    if (!sec) return;
    var scroller = d.querySelector('.c-overlay__body');
    if (scroller) scroller.scrollTop = Math.max(0, sec.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop - 16);
    Array.prototype.forEach.call(d.querySelectorAll('.d-doc__navlink'), function (n) {
      var on = n.getAttribute('data-section') === id;
      n.classList.toggle('is-active', on);
      if (on) n.setAttribute('aria-current', 'true'); else n.removeAttribute('aria-current');
    });
    var hd = sec.querySelector('.d-doc__h');
    if (hd) { try { hd.focus({ preventScroll: true }); } catch (e) { hd.focus(); } }
  }
  actions['doc-section'] = function (ctx, el) { var d = el.closest('dialog'); if (d) goSection(d, el.getAttribute('data-section')); };

  W.docViewer = { open: open };
})();
