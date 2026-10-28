/* AIAE Lead Nurturing — data/boards.js. Azure Boards work items (owner: package B6).
 * Every time a stage needs a PERSON to do something (answer questions, review, resolve, sign off, approve), that
 * work is a ticket on the system's Azure Board. AIAE's own work (analysing, building, running tests) is not ticketed.
 * Tickets appear as the lifecycle unlocks each stage, in lifecycle order, and their state is DERIVED on every read
 * from the system's gates, milestones and checkpoints, so the board always matches the walkthrough:
 *   To Do        the stage is open and the person has not started
 *   In Progress  in progress, or waiting on a decision
 *   Review       the person's work is done; the stage approval is still to come
 *   Closed       the stage was approved
 * A person can also drag a ticket to another column; that choice is kept in sys.boards.manual until they hand it back.
 * Nothing here talks to a live Azure DevOps project; work item links are samples. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var STATES = ['To Do', 'In Progress', 'Review', 'Closed'];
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
    { stage: 'context', gate: 'repoBaseline', kind: 'gate', type: 'User story',
      title: 'Verify the repository baseline', body: 'As the Repository Owner and Technical Lead, confirm read access, the development branch, main-branch protection and component owners so requirements can begin.',
      src: ['Context · Context package', 'context', 'package'], tags: ['approval', 'repository'] },

    { stage: 'requirements', gate: 'requirements', kind: 'ms', ms: ['reviewed', 'questionsResolved'], role: 'businessOwner', type: 'Task',
      title: 'Review the requirements and settle open questions', body: 'Check each business requirement and decide the open questions AIAE has listed.',
      src: ['Requirements · Review & approve', 'requirements', 'review'], tags: ['review'] },
    { stage: 'requirements', gate: 'requirements', kind: 'gate', type: 'User story',
      title: 'Approve the requirements', body: 'As the Business Owner, approve the requirements that the design will be built from.',
      src: ['Requirements · Review & approve', 'requirements', 'review'], tags: ['approval'] },
    { stage: 'requirements', gate: 'testCases', kind: 'gate', type: 'User story',
      title: 'Approve and lock the test and UAT cases', body: 'As the QA Lead, approve the Positive, Negative, Boundary and Edge cases and their expected results; the Business Owner confirms the outcomes. Approval locks the cases and creates the draft UAT sheet.',
      src: ['Requirements · Test cases', 'requirements', 'cases'], tags: ['approval', 'tests'] },

    { stage: 'data', gate: 'data', kind: 'ms', ms: ['sourcesConfirmed', 'fieldsMapped'], role: 'dataOwner', type: 'Task',
      title: 'Confirm the data sources and map the required fields', body: 'Confirm which systems the lead data comes from and check how each field is mapped.',
      src: ['Data · Field mapping', 'data', 'mapping'], tags: ['data'] },
    { stage: 'data', gate: 'data', kind: 'ms', ms: ['conflictsResolved', 'protectionChecked'], role: 'dataOwner', type: 'Task',
      title: 'Resolve data conflicts and check the protection items', body: 'Decide where two sources disagree and confirm that personal data is protected as agreed.',
      src: ['Data · ER Diagram', 'data', 'model'], tags: ['data', 'privacy'] },
    { stage: 'data', gate: 'data', kind: 'ms', ms: ['mappingApproved', 'flowApproved', 'erApproved'], role: 'dataOwner', type: 'Task',
      title: 'Approve the field mapping, the data-flow diagram and the ER diagram', body: 'Each of the three data designs is approved on its own. A design that is sent back is the only one that needs approving again.',
      src: ['Data · Field mapping', 'data', 'mapping'], tags: ['data', 'approval'] },
    { stage: 'data', gate: 'data', kind: 'gate', type: 'User story',
      title: 'Approve the data design', body: 'As Business Owner and Data Owner, approve the lead fields, rules and protection.',
      src: ['Data · ER Diagram', 'data', 'model'], tags: ['approval'] },

    { stage: 'design', gate: 'design', kind: 'ms', ms: ['commentsResolved'], role: 'designReviewers', type: 'Task',
      title: 'Review the architecture and prototype, and resolve comments', body: 'Walk through the proposed design and prototype screens. Comment on anything that needs to change.',
      src: ['Design · Architecture', 'design', 'architecture'], tags: ['review'] },
    { stage: 'design', gate: 'design', kind: 'ms', ms: ['prototypeApproved', 'systemApproved', 'aiApproved'], role: 'designReviewers', type: 'Task',
      title: 'Approve the prototype, the system and infrastructure architecture, and the AI architecture', body: 'The prototype, the system and infrastructure architecture and the AI architecture are each approved on their own.',
      src: ['Design · Architecture', 'design', 'architecture'], tags: ['design', 'approval'] },
    { stage: 'design', gate: 'design', kind: 'gate', type: 'User story',
      title: 'Approve the design', body: 'As a Design Reviewer, approve the architecture and prototype that will be planned and built.',
      src: ['Design · Prototype & versions', 'design', 'prototype'], tags: ['approval'] },
    { stage: 'design', gate: 'arb', kind: 'gate', type: 'User story',
      title: 'Record the registration and ARB approval', body: 'As the Governance Owner, record the EAI/DPC and RUBI, RUAI/PRA decisions and the ARB approval for the versioned SAD, with its conditions, so the plan can be finalised.',
      src: ['Design · Registration & ARB', 'design', 'governance'], tags: ['approval', 'governance'] },

    { stage: 'plan', gate: 'plan', kind: 'gate', type: 'User story',
      title: 'Approve the build plan', body: 'As a Design Reviewer, check the build plan AIAE wrote and how its tasks link to the locked test cases, then approve it.',
      src: ['Plan · Build plan', 'plan', 'plan'], tags: ['approval'] },

    { stage: 'budget', gate: 'budget', kind: 'ms', ms: ['estimateReviewed'], role: 'businessOwner', type: 'Task',
      title: 'Review the delivery time and budget estimate', body: 'Check the time range, the container hours and the itemized cost AIAE worked out from the approved plan.',
      src: ['Time & budget · Estimate', 'budget', 'budget'], tags: ['budget'] },
    { stage: 'budget', gate: 'budget', kind: 'gate', type: 'User story',
      title: 'Approve the delivery time and budget', body: 'As the Business Owner and the Budget Owner, approve the time and budget before any coding starts.',
      src: ['Time & budget · Estimate', 'budget', 'budget'], tags: ['approval'] },
    { stage: 'design', gate: 'preview', kind: 'gate', type: 'User story',
      title: 'Accept the deployed prototype preview', body: 'As the Business Owner, try the exact container preview, record feedback against the requirement and screen versions, then accept it before any code is written.',
      src: ['Design · Deployed preview', 'design', 'preview'], tags: ['approval', 'preview'] },

    { stage: 'test', gate: 'uatRelease', kind: 'ms', ms: ['issuesResolved'], role: 'uatTech', type: 'Task',
      title: 'Decide what to do about the test issues', body: 'Where a scenario needs attention, choose whether AIAE fixes it or the result stands.',
      src: ['Test · Testing', 'test', 'running'], tags: ['testing'] },
    { stage: 'test', gate: 'uatRelease', kind: 'gate', type: 'User story',
      title: 'Approve the final test evidence', body: 'As Business Owner and Technical UAT approver, approve the final test evidence so the system can be handed over.',
      src: ['Test · Evidence report', 'test', 'evidence'], tags: ['approval'] },

    { stage: 'golive', gate: 'golive', kind: 'ms', ms: ['readiness'], role: 'deploymentOwner', type: 'Task',
      title: 'Finish the handover checklist', body: 'Work through the handover items: knowledge transfer, install guide, runbook and roll-back plan.',
      src: ['Handover · Readiness', 'go-live', 'readiness'], tags: ['handover'] },
    { stage: 'golive', gate: 'golive', kind: 'gate', type: 'User story',
      title: 'Approve the handover', body: 'As the Deployment Owner, approve the handover package for MetLife. The approval records who handed it over.',
      src: ['Handover · Readiness', 'go-live', 'readiness'], tags: ['approval'] },

    { stage: 'enterprise', gate: 'enterprise', kind: 'ms', ms: ['enterprisePr', 'enterpriseCi', 'uatDeployed'], role: 'deploymentOwner', type: 'Task',
      title: 'Run MetLife’s own PR and CI checks and deploy to UAT', body: 'MetLife runs its enterprise PR and CI checks on the handed-over code and deploys the exact approved image to its UAT environment.',
      src: ['MetLife delivery · Pipeline', 'enterprise', 'delivery'], tags: ['enterprise'] },
    { stage: 'enterprise', gate: 'enterprise', kind: 'gate', type: 'User story',
      title: 'Approve the MetLife UAT deployment', body: 'As the Deployment Owner and the Security Owner, approve the controlled deployment to the MetLife UAT environment.',
      src: ['MetLife delivery · Pipeline', 'enterprise', 'delivery'], tags: ['approval'] },

    { stage: 'uat', gate: 'uat', kind: 'signoff', role: 'uatTech', type: 'Task',
      title: 'Technical user testing sign-off', body: 'Try the test app and accept each scenario, or raise an issue. Sign off on the same version the business approves.',
      src: ['User testing · Sign-off', 'uat', 'testing'], tags: ['uat'] },
    { stage: 'uat', gate: 'uat', kind: 'signoff', role: 'uatBiz', type: 'Task',
      title: 'Business user testing sign-off', body: 'Confirm the system behaves the way the business agreed: the right leads, the right messages, at the right times.',
      src: ['User testing · Sign-off', 'uat', 'testing'], tags: ['uat'] },

    { stage: 'acceptance', gate: 'acceptance', kind: 'ms', ms: ['evidenceReviewed'], role: 'businessOwner', type: 'Task',
      title: 'Review the final evidence and user testing results', body: 'Read the final test evidence and the MetLife user testing results before deciding whether to accept the POC.',
      src: ['Acceptance · Decision', 'acceptance', 'decision'], tags: ['acceptance'] },
    { stage: 'acceptance', gate: 'acceptance', kind: 'gate', type: 'User story',
      title: 'Accept the POC', body: 'As the Business Owner and the Business UAT approver, accept, defer or reject the tested POC and record the reason.',
      src: ['Acceptance · Decision', 'acceptance', 'decision'], tags: ['approval'] },

    { stage: 'monitor', gate: 'acceptance', kind: 'after', role: 'businessOwner', type: 'Feature', iteration: 'Iteration 2',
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
        if (msDone(sys, p.stage, p.ms)) return { state: 'Review', at: null, why: 'The work is done; the stage approval is still to come.' };
        if (msAny(sys, p.stage, p.ms)) return { state: 'In Progress', at: null, why: 'In progress.' };
        return { state: 'To Do', at: null, why: 'The stage is open and this has not been started.' };
      case 'gate': {
        if (done) return { state: 'Closed', at: t, why: 'Approved.' };
        if (g.status === 'invalidated') return { state: 'In Progress', at: g.invalidatedAt || null, why: 'An earlier step changed, so this approval needs to be given again.', redo: true };
        if (g.status === 'awaiting') return { state: 'In Progress', at: g.requestedAt || null, why: 'Sent for approval and waiting for the approver.' };
        var stageMs = (AIAE.MILESTONES && AIAE.MILESTONES[p.stage]) || [];
        var ready = stageMs.length && stageMs.every(function (m) { return ms(sys, p.stage, m[0]) >= 0.999; });
        if (ready) return { state: 'In Progress', at: null, why: 'Everything is ready for the approval decision.' };
        return { state: 'To Do', at: null, why: 'Waiting for the earlier work in this stage.' };
      }
      case 'signoff': {
        var s = g.signoffs && g.signoffs[p.role];
        if (done || s) return { state: 'Closed', at: (s && s.at) || t, why: 'Signed off.' };
        if (at(sys, 'uat.testing')) return { state: 'In Progress', at: null, why: 'User testing is running.' };
        return { state: 'To Do', at: null, why: 'Waiting for the deployment to the MetLife UAT environment.' };
      }
      default:
        return { state: 'To Do', at: null, why: 'Found by the business monitoring review; decide in the pilot retrospective.' };
    }
  }

  function visible(sys, p) {
    if (p.kind === 'after') return approved(sys, 'acceptance') || sys.status === 'in-use';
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
          state: codeDone ? 'Closed' : 'Review', changedAt: d.at || null,
          why: codeDone ? 'The code changes were approved with the fix in place.' : 'The reviewer asked AIAE to fix it, and the checks pass again.' }));
      } else {
        out.push(Object.assign(base, { type: 'Task', title: 'Record why the reviewer’s version stays', body: f ? f.detail : 'The reviewer kept their version of the code; the reason is on record.',
          assignees: [{ kind: 'person', id: AIAE.person(d.by) ? d.by : reviewer }], tags: ['compliance-override'],
          state: codeDone ? 'Closed' : 'In Progress', changedAt: d.at || null,
          why: codeDone ? 'The code changes were approved with the reason on record.' : 'Kept with a reason; the compliance record stays open until the code is approved.' }));
      }
    });
    return out;
  }

  /* One ticket per coding task, created when the plan is approved. AIAE moves it (To Do, In Progress, Review) as the task moves
   * through the pipeline; only a person closes it, and that happens when the POC is accepted. */
  function taskItems(sys, firstId) {
    if (!approved(sys, 'plan') || !AIAE.buildPipeline) return [];
    var accepted = approved(sys, 'acceptance'), at = gate(sys, 'acceptance').approvedAt || null;
    return AIAE.buildPipeline.taskStates(sys).map(function (r, i) {
      var t = r.task;
      var state = accepted ? 'Closed' : r.board;
      var why = accepted ? 'A person accepted the POC and closed the ticket.'
        : r.board === 'Review' ? 'Its tests passed. AIAE moved it to Review; a person closes it after acceptance.'
        : r.board === 'In Progress' ? 'AIAE is working on it: branch, PR checks, CI image and tests.' : 'Waiting for coding to start.';
      return { id: String(firstId + i), type: 'Task', title: t.id + ' · ' + t.title, body: t.detail || t.description || '', stage: 'build', stageLabel: stageName(sys, 'build'),
        reqs: (t.reqs || []).slice(), assignees: [{ kind: 'agent', id: 'aiae' }], tags: ['delivery-task', t.owner && t.owner.id === 'frontend' ? 'frontend' : 'backend'],
        iteration: 'Iteration 1', created: gate(sys, 'plan').approvedAt || sys.createdAt || null, source: { label: 'Build · Task pipeline', page: 'build', view: 'pipeline' },
        state: state, changedAt: accepted ? at : null, why: why };
    });
  }

  /* A UAT case that failed or was blocked gets its own linked bug, for the same requirement. It waits in To Do for the fix to be
   * approved, moves to Review when MetLife retests and the case passes, and a person closes it when the POC is accepted. */
  var UAT_TICKET_OFFSET = 100;
  function uatItems(sys, firstId) {
    if (!approved(sys, 'enterprise') || !AIAE.uatLib) return [];
    var accepted = approved(sys, 'acceptance'), at = gate(sys, 'acceptance').approvedAt || null, out = [];
    AIAE.uatLib.caseList(sys).forEach(function (c, i) {
      var r = c.record;
      if (!r || (r.outcome === 'passed' && !r.everFailed)) return;
      if (!r.outcome) return;
      var passed = r.outcome === 'passed';
      var state = accepted ? 'Closed' : passed ? 'Review' : 'To Do';
      var why = accepted ? 'A person accepted the POC and closed the ticket.'
        : passed ? 'MetLife retested the case and it passed. A person closes the ticket after acceptance.'
        : 'Approve the fix. AIAE fixes it on the same task branch, the checks run again and MetLife retests.';
      out.push({ id: String(firstId + i), type: 'Bug', title: 'UAT ' + c.id + (r.outcome === 'blocked' ? ' blocked: ' : ' failed: ') + c.title, body: r.comment || c.expected || '', stage: 'uat', stageLabel: stageName(sys, 'uat'),
        reqs: c.req ? [c.req] : [], assignees: people(sys, 'uatTech').map(function (pid) { return { kind: 'person', id: pid }; }), tags: ['uat', 'defect', c.id],
        iteration: 'Iteration 1', created: r.completedAt || null, source: { label: 'User testing · ' + c.id, page: 'uat', view: 'testing' },
        state: state, changedAt: accepted ? at : (r.completedAt || null), why: why, caseId: c.id });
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
    items = items.concat(taskItems(sys, FIRST_ID + PLAN.length + 40));
    items = items.concat(uatItems(sys, FIRST_ID + PLAN.length + UAT_TICKET_OFFSET));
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
    var c = { 'To Do': 0, 'In Progress': 0, Review: 0, Closed: 0 };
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

  /* A sample pull request link in the same Azure DevOps project. Nothing here calls Azure. */
  function prUrl(sys, n) {
    var r = sys.repo || {};
    return 'https://dev.azure.com/' + (r.org || 'pnbmetlife-aiae') + '/' + encodeURIComponent(r.project || 'Lead Nurturing') + '/_git/' + (r.name || sys.id) + '/pullrequest/' + n;
  }

  AIAE.boards = {
    prUrl: prUrl,
    snapshot: snapshot,
    counts: counts,
    move: move,
    /* The linked bug of a UAT case that failed or was blocked, or null. */
    ticketForCase: function (sys, caseId) {
      var s = snapshot(sys);
      return s ? (s.items.filter(function (i) { return i.caseId === caseId; })[0] || null) : null;
    },
    stateOrder: STATES,
    /* Stages that have tickets, in lifecycle order, for the stage filter. */
    stages: function (sys) {
      var out = [];
      PLAN.forEach(function (p) { if (out.indexOf(p.stage) === -1) out.push(p.stage); });
      if (out.indexOf('build') === -1) out.splice(Math.max(out.indexOf('test'), 0), 0, 'build');
      return out.map(function (k) { return { key: k, label: stageName(sys, k) }; });
    },
    /* Tickets that still need someone, for the sidebar badge. */
    open: function (sys) {
      var s = snapshot(sys);
      return s ? s.items.filter(function (i) { return i.state !== 'Closed'; }).length : 0;
    }
  };
})();
