/* AIAE Lead Nurturing — pages/design.js. Owner: package B4.
 * Design stage: start (S20) · architecture (S21) · prototype and inline approval (S22–S23).
 * Content: data/design.js + data/prototype-screens.js. Widgets: widgets/architecture.js, widgets/prototype-player.js (thumbs). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var THREAD = 'design-prototype';
  var JOBS = ['design.architecture', 'design.prototype'];
  var PLAN_JOBS = ['plan.planning'];

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function C(ctx) { return AIAE.content(ctx.sys, 'design'); }
  function P(ctx) { return C(ctx).prototype || {}; }
  function D(ctx) { return (ctx.sys && ctx.sys.design) || {}; }
  function art(ctx, id) { return ctx.lifecycle.artifact(ctx.sys, id); }
  function job(ctx, k) { return ctx.jobs.get(ctx.sys, k); }
  function versions(ctx) { return AIAE.design.versions(ctx.sys); }
  function latest(ctx) { return AIAE.design.latest(ctx.sys); }
  function hasDesign(ctx) { return !!art(ctx, 'art-architecture') && versions(ctx).length > 0; }
  function gate(ctx) { return ctx.sys.gates.design; }
  function approved(ctx) { return gate(ctx).status === 'approved'; }
  function requirementsApproved(ctx) { var g = ctx.sys && ctx.sys.gates || {}; return !!(g.requirements && g.requirements.status === 'approved' && g.testCases && g.testCases.status === 'approved'); }
  function mk(ctx) { return ctx.sys.market; }
  function href(ctx, view, extra) { return ctx.nav.href('design', Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function protoHref(ctx, v, extra) { return ctx.nav.href('prototype', Object.assign({ sys: ctx.sys.id, v: v }, extra || {})); }
  function selV(ctx) {
    var p = Number(ctx.params.v);
    var list = versions(ctx);
    if (p && list.some(function (x) { return x.v === p; })) return p;
    return D(ctx).selectedVersion || latest(ctx);
  }
  function version(ctx, v) { return versions(ctx).filter(function (x) { return x.v === v; })[0] || null; }
  function reviewV(ctx) { return D(ctx).approvedVersion || D(ctx).reviewVersion || latest(ctx); }
  function commit(ctx, label, fn) { ctx.store.commit(label, function (st) { var s = st.systems[ctx.sys.id]; if (s) fn(s); }); }
  function screenLabel(ctx, key) { var s = (P(ctx).screens || []).filter(function (x) { return x.key === key; })[0]; return s ? s.label : key; }
  function artifactReviewed(ctx, id) { var a = art(ctx, id); return !!(a && (a.reviewed || a.status === 'approved')); }
  function artifactApproved(ctx, id) { var a = art(ctx, id); return !!(a && a.status === 'approved'); }
  function archApprovals(ctx) {
    var done = approved(ctx);
    var system = artifactApproved(ctx, 'art-architecture') || done;
    var ai = artifactApproved(ctx, 'art-ai-architecture') || done;
    var missing = [];
    if (!system) missing.push({ kind: 'system', label: 'System and infrastructure architecture' });
    if (!ai) missing.push({ kind: 'ai', label: 'AI architecture' });
    return { system: system, ai: ai, both: system && ai, missing: missing };
  }
  function missingArchHref(ctx, kind) { return href(ctx, 'architecture', kind === 'ai' ? { kind: 'ai' } : null); }
  function approveArtifact(s, id, by) {
    var a = AIAE.lifecycle.artifact(s, id);
    if (!a) return;
    a.reviewed = true;
    a.status = 'approved';
    a.reviewedAt = U.now();
    a.approvedAt = U.now();
    a.reviewedBy = by;
    a.approvedBy = by;
  }
  /* A change request on one of the three designs sends only that design back to draft (while the stage is still open). */
  function reopenArtifact(ctx, id) {
    var a = art(ctx, id);
    if (!a || a.status !== 'approved' || gate(ctx).status === 'approved') return;
    commit(ctx, 'Reopen ' + a.title, function (s) {
      var x = AIAE.lifecycle.artifact(s, id);
      if (x) { x.status = 'draft'; x.reviewed = false; x.approvedBy = null; x.approvedAt = null; x.updatedAt = U.now(); }
      AIAE.design.syncMilestones(s, C(ctx));
    });
  }
  function completeDesignIfReady(s, ctx, v) {
    var architecture = AIAE.lifecycle.artifact(s, 'art-architecture');
    var aiArchitecture = AIAE.lifecycle.artifact(s, 'art-ai-architecture');
    var prototype = AIAE.lifecycle.artifact(s, 'art-prototype-v' + v);
    if (!architecture || architecture.status !== 'approved' || !aiArchitecture || aiArchitecture.status !== 'approved' || !prototype || prototype.status !== 'approved') {
      AIAE.design.syncMilestones(s, C(ctx));
      return false;
    }
    s.design.approvedVersion = v;
    s.design.reviewVersion = v;
    (s.artifacts || []).forEach(function (a) {
      if (a.kind === 'prototype' && a.version !== v && a.status === 'approved') {
        a.status = 'draft';
        a.approvedBy = null;
      }
    });
    AIAE.design.syncMilestones(s, C(ctx));
    if (AIAE.lifecycle && AIAE.lifecycle.approveAsPersonas) AIAE.lifecycle.approveAsPersonas(s, 'design');
    if (s.gates && s.gates.design && s.gates.design.status !== 'approved') {
      s.gates.design.status = 'approved';
      s.gates.design.approvedAt = U.now();
      s.gates.design.approvedBy = ctx.user ? ctx.user.id : ctx.session.userId;
    }
    if (AIAE.CHECKPOINTS && s.checkpoint && AIAE.CHECKPOINTS.indexOf(s.checkpoint) < AIAE.CHECKPOINTS.indexOf('design.approved')) {
      s.checkpoint = 'design.approved';
    }
    AIAE.design.syncMilestones(s, C(ctx));
    if (AIAE.model && AIAE.model.refreshGates) AIAE.model.refreshGates(s);
    return true;
  }
  /* The plan is drafted at once, but it stays locked until the ARB decision (04c) is recorded. */
  function startPlanAndOpen(ctx) {
    ctx.jobs.startGroup(ctx.sys.id, PLAN_JOBS);
    setTimeout(function () {
      window.location.href = ctx.nav.href('design', { sys: ctx.sys.id, view: 'governance' });
    }, 350);
  }
  /* sim states (CONTRACT §5): only the exact values, so sim=fail:<job> still reaches the job runner */
  function simView(ctx, kind) {
    if (ctx.sim === 'loading') return kind === 'canvas' ? ui().skeleton({ kind: 'canvas' }) : h`${ui().skeleton({ kind: 'tiles', count: 3 })}<div class="p-design-gap"></div>${ui().skeleton({ kind: 'card', count: 2 })}`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'documents', boxed: true, title: 'Nothing designed yet', body: 'The architecture and the clickable prototype appear here once AIAE has drafted them from your approved inputs.', actions: [{ label: 'Back to Data design', href: ctx.nav.stageHref(ctx.sys, 'data'), variant: 'primary' }] });
    if (ctx.sim === 'error') return ui().errorState({ title: "The design didn't load", body: 'Something went wrong while loading the design. Nothing was changed. Try again.', retryAction: 'design-sim-retry' });
    return null;
  }
  function notReady(ctx, what) {
    return ui().emptyState({ illustration: 'documents', boxed: true, title: what + ' not created yet', body: 'AIAE agents draft the architecture and a clickable prototype in parallel from your approved inputs. Progress and evidence appear as each task completes.', actions: [{ label: 'Draft architecture & prototype', action: 'design-start', variant: 'primary', iconRight: 'arrow-right' }] });
  }

  /* ================================================================ preparation (parallel drafting) */
  function inputsCard(ctx) {
    var c = C(ctx), sys = ctx.sys, inp = c.inputs || {};
    var reqs = c.requirements || [];
    var docs = sys.context && sys.context.sources ? sys.context.sources.length : 0;
    var row = function (ic, label, val) { return h`<div class="p-design-input"><span class="p-design-input__icon" aria-hidden="true">${icon(ic, { size: 16 })}</span><span class="p-design-input__label">${label}</span><span class="p-design-input__val">${val}</span></div>`; };
    return h`<section class="p-design-panel" data-tour="design-inputs" aria-labelledby="p-design-inputs-t">
      <div class="p-design-panel__head"><h2 class="p-design-h2" id="p-design-inputs-t">What the agents will use</h2><span class="p-design-muted">Only approved work</span></div>
      ${row('mail', 'Channels', h`${(inp.channels || []).map(function (x) { return ui().tag({ kind: 'channel', label: x, icon: 'mail' }); })}${(inp.future || []).map(function (x) { return ui().tag({ kind: 'channel', label: x, tier: 'future' }); })}`)}
      ${row('workflow', 'Data flow', ui().flowStrip(sys.flow || [], { interactive: true }))}
      ${row('list-check', 'Requirements', h`<span class="p-design-reqs">${reqs.map(function (r) { return ui().reqChip(r.id, { title: r.title, status: 'confirmed' }); })}</span><span class="p-design-muted">${reqs.length} approved</span>`)}
      ${row('database', 'Data design', h`${inp.entities || 7} entities · ${inp.sources || 7} sources ${ui().statusChip(sys.gates.data.status === 'approved' ? 'approved' : 'draft')}`)}
      ${row('file-text', 'Documents', h`${U.plural(docs || 0, 'document')} and the context package`)}
    </section>`;
  }

  function agentCards(ctx, key) {
    var c = C(ctx);
    var selected = job(ctx, key);
    var stepList = function (j) {
      if (!j.steps || !j.steps.length) return '';
      return h`<ol class="p-design-steps">${j.steps.map(function (s) {
        var st = s.status === 'done' ? 'done' : s.status === 'running' ? 'running' : s.status === 'failed' ? 'failed' : 'todo';
        return h`<li data-status="${st}"><span class="p-design-steps__mark" aria-hidden="true">${st === 'done' ? icon('check', { size: 12 }) : st === 'running' ? raw('<span class="c-spinner c-spinner--ai"></span>') : st === 'failed' ? icon('x', { size: 12 }) : ''}</span><span>${s.label}</span></li>`;
      })}</ol>`;
    };
    var card = function (j, key, title, desc) {
      return h`<div class="p-design-agent">${ui().agentCard({ job: j, jobKey: key, agent: key === 'design.architecture' ? 'architecture' : 'prototype', title: title, description: desc, cancelAction: 'cancel-job', retryAction: 'design-retry' })}${stepList(j)}</div>`;
    };
    var architecture = key === 'design.architecture';
    return h`<div class="p-design-agents p-design-agents--single" data-tour="agent-cards">
      ${card(selected, key, architecture ? ((c.agents || {}).architecture || 'Architecture agent') : ((c.agents || {}).prototype || 'Prototype agent'), architecture ? 'Drafts how the system handles a lead, from sign-up to advisor handoff' : 'Builds the V1 screens for review and preview')}
    </div>`;
  }

  function preparationPending(ctx, key) {
    if (!ctx.sys) return false;
    var current = job(ctx, key);
    if (current && (current.status === 'running' || current.status === 'failed')) return true;
    return key === 'design.architecture' ? !art(ctx, 'art-architecture') : !versions(ctx).length;
  }

  function preparationView(ctx, key) {
    var current = job(ctx, key) || {};
    var architecture = key === 'design.architecture';
    var label = architecture ? 'Architecture' : 'Prototype V1';
    if (current.status === 'failed') {
      return h`<div class="p-design-page">
        <div data-tour="design-inputs" hidden></div>
        <div data-tour="agent-cards" hidden></div>
        ${ui().banner({ tone: 'danger', title: label + ' generation stopped', body: (current.error || 'The run stopped before it finished.') + ' Nothing from the stopped run was applied.', actions: [{ label: 'Try again', variant: 'secondary', icon: 'refresh', action: 'design-retry', data: { job: current.key } }] })}
        <div class="p-design-gap"></div>
        ${agentCards(ctx, key)}
      </div>`;
    }
    var progress = typeof current.progress === 'number' ? current.progress : (current.steps && current.stepIndex ? Math.round((current.stepIndex / current.steps.length) * 100) : 25);
    var pct = Math.max(15, Math.min(95, Math.round(progress)));
    return h`<div class="p-design-page">
      <section class="p-design-preparation" aria-live="polite" aria-busy="true">
        <span class="p-design-preparation__spinner" aria-hidden="true"></span>
        <div class="p-design-preparation__copy">
          <h2 class="p-design-preparation__title">${label} in progress</h2>
          <p>${architecture ? 'Creating the system architecture from approved requirements and data flows.' : 'Creating all V1 screens from the approved design inputs.'} The other design job continues in the background.</p>
        </div>
        <strong class="p-design-preparation__percent">${pct}%</strong>
      </section>
      <div class="p-design-gap"></div>
      ${agentCards(ctx, key)}
      <div class="p-design-gap"></div>
      ${inputsCard(ctx)}
    </div>`;
  }

  function startPreparation(ctx) {
    if (!ctx.sys || hasDesign(ctx)) return false;
    if (!requirementsApproved(ctx)) return false;
    var a = job(ctx, 'design.architecture'), p = job(ctx, 'design.prototype');
    if ((a && a.status === 'running') || (p && p.status === 'running')) return true;
    if ((a && a.status === 'failed') || (p && p.status === 'failed')) return false;
    if (AIAE.jobs && AIAE.jobs.startGroup) {
      AIAE.jobs.startGroup(ctx.sys.id, JOBS);
    }
    return true;
  }

  function mountWithPreparation(fn) {
    return function (ctx, el) {
      if (startPreparation(ctx)) return;
      if (fn) fn(ctx, el);
    };
  }

  /* ================================================================ architecture (S21) */
  var SYSTEM_TAB_KEYS = ['journey', 'parts', 'connections', 'privacy'];
  function archKind(ctx) {
    var k = ctx.params.kind;
    return k === 'infrastructure' ? 'infrastructure' : k === 'ai' ? 'ai' : 'system';
  }
  function archTab(ctx) {
    var kind = archKind(ctx);
    if (kind === 'infrastructure') return 'infrastructure';
    if (kind === 'ai') return 'ai';
    return 'system';
  }
  function architectureSummary(kind) {
    if (kind === 'infrastructure') {
      var infrastructure = [
        ['cloud', 'Application and API', 'Deployed in the India region with separate sandbox, user testing, and pilot environments.'],
        ['database', 'Data and documents', 'Azure SQL and encrypted document storage keep system data and uploaded files in India.'],
        ['lock', 'Identity and secrets', 'Microsoft Entra ID controls access. Azure Key Vault stores credentials and connection secrets.'],
        ['monitor', 'Monitoring', 'Azure Monitor and Application Insights collect logs, metrics, and traces. LangSmith stores AI traces.'],
        ['package', 'Build and deployment', 'JFrog Artifactory stores approved packages. Terraform creates the same reviewed infrastructure in each environment.'],
        ['shield', 'Network controls', 'Private endpoints and controlled outbound connections restrict access to approved services.']
      ];
      return h`<section class="p-design-arch-summary" data-arch-summary="infrastructure">
        <div class="p-design-arch-summary__intro"><span class="p-design-arch-summary__icon">${icon('cloud', { size: 18 })}</span><div><h3>Infrastructure architecture</h3><p>Where this system runs, how it is deployed, and how its operational data is protected.</p></div></div>
        <div class="p-design-arch-summary__rows">${infrastructure.map(function (x) { return h`<div class="p-design-arch-summary__row">${icon(x[0], { size: 16 })}<div><strong>${x[1]}</strong><span>${x[2]}</span></div></div>`; })}</div>
      </section>`;
    }
    if (kind === 'ai') {
      var aiRows = [
        ['sparkles', 'MetIQ LLM and LangGraph orchestration', 'MetIQ is the approved language model. LangGraph coordinates multi-agent drafting, scoring, and review steps with full trace visibility.'],
        ['file-search', 'RAG retrieval with grounded evidence', 'The retriever fetches only approved system documents. Every generated statement links back to its source in the evidence store.'],
        ['shield-check', 'Safety, PII redaction, and guardrails', 'Input sanitisation and prompt-injection screening run before the model. DPDP-compliant PII masking removes personal data before context is sent.'],
        ['users', 'Human-in-the-loop gate', 'High-score leads above 80 pass through a human review gate before advisor handoff. Advisors can override or escalate any AI recommendation.'],
        ['monitor', 'LangSmith observability', 'Every prompt, tool call, model output, latency measurement, and failure is traced in LangSmith for support and compliance review.'],
        ['flask', 'Evaluation approach', 'Each AI step is scored against approved examples before release: grounded answers, no personal data in prompts, consent rules respected, and the same result on repeat runs. A failed score blocks the step and returns it for review.']
      ];
      return h`<section class="p-design-arch-summary" data-arch-summary="ai">
        <div class="p-design-arch-summary__intro"><span class="p-design-arch-summary__icon">${icon('sparkles', { size: 18 })}</span><div><h3>AI architecture</h3><p>How MetIQ, LangGraph, and the RAG pipeline work together. All production rules for consent, scheduling, and handoff remain deterministic.</p></div></div>
        <div class="p-design-arch-summary__rows">${aiRows.map(function (x) { return h`<div class="p-design-arch-summary__row">${icon(x[0], { size: 16 })}<div><strong>${x[1]}</strong><span>${x[2]}</span></div></div>`; })}</div>
      </section>`;
    }
    var ai = [
      ['sparkles', 'MetIQ LLM and LangGraph', 'MetIQ provides the approved language model. LangGraph coordinates the drafting and review steps.'],
      ['file-search', 'Approved evidence only', 'AIAE retrieves approved system documents and keeps generated statements linked to their sources.'],
      ['shield-check', 'AI guardrails', 'Input sanitisation, prompt-injection screening, and PII redaction protect model requests and responses.'],
      ['monitor', 'LangSmith traces', 'Prompts, tool calls, outputs, latency, and failures are traced for review and support.']
    ];
    return h`<section class="p-design-arch-summary" data-arch-summary="system">
      <div class="p-design-arch-summary__intro"><span class="p-design-arch-summary__icon">${icon('sparkles', { size: 18 })}</span><div><h3>AI-assisted delivery</h3><p>AIAE uses AI to draft and review this system from approved evidence. Production lead routing, consent checks, and priority scoring remain rule-based.</p></div></div>
      <div class="p-design-arch-summary__rows">${ai.map(function (x) { return h`<div class="p-design-arch-summary__row">${icon(x[0], { size: 16 })}<div><strong>${x[1]}</strong><span>${x[2]}</span></div></div>`; })}</div>
    </section>`;
  }
  function pinsOf(ctx) {
    var out = {};
    (D(ctx).comments || []).forEach(function (cm) { if (cm.node && !cm.resolved) out[cm.node] = (out[cm.node] || 0) + 1; });
    return out;
  }
  function inspectorHtml(ctx, id) {
    var c = C(ctx);
    var p = AIAE.widgets.architecture.part(c, id);
    if (!p || !c.parts || !c.parts[id]) return '';
    var reqs = c.requirements || [];
    var title = function (r) { var x = reqs.filter(function (q) { return q.id === r; })[0]; return x ? x.title : ''; };
    var comments = (D(ctx).comments || []).filter(function (cm) { return cm.node === id; });
    var sec = function (t, body) { return h`<section class="p-design-insec"><h3 class="p-design-insec__t">${t}</h3>${body}</section>`; };
    var body = h`${sec('What it does', h`<p>${p.what}</p>`)}
      ${sec('Requirements it meets', h`<ul class="p-design-inlist">${(p.reqs || []).map(function (r) { return h`<li>${ui().reqChip(r, { title: title(r) })}<span>${title(r)}</span></li>`; })}</ul>`)}
      ${sec('Data it touches', h`<div class="p-design-chips">${(p.data || []).map(function (d) { return h`<span class="p-design-mono">${d}</span>`; })}</div>`)}
      ${sec('Controls', h`<ul class="p-design-inlist">${(p.controls || []).map(function (x) { return h`<li>${icon('shield-check', { size: 14 })}<span>${x}</span></li>`; })}</ul>`)}
      ${(p.questions || []).length ? sec('Open questions', h`<ul class="p-design-inlist">${p.questions.map(function (q) { return h`<li>${icon('help', { size: 14 })}<span>${q}</span></li>`; })}</ul>`) : ''}
      ${sec('Comments', h`${comments.length ? h`<ul class="p-design-comments">${comments.map(function (cm) { return h`<li>${ui().personChip(cm.author, null, { size: 20, inline: true })}<p>${cm.text}</p></li>`; })}</ul>` : h`<p class="p-design-muted">No comments yet.</p>`}
        <form class="p-design-addc" data-form="design-add-comment"><input type="hidden" name="node" value="${id}"><label class="sr-only" for="p-design-c-${id}">Add a comment</label><textarea class="c-textarea" id="p-design-c-${id}" name="text" rows="2" placeholder="What should change here?"></textarea>${ui().button({ label: 'Add comment', variant: 'secondary', size: 'sm', type: 'submit', icon: 'comment' })}</form>`)}`;
    return AIAE.widgets.diagram.inspector({ id: 'p-design-insp', title: p.title, subtitle: p.sub, body: body, closeAction: 'arch-close', tour: 'node-inspector' });
  }
  /* ================================================================ 04b AI limits */
  function aiLimitsPanel(ctx, locked) {
    var K = AIAE.accessKit, l = K.limits(ctx.sys), cur = l.currency;
    var fmt = function (n) { return Number(n).toLocaleString('en-US'); };
    var field = function (name, label, value, hint, unit) {
      return h`<label class="p-limits__field"><span class="p-limits__label">${label}</span><span class="p-limits__input"><input class="c-input" type="number" min="0" step="1" name="${name}" value="${value}"${locked ? ' disabled' : ''}>${unit ? h`<em>${unit}</em>` : ''}</span><span class="u-subtle">${hint}</span></label>`;
    };
    return h`<section class="p-limits" data-tour="ai-limits" aria-labelledby="p-limits-h">
      <header class="p-limits__head"><div><h2 id="p-limits-h">AI limits</h2><p>Part of the AI architecture approval. Agents cannot run past these limits.</p></div>${locked ? ui().statusChip({ label: 'Approved with the AI architecture', tone: 'success', icon: 'lock' }) : ui().statusChip({ label: 'Approved with the AI architecture', tone: 'neutral' })}</header>
      <form class="p-limits__form" data-form="design-ai-limits" novalidate>
        <div class="p-limits__grid">
          ${field('tokensPerDay', 'Tokens per day', l.tokensPerDay, 'Across all agents for this system.', 'tokens')}
          ${field('costCeilingPerDay', 'Cost ceiling per day', l.costCeilingPerDay, 'Model cost stops at this amount.', cur)}
          ${field('timeoutSec', 'Timeout per call', l.timeoutSec, 'A slower call is stopped.', 'seconds')}
          ${field('maxRetries', 'Retries per call', l.maxRetries, 'Then the failure policy applies.', 'retries')}
        </div>
        <label class="p-limits__field p-limits__field--wide"><span class="p-limits__label">Failure policy</span><textarea class="c-textarea" name="failurePolicy" rows="2"${locked ? ' disabled' : ''}>${l.failurePolicy}</textarea><span class="u-subtle">What happens when a call fails after its retries.</span></label>
        ${locked ? '' : h`<div class="p-limits__foot">${ui().button({ label: 'Save the AI limits', variant: 'secondary', type: 'submit', icon: 'check' })}<span class="u-subtle">${fmt(l.tokensPerDay)} tokens · ${cur} ${fmt(l.costCeilingPerDay)} per day · ${l.timeoutSec}s · ${l.maxRetries} retries</span></div>`}
      </form>
      ${ui().banner({ tone: 'warning', title: 'System MetIQ consumer needed', body: l.metiq.note + ' MetLife IT uses the prepared request text and later reports approved access before the real route is used (never paste secrets into AIAE).' })}
    </section>`;
  }

  var archView = {
    layout: 'canvas',
    title: function (ctx) {
      var k = archKind(ctx);
      return k === 'infrastructure' ? 'Infrastructure architecture' : k === 'ai' ? 'AI architecture' : 'System architecture';
    },
    subtitle: function (ctx) {
      var k = archKind(ctx);
      if (k === 'infrastructure') return 'Hosting, environments, deployment, security, and monitoring for this system.';
      if (k === 'ai') return 'MetIQ, LangGraph, RAG pipeline, safety guardrails, and observability for AI-assisted delivery.';
      return 'Components, data and controls from lead capture to ' + (mk(ctx) === 'IN' ? 'sales' : 'advisor') + ' handoff.';
    },
    status: function (ctx) { return archApprovals(ctx).both ? 'done' : 'current'; },
    render: function (ctx) {
      var s = simView(ctx, 'canvas'); if (s) return s;
      if (preparationPending(ctx, 'design.architecture')) return preparationView(ctx, 'design.architecture');
      if (!art(ctx, 'art-architecture')) return notReady(ctx, 'Architecture');
      var c = C(ctx), kind = archKind(ctx), tab = archTab(ctx);
      var curV = selV(ctx);
      var node = ctx.params.node && c.parts && c.parts[ctx.params.node] ? ctx.params.node : null;
      var g = gate(ctx);
      var isApproved = (g.status === 'approved');
      var archId = kind === 'ai' ? 'art-ai-architecture' : 'art-architecture';
      var archLabel = kind === 'ai' ? 'AI architecture' : 'System and infrastructure architecture';
      var archReviewed = artifactReviewed(ctx, archId);
      var archApproved = artifactApproved(ctx, archId) || isApproved;
      var otherApproved = artifactApproved(ctx, kind === 'ai' ? 'art-architecture' : 'art-ai-architecture') || isApproved;
      var cr = (g.changeRequests || []).slice(-1)[0];
      var kindIcon = kind === 'infrastructure' ? 'cloud' : kind === 'ai' ? 'sparkles' : 'systems';
      var kindLabel = kind === 'infrastructure' ? 'Infrastructure' : kind === 'ai' ? 'AI' : 'System';
      var kindDesc = kind === 'infrastructure' ? 'Hosting, deployment, security, and observability for the India system.' : kind === 'ai' ? 'MetIQ, LangGraph, RAG pipeline, and AI governance for AIAE-assisted delivery.' : 'Components, data flows, and security controls from lead capture to ' + (mk(ctx) === 'IN' ? 'sales' : 'advisor') + ' handoff.';
      return h`<div class="p-design-page">
        <div data-tour="design-inputs" hidden></div>
        <div data-tour="agent-cards" hidden></div>
        ${g.status === 'changes-requested' && cr ? ui().banner({ tone: 'warning', title: 'Changes requested', body: cr.items.map(function (i) { return (i.targetLabel ? i.targetLabel + ': ' : '') + i.problem; }).join(' · ') }) : ''}
        ${archApproved ? h`<div class="u-pkg-approved-banner">${icon('check-circle', { size: 18 })}<div><strong>Architecture approved · Version v${curV} locked</strong><p>The architecture is signed off. ${otherApproved ? 'Prototype V' + curV + ' is reviewed and approved separately.' : 'The ' + (kind === 'ai' ? 'system and infrastructure' : 'AI') + ' architecture is still to approve.'}</p></div><a class="c-btn c-btn--primary c-btn--sm" href="${otherApproved ? href(ctx, 'prototype') : missingArchHref(ctx, kind === 'ai' ? 'system' : 'ai')}"><span>${otherApproved ? 'Open Prototype &amp; versions' : 'Open ' + (kind === 'ai' ? 'System' : 'AI') + ' architecture'}</span>${icon('arrow-right', { size: 13 })}</a></div>` : ''}

        <article class="p-context-package-doc p-design-doc p-design-arch-doc" aria-labelledby="p-design-arch-title">
          <header class="p-context-package-doc__cover">
            <div class="u-pkg-cover__left">
              <span class="p-context-package-doc__eyebrow">${icon(kindIcon, { size: 13 })} AIAE ${kindLabel} Architecture · Version v${curV}</span>
              <h2 id="p-design-arch-title">${kindLabel} Architecture · ${ctx.sys.name}</h2>
              <p class="u-pkg-cover__sub">${kindDesc}</p>
            </div>
            <div class="u-pkg-cover__right">
              <dl class="u-pkg-stats">
                <div><dt>Version</dt><dd><span class="u-badge u-badge--neutral">v${curV}</span></dd></div>
                <div><dt>Views</dt><dd>3</dd></div>
                <div><dt>Decisions</dt><dd>${(c.decisions || []).length}</dd></div>
                <div><dt>Region</dt><dd>${c.regionShort || 'India'}</dd></div>
                <div><dt>Status</dt><dd><span class="u-badge ${isApproved ? 'u-badge--high' : archReviewed ? 'u-badge--high' : 'u-badge--medium'}">${isApproved ? 'Approved' : archReviewed ? 'Reviewed' : 'AI Draft'}</span></dd></div>
              </dl>
            </div>
          </header>

          <nav class="p-design-arch-kind" aria-label="Architecture type" data-tour="arch-tabs">
            <div class="p-design-arch-kind__card${kind === 'system' ? ' is-active' : ''}">
              <button type="button" class="p-design-arch-kind__option${kind === 'system' ? ' is-active' : ''}" data-action="arch-kind" data-kind="system" aria-pressed="${kind === 'system' ? 'true' : 'false'}">
                ${icon('systems', { size: 18 })}<span class="p-design-arch-kind__body"><strong>System architecture</strong><small>Application flow, integrations, data, controls, and AI delivery</small></span>
              </button>
              <div class="p-design-arch-kind__actions">
                <button type="button" class="c-btn c-btn--secondary c-btn--xs p-design-arch-kind__rc" data-action="design-request-changes" data-kind="system" title="Request changes in System architecture">
                  ${icon('chat', { size: 12 })}<span>Request changes</span>
                </button>
              </div>
            </div>

            <div class="p-design-arch-kind__card${kind === 'infrastructure' ? ' is-active' : ''}">
              <button type="button" class="p-design-arch-kind__option${kind === 'infrastructure' ? ' is-active' : ''}" data-action="arch-kind" data-kind="infrastructure" aria-pressed="${kind === 'infrastructure' ? 'true' : 'false'}">
                ${icon('cloud', { size: 18 })}<span class="p-design-arch-kind__body"><strong>Infrastructure architecture</strong><small>Azure services, hosting, deployment, security, and monitoring</small></span>
              </button>
              <div class="p-design-arch-kind__actions">
                <button type="button" class="c-btn c-btn--secondary c-btn--xs p-design-arch-kind__rc" data-action="design-request-changes" data-kind="infrastructure" title="Request changes in Infrastructure architecture">
                  ${icon('chat', { size: 12 })}<span>Request changes</span>
                </button>
              </div>
            </div>

            <div class="p-design-arch-kind__card${kind === 'ai' ? ' is-active' : ''}">
              <button type="button" class="p-design-arch-kind__option${kind === 'ai' ? ' is-active' : ''}" data-action="arch-kind" data-kind="ai" aria-pressed="${kind === 'ai' ? 'true' : 'false'}">
                ${icon('sparkles', { size: 18 })}<span class="p-design-arch-kind__body"><strong>AI architecture</strong><small>MetIQ, LangGraph, RAG pipeline, safety, and observability</small></span>
              </button>
              <div class="p-design-arch-kind__actions">
                <button type="button" class="c-btn c-btn--secondary c-btn--xs p-design-arch-kind__rc" data-action="design-request-changes" data-kind="ai" title="Request changes in AI architecture">
                  ${icon('chat', { size: 12 })}<span>Request changes</span>
                </button>
              </div>
            </div>
          </nav>

          <div class="p-design-artbar">
            <div class="p-design-artbar__top">
              <p class="p-design-purpose">${icon('info', { size: 14 })}<span>${kind === 'infrastructure' ? 'Azure services, VNet private subnets, edge security perimeter, and enterprise observability.' : kind === 'ai' ? 'MetIQ LLM, LangGraph multi-agent orchestration, RAG retrieval, PII guardrails, and LangSmith tracing.' : 'Channel intake, deduplication, consent verification, journey routing, cadence scheduling, scoring rules, and advisor handoff.'}</span></p>
              <div class="p-design-artbar__tools">
                <span class="p-design-region">${icon('map', { size: 14 })}${c.region}</span>
                <button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="design-request-changes" data-kind="${kind}">
                  ${icon('chat', { size: 13 })}<span>Request changes</span>
                </button>
                <button type="button" class="c-btn c-btn--secondary c-btn--sm" data-handled data-p-download aria-haspopup="menu">${icon('download')}<span class="c-btn__label">Download</span>${icon('chevron-down', { size: 14 })}</button>
                ${ui().button({ label: 'Fullscreen', icon: 'maximize', size: 'sm', action: 'arch-fullscreen' })}
              </div>
            </div>
          </div>

          <div class="p-design-canvaswrap${node ? ' has-inspector' : ''}">
            <div class="p-design-canvas" data-tour="arch-canvas" data-p-canvas="${tab}"></div>
            ${node ? inspectorHtml(ctx, node) : ''}
          </div>
          ${kind === 'ai' ? architectureSummary('ai') : ''}
          ${kind === 'ai' ? aiLimitsPanel(ctx, archApproved) : h`<div class="p-it-link"><a class="c-btn c-btn--secondary" href="${href(ctx, 'it-requests')}">Open IT support requests ${icon('arrow-right', { size: 14 })}</a><p>AIAE prepares request text. MetLife IT submits and follows up outside AIAE, then tells AIAE when access is approved.</p></div>${AIAE.widgets.accessRegister.render(ctx.sys, { editable: false, tour: 'access-register' })}`}

          <footer class="p-context-package-doc__review u-pkg-footer">
            <div>
              <strong>${archApproved ? archLabel + ' approved · Version v' + curV + ' locked' : archLabel + ' approval · Version v' + curV}</strong>
              <span>${archApproved ? (otherApproved ? 'Both architectures are locked. Prototype approval continues independently.' : 'Approved on its own. The ' + (kind === 'ai' ? 'system and infrastructure' : 'AI') + ' architecture is approved separately.') : (kind === 'ai' ? 'Review the MetIQ, RAG, guardrail and evaluation design, then approve the AI architecture.' : 'Review the system and infrastructure views, then approve. The AI architecture is approved separately.')}</span>
            </div>
            <div class="u-pkg-actions">
              ${!archApproved ? h`<button type="button" class="c-btn c-btn--secondary" data-action="design-request-changes" data-kind="${kind}">${icon('chat', { size: 14 })}<span>Request changes</span></button>` : ''}
              ${!archApproved ? h`<button type="button" class="c-btn c-btn--approve c-btn--lg" data-action="${kind === 'ai' ? 'design-approve-ai' : 'design-approve-arch'}">${icon('check', { size: 16 })}<span>${kind === 'ai' ? 'Approve AI architecture' : 'Approve system and infrastructure'}</span></button>` : h`<a class="c-btn c-btn--primary c-btn--lg" href="${otherApproved ? href(ctx, 'prototype') : missingArchHref(ctx, kind === 'ai' ? 'system' : 'ai')}"><span>${otherApproved ? 'Open Prototype &amp; versions' : 'Open ' + (kind === 'ai' ? 'System' : 'AI') + ' architecture'}</span>${icon('arrow-right', { size: 14 })}</a>`}
            </div>
          </footer>
        </article>
      </div>`;
    },
    mount: mountWithPreparation(mountArch),
    update: function (ctx, el) { if (!el.querySelector('.d-canvas')) mountArch(ctx, el); }
  };
  function pinsCount(ctx, tab) {
    var n = 0, pins = pinsOf(ctx);
    if (tab !== 'journey' && tab !== 'parts') return null;
    Object.keys(pins).forEach(function (k) { n += pins[k]; });
    return n || null;
  }
  function mountArch(ctx, el) {
    var cv = el.querySelector('[data-p-canvas]');
    if (!cv || !ctx.sys || !art(ctx, 'art-architecture')) return;
    var tab = cv.getAttribute('data-p-canvas');
    var node = ctx.params.node || null;
    var inst = AIAE.widgets.architecture.render(cv, tab, { content: C(ctx), sys: ctx.sys, selected: node, pins: pinsOf(ctx), id: 'arch-' + ctx.sys.id + '-' + tab, label: 'Architecture: ' + tab });
    if (node && inst) {
      var n = cv.querySelector('[data-node="' + node + '"]');
      if (n) setTimeout(function () { var r = { x: parseFloat(n.style.getPropertyValue('--x')), y: parseFloat(n.style.getPropertyValue('--y')), w: 200, h: 112 }; try { inst.focusRect(r, 400); } catch (e) { /* ignore */ } }, 60);
    }
    var dl = el.querySelector('[data-p-download]');
    if (dl) dl.addEventListener('click', function () {
      var menu = document.createElement('div');
      menu.innerHTML = String(ui().menu([{ label: 'SVG of this view', icon: 'image', action: 'arch-download-svg' }, { label: 'Diagram description (text)', icon: 'file-text', action: 'arch-download-txt' }], { label: 'Download' }));
      menu.addEventListener('click', function (ev) {
        var b = ev.target.closest('[data-action]');
        if (!b) return;
        ev.stopPropagation();
        download(ctx, tab, b.getAttribute('data-action') === 'arch-download-txt' ? 'txt' : 'svg');
        ui().closePopover();
      });
      ui().popover(dl, menu.firstChild, { pad: false, placement: 'bottom-end' });
    });
  }
  function download(ctx, tab, kind) {
    var c = C(ctx);
    var name = (ctx.sys.id + '-architecture-' + tab);
    var text, type;
    if (kind === 'svg') { text = AIAE.widgets.architecture.toSvg(tab, c, ctx.sys); type = 'image/svg+xml'; name += '.svg'; }
    else {
      var lay = AIAE.widgets.architecture.layout(tab, c, ctx.sys);
      text = 'Architecture · ' + tab + ' · ' + ctx.sys.name + ' · Version 1 (AI draft)\n\n' + lay.nodes.map(function (n) { return '- ' + n.title + (n.sub ? ' — ' + n.sub : '') + ((n.reqs || []).length ? ' [' + n.reqs.join(', ') + ']' : ''); }).join('\n');
      type = 'text/plain'; name += '.txt';
    }
    try {
      var url = URL.createObjectURL(new Blob([text], { type: type }));
      var a = document.createElement('a'); a.href = url; a.download = name; a.setAttribute('data-handled', '');
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
      ui().toast({ tone: 'success', text: 'Downloaded ' + name });
    } catch (e) { ui().toast({ tone: 'error', title: "Couldn't download", text: 'Your browser blocked the download. Try again.' }); }
  }

  /* ================================================================ prototype (S22 revised) */
  AIAE.chat.defineCard('proto-version', function (ctx, ref) {
    var v = Number(ref);
    var ver = version(ctx, v);
    if (!ver) return '';
    return h`<div class="p-design-vcard"><div class="p-design-vcard__head"><strong>Prototype v${v}</strong>${ui().statusChip('ai-draft')}</div>
      <ul class="p-design-vcard__list">${(ver.changes || []).map(function (ch) { return h`<li>${icon('corner-down-right', { size: 14 })}<span><strong>${ch.screenLabel}:</strong> ${ch.note}</span></li>`; })}</ul>
      <div class="p-design-row">${ui().button({ label: 'Open v' + v + ' in a new tab', href: protoHref(ctx, v), target: '_blank', size: 'sm', variant: 'secondary', iconRight: 'external' })}${ui().button({ label: 'Select v' + v, size: 'sm', variant: 'tertiary', action: 'proto-select', data: { v: v } })}</div></div>`;
  });
  function sendRequest(ctx, text, targetScreen) {
    var t = String(text || '').trim();
    if (!t || !ctx.sys) return;
    if (ctx.jobs.isRunning(ctx.sys, 'design.prototype-revise')) { ui().toast({ tone: 'info', text: 'AIAE is still making the last change. Send this one when it is ready.' }); return; }
    var feature = AIAE.design.classify(t);
    var IN = mk(ctx) === 'IN';
    var plan = {
      thanksMessage: { screens: ['thanks'], notes: [IN ? 'Adds a Hindi thank-you message under the confirmation.' : 'Adds a Japanese thank-you message under the confirmation.'], title: IN ? 'Hindi thank-you message' : 'Japanese thank-you message', before: ['Confirmation text only'], after: ['Confirmation plus a thank-you message'] },
      shortConsent: { screens: ['signup'], notes: ['Shortens the consent step to one clear line and removes the life-event question.'], title: 'Shorter consent step', before: ['Long consent text and 3 survey questions'], after: ['One-line consent and 2 questions'] },
      scoreDetail: { screens: ['lead-queue'], notes: ['Shows the priority score and the top reason on every queue card.'], title: 'Priority score and reason on queue cards', before: ['Score chip only'], after: ['Score chip plus the event that raised it'] },
      custom: { screens: [targetScreen || 'lead-queue'], notes: ['Applies your request: "' + t + '".'], title: t.length > 60 ? t.slice(0, 57) + '…' : t, before: ['As in the previous version'], after: ['Updated as requested'] }
    }[feature];
    if (targetScreen && plan.screens.indexOf(targetScreen) === -1) {
      plan.screens = [targetScreen];
      plan.title = (screenLabel(ctx, targetScreen) || targetScreen) + ': ' + (t.length > 40 ? t.slice(0, 37) + '…' : t);
      plan.notes = ['Updates ' + (screenLabel(ctx, targetScreen) || targetScreen) + ' per request: "' + t + '".'];
    }
    var next = latest(ctx) + 1;
    var sesId = 'ses-proto-v' + next;
    var now = U.now();
    commit(ctx, 'Prototype change request', function (s) {
      s.threads = s.threads || {};
      (s.threads[THREAD] = s.threads[THREAD] || []).push({ id: U.uid('m'), at: now, role: 'user', text: t });
      ctx.lifecycle.startSession(s, { id: sesId, title: 'Prototype changes → v' + next, stage: 'design', view: 'prototype', at: now, messageCount: 1 });
      s.design.pending = { text: t, feature: feature, title: plan.title, screens: plan.screens, screenLabels: plan.screens.map(function (k) { return screenLabel(ctx, k); }), notes: plan.notes, before: plan.before, after: plan.after, sessionId: sesId };
    });
    (function () {
      commit(ctx, 'AIAE plan', function (s) {
        var lines = plan.screens.map(function (k, i) { return '- ' + screenLabel(ctx, k) + ': ' + plan.notes[i]; });
        s.threads[THREAD].push({ id: U.uid('m'), at: U.now(), role: 'assistant', text: 'Here is my plan for v' + next + ':\n' + lines.join('\n') + '\n- Consent and contact rules stay as approved.\n\nI\'m starting now. v' + latest(ctx) + ' stays available.' });
        ctx.lifecycle.updateSession(s, sesId, { messageCount: 2 });
      });
      ctx.jobs.start(ctx.sys.id, 'design.prototype-revise');
    })();
  }

  var SCREEN_DESCS = {
    'signup': 'Multi-channel lead intake form with mobile consent, life-event questionnaire, and instant insurance quote calculation.',
    'preferences': 'Self-service communication preference center, quiet hours agreement, and opt-in/opt-out granular consents.',
    'thanks': 'Personalized post-submission confirmation screen with next-step journey expectations and localized thank-you notes.',
    'advisor-signin': 'Single Sign-On (SSO) authentication portal for MetLife sales advisors and managers with role-based access control.',
    'lead-queue': 'Prioritized lead distribution workbench with rule-based priority scores, conversion readiness, and response SLAs.',
    'lead-profile': '360-degree customer prospect view with enriched demographic data, life stage triggers, and product affinity indicators.',
    'nurture-timeline': 'Interactive multichannel touchpoint ledger showing email, SMS, and WhatsApp event activity with delivery timestamps.',
    'handoff': 'Seamless advisor consultation transfer protocol with CRM auto-sync, warm-transfer notes, and scheduling confirmation.',
    'message-templates': 'Manager view of approved Email, SMS, and WhatsApp templates, languages, and approval status.',
    'campaign-dashboard': 'Executive operations cockpit tracking conversion velocity, channel efficiency, funnel bottlenecks, and advisor quota metrics.'
  };
  var SCREEN_ROUTES = {
    'signup': '/preview/signup',
    'preferences': '/preview/preferences',
    'thanks': '/preview/thanks',
    'advisor-signin': '/preview/signin',
    'lead-queue': '/advisor/queue',
    'lead-profile': '/advisor/lead-profile',
    'nurture-timeline': '/advisor/timeline',
    'handoff': '/advisor/handoff',
    'message-templates': '/manager/message-templates',
    'campaign-dashboard': '/manager/campaign-dashboard'
  };
  var ALL_ORDERED_KEYS = [
    'advisor-signin',
    'campaign-dashboard',
    'message-templates',
    'lead-queue',
    'lead-profile',
    'signup',
    'preferences',
    'thanks',
    'nurture-timeline',
    'handoff'
  ];
  function screenDesc(key) {
    return SCREEN_DESCS[key] || 'Interactive prototype screen for testing customer and advisor flows.';
  }
  function screenRoute(key) {
    return SCREEN_ROUTES[key] || ('/preview/' + key);
  }
  function screenCategory(key) {
    var cats = {
      'advisor-signin': { cat: 'Security & Access', badge: 'u-badge--info', icon: 'lock' },
      'campaign-dashboard': { cat: 'Analytics & Ops', badge: 'u-badge--accent', icon: 'chart-bar' },
      'lead-queue': { cat: 'Sales Workspace', badge: 'u-badge--primary', icon: 'list' },
      'lead-profile': { cat: 'Customer 360', badge: 'u-badge--primary', icon: 'user' },
      'signup': { cat: 'Customer Intake', badge: 'u-badge--neutral', icon: 'smartphone' },
      'preferences': { cat: 'Consent & Privacy', badge: 'u-badge--neutral', icon: 'shield-check' },
      'thanks': { cat: 'Customer Journey', badge: 'u-badge--neutral', icon: 'check-circle' },
      'nurture-timeline': { cat: 'Audit Ledger', badge: 'u-badge--primary', icon: 'clock' },
      'handoff': { cat: 'Sales CRM', badge: 'u-badge--primary', icon: 'hand-off' },
      'message-templates': { cat: 'Content Library', badge: 'u-badge--accent', icon: 'chat' }
    };
    return cats[key] || { cat: 'Workspace', badge: 'u-badge--neutral', icon: 'grid' };
  }
  function screenMockup(key) {
    if (key === 'advisor-signin') {
      return h`<div class="p-proto-wire-signin">
        <div class="p-proto-wire-logo">MetLife SSO</div>
        <div class="p-proto-wire-field"></div>
        <div class="p-proto-wire-field"></div>
        <div class="p-proto-wire-btn"></div>
      </div>`;
    }
    if (key === 'campaign-dashboard') {
      return h`<div class="p-proto-wire-dash">
        <div class="p-proto-wire-kpis">
          <div class="p-proto-wire-kpi"></div>
          <div class="p-proto-wire-kpi"></div>
          <div class="p-proto-wire-kpi"></div>
        </div>
        <div class="p-proto-wire-bars">
          <div class="p-proto-wire-bar p-proto-wire-bar--1"></div>
          <div class="p-proto-wire-bar p-proto-wire-bar--2"></div>
          <div class="p-proto-wire-bar p-proto-wire-bar--3"></div>
          <div class="p-proto-wire-bar p-proto-wire-bar--4"></div>
        </div>
      </div>`;
    }
    if (key === 'lead-queue') {
      return h`<div class="p-proto-wire-queue">
        <div class="p-proto-wire-row is-head"><span class="p-proto-wire-cell"></span><span class="p-proto-wire-chip">SLA</span></div>
        <div class="p-proto-wire-row"><span class="p-proto-wire-cell"></span><span class="p-proto-wire-chip is-hi">86</span></div>
        <div class="p-proto-wire-row"><span class="p-proto-wire-cell"></span><span class="p-proto-wire-chip is-med">72</span></div>
        <div class="p-proto-wire-row"><span class="p-proto-wire-cell"></span><span class="p-proto-wire-chip is-lo">64</span></div>
      </div>`;
    }
    if (key === 'lead-profile') {
      return h`<div class="p-proto-wire-profile">
        <div class="p-proto-wire-profhead">
          <div class="p-proto-wire-avatar"></div>
          <div class="p-proto-wire-namebox">
            <div class="p-proto-wire-line"></div>
            <div class="p-proto-wire-line is-sub"></div>
          </div>
        </div>
        <div class="p-proto-wire-tags"><span></span><span></span><span></span></div>
      </div>`;
    }
    if (key === 'signup') {
      return h`<div class="p-proto-wire-signup">
        <div class="p-proto-wire-title"></div>
        <div class="p-proto-wire-field"></div>
        <div class="p-proto-wire-field"></div>
        <div class="p-proto-wire-btn"></div>
      </div>`;
    }
    if (key === 'preferences') {
      return h`<div class="p-proto-wire-prefs">
        <div class="p-proto-wire-swrow"><span class="p-proto-wire-cell"></span><span class="p-proto-wire-sw is-on"></span></div>
        <div class="p-proto-wire-swrow"><span class="p-proto-wire-cell"></span><span class="p-proto-wire-sw is-on"></span></div>
        <div class="p-proto-wire-swrow"><span class="p-proto-wire-cell"></span><span class="p-proto-wire-sw"></span></div>
      </div>`;
    }
    if (key === 'thanks') {
      return h`<div class="p-proto-wire-thanks">
        <div class="p-proto-wire-check"></div>
        <div class="p-proto-wire-line is-center"></div>
        <div class="p-proto-wire-card"></div>
      </div>`;
    }
    if (key === 'nurture-timeline') {
      return h`<div class="p-proto-wire-timeline">
        <div class="p-proto-wire-tl-node"><span class="p-proto-wire-dot"></span><span class="p-proto-wire-line"></span></div>
        <div class="p-proto-wire-tl-node"><span class="p-proto-wire-dot"></span><span class="p-proto-wire-line"></span></div>
        <div class="p-proto-wire-tl-node"><span class="p-proto-wire-dot"></span><span class="p-proto-wire-line"></span></div>
      </div>`;
    }
    if (key === 'handoff') {
      return h`<div class="p-proto-wire-handoff">
        <div class="p-proto-wire-badge-row"><span class="p-proto-wire-pill">CRM Sync</span><span class="p-proto-wire-pill is-adv">Advisor</span></div>
        <div class="p-proto-wire-card"></div>
        <div class="p-proto-wire-btn"></div>
      </div>`;
    }
    return h`<div class="p-proto-wire-default"><div class="p-proto-wire-field"></div><div class="p-proto-wire-card"></div></div>`;
  }
  var protoView = {
    layout: 'dashboard',
    title: function () { return 'Prototype'; },
    subtitle: function () { return 'Preview, request changes, and approve the click-through design (04). The deployed container preview is approved separately later (06c).'; },
    status: function (ctx) { var proto = artifactApproved(ctx, 'art-prototype-v' + selV(ctx)) || approved(ctx); return proto ? 'done' : archApprovals(ctx).both ? 'current' : 'available'; },
    render: function (ctx) {
      var s = simView(ctx); if (s) return s;
      if (!requirementsApproved(ctx)) return ui().banner({ tone: 'warning', title: 'Awaiting MetLife requirements approval', body: 'AIAE creates the click-through prototype only after the MetLife Business Owner and Technical Lead approve the final requirements and the test cases are accepted. Continue the requirements review first.' });
      if (preparationPending(ctx, 'design.prototype')) return preparationView(ctx, 'design.prototype');
      if (!versions(ctx).length) return notReady(ctx, 'Prototype');
      var curV = selV(ctx);
      var g = gate(ctx);
      var isApproved = (g.status === 'approved');
      var archApproved = artifactApproved(ctx, 'art-architecture') || isApproved;
      var protoApproved = artifactApproved(ctx, 'art-prototype-v' + curV) || isApproved;
      var archState = archApprovals(ctx);
      var missing = archState.missing;
      var rawScreens = P(ctx).screens || [];
      var vers = versions(ctx);
      var ap = D(ctx).approvedVersion;

      /* Sort screens so Auth and Dashboard appear at the front, then sales, then customer */
      var screens = rawScreens.slice().sort(function (a, b) {
        var ia = ALL_ORDERED_KEYS.indexOf(a.key);
        var ib = ALL_ORDERED_KEYS.indexOf(b.key);
        return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
      });

      var curFilter = ctx.params.filter || 'all';
      var displayedScreens = screens;
      if (curFilter !== 'all') displayedScreens = screens.filter(function (x) { return String(x.group || '').toLowerCase() === curFilter; });
      var groupCount = function (group) { return screens.filter(function (x) { return String(x.group || '').toLowerCase() === group; }).length; };

      return h`<div class="p-design-page">
        <div data-tour="design-inputs" hidden></div>
        <div data-tour="agent-cards" hidden></div>
        <div data-tour="prototype-chat" hidden></div>
        <div data-tour="coverage-matrix" hidden></div>

        ${ui().banner({ tone: 'info', title: 'Two approvals on the prototype', body: 'This approval accepts the click-through screens and journeys (stage 04). It does not deploy anything. After the Build plan and Time & budget are approved, AIAE builds a container preview and the Business Owner accepts the deployed preview (06c).', actions: [ui().button({ label: 'See the deployed preview', variant: 'tertiary', size: 'sm', iconRight: 'arrow-right', href: href(ctx, 'preview') })] })}
        ${isApproved ? h`<div class="u-pkg-approved-banner">${icon('check-circle', { size: 18 })}<div><strong>Design approved</strong><p>Architecture and Prototype v${reviewV(ctx)} are locked. Registration and SAD preparation are on the previous tab; the ARB decision completes governance.</p></div><a class="c-btn c-btn--primary c-btn--sm" href="${ctx.nav.href('design', { sys: ctx.sys.id, view: 'governance' })}"><span>View progress</span>${icon('arrow-right', { size: 13 })}</a></div>` : ''}
        ${protoApproved && !isApproved ? h`<div class="u-pkg-approved-banner">${icon('check-circle', { size: 18 })}<div><strong>Prototype V${curV} approved</strong><p>The prototype is locked. Design completes when ${missing.length === 1 ? missing[0].label + ' is' : 'the System and infrastructure architecture and the AI architecture are'} also approved.</p></div><a class="c-btn c-btn--primary c-btn--sm" href="${missingArchHref(ctx, missing.length === 1 ? missing[0].kind : 'system')}"><span>${missing.length === 1 ? 'Approve ' + missing[0].label : 'Open Architecture'}</span>${icon('arrow-right', { size: 13 })}</a></div>` : ''}

        <article class="p-context-package-doc p-design-doc p-design-proto-clean" aria-label="Prototype screens">
          <header class="p-proto-showcase__head" data-tour="prototype-versions">
            <div class="p-proto-showcase__head-left">
              <div class="p-proto-showcase__title-row">
                <h2 class="p-proto-showcase__title">Prototype V${curV} screens</h2>
                <span class="u-badge ${protoApproved ? 'u-badge--high' : 'u-badge--medium'}">${protoApproved ? 'Approved' : 'AI Draft'}</span>
              </div>
              <p class="p-proto-showcase__sub">Preview every customer, advisor, and manager screen. Request changes or approve the complete version below.</p>
            </div>
            <div class="p-proto-showcase__head-right">
            <!----
              <div class="p-proto-showcase__versions" data-tour="prototype-versions">
                <span class="p-proto-showcase__vlabel">Version:</span>
                ${vers.map(function (x) {
                  return h`<button type="button" class="c-btn c-btn--sm ${x.v === curV ? 'c-btn--primary' : 'c-btn--secondary'}" data-action="proto-select" data-v="${x.v}"><span>v${x.v}</span>${x.v === ap ? icon('check', { size: 12 }) : ''}</button>`;
                })}
              </div>
              ---->
              <a class="c-btn c-btn--secondary" href="${protoHref(ctx, curV)}" target="_blank" rel="noopener" data-tour="open-prototype">
                ${icon('external', { size: 14 })}<span>Open full prototype</span>
              </a>
            </div>
          </header>

          <div class="p-proto-toolbar">
            <div class="p-proto-filters" role="tablist" aria-label="Filter prototype screens">
              <button type="button" class="p-proto-filter-btn ${curFilter === 'all' ? 'is-active' : ''}" data-action="proto-filter" data-filter="all">
                <span>All screens</span>
                <span class="p-proto-filter-count">${screens.length}</span>
              </button>
              <button type="button" class="p-proto-filter-btn ${curFilter === 'customer' ? 'is-active' : ''}" data-action="proto-filter" data-filter="customer">
                <span>Customer</span>
                <span class="p-proto-filter-count">${groupCount('customer')}</span>
              </button>
              <button type="button" class="p-proto-filter-btn ${curFilter === 'advisor' ? 'is-active' : ''}" data-action="proto-filter" data-filter="advisor">
                <span>Advisor</span>
                <span class="p-proto-filter-count">${groupCount('advisor')}</span>
              </button>
              <button type="button" class="p-proto-filter-btn ${curFilter === 'manager' ? 'is-active' : ''}" data-action="proto-filter" data-filter="manager">
                <span>Manager</span>
                <span class="p-proto-filter-count">${groupCount('manager')}</span>
              </button>
            </div>
          </div>

          <div class="p-proto-screens-clean">
            <div class="p-proto-tiles-grid">
              ${displayedScreens.map(function (s) {
                var meta = screenCategory(s.key);
                var hrefTarget = protoHref(ctx, curV, { screen: s.key });
                return h`<div class="p-proto-tile ${protoApproved ? 'is-approved' : ''}" data-screen="${s.key}">
                  <div class="p-proto-tile__head">
                    <div class="p-proto-tile__cat-group">
                      ${icon(meta.icon || s.icon, { size: 13 })}
                      <span class="p-proto-tile__cat">${meta.cat}</span>
                    </div>
                    <span class="u-badge ${protoApproved ? 'u-badge--high' : 'u-badge--neutral'}">
                      ${protoApproved ? icon('check', { size: 11 }) : ''}<span>${protoApproved ? 'Approved' : 'V' + curV + ' screen'}</span>
                    </span>
                  </div>

                  <a class="p-proto-tile__mockup-link" href="${hrefTarget}" target="_blank" rel="noopener" title="Preview ${s.label}">
                    <div class="p-proto-mockup" data-screen="${s.key}">
                      <div class="p-proto-mockup__bar">
                        <div class="p-proto-mockup__dots"><span></span><span></span><span></span></div>
                        <span class="p-proto-mockup__address">${screenRoute(s.key)}</span>
                      </div>
                      <div class="p-proto-mockup__body">
                        ${screenMockup(s.key)}
                        <div class="p-proto-mockup__overlay">
                          ${icon('external', { size: 14 })}<span>Preview Screen</span>
                        </div>
                      </div>
                    </div>
                  </a>

                  <div class="p-proto-tile__body">
                    <div class="p-proto-tile__title-line">
                      <h3 class="p-proto-tile__title">${s.label}</h3>
                      <span class="p-proto-tile__route">${screenRoute(s.key)}</span>
                    </div>
                    <p class="p-proto-tile__desc">${screenDesc(s.key)}</p>
                  </div>

                  <div class="p-proto-tile__footer">
                    <button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="design-request-changes" data-screen="${s.key}">
                      ${icon('edit', { size: 12 })}<span>Request change</span>
                    </button>
                    <a class="c-btn c-btn--secondary c-btn--sm" href="${hrefTarget}" target="_blank" rel="noopener" data-prototype-preview>
                      ${icon('external', { size: 12 })}<span>Preview</span>
                    </a>
                  </div>
                </div>`;
              })}
            </div>
          </div>

          <div data-tour="design-gate">
            <footer class="p-context-package-doc__review u-pkg-footer">
              <div>
                <strong>${isApproved ? 'Design approved · Phase 4 complete' : protoApproved && missing.length ? 'Prototype V' + curV + ' approved · architecture still to approve' : protoApproved ? 'Prototype V' + curV + ' approved' : 'Review Prototype V' + curV}</strong>
                <span>${isApproved ? 'Architecture and Prototype V' + reviewV(ctx) + ' are signed off. The ARB decision completes governance.' : protoApproved && missing.length ? 'Design completes when ' + (missing.length === 1 ? missing[0].label + ' is' : 'the System and infrastructure architecture and the AI architecture are') + ' approved.' : protoApproved ? 'This version is locked. Architecture approval is still needed to complete Design.' : 'Preview the screens above. Request changes or approve the complete prototype version.'}</span>
              </div>
              <div class="u-pkg-actions">
                ${!protoApproved ? h`<button type="button" class="c-btn c-btn--approve c-btn--lg" data-action="design-approve-stage">${icon('check', { size: 16 })}<span>Approve Prototype V${curV}</span></button>` : isApproved ? h`<a class="c-btn c-btn--primary c-btn--lg" href="${ctx.nav.stageHref(ctx.sys, 'plan')}"><span>Continue to Build Plan</span>${icon('arrow-right', { size: 14 })}</a>` : h`<a class="c-btn c-btn--primary c-btn--lg" href="${missingArchHref(ctx, missing.length === 1 ? missing[0].kind : 'system')}"><span>${missing.length === 1 ? 'Approve ' + missing[0].label : 'Open Architecture'}</span>${icon('arrow-right', { size: 14 })}</a>`}
              </div>
            </footer>
          </div>
        </article>
      </div>`;
    },
    mount: mountWithPreparation(function () {})
  };

  /* ================================================================ page */
  /* ================================================================ 04c registration & ARB */
  function arbGate(ctx) { return (ctx.sys.gates && ctx.sys.gates.arb) || { status: 'locked' }; }
  function arbApproved(ctx) { return arbGate(ctx).status === 'approved'; }
  function nameOf(id) { return id ? AIAE.model.personName(id) : 'someone'; }
  function me(ctx) { return ctx.user ? ctx.user.id : ctx.session.userId; }

  function registrationCard(ctx, locked) {
    var K = AIAE.accessKit, regs = K.registrations(ctx.sys);
    return h`<section class="p-gov__card" data-tour="arb-registration" aria-labelledby="p-gov-reg-h">
      <header class="p-gov__head"><div><h2 id="p-gov-reg-h">MetLife registration</h2><p>The system owner records each decision as applicable. A proof of concept may be marked not applicable with the reason.</p></div></header>
      <ul class="p-gov__rows">${regs.map(function (r) {
        var chip = r.status === 'recorded' ? ui().statusChip({ label: 'Recorded', tone: 'success', icon: 'check' }) : r.status === 'not-applicable' ? ui().statusChip({ label: 'Not applicable', tone: 'neutral' }) : ui().statusChip({ label: 'Pending', tone: 'warning' });
        var detail = r.status === 'recorded' ? 'Reference ' + r.ref : r.status === 'not-applicable' ? r.reason : r.help;
        var acts = locked ? '' : (r.status === 'pending'
          ? h`${ui().button({ label: 'Record decision', size: 'sm', variant: 'secondary', action: 'design-reg-set', data: { id: r.id, status: 'recorded' } })}${ui().button({ label: 'Not applicable', size: 'sm', variant: 'tertiary', action: 'design-reg-set', data: { id: r.id, status: 'not-applicable' } })}`
          : ui().button({ label: 'Change', size: 'sm', variant: 'tertiary', action: 'design-reg-set', data: { id: r.id, status: 'pending' } }));
        return h`<li class="p-gov__row" data-status="${r.status}"><div><strong>${r.label}</strong><p>${detail}</p></div><div class="p-gov__ctl">${chip}${acts}</div></li>`;
      })}</ul>
    </section>`;
  }
  /* P6: what the architect attaches to the versioned SAD before the ARB walkthrough. */
  function sadCard(ctx, locked) {
    var K = AIAE.accessKit, v = K.sadVersion(ctx.sys), rec = K.sad(ctx.sys), ready = K.sadReady(ctx.sys), n = K.counts(ctx.sys);
    var items = [
      { label: 'System and infrastructure architecture v' + v, href: href(ctx, 'architecture'), ok: artifactApproved(ctx, 'art-architecture') || approved(ctx) },
      { label: 'AI architecture v' + v + ' with its AI limits', href: href(ctx, 'architecture', { kind: 'ai' }), ok: artifactApproved(ctx, 'art-ai-architecture') || approved(ctx) },
      { label: 'Access register (' + n.total + ' items, ' + n.verified + ' approved or demo)', href: href(ctx, 'architecture'), ok: K.registerAccepted(ctx.sys) },
      { label: 'Review conditions and open decisions', href: href(ctx, 'architecture'), ok: true }
    ];
    return h`<section class="p-gov__card" data-tour="sad-prep" aria-labelledby="p-gov-sad-h">
      <header class="p-gov__head"><div><h2 id="p-gov-sad-h">Prepare the SAD for ARB</h2><p>The Solution Architect submits the versioned SAD for the ARB walkthrough. ARB approval and any conditions hold new onboarding and provisioning.</p></div>
        ${rec ? ui().statusChip({ label: 'SAD v' + rec.version + ' submitted', tone: 'success', icon: 'check' }) : ui().statusChip({ label: 'Not submitted', tone: 'warning' })}</header>
      ${ui().checklist(items.map(function (x) { return { label: x.label, ok: x.ok, href: x.href }; }))}
      <div class="p-gov__foot">${rec
        ? h`<span class="u-subtle">Submitted by ${nameOf(rec.by)} · ${U.fmtDate(rec.submittedAt, ctx.sys.market)}</span>`
        : ui().button({ label: 'Submit SAD v' + v + ' for the ARB walkthrough', variant: 'secondary', icon: 'send', action: 'design-sad-submit', disabled: !ready || locked, disabledReason: ready ? null : 'Approve the system architecture and AI architecture first.' })}</div>
    </section>`;
  }
  function arbRecordCard(ctx) {
    var K = AIAE.accessKit, rec = K.arbRecord(ctx.sys), done = arbApproved(ctx);
    if (!rec || !done) {
      return h`<section class="p-gov__card" aria-labelledby="p-gov-arb-h"><header class="p-gov__head"><div><h2 id="p-gov-arb-h">ARB decision record</h2><p>Recorded when the Governance Owner approves: approval ID, conditions, scope, approver and date. Pending, rejected or unmet conditions return to the owner; no approval is assumed.</p></div>${ui().statusChip({ label: 'Pending', tone: 'warning' })}</header></section>`;
    }
    return h`<section class="p-gov__card" data-tour="arb-record" aria-labelledby="p-gov-arb-h">
      <header class="p-gov__head"><div><h2 id="p-gov-arb-h">ARB decision record</h2><p>${rec.decision}. Dependent onboarding and provisioning follow the conditions below.</p></div>${ui().statusChip({ label: rec.id, tone: 'success', icon: 'shield-check' })}</header>
      ${ui().dl([
        { label: 'ARB approval ID', value: rec.id }, { label: 'Scope', value: rec.scope }, { label: 'SAD version', value: 'v' + rec.sadVersion },
        { label: 'Approved by', value: nameOf(rec.approvedBy) + ' · Governance Owner' }, { label: 'Date', value: rec.approvedAt ? U.fmtDate(rec.approvedAt, ctx.sys.market) : 'Sample decision' },
        { label: 'Valid until', value: U.fmtDate(rec.validUntil, ctx.sys.market) }
      ])}
      <h3 class="p-gov__sub">Conditions</h3>
      <ul class="p-gov__rows">${rec.conditions.map(function (c) {
        return h`<li class="p-gov__row" data-status="${c.met ? 'recorded' : 'pending'}"><div><strong>${c.text}</strong></div><div class="p-gov__ctl">${c.met ? ui().statusChip({ label: 'Met', tone: 'success', icon: 'check' }) : ui().statusChip({ label: 'Open', tone: 'warning' })}${c.met ? '' : ui().button({ label: 'Mark met', size: 'sm', variant: 'secondary', action: 'design-arb-condition', data: { id: c.id } })}</div></li>`;
      })}</ul>
    </section>`;
  }
  function govRender(ctx) {
    var s = simView(ctx); if (s) return s;
    var K = AIAE.accessKit, g = arbGate(ctx), done = g.status === 'approved', rec = K.arbRecord(ctx.sys);
    var top = '';
    if (done) top = ui().banner({ tone: 'success', title: 'Registration and ARB recorded' + (rec ? ' · ' + rec.id : ''), body: 'The versioned SAD is approved with conditions. The Build plan is unlocked.', actions: [ui().button({ label: 'Open the Build plan', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(ctx.sys, 'plan') })] });
    else if (g.status === 'changes-requested') top = ui().banner({ tone: 'warning', title: 'The Governance Owner asked for changes', body: 'AIAE updates the SAD notes. Resubmit the SAD for the ARB walkthrough when it is ready.' });
    else if (g.status === 'invalidated') top = ui().banner({ tone: 'warning', title: 'Approval cleared', body: 'The design changed, so registration and the ARB decision are recorded again for the new version.' });
    else top = ui().banner({ tone: 'info', title: 'Approve the exact system design before dependent work', body: 'MetLife governance owners and the ARB approve the versioned SAD. Until then the Build plan stays locked and no new onboarding or provisioning starts. Independent clarification and request drafting continue.' });
    return h`<div class="p-gov" data-tour="arb-page">
      ${top}
      ${registrationCard(ctx, done)}
      ${sadCard(ctx, done)}
      ${arbRecordCard(ctx)}
      ${ui().gateBar(ctx, 'arb', {
        inline: true, tour: 'arb-decision',
        summary: done ? null : (K.registrationDecided(ctx.sys) && K.sad(ctx.sys) ? 'Ready for the Governance Owner' : 'Record the registration decisions and submit the SAD'),
        lockedReason: 'Approve the prototype, system architecture and AI architecture first.',
        primaryLabel: 'Record the ARB approval', sendLabel: 'Send the SAD and registration to the Governance Owner', secondaryLabel: 'Request changes',
        readiness: [
          { label: 'Prototype, system architecture and AI architecture approved', ok: approved(ctx) },
          { label: 'EAI / DPC, RUBI and RUAI / PRA decisions recorded', ok: K.registrationDecided(ctx.sys) },
          { label: 'Versioned SAD submitted for the ARB walkthrough', ok: !!K.sad(ctx.sys) }
        ],
        chips: ['Add the open decision on Key Vault to the SAD', 'Clarify the India region boundary in the SAD', 'List the system MetIQ lead time in the SAD'],
        approveConfirm: { body: 'Recording the approval writes the ARB approval ID, conditions, scope and approver against this SAD version.', startsNext: ['The Build plan unlocks.', 'Conditions hold dependent onboarding until they are met.'] },
        afterApprove: function (approvalCtx, result) {
          if (!result || !result.approved) return;
          setTimeout(function () { window.location.href = approvalCtx.nav.stageHref(approvalCtx.sys, 'plan'); }, 250);
        }
      })}
    </div>`;
  }
  var govView = {
    layout: 'dashboard',
    title: function () { return 'Registration & ARB'; },
    subtitle: function (ctx) {
      if (arbApproved(ctx)) return 'MetLife registration and the ARB decision are recorded for this SAD version.';
      return 'Prepare MetLife registration and the versioned SAD from the approved architectures. The ARB decision follows design approval.';
    },
    status: function (ctx) { return arbApproved(ctx) ? 'done' : archApprovals(ctx).both ? 'current' : 'available'; },
    render: govRender
  };

  /* ================================================================ 06b/06c deployed prototype preview */
  function previewGate(ctx) { return (ctx.sys.gates && ctx.sys.gates.preview) || { status: 'locked' }; }
  function previewAccepted(ctx) { return previewGate(ctx).status === 'approved'; }
  function pipelineList(steps) {
    return h`<ol class="p-preview__steps" aria-label="Preview build steps">${steps.map(function (st) {
      var status = st.status || 'done';
      return h`<li data-status="${status}">${status === 'done' || status === 'passed' ? icon('check-circle', { size: 16 }) : status === 'running' ? ui().spinner({ ai: true }) : icon('circle', { size: 16 })}<span>${st.label}</span>${st.tool ? h`<span class="p-preview__tool">${st.tool}</span>` : ''}</li>`;
    })}</ol>`;
  }
  function previewRender(ctx) {
    var s = simView(ctx); if (s) return s;
    var K = AIAE.accessKit, p = K.preview(ctx.sys), blockers = K.previewBlockers(ctx.sys), build = job(ctx, 'design.previewbuild'), rebuild = job(ctx, 'design.previewrebuild');
    var running = build.status === 'running' || rebuild.status === 'running', active = rebuild.status === 'running' ? rebuild : build;
    var g = previewGate(ctx), accepted = g.status === 'approved';
    var intro = ui().banner({ tone: 'info', title: 'The deployed preview is the second prototype approval', body: 'Stage 04 approved the click-through design and deployed nothing. Here AIAE builds a container preview from the approved versions on sample data, and the Business Owner accepts the deployed preview (06c). A UI fix rebuilds it; a changed requirement returns to Requirements (02) and renews the affected approvals.' });
    var body;
    if (running) {
      var steps = (active.steps || []).map(function (x, i) { return { label: x.label, status: x.status === 'done' ? 'done' : x.status === 'running' ? 'running' : 'todo', tool: (K.PREVIEW_STEPS[i] || {}).tool }; });
      body = h`<section class="p-preview__card" data-tour="preview-build"><header class="p-gov__head"><div><h2>Building the preview</h2><p>GitHub → Azure Pipelines → tests and scans → Docker / BuildKit → CSA → ACR → AKS / ACA dev.</p></div>${ui().statusChip({ label: Math.round(active.progress || 0) + '%', tone: 'ai' })}</header>${pipelineList(steps)}</section>`;
    } else if (!p) {
      body = h`<section class="p-preview__card" data-tour="preview-build"><header class="p-gov__head"><div><h2>Prepare the prototype container</h2><p>AIAE uses approved India dev capacity, sample data and no live customer data or system calls.</p></div>${ui().statusChip({ label: blockers.length ? 'Waiting' : 'Ready to build', tone: blockers.length ? 'warning' : 'info' })}</header>
        ${blockers.length ? h`<ul class="p-preview__blockers">${blockers.map(function (b) { return h`<li>${icon('alert-circle', { size: 14 })}<span>${b}</span></li>`; })}</ul>` : ''}
        <div class="p-it-link"><a class="c-btn c-btn--secondary" href="${href(ctx, 'it-requests')}">Review MetLife IT support requests ${icon('arrow-right', { size: 14 })}</a></div>
        ${AIAE.widgets.accessRegister.render(ctx.sys, { previewOnly: true, editable: false, tour: 'preview-grants' })}
        <div class="p-gov__foot">${ui().button({ label: 'Build the preview', variant: 'primary', icon: 'play', action: 'design-preview-build', disabled: blockers.length > 0, disabledReason: blockers.join(' ') })}</div></section>`;
    } else {
      var fb = (p.feedback || []);
      body = h`<section class="p-preview__card" data-tour="preview-build"><header class="p-gov__head"><div><h2>Preview ${accepted && p.acceptedVersion ? 'v' + p.acceptedVersion + ' accepted' : 'v' + p.version + ' is ready'}</h2><p>Built from Prototype V${p.protoVersion} and Requirements v${p.requirementsVersion}. All build, scan and deployment steps passed.</p></div>${accepted ? ui().statusChip({ label: 'Accepted', tone: 'success', icon: 'lock' }) : ui().statusChip({ label: 'Awaiting review', tone: 'ai' })}</header>
        ${ui().dl([
          { label: 'Preview URL', value: h`<code>${p.url}</code>` }, { label: 'Image digest', value: h`<code>${p.digest}</code>` },
          { label: 'Built', value: U.fmtDate(p.builtAt, ctx.sys.market) }, { label: 'Reviewers', value: p.reviewers.map(nameOf).join(' · ') + ' (authorized reviewer access only)' }
        ])}
        <div class="p-gov__foot">${ui().button({ label: 'Open the sample preview', variant: 'secondary', icon: 'external', href: protoHref(ctx, p.protoVersion), target: '_blank' })}</div>
        <h3 class="p-gov__sub">Build evidence</h3>${pipelineList(p.evidence.map(function (e) { return { label: e.label, status: 'done', tool: e.tool }; }))}
      </section>
      <section class="p-preview__card" data-tour="preview-feedback"><header class="p-gov__head"><div><h2>Reviewer feedback</h2><p>Each note is tied to the preview, requirement and screen versions it was given on.</p></div></header>
        ${fb.length ? h`<ul class="p-gov__rows">${fb.map(function (f) { return h`<li class="p-gov__row" data-status="${f.status === 'open' ? 'pending' : 'recorded'}"><div><strong>${f.id}${f.screen ? ' · ' + screenLabel(ctx, f.screen) : ''}</strong><p>${f.text}</p><span class="u-subtle">Preview v${f.previewVersion} · Requirements v${f.requirementsVersion} · Prototype V${f.protoVersion} · ${nameOf(f.by)}</span></div><div class="p-gov__ctl">${ui().statusChip({ label: f.status === 'open' ? 'Open' : f.status === 'addressed' ? 'Addressed in a rebuild' : 'Noted', tone: f.status === 'open' ? 'warning' : 'success' })}</div></li>`; })}</ul>` : h`<p class="u-subtle">No feedback recorded yet.</p>`}
        ${accepted ? '' : h`<form class="p-preview__form" data-form="design-preview-feedback" novalidate>
          <label><span class="p-limits__label">Screen</span><select class="c-select" name="screen"><option value="">Whole preview</option>${(P(ctx).screens || []).map(function (sc) { return h`<option value="${sc.key}">${sc.label}</option>`; })}</select></label>
          <label class="p-preview__form-text"><span class="p-limits__label">Feedback</span><textarea class="c-textarea" name="text" rows="2" placeholder="What should change on the deployed preview?"></textarea></label>
          ${ui().button({ label: 'Record feedback', type: 'submit', variant: 'secondary', icon: 'chat' })}</form>`}
      </section>`;
    }
    var bar = ui().gateBar(ctx, 'preview', {
      inline: true, tour: 'preview-approval',
      summary: accepted ? null : p ? 'Ready for the Business Owner' : 'The preview must be built first',
      lockedReason: 'The preview is built after the Build plan and Time & budget are approved.',
      primaryLabel: 'Accept the deployed prototype', sendLabel: 'Send the deployed preview for acceptance', secondaryLabel: 'Request a UI fix',
      readiness: [
        { label: 'Build plan and Time & budget approved', ok: (ctx.sys.gates.plan.status === 'approved') && (ctx.sys.gates.budget.status === 'approved') },
        { label: 'MetLife-approved preview access recorded', ok: K.previewGrants(ctx.sys).ok },
        { label: 'Preview built, scanned and deployed to approved dev capacity', ok: !!p },
        { label: 'ARB conditions acknowledged', ok: K.openConditions(ctx.sys).length === 0 }
      ],
      chips: ['Show the consent wording larger on the sign-up form', 'Sort the advisor queue by priority score', 'Fix the Hindi greeting on the preferences screen'],
      approveConfirm: { body: 'Accepting locks this preview version. Feedback stays recorded against the versions it was given on.', startsNext: ['Coding can start once engineering tool access is approved.'] }
    });
    return h`<div class="p-gov">${intro}${body}${bar}</div>`;
  }
  var previewView = {
    layout: 'dashboard',
    title: function () { return 'Deployed preview'; },
    subtitle: function (ctx) {
      if (previewAccepted(ctx)) return 'The deployed preview is accepted. Coding can start once engineering tool access is approved.';
      return 'A container preview of the approved prototype, accepted by the Business Owner before any code is written (06b · 06c).';
    },
    status: function (ctx) { return previewAccepted(ctx) ? 'done' : ctx.sys.gates.budget && ctx.sys.gates.budget.status === 'approved' ? 'current' : 'available'; },
    locked: function (ctx) {
      if (ctx.sim) return null;
      var g = ctx.sys.gates;
      return g.plan && g.plan.status === 'approved' && g.budget && g.budget.status === 'approved' ? null : 'The deployed preview is built after the Build plan and Time & budget are approved.';
    },
    render: previewRender,
    mount: function (ctx) {
      if (AIAE.preview || ctx.sim) return;
      var K = AIAE.accessKit;
      if (K.preview(ctx.sys) || K.previewBlockers(ctx.sys).length) return;
      if (job(ctx, 'design.previewbuild').status === 'idle' && job(ctx, 'design.previewrebuild').status === 'idle') ctx.jobs.start(ctx.sys.id, 'design.previewbuild');
    }
  };

  function itRequestsRender(ctx) {
    var list = AIAE.accessKit.manualRequests(ctx.sys);
    var pending = list.filter(function (r) { return !r.verified; }).length;
    var samples = list.filter(function (r) { return r.sample; }).length;
    return h`<div class="p-gov p-it-requests">
      <div data-tour="it-requests">${ui().banner({ tone: pending || samples ? 'warning' : 'success', title: pending ? 'Request text ready for MetLife IT' : samples ? 'Demo sample grants shown for this checkpoint' : 'MetLife access approval recorded', body: '1. Copy the prepared text. 2. A MetLife person raises and follows up with MetLife support outside AIAE. 3. After MetLife approves and grants access, that person returns here to provide the approval details. AIAE cannot submit or monitor support tickets. Only work needing unconfirmed access waits; other ready work continues.' + (samples ? ' Demo grants are illustrative, not real MetLife approvals.' : '') })}</div>
      ${list.map(function (r, i) { return h`<section class="p-preview__card p-it-card" data-request="${r.id}">
        <header class="p-gov__head"><div><h2>${r.title}</h2><p>${r.when} · Needed ${r.needed}</p></div>${ui().statusChip({ label: r.sample ? 'Demo sample' : r.verified ? 'MetLife approval recorded' : 'Approval details needed', tone: r.sample ? 'neutral' : r.verified ? 'success' : 'warning' })}</header>
        ${ui().dl([{ label: 'For MetLife IT / owner', value: r.owner }, { label: 'MetLife support route', value: r.route }, { label: 'Access needed', value: r.grants.map(function (g) { return g.label; }).join(' · ') }])}
        <div ${i === 0 ? raw('data-tour="it-ticket-content"') : ''}><label class="p-it-card__contents"><span>Prepared text for a person to submit to MetLife support</span><textarea class="c-textarea" readonly rows="4">${r.content}</textarea></label>
        <div class="p-gov__foot">${ui().button({ label: 'Copy ticket contents', variant: 'secondary', icon: 'copy', action: 'design-it-copy', data: { id: r.id } })}<span class="u-subtle">MetLife IT submits and follows up outside AIAE.</span></div></div>
        ${r.sample ? h`<p class="p-it-card__record">Illustrative grant for the read-only demo. A real delivery requires MetLife to confirm approval and active access.</p>` : r.verified ? h`<p class="p-it-card__record"><strong>MetLife approval recorded</strong> · Confirmed by ${r.confirmedBy} · ${r.identity} · ${r.approvedScope} · Evidence: ${r.evidence} · Expires ${U.fmtDate(r.expires, ctx.sys.market)}</p>` : h`<form data-form="design-it-confirm" ${i === 0 ? raw('data-tour="it-approval"') : ''} class="p-it-form" novalidate><input type="hidden" name="id" value="${r.id}"><strong>Tell AIAE when MetLife has approved access</strong><p class="u-subtle">Complete this only after MetLife IT confirms that the grant is active. AIAE does not check the support queue.</p><label>MetLife person confirming approval<input class="c-input" name="confirmedBy" required></label><label>Approval reference or evidence<input class="c-input" name="evidence" required></label><label>Granted identity<input class="c-input" name="identity" required></label><label>Approved access scope<input class="c-input" name="scope" required></label><label>Grant expiry date<input class="c-input" type="date" name="expires" required></label><label class="p-it-form__attest"><input type="checkbox" name="attested" value="yes" required><span>I confirm MetLife approved this request and the access is active.</span></label>${ui().button({ label: 'Record MetLife approval', type: 'submit', variant: 'primary' })}</form>`}
      </section>`; })}
      ${AIAE.widgets.accessRegister.render(ctx.sys, { editable: false })}
    </div>`;
  }
  var itRequestsView = { layout: 'dashboard', title: function () { return 'MetLife IT support requests'; }, subtitle: function () { return 'AIAE prepares text for manual submission; MetLife tells AIAE when access is approved (00a · 04a · 06a).'; }, status: function (ctx) { return AIAE.accessKit.manualRequests(ctx.sys).every(function (r) { return r.verified && !r.sample; }) ? 'done' : 'current'; }, render: itRequestsRender };

  AIAE.page('design', {
    stage: 'design', requiresSystem: true,
    layout: function (ctx, v) { return v === 'architecture' ? 'canvas' : 'dashboard'; },
    views: { architecture: archView, 'it-requests': itRequestsView, governance: govView, prototype: protoView, preview: previewView },
    defaultView: function (ctx) { return 'architecture'; },
    actions: {
      'design-it-copy': function (ctx, el) {
        var card = el.closest('[data-request]');
        var field = card && card.querySelector('textarea[readonly]');
        if (!field) return;
        var copied = function () { ui().toast({ tone: 'success', text: 'Ticket contents copied. MetLife IT submits them through its own support process.' }); };
        var fallback = function () { field.focus(); field.select(); if (document.execCommand && document.execCommand('copy')) copied(); else ui().toast({ tone: 'info', text: 'Select and copy the prepared text for MetLife IT.' }); };
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(field.value).then(copied, fallback);
        else fallback();
      },
      'design-reg-set': function (ctx, el) {
        commit(ctx, 'Registration decision', function (sys) { AIAE.accessKit.setRegistration(sys, el.dataset.id, el.dataset.status, me(ctx)); });
      },
      'design-sad-submit': function (ctx) {
        commit(ctx, 'Submit SAD', function (sys) { AIAE.accessKit.submitSad(sys, me(ctx)); AIAE.model.refreshGates(sys); });
        ui().toast({ tone: 'success', title: 'SAD submitted for the ARB walkthrough', text: 'The Governance Owner records the ARB decision next.' });
      },
      'design-arb-condition': function (ctx, el) {
        commit(ctx, 'ARB condition', function (sys) { AIAE.accessKit.setCondition(sys, el.dataset.id, true); });
      },
      'design-preview-build': function (ctx) { ctx.jobs.start(ctx.sys.id, 'design.previewbuild'); },
      'design-preview-cancel': function (ctx, el) { ctx.jobs.cancel(ctx.sys.id, el.dataset.job); },
      'design-approve-arch': function (ctx) {
        return ui().withApprovalLock(ctx, 'design:architecture', function () {
          var v = selV(ctx);
          var completed = false;
          var by = ctx.user ? ctx.user.id : ctx.session.userId;
          commit(ctx, 'Approve architecture', function (s) {
          approveArtifact(s, 'art-architecture', by);
          AIAE.accessKit.acceptRegister(s, by);
          completed = completeDesignIfReady(s, ctx, v);
          });
          ui().toast({
            tone: 'success',
            title: completed ? 'Design approved' : 'System and infrastructure architecture approved',
            text: completed ? 'Both architectures and Prototype V' + v + ' are locked. The ARB decision completes governance; the Build plan is drafted meanwhile.' : 'The AI architecture and the prototype are approved separately.'
          });
          if (completed) startPlanAndOpen(ctx);
          else AIAE.ctx().rerender();
          return true;
        });
      },
      'design-approve-ai': function (ctx) {
        if (!AIAE.accessKit.limitsValid(ctx.sys)) { ui().toast({ tone: 'warning', title: 'Set the AI limits first', text: 'The AI architecture approval includes token, cost, timeout, retry and failure limits.' }); return false; }
        return ui().withApprovalLock(ctx, 'design:ai', function () {
          var v = selV(ctx);
          var completed = false;
          var by = ctx.user ? ctx.user.id : ctx.session.userId;
          commit(ctx, 'Approve AI architecture', function (s) {
          approveArtifact(s, 'art-ai-architecture', by);
          completed = completeDesignIfReady(s, ctx, v);
          });
          ui().toast({
            tone: 'success',
            title: completed ? 'Design approved' : 'AI architecture approved',
            text: completed ? 'Both architectures and Prototype V' + v + ' are locked. The ARB decision completes governance; the Build plan is drafted meanwhile.' : 'The system and infrastructure architecture and the prototype are approved separately.'
          });
          if (completed) startPlanAndOpen(ctx);
          else AIAE.ctx().rerender();
          return true;
        });
      },
      'design-approve-stage': function (ctx) {
        return ui().withApprovalLock(ctx, 'design:prototype:' + selV(ctx), function () {
          var v = selV(ctx);
          var completed = false;
          var by = ctx.user ? ctx.user.id : ctx.session.userId;
          commit(ctx, 'Approve prototype v' + v, function (s) {
          approveArtifact(s, 'art-prototype-v' + v, by);
          completed = completeDesignIfReady(s, ctx, v);
          });
          ui().toast({
            tone: 'success',
            title: completed ? 'Design approved' : 'Prototype V' + v + ' approved',
            text: completed ? 'Both architectures and Prototype V' + v + ' are locked. The ARB decision completes governance; the Build plan is drafted meanwhile.' : 'The system and infrastructure architecture and the AI architecture are still to approve.'
          });
          if (completed) startPlanAndOpen(ctx);
          else AIAE.ctx().rerender();
          return true;
        });
      },
      'design-request-changes': function (ctx, el) {
        var v = selV(ctx);
        var screens = P(ctx).screens || [];
        var prototypeOnly = ctx.view === 'prototype';
        reopenArtifact(ctx, prototypeOnly ? 'art-prototype-v' + v : ((el && el.dataset && el.dataset.kind) || ctx.params.kind) === 'ai' ? 'art-ai-architecture' : 'art-architecture');
        var preferredScreen = prototypeOnly && el && el.dataset ? el.dataset.screen : null;
        var preferred = screens.filter(function (s) { return s.key === preferredScreen; })[0] || null;

        if (!prototypeOnly) {
          var archKind = (el && el.dataset && el.dataset.kind) ? el.dataset.kind : (ctx.params.kind || 'system');
          var archTitle = archKind === 'infrastructure' ? 'Infrastructure architecture' : archKind === 'ai' ? 'AI architecture' : 'System architecture';
          var chips = [];
          var placeholder = '';
          var initialMsg = '';

          if (archKind === 'infrastructure') {
            chips = [
              'Add Azure Application Gateway WAF v2',
              'Enforce Private Endpoints for Azure SQL',
              'Configure Azure Key Vault HSM keys',
              'Enable Log Analytics Workspace diagnostics'
            ];
            placeholder = 'Describe what to change in Infrastructure architecture…';
            initialMsg = 'What changes would you like to request for Infrastructure architecture? Describe the Azure service, subnet, security, or observability adjustment below.';
          } else if (archKind === 'ai') {
            chips = [
              'Add DPDP PII guardrails & masking tier',
              'Use MetIQ Enterprise LLM via Private Link',
              'Add LangSmith observability & step traces',
              'Update Azure AI Search RAG retrieval top-k'
            ];
            placeholder = 'Describe what to change in AI architecture…';
            initialMsg = 'What changes would you like to request for AI architecture? Describe the MetIQ model, RAG pipeline, guardrails, or agent orchestration adjustment below.';
          } else {
            chips = [
              'Update quiet hours to 09:00–21:00 IST',
              'Add webhook listener for lead capture',
              'Adjust retry cadence and quiet hours',
              'Clarify advisor queue routing'
            ];
            placeholder = 'Describe what to change in System architecture…';
            initialMsg = 'What changes would you like to request for System architecture? Describe any application flow, integration, control, or rule to adjust below.';
          }

          if (AIAE.shell && AIAE.shell.openAsk) {
            AIAE.shell.openAsk(true, {
              mode: 'request-changes',
              gate: 'design',
              stage: 'design',
              title: 'Request changes',
              topic: archTitle,
              placeholder: placeholder,
              initialMessage: initialMsg,
              chips: chips
            });
            return;
          }
        }

        var targetOpts = '';
        if (prototypeOnly) {
          targetOpts = h`<optgroup label="Prototype screens (v${v})">
            ${screens.map(function (s) { return h`<option value="proto-${s.key}"${s.key === preferredScreen ? raw(' selected') : ''}>Screen: ${s.label} (${s.group})</option>`; })}
          </optgroup>`;
        } else if (archKind === 'infrastructure') {
          targetOpts = h`<optgroup label="Infrastructure architecture (Azure & Cloud)">
            <option value="arch-infra-all" selected>All Infrastructure architecture</option>
            <option value="arch-az-appgw">Azure Application Gateway & WAF v2</option>
            <option value="arch-az-dns">Azure Private DNS & Private Endpoints</option>
            <option value="arch-az-entra">Microsoft Entra ID (SSO & IAM)</option>
            <option value="arch-az-keyvault">Azure Key Vault (HSM Secrets)</option>
            <option value="arch-az-aca">Azure Container Apps (Microservices)</option>
            <option value="arch-az-servicebus">Azure Service Bus (Async messaging)</option>
            <option value="arch-az-func">Azure Functions (Event processing workers)</option>
            <option value="arch-az-redis">Azure Cache for Redis (Dedupe locks)</option>
            <option value="arch-az-sql">Azure SQL Database (Encrypted business state)</option>
            <option value="arch-az-blob">Azure Blob Storage (Immutable audit archive)</option>
            <option value="arch-az-cosmos">Azure Cosmos DB (Session store)</option>
            <option value="arch-az-monitor">Azure Monitor & APM metrics</option>
            <option value="arch-az-loganalytics">Azure Log Analytics Workspace</option>
            <option value="arch-ext-sf">Salesforce CRM connection</option>
            <option value="arch-ext-adobe">Adobe Journey Optimizer connection</option>
            <option value="arch-ext-wa">WhatsApp / SMS Carrier gateway</option>
          </optgroup>
          <optgroup label="Other architecture sections">
            <option value="arch-system-all">Switch to: System architecture</option>
            <option value="arch-ai-all">Switch to: AI architecture</option>
          </optgroup>
          <optgroup label="Prototype screens (v${v})">
            ${screens.map(function (s) { return h`<option value="proto-${s.key}">Screen: ${s.label} (${s.group})</option>`; })}
          </optgroup>
          <optgroup label="General">
            <option value="general-privacy">Data privacy & Compliance</option>
            <option value="general-other">Other design adjustment</option>
          </optgroup>`;
        } else if (archKind === 'ai') {
          targetOpts = h`<optgroup label="AI architecture (MetIQ & LangGraph)">
            <option value="arch-ai-all" selected>All AI architecture</option>
            <option value="arch-ai-intake">Lead & Prompt intake tier</option>
            <option value="arch-ai-safety">Azure AI Content Safety filter</option>
            <option value="arch-ai-pii">PII Guardrails & DPDP Masking tier</option>
            <option value="arch-ai-copilot">Advisor Copilot UI & summary</option>
            <option value="arch-ai-langgraph">LangGraph Multi-Agent Orchestrator</option>
            <option value="arch-ai-metiq">MetIQ Enterprise LLM Engine (Private Link)</option>
            <option value="arch-ai-rag">Azure AI Search RAG Pipeline (Context Retrieval)</option>
            <option value="arch-ai-vector">Vector Index & Semantic Search</option>
            <option value="arch-ai-scoring">Intent & priority scoring engine</option>
            <option value="arch-ai-bilingual">Bilingual Prompt Templates (English & Hindi)</option>
            <option value="arch-ai-corpus">MetLife Grounding Corpus (Knowledge base)</option>
            <option value="arch-ai-hitl">Human-in-the-Loop Advisor Validation Gate</option>
            <option value="arch-ai-langsmith">LangSmith Observability & Step Traces</option>
            <option value="arch-ai-audit">Model Evaluation & Compliance Audit Store</option>
          </optgroup>
          <optgroup label="Other architecture sections">
            <option value="arch-system-all">Switch to: System architecture</option>
            <option value="arch-infrastructure-all">Switch to: Infrastructure architecture</option>
          </optgroup>
          <optgroup label="Prototype screens (v${v})">
            ${screens.map(function (s) { return h`<option value="proto-${s.key}">Screen: ${s.label} (${s.group})</option>`; })}
          </optgroup>
          <optgroup label="General">
            <option value="general-privacy">Data privacy & Compliance</option>
            <option value="general-other">Other design adjustment</option>
          </optgroup>`;
        } else {
          targetOpts = h`<optgroup label="System architecture">
            <option value="arch-system-all" selected>All System architecture</option>
            <option value="arch-signupform">Lead form (Web & campaign forms)</option>
            <option value="arch-messaging">SMS / WhatsApp Gateway</option>
            <option value="arch-ingest">Lead capture & phone normalisation</option>
            <option value="arch-identity">Duplicate check & identity match</option>
            <option value="arch-consent">Opt-in & consent rules</option>
            <option value="arch-router">Journey router & data flows</option>
            <option value="arch-cadence">Cadence scheduler & quiet hours (09:00–21:00 IST)</option>
            <option value="arch-priority">Priority scoring rules</option>
            <option value="arch-handoff">Sales / advisor queue handoff</option>
            <option value="arch-advisorapp">Sales web app interface</option>
            <option value="arch-leaddb">Encrypted lead database</option>
            <option value="arch-consentstore">Consent audit store</option>
            <option value="arch-decisionlog">Decision explainability log</option>
            <option value="arch-campaign">Adobe Journey Optimizer campaign</option>
            <option value="arch-salesforce">Salesforce CRM sync</option>
          </optgroup>
          <optgroup label="Other architecture sections">
            <option value="arch-infrastructure-all">Switch to: Infrastructure architecture</option>
            <option value="arch-ai-all">Switch to: AI architecture</option>
          </optgroup>
          <optgroup label="Prototype screens (v${v})">
            ${screens.map(function (s) { return h`<option value="proto-${s.key}">Screen: ${s.label} (${s.group})</option>`; })}
          </optgroup>
          <optgroup label="General">
            <option value="general-privacy">Data privacy & Compliance</option>
            <option value="general-other">Other design adjustment</option>
          </optgroup>`;
        }

        ui().sheet.open({
          title: prototypeOnly ? 'Request change: ' + (preferred ? preferred.label : 'Prototype V' + v) : archTitle,
          description: prototypeOnly ? 'Describe the update for this screen. AIAE will create a new prototype version and keep V' + v + ' available.' : archDesc,
          width: 520,
          body: h`<div class="c-form-stack">
            <label class="c-field"><span class="c-field__label">Target section & component</span>
              <select class="c-select" name="target" data-design-change-target>
                ${targetOpts}
              </select>
            </label>
            <label class="c-field"><span class="c-field__label">Describe what AIAE should change</span>
              <textarea class="c-textarea" name="notes" rows="4" data-design-change-notes placeholder="Describe the exact component, rule, parameter, or flow to change."></textarea>
            </label>
          </div>`,
          primary: 'Submit change request',
          secondary: 'Cancel',
          onPrimary: function (data, d) {
            var target = d.querySelector('[data-design-change-target]');
            var notes = d.querySelector('[data-design-change-notes]');
            var text = notes ? notes.value.trim() : '';
            if (!text) {
              ui().toast({ tone: 'warning', text: 'Describe the change first.' });
              return false;
            }
            if (prototypeOnly) {
              sendRequest(ctx, text, target.value.replace(/^proto-/, ''));
            } else {
              var targetText = (target && target.options && target.selectedIndex >= 0 && target.options[target.selectedIndex]) ? target.options[target.selectedIndex].text : (target ? target.value : '');
              var effectiveKind = /^arch-(infra|az-|ext-)/.test(target.value) ? 'infrastructure' : /^arch-ai-/.test(target.value) ? 'ai' : archKind;
              commit(ctx, 'Request architecture change', function (s) {
                s.design.comments = s.design.comments || [];
                s.design.comments.push({
                  id: U.uid('cm'),
                  kind: effectiveKind,
                  node: target.value.replace(/^arch-/, ''),
                  target: targetText,
                  author: ctx.user ? ctx.user.id : ctx.session.userId,
                  text: text,
                  resolved: false,
                  at: U.now()
                });
              });
              var sectionLabel = effectiveKind === 'infrastructure' ? 'Infrastructure' : effectiveKind === 'ai' ? 'AI' : 'System';
              ui().toast({
                tone: 'ai',
                title: sectionLabel + ' architecture change requested',
                text: 'The request for ' + targetText + ' is saved. AIAE will apply it to the next architecture revision.'
              });
              ctx.rerender();
            }
            return true;
          }
        });
      },
      'design-sim-retry': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
      'design-start': function (ctx) {
        if (!requirementsApproved(ctx)) { ui().toast({ tone: 'warning', text: 'Wait for MetLife to approve final requirements and test cases before generating the prototype.' }); return; }
        AIAE.jobs.startGroup(ctx.sys.id, JOBS);
        ui().toast({ tone: 'ai', title: 'Design started', text: 'Two agents are drafting the architecture and the prototype.' });
      },
      'design-retry': function (ctx, el) {
        if (!requirementsApproved(ctx)) return;
        var k = el.dataset.job;
        if (k) AIAE.jobs.start(ctx.sys.id, k); else JOBS.forEach(function (j) { if (job(ctx, j).status !== 'done') AIAE.jobs.start(ctx.sys.id, j); });
      },
      'design-more': function (ctx, el) {
        ui().popover(el, ui().menu([{ label: 'Ask AIAE to redo the design', icon: 'refresh', action: 'design-redo' }, { label: 'View approval record', icon: 'history', action: 'gate-record', data: { gate: 'design' } }], { label: 'Design actions' }), { pad: false, placement: 'bottom-end' });
      },
      'design-redo': function (ctx) {
        if (!requirementsApproved(ctx)) return;
        ui().editGuard(ctx, 'design', { what: 'the design', reason: 'Asked AIAE to redo the design' }).then(function (ok) {
          if (!ok) return;
          AIAE.jobs.startGroup(ctx.sys.id, JOBS);
          ui().toast({ tone: 'ai', text: 'AIAE is redoing the design. Existing versions stay available.' });
        });
      },
      'arch-kind': function (ctx, el) {
        var kind = el.dataset.kind;
        if (kind !== 'infrastructure' && kind !== 'ai') kind = 'system';
        ctx.nav.setView('architecture', { kind: kind === 'system' ? null : kind, tab: null, node: null });
      },
      'arch-tab': function (ctx, el) { ctx.nav.setView('architecture', { tab: el.dataset.key === 'journey' ? null : el.dataset.key, node: null }); },
      'arch-node': function (ctx, el) {
        var id = el.dataset.node;
        AIAE.shell.openAsk(false);
        ctx.nav.setView('architecture', { node: ctx.params.node === id ? null : id });
      },
      'arch-close': function (ctx) { ctx.nav.setView('architecture', { node: null }); },
      'arch-fullscreen': function (ctx) {
        var tab = archTab(ctx);
        var title = tab === 'infrastructure' ? 'Infrastructure Architecture' : tab === 'ai' ? 'AI Architecture' : 'System Architecture';
        var desc = tab === 'infrastructure' ? 'Azure hosting, VNet private subnets, and observability' : tab === 'ai' ? 'MetIQ LLM, LangGraph orchestration, and RAG pipeline' : 'Channel intake, core business logic, and enterprise integrations';
        ui().modal.open({ title: 'Architecture · ' + title, description: desc, size: 'lg', className: 'p-design-fullmodal', body: raw('<div class="p-design-fullcanvas"></div>'), secondary: 'Close',
          onOpen: function (d) { var el = d.querySelector('.p-design-fullcanvas'); setTimeout(function () { AIAE.widgets.architecture.render(el, tab, { content: C(ctx), sys: ctx.sys, id: 'archfs-' + tab, nodeAction: 'arch-node-fs', markerId: 'archfs' }); }, 50); } });
      },
      'arch-node-fs': function (ctx, el) { ui().modal.close(); ctx.nav.setView('architecture', { node: el.dataset.node }); },
      'proto-select': function (ctx, el) {
        var v = Number(el.dataset.v);
        commit(ctx, 'Select prototype version', function (s) { s.design.selectedVersion = v; });
        ctx.nav.setView('prototype', { v: v });
      },
      'proto-filter': function (ctx, el) {
        var f = el.dataset.filter;
        ctx.nav.setView('prototype', { filter: f === 'all' ? null : f });
      },
      'proto-chip': function (ctx, el) { sendRequest(ctx, el.dataset.value); },
      'proto-compare': function (ctx, el) {
        var v = Number(el.dataset.v), ver = version(ctx, v);
        if (!ver) return;
        ui().modal.open({ title: 'Compare v' + v + ' with v' + (v - 1), description: U.plural((ver.changes || []).length, 'screen') + ' changed. Every other screen is the same as v' + (v - 1) + '.', size: 'md',
          body: h`<ul class="p-design-compare">${(ver.changes || []).map(function (ch) { return h`<li><h3 class="p-design-h3">${ch.screenLabel}</h3><div class="p-design-compare__cols"><div><span class="p-design-compare__l">v${v - 1}</span><p>${ch.before}</p></div>${icon('arrow-right', { size: 16 })}<div><span class="p-design-compare__l is-new">v${v}</span><p>${ch.after}</p></div></div><p class="p-design-muted">${ch.note}</p></li>`; })}</ul>`,
          primary: { label: 'Open v' + v + ' in a new tab' }, secondary: 'Close',
          onPrimary: function () { window.open(protoHref(ctx, v), '_blank', 'noopener'); return true; } });
      },
      'review-version': function (ctx, el) { var v = Number(el.dataset.value); commit(ctx, 'Choose version to approve', function (s) { s.design.reviewVersion = v; s.design.selectedVersion = v; }); },
      'review-include': function (ctx, el) { var id = el.dataset.id, on = !!el.checked; commit(ctx, 'Include comment', function (s) { (s.design.comments || []).forEach(function (c) { if (c.id === id) c.include = on; }); }); },
      'review-resolve': function (ctx, el) {
        var id = el.dataset.id;
        commit(ctx, 'Resolve comment', function (s) { (s.design.comments || []).forEach(function (c) { if (c.id === id) { c.resolved = true; c.resolution = 'Resolved by ' + (ctx.user ? ctx.user.name : 'you'); } }); AIAE.design.syncMilestones(s, AIAE.content(s, 'design')); });
      }
    },
    forms: {
      'design-it-confirm': function (ctx, form, data) {
        if (data.attested !== 'yes') { ui().toast({ tone: 'warning', text: 'Confirm that MetLife approved and activated access first.' }); return; }
        try { commit(ctx, 'Record MetLife access approval', function (sys) { AIAE.accessKit.recordMetLifeApproval(sys, data.id, data, me(ctx)); }); }
        catch (e) { ui().toast({ tone: 'warning', title: 'MetLife approval details needed', text: e.message }); return; }
        ui().toast({ tone: 'success', title: 'MetLife approval recorded', text: 'The linked activity may proceed when its other prerequisites are ready.' });
      },
      'design-ai-limits': function (ctx, form, data) {
        try { commit(ctx, 'Save the AI limits', function (sys) { AIAE.accessKit.setLimits(sys, data, me(ctx)); }); }
        catch (e) { ui().toast({ tone: 'warning', title: 'Check the limits', text: 'Enter whole numbers for tokens, cost, timeout and retries.' }); return; }
        ui().toast({ tone: 'success', title: 'AI limits saved', text: 'They are approved with the AI architecture.' });
      },
      'design-preview-feedback': function (ctx, form, data) {
        var text = String(data.text || '').trim();
        if (!text) { ui().toast({ tone: 'warning', text: 'Write the feedback first.' }); return; }
        commit(ctx, 'Preview feedback', function (sys) { AIAE.accessKit.addFeedback(sys, text, data.screen, me(ctx)); });
        ui().toast({ tone: 'success', title: 'Feedback recorded', text: 'Use Request a UI fix to rebuild the preview, or accept it as it is.' });
      },
      'proto-send': function (ctx, form, data) { sendRequest(ctx, data.message); },
      'design-add-comment': function (ctx, form, data) {
        var text = String(data.text || '').trim();
        if (!text) { ui().toast({ tone: 'warning', text: 'Write the comment first.' }); return; }
        var p = AIAE.widgets.architecture.part(C(ctx), data.node);
        commit(ctx, 'Add comment', function (s) {
          s.design.comments = s.design.comments || [];
          s.design.comments.push({ id: U.uid('cm'), node: data.node, target: 'Architecture · ' + p.title, author: ctx.user ? ctx.user.id : ctx.session.userId, text: text, resolved: false, at: U.now() });
          AIAE.design.syncMilestones(s, AIAE.content(s, 'design'));
        });
        ui().toast({ tone: 'success', text: 'Comment added. Resolve it before approving the prototype.' });
      }
    }
  });

  /* Approving the design approves the chosen prototype version only. */
  AIAE.bus.on('gate:approved', function (e) {
    if (!e || e.gate !== 'design') return;
    AIAE.store.commit('Approve prototype version', function (st) {
      var s = st.systems[e.sysId]; if (!s) return;
      var v = s.design.reviewVersion || AIAE.design.latest(s);
      s.design.approvedVersion = v;
      (s.artifacts || []).forEach(function (a) { if (a.kind === 'prototype' && a.version !== v && a.status === 'approved') { a.status = 'draft'; a.approvedBy = null; } });
    });
  });
  AIAE.bus.on('job', function (e) {
    if (!e || e.type !== 'done') return;
    var ctx = AIAE.ctx();
    if (!ctx.sys || ctx.sys.id !== e.sysId) return;
    if (e.key === 'design.prototype-revise') {
      var v = AIAE.design.latest(ctx.sys);
      ui().toast({ tone: 'success', title: 'Prototype v' + v + ' is ready', action: { label: 'Open in a new tab', onClick: function () { window.open(ctx.nav.href('prototype', { sys: ctx.sys.id, v: v }), '_blank', 'noopener'); } } });
      if (ctx.view === 'prototype') ctx.nav.setView('prototype', { v: v });
    }
  });
  AIAE.bus.on('job-group', function (e) {
    var ctx = AIAE.ctx();
    if (!e || e.status !== 'done' || !ctx.sys || ctx.sys.id !== e.sysId || e.group !== JOBS.join('+')) return;
    ui().toast({ tone: 'success', title: 'Design drafts ready', text: 'Open the architecture first, then try the prototype.' });
  });
})();
