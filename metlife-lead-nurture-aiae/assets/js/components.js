/* AIAE Lead Management — components.js. Owner: package A2.
 * AIAE.ui — every component helper from docs/CONTRACT.md §7. All helpers return SafeHTML (AIAE.util.html).
 *
 * Event model
 * - Controls carry data-action="name" and are dispatched by core.js (page → shell → AIAE.actions).
 *   This file registers its global actions in AIAE.actions: close-overlay, overlay-resolve, toast-dismiss, tabs-more,
 *   disabled-reason, popover-blockers, open-cite, flow-popover, stepper-inc, stepper-dec, gate-approve,
 *   gate-request-approval, gate-request-changes, gate-remind, gate-record, gate-reopen, coach-next/back/skip.
 * - Overlays (modal, sheet, toast, popover, coach) wire their own buttons directly and stop propagation,
 *   so they work even before the page dispatcher is ready.
 * - A disabled button keeps focus, gets aria-disabled="true" and data-action="disabled-reason": clicking it explains why.
 *
 * Notes for page authors
 * - questionCard: the confirm button fires answerAction with el.dataset.qid and el.dataset.value
 *   (multiple values joined with "|"; "Other" uses the typed text). skipAction / uploadAction get data-qid.
 * - dropzone: when files are dropped or chosen, a hidden button with data-action=<action> is clicked;
 *   read el.dataset.files (JSON [{name,size,type}]) and el.dataset.dropzone (the id).
 * - modal.open → Promise<'primary'|'secondary'|null>; form fields inside are in ui.modal.lastData.
 *   Pass onPrimary(data, dialogEl) → return false to keep the dialog open.
 * - confirm → Promise<boolean>. sheet.open → Promise<value>; the promise has .el and .close().
 * - editGuard(ctx, gate, {what, reason, invalidate}) → Promise<boolean>. When later approvals exist it shows the
 *   impact dialog and, on confirm, calls lifecycle.invalidate (pass invalidate:false to do it yourself).
 * - gateBar(ctx, gate, {summary, readiness, primaryLabel, secondaryLabel, approveConfirm:{body, startsNext}, targets, tour, inline}). */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var ui = AIAE.ui = AIAE.ui || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var actions = AIAE.actions = AIAE.actions || {};
  var REDUCED = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

  /* ============================================================ helpers */
  function cx() { return Array.prototype.filter.call(arguments, Boolean).join(' '); }
  function kebab(s) { return String(s).replace(/[A-Z]/g, function (m) { return '-' + m.toLowerCase(); }); }
  function attrs(o) {
    var out = '';
    Object.keys(o || {}).forEach(function (k) {
      var v = o[k];
      if (v === undefined || v === null || v === false || v === '') return;
      out += v === true ? ' ' + k : ' ' + k + '="' + esc(v) + '"';
    });
    return raw(out);
  }
  function dataAttrs(d) {
    var o = {};
    Object.keys(d || {}).forEach(function (k) {
      var v = d[k];
      if (v === undefined || v === null) return;
      o['data-' + kebab(k)] = typeof v === 'object' ? JSON.stringify(v) : String(v);
    });
    return o;
  }
  function merge() { var o = {}; for (var i = 0; i < arguments.length; i++) Object.assign(o, arguments[i] || {}); return o; }
  function icon(name, o) { return ui.icon ? ui.icon(name, o) : raw(''); }
  function uid(p) { return U.uid(p || 'c'); }
  function toArr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  function capFirst(s) { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); }
  function lowerFirst(s) { s = String(s || ''); return /^[A-Z][a-z]/.test(s) ? s.charAt(0).toLowerCase() + s.slice(1) : s; }
  function hash(s) { var x = 0; s = String(s || ''); for (var i = 0; i < s.length; i++) x = (x * 31 + s.charCodeAt(i)) | 0; return Math.abs(x); }
  function initials(name) {
    var parts = String(name || '?').trim().split(/\s+/);
    return ((parts[0] || '?').charAt(0) + (parts.length > 1 ? parts[parts.length - 1].charAt(0) : '')).toUpperCase();
  }
  function getPerson(p) {
    if (!p) return null;
    if (typeof p === 'string') return (AIAE.person && AIAE.person(p)) || { id: p, name: p };
    return p;
  }
  function params() {
    var out = {};
    try {
      new URLSearchParams(location.search).forEach(function (v, k) { out[k] = v; });
      var hs = location.hash.replace(/^#/, '');
      if (hs.indexOf('=') !== -1) new URLSearchParams(hs).forEach(function (v, k) { out[k] = v; });
    } catch (e) { /* ignore */ }
    return out;
  }
  function fmtWhen(ts, market) {
    if (!ts) return '';
    try { return U.fmtDateTime(ts, market); } catch (e) { return ''; }
  }
  function formData(form) {
    var out = {};
    if (!form) return out;
    var fd = new FormData(form);
    fd.forEach(function (v, k) {
      if (Object.prototype.hasOwnProperty.call(out, k)) { out[k] = toArr(out[k]).concat(v); }
      else out[k] = v;
    });
    Array.prototype.forEach.call(form.querySelectorAll('input[type="checkbox"][name]'), function (cb) {
      if (form.querySelectorAll('input[type="checkbox"][name="' + cb.name + '"]').length > 1 && !(cb.name in out)) out[cb.name] = [];
    });
    return out;
  }
  function overlayRoot() {
    var r = document.getElementById('overlays');
    if (!r) { r = document.createElement('div'); r.id = 'overlays'; document.body.appendChild(r); }
    return r;
  }
  /* The dispatcher passes AIAE.ctx(). On pages without a system (e.g. dev/styleguide.html) a demo ctx can be set as AIAE.__demoCtx. */
  function getCtx(ctx) {
    if (ctx && ctx.sys) return ctx;
    var g = null;
    try { g = typeof AIAE.ctx === 'function' ? AIAE.ctx() : AIAE.ctx; } catch (e) { g = null; }
    if (g && g.sys) return g;
    return AIAE.__demoCtx || ctx || g || {};
  }
  function toNode(content) {
    if (content && content.nodeType) return content;
    var t = document.createElement('template');
    t.innerHTML = String(content === undefined || content === null ? '' : content);
    return t.content;
  }
  ui.formData = formData;
  ui.attrs = attrs;
  ui.initials = initials;

  var ROLE_LABELS = {
    requester: 'Requester', businessOwner: 'Business Owner', dataOwner: 'Data Owner', designReviewers: 'Design Reviewer',
    designReviewer: 'Design Reviewer', securityOwner: 'Security Owner', prReviewer: 'PR Reviewer', uatTech: 'Technical UAT approver',
    uatBiz: 'Business UAT approver', deploymentOwner: 'Deployment Owner', opsOwner: 'Operations Owner', compliance: 'Compliance',
    platformOwner: 'Platform Owner', budgetOwner: 'Budget Owner', techLead: 'Technical Lead', qaLead: 'QA Lead', governanceOwner: 'Governance Owner (ARB)', viewer: 'Viewer', admin: 'Administrator'
  };
  ui.roleLabel = function (role) {
    if (!role) return '';
    var ext = AIAE.lifecycle && typeof AIAE.lifecycle.roleLabel === 'function' ? AIAE.lifecycle.roleLabel(role) : null;
    return (ext && ext !== role ? ext : null) || ROLE_LABELS[role] || role;
  };
  function marketInfo(code) {
    var m = (AIAE.market && AIAE.market(code)) || {};
    var IN = code === 'IN';
    return {
      code: code,
      name: m.name || (IN ? 'India' : 'Japan'),
      phase: m.phase === 'POC' || m.phase === 'Pilot' ? m.phase : (IN ? 'Pilot' : 'POC')
    };
  }

  /* ============================================================ icon-level primitives */
  ui.spinner = function (o) { o = o || {}; return h`<span class="${cx('c-spinner', o.ai && 'c-spinner--ai', o.size === 16 && 'c-spinner--16')}" aria-hidden="true"></span>`; };

  /* ============================================================ button */
  ui.button = function (o) {
    o = o || {};
    var variant = o.variant || 'secondary';
    var size = o.size || 'md';
    var iconOnly = !o.label && !!o.icon;
    var cls = cx('c-btn', 'c-btn--' + variant, size !== 'md' && 'c-btn--' + size, iconOnly && 'c-btn--icon', o.block && 'c-btn--block', o.loading && 'is-loading', o.className);
    var disabled = !!(o.disabled || o.loading);
    var reason = o.loading ? null : (o.disabledReason || (o.disabled ? 'Not available right now' : null));
    var reasonId = disabled && reason ? uid('why') : null;
    var a = merge({
      class: cls,
      title: o.title || (disabled && reason) || (iconOnly ? o.ariaLabel || o.label : null),
      'aria-label': o.ariaLabel || (iconOnly ? o.title : null),
      'data-tour': o.tour, id: o.id,
      'aria-expanded': o.expanded === undefined ? null : String(!!o.expanded),
      'aria-controls': o.controls, 'aria-haspopup': o.haspopup, 'aria-pressed': o.pressed === undefined ? null : String(!!o.pressed),
      'aria-current': o.current
    }, dataAttrs(o.data));
    var leading = o.loading ? raw('<span class="c-spinner" aria-hidden="true"></span>') : (o.icon ? icon(o.icon) : '');
    var inner = h`${leading}${o.label ? h`<span class="c-btn__label">${o.loading && o.loadingLabel ? o.loadingLabel : o.label}</span>` : ''}${o.iconRight ? icon(o.iconRight) : ''}${reasonId ? h`<span class="sr-only" id="${reasonId}">${reason}</span>` : ''}`;
    if (o.href && !disabled) {
      a.href = o.href;
      if (o.target) { a.target = o.target; a.rel = 'noopener'; }
      return h`<a${attrs(a)}>${inner}</a>`;
    }
    a.type = o.type || 'button';
    if (disabled) {
      a['aria-disabled'] = 'true';
      if (o.loading) a['aria-busy'] = 'true';
      a['aria-describedby'] = reasonId;
      a['data-action'] = 'disabled-reason';
      a['data-reason'] = reason || 'Working on it';
      a.type = 'button';
    } else if (o.action) {
      a['data-action'] = o.action;
    }
    if (o.form) a.form = o.form;
    if (o.name) { a.name = o.name; a.value = o.value; }
    return h`<button${attrs(a)}>${inner}</button>`;
  };
  ui.iconButton = function (o) { return ui.button(merge({ variant: 'tertiary' }, o, { label: null, ariaLabel: o.label || o.ariaLabel, title: o.label || o.title })); };
  ui.linkButton = function (o) {
    o = o || {};
    var a = merge({ class: cx('c-link-btn', o.muted && 'c-link-btn--muted', o.className), 'data-tour': o.tour }, dataAttrs(o.data));
    var inner = h`${o.icon ? icon(o.icon) : ''}<span>${o.label}</span>${o.iconRight ? icon(o.iconRight) : ''}`;
    if (o.href) { a.href = o.href; return h`<a${attrs(a)}>${inner}</a>`; }
    a.type = 'button'; a['data-action'] = o.action;
    return h`<button${attrs(a)}>${inner}</button>`;
  };
  function renderActions(list) {
    return toArr(list).map(function (x) { return x && (U.isSafe(x) || typeof x === 'string') ? (U.isSafe(x) ? x : raw(esc(x))) : (x ? ui.button(x) : ''); });
  }
  ui.actions = renderActions;

  /* ============================================================ tags & chips */
  ui.tag = function (o) {
    o = typeof o === 'string' ? { label: o } : (o || {});
    var kind = o.kind || 'neutral';
    if (kind === 'market') return ui.marketTag(o.market || o.label, o);
    if (kind === 'status') return ui.statusChip(o.status || { label: o.label, tone: o.tone });
    if (kind === 'req') return ui.reqChip(o.label, o);
    var future = o.tier === 'future';
    var tone = o.tone || (kind === 'ai' ? 'ai' : null);
    var cls = cx('c-tag', 'c-tag--' + kind, future && 'c-tag--future', o.added && 'c-tag--added', o.size === 'md' && 'c-tag--md', o.removeAction && 'c-tag--removable', o.className);
    var lead = '';
    if (kind === 'flow' && o.n) lead = h`<span class="c-flow-num" data-n="${o.n}" aria-hidden="true">${o.n}</span>`;
    else if (o.icon) lead = icon(o.icon, { size: 12 });
    else if (kind === 'ai') lead = icon('sparkles', { size: 12 });
    var title = o.title || (future ? o.label + ' (future, not available yet)' : null);
    var inner = h`${lead}<span class="c-tag__label">${o.label}</span>${future ? h`<span class="c-tag__suffix">${o.futureLabel || 'Future'}</span>` : ''}${o.removeAction ? h`<button type="button" class="c-tag__remove" data-action="${o.removeAction}"${attrs(dataAttrs(o.data))} aria-label="Remove ${o.label}">${icon('x', { size: 12 })}</button>` : ''}`;
    var a = merge({ class: cls, 'data-tone': tone, title: title, 'data-tour': o.tour }, o.removeAction ? {} : dataAttrs(o.data));
    if (o.href) { a.href = o.href; return h`<a${attrs(a)}>${inner}</a>`; }
    if (o.action && !o.removeAction) { a.type = 'button'; a['data-action'] = o.action; return h`<button${attrs(a)}>${inner}</button>`; }
    return h`<span${attrs(a)}>${inner}</span>`;
  };
  ui.marketTag = function (market, o) {
    o = o || {};
    var code = typeof market === 'object' && market ? market.code : (market || 'JP');
    var m = marketInfo(code);
    var sub = o.sub === false ? '' : (o.sub || (m.name + ' · ' + m.phase));
    return h`<span class="${cx('c-tag', 'c-tag--market', o.className)}" title="${m.name} market"${attrs({ 'data-tour': o.tour })}><span class="c-tag__dot" data-market="${code}" aria-hidden="true"></span><span class="c-tag__code">${code}</span>${sub ? h`<span class="c-tag__sub">${sub}</span>` : ''}</span>`;
  };
  ui.reqChip = function (id, o) {
    o = o || {};
    var dot = o.status ? h`<span class="c-req__dot" data-status="${o.status}" aria-hidden="true"></span>` : '';
    var label = h`${dot}<span>${id}</span>${o.status ? h`<span class="sr-only">, ${o.status.replace(/-/g, ' ')}</span>` : ''}`;
    var a = { class: 'c-req', title: o.title ? id + ': ' + o.title : id };
    if (o.href) return h`<a${attrs(merge(a, { href: o.href }))}>${label}</a>`;
    if (o.action) return h`<button type="button"${attrs(merge(a, { 'data-action': o.action }, dataAttrs(merge({ req: id }, o.data))))}>${label}</button>`;
    return h`<span${attrs(a)}>${label}</span>`;
  };
  /* cite: string label | { docId|doc, label|name, section, quote, kind:'file'|'answer'|'assumption'|'confirmed'|'open'|'ai' } */
  function normCite(c) {
    if (!c) return { label: 'Source' };
    if (typeof c === 'string') {
      var d = AIAE.document && AIAE.document(c);
      return d ? { docId: c, label: d.short || d.name } : { label: c };
    }
    var docId = c.docId || c.doc || c.id;
    var doc = docId && AIAE.document ? AIAE.document(docId) : null;
    var label = c.label || (doc && (doc.short || doc.name)) || c.name || 'Source';
    if (c.section && !c.label && doc) {
      var sec = (doc.sections || []).filter(function (s) { return s.id === c.section; })[0];
      if (sec) label += ' · ' + (c.sectionLabel || sec.title);
    }
    return { docId: docId, label: label, section: c.section, quote: c.quote, kind: c.kind || 'file' };
  }
  ui.sourceChip = function (cite, o) {
    o = o || {};
    var c = normCite(cite);
    var kind = c.kind || 'file';
    if (kind === 'answer') return h`<span class="c-cite c-cite--answer" title="${c.quote || 'From your answer'}">${icon('message', { size: 12 })}<span class="c-cite__label">${c.label === 'Source' ? 'From your answer' : c.label}</span></span>`;
    if (kind === 'assumption') return h`<span class="c-cite c-cite--assumption" title="${c.quote || 'Assumption — not confirmed yet'}">${icon('alert-triangle', { size: 12 })}<span class="c-cite__label">${c.label === 'Source' ? 'Assumption' : c.label}</span></span>`;
    var inner = h`${icon(kind === 'ai' ? 'sparkles' : 'file-text', { size: 12 })}<span class="c-cite__label">${c.label}</span>`;
    if (c.docId) {
      return h`<button type="button"${attrs(merge({
        class: cx('c-cite', kind === 'ai' && 'c-cite--ai'), 'data-action': 'open-cite', 'data-doc': c.docId, 'data-section': c.section,
        'data-quote': c.quote, title: c.quote ? '"' + c.quote + '"' : 'Open ' + c.label, 'data-tour': o.tour
      }))}>${inner}</button>`;
    }
    return h`<span class="${cx('c-cite', kind === 'ai' && 'c-cite--ai')}" title="${c.quote || c.label}">${inner}</span>`;
  };
  ui.citation = function (cite, o) {
    o = o || {};
    var c = normCite(cite);
    return h`<figure class="c-quote"><figcaption class="u-row">${ui.sourceChip(cite)}${o.meta ? h`<span class="c-quote__meta">${o.meta}</span>` : ''}</figcaption>${c.quote ? h`<blockquote class="c-quote__text">${c.quote}</blockquote>` : ''}</figure>`;
  };
  ui.factChip = function (kind, cite) {
    switch (kind) {
      case 'document': return ui.sourceChip(cite || 'From document');
      case 'confirmed': return h`<span class="c-cite c-cite--confirmed" title="Confirmed by you">${icon('check', { size: 12 })}<span class="c-cite__label">${(cite && cite.label) || 'Confirmed by you'}</span></span>`;
      case 'assumption': return h`<span class="c-cite c-cite--assumption" title="Assumption — not approved yet">${icon('alert-triangle', { size: 12 })}<span class="c-cite__label">${(cite && cite.label) || 'Assumption'}</span></span>`;
      case 'open': return h`<span class="c-cite c-cite--open" title="Open question">${icon('help', { size: 12 })}<span class="c-cite__label">${(cite && cite.label) || 'Open question'}</span></span>`;
      default: return ui.sourceChip(cite);
    }
  };

  var STATUS = {
    'draft': ['Draft', 'neutral'], 'not-started': ['Not started', 'neutral'], 'idle': ['Not started', 'neutral'], 'queued': ['Queued', 'neutral'],
    'not-ready': ['Not ready', 'neutral'], 'cancelled': ['Stopped', 'neutral'], 'skipped': ['Skipped', 'neutral'], 'not-connected': ['Not connected', 'neutral'],
    'ai-drafting': ['AI drafting', 'ai', 'spin'], 'drafting': ['AI drafting', 'ai', 'spin'], 'running': ['AI working', 'ai', 'spin'],
    'analysing': ['Analysing', 'ai', 'spin'], 'checking': ['Checking', 'ai', 'spin'], 'reading': ['Reading', 'ai', 'spin'],
    'ai-draft': ['AI draft', 'ai'], 'suggested': ['Suggested by AIAE', 'ai'],
    'needs-review': ['Needs your review', 'info'], 'needs-you': ['Needs you', 'info'], 'ready': ['Ready for approval', 'info'],
    'awaiting': ['Waiting for approval', 'info'], 'in-review': ['In review', 'info'], 'building': ['Building', 'info'], 'in-progress': ['In progress', 'info'],
    'changes-requested': ['Changes requested', 'warning'], 'proposed': ['Proposed', 'warning'], 'invalidated': ['Needs re-approval', 'warning'],
    'outdated': ['Source changed', 'warning'], 'stale': ['Out of date', 'warning'], 'waiting': ['Waiting', 'warning'], 'at-risk': ['At risk', 'warning'],
    'approved': ['Approved', 'success', 'check'], 'confirmed': ['Confirmed', 'success', 'check'], 'done': ['Done', 'success', 'check'],
    'passed': ['Passed', 'success', 'check'], 'complete': ['Complete', 'success', 'check'], 'reviewed': ['Reviewed', 'success', 'check'],
    'signed-off': ['Signed off', 'success', 'check'], 'live': ['Sample release', 'neutral'], 'in-use': ['Sample release', 'neutral'], 'connected': ['Simulated connection', 'neutral'],
    'healthy': ['Healthy', 'success'], 'resolved': ['Resolved', 'success', 'check'],
    'blocked': ['Blocked', 'danger'], 'failed': ['Failed', 'danger', 'x'], 'error': ['Error', 'danger'], 'unreadable': ["Couldn't read", 'danger'],
    'quarantined': ['Quarantined', 'danger', 'shield'],
    'locked': ['Locked', 'locked', 'lock']
  };
  ui.STATUS = STATUS;
  ui.statusChip = function (status, o) {
    o = o || {};
    var label, tone, mark;
    if (status && typeof status === 'object') { label = status.label; tone = status.tone || 'neutral'; mark = status.icon || (status.spin ? 'spin' : null); }
    else {
      var d = STATUS[status] || [capFirst(String(status || '').replace(/-/g, ' ')), 'neutral'];
      label = o.label || d[0]; tone = d[1]; mark = d[2];
    }
    var lead = mark === 'spin' ? raw('<span class="c-spinner" aria-hidden="true"></span>') : (mark ? icon(mark, { size: 12 }) : raw('<span class="c-status__dot" aria-hidden="true"></span>'));
    return h`<span class="${cx('c-status', o.className)}" data-tone="${tone}"${attrs({ title: o.title, 'data-tour': o.tour })}>${lead}<span>${label}</span></span>`;
  };
  ui.countBadge = function (n, o) { o = o || {}; return h`<span class="c-count"${attrs({ 'data-tone': o.tone, 'aria-label': o.label })}>${n}</span>`; };
  ui.reqBadge = function (kind) {
    var map = { required: 'Required', recommended: 'Recommended', optional: 'Optional' };
    return h`<span class="c-badge-req" data-kind="${kind}">${map[kind] || kind}</span>`;
  };

  /* ============================================================ avatar & people */
  ui.avatar = function (p, o) {
    o = o || {};
    var size = o.size || 28;
    if (p === 'ai' || (p && p.ai)) {
      return h`<span class="${cx('c-avatar', 'c-avatar--ai', size !== 28 && 'c-avatar--' + size)}" role="img" aria-label="AIAE">${icon('bot')}</span>`;
    }
    var person = getPerson(p) || { name: 'Unknown' };
    var ini = person.initials || initials(person.name);
    var tint = person.tint !== undefined ? person.tint : (person.tone !== undefined ? (Number(person.tone) + 4) % 5 : hash(person.id || person.name) % 5);
    return h`<span class="${cx('c-avatar', size !== 28 && 'c-avatar--' + size, o.className)}" data-tint="${tint}"${attrs(o.decorative ? { 'aria-hidden': 'true' } : { role: 'img', 'aria-label': person.name, title: o.title === false ? null : person.name })}>${ini}</span>`;
  };
  ui.personChip = function (personId, role, o) {
    o = o || {};
    var p = getPerson(personId) || { name: 'Unassigned' };
    var roleText = role ? (ROLE_LABELS[role] ? ui.roleLabel(role) : role) : (o.title ? p.title : (p.roleLabel || p.title || ''));
    if (p.persona) roleText = 'Sample persona' + (roleText ? ' · ' + roleText : '');
    var you = o.you || (o.ctx && o.ctx.user && o.ctx.user.id === p.id);
    return h`<span class="${cx('c-person', o.inline && 'c-person--inline', o.className)}">${ui.avatar(p, { size: o.size || 24, decorative: true })}<span class="c-person__text"><span class="c-person__name">${p.name}${you ? h` <span class="c-you">You</span>` : ''}</span>${roleText ? h`<span class="c-person__role">${roleText}</span>` : ''}</span></span>`;
  };

  /* ============================================================ card & KPI */
  ui.card = function (o) {
    o = o || {};
    var hl = o.headingLevel || 3;
    var titleId = o.id ? o.id + '-title' : null;
    var titleInner = o.href ? h`<a class="c-card__link" href="${o.href}">${o.title}</a>` : o.title;
    var title = o.title ? raw('<h' + hl + ' class="' + cx('c-card__title', o.clamp && 'c-card__title--clamp') + '"' + (titleId ? ' id="' + esc(titleId) + '"' : '') + '>' + String(h`${titleInner}`) + '</h' + hl + '>') : '';
    var head = (o.title || o.eyebrow || o.icon || o.actions) ? h`<div class="c-card__head">${o.icon ? h`<span class="c-card__icon" aria-hidden="true">${icon(o.icon, { size: 20 })}</span>` : ''}<div class="c-card__headtext">${o.eyebrow ? h`<span class="c-card__eyebrow">${o.eyebrow}</span>` : ''}${title}${o.subtitle ? h`<p class="c-card__subtitle">${o.subtitle}</p>` : ''}</div>${o.actions ? h`<div class="c-card__actions">${renderActions(o.actions)}</div>` : ''}</div>` : '';
    var a = merge({ class: cx('c-card', o.href && 'c-card--link', o.compact && 'c-card--compact', o.flat && 'c-card--flat', o.className), 'data-tone': o.tone, 'data-tour': o.tour, id: o.id, 'aria-labelledby': titleId }, dataAttrs(o.data));
    return h`<article${attrs(a)}>${head}${o.body ? h`<div class="c-card__body">${o.body}</div>` : ''}${o.footer ? h`<div class="c-card__footer">${o.footer}</div>` : ''}</article>`;
  };
  ui.kpiTile = function (o) {
    o = o || {};
    var empty = o.value === null || o.value === undefined || o.value === '';
    var deltaTone = o.deltaTone || 'neutral';
    var dir = o.deltaDir || (typeof o.delta === 'string' && /^[-−]/.test(o.delta) ? 'down' : 'up');
    var spark = '';
    if (Array.isArray(o.spark) && AIAE.widgets && AIAE.widgets.charts) spark = AIAE.widgets.charts.sparkline(o.spark, { width: 80, height: 24 });
    else if (o.spark && U.isSafe(o.spark)) spark = o.spark;
    var label = o.href ? h`<a class="c-kpi__link" href="${o.href}">${o.label}</a>` : o.label;
    return h`<div${attrs({ class: cx('c-kpi', o.hero && 'c-kpi--hero', empty && 'c-kpi--empty', o.href && 'c-kpi--link', o.className), 'data-tour': o.tour })}>
      <span class="c-kpi__label">${label}</span>
      <span class="c-kpi__value">${empty ? '—' : o.value}${o.unit ? h`<small>${o.unit}</small>` : ''}</span>
      <div class="c-kpi__foot">
        <span class="c-kpi__meta">${empty ? h`<span class="c-kpi__hint">${o.emptyText || 'No data in this range'}</span>` : (o.delta ? h`<span class="c-delta" data-tone="${deltaTone}">${icon(dir === 'down' ? 'trend-down' : 'trend-up')}<span>${o.delta}</span></span>` : '')}${o.hint ? h`<span class="c-kpi__hint">${o.delta ? ' ' : ''}${o.hint}</span>` : ''}</span>
        ${spark ? h`<span class="c-kpi__spark">${spark}</span>` : ''}
      </div>
    </div>`;
  };
  ui.dl = function (items, o) {
    o = o || {};
    return h`<dl class="${cx('c-dl', o.stacked && 'c-dl--stacked', o.className)}">${toArr(items).map(function (it) { return h`<dt>${it.label}</dt><dd>${it.value === undefined || it.value === null || it.value === '' ? h`<span class="u-subtle">${it.empty || 'Not known yet'}</span>` : it.value}</dd>`; })}</dl>`;
  };

  /* ============================================================ progress */
  function pctOf(p) { var n = Number(p) || 0; if (n > 0 && n <= 1 && String(p).indexOf('.') !== -1) n = n * 100; return Math.round(U.clamp(n, 0, 100)); }
  ui.progressBar = function (pct, o) {
    o = o || {};
    if (o.segments) return ui.segmentedBar(o.segments, o);
    var p = pctOf(pct);
    var size = o.size && o.size !== 6 ? 'c-progress--' + o.size : '';
    var tone = o.tone || (p >= 100 && o.autoTone !== false ? 'success' : null);
    var vt = o.valueText || (o.label ? o.label + ': ' + p + '%' : p + '%');
    var bar = h`<div${attrs({ class: cx('c-progress', size, o.indeterminate && 'c-progress--indeterminate', o.className), 'data-tone': tone, role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': o.indeterminate ? null : String(p), 'aria-valuetext': vt, 'aria-label': o.label || 'Progress', style: '--pct:' + p + '%' })}><span class="c-progress__fill"></span></div>`;
    if (!o.showLabel) return bar;
    return h`<div class="c-progress-field"><div class="c-progress-field__row"><span class="c-progress-field__label">${o.label}</span><span class="c-progress-field__value">${o.valueLabel || p + '%'}</span></div>${bar}</div>`;
  };
  ui.segmentedBar = function (segments, o) {
    o = o || {};
    var segs = typeof segments === 'number' ? (function () {
      var n = segments, p = pctOf(o.pct || 0), done = Math.floor(p / (100 / n)), out = [];
      for (var i = 0; i < n; i++) out.push(i < done ? { state: 'done' } : (i === done && p < 100 ? { state: 'current', pct: Math.round((p % (100 / n)) * n) } : { state: 'todo' }));
      return out;
    })() : segments;
    return h`<div class="c-segbar" role="img" aria-label="${o.label || 'Progress'}">${segs.map(function (s) { return h`<span class="c-segbar__seg" data-state="${s.state || 'todo'}"${attrs({ style: s.pct !== undefined ? '--pct:' + pctOf(s.pct) + '%' : null, title: s.label })}></span>`; })}</div>`;
  };
  var RING = { 16: [2, 7], 24: [3, 10.5], 32: [3, 14.5], 40: [3.5, 18], 64: [6, 29] };
  ui.progressRing = function (pct, o) {
    o = o || {};
    var size = RING[o.size] ? o.size : 32;
    var sw = RING[size][0], r = RING[size][1], c = size / 2;
    var p = pctOf(pct);
    var circ = 2 * Math.PI * r;
    var off = circ * (1 - p / 100);
    var tone = o.tone || (p >= 100 ? 'success' : null);
    var showValue = o.showValue !== false && size >= 32;
    var inner = o.icon ? icon(o.icon) : (showValue ? (o.valueLabel !== undefined ? o.valueLabel : (p >= 100 && o.checkAtFull !== false ? icon('check') : p + '%')) : '');
    return h`<span${attrs({ class: cx('c-ring', 'c-ring--' + size, o.spin && 'c-ring--spin', o.className), 'data-tone': tone, 'data-tour': o.tour })}><svg viewBox="0 0 ${size} ${size}" aria-hidden="true" focusable="false"><circle class="c-ring__track" cx="${c}" cy="${c}" r="${r}" stroke-width="${sw}"></circle><circle class="c-ring__fill" cx="${c}" cy="${c}" r="${r}" stroke-width="${sw}" stroke-dasharray="${circ.toFixed(2)}" stroke-dashoffset="${off.toFixed(2)}"></circle></svg>${inner ? h`<span class="c-ring__value" aria-hidden="true">${inner}</span>` : ''}<span class="sr-only">${o.label ? o.label + ': ' : ''}${p}%</span></span>`;
  };

  /* ============================================================ stepper */
  function stepStatus(s) { return s.status === 'complete' ? 'done' : (s.status || 'upcoming'); }
  ui.stepper = function (o) {
    o = o || {};
    var steps = toArr(o.steps);
    var variant = o.variant || 'wizard';
    var label = o.label || 'Progress';
    if (variant === 'mini') {
      var ci = steps.findIndex(function (s) { return stepStatus(s) === 'current'; });
      if (ci < 0) ci = 0;
      return h`<div class="c-stepper c-stepper--mini"${attrs({ 'data-tour': o.tour })}><div class="c-stepper__title"><span class="c-stepper__count">Step ${ci + 1} of ${steps.length}</span><span class="c-stepper__current">${steps[ci] ? steps[ci].label : ''}</span></div><div class="c-stepper__dots" role="img" aria-label="Step ${ci + 1} of ${steps.length}">${steps.map(function (s) { return h`<span data-status="${stepStatus(s)}"></span>`; })}</div></div>`;
    }
    var items = steps.map(function (s, i) {
      var st = stepStatus(s);
      var mark = st === 'done' ? icon('check') : st === 'error' ? icon('alert-circle') : st === 'locked' ? icon('lock', { size: 12 }) : st === 'ai' ? icon('sparkles', { size: 12 }) : String(i + 1);
      var srState = { done: 'completed', current: 'current step', error: 'needs attention', locked: 'locked', upcoming: 'not started' }[st] || st;
      var circle = h`<span class="c-step__circle" aria-hidden="true">${mark}</span>`;
      var text = variant === 'vertical'
        ? h`<span class="c-step__text"><span class="c-step__label">${s.label}</span>${s.description ? h`<span class="c-step__desc">${s.description}</span>` : ''}</span>`
        : h`<span class="c-step__label">${s.label}</span>`;
      var sr = h`<span class="sr-only">, ${srState}</span>`;
      var body;
      if (s.href && st !== 'locked') body = h`<a class="c-step__link" href="${s.href}"${attrs({ 'aria-current': st === 'current' ? 'step' : null })}>${circle}${text}${sr}</a>`;
      else if (s.action && st !== 'locked') body = h`<button type="button" class="c-step__link" data-action="${s.action}" data-key="${s.key}"${attrs({ 'aria-current': st === 'current' ? 'step' : null })}>${circle}${text}${sr}</button>`;
      else body = h`${circle}${text}${sr}`;
      if (variant === 'vertical') body = h`${body}`;
      var line = variant === 'wizard' && i < steps.length - 1 ? h`<li class="c-step__line" aria-hidden="true" data-done="${st === 'done' ? 'true' : 'false'}"></li>` : '';
      var pct = variant === 'vertical' && s.pct !== undefined ? h`<span class="c-step__pct">${pctOf(s.pct)}%</span>` : '';
      return h`<li class="c-step" data-status="${st}"${attrs({ 'data-key': s.key, 'aria-current': st === 'current' && !s.href ? 'step' : null, title: st === 'locked' && s.reason ? s.reason : (variant === 'wizard' ? (i + 1) + '. ' + s.label : null) })}>${body}${pct}</li>${line}`;
    });
    var list = h`<ol class="${cx('c-stepper', 'c-stepper--' + variant, o.className)}" aria-label="${label}"${attrs({ 'data-tour': variant === 'wizard' ? null : o.tour })}>${items}</ol>`;
    return variant === 'wizard' ? h`<div class="c-stepper-wrap"${attrs({ 'data-tour': o.tour })}>${list}</div>` : list;
  };

  /* ============================================================ tabs (overflow → "More" menu, never horizontal scroll) */
  ui.tabs = function (o) {
    o = o || {};
    var items = toArr(o.items);
    var id = o.id || uid('tabs');
    var active = o.active;
    var tabs = items.map(function (it) {
      var sel = it.key === active;
      var a = merge({
        class: cx('c-tab', sel && 'is-active'), role: 'tab', id: id + '-' + it.key, 'aria-selected': String(sel), tabindex: sel ? '0' : '-1',
        'aria-controls': it.panel || o.panel, 'data-key': it.key, title: it.description || (it.disabled ? it.disabledReason : null), 'data-tour': it.tour
      }, dataAttrs(it.data));
      var inner = h`${it.icon ? icon(it.icon) : ''}<span>${it.label}</span>${it.count !== undefined && it.count !== null ? h`<span class="c-tab__count">${it.count}</span>` : ''}${it.locked ? icon('lock', { size: 14 }) : ''}`;
      if (it.disabled) return h`<button type="button"${attrs(merge(a, { 'aria-disabled': 'true', 'data-action': 'disabled-reason', 'data-reason': it.disabledReason || 'Not available yet' }))}>${inner}</button>`;
      if (it.href) return h`<a${attrs(merge(a, { href: it.href, 'aria-current': sel ? 'page' : null }))}>${inner}</a>`;
      return h`<button type="button"${attrs(merge(a, { 'data-action': it.action || o.action }))}>${inner}</button>`;
    });
    return h`<div${attrs({ class: cx('c-tabs', o.size === 'panel' && 'c-tabs--panel', o.flush && 'c-tabs--flush', o.className), 'data-c-tabs': true, id: id, 'data-tour': o.tour })}><div class="c-tabs__list" role="tablist" aria-label="${o.label || 'Sections'}">${tabs}</div><div class="c-tabs__more" hidden><button type="button" class="c-tab" data-action="tabs-more" aria-haspopup="menu" aria-expanded="false"><span>More</span>${icon('chevron-down', { size: 14 })}</button></div></div>`;
  };
  function layoutTabs(t) {
    if (!t.isConnected) return;
    var list = t.querySelector('.c-tabs__list'), more = t.querySelector('.c-tabs__more');
    if (!list || !more) return;
    var tabs = Array.prototype.slice.call(list.querySelectorAll(':scope > .c-tab'));
    tabs.forEach(function (x) { x.classList.remove('is-overflow'); });
    more.hidden = true;
    var avail = t.clientWidth;
    if (!avail) return;
    var widths = tabs.map(function (x) { return x.getBoundingClientRect().width; });
    var total = widths.reduce(function (s, w) { return s + w; }, 0);
    if (total <= avail + 0.5) return;
    more.hidden = false;
    var room = avail - more.getBoundingClientRect().width;
    var activeIdx = tabs.findIndex(function (x) { return x.getAttribute('aria-selected') === 'true' || x.classList.contains('is-active'); });
    var used = activeIdx >= 0 ? widths[activeIdx] : 0;
    var keep = {};
    if (activeIdx >= 0) keep[activeIdx] = true;
    for (var i = 0; i < tabs.length; i++) {
      if (i === activeIdx) continue;
      if (used + widths[i] <= room) { used += widths[i]; keep[i] = true; } else break;
    }
    tabs.forEach(function (x, j) { if (!keep[j]) x.classList.add('is-overflow'); });
    var hidden = tabs.filter(function (x) { return x.classList.contains('is-overflow'); });
    var btn = more.querySelector('button');
    if (btn) btn.setAttribute('aria-label', 'More sections (' + hidden.length + ')');
  }
  function openTabsMenu(t, btn) {
    var list = t.querySelector('.c-tabs__list');
    var hidden = Array.prototype.slice.call(list.querySelectorAll(':scope > .c-tab.is-overflow'));
    var menu = document.createElement('div');
    menu.className = 'c-menu';
    menu.setAttribute('role', 'menu');
    menu.setAttribute('aria-label', 'More sections');
    hidden.forEach(function (tab) {
      var item = tab.cloneNode(true);
      item.className = cx('c-menu__item', tab.classList.contains('is-active') && 'is-active');
      item.removeAttribute('id'); item.removeAttribute('aria-selected'); item.removeAttribute('aria-controls'); item.removeAttribute('data-tour');
      item.setAttribute('role', 'menuitem');
      item.setAttribute('tabindex', '-1');
      var count = item.querySelector('.c-tab__count');
      if (count) count.className = 'c-menu__meta';
      menu.appendChild(item);
    });
    var pop = ui.popover(btn, menu, { pad: false, role: 'presentation', placement: 'bottom-end' });
    if (pop && AIAE.a11y) {
      AIAE.a11y.rovingTabindex(menu, '.c-menu__item', { orientation: 'vertical' });
      var first = menu.querySelector('.c-menu__item');
      if (first) first.focus();
    }
  }
  var tabObserver = window.ResizeObserver ? new ResizeObserver(function (entries) {
    entries.forEach(function (e) {
      if (!e.target.isConnected) { tabObserver.unobserve(e.target); return; }
      requestAnimationFrame(function () { layoutTabs(e.target); });
    });
  }) : null;
  function initTabs(t) {
    t.setAttribute('data-c-ready', '');
    var list = t.querySelector('.c-tabs__list');
    if (AIAE.a11y && list) AIAE.a11y.rovingTabindex(list, '.c-tab:not(.is-overflow)', { orientation: 'horizontal' });
    var btn = t.querySelector('.c-tabs__more button');
    if (btn) btn.addEventListener('click', function (ev) { ev.preventDefault(); ev.stopPropagation(); openTabsMenu(t, btn); });
    layoutTabs(t);
    if (tabObserver) tabObserver.observe(t);
  }
  actions['tabs-more'] = function (ctx, el) { var t = el.closest('[data-c-tabs]'); if (t) openTabsMenu(t, el); };

  /* ============================================================ segmented */
  ui.segmented = function (o) {
    o = o || {};
    var items = toArr(o.items).map(function (it) { return typeof it === 'string' ? { key: it, label: it } : it; });
    var active = o.active !== undefined ? o.active : (items[0] && (items[0].key || items[0].value));
    var cls = cx('c-segmented', o.size === 'sm' && 'c-segmented--sm', o.block && 'c-segmented--block', o.className);
    if (o.action) {
      return h`<div${attrs({ class: cls, role: 'radiogroup', 'aria-label': o.label || o.name || 'Options', 'data-tour': o.tour, 'data-c-seg': true })}>${items.map(function (it) {
        var key = it.key !== undefined ? it.key : it.value;
        var sel = key === active;
        var a = merge({ type: 'button', class: 'c-segmented__item', role: 'radio', 'aria-checked': String(sel), tabindex: sel ? '0' : '-1', lang: it.lang, title: it.title || (it.disabled ? it.disabledReason : null) }, dataAttrs(merge({ name: o.name, value: key }, it.data)));
        if (it.disabled) { a['aria-disabled'] = 'true'; a['data-action'] = 'disabled-reason'; a['data-reason'] = it.disabledReason || 'Not available'; }
        else a['data-action'] = o.action;
        return h`<button${attrs(a)}>${it.icon ? icon(it.icon) : ''}<span>${it.label}</span></button>`;
      })}</div>`;
    }
    var name = o.name || uid('seg');
    return h`<div${attrs({ class: cls, role: 'radiogroup', 'aria-label': o.label || name, 'data-tour': o.tour })}>${items.map(function (it) {
      var key = it.key !== undefined ? it.key : it.value;
      return h`<label><input class="sr-only" type="radio" name="${name}" value="${key}"${attrs({ checked: key === active, disabled: !!it.disabled })}><span class="c-segmented__item"${attrs({ lang: it.lang })}>${it.icon ? icon(it.icon) : ''}${it.label}</span></label>`;
    })}</div>`;
  };

  /* ============================================================ table */
  ui.table = function (o) {
    o = o || {};
    var cols = toArr(o.columns);
    var rows = toArr(o.rows);
    function cell(col, row) {
      var v = typeof col.render === 'function' ? col.render(row) : row[col.key];
      return v === undefined || v === null || v === '' ? (col.emptyText !== undefined ? col.emptyText : '—') : v;
    }
    function ccls(col) { return cx(col.align === 'right' || col.numeric ? 'is-num' : '', col.align === 'center' && 'is-center', col.mono && 'is-mono', col.strong && 'is-strong', col.muted && 'is-muted', col.className); }
    var head = h`<thead><tr>${cols.map(function (c) { return h`<th scope="col"${attrs({ class: cx(c.align === 'right' || c.numeric ? 'is-num' : '', c.align === 'center' && 'is-center') || null })}>${c.label}${c.srLabel ? h`<span class="sr-only">${c.srLabel}</span>` : ''}</th>`; })}</tr></thead>`;
    var body;
    if (!rows.length) {
      body = h`<tbody><tr class="c-table__empty"><td colspan="${cols.length}">${o.empty || 'Nothing to show yet.'}</td></tr></tbody>`;
    } else {
      body = h`<tbody>${rows.map(function (r) {
        if (r && r.group) return h`<tr class="c-table__group"><td colspan="${cols.length}">${r.group}</td></tr>`;
        var key = o.rowKey ? r[o.rowKey] : r.id;
        return h`<tr${attrs({ class: cx(o.selectedKey !== undefined && key === o.selectedKey && 'is-selected', r._className) || null, 'aria-selected': o.selectedKey !== undefined && key === o.selectedKey ? 'true' : null, 'data-key': key })}>${cols.map(function (c, ci) {
          var tag = c.rowHeader || (ci === 0 && o.rowHeader) ? 'th' : 'td';
          return raw('<' + tag + (tag === 'th' ? ' scope="row"' : '') + (ccls(c) ? ' class="' + esc(ccls(c)) + '"' : '') + '>' + String(h`${cell(c, r)}`) + '</' + tag + '>');
        })}</tr>`;
      })}</tbody>`;
    }
    var colgroup = cols.some(function (c) { return c.width; }) ? h`<colgroup>${cols.map(function (c) { return h`<col${attrs({ style: c.width ? '--w:' + (typeof c.width === 'number' ? c.width + 'px' : c.width) : null })}>`; })}</colgroup>` : '';
    var caption = o.caption ? h`<caption${attrs({ class: o.captionHidden ? 'sr-only' : null })}>${o.caption}</caption>` : '';
    return h`<div${attrs({ class: cx('c-table-wrap', o.scroll && 'c-table-wrap--scroll', o.className), 'data-tour': o.tour })}><table class="${cx('c-table', o.compact && 'c-table--compact', o.fixed && 'c-table--fixed')}">${caption}${colgroup}${head}${body}</table></div>`;
  };

  /* ============================================================ timeline & checklist */
  function agentName(key) {
    if (!key) return '';
    var a = AIAE.registry && AIAE.registry.agents && AIAE.registry.agents[key];
    return (a && (a.name || a.label)) || key;
  }
  ui.agentName = agentName;
  ui.timeline = function (items, o) {
    o = o || {};
    return h`<ol class="${cx('c-timeline', o.className)}"${attrs({ 'data-tour': o.tour, 'aria-label': o.label })}>${toArr(items).map(function (it) {
      var st = it.status || 'waiting';
      var mark = st === 'done' ? icon('check') : st === 'running' ? raw('<span class="c-spinner" aria-hidden="true"></span>') : st === 'failed' ? icon('alert-circle') : st === 'warning' ? icon('alert-triangle') : st === 'current' ? icon('dot', { size: 12 }) : (it.icon ? icon(it.icon, { size: 12 }) : '');
      var sr = { done: 'Done', running: 'In progress', failed: 'Failed', warning: 'Needs attention', current: 'Current', waiting: 'Not started', queued: 'Queued' }[st] || st;
      return h`<li class="c-timeline__item" data-status="${st}"><span class="c-timeline__marker" aria-hidden="true">${mark}</span><div class="c-timeline__body"><span class="c-timeline__label"><span class="sr-only">${sr}: </span>${it.label}</span>${it.detail ? h`<span class="c-timeline__detail">${it.detail}</span>` : ''}${(it.agent || it.person || it.tags) ? h`<span class="c-timeline__meta">${it.agent ? ui.tag({ kind: 'ai', label: 'AIAE · ' + agentName(it.agent) }) : ''}${it.person ? ui.personChip(it.person, it.role, { size: 20, inline: true }) : ''}${toArr(it.tags)}</span>` : ''}</div>${it.time ? h`<span class="c-timeline__time">${it.time}</span>` : h`<span></span>`}</li>`;
    })}</ol>`;
  };
  ui.checklist = function (items, o) {
    o = o || {};
    return h`<ul class="${cx('c-checklist', o.compact && 'c-checklist--compact', o.className)}"${attrs({ 'data-tour': o.tour, 'aria-label': o.label })}>${toArr(items).map(function (it) {
      var ok = !!it.ok;
      var state = it.state || (ok ? null : (it.warning ? 'warning' : null));
      var ic = ok ? 'check-circle' : state === 'warning' ? 'alert-triangle' : state === 'danger' ? 'alert-circle' : 'circle';
      var label = it.href && !ok ? h`<a href="${it.href}">${it.label}</a>` : it.label;
      return h`<li class="c-checklist__item" data-ok="${ok ? 'true' : 'false'}"${attrs({ 'data-state': state })}><span class="c-checklist__icon">${icon(ic, { label: ok ? 'Done' : 'Not done' })}</span><span class="c-checklist__text"><span class="c-checklist__label">${label}</span>${it.detail ? h`<span class="c-checklist__detail">${it.detail}</span>` : ''}</span>${it.action && !ok ? h`<span class="c-checklist__action">${ui.linkButton({ label: it.actionLabel || 'Fix', action: it.action, data: it.data })}</span>` : ''}</li>`;
    })}</ul>`;
  };

  /* ============================================================ flow strip */
  function flowIndex(flow, current) {
    if (current === undefined || current === null) return -1;
    if (typeof current === 'number') return current;
    return flow.findIndex(function (f) { return f.id === current; });
  }
  ui.flowStrip = function (flow, o) {
    o = o || {};
    flow = toArr(flow);
    var size = o.size || 'sm';
    var cur = flowIndex(flow, o.current);
    var listHtml = h`<ol class="c-flowlist">${flow.map(function (f, i) { return h`<li><span class="c-flow-num" data-n="${Math.min(i + 1, 6)}" aria-hidden="true">${i + 1}</span><span>${f.label}</span></li>`; })}</ol>`;
    if (size === 'md') {
      return h`<div class="c-flowstrip c-flowstrip--md"${attrs({ 'data-tour': o.tour })}><ol class="c-flowstrip__chips" aria-label="Lead flow, ${flow.length} steps">${flow.map(function (f, i) {
        return h`<li class="u-row">${ui.tag({ kind: 'flow', n: Math.min(i + 1, 6), label: f.label, className: i === cur ? 'is-current' : '' })}${i < flow.length - 1 ? h`<span class="c-flowstrip__sep" aria-hidden="true">${icon('chevron-right', { size: 14 })}</span>` : ''}</li>`;
      })}</ol></div>`;
    }
    var track = h`<span class="c-flowstrip__track" aria-hidden="true">${flow.map(function (f, i) { return h`<span class="${cx('c-flowstrip__dot', i === cur && 'is-current')}" data-n="${Math.min(i + 1, 6)}" title="${i + 1}. ${f.label}"></span>${i < flow.length - 1 ? raw('<span class="c-flowstrip__line"></span>') : ''}`; })}</span>`;
    var caption = o.caption !== false ? h`<span class="c-flowstrip__caption">${o.caption || (flow.length ? flow[0].label + ' → … → ' + flow[flow.length - 1].label + ' · ' + flow.length + ' steps' : 'No steps yet')}</span>` : '';
    if (o.interactive) {
      return h`<div class="c-flowstrip"${attrs({ 'data-tour': o.tour })}><button type="button" class="c-flowstrip__btn" data-action="flow-popover" aria-label="Lead flow, ${flow.length} steps. Show all steps">${track}${caption}<template class="c-flowstrip__tpl"><div class="c-popover__title">Lead flow · ${flow.length} steps</div>${listHtml}</template></button></div>`;
    }
    return h`<div class="c-flowstrip" role="img" aria-label="Lead flow: ${flow.map(function (f, i) { return (i + 1) + '. ' + f.label; }).join(', ')}"${attrs({ 'data-tour': o.tour })}>${track}${caption}</div>`;
  };
  actions['flow-popover'] = function (ctx, el) {
    var tpl = el.querySelector('template.c-flowstrip__tpl');
    if (tpl) ui.popover(el, tpl.innerHTML, { label: 'Lead flow' });
  };

  /* ============================================================ illustrations (160×120 monoline spot art) */
  var ILLUS = {
    systems: '<path class="s" d="M18 106h124"/><rect class="f1 s" x="44" y="22" width="84" height="56" rx="8"/><rect class="f0 s" x="32" y="34" width="84" height="56" rx="8"/><rect class="a" x="44" y="47" width="26" height="6" rx="3"/><rect class="f3" x="44" y="60" width="58" height="5" rx="2.5"/><rect class="f3" x="44" y="70" width="40" height="5" rx="2.5"/><path class="l" d="M122 30c12 0 18 8 18 19-12 0-18-8-18-19Z"/><path class="s" d="M122 30c5 7 10 13 18 19"/>',
    sources: '<path class="s" d="M18 106h124"/><path class="f0 s" d="M40 28h80l-28 34v26l-24 10V62Z"/><path class="as" d="M56 40h48"/><rect class="f2" x="18" y="18" width="22" height="14" rx="4"/><rect class="f2" x="120" y="18" width="22" height="14" rx="4"/><rect class="f2" x="69" y="10" width="22" height="12" rx="4"/><path class="sd" d="M30 32l14 8M130 32l-14 8M80 22v8"/><path class="l" d="M98 88c9 0 14 6 14 14-9 0-14-6-14-14Z"/>',
    'not-live': '<path class="s" d="M18 106h124"/><rect class="f0 s" x="28" y="24" width="104" height="70" rx="8"/><path class="s" d="M28 38h104"/><circle class="f3" cx="38" cy="31" r="2.5"/><circle class="f3" cx="46" cy="31" r="2.5"/><path class="sd" d="M40 80l18-12 16 8 18-16 16 6 14-10"/><rect class="a" x="40" y="46" width="22" height="5" rx="2.5"/><path class="l" d="M120 86c9 0 14 6 14 14-9 0-14-6-14-14Z"/>',
    inbox: '<path class="s" d="M18 106h124"/><path class="f0 s" d="M34 62 48 34h64l14 28v28a6 6 0 0 1-6 6H40a6 6 0 0 1-6-6Z"/><path class="f1 s" d="M34 62h26l6 10h28l6-10h26"/><circle class="f0" cx="112" cy="34" r="15"/><circle class="s" cx="112" cy="34" r="15"/><path class="ok" d="m105 34 5 5 9-10"/><path class="l" d="M30 90c9 0 14 6 14 14-9 0-14-6-14-14Z"/>',
    normal: '<path class="s" d="M18 106h124"/><rect class="f0 s" x="26" y="30" width="108" height="62" rx="8"/><path class="as" d="M36 64h22l7-14 10 26 8-12h41"/><circle class="f0" cx="118" cy="30" r="14"/><circle class="s" cx="118" cy="30" r="14"/><path class="ok" d="m111.5 30 4.5 4.5 8.5-9"/><path class="l" d="M24 90c9 0 14 6 14 14-9 0-14-6-14-14Z"/>',
    search: '<path class="s" d="M18 106h124"/><rect class="f1 s" x="30" y="28" width="70" height="58" rx="8"/><rect class="f3" x="40" y="40" width="44" height="5" rx="2.5"/><rect class="f3" x="40" y="51" width="32" height="5" rx="2.5"/><rect class="f3" x="40" y="62" width="38" height="5" rx="2.5"/><circle class="f0" cx="102" cy="64" r="20"/><circle class="s" cx="102" cy="64" r="20"/><path class="as" d="m116 78 16 16"/><path class="s" d="M95 64h14"/><path class="l" d="M126 22c9 0 14 6 14 14-9 0-14-6-14-14Z"/>',
    locked: '<path class="sd" d="M14 100c22-8 34-26 66-26s44 18 66 26"/><path class="s" d="M18 106h124"/><rect class="f0 s" x="56" y="44" width="48" height="40" rx="7"/><path class="s" d="M66 44v-9a14 14 0 0 1 28 0v9"/><circle class="a" cx="80" cy="61" r="4.5"/><path class="as" d="M80 65v8"/><path class="l" d="M116 22c9 0 14 6 14 14-9 0-14-6-14-14Z"/>',
    error: '<path class="s" d="M18 106h124"/><rect class="f0 s" x="30" y="58" width="48" height="24" rx="12" transform="rotate(-30 54 70)"/><rect class="f1 s" x="40" y="65" width="26" height="10" rx="5" transform="rotate(-30 53 70)"/><rect class="f0 s" x="84" y="34" width="48" height="24" rx="12" transform="rotate(-30 108 46)"/><rect class="f1 s" x="95" y="41" width="26" height="10" rx="5" transform="rotate(-30 108 46)"/><path class="bad" d="M80 48l-4-8M86 56l8-3M74 62l-7 4"/><circle class="a" cx="122" cy="24" r="4"/><path class="l" d="M26 88c9 0 14 6 14 14-9 0-14-6-14-14Z"/>',
    documents: '<path class="s" d="M18 106h124"/><rect class="f1 s" x="54" y="20" width="58" height="74" rx="6"/><rect class="f0 s" x="42" y="28" width="58" height="74" rx="6"/><rect class="f3" x="52" y="44" width="38" height="4" rx="2"/><rect class="f3" x="52" y="54" width="30" height="4" rx="2"/><rect class="f3" x="52" y="64" width="34" height="4" rx="2"/><path class="ai" d="M112 24Q113 33 122 34 113 35 112 44 111 35 102 34 111 33 112 24Z"/><path class="l" d="M26 88c9 0 14 6 14 14-9 0-14-6-14-14Z"/>',
    chat: '<path class="s" d="M18 106h124"/><path class="f0 s" d="M30 30h66a8 8 0 0 1 8 8v28a8 8 0 0 1-8 8H56l-14 12V74H30a8 8 0 0 1-8-8V38a8 8 0 0 1 8-8Z"/><path class="f1 s" d="M84 54h46a8 8 0 0 1 8 8v20a8 8 0 0 1-8 8h-6v10l-12-10H84a8 8 0 0 1-8-8V62a8 8 0 0 1 8-8Z"/><rect class="f3" x="34" y="44" width="46" height="5" rx="2.5"/><rect class="f3" x="34" y="55" width="30" height="5" rx="2.5"/><path class="ai" d="M60 8Q61 16 69 17 61 18 60 26 59 18 51 17 59 16 60 8Z"/>'
  };
  ui.illustrations = ILLUS;
  AIAE.illustrations = AIAE.illustrations || ILLUS;
  ui.illustration = function (name, o) {
    o = o || {};
    var body = ILLUS[name] || ILLUS.search;
    return raw('<svg class="' + cx('c-illus', o.size === 'sm' && 'c-illus--sm') + '" viewBox="0 0 160 120" aria-hidden="true" focusable="false">' + body + '</svg>');
  };

  /* ============================================================ states */
  ui.emptyState = function (o) {
    o = o || {};
    var art = o.illustration ? h`<div class="c-empty__art">${ui.illustration(o.illustration, { size: o.compact ? 'sm' : null })}</div>` : (o.icon ? h`<span class="c-empty__icon" aria-hidden="true">${icon(o.icon, { size: 24 })}</span>` : '');
    var hl = o.headingLevel || 2;
    return h`<div${attrs({ class: cx('c-empty', o.boxed && 'c-empty--boxed', o.compact && 'c-empty--compact', o.className), 'data-tone': o.tone, 'data-tour': o.tour, role: o.role })}>${art}${raw('<h' + hl + ' class="c-empty__title">' + String(h`${o.title || 'Nothing here yet'}`) + '</h' + hl + '>')}${o.body ? h`<p class="c-empty__body">${o.body}</p>` : ''}${o.list ? h`<ul class="c-empty__list">${toArr(o.list).map(function (li) { var ok = typeof li === 'object' && li.ok; return h`<li${attrs({ 'data-ok': ok ? 'true' : null })}>${icon(ok ? 'check-circle' : 'circle')}<span>${typeof li === 'object' ? li.label : li}</span></li>`; })}</ul>` : ''}${o.actions ? h`<div class="c-empty__actions">${renderActions(o.actions)}</div>` : ''}</div>`;
  };
  ui.skeleton = function (o) {
    o = o || {};
    var kind = o.kind || 'text';
    var n = o.count || (kind === 'text' ? 3 : kind === 'table' ? 5 : 3);
    var sr = raw('<span class="sr-only" role="status">Loading…</span>');
    var i, out = [];
    if (kind === 'text') {
      var widths = ['', 'c-skel--w90', 'c-skel--w75', 'c-skel--w60'];
      for (i = 0; i < n; i++) out.push(h`<span class="${cx('c-skel', 'c-skel--line', widths[i % 4])}"></span>`);
      return h`<div class="c-skeleton c-skeleton--text" aria-busy="true">${sr}${out}</div>`;
    }
    if (kind === 'card') {
      for (i = 0; i < n; i++) out.push(raw('<div class="c-skel-card" aria-hidden="true"><div class="c-skel-card__head"><span class="c-skel c-skel--icon"></span><span class="c-skel c-skel--title"></span></div><span class="c-skel c-skel--line"></span><span class="c-skel c-skel--line c-skel--w75"></span><span class="c-skel c-skel--line c-skel--w40"></span></div>'));
      return h`<div class="c-skeleton c-skeleton--grid" aria-busy="true">${sr}${out}</div>`;
    }
    if (kind === 'tiles') {
      for (i = 0; i < n; i++) out.push(raw('<div class="c-skel-tile" aria-hidden="true"><span class="c-skel c-skel--line c-skel--w60"></span><span class="c-skel c-skel--title"></span><span class="c-skel c-skel--line c-skel--w40"></span></div>'));
      return h`<div class="c-skeleton c-skeleton--tiles" aria-busy="true">${sr}${out}</div>`;
    }
    if (kind === 'table') {
      out.push(raw('<div class="c-skel-table__row" aria-hidden="true"><span class="c-skel c-skel--line c-skel--w40"></span><span class="c-skel c-skel--line c-skel--w60"></span><span class="c-skel c-skel--line c-skel--w60"></span><span class="c-skel c-skel--line"></span></div>'));
      for (i = 0; i < n; i++) out.push(raw('<div class="c-skel-table__row" aria-hidden="true"><span class="c-skel c-skel--line c-skel--w75"></span><span class="c-skel c-skel--line c-skel--w60"></span><span class="c-skel c-skel--line c-skel--w40"></span><span class="c-skel c-skel--line"></span></div>'));
      return h`<div class="c-skel-table" aria-busy="true">${sr}${out}</div>`;
    }
    if (kind === 'canvas') {
      return h`<div class="c-skel-canvas" aria-busy="true"><span class="c-skel"></span><span class="c-skel"></span><span class="c-skel"></span><span class="c-skel"></span><span class="c-skel"></span>${sr}</div>`;
    }
    return ui.skeleton({ kind: 'text', count: n });
  };
  ui.errorState = function (o) {
    o = o || {};
    return h`<div${attrs({ class: cx('c-empty', o.boxed !== false && 'c-empty--boxed', o.compact && 'c-empty--compact', o.className), 'data-tone': 'danger', role: 'alert' })}>${o.compact ? h`<span class="c-empty__icon" aria-hidden="true">${icon('alert-circle', { size: 24 })}</span>` : h`<div class="c-empty__art">${ui.illustration('error')}</div>`}<h2 class="c-empty__title">${o.title || "This didn't load"}</h2><p class="c-empty__body">${o.body || 'Something went wrong while loading this view. Your work is saved. Try again.'}</p>${o.retryAction || o.actions ? h`<div class="c-empty__actions">${o.retryAction ? ui.button({ label: o.retryLabel || 'Try again', icon: 'refresh', variant: 'secondary', action: o.retryAction, data: o.data }) : ''}${renderActions(o.actions)}</div>` : ''}</div>`;
  };
  ui.lockedState = function (o) {
    o = o || {};
    return h`<div${attrs({ class: cx('c-empty', 'c-empty--boxed', o.className), 'data-tone': 'locked', 'data-tour': o.tour })}><div class="c-empty__art">${ui.illustration('locked')}</div><h2 class="c-empty__title">${o.title || 'This step is locked'}</h2><p class="c-empty__body">${o.reason || 'It unlocks when the previous step is approved.'}</p>${o.prerequisites ? h`<ul class="c-empty__list">${toArr(o.prerequisites).map(function (li) { var ok = typeof li === 'object' && li.ok; return h`<li${attrs({ 'data-ok': ok ? 'true' : null })}>${icon(ok ? 'check-circle' : 'circle')}<span>${typeof li === 'object' ? li.label : li}</span></li>`; })}</ul>` : ''}${o.href ? h`<div class="c-empty__actions">${ui.button({ label: o.hrefLabel || 'Go to the step that unlocks this', href: o.href, variant: 'secondary', iconRight: 'arrow-right' })}</div>` : ''}</div>`;
  };
  var BANNER_ICON = { info: 'info', success: 'check-circle', warning: 'alert-triangle', danger: 'alert-circle', ai: 'sparkles', neutral: 'clock' };
  ui.banner = function (o) {
    o = o || {};
    var tone = o.tone || 'info';
    return h`<div${attrs({ class: cx('c-banner', o.className), 'data-tone': tone, role: tone === 'danger' ? 'alert' : null, 'data-tour': o.tour, id: o.id })}><span class="c-banner__icon" aria-hidden="true">${icon(o.icon || BANNER_ICON[tone] || 'info', { size: 20 })}</span><div class="c-banner__text">${o.title ? h`<span class="c-banner__title">${o.title}</span>` : ''}${o.body ? h`<span class="c-banner__body">${o.body}</span>` : ''}</div>${o.actions ? h`<div class="c-banner__actions">${renderActions(o.actions)}</div>` : ''}${o.dismissAction ? h`<button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm c-banner__dismiss" data-action="${o.dismissAction}" aria-label="Dismiss" title="Dismiss">${icon('x')}</button>` : ''}</div>`;
  };

  /* ============================================================ agent card */
  var AGENT_ICON = { intake: 'file-search', discovery: 'compass', context: 'layers', requirements: 'list-check', data: 'database', architecture: 'systems', design: 'design', prototype: 'smartphone', planning: 'plan', plan: 'plan', test: 'flask', testing: 'flask', build: 'code', security: 'shield', release: 'rocket', ops: 'activity' };
  ui.agentCard = function (o) {
    o = o || {};
    var job = o.job || {};
    var status = o.status || job.status || 'idle';
    var key = o.agent || job.agent || '';
    var reg = AIAE.registry && AIAE.registry.agents && AIAE.registry.agents[key];
    var name = o.title || (reg && (reg.name || reg.label)) || agentName(key) || 'AIAE agent';
    var ic = o.icon || (reg && reg.icon) || AGENT_ICON[String(key).toLowerCase()] || 'bot';
    var steps = toArr(job.steps);
    var i = job.stepIndex || 0;
    var cur = steps[Math.min(i, Math.max(steps.length - 1, 0))];
    var pct = job.progress !== undefined && job.progress !== null ? pctOf(job.progress <= 1 ? job.progress * 100 : job.progress) : (steps.length ? Math.round(i / steps.length * 100) : 0);
    if (status === 'done') pct = 100;
    var pill = {
      running: ui.statusChip('running'), idle: ui.statusChip('queued', { label: 'Not started' }), queued: ui.statusChip('queued'),
      waiting: ui.statusChip({ label: 'Answer needed', tone: 'info' }), done: ui.statusChip('done'), failed: ui.statusChip('failed'), cancelled: ui.statusChip('cancelled')
    }[status] || ui.statusChip(status);
    var stepLine = '';
    if (status === 'running') stepLine = h`<div class="c-agent__step">${ui.spinner({ ai: true })}<span>${cur ? cur.label : 'Starting…'}</span>${steps.length ? h`<span class="u-subtle">· ${Math.min(i + 1, steps.length)} of ${steps.length}</span>` : ''}</div>`;
    else if (status === 'failed') stepLine = h`<div class="c-agent__step">${icon('alert-circle', { size: 14 })}<span>${job.error || "I couldn't finish this step. Nothing was changed."}</span></div>`;
    else if (status === 'waiting') stepLine = h`<div class="c-agent__step">${icon('help', { size: 14 })}<span>${o.waitingText || 'I need an answer from you to continue.'}</span></div>`;
    else if (status === 'done') stepLine = o.result ? h`<div class="c-agent__result">${icon('check-circle')}<span>${U.isSafe(o.result) || typeof o.result === 'string' ? o.result : (o.result.href ? h`<a href="${o.result.href}">${o.result.label}</a>` : o.result.label)}</span></div>` : '';
    else if (status === 'idle' || status === 'queued') stepLine = h`<div class="c-agent__step u-subtle">${steps.length ? U.plural(steps.length, 'step') + ' · starts when you begin' : 'Starts when you begin'}</div>`;
    else if (status === 'cancelled') stepLine = h`<div class="c-agent__step u-subtle">Stopped. Nothing from this run was applied.</div>`;
    var elapsed = job.startedAt ? (status === 'running' ? 'Started ' + U.relTime(job.startedAt) : (status === 'done' ? 'Finished ' + U.relTime(job.finishedAt || job.stepStartedAt || job.startedAt) : '')) : '';
    var footActions = [];
    if (status === 'running' && o.cancelAction) footActions.push(ui.button({ label: 'Stop', variant: 'tertiary', size: 'sm', icon: 'stop', action: o.cancelAction, data: merge({ job: o.jobKey }, o.data) }));
    if (status === 'failed' && o.retryAction) footActions.push(ui.button({ label: 'Try again', variant: 'secondary', size: 'sm', icon: 'refresh', action: o.retryAction, data: merge({ job: o.jobKey }, o.data) }));
    return h`<article${attrs({ class: cx('c-agent', o.className), 'data-status': status, 'data-tour': o.tour, 'aria-label': name + ' agent' })}>
      <div class="c-agent__head"><span class="c-agent__tile" aria-hidden="true">${icon(ic)}</span><div class="c-agent__titles"><span class="c-agent__name">${name}</span>${o.description ? h`<span class="c-agent__task">${o.description}</span>` : ''}</div>${pill}</div>
      ${status !== 'done' && status !== 'idle' && status !== 'cancelled' ? ui.progressBar(pct, { size: 4, tone: status === 'failed' ? 'danger' : 'ai', label: name + ' progress', autoTone: false }) : ''}
      ${stepLine}
      ${(elapsed || footActions.length) ? h`<div class="c-agent__foot"><span>${elapsed}</span><span class="c-btn-group">${footActions}</span></div>` : ''}
    </article>`;
  };

  /* ============================================================ question card */
  ui.questionCard = function (o) {
    o = o || {};
    var q = o.q || {};
    var idx = o.index || 1, total = o.total || 1;
    var qid = q.id || 'q' + idx;
    var name = 'qa-' + qid;
    var type = q.type || (q.conflict ? 'conflict' : (q.options && q.options.length ? 'choice' : 'text'));
    var multi = type === 'multi';
    var selected = toArr(o.selected !== undefined ? o.selected : q.selected);
    var dots = [];
    for (var i = 1; i <= Math.min(total, 14); i++) dots.push(h`<span data-s="${i < idx ? 'done' : i === idx ? 'current' : 'todo'}"></span>`);
    var whyOpen = o.expanded !== undefined ? o.expanded : true;
    var options = toArr(q.options).map(function (op) { return typeof op === 'string' ? { value: op, label: op } : op; });
    var choiceList = '';
    if (type !== 'text') {
      choiceList = h`<div class="c-choices" role="${multi ? 'group' : 'radiogroup'}" aria-labelledby="${qid}-text">${options.map(function (op) {
        return h`<label class="c-choice"><input type="${multi ? 'checkbox' : 'radio'}" name="${name}" value="${op.value}"${attrs({ checked: selected.indexOf(op.value) !== -1 })}><span class="c-choice__ui">${icon('check', { size: 14 })}<span>${op.label}</span>${op.hint ? h`<span class="c-choice__hint">${op.hint}</span>` : ''}</span></label>`;
      })}${q.allowOther === false ? '' : h`<label class="c-choice"><input type="${multi ? 'checkbox' : 'radio'}" name="${name}" value="__other"><span class="c-choice__ui">${icon('check', { size: 14 })}<span>${q.otherLabel || 'Other…'}</span></span></label>`}</div>`;
    }
    var other = q.allowOther === false || type === 'text' ? '' : h`<div class="c-question__other" hidden><label class="sr-only" for="${qid}-other">Your answer</label><input class="c-input" id="${qid}-other" name="${name}-other" type="text" placeholder="${q.placeholder || 'Type your answer'}"></div>`;
    var textArea = type === 'text' ? h`<div><label class="sr-only" for="${qid}-free">Your answer</label><textarea class="c-textarea" id="${qid}-free" name="${name}" rows="3" placeholder="${q.placeholder || 'Type your answer'}"></textarea></div>` : '';
    var conflict = type === 'conflict' && q.conflict ? h`<div class="c-conflict">${ui.citation(q.conflict.a || {}, { meta: q.conflict.a && q.conflict.a.meta })}${ui.citation(q.conflict.b || {}, { meta: q.conflict.b && q.conflict.b.meta })}</div>` : '';
    var has = selected.length > 0;
    var confirm = ui.button({ label: o.confirmLabel || 'Confirm answer', variant: 'primary', icon: 'check', action: o.answerAction, disabled: !has, disabledReason: 'Choose an answer first', data: { qid: qid, value: has ? selected.join('|') : null, confirm: '1', realAction: o.answerAction } });
    var left = [];
    if (o.skipAction) left.push(ui.button({ label: q.required === false ? 'Skip for now' : 'Skip for now', variant: 'tertiary', action: o.skipAction, data: { qid: qid } }));
    if (o.uploadAction) left.push(ui.button({ label: 'Upload a document instead', variant: 'tertiary', icon: 'upload', action: o.uploadAction, data: { qid: qid } }));
    return h`<section${attrs({ class: cx('c-question', o.className), 'data-question': qid, 'data-tour': o.tour, 'aria-labelledby': qid + '-text' })}>
      <div class="c-question__head"><span class="c-question__count">Question ${idx} of ${total}</span><span class="c-qdots" aria-hidden="true">${dots}</span>${q.topic ? ui.tag({ label: q.topic, icon: q.topicIcon }) : ''}${q.required === false ? ui.tag({ label: 'Optional', tone: 'outline' }) : ''}</div>
      ${q.why ? h`<details class="c-why"${attrs({ open: whyOpen })}><summary>${icon('info', { size: 14 })}<span>Why this matters</span>${icon('chevron-down', { size: 14, className: 'c-why__chev' })}</summary><p class="c-why__body">${q.why}</p></details>` : ''}
      <h3 class="c-question__text" id="${qid}-text">${q.text || q.question}</h3>
      ${q.cites ? h`<div class="c-question__cites">${toArr(q.cites).map(function (c) { return ui.sourceChip(c); })}</div>` : ''}
      ${conflict}${choiceList}${other}${textArea}
      <div class="c-question__foot"><div class="c-question__foot-left">${left}</div>${confirm}</div>
    </section>`;
  };
  function updateQuestion(card) {
    var btn = card.querySelector('[data-confirm]');
    if (!btn) return;
    var vals = [];
    var otherWrap = card.querySelector('.c-question__other');
    var otherChecked = false;
    Array.prototype.forEach.call(card.querySelectorAll('.c-choice input:checked'), function (inp) {
      if (inp.value === '__other') otherChecked = true; else vals.push(inp.value);
    });
    if (otherWrap) {
      otherWrap.hidden = !otherChecked;
      var ot = otherWrap.querySelector('input');
      if (otherChecked && ot && ot.value.trim()) vals.push(ot.value.trim());
    }
    var free = card.querySelector('textarea.c-textarea');
    if (free && free.value.trim()) vals.push(free.value.trim());
    var ok = vals.length > 0;
    var real = btn.getAttribute('data-real-action');
    if (ok) {
      btn.removeAttribute('aria-disabled'); btn.removeAttribute('title'); btn.removeAttribute('data-reason'); btn.removeAttribute('aria-describedby');
      if (real) btn.setAttribute('data-action', real);
      btn.setAttribute('data-value', vals.join('|'));
    } else {
      btn.setAttribute('aria-disabled', 'true'); btn.setAttribute('data-action', 'disabled-reason');
      btn.setAttribute('data-reason', 'Choose an answer first'); btn.setAttribute('title', 'Choose an answer first');
      btn.removeAttribute('data-value');
    }
  }
  ui.whatToCheck = function (items, o) {
    o = o || {};
    return h`<section${attrs({ class: cx('c-wtc', o.className), 'data-tour': o.tour, 'aria-label': o.title || 'What to check' })}><h3 class="c-wtc__title">${icon('list-check')}<span>${o.title || 'What to check'}</span></h3><ol class="c-wtc__list">${toArr(items).map(function (it) { return h`<li><span>${typeof it === 'object' && it.href ? h`<a href="${it.href}">${it.text || it.label}</a>` : (typeof it === 'object' ? (it.text || it.label) : it)}</span></li>`; })}</ol></section>`;
  };

  /* ============================================================ form controls */
  function fieldIds(o) { var id = o.id || (o.name ? 'f-' + String(o.name).replace(/[^a-z0-9_-]/gi, '-') + '-' + (hash(o.label || '') % 997) : uid('f')); return { id: id, help: id + '-help', err: id + '-err' }; }
  function labelHtml(o, ids, tag) {
    if (!o.label) return '';
    var opt = o.optional || (o.required === false && o.markOptional) ? h` <span class="c-label__opt">(optional)</span>` : '';
    if (tag === 'legend') return h`<legend class="${cx('c-label', o.hideLabel && 'sr-only')}">${o.label}${opt}</legend>`;
    return h`<label class="${cx('c-label', o.hideLabel && 'sr-only')}" for="${ids.id}">${o.label}${opt}</label>`;
  }
  function helpErr(o, ids) {
    return h`${o.help ? h`<span class="c-help" id="${ids.help}">${o.help}</span>` : ''}${o.warning ? h`<span class="c-field-warn">${icon('alert-triangle', { size: 14 })}<span>${o.warning}</span></span>` : ''}${o.error ? h`<span class="c-field-error" id="${ids.err}">${icon('alert-circle', { size: 14 })}<span>${o.error}</span></span>` : ''}`;
  }
  function describedBy(o, ids) { var a = []; if (o.help) a.push(ids.help); if (o.error) a.push(ids.err); return a.join(' ') || null; }
  function common(o, ids) {
    return merge({
      id: ids.id, name: o.name, required: !!o.required, disabled: !!o.disabled, readonly: !!o.readonly,
      'aria-invalid': o.error ? 'true' : null, 'aria-describedby': describedBy(o, ids), 'data-tour': o.tour,
      'data-bind': o.bind, 'data-type': o.bindType, autocomplete: o.autocomplete, 'data-action': o.action
    }, dataAttrs(o.data));
  }
  ui.input = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var a = merge(common(o, ids), { class: cx('c-input', o.size === 'lg' && 'c-input--lg', o.mono && 'c-input--mono'), type: o.type || 'text', value: o.value, placeholder: o.placeholder, min: o.min, max: o.max, step: o.step, maxlength: o.maxlength, inputmode: o.inputmode, lang: o.lang, pattern: o.pattern });
    var control = h`<input${attrs(a)}>`;
    if (o.icon || o.suffix) control = h`<span class="${cx('c-input-wrap', o.icon && 'c-input-wrap--icon', o.suffix && 'c-input-wrap--suffix')}">${o.icon ? icon(o.icon) : ''}${control}${o.suffix ? h`<span class="c-input-wrap__suffix">${o.suffix}</span>` : ''}</span>`;
    return h`<div class="${cx('c-field', o.className)}">${labelHtml(o, ids)}${control}${helpErr(o, ids)}</div>`;
  };
  ui.select = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var opts = toArr(o.options).map(function (op) { return typeof op === 'object' ? op : { value: op, label: op }; });
    var a = merge(common(o, ids), { class: cx('c-select', o.size === 'lg' && 'c-select--lg') });
    return h`<div class="${cx('c-field', o.className)}">${labelHtml(o, ids)}<select${attrs(a)}>${o.placeholder ? h`<option value="" disabled${attrs({ selected: o.value === undefined || o.value === null || o.value === '' })}>${o.placeholder}</option>` : ''}${opts.map(function (op) { return h`<option value="${op.value}"${attrs({ selected: String(op.value) === String(o.value), disabled: !!op.disabled })}>${op.label}</option>`; })}</select>${helpErr(o, ids)}</div>`;
  };
  ui.textarea = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var a = merge(common(o, ids), { class: 'c-textarea', rows: o.rows || 3, placeholder: o.placeholder, maxlength: o.maxlength, lang: o.lang });
    return h`<div class="${cx('c-field', o.className)}">${labelHtml(o, ids)}<textarea${attrs(a)}>${o.value || ''}</textarea>${helpErr(o, ids)}</div>`;
  };
  ui.toggle = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var a = merge(common(o, ids), { type: 'checkbox', role: 'switch', checked: !!o.checked, value: o.value });
    return h`<label class="${cx('c-switch', o.disabled && 'is-disabled', o.className)}" title="${o.disabled && o.disabledReason ? o.disabledReason : ''}"><input${attrs(a)}><span class="c-switch__text"><span>${o.label}</span>${o.help ? h`<span class="c-check__help" id="${ids.help}">${o.help}</span>` : ''}</span></label>`;
  };
  ui.checkbox = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var a = merge(common(o, ids), { type: 'checkbox', class: 'c-checkbox', checked: !!o.checked, value: o.value, 'data-indeterminate': o.indeterminate ? true : null });
    return h`<label class="${cx('c-check', o.disabled && 'is-disabled', o.className)}"${attrs({ title: o.disabled && o.disabledReason ? o.disabledReason : null })}><input${attrs(a)}><span class="c-check__text"><span>${o.label}</span>${o.help ? h`<span class="c-check__help" id="${ids.help}">${o.help}</span>` : ''}${o.error ? h`<span class="c-field-error" id="${ids.err}">${icon('alert-circle', { size: 14 })}<span>${o.error}</span></span>` : ''}</span></label>`;
  };
  ui.radioGroup = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var opts = toArr(o.options).map(function (op) { return typeof op === 'object' ? op : { value: op, label: op }; });
    return h`<fieldset${attrs({ class: cx('c-field', o.className), 'data-tour': o.tour, 'aria-describedby': describedBy(o, ids) })}>${labelHtml(o, ids, 'legend')}<div class="${cx('c-radio-group', o.inline && 'c-radio-group--inline')}">${opts.map(function (op, i) {
      return h`<label class="${cx('c-check', (o.disabled || op.disabled) && 'is-disabled')}"><input type="radio" class="c-radio" name="${o.name}" value="${op.value}"${attrs(merge({ id: ids.id + '-' + i, checked: String(op.value) === String(o.value), disabled: !!(o.disabled || op.disabled), required: !!o.required, 'aria-invalid': o.error ? 'true' : null, 'data-action': o.action, 'data-bind': o.bind }, dataAttrs(o.data)))}><span class="c-check__text"><span>${op.label}</span>${op.help ? h`<span class="c-check__help">${op.help}</span>` : ''}</span></label>`;
    })}</div>${helpErr(o, ids)}</fieldset>`;
  };
  ui.chipSelect = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var value = toArr(o.value);
    var multi = o.multiple !== false;
    var opts = toArr(o.options).map(function (op) { return typeof op === 'object' ? op : { value: op, label: op }; });
    return h`<fieldset${attrs({ class: cx('c-field', o.className), 'data-tour': o.tour, 'aria-describedby': describedBy(o, ids) })}>${labelHtml(o, ids, 'legend')}<div class="c-chipselect">${opts.map(function (op) {
      var future = op.tier === 'future';
      var dis = !!(o.disabled || op.disabled || future);
      var reason = op.reason || op.disabledReason || (future ? (op.label + ' is planned for later. Not available in this version.') : null);
      return h`<label class="c-chipopt"${attrs({ title: dis ? reason : op.title })}><input type="${multi ? 'checkbox' : 'radio'}" name="${o.name}" value="${op.value}"${attrs(merge({ checked: value.indexOf(op.value) !== -1 && !future, disabled: dis, 'data-action': o.action, 'data-bind': o.bind }, dataAttrs(o.data)))}><span class="c-chipopt__ui">${icon('check', { size: 14, className: 'c-chipopt__check' })}${op.icon ? icon(op.icon, { size: 14 }) : ''}<span>${op.label}</span>${future ? h`<span class="c-chipopt__future">· Future</span>` : ''}</span></label>`;
    })}</div>${helpErr(o, ids)}</fieldset>`;
  };
  ui.timeRange = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var tz = o.tz || (o.market ? U.tzLabel(o.market) : 'JST');
    var base = o.name || 'time';
    return h`<fieldset${attrs({ class: cx('c-field', o.className), 'data-tour': o.tour, 'aria-describedby': describedBy(o, ids) })}>${labelHtml(o, ids, 'legend')}<div class="c-timerange"><label class="sr-only" for="${ids.id}-from">From</label><input class="c-input" type="text" inputmode="numeric" pattern="[0-2][0-9]:[0-5][0-9]" maxlength="5" placeholder="HH:MM" id="${ids.id}-from" name="${base}From" value="${o.from || ''}"${attrs({ disabled: !!o.disabled, 'data-bind': o.bindFrom })}><span class="c-timerange__sep">to</span><label class="sr-only" for="${ids.id}-to">To</label><input class="c-input" type="text" inputmode="numeric" pattern="[0-2][0-9]:[0-5][0-9]" maxlength="5" placeholder="HH:MM" id="${ids.id}-to" name="${base}To" value="${o.to || ''}"${attrs({ disabled: !!o.disabled, 'data-bind': o.bindTo })}><span class="c-timerange__tz">${tz}</span>${o.status === 'proposed' ? ui.tag({ label: 'Proposed', tone: 'warning' }) : (o.status === 'confirmed' ? ui.tag({ label: 'Confirmed', tone: 'success', icon: 'check' }) : '')}</div>${helpErr(o, ids)}</fieldset>`;
  };
  ui.numberStepper = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var v = o.value !== undefined ? Number(o.value) : (o.min || 0);
    var warn = o.warnAbove !== undefined && v > o.warnAbove ? (o.policyNote || 'Above the recommended limit of ' + o.warnAbove) : null;
    var a = merge(common(o, ids), { class: 'c-numstep__input', type: 'number', value: v, min: o.min, max: o.max, step: o.step || 1, inputmode: 'numeric', 'data-warn-above': o.warnAbove, 'data-policy-note': o.policyNote });
    var atMin = o.min !== undefined && v <= o.min, atMax = o.max !== undefined && v >= o.max;
    return h`<div class="${cx('c-field', o.className)}">${labelHtml(o, ids)}<div class="c-numstep-row"><span class="c-numstep"><button type="button" class="c-numstep__btn" data-action="stepper-dec" aria-label="Decrease ${o.label || ''}"${attrs({ 'aria-disabled': atMin ? 'true' : null })}>${icon('minus')}</button><input${attrs(a)}><button type="button" class="c-numstep__btn" data-action="stepper-inc" aria-label="Increase ${o.label || ''}"${attrs({ 'aria-disabled': atMax ? 'true' : null })}>${icon('plus')}</button></span>${o.unit ? h`<span class="c-numstep__unit">${o.unit}</span>` : ''}</div><span class="c-field-warn" data-numstep-warn${attrs({ hidden: !warn })}>${icon('alert-triangle', { size: 14 })}<span>${warn || ''}</span></span>${helpErr(merge(o, { warning: null }), ids)}</div>`;
  };
  function stepNum(el, dir) {
    var wrap = el.closest('.c-field') || el.parentNode;
    var inp = wrap.querySelector('.c-numstep__input');
    if (!inp || inp.disabled) return;
    var step = Number(inp.step) || 1;
    var min = inp.min === '' ? -Infinity : Number(inp.min);
    var max = inp.max === '' ? Infinity : Number(inp.max);
    var v = U.clamp((Number(inp.value) || 0) + dir * step, min, max);
    inp.value = v;
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    inp.dispatchEvent(new Event('change', { bubbles: true }));
    syncNum(inp);
  }
  function syncNum(inp) {
    var wrap = inp.closest('.c-field');
    if (!wrap) return;
    var v = Number(inp.value) || 0;
    var dec = wrap.querySelector('[data-action="stepper-dec"]'), inc = wrap.querySelector('[data-action="stepper-inc"]');
    if (dec) { if (inp.min !== '' && v <= Number(inp.min)) dec.setAttribute('aria-disabled', 'true'); else dec.removeAttribute('aria-disabled'); }
    if (inc) { if (inp.max !== '' && v >= Number(inp.max)) inc.setAttribute('aria-disabled', 'true'); else inc.removeAttribute('aria-disabled'); }
    var warnEl = wrap.querySelector('[data-numstep-warn]');
    var above = inp.getAttribute('data-warn-above');
    if (warnEl && above !== null) {
      var over = v > Number(above);
      warnEl.hidden = !over;
      var span = warnEl.querySelector('span');
      if (span) span.textContent = over ? (inp.getAttribute('data-policy-note') || 'Above the recommended limit of ' + above) : '';
    }
  }
  actions['stepper-inc'] = function (ctx, el) { if (el.getAttribute('aria-disabled') !== 'true') stepNum(el, 1); };
  actions['stepper-dec'] = function (ctx, el) { if (el.getAttribute('aria-disabled') !== 'true') stepNum(el, -1); };

  ui.dropzone = function (o) {
    o = o || {};
    var id = o.id || uid('dz');
    var title = o.label || 'Drop files here';
    return h`<div${attrs({ class: cx('c-dropzone', o.compact && 'c-dropzone--compact', o.className), 'data-dropzone': id, 'data-tour': o.tour })}>
      <input type="file" id="${id}-input"${attrs({ accept: o.accept, multiple: o.multiple !== false })} aria-describedby="${id}-help">
      <span class="c-dropzone__icon" aria-hidden="true">${icon('upload', { size: 20 })}</span>
      <span class="c-dropzone__text"><span class="c-dropzone__title">${title} or <label class="c-dropzone__choose" for="${id}-input">choose files</label></span>
      <span class="c-dropzone__help" id="${id}-help">${o.help || 'PDF, Word, Excel, CSV or text · sample data only'}</span></span>
      <button type="button" hidden data-dropzone-fire${attrs(merge({ 'data-action': o.action, 'data-dropzone': id }, dataAttrs(o.data)))}>Add files</button>
    </div>`;
  };
  function fireDrop(zone, files) {
    var btn = zone.querySelector('[data-dropzone-fire]');
    var meta = Array.prototype.map.call(files || [], function (f) { return { name: f.name, size: f.size, type: f.type }; });
    if (!meta.length) return;
    if (btn && btn.getAttribute('data-action')) { btn.setAttribute('data-files', JSON.stringify(meta)); btn.click(); }
    if (AIAE.bus) AIAE.bus.emit('dropzone:files', { id: zone.getAttribute('data-dropzone'), files: meta });
    if (AIAE.a11y) AIAE.a11y.announce(U.plural(meta.length, 'file') + ' added');
  }

  var FILE_ICON = { pdf: 'file-pdf', doc: 'file-text', docx: 'file-text', txt: 'file-text', md: 'file-text', xls: 'file-sheet', xlsx: 'file-sheet', csv: 'file-sheet', png: 'file-image', jpg: 'file-image', jpeg: 'file-image', json: 'file-code', sql: 'file-code', vtt: 'file-text', pptx: 'file' };
  function fmtBytes(b) { if (!b && b !== 0) return ''; if (b < 1024) return b + ' B'; if (b < 1048576) return Math.round(b / 1024) + ' KB'; return (b / 1048576).toFixed(1) + ' MB'; }
  ui.fmtBytes = fmtBytes;
  ui.fileIcon = function (name) { var ext = String(name || '').split('.').pop().toLowerCase(); return FILE_ICON[ext] || 'file'; };
  ui.fileRow = function (o) {
    o = o || {};
    var f = o.file || {};
    var status = o.status || f.status || 'ready';
    var name = f.name || f.label || 'Untitled';
    var dot = name.lastIndexOf('.');
    var base = dot > 0 ? name.slice(0, dot) : name, ext = dot > 0 ? name.slice(dot) : '';
    var meta = f.meta || [ext ? ext.slice(1).toUpperCase() : '', fmtBytes(f.bytes || f.size), f.category].filter(Boolean).join(' · ');
    var st;
    switch (status) {
      case 'missing': st = h`${f.required ? ui.reqBadge(f.required === true ? 'required' : f.required) : ''}`; break;
      case 'uploading': st = h`${ui.progressBar(f.progress || 0, { size: 4, label: 'Uploading ' + name, autoTone: false })}<span class="u-tabular">${pctOf(f.progress || 0)}%</span>`; break;
      case 'checking': st = h`${ui.spinner({ ai: true })}<span>${f.detail || 'Reading…'}</span>`; break;
      case 'ready': st = h`${icon('check-circle', { size: 14 })}<span>${f.detail || (f.facts !== undefined ? U.plural(f.facts, 'fact') + ' found' : 'Ready')}</span>`; break;
      case 'unreadable': st = h`${icon('alert-circle', { size: 14 })}<span>${f.detail || "Couldn't read"}</span>`; break;
      case 'described': st = h`<span>Described in words</span>`; break;
      case 'skipped': st = h`<span>Skipped</span>`; break;
      default: st = ui.statusChip(status);
    }
    var tileIcon = status === 'missing' ? (f.icon || 'file') : ui.fileIcon(name);
    return h`<div${attrs({ class: cx('c-file', o.className), 'data-status': status, 'data-ai': f.ai ? 'true' : null, 'data-tour': o.tour, 'data-key': f.id })}>
      <span class="c-file__tile" aria-hidden="true">${icon(tileIcon)}</span>
      <div class="c-file__main"><span class="c-file__titlerow"><span class="c-file__name" title="${name}"><span class="c-file__base">${status === 'missing' ? (f.label || base) : base}</span>${status === 'missing' ? '' : h`<span class="c-file__ext">${ext}</span>`}</span></span>${meta || f.description ? h`<span class="c-file__meta">${status === 'missing' ? (f.description || meta) : meta}</span>` : ''}</div>
      <span class="c-file__status"><span class="sr-only">Status: </span>${st}</span>
      <span class="c-file__actions">${renderActions(o.actions)}</span>
    </div>`;
  };
  ui.peoplePicker = function (o) {
    o = o || {};
    var ids = fieldIds(o);
    var people = toArr(o.people).map(getPerson).filter(Boolean);
    if (!people.length && AIAE.registry && AIAE.registry.people) people = Object.keys(AIAE.registry.people).map(function (k) { return AIAE.registry.people[k]; });
    var cur = getPerson(o.value) || people[0] || { name: 'Choose a person' };
    var label = o.label || (o.role ? ui.roleLabel(o.role) : 'Person');
    return h`<div class="${cx('c-field', o.className)}"${attrs({ 'data-tour': o.tour })}><label class="c-label" for="${ids.id}">${label}${o.optional ? h` <span class="c-label__opt">(optional)</span>` : ''}</label><span class="c-picker">${ui.avatar(cur, { size: 24, decorative: true })}<select${attrs(merge(common(o, ids), { class: 'c-select', 'data-picker': true }))}>${people.map(function (p) { return h`<option value="${p.id}" data-initials="${p.initials || initials(p.name)}" data-tint="${p.tint !== undefined ? p.tint : (p.tone !== undefined ? (Number(p.tone) + 4) % 5 : hash(p.id || p.name) % 5)}"${attrs({ selected: p.id === cur.id })}>${p.name}</option>`; })}</select></span>${helpErr(o, ids)}</div>`;
  };

  /* ============================================================ overlays: modal / confirm / sheet */
  var stack = [];
  function topOverlay() { return stack[stack.length - 1] || null; }
  function initialFocus(d, opts) {
    var t = d.querySelector('[autofocus]') || d.querySelector('[data-initial-focus]');
    if (!t) t = d.querySelector('.c-overlay__body :is(input:not([type="hidden"]):not([disabled]), textarea, select)');
    if (!t && opts.tone === 'danger') t = d.querySelector('[data-value="secondary"]');
    if (!t) t = d.querySelector('.c-overlay__foot [data-value="primary"]') || d.querySelector('.c-overlay__close');
    return t;
  }
  function openDialog(kind, opts) {
    opts = opts || {};
    var resolveFn;
    var promise = new Promise(function (res) { resolveFn = res; });
    var d = document.createElement('dialog');
    var titleId = uid('dlg'), descId = opts.description ? titleId + '-d' : null;
    var w = opts.width || (kind === 'sheet' ? 760 : null);
    var size = opts.size || 'md';
    d.className = kind === 'sheet'
      ? cx('c-sheet', w >= 600 && 'c-sheet--lg', opts.side === 'left' && 'c-sheet--left', opts.className)
      : cx('c-modal', size !== 'md' && 'c-modal--' + size, opts.plain && 'c-modal--plain', opts.className);
    if (Number(w) > 0) d.style.setProperty('--overlay-width', Number(w) + 'px');
    d.setAttribute('aria-labelledby', titleId);
    if (descId) d.setAttribute('aria-describedby', descId);
    if (opts.tour) d.setAttribute('data-tour', opts.tour);
    var formTag = opts.form === false ? 'div' : 'form';
    var dismissible = opts.dismissible !== false;
    var maximizable = opts.maximizable !== false;
    var prim = opts.primary ? (typeof opts.primary === 'string' ? { label: opts.primary } : opts.primary) : null;
    var sec = opts.secondary ? (typeof opts.secondary === 'string' ? { label: opts.secondary } : opts.secondary) : null;
    var foot = (prim || sec || opts.footer) ? h`<div class="c-overlay__foot">${opts.footNote ? h`<span class="c-overlay__foot-note">${opts.footNote}</span>` : ''}${opts.footer || ''}${sec ? ui.button({ label: sec.label, variant: sec.variant || 'secondary', icon: sec.icon, action: 'overlay-resolve', data: { value: 'secondary' } }) : ''}${prim ? h`<button type="submit"${attrs({ class: cx('c-btn', 'c-btn--' + (prim.variant || (opts.tone === 'danger' ? 'danger' : 'primary'))), 'data-value': 'primary' })}>${prim.icon ? icon(prim.icon) : ''}<span class="c-btn__label">${prim.label}</span></button>` : ''}</div>` : '';
    d.innerHTML = String(h`<div class="c-overlay__head">${opts.icon ? h`<span class="c-overlay__icon" data-tone="${opts.tone || 'info'}" aria-hidden="true">${icon(opts.icon)}</span>` : ''}<div class="c-overlay__headtext"><h2 class="c-overlay__title" id="${titleId}">${opts.title || ''}</h2>${opts.description ? h`<p class="c-overlay__desc" id="${descId}">${opts.description}</p>` : ''}</div><div class="c-overlay__controls">${maximizable ? h`<button type="button" class="c-btn c-btn--tertiary c-btn--icon" data-action="overlay-maximize" data-handled="true" aria-label="Maximize" aria-pressed="false" title="Maximize">${icon('maximize', { size: 18 })}</button>` : ''}${dismissible ? h`<button type="button" class="c-btn c-btn--tertiary c-btn--icon c-overlay__close" data-action="close-overlay" aria-label="Close" title="Close (Esc)">${icon('x', { size: 20 })}</button>` : ''}</div></div>${raw('<'+formTag+' class="c-overlay__form"'+(opts.form===false?'':' method="dialog" novalidate')+'>')}<div class="c-overlay__body">${opts.body || ''}</div>${foot}${raw('</'+formTag+'>')}`);
    var form = d.querySelector('.c-overlay__form');
    var entry = { el: d, kind: kind, opts: opts, closed: false, restore: AIAE.a11y ? AIAE.a11y.rememberFocus() : document.activeElement };
    function finish(value) {
      if (entry.closed) return;
      entry.closed = true;
      stack = stack.filter(function (x) { return x !== entry; });
      if (entry.release) entry.release();
      d.classList.remove('is-open');
      var delay = REDUCED.matches ? 0 : 200;
      setTimeout(function () {
        try { if (d.open) d.close(); } catch (e) { /* ignore */ }
        d.remove();
        if (AIAE.a11y) AIAE.a11y.restoreFocus(entry.restore);
      }, delay);
      resolveFn(value);
    }
    entry.close = finish;
    function tryResolve(value) {
      var data = opts.form === false ? {} : formData(form);
      ui.modal.lastData = data;
      var cb = value === 'primary' ? opts.onPrimary : (value === 'secondary' ? opts.onSecondary : null);
      if (typeof cb === 'function') {
        var r;
        try { r = cb(data, d); } catch (e) { console.error(e); r = false; }
        if (r && typeof r.then === 'function') { r.then(function (ok) { if (ok !== false) finish(opts.resolveData ? data : value); }); return; }
        if (r === false) return;
      }
      finish(opts.resolveData && value === 'primary' ? data : value);
    }
    if (opts.form !== false) form.addEventListener('submit', function (ev) { ev.preventDefault(); ev.stopPropagation(); tryResolve('primary'); });
    d.addEventListener('click', function (ev) {
      var t = ev.target.closest('[data-action]');
      if (t && d.contains(t)) {
        var act = t.getAttribute('data-action');
        if (act === 'overlay-maximize') {
          ev.stopPropagation();
          var expanded = d.classList.toggle('is-maximized'), label = expanded ? 'Restore' : 'Maximize';
          t.setAttribute('aria-label', label); t.setAttribute('title', label); t.setAttribute('aria-pressed', String(expanded));
          t.innerHTML = String(icon(expanded ? 'minimize' : 'maximize', { size: 18 }));
          return;
        }
        if (act === 'close-overlay') { ev.stopPropagation(); finish(null); return; }
        if (act === 'overlay-resolve') { ev.stopPropagation(); tryResolve(t.getAttribute('data-value') || 'secondary'); return; }
      }
      if (ev.target === d && entry.downOnBackdrop && dismissible) finish(null);
    });
    d.addEventListener('mousedown', function (ev) { entry.downOnBackdrop = ev.target === d; });
    d.addEventListener('cancel', function (ev) { ev.preventDefault(); if (dismissible && !ui.__popoverOpen()) finish(null); });
    overlayRoot().appendChild(d);
    try { d.showModal(); } catch (e) { d.setAttribute('open', ''); }
    stack.push(entry);
    if (AIAE.a11y) AIAE.a11y.prepareScrollRegions(d);
    if (AIAE.a11y) entry.release = AIAE.a11y.trapFocus(d, { initial: initialFocus(d, opts) });
    requestAnimationFrame(function () { requestAnimationFrame(function () { d.classList.add('is-open'); }); });
    if (typeof opts.onOpen === 'function') { try { opts.onOpen(d); } catch (e) { console.error(e); } }
    promise.el = d;
    promise.close = finish;
    return promise;
  }
  ui.modal = {
    lastData: {},
    open: function (opts) { return openDialog('modal', opts); },
    close: function (value) { var t = topOverlay(); if (t) t.close(value === undefined ? null : value); }
  };
  ui.confirm = function (o) {
    o = o || {};
    var impact = toArr(o.impact);
    var body = h`${o.body ? (U.isSafe(o.body) ? o.body : h`<p>${o.body}</p>`) : ''}${impact.length ? h`<div class="c-impact"><span class="c-impact__title">${icon('alert-triangle')}${o.impactTitle || 'What this changes'}</span><ul class="c-impact__list">${impact.map(function (it) { return h`<li>${icon('corner-down-right', { size: 14 })}<span>${typeof it === 'object' && !U.isSafe(it) ? it.label : it}</span></li>`; })}</ul></div>` : ''}`;
    return openDialog('modal', {
      title: o.title || 'Are you sure?', body: body, size: o.size || 'sm', tone: o.tone, maximizable: false, icon: o.icon || (o.tone === 'danger' ? 'alert-triangle' : null),
      primary: { label: o.confirmLabel || 'Continue', variant: o.tone === 'danger' ? 'danger' : 'primary', icon: o.confirmIcon },
      secondary: { label: o.cancelLabel || 'Cancel' }, footNote: o.footNote, onPrimary: o.onConfirm, plain: o.plain
    }).then(function (v) { return v === 'primary'; });
  };
  ui.sheet = {
    open: function (opts) { opts = opts || {}; return openDialog('sheet', opts); },
    close: function (value) {
      for (var i = stack.length - 1; i >= 0; i--) if (stack[i].kind === 'sheet') { stack[i].close(value === undefined ? null : value); return; }
    }
  };
  ui.closeOverlay = function (value) { if (currentPop) { currentPop.close(); return; } var t = topOverlay(); if (t) t.close(value === undefined ? null : value); };
  actions['close-overlay'] = function (ctx, el) {
    var d = el && el.closest && el.closest('dialog');
    var e = stack.filter(function (x) { return x.el === d; })[0];
    if (e) e.close(null); else ui.closeOverlay();
  };
  actions['overlay-resolve'] = function (ctx, el) {
    var d = el && el.closest && el.closest('dialog');
    var e = stack.filter(function (x) { return x.el === d; })[0] || topOverlay();
    if (e) e.close(el.getAttribute('data-value') || 'secondary');
  };

  /* ============================================================ toast */
  var TOAST_ICON = { success: 'check-circle', info: 'info', warning: 'alert-triangle', error: 'alert-circle', danger: 'alert-circle', ai: 'sparkles' };
  var toastStack = null;
  function getToastStack() {
    if (toastStack && toastStack.isConnected) return toastStack;
    toastStack = document.createElement('div');
    toastStack.className = 'c-toast-stack';
    toastStack.setAttribute('aria-label', 'Notifications');
    toastStack.addEventListener('click', function (ev) {
      var t = ev.target.closest('[data-action="toast-dismiss"]');
      if (t) { ev.stopPropagation(); dismissToast(t.closest('.c-toast')); }
    });
    (document.body).appendChild(toastStack);
    return toastStack;
  }
  function dismissToast(el) {
    if (!el || el.__leaving) return;
    el.__leaving = true;
    clearTimeout(el.__timer);
    el.classList.add('is-leaving');
    setTimeout(function () { el.remove(); }, REDUCED.matches ? 0 : 200);
  }
  ui.toast = function (o) {
    o = typeof o === 'string' ? { text: o } : (o || {});
    var tone = o.tone || 'info';
    var st = getToastStack();
    st.classList.toggle('has-decision', !!document.querySelector('.c-gatebar:not(.c-gatebar--static)'));
    var el = document.createElement('div');
    el.className = 'c-toast';
    el.setAttribute('data-tone', tone);
    var act = o.action;
    var actHtml = '';
    if (act) {
      if (act.href) actHtml = h`<a class="c-link-btn c-toast__action" href="${act.href}">${act.label}</a>`;
      else actHtml = h`<button type="button" class="c-link-btn c-toast__action"${attrs(merge({ 'data-action': act.action || 'toast-dismiss' }, dataAttrs(act.data)))}>${act.label}</button>`;
    }
    el.innerHTML = String(h`<span class="c-toast__icon" aria-hidden="true">${icon(TOAST_ICON[tone] || 'info', { size: 20 })}</span><div class="c-toast__body">${o.title ? h`<span class="c-toast__title">${o.title}</span>` : ''}${o.text ? h`<span class="c-toast__text">${o.text}</span>` : ''}${actHtml}</div><button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm c-toast__close" data-action="toast-dismiss" aria-label="Dismiss notification" title="Dismiss">${icon('x')}</button>`);
    if (act && typeof act.onClick === 'function') {
      var ab = el.querySelector('.c-toast__action');
      if (ab) ab.addEventListener('click', function (ev) { ev.stopPropagation(); act.onClick(ev); dismissToast(el); });
    } else if (act && act.action) {
      var ab2 = el.querySelector('.c-toast__action');
      if (ab2) ab2.addEventListener('click', function () { setTimeout(function () { dismissToast(el); }, 0); });
    }
    st.appendChild(el);
    var all = st.querySelectorAll('.c-toast:not(.is-leaving)');
    if (all.length > 3) dismissToast(all[0]);
    var persist = tone === 'error' || tone === 'danger' || o.persist;
    var ms = o.duration || 5000;
    function arm() { if (!persist) { clearTimeout(el.__timer); el.__timer = setTimeout(function () { dismissToast(el); }, ms); } }
    el.addEventListener('mouseenter', function () { clearTimeout(el.__timer); });
    el.addEventListener('focusin', function () { clearTimeout(el.__timer); });
    el.addEventListener('mouseleave', arm);
    el.addEventListener('focusout', function (ev) { if (!el.contains(ev.relatedTarget)) arm(); });
    arm();
    if (AIAE.a11y) AIAE.a11y.announce([o.title, o.text].filter(Boolean).join('. '), persist ? 'assertive' : 'polite');
    return { el: el, dismiss: function () { dismissToast(el); } };
  };
  actions['toast-dismiss'] = function (ctx, el) { dismissToast(el && el.closest && el.closest('.c-toast')); };

  /* ============================================================ popover */
  var currentPop = null;
  ui.__popoverOpen = function () { return !!currentPop; };
  function placeFloating(el, anchor, placement) {
    var r = anchor.getBoundingClientRect();
    var pw = el.offsetWidth, ph = el.offsetHeight;
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var gap = 6;
    var top = r.bottom + gap;
    var left = placement && placement.indexOf('end') !== -1 ? r.right - pw : r.left;
    var wantTop = placement && placement.indexOf('top') === 0;
    if (wantTop || top + ph > vh - 8) { var up = r.top - ph - gap; if (up >= 8 || wantTop) top = Math.max(8, up); }
    left = Math.max(8, Math.min(left, vw - pw - 8));
    top = Math.max(8, Math.min(top, vh - ph - 8));
    el.style.setProperty('--y', Math.round(top) + 'px');
    el.style.setProperty('--x', Math.round(left) + 'px');
  }
  ui.popover = function (anchor, content, o) {
    o = o || {};
    if (!anchor) return null;
    if (currentPop && currentPop.anchor === anchor) { currentPop.close(); return null; }
    if (currentPop) currentPop.close(true);
    var el = document.createElement('div');
    el.className = cx('c-popover', o.pad !== false && 'c-popover--pad', o.className);
    el.setAttribute('role', o.role || 'dialog');
    if (o.label) el.setAttribute('aria-label', o.label);
    el.tabIndex = -1;
    el.appendChild(toNode(content));
    var host = (anchor.closest && anchor.closest('dialog[open]')) || overlayRoot();
    host.appendChild(el);
    placeFloating(el, anchor, o.placement);
    var hadExpanded = anchor.hasAttribute('aria-expanded');
    anchor.setAttribute('aria-expanded', 'true');
    var pop = { el: el, anchor: anchor, close: close };
    function onDown(ev) { if (!el.contains(ev.target) && !anchor.contains(ev.target)) close(true); }
    function onKey(ev) { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); close(); } }
    function onMove() { if (anchor.isConnected) placeFloating(el, anchor, o.placement); else close(true); }
    function close(noFocus) {
      if (pop.closed) return;
      pop.closed = true;
      document.removeEventListener('mousedown', onDown, true);
      document.removeEventListener('keydown', onKey, true);
      window.removeEventListener('resize', onMove);
      window.removeEventListener('scroll', onMove, true);
      if (hadExpanded) anchor.setAttribute('aria-expanded', 'false'); else anchor.removeAttribute('aria-expanded');
      el.remove();
      if (currentPop === pop) currentPop = null;
      if (!noFocus && AIAE.a11y) AIAE.a11y.restoreFocus(anchor);
      if (typeof o.onClose === 'function') o.onClose();
    }
    el.addEventListener('click', function (ev) {
      var t = ev.target.closest('[data-action], a[href]');
      if (!t) return;
      if (t.getAttribute('data-action') === 'close-overlay') { ev.stopPropagation(); close(); return; }
      setTimeout(function () { close(true); }, 0);
    });
    setTimeout(function () {
      document.addEventListener('mousedown', onDown, true);
      document.addEventListener('keydown', onKey, true);
      window.addEventListener('resize', onMove);
      window.addEventListener('scroll', onMove, true);
    }, 0);
    currentPop = pop;
    if (o.focus !== false) {
      setTimeout(function () {
        if (pop.closed) return;
        var f = AIAE.a11y ? AIAE.a11y.focusables(el)[0] : null;
        try { (f && o.focusFirst ? f : el).focus({ preventScroll: true }); } catch (e) { el.focus(); }
      }, 0);
    }
    return pop;
  };
  ui.closePopover = function () { if (currentPop) currentPop.close(); };
  ui.menu = function (items, o) {
    o = o || {};
    return h`<div class="c-menu" role="menu"${attrs({ 'aria-label': o.label })}>${toArr(items).map(function (it) {
      if (it === '-' || it.separator) return raw('<div class="c-menu__sep" role="separator"></div>');
      if (it.heading) return h`<div class="c-menu__label">${it.heading}</div>`;
      var a = merge({ class: cx('c-menu__item', it.active && 'is-active'), role: 'menuitem', tabindex: '-1' }, dataAttrs(it.data));
      var inner = h`${it.icon ? icon(it.icon) : ''}<span>${it.label}</span>${it.meta ? h`<span class="c-menu__meta">${it.meta}</span>` : ''}${it.active ? icon('check') : ''}`;
      if (it.disabled) return h`<span${attrs(merge(a, { 'aria-disabled': 'true', title: it.disabledReason }))}>${inner}</span>`;
      if (it.href) return h`<a${attrs(merge(a, { href: it.href }))}>${inner}</a>`;
      return h`<button type="button"${attrs(merge(a, { 'data-action': it.action }))}>${inner}</button>`;
    })}</div>`;
  };
  actions['disabled-reason'] = function (ctx, el) {
    var reason = el.getAttribute('data-reason') || el.getAttribute('title') || 'Not available right now';
    ui.popover(el, h`<div class="c-popover__title">${el.getAttribute('aria-busy') === 'true' ? 'Working on it' : 'Not available yet'}</div><p>${reason}</p>`, { label: 'Why this is unavailable', placement: 'top' });
  };
  actions['open-cite'] = function (ctx, el) {
    var w = AIAE.widgets && AIAE.widgets.docViewer;
    var docId = el.getAttribute('data-doc');
    if (w && docId) w.open(docId, { section: el.getAttribute('data-section'), cite: { quote: el.getAttribute('data-quote') } });
  };

  /* ============================================================ coach marks */
  function coachSeen(key) {
    var ctx = getCtx();
    var st = (AIAE.store && typeof AIAE.store.get === 'function' && AIAE.store.get()) || ctx.state || {};
    var session = st.session || ctx.session || {};
    var c = session.firstRun && session.firstRun.coach;
    var v = c ? c[key] : undefined;
    if (v) return true;                         /* core marks seen keys truthy (returning=1 sets every key to true) */
    try { var ls = JSON.parse(localStorage.getItem('aiae.v2.coachSeen') || '{}'); return !!ls[key]; } catch (e) { return false; }
  }
  function coachMarkSeen(key) {
    var ctx = getCtx();
    var store = (ctx && ctx.store) || AIAE.store;
    var done = false;
    if (store && typeof store.commit === 'function') {
      try {
        store.commit('Coach seen', function (s) {
          if (!s || !s.session) return;
          s.session.firstRun = s.session.firstRun || {};
          s.session.firstRun.coach = s.session.firstRun.coach || {};
          s.session.firstRun.coach[key] = 'seen';
        });
        done = true;
      } catch (e) { done = false; }
    }
    try { var ls = JSON.parse(localStorage.getItem('aiae.v2.coachSeen') || '{}'); ls[key] = 1; localStorage.setItem('aiae.v2.coachSeen', JSON.stringify(ls)); } catch (e) { /* storage blocked */ }
    return done;
  }
  function resolveTarget(t) {
    if (!t) return null;
    if (t.nodeType) return t;
    var sel = /^[a-z0-9-]+$/i.test(t) ? '[data-tour="' + t + '"]' : t;
    try { return document.querySelector(sel); } catch (e) { return null; }
  }
  var coachState = null;
  ui.coach = {
    isSeen: coachSeen,
    show: function (key, o) {
      o = o || {};
      var p = params();
      if (p.coach === '0' || p.returning === '1') return false;
      var steps = AIAE.registry && AIAE.registry.coach && AIAE.registry.coach[key];
      if (steps && !Array.isArray(steps)) steps = steps.steps;
      steps = toArr(steps).filter(function (s) {
        if (!s || !(s.title || s.body)) return false;
        var target = resolveTarget(s.target);
        return !!(target && target.getClientRects().length);
      });
      if (!steps.length) return false;
      if (!o.force && p.firstrun !== '1' && coachSeen(key)) return false;
      if (coachState) ui.coach.hide(false);
      coachState = { key: key, steps: steps, i: 0, restore: AIAE.a11y ? AIAE.a11y.rememberFocus() : null };
      renderCoach();
      return true;
    },
    hide: function (markSeen) {
      if (!coachState) return;
      var s = coachState;
      coachState = null;
      if (s.release) s.release();
      if (s.spot) s.spot.remove();
      if (s.box) s.box.remove();
      window.removeEventListener('resize', s.onMove);
      window.removeEventListener('scroll', s.onMove, true);
      document.removeEventListener('keydown', s.onKey, true);
      if (markSeen !== false) coachMarkSeen(s.key);
      if (AIAE.a11y) AIAE.a11y.restoreFocus(s.restore);
    },
    next: function () { if (!coachState) return; if (coachState.i >= coachState.steps.length - 1) ui.coach.hide(true); else { coachState.i++; renderCoach(); } },
    back: function () { if (!coachState || coachState.i === 0) return; coachState.i--; renderCoach(); }
  };
  function renderCoach() {
    var s = coachState;
    if (!s) return;
    var step = s.steps[s.i];
    var target = resolveTarget(step.target);
    if (!target || !target.getClientRects().length) {
      s.steps.splice(s.i, 1);
      if (s.i >= s.steps.length) { ui.coach.hide(true); return; }
      renderCoach();
      return;
    }
    if (s.release) s.release();
    if (!s.spot) {
      s.spot = document.createElement('div'); s.spot.className = 'c-spotlight'; s.spot.setAttribute('aria-hidden', 'true');
      s.box = document.createElement('div'); s.box.className = 'c-coach'; s.box.setAttribute('role', 'dialog'); s.box.setAttribute('aria-modal', 'false');
      s.box.tabIndex = -1;
      document.body.appendChild(s.spot); document.body.appendChild(s.box);
      s.box.addEventListener('click', function (ev) {
        var b = ev.target.closest('[data-action]');
        if (!b) return;
        var a = b.getAttribute('data-action');
        if (a === 'coach-next') { ev.stopPropagation(); ui.coach.next(); }
        else if (a === 'coach-back') { ev.stopPropagation(); ui.coach.back(); }
        else if (a === 'coach-skip') { ev.stopPropagation(); ui.coach.hide(true); }
      });
      s.onMove = function () { positionCoach(); };
      s.onKey = function (ev) { if (ev.key === 'Escape' && coachState) { ev.preventDefault(); ev.stopPropagation(); ui.coach.hide(true); } };
      window.addEventListener('resize', s.onMove);
      window.addEventListener('scroll', s.onMove, true);
      document.addEventListener('keydown', s.onKey, true);
    }
    var tid = uid('coach');
    var last = s.i === s.steps.length - 1;
    s.box.setAttribute('aria-labelledby', tid);
    s.box.innerHTML = String(h`<span class="c-coach__arrow" aria-hidden="true"></span><div class="c-coach__count">${s.i + 1} of ${s.steps.length}</div><h2 class="c-coach__title" id="${tid}">${step.title || ''}</h2><p class="c-coach__body">${step.body || ''}</p><div class="c-coach__foot">${ui.button({ label: 'Skip tips', variant: 'tertiary', size: 'sm', action: 'coach-skip', className: 'c-coach__skip' })}${s.i > 0 ? ui.button({ label: 'Back', variant: 'secondary', size: 'sm', action: 'coach-back' }) : ''}${ui.button({ label: last ? 'Done' : 'Next', variant: 'primary', size: 'sm', action: 'coach-next', iconRight: last ? null : 'arrow-right' })}</div>`);
    s.target = target;
    if (target && target.scrollIntoView) {
      var r = target.getBoundingClientRect();
      if (r.top < 64 || r.bottom > window.innerHeight - 80) target.scrollIntoView({ block: 'center' });
    }
    positionCoach();
    if (AIAE.a11y) s.release = AIAE.a11y.trapFocus(s.box, { initial: '[data-action="coach-next"]' });
  }
  function positionCoach() {
    var s = coachState;
    if (!s || !s.box) return;
    var t = s.target && s.target.isConnected ? s.target : null;
    var bw = s.box.offsetWidth, bh = s.box.offsetHeight;
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    if (!t) {
      s.spot.hidden = true;
      s.box.style.setProperty('--x', Math.round((vw - bw) / 2) + 'px'); s.box.style.setProperty('--y', Math.round((vh - bh) / 2) + 'px');
      s.box.setAttribute('data-placement', 'center');
      var arr0 = s.box.querySelector('.c-coach__arrow'); if (arr0) arr0.hidden = true;
      return;
    }
    s.spot.hidden = false;
    var r = t.getBoundingClientRect(), pad = 4;
    s.spot.style.setProperty('--y', Math.round(r.top - pad) + 'px'); s.spot.style.setProperty('--x', Math.round(r.left - pad) + 'px');
    s.spot.style.setProperty('--w', Math.round(r.width + pad * 2) + 'px'); s.spot.style.setProperty('--h', Math.round(r.height + pad * 2) + 'px');
    var gap = 14, place = 'bottom', top, left;
    if (r.bottom + gap + bh <= vh - 8) { place = 'bottom'; top = r.bottom + gap; left = r.left + r.width / 2 - bw / 2; }
    else if (r.top - gap - bh >= 8) { place = 'top'; top = r.top - gap - bh; left = r.left + r.width / 2 - bw / 2; }
    else if (r.right + gap + bw <= vw - 8) { place = 'right'; left = r.right + gap; top = r.top + r.height / 2 - bh / 2; }
    else { place = 'left'; left = r.left - gap - bw; top = r.top + r.height / 2 - bh / 2; }
    left = Math.max(8, Math.min(left, vw - bw - 8)); top = Math.max(8, Math.min(top, vh - bh - 8));
    s.box.style.setProperty('--x', Math.round(left) + 'px'); s.box.style.setProperty('--y', Math.round(top) + 'px');
    s.box.setAttribute('data-placement', place);
    var arr = s.box.querySelector('.c-coach__arrow');
    if (arr) {
      arr.hidden = false;
      if (place === 'bottom' || place === 'top') s.box.style.setProperty('--ax', Math.round(Math.max(12, Math.min(bw - 24, r.left + r.width / 2 - left - 6))) + 'px');
      else s.box.style.setProperty('--ay', Math.round(Math.max(12, Math.min(bh - 24, r.top + r.height / 2 - top - 6))) + 'px');
    }
  }
  actions['coach-next'] = function () { ui.coach.next(); };
  actions['coach-back'] = function () { ui.coach.back(); };
  actions['coach-skip'] = function () { ui.coach.hide(true); };

  /* ============================================================ gates: gateBar, requestChangesSheet, editGuard */
  var stageLoading = null, loadingNavigation = false, approvalLoading = null;
  ui.showStageLoading = function (options) {
    options=options||{};
    if(!stageLoading){stageLoading=document.createElement('div');stageLoading.className='c-stage-loading c-stage-loading--overlay';stageLoading.setAttribute('role','status');stageLoading.setAttribute('aria-live','polite');stageLoading.setAttribute('aria-atomic','true');document.body.appendChild(stageLoading);}
    stageLoading.innerHTML=String(h`<div class="c-stage-loading__card"><span class="c-stage-loading__mark" aria-hidden="true">${icon('sparkles',{size:24})}</span><h2>${options.title||'Loading workspace'}</h2><p>${options.body||'Getting the next view ready…'}</p>${ui.progressBar(0,{indeterminate:true,tone:'ai',label:'Loading',autoTone:false})}</div>`);
    return stageLoading;
  };
  ui.hideStageLoading = function () { if(stageLoading)stageLoading.remove();stageLoading=null;loadingNavigation=false; };
  ui.beginStageNavigation = function (label) { loadingNavigation=true;ui.showStageLoading({title:label?'Opening '+label:'Loading workspace',body:'Getting the next view ready…'}); };
  function afterLoadingPaint() { return new Promise(function(resolve){var fallback=setTimeout(resolve,80);requestAnimationFrame(function(){setTimeout(function(){clearTimeout(fallback);resolve();},0);});}); }
  ui.withApprovalLoading = function (ctx, action) {
    if(approvalLoading)return approvalLoading;
    var app=document.getElementById('app'),inert=app&&app.inert,busy=app&&app.getAttribute('aria-busy'),focus=document.activeElement;
    ui.showStageLoading({title:'Recording your approval',body:'Saving your decision and checking the next step…'});
    if(app){app.inert=true;app.setAttribute('aria-busy','true');}
    approvalLoading=(async function(){
      try{
        await afterLoadingPaint();
        var current=AIAE.ctx();
        if(current.pageKey!==ctx.pageKey||current.view!==ctx.view||!current.sys||!ctx.sys||current.sys.id!==ctx.sys.id||!current.user||!ctx.user||current.user.id!==ctx.user.id)return false;
        return await action();
      }finally{
        if(app){app.inert=inert;if(busy===null)app.removeAttribute('aria-busy');else app.setAttribute('aria-busy',busy);}
        if(!loadingNavigation){await afterLoadingPaint();ui.hideStageLoading();if(focus&&focus.isConnected&&typeof focus.focus==='function')focus.focus({preventScroll:true});}
        approvalLoading=null;
      }
    })();
    return approvalLoading;
  };
  var gateOpts = {};
  var approvalLocks = Object.create(null);
  function approvalLockKey(ctx, gateKey) {
    return ((ctx && ctx.sys && ctx.sys.id) || 'global') + ':' + String(gateKey || 'approval');
  }
  ui.withApprovalLock = function (ctx, gateKey, action) {
    ctx = getCtx(ctx);
    var key = approvalLockKey(ctx, gateKey);
    if (approvalLocks[key]) return approvalLocks[key];
    var run = Promise.resolve().then(function () { return typeof action === 'function' ? action() : action; });
    approvalLocks[key] = run.then(function (value) {
      delete approvalLocks[key];
      return value;
    }, function (error) {
      delete approvalLocks[key];
      throw error;
    });
    return approvalLocks[key];
  };
  function L(ctx) { return (ctx && ctx.lifecycle) || AIAE.lifecycle || null; }
  function gateDef(key) { return (AIAE.GATES && AIAE.GATES[key]) || { label: capFirst(key || 'Step'), roles: [] }; }
  function gateState(ctx, key) { return (ctx && ctx.sys && ctx.sys.gates && ctx.sys.gates[key]) || { status: 'not-ready' }; }
  function canApprove(ctx, key) {
    var lc = L(ctx);
    if (lc && typeof lc.canApprove === 'function' && ctx.sys) {
      try { return lc.canApprove(ctx.sys, key, ctx.user) || {}; } catch (e) { console.error('AIAE: canApprove failed', e); }
    }
    return { ok: false, reasons: ['Approval rules are still loading.'], roleOk: false };
  }
  function rolesFor(ctx, key) {
    var def = gateDef(key), sys = ctx.sys || {}, apprs = AIAE.model.stageApprovers(sys, def.stage), uidv = ctx.user && ctx.user.id;
    var rows = toArr(def.roles).map(function (role) {
      var ids = toArr(apprs[role]);
      var mine = AIAE.canApproveAs(uidv, ids);
      if (!mine && ctx.user && ctx.user.roles && sys.workspaceId) {
        var wr = toArr(ctx.user.roles[sys.workspaceId]);
        mine = wr.indexOf(role) !== -1 || wr.indexOf(role.replace(/s$/, '')) !== -1;
      }
      var otherId = ids.filter(function (id) { return id !== uidv; })[0] || ids[0];
      var person = otherId ? getPerson(otherId) : null;
      return { role: role, label: ui.roleLabel(role), mine: mine, personId: otherId, person: person };
    });
    var distinct = [];
    rows.forEach(function (row) { var same=row.personId&&distinct.find(function(r){return r.personId===row.personId;}); if(same){same.label+=' / '+row.label;}else distinct.push(row); });
    return distinct;
  }
  function personName(id, ctx) {
    if (!id) return 'someone';
    if (ctx && ctx.user && ctx.user.id === id) return (ctx.user.name || 'You') + ' (you)';
    var p = getPerson(id);
    return p ? p.name : id;
  }
  function mutate(ctx, label, fn) {
    var sysId = ctx.sys && ctx.sys.id;
    var out;
    if (ctx.store && typeof ctx.store.commit === 'function') {
      ctx.store.commit(label, function (state) {
        var sys = (state && state.systems && sysId && state.systems[sysId]) || ctx.sys;
        out = fn(sys, state);
      });
    } else {
      out = fn(ctx.sys);
      if (typeof ctx.rerender === 'function') ctx.rerender();
    }
    return out;
  }
  ui.mutateSys = mutate;
  /* Readiness items come from the page; lifecycle reasons add what the page did not list (upstream gate, running job).
   * When the page lists unfinished items, the lifecycle's own "Not done yet" milestone reasons would only repeat them. */
  function extraReasons(cap, readiness) {
    var open = toArr(readiness).filter(function (r) { return !r.ok; }).length;
    return toArr(cap.reasons).filter(function (r) {
      if (/role|approver|permission|already approved/i.test(r)) return false;
      if (readiness && toArr(readiness).length && open && /^not done yet/i.test(r)) return false;
      return true;
    });
  }
  function blockersOf(ctx, key, opts) {
    var cap = canApprove(ctx, key);
    var list = toArr(opts.readiness).filter(function (r) { return !r.ok; }).map(function (r) { return r.label; });
    extraReasons(cap, opts.readiness).forEach(function (r) { if (list.indexOf(r) === -1) list.push(r); });
    return list;
  }
  function blockersPopover(ctx, key) {
    var o = gateOpts[key] || {};
    var cap = canApprove(ctx, key);
    var items = toArr(o.readiness).map(function (r) { return { label: r.label, ok: r.ok, href: r.href, detail: r.detail }; });
    extraReasons(cap, o.readiness).forEach(function (r) { if (!items.some(function (i) { return i.label === r; })) items.push({ label: r, ok: false }); });
    if (!cap.roleOk && cap.waitingFor && cap.waitingFor.length) items.push({ label: 'Approved by ' + cap.waitingFor.map(function (w) { return toArr(w.names)[0] || w.roleLabel; }).join(' and '), ok: false, detail: 'You can send it to them when the checks pass.' });
    if (!items.length) items.push({ label: 'Nothing is blocking this approval.', ok: true });
    return h`<div class="c-popover__title">What's blocking approval</div>${ui.checklist(items, { compact: true })}`;
  }
  function roleInfo(ctx, key, cap) {
    var roles = rolesFor(ctx, key);
    var mineRole = cap.roleOk && cap.role ? cap.role : null;
    if (!mineRole && !L(ctx)) { var m0 = roles.filter(function (r) { return r.mine; })[0]; mineRole = m0 ? m0.role : null; }
    var waiting = toArr(cap.waitingFor).map(function (w) { return { role: w.role, label: w.roleLabel || ui.roleLabel(w.role), name: toArr(w.names)[0] || null }; });
    if (!waiting.length && !cap.roleOk) waiting = roles.filter(function (r) { return r.role !== mineRole; }).map(function (r) { return { role: r.role, label: r.label, name: r.person ? r.person.name : null }; });
    return { mine: mineRole ? { role: mineRole, label: ui.roleLabel(mineRole) } : null, waiting: waiting, roles: roles };
  }
  function approveLabelFor() { return 'Approve'; }
  function who(w) { return w ? (w.name ? w.name + ' (' + w.label + ')' : w.label) : 'the approver'; }
  ui.approvalConfiguration = function (ctx, record, wizard) {
    var M = AIAE.model, wsId = record.workspaceId || ctx.session.workspaceId;
    var ws = AIAE.workspace(wsId), people = (ws && ws.members || []).map(function (m) { return AIAE.person(m.userId); }).filter(function(p){return p && (p.roles && p.roles[wsId] || []).some(function(r){return r!=='viewer';});});
    var primary = record.defaultApproverId || record.approvers && record.approvers.businessOwner;
    var stages = AIAE.aiaeStages(), scope = wizard ? 'wizard-' + wsId : record.id;
    function picker(name, label, value, fallback, avatar) {
      return h`<div class="c-field"><label class="c-label" for="${name}">${label}</label><div class="c-approval-config__picker${avatar ? ' c-approval-config__picker--person' : ''}">${avatar ? ui.avatar(AIAE.person(value), {size:24,decorative:true}) : ''}<select class="c-select" id="${name}" name="${name}"${raw(wizard ? ' data-action="wz-approval-config"' : '')}>${fallback ? h`<option value="">${fallback}</option>` : ''}${people.map(function (p) { return h`<option value="${p.id}"${raw(value === p.id ? ' selected' : '')}>${p.name}</option>`; })}</select></div></div>`;
    }
    return h`<div class="c-approval-config">
      <section class="c-approval-config__default" aria-label="Default approval assignment"><div class="c-approval-config__default-copy"><span class="c-approval-config__default-icon" aria-hidden="true">${icon('shield-check',{size:22})}</span><div><h3>One approver for every stage</h3><p>Used throughout the project unless you customize a stage below.</p></div></div>${picker('defaultApproverId', 'Default approver', primary, null, true)}</section>
      <section class="c-approval-config__stages" aria-labelledby="approval-stages-${scope}"><header class="c-approval-config__heading"><div><h3 id="approval-stages-${scope}">Stage-specific approvers</h3><p>Optional. Assign a different person or additional reviewers only where needed.</p></div><span>${stages.length} stages</span></header>
      <div class="c-approval-config__list">${stages.map(function (stage,index) {
        var overrides = record.stageApprovers && record.stageApprovers[stage.key] || {}, custom = Object.keys(overrides).length > 0;
        var effective = M.stageApprovers(record,stage.key), ids = [];
        M.approvalRoles(stage.key).forEach(function(role){toArr(effective[role]).forEach(function(id){if(id && ids.indexOf(id)<0)ids.push(id);});});
        var names = ids.map(function(id){return personName(id);}), assignment = names.slice(0,2).join(', ') + (names.length>2 ? ' +'+(names.length-2)+' more' : '');
        var detailId = 'approval-stage-' + scope + '-' + stage.key, previous = document.getElementById(detailId);
        return h`<details class="c-approval-config__stage" id="${detailId}"${raw(previous && previous.open ? ' open' : '')}><summary class="c-approval-config__summary"><span class="c-approval-config__number" aria-hidden="true">${String(index+1).padStart(2,'0')}</span><span class="c-approval-config__stage-title">${stage.label}</span><span class="c-approval-config__assignment">${assignment || 'Not assigned'}</span><span class="c-approval-config__badge" data-custom="${String(custom)}">${custom ? 'Custom' : 'Default'}</span><span class="c-approval-config__chevron" aria-hidden="true">${icon('chevron-down',{size:16})}</span></summary><div class="c-approval-config__body"><p>Each assigned person approves once, even when covering several roles.</p><div class="c-approval-config__fields">${M.approvalRoles(stage.key).map(function (role) {
          var value = overrides[role], name = 'approver-' + stage.key + '-' + role;
          return h`${picker(name, M.roleLabel(role), Array.isArray(value) ? value[0] : value, 'Default — ' + personName(primary))}${role === 'designReviewers' ? picker(name + '-extra', 'Additional reviewer (optional)', Array.isArray(value) ? value[1] : '', 'No additional reviewer') : ''}`;
        })}</div></div></details>`;
      })}</div></section></div>`;
  };
  var signoffOptions = Object.create(null), demoSignoffs = Object.create(null);
  ui.signoffGate = function (ctx, opts) {
    var o = opts || {}, demo = !!(AIAE.preview || o.demo);
    var key = [ctx.sys && ctx.sys.id, ctx.pageKey, o.id || o.tour || o.code, o.version || 1, JSON.stringify(o.signers)].join(':');
    var local = demo ? demoSignoffs[key] || { signs: {} } : { signs: {} };
    var signers = toArr(o.signers), checks = toArr(o.checks);
    var ready = !!(demo && AIAE.prototypeApprovalsOpen && ctx.user) || checks.every(function (c) { return c.met; });
    if (demo && !ready) local.signs = {};
    var signed = signers.filter(function (s) { return s.approved || local.signs[s.id]; }).length;
    var approved = !!o.approved || (signers.length > 0 && signed === signers.length);
    signoffOptions[key] = { ctx: ctx, opts: o, ready: ready };
    return h`<section class="c-signoff" id="${o.id||''}" data-tour="${o.tour||'decision-bar'}" aria-label="Review and approve">
      <footer class="c-signoff__foot"><div><strong>${approved?'Approved':o.title}</strong><p>${o.version?'Version '+o.version+' · ':''}${approved?'Approval recorded for this version.':'Review this version before approving.'}</p></div><div class="u-pkg-actions">${!approved?h`${ui.button({label:'Request changes',variant:'secondary',action:'demo-approval-request-open',data:{key:key}})}${ui.button({label:'Approve',variant:'approve',action:'signoff-approve',data:{key:key},disabled:!ready,disabledReason:!ready?(checks.filter(function(c){return !c.met;})[0]||{}).label:null})}`:''}</div></footer>
    </section>`;
  };
  actions['signoff-approve'] = function(ctx,el){
    var entry=signoffOptions[el.dataset.key];if(!entry||!entry.ready)return;
    if(AIAE.preview||entry.opts.demo){var local=demoSignoffs[el.dataset.key]||(demoSignoffs[el.dataset.key]={signs:{}});toArr(entry.opts.signers).forEach(function(s){local.signs[s.id]=Date.now();});delete local.feedback;var stage=AIAE.stage((AIAE.registry.pages[ctx.pageKey]||{}).stage||ctx.pageKey);if(ctx.pageKey==='data'&&['mapping','flow'].indexOf(ctx.view)>=0)ctx.nav.setView(ctx.view==='mapping'?'flow':'model');else ui.advanceAfterApproval(ctx,stage&&stage.gate);ctx.rerender();return;}
    var signer=toArr(entry.opts.signers).find(function(s){return !s.approved&&s.action;});if(signer)AIAE.runAction(signer.action,{dataset:signer.data||{}});
  };

  actions['demo-approval-open'] = function (ctx, el) {
    var key=el.dataset.key, entry=signoffOptions[key];
    if(!entry || !entry.ready)return;
    var signer=toArr(entry.opts.signers).find(function(s){return s.id===el.dataset.signer;});
    if(!signer)return;
    return ui.confirm({title:'Approve as '+signer.role+'?',body:entry.opts.confirmDescription||'Confirm that you have reviewed this version and its approval checks.',footNote:entry.opts.confirmNote,confirmLabel:'Approve',onConfirm:function(){var local=demoSignoffs[key]||(demoSignoffs[key]={signs:{}});local.signs[signer.id]=Date.now();delete local.feedback;ctx.rerender();}});
  };
  actions['demo-approval-request-open'] = function(ctx,el){var entry=signoffOptions[el.dataset.key];if(!entry)return;var stage=AIAE.stage((AIAE.registry.pages[ctx.pageKey]||{}).stage||ctx.pageKey),gate=stage&&stage.gate;ui.requestChangesSheet(ctx,gate||ctx.pageKey,{topic:entry.opts.title,version:entry.opts.version,onRecorded:function(){demoSignoffs[el.dataset.key]={signs:{}};}});};

  ui.gateBar = function (ctx, gateKey, opts) {
    ctx = ctx || {};
    opts = opts || {};
    gateOpts[gateKey] = opts;
    var def = gateDef(gateKey);
    var g = gateState(ctx, gateKey);
    var status = g.status || 'not-ready';
    var cap = canApprove(ctx, gateKey);
    var ri = roleInfo(ctx, gateKey, cap);
    var readiness = toArr(opts.readiness);
    var passed = readiness.filter(function (r) { return r.ok; }).length;
    var blockers = blockersOf(ctx, gateKey, opts);
    var primaryLabel = approveLabelFor(ctx, gateKey, opts);
    var market = ctx.sys && ctx.sys.market;
    var version = g.version || (ctx.sys && ctx.sys.revision && ctx.sys.revision.working) || 1;
    var cls = cx('c-gatebar', opts.inline && 'c-gatebar--static', opts.className);
    var busy = !!approvalLocks[approvalLockKey(ctx, gateKey)];
    var base = { class: cls, 'data-status': status, 'data-gate': gateKey, 'data-busy': busy ? 'true' : null, role: 'region', 'aria-label': 'Decision: ' + def.label, 'data-tour': opts.tour || 'decision-bar' };
    var summary, acts = [];
    function bar() { return h`<div${attrs(base)}><div class="c-gatebar__summary">${summary}</div><div class="c-gatebar__actions">${acts}</div></div>`; }

    if (AIAE.preview || g.sample) {
      return ui.signoffGate(ctx,{id:'approval-'+gateKey,tour:opts.tour||'decision-bar',demo:true,title:primaryLabel,intro:opts.summary||'Review the current version and its checks before approval.',version:version,covers:[def.label+' and its current version.'],checks:readiness.map(function(r){return {met:r.ok,label:r.label};}),signers:ri.roles.map(function(r){return {id:r.role,role:r.label,personId:r.personId,approved:status==='approved'};}),approved:status==='approved',confirmDescription:opts.approveConfirm&&opts.approveConfirm.body});
    }

    if (status === 'approved') {
      summary = h`<span class="c-gatebar__tile" aria-hidden="true">${icon('check-circle')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Approved<span class="u-muted">· Version ${version}</span></span><span class="c-gatebar__sub">By ${personName(g.approvedBy, ctx)}${g.role ? ' · ' + ui.roleLabel(g.role) : ''}${g.approvedAt ? ' · ' + fmtWhen(g.approvedAt, market) : ''}</span></div>`;
      acts.push(ui.button({ label: 'View approval record', variant: 'secondary', icon: 'history', action: 'gate-record', data: { gate: gateKey } }));
      var canReopen = ri.roles.some(function (r) { return r.mine; });
      if (opts.allowReopen !== false && L(ctx) && L(ctx).invalidate && canReopen) acts.push(ui.button({ label: 'Reopen for changes', variant: 'tertiary', icon: 'unlock', action: 'gate-reopen', data: { gate: gateKey } }));
      return bar();
    }
    if (status === 'locked') {
      var why = opts.lockedReason || toArr(cap.reasons)[0] || 'Unlocks when the previous stage is approved.';
      summary = h`<span class="c-gatebar__tile" aria-hidden="true">${icon('lock')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Approval isn't open yet</span><span class="c-gatebar__sub">${why}</span></div>`;
      acts.push(ui.button({ label: primaryLabel, variant: 'primary', icon: 'user-check', disabled: true, disabledReason: why }));
      return bar();
    }
    if (status === 'changes-requested') {
      var reqBy = g.requestedBy || (toArr(g.changeRequests).slice(-1)[0] || {}).by;
      summary = h`<span class="c-gatebar__tile" aria-hidden="true">${icon('alert-triangle')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Changes requested</span><span class="c-gatebar__sub">${reqBy ? 'By ' + personName(reqBy, ctx) + ' · ' : ''}AIAE is preparing a revised version for you to review.</span></div>`;
      acts.push(ui.button({ label:'Request changes',variant:'secondary',icon:'chat',action:'gate-request-changes',data:{gate:gateKey} }));
      acts.push(ui.button({ label: primaryLabel, variant: 'primary', icon: 'user-check', disabled: true, disabledReason: 'Approve after the revised version is ready.' }));
      return bar();
    }
    if (status === 'awaiting' && !cap.ok) {
      var waitOn = ri.waiting[0];
      summary = h`<span class="c-gatebar__tile" aria-hidden="true">${icon('clock')}</span><div class="c-gatebar__text"><span class="c-gatebar__title">Waiting for ${waitOn && waitOn.name ? waitOn.name : 'the approver'}${waitOn ? h` <span class="u-muted">(${waitOn.label})</span>` : ''}</span><span class="c-gatebar__sub">${g.requestedAt ? 'Sent ' + U.relTime(g.requestedAt) + '. ' : ''}The request remains in the approvals inbox until a decision is recorded.</span></div>`;
      acts.push(ui.button({ label: 'Send a reminder', variant: 'secondary', icon: 'bell', action: 'gate-remind', data: { gate: gateKey } }));
      return bar();
    }

    /* not-ready / ready / invalidated / awaiting-on-me. Lifecycle-only blockers count as unchecked items so the
     * ring, the title and the "What's blocking?" list always agree. */
    var extra = readiness.length ? extraReasons(cap, readiness) : [];
    var total = readiness.length + extra.length;
    var title = opts.summary || (total ? (passed === total ? 'All ' + total + ' checks passed' : passed + ' of ' + total + ' checks passed') : (blockers.length ? U.plural(blockers.length, 'thing') + ' to finish' : 'Ready for your decision'));
    var ring = total ? ui.progressRing(passed / total * 100, { size: 32, valueLabel: passed + '/' + total, checkAtFull: true, label: passed + ' of ' + total + ' checks passed' }) : h`<span class="c-gatebar__tile" aria-hidden="true">${icon('user-check')}</span>`;
    var roleText;
    if (ri.mine) roleText = h`${icon('user-check', { size: 14 })}<span>You're approving as ${ri.mine.label}${ri.waiting.length ? '. ' + ri.waiting.map(who).join(', ') + ' also approves' : ''}</span>`;
    else roleText = h`${icon('user', { size: 14 })}<span>${capFirst(ri.waiting.length ? ri.waiting.map(who).join(' and ') : who(null))} ${ri.waiting.length > 1 ? 'approve' : 'approves'} this step</span>`;
    var note = status === 'invalidated' ? h`<span class="c-gatebar__note">${ui.statusChip('invalidated')}</span>` : '';
    var blockLink = blockers.length ? h`<button type="button" class="c-link-btn c-gatebar__blockers" data-action="popover-blockers" data-gate="${gateKey}" aria-haspopup="dialog">What's blocking?</button>` : '';
    var cleared = status === 'invalidated' ? (g.invalidatedReason || g.comment) : null;
    summary = h`${ring}<div class="c-gatebar__text"><span class="c-gatebar__title">${title}${note}${blockLink}</span><span class="c-gatebar__sub">${cleared ? h`<span>Approval cleared: ${cleared}.</span>` : ''}${roleText}</span></div>`;
    if (opts.secondaryLabel !== false) acts.push(ui.button({ label: opts.secondaryLabel || 'Request changes', variant: 'secondary', icon: 'chat', action: 'gate-request-changes', data: { gate: gateKey } }));
    if (ri.mine) {
      if (cap.ok && !blockers.length) acts.push(ui.button({ label: busy ? 'Approving…' : primaryLabel, variant: 'approve', icon: busy ? 'loader' : 'check', action: 'gate-approve', data: { gate: gateKey }, disabled: busy, disabledReason: busy ? 'Approval is being recorded.' : null }));
      else acts.push(h`<button type="button" class="c-btn c-btn--approve" aria-disabled="true" data-action="popover-blockers" data-gate="${gateKey}" title="${'Not ready yet: ' + (blockers.join('; ') || 'checks not passed')}">${icon('check')}<span class="c-btn__label">${primaryLabel}</span></button>`);
    } else {
      var target = ri.waiting.length > 1 ? ri.waiting.length + ' approvers' : (ri.waiting[0] && ri.waiting[0].name ? ri.waiting[0].name : (ri.waiting[0] ? ri.waiting[0].label : 'the approver'));
      var sendLabel = opts.sendLabel || ('Send for approval to ' + target);
      if (blockers.length) acts.push(ui.button({ label: sendLabel, variant: 'primary', icon: 'send', disabled: true, disabledReason: 'Finish these first: ' + blockers.join('; ') }));
      else acts.push(ui.button({ label: sendLabel, variant: 'primary', icon: 'send', action: 'gate-request-approval', data: { gate: gateKey } }));
    }
    return bar();
  };

  function approveFlow(ctx, key) {
    return ui.withApprovalLock(ctx, key, function () { return approveFlowUnlocked(ctx, key); });
  }
  function approveFlowUnlocked(ctx, key) {
    var def = gateDef(key);
    var o = gateOpts[key] || {};
    var cap = canApprove(ctx, key);
    var blockers = blockersOf(ctx, key, o);
    if (!cap.ok || blockers.length) {
      ui.toast({ tone: 'warning', title: 'Not ready to approve', text: blockers.concat(toArr(cap.reasons)).join(' ') || 'Some checks have not passed yet.' });
      return Promise.resolve(false);
    }
    var ri = roleInfo(ctx, key, cap);
    var mine = ri.mine || {};
    var user = ctx.user || { name: 'You' };
    var g = gateState(ctx, key);
    var version = (ctx.sys && ctx.sys.revision && ctx.sys.revision.working) || g.version || 1;
    var label = approveLabelFor(ctx, key, o);
    var ac = o.approveConfirm || {};
    var m = ctx.sys ? marketInfo(ctx.sys.market) : null;
    var nexts = toArr(ac.startsNext);
    function recordApproval(comment) {
      var lc = L(ctx);
      var res = mutate(ctx, 'Approve ' + def.label, function (sys) {
        if(!lc||!lc.approve)return null;
        var result,roles=AIAE.prototypeApprovalsOpen&&key!=='repoBaseline'?lc.pendingRoles(sys,key):[mine.role||cap.role];
        roles.every(function(role){result=lc.approve(sys,key,{by:user.id,role:role,comment:comment||''});return result.ok;});return result;
      }) || {};
      if (key === 'repoBaseline') {
        ui.toast(res.ok ? { tone: 'info', title: res.approved ? 'Baseline decision recorded' : 'Your sign-off is recorded', text: res.approved ? 'Open the current baseline record to continue.' : 'Waiting for the remaining named reviewer.' } : { tone: 'warning', title: 'Baseline decision not recorded', text: res.reason || 'Open the current baseline and review its evidence.' });
        return !!res.ok;
      }
      if(!res.ok){ui.toast({tone:'warning',text:res.reason||'Approval was not recorded.'});return false;}
      if (res.pending && res.pending.length) ui.toast({ tone: 'success', title: 'Your sign-off is recorded', text: 'Waiting for ' + ri.waiting.map(who).join(' and ') + '.' });
      else ui.toast({ tone: 'success', title: def.label + ' approved', text: nexts[0] || 'Your approval is recorded with Version ' + version + '.' });
      if (AIAE.bus) AIAE.bus.emit('gate:approved', { sysId: ctx.sys && ctx.sys.id, gate: key });
      if (typeof o.afterApprove === 'function') o.afterApprove(ctx, res);
      if(res.approved)ui.advanceAfterApproval(ctx,key);
      return true;
    }
    return Promise.resolve(recordApproval(''));
  }
  ui.advanceAfterApproval = function(ctx,gateKey) {
    var targets={context:['requirements','review'],repoBaseline:['requirements','review'],requirements:['data','sources'],data:['design','architecture'],design:['cases','cases'],testCases:['interactive-prototype','prototype'],preview:['synthetic-data','data'],synthetic:['plan','plan'],plan:['build','build'],uatRelease:['test','handover']};
    var target=targets[gateKey];if(!target)return;
    if(gateKey==='repoBaseline'&&ui.sheet)ui.sheet.close();
    var stage=AIAE.stageByPage(target[0]);
    ui.showStageLoading({title:'Opening '+(stage?AIAE.stageLabel(stage,ctx.sys.market):'the next step'),body:'Getting the next view ready…'});
    ctx.nav.go(target[0],{sys:ctx.sys.id,view:target[1]});
  };
  ui.approveVersion = function(ctx,gateKey,version){
    var result,lc=AIAE.lifecycle;
    return ui.withApprovalLock(ctx,gateKey,function(){
      ctx.store.commit('Approve document version',function(state){var sys=state.systems[ctx.sys.id];
        var roles=AIAE.prototypeApprovalsOpen?lc.pendingRoles(sys,gateKey):[lc.canApprove(sys,gateKey,ctx.user).role];
        roles.every(function(role){var opts={by:ctx.user&&ctx.user.id,role:role};opts[gateKey==='requirements'?'requirementsVersion':'casesVersion']=version;result=lc.approve(sys,gateKey,opts);return result.ok;});
      });
      ui.toast({tone:result&&result.ok?'success':'warning',text:result&&result.ok?'Approval recorded for this version.':result&&result.reason||'Select the current version.'});if(result&&result.approved)ui.advanceAfterApproval(ctx,gateKey);else ctx.rerender();return !!(result&&result.ok);
    });
  };
  ui.approveGate = function (ctx, key) { return approveFlow(getCtx(ctx), key); };
  actions['gate-approve'] = function (ctx, el) { approveFlow(getCtx(ctx), el.getAttribute('data-gate')); };
  actions['popover-blockers'] = function (ctx, el) { ui.popover(el, blockersPopover(getCtx(ctx), el.getAttribute('data-gate')), { label: "What's blocking approval", placement: 'top' }); };
  actions['gate-request-approval'] = function (ctx, el) {
    ctx = getCtx(ctx);
    var key = el.getAttribute('data-gate');
    var ri = roleInfo(ctx, key, canApprove(ctx, key));
    var to = ri.waiting.map(function (w) { return w.name || w.label; }).join(' and ') || 'the approver';
    var lc = L(ctx);
    mutate(ctx, 'Request approval', function (sys) { if (lc && lc.requestApproval) lc.requestApproval(sys, key); });
    ui.toast({ tone: 'success', title: 'Sent to ' + to, text: "You'll see the decision in Approvals." });
  };
  actions['gate-remind'] = function (ctx, el) {
    ctx = getCtx(ctx);
    var key = el.getAttribute('data-gate');
    var ri = roleInfo(ctx, key, canApprove(ctx, key));
    var to = ri.waiting.map(function (w) { return w.name || w.label; }).join(' and ') || 'The approver';
    ui.toast({ tone: 'info', title: 'Reminder sent', text: to + ' will see it in Approvals.' });
  };
  actions['gate-request-changes'] = function (ctx, el) {
    var key = el.getAttribute('data-gate');
    var o = gateOpts[key] || {};
    ui.requestChangesSheet(getCtx(ctx), key, { targets: o.targets, prefill: o.prefill, chips: o.chips, version:o.version });
  };
  actions['gate-record'] = function (ctx, el) {
    ctx = getCtx(ctx);
    var key = el.getAttribute('data-gate');
    var def = gateDef(key);
    var g = gateState(ctx, key);
    var market = ctx.sys && ctx.sys.market;
    var hist = toArr(g.history).slice().reverse();
    var items = hist.map(function (e) {
      var st = e.status === 'approved' ? 'done' : (e.status === 'changes-requested' || e.status === 'invalidated' ? 'warning' : 'current');
      return { label: ui.statusChip(e.status) + '', status: st, detail: [personName(e.by, ctx), e.role ? ui.roleLabel(e.role) : '', e.version || e.revision ? 'Version ' + (e.version || e.revision) : ''].filter(Boolean).join(' · ') + (e.note || e.comment ? ' — ' + (e.note || e.comment) : ''), time: e.at ? fmtWhen(e.at, market) : '' };
    }).map(function (it) { it.label = raw(it.label); return it; });
    if (!items.length && g.status) items.push({ label: ui.statusChip(g.status), status: g.status === 'approved' ? 'done' : 'current', detail: g.approvedBy ? personName(g.approvedBy, ctx) + (g.role ? ' · ' + ui.roleLabel(g.role) : '') + (g.comment ? ' — ' + g.comment : '') : 'No decisions recorded yet.', time: g.approvedAt ? fmtWhen(g.approvedAt, market) : '' });
    ui.modal.open({ title: def.label + ' · approval record', description: 'Every decision on this approval, newest first.', body: ui.timeline(items), secondary: 'Close', size: 'md' });
  };
  actions['gate-reopen'] = function (ctx, el) {
    ctx = getCtx(ctx);
    var key = el.getAttribute('data-gate');
    ui.editGuard(ctx, key, { what: lowerFirst(gateDef(key).label), reason: 'Reopened for changes' }).then(function (ok) {
      if (ok) ui.toast({ tone: 'info', title: 'Reopened for changes', text: 'Make your edits, then send it for approval again.' });
    });
  };

  ui.requestChangesSheet = function(ctx,gateKey,opts){
    ctx=getCtx(ctx);opts=opts||{};
    var def=gateDef(gateKey),stage=opts.stage||def.stage||(AIAE.stageByGate&&AIAE.stageByGate(gateKey)||{}).key||ctx.pageKey;
    var topic=opts.topic||def.label||stageLabel(ctx,stage),g=gateState(ctx,gateKey);
    var document={title:topic,stage:stage,targetId:opts.targetId||null,version:opts.version||g.version||ctx.sys.revision&&ctx.sys.revision.working||1,href:opts.href||location.pathname.split('/').pop()+location.search+location.hash};
    if(ui.sheet)ui.sheet.close();
    if(AIAE.shell&&AIAE.shell.openAsk){AIAE.shell.openAsk(true,{mode:'request-changes',gate:gateKey,stage:stage,title:opts.title||'Request changes',topic:topic,document:document,placeholder:opts.placeholder||'Describe what needs to change…',initialMessage:opts.initialMessage||'Describe the changes you would like in '+topic+'. Your request stays linked to this document.',chips:opts.chips||[],onRequest:opts.onRequest,onRecorded:opts.onRecorded});return {close:function(){AIAE.shell.openAsk(false);}};}
  };

  /* Repository baseline: local evidence, numbered project versions and exact named decisions. */
  var baselineUI = { sysId: null, mode: null, selected: null, error: null, base: null };
  var baselineRows = [
    { key: 'readAccess', label: 'Read access' }, { key: 'workingBranch', label: 'Working branch' },
    { key: 'mainProtection', label: 'Main-branch protection' }, { key: 'reviewers', label: 'Configured reviewers' }
  ];
  function baselineLatest(sys) { var list = sys.repo && sys.repo.baselineVersions || []; return list[list.length - 1] || null; }
  function baselineActor(sys, role) { return AIAE.lifecycle.baselineAssignee(sys, role); }
  function baselineSelected(sys) {
    var list = sys.repo && sys.repo.baselineVersions || [], latest = baselineLatest(sys);
    return baselineUI.sysId === sys.id && baselineUI.selected ? list.filter(function (v) { return v.number === baselineUI.selected; })[0] || latest : latest;
  }
  function baselineReset(sys) { if (baselineUI.sysId !== sys.id) baselineUI = { sysId: sys.id, mode: null, selected: null, error: null, base: null }; }
  function baselineEditBase(sys) { var v = baselineLatest(sys); return { projectId:sys.id, number:v ? v.number : 0, basis:JSON.stringify(AIAE.lifecycle.baselineBasis(sys)) }; }
  function baselineEditCurrent(sys) { var base = baselineUI.base, now = baselineEditBase(sys); return !!(base && base.projectId === now.projectId && base.number === now.number && base.basis === now.basis); }
  function baselinePendingEvidence() { var out = {}; baselineRows.forEach(function (r) { out[r.key] = { status: 'pending', note: null, by: null, at: null }; }); return out; }
  function baselineDetails(repo) { return { provider: repo.provider || null, org: repo.org || null, name: repo.name || null, mainBranch: repo.defaultBranch || null, workBranch: repo.workBranch || null, baseRef: repo.baseRef || null, newRepository: !!repo.newRepository }; }
  function baselineNew(sys, details, evidence, by) {
    var repo = sys.repo, list = repo.baselineVersions || (repo.baselineVersions = []), old = list[list.length - 1], number = old ? old.number + 1 : 1;
    var v = { projectId: sys.id, number: number, at: Date.now(), by: by, details: U.clone(details), evidence: U.clone(evidence), basis: U.clone(AIAE.lifecycle.baselineBasis(sys)), signoffs: {}, status: 'pending', verifiedAt: null, verifiedBy: null };
    list.push(v);
    var g = sys.gates && sys.gates.repoBaseline;
    if (g && ['approved', 'awaiting', 'changes-requested', 'invalidated'].indexOf(g.status) !== -1) {
      g.status = 'ready'; g.signoffs = {}; g.approvedBy = null; g.approvedAt = null; g.version = null;
      g.history = g.history || []; g.history.push({ status: 'invalidated', at: v.at, version: number, note: 'Current repository baseline requires new evidence and sign-off.' });
    }
    return v;
  }
  ui.baselineVerified = function (sys) {
    var v = baselineLatest(sys), state = AIAE.lifecycle.baselineState(sys, null), g = sys.gates && sys.gates.repoBaseline;
    return !!(v && state.ok && v.status === 'verified' && g && g.status === 'approved' && g.version === v.number && ['prReviewer', 'techLead'].every(function (role) { return v.signoffs && v.signoffs[role] && v.signoffs[role].by === baselineActor(sys, role) && v.signoffs[role].version === v.number; }));
  };
  ui.baselineChecks = function (sys) {
    var v = baselineLatest(sys);
    return baselineRows.map(function (r) { var e = v && v.evidence && v.evidence[r.key] || {}; return { label: r.label, status: e.status || 'pending', ok: e.status === 'passed', detail: (e.status || 'Pending') + (e.note ? ' · ' + e.note : '') + (e.by ? ' · ' + personName(e.by) : '') + (e.at ? ' · ' + fmtWhen(e.at, sys.market) : '') }; });
  };
  function baselineBody(ctx) {
    var sys = ctx.sys, repo = sys.repo || {}; baselineReset(sys);
    var latest = baselineLatest(sys), selected = baselineSelected(sys), current = !!(latest && selected && latest.number === selected.number), verified = ui.baselineVerified(sys);
    var state = AIAE.lifecycle.baselineState(sys, null), d = selected ? selected.details : baselineDetails(repo), checks = selected ? baselineRows.map(function (r) { var e = selected.evidence && selected.evidence[r.key] || {}; return { label: r.label, status: e.status || 'pending', ok: e.status === 'passed', detail: (e.status || 'Pending') + (e.note ? ' · ' + e.note : '') + (e.by ? ' · ' + personName(e.by) : '') + (e.at ? ' · ' + fmtWhen(e.at, sys.market) : '') }; }) : ui.baselineChecks(sys);
    var reviewers = ['prReviewer', 'techLead'].map(function (role) { var id = baselineActor(sys, role); return { role: role, label: role === 'prReviewer' ? 'Repository Owner' : 'Technical Lead', id: id }; });
    if (ctx.sim === 'loading') return h`<div class="c-baseline" role="status">Loading baseline · simulated state${ui.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'error' || ctx.sim === 'empty') return h`<div class="c-baseline" role="status"><p>${ctx.sim === 'error' ? 'Baseline loading error' : 'No baseline data'} · simulated state. Saved records are unchanged.</p>${ui.button({ label: 'Return to saved baseline', variant: 'primary', action: 'baseline-retry' })}</div>`;
    if (AIAE.repositoryBaselineRequired === false) return h`<div class="c-baseline" data-baseline-project="${sys.id}">${ui.baselineStatus(sys)}<p>Repository baseline verification is optional for this prototype.</p>${ui.dl([{label:'Repository',value:d.org && d.name ? d.org+'/'+d.name : 'Not recorded'},{label:'Working branch',value:d.workBranch || 'Not recorded'},{label:'Base reference',value:d.baseRef || 'Not recorded'}])}<div class="c-baseline__actions">${ui.button({label:'Done',variant:'primary',action:'baseline-dismiss'})}</div></div>`;
    var editDetails = baselineUI.mode === 'details' && current || baselineUI.mode === 'details' && !selected;
    var editEvidence = baselineUI.mode === 'evidence' && current;
    var versions = repo.baselineVersions || [];
    return h`<div class="c-baseline" data-baseline-project="${sys.id}">
      <p class="c-baseline__sub">Record the repository reference, check evidence and required reviews. Connection and evidence are local records; no remote access test runs here.</p>
      ${baselineUI.error ? h`<p class="c-baseline__error" role="alert">${baselineUI.error}</p>` : ''}
      ${repo.status !== 'connected' ? h`<p class="c-baseline__connect"><span>Connection: not recorded</span>${current || !selected ? ui.button({ label: 'Use sample connection', variant: 'secondary', size: 'sm', action: 'baseline-connect' }) : ''}</p>` : h`<p class="c-baseline__sub">Sample connection stored locally. Read access still needs human-recorded evidence.</p>`}
      ${versions.length > 1 ? h`<label class="c-label" for="baseline-version">Baseline version</label><select id="baseline-version" class="c-select" data-action="baseline-version">${versions.map(function (v) { return h`<option value="${v.number}"${raw(selected && selected.number === v.number ? ' selected' : '')}>Version ${v.number} · ${v.status}</option>`; })}</select>` : ''}
      ${selected ? h`<p class="c-baseline__sub">Version ${selected.number} · ${selected.status} · saved by ${personName(selected.by)} ${selected.at ? fmtWhen(selected.at, sys.market) : ''}${!current ? ' · historical record' : ''}</p>` : repo.baseline ? h`<section class="c-baseline__section"><h3>Previous baseline record</h3><p>Evidence and reviewer decisions were not stored with this record.</p>${ui.dl([{ label:'Recorded version', value:repo.baseline.version || 'Not recorded' },{ label:'Recorded branch', value:repo.baseline.branch || 'Not recorded' },{ label:'Recorded protection', value:repo.baseline.mainProtected === undefined ? 'Not recorded' : repo.baseline.mainProtected ? 'Yes' : 'No' },{ label:'Recorded reviewer', value:repo.baseline.verifiedBy ? personName(repo.baseline.verifiedBy) : 'Not recorded' },{ label:'Recorded time', value:repo.baseline.verifiedAt ? fmtWhen(repo.baseline.verifiedAt, sys.market) : 'Not recorded' }])}</section>` : ''}
      ${editDetails ? h`<div class="c-baseline__edit" data-baseline-details><h3>Baseline details</h3>${['provider','org','name','mainBranch','workBranch','baseRef'].map(function (key) { return ui.input({ name: 'baseline-' + key, label: ({ provider:'Provider',org:'Organisation',name:'Repository',mainBranch:'Main branch',workBranch:'Working branch',baseRef:'Exact base commit or reference' })[key], value: d[key] || '' }); })}<label class="c-baseline__check"><input type="checkbox" name="baseline-newRepository"${raw(d.newRepository ? ' checked' : '')}> New repository - no commit yet</label><div class="c-baseline__actions">${ui.button({ label: 'Save details', variant: 'primary', action: 'baseline-details-save' })}${ui.button({ label: 'Cancel', variant: 'tertiary', action: 'baseline-cancel' })}</div></div>` : h`<section class="c-baseline__section"><h3>${selected ? 'Baseline details' : 'Current repository configuration'}</h3>${ui.dl([{ label:'Repository', value: d.org && d.name ? d.org + '/' + d.name : 'Not recorded' },{ label:'Provider', value:d.provider || 'Not recorded' },{ label:'Main branch', value:d.mainBranch || 'Not recorded' },{ label:'Working branch', value:d.workBranch || 'Not recorded' },{ label:'Base', value:d.newRepository ? 'New repository - no commit yet' : d.baseRef || 'Not recorded' }])}${current || !selected ? ui.button({ label: 'Edit details', variant: 'secondary', size: 'sm', action: 'baseline-details-edit' }) : ''}</section>`}
      ${selected && !editEvidence ? h`<section class="c-baseline__section"><h3>Recorded review evidence</h3>${ui.checklist(checks)}${current ? ui.button({ label: 'Record evidence', variant: 'secondary', size: 'sm', action: 'baseline-evidence-edit' }) : ''}</section>` : ''}
      ${editEvidence ? h`<div class="c-baseline__edit" data-baseline-evidence><h3>Record review evidence</h3><p>These are human-recorded local checks, not tool results.</p>${baselineRows.map(function (r) { var e = selected.evidence && selected.evidence[r.key] || {}; return h`<div class="c-baseline__evidence"><strong>${r.label}</strong><select class="c-select" name="baseline-status-${r.key}" aria-label="${r.label} status">${['pending','passed','failed'].map(function (status) { return h`<option value="${status}"${raw((e.status || 'pending') === status ? ' selected' : '')}>${status[0].toUpperCase() + status.slice(1)}</option>`; })}</select>${ui.input({ name:'baseline-note-' + r.key, label:r.label + ' evidence or note', value:e.note || '' })}</div>`; })}<div class="c-baseline__actions">${ui.button({ label:'Save evidence', variant:'primary', action:'baseline-evidence-save' })}${ui.button({ label:'Cancel', variant:'tertiary', action:'baseline-cancel' })}</div></div>` : ''}
      <div class="c-baseline__roles"><strong>Required reviewers</strong>${reviewers.map(function (r) { var signed = selected && selected.signoffs && selected.signoffs[r.role], assigned = r.id ? personName(r.id) : 'Not assigned'; return h`<p>${r.label}: ${assigned}${signed ? ' · signed by ' + personName(signed.by) + ' for Version ' + signed.version : ' · waiting'}</p>`; })}</div>
      ${current && !verified && !state.ok ? h`<p class="c-baseline__error">${state.reasons.join(' ')}</p>` : ''}
      ${latest && !current ? '' : latest && !state.ok && JSON.stringify(latest.basis) !== JSON.stringify(AIAE.lifecycle.baselineBasis(sys)) ? ui.button({ label:'Refresh from current project', variant:'secondary', action:'baseline-refresh' }) : ''}
      ${!AIAE.prototypeApprovalsOpen && current && state.ok && !verified ? h`<div class="c-baseline__actions">${reviewers.map(function (r) { return ctx.user && AIAE.canApproveAs(ctx.user.id, r.id) && !(selected.signoffs || {})[r.role] ? ui.button({ label:'Sign as ' + r.label, variant:'primary', action:'baseline-sign', data:{ role:r.role, version:selected.number } }) : ''; })}${selected.status === 'awaiting' ? h`<span>Waiting for ${reviewers.filter(function (r) { return !(selected.signoffs || {})[r.role]; }).map(function (r) { return r.label + ' (' + (r.id ? personName(r.id) : 'not assigned') + ')'; }).join(' and ')}</span>` : ''}</div>` : ''}
      ${current && verified ? h`<p class="c-baseline__locked">${icon('lock', { size:14 })} Verified Version ${selected.number} by ${personName(selected.verifiedBy)} · ${fmtWhen(selected.verifiedAt, sys.market)}</p>` : ''}
      <div class="c-baseline__actions">${current || !selected ? ui.button({label:'Request changes',variant:'secondary',action:'baseline-request-changes'}) : ''}${current && !verified ? ui.button({label:'Approve',variant:'approve',action:'baseline-approve-all',data:{version:selected.number},disabled:!state.ok||!ctx.user,disabledReason:state.reasons[0]}) : ''}${current && verified ? ui.button({ label:'Continue to Requirements', variant:'primary', action:'baseline-continue' }) : ''}</div>
    </div>`;
  }
  ui.baselineStatus = function (sys) {
    var v = baselineLatest(sys);
    if (ui.baselineVerified(sys)) return ui.statusChip({ label: 'Verified', tone: 'success', icon: 'check-circle' });
    if (AIAE.repositoryBaselineRequired === false) return ui.statusChip({ label: 'Optional', tone: 'neutral' });
    if (v && Object.keys(v.evidence || {}).some(function (key) { return v.evidence[key].status === 'failed'; })) return ui.statusChip({ label: 'Failed check', tone: 'danger', icon: 'alert-circle' });
    if (v && v.status === 'awaiting' && AIAE.lifecycle.baselineState(sys, null).ok) return ui.statusChip({ label: 'Waiting for reviewer', tone: 'warning', icon: 'alert-circle' });
    return ui.statusChip({ label: 'Pending review', tone: 'warning', icon: 'alert-circle' });
  };
  ui.baselineSheet = function (ctx) {
    ctx = getCtx(ctx);
    if (!ctx.sys) return null;
    var open = document.querySelector('dialog.c-baseline-sheet');
    if (open) return null;
    return ui.sheet.open({
      title: 'Repository baseline', description: 'Record the repository reference, check evidence and required reviews.', width: 560, className: 'c-baseline-sheet', tour: 'repo-baseline-sheet',
      body: baselineBody(ctx)
    });
  };
  function refreshBaselineSheet() {
    var d = document.querySelector('dialog.c-baseline-sheet .c-overlay__body');
    var ctx = getCtx();
    if (d && ctx.sys) d.innerHTML = String(baselineBody(ctx));
  }
  actions['open-repo-baseline'] = function (ctx) { ui.baselineSheet(ctx); };
  actions['baseline-connect'] = function (ctx) {
    ctx = getCtx(ctx);
    ui.mutateSys(ctx, 'Use sample repository connection', function (sys) {
      sys.repo.status = 'connected';
      sys.repo.connectedAt = Date.now();
      if (AIAE.lifecycle && AIAE.lifecycle.audit) AIAE.lifecycle.audit(sys, Date.now(), { type: 'human', id: ctx.user && ctx.user.id || null }, 'recorded', 'context', 'Sample repository connection recorded locally; remote access not tested.');
    });
    ui.toast({ tone: 'info', title: 'Sample connection saved', text: 'This records local configuration. Review evidence is still required.' });
    refreshBaselineSheet();
  };
  function baselineForm() { var d = document.querySelector('dialog.c-baseline-sheet'); return d && d.querySelector('form.c-overlay__form'); }
  function baselineData() { var form = baselineForm(); return form ? new FormData(form) : null; }
  function baselineAlert(text) { baselineUI.error = text; var root = document.querySelector('dialog.c-baseline-sheet .c-baseline'); if (!root) return; var p = root.querySelector('.c-baseline__error[role="alert"]'); if (!p) { p = document.createElement('p'); p.className = 'c-baseline__error'; p.setAttribute('role','alert'); root.insertBefore(p, root.children[1] || null); } p.textContent = text; }
  actions['baseline-details-edit'] = function (ctx) { ctx = getCtx(ctx); baselineReset(ctx.sys); baselineUI.mode = 'details'; baselineUI.base = baselineEditBase(ctx.sys); baselineUI.error = null; refreshBaselineSheet(); };
  actions['baseline-evidence-edit'] = function (ctx) { ctx = getCtx(ctx); baselineReset(ctx.sys); if (baselineSelected(ctx.sys) !== baselineLatest(ctx.sys)) return; baselineUI.mode = 'evidence'; baselineUI.base = baselineEditBase(ctx.sys); baselineUI.error = null; refreshBaselineSheet(); };
  actions['baseline-cancel'] = function () { baselineUI.mode = null; baselineUI.base = null; baselineUI.error = null; refreshBaselineSheet(); };
  actions['baseline-version'] = function (ctx, el) { ctx = getCtx(ctx); baselineReset(ctx.sys); baselineUI.selected = Number(el.value); baselineUI.mode = null; baselineUI.base = null; baselineUI.error = null; refreshBaselineSheet(); };
  actions['baseline-details-save'] = function (ctx) {
    ctx = getCtx(ctx); var data = baselineData(), latest = baselineLatest(ctx.sys);
    if (!data || !ctx.user || !ctx.user.id || baselineUI.mode !== 'details' || baselineSelected(ctx.sys) !== latest && latest) return;
    if (!baselineEditCurrent(ctx.sys)) { baselineAlert('This edit is stale. Cancel and reopen the latest baseline details.'); return; }
    var d = { provider:String(data.get('baseline-provider') || '').trim(), org:String(data.get('baseline-org') || '').trim(), name:String(data.get('baseline-name') || '').trim(), mainBranch:String(data.get('baseline-mainBranch') || '').trim(), workBranch:String(data.get('baseline-workBranch') || '').trim(), baseRef:String(data.get('baseline-baseRef') || '').trim() || null, newRepository:data.has('baseline-newRepository') };
    if (!d.provider || !d.org || !d.name || !d.mainBranch || !d.workBranch || (!d.baseRef && !d.newRepository) || d.baseRef && d.newRepository) { baselineAlert('Record repository identity and both branches, then choose an exact base reference or New repository - no commit yet.'); return; }
    if (latest && JSON.stringify(latest.details) === JSON.stringify(d) && JSON.stringify(latest.basis) === JSON.stringify(AIAE.lifecycle.baselineBasis(ctx.sys))) { baselineUI.mode = null; refreshBaselineSheet(); return; }
    ui.mutateSys(ctx, 'Save repository baseline details', function (sys) {
      var repo = sys.repo;
      repo.provider = d.provider; repo.org = d.org; repo.name = d.name; repo.defaultBranch = d.mainBranch; repo.workBranch = d.workBranch; repo.baseRef = d.newRepository ? null : d.baseRef; repo.newRepository = d.newRepository;
      baselineNew(sys, baselineDetails(repo), baselinePendingEvidence(), ctx.user.id);
    });
    baselineUI.mode = null; baselineUI.base = null; baselineUI.selected = null; baselineUI.error = null; refreshBaselineSheet();
  };
  actions['baseline-evidence-save'] = function (ctx) {
    ctx = getCtx(ctx); var data = baselineData(), old = baselineLatest(ctx.sys);
    if (!data || !old || baselineUI.mode !== 'evidence' || baselineSelected(ctx.sys) !== old || !ctx.user || !ctx.user.id) return;
    if (!baselineEditCurrent(ctx.sys)) { baselineAlert('This edit is stale. Cancel and reopen evidence for the latest baseline.'); return; }
    if (JSON.stringify(old.basis) !== JSON.stringify(AIAE.lifecycle.baselineBasis(ctx.sys))) { baselineAlert('Project inputs changed. Refresh from the current project before recording evidence.'); return; }
    var evidence = U.clone(old.evidence || baselinePendingEvidence()), changed = false, now = Date.now();
    baselineRows.forEach(function (r) { var status = String(data.get('baseline-status-' + r.key) || 'pending'), note = String(data.get('baseline-note-' + r.key) || '').trim(), prev = evidence[r.key] || {}; if (status !== prev.status || note !== (prev.note || '')) { evidence[r.key] = { status:status, note:note || null, by:ctx.user.id, at:now }; changed = true; } });
    if (baselineRows.some(function (r) { var e = evidence[r.key]; return ['pending','passed','failed'].indexOf(e.status) === -1 || e.status === 'passed' && !e.note; })) { baselineAlert('Passed checks require supporting evidence text. Choose Pending or Failed for unresolved checks.'); return; }
    if (!changed) { baselineUI.mode = null; refreshBaselineSheet(); return; }
    ui.mutateSys(ctx, 'Save repository baseline evidence', function (sys) { baselineNew(sys, U.clone(old.details), evidence, ctx.user.id); });
    baselineUI.mode = null; baselineUI.base = null; baselineUI.selected = null; baselineUI.error = null; refreshBaselineSheet();
  };
  actions['baseline-refresh'] = function (ctx) {
    ctx = getCtx(ctx); if (!ctx.user || !ctx.user.id) return;
    ui.mutateSys(ctx, 'Refresh repository baseline inputs', function (sys) { baselineNew(sys, baselineDetails(sys.repo), baselinePendingEvidence(), ctx.user.id); });
    baselineUI.selected = null; baselineUI.mode = null; baselineUI.base = null; baselineUI.error = null; refreshBaselineSheet();
  };
  actions['baseline-approve-all']=function(ctx,el){var roles=AIAE.prototypeApprovalsOpen?AIAE.lifecycle.pendingRoles(ctx.sys,'repoBaseline'):[AIAE.lifecycle.canApprove(ctx.sys,'repoBaseline',ctx.user).role];roles.forEach(function(role){actions['baseline-sign'](ctx,{dataset:{role:role,version:el.dataset.version}});});};
  actions['baseline-sign'] = function (ctx, el) {
    ctx = getCtx(ctx); var role = el.dataset.role, number = Number(el.dataset.version), id = ctx.user && ctx.user.id, sys = ctx.sys, state = AIAE.lifecycle.baselineState(sys, id, role);
    if (!id || ['prReviewer','techLead'].indexOf(role) === -1 || !state.current || state.current.number !== number || baselineSelected(sys) !== state.current || !state.ok || ui.baselineVerified(sys)) { ui.toast({ tone:'warning', text:state.reasons[0] || 'Select the current baseline and a pending named role.' }); return; }
    var result;
    ui.mutateSys(ctx, 'Sign repository baseline Version ' + number, function (s) {
      var check = AIAE.lifecycle.baselineState(s, id, role), v = check.current;
      if (!check.ok || !v || v.number !== number || v.projectId !== s.id) return;
      result = AIAE.lifecycle.approve(s, 'repoBaseline', { by:id, role:role, baselineVersion:number, requestOthers:false });
      if (!result || !result.ok) return;
      ['prReviewer', 'techLead'].forEach(function (r) { if (s.gates.repoBaseline.signoffs[r]) v.signoffs[r] = U.clone(s.gates.repoBaseline.signoffs[r]); });
      v.status = result.approved ? 'verified' : 'awaiting';
      if (result.approved) {
        v.verifiedAt = s.gates.repoBaseline.approvedAt; v.verifiedBy = id;
        s.repo.baseline = { verifiedAt:v.verifiedAt, verifiedBy:id, version:number, projectId:s.id, details:U.clone(v.details), evidence:U.clone(v.evidence), signoffs:U.clone(v.signoffs), basis:U.clone(v.basis) };
      }
    });
    ui.toast(result && result.ok ? { tone:'success', title:result.approved ? 'Repository baseline verified' : 'Sign-off recorded', text:result.approved ? 'Use Continue to Requirements when ready.' : 'Waiting for the remaining named reviewer.' } : { tone:'warning', title:'Sign-off not recorded', text:result && result.reason || 'Review the current baseline evidence and assigned role.' });
    if(result&&result.approved)ui.advanceAfterApproval(ctx,'repoBaseline');else refreshBaselineSheet();
  };
  actions['baseline-request-review'] = function (ctx) { ctx = getCtx(ctx); var v = baselineLatest(ctx.sys); if (!v || !ctx.user || !ctx.user.id) return; ui.mutateSys(ctx, 'Request repository baseline review', function (sys) { sys.repo.baselineReviewRequest = { version:v.number, by:ctx.user.id, to:{ prReviewer:baselineActor(sys,'prReviewer'), techLead:baselineActor(sys,'techLead') }, at:Date.now() }; }); ui.toast({ tone:'info', text:'Review request recorded locally. No sign-off was added.' }); refreshBaselineSheet(); };
  actions['baseline-request-changes'] = function (ctx) { ui.requestChangesSheet(getCtx(ctx),'repoBaseline',{topic:'Repository baseline',version:(baselineSelected(ctx.sys)||{}).number}); };
  actions['baseline-dismiss'] = function () { ui.sheet.close(); };
  actions['baseline-continue'] = function (ctx) { ctx = getCtx(ctx); if (AIAE.repositoryBaselineRequired===false) {ui.sheet.close();return;} if (!ctx.sys || !ui.baselineVerified(ctx.sys)) { ui.toast({ tone:'warning', text:'Verify the current repository baseline before continuing.' }); refreshBaselineSheet(); return; } window.location.href = AIAE.nav.stageHref(ctx.sys, 'requirements'); };
  actions['baseline-retry'] = function (ctx) { ctx = getCtx(ctx); if (AIAE.nav && AIAE.nav.setView) AIAE.nav.setView(ctx.view || '', { sim:null }); refreshBaselineSheet(); };

  ui.editGuard = function (ctx, gateKey, opts) {
    ctx = getCtx(ctx);
    opts = opts || {};
    var lc = L(ctx);
    if (!lc || typeof lc.impactOf !== 'function' || !ctx.sys) return Promise.resolve(true);
    var impact;
    try { impact = lc.impactOf(ctx.sys, gateKey) || {}; } catch (e) { console.error('AIAE: impactOf failed', e); return Promise.resolve(true); }
    var gates = toArr(impact.gates);
    var arts = toArr(impact.artifacts);
    if (!gates.length && !impact.revisionBump) return Promise.resolve(true);
    var what = opts.what || lowerFirst(gateDef(gateKey).label);
    var market = ctx.sys.market;
    var working = impact.working || (ctx.sys.revision && ctx.sys.revision.working) || 1;
    var list = gates.map(function (gt) {
      var gd = gateDef(gt.key);
      var by = gt.approvedBy ? personName(gt.approvedBy, ctx) : (gt.approvedByName || '');
      return h`<strong>${gt.label || gd.label}</strong>${gt.version ? ' · Version ' + gt.version : ''}${by ? ' — ' + (gt.status === 'awaiting' ? 'signed by ' : 'approved by ') + by : ''}${gt.at ? ' · ' + U.fmtDate(gt.at, market) : ''}`;
    });
    var body = h`<p>${gates.length ? h`Editing ${what} changes work that people already approved. ${gates.length === 1 ? 'This approval' : 'These ' + gates.length + ' approvals'} will be cleared and must be given again.` : h`Editing ${what} starts a new version.`}</p>
      ${gates.length ? h`<div class="c-impact"><span class="c-impact__title">${icon('alert-triangle')}${U.plural(gates.length, 'approval')} will be cleared</span><ul class="c-impact__list">${list.map(function (it) { return h`<li>${icon('corner-down-right', { size: 14 })}<span>${it}</span></li>`; })}</ul></div>` : ''}
      ${impact.revisionBump ? h`<div class="c-impact" data-tone="info"><span class="c-impact__title">${icon('info')}Versions</span><ul class="c-impact__list"><li>${icon('corner-down-right', { size: 14 })}<span>Version ${working} stays in use. Your edits go into Version ${working + 1}.</span></li></ul></div>` : ''}
      <p class="c-help">${arts.length ? 'Marked out of date until AIAE refreshes them: ' + arts.join(', ') + '. ' : ''}Earlier approvals are not affected.</p>`;
    return ui.confirm({
      title: gates.length ? 'Clear ' + U.plural(gates.length, 'approval') + ' and edit?' : 'Start a new version?',
      body: body,
      confirmLabel: gates.length ? 'Clear approvals and edit' : 'Start Version ' + (working + 1), tone: gates.length ? 'danger' : 'primary', size: 'md'
    }).then(function (ok) {
      if (!ok) return false;
      if (opts.invalidate !== false && typeof lc.invalidate === 'function') {
        mutate(ctx, 'Edit ' + what, function (sys) { lc.invalidate(sys, gateKey, opts.reason || ('Edited ' + what)); });
      }
      if (AIAE.a11y) AIAE.a11y.announce(gates.length ? U.plural(gates.length, 'approval') + ' cleared' : 'New version started');
      return true;
    });
  };

  /* ============================================================ enhancement & delegated (non-click) behaviour */
  function enhance(root) {
    root = root || document;
    Array.prototype.forEach.call(root.querySelectorAll('[data-c-tabs]:not([data-c-ready])'), initTabs);
    Array.prototype.forEach.call(root.querySelectorAll('input[data-indeterminate]'), function (el) { el.indeterminate = true; el.removeAttribute('data-indeterminate'); });
    Array.prototype.forEach.call(root.querySelectorAll('[data-c-seg]:not([data-c-ready])'), function (el) {
      el.setAttribute('data-c-ready', '');
      if (AIAE.a11y) AIAE.a11y.rovingTabindex(el, '.c-segmented__item', { orientation: 'horizontal', activate: function (item) { if (item.getAttribute('aria-disabled') !== 'true') item.click(); } });
    });
  }
  ui.mount = enhance;
  var enhanceQueued = false;
  function queueEnhance() {
    if (enhanceQueued) return;
    enhanceQueued = true;
    requestAnimationFrame(function () { enhanceQueued = false; enhance(document); });
  }
  if (window.MutationObserver) {
    var mo = new MutationObserver(function (muts) {
      for (var i = 0; i < muts.length; i++) if (muts[i].addedNodes && muts[i].addedNodes.length) { queueEnhance(); return; }
    });
    mo.observe(document.documentElement, { childList: true, subtree: true });
  }
  document.addEventListener('DOMContentLoaded', function () { enhance(document); });

  /* The core dispatcher ignores aria-disabled controls, so explain-why clicks are handled here. */
  document.addEventListener('click', function (ev) {
    var el = ev.target && ev.target.closest ? ev.target.closest('[aria-disabled="true"][data-action]') : null;
    if (!el) return;
    var act = el.getAttribute('data-action');
    if (act !== 'disabled-reason' && act !== 'popover-blockers') return;
    ev.preventDefault();
    actions[act](getCtx(), el, ev);
  });
  document.addEventListener('change', function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    var q = t.closest('.c-question');
    if (q) updateQuestion(q);
    if (t.matches('select[data-picker]')) {
      var opt = t.options[t.selectedIndex];
      var av = t.parentNode.querySelector('.c-avatar');
      if (av && opt) { av.textContent = opt.getAttribute('data-initials') || ''; av.setAttribute('data-tint', opt.getAttribute('data-tint') || '0'); }
    }
    if (t.matches('.c-numstep__input')) syncNum(t);
    if (t.matches('.c-dropzone input[type="file"]')) { fireDrop(t.closest('.c-dropzone'), t.files); t.value = ''; }
  });
  document.addEventListener('input', function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    var q = t.closest('.c-question');
    if (q && (t.matches('.c-question__other input') || t.matches('textarea'))) updateQuestion(q);
    if (t.matches('.c-numstep__input')) syncNum(t);
  });
  function zoneOf(ev) { return ev.target && ev.target.closest ? ev.target.closest('.c-dropzone') : null; }
  document.addEventListener('dragenter', function (ev) { var z = zoneOf(ev); if (z) { ev.preventDefault(); z.classList.add('is-dragover'); } });
  document.addEventListener('dragover', function (ev) { var z = zoneOf(ev); if (z) { ev.preventDefault(); if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy'; z.classList.add('is-dragover'); } });
  document.addEventListener('dragleave', function (ev) { var z = zoneOf(ev); if (z && !z.contains(ev.relatedTarget)) z.classList.remove('is-dragover'); });
  document.addEventListener('drop', function (ev) {
    var z = zoneOf(ev);
    if (!z) return;
    ev.preventDefault();
    z.classList.remove('is-dragover');
    fireDrop(z, ev.dataTransfer && ev.dataTransfer.files);
  });
  window.addEventListener('dragover', function (ev) { if (!zoneOf(ev)) { /* keep browser from opening dropped files outside zones */ ev.preventDefault(); } });
  window.addEventListener('drop', function (ev) { if (!zoneOf(ev)) ev.preventDefault(); });
})();
