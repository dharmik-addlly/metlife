/* AIAE Lead Nurturing — widgets/architecture.js. Owner: package B4.
 * Architecture viewer for design.html (design_visual_system.md §4(d)), built on AIAE.widgets.diagram.
 *   AIAE.widgets.architecture.render(el, view, { content, sys, selected, pins:{nodeId:n}, id, nodeAction }) → diagram instance
 *   AIAE.widgets.architecture.layout(view, content, sys) → { w, h, nodes, groups, edges }
 *   AIAE.widgets.architecture.toSvg(view, content, sys) → standalone SVG string (Download of the active view)
 * Views: journey · parts · connections · privacy · environments. Node text is 15/14px so it stays ≥12px at the 0.86 fit floor. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw, esc = U.esc;
  var W = AIAE.widgets = AIAE.widgets || {};
  function D() { return W.diagram; }
  function icon(n, o) { return AIAE.ui && AIAE.ui.icon ? AIAE.ui.icon(n, o) : raw(''); }
  var NW = 200, NH = 112;

  function part(c, id) { return (c.parts || {})[id] || { title: id, sub: '', icon: 'box', reqs: [] }; }
  function nodeOf(c, id, x, y, extra) {
    var p = part(c, id);
    return Object.assign({ id: id, x: x, y: y, w: NW, h: NH, title: p.title, sub: p.sub, icon: p.icon, reqs: p.reqs || [], gap: !!p.gap }, extra || {});
  }
  function R(n) { return { x: n.x + n.w, y: n.y + n.h / 2 }; }
  function L(n) { return { x: n.x, y: n.y + n.h / 2 }; }
  function T(n) { return { x: n.x + n.w / 2, y: n.y }; }
  function B(n) { return { x: n.x + n.w / 2, y: n.y + n.h }; }

  function layoutJourney(c, sys) {
    var flow = (sys && sys.flow) || [];
    var x0 = 168, pitch = 236, nodes = [], edges = [], groups = [];
    var w = x0 + flow.length * pitch + 8, hgt = 664;
    groups.push({ x: 8, y: 16, w: w - 16, h: 156, label: 'Data flow' });
    groups.push({ x: 8, y: 188, w: w - 16, h: 288, label: 'System parts' });
    groups.push({ x: 8, y: 492, w: w - 16, h: 156, label: 'Data and connected systems' });
    var prev = null;
    flow.forEach(function (f, i) {
      var x = x0 + i * pitch;
      var st = { id: 'stage-' + f.id, stage: f.id, x: x, y: 38, w: NW, h: NH, title: f.label, sub: (c.stageControls || {})[f.id] || '', icon: 'workflow', reqs: (c.stageReqs || {})[f.id] || [], tone: 'stage', n: Math.min(i + 1, 6) };
      nodes.push(st);
      if (prev) edges.push({ from: R(prev), to: L(st), status: 'control' });
      prev = st;
      var parts = (c.journey || {})[f.id] || [];
      var above = st;
      parts.slice(0, 2).forEach(function (pid, k) {
        var n = nodeOf(c, pid, x, 210 + k * 132, { key: pid + '@' + f.id });
        nodes.push(n);
        edges.push({ from: B(above), to: T(n), status: k === 0 ? 'default' : 'muted', axis: 'v' });
        above = n;
      });
      var dId = (c.journeyData || {})[f.id];
      if (dId) {
        var dn = nodeOf(c, dId, x, 514, { key: dId + '@' + f.id });
        nodes.push(dn);
        edges.push({ from: B(above), to: T(dn), status: dn.gap ? 'review' : 'data', arrow: false, axis: 'v' });
      }
    });
    return { w: w, h: hgt, nodes: nodes, edges: edges, groups: groups };
  }
  function layoutParts(c) {
    var x0 = 196, pitch = 224, nodes = [], groups = [], edges = [], max = 0;
    (c.layers || []).forEach(function (l) { max = Math.max(max, l.parts.length); });
    var w = x0 + max * pitch + 8;
    var pos = {};
    (c.layers || []).forEach(function (l, li) {
      var y = 16 + li * 168;
      groups.push({ x: 8, y: y, w: w - 16, h: 152, label: l.label });
      var offset = (max - l.parts.length) * pitch / 2;
      l.parts.forEach(function (pid, k) { var n = nodeOf(c, pid, x0 + offset + k * pitch, y + 20); nodes.push(n); pos[pid] = n; });
    });
    [['signupform', 'ingest'], ['ingest', 'leaddb'], ['consent', 'decisionlog'], ['cadence', 'campaign'], ['handoff', 'salesforce'], ['oracle', 'ingest'], ['forms', 'ingest'], ['cadence', 'messaging'], ['consentstore', 'consent']].forEach(function (pr) {
      var a = pos[pr[0]], b = pos[pr[1]];
      if (!a || !b) return;
      var down = b.y > a.y;
      edges.push({ from: down ? B(a) : T(a), to: down ? T(b) : B(b), status: 'default', axis: 'v' });
    });
    return { w: w, h: 16 + (c.layers || []).length * 168, nodes: nodes, edges: edges, groups: groups };
  }
  function layoutConnections(c) {
    var list = c.connections || [];
    var cx = 560, cy = 320, rx = 400, ry = 230, nodes = [], edges = [];
    var hub = { id: 'hub', x: cx - 130, y: cy - 50, w: 260, h: 100, title: 'Lead Management System', sub: c.regionShort || '', icon: 'systems', reqs: [], tone: 'hub' };
    nodes.push(hub);
    list.forEach(function (cn, i) {
      var a = -Math.PI / 2 + i * (2 * Math.PI / list.length);
      var nx = cx + rx * Math.cos(a) - NW / 2, ny = cy + ry * Math.sin(a) - NH / 2;
      var n = nodeOf(c, cn.id, nx, ny);
      nodes.push(n);
      var p1 = { x: cx + 130 * Math.cos(a) * 1.05, y: cy + 50 * Math.sin(a) * 1.1 };
      var p2 = { x: nx + NW / 2 - (NW / 2) * Math.cos(a) * 0.98, y: ny + NH / 2 - (NH / 2) * Math.sin(a) * 1.02 };
      edges.push({ from: p1, to: p2, straight: true, status: n.gap ? 'review' : 'default', label: cn.label });
    });
    return { w: 1120, h: 640, nodes: nodes, edges: edges, groups: [] };
  }
  function layoutPrivacy(c) {
    var pv = c.privacy || {}, nodes = [], edges = [], groups = [];
    groups.push({ x: 24, y: 24, w: 560, h: 340, label: (c.regionShort || 'Region') + ' · personal data stays here', tone: 'region' });
    (pv.inside || []).forEach(function (it, i) {
      nodes.push(nodeOf(c, it.id, 64 + (i % 2) * 256, 64 + Math.floor(i / 2) * 140, { badge: it.badge, key: it.id }));
    });
    (pv.outside || []).forEach(function (it, i) {
      var n = nodeOf(c, it.id, 720, 140 + i * 120, { badge: 'Counts only' });
      nodes.push(n);
      edges.push({ from: { x: 584, y: n.y + NH / 2 }, to: L(n), status: 'default', label: it.label });
    });
    return { w: 960, h: 388, nodes: nodes, edges: edges, groups: groups };
  }
  function layoutSystem(c, sys) {
    if(sys && sys.market==='JP')return layoutParts(c,sys);
    var nodes = [], edges = [], groups = [];
    var w = 1180, hgt = 680;
    groups.push({ x: 16, y: 16, w: 1148, h: 156, label: 'Channel & Customer Intake Tier · Real-Time Lead Ingestion' });
    groups.push({ x: 16, y: 190, w: 1148, h: 285, label: 'Lead Management System Business Logic & Engine · Rules, Consent & Scoring' });
    groups.push({ x: 16, y: 495, w: 1148, h: 165, label: 'Data Stores & Downstream Enterprise Integrations · India Instance' });

    var signup = nodeOf(c, 'signupform', 40, 44, { w: 230, h: 104, badge: 'Web Forms' });
    var messaging = nodeOf(c, 'messaging', 315, 44, { w: 220, h: 104, badge: 'WhatsApp / SMS' });
    var ingest = nodeOf(c, 'ingest', 580, 44, { w: 230, h: 104, badge: 'Phone E.164' });
    var identity = nodeOf(c, 'identity', 855, 44, { w: 230, h: 104, badge: 'Deduplication' });

    var consent = nodeOf(c, 'consent', 40, 218, { w: 230, h: 104, badge: 'Per Channel' });
    var router = nodeOf(c, 'router', 315, 218, { w: 220, h: 104, badge: '4 Journeys' });
    var cadence = nodeOf(c, 'cadence', 580, 218, { w: 230, h: 104, badge: '09:00-21:00 IST' });
    var advisorapp = nodeOf(c, 'advisorapp', 855, 218, { w: 230, h: 104, badge: 'MetLife SSO' });

    var priority = nodeOf(c, 'priority', 315, 350, { w: 220, h: 104, badge: 'Rule-Based' });
    var handoff = nodeOf(c, 'handoff', 580, 350, { w: 230, h: 104, badge: 'Score 80+' });

    var leaddb = nodeOf(c, 'leaddb', 40, 525, { w: 205, h: 104, badge: 'Encrypted' });
    var consentstore = nodeOf(c, 'consentstore', 265, 525, { w: 200, h: 104, badge: 'Audit Trail' });
    var decisionlog = nodeOf(c, 'decisionlog', 485, 525, { w: 200, h: 104, badge: 'Immutable' });
    var campaign = nodeOf(c, 'campaign', 705, 525, { w: 215, h: 104, badge: 'Adobe' });
    var salesforce = nodeOf(c, 'salesforce', 940, 525, { w: 205, h: 104, badge: 'Sales CRM' });

    nodes.push(signup, messaging, ingest, identity, consent, router, cadence, advisorapp, priority, handoff, leaddb, consentstore, decisionlog, campaign, salesforce);

    edges.push({ from: R(signup), to: L(messaging), status: 'default', label: 'Form Post' });
    edges.push({ from: R(messaging), to: L(ingest), status: 'control', label: 'Inbound Webhook' });
    edges.push({ from: R(ingest), to: L(identity), status: 'control', label: 'Normalised Lead' });
    edges.push({ from: B(identity), to: T(advisorapp), status: 'default', label: 'Identity Matched', axis: 'v' });
    edges.push({ from: B(signup), to: T(consent), status: 'control', label: 'Opt-in Payloads', axis: 'v' });
    edges.push({ from: R(consent), to: L(router), status: 'control', label: 'Consent Verified' });
    edges.push({ from: R(router), to: L(cadence), status: 'control', label: 'Assigned Journey' });
    edges.push({ from: B(router), to: T(priority), status: 'default', label: 'Interaction Signals', axis: 'v' });
    edges.push({ from: R(priority), to: L(handoff), status: 'control', label: 'Score >= 80 Trigger' });
    edges.push({ from: R(handoff), to: L(advisorapp), status: 'control', label: 'Queue Allocation' });
    edges.push({ from: B(consent), to: T(leaddb), status: 'data', label: 'Customer State', axis: 'v' });
    edges.push({ from: B(consent), to: T(consentstore), status: 'data', label: 'Tamper-Evident Consent', axis: 'v' });
    edges.push({ from: B(priority), to: T(decisionlog), status: 'data', label: 'Explainable Score', axis: 'v' });
    edges.push({ from: B(cadence), to: T(campaign), status: 'default', label: 'Bilingual Lead Management System', axis: 'v' });
    edges.push({ from: B(handoff), to: T(salesforce), status: 'control', label: 'Ready Handoff', axis: 'v' });

    return { w: w, h: hgt, nodes: nodes, edges: edges, groups: groups };
  }
  function layoutInfrastructure(c, sys) {
    var nodes = [], edges = [], groups = [];
    var w = 1180, hgt = 680;
    groups.push({ x: 16, y: 16, w: 1148, h: 156, label: 'Edge & Security Perimeter · region subject to MetLife approval' });
    groups.push({ x: 16, y: 190, w: 1148, h: 285, label: 'Virtual Network · reference private subnets' });
    groups.push({ x: 16, y: 495, w: 1148, h: 165, label: 'External Connected Systems & Enterprise Observability' });

    var appgw = nodeOf(c, 'az-appgw', 40, 44, { w: 230, h: 104, cloud: 'azure', badge: 'Edge Gateway' });
    var dns = nodeOf(c, 'az-dns', 315, 44, { w: 220, h: 104, cloud: 'azure', badge: 'Private Link' });
    var entra = nodeOf(c, 'az-entra', 580, 44, { w: 230, h: 104, cloud: 'azure', badge: 'Identity & SSO' });
    var keyvault = nodeOf(c, 'az-keyvault', 855, 44, { w: 230, h: 104, cloud: 'azure', badge: 'HSM Secrets' });

    var aca = nodeOf(c, 'az-aca', 40, 218, { w: 230, h: 104, cloud: 'azure' });
    var servicebus = nodeOf(c, 'az-servicebus', 315, 218, { w: 220, h: 104, cloud: 'azure' });
    var func = nodeOf(c, 'az-func', 580, 218, { w: 230, h: 104, cloud: 'azure' });
    var redis = nodeOf(c, 'az-redis', 855, 218, { w: 230, h: 104, cloud: 'azure' });

    var sql = nodeOf(c, 'az-sql', 175, 350, { w: 235, h: 104, cloud: 'azure', badge: 'Encrypted' });
    var blob = nodeOf(c, 'az-blob', 450, 350, { w: 235, h: 104, cloud: 'azure', badge: 'Immutable' });
    var cosmos = nodeOf(c, 'az-cosmos', 725, 350, { w: 235, h: 104, cloud: 'azure' });

    var sf = nodeOf(c, 'ext-sf', 40, 525, { w: 205, h: 104 });
    var adobe = nodeOf(c, 'ext-adobe', 265, 525, { w: 200, h: 104 });
    var wa = nodeOf(c, 'ext-wa', 485, 525, { w: 200, h: 104 });
    var monitor = nodeOf(c, 'az-monitor', 705, 525, { w: 215, h: 104, cloud: 'azure' });
    var loganalytics = nodeOf(c, 'az-loganalytics', 940, 525, { w: 205, h: 104, cloud: 'azure' });

    nodes.push(appgw, dns, entra, keyvault, aca, servicebus, func, redis, sql, blob, cosmos, sf, adobe, wa, monitor, loganalytics);

    edges.push({ from: B(appgw), to: T(aca), status: 'control', label: 'WAF Filtered HTTPS', axis: 'v' });
    edges.push({ from: B(entra), to: T(func), status: 'default', label: 'OAuth 2.0 / SSO', axis: 'v' });
    edges.push({ from: B(keyvault), to: T(redis), status: 'data', label: 'CMEK Secrets', axis: 'v' });
    edges.push({ from: R(aca), to: L(servicebus), status: 'default', label: 'Async Queue' });
    edges.push({ from: R(servicebus), to: L(func), status: 'control', label: 'Worker Triggers' });
    edges.push({ from: R(func), to: L(redis), status: 'data', label: 'Dedupe Locks' });
    edges.push({ from: B(aca), to: T(sql), status: 'data', label: 'Private Link · TDS', axis: 'v' });
    edges.push({ from: B(func), to: T(blob), status: 'data', label: 'Audit Archive', axis: 'v' });
    edges.push({ from: B(aca), to: T(sf), status: 'control', label: 'Score 80+ Handoff', axis: 'v' });
    edges.push({ from: B(func), to: T(adobe), status: 'default', label: 'mTLS Outbound', axis: 'v' });
    edges.push({ from: B(func), to: T(wa), status: 'default', label: sys&&sys.market==='JP'?'Approved Japan contact rules':'Proposed contact rules', axis: 'v' });
    edges.push({ from: B(cosmos), to: T(monitor), status: 'data', label: 'APM Metrics', axis: 'v' });
    edges.push({ from: B(redis), to: T(loganalytics), status: 'data', label: 'Append-Only Ledger', axis: 'v' });

    return { w: w, h: hgt, nodes: nodes, edges: edges, groups: groups };
  }

  function layoutAi(c, sys) {
    var nodes = [], edges = [], groups = [];
    var w = 1180, hgt = 680;
    groups.push({ x: 16, y: 16, w: 1148, h: 156, label: 'Lead & Advisor Experience Tier' });
    groups.push({ x: 16, y: 190, w: 1148, h: 285, label: 'Reasoning, Multi-Agent Orchestration & Knowledge (MetIQ)' });
    groups.push({ x: 16, y: 495, w: 1148, h: 165, label: 'AI Governance, Observability & Human-in-the-Loop Gate' });

    var intake = nodeOf(c, 'ai-intake', 40, 44, { w: 230, h: 104, cloud: 'ai' });
    var safety = nodeOf(c, 'ai-safety', 315, 44, { w: 230, h: 104, cloud: 'azure', badge: 'Safety Filter' });
    var pii = nodeOf(c, 'ai-pii', 580, 44, { w: 230, h: 104, cloud: 'ai', badge: 'DPDP Masking' });
    var copilot = nodeOf(c, 'ai-copilot', 855, 44, { w: 230, h: 104, cloud: 'ai', badge: 'Advisor UI' });

    var langgraph = nodeOf(c, 'ai-langgraph', 40, 218, { w: 230, h: 104, cloud: 'ai' });
    var metiq = nodeOf(c, 'ai-metiq', 315, 218, { w: 230, h: 104, cloud: 'ai', badge: 'MetIQ' });
    var rag = nodeOf(c, 'ai-rag', 580, 218, { w: 230, h: 104, cloud: 'azure' });
    var vector = nodeOf(c, 'ai-vector', 855, 218, { w: 230, h: 104, cloud: 'azure' });

    var scoring = nodeOf(c, 'ai-scoring', 175, 350, { w: 235, h: 104, cloud: 'ai' });
    var bilingual = nodeOf(c, 'ai-bilingual', 450, 350, { w: 235, h: 104, cloud: 'ai' });
    var corpus = nodeOf(c, 'ai-corpus', 725, 350, { w: 235, h: 104, cloud: 'ai', badge: 'Grounded' });

    var hitl = nodeOf(c, 'ai-hitl', 120, 525, { w: 260, h: 104, cloud: 'ai' });
    var langsmith = nodeOf(c, 'ai-langsmith', 440, 525, { w: 260, h: 104, cloud: 'ai' });
    var audit = nodeOf(c, 'ai-audit', 760, 525, { w: 260, h: 104, cloud: 'ai' });

    nodes.push(intake, safety, pii, copilot, langgraph, metiq, rag, vector, scoring, bilingual, corpus, hitl, langsmith, audit);

    edges.push({ from: R(intake), to: L(safety), status: 'control', label: 'Raw Context' });
    edges.push({ from: R(safety), to: L(pii), status: 'control', label: 'Screened' });
    edges.push({ from: B(pii), to: T(langgraph), status: 'default', label: 'Masked Context', axis: 'v' });
    edges.push({ from: R(langgraph), to: L(metiq), status: 'control', label: 'Private Link' });
    edges.push({ from: R(metiq), to: L(rag), status: 'data', label: 'Context Fetch' });
    edges.push({ from: R(rag), to: L(vector), status: 'data', label: 'Semantic Query' });
    edges.push({ from: B(rag), to: T(corpus), status: 'data', label: 'Grounding Evidence', axis: 'v' });
    edges.push({ from: B(langgraph), to: T(scoring), status: 'default', label: 'Engagement Signals', axis: 'v' });
    edges.push({ from: B(metiq), to: T(bilingual), status: 'default', label: 'Template Prompt', axis: 'v' });
    edges.push({ from: B(scoring), to: T(hitl), status: 'control', label: 'Score 80+ Gate', axis: 'v' });
    edges.push({ from: T(hitl), to: B(copilot), status: 'control', label: 'Advisor Summary', axis: 'v' });
    edges.push({ from: B(bilingual), to: T(langsmith), status: 'data', label: 'Step Traces', axis: 'v' });
    edges.push({ from: B(corpus), to: T(audit), status: 'data', label: 'Model Version Hash', axis: 'v' });

    return { w: w, h: hgt, nodes: nodes, edges: edges, groups: groups };
  }

  function layoutEnv(c, sys) {
    return layoutInfrastructure(c, sys);
  }
  function layout(view, c, sys) {
    switch (view) {
      case 'parts': return layoutParts(c);
      case 'connections': return layoutConnections(c);
      case 'privacy': return layoutPrivacy(c);
      case 'environments':
      case 'infrastructure':
      case 'azure':
        return layoutInfrastructure(c, sys);
      case 'ai':
        return layoutAi(c, sys);
      case 'system':
      case 'journey':
      default:
        return layoutSystem(c, sys);
    }
  }
  function edgePath(e) {
    if (e.straight) return 'M' + Math.round(e.from.x) + ' ' + Math.round(e.from.y) + ' L' + Math.round(e.to.x) + ' ' + Math.round(e.to.y);
    return D().orthogonal(e.from, e.to, { axis: e.axis || 'h', radius: 8 });
  }

  function nodeHtml(n, o) {
    var sel = o.selected && (n.id === o.selected);
    var pins = (o.pins || {})[n.id];
    var clickable = n.tone !== 'disabled' && n.id !== 'hub';
    var reqs = (n.reqs || []).slice(0, 3);
    var inner = h`<span class="p-arch-node__head"><span class="p-arch-node__icon" aria-hidden="true">${n.n ? h`<span class="p-arch-node__n">${n.n}</span>` : icon(n.icon || 'box')}</span><span class="p-arch-node__title">${n.title}</span></span>
      ${n.sub ? h`<span class="p-arch-node__sub">${n.sub}</span>` : ''}
      <span class="p-arch-node__foot">
        ${reqs.map(function (r) { return h`<span class="p-arch-node__req">${r}</span>`; })}
        ${n.badge ? h`<span class="p-arch-node__badge">${icon('lock', { size: 12 })}${n.badge}</span>` : ''}
        ${n.cloud === 'azure' ? h`<span class="p-arch-node__cloud-badge">${icon('azure', { size: 12 })}<span>Azure</span></span>` : ''}
        ${n.cloud === 'ai' ? h`<span class="p-arch-node__cloud-badge is-ai">${icon('sparkles', { size: 12 })}<span>MetIQ</span></span>` : ''}
        ${n.gap ? h`<span class="p-arch-node__gap">Gap</span>` : ''}
      </span>
      ${pins ? h`<span class="p-arch-pin" aria-label="${pins} comment${pins > 1 ? 's' : ''}">${pins}</span>` : ''}`;
    var style = Math.round(n.x) + 'px;--y:' + Math.round(n.y) + 'px;--w:' + n.w + 'px;--h:' + n.h + 'px';
    var cls = 'p-arch-node' + (sel ? ' is-selected' : '') + (n.tone ? ' p-arch-node--' + n.tone : '');
    if (!clickable) return raw('<div class="' + cls + '" style="--x:' + style + '" data-node="' + esc(n.id) + '">' + String(inner) + '</div>');
    return raw('<button type="button" class="' + cls + '" style="--x:' + style + '" data-node="' + esc(n.id) + '" data-action="' + esc(o.nodeAction || 'arch-node') + '" aria-pressed="' + (sel ? 'true' : 'false') + '" aria-label="' + esc(n.title + (reqs.length ? ', meets ' + reqs.join(', ') : '') + '. Show details') + '">' + String(inner) + '</button>');
  }
  function content(view, c, sys, o) {
    var lay = layout(view, c, sys);
    var groups = lay.groups.map(function (g) {
      return raw('<div class="p-arch-group' + (g.tone ? ' p-arch-group--' + g.tone : '') + '" style="--x:' + g.x + 'px;--y:' + g.y + 'px;--w:' + g.w + 'px;--h:' + g.h + 'px"><span class="p-arch-group__label">' + esc(g.label) + '</span></div>');
    });
    var mid = function (e) { return { x: (e.from.x + e.to.x) / 2, y: (e.from.y + e.to.y) / 2 }; };
    var edges = lay.edges.map(function (e) {
      return D().edge({ d: edgePath(e), status: e.status, arrow: e.arrow, label: e.label, at: e.label ? mid(e) : null, markerId: o.markerId || 'arch' });
    }).join('');
    return { lay: lay, html: h`${groups}${D().svg(lay.w, lay.h, raw(edges), { id: o.markerId || 'arch' })}${lay.nodes.map(function (n) { return nodeHtml(n, o); })}` };
  }
  function render(el, view, o) {
    o = o || {};
    var built = content(view, o.content || {}, o.sys, o);
    return D().create(el, { width: built.lay.w, height: built.lay.h, minScale: 0.86, maxScale: 1.6, padding: 24, id: o.id || ('arch-' + view), label: o.label || 'Architecture diagram', content: built.html, fit: true });
  }
  function toSvg(view, c, sys) {
    var lay = layout(view, c, sys);
    var out = ['<svg xmlns="http://www.w3.org/2000/svg" width="' + lay.w + '" height="' + lay.h + '" viewBox="0 0 ' + lay.w + ' ' + lay.h + '" font-family="Segoe UI, Arial, sans-serif">',
      '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M1 1 L9 5 L1 9 Z" fill="#434E5C"/></marker></defs>',
      '<rect width="100%" height="100%" fill="#FAFBFC"/>'];
    lay.groups.forEach(function (g) { out.push('<rect x="' + g.x + '" y="' + g.y + '" width="' + g.w + '" height="' + g.h + '" rx="12" fill="' + (g.tone === 'region' ? '#F4FAFE' : '#F5F7FA') + '" stroke="' + (g.tone === 'region' ? '#0075BE' : '#C5CED9') + '" stroke-dasharray="6 4"/><text x="' + (g.x + 12) + '" y="' + (g.y + 22) + '" font-size="13" font-weight="600" fill="#5B6776">' + esc(g.label) + '</text>'); });
    lay.edges.forEach(function (e) {
      out.push('<path d="' + edgePath(e) + '" fill="none" stroke="#6B7685" stroke-width="1.5"' + (e.status === 'data' || e.status === 'review' ? ' stroke-dasharray="4 3"' : '') + (e.arrow === false ? '' : ' marker-end="url(#a)"') + '/>');
      if (e.label) { var m = { x: (e.from.x + e.to.x) / 2, y: (e.from.y + e.to.y) / 2 }; out.push('<text x="' + Math.round(m.x) + '" y="' + Math.round(m.y - 6) + '" font-size="12" text-anchor="middle" fill="#434E5C">' + esc(e.label) + '</text>'); }
    });
    lay.nodes.forEach(function (n) {
      out.push('<rect x="' + n.x + '" y="' + n.y + '" width="' + n.w + '" height="' + n.h + '" rx="8" fill="#fff" stroke="' + (n.tone === 'stage' ? '#0061A0' : '#C5CED9') + '"/>');
      out.push('<text x="' + (n.x + 12) + '" y="' + (n.y + 24) + '" font-size="14" font-weight="600" fill="#172231">' + esc(n.title) + '</text>');
      if (n.sub) out.push('<text x="' + (n.x + 12) + '" y="' + (n.y + 44) + '" font-size="12" fill="#5B6776">' + esc(n.sub) + '</text>');
      if ((n.reqs || []).length) out.push('<text x="' + (n.x + 12) + '" y="' + (n.y + 70) + '" font-size="12" fill="#0061A0">' + esc(n.reqs.join(' · ')) + '</text>');
    });
    out.push('</svg>');
    return out.join('');
  }
  W.architecture = { render: render, layout: layout, toSvg: toSvg, part: part };
})();
