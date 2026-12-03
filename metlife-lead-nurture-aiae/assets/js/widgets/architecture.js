/* AIAE Lead Management — widgets/architecture.js. Owner: package B4.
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
    var hub = { id: 'hub', x: cx - 130, y: cy - 50, w: 260, h: 100, title: 'Lead management system', sub: c.regionShort || '', icon: 'systems', reqs: [], tone: 'hub' };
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
    groups.push({ x: 16, y: 190, w: 1148, h: 285, label: 'Core Business Logic & Lead Management Engine · Rules, Consent & Scoring' });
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
    edges.push({ from: B(cadence), to: T(campaign), status: 'default', label: 'Bilingual Lead Management', axis: 'v' });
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
  // Route AI connections in the space between groups. Each horizontal run reserves
  // room for its full badge, and disjoint runs can share the same lane.
  function routeAiOverview(links, byId, nodes, groups, width) {
    var bands = groups.map(function () { return []; });
    function reserve(row, x1, x2, label) {
      var middle = (x1 + x2) / 2;
      var half = label ? (label.length * 7.4 + 14) / 2 : 0;
      var left = Math.min(x1, x2, middle - half) - 8;
      var right = Math.max(x1, x2, middle + half) + 8;
      var lanes = bands[row];
      var i = lanes.findIndex(function (lane) {
        return lane.every(function (span) { return right < span.left || left > span.right; });
      });
      if (i === -1) { i = lanes.length; lanes.push([]); }
      lanes[i].push({left: left, right: right});
      return i;
    }
    var routes = links.map(function (link) {
      var a = byId[link[0]], b = byId[link[1]];
      var x1 = B(a).x, x2 = T(b).x;
      var targetRow = a.row < b.row ? b.row - 1 : b.row;
      var rail = x1 + x2 < width ? 12 : width - 12;
      var direct = a.row === targetRow;
      return {a: a, b: b, label: link[2], rail: rail, targetRow: targetRow, direct: direct,
        startLane: reserve(a.row, x1, direct ? x2 : rail, link[2]),
        endLane: direct ? null : reserve(targetRow, rail, x2, '')};
    });
    var height = 20;
    groups.forEach(function (group, row) {
      group.y = height;
      height += group.h + 12 + 32 * bands[row].length;
    });
    nodes.forEach(function (node) { node.y = groups[node.row].y + 48; });
    function laneY(row, lane) { return groups[row].y + groups[row].h + 22 + lane * 32; }
    var edges = routes.map(function (r) {
      var from = B(r.a), to = r.a.row < r.b.row ? T(r.b) : B(r.b);
      var y = laneY(r.a.row, r.startLane);
      var points = [from, {x: from.x, y: y}];
      if (!r.direct) {
        var endY = laneY(r.targetRow, r.endLane);
        points.push({x: r.rail, y: y}, {x: r.rail, y: endY}, {x: to.x, y: endY});
      } else {
        points.push({x: to.x, y: y});
      }
      points.push(to);
      return {from: from, to: to, points: points, source: r.a.id, target: r.b.id, status: 'default',
        label: r.label, at: {x: (from.x + (r.direct ? to.x : r.rail)) / 2, y: y}};
    });
    return {w: width, h: height, nodes: nodes, groups: groups, edges: edges};
  }
  function overview(view, c, sys) {
    var jp = !sys || sys.market !== 'IN', rows, links;
    if (view !== 'ai') {
      rows = [
        ['Public edge & application access', [
          {id:'az-appgw', title:'Application Gateway', sub:'HTTPS ingress · web application firewall'},
          {id:'application-auth', title:'Application authentication', sub:'Email + password · session validation', icon:'lock', what:'The application authenticates users with an email address and password. Store password hashes, validate sessions and enforce application permissions.', controls:['Hashed passwords; never plaintext', 'Session expiry and sign-out', 'Permissions enforced by the API']},
          {id:'az-keyvault', title:'Key Vault', sub:'Service credentials · encryption keys'}]],
        ['Private application network · proposed Azure services', [
          {id:'az-aca', title:'Container Apps', sub:'Web application · authenticated APIs'},
          {id:'az-servicebus', title:'Service Bus', sub:'Queued work · bounded retries'},
          {id:'az-func', title:'Functions / workers', sub:'Intake jobs · scheduled follow-ups'}]],
        ['Data services · private access', [
          {id:'az-sql', title:'SQL database', sub:'Leads · consent · accounts · audit'},
          {id:'az-blob', title:'Document storage', sub:jp?'Message templates · consent evidence':'Approved inputs · generated artifacts', what:jp?'Store the approved Japan message templates, consent evidence and permitted application documents.':undefined},
          {id:'az-redis', title:'Cache & rate limits', sub:'Short-lived state · duplicate locks'}]],
        ['Operations & controlled integrations', [
          {id:'az-monitor', title:'Application monitoring', sub:'Health · latency · failure alerts'},
          {id:'az-loganalytics', title:'Centralized logs', sub:'Redacted diagnostics · audit queries'},
          {id:'integration-egress', title:'Integration egress', sub:jp?'Adobe Campaign · Salesforce':'Approved contact provider · Salesforce', icon:'link', what:'Workers use controlled outbound connections to the approved contact provider and CRM. Credentials are obtained through the secret store; failures remain queued for bounded retry.', controls:['Only permitted endpoints', 'Timeouts and bounded retries', 'Record delivery and handoff failures']}]]
      ];
      links = [['az-appgw','az-aca','HTTPS'],['application-auth','az-aca','Session checks'],['az-keyvault','az-func','Secret refs'],['az-aca','az-servicebus','Enqueue'],['az-servicebus','az-func','Consume'],['az-aca','az-sql','Read / write'],['az-func','az-blob','Artifacts'],['az-func','az-redis','Locks'],['az-sql','az-monitor','Health'],['az-blob','az-loganalytics','Audit events'],['az-func','integration-egress','Outbound requests']];
    } else if (jp) {
      rows = [
        ['Japan lead intake & contact permission', [
          {id:'ai-intake',title:'A0 · Enquiry intake',sub:'Channel · enquiry · introducing agent',icon:'users',what:'Capture the Japan enquiry and retain its channel, original source and introducing agent throughout the lead journey.',data:['Enquiry details','Source channel and introducing agent'],controls:['Keep source attribution','Reject duplicate source events']},
          {id:'lead-identity',title:'A1 · Customer identity',sub:'Match records · review uncertain duplicates',icon:'users',what:'Match incoming enquiries to the same person without losing source records. Uncertain matches wait for an identity decision.',controls:['Preserve original identifiers','Hold uncertain matches for review']},
          {id:'lead-consent',title:'C1 · Consent & preferences',sub:'Purpose · channel · withdrawal',icon:'shield-check',what:'Read the recorded contact permission and preferences before any customer communication or advisor callback.',controls:['No contact without applicable permission','Withdrawal stops queued messages']}]],
        ['Japan lead orchestration, model access & state', [
          {id:'ai-langgraph',title:'LangGraph orchestrator',sub:'Lead state · agent routing · human gates',icon:'workflow',what:'Coordinate the lead management agents for each lead. Persist the current step, pause for human decisions and resume the same lead after a decision.',controls:['Persist state before a review pause','Bound retries and timeouts','Keep each action linked to its lead']},
          {id:'ai-metiq',title:'MetIQ model gateway',sub:'Intent · Japanese content · advisor brief',icon:'sparkles',what:'Provide model calls for intent interpretation, Japanese message drafting and advisor briefing using the permitted lead fields, configured prompts and approved message templates.',data:['Permitted enquiry and engagement fields','Configured prompts and Japanese message templates'],controls:['Minimise personal data','Validate structured responses','Record model version and call outcome']},
          {id:'lead-state',title:'Lead & journey records',sub:'Enquiries · engagement · review decisions',icon:'database',what:'Store the lead, source attribution, preferences, engagement, current journey step and human decisions. Agents read and update the permitted records through application services.',controls:['Lead-scoped access','Idempotent updates','Keep decision and outcome history']}]],
        ['Classification, Japanese messaging & engagement agents', [
          {id:'agent-qualification',title:'Persona & intent',sub:'A2 classification · A3 enquiry intent',icon:'users',agents:[{label:'A2 · Persona',does:'Propose the Japan scenario and flag uncertain classifications.'},{label:'A3 · Intent',does:'Interpret enquiry notes and engagement for the next permitted action.'}],what:'Classify the enquiry and interpret intent. Uncertain or designated consultation scenarios pause at G2 before the journey continues.',controls:['Use the configured Japan scenario definitions','Record confidence and the reason','Do not invent missing customer information']},
          {id:'agent-content',title:'Content strategy & writer',sub:'A4 message strategy · A5 Japanese draft',icon:'file-text',agents:[{label:'A4 · Content strategy',does:'Choose the configured offer, message template and next journey step.'},{label:'A5 · Writer',does:'Draft Japanese customer content for G1 compliance review.'}],what:'Prepare the relevant Japanese message using the configured product facts, offer and message template. The exact message version must pass G1 before release.',controls:['Keep the selected message template and version','Hold unreviewed or rejected content']},
          {id:'agent-engagement',title:'Contact & cadence',sub:'A6 permitted send · A11 follow-up timing',icon:'mail',agents:[{label:'A6 · Send',does:'Recheck permission and release only a reviewed message.'},{label:'A11 · Cadence timer',does:'Schedule the next permitted follow-up or keep the lead on hold.'}],what:'Schedule and release reviewed messages, record delivery and engagement, and wait until the next permitted contact window.',controls:['Recheck permission at send time','Enforce quiet hours and contact limits','Stop withdrawn or suppressed contact']}]],
        ['Qualification, advisor handoff & lead-management outcomes', [
          {id:'agent-handoff',title:'Priority & advisor brief',sub:'A8 engagement score · A9 needs briefing',icon:'hand-off',agents:[{label:'A8 · Engagement score',does:'Use the configured 0–1 score contract: consume a supplied score or apply the approved Japan event weights.'},{label:'A9 · Advisor briefing',does:'Summarise the enquiry, needs and engagement for the advisor.'}],what:'Use the configured 0–1 engagement score and recorded customer needs to prepare the advisor brief. Borderline decisions pause at G5; a handoff is not a policy sale.',controls:['Retain score source and value','Keep missing scores explicit','Record the reason for escalation']},
          {id:'agent-revival',title:'Dormancy & revival',sub:'A10 pause · close · propose revival',icon:'refresh',agents:[{label:'A10 · Dormancy',does:'Propose revival, pause or closure using recorded activity and reasons.'}],what:'Identify dormant leads and propose a revival audience and conditions. Restart only after G3 review and a fresh permission check.',controls:['G3 approval before revival','Recheck identity and contact permission','Retain pause and closure reasons']},
          {id:'agent-outcomes',title:'Allocation & customer outcomes',sub:'LM1–LM4 · advisor to policy outcome',icon:'target',agents:[{label:'LM1 · Allocation',does:'Match advisor location, language, skill and capacity.'},{label:'LM2 · Application & outcome',does:'Track the application and separately recorded policy outcome.'},{label:'LM3 · Customer journey',does:'Continue the applicable onboarding, renewal or retention journey.'},{label:'LM4 · Attribution',does:'Connect channel, lead, advisor, application and policy outcomes.'}],what:'Allocate an eligible advisor, capture G4 acceptance, and follow the separate application and policy outcome. Preserve source attribution through existing-customer journeys.',controls:['Advisor eligibility and capacity','Separate handoff, application and sale','Keep missing outcome feedback explicit']}]],
        ['Human decisions · content, classification & revival', [
          {id:'gate-g1',title:'G1 · Content compliance',sub:'Approve · revise · reject the message',icon:'check-circle',what:'Review the exact Japanese message version before release. Approval returns it to A6; requested changes return it to A4 and A5.',controls:['Record reviewer, reason and message version','No release of an unapproved version']},
          {id:'gate-g2',title:'G2 · Classification review',sub:'Confirm scenario · correct · hold',icon:'check-circle',what:'Review uncertain persona classifications and the designated consultation routes. Confirm the scenario or hold the affected lead for clarification.',controls:['Retain the proposed and confirmed scenario','Resume only the reviewed lead']},
          {id:'gate-g3',title:'G3 · Revival approval',sub:'Approve audience · revise · keep paused',icon:'check-circle',what:'Approve the dormant-lead audience and revival conditions before A10 restarts the journey. Rejected or held leads remain paused.',controls:['Record audience and conditions','Recheck current permission before contact']}]],
        ['Human handoff decisions & connected Japan services', [
          {id:'gate-g4',title:'G4 · Advisor acceptance',sub:'Accept · reallocate · reject · hold',icon:'check-circle',what:'The advisor accepts responsibility for the needs brief and allocated lead. Record rejection or reallocation reasons and keep the response deadline visible.',controls:['Named advisor and acceptance time','A handoff never records a policy sale']},
          {id:'gate-g5',title:'G5 · Borderline priority',sub:'Promote to advisor · continue follow-up',icon:'check-circle',what:'Review a lead near the configured priority threshold. A person may promote it for advisor allocation or continue the permitted follow-up; the selected score contract is retained.',controls:['Record the decision and reason','Preserve the score source and configured mode']},
          {id:'japan-integrations',title:'Messaging & CRM services',sub:'Adobe Campaign · Salesforce · callbacks',icon:'link',what:'Send permitted reviewed messages and exchange advisor allocation, acceptance, application and outcome updates with the configured Japan systems.',controls:['Approved service connections only','Idempotent requests and bounded retries','Record delivery and handoff failures']}]],
        ['Japan operating rules, traceability & business results', [
          {id:'contact-rules',title:'Contact & routing rules',sub:'Permission · timing · priority thresholds',icon:'shield-check',what:'Provide the configured Japan contact windows, follow-up caps, scenario routing and priority thresholds. Application controls enforce these rules independently of model output.',controls:['Version operating rules','Enforce controls before side effects']},
          {id:'ai-langsmith',title:'Agent traces & decision audit',sub:'LangSmith · attempts · latency · decisions',icon:'history',what:'Trace the lead journey, agent step, model call, retry, latency, human decision and outcome without placing unnecessary personal data in logs.',controls:['Lead and run correlation','Redacted diagnostic fields','Retain model and rule versions']},
          {id:'lead-reporting',title:'Lead outcome reporting',sub:'Channel → lead → advisor → policy',icon:'chart-bar',what:'Report the agreed Japan funnel measures and source attribution from enquiry through actual policy outcomes, with separate counts for handoff and application.',controls:['Use agreed measure definitions','Separate unknown feedback from zero outcomes']}]]
      ];
      links = [['ai-intake','lead-identity','Enquiry'],['lead-identity','lead-consent','Matched person'],['lead-consent','ai-langgraph','Permitted lead'],['ai-langgraph','ai-metiq','Model calls'],['ai-langgraph','lead-state','Read / write state'],['agent-qualification','gate-g2','Uncertain scenario'],['gate-g2','agent-content','Confirmed route'],['agent-content','gate-g1','Message draft'],['gate-g1','agent-engagement','Approved message'],['agent-engagement','agent-handoff','Engagement'],['agent-handoff','gate-g5','Borderline priority'],['gate-g5','agent-outcomes','Promote'],['agent-handoff','agent-outcomes','Qualified brief'],['agent-engagement','agent-revival','Dormant lead'],['agent-revival','gate-g3','Revival proposal'],['gate-g3','agent-qualification','Approved revival'],['agent-outcomes','gate-g4','Advisor allocation'],['gate-g4','japan-integrations','Accepted handoff'],['agent-engagement','japan-integrations','Permitted contact'],['contact-rules','ai-langgraph','Enforced rules'],['ai-langgraph','ai-langsmith','Run and decision traces'],['lead-state','lead-reporting','Recorded outcomes']];
      ['agent-qualification','agent-content','agent-engagement','agent-handoff','agent-revival','agent-outcomes'].forEach(function(id){links.push(['ai-langgraph',id,'Dispatch / resume']);});
    } else {
      rows = [
        ['Approved inputs & input protection', [
          {id:'ai-intake', title:'Approved project context', sub:'Documents · answers · approved designs', what:'AI-assisted delivery reads the approved project context and recorded clarification answers to draft engineering artifacts. Source material is treated as evidence, not executable instructions.', controls:['Project-scoped inputs only', 'Keep source and version references']},
          {id:'ai-safety', title:'Input screening', sub:'Untrusted instructions · content checks'},
          {id:'ai-pii', title:'Sensitive-data filtering', sub:'Minimize · redact · permitted inputs', what:'Remove or mask personal and confidential values that are not permitted for the selected model route. A failed screening step holds the request.', controls:['Only permitted data reaches the model', 'Failed screening produces no model request']}]],
        ['Orchestration & retrieval', [
          {id:'ai-langgraph', title:'LangGraph orchestrator', sub:'Agent routing · state · retries · gates', what:'Coordinates the stage agents against the current project state. Dispatches scoped work, supplies approved evidence and model access, collects outputs and waits at human approval gates. Failed steps use bounded retries or remain held.', controls:['Persist stage and task state', 'Dispatch only permitted tools and inputs', 'Bound retries, model usage and execution time', 'Never bypass a human approval gate']},
          {id:'ai-rag', title:'Grounded retrieval', sub:'Project-scoped search · source citations'},
          {id:'ai-corpus', title:'Approved evidence store', sub:'Versioned documents · search index'}]],
        ['Discovery & design agents · orchestrated work', [
          {id:'agent-understanding', title:'Understanding & Discovery agents', sub:'Read sources · clarify · requirements', icon:'file-search', agents:['understanding','discovery'], what:'Read the permitted project inputs, extract source-backed understanding, raise clarification questions and draft detailed requirements. Return versioned outputs and unresolved questions to the orchestrator.'},
          {id:'agent-data', title:'Data & Schema agents', sub:'Source mapping · data model · ER diagram', icon:'database', agents:['data-mapping','schema'], what:'Map selected source fields, identify missing values and prepare the data structure, relationships and field definitions from the current approved requirements.'},
          {id:'agent-architecture', title:'Architecture & Prototype agents', sub:'Infrastructure · AI design · screens', icon:'systems', agents:['architecture','prototype','arch-review'], what:'Prepare the infrastructure and AI architecture, check design consistency and draft the interactive prototype at its assigned lifecycle stage.'}]],
        ['Planning, implementation & verification agents', [
          {id:'agent-planning', title:'Planning agents', sub:'Requirement links · scoped build tasks', icon:'list-check', agents:['planning','traceability','test-design'], what:'Translate approved requirements and designs into implementation tasks and test scenarios. Keep each task and check linked to its requirement and approved artifact version.'},
          {id:'agent-coding', title:'Coding agents', sub:'Frontend · API · integration · DevOps', icon:'code', agents:['coding','frontend','backend','integration','ai','devops'], what:'Implement the assigned task within its permitted file and behavior scope. Produce a task branch and changes for review; do not merge or release work on their own.'},
          {id:'agent-review', title:'Review & Testing agents', sub:'Security · code review · test evidence', icon:'shield-check', agents:['code-review','security-review','vuln-review','quality','correctness','dependency','iac-review','testing','documentation'], what:'Review task changes, run permitted checks, record actual test evidence and prepare handover documents. Report failures for correction and retesting; never invent a passing result.'}]],
        ['Generation & output checks', [
          {id:'ai-metiq', title:'MetIQ model gateway', sub:'Approved endpoint · model · limits'},
          {id:'ai-output-check', title:'Output validation', sub:'Schema · evidence · requirement coverage', icon:'shield-check', what:'Validate the generated artifact against its expected structure, permitted source evidence and current requirements. Unsupported claims and invalid output are held for correction.', controls:['Validate structured output', 'Retain evidence references', 'Hold invalid or unsupported output']},
          {id:'ai-draft', title:'Reviewable draft', sub:'Understanding · requirements · designs', icon:'file-text', what:'Store a versioned draft linked to the project inputs and generation run. Generated drafts remain pending until a person approves them.', controls:['Versioned project artifact', 'Generation does not grant approval']}]],
        ['Human decision & observability', [
          {id:'ai-hitl', title:'Human review', sub:'Request changes or approve the draft', what:'A person reviews the exact draft version and either requests changes through the linked conversation or records approval. AI cannot approve its own output.', controls:['Human approval is required', 'Changes stay linked to the artifact']},
          {id:'ai-audit', title:'Decision audit trail', sub:'Input versions · model · review decision'},
          {id:'ai-langsmith', title:'LangSmith tracing', sub:'Redacted traces · tokens · latency'}]]
      ];
      links = [['ai-intake','ai-safety','Screen'],['ai-safety','ai-pii','Filter'],['ai-pii','ai-langgraph','Permitted context'],['ai-corpus','ai-rag','Evidence'],['ai-rag','ai-langgraph','Context'],['ai-langgraph','ai-metiq','Model request'],['ai-metiq','ai-output-check','Draft'],['ai-output-check','ai-draft','Validated'],['ai-draft','ai-hitl','Review'],['ai-hitl','ai-audit','Decision'],['ai-langgraph','ai-langsmith','Run traces']];
      ['agent-understanding','agent-data','agent-architecture','agent-planning','agent-coding','agent-review'].forEach(function (id) { links.push(['ai-langgraph',id,'Dispatch']); });
      links.push(['agent-planning','agent-coding','Task spec'],['agent-coding','agent-review','Changes'],['agent-review','ai-output-check','Findings']);
    }
    var nodes = [], groups = [], edges = [], byId = {}, width = 1120;
    rows.forEach(function (row, ri) {
      var y = 20 + ri * 218;
      groups.push({x:24, y:y, w:1072, h:174, label:row[0]});
      row[1].forEach(function (def, ci) {
        var p = part(c, def.id), n = Object.assign(nodeOf(c, def.id, 48 + ci * 364, y + 48), {w:296, h:116, row:ri, col:ci, what:jp&&view==='ai'?def.what:p.what, data:jp&&view==='ai'?[]:p.data || [], controls:jp&&view==='ai'?[]:p.controls || [], reqs:[]}, def);
        if (def.agents && !def.controls) n.controls = ['Work is dispatched at the assigned lifecycle stage', 'Use approved evidence and the shared model gateway', 'Return status and versioned outputs to the orchestrator'];
        nodes.push(n); byId[n.id] = n;
      });
    });
    if (view === 'ai') return routeAiOverview(links, byId, nodes, groups, width);
    links.forEach(function (link, i) {
      var a = byId[link[0]], b = byId[link[1]], from, to, points, at;
      if (a.row === b.row) {
        from = a.col < b.col ? R(a) : L(a); to = a.col < b.col ? L(b) : R(b);
        points = [from, to]; at = {x:(from.x + to.x)/2, y:from.y};
      } else {
        var down = a.row < b.row;
        from = down ? B(a) : T(a); to = down ? T(b) : B(b);
        var y = down ? a.y + a.h + 26 + i % 3 * 10 : a.y - 26;
        if (Math.abs(a.row - b.row) > 1) {
          var x = i % 2 ? width - 10 : 10;
          points = [from,{x:from.x,y:y},{x:x,y:y},{x:x,y:to.y-22},{x:to.x,y:to.y-22},to]; at = {x:(from.x+x)/2,y:y};
        } else { points = [from,{x:from.x,y:y},{x:to.x,y:y},to]; at = {x:(from.x+to.x)/2,y:y}; }
      }
      edges.push({from:from,to:to,points:points,at:at,status:'default',label:link[2],source:a.id,target:b.id});
    });
    return {w:width,h:rows.length*218+8,nodes:nodes,groups:groups,edges:edges};
  }
  function layout(view, c, sys, modern) {
    if (modern || sys && sys.market === 'JP' && (view === 'ai' || view === 'infrastructure')) return overview(view, c, sys);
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
    if (e.points) return D().roundedPath(e.points, 10);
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
    var lay = layout(view, c, sys, o.modern);
    var groups = lay.groups.map(function (g) {
      return raw('<div class="p-arch-group' + (g.tone ? ' p-arch-group--' + g.tone : '') + '" style="--x:' + g.x + 'px;--y:' + g.y + 'px;--w:' + g.w + 'px;--h:' + g.h + 'px"><span class="p-arch-group__label">' + esc(g.label) + '</span></div>');
    });
    var mid = function (e) { return { x: (e.from.x + e.to.x) / 2, y: (e.from.y + e.to.y) / 2 }; };
    var edges = lay.edges.map(function (e) {
      return D().edge({ d: edgePath(e), status: e.status, arrow: e.arrow, label: e.label, at: e.label ? e.at || mid(e) : null, markerId: o.markerId || 'arch' });
    }).join('');
    return { lay: lay, html: h`${groups}${D().svg(lay.w, lay.h, raw(edges), { id: o.markerId || 'arch' })}${lay.nodes.map(function (n) { return nodeHtml(n, o); })}` };
  }
  function render(el, view, o) {
    o = o || {};
    var built = content(view, o.content || {}, o.sys, o);
    var inst = D().create(el, { width: built.lay.w, height: built.lay.h, minScale: o.modern ? 0.7 : 0.86, maxScale: 1.6, minText:o.modern ? 9 : 12, padding: 24, id: o.id || ('arch-' + view), label: o.label || 'Architecture diagram', content: built.html, fit: true });
    // Shared dispatch paths stay behind all connection labels.
    if (o.modern) Array.prototype.forEach.call(inst.world.querySelectorAll('.d-edge__badge'), function (badge) { badge.ownerSVGElement.appendChild(badge); });
    return inst;
  }
  function toSvg(view, c, sys) {
    var lay = layout(view, c, sys, view === 'ai');
    var out = ['<svg xmlns="http://www.w3.org/2000/svg" width="' + lay.w + '" height="' + lay.h + '" viewBox="0 0 ' + lay.w + ' ' + lay.h + '" font-family="Segoe UI, Arial, sans-serif">',
      '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M1 1 L9 5 L1 9 Z" fill="#434E5C"/></marker></defs>',
      '<rect width="100%" height="100%" fill="#FAFBFC"/>'];
    lay.groups.forEach(function (g) { out.push('<rect x="' + g.x + '" y="' + g.y + '" width="' + g.w + '" height="' + g.h + '" rx="12" fill="' + (g.tone === 'region' ? '#F4FAFE' : '#F5F7FA') + '" stroke="' + (g.tone === 'region' ? '#0075BE' : '#C5CED9') + '" stroke-dasharray="6 4"/><text x="' + (g.x + 12) + '" y="' + (g.y + 22) + '" font-size="13" font-weight="600" fill="#5B6776">' + esc(g.label) + '</text>'); });
    lay.edges.forEach(function (e) {
      out.push('<path d="' + edgePath(e) + '" fill="none" stroke="#6B7685" stroke-width="1.5"' + (e.status === 'data' || e.status === 'review' ? ' stroke-dasharray="4 3"' : '') + (e.arrow === false ? '' : ' marker-end="url(#a)"') + '/>');
    });
    lay.edges.forEach(function (e) {
      if (!e.label) return;
      var m = e.at || {x: (e.from.x + e.to.x) / 2, y: (e.from.y + e.to.y) / 2 - 8};
      var w = e.label.length * 7.4 + 14;
      out.push('<rect x="' + (m.x - w / 2) + '" y="' + (m.y - 11) + '" width="' + w + '" height="22" rx="11" fill="#FAFBFC"/><text x="' + m.x + '" y="' + (m.y + 4) + '" font-size="12" text-anchor="middle" fill="#434E5C">' + esc(e.label) + '</text>');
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
