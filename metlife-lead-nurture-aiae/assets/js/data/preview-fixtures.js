/* AIAE Lead Management — data/preview-fixtures.js. Read-only tour previews only (AIAE.preview).
 * Seeded demo systems are built by replaying checkpoints, which never recorded the owner, version, permitted-use, approved Context
 * package or repository-baseline evidence that the stricter Context, Requirements and Data pages now check. Without it the guided
 * demo showed "Not recorded", "Previous package record" and "input basis changed" warnings for a healthy sample.
 * finish() fills those records with clearly sample values after the replay. It runs in memory only (previews never persist),
 * never touches saved projects, and writes nothing a person could mistake for a real approval: gates stay sample gates. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  function first(v) { return Array.isArray(v) ? v[0] : v; }
  function versionOf(name) { var m = /\bv(\d+(?:\.\d+)?)\b/i.exec(String(name || '')); return m ? 'v' + m[1] : 'v1.0'; }
  function reached(target, checkpoint) { var i = AIAE.CHECKPOINTS.indexOf(checkpoint); return i !== -1 && target >= i; }
  var USE = 'Reference sample · requirements and rules only';

  function sources(sys, owner, t) {
    var c = sys.context;
    (c.sources || []).forEach(function (s, i) {
      if (!s.version) s.version = versionOf(s.name);
      if (!s.ownerId) s.ownerId = owner;
      if (!s.permittedUse) s.permittedUse = USE;
      if (!s.addedAt) s.addedAt = t - (i + 1) * 3600e3;
      s.metadataPending = null;
    });
    c.sourceDetails = { sources: (c.sources || []).map(function (x) { return { id: x.id, docId: x.docId || null, name: x.name, bytes: x.bytes || null, status: x.status, unreadable: !!x.unreadable, quarantineReason: x.quarantineReason || null, version: x.version, ownerId: x.ownerId, permittedUse: x.permittedUse, metadataPending: null }; }) };
    c.gapDetails = c.gapDetails || {};
    ((AIAE.content(sys, 'context') || {}).topics || []).forEach(function (topic) {
      (topic.facts || []).forEach(function (f) {
        if ((f.gap || f.conflict) && !c.gapDetails[f.id]) c.gapDetails[f.id] = { impact: 'Needs confirmation before it affects behaviour', priority: 'Medium', ownerId: owner, treatment: 'Follow up', action: 'Confirm with the named owner during review', by: null, at: t };
      });
    });
    (c.clarifications || []).forEach(function (q) { if (q.status === 'skipped' && !q.unknown) q.unknown = { ownerId: owner, action: 'Confirm during review' }; });
  }

  function contextPackage(sys, owner, t, approved) {
    var c = sys.context, H = AIAE.contextKit;
    if (!H || !H.packageDraft || (c.packageVersions || []).length) return;
    var draft = H.packageDraft(sys, AIAE.content(sys, 'context')), basis = H.packageBasis(sys);
    var version = U.clone(draft); delete version.legacy;
    var steward = first(sys.approvers.dataOwner) || owner;
    (version.areas || []).forEach(function (a) { if (a.pending) a.pending = { ownerId: steward, action: 'Draft this area during Design, then confirm it with the Data Owner' }; });
    Object.assign(version, { number: 1, projectId: sys.id, basis: U.clone(basis), by: owner, at: t, status: approved ? 'approved' : 'draft', approval: null });
    c.packageVersions = [version];
    if (approved) {
      var gate = sys.gates.context;
      gate.version = 1;
      c.packageApprovals = c.packageApprovals || {};
      c.packageApprovals[1] = { version: 1, by: owner, at: t, sources: U.clone(c.sources), content: { basis: U.clone(basis), areas: U.clone(version.areas || []), gaps: U.clone(basis.gaps), corrections: U.clone(basis.corrections) }, questionnaire: U.clone(basis.questionnaire) };
      c.packageReviews = c.packageReviews || {};
      (version.areas || []).forEach(function (a) { c.packageReviews[a.key] = { number: 1, by: first(sys.approvers.dataOwner) || owner, at: t }; });
    }
  }

  function baseline(sys, owner, t) {
    var L = AIAE.lifecycle, repo = sys.repo = sys.repo || {};
    if (!L || !L.baselineBasis || (repo.baselineVersions || []).length) return;
    repo.status = 'connected'; repo.newRepository = false;
    if (!repo.workBranch) repo.workBranch = 'aiae/reference-preview';
    if (!repo.baseRef) repo.baseRef = 'reference-baseline';
    var evidence = {};
    ['readAccess', 'workingBranch', 'mainProtection', 'reviewers'].forEach(function (k) { evidence[k] = { status: 'passed', note: 'Reference sample evidence · no remote access was tested', by: owner, at: t }; });
    var signs = {};
    ['prReviewer', 'techLead'].forEach(function (k) { signs[k] = { by: L.baselineAssignee(sys, k), at: t, version: 1 }; });
    repo.baselineVersions = [{ number: 1, projectId: sys.id, by: owner, at: t, details: { provider: repo.provider, org: repo.org, name: repo.name, mainBranch: repo.defaultBranch, workBranch: repo.workBranch, baseRef: repo.baseRef, newRepository: false }, evidence: evidence, basis: L.baselineBasis(sys), signoffs: signs, status: 'verified', verifiedAt: t, verifiedBy: owner }];
    sys.gates.repoBaseline = Object.assign(sys.gates.repoBaseline || {}, { status: 'approved', version: 1, signoffs: signs, approvedBy: owner, approvedAt: t, sample: true });
  }

  function requirements(sys, owner) {
    var R = AIAE.requirementsModel, r = sys.requirements;
    if (!R || !r) return;
    (r.items || []).forEach(function (x) { if (!x.ownerId) x.ownerId = owner; if (!(x.sourceRefs || []).length && sys.context.sources[0]) x.sourceRefs = [sys.context.sources[0].id]; x.pending = null; });
    if (R.captureInitial && !(r.versions || []).length) R.captureInitial(sys, Date.now());
    (r.versions || []).slice(-1).forEach(function (v) { v.basis = R.inputBasis(sys); });
  }


  /* Data sources: every source record is complete (reference document, owner, permitted use, fields) but still awaits the Data Owner's review. */
  function words(s) { return String(s || '').toLowerCase().split(/[^a-z0-9]+/).filter(function (w) { return w.length > 2; }); }
  var SAMPLE_FIELDS = [
    { name: 'lead_id', type: 'id', meaning: 'Identifier of the lead record' },
    { name: 'priority_score', type: 'int', meaning: 'Supplied priority score, passed on unchanged' },
    { name: 'consent_status', type: 'text', meaning: 'Consent state for the channel used' },
    { name: 'handoff_summary', type: 'text', meaning: 'Summary sent with the handoff' }
  ];
  function dataSources(sys, owner, t) {
    var DM = AIAE.dataDesignModel, RM = AIAE.requirementsModel;
    if (!DM || !RM || !DM.sourceList || !sys.data) return;
    var store = DM.state(sys), choices = RM.sourceChoices(sys).filter(function (c) { return c.eligible; }), reviewer = first(sys.approvers.dataOwner) || owner;
    if (!choices.length) return;
    DM.sourceList(sys).forEach(function (src) {
      if (store.sourceRecords[src.id]) return;
      var rec = U.clone(DM.sourceRecord(sys, src.id)), cite = src.cite && src.cite.docId;
      var choice = choices.filter(function (c) { return c.docId === cite; })[0];
      if (!choice) {
        var w = words(src.name + ' ' + (src.system || '') + ' ' + (src.table || '') + ' ' + src.id), best = -1;
        choices.forEach(function (c) { var score = words(c.name).filter(function (x) { return w.indexOf(x) !== -1; }).length; if (score > best) { best = score; choice = c; } });
      }
      Object.assign(rec, { version: 1, sourceRef: choice.id, sourceVersion: choice.version, ownerId: reviewer, permittedUse: 'synthetic-sample', permissionNote: 'Reference sample: documented fields only. No customer data is used.', pending: null, updatedAt: t, updatedBy: reviewer, review: null, history: [] });
      if (!(rec.fields || []).length) rec.fields = SAMPLE_FIELDS.map(function (f) { return { name: f.name, type: f.type, meaning: f.meaning, evidence: 'reference sample', required: true }; });
      store.sourceRecords[src.id] = rec;
      store.sources[src.id] = { status: 'found', at: t };
    });
    if (DM.sync) DM.sync(sys);
  }

  /* target = index of the checkpoint the preview was replayed to. */
  function finish(sys, target) {
    if (!AIAE.preview || !sys || !sys.context || !sys.approvers) return;
    var owner = first(sys.approvers.businessOwner) || first(sys.approvers.dataOwner), t = sys.updatedAt || Date.now();
    if (!owner) return;
    if (sys.repo) Object.assign(sys.repo, {provider:'github', authMethod:'pat', project:'', url:'https://github.com/' + sys.repo.org + '/' + sys.repo.name});
    sources(sys, owner, t);
    if (reached(target, 'context.documents')) contextPackage(sys, owner, t, reached(target, 'context.approved'));
    if (reached(target, 'context.approved')) baseline(sys, owner, t);
    if (reached(target, 'requirements.review')) { AIAE.requirementsModel.ensureAuthentication(sys,owner,true); requirements(sys, owner); }
    if (reached(target, 'data.sources')) dataSources(sys, owner, t);
  }
  AIAE.previewFixtures = { finish: finish };
})();
