/* AIAE Lead Management — core namespace.
 * Sections 1–4 (util, bus, registries, stage registry) were written by the orchestrator and are part of the
 * build contract (docs/CONTRACT.md §2–4): extend, do not change their signatures.
 * Section 5 (store, nav, actions, boot, selftest) is implemented by package A1. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  AIAE.version = '2.0.0';

  /* ---------------------------------------------------------------- 1. util */
  function SafeHTML(str) { this.__html = String(str); }
  SafeHTML.prototype.toString = function () { return this.__html; };
  SafeHTML.prototype.valueOf = function () { return this.__html; };

  var ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  // Display terminology consistently while keeping saved answers and route identifiers intact.
  function brandText(value) {
    var text = String(value);
    // Structured approval bases and action options must round-trip without display edits.
    if (/^[{\[]/.test(text.trim())) { try { JSON.parse(text); return text; } catch (e) { /* Display text, not JSON. */ } }
    // Keep route IDs, source filenames and stored record keys unchanged.
    if (!/\s/.test(text) && text === text.toLowerCase()) return text;
    // Format market copy without changing the saved workspace or source identifiers.
    text = text.replace(/\bJapan\s+(?:[·:]\s*)?(?=Digital Sales\b)|\bJapan\s+(?=(?:Lead Management|Brochure|Consultation)\b)/gi, '')
      .replace(/(?<![\w/._-])Japan(?![\w/_-]|\.[a-z]{2,4}\b)/gi, function (word, at) {
        if (text.trim().toLowerCase() === 'japan') return word;
        return word === word.toUpperCase() ? 'LOCAL' : at === 0 ? 'Local' : 'local';
      }).replace(/\bJapan-(approved|specific|only)\b/gi, 'local-$1');
    return text.replace(/(?<![a-z0-9_\/-])(?:lead[ \t-]+)?nurtur(?:ing|es|ed|e)(?![a-z0-9_\/-])/gi, function(word, offset) {
      var replacement = /es$/i.test(word) ? 'manages' : /ed$/i.test(word) ? 'managed' : /^nurture$/i.test(word) && /^\s+(?:them|leads|consented|senior|newsletter|customers)\b/i.test(text.slice(offset + word.length)) ? 'manage' : 'lead management';
      return word === word.toUpperCase() ? replacement.toUpperCase() : /^[A-Z]/.test(word) ? replacement.replace(/\b[a-z]/g,function(letter){return letter.toUpperCase();}) : replacement;
    });
  }
  function escapeLiteral(v) {
    return v == null ? '' : String(v).replace(/[&<>"']/g, function (c) { return ESC[c]; });
  }
  function esc(v) { return v == null ? '' : escapeLiteral(brandText(v)); }
  function interp(v) {
    if (v === null || v === undefined || v === false || v === true) return '';
    if (v instanceof SafeHTML) return v.__html;
    if (Array.isArray(v)) return v.map(interp).join('');
    if (typeof v === 'number') return String(v);
    return esc(v);
  }
  function html(strings) {
    var out = strings[0];
    for (var i = 1; i < arguments.length; i++) out += interp(arguments[i]) + strings[i];
    return new SafeHTML(out);
  }
  function raw(str) { return str instanceof SafeHTML ? str : new SafeHTML(str === null || str === undefined ? '' : str); }

  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var TZ = { JP: { tz: 'Asia/Tokyo', label: 'JST' }, IN: { tz: 'Asia/Kolkata', label: 'IST' } };
  function partsIn(ts, market) {
    var d = new Date(ts);
    var tz = TZ[market] && TZ[market].tz;
    try {
      var f = new Intl.DateTimeFormat('en-GB', { timeZone: tz, year: 'numeric', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false });
      var p = {};
      f.formatToParts(d).forEach(function (x) { p[x.type] = x.value; });
      return { y: +p.year, m: +p.month - 1, d: +p.day, hh: p.hour === '24' ? '00' : p.hour, mm: p.minute };
    } catch (e) {
      return { y: d.getFullYear(), m: d.getMonth(), d: d.getDate(), hh: String(d.getHours()).padStart(2, '0'), mm: String(d.getMinutes()).padStart(2, '0') };
    }
  }
  function hasDate(ts) { return ts !== null && ts !== undefined && ts !== '' && Number.isFinite(new Date(ts).getTime()); }
  function fmtDate(ts, market) { if (!hasDate(ts)) return ''; var p = partsIn(ts, market || 'JP'); return p.d + ' ' + MONTHS[p.m] + ' ' + p.y; }
  function fmtTime(ts, market) { if (!hasDate(ts)) return ''; var m = market || 'JP'; var p = partsIn(ts, m); return p.hh + ':' + p.mm + ' ' + (TZ[m] ? TZ[m].label : ''); }
  function fmtDateTime(ts, market) { return hasDate(ts) ? fmtDate(ts, market) + ' · ' + fmtTime(ts, market) : ''; }
  function relTime(ts) {
    var diff = Date.now() - ts;
    if (diff < 60e3) return 'just now';
    if (diff < 3600e3) return Math.round(diff / 60e3) + ' min ago';
    if (diff < 86400e3) return Math.round(diff / 3600e3) + 'h ago';
    if (diff < 2 * 86400e3) return 'yesterday';
    if (diff < 7 * 86400e3) return Math.round(diff / 86400e3) + ' days ago';
    var d = new Date(ts); return d.getDate() + ' ' + MONTHS[d.getMonth()];
  }
  var uidCounter = 0;
  AIAE.util = {
    SafeHTML: SafeHTML, esc: esc, escapeLiteral: escapeLiteral, html: html, raw: raw,
    displayText: brandText,
    isSafe: function (x) { return x instanceof SafeHTML; },
    uid: function (prefix) { uidCounter += 1; return (prefix || 'id') + '-' + Date.now().toString(36) + '-' + uidCounter.toString(36); },
    clone: function (o) { return o === undefined ? undefined : JSON.parse(JSON.stringify(o)); },
    clamp: function (n, a, b) { return Math.max(a, Math.min(b, n)); },
    pct: function (done, total) { return total ? Math.round((done / total) * 100) : 0; },
    plural: function (n, word, pluralWord) { return n + ' ' + (n === 1 ? word : (pluralWord || word + 's')); },
    debounce: function (fn, ms) { var t; return function () { var a = arguments, c = this; clearTimeout(t); t = setTimeout(function () { fn.apply(c, a); }, ms); }; },
    fmtDate: fmtDate, fmtTime: fmtTime, fmtDateTime: fmtDateTime, relTime: relTime,
    tzLabel: function (market) { return TZ[market] ? TZ[market].label : ''; },
    now: function () { return Date.now(); },
    qs: function (sel, root) { return (root || document).querySelector(sel); },
    qsa: function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  };

  /* ---------------------------------------------------------------- 2. event bus */
  var handlers = {};
  AIAE.bus = {
    on: function (evt, fn) { (handlers[evt] = handlers[evt] || []).push(fn); },
    off: function (evt, fn) { handlers[evt] = (handlers[evt] || []).filter(function (h) { return h !== fn; }); },
    emit: function (evt, payload) {
      (handlers[evt] || []).slice().forEach(function (h) {
        try { h(payload); } catch (e) { console.error('AIAE bus handler failed for ' + evt, e); }
      });
    }
  };

  /* ---------------------------------------------------------------- 3. registries */
  var R = AIAE.registry = {
    markets: {}, people: {}, workspaces: {}, agents: {}, glossary: [], systemSeeds: {}, templates: {},
    documents: {}, content: {}, stageInit: {}, checkpointHooks: {}, gateHooks: {}, jobDefs: {}, tourSteps: [], coach: {}, assistant: {}, pages: {}
  };
  function deepMerge(a, b) {
    if (b === undefined) return a;
    if (Array.isArray(b) || typeof b !== 'object' || b === null) return b;
    var out = (a && typeof a === 'object' && !Array.isArray(a)) ? Object.assign({}, a) : {};
    Object.keys(b).forEach(function (k) { out[k] = deepMerge(out[k], b[k]); });
    return out;
  }
  AIAE.util.deepMerge = deepMerge;
  AIAE.defineMarket = function (code, obj) { R.markets[code] = Object.assign({ code: code }, obj); };
  AIAE.definePeople = function (arr) { arr.forEach(function (p) { R.people[p.id] = p; }); };
  AIAE.defineWorkspaces = function (arr) { arr.forEach(function (w) { R.workspaces[w.id] = w; }); };
  AIAE.defineAgents = function (obj) { Object.assign(R.agents, obj); };
  AIAE.defineGlossary = function (arr) { R.glossary = R.glossary.concat(arr); };
  AIAE.defineSystemSeed = function (spine) { R.systemSeeds[spine.id] = spine; };
  AIAE.defineTemplate = function (tpl) { R.templates[tpl.id] = tpl; };
  AIAE.defineDocuments = function (arr) { arr.forEach(function (d) { R.documents[d.id] = d; }); };
  AIAE.defineContent = function (ref, stageKey, obj) {
    R.content[ref] = R.content[ref] || {};
    R.content[ref][stageKey] = deepMerge(R.content[ref][stageKey], obj);
  };
  AIAE.content = function (sys, stageKey) {
    if (!sys) return {};
    var baseRef = sys.market === 'IN' ? 'in-common' : 'jp-newsletter';
    var out = deepMerge({}, (R.content[baseRef] || {})[stageKey] || {});
    if (sys.contentRef && sys.contentRef !== baseRef) out = deepMerge(out, (R.content[sys.contentRef] || {})[stageKey] || {});
    if (sys.id !== baseRef && sys.id !== sys.contentRef) out = deepMerge(out, (R.content[sys.id] || {})[stageKey] || {});
    if (stageKey === 'context' && AIAE.contextKit && AIAE.contextKit.understanding) out = AIAE.contextKit.understanding(sys, out);
    return out;
  };
  AIAE.defineStageInit = function (stageKey, fn) { R.stageInit[stageKey] = fn; };
  AIAE.onCheckpoint = function (id, fn) { (R.checkpointHooks[id] = R.checkpointHooks[id] || []).push(fn); };
  /* fn(sys, gateKey, t) runs once a gate becomes approved (live approval and non-fixture replay); fixtures use a checkpoint hook. */
  AIAE.onGateApproved = function (gateKey, fn) { (R.gateHooks[gateKey] = R.gateHooks[gateKey] || []).push(fn); };
  AIAE.defineJob = function (key, def) { R.jobDefs[key] = def; };   // simulated agent job definition (jobs.js runs it)
  AIAE.defineTourSteps = function (arr) { R.tourSteps = arr.slice(); };
  AIAE.defineCoach = function (obj) { Object.assign(R.coach, obj); };
  AIAE.defineAssistant = function (obj) { R.assistant = deepMerge(R.assistant, obj); };
  AIAE.page = function (key, def) { def.key = key; R.pages[key] = def; };
  AIAE.market = function (code) { return R.markets[code] || null; };
  AIAE.person = function (id) {
    return R.people[id] || AIAE.workspaceAccess?.localUsers(state?.session).find(function (member) { return member.userId === id; })?.account.person || null;
  };
  // Temporary prototype policy; assignments remain available for the later restricted workflow.
  AIAE.prototypeApprovalsOpen = true;
  AIAE.repositoryBaselineRequired = false;
  AIAE.canApproveAs = function (id, assigned) { return !!AIAE.person(id) && (AIAE.prototypeApprovalsOpen || [].concat(assigned || []).indexOf(id) >= 0); };
  AIAE.workspace = function (id) { return R.workspaces[id] || null; };
  AIAE.document = function (id) { return R.documents[id] || null; };

  /* ---------------------------------------------------------------- 4. stage & route registry */
  AIAE.stages = [
    { key: 'context', label: 'Context', page: 'context', gate: 'context', group: 'Discover',
      views: [{ key: 'conversation', label: 'Clarification questions' }, { key: 'analysis', label: 'Review' }] },
    { key: 'requirements', label: 'Requirements', page: 'requirements', gate: 'requirements', group: 'Discover',
      views: [{ key: 'review', label: 'Review & approve' }] },
    { key: 'data', label: 'Data Design', page: 'data', gate: 'data', group: 'Discover',
      views: [{ key: 'mapping', label: 'Field mapping' }, { key: 'model', label: 'ER Diagram' }, { key: 'flow', label: 'Business flow' }] },
    { key: 'design', label: 'Solution Design', page: 'design', gate: 'design', group: 'Design & plan',
      views: [{ key: 'architecture', label: 'Architecture & approval' }] },
    { key: 'cases', label: 'Test Cases', page: 'cases', gate: 'testCases', group: 'Design & plan', views: [{key:'cases',label:'Generate, review & approve'}] },
    { key: 'synthetic', label: 'Synthetic Data', page: 'synthetic-data', gate: 'synthetic', group: 'Design & plan', views: [{key:'data',label:'Dataset'}] },
    { key: 'prototype', label: 'Interactive preview', page: 'interactive-prototype', gate: 'preview', group: 'Design & plan', views: [{key:'prototype',label:'Preview & Approval'}] },
    { key: 'plan', label: 'Build Plan', page: 'plan', gate: 'plan', group: 'Build & test',
      views: [{ key: 'plan', label: 'Build Plan' }] },
    { key: 'build', label: 'Build', page: 'build', gate: 'code', group: 'Build & test',
      views: [{ key: 'build', label: 'Tasks' }] },
    { key: 'test', label: 'Application Testing & Handover', page: 'test', gate: 'uatRelease', group: 'Build & test',
      views: [{ key: 'final', label: 'Application testing' }, { key: 'handover', label: 'Business Sign-Off' }] },
    { key: 'golive', label: 'Handover', page: 'go-live', gate: 'golive', group: 'Release',
      views: [{ key: 'readiness', label: 'Handover' }] },
    { key: 'enterprise', label: 'MetLife delivery', page: 'enterprise', gate: 'enterprise', group: 'Release',
      views: [{ key: 'delivery', label: 'MetLife delivery' }] },
    { key: 'uat', label: 'MetLife SIT and UAT', page: 'uat', gate: 'uat', group: 'MetLife reference',
      views: [{ key: 'testing', label: 'Results return' }] },
    { key: 'acceptance', label: 'Acceptance', page: 'acceptance', gate: 'acceptance', group: 'Release',
      views: [{ key: 'decision', label: 'Acceptance' }] },
    { key: 'monitor', label: 'Monitor', page: 'operations', gate: null, group: 'Monitor',
      views: [{ key: 'connections', label: 'Connections' }, { key: 'overview', label: 'Overview' }, { key: 'health', label: 'System health' }, { key: 'campaigns', label: 'Campaign performance' }] }
  ];
  /* The project lifecycle ends with the handover pack and Business UAT sheet. */
  AIAE.aiaeStages = function () { return AIAE.stages.slice(0, AIAE.stages.findIndex(function (st) { return st.key === 'test'; }) + 1); };
  AIAE.PAGES = {
    index: { title: 'Sign in', views: [{ key: 'sign-in', label: 'Sign in' }] },
    systems: { title: 'My projects' },
    'new-system': { title: 'New lead management system', steps: [{ key: 'prepare', label: 'Prepare before you start' }, { key: 'start', label: 'Inputs' }, { key: 'people', label: 'Approvers' }, { key: 'repository', label: 'Repository' }] },
    system: { title: 'System overview', views: [{ key: 'overview', label: 'Overview' }, { key: 'settings', label: 'Settings' }, { key: 'audit', label: 'Audit logs' }, { key: 'logs', label: 'AI recommendations' }] },
    workspace: { title: 'Workspace settings' },
    approvals: { title: 'Approvals' },
    admin: { title: 'Conversations' },
    budget: { title: 'Time & budget removed' },
    boards: { title: 'Work tracking retired', views: [{ key: 'board', label: 'Retired' }, { key: 'work-items', label: 'Retired' }] },
    change: { title: 'Change', views: [{ key: 'scope', label: 'Scope' }, { key: 'build-test', label: 'Build and test' }, { key: 'user-check', label: 'User check' }, { key: 'release', label: 'Release' }] },
    prototype: { title: 'Prototype', shell: false },
    improvements: { title: 'AI recommendations', views: [{key:'technical',label:'Technical logs'}, {key:'business',label:'Business logs'}] }
  };
  AIAE.PAGE_KEYS = ['index', 'systems', 'new-system', 'system', 'workspace', 'approvals', 'admin', 'boards', 'context', 'requirements', 'data', 'cases', 'interactive-prototype', 'synthetic-data',
    'design', 'plan', 'budget', 'build', 'test', 'go-live', 'enterprise', 'uat', 'acceptance', 'operations', 'change', 'prototype', 'improvements'];
  AIAE.STAGE_WEIGHTS = { context: 10, requirements: 8, data: 12, design: 12, cases: 8, prototype: 8, synthetic: 8, plan: 8, build: 12, test: 14, golive: 4, enterprise: 6, uat: 10, acceptance: 6 };
  AIAE.MILESTONES = {
    context: [['requiredCovered', 30, 'Required documents covered'], ['analysisDone', 10, 'Analysis finished'], ['questionsResolved', 30, 'Questions answered'], ['documentsChecked', 20, 'AI documents checked']],
    requirements: [['generated', 20, 'Requirements prepared'], ['reviewed', 40, 'Requirements reviewed'], ['questionsResolved', 30, 'Open questions resolved']],
    data: [['sourcesConfirmed', 10, 'Sources confirmed'], ['fieldsMapped', 15, 'Required fields mapped'], ['conflictsResolved', 10, 'Conflicts resolved'], ['mappingApproved', 15, 'Field mapping approved'],
      ['protectionChecked', 10, 'Protection items checked'], ['erApproved', 15, 'ER diagram approved'], ['flowApproved', 15, 'Business flow approved']],
    design: [['architectureReady', 20, 'Architecture ready'], ['commentsResolved', 10, 'Comments resolved'], ['coverage', 20, 'Requirement coverage'], ['systemApproved', 20, 'System and infrastructure architecture approved'], ['aiApproved', 20, 'AI architecture approved']],
    cases: [['drafted', 45, 'Cases drafted'], ['reviewed', 45, 'Cases reviewed']],
    prototype: [['created', 45, 'Interactive prototype created'], ['reviewed', 45, 'Prototype reviewed']],
    synthetic: [['prepared', 40, 'Dataset prepared'], ['validated', 50, 'ER constraints validated']],
    plan: [['planCreated', 90, 'Build plan created']],
    budget: [['estimateReviewed', 90, 'Time and budget estimate reviewed']],
    build: [['sandboxReady', 20, 'Sandbox ready'], ['built', 40, 'Tasks coded'], ['checksPassed', 30, 'Task checks passed']],
    test: [['scenariosRun', 30, 'Task tests run'], ['scenariosPassed', 20, 'Task tests passed'], ['issuesResolved', 10, 'Issues resolved'], ['finalChecks', 30, 'Final system tests passed']],
    uat: [['appSetUp', 20, 'Test app set up'], ['scenariosAccepted', 50, 'Scenarios accepted'], ['issuesClosed', 20, 'Issues closed']],
    golive: [['readiness', 90, 'Readiness items done']],
    enterprise: [['enterprisePr', 30, 'MetLife PR checks passed'], ['enterpriseCi', 30, 'MetLife CI image built and scanned'], ['uatDeployed', 30, 'Deployed to the MetLife UAT environment']],
    acceptance: [['evidenceReviewed', 90, 'Evidence and UAT results reviewed']]
  };
  AIAE.GATES = {
    context: { label: 'Context package', roles: ['dataOwner'], stage: 'context' },
    repoBaseline: { label: 'Repository baseline', roles: ['prReviewer', 'techLead'], stage: 'context', substage: true, page: 'context' },
    /* v2.2 02: business scope and technical feasibility are independent decisions. */
    requirements: { label: 'Requirements', roles: ['businessOwner', 'techLead'], stage: 'requirements' },
    data: { label: 'Data design', roles: ['businessOwner', 'dataOwner'], stage: 'data' },
    /* Flow stage 6: after the database design is agreed, the QA Lead approves the cases and expected results and the Business Owner confirms the outcomes. Locks the cases. */
    testCases: { label: 'Test and UAT cases', roles: ['qaLead', 'businessOwner'], stage: 'cases', page: 'cases' },
    design: { label: 'Design', roles: ['designReviewers'], stage: 'design' },
    /* v2.2 04c: MetLife registration and the ARB decision on the versioned SAD. Holds the Design stage open and blocks Plan. */
    arb: { label: 'Registration and ARB', roles: ['governanceOwner'], stage: 'design', substage: true, page: 'design' },
    plan: { label: 'Build Plan', roles: ['designReviewers'], stage: 'plan' },
    budget: { label: 'Retired budget record', roles: [], stage: 'plan', retired: true, substage: true },
    /* v2.2 06b/06c: the deployed prototype preview (a container build) is accepted by the Business Product Owner before coding. */
    preview: { label: 'Interactive preview', roles: ['businessOwner'], stage: 'prototype', page: 'interactive-prototype' },
    synthetic: { label: 'Synthetic Data', roles: ['qaLead'], stage: 'synthetic', page: 'synthetic-data' },
    code: { label: 'Build task checks', roles: [], stage: 'build', auto: true },
    uatRelease: { label: 'Final test evidence', roles: ['businessOwner', 'uatTech'], stage: 'test' },
    golive: { label: 'Business Sign-Off', roles: ['deploymentOwner', 'uatTech'], stage: 'test', substage: true, closesStage: true, page: 'test' },
    enterprise: { label: 'MetLife UAT deployment', roles: ['deploymentOwner', 'securityOwner'], stage: 'enterprise' },
    uat: { label: 'User testing sign-off', roles: ['uatTech', 'uatBiz'], stage: 'uat' },
    acceptance: { label: 'POC acceptance', roles: ['businessOwner', 'uatBiz'], stage: 'acceptance' }
  };
  /* Sign-off milestones: each is set when its own artifact is approved, and cleared again when the stage is reopened. */
  AIAE.SIGNOFF_MILESTONES = { build: ['checksPassed'], data: ['mappingApproved', 'flowApproved', 'erApproved'], design: ['systemApproved', 'aiApproved'] };
  AIAE.GATE_ORDER = ['context', 'repoBaseline', 'requirements', 'data', 'design', 'testCases', 'synthetic', 'preview', 'plan', 'code', 'uatRelease', 'golive', 'enterprise', 'uat', 'acceptance'];
  AIAE.CHECKPOINTS = [
    'setup.created',
    'context.analysing', 'context.ready', 'context.questions', 'context.answered', 'context.documents', 'context.approved',
    'requirements.review', 'requirements.approved',
    'data.sources', 'data.mapping', 'data.model', 'data.approved', 'data.cases',
    'design.ready', 'design.running', 'design.done', 'design.approved',
    'synthetic.review', 'synthetic.approved', 'prototype.approved',
    'plan.ready', 'plan.running', 'plan.review', 'plan.approved',
    'budget.review', 'budget.approved',
    'build.provisioning', 'build.sandboxReady', 'build.running', 'build.review', 'build.approved',
    'build.sandboxBuilt', 'build.sampleDataReady',
    'test.running', 'test.issue', 'test.fixed', 'test.evidence', 'test.approved',
    'golive.readiness', 'golive.confirm', 'golive.done',
    'enterprise.review', 'enterprise.deployed',
    'uat.release', 'uat.deploying', 'uat.testing', 'uat.ready', 'uat.signedoff',
    'acceptance.review', 'acceptance.approved',
    'change.scope', 'change.building', 'change.ready', 'change.released'
  ];
  AIAE.stage = function (key) { return AIAE.stages.filter(function (s) { return s.key === key; })[0] || null; };
  AIAE.stageByPage = function (pageKey) { return AIAE.stages.filter(function (s) { return s.page === pageKey; })[0] || null; };
  AIAE.stageLabel = function (stage, market) {
    var s = typeof stage === 'string' ? AIAE.stage(stage) : stage;
    if (!s) return '';
    return (s.labelByMarket && market && s.labelByMarket[market]) || s.label;
  };
  AIAE.routeTitle = function (pageKey, viewKey, sys) {
    if (pageKey === 'systems') return 'My projects';
    if (pageKey === 'new-system' && viewKey === 'prepare') return 'Prepare before you start';
    if (pageKey === 'new-system' && viewKey === 'start') return 'New project';
    if (pageKey === 'new-system' && viewKey === 'people') return 'Reviewers and contacts';
    if (pageKey === 'new-system' && viewKey === 'repository') return 'Repository';
    if (pageKey === 'context' && viewKey === 'conversation') return 'Clarification questions';
    if (pageKey === 'context' && viewKey === 'analysis') return 'Review';
    if (pageKey === 'context' && viewKey === 'package') return 'Context package';
    var st = AIAE.stageByPage(pageKey);
    var views = st ? st.views : ((AIAE.PAGES[pageKey] || {}).views || (AIAE.PAGES[pageKey] || {}).steps || []);
    var v = views.filter(function (x) { return x.key === viewKey; })[0];
    var title = v ? v.label : (st ? AIAE.stageLabel(st, sys && sys.market) : ((AIAE.PAGES[pageKey] || {}).title || 'AIAE Lead Management'));
    return title;
  };
  AIAE.documentTitle = function (pageKey, viewKey, sys) {
    var parts = [AIAE.routeTitle(pageKey, viewKey, sys)];
    if (sys && sys.shortName) parts.push(sys.shortName);
    parts.push(pageKey === 'index' || pageKey === 'systems' || pageKey === 'new-system' || (pageKey === 'context' && (viewKey === 'conversation' || viewKey === 'analysis' || viewKey === 'package')) ? 'AIAE Lead Management' : 'AIAE Lead Management');
    return brandText(parts.join(' · '));
  };

  /* ---------------------------------------------------------------- 5. store, nav, actions, boot, selftest
   * Implemented by package A1 below this line (see docs/CONTRACT.md and docs/design/design_implementation.md §3). */
  /* ================================================================ 5a. error collector (installed at core load)
   * AIAE.selftest().errors reports anything caught here: script errors, failed resource loads, unhandled rejections. */
  var U = AIAE.util;
  var collectedErrors = [];
  AIAE._errors = collectedErrors;
  window.addEventListener('error', function (e) {
    var t = e && e.target;
    if (t && t !== window && (t.src || t.href)) { collectedErrors.push('Failed to load ' + (t.src || t.href)); return; }
    var where = e && e.filename ? ' @ ' + String(e.filename).split('/').pop() + ':' + e.lineno : '';
    collectedErrors.push(((e && e.message) || 'Script error') + where);
  }, true);
  window.addEventListener('unhandledrejection', function (e) {
    var r = e && e.reason;
    collectedErrors.push('Unhandled promise rejection: ' + ((r && (r.message || r.stack)) || String(r)));
  });

  /* ================================================================ 5b. constants */
  /* The page list is owned by §4 (AIAE.PAGE_KEYS); the fallback only matters if §4 ever drops it. */
  var PAGE_KEYS = AIAE.PAGE_KEYS || ['index', 'systems', 'new-system', 'system', 'workspace', 'approvals', 'admin', 'boards', 'context',
    'requirements', 'data', 'design', 'plan', 'build', 'test', 'uat', 'go-live', 'operations', 'change', 'prototype'];
  var KNOWN_HTML = PAGE_KEYS.map(function (k) { return k + '.html'; });
  var STORE_KEY = 'aiae.v3in.state';
  var WIN_PREFIX = 'AIAE2:';
  /* Japan is the default example application; both market workspaces remain available. */
  var HERO_ID = 'jp-newsletter';
  var HOME_WS = 'ws-jp-digital-sales';
  /* Params that do their job once and are removed from the address bar afterwards (except with the memory backend,
   * where the URL is the only way to rebuild state on the next load). */
  var ONE_SHOT = ['reset', 'firstrun', 'returning', 'at', 'atsys', 'u', 'ws'];
  AIAE.PAGE_KEYS = PAGE_KEYS;
  AIAE.HERO_ID = HERO_ID;
  AIAE.HOME_WORKSPACE = HOME_WS;
  AIAE.HERO_IDS = ['in-lead-nurturing', 'jp-newsletter'];
  AIAE.SCHEMA = 2;
  AIAE.SEED_VERSION = '2026-10-05-india1';
  /* Best view of a stage for a system whose replay checkpoint is X (used by nav.stageHref). */
  AIAE.STAGE_VIEW_AT = {
    'setup.created': 'conversation',
    'context.analysing': 'analysis', 'context.ready': 'analysis', 'context.questions': 'conversation', 'context.answered': 'conversation',
    'context.documents': 'package', 'context.approved': 'package',
    'requirements.review': 'review', 'requirements.approved': 'review',
    'data.sources': 'mapping', 'data.mapping': 'mapping', 'data.model': 'model', 'data.approved': 'model', 'data.cases': 'cases',
    'design.ready': 'architecture', 'design.running': 'architecture', 'design.done': 'architecture', 'design.approved': 'architecture',
    'plan.ready': 'generate', 'plan.running': 'generate', 'plan.review': 'plan', 'plan.approved': 'tests',
    'build.provisioning': 'build', 'build.sandboxReady': 'build', 'build.running': 'build', 'build.review': 'changes', 'build.approved': 'sandbox-build',
    'test.running': 'running', 'test.issue': 'running', 'test.fixed': 'running', 'test.evidence': 'evidence', 'test.approved': 'evidence',
    'budget.review': 'budget', 'budget.approved': 'budget',
    'uat.release': 'testing', 'uat.deploying': 'testing', 'uat.testing': 'testing', 'uat.ready': 'testing', 'uat.signedoff': 'testing',
    'golive.readiness': 'readiness', 'golive.confirm': 'readiness', 'golive.done': 'readiness',
    'enterprise.review': 'delivery', 'enterprise.deployed': 'delivery',
    'acceptance.review': 'decision', 'acceptance.approved': 'decision'
  };
  /* Optional per-stage view resolver a page package may register from its data file (data files load on every page):
   * AIAE.defineStageView('context', function (sys) { return 'questions'; }) — return a view key or null. */
  var stageViewResolvers = {};
  AIAE.defineStageView = function (stageKey, fn) { stageViewResolvers[stageKey] = fn; };

  var bootStarted = false;
  var currentPageKey = null;      // body[data-page]
  var activeDef = null;           // page module (or a placeholder for a known page without a module)
  var pageResolved = false;       // true once a page frame has been rendered
  var booted = false;
  var lastRenderedView = null;
  var navOverrides = {};          // e.g. sys filled in from session.lastVisited
  var forcedNostore = null;       // '1' | '2' when the walk started with ?nostore=

  /* ================================================================ 5c. URL params */
  function parseQuery(str) {
    var out = {};
    str = String(str || '').replace(/^[?#]/, '');
    if (!str) return out;
    str.split('&').forEach(function (pair) {
      if (!pair) return;
      var i = pair.indexOf('=');
      var k = i === -1 ? pair : pair.slice(0, i);
      var v = i === -1 ? '' : pair.slice(i + 1);
      try { k = decodeURIComponent(k.replace(/\+/g, ' ')); v = decodeURIComponent(v.replace(/\+/g, ' ')); } catch (e) { /* keep raw */ }
      if (k) out[k] = v;
    });
    return out;
  }
  function viewKeysOf(pageKey) {
    var keys = [];
    var def = pageKey === currentPageKey ? activeDef : R.pages[pageKey];
    if (def && def.views) keys = keys.concat(Object.keys(def.views));
    var st = AIAE.stageByPage(pageKey);
    var list = st ? st.views : ((AIAE.PAGES[pageKey] || {}).views || (AIAE.PAGES[pageKey] || {}).steps || []);
    list.forEach(function (v) { if (keys.indexOf(v.key) === -1) keys.push(v.key); });
    return keys;
  }
  function isParamHash(hash) { return String(hash || '').replace(/^#/, '').indexOf('=') !== -1; }
  function parseHash(hash) {
    var h = String(hash || '').replace(/^#/, '');
    if (!h) return {};
    if (h.indexOf('=') === -1) {
      /* '#questions' names a view; '#main' and other anchors are ignored. */
      try { h = decodeURIComponent(h); } catch (e) { /* keep */ }
      return viewKeysOf(currentPageKey).indexOf(h) !== -1 ? { view: h } : {};
    }
    return parseQuery(h);
  }
  function buildQuery(params) {
    var parts = [];
    Object.keys(params || {}).forEach(function (k) {
      var v = params[k];
      if (v === null || v === undefined || v === '' || v === false) return;
      var val = encodeURIComponent(v === true ? '1' : String(v)).replace(/%3A/gi, ':').replace(/%2C/gi, ',');
      parts.push(encodeURIComponent(k) + '=' + val);
    });
    return parts.join('&');
  }
  /* Relative prefix from the current document to the prototype root ('' for the app pages, '../' for dev/*.html). */
  var rootPrefix = null;
  function root() {
    if (rootPrefix !== null) return rootPrefix;
    rootPrefix = '';
    try {
      var base = (window.AIAE_LOAD && window.AIAE_LOAD.base) || '';
      var rootUrl = base.replace(/assets\/js\/$/, '');
      var here = location.href.split(/[?#]/)[0];
      var dir = here.slice(0, here.lastIndexOf('/') + 1);
      if (rootUrl && dir !== rootUrl && dir.indexOf(rootUrl) === 0) {
        var depth = dir.slice(rootUrl.length).split('/').filter(Boolean).length;
        rootPrefix = new Array(depth + 1).join('../');
      }
    } catch (e) { rootPrefix = ''; }
    return rootPrefix;
  }
  function pageFile(pageKey) { return String(pageKey || 'index').replace(/\.html$/, '') + '.html'; }
  function hereUrl() { return location.href.split(/[?#]/)[0]; }
  function replaceUrl(url) {
    try { history.replaceState(history.state, '', url); return true; } catch (e) { return false; }
  }

  /* ================================================================ 5d. store */
  var state = null;
  var backendKind = 'memory';
  var commitDepth = 0;
  var afterCommitHooks = [];
  var seedUpdated = false;
  var lastLoad = 'empty';
  var rerenderPending = false;
  var suppressRerender = 0;
  var cachedSeedVersion = null;

  var backends = {
    local: {
      read: function () { return localStorage.getItem(STORE_KEY); },
      write: function (s) { localStorage.setItem(STORE_KEY, s); },
      clear: function () { try { localStorage.removeItem(STORE_KEY); } catch (e) { /* blocked */ } }
    },
    window: {
      read: function () { var n = String(window.name || ''); return n.indexOf(WIN_PREFIX) === 0 ? n.slice(WIN_PREFIX.length) : null; },
      write: function (s) { window.name = WIN_PREFIX + s; },
      clear: function () { try { if (String(window.name || '').indexOf(WIN_PREFIX) === 0) window.name = ''; } catch (e) { /* blocked */ } }
    },
    memory: { read: function () { return null; }, write: function () {}, clear: function () {} }
  };
  function probeLocal() {
    try {
      var k = 'aiae.v2.probe';
      localStorage.setItem(k, '1');
      var ok = localStorage.getItem(k) === '1';
      localStorage.removeItem(k);
      return ok;
    } catch (e) { return false; }
  }
  function probeWindowName() { try { var prev = window.name; window.name = prev; return true; } catch (e) { return false; } }
  function detectBackend(nostore) {
    var n = nostore === undefined || nostore === null ? '' : String(nostore);
    if (n === '2') return 'memory';
    if (n !== '1' && probeLocal()) return 'local';
    if (probeWindowName()) return 'window';
    return 'memory';
  }
  /* The seed version includes a fingerprint of everything that is copied into state at seed time (spines, stage
   * inits, checkpoint hooks), so a code change to seed data reseeds instead of leaving stale slices behind. */
  function hashString(s) {
    var h = 5381;
    for (var i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0;
    return (h >>> 0).toString(36);
  }
  function currentSeedVersion() {
    if (cachedSeedVersion) return cachedSeedVersion;
    var ready = bootStarted && !!AIAE.model;     // registries are complete only once boot runs
    var parts = [];
    try {
      parts.push(JSON.stringify(R.systemSeeds));
      Object.keys(R.stageInit).sort().forEach(function (k) { parts.push(k + ':' + String(R.stageInit[k])); });
      Object.keys(R.checkpointHooks).sort().forEach(function (k) { R.checkpointHooks[k].forEach(function (fn) { parts.push(k + ':' + String(fn)); }); });
    } catch (e) { /* fingerprint is best effort */ }
    var version = AIAE.SEED_VERSION + '.' + hashString(parts.join('|'));
    if (ready) cachedSeedVersion = version;
    return version;
  }
  // The terminology release changes seed labels, while existing project records stay intact.
  function compatibleSeed(snapshot) { return snapshot.seedVersion === currentSeedVersion() || ['2026-10-05-india1.55hwaj','2026-10-05-india1.1kdcynl','2026-10-05-india1.1h3kyvz','2026-10-05-india1.138igeo'].indexOf(snapshot.seedVersion) !== -1; }
  function refreshProjectNames(snapshot) {
    var records = Object.keys(snapshot.systems).map(function (id) { return snapshot.systems[id]; });
    if (snapshot.session && snapshot.session.wizard) records.push(snapshot.session.wizard);
    records.forEach(function (record) {
      if (record.market !== 'JP') return;
      var previousNames = [
        'Japan Lead Management System', 'Japan Lead Management System with Consultation Handoff',
        'Japan Newsletter Subscriber Lead Management with Consultation Handoff',
        'Japan Newsletter Subscriber Nurture with Consultation Handoff', 'Japan Newsletter Subscriber Lead Management'
      ];
      if (previousNames.indexOf(record.name) !== -1) {
        record.name = 'Lead Management';
        if ('shortName' in record) record.shortName = record.name;
      } else if (previousNames.indexOf(record.shortName) !== -1) {
        record.shortName = record.name;
      }
    });
  }
  function defaultUserId() {
    var ids = Object.keys(R.people);
    for (var i = 0; i < ids.length; i++) if (R.people[ids[i]].demoUser) return ids[i];
    return 'u-aiko';
  }
  function defaultWorkspaceId() {
    var ids = Object.keys(R.workspaces);
    return ids.indexOf(HOME_WS) !== -1 ? HOME_WS : (ids[0] || HOME_WS);
  }
  function freshSession() {
    return {
      signedIn: false, signedOut: false, userId: defaultUserId(), workspaceId: defaultWorkspaceId(), rememberWorkspace: false,
      firstRun: { welcome: true, coach: {} }, lastVisited: null, lastSeenAt: null, seenAt: null,
      prefs: { sidebarCollapsed: false }, tour: { active: false, index: 0, track: 'full' }, flash: null
    };
  }
  function freshState() {
    var now = Date.now();
    var st = { schema: AIAE.SCHEMA, seedVersion: currentSeedVersion(), seededAt: now, updatedAt: now, session: freshSession(), systems: {}, notifications: [] };
    Object.keys(R.systemSeeds).forEach(function (id) {
      var spine = R.systemSeeds[id];
      if (spine.seedOnStart === false) return;                 // the hero is created by the wizard or ?at=
      if (!AIAE.model || typeof AIAE.model.build !== 'function') return;
      try { st.systems[id] = AIAE.model.build(spine, spine.seedCheckpoint || 'setup.created', { seed: true }); }
      catch (e) { console.error('AIAE: could not seed ' + id, e); }
    });
    return st;
  }
  function validState(s) {
    return !!(s && typeof s === 'object' && s.session && s.systems && typeof s.systems === 'object');
  }
  function persist() {
    if (AIAE.preview) return;
    // Embedded product screens read the reviewed project; their boot must not replace
    // the parent workspace state or trigger a storage → iframe reload loop.
    if (currentPageKey === 'prototype' && params().embed === '1') return;
    if (!state) return;
    state.updatedAt = Date.now();
    var json;
    try { json = JSON.stringify(state); } catch (e) { console.error('AIAE: state could not be saved', e); return; }
    try { backends[backendKind].write(json); if(backendKind==='local')backends.window.clear(); }
    catch (e) {
      /* Quota or access error: fall down the chain local → window.name → memory. */
      var from = backendKind;
      if (backendKind === 'local') {
        backendKind = 'window';
        try { backends.window.write(json); } catch (e2) { backendKind = 'memory'; }
      } else if (backendKind === 'window') backendKind = 'memory';
      AIAE.bus.emit('storage-fallback', { from: from, backend: backendKind });
    }
  }
  function clearAll() { backends.local.clear(); backends.window.clear(); }
  function init(opts) {
    opts = opts || {};
    backendKind = detectBackend(opts.nostore);
    var loaded = null;
    seedUpdated = false;
    lastLoad = 'empty';
    if (!opts.reset) {
      var raw = null;
      try { raw = backends[backendKind].read(); } catch (e) { raw = null; }
      if (raw) { try { loaded = JSON.parse(raw); } catch (e) { loaded = null; lastLoad = 'corrupt'; } }
      // A quota fallback belongs to this window. Prefer its newer complete snapshot
      // instead of silently restoring the older shared localStorage checkpoint.
      if(backendKind==='local'){
        try{
          var fallbackRaw=backends.window.read(),fallback=fallbackRaw?JSON.parse(fallbackRaw):null;
          if(validState(fallback)&&fallback.schema===AIAE.SCHEMA&&compatibleSeed(fallback)&&
            (!validState(loaded)||Number(fallback.updatedAt||0)>=Number(loaded.updatedAt||0))){loaded=fallback;backendKind='window';}
        }catch(e){/* An unrelated/corrupt window name is not an AIAE snapshot. */}
      }
    }
    if (validState(loaded) && loaded.schema === AIAE.SCHEMA && compatibleSeed(loaded)) {
      state = loaded;
      state.seedVersion = currentSeedVersion();
      lastLoad = 'loaded';
    } else {
      if (loaded) { seedUpdated = true; lastLoad = 'seed-updated'; }
      else if (opts.reset) lastLoad = 'reset';
      if (opts.reset) clearAll();
      state = freshState();
      /* Never save a seed built before model.js and the data files have loaded (e.g. a page touching the store
       * at load time); boot will build the real one. */
      if (bootStarted && AIAE.model) persist();
    }
    AIAE.workspaceAccess?.restoreMarkets(state.session);
    refreshProjectNames(state);
    if (AIAE.japanReference) AIAE.japanReference.migrateState(state);
    if (bootStarted && AIAE.model) Object.keys(state.systems).forEach(function (id) {
      var sys = state.systems[id];
      if (!AIAE.preview) AIAE.requirementsModel?.restoreSampleApproval(sys);
      AIAE.model.refreshGates(sys);
    });
    return state;
  }
  function scheduleRerender() {
    if (rerenderPending || suppressRerender) return;
    rerenderPending = true;
    var run = function () {
      if (!rerenderPending) return;
      rerenderPending = false;
      if (typeof AIAE.rerender === 'function') {
        try { AIAE.rerender(); } catch (e) { console.error('AIAE: rerender failed', e); }
      }
    };
    if (typeof window.requestAnimationFrame === 'function') window.requestAnimationFrame(run);
    setTimeout(run, 80);   // rAF does not fire in background tabs
  }
  function commit(label, fn) {
    if (!state) init({});
    var originalSystems = AIAE.preview ? U.clone(state.systems) : null;
    var audit = !commitDepth && !originalSystems && AIAE.projectAudit ? AIAE.projectAudit.before(state,label) : null;
    var result;
    commitDepth += 1;
    try { result = typeof fn === 'function' ? fn(state) : undefined; }
    finally { commitDepth -= 1; if (originalSystems) state.systems = originalSystems; }
    if (commitDepth > 0) return result;        // nested commit: the outer one persists
    if (audit) AIAE.projectAudit.record(state,label,audit);
    refreshProjectNames(state);
    afterCommitHooks.forEach(function (h) {
      try { h(state, label); } catch (e) { console.error('AIAE: after-commit hook failed', e); }
    });
    state.updatedAt = Date.now();
    persist();
    AIAE.bus.emit('change', { label: label });
    scheduleRerender();
    return result;
  }
  function reset(opts) {
    if (AIAE.preview) return state;
    opts = opts || {};
    if (AIAE.jobs && typeof AIAE.jobs.stopTimers === 'function') AIAE.jobs.stopTimers();
    clearAll();
    init({ reset: true, nostore: opts.nostore !== undefined ? opts.nostore : forcedNostore });
    AIAE.bus.emit('reset', {});
    AIAE.bus.emit('change', { label: 'Reset demo' });
    if (!opts.silent) scheduleRerender();
    return state;
  }
  window.addEventListener('storage', function (e) {
    /* Two-tab presenting: another tab committed; adopt its state and rerender. */
    if (AIAE.preview || e.key !== STORE_KEY || backendKind !== 'local' || !e.newValue) return;
    try {
      var next = JSON.parse(e.newValue);
      if (validState(next)) {
        state = next;
        AIAE.workspaceAccess?.restoreMarkets(state.session);
        AIAE.bus.emit('change', { label: 'Updated in another tab', external: true });
        scheduleRerender();
      }
    } catch (err) { /* ignore foreign writes */ }
  });

  var store = AIAE.store = {
    key: STORE_KEY,
    get backend() { return backendKind; },
    get lastLoad() { return lastLoad; },
    init: init,
    get: function () { return state; },
    sys: function (id) { return state && id && state.systems ? (state.systems[id] || null) : null; },
    session: function () { return state ? state.session : null; },
    commit: commit,
    persist: persist,
    reset: reset,
    replace: function (next) { if (validState(next)) { state = next; persist(); } },
    on: function (evt, fn) { AIAE.bus.on(evt, fn); },
    off: function (evt, fn) { AIAE.bus.off(evt, fn); },
    afterCommit: function (fn) { afterCommitHooks.push(fn); },
    seedUpdated: function () { return seedUpdated; },
    seedVersion: currentSeedVersion,
    freshState: freshState,
    scheduleRerender: scheduleRerender,
    _backends: backends,
    _detect: detectBackend
  };

  /* ================================================================ 5e. nav */
  function params() {
    return Object.assign({}, navOverrides, parseQuery(location.search), parseHash(location.hash));
  }
  /* With the memory backend nothing survives a page load, so links carry what is needed to rebuild:
   * workspace, signed-in flag and the hero's checkpoint (atsys names it when the link targets another system). */
  function carryParams(p) {
    var out = {};
    var audience = AIAE.tour && AIAE.tour.audience();
    if (!('track' in p) && audience && audience !== 'full') out.track = audience;
    if (AIAE.preview) {
      out.preview = '1'; out.freeze = '1';
      var current = params();
      ['at', 'atsys', 'ws', 'u', 'tour', 'track', 'phase'].forEach(function (key) {
        if (!(key in p) && current[key] !== undefined) out[key] = current[key];
      });
    }
    if (forcedNostore && !('nostore' in p)) out.nostore = forcedNostore;
    if (backendKind !== 'memory' || !state) return out;
    var s = state.session || {};
    if (!('ws' in p) && s.workspaceId) out.ws = s.marketScope || s.workspaceId;
    if (!('u' in p) && s.signedIn) out.u = '1';
    var hero = state.systems && state.systems[HERO_ID];
    if (!('at' in p) && hero && hero.checkpoint) {
      out.at = hero.checkpoint;
      if (p.sys && p.sys !== HERO_ID) out.atsys = HERO_ID;
    }
    return out;
  }
  function href(pageKey, p) {
    var q = Object.assign({}, p || {});
    if (pageKey === 'context' && (q.view === 'clarify' || q.view === 'questions')) q.view = 'conversation';
    if (pageKey === 'data' && q.view === 'sources') q.view = 'mapping';
    if (AIAE.tour && AIAE.tour.audience() !== 'full' &&
        (pageKey === 'system' && (!q.view || q.view === 'overview') ||
         !('tourId' in q) && !(pageKey === 'context' && q.view === 'analysis') && AIAE.tour.allows(pageKey, q) && AIAE.stageByPage(pageKey))) {
      var target = AIAE.ctx();
      if (q.sys && store.sys(q.sys)) target = Object.assign({}, target, {sys:store.sys(q.sys)});
      var entry = AIAE.tour.entry(pageKey, q, target);
      pageKey = entry.page;
      q = Object.assign({}, q, AIAE.tour.entryParams(entry, target));
    }
    Object.assign(q, carryParams(q));
    var qs = buildQuery(q);
    return root() + pageFile(pageKey) + (qs ? '?' + qs : '');
  }
  function callOnLeave() {
    if (!activeDef || typeof activeDef.onLeave !== 'function' || callOnLeave.done) return;
    callOnLeave.done = true;
    try { activeDef.onLeave(AIAE.ctx()); } catch (e) { console.error('AIAE: onLeave failed', e); }
  }
  function go(pageKey, p) {
    callOnLeave();
    if(AIAE.ui && AIAE.ui.beginStageNavigation){var stage=AIAE.stageByPage(pageKey);AIAE.ui.beginStageNavigation(stage?AIAE.stageLabel(stage,(AIAE.ctx().sys||{}).market):null);}
    location.href = href(pageKey, p);
  }
  function setView(view, extra) {
    if (currentPageKey === 'context' && (view === 'clarify' || view === 'questions')) view = 'conversation';
    var q = parseQuery(location.search);
    var next = Object.assign({}, q, parseHash(location.hash));
    if (view !== undefined && view !== null && view !== '') next.view = view;
    Object.keys(extra || {}).forEach(function (k) {
      var v = extra[k];
      if (v === null || v === undefined || v === '') delete next[k]; else next[k] = v;
    });
    var qs = buildQuery(next);
    var url = hereUrl() + (qs ? '?' + qs : '');
    var ok = replaceUrl(url);
    if (ok) {
      /* Verify the browser really took it (some file:// setups ignore the call silently). */
      var check = parseQuery(location.search);
      ok = (next.view || '') === (check.view || '');
    }
    if (!ok) {
      var hp = Object.assign({}, isParamHash(location.hash) ? parseQuery(location.hash) : {});
      if (view !== undefined && view !== null && view !== '') hp.view = view;
      Object.keys(extra || {}).forEach(function (k) {
        var v = extra[k];
        if (v === null || v === undefined || v === '') delete hp[k]; else hp[k] = v;
      });
      location.hash = buildQuery(hp);
    }
    if (state && state.session && state.session.lastVisited && store.sys(next.sys)) {
      state.session.lastVisited.view = next.view || null;
      state.session.lastVisited.at = Date.now();
      persist();
    }
    AIAE.bus.emit('view', { page: currentPageKey, view: next.view || null });
    AIAE.rerender();
  }
  function gateViewOf(stageKey) {
    var cps = AIAE.CHECKPOINTS.filter(function (cp) { return cp.split('.')[0] === stageKey && AIAE.STAGE_VIEW_AT[cp]; });
    return cps.length ? AIAE.STAGE_VIEW_AT[cps[cps.length - 1]] : null;
  }
  function bestView(sys, stageKey) {
    var st = AIAE.stage(stageKey);
    if (!st) return null;
    var keys = st.views.map(function (v) { return v.key; });
    var valid = function (v) { return v && keys.indexOf(v) !== -1 ? v : null; };
    if (stageViewResolvers[stageKey]) {
      try { var r = valid(stageViewResolvers[stageKey](sys)); if (r) return r; }
      catch (e) { console.error('AIAE: stage view resolver failed for ' + stageKey, e); }
    }
    if (!sys || stageKey === 'monitor') return keys[0];
    var gate = st.gate && sys.gates ? sys.gates[st.gate] : null;
    var status = gate ? gate.status : null;
    if (status === 'approved' || status === 'awaiting' || status === 'ready' || status === 'changes-requested') {
      if (status !== 'ready' || !sys.checkpoint || sys.checkpoint.split('.')[0] !== stageKey) return valid(gateViewOf(stageKey)) || keys[0];
    }
    if (status === 'locked' || !sys.checkpoint) return keys[0];
    var cpIdx = AIAE.CHECKPOINTS.indexOf(sys.checkpoint);
    var best = null;
    AIAE.CHECKPOINTS.forEach(function (cp, i) {
      if (i <= cpIdx && cp.split('.')[0] === stageKey && AIAE.STAGE_VIEW_AT[cp]) best = AIAE.STAGE_VIEW_AT[cp];
    });
    return valid(best) || keys[0];
  }
  function stageHref(sys, stageKey) {
    var st = AIAE.stage(stageKey);
    if (!st) return href('systems', {});
    var p = {};
    if (sys) p.sys = sys.id;
    var v = bestView(sys, stageKey);
    if (sys && AIAE.workspaceAccess) {
      var session = store.session();
      var scope = {session:session,ws:AIAE.workspace(sys.workspaceId),user:AIAE.person(session.userId)};
      if (!AIAE.workspaceAccess.canView(scope, st, v)) {
        var alternative = st.views.find(function (item) { return AIAE.workspaceAccess.canView(scope,st,item.key); });
        if (alternative) v = alternative.key;
      }
    }
    if (v) p.view = v;
    return href(st.page, p);
  }
  var nav = AIAE.nav = {
    params: params,
    parse: function (search, hash) { return Object.assign({}, parseQuery(search), parseHash(hash)); },
    query: buildQuery,
    href: href,
    go: go,
    setView: setView,
    stageHref: stageHref,
    bestView: bestView,
    systemHref: function (sys, extra) { return href('system', Object.assign({ sys: sys && sys.id ? sys.id : sys }, extra || {})); },
    pageFile: pageFile,
    root: root,
    page: function () { return currentPageKey; }
  };

  /* ================================================================ 5f. action delegation */
  AIAE.actions = AIAE.actions || {};
  AIAE.forms = AIAE.forms || {};
  var FIELD_TAGS = { INPUT: 1, SELECT: 1, TEXTAREA: 1 };
  function isFieldControl(el) {
    if (!FIELD_TAGS[el.tagName]) return false;
    if (el.tagName === 'INPUT') return ['button', 'submit', 'reset', 'image'].indexOf(String(el.type || '').toLowerCase()) === -1;
    return true;
  }
  function isDisabled(el) {
    return !!(el.disabled || el.getAttribute('aria-disabled') === 'true' || (el.closest && el.closest('fieldset[disabled]')));
  }
  function resolveHandler(kind, name) {
    if (!name) return null;
    var pageMap = activeDef && (kind === 'form' ? activeDef.forms : activeDef.actions);
    if (pageMap && typeof pageMap[name] === 'function') return { fn: pageMap[name], owner: activeDef };
    var shellMap = kind === 'form' ? AIAE.shellForms : AIAE.shellActions;
    if (shellMap && typeof shellMap[name] === 'function') return { fn: shellMap[name], owner: shellMap };
    var globalMap = kind === 'form' ? AIAE.forms : AIAE.actions;
    if (globalMap && typeof globalMap[name] === 'function') return { fn: globalMap[name], owner: globalMap };
    return null;
  }
  function settle(r, what) {
    if (r && typeof r.then === 'function') r.then(null, function (e) { console.error('AIAE: ' + what + ' failed', e); });
    return r;
  }
  /* Run an action by name. el may be a real element or a plain object such as { dataset: { gate: 'context' } }
   * (the tour uses this to run page actions). */
  function runAction(name, el, ev) {
    var sampleInteraction = ['signoff-approve','ctx-pkg-approve','ctx-pkg-request-changes','data-request-changes','cases-request-changes','sd-request-changes','plan-request-changes','req-correction','test-request-changes'].indexOf(name)!==-1 || (currentPageKey==='prototype'&&['pp-go','pp-lead','pp-handoff','proto-switch-screen'].indexOf(name)!==-1)
      || (currentPageKey==='design'&&['design-request-changes','design-gate-approve','review-resolve'].indexOf(name)!==-1)
      || (currentPageKey==='data'&&['data-demo-review-confirm','data-approve-sources','data-approve-mapping','data-approve-flow','data-approve-model'].indexOf(name)!==-1)
      || (currentPageKey==='cases'&&name==='cases-approve-version')
      || (currentPageKey==='prototype'&&['jp-go','jp-action','jp-pick','jp-search'].indexOf(name)!==-1)
      || (currentPageKey==='interactive-prototype'&&name==='wf-prototype-approve')
      || (currentPageKey==='synthetic-data'&&['sd-approve','sd-table','sd-page','sd-page-size'].includes(name))
      || (currentPageKey==='requirements'&&['req-review','req-unreview','req-answer','req-q-reopen','req-version'].indexOf(name)!==-1)
      || (currentPageKey==='context'&&['ctx-use-sample-answers','ctx-edit-clarifications','ctx-cancel-clarification-edit','ctx-understanding-request','ctx-understanding-approve','ctx-pkg-export','ctx-pkg-reopen','ctx-pkg-back-edit','ctx-pkg-cancel'].indexOf(name)!==-1);
    sampleInteraction = sampleInteraction || (currentPageKey === 'new-system' && name === 'wz-acknowledge');
    var previewDetail = ['design-it-copy', 'plan-task', 'arch-node', 'arch-node-fs', 'arch-fullscreen', 'proto-compare', 'data-next-conflict', 'data-erd-clear', 'build-cfg', 'diff-file', 'test-evidence-drawer', 'delivery-result-detail', 'uat-evidence-sheet', 'uat-copy-link', 'ops-guard', 'ops-node', 'ops-ask', 'req-goto'].indexOf(name) !== -1;
    if (AIAE.preview && !sampleInteraction && !previewDetail && !/^(tour-(?!run|reset)|shell-(?!signout|reset)|nav$|gate-record$)/.test(name) && !/(?:^|-)(?:open|view|show|tab|range|filter|download|close|expand|collapse|zoom|inspect|search|history|toggle|mode|more|select|preview)(?:-|$)/.test(name)) {
      if (AIAE.ui) AIAE.ui.toast({ tone: 'info', text: 'Use Next to follow this workflow, or select a page from the lifecycle.' });
      return false;
    }
    var h = resolveHandler('action', name);
    if (!h) { console.warn('AIAE: no handler for action "' + name + '"'); return undefined; }
    var target = el || { dataset: {} };
    if (!target.dataset) target.dataset = {};
    try {
      var invoke=function(){
        var result=h.fn.call(h.owner,AIAE.ctx(),target,ev||null);
        function filterNavigation(){if(AIAE.tour)AIAE.tour.filterNavigation(AIAE.ctx());}
        filterNavigation();
        if(result&&typeof result.then==='function')result.then(filterNavigation,function(){});
        return result;
      };
      if(ev && AIAE.ctx().sys && /(?:^|-)(?:approve|sign|signoff)(?:-|$)/.test(name) && ['design-approve-arch','design-approve-ai','design-approve-stage'].indexOf(name)===-1 && AIAE.ui && AIAE.ui.withApprovalLoading)return settle(AIAE.ui.withApprovalLoading(AIAE.ctx(),invoke),'approval "'+name+'"');
      return settle(invoke(), 'action "' + name + '"');
    }
    catch (e) { console.error('AIAE: action "' + name + '" failed', e); return undefined; }
  }
  function onClick(ev) {
    if (ev.defaultPrevented || (typeof ev.button === 'number' && ev.button !== 0)) return;
    var el = ev.target && ev.target.closest ? ev.target.closest('[data-action]') : null;
    if (!el) {
      var stageLink=ev.target&&ev.target.closest?ev.target.closest('a[data-stage-link]'):null;
      if(stageLink&&!ev.ctrlKey&&!ev.metaKey&&!ev.shiftKey&&!ev.altKey&&AIAE.ui&&AIAE.ui.beginStageNavigation)AIAE.ui.beginStageNavigation(stageLink.querySelector('.s-rail__sublabel').textContent);
      return;
    }
    if (isFieldControl(el)) return;
    if (isDisabled(el)) { ev.preventDefault(); return; }
    var hrefAttr = el.tagName === 'A' ? el.getAttribute('href') : null;
    var isLink = !!(hrefAttr && hrefAttr !== '#');
    if (isLink && (ev.ctrlKey || ev.metaKey || ev.shiftKey)) return;   // open in a new tab as usual
    var r = runAction(el.getAttribute('data-action'), el, ev);
    if (!isLink || r === false) ev.preventDefault();
  }
  function onKeydown(ev) {
    if (ev.key !== 'Enter' && ev.key !== ' ' && ev.key !== 'Spacebar') return;
    var el = ev.target;
    if (!el || !el.getAttribute || !el.hasAttribute('data-action')) return;
    var tag = el.tagName;
    if (tag === 'BUTTON' || FIELD_TAGS[tag] || tag === 'SUMMARY' || (tag === 'A' && el.hasAttribute('href'))) return;
    if (el.getAttribute('role') !== 'button' && !el.hasAttribute('tabindex')) return;
    ev.preventDefault();
    if (isDisabled(el)) return;
    runAction(el.getAttribute('data-action'), el, ev);
  }
  function onSubmit(ev) {
    var form = ev.target;
    if (!form || form.tagName !== 'FORM' || !form.hasAttribute('data-form')) return;
    ev.preventDefault();
    var name = form.getAttribute('data-form');
    var sampleForm = (currentPageKey==='index'&&name==='p-index-login')
      || (name==='shell-ask-send'&&AIAE.shell&&AIAE.shell.isRequestChanges()) || (currentPageKey==='prototype'&&['pp-signup','pp-prefs','pp-signin','la-email-signin','jp-form'].indexOf(name)!==-1)
      || (currentPageKey==='design'&&['design-add-comment','design-ai-limits'].indexOf(name)!==-1)
      || (currentPageKey==='requirements'&&['req-answer-text','req-save'].indexOf(name)!==-1)
      || (currentPageKey==='context'&&['ctx-clarifications','ctx-pkg-preview'].includes(name));
    if (AIAE.preview && !sampleForm) return;
    var h = resolveHandler('form', name);
    if (!h) { console.warn('AIAE: no handler for form "' + name + '"'); return; }
    var fd;
    try { fd = ev.submitter ? new FormData(form, ev.submitter) : new FormData(form); } catch (e) { fd = new FormData(form); }
    var data = {};
    fd.forEach(function (v, k) { data[k] = v; });
    Object.defineProperty(data, 'getAll', { value: function (k) { return fd.getAll(k); }, enumerable: false });
    try { settle(h.fn.call(h.owner, AIAE.ctx(), form, data, ev), 'form "' + name + '"'); }
    catch (e) { console.error('AIAE: form "' + name + '" failed', e); }
  }
  function applyBind(el) {
    if (AIAE.preview) return;
    var path = el.getAttribute('data-bind');
    var type = el.getAttribute('data-type');
    var v = el.type === 'checkbox' ? el.checked : el.value;
    if (type === 'number') v = el.value === '' ? null : Number(el.value);
    else if (type === 'bool' || type === 'boolean') v = el.type === 'checkbox' ? el.checked : (el.value === 'true' || el.value === '1');
    else if (type === 'json') { try { v = JSON.parse(el.value); } catch (e) { return; } }
    commit('Edit ' + path, function (st) {
      var ctx = AIAE.ctx();
      var parts = path.split('.');
      var rootObj;
      if (parts[0] === 'sys') { rootObj = ctx.sys; parts.shift(); }
      else if (parts[0] === 'session') { rootObj = st.session; parts.shift(); }
      else if (parts[0] === 'state') { rootObj = st; parts.shift(); }
      else rootObj = ctx.sys;
      if (!rootObj || !parts.length) return;
      var o = rootObj;
      for (var i = 0; i < parts.length - 1; i++) {
        if (o[parts[i]] === null || typeof o[parts[i]] !== 'object') o[parts[i]] = {};
        o = o[parts[i]];
      }
      o[parts[parts.length - 1]] = v;
    });
    AIAE.bus.emit('bind', { path: path, value: v });
  }
  function onChange(ev) {
    var el = ev.target;
    if (!el || !el.getAttribute) return;
    if (el.hasAttribute('data-action') && isFieldControl(el) && !isDisabled(el)) runAction(el.getAttribute('data-action'), el, ev);
    if (el.hasAttribute('data-bind')) applyBind(el);
  }
  var delegationInstalled = false;
  function installDelegation() {
    if (delegationInstalled) return;
    delegationInstalled = true;
    document.addEventListener('click', onClick);
    document.addEventListener('keydown', onKeydown);
    document.addEventListener('submit', onSubmit);
    document.addEventListener('change', onChange);
    var lastHashKey = JSON.stringify(parseHash(location.hash));
    window.addEventListener('hashchange', function () {
      /* Re-render only when the hash carries params or a view (not for anchors such as the skip link's #main). */
      var key = JSON.stringify(parseHash(location.hash));
      if (key === lastHashKey) return;
      lastHashKey = key;
      if (pageResolved) scheduleRerender();
    });
    window.addEventListener('pagehide', callOnLeave);
  }
  AIAE.runAction = runAction;
  AIAE.resolveAction = function (name) { return resolveHandler('action', name); };
  AIAE.resolveForm = function (name) { return resolveHandler('form', name); };

  /* Global actions (lowest priority; pages and the shell can override by name). */
  function dataParams(el, drop) {
    var d = Object.assign({}, (el && el.dataset) || {});
    (drop || []).concat(['action']).forEach(function (k) { delete d[k]; });
    return d;
  }
  var GLOBAL_ACTIONS = {
    /* data-action="nav" data-page="context" data-sys="jp-newsletter" data-view="questions" */
    nav: function (ctx, el) {
      var d = (el && el.dataset) || {};
      go(d.page || d.to || 'systems', dataParams(el, ['page', 'to']));
    },
    /* data-action="set-view" data-view="questions" (+ any data-* as extra params) */
    'set-view': function (ctx, el) { var d = (el && el.dataset) || {}; setView(d.view, dataParams(el, ['view'])); },
    back: function () { history.back(); },
    print: function () { window.print(); },
    'reset-demo': function (ctx, el) {
      var doReset = function (ok) { if (ok === false) return; reset({ silent: true }); go('index', {}); };
      var ask = !(el && el.dataset && el.dataset.confirm === 'false');
      if (ask && AIAE.ui && typeof AIAE.ui.confirm === 'function') {
        return AIAE.ui.confirm({
          title: 'Reset the demo?',
          body: 'This clears every change made in this browser and restores the sample data. You will return to the sign-in page.',
          confirmLabel: 'Reset demo', tone: 'danger'
        }).then(doReset);
      }
      doReset(true);
      return undefined;
    },
    'sign-out': function () {
      commit('Sign out', function (st) { st.session.signedIn = false; st.session.signedOut = true; if (st.session.tour) st.session.tour.active = false; });
      go('index', { view: 'sign-in' });
    },
    'start-job': function (ctx, el) { var d = el.dataset || {}; var id = d.sys || (ctx.sys && ctx.sys.id); if (id && d.job && AIAE.jobs) AIAE.jobs.start(id, d.job); },
    'retry-job': function (ctx, el) { var d = el.dataset || {}; var id = d.sys || (ctx.sys && ctx.sys.id); if (id && d.job && AIAE.jobs) AIAE.jobs.start(id, d.job); },
    'cancel-job': function (ctx, el) { var d = el.dataset || {}; var id = d.sys || (ctx.sys && ctx.sys.id); if (id && d.job && AIAE.jobs) AIAE.jobs.cancel(id, d.job); },
    'request-approval': function (ctx, el) {
      var d = el.dataset || {};
      var sys = d.sys ? store.sys(d.sys) : ctx.sys;
      if (!sys || !d.gate || !AIAE.lifecycle) return;
      commit('Send for approval', function () { AIAE.lifecycle.requestApproval(sys, d.gate); });
    },
    /* Demo helper (tour "Mark approved (demo)"): approves the gate as its named persona(s). */
    'approve-as': function (ctx, el) {
      var d = el.dataset || {};
      var sys = d.sys ? store.sys(d.sys) : ctx.sys;
      if (!sys || !d.gate || !AIAE.lifecycle) return;
      commit('Approve (demo)', function () { AIAE.lifecycle.approveAsPersonas(sys, d.gate, d.role || null); });
    }
  };
  Object.keys(GLOBAL_ACTIONS).forEach(function (k) { if (!AIAE.actions[k]) AIAE.actions[k] = GLOBAL_ACTIONS[k]; });

  /* ================================================================ 5g. ctx */
  function placeholderDef(pageKey) {
    var st = AIAE.stageByPage(pageKey);
    var def = { key: pageKey, placeholder: true, views: {} };
    if (st) {
      def.stage = st.key;
      def.defaultView = function (ctx) { return bestView(ctx.sys, st.key); };
    }
    return def;
  }
  function isSystemPage(pageKey) {
    if (pageKey === 'system' || pageKey === 'change') return true;
    var st = AIAE.stageByPage(pageKey);
    return !!(st && pageKey !== 'operations');
  }
  function viewListFor(def, pageKey) {
    var st = AIAE.stageByPage(pageKey);
    var base = st ? st.views : ((AIAE.PAGES[pageKey] || {}).views || (AIAE.PAGES[pageKey] || {}).steps || []);
    if (def && def.views && Object.keys(def.views).length) {
      return Object.keys(def.views).map(function (k) {
        var known = base.filter(function (b) { return b.key === k; })[0];
        return { key: k, label: (def.views[k] && def.views[k].label) || (known && known.label) || k };
      });
    }
    return base.slice();
  }
  function resolveView(def, ctx) {
    if (def && def.resolveView) return def.resolveView(ctx);
    var list = viewListFor(def, ctx.pageKey).map(function (v) { return v.key; });
    var p = ctx.params;
    if(ctx.pageKey==='design' && ['review','governance','prototype','preview'].indexOf(p.view)>=0)return 'architecture';
    if(ctx.pageKey==='design' && p.view==='it-requests')return 'architecture';
    if (ctx.pageKey === 'context' && (p.view === 'clarify' || p.view === 'questions')) return 'conversation';
    if (ctx.pageKey === 'context' && p.view === 'documents') return 'analysis';
    if (ctx.pageKey === 'data' && p.view === 'sources') return 'mapping';
    if (ctx.pageKey === 'test' && p.view === 'uat-responses') return 'handover';
    if (ctx.pageKey === 'test' && (p.view === 'results' || p.view === 'issue')) return 'running';
    if (ctx.pageKey === 'uat' && p.view === 'release') return 'testing';
    if (p.view && list.indexOf(p.view) !== -1) return p.view;
    if (p.step && list.indexOf(p.step) !== -1) return p.step;
    if (def && typeof def.defaultView === 'function') {
      try {
        var dv = def.defaultView(ctx);
        if (dv && (list.indexOf(dv) !== -1 || !list.length)) return dv;
      } catch (e) { console.error('AIAE: defaultView failed for ' + ctx.pageKey, e); }
    }
    return list[0] || null;
  }
  AIAE.ctx = function () {
    var st = state || init({});
    var session = st.session;
    var p = params();
    var user = AIAE.person(session.userId) || null;
    var regionalAdmin = !!user?.admin;
    var workspacePage = currentPageKey === 'workspace' || currentPageKey === 'new-system';
    var home = accountWorkspace(user);
    var marketLocked = !regionalAdmin && home && (!AIAE.preview || user.workspaceId || workspacePage);
    var sys = !workspacePage && p.sys ? st.systems[p.sys] || null : null;
    if (sys && marketLocked && sys.workspaceId!==home.id) sys = null;
    var ws = AIAE.workspace(sys ? sys.workspaceId : marketLocked ? home.id : session.workspaceId) || null;
    var scope = workspacePage ? ws : AIAE.preview ? marketOption(session.marketScope) || ws :
      regionalAdmin ? marketOption(session.marketScope) || marketOption('all') : home || ws;
    var def = activeDef;
    var stageKey = def && def.stage ? def.stage : ((AIAE.stageByPage(currentPageKey) || {}).key || null);
    var ctx = {
      state: st, session: session, sys: sys, ws: ws, marketScope: scope,
      user: user, regionalAdmin: regionalAdmin,
      market: AIAE.market(sys ? sys.market : (ws && ws.market)) || null,
      params: p, view: null, sim: p.sim || null,
      page: def, pageKey: currentPageKey, stage: stageKey,
      content: function (k) { return AIAE.content(sys, k || stageKey || ''); },
      store: store, nav: nav, ui: AIAE.ui, lifecycle: AIAE.lifecycle, jobs: AIAE.jobs, chat: AIAE.chat,
      rerender: function () { AIAE.rerender(); }
    };
    ctx.view = resolveView(def, ctx);
    if (ctx.sys && !p.view && AIAE.workspaceAccess) {
      var stage = AIAE.workspaceAccess.stageFor(currentPageKey);
      if (stage && !AIAE.workspaceAccess.canView(ctx, stage, ctx.view)) {
        var first = AIAE.workspaceAccess.visible(ctx, stage)[0];
        if (first) ctx.view = first.key;
      }
    }
    return ctx;
  };

  function guardScreen(ctx) {
    if (!ctx.sys || !AIAE.workspaceAccess) return false;
    var access = AIAE.workspaceAccess;
    var stage = access.stageFor(ctx.pageKey);
    if (!stage || !access.stages().includes(stage)) return false;
    var variant = stage.key === 'design' ? ctx.params.kind : stage.key === 'prototype' ? ctx.params.surface : null;
    if (ctx.pageKey === 'prototype') variant = 'admin';
    if (access.canView(ctx, stage, ctx.view) && (!variant || !access.screens(stage).some(function (v) { return v.key === variant; }) ||
        access.visible(ctx, stage).some(function (v) { return v.key === variant; }))) return false;
    state.session.flash = {tone:'info', text:'Your workspace role does not include this screen.'};
    persist();
    location.replace(href('systems', {tour:null,tourId:null,track:null,at:null,preview:null}));
    return true;
  }

  /* ================================================================ 5h. render (fallback until the shell exists) */
  function fallbackRender(ctx) {
    var app = document.getElementById('app');
    if (!app) return;
    var def = ctx.page;
    var v = def && def.views ? def.views[ctx.view] : null;
    var body;
    try {
      var lockReason = v && typeof v.locked === 'function' ? v.locked(ctx) : null;
      if (lockReason) {
        body = AIAE.ui && typeof AIAE.ui.lockedState === 'function' ? AIAE.ui.lockedState({ reason: lockReason }) : html`<p class="s-fallback__note">${lockReason}</p>`;
      } else if (v && typeof v.render === 'function') body = v.render(ctx);
      else if (def && typeof def.render === 'function') body = def.render(ctx);
      else body = html`<p class="s-fallback__note">This screen arrives in a later build step.</p>`;
    } catch (e) {
      console.error('AIAE: view render failed (' + ctx.pageKey + ' / ' + ctx.view + ')', e);
      body = html`<p class="s-fallback__note">This view could not be shown. Reload the page to try again.</p>`;
    }
    var views = viewListFor(def, ctx.pageKey);
    var useStep = ctx.pageKey === 'new-system';
    var tabs = views.length > 1 ? html`<nav class="s-fallback__views" aria-label="Views">${views.map(function (x) {
      var q = ctx.sys ? { sys: ctx.sys.id } : {};
      q[useStep ? 'step' : 'view'] = x.key;
      return html`<a href="${href(ctx.pageKey, q)}"${x.key === ctx.view ? AIAE.util.raw(' aria-current="page"') : ''}>${x.label}</a>`;
    })}</nav>` : '';
    var title = AIAE.routeTitle(ctx.pageKey, ctx.view, ctx.sys);
    app.innerHTML = String(html`<div class="s-fallback">
      <header class="s-fallback__bar"><strong>AIAE Lead Management</strong>${ctx.sys ? html`<span class="s-fallback__sys">${ctx.sys.name}</span>` : ''}</header>
      <main id="main" class="s-fallback__main" tabindex="-1">
        <h1>${title}</h1>${tabs}
        <div class="s-fallback__view" data-view="${ctx.view || ''}">${AIAE.util.raw(String(body === undefined || body === null ? '' : body))}</div>
      </main></div>`);
    var viewEl = app.querySelector('.s-fallback__view');
    if (v && typeof v.mount === 'function' && viewEl) {
      try { v.mount(ctx, viewEl); } catch (e) { console.error('AIAE: view mount failed (' + ctx.pageKey + ' / ' + ctx.view + ')', e); }
    }
    document.title = AIAE.documentTitle(ctx.pageKey, ctx.view, ctx.sys);
  }
  AIAE.fallbackRender = fallbackRender;

  function cssAttr(v) { return String(v).replace(/["\\]/g, '\\$&'); }
  function focusSelector(el) {
    if (el.id) return null;
    var sel = el.tagName.toLowerCase();
    var any = false;
    for (var i = 0; i < el.attributes.length; i++) {
      var n = el.attributes[i].name;
      var keep = n.indexOf('data-') === 0 || n === 'name' || (n === 'value' && (el.type === 'radio' || el.type === 'checkbox'));
      if (keep) { sel += '[' + n + '="' + cssAttr(el.attributes[i].value) + '"]'; any = true; }
    }
    if (!any) return null;
    var form = el.closest ? el.closest('form[data-form]') : null;
    if (form && form !== el) sel = 'form[data-form="' + cssAttr(form.getAttribute('data-form')) + '"] ' + sel;
    return sel;
  }
  function preserveKey(el, i) { return el.getAttribute('data-preserve-scroll') || el.id || ('#' + i); }
  function captureUi(sameView) {
    var snap = { focus: null, scroll: [], win: null };
    var a = document.activeElement;
    if (a && a !== document.body && a !== document.documentElement) {
      snap.focus = { id: a.id || null, sel: focusSelector(a), start: null, end: null };
      try { if (typeof a.selectionStart === 'number') { snap.focus.start = a.selectionStart; snap.focus.end = a.selectionEnd; } } catch (e) { /* not a text field */ }
    }
    if (sameView) {
      var main = document.getElementById('main');
      if (main) snap.scroll.push({ key: '#main', top: main.scrollTop, left: main.scrollLeft });
      U.qsa('[data-preserve-scroll]').forEach(function (el, i) { snap.scroll.push({ key: preserveKey(el, i), top: el.scrollTop, left: el.scrollLeft }); });
      snap.win = { x: window.scrollX, y: window.scrollY };
    }
    return snap;
  }
  function restoreUi(snap) {
    var preserved = U.qsa('[data-preserve-scroll]');
    snap.scroll.forEach(function (s) {
      var el = null;
      if (s.key === '#main') el = document.getElementById('main');
      else preserved.forEach(function (p, i) {
      /* A chat that flagged itself wants to stay pinned to the newest message; restoring the
         captured offset here would undo the scroll its mount hook just did. */
      if (p.hasAttribute('data-scroll-bottom')) return;
      if (!el && preserveKey(p, i) === s.key) el = p;
    });
      if (el) { el.scrollTop = s.top; el.scrollLeft = s.left; }
    });
    if (snap.win && (window.scrollX !== snap.win.x || window.scrollY !== snap.win.y)) window.scrollTo(snap.win.x, snap.win.y);
    if (snap.focus) {
      var target = null;
      try { target = snap.focus.id ? document.getElementById(snap.focus.id) : (snap.focus.sel ? document.querySelector(snap.focus.sel) : null); } catch (e) { target = null; }
      if (target && target !== document.activeElement && typeof target.focus === 'function') {
        try { target.focus({ preventScroll: true }); } catch (e) { target.focus(); }
        if (snap.focus.start !== null && typeof target.setSelectionRange === 'function') {
          try { target.setSelectionRange(snap.focus.start, snap.focus.end); } catch (e) { /* type without selection */ }
        }
      }
    }
  }
  /* Re-render shell regions + the current view, keeping focus and scroll (store.commit schedules this per frame). */
  AIAE.rerender = function () {
    rerenderPending = false;
    if (!pageResolved) return;
    var ctx = AIAE.ctx();
    if (activeDef && activeDef.requiresSystem && !ctx.sys) {
      if (currentPageKey === 'prototype' && ctx.params.embed === '1') renderUnavailablePrototype(document.getElementById('app'));
      else go('systems', {});
      return;
    }
    if (guardScreen(ctx) || AIAE.tour && AIAE.tour.guard(ctx)) return;
    var snap = captureUi(ctx.view === lastRenderedView);
    try {
      if (AIAE.shell && typeof AIAE.shell.render === 'function') AIAE.shell.render(ctx);
      else fallbackRender(ctx);
    } catch (e) { console.error('AIAE: render failed', e); }
    restoreUi(snap);
    lastRenderedView = ctx.view;
    AIAE.bus.emit('rendered', { page: currentPageKey, view: ctx.view });
  };

  /* ================================================================ 5i. boot */
  function marketOption(id) {
    return (AIAE.marketOptions || []).find(function (option) { return option.id === id; });
  }
  function accountWorkspace(user) {
    return user && (R.workspaces[user.workspaceId] || Object.values(R.workspaces).find(function (ws) { return ws.market === user.market; }));
  }
  AIAE.workspaceInScope = function (scopeId, workspaceId) {
    return scopeId === 'all' ? !!AIAE.workspace(workspaceId) : scopeId === workspaceId;
  };

  function coachAllSeen() {
    var out = {};
    Object.keys(R.coach || {}).forEach(function (k) { out[k] = true; });
    return out;
  }
  function guessLastVisited() {
    var s = state.session;
    var ids = Object.keys(state.systems).filter(function (id) { return state.systems[id].workspaceId === s.workspaceId; });
    var id = state.systems[HERO_ID] && state.systems[HERO_ID].workspaceId === s.workspaceId ? HERO_ID : ids[0];
    var sys = id ? state.systems[id] : null;
    if (!sys) return null;
    var cur = AIAE.lifecycle ? AIAE.lifecycle.progress(sys).currentStage : 'context';
    var st = AIAE.stage(cur) || AIAE.stage('context');
    return { sysId: sys.id, page: st.page, view: bestView(sys, st.key), at: Date.now() - 20 * 3600e3 };
  }
  /* Applies the demo params to the loaded state (also used by dev/tests.html). */
  function applyParams(p) {
    var s = state.session;
    if (p.u === '1') { s.signedIn = true; s.signedOut = false; }
    // Keep project ownership tied to its workspace while remembering the portfolio view.
    var linkedSystem = p.sys && (state.systems[p.sys] || R.systemSeeds[p.sys]);
    // Direct links use the selected local prototype account; explicit sign-out stays signed out.
    if (AIAE.prototypeApprovalsOpen && linkedSystem && AIAE.person(s.userId) && !s.signedOut) s.signedIn = true;
    var person = AIAE.person(s.userId);
    var home = accountWorkspace(person);
    if (home && !person.admin && (!AIAE.preview || person.workspaceId || currentPageKey === 'new-system' || currentPageKey === 'workspace')) {
      s.workspaceId = home.id;
      delete s.marketScope;
    } else {
      var requested = marketOption(p.ws)?.id;
      if (requested) s.marketScope = requested;
      if (linkedSystem && R.workspaces[linkedSystem.workspaceId]) {
        s.workspaceId = linkedSystem.workspaceId;
        if (s.marketScope && s.marketScope !== 'all') s.marketScope = s.workspaceId;
      } else if (R.workspaces[requested]) s.workspaceId = requested;
      else if (!R.workspaces[s.workspaceId]) s.workspaceId = defaultWorkspaceId();
    }
    if (p.firstrun === '1') { s.firstRun = { welcome: true, coach: {} }; s.lastVisited = null; s.lastSeenAt = null; }
    if (p.returning === '1') {
      s.signedIn = true;
      s.signedOut = false;
      s.firstRun = { welcome: false, coach: coachAllSeen() };
      if (!s.lastVisited) s.lastVisited = guessLastVisited();
      if (!s.lastSeenAt) s.lastSeenAt = Date.now() - 20 * 3600e3;
    }
    if (p.at) {
      var target = p.atsys || p.sys || HERO_ID;
      if (AIAE.CHECKPOINTS.indexOf(p.at) === -1) console.warn('AIAE: unknown checkpoint "' + p.at + '"');
      else if (!(R.systemSeeds[target] || state.systems[target])) console.warn('AIAE: unknown system "' + target + '" for ?at=');
      else if (AIAE.model && typeof AIAE.model.fastForward === 'function') {
        AIAE.model.fastForward(target, p.at, { silent: true, phase: p.phase });
        s.signedIn = true;
        s.signedOut = false;
      }
    }
    persist();
  }
  function stripOneShotParams() {
    if (AIAE.preview) return;
    if (backendKind === 'memory') return;
    var q = parseQuery(location.search);
    var paramHash = isParamHash(location.hash);
    var hp = paramHash ? parseQuery(location.hash) : {};
    var hit = ONE_SHOT.some(function (k) { return k in q || k in hp; });
    if (!hit) return;
    ONE_SHOT.forEach(function (k) { delete q[k]; delete hp[k]; });
    var qs = buildQuery(q), hs = buildQuery(hp);
    var url = hereUrl() + (qs ? '?' + qs : '') + (paramHash ? (hs ? '#' + hs : '') : location.hash);
    replaceUrl(url);   // if file:// refuses, a reload simply applies the params again
  }
  function finishBoot(app, ctx) {
    if (app) app.removeAttribute('aria-busy');
    booted = true;
    AIAE.booted = true;
    if (seedUpdated) {
      var payload = { handled: false };
      AIAE.bus.emit('seed-updated', payload);
      if (!payload.handled && AIAE.ui && typeof AIAE.ui.toast === 'function') {
        try { AIAE.ui.toast({ tone: 'info', text: 'Demo data updated to the latest sample version.' }); } catch (e) { /* toast optional */ }
      }
    }
    if (state && state.session && state.session.flash && pageResolved) {
      var flash = state.session.flash;
      state.session.flash = null;
      persist();
      if (AIAE.ui && typeof AIAE.ui.toast === 'function') { try { AIAE.ui.toast(flash); } catch (e) { /* toast optional */ } }
      else AIAE.bus.emit('flash', flash);
    }
    AIAE.bus.emit('booted', { page: currentPageKey, view: ctx ? ctx.view : null });
    try { document.dispatchEvent(new CustomEvent('aiae:booted', { detail: { page: currentPageKey } })); } catch (e) { /* old browser */ }
  }
  function renderUnavailablePrototype(app) {
    app.innerHTML = String(html`<main id="main">${AIAE.ui.emptyState({
      title: 'Prototype unavailable',
      body: 'Open the prototype from its project to load the saved version.',
      headingLevel: 1, boxed: true
    })}</main>`);
  }
  function readParentPrototypeProject(p) {
    if (currentPageKey !== 'prototype' || p.embed !== '1' || window.parent === window) return false;
    try {
      var parent = window.parent.AIAE;
      var project = parent && parent.store.sys(p.sys);
      if (!project || parent.ctx().sys.id !== p.sys) return false;
      state.systems[p.sys] = U.clone(project);
      var session = parent.store.session();
      state.session.userId = session.userId;
      state.session.signedIn = session.signedIn;
      state.session.signedOut = session.signedOut;
      return true;
    } catch (error) {
      // Separate browser origins can still load the saved state or the sample checkpoint.
      return false;
    }
  }
  AIAE.boot = function () {
    if (booted) return;
    bootStarted = true;
    suppressRerender += 1;
    var app = document.getElementById('app');
    try {
      currentPageKey = (document.body && document.body.getAttribute('data-page')) || 'index';
      installDelegation();
      var p = params();
      AIAE.preview = !!(p.at || p.tour !== undefined || p.preview === '1');
      forcedNostore = p.nostore === '1' || p.nostore === '2' ? p.nostore : null;
      init({ reset: !AIAE.preview && p.reset === '1', nostore: p.nostore });
      applyParams(readParentPrototypeProject(p) ? Object.assign({}, p, { at: null }) : p);
      stripOneShotParams();

      var known = PAGE_KEYS.indexOf(currentPageKey) !== -1;
      activeDef = R.pages[currentPageKey] || (known ? placeholderDef(currentPageKey) : null);
      if (!activeDef) {                                     // dev pages (tests, styleguide): runtime only
        suppressRerender -= 1;
        if (AIAE.jobs && typeof AIAE.jobs.resumeAll === 'function') AIAE.jobs.resumeAll();
        finishBoot(app, null);
        return;
      }

      var needsSys = activeDef.requiresSystem !== undefined ? !!activeDef.requiresSystem : isSystemPage(currentPageKey);
      if (needsSys) {
        var sysId = p.sys;
        if (!sysId) {
          var lv = state.session.lastVisited;
          if (lv && lv.sysId && store.sys(lv.sysId)) {
            navOverrides.sys = lv.sysId;
            var q = parseQuery(location.search); q.sys = lv.sysId;
            replaceUrl(hereUrl() + '?' + buildQuery(q) + (location.hash || ''));
          }
        }
        var resolved = params().sys;
        var targetSystem = resolved && store.sys(resolved);
        var outsideWorkspace = targetSystem && targetSystem.workspaceId !== state.session.workspaceId;
        if (!targetSystem || outsideWorkspace) {
          if (currentPageKey === 'prototype' && p.embed === '1') {
            renderUnavailablePrototype(app);
            suppressRerender -= 1;
            finishBoot(app, null);
            return;
          }
          state.session.flash = {
            tone: 'info',
            text: outsideWorkspace ? 'That system is not in your assigned workspace.' : resolved ? 'That lead management system is not in this demo yet. Choose one below or create it.' : 'Choose a lead management system to continue.'
          };
          persist();
          suppressRerender -= 1;
          go('systems', {});
          return;
        }
      }

      var ctx = AIAE.ctx();
      if (guardScreen(ctx) || AIAE.tour && AIAE.tour.guard(ctx)) { suppressRerender -= 1; return; }
      var s = state.session;
      var now = Date.now();
      if (!s.seenAt || now - s.seenAt > 30 * 60e3) s.lastSeenAt = s.seenAt || null;   // a "visit" = 30+ min gap
      s.seenAt = now;
      var standalone = !!(AIAE.PAGES[currentPageKey] && AIAE.PAGES[currentPageKey].shell === false);   // e.g. prototype.html (new tab)
      if (ctx.sys && !standalone) s.lastVisited = { sysId: ctx.sys.id, page: currentPageKey, view: ctx.view, at: now };
      persist();
      ctx = AIAE.ctx();

      document.title = AIAE.documentTitle(currentPageKey, ctx.view, ctx.sys);
      pageResolved = true;
      try {
        if (AIAE.shell && typeof AIAE.shell.mount === 'function') AIAE.shell.mount(ctx);
        else fallbackRender(ctx);
      } catch (e) { console.error('AIAE: page mount failed', e); }
      lastRenderedView = ctx.view;
      suppressRerender -= 1;
      if (AIAE.jobs && typeof AIAE.jobs.resumeAll === 'function') {
        try { AIAE.jobs.resumeAll(); } catch (e) { console.error('AIAE: job resume failed', e); }
      }
      if (AIAE.tour && typeof AIAE.tour.init === 'function') {
        try { AIAE.tour.init(AIAE.ctx()); } catch (e) { console.error('AIAE: tour init failed', e); }
      }
      finishBoot(app, ctx);
    } catch (e) {
      if (suppressRerender > 0) suppressRerender = 0;
      console.error('AIAE: boot failed', e);
      if (app) app.removeAttribute('aria-busy');
    }
  };
  AIAE.boot.applyParams = function (p) { if (!state) init({}); applyParams(p || {}); };
  AIAE.boot.isSystemPage = isSystemPage;

  /* ================================================================ 5j. selftest */
  function describe(el) {
    var d = el.tagName.toLowerCase();
    if (el.id) d += '#' + el.id;
    if (el.getAttribute('data-action')) d += '[data-action=' + el.getAttribute('data-action') + ']';
    var text = String(el.textContent || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
    if (text) d += ' "' + text.slice(0, 40) + '"';
    return d;
  }
  function isResolvable(el) {
    var act = el.getAttribute('data-action');
    if (el.hasAttribute('data-handled')) return true;                // a widget attached its own listener
    if (act) return !!resolveHandler('action', act);
    if (el.tagName === 'A' && el.getAttribute('href') && el.getAttribute('href') !== '#') return true;
    if (el.tagName === 'SUMMARY' || el.hasAttribute('popovertarget') || el.hasAttribute('commandfor')) return true;
    if (el.tagName === 'BUTTON' || el.tagName === 'INPUT') {
      var type = String(el.getAttribute('type') || (el.tagName === 'BUTTON' ? 'submit' : 'text')).toLowerCase();
      var form = el.form;
      if (form && (type === 'submit' || type === 'image')) {
        if (String(form.getAttribute('method') || '').toLowerCase() === 'dialog') return true;
        var fname = form.getAttribute('data-form');
        if (fname && resolveHandler('form', fname)) return true;
      }
      if (form && type === 'reset') return true;
    }
    return false;
  }
  AIAE.selftest = function () {
    var res = { errors: collectedErrors.slice(), deadControls: [], badLinks: [], missingTourTarget: [], overflowX: false, externalRequests: [] };
    U.qsa('button, [role="button"], [data-action]').forEach(function (el) {
      if (el.closest('template') || isDisabled(el) || isResolvable(el)) return;
      res.deadControls.push(describe(el));
    });
    U.qsa('a[href]').forEach(function (a) {
      var h = a.getAttribute('href');
      if (h === '#' || /^javascript:/i.test(h)) { res.badLinks.push(describe(a) + ' -> ' + h); return; }
      if (/^(https?:)?\/\//i.test(h)) { res.badLinks.push(describe(a) + ' -> external ' + h); return; }
      var path = h.split(/[?#]/)[0];
      if (path && /\.html$/i.test(path) && KNOWN_HTML.indexOf(path.split('/').pop()) === -1) res.badLinks.push(describe(a) + ' -> ' + h);
    });
    try {
      var t = AIAE.tour;
      if (t && typeof t.missingTargets === 'function') {
        var m = t.missingTargets();
        if (m) res.missingTourTarget = res.missingTourTarget.concat(Array.isArray(m) ? m : [String(m)]);
      } else if (t) {
        var step = typeof t.activeStep === 'function' ? t.activeStep() : (typeof t.currentStep === 'function' ? t.currentStep() : null);
        var sel = step && (step.highlight || step.target || step.selector);
        if (sel && !document.querySelector(sel)) res.missingTourTarget.push((step.id || 'step') + ': ' + sel);
      }
    } catch (e) { res.missingTourTarget.push('tour check failed: ' + e.message); }
    res.overflowX = document.documentElement.scrollWidth > window.innerWidth + 1;
    try {
      res.externalRequests = performance.getEntriesByType('resource').map(function (e) { return e.name; })
        .filter(function (n) { return !/^(file:|data:|blob:|about:)/i.test(n) && new URL(n).origin !== window.location.origin; });
    } catch (e) { /* no performance API */ }
    return res;
  };
})();
