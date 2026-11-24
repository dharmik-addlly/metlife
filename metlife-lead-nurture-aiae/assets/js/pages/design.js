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
  var demoStates = {};
  function demoState(ctx) { return demoStates[ctx.sys.id] || (demoStates[ctx.sys.id] = {comments:[],reviewed:false,limits:null}); }
  function reviewComments(ctx) { return AIAE.preview ? demoState(ctx).comments : D(ctx).comments || []; }

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function C(ctx) {var base=AIAE.content(ctx.sys,'design'),v=AIAE.design.current(ctx.sys);return v?v.content:base;}
  function P(ctx) { return C(ctx).prototype || {}; }
  function D(ctx) { return (ctx.sys && ctx.sys.design) || {}; }
  function art(ctx, id) { return ctx.lifecycle.artifact(ctx.sys, id); }
  function job(ctx, k) { return ctx.jobs.get(ctx.sys, k); }
  function versions(ctx) {return AIAE.preview?((P(ctx).versions||[]).map(function(v){return Object.assign({},v,{reference:true});})):AIAE.design.versions(ctx.sys);}
  function latest(ctx) {var vs=versions(ctx);return vs.length?vs[vs.length-1].v:0;}
  function hasDesign(ctx) { return !!art(ctx, 'art-architecture') && versions(ctx).length > 0; }
  function gate(ctx) { return ctx.sys.gates.design; }
  function approved(ctx) { return AIAE.design.currentSignoff(ctx.sys); }
  function requirementsApproved(ctx) {return !!AIAE.preview || AIAE.design.inputReady(ctx.sys);}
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
  function artifactReviewed(ctx,id){return artifactApproved(ctx,id);}
  function artifactApproved(ctx,id) {return AIAE.design.currentReview(ctx.sys,id==='art-architecture'?'system':id==='art-ai-architecture'?'ai':'prototype',id.indexOf('art-prototype-v')===0?Number(id.split('art-prototype-v')[1]):undefined);}

  /* P16-05: Architecture approval gated on coverage === 1 */
  function coverageMet(ctx) {
    var milestones = ctx.sys && ctx.sys.milestones && ctx.sys.milestones.design;
    return milestones && milestones.coverage === 1;
  }
  function archApprovals(ctx) {
    var done = approved(ctx);
    var system = artifactApproved(ctx, 'art-architecture') || done;
    var ai = artifactApproved(ctx, 'art-ai-architecture') || done;
    var missing = [];
    if (!system) missing.push({ kind: 'system', label: 'System and infrastructure architecture' });
    if (!ai) missing.push({ kind: 'ai', label: 'AI architecture' });
    /* P16-05: Check coverage milestone */
    var coverage = coverageMet(ctx);
    return { system: system, ai: ai, both: system && ai, missing: missing, coverage: coverage };
  }
  function missingArchHref(ctx, kind) { return href(ctx, 'architecture', kind === 'ai' ? { kind: 'ai' } : null); }
  function reopenArtifact(ctx) {var result;commit(ctx,'Reopen Design review',function(sys){result=AIAE.design.reopen(sys,AIAE.design.options(sys));});if(!result.ok)ui().toast({tone:'warning',text:result.reason});return result.ok;}
  function reviewOutput(ctx,kind,el) {var result;var opts=el&&el.dataset.options?JSON.parse(el.dataset.options):AIAE.design.options(ctx.sys);commit(ctx,'Review '+kind,function(sys){result=AIAE.design.review(sys,kind,selV(ctx),opts);});ui().toast({tone:result.ok?'success':'warning',text:result.ok?'Local version review recorded. Complete Design separately in Prototype & review.':result.reason});ctx.rerender();return result.ok;}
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
    if (!ctx.sys || AIAE.preview) return false;
    var current = job(ctx, key);
    if (current && (current.status === 'running' || current.status === 'failed')) return true;
    return key === 'design.architecture' ? !art(ctx, 'art-architecture') : !versions(ctx).length;
  }

  function preparationView(ctx, key) {
    var current = job(ctx, key) || {};
    var architecture = key === 'design.architecture';
    var label = architecture ? 'Architecture' : 'Prototype V1';
    if (current.status === 'failed') {
      return h`<div class="p-design-page">${designNotice(ctx)}
        <div data-tour="design-inputs" hidden></div>
        <div data-tour="agent-cards" hidden></div>
        ${ui().banner({ tone: 'danger', title: label + ' generation stopped', body: (current.error || 'The run stopped before it finished.') + ' Nothing from the stopped run was applied.', actions: [{ label: 'Try again', variant: 'secondary', icon: 'refresh', action: 'design-retry', data: { job: current.key } }] })}
        <div class="p-design-gap"></div>
        ${agentCards(ctx, key)}
      </div>`;
    }
    var progress = typeof current.progress === 'number' ? current.progress : (current.steps && current.stepIndex ? Math.round((current.stepIndex / current.steps.length) * 100) : 25);
    var pct = Math.max(15, Math.min(95, Math.round(progress)));
    return h`<div class="p-design-page">${designNotice(ctx)}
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

  function startPreparation(){return false;}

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
  function architectureSummary(kind, ctx) {
    if (kind === 'infrastructure') {
      var infrastructure = [
        ['cloud', 'Application and API', 'Proposed hosting for ' + (C(ctx).region || 'the selected region') + '; sandbox, testing and pilot environments need their own approved setup.'],
        ['database', 'Data and documents', 'Proposed Azure SQL and document storage keep system records and uploaded evidence within the reviewed regional design.'],
        ['lock', 'Identity and secrets', 'Planned identity and secret handling use Microsoft Entra ID and Azure Key Vault. Confirm permitted access before connecting services.'],
        ['monitor', 'Monitoring', 'Review planned logs, metrics and traces in Azure Monitor, Application Insights and LangSmith, including permitted capture and retention.'],
        ['package', 'Build and deployment', 'The proposed delivery design uses JFrog Artifactory for approved packages and Terraform for repeatable reviewed infrastructure. Deployment requires separate approvals.'],
        ['shield', 'Network controls', 'Review planned private endpoints and controlled outbound connections for access to permitted services.']
      ];
      return h`<section class="p-design-arch-summary" data-arch-summary="infrastructure">
        <div class="p-design-arch-summary__intro"><span class="p-design-arch-summary__icon">${icon('cloud', { size: 18 })}</span><div><h3>Infrastructure architecture</h3><p>Where this system runs, how it is deployed, and how its operational data is protected.</p></div></div>
        <div class="p-design-arch-summary__rows">${infrastructure.map(function (x) { return h`<div class="p-design-arch-summary__row">${icon(x[0], { size: 16 })}<div><strong>${x[1]}</strong><span>${x[2]}</span></div></div>`; })}</div>
      </section>`;
    }
    if (kind === 'ai') {
      var aiRows = [
        ['sparkles', 'MetIQ LLM and LangGraph orchestration', 'Proposed MetIQ and LangGraph routes support drafting and review. Confirm the approved endpoint, model and permitted inputs before execution; supplied legacy scores remain unchanged.'],
        ['file-search', 'RAG retrieval with grounded evidence', 'The proposed retrieval route should use only approved system documents. Generated statements should retain links to their approved evidence.'],
        ['shield-check', 'Safety, PII redaction, and guardrails', 'Review input sanitisation, prompt-injection screening and PII masking before connecting the model route.'],
        ['users', 'Human-in-the-loop gate', 'Review the approved priority route and human handoff conditions. Supplied legacy scores are consumed unchanged; these notes do not train a model or recalculate scores.'],
        ['monitor', 'LangSmith observability', 'Proposed tracing covers prompts, tool calls, model outputs, latency and failures; confirm permitted capture and retention before execution.'],
        ['flask', 'Evaluation approach', 'Review AI steps against approved examples for grounded answers, permitted inputs, consent rules and repeatability. Define failure handling before release.']
      ];
      return h`<section class="p-design-arch-summary" data-arch-summary="ai">
        <div class="p-design-arch-summary__intro"><span class="p-design-arch-summary__icon">${icon('sparkles', { size: 18 })}</span><div><h3>AI architecture</h3><p>How MetIQ, LangGraph, and the RAG pipeline work together. All production rules for consent, scheduling, and handoff remain deterministic.</p></div></div>
        <div class="p-design-arch-summary__rows">${aiRows.map(function (x) { return h`<div class="p-design-arch-summary__row">${icon(x[0], { size: 16 })}<div><strong>${x[1]}</strong><span>${x[2]}</span></div></div>`; })}</div>
      </section>`;
    }
    var ai = [
      ['sparkles', 'MetIQ LLM and LangGraph', 'Proposed MetIQ and LangGraph routes support drafting and review. Confirm endpoint, model and input approvals before execution.'],
      ['file-search', 'Approved evidence only', 'The proposed retrieval route uses approved system documents and should retain source links with generated statements.'],
      ['shield-check', 'AI guardrails', 'Review input sanitisation, prompt-injection screening and PII redaction for the proposed model route.'],
      ['monitor', 'LangSmith traces', 'The tracing design covers prompts, tool calls, outputs, latency and failures; confirm permitted capture and retention.']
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
    var partData = c.parts[id] || {};
    var sec = function (t, body) { return h`<section class="p-design-insec"><h3 class="p-design-insec__t">${t}</h3>${body}</section>`; };
    var body = h`${sec('What it does', h`<p>${p.what}</p>`)}
      ${sec('Requirements it meets', h`<ul class="p-design-inlist">${(p.reqs || []).map(function (r) { return h`<li>${ui().reqChip(r, { title: title(r) })}<span>${title(r)}</span></li>`; })}</ul>`)}
      ${sec('Data it touches', h`<div class="p-design-chips">${(p.data || []).map(function (d) { return h`<span class="p-design-mono">${d}</span>`; })}</div>`)}
      ${sec('Controls', h`<ul class="p-design-inlist">${(p.controls || []).map(function (x) { return h`<li>${icon('shield-check', { size: 14 })}<span>${x}</span></li>`; })}</ul>`)}


      ${(partData.mappingSources && partData.mappingSources.length) ? sec('Mapping sources (from approved mapping)', h`<ul class="p-design-inlist">${partData.mappingSources.map(function (ms) { return h`<li>${icon('link', { size: 14 })}<span><strong>${ms.sourceField || '—'}</strong> → ${ms.targetField || '—'} ${ms.conversion ? '[' + ms.conversion + ']' : ''} ${ms.excluded ? ui().tag({ label: 'Excluded', tone: 'warning' }) : ''} ${ms.hold ? ui().tag({ label: 'Held: ' + ms.hold, tone: 'info' }) : ''}</span></li>`; })}</ul>`) : ''}
      ${(partData.flowConsumers && partData.flowConsumers.length) ? sec('Flow consumers (from approved flow)', h`<ul class="p-design-inlist">${partData.flowConsumers.map(function (fc) { return h`<li>${icon('arrow-right', { size: 14 })}<span>${fc.stageName || fc.stageId}</span></li>`; })}</ul>`) : ''}
      ${(partData.erEntities && partData.erEntities.length) ? sec('ER entities (from approved ER model)', h`<ul class="p-design-inlist">${partData.erEntities.map(function (e) { return h`<li>${icon('database', { size: 14 })}<span><strong>${e.name}</strong> ${e.columns ? '(' + e.columns.length + ' columns)' : ''} ${e.protection ? ui().tag({ label: 'Protected', tone: 'success' }) : ''}</span></li>`; })}</ul>`) : ''}
      ${(partData.protectionItems && partData.protectionItems.length) ? sec('Protection items (from approved ER model)', h`<ul class="p-design-inlist">${partData.protectionItems.map(function (pi) { return h`<li>${icon('shield-check', { size: 14 })}<span>${pi.name || pi.id}: ${pi.rule || '—'}</span></li>`; })}</ul>`) : ''}
      ${(partData.holds && partData.holds.length) ? sec('Holds (from approved mapping)', h`<ul class="p-design-inlist">${partData.holds.map(function (hold) { return h`<li>${icon('pause-circle', { size: 14 })}<span>${hold.sourceField}: ${hold.reason || 'No reason recorded'}</span></li>`; })}</ul>`) : ''}
      ${(p.questions || []).length ? sec('Open questions', h`<ul class="p-design-inlist">${p.questions.map(function (q) { return h`<li>${icon('help', { size: 14 })}<span>${q}</span></li>`; })}</ul>`) : ''}
      ${sec('Comments', h`${comments.length ? h`<ul class="p-design-comments">${comments.map(function (cm) { return h`<li>${ui().personChip(cm.author, null, { size: 20, inline: true })}<p>${cm.text}</p></li>`; })}</ul>` : h`<p class="p-design-muted">No comments yet.</p>`}
        <form class="p-design-addc" data-form="design-add-comment"><input type="hidden" name="node" value="${id}"><label class="sr-only" for="p-design-c-${id}">Add a comment</label><textarea class="c-textarea" id="p-design-c-${id}" name="text" rows="2" placeholder="What should change here?"></textarea>${ui().button({ label: 'Add comment', variant: 'secondary', size: 'sm', type: 'submit', icon: 'comment' })}</form>`)}`;
    return AIAE.widgets.diagram.inspector({ id: 'p-design-insp', title: p.title, subtitle: p.sub, body: body, closeAction: 'arch-close', tour: 'node-inspector' });
  }
  /* ================================================================ 04b AI limits */
  function aiLimitsPanel(ctx, locked) {
    var K = AIAE.accessKit, l = AIAE.preview && demoState(ctx).limits || K.limits(ctx.sys), cur = l.currency;
    var fmt = function (n) { return Number(n).toLocaleString('en-US'); };
    var field = function (name, label, value, hint, unit) {
      return h`<label class="p-limits__field"><span class="p-limits__label">${label}</span><span class="p-limits__input"><input class="c-input" type="number" min="0" step="1" name="${name}" value="${value}"${locked ? ' disabled' : ''}>${unit ? h`<em>${unit}</em>` : ''}</span><span class="u-subtle">${hint}</span></label>`;
    };
    return h`<section class="p-limits" data-tour="ai-limits" aria-labelledby="p-limits-h">
      <header class="p-limits__head"><div><h2 id="p-limits-h">AI limits</h2><p>Part of the AI architecture approval. Agents cannot run past these limits.</p></div>${ui().statusChip(AIAE.preview?{label:'AI choices · For review',tone:'info'}:artifactApproved(ctx,'art-ai-architecture')?{label:'Reviewed for this Design version',tone:'success',icon:'lock'}:{label:'Local choices · review required',tone:'neutral'})}</header>
      <form class="p-limits__form" data-form="design-ai-limits" novalidate>
        <div class="p-limits__grid">
          ${field('tokensPerDay', 'Tokens per day', l.tokensPerDay, 'Across all agents for this system.', 'tokens')}
          ${field('costCeilingPerDay', 'Cost ceiling per day', l.costCeilingPerDay, 'Model cost stops at this amount.', cur)}
          ${field('timeoutSec', 'Timeout per call', l.timeoutSec, 'A slower call is stopped.', 'seconds')}
          ${field('maxRetries', 'Retries per call', l.maxRetries, 'Then the failure policy applies.', 'retries')}
        </div>
        <label class="p-limits__field"><span>Route status</span><select class="c-select" name="connectionMode" ${locked?'disabled':''}>${['untested','mock','connected'].map(function(mode){return h`<option value="${mode}" ${l.connectionMode===mode?raw('selected'):''}>${mode}</option>`;})}</select></label>
        ${[['modelContractRef','Approved API/model contract or mock decision'],['consumerRef','Separate consumer reference'],['certificateRef','Certificate reference (no certificate contents)'],['credentialRef','Key Vault credential reference (no secret)'],['accessEvidenceRef','MetLife access approval reference']].map(function(pair){return h`<label class="p-limits__field"><span>${pair[1]}</span><input class="c-input" name="${pair[0]}" value="${l[pair[0]]||''}" ${locked?'disabled':''}></label>`;})}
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
      if (!AIAE.preview && !art(ctx, 'art-architecture')) return notReady(ctx, 'Architecture');
      var c = C(ctx), kind = archKind(ctx), tab = archTab(ctx);
      var curV = AIAE.design.current(ctx.sys) ? AIAE.design.current(ctx.sys).id : 1;
      var node = ctx.params.node && c.parts && c.parts[ctx.params.node] ? ctx.params.node : null;
      var g = gate(ctx);
      var isApproved = approved(ctx);
      var archId = kind === 'ai' ? 'art-ai-architecture' : 'art-architecture';
      var archLabel = kind === 'ai' ? 'AI architecture' : 'System and infrastructure architecture';
      var archReviewed = artifactReviewed(ctx, archId);
      var archApproved = artifactApproved(ctx, archId) || isApproved;
      var otherApproved = artifactApproved(ctx, kind === 'ai' ? 'art-architecture' : 'art-ai-architecture') || isApproved;
      var cr = (g.changeRequests || []).slice(-1)[0];
      var kindIcon = kind === 'infrastructure' ? 'cloud' : kind === 'ai' ? 'sparkles' : 'systems';
      var kindLabel = kind === 'infrastructure' ? 'Infrastructure' : kind === 'ai' ? 'AI' : 'System';
      var kindDesc = kind === 'infrastructure' ? 'Hosting, deployment, security and observability notes for MetLife review.' : kind === 'ai' ? 'MetIQ, LangGraph, RAG pipeline, and AI governance for AIAE-assisted delivery.' : 'Components, data flows, and security controls from lead capture to ' + (mk(ctx) === 'IN' ? 'sales' : 'advisor') + ' handoff.';
      return h`<div class="p-design-page">${designNotice(ctx)}
        <div data-tour="design-inputs" hidden></div>
        <div data-tour="agent-cards" hidden></div>
        ${g.status === 'changes-requested' && cr ? ui().banner({ tone: 'warning', title: 'Changes requested', body: cr.items.map(function (i) { return (i.targetLabel ? i.targetLabel + ': ' : '') + i.problem; }).join(' · ') }) : ''}
        ${archApproved ? h`<div class="u-pkg-approved-banner">${icon('check-circle', { size: 18 })}<div><strong>Component notes reviewed · Design version v${curV} locked</strong><p>The local notes are reviewed; MetLife owns enterprise architecture approval. ${otherApproved ? 'Prototype V' + curV + ' is reviewed and approved separately.' : 'The ' + (kind === 'ai' ? 'system and infrastructure' : 'AI') + ' architecture is still to approve.'}</p></div><a class="c-btn c-btn--primary c-btn--sm" href="${otherApproved ? href(ctx, 'prototype') : missingArchHref(ctx, kind === 'ai' ? 'system' : 'ai')}"><span>${otherApproved ? 'Open Prototype &amp; versions' : 'Open ' + (kind === 'ai' ? 'System' : 'AI') + ' architecture'}</span>${icon('arrow-right', { size: 13 })}</a></div>` : ''}

        <article class="p-context-package-doc p-design-doc p-design-arch-doc" aria-labelledby="p-design-arch-title">
          <header class="p-context-package-doc__cover" data-tour="design-page-intro">
            <div class="u-pkg-cover__left">
              <span class="p-context-package-doc__eyebrow">${icon(kindIcon, { size: 13 })} ${AIAE.preview?'Design v'+curV+' · '+kindLabel+' notes':'Design v'+curV+' · '+kindLabel+' notes'}</span>
              <h2 id="p-design-arch-title">${kindLabel} Architecture · ${ctx.sys.name}</h2>
              <p class="u-pkg-cover__sub">${kindDesc}</p>
            </div>
            <div class="u-pkg-cover__right">
              <dl class="u-pkg-stats">
                <div><dt>Version</dt><dd><span class="u-badge u-badge--neutral">${'v'+curV}</span></dd></div>
                <div><dt>Views</dt><dd>3</dd></div>
                <div><dt>Decisions</dt><dd>${(c.decisions || []).length}</dd></div>
                <div><dt>Region</dt><dd>${c.regionShort || 'Region to confirm'}</dd></div>
                <div><dt>Status</dt><dd><span class="u-badge ${isApproved ? 'u-badge--high' : archReviewed ? 'u-badge--high' : 'u-badge--medium'}">${isApproved ? 'Approved' : archReviewed ? 'Reviewed' : ('For review')}</span></dd></div>
              </dl>
            </div>
          </header>

          <nav class="p-design-arch-kind" aria-label="Architecture type" data-tour="arch-tabs">
            <div class="p-design-arch-kind__card${kind === 'system' ? ' is-active' : ''}">
              <button type="button" class="p-design-arch-kind__option${kind === 'system' ? ' is-active' : ''}" data-action="arch-kind-view" data-kind="system" aria-pressed="${kind === 'system' ? 'true' : 'false'}">
                ${icon('systems', { size: 18 })}<span class="p-design-arch-kind__body"><strong>System architecture</strong><small>Application flow, integrations, data, controls, and AI delivery</small></span>
              </button>
              <div class="p-design-arch-kind__actions">
                <button type="button" class="c-btn c-btn--secondary c-btn--xs p-design-arch-kind__rc" data-action="design-request-changes"  data-kind="system" title="Request changes in System architecture">
                  ${icon('chat', { size: 12 })}<span>Request changes</span>
                </button>
              </div>
            </div>

            <div class="p-design-arch-kind__card${kind === 'infrastructure' ? ' is-active' : ''}">
              <button type="button" class="p-design-arch-kind__option${kind === 'infrastructure' ? ' is-active' : ''}" data-action="arch-kind-view" data-kind="infrastructure" aria-pressed="${kind === 'infrastructure' ? 'true' : 'false'}">
                ${icon('cloud', { size: 18 })}<span class="p-design-arch-kind__body"><strong>Infrastructure architecture</strong><small>Azure services, hosting, deployment, security, and monitoring</small></span>
              </button>
              <div class="p-design-arch-kind__actions">
                <button type="button" class="c-btn c-btn--secondary c-btn--xs p-design-arch-kind__rc" data-action="design-request-changes"  data-kind="infrastructure" title="Request changes in Infrastructure architecture">
                  ${icon('chat', { size: 12 })}<span>Request changes</span>
                </button>
              </div>
            </div>

            <div class="p-design-arch-kind__card${kind === 'ai' ? ' is-active' : ''}">
              <button type="button" class="p-design-arch-kind__option${kind === 'ai' ? ' is-active' : ''}" data-action="arch-kind-view" data-kind="ai" aria-pressed="${kind === 'ai' ? 'true' : 'false'}">
                ${icon('sparkles', { size: 18 })}<span class="p-design-arch-kind__body"><strong>AI architecture</strong><small>MetIQ, LangGraph, RAG pipeline, safety, and observability</small></span>
              </button>
              <div class="p-design-arch-kind__actions">
                <button type="button" class="c-btn c-btn--secondary c-btn--xs p-design-arch-kind__rc" data-action="design-request-changes"  data-kind="ai" title="Request changes in AI architecture">
                  ${icon('chat', { size: 12 })}<span>Request changes</span>
                </button>
              </div>
            </div>
          </nav>

          <div class="p-design-artbar" data-tour="design-preparation">
            <div class="p-design-artbar__top">
              <p class="p-design-purpose">${icon('info', { size: 14 })}<span>${kind === 'infrastructure' ? 'Azure services, VNet private subnets, edge security perimeter, and enterprise observability.' : kind === 'ai' ? 'MetIQ LLM, LangGraph multi-agent orchestration, RAG retrieval, PII guardrails, and LangSmith tracing.' : 'Channel intake, deduplication, consent verification, journey routing, cadence scheduling, scoring rules, and advisor handoff.'}</span></p>
              <div class="p-design-artbar__tools">
                <span class="p-design-region">${icon('map', { size: 14 })}${c.region}</span>
                <button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="design-request-changes"  data-kind="${kind}">
                  ${icon('chat', { size: 13 })}<span>Request changes</span>
                </button>
                <button type="button" class="c-btn c-btn--secondary c-btn--sm" data-handled data-p-download aria-haspopup="menu">${icon('download')}<span class="c-btn__label">Download</span>${icon('chevron-down', { size: 14 })}</button>
                ${ui().button({ label: 'Full screen', icon: 'maximize', size: 'sm', action: 'arch-fullscreen' })}${ui().button({ label: 'Access request notes', icon: 'key', size: 'sm', action: 'design-access-open' })}
              </div>
            </div>
          </div>

          <div class="p-design-canvaswrap${node ? ' has-inspector' : ''}">
            <div class="p-design-canvas" data-tour="arch-canvas" data-p-canvas="${tab}"></div>
            ${node ? inspectorHtml(ctx, node) : ''}
          </div>
          ${architectureSummary(kind, ctx)}
          ${kind === 'ai' ? aiLimitsPanel(ctx, archApproved || approved(ctx)) : h`<section class="p-design-access-overview" data-tour="access-register"><span class="p-design-access-overview__icon">${icon('key',{size:21})}</span><div><h3>Access requirements</h3><p>Review the owner, permitted scope and request notes for supporting services.</p></div><div>${ui().button({label:'Access request notes',action:'design-access-open',variant:'secondary',size:'sm'})}${ui().button({label:'View access register',action:'design-register-view',variant:'tertiary',size:'sm'})}</div></section>`}

          ${AIAE.preview ? architectureReview(ctx) : h`<section class="p-design-architecture-review" aria-label="Architecture review scope"><header><p class="p-design-delivery-kicker">DESIGN REVIEW</p><h3>What the architecture review covers</h3><p>Review these notes for the current version before reviewing the prototype.</p></header><ul><li>System components, data flows and security controls</li><li>Infrastructure hosting, networking, secrets and observability</li><li>AI model choices, retrieval, guardrails and tracing</li><li>Access requirements and permitted AI limits</li></ul><p class="p-design-review-muted">A local review records the Design decision. MetLife retains enterprise architecture and access approvals.</p></section>
          <footer class="p-context-package-doc__review u-pkg-footer">
            <div><strong>${AIAE.preview?'Review Design v'+curV+' notes':archApproved?'Local notes reviewed':'Review Design v'+curV+' notes'}</strong><span>${AIAE.preview?'Review component notes and AI choices before reviewing the prototype.':'Review the current component notes and AI choices independently. MetLife retains enterprise architecture approval.'}</span></div>
            <div class="u-pkg-actions">
              ${!archApproved ? h`<button type="button" class="c-btn c-btn--secondary" data-action="design-request-changes"  data-kind="${kind}">${icon('chat', { size: 14 })}<span>Request changes</span></button>` : ''}
              ${!archApproved ?  h`<button type="button" class="c-btn c-btn--approve c-btn--lg" data-action="${kind === 'ai' ? 'design-approve-ai' : 'design-approve-arch'}" data-options="${JSON.stringify(AIAE.design.options(ctx.sys))}">${icon('check', { size: 16 })}<span>${kind === 'ai' ? 'Review AI choices' : 'Review component notes'}</span></button>` : h`<a class="c-btn c-btn--primary c-btn--lg" href="${otherApproved ? href(ctx, 'prototype') : missingArchHref(ctx, kind === 'ai' ? 'system' : 'ai')}"><span>${otherApproved ? 'Open Prototype &amp; versions' : 'Open ' + (kind === 'ai' ? 'System' : 'AI') + ' architecture'}</span>${icon('arrow-right', { size: 14 })}</a>`}
            </div>
          </footer>`}

        </article>
      </div>`;
    },
    mount: mountWithPreparation(function(ctx,el){mountArch(ctx,el);mountDesignSupport(ctx);}),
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
    if (!cv || !ctx.sys || (!AIAE.preview && !art(ctx, 'art-architecture'))) return;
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
  function sendRequest(ctx,text,targetScreen){return AIAE.design.requestPrototypeChange(ctx,text,targetScreen);}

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
  var supportMountKey = null;
  function designEditable(ctx) {
    return !AIAE.preview && !!AIAE.design.current(ctx.sys) && selV(ctx) === latest(ctx) && !approved(ctx) && AIAE.design.inputReady(ctx.sys);
  }
  function reviewRows(ctx) {
    if (!AIAE.preview) return AIAE.design.coverage(ctx.sys);
    var c=C(ctx);
    return (c.coverage||[]).map(function(row){var req=(c.requirements||[]).find(function(r){return r.id===row.req;});return {req:row.req,title:req?req.title:'',part:row.part,screen:row.screen,testIds:[],covered:false,reference:true};});
  }
  function architectureReview(ctx) {
    var reviewed=demoState(ctx).reviewed;
    return h`<section class="p-design-architecture-review p-design-architecture-confirm" id="architecture-review" data-tour="architecture-review" aria-labelledby="architecture-review-title"><header><p class="p-design-delivery-kicker">Design review · not a lifecycle gate</p><h3 id="architecture-review-title">${reviewed?'Architecture v1 reviewed':'Confirm the architecture review'}</h3><p>${reviewed?'This exact architecture version is marked as reviewed. Continue to Prototype & Versions. The G7 plan approval and G8 prototype approval remain separately required.':'The Solution Architect and Security Owner review the system, infrastructure and AI architecture. Marking it reviewed opens the prototype; it does not replace G7 or G8.'}</p>${ui().statusChip({label:reviewed?'Reviewed':'Review pending',tone:reviewed?'success':'warning'})}</header><div class="p-design-architecture-confirm__body"><strong>What the review covered</strong><ul>${['System architecture: components, data flows and security controls','Infrastructure architecture: hosting, networking, secrets and observability','AI architecture: MetIQ, LangGraph, RAG, guardrails and tracing','Access requirements and AI limits prepared for MetLife review'].map(function(line){return h`<li>${line}</li>`;})}</ul></div><footer class="p-design-architecture-confirm__foot"><p>${reviewed?'The review is recorded for this version. G7 still needs Business Owner and Technical Owner approval at Plan.':'Not right yet? Ask for changes and revise the architecture for review again.'}</p><div>${reviewed?ui().button({label:'Continue to Prototype & Versions',href:href(ctx,'prototype'),variant:'primary',iconRight:'arrow-right'}):h`${ui().button({label:'Request changes',action:'design-request-changes',variant:'secondary'})}${ui().button({label:'Mark architecture reviewed',action:'design-review-open',variant:'primary'})}`}</div></footer></section>`;
  }
  function reviewRail(ctx) {
    var v=AIAE.design.current(ctx.sys),reference=!!AIAE.preview,rows=reviewRows(ctx),holds=AIAE.design.reasons(ctx.sys),curV=selV(ctx);
    return h`<aside class="p-design-review-rail" data-tour="design-review-summary" id="p-design-review-summary" aria-label="Design review summary"><div class="p-design-review-rail__head"><span class="p-design-delivery-kicker">LOCAL DESIGN REVIEW</span><h3>From screens to sign-off</h3><p>Review the experience, check coverage, then sign the current Design version.</p></div><div class="p-design-review-checks">${[{kind:'system',label:'Review component notes',icon:'systems',href:href(ctx,'architecture')},{kind:'ai',label:'Review AI choices',icon:'sparkles',href:href(ctx,'architecture',{kind:'ai'})},{kind:'prototype',label:'Screen prototype',icon:'desktop',href:protoHref(ctx,curV)}].map(function(item){var done=!reference&&AIAE.design.currentReview(ctx.sys,item.kind);return h`<div class="p-design-review-check"><span class="p-design-review-check__icon ${done?'is-done':''}">${icon(done?'check-circle':item.icon,{size:18})}</span><div><a href="${item.href}" ${item.kind==='prototype'?raw('target="_blank" rel="noopener"'):''}>${item.label}</a><span>${reference?'Review required':done?'Reviewed for this version':'Review required'}</span></div>${item.kind!=='prototype'?h`<a class="p-design-review-check__open" href="${item.href}" aria-label="Open ${item.label}">${icon('arrow-right',{size:15})}</a>`:''}</div>`;})}</div><div class="p-design-review-rail__coverage"><span>${icon('list-check',{size:16})}Requirement coverage</span><strong>${reference?rows.length+' linked':rows.filter(function(r){return r.covered;}).length+' / '+rows.length+' linked'}</strong><a href="#p-design-review-workspace">Review coverage ${icon('arrow-down',{size:13})}</a></div><div class="p-design-review-rail__actions">${reference?h`<p>Review the screens and requirement coverage before signing this version.</p>`:ui().button({label:AIAE.design.currentReview(ctx.sys,'prototype')?'Prototype reviewed':'Review Prototype v'+curV,action:'design-approve-stage',data:{options:JSON.stringify(AIAE.design.options(ctx.sys))},icon:'check',variant:'secondary',disabled:!designEditable(ctx)||holds.length>0||AIAE.design.currentReview(ctx.sys,'prototype'),disabledReason:holds[0]||'Review the current editable prototype.'})}<a href="#p-design-final-review">Go to Design sign-off ${icon('arrow-down',{size:13})}</a></div></aside>`;
  }
  function integratedReview(ctx) {
    var curV=selV(ctx);
    var rows=reviewRows(ctx),c=C(ctx),v=AIAE.design.current(ctx.sys),reference=!!AIAE.preview,signed=approved(ctx),comments=reviewComments(ctx),open=comments.filter(function(cm){return !cm.resolved;}).length,holds=AIAE.design.reasons(ctx.sys),allReviewed=['system','ai','prototype'].every(function(k){return AIAE.design.currentReview(ctx.sys,k);}),names=[].concat(ctx.sys.approvers.designReviewers||[]).map(function(id){var p=AIAE.person(id);return p?p.name:id;}).filter(Boolean),mine=[].concat(ctx.sys.approvers.designReviewers||[]).indexOf(ctx.session.userId)>=0;
    return h`<div class="p-design-review-workspace"><div class="p-design-coverage-grid" id="p-design-review-workspace"><section class="p-design-coverage-panel" data-tour="coverage-matrix"><header class="p-design-integrated-section-head"><div><span class="p-design-delivery-kicker">CONNECT THE EXPERIENCE</span><h3>Requirement coverage</h3><p>${reference?'Links between requirements, component notes and prototype screens.':'Each current requirement needs a reviewed component, screen and linked approved case.'}</p></div><span class="p-design-review-state">${reference?rows.length+' linked':rows.filter(function(r){return r.covered;}).length+' of '+rows.length+' linked'}</span></header><div class="p-design-coverage-list">${rows.map(function(r){var part=c.parts[r.part],screen=(P(ctx).screens||[]).find(function(item){return item.key===r.screen;});return h`<article class="p-design-coverage-row"><div><a href="${ctx.nav.href('requirements',{sys:ctx.sys.id,view:'review',req:r.req})}">${r.req}</a><p>${r.title||'Requirement'}</p>${!reference?h`<details><summary>View linked design details</summary><dl><div><dt>Component</dt><dd>${part?part.title:'Choose a component'}</dd></div><div><dt>Screen</dt><dd>${screen?screen.label:r.screen||'Choose a screen'}</dd></div><div><dt>Linked cases</dt><dd>${r.testIds.length?r.testIds.join(', '):'Link a case'}</dd></div></dl>${ui().button({label:designEditable(ctx)?'Review link':'View link',action:'design-coverage-open',data:{req:r.req},variant:'tertiary',size:'sm'})}</details>`:''}</div><span class="p-design-review-state ${reference||r.covered?'is-reviewed':'is-needed'}">${reference||r.covered?'Linked':'Needs review'}</span></article>`;})}</div>${!rows.length?h`<div class="p-design-review-empty">${icon('list-check',{size:22})}<div><strong>Coverage starts with your approved inputs</strong><p>Prepare Design after Requirements, Cases and Data review to link the current requirements.</p></div></div>`:''}</section>${reviewRail(ctx)}</div>
      <section class="p-design-comments-panel" data-tour="prototype-chat">
        <header class="p-design-integrated-section-head"><div><span class="p-design-delivery-kicker">REVIEW FEEDBACK</span><h3>Comments &amp; resolutions</h3></div><span class="p-design-review-state ${open?'is-needed':''}">${open?open+' open':comments.length?'All resolved':'No open comments'}</span></header>
        ${!comments.length?h`<p class="p-design-comment-empty">No feedback to resolve. Add a comment about a screen or component before signing off.</p>`:h`<div class="p-design-review-comments">${comments.map(function(cm){var target=(P(ctx).screens||[]).find(function(screen){return screen.key===cm.target||screen.key===cm.node;});return h`<article><div><strong>${target?target.label:cm.target||cm.node||'Design feedback'}</strong><span class="p-design-review-state ${cm.resolved?'is-reviewed':'is-needed'}">${cm.resolved?'Resolved':'Open'}</span></div><p>${cm.text}</p>${cm.resolved?h`<span class="p-design-review-muted">${cm.resolution||'Resolved by the reviewer'}</span>`:(reference||mine)&&!signed?ui().button({label:'Resolve comment',action:'review-resolve',data:{id:cm.id},variant:'secondary',size:'sm'}):''}</article>`;})}</div>`}
        ${(reference||v)&&!signed?h`<form class="p-design-integrated-comment-form" data-form="design-add-comment"><label class="p-design-comment-context">Screen<select class="c-select" name="node">${(P(ctx).screens||[]).map(function(screen){return h`<option value="${screen.key}">${screen.label}</option>`;})}</select></label><input type="hidden" name="targetType" value="prototype"><label class="p-design-comment-input">Review comment<textarea class="c-textarea" name="text" rows="3" placeholder="Describe what needs to change or be confirmed." required></textarea></label>${ui().button({label:'Add comment',type:'submit',variant:'secondary',icon:'comment',disabled:!reference&&!designEditable(ctx)})}</form>`:''}
      </section>
      <div class="p-design-signoff-wrap">
      ${reference ? ui().signoffGate(ctx, {id:'p-design-final-review',tour:'design-gate',code:'G8 · prototype',title:'Approve the prototype',approvedTitle:'Prototype approved',version:curV,
        intro:'The Business Owner and Technical Owner approve the exact prototype version, requirement coverage and comments together.',
        covers:[(P(ctx).screens||[]).length+' connected prototype screens','Customer, advisor and manager journeys','Requirement and screen coverage','Review comments and open decisions'],
        checks:[{met:(P(ctx).screens||[]).length>0,label:'Prototype screens are available for review'},{met:true,label:'Requirement coverage is prepared'},{met:open===0,label:'No blocking prototype decisions remain'}],
        signers:[{id:'business-owner',role:'Business Owner',personId:ctx.sys.approvers.businessOwner,note:'Confirms the approved experience and outcomes'},{id:'technical-owner',role:'Technical Owner',personId:ctx.sys.approvers.techLead,note:'Confirms the screens can be built as approved'}],
        requestHint:'Request changes if the screens, coverage or comments need revision.',continueHref:ctx.nav.stageHref(ctx.sys,'plan'),continueLabel:'Continue to Plan'
      }) : h`<section class="p-design-final-review" id="p-design-final-review" data-tour="design-gate"><div class="p-design-final-review__icon">${icon(reference?'clipboard-check':signed?'check-circle':'pen',{size:25})}</div><div class="p-design-final-review__copy"><span class="p-design-delivery-kicker">${reference?'HOW REVIEW WORKS':'EXACT-VERSION SIGN-OFF'}</span><h3>${reference?'One clear Design decision':signed?'Design version '+v.id+' signed off':'Complete Design review'}</h3><p>${reference?'The named Design Reviewer checks component notes, AI choices, coverage and the screen prototype before signing the local version.':v?'Design v'+v.id+' · Prototype v'+latest(ctx)+' · '+(names.join(', ')||'Assign a Design Reviewer'):'Prepare the current Design inputs before requesting sign-off.'}</p>${!reference&&v?h`<div class="p-design-final-basis"><span>Requirements v${v.inputBasis.requirementsVersion}</span><span>Cases v${v.inputBasis.testCasesVersion}</span><span>Mapping / Flow / ER v${v.inputBasis.mappingVersion} / v${v.inputBasis.flowVersion} / v${v.inputBasis.erVersion}</span></div>`:''}${!reference&&!signed&&holds.length?h`<p class="p-design-final-review__hold">${holds[0]}</p>`:''}</div><div class="p-design-final-review__actions">${reference?h`<a class="c-btn c-btn--secondary" href="${href(ctx,'architecture')}">Explore component notes ${icon('arrow-right',{size:15})}</a>`:signed?ui().button({label:'Continue to Build Plan',action:'design-continue-plan',variant:'primary',iconRight:'arrow-right'}):ui().button({label:'Complete Design',action:'design-gate-approve',data:{options:JSON.stringify(AIAE.design.options(ctx.sys))},variant:'primary',icon:'check',disabled:holds.length>0||!allReviewed||!mine,disabledReason:holds[0]||(!mine?'Only the configured Design Reviewer may sign.':'Review each current output first.')})}</div></section>`}
      </div>
    </div>`;
  }
  function coverageEditor(ctx,req) {
    var row=AIAE.design.coverage(ctx.sys).find(function(r){return r.req===req;});if(!row||AIAE.preview)return;
    var c=C(ctx),editable=designEditable(ctx),opts=AIAE.design.options(ctx.sys),options=function(list,value){return list.map(function(x){return h`<option value="${x.id}" ${x.id===value?raw('selected'):''}>${x.title||x.id}</option>`;});};
    ui().sheet.open({title:(editable?'Review coverage · ':'Coverage · ')+row.req,description:row.title,size:'md',className:'p-design-coverage-sheet',body:h`<div class="p-design-coverage-editor"><input type="hidden" name="req" value="${row.req}"><label>Component note<select class="c-select" name="part" ${!editable?'disabled':''}><option value="">Choose a component</option>${options(Object.keys(c.parts).map(function(id){return {id:id,title:c.parts[id].title};}),row.part)}</select></label><label>Prototype screen<select class="c-select" name="screen" ${!editable?'disabled':''}><option value="">Choose a screen</option>${options((P(ctx).screens||[]).map(function(s){return {id:s.key,title:s.label};}),row.screen)}</select></label><label>Approved linked case<select class="c-select" name="testId" ${!editable?'disabled':''}><option value="">Choose a linked case</option>${options(row.availableTests.map(function(id){return {id:id};}),row.testIds[0])}</select></label><label>Coverage reason<textarea class="c-textarea" name="reason" rows="3" ${!editable?'disabled':''}>${row.reason}</textarea></label>${!editable?h`<p class="p-design-review-muted">Open a new review draft to change this version’s coverage.</p>`:''}</div>`,primary:editable?{label:'Save coverage decision'}:null,secondary:'Close',onOpen:function(dialog){var form=dialog.querySelector('.c-overlay__form');form.dataset.form='design-coverage';form.dataset.options=JSON.stringify(opts);},onPrimary:function(data,dialog){return AIAE.registry.pages.design.forms['design-coverage'](ctx,dialog.querySelector('.c-overlay__form'),data);}});
  }
  function historyView(ctx) {
    var d=D(ctx),store=d.contracts,v=AIAE.design.current(ctx.sys),lineage=v&&v.content.lineage;
    ui().sheet.open({title:'Design history & input lineage',description:AIAE.preview?'Design versions, reviews and input history.':'Design versions, human reviews and the Data contracts used by this Design.',size:'lg',className:'p-design-history-sheet',body:h`<div class="p-design-history-content">${store?h`<h3>Design versions</h3>${store.versions.map(function(item){return h`<section><h4>Design v${item.id}</h4><p>Requirements v${item.inputBasis.requirementsVersion} · Cases v${item.inputBasis.testCasesVersion} · Mapping v${item.inputBasis.mappingVersion} · Flow v${item.inputBasis.flowVersion} · ER v${item.inputBasis.erVersion}</p><p>${new Date(item.at).toISOString()}</p>${ui().button({label:'View preserved input snapshot',action:'design-snapshot-view',data:{id:item.id},variant:'tertiary',size:'sm'})}<ul>${Object.keys(item.coverage).map(function(req){var r=item.coverage[req];return h`<li><strong>${req}</strong> → ${r.part} → ${r.screen} · ${r.testIds.join(', ')}<p>${r.reason}</p></li>`;})}</ul></section>`;})}<h3>Recorded reviews</h3><ul>${store.reviews.map(function(r){return h`<li>${r.kind==='system'?'Component notes':r.kind==='ai'?'AI choices':'Prototype'} · Design v${r.designVersion}${r.prototypeVersion?' · Prototype v'+r.prototypeVersion:''} · ${nameOf(r.by)} · ${new Date(r.at).toISOString()}</li>`;})}</ul>`:h`<div class="p-design-review-empty">${icon('history',{size:22})}<p>No earlier Design versions.</p></div>`}${lineage?h`<h3>Approved Data lineage</h3><section><h4>Mapping v${lineage.mapping.id}</h4><ul>${lineage.mapping.maps.map(function(m){return h`<li>${m.id}: ${m.from} → ${m.to}</li>`;})}${Object.keys(lineage.mapping.exclusions||{}).map(function(ref){return h`<li>Excluded: ${ref}</li>`;})}${Object.keys(lineage.mapping.rules||{}).map(function(ref){return h`<li>No-output hold: ${ref}</li>`;})}</ul></section><section><h4>Flow v${lineage.flow.id}</h4><ul>${lineage.flow.stages.map(function(s){return h`<li>${s.id} · ${s.title} · ${s.mode} · dependencies: ${(s.dependsOn||[]).join(', ')||'none'}</li>`;})}</ul></section><section><h4>ER v${lineage.er.id}</h4><ul>${Object.keys(lineage.er.fields||{}).map(function(ref){return h`<li>${ref} · ${lineage.er.fields[ref].mode||'reviewed contract'}</li>`;})}${Object.keys(lineage.er.protection||{}).map(function(id){return h`<li>${id} · local protection contract; execution untested</li>`;})}</ul></section>`:''}</div>`,secondary:'Close'});
  }
  function openAccessDrawer(ctx,automatic) {
    var existing=document.getElementById('p-design-support-drawer');if(existing)existing.remove();
    var drawer=document.createElement('aside');drawer.id='p-design-support-drawer';drawer.className='p-design-support-drawer';drawer.setAttribute('aria-label','Supporting access request notes');drawer.dataset.automatic=automatic?'true':'false';
    drawer.innerHTML=String(h`<header class="p-design-support-drawer__head"><div><h2>Access request notes</h2><p>Supporting notes for MetLife IT.</p></div>${ui().button({label:'Close access notes',action:'design-access-close',variant:'tertiary',icon:'x',size:'sm'})}</header><div class="p-design-support-drawer__body">${accessRequestsRender(ctx)}</div>`);document.body.appendChild(drawer);
  }
  function mountDesignSupport(ctx) {
    var support=ctx.params.support==='access'||ctx.params.view==='it-requests',review=ctx.params.section==='review'||ctx.params.view==='review'||ctx.params.view==='governance';
    var key=ctx.sys.id+'|'+(ctx.params.tourId||'')+'|'+(support?'access':review?'review':'');if(key===supportMountKey)return;supportMountKey=key;
    if(support)openAccessDrawer(ctx,true);else {var drawer=document.getElementById('p-design-support-drawer');if(drawer&&drawer.dataset.automatic==='true')drawer.remove();} if(review&&!ctx.params.tourId)setTimeout(function(){var el=document.getElementById('p-design-review-workspace');if(el)el.scrollIntoView({block:'start'});},0);
  }

  var protoView = {
    layout: 'dashboard',
    title: function () { return 'Prototype & review'; },
    subtitle: function () { return 'Review the screens, connect requirements and sign the current Design version.'; },
    status: function (ctx) { var proto = artifactApproved(ctx, 'art-prototype-v' + selV(ctx)) || approved(ctx); return proto ? 'done' : archApprovals(ctx).both ? 'current' : 'available'; },
    render: function (ctx) {
      var s = simView(ctx); if (s) return s;
      if (!requirementsApproved(ctx)) return ui().banner({ tone: 'warning', title: 'Awaiting MetLife requirements approval', body: 'AIAE creates the click-through prototype only after the MetLife Business Owner and Technical Lead approve the final requirements and the test cases are accepted. Continue the requirements review first.' });
      if (preparationPending(ctx, 'design.prototype')) return preparationView(ctx, 'design.prototype');
      if (!versions(ctx).length) return notReady(ctx, 'Prototype');
      var curV = selV(ctx);
      var g = gate(ctx);
      var isApproved = approved(ctx);
      var archApproved = artifactApproved(ctx, 'art-architecture') || isApproved;
      var protoApproved = artifactApproved(ctx, 'art-prototype-v' + curV) || isApproved;
      var archState = archApprovals(ctx);
      var missing = archState.missing;
      var rawScreens = P(ctx).screens || [];
      var vers = versions(ctx);
      var ap = D(ctx).approvedVersion;

      /* P16-04: Show input basis for each version */
      var versionBasis = function (v) {
        var ver = version(ctx, v);
        if (!ver || !ver.inputBasis) return null;
        var b = ver.inputBasis;
        return h`<div class="p-design-basis"><div class="p-design-basis__t">Input basis:</div><div class="p-design-basis__chips">
          ${b.requirementsVersion ? h`<span class="p-design-chip">${icon('clipboard-check', { size: 12 })}Req v${b.requirementsVersion}</span>` : ''}
          ${b.testCasesVersion ? h`<span class="p-design-chip">${icon('clipboard', { size: 12 })}TC v${b.testCasesVersion}</span>` : ''}
          ${b.mappingVersion ? h`<span class="p-design-chip">${icon('link', { size: 12 })}Map v${b.mappingVersion}</span>` : ''}
          ${b.flowVersion ? h`<span class="p-design-chip">${icon('workflow', { size: 12 })}Flow v${b.flowVersion}</span>` : ''}
          ${b.erVersion ? h`<span class="p-design-chip">${icon('database', { size: 12 })}ER v${b.erVersion}</span>` : ''}
          ${ver.designVersion ? h`<span class="p-design-chip">${icon('systems', { size: 12 })}Prepared in Design v${ver.designVersion}</span>` : ''}
        </div></div>`;
      };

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

      return h`<div class="p-design-page p-design-integrated">
        <article class="p-context-package-doc p-design-doc p-design-proto-clean" aria-label="Prototype screens and review">
          <header class="p-proto-showcase__head">
            <div class="p-proto-showcase__head-left" data-tour="design-page-intro">
              <div class="p-proto-showcase__title-row">
                <h2 class="p-proto-showcase__title">Prototype v${curV} screens</h2>
                <span class="u-badge ${protoApproved ? 'u-badge--high' : 'u-badge--medium'}">${AIAE.preview?'AI Draft':protoApproved ? 'Reviewed' : 'Local draft'}</span>
              </div>
              <p class="p-proto-showcase__sub">Preview every customer, advisor and manager screen. Request changes or approve the complete version below.</p>
            </div>
            <div class="p-proto-showcase__head-right">
              <a class="c-btn c-btn--secondary" href="${protoHref(ctx, curV)}" target="_blank" rel="noopener" data-tour="open-prototype">
                ${icon('external', { size: 14 })}<span>Open full prototype</span>
              </a>
            </div>
          </header>

          <div class="p-proto-version-tools" data-tour="design-inputs"><div class="p-proto-version-tools__versions">              <div class="p-proto-showcase__versions">
                <span class="p-proto-showcase__vlabel">Version:</span>
                ${vers.map(function (x) {
                  return h`<button type="button" class="c-btn c-btn--sm ${x.v === curV ? 'c-btn--primary' : 'c-btn--secondary'}" data-action="proto-select" data-v="${x.v}"><span>v${x.v}</span>${x.v === ap ? icon('check', { size: 12 }) : ''}</button>`;
                })}
              </div>
              ${curV>1?ui().button({label:'Compare with v'+(curV-1),action:'proto-compare',data:{v:curV},variant:'secondary',size:'sm'}):''}
${versionBasis(curV)}</div><div class="p-proto-version-tools__actions">${!AIAE.preview?ui().button({label:AIAE.design.current(ctx.sys)?'Refresh inputs':'Prepare Design',action:'design-start',variant:'tertiary',size:'sm',disabled:!AIAE.design.inputReady(ctx.sys)}):''}${!AIAE.preview&&AIAE.design.current(ctx.sys)?ui().button({label:'New review draft',action:'design-reopen',variant:'tertiary',size:'sm'}):''}<span data-tour="design-history-control">${ui().button({label:'History & inputs',action:'design-history-view',icon:'history',variant:'tertiary',size:'sm'})}</span>${ui().button({label:'Access notes',action:'design-access-open',icon:'key',variant:'tertiary',size:'sm'})}</div></div>
          <section class="p-proto-gallery" data-tour="prototype-versions" aria-label="Prototype screen gallery">
          <div class="p-proto-toolbar">
            <div class="p-proto-filters" role="group" aria-label="Filter prototype screens">
              <button type="button" class="p-proto-filter-btn ${curFilter === 'all' ? 'is-active' : ''}" data-action="proto-filter" data-filter="all" aria-pressed="${String(curFilter === 'all')}">
                <span>All screens</span>
                <span class="p-proto-filter-count">${screens.length}</span>
              </button>
              <button type="button" class="p-proto-filter-btn ${curFilter === 'customer' ? 'is-active' : ''}" data-action="proto-filter" data-filter="customer" aria-pressed="${String(curFilter === 'customer')}">
                <span>Customer</span>
                <span class="p-proto-filter-count">${groupCount('customer')}</span>
              </button>
              <button type="button" class="p-proto-filter-btn ${curFilter === 'advisor' ? 'is-active' : ''}" data-action="proto-filter" data-filter="advisor" aria-pressed="${String(curFilter === 'advisor')}">
                <span>Advisor</span>
                <span class="p-proto-filter-count">${groupCount('advisor')}</span>
              </button>
              <button type="button" class="p-proto-filter-btn ${curFilter === 'manager' ? 'is-active' : ''}" data-action="proto-filter" data-filter="manager" aria-pressed="${String(curFilter === 'manager')}">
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
                    <button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="design-request-changes" data-screen="${s.key}" ${!AIAE.preview&&!designEditable(ctx)?raw('disabled'):raw('')}>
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

          </section>
          <footer class="p-proto-review-footer"><div><strong>Review Prototype v${curV}</strong><p>Preview the screens above. Request changes or approve the complete prototype version.</p></div><a class="c-btn c-btn--secondary" href="#p-design-final-review">Go to sign-off ${icon('arrow-right',{size:16})}</a></footer>
          ${integratedReview(ctx)}
        </article>
      </div>`;
    },
    mount: mountWithPreparation(mountDesignSupport)
  };

  /* ================================================================ page */
  function nameOf(id){return id?AIAE.model.personName(id):'someone';}
  function me(ctx){return ctx.user?ctx.user.id:ctx.session.userId;}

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
      body = h`<section class="p-preview__card" data-tour="preview-build"><header class="p-gov__head"><div><h2>Prepare the prototype container</h2><p>AIAE uses approved development capacity, sample data and no live customer data or system calls.</p></div>${ui().statusChip({ label: blockers.length ? 'Waiting' : 'Ready to build', tone: blockers.length ? 'warning' : 'info' })}</header>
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
      lockedReason: 'The preview is built after the current Build plan is approved.',
      primaryLabel: 'Accept the deployed prototype', sendLabel: 'Send the deployed preview for acceptance', secondaryLabel: 'Request a UI fix',
      readiness: [
        { label: 'Current Build plan approved', ok: (ctx.sys.gates.plan.status === 'approved') },
        { label: 'MetLife-approved preview access recorded', ok: K.previewGrants(ctx.sys).ok },
        { label: 'Preview built, scanned and deployed to approved dev capacity', ok: !!p },
        { label: 'ARB conditions acknowledged', ok: K.openConditions(ctx.sys).length === 0 }
      ],
      chips: ['Show the consent wording larger on the sign-up form', 'Sort the advisor queue by priority score', 'Fix the Hindi greeting on the preferences screen'],
      approveConfirm: { body: 'Accepting locks this preview version. Feedback stays recorded against the versions it was given on.', startsNext: ['Coding can start once engineering tool access is approved.'] }
    });
    return h`<div class="p-gov"><div data-tour="preview-page-intro">${intro}</div>${body}${bar}</div>`;
  }
  var previewView = {
    layout: 'dashboard',
    title: function () { return 'Deployed preview'; },
    subtitle: function (ctx) {
      if (previewAccepted(ctx)) return 'The deployed preview is accepted. Coding can start once engineering tool access is approved.';
      return 'A container preview of the approved prototype, accepted by the Business Owner before any code is written (06b · 06c).';
    },
    status: function (ctx) { return previewAccepted(ctx) ? 'done' : ctx.sys.gates.plan && ctx.sys.gates.plan.status === 'approved' ? 'current' : 'available'; },
    locked: function (ctx) {
      if (ctx.sim) return null;
      var g = ctx.sys.gates;
      return g.plan && g.plan.status === 'approved' ? null : 'The deployed preview is built after the current Build plan is approved.';
    },
    render: previewRender,
    mount: function (ctx) {
      if (AIAE.preview || ctx.sim) return;
      var K = AIAE.accessKit;
      if (K.preview(ctx.sys) || K.previewBlockers(ctx.sys).length) return;
      if (job(ctx, 'design.previewbuild').status === 'idle' && job(ctx, 'design.previewrebuild').status === 'idle') ctx.jobs.start(ctx.sys.id, 'design.previewbuild');
    }
  };


  function designNotice(ctx) {var v=AIAE.design.current(ctx.sys);return h`<div class="p-design-support-bar" data-tour="design-inputs"><span class="p-design-support-bar__text">${icon(AIAE.preview?'eye':'file-text',{size:16})}${AIAE.preview?'Design v1 · component notes':v?'Design v'+v.id+' · local review':'Prepare component notes from your approved inputs.'}</span><div class="p-design-support-bar__actions">${!AIAE.preview?ui().button({label:v?'Refresh inputs':'Prepare Design',action:'design-start',variant:'secondary',size:'sm',disabled:!AIAE.design.inputReady(ctx.sys)}):''}${!AIAE.preview&&v?ui().button({label:'New review draft',action:'design-reopen',variant:'tertiary',size:'sm'}):''}${ui().button({label:'Access request notes',action:'design-access-open',variant:'secondary',size:'sm',icon:'key'})}<a class="c-btn c-btn--tertiary c-btn--sm" href="${href(ctx,'prototype')}">Review prototype ${icon('arrow-right',{size:14})}</a></div></div>`;}
  var accessSelection = {};
  function handoffContext(ctx) {
    var v = AIAE.design.current(ctx.sys);
    return AIAE.preview ? 'Design version 1' : v ? 'Design version ' + v.id : 'Design preparation';
  }
  function accessRequests(ctx) {
    var short = {
      source: ['folder', 'Source & repository', 'Approved source baseline and working branch.'],
      tools: ['code', 'Engineering tools', 'Build, quality checks and dependency access.'],
      dev: ['cloud', 'Development environment', 'Runtime, registry and private network.'],
      reviewers: ['users', 'Reviewer access', 'Named reviewers for the application preview.'],
      integration: ['link', 'System integrations', 'Approved APIs and separate model access.'],
      security: ['shield-check', 'Runtime security', 'Identity, certificates and security controls.']
    };
    return AIAE.accessKit.manualRequests(ctx.sys).map(function (request, i) {
      var meta = short[request.id] || [i === 4 ? 'link' : 'shield-check', i === 4 ? 'System integrations' : 'Runtime security', i === 4 ? 'Approved APIs and separate model access.' : 'Identity, certificates and security controls.'];
      return Object.assign({}, request, { number: String(i + 1).padStart(2, '0'), icon: meta[0], shortTitle: meta[1], description: meta[2], title: request.title.replace(/India/g, mk(ctx) === 'JP' ? 'Japan' : 'India'), content: request.content.replace(/India/g, mk(ctx) === 'JP' ? 'Japan' : 'India') });
    });
  }
  function accessRequestsRender(ctx) {
    var requests = accessRequests(ctx);
    var selected = requests.find(function (r) { return r.id === accessSelection[ctx.sys.id]; }) || requests[0];
    if (!selected) return ui().emptyState({ title: 'Access notes are not available', body: 'Confirm the required access routes with MetLife IT before dependent work begins.', boxed: true });
    return h`<div class="p-design-access">
      <header class="p-design-delivery-head">
        <div class="p-design-delivery-head__copy"><span class="p-design-delivery-eyebrow">${icon('key', {size:14})} DESIGN / ACCESS PREPARATION</span><h2>Prepare access requests</h2><p>Give MetLife IT the right scope, owner and request text for each delivery need.</p></div>
        <span class="p-design-delivery-context">${icon(AIAE.preview ? 'eye' : 'file-text', {size:14})}${handoffContext(ctx)}</span>
      </header>
      <div class="p-design-access-workspace" data-tour="it-requests">
        <section class="p-design-access-catalog" aria-labelledby="p-access-catalog-title">
          <div class="p-design-delivery-section-title"><div><span class="p-design-delivery-kicker">REQUEST LIBRARY</span><h3 id="p-access-catalog-title">Choose an access need</h3></div><span class="p-design-delivery-count">${requests.length}</span></div>
          <div class="p-design-access-options" aria-label="Access requests">${requests.map(function (r) { return h`<button class="p-design-access-option ${r.id === selected.id ? 'is-selected' : ''}" type="button" data-action="design-access-select" data-id="${r.id}" aria-pressed="${r.id === selected.id}" aria-controls="p-access-request-detail"><span class="p-design-access-option__icon">${icon(r.icon, {size:19})}</span><span class="p-design-access-option__text"><strong>${r.shortTitle}</strong><span>${r.description}</span></span><span class="p-design-access-option__end">${r.number}${icon('chevron-right',{size:14})}</span></button>`; })}</div>
          <div class="p-design-access-catalog__note">${icon('info',{size:15})}<span>Select a request to review its scope and prepared text.</span></div>
        </section>
        <section class="p-design-access-detail" id="p-access-request-detail" data-tour="it-ticket-content" data-request="${selected.id}" aria-labelledby="p-access-request-title">
          <header class="p-design-access-detail__head"><div><span class="p-design-delivery-kicker">REQUEST ${selected.number} / ${String(requests.length).padStart(2,'0')}</span><h3 id="p-access-request-title">${selected.title}</h3></div><span class="p-design-access-detail__mark">${icon(selected.icon,{size:24})}</span></header>
          <dl class="p-design-access-metadata"><div><dt>Request owner</dt><dd>${selected.owner}</dd></div><div><dt>Support route</dt><dd>${selected.route}</dd></div><div class="p-design-access-metadata__wide"><dt>Needed before</dt><dd>${selected.needed}</dd></div></dl>
          <div class="p-design-access-editor"><div class="p-design-access-editor__label"><label for="p-access-prepared-text">Prepared request text</label><span>Ready to copy</span></div><textarea id="p-access-prepared-text" class="p-design-access-text" readonly rows="7">${selected.content}</textarea><div class="p-design-access-editor__foot"><span>${icon('file-text',{size:14})}Review the scope before submission.</span>${ui().button({label:'Copy request text',icon:'copy',action:'design-it-copy',variant:'primary',size:'sm'})}</div></div>
          <div class="p-design-access-ownership" data-tour="it-approval">${icon('hand-off',{size:18})}<div><strong>MetLife IT submits and confirms access</strong><p>Use MetLife’s support process. Keep the approval reference with the linked work.</p></div></div>
        </section>
      </div>
      <div class="p-design-delivery-footer"><span>${icon('shield-check',{size:15})}Access is granted through MetLife’s process.</span><a href="${href(ctx,'architecture',{kind:'ai'})}">Review AI access requirements ${icon('arrow-right',{size:14})}</a></div>
    </div>`;
  }
  AIAE.page('design', {
    stage: 'design', requiresSystem: true,
    layout: function (ctx, v) { return v === 'architecture' ? 'canvas' : 'dashboard'; },
    views: { architecture: archView, prototype: protoView, preview: previewView },
    defaultView: function (ctx) { return 'architecture'; },
    actions: {
      'design-access-open':function(ctx){openAccessDrawer(ctx,false);},
      'design-access-close':function(){var el=document.getElementById('p-design-support-drawer');if(el)el.remove();},
      'design-history-view':function(ctx){historyView(ctx);},
      'design-register-view':function(ctx){ui().sheet.open({title:'Access register references',description:'Service access requirements and recorded references. Access is confirmed by MetLife.',width:960,className:'p-design-history-sheet',body:AIAE.widgets.accessRegister.render(ctx.sys,{editable:false}),secondary:'Close'});},
      'design-snapshot-view':function(ctx,el){var store=D(ctx).contracts,item=store&&store.versions.find(function(v){return v.id===Number(el.dataset.id);});if(!item)return;ui().sheet.open({title:'Preserved Design v'+item.id+' snapshot',description:'Source contracts and lineage for this version.',size:'lg',className:'p-design-history-sheet',body:h`<pre class="p-design-snapshot">${JSON.stringify(item,null,2)}</pre>`,secondary:'Close'});},
      'design-coverage-open':function(ctx,el){coverageEditor(ctx,el.dataset.req);},
      'design-access-select':function(ctx,el){if(accessRequests(ctx).some(function(r){return r.id===el.dataset.id;})){accessSelection[ctx.sys.id]=el.dataset.id;var drawer=el.closest('.p-design-support-drawer');if(drawer){drawer.querySelector('.p-design-support-drawer__body').innerHTML=String(accessRequestsRender(ctx));var selected=drawer.querySelector('[data-action="design-access-select"][data-id="'+el.dataset.id+'"]');if(selected)selected.focus({preventScroll:true});}else ctx.rerender();}},
      'design-it-copy': function (ctx, el) {
        var card = el.closest('[data-request]');
        var field = card && card.querySelector('textarea[readonly]');
        if (!field) return;
        var copied = function () { ui().toast({ tone: 'success', text: 'Ticket contents copied. MetLife IT submits them through its own support process.' }); };
        var fallback = function () { field.focus(); field.select(); if (document.execCommand && document.execCommand('copy')) copied(); else ui().toast({ tone: 'info', text: 'Select and copy the prepared text for MetLife IT.' }); };
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(field.value).then(copied, fallback);
        else fallback();
      },
      'design-reg-set': function(){ui().toast({tone:'info',text:'MetLife manages enterprise registration and ARB decisions outside AIAE.'});},
      'design-sad-submit': function(){ui().toast({tone:'info',text:'MetLife manages enterprise registration and ARB decisions outside AIAE.'});},
      'design-arb-condition': function(){ui().toast({tone:'info',text:'MetLife manages enterprise registration and ARB decisions outside AIAE.'});},
      'design-preview-build': function (ctx) { ctx.jobs.start(ctx.sys.id, 'design.previewbuild'); },
      'design-preview-cancel': function (ctx, el) { ctx.jobs.cancel(ctx.sys.id, el.dataset.job); },
      'design-review-open':function(ctx){ui().confirm({title:'Mark architecture reviewed',body:'Confirm that the system, infrastructure and AI architecture, access requirements and AI limits have been reviewed for this version. G7 and G8 approval remain separate.',confirmLabel:'Mark reviewed'}).then(function(ok){if(!ok)return;demoState(ctx).reviewed=true;ctx.rerender();});},
      'design-approve-arch': function(ctx,el){return reviewOutput(ctx,'system',el);},
      'design-approve-ai': function(ctx,el){return reviewOutput(ctx,'ai',el);},
      'design-approve-stage': function(ctx,el){return reviewOutput(ctx,'prototype',el);},
      'design-gate-approve':function(ctx,el){var result;var opts=el&&el.dataset.options?JSON.parse(el.dataset.options):AIAE.design.options(ctx.sys);commit(ctx,'Sign Design version',function(sys){result=AIAE.design.finish(sys,opts);});if(result.ok)AIAE.bus.emit('gate:approved',{gate:'design',sysId:ctx.sys.id});ui().toast({tone:result.ok?'success':'warning',text:result.ok?'Design signed. Continue to Plan when ready.':result.reason});ctx.rerender();},
      'design-continue-plan':function(ctx){if(!approved(ctx))return;ctx.nav.go('plan',{sys:ctx.sys.id});},
      'design-reopen':function(ctx){reopenArtifact(ctx);},
      'design-request-changes':function(ctx,el){
        if(AIAE.preview){ui().sheet.open({title:'Request changes',body:h`<label>Requested change<textarea class="c-textarea" name="text" rows="3" required></textarea></label>`,primary:{label:'Record comment'},secondary:'Cancel',onPrimary:function(data,dialog){var text=dialog.querySelector('[name="text"]').value.trim();if(!text)return false;demoState(ctx).comments.push({id:U.uid('cm'),target:el.dataset.screen||el.dataset.kind||'Architecture',text:text,resolved:false,at:U.now()});demoState(ctx).reviewed=false;ctx.rerender();ui().toast({tone:'success',text:'Change requested for this version.'});return true;}});return;}
        if(AIAE.preview || !AIAE.design.current(ctx.sys) || !AIAE.design.inputReady(ctx.sys) || (ctx.view==='prototype'&&selV(ctx)!==latest(ctx)))return;
        var isProto=ctx.view==='prototype',screens=P(ctx).screens||[],preferred=el.dataset.screen||screens[0].key;
        ui().sheet.open({title:isProto?'Request changes · '+screenLabel(ctx,preferred):'Request component-note review',body:h`<label>Target<select class="c-select" data-design-change-target>${isProto?screens.map(function(sc){return h`<option value="proto-${sc.key}" ${sc.key===preferred?raw('selected'):''}>${sc.label}</option>`;}):h`<option value="architecture">Component notes</option>`}</select></label><label>Requested change<textarea class="c-textarea" data-design-change-notes></textarea></label>`,primary:{label:isProto?'Review proposed change':'Record comment'},secondary:'Cancel',onPrimary:function(data,dialog){var text=dialog.querySelector('[data-design-change-notes]').value.trim();if(!text)return false;if(isProto){sendRequest(ctx,text,dialog.querySelector('[data-design-change-target]').value.replace(/^proto-/,''));}else{if(!reopenArtifact(ctx))return false;commit(ctx,'Component review comment',function(sys){sys.design.comments.push({id:U.uid('cm'),node:ctx.params.node||'architecture',target:'Component notes',author:ctx.session.userId,text:text,resolved:false,at:U.now()});});ctx.rerender();}return true;}});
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
      'arch-kind': function (ctx, el) { return AIAE.registry.pages.design.actions['arch-kind-view'](ctx, el); },
      'arch-kind-view': function (ctx, el) {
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
        if(!AIAE.preview)commit(ctx, 'Select prototype version', function (s) { s.design.selectedVersion = v; });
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
        if(AIAE.preview){demoState(ctx).comments.forEach(function(cm){if(cm.id===el.dataset.id){cm.resolved=true;cm.resolution='Resolved by '+nameOf(ctx.session.userId);}});ctx.rerender();return;}
        if(AIAE.preview || approved(ctx) || [].concat(ctx.sys.approvers.designReviewers||[]).indexOf(ctx.session.userId)<0)return;
        var id = el.dataset.id;
        commit(ctx, 'Resolve comment', function (s) { (s.design.comments || []).forEach(function (c) { if (c.id === id) { c.resolved = true; c.resolution = 'Resolved by ' + (ctx.user ? ctx.user.name : 'you'); } }); AIAE.design.syncMilestones(s, AIAE.content(s, 'design')); });
      }
    },
    forms: {
      'design-coverage':function(ctx,form,data){var result;commit(ctx,'Save Design coverage',function(sys){result=AIAE.design.saveCoverage(sys,{req:data.req,part:data.part,screen:data.screen,testIds:[data.testId],reason:data.reason},JSON.parse(form.dataset.options));});ui().toast({tone:result.ok?'success':'warning',text:result.ok?'Coverage saved as a new Design version.':result.reason});ctx.rerender();return result.ok;},
      'design-it-confirm':function(){ui().toast({tone:'info',text:'MetLife manages enterprise access approval outside AIAE.'});},
      'design-ai-limits': function (ctx, form, data) {
        if(AIAE.preview){var result=AIAE.design.validateAILimits(data);if(!result.valid){ui().toast({tone:'warning',text:result.errors[0]});return;}demoState(ctx).limits=Object.assign({},AIAE.accessKit.limits(ctx.sys),data);ctx.rerender();ui().toast({tone:'success',text:'AI limits saved for review.'});return;}
        if(approved(ctx) || artifactApproved(ctx,'art-ai-architecture'))return;
        var check=AIAE.design.validateAILimits(data);if(!check.valid){ui().toast({tone:'warning',text:check.errors[0]});return;}
        try { commit(ctx, 'Save the AI limits', function (sys) { AIAE.accessKit.setLimits(sys, data, me(ctx)); ['modelContractRef','connectionMode','consumerRef','certificateRef','credentialRef','accessEvidenceRef'].forEach(function(k){sys.design.aiLimits[k]=String(data[k]||'').trim();}); }); }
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
        if(AIAE.preview){demoState(ctx).comments.push({id:U.uid('cm'),node:data.node,target:'Prototype · '+(data.node||'Screen'),text:text,resolved:false,at:U.now()});ctx.rerender();ui().toast({tone:'success',text:'Comment added. Resolve it before approving the prototype.'});return;}
        if(approved(ctx))return;
        var p = AIAE.widgets.architecture.part(C(ctx), data.node);
        if(data.targetType==='prototype' && !(P(ctx).screens||[]).some(function(s){return s.key===data.node;}))return;
        commit(ctx, 'Add comment', function (s) {
          var draft=AIAE.design.reopen(s,AIAE.design.options(s));if(!draft.ok)throw Error(draft.reason);
          s.design.comments = s.design.comments || [];
          s.design.comments.push({ id: U.uid('cm'), node: data.node, targetType:data.targetType==='prototype'?'prototype':'architecture',target: (data.targetType==='prototype'?'Prototype · ':'Architecture · ') + (data.node||p.title), author: ctx.user ? ctx.user.id : ctx.session.userId, text: text, resolved: false, at: U.now() });
          AIAE.design.syncMilestones(s, AIAE.content(s, 'design'));
        });
        ui().toast({ tone: 'success', text: 'Comment added. Resolve it before approving the prototype.' });
      }
    }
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
