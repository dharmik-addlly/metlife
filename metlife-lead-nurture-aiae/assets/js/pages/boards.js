/* AIAE Lead Nurturing — pages/boards.js. Azure Boards (owner: package B6).
 * Its own section in the lifecycle rail, not part of Build. Views: board (default) and work-items.
 * The tickets are the things people have to do at each stage (data/boards.js); drag a card to move it.
 * Styled after Azure DevOps: blue header, coloured work item type squares, state dots, the work item form.
 * Sample view only: nothing here calls Azure. ?sg= filters by stage, ?state= by state (list). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;

  var WI_ICON = { 'User story': 'book', Task: 'check-square', Bug: 'bug', Feature: 'flag' };
  var WI_TYPE = { 'User story': 'story', Task: 'task', Bug: 'bug', Feature: 'feature' };
  var WI_STATES = ['To Do', 'In Progress', 'Review', 'Closed'];
  function slug(state) { return String(state).toLowerCase().replace(/\s+/g, '-'); }

  function ui() { return AIAE.ui; }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (s) { fn(s.systems[ctx.sys.id]); }); }
  function snapshot(ctx) { return AIAE.boards ? AIAE.boards.snapshot(ctx.sys) : null; }
  function ts(t) { return t ? U.relTime(t) : '—'; }
  function view(ctx) { return ctx.view === 'work-items' ? 'work-items' : 'board'; }

  function wiIcon(R, it, size) {
    return h`<span class="p-az-type p-az-type--${WI_TYPE[it.type]}" title="${it.type}" role="img" aria-label="${it.type}">${R.icon(WI_ICON[it.type], { size: size || 12 })}</span>`;
  }
  function wiState(it) {
    return h`<span class="p-az-state" data-state="${slug(it.state)}"><span class="p-az-state__dot" aria-hidden="true"></span>${it.state}</span>`;
  }
  function wiWho(R, a, o) {
    var p = a.kind === 'agent' ? { name: 'AIAE' } : (AIAE.person(a.id) || { name: 'Unassigned' });
    return h`<span class="p-az-who">${R.avatar(a.kind === 'agent' ? 'ai' : a.id, { size: 24, decorative: true })}${o && o.short ? '' : h`<span class="p-az-who__name">${p.name}</span>`}</span>`;
  }
  function wiAssignees(R, list) {
    var l = (list || []).filter(function (a) { return a && a.id; });
    if (!l.length) return h`<span class="p-az-muted">Unassigned</span>`;
    return h`<span class="p-az-whos">${l.map(function (a) { return wiWho(R, a); })}</span>`;
  }
  function wiTags(it) { return (it.tags || []).map(function (t) { return h`<span class="p-az-tag">${t}</span>`; }); }
  function stageChip(it) { return h`<span class="p-az-stage">${it.stageLabel}</span>`; }
  function areaPath(ctx, snap, it) { return snap.space.split(' · ')[0] + '\\' + (it ? it.stageLabel : ctx.sys.shortName || ctx.sys.name); }

  /* ------------------------------------------------------------ work item form */
  function drawer(ctx, snap, it) {
    var R = ui();
    var src = it.source || {};
    var srcHref = src.page && src.view ? ctx.nav.href(src.page, { sys: ctx.sys.id, view: src.view }) : null;
    var branch = (ctx.sys.repo || {}).workBranch || 'aiae/' + ctx.sys.id;
    var history = [];
    if (it.changedAt || it.moved) history.push({ icon: it.moved ? 'user' : 'refresh', who: it.moved ? 'A person' : 'AIAE', what: 'State changed to ', strong: it.state, why: it.why, at: it.changedAt });
    else history.push({ icon: 'info', who: 'AIAE', what: 'Current state: ', strong: it.state, why: it.why, at: null });
    history.push({ icon: 'plus', who: 'AIAE', what: 'Created this ' + it.type.toLowerCase() + ' for you', why: 'The ' + it.stageLabel + ' stage opened, and this needs a person.', at: it.created });
    return R.modal.open({
      title: it.type + ' ' + it.id, icon: 'azure', size: 'lg',
      description: 'Azure Boards · sample view for this walkthrough',
      secondary: { label: 'Close' },
      body: h`<div class="p-az-form">
        <div class="p-az-form__title">${wiIcon(R, it, 14)}<span class="p-az-form__id">${it.id}</span><h3>${it.title}</h3></div>
        <div class="p-az-form__fields">
          <div class="p-az-field"><span class="p-az-field__l">State</span>${wiState(it)}</div>
          <div class="p-az-field"><span class="p-az-field__l">Assigned to</span>${wiAssignees(R, it.assignees)}</div>
          <div class="p-az-field"><span class="p-az-field__l">Iteration</span><span>${it.iteration}</span></div>
          <div class="p-az-field"><span class="p-az-field__l">Area</span><code>${areaPath(ctx, snap, it)}</code></div>
        </div>
        <div class="p-az-form__cols">
          <div class="p-az-form__main">
            <section class="p-az-sec"><h4>Description</h4><p>${it.body}</p></section>
            ${(it.reqs || []).length ? h`<section class="p-az-sec"><h4>Approved requirements</h4><div class="p-az-chips">${it.reqs.map(function (r) { return R.reqChip(r); })}</div></section>` : ''}
            <section class="p-az-sec"><h4>History</h4>
              <ol class="p-az-hist">${history.map(function (e) {
                return h`<li><span class="p-az-hist__ico" aria-hidden="true">${R.icon(e.icon, { size: 12 })}</span><div><p><strong>${e.who}</strong> ${e.what}${e.strong ? h`<strong>${e.strong}</strong>` : ''}</p><p class="p-az-muted">${e.why}</p></div><span class="p-az-muted">${ts(e.at)}</span></li>`;
              })}</ol>
            </section>
          </div>
          <aside class="p-az-form__side">
            ${it.moved ? h`<section class="p-az-sec"><h4>Moved by hand</h4><p>This ticket stays in <strong>${it.state}</strong> whatever the approvals do.</p>${R.button({ label: 'Follow approvals again', variant: 'secondary', size: 'sm', icon: 'refresh', action: 'p-boards-view-auto', data: { id: it.id } })}</section>` : ''}
            <section class="p-az-sec"><h4>Development</h4>
              <p class="p-az-dev">${R.icon('git-branch', { size: 14 })}<span>Branch <code>${branch}</code></span></p>
              <p class="p-az-muted">Azure Repos · linked by <code>#${it.id}</code> in the commit message.</p>
            </section>
            ${(it.tags || []).length ? h`<section class="p-az-sec"><h4>Tags</h4><div class="p-az-chips">${wiTags(it)}</div></section>` : ''}
            ${src.label ? h`<section class="p-az-sec"><h4>Where to do it</h4><p>${src.label}</p>${srcHref ? h`<a class="c-btn c-btn--secondary c-btn--sm" href="${srcHref}"><span>Open it in AIAE</span>${R.icon('arrow-right', { size: 14 })}</a>` : ''}</section>` : ''}
          </aside>
        </div>
        <div class="p-az-url"><code>${it.href}</code>${R.button({ label: 'Copy link', variant: 'secondary', size: 'sm', icon: 'link', action: 'p-boards-view-copy', data: { url: it.href } })}</div>
        <p class="p-az-muted">Sample link. In the delivered system the ticket opens in the live Azure DevOps project; nothing here sends a request to Azure.</p>
      </div>`
    });
  }

  /* ------------------------------------------------------------ list and board */
  function row(ctx, R, it) {
    return h`<tr class="p-az-row" data-state="${slug(it.state)}">
      <td class="p-az-row__id"><button type="button" class="p-az-link" data-action="p-boards-open" data-id="${it.id}" aria-label="Open ${it.type} ${it.id}">${it.id}</button></td>
      <td class="p-az-row__title"><span class="p-az-row__titlein">${wiIcon(R, it)}<button type="button" class="p-az-link p-az-link--title" data-action="p-boards-open" data-id="${it.id}">${it.title}</button></span></td>
      <td>${wiAssignees(R, it.assignees)}</td>
      <td>${wiState(it)}</td>
      <td>${stageChip(it)}</td>
      <td><span class="p-az-row__tags">${wiTags(it)}</span></td>
      <td class="p-az-muted">${ts(it.changedAt)}</td>
      <td class="p-az-row__open"><button type="button" class="p-az-ext" data-action="p-boards-open" data-id="${it.id}" aria-label="Open work item ${it.id} details">${R.icon('external', { size: 14 })}</button></td>
    </tr>`;
  }
  function table(ctx, R, items) {
    if (!items.length) return h`<p class="p-az-empty">No work items match.</p>`;
    return h`<div class="p-az-tablewrap" data-tour="boards-list"><table class="p-az-table" aria-label="Work items">
      <thead><tr><th scope="col">ID</th><th scope="col">Title</th><th scope="col">Assigned to</th><th scope="col">State</th><th scope="col">Stage</th><th scope="col">Tags</th><th scope="col">Changed</th><th scope="col"><span class="sr-only">Details</span></th></tr></thead>
      <tbody>${items.map(function (it) { return row(ctx, R, it); })}</tbody>
    </table></div>`;
  }
  function kanban(ctx, R, items) {
    return h`<div class="p-az-board" data-tour="boards-board" aria-label="Board">${WI_STATES.map(function (col) {
      var colItems = items.filter(function (i) { return i.state === col; });
      return h`<section class="p-az-col" data-state="${slug(col)}" data-drop="${col}" aria-label="${col}">
        <header class="p-az-col__head"><span class="p-az-col__name">${col}</span><span class="p-az-col__n">${colItems.length}</span></header>
        <div class="p-az-col__body">${colItems.length ? colItems.map(function (it) {
          return h`<div role="button" tabindex="0" draggable="true" class="p-az-card p-az-card--${WI_TYPE[it.type]}" data-action="p-boards-open" data-id="${it.id}" data-card="${it.id}" aria-label="${it.type} ${it.id}: ${it.title}. State ${it.state}. Press Enter to open, or the left and right arrow keys to move it to another column.">
            <span class="p-az-card__title">${it.title}</span>
            <span class="p-az-card__who">${wiAssignees(R, it.assignees)}</span>
            <span class="p-az-card__foot">${wiIcon(R, it)}<span class="p-az-card__id">${it.id}</span>${stageChip(it)}${wiState(it)}</span>
            ${(it.tags || []).length || it.moved ? h`<span class="p-az-card__tags">${wiTags(it)}${it.moved ? h`<span class="p-az-card__moved" title="${it.why}">${R.icon('user', { size: 12 })}Moved by hand</span>` : ''}</span>` : ''}
          </div>`;
        }) : h`<p class="p-az-col__empty">Nothing here</p>`}</div>
      </section>`;
    })}</div>`;
  }

  function move(ctx, id, state) {
    var snap = snapshot(ctx);
    var it = null;
    (snap ? snap.items : []).forEach(function (x) { if (x.id === String(id)) it = x; });
    if (!it || it.state === state || WI_STATES.indexOf(state) === -1) return false;
    apply(ctx, 'Move work item ' + id, function (s) { AIAE.boards.move(s, id, state, ctx.user && ctx.user.id, Date.now()); });
    ui().toast({ tone: 'success', title: 'Moved to ' + state, text: it.type + ' ' + id + ' · ' + it.title + (AIAE.preview ? ' (preview only, not saved)' : '') });
    return true;
  }
  /* The tour preview never saves, so a move there is applied to the page's copy and redrawn. */
  function apply(ctx, label, fn) {
    if (AIAE.preview) { fn(ctx.sys); AIAE.rerender(); return; }
    mutate(ctx, label, fn);
  }

  /* Drag and drop on the board, delegated once because the board is redrawn after every move. */
  function colOf(ev) { return ev.target && ev.target.closest ? ev.target.closest('[data-drop]') : null; }
  function dragging() { return document.querySelector('.p-az-card.is-dragging'); }
  function clearOver() { Array.prototype.forEach.call(document.querySelectorAll('.p-az-col.is-over'), function (c) { c.classList.remove('is-over'); }); }
  function focusCard(id) {
    window.setTimeout(function () { var c = document.querySelector('[data-card="' + id + '"]'); if (c && c.focus) c.focus(); }, 150);
  }
  if (!window.__aiaeBoardDnd) {
    window.__aiaeBoardDnd = true;
    document.addEventListener('dragstart', function (ev) {
      var card = ev.target && ev.target.closest ? ev.target.closest('[data-card]') : null;
      if (!card || !ev.dataTransfer) return;
      ev.dataTransfer.effectAllowed = 'move';
      ev.dataTransfer.setData('text/plain', card.getAttribute('data-card'));
      card.classList.add('is-dragging');
    });
    document.addEventListener('dragend', function () { var d = dragging(); if (d) d.classList.remove('is-dragging'); clearOver(); });
    document.addEventListener('dragover', function (ev) {
      var col = colOf(ev);
      if (!col || !dragging()) return;
      ev.preventDefault();
      if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'move';
      if (!col.classList.contains('is-over')) { clearOver(); col.classList.add('is-over'); }
    });
    document.addEventListener('drop', function (ev) {
      var col = colOf(ev), d = dragging();
      if (!col || !d) return;
      ev.preventDefault();
      var id = d.getAttribute('data-card');
      clearOver();
      d.classList.remove('is-dragging');
      if (move(AIAE.ctx(), id, col.getAttribute('data-drop'))) focusCard(id);
    });
    /* Keyboard: Enter or Space opens the card, left and right arrows move it one column. */
    document.addEventListener('keydown', function (ev) {
      var card = ev.target && ev.target.closest ? ev.target.closest('[data-card]') : null;
      if (!card || ev.target !== card) return;
      var id = card.getAttribute('data-card');
      if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); card.click(); return; }
      if (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight') return;
      ev.preventDefault();
      var col = card.closest('[data-drop]');
      var i = WI_STATES.indexOf(col && col.getAttribute('data-drop')) + (ev.key === 'ArrowRight' ? 1 : -1);
      if (i < 0 || i >= WI_STATES.length) return;
      if (move(AIAE.ctx(), id, WI_STATES[i])) focusCard(id);
    });
  }

  /* ------------------------------------------------------------ page */
  function stateBar(c, total) {
    return h`<div class="p-az-bar" role="img" aria-label="${c.Closed || 0} of ${total} closed">${WI_STATES.map(function (s) {
      return (c[s] || 0) ? h`<span class="p-az-bar__seg" data-state="${slug(s)}" style="--w:${(c[s] / total * 100).toFixed(2)}%"></span>` : '';
    })}</div>`;
  }
  function render(ctx) {
    var R = ui();
    var snap = snapshot(ctx);
    if (!snap || !snap.items.length) {
      return R.emptyState({ illustration: 'documents', boxed: true, title: 'No tickets yet', body: 'AIAE creates a ticket here whenever a stage needs a person to do something. The first ones appear as soon as the system is set up.', actions: [{ label: 'Go to the lifecycle', variant: 'primary', href: ctx.nav.systemHref(ctx.sys, { view: 'overview' }) }] });
    }
    var v = view(ctx);
    var sg = String(ctx.params.sg || '');
    var fState = slug(ctx.params.state || '');
    if (WI_STATES.map(slug).indexOf(fState) === -1) fState = '';
    var stages = AIAE.boards.stages(ctx.sys).filter(function (s) { return snap.items.some(function (i) { return i.stage === s.key; }); });
    var all = snap.items.filter(function (i) { return !sg || i.stage === sg; });
    var c = AIAE.boards.counts(all);
    var shown = all.filter(function (i) { return v !== 'work-items' || !fState || slug(i.state) === fState; });
    var chip = function (key, label, n) {
      var on = fState === key;
      return h`<button type="button" class="p-az-fchip" data-state="${key || 'all'}" aria-pressed="${on ? 'true' : 'false'}" data-action="p-boards-filter" data-filter="state" data-value="${key}"><span class="p-az-fchip__dot" aria-hidden="true"></span>${label}<span class="p-az-fchip__n">${n}</span></button>`;
    };
    var stageOpts = h`<option value="">All stages</option>${stages.map(function (s) { return h`<option value="${s.key}"${U.raw(s.key === sg ? ' selected' : '')}>${s.label}</option>`; })}`;
    return h`<div class="p-az">
      <header class="p-az-head">
        <span class="p-az-head__logo">${R.icon('azure', { size: 20 })}</span>
        <span class="p-az-head__brand">Azure DevOps</span>
        <nav class="p-az-crumbs" aria-label="Where you are">
          <span>${snap.org}</span><span class="p-az-crumbs__sep" aria-hidden="true">/</span><span>${snap.space}</span><span class="p-az-crumbs__sep" aria-hidden="true">/</span><strong>${v === 'board' ? 'Boards' : 'Work items'}</strong>
        </nav>
        <span class="p-az-head__sample">Sample view · not connected</span>
      </header>
      <div class="p-az-bar-tabs">
        <div class="p-az-filters" role="group" aria-label="Filter by state">${v === 'work-items' ? h`${chip('', 'All', all.length)}${WI_STATES.map(function (s) { return chip(slug(s), s, c[s] || 0); })}` : h`<span class="p-az-hint">${R.icon('arrow-right-left', { size: 14 })}Drag a card to another column to change its state</span>`}</div>
        <div class="p-az-tools">
          <label class="p-az-stagesel"><span class="sr-only">Stage</span><select class="c-select" data-action="p-boards-filter" data-filter="sg">${stageOpts}</select></label>
          ${R.button({ label: 'New work item', variant: 'secondary', size: 'sm', icon: 'plus', disabled: true, disabledReason: 'AIAE creates a ticket for you whenever a stage needs a person.' })}
        </div>
      </div>
      <div class="p-az-summary">
        <span class="p-az-summary__t"><strong>${c.Closed || 0}</strong> of ${all.length} closed</span>
        ${stateBar(c, all.length)}
        <span class="p-az-summary__a">${R.icon('user', { size: 14 })}Work that needs a person, stage by stage</span>
      </div>
      ${v === 'board' ? kanban(ctx, R, shown) : table(ctx, R, shown)}
      <p class="p-az-foot">${R.icon('info', { size: 14 })}<span>When a stage needs a person to do something, AIAE adds a ticket here, and the state follows the approvals. A ticket you move by hand stays where you put it until you let the approvals drive it again.</span></p>
    </div>`;
  }

  var VIEWS = {
    board: { title: function () { return 'Boards'; }, subtitle: function () { return 'Every task that needs a person, as columns.'; }, render: render },
    'work-items': { title: function () { return 'Work items'; }, subtitle: function () { return 'Every task that needs a person, as a list.'; }, render: render }
  };

  AIAE.page('boards', {
    requiresSystem: true,
    layout: 'dashboard',
    tabs: true,
    views: VIEWS,
    defaultView: function () { return 'board'; },
    actions: {
      'p-boards-open': function (ctx, el) {
        var snap = snapshot(ctx);
        if (!snap) return;
        var id = String((el && el.getAttribute && el.getAttribute('data-id')) || (el && el.dataset && el.dataset.id) || '');
        var it = null;
        snap.items.forEach(function (x) { if (x.id === id) it = x; });
        if (it) drawer(ctx, snap, it);
      },
      'p-boards-filter': function (ctx, el) {
        var key = el.getAttribute('data-filter');
        var val = el.getAttribute('data-value') !== null ? el.getAttribute('data-value') : el.value;
        var extra = {};
        extra[key] = String(val || '').trim() || null;
        ctx.nav.setView(null, extra);
      },
      'p-boards-view-auto': function (ctx, el) {
        var id = String((el && el.getAttribute && el.getAttribute('data-id')) || (el && el.dataset && el.dataset.id) || '');
        if (!id) return;
        apply(ctx, 'Follow approvals again', function (s) { AIAE.boards.move(s, id, null); });
        if (ui().modal && ui().modal.close) ui().modal.close();
        ui().toast({ tone: 'info', title: 'Following approvals again', text: 'Work item ' + id + ' will change as the approvals do.' });
      },
      'p-boards-view-copy': function (ctx, el) {
        var url = (el.getAttribute && el.getAttribute('data-url')) || '';
        if (!url) return;
        function report(ok) { ui().toast({ tone: ok ? 'success' : 'info', title: ok ? 'Work item link copied' : 'Work item link', text: url }); }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(url).then(function () { report(true); }, function () { report(false); });
        } else {
          try {
            var t = document.createElement('textarea');
            t.value = url; t.setAttribute('readonly', ''); t.style.position = 'absolute'; t.style.opacity = '0';
            document.body.appendChild(t); t.select();
            report(document.execCommand('copy'));
            document.body.removeChild(t);
          } catch (e) { report(false); }
        }
      }
    }
  });
})();
