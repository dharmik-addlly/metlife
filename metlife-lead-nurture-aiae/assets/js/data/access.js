/* AIAE Lead Nurturing — data/access.js. v2.2 design governance (stages 04a · 04b · 04c · 06b · 06c). Registration helpers only, no DOM.
 *   - Access register (04a): every tool and service access the system needs, by owner and the gate that first uses it. Statuses are
 *     not-requested · requested · verified-grant · blocked. AIAE has no connection to MetLife support.
 *   - AI limits (04b): token, cost, timeout, retry and failure limits, plus the system MetIQ lead-time note.
 *   - Registration + SAD + ARB (04c): EAI/DPC and RUBI, RUAI/PRA decisions, the versioned SAD and the ARB approval record (gate `arb`).
 *   - Preview container (06b/06c): job `design.previewbuild` and gate `preview` (Business Product Owner accepts the deployed preview).
 * State lives in sys.design.access / accessAccepted / aiLimits / governance / preview. Sample data only: nothing here calls MetLife systems. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;

  var STATUS = {
    'not-requested': { label: 'Approval details needed', tone: 'neutral' },
    'requested': { label: 'Approval details needed', tone: 'info' },
    'verified-grant': { label: 'MetLife approval recorded', tone: 'success' },
    'blocked': { label: 'Access unavailable', tone: 'danger' }
  };
  /* owner = who grants it · gate = the first stage that needs it · preview = needed to build/publish the 06b preview. */
  var ITEMS = [
    { id: 'repo', label: 'Repository (GitHub): scoped read and branch access', owner: 'Repository Owner', gate: '01c', preview: true, scope: 'Read main; write only the AIAE working branch. No main write.' },
    { id: 'boards', label: 'Azure Boards work tracking', owner: 'Azure DevOps owner', gate: '06d', preview: false, scope: 'Create and update work items in this system; AIAE never closes a ticket.' },
    { id: 'pipeline', label: 'Azure Pipelines and approved runner', owner: 'DevSecOps', gate: '06b', preview: true, scope: 'Run the approved pipeline on the ephemeral runner; no production deploy.' },
    { id: 'sonar', label: 'SonarQube profile', owner: 'DevSecOps', gate: '06d', preview: false, scope: 'Analyse this repository with the approved quality profile.' },
    { id: 'veracode', label: 'Veracode profile', owner: 'DevSecOps', gate: '06d', preview: false, scope: 'Static scan of this repository; sandbox scans only.' },
    { id: 'containerscan', label: 'Container scan (CSA) profile', owner: 'DevSecOps', gate: '06b', preview: true, scope: 'Scan the preview image before it is published.' },
    { id: 'jfrog', label: 'JFrog dependency access', owner: 'DevSecOps', gate: '06d', preview: false, scope: 'Pull approved dependencies through the JFrog proxy.' },
    { id: 'acr', label: 'Azure Container Registry (ACR)', owner: 'Cloud / IT', gate: '06b', preview: true, scope: 'Push and pull this system’s images only.' },
    { id: 'cloud', label: 'Dev runtime and CAF / Terraform (AKS or ACA dev)', owner: 'Cloud / IT', gate: '06b', preview: true, scope: 'Existing approved India dev capacity. New capacity waits for ARB and Cloud/IT approval.' },
    { id: 'network', label: 'Network and DNS', owner: 'Cloud / Network', gate: '06b', preview: true, scope: 'Private route and a preview host name for authorized reviewers.' },
    { id: 'reviewers', label: 'Reviewer access (Entra group for the preview)', owner: 'Identity owner', gate: '06c', preview: true, scope: 'Named business reviewers only, for the preview URL.' },
    { id: 'cert', label: 'TLS certificate', owner: 'Cloud / Network', gate: '10', preview: false, scope: 'Certificate for the system’s runtime host.' },
    { id: 'sso', label: 'Entra SSO scope for the system', owner: 'Identity owner', gate: '14', preview: false, scope: 'Sign-in for the system’s own users; not AIAE sign-in.' },
    { id: 'db', label: 'Database (regional store)', owner: 'Data platform owner', gate: '10a', preview: false, scope: 'Sample data first; no live customer data before approval.' },
    { id: 'metiq', label: 'System MetIQ consumer, certificate and Key Vault credential', owner: 'MetIQ owner', gate: '10a', preview: false, leadTimeDays: 7, scope: 'A separate consumer for this system. Allow at least 7 days; never paste secrets into AIAE.' },
    { id: 'prisma', label: 'Prisma profile and coverage', owner: 'Security', gate: '14', preview: false, scope: 'Runtime security coverage for the deployed system.' }
  ];
  /* AIAE prepares text only. MetLife IT submits and follows up with support outside AIAE. */
  var MANUAL_REQUESTS = [
    { id: 'source', title: 'Source and repository baseline', when: 'During intake and context review (00a / 01c)', needed: 'Before AIAE reads the approved source baseline', owner: 'MetLife IT / Repository Owner', route: 'MetLife source and repository support', access: ['repo'], content: 'Grant scoped read access to the approved lead nurturing source repositories and write access only to the AIAE working branch. Provide the repository URL, branch, approved source inventory, named identity, scope and expiry. Do not grant main-branch write or production access.' },
    { id: 'tools', title: 'Engineering tools and pipeline', when: 'Specify after architecture acceptance (04 / 04a)', needed: 'Before the linked build, scan or preview task (06)', owner: 'MetLife IT / DevSecOps', route: 'MetLife DevSecOps support', access: ['boards', 'pipeline', 'sonar', 'veracode', 'containerscan', 'jfrog'], content: 'Grant this POC scoped Azure Boards, approved runner and pipeline, SonarQube, Veracode, container scan and JFrog profiles. Identify the named service identity, approved quality profiles, permitted repository and branch, evidence of grants and expiry. No production deployment.' },
    { id: 'dev', title: 'India dev runtime, registry and network', when: 'Specify after architecture acceptance (04 / 04a)', needed: 'Before deployed preview build (06b)', owner: 'MetLife IT / Cloud and Network', route: 'MetLife cloud and network support', access: ['acr', 'cloud', 'network'], content: 'Provide approved India dev AKS or ACA capacity, scoped ACR push/pull and private network/DNS route for this POC preview. Supply approved environment, endpoint, named identity, scope, expiry and grant evidence. New capacity requires the recorded ARB and Cloud/IT approval. No SIT, UAT or production access for AIAE.' },
    { id: 'reviewers', title: 'Preview reviewer group', when: 'After reviewer names and preview architecture are approved', needed: 'Before MetLife reviews the deployed preview (06c)', owner: 'MetLife IT / Identity Owner', route: 'MetLife identity support', access: ['reviewers'], content: 'Create or grant the Entra group for named MetLife business reviewers of this POC preview only. Confirm group, reviewer list, preview URL scope, grant evidence and expiry.' },
    { id: 'integration', title: 'System integration prerequisites', when: 'Specify after architecture acceptance (04 / 04a)', needed: 'Before the linked system integration task (10a)', owner: 'MetLife IT / MetIQ and data owners', route: 'MetLife integration and data support', access: ['cert', 'sso', 'db', 'metiq'], content: 'Provide the separate lead nurturing system MetIQ consumer, certificate and Key Vault credential, regional sample-data store, and approved system SSO/TLS scope. Allow at least seven days for MetIQ. Return named identity, scope, expiry and verification evidence; never paste secrets into AIAE.' },
    { id: 'security', title: 'Runtime security profile', when: 'Specify after architecture acceptance (04 / 04a)', needed: 'Before the linked runtime-security task (14)', owner: 'MetLife IT / Security', route: 'MetLife security support', access: ['prisma'], content: 'Provide the approved Prisma profile and coverage for the lead nurturing system runtime, with named identity, scope, expiry and verification evidence.' }
  ];
  var CURRENCY = { JP: 'JPY', IN: 'INR' };
  var GRANT_DAYS = 90;

  function design(sys) { sys.design = sys.design || {}; return sys.design; }
  function now() { return Date.now(); }
  function hash(str) { var h = 5381; for (var i = 0; i < str.length; i++) h = ((h << 5) + h + str.charCodeAt(i)) >>> 0; return h; }

  /* ================================================================ 04a access register */
  function accessState(sys) { var d = design(sys); d.access = d.access || {}; return d.access; }
  function item(id) { return ITEMS.filter(function (x) { return x.id === id; })[0] || null; }
  function register(sys) {
    var st = (sys.design && sys.design.access) || {};
    return ITEMS.map(function (it) {
      var s = st[it.id] || {};
      var status = s.status === 'verified-grant' && !s.sample && !s.approvedBy ? 'not-requested' : s.status || 'not-requested';
      return Object.assign({}, it, { status: status, at: s.at || null, by: s.by || null, expires: s.expires || null, sample: !!s.sample, note: s.note || '', evidence: s.evidence || '', identity: s.identity || '', approvedBy: s.approvedBy || '' });
    });
  }
  /* Moves one item. requested → verified-grant records the scope and expiry; nothing here claims a ticket is a grant. */
  function setAccess(sys, id, status, by, t, opts) {
    var it = item(id);
    if (!it || !STATUS[status]) return false;
    t = t || now();
    var st = accessState(sys), prev = (st[id] && st[id].status) || 'not-requested';
    if (status === 'verified-grant' && prev !== 'requested' && !(opts && opts.force)) return false;
    st[id] = { status: status, at: t, by: by || null, scope: (opts && opts.scope) || it.scope, expires: status === 'verified-grant' ? ((opts && opts.expires) || t + GRANT_DAYS * 86400e3) : null, sample: !!(opts && opts.sample), evidence: (opts && opts.evidence) || '', identity: (opts && opts.identity) || '', approvedBy: (opts && opts.approvedBy) || '' };
    return true;
  }
  function counts(sys) {
    var list = register(sys), c = { total: list.length, verified: 0, requested: 0, blocked: 0, notRequested: 0 };
    list.forEach(function (x) { if (x.status === 'verified-grant') c.verified++; else if (x.status === 'requested') c.requested++; else if (x.status === 'blocked') c.blocked++; else c.notRequested++; });
    return c;
  }
  /* Grants the preview build needs (06a): all must be verified before the build runs. */
  function previewGrants(sys) {
    var list = register(sys).filter(function (x) { return x.preview; });
    var missing = list.filter(function (x) { return x.status !== 'verified-grant' || !x.expires || x.expires <= now(); });
    return { items: list, missing: missing, ok: missing.length === 0 };
  }
  function missingGrants(sys, ids) { return register(sys).filter(function (x) { return ids.indexOf(x.id) !== -1 && (x.status !== 'verified-grant' || !x.expires || x.expires <= now()); }); }
  /* 04a: approving the system architecture also accepts the register. */
  function acceptRegister(sys, by, t) { design(sys).accessAccepted = { by: by || null, at: t || now(), items: ITEMS.length }; }
  function registerAccepted(sys) { return !!(sys.design && sys.design.accessAccepted); }
  /* Sample "all preview grants verified" state for seeded systems and the demo. */
  function seedGrants(sys, ids, by, t) {
    ids.forEach(function (id) { setAccess(sys, id, 'verified-grant', by, t, { force: true, sample: true }); });
  }
  function manualState(sys) { var d = design(sys); d.manualRequests = d.manualRequests || {}; return d.manualRequests; }
  function manualRequests(sys) {
    var state = (sys.design && sys.design.manualRequests) || {};
    return MANUAL_REQUESTS.map(function (template) {
      var record = state[template.id] || {};
      var grants = register(sys).filter(function (x) { return template.access.indexOf(x.id) !== -1; });
      var verified = grants.every(function (x) { return x.status === 'verified-grant' && x.expires > now(); });
      var sample = verified && grants.every(function (x) { return x.sample; });
      return Object.assign({}, template, { confirmedBy: record.confirmedBy || '', evidence: record.evidence || '', identity: record.identity || '', approvedScope: record.scope || '', expires: record.expires || null, status: sample ? 'sample' : verified ? 'approved' : 'needs-confirmation', verified: verified, sample: sample, grants: grants });
    });
  }
  /* A human tells AIAE that MetLife approved access. AIAE does not query or track the support ticket. */
  function recordMetLifeApproval(sys, id, fields, by, t) {
    var template = MANUAL_REQUESTS.filter(function (x) { return x.id === id; })[0];
    if (!template) throw new Error('Unknown access request.');
    if (fields.attested !== 'yes') throw new Error('A MetLife person must confirm that approved access is active.');
    ['confirmedBy', 'evidence', 'identity', 'scope', 'expires'].forEach(function (key) { if (!String(fields[key] || '').trim()) throw new Error('Enter the MetLife approval ' + key + '.'); });
    var expires = Date.parse(String(fields.expires) + 'T23:59:59');
    if (!isFinite(expires) || expires <= (t || now())) throw new Error('Enter a future expiry date.');
    var record = { confirmedBy: String(fields.confirmedBy).trim(), evidence: String(fields.evidence).trim(), identity: String(fields.identity).trim(), scope: String(fields.scope).trim(), expires: expires, recordedBy: by || null, recordedAt: t || now() };
    template.access.forEach(function (accessId) { setAccess(sys, accessId, 'verified-grant', by, t, { force: true, evidence: record.evidence, identity: record.identity, scope: record.scope, expires: expires, approvedBy: record.confirmedBy }); });
    manualState(sys)[id] = record;
    return record;
  }

  /* ================================================================ 04b AI limits */
  function defaultLimits(sys) {
    var cur = CURRENCY[sys && sys.market] || 'INR';
    return {
      tokensPerDay: 2000000, costCeilingPerDay: cur === 'JPY' ? 60000 : 30000, currency: cur, timeoutSec: 30, maxRetries: 2,
      failurePolicy: 'Hold the lead, never send an unreviewed message, and alert the system owner.',
      metiq: { consumerNeeded: true, leadTimeDays: 7, note: 'System MetIQ consumer needed. Allow at least 7 days; it needs its own certificate and Key Vault credential.' }
    };
  }
  function limits(sys) { return Object.assign({}, defaultLimits(sys), (sys.design && sys.design.aiLimits) || {}, { metiq: Object.assign({}, defaultLimits(sys).metiq, ((sys.design && sys.design.aiLimits) || {}).metiq || {}) }); }
  function setLimits(sys, patch, by, t) {
    var d = design(sys), cur = limits(sys), next = Object.assign({}, cur);
    ['tokensPerDay', 'costCeilingPerDay', 'timeoutSec', 'maxRetries'].forEach(function (k) {
      if (patch[k] === undefined) return;
      var n = Number(patch[k]);
      if (!isFinite(n) || n < 0) throw new Error('Enter a number for ' + k);
      next[k] = Math.round(n);
    });
    if (patch.failurePolicy !== undefined) next.failurePolicy = String(patch.failurePolicy).trim() || cur.failurePolicy;
    next.setBy = by || null; next.setAt = t || now();
    d.aiLimits = next;
    return next;
  }
  function limitsValid(sys) {
    var l = limits(sys);
    return l.tokensPerDay > 0 && l.costCeilingPerDay > 0 && l.timeoutSec > 0 && l.maxRetries >= 0 && !!l.failurePolicy;
  }

  /* ================================================================ 04c registration, SAD, ARB */
  var REGISTRATIONS = [
    { id: 'eai-dpc', label: 'EAI / DPC registration', help: 'The system owner records the application and data-protection registration as applicable.', owner: 'System owner' },
    { id: 'rubi', label: 'RUBI decision', help: 'Recorded as applicable. A POC may be marked not applicable with the reason.', owner: 'System owner' },
    { id: 'ruai-pra', label: 'RUAI / PRA decision', help: 'Recorded as applicable. A POC may be marked not applicable with the reason.', owner: 'System owner' }
  ];
  function gov(sys) {
    var d = design(sys);
    d.governance = d.governance || { registration: {}, sad: null, arb: null };
    d.governance.registration = d.governance.registration || {};
    return d.governance;
  }
  function registrations(sys) {
    var g = (sys.design && sys.design.governance) || { registration: {} };
    return REGISTRATIONS.map(function (r) {
      var s = (g.registration || {})[r.id] || {};
      return Object.assign({}, r, { status: s.status || 'pending', ref: s.ref || '', reason: s.reason || '', at: s.at || null, by: s.by || null });
    });
  }
  function refFor(sys, id) {
    var key = id === 'eai-dpc' ? 'EAI' : id === 'rubi' ? 'RUBI' : 'RUAI';
    return key + '-' + (sys.market || 'IN') + '-' + new Date().getFullYear() + '-' + String(100 + hash((sys.id || 'system') + id) % 900);
  }
  /* status: 'recorded' (with a reference) or 'not-applicable' (with the reason). */
  function setRegistration(sys, id, status, by, text, t) {
    if (!REGISTRATIONS.some(function (r) { return r.id === id; })) return false;
    if (status !== 'recorded' && status !== 'not-applicable' && status !== 'pending') return false;
    t = t || now();
    gov(sys).registration[id] = {
      status: status, by: by || null, at: t,
      ref: status === 'recorded' ? (String(text || '').trim() || refFor(sys, id)) : '',
      reason: status === 'not-applicable' ? (String(text || '').trim() || 'Proof of concept: sample data only, no production release.') : ''
    };
    return true;
  }
  function registrationDecided(sys) { return registrations(sys).every(function (r) { return r.status !== 'pending'; }); }
  function sadVersion(sys) { return (AIAE.design && sys.design && AIAE.design.latest ? AIAE.design.latest(sys) : 1) || 1; }
  function sad(sys) { var g = (sys.design && sys.design.governance) || {}; return g.sad || null; }
  /* The SAD is the versioned system architecture + AI architecture + access register + AI limits, ready once both architectures are approved. */
  function sadReady(sys) {
    var a = AIAE.lifecycle.artifact(sys, 'art-architecture'), ai = AIAE.lifecycle.artifact(sys, 'art-ai-architecture');
    return !!(sys.gates && sys.gates.design && sys.gates.design.status === 'approved') || !!(a && a.status === 'approved' && ai && ai.status === 'approved');
  }
  function submitSad(sys, by, t) {
    t = t || now();
    var v = sadVersion(sys);
    gov(sys).sad = { version: v, submittedAt: t, by: by || null, contents: ['System and infrastructure architecture v' + v, 'AI architecture v' + v, 'Access register (' + ITEMS.length + ' items)', 'AI limits and system MetIQ lead time'] };
    return gov(sys).sad;
  }
  /* The ARB approval record: written when the gate is approved (live approval, replay or seeded checkpoint). Idempotent. */
  function recordArb(sys, gateKey, t) {
    t = t || now();
    var g = gov(sys), gate = (sys.gates && sys.gates.arb) || {};
    if (!sad(sys)) submitSad(sys, sys.approvers && sys.approvers.techLead, t);
    var s = sad(sys);
    var n = String(100 + hash((sys.id || 'system') + ':arb') % 900);
    var keep = g.arb && g.arb.id;
    g.arb = {
      id: keep || ('ARB-' + (sys.market || 'IN') + '-' + new Date(t).getFullYear() + '-' + n),
      decision: 'Approved with conditions',
      sadVersion: s.version,
      scope: 'SAD v' + s.version + ': system, infrastructure and AI architecture for India dev and the deployed preview. New cloud capacity and system MetIQ onboarding follow the conditions below.',
      conditions: (g.arb && g.arb.conditions) || [
        { id: 'c1', text: 'Store the system MetIQ credential in Key Vault before any real model call.', met: false },
        { id: 'c2', text: 'Keep all data, calls and logs in the India region.', met: false },
        { id: 'c3', text: 'Send a changed SAD back to ARB if the architecture changes.', met: false }
      ],
      approvedBy: gate.approvedBy || (sys.approvers && sys.approvers.governanceOwner) || null,
      approvedAt: gate.approvedAt || t,
      validUntil: (gate.approvedAt || t) + 365 * 86400e3
    };
    return g.arb;
  }
  function arbRecord(sys) { return (sys.design && sys.design.governance && sys.design.governance.arb) || null; }
  function setCondition(sys, id, met) {
    var a = arbRecord(sys);
    var c = a && a.conditions.filter(function (x) { return x.id === id; })[0];
    if (!c) return false;
    c.met = !!met;
    return true;
  }
  function openConditions(sys) { var a = arbRecord(sys); return a ? a.conditions.filter(function (c) { return !c.met; }) : []; }

  /* ================================================================ 06b preview container + 06c acceptance */
  var PREVIEW_STEPS = [
    { id: 'grants', label: 'Verifying approved runner, scan profiles, registry, runtime, network and reviewer access', tool: 'Grants' },
    { id: 'checkout', label: 'Checking out the approved prototype and requirement versions', tool: 'GitHub' },
    { id: 'tests', label: 'Running tests and scans on sample data', tool: 'Azure Pipelines' },
    { id: 'build', label: 'Building the preview image', tool: 'Docker / BuildKit' },
    { id: 'scan', label: 'Scanning the image', tool: 'CSA' },
    { id: 'push', label: 'Publishing the image to the registry', tool: 'ACR' },
    { id: 'deploy', label: 'Deploying to approved India dev capacity', tool: 'AKS / ACA dev' },
    { id: 'record', label: 'Recording the preview URL, digest and evidence', tool: 'AIAE' }
  ];
  function preview(sys) { return (sys.design && sys.design.preview) || null; }
  function previewBlockers(sys) {
    var out = [], g = sys.gates || {};
    if (!g.plan || g.plan.status !== 'approved') out.push('The Build plan is not approved yet.');
    if (!g.budget || g.budget.status !== 'approved') out.push('Time and budget are not approved yet.');
    var grants = previewGrants(sys);
    if (!grants.ok) out.push('MetLife approval details for preview access are missing: ' + grants.missing.map(function (x) { return x.label.split(':')[0].split(' (')[0]; }).join(', ') + '.');
    return out;
  }
  function protoVersion(sys) { return (sys.design && (sys.design.approvedVersion || sys.design.reviewVersion)) || sadVersion(sys); }
  function previewDigest(sys, version) {
    var seed = (sys.id || 'system') + ':preview:' + version, hex = '';
    for (var i = 0; i < 3; i++) hex += ('00000000' + hash(seed + ':' + i).toString(16)).slice(-8);
    return 'sha256:' + hex.slice(0, 20) + '…';
  }
  function previewUrl(sys, version) {
    return 'preview-' + String(sys.shortName || sys.id || 'system').toLowerCase().replace(/[^a-z0-9]+/g, '-') + '-v' + version + '.dev.aiae.example';
  }
  /* Records a finished build. Each rebuild is a new preview version; feedback and the acceptance stay tied to a version. */
  function recordPreview(sys, t) {
    t = t || now();
    var d = design(sys), prev = d.preview, version = prev ? (prev.version || 1) + (prev.status === 'built' && prev.rebuild ? 1 : 0) : 1;
    var req = (sys.requirements && sys.requirements.version) || 1;
    d.preview = {
      version: version, status: 'built', builtAt: t, protoVersion: protoVersion(sys), requirementsVersion: req,
      url: previewUrl(sys, version), digest: previewDigest(sys, version),
      evidence: PREVIEW_STEPS.map(function (s) { return { id: s.id, label: s.label, tool: s.tool, result: 'passed' }; }),
      reviewers: [sys.approvers && sys.approvers.businessOwner].concat(sys.approvers && sys.approvers.designReviewers || []).filter(Boolean),
      feedback: (prev && prev.feedback) || [], acceptedVersion: null, rebuild: false
    };
    return d.preview;
  }
  function addFeedback(sys, text, screen, by, t) {
    var p = preview(sys);
    if (!p || !String(text || '').trim()) return null;
    var f = { id: 'FB-' + String((p.feedback || []).length + 1).padStart(2, '0'), text: String(text).trim(), screen: screen || '', by: by || null, at: t || now(), previewVersion: p.version, requirementsVersion: p.requirementsVersion, protoVersion: p.protoVersion, status: 'open' };
    p.feedback = (p.feedback || []).concat([f]);
    return f;
  }
  function openFeedback(sys) { var p = preview(sys); return p ? (p.feedback || []).filter(function (f) { return f.status === 'open'; }) : []; }
  function acceptPreview(sys, gateKey, t) {
    var p = preview(sys);
    if (!p) return;
    p.acceptedVersion = p.version; p.acceptedAt = t || now();
    (p.feedback || []).forEach(function (f) { if (f.status === 'open') f.status = 'noted'; });
  }

  /* ================================================================ public helper library */
  AIAE.accessKit = {
    STATUS: STATUS, ITEMS: ITEMS, REGISTRATIONS: REGISTRATIONS, PREVIEW_STEPS: PREVIEW_STEPS,
    register: register, setAccess: setAccess, counts: counts, previewGrants: previewGrants, missingGrants: missingGrants, acceptRegister: acceptRegister, registerAccepted: registerAccepted,
    MANUAL_REQUESTS: MANUAL_REQUESTS, manualRequests: manualRequests, recordMetLifeApproval: recordMetLifeApproval,
    limits: limits, setLimits: setLimits, limitsValid: limitsValid,
    registrations: registrations, setRegistration: setRegistration, registrationDecided: registrationDecided,
    sad: sad, sadReady: sadReady, sadVersion: sadVersion, submitSad: submitSad, recordArb: recordArb, arbRecord: arbRecord, setCondition: setCondition, openConditions: openConditions,
    preview: preview, previewBlockers: previewBlockers, recordPreview: recordPreview, addFeedback: addFeedback, openFeedback: openFeedback, acceptPreview: acceptPreview
  };

  /* ================================================================ gates */
  AIAE.GATES.arb.ready = function (sys) {
    if (!registrationDecided(sys)) return 'EAI/DPC, RUBI and RUAI/PRA decisions are not recorded yet.';
    if (!sad(sys)) return 'The versioned SAD has not been submitted for the ARB walkthrough yet.';
    return null;
  };
  AIAE.GATES.arb.notReadyLabel = 'Record the registration decisions and submit the SAD';
  AIAE.GATES.arb.reviseJob = 'design.arbrevise';
  AIAE.GATES.preview.ready = function (sys) {
    var p = preview(sys);
    if (!p || p.status !== 'built') return 'The preview container has not been built yet.';
    return null;
  };
  AIAE.GATES.preview.notReadyLabel = 'AIAE is preparing the prototype preview';
  AIAE.GATES.preview.reviseJob = 'design.previewrebuild';

  AIAE.onGateApproved('arb', recordArb);
  AIAE.onGateApproved('preview', acceptPreview);

  /* Replays and seeded systems: ARB is approved at the first checkpoint after design; the preview at the first after budget. */
  AIAE.onCheckpoint('plan.ready', function (sys, content, market, t) {
    var by = sys.approvers && sys.approvers.techLead;
    registrations(sys).forEach(function (r) {
      if (r.status === 'pending') setRegistration(sys, r.id, r.id === 'eai-dpc' ? 'recorded' : 'not-applicable', sys.approvers && sys.approvers.businessOwner, '', t);
    });
    acceptRegister(sys, by, t);
    if (!sad(sys)) submitSad(sys, by, t);
    recordArb(sys, 'arb', t);
  });
  AIAE.onCheckpoint('build.provisioning', function (sys, content, market, t) {
    var by = sys.approvers && sys.approvers.prReviewer;
    seedGrants(sys, ITEMS.filter(function (x) { return x.preview || ['boards', 'sonar', 'veracode', 'jfrog'].indexOf(x.id) !== -1; }).map(function (x) { return x.id; }), by, t);
    (arbRecord(sys) ? arbRecord(sys).conditions : []).forEach(function (c) { c.met = true; });
    var p = recordPreview(sys, t);
    acceptPreview(sys, 'preview', t);
    return p;
  });
  AIAE.defineStageView('design', function (sys) {
    var g = sys && sys.gates;
    if (!g) return null;
    if (g.design && g.design.status === 'approved' && g.arb && g.arb.status !== 'approved') return 'governance';
    if (g.budget && g.budget.status === 'approved' && g.preview && g.preview.status !== 'approved') return 'preview';
    return null;
  });

  /* ================================================================ jobs */
  function previewSteps() { return PREVIEW_STEPS.map(function (s) { return { id: s.id, label: s.label, ms: 800 + (hash(s.id) % 5) * 150, agent: 'devops' }; }); }
  AIAE.defineJob('design.previewbuild', {
    agent: 'devops', title: 'Preparing the deployed prototype preview',
    canStart: function (sys) { return previewBlockers(sys).length === 0; },
    steps: previewSteps,
    complete: function (sys) { recordPreview(sys, now()); AIAE.model.refreshGates(sys); }
  });
  /* A UI fix after review rebuilds the preview as a new version (06c → 06b). Feedback stays tied to the version it was given on. */
  AIAE.defineJob('design.previewrebuild', {
    agent: 'devops', title: 'Rebuilding the deployed prototype preview',
    canStart: function (sys) { return previewBlockers(sys).length === 0; },
    steps: previewSteps,
    complete: function (sys) {
      var d = design(sys); if (d.preview) d.preview.rebuild = true;
      recordPreview(sys, now());
      (d.preview.feedback || []).forEach(function (f) { if (f.status === 'open') f.status = 'addressed'; });
      AIAE.lifecycle.markRevised(sys, 'preview', now());
    }
  });
  AIAE.defineJob('design.arbrevise', {
    agent: 'architecture', title: 'Preparing the SAD for resubmission',
    steps: function () {
      return [
        { id: 'read', label: 'Reading the Governance Owner’s request', ms: 900 },
        { id: 'sad', label: 'Updating the SAD notes and open decisions', ms: 1300 },
        { id: 'resubmit', label: 'Preparing the SAD for resubmission', ms: 800 }
      ];
    },
    complete: function (sys) {
      var g = gov(sys); g.sad = null;
      AIAE.lifecycle.markRevised(sys, 'arb', now());
    }
  });
})();
