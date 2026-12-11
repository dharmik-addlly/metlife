/* AIAE Lead Management — pages/change.js. Owner: package B7.
 * Governed change workspace: scope · design · build/test · code review · technical UAT · business UAT · release.
 * URL: ?sys=&change=CHG-01&view=&sim=. Content and logic: data/changes.js (AIAE.changeKit). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;
  var typingUntil = 0;
  function ui() { return AIAE.ui; }
  function CK() { return AIAE.changeKit; }
  function chg(ctx) { return ctx.params.change ? CK().byId(ctx.sys, ctx.params.change) : (CK().openChange(ctx.sys) || CK().latest(ctx.sys)); }
  function D(ctx, c) { return c ? CK().defFor(ctx.sys, c.recId) : null; }
  function f(ctx, c, t) { return CK().fill(ctx.sys, c, t); }
  function firstId(v) { return Array.isArray(v) ? v[0] : v; }
  function pname(id) { return CK().personName(id); }
  function mutate(ctx, label, fn) { var sid = ctx.sys.id, cid = chg(ctx).id; ctx.store.commit(label, function (st) { var s = st.systems[sid]; fn(s, CK().byId(s, cid)); }); }
  function scopeOk(c) { return c && c.gates && c.gates.scope && c.gates.scope.status === 'approved'; }
  function tested(c) { return c && !!c.results; }
  function checked(c) { return c && ['ready', 'released', 'rolled-back'].indexOf(c.status) !== -1; }
  function review(c, key) { return (c && c.reviews && c.reviews[key]) || 'not-started'; }
  function roleIds(ctx, role) { var value = ctx.sys.approvers && ctx.sys.approvers[role]; return Array.isArray(value) ? value : (value ? [value] : []); }
  /* Mirrors lifecycle canApprove (model.js): the demo user may act for any reviewer role, otherwise the
     named UAT testers are sample personas nobody can ever sign off as and the flow dead-ends. */
  function assigned(ctx, role) {
    if (AIAE.model && AIAE.model.isDemoUser && AIAE.model.isDemoUser(ctx.user.id)) return true;
    return roleIds(ctx, role).indexOf(ctx.user.id) !== -1;
  }
  function stageDone(c, key) { return (key === 'code' && tested(c)) || ['approved', 'passed'].indexOf(review(c, key)) !== -1; }

  function progressStrip(ctx, c) {
    var p = CK().progress(ctx.sys, c);
    var segs = [
      ['Scope & requirements', scopeOk(c) ? 14 : Math.min(13, Math.round(p.parts.scope / 25 * 14)), 14],
      ['Design & plan', stageDone(c, 'design') ? 14 : 0, 14],
      ['Build & automated tests', tested(c) ? 15 : Math.min(14, Math.round(p.parts.buildTest / 35 * 15)), 15],
      ['PR and CI checks', stageDone(c, 'code') ? 14 : 0, 14],
      ['Technical UAT', stageDone(c, 'uatTech') ? 14 : 0, 14],
      ['Business UAT', stageDone(c, 'uatBiz') ? 14 : 0, 14],
      ['Release approval', c.status === 'released' ? 15 : (c.gates.release.status === 'approved' ? 14 : 0), 15]
    ];
    return h`<div class="p-change-progress" aria-label="Change progress ${p.pct}%"><span class="p-change-progress__pct">${p.pct}%</span>
      <div class="p-change-progress__bar">${segs.map(function (s) { return h`<div class="p-change-progress__seg" style="--w:${s[2]};--pct:${Math.round(s[1] / s[2] * 100)}%"><span class="p-change-progress__fill"></span><span class="p-change-progress__label">${s[0]}</span></div>`; })}</div>
      <p class="p-change-progress__note">Only affected reviews repeat. Unchanged evidence remains linked to Version ${c.baseVersion}.</p></div>`;
  }
  function decisionBar(status, icon, title, sub, actions) {
    return h`<div class="c-gatebar" data-status="${status}" role="region" aria-label="Decision"><div class="c-gatebar__summary"><span class="c-gatebar__tile" aria-hidden="true">${ui().icon(icon)}</span><div class="c-gatebar__text"><span class="c-gatebar__title">${title}</span><span class="c-gatebar__sub">${sub}</span></div></div><div class="c-gatebar__actions">${actions}</div></div>`;
  }
  function frame(ctx, body) {
    var c = chg(ctx);
    return h`<div class="p-change-stack">${progressStrip(ctx, c)}${body}</div>`;
  }
  function none(ctx) {
    return ui().emptyState({ illustration: 'inbox', boxed: true, title: 'No change in progress', body: 'Review recommendations from your lead management logs or return to the system overview.', actions: [{ label: 'Review recommendations', variant: 'primary', href: ctx.nav.href('improvements', { sys: ctx.sys.id }) }, { label: 'System overview', variant: 'secondary', href: ctx.nav.systemHref(ctx.sys.id) }] });
  }
  function guard(ctx, fn) {
    if (ctx.sim === 'loading') return h`<div class="p-change-stack">${ui().skeleton({ kind: 'text' })}${ui().skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return none(ctx);
    if (ctx.sim === 'error') return ui().errorState({ title: 'The change didn’t load', body: 'Something went wrong while loading this change. Version 1 is not affected. Try again.', retryAction: 'chg-retry' });
    var c = chg(ctx);
    if (!c || !D(ctx, c)) return none(ctx);
    return fn(ctx, c, D(ctx, c));
  }

  /* ---------------------------------------------------------------- scope */
  function messages(ctx, c, d) {
    var at = c.createdAt || Date.now(), msgs = [{ id: 'm0', at: at, role: 'assistant', text: f(ctx, c, d.summary) }];
    var typing = Date.now() < typingUntil;
    for (var i = 0; i < d.questions.length; i++) {
      var qn = d.questions[i], a = c.answers && c.answers[qn.id];
      var prevNote = null;
      msgs.push({ id: 'q' + i, at: (c.answerAt && c.answerAt[d.questions[i - 1] && d.questions[i - 1].id]) || at, role: 'assistant', text: (i ? '' : '') + '**Question ' + (i + 1) + ' of ' + d.questions.length + '.** ' + f(ctx, c, qn.text) + '\n' + f(ctx, c, qn.why), chips: a ? [] : qn.options.map(function (o) { return { label: f(ctx, c, o.label) + (o.recommended ? ' (recommended)' : ''), value: o.value }; }) });
      if (!a) break;
      var opt = qn.options.filter(function (o) { return o.value === a; })[0];
      msgs.push({ id: 'a' + i, at: c.answerAt[qn.id], role: 'user', text: opt ? opt.label : a });
      prevNote = opt && opt.note ? f(ctx, c, opt.note) : null;
      if (prevNote) msgs.push({ id: 'n' + i, at: c.answerAt[qn.id], role: 'event', icon: 'check', text: prevNote });
    }
    if (CK().answeredCount(d, c) === d.questions.length) msgs.push({ id: 'done', at: c.answerAt[d.questions[d.questions.length - 1].id], role: 'assistant', text: f(ctx, c, d.closing) });
    (c.thread || []).forEach(function (m) { msgs.push(m); });
    AIAE.chat.stageMessages(ctx, 'change').forEach(function (m) { if (!msgs.some(function (existing) { return existing.id === m.id; })) msgs.push(m); });
    if (typing) { var last = msgs[msgs.length - 1]; if (last.role === 'assistant' && last.id !== 'm0') msgs.pop(); }
    return { list: msgs, typing: typing };
  }
  function whatChanges(ctx, c, d) {
    var si = CK().scenarioInfo(ctx.sys);
    var ids = CK().approverIds(ctx.sys, c.approverRoles || d.approverRoles);
    return h`<aside class="p-change-panel" data-tour="what-changes" aria-label="What changes">
      <h2 class="p-change-panel__title">What changes</h2>
      <section><h3>${ui().reqChip(d.diff.reqId)} ${d.diff.reqTitle}</h3>
        <div class="p-change-diff"><p class="p-change-diff__before"><span>Before</span>${d.diff.before}</p><p class="p-change-diff__after"><span>After</span>${CK().afterText(d, c)}</p></div></section>
      <section><h3>Flow step</h3>${ui().flowStrip(ctx.sys.flow, { current: d.flow[0], size: 'md' })}<p class="p-change-muted">${d.flowNote}</p></section>
      <section><h3>New scenarios</h3><ul class="p-change-scen">${d.scenarios.map(function (s, i) { return h`<li><span class="p-change-scen__id">${si.ids[i]}</span><span>${f(ctx, c, s.text)}</span>${ui().tag({ label: s.type })}</li>`; })}</ul></section>
      <section><h3>Stays the same</h3><ul class="p-change-same">${d.unchanged.map(function (u) { return h`<li>${ui().icon('check', { size: 14 })}${u}</li>`; })}</ul></section>
      <section><h3>Approves the scope</h3><div class="u-row">${ids.map(function (id, i) { return ui().personChip(id, (c.approverRoles || d.approverRoles)[i], { size: 24 }); })}</div><p class="p-change-muted">${d.complianceNote}</p></section>
    </aside>`;
  }
  /* The change starts from one new requirement, linked to the suggestion it came from. */
  function linkedReq(ctx, c) {
    var q = c.requirement;
    if (!q) return '';
    var done = q.status === 'approved';
    return h`<section class="p-change-card p-change-linked" data-tour="change-requirement" aria-labelledby="p-change-linked-h">
      <div class="p-change-card__head"><h2 id="p-change-linked-h">New requirement ${ui().reqChip(q.id)}</h2>${done ? ui().statusChip('approved') : ui().statusChip({ label: 'Proposed', tone: 'ai' })}</div>
      <p><strong>${q.title}</strong></p>
      <p class="p-change-muted">${q.statement}</p>
      <p class="p-change-muted">How it will be verified: ${q.acceptance}</p>
      <p class="p-change-linked__meta">${ui().tag({ kind: 'ai', label: q.origin && q.origin.rec ? 'From ' + q.origin.rec : 'From a request' })}${(q.affects || []).map(function (r) { return h`<span class="p-change-muted">Affects ${ui().reqChip(r)}</span>`; })}${ui().linkButton({ label: 'See it in Requirements', muted: true, href: ctx.nav.href('requirements', { sys: ctx.sys.id, view: 'review', change: c.id }) })}</p>
    </section>`;
  }
  function scope(ctx, c, d) {
    var all = CK().answeredCount(d, c) === d.questions.length;
    var ok = scopeOk(c), can = CK().canDecide(ctx.sys, c.approverRoles || d.approverRoles), names = CK().names(CK().approverIds(ctx.sys, c.approverRoles || d.approverRoles));
    var pending = c.approvalPending;
    var act;
    if (ok) act = ui().button({ label: 'Continue to build and test', variant: 'primary', iconRight: 'arrow-right', action: 'chg-view', data: { view: 'build-test' } });
    else if (pending) act = ui().button({ label: 'Waiting for ' + names, variant: 'primary', loading: true });
    else if (can) act = ui().button({ label: 'Approve scope', variant: 'approve', icon: 'user-check', action: 'chg-approve-scope', disabled: !all, disabledReason: 'Answer the ' + d.questions.length + ' questions first.' });
    else act = ui().button({ label: 'Send for approval to ' + names, variant: 'primary', icon: 'send', action: 'chg-send-scope', disabled: !all, disabledReason: 'Answer the ' + d.questions.length + ' questions first.' });
    var asked = CK().answeredCount(d, c), open = AIAE.shell && AIAE.shell.isAskOpen();
    var summary = f(ctx, c, d.summary).split(/\n\s*\n/)[0];
    var rows = d.questions.map(function (qn, i) {
      var a = c.answers && c.answers[qn.id], opt = a && qn.options.filter(function (o) { return o.value === a; })[0];
      return h`<li class="p-change-q" data-state="${a ? 'done' : 'todo'}">${ui().icon(a ? 'check-circle' : 'circle', { size: 18 })}<div><span class="p-change-q__text">${f(ctx, c, qn.text)}</span><span class="p-change-muted">${a ? 'Your answer: ' + (opt ? opt.label : a) : 'Waiting for your answer'}</span></div></li>`;
    });
    var cta = all
      ? ui().button({ label: open ? 'Conversation is open' : 'Review the conversation', variant: 'secondary', icon: 'chat', action: 'chg-open-conversation' })
      : ui().button({ label: open ? 'Answer in the conversation panel' : (asked ? 'Continue in the conversation' : 'Open the conversation to start'), variant: 'primary', icon: 'chat', iconRight: 'arrow-right', action: 'chg-open-conversation' });
    var guide = all ? 'All ' + d.questions.length + ' questions are answered. Check "What changes", then approve the scope below.'
      : 'AIAE asks ' + d.questions.length + ' short questions to agree the scope. The conversation happens in the Conversation panel on the right, so you can keep this page in view while you answer.';
    return h`${frame(ctx, h`<div class="p-change-scope">
      ${linkedReq(ctx, c)}
      <section class="p-change-card p-change-brief" data-tour="change-chat" aria-labelledby="p-change-brief-h">
        <div class="p-change-card__head"><h2 id="p-change-brief-h">Agree the scope with AIAE</h2>${ui().statusChip(all ? 'done' : 'not-started', { label: asked + ' of ' + d.questions.length + ' answered' })}</div>
        <p class="p-change-brief__summary">${summary}</p>
        ${/keeps running/.test(summary) ? '' : h`<p class="p-change-muted">${f(ctx, c, 'Version {base} keeps running while AIAE builds and tests Version {v}.')}</p>`}
        <ul class="p-change-qs" aria-label="Scope questions">${rows}</ul>
        <div class="p-change-brief__cta">${cta}<span class="p-change-muted">${guide}</span></div>
      </section>
      ${whatChanges(ctx, c, d)}
    </div>`)}
    ${decisionBar(ok ? 'approved' : 'ready', ok ? 'check-circle' : 'user-check', ok ? 'Scope approved' : (all ? 'Scope ready for approval' : CK().answeredCount(d, c) + ' of ' + d.questions.length + ' questions answered'), ok ? 'By ' + pname(c.gates.scope.approvedBy) + ' · AIAE builds Version ' + c.workingVersion + ' next.' : names + ' approves. Version ' + c.baseVersion + ' keeps running.', act)}`;
  }

  /* ---------------------------------------------------------------- build-test */
  function compareTable(ctx, c, d) {
    return ui().table({ caption: 'Version ' + c.baseVersion + ' compared with Version ' + c.workingVersion, compact: true, columns: [{ key: 'label', label: 'On the same sample leads' }, { key: 'v1', label: 'Version ' + c.baseVersion, align: 'right' }, { key: 'v2', label: 'Version ' + c.workingVersion, align: 'right', render: function (r) { return h`<strong class="p-change-v2" data-tone="${r.tone}">${r.v2}</strong>`; } }], rows: d.comparison.map(function (r) { return { label: f(ctx, c, r.label), v1: f(ctx, c, r.v1), v2: f(ctx, c, r.v2), tone: r.tone }; }) });
  }
  function buildTest(ctx, c, d) {
    if (!scopeOk(c)) return ui().lockedState({ reason: 'Build and test start when the scope is approved.', href: ctx.nav.href('change', { sys: ctx.sys.id, change: c.id, view: 'scope' }), hrefLabel: 'Go to scope' });
    if (!stageDone(c, 'design')) {
      var designIds = roleIds(ctx, 'designReviewers');
      var designAction = review(c, 'design') === 'awaiting'
        ? ui().button({ label: 'Waiting for ' + CK().names(designIds), variant: 'primary', disabled: true })
        : assigned(ctx, 'designReviewers')
          ? ui().button({ label: 'Approve design & plan', variant: 'approve', icon: 'user-check', action: 'chg-approve-design' })
          : ui().button({ label: 'Send to ' + CK().names(designIds), variant: 'primary', icon: 'send', action: 'chg-send-design' });
      return h`${frame(ctx, h`<section class="p-change-card" data-tour="change-design"><div class="p-change-card__head"><h2>Design & plan review</h2>${ui().statusChip(review(c, 'design') === 'awaiting' ? 'awaiting' : 'ready')}</div><p>The affected architecture, data flow, scenarios and implementation plan are ready for the named reviewers. Approved Version ${c.baseVersion} evidence remains linked and is not repeated.</p>${ui().dl([{ label: 'Affected requirement', value: d.diff.reqId + ' · ' + d.diff.reqTitle }, { label: 'Affected flow', value: d.flow.join(', ') }, { label: 'Evidence', value: 'Change scope · Version ' + c.workingVersion }, { label: 'Reviewers', value: CK().names(designIds) }])}</section>`)}${decisionBar(review(c, 'design') === 'awaiting' ? 'awaiting' : 'ready', 'architecture', 'Design & plan approval required', 'Build starts only after a named reviewer records the decision.', designAction)}`;
    }
    var jb = ctx.jobs.get(ctx.sys, 'change.build'), jt = ctx.jobs.get(ctx.sys, 'change.test');
    var r = c.results;
    var cards = h`<div class="p-change-agents">${ui().agentCard({ job: jb.status === 'idle' && r ? { status: 'done', steps: [] } : jb, status: r ? 'done' : jb.status, title: 'Build Version ' + c.workingVersion, agent: 'build', description: 'Coding agent · in the test sandbox', result: r || c.status === 'testing' ? 'Version ' + c.workingVersion + ' built' : null, retryAction: 'chg-retry-job', jobKey: 'change.build' })}${ui().agentCard({ job: jt, status: r ? 'done' : (c.status === 'testing' ? jt.status : 'idle'), title: 'Test and compare', agent: 'testing', description: 'Testing & Evidence agent · ' + CK().scenarioInfo(ctx.sys).total + ' scenarios', result: r ? r.passed + ' of ' + r.total + ' passed' : null, retryAction: 'chg-retry-job', jobKey: 'change.test' })}</div>`;
    var results = r ? h`<section class="p-change-results" data-tour="change-results">
        <div class="p-change-verdict">${ui().icon('check-circle', { size: 32 })}<div><p class="p-change-verdict__big">${r.passed} of ${r.total} passed</p><p class="p-change-muted">${r.existing} existing scenarios plus ${r.added} new ones, on ${ctx.sys.metrics.sampleLeads || 500} sample leads. No guardrail was broken.</p></div><div class="p-change-effect"><span>Expected effect</span><strong>${d.effect}</strong><span class="p-change-muted">${d.effectNote}</span></div></div>
        ${compareTable(ctx, c, d)}
        <p class="p-change-code">${d.recId==='REC-01' && d.diff.reqId==='REQ-06'
          ? ui().button({ label: 'View sample code comparison', variant: 'secondary', icon: 'code', action: 'chg-sample-diff-open' })
          : ui().linkButton({ label: 'Browse implementation code', muted: true, icon: 'code', href: ctx.nav.href('build', { sys: ctx.sys.id, view: 'build' }) })}
          <span class="p-change-muted">Compare the proposed behavior with the baseline and review the check results above.</span></p>
      </section>` : h`<p class="p-change-muted" data-tour="change-results">Results appear here as soon as the tests finish. Version ${c.baseVersion} keeps running meanwhile.</p>`;
    /* No person approves code: the PR and CI checks decide, as in the first delivery. */
    var codeAction = ui().button({ label: 'Continue to UAT', variant: 'primary', iconRight: 'arrow-right', action: 'chg-view', data: { view: 'user-check' } });
    return h`${frame(ctx, h`${cards}${results}`)}${r ? decisionBar('approved', 'check-circle', 'PR and CI checks passed automatically', 'Every task merged into development when its checks passed. No person approves the code.', codeAction) : ''}`;
  }

  /* ---------------------------------------------------------------- user check */
  function userCheck(ctx, c, d) {
    if (!tested(c)) return ui().lockedState({ reason: 'The user check opens when build and test have passed.', href: ctx.nav.href('change', { sys: ctx.sys.id, change: c.id, view: 'build-test' }), hrefLabel: 'Go to build and test' });
    if (!stageDone(c, 'code')) return ui().lockedState({ reason: 'UAT opens after the PR and CI checks pass.', href: ctx.nav.href('change', { sys: ctx.sys.id, change: c.id, view: 'build-test' }), hrefLabel: 'Go to build and test' });
    var uc = d.userCheck;
    var passed = uc.filter(function (u) { return c.userCheck[u.id] === 'passed'; }).length;
    var done = checked(c);
    var rows = uc.map(function (u) {
      var st = c.userCheck[u.id] || 'todo';
      var canRecord = assigned(ctx, u.tester) && st !== 'passed';
      return h`<li class="p-change-check" data-tour="${u.tester === 'uatTech' ? 'change-uat-tech' : 'change-uat-biz'}"><div class="p-change-check__main"><span class="p-change-check__id">${u.tester === 'uatTech' ? 'Technical UAT' : 'Business UAT'} · ${u.id}</span><span class="p-change-check__text">${u.text}</span><span class="p-change-muted">Expected: ${u.expected}</span></div>${ui().personChip(firstId(ctx.sys.approvers[u.tester]), u.tester, { size: 24 })}${st === 'passed' ? ui().statusChip('passed') : canRecord ? ui().button({ label: 'Record pass', variant: 'secondary', size: 'sm', action: 'chg-pass-check', data: { check: u.id, role: u.tester } }) : ui().statusChip(st === 'awaiting' ? 'awaiting' : 'not-started')}</li>`;
    });
    var act = done ? ui().button({ label: 'Continue to release', variant: 'primary', iconRight: 'arrow-right', action: 'chg-view', data: { view: 'release' } })
      : passed === uc.length ? ui().button({ label: 'Sign off change', variant: 'primary', icon: 'user-check', action: 'chg-signoff' })
      : ui().button({ label: 'Send to named UAT testers', variant: 'primary', icon: 'send', action: 'chg-usercheck' });
    return h`${frame(ctx, h`<section class="p-change-card"><div class="p-change-card__head"><h2>Changed step only · ${uc.length} checks</h2><span class="p-change-muted">${passed} of ${uc.length} passed</span></div><ul class="p-change-checks">${rows}</ul></section>`)}
      ${decisionBar(done ? 'approved' : 'ready', done ? 'check-circle' : 'user-check', done ? 'Change signed off' : passed === uc.length ? 'Both checks passed' : 'Waiting for the testers', done ? 'Signed off by ' + pname(c.signedOffBy) + '.' : 'Sign off when the changed step works as agreed.', act)}`;
  }

  /* ---------------------------------------------------------------- release */
  function release(ctx, c, d) {
    if (!checked(c)) return ui().lockedState({ reason: 'Release opens after the user check is signed off.', href: ctx.nav.href('change', { sys: ctx.sys.id, change: c.id, view: 'user-check' }), hrefLabel: 'Go to user check' });
    var dep = firstId(ctx.sys.approvers.deploymentOwner), j = ctx.jobs.get(ctx.sys, 'change.release');
    var panel;
    if (c.status === 'released') panel = h`<div class="p-change-rel__ok">${ui().icon('check-circle', { size: 24 })}<div><strong>Version ${c.workingVersion} is running</strong><span class="p-change-muted">Released ${U.fmtDateTime(c.releasedAt, ctx.sys.market)} · approved by ${pname(dep)}. Version ${c.baseVersion} is kept.</span></div></div>${ui().button({ label: 'Open monitoring', variant: 'primary', icon: 'activity', href: ctx.nav.href('operations', { sys: ctx.sys.id, view: 'overview' }) })}${ui().button({ label: 'Roll back to Version ' + c.baseVersion, variant: 'danger-ghost', icon: 'undo', action: 'chg-rollback' })}`;
    else if (c.status === 'rolled-back') panel = h`${ui().banner({ tone: 'warning', title: 'Rolled back to Version ' + c.baseVersion, body: 'Version ' + c.workingVersion + ' stopped ' + U.fmtDateTime(c.rolledBackAt, ctx.sys.market) + '. Records are kept.' })}${ui().button({ label: 'Open monitoring', variant: 'primary', href: ctx.nav.href('operations', { sys: ctx.sys.id, view: 'overview' }) })}`;
    else if (j.status === 'running') panel = ui().timeline(j.steps.map(function (s) { return { label: s.label, status: s.status === 'pending' ? 'waiting' : s.status }; }), { label: 'Release steps' });
    else {
      var releaseOwner = assigned(ctx, 'deploymentOwner');
      var releaseLabel = c.gates.release.status === 'awaiting' ? 'Waiting for ' + pname(dep) : (releaseOwner ? 'Approve and release Version ' + c.workingVersion : 'Request release approval');
      panel = h`${j.status === 'failed' ? ui().banner({ tone: 'danger', title: 'The release stopped', body: j.error || 'Nothing changed. Version ' + c.baseVersion + ' keeps running.' }) : ''}${ui().button({ label: releaseLabel, variant: 'primary', icon: releaseOwner ? 'rocket' : 'send', action: 'chg-release', disabled: c.gates.release.status === 'awaiting' })}${ui().button({ label: 'Keep Version ' + c.baseVersion + ' for now', variant: 'tertiary', href: ctx.nav.href('operations', { sys: ctx.sys.id, view: 'overview' }) })}`;
    }
    return frame(ctx, h`<div class="p-change-scope">
      <div class="p-change-col">
        <section class="p-change-card"><div class="p-change-card__head"><h2>Release notes · Version ${c.workingVersion}</h2></div><ul class="p-change-notes">${d.release.notes.map(function (n) { return h`<li>${f(ctx, c, n)}</li>`; })}</ul></section>
        <section class="p-change-card"><div class="p-change-card__head"><h2>Version ${c.baseVersion} and Version ${c.workingVersion}, side by side</h2></div>${compareTable(ctx, c, d)}</section>
      </div>
      <aside class="p-change-panel" data-tour="release-panel"><h2 class="p-change-panel__title">Release</h2>
        ${ui().dl([{ label: 'Where', value: d.release.rollout }, { label: 'Approves', value: pname(dep) + ' · Deployment Owner' }, { label: 'Roll back', value: f(ctx, c, d.release.rollback) }], { stacked: true })}
        <div class="p-change-rel">${panel}</div></aside>
    </div>`);
  }

  /* ---------------------------------------------------------------- page */
  function title(ctx) { var c = chg(ctx); return c ? 'Change: ' + c.title.charAt(0).toLowerCase() + c.title.slice(1) : 'Change'; }
  function subtitle(ctx) { var c = chg(ctx); return c ? c.id + ' · Based on Version ' + c.baseVersion + ' · ' + (c.status === 'released' ? 'Version ' + c.workingVersion + ' is running; Version ' + c.baseVersion + ' is kept for roll-back' : 'Version ' + c.baseVersion + ' keeps running') :'Changes start from AIAE suggestions.'; }
  function lock(view) { return function (ctx) { var c = chg(ctx); if (!c) return null; if (view === 'build-test' && !scopeOk(c)) return 'Opens when the scope is approved.'; if (view === 'user-check' && !tested(c)) return 'Opens when the tests pass.'; if (view === 'release' && !checked(c)) return 'Opens after the user check.'; return null; }; }
  function status(view) { return function (ctx) { var c = chg(ctx); if (!c) return 'available'; var done = { scope: scopeOk(c), 'build-test': tested(c), 'user-check': checked(c), release: c.status === 'released' }[view]; return done ? 'done' : 'available'; }; }
  function v(fn, key) { return { render: function (ctx) { return guard(ctx, fn); }, status: status(key) }; }
  AIAE.page('change', {
    requiresSystem: true, layout: 'dashboard', title: title, subtitle: subtitle, eyebrow: 'Change',
    views: { scope: v(scope, 'scope'), 'build-test': v(buildTest, 'build-test'), 'user-check': v(userCheck, 'user-check'), release: v(release, 'release') },
    defaultView: function (ctx) { return CK().viewFor(chg(ctx)); },
    actions: {
      'chg-sample-diff-open': function(ctx) {
        var c=chg(ctx), d=D(ctx,c);
        if(!c||!c.results||!d||d.recId!=='REC-01'||d.diff.reqId!=='REQ-06')return;
        var all=c.answers.q1==='all';
        var before='export function shouldHandOff(lead) {\n  return lead.requestedConsultation || lead.priority >= 80;\n}';
        var after=all?'export function shouldHandOff(lead) {\n  return lead.requestedConsultation || lead.priority >= 70;\n}'
          :'export function shouldHandOff(lead) {\n  const threshold = lead.visitedConsultationPage ? 70 : 80;\n  return lead.requestedConsultation || lead.priority >= threshold;\n}';
        var diff=AIAE.widgets.diff;
        ui().modal.open({ title:'Sample code comparison', description:d.diff.reqId+' · Version '+c.baseVersion+' to Version '+c.workingVersion, width:830, size:'lg', secondary:'Close',
          body:h`<p>Illustrative frontend code for this walkthrough. It does not represent a repository commit, and no code is changed here.</p>
            <p><a href="${ctx.nav.href('requirements',{sys:ctx.sys.id,view:'review',req:d.diff.reqId})}">${d.diff.reqTitle}</a> · <code>src/handoff/priority.js</code></p><p>${c.results.passed} of ${c.results.total} walkthrough checks passed.</p>
            <div class="c-table-wrap" role="region" aria-label="Code changes by line" tabindex="0"><table class="c-table"><thead><tr><th scope="col">Before</th><th scope="col">After</th><th scope="col">Source</th></tr></thead><tbody>${diff.ops(before,after).map(function(line){return h`<tr><td>${line.a<0?'':line.a+1}</td><td>${line.b<0?'':line.b+1}</td><td><code style="white-space:pre-wrap">${(line.t==='add'?'+ ':line.t==='del'?'- ':'  ')+line.text}</code></td></tr>`;})}</tbody></table></div>`
        });
      },
      'chg-open-conversation': function () { if (AIAE.shell) AIAE.shell.openAsk(true); },
      'chg-retry': function (ctx) { ctx.nav.setView(null, { sim: null }); },
      'chg-view': function (ctx, el) { ctx.nav.setView(el.getAttribute('data-view'), { change: chg(ctx).id }); },
      'chg-answer': function (ctx, el) {
        var c = chg(ctx), d = D(ctx, c); if (!c || !d) return;
        var qn = d.questions.filter(function (x) { return !c.answers[x.id]; })[0]; if (!qn) return;
        var val = el.getAttribute('data-value');
        typingUntil = Date.now() + 700;
        mutate(ctx, 'Answer change question', function (s, cc) { cc.answers[qn.id] = val; cc.answerAt[qn.id] = Date.now(); if (CK().answeredCount(d, cc) === d.questions.length && cc.gates.scope.status === 'not-ready') cc.gates.scope.status = 'ready'; var ses = (s.sessions || []).filter(function (x) { return x.id === CK().sessionId(cc); })[0]; if (ses) ses.messageCount += 2; });
        setTimeout(function () { AIAE.rerender(); }, 760);
      },
      'chg-approve-scope': function (ctx) {
        var c = chg(ctx);
        ui().confirm({ title: 'Approve the scope of ' + c.id + '?', body: 'AIAE builds Version ' + c.workingVersion + ' in the test sandbox and runs every scenario plus 3 new ones. Version ' + c.baseVersion + ' keeps running.', confirmLabel: 'Approve scope', confirmIcon: 'user-check' }).then(function (ok) {
          if (!ok) return;
          mutate(ctx, 'Approve scope', function (s, cc) { CK().approveScope(s, cc, Date.now(), [ctx.user.id]); cc.reviews.design = 'ready'; });
          ctx.nav.setView('build-test', { change: c.id });
        });
      },
      'chg-send-scope': function (ctx) {
        mutate(ctx, 'Send scope for approval', function (s, cc) { cc.approvalPending = true; cc.gates.scope.status = 'awaiting'; });
        ui().toast({ tone: 'success', text: 'Request recorded. Building starts after the named approver decides.' });
      },
      'chg-send-design': function (ctx) {
        mutate(ctx, 'Send design for approval', function (s, cc) { cc.reviews.design = 'awaiting'; cc.reviewRequestedAt.design = Date.now(); });
        ui().toast({ tone: 'success', text: 'Design and plan sent to the named reviewers.' });
      },
      'chg-approve-design': function (ctx) {
        var c = chg(ctx);
        ui().confirm({ title: 'Approve design & plan?', body: 'This records your decision against the Version ' + c.workingVersion + ' architecture, data flow and implementation plan.', confirmLabel: 'Approve design & plan', confirmIcon: 'user-check' }).then(function (ok) {
          if (!ok) return;
          mutate(ctx, 'Approve design and plan', function (s, cc) { cc.reviews.design = 'approved'; cc.reviewedBy.design = ctx.user.id; cc.reviewedAt.design = Date.now(); cc.status = 'building'; });
          ctx.jobs.start(ctx.sys.id, 'change.build');
        });
      },
      'chg-retry-job': function (ctx, el) { var k = el.getAttribute('data-job'); if (k) ctx.jobs.start(ctx.sys.id, k); },
      'chg-send-code': function (ctx) {
        mutate(ctx, 'Send for code review', function (s, cc) { cc.reviews.code = 'awaiting'; cc.reviewRequestedAt.code = Date.now(); });
        ui().toast({ tone: 'success', text: 'PR and evidence sent to the named code reviewer.' });
      },
      'chg-approve-code': function (ctx) {
        mutate(ctx, 'Approve code review', function (s, cc) { cc.reviews.code = 'approved'; cc.reviewedBy.code = ctx.user.id; cc.reviewedAt.code = Date.now(); });
        ui().toast({ tone: 'success', text: 'Code review recorded. Technical and business UAT are next.' });
      },
      'chg-usercheck': function (ctx) {
        mutate(ctx, 'Send UAT requests', function (s, cc) {
          Object.keys(cc.userCheck || {}).forEach(function (id) { if (cc.userCheck[id] !== 'passed') cc.userCheck[id] = 'awaiting'; });
          cc.reviews.uatTech = stageDone(cc, 'uatTech') ? 'passed' : 'awaiting';
          cc.reviews.uatBiz = stageDone(cc, 'uatBiz') ? 'passed' : 'awaiting';
        });
        ui().toast({ tone: 'success', text: 'UAT requests recorded for the named testers.' });
      },
      'chg-pass-check': function (ctx, el) {
        var id = el.getAttribute('data-check'), role = el.getAttribute('data-role');
        if (!id || !role || !assigned(ctx, role)) return;
        mutate(ctx, 'Record UAT result', function (s, cc) { cc.userCheck[id] = 'passed'; cc.reviews[role] = 'passed'; cc.reviewedBy[role] = ctx.user.id; cc.reviewedAt[role] = Date.now(); });
      },
      'chg-signoff': function (ctx) {
        mutate(ctx, 'Complete UAT', function (s, cc) { cc.status = 'ready'; cc.signedOffAt = Date.now(); cc.signedOffBy = ctx.user.id; cc.gates.release.status = 'ready'; });
        ui().toast({ tone: 'success', text: 'Change signed off. Release is next.' });
        ctx.nav.setView('release', { change: chg(ctx).id });
      },
      'chg-release': function (ctx) {
        var c = chg(ctx), d = D(ctx, c);
        var isOwner = assigned(ctx, 'deploymentOwner');
        if (!isOwner) {
          mutate(ctx, 'Request release approval', function (s, cc) { cc.gates.release.status = 'awaiting'; cc.gates.release.requestedAt = Date.now(); cc.gates.release.requestedBy = ctx.user.id; });
          ui().toast({ tone: 'success', text: 'Release request recorded for ' + pname(firstId(ctx.sys.approvers.deploymentOwner)) + '.' });
          return;
        }
        ui().confirm({ title: 'Approve and release Version ' + c.workingVersion + '?', body: 'Your Deployment Owner decision will be recorded before AIAE deploys Version ' + c.workingVersion + ' to the ' + d.release.rollout + '. Version ' + c.baseVersion + ' remains available for roll-back.', confirmLabel: 'Approve and release', confirmIcon: 'rocket' }).then(function (ok) {
          if (!ok) return;
          mutate(ctx, 'Approve release', function (s, cc) { cc.gates.release.status = 'approved'; cc.gates.release.approvedBy = ctx.user.id; cc.gates.release.approvedAt = Date.now(); cc.gates.release.version = cc.workingVersion; });
          ctx.jobs.start(ctx.sys.id, 'change.release');
        });
      },
      'chg-rollback': function (ctx) {
        var c = chg(ctx);
        ui().confirm({ title: 'Roll back to Version ' + c.baseVersion + '?', body: 'Version ' + c.workingVersion + ' stops and Version ' + c.baseVersion + ' runs again. Records are kept.', confirmLabel: 'Roll back', tone: 'danger' }).then(function (ok) {
          if (!ok) return;
          mutate(ctx, 'Roll back', function (s, cc) { CK().rollback(s, cc, Date.now(), ctx.user.id); });
          ui().toast({ tone: 'info', text: 'Version ' + c.baseVersion + ' is running again.' });
        });
      }
    },
    forms: {
      'chg-send': function (ctx, form, data) { sendMessage(ctx, String(data.message || '').trim()); }
    }
  });
  /* Typed text answers the next open scope question, or asks AIAE once every question is answered. */
  function sendMessage(ctx, text) {
    if (!text) return false;
    var c = chg(ctx), d = D(ctx, c);
    if (!c || !d) return false;
    var qn = d.questions.filter(function (x) { return !c.answers[x.id]; })[0];
    if (qn) {
      typingUntil = Date.now() + 700;
      mutate(ctx, 'Answer change question', function (s, cc) {
        cc.answers[qn.id] = text;
        cc.answerAt[qn.id] = Date.now();
        if (CK().answeredCount(d, cc) === d.questions.length && cc.gates.scope.status === 'not-ready') cc.gates.scope.status = 'ready';
        var ses = (s.sessions || []).filter(function (x) { return x.id === CK().sessionId(cc); })[0];
        if (ses) ses.messageCount += 2;
      });
      setTimeout(function () { AIAE.rerender(); }, 760);
      return true;
    }
    var reply = ctx.chat.reply(ctx, 'change', text);
    mutate(ctx, 'Change chat', function (s, cc) { cc.thread.push({ id: U.uid('m'), at: Date.now(), role: 'user', text: text }); cc.thread.push({ id: reply.id, at: Date.now() + 1, role: 'assistant', text: reply.text }); });
    return true;
  }
  /* The Conversation drawer hosts the scope conversation (see shell.js askProviders). */
  function onChangePage(ctx) { return ctx.pageKey === 'change' && ctx.sys && chg(ctx) && D(ctx, chg(ctx)); }
  (AIAE.askProviders = AIAE.askProviders || {}).change = {
    chipAction: 'chg-answer',
    tour: 'change-conversation',
    messages: function (ctx) { if (!onChangePage(ctx)) return null; var c = chg(ctx); return messages(ctx, c, D(ctx, c)); },
    placeholder: function (ctx) {
      if (!onChangePage(ctx)) return null;
      var c = chg(ctx), d = D(ctx, c), all = CK().answeredCount(d, c) === d.questions.length;
      var question=d.questions.filter(function (q) {return !c.answers[q.id];})[0];
      return all ? 'Which tests will confirm this change works?' : question && question.options && question.options[0] ? 'e.g. ' + (question.options[0].label || question.options[0]) : '';
    },
    send: function (ctx, text) { return onChangePage(ctx) ? sendMessage(ctx, text) : false; }
  };
  AIAE.bus.on('job', function (e) {
    if (e && e.key === 'change.release' && e.type === 'done' && AIAE.nav.page() === 'change') setTimeout(function () { AIAE.nav.go('operations', { sys: e.sysId, view: 'overview' }); }, 600);
  });
})();
