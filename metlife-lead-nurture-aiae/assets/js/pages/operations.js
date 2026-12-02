/* AIAE Lead Management — pages/operations.js. Owner: package B7.
 * Without ?sys: monitoring list for the current workspace (data-tour monitoring-list).
 * With ?sys: views connections · overview (S38) · health (S39) · campaigns (S40) and the suggestion drawer (S41, ?rec=REC-01).
 * Params: range=24h|7d|30d (default 30d) · journey · source · rec · sim. Content: data/ops.js; changes: data/changes.js. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;
  var openRec = null;
  function ui() { return AIAE.ui; }
  function M() { return AIAE.monitoring; }
  function CK() { return AIAE.changeKit; }
  function C(ctx, sys) { return AIAE.content(sys || ctx.sys, 'monitor') || {}; }
  function charts() { return AIAE.widgets.charts; }
  function range(ctx) { return M().rangeKey(ctx.params.range); }
  function tz(sys) { return U.tzLabel(sys.market); }
  function mk(sys) { return AIAE.market(sys.market) || {}; }
  function chip(sys) { return mk(sys).monitoringChip || (sys.market === 'IN' ? 'Pilot' : 'POC · sample traffic'); }
  function firstId(v) { return Array.isArray(v) ? v[0] : v; }
  function pname(id) { var p = id ? AIAE.person(id) : null; return p ? p.name : 'the approver'; }
  function liveV(sys) { return (sys.revision && (sys.revision.live || sys.revision.working)) || 1; }
  function inUse(sys) { return sys.status === 'in-use'; }
  function evidenceState(sys, c) {
    var connections = M().connectionState(sys);
    if (connections.key !== 'ready') return connections;
    if (!c || !(c.pipeline || []).length || !(c.guardrailStats || []).length) return { key: 'not-configured', label: 'Not configured', tone: 'neutral', icon: 'settings', detail: 'Connect monitoring signals and guardrail evidence to calculate status.' };
    if (!sys.monitor || !sys.monitor.lastRefreshAt) return { key: 'unknown', label: 'Unknown', tone: 'neutral', icon: 'help-circle', detail: 'No monitoring refresh has been recorded.' };
    if (Date.now() - sys.monitor.lastRefreshAt > 24 * 60 * 60e3) return { key: 'stale', label: 'Stale', tone: 'warning', icon: 'clock', detail: 'Evidence is older than 24 hours. Refresh before making a decision.' };
    if ((c.pipeline || []).some(function (n) { return ['failed', 'down'].indexOf(n.status) !== -1; })) return { key: 'failed', label: 'Action needed', tone: 'danger', icon: 'alert-triangle', detail: 'At least one monitored step has failed evidence.' };
    if ((c.pipeline || []).some(function (n) { return n.status === 'watch'; })) return { key: 'watch', label: 'Watch', tone: 'warning', icon: 'alert-circle', detail: 'Current evidence includes a threshold breach or delayed step.' };
    return { key: 'healthy', label: 'Healthy', tone: 'success', icon: 'check-circle', detail: 'Current monitoring signals and configured guardrail checks are within their recorded limits.' };
  }
  function lastRefresh(sys) {
    var at = sys.monitor && sys.monitor.lastRefreshAt;
    if (!at) return 'not refreshed';
    var sec = Math.max(0, Math.round((Date.now() - at) / 1000));
    if (sec < 10) return 'just now';
    if (sec < 60) return sec + 's ago';
    var min = Math.round(sec / 60);
    return min + 'm ago';
  }
  function dayLabels(n) {
    var out = [], MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    for (var i = n - 1; i >= 0; i--) { var d = new Date(Date.now() - i * 86400e3); out.push(d.getDate() + ' ' + MON[d.getMonth()]); }
    return out;
  }
  function q(i) { var m = i * 15; return String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0'); }

  /* ---------------------------------------------------------------- shared pieces */
  function contextBar(ctx) {
    var sys = ctx.sys, state = evidenceState(sys, C(ctx)), partial = M().connectionState(sys).key !== 'ready';
    return h`<div class="p-operations-bar" data-monitor-evidence>
      <div class="p-operations-bar__left">${ctx.view === 'health' ? '' : ui().statusChip({ label: state.label, tone: state.tone, icon: state.icon })}<span><strong>Version ${liveV(sys)}</strong> · Sample evidence · refreshed ${lastRefresh(sys)}</span></div>
      <div class="p-operations-bar__right">${partial ? ui().button({ label: 'Connections', variant: 'secondary', size: 'sm', icon: 'plug', action: 'ops-open-connections' }) : ''}${ui().button({ label: 'Refresh', variant: 'tertiary', size: 'sm', icon: 'refresh', action: 'ops-refresh' })}${ui().button({ label: 'Incidents', variant: 'tertiary', size: 'sm', icon: 'alert-triangle', action: 'ops-open-incidents' })}${ui().segmented({ name: 'range', label: 'Time range', size: 'sm', active: range(ctx), action: 'ops-range', items: [{ key: '24h', label: '24h' }, { key: '7d', label: '7d' }, { key: '30d', label: '30d' }] })}</div>
    </div>`;
  }
  function changeBanner(ctx) {
    var sys = ctx.sys, b = sys.monitor && sys.monitor.banner, open = CK().openChange(sys);
    if (open) return ui().banner({ tone: 'info', icon: 'git-branch', title: open.id + ' in progress: ' + open.title, body: 'Version ' + open.workingVersion + ' is being prepared. Version ' + open.baseVersion + ' keeps running.', actions: [{ label: 'Continue the change', variant: 'secondary', href: ctx.nav.href('change', { sys: sys.id, change: open.id, view: CK().viewFor(open) }) }] });
    if (b && b.kind === 'released') return ui().banner({ tone: 'success', title: 'Version ' + b.version + ' released', body: 'Version ' + b.base + ' is kept. You can roll back at any time.', actions: [{ label: 'Roll back to Version ' + b.base, variant: 'secondary', href: ctx.nav.href('change', { sys: sys.id, change: b.changeId, view: 'release' }) }], dismissAction: 'ops-dismiss-banner' });
    if (b && b.kind === 'rolled-back') return ui().banner({ tone: 'warning', title: 'Rolled back to Version ' + b.version, body: 'Version ' + b.from + ' is no longer running. Records are kept.', dismissAction: 'ops-dismiss-banner' });
    return '';
  }
  function recRows(ctx, list, tour) {
    var sys = ctx.sys;
    if (!list.length) return h`<p class="p-operations-muted"${U.raw(tour ? ' data-tour="' + tour + '"' : '')}>No open suggestions. AIAE adds one when the evidence is strong enough.</p>`;
    return h`<ul class="p-operations-recs"${U.raw(tour ? ' data-tour="' + tour + '"' : '')}>${list.map(function (r) {
      var st = M().recState(sys, r.id).status;
      var label = { pending: 'Waiting for a decision', sent: 'Sent for a decision', accepted: 'Accepted', 'in-change': 'Change in progress', released: 'Released', declined: 'Declined' }[st] || st;
      var tone = { pending: 'info', sent: 'info', 'in-change': 'ai', released: 'success', declined: 'neutral', accepted: 'success' }[st] || 'neutral';
      return h`<li><button type="button" class="p-operations-rec" data-action="ops-open-rec" data-rec="${r.id}">
        <span class="p-operations-rec__top">${ui().tag({ label: r.kind === 'technical' ? 'Technical' : 'Business', kind: 'neutral', icon: r.kind === 'technical' ? 'wrench' : 'target' })}<span class="p-operations-rec__id">${r.id}</span>${ui().statusChip({ label: label, tone: tone })}</span>
        <span class="p-operations-rec__title">${r.title}</span>
        <span class="p-operations-rec__meta">${ui().icon('trend-up', { size: 14 })}${r.impact} · ${r.validation || r.sample}</span>
      </button></li>`;
    })}</ul>`;
  }
  function reviewableSuggestions(ctx, list) {
    return (list || []).filter(function (r) {
      return ['pending', 'sent'].indexOf(M().recState(ctx.sys, r.id).status) !== -1;
    });
  }
  function notInUse(ctx) {
    var sys = ctx.sys, gc = AIAE.content(sys, 'golive') || {}, K = AIAE.golive;
    var list = (gc.items || []).map(function (it) { return { label: it.title, ok: K.itemDone(sys, gc, it) }; });
    var cur = ctx.lifecycle.progress(sys).currentStage;
    return ui().emptyState({ illustration: 'not-live', boxed: true, title: (sys.shortName || sys.name) + ' is not in use yet', body: 'Monitoring starts after the ' + (sys.market === 'IN' ? 'pilot' : 'POC') + ' is accepted. These items come first:', list: list, actions: [{ label: 'Continue: ' + AIAE.stageLabel(cur, sys.market), variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(sys, cur) }] });
  }
  function sim(ctx) {
    if (ctx.sim === 'loading') return h`<div class="p-operations-stack">${ui().skeleton({ kind: 'tiles', count: 5 })}${ui().skeleton({ kind: 'canvas' })}${ui().skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'normal', boxed: true, title: 'No traffic in this time range yet', body: 'Sample traffic appears here as leads move through the system. Try a longer range.', actions: [{ label: 'Show the last 30 days', variant: 'primary', action: 'ops-clear-sim' }] });
    if (ctx.sim === 'error') return ui().errorState({ title: 'Monitoring didn’t load', body: 'Something went wrong while reading the monitoring numbers. Nothing in the system changed. Try again.', retryAction: 'ops-clear-sim' });
    return null;
  }
  function guard(ctx, fn) { var s = sim(ctx); if (s) return s; if (!ctx.sys) return listView(ctx); if (!inUse(ctx.sys) && ctx.view !== 'connections') return notInUse(ctx); return fn(ctx); }

  /* The system is live but no lead counts have been recorded yet — the same wording as
     the not-in-use state, one step further along. */
  function noFunnel(ctx) {
    var sys = ctx.sys;
    return ui().emptyState({
      illustration: 'not-live', boxed: true,
      title: 'No campaign evidence yet',
      body: 'Counts appear here once leads move through ' + (sys.shortName || sys.name) + '. Connect the monitoring sources and refresh to read them.',
      list: [
        { label: 'Application database reads', detail: 'Captured, consented and handed to sales counts.' },
        { label: 'Campaign delivery events', detail: 'Sent, delivered, failed and unsubscribed.' }
      ],
      actions: [{ label: 'Connect monitoring sources', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.href('operations', { sys: sys.id, view: 'connections' }) }]
    });
  }

  /* ---------------------------------------------------------------- connections */
  var ENVIRONMENT_FIELDS = ['url', 'environment', 'region', 'resourceGroup', 'identity', 'database', 'logs', 'metrics', 'campaign', 'sales', 'langsmith', 'alerts'];
  var SOURCE_FIELDS = [
    { id: 'database', label: 'Application database', hint: 'Ask the Data Owner for the database resource name and the approved reporting views.', example: 'lead-management-prod / monitoring views', required: true },
    { id: 'logs', label: 'Application logs', hint: 'Ask Operations for the log workspace and the application log table.', example: 'lead-management-prod-logs / AppTraces', required: true },
    { id: 'metrics', label: 'Metrics and traces', hint: 'Select the Application Insights resource that receives metrics and traces from this system.', example: 'lead-management-prod-insights', required: true },
    { id: 'campaign', label: 'Campaign delivery events', hint: 'Use the connection reference for delivery, failure and unsubscribe events.', example: 'campaign-events-readonly', required: true },
    { id: 'sales', label: 'Sales handoff outcomes', hint: 'Use the read-only connection reference for handoff and first-contact results.', example: 'sales-handoff-readonly', required: true },
    { id: 'langsmith', label: 'LangSmith AI traces', hint: 'Add the trace collection if this system uses AI. Keep sensitive prompt values redacted.', example: 'lead-management-prod-traces' },
    { id: 'alerts', label: 'Alert destination', hint: 'Use an approved Teams or email destination reference.', example: 'lead-management-operations' }
  ];
  function environmentConfig(ctx) {
    var saved = ctx.sys.monitor && ctx.sys.monitor.environment;
    if (saved) return saved;
    if (AIAE.preview && ctx.params.setup) return {
      url: 'https://lead-management.example.invalid', environment: 'production', region: 'India',
      resourceGroup: 'lead-management-prod', identity: 'aiae-monitoring-reader',
      database: 'lead-management-prod / monitoring views', logs: 'lead-management-prod-logs / AppTraces',
      metrics: 'lead-management-prod-insights', campaign: 'campaign-events-readonly', sales: 'sales-handoff-readonly',
      langsmith: 'lead-management-prod-traces', alerts: 'lead-management-operations'
    };
    return { environment: 'production', region: 'India' };
  }
  function liveSetup(ctx) {
    var step = ['environment', 'sources', 'check'].indexOf(ctx.params.setup);
    if (step < 0) return '';
    var config = environmentConfig(ctx);
    var titles = ['Identify the live environment', 'Connect monitoring sources', 'Check monitoring readiness'];
    var body;
    if (step === 0) body = h`<div class="p-operations-setup__fields">
      ${ui().input({ name: 'url', label: 'Live application URL', value: config.url || '', type: 'url', required: true, placeholder: 'https://your-system.example.invalid', help: 'Use the deployed application address supplied by the Deployment Owner.' })}
      ${ui().select({ name: 'environment', label: 'Environment', value: config.environment, options: [{ value: 'production', label: 'Production' }, { value: 'uat', label: 'User testing' }] })}
      ${ui().input({ name: 'region', label: 'Region', placeholder: 'India', value: 'India', readonly: true })}
      ${ui().input({ name: 'resourceGroup', label: 'Azure resource group', value: config.resourceGroup || '', required: true, placeholder: 'rg-lead-management-prod' })}
      ${ui().input({ name: 'identity', label: 'Monitoring identity or connection reference', value: config.identity || '', required: true, placeholder: 'lead-monitoring-readonly', help: 'Your cloud administrator grants this identity access to the selected resources. Store credentials in the approved vault.' })}
    </div>`;
    else if (step === 1) body = h`<div class="p-operations-setup__sources">${SOURCE_FIELDS.map(function (source) {
      return ui().input({ name: source.id, label: source.label, value: config[source.id] || '', required: !!source.required, optional: !source.required, placeholder: source.example, help: source.hint });
    })}</div>`;
    else body = h`<div class="p-operations-setup__review">
      ${ui().dl([{ label: 'System', value: ctx.sys.name }, { label: 'Application', value: config.url || 'Not provided' }, { label: 'Environment', value: config.environment === 'uat' ? 'User testing' : 'Production' }, { label: 'Region', placeholder: 'India', value: 'India' }, { label: 'Monitoring identity', value: config.identity || 'Not provided' }])}
      <ul class="p-operations-checks">${[
        ['Environment access', 'Confirm the monitoring service can reach the application and selected resources.'],
        ['Read-only access', 'Confirm the identity can read the approved views and logs without changing data.'],
        ['Recent evidence', 'Read a recent database record, log event, metric and delivery or handoff result.'],
        ['Analysis and alerts', 'Confirm the first analysis appears in System health and a test alert reaches the selected destination.']
      ].map(function (check) { return h`<li>${ui().icon('circle', { size: 16 })}<div><strong>${check[0]}</strong><p>${check[1]}</p></div><span>Live check pending</span></li>`; })}</ul>
      <p class="p-operations-muted" role="status" data-setup-result>${config.demoCheckedAt ? 'Sample check complete. Live connectivity has not been tested.' : 'Live checks run through the monitoring service after deployment. This demo can check the setup fields only.'}</p>
    </div>`;
    return h`<section class="p-operations-setup" data-setup-step="${ctx.params.setup}">
      <ol class="p-operations-setup__steps" aria-label="Connection setup">${['Environment', 'Sources', 'Check'].map(function (label, index) { return h`<li${index === step ? U.raw(' aria-current="step"') : ''}><span>${index + 1}</span>${label}</li>`; })}</ol>
      <div class="p-operations-setup__card">
      <header data-tour="live-setup"><h2>${titles[step]}</h2><p>${ctx.sys.name} · Version ${liveV(ctx.sys)}</p></header>
      <p class="p-operations-setup__notice">Demo setup · No live environment is contacted. Use resource names and connection references only.</p>
      <form id="monitoring-setup-form" data-form="ops-setup">${body}<p class="p-operations-setup__error" data-setup-error role="alert"></p></form>
      </div>
      <footer>${ui().button({ label: step ? 'Back' : 'Cancel', variant: 'secondary', icon: 'arrow-left', action: 'ops-setup-back' })}
      ${step < 2 ? ui().button({ label: 'Save and continue', variant: 'primary', iconRight: 'arrow-right', action: 'ops-setup-next' }) : h`${ui().button({ label: 'Run sample check', variant: 'secondary', icon: 'refresh', action: 'ops-setup-check' })}${ui().button({ label: 'Save setup', variant: 'primary', icon: 'check', action: 'ops-setup-finish' })}`}</footer>
    </section>`;
  }
  function missingEnvironmentFields(config) {
    return ['url', 'resourceGroup', 'identity'].concat(SOURCE_FIELDS.filter(function (x) { return x.required; }).map(function (x) { return x.id; })).filter(function (key) { return !config[key]; });
  }
  function saveEnvironment(ctx, validate) {
    if (AIAE.preview) return true;
    var form = document.querySelector('#monitoring-setup-form');
    if (!form || (validate && !form.reportValidity())) return false;
    var config = Object.assign({}, environmentConfig(ctx));
    new FormData(form).forEach(function (value, key) { if (ENVIRONMENT_FIELDS.indexOf(key) !== -1) config[key] = String(value).trim(); });
    if (config.url) {
      try {
        var url = new URL(config.url);
        if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash) throw new Error('url');
      } catch (_) { form.querySelector('[data-setup-error]').textContent = 'Enter an HTTPS application URL without credentials, query parameters or a fragment.'; return false; }
    }
    config.region = 'India';
    if (validate && ctx.params.setup === 'check' && missingEnvironmentFields(config).length) {
      form.querySelector('[data-setup-error]').textContent = 'Complete the environment and required source fields before saving the setup.';
      return false;
    }
    config.status = missingEnvironmentFields(config).length ? 'draft' : 'configured';
    if (ENVIRONMENT_FIELDS.some(function (key) { return config[key] !== environmentConfig(ctx)[key]; })) config.demoCheckedAt = null;
    var sid = ctx.sys.id;
    ctx.store.commit('Save monitoring environment', function (st) {
      var sys = st.systems[sid];
      sys.monitor = sys.monitor || {};
      sys.monitor.environment = config;
    });
    return true;
  }
  function connectionStatus(row) {
    if (row.status === 'available') return { label: 'Built in', tone: 'success', icon: 'check-circle' };
    if (row.status === 'connected') return { label: row.mode === 'demo' ? 'Demo connected' : 'Connected', tone: row.mode === 'demo' ? 'info' : 'success', icon: 'check-circle' };
    if (row.status === 'failed') return { label: 'Check failed', tone: 'danger', icon: 'alert-triangle' };
    if (row.status === 'needs-approval') return { label: 'Approval needed', tone: 'warning', icon: 'clock' };
    return { label: 'Not connected', tone: 'neutral', icon: 'minus-circle' };
  }
  function handoverConfirmation(ctx) {
    if (ctx.params.handover !== '1' && !(ctx.sys.golive && ctx.sys.golive.released)) return '';
    var gate = (ctx.sys.gates && ctx.sys.gates.golive) || {};
    var approver = gate.approvedBy ? AIAE.person(gate.approvedBy) : null;
    var v = liveV(ctx.sys);
    return h`<section class="p-operations-handover" data-monitor-handover data-tour="monitoring-handover">
      <span class="p-operations-handover__icon" aria-hidden="true">${ui().icon('check-circle', { size: 20 })}</span>
      <div><h2>Handover complete for ${ctx.sys.name}</h2><p>Version ${v} handover approved${approver ? ' by ' + approver.name : ''}. Connect the deployed environment to begin live monitoring.</p></div>
      ${ui().statusChip({ label: 'Version ' + v + ' approved', tone: 'success', icon: 'check' })}
    </section>`;
  }
  function connections(ctx) {
    var sys = ctx.sys, rows = M().connectionRows(sys), state = M().connectionState(sys);
    if (['environment', 'sources', 'check'].indexOf(ctx.params.setup) !== -1) return liveSetup(ctx);
    var config = environmentConfig(ctx);
    return h`<div class="p-operations-stack" data-tour="monitoring-connections">
      ${handoverConfirmation(ctx)}
      <section class="p-operations-environment" data-tour="live-environment">
        <div><h2>Live environment</h2><p>${config.url || 'Add the deployed application and its monitoring sources.'}</p><span>${config.status === 'draft' ? 'Setup incomplete' : config.url ? 'Setup saved · live checks pending' : 'Not configured'} · India</span></div>
        ${ui().button({ label: config.url ? 'Edit environment setup' : 'Connect live environment', variant: 'primary', icon: 'plug', action: 'ops-setup-open' })}
      </section>
      <section class="p-operations-ready" data-monitor-readiness>
        <div class="p-operations-ready__state">${ui().icon(state.icon, { size: 20 })}<div><h2>${state.label}</h2><p>Sample evidence only. ${state.detail} Live checks are pending.</p></div></div>
        <span class="u-subtle">${rows.filter(function (x) { return ['connected', 'available'].indexOf(x.status) !== -1; }).length} of ${rows.length} sources available</span>
      </section>
      <section class="p-operations-card p-operations-card--flush">
        <div class="p-operations-card__head p-operations-card__head--padded"><div><h2>Sample evidence sources</h2><p class="p-operations-muted">Demo data for this system. Live source checks remain pending until a monitoring service is connected.</p></div></div>
        <ul class="p-operations-connections">${rows.map(function (row) {
          var status = connectionStatus(row);
          return h`<li data-monitor-connection="${row.id}"><button type="button" class="p-operations-connection" data-action="ops-open-connection" data-connection="${row.id}">
            <span class="p-operations-connection__icon">${ui().icon(row.icon, { size: 18 })}</span>
            <span class="p-operations-connection__main"><strong>${row.name}</strong><span>${row.provider}</span></span>
            <span class="p-operations-connection__data"><strong>Data read</strong><span>${row.data}</span></span>
            <span class="p-operations-connection__state">${ui().statusChip(status)}<span>${row.builtIn ? 'Available with every run' : 'Read-only'}</span></span>
            ${ui().icon('chevron-right', { size: 16 })}
          </button></li>`;
        })}</ul>
      </section>
      <section class="p-operations-controls" data-monitor-controls>
        <div><span class="p-operations-controls__icon">${ui().icon('shield-check', { size: 18 })}</span><div><h2>Monitoring boundaries</h2><p>Read-only access · approved fields only · ${sys.market === 'IN' ? 'India region' : 'Japan region'} · approved retention · sensitive values removed from evidence and traces.</p></div></div>
        <p>AIAE can analyse and propose an action. It cannot restart services, change capacity or apply repairs.</p>
      </section>
    </div>`;
  }

  /* ---------------------------------------------------------------- overview (S38) */
  function healthBanner(ctx) {
    var c = C(ctx), state = evidenceState(ctx.sys, c);
    return h`<section class="p-operations-health" data-tour="health-banner">
      <span class="p-operations-health__dot" data-status="${state.key}" aria-hidden="true">${ui().icon(state.icon, { size: 20 })}</span>
      <div class="p-operations-health__text"><h2 class="p-operations-health__title">${state.label}</h2><p>${state.detail} ${c.healthBody || ''}</p>
        <div class="p-operations-chips">${(c.guardrails || []).map(function (g) { return ui().tag({ label: g.label, icon: g.icon, tone: state.tone }); })}</div></div>
      ${c.watch ? ui().button({ label: c.watch.label, variant: 'secondary', size: 'sm', iconRight: 'arrow-right', href: ctx.nav.href('operations', { sys: ctx.sys.id, view: c.watch.view }) }) : ''}
    </section>`;
  }
  function kpis(ctx) {
    var r = range(ctx);
    return h`<div class="p-operations-kpis">${(C(ctx).kpis || []).slice(0, 3).map(function (k) {
      return ui().kpiTile({ label: k.label, value: k.values[r], unit: k.unit === '%' ? '%' : k.unit, delta: k.deltas ? k.deltas[r] : null, deltaTone: k.tones ? k.tones[r] : 'neutral', hint: k.hint, spark: k.spark });
    })}</div>`;
  }
  function funnelChart(ctx, tour, filters) {
    var c = C(ctx), r = range(ctx);
    var st = M().funnel(ctx.sys, c, r, filters);
    var withPrev = !!c.funnelPrev && tour === 'campaign-funnel';
    return h`<div${U.raw(' data-tour="' + tour + '"')}>${charts().funnel({ title: 'Lead funnel · ' + M().RANGE[r].label, stages: st.map(function (s) { return { label: s.label, value: s.value, prev: withPrev ? s.prev : undefined }; }), dropText: c.dropText || undefined, prevLabel: M().RANGE[r].prevLabel })}</div>`;
  }
  function decisions(ctx) {
    var list = (ctx.sys.audit || []).filter(function (a) { return /approved|released|started change|rolled back|declined|accepted|checked compliance/.test(a.action || '') && (!a.gate || a.gate === 'uat' || a.gate === 'golive' || a.gate === null); }).slice(-6).reverse();
    return ui().timeline(list.map(function (a) { return { label: a.detail || a.action, status: 'done', time: U.fmtDate(a.at, ctx.sys.market) }; }), { label: 'Recent decisions' });
  }
  function overview(ctx) {
    var c = C(ctx), r = range(ctx), st = M().funnel(ctx.sys, c, r);
    var last = st[st.length - 1] || { value: 0 };
    var sugg = c.suggestions || [];
    return h`<div class="p-operations-stack">${contextBar(ctx)}${changeBanner(ctx)}${kpis(ctx)}
      <div class="p-operations-grid">
        <section class="p-operations-card"><div class="p-operations-hero"><span class="p-operations-hero__n">${M().fmtN(last.value)}</span><span>${c.heroLabel} · ${M().RANGE[r].label}</span></div>${funnelChart(ctx, 'funnel')}</section>
        <section class="p-operations-card"><div class="p-operations-card__head"><h2>AIAE suggestions</h2><span class="u-subtle">${M().pendingCount(ctx.sys, c)} waiting</span></div><p class="p-operations-muted">Nothing changes until the right person approves.</p>${readOnlyNote(ctx)}${recRows(ctx, sugg, 'suggestions')}</section>
      </div>
    </div>`;
  }

  /* ---------------------------------------------------------------- health (S39) */
  function nodeTip(n) { return 'p95 ' + n.p95 + ' · errors ' + n.errors; }
  function pipeline(ctx) {
    return h`<section class="p-operations-card"><div class="p-operations-card__head"><h2>Lead flow, step by step</h2><span class="u-subtle">Select a step for details</span></div>
      <ol class="p-operations-pipe" data-tour="pipeline-map">${(C(ctx).pipeline || []).map(function (n) {
        return h`<li class="p-operations-pipe__item"><button type="button" class="p-operations-node" data-status="${n.status}" data-action="ops-node" data-node="${n.id}" title="${nodeTip(n)}">
          <span class="p-operations-node__icon">${ui().icon(n.icon, { size: 16 })}</span><span class="p-operations-node__label">${n.label}</span>
          <span class="p-operations-node__stat">${n.status === 'watch' ? 'Watch' : 'Healthy'} · ${n.p95}</span><span class="p-operations-node__tip" aria-hidden="true">${nodeTip(n)}</span></button></li>`;
      })}</ol></section>`;
  }
  function p95Chart(ctx, n) {
    var c = C(ctx), p = c.p95, r = range(ctx), sys = ctx.sys;
    if (r === '24h' || !n) return charts().line({ title: 'p95 send delay · today' + (r === '24h' ? '' : ' (15-minute steps)'), labels: p.quarter.map(function (v, i) { return q(i); }), series: [{ label: 'p95 send delay', values: p.quarter }], unit: p.unit, threshold: { value: p.limit, label: 'Limit ' + p.limit + ' ' + p.unit }, window: { from: p.spikeAt, to: p.spikeAt + 1, label: p.windowLabel }, tz: tz(sys), xEvery: 16, height: 220 });
    var vals = r === '7d' ? p.daily7 : p.daily30;
    return h`${charts().line({ title: 'p95 send delay · daily', labels: dayLabels(vals.length), series: [{ label: 'p95 send delay', values: vals }], unit: p.unit, threshold: { value: p.limit, label: 'Limit ' + p.limit + ' ' + p.unit }, xTitle: 'Day (' + tz(sys) + ')', height: 220 })}<p class="p-operations-muted">${p.dailyNote}</p>`;
  }
  function health(ctx) {
    var c = C(ctx), r = range(ctx), f = c.failures, sys = ctx.sys, state = evidenceState(sys, c);
    var bars = r === '24h' ? f.hourly.map(function (v, i) { return { label: String(i).padStart(2, '0') + ':00', value: v }; }) : (r === '7d' ? f.daily7 : f.daily30).map(function (v, i, a) { return { label: dayLabels(a.length)[i], value: v }; });
    var findings = reviewableSuggestions(ctx, c.suggestions || []);
    return h`<div class="p-operations-stack">${contextBar(ctx)}${changeBanner(ctx)}
      <section class="p-operations-status">
        <div class="p-operations-status__cell">${ui().statusChip({ label: state.label, tone: state.tone, icon: state.icon })}<span class="u-subtle">${state.detail}</span></div>
        <div class="p-operations-status__cell">${charts().ring(c.uptime[r], { size: 64, valueLabel: c.uptime[r] + '%', tone: 'success', label: 'Uptime' })}<span class="u-subtle">Uptime · ${M().RANGE[r].label}</span></div>
        <div class="p-operations-status__cell"><span class="p-operations-status__big">${c.incidents}</span><span class="u-subtle">Open incidents</span>${ui().linkButton({ label: 'View incident history', action: 'ops-open-incidents' })}</div>
      </section>
      ${pipeline(ctx)}
      <section class="p-operations-card">${p95Chart(ctx)}</section>
      <div class="p-operations-grid">
        <section class="p-operations-card">${charts().bars({ title: 'Delivery failures per ' + (r === '24h' ? 'hour (' + tz(sys) + ')' : 'day'), items: bars, orientation: 'vertical', band: r === '24h' ? { from: f.peakAt, to: f.peakAt + 1, label: f.peakLabel } : undefined, height: 150, labelEvery: r === '24h' ? 4 : (r === '7d' ? 1 : 5) })}</section>
        <section class="p-operations-card"><div class="p-operations-card__head"><h2>Guardrails</h2></div>
          <ul class="p-operations-guards">${(c.guardrailStats || []).map(function (g) {
            return h`<li><button type="button" class="p-operations-guard" data-action="ops-guard" data-guard="${g.id}">${ui().icon('check-circle', { size: 16 })}<span><span class="p-operations-guards__label">${g.label}</span><span class="p-operations-guards__val">${M().fillScale(g.value, g.scale, r)} ${g.valueNote || ''}</span><span class="u-subtle">${M().fillScale(g.detail, g.scale, r)}</span></span></button></li>`;
          })}</ul></section>
      </div>
      <section class="p-operations-card" data-tour="suggestions"><div class="p-operations-card__head"><h2>Suggestions to review</h2><span class="u-subtle">${findings.length} waiting</span></div>${readOnlyNote(ctx)}${recRows(ctx, findings)}</section>
    </div>`;
  }

  /* ---------------------------------------------------------------- campaigns (S40) */
  function campaigns(ctx) {
    var c = C(ctx), r = range(ctx), fl = c.filters || {}, p = ctx.params;
    var filters = { journey: p.journey, source: p.source, channel: p.channel };
    var st = M().funnel(ctx.sys, c, r, filters);
    /* A system built outside the demo tour records no funnel stages, so there is nothing to
       chart yet. Say that plainly instead of rendering an empty grid. */
    if (!st.length) return h`<div class="p-operations-stack">${contextBar(ctx)}${changeBanner(ctx)}${noFunnel(ctx)}</div>`;
    var bd = c.breakdowns || {};
    /* Breakdown counts are read at a configured stage index; clamp it so content that names a
       stage this system does not have reports 0 rather than throwing. */
    var stageValue = function (f, i) { var rows = M().funnel(ctx.sys, c, r, f); return (rows[i] || rows[rows.length - 1] || { value: 0 }).value; };
    var jBars = (fl.journeys || []).map(function (j) { return { label: j.label, value: stageValue({ journey: j.value, source: p.source }, bd.journeyStage || 0) }; });
    var sBars = (fl.sources || []).map(function (s) { return { label: s.label, value: stageValue({ source: s.value, journey: p.journey }, bd.sourceStage || 0) }; });
    var sel = function (name, label, list, all) {
      return ui().select({ name: name, label: label, value: p[name] || '', action: 'ops-filter', data: { filter: name }, options: [{ value: '', label: all }].concat(list.map(function (x) { return { value: x.value, label: x.label + (x.tier === 'future' ? ' (future)' : ''), disabled: x.tier === 'future' }; })) });
    };
    var deltas = st.map(function (s) { var d = s.prev ? Math.round((s.value - s.prev) / s.prev * 100) : null; return h`<li><span>${s.label}</span><strong data-tone="${d === null ? '' : d >= 0 ? 'up' : 'down'}">${d === null ? '—' : (d >= 0 ? '+' : '−') + Math.abs(d) + '%'}</strong></li>`; });
    return h`<div class="p-operations-stack">${contextBar(ctx)}${changeBanner(ctx)}
      <div class="p-operations-filters">${sel('journey', 'Journey', fl.journeys || [], 'All journeys')}${sel('channel', 'Channel', fl.channels || [], 'All channels')}${sel('source', 'Source', fl.sources || [], 'All sources')}</div>
      <div class="p-operations-grid">
        <section class="p-operations-card">${funnelChart(ctx, 'campaign-funnel', filters)}</section>
        <section class="p-operations-card"><div class="p-operations-card__head"><h2>Change vs ${M().RANGE[r].prevLabel}</h2></div><ul class="p-operations-deltas">${deltas}</ul></section>
      </div>
      <div class="p-operations-grid p-operations-grid--even">
        <section class="p-operations-card">${charts().bars({ title: bd.journeyTitle, items: jBars, labelWidth: 200 })}</section>
        <section class="p-operations-card">${charts().bars({ title: bd.sourceTitle, items: sBars, tone: 'series-3', labelWidth: 200 })}</section>
      </div>
      <div class="p-operations-grid p-operations-grid--even">
        <section class="p-operations-card"><div class="p-operations-card__head"><h2>Stuck leads</h2></div><ul class="p-operations-stuck">${(c.stuck || []).map(function (s) {
          return h`<li>${ui().icon(s.icon || 'clock', { size: 16 })}<div><span class="p-operations-stuck__title">${s.label.replace('{n}', M().fmtN(M().scale(s.count, r)))}</span><span class="u-subtle">${s.reason}</span>${s.recId ? ui().linkButton({ label: 'See suggestion ' + s.recId, action: 'ops-open-rec', data: { rec: s.recId } }) : ''}</div></li>`;
        })}</ul></section>
        <section class="p-operations-card"><div class="p-operations-card__head"><h2>AIAE suggestions</h2></div>${recRows(ctx, (c.suggestions || []).filter(function (s) { return s.kind === 'business'; }))}</section>
      </div>
    </div>`;
  }

  /* ---------------------------------------------------------------- monitoring list (no sys) */
  var WORKSPACE_SOURCES = [
    { id: 'database', name: 'Application database', icon: 'database', provider: 'Azure SQL', placeholder: 'lead-management-prod-db' },
    { id: 'logs', name: 'Application logs', icon: 'file-text', provider: 'Azure Monitor', placeholder: 'lead-management-prod-logs' },
    { id: 'metrics', name: 'Metrics and traces', icon: 'activity', provider: 'Application Insights', placeholder: 'lead-management-prod-insights' },
    { id: 'langsmith', name: 'LangSmith AI traces', icon: 'sparkles', provider: 'LangSmith', placeholder: 'lead-management-prod-traces' },
    { id: 'alerts', name: 'Alert destination', icon: 'bell', provider: 'Microsoft Teams', placeholder: 'Lead Management Operations' }
  ];
  var monitoringSystemId = null;
  function monitoringSystems(ctx) { return ctx.lifecycle.systemsInWorkspace(ctx.state, ctx.session.workspaceId); }
  function monitoringSystem(ctx, requestedId) {
    var systems = monitoringSystems(ctx);
    var id = requestedId || (ctx.sys && ctx.sys.id) || monitoringSystemId || ctx.session.p_monitoringSystemId;
    return systems.filter(function (sys) { return sys.id === id; })[0] || systems[0] || null;
  }
  function systemConnectionMap(ctx, systemId) { return ((ctx.session.p_monitoringConnections || {})[systemId]) || {}; }
  function systemConnection(ctx, systemId, sourceId) { return systemConnectionMap(ctx, systemId)[sourceId] || {}; }
  function workspaceConnectionBody(ctx, sys) {
    var systems = monitoringSystems(ctx);
    return h`<div class="p-operations-monitoring-system">${ui().select({ name: 'monitoring-system', label: 'System', value: sys.id, action: 'ops-select-monitor-system', options: systems.map(function (item) { return { value: item.id, label: item.name }; }) })}</div>
    <p class="p-operations-muted">Sample connections. Live setup and verification belong to this system's Connections screen.</p>
    <div class="p-operations-workspace-sources">${WORKSPACE_SOURCES.map(function (source) {
      var value = systemConnection(ctx, sys.id, source.id), connected = value.status === 'connected';
      return h`<section class="p-operations-workspace-source" data-workspace-monitor-source="${source.id}">
        <span class="p-operations-workspace-source__icon" aria-hidden="true">${ui().icon(source.icon, { size: 18 })}</span>
        <span class="p-operations-workspace-source__main"><strong>${source.name}</strong><span>${value.provider || source.provider}${value.endpoint ? ' · ' + value.endpoint : ''}</span></span>
        <span class="p-operations-workspace-source__status">${ui().statusChip({ label: connected ? 'Connected · demo' : 'Not connected', tone: connected ? 'info' : 'neutral' })}</span>
        <span class="p-operations-workspace-source__actions">${connected ? ui().iconButton({ label: 'Test ' + source.name, icon: 'refresh', size: 'sm', action: 'ops-test-workspace-source', data: { source: source.id, system: sys.id } }) : ''}${ui().iconButton({ label: (connected ? 'Edit ' : 'Connect ') + source.name, icon: connected ? 'edit' : 'plug', size: 'sm', action: 'ops-edit-workspace-source', data: { source: source.id, system: sys.id } })}${connected ? ui().iconButton({ label: 'Disconnect ' + source.name, icon: 'link', size: 'sm', action: 'ops-disconnect-workspace-source', data: { source: source.id, system: sys.id } }) : ''}</span>
      </section>`;
    })}</div>`;
  }
  function openWorkspaceMonitoring(ctx, requestedId) {
    var sys = monitoringSystem(ctx, requestedId);
    if (!sys) { ui().toast({ tone: 'info', text: 'Create a system before connecting monitoring.' }); return; }
    monitoringSystemId = sys.id;
    var connected = WORKSPACE_SOURCES.filter(function (s) { return systemConnection(ctx, sys.id, s.id).status === 'connected'; }).length;
    ui().sheet.open({ title: 'Monitoring connections · ' + sys.name, description: connected + ' of ' + WORKSPACE_SOURCES.length + ' sample connections', width: 620, body: workspaceConnectionBody(ctx, sys), footer: h`${ui().button({ label: 'Close', variant: 'secondary', action: 'overlay-close' })}${ui().button({ label: 'Set up live environment', variant: 'primary', icon: 'plug', href: ctx.nav.href('operations', { sys: sys.id, view: 'connections', setup: 'environment' }) })}` });
  }
  function editWorkspaceSource(ctx, id, systemId) {
    var source = WORKSPACE_SOURCES.filter(function (s) { return s.id === id; })[0];
    var sys = monitoringSystem(ctx, systemId);
    if (!source || !sys) return;
    var current = systemConnection(ctx, sys.id, id), connected = current.status === 'connected';
    ui().modal.open({
      title: (connected ? 'Edit ' : 'Connect ') + source.name,
      description: sys.name + ' · sample connection only', size: 'sm',
      body: h`<div class="c-form-stack">${ui().input({ name: 'provider', label: 'Provider', placeholder: 'Azure Monitor', value: current.provider || source.provider })}${ui().input({ name: 'endpoint', label: 'Connection reference', value: current.endpoint || '', required: true, placeholder: source.placeholder })}</div>`,
      primary: { label: connected ? 'Save changes' : 'Save sample connection', icon: connected ? 'check' : 'plug' }, secondary: 'Cancel'
    }).then(function (v) {
      if (v !== 'primary') return;
      var data = ui().modal.lastData || {}, sid = sys.id;
      ctx.store.commit(connected ? 'Edit monitoring connection' : 'Connect monitoring source', function (st) {
        st.session.p_monitoringConnections = st.session.p_monitoringConnections || {};
        st.session.p_monitoringConnections[sid] = st.session.p_monitoringConnections[sid] || {};
        st.session.p_monitoringConnections[sid][id] = { status: 'connected', mode: 'demo', provider: String(data.provider || source.provider).trim(), endpoint: String(data.endpoint || '').trim(), checkedAt: Date.now() };
      });
      ui().sheet.close();
      ui().toast({ tone: 'info', text: source.name + ' sample connection saved. No live service was contacted.' });
    });
  }
  function listView(ctx) {
    var s = sim(ctx); if (s) return s;
    var all = ctx.lifecycle.systemsInWorkspace(ctx.state, ctx.session.workspaceId);
    var used = all.filter(inUse), other = all.filter(function (x) { return !inUse(x); });
    return h`<div class="p-operations-stack" data-tour="monitoring-list">
      <section><div class="p-operations-listhead"><div><h2 class="p-operations-h">In use · ${used.length}</h2><p class="p-operations-muted">Connect evidence sources separately for each system.</p></div>${ui().button({ label: 'Manage connections', variant: 'secondary', icon: 'plug', action: 'ops-manage-workspace-monitoring', disabled: !all.length })}</div>
      ${used.length ? h`<div class="p-operations-list">${used.map(function (sys) {
        var c = C(ctx, sys), f = M().funnel(sys, c, '30d'), last = f[f.length - 1] || { value: 0 }, first = f[0] || { value: 0 }, n = M().pendingCount(sys, c);
        var state = evidenceState(sys, c);
        return h`<article class="p-operations-sys"><div class="p-operations-sys__head"><span class="p-operations-sys__dot" data-status="${state.key}" aria-hidden="true"></span><a class="p-operations-sys__name" href="${ctx.nav.href('operations', { sys: sys.id, view: 'overview' })}">${sys.name}</a></div>
          <div class="u-row">${ui().marketTag(sys.market)}${ui().tag({ label: chip(sys), tone: 'success' })}${ui().tag({ label: 'Version ' + liveV(sys) })}</div>
          <div class="p-operations-sys__nums"><div><strong>${M().fmtN(first.value)}</strong><span>${first.label}</span></div>${ui().icon('arrow-right', { size: 14 })}<div><strong>${M().fmtN(last.value)}</strong><span>${last.label}</span></div>${charts().sparkline(((c.kpis || [])[0] || {}).spark || [], { width: 120, height: 32 })}</div>
          <div class="p-operations-sys__foot"><span>${ui().statusChip({ label: state.label, tone: state.tone, icon: state.icon })}</span><span class="u-subtle">${n ? n + ' suggestion' + (n > 1 ? 's' : '') + ' waiting' : 'No open suggestions'}</span></div></article>`;
      })}</div>` : ui().emptyState({ compact: true, icon: 'activity', title: 'No systems in use', body: 'Monitoring data appears after release. You can connect the evidence sources now.', actions: [ui().button({ label: 'View systems', variant: 'tertiary', href: ctx.nav.href('systems', {}) })] })}</section>
      ${other.length ? h`<section><h2 class="p-operations-h">Not in use yet · ${other.length}</h2><ul class="p-operations-other">${other.map(function (sys) {
        var pr = ctx.lifecycle.progress(sys);
        return h`<li><a href="${ctx.nav.systemHref(sys, { view: 'overview' })}">${sys.name}</a><span class="u-subtle">${AIAE.stageLabel(pr.currentStage, sys.market)}</span>${ui().progressBar(pr.overallPct, { label: 'Overall progress' })}<span class="u-subtle">${pr.overallPct}%</span></li>`;
      })}</ul></section>` : ''}
    </div>`;
  }

  /* ---------------------------------------------------------------- suggestion in the Conversation drawer (S41)
   * A suggestion opens as a message in the Conversation panel (?rec=REC-01), not in a separate sheet. The card carries the
   * evidence and the decision buttons; declining asks for the reason in the same conversation. */
  var declining = null;     /* suggestion id waiting for a decline reason */
  /* Where suggestions come from: read-only monitoring and outcome views that MetLife grants. AIAE cannot change what it reads. */
  function readOnlyNote(ctx) {
    var rows = M().connectionRows(ctx.sys), ok = rows.filter(function (x) { return ['connected', 'available'].indexOf(x.status) !== -1; }).length;
    return h`<p class="p-operations-readonly" data-tour="readonly-note">${ui().icon('eye', { size: 14 })}<span>AIAE reads monitoring and outcome views with <strong>read-only access</strong> that MetLife grants (${ok} of ${rows.length} sources available). It cannot change them, and it raises a suggestion only when the evidence is strong enough.</span></p>`;
  }
  function sourceList(ctx, r) {
    var list = M().evidenceSources(ctx.sys, r);
    if (!list.length) return '';
    return h`<ul class="p-operations-sources">${list.map(function (x) {
      var on = ['connected', 'available'].indexOf(x.status) !== -1;
      return h`<li>${ui().icon(x.icon || 'database', { size: 14 })}<span><strong>${x.name}</strong> · ${x.provider}</span>${ui().tag({ label: 'Read-only', icon: 'eye' })}${on ? '' : ui().tag({ label: 'Not connected', tone: 'warning' })}</li>`;
    })}</ul>`;
  }
  function recBody(ctx, r) {
    var sys = ctx.sys, st = M().recState(sys, r.id);
    return h`<div class="p-operations-drawer p-operations-recbody">
      <div class="u-row">${ui().tag({ label: M().signalOf(r).label, icon: M().signalOf(r).icon })}${ui().tag({ label: r.kind === 'technical' ? 'Technical' : 'Business', icon: r.kind === 'technical' ? 'wrench' : 'target' })}${ui().tag({ kind: 'ai', label: 'Suggested by AIAE' })}<span class="u-subtle">${r.id}</span></div>
      <p class="p-operations-drawer__summary">${r.summary}</p>
      <section data-tour="rec-evidence"><h3>Supporting evidence</h3><p>${r.evidence}</p><p class="u-row">${ui().tag({ label: r.sample, icon: 'users' })}${ui().tag({ label: r.validation || 'Needs validation', tone: 'warning' })}</p></section>
      <section><h3>Where the evidence comes from</h3>${sourceList(ctx, r)}<p class="u-subtle">${M().signalOf(r).hint} AIAE reads these sources read-only and never changes them.</p></section>
      <section><h3>Expected impact</h3><p><strong>${r.impact || r.effect}</strong></p><p class="u-subtle">${r.effect}</p></section>
      <section><h3>Requirements affected</h3><p class="u-row">${r.reqs.map(function (x) { return ui().reqChip(x, { title: r.reqTitle }); })}<span>${r.reqTitle}</span></p><p class="u-subtle">If it is approved, AIAE adds a new requirement linked to this suggestion and the work returns to Requirements.</p></section>
      <section><h3>Who decides</h3><ul class="p-operations-drawer__ppl">${r.approverRoles.map(function (role) { return h`<li>${ui().personChip(firstId(sys.approvers[role]), role, { size: 28 })}</li>`; })}</ul><p class="u-subtle">${r.complianceNote}</p></section>
      <details class="p-operations-drawer__tech"><summary>Technical detail</summary><ul>${r.technical.map(function (t) { return h`<li>${t}</li>`; })}</ul></details>
      ${st.status === 'declined' ? ui().banner({ tone: 'neutral', title: 'Declined', body: st.reason || 'No reason given.' }) : ''}
      <div class="p-operations-recbody__actions">${recActions(ctx, r)}</div>
    </div>`;
  }
  function recActions(ctx, r) {
    var sys = ctx.sys, st = M().recState(sys, r.id).status, open = CK().openChange(sys);
    var can = CK().canDecide(sys, r.approverRoles), names = CK().names(CK().approverIds(sys, r.approverRoles));
    var primary;
    if (st === 'declined') return '';
    if (st === 'in-change' || st === 'released') { var chg = CK().byId(sys, M().recState(sys, r.id).changeId) || CK().latest(sys); primary = ui().button({ label: 'Open the change', variant: 'primary', iconRight: 'arrow-right', href: chg ? ctx.nav.href('change', { sys: sys.id, change: chg.id, view: CK().viewFor(chg), ask: '1' }) : ctx.nav.href('change', { sys: sys.id }) }); }
    else if (open) primary = ui().button({ label: 'Approve and add the requirement', variant: 'primary', disabled: true, disabledReason: 'One change at a time. Finish ' + open.id + ' first.' });
    else if (st === 'sent') primary = ui().button({ label: 'Waiting for ' + names, variant: 'primary', disabled: true });
    else if (can) primary = ui().button({ label: 'Approve and add the requirement', variant: 'primary', icon: 'git-branch', action: 'ops-start-change', data: { rec: r.id } });
    else primary = ui().button({ label: 'Send to ' + names, variant: 'primary', icon: 'send', action: 'ops-send-rec', data: { rec: r.id } });
    return h`${primary}${st === 'pending' ? ui().button({ label: 'Reject', variant: 'secondary', action: 'ops-decline', data: { rec: r.id } }) : ''}`;
  }
  if (AIAE.chat && AIAE.chat.defineCard) {
    AIAE.chat.defineCard('suggestion', function (ctx, id) {
      var r = ctx && ctx.sys ? M().suggestion(C(ctx), id) : null;
      return r ? h`<div class="p-operations-reccard" data-tour="rec-drawer">${recBody(ctx, r)}</div>` : '';
    });
  }
  function recReady(ctx) { return !!(ctx.pageKey === 'operations' && ctx.sys && inUse(ctx.sys) && !ctx.sim && ctx.params.rec && M().suggestion(C(ctx), ctx.params.rec)); }
  function declineRec(ctx, id, reason) {
    var sid = ctx.sys.id;
    declining = null;
    ctx.store.commit('Decline suggestion', function (st) { var s = st.systems[sid]; CK().setRec(s, id, { status: 'declined', reason: reason, decidedAt: Date.now(), decidedBy: ctx.user.id }); AIAE.model.audit(s, Date.now(), { type: 'human', id: ctx.user.id }, 'declined', null, id + ' declined by ' + ctx.user.name + (reason ? ': ' + reason : '.')); });
    ui().toast({ tone: 'info', text: id + ' declined. AIAE will not raise it again unless the evidence changes.' });
  }
  (AIAE.askProviders = AIAE.askProviders || {}).monitor = {
    chipAction: 'ops-decline-chip',
    messages: function (ctx) {
      if (!recReady(ctx)) return null;
      var list = [{ id: 'rec-' + ctx.params.rec, role: 'assistant', text: '**AIAE suggests an improvement.** Nothing changes until the right person approves.', card: { type: 'suggestion', ref: ctx.params.rec } }]
        .concat(AIAE.chat.stageMessages(ctx, 'monitor'));
      if (declining === ctx.params.rec) list.push({ id: 'rec-why', role: 'assistant', text: 'What is the reason for declining? Type it below or pick one.', chips: ['Wait for more data', 'Not a priority now', 'Skip the reason'] });
      return { list: list, typing: false };
    },
    scrollTop: function (ctx) { return recReady(ctx) && !declining && AIAE.chat.stageMessages(ctx, 'monitor').length === 0; },
    placeholder: function (ctx) { return !recReady(ctx) ? null : declining ? 'The current journey already includes this reminder.' : 'How would this change reduce missed follow-ups?'; },
    send: function (ctx, text) { if (!recReady(ctx) || declining !== ctx.params.rec) return false; declineRec(ctx, ctx.params.rec, text); return true; }
  };
  function syncDrawer(ctx) {
    var id = recReady(ctx) ? ctx.params.rec : null;
    if (!id) { if (openRec) { openRec = null; declining = null; if (AIAE.shell.isAskOpen()) AIAE.shell.openAsk(false); } return; }
    if (openRec === id) return;
    openRec = id; declining = null;
    var r = M().suggestion(C(ctx), id);
    setTimeout(function () { AIAE.shell.openAsk(true, { title: 'Conversation', topic: r.id + ' · ' + (r.kind === 'technical' ? 'Technical' : 'Business') + ' suggestion'}); }, 0);
  }
  /* Closing the Conversation panel also leaves the suggestion. */
  AIAE.bus.on('shell:drawer', function (e) {
    if (e && e.name === 'ask' && !e.open && openRec && AIAE.nav.page() === 'operations') { openRec = null; declining = null; AIAE.nav.setView(null, { rec: null }); }
  });

  /* ---------------------------------------------------------------- operational actions */
  function reportText(ctx) {
    var c = C(ctx), r = range(ctx), f = M().funnel(ctx.sys, c, r), last = f[f.length - 1] || { label: 'Final stage', value: 0 };
    var lines = ['AIAE Lead Management · Monitoring report', ctx.sys.name, 'Version ' + liveV(ctx.sys) + ' · ' + M().RANGE[r].label + ' · times in ' + tz(ctx.sys), 'Generated ' + U.fmtDate(Date.now(), ctx.sys.market), ''];
    (c.kpis || []).forEach(function (k) { lines.push(k.label + ': ' + k.values[r] + (k.unit && k.unit !== 'count' ? ' ' + k.unit : '') + (k.deltas && k.deltas[r] ? ' · ' + k.deltas[r] : '')); });
    lines.push('', 'Funnel:');
    f.forEach(function (s) { lines.push(s.label + ': ' + M().fmtN(s.value)); });
    lines.push('', 'Outcome: ' + M().fmtN(last.value) + ' ' + last.label + '.', 'Suggestions waiting: ' + M().pendingCount(ctx.sys, c) + '.', 'Open incidents: ' + (c.incidents || 0) + '.');
    return lines.join('\r\n');
  }
  function downloadReport(ctx) {
    try {
      var blob = new Blob([reportText(ctx)], { type: 'text/plain;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = 'Monitoring_report_' + ctx.sys.id + '_Version' + liveV(ctx.sys) + '.txt';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      ui().toast({ tone: 'success', text: 'Monitoring report downloaded.' });
    } catch (e) { ui().toast({ tone: 'error', text: 'The report could not be downloaded in this browser.' }); }
  }
  function incidentRows(ctx) {
    var c = C(ctx), rows = c.incidentLog || [];
    if (rows.length) return rows;
    return c.incidents ? [{ id: 'INC-01', status: 'Open', title: 'Delivery delay above watch threshold', detail: 'AIAE is watching the provider delay and will suggest a change if it repeats.', at: Date.now() - 18 * 60e3 }]
      : [{ id: 'INC-OK', status: 'Closed', title: 'No open incidents', detail: 'Guardrails and delivery checks are normal in this range.', at: Date.now() - 45 * 60e3 }];
  }
  function openIncidents(ctx) {
    var rows = incidentRows(ctx);
    ui().sheet.open({ title: 'Incident history', description: ctx.sys.name + ' · Version ' + liveV(ctx.sys), width: 560, body: h`<div class="p-operations-drawer"><p class="p-operations-muted">AIAE keeps incident records with the monitoring evidence. Nothing changes in the system from this view.</p><ul class="p-operations-events">${rows.map(function (x) { return h`<li><span>${ui().statusChip({ label: x.status, tone: x.status === 'Open' ? 'warning' : 'success' })}</span><div><strong>${x.id} · ${x.title}</strong><p>${x.detail}</p><span class="u-subtle">${U.fmtDate(x.at, ctx.sys.market)}</span></div></li>`; })}</ul></div>` });
  }
  function openGuard(ctx, id) {
    var c = C(ctx), r = range(ctx), g = (c.guardrailStats || []).filter(function (x) { return x.id === id; })[0];
    if (!g) return;
    ui().sheet.open({ title: g.label, description: 'Guardrail evidence · ' + M().RANGE[r].label, width: 520, body: h`<div class="p-operations-drawer">${ui().dl([{ label: 'Result', value: M().fillScale(g.value, g.scale, r) + ' ' + (g.valueNote || '') }, { label: 'Status', value: g.ok === false ? 'Needs attention' : 'Passing' }, { label: 'Version', value: 'Version ' + liveV(ctx.sys) }])}<p>${M().fillScale(g.detail, g.scale, r)}</p><p class="p-operations-muted">This check is included in every release comparison and in the monitoring report.</p></div>` });
  }
  function openConnection(ctx, id) {
    var row = M().connectionRows(ctx.sys).filter(function (x) { return x.id === id; })[0];
    if (!row) return;
    var status = connectionStatus(row);
    ui().sheet.open({
      title: row.name, description: row.provider, width: 560,
      body: h`<div class="p-operations-drawer p-operations-connection-detail">
        <div>${ui().statusChip(status)}</div>
        ${ui().dl([
          { label: 'Data read', value: row.data },
          { label: 'Analysis enabled', value: row.analysis },
          { label: 'Access', value: 'Read-only, approved fields only' },
          { label: 'Approval', value: 'Regional data approval and release approval' },
          { label: 'Owner', value: row.owner },
          { label: 'Retention', value: 'Approved regional retention; sensitive values are removed from evidence and traces' }
        ])}
        <p class="p-operations-muted">AIAE reads this source for analysis only. It cannot change the source or its configuration.</p>
      </div>`,
      footer: row.builtIn ? ui().button({ label: 'Close', variant: 'primary', action: 'overlay-close' }) : h`${ui().button({ label: 'Configure live source', variant: 'primary', icon: 'plug', action: 'ops-setup-open' })}${ui().button({ label: 'Check sample source', variant: 'secondary', icon: 'refresh', action: 'ops-test-connection', data: { connection: row.id } })}`
    });
  }
  function requestChange(ctx) {
    var open = CK().openChange(ctx.sys);
    if (open) { ctx.nav.go('change', { sys: ctx.sys.id, change: open.id, view: CK().viewFor(open) }); return; }
    ui().modal.open({
      title: 'Request a change', description: 'AIAE will scope the update while Version ' + liveV(ctx.sys) + ' keeps running.',
      body: h`<div class="c-form-stack">${ui().textarea({ name: 'summary', label: 'What should change?', rows: 4, placeholder: 'For example: add WhatsApp reminders for dormant leads' })}</div>`,
      primary: { label: 'Start change', icon: 'git-branch' }, secondary: 'Cancel'
    }).then(function (v) {
      if (v !== 'primary') return;
      var d = ui().modal.lastData || {}, text = String(d.summary || '').trim(), sid = ctx.sys.id, chg = null;
      if (!text) { ui().toast({ tone: 'warning', text: 'Describe the update in one or two sentences.' }); return; }
      ctx.store.commit('Start manual change', function (st) { chg = CK().startManualChange(st.systems[sid], text, Date.now(), ctx.user.id); });
      if (chg) ctx.nav.go('change', { sys: sid, change: chg.id, view: 'scope' });
    });
  }

  /* ---------------------------------------------------------------- page */
  function title(ctx) { if (!ctx.sys) return 'Monitoring'; return { connections: 'Monitoring connections', overview: 'Monitoring', health: 'System health', campaigns: 'Campaign performance' }[ctx.view] || 'Monitoring'; }
  function subtitle(ctx) {
    if (!ctx.sys) return 'Lead management systems in ' + ((ctx.ws && ctx.ws.name) || 'this workspace') + '. Only this workspace is shown.';
    return { connections: 'The read-only evidence AIAE uses to analyse this system.', overview: 'How the system is running and how leads are moving. AIAE suggests improvements; nothing changes until the right person approves.', health: 'Is the system running reliably? Sends, delays and safety rules for Version ' + liveV(ctx.sys) + ', in ' + (ctx.sys.market === 'IN' ? 'India time (IST)' : 'Japan time (JST)') + '.', campaigns: 'Where leads move forward and where they stall, from sign-up to handoff.' }[ctx.view];
  }
  function headerActions(ctx) {
    if (!ctx.sys || !inUse(ctx.sys) || ctx.sim || ctx.view === 'connections') return null;
    var c = C(ctx), s = reviewableSuggestions(ctx, c.suggestions || []);
    var tech = s.filter(function (x) { return x.kind === 'technical'; })[0], biz = s.filter(function (x) { return x.kind === 'business'; })[0];
    var review = '';
    if (ctx.view === 'health' && (tech || s[0])) review = ui().button({ label: 'Review suggestion', variant: 'primary', action: 'ops-open-rec', data: { rec: (tech || s[0]).id } });
    else if (ctx.view === 'campaigns' && biz) review = ui().button({ label: 'Review suggestion', variant: 'primary', action: 'ops-open-rec', data: { rec: biz.id } });
    else if (ctx.view === 'overview' && s.length) review = ui().button({ label: 'Review ' + s.length + ' suggestion' + (s.length > 1 ? 's' : ''), variant: 'primary', action: 'ops-open-rec', data: { rec: s[0].id } });
    return h`<div class="p-operations-actions">${ui().button({ label: 'Request change', variant: review ? 'secondary' : 'primary', icon: 'git-branch', action: 'ops-request-change' })}${review}</div>`;
  }
  function hook(ctx) { syncDrawer(ctx); if (!ctx.sys) document.title = 'Monitoring · AIAE Lead Management'; }
  function connLockReason(ctx) {
    if (!ctx.sys || AIAE.preview) return null;
    var cfg = ctx.sys.monitor && ctx.sys.monitor.environment;
    var ready = M().connectionState(ctx.sys).key === 'ready' && cfg && cfg.status === 'configured';
    return ready ? null : 'Connect the live environment and monitoring sources first.';
  }
  var def = {
    stage: 'monitor', requiresSystem: false, layout: 'dashboard', stageLock: false,
    title: title, subtitle: subtitle, headerActions: headerActions,
    views: {
      connections: { render: function (ctx) { return guard(ctx, connections); }, mount: hook, update: hook },
      overview: { render: function (ctx) { return guard(ctx, overview); }, mount: hook, update: hook, locked: connLockReason },
      health: { render: function (ctx) { return guard(ctx, health); }, mount: hook, update: hook, locked: connLockReason },
      campaigns: { render: function (ctx) { return guard(ctx, campaigns); }, mount: hook, update: hook, locked: connLockReason }
    },
    defaultView: function () { return 'connections'; },
    forms: {
      'ops-setup': function (ctx) {
        if (!saveEnvironment(ctx, true)) return;
        ctx.nav.setView('connections', { setup: ctx.params.setup === 'environment' ? 'sources' : ctx.params.setup === 'sources' ? 'check' : null });
      }
    },
    actions: {
      'ops-setup-open': function (ctx) { ui().sheet.close(); ctx.nav.setView('connections', { setup: 'environment', rec: null }); },
      'ops-setup-back': function (ctx) {
        if (ctx.params.setup === 'environment') { ctx.nav.setView('connections', { setup: null }); return; }
        if (!saveEnvironment(ctx, false)) return;
        ctx.nav.setView('connections', { setup: ctx.params.setup === 'check' ? 'sources' : ctx.params.setup === 'sources' ? 'environment' : null });
      },
      'ops-setup-next': function (ctx) {
        if (!saveEnvironment(ctx, true)) return;
        ctx.nav.setView('connections', { setup: ctx.params.setup === 'environment' ? 'sources' : 'check' });
      },
      'ops-setup-check': function (ctx) {
        var config = environmentConfig(ctx);
        var missing = missingEnvironmentFields(config);
        if (missing.length) { document.querySelector('[data-setup-error]').textContent = 'Complete the environment and required source fields before checking the setup.'; return; }
        if (!AIAE.preview) ctx.store.commit('Check sample monitoring setup', function (st) { st.systems[ctx.sys.id].monitor.environment.demoCheckedAt = Date.now(); });
        var result = document.querySelector('[data-setup-result]');
        if (result) result.textContent = 'Sample check complete. Live connectivity has not been tested.';
      },
      'ops-setup-finish': function (ctx) {
        if (!saveEnvironment(ctx, true)) return;
        ctx.nav.setView('connections', { setup: null });
        ui().toast({ tone: 'info', text: 'Setup saved. Live connection checks are pending.' });
      },
      'ops-range': function (ctx, el) { ctx.nav.setView(null, { range: el.getAttribute('data-value') }); },
      'ops-filter': function (ctx, el) { var o = {}; o[el.getAttribute('data-filter')] = el.value || null; ctx.nav.setView(null, o); },
      'ops-noop': function () {},
      'ops-refresh': function (ctx) {
        var sid = ctx.sys.id;
        ctx.store.commit('Refresh monitoring', function (st) { var s = st.systems[sid]; if (s && s.monitor) s.monitor.lastRefreshAt = Date.now(); });
        ui().toast({ tone: 'info', text: 'Sample monitoring evidence refreshed.' });
      },
      'ops-download-report': function (ctx) { downloadReport(ctx); },
      'ops-open-incidents': function (ctx) { openIncidents(ctx); },
      'ops-open-connections': function (ctx) { ctx.nav.setView('connections'); },
      'ops-manage-workspace-monitoring': function (ctx) { openWorkspaceMonitoring(ctx); },
      'ops-select-monitor-system': function (ctx, el) {
        var id = el.value;
        if (!monitoringSystem(ctx, id)) return;
        monitoringSystemId = id;
        ctx.store.commit('Select monitoring system', function (st) { st.session.p_monitoringSystemId = id; });
        ui().sheet.close();
        setTimeout(function () { openWorkspaceMonitoring(AIAE.ctx(), id); }, 220);
      },
      'ops-edit-workspace-source': function (ctx, el) { editWorkspaceSource(ctx, el.getAttribute('data-source'), el.getAttribute('data-system')); },
      'ops-test-workspace-source': function (ctx, el) {
        var id = el.getAttribute('data-source'), source = WORKSPACE_SOURCES.filter(function (s) { return s.id === id; })[0], sid = el.getAttribute('data-system');
        ctx.store.commit('Test monitoring connection', function (st) {
          var map = st.session.p_monitoringConnections && st.session.p_monitoringConnections[sid];
          if (map && map[id]) map[id].checkedAt = Date.now();
        });
        ui().toast({ tone: 'info', text: (source ? source.name : 'Connection') + ' sample checked. No live service was contacted.' });
      },
      'ops-disconnect-workspace-source': function (ctx, el) {
        var id = el.getAttribute('data-source'), source = WORKSPACE_SOURCES.filter(function (s) { return s.id === id; })[0], sid = el.getAttribute('data-system');
        ui().confirm({ title: 'Disconnect ' + (source ? source.name : 'source') + '?', body: 'Monitoring will stop using this source.', tone: 'danger', confirmLabel: 'Disconnect' }).then(function (ok) {
          if (!ok) return;
          ctx.store.commit('Disconnect monitoring source', function (st) { var map = st.session.p_monitoringConnections && st.session.p_monitoringConnections[sid]; if (map) delete map[id]; });
          ui().sheet.close();
          ui().toast({ tone: 'success', text: 'Monitoring source disconnected.' });
        });
      },
      'ops-open-connection': function (ctx, el) { openConnection(ctx, el.getAttribute('data-connection')); },
      'ops-test-connection': function (ctx, el) {
        var id = el.getAttribute('data-connection'), sid = ctx.sys.id;
        ctx.store.commit('Validate monitoring connection', function (st) {
          var monitor = st.systems[sid] && st.systems[sid].monitor;
          if (!monitor) return;
          monitor.connections = monitor.connections || M().initialConnections(st.systems[sid], Date.now());
          monitor.connections[id] = Object.assign({}, monitor.connections[id], { status: 'connected', mode: 'demo', checkedAt: Date.now() });
        });
        ui().sheet.close();
        ui().toast({ tone: 'info', text: 'Sample source checked. No live connection was tested.' });
      },
      'ops-guard': function (ctx, el) { openGuard(ctx, el.getAttribute('data-guard')); },
      'ops-request-change': function (ctx) { requestChange(ctx); },
      'ops-clear-sim': function (ctx) { ctx.nav.setView(null, { sim: null, range: '30d' }); },
      'ops-open-rec': function (ctx, el) { ui().sheet.close(); ctx.nav.setView(null, { rec: el.getAttribute('data-rec') }); },
      'ops-dismiss-banner': function (ctx) { var id = ctx.sys.id; ctx.store.commit('Dismiss banner', function (st) { st.systems[id].monitor.banner = null; }); },
      'ops-decline': function (ctx, el) { declining = el.getAttribute('data-rec'); AIAE.rerender(); setTimeout(function () { var i = document.getElementById('s-ask-input'); if (i) i.focus(); }, 60); },
      'ops-decline-chip': function (ctx, el) { if (!declining) return; var v = el.getAttribute('data-value'); declineRec(ctx, declining, v === 'Skip the reason' ? '' : v); },
      'ops-start-change': function (ctx, el) {
        var id = el.getAttribute('data-rec'), sid = ctx.sys.id, chg = null;
        ctx.store.commit('Start change', function (st) { chg = CK().startChange(st.systems[sid], id, Date.now(), ctx.user.id); });
        openRec = null;
        if (chg) ctx.nav.go('requirements', { sys: sid, view: 'review', change: chg.id });
      },
      'ops-send-rec': function (ctx, el) {
        var id = el.getAttribute('data-rec'), sid = ctx.sys.id;
        ctx.store.commit('Send suggestion', function (st) { var s = st.systems[sid]; s.monitor.acceptingRec = id; CK().setRec(s, id, { status: 'sent', requestedAt: Date.now(), requestedBy: ctx.user.id }); });
        ui().toast({ tone: 'success', text: 'Request recorded. The change starts only when the named approver accepts it.' });
      },
      'ops-node': function (ctx, el) {
        var n = (C(ctx).pipeline || []).filter(function (x) { return x.id === el.getAttribute('data-node'); })[0]; if (!n) return;
        if (AIAE.shell.isAskOpen && AIAE.shell.isAskOpen()) AIAE.shell.openAsk(false);
        var vals = []; for (var i = 0; i < 24; i++) vals.push(Math.round((n.base * (0.85 + M().noise(i, n.seed) * 0.3)) * 10) / 10);
        if (n.spikeAt !== undefined) vals[n.spikeAt] = n.spike;
        ui().sheet.open({ title: n.label, description: (n.status === 'watch' ? 'Watch' : 'Healthy') + ' · times in ' + tz(ctx.sys), width: 520, body: h`<div class="p-operations-drawer">${ui().dl([{ label: 'p95', value: n.p95 }, { label: 'Error rate', value: n.errors }, { label: 'Volume (30 days)', value: n.volume }])}<p>${n.note}</p>${charts().line({ title: 'p95 · last 24 hours', labels: vals.map(function (v, i) { return String(i).padStart(2, '0') + ':00'; }), series: [{ label: 'p95', values: vals }], unit: n.unit, tz: tz(ctx.sys), height: 180 })}${n.recId ? ui().linkButton({ label: 'See suggestion ' + n.recId, action: 'ops-open-rec', data: { rec: n.recId } }) : ''}</div>` });
      }
    }
  };
  function futureScope(ctx) {
    return h`<div class="p-operations-stack" data-tour="monitoring-handover">${ui().banner({ tone: 'info', title: 'Outcome monitoring is future scope', body: 'AIAE work ends at candidate handover. MetLife owns SIT, QA, UAT, acceptance and any later production or monitoring decisions. Monitoring in AIAE requires separate approval.' })}${ctx.sys ? ui().button({ label: 'View handover', variant: 'secondary', href: ctx.nav.stageHref(ctx.sys, 'golive') }) : ''}</div>`;
  }
  def.title = function () { return 'Future scope: monitoring'; };
  def.subtitle = function () { return 'Monitoring is outside the current POC handover.'; };
  def.headerActions = null;
  Object.keys(def.views).forEach(function (key) { def.views[key] = { render: futureScope }; });
  Object.defineProperty(def, 'tabs', { get: function () { return false; }, enumerable: true });
  AIAE.page('operations', def);
})();
