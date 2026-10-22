/* AIAE Lead Nurturing — data/boards.js. Azure Boards work items (owner: package B6).
 * Every time a stage needs a PERSON to do something (answer questions, review, resolve, sign off, approve), that
 * work is a ticket on the system's Azure Board. AIAE's own work (analysing, building, running tests) is not ticketed.
 * Tickets appear as the lifecycle unlocks each stage, in lifecycle order, and their state is DERIVED on every read
 * from the system's gates, milestones and checkpoints, so the board always matches the walkthrough:
 *   New       the stage is open and the person has not started
 *   Active    in progress, or waiting on a decision
 *   Resolved  the person's work is done; the stage approval is still to come
 *   Closed    the stage was approved
 * A person can also drag a ticket to another column; that choice is kept in sys.boards.manual until they hand it back.
 * Nothing here talks to a live Azure DevOps project; work item links are samples. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var STATES = ['New', 'Active', 'Resolved', 'Closed'];
  var FIRST_ID = 4741;

  function gate(sys, k) { return (sys.gates || {})[k] || {}; }
  function approved(sys, k) { return gate(sys, k).status === 'approved'; }
  function ms(sys, stage, id) { return Number((((sys.milestones || {})[stage]) || {})[id]) || 0; }
  function msDone(sys, stage, ids) { return ids.every(function (id) { return ms(sys, stage, id) >= 0.999; }); }
  function msAny(sys, stage, ids) { return ids.some(function (id) { return ms(sys, stage, id) > 0; }); }
  function at(sys, cp) {
    var all = AIAE.CHECKPOINTS || [];
    var i = all.indexOf(cp);
    if (i === -1 || !sys.checkpoint) return false;
    return all.indexOf(sys.checkpoint) >= i;
  }
  function people(sys, role) {
    if (role === 'requester') return sys.requesterId ? [sys.requesterId] : [];
    var v = sys.approvers ? sys.approvers[role] : null;
    return !v ? [] : (Array.isArray(v) ? v.slice() : [v]);
  }
  function gatePeople(sys, gk) {
    var out = [];
    (AIAE.GATES[gk].roles || []).forEach(function (r) { people(sys, r).forEach(function (id) { if (out.indexOf(id) === -1) out.push(id); }); });
    return out;
  }
  /* A stage is open once the approval before it is in (the first stage is open from the start). */
  function stageOpen(sys, gk) {
    var order = AIAE.GATE_ORDER || [];
    var i = order.indexOf(gk);
    return i <= 0 || approved(sys, order[i - 1]);
  }
  function openedAt(sys, gk) {
    var order = AIAE.GATE_ORDER || [];
    var i = order.indexOf(gk);
    return i <= 0 ? (sys.createdAt || null) : (gate(sys, order[i - 1]).approvedAt || null);
  }
  function stageName(sys, key) { var st = AIAE.stage(key); return st ? AIAE.stageLabel(st, sys.market) : key; }
  function space(sys) { var m = AIAE.market(sys.market) || {}; return 'Lead Nurturing · ' + (m.name || 'India'); }
  function url(sys, id) {
    var r = sys.repo || {};
    return 'https://dev.azure.com/' + (r.org || 'pnbmetlife-aiae') + '/' + encodeURIComponent(space(sys)) + '/_workitems/edit/' + id;
  }

  /* ------------------------------------------------------------ the work people do, stage by stage
   * kind 'ms'      human work tracked by stage milestones (ids in ms)
   * kind 'gate'    the stage approval (assigned to everyone the approval needs)
   * kind 'signoff' one approver's user-testing sign-off (role)
   * kind 'after'   work that exists only once the system is released (monitoring suggestion) */
  var PLAN = [
    { stage: 'context', gate: 'context', kind: 'ms', ms: ['questionsResolved'], role: 'requester', type: 'Task',
      title: 'Answer AIAE’s clarifying questions', body: 'AIAE read the documents and asks what it could not work out. Answer each question so the context is complete.',
      src: ['Context · Clarification questions', 'context', 'conversation'], tags: ['questions'] },
    { stage: 'context', gate: 'context', kind: 'ms', ms: ['documentsChecked'], role: 'requester', type: 'Task',
      title: 'Check the AI-written documents', body: 'Read the summaries AIAE wrote from your inputs and correct anything that is wrong or missing.',
      src: ['Context · Context package', 'context', 'package'], tags: ['review'] },
    { stage: 'context', gate: 'context', kind: 'gate', type: 'User story',
      title: 'Approve the Context package', body: 'As the Data Owner, confirm the agreed inputs, scope and assumptions so work can move to requirements.',
      src: ['Context · Context package', 'context', 'package'], tags: ['approval'] },

    { stage: 'requirements', gate: 'requirements', kind: 'ms', ms: ['reviewed', 'questionsResolved'], role: 'businessOwner', type: 'Task',
      title: 'Review the requirements and settle open questions', body: 'Check each business requirement and decide the open questions AIAE has listed.',
      src: ['Requirements · Review & approve', 'requirements', 'review'], tags: ['review'] },
    { stage: 'requirements', gate: 'requirements', kind: 'gate', type: 'User story',
      title: 'Approve the requirements', body: 'As the Business Owner, approve the requirements that the design will be built from.',
      src: ['Requirements · Review & approve', 'requirements', 'review'], tags: ['approval'] },

    { stage: 'data', gate: 'data', kind: 'ms', ms: ['sourcesConfirmed', 'fieldsMapped'], role: 'dataOwner', type: 'Task',
      title: 'Confirm the data sources and map the required fields', body: 'Confirm which systems the lead data comes from and check how each field is mapped.',
      src: ['Data · Field mapping', 'data', 'mapping'], tags: ['data'] },
    { stage: 'data', gate: 'data', kind: 'ms', ms: ['conflictsResolved', 'protectionChecked'], role: 'dataOwner', type: 'Task',
      title: 'Resolve data conflicts and check the protection items', body: 'Decide where two sources disagree and confirm that personal data is protected as agreed.',
      src: ['Data · ER Diagram', 'data', 'model'], tags: ['data', 'privacy'] },
    { stage: 'data', gate: 'data', kind: 'gate', type: 'User story',
      title: 'Approve the data design', body: 'As Business Owner and Data Owner, approve the lead fields, rules and protection.',
      src: ['Data · ER Diagram', 'data', 'model'], tags: ['approval'] },

    { stage: 'design', gate: 'design', kind: 'ms', ms: ['commentsResolved'], role: 'designReviewers', type: 'Task',
      title: 'Review the architecture and prototype, and resolve comments', body: 'Walk through the proposed design and prototype screens. Comment on anything that needs to change.',
      src: ['Design · Architecture', 'design', 'architecture'], tags: ['review'] },
    { stage: 'design', gate: 'design', kind: 'gate', type: 'User story',
      title: 'Approve the design', body: 'As a Design Reviewer, approve the architecture and prototype that will be planned and built.',
      src: ['Design · Prototype & versions', 'design', 'prototype'], tags: ['approval'] },

    { stage: 'plan', gate: 'plan', kind: 'gate', type: 'User story',
      title: 'Approve the build plan and test scenarios', body: 'As a Design Reviewer, check the build plan and test scenarios AIAE wrote, then approve them.',
      src: ['Plan · Build plan', 'plan', 'plan'], tags: ['approval'] },

    { stage: 'build', gate: 'code', kind: 'ms', ms: ['reviewChecklist'], role: 'prReviewer', type: 'Task',
      title: 'Review the code changes against the checklist', body: 'Read the plain-words summary of the code changes and tick through the review checklist.',
      src: ['Build · Review & approve', 'build', 'changes'], tags: ['code-review'] },
    { stage: 'build', gate: 'code', kind: 'gate', type: 'User story',
      title: 'Approve the code changes', body: 'As the Code Reviewer, approve the changes so AIAE can build the sandbox and test them.',
      src: ['Build · Review & approve', 'build', 'changes'], tags: ['approval'] },

    { stage: 'test', gate: 'uatRelease', kind: 'ms', ms: ['issuesResolved'], role: 'uatTech', type: 'Task',
      title: 'Decide what to do about the test issues', body: 'Where a scenario needs attention, choose whether AIAE fixes it or the result stands.',
      src: ['Test · Testing', 'test', 'running'], tags: ['testing'] },
    { stage: 'test', gate: 'uatRelease', kind: 'gate', type: 'User story',
      title: 'Approve the test release', body: 'As Business Owner and Technical UAT approver, approve the tested version for user testing.',
      src: ['Test · Evidence report', 'test', 'evidence'], tags: ['approval'] },

    { stage: 'uat', gate: 'uat', kind: 'signoff', role: 'uatTech', type: 'Task',
      title: 'Technical user testing sign-off', body: 'Try the test app and accept each scenario, or raise an issue. Sign off on the same version the business approves.',
      src: ['User testing · Sign-off', 'uat', 'testing'], tags: ['uat'] },
    { stage: 'uat', gate: 'uat', kind: 'signoff', role: 'uatBiz', type: 'Task',
      title: 'Business user testing sign-off', body: 'Confirm the system behaves the way the business agreed: the right leads, the right messages, at the right times.',
      src: ['User testing · Sign-off', 'uat', 'testing'], tags: ['uat'] },

    { stage: 'golive', gate: 'golive', kind: 'ms', ms: ['readiness'], role: 'deploymentOwner', type: 'Task',
      title: 'Finish the handover checklist', body: 'Work through the handover items: install guide, runbook, roll-back plan and the pilot group.',
      src: ['Handover · Readiness', 'go-live', 'readiness'], tags: ['handover'] },
    { stage: 'golive', gate: 'golive', kind: 'gate', type: 'User story',
      title: 'Approve the pilot release', body: 'As the Deployment Owner, approve the release to the India pilot. The approval records who released it.',
      src: ['Handover · Readiness', 'go-live', 'readiness'], tags: ['approval'] },

    { stage: 'monitor', gate: 'golive', kind: 'after', role: 'businessOwner', type: 'Feature', iteration: 'Iteration 2',
      title: 'Decide on AIAE’s suggestion: hand off consultation-page visitors at a score of 70',
      body: 'Monitoring suggests handing consultation-page visitors to advisors at 70 instead of 80. Validate the sample in the pilot, then decide whether to change the next version.',
      src: ['Monitoring · System health', 'operations', 'health'], tags: ['monitoring', 'next-version'] }
  ];

  /* ------------------------------------------------------------ state of one ticket */
  function derive(sys, p) {
    var g = gate(sys, p.gate);
    var done = g.status === 'approved';
    var t = g.approvedAt || null;
    switch (p.kind) {
      case 'ms':
        if (done) return { state: 'Closed', at: t, why: 'The stage was approved.' };
        if (msDone(sys, p.stage, p.ms)) return { state: 'Resolved', at: null, why: 'The work is done; the stage approval is still to come.' };
        if (msAny(sys, p.stage, p.ms)) return { state: 'Active', at: null, why: 'In progress.' };
        return { state: 'New', at: null, why: 'The stage is open and this has not been started.' };
      case 'gate': {
        if (done) return { state: 'Closed', at: t, why: 'Approved.' };
        if (g.status === 'invalidated') return { state: 'Active', at: g.invalidatedAt || null, why: 'An earlier step changed, so this approval needs to be given again.', redo: true };
        if (g.status === 'awaiting') return { state: 'Active', at: g.requestedAt || null, why: 'Sent for approval and waiting for the approver.' };
        var stageMs = (AIAE.MILESTONES && AIAE.MILESTONES[p.stage]) || [];
        var ready = stageMs.length && stageMs.every(function (m) { return ms(sys, p.stage, m[0]) >= 0.999; });
        if (ready) return { state: 'Active', at: null, why: 'Everything is ready for the approval decision.' };
        return { state: 'New', at: null, why: 'Waiting for the earlier work in this stage.' };
      }
      case 'signoff': {
        var s = g.signoffs && g.signoffs[p.role];
        if (done || s) return { state: 'Closed', at: (s && s.at) || t, why: 'Signed off.' };
        if (at(sys, 'uat.testing')) return { state: 'Active', at: null, why: 'User testing is running.' };
        return { state: 'New', at: null, why: 'Waiting for the test release to reach user testing.' };
      }
      default:
        return { state: 'New', at: null, why: 'Found by the business monitoring review; decide in the pilot retrospective.' };
    }
  }

  function visible(sys, p) {
    if (p.kind === 'after') return approved(sys, 'golive') || sys.status === 'in-use';
    return stageOpen(sys, p.gate);
  }

  /* Code review decisions create their own tickets, after the fixed ones. */
  function reviewItems(sys, firstId) {
    var out = [];
    var decisions = (sys.build && sys.build.code && sys.build.code.decisions) || [];
    var rules = (AIAE.buildAnalyzer && AIAE.buildAnalyzer.rules) || [];
    var reviewer = (people(sys, 'prReviewer') || [])[0];
    decisions.forEach(function (d, i) {
      var f = rules.filter(function (x) { return x.id === d.findingId; })[0] || null;
      var codeDone = approved(sys, 'code');
      var base = { id: String(firstId + i), stage: 'build', stageLabel: stageName(sys, 'build'), reqs: f ? [f.req] : [], iteration: 'Iteration 1', created: d.at || null,
        source: { label: 'Build · AIAE code review · ' + (d.path || ''), page: 'build', view: 'changes' } };
      if (d.choice === 'aiae-fix') {
        out.push(Object.assign(base, { type: 'Bug', title: 'Fix applied in code review: ' + (d.note || 'code re-checked'), body: f ? f.detail : 'AIAE applied a fix during code review.',
          assignees: [{ kind: 'person', id: AIAE.person(d.by) ? d.by : reviewer }], tags: ['code-review'],
          state: codeDone ? 'Closed' : 'Resolved', changedAt: d.at || null,
          why: codeDone ? 'The code changes were approved with the fix in place.' : 'The reviewer asked AIAE to fix it, and the checks pass again.' }));
      } else {
        out.push(Object.assign(base, { type: 'Task', title: 'Record why the reviewer’s version stays', body: f ? f.detail : 'The reviewer kept their version of the code; the reason is on record.',
          assignees: [{ kind: 'person', id: AIAE.person(d.by) ? d.by : reviewer }], tags: ['compliance-override'],
          state: codeDone ? 'Closed' : 'Active', changedAt: d.at || null,
          why: codeDone ? 'The code changes were approved with the reason on record.' : 'Kept with a reason; the compliance record stays open until the code is approved.' }));
      }
    });
    return out;
  }

  /* All visible tickets for a system, in id order. Ids are fixed by the plan, so a ticket keeps its number as the lifecycle moves. */
  function snapshot(sys) {
    if (!sys || !sys.gates) return null;
    var manual = (sys.boards && sys.boards.manual) || {};
    var items = [];
    PLAN.forEach(function (p, i) {
      if (!visible(sys, p)) return;
      var d = derive(sys, p);
      var assignees = (p.kind === 'gate' ? gatePeople(sys, p.gate) : people(sys, p.role)).map(function (pid) { return { kind: 'person', id: pid }; });
      items.push({
        id: String(FIRST_ID + i), type: p.type, title: p.title, body: p.body, stage: p.stage, stageLabel: stageName(sys, p.stage), assignees: assignees,
        tags: d.redo ? p.tags.concat('redo') : p.tags.slice(), iteration: p.iteration || 'Iteration 1', reqs: [],
        created: openedAt(sys, p.gate) || sys.createdAt || null,
        source: { label: p.src[0], page: p.src[1], view: p.src[2] },
        state: d.state, changedAt: d.at, why: d.why
      });
    });
    items = items.concat(reviewItems(sys, FIRST_ID + PLAN.length));
    items.forEach(function (it) {
      it.href = url(sys, it.id);
      var m = manual[it.id];
      it.moved = false;
      if (m && STATES.indexOf(m.state) !== -1) {
        var who = AIAE.person(m.by);
        it.state = m.state; it.changedAt = m.at; it.moved = true;
        it.why = 'Moved to ' + m.state + ' on the board' + (who ? ' by ' + who.name : '') + '. The approvals no longer change it until it follows them again.';
      }
    });
    items.sort(function (a, b) { return Number(a.id) - Number(b.id); });
    return { org: (sys.repo && sys.repo.org) || 'pnbmetlife-aiae', space: space(sys), items: items };
  }

  function counts(items) {
    var c = { New: 0, Active: 0, Resolved: 0, Closed: 0 };
    (items || []).forEach(function (i) { c[i.state] = (c[i.state] || 0) + 1; });
    return c;
  }

  /* A person moves a ticket (state = a column name), or hands it back to the approvals (state = null). */
  function move(sys, id, state, by, t) {
    var b = sys.boards = sys.boards || { manual: {} };
    b.manual = b.manual || {};
    if (state === null) { delete b.manual[String(id)]; return true; }
    if (STATES.indexOf(state) === -1) return false;
    b.manual[String(id)] = { state: state, by: by, at: t || Date.now() };
    return true;
  }

  AIAE.boards = {
    snapshot: snapshot,
    counts: counts,
    move: move,
    stateOrder: STATES,
    /* Stages that have tickets, in lifecycle order, for the stage filter. */
    stages: function (sys) {
      var out = [];
      PLAN.forEach(function (p) { if (out.indexOf(p.stage) === -1) out.push(p.stage); });
      return out.map(function (k) { return { key: k, label: stageName(sys, k) }; });
    },
    /* Tickets that still need someone, for the sidebar badge. */
    open: function (sys) {
      var s = snapshot(sys);
      return s ? s.items.filter(function (i) { return i.state !== 'Closed'; }).length : 0;
    }
  };
})();
