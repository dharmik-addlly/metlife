/* AIAE Lead Management — pages/admin.js. Owner: package B7.
 * Administrator-only, read-only Conversations: everything people asked AIAE, who asked it, on which system and
 * stage, and the task it was about. Seeded sample conversations (data/admin.js) are merged with live chats from
 * sys.threads, which carry the sender in message.by. ?who=&sysf=&stagef=&q= filter the list, ?c= picks one. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var T0 = Date.now(), lastReadId = null;

  function ui() { return AIAE.ui; }
  function isAdmin(ctx) { return !!(ctx.user && ctx.user.admin); }
  function personOf(id) { return AIAE.person(id) || { id: id, name: 'Unknown person', initials: '?', roleLabel: '' }; }
  function sysName(sys) { return (sys && (sys.shortName || sys.name)) || 'Unknown system'; }
  /* A system in this browser's saved work, or else its definition: the sample conversations exist before anyone creates the system. */
  function sysOf(ctx, id) { return ctx.state.systems[id] || (AIAE.registry && AIAE.registry.systemSeeds && AIAE.registry.systemSeeds[id]) || null; }
  function stageInfo(key) { return AIAE.stage(key) || null; }
  function stageName(key, market) {
    var st = stageInfo(key);
    if (st) return AIAE.stageLabel(st, market);
    return String(key || 'Other').replace(/-/g, ' ').replace(/^./, function (c) { return c.toUpperCase(); });
  }
  function isUser(m) { return m && m.role === 'user'; }
  function lastAt(c) { return c.messages.reduce(function (max, m) { return Math.max(max, Number(m.at) || 0); }, 0); }

  /* ------------------------------------------------------------ data */
  function seeded(ctx) {
    return (AIAE.adminConversations || []).filter(function (c) {
      var sys = sysOf(ctx, c.sys);
      return sys && sys.workspaceId === ctx.session.workspaceId;
    }).map(function (c) {
      return { id: c.id, sys: c.sys, stage: c.stage, person: c.person, task: c.task || null, live: false,
        messages: c.messages.map(function (m, i) { return { id: c.id + '-' + i, role: m.role, text: m.text, at: T0 - m.ago * 60000 }; }) };
    });
  }
  /* Live chats: one conversation per person, system and stage. AIAE replies follow the person they answered. */
  function live(ctx) {
    var out = {};
    Object.keys(ctx.state.systems).forEach(function (sid) {
      var sys = ctx.state.systems[sid];
      if (sys.workspaceId !== ctx.session.workspaceId) return;
      Object.keys(sys.threads || {}).forEach(function (stage) {
        var author = null;
        (sys.threads[stage] || []).forEach(function (m) {
          if (!m || !m.text) return;
          if (isUser(m)) author = m.by || sys.requesterId || 'p-priya';
          if (!author) return;
          var id = 'live-' + sid + '-' + stage + '-' + author;
          var c = out[id] || (out[id] = { id: id, sys: sid, stage: stage, person: author, task: null, live: true, messages: [] });
          c.messages.push({ id: m.id || (id + '-' + c.messages.length), role: isUser(m) ? 'user' : 'aiae', text: m.text, at: Number(m.at) || T0 });
        });
      });
    });
    return Object.keys(out).map(function (k) { return out[k]; }).filter(function (c) { return c.messages.some(isUser); });
  }
  function all(ctx) {
    return seeded(ctx).concat(live(ctx)).sort(function (a, b) { return lastAt(b) - lastAt(a); });
  }
  function matches(ctx, c, f) {
    if (f.person && c.person !== f.person) return false;
    if (f.sys && c.sys !== f.sys) return false;
    if (f.stage && c.stage !== f.stage) return false;
    if (f.q) {
      var hay = (personOf(c.person).name + ' ' + (c.task || '') + ' ' + c.messages.map(function (m) { return m.text; }).join(' ')).toLowerCase();
      if (hay.indexOf(f.q.toLowerCase()) === -1) return false;
    }
    return true;
  }
  function filters(ctx) {
    var p = ctx.params || {};
    return { person: p.who || '', sys: p.sysf || '', stage: p.stagef || '', q: (p.q || '').trim() };
  }

  /* ------------------------------------------------------------ views */
  function href(ctx, extra) { return ctx.nav.href('admin', Object.assign({}, filtersToParams(filters(ctx)), extra || {})); }
  function filtersToParams(f) { return { who: f.person || null, sysf: f.sys || null, stagef: f.stage || null, q: f.q || null }; }
  function title(c) { return c.task || preview(c) || 'Conversation'; }
  function preview(c) {
    var first = c.messages.filter(isUser)[0];
    var t = first ? first.text : '';
    return t.length > 110 ? t.slice(0, 109).replace(/\s+\S*$/, '') + '…' : t;
  }
  function options(list, current, label) {
    return h`<option value="">${label}</option>${list.map(function (o) { return h`<option value="${o.value}"${U.raw(o.value === current ? ' selected' : '')}>${o.label}</option>`; })}`;
  }
  function uniq(list, key) {
    var seen = {};
    return list.filter(function (c) { var k = c[key]; if (seen[k]) return false; seen[k] = true; return true; });
  }

  function toolbar(ctx, convs, f) {
    var people = uniq(convs, 'person').map(function (c) { return { value: c.person, label: personOf(c.person).name }; }).sort(function (a, b) { return a.label.localeCompare(b.label); });
    var systems = uniq(convs, 'sys').map(function (c) { return { value: c.sys, label: sysName(sysOf(ctx, c.sys)) }; });
    var stages = uniq(convs, 'stage').map(function (c) { return { value: c.stage, label: stageName(c.stage, (sysOf(ctx, c.sys) || {}).market) }; });
    var active = f.person || f.sys || f.stage || f.q;
    return h`<div class="p-admin-tools" role="search" aria-label="Filter conversations">
      <label class="p-admin-search">${ui().icon('search', { size: 16 })}<span class="sr-only">Search conversations</span><input type="search" class="c-input" name="q" value="${f.q}" placeholder="Search conversations" data-action="p-admin-filter" data-filter="q"></label>
      <label class="p-admin-sel"><span class="sr-only">Person</span><select class="c-select" data-action="p-admin-filter" data-filter="who">${options(people, f.person, 'All people')}</select></label>
      <label class="p-admin-sel"><span class="sr-only">System</span><select class="c-select" data-action="p-admin-filter" data-filter="sysf">${options(systems, f.sys, 'All systems')}</select></label>
      <label class="p-admin-sel"><span class="sr-only">Stage</span><select class="c-select" data-action="p-admin-filter" data-filter="stagef">${options(stages, f.stage, 'All stages')}</select></label>
      ${active ? ui().button({ label: 'Clear', variant: 'tertiary', size: 'sm', action: 'p-admin-clear' }) : ''}
    </div>`;
  }

  function stats(ctx, convs) {
    var people = uniq(convs, 'person').length;
    var systems = uniq(convs, 'sys').length;
    var msgs = convs.reduce(function (n, c) { return n + c.messages.filter(isUser).length; }, 0);
    var tile = function (n, label) { return h`<div class="p-admin-stat"><span class="p-admin-stat__n">${n}</span><span class="p-admin-stat__l">${label}</span></div>`; };
    return h`<div class="p-admin-stats">${tile(convs.length, 'Conversations')}${tile(people, 'People')}${tile(msgs, 'Questions asked')}${tile(systems, 'Systems')}</div>`;
  }

  function row(ctx, c, selected) {
    var p = personOf(c.person);
    var sys = sysOf(ctx, c.sys);
    return h`<li><a class="p-admin-item" href="${href(ctx, { c: c.id })}"${U.raw(selected ? ' aria-current="true"' : '')}>
      ${ui().avatar(p, { size: 36, decorative: true })}
      <span class="p-admin-item__body">
        <span class="p-admin-item__top"><span class="p-admin-item__name">${p.name}</span><span class="p-admin-item__time">${U.relTime(lastAt(c))}</span></span>
        <span class="p-admin-item__role">${p.roleLabel || p.title || ''}</span>
        <span class="p-admin-item__title">${title(c)}</span>
        ${c.task ? h`<span class="p-admin-item__preview">${preview(c)}</span>` : ''}
        <span class="p-admin-item__meta"><span>${sysName(sys)}</span><span aria-hidden="true">·</span><span>${stageName(c.stage, sys && sys.market)}</span><span aria-hidden="true">·</span><span>${U.plural(c.messages.length, 'message')}</span>${c.live ? h`<span class="p-admin-live">Live</span>` : ''}</span>
      </span>
    </a></li>`;
  }

  function bubble(ctx, m, person) {
    var mine = isUser(m);
    return h`<li class="p-admin-msg" data-role="${mine ? 'user' : 'aiae'}">
      ${mine ? ui().avatar(person, { size: 28, decorative: true }) : ui().avatar('ai', { size: 28 })}
      <div class="p-admin-msg__body">
        <p class="p-admin-msg__who"><strong>${mine ? person.name : 'AIAE'}</strong><span>${U.relTime(m.at)}</span></p>
        <p class="p-admin-msg__text">${m.text}</p>
      </div>
    </li>`;
  }

  function reader(ctx, c) {
    if (!c) {
      return ui().emptyState({ icon: 'chat', compact: true, title: 'No conversations match', body: 'Try another person, system or stage, or clear the filters.' });
    }
    var p = personOf(c.person);
    var sys = sysOf(ctx, c.sys);
    var saved = !!ctx.state.systems[c.sys];   /* only link to pages that exist in this browser's saved work */
    var st = stageInfo(c.stage);
    var stageHref = st && saved ? ctx.nav.href(st.page, { sys: c.sys }) : null;
    return h`<header class="p-admin-read__head">
        <div class="p-admin-read__who">${ui().avatar(p, { size: 44, decorative: true })}<div><h2>${p.name}</h2><p>${p.title || p.roleLabel || ''}</p></div></div>
        <span class="p-admin-ro" title="Administrators can read conversations but cannot reply or change anything.">${ui().icon('eye', { size: 14 })}Read-only</span>
      </header>
      <dl class="p-admin-read__facts">
        <div><dt>System</dt><dd>${saved ? h`<a href="${ctx.nav.href('system', { sys: c.sys })}">${sysName(sys)}</a>` : sysName(sys)}</dd></div>
        <div><dt>Stage</dt><dd>${stageHref ? h`<a href="${stageHref}">${stageName(c.stage, sys && sys.market)}</a>` : stageName(c.stage, sys && sys.market)}</dd></div>
        ${c.task ? h`<div><dt>About the task</dt><dd>${stageHref ? h`<a href="${stageHref}">${c.task}</a>` : c.task}</dd></div>` : ''}
        <div><dt>Messages</dt><dd>${c.messages.length}</dd></div>
      </dl>
      <div role="log" aria-label="Conversation with ${p.name}"><ol class="p-admin-thread">${c.messages.map(function (m) { return bubble(ctx, m, p); })}</ol></div>`;
  }

  function render(ctx) {
    if (!isAdmin(ctx)) {
      return ui().emptyState({ icon: 'lock', boxed: true, title: 'Only administrators can read conversations', body: 'Conversations between people and AIAE are visible to administrators only. Sign in with the administrator sample account to see them.', actions: [{ label: 'Back to systems', variant: 'primary', href: ctx.nav.href('systems') }] });
    }
    var f = filters(ctx);
    var convs = all(ctx);
    var shown = convs.filter(function (c) { return matches(ctx, c, f); });
    var sel = shown.filter(function (c) { return c.id === (ctx.params || {}).c; })[0] || shown[0] || null;
    return h`<div class="p-admin">
      ${ui().banner({ tone: 'info', title: 'Administrator view · read-only', body: 'You can read what people asked AIAE and what AIAE answered, across every system in this workspace. Nothing here can be changed, and approvals never happen in chat. The people and conversations shown are samples for this walkthrough.' })}
      ${stats(ctx, convs)}
      ${toolbar(ctx, convs, f)}
      <p class="p-admin-count" role="status">${U.plural(shown.length,'matching conversation')}</p>
      <div class="p-admin-split">
        <ul class="p-admin-list" data-tour="admin-list" aria-label="Conversations">${shown.length ? shown.map(function (c) { return row(ctx, c, sel && sel.id === c.id); }) : h`<li class="p-admin-none">No conversations match these filters.</li>`}</ul>
        <section class="p-admin-read" data-tour="admin-transcript" tabindex="-1" aria-label="Selected conversation">${reader(ctx, sel)}</section>
      </div>
    </div>`;
  }

  AIAE.page('admin', {
    requiresSystem: false,
    layout: 'dashboard',
    title: function () { return 'Conversations'; },
    subtitle: function () { return 'Read what people asked AIAE, across every system in this workspace.'; },
    render: render,
    mount: function (ctx, root) {
      if (ctx.params.c && ctx.params.c !== lastReadId && window.matchMedia('(max-width: 1023px)').matches) {
        var selected = root.querySelector('.p-admin-item[aria-current="true"]');
        var transcript = root.querySelector('[data-tour="admin-transcript"]');
        if (selected && transcript) { lastReadId = ctx.params.c; transcript.focus(); }
      }
    },
    actions: {
      'p-admin-filter': function (ctx, el) {
        var key = el.getAttribute('data-filter');
        var extra = { c: null };
        extra[key] = String(el.value || '').trim() || null;
        ctx.nav.setView(null, extra);
      },
      'p-admin-clear': function (ctx) { ctx.nav.setView(null, { who: null, sysf: null, stagef: null, q: null, c: null }); }
    }
  });
})();
