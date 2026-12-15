/* Japan working baseline. Regional draft, market answers and POC observations remain distinct. */
(function () {
  'use strict';
  var A = window.AIAE, U = A.util, H = A.contextKit, C = A.registry.content['jp-newsletter'];
  var VERSION = 'japan-brd-20261130-4';
  var originals = ['doc-asia-brd', 'doc-validation-approach', 'doc-validation-request'];
  function referenceId(id) { return /^doc-jp-(brd|journeys|consent|schema|uat|workshop)$/.test(id) ? id + '-reference' : id; }
  function isSample(id) { return /^doc-jp-(brd|journeys|consent|schema|uat|workshop)(?:-reference)?$/.test(id || ''); }
  function ref(id, section, label) { id = referenceId(id); return { docId: id, section: section, label: label || A.document(id).short + (section ? ' · §' + section.replace('s', '') : '') }; }
  function question(id, topic, text, why, hint, section, validationRefs, extraCites) {
    return { id: id, topic: topic, text: text, why: why, hint: hint, status: 'pending', required: true,
      options: [], freeText: true, referenceVersion: VERSION, validationRefs: validationRefs,
      cites: [ref('doc-validation-request', section, 'Market validation · ' + validationRefs.join(', '))].concat(extraCites || []) };
  }
  var questions = [
    question('brd-entry', 'Lead channels', 'Which digital channels do you use to acquire leads today?',
      'Identify the entry points used in your current process.',
      'For example: organic, paid, agent-led, direct online purchase, or existing-customer enquiries through an app or portal.', 's5', ['5.1']),
    question('brd-customer', 'Existing customers', 'How does your process differ for existing customers compared with new prospects?',
      'Confirm where existing customers follow a different route.',
      'Describe the stages that differ and the journeys you run, such as renewal, retention, cross-sell or reactivation.', 's7', ['7.1','7.3']),
    question('brd-permission', 'Contact channels and consent', 'Which contact channels are permitted, and what consent and contact limits apply?',
      'Confirm the rules for contacting leads and customers.',
      'List allowed channels, where consent is recorded, and any opt-out, do-not-call, contact-hour or frequency rules.', 's8', ['8.1','8.2','8.3']),
    question('brd-data', 'Systems and connections', 'Which systems hold lead, customer, policy, servicing and interaction data, and are they connected?',
      'Identify where the business information is held and how it is shared.',
      'Name the systems and connections used today. Note any gaps in linking the lead source to a policy sold.', 's9', ['9.1','9.4']),
    question('brd-gates', 'Automation and human decisions', 'Where is AI or automation used today, and which decisions need human approval?',
      'Separate current automation from the human controls your market requires.',
      'Describe current automation and required reviews for advice, acceptance, communications, scoring, routing or rule changes.', 's11', ['11.1'], [ref('doc-validation-request','s10','Market validation · 10.3')]),
    question('brd-measures', 'Measures and definitions', 'Which lead-management measures do you track today, and how do you define them?',
      'Confirm the measures already used to assess the process.',
      'For example: response time, lead-to-policy conversion, cost per policy sold, re-engagement or customer satisfaction. Give definitions for the measures you use.', 's12', ['12.1']),
    question('brd-readiness', 'Readiness for advisor handoff', 'How do you decide which leads are ready to be passed to an advisor?',
      'Describe the information, checks or customer actions used to confirm readiness.',
      'Include the criteria used today and who confirms that a lead is ready.', 's6', ['6.3','6.4']),
    question('brd-allocation', 'Advisor assignment and ownership', 'How are leads assigned to advisors, and who owns the follow-up?',
      'Describe the allocation rules, response expectations and what happens when an advisor is unavailable.',
      'Include who receives the lead, who follows up and how reassignment is handled.', 's10', ['10.2']),
    question('brd-follow-up', 'Unresponsive and deferred leads', 'What happens when a lead does not respond or is not ready to proceed?',
      'Describe your follow-up process, when contact stops and when a lead may be contacted again.',
      'Include how you pause, close or restart follow-up in the current process.', 's7', ['7.5']),
    question('brd-duplicates', 'Duplicate lead records', 'How do you identify and handle duplicate lead records?',
      'Describe how repeat enquiries are matched and what happens when information differs between records.',
      'Include the identifiers used and who resolves uncertain or conflicting matches.', 's5', ['5.5']),
    question('brd-outcome-reporting', 'Application and policy outcomes', 'How are application and policy outcomes reported back to the lead-management process?',
      'Describe who updates the outcome, when it is recorded and how it is linked to the original lead.',
      'Include the systems or teams that provide updates and any gaps in the return process.', 's9', ['9.4']),
    question('brd-process-gaps', 'Manual work and delays', 'Which parts of the current process require manual work or cause delays?',
      'Identify repeated tasks, handoff gaps or exceptions that the application should help address.',
      'Describe where the delay occurs, who handles it and what would help.', 's6', ['Stage-by-stage review'])
  ];
  questions.slice(6).forEach(function (q) { q.cites.forEach(function (cite) { cite.label = 'Related ' + cite.label.toLowerCase(); }); });
  A.japanReference = { version: VERSION, questions: questions, originals: originals };
  ['brd', 'journeys', 'consent', 'schema', 'uat', 'workshop'].forEach(function (key) {
    var legacy = A.document('doc-jp-' + key);
    legacy.legacy = true;
    legacy.notice = 'Legacy illustrative sample retained for historical links. Use the current Japan reference pack for new drafts.';
  });

  C.context.sampleDocs = { 'regional-brd': originals[0], 'validation-approach': originals[1], 'validation-request': originals[2],
    brd: 'doc-jp-brd', journeys: 'doc-jp-journeys', consent: 'doc-jp-consent', fields: 'doc-jp-schema', tests: 'doc-jp-uat', notes: 'doc-jp-workshop' };
  Object.keys(C.context.sampleDocs).forEach(function (key) {
    var oldId = C.context.sampleDocs[key], id = referenceId(oldId);
    C.context.sampleDocs[key] = id;
    if (C.context.covers[oldId]) C.context.covers[id] = C.context.covers[oldId].slice();
  });
  C.context.files = Object.keys(C.context.sampleDocs).map(function (key) { return { docId: C.context.sampleDocs[key], itemId: key, facts: 0, steps: 'Reading reference sections' }; });
  C.context.lead = 'Japan Digital Hybrid lead management: acquisition, customer identification, qualification, advisor engagement, application and policy outcomes, follow-up and existing-customer journeys. First-release scope and market rules require Japan confirmation.';
  C.context.topics = [
    { id: 'goal', title: 'Business purpose', icon: 'target', facts: [{ id: 'brd-purpose', text: C.context.lead, cite: ref('doc-asia-brd', 's1') }] },
    { id: 'journeys', title: 'End-to-end business journey', icon: 'route', facts: [{ id: 'brd-workflow', text: A.document(referenceId('doc-jp-brd')).sections[1].body, cite: ref('doc-asia-brd', 's5') }] },
    { id: 'data', title: 'Data and integrations', icon: 'database', facts: [{ id: 'brd-data', text: 'Source, customer, permission, policy, servicing, engagement, advisor and outcome data need market validation. Listed integrations are not confirmed production connections.', cite: ref('doc-asia-brd', 's10') }] },
    { id: 'consent', title: 'Human control and permission', icon: 'shield', facts: [{ id: 'brd-controls', text: 'Unknown permission does not authorise contact. Advice, suitability, pricing, underwriting, eligibility and acceptance remain under approved human and enterprise controls.', cite: ref('doc-asia-brd', 's9') }] }
  ];
  C.context.conflict = null; C.context.gaps = []; C.context.safety = null; C.context.stillNeed = []; C.context.questions = [];
  C.context.readyCovered = ['Regional draft and validation questionnaire', 'Earlier POC observations, separately labelled', 'Recorded Japan clarification answers'];
  C.context.panel = [];
  (C.context.package || []).forEach(function (doc) {
    doc.builtFrom = originals.slice();
    if (doc.kind === 'context-summary') {
      doc.purpose = 'Application scope and market decisions from the approved Understanding.';
      doc.sections = [{ title: 'Business purpose', paras: [C.context.lead] }, { title: 'Decision basis', paras: ['Regional proposals, observed POC behaviour and confirmed Japan answers remain distinct. The current Context Package carries the approved Understanding and its assumptions.'], cites: [originals[0], originals[2]] }];
    } else if (doc.kind === 'source-register') {
      doc.purpose = 'Document provenance, version and intake status.';
    } else if (doc.kind === 'journey-map') {
      doc.purpose = 'Acquisition through policy outcomes and existing-customer engagement.';
      doc.sections = [{ title: 'Regional business journey', bullets: A.document(referenceId('doc-jp-brd')).sections[1].body.split('\n').filter(function (line) { return /^\d+\./.test(line); }).map(function (line) { return line.replace(/^\d+\.\s*/, ''); }), cites: [originals[0]] }];
    } else if (doc.kind === 'assumptions') {
      doc.purpose = 'Working assumptions from unanswered or unclear Japan responses.';
      doc.sections = [{ title: 'Market decisions', paras: ['Use the assumptions recorded in the approved Understanding. No universal scoring threshold, contact cadence or automatic customer-data access is established by the regional draft. Questions are answered in Clarification questions.'], cites: [originals[2]] }];
    }
  });
  C.context.startGroups.forEach(function (group) { group.items.forEach(function (item) {
    if (item.id === 'tests') { item.level = 'optional'; item.why = 'Acceptance examples help confirm expected behaviour; they are not executed test evidence.'; }
  }); });
  C.context.setup.goals = ['Improve lead-to-policy conversion', 'Reduce time to contact', 'Improve advisor allocation and follow-up', 'Support permitted existing-customer journeys'];
  C.context.setup.kpis = ['Lead-to-qualified conversion', 'Contact and appointment rate', 'Application and policy-sale conversion', 'Time to contact', 'Cost per policy sale', 'Permission withdrawal rate'];
  C.context.setup.scenarios = ['New prospect', 'Existing customer', 'Agent-led entry', 'Direct digital entry', 'Advisor consultation', 'Dormant lead revival'];
  C.context.setup.products = []; // The regional draft does not confirm Japan product scope.
  var previousFiles = H.files;
  H.files = function (sys, content) { return sys.market === 'JP' ? content.files.slice() : previousFiles(sys, content); };
  var previousQuestions = H.clarificationsFor, previousRefresh = H.refreshClarifications;
  H.clarificationsFor = function (sys, sources, content) { return sys.market === 'JP' ? U.clone(questions) : previousQuestions(sys, sources, content); };
  H.refreshClarifications = function (sys) {
    if (sys.market !== 'JP') return previousRefresh(sys);
    var c = sys.context;
    if (!c || (c.clarifications || []).some(function (q) { return q.referenceVersion === VERSION; })) return false;
    var old = U.clone(c.clarifications || []);
    if (old.length) {
      c.clarificationVersions = c.clarificationVersions || [];
      var last = c.clarificationVersions[c.clarificationVersions.length - 1];
      if (!last || JSON.stringify(last.questions) !== JSON.stringify(old)) c.clarificationVersions.push({ number: c.clarificationVersions.length + 1, at: Date.now(), legacy: true,
        reason: 'Questionnaire expanded with six additional process questions. Earlier answers retained for reference.', questions: old });
    }
    c.clarifications = U.clone(questions).map(function (q) {
      var prior = old.find(function (record) { return record.id === q.id && record.text === q.text; });
      if (prior) ['status', 'answer', 'answerLabel', 'answeredBy', 'at', 'sourceRef', 'freeText', 'skippedByChoice', 'unknown'].forEach(function (key) { if (prior[key] !== undefined) q[key] = U.clone(prior[key]); });
      return q;
    });
    var sampleSources = (c.sources || []).filter(function (s) { return isSample(s.docId); });
    if (sampleSources.length) {
      c.referenceHistory = c.referenceHistory || [];
      c.referenceHistory.push({ version: c.referenceVersion || 'legacy-japan-samples', sources: U.clone(c.sources), at: Date.now() });
      sampleSources.forEach(function (s) { s.docId = referenceId(s.docId); var doc = A.document(s.docId); s.name = doc.name; s.bytes = doc.bytes; s.factsFound = 0; });
      originals.forEach(function (id) {
        if (!c.sources.some(function (s) { return s.docId === id; })) {
          var source = H.sourceFromDoc(id, id, 'reference-pack', 0); source.status = 'read'; c.sources.push(source);
        }
      });
    }
    c.referenceVersion = VERSION;
    return true;
  };
  A.japanReference.migrateState = function (state) {
    Object.keys(state.systems || {}).forEach(function (id) {
      var sys = state.systems[id];
      if (sys.market === 'JP' && sys.context && ((sys.context.sources || []).some(function (s) { return isSample(s.docId); }) || (sys.context.clarifications || []).some(function (q) { return /^clarify-/.test(q.id) || /^japan-brd-/.test(q.referenceVersion || ''); }))) H.refreshClarifications(sys);
    });
  };

  var previousUnderstanding = H.understandingDocument;
  H.understandingDocument = function (sys, content) {
    if (sys.market !== 'JP') return previousUnderstanding(sys, content);
    var c = sys.context || {}, sources = (c.sources || []).filter(function (s) { return s.status === 'read' && !s.unreadable; });
    var answers = c.clarifications || [], sections = [], assumptions = [];
    var hasReference = sources.some(function (s) { return s.docId === 'doc-asia-brd' || s.docId === 'doc-jp-brd-reference' || s.docId === 'doc-jp-brd'; });
    function add(id, title, paragraphs, items, ids) {
      var steps = id === 'journeys' ? (items || []).map(function (item) { return { title: item.title.replace(/^\d+\.\s*/, ''), text: item.text }; }) : [];
      sections.push({ id: id, title: title, paragraphs: paragraphs || [], items: id === 'journeys' ? [] : items || [], steps: steps, sources: sources.filter(function (s) { return (ids || []).map(referenceId).indexOf(s.docId) >= 0; }).map(function (s) { return { id: s.id, name: A.document(s.docId) ? A.document(s.docId).name : s.name }; }) });
    }
    function response(id) {
      var q = answers.find(function (x) { return x.id === id; });
      if (!q || !H.hasClearAnswer(q)) return '';
      var fact = { id: 'answer-' + q.id, text: q.answerLabel || q.answer, clarificationId: q.id }, value = H.factRecord(sys, fact).value || fact.text;
      return H.clarificationIssue(q,value) ? '' : value;
    }
    function decisions(ids) { return ids.map(function (id) { var q = questions.find(function (x) { return x.id === id; }), value = response(id); return value ? { title: q.topic + ' · Clarification answer', text: value } : null; }).filter(Boolean); }
    var overview = hasReference ? 'Develop a Japan Digital Hybrid lead-management application that connects digital enquiries with customer identification, qualification, advisor engagement, application and policy outcomes. The regional draft also covers dormant leads and existing-customer opportunities. Market-validation answers below describe current Japan practice and inform the application scope for review.' : 'The Japan scope must be established from this system’s uploaded inputs and recorded answers. No regional or POC document is treated as supplied evidence unless it is attached.';
    if (response('brd-entry')) overview += '\n\nCurrent lead channels: ' + response('brd-entry');
    if (response('brd-measures')) overview += '\n\nRecorded measures: ' + response('brd-measures');
    add('overview', 'What we are developing', [overview], [], ['doc-asia-brd', 'doc-jp-brd']);
    add('goal', 'Business objectives and success measures', hasReference ? ['Connect acquisition, engagement and advisor activity to application and policy outcomes. Confirm definitions and attribution before comparing conversion or cost. Baselines and numerical targets are not supplied as approved Japan values.'] : [], decisions(['brd-measures','brd-process-gaps']), ['doc-asia-brd', 'doc-validation-request']);
    add('users', 'People and responsibilities', hasReference ? ['Customers provide enquiries and preferences; advisors handle the approved consultation and advice steps. Distribution and operations manage allocation and follow-up. Business, data, compliance and technology respondents validate their respective rules and connections. AI may assist within approved limits; it does not assume accountability for advice or policy acceptance.'] : [], decisions(['brd-allocation']), ['doc-asia-brd', 'doc-jp-consent']);
    add('scope', 'Release scope and boundaries', hasReference ? ['The regional Digital Hybrid scope covers new prospects and existing customers. Partner, bancassurance and offline-only distribution are excluded by the regional BRD. Japan must confirm applicable stages, products and channels; the reference documents do not establish production access.'] : [], decisions(['brd-customer']), ['doc-asia-brd']);
    var stages = ['Engage traffic and audiences', 'Convert traffic into an enquiry', 'Capture, validate and identify the lead', 'Qualify, segment and score', 'Allocate or route the lead', 'Make initial contact', 'Conduct needs analysis and advice', 'Track proposal, application and policy sale', 'Follow up non-converted or dormant leads', 'Support existing-customer opportunities and retention', 'Measure attribution and outcomes'];
    add('journeys', 'End-to-end application behaviour', hasReference ? ['The regional business flow contains these eleven stages. Japan responses determine first-release inclusion and local variations.'] : [], hasReference ? stages.map(function (title, i) { return { title: (i + 1) + '. ' + title, text: ['Record permitted campaign, source and agent attribution.', 'Capture the requested action and contact purpose.', 'Resolve trusted identifiers; hold uncertain matches for review.', 'Apply the approved qualification rules and record reasons.', 'Respect agent ownership, capacity and reassignment rules.', 'Check current permission, contact limits and any required review.', 'Keep regulated advice and suitability decisions within approved controls.', 'Record application and policy outcomes separately from advisor handoff.', 'Apply the agreed pause, closure and revival rules.', 'Use only permitted customer, policy and servicing data.', 'Calculate agreed measures without counting a handoff as a sale.'][i] }; }) : [], ['doc-asia-brd', 'doc-jp-journeys']);
    add('data', 'Data and integration contracts', hasReference ? ['Proposed records include leads, source/campaign attribution, customer identity, channel and purpose permission, engagement events, qualification decisions, advisor allocation, review gates, applications, policy outcomes and audit history. The physical ER model is approved in Data Design. Confirm field meanings, identifiers and update contracts before connecting systems.'] : [], decisions(['brd-data','brd-duplicates']), ['doc-asia-brd', 'doc-jp-schema']);
    add('channels', 'Contact timing and follow-up', hasReference ? ['Japan must confirm the permitted channels and the rules for each purpose: contact window, time zone, frequency, stop events and resumption. A proposed POC schedule is not an approved market schedule. Withdrawal, customer replies, advisor ownership and application outcomes must be considered before another contact is queued.'] : [], decisions(['brd-permission','brd-follow-up']), ['doc-validation-request', 'doc-jp-consent']);
    add('consent', 'Human review and AI boundaries', hasReference ? ['Unknown or withdrawn permission cannot authorise a message. Confirm the raw field dictionary; the older POC opt_in flag behaves as suppression in its send path. Earlier POC gates cover content, uncertain routing, dormant campaigns, handoff and near-threshold scores. Japan decides which remain per action or use pre-approved journeys.'] : [], decisions(['brd-gates']), ['doc-jp-consent', 'doc-validation-request']);
    add('handoff', 'Qualification, advisor handoff and policy outcomes', hasReference ? ['Choose whether to consume an existing score or authorise recalculation. The POC’s configurable 0–1 scores do not establish a universal 80-point threshold. Advisor receipt, application submitted, accepted and policy sold are separate business states.'] : [], decisions(['brd-readiness','brd-outcome-reporting']), ['doc-jp-journeys', 'doc-jp-workshop']);
    add('tests', 'Acceptance and evidence', hasReference ? ['Verify uncertain-identity handling, permission withdrawal, required review gates, contact limits, routing, application feedback, existing-customer triggers and attribution. The sample acceptance document contains proposed checks, not completed tests. Capture pass/fail results and evidence against the implemented version.'] : [], [], ['doc-jp-uat']);
    var workingBasis = {
      'brd-entry': 'Current acquisition channels remain unconfirmed; no additional entry channel is assumed.',
      'brd-data': 'Use local or synthetic test records. Do not assume access to production source, customer or policy systems.',
      'brd-permission': 'Hold contact when purpose/channel permission is unknown or withdrawn; confirm raw field meanings before interpreting permission.',
      'brd-gates': 'Current automation and required human approvals remain unconfirmed; no additional automated authority is assumed.',
      'brd-customer': 'Existing-customer process differences and journeys remain unconfirmed; do not assume the same route as new prospects.',
      'brd-measures': 'Current reporting measures and definitions remain unconfirmed; no baseline or target is assumed.',
      'brd-readiness': 'Advisor handoff criteria remain unconfirmed; no readiness threshold is assumed.',
      'brd-allocation': 'Advisor allocation, ownership and response expectations remain unconfirmed.',
      'brd-follow-up': 'Follow-up, stop and re-contact rules remain unconfirmed; no contact schedule is assumed.',
      'brd-duplicates': 'Duplicate matching and conflict resolution remain unconfirmed; uncertain matches need review.',
      'brd-outcome-reporting': 'The source, timing and linkage of application and policy updates remain unconfirmed.',
      'brd-process-gaps': 'Manual tasks, process delays and exceptions remain unconfirmed; no improvement target is assumed.'
    };
    questions.forEach(function (q) { if (!response(q.id)) {
      var record = answers.find(function (x) { return x.id === q.id; });
      if (record && H.clarificationOmitted(record)) return;
      assumptions.push({ id: q.id, label: q.topic, reason: record && record.status === 'skipped' ? 'No answer was supplied.' : 'A clear Japan response has not been recorded.', workingBasis: workingBasis[q.id], impact: q.text });
    } });
    add('references', 'Source basis', hasReference ? ['The supplied Asia BRD and market-validation documents are drafts. The validation approach is internal guidance for the coordinating team. Derived Japan samples summarise these drafts and observed POC behaviour; they do not establish market approval.'] : [], sources.map(function (s) { return { title: A.document(s.docId) ? A.document(s.docId).name : s.name, text: A.document(s.docId) ? A.document(s.docId).original ? 'Supplied original document; wording retained.' : 'Derived working sample for review.' : String(s.text || 'File attached; text preview unavailable.').slice(0, 2000) }; }), []);
    return { title: 'Overall understanding', summary: overview, sections: sections, assumptions: assumptions, decisions: [] };
  };

  var reqs = [
    ['Capture and identify leads', 'capture', 'Capture enquiries with source, campaign and agent references. Resolve customer identity using the approved identifiers; preserve source records and hold uncertain matches for review.', 'Repeated source events are processed once. Uncertain identity does not merge two people automatically, and both source references remain available.', 's4', [
      'Each source can provide an event ID that stays the same when an enquiry is sent again.',
      'The market can confirm which customer identifiers the system may use to match records.'
    ]],
    ['Check contact permission', 'consent', 'Check current permission for the intended purpose and channel before contact. Preserve the source value and interpretation; apply withdrawal updates to queued messages.', 'Missing, conflicting or withdrawn permission blocks sending and records a reason. A withdrawal prevents a previously queued message from being delivered.', 's9', [
      'The permission source can provide the current consent status for each supported purpose and channel.'
    ]],
    ['Assign the appropriate journey', 'routing', 'Select the approved prospect or customer journey using confirmed business attributes. Record the rule version and route uncertain or unsupported cases for review.', 'A permitted case receives one current assignment. Missing attributes produce a review state rather than an invented segment or default consent.', 's6'],
    ['Apply contact windows and stop rules', 'nurture', 'Schedule contact according to approved channel limits, local time zone and scenario cadence. Stop or pause when consent, reply, ownership or application status requires it.', 'A message outside its allowed window is held. A stop event cancels pending follow-ups; retrying the event does not send duplicates.', 's9'],
    ['Qualify and explain lead priority', 'priority', 'Use the approved scoring source or calculation contract. Record scale, inputs, reasons and version; escalate uncertain and near-threshold decisions when required.', 'Supplied scores remain unchanged unless recalculation is authorised. The recorded decision shows its evidence and handles missing or unsupported scores explicitly.', 's7'],
    ['Allocate and hand off to an advisor', 'handoff', 'Apply approved ownership, eligibility, queue and capacity rules. Send a traceable handoff summary and record acknowledgement, reassignment and failure independently of policy outcomes.', 'Retrying a handoff does not create a duplicate. An unacknowledged handoff remains visible for follow-up; it does not set policy status to sold.', 's5', [
      'The advisor queue can provide a handoff reference that staff can use to follow up on an assignment.'
    ]],
    ['Pause, close and reactivate leads', 'nurture', 'Apply agreed inactivity, non-conversion and revival rules. Require valid permission and any campaign review before restarting contact.', 'A closed or withdrawn case is excluded from routine messages. An approved revival retains its prior history and respects contact limits.', 's5'],
    ['Record decisions and outcome history', 'audit', 'Record source evidence, rule version, agent actions, human decisions and outcome changes with actor and time. Keep generated proposals distinguishable from confirmed market rules.', 'A reviewer can reconstruct a contact, hold, routing or outcome decision. A revised rule does not rewrite historical decisions.', 's9'],
    ['Authentication and secure access', 'auth', 'Provide sign-in, sign-out, session expiry and role-based access. Account creation, recovery and identity-provider integration follow the approved access policy.', 'Unauthenticated requests are rejected. Signing out ends the session, and a user cannot read or change data outside their permitted role.', 's10'],
    ['Track digital entry and attribution', 'capture', 'Record permitted acquisition, campaign, direct and agent-led references without overwriting existing ownership. Track anonymous-to-known transitions only through approved identifiers.', 'A lead retains its source and agent attribution through application and sale. Missing attribution is reported as unknown rather than fabricated.', 's4'],
    ['Track applications and policy outcomes', 'handoff', 'Receive authoritative proposal, application, acceptance, decline, withdrawal and policy-sale updates. Retain source event identifiers and permitted policy references.', 'Repeated outcome events update the same application once. Advisor handoff, application submitted and policy sold remain separate states.', 's5'],
    ['Support existing-customer journeys', 'routing', 'Use approved renewal, retention, upsell, cross-sell, referral or reactivation triggers with permitted customer, policy and servicing data.', 'An excluded or unpermitted trigger cannot initiate contact. An applicable trigger records the journey, data purpose and current permission decision.', 's6'],
    ['Control messages and AI actions', 'consent', 'Enforce the market-approved review gates for content, uncertain routing, dormant campaigns and handoff. Keep regulated advice and acceptance under approved controls.', 'An action awaiting required review cannot execute. Approval and rejection retain actor, time and exact version; a rejected version cannot be sent.', 's9'],
    ['Measure the full business funnel', 'audit', 'Calculate the approved lead, qualification, contact, appointment, application and policy-sale measures, including reporting windows, attribution and exclusions.', 'A repeated event does not inflate counts. Reports distinguish missing outcomes from zero outcomes and do not count advisor handoff as a sale.', 's11']
  ].map(function (r, i) { return { id: 'REQ-' + String(i + 1).padStart(2, '0'), title: r[0], flowStage: r[1], statement: r[2], acceptance: r[3], assumptions: r[5], dependencies: i ? ['REQ-01'] : [], cites: [ref('doc-asia-brd', r[4]), ref('doc-validation-request', i === 8 ? 's9' : 's6')], rewrite: { statement: r[2], acceptance: r[3] } }; });
  C.requirements.summary = { body: C.context.lead, facts: [{ label: 'Basis', value: 'Draft Asia BRD and Japan market responses' }, { label: 'Outcome', value: 'Lead to application and policy sale' }, { label: 'Controls', value: 'Permission, human review and traceable decisions' }], cites: [ref('doc-asia-brd', 's1')] };
  // Authentication is added by the existing scope helper, retaining the user's explicit access decision and detailed criteria.
  C.requirements.items = reqs.filter(function (r) { return r.id !== 'REQ-09'; });
  C.requirements.questions = []; C.requirements.assumptions = []; C.requirements.revisions = [];
  C.requirements.measures = []; C.requirements.whatToCheck = ['Confirm the first Japan release against the recorded clarification answers.', 'Review each requirement’s expected outcome and acceptance criteria.'];
  C.requirements.nonFunctional = [
    { id: 'NFR-01', title: 'Access and privacy', text: 'Enforce approved roles, permitted data use, masking, retention and residency. Keep secrets out of logs and exported evidence.' },
    { id: 'NFR-02', title: 'Reliability', text: 'Process repeated source events safely, record failed delivery or handoff and support bounded retries without duplicate customer actions.' },
    { id: 'NFR-03', title: 'Performance', text: 'Measure ingestion, decision, contact and handoff latency. Japan must confirm load assumptions and service targets before performance acceptance.' }
  ];

  var plan = C.plan;
  plan.requirements = reqs.map(function (r) { return { id: r.id, title: r.title }; });
  plan.capabilities = reqs.map(function (r, i) { return { id: 'cap-brd-' + i, flow: r.flowStage, icon: 'check-circle', title: r.title, body: r.statement, reqs: [r.id], phase: i < 2 ? 2 : 3, scenarios: ['BRD-' + (i + 1)] }; });
  var acceptanceExamples = [
    ['Repeated source event is processed once', 'Source event E-001 already created a lead with a confirmed customer identifier', 'The same source event is received again', 'No second lead or source event is created, and the original source and agent references remain available'],
    ['Withdrawal cancels queued contact', 'A permitted test customer has a queued message for a specific channel and purpose', 'Permission is withdrawn before dispatch', 'The message is cancelled, no delivery is attempted, and the withdrawal reason is recorded'],
    ['Uncertain routing goes to review', 'A test lead is missing an attribute required by the approved journey rule', 'Journey assignment is evaluated', 'The lead is held for review with the missing attribute identified; no default permission or unsupported segment is invented'],
    ['A message outside its window is held', 'A test message is due outside the configured local contact window', 'The scheduler evaluates the pending message', 'The message is held until the next permitted window, subject to a fresh permission and stop-event check'],
    ['A supplied score is not silently recalculated', 'The approved contract supplies a test score and does not authorise recalculation', 'A new engagement event is received', 'The supplied score and its source version remain unchanged; the engagement event is retained separately'],
    ['A retried handoff does not duplicate allocation', 'Handoff H-001 is already recorded for a test lead and advisor queue', 'The same handoff request is retried', 'There is one handoff record and one allocation; acknowledgement is tracked without setting policy status to sold'],
    ['A withdrawn lead cannot enter revival contact', 'A dormant test lead has withdrawn permission for the proposed revival channel', 'A revival campaign selects eligible leads', 'No message is queued for the withdrawn lead, and the exclusion reason is visible'],
    ['Rule changes preserve historical decisions', 'A completed test decision records rule version R1 and its evidence', 'A new rule version R2 is published', 'The original decision still refers to R1; later decisions can refer to R2 without rewriting history'],
    ['Sign-out removes protected access', 'A test user has signed in and can open the lead workspace', 'The user signs out and retries a protected API operation with the old session', 'Protected access is rejected and the frontend returns to sign-in without revealing lead details'],
    ['Attribution survives application updates', 'An enquiry records an approved campaign reference and introducing agent', 'The enquiry progresses to application and receives an authoritative policy outcome', 'The original campaign and agent references remain linked; missing attribution is reported as unknown'],
    ['A repeated policy event is counted once', 'Application A-001 has an authoritative policy-sale event P-001', 'The same policy event is delivered again', 'The application retains one sale outcome with the authoritative reference and effective time'],
    ['An approved renewal trigger creates one next action', 'An existing test customer meets an approved renewal trigger and has the required permitted data and channel permission', 'The trigger event is processed twice', 'One next action is created with its trigger, journey and permission decision; duplicate processing creates no second contact'],
    ['Rejected content cannot be sent', 'Message version M1 requires human review and the reviewer rejects it', 'The sending step attempts to dispatch M1', 'Sending is blocked and the rejection remains linked to the reviewer, time and exact message version'],
    ['Advisor handoff is not reported as policy sale', 'A test lead has an acknowledged handoff but no authoritative policy-sale event', 'The full-funnel report is generated', 'The handoff is reported in its own stage; no policy sale is inferred, and unavailable outcome feedback remains explicit']
  ];
  plan.scenarios = reqs.map(function (r, i) { var example = acceptanceExamples[i]; return { id: 'BRD-' + (i + 1), req: r.id, type: i === 1 || i === 12 ? 'compliance' : 'happy', title: example[0], given: example[1], when: example[2], then: example[3], data: 'ER-aligned synthetic records; no production customer data' }; });
  var taskScope = [
    ['Authentication, access control and audit foundation', [9, 8], [], 'coding'],
    ['ER schema, source contracts and test-data validation', [1, 2, 11, 12], ['T-01'], 'coding'],
    ['Lead capture, identity and source attribution', [1, 10], ['T-02'], 'coding'],
    ['Purpose/channel permission and withdrawal', [2], ['T-02'], 'coding'],
    ['Prospect and existing-customer journey routing', [3, 12], ['T-03'], 'coding'],
    ['Contact scheduling, stopping and dormancy', [4, 7], ['T-04', 'T-05'], 'coding'],
    ['Qualification and approved scoring adapter', [5], ['T-03'], 'coding'],
    ['Advisor allocation, receipt and reassignment', [6], ['T-05', 'T-07'], 'coding'],
    ['Application and policy-outcome feedback', [11], ['T-08'], 'coding'],
    ['Human review gates and controlled AI actions', [13], ['T-04', 'T-05'], 'coding'],
    ['Full-funnel measures and attribution reports', [14, 10], ['T-09'], 'coding'],
    ['Advisor workspace and review interactions', [9, 6, 13], ['T-08', 'T-10'], 'frontend'],
    ['Application regression and case-level evidence', [], ['T-06', 'T-09', 'T-11', 'T-12'], 'testing'],
    ['Repository, documents and business UAT handover', [], ['T-13'], 'testing']
  ];
  var implementationSteps = [
    ['Connect the existing sign-in, sign-out and current-user contracts; reuse their session and password handling.', 'Enforce role checks on protected API operations and screens, including expired or revoked sessions.', 'Add decision records with actor, time and version; redact secrets and unnecessary personal fields.'],
    ['Create migrations for the approved ER records and relationships, keeping permission, application and policy outcomes separate.', 'Define typed source contracts with explicit unknown values, source identifiers and event timestamps.', 'Validate generated or uploaded test tables for types, uniqueness and foreign-key integrity before loading.'],
    ['Implement the selected source adapters with event identifiers and source/campaign/agent attribution.', 'Resolve trusted customer identifiers transactionally; keep ambiguous candidates in a review state.', 'Handle repeat and malformed events without duplicate people or lost source references.'],
    ['Persist channel, purpose, source value, interpretation and effective time for each permission event.', 'Recheck permission when scheduling and dispatching; cancel queued contact after withdrawal.', 'Test unknown, conflicting, delayed and repeated withdrawal events without inventing an opt-in interpretation.'],
    ['Represent approved prospect and customer journey rules as versioned configuration.', 'Evaluate only permitted customer attributes and approved trigger events.', 'Create one current assignment; route uncertain or unsupported cases to review with the reason and evidence.'],
    ['Implement time-zone-aware scheduling from the approved scenario limits and contact windows.', 'Consume reply, withdrawal, advisor-ownership and application outcomes as pause or stop events.', 'Apply approved dormant/revival rules; retain history and prevent repeated events from producing duplicate messages.'],
    ['Implement the approved score adapter, retaining its scale, source, version and explanation.', 'If recalculation is authorised, use only the approved event inputs and calculation contract.', 'Keep missing scores and near-threshold cases explicit; send them to the required review gate.'],
    ['Evaluate approved advisor ownership, queue, eligibility and capacity rules.', 'Persist an idempotent handoff, acknowledgement and reassignment history.', 'Expose failed or unacknowledged handoffs; do not convert them into application or policy-sale events.'],
    ['Consume authoritative application and policy-outcome events with stable identifiers.', 'Map submitted, accepted, declined, withdrawn and sold states using the approved status dictionary.', 'Handle repeated or out-of-order events without overwriting attribution or inflating sale counts.'],
    ['Persist gate type, reviewed artifact version, reviewer decision, time and reason.', 'Enforce required content, routing, dormant-campaign and handoff decisions before execution.', 'Hold rejected or superseded versions; constrain AI inputs, outputs and tool actions to approved purposes.'],
    ['Implement the agreed funnel definitions, reporting windows, exclusions and attribution.', 'Aggregate only permitted records and distinguish missing feedback from zero outcomes.', 'Provide drill-down evidence for counts; ensure an advisor handoff is never counted as a policy sale.'],
    ['Build the approved lead queue, lead detail, ownership and human-review screens.', 'Connect to the existing typed API and session handling; preserve draft edits and show loading and error states.', 'Verify role restrictions, keyboard use, responsive layouts and version-specific review decisions.'],
    ['Run the approved cases against the integrated frontend, backend and ER-aligned test dataset.', 'Capture case identifier, expected and actual result, pass/fail/blocked status and evidence for the tested version.', 'Fix and retest failures; leave unexecuted business UAT checks explicitly unexecuted.'],
    ['Package frontend and backend source, manifests, migrations, configuration examples and install instructions.', 'Include the approved documents, prototype, dataset manifest, test results and evidence with preview links.', 'Generate the business UAT sheet with expected outcomes and blank actual results; verify archive contents and repository references.']
  ];
  A.japanReference.taskBriefs = {};
  plan.tasks.forEach(function (task, i) {
    var scope = taskScope[i], requirements = scope[1].length ? scope[1].map(function (n) { return reqs[n - 1]; }) : reqs;
    task.reqs = requirements.map(function (r) { return r.id; }); task.deps = scope[2]; task.owner = { type: 'agent', id: scope[3] };
    task.title = scope[0];
    task.checkSuites = [['auth'],['data'],['intake','identity'],['consent'],['routing'],['cadence'],['scoring'],['allocation'],['outcomes'],['reviews','audit'],['analytics'],['workspace'],['evidence','integration'],['handover']][i];
    task.detail = i < 12 ? requirements.map(function (r) { return r.statement; }).join('\n\n') : i === 12 ? 'Execute the approved cases against the exact build. Record pass, fail, blocked and retest evidence.' : 'Package the implemented code, setup guide, design documents, prototype, test evidence and UAT sheet with preview links.';
    task.description = task.detail + '\nAcceptance: ' + (i < 12 ? requirements.map(function (r) { return r.acceptance; }).join('\n') : 'Every delivered artifact identifies the implemented version; unexecuted business UAT checks remain blank.');
    task.scenarios = plan.scenarios.filter(function (s) { return task.reqs.indexOf(s.req) >= 0; }).map(function (s) { return s.id; });
    var checks = i < 12 ? ['Expose the saved state, source references and actionable failure reason through the existing API and relevant screen.', 'Exercise the linked acceptance criteria with permitted test records, including denied access, invalid input and repeated events; retain the actual results.'] : ['Check that every evidence link and preview opens the artifact for the exact delivered version.', 'Verify the documented setup and recovery steps; record incomplete external access or unexecuted UAT without marking it passed.'];
    A.japanReference.taskBriefs[task.id] = { steps: implementationSteps[i].concat(checks),
      libraries: i === 11 ? ['react', 'router', 'validation'] : i >= 12 ? ['unit', 'e2e'] : i === 9 ? ['api', 'validation', 'db', 'graph'] : ['api', 'validation', 'db'],
      outputs: [task.title, 'Requirement-linked acceptance checks and error handling'],
      codeAreas: i === 11 ? ['frontend/src/pages/', 'frontend/src/components/', 'frontend/src/services/'] : i >= 12 ? ['tests/', 'docs/', 'handover/'] : ['backend/core/v1/services/', 'backend/model/database/v1/', 'backend/tests/'] };
  });
  plan.deliverables = [
    { id: 'del-system', icon: 'server', title: 'Application and test data', body: 'Implemented release with generated or uploaded test records validated against the ER model. Production connections require their own access and deployment.', when: 'Build' },
    { id: 'del-code', icon: 'git-branch', title: 'Source repository', body: 'Frontend and backend source, dependency manifests, configuration examples and installation instructions.', when: 'Handover' },
    { id: 'del-evidence', icon: 'shield-check', title: 'Tests and business UAT', body: 'Case-level results and evidence for the tested version, plus a business UAT sheet awaiting actual user execution.', when: 'Application Testing & Handover' }
  ];
  plan.whatToCheck = ['Each requirement has implementation work and acceptance coverage.', 'Dependencies, estimates and proposed technologies need technical review.', 'No real customer messages or unapproved production writes occur during the prototype.'];
  plan.jobSteps.planning = ['Reading approved scope and market responses', 'Linking requirements to implementation work', 'Ordering dependencies', 'Preparing estimates for review', 'Linking acceptance checks'];
  plan.phases[0].summary = 'Isolated environment, ER-aligned test records and configuration';
  plan.phases[3].summary = 'Requirement-level tests, regression and case-level evidence';
  plan.inputs.forEach(function (input) { input.detail = input.id === 'requirements' ? 'Approved release requirements and acceptance criteria' : 'Current approved version'; });

  C.data.sources.forEach(function (s) {
    s.cite = ref('doc-jp-schema', 's1');
    s.owner = null; s.extra = ''; s.fieldCount = 0; s.status = 'described';
    var workbook = { 'src-quote': 'TYecQuoteMst.xlsx', 'src-consult': 'TConsultReq.xlsx', 'src-seminar': 'TSeminarConsultReq.xlsx', 'src-analytics': 'AdobeAnalytics.xlsx' }[s.id];
    if (workbook) { s.system = 'Local POC workbook'; s.table = workbook; }
    if (s.gap) s.gap = 'Confirm the source contract, permitted data and join keys for Japan.';
    Object.keys(s.discovery || {}).forEach(function (key) { s.discovery[key] = { v: 'pending', note: 'Japan confirmation required; the reference pack does not establish production access.' }; });
  });
  C.data.discoveryFacts = [];
  C.data.complianceNote = 'Proposed data design. Confirm source dictionaries, permission meanings and allowed joins against Japan responses.';
  C.data.whatToCheck = ['Confirm the source contracts and permitted fields.', 'Keep uncertain identity, permission and outcome states explicit.'];
  C.data.entities.forEach(function (entity) { entity.fields.forEach(function (f) {
    if (f.provNote) f.provNote = f.prov === 'derived' ? 'Approved Japan transformation required' : 'Source contract requires confirmation';
    if (f.note) f.note = 'Confirm availability and interpretation with Japan';
    if (f.id === 'email') f.required = false;
    if (entity.id === 'priority_score' && f.id === 'score') f.type = 'decimal';
  }); });
  var transforms = {
    'T-IDENTITY': ['Resolve customer identity', 'Use approved identifiers; hold uncertain matches'],
    'T-GENDER': ['Interpret source codes', 'Use the confirmed source dictionary; do not infer 0/1 meanings'],
    'T-AGE': ['Derive approved age bands', 'Use permitted birth-date data and confirmed band boundaries'],
    'T-OPTIN': ['Check purpose and channel permission', 'Interpret the authoritative permission record before sending'],
    'T-ROUTING': ['Assign approved journey', 'Use the confirmed Japan segment and escalation rules'],
    'T-PRIORITY': ['Use approved scoring contract', 'Consume or calculate only as authorised; retain reasons and version'],
    'T-CAMPAIGN': ['Resolve source attribution', 'Use the confirmed campaign reference; preserve unknown codes']
  };
  C.data.map.transforms.forEach(function (t) { t.title = transforms[t.id][0]; t.rule = transforms[t.id][1]; });
  C.data.map.nodes.forEach(function (node) {
    var source = C.data.sources.find(function (s) { return s.id === node.source; });
    if (source) node.subtitle = source.system === 'Local POC workbook' ? 'POC reference · ' + source.table : 'Proposed connection · Japan confirmation required';
    node.fields.forEach(function (f) { if (f.id === 'POWN_SEX') f.label = 'Gender · source code'; });
  });
  C.data.map.mappings.forEach(function (m) {
    m.status = 'suggested'; delete m.confidence;
    m.rationale = 'Proposed field mapping from the POC reference; confirm the source dictionary and permitted use for Japan.';
    if (m.rule) m.rule = 'Use the confirmed Japan transformation; preserve missing or ambiguous values for review.';
    if (m.via && m.via.length) m.samples = [];
  });
  C.data.map.required = [{ field: 'consent.email_opt_in', req: 'REQ-02', why: 'The authoritative purpose/channel permission contract needs Japan confirmation.', ruleLabel: 'Hold contact with unknown permission', ruleResult: 'Contact held until permission is established', ask: questions[4].text }];
  Object.keys(C.data.flow.stages).forEach(function (key) {
    var stage = C.data.flow.stages[key], req = reqs.find(function (r) { return r.flowStage === key; }) || reqs[0];
    stage.does = req.statement; stage.rules = [req.acceptance];
    (stage.cards || []).forEach(function (card, i) { card.title = i ? 'Record decision and next action' : req.title; card.body = i ? 'Retain source evidence, rule version and outcome.' : req.statement; });
  });
  function field(id, label, type, extra) { return Object.assign({ id: id, label: label, type: type }, extra || {}); }
  C.data.entities.find(function (e) { return e.id === 'lead'; }).fields.push(field('customer_id', 'Customer', 'id', { fk: 'customer.customer_id' }));
  [
    { id: 'customer', title: 'Customer identity', icon: 'user', col: 0, fields: [field('customer_id', 'Customer ID', 'id', { pk: true }), field('source_reference', 'Authoritative source reference', 'text'), field('identity_status', 'Identity status', 'code')] },
    { id: 'application', title: 'Application', icon: 'file-text', col: 1, fields: [field('application_id', 'Application ID', 'id', { pk: true }), field('lead_id', 'Lead', 'id', { fk: 'lead.lead_id' }), field('status', 'Application status', 'code'), field('source_event_id', 'Source event', 'text')] },
    { id: 'policy_outcome', title: 'Policy outcome', icon: 'shield-check', col: 2, fields: [field('policy_id', 'Policy reference', 'id', { pk: true }), field('application_id', 'Application', 'id', { fk: 'application.application_id' }), field('status', 'Policy status', 'code'), field('effective_at', 'Effective time', 'time')] },
    { id: 'review_decision', title: 'Human review', icon: 'check-circle', col: 2, fields: [field('decision_id', 'Decision ID', 'id', { pk: true }), field('lead_id', 'Lead', 'id', { fk: 'lead.lead_id' }), field('gate', 'Review gate', 'code'), field('decision', 'Decision', 'code'), field('version', 'Reviewed version', 'text'), field('decided_at', 'Decision time', 'time')] }
  ].forEach(function (entity) { C.data.entities.push(entity); });
  [['lead.customer_id', 'customer.customer_id', 'Customer identity may be linked to several enquiries'], ['application.lead_id', 'lead.lead_id', 'A lead can have application records'], ['policy_outcome.application_id', 'application.application_id', 'An application has distinct policy outcomes'], ['review_decision.lead_id', 'lead.lead_id', 'A lead retains its human review decisions']].forEach(function (r) { C.data.relations.push({ from: r[0], to: r[1], card: 'many-one', label: r[2] }); });
  C.data.map.targetOrder = C.data.entities.map(function (e) { return e.id; });
  C.design.requirements = plan.requirements;
  Object.keys(C.design.parts).forEach(function (key) {
    var part = C.design.parts[key];
    var req = reqs.find(function (r) { return (part.reqs || []).indexOf(r.id) >= 0; });
    ['body', 'description', 'detail', 'note', 'what'].forEach(function (field) { if (part[field]) part[field] = req ? req.statement : 'Proposed component; confirm its contract, permitted inputs and operating rules for Japan.'; });
    if (part.sub) part.sub = req ? req.title : 'Proposed connection · Japan validation required';
    if (part.controls) part.controls = req ? [req.acceptance] : ['Connection and permitted use require confirmation'];
    part.questions = [];
    if (part.cite) part.cite = ref('doc-asia-brd', 's10');
  });
  ['ai-rag','ai-vector','ai-corpus'].forEach(function (id) { delete C.design.parts[id]; });
  C.design.stageControls = { capture: 'Trusted identifiers and uncertain-match review', consent: 'Purpose/channel permission', routing: 'Japan-approved journey rules', nurture: 'Confirmed timing and stop rules', priority: 'Approved score source and scale', handoff: 'Advisor receipt, application and policy outcomes' };
  C.design.whatToCheck = ['Review proposed infrastructure and AI contracts against the Japan scope.', 'Confirm approved inputs, human gates, failure handling and access before connecting production services.'];
  C.design.decisions = [];
  if (C.design.prototype.funnel && C.design.prototype.funnel[3]) C.design.prototype.funnel[3][0] = 'Qualified for review';
})();
