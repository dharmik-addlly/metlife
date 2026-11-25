/* AIAE Lead Nurturing — data/ops.js. Owner: package B7.
 * Monitoring content (operations.html): guardrail chips, KPIs per time range, pipeline steps, chart series, guardrail
 * numbers, campaign breakdowns, stuck leads and AIAE suggestions (REC-nn). Funnel counts always come from sys.metrics.funnel.
 * Refs: 'jp-newsletter' (Japan base = hero), 'jp-consult' (override), 'in-common' (India base), 'in-senior-dormant' (override).
 * Arrays replace (deepMerge), so every override lists complete arrays.
 * Registers the 'monitor' stage init. AIAE.monitoring holds pure helpers used by pages/operations.js and pages/change.js. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  /* ---------------------------------------------------------------- deterministic series helpers */
  function noise(i, seed) { var x = Math.sin((i + 1) * 12.9898 + seed * 78.233) * 43758.5453; return x - Math.floor(x); }
  function round1(v) { return Math.round(v * 10) / 10; }
  /* 96 quarter-hour points of p95 send delay; spike = values starting at index spikeAt. */
  function quarterHours(base, amp, seed, spikeAt, spike) {
    var out = [];
    for (var i = 0; i < 96; i++) {
      var hour = i / 4;
      var day = Math.sin((hour - 6) / 24 * Math.PI * 2) * amp;
      out.push(round1(base + day + (noise(i, seed) - 0.5) * amp));
    }
    (spike || []).forEach(function (v, k) { out[spikeAt + k] = v; });
    return out;
  }
  function daily(n, base, spread, seed) {
    var out = [];
    for (var i = 0; i < n; i++) out.push(round1(base + (noise(i, seed) - 0.5) * spread));
    return out;
  }
  function hourly(base, spread, seed, peakAt, peak) {
    var out = [];
    for (var i = 0; i < 24; i++) out.push(Math.max(0, Math.round(base + (noise(i, seed) - 0.5) * spread)));
    if (peakAt !== undefined) out[peakAt] = peak;
    return out;
  }
  function counts(n, base, spread, seed) {
    var out = [];
    for (var i = 0; i < n; i++) out.push(Math.max(0, Math.round(base + (noise(i, seed) - 0.5) * spread)));
    return out;
  }
  function trend(n, from, to, wobble, seed) {
    var out = [];
    for (var i = 0; i < n; i++) out.push(round1(from + (to - from) * (i / Math.max(1, n - 1)) + (noise(i, seed) - 0.5) * wobble));
    return out;
  }

  /* ---------------------------------------------------------------- Japan hero: Newsletter → Consultation */
  AIAE.defineContent('jp-newsletter', 'monitor', {
    trafficNote: 'Sample traffic: the POC replays 30 days of sample leads. No live customers are contacted.',
    healthTitle: 'Running normally',
    healthBody: 'Current sample evidence shows delayed delivery events after the 08:00 JST morning sends.',
    watch: { label: 'See the morning send spike', view: 'health' },
    guardrails: [
      { id: 'optin', label: 'Opt-in check on', icon: 'shield-check' },
      { id: 'followups', label: 'Max 3 follow-ups', icon: 'mail' },
      { id: 'quiet', label: 'Quiet hours 21:00–08:00 JST', icon: 'clock' }
    ],
    heroLabel: 'leads handed to advisors',
    kpis: [
      { id: 'optin', label: 'Opt-in rate', unit: '%', values: { '24h': '74', '7d': '76', '30d': '75' }, deltas: { '24h': '−1 pt vs previous day', '7d': '+1 pt vs previous 7 days', '30d': '+2 pts vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'success', '30d': 'success' }, spark: trend(14, 71, 75, 1.2, 1) },
      { id: 'time', label: 'Median time to advisor', unit: 'days', values: { '24h': '1.9', '7d': '1.7', '30d': '1.8' }, deltas: { '24h': '+0.1 days', '7d': '−0.2 days', '30d': '−0.3 days vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'success', '30d': 'success' }, spark: trend(14, 2.2, 1.8, 0.15, 2) },
      { id: 'unsub', label: 'Unsubscribe rate', unit: '%', values: { '24h': '1.0', '7d': '0.8', '30d': '0.9' }, deltas: { '24h': '+0.1 pts', '7d': '−0.1 pts', '30d': '+0.1 pts vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'success', '30d': 'neutral' }, spark: trend(14, 0.8, 0.9, 0.12, 3) },
      { id: 'failures', label: 'Delivery failures', unit: '%', values: { '24h': '0.5', '7d': '0.4', '30d': '0.4' }, deltas: { '24h': '+0.1 pts', '7d': 'No change', '30d': '−0.1 pts vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'neutral', '30d': 'success' }, spark: trend(14, 0.5, 0.4, 0.08, 4) },
      { id: 'p95', label: 'p95 send delay', unit: 'min', values: { '24h': '4.6', '7d': '4.3', '30d': '4.2' }, hint: 'Limit 10 min · 11 min at 08:00 JST', spark: trend(14, 4.4, 4.2, 0.5, 5) }
    ],
    funnelPrev: [1180, 871, 806, 98, 84],
    dropText: 'Biggest drop: 87% of leads in the lead management system have not reached priority 80 yet. That is expected; REC-01 looks at the ones who visited the consultation page.',
    pipeline: [
      { id: 'ingest', label: 'Sign-up ingest', icon: 'upload', status: 'healthy', p95: '0.8 s', errors: '0.0%', volume: '1,240 sign-ups', note: 'Newsletter, quote, consultation and seminar sign-ups, matched by email.', base: 0.8, unit: 's', seed: 11 },
      { id: 'optin', label: 'Opt-in gate', icon: 'shield', status: 'healthy', p95: '0.1 s', errors: '0.0%', volume: '310 blocked without opt-in', note: 'Every send checks OPT_IN first (REQ-02).', base: 0.1, unit: 's', seed: 12 },
      { id: 'router', label: 'Journey router', icon: 'git-branch', status: 'healthy', p95: '0.3 s', errors: '0.0%', volume: '930 routed into 4 journeys', note: 'Survey answers and age decide the journey (REQ-03).', base: 0.3, unit: 's', seed: 13 },
      { id: 'cadence', label: 'Cadence scheduler', icon: 'clock', status: 'healthy', p95: '1.2 min', errors: '0.0%', volume: '214 held for quiet hours', note: 'Holds email due 21:00–08:00 JST and keeps follow-ups to 3 (REQ-04).', base: 1.2, unit: 'min', seed: 14, spikeAt: 8, spike: 2.4 },
      { id: 'adobe', label: 'Adobe Campaign', icon: 'mail', status: 'watch', p95: '4.2 min', errors: '0.4%', volume: '3,410 emails', note: 'Delivery events arrive late after the 08:00 JST send spike (11 min at 08:00–08:15). See REC-02.', base: 4.1, unit: 'min', seed: 15, spikeAt: 8, spike: 11, recId: 'REC-02' },
      { id: 'salesforce', label: 'Salesforce handoff', icon: 'hand-off', status: 'healthy', p95: '2.6 min', errors: '0.0%', volume: '96 handoffs', note: 'Leads at priority 80+ or with a consultation request, with the 8-field summary (REQ-06).', base: 2.6, unit: 'min', seed: 16 },
      { id: 'queue', label: 'Advisor queue', icon: 'users', status: 'healthy', p95: '1.8 days', errors: '—', volume: '96 leads waiting or contacted', note: 'Salesforce sandbox queue. Median time to first advisor contact.', base: 1.8, unit: 'days', seed: 17 }
    ],
    p95: { unit: 'min', limit: 10, quarter: quarterHours(3.9, 0.45, 21, 32, [11.0, 7.6, 5.2]), spikeAt: 32, windowLabel: '08:00–08:15 JST spike', daily7: daily(7, 4.25, 0.5, 22), daily30: daily(30, 4.2, 0.6, 23), dailyNote: 'Daily p95. The 08:00 JST spike (about 11 min) repeats every morning.' },
    failures: { hourly: hourly(1, 2, 31, 8, 9), peakAt: 8, peakLabel: '08:00 JST', daily7: counts(7, 14, 6, 32), daily30: counts(30, 14, 7, 33) },
    uptime: { '24h': 100, '7d': 99.9, '30d': 99.9 },
    incidents: 0,
    guardrailStats: [
      { id: 'optin', label: 'Opt-in enforced', value: '100%', detail: 'Every one of {sends} emails checked OPT_IN first. {blocked} leads without opt-in got no email.', ok: true, scale: { sends: 3410, blocked: 310 } },
      { id: 'followups', label: 'Follow-up limit respected', value: '0', valueNote: '4th follow-ups', detail: 'No lead got a 4th follow-up. {capped} leads reached the limit of 3.', ok: true, scale: { capped: 128 } },
      { id: 'quiet', label: 'Quiet-hour holds', value: '{holds}', valueNote: 'held', detail: 'Emails due 21:00–08:00 JST were held and sent from 08:00 JST.', ok: true, scale: { holds: 214 }, valueScale: 'holds' }
    ],
    filters: {
      journeys: [
        { value: 'newsletter', label: 'Email newsletter subscriber', share: 0.46, mult: [1, 1, 1, 1.05, 1.05] },
        { value: 'brochure', label: 'Brochure requester', share: 0.22, mult: [1, 0.97, 0.99, 0.95, 0.95] },
        { value: 'olb', label: 'OLB applicant', share: 0.18, mult: [1, 1.02, 1, 0.9, 0.9] },
        { value: 'seminar', label: 'Seminar applicant', share: 0.14, mult: [1, 1.03, 1.02, 1.08, 1.1] }
      ],
      sources: [
        { value: 'quote', label: 'Newsletter / quote registration', share: 0.70, mult: [1, 1, 1, 0.9, 0.88] },
        { value: 'consult', label: 'Consultation requests', share: 0.20, mult: [1, 0.96, 0.98, 1.4, 1.5] },
        { value: 'seminar', label: 'Seminar inquiries', share: 0.10, mult: [1, 1.04, 1.02, 1.0, 1.0] }
      ],
      channels: [
        { value: 'email', label: 'Email · Adobe Campaign' },
        { value: 'line', label: 'LINE', tier: 'future' },
        { value: 'sms', label: 'SMS', tier: 'future' }
      ]
    },
    breakdowns: {
      journeyTitle: 'Handed to advisors, by journey',
      journeyStage: 4,
      sourceTitle: 'Captured, by source',
      sourceStage: 0
    },
    stuck: [
      { id: 'no-email', count: 12, label: '{n} leads waiting: consultation request without email', reason: 'Web-to-call requests have no email address, so no email from the lead management system can be sent. They stay on the advisor follow-up list (SC-02).', icon: 'phone' },
      { id: 'visitors', count: 41, label: '{n} leads at priority 70–79 visited the consultation page', reason: 'They wait until priority 80 before an advisor sees them.', icon: 'target', recId: 'REC-01' },
      { id: 'survey', count: 23, label: '{n} leads with missing survey answers', reason: 'Routed to the default subscriber journey, as agreed (SC-08).', icon: 'help' },
      { id: 'withdrawn', count: 9, label: '{n} leads paused: opt-in withdrawn mid-journey', reason: 'All email stopped, as designed (REQ-02). Nothing to do.', icon: 'pause' }
    ],
    suggestions: [
      {
        id: 'REC-01', kind: 'business', view: 'campaigns', signal: 'journey', sources: ['database', 'sales'],
        title: 'Hand off consultation-page visitors at a score of 70',
        summary: 'Leads who visit the consultation page often ask for a consultation on their own before they reach priority 80. Handing them to an advisor at 70 reaches them sooner. The threshold stays at 80 for everyone else.',
        evidence: 'In 30 days, 41 leads scored 70–79 and visited the consultation page; 22% later asked for a consultation themselves, versus 6% of others.',
        sample: '41 leads in 30 days of sample traffic', validation: 'Small sample · validate in pilot',
        reqs: ['REQ-06'], reqTitle: 'Hand off ready leads to advisors', flow: 'handoff',
        effect: '+6 advisor handoffs a month (estimate)', impact: '+6 handoffs a month',
        approverRoles: ['businessOwner'], compliance: false,
        complianceNote: 'Compliance is not needed: consent and contact rules do not change.',
        technical: [
          'Priority rules and Salesforce handoff: add the condition "visited the consultation page and priority score 70 or more" to the handoff rule. Everyone else still needs 80.',
          'Events used for the score stay the same: email opens, clicks and consultation-page visits. The score stays rule-based and every change lists its events.',
          'No change to consent (REQ-02) or the follow-up limit (REQ-04).',
          'New scenarios SC-25 to SC-27 are added; all 24 existing scenarios run again.'
        ]
      },
      {
        id: 'REC-02', kind: 'technical', view: 'health', signal: 'performance', sources: ['metrics', 'campaign'],
        title: 'Spread morning emails over 30 minutes after quiet hours end',
        summary: 'Emails held overnight all go out at 08:00 JST when quiet hours end. Adobe Campaign then reports delivery events late. Sending them in batches from 08:00 to 08:30 JST keeps the delay low.',
        evidence: 'A send spike at 08:00 JST delays Adobe Campaign delivery events: p95 send delay is 11 min at 08:00–08:15, against 4.2 min for the rest of the day.',
        sample: '30 mornings of sample traffic', validation: 'Observed pattern · validate after change',
        reqs: ['REQ-04'], reqTitle: 'Respect quiet hours and follow-up limits', flow: 'nurture',
        effect: 'p95 send delay at 08:00 JST under 5 min (estimate)', impact: 'Morning delay 11 → under 5 min',
        approverRoles: ['opsOwner'], compliance: false,
        complianceNote: 'Compliance is not needed: quiet hours stay 21:00–08:00 JST.',
        technical: [
          'Cadence scheduler: release held emails in 6 batches of 5 minutes between 08:00 and 08:30 JST instead of one batch at 08:00.',
          'Quiet hours, follow-up limits and the opt-in check do not change.',
          'Adobe Campaign send rate stays under the test workspace limit.'
        ]
      }
    ]
  });

  /* ---------------------------------------------------------------- Japan: Consultation Fast-Track (seeded, in use) */
  AIAE.defineContent('jp-consult', 'monitor', {
    healthBody: 'Current sample evidence shows confirmation emails queued overnight all send at 08:00 JST.',
    watch: { label: 'See the morning send spike', view: 'health' },
    guardrails: [
      { id: 'consent', label: 'Consent check on', icon: 'shield-check' },
      { id: 'review', label: 'Incomplete requests reviewed first', icon: 'user-check' },
      { id: 'quiet', label: 'Quiet hours 21:00–08:00 JST', icon: 'clock' }
    ],
    kpis: [
      { id: 'consent', label: 'Consent confirmed', unit: '%', values: { '24h': '94', '7d': '95', '30d': '95' }, deltas: { '24h': '−1 pt vs previous day', '7d': 'No change', '30d': '+1 pt vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'neutral', '30d': 'success' }, spark: trend(14, 94, 95, 0.8, 41) },
      { id: 'time', label: 'Median time to advisor', unit: 'min', values: { '24h': '44', '7d': '41', '30d': '42' }, deltas: { '24h': '+2 min', '7d': '−3 min', '30d': '−6 min vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'success', '30d': 'success' }, spark: trend(14, 48, 42, 3, 42) },
      { id: 'incomplete', label: 'Incomplete requests', unit: '%', values: { '24h': '17', '7d': '16', '30d': '16' }, hint: 'Checked by a person first', spark: trend(14, 17, 16, 1, 43) },
      { id: 'failures', label: 'Delivery failures', unit: '%', values: { '24h': '0.3', '7d': '0.3', '30d': '0.3' }, deltas: { '24h': 'No change', '7d': 'No change', '30d': '−0.1 pts vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'neutral', '30d': 'success' }, spark: trend(14, 0.4, 0.3, 0.06, 44) },
      { id: 'p95', label: 'p95 send delay', unit: 'min', values: { '24h': '3.4', '7d': '3.2', '30d': '3.1' }, hint: 'Limit 10 min · 10.6 min at 08:00 JST', spark: trend(14, 3.3, 3.1, 0.4, 45) }
    ],
    funnelPrev: [402, 377, 330, 318, 309],
    dropText: 'Biggest drop: 12% of requests are incomplete and go to the review route first, as designed.',
    pipeline: [
      { id: 'intake', label: 'Request intake', icon: 'upload', status: 'healthy', p95: '0.6 s', errors: '0.0%', volume: '420 requests', note: 'Consultation and web-to-call requests.', base: 0.6, unit: 's', seed: 51 },
      { id: 'consent', label: 'Consent check', icon: 'shield', status: 'healthy', p95: '0.1 s', errors: '0.0%', volume: '398 confirmed', note: 'Email confirmations go only to people who agreed.', base: 0.1, unit: 's', seed: 52 },
      { id: 'complete', label: 'Completeness check', icon: 'list-check', status: 'healthy', p95: '0.4 s', errors: '0.0%', volume: '57 sent to review', note: 'Requests without a phone number or a preferred time go to a person first.', base: 0.4, unit: 's', seed: 53 },
      { id: 'assign', label: 'Priority + assignment', icon: 'target', status: 'healthy', p95: '1.1 min', errors: '0.0%', volume: '340 assigned', note: 'Rule-based priority and advisor assignment.', base: 1.1, unit: 'min', seed: 54 },
      { id: 'adobe', label: 'Adobe Campaign', icon: 'mail', status: 'watch', p95: '3.1 min', errors: '0.3%', volume: '640 confirmation emails', note: 'Confirmations queued overnight all send at 08:00 JST (10.6 min at 08:00–08:15). See REC-01.', base: 3.0, unit: 'min', seed: 55, spikeAt: 8, spike: 10.6, recId: 'REC-01' },
      { id: 'salesforce', label: 'Salesforce handoff', icon: 'hand-off', status: 'healthy', p95: '1.9 min', errors: '0.0%', volume: '332 handoffs', note: 'Handoff summary with request ID, phone, preferred time and memo.', base: 1.9, unit: 'min', seed: 56 },
      { id: 'queue', label: 'Advisor queue', icon: 'users', status: 'healthy', p95: '42 min', errors: '—', volume: '332 leads', note: 'Salesforce sandbox queue. Median time to first advisor contact.', base: 42, unit: 'min', seed: 57 }
    ],
    p95: { unit: 'min', limit: 10, quarter: quarterHours(2.9, 0.35, 61, 32, [10.6, 6.9, 4.4]), spikeAt: 32, windowLabel: '08:00–08:15 JST spike', daily7: daily(7, 3.2, 0.4, 62), daily30: daily(30, 3.1, 0.5, 63), dailyNote: 'Daily p95. The 08:00 JST spike (about 10.6 min) repeats every morning.' },
    failures: { hourly: hourly(0.6, 1.4, 71, 8, 6), peakAt: 8, peakLabel: '08:00 JST', daily7: counts(7, 3, 3, 72), daily30: counts(30, 3, 3, 73) },
    uptime: { '24h': 100, '7d': 100, '30d': 99.9 },
    incidents: 0,
    guardrailStats: [
      { id: 'consent', label: 'Consent checked', value: '100%', detail: 'Every one of {sends} confirmation emails checked consent first.', ok: true, scale: { sends: 640 } },
      { id: 'review', label: 'Review route', value: '{reviewed}', valueNote: 'reviewed', detail: 'Incomplete requests were checked by a person before any handoff.', ok: true, scale: { reviewed: 57 }, valueScale: 'reviewed' },
      { id: 'quiet', label: 'Quiet-hour holds', value: '{holds}', valueNote: 'held', detail: 'Confirmations due 21:00–08:00 JST were held and sent from 08:00 JST.', ok: true, scale: { holds: 64 }, valueScale: 'holds' }
    ],
    filters: {
      journeys: [
        { value: 'f2f', label: 'Face-to-face consultation', share: 0.58, mult: [1, 1, 0.98, 1, 1] },
        { value: 'web2call', label: 'Web-to-call', share: 0.42, mult: [1, 0.98, 0.9, 0.99, 0.99] }
      ],
      sources: [
        { value: 'consult', label: 'Consultation request form', share: 0.62, mult: [1, 1, 1, 1, 1] },
        { value: 'web2call', label: 'Web-to-call request', share: 0.38, mult: [1, 0.98, 0.9, 1, 1] }
      ],
      channels: [
        { value: 'email', label: 'Email · Adobe Campaign' },
        { value: 'line', label: 'LINE', tier: 'future' },
        { value: 'sms', label: 'SMS', tier: 'future' }
      ]
    },
    breakdowns: { journeyTitle: 'Handed to advisors, by journey', journeyStage: 4, sourceTitle: 'Requests, by source', sourceStage: 0 },
    stuck: [
      { id: 'no-phone', count: 18, label: '{n} requests without a phone number', reason: 'Sent to the review route; an advisor checks them before any handoff.', icon: 'phone' },
      { id: 'overnight', count: 7, label: '{n} requests from last night waiting for the morning queue', reason: 'Advisor hours start at 09:00 JST. Confirmations already went out.', icon: 'clock' }
    ],
    suggestions: [
      {
        id: 'REC-01', kind: 'technical', view: 'health', signal: 'performance', sources: ['metrics', 'campaign'],
        title: 'Spread morning confirmation emails over 30 minutes',
        summary: 'Confirmations queued overnight all send at 08:00 JST when quiet hours end, so Adobe Campaign reports delivery late. Sending them in batches from 08:00 to 08:30 JST keeps the delay low.',
        evidence: 'p95 send delay is 10.6 min at 08:00–08:15 JST, against 3.1 min for the rest of the day.',
        sample: '30 mornings of sample traffic', validation: 'Observed pattern · validate after change',
        reqs: ['REQ-04'], reqTitle: 'Respect quiet hours and follow-up limits', flow: 'handoff',
        effect: 'p95 send delay at 08:00 JST under 5 min (estimate)', impact: 'Morning delay 10.6 → under 5 min',
        approverRoles: ['opsOwner'], compliance: false,
        complianceNote: 'Compliance is not needed: quiet hours stay 21:00–08:00 JST.',
        technical: [
          'Release queued confirmations in 6 batches of 5 minutes between 08:00 and 08:30 JST.',
          'Quiet hours and the consent check do not change.'
        ]
      }
    ]
  });

  /* ---------------------------------------------------------------- India base (in-common) */
  AIAE.defineContent('in-common', 'monitor', {
    trafficNote: 'Pilot: only leads with valid consent for a channel are contacted.',
    healthTitle: 'Running normally',
    healthBody: 'No breach appears in the latest configured sample evidence.',
    watch: null,
    guardrails: [
      { id: 'consent', label: 'Consent per channel checked', icon: 'shield-check' },
      { id: 'dnc', label: 'Do-not-contact checked', icon: 'shield' },
      { id: 'followups', label: 'Max 3 follow-ups', icon: 'mail' },
      { id: 'window', label: 'Contact window 09:00–21:00 IST (proposed)', icon: 'clock' }
    ],
    heroLabel: 'leads handed to sales',
    kpis: [
      { id: 'consent', label: 'Consent rate', unit: '%', values: { '24h': '74', '7d': '75', '30d': '75' }, deltas: { '24h': 'No change', '7d': '+1 pt', '30d': '+2 pts vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'success', '30d': 'success' }, spark: trend(14, 72, 75, 1, 81) },
      { id: 'time', label: 'Median time to sales', unit: 'days', values: { '24h': '1.5', '7d': '1.4', '30d': '1.4' }, deltas: { '24h': '+0.1 days', '7d': '−0.1 days', '30d': '−0.2 days vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'success', '30d': 'success' }, spark: trend(14, 1.6, 1.4, 0.12, 82) },
      { id: 'optout', label: 'Opt-out rate', unit: '%', values: { '24h': '1.2', '7d': '1.1', '30d': '1.1' }, deltas: { '24h': '+0.1 pts', '7d': 'No change', '30d': 'No change' }, tones: { '24h': 'neutral', '7d': 'neutral', '30d': 'neutral' }, spark: trend(14, 1.1, 1.1, 0.1, 83) },
      { id: 'failures', label: 'Delivery failures', unit: '%', values: { '24h': '0.5', '7d': '0.5', '30d': '0.5' }, deltas: { '24h': 'No change', '7d': 'No change', '30d': '−0.1 pts vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'neutral', '30d': 'success' }, spark: trend(14, 0.6, 0.5, 0.08, 84) },
      { id: 'p95', label: 'p95 send delay', unit: 'min', values: { '24h': '4.8', '7d': '4.6', '30d': '4.6' }, hint: 'Limit 10 min · 7.9 min at 09:00 IST', spark: trend(14, 4.8, 4.6, 0.4, 85) }
    ],
    funnelPrev: null,
    dropText: '',
    pipeline: [
      { id: 'capture', label: 'Lead capture', icon: 'upload', status: 'healthy', p95: '0.7 s', errors: '0.0%', volume: 'Web and campaign leads', note: 'Leads from website and campaign forms.', base: 0.7, unit: 's', seed: 91 },
      { id: 'dedupe', label: 'Duplicate check', icon: 'users', status: 'healthy', p95: '0.3 s', errors: '0.0%', volume: 'Matched by phone or email', note: 'One person is stored once (phone_e164 or email).', base: 0.3, unit: 's', seed: 92 },
      { id: 'consent', label: 'Consent + do-not-contact', icon: 'shield', status: 'healthy', p95: '0.2 s', errors: '0.0%', volume: 'Checked before every message', note: 'Consent per channel and the do-not-contact list.', base: 0.2, unit: 's', seed: 93 },
      { id: 'segment', label: 'Segment', icon: 'git-branch', status: 'healthy', p95: '0.4 s', errors: '0.0%', volume: 'Journeys and language', note: 'Journey and preferred language (English or Hindi).', base: 0.4, unit: 's', seed: 94 },
      { id: 'scheduler', label: 'Message scheduler', icon: 'clock', status: 'healthy', p95: '1.4 min', errors: '0.0%', volume: 'Held outside 09:00–21:00 IST', note: 'Keeps messages inside the contact window and to 3 follow-ups.', base: 1.4, unit: 'min', seed: 95, spikeAt: 9, spike: 2.6 },
      { id: 'channels', label: 'Channel providers', icon: 'send', status: 'healthy', p95: '4.6 min', errors: '0.5%', volume: 'Email, SMS and WhatsApp', note: 'Adobe Campaign, the SMS provider and WhatsApp template messages.', base: 4.4, unit: 'min', seed: 96, spikeAt: 9, spike: 7.9 },
      { id: 'sales', label: 'Sales handoff', icon: 'hand-off', status: 'healthy', p95: '2.2 min', errors: '0.0%', volume: 'At priority 80', note: 'Handoff to the sales destination with consent per channel.', base: 2.2, unit: 'min', seed: 97 }
    ],
    p95: { unit: 'min', limit: 10, quarter: quarterHours(4.3, 0.4, 101, 36, [7.9, 6.1, 5.0]), spikeAt: 36, windowLabel: '09:00–09:15 IST window opens', daily7: daily(7, 4.6, 0.4, 102), daily30: daily(30, 4.6, 0.5, 103), dailyNote: 'Daily p95. Sends rise briefly when the contact window opens at 09:00 IST.' },
    failures: { hourly: hourly(1, 2, 111, 9, 5), peakAt: 9, peakLabel: '09:00 IST', daily7: counts(7, 12, 5, 112), daily30: counts(30, 12, 6, 113) },
    uptime: { '24h': 100, '7d': 99.9, '30d': 99.9 },
    incidents: 0,
    guardrailStats: [
      { id: 'consent', label: 'Consent per channel', value: '100%', detail: 'Every one of {sends} messages checked consent for its channel first.', ok: true, scale: { sends: 4200 } },
      { id: 'dnc', label: 'Do-not-contact respected', value: '0', valueNote: 'breaches', detail: '{dnc} leads on the do-not-contact list got nothing.', ok: true, scale: { dnc: 96 } },
      { id: 'window', label: 'Contact-window holds', value: '{holds}', valueNote: 'held', detail: 'Messages due outside 09:00–21:00 IST were held until 09:00 IST.', ok: true, scale: { holds: 380 }, valueScale: 'holds' }
    ],
    filters: {
      journeys: [
        { value: 'yp', label: 'Young professional', share: 0.55, mult: [1, 1, 1, 1, 1] },
        { value: 'life', label: 'Life event', share: 0.45, mult: [1, 1.02, 1, 1.1, 1.1] }
      ],
      sources: [
        { value: 'web', label: 'Website / campaign forms', share: 1, mult: [1, 1, 1, 1, 1] }
      ],
      channels: [
        { value: 'email', label: 'Email · Adobe Campaign' },
        { value: 'sms', label: 'SMS' },
        { value: 'whatsapp', label: 'WhatsApp (template messages)' }
      ]
    },
    breakdowns: { journeyTitle: 'Handed to sales, by journey', journeyStage: 4, sourceTitle: 'Captured, by source', sourceStage: 0 },
    stuck: [
      { id: 'dnc', count: 96, label: '{n} leads on the do-not-contact list', reason: 'They get no messages, as designed.', icon: 'shield' },
      { id: 'survey', count: 64, label: '{n} leads have not finished the survey', reason: 'They get one survey reminder within the 3-follow-up limit.', icon: 'help' }
    ],
    suggestions: [
      {
        id: 'REC-01', kind: 'business', view: 'campaigns', signal: 'journey', sources: ['database', 'campaign'],
        title: 'Send the survey reminder after 2 days instead of 3',
        summary: 'Leads who have not finished the survey reply more often to an earlier reminder. Moving it from day 3 to day 2 keeps the 3-follow-up limit.',
        evidence: 'In 30 days, leads reminded on day 2 finished the survey 31% of the time, versus 24% on day 3.',
        sample: '180 leads in 30 days', validation: 'Pilot sample · more evidence required',
        reqs: ['REQ-04'], reqTitle: 'Contact window and at most 3 follow-ups', flow: 'nurture',
        effect: '+12 finished surveys a month (estimate)', impact: '+12 surveys a month',
        approverRoles: ['businessOwner'], compliance: false,
        complianceNote: 'Compliance is not needed: consent and contact rules do not change.',
        technical: ['Message scheduler: move the survey reminder from day 3 to day 2. The follow-up limit and the contact window stay the same.']
      }
    ]
  });

  /* ---------------------------------------------------------------- India: Senior & Dormant Revival (seeded, pilot) */
  AIAE.defineContent('in-senior-dormant', 'monitor', {
    healthBody: 'No breach appears in the latest configured sample evidence; one message-language suggestion needs review.',
    watch: null,
    heroLabel: 'leads handed to sales',
    kpis: [
      { id: 'recheck', label: 'Consent recheck pass rate', unit: '%', values: { '24h': '66', '7d': '65', '30d': '65' }, deltas: { '24h': '+1 pt vs previous day', '7d': 'No change', '30d': '+1 pt vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'neutral', '30d': 'success' }, spark: trend(14, 64, 65, 1, 121) },
      { id: 'reply', label: 'Reply rate', unit: '%', values: { '24h': '10.9', '7d': '11.4', '30d': '11.5' }, deltas: { '24h': '−0.6 pts', '7d': '+0.4 pts', '30d': '+1.4 pts vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'success', '30d': 'success' }, spark: trend(14, 10.1, 11.5, 0.6, 122) },
      { id: 'optout', label: 'Opt-out rate', unit: '%', values: { '24h': '1.5', '7d': '1.4', '30d': '1.4' }, deltas: { '24h': '+0.1 pts', '7d': 'No change', '30d': '−0.2 pts vs previous 30 days' }, tones: { '24h': 'neutral', '7d': 'neutral', '30d': 'success' }, spark: trend(14, 1.6, 1.4, 0.1, 123) },
      { id: 'failures', label: 'Delivery failures', unit: '%', values: { '24h': '0.6', '7d': '0.6', '30d': '0.6' }, deltas: { '24h': 'No change', '7d': 'No change', '30d': 'No change' }, tones: { '24h': 'neutral', '7d': 'neutral', '30d': 'neutral' }, spark: trend(14, 0.6, 0.6, 0.1, 124) },
      { id: 'p95', label: 'p95 send delay', unit: 'min', values: { '24h': '5.2', '7d': '5.0', '30d': '5.0' }, hint: 'Limit 10 min · 8.2 min at 09:00 IST', spark: trend(14, 5.1, 5.0, 0.4, 125) }
    ],
    funnelPrev: [3310, 2120, 1960, 198, 61],
    dropText: 'Biggest drop: 88% of messaged leads have not replied yet. REC-IN-01 looks at seniors who prefer Hindi.',
    pipeline: [
      { id: 'select', label: 'Lead selection', icon: 'filter', status: 'healthy', p95: '0.9 s', errors: '0.0%', volume: '3,400 selected', note: 'Dormant leads (180+ days) and senior customers.', base: 0.9, unit: 's', seed: 131 },
      { id: 'recheck', label: 'Consent + DND recheck', icon: 'shield', status: 'healthy', p95: '0.3 s', errors: '0.0%', volume: '2,210 passed', note: 'Consent per channel and the do-not-contact list are checked again before every revival message.', base: 0.3, unit: 's', seed: 132 },
      { id: 'segment', label: 'Language + segment', icon: 'language', status: 'healthy', p95: '0.4 s', errors: '0.0%', volume: '640 prefer Hindi', note: 'Revival messages go out in English today. See REC-IN-01.', base: 0.4, unit: 's', seed: 133, recId: 'REC-IN-01' },
      { id: 'scheduler', label: 'Message scheduler', icon: 'clock', status: 'healthy', p95: '1.6 min', errors: '0.0%', volume: 'Longer gaps for seniors', note: 'Contact window 09:00–21:00 IST (proposed), at most 3 follow-ups.', base: 1.6, unit: 'min', seed: 134, spikeAt: 9, spike: 2.9 },
      { id: 'channels', label: 'Channel providers', icon: 'send', status: 'healthy', p95: '5.0 min', errors: '0.6%', volume: '2,050 messaged', note: 'Email (Adobe Campaign), SMS and WhatsApp template messages.', base: 4.8, unit: 'min', seed: 135, spikeAt: 9, spike: 8.2 },
      { id: 'replies', label: 'Replies + opt-outs', icon: 'message', status: 'healthy', p95: '0.5 s', errors: '0.0%', volume: '236 replied', note: 'Sample reply and unsubscribe timings; production targets require confirmation.', base: 0.5, unit: 's', seed: 136 },
      { id: 'sales', label: 'Sales handoff', icon: 'hand-off', status: 'healthy', p95: '2.4 min', errors: '0.0%', volume: '74 handed to sales', note: 'Handoff with preferred language and consent per channel.', base: 2.4, unit: 'min', seed: 137 }
    ],
    p95: { unit: 'min', limit: 10, quarter: quarterHours(4.6, 0.45, 141, 36, [8.2, 6.4, 5.3]), spikeAt: 36, windowLabel: '09:00–09:15 IST window opens', daily7: daily(7, 5.0, 0.5, 142), daily30: daily(30, 5.0, 0.6, 143), dailyNote: 'Daily p95. Sends rise briefly when the contact window opens at 09:00 IST.' },
    failures: { hourly: hourly(1.2, 2, 151, 9, 7), peakAt: 9, peakLabel: '09:00 IST', daily7: counts(7, 16, 6, 152), daily30: counts(30, 16, 7, 153) },
    guardrailStats: [
      { id: 'consent', label: 'Consent rechecked', value: '100%', detail: 'Every one of {sends} revival messages rechecked consent for its channel first.', ok: true, scale: { sends: 5240 } },
      { id: 'dnc', label: 'Do-not-contact respected', value: '0', valueNote: 'breaches', detail: '{dnc} leads on the do-not-contact list got nothing.', ok: true, scale: { dnc: 312 } },
      { id: 'window', label: 'Contact-window holds', value: '{holds}', valueNote: 'held', detail: 'Messages due outside 09:00–21:00 IST were held until 09:00 IST.', ok: true, scale: { holds: 455 }, valueScale: 'holds' }
    ],
    filters: {
      journeys: [
        { value: 'senior', label: 'Senior customer', share: 0.38, mult: [1, 1.05, 1, 1.2, 1.25] },
        { value: 'dormant', label: 'Dormant revival', share: 0.62, mult: [1, 0.97, 1, 0.88, 0.85] }
      ],
      sources: [
        { value: 'web', label: 'Website / campaign forms', share: 0.45, mult: [1, 1.04, 1, 1.05, 1.05] },
        { value: 'history', label: 'Earlier campaign leads', share: 0.55, mult: [1, 0.97, 1, 0.96, 0.96] }
      ],
      channels: [
        { value: 'email', label: 'Email · Adobe Campaign' },
        { value: 'sms', label: 'SMS' },
        { value: 'whatsapp', label: 'WhatsApp (template messages)' }
      ]
    },
    breakdowns: { journeyTitle: 'Handed to sales, by journey', journeyStage: 4, sourceTitle: 'Selected, by source', sourceStage: 0 },
    stuck: [
      { id: 'hindi', count: 640, label: '{n} seniors who prefer Hindi get English revival messages', reason: 'Version 1 sends revival messages in English only.', icon: 'language', recId: 'REC-IN-01' },
      { id: 'dnc', count: 312, label: '{n} leads on the do-not-contact list', reason: 'They get no messages, as designed.', icon: 'shield' },
      { id: 'template', count: 38, label: '{n} WhatsApp messages waiting for an approved template', reason: 'WhatsApp sends approved template messages only; email went out instead.', icon: 'chat-phone' }
    ],
    suggestions: [
      {
        id: 'REC-IN-01', kind: 'business', view: 'campaigns', signal: 'journey', sources: ['database', 'campaign'],
        title: 'Send revival messages in Hindi to Hindi-preferring seniors',
        summary: 'Seniors who chose Hindi reply far less often to English revival messages. Sending the approved Hindi templates to them should bring replies close to the English-speaking group.',
        evidence: 'In 30 days, 640 seniors who chose Hindi replied to 4.1% of English revival messages, versus 9.8% for seniors who chose English.',
        sample: '640 leads in 30 days', validation: 'Pilot sample · outcome not yet validated',
        reqs: ['REQ-06'], reqTitle: 'Messages in the lead’s preferred language (English or Hindi)', flow: 'segment',
        effect: '+40 replies a month (estimate)', impact: '+40 replies a month',
        approverRoles: ['businessOwner', 'compliance'], compliance: true,
        complianceNote: 'Compliance is added automatically because the outreach wording changes.',
        technical: [
          'Language + segment: choose the Hindi revival template when the preferred language is Hindi; otherwise English.',
          'Templates: use only Hindi templates approved by Compliance; WhatsApp stays template messages only.',
          'Consent per channel and the do-not-contact recheck do not change.'
        ]
      }
    ]
  });

  /* ---------------------------------------------------------------- helpers (pure) */
  var RANGE = { '24h': { factor: 1 / 30, label: 'last 24 hours', prevLabel: 'previous day' }, '7d': { factor: 7 / 30, label: 'last 7 days', prevLabel: 'previous 7 days' }, '30d': { factor: 1, label: 'last 30 days', prevLabel: 'previous 30 days' } };
  function rangeKey(r) { return RANGE[r] ? r : '30d'; }
  function scale(n, r) { return Math.max(0, Math.round(n * RANGE[rangeKey(r)].factor)); }
  function fmtN(n) { try { return Number(n).toLocaleString('en-US'); } catch (e) { return String(n); } }
  /* Sample lead counts for a system that records none (for example one created through the New system flow), so the
     campaign view still has something to chart. The monitoring pages label all of this as sample evidence. */
  var SAMPLE_FUNNEL = {
    IN: [{ id: 'captured', label: 'Captured', count: 2480 }, { id: 'consented', label: 'Consented', count: 1870 }, { id: 'workflow', label: 'In a workflow', count: 1720 }, { id: 'priority', label: 'Priority 80+', count: 214 }, { id: 'handedOff', label: 'Handed to sales', count: 188 }],
    JP: [{ id: 'captured', label: 'Captured', count: 1240 }, { id: 'optedIn', label: 'Opted in', count: 930 }, { id: 'nurture', label: 'In the lead management system', count: 860 }, { id: 'priority', label: 'Priority score 80+', count: 112 }, { id: 'handedOff', label: 'Handed to advisors', count: 96 }]
  };
  function baseFunnel(sys) {
    var f = (sys && sys.metrics && sys.metrics.funnel) || [];
    if (!f.length && sys && sys.status === 'in-use') f = SAMPLE_FUNNEL[sys.market] || SAMPLE_FUNNEL.IN;
    return f.map(function (s) { return { id: s.id, label: s.label, count: s.count }; });
  }
  function pick(list, value) { return (list || []).filter(function (x) { return x.value === value; })[0] || null; }
  /* Funnel for a range and filters: [{id, label, value, prev}] — counts stay monotonic. */
  function funnel(sys, c, range, filters) {
    filters = filters || {};
    var base = baseFunnel(sys);
    var prev = c.funnelPrev || null;
    var fl = c.filters || {};
    var j = pick(fl.journeys, filters.journey), s = pick(fl.sources, filters.source), ch = pick(fl.channels, filters.channel);
    var out = [];
    base.forEach(function (st, i) {
      var m = 1, share = 1;
      if (j) { share *= j.share; m *= (j.mult && j.mult[i]) || 1; }
      if (s) { share *= s.share; m *= (s.mult && s.mult[i]) || 1; }
      if (ch) {
        share *= ch.share || (ch.value === 'email' ? 0.68 : (ch.value === 'sms' ? 0.22 : (ch.value === 'whatsapp' ? 0.1 : 1)));
        m *= (ch.mult && ch.mult[i]) || (ch.value === 'sms' ? 0.82 : (ch.value === 'whatsapp' ? 0.65 : 1));
      }
      var v = scale(st.count * share * m, range);
      var p = prev && prev[i] !== undefined ? scale(prev[i] * share * m, range) : null;
      if (i > 0) { v = Math.min(v, out[i - 1].value); if (p !== null && out[i - 1].prev !== null) p = Math.min(p, out[i - 1].prev); }
      out.push({ id: st.id, label: st.label, value: v, prev: p });
    });
    return out;
  }
  function fillScale(text, sc, range) {
    var out = String(text || '');
    Object.keys(sc || {}).forEach(function (k) { out = out.split('{' + k + '}').join(fmtN(scale(sc[k], range))); });
    return out;
  }
  /* What kind of thing AIAE noticed. Every suggestion comes from read-only monitoring and outcome views; AIAE never changes them. */
  var SIGNALS = {
    journey: { label: 'Journey issue', icon: 'route', hint: 'Leads are not moving through the journey the way the requirements expect.' },
    drift: { label: 'Drift from the approved rules', icon: 'activity', hint: 'The running system is moving away from what was approved.' },
    performance: { label: 'Performance opportunity', icon: 'trend-up', hint: 'The system works, and it could work faster or more reliably.' }
  };
  function signalOf(r) { return SIGNALS[r && r.signal] || SIGNALS.journey; }
  /* The read-only evidence sources behind one suggestion, with their connection state. */
  function evidenceSources(sys, r) {
    var ids = (r && r.sources) || [];
    return connectionRows(sys).filter(function (x) { return ids.indexOf(x.id) !== -1; });
  }
  function suggestion(c, id) { return (c.suggestions || []).filter(function (s) { return s.id === id; })[0] || null; }
  function recState(sys, id) {
    var list = (sys.monitor && sys.monitor.suggestions) || [];
    return list.filter(function (s) { return s.id === id; })[0] || { id: id, status: 'pending' };
  }
  function pendingCount(sys, c) {
    return (c.suggestions || []).filter(function (s) { var st = recState(sys, s.id).status; return st === 'pending' || st === 'sent'; }).length;
  }
  function connectionCatalog(sys) {
    var india = sys && sys.market === 'IN';
    return [
      {
        id: 'database', name: 'Application database', icon: 'database', provider: 'Approved application data store', required: true,
        data: 'Lead status, consent, journey events, follow-up times and handoff state.',
        analysis: 'Lead progress, consent checks, follow-up timing and handoff completion.',
        impact: 'Lead progress, consent, follow-up and handoff analysis are unavailable.', owner: 'Data Owner'
      },
      {
        id: 'logs', name: 'Application logs', icon: 'file-text', provider: 'Azure Monitor / Log Analytics', required: true,
        data: 'Errors, failed calls, retries, duplicate events, delays and workflow failures.',
        analysis: 'Failure grouping, recurring errors and reproducible technical findings.',
        impact: 'Errors, failures, retries and duplicate-event analysis are unavailable.', owner: 'Operations Owner'
      },
      {
        id: 'metrics', name: 'Metrics and traces', icon: 'activity', provider: 'Application Insights / Azure Monitor', required: true,
        data: 'Response time, throughput, dependency timing, resource use and approved traces.',
        analysis: 'Latency, throughput, capacity and dependency bottleneck analysis.',
        impact: 'Response-time, throughput, resource and trace analysis are unavailable.', owner: 'Operations Owner'
      },
      {
        id: 'campaign', name: 'Campaign delivery events', icon: 'send', provider: india ? 'Adobe Campaign and approved SMS / WhatsApp providers' : 'Adobe Campaign', required: true,
        data: 'Sends, delivery, bounce, failure, unsubscribe and provider timestamps.',
        analysis: 'Delivery performance, channel failures and contact-rule evidence.',
        impact: 'Delivery, bounce, unsubscribe and channel-failure analysis are unavailable.', owner: 'Campaign Owner'
      },
      {
        id: 'sales', name: 'Sales handoff outcomes', icon: 'hand-off', provider: 'Salesforce', required: true,
        data: 'Handoff created, assignment, first contact time and permitted outcome fields.',
        analysis: 'Handoff completion, time to first contact and agreed outcome measures.',
        impact: 'Sales handoff completion and outcome analysis are unavailable.', owner: 'Business Owner'
      },
      {
        id: 'agent', name: 'AIAE run results', icon: 'bot', provider: 'AIAE audit evidence', required: true, builtIn: true,
        data: 'Agent decisions, tool results, failures, approvals and recurring behaviour patterns.',
        analysis: 'Agent reliability, tool failures and recurring behaviour analysis.',
        impact: 'Agent decision and tool-failure analysis are unavailable.', owner: 'AIAE Platform Owner'
      }
    ];
  }
  function initialConnections(sys, t) {
    var out = {};
    connectionCatalog(sys).forEach(function (x) {
      out[x.id] = { status: x.builtIn ? 'available' : 'connected', checkedAt: t || Date.now(), mode: x.builtIn ? 'built-in' : 'demo' };
    });
    return out;
  }
  function connectionRows(sys) {
    var states = (sys && sys.monitor && sys.monitor.connections) || {};
    return connectionCatalog(sys).map(function (item) {
      return Object.assign({}, item, states[item.id] || { status: 'not-connected', checkedAt: null, mode: item.builtIn ? 'built-in' : null });
    });
  }
  function connectionState(sys) {
    var rows = connectionRows(sys);
    if (!rows.length) return { key: 'not-configured', label: 'Not configured', tone: 'neutral', icon: 'settings', detail: 'Add monitoring connections before AIAE analyses this system.', missing: [] };
    var missing = rows.filter(function (x) { return x.required && ['connected', 'available'].indexOf(x.status) === -1; });
    if (missing.length) {
      return {
        key: 'partial', label: 'Partial evidence', tone: 'warning', icon: 'alert-circle', missing: missing,
        detail: missing.map(function (x) { return x.name + ': ' + x.impact; }).join(' ')
      };
    }
    return { key: 'ready', label: 'Ready to analyse', tone: 'success', icon: 'check-circle', detail: 'All required evidence sources are available.', missing: [] };
  }
  AIAE.monitoring = {
    RANGE: RANGE, rangeKey: rangeKey, scale: scale, fmtN: fmtN, funnel: funnel, fillScale: fillScale,
    suggestion: suggestion, recState: recState, pendingCount: pendingCount, noise: noise,
    connectionCatalog: connectionCatalog, initialConnections: initialConnections, connectionRows: connectionRows, connectionState: connectionState,
    SIGNALS: SIGNALS, signalOf: signalOf, evidenceSources: evidenceSources
  };

  /* ---------------------------------------------------------------- stage init */
  AIAE.defineStageInit('monitor', function (sys, content) {
    var c = content || {};
    return {
      suggestions: (c.suggestions || []).map(function (s) { return { id: s.id, status: 'pending', decidedAt: null, decidedBy: null, reason: '', changeId: null }; }),
      health: { status: 'healthy' },
      banner: null,
      startedAt: null,
      acceptingRec: null,
      startingRec: null,
      lastRefreshAt: Date.now(),
      connections: initialConnections(sys, Date.now())
    };
  });
})();
