/* AIAE Lead Management — data/assistant.js. Owner: package A3 (Workflow C may refine wording).
 * Ask AIAE content per stage (chat.js reads it; the shell's Ask AIAE drawer and page chats use it):
 *   { <stageKey>: { greeting: fn(ctx) → text (derived from state, never stored), chips: [3–4 questions], intents: [{keywords, reply}] },
 *     common: { intents } }
 * Stage keys: context requirements data design plan build test uat golive monitor + system (System home) + change.
 * Replies are grounded in the system's own data (sys.metrics, gates, approvers, market rules) and never approve anything:
 * chat.reply refuses approval requests and links to the decision bar. AIAE speaks as "I". Laws are never stated as fact.
 * Data file: only registration helpers here; everything else is read lazily when a reply is built. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  /* ---------------------------------------------------------------- helpers (run at reply time) */
  function sys(ctx) { return (ctx && ctx.sys) || null; }
  function M(ctx) { var s = sys(ctx); return (s && s.metrics) || {}; }
  function mk(ctx) { var s = sys(ctx); return (s && AIAE.market(s.market)) || {}; }
  function isJP(ctx) { var s = sys(ctx); return !s || s.market !== 'IN'; }
  function label(ctx, key) { var s = sys(ctx); return AIAE.stageLabel(key, s && s.market); }
  function info(ctx, key) { try { return AIAE.lifecycle.stage(sys(ctx), key); } catch (e) { return null; } }
  function overall(ctx) { try { return AIAE.lifecycle.progress(sys(ctx)).overallPct; } catch (e) { return 0; } }
  function next(ctx) { try { return AIAE.lifecycle.nextStep(sys(ctx), ctx.user); } catch (e) { return null; } }
  function gate(ctx, key) { var s = sys(ctx); return s && s.gates ? s.gates[key] || null : null; }
  function person(id) { var p = AIAE.person(id); return p ? p.name : 'someone'; }
  function approvers(ctx, gateKey) {
    var s = sys(ctx);
    if (!s || !gateKey) return '';
    try {
      return AIAE.lifecycle.approversFor(s, gateKey).map(function (a) {
        return a.people.map(function (p) { return p.name; }).join(' and ') + ' (' + a.roleLabel + ')';
      }).join(' and ');
    } catch (e) { return ''; }
  }
  function stageGate(key) { var st = AIAE.stage(key); return st ? st.gate : null; }
  function nextLink(ctx) {
    var n = next(ctx);
    return n && n.href ? { label: 'Go to the next step', href: n.href } : null;
  }
  function plural(n, w) { return AIAE.util.plural(n, w); }
  function contextFindings(ctx) {
    var s = sys(ctx), c = s.context || {}, content = AIAE.content(s, 'context');
    if ((c.clarifications || []).some(function (q) { return q.status === 'pending'; })) return 'Your files are attached. Complete the clarification questions before document reading starts.';
    if ((c.sources || []).some(function (source) { return source.status !== 'read' && source.status !== 'unreadable'; })) return 'Document reading is not complete. Findings appear in Understanding when it finishes.';
    var count = (content.topics || []).reduce(function (n, t) { return n + t.facts.length; }, 0);
    return 'Understanding contains ' + plural(count, 'statement') + ' across ' + plural((content.topics || []).length, 'topic') + '. Source links and assumptions are shown there; proposed rules still need approval.';
  }
  /* Greeting wrapper: handles locked / approved stages the same way everywhere; body(ctx, info) words the rest. */
  function greet(stageKey, body) {
    return function (ctx) {
      var s = sys(ctx);
      if (!s) return 'Hi, I\'m AIAE. Open a lead management system and I can answer questions about it.';
      var i = info(ctx, stageKey);
      if (i && i.status === 'locked') {
        return 'This stage is locked for now. ' + ((i.blockers && i.blockers[0]) || '') + ' I can explain what happens here and what you will need to check.';
      }
      var g = gate(ctx, stageGate(stageKey));
      if (i && i.status === 'done' && g && g.approvedBy) {
        return label(ctx, stageKey) + ' was approved by ' + person(g.approvedBy) + ' on ' + AIAE.util.fmtDate(g.approvedAt, s.market) + ' (Version ' + (g.version || 1) + '). ' + body(ctx, i, true);
      }
      return body(ctx, i, false);
    };
  }

  /* ---------------------------------------------------------------- common intents (every stage) */
  var COMMON = [
    {
      keywords: ['what next', 'what\'s next', 'next step', 'what should i do', 'what do i do', 'where do i start'],
      reply: function (ctx) {
        var n = next(ctx);
        if (!n) return 'Open a lead management system and I can tell you the next step.';
        return { text: 'Your next step for {system}: ' + n.label + '. ' + (n.humanOwned ? 'A person owns this step' + (n.ownerRoleLabel ? ' (' + n.ownerRoleLabel + ')' : '') + '.' : 'AIAE can do this step.'), links: nextLink(ctx) ? [nextLink(ctx)] : [] };
      }
    },
    {
      keywords: ['who approves', 'who signs', 'approver', 'who has to', 'who needs to', 'who decides'],
      reply: function (ctx) {
        var key = ctx.stage || 'context';
        var g = stageGate(key);
        var who = approvers(ctx, g);
        if (!who) return 'This part has no approval of its own. Each stage ends with an approval by a named person, recorded in the decision bar.';
        return 'The ' + label(ctx, key) + ' approval is recorded by ' + who + ' in the decision bar at the bottom of the page. I can\'t approve anything myself.';
      }
    },
    {
      keywords: ['progress', 'how far', 'percent', '% ', 'complete', 'how long'],
      reply: function (ctx) {
        var s = sys(ctx);
        if (!s) return 'Open a lead management system to see its progress.';
        var key = ctx.stage;
        var i = key && key !== 'monitor' ? info(ctx, key) : null;
        var stagePart = i && typeof i.pct === 'number' ? label(ctx, key) + ' is at ' + i.pct + '%. ' : '';
        return stagePart + '{system} is ' + overall(ctx) + '% complete overall. A stage shows at most 90% until a named person approves it.';
      }
    },
    {
      keywords: ['where did', 'where does', 'source', 'came from', 'come from', 'citation', 'cite', 'evidence for'],
      reply: 'Every fact I use links back to where it came from: a "From document" chip opens the exact section of the file, "Confirmed by you" points to your answer, and "Assumption" means nobody has confirmed it yet. Select a chip to see the source.'
    },
    {
      keywords: ['opt-in', 'opt in', 'optin', 'opt_in', 'consent', 'permission to contact', 'do not contact', 'dnd'],
      reply: function (ctx) {
        if (isJP(ctx)) return 'Japan must confirm the authoritative permission source and its values for each purpose and channel. Unknown or withdrawn permission cannot authorise contact. The older POC uses its opt_in flag to suppress sending; do not assume that a raw value of 1 means permission. See the contact-permission question and its sources.';
        return 'In India, a lead is contacted only with valid consent for that channel, and the do-not-contact list is checked before every message. India data protection and telemarketing rules are a sample reference here: confirm with Compliance.';
      }
    },
    {
      keywords: ['quiet hour', 'night', 'contact window', 'send time', 'what time', '21:00', '20:00', '08:00'],
      reply: function (ctx) {
        if (isJP(ctx)) return 'Contact windows, time zone, intervals, limits and stop events need Japan confirmation. The BRD does not approve one universal schedule. The older POC configuration is reference material; record the intended Japan rules in Clarification questions.';
        return 'The proposed contact window is 09:00 to 21:00 IST, so no messages are sent outside it. Your workshop notes said no WhatsApp after 20:00, so I asked you to confirm the WhatsApp cut-off. It stays marked "(proposed)" until Compliance confirms it.';
      }
    },
    {
      keywords: ['line', 'sms', 'whatsapp', 'channel', 'chatbot'],
      reply: function (ctx) {
        if (isJP(ctx)) return 'Confirm the channels Japan wants in the first release and the permitted purpose, consent source and sending service for each. The POC demonstrates local message flows; it does not establish a live Adobe, CRM or other production connection.';
        return 'India uses email, SMS and WhatsApp. WhatsApp sends approved template messages only; there are no chatbots.';
      }
    },
    {
      keywords: ['score', 'priority', 'intent', 'ranking', 'handoff at', 'hand off at'],
      reply: function (ctx) {
        var d = (mk(ctx).defaults || {});
        if (isJP(ctx)) return 'Japan must confirm whether an existing score is supplied or recalculation is authorised, its scale and inputs, qualification rules and advisor handoff conditions. The older POC has configurable scores on a 0–1 scale. The regional BRD does not set a universal score of 80. Advisor handoff is separate from policy sale.';
        return 'Each lead gets a priority score (rule-based) from clear signals such as email clicks and consultation page visits. Leads reaching ' + (d.handoffScore || 80) + ' are handed to an advisor with a summary (proposed threshold). There is no machine-learning model.';
      }
    },
    {
      keywords: ['sample data', 'real customer', 'customer data', 'real data', 'live customer', 'is this real', 'production'],
      reply: function (ctx) {
        return 'Everything here uses sample data. Nothing connects to MetLife systems or customers.' + (isJP(ctx) ? ' The Japan POC never connects to live customers.' : ' India live use starts only after the pilot decision and the release approval.');
      }
    },
    {
      keywords: ['roll back', 'rollback', 'undo the release', 'go back to version', 'previous version'],
      reply: 'Every release keeps the previous version ready. Returning to Version 1 is one action on the release page, and it is recorded with who did it and when.'
    },
    {
      keywords: ['change', 'wrong', 'different', 'fix this', 'correct this', 'edit'],
      reply: function (ctx) {
        var key = ctx.stage;
        var st = key && AIAE.stage(key);
        var link = st && sys(ctx) ? { label: 'Open ' + label(ctx, key), href: AIAE.nav.stageHref(sys(ctx), key) } : null;
        return { text: 'To change something, use "Request changes" or "Correct this" on the page and say what is wrong and what you want instead. I come back with a revised draft for you to compare. If the item was already approved, you will see exactly which later approvals would be cleared before anything changes.', links: link ? [link] : [] };
      }
    },
    {
      keywords: ['what is', 'what\'s a', 'what does', 'meaning of', 'what are', 'define', 'explain'],
      reply: function (ctx, text) {
        var t = ' ' + String(text || '').toLowerCase().replace(/[^a-z0-9/ -]+/g, ' ') + ' ';
        function keys(term) {
          var base = String(term).toLowerCase().replace(/\(.*?\)/g, ' ').replace(/\s+/g, ' ').trim();
          var out = [base].concat(base.split(' / '));
          var words = base.split(' ');
          if (words.length > 1 && words[words.length - 1].length >= 6) out.push(words[words.length - 1]);
          var par = String(term).match(/\(([^)]+)\)/);
          if (par) out.push(par[1].toLowerCase());
          return out.filter(Boolean);
        }
        var best = null, bestLen = 0;
        (AIAE.registry.glossary || []).forEach(function (g) {
          keys(g.term).forEach(function (k) {
            if (t.indexOf(' ' + k + ' ') !== -1 && k.length > bestLen) { best = g; bestLen = k.length; }
          });
        });
        var hit = best;
        if (hit) return hit.term + ': ' + hit.plain;
        return 'I can explain any term used here. Try "What is a sandbox?" or "What is the context package?", or open Help → Glossary for the full list.';
      }
    }
  ];

  /* ---------------------------------------------------------------- stages */
  AIAE.defineAssistant({
    common: { intents: COMMON },

    system: {
      greeting: function (ctx) {
        var s = sys(ctx);
        if (!s) return 'Hi, I\'m AIAE.';
        var n = next(ctx);
        if (s.status === 'in-use') return '{system} is in use (' + (mk(ctx).monitoringChip || 'monitoring') + '). I can summarise how it is doing, explain a suggestion, or tell you what a change would involve.';
        return '{system} is ' + overall(ctx) + '% complete. ' + (n ? 'Next: ' + n.label + '. ' : '') + 'Ask me what happened so far or what comes next.';
      },
      chips: ['What should I do next?', 'How far along is this system?', 'Where are my documents?', 'Who approves each stage?'],
      intents: [
        { keywords: ['document', 'files', 'inputs', 'uploaded'], reply: 'Your documents, answers and setup are under "Your inputs" in Files, next to everything I created and every conversation. Open Files from the system header.' },
        { keywords: ['each stage', 'all stages', 'stages'], reply: 'Each stage ends with a decision by named people: the Data Owner for the context, the Business Owner for requirements, Business and Data Owners for data, design reviewers for design and the plan, testing approvers for the final evidence, the Deployment Owner and QA lead for the handover, the Deployment Owner and Security Owner for the MetLife UAT deployment, testing approvers for user testing and the Business Owner and Business UAT approver for acceptance. The PR and CI checks in the build pass by themselves; nobody approves code.' }
      ]
    },

    context: {
      greeting: greet('context', function (ctx, i, done) {
        var m = M(ctx), s = sys(ctx), cp = (s && s.checkpoint) || '';
        if (done) return 'Next, I turned the context into requirements for you to check.';
        if (cp === 'setup.created' || cp === 'context.analysing' || cp === 'context.ready') return contextFindings(ctx);
        if (cp === 'context.questions' || cp === 'context.answered') return 'Your clarification answers and discussion stay together here. Remaining questions cover details not yet confirmed.';
        return 'I drafted the context package from your files and answers. Open each document to check it; ' + (approvers(ctx, 'context') || 'the Data Owner') + ' approves the package.';
      }),
      chips: ['What did you find in my files?', 'Which answers are still missing?', 'Why is there a conflict?', 'Who approves the context?'],
      intents: [
        {
          keywords: ['find', 'found', 'my files', 'facts', 'understand', 'read'],
          reply: function (ctx) {
            return contextFindings(ctx);
          }
        },
        {
          keywords: ['missing', 'still need', 'gaps', 'left', 'remaining', 'unanswered'],
          reply: function (ctx) {
            var c = sys(ctx).context || {};
            var pending = (c.clarifications || []).concat(c.questions || []).filter(function (q) { return q.status === 'pending' || q.status === 'skipped'; });
            return pending.length ? plural(pending.length, 'unresolved question') + ' remain in Clarification questions. Skipped answers stay recorded as unknown.' : 'There are no unanswered clarification questions. The context package may still need document review and approval.';
          }
        },
        {
          keywords: ['conflict', 'disagree', 'contradict'],
          reply: function (ctx) {
            var s = sys(ctx), content = AIAE.content(s, 'context');
            var def = (content.questions || []).filter(function (q) { return q.type === 'conflict'; })[0];
            var answer = def && (s.context.questions || []).filter(function (q) { return q.id === def.id; })[0];
            if (answer && answer.status === 'answered' && answer.answer !== 'ask') return 'Your recorded decision is: ' + answer.answerLabel + '. It remains a proposal until the required policy approval.';
            if (isJP(ctx)) return 'Two documents disagree about quiet hours: one says no emails after 21:00 JST, the other says 20:00 JST. I quote both and ask you to choose; until then the rule stays "(proposed)".';
            return 'Two documents disagree about late WhatsApp messages: the contact rules allow 09:00 to 21:00 IST, the workshop notes say no WhatsApp after 20:00. I quote both and ask you to choose; until then the rule stays "(proposed)".';
          }
        },
        { keywords: ['assumption'], reply: 'An assumption is something I inferred but nobody has confirmed. It is marked "Assumption" until you confirm or correct it, and it is listed in the assumptions log in the context package.' },
        { keywords: ['package', 'documents you', 'drafted'], reply: 'The context package is the set of documents I write from your files and answers: a context summary, a source register, a lead journey map, a requirements draft, a data mapping draft and an assumptions log. The Data Owner approves how your inputs are used.' }
      ]
    },

    requirements: {
      greeting: greet('requirements', function (ctx, i, done) {
        var m = M(ctx);
        if (done) return 'Next comes the data design: sources, field mapping and the data model.';
        return 'I turned the approved context into ' + plural(m.requirements || 0, 'requirement') + ', each with a check that proves it works. Ask me where any of them came from, or what to look at before approving.';
      }),
      chips: ['What should I check here?', 'Where does REQ-02 come from?', 'What does approving unlock?', 'How do I ask for a change?'],
      intents: [
        { keywords: ['check', 'look at', 'review'], reply: 'For each requirement, check that the rule matches how you work, its acceptance check can be tested, and its dependencies are correct. Any ambiguity appears inside the affected requirement and can be resolved in this conversation before approval.' },
        { keywords: ['unlock', 'after approv', 'happens next', 'then what'], reply: 'Approving the requirements unlocks the data design: confirming the sources, the field mapping and the data model.' },
        { keywords: ['req-'], reply: 'Every requirement shows its sources as chips. Select a chip to open the document section it came from, or "From your answer" to see the answer you gave.' }
      ]
    },

    data: {
      greeting: greet('data', function (ctx, i, done) {
        if (done) return 'Next is Solution Design: system, infrastructure and AI architecture.';
        return 'This stage shows where your lead data comes from and how each field reaches the new system. Dashed lines are my suggestions; you confirm them. Ask me about any source, field or conflict.';
      }),
      chips: ['Why are some lines dashed?', 'How are source values interpreted?', 'Which data really exists?', 'What does the Data Owner check?'],
      intents: [
        { keywords: ['dashed', 'solid', 'line', 'red'], reply: 'Dashed lines are mappings I suggested, solid lines are confirmed by you, and red lines are conflicts that need a decision. Select a line to see sample values before and after.' },
        { keywords: ['gender', 'm/f', '0/1', 'source values', 'interpreted'], reply: function(ctx) { return isJP(ctx) ? 'Confirm each source field’s dictionary and allowed values before converting it. Preserve raw values and keep ambiguous codes unresolved. The POC inventory is not an approved Japan data contract.' : 'One source stores gender as M/F and another as 0/1. Review the source dictionary before confirming a conversion.'; } },
        { keywords: ['exist', 'discovery', 'linked', 'analytics'], reply: function (ctx) { return isJP(ctx) ? 'The earlier POC provides local workbook and adapter references. Production access, customer and policy feeds, permission values and join keys still need Japan validation. Selecting a proposed source does not prove it is connected.' : 'The discovery panel lists each source, whether it exists, whether we have access and a sample, and whether it links to a lead ID. Gaps are confirmed in India discovery.'; } },
        { keywords: ['data owner', 'protection', 'privacy', 'personal'], reply: function (ctx) { return 'The Data Owner checks how lead, consent, email and handoff records are stored and protected in the ' + (isJP(ctx) ? 'Japan' : 'India') + ' instance. Privacy rules are listed as sample references to confirm with Compliance.'; } }
      ]
    },

    design: {
      greeting: greet('design', function (ctx, i, done) {
        var s = sys(ctx), cp = (s && s.checkpoint) || '';
        if (done) return 'Next, I prepare Test Cases for review against the approved architecture.';
        if (cp === 'design.ready' || cp === 'data.approved') return 'Solution Design prepares system, infrastructure and AI architecture from approved Requirements and Data Design. Test Cases and the Interactive Prototype have separate stages after architecture approval.';
        return 'Review the system, infrastructure and AI architecture and requirement coverage before approving this version.';
      }),
      chips: ['What does each architecture view show?', 'How do I ask for a prototype change?', 'What does the coverage grid check?', 'Who reviews the design?'],
      intents: [
        { keywords: ['view', 'tab', 'architecture'], reply: 'Lead journey shows how one lead moves through the system. System parts shows the building blocks. Connections shows what talks to what. Data & privacy shows where personal data goes. Where it runs shows the environments.' },
        { keywords: ['prototype', 'version', 'screen'], reply: 'Type the change you want in the prototype chat, for example "Sort the advisor queue by priority score". I reply with a plan, make the change and create the next version with a "What changed" list. "Open in a new tab" shows any version.' },
        { keywords: ['coverage', 'grid', 'matrix'], reply: 'The coverage grid checks that every requirement appears in both the architecture and the prototype. A gap blocks the approval and says what is missing.' }
      ]
    },

    cases: {
      greeting:greet('cases',function(){return 'Review the scenarios, inputs and expected outcomes against the approved architecture. The assigned reviewer approves this case-set version before the Interactive Prototype.';}),
      chips:['What comes next?','What is locked after approval?'],
      intents:[{keywords:['next'],reply:'Interactive Prototype follows approved Test Cases. Synthetic Test Data follows the prototype, before Implementation Planning.'},{keywords:['lock','approval'],reply:'Approval preserves expected outcomes for this exact case set. Corrections create a new version with renewed review.'}]
    },
    prototype:{
      greeting:greet('prototype',function(){return 'Explore the connected screens, request changes and approve the current prototype. Synthetic Test Data comes next.';}),
      chips:['What comes next?','How do I request changes?'],
      intents:[{keywords:['next'],reply:'Generate or upload Synthetic Test Data based on the approved ER diagram, preview and validate it, then approve it before Implementation Planning.'},{keywords:['change'],reply:'Use Request changes to record the screen adjustment. Review the updated prototype version before approving it.'}]
    },
    synthetic:{
      greeting:greet('synthetic',function(){return 'Generate records from the approved ER model or upload Excel, CSV or JSON. Preview the tables, validate their constraints and approve the dataset before Implementation Planning.';}),
      chips:['How many records?','Can I upload my data?','What does validation check?'],
      intents:[{keywords:['count','many','records'],reply:'Business tables default to 50 rows, with a minimum of 40. Small authentication or reference tables default to 4 rows. Edit the count and table classification for each ER table.'},{keywords:['upload','own'],reply:'Upload an Excel workbook with a sheet per ER table, a JSON dataset keyed by table name, or a CSV / JSON array for the selected table. The upload creates a new version and still needs validation and approval.'},{keywords:['valid','check'],reply:'Validation checks required values, data types, primary keys, unique values and foreign-key relationships against the current ER model.'}]
    },
    plan: {
      greeting: greet('plan', function (ctx, i, done) {
        var m = M(ctx);
        if (done) return 'Next, I prepare the test sandbox and start the build.';
        if (isJP(ctx)) return 'The implementation plan groups work by requirement, with dependencies, proposed libraries and acceptance checks. Review scenarios and expected results in Test Cases. The scope follows the approved Understanding and recorded Japan decisions.';
        return 'The plan answers two plain questions: what will the system do, and what will you receive? Tests prove each requirement: ' + plural(m.scenarios || 0, 'scenario') + '.';
      }),
      chips: ['What will the system do?', 'What do you need from me?', 'How are the tests written?', 'What happens after approval?'],
      intents: [
        { keywords: ['will the system do', 'capabilit', 'feature'], reply: 'Each capability follows the lead flow: capture, consent check, journey routing, lead management messages, the priority score and the advisor handoff. Every one traces to an approved requirement.' },
        { keywords: ['need from me', 'needs from you', 'waiting for'], reply: 'The "Needs from you" list shows decisions or files the plan is waiting for, such as approved message templates. Each item says who it is waiting for.' },
        { keywords: ['test', 'scenario', 'given'], reply: 'Each test is a situation and an expected result: Given a lead with no opt-in, When the lead management runs, Then no message is sent. Tests run on sample data in the sandbox.' },
        { keywords: ['after approv', 'then what', 'happens next'], reply: 'Approving the Build plan confirms delivery coverage against the locked test cases. Continue to Build readiness. Coding waits for current preview and access checks; it does not start on Plan approval.' }
      ]
    },

    build: {
      greeting:function(){return 'Review the exact Plan-bound candidate: record source snapshots, propose permitted file changes and request an independent code review. Execution checks are unrun; no repository write, merge or deployment is performed here.';},
      chips:['How do source snapshots work?','What changed?','Can I run the checks?'],
      intents:[
        {keywords:['source','baseline','snapshot'],reply:'Record the approved source bytes and reference before proposing a patch. SHA-256 binds the proposal to that snapshot; changed human source blocks stale proposals.'},
        {keywords:['changed','diff','file','code'],reply:'What changed shows the current candidate manifest and before/after proposals. Candidate history preserves earlier versions; independent review does not pass execution checks.'},
        {keywords:['run','check','sandbox','deploy','merge'],reply:'No isolated execution adapter is connected. Planned checks, database verification and deployment remain unrun; local review cannot approve the code gate.'}
      ]
    },

    test: {
      greeting: greet('test', function (ctx, i, done) {
        var m = M(ctx), s = sys(ctx), cp = (s && s.checkpoint) || '';
        if (done) return 'Next, the handover to MetLife.';
        if (cp === 'test.running') return 'Tests are running on ' + (m.sampleLeads || 0) + ' sample leads. Each one is a plain question, such as "Is any email sent without opt-in?".';
        if (cp === 'test.issue') return (m.firstRun ? m.firstRun.passed + ' of ' + m.firstRun.total : 'Most') + ' scenarios passed on the first run. One issue needs your decision; I have a fix ready and will re-run every scenario once a person approves it.';
        return 'All scenarios pass after the fix' + (m.finalRun ? ' (' + m.finalRun.passed + ' of ' + m.finalRun.total + ')' : '') + '. The evidence report links every requirement to its tests and results.';
      }),
      chips: ['Why did a scenario fail?', 'What is the fix?', 'What is in the evidence report?', 'Are real customers involved?'],
      intents: [
        { keywords: ['fail', 'why', 'issue', 'held back'], reply: function (ctx) { return 'Some older sample records store opt-in as "Y" instead of 1, so ' + plural(M(ctx).issueLeads || 0, 'opted-in lead') + ' got no emails. Nothing unsafe happened: no one was emailed without consent.'; } },
        { keywords: ['different fix', 'another fix', 'change fix', 'revise fix'], reply: 'To ask for a different fix, tell me what to adjust (e.g. only accept Y and 1, reject lowercase y, or enforce strict booleans). I prepare Option 2 and keep the safety checks intact. Nothing changes until you approve it.' },
        { keywords: ['fix'], reply: 'The fix reads both "Y" and 1 as opted in, and records which format each lead used. After a person approves it, I re-run every scenario, not just the failed one.' },
        { keywords: ['evidence', 'report'], reply: 'The evidence report shows requirement coverage, results, the issue and how it was fixed, for the exact version tested. It is what the testing approvers review.' }
      ]
    },

    uat: {
      greeting: greet('uat', function (ctx, i, done) {
        if (done) return 'Next, people decide whether to accept the ' + (isJP(ctx) ? 'POC' : 'pilot') + '.';
        return 'MetLife testers run each generated UAT case on MetLife\'s UAT environment and record Pass, Fail or Blocked with feedback. MetLife owns its test records and returns an applicable correction with its case and evidence. Customers are never contacted.';
      }),
      chips: ['Who are the testers?', 'When can user testing be signed off?', 'Are customers contacted?'],
      intents: [
        { keywords: ['tester', 'who test'], reply: function (ctx) { return 'Testers are the named testing approvers for this system: ' + (approvers(ctx, 'uat') || 'the technical and business approvers') + '. Each one has assigned scenarios.'; } },
        { keywords: ['sign off', 'signoff', 'sign-off', 'when can'], reply: 'Sign-off is possible when every case is recorded: passed, or failed with feedback. A blocked case has to be run first. Both the technical and the business approver sign.' },
        { keywords: ['customer', 'contacted'], reply: 'No. The test app uses sample data only and sends nothing to real people.' }
      ]
    },

    golive: {
      greeting: greet('golive', function (ctx, i, done) {
        if (done) return 'The handover is accepted. MetLife now runs its own checks and deploys to its UAT environment.';
        return 'This is the handover to MetLife: the delivery record with PR links and the image digest, the UAT sheet and deployment guide, known limitations, the runbooks and the dev environment cleanup. The Deployment Owner and the QA and UAT lead accept it.';
      }),
      chips: ['What is left before the handover?', 'How does roll-back work?', 'Who accepts the handover?'],
      intents: [
        { keywords: ['left', 'remaining', 'readiness', 'checklist'], reply: 'Each release document has an owner and has to be reviewed. Every one must be reviewed before the handover can be accepted.' },
        { keywords: ['who accepts', 'who approves', 'deployment owner'], reply: function (ctx) { return 'The handover is accepted by ' + (approvers(ctx, 'golive') || 'the Deployment Owner and the QA and UAT lead') + ', in the decision bar on this page.'; } }
      ]
    },

    budget: {greeting:function(){return 'Time and budget management is outside AIAE. Continue from Plan to Build readiness; MetLife owns budgets and schedules.';},chips:[],intents:[]},

    enterprise: {
      greeting: greet('enterprise', function (ctx, i, done) {
        if (done) return 'The UAT deployment is approved, so MetLife testers can run the UAT cases.';
        return 'MetLife leads this stage. It runs its own PR checks and CI build, then deploys the exact approved image digest to its UAT environment. I only record what MetLife confirms.';
      }),
      chips: ['What did MetLife receive?', 'Does AIAE run these checks?', 'Who approves the deployment?'],
      intents: [
        { keywords: ['receive', 'received', 'package', 'digest'], reply: 'The image digest, one pull request per task, the final evidence report and the generated UAT sheet. MetLife deploys that exact digest and never a rebuilt image.' },
        { keywords: ['aiae run', 'does aiae', 'who runs'], reply: 'No. The enterprise PR checks, CI build, scans and the controlled UAT deployment belong to MetLife. AIAE records each step when MetLife confirms it.' },
        { keywords: ['who approves', 'approve'], reply: function (ctx) { return 'The UAT deployment is approved by ' + (approvers(ctx, 'enterprise') || 'the Deployment Owner and the Security Owner') + '.'; } }
      ]
    },

    acceptance: {
      greeting: greet('acceptance', function (ctx, i, done) {
        if (done) return 'The POC is accepted and monitoring is open. Tickets that were in Review are closed.';
        return 'People decide here. Review the final evidence, the UAT results and any defect still on the record, then accept the POC, or defer or reject it with a reason.';
      }),
      chips: ['What happens if we defer?', 'Who closes the tickets?', 'Who decides?'],
      intents: [
        { keywords: ['defer', 'reject'], reply: 'Nothing is accepted and no ticket is closed. The reason is recorded, and only the work that fixes the open defects is authorized until the decision is reopened.' },
        { keywords: ['ticket', 'close'], reply: 'Only a person closes tickets. I move them to Review when their tests pass, and accepting the POC is the decision that closes them.' },
        { keywords: ['who decides', 'approve'], reply: function (ctx) { return 'The POC is accepted by ' + (approvers(ctx, 'acceptance') || 'the Business Owner and the Business UAT approver') + '.'; } }
      ]
    },

    monitor: {
      greeting: function (ctx) {
        var s = sys(ctx);
        if (!s) return 'Pick a system in use and I can summarise how it is doing.';
        if (s.status !== 'in-use') return 'Monitoring starts after the ' + (isJP(ctx) ? 'POC' : 'pilot') + ' is accepted. I can explain what it will show.';
        var f = M(ctx).funnel || [];
        var first = f[0], last = f[f.length - 1];
        return '{system} is in use (' + (mk(ctx).monitoringChip || 'monitoring') + '). ' + (first && last ? first.count.toLocaleString('en-US') + ' leads were captured and ' + last.count.toLocaleString('en-US') + ' were handed to advisors. ' : '') + 'Ask me why leads stall or what I would change.';
      },
      chips: ['How is the system doing?', 'Why did leads drop off?', 'What would you change?'],
      intents: [
        { keywords: ['doing', 'health', 'running'], reply: 'Health shows each step of the lead flow with its delay and safety-rule checks. A step that needs attention is marked, with a suggested fix in plain words first.' },
        { keywords: ['drop', 'stall', 'lost', 'funnel'], reply: function (ctx) { var f = M(ctx).funnel || []; return f.length >= 4 ? 'The biggest step down is between "' + f[2].label + '" and "' + f[3].label + '": most leads keep receiving messages but few reach the handoff score. Campaign performance breaks this down by channel, product and source.' : 'Campaign performance shows where leads move forward and where they stall.'; } },
        { keywords: ['change', 'suggest', 'improve'], reply: 'Each suggestion states its evidence, sample size and confidence. Accepting one starts a change: the current version keeps running while I build and test the next one, and only the Business Owner can approve it.' }
      ]
    },

    change: {
      greeting: function (ctx) {
        var s = sys(ctx);
        var live = s && s.revision ? s.revision.live || 1 : 1;
        return 'Version ' + live + ' keeps running while I build and test Version ' + (live + 1) + '. You will see the results side by side and choose when to release.';
      },
      chips: ['What changes in the next version?', 'Does the current version keep running?', 'Who approves the scope?'],
      intents: [
        { keywords: ['keep running', 'current version', 'still running'], reply: 'Yes. Customers keep getting the current version until the new one is released, and you can roll back at any time.' },
        { keywords: ['what changes', 'scope'], reply: 'The "What changes" panel lists the affected requirement and the flow step, before and after. Nothing else changes.' },
        { keywords: ['approves the scope', 'who approves'], reply: 'The Business Owner approves the scope. Changes to consent or outreach also go to Compliance.' }
      ]
    }
  });
})();
