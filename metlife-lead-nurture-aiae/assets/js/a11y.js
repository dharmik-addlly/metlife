/* AIAE Lead Management — a11y.js. Owner: package A2.
 *   AIAE.a11y.focusables(root)                     → Array of tabbable elements
 *   AIAE.a11y.trapFocus(el, {initial})             → release()  (Tab/Shift+Tab cycle inside el)
 *   AIAE.a11y.rememberFocus()                      → the element that had focus (pass to restoreFocus)
 *   AIAE.a11y.restoreFocus(el)                     → focuses el if it is still in the document
 *   AIAE.a11y.rovingTabindex(container, itemSelector, {orientation:'horizontal'|'vertical'|'both', loop, activate})
 *                                                  → destroy()   (arrow keys, Home, End)
 *   AIAE.a11y.announce(text, politeness)           → one polite + one assertive live region per page
 *   AIAE.announce = AIAE.a11y.announce (alias used by pages) */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};

  var TABBABLE = [
    'a[href]:not([tabindex="-1"])', 'area[href]', 'button:not([disabled]):not([tabindex="-1"])',
    'input:not([disabled]):not([type="hidden"]):not([tabindex="-1"])', 'select:not([disabled]):not([tabindex="-1"])',
    'textarea:not([disabled]):not([tabindex="-1"])', 'summary', 'iframe', '[contenteditable="true"]',
    '[tabindex]:not([tabindex="-1"])'
  ].join(',');

  function visible(el) {
    if (!el || el.hidden) return false;
    if (el.closest && el.closest('[hidden], [inert]')) return false;
    var r = el.getClientRects();
    return r.length > 0 && getComputedStyle(el).visibility === 'visible';
  }
  function focusables(root) {
    if (!root) return [];
    return Array.prototype.slice.call(root.querySelectorAll(TABBABLE)).filter(visible);
  }

  function trapFocus(el, opts) {
    opts = opts || {};
    if (!el) return function () {};
    function onKey(ev) {
      if (ev.key !== 'Tab') return;
      var items = focusables(el);
      if (!items.length) { ev.preventDefault(); el.focus(); return; }
      var first = items[0], last = items[items.length - 1];
      var active = document.activeElement;
      if (ev.shiftKey && (active === first || !el.contains(active))) { ev.preventDefault(); last.focus(); }
      else if (!ev.shiftKey && (active === last || !el.contains(active))) { ev.preventDefault(); first.focus(); }
    }
    el.addEventListener('keydown', onKey);
    var initial = opts.initial === undefined ? null : opts.initial;
    var initialTimer = setTimeout(function () {
      if (!el.isConnected) return;
      var target = typeof initial === 'string' ? el.querySelector(initial) : initial;
      if (!target) target = el.querySelector('[autofocus]') || el.querySelector('[data-initial-focus]') || focusables(el)[0];
      if (target && el.contains(document.activeElement) && document.activeElement !== el) return;
      if (target) { try { target.focus({ preventScroll: true }); } catch (e) { target.focus(); } }
      else { if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1'); el.focus(); }
    }, 0);
    return function release() { clearTimeout(initialTimer); el.removeEventListener('keydown', onKey); };
  }

  function rememberFocus() { return document.activeElement && document.activeElement !== document.body ? document.activeElement : null; }
  function restoreFocus(el) {
    if (!el || !el.isConnected || typeof el.focus !== 'function') return false;
    try { el.focus({ preventScroll: true }); } catch (e) { el.focus(); }
    return document.activeElement === el;
  }

  function rovingTabindex(container, itemSelector, opts) {
    opts = opts || {};
    if (!container) return function () {};
    var orientation = opts.orientation || 'horizontal';
    var loop = opts.loop !== false;
    function items() {
      return Array.prototype.slice.call(container.querySelectorAll(itemSelector)).filter(visible);
    }
    function sync(current) {
      var list = items();
      if (!list.length) return;
      if (!current || list.indexOf(current) === -1) {
        current = list.filter(function (x) { return x.matches('[aria-selected="true"],[aria-checked="true"],[aria-current],.is-active'); })[0] || list[0];
      }
      list.forEach(function (x) { x.setAttribute('tabindex', x === current ? '0' : '-1'); });
    }
    function onKey(ev) {
      var list = items();
      var i = list.indexOf(document.activeElement);
      if (i === -1) return;
      var next = null;
      var horiz = orientation === 'horizontal' || orientation === 'both';
      var vert = orientation === 'vertical' || orientation === 'both';
      if ((ev.key === 'ArrowRight' && horiz) || (ev.key === 'ArrowDown' && vert)) next = i + 1;
      else if ((ev.key === 'ArrowLeft' && horiz) || (ev.key === 'ArrowUp' && vert)) next = i - 1;
      else if (ev.key === 'Home') next = 0;
      else if (ev.key === 'End') next = list.length - 1;
      if (next === null) return;
      ev.preventDefault();
      if (next < 0) next = loop ? list.length - 1 : 0;
      if (next >= list.length) next = loop ? 0 : list.length - 1;
      var el = list[next];
      sync(el);
      el.focus();
      if (typeof opts.activate === 'function') opts.activate(el, ev);
    }
    function onFocusIn(ev) { var t = ev.target.closest(itemSelector); if (t && container.contains(t)) sync(t); }
    container.addEventListener('keydown', onKey);
    container.addEventListener('focusin', onFocusIn);
    sync();
    return function destroy() {
      container.removeEventListener('keydown', onKey);
      container.removeEventListener('focusin', onFocusIn);
    };
  }

  var regions = {};
  function region(politeness) {
    var key = politeness === 'assertive' ? 'assertive' : 'polite';
    if (regions[key] && regions[key].isConnected) return regions[key];
    var el = document.createElement('div');
    el.className = 'sr-only';
    el.setAttribute('aria-live', key);
    el.setAttribute('aria-atomic', 'true');
    el.setAttribute('role', key === 'assertive' ? 'alert' : 'status');
    el.id = 'aiae-live-' + key;
    (document.body || document.documentElement).appendChild(el);
    regions[key] = el;
    return el;
  }
  var lastText = '', lastAt = 0;
  function announce(text, politeness) {
    if (!text) return;
    var msg = String(text);
    var now = Date.now();
    if (msg === lastText && now - lastAt < 800) return;   // no duplicate chatter
    lastText = msg; lastAt = now;
    var el = region(politeness);
    el.textContent = '';
    setTimeout(function () { el.textContent = msg; }, 60);
  }

  function prepareScrollRegions(root) {
    (root || document).querySelectorAll('.c-table-wrap, .wf-table-wrap, .jp-table-wrap, .la-card--flush').forEach(function (el) {
      el.tabIndex = 0;
      el.setAttribute('role', 'region');
      if (!el.hasAttribute('aria-label') && !el.hasAttribute('aria-labelledby')) {
        var caption = el.querySelector('caption'), heading = el.closest('section, article')?.querySelector('h2, h3');
        el.setAttribute('aria-label', (caption || heading)?.textContent.trim() || 'Data table');
      }
    });
  }

  // One inline validation message per form. Keep any existing field instructions.
  var activeErrors = new WeakMap();
  function fieldError(form, field, text) {
    var message = form.querySelector('[role="alert"]');
    if (!message) return;
    var prior = activeErrors.get(form);
    if (prior) prior();
    if (!message.id) message.id = AIAE.util.uid('form-error');
    var hints = field.getAttribute('aria-describedby');
    message.hidden = false;
    message.textContent = text;
    field.setAttribute('aria-invalid', 'true');
    field.setAttribute('aria-describedby', hints ? hints + ' ' + message.id : message.id);
    field.focus();
    function clear() {
      message.textContent = '';
      message.hidden = true;
      field.removeAttribute('aria-invalid');
      if (hints) field.setAttribute('aria-describedby', hints);
      else field.removeAttribute('aria-describedby');
      form.removeEventListener('input', clear);
      activeErrors.delete(form);
    }
    activeErrors.set(form, clear);
    form.addEventListener('input', clear);
  }

  AIAE.a11y = {
    fieldError: fieldError,
    prepareScrollRegions: prepareScrollRegions,
    focusables: focusables,
    trapFocus: trapFocus,
    rememberFocus: rememberFocus,
    restoreFocus: restoreFocus,
    rovingTabindex: rovingTabindex,
    announce: announce
  };
  if (typeof AIAE.announce !== 'function') AIAE.announce = announce;
})();
