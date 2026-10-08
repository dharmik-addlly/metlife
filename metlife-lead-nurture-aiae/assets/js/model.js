/* AIAE Lead Nurturing — model.js. Owner: package A1.
 * The lifecycle model: building systems from seed spines, replaying checkpoints (fastForward), gates and approvals,
 * progress %, next step, change impact and invalidation. See docs/CONTRACT.md §4 and design_implementation.md §5.2–5.3.
 *
 * Rules for callers
 * - Lifecycle mutators (approve, requestApproval, requestChanges, invalidate, setMilestone) change the system object
 *   you pass in. Call them inside AIAE.store.commit(label, s => …) so the change is saved and the page re-renders.
 * - Readers (stage, progress, nextStep, canApprove, impactOf, pendingApprovals …) never mutate.
 * - Gate status is refreshed after every commit (locked / not-ready / ready are derived from upstream gates and the
 *   stage's milestones; approved / awaiting / changes-requested / invalidated are kept until something changes them).
 */

/**
 * @typedef {'JP'|'IN'} MarketCode
 * @typedef {'locked'|'not-ready'|'ready'|'awaiting'|'approved'|'changes-requested'|'invalidated'} GateStatus
 * @typedef {'context'|'requirements'|'data'|'design'|'plan'|'code'|'uatRelease'|'uat'|'golive'} GateKey
 * @typedef {'context'|'requirements'|'data'|'design'|'plan'|'build'|'test'|'uat'|'golive'|'monitor'} StageKey
 *
 * @typedef {Object} Person
 * @property {string} id            'u-aiko' | 'p-kenji' …
 * @property {string} name
 * @property {string} initials
 * @property {string} title         job title (sample)
 * @property {string} roleLabel     main role, e.g. 'Data Owner'
 * @property {MarketCode} market
 * @property {boolean} [demoUser]
 * @property {Object<string,string[]>} roles   workspaceId → role keys
 *
 * @typedef {Object} Workspace
 * @property {string} id  @property {string} name  @property {MarketCode} market  @property {string} instance
 * @property {{userId:string, roles:string[]}[]} members
 * @property {Object<string,string|string[]>} approverDefaults
 *
 * @typedef {Object} Gate
 * @property {GateKey} key
 * @property {GateStatus} status
 * @property {number} version            system version the approval applies to
 * @property {string|null} approvedBy    person id (last sign-off)
 * @property {string|null} role          role key of the last sign-off
 * @property {number|null} approvedAt
 * @property {string} comment
 * @property {Object<string,{by:string,at:number,comment:string}>} signoffs   one per required role
 * @property {{status:string, by?:string, role?:string, at:number, version:number, note?:string}[]} history
 * @property {number} [requestedAt] @property {string} [requestedBy] @property {string} [invalidatedReason]
 * @property {{id:string, at:number, by:string, items:Array, status:'open'|'revised'}[]} [changeRequests]
 *
 * @typedef {Object} JobStep
 * @property {string} id @property {string} label @property {string} agent @property {string} detail
 * @property {number} ms @property {'pending'|'running'|'done'|'failed'|'cancelled'} status
 *
 * @typedef {Object} Job
 * @property {string} key @property {'idle'|'running'|'done'|'failed'|'cancelled'} status
 * @property {string} title @property {string} agent
 * @property {number} stepIndex @property {number} progress  0..100
 * @property {number} startedAt @property {number} stepStartedAt @property {number|null} finishedAt
 * @property {string|null} signature @property {number} epoch @property {string|null} error @property {string|null} group
 * @property {JobStep[]} steps
 *
 * @typedef {Object} AuditEvent
 * @property {string} id @property {number} at
 * @property {{type:'human'|'agent'|'system', id:string, role?:string}} actor
 * @property {string} action @property {string|null} gate @property {number} version @property {string} detail
 *
 * @typedef {Object} Message
 * @property {string} id @property {number} at @property {'assistant'|'user'|'event'} role @property {string} text
 * @property {{type:string, ref:string}} [card]
 *
 * @typedef {Object} ChangeRequest
 * @property {string} id 'CHG-01' @property {string} title
 * @property {{type:string, recId?:string}} origin
 * @property {number} baseVersion @property {number} workingVersion
 * @property {'scoping'|'building'|'ready'|'released'|'rolled-back'|'cancelled'} status
 * @property {{scope:Gate, release:Gate}} gates
 * @property {number} createdAt @property {number} [releasedAt]
 *
 * @typedef {Object} ChatSession  (round 2: chat sessions are first-class)
 * @property {string} id @property {string} title @property {string} stage @property {string|null} view
 * @property {number} startedAt @property {number|null} endedAt @property {number} messageCount
 * @property {string|null} outcome  e.g. 'Created context package v1' @property {string[]} artifactIds
 *
 * @typedef {Object} Artifact  (round 2: things AIAE created, in creation order)
 * @property {string} id  defaults to the kind for single-instance kinds ('architecture', 'build-plan' ...)
 * @property {string} kind 'context-summary'|'source-register'|'journey-map'|'requirements'|'data-mapping'|'database-design'|
 *           'architecture'|'build-plan'|'test-scenarios'|'prototype'|'evidence-report'|...
 * @property {string} title @property {string} stage @property {number} version
 * @property {'drafting'|'draft'|'approved'|'needs-input'|'stale'} status
 * @property {number} createdAt @property {number} [updatedAt] @property {string|null} approvedBy @property {number} [approvedAt]
 * @property {string|null} href @property {string[]} builtFrom
 *
 * @typedef {Object} System
 * @property {string} id @property {string} workspaceId @property {MarketCode} market
 * @property {string} contentRef  content library ref ('jp-newsletter' | 'in-common' | a system id)
 * @property {string|null} templateId
 * @property {'building'|'in-use'} status
 * @property {string} name @property {string} shortName @property {string} description @property {string} goal @property {string} type
 * @property {string[]} journeys @property {string[]} segments @property {string[]} products @property {string[]} languages
 * @property {{id:string, label:string, system?:string}[]} leadSources
 * @property {{id:string, label:string, provider:string|null, tier:'active'|'future', note?:string}[]} channels
 * @property {{destination:string, note?:string, fields:string[]}} handoff
 * @property {{id:string, label:string}[]} flow
 * @property {{market:string, journeys:string[], channels:string[], products:string[]}} tags   derived
 * @property {{businessOwner:string, dataOwner:string, designReviewers:string[], securityOwner:string, prReviewer:string,
 *             uatTech:string, uatBiz:string, deploymentOwner:string, opsOwner:string, compliance?:string}} approvers
 * @property {{provider:'azure-repos', org:string, project:string, name:string, defaultBranch:string, workBranch:string,
 *             status:'not-connected'|'checking'|'connected'|'error', connectedAt:number|null}} repo
 * @property {{working:number, live:number|null}} revision
 * @property {Object<GateKey,Gate>} gates
 * @property {Object<string,Job>} jobs
 * @property {Object<string,Object<string,number>>} milestones   stageKey → milestoneId → 0..1 (pages update these)
 * @property {string|null} checkpoint     last replayed checkpoint
 * @property {Object<string,Message[]>} threads
 * @property {AuditEvent[]} audit
 * @property {Object} metrics            hero numbers (CONTRACT §0.9)
 * @property {number} createdAt @property {number} updatedAt
 * @property {{seedId?:string, templateId?:string, overrides?:Object, spine?:Object}} origin
 * @property {Object} context @property {Object} requirements @property {Object} data @property {Object} design
 * @property {Object} plan @property {Object} build @property {Object} test @property {Object} uat @property {Object} golive
 * @property {Object} monitor @property {ChangeRequest[]} changes
 * @property {ChatSession[]} sessions @property {Artifact[]} artifacts
 * @property {{id:string,title:string,stage:string,createdAt:number,updatedAt:number,messages:Message[]}[]} conversationArchives
 */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var R = AIAE.registry;
  var U = AIAE.util;

  /* ---------------------------------------------------------------- tables */
  var GATE_BY_CHECKPOINT = {
    'context.approved': 'context', 'requirements.approved': 'requirements', 'data.approved': 'data',
    'design.approved': 'design', 'plan.approved': 'plan', 'build.approved': 'code', 'test.approved': 'uatRelease',
    'uat.signedoff': 'uat', 'golive.done': 'golive'
  };
  /* Jobs left running (at step 2) by a "running" checkpoint. A job definition can also declare
   * { checkpoint: 'design.running' } to be started by that checkpoint. */
  var RUNNING_JOBS = {
    'context.analysing': ['context.analysis'],
    'design.running': ['design.architecture', 'design.prototype'],
    'plan.running': ['plan.planning', 'plan.testdesign'],
    'build.provisioning': ['sandbox.provision'],
    'build.running': ['build.run'],
    'test.running': ['test.run'],
    'uat.deploying': ['uat.deploy'],
    'change.building': ['change.build']
  };
  /* Generic milestone values set by checkpoints (stage hooks run afterwards and may refine them).
   * "X.approved" checkpoints set every milestone of the stage to 1. */
  var MILESTONES_AT = {
    'context.analysing': { context: { requiredCovered: 1 } },
    'context.ready': { context: { requiredCovered: 1, analysisDone: 1 } },
    'context.answered': { context: { questionsResolved: 1 } },
    'data.mapping': { data: { sourcesConfirmed: 1 } },
    'data.model': { data: { fieldsMapped: 1, conflictsResolved: 1 } },
    'design.done': { design: { architectureReady: 1, prototypeReady: 1 } },
    'plan.review': { plan: { planCreated: 1, testsCreated: 1 } },
    'build.sandboxReady': { build: { sandboxReady: 1 } },
    'build.review': { build: { built: 1 } },
    'test.issue': { test: { scenariosRun: 1, scenariosPassed: 0.96 } },
    'test.fixed': { test: { scenariosRun: 1, scenariosPassed: 1, issuesResolved: 1 } },
    'test.evidence': { test: { scenariosRun: 1, scenariosPassed: 1, issuesResolved: 1 } },
    'uat.testing': { uat: { appSetUp: 1 } },
    'uat.ready': { uat: { appSetUp: 1, scenariosAccepted: 1, issuesClosed: 1 } },
    'golive.readiness': { golive: { readiness: 0.5 } },
    'golive.confirm': { golive: { readiness: 1 } }
  };
  var ROLE_LABELS = {
    requester: 'Requester', businessOwner: 'Business Owner', dataOwner: 'Data Owner',
    designReviewer: 'Design Reviewer', designReviewers: 'Design Reviewer', securityOwner: 'Security Owner',
    prReviewer: 'Code Reviewer', uatTech: 'Technical UAT Approver', uatBiz: 'Business UAT Approver',
    deploymentOwner: 'Deployment Owner', opsOwner: 'Operations Owner', compliance: 'Compliance',
    platformOwner: 'Platform Owner', viewer: 'Viewer'
  };
  var ROLE_RANK = ['businessOwner', 'dataOwner', 'designReviewer', 'prReviewer', 'deploymentOwner', 'opsOwner',
    'securityOwner', 'uatTech', 'uatBiz', 'compliance', 'requester', 'platformOwner', 'viewer'];
  /* sys.approvers key → people role key */
  var PERSON_ROLE = { designReviewers: 'designReviewer' };
  /* Where a milestone is worked on, and the next-step wording (verb + object). */
  var MILESTONE_VIEW = {
    context: { requiredCovered: 'analysis', analysisDone: 'analysis', questionsResolved: 'questions', documentsChecked: 'documents' },
    requirements: { reviewed: 'review', questionsResolved: 'review' },
    data: { sourcesConfirmed: 'sources', fieldsMapped: 'mapping', conflictsResolved: 'mapping', protectionChecked: 'model' },
    design: { architectureReady: 'start', prototypeReady: 'prototype', commentsResolved: 'review', coverage: 'review' },
    plan: { planCreated: 'generate', testsCreated: 'generate', needsResolved: 'plan' },
    build: { sandboxReady: 'sandbox', built: 'build', reviewChecklist: 'changes' },
    test: { scenariosRun: 'running', scenariosPassed: 'results', issuesResolved: 'issue' },
    uat: { appSetUp: 'release', scenariosAccepted: 'testing', issuesClosed: 'testing' },
    golive: { readiness: 'readiness' }
  };
  var NEXT_LABEL = {
    context: { requiredCovered: 'Add your starting documents', analysisDone: 'Check what AIAE understood', questionsResolved: 'Answer AIAE’s questions', documentsChecked: 'Check the documents AIAE drafted' },
    requirements: { reviewed: 'Check your requirements', questionsResolved: 'Resolve the open questions' },
    data: { sourcesConfirmed: 'Confirm your lead data sources', fieldsMapped: 'Check the field mapping', conflictsResolved: 'Resolve the mapping conflict', protectionChecked: 'Check the data protection items' },
    design: { architectureReady: 'Start design', prototypeReady: 'Try the clickable prototype', commentsResolved: 'Resolve the design comments', coverage: 'Check requirement coverage' },
    plan: { planCreated: 'Create the build plan', testsCreated: 'Create the test scenarios', needsResolved: 'Answer what the plan needs from you' },
    build: { sandboxReady: 'Prepare the test sandbox', built: 'Build your system', reviewChecklist: 'Review what changed' },
    test: { scenariosRun: 'Run the tests', scenariosPassed: 'Check the test results', issuesResolved: 'Decide on the open issue' },
    uat: { appSetUp: 'Release to user testing', scenariosAccepted: 'Follow user testing', issuesClosed: 'Close the user testing issues' },
    golive: { readiness: 'Finish the readiness checklist' }
  };
  var GATE_VIEW = { context: 'documents', requirements: 'review', data: 'model', design: 'review', plan: 'tests', code: 'changes', uatRelease: 'evidence', uat: 'testing', golive: 'readiness' };
  var APPROVE_LABEL = {
    context: 'Approve the context package', requirements: 'Approve requirements', data: 'Approve data design', design: 'Approve design',
    plan: 'Approve plan and tests', code: 'Approve changes and start testing', uatRelease: 'Approve the test release',
    uat: 'Sign off user testing', golive: 'Approve hand-over'
  };
  var SEND_LABEL = {
    context: 'Send the context for data approval', requirements: 'Send requirements for approval', data: 'Send the data design for approval',
    design: 'Send the design for review', plan: 'Send the plan for review', code: 'Send the changes for code review',
    uatRelease: 'Send for user testing approval', uat: 'Send for user testing sign-off', golive: 'Send for release approval'
  };
  var HERO_STEP_MIN = 150;          // hero timeline spacing when it is created by ?at= (minutes per checkpoint)
  var approvalSources = [];
  var nextStepOverrides = {};

  /* ---------------------------------------------------------------- small helpers */
  function store() { return AIAE.store; }
  function session() { var s = store() && store().get(); return s ? s.session : null; }
  function demoUserId() { var s = session(); return (s && s.userId) || 'p-priya'; }
  function isDemoUser(id) { var p = AIAE.person(id); return !!(p && p.demoUser) || id === demoUserId(); }
  function userIdOf(user) { return user ? (typeof user === 'string' ? user : user.id) : demoUserId(); }
  function personName(id) { var p = AIAE.person(id); return p ? p.name : (id || 'Someone'); }
  function roleLabel(role) { return ROLE_LABELS[role] || role || ''; }
  function personLabel(id, role) { return personName(id) + (role ? ' · ' + roleLabel(role) : ''); }
  function gateIndex(k) { return AIAE.GATE_ORDER.indexOf(k); }
  function gateStage(k) { return AIAE.GATES[k] ? AIAE.GATES[k].stage : null; }
  function stageGate(stageKey) { var st = AIAE.stage(stageKey); return st ? st.gate : null; }
  function approverIds(sys, role) {
    var v = sys && sys.approvers ? sys.approvers[role] : null;
    if (!v) return [];
    return Array.isArray(v) ? v.slice() : [v];
  }
  function personHasRole(id, wsId, role) {
    var p = AIAE.person(id);
    var roles = p && p.roles ? (p.roles[wsId] || []) : [];
    return roles.indexOf(PERSON_ROLE[role] || role) !== -1;
  }
  function pickApprover(sys, role) {
    var ids = approverIds(sys, role);
    if (role === 'designReviewers') { var other = ids.filter(function (id) { return !isDemoUser(id); })[0]; if (other) return other; }
    return ids[0] || null;
  }
  function newGate(k) {
    return { key: k, status: 'locked', version: 1, approvedBy: null, role: null, approvedAt: null, comment: '', signoffs: {}, history: [] };
  }
  function auditPush(sys, t, actor, action, gate, detail) {
    if (sys.fixture || AIAE.preview) return;
    sys.audit = sys.audit || [];
    sys.audit.push({ id: U.uid('aud'), at: t || Date.now(), actor: actor, action: action, gate: gate || null, version: sys.revision ? sys.revision.working : 1, detail: detail || '' });
  }
  function notify(sys, text, href) {
    var st = store() && store().get();
    if (!st || !st.systems || st.systems[sys.id] !== sys) return;
    st.notifications = st.notifications || [];
    st.notifications.unshift({ id: U.uid('ntf'), at: Date.now(), sysId: sys.id, text: text, href: href || null, read: false });
    if (st.notifications.length > 40) st.notifications.length = 40;
  }
  function jobContentKey(key) {
    var prefix = String(key).split('.')[0];
    var map = { sandbox: 'build', approval: '', change: 'changes' };
    return Object.prototype.hasOwnProperty.call(map, prefix) ? map[prefix] : prefix;
  }
  function contentFor(sys, key) {
    if (!key) return {};
    var out = AIAE.content(sys, key);
    if (key === 'changes' || key === 'change') out = U.deepMerge(AIAE.content(sys, 'changes'), AIAE.content(sys, 'change'));
    return out;
  }
  function deriveTags(sys) {
    return {
      market: sys.market,
      journeys: (sys.journeys || []).slice(),
      channels: (sys.channels || []).filter(function (c) { return c.tier !== 'future'; }).map(function (c) { return c.label; }),
      products: (sys.products || []).slice()
    };
  }

  /* ---------------------------------------------------------------- milestones */
  function milestoneDefs(stageKey) { return (AIAE.MILESTONES[stageKey] || []).map(function (m) { return { id: m[0], weight: m[1], label: m[2] }; }); }
  function setMilestone(sys, stageKey, id, value) {
    sys.milestones = sys.milestones || {};
    sys.milestones[stageKey] = sys.milestones[stageKey] || {};
    sys.milestones[stageKey][id] = U.clamp(Number(value) || 0, 0, 1);
  }
  function milestonesOf(sys, stageKey) {
    var vals = (sys.milestones && sys.milestones[stageKey]) || {};
    return milestoneDefs(stageKey).map(function (m) { return { id: m.id, label: m.label, weight: m.weight, value: U.clamp(Number(vals[m.id]) || 0, 0, 1) }; });
  }
  function milestonesComplete(sys, stageKey) { return milestonesOf(sys, stageKey).every(function (m) { return m.value >= 0.999; }); }
  function completeStageMilestones(sys, stageKey) { milestoneDefs(stageKey).forEach(function (m) { setMilestone(sys, stageKey, m.id, 1); }); }

  /* ---------------------------------------------------------------- gates */
  function pendingRoles(sys, gateKey) {
    var def = AIAE.GATES[gateKey], g = sys.gates[gateKey];
    if (!def || !g) return [];
    return def.roles.filter(function (r) { return !(g.signoffs && g.signoffs[r]); });
  }
  function runningStageJob(sys, stageKey) {
    var keys = Object.keys(sys.jobs || {});
    for (var i = 0; i < keys.length; i++) {
      var j = sys.jobs[keys[i]];
      if (j.status === 'running' && jobStage(keys[i]) === stageKey) return j;
    }
    return null;
  }
  function jobStage(key) {
    var prefix = String(key).split('.')[0];
    if (prefix === 'sandbox') return 'build';
    if (prefix === 'approval') return gateStage(String(key).split('.')[1]);
    return prefix;
  }
  function refreshGates(sys) {
    if (!sys || !sys.gates) return sys;
    AIAE.GATE_ORDER.forEach(function (k, i) {
      var g = sys.gates[k];
      if (!g) { g = sys.gates[k] = newGate(k); }
      if (['approved', 'awaiting', 'changes-requested', 'invalidated'].indexOf(g.status) !== -1) return;
      var prevOk = i === 0 || sys.gates[AIAE.GATE_ORDER[i - 1]].status === 'approved';
      if (!prevOk) g.status = 'locked';
      else g.status = milestonesComplete(sys, gateStage(k)) ? 'ready' : 'not-ready';
    });
    return sys;
  }
  function goLive(sys, t) {
    var wasLive = sys.revision.live;
    sys.revision.live = sys.revision.working;
    sys.status = 'in-use';
    sys.liveAt = t;
    if (wasLive !== sys.revision.live) {
      var m = AIAE.market(sys.market) || {};
      auditPush(sys, t, { type: 'system', id: 'aiae' }, 'released', 'golive',
        'Version ' + sys.revision.live + (m.goLiveMode === 'poc' ? ' handed over to the Japan POC environment (sample traffic).' : ' released to the pilot.'));
    }
  }

  /* ---------------------------------------------------------------- lifecycle: approvals */
  function inferRole(sys, gateKey, by, pending) {
    var mine = pending.filter(function (r) { return approverIds(sys, r).indexOf(by) !== -1; })[0];
    if (mine) return mine;
    if (gateKey === 'code' && isDemoUser(by) && pending.indexOf('prReviewer') !== -1) return 'prReviewer';
    var byWs = pending.filter(function (r) { return personHasRole(by, sys.workspaceId, r); })[0];
    return byWs || pending[0] || AIAE.GATES[gateKey].roles[0];
  }
  /**
   * Records a sign-off. A gate is approved once every required role has signed. Partial sign-off leaves it 'awaiting'
   * and (unless opts.requestOthers === false) sends it to the remaining named approvers.
   * @returns {{ok:boolean, approved:boolean, pending:string[], reason?:string}}
   */
  function approve(sys, gateKey, opts) {
    opts = opts || {};
    var g = sys && sys.gates ? sys.gates[gateKey] : null;
    var def = AIAE.GATES[gateKey];
    if (!g || !def) return { ok: false, approved: false, pending: [], reason: 'This approval does not exist.' };
    if (g.status === 'approved') return { ok: true, approved: true, pending: [] };
    var by = opts.by || demoUserId();
    var before = pendingRoles(sys, gateKey);
    if (!opts.replay) {
      var capability = canApprove(sys, gateKey, by);
      if (!capability.ok) return { ok: false, approved: false, pending: before, reason: capability.reasons[0] || 'Only a named approver can record this decision.' };
      if (opts.role && (before.indexOf(opts.role) === -1 || (approverIds(sys, opts.role).indexOf(by) === -1 && !(gateKey === 'code' && opts.role === 'prReviewer' && isDemoUser(by))))) {
        return { ok: false, approved: false, pending: before, reason: 'You are not the pending approver for this role.' };
      }
    }
    var role = opts.role && before.indexOf(opts.role) !== -1 ? opts.role : inferRole(sys, gateKey, by, before);
    var t = opts.at || Date.now();
    g.signoffs = g.signoffs || {};
    g.signoffs[role] = { by: by, at: t, comment: opts.comment || '' };
    var pending = pendingRoles(sys, gateKey);
    var version = sys.revision.working;
    if (!pending.length) {
      g.status = 'approved';
      g.approvedBy = by; g.role = role; g.approvedAt = t; g.version = version; g.comment = opts.comment || '';
      g.invalidatedReason = null;
      g.history.push({ status: 'approved', by: by, role: role, at: t, version: version, note: opts.comment || '', signoffs: U.clone(g.signoffs) });
      auditPush(sys, t, { type: 'human', id: by, role: role }, 'approved', gateKey, def.label + ' approved by ' + personLabel(by, role) + ' (Version ' + version + ').');
      (sys.artifacts || []).forEach(function (a) {
        if (a.stage === def.stage && (a.status === 'draft' || a.status === 'needs-input')) { a.status = 'approved'; a.approvedBy = by; a.approvedAt = t; }
      });
      if (gateKey === 'golive') goLive(sys, t);
      if (!opts.replay) notify(sys, def.label + ' approved by ' + personName(by), AIAE.nav ? AIAE.nav.stageHref(sys, def.stage) : null);
    } else {
      g.status = 'awaiting';
      g.history.push({ status: 'signed', by: by, role: role, at: t, version: version, note: opts.comment || '' });
      auditPush(sys, t, { type: 'human', id: by, role: role }, 'signed off', gateKey,
        def.label + ': ' + personLabel(by, role) + ' signed off. Waiting for ' + pending.map(roleLabel).join(' and ') + '.');
    }
    sys.updatedAt = t;
    refreshGates(sys);
    if (pending.length && !opts.replay && opts.requestOthers !== false) requestApproval(sys, gateKey, { by: by, quiet: true });
    return { ok: true, approved: !pending.length, pending: pending };
  }
  /** Demo helper: approve as the named persona for one role, or for every pending role. */
  function approveAsPersonas(sys, gateKey, role) {
    var roles = role ? [role] : pendingRoles(sys, gateKey);
    var res = null;
    roles.forEach(function (r) {
      var id = pickApprover(sys, r);
      if (id) res = approve(sys, gateKey, { by: id, role: r, comment: 'Approved (demo).', requestOthers: false });
    });
    return res || { ok: false, approved: false, pending: pendingRoles(sys, gateKey) };
  }
  /**
   * Can this user approve now?
   * reasons = what blocks approval for anyone (upstream gate, unfinished milestones, a running job);
   * roleOk = the user is a named approver for a role that still has to sign (code gate: the demo user is allowed).
   */
  function canApprove(sys, gateKey, user) {
    var res = { ok: false, ready: false, reasons: [], warnings: [], roleOk: false, role: null, needsRole: null, approverIds: [], pendingRoles: [], waitingFor: [], approved: false };
    var g = sys && sys.gates ? sys.gates[gateKey] : null;
    var def = AIAE.GATES[gateKey];
    if (!g || !def) { res.reasons.push('This approval does not exist.'); return res; }
    var uid = userIdOf(user);
    if (g.status === 'approved') {
      res.approved = true;
      res.reasons.push('Already approved by ' + personName(g.approvedBy) + ' on ' + U.fmtDate(g.approvedAt, sys.market) + '.');
      return res;
    }
    var idx = gateIndex(gateKey);
    if (idx > 0) {
      var prevKey = AIAE.GATE_ORDER[idx - 1];
      if (sys.gates[prevKey].status !== 'approved') res.reasons.push(AIAE.GATES[prevKey].label + ' must be approved first.');
    }
    milestonesOf(sys, def.stage).forEach(function (m) { if (m.value < 0.999) res.reasons.push('Not done yet: ' + m.label.toLowerCase() + '.'); });
    var job = runningStageJob(sys, def.stage);
    if (job && String(job.key).indexOf('approval.') !== 0) res.reasons.push((job.title || 'An AIAE job') + ' is still running.');
    if (g.status === 'changes-requested') {
      var cr = (g.changeRequests || [])[(g.changeRequests || []).length - 1];
      res.warnings.push('Changes were requested' + (cr ? ' on ' + U.fmtDate(cr.at, sys.market) : '') + '. Check the revised draft before approving.');
    }
    if (g.status === 'invalidated') res.warnings.push('Check this again: ' + (g.invalidatedReason || 'an earlier step changed') + '.');
    var pending = pendingRoles(sys, gateKey);
    res.pendingRoles = pending;
    pending.forEach(function (r) { approverIds(sys, r).forEach(function (id) { if (res.approverIds.indexOf(id) === -1) res.approverIds.push(id); }); });
    var mine = pending.filter(function (r) {
      return approverIds(sys, r).indexOf(uid) !== -1 || (gateKey === 'code' && r === 'prReviewer' && isDemoUser(uid));
    });
    res.roleOk = mine.length > 0;
    res.role = mine[0] || null;
    res.roleLabel = res.role ? roleLabel(res.role) : null;
    res.needsRole = res.roleOk ? null : (pending[0] ? roleLabel(pending[0]) : null);
    res.waitingFor = pending.filter(function (r) { return mine.indexOf(r) === -1; }).map(function (r) {
      var ids = approverIds(sys, r);
      return { role: r, roleLabel: roleLabel(r), ids: ids, names: ids.map(personName) };
    });
    res.awaiting = g.status === 'awaiting';
    res.ready = res.reasons.length === 0;
    res.ok = res.ready && res.roleOk;
    return res;
  }
  /** Sends a gate to its named approvers. The request remains pending until those people act. */
  function requestApproval(sys, gateKey, opts) {
    opts = opts || {};
    var g = sys && sys.gates ? sys.gates[gateKey] : null;
    var def = AIAE.GATES[gateKey];
    if (!g || !def) return { ok: false, reason: 'This approval does not exist.' };
    if (g.status === 'approved') return { ok: true, approved: true, approverIds: [] };
    var capability = canApprove(sys, gateKey, opts.by || demoUserId());
    if (!capability.ready) return { ok: false, reason: capability.reasons[0] };
    var pending = pendingRoles(sys, gateKey);
    var ids = [];
    pending.forEach(function (r) { approverIds(sys, r).forEach(function (id) { if (ids.indexOf(id) === -1) ids.push(id); }); });
    if (!ids.length) return { ok: false, reason: 'Assign the required approvers before sending this request.' };
    if (g.status === 'awaiting') return { ok: true, approved: false, approverIds: ids, pending: pending, job: null };
    var t = Date.now();
    var by = opts.by || demoUserId();
    g.status = 'awaiting';
    g.requestedAt = t;
    g.requestedBy = by;
    if (!opts.quiet) {
      g.history.push({ status: 'awaiting', by: by, at: t, version: sys.revision.working, note: 'Sent for approval' });
      auditPush(sys, t, { type: 'human', id: by }, 'sent for approval', gateKey, def.label + ' sent to ' + ids.map(function (id) { return personName(id); }).join(', ') + '.');
    }
    refreshGates(sys);
    return { ok: true, approved: false, approverIds: ids, pending: pending, job: null };
  }
  /** Requests changes on a gate. If it (or a later gate) was approved, later approvals are invalidated first.
   *  Starts '<stage>.revise' if a page package defined it; its completion puts the gate back to not-ready/ready. */
  function requestChanges(sys, gateKey, items, opts) {
    opts = opts || {};
    var g = sys && sys.gates ? sys.gates[gateKey] : null;
    var def = AIAE.GATES[gateKey];
    if (!g || !def) return { ok: false, reason: 'This approval does not exist.' };
    var t = Date.now();
    var by = opts.by || demoUserId();
    var idx = gateIndex(gateKey);
    var anyApproved = AIAE.GATE_ORDER.slice(idx).some(function (k) { return ['approved', 'awaiting'].indexOf(sys.gates[k].status) !== -1; });
    var impact = anyApproved ? invalidate(sys, gateKey, 'Changes requested on ' + def.label.toLowerCase()) : null;
    var list = Array.isArray(items) ? items : (items ? [items] : []);
    g.changeRequests = g.changeRequests || [];
    var cr = { id: 'CR-' + String(g.changeRequests.length + 1).padStart(2, '0'), at: t, by: by, items: U.clone(list), status: 'open' };
    g.changeRequests.push(cr);
    g.status = 'changes-requested';
    g.signoffs = {};
    g.history.push({ status: 'changes-requested', by: by, at: t, version: sys.revision.working, note: U.plural(list.length, 'change') + ' requested' });
    auditPush(sys, t, { type: 'human', id: by }, 'requested changes', gateKey, def.label + ': ' + U.plural(list.length, 'change') + ' requested.');
    var jobKey = def.stage + '.revise';
    var started = false;
    if (AIAE.jobs && R.jobDefs[jobKey]) { AIAE.jobs.start(sys.id, jobKey); started = true; }
    refreshGates(sys);
    return { ok: true, request: cr, impact: impact, reviseJob: started ? jobKey : null };
  }
  /** Called by jobs when '<stage>.revise' completes. */
  function markRevised(sys, gateKey, t) {
    var g = sys.gates[gateKey];
    if (!g || g.status !== 'changes-requested') return;
    var cr = (g.changeRequests || [])[(g.changeRequests || []).length - 1];
    if (cr) { cr.status = 'revised'; cr.revisedAt = t; }
    g.status = 'not-ready';
    g.revisedAt = t;
    g.history.push({ status: 'revised', at: t, version: sys.revision.working, note: 'AIAE revised the draft' });
    auditPush(sys, t, { type: 'agent', id: 'aiae' }, 'revised', gateKey, AIAE.GATES[gateKey].label + ': AIAE prepared a revised draft.');
    refreshGates(sys);
  }

  /* ---------------------------------------------------------------- lifecycle: impact & invalidation */
  function impactOf(sys, fromGate) {
    var idx = gateIndex(fromGate);
    var bump = !!(sys && sys.revision && sys.revision.live !== null && sys.revision.live !== undefined && sys.revision.live === sys.revision.working);
    var out = { gates: [], count: 0, artifacts: [], revisionBump: bump, live: sys ? sys.revision.live : null, working: sys ? sys.revision.working : 1 };
    out.nextWorking = bump ? out.working + 1 : out.working;
    if (idx < 0 || !sys) return out;
    AIAE.GATE_ORDER.slice(idx).forEach(function (k) {
      var g = sys.gates[k];
      var signed = g.signoffs && Object.keys(g.signoffs).length;
      if (g.status !== 'approved' && !(g.status === 'awaiting' && signed)) return;
      var stageKey = gateStage(k);
      var lastBy = g.approvedBy || (signed ? g.signoffs[Object.keys(g.signoffs)[0]].by : null);
      var lastAt = g.approvedAt || (signed ? g.signoffs[Object.keys(g.signoffs)[0]].at : null);
      var name = personName(lastBy);
      out.gates.push({
        key: k, label: AIAE.GATES[k].label, stage: stageKey, status: g.status, approvedBy: lastBy, approvedByName: name,
        role: g.role, roleLabel: roleLabel(g.role), at: lastAt, version: g.version,
        text: AIAE.GATES[k].label + ' · Version ' + g.version + ' (' + name + ', ' + (lastAt ? U.fmtDate(lastAt, sys.market) : '') + ')'
      });
      out.artifacts.push(AIAE.stageLabel(stageKey, sys.market) + ' · Version ' + g.version);
    });
    out.count = out.gates.length;
    return out;
  }
  /**
   * Clears approvals from fromGate onwards: fromGate is reopened, later approved/awaiting gates become 'invalidated'
   * (history kept). Upstream gates are never cleared. If the working version is live, a new working version starts,
   * the live one is kept and upstream approvals carry forward. Running jobs of later stages are cancelled.
   */
  function invalidate(sys, fromGate, reason) {
    var impact = impactOf(sys, fromGate);
    var idx = gateIndex(fromGate);
    if (idx < 0) return impact;
    var t = Date.now();
    var why = reason || 'An earlier step changed';
    AIAE.GATE_ORDER.slice(idx).forEach(function (k, n) {
      var g = sys.gates[k];
      var had = g.status === 'approved' || g.status === 'awaiting';
      if (!had) return;
      var prev = { approvedBy: g.approvedBy, role: g.role, approvedAt: g.approvedAt, version: g.version, signoffs: U.clone(g.signoffs || {}) };
      g.history.push({ status: n === 0 ? 'reopened' : 'invalidated', at: t, version: g.version, note: why, previous: prev });
      g.status = n === 0 ? 'not-ready' : 'invalidated';
      g.invalidatedReason = n === 0 ? null : why;
      g.invalidatedAt = n === 0 ? null : t;
      g.approvedBy = null; g.role = null; g.approvedAt = null; g.comment = ''; g.signoffs = {};
      var stageKey = gateStage(k);
      (sys.artifacts || []).forEach(function (a) {
        if (a.stage !== stageKey) return;
        if (n === 0 && a.status === 'approved') { a.status = 'draft'; a.approvedBy = null; a.updatedAt = t; }
        else if (n > 0 && (a.status === 'approved' || a.status === 'draft' || a.status === 'needs-input')) { a.status = 'stale'; a.updatedAt = t; }
      });
    });
    var fromStageIdx = AIAE.stages.map(function (s) { return s.key; }).indexOf(gateStage(fromGate));
    Object.keys(sys.jobs || {}).forEach(function (key) {
      var j = sys.jobs[key];
      if (j.status !== 'running') return;
      var si = AIAE.stages.map(function (s) { return s.key; }).indexOf(jobStage(key));
      var approvalOfCleared = String(key).indexOf('approval.') === 0 && gateIndex(String(key).split('.')[1]) >= idx;
      if ((si > fromStageIdx && si !== -1) || approvalOfCleared) {
        j.status = 'cancelled'; j.epoch = (j.epoch || 0) + 1; j.finishedAt = t; j.error = null;
        (j.steps || []).forEach(function (s) { if (s.status === 'running') s.status = 'cancelled'; });
      }
    });
    if (impact.revisionBump) {
      var prevVersion = sys.revision.working;
      sys.revision.working = prevVersion + 1;
      var carried = [];
      AIAE.GATE_ORDER.slice(0, idx).forEach(function (k) {
        var g = sys.gates[k];
        if (g.status !== 'approved') return;
        g.history.push({ status: 'carried', at: t, version: sys.revision.working, note: 'Carried forward from Version ' + g.version });
        g.carriedFrom = g.version;
        g.version = sys.revision.working;
        carried.push(AIAE.GATES[k].label);
      });
      auditPush(sys, t, { type: 'system', id: 'aiae' }, 'started version', fromGate,
        'Started Version ' + sys.revision.working + '; Version ' + sys.revision.live + ' stays live.' +
        (carried.length ? ' Unchanged approvals carried forward: ' + carried.join(', ') + '.' : ''));
    }
    auditPush(sys, t, { type: 'human', id: demoUserId() }, 'cleared approvals', fromGate,
      why + '. ' + (impact.count ? 'Cleared: ' + impact.gates.map(function (x) { return x.label; }).join(', ') + '.' : 'No approvals were cleared.'));
    sys.updatedAt = t;
    refreshGates(sys);
    return impact;
  }

  /* ---------------------------------------------------------------- lifecycle: stage status & progress */
  function stageInfo(sys, key) {
    var st = AIAE.stage(key);
    var res = { key: key, label: st ? AIAE.stageLabel(st, sys && sys.market) : key, status: 'locked', pct: 0, blockers: [], gate: null, gateStatus: null, milestones: [] };
    if (!st || !sys) return res;
    if (key === 'monitor') {
      var allApproved = AIAE.GATE_ORDER.every(function (k) { return sys.gates[k].status === 'approved'; });
      res.pct = null;
      if (sys.status === 'in-use') res.status = allApproved ? 'current' : 'available';
      else {
        res.status = 'locked';
        var m = AIAE.market(sys.market) || {};
        res.blockers.push(m.goLiveMode === 'poc' ? 'Unlocks after hand-over to the Japan POC environment.' : 'Unlocks after the pilot release.');
      }
      res.health = (sys.monitor && sys.monitor.health && sys.monitor.health.status) || (sys.status === 'in-use' ? 'healthy' : null);
      return res;
    }
    var g = sys.gates[st.gate];
    res.gate = st.gate;
    res.gateStatus = g.status;
    res.milestones = milestonesOf(sys, key);
    var idx = gateIndex(st.gate);
    var prevKey = idx > 0 ? AIAE.GATE_ORDER[idx - 1] : null;
    var prevOk = !prevKey || sys.gates[prevKey].status === 'approved';
    if (g.status === 'approved') { res.status = 'done'; res.pct = 100; return res; }
    if (g.status === 'invalidated') {
      res.status = 'invalidated'; res.pct = 0;
      res.blockers.push('Needs redo: ' + (g.invalidatedReason || 'an earlier step changed') + '.');
      return res;
    }
    if (!prevOk) {
      res.status = 'locked'; res.pct = 0;
      res.blockers.push('Unlocks when ' + AIAE.GATES[prevKey].label.toLowerCase() + ' ' + (/s$/.test(AIAE.GATES[prevKey].label) ? 'are' : 'is') + ' approved.');
      return res;
    }
    var firstOpen = AIAE.GATE_ORDER.filter(function (k) { return sys.gates[k].status !== 'approved'; })[0];
    res.status = firstOpen === st.gate ? 'current' : 'available';
    var sum = 0;
    res.milestones.forEach(function (m) {
      sum += m.weight * m.value;
      if (m.value < 0.999) res.blockers.push(m.label);
    });
    res.pct = Math.min(90, Math.round(sum));
    return res;
  }
  function progress(sys) {
    var out = { overallPct: 0, currentStage: 'context', current: 'context', stages: {} };
    if (!sys) return out;
    var total = 0;
    AIAE.stages.forEach(function (st) {
      var info = stageInfo(sys, st.key);
      out.stages[st.key] = info;
      var w = AIAE.STAGE_WEIGHTS[st.key];
      if (w && typeof info.pct === 'number') total += w * info.pct / 100;
    });
    out.overallPct = Math.round(total);
    var firstOpen = AIAE.GATE_ORDER.filter(function (k) { return sys.gates[k].status !== 'approved'; })[0];
    out.currentStage = out.current = firstOpen ? gateStage(firstOpen) : 'monitor';
    return out;
  }
  function needsYou(sys, stageKey, user) {
    var gk = stageGate(stageKey);
    if (!gk || !sys) return false;
    var g = sys.gates[gk];
    if (['ready', 'awaiting'].indexOf(g.status) === -1) return false;
    var c = canApprove(sys, gk, user);
    return c.roleOk && (g.status === 'awaiting' || c.ready);
  }
  function gateStatusText(sys, gateKey, user) {
    var g = sys && sys.gates ? sys.gates[gateKey] : null;
    if (!g) return '';
    switch (g.status) {
      case 'approved': return 'Approved by ' + personName(g.approvedBy) + ' · ' + U.fmtDate(g.approvedAt, sys.market);
      case 'awaiting': {
        var c = canApprove(sys, gateKey, user);
        if (c.roleOk) return 'Waiting for you';
        var names = [];
        c.waitingFor.forEach(function (w) { w.names.forEach(function (n) { if (names.indexOf(n) === -1) names.push(n); }); });
        return 'Waiting for ' + (names.join(' and ') || 'approval');
      }
      case 'changes-requested': return 'Changes requested';
      case 'invalidated': return 'Needs redo';
      case 'ready': return 'Ready for approval';
      case 'locked': return 'Locked';
      default: {
        var anyDone = milestonesOf(sys, gateStage(gateKey)).some(function (m) { return m.value > 0; });
        return anyDone ? 'In progress' : 'Not started';
      }
    }
  }
  function stageStatusText(sys, stageKey, user) {
    var info = stageInfo(sys, stageKey);
    if (stageKey === 'monitor') {
      if (info.status === 'locked') return 'Locked';
      var m = AIAE.market(sys.market) || {};
      return m.goLiveMode === 'poc' ? 'POC · sample traffic' : 'Pilot';
    }
    if (info.status === 'done') return 'Done';
    if (info.status === 'locked') return 'Locked';
    if (info.status === 'invalidated') return 'Needs redo';
    if (needsYou(sys, stageKey, user)) return 'Needs you';
    return info.pct + '%';
  }

  /* ---------------------------------------------------------------- lifecycle: next step */
  function changeView(chg) {
    return ({ scoping: 'scope', building: 'build-test', testing: 'build-test', 'user-check': 'user-check', ready: 'release' })[chg.status] || 'scope';
  }
  function nextStep(sys, user) {
    if (!sys) return { label: 'Open a lead nurturing system', href: AIAE.nav.href('systems', {}), stage: null, kind: 'nav' };
    var nav = AIAE.nav;
    var p = progress(sys);
    var open = (sys.changes || []).filter(function (c) { return ['released', 'rolled-back', 'cancelled'].indexOf(c.status) === -1; })[0];
    if (p.currentStage === 'monitor') {
      if (open) return { label: 'Continue the change: ' + open.title, href: nav.href('change', { sys: sys.id, view: changeView(open) }), stage: 'change', view: changeView(open), kind: 'task' };
      return { label: 'Check monitoring', href: nav.href('operations', { sys: sys.id, view: 'overview' }), stage: 'monitor', view: 'overview', kind: 'monitor' };
    }
    var stageKey = p.currentStage;
    var st = AIAE.stage(stageKey);
    var gk = st.gate;
    if (typeof nextStepOverrides[stageKey] === 'function') {
      try {
        var custom = nextStepOverrides[stageKey](sys, user);
        if (custom && custom.label) {
          return Object.assign({ stage: stageKey, kind: 'task' }, custom, {
            href: custom.href || nav.href(st.page, { sys: sys.id, view: custom.view || nav.bestView(sys, stageKey) })
          });
        }
      } catch (e) { console.error('AIAE: next-step override failed for ' + stageKey, e); }
    }
    var g = sys.gates[gk];
    var market = AIAE.market(sys.market) || {};
    var gateView = GATE_VIEW[gk];
    var link = function (view) { return nav.href(st.page, { sys: sys.id, view: view }); };
    var c = canApprove(sys, gk, user);
    if (g.status === 'awaiting') {
      if (c.roleOk) return { label: approveLabel(gk, market), href: link(gateView), stage: stageKey, view: gateView, kind: 'approve' };
      var names = [];
      c.waitingFor.forEach(function (w) { w.ids.forEach(function (id) { var n = personLabel(id, w.role); if (names.indexOf(n) === -1) names.push(n); }); });
      return { label: 'Waiting for ' + (names.join(' and ') || 'approval'), href: link(gateView), stage: stageKey, view: gateView, kind: 'wait' };
    }
    if (g.status === 'changes-requested') {
      var job = runningStageJob(sys, stageKey);
      return { label: job ? 'AIAE is revising the draft' : 'Check the revised draft', href: link(gateView), stage: stageKey, view: gateView, kind: job ? 'wait' : 'task' };
    }
    var running = runningStageJob(sys, stageKey);
    if (running) {
      var rv = AIAE.nav.bestView(sys, stageKey);
      return { label: (running.title || 'AIAE is working') + ' (in progress)', href: link(rv), stage: stageKey, view: rv, kind: 'wait' };
    }
    var todo = milestonesOf(sys, stageKey).filter(function (m) { return m.value < 0.999; })[0];
    if (todo) {
      var label = (NEXT_LABEL[stageKey] || {})[todo.id] || todo.label;
      if (stageKey === 'context' && todo.id === 'questionsResolved') {
        var total = (sys.metrics && sys.metrics.questions) || 12;
        var left = Math.max(1, Math.round(total * (1 - todo.value)));
        label += ' (' + left + ')';
      }
      if (stageKey === 'golive' && todo.id === 'readiness') label = market.goLiveMode === 'poc' ? 'Finish the hand-over checklist' : 'Finish the go-live checklist';
      var view = (MILESTONE_VIEW[stageKey] || {})[todo.id] || gateView;
      if (stageKey === 'context' && todo.id === 'questionsResolved' && sys.checkpoint === 'context.ready') {
        /* Round 2: after reading, AIAE first shows what it understood; the conversation starts when the user is ready. */
        label = 'Check what AIAE understood';
        view = 'analysis';
      }
      return { label: label, href: link(view), stage: stageKey, view: view, kind: 'task', milestone: todo.id };
    }
    if (c.roleOk) return { label: approveLabel(gk, market), href: link(gateView), stage: stageKey, view: gateView, kind: 'approve' };
    return { label: SEND_LABEL[gk] || 'Send for approval', href: link(gateView), stage: stageKey, view: gateView, kind: 'send' };
  }
  function approveLabel(gk, market) {
    if (gk === 'golive') return market && market.goLiveMode === 'pilot' ? 'Approve the pilot release' : 'Approve hand-over';
    return APPROVE_LABEL[gk] || 'Approve';
  }

  /* ---------------------------------------------------------------- approvals inbox */
  function inboxItem(sys, gateKey, user) {
    var g = sys.gates[gateKey];
    var def = AIAE.GATES[gateKey];
    var c = canApprove(sys, gateKey, user);
    var idx = gateIndex(gateKey);
    var nextGate = AIAE.GATE_ORDER[idx + 1];
    var nextStage = nextGate ? gateStage(nextGate) : 'monitor';
    var waiting = [];
    c.waitingFor.forEach(function (w) { w.ids.forEach(function (id) { waiting.push({ id: id, name: personName(id), role: w.role, roleLabel: w.roleLabel }); }); });
    return {
      id: sys.id + ':' + gateKey, kind: 'gate', sysId: sys.id, sysName: sys.name, sysShortName: sys.shortName || sys.name,
      workspaceId: sys.workspaceId, market: sys.market, gate: gateKey, label: def.label, stage: def.stage,
      status: g.status, forMe: c.roleOk, ready: c.ready, reasons: c.reasons, role: c.role, roleLabel: c.roleLabel,
      waitingFor: waiting, since: g.requestedAt || g.invalidatedAt || sys.updatedAt, approvedAt: g.approvedAt, approvedBy: g.approvedBy,
      version: g.version, unlocks: AIAE.stageLabel(nextStage, sys.market),
      href: AIAE.nav.href(AIAE.stage(def.stage).page, { sys: sys.id, view: GATE_VIEW[gateKey] }),
      statusText: gateStatusText(sys, gateKey, user)
    };
  }
  function allSystems(st) { return st && st.systems ? Object.keys(st.systems).map(function (id) { return st.systems[id]; }) : []; }
  function extraApprovals(st, user) {
    var out = [];
    approvalSources.forEach(function (fn) {
      try { out = out.concat(fn(st, user) || []); } catch (e) { console.error('AIAE: approval source failed', e); }
    });
    return out;
  }
  /** Decisions waiting for this user, across workspaces (bell count). */
  function pendingApprovals(st, user) {
    var items = [];
    allSystems(st).forEach(function (sys) {
      AIAE.GATE_ORDER.forEach(function (k) {
        var g = sys.gates[k];
        if (g.status !== 'awaiting' && g.status !== 'ready') return;
        var item = inboxItem(sys, k, user);
        if (item.forMe && (g.status === 'awaiting' || item.ready)) items.push(item);
      });
    });
    items = items.concat(extraApprovals(st, user).filter(function (x) { return x.forMe && x.status !== 'approved' && x.status !== 'done'; }));
    return items.sort(function (a, b) { return (b.since || 0) - (a.since || 0); });
  }
  /** Approvals page groups: waiting for you · waiting for others (workspaces where the user has a role) · done. */
  function approvalsInbox(st, user) {
    var uid = userIdOf(user);
    var person = AIAE.person(uid);
    var myWs = person && person.roles ? Object.keys(person.roles) : [];
    var out = { waitingForYou: pendingApprovals(st, user), waitingForOthers: [], done: [] };
    allSystems(st).forEach(function (sys) {
      AIAE.GATE_ORDER.forEach(function (k) {
        var g = sys.gates[k];
        if (g.status === 'awaiting') {
          var item = inboxItem(sys, k, user);
          if (!item.forMe && myWs.indexOf(sys.workspaceId) !== -1) out.waitingForOthers.push(item);
        } else if (g.status === 'approved') out.done.push(inboxItem(sys, k, user));
      });
    });
    extraApprovals(st, user).forEach(function (x) {
      if (x.status === 'approved' || x.status === 'done') out.done.push(x);
      else if (!x.forMe) out.waitingForOthers.push(x);
    });
    out.waitingForOthers.sort(function (a, b) { return (b.since || 0) - (a.since || 0); });
    out.done.sort(function (a, b) { return (b.approvedAt || 0) - (a.approvedAt || 0); });
    out.done = out.done.slice(0, 40);
    return out;
  }

  /* ---------------------------------------------------------------- selectors */
  function systemsInWorkspace(st, wsId) {
    return allSystems(st).filter(function (s) { return s.workspaceId === wsId; })
      .sort(function (a, b) { return (b.updatedAt || 0) - (a.updatedAt || 0); });
  }
  function roleOf(user, wsId) {
    var p = typeof user === 'string' ? AIAE.person(user) : user;
    return (p && p.roles && p.roles[wsId]) ? p.roles[wsId].slice() : [];
  }
  function primaryRoleLabel(user, wsId) {
    var roles = roleOf(user, wsId);
    var best = ROLE_RANK.filter(function (r) { return roles.indexOf(r) !== -1; })[0];
    return best ? roleLabel(best) : 'No access';
  }
  function approversFor(sys, gateKey) {
    var def = AIAE.GATES[gateKey], g = sys.gates[gateKey];
    if (!def || !g) return [];
    return def.roles.map(function (r) {
      var ids = approverIds(sys, r);
      return {
        role: r, roleLabel: roleLabel(r), ids: ids,
        people: ids.map(function (id) { var p = AIAE.person(id) || { id: id, name: id, initials: '?' }; return { id: id, name: p.name, initials: p.initials, title: p.title }; }),
        signed: g.signoffs && g.signoffs[r] ? g.signoffs[r] : null
      };
    });
  }
  function agentsForStage(stageKey) {
    return Object.keys(R.agents).map(function (k) { return R.agents[k]; })
      .filter(function (a) { return a && a.stages && a.stages.indexOf(stageKey) !== -1; });
  }
  function versionLabel(v) { return 'Version ' + (v || 1); }

  /* ---------------------------------------------------------------- jobs (shared with jobs.js and fastForward) */
  function callOnStep(def, sys, step, i, content) {
    if (typeof def.onStep !== 'function') return;
    try { def.onStep(sys, step, i, content); } catch (e) { console.error('AIAE: job step hook failed (' + step.id + ')', e); }
  }
  /** Creates the persisted job record (status running at opts.stepIndex). Returns null if the job is not defined. */
  function jobRecord(sys, key, opts) {
    opts = opts || {};
    var def = R.jobDefs[key];
    if (!def || !sys) return null;
    var content = contentFor(sys, jobContentKey(key));
    var raw = [];
    try { raw = (typeof def.steps === 'function' ? def.steps(sys, content) : def.steps) || []; }
    catch (e) { console.error('AIAE: job steps failed for ' + key, e); raw = []; }
    var steps = raw.map(function (s, i) {
      return { id: s.id || ('step-' + (i + 1)), label: s.label || ('Step ' + (i + 1)), agent: s.agent || def.agent || 'AIAE', detail: s.detail || '', ms: typeof s.ms === 'number' ? s.ms : 1200, status: 'pending' };
    });
    if (!steps.length) steps = [{ id: 'run', label: def.title || 'Working', agent: def.agent || 'AIAE', detail: '', ms: 1200, status: 'pending' }];
    var t = opts.at || Date.now();
    var prev = sys.jobs && sys.jobs[key];
    var idx = Math.max(0, Math.min(opts.stepIndex || 0, steps.length - 1));
    for (var i = 0; i < idx; i++) steps[i].status = 'done';
    steps[idx].status = 'running';
    var job = {
      key: key, status: 'running', title: def.title || key, agent: def.agent || 'AIAE',
      stepIndex: idx, progress: U.pct(idx, steps.length), startedAt: t, stepStartedAt: opts.stepStartedAt || t, finishedAt: null,
      signature: null, epoch: ((prev && prev.epoch) || 0) + 1, error: null, group: opts.group || null, steps: steps
    };
    if (opts.mode) job.mode = opts.mode;
    sys.jobs = sys.jobs || {};
    sys.jobs[key] = job;
    job.signature = jobSignature(sys, key);
    return job;
  }
  function jobSignature(sys, key) {
    var def = R.jobDefs[key];
    if (!def || typeof def.signature !== 'function') return null;
    try { return String(def.signature(sys)); } catch (e) { return null; }
  }
  /** Completes a running job: remaining steps (from fromIndex) run their onStep, then complete() applies results. */
  function finishJob(sys, key, t, fromIndex) {
    var job = sys.jobs && sys.jobs[key];
    var def = R.jobDefs[key];
    if (!job || !def) return;
    var content = contentFor(sys, jobContentKey(key));
    var start = typeof fromIndex === 'number' ? fromIndex : job.stepIndex;
    for (var i = start; i < job.steps.length; i++) { job.steps[i].status = 'done'; callOnStep(def, sys, job.steps[i], i, content); }
    job.steps.forEach(function (s) { s.status = 'done'; });
    try { if (typeof def.complete === 'function') def.complete(sys, content); }
    catch (e) { console.error('AIAE: job completion failed for ' + key, e); }
    job.status = 'done';
    job.stepIndex = job.steps.length - 1;
    job.progress = 100;
    job.finishedAt = t || Date.now();
    job.error = null;
    var stage = jobStage(key);
    if (/\.revise$/.test(key) && stageGate(stage)) markRevised(sys, stageGate(stage), job.finishedAt);
    if (String(key).indexOf('approval.') !== 0) {
      auditPush(sys, job.finishedAt, { type: 'agent', id: def.agent || 'AIAE' }, 'completed', stageGate(stage), (def.title || key) + ' finished.');
    }
  }
  function finishRunningJobs(sys, t) {
    Object.keys(sys.jobs || {}).forEach(function (key) { if (sys.jobs[key].status === 'running') finishJob(sys, key, t); });
  }
  function jobsForCheckpoint(cp) {
    var keys = (RUNNING_JOBS[cp] || []).slice();
    Object.keys(R.jobDefs).forEach(function (k) { if (R.jobDefs[k].checkpoint === cp && keys.indexOf(k) === -1) keys.push(k); });
    return keys.filter(function (k) { return !!R.jobDefs[k]; });
  }

  /* ---------------------------------------------------------------- building systems */
  function wsApproverDefaults(wsId) { var ws = AIAE.workspace(wsId); return (ws && ws.approverDefaults) ? U.clone(ws.approverDefaults) : {}; }
  function initSlice(sys, key, market) {
    var fn = R.stageInit[key];
    if (typeof fn !== 'function') return {};
    try {
      var out = fn(sys, contentFor(sys, key), market);
      return out === undefined || out === null ? {} : out;
    } catch (e) { console.error('AIAE: stage init failed for ' + key, e); return {}; }
  }
  var SEED_ONLY = ['seedCheckpoint', 'seedOnStart', 'seedState', 'createdOffsetMin', 'updatedOffsetMin', 'defaultCheckpoint'];
  /** Builds a System from its spine with every stage slice initialised (no checkpoint applied yet). */
  function baseline(spine, opts) {
    opts = opts || {};
    var sys = U.clone(spine || {});
    SEED_ONLY.forEach(function (k) { delete sys[k]; });
    var ws = AIAE.workspace(sys.workspaceId);
    sys.market = sys.market || (ws && ws.market) || 'JP';
    sys.contentRef = sys.contentRef || (sys.market === 'IN' ? 'in-common' : 'jp-newsletter');
    sys.templateId = sys.templateId || null;
    sys.status = 'building';
    sys.name = sys.name || 'New lead nurturing system';
    sys.shortName = sys.shortName || sys.name;
    ['journeys', 'segments', 'products', 'leadSources', 'languages', 'channels', 'flow'].forEach(function (k) { if (!Array.isArray(sys[k])) sys[k] = []; });
    sys.handoff = Object.assign({ destination: '', fields: [] }, sys.handoff || {});
    sys.approvers = Object.assign(wsApproverDefaults(sys.workspaceId), sys.approvers || {});
    sys.repo = Object.assign({ provider: 'azure-repos', org: '', project: '', name: '', defaultBranch: 'main', workBranch: 'aiae/' + (sys.id || 'system') }, sys.repo || {});
    sys.repo.status = 'not-connected';
    sys.repo.connectedAt = null;
    sys.revision = { working: 1, live: null };
    sys.gates = {};
    AIAE.GATE_ORDER.forEach(function (k) { sys.gates[k] = newGate(k); });
    sys.jobs = {};
    sys.milestones = {};
    Object.keys(AIAE.MILESTONES).forEach(function (st) { milestoneDefs(st).forEach(function (m) { setMilestone(sys, st, m.id, 0); }); });
    sys.checkpoint = null;
    sys.threads = {};
    sys.audit = [];
    sys.sessions = [];
    sys.conversationArchives = [];
    sys.artifacts = [];
    sys.metrics = sys.metrics || {};
    sys.createdAt = opts.createdAt || Date.now();
    sys.updatedAt = sys.createdAt;
    sys.origin = sys.origin || { seedId: R.systemSeeds[sys.id] ? sys.id : null, templateId: sys.templateId };
    sys.tags = deriveTags(sys);
    sys.changes = [];
    var market = AIAE.market(sys.market);
    AIAE.stages.forEach(function (st) { sys[st.key] = initSlice(sys, st.key, market); });
    if (typeof R.stageInit.changes === 'function') {
      var ch = initSlice(sys, 'changes', market);
      sys.changes = Array.isArray(ch) ? ch : [];
    }
    refreshGates(sys);
    return sys;
  }
  function changeTitle(sys) {
    var c = contentFor(sys, 'changes');
    var t = (c.defaultChange && c.defaultChange.title) || c.title;
    if (t) return t;
    return sys.market === 'IN' ? 'Send revival messages in Hindi to leads who prefer Hindi' : 'Hand off consultation-page visitors at a priority score of 70';
  }
  function applyChange(sys, cp, t) {
    var chg = (sys.changes || []).filter(function (c) { return c.id === 'CHG-01'; })[0];
    if (cp === 'change.scope') {
      if (!chg) {
        var live = sys.revision.live || sys.revision.working;
        chg = {
          id: 'CHG-01', title: changeTitle(sys), origin: { type: 'suggestion', recId: 'REC-01' }, baseVersion: live, workingVersion: live + 1,
          status: 'scoping', createdAt: t, updatedAt: t, gates: { scope: newGate('scope'), release: newGate('release') }
        };
        chg.gates.scope.status = 'not-ready';
        sys.changes.push(chg);
      }
      sys.revision.working = chg.workingVersion;
      auditPush(sys, t, { type: 'human', id: sys.approvers.businessOwner }, 'started change', null,
        'Started change CHG-01 (Version ' + chg.workingVersion + '). Version ' + chg.baseVersion + ' keeps running.');
      return;
    }
    if (!chg) return;
    var sign = function (gate, role) {
      var id = pickApprover(sys, role);
      chg.gates[gate].status = 'approved';
      chg.gates[gate].approvedBy = id; chg.gates[gate].role = role; chg.gates[gate].approvedAt = t; chg.gates[gate].version = chg.workingVersion;
      chg.gates[gate].history.push({ status: 'approved', by: id, role: role, at: t, version: chg.workingVersion });
    };
    chg.updatedAt = t;
    if (cp === 'change.building') {
      chg.status = 'building';
      if (chg.gates.scope.status !== 'approved') sign('scope', 'businessOwner');
    } else if (cp === 'change.ready') {
      chg.status = 'ready';
      chg.gates.release.status = 'ready';
    } else if (cp === 'change.released') {
      chg.status = 'released';
      if (chg.gates.release.status !== 'approved') sign('release', 'deploymentOwner');
      chg.releasedAt = t;
      sys.revision.live = chg.workingVersion;
      auditPush(sys, t, { type: 'human', id: pickApprover(sys, 'deploymentOwner') }, 'released', null,
        'Version ' + chg.workingVersion + ' released. Version ' + chg.baseVersion + ' is kept for roll-back.');
    }
  }
  function applySeedState(sys, seedState, t) {
    if (!seedState) return;
    Object.keys(seedState.milestones || {}).forEach(function (st) {
      Object.keys(seedState.milestones[st]).forEach(function (id) { setMilestone(sys, st, id, seedState.milestones[st][id]); });
    });
    Object.keys(seedState.gates || {}).forEach(function (k) {
      var g = sys.gates[k], want = seedState.gates[k];
      if (!g) return;
      if (want === 'awaiting') {
        g.status = 'awaiting'; g.requestedAt = t - 3 * 3600e3; g.requestedBy = null;
        g.history.push({ status: 'awaiting', at: g.requestedAt, version: sys.revision.working, note: 'Sent for approval' });
      } else if (want === 'approved') approveAll(sys, k, t);
    });
    refreshGates(sys);
  }
  function approveAll(sys, gateKey, t) {
    if (sys.fixture) {
      var gate = sys.gates[gateKey];
      gate.status = 'approved'; gate.sample = true;
      gate.approvedBy = null; gate.approvedAt = null; gate.signoffs = {}; gate.history = [];
      if (gateKey === 'golive') goLive(sys, t);
      return;
    }
    var roles = AIAE.GATES[gateKey].roles;
    roles.forEach(function (r, n) {
      var id = pickApprover(sys, r);
      if (!id) return;
      approve(sys, gateKey, { by: id, role: r, at: t - (roles.length - 1 - n) * 6 * 60e3, comment: '', replay: true });
    });
  }
  /** Applies one checkpoint's generic effects and registered hooks (idempotent on a fresh baseline). */
  function applyCheckpoint(sys, cp, t) {
    finishRunningJobs(sys, t);
    sys.checkpoint = cp;
    var prefix = cp.split('.')[0];
    var ms = MILESTONES_AT[cp];
    if (ms) Object.keys(ms).forEach(function (st) { Object.keys(ms[st]).forEach(function (id) { setMilestone(sys, st, id, ms[st][id]); }); });
    if (AIAE.CHECKPOINTS.indexOf(cp) >= AIAE.CHECKPOINTS.indexOf('context.analysing') && sys.repo.status !== 'connected') {
      sys.repo.status = 'connected';
      sys.repo.connectedAt = t;
    }
    var gk = GATE_BY_CHECKPOINT[cp];
    if (gk) { completeStageMilestones(sys, gateStage(gk)); approveAll(sys, gk, t); }
    if (prefix === 'change') applyChange(sys, cp, t);
    var market = AIAE.market(sys.market);
    (R.checkpointHooks[cp] || []).forEach(function (fn) {
      try { fn(sys, contentFor(sys, prefix === 'setup' ? 'setup' : prefix), market, t); }
      catch (e) { console.error('AIAE: checkpoint hook failed for ' + cp, e); }
    });
    jobsForCheckpoint(cp).forEach(function (key) { jobRecord(sys, key, { at: t, stepIndex: 1 }); });
    refreshGates(sys);
  }
  /**
   * Builds a system from a spine and replays checkpoints up to and including `at`. Pure: does not touch the store.
   * opts.createdAt — keep an existing creation time; opts.seed — seed-time build (applies spine.seedState at its seedCheckpoint).
   */
  function build(spine, at, opts) {
    opts = opts || {};
    var target = AIAE.CHECKPOINTS.indexOf(at || 'setup.created');
    if (target === -1) target = 0;
    var now = Date.now();
    var createdAt = opts.createdAt ||
      (typeof spine.createdOffsetMin === 'number' ? now + spine.createdOffsetMin * 60e3 : now - (target + 1) * HERO_STEP_MIN * 60e3);
    var endAt = now - (typeof spine.updatedOffsetMin === 'number' ? -spine.updatedOffsetMin : 8) * 60e3;
    if (endAt <= createdAt) endAt = Math.min(now, createdAt + (target + 1) * 60e3);
    var step = target > 0 ? (endAt - createdAt) / target : 0;
    var sys = baseline(spine, { createdAt: createdAt });
    sys.fixture = !!opts.seed || target > 0 || !!AIAE.preview;
    auditPush(sys, createdAt, { type: 'human', id: spine.requesterId || sys.approvers.businessOwner || demoUserId(), role: 'requester' }, 'created', null, 'Created the lead nurturing system.');
    for (var i = 0; i <= target; i++) applyCheckpoint(sys, AIAE.CHECKPOINTS[i], Math.round(createdAt + step * i));
    var lastT = Math.round(createdAt + step * target);
    if (spine.seedState && AIAE.CHECKPOINTS[target] === spine.seedCheckpoint) applySeedState(sys, spine.seedState, lastT);
    Object.keys(sys.jobs).forEach(function (key) {
      var j = sys.jobs[key];
      if (j.status !== 'running') return;
      j.signature = jobSignature(sys, key);
      j.stepStartedAt = now;          // the remaining steps run in real time after load (or stay frozen)
    });
    sys.updatedAt = lastT;
    if (sys.fixture) {
      sys.audit = [];
      if (sys.golive) {
        sys.golive.sample = true;
        if (sys.golive.compliance) sys.golive.compliance = { sample: true, by: null, at: null };
        if (sys.golive.pilot) sys.golive.pilot = { sample: true, by: null, at: null };
      }
      Object.keys(sys.gates).forEach(function (key) {
        var gate = sys.gates[key];
        gate.sample = true; gate.approvedBy = null; gate.approvedAt = null; gate.signoffs = {}; gate.history = [];
      });
      (sys.changes || []).forEach(function (change) {
        change.signedOffBy = null; change.signedOffAt = null; change.scopeApprovedAt = null;
        Object.keys(change.gates || {}).forEach(function (key) {
          var gate = change.gates[key];
          gate.sample = true; gate.approvedBy = null; gate.approvedAt = null; gate.history = [];
        });
      });
    }
    refreshGates(sys);
    return sys;
  }
  function templateSpine(templateId) {
    if (!templateId) return null;
    var tpl = R.templates[templateId];
    var seed = R.systemSeeds[(tpl && (tpl.seedId || tpl.systemSeed)) || templateId];
    var out = seed ? U.clone(seed) : {};
    if (tpl && tpl.spine) out = U.deepMerge(out, tpl.spine);
    if (tpl && !seed && !tpl.spine) {
      ['name', 'shortName', 'description', 'goal', 'type', 'market', 'journeys', 'segments', 'products', 'leadSources', 'languages', 'channels', 'handoff', 'flow', 'contentRef', 'metrics']
        .forEach(function (k) { if (tpl[k] !== undefined) out[k] = U.clone(tpl[k]); });
    }
    out.templateId = templateId;
    if (tpl && tpl.contentRef) out.contentRef = tpl.contentRef;
    return out;
  }
  /** The spine a system can be rebuilt from (seed spine, or template + the wizard's overrides). */
  function spineFor(sysOrId) {
    if (typeof sysOrId === 'string') return R.systemSeeds[sysOrId] ? U.clone(R.systemSeeds[sysOrId]) : null;
    var sys = sysOrId;
    if (!sys) return null;
    var o = sys.origin || {};
    var spine = null;
    if (o.spine) spine = U.clone(o.spine);
    else if (o.seedId && R.systemSeeds[o.seedId]) spine = U.clone(R.systemSeeds[o.seedId]);
    else if (o.templateId) spine = templateSpine(o.templateId);
    else if (R.systemSeeds[sys.id]) spine = U.clone(R.systemSeeds[sys.id]);
    if (!spine) {
      spine = {};
      ['id', 'workspaceId', 'market', 'contentRef', 'templateId', 'name', 'shortName', 'description', 'goal', 'type', 'journeys', 'segments', 'products', 'leadSources', 'languages', 'channels', 'handoff', 'flow', 'approvers', 'repo', 'metrics']
        .forEach(function (k) { if (sys[k] !== undefined) spine[k] = U.clone(sys[k]); });
    }
    if (o.overrides) spine = U.deepMerge(spine, o.overrides);
    spine.id = sys.id;
    spine.workspaceId = sys.workspaceId || spine.workspaceId;
    return spine;
  }
  function uniqueId(st, base) {
    var slug = String(base || 'system').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'system';
    if (!st.systems[slug]) return slug;
    for (var n = 2; n < 100; n++) if (!st.systems[slug + '-' + n]) return slug + '-' + n;
    return slug + '-' + Date.now().toString(36);
  }
  /**
   * Creates a system for the wizard. opts: { templateId | spine, overrides, id?, commit? (default true) }.
   * Template 'jp-newsletter' creates the hero with id 'jp-newsletter' when it does not exist yet.
   */
  function createSystem(opts) {
    opts = opts || {};
    var st = store().get();
    var base = opts.spine ? U.clone(opts.spine) : templateSpine(opts.templateId);
    var spine = U.deepMerge(base || {}, opts.overrides || {});
    spine.workspaceId = spine.workspaceId || st.session.workspaceId;
    var ws = AIAE.workspace(spine.workspaceId);
    spine.market = spine.market || (ws && ws.market) || 'JP';
    spine.templateId = opts.templateId || spine.templateId || null;
    var wanted = opts.id || spine.id;
    spine.id = wanted && !st.systems[wanted] ? wanted : uniqueId(st, wanted || spine.templateId || spine.shortName || spine.name);
    SEED_ONLY.forEach(function (k) { delete spine[k]; });
    var now = Date.now();
    var sys = build(spine, 'setup.created', { createdAt: now });
    sys.origin = {
      seedId: R.systemSeeds[spine.id] ? spine.id : null, templateId: spine.templateId,
      overrides: U.clone(opts.overrides || {}), spine: opts.spine ? U.clone(opts.spine) : null
    };
    if (!sys.origin.seedId && !sys.origin.templateId && !sys.origin.spine) sys.origin.spine = U.clone(spine);
    sys.createdBy = st.session.userId;
    if (opts.commit === false) return sys;
    store().commit('Create ' + sys.name, function (s) {
      s.systems[sys.id] = sys;
      s.session.lastVisited = { sysId: sys.id, page: 'new-system', view: null, at: now };
    });
    AIAE.bus.emit('system-created', { sysId: sys.id });
    return sys;
  }
  /**
   * Rebuilds a system from its baseline and replays checkpoints up to `at` (going backwards works).
   * Saves the result; jobs left running continue (or stay frozen with ?freeze=1). opts.silent: persist without
   * emitting a change/rerender (used during boot).
   */
  function fastForward(sysId, at, opts) {
    opts = opts || {};
    if (!AIAE.preview) return null;
    if (AIAE.CHECKPOINTS.indexOf(at) === -1) { console.warn('AIAE: unknown checkpoint "' + at + '"'); return null; }
    var st = store().get();
    var existing = st.systems[sysId] || null;
    var spine = existing ? spineFor(existing) : spineFor(sysId);
    if (!spine) { console.warn('AIAE: no lead nurturing system "' + sysId + '" to fast-forward'); return null; }
    if (AIAE.jobs && typeof AIAE.jobs.stopTimers === 'function') AIAE.jobs.stopTimers(sysId);
    var bopts = {};
    if (existing && typeof spine.createdOffsetMin !== 'number') {
      /* Keep the original creation time, but stretch it back so replayed steps are spread out realistically. */
      var stretch = Date.now() - (AIAE.CHECKPOINTS.indexOf(at) + 1) * HERO_STEP_MIN * 60e3;
      bopts.createdAt = Math.min(existing.createdAt || stretch, stretch);
    }
    var sys = build(spine, at, bopts);
    var change = (sys.changes || [])[0];
    if (change && opts.phase) {
      var phases = ['design', 'build', 'code', 'uatTech', 'uatBiz', 'release'];
      var position = phases.indexOf(opts.phase);
      if (position !== -1) {
        change.reviews = { design: position > 0 ? 'approved' : 'ready', code: position > 2 ? 'approved' : 'ready', uatTech: position > 3 ? 'passed' : 'not-started', uatBiz: position > 4 ? 'passed' : 'not-started' };
        change.status = position === 5 ? 'ready' : position < 2 ? 'building' : 'testing';
        change.gates.release.status = position === 5 ? 'ready' : 'not-ready';
        if (position < 2) change.results = null;
        var definition = AIAE.changeKit.defFor(sys, change.recId);
        (definition.userCheck || []).forEach(function (check) { change.userCheck[check.id] = change.reviews[check.tester] === 'passed' ? 'passed' : 'todo'; });
      }
    }
    if (existing && existing.origin) sys.origin = U.clone(existing.origin);
    if (existing && existing.createdBy) sys.createdBy = existing.createdBy;
    var put = function (s) { s.systems[sysId] = sys; };
    if (opts.silent) { put(st); store().persist(); }
    else {
      store().commit('Fast-forward to ' + at, put);
      if (AIAE.jobs && typeof AIAE.jobs.resume === 'function') AIAE.jobs.resume(sysId);
    }
    AIAE.bus.emit('fast-forward', { sysId: sysId, at: at });
    return sys;
  }

  /* ---------------------------------------------------------------- sessions & artifacts (round 2) */
  /** Adds or updates an artifact (matched by id, which defaults to the kind). Call inside a commit or a hook. */
  function upsertArtifact(sys, art) {
    if (!sys || !art) return null;
    sys.artifacts = sys.artifacts || [];
    var id = art.id || art.kind;
    var found = sys.artifacts.filter(function (a) { return a.id === id; })[0];
    var t = art.at || Date.now();
    if (found) {
      Object.keys(art).forEach(function (k) { if (k !== 'id' && k !== 'at') found[k] = U.clone(art[k]); });
      found.updatedAt = t;
      return found;
    }
    var created = Object.assign({
      id: id, kind: art.kind || id, title: art.title || id, stage: art.stage || null, version: 1, status: 'draft',
      createdAt: t, updatedAt: t, approvedBy: null, href: null, builtFrom: []
    }, U.clone(art));
    created.id = id;
    delete created.at;
    sys.artifacts.push(created);
    return created;
  }
  function getArtifact(sys, idOrKind) {
    var list = sys && sys.artifacts ? sys.artifacts : [];
    return list.filter(function (a) { return a.id === idOrKind; })[0] || list.filter(function (a) { return a.kind === idOrKind; })[0] || null;
  }
  function artifactsFor(sys, stageKey) {
    var list = sys && sys.artifacts ? sys.artifacts.slice() : [];
    return stageKey ? list.filter(function (a) { return a.stage === stageKey; }) : list;
  }
  /** Starts a chat session ({title, stage, view, id?, at?}) and returns it (an existing id is returned as is). */
  function startSession(sys, s) {
    if (!sys) return null;
    sys.sessions = sys.sessions || [];
    s = s || {};
    if (s.id) {
      var existing = sys.sessions.filter(function (x) { return x.id === s.id; })[0];
      if (existing) return existing;
    }
    var session = {
      id: s.id || U.uid('ses'), title: s.title || 'Conversation with AIAE', stage: s.stage || null, view: s.view || null,
      startedAt: s.at || Date.now(), endedAt: null, messageCount: s.messageCount || 0, outcome: s.outcome || null,
      artifactIds: (s.artifactIds || []).slice()
    };
    sys.sessions.push(session);
    return session;
  }
  function updateSession(sys, id, patch) {
    var s = (sys && sys.sessions ? sys.sessions : []).filter(function (x) { return x.id === id; })[0];
    if (!s) return null;
    Object.keys(patch || {}).forEach(function (k) { if (k !== 'id') s[k] = U.clone(patch[k]); });
    return s;
  }
  function endSession(sys, id, outcome, artifactIds) {
    var patch = { endedAt: Date.now() };
    if (outcome) patch.outcome = outcome;
    var s = updateSession(sys, id, patch);
    if (s && artifactIds) artifactIds.forEach(function (a) { if (s.artifactIds.indexOf(a) === -1) s.artifactIds.push(a); });
    return s;
  }

  /* ---------------------------------------------------------------- exports */
  /** Lets a stage package word the next step for its stage: fn(sys, user) -> {label, view?, href?, kind?} | null. */
  AIAE.defineNextStep = function (stageKey, fn) { nextStepOverrides[stageKey] = fn; };
  AIAE.defineApprovalSource = function (fn) { approvalSources.push(fn); };
  AIAE.agentsForStage = agentsForStage;

  AIAE.model = {
    baseline: baseline, build: build, createSystem: createSystem, fastForward: fastForward, spineFor: spineFor,
    templateSpine: templateSpine, refreshGates: refreshGates, applyCheckpoint: applyCheckpoint,
    jobRecord: jobRecord, finishJob: finishJob, callOnStep: callOnStep, jobSignature: jobSignature, jobStage: jobStage,
    jobContentKey: jobContentKey, contentFor: contentFor,
    systemsInWorkspace: systemsInWorkspace, roleOf: roleOf, roleLabel: roleLabel, primaryRoleLabel: primaryRoleLabel,
    personName: personName, personLabel: personLabel, approverIds: approverIds, pickApprover: pickApprover, isDemoUser: isDemoUser,
    deriveTags: deriveTags, notify: notify, audit: auditPush,
    CHECKPOINT_GATES: GATE_BY_CHECKPOINT, RUNNING_JOBS: RUNNING_JOBS, MILESTONES_AT: MILESTONES_AT, ROLE_LABELS: ROLE_LABELS,
    MILESTONE_VIEW: MILESTONE_VIEW, GATE_VIEW: GATE_VIEW
  };
  AIAE.lifecycle = {
    STAGES: AIAE.stages, GATES: AIAE.GATES, GATE_ORDER: AIAE.GATE_ORDER,
    stage: stageInfo, progress: progress, nextStep: nextStep, needsYou: needsYou,
    canApprove: canApprove, approve: approve, approveAsPersonas: approveAsPersonas, requestApproval: requestApproval,
    requestChanges: requestChanges, markRevised: markRevised, impactOf: impactOf, invalidate: invalidate,
    pendingApprovals: pendingApprovals, approvalsInbox: approvalsInbox, pendingRoles: pendingRoles, approversFor: approversFor,
    gateStatusText: gateStatusText, stageStatusText: stageStatusText, approveLabel: approveLabel,
    milestones: milestonesOf, setMilestone: setMilestone, milestonesComplete: milestonesComplete,
    upsertArtifact: upsertArtifact, artifact: getArtifact, artifactsFor: artifactsFor,
    startSession: startSession, updateSession: updateSession, endSession: endSession,
    versionLabel: versionLabel, roleLabel: roleLabel, personLabel: personLabel, roleOf: roleOf,
    systemsInWorkspace: systemsInWorkspace
  };

  /* Keep derived gate status in step with milestones after every commit. */
  if (AIAE.store && typeof AIAE.store.afterCommit === 'function') {
    AIAE.store.afterCommit(function (st) {
      allSystems(st).forEach(function (sys) {
        refreshGates(sys);
        sys.tags = deriveTags(sys);
      });
    });
  }
})();
