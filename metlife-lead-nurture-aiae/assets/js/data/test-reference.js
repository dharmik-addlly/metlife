/* AIAE Lead Management — data/test-reference.js. Page 19: read-only SAMPLE test outcomes for the client walkthrough.
 * Builds on the approved Plan/Requirements case records (IDs, steps and expected results are copied, never edited).
 * Nothing here writes to a project, creates saved evidence or approves a gate; it is only read by the reference Test view.
 * Data file rule: registration helpers only, no DOM. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var STATUSES = ['passed', 'failed', 'blocked', 'unrun'];
  var LABEL = { passed: 'Passed', failed: 'Failed', blocked: 'Blocked', unrun: 'Not run' };

  /* The one sample failure is the same for both markets: a message queued before consent was withdrawn is still sent.
   * It is attached to the approved Consent case of scenario SC-06; the approved expected result is read from that case. */
  var FAILURE = {
    JP: {
      lead: 'JP-0391 · 鈴木 美咲 (Suzuki Misaki)',
      inputs: [
        ['Sample lead', 'JP-0391 · 鈴木 美咲 (Suzuki Misaki), day 3 of the journey'],
        ['Message already queued', 'Day-4 reminder email, due 09:00 JST'],
        ['Consent event', 'Opt-in withdrawn at 08:20 JST (OPT_IN 1 → withdrawn)'],
        ['Case rule', 'Contact is blocked before sending, and the decision is recorded']
      ],
      observed: 'The day-4 reminder queued before the withdrawal was sent 40 minutes after it. No consent decision was recorded at send time.',
      timeline: 'Reminder queued 07:55 JST · opt-in withdrawn 08:20 JST · reminder sent 09:00 JST',
      impact: '1 of 9 sample withdrawals still produced a message; the other 8 stopped correctly. Nothing was sent to a real person.',
      channel: 'email'
    },
    IN: {
      lead: 'IN-0588 · Sample lead',
      inputs: [
        ['Sample lead', 'IN-0588, first-reminder SMS already queued'],
        ['Message already queued', 'SMS reminder, due 10:30 IST'],
        ['Consent event', 'Number added to the do-not-contact list at 10:12 IST'],
        ['Case rule', 'Contact is blocked before sending, and the decision is recorded']
      ],
      observed: 'The SMS queued before the list update was sent at 10:31 IST. No consent decision was recorded at send time.',
      timeline: 'SMS queued 10:05 IST · number listed 10:12 IST · SMS sent 10:31 IST',
      impact: '1 sample lead on the do-not-contact list still produced a message. Nothing was sent to a real person.',
      channel: 'SMS'
    }
  };
  var CAUSE = 'Consent was checked when the message was queued, not again when it was sent. A change between those two moments went unnoticed.';

  /* Cases that cannot be passed in this sample, with the reason and the owner of the next action.
   * Blocked = a prerequisite is missing. Not run = no attempt was made. Neither counts as passed. */
  var UNTESTED = {
    JP: [
      { scenario: 'SC-16', types: ['positive', 'boundary', 'recovery'], status: 'blocked',
        reason: 'The Salesforce advisor-queue sandbox is not yet approved by MetLife. The sample stub cannot prove the 5-minute handoff time.',
        owner: 'MetLife Platform', next: 'Provide approved sandbox access, then run these cases again.' },
      { scenario: ['SC-21', 'SC-22', 'SC-23', 'SC-24'], types: ['positive'], status: 'unrun',
        reason: 'The comparison needs the deployed Japan POC outputs. MetLife has not supplied them, so no comparison was attempted.',
        owner: 'MetLife Japan Business', next: 'Supply the reference outputs and permitted differences.' }
    ],
    IN: [
      { scenario: ['SC-13', 'SC-19'], types: ['positive'], status: 'blocked',
        reason: 'The sales and call-centre destinations are sample stubs. Delivery to the real destination cannot be shown.',
        owner: 'MetLife Platform', next: 'Provide approved sandbox destinations, then run these cases again.' },
      { scenario: 'SC-13', types: ['recovery'], status: 'blocked',
        reason: 'A retry after a destination outage needs a destination that can be switched off. The stub cannot do that.',
        owner: 'MetLife Platform', next: 'Provide an approved destination that supports outage testing.' },
      { scenario: ['SC-16', 'SC-18'], types: ['positive'], status: 'unrun',
        reason: 'Approved Hindi and WhatsApp templates are still waiting for the qualified language reviewer, so these cases were not attempted.',
        owner: 'MetLife India Business', next: 'Record the template review, then run these cases.' }
    ]
  };

  function market(sys) { return sys && sys.market === 'IN' ? 'IN' : 'JP'; }
  function arr(x) { return Array.isArray(x) ? x : [x]; }
  function typeLabel(t) { return AIAE.requirementsModel.CASE_TYPES.filter(function (c) { return c.key === t; }).map(function (c) { return c.label; })[0] || t; }

  function counts(list, run) {
    var c = { total: 0, passed: 0, failed: 0, blocked: 0, unrun: 0 };
    list.forEach(function (x) { c.total++; c[x[run].status]++; });
    return c;
  }

  /* Final system checks. The regression row is derived from the case results; the rest are sample counts. */
  function finalChecks(mk, run2, total) {
    var focus = mk === 'JP' ? 'Japanese rendering and wording review by the qualified Japanese reviewer' : 'Hindi wording and keyboard review by the named MetLife reviewer';
    var queue = mk === 'JP' ? 'Salesforce advisor queue (sample stub)' : 'Sales and call-centre destinations (sample stubs)';
    return [
      { id: 'regression', label: 'Regression', detail: 'Full approved case set accounted for; eligible cases retested', total: total, passed: run2.passed, failed: run2.failed, blocked: run2.blocked, unrun: run2.unrun,
        note: 'Blocked and not-run cases from the task tests stay open here.' },
      { id: 'journeys', label: 'Complete journeys', detail: 'Whole lead journeys from sign-up to handoff', total: 6, passed: 6, failed: 0, blocked: 0, unrun: 0 },
      { id: 'integration', label: 'Integrations and data contracts', detail: 'Supplied API contracts and data mapping on sample data', total: 10, passed: 9, failed: 0, blocked: 1, unrun: 0,
        note: 'Blocked: ' + queue + ' is not connected.' },
      { id: 'accessibility', label: 'Accessibility', detail: 'Keyboard use, labels and contrast on the advisor and sales screens', total: 12, passed: 10, failed: 0, blocked: 0, unrun: 2,
        note: 'Not run: ' + focus + '.' },
      { id: 'security', label: 'Security', detail: 'Secret and dependency scans, access control, personal data kept out of logs', total: 14, passed: 14, failed: 0, blocked: 0, unrun: 0 },
      { id: 'recovery', label: 'Recovery', detail: 'Restart during a send, channel outage, queue replay and roll-back', total: 8, passed: 8, failed: 0, blocked: 0, unrun: 0 }
    ];
  }

  function reviewerName(sys) {
    var id = sys && AIAE.model.stageApprovers(sys, 'test') && (AIAE.model.stageApprovers(sys, 'test').uatTech || AIAE.model.stageApprovers(sys, 'test').prReviewer);
    id = Array.isArray(id) ? id[0] : id;
    var p = id && AIAE.person && AIAE.person(id);
    return p ? p.name : 'The independent QA reviewer';
  }

  /* Public: the complete read-only sample for one project. Returns null when the approved case set is missing. */
  function build(sys) {
    var T = AIAE.testLib;
    if (!sys || !T) return null;
    var c = T.content(sys), scenarios = T.scenarios(sys, c);
    if (!scenarios.length) return null;
    var mk = market(sys), fail = FAILURE[mk], reqTitle = {};
    var plan = (AIAE.content(sys, 'plan') || {}).requirements || [];
    plan.forEach(function (r) { reqTitle[r.id] = r.title; });
    var untested = UNTESTED[mk], caseList = [], failureCase = null;

    var out = scenarios.map(function (s) {
      var cases = (s.cases || []).map(function (tc) {
        var rule = null;
        untested.forEach(function (u) {
          if (!rule && arr(u.scenario).indexOf(s.id) !== -1 && u.types.indexOf(tc.caseType) !== -1) rule = u;
        });
        var isFailure = s.id === 'SC-06' && tc.caseType === 'consent';
        var passedText = tc.caseType === 'positive' && s.observed ? s.observed : 'Matched the approved expected result.';
        var rec = {
          id: tc.id, testId: tc.testId, type: tc.caseType, label: tc.caseLabel, title: tc.title, steps: (tc.steps || []).slice(), expected: tc.expected,
          scenarioId: s.id, req: s.req,
          run1: { status: 'passed', observed: passedText },
          run2: { status: 'passed', observed: passedText }
        };
        if (rule) {
          var r = { status: rule.status, observed: rule.status === 'blocked' ? 'Not executed: a prerequisite is missing.' : 'Not attempted.', reason: rule.reason, owner: rule.owner, next: rule.next };
          rec.run1 = r; rec.run2 = Object.assign({}, r);
        }
        if (isFailure) {
          rec.run1 = { status: 'failed', observed: fail.observed, reason: CAUSE };
          rec.run2 = { status: 'passed', observed: 'The queued message was held at send time and the consent decision was recorded. Same expected result as run 1.', retested: true };
          failureCase = rec;
        }
        caseList.push(rec);
        return rec;
      });
      return { id: s.id, req: s.req, title: s.planTitle || s.title, question: s.question, given: s.given, when: s.when, then: s.then, data: s.data, expected: s.expected, group: s.groupLabel, cases: cases };
    });

    var reqIds = [];
    out.forEach(function (s) { if (reqIds.indexOf(s.req) === -1) reqIds.push(s.req); });
    var requirements = reqIds.sort().map(function (id) {
      var list = caseList.filter(function (x) { return x.req === id; });
      var scs = out.filter(function (s) { return s.req === id; });
      return { id: id, title: reqTitle[id] || (c.reqTitles || {})[id] || (scs[0] && scs[0].group) || id, scenarios: scs.length, run1: counts(list, 'run1'), run2: counts(list, 'run2') };
    });

    var run1 = counts(caseList, 'run1'), run2 = counts(caseList, 'run2');
    var leads = T.leads(sys, c);
    var reviewer = reviewerName(sys);
    var unrunList = caseList.filter(function (x) { return x.run2.status === 'blocked' || x.run2.status === 'unrun'; });

    return {
      reference: true, market: mk, leads: leads, dataset: leads + ' ' + (c.datasetLabel || 'sample leads'),
      candidates: { tested: { id: '02', label: 'Candidate 02', origin: 'Reviewed in Build' }, corrected: { id: '03', label: 'Candidate 03', origin: 'Bounded correction of Candidate 02' } },
      scenarios: out, requirements: requirements, cases: caseList,
      counts: { run1: run1, run2: run2 }, total: caseList.length,
      failure: {
        caseRecord: failureCase, lead: fail.lead, inputs: fail.inputs, timeline: fail.timeline, impact: fail.impact, channel: fail.channel,
        cause: CAUSE, severity: 'Medium', id: 'F-01',
        fix: 'Check consent again at the moment of sending. A message whose consent changed after it was queued is held and the decision is recorded.',
        before: 'queued message → send', after: 'queued message → re-check consent → send or hold (decision recorded)',
        diff: [['-', 'send(message)'], ['+', 'if not consent_active(lead, channel):'], ['+', '    hold(message, reason="consent withdrawn")'], ['+', '    return record_decision(message)'], ['+', 'send(message)']],
        preserved: ['The approved expected result is unchanged.', 'No test case was edited, skipped or relaxed.', 'Human-owned edits and supplied priority scores are untouched.']
      },
      untested: unrunList, finalChecks: finalChecks(mk, run2, caseList.length),
      review: { reviewer: reviewer, decision: 'Sample review · accepted with open items' },
      statuses: STATUSES, labels: LABEL
    };
  }

  AIAE.testReference = { build: build, STATUSES: STATUSES, LABEL: LABEL, typeLabel: typeLabel };
})();
