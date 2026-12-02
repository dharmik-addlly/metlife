/* AIAE Lead Management — data/delivery.js. MetLife delivery (stage 14) and the acceptance decision (stage 16): the sys.enterprise
 * and sys.acceptance slices and the helpers pages/enterprise.js and pages/acceptance.js share. Registration helpers only, no DOM.
 * MetLife runs its own PR and CI checks and deploys the exact approved image to UAT; AIAE only records what MetLife confirms.
 * A person decides acceptance, and only a person closes tickets. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  var CONFIRM_STEPS = [
    { id: 'enterprisePr', flow: 'pr', label: 'MetLife PR checks passed' },
    { id: 'enterpriseCi', flow: 'ci', label: 'MetLife CI image built and scanned' },
    { id: 'uatDeployed', flow: 'uat', label: 'Deployed to the MetLife UAT environment' }
  ];
  function L() { return AIAE.lifecycle; }
  function firstId(v) { return Array.isArray(v) ? v[0] : v; }
  function hash(str) { var h = 5381; for (var i = 0; i < str.length; i++) h = ((h << 5) + h + str.charCodeAt(i)) >>> 0; return h; }
  /* The image digest is derived from the system and its version, so it is stable between visits and never a typed-in number. */
  function digest(sys) {
    var seed = ((sys && sys.id) || 'system') + ':' + ((sys && sys.revision && sys.revision.working) || 1), hex = '';
    for (var i = 0; i < 3; i++) hex += ('00000000' + hash(seed + ':' + i).toString(16)).slice(-8);
    return 'sha256:' + hex.slice(0, 20) + '…';
  }
  /* One pull request per coding task. The links are samples; nothing here calls Azure. */
  function prRefs(sys) {
    var tasks = AIAE.buildPipeline ? AIAE.buildPipeline.codeTasks(sys) : [];
    return tasks.map(function (t, i) {
      return { task: t.id, title: t.title, pr: '#' + (1201 + i), url: AIAE.boards ? AIAE.boards.prUrl(sys, 1201 + i) : '#' };
    });
  }
  function slice(sys) {
    sys.enterprise = sys.enterprise || { confirmed: {}, deployedAt: null };
    sys.enterprise.confirmed = sys.enterprise.confirmed || {};
    return sys.enterprise;
  }
  function confirmed(sys, id) { return !!(sys.enterprise && sys.enterprise.confirmed && sys.enterprise.confirmed[id]); }
  /** Records that MetLife confirmed one of its own steps. Call inside a store commit or a hook. */
  function confirm(sys, id, by, at) {
    var e = slice(sys), t = at || Date.now();
    if (!CONFIRM_STEPS.some(function (s) { return s.id === id; })) return false;
    e.confirmed[id] = { by: by || null, at: t };
    if (id === 'uatDeployed') e.deployedAt = t;
    L().setMilestone(sys, 'enterprise', id, 1);
    return true;
  }
  function unconfirm(sys, id) {
    var e = slice(sys);
    delete e.confirmed[id];
    if (id === 'uatDeployed') e.deployedAt = null;
    L().setMilestone(sys, 'enterprise', id, 0);
  }

  function acceptance(sys) {
    sys.acceptance = sys.acceptance || { decision: null, reason: '', conditions: '', by: null, at: null };
    return sys.acceptance;
  }
  /** UAT cases that did not pass: they stay on the record when the POC is accepted, deferred or rejected. */
  function remainingDefects(sys) {
    if (!AIAE.uatLib) return [];
    return AIAE.uatLib.caseList(sys).filter(function (c) { return c.record && (c.record.outcome === 'failed' || c.record.outcome === 'blocked'); })
      .map(function (c) { return { id: c.id, title: c.title, req: c.req, outcome: c.record.outcome, comment: c.record.comment || '' }; });
  }
  /** Tickets AIAE moved to Review; a person closes them, and accepting the POC is that person's decision. */
  function reviewTickets(sys) {
    var snap = AIAE.boards ? AIAE.boards.snapshot(sys) : null;
    return snap ? snap.items.filter(function (i) { return i.state === 'Review'; }) : [];
  }
  function decide(sys, decision, opts) {
    var a = acceptance(sys), t = (opts && opts.at) || Date.now();
    a.decision = decision; a.reason = String((opts && opts.reason) || ''); a.conditions = String((opts && opts.conditions) || a.conditions || '');
    a.by = (opts && opts.by) || null; a.at = t;
    if (AIAE.model && AIAE.model.audit) {
      var label = decision === 'accept' ? 'accepted' : decision === 'defer' ? 'deferred' : 'rejected';
      AIAE.model.audit(sys, t, { type: 'human', id: a.by || 'person' }, label + ' the POC', 'acceptance', 'POC ' + label + (a.reason ? ': ' + a.reason : '.'));
    }
    return a;
  }

  AIAE.delivery = { CONFIRM_STEPS: CONFIRM_STEPS, digest: digest, prRefs: prRefs, confirmed: confirmed, confirm: confirm, unconfirm: unconfirm, slice: slice,
    acceptance: acceptance, remainingDefects: remainingDefects, reviewTickets: reviewTickets, decide: decide };

  AIAE.defineStageInit('enterprise', function () { return { confirmed: {}, deployedAt: null }; });
  AIAE.defineStageInit('acceptance', function () { return { decision: null, reason: '', conditions: '', by: null, at: null }; });

  AIAE.onCheckpoint('enterprise.review', function (sys, content, market, t) {
    var by = firstId(sys.approvers && sys.approvers.securityOwner) || firstId(sys.approvers && sys.approvers.deploymentOwner);
    confirm(sys, 'enterprisePr', by, t - 40 * 60e3);
    confirm(sys, 'enterpriseCi', by, t - 25 * 60e3);
  });
  AIAE.onCheckpoint('enterprise.deployed', function (sys, content, market, t) {
    var by = firstId(sys.approvers && sys.approvers.deploymentOwner);
    var e = slice(sys);
    if (!e.confirmed.enterprisePr) confirm(sys, 'enterprisePr', by, t - 40 * 60e3);
    if (!e.confirmed.enterpriseCi) confirm(sys, 'enterpriseCi', by, t - 25 * 60e3);
    confirm(sys, 'uatDeployed', by, t - 10 * 60e3);
  });
  AIAE.onCheckpoint('acceptance.approved', function (sys, content, market, t) {
    var a = acceptance(sys);
    a.decision = 'accept'; a.by = firstId(sys.approvers && sys.approvers.businessOwner); a.at = t;
  });
})();
