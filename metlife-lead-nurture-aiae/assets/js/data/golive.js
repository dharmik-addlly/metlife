/* AIAE Lead Nurturing — data/golive.js. Owner: package B7.
 * Hand over (Japan POC) / Go live (India pilot): readiness items, hand-over package, comparison with the deployed Japan POC,
 * connections (credentials stay in the vault), compliance check, window and notification list, release steps.
 * Registers: content 'golive' for 'jp-newsletter' (Japan base) and 'in-common' (India base), the 'golive' stage init,
 * checkpoint hooks golive.readiness / golive.confirm / golive.done, and the jobs golive.compare, golive.connect,
 * golive.compliance, golive.pilot and golive.release. AIAE.golive holds small pure helpers shared with pages/go-live.js.
 * Names in the text are filled from sys.approvers: {opsOwner} {deploymentOwner} {compliance} {businessOwner} {uatTech}
 * {uatBiz} {dataOwner} {system} {v} {tz}. No DOM access here. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;

  /* ---------------------------------------------------------------- Japan (proof of concept) */
  AIAE.defineContent('jp-newsletter', 'golive', {
    mode: 'poc',
    title: 'Hand over the Japan POC',
    subtitle: 'Final checks before hand-over: sign-offs, hand-over notes, a comparison with the deployed Japan POC and a named operations owner. The POC never connects to live customers.',
    primaryLabel: 'Approve hand-over and start monitoring',
    envLabel: 'Japan POC environment',
    envShort: 'Japan POC',
    traffic: 'sample traffic',
    successTitle: 'Version {v} is running in the Japan POC environment (sample traffic)',
    successBody: 'Monitoring has started. {opsOwner} watches health and guardrails, and every change from here goes through a new version while Version {v} keeps running.',
    readyNote: 'Everything is ready. {deploymentOwner} approves the hand-over.',
    items: [
      { id: 'signoff', title: 'User testing signed off', desc: 'Both testers accepted every scenario on sample data.', owners: ['uatTech', 'uatBiz'], icon: 'user-check' },
      { id: 'handover', title: 'Handover package', desc: 'Knowledge transfer, install guide and operations runbook, drafted by AIAE from the approved work.', owners: ['opsOwner'], icon: 'package', tour: 'handover-package' },
      { id: 'comparison', title: 'Comparison with the deployed Japan POC', desc: 'J-01 to J-04 give the same results as the deployed Japan POC.', owners: ['uatTech'], icon: 'arrow-right-left' },
      { id: 'owner', title: 'Operations owner', desc: 'One named person watches health and approves technical fixes.', owners: ['opsOwner'], icon: 'user' },
      { id: 'connections', title: 'POC environment connections', desc: 'Sample data only. Credentials are stored in the vault and never typed here.', owners: ['deploymentOwner'], icon: 'plug' },
      { id: 'compliance', title: 'Compliance check', desc: 'Consent and contact rules checked for the POC.', owners: ['compliance'], icon: 'shield-check' }
    ],
    handover: [
      {
        key: 'knowledge', label: 'Knowledge transfer', icon: 'book',
        lead: 'What {system} does, who owns what, and the decisions behind it.',
        sections: [
          { title: 'What the system does', body: 'It captures newsletter, quote, consultation and seminar sign-ups, matches the same person across the three tables by email, and emails only people who opted in.\nEach lead is routed into one of four journeys: Email newsletter subscriber, Brochure requester, OLB applicant or Seminar applicant.\nLeads at priority 80 or more, or who ask for a consultation, go to the Salesforce advisor queue with an 8-field summary.' },
          { title: 'Who owns what', body: '- {businessOwner} (Business Owner): journeys, email content and decisions on AIAE suggestions\n- {opsOwner} (Operations Owner): daily health checks and technical fixes\n- {dataOwner} (Data Owner): lead data sources and field mapping\n- {compliance} (Compliance): consent and contact rules\n- {deploymentOwner} (Deployment Owner): releases and roll-back' },
          { title: 'Decisions and why', body: '- Quiet hours 21:00–08:00 JST (proposed). The workshop notes said 20:00; the consent rules say 21:00. Confirm with Compliance.\n- At most 3 follow-ups, the first after 1 day.\n- Advisor handoff at priority 80. The priority score is rule-based and every change lists the events behind it.\n- Older records store opt-in as Y instead of 1. Both count as opted in (fix for ISSUE-01).\n- Consultation requests without an email address are kept for advisor follow-up.' },
          { title: 'Where to find things', body: '- Requirements REQ-01 to REQ-08 and the 24 test scenarios, in AIAE\n- Evidence report · Version 1, with the results on 500 sample leads\n- The code, on the working branch {branch}' }
        ]
      },
      {
        key: 'install', label: 'Install guide', icon: 'download',
        lead: 'How Version {v} is installed in the Japan POC environment. No customer data and no manual file copying.',
        sections: [
          { title: '1. Before you start', body: '- Access to the Japan AIAE instance\n- The Adobe Campaign test workspace and the Salesforce sandbox queue\n- Credentials stored in the vault. Nobody types them into AIAE or sends them by email.' },
          { title: '2. Install', body: 'AIAE deploys the approved build of Version {v} from the repository into the Japan POC environment. The guardrails are part of the build: opt-in check on, at most 3 follow-ups, quiet hours 21:00–08:00 JST.' },
          { title: '3. Connect', body: '- Adobe Campaign test workspace: sends sample emails and returns delivery events\n- Salesforce sandbox queue: receives advisor handoffs. Nothing is written back to the source tables.' },
          { title: '4. Check', body: '- Run J-01 to J-04 and compare with the deployed Japan POC\n- Send 5 sample leads end to end\n- Confirm that an email due at 22:30 JST is held until 08:00 JST' },
          { title: '5. Hand over', body: '{opsOwner} confirms the checks and monitoring starts. Times on every screen are in JST.' }
        ]
      },
      {
        key: 'runbook', label: 'Operations runbook', icon: 'list-check',
        lead: 'Daily checks, what to do when something looks wrong, and how to roll back.',
        sections: [
          { title: 'Every morning (09:00 JST)', body: '- Open System health. Every step of the lead flow should be green.\n- Check the guardrails: opt-in check on, no 4th follow-up, quiet-hour holds released from 08:00 JST.\n- Read any new AIAE suggestions. Nothing changes until the right person approves.' },
          { title: 'Every week', body: 'Review the lead funnel with {businessOwner} and decide on open suggestions.' },
          { title: 'If something looks wrong', body: '- Emails stop sending: check the Adobe Campaign step in System health. AIAE shows the last successful send.\n- A lead got an email it should not have: pause sending in one step, then contact {compliance} the same day.\n- Handoffs stop arriving: check the Salesforce sandbox queue connection.' },
          { title: 'Roll back', body: '{deploymentOwner} can return to the previous version at any time. Version {v} is the first version, so rolling back pauses sending. No records are deleted.' },
          { title: 'Contacts', body: '- {opsOwner}: first contact for anything technical\n- {deploymentOwner}: releases and roll-back\n- {compliance}: consent and contact questions\n- {businessOwner}: business decisions' }
        ]
      }
    ],
    comparison: {
      lead: 'AIAE ran the four agreed cases on sample data in Version {v} and in the deployed Japan POC, and compared the results.',
      cases: [
        { id: 'J-01', title: 'Email newsletter subscriber journey', poc: '5 emails · first after 1 day', next: '5 emails · first after 1 day', handoff: 'At priority 80+' },
        { id: 'J-02', title: 'Brochure requester journey', poc: '4 emails · first after 1 day', next: '4 emails · first after 1 day', handoff: 'At priority 80+' },
        { id: 'J-03', title: 'OLB applicant journey', poc: '3 emails · survey reminder skipped when complete', next: '3 emails · survey reminder skipped when complete', handoff: 'At priority 80+' },
        { id: 'J-04', title: 'Seminar applicant journey', poc: '4 emails · seminar reminder the day before', next: '4 emails · seminar reminder the day before', handoff: 'Consultation request goes straight to an advisor' }
      ],
      steps: [
        { id: 'load', label: 'Loading the 4 agreed cases J-01 to J-04', ms: 900 },
        { id: 'run', label: 'Running them in Version {v} on sample data', ms: 1400 },
        { id: 'poc', label: 'Reading the results from the deployed Japan POC', ms: 1200 },
        { id: 'compare', label: 'Comparing emails, timing and handoffs', ms: 1100 }
      ]
    },
    connections: [
      { id: 'adobe', label: 'Adobe Campaign test workspace', purpose: 'Sends sample emails and returns delivery events', icon: 'mail', status: 'connected', vault: 'jp-poc/adobe-campaign-test' },
      { id: 'salesforce', label: 'Salesforce sandbox queue', purpose: 'Receives advisor handoffs with the 8-field summary', icon: 'hand-off', status: 'needs-credentials', vault: 'jp-poc/salesforce-sandbox-queue' }
    ],
    connectSteps: [
      { id: 'ask', label: 'Asked {opsOwner} to add the vault reference', ms: 1000 },
      { id: 'vault', label: '{opsOwner} added the reference in the vault', ms: 1500 },
      { id: 'check', label: 'Checking the connection with one sample handoff', ms: 1200 }
    ],
    compliance: {
      lead: '{compliance} checks the consent and contact rules for the POC. Laws are never stated as fact here: anything legal is a point to confirm.',
      checks: [
        'Email only when OPT_IN is 1. A missing or withdrawn opt-in blocks all email (REQ-02).',
        'Quiet hours 21:00–08:00 JST (proposed): confirm with Compliance.',
        'Japan privacy rules: confirm with Compliance.',
        'Data stays in the Japan AIAE instance.',
        'Sample data only. The POC never contacts live customers.'
      ],
      steps: [
        { id: 'send', label: 'Sent to {compliance} with the evidence report', ms: 1000 },
        { id: 'review', label: '{compliance} is checking consent and contact rules', ms: 1900 },
        { id: 'record', label: 'Recording the result with Version {v}', ms: 900 }
      ],
      result: 'No blockers for the POC on sample data. Quiet hours stay marked (proposed) until confirmed.'
    },
    windows: [
      { id: 'w1', label: 'Wed 7 Oct 2026 · 10:00–10:30 JST', note: 'After the 08:00 JST morning sends' },
      { id: 'w2', label: 'Thu 8 Oct 2026 · 14:00–14:30 JST', note: 'Afternoon, quiet send period' },
      { id: 'w3', label: 'Mon 12 Oct 2026 · 10:00–10:30 JST', note: 'Start of the next week' }
    ],
    notify: { roles: ['opsOwner', 'compliance', 'uatTech', 'uatBiz', 'businessOwner'], extra: ['Advisor team leads (Salesforce sandbox queue)'] },
    confirm: {
      changes: [
        'Version {v} starts running in the Japan POC environment on sample traffic.',
        'Monitoring starts, with times in JST. {opsOwner} becomes the operations owner.',
        'Any later change becomes a new version. Version {v} keeps running until the next one is released.'
      ],
      affected: [
        'Japan only. Nothing changes in Japan’s existing lead nurturing system.',
        'Email through the Adobe Campaign test workspace. LINE and SMS stay future.',
        'Advisor handoffs go to the Salesforce sandbox queue. No live customers are contacted.'
      ],
      rollback: '{deploymentOwner} can roll back to the previous version at any time. Version {v} is the first version, so rolling back pauses sending and keeps every record.'
    },
    releaseSteps: [
      { id: 'record', label: 'Recording Version {v} as the handed-over version', ms: 1100 },
      { id: 'adobe', label: 'Connecting the Adobe Campaign test workspace', ms: 1300 },
      { id: 'salesforce', label: 'Connecting the Salesforce sandbox queue', ms: 1200 },
      { id: 'smoke', label: 'Sending 5 sample leads end to end with the guardrails on', ms: 1600 },
      { id: 'monitor', label: 'Starting monitoring (times in JST)', ms: 1000 }
    ]
  });

  /* ---------------------------------------------------------------- India (pilot) */
  AIAE.defineContent('in-common', 'golive', {
    mode: 'pilot',
    title: 'Go live (pilot)',
    subtitle: 'Live use starts only after the pilot decision and the Deployment Owner’s approval. Each item has a named owner, and roll-back is explained before anyone commits.',
    primaryLabel: 'Release to pilot',
    envLabel: 'India pilot environment',
    envShort: 'India pilot',
    traffic: 'pilot',
    successTitle: 'Version {v} is running in the India pilot',
    successBody: 'Monitoring has started, with times in IST. {opsOwner} watches health and guardrails, and every change from here goes through a new version while Version {v} keeps running.',
    readyNote: 'Everything is ready. {deploymentOwner} approves the pilot release.',
    items: [
      { id: 'signoff', title: 'User testing signed off', desc: 'Both testers accepted every scenario on sample data.', owners: ['uatTech', 'uatBiz'], icon: 'user-check' },
      { id: 'handover', title: 'Handover package', desc: 'Knowledge transfer, install guide and operations runbook, drafted by AIAE from the approved work.', owners: ['opsOwner'], icon: 'package', tour: 'handover-package' },
      { id: 'pilot', title: 'Pilot decision recorded', desc: 'Live use starts only after the pilot decision.', owners: ['businessOwner'], icon: 'flag' },
      { id: 'owner', title: 'Operations owner', desc: 'One named person watches health and approves technical fixes.', owners: ['opsOwner'], icon: 'user' },
      { id: 'connections', title: 'Pilot connections', desc: 'Credentials are stored in the vault and never typed here.', owners: ['deploymentOwner'], icon: 'plug' },
      { id: 'compliance', title: 'Compliance check', desc: 'Consent per channel, opt-out and do-not-contact checked for the pilot.', owners: ['compliance'], icon: 'shield-check' }
    ],
    handover: [
      {
        key: 'knowledge', label: 'Knowledge transfer', icon: 'book',
        lead: 'What {system} does, who owns what, and the decisions behind it.',
        sections: [
          { title: 'What the system does', body: 'It captures and de-duplicates leads by phone or email, checks consent for each channel and the do-not-contact list before every message, and segments leads by journey.\nMessages go out by email (Adobe Campaign), SMS and WhatsApp template messages, in the lead’s preferred language.\nLeads at priority 80 go to sales.' },
          { title: 'Who owns what', body: '- {businessOwner} (Business Owner): journeys, message content and decisions on AIAE suggestions\n- {opsOwner} (Operations Owner): daily health checks and technical fixes\n- {dataOwner} (Data Owner): lead data sources and field mapping\n- {compliance} (Compliance): consent, opt-out and do-not-contact rules\n- {deploymentOwner} (Deployment Owner): releases and roll-back' },
          { title: 'Decisions and why', body: '- Contact window 09:00–21:00 IST (proposed). Confirm with Compliance.\n- At most 3 follow-ups.\n- WhatsApp sends approved template messages only.\n- Handoff to sales at priority 80. The priority score is rule-based.' },
          { title: 'Where to find things', body: '- Requirements and test scenarios, in AIAE\n- Evidence report · Version 1\n- The code, on the working branch {branch}' }
        ]
      },
      {
        key: 'install', label: 'Install guide', icon: 'download',
        lead: 'How Version {v} is installed in the India pilot environment.',
        sections: [
          { title: '1. Before you start', body: '- Access to the India AIAE instance (PNB MetLife)\n- Adobe Campaign, the SMS provider and the WhatsApp provider for the pilot\n- Credentials stored in the vault. Nobody types them into AIAE or sends them by email.' },
          { title: '2. Install', body: 'AIAE deploys the approved build of Version {v} into the India pilot environment. The guardrails are part of the build: consent per channel, do-not-contact check, at most 3 follow-ups, contact window 09:00–21:00 IST (proposed).' },
          { title: '3. Connect', body: '- Adobe Campaign: email sends and delivery events\n- SMS provider: approved templates\n- WhatsApp provider: template messages only\n- Sales destination: receives handoffs' },
          { title: '4. Check', body: '- Send 5 sample leads end to end in English and Hindi\n- Confirm a lead on the do-not-contact list gets nothing' },
          { title: '5. Hand over', body: '{opsOwner} confirms the checks and monitoring starts. Times on every screen are in IST.' }
        ]
      },
      {
        key: 'runbook', label: 'Operations runbook', icon: 'list-check',
        lead: 'Daily checks, what to do when something looks wrong, and how to roll back.',
        sections: [
          { title: 'Every morning (10:00 IST)', body: '- Open System health. Every step of the lead flow should be green.\n- Check the guardrails: consent per channel, do-not-contact, follow-up limit, contact window.\n- Read any new AIAE suggestions. Nothing changes until the right people approve.' },
          { title: 'Every week', body: 'Review the lead funnel with {businessOwner} and decide on open suggestions.' },
          { title: 'If something looks wrong', body: '- Messages stop sending: check the channel providers step in System health.\n- A lead got a message it should not have: pause sending in one step, then contact {compliance} the same day.' },
          { title: 'Roll back', body: '{deploymentOwner} can return to the previous version at any time. No records are deleted.' },
          { title: 'Contacts', body: '- {opsOwner}: first contact for anything technical\n- {deploymentOwner}: releases and roll-back\n- {compliance}: consent and contact questions\n- {businessOwner}: business decisions' }
        ]
      }
    ],
    pilot: {
      lead: 'Live use starts only after the pilot decision. {businessOwner} records it here.',
      doneText: 'Pilot decision recorded by {businessOwner}: go ahead with the pilot.',
      steps: [
        { id: 'ask', label: 'Sent to {businessOwner}', ms: 1000 },
        { id: 'decide', label: '{businessOwner} is recording the pilot decision', ms: 1800 },
        { id: 'record', label: 'Recording the decision with Version {v}', ms: 900 }
      ]
    },
    connections: [
      { id: 'adobe', label: 'Adobe Campaign', purpose: 'Sends emails and returns delivery events', icon: 'mail', status: 'connected', vault: 'in-pilot/adobe-campaign', channel: 'email' },
      { id: 'sms', label: 'SMS provider', purpose: 'Sends approved SMS templates', icon: 'sms', status: 'connected', vault: 'in-pilot/sms-provider', channel: 'sms' },
      { id: 'whatsapp', label: 'WhatsApp provider', purpose: 'Sends approved template messages only', icon: 'chat-phone', status: 'needs-credentials', vault: 'in-pilot/whatsapp-provider', channel: 'whatsapp' },
      { id: 'sales', label: 'Sales destination', purpose: 'Receives handoffs at priority 80', icon: 'hand-off', status: 'needs-credentials', vault: 'in-pilot/sales-destination', onlyIfNoWhatsapp: true }
    ],
    connectSteps: [
      { id: 'ask', label: 'Asked {opsOwner} to add the vault reference', ms: 1000 },
      { id: 'vault', label: '{opsOwner} added the reference in the vault', ms: 1500 },
      { id: 'check', label: 'Checking the connection with one test message', ms: 1200 }
    ],
    compliance: {
      lead: '{compliance} checks consent, opt-out and do-not-contact for the pilot. Laws are never stated as fact here: anything legal is a point to confirm.',
      checks: [
        'No contact without valid consent for that channel.',
        'The do-not-contact list is checked before every message.',
        'Contact window 09:00–21:00 IST (proposed): confirm with Compliance.',
        'India data protection rules: confirm with Compliance.',
        'WhatsApp sends approved template messages only.'
      ],
      steps: [
        { id: 'send', label: 'Sent to {compliance} with the evidence report', ms: 1000 },
        { id: 'review', label: '{compliance} is checking consent and contact rules', ms: 1900 },
        { id: 'record', label: 'Recording the result with Version {v}', ms: 900 }
      ],
      result: 'No blockers for the pilot. The contact window stays marked (proposed) until confirmed.'
    },
    windows: [
      { id: 'w1', label: 'Mon 12 Oct 2026 · 11:00–11:30 IST', note: 'After the morning sends' },
      { id: 'w2', label: 'Tue 13 Oct 2026 · 15:00–15:30 IST', note: 'Afternoon, quiet send period' },
      { id: 'w3', label: 'Mon 19 Oct 2026 · 11:00–11:30 IST', note: 'Start of the next week' }
    ],
    notify: { roles: ['opsOwner', 'compliance', 'uatTech', 'uatBiz', 'businessOwner'], extra: ['Sales team leads'] },
    confirm: {
      changes: [
        'Version {v} starts running in the India pilot.',
        'Monitoring starts, with times in IST. {opsOwner} becomes the operations owner.',
        'Any later change becomes a new version. Version {v} keeps running until the next one is released.'
      ],
      affected: [
        'India only. Japan content, data and rules are never reused.',
        'Email (Adobe Campaign), SMS and WhatsApp template messages, as set for this system.',
        'Only leads with valid consent for a channel are contacted.'
      ],
      rollback: '{deploymentOwner} can roll back to the previous version at any time. Version {v} is the first version, so rolling back pauses sending and keeps every record.'
    },
    releaseSteps: [
      { id: 'record', label: 'Recording Version {v} as the pilot version', ms: 1100 },
      { id: 'channels', label: 'Connecting the email, SMS and WhatsApp providers', ms: 1400 },
      { id: 'sales', label: 'Connecting the sales destination', ms: 1100 },
      { id: 'smoke', label: 'Sending 5 test leads end to end with the guardrails on', ms: 1600 },
      { id: 'monitor', label: 'Starting monitoring (times in IST)', ms: 1000 }
    ]
  });

  /* ---------------------------------------------------------------- helpers (pure; shared with pages/go-live.js) */
  var ROLE_NAMES = ['opsOwner', 'deploymentOwner', 'compliance', 'businessOwner', 'uatTech', 'uatBiz', 'dataOwner'];
  function firstId(v) { return Array.isArray(v) ? v[0] : v; }
  function personName(id) { var p = id ? AIAE.person(id) : null; return p ? p.name : 'the owner'; }
  function fill(sys, text) {
    if (!text) return '';
    var out = String(text);
    var g = sys && sys.golive ? sys.golive : {};
    ROLE_NAMES.forEach(function (r) {
      var id = r === 'opsOwner' && g.opsOwner ? g.opsOwner : firstId(sys && sys.approvers ? sys.approvers[r] : null);
      out = out.split('{' + r + '}').join(personName(id));
    });
    return out
      .split('{system}').join((sys && (sys.shortName || sys.name)) || 'this system')
      .split('{v}').join(String((sys && sys.revision && sys.revision.working) || 1))
      .split('{tz}').join(sys ? U.tzLabel(sys.market) : 'JST')
      .split('{branch}').join((sys && sys.repo && sys.repo.workBranch) || 'aiae/' + ((sys && sys.id) || 'system'));
  }
  function channelIds(sys) { return (sys.channels || []).filter(function (c) { return c.tier !== 'future'; }).map(function (c) { return c.id; }); }
  function connectionsFor(sys, c) {
    var ch = channelIds(sys);
    var hasWa = ch.indexOf('whatsapp') !== -1;
    return (c.connections || []).filter(function (x) {
      if (x.channel && ch.indexOf(x.channel) === -1) return false;
      if (x.onlyIfNoWhatsapp && hasWa) return false;
      return true;
    });
  }
  function connStatus(sys, conn) {
    var m = (sys.golive && sys.golive.connections) || {};
    return m[conn.id] || conn.status || 'needs-credentials';
  }
  function itemDone(sys, c, item) {
    var g = sys.golive || {};
    var s = g.items || {};
    switch (item.id) {
      case 'signoff': return !!(sys.gates && sys.gates.uat && sys.gates.uat.status === 'approved');
      case 'connections': return connectionsFor(sys, c).every(function (x) { return connStatus(sys, x) === 'connected'; });
      default: return s[item.id] === 'done';
    }
  }
  function readiness(sys, c) {
    var items = c.items || [];
    var done = items.filter(function (it) { return itemDone(sys, c, it); }).length;
    return { done: done, total: items.length, pct: items.length ? Math.round(done / items.length * 100) : 0, ratio: items.length ? done / items.length : 0 };
  }
  function syncMilestone(sys, c) {
    if (!AIAE.lifecycle || !sys.gates || !sys.gates.golive || sys.gates.golive.status === 'approved') return;
    AIAE.lifecycle.setMilestone(sys, 'golive', 'readiness', readiness(sys, c).ratio);
  }
  function relHref(page, sys) { return page + '.html?sys=' + encodeURIComponent(sys.id); }
  function artifactReleaseRecord(sys, t) {
    if (!AIAE.lifecycle) return;
    var v = (sys.revision && (sys.revision.live || sys.revision.working)) || 1;
    var g = sys.gates && sys.gates.golive;
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-release-record', kind: 'release-record', title: 'Release record · Version ' + v, stage: 'golive', version: v,
      status: 'approved', approvedBy: (g && g.approvedBy) || firstId(sys.approvers && sys.approvers.deploymentOwner) || null,
      approvedAt: (g && g.approvedAt) || t, href: relHref('go-live', sys), builtFrom: ['art-evidence-report', 'art-handover-package'], at: t
    });
  }
  function artifactHandover(sys, t, status) {
    if (!AIAE.lifecycle) return;
    var v = (sys.revision && sys.revision.working) || 1;
    var existing = AIAE.lifecycle.artifact(sys, 'art-handover-package');
    if (existing && existing.status === 'approved' && status !== 'approved') return;
    AIAE.lifecycle.upsertArtifact(sys, {
      id: 'art-handover-package', kind: 'handover-package', title: 'Hand-over package · Version ' + v, stage: 'golive', version: v,
      status: status || 'draft', href: relHref('go-live', sys), builtFrom: ['art-evidence-report', 'art-architecture', 'art-build-plan'], at: t
    });
  }
  function live(sys) { return !!(AIAE.store && AIAE.store.sys && AIAE.store.sys(sys.id) === sys); }
  function audit(sys, t, actorId, action, detail) {
    if (AIAE.model && AIAE.model.audit) AIAE.model.audit(sys, t, { type: actorId ? 'human' : 'agent', id: actorId || 'aiae' }, action, 'golive', detail);
  }

  AIAE.golive = {
    fill: fill, readiness: readiness, itemDone: itemDone, connectionsFor: connectionsFor, connStatus: connStatus,
    syncMilestone: syncMilestone, personName: personName, firstId: firstId, artifactHandover: artifactHandover
  };

  /* ---------------------------------------------------------------- stage init */
  AIAE.defineStageInit('golive', function (sys, content) {
    var c = content || {};
    var conns = {};
    (c.connections || []).forEach(function (x) { conns[x.id] = x.status || 'needs-credentials'; });
    return {
      items: { handover: 'draft', comparison: 'todo', pilot: 'todo', owner: 'todo', compliance: 'todo' },
      opsOwner: firstId(sys.approvers && sys.approvers.opsOwner) || null,
      windowId: c.windows && c.windows[0] ? c.windows[0].id : null,
      connections: conns,
      compliance: { by: null, at: null },
      pilot: { by: null, at: null },
      sentAt: null, released: false, releasedAt: null
    };
  });

  /* ---------------------------------------------------------------- checkpoint hooks (idempotent) */
  function ensureSlice(sys) {
    if (!sys.golive || !sys.golive.items) {
      var fn = AIAE.registry.stageInit.golive;
      sys.golive = fn ? fn(sys, AIAE.content(sys, 'golive'), AIAE.market(sys.market)) : { items: {}, connections: {} };
    }
    return sys.golive;
  }
  /* golive.readiness: 4 of 6 ready (Japan: connections and compliance open; India: pilot decision and connections open). */
  AIAE.onCheckpoint('golive.readiness', function (sys, content, market, t) {
    var g = ensureSlice(sys);
    var c = content || {};
    g.items.handover = 'done';
    g.items.owner = 'done';
    if (c.mode === 'pilot') { g.items.compliance = 'done'; g.compliance = { by: firstId(sys.approvers.compliance), at: t - 50 * 60e3 }; g.items.pilot = 'todo'; }
    else { g.items.comparison = 'done'; g.items.compliance = 'todo'; }
    connectionsFor(sys, c).forEach(function (x) { g.connections[x.id] = x.status || 'needs-credentials'; });
    artifactHandover(sys, t - 40 * 60e3, 'draft');
    syncMilestone(sys, c);
  });
  /* golive.confirm: every item ready; the decision is next. */
  AIAE.onCheckpoint('golive.confirm', function (sys, content, market, t) {
    var g = ensureSlice(sys);
    var c = content || {};
    ['handover', 'comparison', 'pilot', 'owner', 'compliance'].forEach(function (k) { g.items[k] = 'done'; });
    connectionsFor(sys, c).forEach(function (x) { g.connections[x.id] = 'connected'; });
    if (!g.compliance || !g.compliance.by) g.compliance = { by: firstId(sys.approvers.compliance), at: t - 30 * 60e3 };
    if (c.mode === 'pilot' && (!g.pilot || !g.pilot.by)) g.pilot = { by: firstId(sys.approvers.businessOwner), at: t - 25 * 60e3 };
    artifactHandover(sys, t - 20 * 60e3, 'draft');
    syncMilestone(sys, c);
  });
  /* golive.done: approved by the Deployment Owner (model), released, monitoring started. */
  AIAE.onCheckpoint('golive.done', function (sys, content, market, t) {
    var g = ensureSlice(sys);
    var c = content || {};
    ['handover', 'comparison', 'pilot', 'owner', 'compliance'].forEach(function (k) { g.items[k] = 'done'; });
    connectionsFor(sys, c).forEach(function (x) { g.connections[x.id] = 'connected'; });
    if (!g.compliance || !g.compliance.by) g.compliance = { by: firstId(sys.approvers.compliance), at: t - 30 * 60e3 };
    if (c.mode === 'pilot' && (!g.pilot || !g.pilot.by)) g.pilot = { by: firstId(sys.approvers.businessOwner), at: t - 25 * 60e3 };
    g.sentAt = g.sentAt || t - 12 * 60e3;
    g.released = true;
    g.releasedAt = t;
    artifactHandover(sys, t - 20 * 60e3, 'approved');
    artifactReleaseRecord(sys, t);
    if (sys.monitor) {
      sys.monitor.startedAt = sys.monitor.startedAt || t;
      sys.monitor.health = sys.monitor.health || { status: 'healthy' };
    }
  });

  /* ---------------------------------------------------------------- jobs */
  function steps(list, sys, agent) {
    return (list || []).map(function (s) { return { id: s.id, label: fill(sys, s.label), ms: s.ms || 1200, agent: agent, detail: s.detail ? fill(sys, s.detail) : '' }; });
  }
  AIAE.defineJob('golive.compare', {
    agent: 'Testing & Evidence', title: 'Comparing with the deployed Japan POC',
    steps: function (sys, c) { return steps((c.comparison && c.comparison.steps) || [], sys, 'Testing & Evidence'); },
    complete: function (sys, c) {
      var g = ensureSlice(sys);
      g.items.comparison = 'done';
      g.comparedAt = Date.now();
      syncMilestone(sys, c);
    }
  });
  AIAE.defineJob('golive.connect', {
    agent: 'Release', title: 'Checking the environment connections',
    steps: function (sys, c) { return steps(c.connectSteps || [], sys, 'Release'); },
    complete: function (sys, c) {
      var g = ensureSlice(sys);
      connectionsFor(sys, c).forEach(function (x) { g.connections[x.id] = 'connected'; });
      g.connectedAt = Date.now();
      syncMilestone(sys, c);
    }
  });
  AIAE.defineJob('golive.compliance', {
    agent: 'Approvals', title: 'Compliance check',
    steps: function (sys, c) { return steps((c.compliance && c.compliance.steps) || [], sys, 'Approvals'); },
    complete: function (sys, c) {
      var g = ensureSlice(sys);
      var t = Date.now();
      var by = firstId(sys.approvers && sys.approvers.compliance);
      g.items.compliance = 'done';
      g.compliance = { by: by, at: t };
      audit(sys, t, by, 'checked compliance', 'Compliance check recorded by ' + personName(by) + ' for Version ' + ((sys.revision && sys.revision.working) || 1) + '.');
      syncMilestone(sys, c);
    }
  });
  AIAE.defineJob('golive.pilot', {
    agent: 'Approvals', title: 'Pilot decision',
    steps: function (sys, c) { return steps((c.pilot && c.pilot.steps) || [], sys, 'Approvals'); },
    complete: function (sys, c) {
      var g = ensureSlice(sys);
      var t = Date.now();
      var by = firstId(sys.approvers && sys.approvers.businessOwner);
      g.items.pilot = 'done';
      g.pilot = { by: by, at: t };
      audit(sys, t, by, 'recorded pilot decision', 'Pilot decision recorded by ' + personName(by) + '.');
      syncMilestone(sys, c);
    }
  });
  AIAE.defineJob('golive.release', {
    agent: 'Release', title: 'Handing over Version 1',
    steps: function (sys, c) { return steps(c.releaseSteps || [], sys, 'Release'); },
    complete: function (sys) {
      var g = ensureSlice(sys);
      var t = Date.now();
      g.released = true;
      g.releasedAt = t;
      artifactHandover(sys, t, 'approved');
      artifactReleaseRecord(sys, t);
      if (sys.monitor) { sys.monitor.startedAt = sys.monitor.startedAt || t; sys.monitor.health = sys.monitor.health || { status: 'healthy' }; }
      if (live(sys) && AIAE.model && AIAE.model.notify) AIAE.model.notify(sys, 'Version ' + ((sys.revision && sys.revision.live) || 1) + ' is running. Monitoring has started.', 'operations.html?sys=' + encodeURIComponent(sys.id) + '&view=overview');
    }
  });

  /* Once the Deployment Owner approves (from any page: this one, Approvals or the demo tour), the hand-over job runs.
   * Deferred so it never nests inside the commit that approved the gate. A failed or cancelled run is retried by the user. */
  var startQueued = {};
  if (AIAE.store && typeof AIAE.store.afterCommit === 'function') {
    AIAE.store.afterCommit(function (st) {
      if (!st || !st.systems || !AIAE.jobs) return;
      Object.keys(st.systems).forEach(function (id) {
        var sys = st.systems[id];
        if (!sys || !sys.golive || sys.golive.released) return;
        if (!sys.gates || !sys.gates.golive || sys.gates.golive.status !== 'approved') return;
        if (sys.jobs && sys.jobs['golive.release'] || startQueued[id]) return;
        startQueued[id] = true;
        setTimeout(function () {
          startQueued[id] = false;
          var s = AIAE.store.sys(id);
          if (s && s.golive && !s.golive.released && !(s.jobs && s.jobs['golive.release'])) AIAE.jobs.start(id, 'golive.release');
        }, 0);
      });
    });
  }
})();
