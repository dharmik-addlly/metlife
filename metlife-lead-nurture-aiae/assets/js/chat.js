/* AIAE Lead Management — chat.js. Owner: package A2.
 * AIAE.chat — single "AIAE" persona, stage-scoped threads. Chat never renders approve buttons; it can link to the gate.
 *   thread(ctx, {stageKey, messages, emptyTitle, emptyBody, chips, chipAction, typing, tour})  → SafeHTML
 *   message(ctx, msg)                                    → SafeHTML (one message; Message = {id, at, role, text, card?, cards?, chips?, links?, status?})
 *   composer({placeholder, action, attach, stageKey, tour, hint, disabled, label}) → SafeHTML <form data-form=action> with textarea name="message"
 *   analysisCard({status:'running'|'done', title, eta, progress, files, lead, meta, groups, conflicts, gap, stopAction, moreAction, moreLabel, tour})
 *   quickReplies(chips, action, {stageKey})              → SafeHTML (buttons carry data-value and data-stage)
 *   reply(ctx, stageKey, text)                           → Message (rule-based from AIAE.registry.assistant; never approves)
 *   send(ctx, stageKey, text)                            → commits the user message, then AIAE's reply, to sys.threads[stageKey]
 *   greeting(ctx, stageKey)                              → string
 *   defineCard(type, fn(ctx, ref, msg) → SafeHTML)       → renderer for message cards
 * Assistant registry (data/assistant.js): AIAE.defineAssistant({ <stageKey>: { greeting, chips:[...], intents:[{ keywords:[...]|match:RegExp,
 *   reply:'text'|fn(ctx,text), chips:[...], link:{label, href} }] }, common: { intents:[...] } }).
 *   Reply text may use {system} {stage} {market} {tz}. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var ui = AIAE.ui = AIAE.ui || {};
  var chat = AIAE.chat = AIAE.chat || {};
  var actions = AIAE.actions = AIAE.actions || {};
  AIAE.forms = AIAE.forms || {};
  var cardRenderers = {};

  function toArr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  function cx() { return Array.prototype.filter.call(arguments, Boolean).join(' '); }
  function clip(text, n) {
    var value = String(text || '').replace(/\s+/g, ' ').trim();
    return value.length > n ? value.slice(0, n - 1).replace(/\s+\S*$/, '') + '…' : value;
  }
  function icon(n, o) { return ui.icon ? ui.icon(n, o) : raw(''); }
  function getCtx(ctx) {
    if (ctx && ctx.sys) return ctx;
    var g = null;
    try { g = typeof AIAE.ctx === 'function' ? AIAE.ctx() : AIAE.ctx; } catch (e) { g = null; }
    if (g && g.sys) return g;
    return AIAE.__demoCtx || ctx || g || {};
  }
  function stageLabel(ctx, key) {
    var m = ctx && ctx.sys && ctx.sys.market;
    return (AIAE.stageLabel && AIAE.stageLabel(key, m)) || key || 'this stage';
  }
  function fill(text, ctx, stageKey) {
    var sys = (ctx && ctx.sys) || {};
    var mk = sys.market ? (((AIAE.market && AIAE.market(sys.market)) || {}).name || (sys.market === 'IN' ? 'India' : 'Japan')) : 'your market';
    return String(text || '')
      .replace(/\{system\}/g, sys.shortName || sys.name || 'this system')
      .replace(/\{stage\}/g, stageLabel(ctx, stageKey))
      .replace(/\{market\}/g, mk)
      .replace(/\{tz\}/g, sys.market ? U.tzLabel(sys.market) : 'JST');
  }

  /* Plain text → safe HTML: paragraphs, "- " bullet lists, **bold**. */
  function formatText(text) {
    var blocks = String(text || '').replace(/\r/g, '').split(/\n{2,}/);
    var out = blocks.map(function (b) {
      var lines = b.split('\n').filter(function (l) { return l.trim() !== ''; });
      if (!lines.length) return '';
      var fmt = function (l) { return esc(l).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>'); };
      var html = '', para = [], items = [];
      function flushP() { if (para.length) { html += '<p>' + para.map(fmt).join('<br>') + '</p>'; para = []; } }
      function flushL() { if (items.length) { html += '<ul>' + items.map(function (l) { return '<li>' + fmt(l) + '</li>'; }).join('') + '</ul>'; items = []; } }
      lines.forEach(function (l) {
        if (/^\s*[-•]\s+/.test(l)) { flushP(); items.push(l.replace(/^\s*[-•]\s+/, '')); }
        else { flushL(); para.push(l); }
      });
      flushP(); flushL();
      return html;
    }).join('');
    return raw(out);
  }
  chat.formatText = formatText;

  // Read legacy and current records together; opening history never rewrites saved work.
  chat.history = function (ctx) {
    var sys = ctx.sys || {}, result = [], seen = Object.create(null);
    function add(message, stage, source, key) {
      if (!message || (!message.text && !message.card && !message.cards && !toArr(message.attachments).length)) return;
      var id = message.id || key;
      if (seen[id]) return;
      seen[id] = true;
      result.push(Object.assign({}, message, { id: id, stage: stage, source: source, order: result.length }));
    }
    Object.keys(sys.threads || {}).forEach(function (key) {
      var stage = key.replace(/^ask-/, '').replace(/^design-prototype$/, 'design');
      toArr(sys.threads[key]).forEach(function (m, i) { add(m, stage, 'message', key + '-' + i); });
    });
    var context = sys.context || {};
    var content = AIAE.content ? AIAE.content(sys, 'context') || {} : {};
    function answerPair(q, definition, source, prefix, stage) {
      if (!q || (q.status !== 'answered' && q.status !== 'skipped') || q.inheritedFrom) return;
      var reference = prefix + q.id;
      if (result.some(function (m) { return m.answerRef === reference; })) return;
      var text = q.answerLabel || q.answer || (q.status === 'skipped' ? 'Not sure' : '');
      if (q.secondaryAnswerLabel) text += '\n' + q.secondaryAnswerLabel;
      add({ id: reference + '-q', role: 'assistant', text: definition.text || definition.label || q.id, at: q.at, pair: reference }, stage || 'context', source);
      add({ id: reference + '-a', role: 'user', text: text, at: q.at, pair: reference }, stage || 'context', source);
    }
    toArr(context.clarifications).forEach(function (q) { answerPair(q, q, 'clarification', 'clarification-'); });
    toArr(context.questions).forEach(function (q) {
      var definition = toArr(content.questions).filter(function (d) { return d.id === q.id; })[0] || q;
      answerPair(q, definition, 'follow-up', 'context-');
    });
    var requirements = AIAE.content ? AIAE.content(sys, 'requirements') || {} : {};
    toArr(sys.requirements && sys.requirements.questions).forEach(function (q) {
      var definition = toArr(requirements.questions).filter(function (d) { return d.id === q.id; })[0] || q;
      answerPair(q, definition, 'requirement-answer', 'requirements-', 'requirements');
    });
    toArr(sys.changes).forEach(function (change) {
      var kit = AIAE.changeKit;
      var def = kit && kit.defFor(sys, change.recId);
      toArr(def && def.questions).forEach(function (q) {
        var answer = change.answers && change.answers[q.id];
        if (!answer) return;
        var prefix = change.id + '-' + q.id;
        var option = toArr(q.options).filter(function (o) { return o.value === answer; })[0];
        var at = change.answerAt && change.answerAt[q.id];
        add({ id: prefix + '-q', role: 'assistant', text: kit.fill(sys, change, q.text), at: at, pair: prefix }, 'change', change.id);
        add({ id: prefix + '-a', role: 'user', text: option ? option.label : answer, at: at, pair: prefix }, 'change', change.id);
      });
      toArr(change.thread).forEach(function (m, i) { add(m, 'change', change.id, change.id + '-message-' + i); });
    });
    return result.sort(function (a, b) { return (a.at || 0) - (b.at || 0) || a.order - b.order; });
  };

  chat.stageMessages = function (ctx, stage) {
    return chat.history(ctx).filter(function (m) { return m.stage === stage && m.source === 'message'; });
  };
  chat.recordAnswer = function (sys, stage, reference, question, answer, at) {
    if (!answer) return;
    sys.threads = sys.threads || {};
    var list = sys.threads[stage] = sys.threads[stage] || [];
    var prior = list.filter(function (m) { return m.answerRef === reference && m.role === 'user'; }).slice(-1)[0];
    if (prior && prior.text === answer) return;
    var pair = U.uid('answer');
    list.push({ id: pair + '-q', pair: pair, answerRef: reference, at: at, role: 'assistant', text: question });
    list.push({ id: pair + '-a', pair: pair, answerRef: reference, at: at, role: 'user', text: answer });
  };
  chat.historyLabel = function (ctx, stage) {
    return stage === 'system' ? 'System' : stage === 'change' ? 'Changes' : stageLabel(ctx, stage);
  };
  chat.conversations = function (ctx) {
    var sys = ctx.sys || {}, grouped = Object.create(null), out = [];
    chat.history(ctx).forEach(function (message) {
      var key = message.stage || 'system';
      (grouped[key] = grouped[key] || []).push(message);
    });
    Object.keys(grouped).forEach(function (stage) {
      var messages = grouped[stage];
      var firstUser = messages.filter(function (m) { return m.role === 'user' && m.text; })[0];
      var latest = messages[messages.length - 1] || {};
      var updatedAt = messages.reduce(function (max, m) { return Math.max(max, Number(m.at) || 0); }, 0);
      out.push({
        id: 'current-' + stage, stage: stage,
        title: clip(firstUser && firstUser.text, 64) || chat.historyLabel(ctx, stage) + ' conversation',
        preview: clip(latest.text || (toArr(latest.attachments).length ? 'Documents shared' : 'Conversation'), 96),
        createdAt: messages.reduce(function (min, m) { var at = Number(m.at) || 0; return at && (!min || at < min) ? at : min; }, 0),
        updatedAt: updatedAt, messages: messages, current: true
      });
    });
    toArr(sys.conversationArchives).forEach(function (thread, index) {
      var messages = toArr(thread.messages);
      if (!messages.length) return;
      var latest = messages[messages.length - 1] || {};
      out.push({
        id: thread.id || 'archived-' + index, stage: thread.stage || 'system',
        title: thread.title || chat.historyLabel(ctx, thread.stage) + ' conversation',
        preview: clip(latest.text || 'Conversation', 96),
        createdAt: thread.createdAt || (messages[0] && messages[0].at) || 0,
        updatedAt: thread.updatedAt || latest.at || 0, messages: messages, current: false
      });
    });
    return out.sort(function (a, b) { return (b.updatedAt || b.createdAt || 0) - (a.updatedAt || a.createdAt || 0); });
  };
  function historyGroup(at) {
    var now = new Date(), start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    var value = Number(at) || 0;
    if (value >= start) return 'Today';
    if (value >= start - 6 * 864e5) return 'Previous 7 days';
    return 'Older';
  }
  function historyThread(ctx, thread) {
    var when = thread.updatedAt || thread.createdAt;
    var date = when >= 946684800000 ? U.fmtDate(when, ctx.sys && ctx.sys.market) : '';
    return h`<button type="button" class="c-history-thread" data-history-thread="${thread.id}" data-stage="${thread.stage}" data-search="${thread.title + ' ' + thread.preview}">
      <span class="c-history-thread__icon">${icon('chat', { size: 17 })}</span>
      <span class="c-history-thread__content"><strong class="c-history-thread__title">${thread.title}</strong><span class="c-history-thread__preview">${thread.preview}</span><span class="c-history-thread__meta">${chat.historyLabel(ctx, thread.stage)} · ${U.plural(thread.messages.length, 'message')}${date ? ' · ' + date : ''}</span></span>
      ${icon('chevron-right', { size: 16 })}
    </button>`;
  }
  function historyIndex(ctx, threads) {
    var names = ['Today', 'Previous 7 days', 'Older'];
    return h`<div class="c-history-index">${names.map(function (name) {
      var list = threads.filter(function (thread) { return historyGroup(thread.updatedAt || thread.createdAt) === name; });
      return list.length ? h`<section class="c-history-group" data-history-group="${name}"><h3 class="c-history-group__title">${name}</h3><div class="c-history-threads">${list.map(function (thread) { return historyThread(ctx, thread); })}</div></section>` : '';
    })}</div>`;
  }
  function historyDetail(ctx, thread) {
    return h`<section class="c-history-detail">
      <button type="button" class="c-link-btn c-history-detail__back" data-history-back>${icon('arrow-left', { size: 15 })}<span>All conversations</span></button>
      <div class="c-history-detail__head"><div><h3 class="c-history-detail__title">${thread.title}</h3><p>${chat.historyLabel(ctx, thread.stage)} · ${U.plural(thread.messages.length, 'message')}</p></div></div>
      <div class="c-history-transcript" role="log" aria-label="${thread.title}">${thread.messages.map(function (message) {
        return chat.message(ctx, { id: message.id, role: message.role, text: message.text || (toArr(message.attachments).length ? '' : 'Artifact shared'), attachments: message.attachments, at: message.at, kind: message.kind, document: message.document });
      })}</div>
    </section>`;
  }
  chat.historyBody = function (ctx, messages) {
    var lastStage = null;
    return h`<div class="c-history-list">${messages.map(function (m) {
      var heading = m.stage !== lastStage;
      lastStage = m.stage;
      // Historical messages have no actionable cards, retries or suggested answers.
      return h`<section class="c-history-entry" data-stage="${m.stage}" data-pair="${m.pair || m.id}">${heading ? h`<h3>${chat.historyLabel(ctx, m.stage)}</h3>` : ''}${chat.message(ctx, { id: m.id, role: m.role, text: m.text || (toArr(m.attachments).length ? '' : 'Artifact shared'), attachments: m.attachments, at: m.at, kind: m.kind, document: m.document })}</section>`;
    })}</div>`;
  };
  chat.openHistory = function (ctx) {
    var threads = chat.conversations(ctx);
    var stages = threads.map(function (thread) { return thread.stage; }).filter(function (s, i, a) { return a.indexOf(s) === i; });
    var newButton = ui.button({ label: 'New conversation', icon: 'plus', variant: 'secondary', action: 'history-new-conversation' });
    var sheet = ui.sheet.open({
      title: 'Conversation history', description: ctx.sys.name, width: 760, secondary: 'Close',
      body: h`<div class="c-history-tools"${raw(threads.length ? '' : ' hidden')}><div class="c-history-search">${icon('search', { size: 17 })}<label for="conversation-search" class="sr-only">Search conversation history</label><input id="conversation-search" type="search" placeholder="e.g. advisor handoff"></div><label for="conversation-stage" class="sr-only">Filter by stage</label><select id="conversation-stage"><option value="">All stages</option>${stages.map(function (s) { return h`<option value="${s}">${chat.historyLabel(ctx, s)}</option>`; })}</select>${newButton}</div><div data-history-list>${historyIndex(ctx, threads)}<div class="c-history-empty"${raw(threads.length ? ' hidden' : '')}>${icon('chat', { size: 24 })}<h3>No conversations yet</h3><p>Ask AIAE a question from any lifecycle stage. Your conversations will appear here.</p>${newButton}</div><p class="c-history-no-match" hidden>No conversations match your search.</p></div><div data-history-detail hidden></div>`
    });
    var root = sheet.el;
    if (!root) return;
    var listRoot = root.querySelector('[data-history-list]');
    var detailRoot = root.querySelector('[data-history-detail]');
    var tools = root.querySelector('.c-history-tools');
    function filter() {
      var query = root.querySelector('#conversation-search').value.trim().toLowerCase();
      var stage = root.querySelector('#conversation-stage').value;
      var entries = Array.prototype.slice.call(root.querySelectorAll('.c-history-thread'));
      entries.forEach(function (entry) {
        entry.hidden = !((!stage || entry.dataset.stage === stage) && (!query || entry.dataset.search.toLowerCase().indexOf(query) !== -1));
      });
      Array.prototype.slice.call(root.querySelectorAll('.c-history-group')).forEach(function (group) {
        group.hidden = !Array.prototype.slice.call(group.querySelectorAll('.c-history-thread')).some(function (entry) { return !entry.hidden; });
      });
      root.querySelector('.c-history-no-match').hidden = entries.some(function (entry) { return !entry.hidden; });
    }
    if (threads.length) {
      root.querySelector('#conversation-search').addEventListener('input', filter);
      root.querySelector('#conversation-stage').addEventListener('change', filter);
    }
    root.addEventListener('click', function (event) {
      var open = event.target.closest('[data-history-thread]');
      var back = event.target.closest('[data-history-back]');
      var fresh = event.target.closest('[data-action="history-new-conversation"]');
      if (open) {
        var thread = threads.filter(function (item) { return item.id === open.dataset.historyThread; })[0];
        if (!thread) return;
        event.preventDefault();
        detailRoot.innerHTML = String(historyDetail(ctx, thread));
        detailRoot.hidden = false; listRoot.hidden = true; if (tools) tools.hidden = true;
        var backButton = detailRoot.querySelector('[data-history-back]');
        if (backButton) backButton.focus();
      } else if (back) {
        event.preventDefault();
        detailRoot.hidden = true; detailRoot.innerHTML = ''; listRoot.hidden = false; if (tools && threads.length) tools.hidden = false;
        var reopened = root.querySelector('[data-history-thread]');
        if (reopened) reopened.focus();
      } else if (fresh) {
        event.preventDefault(); event.stopPropagation();
        sheet.close();
        setTimeout(function () { chat.startNewConversation(ctx); }, 210);
      }
    });
  };
  chat.startNewConversation = function (ctx, stage) {
    ctx = getCtx(ctx);
    stage = stage || (AIAE.shell && AIAE.shell.askStage ? AIAE.shell.askStage(ctx) : null) || 'system';
    var sysId = ctx.sys && ctx.sys.id;
    if (!sysId) return;
    ctx.store.commit('Start new conversation', function (state) {
      var sys = state.systems[sysId];
      if (!sys) return;
      sys.threads = sys.threads || {};
      var keys = [stage, 'ask-' + stage];
      var messages = [];
      keys.forEach(function (key) { messages = messages.concat(toArr(sys.threads[key])); });
      if (messages.length) {
        var first = messages.filter(function (m) { return m.role === 'user' && m.text; })[0];
        sys.conversationArchives = sys.conversationArchives || [];
        sys.conversationArchives.push({
          id: U.uid('conversation'), stage: stage,
          title: clip(first && first.text, 64) || chat.historyLabel(ctx, stage) + ' conversation',
          createdAt: messages[0].at || U.now(), updatedAt: messages[messages.length - 1].at || U.now(),
          messages: U.clone(messages)
        });
      }
      keys.forEach(function (key) { sys.threads[key] = []; });
    });
    if (AIAE.shell && AIAE.shell.openAsk) AIAE.shell.openAsk(true);
  };
  actions['conversation-history'] = function (ctx) { chat.openHistory(ctx); };
  actions['history-new-conversation'] = function (ctx) { chat.startNewConversation(ctx); };

  function timeTag(ts, ctx) {
    if (!ts) return '';
    var m = ctx && ctx.sys && ctx.sys.market;
    var iso = '';
    try { iso = new Date(ts).toISOString(); } catch (e) { iso = ''; }
    return h`<time class="c-msg__time" datetime="${iso}" title="${U.fmtDateTime(ts, m)}">${U.fmtTime(ts, m)}</time>`;
  }
  function safeLinks(links) {
    return toArr(links).filter(function (l) { return l && l.label && !/^\s*approve\b/i.test(l.label); });
  }

  chat.defineCard = function (type, fn) { cardRenderers[type] = fn; };
  function renderCard(ctx, card, msg) {
    if (!card) return '';
    var fn = cardRenderers[card.type];
    if (fn) { try { return fn(ctx, card.ref, msg) || ''; } catch (e) { console.error('AIAE chat card failed: ' + card.type, e); return ''; } }
    return '';
  }
  chat.defineCard('analysis', function (ctx, ref) { return ref && typeof ref === 'object' ? chat.analysisCard(ref) : ''; });
  chat.defineCard('question', function (ctx, ref) { return ref && typeof ref === 'object' ? ui.questionCard(ref) : ''; });
  chat.defineCard('status', function (ctx, ref) { return ref && typeof ref === 'object' ? ui.banner(ref) : ''; });

  chat.documentMeta = function (ctx, doc) {
    var version = doc.stage === 'plan' && doc.version === 'sample' ? 1 : doc.version;
    return [doc.stage ? stageLabel(ctx, doc.stage) : '', version ? 'Version ' + version : ''].filter(Boolean).join(' · ');
  };

  chat.message = function (ctx, msg, o) {
    o = o || {};
    msg = msg || {};
    var role = msg.role || 'assistant';
    if (role === 'event') {
      return h`<div class="c-msg c-msg--event" role="note"><span class="c-msg__event">${icon(msg.icon || 'info', { size: 14 })}<span>${msg.text}</span>${msg.at ? h`<span aria-hidden="true">·</span>${timeTag(msg.at, ctx)}` : ''}</span></div>`;
    }
    if (role === 'user') {
      var failed = msg.status === 'failed';
      var attachments = toArr(msg.attachments);
      return h`<div class="${cx('c-msg', 'c-msg--user', failed && 'is-failed')}"${U.raw(msg.id ? ' data-msg="' + esc(msg.id) + '"' : '')}><span class="sr-only">You said:</span>${msg.text ? h`<div class="c-msg__bubble">${(msg.kind === 'change-request' || msg.kind === 'conversation-item') && msg.document ? h`<a class="c-msg__document" href="${msg.document.href}"><small>${msg.kind==='change-request'?'Change request':'Discussing'} · ${chat.documentMeta(ctx,msg.document)}</small><strong>${msg.document.title}${icon('arrow-up-right',{size:14})}</strong></a>` : ''}${msg.text}</div>` : ''}${attachments.length ? h`<div class="c-msg__attachments" aria-label="Attached documents">${attachments.map(function (file) { return h`<span class="c-msg__attachment" title="${file.name}">${icon(ui.fileIcon ? ui.fileIcon(file.name) : 'file', { size: 14 })}<span>${file.name}</span></span>`; })}</div>` : ''}${failed ? h`<button type="button" class="c-msg__retry c-link-btn" data-action="chat-retry" data-msg="${msg.id || ''}">${icon('refresh', { size: 14 })}Not sent. Try again</button>` : (msg.status === 'sending' ? h`<span class="c-msg__time">Sending…</span>` : timeTag(msg.at, ctx))}</div>`;
    }
    var cards = toArr(msg.cards).concat(msg.card ? [msg.card] : []);
    var links = safeLinks(msg.links || (msg.link ? [msg.link] : []));
    return h`<div class="c-msg c-msg--assistant"${U.raw(msg.id ? ' data-msg="' + esc(msg.id) + '"' : '')}>
      ${ui.avatar('ai', { size: 28 })}
      <div class="c-msg__head"><span class="c-msg__name">AIAE</span>${timeTag(msg.at, ctx)}</div>
      <div class="c-msg__content">
        ${msg.streaming ? h`<span class="c-typing" role="status" aria-label="AIAE is typing"><span></span><span></span><span></span></span>` : (msg.text ? formatText(msg.text) : '')}
        ${cards.map(function (c) { return renderCard(ctx, c, msg); })}
        ${links.length ? h`<div class="c-msg__links">${links.map(function (l) { return ui.button({ label: l.label, href: l.href, action: l.href ? null : l.action, data: l.data, variant: 'secondary', size: 'sm', iconRight: l.href ? 'arrow-right' : null }); })}</div>` : ''}
        ${o.showChips && msg.chips && msg.chips.length ? chat.quickReplies(msg.chips, o.chipAction || 'chat-chip', { stageKey: o.stageKey }) : ''}
      </div>
    </div>`;
  };

  chat.thread = function (ctx, o) {
    ctx = ctx || {};
    o = o || {};
    var key = o.stageKey;
    var msgs = o.messages || (ctx.sys && ctx.sys.threads && ctx.sys.threads[key]) || [];
    var reg = (AIAE.registry && AIAE.registry.assistant && AIAE.registry.assistant[key]) || {};
    if (!msgs.length) {
      var chips = o.chips || reg.chips || defaultChips(key);
      return h`<div class="c-chat-empty"${U.raw(o.tour ? ' data-tour="' + esc(o.tour) + '"' : '')}>
        ${ui.avatar('ai', { size: 40 })}
        <h3 class="c-chat-empty__title">${o.emptyTitle || ('Ask AIAE about ' + stageLabel(ctx, key))}</h3>
        <p class="c-chat-empty__body">${o.emptyBody || fill(reg.greeting && typeof reg.greeting === 'string' ? reg.greeting : "I can explain what you see here, show where a fact came from, or suggest what to check next. I don't approve anything for you.", ctx, key)}</p>
        ${chips && chips.length ? chat.quickReplies(chips, o.chipAction || 'chat-chip', { stageKey: key }) : ''}
      </div>`;
    }
    var lastAssistant = -1;
    msgs.forEach(function (m, i) { if ((m.role || 'assistant') === 'assistant') lastAssistant = i; });
    return h`<div class="${cx('c-chat', o.className)}" role="log" aria-live="polite" aria-relevant="additions" aria-label="${o.label || 'Conversation with AIAE'}"${U.raw(o.tour ? ' data-tour="' + esc(o.tour) + '"' : '')}>
      ${msgs.map(function (m, i) { return chat.message(ctx, m, { showChips: i === lastAssistant && i === msgs.length - 1, chipAction: o.chipAction, stageKey: key }); })}
      ${o.typing ? chat.message(ctx, { role: 'assistant', streaming: true }) : ''}
    </div>`;
  };

  chat.quickReplies = function (chips, action, o) {
    o = o || {};
    var list = toArr(chips).map(function (c) { return typeof c === 'string' ? { label: c, value: c } : c; }).filter(function (c) { return c && c.label && !/^\s*approve\b/i.test(c.label); });
    if (!list.length) return '';
    return h`<div class="c-quick-replies" role="group" aria-label="${o.label || 'Suggested questions'}">${list.map(function (c) {
      return h`<button type="button" class="c-quick-reply" data-action="${c.action || action || 'chat-chip'}" data-value="${c.value || c.label}"${U.raw(o.stageKey ? ' data-stage="' + esc(o.stageKey) + '"' : '')}>${c.icon ? icon(c.icon) : ''}<span>${c.label}</span></button>`;
    })}</div>`;
  };

  chat.composer = function (o) {
    o = o || {};
    var id = o.id || U.uid('composer');
    var action = o.action || 'chat-send';
    var attachments = toArr(o.attachments);
    var inputId = o.fileInputId || (id + '-files');
    var canSend = !!(o.value || (o.allowEmpty && attachments.length));
    return h`<div class="c-composer-wrap"${U.raw(o.tour ? ' data-tour="' + esc(o.tour) + '"' : '')}>
      ${attachments.length ? h`<div class="c-composer-files" aria-label="Documents ready to send">${attachments.map(function (file) { return h`<span class="c-composer-file" data-chat-pending-file="${file.id}" title="${file.name}">${icon(ui.fileIcon ? ui.fileIcon(file.name) : 'file', { size: 14 })}<span class="c-composer-file__name">${file.name}</span>${ui.fmtBytes && file.bytes !== undefined ? h`<span class="c-composer-file__size">${ui.fmtBytes(file.bytes)}</span>` : ''}<button type="button" data-action="${o.removeAttachment || 'chat-remove-file'}" data-file="${file.id}" data-stage="${o.stageKey || ''}" aria-label="Remove ${file.name}" title="Remove">${icon('x', { size: 13 })}</button></span>`; })}</div>` : ''}
      <form class="${cx('c-composer', o.disabled && 'is-disabled')}" data-form="${action}"${U.raw(o.stageKey ? ' data-stage="' + esc(o.stageKey) + '"' : '')}${U.raw(o.allowEmpty ? ' data-allow-empty="true"' : '')} novalidate>
        ${o.fileInput ? h`<input class="sr-only" type="file" id="${inputId}" aria-label="Attach conversation documents" data-shell-chat-files data-stage="${o.stageKey || ''}" accept="${o.accept || '.pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md,.ppt,.pptx'}"${U.raw(o.multiple === false ? '' : ' multiple')} tabindex="-1">` : ''}
        ${o.attach ? ui.button({ icon: 'paperclip', variant: 'tertiary', ariaLabel: 'Attach documents', title: 'Attach documents', action: o.attach, data: { stage: o.stageKey, input: inputId } }) : ''}
        <label class="sr-only" for="${id}">${o.label || 'Message AIAE'}</label>
        <textarea class="c-composer__input" id="${id}" name="message" rows="1" placeholder="${o.placeholder || 'What still needs approval before we can continue?'}" data-composer${U.raw(o.disabled ? ' disabled' : '')}>${o.value || ''}</textarea>
        <button type="submit" class="c-btn c-btn--primary c-btn--icon" data-send aria-label="Send message" title="Send"${U.raw(canSend ? '' : ' aria-disabled="true"')}>${icon('send')}</button>
      </form>
      ${o.hint === false ? '' : h`<p class="c-composer__hint">${o.hint || 'Enter to send · Shift+Enter for a new line'}</p>`}
    </div>`;
  };

  chat.analysisCard = function (o) {
    o = o || {};
    var running = o.status === 'running';
    var files = toArr(o.files);
    var tour = o.tour ? U.raw(' data-tour="' + esc(o.tour) + '"') : '';
    if (running) {
      var done = files.filter(function (f) { return f.status === 'done'; }).length;
      var pct = o.progress !== undefined ? o.progress : (files.length ? done / files.length * 100 : 0);
      return h`<section class="c-analysis" aria-label="Analysis in progress"${tour}>
        <div class="c-analysis__head"><div class="c-analysis__titles"><h3 class="c-analysis__title">${o.title || ('Analysing ' + U.plural(files.length, 'file'))}</h3><span class="c-analysis__eta">${o.eta || (done + ' of ' + files.length + ' done')}</span></div>${ui.statusChip('analysing')}</div>
        ${ui.progressBar(pct, { size: 4, tone: 'ai', label: 'Analysis progress', autoTone: false })}
        <div class="c-analysis__files">${files.map(function (f) {
          var st = f.status || 'waiting';
          var tail = st === 'running' ? raw('<span class="c-spinner c-spinner--ai" aria-hidden="true"></span>') : icon(st === 'done' ? 'check-circle' : st === 'failed' ? 'alert-circle' : 'circle');
          return h`<div class="c-analysis__file" data-status="${st}">${icon(ui.fileIcon ? ui.fileIcon(f.name) : 'file')}<span class="c-analysis__fname" title="${f.name}">${f.name}</span><span class="c-analysis__fstep">${f.step || (st === 'waiting' ? 'Waiting' : '')}</span>${tail}</div>`;
        })}</div>
        ${o.stopAction ? h`<div>${ui.button({ label: 'Stop analysis', variant: 'tertiary', size: 'sm', icon: 'stop', action: o.stopAction })}</div>` : ''}
      </section>`;
    }
    var groups = toArr(o.groups);
    var conflicts = toArr(o.conflicts);
    return h`<section class="c-analysis" aria-label="${o.title || 'What I found'}"${tour}>
      <div class="c-analysis__head"><div class="c-analysis__titles"><h3 class="c-analysis__title">${o.title || 'What I found'}</h3>${o.meta ? h`<span class="c-analysis__eta">${o.meta}</span>` : ''}</div>${ui.tag({ kind: 'ai', label: 'Drafted by AIAE' })}</div>
      ${o.lead ? h`<p class="c-analysis__lead">${o.lead}</p>` : ''}
      ${groups.length ? h`<div class="c-analysis__groups">${groups.map(function (g) {
        return h`<div class="c-analysis__group"><h4 class="c-analysis__gtitle">${g.title}</h4><ul class="c-analysis__facts">${toArr(g.facts).map(function (f) {
          if (typeof f === 'string') f = { text: f };
          var chips = toArr(f.cites).map(function (c) { return ui.sourceChip(c); });
          if (f.status === 'assumption') chips.push(ui.factChip('assumption'));
          if (f.status === 'confirmed') chips.push(ui.factChip('confirmed'));
          if (f.status === 'open') chips.push(ui.factChip('open'));
          return h`<li class="c-analysis__fact">${f.text}${chips}</li>`;
        })}</ul></div>`;
      })}</div>` : ''}
      ${o.moreAction ? h`<div class="c-analysis__more">${ui.button({ label: o.moreLabel || 'Show more facts', variant: 'ghost', size: 'sm', iconRight: 'chevron-down', action: o.moreAction })}</div>` : ''}
      ${conflicts.map(function (c) {
        return h`<div class="c-analysis__conflict" role="group" aria-label="${c.title || 'Conflict'}"><span class="c-analysis__ctitle">${icon('alert-triangle')}<span>${c.title || "2 sources don't agree"}</span></span>${c.body ? h`<p class="c-help">${c.body}</p>` : ''}<div class="c-conflict">${ui.citation(c.a || {})}${ui.citation(c.b || {})}</div></div>`;
      })}
      ${o.gap ? h`<div class="c-analysis__gap"><span>${o.gap.text}</span>${ui.button({ label: o.gap.label || 'Start questions', variant: 'primary', iconRight: 'arrow-right', action: o.gap.action, href: o.gap.href })}</div>` : ''}
    </section>`;
  };

  /* ------------------------------------------------------------ rule-based replies */
  function defaultChips(stageKey) {
    var base = ['What should I check here?', 'Where did this come from?', 'What happens after this stage?'];
    if (stageKey === 'context') base = ['What did you find in my files?', 'Which answers are still missing?', 'What is an assumption?'];
    if (stageKey === 'monitor') base = ['How is the system doing?', 'Why did leads drop off?', 'What would you change?'];
    return base;
  }
  function matches(intent, text) {
    var t = text.toLowerCase();
    if (intent.match instanceof RegExp) return intent.match.test(text);
    var kws = toArr(intent.keywords || intent.match);
    return kws.some(function (k) { k = String(k).toLowerCase(); return k && t.indexOf(k) !== -1; });
  }
  function gateLink(ctx, stageKey) {
    var st = AIAE.stage && AIAE.stage(stageKey);
    if (!st || !st.gate) return null;
    var href = null;
    try { href = ctx.nav && typeof ctx.nav.stageHref === 'function' ? ctx.nav.stageHref(ctx.sys, stageKey) : null; } catch (e) { href = null; }
    if (!href && ctx.nav && typeof ctx.nav.href === 'function' && ctx.sys) href = ctx.nav.href(st.page, { sys: ctx.sys.id });
    if (!href) href = st.page + '.html' + (ctx.sys ? '?sys=' + encodeURIComponent(ctx.sys.id) : '');
    return { label: 'Go to the decision for ' + stageLabel(ctx, stageKey), href: href };
  }
  chat.greeting = function (ctx, stageKey) {
    var reg = (AIAE.registry && AIAE.registry.assistant && AIAE.registry.assistant[stageKey]) || {};
    var g = typeof reg.greeting === 'function' ? reg.greeting(ctx) : reg.greeting;
    return fill(g || 'Hi, I\'m AIAE. Ask me about the {stage} stage of {system}.', ctx, stageKey);
  };
  chat.reply = function (ctx, stageKey, text) {
    ctx = ctx || {};
    var q = String(text || '').trim();
    var R = (AIAE.registry && AIAE.registry.assistant) || {};
    var reg = R[stageKey] || {};
    var msg = { id: U.uid('m'), at: U.now(), role: 'assistant', text: '', chips: [], links: [] };
    if (/\b(approve|approval|sign[\s-]?off|accept it for me|mark .* approved)\b/i.test(q) && !/how|who|what|when|why/i.test(q.split(' ')[0] || '')) {
      msg.text = fill("I can't approve anything for you. Approvals are recorded by a named person, with their role, in the decision bar at the bottom of the {stage} page.", ctx, stageKey);
      var gl = gateLink(ctx, stageKey);
      if (gl) msg.links.push(gl);
      msg.chips = toArr(reg.chips).slice(0, 3);
      return msg;
    }
    var intents = toArr(reg.intents).concat(toArr(R.common && R.common.intents), toArr(R['*'] && R['*'].intents));
    var hit = null;
    for (var i = 0; i < intents.length; i++) { if (q && matches(intents[i], q)) { hit = intents[i]; break; } }
    if (hit) {
      var r = typeof hit.reply === 'function' ? hit.reply(ctx, q) : (hit.reply || hit.text || '');
      if (r && typeof r === 'object') { msg.text = fill(r.text, ctx, stageKey); msg.chips = toArr(r.chips); msg.links = safeLinks(r.links || (r.link ? [r.link] : [])); }
      else msg.text = fill(r, ctx, stageKey);
      if (hit.chips) msg.chips = toArr(hit.chips);
      if (hit.link) msg.links = safeLinks([hit.link]);
      if (hit.card) msg.card = hit.card;
      return msg;
    }
    var chips = toArr(reg.chips).length ? toArr(reg.chips) : defaultChips(stageKey);
    msg.text = fill(reg.fallback || "I can only answer from this system's documents and the decisions recorded so far, and I don't have an answer to that yet. On the {stage} stage I can help with:", ctx, stageKey);
    msg.chips = chips.slice(0, 4);
    return msg;
  };
  chat.send = function (ctx, stageKey, text, o) {
    ctx = getCtx(ctx);
    o = o || {};
    var t = String(text || '').trim();
    if (!t) return null;
    var sysId = ctx.sys && ctx.sys.id;
    var userMsg = { id: U.uid('m'), at: U.now(), role: 'user', text: t, by: ctx.user && ctx.user.id };
    var reply = chat.reply(ctx, stageKey, t);
    function push(m, label) {
      if (ctx.store && typeof ctx.store.commit === 'function') {
        ctx.store.commit(label, function (state) {
          var sys = (state && state.systems && sysId && state.systems[sysId]) || ctx.sys;
          if (!sys) return;
          sys.threads = sys.threads || {};
          (sys.threads[stageKey] = sys.threads[stageKey] || []).push(m);
        });
      } else if (ctx.sys) {
        ctx.sys.threads = ctx.sys.threads || {};
        (ctx.sys.threads[stageKey] = ctx.sys.threads[stageKey] || []).push(m);
        if (typeof ctx.rerender === 'function') ctx.rerender();
      }
    }
    push(userMsg, 'Chat message');
    setTimeout(function () {
      reply.at = U.now();
      push(reply, 'AIAE reply');
      if (AIAE.a11y) AIAE.a11y.announce('AIAE replied');
      if (typeof o.onReply === 'function') o.onReply(reply);
    }, o.delay === undefined ? 450 : o.delay);
    return reply;
  };

  /* ------------------------------------------------------------ global actions & composer behaviour */
  actions['chat-chip'] = function (ctx, el) { chat.send(getCtx(ctx), el.getAttribute('data-stage') || (getCtx(ctx).stage), el.getAttribute('data-value')); };
  actions['chat-retry'] = function (ctx, el) {
    ctx = getCtx(ctx);
    var id = el.getAttribute('data-msg');
    var stageKey = el.closest('[data-stage]') ? el.closest('[data-stage]').getAttribute('data-stage') : null;
    var msgs = stageKey && ctx.sys && ctx.sys.threads ? ctx.sys.threads[stageKey] || [] : [];
    var m = msgs.filter(function (x) { return x.id === id; })[0];
    if (m) chat.send(ctx, stageKey, m.text);
  };
  AIAE.forms['chat-send'] = function (ctx, form, data) {
    chat.send(getCtx(ctx), form.getAttribute('data-stage'), data && data.message);
  };

  function syncComposer(ta) {
    var form = ta.closest('.c-composer');
    if (!form) return;
    ta.style.setProperty('--h', 'auto');
    ta.style.height = '';
    var hgt = Math.min(200, Math.max(38, ta.scrollHeight));
    ta.style.setProperty('--h', hgt + 'px');
    var send = form.querySelector('[data-send]');
    if (send) { if (ta.value.trim() || (form.getAttribute('data-allow-empty') === 'true' && form.closest('.c-composer-wrap').querySelector('[data-chat-pending-file]'))) send.removeAttribute('aria-disabled'); else send.setAttribute('aria-disabled', 'true'); }
  }
  document.addEventListener('input', function (ev) { if (ev.target && ev.target.matches && ev.target.matches('textarea[data-composer]')) syncComposer(ev.target); });
  document.addEventListener('keydown', function (ev) {
    var t = ev.target;
    if (!t || !t.matches || !t.matches('textarea[data-composer]')) return;
    if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
      ev.preventDefault();
      var form = t.closest('form');
      if (form && t.value.trim()) { if (form.requestSubmit) form.requestSubmit(); else form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })); }
    }
  });
  window.addEventListener('submit', function (ev) {
    var form = ev.target;
    if (!form || !form.classList || !form.classList.contains('c-composer')) return;
    var ta = form.querySelector('textarea[data-composer]');
    if (!ta || (!ta.value.trim() && form.getAttribute('data-allow-empty') !== 'true')) { ev.preventDefault(); ev.stopImmediatePropagation(); return; }
    setTimeout(function () { if (ta.isConnected) { ta.value = ''; syncComposer(ta); try { ta.focus({ preventScroll: true }); } catch (e) { /* ignore */ } } }, 0);
  }, true);
})();
