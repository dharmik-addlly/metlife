/* AIAE Lead Nurturing — pages/go-live.js. Owner: package B7.
 * S37 Hand over the Japan POC / Go live (pilot) for India. One view, `readiness`, with these states:
 * checklist (in progress / ready with the review card) · sent for approval · handing over (release job) · done.
 * Readiness items, hand-over package (tabs + Blob download), comparison with the deployed Japan POC, operations owner,
 * connections (credentials stay in the vault), compliance check, decision owners, window and roll-back plan.
 * The decision bar is ui.gateBar('golive'); its approve / send actions open the hand-over dialog (data-tour golive-dialog,
 * also opened by ?panel=confirm). Content: data/golive.js. URL: ?sys=&view=readiness&tab=knowledge|install|runbook&panel=confirm&sim= */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;
  var openItems = {};
  var panelHandled = false;

  function ui() { return AIAE.ui; }
  function K() { return AIAE.golive; }
  function C(ctx) { return ctx.content('golive') || {}; }
  function fill(ctx, t) { return K().fill(ctx.sys, t); }
  function mk(ctx) { return AIAE.market(ctx.sys.market) || {}; }
  function firstId(v) { return Array.isArray(v) ? v[0] : v; }
  function appr(ctx, role) { return firstId(ctx.sys.approvers && ctx.sys.approvers[role]); }
  function personName(id) { var p = id ? AIAE.person(id) : null; return p ? p.name : 'someone'; }
  function G(ctx) { return ctx.sys.golive || { items: {}, connections: {} }; }
  function job(ctx, key) { return ctx.jobs.get(ctx.sys, key); }
  function running(ctx, key) { return ctx.jobs.isRunning(ctx.sys, key); }
  function version(ctx) { return (ctx.sys.revision && (ctx.sys.revision.live || ctx.sys.revision.working)) || 1; }
  function mutate(ctx, label, fn) {
    var id = ctx.sys.id;
    ctx.store.commit(label, function (st) { var s = st.systems[id]; if (s) fn(s); });
  }
  function items(ctx) { return (C(ctx).items || []); }
  function isDone(ctx, it) { return K().itemDone(ctx.sys, C(ctx), it); }
  function itemJob(it) { return { comparison: 'golive.compare', connections: 'golive.connect' }[it.id] || null; }

  /* ---------------------------------------------------------------- small pieces */
  function ownerChips(ctx, it) {
    var ids = [];
    if (it.id === 'owner') ids.push(G(ctx).opsOwner || appr(ctx, 'opsOwner'));
    else (it.owners || []).forEach(function (r) { var id = appr(ctx, r); if (id && ids.indexOf(id) === -1) ids.push(id); });
    return h`<span class="p-go-live-item__owners">${ids.map(function (id) { return ui().personChip(id, null, { size: 24 }); })}</span>`;
  }
  function itemStatus(ctx, it) {
    if (isDone(ctx, it)) return ui().statusChip({ label: 'Ready', tone: 'success', icon: 'check' });
    var jk = itemJob(it);
    if (jk && running(ctx, jk)) return ui().statusChip('running', { label: 'In progress' });
    if (jk && job(ctx, jk).status === 'failed') return ui().statusChip('failed', { label: 'Stopped' });
    if (it.id === 'signoff') return ui().statusChip({ label: 'Waiting for user testing', tone: 'warning' });
    if (it.id === 'handover') return ui().statusChip({ label: 'Drafted · check it', tone: 'ai' });
    if (it.id === 'compliance' && G(ctx).compliance && G(ctx).compliance.requestedAt) return ui().statusChip({ label: 'Awaiting Compliance', tone: 'warning', icon: 'clock' });
    if (it.id === 'pilot' && G(ctx).pilot && G(ctx).pilot.requestedAt) return ui().statusChip({ label: 'Awaiting Business Owner', tone: 'warning', icon: 'clock' });
    return ui().statusChip('needs-you', { label: 'To do' });
  }
  function jobLine(ctx, key) {
    var j = job(ctx, key);
    if (j.status === 'running') {
      var step = j.steps[j.stepIndex] || {};
      return h`<div class="p-go-live-job" role="status">${ui().spinner({ ai: true })}<span class="p-go-live-job__label">${step.label || 'Working'}</span><span class="p-go-live-job__count">${Math.min(j.stepIndex + 1, j.steps.length)} of ${j.steps.length}</span>${ui().progressBar(j.progress, { size: 4, tone: 'ai', label: (j.title || 'Progress'), autoTone: false })}</div>`;
    }
    if (j.status === 'failed') {
      return h`<div class="p-go-live-job p-go-live-job--failed" role="alert">${ui().icon('alert-circle', { size: 16 })}<span class="p-go-live-job__label">${j.error || 'This step stopped. Nothing was changed.'}</span>${ui().button({ label: 'Try again', icon: 'refresh', size: 'sm', action: 'golive-retry-job', data: { job: key } })}</div>`;
    }
    return '';
  }
  function docSections(ctx, tab) {
    return h`<div class="p-go-live-doc" role="tabpanel" aria-label="${tab.label}">
      <p class="p-go-live-doc__lead">${fill(ctx, tab.lead)}</p>
      ${(tab.sections || []).map(function (s) {
        var body = fill(ctx, s.body);
        var lines = body.split('\n');
        var bullets = lines.filter(function (l) { return /^- /.test(l); }).map(function (l) { return l.slice(2); });
        var paras = lines.filter(function (l) { return l && !/^- /.test(l); });
        return h`<section class="p-go-live-doc__sec"><h4 class="p-go-live-doc__title">${s.title}</h4>${paras.map(function (p) { return h`<p>${p}</p>`; })}${bullets.length ? h`<ul class="p-go-live-doc__list">${bullets.map(function (b) { return h`<li>${b}</li>`; })}</ul>` : ''}</section>`;
      })}
    </div>`;
  }

  /* ---------------------------------------------------------------- item bodies */
  function bodySignoff(ctx) {
    var g = ctx.sys.gates.uat || {};
    var so = g.signoffs || {};
    var rows = ['uatTech', 'uatBiz'].map(function (r) {
      var s = so[r];
      var id = (s && s.by) || appr(ctx, r);
      return h`<li class="p-go-live-sign">${ui().personChip(id, r, { size: 28 })}${s ? h`<span class="p-go-live-sign__when">${ui().icon('check-circle', { size: 14 })}Signed off · ${U.fmtDate(s.at, ctx.sys.market)}</span>` : h`<span class="p-go-live-sign__when is-open">Not signed off yet</span>`}</li>`;
    });
    return h`<ul class="p-go-live-signs">${rows}</ul>
      <p class="p-go-live-note">${ui().linkButton({ label: 'Open the user testing record', href: ctx.nav.stageHref(ctx.sys, 'uat'), iconRight: 'arrow-right' })}</p>`;
  }
  function bodyHandover(ctx, it) {
    var tabs = C(ctx).handover || [];
    var active = ctx.params.tab && tabs.some(function (t) { return t.key === ctx.params.tab; }) ? ctx.params.tab : (tabs[0] && tabs[0].key);
    var tab = tabs.filter(function (t) { return t.key === active; })[0] || tabs[0] || { sections: [] };
    var done = isDone(ctx, it);
    return h`${ui().tabs({ id: 'p-go-live-handover-tabs', items: tabs.map(function (t) { return { key: t.key, label: t.label, icon: t.icon, action: 'golive-handover-tab', data: { tab: t.key } }; }), active: active, label: 'Handover package sections', size: 'panel' })}
      ${docSections(ctx, tab)}
      <div class="p-go-live-item__actions">
        ${ui().button({ label: 'Download package', icon: 'download', variant: 'secondary', size: 'sm', action: 'golive-download' })}
        ${done ? h`<span class="p-go-live-done">${ui().icon('check-circle', { size: 14 })}Checked · ${tabs.length} sections</span>` : ui().button({ label: 'Mark as checked', icon: 'check', variant: 'secondary', size: 'sm', action: 'golive-review-handover' })}
      </div>`;
  }
  function bodyComparison(ctx, it) {
    var cmp = C(ctx).comparison || {};
    var done = isDone(ctx, it);
    var cases = cmp.cases || [];
    if (!done) {
      return h`<p class="p-go-live-note">${fill(ctx, cmp.lead)}</p>
        ${running(ctx, 'golive.compare') || job(ctx, 'golive.compare').status === 'failed' ? jobLine(ctx, 'golive.compare') : h`<div class="p-go-live-item__actions">${ui().button({ label: 'Run the comparison', icon: 'play', variant: 'secondary', size: 'sm', action: 'golive-run-compare' })}<span class="u-subtle">${cases.length} cases · progress shown while running</span></div>`}`;
    }
    return h`<div class="p-go-live-match">${ui().icon('check-circle', { size: 16 })}<span><strong>All ${cases.length} match.</strong> Version ${version(ctx)} gives the same results as the deployed Japan POC.</span></div>
      ${ui().table({ caption: 'Comparison with the deployed Japan POC', captionHidden: true, compact: true, columns: [
        { key: 'id', label: 'Case', strong: true },
        { key: 'title', label: 'Journey' },
        { key: 'poc', label: 'Deployed Japan POC' },
        { key: 'next', label: 'Version ' + version(ctx) },
        { key: 'result', label: 'Result', render: function () { return ui().statusChip({ label: 'Match', tone: 'success', icon: 'check' }); } }
      ], rows: cases })}`;
  }
  function bodyPilot(ctx, it) {
    var p = C(ctx).pilot || {};
    var g = G(ctx).pilot || {};
    if (isDone(ctx, it)) return h`<div class="p-go-live-match">${ui().icon('check-circle', { size: 16 })}<span>${fill(ctx, p.doneText)}${g.at ? ' · ' + U.fmtDate(g.at, ctx.sys.market) : ''}</span></div>`;
    var mine = ctx.user.id === appr(ctx, 'businessOwner');
    return h`<p class="p-go-live-note">${fill(ctx, p.lead)}</p>
      <div class="p-go-live-item__actions">${ui().button({ label: g.requestedAt ? 'Waiting for ' + personName(appr(ctx, 'businessOwner')) : (mine ? 'Record pilot decision' : 'Send to ' + personName(appr(ctx, 'businessOwner'))), icon: mine ? 'user-check' : 'send', variant: 'secondary', size: 'sm', action: 'golive-pilot', disabled: !!g.requestedAt && !mine })}</div>`;
  }
  function bodyOwner(ctx, it) {
    var cur = G(ctx).opsOwner || appr(ctx, 'opsOwner');
    var people = Object.keys(AIAE.registry.people).map(function (k) { return AIAE.registry.people[k]; }).filter(function (p) { return p.market === ctx.sys.market; });
    var done = isDone(ctx, it);
    return h`<div class="p-go-live-owner">
      <div class="p-go-live-owner__pick">${ui().peoplePicker({ name: 'opsOwner', label: 'Operations owner', value: cur, people: people, action: 'golive-owner', help: 'Signs in with MetLife SSO, reviews health evidence and approves technical fixes.' })}</div>
      <div class="p-go-live-owner__duties"><p class="p-go-live-owner__h">What ${personName(cur)} will do</p>${ui().checklist([
        { label: 'Checks System health and the guardrails every morning', ok: true },
        { label: 'Approves technical fixes suggested by AIAE', ok: true },
        { label: 'First contact if something looks wrong', ok: true }
      ], { compact: true })}</div>
    </div>
    <div class="p-go-live-item__actions">${done ? h`<span class="p-go-live-done">${ui().icon('check-circle', { size: 14 })}${personName(cur)} confirmed as operations owner</span>` : ui().button({ label: 'Confirm ' + personName(cur), icon: 'user-check', variant: 'secondary', size: 'sm', action: 'golive-confirm-owner' })}</div>`;
  }
  function bodyConnections(ctx) {
    var c = C(ctx);
    var list = K().connectionsFor(ctx.sys, c);
    var open = list.filter(function (x) { return K().connStatus(ctx.sys, x) !== 'connected'; });
    return h`<ul class="p-go-live-conns">${list.map(function (x) {
      var ok = K().connStatus(ctx.sys, x) === 'connected';
      return h`<li class="p-go-live-conn" data-ok="${ok ? 'true' : 'false'}">
        <span class="p-go-live-conn__icon" aria-hidden="true">${ui().icon(x.icon || 'plug', { size: 16 })}</span>
        <span class="p-go-live-conn__text"><span class="p-go-live-conn__name">${x.label}</span><span class="p-go-live-conn__meta">${x.purpose} · Vault reference ${x.vault}</span></span>
        ${ok ? ui().statusChip('connected') : ui().statusChip({ label: 'Needs credentials', tone: 'warning', icon: 'key' })}
      </li>`;
    })}</ul>
    ${open.length ? h`<p class="p-go-live-note">${ui().icon('lock', { size: 14 })}<span>Credentials are stored in the vault, never typed here. ${personName(G(ctx).opsOwner || appr(ctx, 'opsOwner'))} adds the reference; AIAE only checks that it works.</span></p>
      ${running(ctx, 'golive.connect') || job(ctx, 'golive.connect').status === 'failed' ? jobLine(ctx, 'golive.connect') : h`<div class="p-go-live-item__actions">${ui().button({ label: 'Ask ' + personName(G(ctx).opsOwner || appr(ctx, 'opsOwner')) + ' to add it to the vault', icon: 'key', variant: 'secondary', size: 'sm', action: 'golive-connect' })}</div>`}` : h`<p class="p-go-live-note">${ui().icon('info', { size: 14 })}<span>${c.mode === 'pilot' ? 'Only leads with valid consent for a channel are contacted.' : 'Sample data only. The POC never contacts live customers.'}</span></p>`}`;
  }
  function bodyCompliance(ctx, it) {
    var cc = C(ctx).compliance || {};
    var g = G(ctx).compliance || {};
    var done = isDone(ctx, it);
    var mine = ctx.user.id === appr(ctx, 'compliance');
    return h`<p class="p-go-live-note">${fill(ctx, cc.lead)}</p>
      ${ui().checklist((cc.checks || []).map(function (t) { return { label: t, ok: done }; }), { compact: true })}
      ${done ? h`<div class="p-go-live-match">${ui().icon('check-circle', { size: 16 })}<span><strong>Checked by ${personName(g.by || appr(ctx, 'compliance'))}${g.at ? ' · ' + U.fmtDate(g.at, ctx.sys.market) : ''}.</strong> ${fill(ctx, cc.result)}</span></div>`
        : h`<div class="p-go-live-item__actions">${ui().button({ label: g.requestedAt ? 'Waiting for ' + personName(appr(ctx, 'compliance')) : (mine ? 'Record compliance decision' : 'Send to ' + personName(appr(ctx, 'compliance'))), icon: mine ? 'user-check' : 'send', variant: 'secondary', size: 'sm', action: 'golive-send-compliance', disabled: !!g.requestedAt && !mine })}</div>`}`;
  }
  var BODIES = { signoff: bodySignoff, handover: bodyHandover, comparison: bodyComparison, pilot: bodyPilot, owner: bodyOwner, connections: bodyConnections, compliance: bodyCompliance };

  function itemCard(ctx, it, i, compact) {
    var done = isDone(ctx, it);
    var jk = itemJob(it);
    var busy = jk && running(ctx, jk);
    var open = compact ? false : (openItems[it.id] !== undefined ? openItems[it.id] : (!done || it.id === 'handover' || busy));
    return h`<details class="p-go-live-item" data-item="${it.id}" data-done="${done ? 'true' : 'false'}"${U.raw(open ? ' open' : '')}${U.raw(it.id === 'handover' ? ' data-tour="handover-package"' : it.tour ? ' data-tour="' + U.esc(it.tour) + '"' : '')}>
      <summary class="p-go-live-item__head">
        <span class="p-go-live-item__mark" aria-hidden="true">${done ? ui().icon('check', { size: 14 }) : String(i + 1)}</span>
        <span class="p-go-live-item__text"><span class="p-go-live-item__title">${it.title}</span><span class="p-go-live-item__desc">${fill(ctx, it.desc)}</span></span>
        ${ownerChips(ctx, it)}
        <span class="p-go-live-item__status">${itemStatus(ctx, it)}</span>
        <span class="p-go-live-item__chev" aria-hidden="true">${ui().icon('chevron-down', { size: 16 })}</span>
      </summary>
      <div class="p-go-live-item__body">${BODIES[it.id] ? BODIES[it.id](ctx, it) : ''}</div>
    </details>`;
  }

  /* ---------------------------------------------------------------- aside */
  function windowLabel(ctx) {
    var c = C(ctx);
    var w = (c.windows || []).filter(function (x) { return x.id === G(ctx).windowId; })[0] || (c.windows || [])[0];
    return w || { label: 'To be agreed', note: '' };
  }
  function aside(ctx, locked) {
    var c = C(ctx);
    var w = windowLabel(ctx);
    var notify = (c.notify && c.notify.roles) || [];
    var ids = [];
    notify.forEach(function (r) { var id = r === 'opsOwner' ? (G(ctx).opsOwner || appr(ctx, r)) : appr(ctx, r); if (id && ids.indexOf(id) === -1) ids.push(id); });
    return h`<aside class="p-go-live-aside" aria-label="Window, decision owners and roll-back">
      <section class="p-go-live-panel">
        <div class="p-go-live-panel__head"><h3 class="p-go-live-panel__title">${ui().icon('calendar', { size: 16 })}${c.mode === 'pilot' ? 'Go-live window' : 'Hand-over window'}</h3>${locked ? '' : ui().button({ label: 'Change', variant: 'tertiary', size: 'sm', action: 'golive-window' })}</div>
        <p class="p-go-live-window">${w.label}</p>
        <p class="p-go-live-panel__sub">${w.note ? w.note + ' · ' : ''}Proposed</p>
      </section>
      <section class="p-go-live-panel">
        <div class="p-go-live-panel__head"><h3 class="p-go-live-panel__title">${ui().icon('users', { size: 16 })}Decision owners</h3></div>
        <ul class="p-go-live-notify">${ids.map(function (id) { return h`<li>${ui().personChip(id, null, { size: 24 })}</li>`; })}${((c.notify && c.notify.extra) || []).map(function (x) { return h`<li class="p-go-live-notify__extra">${ui().icon('users', { size: 16 })}<span>${x}</span></li>`; })}</ul>
        <p class="p-go-live-panel__sub">These people own the recorded decisions and operational hand-over. AIAE does not manage their identity access.</p>
      </section>
      <section class="p-go-live-panel">
        <div class="p-go-live-panel__head"><h3 class="p-go-live-panel__title">${ui().icon('undo', { size: 16 })}Roll-back plan</h3></div>
        <p class="p-go-live-panel__text">${fill(ctx, c.confirm && c.confirm.rollback)}</p>
      </section>
    </aside>`;
  }

  /* ---------------------------------------------------------------- confirm content (dialog and inline review card) */
  function confirmBody(ctx) {
    var cf = C(ctx).confirm || {};
    var dep = appr(ctx, 'deploymentOwner');
    var cap = ctx.lifecycle.canApprove(ctx.sys, 'golive', ctx.user);
    var sec = function (icon, title, list) {
      return h`<section class="p-go-live-confirm__sec"><h4 class="p-go-live-confirm__h">${ui().icon(icon, { size: 16 })}${title}</h4><ul class="p-go-live-confirm__list">${list.map(function (t) { return h`<li>${fill(ctx, t)}</li>`; })}</ul></section>`;
    };
    return h`<div class="p-go-live-confirm">
      ${sec('arrow-right', 'What changes', cf.changes || [])}
      ${sec('globe', 'Markets and channels affected', cf.affected || [])}
      <section class="p-go-live-confirm__sec"><h4 class="p-go-live-confirm__h">${ui().icon('undo', { size: 16 })}Roll back</h4><p>${fill(ctx, cf.rollback)}</p></section>
      <div class="p-go-live-confirm__who">${ui().personChip(dep, 'deploymentOwner', { size: 32 })}<span>${cap.roleOk ? 'You approve as Deployment Owner. Your decision is recorded with Version ' + version(ctx) + '.' : personName(dep) + ' approves. You are sending it with this summary; the decision is recorded with Version ' + version(ctx) + '.'}</span></div>
    </div>`;
  }
  function openConfirm(ctx) {
    var c = C(ctx);
    var cap = ctx.lifecycle.canApprove(ctx.sys, 'golive', ctx.user);
    var dep = appr(ctx, 'deploymentOwner');
    var r = K().readiness(ctx.sys, c);
    if (r.done < r.total) {
      ui().toast({ tone: 'warning', title: 'Not ready yet', text: (r.total - r.done) + ' readiness ' + (r.total - r.done === 1 ? 'item is' : 'items are') + ' still open.' });
      return;
    }
    var title = c.mode === 'pilot' ? 'Release Version ' + version(ctx) + ' to the pilot?' : 'Hand over Version ' + version(ctx) + ' to the ' + (c.envLabel || 'POC environment') + '?';
    var label = cap.roleOk ? (c.primaryLabel || 'Approve hand-over') : 'Send to ' + personName(dep);
    ui().modal.open({
      title: title, description: c.mode === 'pilot' ? 'Check what changes before the pilot release is approved.' : 'Check what changes before the hand-over is approved.',
      body: confirmBody(ctx), size: 'md', icon: 'rocket', tour: 'golive-dialog',
      primary: { label: label, icon: cap.roleOk ? 'user-check' : 'send' }, secondary: 'Cancel'
    }).then(function (v) {
      if (v !== 'primary') return;
      var sysId = ctx.sys.id;
      if (cap.roleOk) {
        ctx.store.commit('Approve hand-over', function (st) { ctx.lifecycle.approve(st.systems[sysId], 'golive', { by: ctx.user.id, role: 'deploymentOwner' }); });
        ui().toast({ tone: 'success', title: 'Approved', text: 'AIAE is handing over Version ' + version(ctx) + ' now.' });
      } else {
        ctx.store.commit('Send hand-over for approval', function (st) {
          var s = st.systems[sysId];
          if (s.golive) s.golive.sentAt = Date.now();
          ctx.lifecycle.requestApproval(s, 'golive');
        });
        ui().toast({ tone: 'success', title: 'Sent to ' + personName(dep), text: 'You will see the decision here and in Approvals.' });
      }
    });
  }

  /* ---------------------------------------------------------------- states */
  function summaryCard(ctx) {
    var c = C(ctx);
    var r = K().readiness(ctx.sys, c);
    var open = items(ctx).filter(function (it) { return !isDone(ctx, it); });
    var dep = appr(ctx, 'deploymentOwner');
    var w = windowLabel(ctx);
    var lead = open.length ? (open.length === 1 ? '1 item left: ' : open.length + ' items left: ') + open.map(function (it) { return it.title; }).join(' and ') + '.' : fill(ctx, c.readyNote);
    return h`<section class="p-go-live-summary" aria-label="Readiness">
      <div class="p-go-live-summary__ring" data-tour="readiness-ring">
        ${ui().progressRing(r.pct, { size: 64, valueLabel: r.pct + '%', checkAtFull: false, tone: r.done === r.total ? 'success' : null, label: 'Readiness' })}
        <div class="p-go-live-summary__count"><span class="p-go-live-summary__big">${r.done} of ${r.total} ready</span></div>
      </div>
      <p class="p-go-live-summary__lead">${lead}</p>
      <dl class="p-go-live-summary__meta">
        <div><dt>Version</dt><dd>Version ${version(ctx)}</dd></div>
        <div><dt>Where</dt><dd>${c.envLabel}${c.mode === 'poc' ? ' · sample traffic' : ''}</dd></div>
        <div><dt>Approves</dt><dd>${personName(dep)} · Deployment Owner</dd></div>
      </dl>
    </section>`;
  }
  function reviewCard(ctx) {
    var c = C(ctx);
    return h`<section class="p-go-live-review" data-tour="golive-dialog" aria-labelledby="p-go-live-review-title">
      <div class="p-go-live-review__head">
        <span class="p-go-live-review__icon" aria-hidden="true">${ui().icon('rocket', { size: 20 })}</span>
        <div><h2 class="p-go-live-review__title" id="p-go-live-review-title">Review before ${c.mode === 'pilot' ? 'the pilot release' : 'the hand-over'}</h2><p class="p-go-live-review__sub">All ${items(ctx).length} items are ready. This is what the decision covers.</p></div>
      </div>
      ${confirmBody(ctx)}
    </section>`;
  }
  function gateBar(ctx) {
    var c = C(ctx);
    return ui().gateBar(ctx, 'golive', {
      readiness: items(ctx).map(function (it) { return { label: it.title, ok: isDone(ctx, it) }; }),
      primaryLabel: c.primaryLabel,
      secondaryLabel: false,
      tour: 'golive-decision'
    });
  }
  function awaitingBlock(ctx) {
    var j = job(ctx, 'approval.golive');
    var dep = appr(ctx, 'deploymentOwner');
    if (j.status === 'running') {
      return ui().agentCard({ job: j, title: 'Approval by ' + personName(dep), agent: 'approvals', icon: 'user-check', description: 'Deployment Owner · checking the readiness items and the version' });
    }
    return ui().banner({ tone: 'info', icon: 'clock', title: 'Sent to ' + personName(dep) + ' (Deployment Owner)', body: 'Every readiness item is done. The decision appears here and in Approvals.' });
  }
  function releasingView(ctx) {
    var c = C(ctx);
    var j = job(ctx, 'golive.release');
    var g = ctx.sys.gates.golive || {};
    var tl = (j.steps || []).map(function (s) { return { label: s.label, status: s.status === 'done' ? 'done' : s.status === 'running' ? 'running' : s.status === 'failed' ? 'failed' : 'waiting', agent: s.status === 'running' ? null : null }; });
    var failed = j.status === 'failed';
    return h`<section class="p-go-live-release" aria-labelledby="p-go-live-release-title">
      <div class="p-go-live-release__head">
        <span class="p-go-live-release__icon" aria-hidden="true">${failed ? ui().icon('alert-circle', { size: 20 }) : ui().spinner({ ai: true })}</span>
        <div><h2 class="p-go-live-release__title" id="p-go-live-release-title">${failed ? 'The hand-over stopped' : (c.mode === 'pilot' ? 'Releasing Version ' + version(ctx) + ' to the pilot' : 'Handing over Version ' + version(ctx))}</h2>
        <p class="p-go-live-release__sub">Approved by ${personName(g.approvedBy)} · Deployment Owner${g.approvedAt ? ' · ' + U.fmtDateTime(g.approvedAt, ctx.sys.market) : ''}</p></div>
      </div>
      ${j.status === 'running' ? ui().progressBar(j.progress, { size: 4, tone: 'ai', label: 'Hand-over progress', autoTone: false }) : ''}
      ${tl.length ? ui().timeline(tl, { label: 'Hand-over steps' }) : h`<p class="p-go-live-note">Starting the hand-over…</p>`}
      ${failed ? h`<div class="p-go-live-item__actions"><span class="u-muted">${j.error || 'Nothing was changed.'}</span>${ui().button({ label: 'Try again', icon: 'refresh', variant: 'primary', action: 'golive-retry-release' })}</div>` : ''}
    </section>`;
  }
  function successView(ctx) {
    var c = C(ctx);
    var g = ctx.sys.gates.golive || {};
    var gl = G(ctx);
    var ops = gl.opsOwner || appr(ctx, 'opsOwner');
    var rel = ctx.lifecycle.artifact(ctx.sys, 'art-release-record');
    var j = job(ctx, 'golive.release');
    return h`<div class="p-go-live-stack">
      <section class="p-go-live-success" aria-labelledby="p-go-live-success-title">
        <span class="p-go-live-success__icon" aria-hidden="true">${ui().icon('check-circle', { size: 32 })}</span>
        <div class="p-go-live-success__text">
          <p class="p-go-live-success__eyebrow">${c.mode === 'pilot' ? 'Pilot release complete' : 'Hand-over complete'}</p>
          <h2 class="p-go-live-success__title" id="p-go-live-success-title">${fill(ctx, c.successTitle).replace('{v}', String(version(ctx)))}</h2>
          <p class="p-go-live-success__body">${fill(ctx, c.successBody)}</p>
          <div class="p-go-live-success__actions">
            ${ui().button({ label: 'Open monitoring', variant: 'primary', icon: 'activity', href: ctx.nav.href('operations', { sys: ctx.sys.id, view: 'overview' }) })}
            ${ui().button({ label: 'Open system home', variant: 'secondary', href: ctx.nav.systemHref(ctx.sys, { view: 'overview' }) })}
          </div>
        </div>
        <dl class="p-go-live-success__meta">
          <div><dt>Approved by</dt><dd>${personName(g.approvedBy)} · Deployment Owner</dd></div>
          <div><dt>When</dt><dd>${g.approvedAt ? U.fmtDateTime(g.approvedAt, ctx.sys.market) : '—'}</dd></div>
          <div><dt>Operations owner</dt><dd>${personName(ops)}</dd></div>
          <div><dt>Record</dt><dd>${rel ? rel.title : 'Release record · Version ' + version(ctx)}</dd></div>
        </dl>
      </section>
      <div class="p-go-live-layout">
        <section class="p-go-live-panel p-go-live-panel--main" aria-labelledby="p-go-live-checked">
          <div class="p-go-live-panel__head"><h3 class="p-go-live-panel__title" id="p-go-live-checked">${ui().icon('list-check', { size: 16 })}What was checked</h3><span class="u-subtle">${items(ctx).length} of ${items(ctx).length} ready</span></div>
          <div class="p-go-live-items p-go-live-items--compact">${items(ctx).map(function (it, i) { return itemCard(ctx, it, i, true); })}</div>
        </section>
        <section class="p-go-live-panel" aria-labelledby="p-go-live-steps">
          <div class="p-go-live-panel__head"><h3 class="p-go-live-panel__title" id="p-go-live-steps">${ui().icon('rocket', { size: 16 })}${c.mode === 'pilot' ? 'Release steps' : 'Hand-over steps'}</h3></div>
          ${ui().timeline((j.steps && j.steps.length ? j.steps : (c.releaseSteps || [])).map(function (s) { return { label: fill(ctx, s.label), status: 'done' }; }), { label: 'Completed steps' })}
        </section>
      </div>
    </div>`;
  }
  function checklistView(ctx) {
    var gs = (ctx.sys.gates.golive || {}).status;
    var r = K().readiness(ctx.sys, C(ctx));
    var showReview = r.done === r.total && gs !== 'awaiting';
    return h`<div class="p-go-live-stack">
      ${summaryCard(ctx)}
      ${gs === 'awaiting' ? awaitingBlock(ctx) : ''}
      <div class="p-go-live-layout">
        <div class="p-go-live-items">${items(ctx).map(function (it, i) { return itemCard(ctx, it, i, false); })}</div>
        ${aside(ctx, gs === 'awaiting')}
      </div>
      ${showReview ? reviewCard(ctx) : ''}
    </div>
    ${gateBar(ctx)}`;
  }

  function simView(ctx) {
    if (ctx.sim === 'loading') return h`<div class="p-go-live-stack">${ui().skeleton({ kind: 'tiles', count: 4 })}${ui().skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'documents', boxed: true, title: 'No hand-over checklist yet', body: 'The readiness checklist appears once user testing is signed off. AIAE then drafts the hand-over package.', actions: [{ label: 'Open user testing', variant: 'primary', href: ctx.nav.stageHref(ctx.sys, 'uat') }] });
    if (ctx.sim === 'error') return ui().errorState({ title: 'The readiness checklist didn’t load', body: 'Something went wrong while loading the readiness items. Nothing was changed. Try again.', retryAction: 'golive-retry' });
    return null;
  }

  function render(ctx) {
    var s = simView(ctx);
    if (s) return s;
    var g = ctx.sys.gates.golive || {};
    var gl = G(ctx);
    if (g.status === 'approved' && gl.released) return successView(ctx);
    if (g.status === 'approved') return releasingView(ctx);
    return checklistView(ctx);
  }
  function afterRender(ctx) {
    if (!panelHandled && ctx.params.panel === 'confirm' && !ctx.sim) {
      panelHandled = true;
      var g = ctx.sys.gates.golive || {};
      if (g.status !== 'approved' && g.status !== 'awaiting') setTimeout(function () { openConfirm(AIAE.ctx()); }, 60);
    }
  }

  /* Track the user's own open/closed choice per readiness item (toggle does not bubble; capture it). */
  document.addEventListener('toggle', function (ev) {
    var t = ev.target;
    if (t && t.matches && t.matches('details.p-go-live-item') && !t.closest('.p-go-live-items--compact')) openItems[t.getAttribute('data-item')] = t.open;
  }, true);

  /* ---------------------------------------------------------------- download */
  function packageText(ctx) {
    var c = C(ctx);
    var lines = [];
    var line = function (s) { lines.push(s === undefined ? '' : s); };
    line((c.mode === 'pilot' ? 'GO-LIVE PACKAGE' : 'HAND-OVER PACKAGE') + ' · ' + ctx.sys.name);
    line('Version ' + version(ctx) + ' · ' + c.envLabel + (c.mode === 'poc' ? ' · sample traffic' : ''));
    line('Generated by AIAE Lead Nurturing on ' + U.fmtDateTime(Date.now(), ctx.sys.market) + '. Sample data only.');
    line();
    (c.handover || []).forEach(function (t) {
      line('=== ' + t.label.toUpperCase() + ' ===');
      line(fill(ctx, t.lead));
      line();
      (t.sections || []).forEach(function (s) { line('## ' + s.title); fill(ctx, s.body).split('\n').forEach(function (l) { line(l); }); line(); });
    });
    line('=== READINESS ===');
    items(ctx).forEach(function (it) { line((isDone(ctx, it) ? '[x] ' : '[ ] ') + it.title); });
    line();
    line('Roll back: ' + fill(ctx, c.confirm && c.confirm.rollback));
    return lines.join('\r\n');
  }

  /* ---------------------------------------------------------------- page */
  function forward(name, ctx, el, ev) { var fn = AIAE.actions[name]; return fn ? fn(ctx, el, ev) : undefined; }
  AIAE.page('go-live', {
    stage: 'golive',
    requiresSystem: true,
    layout: 'dashboard',
    title: function (ctx) { return C(ctx).title || mk(ctx).goLiveTitle || 'Hand over'; },
    subtitle: function (ctx) { return C(ctx).subtitle || ''; },
    views: {
      readiness: {
        render: render,
        mount: function (ctx) { afterRender(ctx); },
        update: function (ctx) { afterRender(ctx); }
      }
    },
    defaultView: function () { return 'readiness'; },
    actions: {
      /* The decision bar's approve / send buttons open the hand-over dialog first (other gates use the shared flow). */
      'gate-approve': function (ctx, el, ev) { if (el.getAttribute('data-gate') === 'golive') openConfirm(ctx); else forward('gate-approve', ctx, el, ev); },
      'gate-request-approval': function (ctx, el, ev) { if (el.getAttribute('data-gate') === 'golive') openConfirm(ctx); else forward('gate-request-approval', ctx, el, ev); },
      'golive-handover-tab': function (ctx, el) { ctx.nav.setView(null, { tab: el.getAttribute('data-tab') }); },
      'golive-download': function (ctx) {
        var text = packageText(ctx);
        try {
          var blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
          var url = URL.createObjectURL(blob);
          var a = document.createElement('a');
          a.href = url;
          a.download = (C(ctx).mode === 'pilot' ? 'Go-live_package_' : 'Hand-over_package_') + ctx.sys.id + '_Version' + version(ctx) + '.txt';
          document.body.appendChild(a);
          a.click();
          setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1500);
          ui().toast({ tone: 'success', title: 'Package downloaded', text: (C(ctx).handover || []).length + ' sections, as a text file.' });
        } catch (e) {
          ui().toast({ tone: 'error', title: 'The download didn’t start', text: 'Your browser blocked the file. Try again, or copy the sections from this page.' });
        }
      },
      'golive-review-handover': function (ctx) {
        mutate(ctx, 'Check the hand-over package', function (s) { s.golive.items.handover = 'done'; K().syncMilestone(s, AIAE.content(s, 'golive')); });
        ui().toast({ tone: 'success', text: 'Hand-over package marked as checked.' });
      },
      'golive-run-compare': function (ctx) { ctx.jobs.start(ctx.sys.id, 'golive.compare'); },
      'golive-connect': function (ctx) { ctx.jobs.start(ctx.sys.id, 'golive.connect'); },
      'golive-send-compliance': function (ctx) {
        var mine = ctx.user.id === appr(ctx, 'compliance');
        mutate(ctx, mine ? 'Record compliance decision' : 'Request compliance decision', function (s) {
          if (mine) { s.golive.items.compliance = 'done'; s.golive.compliance = { by: ctx.user.id, at: Date.now() }; }
          else s.golive.compliance = { requestedBy: ctx.user.id, requestedAt: Date.now() };
          K().syncMilestone(s, AIAE.content(s, 'golive'));
        });
        ui().toast({ tone: 'success', text: mine ? 'Compliance decision recorded.' : 'Request recorded for ' + personName(appr(ctx, 'compliance')) + '.' });
      },
      'golive-pilot': function (ctx) {
        var mine = ctx.user.id === appr(ctx, 'businessOwner');
        mutate(ctx, mine ? 'Record pilot decision' : 'Request pilot decision', function (s) {
          if (mine) { s.golive.items.pilot = 'done'; s.golive.pilot = { by: ctx.user.id, at: Date.now() }; }
          else s.golive.pilot = { requestedBy: ctx.user.id, requestedAt: Date.now() };
          K().syncMilestone(s, AIAE.content(s, 'golive'));
        });
        ui().toast({ tone: 'success', text: mine ? 'Pilot decision recorded.' : 'Request recorded for ' + personName(appr(ctx, 'businessOwner')) + '.' });
      },
      'golive-retry-job': function (ctx, el) { var k = el.getAttribute('data-job'); if (k) ctx.jobs.start(ctx.sys.id, k); },
      'golive-retry-release': function (ctx) { ctx.jobs.start(ctx.sys.id, 'golive.release'); },
      'golive-retry': function (ctx) { ctx.nav.setView(null, { sim: null }); },
      'golive-owner': function (ctx, el) {
        var v = el.value;
        if (!v || !AIAE.person(v)) return;
        mutate(ctx, 'Choose the operations owner', function (s) { s.golive.opsOwner = v; s.approvers.opsOwner = v; });
      },
      'golive-confirm-owner': function (ctx) {
        var who = personName(G(ctx).opsOwner || appr(ctx, 'opsOwner'));
        mutate(ctx, 'Confirm the operations owner', function (s) { s.golive.items.owner = 'done'; K().syncMilestone(s, AIAE.content(s, 'golive')); });
        ui().toast({ tone: 'success', text: who + ' is the operations owner.' });
      },
      'golive-window': function (ctx) {
        var c = C(ctx);
        var cur = G(ctx).windowId;
        ui().modal.open({
          title: c.mode === 'pilot' ? 'Choose the go-live window' : 'Choose the hand-over window', size: 'sm', icon: 'calendar',
          body: ui().radioGroup({ name: 'window', label: 'Proposed windows (' + U.tzLabel(ctx.sys.market) + ')', value: cur, options: (c.windows || []).map(function (w) { return { value: w.id, label: w.label, help: w.note }; }) }),
          primary: { label: 'Save window', icon: 'check' }, secondary: 'Cancel'
        }).then(function (v) {
          if (v !== 'primary') return;
          var id = (ui().modal.lastData || {}).window;
          if (!id) return;
          mutate(ctx, 'Change the window', function (s) { s.golive.windowId = id; });
          ui().toast({ tone: 'success', text: 'Window saved. Everyone on the list sees it.' });
        });
      }
    }
  });
})();
