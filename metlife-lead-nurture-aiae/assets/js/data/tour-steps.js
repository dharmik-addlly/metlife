/* AIAE Lead Nurturing — data/tour-steps.js. India-first demo tour (docs/design/FEEDBACK_ROUND3.md, binding).
 * The tour follows Priya Sharma (Head of Digital Marketing, PNB MetLife India) creating the India Lead Nurturing System
 * ('in-lead-nurturing') in the India · Digital Marketing workspace. Japan is not part of the main tracks.
 * Step shape: {id, chapter, track:['full'] | ['full','short'], oldScreens:[n], page, params, title, narration, notes:[], feedback:[],
 *   highlight:'<data-tour key>', open?:'explorer'|'ask', actions?:[{label, run, data, done}]}.
 * Every one of the 30 old screens is covered (oldScreens). Short track ≈ 20 steps (about 10 minutes).
 * Numbers come from sys.metrics on screen, so narration avoids repeating them. Feedback tags: P = product-owner review,
 * M = meeting notes, R2 = round-2 feedback, R3 = round-3 feedback (India-first). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var HERO = 'in-lead-nurturing';
  var IN = 'ws-in-digital-marketing';
  var FULL = ['full'];
  var SHORT = ['full', 'short'];
  function hero(view, at, extra) {
    var p = { sys: HERO, view: view };
    if (at) p.at = at;
    Object.keys(extra || {}).forEach(function (k) { p[k] = extra[k]; });
    return p;
  }

  AIAE.defineTourSteps([
    /* ---------------------------------------------------------------- 1. Sign in */
    {
      id: 'T01', chapter: 'Sign in', track: SHORT, oldScreens: [1], page: 'index', params: { view: 'sign-in', firstrun: '1' },
      highlight: 'sso-button', title: 'Sign in with MetLife SSO',
      narration: 'Priya Sharma, Head of Digital Marketing at PNB MetLife India, signs in with single sign-on. There are no passwords or email forms, and presenter controls live only in this panel.',
      notes: ['States to show: signing in, no access yet (Request access), session expired.', 'After sign-in Priya goes straight into the India workspace; there is no workspace picker in the main flow.'],
      feedback: ['P2 SSO sign-in', 'R3 Go straight into the India workspace']
    },
    {
      id: 'T02', chapter: 'Sign in', track: FULL, oldScreens: [1], page: 'systems', params: { ws: IN, firstrun: '1', u: '1' },
      highlight: 'workspace-switcher', title: 'Straight into India · Digital Marketing',
      narration: 'Sign-in lands Priya in her home workspace, India · Digital Marketing. The workspace switcher in the app bar is still there for people who work in more than one region.',
      notes: ['Priya is Business Owner, requester, design reviewer and code reviewer in India.', 'India data, rules and approvers never mix with other workspaces.'],
      feedback: ['R3 Drop the workspace picker from the main flow', 'M1 Workspaces per department']
    },

    /* ---------------------------------------------------------------- 2. Start here */
    {
      id: 'T03', chapter: 'Start here', track: SHORT, oldScreens: [1, 2], page: 'systems', params: { ws: IN, firstrun: '1', u: '1' },
      highlight: 'how-it-works', title: 'Start here: there is no system yet',
      narration: 'The India portfolio is empty, so Priya sees the Start here page. It shows, as a picture, what happens next: upload what you have, AIAE confirms what it understood, a chat fills the gaps, the context package is approved, AIAE designs and prototypes, then build, test and release.',
      notes: ['Seven illustrated steps grouped as Discover · Design · Build & release, with a "You approve" marker at each gate.'],
      feedback: ['R3 First screen explains how to create the system', 'R2 Visual first screen when there are no systems']
    },
    {
      id: 'T04', chapter: 'Start here', track: SHORT, oldScreens: [2], page: 'systems', params: { ws: IN, firstrun: '1', u: '1' },
      highlight: 'templates', title: 'One system, many workflows',
      narration: 'Young professional, life event, senior customer, dormant revival, active buyer, face-to-face consultation and web-to-call are workflows inside one India Lead Nurturing System, not separate systems. Priya picks the ones she needs now; adding more later creates a new version.',
      notes: ['"Prepare before you start" sits beside it: bring what you have, anything missing can be added later.', '"Download checklist" saves a plain text file to share with the team.'],
      feedback: ['R3 One system with workflows inside', 'R3 Show the workflows you can include']
    },
    {
      id: 'T05', chapter: 'Start here', track: FULL, oldScreens: [2], page: 'systems', params: { ws: IN, returning: '1', at: 'context.questions' },
      highlight: 'continue-row', title: 'Welcome back: continue where you left off',
      narration: 'Once the system exists, Priya lands on her portfolio with a "Continue where you left off" row that opens the exact step she was on.',
      notes: ['Only this workspace\'s systems appear.'],
      feedback: ['M10 First-time and returning users differ']
    },
    {
      id: 'T06', chapter: 'Start here', track: FULL, oldScreens: [2], page: 'systems', params: { ws: IN, at: 'context.questions' },
      highlight: 'system-card', title: 'The India Lead Nurturing System card',
      narration: 'The card shows the system name, its workflows and channels, the lead flow, overall progress and Priya\'s next step.',
      notes: ['Channels: Email (Adobe Campaign), SMS and WhatsApp template messages.'],
      feedback: ['P3 Lead nurturing systems with descriptive names']
    },

    /* ---------------------------------------------------------------- 3. Create the system */
    {
      id: 'T07', chapter: 'Create the system', track: SHORT, oldScreens: [3], page: 'new-system', params: { step: 'start', template: HERO },
      highlight: 'start-checklist', title: 'What do you have?',
      narration: 'Step 1 is just a system name and a short checklist of what Priya already has: the BRD, meeting notes, the workflows sheet, approved templates, field lists and the consent and DND rules. There are no system-type cards and no market choice; the India workspace already sets the market.',
      notes: ['Each row: upload, or describe it in a sentence. Nothing is marked Required; anything left out can be added later.', '"Use sample documents" fills the checklist with the India sample files.'],
      feedback: ['R3 Remove system-type cards and the market selector', 'R3 Simpler, less busy checklist', 'R3 No warnings after uploading']
    },
    {
      id: 'T08', chapter: 'Create the system', track: SHORT, oldScreens: [3], page: 'new-system', params: { step: 'setup' },
      highlight: 'setup-questions', title: 'Setup: chips, your own words or a document',
      narration: 'The setup follows the discovery questionnaire: lead sources, channels, which workflows to include, products, where ready leads go and the goal. Every question takes chips, a typed answer and an optional document.',
      notes: ['WhatsApp is template messages only.', 'Choosing workflows here decides what Version 1 contains.'],
      feedback: ['R3 Free-text answer for every question', 'R2 Setup follows the discovery questionnaire']
    },
    {
      id: 'T09', chapter: 'Create the system', track: FULL, oldScreens: [3], page: 'new-system', params: { step: 'setup' },
      highlight: 'flow-preview', title: 'The lead flow draws itself',
      narration: 'As Priya answers, the lead flow on the right updates: capture, consent and DND check, workflow routing, nurture on each channel, priority score and handoff.',
      notes: [],
      feedback: ['P4 Show the lead flow early']
    },
    {
      id: 'T10', chapter: 'Create the system', track: FULL, oldScreens: [3], page: 'new-system', params: { step: 'people' },
      highlight: 'approvers', title: 'People and approvals',
      narration: 'Named PNB MetLife people approve each step, pre-filled from the workspace: Priya as Business Owner, Arjun Mehta for data, Neha Iyer for architecture, Rohan Gupta and Kavya Reddy for user testing, Vikram Singh for the pilot release.',
      notes: ['An AI never approves. Every decision records the person, role and version.'],
      feedback: ['P5 Named approvers']
    },
    {
      id: 'T11', chapter: 'Create the system', track: SHORT, oldScreens: [4], page: 'new-system', params: { step: 'repository' },
      highlight: 'repo-card', title: 'Connect the code repository',
      narration: 'The last step connects Azure Repos. AIAE works on its own branch and sends every change for review. Connecting starts AIAE reading the documents.',
      notes: ['GitHub Enterprise shows as not enabled for this instance.'],
      feedback: ['R3 Keep the code repository step']
    },

    /* ---------------------------------------------------------------- 4. Build the context */
    {
      id: 'T12', chapter: 'Build the context', track: FULL, oldScreens: [5], page: 'context', params: hero('analysis', 'context.analysing'),
      highlight: 'analysis-timeline', title: 'AIAE reads every document',
      narration: 'Progress is shown per file, with the facts AIAE found in each: the BRD, the workflows sheet, the consent and DND rules, the field list, the approved templates and the workshop notes.',
      notes: ['Macros are not run and restricted data is removed before reading.'],
      feedback: ['R2 Show the story stage by stage']
    },
    {
      id: 'T13', chapter: 'Build the context', track: SHORT, oldScreens: [5], page: 'context', params: hero('analysis', 'context.ready'),
      highlight: 'understanding', title: 'Here\'s what I understood',
      narration: 'AIAE confirms its understanding before any chat: facts by topic, each with its source and a Verified tick. It found one conflict: the contact rules allow messages until 21:00 IST, but the workshop notes say no WhatsApp after 20:00.',
      notes: ['Priya can mark each fact "Looks right" or "Correct this".', 'Gaps found: one consent flag on the web form, Hindi SMS templates not approved yet.'],
      feedback: ['R3 Keep the understanding screen, in India content', 'R2 Confirm understanding before chat']
    },
    {
      id: 'T14', chapter: 'Build the context', track: FULL, oldScreens: [5], page: 'context', params: hero('analysis', 'context.ready'),
      highlight: 'still-need', title: 'What I still need',
      narration: 'A short list of what else would help, such as the call-centre hours or the pilot KPI baseline. It is a to-do list, not a blocker; Priya can add these now or later.',
      notes: ['The DND list format and the Salesforce queue fields arrived and are ticked off.'],
      feedback: ['R3 Neutral "add later" wording']
    },
    {
      id: 'T15', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('questions', 'context.questions'),
      highlight: 'what-i-found', title: 'The conversation opens centre stage',
      narration: 'When Priya says she has finished uploading, the chat opens and AIAE asks one question at a time, starting with what it found.',
      notes: [],
      feedback: ['R3 Keep the conversation, in India content']
    },
    {
      id: 'T16', chapter: 'Build the context', track: SHORT, oldScreens: [6], page: 'context', params: hero('questions', 'context.questions'),
      highlight: 'question-card', title: 'One question at a time',
      narration: 'Each question shows why it matters and where it came from. Here AIAE asks which workflows Version 1 should include; the others stay ready for Version 2.',
      notes: ['Answers update the context panel straight away.', 'Optional questions can be skipped; AIAE records them as assumptions.'],
      feedback: ['P6 One question at a time', 'R3 System versions as workflows are added']
    },
    {
      id: 'T17', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('questions', 'context.questions'),
      highlight: 'context-panel', title: 'Context so far',
      narration: 'The panel collects what is known: market and languages, workflows, lead sources, consent and contact rules, channels, priority and handoff. Answered items show the answer; open ones link to their question.',
      notes: [],
      feedback: ['P7 See the context build up']
    },
    {
      id: 'T18', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('questions', 'context.questions'), open: 'explorer',
      highlight: 'explorer', title: 'Explorer: inputs, created by AIAE, conversations',
      narration: 'The explorer has Priya\'s inputs, what AIAE has created so far and the conversations. There is no code here; a Code section appears only after the first build.',
      notes: [],
      feedback: ['R2 No code before the build', 'R2 Explorer shows inputs and artifacts']
    },
    {
      id: 'T19', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('questions', 'context.questions'), open: 'ask',
      highlight: 'ask-aiae', title: 'Ask AIAE',
      narration: 'Priya can ask questions any time, for example "Why is WhatsApp different from SMS?". AIAE answers from the documents and never approves anything itself.',
      notes: [],
      feedback: ['P8 Chat assistant on every screen']
    },
    {
      id: 'T20', chapter: 'Build the context', track: SHORT, oldScreens: [7], page: 'context', params: hero('documents', 'context.documents'),
      highlight: 'ai-docs', title: 'The context package',
      narration: 'AIAE drafts six documents: context summary, source register, workflow map, requirements draft (REQ-01 to REQ-10), data mapping draft, and assumptions with open questions.',
      notes: ['Each document lists what it was built from.'],
      feedback: ['R3 Keep the context package, in India content']
    },
    {
      id: 'T21', chapter: 'Build the context', track: FULL, oldScreens: [7], page: 'context', params: hero('documents', 'context.documents', { doc: 'context-summary' }),
      highlight: 'doc-viewer', title: 'Read any document',
      narration: 'The context summary explains the system in plain words, with the WhatsApp 20:00 IST decision marked proposed until Compliance confirms.',
      notes: [],
      feedback: ['P9 Plain-language documents']
    },
    {
      id: 'T22', chapter: 'Build the context', track: FULL, oldScreens: [7], page: 'context', params: hero('documents', 'context.documents'),
      highlight: 'context-gate', title: 'The Data Owner approves',
      narration: 'Arjun Mehta, the Data Owner, approves the context package. Use the demo control to approve as Arjun.',
      notes: [],
      feedback: ['P5 Named approvers'],
      actions: [{ label: 'Approve as Arjun Mehta (Data Owner)', run: 'approve-as', data: { gate: 'context', role: 'dataOwner' }, done: 'Approved as the Data Owner. Requirements are next.' }]
    },

    /* ---------------------------------------------------------------- 5. System home & approvals */
    {
      id: 'T23', chapter: 'System home & approvals', track: FULL, oldScreens: [], page: 'approvals', params: { ws: IN, at: 'context.documents' },
      highlight: 'approvals-list', title: 'Approvals in one place',
      narration: 'Everything waiting for a decision in the India workspace, with the approver, what changed and a link to review it.',
      notes: [],
      feedback: ['R3 Keep people and approvals']
    },
    {
      id: 'T24', chapter: 'System home & approvals', track: SHORT, oldScreens: [5], page: 'system', params: hero('overview', 'context.approved', { returning: '1' }),
      highlight: 'next-step', title: 'System home: your next step',
      narration: 'Opening the system lands on its home page. The top card always says what to do next.',
      notes: [],
      feedback: ['R2 Card-based system home']
    },
    {
      id: 'T25', chapter: 'System home & approvals', track: FULL, oldScreens: [5], page: 'system', params: hero('overview', 'context.approved'),
      highlight: 'story-timeline', title: 'The story so far',
      narration: 'A timeline of what happened: documents added, AIAE\'s understanding, the conversation, the context package and the approval.',
      notes: [],
      feedback: ['R2 Show the story stage by stage']
    },
    {
      id: 'T26', chapter: 'System home & approvals', track: FULL, oldScreens: [5], page: 'system', params: hero('overview', 'context.approved'),
      highlight: 'artifacts-cards', title: 'Designed by AIAE',
      narration: 'Cards for what AIAE created appear one by one; upcoming ones stay greyed until they exist.',
      notes: [],
      feedback: ['R2 Artifacts appear one by one']
    },
    {
      id: 'T27', chapter: 'System home & approvals', track: FULL, oldScreens: [5], page: 'system', params: hero('overview', 'context.approved'),
      highlight: 'sessions-list', title: 'Conversations',
      narration: 'Every chat session is listed with what it was about and what came out of it.',
      notes: [],
      feedback: ['R2 Chat sessions visible']
    },

    /* ---------------------------------------------------------------- 6. Requirements */
    {
      id: 'T28', chapter: 'Requirements', track: SHORT, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.review', { req: 'REQ-02' }),
      highlight: 'req-card', title: 'Requirements Priya can read',
      narration: 'Ten requirements, each with a check that proves it works: six shared rules (capture, consent per channel, workflow routing, contact window, handoff at 80, preferred language) and four workflow rules such as web-to-call within 30 minutes.',
      notes: [],
      feedback: ['P10 Requirements in business words']
    },
    {
      id: 'T29', chapter: 'Requirements', track: FULL, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.review', { sheet: 'request-changes' }),
      highlight: 'request-sheet', title: 'Ask for changes',
      narration: 'Priya can ask AIAE to redo any requirement in her own words; the revised version shows what changed.',
      notes: [],
      feedback: ['P11 Change requests in plain words']
    },
    {
      id: 'T30', chapter: 'Requirements', track: FULL, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.approved'),
      highlight: 'decision-bar', title: 'Business Owner approval',
      narration: 'Priya approves the requirements as Business Owner; data design unlocks.',
      notes: [],
      feedback: ['P5 Named approvers']
    },

    /* ---------------------------------------------------------------- 7. Data */
    {
      id: 'T31', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('sources', 'data.sources'),
      highlight: 'source-grid', title: 'Lead sources',
      narration: 'Each source: web and campaign forms, the call-back form, the consent store, Adobe Campaign, the SMS and WhatsApp provider and Salesforce.',
      notes: [],
      feedback: ['P12 Data sources visible']
    },
    {
      id: 'T32', chapter: 'Data', track: SHORT, oldScreens: [9], page: 'data', params: hero('mapping', 'data.mapping'),
      highlight: 'mapping-canvas', title: 'Field mapping',
      narration: 'AIAE maps every source field to the new system and flags what needs a decision, such as the single consent flag on the web form.',
      notes: [],
      feedback: ['P13 Visual data mapping']
    },
    {
      id: 'T33', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('mapping', 'data.mapping', { item: 'MAP-CONSENT' }),
      highlight: 'mapping-inspector', title: 'Inspect a mapping',
      narration: 'Consent comes from the consent store per channel; the form flag only starts the record.',
      notes: [],
      feedback: ['P13 Visual data mapping']
    },
    {
      id: 'T34', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('flow', 'data.mapping'),
      highlight: 'lead-flow', title: 'Lead flow',
      narration: 'How a lead\'s data moves from capture to handoff, workflow by workflow.',
      notes: [],
      feedback: ['P4 Show the lead flow']
    },
    {
      id: 'T35', chapter: 'Data', track: FULL, oldScreens: [10], page: 'data', params: hero('model', 'data.model'),
      highlight: 'erd', title: 'Database design',
      narration: 'Lead, consent per channel, workflow assignment, message event, call-back request and decision record.',
      notes: [],
      feedback: ['P14 Database design']
    },

    /* ---------------------------------------------------------------- 8. Design & prototype */
    {
      id: 'T36', chapter: 'Design & prototype', track: FULL, oldScreens: [11], page: 'design', params: hero('start', 'design.ready'),
      highlight: 'design-inputs', title: 'What the design is built from',
      narration: 'Approved requirements, the data design and the India channel rules feed the design agents.',
      notes: [],
      feedback: ['R2 Context first, then artifacts']
    },
    {
      id: 'T37', chapter: 'Design & prototype', track: FULL, oldScreens: [11], page: 'design', params: hero('start', 'design.running'),
      highlight: 'agent-cards', title: 'AIAE designs the system',
      narration: 'The architecture agent and the prototype agent work in parallel; progress is shown step by step.',
      notes: [],
      feedback: ['P15 Show agents working']
    },
    {
      id: 'T38', chapter: 'Design & prototype', track: SHORT, oldScreens: [12], page: 'design', params: hero('architecture', 'design.done'),
      highlight: 'arch-tabs', title: 'Architecture',
      narration: 'One system: shared capture, consent, scheduling and handoff, a workflow router for the five Version 1 workflows, and a call-back scheduler for web-to-call and branch requests.',
      notes: ['Tabs: lead journey, system parts, connections, data and privacy, where it runs.'],
      feedback: ['P16 Architecture diagram', 'R3 One system, many workflows']
    },
    {
      id: 'T39', chapter: 'Design & prototype', track: FULL, oldScreens: [12], page: 'design', params: hero('architecture', 'design.done', { node: 'consent' }),
      highlight: 'node-inspector', title: 'Inspect a part',
      narration: 'The consent and DND check sits in front of the scheduler, per channel, before every message.',
      notes: [],
      feedback: ['P16 Architecture diagram']
    },
    {
      id: 'T40', chapter: 'Design & prototype', track: SHORT, oldScreens: [13], page: 'design', params: hero('prototype', 'design.done'),
      highlight: 'prototype-versions', title: 'Prototype versions by chat',
      narration: 'Each change Priya asks for in chat becomes a new prototype version: v2 sorted the sales queue and clarified consent; v3 added the WhatsApp and SMS template preview for every workflow, in English and Hindi.',
      notes: [],
      feedback: ['R2 Prototype iterations by chat']
    },
    {
      id: 'T41', chapter: 'Design & prototype', track: FULL, oldScreens: [13], page: 'design', params: hero('prototype', 'design.done'),
      highlight: 'prototype-chat', title: 'Ask for a change',
      narration: 'Try "Show the Hindi template first for Hindi leads". AIAE says which screens it will change, then creates the next version.',
      notes: [],
      feedback: ['R2 Prototype iterations by chat']
    },
    {
      id: 'T42', chapter: 'Design & prototype', track: FULL, oldScreens: [13], page: 'prototype', params: { sys: HERO, v: '3', at: 'design.done', screen: 'message-templates' },
      highlight: 'prototype-app', title: 'The clickable prototype',
      narration: 'The prototype opens in its own tab. Switch between English and Hindi; the WhatsApp template preview shows each workflow\'s message, with Hindi SMS marked not approved.',
      notes: [],
      feedback: ['R2 Prototype opens in a new tab']
    },
    {
      id: 'T43', chapter: 'Design & prototype', track: FULL, oldScreens: [14], page: 'design', params: hero('review', 'design.done'),
      highlight: 'coverage-matrix', title: 'Design review',
      narration: 'Every requirement maps to a part and a screen. Priya and Neha Iyer approve the design.',
      notes: [],
      feedback: ['P17 Traceability']
    },

    /* ---------------------------------------------------------------- 9. Plan */
    {
      id: 'T44', chapter: 'Plan', track: FULL, oldScreens: [15], page: 'plan', params: hero('generate', 'plan.running'),
      highlight: 'agent-cards', title: 'AIAE plans the build',
      narration: 'The plan is built from the approved requirements, data design, architecture and prototype.',
      notes: [],
      feedback: ['P15 Show agents working']
    },
    {
      id: 'T45', chapter: 'Plan', track: SHORT, oldScreens: [16], page: 'plan', params: hero('plan', 'plan.review'),
      highlight: 'capabilities', title: 'What will be built',
      narration: 'Capabilities in business words, including call-backs and branch visits, quote reminders and the decision log, each linked to its requirements and scenarios.',
      notes: [],
      feedback: ['P18 Build plan in business words']
    },
    {
      id: 'T46', chapter: 'Plan', track: FULL, oldScreens: [16], page: 'plan', params: hero('plan', 'plan.review'),
      highlight: 'needs-from-you', title: 'What the plan needs from you',
      narration: 'Three things: Compliance confirms the contact window, Kavya approves the Hindi SMS templates, Ananya names the call-centre queue.',
      notes: [],
      feedback: ['P19 Clear asks']
    },
    {
      id: 'T47', chapter: 'Plan', track: FULL, oldScreens: [17], page: 'plan', params: hero('tests', 'plan.review'),
      highlight: 'scenarios', title: 'Test scenarios',
      narration: 'Each requirement has three scenarios written as a situation and an expected result, for example a call-back at 22:40 IST gets the 09:30 slot by SMS.',
      notes: [],
      feedback: ['P20 Tests before code']
    },

    /* ---------------------------------------------------------------- 10. Build */
    {
      id: 'T48', chapter: 'Build', track: FULL, oldScreens: [18], page: 'build', params: hero('sandbox', 'build.provisioning'),
      highlight: 'provisioning', title: 'A safe test sandbox',
      narration: 'An isolated sandbox in the India instance with sample Indian leads only. Email, SMS and WhatsApp are simulated.',
      notes: [],
      feedback: ['P21 Safe sandbox']
    },
    {
      id: 'T49', chapter: 'Build', track: FULL, oldScreens: [19], page: 'build', params: hero('guardrails', 'build.sandboxReady'),
      highlight: 'guardrails', title: 'Safety rules',
      narration: 'Consent and DND before every message, the contact window in IST, at most 3 follow-ups and the handoff threshold are locked in.',
      notes: [],
      feedback: ['P22 Guardrails visible']
    },
    {
      id: 'T50', chapter: 'Build', track: FULL, oldScreens: [20], page: 'build', params: hero('build', 'build.running'),
      highlight: 'task-timeline', title: 'AIAE builds',
      narration: 'Tasks run in the order of the lead flow, with progress for each.',
      notes: [],
      feedback: ['P15 Show agents working']
    },
    {
      id: 'T51', chapter: 'Build', track: SHORT, oldScreens: [21], page: 'build', params: hero('changes', 'build.review'),
      highlight: 'change-cards', title: 'Review the changes',
      narration: 'Code appears only now, after the first build. Changes are summarised by flow step in plain words before Priya reviews them.',
      notes: [],
      feedback: ['R2 Code comes at the very end']
    },
    {
      id: 'T52', chapter: 'Build', track: FULL, oldScreens: [21], page: 'build', params: hero('changes', 'build.review', { tab: 'code' }),
      highlight: 'diff', title: 'The code itself',
      narration: 'For reviewers who want the detail, the diff with comments.',
      notes: [],
      feedback: ['P23 Code review']
    },

    /* ---------------------------------------------------------------- 11. Test */
    {
      id: 'T53', chapter: 'Test', track: FULL, oldScreens: [22], page: 'test', params: hero('running', 'test.running'),
      highlight: 'scenario-progress', title: 'Scenarios run on sample leads',
      narration: 'Every scenario runs on the sample India leads, grouped by requirement.',
      notes: [],
      feedback: ['P24 Test results visible']
    },
    {
      id: 'T54', chapter: 'Test', track: SHORT, oldScreens: [23], page: 'test', params: hero('results', 'test.issue'),
      highlight: 'verdict', title: 'One issue found',
      narration: 'One scenario failed: a few consented leads got no first message because older web form records store consent as the text yes. Nobody was messaged without consent.',
      notes: [],
      feedback: ['P25 Honest results']
    },
    {
      id: 'T55', chapter: 'Test', track: FULL, oldScreens: [24], page: 'test', params: hero('issue', 'test.issue'),
      highlight: 'issue-decision', title: 'Decide on the fix',
      narration: 'AIAE explains what happened, why and the one-function fix. Opt-out and DND still block every message.',
      notes: [],
      feedback: ['P26 Issues in plain words']
    },
    {
      id: 'T56', chapter: 'Test', track: FULL, oldScreens: [25], page: 'test', params: hero('evidence', 'test.evidence'),
      highlight: 'evidence-toc', title: 'Evidence report',
      narration: 'Results for every scenario on the exact version tested, including the issue and its re-test.',
      notes: [],
      feedback: ['P27 Evidence for audit']
    },

    /* ---------------------------------------------------------------- 12. User testing */
    {
      id: 'T57', chapter: 'User testing', track: FULL, oldScreens: [26], page: 'uat', params: hero('release', 'uat.release'),
      highlight: 'release-stepper', title: 'Release to user testing',
      narration: 'The tested version goes to a user-testing app on sample data.',
      notes: [],
      feedback: ['P28 User testing']
    },
    {
      id: 'T58', chapter: 'User testing', track: FULL, oldScreens: [27], page: 'uat', params: hero('testing', 'uat.testing'),
      highlight: 'test-app', title: 'Testers try it',
      narration: 'Kavya Reddy and Rohan Gupta run the user-testing scenarios: workflows in English and Hindi, call-backs within 30 minutes, opt-out per channel.',
      notes: [],
      feedback: ['P28 User testing']
    },
    {
      id: 'T59', chapter: 'User testing', track: FULL, oldScreens: [27], page: 'uat', params: hero('testing', 'uat.ready'),
      highlight: 'signoff-panel', title: 'Sign-off',
      narration: 'Both testers sign off. Use the demo control to sign off as them.',
      notes: [],
      feedback: ['P5 Named approvers'],
      actions: [{ label: 'Sign off as the testers', run: 'approve-as', data: { gate: 'uat' }, done: 'User testing signed off.' }]
    },

    /* ---------------------------------------------------------------- 13. Go live (pilot) */
    {
      id: 'T60', chapter: 'Go live (pilot)', track: SHORT, oldScreens: [], page: 'go-live', params: hero('readiness', 'golive.readiness'),
      highlight: 'readiness-ring', title: 'Pilot readiness',
      narration: 'Everything needed for the India pilot decision in one place.',
      notes: [],
      feedback: ['P29 Release readiness']
    },
    {
      id: 'T61', chapter: 'Go live (pilot)', track: FULL, oldScreens: [], page: 'go-live', params: hero('readiness', 'golive.confirm'),
      highlight: 'golive-dialog', title: 'Go live (pilot)',
      narration: 'Vikram Singh, the Deployment Owner, approves Version 1 for the pilot.',
      notes: [],
      feedback: ['P5 Named approvers'],
      actions: [{ label: 'Approve as Vikram Singh (Deployment Owner)', run: 'approve-as', data: { gate: 'golive' }, done: 'Version 1 approved for the pilot.' }]
    },

    /* ---------------------------------------------------------------- 14. Monitoring */
    {
      id: 'T62', chapter: 'Monitoring', track: SHORT, oldScreens: [28], page: 'operations', params: hero('overview', 'golive.done'),
      highlight: 'funnel', title: 'How the pilot is doing',
      narration: 'From captured to handed to sales, with counts only and no personal data.',
      notes: [],
      feedback: ['P30 Monitoring in business words']
    },
    {
      id: 'T63', chapter: 'Monitoring', track: FULL, oldScreens: [29], page: 'operations', params: hero('health', 'golive.done'),
      highlight: 'pipeline-map', title: 'System health',
      narration: 'Each part of the system, from capture to handoff, with its health.',
      notes: [],
      feedback: ['P30 Monitoring in business words']
    },
    {
      id: 'T64', chapter: 'Monitoring', track: FULL, oldScreens: [30], page: 'operations', params: hero('campaigns', 'golive.done'),
      highlight: 'campaign-funnel', title: 'Workflow performance',
      narration: 'Results per workflow and channel.',
      notes: [],
      feedback: ['P30 Monitoring in business words']
    },
    {
      id: 'T65', chapter: 'Monitoring', track: SHORT, oldScreens: [28, 29, 30], page: 'operations', params: hero('overview', 'golive.done', { rec: 'REC-01' }),
      highlight: 'rec-drawer', title: 'AIAE suggests an improvement',
      narration: 'AIAE suggests a change with its evidence. Priya decides; nothing changes without approval.',
      notes: [],
      feedback: ['P31 Suggestions, people decide']
    },

    /* ---------------------------------------------------------------- 15. Next version */
    {
      id: 'T66', chapter: 'Next version', track: SHORT, oldScreens: [], page: 'change', params: hero('scope', 'change.scope'),
      highlight: 'change-chat', title: 'Version 2: add workflows',
      narration: 'Adding workflows is a new version of the same system: Version 2 adds senior customer and dormant revival once the Hindi SMS templates are approved.',
      notes: [],
      feedback: ['R3 System versions as workflows are added']
    },
    {
      id: 'T67', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('build-test', 'change.ready'),
      highlight: 'change-results', title: 'Build and test the change',
      narration: 'Only what changed is rebuilt and re-tested, and everything else is checked again.',
      notes: [],
      feedback: ['P32 Safe changes']
    },
    {
      id: 'T68', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('release', 'change.ready'),
      highlight: 'release-panel', title: 'Release Version 2',
      narration: 'The same approvals apply to the new version.',
      notes: [],
      feedback: ['P5 Named approvers']
    },

    /* ---------------------------------------------------------------- 16. Workspace & settings */
    {
      id: 'T69', chapter: 'Workspace & settings', track: FULL, oldScreens: [], page: 'systems', params: { ws: IN, returning: '1', at: 'golive.done' },
      highlight: 'kpis', title: 'The India portfolio',
      narration: 'Back on the portfolio: the India Lead Nurturing System in use, with what is waiting for Priya.',
      notes: [],
      feedback: ['P3 Lead nurturing systems']
    },
    {
      id: 'T70', chapter: 'Workspace & settings', track: FULL, oldScreens: [], page: 'operations', params: { ws: IN, at: 'golive.done' },
      highlight: 'monitoring-list', title: 'Monitoring list',
      narration: 'Every system in use in the India workspace, with its health.',
      notes: [],
      feedback: ['P30 Monitoring']
    },
    {
      id: 'T71', chapter: 'Workspace & settings', track: FULL, oldScreens: [], page: 'workspace', params: { ws: IN },
      highlight: 'members', title: 'Workspace members',
      narration: 'Who is in the India workspace and what each person can approve, managed through SSO groups.',
      notes: [],
      feedback: ['R3 Keep people and approvals']
    },
    {
      id: 'T72', chapter: 'Workspace & settings', track: FULL, oldScreens: [4], page: 'system', params: hero('settings', 'context.approved'),
      highlight: 'repo-settings', title: 'System settings',
      narration: 'Repository, approvers and system details can be changed later in System settings.',
      notes: [],
      feedback: ['R3 Keep the code repository settings']
    }
  ]);
})();
